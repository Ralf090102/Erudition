"""`scripts/hook_speed.py`: what the hooks and the page's server cost on a machine (v23/08). The transcripts, the installed
program and the server are made up here, in the shapes that Claude Code, `ps` and `erudition ui --stats` have; that the
numbers of the real ones are right is shown by hand on each machine (specs/v23/evidence/before.md)."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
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


def stopped(turn: str, at: str, *them: tuple[str, object]) -> list[dict]:
    """The records of one Stop: one for each hook, and the summary, each with an id of its own beside the turn's."""
    return [*({"type": "attachment", "uuid": f"{turn}-{n}", "timestamp": at, "attachment": {
        "type": "hook_success", "hookName": "Stop", "hookEvent": "Stop", "command": command, "durationMs": ms, "toolUseID": turn}} for n, (command, ms) in enumerate(them)),
        {"type": "system", "subtype": "stop_hook_summary", "uuid": f"{turn}-all", "timestamp": at, "toolUseID": turn, "hookInfos": [
            {"command": command, "durationMs": ms} for command, ms in them]}]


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
               *stopped("s1", noon(6), ("erudition hook stop --scope acme", 400), ("another-tool --at-stop", 9_000)),
               attached("late", noon(9), "SessionStart", "session-start", 90_000), attached("early", noon(1), "SessionStart", "session-start", 90_000),
               attached("none", noon(5), "SessionStart", "session-start", None),
               {**attached("fork", noon(5), "SessionStart", "session-start", 70_000), "timestamp": None})
    transcript(account, "resumed", *(attached(f"u{n}", noon(5), "SessionStart", "session-start", n * 100) for n in range(1, 21)),
               *stopped("s1", noon(6), ("erudition hook stop --scope acme", 400)), *stopped("s2", noon(7), ('"C:\\bin\\erudition.exe" hook stop', 600)))
    code, told = said(capsys, "--real", "--days", "4", "--until", "2026-03-08")
    assert code == 0, told
    rows = dict(re.findall(r"^  (\S+) +(\d.*)$", told, re.M))
    assert rows == {"session-start": "20 times, median 1050 ms, 95th percentile 1900 ms, together 21.0 s", "stop": "2 times, median 500 ms, 95th percentile 600 ms, together 1.0 s"}
    assert "git-guard" in told.split("stop ")[-1], "it says what isn't in it"


def test_days_without_a_transcript_or_without_a_hook_give_no_number(account, capsys):
    code, told = said(capsys, "--real")
    assert code == 2 and "no transcript" in told
    transcript(account, "one", {"type": "user", "timestamp": "2026-03-05T12:00:00.000Z"})
    code, told = said(capsys, "--real", "--until", "2026-03-06")
    assert code == 2 and "none of Erudition's hooks" in told and " 0 " not in told


def test_a_day_is_the_one_it_was_here(account, capsys, in_zone):
    """Seventeen hours UTC is the next day where it is eight hours later."""
    in_zone("XXX-08")
    transcript(account, "one", attached("u", "2026-03-05T17:00:00.000Z", "SessionStart", "session-start", 100))
    assert said(capsys, "--real", "--days", "1", "--until", "2026-03-06")[0] == 0
    assert said(capsys, "--real", "--days", "1", "--until", "2026-03-05")[0] == 2


@pytest.mark.parametrize("broken", ["_written_since", "_records"])
def test_a_transcript_that_cant_be_read_is_said_without_its_name(account, capsys, monkeypatch, broken):
    transcript(account, "one", attached("u", "2026-03-05T12:00:00.000Z", "SessionStart", "session-start", 100))

    def refused(*_):
        raise PermissionError(13, "refused", str(account / "projects" / "-code-Secret-Bakery" / "one.jsonl"))

    monkeypatch.setattr(hook_speed, broken, refused)
    code, told = said(capsys, "--real", "--until", "2026-03-06")
    assert code == 2 and "can't be read (PermissionError)" in told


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


