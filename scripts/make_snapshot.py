"""Personal-mode snapshot: every MCP tool and hook run once on a fixed fixture vault.

    python scripts/make_snapshot.py OUT_DIR [--canary]

Builds a throwaway vault, runs each tool in personal mode (ERUDITION_SCOPE
unset) and writes one normalised output file per call into OUT_DIR: dates
relative to today become <D0>, <D-1>, ..., the temp folder becomes <TMP>,
and search timing notes are dropped. `tests/test_personal_snapshot.py`
compares a fresh run with `tests/fixtures/personal_snapshot/`, which was
generated from the 0.5.4 release (`main`): personal mode must not change.
`--canary` runs the same calls on the leak-canary vault (build_canary_vault);
its snapshot is `tests/fixtures/canary_snapshot/`.

Run it with PYTHONPATH pointing at another checkout to snapshot that
checkout's `erudition` package instead.
"""

from __future__ import annotations

import datetime as dt
import importlib
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

TODAY = dt.date.today()

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"
archive = "04-Archive"

[locations]
"01-Projects/*/{folder}.md" = "project"
"01-Projects/*/*/{folder}.md" = "project"
"02-Areas/*/{folder}.md" = "area"

[types.project]
required = ["type"]

[types.area]
required = ["type"]

[log]
sources = ["manual", "auto:*"]
"""

FILES = {
    "System/machines.toml": '[notes]\ninterface = "System/note-interface.toml"\n',
    "System/note-interface.toml": INTERFACE,
    "Templates/Daily.md": "---\ntype: daily\n---\n\n# {{title}}\n\n## Log\n",
    "Templates/Project.md": "---\ntype: project\n---\n\n## Why\n",
    "01-Projects/Tuncarp/Tuncarp.md": "---\ntype: project\nstatus: building\n---\n\n## Why\nWork.\n",
    "01-Projects/Tuncarp/Amblee/Amblee.md": "---\ntype: project\nstatus: building\n---\n\n## Why\nClient app.\n",
    "01-Projects/Erudition/Erudition.md": "---\ntype: project\nstatus: building\n---\n\n## Why\nMemory server.\n",
    "02-Areas/Fitness/Fitness.md": "---\ntype: area\n---\n\n## Why\nRunning plan.\n",
    "04-Archive/Old/Old.md": "---\ntype: project\n---\n\nRunning shoes, archived.\n",
    "Memory/user_profile.md": "---\nname: user_profile\n---\n\nPersonal profile.\n",
    "Memory/MEMORY.md": "- [Profile](user_profile.md): who\n",
    "Memory/threads.md": "- one open thread\n",
}


def _daily(offset: int, log: list[str], pending: list[str]) -> tuple[str, str]:
    day = TODAY - dt.timedelta(days=offset)
    body = f"---\ntype: daily\n---\n\n# {day.isoformat()}\n\n## Log\n" + "".join(f"{x}\n" for x in log)
    if pending:
        body += "\n## Log (pending)\n" + "".join(f"{x}\n" for x in pending)
    return f"Daily/{day.isoformat()}.md", body


DAILIES = [
    _daily(0, ["- [[Tuncarp]] kickoff (manual)", "- [[Fitness]] ran 5k (manual)"],
           ["- [[Tuncarp]] drafted brief (auto:session) ^aaaa1111",
            "- [[Fitness]] stretched (auto:session) ^bbbb2222"]),
    _daily(1, ["- [[Amblee]] fixed deploy (manual)"], []),
    _daily(3, ["- [[Erudition]] planned v5 (manual)"], ["- [[Erudition]] old draft (auto:session) ^cccc3333"]),
]


def build_vault(root: Path) -> None:
    for rel, text in list(FILES.items()) + DAILIES:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


CANARY_MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[bootstrap]
claude_md_import = "System/Claude/CLAUDE.md"
skills_dir = "System/Claude/skills"

[scopes]
shared = ["Memory/writing.md", "Templates"]
skills = ["tdd"]
claude_md = "System/Claude/CLAUDE.scope.md"

[scopes.tuncarp]
notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]
config_dir = "~/.claude-tuncarp/.claude"
"""

CANARY_RENDER = '\n[render]\ncurrent = "Memory/CURRENT.md"\ndashboard = "Dashboard.md"\n'

