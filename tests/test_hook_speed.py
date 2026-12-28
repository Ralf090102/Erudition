"""`scripts/hook_speed.py`: what the hooks and the page's server cost on a machine (v23/08). The transcripts, the installed
program and the server are made up here, in the shapes that Claude Code, `ps` and `erudition ui --stats` have; that the
numbers of the real ones are right is shown by hand on each machine (specs/v23/evidence/before.md)."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest

import page_world

SCRIPT = Path(__file__).parents[1] / "scripts" / "hook_speed.py"
_spec = importlib.util.spec_from_file_location("hook_speed", SCRIPT)
assert _spec is not None and _spec.loader is not None
hook_speed = importlib.util.module_from_spec(_spec)
sys.modules["hook_speed"] = hook_speed
_spec.loader.exec_module(hook_speed)

NAMES = ("Secret-Bakery", "acme", "north")
"""A project's folder, an account and a machine that the made-up files name."""


def attached(uuid: str, at: str, event: str, hook: str, ms: object, **more: object) -> dict:
    return {"type": "attachment", "uuid": uuid, "timestamp": at, "attachment": {
        "type": "hook_success", "hookName": event, "hookEvent": event, "command": f"erudition hook {hook} --scope acme", "durationMs": ms, **more}}


def stopped(uuid: str, at: str, *them: tuple[str, object]) -> dict:
    return {"type": "system", "subtype": "stop_hook_summary", "uuid": uuid, "timestamp": at, "hookInfos": [
        {"command": command, "durationMs": ms} for command, ms in them]}


@pytest.fixture
def account(tmp_path, monkeypatch) -> Path:
    """An account's config folder, and a home whose `erudition` is made up."""
    folder = tmp_path / ".claude-acme"
    (folder / "projects" / "-code-Secret-Bakery").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


def transcript(account: Path, name: str, *records: dict) -> None:
    (account / "projects" / "-code-Secret-Bakery" / f"{name}.jsonl").write_text(
        "".join(json.dumps(one) + "\n" for one in records) + '{"type": "attachment", "durationMs": 5, "hook', encoding="utf-8")


def said(capsys, *argv: str) -> tuple[int, str]:
    code = hook_speed.main(list(argv))
    captured = capsys.readouterr()
    told = captured.out + captured.err
    assert not [name for name in (*NAMES, str(Path.home()), Path.home().name) if name in told], told
    return code, told


# --- what Claude Code wrote down --------------------------------------------------------------------------


def test_the_real_times_are_counted_once_in_the_days_that_were_asked_for(account, capsys):
    noon = "2026-03-{:02}T12:00:00.000Z".format
    transcript(account, "one", *(attached(f"u{n}", noon(5), "SessionStart", "session-start", n * 100) for n in range(1, 21)),
               stopped("s1", noon(6), ("erudition hook stop --scope acme", 400), ("another-tool --at-stop", 9_000)),
               attached("late", noon(9), "SessionStart", "session-start", 90_000), attached("early", noon(1), "SessionStart", "session-start", 90_000),
               attached("none", noon(5), "SessionStart", "session-start", None),
               {**attached("fork", noon(5), "SessionStart", "session-start", 70_000), "timestamp": None})
    transcript(account, "resumed", *(attached(f"u{n}", noon(5), "SessionStart", "session-start", n * 100) for n in range(1, 21)),
               stopped("s1", noon(6), ("erudition hook stop --scope acme", 400)), stopped("s2", noon(7), ('"C:\\bin\\erudition.exe" hook stop', 600)))
    code, told = said(capsys, "--real", "--days", "4", "--until", "2026-03-08")
    assert code == 0, told
    rows = dict(re.findall(r"^  (\S+) +(\d.*)$", told, re.M))
    assert rows == {"session-start": "20 times, median 1050 ms, 95th percentile 1900 ms, together 21.0 s", "stop": "2 times, median 500 ms, 95th percentile 600 ms, together 1.0 s"}
    assert "git-guard" in told.split("stop ")[-1], "it says what isn't in it"


def test_days_without_a_transcript_or_without_a_hook_give_no_number(account, capsys):
    assert said(capsys, "--real") == (2, said(capsys, "--real")[1])
    assert "no transcript" in said(capsys, "--real")[1]
    transcript(account, "one", {"type": "user", "timestamp": "2026-03-05T12:00:00.000Z"})
    code, told = said(capsys, "--real", "--until", "2026-03-06")
    assert code == 2 and "none of Erudition's hooks" in told and " 0 " not in told


