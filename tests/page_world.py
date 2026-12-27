"""`ui_world` with what v15's page reads besides: two sessions with their
threads, memories in and outside the vault, an image, objectives, and a git
remote.

`tests/fixtures/page/<viewer>.json` is a visit by each account to this world:
every route in turn, with its request, status and whole answer. `<vault>`,
`<code>`, `<version>`, `<time>` and `<key>` stand for what differs between
runs; the notes' commit is dated `NOTES_AT`, as their files are. tests/test_ui_routes.py holds the server to them, so the page can be
built on them."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Protocol

import ui_world
from erudition import threadpage
from erudition.access import personal_config_dir

GARDEN = "11111111-2222-4333-8444-555555555555"
BAKERY = "22222222-2222-4333-8444-555555555555"
THREADS = {"thread-garden": (".claude", GARDEN), "thread-bakery": (".claude-acme", BAKERY)}
MODEL = "claude-opus-5-5"
NOTES_AT = (ui_world.NOW - dt.timedelta(days=1)).timestamp()
PIXEL = b"\x89PNG\r\n\x1a\n-a-small-picture"
CONTEXT = """\
**Model:** claude-opus-5-5
**Tokens:** 50k / 200k (25%)

| Category | Tokens | Percentage |
|----------|--------|------------|
| System prompt | 2.7k | 1.4% |
| MCP tools | 3.3k | 1.6% |
| Memory files | 2k | 1% |
| Skills | 200 | 0.1% |
| Messages | 41.8k | 20.9% |
| Free space | 117k | 58.5% |
| Autocompact buffer | 33k | 16.5% |

### MCP Tools

| Tool | Server | Tokens |
|------|--------|--------|
| mcp__my-notes__read_note | my-notes | 900 |
| mcp__my-notes__write_note | my-notes | 700 |
| mcp__weather__forecast | weather | 480 |
| mcp__my__tracker__list_tasks | my__tracker | 1.2k |

### Memory Files

| Type | Path | Tokens |
|------|------|--------|
| Project | {code}/Shop-Site/CLAUDE.md | 1.2k |
| Project | {vault}/01-Projects/Garden/CLAUDE.md | 800 |

### Skills

| Skill | Source | Tokens |
|-------|--------|--------|
| plan-trip | User | ~120 |
| tidy | Built-in | ~60 |
"""
"""What `claude`'s `/context` says of both sessions: a memory file in the
vault that acme may not read, one outside it, and a server and skills
neither session uses."""
NOTES = {
    "01-Projects/Bakery/Bakery.md": """\
---
type: project
status: paused
blocked: Waiting for the price list
repo: Shop-Site
---

# Bakery

## Why
People order cakes for pickup.
Each lost order costs a day.

## State
The order form is live.
Prices come next.

Later text.

## Objectives
- [x] Order form ✅ 2026-03-10
- [ ] Holiday menu page
### Later
- [ ] Photos of the cakes

## Decisions
- 2026-03-01: one form for all orders, simpler than two.
- 2026-03-09: prices in one table.
  - A detail below it.

## Links
- [[Garden]]
- [[Oven]]
""",
    "01-Projects/Bakery/Oven.md": "---\ntype: note\n---\n\n# Oven\n\nIt runs at **220 degrees**. See [[Bakery]].\n\n![[oven.png]]\n",
    "01-Projects/Garden/Beds.md": "---\ntype: note\n---\n\n# Beds\n\nTwo beds, each 3 m long. See [[Garden]].\n",
    "Memory/style.md": "---\nname: Writing style\ndescription: Short sentences.\n---\n\nWrite short sentences about the oven.\n",
}
SPECS = {
    "board.md": """\
# Shop Site board

## v1: Order form

| # | Ticket | Status |
|---|--------|--------|
| 01 | [form](v1/tickets/01-form/prd.md) | done: PR 3 |
| 02 | [mail](v1/tickets/02-mail/prd.md) | done: PR 4 |

## v2: Holiday menu