CANARY_FILES = {
    "System/machines.toml": CANARY_MANIFEST,
    "System/note-interface.toml": INTERFACE + CANARY_RENDER,
    "System/Claude/CLAUDE.md": "# Global\nCANARY-claude-md-7f3a\n",
    "System/Claude/CLAUDE.scope.md": "# Work ({scope})\nNotes:\n{notes}\nProjects: {projects}\n",
    "System/Claude/skills/tdd/SKILL.md": "---\nname: tdd\n---\n\nTest first.\n",
    "System/Claude/skills/private-skill/SKILL.md": "---\nname: private-skill\n---\n\nCANARY-skill-7f3a\n",
    "02-Areas/Fitness/Fitness.md": (
        "---\ntype: area\nsecret: CANARY-frontmatter-7f3a\n---\n\n# CANARY-heading-7f3a\n\n"
        "## Why\nRunning plan. CANARY-area-7f3a\n"
    ),
    "05-Self/x.md": "Journal. CANARY-self-7f3a\n",
    "00-Inbox/Side.md": "Side idea. CANARY-inbox-7f3a\n",
    "01-Projects/Personal/Personal.md": "---\ntype: project\nstatus: building\n---\n\n## Why\nCANARY-project-7f3a\n",
    "Memory/user_profile.md": "---\nname: user_profile\n---\n\nPersonal profile. CANARY-profile-7f3a\n",
    "Memory/threads.md": "- one open thread CANARY-threads-7f3a\n",
    "Memory/CURRENT.md": "# Current\nCANARY-current-7f3a\n",
    "Dashboard.md": "# Dashboard\nCANARY-dashboard-7f3a\n",
    "04-Archive/old.md": "Archived. CANARY-archive-7f3a\n",
    "Memory/writing.md": "Write plainly. ALLOWED-shared-7f3a\n",
    "01-Projects/Tuncarp/Tuncarp.md": (
        "---\ntype: project\nstatus: building\n---\n\n## Why\nWork. ALLOWED-notes-7f3a\n\n"
        "## Objectives\n### Now\n- [ ] onboard ALLOWED-objective-7f3a\n"
    ),
    "00-Inbox/Tuncarp/brief.md": "Client brief. ALLOWED-inbox-7f3a\n",
}

CANARY_DAILY_LOG = ["- [[Amblee]] ALLOWED-log-7f3a (manual)", "- [[Personal]] CANARY-log-7f3a (manual)"]
CANARY_DAILY_PENDING = ["- [[Personal]] CANARY-pending-7f3a (auto:session) ^dddd4444"]


def build_canary_vault(root: Path) -> None:
    """The snapshot vault plus a `tuncarp` scope, `CANARY-<place>-7f3a`
    markers in every place the scope must not see and `ALLOWED-<place>-7f3a`
    markers in the places it may (v5 ticket 07)."""
    build_vault(root)
    for rel, text in CANARY_FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    daily = root / f"Daily/{TODAY.isoformat()}.md"
    text = daily.read_text(encoding="utf-8")
    log, pending = text.split("\n## Log (pending)\n")
    text = (log + "".join(f"{x}\n" for x in CANARY_DAILY_LOG) + "\n## Log (pending)\n" + pending
            + "".join(f"{x}\n" for x in CANARY_DAILY_PENDING))
    daily.write_text(text, encoding="utf-8", newline="\n")


def calls(server) -> list[tuple[str, object]]:
    """(name, thunk) per tool call, in order; later calls see earlier writes."""
    return [
        ("read_note_project", lambda: server.read_note("01-Projects/Tuncarp/Tuncarp.md")),
        ("read_note_area", lambda: server.read_note("02-Areas/Fitness/Fitness.md")),
        ("read_note_missing", lambda: server.read_note("02-Areas/Nope.md")),
        ("list_notes_root", lambda: server.list_notes("")),
        ("list_notes_projects", lambda: server.list_notes("01-Projects")),
        ("list_notes_missing", lambda: server.list_notes("02-Nope")),
        ("search_running", lambda: server.search_notes("Running")),
        ("search_running_archive", lambda: server.search_notes("Running", include_archive=True)),
        ("search_folder", lambda: server.search_notes("Why", folder="01-Projects")),
        ("search_none", lambda: server.search_notes("zzzznothing")),
        ("rebuild_index", lambda: server.rebuild_search_index()),
        ("write_note_dry", lambda: server.write_note("00-Inbox/idea.md", "# Idea\n", dry_run=True)),
        ("write_note", lambda: server.write_note("00-Inbox/idea.md", "# Idea\n- [x] done\n")),
        ("write_note_exists", lambda: server.write_note("00-Inbox/idea.md", "# Again\n")),
        ("append_to_note", lambda: server.append_to_note("00-Inbox/idea.md", "- more\n")),
        ("str_replace", lambda: server.str_replace_in_note("00-Inbox/idea.md", "# Idea", "# Idea 2")),
        ("str_replace_missing", lambda: server.str_replace_in_note("00-Inbox/idea.md", "nope", "x")),
        ("append_log_line", lambda: server.append_log_line("Amblee", "shipped", "live")),
        ("append_log_line_unknown", lambda: server.append_log_line("Nobody", "thing")),
        ("list_pending", lambda: server.list_pending()),
        ("resolve_pending_unknown", lambda: server.resolve_pending(approve=["zzzz"])),
        ("resolve_pending_edit", lambda: server.resolve_pending(edits={"aaaa1111": "wrote the brief"})),
        ("resolve_pending_all", lambda: server.resolve_pending(discard=["all"])),
        ("list_pending_after", lambda: server.list_pending()),
        ("list_memory_types", lambda: server.list_memory_types()),
        ("save_memory", lambda: server.save_memory(
            "feedback", "Short replies", "keep it short", "Be brief (stated 2026-01-01)", sessions="s1")),
        ("sync_memory", lambda: server.sync_memory()),
        ("read_today", lambda: server.read_note(f"Daily/{TODAY.isoformat()}.md")),
    ]


