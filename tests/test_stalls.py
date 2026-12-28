"""`tests/stalls.py`, the plugin that holds a test up here and there. Each test here gives it a project of its own with
small tests in it, whose `conftest.py` says how often and for how long, and reads what a red one tells of its pauses."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import NamedTuple

import pytest

from test_ui_server import OWN_PORTS, _own_doors

TESTS = Path(__file__).resolve().parent
pytestmark = [
    pytest.mark.skipif(os.name == "nt", reason="the plugin plays on Linux and macOS alone"),
    pytest.mark.own_clock("it holds up the runs that these tests start, and not the tests themselves"),
]


class Said(NamedTuple):
    code: int
    text: str

    def pauses(self, test: str) -> list[str]:
        """What the red test `test` had, line by line."""
        told = self.text.partition(f"_ {test} _")[2].partition("- Stalls -")[2].partition("again: ")[0]
        return re.findall(r"^  (\S.*)$", told, re.MULTILINE)


@pytest.fixture
def run(tmp_path):
    """Runs a project with one file of tests. `often` and `long` replace the plugin's one in ten and 0.05 to 1.5 s. Where
    each place is held up (`often=1`), it is at its first pass."""
    def _run(tests: str, *options: str, seed: str = "7", often: int = 10, long: float = 0.01, most: float = 5.0, slow: float = 60.0) -> Said:
        (tmp_path / "pyproject.toml").write_text(f'[tool.pytest.ini_options]\npythonpath = ["{TESTS}"]\nmarkers = ["own_clock", "falls_when_stalled", "speed"]\n', encoding="utf-8")
        (tmp_path / "conftest.py").write_text(f"import stalls\nstalls.ONE_IN, stalls.LAST_PASS, stalls.SHORTEST, stalls.LONGEST, stalls.MOST, stalls.MOST_SLOW = {often}, {1 if often == 1 else 20}, {long}, {long}, {most}, {slow}\n", encoding="utf-8")
        (tmp_path / "test_it.py").write_text(f"import subprocess, sys, threading, time\nimport pytest\n\n\n{tests}", encoding="utf-8")
        done = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "stalls", *([f"--stalls={seed}"] if seed else []), "-p", "no:cacheprovider", *options],
                              cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60, check=False)
        return Said(done.returncode, done.stdout + done.stderr)
    return _run


MANY = "def test_many():\n    event = threading.Event()\n" + "    event.wait(0)\n" * 200 + "    raise AssertionError\n"


def test_an_ordinary_run_has_nothing_of_it(request):
    if request.config.pluginmanager.has_plugin("stalls"):
        pytest.skip("this run is one with stalls")
    assert "stalls" not in sys.modules
    assert (threading.Event.wait.__module__, subprocess.Popen.__init__.__module__) == ("threading", "subprocess")
    assert not hasattr(threading.Event.wait, "__wrapped__") and "stalls" not in repr(threading.Lock)


def test_a_seed_plays_the_same_pauses_again_and_another_one_others(run):
    first, again, other = run(MANY), run(MANY), run(MANY, seed="8")
    assert first.pauses("test_many") == again.pauses("test_many") != other.pauses("test_many")
    assert all(re.fullmatch(r"wait at test_it\.py:\d+, pass 1: 0\.01 s", one) for one in first.pauses("test_many"))
    assert "again: uv run pytest -p stalls --stalls=7 test_it.py::test_many\n" in first.text and "seed 7, " in first.text


def test_a_test_has_the_same_pauses_among_workers(run):
    grouped = "@pytest.mark.xdist_group('some')\n" + MANY
    alone, beside = run(grouped), run(grouped, "--numprocesses=2", "--dist=loadgroup")
    assert alone.pauses("test_many") == beside.pauses("test_many") != []


def test_about_one_place_in_ten_is_held_up_and_not_only_at_its_first_pass(run):
    """Of 200 lines passed 20 times each: outside of 8 to 36 falls one seed in ten thousand."""
    each_twenty_times = MANY.replace("    event = threading.Event()\n", "    event = threading.Event()\n    for _ in range(20):\n").replace("    event.wait(0)\n", "        event.wait(0)\n")
    had = run(each_twenty_times, long=0.001).pauses("test_many")
    passes = [int(re.search(r"pass (\d+)", one)[1]) for one in had]
    assert 8 <= len(had) <= 36 and min(passes) == 1 < max(passes) <= 20


def test_no_process_is_held_up_for_longer_than_it_may_in_one_test(run):
    said = run(MANY + "\n\n" + MANY.replace("test_many", "test_more"), often=1, long=0.3, most=0.7)
    for test in ("test_many", "test_more"):
        assert [one.rpartition(": ")[2] for one in said.pauses(test)] == ["0.30 s", "0.30 s", "0.10 s"]


WHERE = {
    "a thread begins late": ("    began = time.monotonic()\n    at = []\n    one = threading.Thread(target=lambda: at.append(time.monotonic() - began))\n    one.start()\n"
                             "    assert time.monotonic() - began < 0.2\n    one.join()\n    assert at[0] >= 0.3\n", ["start", "wait"]),
    "of waits in one another the outermost counts": ("    done = threading.Event()\n    done.set()\n    done.wait()\n", ["wait"]),
    "a queue": ("    import queue\n    one, other = queue.Queue(), queue.SimpleQueue()\n    one.put(5)\n    other.put(5)\n    assert one.get() == 5\n    assert other.get() == 5\n", ["wait", "wait"]),
    "a wait that gives up": ("    import queue\n    with pytest.raises(queue.Empty):\n        queue.Queue().get(timeout=0.01)\n", ["wait"]),
    "a lock of Erudition's": ("    made = {'__name__': 'erudition.made_up', 'threading': threading}\n    exec('one, again = threading.Lock(), threading.RLock()', made)\n"
                              "    with made['one']:\n        pass\n    with made['again'], made['again']:\n        pass\n", ["lock", "lock"]),
    "no lock of others": ("    with threading.Lock(), threading.RLock():\n        pass\n", []),
}


@pytest.mark.parametrize("where", WHERE)
def test_a_pause_comes_where_one_waits_for_another(run, where):
    lines, kinds = WHERE[where]
    said = run(f"def test_it():\n{lines}    raise ZeroDivisionError\n", often=1, long=0.3)
    assert "ZeroDivisionError" in said.text, said.text
    assert [one.partition(" ")[0] for one in said.pauses("test_it")] == kinds


def test_a_program_begins_late_inside_its_callers_time_as_the_same_process(run):
    said = run('''
def test_a_limit():
    argv = ["/bin/sh", "-c", "echo x"]
    with pytest.raises(subprocess.TimeoutExpired) as raised:
        subprocess.run(argv, capture_output=True, timeout=0.2)
    assert raised.value.cmd is argv


def test_a_process():
    one = subprocess.Popen(("/bin/sh", "-c", 'echo $$; cat; echo "$0" "$1"', "a b", "it's"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={"PATH": "/bin:/usr/bin"})
    assert one.communicate("fed")[0] == f"{one.pid}\\nfeda b it's\\n" and one.args[0] == "/bin/sh"


def test_one_that_is_ended_leaves_no_pipe_open():
    one = subprocess.Popen(["/bin/sh", "-c", "echo x"], stdout=subprocess.PIPE)
    began = time.monotonic()
    one.kill()
    assert one.communicate()[0] == b"" and time.monotonic() - began < 0.9


def test_one_that_isnt_there():
    with pytest.raises(FileNotFoundError):
        subprocess.run(["no-such-program-anywhere"])


def test_one_that_the_system_doesnt_start(tmp_path):
    for name, begins in (("no-program", b"not a program\\n"), ("empty", b"")):
        (tmp_path / name).write_bytes(begins)
        (tmp_path / name).chmod(0o755)
        with pytest.raises(OSError, match="Exec format error"):
            subprocess.run([tmp_path / name])
''', often=1, long=1.0)
    assert (said.code, "5 passed" in said.text) == (0, True), said.text


def test_a_program_that_is_slow_is_so_at_each_start_from_one_line_and_costs_none_of_the_tests_seconds(run):
    said = run('''
def test_it():
    for _ in range(3):
        began = time.monotonic()
        subprocess.run(["/bin/sh", "-c", ":"])
        assert time.monotonic() - began >= 0.3
    threading.Event().wait(0)
    raise ZeroDivisionError
''', often=1, long=0.3, most=0.2)
    assert "\nE   " in said.text and "ZeroDivisionError" in said.text, said.text
    assert [re.sub(r" at [^,]+", "", one) for one in said.pauses("test_it")] == ["slow program, each time: 0.30 s", "wait, pass 1: 0.20 s"]


def test_slow_programs_cost_a_test_a_minute_at_most(run):
    """One that starts hundreds of them would run into its own time limit."""
    said = run('''
def test_it():
    took = []
    for _ in range(4):
        began = time.monotonic()
        subprocess.run(["/bin/sh", "-c", ":"])
        took.append(time.monotonic() - began)
    assert [one >= 0.3 for one in took] == [True, True, False, False], took
''', often=1, long=0.3, most=0, slow=0.5)
    assert (said.code, "1 passed" in said.text) == (0, True), said.text


def test_a_program_begins_late_once_or_each_time(run):
    """Two kinds of place at one line: the second for a program that is late at one start alone."""
    lines = "".join('    subprocess.run(["/bin/sh", "-c", ":"])\n' for _ in range(100))
    had = run(f"def test_it():\n    for _ in range(2):\n{lines.replace('    sub', '        sub')}    raise AssertionError\n", often=6, long=0.005).pauses("test_it")
    assert {re.sub(r" at .*", "", one) for one in had} == {"program", "slow program"}


def test_one_that_moves_the_clock_or_has_a_limit_or_ends_its_threads_has_its_pauses_and_ends(run):
    said = run('''
def test_moves_the_clock(monkeypatch):
    real = time.perf_counter
    monkeypatch.setattr(time, "monotonic", lambda: 0.0)
    monkeypatch.setattr(time, "sleep", lambda seconds: pytest.fail("the test's own sleep"))
    began = real()
    threading.Event().wait(0)
    assert real() - began >= 0.3
    raise ZeroDivisionError


@pytest.mark.timeout(1)
def test_has_a_limit():
    for _ in range(100):
        threading.Event().wait(1)


def test_ends_its_threads():
    is_over = threading.Event()
    them = [threading.Thread(target=is_over.wait) for _ in range(5)]
    for one in them:
        one.start()
    is_over.set()
    for one in them:
        one.join(5)
    assert not any(one.is_alive() for one in them)
    raise ZeroDivisionError
''', often=1, long=0.3)
    assert "3 failed" in said.text and said.text.count("ZeroDivisionError\n----") == 2 and "Timeout" in said.text, said.text
    assert all(said.pauses(test) for test in ("test_moves_the_clock", "test_has_a_limit", "test_ends_its_threads"))


def test_a_test_with_a_clock_of_its_own_is_left_alone_and_one_that_is_known_to_fall_is_counted(run):
    said = run('''
from erudition import vaultscan

TICKS = vaultscan._FINE_TICK, vaultscan._COARSE_TICK


def waits():
    began = time.perf_counter()
    threading.Event().wait(0)
    return time.perf_counter() - began, (vaultscan._FINE_TICK, vaultscan._COARSE_TICK)


@pytest.mark.own_clock("why")
def test_its_own():
    took, ticks = waits()
    assert took < 0.3 and ticks == TICKS != (0, 0)


def test_an_ordinary_one():
    took, ticks = waits()
    assert took >= 0.3 and ticks == (0, 0)


@pytest.mark.falls_when_stalled("specs/backlog.md")
def test_known():
    raise AssertionError
''', often=1, long=0.3)
    assert said.code == 0 and "1 tests are known to fall when stalled, and weren't run" in said.text and "2 passed, 1 skipped" in said.text, said.text


@pytest.mark.skipif(not hasattr(os, "fork"), reason="the walks' server is a fork")
def test_the_walks_own_server_has_pauses_for_the_test_at_work_and_the_message_names_them(run):
    """Two tests at one server process, as in tests/test_walks.py: each is told of its own."""
    said = run(f'''
sys.path[:0] = ["{TESTS.parent / 'scripts'}"]


@pytest.fixture(scope="module")
def asks(tmp_path_factory):
    from walks import server, world
    root = tmp_path_factory.mktemp("walk").resolve()
    world.build(root, {_own_doors()[1]})
    one = server.Asks(root, {OWN_PORTS[0]})
    yield one
    one.close()


@pytest.mark.parametrize("number", [1, 2])
def test_a_walk(asks, number):
    from walks import server
    server.play(asks, [{{"do": "open", "account": ""}}])
    raise ZeroDivisionError
''', often=2)
    for number in (1, 2):
        inside = [one for one in said.pauses(f"test_a_walk[{number}]") if one.startswith("in the walk's server: ")]
        assert inside and all(re.fullmatch(r"in the walk's server: \w+( program)? at \S+:\d+, .*: \d\.\d\d s", one) for one in inside), said.text[-4000:]


def test_it_wants_a_seed(run):
    said = run("def test_it():\n    pass\n", seed="")
    assert said.code == 4 and "-p stalls wants a seed: --stalls=<any word>" in said.text
