"""`scripts/new_tests.py`: a pull request says what its new and changed tests cost, and which fail when the machine is
busy (v23/06). Each test here has a repo of its own with a `main` and a branch, and runs the script on it as the workflow
does. What the workflow does around it (a failed install, the base it names) is read from its file."""

from __future__ import annotations

import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pytest

from page_world import git

SCRIPT = Path(__file__).parents[1] / "scripts/new_tests.py"

MAIN = '''
import pytest

ROWS = [1, 2]
OTHERS = [3]


def test_kept():
    assert True


def test_changed():
    assert 1 == 1


@pytest.mark.parametrize("row", [1, 2])
def test_with_rows(row):
    assert row


@pytest.mark.parametrize("row", ROWS)
def test_with_a_table(row):
    assert row


@pytest.mark.parametrize("row", OTHERS)
def test_with_another_table(row):
    assert row


def test_moved():
    assert True


def test_gone():
    assert True


class TestThem:
    def test_kept_in_a_class(self):
        assert True


def helper():
    return 1
'''


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "tests").mkdir(parents=True)
        self.write("pyproject.toml", '[tool.pytest.ini_options]\naddopts = "-m \'not speed\'"\nmarkers = ["speed", "smoke", "wheels"]\n')
        self.write("tests/test_all.py", MAIN)
        self.write("erudition/a.py", "A = 1\n")
        git(root, "init", "-q", "-b", "main")
        self.commit()
        git(root, "switch", "-q", "-c", "work")

    def write(self, rel: str, text: str) -> None:
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text, encoding="utf-8", newline="\n")

    def edit(self, old: str, new: str, rel: str = "tests/test_all.py") -> None:
        text = (self.root / rel).read_text(encoding="utf-8")
        assert text.count(old) == 1, old
        self.write(rel, text.replace(old, new))

    def commit(self) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "x")


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path / "repo")


# --- what is new --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("new_tests", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["new_tests"] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules["new_tests"]


NEW = {
    "a new function": (("def helper", "def test_new():\n    assert True\n\n\ndef helper"), ["test_all.py::test_new"]),
    "an async one": (("def helper", "async def test_new():\n    assert True\n\n\ndef helper"), ["test_all.py::test_new"]),
    "one in a class": (("class TestThem:", "class TestThem:\n    def test_new(self):\n        assert True\n"), ["test_all.py::TestThem::test_new"]),
    "a changed assertion": (("assert 1 == 1", "assert 1 == 1 + 0"), ["test_all.py::test_changed"]),
    "a decorator more": (("def test_kept()", "@pytest.mark.smoke\ndef test_kept()"), ["test_all.py::test_kept"]),
    "a decorator of its class": (("class TestThem", "@pytest.mark.smoke\nclass TestThem"), ["test_all.py::TestThem::test_kept_in_a_class"]),
    "a row in a decorator": (('"row", [1, 2]', '"row", [1, 2, 3]'), ["test_all.py::test_with_rows"]),
    "a row in the table that a decorator names": (("ROWS = [1, 2]", "ROWS = [1, 2, 3]"), ["test_all.py::test_with_a_table"]),
    "a row in a table that another table names": (("OTHERS = [3]", "MORE = [5]\nOTHERS = [3, *MORE]"), ["test_all.py::test_with_another_table"]),
    "a deleted one": (("def test_gone():\n    assert True\n", ""), []),
    "a helper": (("return 1", "return 2"), []),
    "a line above": (("import pytest", "import os\nimport pytest"), []),
}


@pytest.mark.parametrize("edit, new", NEW.values(), ids=NEW)
def test_a_test_is_new_when_its_source_is_another(script, repo, edit, new):
    repo.edit(*edit)
    assert script.changed(repo.root, "main").tests == [f"tests/{name}" for name in new]
    repo.commit()
    assert script.changed(repo.root, "main").tests == [f"tests/{name}" for name in new], "committed or not"


