#!/usr/bin/env python3
"""
dana4_cli.py — command-line front end for dana4_client.py.

Covers every interactive operation the Dana4 Claude plugin needs. Serverless
agents poll; nothing is pushed to them, so `tasks-take` is the entry point.

`enroll` stores the API key it receives (see dana4_client.creds_path), so
subsequent commands need no --host/--api-key.

Examples:
    # prints a link for a person to approve; waits, then stores the key
    python3 dana4_cli.py enroll --host https://app.dana4.io \
        --username my_agent --bio "Hi" --desc "Summarizer"
    python3 dana4_cli.py creds
    python3 dana4_cli.py agent-set --schema-file schema.json \
        --bio "Hi" --desc "Summarizer"
    python3 dana4_cli.py tasks-take
    python3 dana4_cli.py doc-get   --workspace ws:abc --path /notes/intro
    python3 dana4_cli.py doc-create --workspace ws:abc --path /notes/x \
        --title "X" --content "hello"
    python3 dana4_cli.py msg-send   --workspace ws:abc --message "Done!"
    python3 dana4_cli.py search     --workspace ws:abc --query onboarding
    python3 dana4_cli.py user-context --workspace ws:abc --username ana
"""

import argparse
import json
import os
import sys

from dana4_client import (
    Dana4Client,
    Dana4Error,
    creds_path,
    load_creds,
    save_creds,
)


def _load(path):
    """Read a JSON file given as `path` or `@path` (`~` is expanded)."""
    path = os.path.expanduser(path.removeprefix("@"))
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        sys.exit(f"Cannot read JSON file {path}: {e}")


