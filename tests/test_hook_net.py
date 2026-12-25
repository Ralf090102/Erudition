"""The net under a work account's `git-guard` and `thread-filter` (v22/02): the
command that `bootstrap --scope` writes, run by the shells that Claude Code runs
hooks with.

The `erudition` here is a stand-in that ends as it is told, so these tests prove
what each shell makes of every end."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

from erudition import bootstrap

WINDOWS = sys.platform == "win32"
GIT_BASH = r"C:\Program Files\Git\bin\bash.exe"
POWERSHELL = [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"]
ADDED = "\n; if (-not $?) { if ($LASTEXITCODE -eq 2) { exit 2 } }\n; if (-not $?) { exit 1 }"
"""What Claude Code 2.1.356 puts behind a hook's command in PowerShell, up to
its look for a command that is only strings."""
SHELLS = {name: argv for name, argv in {
    "sh": [GIT_BASH if WINDOWS else "/bin/sh", "-c"],
    "dash": ["/bin/dash", "-c"],
    "powershell": POWERSHELL,
    "pwsh": [shutil.which("pwsh") or "", *POWERSHELL[1:]],
}.items() if os.path.isfile(argv[0])}

NOTE = {"hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "updatedMCPToolOutput": '{"note": "Erudition couldn\'t check this thread, so its content is hidden. Run erudition doctor from the personal account."}'}}
REFUSED = ("Erudition couldn't check this command, so it is refused. The user has to run erudition doctor --scope acme in a terminal of their own, "
           "or uv tool install --force erudition-mcp if erudition isn't found.")
TRACEBACK = b'Traceback (most recent call last):\n  File "cli.py", line 3\nSyntaxError: invalid syntax\n'

STAND_IN = """import json, os, sys
said = json.load(open(os.environ["STAND_IN"], encoding="utf-8"))
with open(os.environ["STAND_IN"] + ".calls", "a", encoding="utf-8") as calls:
    calls.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
sys.stdout.buffer.write(bytes.fromhex(said["out"]))
sys.stdout.buffer.flush()
sys.stderr.buffer.write(bytes.fromhex(said["err"]))
sys.stderr.buffer.flush()
if said["code"] is None:
    os.kill(os.getpid(), 9)
os._exit(said["code"])
"""


class Ended(NamedTuple):
    code: int
    out: bytes
    err: bytes


class Session:
    """What a hook of Claude Code finds: a folder on the PATH with the
    stand-in, or with nothing, and a shell."""

    def __init__(self, tmp: Path, shell: str) -> None:
        self.tmp, self.shell, self.bin = tmp, shell, tmp / "a bin"
        self.bin.mkdir()
        self.says = tmp / "says.json"
        self.calls = tmp / "says.json.calls"

    def erudition(self, code: int | None = 0, out: bytes = b"", err: bytes = b"") -> None:
        """Put a program there that ends with `code`, None for one that is killed."""
        self.says.write_text(json.dumps({"code": code, "out": out.hex(), "err": err.hex()}), encoding="utf-8")
        (self.tmp / "stand_in.py").write_text(STAND_IN, encoding="utf-8")
        python, script = Path(sys.executable).as_posix(), (self.tmp / "stand_in.py").as_posix()
        (self.bin / "erudition").write_text(f'#!/bin/sh\nexec "{python}" "{script}" "$@"\n', encoding="utf-8", newline="\n")
        (self.bin / "erudition").chmod(0o755)
        if WINDOWS:
            (self.bin / "erudition.cmd").write_text(f'@"{python}" "{script}" %*\n', encoding="utf-8")

    def runs(self, command: str, sent: bytes = b'{"tool_name": "Bash"}') -> Ended:
        """What a hook with this command comes to."""
        system = [r"C:\Windows\System32"] if WINDOWS else ["/usr/bin", "/bin"]
        env = os.environ | {"PATH": os.pathsep.join([str(self.bin), *system]), "STAND_IN": str(self.says)}
        added = ADDED if self.shell in ("powershell", "pwsh") else ""
        done = subprocess.run([*SHELLS[self.shell], command + added], input=sent, capture_output=True, env=env, cwd=self.tmp, timeout=60)
        return Ended(done.returncode, done.stdout, done.stderr)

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


ENDS = {"a traceback": (1, TRACEBACK), "uv's program without its Python": (103, b"No Python at '\"C:\\gone\"'\n"), "said nothing": (1, b""), "killed": (None, b"")}


@pytest.mark.parametrize("code, err", ENDS.values(), ids=ENDS)
def test_a_command_that_the_guard_did_not_judge_is_refused_with_what_to_do(session, code, err):
    session.erudition(code, err=err)
    ended = session.hook("git-guard")
    lines = ended.err.decode().splitlines()
    assert ended.code == 2 and lines.count(REFUSED) == 1, ended
    assert all(line in lines for line in err.decode().splitlines())
    if session.shell in ("sh", "dash"):
        assert lines[0] == REFUSED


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


@pytest.mark.parametrize("code, out", [(1, b""), (1, b'{"hookSpecificOutput": {"upda'), (0, b""), (2, b"{}\n"), (None, b"{}\n")],
                         ids=["a traceback", "half an answer", "nothing", "a refusal", "killed"])
def test_an_answer_that_was_not_filtered_is_hidden(session, code, out):
    session.erudition(code, out, TRACEBACK)
    ended = session.hook("thread-filter")
    assert ended.code == 0 and json.loads(ended.out) == NOTE, ended


def test_an_answer_is_hidden_when_there_is_no_erudition(session):
    ended = session.hook("thread-filter")
    assert ended.code == 0 and json.loads(ended.out) == NOTE, ended
