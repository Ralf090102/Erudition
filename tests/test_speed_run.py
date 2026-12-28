"""`scripts/speed_run.py`: a time that missed its limit is measured twice more, and counts when all three miss (v23/05).
Run as CI runs it, on a folder of made-up tests whose times are written down beforehand: what a real one takes is for
`pytest -m speed` to say."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/speed_run.py"

ENDS_IT = 1_000
"""A time from here on isn't taken: the process ends at once with what is more than that as its code, as one that hangs does
on Windows, where pytest-timeout ends it (`os._exit(1)`)."""

CONFTEST = f"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, {str(Path(__file__).parent)!r})
from within import Within


@pytest.fixture
def within(record_property):
    return Within(record_property)


@pytest.fixture
def took(request):
    "The next of the times that stand in the test's own file, and one more line in the list of what ran."
    here = Path(__file__).parent
    with (here / "ran.txt").open("a", encoding="utf-8") as ran:
        ran.write(request.node.name + "\\n")
    times = here / (request.node.name + ".times")
    first, _, rest = times.read_text(encoding="utf-8").partition(" ")
    times.write_text(rest, encoding="utf-8")
    if float(first) < {ENDS_IT}:
        return float(first)
    os._exit(int(first) - {ENDS_IT})
"""


class Run(NamedTuple):
    code: int
    said: str
    summary: str
    ran: list[str]


@pytest.fixture
def speed_run(tmp_path):
    """Runs the script on tests that take these times one after the other, each with a limit of 1 s."""
    (tmp_path / "pytest.ini").write_text("[pytest]\nmarkers = speed\naddopts = -m 'not speed'\n", encoding="utf-8")
    (tmp_path / "conftest.py").write_text(CONFTEST, encoding="utf-8")

    def _run(more: str = "", **times: str) -> Run:
        tests = ["import pytest", *(f"@pytest.mark.speed\ndef test_{name}(within, took):\n    within(took, 1, 'a look')" for name in times), more]
        (tmp_path / "test_made_up.py").write_text("\n\n\n".join(tests), encoding="utf-8")
        for name, said in times.items():
            (tmp_path / f"test_{name}.times").write_text(said, encoding="utf-8")
        summary = tmp_path / "summary.md"
        done = subprocess.run([sys.executable, str(SCRIPT), "-p", "no:xdist"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}, stdin=subprocess.DEVNULL, timeout=120, check=False)
        ran = tmp_path / "ran.txt"
        return Run(done.returncode, done.stdout + done.stderr, summary.read_text(encoding="utf-8") if summary.exists() else "",
                   ran.read_text(encoding="utf-8").split() if ran.exists() else [])

    return _run


def told(seconds: str) -> str:
    return f"'a look' took {seconds} s, the limit on this machine is 1.000 s"


def test_times_within_their_limits_are_measured_once(speed_run):
    run = speed_run(home="0.2", look="0.3")
    assert (run.code, run.ran) == (0, ["test_home", "test_look"]), run.said
    assert "2 speed tests, each within its limit" in run.summary


@pytest.mark.parametrize("times", ["1.5 0.4", "1.5 1.25 0.4"])
def test_a_miss_that_does_not_come_again_is_told_and_stops_nothing(speed_run, times):
    """It alone is measured again, and all its times are in the summary."""
    run = speed_run(home=times, look="0.3")
    tries = times.split()
    assert (run.code, run.ran) == (0, ["test_home", "test_look", *["test_home"] * (len(tries) - 1)]), run.said
    assert [told(f"{float(seconds):.3f}") in run.summary for seconds in tries] == [True] * len(tries)
    assert "test_look" not in run.summary


def test_a_time_that_misses_three_times_is_red(speed_run):
    run = speed_run(home="1.5 1.25 1.75 0.1", look="2.5 0.1")
    assert (run.code, run.ran) == (1, ["test_home", "test_look", "test_home", "test_look", "test_home"]), run.said
    assert [told(seconds) in run.summary for seconds in ("1.500", "1.250", "1.750", "0.100")] == [True] * 4
    first, second = run.summary.index("test_made_up.py::test_home"), run.summary.index("test_made_up.py::test_look")
    assert first < second, "what is red comes first"
    assert told("1.750") in run.said, "the log tells it too"


@pytest.mark.parametrize("more", [
    "@pytest.mark.speed\ndef test_wrong():\n    assert 1 == 2",
    "@pytest.fixture\ndef broken():\n    raise OSError\n\n\n@pytest.mark.speed\ndef test_set_up(broken):\n    pass",
    "@pytest.fixture\ndef broken():\n    yield\n    raise OSError\n\n\n@pytest.mark.speed\ndef test_put_away(broken, within):\n    within(2, 1)",
], ids=["a wrong answer", "a fixture that fails", "a fixture that fails afterwards"])
def test_what_fails_for_another_reason_than_its_time_is_red_at_once(speed_run, more):
    """Nothing is run again to get a pass, and a miss beside it isn't either: the run is red as it is."""
    run = speed_run(more, home="1.5 0.1")
    assert (run.code, run.ran) == (1, ["test_home"]), run.said
    assert "for another reason than its time" in run.summary and told("1.500") in run.summary


@pytest.mark.parametrize("code", [1, 0, 137])
def test_a_run_that_died_is_red_and_says_how_far_it_came(speed_run, code):
    """In a fixture here. What ran before it was within its limit, which says nothing of the rest."""
    run = speed_run(home="0.2", look=str(ENDS_IT + code), note="0.3")
    assert (run.code, run.ran) == (code or 1, ["test_home", "test_look"]), run.said
    assert "each within its limit" not in run.summary
    assert "didn't finish" in run.summary and "after test_made_up.py::test_home" in run.summary


def test_a_run_that_died_in_a_test_names_it(speed_run):
    run = speed_run("import os\n\n\n@pytest.mark.speed\ndef test_hangs():\n    os._exit(1)", home="0.2")
    assert run.code == 1 and "didn't finish" in run.summary and "in test_made_up.py::test_hangs" in run.summary


def test_a_run_that_died_before_its_first_test_is_red(speed_run):
    run = speed_run("import os\n\nos._exit(0)")
    assert run.code == 1 and "before the first test" in run.summary


def test_a_try_that_died_is_no_miss_after_which_the_next_may_pass(speed_run):
    """Beside a time that missed again, the second try looked like any that only missed."""
    run = speed_run(home="1.5 1.25 0.1", look=f"1.5 {ENDS_IT + 1} 0.1")
    assert (run.code, run.ran) == (1, ["test_home", "test_look"] * 2), run.said
    assert "didn't finish" in run.summary and told("1.250") in run.summary


@pytest.mark.parametrize("more, code", [("import nothing_of_this_name", 2), ("", 5)], ids=["a file that can't be read", "no speed test"])
def test_a_run_that_measured_nothing_is_red(speed_run, more, code):
    run = speed_run(more)
    assert (run.code, run.ran) == (code, []), run.said
