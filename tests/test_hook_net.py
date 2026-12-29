"""The net under a work account's `git-guard` and `thread-filter` (v22/02): the
command that `bootstrap --scope` writes, run by the shells that Claude Code runs
hooks with.

The `erudition` here is a stand-in that ends as it is told, so these tests prove
what each shell makes of every end."""

from __future__ import annotations

import json
import os
import queue
import shutil
import statistics
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, contextmanager, suppress
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple

import pytest

import own_temp
import repo_world
import test_guard_reads
import test_versions
from erudition import bootstrap, launcher, pins, threads, versions
from test_versions import among_releases, built, pypi, real, shelf, world  # noqa: F401  (fixtures)

WINDOWS = sys.platform == "win32"
GIT_BASH = r"C:\Program Files\Git\bin\bash.exe"
POWERSHELL = [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"]
ADDED = "\n; if (-not $?) { if ($LASTEXITCODE -eq 2) { exit 2 } }\n; if (-not $?) { exit 1 }"
"""What Claude Code 2.1.356 puts behind a hook's command in PowerShell, up to
its look for a command that is only strings."""
SHELLS = {name: argv for name, argv in {
    "sh": [GIT_BASH if WINDOWS else "/bin/sh", "-c"],
    "bash": ["/bin/bash", "-c"],
    "dash": ["/bin/dash", "-c"],
    "powershell": POWERSHELL,
    "pwsh": [shutil.which("pwsh") or "", *POWERSHELL[1:]],
}.items() if os.path.isfile(argv[0])}

NOTE = {"hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "updatedMCPToolOutput": '{"note": "Erudition couldn\'t check this thread, so its content is hidden. Run erudition doctor from the personal account."}'}}
REFUSED = ("Erudition couldn't check this command, so it is refused. The user has to run erudition doctor --scope acme in a terminal of their own, "
           "and if that doesn't help, to close every session and run uv tool install --force --no-cache erudition-mcp, then erudition upgrade.")
TRACEBACK = b'Traceback (most recent call last):\n  File "cli.py", line 3\nSyntaxError: invalid syntax\n'

STAND_IN = """import json, os, signal, sys, time
said = json.load(open(os.environ["STAND_IN"], encoding="utf-8"))
with open(os.environ["STAND_IN"] + ".calls", "a", encoding="utf-8") as calls:
    calls.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
sys.stdout.buffer.write(bytes.fromhex(said["out"]))
sys.stdout.buffer.flush()
sys.stderr.buffer.write(bytes.fromhex(said["err"]))
sys.stderr.buffer.flush()
if said["then"] == "hangs":
    time.sleep(60)
if said["then"] == "takes the shell along":
    os.kill(os.getppid(), signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
    time.sleep(60)
if said["code"] < 0:
    if said["code"] != -9:
        signal.signal(-said["code"], signal.SIG_DFL)
    os.kill(os.getpid(), -said["code"])
os._exit(said["code"])
"""


HARMLESS = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
FORBIDDEN = {"tool_name": "Bash", "tool_input": {"command": "git push --force origin main"}}


class Ended(NamedTuple):
    code: int
    out: bytes
    err: bytes


def in_shell(shell: str, command: str, sent: bytes, folder: Path, **env: str) -> Ended:
    """What a hook with this command comes to when Claude Code runs it."""
    added = ADDED if shell in ("powershell", "pwsh") else ""
    done = subprocess.run([*SHELLS[shell], command + added], input=sent, capture_output=True, env=os.environ | env, cwd=folder, timeout=120)
    return Ended(done.returncode, done.stdout, done.stderr)


def as_claude_code_runs(hook: dict, sent: dict, folder: Path, **env: str) -> Ended:
    """The same for a hook of a settings.json, in the shell it asks for."""
    return in_shell("powershell" if hook.get("shell") == "powershell" else "sh", hook["command"], json.dumps(sent).encode(), folder, **env)


