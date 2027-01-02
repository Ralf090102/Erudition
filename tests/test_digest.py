"""End-to-end tests for erudition/digest.py (v3 ticket 07): a temp vault, fixture
transcripts, a temp git repo and a fake summarizer."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

import pytest

from erudition import digest, git_utils, pending, state
from erudition.digest import Context, run_digest
from erudition.interface import load_interface
from erudition.logline import Draft
from erudition.manifest import AutomationSpec, Manifest
from erudition.summarise import SummaryRefused

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""

TEMPLATE = "---\ntype: daily\n---\n\n## Goals\n-\n\n## Log\n-\n\n## Notes\n"

FAKE = r'''
import sys
record = sys.stdin.read()
what = "Fixed the widget fully" if "and more" in record else "Fixed the widget"
what += "".join(f" and {part}" for part in ("the paint", "the screws", "the lid") if part in record)
what += "".join(line.replace("- ", ", ") for line in record.splitlines() if line.startswith("- part "))
print('{"what": "%s", "outcome": "tests pass"}' % what)
'''

WIDGET_SID = "11111111-2222-3333-4444-555555555555"
OTHER_SID = "99999999-8888-7777-6666-555555555555"
VAULT_SID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
ME = "me@example.com"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def transcript(dir: Path, sid: str, cwd: str, ended: str, prompts=("fix the widget",), title="Fix widget") -> Path:
    records = [
        {"type": "user", "sessionId": sid, "cwd": cwd, "timestamp": "2026-12-05T01:00:00Z",
         "message": {"role": "user", "content": p}} for p in prompts
    ]
    records.append({"type": "assistant", "sessionId": sid, "cwd": cwd, "timestamp": ended,
                    "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}})
    records.append({"type": "ai-title", "aiTitle": title, "sessionId": sid})
    path = dir / "slug" / f"{sid}.jsonl"
    write(path, "\n".join(json.dumps(r) for r in records) + "\n")
    old = dt.datetime(2026, 12, 5, 2, 0, tzinfo=dt.timezone.utc).timestamp()
    os.utime(path, (old, old))
    return path


def git(repo, *args, env=None):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                          env={**os.environ, **(env or {})})


@pytest.fixture
def world(tmp_path):
    vault = tmp_path / "Code" / "Notes"
    write(vault / "System/note-interface.toml", INTERFACE)
    write(vault / "Templates/Daily.md", TEMPLATE)
    write(vault / "01-Projects/WidgetApp/WidgetApp.md", "---\ntype: project\n---\n")
    root = tmp_path / "Code"
    repo = root / "Widget"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", ME)
    git(repo, "config", "user.name", "Me")
    git(repo, "config", "commit.gpgsign", "false")
    for n in (1, 2):
        (repo / f"f{n}.txt").write_text(str(n))
        git(repo, "add", "-A")
        when = f"2026-12-05T0{n}:00:00+00:00"
        git(repo, "commit", "-q", "-m", f"Widget commit {n}", env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
    tdir = tmp_path / "transcripts"
    script = write(tmp_path / "fake.py", FAKE)
    spec = AutomationSpec(
        enabled=True,
        projects={"Widget": "WidgetApp", "Notes": "Notes"},
        summarizer=f'"{sys.executable}" "{script}"',
    )
    interface = load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))
    now = dt.datetime(2026, 12, 5, 12, 0, tzinfo=dt.timezone.utc)

    def ctx(**kw):
        return Context(vault=vault, interface=interface, spec=spec, projects_root=root,
                       transcripts_dir=tdir, now=kw.pop("now", now), **kw)

    class W:
        pass

    w = W()
    w.vault, w.root, w.repo, w.tdir, w.ctx, w.interface, w.spec = vault, root, repo, tdir, ctx, interface, spec
    w.widget = transcript(tdir, WIDGET_SID, str(repo), "2026-12-05T03:00:00Z")
    transcript(tdir, OTHER_SID, str(root / "Elsewhere"), "2026-12-05T03:00:00Z")
    transcript(tdir, VAULT_SID, str(vault), "2026-12-05T03:00:00Z")
    return w


def daily_text(w, day="2026-12-05"):
    return (w.vault / f"Daily/{day[:7]}/{day}.md").read_text(encoding="utf-8")


def test_backfill_end_to_end(world):
    report = run_digest(world.ctx(), backfill=True)
    assert report.pending == ["111111112222"]
    assert report.skipped == {"not allowlisted": 2}
    assert report.git_written == 1
    assert report.llm == 1
    local_day = dt.datetime(2026, 12, 5, 3, tzinfo=dt.timezone.utc).astimezone().date().isoformat()
    text = daily_text(world, local_day)
    assert f"- [[WidgetApp]] Fixed the widget → tests pass (auto:session@{digest.os_tag()}) ^111111112222" in text
    assert text.count("(auto:git)") == 1
    assert "- [[WidgetApp]] 2 commits → latest: Widget commit 2 (auto:git) ^git-" in text
    pending_part = text.split("## Log (pending)")[1]
    assert "(auto:git)" not in pending_part
    data = state.load(world.vault)
    assert data["last_run"] == "2026-12-05T12:00:00+00:00"
    assert data["sessions"]["111111112222"]["status"] == "pending"
    assert "sessions: 1 pending" in report.text()
    assert report.git_skipped == {"Notes": "vault"}
    assert "git repos skipped: Notes (vault)" in report.text()
    assert list((world.vault / ".erudition/git-counted").glob("2026-12-0*.json"))
    assert digest.os_tag() in ("mac", "win", "linux")


def test_rerun_resume_approve_discard(world):
    run_digest(world.ctx(), backfill=True)
    again = run_digest(world.ctx(), session_id=WIDGET_SID)
    assert again.skipped == {"unchanged": 1} and again.pending == []
    assert again.llm == 0

    # Resumed: more records, later end -> pending line rewritten in place.
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T04:00:00Z", prompts=("fix", "and more"))
    resumed = run_digest(world.ctx(), session_id=WIDGET_SID)
    assert resumed.updated == ["111111112222"]

    # Its repo leaves the allowlist while the draft is pending: never summarised again.
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T04:30:00Z", prompts=("fix", "and more", "x"))
    ctx = world.ctx()
    ctx.spec = AutomationSpec(enabled=True, projects={"Notes": "Notes"}, summarizer=world.spec.summarizer)
    dropped = run_digest(ctx, session_id=WIDGET_SID)
    assert (dropped.skipped, dropped.llm, dropped.errors) == ({"not allowlisted": 1}, 0, [])

    pending.resolve_pending(world.vault, world.interface, discard=["111111112222"], today=dt.date(2026, 12, 5))
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T05:00:00Z", prompts=("fix", "more", "most"))
    after = run_digest(world.ctx(), session_id=WIDGET_SID)
    assert after.skipped == {"reviewed": 1}
    assert "^111111112222" not in daily_text(world)


def test_approved_is_never_rewritten(world):
    run_digest(world.ctx(), session_id=WIDGET_SID)
    pending.resolve_pending(world.vault, world.interface, approve=["all"], today=dt.date(2026, 12, 5))
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T06:00:00Z", prompts=("x", "y"))
    out = run_digest(world.ctx(), session_id=WIDGET_SID)
    assert out.skipped == {"reviewed": 1}
    assert daily_text(world).count("^111111112222") == 1


def test_dry_run_writes_nothing(world):
    report = run_digest(world.ctx(dry_run=True), backfill=True)
    assert any("pending: - [[WidgetApp]] Fixed the widget" in l for l in report.would_write)
    assert sum("log: " in l for l in report.would_write) == 1
    assert "would write: " in report.text()
    assert not (world.vault / "Daily").exists()
    assert not state.state_path(world.vault).exists()


def test_backfill_skips_quiet_window_and_advances(world):
    fresh = transcript(world.tdir, "12121212-3434-5656-7878-909090909090", str(world.repo), "2026-12-05T11:58:00Z")
    near = dt.datetime(2026, 12, 5, 11, 55, tzinfo=dt.timezone.utc).timestamp()
    os.utime(fresh, (near, near))
    empty = write(world.tdir / "slug" / "00000000-0000-0000-0000-000000000000.jsonl", "")
    os.utime(empty, (near - 3600, near - 3600))
    report = run_digest(world.ctx(), backfill=True)
    assert report.pending == ["111111112222"]
    assert report.skipped["no prompts"] == 1 and report.errors == []
    second = run_digest(world.ctx(now=dt.datetime(2026, 12, 5, 13, 0, tzinfo=dt.timezone.utc)), backfill=True)
    assert second.pending == ["121212123434"]


def test_refused_summary_is_not_written(world, tmp_path):
    script = write(tmp_path / "leak.py", "import sys; sys.stdin.read(); print('{\"what\": \"Mailed me@example.com\"}')")
    world.ctx  # noqa
    ctx = world.ctx()
    ctx.spec = AutomationSpec(enabled=True, projects={"Widget": "WidgetApp"}, summarizer=f'"{sys.executable}" "{script}"')
    report = run_digest(ctx, session_id=WIDGET_SID)
    assert report.refused == ["111111112222 (email)"]
    assert not (world.vault / "Daily").exists()
    assert report.errors == []
    assert state.load(world.vault)["sessions"]["111111112222"]["status"] == "refused"


def test_a_session_of_relayed_messages_only_gets_no_draft(world):
    """Another thread's agent wrote every turn, so its own session reports
    the work; the commits still get their git line."""
    relayed = '[T3 Code: the agent in T3 thread "Plan the widget" sent this message, not the user.]\n\nBuild PR 2.'
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T03:00:00Z", prompts=(relayed, relayed), title="")
    report = run_digest(world.ctx(), backfill=True)
    assert report.pending == [] and report.skipped["no prompts"] == 1
    assert report.git_written == 1
    assert "Log (pending)" not in daily_text(world)


def test_a_draft_the_interface_refuses_is_an_error_and_retried(world):
    write(world.vault / "System/closed.toml", INTERFACE.replace('"auto:session@*", ', ""))
    ctx = world.ctx()
    ctx.interface = load_interface(world.vault, Manifest(notes_interface="System/closed.toml"))
    report = run_digest(ctx, session_id=WIDGET_SID)
    assert [e.split(":")[0] for e in report.errors] == ["111111112222"] and report.skipped == {}
    assert "\n⚠️ 111111112222: " in report.text()
    assert "111111112222" not in state.load(world.vault)["sessions"]

    assert run_digest(world.ctx(), session_id=WIDGET_SID).pending == ["111111112222"]
    state.state_path(world.vault).unlink()
    assert run_digest(world.ctx(), session_id=WIDGET_SID).skipped == {"unchanged": 1}


def test_redacts_before_the_summariser(world, tmp_path):
    seen = tmp_path / "seen.txt"
    script = write(tmp_path / "spy.py", f"import sys; open(r'{seen}','w',encoding='utf-8').write(sys.stdin.read()); print('{{\"what\": \"Did it\"}}')")
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T03:00:00Z",
               prompts=("my key is sk-ant-api03-" + "Fa1KeFa1Ke" * 4 + " and the AcmeCorp deal",))
    ctx = world.ctx()
    ctx.spec = AutomationSpec(enabled=True, projects={"Widget": "WidgetApp"}, deny_terms=("AcmeCorp",),
                              summarizer=f'"{sys.executable}" "{script}"')
    run_digest(ctx, session_id=WIDGET_SID)
    text = seen.read_text(encoding="utf-8")
    assert "[REDACTED:anthropic-key]" in text and "[REDACTED:deny-term]" in text
    assert "Fa1KeFa1Ke" not in text and "AcmeCorp" not in text


# --- the command's guards -------------------------------------------------------


@pytest.fixture
def cli_env(world, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERU_AUTOMATION", "ERUDITION_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(world.vault))
    monkeypatch.setenv("ERUDITION_HOST", "box")
    monkeypatch.chdir(tmp_path)

    def manifest(automation: str):
        write(world.vault / "System/machines.toml", f"""
