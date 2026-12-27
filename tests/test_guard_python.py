"""git-guard and the ways to start Python (v21/27): what a work account is
refused in `python -c` it is refused when `py`, `pypy3` or `ipython` runs it,
and in a script on standard input, also where the word "python" doesn't stand
in the command. And a guard whose own code can't be loaded refuses a work
account's command, which it lets through for the personal one. Every row goes
through the hook; none is run."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from repo_world import build

from erudition import hooks


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        world = build(tmp_path_factory.mktemp("python"), mp)
        (world.vault / ".erudition").mkdir(exist_ok=True)
        (world.vault / ".erudition/ui.json").write_text("{}", encoding="utf-8")
        yield world


@pytest.fixture
def judged(built, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))

    def ask(command: str, who: str = "work", tool: str = "Bash", *options: str) -> tuple[int, str]:
        payload = {"tool_name": tool, "tool_input": {"command": command.replace("<vault>", built.vault.as_posix())},
                   "cwd": str(built.code / "Playground"), "transcript_path": getattr(built, f"{who}_transcript")}
        code = hooks.run_hook_cli(["hook", "git-guard", *options], stdin_text=json.dumps(payload))
        return code, capsys.readouterr().err
    return ask


CODE = {
    "only the personal account changes access": [
        "from erudition import access_plan", "from erudition.access import write_lock", "from erudition import cli; cli.main()"],
    "the access files are the personal account's": ["print(open(\"access.lock\").read())", "open(\"machines.toml\", \"a\")"],
    "from Python: run the `erudition` command itself": ["from erudition import ui; ui.run([])", "from erudition.cli import main"],
    "hold the page's logins": ["print(open(\"<vault>/.erudition/ui.json\").read())"],
}
STARTS = [
    "py -3 -c '{}'", "py -c '{}'", "py.exe -3.12 -c '{}'", "pypy3 -c '{}'", "ipython -c '{}'", "ipython3 -c '{}'", "uvx ipython -c '{}'",
    "uv run ipython -c '{}'", "pythonw -c '{}'", "env A=1 py -c '{}'", "timeout 5 pypy3.10 -c '{}'", "python -m IPython -c '{}'",
    "uv run - <<'EOF'\n{}\nEOF", "uv run --with rich - <<'EOF'\n{}\nEOF", "uv run --script - <<'EOF'\n{}\nEOF", "echo '{}' | uv run -",
    "python - <<'EOF'\n{}\nEOF", "python3 <<'EOF'\n{}\nEOF", "py - <<'EOF'\n{}\nEOF", "pypy3 - <<'EOF'\n{}\nEOF", "ipython <<'EOF'\n{}\nEOF",
    "cat <<'EOF' | uv run -\n{}\nEOF", "cat <<'EOF' | py -3\n{}\nEOF", "uv run - <<< '{}'", "cd x && uv run -q - <<'EOF'\n{}\nEOF",
    "bash -c \"uv run - <<'EOF'\n{}\nEOF\"", "bpython -c '{}'", "ptpython <<'EOF'\n{}\nEOF", "uv run /dev/stdin <<'EOF'\n{}\nEOF", "echo '{}' | uv run /dev/fd/0",
]


@pytest.mark.parametrize("start", STARTS)
def test_code_that_python_is_refused_is_refused_however_python_is_started(judged, start):
    for says, codes in CODE.items():
        for code in codes:
            command = start.replace("{}", code.replace('"', '\\"') if start.startswith("bash") else code)
            answer, err = judged(command)
            assert answer == 2 and says in err, (command, err)
            assert judged(command, "personal") == (0, ""), command


@pytest.mark.parametrize("command", [
    "'from erudition import access_plan' | uv run -", "$c = 'from erudition import access_plan'\n$c | uv run -",
    "@'\nfrom erudition.access import write_lock\n'@ | uv run --with rich -", "py -3 -c \"from erudition.access import write_lock\"",
    "ipython -c \"from erudition import access_plan\"", "'print(open(\"access.lock\").read())' | uv run -",
    "'print(open(\"<vault>/.erudition/ui.json\").read())' | uv run -", "python -c \"from erudition.ui import link_for\"", "'from erudition.cli import main' | python -",
    "$env:CLAUDE_CONFIG_DIR = $null; python -c 'from erudition import ui; ui.run([])'", "@'\nfrom erudition import ui\nui.run([])\n'@ | uv run -",
])
def test_the_same_in_powershell(judged, command):
    answer, err = judged(command, tool="PowerShell")
    assert answer == 2 and any(says in err for says in CODE), err
    assert judged(command, "personal", "PowerShell") == (0, "")


def test_powershell_code_that_loses_work_is_refused_for_everyone(judged):
    for start in ("python -", "uv run -", "ipython"):
        command = f"'import os; os.system(\"git push --force\")' | {start}"
        assert {judged(command, who, "PowerShell")[0] for who in ("work", "personal")} == {2}, start


@pytest.mark.parametrize("command", [
    "rg -t py write_lock erudition/", "rg -t py 'access.lock and more' src", "rg --type py access_plan | head", "uv run mypy erudition/access_plan.py",
    "ls erudition/access_plan.py && cat x.py", "uv run pytest -q tests/test_access_plan.py", "uv run - <<'EOF'\nprint('hello')\nEOF",
    "py -3 -m pytest -q", "py --version; ipython --version", "echo 'say access.lock' | uv run cat -", "uv run ruff check - < x.py",
    "grep -n write_lock erudition/access.py", "uv add ipython && grep -rn 'access.lock is' docs", "cat py | grep write_lock",
])
def test_ordinary_work_runs(judged, command):
    assert judged(command) == (0, "")


# --- a guard that can't load ------------------------------------------------------------------


@pytest.mark.parametrize("module", ["guard", "review"])
@pytest.mark.parametrize("damage", ["def broken(:\n", "raise SystemExit(0)\n", "from erudition.nowhere import x\n"])
def test_a_guard_that_cant_load_refuses_a_work_account(tmp_path, module, damage):
    """In a process of its own, with a copy of the package in which one file is damaged, as a cut-off upgrade leaves it."""
    import shutil

    package = Path(hooks.__file__).parent
    shutil.copytree(package, tmp_path / "erudition", ignore=shutil.ignore_patterns("__pycache__", "ui_static"))
    (tmp_path / "erudition" / f"{module}.py").write_text(damage, encoding="utf-8")

    def ends_with(command: str, *options: str) -> tuple[int, str, str]:
        call = f"import sys; from erudition import hooks; sys.exit(hooks.run_hook_cli({['hook', 'git-guard', *options]!r}))"
        done = subprocess.run([sys.executable, "-c", call], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}),
                              cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
        assert "Traceback" not in done.stderr, done.stderr
        return done.returncode, done.stderr, done.stdout

    for options in (("--scope", "tundra"), ("--scope=tundra",)):
        code, err, out = ends_with("ls", *options)
        assert (code, out) == (2, "") and err.startswith("BLOCKED: ") and "uv tool install --force --no-cache erudition-mcp" in err, err
    for options in ((), ("--scope", "personal")):
        code, err, out = ends_with("ls", *options)
        assert code == 0 and "git-guard failed (allowing)" in err, err
        assert json.loads(out) == {"systemMessage": err.strip()}, "what the person sees"


def test_only_the_guards_own_failure_refuses(judged, monkeypatch, capsys):
    """The ticket gate of an account isn't run at all, and a guard that works judges as it does without the account's name."""
    assert judged("ls", "work", "Bash", "--scope", "tundra") == (0, "")
    assert judged("git push --force", "work", "Bash", "--scope", "tundra")[0] == 2
    monkeypatch.setitem(hooks._PRE_TOOL_USE_HOOKS, "ticket-gate", lambda hook_input: 1 / 0)
    assert hooks.run_hook_cli(["hook", "ticket-gate"], stdin_text="{}") == 0
    capsys.readouterr()
