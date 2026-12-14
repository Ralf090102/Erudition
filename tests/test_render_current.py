"""Tests for erudition/render.py's CURRENT.md and the SessionStart hook that writes it."""

import datetime as dt
import json

import pytest

from erudition import hooks, lint, render
from erudition.interface import load_interface
from erudition.manifest import load_manifest
from erudition.render import parse_board, render_current

NOW = dt.datetime(2026, 12, 5, 9, 14)

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
memory = "Memory"
threads = "Memory/threads.md"

[locations]
"01-Projects/*/{folder}.md" = "project"
"02-Areas/*/{folder}.md" = "area"

[types.project]
required = ["type", "status", "blocked"]
tier = "note"

[types.area]
required = ["type"]
tier = "note"

[tiers.note]
ideal = 1
caution = 2
action = 3

[exempt]
paths = ["Memory/"]
"""


def _write(root, rel, body):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _project(status="building", blocked="", repo="", objectives="", extra=""):
    return (
        f"---\ntype: project\nstatus: {status}\nblocked: {blocked}\nrepo: {repo}\n---\n\n"
        f"## Why\nx\n\n## Objectives\n{objectives}\n## Decisions\n{extra}\n## Links\n"
    )


def _area(objectives):
    return f"---\ntype: area\n---\n\n## Why\nx\n\n## Objectives\n{objectives}\n## Links\n"


BOARD = """\
# Board

## v1: first

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [a](v1/a.md) | ready | – |

## v2: second

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [interface](v2/01.md) | done (local) | – |
| 02 | [search](v2/02.md) | ready | 01 |
| 03 | [log](v2/03.md) | draft | 01 |
"""


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    code = tmp_path / "code"
    _write(root, "System/note-interface.toml", INTERFACE)
    _write(
        root,
        "System/machines.toml",
        f'[notes]\ninterface = "System/note-interface.toml"\n\n[hosts.box]\nprojects_root = {json.dumps(str(code))}\n',
    )
    _write(
        root,
        "Memory/threads.md",
        "---\nname: threads\n---\n\n- **Thread one** is open.\n- Thread two.\n",
    )

    _write(root, "01-Projects/Building/Building.md", _project(
        objectives="### Now\n- [ ] Ship the CLI 📅 2026-12-20\n- [ ] Write docs\n### Later\n- [ ] More\n- [x] Old ✅ 2026-11-30\n"))
    _write(root, "01-Projects/Stuck/Stuck.md", _project(status="paused", blocked="waiting on X", objectives="### Now\n- [ ] Hidden next\n"))
    _write(root, "01-Projects/Resting/Resting.md", _project(status="paused", objectives="### Later\n- [ ] Someday maybe\n"))
    _write(root, "01-Projects/Finished/Finished.md", _project(status="done"))
    _write(root, "01-Projects/Ticketed/Ticketed.md", _project(repo="Ticketed", objectives="### Now\n- [ ] Ignored for the board\n"))
    _write(code, "Ticketed/specs/board.md", BOARD)
    _write(root, "01-Projects/Elsewhere/Elsewhere.md", _project(repo="NotCloned", objectives="### Now\n- [ ] x\n"))
    _write(root, "01-Projects/Hosted/Hosted.md", _project(repo="https://github.com/me/hosted", objectives="### Now\n- [ ] Push\n"))
    _write(root, "01-Projects/Legacy/Overview.md", "old style")
    _write(root, "01-Projects/Untyped/Untyped.md", "# no frontmatter\n")

    _write(root, "02-Areas/Japanese/Japanese.md", _area("### Now\n- [ ] N5 deck\n### Someday\n- [ ] Live there\n"))
    _write(root, "02-Areas/Piano/Piano.md", _area("### Someday\n- [ ] Learn Chopin\n"))
    _write(root, "02-Areas/Quiet/Quiet.md", _area("### Later\n- [ ] Something\n"))

    def daily(day, lines):
        _write(root, f"Daily/{day:%Y-%m}/{day:%Y-%m-%d}.md", "## Goals\n-\n\n## Log\n" + "\n".join(lines) + "\n\n## Notes\n- not log\n")

    daily(dt.date(2026, 11, 28), ["- [[Building]] seven days back, too old (manual)"])
    daily(dt.date(2026, 11, 29), ["- [[Building]] six days back (manual)"])
    daily(dt.date(2026, 11, 30), ["- [[Building]] five days back (manual)"])
    daily(dt.date(2026, 12, 3), ["- [[02-Areas/Japanese/Japanese|JP]] studied → 20 cards (manual)"])
    daily(dt.date(2026, 12, 5), [f"- [[Building]] step {i} (auto:git) ^abc{i}" for i in range(9)] + ["-"])
    return root


def _render(vault, **kwargs):
    manifest = load_manifest(vault)
    interface = load_interface(vault, manifest)
    return render_current(vault, interface, manifest, NOW, "box", **kwargs)


@pytest.fixture(autouse=True)
def _host(monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "box")


EXPECTED = """\
# Current (rendered 2026-12-05 09:14, box)

