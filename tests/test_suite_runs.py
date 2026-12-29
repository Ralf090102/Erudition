"""What a run of this suite leaves behind, and what it takes over from the
shell it is started in (v22/08, fixes 18 and 19). Each test starts a small
run of its own with the suite's settings and its `conftest.py`."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

import own_temp

TESTS = Path(__file__).resolve().parent
PROBE = '''\
import os
import shutil
from pathlib import Path
import pytest

def fills(folder):
    """As git leaves a repo: Windows deletes no read-only file, and
    elsewhere it is a read-only folder whose files can't be deleted."""
    objects = folder / "repo" / "objects"
    objects.mkdir(parents=True)
    (objects / "ab12").write_text("kept by git")
    (objects / "ab12").chmod(0o444)
    objects.chmod(0o555)

@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    fills(tmp_path_factory.mktemp("shared"))

def test_passes(tmp_path, shared):
    fills(tmp_path), fills(Path.home())

def test_is_skipped(tmp_path):
    fills(tmp_path)
    pytest.skip("not here")

def test_changes_what_deletes_and_stands_in_its_folder(tmp_path, monkeypatch):
    fills(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(shutil, "rmtree", None)
    monkeypatch.setattr(os, "scandir", None)

def test_fails(tmp_path):
    fills(tmp_path), fills(Path.home())
    assert "RED" not in os.environ
'''


def runs(*args: str, **more) -> subprocess.CompletedProcess:
    """A suite of its own. It is no worker of the one that this test is in."""
    # platform: pytest looks at everything in each folder above a test file, up to `--confcutdir`, and on Windows again at each: a folder that another test deletes in between is an error there.
    above = Path(args[-1].partition("::")[0]).parent
    kept = {name: value for name, value in os.environ.items() if not name.startswith("PYTEST_") and name != own_temp.BASE}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-c", str(TESTS.parent / "pyproject.toml"), "--rootdir", str(TESTS.parent), "--confcutdir", str(above), "-p", "conftest", *args],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, cwd=TESTS.parent,
                          **{**more, "env": {**kept, "PYTHONPATH": str(TESTS), **more.get("env", {})}})


@pytest.mark.parametrize("workers", ["0", "2"])
@pytest.mark.parametrize("red", [False, True], ids=["all passed", "one failed"])
def test_a_run_keeps_only_the_folders_of_what_failed(tmp_path, red, workers):
    probe, temp = tmp_path / "probe" / "test_probe.py", tmp_path / "temp"
    probe.parent.mkdir(), temp.mkdir()
    probe.write_text(PROBE, encoding="utf-8")

    done = runs("-n", workers, str(probe), env={"PYTEST_DEBUG_TEMPROOT": str(temp), **({"RED": "1"} if red else {})})

    assert ("1 failed, 2 passed, 1 skipped" if red else "3 passed, 1 skipped") in done.stdout, done.stdout
    left = [file for file in temp.rglob("ab12") if not any(part.is_symlink() for part in file.parents)]
    assert sorted(file.parents[2].name.rstrip("0123456789") for file in left) == (["home", "shared", "test_fails"] if red else [])
    assert red or not list(temp.glob("*/pytest-[0-9]*")), "the run's own folder"
    assert not [folder for folder in temp.rglob("*/popen-*/*" if workers == "2" else "*/pytest-[0-9]*/*") if folder.is_dir() and not os.listdir(folder)]


EMPTIED_AT_ONCE = '''\
import conftest, pytest
from pathlib import Path

conftest.STILL_AT_WORK = 0
SEEN = []

@pytest.mark.parametrize("time", ["first", "second", "third"])
def test_gets_a_path_of_its_own(tmp_path, short_path, time):
    mine = [tmp_path, short_path, Path.home()]
    assert not set(mine) & set(SEEN)
    assert not [file for folder in SEEN for file in folder.iterdir()]
    for folder in mine:
        (folder / "note.md").write_text(time)
    SEEN.extend(mine)
'''


def test_no_test_gets_a_path_that_another_had(tmp_path):
    """Erudition knows what it has read by its path: at the same path a test
    was told what an earlier one had written."""
    probe = tmp_path / "test_probe.py"
    probe.write_text(EMPTIED_AT_ONCE, encoding="utf-8")
    done = runs("-n", "0", str(probe), env={"PYTEST_DEBUG_TEMPROOT": str(tmp_path)})
    assert "3 passed" in done.stdout, done.stdout


ASKS_FOR_THE_RUNS_OPTIONS = '''\
import os

def test_has_none(tmp_path):
    assert "PYTEST_ADDOPTS" not in os.environ and "the_runs" in str(tmp_path)
'''


def test_a_pytest_that_a_test_starts_gets_none_of_the_runs_options(tmp_path):
    """CI's Windows jobs name the run's temp folder so. A pytest that stands in
    it refuses that, and any other one would empty it."""
    probe = tmp_path / "test_probe.py"
    probe.write_text(ASKS_FOR_THE_RUNS_OPTIONS, encoding="utf-8")
    done = runs("-n", "0", str(probe), env={"PYTEST_ADDOPTS": f"--basetemp={(tmp_path / 'the_runs').as_posix()}"})
    assert "1 passed" in done.stdout, done.stdout


STILL_AT_WORK = '''\
import threading, time

SAID = []

def test_leaves_something_at_work(tmp_path):
    (tmp_path / "program").write_text("needed")
    threading.Timer(0.5, lambda: SAID.append((tmp_path / "program").exists())).start()

def test_comes_after_it():
    time.sleep(1)
    assert SAID == [True]
'''


def test_what_a_test_left_at_work_finds_its_files(tmp_path):
    """A server's threads ask a program of the test's own for a while after
    it. Without that program the question came to nothing, which Erudition
    remembers for a minute, and the next tests of the page failed."""
    probe = tmp_path / "test_probe.py"
    probe.write_text(STILL_AT_WORK, encoding="utf-8")
    done = runs("-n", "0", str(probe), env={"PYTEST_DEBUG_TEMPROOT": str(tmp_path)})
    assert "2 passed" in done.stdout, done.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="no shell there has a program ignore Ctrl-C")
def test_a_suite_that_a_shell_put_in_the_background_can_press_ctrl_c():
    """`&` starts it with Ctrl-C ignored, which every program that it starts
    takes over: the server under test never ended, and a press in the test's
    own process did nothing."""
    pressing = [f"{TESTS / 'test_ui_server.py'}::test_ctrl_c_stops_it",
                f"{TESTS / 'test_page_speed.py'}::test_no_later_signal_breaks_into_the_way_out"]
    done = runs(*pressing, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
    assert "3 passed" in done.stdout, done.stdout


STOPPED = '''\
import os
import signal
import time

def test_fails():
    assert "a cake" == "a loaf"

def test_is_stopped(tmp_path):
    os.kill(os.getpid(), signal.SIGINT)
    time.sleep(30)
'''


@pytest.mark.skipif(sys.platform == "win32", reason="no program there sends itself Ctrl-C alone")
def test_ctrl_c_still_tells_what_failed_before_it(tmp_path):
    probe = tmp_path / "test_probe.py"
    probe.write_text(STOPPED, encoding="utf-8")
    done = runs("-n", "0", str(probe))
    assert done.returncode == pytest.ExitCode.INTERRUPTED and "assert 'a cake' == 'a loaf'" in done.stdout, done.stdout + done.stderr


LINKS = '''\
import itertools, os, sys
from pathlib import Path
import conftest, ui_world
from erudition import lint

conftest.STILL_AT_WORK = 0
if sys.platform != "win32":
    walk, steps = os.walk, itertools.count()

    def goes_through_links(top, *_, **__):
        for step in walk(top, followlinks=True):
            assert next(steps) < 500, "the walk goes in circles"
            yield step

    os.walk, lint.is_junction, os.path.islink = goes_through_links, os.path.islink, lambda path: False

def test_leaves_links(tmp_path):
    outside = Path(os.environ["OUTSIDE"])
    (tmp_path / "notes").mkdir()
    for name, to in {"back": tmp_path, "again": tmp_path, "out": outside}.items():
        ui_world.link(tmp_path / "notes" / name, to)
'''


def test_what_a_test_left_is_deleted_through_no_link(tmp_path):
    """Two of Windows' links that lead back in took the clean-up round and
    round: nearly every worker stood still in some later test until its time
    was over (CI, 2026-12-27). As in `test_junctions`, a link stands in for a
    junction elsewhere, which a walk of Python's goes through."""
    probe, outside = tmp_path / "test_probe.py", tmp_path / "outside"
    probe.write_text(LINKS, encoding="utf-8")
    outside.mkdir()
    (outside / "kept.md").write_text("mine")
    (outside / "kept.md").chmod(0o444)
    done = runs("-n", "0", "--timeout", "60", str(probe), env={"PYTEST_DEBUG_TEMPROOT": str(tmp_path), "OUTSIDE": str(outside)})
    assert "1 passed" in done.stdout and "error" not in done.stdout, done.stdout
    assert (outside / "kept.md").read_text() == "mine" and not os.access(outside / "kept.md", os.W_OK)
    assert not list(tmp_path.glob("*/pytest-[0-9]*")), "the run's own folder"
