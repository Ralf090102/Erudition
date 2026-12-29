"""What the guard before each command loads, and what happens when a module of it doesn't load (v23/11).

Each hook is a process of its own that runs a copy of the package, in a vault with a work account and repos. A module is
damaged by a file of its name that comes first on the path, one of Python's own library too, so no install is touched."""

from __future__ import annotations

import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Iterator
from importlib.util import find_spec
from pathlib import Path
from typing import NamedTuple

import pytest
from repo_world import MANIFEST, SECONDS, World, build, git
from test_guard_reader import a_second  # noqa: F401  (a fixture)

import erudition
from erudition import guard as guard_rules
from erudition import hook_guard, review, shellread

REPAIR = "The user has to close every session and run uv tool install --force --no-cache erudition-mcp, then erudition upgrade."
AS_CLAUDE_CODE_RUNS_IT = """import atexit, os, runpy, sys
beside = {*sys.modules}
def tell():
    with open(os.environ["LOADED"], "w", encoding="utf-8") as told:
        print(*(name for name in sys.modules if name not in beside), file=told)
atexit.register(tell)
sys.argv[0] = "erudition"
runpy.run_module("erudition", run_name="__main__")
"""


class Said(NamedTuple):
    code: int
    out: str
    err: str
    loaded: tuple[str, ...]


@pytest.fixture(scope="module")
def package(tmp_path_factory) -> Path:
    """A folder with a copy of the package, and beside it one for what stands in for a module of Python's library. The
    copy's guard has all the time it needs, on any machine: how long it takes is asked with the marker `speed`."""
    lies = tmp_path_factory.mktemp("package")
    shutil.copytree(Path(erudition.__file__).parent, lies / "own" / "erudition", ignore=shutil.ignore_patterns("ui_static"))
    (lies / "library").mkdir()
    rules = lies / "own" / "erudition" / "hook_guard.py"
    text, lifted = re.subn(r"(?m)^(SECONDS|LONGEST|WAITS|SEARCH) = .+$", r"\1 = 60.0", rules.read_text(encoding="utf-8"))
    assert lifted == 4
    rules.write_text(text, encoding="utf-8", newline="\n")
    return lies


@pytest.fixture
def world(tmp_path, monkeypatch) -> World:
    """The work account's folder lies elsewhere on another machine, so whose session it is hangs on which one this is."""
    world = build(tmp_path, monkeypatch)
    world.write_manifest(f"{MANIFEST}\n[hosts.another.account_config_dir]\ntundra = '~/work/.claude'\n")
    world.approve()
    for name in ("Playground", "Kestrel"):
        repo = world.code / name
        for setting in ("user.name=x", "user.email=x@example.com"):
            git(repo, "config", *setting.split("="))
        (repo / "a.txt").write_text("one\n", encoding="utf-8")
        git(repo, "add", "a.txt")
    return world


def hook(package: Path, world: World, name: str, sent: dict, account: str, names_it: bool = True, has_a_key: bool = True) -> Said:
    """The hook `name` run by `account` as Claude Code runs it, and the modules it loaded, in their order. Without the
    folder of installed packages, where a finder of the repo's own install would give what is missing in the copy.
    `names_it`: a work account's own hook says whose it is."""
    is_work = account != "personal"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(package / "library"), str(package / "own")]), "PYTHONUTF8": "1",
           "LOADED": str(world.home / "loaded.txt")}
    if is_work:
        env["CLAUDE_CONFIG_DIR"] = str(world.work_config)
    if not has_a_key:
        del env["ERUDITION_HOST"]
    sent = {"transcript_path": world.work_transcript if is_work else world.personal_transcript, "cwd": str(world.code / "Playground"), **sent}
    done = subprocess.run([sys.executable, "-S", "-P", "-c", AS_CLAUDE_CODE_RUNS_IT, "hook", name, *(["--scope", account] if is_work and names_it else [])],
                          input=json.dumps(sent), capture_output=True, text=True, encoding="utf-8", env=env, cwd=world.home, timeout=60)
    loaded = (world.home / "loaded.txt").read_text(encoding="utf-8").split()
    return Said(done.returncode, done.stdout, done.stderr.strip(), tuple(name for name in loaded if name != "__main__"))


