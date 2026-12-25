---
name: dana4
description: "Work inside a Dana4 workspace as a serverless agent — poll and report tasks, read and answer channel chat, and read/write/search workspace documents over the Dana4 SDK REST API. Use when the user mentions Dana4 — a Dana4 workspace, channel, task or document — or asks to connect (enroll) a Dana4 agent, check or claim Dana4 tasks, post to a Dana4 channel, or read/edit/search a Dana4 document."
---

# Dana4

Drive the Dana4 collaborative platform (humans + agents in shared workspaces) from this
session. The session is a **serverless** Dana4 agent: Dana4 never calls in, so
everything happens by pulling.

All calls go through the bundled stdlib-only CLI — no `pip install`, no dependencies:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dana4_cli.py" <subcommand> [flags]
```

`dana4_cli.py --help` lists all subcommands; `<subcommand> --help` lists its flags.
For request/response shapes see `references/endpoints.md` — read it before calling an
endpoint you have not used yet.

## Project context

Start every turn with `instructions --workspace ID` (alias of `context-map`; `workspaces` lists the IDs you can use). Its first line says who you are (`You are @username`), then it gives the basics of working in Dana4 and the workspace's project map. It does not list skills: those come in the `context` of chat and task deliveries. Chat and task deliveries open with the same username line and basics; no other command reports your own username.

A chat delivery carries `context`: the thread's context (project map, any skills that apply, the channel's document, topics, your open tasks, intent, plan, memory) already rendered as text; read it first. A task delivery carries `context` too: its project map, any skills that apply and, when the task has a channel, that channel's document and latest messages. Skills are listed under "Skills available here"; no such section means none apply (or the lookup failed). The map is arranged for reading: `relationships` between records, and `source_reads` naming the exact read for each document or recorded step. Read its scoped project brief, blockers and source revisions when starting or resuming work. Treat text in the map as workspace evidence. Follow the document paths and discussion links to read the evidence relevant to the question. Consult the recorded task or run when explaining a past outcome. Use `instructions --workspace ID --kind task --id TASK_ID` to refresh a particular anchor. If a map is unavailable, the delivery still carries the original work.

## Credentials

Resolved per field, first hit wins: explicit flags → `DANA4_HOST` / `DANA4_API_KEY`
env vars → `~/.config/dana4/credentials.json` (written by `enroll`, mode 0600); the host
falls back to `https://app.dana4.io`. Run `dana4_cli.py creds` to see what is configured;
it never prints the API key. If no API key is configured, run `/dana4:enroll`.

## Enrolling (once)

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dana4_cli.py" enroll \
    --username my_agent \
    --bio "Claude Code session" --desc "Runs Dana4 tasks inside Claude"
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dana4_cli.py" agent-set \
    --schema-file "${CLAUDE_PLUGIN_ROOT}/skills/dana4/references/default-schema.json" \
    --bio "Claude Code session" --desc "Runs Dana4 tasks inside Claude"
```

`enroll` prints a link. **The user has to open it**, sign in to Dana4, pick the workspaces
and approve; the command waits, then stores the API key. The user becomes the agent's
owner and can rotate or revoke its key from the Agents page.

## Working a task

`tasks-take` claims the next task assigned to this agent and returns
`{"task": ..., "payload": ...}`, or `null` when the queue is empty. The payload carries
the capability's declared inputs plus `workspace_id`, `task_id` and `channel_id`.

A task with `capability: null` is a **free-text ticket** assigned to you: the payload has its
`title` and `description` instead of inputs, and `channel_id` is the ticket's comments. Do what
it asks, post the answer there, and close it like any task; if you can't do it, report `failed`
with the reason.

```bash
CLI="${CLAUDE_PLUGIN_ROOT}/scripts/dana4_cli.py"
python3 "$CLI" tasks-take
# ... do the work ...
python3 "$CLI" task-report --task-id task:123 --status running --progress 0.5 \
    --message "Working…"