## Open threads
- **Thread one** is open.
- Thread two.

## Projects
- [[Stuck]] paused · blocked: waiting on X
- [[Building]] building · next: Ship the CLI 📅 12-20 · 3 open
- [[Elsewhere]] building · next: x · – open
- [[Hosted]] building · next: Push · 1 open
- [[Ticketed]] building · next: 02 search · 2 open
- [[Resting]] paused · 1 open
Not migrated: Legacy, Untyped

## Areas
- [[Japanese]] next: N5 deck · last log 2d ago
- [[Quiet]] no log yet
Parked: Piano

## Recent (7 days)
- 12-05 [[Building]] step 8 (auto:git)
- 12-05 [[Building]] step 7 (auto:git)
- 12-05 [[Building]] step 6 (auto:git)
- 12-05 [[Building]] step 5 (auto:git)
- 12-05 [[Building]] step 4 (auto:git)
"""


def test_snapshot(vault):
    assert _render(vault) == EXPECTED


def test_recent_keeps_seven_days_newest_first(vault):
    _write(vault, "Daily/2026-12/2026-12-05.md", "## Log\n- [[Building]] today (manual)\n")
    recent = _render(vault).split("## Recent (7 days)\n", 1)[1].splitlines()
    assert recent == [
        "- 12-05 [[Building]] today (manual)",
        "- 12-03 [[02-Areas/Japanese/Japanese|JP]] studied → 20 cards (manual)",
        "- 11-30 [[Building]] five days back (manual)",
        "- 11-29 [[Building]] six days back (manual)",
    ]


def test_recent_cuts_long_lines_at_a_word(vault):
    words = " ".join(f"word{i}" for i in range(40))
    _write(vault, "Daily/2026-12/2026-12-05.md", f"## Log\n- [[Building]] {words} (manual)\n- [[Building]] short (manual)\n")
    recent = _render(vault).split("## Recent (7 days)\n", 1)[1].splitlines()
    long_line = recent[1]
    assert recent[0] == "- 12-05 [[Building]] short (manual)"
    assert long_line.startswith("- 12-05 [[Building]] word0 word1")
    assert long_line.endswith("…")
    assert len(long_line.removeprefix("- 12-05 ")) <= 120
    assert long_line.removesuffix("…").split()[-1].startswith("word")
    assert long_line.removesuffix("…").split()[-1] in words.split()


def test_not_migrated_line_is_omitted_when_empty(vault):
    for name in ("Legacy", "Untyped"):
        for path in (vault / "01-Projects" / name).iterdir():
            path.unlink()
        (vault / "01-Projects" / name).rmdir()
    assert "Not migrated" not in _render(vault)


def test_action_tier_file_and_lint_counts_head_the_render(vault):
    big = _project(objectives="### Now\n- [ ] a\n", extra="- decision\n" * 400)
    _write(vault, "01-Projects/Building/Building.md", big)
    lint.write_state(vault, [lint.Finding("error", "x.md", "L6", "m"), lint.Finding("warn", "y.md", "L7", "m")], {})

    lines = _render(vault).splitlines()
    assert lines[1].startswith("⚠ Action: 01-Projects/Building/Building.md is ")
    assert lines[1].endswith("KB (options: spill Decisions, trim, or accept)")
    assert lines[2] == "Lint: 1 error, 1 warning (erudition lint)"
    assert lines[3] == ""


def test_render_past_its_own_action_tier_warns_first(vault):
    _write(vault, "System/note-interface.toml", INTERFACE + '\n[tiers."CURRENT.md"]\nideal = 0.1\ncaution = 0.2\naction = 0.3\n')
    lines = _render(vault).splitlines()
    assert lines[1].startswith("⚠ Action: CURRENT.md is ")


def test_missing_threads_read_as_none_and_unreadable_threads_fail_the_render(vault):
    """A folder at the threads path stands in for a file that exists and
    can't be read; the session-start hook turns the error into its
    "render failed" line."""
    (vault / "Memory/threads.md").unlink()
    assert "## Open threads\n- none\n" in _render(vault)

    (vault / "Memory/threads.md").mkdir()
    with pytest.raises(OSError):
        _render(vault)


def test_parse_board_reads_the_newest_table():
    board = parse_board(BOARD)
    assert (board.version, board.open, board.next) == ("v2", 2, "02 search")


def test_parse_board_all_done_and_garbage():
    assert parse_board(BOARD.replace("| ready |", "| done |").replace("| draft |", "| done x |")).next is None
    assert parse_board("# nothing here") is None
    later = "\n## Notes\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## Later\nprose\n"
    assert parse_board(BOARD + later) == parse_board(BOARD)


# --- the SessionStart hook -----------------------------------------------------------


@pytest.fixture
def hook_env(vault, tmp_path, monkeypatch):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_SESSION_START_NOTE"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    return vault


def _session_start(capsys):
    assert hooks.run_hook_cli(["hook", "session-start"], stdin_text="") == 0
    payload = json.loads(capsys.readouterr().out)
    return payload["hookSpecificOutput"]["additionalContext"] if payload else ""


def test_hook_writes_and_injects_current(hook_env, capsys):
    context = _session_start(capsys)

    written = (hook_env / "CURRENT.md").read_text(encoding="utf-8")
    assert written.startswith("# Current (rendered ")
    assert context.startswith(written.rstrip("\n"))
    assert "- [[Building]] building" in context


def test_hook_render_failure_injects_the_last_render(hook_env, capsys, monkeypatch):
    _write(hook_env, "CURRENT.md", "# Current (old render)\n")
    monkeypatch.setattr(render, "render_current", lambda *a, **k: 1 / 0)

    context = _session_start(capsys)

    assert context.startswith("# Current (old render)")
    assert "⚠️ CURRENT.md render failed (division by zero); this is the last render." in context
    assert (hook_env / "CURRENT.md").read_text(encoding="utf-8") == "# Current (old render)\n"


def test_hook_render_failure_without_a_last_render_injects_threads(hook_env, capsys, monkeypatch):
    monkeypatch.setattr(render, "render_current", lambda *a, **k: 1 / 0)

    context = _session_start(capsys)

    assert "- **Thread one** is open." in context
    assert "showing open threads only" in context
    assert not (hook_env / "CURRENT.md").exists()


def test_hook_without_interface_injects_session_start_note(hook_env, capsys):
    _write(hook_env, "System/machines.toml", "")
    _write(hook_env, "Memory/CURRENT.md", "Hand-written checkpoint.\n")

    context = _session_start(capsys)

    assert context == "Hand-written checkpoint.\n"
    assert not (hook_env / "CURRENT.md").exists()


def test_hook_with_a_broken_interface_warns_and_falls_back(hook_env, capsys):
    _write(hook_env, "System/note-interface.toml", "[types\n")
    _write(hook_env, "Memory/CURRENT.md", "Hand-written checkpoint.\n")

    context = _session_start(capsys)

    assert context.startswith("Hand-written checkpoint.")
    assert "note-interface.toml" in context
