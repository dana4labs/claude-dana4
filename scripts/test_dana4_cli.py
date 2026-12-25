"""Exercise CLI argument handling through the real client, without a network."""

import contextlib
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import dana4_cli
import dana4_client
from dana4_client import Dana4Client
from test_dana4_client import _capture


class CliArgumentsTest(unittest.TestCase):
    def setUp(self):
        # _capture replaces the module's shared urlopen function.
        self.original_urlopen = dana4_client.urllib.request.urlopen

    def tearDown(self):
        dana4_client.urllib.request.urlopen = self.original_urlopen

    def _run(self, *argv):
        """Run the CLI with `argv`; return (exit code, requests)."""
        client = Dana4Client(host="https://test.example", api_key="d4a_test")
        sent = _capture(client)
        with (
            patch.object(dana4_cli, "Dana4Client", return_value=client),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code = dana4_cli.main(list(argv))
        return code, sent

    def _execute(self, *extra):
        """Run `task-create` for an agent's capability with `extra` args; return
        (exit code, requests)."""
        return self._run(
            "task-create",
            "--agent",
            "reviewer",
            "--capability",
            "run_task",
            "--task-id",
            "parent-task",
            *extra,
        )

    def test_task_set_status_sends_board_status(self):
        code, sent = self._run(
            "task-set-status", "--task-id", "t", "--status", "in_review"
        )
        self.assertEqual(code, 0)
        self.assertEqual(sent[-1].get_method(), "PATCH")
        self.assertEqual(
            json.loads(sent[-1].data), {"board_status": "in_review"}
        )

    def test_task_set_blocked_by_sends_numbers_and_clears(self):
        for flags, body in ((["12", "14"], [12, 14]), ([], [])):
            with self.subTest(flags=flags):
                code, sent = self._run(
                    "task-set-blocked-by",
                    "--task-id",
                    "t",
                    "--blocked-by",
                    *flags,
                )
                self.assertEqual(code, 0)
                self.assertEqual(sent[-1].get_method(), "PATCH")
                self.assertTrue(sent[-1].full_url.endswith("/tasks/t"))
                self.assertEqual(
                    json.loads(sent[-1].data), {"blocked_by": body}
                )

    def test_task_assignee_on_create_set_and_clear(self):
        task = ["--task-id", "t"]
        for argv, assignee in (
            (["task-create", "--title", "x", "--assignee", "ana"], "ana"),
            (["task-set-assignee", *task, "--assignee", "ana"], "ana"),
            (["task-set-assignee", *task, "--clear"], None),
        ):
            with self.subTest(argv=argv):
                code, sent = self._run(*argv)
                self.assertEqual(code, 0)
                body = json.loads(sent[-1].data)
                self.assertIn("assignee", body)
                self.assertEqual(body["assignee"], assignee)

    def test_agent_set_optional_metadata_is_always_string(self):
        with tempfile.TemporaryDirectory() as tmp:
            schema_file = pathlib.Path(tmp) / "schema.json"
            schema = {"version": "1", "capabilities": {}}
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            cases = [
                ([], {}),
                (["--bio", "Writer"], {"bio": "Writer"}),
                (["--desc", "Helps"], {"description": "Helps"}),
                (
                    ["--bio", "Writer", "--desc", "Helps"],
                    {"bio": "Writer", "description": "Helps"},
                ),
            ]
            for flags, extra in cases:
                with self.subTest(flags=flags):
                    code, sent = self._run(
                        "agent-set", "--schema-file", str(schema_file), *flags
                    )
                    self.assertEqual(code, 0)
                    self.assertEqual(len(sent), 1)
                    self.assertEqual(sent[0].get_method(), "PATCH")
                    self.assertTrue(sent[0].full_url.endswith("/agents/me"))
                    self.assertEqual(
                        json.loads(sent[0].data), {"schema": schema, **extra}
                    )

    def test_task_create_accepts_plain_and_at_prefixed_params_files(self):
        original_directory = pathlib.Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            file = pathlib.Path(tmp) / "review inputs.json"
            payload = {"instructions": "Check the recommendation", "bags": 2}
            file.write_text(json.dumps(payload), encoding="utf-8")
            try:
                os.chdir(tmp)
                for name in [str(file), file.name]:
                    for prefix in ["", "@"]:
                        with self.subTest(name=name, prefix=prefix):
                            code, sent = self._execute(
                                "--params-file", prefix + name
                            )
                            self.assertEqual(code, 0)
                            self.assertEqual(len(sent), 1)
                            body = json.loads(sent[0].data)
                            self.assertEqual(body["params"], payload)
                            self.assertEqual(body["agent"], "reviewer")
                            self.assertEqual(body["task_id"], "parent-task")
                            self.assertTrue(
                                sent[0].full_url.endswith("/api-sdk/v1/tasks")
                            )
            finally:
                os.chdir(original_directory)

    def test_task_create_without_params_still_dispatches(self):
        code, sent = self._execute()
        self.assertEqual(code, 0)
        self.assertEqual(len(sent), 1)
        self.assertEqual(json.loads(sent[0].data)["params"], {})

    def test_missing_params_file_exits_cleanly_without_dispatch(self):
        with self.assertRaises(SystemExit) as raised:
            self._execute("--params-file", "@/nonexistent/inputs.json")
        self.assertIn("/nonexistent/inputs.json", str(raised.exception.code))

    def test_memory_set_sends_full_markdown_and_allows_explicit_clear(self):
        for memory in [
            "Budget: $850\n\nHistory: $1,130 → superseded.",
            "",
            "---",  # dash-led: only the `--memory=` form passes it through
        ]:
            with self.subTest(memory=memory):
                code, sent = self._run(
                    "memory-set", "--channel", "channel-1", f"--memory={memory}"
                )
                self.assertEqual(code, 0)
                self.assertEqual(len(sent), 1)
                request = sent[0]
                self.assertEqual(request.get_method(), "PUT")
                self.assertEqual(
                    request.full_url,
                    "https://test.example/api-sdk/v1/channels/channel-1/memory",
                )
                self.assertEqual(json.loads(request.data), {"memory": memory})
                self.assertEqual(
                    request.headers["Authorization"], "Bearer d4a_test"
                )

    def test_memory_set_without_memory_does_not_silently_clear_notes(self):
        with (
            patch.object(dana4_cli, "Dana4Client") as client,
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as error,
        ):
            dana4_cli.main(["memory-set", "--channel", "channel-1"])
        self.assertEqual(error.exception.code, 2)
        client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