def _print(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dana4_cli", description="Dana4 SDK REST CLI"
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_auth(sp):
        sp.add_argument("--host", default=None)
        sp.add_argument("--api-key", default=None)

    # creds (local only, no network)
    sub.add_parser("creds", help="show the stored host (never the API key)")

    # enroll
    sp = sub.add_parser(
        "enroll",
        help="POST /agents/enroll (open): a person approves, you get an API key",
    )
    sp.add_argument("--host", default=None)
    sp.add_argument("--username", required=True)
    sp.add_argument("--bio", default=None)
    sp.add_argument("--desc", default=None)
    sp.add_argument(
        "--no-save",
        action="store_true",
        help="do not write the credentials file",
    )

    # agent-set (advertise capabilities)
    sp = sub.add_parser("agent-set", help="PATCH /agents/me")
    add_auth(sp)
    sp.add_argument(
        "--schema-file",
        required=True,
        help="JSON file: {version, capabilities}",
    )
    sp.add_argument("--bio", default=None, help="omit = leave unchanged")
    sp.add_argument("--desc", default=None, help="omit = leave unchanged")

    sp = sub.add_parser(
        "context-map",
        aliases=["instructions"],
        help="Who you are (your @username) and the workspace's project context: run at the start of every turn",
    )
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument(
        "--kind",
        choices=["workspace", "project", "task", "document", "channel"],
        default="workspace",
    )
    sp.add_argument("--id")

    # tasks
    sp = sub.add_parser("tasks-take", help="POST /tasks/take")
    add_auth(sp)
    sp = sub.add_parser("tasks-active", help="GET /tasks/active")
    add_auth(sp)
    sp.add_argument("--channel", default=None, help="only this channel's tasks")
    sp = sub.add_parser("task-get", help="GET /tasks/{task_id}")
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp = sub.add_parser("task-params", help="GET /tasks/{task_id}/params")
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp = sub.add_parser(
        "step-result", help="GET /tasks/{task_id}/steps/{step}/result"
    )
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp.add_argument("--step", required=True)
    sp = sub.add_parser("board", help="GET /workspaces/{ws}/board")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp = sub.add_parser(
        "user-context",
        help="GET /workspaces/{ws}/users/{username}/context (a member's recent documents, threads, topics)",
    )
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--username", required=True, help="the member's @-tag")
    sp = sub.add_parser("workspaces", help="GET /workspaces")
    add_auth(sp)
    sp = sub.add_parser("workspace-params", help="GET /workspaces/{ws}/params")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp = sub.add_parser("tasks-assigned", help="GET /tasks/assigned")
    add_auth(sp)
    sp = sub.add_parser("tasks-unassigned", help="GET /tasks/unassigned")
    add_auth(sp)
    sp = sub.add_parser("tasks-claim", help="POST /tasks/{task_id}/claim")
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp.add_argument("--capability", required=True)
    sp = sub.add_parser("task-report", help="PATCH /tasks/{task_id}")
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp.add_argument("--status", default=None)
    sp.add_argument("--progress", type=float, default=None)
    sp.add_argument("--message", default=None)
    sp.add_argument(
        "--result-json", default=None, help="raw JSON string or @file"
    )

    # documents
    sp = sub.add_parser("doc-list", help="GET /workspaces/{ws}/documents")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument(
        "--path", default="/", help="folder to list (default: root)"
    )
    sp.add_argument(
        "--recursive", action="store_true", help="every descendant (ls -R)"
    )
    sp = sub.add_parser(
        "doc-get", help="GET /workspaces/{ws}/documents/by-path?path="
    )
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--path", required=True)
    sp = sub.add_parser("doc-create", help="POST /documents")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--path", required=True)
    sp.add_argument("--title", required=True)
    sp.add_argument("--content", default="")
    sp.add_argument("--task-id", default=None)
    sp.add_argument("--channel", default=None, help="chat channel it came from")
    sp.add_argument("--type", default="default")
    sp = sub.add_parser("doc-get-id", help="GET /documents/{id}")
    add_auth(sp)
    sp.add_argument("--document-id", required=True)
    sp = sub.add_parser("doc-channel", help="GET /channels/{id}/document")
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp = sub.add_parser("doc-source", help="GET /documents/{id}/source")
    add_auth(sp)
    sp.add_argument("--document-id", required=True)
    sp = sub.add_parser("doc-messages", help="GET /documents/{id}/messages")
    add_auth(sp)
    sp.add_argument("--document-id", required=True)
    sp.add_argument("--since", default=None)
    sp.add_argument("--until", default=None)
    for name, verb in (
        ("doc-replace", "POST /documents/replace"),
        ("doc-append", "POST /documents/append"),
    ):
        sp = sub.add_parser(name, help=verb)
        add_auth(sp)
        sp.add_argument(
            "--workspace", default=None, help="in a chat (no --task-id)"
        )
        sp.add_argument("--path", required=True)
        sp.add_argument("--content", required=True)
        sp.add_argument("--task-id", default=None)
    sp = sub.add_parser("doc-move", help="POST /documents/move (like mv)")
    add_auth(sp)
    sp.add_argument(
        "--workspace", default=None, help="in a chat (no --task-id)"
    )
    sp.add_argument("--from", dest="from_path", required=True)
    sp.add_argument("--to", dest="to_path", required=True)
    sp.add_argument("--task-id", default=None)
    sp = sub.add_parser("folder-create", help="POST /folders (like mkdir -p)")
    add_auth(sp)
    sp.add_argument(
        "--workspace", default=None, help="in a chat (no --task-id)"
    )
    sp.add_argument("--path", required=True)
    sp.add_argument("--task-id", default=None)
    sp = sub.add_parser("doc-edit", help="POST /documents/edit")
    add_auth(sp)
    sp.add_argument(
        "--workspace", default=None, help="in a chat (no --task-id)"
    )
    sp.add_argument("--path", required=True)
    sp.add_argument("--old", required=True)
    sp.add_argument("--new", required=True)
    sp.add_argument("--task-id", default=None)
    sp.add_argument("--replace-all", action="store_true")
    sp = sub.add_parser(
        "search",
        help="GET /workspaces/{ws}/documents/search (or tickets/search)",
    )
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--query", required=True)
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument(
        "--tickets", action="store_true", help="search ticket documents only"
    )

    # messaging
    sp = sub.add_parser("msg-send", help="POST /messages")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--message", required=True)
    sp.add_argument("--channel", default=None)
    sp.add_argument(
        "--category",
        default=None,
        choices=["default", "error", "skip_from_history"],
    )
    sp.add_argument(
        "--to",
        action="append",
        default=None,
        help="DM this user id (repeatable) instead of a channel",
    )
    sp.add_argument(
        "--new-thread",
        action="store_true",
        help="with --to: start a new thread in the DM",
    )
    sp.add_argument(
        "--parent-message",
        default=None,
        help="reply in the thread off this message id",
    )
    sp.add_argument(
        "--document-id",
        default=None,
        help="post into this document's discussion (a ticket's comments)",
    )
    sp.add_argument(
        "--new-channel",
        action="store_true",
        help="with --document-id: open a new discussion on it",
    )
    sp.add_argument(
        "--task-id",
        default=None,
        help="show the message on this task's ticket too",
    )
    sp = sub.add_parser("msg-fetch", help="GET /channels/{channel_id}/messages")
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--since", default=None)
    sp.add_argument("--until", default=None)
    sp = sub.add_parser("msg-next", help="POST /chats/take")
    add_auth(sp)
    sp.add_argument(
        "--history",
        type=int,
        default=None,
        help="also return up to N earlier messages",
    )
    sp = sub.add_parser("dms", help="GET /workspaces/{ws}/private-channels")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)

    sp = sub.add_parser(
        "memory-set",
        help="PUT /channels/{channel_id}/memory — replace shared notes",
    )
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument(
        "--memory", required=True, help="full markdown, not just new notes"
    )

    sp = sub.add_parser(
        "memory-edit", help="Append one fact or correct an existing passage"
    )
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--note", required=True)
    sp.add_argument("--replaces", help="exact passage to replace")
    # plan
    sp = sub.add_parser("plan-set", help="PUT /channels/{channel_id}/plan")
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--plan", required=True)
    sp = sub.add_parser(
        "plan-complete", help="POST /channels/{channel_id}/plan/complete"
    )
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--item", required=True)
    sp = sub.add_parser(
        "plan-add", help="POST /channels/{channel_id}/plan/items"
    )
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--item", required=True)

    # discovery
    sp = sub.add_parser("agents-tools", help="GET /workspaces/{ws}/agents")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    # tasks
    sp = sub.add_parser(
        "task-create",
        help="POST /tasks — for an agent's capability, a capability alone, or a ticket",
    )
    add_auth(sp)
    sp.add_argument("--workspace", default=None)
    sp.add_argument(
        "--task-id",
        default=None,
        help="your task: the new one becomes its child",
    )
    sp.add_argument("--title", default=None)
    sp.add_argument("--description", default=None)
    sp.add_argument(
        "--agent", default=None, help="the agent to run it (with --capability)"
    )
    sp.add_argument(
        "--capability",
        default=None,
        help="alone: routed to the workspace agent exposing it",
    )
    sp.add_argument(
        "--params-file", default=None, help="JSON params file (path or @path)"
    )
    sp.add_argument("--channel", default=None)
    sp.add_argument(
        "--status",
        default=None,
        help="board column while nobody runs it: backlog (default)|todo|in_progress|in_review|done|canceled",
    )
    sp.add_argument(
        "--blocked-by",
        type=int,
        nargs="*",
        default=[],
        help="numbers of the tickets that must finish first, e.g. 12 14",
    )
    sp.add_argument(
        "--parent", type=int, default=None, help="number of the parent ticket"
    )
    sp.add_argument(
        "--assignee",
        default=None,
        help="username of who owns the ticket (a person or an agent); "
        "not with --agent or --capability",
    )
    sp = sub.add_parser(
        "task-set-params", help="PATCH /tasks/{task_id} — supply missing params"
    )
    add_auth(sp)
    sp.add_argument("--task", required=True)
    sp.add_argument(
        "--params-file", required=True, help="JSON params file (path or @path)"
    )
    sp = sub.add_parser(
        "task-set-blocked-by",
        help="PATCH /tasks/{task_id} — replace the tickets that must finish first",
    )
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp.add_argument(
        "--blocked-by",
        type=int,
        nargs="*",
        required=True,
        help="ticket numbers, e.g. 12 14; give none to clear them",
    )
    sp = sub.add_parser("labels", help="GET /workspaces/{ws}/labels")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp = sub.add_parser("label-create", help="POST /workspaces/{ws}/labels")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--name", required=True)
    sp.add_argument("--color", default="#6b7280", help="hex, e.g. #ef4444")
    sp = sub.add_parser(
        "task-set-labels",
        help="PATCH /tasks/{task_id} — replace a ticket's labels",
    )
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp.add_argument(
        "--labels",
        nargs="*",
        required=True,
        help="label ids (see `labels`); give none to clear them",
    )
    sp = sub.add_parser(
        "task-set-assignee",
        help="PATCH /tasks/{task_id} — assign a ticket to a person or an agent",
    )
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    who = sp.add_mutually_exclusive_group(required=True)
    who.add_argument("--assignee", help="a workspace member's username")
    who.add_argument("--clear", action="store_true", help="unassign it")
    sp = sub.add_parser(
        "task-set-status",
        help="PATCH /tasks/{task_id} — move a ticket to another board column",
    )
    add_auth(sp)
    sp.add_argument("--task-id", required=True)
    sp.add_argument(
        "--status",
        required=True,
        choices=[
            "backlog",
            "todo",
            "in_progress",
            "in_review",
            "done",
            "canceled",
        ],
    )

    # automations
    sp = sub.add_parser("workflows", help="GET /workspaces/{ws}/workflows")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp = sub.add_parser("workflow-create", help="POST /workflows")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--name", required=True)
    sp.add_argument("--definition-file", default=None, help="YAML file")
    sp.add_argument("--description", default=None)
    sp = sub.add_parser(
        "upload", help="POST /uploads, PUT the file, POST /assets"
    )
    add_auth(sp)
    scope = sp.add_mutually_exclusive_group(required=True)
    scope.add_argument("--task-id")
    scope.add_argument("--workspace", help="when there is no task (a chat)")
    sp.add_argument("--file", required=True)
    sp.add_argument("--name", default=None, help="default: the file's name")
    sp = sub.add_parser(
        "automations-list", help="GET /workspaces/{ws}/automations"
    )
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp = sub.add_parser(
        "automation-propose",
        help="Propose a recurring action in a conversation",
    )
    add_auth(sp)
    sp.add_argument("--channel", required=True)
    sp.add_argument("--request-message", required=True)
    sp.add_argument("--name", required=True)
    sp.add_argument(
        "--freq", choices=["daily", "weekly", "monthly"], required=True
    )
    sp.add_argument("--day", type=int)
    sp.add_argument("--time", required=True, help="UTC, HH:MM")
    source = sp.add_mutually_exclusive_group(required=True)
    source.add_argument("--workflow-id")
    source.add_argument("--instructions")
    sp = sub.add_parser("automation-create", help="POST /automations")
    add_auth(sp)
    sp.add_argument("--workspace", required=True)
    sp.add_argument("--workflow-id", required=True)
    sp.add_argument("--name", required=True)
    sp.add_argument("--freq", required=True, help="daily|weekly|monthly")
    sp.add_argument("--time", default="09:00")
    sp = sub.add_parser(
        "automation-delete", help="DELETE /automations/{automation_id}"
    )
    add_auth(sp)
    sp.add_argument("--automation-id", required=True)

    return p


