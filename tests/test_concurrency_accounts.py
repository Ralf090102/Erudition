"""Two accounts writing at once (v6 ticket 07): the user's claim that a
personal and a work session can share one vault, made into a test.

Two MCP server processes, `personal` and `tundra`, each append 50 lines to
the shared/kestrel note and 50 Log lines for Kestrel, interleaved, while a third
process runs the Stop hook (git commit and push) in a loop. Nothing may be
lost or torn, the shared note gets `touched_by: [tundra]`, and only the
tundra Log lines carry the account tag. The bite runs the tundra server
through a wrapper with the vault lock switched off and a pause between read
and write, so the race happens every run and the test must see a lost line.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import time

import pytest
from test_canary_v6 import World, make_world, snap

from erudition import access
from erudition.access import write_lock
from erudition.manifest import load_manifest

# Real processes, locks and timing: never two of this group at once under xdist (v12 D8).
pytestmark = pytest.mark.xdist_group("serial-accounts")

N = 50
NOTE = "01-Projects/Kestrel/Kestrel.md"
UNLOCKED = """\
import contextlib, sys, time
from erudition import dailynote, logline
logline.vault_lock = lambda vault: contextlib.nullcontext()
_read = dailynote.read
def slow_read(path):
    found = _read(path)
    time.sleep(0.05)
    return found
dailynote.read = slow_read
from erudition.cli import main
sys.argv = ["erudition"]
main()
"""

def _env(world: World, account: str | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
    env.update(PYTHONIOENCODING="utf-8", ERUDITION_VAULT_PATH=str(world.vault), ERUDITION_HOST="canary",
               HOME=str(world.home), USERPROFILE=str(world.home))
    env.pop("ERUDITION_LOCAL_MEMORY_DIR", None)
    if account:
        env["CLAUDE_CONFIG_DIR"] = str(world.config(account))
    return env


async def _client(world: World, account: str | None, steps, args: list[str] | None = None) -> list[str]:
    """Run `steps(session)` against an `erudition` MCP server process as
    `account` (None: personal); returns what the steps collected."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=args or ["-m", "erudition"],
                                   env=_env(world, account), cwd=str(world.tmp))
    async with stdio_client(params, errlog=sys.__stderr__) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        return await steps(session)


async def _call(session, tool: str, **arguments) -> str:
    result = await session.call_tool(tool, arguments)
    return "\n".join(p.text for p in result.content if hasattr(p, "text"))


def _writer(who: str):
    async def steps(session) -> list[str]:
        results = []
        for i in range(N):
            results.append(await _call(session, "append_to_note", path=NOTE, content=f"- {who} note {i}\n"))
            results.append(await _call(session, "append_log_line", project="Kestrel", what=f"{who} log {i}"))
        return results

    return steps


def _stop_loop(world: World, done: threading.Event, runs: list[int]) -> None:
    while not done.is_set():
        result = subprocess.run([sys.executable, "-m", "erudition", "hook", "stop"],
                                input=json.dumps({"cwd": str(world.vault)}), capture_output=True, text=True,
                                encoding="utf-8", env=_env(world, None), cwd=world.tmp, timeout=120)
        runs.append(result.returncode)


def _race(world: World, tundra_args: list[str] | None = None) -> tuple[list[str], list[str], list[int], float]:
    done, runs = threading.Event(), []
    stopper = threading.Thread(target=_stop_loop, args=(world, done, runs))
    started = time.monotonic()
    stopper.start()
    try:
        async def both():
            return await asyncio.wait_for(asyncio.gather(
                _client(world, None, _writer("personal")),
                _client(world, "tundra", _writer("tundra"), tundra_args)), timeout=600)

        personal, tundra = asyncio.run(both())
    finally:
        done.set()
        stopper.join(timeout=300)
    return personal, tundra, runs, time.monotonic() - started


@pytest.fixture
def world(tmp_path, monkeypatch):
    return make_world(tmp_path / "w", monkeypatch)


def _note_lines(world: World) -> list[str]:
    return (world.vault / NOTE).read_text(encoding="utf-8").splitlines()


def _log_lines(world: World) -> list[str]:
    return (world.vault / f"Daily/{snap.TODAY.isoformat()}.md").read_text(encoding="utf-8").splitlines()