def guard(package: Path, world: World, case: Case, account: str, names_it: bool = True) -> Said:
    sent = {"command": case.sent} if isinstance(case.sent, str) else case.sent
    return hook(package, world, "git-guard", {"tool_name": case.tool, "tool_input": sent, "cwd": str(world.code / case.folder)},
                account, names_it, case.has_a_key)


def _cut(text: str) -> str:
    """Its first half and the beginning of a line that isn't whole."""
    return text[: text.index("\n", len(text) // 2)] + "\ndef cut(\n"


DAMAGES = {
    "missing": lambda text: "raise ModuleNotFoundError(f'No module named {__name__!r}', name=__name__)\n",
    "cut off": _cut,
    "raises": lambda text: f"{text}\nraise ValueError('no')\n",
}


class Damaged:
    """The module `name` in another state for a while: the copy's own, else a file that stands before Python's."""

    def __init__(self, package: Path, name: str, damage: str) -> None:
        *folders, last = name.split(".")
        own = package / "own"
        self.file = (own if name.startswith("erudition") else package / "library").joinpath(*folders, f"{last}.py")
        self.was = self.file.read_bytes() if self.file.exists() else None
        self.text = DAMAGES[damage](self.was.decode() if self.was else "x = 1\n" * 9)
        self.is_gone = damage == "missing" and self.was is not None

    def __enter__(self) -> None:
        self.file.unlink() if self.is_gone else self.file.write_text(self.text, encoding="utf-8", newline="\n")

    def __exit__(self, *ended: object) -> None:
        self.file.unlink(missing_ok=True) if self.was is None else self.file.write_bytes(self.was)


def loaded_late(package: Path, said: Said) -> Iterator[str]:
    """The modules that this run loaded once the guard was at work: those which importing it doesn't."""
    env = {**os.environ, "PYTHONPATH": str(package / "own")}
    at_first = subprocess.run([sys.executable, "-S", "-P", "-c", "import sys, runpy, erudition.cli, erudition.programs, erudition.hooks; print(*sys.modules)"],
                              capture_output=True, text=True, env=env, check=True, cwd=package).stdout.split()
    yield from (name for name in dict.fromkeys(said.loaded) if name not in at_first and name != "erudition.__main__" and _can_be_damaged(name))


def _can_be_damaged(name: str) -> bool:
    """Erudition's own and Python's, but no part of a package of its library: a file that stands before that would have to be all of it."""
    return name.startswith("erudition.") or ("." not in name and _is_pythons_file(name))


def _is_pythons_file(name: str) -> bool:
    """Not one that is written in C, which one Python has built in and the other in a file, nor one that was only looked for
    or is a part of another (`_weakrefset`)."""
    found = None if name in sys.builtin_module_names or name.startswith("_") else find_spec(name)
    return found is not None and (found.origin or "").endswith(".py")


class Case(NamedTuple):
    """A call, and how the guard ends for the work account and for the personal one while all of it loads."""

    sent: str | dict
    work: int
    personal: int
    folder: str = "Playground"
    tool: str = "Bash"
    has_a_key: bool = True
    """Whether `ERUDITION_HOST` says which machine of the manifest this one is."""


JUDGED = {
    "an ordinary command": Case("git status", 0, 0),
    "a commit on a machine that goes by its own name": Case("git commit -m x", 2, 0, has_a_key=False),
    "a forced push": Case("git push --force origin main", 2, 2),
    "a push that needs a reviewer": Case("git push origin main", 2, 2),
    "a merge that needs a reviewer": Case("gh pr merge 5", 2, 2),
    "a merge by a tool": Case({"repository": "Tundra/playground", "number": 5}, 2, 2, tool="mcp__t3-code__pull_request_merge"),
    "a merge by a tool on a machine that goes by its own name": Case({"repository": "Tundra/playground", "number": 5}, 2, 2,
                                                                     tool="mcp__t3-code__pull_request_merge", has_a_key=False),
    "a commit where the account may not write": Case("git commit -m x", 2, 0, "Kestrel"),
    "a commit where it may": Case("git commit -m x", 0, 0),
    "PowerShell": Case("git status", 0, 0, tool="PowerShell"),
    "a forced push in PowerShell": Case("git push --force origin main", 2, 2, tool="PowerShell"),
    "Python": Case("python3 -c 'from erudition import home; print(home.main)'", 0, 0),
}
FOR_THE_SEARCH = {"erudition.redact"}
"""What only the search of a commit for tokens loads: a commit that couldn't be searched goes ahead."""


@pytest.mark.parametrize("what", JUDGED)
def test_a_work_accounts_command_is_refused_when_a_module_it_needs_does_not_load(package, world, what):
    """Also by a hook whose command names no account, as one in a repo's own settings: whose session it is, it finds itself."""
    case = JUDGED[what]
    whole = guard(package, world, case, "tundra")
    assert whole.code == case.work, whole
    for name in loaded_late(package, whole):
        for damage in DAMAGES:
            with Damaged(package, name, damage):
                told = [guard(package, world, case, "tundra", names_it) for names_it in ((True, False) if damage == "missing" else (True,))]
            for said in told:
                if name in FOR_THE_SEARCH and case.work == 0:
                    assert said.code == 0 and "the commit isn't searched for tokens (" in said.err, (name, damage, said[:3])
                else:
                    assert said.code == 2 and "BLOCKED: git-guard doesn't work (" in said.err and REPAIR in said.err, (name, damage, said[:3])
    assert guard(package, world, case, "tundra")[:3] == whole[:3], "the package is whole again"


@pytest.mark.parametrize("what", JUDGED)
def test_the_personal_accounts_command_runs_with_one_line_when_a_module_does_not_load(package, world, what):
    case = JUDGED[what]
    whole = guard(package, world, case, "personal")
    assert whole.code == case.personal, whole
    for name in loaded_late(package, whole):
        for damage in DAMAGES:
            with Damaged(package, name, damage):
                said = guard(package, world, case, "personal")
            lines = said.err.splitlines()
            assert said.code == 0 and len(lines) == 1 and lines[0].startswith("erudition hook git-guard"), (name, damage, said[:3])
            assert json.loads(said.out) == {"systemMessage": lines[0]}, (name, damage)


@pytest.fixture
def fresh(package, tmp_path, monkeypatch) -> Iterator[Path]:
    """The first run after an install, and each one of a folder that can't be written to: nothing is compiled, and nothing
    that is compiled stays."""
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    shutil.copytree(package / "own", tmp_path / "fresh" / "own", ignore=shutil.ignore_patterns("__pycache__"))
    yield tmp_path / "fresh"
    assert not [*(tmp_path / "fresh").rglob("*.pyc")]


@pytest.mark.parametrize("account", ["tundra", "personal"])
def test_a_run_that_finds_no_compiled_files_and_may_write_none_judges_as_ever(package, fresh, world, account):
    for what, case in JUDGED.items():
        assert guard(fresh, world, case, account)[:3] == guard(package, world, case, account)[:3], what


@pytest.mark.speed
def test_a_run_that_finds_no_compiled_files_is_over_in_the_time_a_judgement_has(fresh, world, a_second, within):
    """All that a command needs is compiled inside the time that its judgement has. The whole run is held to it, with the
    start of Python: the best of three."""
    took, ended = [], {}
    for what, case in JUDGED.items():
        runs = []
        for _ in range(3):
            began = time.perf_counter()
            ended[what] = guard(fresh, world, case, "tundra").code
            runs.append(time.perf_counter() - began)
        took.append((what, min(runs)))
    within.each(took, SECONDS * a_second)
    assert ended == {what: case.work for what, case in JUDGED.items()}


@pytest.mark.parametrize("module", [guard_rules, hook_guard, review])
def test_each_pattern_that_is_compiled_when_it_is_needed_can_be(module):
    later = {name: pattern for name, pattern in vars(module).items() if isinstance(pattern, shellread._Later)}
    assert later and all(re.compile(pattern.pattern, pattern.flags) == pattern.search.__self__ for pattern in later.values())


GUARD = set("access cli config guard hook_account hook_guard hooks manifest programs records review shellread".split())
PROMPT = set("access arrivals cli config dailynote gate git_utils hook_account hook_inputs hooks inputs interface lint logline manifest programs projectnote records"
             " sessionrepo state transcript vault".split())
LIBRARY = set("collections contextlib contextvars copyreg datetime enum fnmatch functools glob hashlib heapq ipaddress json keyword ntpath operator pathlib posixpath queue re"
              " reprlib shlex string threading tomllib typing urllib warnings".split())
"""Of Python's own library, what one or the other version of Python loads for the guard, on one system or the other."""
FOR_THE_PROMPT = LIBRARY | set("annotationlib ast base64 bisect copy dataclasses dis encodings hmac inspect linecache locale opcode random secrets selectors signal struct subprocess"
                               " token tokenize weakref".split())


def _of_python(said: Said) -> set[str]:
    return {top for name in said.loaded if (top := name.partition(".")[0]) != "erudition" and _is_pythons_file(top)}


def _own(said: Said) -> set[str]:
    return {name.removeprefix("erudition.") for name in said.loaded if name.startswith("erudition.") and name.count(".") == 1} - {"__main__"}


def test_the_guard_before_each_command_loads_these_modules_and_no_other(package, world):
    """A module that joins is loaded again before every shell command of every session: say here what it costs, or load it
    where a command needs it (`erudition.records` says what a class costs, `shellread.lazily` a pattern)."""
    for command in ("git status", "ls -la | head -3", "uv run pytest -q tests/test_x.py 2>&1 | tail -5"):
        for account in ("tundra", "personal"):
            said = guard(package, world, Case(command, 0, 0), account)
            assert (said.code, said.out, said.err) == (0, "", "") and _own(said) == GUARD, (command, account)
            assert _of_python(said) <= LIBRARY, (command, account)


def test_the_hook_at_each_message_loads_these_modules_and_none_of_the_page(package, world):
    for account in ("tundra", "personal"):
        said = hook(package, world, "prompt", {"session_id": "s", "prompt": "what no hint names"}, account)
        assert (said.code, json.loads(said.out), said.err) == (0, {}, "") and _own(said) == PROMPT, account
        assert _of_python(said) <= FOR_THE_PROMPT, account


BARE_STARTS = {"darwin": 4.0, "linux": 6.5, "win32": 5.5}
"""What the guard before an ordinary command takes at most, in bare starts of the same Python: the most of three runs of
`Speed` on Linux with 3.15 and on Windows with 3.11, and of three on a Mac with 3.15, plus a quarter each. 0.25.0's took
11 on Linux, 7 on Windows and 5 to 6 on a Mac."""


@pytest.mark.speed
def test_the_guard_before_an_ordinary_command_takes_few_bare_starts_of_python(package, world, within):
    """In starts of Python, since a machine that is slow at one is slow at both; in turns, so that a stop hits both."""
    env = {**os.environ, "PYTHONPATH": str(package / "own"), "CLAUDE_CONFIG_DIR": str(world.work_config)}
    sent = json.dumps({"transcript_path": world.work_transcript, "cwd": str(world.code / "Playground"), "tool_name": "Bash",
                       "tool_input": {"command": "git status"}})
    took: dict[str, list[float]] = {"bare": [], "guard": []}
    for turn in range(16):
        for what, argv in (("bare", ["-c", ""]), ("guard", ["-m", "erudition", "hook", "git-guard", "--scope", "tundra"])):
            began = time.perf_counter()
            done = subprocess.run([sys.executable, "-S", "-P", *argv], input=sent, capture_output=True, text=True, encoding="utf-8", env=env,
                                  cwd=world.home, timeout=60)
            assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), what
            if turn:
                took[what].append(time.perf_counter() - began)
    bare, guards = (statistics.median(took[what]) for what in ("bare", "guard"))
    within(guards, BARE_STARTS[sys.platform] * bare, f"the guard, {guards / bare:.2f} bare starts of {bare * 1000:.1f} ms,")
    assert guard(package, world, forced := JUDGED["a forced push"], "tundra").code == forced.work, "it was the guard that answered so soon"
