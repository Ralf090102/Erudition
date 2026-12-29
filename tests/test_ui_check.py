"""What `scripts/ui_check.py` leaves behind (v22/08, fix 18): nothing, however
it ends. The checks need a browser, which no test here has: a stand-in takes
its place, and the servers, their vaults and the folder are the real ones."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import own_temp

REPO = Path(__file__).resolve().parent.parent
RUN = """\
import subprocess, sys, time, types
from pathlib import Path
from unittest.mock import MagicMock
for name in ("playwright", "playwright.sync_api", "axe_playwright_python", "axe_playwright_python.sync_playwright"):
    sys.modules[name] = types.ModuleType(name)
for name in ("Browser", "Locator", "Page", "Request", "Route", "sync_playwright"):
    setattr(sys.modules["playwright.sync_api"], name, MagicMock())
sys.modules["playwright.sync_api"].Error = type("Error", (Exception,), {})
sys.modules["axe_playwright_python.sync_playwright"].Axe = MagicMock()
sys.path.insert(0, sys.argv[1])
import ui_check

LATE = '''
import os, sys, time
until = time.monotonic() + 1.5
while time.monotonic() < until:
    os.makedirs(sys.argv[1] + "/.git/refs", exist_ok=True)
    open(sys.argv[1] + "/.git/refs/main", "w").close()
    time.sleep(0.01)
'''

def like_a_repo(vault):
    \"\"\"Windows deletes no read-only file, as git's objects are; elsewhere it
    is what lies in a read-only folder that can't be deleted.\"\"\"
    objects = vault / ".git" / "objects"
    objects.mkdir(parents=True)
    (objects / "ab12").write_text("kept by git")
    (objects / "ab12").chmod(0o444)
    objects.chmod(0o555)

with ui_check.world(MagicMock()) as site:
    s = site(like_a_repo)
    print(s.link.split(":")[2].split("/")[0], flush=True)
    # platform: a Ctrl-C that comes in the instant before a read begins is noticed only when the read is over, which it never is.
    while sys.argv[2] == "it is ended":
        time.sleep(0.05)
    if sys.argv[2] == "a git still writes":
        subprocess.Popen([sys.executable, "-c", LATE, str(s.vault)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    if sys.argv[2] == "a check fails":
        raise AssertionError("red")
"""


def answers(port: int) -> bool:
    with socket.socket() as asked:
        asked.settimeout(1)
        return asked.connect_ex(("127.0.0.1", port)) == 0


def begun(temp: Path, ends: str) -> subprocess.Popen:
    env = {**os.environ, "TMPDIR": str(temp), "TEMP": str(temp), "TMP": str(temp), "PYTHONIOENCODING": "utf-8"}
    return subprocess.Popen([sys.executable, "-c", RUN, str(REPO / "scripts"), ends], env=env, text=True, encoding="utf-8",
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)


@pytest.fixture
def temp(short_path):
    """The system's folder for such files, which another run uses too."""
    temp = short_path / "temp"
    assert own_temp.holds(temp)
    (temp / "ui-check-another/my-vault").mkdir(parents=True)
    return temp


@pytest.mark.parametrize("ends", ["all passed", "a check fails", "a git still writes"])
def test_a_run_of_the_page_checks_leaves_no_folder(temp, ends):
    run = begun(temp, ends)
    said, trouble = run.communicate(timeout=90)
    assert (run.returncode, "red" in trouble) == ((1, True) if ends == "a check fails" else (0, False)), trouble
    time.sleep(1.6 if ends == "a git still writes" else 0)
    assert [path.name for path in temp.glob("ui-check-*")] == ["ui-check-another"]
    assert not answers(int(said))


@pytest.mark.parametrize("how", ["SIGKILL", "SIGTERM", "SIGINT"] if sys.platform != "win32" else ["SIGTERM", "with all it started"])
def test_a_run_that_is_ended_in_the_middle_leaves_no_folder_and_no_server(temp, how):
    """On Windows `SIGTERM` is how a program is ended without being told, and
    what runs a command there often ends it with all that it started."""
    run = begun(temp, "it is ended")
    port = int(run.stdout.readline())
    assert answers(port) and len(list(temp.glob("ui-check-*"))) == 2
    # platform: a terminal sends Ctrl-C to every process of the group that is in front.
    if how == "SIGINT":
        os.killpg(run.pid, signal.SIGINT)
    elif how == "with all it started":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(run.pid)], capture_output=True, timeout=30)
    else:
        run.send_signal(getattr(signal, how))
    run.wait(60)
    until = time.monotonic() + 40
    while len(list(temp.glob("ui-check-*"))) > 1 or answers(port):
        assert time.monotonic() < until, (list(temp.glob("ui-check-*")), answers(port))
        time.sleep(0.1)
    assert (temp / "ui-check-another/my-vault").exists()
    run.communicate(timeout=10)