def test_two_accounts_and_the_stop_loop_lose_nothing(world):
    personal, tundra, runs, took = _race(world)
    assert [r for r in personal + tundra if r.startswith(("Refused", "Error"))] == []
    note = _note_lines(world)
    for who in ("personal", "tundra"):
        assert [line for line in note if line.startswith(f"- {who} note")] == [f"- {who} note {i}" for i in range(N)]
    assert [line for line in note if " note " in line and not re.fullmatch(r"- (personal|tundra) note \d+", line)] == []
    assert "touched_by: [tundra]" in note
    log = _log_lines(world)
    assert [line for line in log if "personal log" in line] == [
        f"- [[Kestrel]] personal log {i} (manual)" for i in range(N)]
    assert [line for line in log if "tundra log" in line] == [
        f"- [[Kestrel]] tundra log {i} (manual, tundra)" for i in range(N)]
    assert runs and set(runs) == {0}
    owners = [line.split()[1] for line in note if re.fullmatch(r"- (personal|tundra) note \d+", line)]
    switches = sum(a != b for a, b in zip(owners, owners[1:], strict=False))
    assert switches > 2, "the two writers never interleaved"
    commits = int(subprocess.run(["git", "-C", str(world.vault), "rev-list", "--count", "HEAD"], capture_output=True,
                                 text=True, check=True, timeout=60).stdout)
    assert commits > 1, "the Stop loop never committed"
    print(f"race: {4 * N} writes, {len(runs)} Stop runs, {commits - 1} commits, {switches} switches, {took:.1f}s")


def test_without_the_vault_lock_a_line_is_lost(world):
    wrapper = world.tmp / "unlocked.py"
    wrapper.write_text(UNLOCKED, encoding="utf-8")
    _race(world, [str(wrapper)])
    note = _note_lines(world)
    found = [line for line in note if re.fullmatch(r"- (personal|tundra) note \d+", line)]
    assert len(found) < 2 * N, "two writers without the lock lost nothing: the race test can't see a lost line"


def test_a_stale_str_replace_finds_nothing_and_writes_nothing(world):
    async def run():
        async def tundra(session):
            return [await _call(session, "str_replace_in_note", path=NOTE, old_string="KESTREL-notes-7f3a",
                                new_string="KESTREL-notes-7f3a changed by tundra")]

        async def personal(session):
            before = await _call(session, "read_note", path=NOTE)
            await _client(world, "tundra", tundra)
            after_other = (world.vault / NOTE).read_bytes()
            stale = await _call(session, "str_replace_in_note", path=NOTE,
                                old_string="## Why\nKESTREL-notes-7f3a\n", new_string="## Why\npersonal edit\n")
            after = (world.vault / NOTE).read_text(encoding="utf-8")
            fresh = await _call(session, "str_replace_in_note", path=NOTE, old_string="## Why\n",
                                new_string="## Why (personal)\n")
            both = (world.vault / NOTE).read_text(encoding="utf-8")
            return [before, stale, after_other.decode("utf-8"), after, fresh, both]

        return await _client(world, None, personal)

    before, stale, after_other, after, fresh, both = asyncio.run(asyncio.wait_for(run(), timeout=300))
    assert "KESTREL-notes-7f3a\n" in before and "changed by tundra" in after_other
    assert stale.startswith("No match found"), stale
    assert after == after_other
    assert not fresh.startswith(("No match", "Refused", "Error")), fresh
    assert "## Why (personal)\n" in both and "changed by tundra" in both


def test_a_lock_revoking_write_mid_run_refuses_later_writes_whole(world):
    swapped = threading.Event()

    async def steps(session) -> list[tuple[bool, str]]:
        results = []
        for i in range(N):
            if i == N // 2:
                manifest = world.vault / "System/machines.toml"
                manifest.write_text(manifest.read_text(encoding="utf-8").replace(
                    '{ zone = "shared/kestrel", allow = ["read", "write", "log"] }',
                    '{ zone = "shared/kestrel", allow = ["read"] }'), encoding="utf-8")
                write_lock(world.vault, load_manifest(world.vault).access)
                swapped.set()
            text = await _call(session, "append_to_note", path=NOTE, content=f"- tundra note {i}\n")
            results.append((swapped.is_set(), text))
        return results

    results = asyncio.run(asyncio.wait_for(_client(world, "tundra", steps), timeout=300))
    after = [text for was_swapped, text in results if was_swapped]
    assert after and all(text.startswith("Refused") for text in after), after
    assert [text for was_swapped, text in results if not was_swapped and text.startswith("Refused")] == []
    note = _note_lines(world)
    assert [line for line in note if line.startswith("- tundra note")] == [
        f"- tundra note {i}" for i in range(N // 2)]
    assert note[0] == "---" and access.NOT_APPROVED not in "\n".join(note)
