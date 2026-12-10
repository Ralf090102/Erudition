"""`erudition` with an argument it doesn't know.

MCP clients start the server as `erudition` with no arguments (bootstrap
registers `MCP_COMMAND = ["erudition"]`), so only the bare command may start
it. An unknown first argument, such as `erudition upgrade` on a version that
has no `upgrade`, used to fall through to the server, which then waited on the
terminal and choked on a newline.
"""

from __future__ import annotations

import subprocess
import sys

import pytest


@pytest.mark.parametrize("args", [["upgradee"], ["--help"], ["frobnicate", "--vault", "x"]])
def test_an_unknown_first_argument_exits_2_naming_the_commands_without_starting_the_server(args):
    proc = subprocess.Popen([sys.executable, "-m", "erudition", *args], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        code = proc.wait(timeout=30)
    finally:
        proc.kill()
        _, err = proc.communicate(timeout=30)

    message = err.decode("utf-8").strip()
    assert code == 2
    assert len(message.splitlines()) == 1
    assert f"unknown command {args[0]}" in message
    for known in ("hook", "bootstrap", "doctor", "upgrade", "--version"):
        assert known in message
