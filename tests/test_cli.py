"""`erudition` with an argument it doesn't know, or `--help`.

MCP clients start the server as `erudition` with no arguments (bootstrap
registers `MCP_COMMAND = ["erudition"]`), so only the bare command may start
it; the stdio clients in test_concurrency_accounts and test_server_scope cover
that path. An unknown first argument, such as `erudition upgrade` on a version
that has no `upgrade`, used to fall through to the server, which then waited
on the terminal and choked on a newline. `python -m erudition.server` resolves
its config at import, so each run gets an empty temp vault.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

KNOWN = ("hook", "bootstrap", "doctor", "upgrade", "--version")


def _erudition(module: str, *args: str, vault: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "ERUDITION_VAULT_PATH": str(vault)}
    return subprocess.run([sys.executable, "-m", module, *args], stdin=subprocess.DEVNULL, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=30)


@pytest.mark.parametrize("module", ["erudition", "erudition.server"])
@pytest.mark.parametrize("args", [["upgradee"], ["frobnicate", "--vault", "x"]])
def test_an_unknown_first_argument_exits_2_naming_the_commands_without_starting_the_server(module, args, tmp_path):
    proc = _erudition(module, *args, vault=tmp_path)

    message = proc.stderr.strip()
    assert proc.returncode == 2
    assert len(message.splitlines()) == 1
    assert f"unknown command {args[0]}" in message
    assert all(known in message for known in KNOWN)


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_lists_the_commands_and_exits_0(flag, tmp_path):
    proc = _erudition("erudition", flag, vault=tmp_path)

    assert proc.returncode == 0
    assert all(known in proc.stdout for known in KNOWN)