[notes]
interface = "System/note-interface.toml"

[hosts.box]
projects_root = '{world.root}'
transcripts_dir = '{world.tdir}'

{automation}
""")

    return manifest


def test_cli_off_and_automation_env(cli_env, world, capsys, monkeypatch):
    cli_env("")
    assert digest.run(["--backfill"]) == 0
    assert "automation is off" in capsys.readouterr().out
    cli_env("[automation]\nenabled = true\n")
    assert digest.run(["--backfill"]) == 0
    assert capsys.readouterr().out == "digest: no allowlisted projects ([automation.projects])\n"
    monkeypatch.setenv("ERUDITION_HOST", "laptop")
    assert digest.run(["--backfill"]) == 0
    assert capsys.readouterr().out == "digest: no projects_root for host laptop in the manifest\n"
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("[notes]", "[other]"), encoding="utf-8")
    assert digest.run(["--backfill"]) == 0
    assert capsys.readouterr().out.startswith("digest: the vault declares no note interface")
    monkeypatch.setenv("ERU_AUTOMATION", "1")
    assert digest.run(["--backfill"]) == 0
    assert capsys.readouterr().out == ""


def test_cli_runs_and_json(cli_env, world, capsys):
    cli_env(f"""[automation]
enabled = true
summarizer = '"{sys.executable}" "{world.tdir.parent / 'fake.py'}"'
quiet_minutes = 0
backfill_days = 400