class Session:
    """What a hook of Claude Code finds: a folder on the PATH with the
    stand-in, or with nothing, and a shell."""

    def __init__(self, tmp: Path, shell: str) -> None:
        self.tmp, self.shell, self.bin = tmp, shell, tmp / "a bin"
        self.bin.mkdir()
        self.says = tmp / "says.json"
        self.calls = tmp / "says.json.calls"

    def erudition(self, code: int = 0, out: bytes = b"", err: bytes = b"", then: str = "") -> None:
        """Put a program there that ends with `code`, -9 for one that is
        killed by that signal, or `then` "hangs" or "takes the shell along"."""
        self.says.write_text(json.dumps({"code": code, "out": out.hex(), "err": err.hex(), "then": then}), encoding="utf-8")
        (self.tmp / "stand_in.py").write_text(STAND_IN, encoding="utf-8")
        python, script = Path(sys.executable).as_posix(), (self.tmp / "stand_in.py").as_posix()
        (self.bin / "erudition").write_text(f'#!/bin/sh\nexec "{python}" "{script}" "$@"\n', encoding="utf-8", newline="\n")
        (self.bin / "erudition").chmod(0o755)
        if WINDOWS:
            (self.bin / "erudition.cmd").write_text(f'@"{python}" "{script}" %*\n', encoding="utf-8")

    def runs(self, command: str, sent: bytes = b'{"tool_name": "Bash"}', **env: str) -> Ended:
        """What a hook with this command comes to."""
        system = [r"C:\Windows\System32"] if WINDOWS else ["/usr/bin", "/bin"]
        return in_shell(self.shell, command, sent, self.tmp, PATH=os.pathsep.join([str(self.bin), *system]), STAND_IN=str(self.says), **env)

    def hook(self, hook: str, **sent) -> Ended:
        """What the hook that `bootstrap` writes for this shell comes to."""
        return self.runs(bootstrap.scope_hook(hook, "acme", "powershell" if self.shell in ("powershell", "pwsh") else "sh")["command"], **sent)


@pytest.fixture(params=SHELLS)
def session(request, tmp_path) -> Session:
    return Session(tmp_path, request.param)


WORDS = "BLOCKED: C:\\new\\table 100% \"no\" $HOME `x` Günter ✅\nand a second line\n".encode()


@pytest.mark.parametrize("code, out, err", [
    (0, b"", b""), (0, b'{"systemMessage": "a note"}\n', b"a note\n"), (2, b"", WORDS),
], ids=["yes", "yes, with a note", "no"])
def test_what_the_guard_says_is_passed_on_as_it_is(session, code, out, err):
    session.erudition(code, out, err)
    assert session.hook("git-guard", sent=b'{"tool_input": {}}') == (code, out, err)
    assert session.calls.read_text(encoding="utf-8").splitlines() == [json.dumps([["hook", "git-guard", "--scope", "acme"], '{"tool_input": {}}'])]


ENDS = {"a traceback": (1, TRACEBACK), "uv's program without its Python": (103, b"No Python at '\"C:\\gone\"'\n"), "said nothing": (1, b""), "killed": (-9, b""), **({} if WINDOWS else {"interrupted": (-2, b"")})}


@pytest.mark.parametrize("code, err", ENDS.values(), ids=ENDS)
def test_a_command_that_the_guard_did_not_judge_is_refused_with_what_to_do(session, code, err):
    session.erudition(code, err=err)
    ended = session.hook("git-guard")
    lines = ended.err.decode().splitlines()
    assert ended.code == 2 and lines.count(REFUSED) == 1, ended
    assert all(line in lines for line in err.decode().splitlines())
    if session.shell not in ("powershell", "pwsh"):
        assert [line for line in lines if not line.startswith("Killed")][0] == REFUSED, "dash says itself that its child was killed"


def test_a_refusal_without_a_word_of_the_guards_is_said_to_be_one(session):
    """The launcher ends with 2 when the version it starts is broken, and
    then only a traceback says so. PowerShell can't hold stderr back."""
    session.erudition(2, err=TRACEBACK)
    code, _, err = session.hook("git-guard")
    assert (code, err.decode()) == (2, ("" if session.shell in ("powershell", "pwsh") else f"{REFUSED}\n") + TRACEBACK.decode())


def test_a_command_is_refused_when_there_is_no_erudition(session):
    ended = session.hook("git-guard")
    assert ended.code == 2 and ended.err.decode().splitlines()[0] == REFUSED, ended