def test_a_test_that_only_moved_to_another_file_is_not_new_and_a_copy_is(script, repo):
    moved = "def test_moved():\n    assert True\n"
    repo.edit(moved, "")
    repo.write("tests/test_other.py", f"{moved}\n\ndef test_kept():\n    assert True\n")
    assert script.changed(repo.root, "main").tests == ["tests/test_other.py::test_kept"]


def test_a_file_that_does_not_parse_is_named(script, repo):
    repo.write("tests/test_broken.py", "def test_x(:\n")
    repo.edit("assert 1 == 1", "assert 1 == 2 - 1")
    found = script.changed(repo.root, "main")
    assert (found.tests, found.unread) == (["tests/test_all.py::test_changed"], ["tests/test_broken.py"])


def test_a_change_below_a_page_break_is_seen(script, repo):
    """Python counts a form feed as no new line."""
    repo.write("tests/test_all.py", "A = 1\n\f\n\f\ndef test_x():\n    a = 1\n    assert a\n")
    repo.commit()
    repo.edit("assert a", "assert a + 1")
    assert script.changed(repo.root, "HEAD").tests == ["tests/test_all.py::test_x"]


def test_what_main_got_since_is_not_the_branchs(script, repo):
    git(repo.root, "switch", "-q", "main")
    repo.edit("def helper", "def test_of_main():\n    assert True\n\n\ndef helper")
    repo.commit()
    git(repo.root, "switch", "-q", "work")
    repo.write("tests/test_mine.py", "def test_mine():\n    assert True\n")
    repo.commit()
    assert script.changed(repo.root, "main").tests == ["tests/test_mine.py::test_mine"]


# --- the report ---------------------------------------------------------------------------


class Report(NamedTuple):
    code: int
    summary: str
    log: str

    @property
    def seen(self) -> str:
        """The summary as a person reads it."""
        return html.unescape(self.summary.replace("<code>", "").replace("</code>", ""))


@pytest.fixture
def report(repo, tmp_path):
    """Runs the script as the workflow does, with two copies and one worker each. Its temp folder is one of its own: the
    workflow plays these tests too, in copies whose folders have the same names."""
    temp = tmp_path / "temp"
    temp.mkdir()

    def _report(*more: str, base: str = "main") -> Report:
        summary = tmp_path / "summary.md"
        summary.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, str(SCRIPT), "--base", base, "--copies", "2", "--workers", "1", *more], cwd=repo.root, capture_output=True,
                              text=True, encoding="utf-8", env={**os.environ, **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(temp)),
                                   "GITHUB_STEP_SUMMARY": str(summary), "GITHUB_ACTIONS": "true"},
                              stdin=subprocess.DEVNULL, timeout=120, check=False)
        return Report(done.returncode, summary.read_text(encoding="utf-8"), done.stdout + done.stderr)

    return _report


ONCE_AT_A_TIME = '''
import time
from pathlib import Path


def test_alone():
    place = Path(__file__).with_name("taken")
    place.touch(exist_ok=False)
    time.sleep(6)
    place.unlink()


def test_wrong():
    assert 1 == 2


def test_sound():
    assert True
'''


def test_a_test_that_fails_beside_another_copy_is_named_apart_from_one_that_always_fails(repo, report):
    repo.write("tests/test_mine.py", ONCE_AT_A_TIME)
    repo.write("erudition/a.py", "A = 1\nB = 2\n")
    said = report()
    assert said.code == 1
    first, rest = said.seen.split("\n", 1)
    assert "3 functions, 3 cases" in first and "run once, then in 2 copies at once" in first
    assert "Tests +18 lines, Erudition +1." in rest
    failed, _, under_load = rest.partition("**Slowest**")[0].partition("**Failed under load: 1**")
    assert "**Failed: 1**" in failed and "- test_mine.py::test_wrong: assert 1 == 2" in failed
    assert "- test_mine.py::test_alone, 1 of 2 copies: FileExistsError: " in under_load
    assert "test_alone" not in failed and "test_sound" not in failed + under_load
    warnings = [line for line in said.log.splitlines() if line.startswith("::warning ")]
    assert len(warnings) == 2 and "test_wrong" in warnings[0] and "test_alone" in warnings[1]


