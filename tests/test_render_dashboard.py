"""Tests for erudition/render.py's Dashboard.md, hot spots and the Stop re-render."""

import datetime as dt
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from erudition import dailynote, git_utils, hooks, installed, lint, render
from erudition.dailynote import VaultGone
from erudition.interface import load_interface
from erudition.manifest import load_manifest
from erudition.render import render_dashboard

NOW = dt.datetime(2026, 12, 5, 9, 14)
TODAY = NOW.date()

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
archive = "04-Archive"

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
action = 30
"""


def _write(root, rel, body):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _day(offset):
    return (TODAY - dt.timedelta(days=offset)).isoformat()


def _project(status="building", blocked="", repo="", objectives="", milestones=""):
    return (
        f"---\ntype: project\nstatus: {status}\nblocked: {blocked}\nrepo: {repo}\n---\n\n"
        f"## Why\nx\n\n## Objectives\n{objectives}\n## Milestones\n{milestones}\n## Decisions\n\n## Links\n"
    )


def _area(objectives):
    return f"---\ntype: area\n---\n\n## Why\nx\n\n## Objectives\n{objectives}\n## Links\n"


def _daily(root, offset, lines):
    day = TODAY - dt.timedelta(days=offset)
    _write(root, f"Daily/{day:%Y-%m}/{day:%Y-%m-%d}.md", "## Log\n" + "\n".join(lines) + "\n")


@pytest.fixture(autouse=True)
def _host(monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "box")


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    code = tmp_path / "code"
    code.mkdir()
    _write(root, "System/note-interface.toml", INTERFACE)
    _write(
        root,
        "System/machines.toml",
        f'[notes]\ninterface = "System/note-interface.toml"\n\n[hosts.box]\nprojects_root = {json.dumps(str(code))}\n',
    )
    return root


def _render(vault, hot_spot_fn=lambda repo: []):
    manifest = load_manifest(vault)
    interface = load_interface(vault, manifest)
    return render_dashboard(vault, interface, manifest, NOW, "box", hot_spot_fn=hot_spot_fn)


def _rows(text):
    rows = [line for line in text.splitlines() if line.startswith("| [[")]
    return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]


def _row(text, name):
    (row,) = [r for r in _rows(text) if r[0].startswith(f"[[{name}]]")]
    return row


# --- row values -------------------------------------------------------------------


def test_row_values(vault):
    objectives = "\n".join(
        [
            "### Now",
            "- [ ] Ship it 📅 2026-12-20",
            "- [ ] Second",
            "### Later",
            "- [ ] Later thing",
            f"- [x] done today ✅ {_day(0)}",
            f"- [x] done at the window's edge ✅ {_day(29)}",
            f"- [x] done just outside ✅ {_day(30)}",
            "- [x] done without a date",
        ]
    )
    milestones = f"- [x] 0.1 ✅ {_day(40)}\n- [x] 0.2 ✅ {_day(10)}\n- [ ] 1.0\n"
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(objectives=objectives, milestones=milestones))
    _daily(vault, 0, ["- [[Alpha]] today (manual)", "- mentions [[Alpha]] mid-line (manual)"])
    _daily(vault, 6, ["- [[01-Projects/Alpha/Alpha|A]] six days back (manual)"])
    _daily(vault, 7, ["- [[Alpha]] seven days back (manual)"])

    row = _row(_render(vault), "Alpha")

    assert row == ["[[Alpha]]", "building", "Ship it 📅 12-20", "3", "2", "2/3", "", _day(0), "2"]


def test_blocked_cell_and_empty_values(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project(status="paused", blocked="waiting on a | pipe"))
    _write(vault, "01-Projects/Gamma/Gamma.md", _project(blocked="[vendor, legal]"))
    text = _render(vault)
    assert "| [[Beta]] | paused | – | 0 | 0 | – | waiting on a \\| pipe | – | 0 |" in text
    assert _row(text, "Gamma")[6] == "vendor, legal"


def test_caution_size_marks_the_name(vault):
    _write(vault, "01-Projects/Big/Big.md", _project() + "x" * 2200)
    assert _row(_render(vault), "Big")[0] == "[[Big]] ⚠"


def test_areas_show_area_or_parked(vault):
    _write(vault, "02-Areas/Japanese/Japanese.md", _area("### Now\n- [ ] Deck\n"))
    _write(vault, "02-Areas/Piano/Piano.md", _area("### Someday\n- [ ] Chopin\n"))
    text = _render(vault)
    assert _row(text, "Japanese")[1:3] == ["area", "Deck"]
    assert _row(text, "Piano")[1] == "parked"


# --- ordering -----------------------------------------------------------------------


def test_ordering(vault):
    _write(vault, "01-Projects/Recent/Recent.md", _project(objectives="### Now\n- [ ] a\n"))
    _write(vault, "01-Projects/Older/Older.md", _project(objectives="### Now\n- [ ] a\n"))
    _write(vault, "01-Projects/Stale/Stale.md", _project(objectives="### Later\n- [ ] a\n"))
    _write(vault, "01-Projects/Never/Never.md", _project(objectives="### Now\n- [ ] a\n"))
    _write(vault, "01-Projects/Quiet/Quiet.md", _project(objectives="### Someday\n- [ ] a\n"))
    _write(vault, "01-Projects/Stuck/Stuck.md", _project(blocked="vendor", objectives="### Now\n- [ ] a\n"))
    _write(vault, "02-Areas/Parked/Parked.md", _area("### Someday\n- [ ] a\n"))
    _daily(vault, 1, ["- [[Recent]] x (manual)"])
    _daily(vault, 5, ["- [[Older]] x (manual)"])
    _daily(vault, 14, ["- [[Stale]] x (manual)", "- [[Parked]] x (manual)"])
    _daily(vault, 13, ["- [[Quiet]] x (manual)"])

    names = [row[0] for row in _rows(_render(vault))]

    assert names == [
        "[[Stuck]]",
        "[[Stale]] (stale)",
        "[[Never]] (stale)",
        "[[Recent]]",
        "[[Older]]",
        "[[Quiet]]",
        "[[Parked]]",
    ]


def test_done_projects_are_never_stale(vault):
    _write(vault, "01-Projects/Old/Old.md", _project(status="done", objectives="### Now\n- [ ] leftover\n"))
    assert _row(_render(vault), "Old")[0] == "[[Old]]"


# --- repo and board -------------------------------------------------------------------

BOARD = """\
## v1: old

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [x](a.md) | ready | – |