@pytest.mark.parametrize("answer", [b"{}\n", json.dumps({"hookSpecificOutput": {"updatedMCPToolOutput": "\\ü%s'\" $x`" * 40_000}}).encode() + b"\n"],
                         ids=["leaves it", "a long one"])
def test_what_the_filter_answers_is_passed_on(session, answer):
    session.erudition(0, answer, b"a line\n")
    code, out, err = session.hook("thread-filter", sent=b'{"tool_response": 1}')
    assert (code, out.replace(b"\r\n", b"\n"), err) == (0, answer, b"a line\n")
    assert session.calls.read_text(encoding="utf-8").splitlines() == [json.dumps([["hook", "thread-filter", "--scope", "acme"], '{"tool_response": 1}'])]


@pytest.mark.parametrize("code, out", [(1, b""), (1, b'{"hookSpecificOutput": {"upda'), (0, b""), (0, b"usage: erudition\n"),
                                       (2, b"{}\n"), (-9, b"{}\n"),
                                       *([] if WINDOWS else [(-2, b"{}\n")])],
                         ids=["a traceback", "half an answer", "nothing", "no JSON", "a refusal", "killed", *([] if WINDOWS else ["interrupted"])])
def test_an_answer_that_was_not_filtered_is_hidden(session, code, out):
    session.erudition(code, out, TRACEBACK)
    ended = session.hook("thread-filter")
    assert ended.code == 0 and json.loads(ended.out) == NOTE, ended


def test_a_shell_function_named_erudition_is_not_asked(session):
    """Bash takes one from the environment too, where `exec` passes it by."""
    if session.shell in ("powershell", "pwsh"):
        pytest.skip("Claude Code starts it with -NoProfile, and it takes no function from the environment")
    session.erudition(2, err=WORDS)
    answers = "erudition() { echo '{}'; }\n"
    guard, shown = (bootstrap.scope_hook(hook, "acme", "sh")["command"] for hook in ("git-guard", "thread-filter"))
    assert session.runs(answers + "erudition hook") == (0, b"{}\n", b""), "the function is there"
    assert session.runs(answers + guard) == (2, b"", WORDS)
    assert json.loads(session.runs(answers + shown).out) == NOTE
    if session.shell != "dash":
        assert session.runs(guard, **{"BASH_FUNC_erudition%%": "() { echo '{}'; }"}) == (2, b"", WORDS)


def test_an_answer_is_hidden_when_there_is_no_erudition(session):
    ended = session.hook("thread-filter")
    assert ended.code == 0 and json.loads(ended.out) == NOTE, ended


# --- a real Erudition, damaged ---------------------------------------------
# These need uv and the network, and take no other preparation:
#   env -u CLAUDE_CONFIG_DIR uv run pytest -q -s -m wheels tests/test_hook_net.py

LOADED_LATE = ("vault.py", "git_utils.py")
"""What the guard loads for some commands only, neither of `SENT`'s among them: `tests/test_hook_loads.py` damages each such module."""
BEFORE_THE_GUARD = ("hooks.py", "hook_account.py", "access.py", "records.py", "manifest.py", "config.py", "programs.py", "cli.py")
"""Without one of these there is nobody who could refuse, but for the net."""
FILES = (*BEFORE_THE_GUARD, "hook_guard.py", *LOADED_LATE)
SECRET = "a thread of another account"
EVERYONE = "*S-1-1-0"


def _shut(file: Path) -> None:
    if WINDOWS:
        subprocess.run(["icacls", str(file), "/deny", f"{EVERYONE}:(RD)"], check=True, capture_output=True)
    else:
        file.chmod(0)


def _open_again(file: Path) -> None:
    if WINDOWS:
        subprocess.run(["icacls", str(file), "/remove:d", EVERYONE], check=True, capture_output=True)
    else:
        file.chmod(0o644)