[automation.projects]
Widget = "WidgetApp"
""")
    assert digest.run(["--backfill", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["pending"] == ["111111112222"] and out["git_written"] == 1
    assert not (world.vault / ".erudition" / digest.LOCK_NAME).exists()
    assert digest.run(["--backfill"]) == 0
    assert re.search(r"\] Nothing to digest since 20\d\d-\d\d-\d\dT[\d:.]+\+00:00\.$", capsys.readouterr().out)


def test_cli_lock_held(cli_env, world, capsys):
    cli_env("[automation]\nenabled = true\n[automation.projects]\nWidget = \"WidgetApp\"\n")
    lock = world.vault / ".erudition" / digest.LOCK_NAME
    write(lock, "123")
    assert digest.run(["--backfill"]) == 0
    assert "already running" in capsys.readouterr().out
    assert not (world.vault / "Daily").exists() and not state.state_path(world.vault).exists()


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


@pytest.mark.parametrize("holder, running", [("dead", False), ("alive", True), ("other host", True)])
def test_cli_lock_of_a_dead_run_is_taken_over(cli_env, world, capsys, holder, running):
    """A fresh lock whose run died on this machine doesn't block the next run
    for the 10-minute stale age; a live holder, or one on another host, does."""
    from erudition.manifest import machine_name

    cli_env("[automation]\nenabled = true\n[automation.projects]\nWidget = \"WidgetApp\"\n")
    pid = _dead_pid() if holder == "dead" else os.getpid()
    host = "elsewhere" if holder == "other host" else machine_name()
    write(world.vault / ".erudition" / digest.LOCK_NAME, f"{pid} {host} 1")

    assert digest.run(["--backfill"]) == 0
    assert ("already running" in capsys.readouterr().out) is running


def test_cli_usage(capsys):
    assert digest.run([]) == 2
    assert capsys.readouterr().out.startswith("usage: erudition digest")


def test_git_line_grows_in_place(world):
    run_digest(world.ctx(), backfill=True)
    (world.repo / "f3.txt").write_text("3")
    git(world.repo, "add", "-A")
    when = "2026-12-05T03:30:00+00:00"
    git(world.repo, "commit", "-q", "-m", "Widget commit 3", env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
    later = run_digest(world.ctx(now=dt.datetime(2026, 12, 5, 13, 0, tzinfo=dt.timezone.utc)), backfill=True)
    assert later.git_written == 1
    local_day = dt.datetime(2026, 12, 5, 3, tzinfo=dt.timezone.utc).astimezone().date().isoformat()
    text = daily_text(world, local_day)
    assert text.count("(auto:git)") == 1
    assert "3 commits → latest: Widget commit 3" in text
    again = run_digest(world.ctx(now=dt.datetime(2026, 12, 5, 14, 0, tzinfo=dt.timezone.utc)), backfill=True)
    assert again.git_written == 0 and again.git_duplicate == 1


# --- v9/02: a commit line is never lowered, and the dry run tells the truth ----------------

def _local_day(hour=1):
    return dt.datetime(2026, 12, 5, hour, tzinfo=dt.timezone.utc).astimezone().date().isoformat()


def _seed_line(world, text):
    day = _local_day()
    write(world.vault / f"Daily/{day[:7]}/{day}.md", f"## Log\n{text}\n")
    return day


def test_a_higher_count_already_in_the_daily_is_kept(world):
    """Another machine (or the pre-v9 HEAD-only count) wrote 5; this machine counts 2."""
    day = _local_day()
    line = f"- [[WidgetApp]] 5 commits → latest: Elsewhere (auto:git) ^git-{day.replace('-', '')}-widgetapp"
    _seed_line(world, line)

    report = run_digest(world.ctx(), backfill=True)

    assert (report.git_kept, report.git_written, report.git_duplicate) == (1, 0, 0)
    assert line in daily_text(world, day)
    assert "0 kept" not in report.text() and "1 kept" in report.text()


def test_a_lower_count_in_the_daily_is_raised(world):
    day = _local_day()
    _seed_line(world, f"- [[WidgetApp]] 1 commit → latest: Old (auto:git) ^git-{day.replace('-', '')}-widgetapp")

    report = run_digest(world.ctx(), backfill=True)

    assert (report.git_kept, report.git_written) == (0, 1)
    assert "2 commits → latest: Widget commit 2" in daily_text(world, day)


def test_the_dry_run_reports_what_the_real_run_writes(world):
    day = _local_day()
    _seed_line(world, f"- [[WidgetApp]] 9 commits → latest: Elsewhere (auto:git) ^git-{day.replace('-', '')}-widgetapp")
    (world.repo / "late.txt").write_text("late")
    git(world.repo, "add", "-A")
    when = "2026-12-06T02:00:00+00:00"
    git(world.repo, "commit", "-q", "-m", "Next day", env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
    now = dt.datetime(2026, 12, 6, 12, 0, tzinfo=dt.timezone.utc)
    before = daily_text(world, day)

    dry = run_digest(world.ctx(now=now, dry_run=True), backfill=True)

    assert daily_text(world, day) == before
    assert not (world.vault / ".erudition" / "git-counted").exists()
    git_dry = [w for w in dry.would_write if "(auto:git)" in w]
    assert dry.git_kept == 1

    real = run_digest(world.ctx(now=now), backfill=True)

    assert (real.git_kept, real.git_written) == (1, len(git_dry))
    next_day = dt.datetime(2026, 12, 6, 2, tzinfo=dt.timezone.utc).astimezone().date().isoformat()
    for entry in git_dry:
        date, _, line = entry.partition(" log: ")
        assert line in daily_text(world, date)
    assert any(next_day in w for w in git_dry)
    again = run_digest(world.ctx(now=now, dry_run=True), backfill=True)
    assert [w for w in again.would_write if "(auto:git)" in w] == [] and again.git_duplicate == len(git_dry)


def test_each_failure_is_reported_and_the_run_carries_on(world, monkeypatch):
    """The git and step failures are faked by raising; this proves what the
    report says and that the rest of the run goes on, not why they fail."""
    from erudition import gitsource

    assert run_digest(world.ctx(), session_id="nope").errors == ["no transcript for session nope"]

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    with monkeypatch.context() as mp:
        mp.setattr(digest, "digest_session", boom)
        mp.setattr(gitsource, "git_lines", boom)
        report = run_digest(world.ctx(), backfill=True)
    assert sorted(report.errors) == sorted(
        [f"{sid}.jsonl: RuntimeError: boom" for sid in (WIDGET_SID, OTHER_SID, VAULT_SID)] + ["git: boom"])

    with state.editing(world.vault) as data:
        data["last_run"] = "not a time"
    write(world.vault / "System/closed.toml", INTERFACE.replace(', "auto:git"', ""))
    ctx = world.ctx()
    ctx.interface = load_interface(world.vault, Manifest(notes_interface="System/closed.toml"))
    ctx.spec = AutomationSpec(enabled=True, projects={"Widget": "WidgetApp"},
                              summarizer=f'"{sys.executable}" -c "raise SystemExit(1)"')

    def unwritable(*args, **kwargs):
        raise PermissionError("read-only")

    monkeypatch.setattr(gitsource, "store_counted", unwritable)
    report = run_digest(ctx, backfill=True)
    assert report.since == "2026-12-03T12:00:00+00:00"
    assert report.pending == ["111111112222"] and report.fallback == {"summarizer exited 1": 1}
    assert report.errors == [
        f"git git-{_local_day().replace('-', '')}-widgetapp: Refused: source 'auto:git' is not one of the vault's log sources "
        "(manual, auto:session@*). Nothing written.",
        "git: counted commits not stored (PermissionError)",
    ]


@pytest.fixture
def vault(tmp_path):
    write(tmp_path / "System/note-interface.toml", INTERFACE)
    write(tmp_path / "Templates/Daily.md", "---\ntype: daily\n---\n\n## Log\n-\n\n## Notes\n")
    return tmp_path


@pytest.fixture
def interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


def test_resumed_session_keeps_its_first_day(tmp_path, vault, interface):
    root = tmp_path.parent / f"{tmp_path.name}-code"  # outside the vault
    (root / "Widget").mkdir(parents=True)
    script = write(tmp_path / "fake.py", "import sys; r=sys.stdin.read(); print('{\"what\": \"Did %d things\"}' % r.count('- p'))")
    spec = AutomationSpec(enabled=True, projects={"Widget": "Widget"}, summarizer=f'"{sys.executable}" "{script}"')
    tdir = tmp_path / "t"

    def transcript(ended, n):
        recs = [{"type": "user", "cwd": str(root / "Widget"), "timestamp": "2026-12-05T10:00:00Z",
                 "message": {"content": f"p{i}"}} for i in range(n)]
        recs.append({"type": "assistant", "cwd": str(root / "Widget"), "timestamp": ended,
                     "message": {"content": [{"type": "text", "text": "ok"}]}})
        write(tdir / "s" / "abcdefab-1111-2222-3333-444444444444.jsonl", "\n".join(json.dumps(r) for r in recs))

    ctx = digest.Context(vault=vault, interface=interface, spec=spec, projects_root=root, transcripts_dir=tdir)
    first_end = dt.datetime(2026, 12, 5, 12, 0).astimezone()
    transcript(first_end.isoformat(), 1)
    digest.run_digest(ctx, session_id="abcdefab-1111-2222-3333-444444444444")
    next_day = first_end + dt.timedelta(days=1)
    transcript(next_day.isoformat(), 2)
    report = digest.run_digest(ctx, session_id="abcdefab-1111-2222-3333-444444444444")
    assert report.updated == ["abcdefab1111"]
    first = vault / f"Daily/{first_end:%Y-%m}/{first_end:%Y-%m-%d}.md"
    assert "Did 2 things" in first.read_text(encoding="utf-8")
    assert not (vault / f"Daily/{next_day:%Y-%m}/{next_day:%Y-%m-%d}.md").exists()


def test_work_done_half_past_midnight_goes_to_the_day_that_began(world, in_zone):
    """In UTC it is still the day before, which is how a transcript and git name the time."""
    in_zone("EST-08")
    when = "2026-12-05T16:30:00+00:00"
    (world.repo / "late.txt").write_text("late")
    git(world.repo, "add", "-A")
    git(world.repo, "commit", "-q", "-m", "Late", env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
    transcript(world.tdir, WIDGET_SID, str(world.repo), "2026-12-05T16:30:00Z")

    run_digest(world.ctx(now=dt.datetime(2026, 12, 5, 17, 0, tzinfo=dt.timezone.utc)), backfill=True)

    began = daily_text(world, "2026-12-06")
    assert "Fixed the widget" in began and "1 commit → latest: Late" in began
    assert "Fixed the widget" not in daily_text(world, "2026-12-05")


def test_run_lock_never_removes_another_runs_lock(tmp_path):
    lock = tmp_path / ".erudition" / digest.LOCK_NAME
    with digest._run_lock(tmp_path) as held:
        assert held
        lock.write_text("someone-else", encoding="utf-8")  # a takeover happened
    assert lock.read_text(encoding="utf-8") == "someone-else"
    lock.unlink()
    with digest._run_lock(tmp_path) as held:
        assert held
    assert not lock.exists()


@pytest.mark.parametrize("links", [True, False], ids=["", "on a disk without links"])
def test_one_of_many_runs_gets_the_lock(tmp_path, monkeypatch, links):
    lock, got = tmp_path / ".erudition/digest.lock", []
    if not links:
        monkeypatch.setattr(os, "link", lambda *_: (_ for _ in ()).throw(PermissionError(1, "Operation not permitted")))
    start, over = threading.Barrier(8), threading.Barrier(8)

    def runs():
        start.wait()
        with digest._run_lock(tmp_path) as mine:
            got.append(mine)
            over.wait()

    with ThreadPoolExecutor(8) as pool:
        for done in [pool.submit(runs) for _ in range(8)]:
            done.result(30)
    assert [one for one in got if one] == [lock] and [one.name for one in lock.parent.iterdir()] == [".gitignore"]


def test_the_lock_has_its_runs_name_at_every_step(tmp_path):
    """A run that was killed between making it and writing its name kept every other one out for ten minutes."""
    lock, seen = tmp_path / ".erudition/digest.lock", set()

    def looks(_frame, _event, _given):
        with suppress(OSError):
            seen.add(lock.read_text(encoding="utf-8").partition(" ")[0])
        return looks

    before = sys.gettrace()
    sys.settrace(looks)
    try:
        with digest._run_lock(tmp_path):
            pass
    finally:
        sys.settrace(before)
    assert seen == {str(os.getpid())}


def test_heartbeat_touches_lock(tmp_path):
    lock = write(tmp_path / "l", "x")
    old = time.time() - 1000
    os.utime(lock, (old, old))
    ctx = digest.Context(vault=tmp_path, interface=None, spec=AutomationSpec(), projects_root=tmp_path,
                         transcripts_dir=tmp_path, lock_path=lock)
    ctx.heartbeat()
    assert time.time() - lock.stat().st_mtime < 60


# --- the note decides ---------------------------------------------------------------------------------

DRAFT = WIDGET_SID.replace("-", "")[:12]
LINE = f"- [[WidgetApp]] Fixed the widget → tests pass (auto:session@{digest.os_tag()}) ^{DRAFT}"
LINE_FULLY = LINE.replace("the widget", "the widget fully")
DAILY_TEXT = "---\ntype: daily\n---\n\n## Goals\n-\n\n## Log\n{log}\n\n## Log (pending)\n{waits}\n## Notes\n"


class Killed(BaseException):
    """The process ends there: no `except` of Erudition's takes it."""


