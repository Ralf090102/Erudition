"""Ctrl-C stops `erudition ui` on Windows (v17/03 P7), as a person's key
press does: a console interrupt to the console the server runs in.

A test can't press Ctrl-C in a console other processes share, so the server
gets a console of its own (`CREATE_NEW_CONSOLE`, hidden), and a helper with
no console of its own attaches to it, ignores Ctrl-C itself and sends
`CTRL_C_EVENT` to every process on it. Elsewhere `test_ui_server`'s
`test_ctrl_c_stops_it` sends SIGINT. Runs on the Windows CI runner only;
when the runner can't deliver the interrupt, the helper's failure names the
call that refused, and the test fails rather than passing unseen."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time

import pytest

from test_ui_server import CHILD, OWN_PORTS, vault  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the console interrupt is Windows'")

SEND_CTRL_C = """\
import ctypes, sys
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
def check(ok, call):
    if not ok:
        sys.exit(f"{call} failed: error {ctypes.get_last_error()}")
kernel32.FreeConsole()
check(kernel32.AttachConsole(int(sys.argv[1])), "AttachConsole")
check(kernel32.SetConsoleCtrlHandler(None, True), "SetConsoleCtrlHandler")
check(kernel32.GenerateConsoleCtrlEvent(0, 0), "GenerateConsoleCtrlEvent")
"""
"""platform: the helper has a console after all in a virtual environment, where
the program that is started detached starts the real Python, which Windows gives
a new one; and who has a console can attach to no other."""


IN_A_PERSONS_CONSOLE = """\
import ctypes
ctypes.WinDLL("kernel32").SetConsoleCtrlHandler(None, False)
"""
"""platform: a program started in the background or in a process group of its own
has Ctrl-C switched off, and so has all that it starts, in a new console too."""


def test_ctrl_c_in_its_console_stops_it_and_leaves_no_state(vault, tmp_path):
    hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
    server = subprocess.Popen(
        [sys.executable, "-c", IN_A_PERSONS_CONSOLE + CHILD, json.dumps({"tick": 0.05}), json.dumps([sys.executable, "-c", "print('{}')"]),
         json.dumps(["--no-open"])],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", cwd=tmp_path,
        env={**os.environ, "UI_PORTS": json.dumps(OWN_PORTS), "PYTHONIOENCODING": "utf-8"}, creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden)
    try:
        assert server.stdout is not None
        said: list[str] = []
        reader = threading.Thread(target=lambda: said.extend(iter(server.stdout.readline, "")), daemon=True)
        reader.start()
        deadline = time.monotonic() + 60
        while not any(line.startswith("http://") for line in said) and time.monotonic() < deadline:
            assert server.poll() is None, said
            time.sleep(0.1)
        assert any(line.startswith("http://") for line in said), said
        assert (vault / ".erudition/ui.json").exists()

        sent = subprocess.run([sys.executable, "-c", SEND_CTRL_C, str(server.pid)], capture_output=True, text=True,
                              timeout=30, creationflags=subprocess.DETACHED_PROCESS)
        assert sent.returncode == 0, sent.stderr

        ended = server.wait(30)
        reader.join(10)
        assert (ended, "Stopped." in "".join(said)) == (0, True), "".join(said)
        assert not (vault / ".erudition/ui.json").exists()
    finally:
        # platform: kill() ends only the Python process; /T takes its children with it
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True, timeout=30)
        server.wait(10)
        if server.stdout:
            server.stdout.close()