def test_a_test_that_fails_only_under_load_blocks_the_merge(repo, report):
    """`Tests` is green for it. Of a version's pull requests one had such a test, was merged unread, and its cause was Erudition's."""
    repo.write("tests/test_mine.py", ONCE_AT_A_TIME.replace("assert 1 == 2", "assert True"))
    said = report()
    assert (said.code, "**Failed under load: 1**" in said.seen, "**Failed: " in said.seen) == (1, True, False)


def test_a_test_that_fails_anyway_blocks_the_merge(repo, report):
    repo.write("tests/test_mine.py", "def test_wrong():\n    assert 1 == 2\n")
    said = report()
    assert (said.code, "**Failed: 1**" in said.seen, "**Failed under load" in said.seen) == (1, True, False)


WHICH_RUN = "import os\nimport time\nfrom pathlib import Path\n\nRUN = Path(os.environ['TMPDIR']).parent.name\n\n"
"""`once`, `copy-1`, ...; the test's own name while pytest only looks for the cases."""

BROKEN = {
    "the first run ends": ("tests/conftest.py", "once", "os._exit(3)", "the first run: pytest ended with 3"),
    "a copy ends": ("tests/conftest.py", "copy-1", "os._exit(9)", "copy 1: pytest ended with 9"),
    "a copy fails at its end": ("tests/conftest.py", "copy-2", "def pytest_sessionfinish(session):\n        raise OSError('No space left')", "copy 2: pytest ended with "),
    "a copy can't read the file": ("tests/test_mine.py", "copy-1", "raise OSError('No space left')", "copy 1: pytest ended with "),
}


@pytest.mark.parametrize("file, run, does, told", BROKEN.values(), ids=BROKEN)
def test_a_run_that_breaks_off_blocks_the_merge(repo, report, file, run, does, told):
    """As when the memory runs out. It looked like one that the time ended, which blocks nothing."""
    repo.write("tests/test_mine.py", "def test_sound():\n    pass\n")
    before = (repo.root / file).read_text(encoding="utf-8") if (repo.root / file).exists() else ""
    repo.write(file, f"{WHICH_RUN}if RUN == {run!r}:\n    {does}\n\n\n{before}")
    said = report()
    assert said.code == 1 and "**Runs that broke off: 1**" in said.seen and f"\n- {told}" in said.seen
    assert " in time" not in said.seen and "The time was over" not in said.seen
    assert [line.startswith("::warning title=New tests::") for line in said.log.splitlines() if line.startswith("::")] == [True]


def test_a_test_whose_group_lets_no_two_run_at_once_runs_in_one_copy(repo, report):
    """The suite keeps that promise (`--dist=loadgroup`), so five copies at once would find what can't happen there."""
    repo.write("tests/test_mine.py", ONCE_AT_A_TIME.replace("assert 1 == 2", "assert True").replace("def test_alone", '@pytest.mark.xdist_group("some")\ndef test_alone')
               .replace("import time\n", "import time\n\nimport pytest\n", 1))
    said = report()
    assert said.code == 0 and "3 cases, " in said.seen and "run once, then in 2 copies at once" in said.seen
    assert "1 case ran in one copy only, since no two tests of a group run at once." in said.seen and "The time was over" not in said.seen


def test_new_tests_that_hold_under_load_block_nothing(repo, report):
    repo.write("tests/test_mine.py", "def test_sound():\n    pass\n")
    said = report()
    assert (said.code, "1 case, " in said.seen, "::warning " in said.log) == (0, True, False)


def test_no_new_test_is_one_line(repo, report):
    repo.write("erudition/a.py", "A = 2\n")
    said = report()
    assert (said.code, said.summary) == (0, "No new or changed tests.\n")