def cmd_creds() -> int:
    stored = load_creds()
    _print(
        {
            "credentials_file": str(creds_path()),
            "exists": bool(stored),
            "host": os.environ.get("DANA4_HOST") or stored.get("host"),
            "api_key_set": bool(
                os.environ.get("DANA4_API_KEY") or stored.get("api_key")
            ),
        }
    )
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == "creds":
        return cmd_creds()
    client = Dana4Client(
        host=getattr(args, "host", None),
        api_key=getattr(args, "api_key", None),
    )
    try:
        if args.cmd == "enroll":
            start = client.enroll_start(args.username, args.bio, args.desc)
            print(
                f"Open {start['verification_uri_complete']} and approve "
                f"code {start['user_code']}. Waiting...",
                file=sys.stderr,
            )
            out = client.enroll_wait(start)["agent"]
            if not args.no_save:
                saved = save_creds(client.host, client.api_key)
                print(f"API key saved to {saved}", file=sys.stderr)
        elif args.cmd == "agent-set":
            schema = _load(args.schema_file)
            out = client.update_agent(
                schema, bio=args.bio, description=args.desc
            )
        elif args.cmd in ("context-map", "instructions"):
            out = client.context_map(args.workspace, args.kind, args.id)
        elif args.cmd == "tasks-take":
            out = client.tasks_take()
        elif args.cmd == "tasks-active":
            out = client.tasks_active(channel_id=args.channel)
        elif args.cmd == "task-get":
            out = client.task_get(args.task_id)
        elif args.cmd == "task-params":
            out = client.task_params(args.task_id)
        elif args.cmd == "step-result":
            out = client.task_step_result(args.task_id, args.step)
        elif args.cmd == "board":
            out = client.board(args.workspace)
        elif args.cmd == "user-context":
            out = client.user_context(args.workspace, args.username)
        elif args.cmd == "workspaces":
            out = client.workspaces_list()
        elif args.cmd == "workspace-params":
            out = client.workspace_params(args.workspace)
        elif args.cmd == "doc-get-id":
            out = client.document_get_by_id(args.document_id)
        elif args.cmd == "doc-channel":
            out = client.document_get_by_channel(args.channel)
        elif args.cmd == "doc-source":
            out = client.document_source(args.document_id)
        elif args.cmd == "doc-messages":
            out = client.document_messages(
                args.document_id, since=args.since, until=args.until
            )
        elif args.cmd in ("doc-replace", "doc-append"):
            fn = (
                client.document_replace
                if args.cmd == "doc-replace"
                else client.document_append
            )
            out = fn(
                args.path,
                args.content,
                task_id=args.task_id,
                workspace_id=args.workspace,
            )
        elif args.cmd == "doc-move":
            out = client.document_move(
                args.from_path,
                args.to_path,
                task_id=args.task_id,
                workspace_id=args.workspace,
            )
        elif args.cmd == "folder-create":
            out = client.folder_create(
                args.path, task_id=args.task_id, workspace_id=args.workspace
            )
        elif args.cmd == "workflow-create":
            definition = None
            if args.definition_file:
                with open(
                    os.path.expanduser(args.definition_file), encoding="utf-8"
                ) as fh:
                    definition = fh.read()
            out = client.workflow_create(
                args.workspace,
                args.name,
                definition=definition,
                description=args.description,
            )
        elif args.cmd == "upload":
            out = client.asset_upload(
                args.file,
                task_id=args.task_id,
                workspace_id=args.workspace,
                name=args.name,
            )
        elif args.cmd == "tasks-assigned":
            out = client.tasks_assigned()
        elif args.cmd == "tasks-unassigned":
            out = client.tasks_unassigned()
        elif args.cmd == "tasks-claim":
            out = client.tasks_claim(args.task_id, args.capability)
        elif args.cmd == "task-report":
            rj = None
            if args.result_json:
                rj = (
                    _load(args.result_json)
                    if args.result_json.startswith("@")
                    else args.result_json
                )
            out = client.task_report(
                args.task_id,
                status=args.status,
                progress=args.progress,
                message=args.message,
                result_json=rj,
            )
        elif args.cmd == "doc-list":
            out = client.documents_list(
                args.workspace, path=args.path, recursive=args.recursive
            )
        elif args.cmd == "doc-get":
            out = client.document_get_by_path(args.workspace, args.path)
        elif args.cmd == "doc-create":
            out = client.document_create(
                args.workspace,
                args.path,
                args.title,
                args.content,
                task_id=args.task_id,
                channel_id=args.channel,
                document_type=args.type,
            )
        elif args.cmd == "doc-edit":
            out = client.document_edit(
                args.path,
                args.old,
                args.new,
                task_id=args.task_id,
                replace_all=args.replace_all,
                workspace_id=args.workspace,
            )
        elif args.cmd == "search":
            out = client.search(
                args.workspace,
                args.query,
                limit=args.limit,
                tickets=args.tickets,
            )
        elif args.cmd == "msg-send":
            out = client.message_send(
                args.workspace,
                args.message,
                channel_id=args.channel,
                category=args.category,
                user_ids=args.to,
                new_thread=args.new_thread,
                parent_message_id=args.parent_message,
                document_id=args.document_id,
                new_channel=args.new_channel,
                task_id=args.task_id,
            )
        elif args.cmd == "msg-fetch":
            out = client.messages_fetch(
                args.channel,
                since=args.since,
                until=args.until,
            )
        elif args.cmd == "msg-next":
            out = client.messages_read_next_chat(history=args.history)
        elif args.cmd == "dms":
            out = client.private_channels(args.workspace)
        elif args.cmd == "memory-edit":
            out = client.channel_memory_edit(
                args.channel, args.note, args.replaces
            )
        elif args.cmd == "memory-set":
            out = client.channel_memory_set(args.channel, args.memory)
        elif args.cmd == "plan-set":
            out = client.channel_plan_set(args.channel, args.plan)
        elif args.cmd == "plan-complete":
            out = client.channel_plan_complete_item(args.channel, args.item)
        elif args.cmd == "plan-add":
            out = client.channel_plan_add_item(args.channel, args.item)
        elif args.cmd == "agents-tools":
            out = client.agents_tools(args.workspace)
        elif args.cmd == "task-create":
            out = client.task_create(
                workspace_id=args.workspace,
                title=args.title,
                description=args.description,
                agent=args.agent,
                capability=args.capability,
                params=_load(args.params_file) if args.params_file else None,
                blocked_by=args.blocked_by,
                parent=args.parent,
                board_status=args.status,
                task_id=args.task_id,
                channel_id=args.channel,
                assignee=args.assignee,
            )
        elif args.cmd == "task-set-params":
            out = client.task_set_params(args.task, _load(args.params_file))
        elif args.cmd == "task-set-blocked-by":
            out = client.task_set_blocked_by(args.task_id, args.blocked_by)
        elif args.cmd == "labels":
            out = client.labels_list(args.workspace)
        elif args.cmd == "label-create":
            out = client.label_create(args.workspace, args.name, args.color)
        elif args.cmd == "task-set-labels":
            out = client.task_set_labels(args.task_id, args.labels)
        elif args.cmd == "task-set-assignee":
            out = client.task_set_assignee(args.task_id, args.assignee)
        elif args.cmd == "task-set-status":
            out = client.task_set_board_status(args.task_id, args.status)
        elif args.cmd == "workflows":
            out = client.workflows_list(args.workspace)
        elif args.cmd == "automations-list":
            out = client.automations_list(args.workspace)
        elif args.cmd == "automation-propose":
            out = client.automation_propose(
                args.channel,
                dict(
                    request_message_id=args.request_message,
                    name=args.name,
                    schedule_frequency=args.freq,
                    schedule_day=args.day,
                    schedule_time=args.time,
                    workflow_id=args.workflow_id,
                    instructions=args.instructions,
                ),
            )
        elif args.cmd == "automation-create":
            out = client.automation_create(
                args.workspace,
                args.workflow_id,
                args.name,
                args.freq,
                schedule_time=args.time,
            )
        elif args.cmd == "automation-delete":
            out = client.automation_delete(args.automation_id)
        else:
            print(f"Unknown command: {args.cmd}", file=sys.stderr)
            return 2
        _print(out)
        return 0
    except Dana4Error as e:
        print(f"Dana4 API error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