# --- the two hooks that it runs ----------------------------------------------------------------------------


def program(folder: Path, body: str) -> Path:
    """An `erudition` that does `body`, as a script for the system's shell."""
    folder.mkdir(exist_ok=True)
    (folder / "stand_in.py").write_text(f"import json, os, sys, time\nfrom pathlib import Path\n{body}\n", encoding="utf-8")
    if os.name == "nt":
        path = folder / "erudition.cmd"
        path.write_text(f'@"{sys.executable}" "{folder / "stand_in.py"}" %*\n', encoding="utf-8")
    else:
        path = folder / "erudition"
        path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{folder / "stand_in.py"}" "$@"\n', encoding="utf-8")
        path.chmod(0o755)
    return path


@pytest.fixture
def few(monkeypatch):
    monkeypatch.setattr(hook_speed, "TIMES", 5)
    monkeypatch.setattr(hook_speed, "python_of", lambda program: sys.executable)


def ran(told: str) -> dict[str, float]:
    return {hook: float(ms) for hook, ms in re.findall(r"^  (\S[\S ]*?) +(\d+) ms", told, re.M)}


def test_a_hook_that_takes_longer_is_said_to(account, few, tmp_path, capsys):
    (account / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"command": "erudition hook git-guard --scope acme"}]}]}}), encoding="utf-8")
    slow = program(tmp_path / "bin", "sys.stdin.read()\ntime.sleep(0.2 if 'git-guard' in sys.argv else 0.05)")
    code, told = said(capsys, "--run", "--program", str(slow))
    took = ran(told)
    assert code == 0 and took.keys() == {"git-guard", "prompt", "a bare start of its Python"}, told
    assert took["git-guard"] >= 200 and took["git-guard"] > took["prompt"] >= 50 and took["prompt"] > took["a bare start of its Python"]
    assert re.search(r"git-guard +\d+ ms, \d+\.\d bare starts", told)


def test_each_hook_is_asked_as_claude_code_asks_it(account, few, tmp_path, capsys):
    """For the account that its settings name, with a command that does nothing, and in turns with the bare start."""
    (account / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"command": "trap 'exit 2' 0; e=$(exec erudition hook git-guard --scope acme 2>&1)"}]}]}}), encoding="utf-8")
    log = tmp_path / "asked.jsonl"
    asked = program(tmp_path / "bin", f"open({str(log)!r}, 'a').write(json.dumps([sys.argv[1:], json.load(sys.stdin)]) + chr(10))")
    assert said(capsys, "--run", "--program", str(asked))[0] == 0
    them = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [argv for argv, _ in them[-4:]] == [["hook", "git-guard", "--scope", "acme"], ["hook", "prompt", "--scope", "acme"]] * 2
    guard, prompt = them[-2][1], them[-1][1]
    assert (guard["tool_name"], guard["tool_input"]) == ("Bash", {"command": "ls -la"}) and prompt["prompt"]
    assert Path(guard["transcript_path"]).is_relative_to(account) and not Path(guard["transcript_path"]).exists()


@pytest.mark.parametrize(("body", "why"), [
    ("sys.exit(1)", "ended with 1"), ("sys.stdin.read(); print('{\"systemMessage\": \"Secret-Bakery\"}')", "said something"),
    ("sys.stderr.write('Secret-Bakery')", "said something")], ids=["it fails", "it says something", "it warns"])
def test_a_hook_that_fails_or_speaks_gives_no_number(account, few, tmp_path, capsys, body, why):
    code, told = said(capsys, "--run", "--program", str(program(tmp_path / "bin", body)))
    assert code == 2 and why in told and not ran(told)


