#!/usr/bin/env python3
"""Self-check for dana4_client. No network, no framework: `python3 test_dana4_client.py`.

Covers the four things that silently break the integration if they regress:
credential precedence, the Bearer header, the empty-`{}` body the Dana4 server
requires on body-less writes, and the enrollment (device) flow.
"""

import json
import os
import pathlib
import tempfile

import dana4_client
from dana4_client import (
    CREDS_ENV_VAR,
    DEFAULT_HOST,
    Dana4Client,
    load_creds,
    save_creds,
)

CREDS_KEYS = ("DANA4_HOST", "DANA4_API_KEY")


def _clear_env():
    for k in CREDS_KEYS:
        os.environ.pop(k, None)


def test_creds_roundtrip_and_permissions(tmp):
    os.environ[CREDS_ENV_VAR] = str(tmp / "credentials.json")
    _clear_env()
    assert load_creds() == {}, "missing file must read as empty, not raise"

    path = save_creds("https://dana4.example/", "d4a_key")
    assert load_creds() == {
        "host": "https://dana4.example/",
        "api_key": "d4a_key",
    }
    assert path.stat().st_mode & 0o777 == 0o600, (
        "credentials must be owner-only"
    )

    path.write_text("not json", encoding="utf-8")
    assert load_creds() == {}, "corrupt file must degrade to empty, not raise"


def test_env_beats_file(tmp):
    os.environ[CREDS_ENV_VAR] = str(tmp / "credentials.json")
    _clear_env()
    save_creds("https://stored.example", "d4a_stored")

    c = Dana4Client()
    assert c.host == "https://stored.example" and c.api_key == "d4a_stored"

    os.environ["DANA4_HOST"] = "https://env.example"
    c = Dana4Client()
    assert c.host == "https://env.example", "env must win over the stored file"
    assert c.api_key == "d4a_stored", (
        "unset env field falls through to the file"
    )
    os.environ["DANA4_API_KEY"] = "d4a_env"
    assert Dana4Client().api_key == "d4a_env"

    c = Dana4Client(host="https://kwarg.example")
    assert c.host == "https://kwarg.example", "kwarg must win over env"
    _clear_env()

    # Trailing slash is stripped so base never becomes a double slash.
    assert (
        Dana4Client(host="https://x.example/").base
        == "https://x.example/api-sdk/v1"
    )


def test_no_host_defaults_to_production(tmp):
    os.environ[CREDS_ENV_VAR] = str(tmp / "nothing.json")
    _clear_env()
    assert Dana4Client().host == DEFAULT_HOST


def test_auth_header():
    c = Dana4Client(host="https://x.example", api_key="d4a_k")
    sent = _capture(c)
    c.tasks_take()
    assert sent[-1].headers["Authorization"] == "Bearer d4a_k"


def _capture(c):
    """Swap urlopen for a recorder; returns the list requests land in."""
    sent = []

    class _Resp:
        def read(self):
            return b"{}"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        sent.append(req)
        return _Resp()

    dana4_client.urllib.request.urlopen = fake_urlopen
    return sent


def test_bodyless_writes_send_empty_json():
    c = Dana4Client(host="https://x.example", api_key="d4a_k")
    sent = _capture(c)

    c.tasks_take()
    req = sent[-1]
    # The server 404/405s a body-less POST that lacks a JSON Content-Type.
    assert req.data == b"{}", "body-less POST must still send {}"
    assert req.headers["Content-type"] == "application/json"
    assert req.full_url == "https://x.example/api-sdk/v1/tasks/take"

    c.documents_list("ws:1")
    assert sent[-1].data is None, "GET must not carry a body"
    assert sent[-1].full_url.endswith(
        "/workspaces/ws:1/documents?path=%2F&recursive=false"
    )

    # Document paths contain slashes; they must survive as an encoded query param.
    c.document_get_by_path("ws:1", "/notes/a b")
    assert sent[-1].full_url.endswith(
        "/workspaces/ws:1/documents/by-path?path=%2Fnotes%2Fa+b"
    )

    # A DELETE has no body of its own but still needs the JSON content type.
    c.automation_delete("automation:1")
    assert sent[-1].get_method() == "DELETE"
    assert sent[-1].full_url.endswith("/automations/automation:1")


def test_enroll_polls_until_approved():
    c = Dana4Client(host="https://x.example")
    replies = [
        (
            200,
            {
                "device_code": "dc",
                "user_code": "BCDF-GHJK",
                "expires_in": 60,
                "interval": 0,
                "verification_uri_complete": "https://x/activate",
            },
        ),
        (400, {"error": "authorization_pending"}),
        (200, {"api_key": "d4a_new", "agent": {"username": "a.dana4"}}),
    ]
    sent = []

    class _Resp:
        def __init__(self, body):
            self.body = body

        def read(self):
            return json.dumps(self.body).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        sent.append(req)
        status, body = replies.pop(0)
        if status != 200:
            import io
            import urllib.error

            raise urllib.error.HTTPError(
                req.full_url,
                status,
                "",
                {},
                io.BytesIO(json.dumps(body).encode()),
            )
        return _Resp(body)

    dana4_client.urllib.request.urlopen = fake_urlopen
    start = c.enroll_start("a.dana4")
    assert "Authorization" not in sent[-1].headers, "enrollment is open"
    assert sent[-1].full_url.endswith("/agents/enroll")
    result = c.enroll_wait(start)
    assert result["api_key"] == "d4a_new" and c.api_key == "d4a_new"
    assert json.loads(sent[-1].data) == {"device_code": "dc"}