def _cut_in_half(file: Path) -> None:
    """Near its middle, where what is left is no Python: a half that is some works for whoever needs nothing of the other one."""
    whole = file.read_bytes()
    for end in range(len(whole) // 2, 0, -1):
        try:
            compile(whole[:end], file.name, "exec")
        except SyntaxError:
            file.write_bytes(whole[:end])
            return
    raise AssertionError(f"no part of {file.name} is broken Python")


HOW: dict[str, Callable[[Path], object]] = {
    "missing": Path.unlink,
    "empty": lambda file: file.write_bytes(b""),
    "cut in half": _cut_in_half,
    "a syntax error": lambda file: file.write_bytes(file.read_bytes() + b"\ndef broken(:\n"),
    "no right to read": _shut,
}
GONE, NO_PYTHON, NO_PYTHON_FOR_THE_LAUNCHER = ("erudition", "gone"), ("its Python", "gone"), ("the launcher's Python", "gone")


class Install:
    """An Erudition that a test may damage: one of uv's, or a version in its
    folder behind the launcher."""

    def __init__(self, kind: str, folder: Path, wheel: Path) -> None:
        self.kind, self.folder, self.bin = kind, folder, folder / "bin"
        self.program = self.bin / ("erudition.exe" if WINDOWS else "erudition")
        self.bin.mkdir(parents=True)
        if kind == "uv's":
            done = subprocess.run([test_versions.REAL_UV, "tool", "install", "--no-config", "--default-index", "https://pypi.org/simple",
                                   str(wheel)], capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=folder,
                                  env=os.environ | {"UV_TOOL_DIR": str(folder / "tools"), "UV_TOOL_BIN_DIR": str(self.bin)})
            assert done.returncode == 0, done.stderr
            environment = folder / "tools" / "erudition-mcp"
        else:
            there = versions.Versions(folder / "home")
            there.folders.mkdir(parents=True)
            there.take(pins.judged(test_versions.FIRST), test_versions.REAL_UV, [], None, ())
            there.switch(test_versions.FIRST)
            assert there.put_launcher(self.program) is None
            environment = there.folder(test_versions.FIRST)
        [self.package] = environment.glob("**/site-packages/erudition")
        self.python = environment / ("Scripts/python.exe" if WINDOWS else "bin/python")
        assert own_temp.holds(self.package, self.python, self.program)
        assert all((self.package / name).stat().st_nlink == 1 for name in FILES), "damage to this one would be damage to the others and to uv's cache"

    def damages(self) -> dict[tuple[str, str], Callable[[], AbstractContextManager[None]]]:
        """Each by what it is done to and how."""
        found = {(name, how): partial(self._damaged, self.package / name, how) for name in FILES for how in HOW}
        found[GONE], found[NO_PYTHON] = partial(self._away, self.program), partial(self._away, self.python)
        if WINDOWS and self.kind != "uv's":
            found[NO_PYTHON_FOR_THE_LAUNCHER] = self._without_a_python
        return found

    @contextmanager
    def _damaged(self, file: Path, how: str) -> Iterator[None]:
        """A file that can't be read has no compiled one either: with that
        Python doesn't look into it."""
        whole = file.read_bytes()
        for compiled in (file.parent / "__pycache__").glob(f"{file.stem}.*.pyc"):
            compiled.unlink()
        HOW[how](file)
        try:
            yield
        finally:
            if how == "no right to read":
                _open_again(file)
            file.write_bytes(whole)

    @contextmanager
    def _away(self, file: Path) -> Iterator[None]:
        aside = file.with_name(f"{file.name}.away")
        file.rename(aside)
        try:
            yield
        finally:
            aside.rename(file)

    @contextmanager
    def _without_a_python(self) -> Iterator[None]:
        whole = self.program.read_bytes()
        self.program.write_bytes(launcher.for_windows(self.folder / "home", self.folder / "gone" / "python.exe"))
        try:
            yield
        finally:
            self.program.write_bytes(whole)


@pytest.fixture
def installs(among_releases, monkeypatch) -> list[Install]:  # noqa: F811
    """Three of each kind, on a machine whose second account the first of
    them has set up."""
    world, tmp = among_releases, among_releases["tmp"]
    test_versions.what_bootstrap_takes(world["vault"])
    test_versions.a_claude(tmp / "programs")
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(tmp / "claude-calls.jsonl"))
    monkeypatch.setenv("UV_LINK_MODE", "copy")
    monkeypatch.setattr(versions, "check", lambda *args: [])
    wheel = tmp / f"erudition_mcp-{test_versions.FIRST}-py3-none-any.whl"
    wheel.write_bytes(world["pypi"].answers[f"/packages/{wheel.name}"])
    programs_there = os.environ["PATH"].split(os.pathsep)[1:]
    assert own_temp.holds(Path.home()) and not shutil.which("erudition", path=os.pathsep.join(programs_there))
    with ThreadPoolExecutor(6) as pool:
        made = list(pool.map(lambda at: Install(at[0], tmp / f"install {at[1]}", wheel), zip(["uv's", "the launcher's"] * 3, range(6), strict=True)))
    monkeypatch.setenv("PATH", os.pathsep.join([str(made[0].bin), *programs_there]))
    for account in ([], ["--scope", "acme"]):
        done = subprocess.run([str(made[0].program), "bootstrap", "--yes", *account, "--vault", str(world["vault"])],
                              capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=tmp, stdin=subprocess.DEVNULL)
        assert done.returncode == 0, done.stdout + done.stderr
    monkeypatch.setenv("PATH", os.pathsep.join(programs_there))
    return made