class Drafted:
    """One session, whose digests count what the summariser was asked; it isn't asked more than this stand-in answers."""

    def __init__(self, world, monkeypatch) -> None:
        self.world, self.monkeypatch, self.asked, self.meanwhile = world, monkeypatch, 0, lambda: None
        self.daily = world.vault / "Daily/2026-12/2026-12-05.md"
        summarise = digest.summarise

        def asked(*given, **more):
            self.asked += 1
            self.meanwhile()
            return summarise(*given, **more)

        monkeypatch.setattr(digest, "summarise", asked)

    def run(self, **more) -> digest.Report:
        return run_digest(self.world.ctx(**more), session_id=WIDGET_SID)

    def as_before(self) -> None:
        """The state as 0.30.1 leaves it, which doesn't say what the digest wrote."""
        with state.editing(self.world.vault) as data:
            del data["sessions"][DRAFT]["wrote"]

    def goes_on(self, hour: int = 4, *more: str, minute: int = 0) -> None:
        transcript(self.world.tdir, WIDGET_SID, str(self.world.repo), f"2026-12-05T{hour:02}:{minute:02}:00Z", prompts=("fix the widget", "and more", *more))

    def killed(self, before: str) -> None:
        """A run that ends just before the Daily is replaced, or the state after it."""
        replace, written = os.replace, []

        def replaces(source, target, **more):
            name = Path(target).name
            if name == before and (name == self.daily.name or self.daily.name in written):
                raise Killed
            replace(source, target, **more)
            written.append(name)

        with self.monkeypatch.context() as patched:
            patched.setattr(os, "replace", replaces)
            with pytest.raises(Killed):
                self.run()

    def decides(self, **what) -> None:
        pending.resolve_pending(self.world.vault, self.world.interface, today=dt.date(2026, 12, 5), **what)

    def note(self, log: str = "-", waits: str = "") -> None:
        write(self.daily, DAILY_TEXT.format(log=log, waits=f"{waits}\n" if waits else ""))

    def says(self, status: str | None) -> None:
        """The state has that of the draft; None: nothing at all, as when it is deleted."""
        with state.editing(self.world.vault) as data:
            if status is None:
                data["sessions"].pop(DRAFT, None)
            else:
                data["sessions"][DRAFT]["status"] = status

    @property
    def lines(self) -> list[str]:
        """Each line of the note with the draft's id, and where it stands."""
        if not self.daily.exists():
            return []
        found, where = [], ""
        for line in self.daily.read_text(encoding="utf-8").splitlines():
            where = line[3:] if line.startswith("## ") else where
            if DRAFT in line:
                found.append(f"{where}: {line}")
        return found

    @property
    def status(self) -> str | None:
        return state.load(self.world.vault)["sessions"].get(DRAFT, {}).get("status")