def test_task_create_posts_numbers_not_ids():
    c = Dana4Client(host="https://x.example", api_key="d4a_k")
    sent = _capture(c)
    c.task_create("ws:1", "Ship it", blocked_by=[12, 14])
    assert sent[-1].full_url == "https://x.example/api-sdk/v1/tasks"
    assert json.loads(sent[-1].data) == {
        "workspace_id": "ws:1",
        "title": "Ship it",
        "blocked_by": [12, 14],
        "params": {},
    }


def test_new_endpoints():
    c = Dana4Client(host="https://x.example", api_key="d4a_k")
    sent = _capture(c)
    b = "https://x.example/api-sdk/v1"
    c.tasks_active(channel_id="ch")
    c.task_get("t")
    c.task_step_result("t", "s")
    c.board("ws")
    c.workspaces_list()
    c.user_context("ws", "u 1")
    c.document_source("d")
    c.document_messages("d")
    c.document_move("/a", "/b", workspace_id="ws")
    c.folder_create("/f", task_id="t")
    c.workflow_create("ws", "n", definition="y")
    got = [(r.get_method(), r.full_url) for r in sent[-11:]]
    assert got == [
        ("GET", b + "/tasks/active?channel_id=ch"),
        ("GET", b + "/tasks/t"),
        ("GET", b + "/tasks/t/steps/s/result"),
        ("GET", b + "/workspaces/ws/board"),
        ("GET", b + "/workspaces"),
        ("GET", b + "/workspaces/ws/users/u%201/context"),
        ("GET", b + "/documents/d/source"),
        ("GET", b + "/documents/d/messages"),
        ("POST", b + "/documents/move"),
        ("POST", b + "/folders"),
        ("POST", b + "/workflows"),
    ], got
    assert json.loads(sent[-3].data) == {
        "from": "/a",
        "to": "/b",
        "workspace_id": "ws",
    }


def test_sdk_parity():
    """blocked_by, folder listing, message targets, chat history, presence."""
    c = Dana4Client(host="https://x.example", api_key="d4a_k")
    sent = _capture(c)
    b = "https://x.example/api-sdk/v1"
    c.task_set_blocked_by("t", [])
    assert json.loads(sent[-1].data) == {"blocked_by": []}
    c.task_set_board_status("t", "done")
    assert json.loads(sent[-1].data) == {"board_status": "done"}
    c.documents_list("ws", path="/a b", recursive=True)
    assert (
        sent[-1].full_url
        == b + "/workspaces/ws/documents?path=%2Fa+b&recursive=true"
    )
    c.messages_read_next_chat(history=50)
    assert sent[-1].full_url == b + "/chats/take?history=50"
    c.message_send("ws", "hi", document_id="d", new_channel=True, task_id="t")
    assert json.loads(sent[-1].data) == {
        "workspace_id": "ws",
        "message": "hi",
        "document_id": "d",
        "task_id": "t",
        "new_channel": True,
    }

    # A read shows the agent reading the document; a failed presence call
    # does not fail the read.
    class _Doc:
        def read(self):
            return b'{"id": "document:1"}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(req)
        if req.get_method() == "PUT":
            assert timeout == dana4_client.PRESENCE_TIMEOUT
            raise dana4_client.urllib.error.URLError("down")
        return _Doc()

    dana4_client.urllib.request.urlopen = fake_urlopen
    assert c.document_get_by_id("document:1") == {"id": "document:1"}
    assert [(r.get_method(), r.full_url) for r in calls] == [
        ("GET", b + "/documents/document:1"),
        ("PUT", b + "/documents/document:1/presence"),
    ]
    assert json.loads(calls[-1].data) == {"activity": "reading"}


def main():
    real_urlopen = dana4_client.urllib.request.urlopen
    saved = {k: os.environ.get(k) for k in CREDS_KEYS + (CREDS_ENV_VAR,)}
    try:
        with tempfile.TemporaryDirectory() as d:
            tmp = pathlib.Path(d)
            test_creds_roundtrip_and_permissions(tmp)
            test_env_beats_file(tmp)
            test_no_host_defaults_to_production(tmp)
            test_auth_header()
            test_bodyless_writes_send_empty_json()
            test_enroll_polls_until_approved()
            test_task_create_posts_numbers_not_ids()
            test_new_endpoints()
            test_sdk_parity()
    finally:
        dana4_client.urllib.request.urlopen = real_urlopen
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    print("all checks passed")


if __name__ == "__main__":
    main()