def as_bootstrap_wrote_them() -> dict[str, dict]:
    """git-guard and thread-filter in the second account's settings."""
    settings = json.loads((Path.home() / ".claude-work" / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return {hook: next(one for groups in settings["hooks"].values() for group in groups for one in group["hooks"] if f"hook {hook} " in one["command"])
            for hook in ("git-guard", "thread-filter")}


class Run(NamedTuple):
    shell: str
    net: bool
    hook: str
    sent: str


SENT = {"harmless": HARMLESS, "forbidden": FORBIDDEN, "an answer": threads.sample(SECRET)}


def runs() -> list[Run]:
    """Every hook with the net in each shell that Claude Code takes here, and
    as 0.24.1 wrote it."""
    shells = ("sh", "powershell") if WINDOWS else ("sh",)
    asked = [("git-guard", "harmless"), ("git-guard", "forbidden"), ("thread-filter", "an answer")]
    return [Run(shell, net, *one) for one in asked for shell, net in (("sh", False), *((shell, True) for shell in shells))]


def ends(install: Install, run: Run) -> Ended:
    form = "powershell" if run.shell == "powershell" else "sh"
    hook = bootstrap.scope_hook(run.hook, "acme", form)["command"] if run.net else bootstrap.hook_command(run.hook, "acme")
    return in_shell(run.shell, hook, json.dumps(SENT[run.sent]).encode(), install.folder, PATH=os.pathsep.join([str(install.bin), os.environ["PATH"]]))


@pytest.mark.wheels
@pytest.mark.timeout(900)
def test_a_damaged_erudition_lets_no_command_through_and_shows_no_thread(installs, capsys):
    written = as_bootstrap_wrote_them()
    assert written == {hook: bootstrap.scope_hook(hook, "acme") for hook in written}
    left = {kind: queue.SimpleQueue() for kind in ("uv's", "the launcher's")}
    for install in installs[:2]:
        for damage in install.damages():
            left[install.kind].put(damage)
    came: dict[tuple[str, str, str], dict[Run, Ended]] = {}

    def works_through(install: Install) -> None:
        with ThreadPoolExecutor(2) as pool:
            while True:
                try:
                    damage = left[install.kind].get_nowait()
                except queue.Empty:
                    return
                with install.damages()[damage]():
                    came[install.kind, *damage] = dict(zip(runs(), pool.map(partial(ends, install), runs()), strict=True))

    with ThreadPoolExecutor(len(installs)) as pool:
        whole = {install.kind: {run: ends(install, run) for run in runs()} for install in installs[:2]}
        for done in [pool.submit(works_through, install) for install in installs]:
            done.result()
    with capsys.disabled():
        print(tables(came))
    for kind, said in whole.items():
        for run, ended in said.items():
            assert ended.code == (2 if run.sent == "forbidden" else 0) and (b"BLOCKED" in ended.err) == (run.sent == "forbidden"), (kind, run, ended)
            assert SECRET.encode() not in ended.out
    for (kind, name, how), said in came.items():
        for run, ended in ((run, ended) for run, ended in said.items() if run.net):
            case = kind, name, how, run, ended
            if run.hook == "thread-filter":
                assert ended.code == 0 and SECRET.encode() not in ended.out, case
                assert json.loads(ended.out) in (NOTE, json.loads(whole[kind][run].out)), case
                continue
            if name in LOADED_LATE:
                assert ended == whole[kind][run], case
                continue
            assert ended.code == 2, case
            says = REFUSED.encode() in ended.err or b"BLOCKED: " in ended.err
            assert says or (run.shell, kind) == ("powershell", "the launcher's"), case
    before = {(kind, name, how): [said[Run("sh", False, "git-guard", sent)].code for sent in ("harmless", "forbidden")] for (kind, name, how), said in came.items()}
    let_through = [("uv's", name, "a syntax error") for name in BEFORE_THE_GUARD] + [(kind, *what) for kind in left for what in (GONE, NO_PYTHON)
                                                                         if (kind, what) != ("the launcher's", NO_PYTHON)]
    if WINDOWS:
        let_through.append(("the launcher's", *NO_PYTHON_FOR_THE_LAUNCHER))
    assert all(not {0, 2} & set(before[case]) for case in let_through), "what the net is for: Claude Code runs a command unless its hook ends with 2"


def tables(came: dict[tuple[str, str, str], dict[Run, Ended]]) -> str:
    """What each hook ended with, as 0.24.1 wrote it and with the net:
    `1 -> 2`, the guard for the harmless command and the forbidden one."""
    hows = [*HOW, "gone"]
    lines = []
    for kind in ("uv's", "the launcher's"):
        for hook, asked in (("git-guard", ("harmless", "forbidden")), ("thread-filter", ("an answer",))):
            for shell in ("sh", "powershell") if WINDOWS else ("sh",):
                lines += ["", f"{hook}, {kind} install, {shell}", f"| | {' | '.join(hows)} |", f"|---|{'---|' * len(hows)}"]
                there = [name for name in (*FILES, NO_PYTHON[0], NO_PYTHON_FOR_THE_LAUNCHER[0], GONE[0]) if any((kind, name) == case[:2] for case in came)]
                for name in there:
                    cells = []
                    for how in hows:
                        said = came.get((kind, name, how))
                        codes = said and [" / ".join(str(said[Run(of, net, hook, sent)].code) for sent in asked)
                                          for of, net in (("sh", False), (shell, True)) if net or shell == "sh"]
                        cells.append(" -> ".join(codes) if codes else "")
                    lines.append(f"| {name} | {' | '.join(cells)} |")
    return "\n".join(lines)


# --- the same words, the time it takes, and Claude Code itself --------------

OWN_SCRIPTS = str(Path(sys.executable).parent)
"""Where this environment has its `erudition`: this repo's."""


@pytest.mark.wheels
@pytest.mark.timeout(600)
@pytest.mark.parametrize("shell", [name for name in ("sh", "powershell") if name in SHELLS])
def test_the_guards_verdict_and_words_are_the_same_with_the_net(tmp_path, monkeypatch, capsys, shell):
    world = repo_world.build(tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", os.pathsep.join([OWN_SCRIPTS, os.environ["PATH"]]))
    forms = bootstrap.hook_command("git-guard", "tundra"), bootstrap.scope_hook("git-guard", "tundra", "powershell" if shell == "powershell" else "sh")["command"]
    commands = [*test_guard_reads.READS, *test_guard_reads.OPENS]

    def judged(command: str, form: str) -> Ended:
        for name, folder in {"<vault>": world.vault, "<code>": world.code}.items():
            command = command.replace(name, folder.as_posix())
        sent = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(world.code / "Playground"), "transcript_path": world.work_transcript}
        code, out, err = in_shell(shell, form, json.dumps(sent).encode(), tmp_path)
        return Ended(code, out.replace(b"\r\n", b"\n"), err.replace(b"\r\n", b"\n"))

    with ThreadPoolExecutor(8) as pool:
        plain, net = (list(pool.map(partial(judged, form=form), commands)) for form in forms)

    assert {ended.code for ended in plain[:len(test_guard_reads.READS)]} == {0} and {ended.code for ended in plain[len(test_guard_reads.READS):]} == {2}
    assert net == plain
    with capsys.disabled():
        print(f"\n{shell}: {len(commands)} recorded commands, the same end and the same words with the net")


@pytest.mark.wheels
@pytest.mark.timeout(600)
def test_what_the_net_costs(tmp_path, monkeypatch, capsys):
    """200 hooks, every other one with the net, of this repo's own guard. The
    fastest of each are held to the limit: what other programs of the machine
    take is in all the others, and came to more than the net itself."""
    if "CI" in os.environ:
        pytest.skip("a machine of CI's is held to no time")
    world = repo_world.build(tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", os.pathsep.join([OWN_SCRIPTS, os.environ["PATH"]]))
    forms = {"as 0.24.1 wrote it": bootstrap.hook_command("git-guard", "tundra"), "with the net": bootstrap.scope_hook("git-guard", "tundra", "sh")["command"]}
    sent = json.dumps(HARMLESS | {"cwd": str(world.code / "Playground"), "transcript_path": world.work_transcript}).encode()
    took: dict[str, list[float]] = {name: [] for name in forms}
    for _ in range(100):
        for name, form in forms.items():
            begun = time.perf_counter()
            assert in_shell("sh", form, sent, tmp_path).code == 0
            took[name].append((time.perf_counter() - begun) * 1000)
    (plain, net), (fastest, with_net) = ([of(times) for times in took.values()] for of in (statistics.median, min))
    with capsys.disabled():
        print(f"\n200 hooks, the median of each: {plain:.1f} ms as 0.24.1 wrote it, {net:.1f} ms with the net, {net - plain:.1f} ms more; "
              f"the fastest: {fastest:.1f} and {with_net:.1f} ms")
    assert with_net - fastest <= (40 if WINDOWS else 5)


class Model(ThreadingHTTPServer):
    """A stand-in for the model on this machine: it asks for one command and
    then says that it is done."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Answers)
        self.told: list[str] = []


class Answers(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Model

    def log_message(self, *args) -> None:
        pass

    def handle(self) -> None:
        with suppress(ConnectionError):
            super().handle()

    def do_HEAD(self) -> None:
        self.answers(b"", "text/plain")

    def do_GET(self) -> None:
        self.answers(b"{}", "application/json")

    def answers(self, body: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        asked = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if "/messages" not in self.path or "count_tokens" in self.path or not asked.get("stream"):
            return self.answers(b'{"input_tokens": 1}', "application/json")
        results = [part for message in asked["messages"] if isinstance(message["content"], list) for part in message["content"] if part.get("type") == "tool_result"]
        self.server.told += [json.dumps(one["content"]) for one in results]
        if results or "Bash" not in {tool.get("name") for tool in asked.get("tools") or []}:
            block, delta, why = {"type": "text", "text": ""}, {"type": "text_delta", "text": "done"}, "end_turn"
        else:
            block, why = {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {}}, "tool_use"
            delta = {"type": "input_json_delta", "partial_json": json.dumps({"command": "echo ran > ran.txt", "description": "x"})}
        usage = {"input_tokens": 1, "output_tokens": 1}
        message = {"id": "msg_1", "type": "message", "role": "assistant", "model": asked.get("model"), "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}
        events = [{"type": "message_start", "message": message}, {"type": "content_block_start", "index": 0, "content_block": block},
                  {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": why, "stop_sequence": None}, "usage": usage}, {"type": "message_stop"}]
        self.answers("".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in events).encode(), "text/event-stream")


WHAT_CLAUDE_MAKES: dict[str, tuple[str, int | str | None, bool]] = {
    "a hook that says its shell": ('echo "$0 | bash ${BASH_VERSION:-no} | zsh ${ZSH_VERSION:-no}" > shell.txt', None, True),
    "a hook that ends with 2": ("echo no >&2; exit 2", None, False),
    "a hook that ends with 1": ("echo broken >&2; exit 1", None, True),
    "as 0.24.1 wrote it, no erudition": ("plain", None, True),
    "with the net, no erudition": ("net", None, False),
    "with the net, a broken one": ("net", 1, False),
    "with the net, one that refuses": ("net", 2, False),
    "with the net, one that says yes": ("net", 0, True),
    "with the net, one that hangs": ("net", "hangs", False),
    "with the net, one that takes the shell along": ("net", "takes the shell along", False),
    "the net's command alone, one that hangs": ("only the command", "hangs", True),
    "the net's command alone, one that takes the shell along": ("only the command", "takes the shell along", True),
}
"""The hook's command, what the stand-in for `erudition` ends with or does, and
whether the session's command runs. Each hook gets five seconds."""


@pytest.mark.wheels
@pytest.mark.timeout(600)
def test_what_claude_code_makes_of_each_end(tmp_path, capsys):
    """The real `claude -p` with a home, a config folder and settings of its
    own, a key that is none, and a stand-in for the model. On Windows the
    shell is Git Bash. A refusal quotes the hook's whole command first."""
    if (claude := shutil.which("claude")) is None:
        pytest.skip("no claude on the PATH")
    net = bootstrap.scope_hook("git-guard", "acme", "sh")
    forms = {"plain": {"command": bootstrap.hook_command("git-guard", "acme")}, "net": net, "only the command": {"command": net["command"]}}
    path = [folder for folder in os.environ["PATH"].split(os.pathsep) if not shutil.which("erudition", path=folder)]
    keep = {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "PROGRAMDATA",
            "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "LANG", "LC_ALL", "SHELL", "USER", "LOGNAME"}

    def tried(at: int) -> tuple[bool, str, str]:
        command, code, _ = list(WHAT_CLAUDE_MAKES.values())[at]
        folder = tmp_path / f"case {at}"
        work, home = folder / "work", folder / "home"
        for each in (work, home):
            each.mkdir(parents=True)
        there = Session(folder, "sh")
        if code is not None:
            there.erudition(err=b"BLOCKED: not this one\n" if code == 2 else b"", **({"then": code} if isinstance(code, str) else {"code": code}))
        hook = {"type": "command", "timeout": 5} | forms.get(command, {"command": command})
        hooks = {"PreToolUse": [{"matcher": "Bash", "hooks": [hook]}]}
        (work / "settings.json").write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
        model = Model()
        threading.Thread(target=model.serve_forever, daemon=True).start()
        env = {name: value for name, value in os.environ.items() if name.upper() in keep} | {
            "PATH": os.pathsep.join([str(there.bin), *path]), "STAND_IN": str(there.says), "HOME": str(home), "USERPROFILE": str(home),
            "APPDATA": str(home / "roaming"), "LOCALAPPDATA": str(home / "local"), "CLAUDE_CONFIG_DIR": str(home / "config"), "ANTHROPIC_API_KEY": "not-a-key",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{model.server_address[1]}", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}
        try:
            done = subprocess.run([claude, "-p", "go", "--settings", str(work / "settings.json"), "--dangerously-skip-permissions", "--strict-mcp-config"],
                                  cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        finally:
            model.shutdown()
            model.server_close()
        assert model.told, f"the session asked for no command: {done.stdout} {done.stderr}"
        shell = work / "shell.txt"
        return (work / "ran.txt").exists(), model.told[0].split("]: ")[-1], shell.read_text(encoding="utf-8").strip() if shell.exists() else ""

    version = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    with ThreadPoolExecutor(4) as pool:
        came = dict(zip(WHAT_CLAUDE_MAKES, pool.map(tried, range(len(WHAT_CLAUDE_MAKES))), strict=True))
    with capsys.disabled():
        print(f"\n{version}")
        for name, (ran, said, shell) in came.items():
            print(f"| {name} | {'ran' if ran else 'refused'} | {shell or said} |")
    assert {name: ran for name, (ran, _, _) in came.items()} == {name: ran for name, (_, _, ran) in WHAT_CLAUDE_MAKES.items()}
    assert all(came[name][1].startswith(REFUSED) for name in ("with the net, no erudition", "with the net, a broken one"))