@pytest.fixture
def drafted(world, monkeypatch) -> Drafted:
    monkeypatch.setattr(digest, "PATIENCE_SECONDS", 0)
    return Drafted(world, monkeypatch)


WAITS, IN_THE_LOG, WAITS_FULLY = f"Log (pending): {LINE}", f"Log: {LINE}", f"Log (pending): {LINE_FULLY}"
BY_THE_NOTE = {
    ("pending", "waits"): (("pending", [WAITS], 0), ("pending", [WAITS_FULLY], 1)),
    ("pending", "in the Log"): (("approved", [IN_THE_LOG], 0), ("approved", [IN_THE_LOG], 0)),
    ("pending", "nowhere"): (("discarded", [], 0), ("discarded", [], 0)),
    ("pending", "no Daily"): (("pending", [], 0), ("pending", [WAITS_FULLY], 1)),
    ("pending", "held"): (("pending", [WAITS], 0), ("pending", [WAITS], 0)),
    (None, "waits"): (("pending", [WAITS], 0), ("pending", [WAITS_FULLY], 1)),
    (None, "in the Log"): (("approved", [IN_THE_LOG], 0), ("approved", [IN_THE_LOG], 0)),
    (None, "nowhere"): (("pending", [WAITS], 0), ("pending", [WAITS_FULLY], 1)),
    ("approved", "waits"): (("pending", [WAITS], 0), ("pending", [WAITS_FULLY], 1)),
    ("discarded", "waits"): (("pending", [WAITS], 0), ("pending", [WAITS_FULLY], 1)),
    ("approved", "in the Log"): (("approved", [IN_THE_LOG], 0), ("approved", [IN_THE_LOG], 0)),
    ("approved", "nowhere"): (("approved", [], 0), ("approved", [], 0)),
    ("discarded", "nowhere"): (("discarded", [], 0), ("discarded", [], 0)),
}
"""What the state says and where the line is, and for a session that is over and one that went on: what the state says after the
next digest, the lines that are there, and how often the summariser was asked."""


@pytest.mark.parametrize("went_on", [False, True], ids=["over", "went on"])
@pytest.mark.parametrize(("says", "stands"), BY_THE_NOTE, ids=[f"{says or 'nothing'}, {stands}" for says, stands in BY_THE_NOTE])
def test_the_note_decides_what_became_of_a_draft(drafted, held, says, stands, went_on):
    """A state that says nothing is that of a run that was killed right after it had written its draft."""
    if says is None:
        drafted.killed(before="digest-state.json")
        assert drafted.status is None and drafted.lines == [WAITS]
    else:
        drafted.run()
        drafted.says(says)
    if stands == "no Daily":
        drafted.daily.unlink()
    elif stands == "held":
        held.add(drafted.daily.name)
    else:
        drafted.note(**{"waits": {"waits": LINE}, "in the Log": {"log": LINE}, "nowhere": {}}[stands])
    if went_on:
        drafted.goes_on()
    drafted.asked = 0
    errors = drafted.run().errors
    held.clear()
    assert (drafted.status, drafted.lines, drafted.asked) == BY_THE_NOTE[says, stands][went_on]
    assert [WIDGET_SID in one for one in errors] == [True] * (stands == "held")


REWORDED = LINE.replace("Fixed the widget", "Mended the widget by hand")
MEANWHILE = {
    "approved": (lambda one: one.decides(approve=[DRAFT]), "approved", [IN_THE_LOG]),
    "edited": (lambda one: one.decides(edits={DRAFT: "Mended it → it holds"}), "approved",
               [f"Log: - [[WidgetApp]] Mended it → it holds (auto:session@{digest.os_tag()}) ^{DRAFT}"]),
    "discarded": (lambda one: one.decides(discard=[DRAFT]), "discarded", []),
    "moved to the Log by hand": (lambda one: one.note(log=LINE), "approved", [IN_THE_LOG]),
    "deleted by hand": (lambda one: one.note(), "discarded", []),
    "reworded by hand": (lambda one: one.note(waits=REWORDED), "pending", [f"Log (pending): {REWORDED}"]),
}


@pytest.mark.parametrize("what", MEANWHILE)
def test_what_is_decided_while_the_summariser_thinks_stays(drafted, what):
    """It thinks for half a minute, and the draft waits in the note meanwhile."""
    decides, status, lines = MEANWHILE[what]
    drafted.run()
    drafted.goes_on()
    drafted.asked, drafted.meanwhile = 0, lambda: decides(drafted)
    said = {"deleted by hand": "gone from its note", "reworded by hand": "changed by hand"}.get(what, "reviewed")
    assert drafted.run().skipped == {said: 1}
    assert (drafted.status, drafted.lines, drafted.asked) == (status, lines, 1)
    drafted.meanwhile = lambda: None
    drafted.goes_on(5, "and the paint")
    drafted.run()
    assert (drafted.status, drafted.lines, drafted.asked) == (status, lines, 1)


AT_WORK = {
    "a merge of Erudition's": ".erudition/merge-running.json",
    "a merge of somebody else's": ".git/MERGE_HEAD",
    "a rebase": ".git/rebase-merge/done",
    "git that writes": ".git/index.lock",
}