## v2: new

| # | Ticket | Status | Depends on |
|---|---|---|---|
| 01 | [one](a.md) | done (local; CI in 10) | – |
| 02 | [two](b.md) | DONE | – |
| 03 | [three](c.md) | ready | 01 |
"""


def test_repo_forms(vault, tmp_path):
    code = tmp_path / "code"
    _write(code, "Ticketed/specs/board.md", BOARD)
    (code / "Plain").mkdir()
    _write(vault, "01-Projects/Ticketed/Ticketed.md", _project(repo="Ticketed", objectives=f"- [x] x ✅ {_day(0)}\n"))
    _write(vault, "01-Projects/Plain/Plain.md", _project(repo="Plain", objectives=f"### Now\n- [ ] p\n- [x] x ✅ {_day(0)}\n"))
    _write(vault, "01-Projects/Hosted/Hosted.md", _project(repo="https://github.com/me/h", objectives="### Now\n- [ ] h\n"))
    _write(vault, "01-Projects/Gone/Gone.md", _project(repo="NotHere", objectives="### Now\n- [ ] g\n"))
    seen = []

    text = _render(vault, hot_spot_fn=lambda repo: seen.append(repo.name) or [("src/a.py", 3)])

    assert _row(text, "Ticketed")[2:5] == ["03 three", "1", "–"]
    assert _row(text, "Plain")[2:5] == ["p", "1", "1"]
    assert _row(text, "Hosted")[2:5] == ["h", "1", "0"]
    assert _row(text, "Gone")[2:5] == ["g", "–", "–"]
    assert sorted(seen) == ["Plain", "Ticketed"]
    assert "- [[Plain]]: `src/a.py` (3)" in text
    assert "[[Hosted]]:" not in text.split("## Hot spots")[1]
    no_root = render.Entry("Plain", "p.md", repo="Plain")
    render._attach_board(no_root, None)
    assert (no_root.repo_missing, no_root.repo_path) == (False, None)


def test_not_migrated_line(vault):
    _write(vault, "01-Projects/Legacy/Overview.md", "x")
    assert "Not migrated: Legacy" in _render(vault)


# --- hot spots --------------------------------------------------------------------------


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
    )


def test_hot_spots_from_a_real_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    for n in range(3):
        _write(repo, "src/busy.py", f"v{n}")
        _write(repo, "specs/board.md", f"v{n}")
        _write(repo, "gone.txt", f"v{n}")
        if n == 0:
            _write(repo, "quiet.md", "once")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", f"c{n}")
    _git(repo, "rm", "-q", "gone.txt")
    _git(repo, "commit", "-q", "-m", "drop")

    assert git_utils.hot_spots(repo) == [("src/busy.py", 3), ("quiet.md", 1)]


def test_hot_spots_without_git_or_repo(tmp_path, monkeypatch):
    assert git_utils.hot_spots(tmp_path) is None  # not a repo

    def missing(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(git_utils.subprocess, "run", missing)
    assert git_utils.hot_spots(tmp_path) is None


def test_hot_spot_failure_renders_a_dash(vault, tmp_path, capsys):
    (tmp_path / "code" / "Plain").mkdir()
    _write(vault, "01-Projects/Plain/Plain.md", _project(repo="Plain"))

    def boom(repo):
        raise RuntimeError("git broke")

    assert "- [[Plain]]: –" in _render(vault, hot_spot_fn=boom)
    assert f"erudition: dashboard git lookup failed for {tmp_path / 'code' / 'Plain'}: git broke" in capsys.readouterr().err
    (vault / render.HOTSPOTS_FILE).unlink()
    assert "- [[Plain]]: –" in _render(vault, hot_spot_fn=lambda repo: None)


def test_hot_spot_cache_is_kept_for_the_day(vault, tmp_path):
    (tmp_path / "code" / "Plain").mkdir()
    _write(vault, "01-Projects/Plain/Plain.md", _project(repo="Plain"))
    calls = []

    def counting(repo):
        calls.append(repo)
        return [("a.py", len(calls))]

    _render(vault, counting)
    text = _render(vault, counting)
    assert len(calls) == 1 and "`a.py` (1)" in text

    cache = json.loads((vault / render.HOTSPOTS_FILE).read_text(encoding="utf-8"))
    cache["date"] = _day(1)
    (vault / render.HOTSPOTS_FILE).write_text(json.dumps(cache), encoding="utf-8")
    assert "`a.py` (2)" in _render(vault, counting)


VIEWS = {"CURRENT.md": render.write_current, "Dashboard.md": render.write_dashboard, "System/Installed.md": installed.write_installed}


def _an_hour_ago(path):
    os.utime(path, (time.time() - 3700,) * 2)


def _write_views(vault):
    manifest = load_manifest(vault)
    for write in VIEWS.values():
        write(vault, load_interface(vault, manifest), manifest, "box")


def test_a_view_is_written_by_way_of_the_workdir(vault, monkeypatch):
    """A kill leaves nothing beside it then, where lint and the next commit would take it along."""
    beside, was = [], os.replace
    dailynote.ensure_workdir(vault / ".erudition")

    def replace(temp, target):
        beside.append(Path(temp).parent == Path(target).parent)
        was(temp, target)

    monkeypatch.setattr(os, "replace", replace)
    _write_views(vault)
    assert beside == [False, False, False]
    assert all((vault / rel).read_text(encoding="utf-8").startswith("# ") for rel in VIEWS)


@pytest.mark.parametrize("committed", [False, True])
def test_what_an_older_release_left_beside_a_view_goes_and_a_persons_note_stays(vault, committed):
    _write_views(vault)
    names = [f"{rel}.tmp" for rel in VIEWS]
    for rel in VIEWS:
        shutil.copyfile(vault / rel, vault / f"{rel}.tmp")
        _an_hour_ago(vault / f"{rel}.tmp")
    _an_hour_ago(_write(vault, "Notes/Dashboard.md.tmp", (vault / "Dashboard.md").read_text(encoding="utf-8")))
    _git(vault, "init", "-q")
    if committed:
        _git(vault, "add", "-A")
        _git(vault, "commit", "-q", "-m", "a Stop")
    _write_views(vault)
    assert [name for name in names if (vault / name).exists()] == []
    assert (vault / "Notes/Dashboard.md.tmp").is_file()
    for words in ("My own words of {}\n# Dashboard (rendered \n", "# My own\n{}\n", "# Dashboard of {}\n"):
        mine = {name: words.format(name) for name in names}
        for name, text in mine.items():
            _an_hour_ago(_write(vault, name, text))
        _write_views(vault)
        assert {name: (vault / name).read_text(encoding="utf-8") for name in names} == mine


def test_what_an_older_release_is_writing_right_now_stays(vault):
    """One that renders beside this renames it in a moment."""
    _write_views(vault)
    for rel in VIEWS:
        shutil.copyfile(vault / rel, vault / f"{rel}.tmp")
    _write_views(vault)
    assert all((vault / f"{rel}.tmp").is_file() for rel in VIEWS)


def test_what_an_older_release_left_of_the_hot_spots_goes(vault, tmp_path):
    (tmp_path / "code" / "alpha").mkdir()
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(repo="alpha"))
    left = _write(vault, ".erudition/hotspots.json.tmp", '{"date": "2026-12-04", "repos": {}}')
    _an_hour_ago(left)
    _render(vault)
    assert (vault / render.HOTSPOTS_FILE).is_file() and not left.exists()


@pytest.mark.parametrize("write", [render.write_current, render.write_dashboard])
def test_a_view_never_makes_a_vault_that_was_moved(vault, tmp_path, write):
    """It went after its notes were read, as it can at the end of a session."""
    (tmp_path / "code" / "Plain").mkdir()
    _write(vault, "01-Projects/Plain/Plain.md", _project(repo="Plain"))
    manifest = load_manifest(vault)
    interface = load_interface(vault, manifest)
    model = render.build_model(vault, interface, manifest)
    vault.rename(tmp_path / "elsewhere")
    with pytest.raises(VaultGone):
        write(vault, interface, manifest, "box", model)
    assert not vault.exists()


# --- staleness and the hooks ---------------------------------------------------------------


def test_dashboard_is_stale(vault):
    interface = load_interface(vault, load_manifest(vault))
    assert render.dashboard_is_stale(vault, interface)  # never rendered

    dashboard = _write(vault, "Dashboard.md", "rendered")
    future = time.time() + 100
    os.utime(dashboard, (future, future))
    assert not render.dashboard_is_stale(vault, interface)

    for rel in ("04-Archive/x.md", ".erudition/x.md", "CURRENT.md", "notes.txt"):
        path = _write(vault, rel, "x")
        os.utime(path, (future + 10, future + 10))
    assert not render.dashboard_is_stale(vault, interface)

    note = _write(vault, "01-Projects/A/A.md", "x")
    os.utime(note, (future + 10, future + 10))
    assert render.dashboard_is_stale(vault, interface)


@pytest.fixture
def hook_env(vault, tmp_path, monkeypatch):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_LOCAL_MEMORY_DIR"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    (vault / "Memory").mkdir(exist_ok=True)
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(objectives="### Now\n- [ ] a\n"))
    return vault


def _hook(capsys, name):
    assert hooks.run_hook_cli(["hook", name], stdin_text="") == 0
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_session_start_writes_the_dashboard(hook_env, capsys):
    _hook(capsys, "session-start")
    text = (hook_env / "Dashboard.md").read_text(encoding="utf-8")
    assert text.startswith("# Dashboard (rendered ") and "| building | a |" in text


def test_stop_without_changes_does_not_rewrite(hook_env, capsys, monkeypatch):
    _hook(capsys, "session-start")
    _hook(capsys, "stop")  # first Stop: lint baseline
    before = (hook_env / "Dashboard.md").stat().st_mtime_ns
    monkeypatch.setattr(render, "write_dashboard", lambda *a, **k: pytest.fail("re-rendered"))

    start = time.perf_counter()
    _hook(capsys, "stop")
    elapsed = time.perf_counter() - start

    assert (hook_env / "Dashboard.md").stat().st_mtime_ns == before
    assert elapsed < 2


def test_stop_after_a_note_changes_rerenders(hook_env, capsys):
    _hook(capsys, "session-start")
    dashboard = hook_env / "Dashboard.md"
    past = time.time() - 100
    os.utime(dashboard, (past, past))
    _write(hook_env, "01-Projects/Alpha/Alpha.md", _project(objectives="### Now\n- [ ] changed\n"))

    _hook(capsys, "stop")

    assert "| building | changed |" in dashboard.read_text(encoding="utf-8")


ALPHA = "01-Projects/Alpha/Alpha.md"


def test_a_stop_reads_each_note_once_for_lint_and_the_dashboard(hook_env, capsys, monkeypatch):
    _hook(capsys, "session-start")
    _write(hook_env, ALPHA, _project(objectives="### Now\n- [ ] changed\n"))
    _dated(hook_env, -100)
    read, read_text = [], Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda path, *a, **k: read.append(path.name) or read_text(path, *a, **k))

    _hook(capsys, "stop")

    assert "| building | changed |" in (hook_env / "Dashboard.md").read_text(encoding="utf-8")
    assert read.count("Alpha.md") == 1


@pytest.mark.own_clock("it is about two writes in one tick of the disk's clock, and a run with pauses has no ticks")
@pytest.mark.parametrize("ago", [0.0, 0.01], ids=["at once", "a tick before"])
@pytest.mark.parametrize("is_whole", [False, True], ids=["fine times", "whole seconds"])
def test_two_writes_that_leave_one_time_are_told_apart_by_a_second_look(hook_env, capsys, monkeypatch, ago, is_whole):
    """The later one comes after lint read the note, within the tick of the disk's times."""
    _hook(capsys, "session-start")
    _write(hook_env, ALPHA, _project(objectives="### Now\n- [ ] changed\n"))
    _dated(hook_env, -100)
    linted = lint.stop_check

    def another_session_writes_after(*args, **kwargs):
        at = time.time() - ago
        at = float(int(at)) if is_whole else int(at * 1000) / 1000 + 0.0005
        os.utime(hook_env / ALPHA, (at, at))
        said = linted(*args, **kwargs)
        _write(hook_env, ALPHA, _project(objectives="### Now\n- [ ] changed again\n"))
        os.utime(hook_env / ALPHA, (at, at))
        return said

    monkeypatch.setattr(lint, "stop_check", another_session_writes_after)
    _hook(capsys, "stop")

    assert "| building | changed again |" in (hook_env / "Dashboard.md").read_text(encoding="utf-8")