def hook_calls(vault: Path) -> list[tuple[str, object]]:
    """(name, thunk) per hook run; each returns the exit code line, then stdout."""
    import contextlib
    import io
    import json

    from erudition import hooks

    def hook(*argv: str, stdin: dict | None = None):
        def call() -> str:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = hooks.run_hook_cli(["hook", *argv], stdin_text=json.dumps(stdin or {}))
            return f"exit {code}\n{out.getvalue()}"

        return call

    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(vault / "x.md")}}
    push = {"tool_name": "Bash", "tool_input": {"command": " ".join(["git", "push", "--" + "force"])}}
    return [
        ("hook_session_start", hook("session-start", stdin={"cwd": str(vault)})),
        ("hook_stop", hook("stop", stdin={"cwd": str(vault)})),
        ("hook_stop_again", hook("stop", stdin={"cwd": str(vault)})),
        ("hook_session_end", hook("session-end", stdin={"session_id": "s1", "cwd": str(vault)})),
        ("hook_ticket_gate", hook("ticket-gate", stdin=edit)),
        ("hook_git_guard", hook("git-guard", stdin=push)),
    ]


def normalise(text: str, tmp: Path) -> str:
    text = text.replace("\r\n", "\n")
    # platform: macOS temp folders resolve through /private, Windows ones from 8.3 short names.
    for path in (tmp.resolve(), tmp):
        for form in (str(path), path.as_posix(), str(path).replace("\\", "\\\\")):
            text = text.replace(form, "<TMP>")
    text = re.sub(r"<TMP>[\\/]\S*", lambda m: m.group(0).replace("\\", "/"), text)
    for back in range(0, 8):
        day = TODAY - dt.timedelta(days=back)
        token = f"<D-{back}>" if back else "<D0>"
        text = text.replace(day.isoformat(), token)
        text = text.replace(f"- {day:%m-%d} [[", f"- {token} [[")
    text = re.sub(r"(<D0>|<D-\d>) \d\d:\d\d", r"\1 <HM>", text)
    text = re.sub(r"\n\n\(Took \d+ms across .*?\)$", "", text, flags=re.DOTALL)
    return _sorted_hits(text)


def _sorted_hits(text: str) -> str:
    """A search result with its hits in path order: FTS5 returns hits of
    equal rank in no fixed order, which differs between platforms."""
    if not text.startswith("Found ") or "\n\n" not in text:
        return text
    head, body = text.split("\n\n", 1)
    return head + "\n\n" + "\n\n".join(sorted(body.split("\n\n")))


def run(out: Path, canary: bool = False) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="erudition-snapshot-"))
    try:
        vault, home = tmp / "vault", tmp / "home"
        home.mkdir()
        (build_canary_vault if canary else build_vault)(vault)
        for name in list(os.environ):
            if name.startswith("ERUDITION_"):
                del os.environ[name]
        os.environ.update({
            "ERUDITION_VAULT_PATH": str(vault),
            "ERUDITION_LOCAL_MEMORY_DIR": str(tmp / "local-memory"),
            "ERUDITION_HOST": "snap",
            "HOME": str(home),
            "USERPROFILE": str(home),
        })
        import erudition.server as server

        server = importlib.reload(server)
        print(f"snapshot of {Path(server.__file__).parent}", file=sys.stderr)
        out.mkdir(parents=True, exist_ok=True)
        for name, call in calls(server) + hook_calls(vault):
            result = call()
            (out / f"{name}.txt").write_text(normalise(str(result), tmp) + "\n", encoding="utf-8", newline="\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    canary = "--canary" in args
    args = [a for a in args if a != "--canary"]
    if len(args) != 1:
        raise SystemExit(__doc__)
    run(Path(args[0]), canary)