@pytest.mark.parametrize("says", ["pending", None], ids=["told", "killed before the state"])
@pytest.mark.parametrize("what", AT_WORK)
def test_nothing_is_concluded_from_a_daily_that_git_is_writing(drafted, what, says):
    """The half of it that is there ends before the drafts."""
    if says is None:
        drafted.killed(before="digest-state.json")
    else:
        drafted.run()
    git(drafted.world.vault, "init", "-q")
    whole = drafted.daily.read_bytes()
    drafted.daily.write_bytes(whole[:whole.index(b"## Log (pending)")])
    mark = write(drafted.world.vault / AT_WORK[what], "{}")
    drafted.goes_on()
    drafted.asked = 0
    said = drafted.run()
    assert (said.skipped, said.errors, drafted.asked, drafted.status, drafted.lines) == ({"waiting for git": 1}, [], 0, says, [])
    drafted.daily.write_bytes(whole)
    shutil.rmtree(mark.parent) if mark.name == "done" else mark.unlink()
    later = run_digest(drafted.world.ctx(), backfill=True)
    assert (later.updated, drafted.status, drafted.lines, drafted.asked) == ([DRAFT], "pending", [WAITS_FULLY], 1)


@pytest.mark.parametrize("is_there", [True, False], ids=["in its Daily", "without one"])
@pytest.mark.parametrize("what", AT_WORK)
def test_nothing_is_begun_while_git_is_at_work(drafted, what, is_there):
    """What is written into a Daily meanwhile keeps the undoing of a merge that was cut off from bringing back the day's Log."""
    git(drafted.world.vault, "init", "-q")
    if is_there:
        drafted.note()
    mark = write(drafted.world.vault / AT_WORK[what], "{}")
    said = drafted.run()
    assert (said.skipped, drafted.asked, drafted.daily.exists(), drafted.lines) == ({"waiting for git": 1}, 0, is_there, [])
    shutil.rmtree(mark.parent) if mark.name == "done" else mark.unlink()
    assert run_digest(drafted.world.ctx(), backfill=True).pending == [DRAFT] and drafted.lines == [WAITS]


@pytest.mark.parametrize("when", ["as it is read", "only until it was read"])
def test_a_git_that_begins_or_ends_beside_the_reading_is_seen(drafted, monkeypatch, when):
    vault = drafted.world.vault
    drafted.run()
    git(vault, "init", "-q")
    git(vault, "add", "-A")
    whole, lock, standing = drafted.daily.read_bytes(), vault / ".git/index.lock", pending.standing

    def beside_git(*given):
        drafted.daily.write_bytes(whole[:whole.index(b"## Log (pending)")])
        if when == "as it is read":
            lock.touch()
        said = standing(*given)
        if when != "as it is read":
            shutil.copy(vault / ".git/index", lock)
            os.replace(lock, vault / ".git/index")
        drafted.daily.write_bytes(whole)
        return said

    drafted.goes_on()
    with monkeypatch.context() as patched:
        patched.setattr(pending, "standing", beside_git)
        assert drafted.run().skipped == {"waiting for git": 1}
    lock.unlink(missing_ok=True)
    assert run_digest(drafted.world.ctx(), backfill=True).updated == [DRAFT]


@pytest.mark.parametrize(("fails", "waits"), [(subprocess.TimeoutExpired("git", 10), True), (FileNotFoundError("git"), False)], ids=["too slow", "no git"])
def test_a_git_that_cant_be_asked_counts_as_at_work_and_none_doesnt(drafted, monkeypatch, fails, waits):
    drafted.run()
    drafted.note()
    drafted.goes_on()
    asked = []

    def cant(*given, **_):
        asked.append(given)
        raise fails

    monkeypatch.setattr(git_utils, "run_git", cant)
    assert drafted.run().skipped == ({"waiting for git": 1} if waits else {"gone from its note": 1}) and len(asked) == 1
    assert drafted.status == ("pending" if waits else "discarded")


@pytest.mark.parametrize("for_looks", [2, 1000], ids=["for a moment", "for longer"])
def test_a_git_that_is_soon_done_is_waited_for(drafted, monkeypatch, for_looks):
    """A session's end commits the vault too, and its draft would only come with the next one's."""
    monkeypatch.setattr(digest, "PATIENCE_SECONDS", 0.5)
    git(drafted.world.vault, "init", "-q")
    lock, at_rest, looks = write(drafted.world.vault / ".git/index.lock", ""), Context.git_at_rest, []

    def looked(ctx):
        looks.append(ctx)
        if len(looks) > for_looks:
            lock.unlink(missing_ok=True)
        return at_rest(ctx)

    monkeypatch.setattr(Context, "git_at_rest", looked)
    assert drafted.run().pending == ([DRAFT] if for_looks == 2 else [])


@pytest.mark.parametrize("text", ["", "\n \n"])
def test_a_daily_without_any_text_says_nothing(drafted, text):
    drafted.run()
    whole = drafted.daily.read_bytes()
    drafted.daily.write_text(text, encoding="utf-8")
    drafted.goes_on()
    drafted.asked = 0
    assert drafted.run().skipped == {"waiting for its Daily, which is empty": 1} and (drafted.status, drafted.asked) == ("pending", 0)
    drafted.daily.write_bytes(whole)
    assert run_digest(drafted.world.ctx(), backfill=True).updated == [DRAFT] and drafted.lines == [WAITS_FULLY]


def test_a_draft_that_is_gone_isnt_called_reviewed(drafted):
    drafted.run()
    drafted.note()
    for hour in (4, 5):
        drafted.goes_on(hour)
        assert drafted.run().skipped == {"gone from its note": 1}
    drafted.note(waits=REWORDED)
    drafted.goes_on(6)
    assert drafted.run().skipped == {"changed by hand": 1}
    drafted.decides(discard=[DRAFT])
    drafted.goes_on(7)
    assert drafted.run().skipped == {"reviewed": 1}


@pytest.mark.parametrize("went_on", [False, True], ids=["over", "went on"])
@pytest.mark.parametrize("renewed", [False, True], ids=["the first draft", "a renewal"])
def test_words_of_a_person_after_a_run_that_was_killed_stay(drafted, renewed, went_on):
    """The state knew nothing of the line yet, and the digest wrote its own back."""
    if renewed:
        drafted.run()
        drafted.goes_on()
    drafted.killed(before="digest-state.json")
    drafted.note(waits=REWORDED)
    drafted.asked = 0
    for hour in (5, 6):
        if went_on:
            drafted.goes_on(hour)
        assert drafted.run().skipped == {"changed by hand": 1}
        assert drafted.lines == [f"Log (pending): {REWORDED}"] and not drafted.asked


def test_words_of_a_person_stay_after_a_killed_renewal_of_a_draft_of_a_version_before(drafted):
    drafted.run()
    drafted.as_before()
    drafted.goes_on()
    drafted.killed(before="digest-state.json")
    drafted.note(waits=REWORDED)
    drafted.goes_on(5)
    assert drafted.run().skipped == {"changed by hand": 1} and drafted.lines == [f"Log (pending): {REWORDED}"]