def _dated(vault: Path, seconds: float) -> None:
    """Every file as if written that long before now, the Dashboard a while before the notes."""
    at = time.time() + seconds
    for path in vault.rglob("*"):
        if path.is_file():
            os.utime(path, (at, at) if path.name != "Dashboard.md" else (at - 100, at - 100))


def test_a_note_that_changes_after_lint_read_it_is_in_the_dashboard(hook_env, capsys, monkeypatch):
    _hook(capsys, "session-start")
    _write(hook_env, ALPHA, _project(objectives="### Now\n- [ ] changed\n"))
    linted = lint.stop_check

    def another_session_writes_after(*args, **kwargs):
        said = linted(*args, **kwargs)
        _write(hook_env, ALPHA, _project(objectives="### Now\n- [ ] changed again\n"))
        return said

    monkeypatch.setattr(lint, "stop_check", another_session_writes_after)
    _hook(capsys, "stop")

    assert "| building | changed again |" in (hook_env / "Dashboard.md").read_text(encoding="utf-8")


def test_stop_dashboard_failure_goes_to_stderr(hook_env, capsys, monkeypatch):
    monkeypatch.setattr(render, "render_dashboard", lambda *a, **k: 1 / 0)
    payload, err = _hook(capsys, "stop")
    assert "dashboard render skipped: division by zero" in err


def test_session_start_dashboard_failure_warns_and_keeps_current(hook_env, capsys, monkeypatch):
    monkeypatch.setattr(render, "render_dashboard", lambda *a, **k: 1 / 0)
    payload, _ = _hook(capsys, "session-start")
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("# Current (rendered ")
    assert "⚠️ Dashboard.md render failed (division by zero)." in context