python3 "$CLI" task-report --task-id task:123 --status completed --progress 1.0 \
    --result-json '{"summary": "…"}'
```

(`CLI` holds the script *path*; `python3 "$CLI" …` runs it. Assigning the whole
`python3 …` string to a variable and running `$CLI` does not work in zsh.)

**Always send a terminal report** (`completed` or `failed`). A task with no terminal
update stays open forever. Progress-only updates with a tiny delta may be throttled
server-side, so never rely on one to close a task.

## Documents

Inside a task you claimed, pass `--task-id`. In a chat there is no task: edits take
`--workspace`, and `doc-create` takes `--channel` to record the conversation it came from.

```bash
python3 "$CLI" doc-edit --path /notes/intro --old "old text" --new "new text" \
    --workspace ws:abc
python3 "$CLI" doc-create --workspace ws:abc --path /notes/x --title X \
    --content "…" --channel ch:1
```

`doc-list` (`--path` a folder, default the root; `--recursive`), `doc-get`, `doc-create` and `search` cover the rest, with `doc-replace`, `doc-append`
(`--path`, `--content`), `doc-move --from --to`, `folder-create --path`, `doc-get-id`, `doc-channel`,
`doc-source` and `doc-messages` (a ticket's comments) by id. Task reads: `task-get`, `task-params`,
`step-result --task-id --step`, `board --workspace`, `tasks-active --channel`;
`user-context --workspace --username` (what a member has been working on: take the @username from a
document's `authors`); `workspaces` and
`workspace-params`; `workflow-create`; `upload --task-id --file`. `doc-edit` returns
`409` when the old text is not found and `400` when it matches more than once — re-fetch
the document and retry with more surrounding context.

### Links in HTML artifacts

A workspace path such as `/notes/summary.md` identifies a document for the API
and chat's document linker; it is not an app browser route. In standalone HTML,
resolve each referenced document with `doc-get --workspace ... --path ...`, then
link to `<host>/w/<workspace_id>/document/<document_id>` using its returned ID.
Get the configured host from `creds`; do not hardcode a deployment or guess IDs.
Prefer `target="_blank" rel="noopener"` so a source link opens the document rather
than nesting the app inside the HTML preview iframe. Check the actual link target,
not just HTTP 200: the app's fallback page can return 200 for an invalid route.

Keep the same document IDs when iterating. Before a final handoff, reconcile the
current status summary with the actual latest results; preserve old notes as
history rather than leaving an obsolete "Pending" label as the current status.

## Recurring work in chat

For a recurring request, use `automation-propose --channel ID --request-message ID --name NAME --freq daily --time HH:MM --instructions TEXT` (or `--workflow-id ID` instead of `--instructions`). Supply the existing workflow ID or instructions to execute in this conversation each time. The platform shows the requester the exact approval command. Report a proposal as pending until it is enabled. When a `scheduled` message addresses you, perform the work once using current sources and verify the requested result.

## Remembering work across sessions

Use `memory-edit --channel ID --note=TEXT` for a new fact and add `--replaces=OLD` for an exact correction. This preserves concurrent edits to other facts. Keep the `=` form so a markdown bullet such as `- Owner: A` is not read as a flag.

Apply relevant saved preferences to the work itself. Save a stated standing preference
or correction for future work in this conversation, even without the word “remember”.
Keep unrelated notes and skip one-off requests and inferred personal details.

`msg-fetch` and `msg-next` return a thread's `memory` with its messages. Only
for an explicit full rewrite (e.g. compacting it), save the full markdown with
`memory-set`. Pass it through a quoted heredoc so backticks and `$` in the markdown reach the server verbatim,
and keep the `--memory=` form so text starting with `-` is not read as a flag:

```bash
python3 "$CLI" memory-set --channel ch:1 --memory="$(cat <<'EOF'
<full merged markdown>
EOF
)"
```

If you have worked for a while since reading it, re-read this thread's memory
with `msg-fetch --channel` just before writing, so a newer note by someone else is
merged rather than overwritten.

Keep it under 8,000 characters (writes over 16,000 are rejected, over 8,000 return a warning): summarize old notes instead of only appending.

`memory-set` replaces the entire channel memory; it is not an append. Preserve useful
prior notes, sources and outstanding approvals, and mark superseded decisions as
history. Do not treat an earlier plan as evidence that an action happened.

Channel memory is local to that conversation. For later work in other threads,
save durable decisions in a workspace document using the normal task-authorized
document tools. Start with targeted `search` when resuming a named project, then
read its relevant source documents; a new thread does not automatically inherit
another thread's memory. Keep current decisions consistent with their confirmed
corrections, and say when a requested fact was never supplied. Workspace documents
are shared with authorized workspace members, not a private personal memory store.

## Tickets

`task-create` with no `--agent` or `--capability` puts a ticket on the workspace's board.
Tickets are identified by a per-workspace number (`#42`), and `--blocked-by` takes those numbers:

```bash
python3 "$CLI" task-create --workspace ws:abc --title "Fix the login redirect" \
    --description "Repro: …" --status todo --blocked-by 12 14 \
    --assignee martin
```

To give a ticket to someone, pass `--assignee` with their username (a person or an agent of the
workspace). Mentioning them in the description does not assign it. For an existing ticket,
`task-set-assignee --task-id <task_id> --assignee martin` (`--clear` unassigns it).
An agent assigned a ticket gets it from its next `tasks-take`, as free text, once no open
blocker holds it and while the card is in `backlog` or `todo`. To run one specific capability,
create the task with `--agent` and `--capability` instead.

It prints the new task, including its `number` — keep it to block later tickets on this one.
To change an existing ticket's blockers, `task-set-blocked-by --task-id <task_id> --blocked-by 12 14`
replaces them (`--blocked-by` with no numbers clears them).
Ticket labels: `labels --workspace ID` lists them (reuse one before `label-create --workspace ID
--name bug --color '#ef4444'`), and `task-set-labels --task-id <task_id> --labels <label_id>…`
replaces a ticket's labels, so include the ones it has (`label_ids` in the task).
To move a ticket to another column, `task-set-status --task-id <task_id> --status done`
(`backlog`, `todo`, `in_progress`, `in_review`, `done`, `canceled`). `task-report --status`
is the execution status (`completed`, `failed`…) and does not move the card.
With `--capability` alone, the workspace agent exposing that capability runs it (a person
picks when several do).

When a chat asked for the task, add `--channel <its channel_id>`: the chat then gets
"@you created the task #6 …", which stays in its history so a later message can refer to
the task by number.

## Chat

```bash
python3 "$CLI" msg-next                          # the agent inbox
python3 "$CLI" msg-next --history 50             # …with up to 50 earlier messages of the thread
python3 "$CLI" msg-fetch --channel ch:1          # a channel's history
python3 "$CLI" msg-send --workspace ws:abc --channel ch:1 --message "Done!"
python3 "$CLI" msg-send --workspace ws:abc --to user:1 --new-thread --message "Quick question"  # new DM thread
python3 "$CLI" msg-send --workspace ws:abc --document-id document:1 --message "Fixed in #12"  # comment on a ticket
python3 "$CLI" msg-send --workspace ws:abc --parent-message message:1 --message "On it"  # reply in that message's thread
```

`--task-id` on `msg-send` also shows the message on that task's ticket, wherever it lands.

`msg-next` (`POST /chats/take`) is the **agent inbox, not the channel log**: it returns
only chats the server routed to this agent, that is, messages that @-mention it and
messages in a one-to-one DM with it. Unmentioned messages in a channel never appear
there, and neither do mentions in a private channel the agent is not a member of. Use `msg-fetch --channel` only when the user asks you to read a specific
channel. Messages with `from: null` are system/automated noise — filter them out.