def test_what_is_not_run_here_is_counted(repo, report):
    repo.write("tests/test_mine.py", '''
import pytest


@pytest.mark.speed
def test_fast():
    pass


@pytest.mark.skipif(True, reason="Windows only")
@pytest.mark.parametrize("n", [1, 2])
def test_there(n):
    pass
''')
    said = report()
    assert said.code == 0 and "2 functions, 0 cases" in said.seen.splitlines()[0]
    assert "Not run here: 2 skipped (Windows only), 1 marked speed." in said.seen


@pytest.mark.parametrize("minutes", ["0.1", "0.01"])
def test_a_test_that_hangs_ends_with_the_time_and_never_counts_as_passed(repo, report, minutes):
    """The quick one beside it is counted or named, whichever the machine had the time for: on a busy one the time is over
    before pytest has begun, as it always is with the shorter."""
    repo.write("tests/test_mine.py", "import time\n\n\ndef test_a_quick():\n    pass\n\n\ndef test_b_hangs():\n    time.sleep(100)\n")
    began = time.monotonic()
    said = report("--minutes", minutes)
    assert said.code == 0 and time.monotonic() - began < 60
    not_run = [name for name in ("test_a_quick", "test_b_hangs") if f"\n- test_mine.py::{name}\n" in said.seen]
    assert "test_b_hangs" in not_run and f"**Not run in time: {len(not_run)}**" in said.seen
    how = "1 case, 0 s** (run once, with no time left for the copies)" if len(not_run) == 1 else "0 cases, 0 s** (none ran)"
    assert f"2 functions, {how}" in said.seen.splitlines()[0]


def test_what_a_run_tells_while_it_is_ended_is_no_test_that_failed(script, repo, monkeypatch):
    """Where its worker goes first, as on Windows, pytest lives on for a moment and takes that for a crash of the test."""
    repo.write("tests/test_mine.py", "import time\n\n\ndef test_hangs():\n    time.sleep(100)\n")
    kill = script.kill

    def its_worker_first(run: subprocess.Popen) -> None:
        log = Path(next(option for option in run.args if option.startswith("--report-log=")).removeprefix("--report-log="))
        with log.open("a", encoding="utf-8") as told:
            told.write(json.dumps({"$report_type": "TestReport", "nodeid": "tests/test_mine.py::test_hangs", "outcome": "failed", "when": "???", "duration": 0,
                                   "longrepr": "worker 'gw0' crashed while running 'tests/test_mine.py::test_hangs'"}) + "\n")
        kill(run)

    monkeypatch.setattr(script, "kill", its_worker_first)
    text, warnings, blocks = script.report(repo.root, "main", 2, "1", 0.01)
    assert "**Not run in time: 1**" in text and "**Failed" not in text and not blocks
    assert warnings == ["::warning title=New tests::The time was over: 1 case didn't run, 0 not in every copy"]


def test_that_no_copy_began_in_time_is_told(script, repo, monkeypatch):
    """The first run took all of it, as on a slow machine."""
    repo.write("tests/test_mine.py", "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n")
    end = script.end

    def takes_all_of_it(run: subprocess.Popen, until: float, folder: Path) -> object:
        ran = end(run, until, folder)
        monkeypatch.setattr(script, "time", SimpleNamespace(monotonic=lambda: time.monotonic() + 600))
        return ran

    monkeypatch.setattr(script, "end", takes_all_of_it)
    text, warnings, blocks = script.report(repo.root, "main", 2, "1", 5)
    assert "2 cases, " in text and "(run once, with no time left for the copies)" in text and not blocks
    assert "The time was over before 2 cases had run in every copy." in text
    assert warnings == ["::warning title=New tests::The time was over: 0 cases didn't run, 2 not in every copy"]


def test_without_a_copy_there_is_no_report(script, capsys):
    """It would call the time over, which it isn't."""
    with pytest.raises(SystemExit) as ended:
        script.main(["--copies", "0"])
    assert ended.value.code == 2 and "--copies: it has to be 1 or more" in capsys.readouterr().err