@pytest.mark.parametrize("knows", [True, False], ids=["", "first drafted by a version before"])
def test_lines_of_its_own_that_a_merge_kept_become_one_again(drafted, tmp_path, knows):
    """One machine renews its draft, the other writes a draft beside the old line: git's union keeps the old and the new."""
    ours, theirs = drafted.world.vault, tmp_path / "theirs"
    git(ours, "init", "-q", "-b", "main")
    write(ours / ".gitattributes", "Daily/** merge=union\n")
    write(ours / ".gitignore", ".erudition/\n")
    drafted.run()
    if not knows:
        drafted.as_before()
    for at in (ours, theirs):
        if at == theirs:
            git(tmp_path, "clone", "-q", str(ours), str(theirs))
        for key, value in (("user.email", ME), ("user.name", "Me"), ("commit.gpgsign", "false")):
            git(at, "config", key, value)
        if at == ours:
            git(at, "add", "-A")
            git(at, "commit", "-q", "-m", "one draft")
    beside = Draft("WidgetApp", "Other work", "ok", f"auto:session@{digest.os_tag()}", "bbbbbbbbbbbb", "2026-12-05")
    pending.add_pending(theirs, drafted.world.interface, beside)
    git(theirs, "commit", "-q", "-am", "theirs")
    drafted.goes_on()
    drafted.run()
    git(ours, "commit", "-q", "-am", "renewed")
    git(ours, "pull", "-q", "--no-rebase", "--no-edit", str(theirs), "main")
    assert drafted.lines == [WAITS_FULLY, WAITS]
    for hour, more in ((5, "the paint"), (6, "the screws")):
        drafted.goes_on(hour, more)
        assert drafted.run().updated == [DRAFT] and len(drafted.lines) == 1 and more in drafted.lines[0]
    assert "^bbbbbbbbbbbb" in drafted.daily.read_text(encoding="utf-8")


def test_what_it_wrote_is_kept_for_as_many_renewals_as_it_says(drafted, monkeypatch):
    monkeypatch.setattr(digest, "MOST_WRITTEN", 5)
    drafted.run()
    for n in range(digest.MOST_WRITTEN + 3):
        drafted.goes_on(4, f"part {n}", minute=n)
        drafted.run()
    entry = state.load(drafted.world.vault)["sessions"][DRAFT]
    assert len(entry["wrote"]) == digest.MOST_WRITTEN and "Fixed" not in json.dumps(entry)
    assert entry["wrote"][-1] == digest.sum_of(drafted.lines[0].partition(": ")[2]), "the last ones, or its own line looks like a person's"


def test_a_draft_that_a_merge_left_waiting_beside_its_line_in_the_log_is_an_approved_one(drafted):
    """As every other reader takes the note."""
    drafted.run()
    drafted.note(log=LINE, waits=LINE)
    drafted.goes_on()
    drafted.asked = 0
    assert drafted.run().skipped == {"reviewed": 1} and (drafted.status, drafted.asked) == ("approved", 0)


def test_a_decided_draft_whose_daily_is_held_is_no_error(drafted, held):
    drafted.run()
    drafted.decides(approve=[DRAFT])
    drafted.run()
    drafted.goes_on()
    held.add(drafted.daily.name)
    said = drafted.run()
    assert (said.skipped, said.errors) == ({"reviewed": 1}, [])


def test_a_draft_whose_run_was_killed_is_known_though_its_session_logged_itself_since(drafted, monkeypatch):
    drafted.killed(before="digest-state.json")
    drafted.goes_on()
    monkeypatch.setattr(digest, "logged_itself", lambda *_: True)
    drafted.run()
    assert drafted.status == "pending" and len(drafted.lines) == 1


def test_a_decision_right_before_the_draft_is_written_isnt_undone(drafted, monkeypatch):
    drafted.run()
    drafted.goes_on()
    add, decided = pending.add_pending, threading.Thread(target=lambda: drafted.decides(discard=[DRAFT]))

    def adds(*given):
        decided.start()
        decided.join(0.5)
        return add(*given)

    with monkeypatch.context() as patched:
        patched.setattr(pending, "add_pending", adds)
        drafted.run()
    decided.join(20)
    assert (drafted.status, drafted.lines) == ("discarded", [])


def test_that_a_draft_is_gone_is_said_only_once_no_other_writer_is_at_work(drafted, monkeypatch):
    drafted.run()
    drafted.goes_on()
    whole, standing, looked, over = drafted.daily.read_bytes(), pending.standing, threading.Event(), threading.Event()

    def writes():
        with pending.logline.vault_lock(drafted.world.vault):
            drafted.note()
            over.set()
            looked.wait(20)
            drafted.daily.write_bytes(whole)

    def looks(*given):
        said = standing(*given)
        looked.set()
        return said

    monkeypatch.setattr(pending, "standing", looks)
    writer = threading.Thread(target=writes)
    writer.start()
    over.wait(20)
    said = drafted.run()
    writer.join(20)
    assert said.updated == [DRAFT] and drafted.lines == [WAITS_FULLY]


def test_a_refused_draft_that_is_deleted_by_hand_doesnt_come_back(drafted, monkeypatch):
    drafted.run()
    drafted.goes_on()
    with monkeypatch.context() as refusing:
        refusing.setattr(digest, "summarise", lambda *_, **__: SummaryRefused(["token"]))
        drafted.run()
    drafted.note()
    drafted.goes_on(5)
    drafted.run()
    assert (drafted.status, drafted.lines) == ("discarded", [])


def test_a_draft_that_was_found_again_stays_in_its_day_past_midnight(drafted):
    drafted.killed(before="digest-state.json")
    drafted.run()
    transcript(drafted.world.tdir, WIDGET_SID, str(drafted.world.repo), "2026-12-06T19:00:00Z", prompts=("fix the widget", "and more"))
    assert drafted.run().updated == [DRAFT] and drafted.lines == [WAITS_FULLY]
    assert [note.name for note in (drafted.world.vault / "Daily").rglob("*.md")] == [drafted.daily.name]


def test_a_line_that_a_person_changed_stays_word_for_word_until_it_is_decided(drafted):
    drafted.run()
    drafted.note(waits=REWORDED)
    drafted.asked = 0
    for hour in (4, 5):
        drafted.goes_on(hour)
        assert drafted.run().skipped == {"changed by hand": 1}
    assert drafted.lines == [f"Log (pending): {REWORDED}"] and not drafted.asked
    drafted.decides(approve=[DRAFT])
    drafted.goes_on(6)
    drafted.run()
    assert (drafted.status, drafted.lines) == ("approved", [f"Log: {REWORDED}"])


def test_a_draft_of_a_version_before_is_renewed_as_it_was_there(drafted):
    """Its state doesn't say which line the digest wrote. The next one's does."""
    drafted.run()
    drafted.as_before()
    drafted.note(waits=REWORDED)
    drafted.goes_on()
    assert drafted.run().updated == [DRAFT] and drafted.lines == [WAITS_FULLY]
    drafted.note(waits=REWORDED.replace("by hand", "once more"))
    drafted.goes_on(5)
    drafted.run()
    assert drafted.lines == [f"Log (pending): {REWORDED.replace('by hand', 'once more')}"]


