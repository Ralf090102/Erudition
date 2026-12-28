"""End-to-end tests for erudition/digest.py (v3 ticket 07): a temp vault, fixture
transcripts, a temp git repo and a fake summarizer."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from erudition import digest, pending, state
from erudition.digest import Context, run_digest
from erudition.interface import load_interface
from erudition.manifest import AutomationSpec, Manifest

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


def test_heartbeat_touches_lock(tmp_path):
    lock = write(tmp_path / "l", "x")
    old = time.time() - 1000
    os.utime(lock, (old, old))
    ctx = digest.Context(vault=tmp_path, interface=None, spec=AutomationSpec(), projects_root=tmp_path,
                         transcripts_dir=tmp_path, lock_path=lock)
    ctx.heartbeat()
    assert time.time() - lock.stat().st_mtime < 60