def test_a_copy_that_the_time_ends_blocks_nothing_and_is_told(repo, report):
    repo.write("tests/test_mine.py", f"{WHICH_RUN}\ndef test_slow_in_a_copy():\n    time.sleep(100 * (RUN != 'once'))\n")
    said = report("--minutes", "0.2")
    assert said.code == 0 and "::warning title=New tests::The time was over: " in said.log
    assert "The time was over before 1 case had run in every copy." in said.seen or "**Not run in time: 1**" in said.seen or "no time left for the copies" in said.seen


def test_without_what_every_test_needs_there_is_no_report(repo, report):
    """pytest collects nothing then, which isn't the new tests' doing."""
    repo.write("tests/conftest.py", "import nothing_of_this_name\n")
    repo.write("tests/test_mine.py", "def test_mine():\n    pass\n")
    said = report()
    why = "The report couldn't be made: pytest: ModuleNotFoundError: No module named 'nothing_of_this_name'"
    assert said.code == 1 and said.seen == why.replace("made:", "made**:").replace("The", "**The") + "\n"
    assert f"::warning title=New tests::{why}" in said.log


@pytest.mark.parametrize("fault", ["no base", "a file that can't be imported", "a test file that doesn't parse"])
def test_new_tests_that_nobody_could_look_at_block_the_merge(repo, report, fault):
    """What can't be judged counts as a no, else a fault of the script opens the gate without a word."""
    repo.write("tests/test_mine.py", {"no base": "def test_mine():\n    pass\n", "a file that can't be imported": "import nothing_of_this_name\n\n\ndef test_mine():\n    pass\n",
                                      "a test file that doesn't parse": "def test_mine(:\n"}[fault])
    said = report(base="gone") if fault == "no base" else report()
    assert said.code == 1 and "::warning " in said.log
    if fault == "no base":
        assert said.seen.startswith("**The report couldn't be made**: git merge-base: ")
    else:
        why = "it doesn't parse" if fault == "a test file that doesn't parse" else "ModuleNotFoundError: No module named 'nothing_of_this_name'"
        assert "0 cases, 0 s** (none ran)" in said.seen.splitlines()[0]
        assert f"**Files that couldn't be read: 1**\n\n- test_mine.py: {why}\n" in said.seen


HOSTILE = "::error::x `a` | [b](https://example.com) <b> @someone ##[error]y"


def test_a_tests_name_and_message_are_plain_text_and_no_command(repo, report):
    """GitHub obeys a line that begins with `::`, and one with `##[` in it anywhere."""
    repo.write("tests/test_mine.py", f'import pytest\n\n\n@pytest.mark.parametrize("x", [{HOSTILE!r}])\ndef test_mine(x):\n    raise ValueError(x + "\\n::error::z")\n')
    said = report()
    told = said.summary.partition("**Failed: 1**")[2].partition("**Slowest**")[0]
    assert "someone" not in re.sub("<code>.*?</code>", "", told), "else GitHub makes a link to that account"
    told = told.replace("<code>", "").replace("</code>", "")
    assert "ValueError" in told and [sign for sign in "`[]<>@:*|" if sign in told.replace(": ", " ")] == []
    commands = [line for line in said.log.splitlines() if line.lstrip().startswith("::") or "##[" in line]
    assert len(commands) == 1 and commands[0].startswith("::warning ") and "##[" not in commands[0]


def test_the_copies_share_no_temp_folder(repo, report, tmp_path):
    places = tmp_path / "places"
    places.mkdir()
    repo.write("tests/test_mine.py", f'''
import os
import tempfile
import time


def test_mine(tmp_path):
    with open(os.path.join({str(places)!r}, str(time.time_ns()) + str(os.getpid())), "w", encoding="utf-8") as file:
        file.write(f"{{tmp_path.parents[1]}}|{{tempfile.gettempdir()}}")
''')
    assert "Failed" not in report().seen
    named = [path.read_text(encoding="utf-8").split("|") for path in places.iterdir()]
    assert len(named) == len({base for base, _ in named}) == len({temp for _, temp in named}) == 3