def test_the_times_are_those_of_every_turn_but_the_first(account, few, monkeypatch, capsys):
    """By a clock that the made-up programs move on: the first of each reads its files from the disk."""
    clock, takes = [100.0], {"-c": 0.010, "git-guard": 0.200, "prompt": 0.050}
    asked: list[str] = []

    def runs(argv, **_):
        what = next(name for name in takes if name in argv)
        clock[0] += takes[what] if what in asked else 60.0
        asked.append(what)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(hook_speed, "TIMES", 1)
    monkeypatch.setattr(hook_speed.time, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(hook_speed.subprocess, "run", runs)
    told = "\n".join(hook_speed.run("erudition"))
    assert ran(told) == {"a bare start of its Python": 10, "git-guard": 200, "prompt": 50} and "git-guard" in told and "20.0 bare starts" in told
    assert asked == ["-c", "git-guard", "prompt"] * 2


def test_the_python_is_the_one_that_the_program_runs_with(tmp_path, monkeypatch):
    """The launcher lies in a folder that has another program's `python` too."""
    name, place = ("python.exe", "Scripts") if os.name == "nt" else ("python", "bin")
    home, bin = tmp_path / "home", tmp_path / "bin"
    own = {version: home / "versions" / version / place / name for version in ("1.0.0", "2.0.0")}
    for file in (*own.values(), bin / name, bin / "erudition"):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    for python in own.values():
        (python.parent.parent / "pyvenv.cfg").touch()
        (python.parent / "erudition").touch()
    (home / "current").write_text("2.0.0\n", encoding="utf-8")
    monkeypatch.setenv("ERUDITION_HOME", str(home))
    assert Path(hook_speed.python_of(str(bin / "erudition"))) == own["2.0.0"], "the launcher"
    assert Path(hook_speed.python_of(str(own["1.0.0"].parent / "erudition"))) == own["1.0.0"].resolve(), "a version by its own path"
    (home / "current").unlink()
    with pytest.raises(hook_speed.CantMeasure, match="wasn't found"):
        hook_speed.python_of(str(bin / "erudition"))


def test_what_cant_be_started_or_read_is_said_without_its_name(account, tmp_path, monkeypatch, capsys):
    broken = program(tmp_path / "Secret-Bakery", "")
    monkeypatch.setattr(hook_speed, "python_of", lambda program: str(tmp_path / "Secret-Bakery" / "gone"))
    code, told = said(capsys, "--run", "--program", str(broken))
    assert code == 2 and "a bare start of its Python can't be started" in told
    (account / "settings.json").write_bytes(b"\xff\xfe\xfa")
    code, told = said(capsys, "--run", "--program", str(broken))
    assert code == 2 and "settings can't be read" in told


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


@pytest.mark.parametrize("said_by_the_prompt", [hook_speed.PROMPT, "now the pricing"], ids=["as it asks", "with a hint's word"])
def test_the_real_hooks_leave_the_vault_as_it_was(tmp_path, monkeypatch, capsys, said_by_the_prompt):
    """This checkout's own hooks, in a repo whose note declares an input: every file of the vault, `.erudition/` too. With
    the hint's word the same run does write, so it is the script's own words that leave it alone."""
    vault = page_world.build(tmp_path, monkeypatch)
    page_world.declare_inputs(vault)
    monkeypatch.setattr(hook_speed, "PROMPT", said_by_the_prompt)
    monkeypatch.chdir(tmp_path / "code" / "Garden")
    monkeypatch.setattr(hook_speed, "TIMES", 1)
    monkeypatch.setattr(hook_speed, "python_of", lambda program: sys.executable)
    ours = program(tmp_path / "bin", f"sys.path.insert(0, {str(SCRIPT.parents[1])!r})\nfrom erudition.cli import main\nsys.exit(main())")

    def files() -> dict[str, bytes]:
        return {path.relative_to(tmp_path).as_posix(): path.read_bytes() for path in sorted(tmp_path.rglob("*")) if path.is_file() and "__pycache__" not in path.parts}

    before = files()
    code = hook_speed.main(["--run", "--program", str(ours)])
    told = capsys.readouterr().out
    is_quiet = said_by_the_prompt == hook_speed.PROMPT
    assert (code, files() == before, "said something" in told) == ((0, True, False) if is_quiet else (2, False, True)), told


# --- the page's server ----------------------------------------------------------------------------------------


STATS = {"vault walks": 100, "documents built": 40, "documents sent": 4, "questions": 1000, "bytes sent": 5, "vault files read": 7}


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A server whose processor time and questions go on by what a test says of them, and a clock that goes on by itself."""
    class World:
        looks = [hook_speed.Look(processor=600.0, age=3000.0, ids=(7,)), hook_speed.Look(processor=606.0, age=3030.0, ids=(7,))]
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
    for first, last in (((600.0, 3000.0, (7,)), (1.0, 2.0, (7,))), ((0.4, 5.0, (7,)), (1.0, 28.0, (8,)))):
        world.looks[:], world.stats[:] = [hook_speed.Look(*first), hook_speed.Look(*last)], [STATS, STATS]
        code, told = said(capsys, "--server")
        assert code == 2 and "another server" in told and "of a core" not in told

    world.looks[:], world.stats[:] = [None], [STATS]
    code, told = said(capsys, "--server")
    assert code == 2 and "no page server" in told and "of a core" not in told


PROCESSES = {
    "posix": """\
  411     0:01.10    01:00:00 /x/versions/0.25.0/bin/python -P /x/versions/0.25.0/bin/erudition ui --stats
  412     2:03.50 1-02:00:00 /x/versions/0.25.0/bin/python -P /x/versions/0.25.0/bin/erudition ui --background
""", "nt": """\
411|1,1|3600|"C:\\x\\versions\\0.25.0\\Scripts\\python.exe" -P "C:\\x\\versions\\0.25.0\\Scripts\\erudition.exe" ui --stats
412|3,5|93600,0|"C:\\x\\versions\\0.25.0\\Scripts\\python.exe" -P "C:\\x\\versions\\0.25.0\\Scripts\\erudition.exe" ui --background
413|120|93599,5|"C:\\python\\python.exe" -P "C:\\x\\versions\\0.25.0\\Scripts\\erudition.exe" ui --background
"""}


@pytest.mark.parametrize("system", PROCESSES)
def test_the_server_is_found_among_the_processes_with_its_time(monkeypatch, system):
    """On Windows the version's Python and the one that it starts are both the server."""
    monkeypatch.setattr(hook_speed, "WINDOWS", system == "nt")
    monkeypatch.setattr(hook_speed, "_said", lambda argv: PROCESSES[system])
    assert hook_speed.server_now("erudition") == hook_speed.Look(123.5, 93600.0, (412,) if system == "posix" else (412, 413))
    monkeypatch.setattr(hook_speed, "_said", lambda argv: PROCESSES[system] * 2)
    with pytest.raises(hook_speed.CantMeasure, match="more than one"):
        hook_speed.server_now("erudition")
    monkeypatch.setattr(hook_speed, "_said", lambda argv: "")
    assert hook_speed.server_now("erudition") is None


def test_what_the_server_did_is_what_it_says_itself(tmp_path):
    told = program(tmp_path / "bin", f"assert sys.argv[1:] == ['ui', '--stats']\nprint(json.dumps({STATS!r}))")
    assert hook_speed.stats_now(str(told)) == {"questions": 1000, "vault walks": 100, "documents built": 40, "documents sent": 4}
    with pytest.raises(hook_speed.CantMeasure, match="no page server"):
        hook_speed.stats_now(str(program(tmp_path / "none", "print('no server runs')")))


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


# --- two versions side by side --------------------------------------------------------------------------------

FIVE = {"a start", "a message", "a Stop with nothing to do", "a Stop with a changed note", "git-guard"}
"""What `--beside` measures."""
DOES_ITS_WORK = """
given = json.load(sys.stdin) if "hook" in sys.argv else {}
vault = Path(os.environ["ERUDITION_VAULT_PATH"])
if "session-start" in sys.argv:
    print('{"hookSpecificOutput": {}}')
if "stop" in sys.argv:
    import subprocess
    subprocess.run(["git", "add", "-A"], cwd=vault, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=vault, check=False).returncode:
        subprocess.run(["git", "commit", "-q", "-m", "one"], cwd=vault, check=True)
        subprocess.run(["git", "push", "-q", "origin", "HEAD"], cwd=vault, check=True)
"""


@pytest.fixture
def small(monkeypatch):
    for name, much in (("BESIDE_TIMES", 2), ("NOTES", 30), ("DAILIES", 3)):
        monkeypatch.setattr(hook_speed, name, much)
    monkeypatch.setattr(hook_speed, "_nothing_behind", lambda vault: None)


def differences(told: str) -> dict[str, tuple[float, float]]:
    """By hook, how many milliseconds more than the other version's it takes, and how many percent."""
    return {what: (float(ms), float(part)) for what, ms, part in re.findall(r"^  (\S[\S ]*?) +\d+ ms beside \d+ ms, ([+-][\d.]+) ms, ([+-][\d.]+) %", told, re.M)}


def test_what_takes_longer_than_in_the_other_version_is_said_by_hook(account, small, tmp_path, monkeypatch, capsys):
    """By a made-up clock: the first two runs of each hook read from the disk, and a machine that gets slower slows both."""
    clock, runs = [0.0], [0]
    real_run = subprocess.run

    def run(argv, **more):
        if "hook" not in argv:
            return real_run(argv, **more)
        done = real_run(argv, **more)
        runs[0] += 1
        clock[0] += 0.100 + 0.001 * runs[0] + (0.050 if "stop" in argv and Path(argv[0]).parent.name == "new" else 0.0)
        return done

    monkeypatch.setattr(hook_speed, "BESIDE_TIMES", 4)
    monkeypatch.setattr(hook_speed.time, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(hook_speed.subprocess, "run", run)
    new, old = (program(tmp_path / name, DOES_ITS_WORK) for name in ("new", "old"))
    code, told = said(capsys, "--program", str(new), "--beside", str(old))
    assert code == 0, told
    found = differences(told)
    assert found.keys() == FIVE
    assert {what for what, (ms, _) in found.items() if abs(ms - 50) <= 2} == {"a Stop with nothing to do", "a Stop with a changed note"}, told
    assert all(abs(ms) <= 2 and abs(part) <= 2 for what, (ms, part) in found.items() if "Stop" not in what), told


def test_both_versions_are_asked_the_same_in_turns_and_each_in_its_own_vault(account, small, tmp_path, capsys):
    """A note is changed before each Stop that is to have one, and never before another."""
    log = tmp_path / "asked.jsonl"
    asks = f"""
import subprocess
vault = Path(os.environ["ERUDITION_VAULT_PATH"])
if "hook" in sys.argv:
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=vault, capture_output=True, text=True, check=True).stdout.splitlines()
    notes = len([path for path in vault.rglob("*.md") if "Daily" not in path.parts])
    dailies = len([path for path in vault.rglob("*.md") if "Daily" in path.parts])
    open({str(log)!r}, "a").write(json.dumps([sys.argv[0], sys.argv[2:], len(changed), str(vault), notes, dailies, os.path.expanduser("~"), os.environ.get("CLAUDE_CONFIG_DIR")]) + chr(10))
{DOES_ITS_WORK}"""
    new, old = (program(tmp_path / name, asks) for name in ("new", "old"))
    assert said(capsys, "--program", str(new), "--beside", str(old))[0] == 0
    them = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    sides = {name: [one for one in them if Path(one[0]).parent.name == name] for name in ("new", "old")}
    assert [one[1:3] for one in sides["new"]] == [one[1:3] for one in sides["old"]], "both are asked the same"
    assert {(one[1][0], one[2]) for one in them} == {("session-start", 0), ("prompt", 0), ("stop", 0), ("stop", 1), ("git-guard", 0)}
    assert {name: len({one[3] for one in its}) for name, its in sides.items()} == {"new": 1, "old": 1}
    assert not {one[3] for one in sides["new"]} & {one[3] for one in sides["old"]}, "one vault for both"
    assert {(one[4], one[5]) for one in them} == {(30, 3)}
    of_a_hook = [Path(one[0]).parent.name for one in them if one[1][0] == "prompt"]
    assert of_a_hook == ["new", "old", "old", "new", "new", "old"], "who comes first changes"
    made_up = Path(them[0][3]).parents[1]
    assert not [one for one in them if not Path(one[6]).is_relative_to(made_up) or one[7] and not Path(one[7]).is_relative_to(made_up)], "this machine's home or account"
    assert {one[1][0] for one in them if one[7]} == {"git-guard"}, "the guard judges for an account"
    assert not [one for one in them if Path(one[3]).exists()], "the made-up vaults are gone afterwards"


@pytest.mark.parametrize(("body", "why"), [
    (DOES_ITS_WORK + "sys.exit(1 if 'prompt' in sys.argv else 0)", "ended with 1"),
    (DOES_ITS_WORK.replace('if "stop" in', 'if "never" in'), "left the changed note"),
    (DOES_ITS_WORK.replace("print(", "(lambda _: 0)("), "a start said nothing")], ids=["it fails", "its Stop does nothing", "its start is silent"])
def test_two_versions_of_which_one_doesnt_work_give_no_number(account, small, tmp_path, capsys, body, why):
    works, broken = program(tmp_path / "new", DOES_ITS_WORK), program(tmp_path / "old", body)
    code, told = said(capsys, "--program", str(works), "--beside", str(broken))
    assert code == 2 and why in told and not differences(told), told


def test_the_real_hooks_run_side_by_side(account, small, tmp_path, monkeypatch, capsys):
    """This checkout's own on both sides: a start that briefs, and a Stop that brings the changed note to the remote."""
    monkeypatch.undo()
    for name, much in (("BESIDE_TIMES", 1), ("NOTES", 30), ("DAILIES", 3)):
        monkeypatch.setattr(hook_speed, name, much)
    # platform: a Python of Windows that is no venv keeps its programs in Scripts, not beside itself.
    own = shutil.which("erudition", path=sysconfig.get_path("scripts"))
    assert own
    code, told = said(capsys, "--program", own, "--beside", own)
    assert code == 0 and differences(told).keys() == FIVE, told


@pytest.mark.skipif(os.name == "nt", reason="platform: Windows doesn't tell a process's variables, so there each one is waited for")
def test_only_the_program_behind_its_own_start_is_waited_for(tmp_path, monkeypatch):
    """Another session's may hang on this machine meanwhile."""
    monkeypatch.setattr(hook_speed, "LONGEST_BEHIND", 1.0)
    behind = [sys.executable, "-c", "import time; print(1, flush=True); time.sleep(60)", "hook", "catch-up"]
    with subprocess.Popen(behind, env={**os.environ, "ERUDITION_VAULT_PATH": str(tmp_path / "another")}, stdout=subprocess.PIPE) as one:
        try:
            one.stdout.readline()
            hook_speed._nothing_behind(tmp_path / "my-vault")
            with pytest.raises(hook_speed.CantMeasure, match="behind a start didn't end"):
                hook_speed._nothing_behind(tmp_path / "another")
        finally:
            one.kill()
    hook_speed._nothing_behind(tmp_path / "another")