def test_no_program_no_number(account, few, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    code, told = said(capsys, "--run")
    assert code == 2 and "no `erudition`" in told


def test_the_real_hooks_leave_the_vault_as_it_was(tmp_path, monkeypatch, capsys):
    """This checkout's own hooks, on a built vault with declared inputs: every file of it, `.erudition/` too."""
    vault = page_world.build(tmp_path, monkeypatch)
    page_world.declare_inputs(vault)
    monkeypatch.setattr(hook_speed, "TIMES", 1)
    monkeypatch.setattr(hook_speed, "python_of", lambda program: sys.executable)
    ours = program(tmp_path / "bin", f"sys.path.insert(0, {str(SCRIPT.parents[1])!r})\nfrom erudition.cli import main\nsys.exit(main())")

    def files() -> dict[str, bytes]:
        return {path.relative_to(tmp_path).as_posix(): path.read_bytes() for path in sorted(tmp_path.rglob("*")) if path.is_file() and "__pycache__" not in path.parts}

    before = files()
    code = hook_speed.main(["--run", "--program", str(ours)])
    told = capsys.readouterr()
    assert code == 0, told
    assert files() == before


# --- the page's server ----------------------------------------------------------------------------------------


STATS = {"vault walks": 100, "documents built": 40, "documents sent": 4, "questions": 1000, "bytes sent": 5, "vault files read": 7}


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A server whose processor time and questions go on by what a test says of them, and a clock that goes on by itself."""
    class World:
        looks = [hook_speed.Look(processor=600.0, age=3000.0), hook_speed.Look(processor=606.0, age=3030.0)]
        stats = [STATS, {name: n * 2 for name, n in STATS.items()}]

    monkeypatch.setattr(hook_speed.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(hook_speed, "server_now", lambda program: World.looks.pop(0))
    monkeypatch.setattr(hook_speed, "stats_now", lambda program: World.stats.pop(0))
    monkeypatch.setattr(hook_speed, "program_at", lambda given: given or sys.executable)
    return World


def test_the_server_now_and_since_its_start(world, capsys):
    code, told = said(capsys, "--server")
    assert code == 0, told
    assert "now: 20.0% of a core over 30 s; 33.3 questions, 3.3 walks through the vault, 1.3 documents built and 0.1 sent a second" in told
    assert "since its start 0.8 h ago: 20.0% of a core; 0.7 questions, 0.1 walks through the vault, 0.0 documents built and 0.0 sent a second" in told


def test_a_server_that_ended_in_between_or_never_was_gives_no_number(world, capsys):
    world.looks[1] = hook_speed.Look(processor=1.0, age=2.0)
    code, told = said(capsys, "--server")
    assert code == 2 and "another server" in told and "%" not in told

    world.looks[:], world.stats[:] = [None], [STATS]
    code, told = said(capsys, "--server")
    assert code == 2 and "no page server" in told and "%" not in told


@pytest.mark.parametrize(("told", "seconds"), [("21:35.36", 1295.36), ("02:39:58", 9598), ("3-01:00:00", 262_800), ("0:00.22", 0.22), ("17:34", 1054)])
def test_the_forms_in_which_ps_tells_a_time(told, seconds):
    assert hook_speed.seconds_of(told) == pytest.approx(seconds)


@pytest.mark.parametrize(("args", "is_one"), [
    ("/x/versions/0.25.0/bin/python -P /x/versions/0.25.0/bin/erudition ui --background", True),
    (r'"C:\x\versions\0.25.0\Scripts\python.exe" -P "C:\x\versions\0.25.0\Scripts\erudition.exe" ui --background', True),
    ("/x/bin/python /x/bin/erudition ui", True), ("/x/bin/python /x/bin/erudition ui --stats", False), ("/x/bin/python /x/bin/erudition ui --link", False),
    ("/x/bin/python -P /x/bin/erudition", False), ("vim erudition ui.py", False), ("/bin/zsh -c erudition ui --background", False)])
def test_what_the_pages_server_looks_like_among_the_processes(args, is_one):
    assert bool(hook_speed.IS_SERVER.search(args)) is is_one


# --- all of it ----------------------------------------------------------------------------------------------------


def test_without_a_choice_all_three_are_measured_and_one_without_a_number_makes_it_2(account, world, few, tmp_path, capsys):
    quick = program(tmp_path / "bin", "print('erudition 9.9.9') if '--version' in sys.argv else sys.stdin.read()")
    code, told = said(capsys, "--program", str(quick))
    assert code == 2 and "no transcript" in told and "git-guard" in told and "% of a core" in told
    assert re.search(r"^Erudition 9\.9\.9 on \w+ .+, Python 3\.\d+\.\d+, load ", told)