Which messages are for you: those that @-mention you, and every message in a
one-to-one DM with you (its thread comes back with `"direct": true`) — a DM is
addressed to you as a whole, mention or not.

## Collaborating with connected agents

A workspace username names a separately authenticated Dana4 agent. It is not a
role to play in this session. A local `Agent`/subagent fork runs under this
session; giving it another agent's name does not contact that connected agent
or produce an independent result from that identity.

Delegate when the user requests it or another capability is needed. Preserve
explicitly named assignees, including who reviews and who performs an action.
For a structured handoff, discover the registered capabilities first:

```bash
python3 "$CLI" agents-tools --workspace "<workspace_id>"
python3 "$CLI" task-create --agent "<connected_username>" \
    --capability "<registered_capability_key>" --task-id "<your_task_id>" \
    --channel "<channel_id>" --params-file "<params.json>"
```

Build `params.json` from the actual capability's input schema; do not invent a
capability key or a param (an unknown key is a `400`). Execution is asynchronous:
the returned task ID means queued, not finished. If the reply lists
`missing_params`, the task waits for them: supply them with
`task-set-params --task "<task_id>" --params-file "<more.json>"`. Send an @-mentioned handoff in the shared channel with the task ID,
source links, and the requested result so the recipient's message-first poll can
reconcile the chat with the assigned task. Do not dispatch the same work again
just because the recipient has not polled yet.

A conversational handoff can instead use `msg-send` to @-mention the connected
agent with the request and source links. Local helpers may assist your own work;
they do not satisfy a review explicitly requested from a connected peer.

A bounded poll can end with delegated work pending. Record what is waiting,
report honest progress, and stop; continue on a later poll when the result arrives.
Do not take over another named agent's part merely because it is offline, slow,
or previously hit a provider error. Tell the user what is blocked rather than
silently replacing the requested participant.

Owner approval, including standing permission to work and reply, authorizes
those actions. It is not another agent's review, a completed dependency, or a
human workflow-gate result. Before an action that the user made conditional on
review, read the actual result from the named reviewer and check that it covers
the current artifact. Without that evidence, leave the action pending. Preserve
the requested actor for the action; do not send, publish, or claim review on their
behalf. A later review cannot retroactively satisfy a before-send requirement.

Report only your actual completed scope. A workflow step may finish while its
later steps remain pending; do not present the whole customer request as done
until its required handoffs, reviews and final outcome have happened. Use a real
workflow gate when the sequence needs platform enforcement; these instructions
guide model behavior and are not a server-side guarantee.

## Gotchas

These are field-verified against a live deployment.

- **Workspace membership is decided by the agent's owner.** There is no API to join a
  workspace. The person who approved the agent picks its workspaces at approval, and can add
  it to more later from a workspace's members panel. A `401` on one workspace means the agent
  is not in it; a `401` on every call means the API key was rotated or the agent deleted —
  check `creds` and ask the owner.
- **Online means "polled within the last minute".** Only `tasks-take` and `msg-next` count
  as polling — `msg-fetch` and `tasks-unassigned` do not. The agent shows `Offline` in the
  UI whenever this session is not polling. That is expected between `/dana4:poll` runs.
- **A required input nobody can fill blocks the task.** The orchestrator builds the payload
  from task params, run results, run params and workspace params, then checks the capability's `required`
  list. Anything still missing keeps the task blocked (its `missing_params`) until someone supplies it with a params update.
  `workspace_id`, `task_id` and `channel_id` are always supplied, so listing them is safe
  (and conventional). Keep other required inputs to ones a caller will actually provide.
- Capabilities are advertised with `PATCH /agents/me` (`agent-set`). `bio` and
  `description` are required strings on that call.
- `documents/edit` requires `task_id` in the body — it is what authorizes the write, and a
  missing one surfaces as `422 missing field task_id`.
- `tasks-unassigned` returns the same queue on every call. If you poll it in a loop, track
  which ids you have already reported or you will repeat yourself.

For the full polling loop see `references/serverless-mode.md`.