| # | Ticket | Status | Depends on | Wave |
|---|--------|--------|------------|------|
| 01 | [prices](v2/tickets/01-prices/prd.md) | done: PR 7, every price comes from one table | — | 1 |
| 02 | [menu-page](v2/tickets/02-menu-page/prd.md) | building | 01 | 2 |
| 03 | [photos](v2/tickets/03-photos/prd.md) | ready | 01 | 2 |
""",
    "v1/plan.md": """\
---
status: done
build: sequential
---

# v1: Order form

## Goal

A customer orders a cake for pickup.
""",
    "v2/plan.md": """\
---
status: building
build: sequential
---

# v2: Holiday menu

## Goal

The holiday cakes are on the page, with their prices.

## Amendments

- 2026-03-09: the photos come last, since the baker takes them on Friday.
""",
    "v3/plan.md": """\
---
status: planning
---

# v3: Delivery

**Goal:** a cake can be brought to the customer.
""",
}
"""What the Bakery's repo plans: a version that is done, the one being built,
and one the board doesn't have yet."""
MEMORIES = {
    ".claude/projects/-code-garden/memory/tools.md": "---\nname: Garden tools\ndescription: Where they are.\n---\n\nIn the shed.\n",
    ".claude-acme/projects/-code-shop/memory/deploy.md":
        "---\nname: Deploying the shop\ndescription: How it goes live.\n---\n\nPush to main, then wait for the oven page.\n",
}