@pytest.mark.parametrize("before", ["2026-12-05.md", "digest-state.json"])
@pytest.mark.parametrize("knows_its_line", [True, False])
def test_a_renewal_that_was_killed_isnt_taken_for_a_persons_words(drafted, before, knows_its_line):
    drafted.run()
    if not knows_its_line:
        drafted.as_before()
    drafted.goes_on()
    drafted.killed(before)
    for hour, more in ((5, "the paint"), (7, "the screws")):
        drafted.goes_on(hour, more)
        drafted.killed(before)
        assert drafted.run().skipped.keys() <= {"unchanged"}
        drafted.goes_on(hour + 1, more, "the lid")
        assert drafted.run().updated == [DRAFT]


@pytest.mark.parametrize("before", ["2026-12-05.md", "digest-state.json"], ids=["before its line", "after it"])
def test_a_session_that_goes_on_past_midnight_stays_in_the_first_days_daily_though_its_run_was_killed(drafted, before):
    drafted.killed(before)
    transcript(drafted.world.tdir, WIDGET_SID, str(drafted.world.repo), "2026-12-06T19:00:00Z", prompts=("fix the widget", "and more"))
    drafted.run()
    assert drafted.lines == [WAITS_FULLY] and [note.name for note in (drafted.world.vault / "Daily").rglob("*.md")] == [drafted.daily.name]


def test_two_copies_that_a_merge_left_become_one_again_and_a_persons_words_among_them_stay(drafted):
    drafted.run()
    drafted.note(waits=f"{LINE}\n{LINE}")
    drafted.goes_on()
    assert drafted.run().updated == [DRAFT] and drafted.lines == [WAITS_FULLY]
    drafted.note(waits=f"{LINE_FULLY}\n{REWORDED}")
    drafted.goes_on(5)
    drafted.run()
    assert drafted.lines == [f"Log (pending): {LINE_FULLY}", f"Log (pending): {REWORDED}"]


@pytest.mark.parametrize("how", ["without its id", "into another day"])
def test_a_line_that_a_person_moved_or_unnamed_isnt_written_again(drafted, how):
    drafted.run()
    drafted.note(**({"waits": LINE.rpartition(" ^")[0]} if how == "without its id" else {}))
    if how == "into another day":
        write(drafted.daily.with_name("2026-12-04.md"), DAILY_TEXT.format(log="-", waits=LINE))
    drafted.goes_on()
    drafted.asked = 0
    drafted.run()
    assert (drafted.status, drafted.lines, drafted.asked) == ("discarded", [], 0)


SETTINGS = ["machines.toml", "note-interface.toml"]


@pytest.fixture
def commanded(cli_env, world):
    """The world of a person who types the commands, with one draft that waits."""
    run_digest(world.ctx(), backfill=True)
    cli_env('[automation]\nenabled = true\n[automation.projects]\nWidget = "WidgetApp"\n')
    return world


@pytest.mark.parametrize("command", [[digest, "--backfill"], [pending, "list"], [pending, "discard", DRAFT]], ids=["digest", "list", "discard"])
@pytest.mark.parametrize("name", SETTINGS)
def test_a_command_says_which_file_it_couldnt_read(commanded, held, capsys, command, name):
    module, *args = command
    held.add(name, float("inf"))
    capsys.readouterr()
    assert module.run(args) == 1
    said = capsys.readouterr().out
    assert said.startswith("⚠️ ") and f"{name}: It is being used by another process" in said and said.count("\n") == 1


def test_a_draft_isnt_called_unknown_while_its_daily_cant_be_read(commanded, held):
    held.add("2026-12-05.md", float("inf"))
    said = pending.resolve_pending(commanded.vault, commanded.interface, approve=[DRAFT], today=dt.date(2026, 12, 5)).message()
    assert "No pending line" not in said and f"Not found: {DRAFT}" in said and "1 Daily note couldn't be read" in said and "2026-12-05" not in said
    held.clear()
    assert f"No pending line with id: {DRAFT[:-1]}x" in pending.resolve_pending(
        commanded.vault, commanded.interface, approve=[DRAFT[:-1] + "x"], today=dt.date(2026, 12, 5)).message()


@pytest.mark.parametrize("module", [digest, pending])
def test_a_command_of_a_full_disk_says_so_and_leaves_no_lock(commanded, monkeypatch, capsys, module):
    def full(path, *_given, **_more):
        raise OSError(28, "No space left on device", str(path))

    monkeypatch.setattr(Path, "write_text", full)
    monkeypatch.setattr(os, "fsync", lambda _: full("a note"))
    monkeypatch.setattr(pending.logline, "vault_lock", lambda vault: full(vault / ".erudition/log.lock"))
    before = drafts_of(commanded)
    capsys.readouterr()
    assert module.run(["--backfill"] if module is digest else ["discard", DRAFT]) == 1
    assert "No space left on device" in capsys.readouterr().out
    assert drafts_of(commanded) == before and not (commanded.vault / ".erudition/digest.lock").exists()


def drafts_of(world) -> list[str]:
    return [item.line for item in pending.list_pending(world.vault, world.interface, today=dt.date(2026, 12, 5))[0]]


@pytest.mark.parametrize("is_there", [True, False], ids=["changed by hand", "deleted by hand"])
def test_a_dry_run_writes_nothing_of_what_it_reads_in_the_note(drafted, is_there):
    drafted.run()
    drafted.note(waits=REWORDED if is_there else "")
    drafted.goes_on()
    files = {path: path.read_bytes() for path in drafted.world.vault.rglob("*") if path.is_file()}
    said = drafted.run(dry_run=True)
    assert said.skipped == {"changed by hand" if is_there else "gone from its note": 1} and not said.would_write
    assert {path: path.read_bytes() for path in drafted.world.vault.rglob("*") if path.is_file()} == files


def test_a_decision_stays_known_though_the_summary_that_was_asked_for_meanwhile_is_refused(drafted, monkeypatch):
    drafted.run()
    drafted.goes_on()

    def refuses(*_, **__):
        drafted.decides(discard=[DRAFT])
        return SummaryRefused(["token"])

    monkeypatch.setattr(digest, "summarise", refuses)
    drafted.run()
    assert (drafted.status, drafted.lines) == ("discarded", [])


def test_a_draft_stays_when_its_session_went_on_with_something_that_no_summary_may_say(drafted, monkeypatch):
    drafted.run()
    drafted.goes_on()
    with monkeypatch.context() as refusing:
        refusing.setattr(digest, "summarise", lambda *_, **__: SummaryRefused(["token"]))
        assert drafted.run().refused == [f"{DRAFT} (token)"]
    assert drafted.lines == [WAITS]
    drafted.goes_on(5)
    assert drafted.run().updated == [DRAFT] and drafted.lines == [WAITS_FULLY]