def git(folder: Path, *args: str, at: float | None = None) -> str:
    """`at`: the commit's time, in place of now."""
    dated = {name: f"@{int(at)} +0000" for name in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")} if at else {}
    return subprocess.run(
        ["git", "-C", str(folder), "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
        check=True, capture_output=True, text=True, encoding="utf-8", timeout=60, env={**os.environ, **dated}).stdout


class Transcript:
    """A made-up session, a record a minute from 07:00 UTC on `NOW`'s day."""

    def __init__(self, session: str, cwd: Path):
        self.lines: list[str] = []
        self.base = {"sessionId": session, "cwd": str(cwd), "entrypoint": "t3-code", "isSidechain": False}
        self.calls = 0

    def add(self, kind: str, **fields: object) -> None:
        at = f"2026-03-10T07:{len(self.lines):02}:00.000Z"
        self.lines.append(json.dumps({**self.base, "type": kind, "timestamp": at, **fields}))

    def prompt(self, text: str) -> None:
        self.add("user", promptSource="sdk", message={"role": "user", "content": text})

    def tool(self, name: str, given: dict, result: str, tokens: int, error: bool = False) -> None:
        self.calls += 1
        call = {"type": "tool_use", "id": f"toolu_{self.calls}", "name": name, "input": given}
        self.add("assistant", message={"model": MODEL, "content": [call], "usage": {"input_tokens": tokens}})
        text = json.dumps({"result": result}) if name.startswith("mcp__") else result
        block = {"type": "tool_result", "tool_use_id": call["id"], "content": text}
        self.add("user", message={"content": [{**block, "is_error": True} if error else block]})

    def compaction(self, before: int, after: int) -> None:
        self.add("system", subtype="compact_boundary", compactMetadata={"trigger": "auto", "preTokens": before, "postTokens": after})

    def title(self, text: str) -> None:
        self.lines.append(json.dumps({"type": "ai-title", "aiTitle": text}))

    def save(self, config_dir: Path) -> Path:
        path = config_dir / "projects" / "-code" / f"{self.base['sessionId']}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(line + "\n" for line in self.lines), encoding="utf-8", newline="\n")
        return path


class Writes(Protocol):
    """A made-up transcript, this one or a test file's own."""

    def add(self, kind: str, **fields: Any) -> None: ...


def called(log: Writes, call: str, tool: str, given: dict, said: str, tokens: int, more: dict, **fields: object) -> None:
    """A call with its answer, and what Claude Code notes beside that."""
    log.add("assistant", message={"model": MODEL, "content": [{"type": "tool_use", "id": call, "name": tool, "input": given}],
                                  "usage": {"input_tokens": tokens}}, **fields)
    log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": call, "content": said}]}, toolUseResult=more, **fields)


def launched(log: Writes, call: str, agent: str, says: str = "Survey", *, tool: str = "Agent", in_the_background: bool = True,
             tokens: int = 1_000, **fields: object) -> None:
    """A subagent's call. In the background its answer comes at once, with
    `isAsync` (counted 2026-12-24: 106 of 398 calls)."""
    more = {"status": "async_launched", "isAsync": True} if in_the_background else {"status": "completed"}
    called(log, call, tool, {"description": says, "prompt": "p"}, "Async agent launched" if in_the_background else "Done", tokens, {**more, "agentId": agent}, **fields)


def ends(log: Writes, agent: str, call: str = "", status: str = "completed", as_attachment: bool = False) -> None:
    """The report of a subagent's end. It names the call that started it, or
    the message that resumed it; a stopped one's names none."""
    said = (f"<task-notification>\n<task-id>{agent}</task-id>\n" + (f"<tool-use-id>{call}</tool-use-id>\n" if call else "")
            + f"<status>{status}</status>\n<summary>Agent ended</summary>\n<result>See <task-id>another</task-id></result>\n</task-notification>")
    origin = {"kind": "task-notification"}
    if as_attachment:
        log.add("attachment", attachment={"type": "queued_command", "prompt": said, "commandMode": "task-notification", "origin": origin})
    else:
        log.add("user", promptSource="system", origin=origin, message={"role": "user", "content": said})


def messaged(log: Writes, agent: str, resumed: bool) -> None:
    """A message to a subagent resumes one that had ended, and waits for one
    at work."""
    more = {"resumedAgentId": agent, "revivedAgentId": agent} if resumed else {"queuedForAgent": agent}
    called(log, "toolu_message", "SendMessage", {"to": agent, "message": "Go on"}, "Sent", 1_000, {"success": True, **more})


def garden_session(vault: Path, code: Path) -> Transcript:
    log = Transcript(GARDEN, code / "Garden")
    log.prompt("Plan the beds")
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Garden/Garden.md"}, "x" * 4000, 20_000)
    log.tool("Edit", {"file_path": str(vault / "01-Projects/Garden/Beds.md"), "old_string": "2 m", "new_string": "3 m"}, "ok", 30_000)
    log.compaction(167_000, 12_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Garden", "what": "Measured the beds", "outcome": "3 m each"},
             "Logged to Daily/2026-03-10.md: …", 50_000)
    log.tool("Bash", {"command": "python beds.py --length 3"}, "2 beds", 51_900)
    busy(log, "01-Projects/Garden/Beds.md", 52_000)
    return log


def bakery_session(vault: Path, code: Path) -> Transcript:
    """It also reads a note its account may not see, as a session could
    before a grant was taken away."""
    log = Transcript(BAKERY, code / "Shop-Site")
    log.prompt("Fix the order form")
    log.title("Order form")
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Garden/Garden.md"}, "seen before", 10_000)
    log.tool("mcp__my-notes__write_note", {"path": "01-Projects/Bakery/Oven.md", "content": "# Oven"},
             "Written: 01-Projects/Bakery/Oven.md", 12_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Garden", "what": "Not for acme", "outcome": ""}, "Logged to …", 14_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Bakery", "what": "Fixed the order form", "outcome": "Live"},
             "Logged to …", 40_000)
    log.tool("Bash", {"command": "cd shop\nnpm run build-bakery"}, "built", 40_300)
    log.tool("Bash", {"command": "./open-the-bakery.sh"}, "permission denied", 40_600, error=True)
    log.tool("Grep", {"pattern": "Garden plans"}, "No matches found", 41_000)
    log.tool("Read", {"file_path": "README.md"}, "z" * 2000, 43_000)
    log.tool("Read", {"file_path": f"../../{vault.name}/01-Projects/Garden/Garden.md"}, "<tool_use_error>Refused</tool_use_error>", 43_500)
    busy(log, "01-Projects/Bakery/Oven.md", 44_000)
    return log


def busy(log: Transcript, note: str, tokens: int) -> None:
    """Ten prompts by a person, each answered by reading `note` again: a
    repeat, and enough prompts for "loaded, never used"."""
    for n in range(10):
        log.prompt(f"And step {n + 1}")
        log.tool("mcp__my-notes__read_note", {"path": note}, "y" * 400, tokens + n * 500)


def fake_claude(folder: Path, monkeypatch, vault: Path, code: Path, context: str = CONTEXT) -> None:
    """A `claude` that answers `/context` with `context`. It stands in for
    the real one, whose tables tests/test_sessions.py describes."""
    folder.mkdir(exist_ok=True)
    script = folder / "fake.py"
    context = context.format(vault=vault, code=code)
    script.write_text(f"import json\nprint(json.dumps({{'type': 'result', 'is_error': False, 'result': {context!r}}}))\n",
                      encoding="utf-8")
    if os.name == "nt":
        (folder / "claude.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        (folder / "claude").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        (folder / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", str(folder) + os.pathsep + os.environ["PATH"])


T3_SHOWN: dict[str, Any] = {
    "threadId": "thread-made-up", "projectId": "p-page", "title": "A made-up thread", "link": "https://app.t3.codes/threads/env-page/thread-made-up",
    "createdBy": "user", "creationSource": "web", "status": "completed", "latestRunId": "run-1", "activeRunId": None, "providerInstanceId": "page",
    "model": "claude-opus-5-5", "runtimeMode": "full-access", "interactionMode": "default", "linkedPullRequest": None, "titleRegeneration": None,
    "branch": "main", "worktreePath": None, "parentThreadId": None, "relationshipToParent": None, "runCount": 1, "itemCount": 2,
    "pendingRequestCount": 0, "archived": False, "settled": False, "settledAt": None, "snoozed": False, "snoozedUntil": None,
    "createdAt": "2026-03-10T07:00:00.000Z", "updatedAt": "2026-03-10T07:30:00.000Z"}
"""`thread` in what `t3 thread show <id> --json --messages 0` answers, every key
of it, as T3 Code 0.1.18 gave it on 2026-12-26, with made-up values. A thread in
a group also has `group` {id, name}, one with open questions
`pendingQuestionRequestIds`; a subagent's names its parent."""
T3_LISTED: dict[str, Any] = {
    **{name: T3_SHOWN[name] for name in (
        "threadId", "projectId", "title", "link", "createdBy", "creationSource", "status", "latestRunId", "providerInstanceId", "model",
        "runtimeMode", "interactionMode", "linkedPullRequest")},
    "pullRequests": [], "pullRequestCount": 0, "openPullRequestCount": 0,
    **{name: T3_SHOWN[name] for name in ("settled", "settledAt", "snoozed", "snoozedUntil")},
    "pinned": False, "blockedOnThreadWait": False, "pendingBackgroundTasks": [], "waitingForInput": False,
    **{name: T3_SHOWN[name] for name in ("parentThreadId", "relationshipToParent", "itemCount", "createdAt", "updatedAt")}}
"""A row of what `t3 thread list --json --project <id or folder>` answers, a
bare list, from the same day. It names no subagent's thread and none that is
archived, and says neither."""
FAKE_T3 = """\
import json, os, sys, uuid
from pathlib import Path
here = Path(sys.argv[0]).parent
SHOWN, LISTED = json.loads((here / "t3-shape.json").read_text(encoding="utf-8"))
told = here / "t3-threads.json"
THREADS = json.loads(told.read_text(encoding="utf-8")) if told.exists() else {}
def asked_for(folder, what):
    (here / folder).mkdir(exist_ok=True)
    (here / folder / uuid.uuid4().hex).write_text(what, encoding="utf-8")
def of(shape, thread):
    said = {name: value for name, value in THREADS.get(thread, {}).items() if name not in ("folder", "gone")}
    return {**shape, "threadId": thread, "link": "https://app.t3.codes/threads/env-page/" + thread,
            **{name: value for name, value in said.items() if name in shape or name == "group" and value}}
if sys.argv[1:3] == ["thread", "show"]:
    pending, status, asked = here / "t3-pending", here / "t3-status", here / "t3-questions"
    count = int(pending.read_text()) if pending.exists() else 0
    asked_for("t3-shown", sys.argv[3])
    print(json.dumps({"thread": {
        **of(SHOWN, sys.argv[3]), "pendingRequestCount": count,
        "status": status.read_text().strip() if status.exists() else "completed",
        "pendingQuestionRequestIds": asked.read_text().split() if asked.exists() else []}, "messages": [], "error": None}))
elif sys.argv[1:5] == ["thread", "list", "--json", "--project"]:
    place = sys.argv[5]
    asked_for("t3-listed", place)
    is_in = lambda folder: folder and (place == folder or place.startswith(folder + os.sep))
    projects = {said.get("projectId", SHOWN["projectId"]) for said in THREADS.values() if is_in(said.get("folder"))} | {
        said.get("projectId", SHOWN["projectId"]) for said in THREADS.values() if said.get("projectId", SHOWN["projectId"]) == place}
    if not projects and place != SHOWN["projectId"]:
        sys.exit("No T3 Code project matches '" + place + "'.")
    print(json.dumps([of(LISTED, thread) for thread, said in THREADS.items()
                      if said.get("projectId", SHOWN["projectId"]) in projects and not said.get("archived") and not said.get("parentThreadId")]))
elif sys.argv[1:4] == ["thread", "send", "--json"]:
    with open(here / "t3-sent.jsonl", "a", encoding="utf-8") as sent:
        sent.write(json.dumps({"thread": sys.argv[4], "text": sys.stdin.read()}) + "\\n")
    print(json.dumps({"delivery": "queued"}))
else:
    sys.exit(1)
"""


def t3_says(folder: Path, threads: dict[str, dict[str, Any]]) -> None:
    """What the stand-in in `folder` says of these threads from now on, beside
    what it says of any: a `group` {id, name}, `settled`, `snoozed`, `archived`,
    `projectId`, `parentThreadId`, and the `folder` of its project."""
    target = folder / "t3-threads.json"
    target.with_suffix(".part").write_text(json.dumps(threads), encoding="utf-8")
    os.replace(target.with_suffix(".part"), target)


def fake_t3(folder: Path, monkeypatch) -> None:
    """T3 Code's `t3` as the page uses it: `thread show` says how many
    requests wait (`t3-pending` beside it, else none), the thread's status
    (`t3-status`, else completed), the open questions' request ids
    (`t3-questions`) and its link, and writes the thread to a file of its own
    in `t3-shown/`, since the page asks about several threads at once and two
    appends to one file can land on the same spot on Windows;
    `thread list` gives the threads that `t3_says` told it of, and writes what
    it was asked for to `t3-listed/`;
    `thread send --json` writes the message to `t3-sent.jsonl` beside it
    and says it was queued. The real one's shape is v16's fact 4, v17's 01
    §1 and §2 and 03's spike, `T3_SHOWN`, `T3_LISTED`, and threadpage's
    `t3_thread`, `t3_list` and `_send`."""
    folder.mkdir(exist_ok=True)
    (folder / "t3-shape.json").write_text(json.dumps([T3_SHOWN, T3_LISTED]), encoding="utf-8")
    script = folder / "fake_t3.py"
    script.write_text(FAKE_T3, encoding="utf-8")
    if os.name == "nt":
        command = folder / "t3.cmd"
        command.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        command = folder / "t3"
        command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        command.chmod(0o755)
    monkeypatch.setenv("T3CODE_CLI_PATH", str(command))


def build(tmp: Path, monkeypatch) -> Path:
    """The vault, pushed to its remote, with both sessions bound."""
    vault = ui_world.build(tmp, monkeypatch)
    ui_world.with_acme(vault)
    home, code = personal_config_dir().parent, tmp / "code"
    manifest = vault / "System/machines.toml"
    waiting = manifest.read_text(encoding="utf-8")
    for text in (ui_world.MANIFEST, waiting):
        manifest.write_text(text.replace("[hosts.my-laptop]", f"[hosts.my-laptop]\nprojects_root = {json.dumps(code.as_posix())}"),
                            encoding="utf-8")
        if text == ui_world.MANIFEST:
            ui_world.write_lock(vault, ui_world.load_manifest(vault).access)
    for rel, text in NOTES.items():
        ui_world.write(vault, rel, text)
    (vault / "01-Projects/Bakery/oven.png").write_bytes(PIXEL)
    for rel, text in MEMORIES.items():
        ui_world.write(home, rel, text)
    for repo in ("Garden", "Shop-Site"):
        (code / repo).mkdir(parents=True)
        git(code / repo, "init", "-q")
        git(code / repo, "remote", "add", "origin", f"https://github.com/acme/{repo}.git")
    for rel, text in SPECS.items():
        ui_world.write(code / "Shop-Site", f"specs/{rel}", text)
    for thread, (folder, _) in THREADS.items():
        session = (garden_session if folder == ".claude" else bakery_session)(vault, code)
        threadpage.bind(vault, thread, str(session.save(home / folder)))
    for path in [*vault.rglob("*.md"), *home.rglob("*.md")]:
        os.utime(path, (NOTES_AT, NOTES_AT))
    fake_claude(tmp / "bin", monkeypatch, vault, code)
    fake_t3(tmp / "bin", monkeypatch)
    ui_world.write(vault, ".gitignore", ".erudition/\n")
    git(tmp, "init", "-q", "--bare", "remote.git")
    git(vault, "init", "-q", "-b", "main")
    for name, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        git(vault, "config", name, value)
    git(vault, "add", "-A")
    git(vault, "commit", "-qm", "notes", at=NOTES_AT)
    git(vault, "remote", "add", "origin", str(tmp / "remote.git"))
    git(vault, "push", "-q", "-u", "origin", "main")
    return vault


# --- declared inputs (v20/05) ---------------------------------------------------------------

INPUTS_BLOCK = """
### Inputs
- always: [[Oven|the oven]], how it bakes
- when planning, version: `specs/vN/plan.md`, `specs/board.md`, `WHY.md`, [[Nowhere]]
- when frost: `README.md`
"""


def declare_inputs(vault: Path) -> None:
    """The Bakery's note declares `INPUTS_BLOCK`. Four of the personal
    account's sessions read `docs/ovens.md`; three of them were asked for a
    version, and two of those read a plan."""
    note, code = vault / "01-Projects/Bakery/Bakery.md", vault.parent / "code/Shop-Site"
    links = "- [[Garden]]\n- [[Oven]]\n"
    note.write_text(note.read_text(encoding="utf-8").replace(links, links + INPUTS_BLOCK), encoding="utf-8", newline="\n")
    ui_world.write(code, "docs/ovens.md", "x" * 6000)
    ui_world.write(code, "WHY.md", "x" * 24_000)
    for n in range(4):
        log = Transcript(f"{n}4444444-2222-4333-8444-555555555555", code)
        log.prompt("Which version is next?" if n else "Mend the form")
        for rel in ("docs/ovens.md", *(["specs/v2/plan.md"] if n > 1 else [])):
            log.tool("Read", {"file_path": str(code / rel)}, "text", 1000)
        log.save(vault.parent / "home/.claude")


# --- subagents (v21/14) ---------------------------------------------------------------------


def subagent(transcript: Path, name: str, cwd: Path, reads: Iterable[Path | str] = (), call: str = "", tokens: int = 1000,
             ran: Iterable[str] = (), loaded: Iterable[Path] = (), **meta: str) -> Path:
    """The files of a subagent of the session `transcript`, which worked in
    `cwd`, read these and `ran` these commands, after Claude Code had
    `loaded` some for it; its meta file names the `call` that started it."""
    log = Transcript(transcript.stem, cwd)
    log.base = {**log.base, "isSidechain": True, "agentId": name}
    log.prompt("Look into it")
    if files := [{"path": str(path), "type": "Project", "content": "Be brief."} for path in loaded]:
        log.add("attachment", attachment={"type": "instructions", "files": files})
    for path in reads:
        log.tool("Read", {"file_path": str(path)}, "text", tokens)
    for command in ran:
        log.tool("Bash", {"command": command}, "text", tokens)
    log.add("assistant", message={"model": MODEL, "content": [], "usage": {"input_tokens": tokens}})
    folder = transcript.with_suffix("") / "subagents"
    folder.mkdir(parents=True, exist_ok=True)
    said = {"agentType": "general-purpose", "spawnDepth": 1, **({"toolUseId": call} if call else {}), **meta}
    (folder / f"agent-{name}.meta.json").write_text(json.dumps(said), encoding="utf-8")
    path = folder / f"agent-{name}.jsonl"
    path.write_text("".join(line + "\n" for line in log.lines), encoding="utf-8", newline="\n")
    return path
