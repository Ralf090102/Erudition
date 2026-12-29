"""A session starts with the notes that are here, and the other machines' come
in behind it (ticket v23/12).

Real git on a bare remote with two clones: the vault of this machine, in the
world of `test_hook_inputs`, and the other machine's. A script stands before
the remote, as the network does: it counts who asks, and answers when the test
lets it, or never, or with an error. Where a test speaks of the program, it is
a process of its own; elsewhere `behind_the_start` plays it."""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import test_hook_inputs
from conftest import Behind, approve
from lifelines import Lifelines
from repo_world import guard, without_the_guards_clock
from test_hook_inputs import MANIFEST, PLANNING, git, write

from erudition import arrivals, catchup, dailynote, git_utils, hook_account, hook_start, launch, logline, syncing
from erudition.config import load_config

NOTE = "01-Projects/my-app/Plans.md"
DIARY = "02-Areas/Diary.md"
TODAY = f"Daily/{dt.date.today()}.md"
ONE, TWO, THREE = "session-one", "session-two", "session-three"
REST = '\n[zones."professional/rest"]\nnotes = ["01-Projects/Rest"]\n'
SHARED = "[git_sync]\nenabled = true\n\n" + MANIFEST + REST
TAKEN = SHARED.replace('grants = [{{ zone = "professional/acme"', 'grants = [{{ zone = "professional/rest"')
"""The same with everything taken from the account but a zone of nothing."""
OURS, THEIRS, A_THIRDS = (f"- [[my-app]] Said {who} (manual)" for who in ("ours", "theirs", "a third session's"))
NEWER = "Newer notes arrived: read again what you rely on."
SYNC_FAILED = hook_account.SCOPE_STATUS["sync"]
IN_ITS_WAY = """\
import os, pathlib, secrets, subprocess, sys, time

here = pathlib.Path(__file__).parent
asked = here / "asked" / f"{time.time_ns()}-{secrets.token_hex(4)}"
asked.touch()
if os.name == "nt":
    import ctypes
    console = ctypes.windll.kernel32.GetConsoleWindow()
    asked.write_text("a window" if console and ctypes.windll.user32.IsWindowVisible(console) else "")
while (here / "silent").exists():
    time.sleep(0.02)
if (here / "broken").exists():
    sys.exit("the remote is out of order")
first = ["-c", f"uploadpack.packObjectsHook={(here / 'meanwhile').read_text()}"] if (here / "meanwhile").exists() else []
sys.exit(subprocess.run(["git", *first, "upload-pack", *sys.argv[1:]]).returncode)
"""


class Network:
    """What stands between this machine and the remote."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        (folder / "asked").mkdir(parents=True)
        script = write(folder / "in_its_way.py", IN_ITS_WAY)
        self.command = f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}"'

    def __setattr__(self, name: str, value: object) -> None:
        """`silent` and `broken`: from now on, for those that wait too."""
        if name in ("silent", "broken"):
            sign = self._folder / name
            sign.touch() if value else sign.unlink(missing_ok=True)
        else:
            super().__setattr__(name, value)

    def runs_during_a_fetch(self, code: str) -> None:
        """git runs it between a fetch's look at the references and its change of them, each time it has to send notes."""
        script = write(self._folder / "meanwhile.py", f"import subprocess, sys\n{code}\nsys.exit(subprocess.run(sys.argv[1:]).returncode)\n")
        write(self._folder / "meanwhile", f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}"')

    @property
    def asked(self) -> list[int]:
        """When each fetch reached the remote."""
        return sorted(int(one.name.partition("-")[0]) for one in (self._folder / "asked").iterdir())

    @property
    def windows(self) -> list[str]:
        return [said for one in (self._folder / "asked").iterdir() if (said := one.read_text())]


@dataclass
class Two(test_hook_inputs.World):
    """The world of this machine, and another one's clone of the same vault."""

    behind: Behind = field(default_factory=Behind)

    @property
    def other(self) -> Path:
        return self.tmp / "elsewhere/my-vault"

    @property
    def remote(self) -> Path:
        return self.tmp / "remote.git"

    @property
    def acmes_settings(self) -> Path:
        return self.tmp / "home/.claude-acme/settings.json"

    def pushed(self, rel: str, text: str = "x\n", *, is_access: bool = False) -> None:
        """One commit of the other machine."""
        git(self.other, "pull", "-q", "--no-rebase", "--no-edit")
        write(self.other / rel, text)
        if is_access:
            with self.monkeypatch.context() as personal:
                personal.delenv("CLAUDE_CONFIG_DIR", raising=False)
                approve(self.other)
        git(self.other, "add", "-A")
        git(self.other, "commit", "-q", "-m", "from the other machine")
        git(self.other, "push", "-q")

    def took_the_zone(self) -> None:
        self.pushed("System/machines.toml", TAKEN.format(code=(self.tmp / "code").as_posix()), is_access=True)

    def stop(self, **given: object) -> str:
        """What the vault's own Stop warns of, run as the viewer."""
        return self.run("stop", cwd=str(self.vault), **given).get("systemMessage", "")

    def tells(self, session: str, text: str = "go on", **given: object) -> str:
        return self.prompt(text, session_id=session, **given)

    def head(self, where: Path | None = None, ref: str = "HEAD") -> str:
        return said_by_git(where or self.vault, "rev-parse", ref).strip()

    def is_level(self) -> bool:
        return self.head() == self.head(self.remote, "main") and said_by_git(self.vault, "status", "--porcelain") == ""

    def is_quiet(self) -> bool:
        """No program runs behind a start, and none is wished for."""
        return not syncing.is_held(self.vault, catchup.LOCK) and not arrivals.wishes(self.vault)


def said_by_git(where: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=where, check=True, capture_output=True, text=True, encoding="utf-8", timeout=60).stdout


def until(happens: Callable[[], object], seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while not happens():
        assert time.monotonic() < deadline, "it didn't happen"
        time.sleep(0.02)


@pytest.fixture
def two(tmp_path, monkeypatch, capsys, behind_the_start) -> Two:
    world = Two(tmp_path, monkeypatch, capsys, behind=behind_the_start)
    test_hook_inputs.build(tmp_path, monkeypatch, capsys)
    write(world.vault / "System/machines.toml", SHARED.format(code=(tmp_path / "code").as_posix()))
    write(world.vault / ".gitattributes", "Daily/** merge=union\n")
    write(world.vault / ".gitignore", "CURRENT.md\nDashboard.md\nSystem/Installed.md\n.erudition/\n")
    write(world.vault / TODAY, "## Log\n")
    write(world.vault / "Memory/MEMORY.md", "")
    write(world.acmes_settings, "{}\n")
    approve(world.vault)
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(world.remote))
    git(world.vault, "init", "-q", "-b", "main")
    git(world.vault, "remote", "add", "origin", str(world.remote))
    for name, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        git(world.vault, "config", name, value)
    git(world.vault, "add", "-A")
    git(world.vault, "commit", "-q", "-m", "seed")
    git(world.vault, "push", "-q", "-u", "origin", "main")
    world.other.parent.mkdir()
    git(tmp_path, "clone", "-q", "-c", "core.autocrlf=false", "-c", "user.name=T", "-c", "user.email=t@example.com", str(world.remote), str(world.other))
    hook_account.refresh_deny_rules(world.vault)
    capsys.readouterr()
    return world


@pytest.fixture
def network(two) -> Iterator[Network]:
    between = Network(two.tmp / "network")
    git(two.vault, "config", "remote.origin.uploadpack", between.command)
    yield between
    between.silent = False


# --- the start doesn't wait --------------------------------------------------------------------------------------


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_a_start_ends_while_the_remote_is_silent_and_says_what_the_disk_gives(two, network, viewer):
    """Its program is asking the remote by then. Without a sync the same start says the same."""
    two.viewer = viewer
    two.pushed(NOTE)
    network.silent = True
    said = two.process("session-start", cwd=str(two.vault), source="startup")
    until(lambda: network.asked)
    assert not two.is_quiet() and not (two.vault / NOTE).exists()

    write(two.vault / "System/machines.toml", (two.vault / "System/machines.toml").read_text(encoding="utf-8").replace("enabled = true", "enabled = false"))
    without = two.process("session-start", cwd=str(two.vault), source="startup", session_id=TWO)
    assert re.sub(r"\d\d:\d\d", "", said) == re.sub(r"\d\d:\d\d", "", without)


def test_a_start_waits_for_a_running_sync_a_second_at_most(two, monkeypatch):
    """That sync may wait for the network itself (`test_the_vaults_own_hooks_wait_for_a_running_sync` plays one)."""
    lock, waits = syncing.lock, []
    monkeypatch.setattr(syncing, "lock", lambda vault, wait, *name: waits.append(wait) or lock(vault, wait, *name))
    two.start(session_id=ONE)
    assert waits and max(waits) <= 1


# --- told once ---------------------------------------------------------------------------------------------------


def _behind_a_start(two: Two) -> None:
    two.start(session_id="another")
    assert two.behind.play()


def _by_a_stop(two: Two) -> None:
    write(two.vault / DIARY, "# Diary\n\nA line of the other session.\n")
    assert two.stop(session_id="another") == ""


def _by_a_repo_stop(two: Two) -> None:
    write(two.vault / DIARY, "# Diary\n\nA line of the other session.\n")
    assert two.run("repo-stop", session_id="another") == {}


def _by_the_pages_sync(two: Two) -> None:
    assert syncing.sync(load_config(in_cwd=False)).state == "synced"


def _by_a_start_itself(two: Two) -> None:
    git(two.vault, "fetch", "-q")
    two.start(session_id="another")
    two.behind.clear()


MERGERS = {"behind a start": _behind_a_start, "a Stop": _by_a_stop, "a repo-stop": _by_a_repo_stop, "the page's Sync": _by_the_pages_sync,
           "a start itself": _by_a_start_itself}


@pytest.mark.parametrize("merger", MERGERS)
def test_every_session_that_began_before_a_merge_is_told_of_it_once(two, merger):
    two.start(session_id=ONE)
    two.start(session_id=TWO)
    two.behind.play()
    for n in range(3):
        two.pushed(f"02-Areas/{n}.md")
    MERGERS[merger](two)

    assert two.is_level()
    assert (two.tells(ONE), two.tells(ONE)) == ("Pulled 3 commits into the vault since this session began.", "")
    assert two.tells(THREE) == "", "it began with these notes"
    assert (two.tells(TWO), two.tells(TWO)) == ("Pulled 3 commits into the vault since this session began.", "")


def test_what_is_counted_is_what_was_merged_also_while_another_program_fetches(two, monkeypatch):
    """obsidian-git fetches between the look at what came and the merge of it: the rest comes in with the next merge."""
    two.start(session_id=ONE)
    two.pushed("02-Areas/1.md")
    writes_down = git_utils._write_down_merge

    def meanwhile(*ends: object) -> None:
        writes_down(*ends)
        if not (two.other / "02-Areas/2.md").exists():
            two.pushed("02-Areas/2.md")
            git(two.vault, "fetch", "-q")

    monkeypatch.setattr(git_utils, "_write_down_merge", meanwhile)
    two.behind.play()
    assert (two.vault / "02-Areas/1.md").exists() and not (two.vault / "02-Areas/2.md").exists()
    assert two.tells(ONE) == "Pulled 1 commit into the vault since this session began."
    _behind_a_start(two)
    assert two.is_level() and two.tells(ONE) == "Pulled 1 commit into the vault since your last message."


def test_two_merges_between_two_messages_are_one_line_with_their_sum(two):
    two.start(session_id=ONE)
    two.behind.play()
    for commits in (1, 2):
        for n in range(commits):
            two.pushed(f"02-Areas/{commits}-{n}.md")
        _behind_a_start(two)
    assert two.tells(ONE) == "Pulled 3 commits into the vault since this session began."
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    _behind_a_start(two)
    assert two.tells(ONE) == "Pulled 1 commit into the vault since your last message."


@pytest.mark.parametrize("source", ["resume", "compact"])
def test_a_session_that_goes_on_is_told_by_its_start(two, source):
    two.tells(ONE)
    two.behind.play()
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    _behind_a_start(two)
    assert two.start(source, session_id=ONE).splitlines()[0] == "Pulled 1 commit into the vault since this session began."
    assert two.tells(ONE) == ""


def test_the_hint_of_a_message_stands_below_the_news(two):
    two.start(session_id=ONE)
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    two.behind.play()
    assert two.tells(ONE, "planning") == f"Pulled 1 commit into the vault since this session began.\n{PLANNING}"


def test_a_count_that_cant_be_read_is_told_at_the_next_message(two, held):
    """The merge may be writing it at this moment."""
    two.start(session_id=ONE)
    two.behind.play()
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    _behind_a_start(two)
    held.add("merges.json")
    assert two.tells(ONE) == ""
    held.clear()
    assert two.tells(ONE) == "Pulled 1 commit into the vault since this session began."


def test_a_start_that_cant_read_the_count_doesnt_tell_what_came_in_long_before(two, held):
    """None is not "none": else the session's first message would tell of every merge that was ever counted."""
    two.pushed("02-Areas/before.md")
    _behind_a_start(two)
    held.add("merges.json")
    two.start(session_id=ONE)
    held.clear()
    assert two.tells(ONE) == ""


def test_a_lost_count_begins_again(two):
    two.start(session_id=ONE)
    for n in range(2):
        two.pushed(f"02-Areas/{n}.md")
        _behind_a_start(two)
        assert two.tells(ONE).startswith("Pulled 1 commit into the vault since")
        (two.vault / ".erudition/arrivals/merges.json").unlink()


def test_where_nothing_ever_came_in_a_message_writes_nothing(two):
    two.start(session_id=ONE)
    before = [(state, state.stat().st_mtime_ns) for state in two.states]
    assert two.tells(ONE) == ""
    assert [(state, state.stat().st_mtime_ns) for state in two.states] == before


# --- a work account ----------------------------------------------------------------------------------------------


def test_an_account_is_told_only_of_notes_it_may_read_and_with_no_name_or_number(two):
    two.viewer = "acme"
    two.start(session_id=ONE)
    two.behind.play()
    two.pushed(DIARY, "# Diary\n\nPrivate.\n")
    two.pushed("01-Projects/Other/Other.md", "Private too.\n")
    _behind_a_start(two)
    assert two.tells(ONE) == ""
    two.pushed(NOTE)
    two.pushed(DIARY, "# Diary\n\nPrivate again.\n")
    _behind_a_start(two)
    assert (two.tells(ONE), two.tells(ONE)) == (NEWER, "")
    assert two.tells(ONE, "planning") == PLANNING, "its rights are the ones that its start judged by"


def test_a_note_that_went_away_is_no_news_to_an_account(two):
    two.viewer = "acme"
    two.pushed(NOTE)
    _behind_a_start(two)
    two.start(session_id=ONE)
    git(two.other, "rm", "-q", NOTE)
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    two.behind.play()
    assert not (two.vault / NOTE).exists() and two.tells(ONE) == ""


# --- what failed -------------------------------------------------------------------------------------------------


def _conflict(two: Two) -> None:
    two.pushed(DIARY, "# Diary\n\nTheirs.\n")
    write(two.vault / DIARY, "# Diary\n\nOurs.\n")
    git(two.vault, "commit", "-q", "-a", "-m", "ours")


IN_THE_REPO, IN_THE_VAULT = "⚠️ Vault not pulled: ", "⚠️ "
ABORTED = "The merge conflicted in 02-Areas/Diary.md and was aborted; resolve by hand"


def test_a_failed_fetch_is_told_once_by_each_session_until_it_works_again(two, network):
    two.start(session_id=ONE)
    two.start(session_id=TWO)
    network.broken = True
    two.behind.play()
    for session in (ONE, TWO):
        said = two.tells(session)
        assert said.startswith(IN_THE_REPO + "git fetch failed: ") and "\n" not in said
        _behind_a_start(two)
        assert two.tells(session) == "", "the same reason, however often it was tried since"
    network.broken = False
    _behind_a_start(two)
    network.broken = True
    _behind_a_start(two)
    assert two.tells(ONE).startswith(IN_THE_REPO + "git fetch failed: "), "it had worked in between"


def test_a_failure_is_told_once_to_a_session_whose_start_kept_nothing(two, network):
    """It began before the upgrade, or `repo-start` had nothing to do for it. No merge was written down yet."""
    network.broken = True
    _behind_a_start(two)
    two.started.add(ONE)
    assert two.tells(ONE).startswith(IN_THE_REPO + "git fetch failed: ")
    assert two.tells(ONE) == ""


@pytest.mark.parametrize("at", ["the next failure", "a message"])
def test_a_failure_that_cant_be_read_for_a_moment_isnt_told_anew(two, network, held, at):
    """Another program has the file open, as Windows' virus scanner does."""
    two.start(session_id=ONE)
    network.broken = True
    two.behind.play()
    assert two.tells(ONE).startswith(IN_THE_REPO + "git fetch failed: ")
    held.add("fetch.json")
    if at == "a message":
        assert two.tells(ONE) == ""
    else:
        _behind_a_start(two)
    held.clear()
    assert two.tells(ONE) == ""


def test_a_session_whose_state_cant_be_read_for_a_moment_is_told_at_the_next_message(two, held):
    """Taken for a session that was never looked at, it would never hear of what came in."""
    two.start(session_id=ONE)
    [state] = two.states
    two.behind.play()
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    _behind_a_start(two)
    held.add(state.name)
    assert two.tells(ONE, "planning") == ""
    held.clear()
    assert two.tells(ONE, "planning") == f"Pulled 1 commit into the vault since this session began.\n{PLANNING}"
    assert two.tells(ONE, "planning") == ""


def _is_held_fast(two: Two, held, name: str) -> None:
    """Nobody can read, replace or delete the file, as while another program has it open on Windows."""
    replace, unlink = os.replace, Path.unlink

    def refuses(place: object) -> None:
        if held.get(os.path.basename(str(place)), 0) > 0:
            raise PermissionError(13, "It is being used by another process", str(place))

    def replaces(source, target, **more):
        refuses(target)
        return replace(source, target, **more)

    def unlinks(path: Path, *given, **more):
        refuses(path)
        return unlink(path, *given, **more)

    held.add(name)
    two.monkeypatch.setattr(os, "replace", replaces)
    two.monkeypatch.setattr(Path, "unlink", unlinks)


@pytest.mark.parametrize("session", ["personal", "acme", "in the vault"])
def test_what_came_in_is_told_after_a_start_that_couldnt_read_the_sessions_state(two, held, session):
    two.viewer = "acme" if session == "acme" else "personal"

    def starts(source: str) -> None:
        if session == "in the vault":
            two.started.add(ONE)
            two.run("session-start", source=source, session_id=ONE, cwd=str(two.vault))
        else:
            two.start(source, session_id=ONE)

    starts("startup")
    [state] = two.states
    two.behind.play()
    two.pushed(NOTE)
    _behind_a_start(two)
    held.add(state.name)
    starts("compact")
    held.clear()
    assert two.tells(ONE) == (NEWER if session == "acme" else "Pulled 1 commit into the vault since this session began.")
    assert two.tells(ONE) == ""


def test_a_hint_is_news_again_after_a_compaction_that_couldnt_read_the_sessions_state(two, held):
    two.start(session_id=ONE)
    [state] = two.states
    assert (two.tells(ONE, "planning"), two.tells(ONE, "planning")) == (PLANNING, "")
    _is_held_fast(two, held, state.name)
    two.start("compact", session_id=ONE)
    held.clear()
    assert (two.tells(ONE, "planning"), two.tells(ONE, "planning")) == (PLANNING, "")


def _beside(state: Path) -> Path:
    """What a start left that couldn't read the state."""
    [left] = [one for one in state.parent.glob(f"{state.stem}.*") if one != state]
    return left


def test_what_came_in_is_told_although_the_file_a_start_left_cant_be_removed(two, held):
    two.start(session_id=ONE)
    [state] = two.states
    two.behind.play()
    two.pushed(NOTE)
    _behind_a_start(two)
    held.add(state.name)
    two.start("compact", session_id=ONE)
    held.clear()
    _is_held_fast(two, type(held)(), _beside(state).name)
    assert two.tells(ONE) == "Pulled 1 commit into the vault since this session began."
    assert two.tells(ONE) == ""


def test_a_start_that_couldnt_read_the_sessions_state_leaves_no_zone_of_the_last_one(two, held):
    """The repo is judged at each start, and what the last one said counts no more, also when the judging fails."""
    two.viewer = "acme"
    two.start(session_id=ONE)
    [state] = two.states
    _is_held_fast(two, held, state.name)
    with two.monkeypatch.context() as gone:
        gone.setattr(test_hook_inputs.hook_inputs, "_judged_zone", lambda *asked: None)
        two.start("resume", session_id=ONE)
    held.clear()
    assert "specs/" not in two.tells(ONE, "planning")
    two.start("compact", session_id=ONE)
    assert two.tells(ONE, "planning") == PLANNING, "and the next start judges it again"


def test_a_zone_judged_after_a_start_that_couldnt_read_the_sessions_state_counts(two, held):
    two.viewer = "acme"
    two.start(session_id=ONE)
    [state] = two.states
    held.add(state.name)
    two.start("resume", session_id=ONE)
    held.clear()
    _is_held_fast(two, type(held)(), _beside(state).name)
    two.start("resume", session_id=ONE)
    assert two.tells(ONE, "planning") == PLANNING


@pytest.mark.parametrize("is_free_by_then", [False, True], ids=["the state is held", "what the compaction left is held"])
def test_a_hint_is_news_again_after_a_compaction_and_another_start_that_couldnt_read_the_sessions_state(two, held, is_free_by_then):
    two.start(session_id=ONE)
    [state] = two.states
    assert two.tells(ONE, "planning") == PLANNING
    held.add(state.name)
    two.start("compact", session_id=ONE)
    if is_free_by_then:
        held.clear()
        held.add(_beside(state).name)
    two.start("resume", session_id=ONE)
    held.clear()
    assert (two.tells(ONE, "planning"), two.tells(ONE, "planning")) == (PLANNING, "")


def test_a_message_that_was_at_it_while_the_session_was_compacted_takes_nothing_back(two, held):
    two.start(session_id=ONE)
    [state] = two.states
    assert two.tells(ONE, "planning") == PLANNING
    two.behind.play()
    two.pushed(NOTE)
    _behind_a_start(two)
    keep, inside = test_hook_inputs.hook_inputs._keep, []

    def keeps(vault, at, kept):
        if not inside:
            inside.append(at)
            held.add(state.name)
            two.start("compact", session_id=ONE)
            held.clear()
        keep(vault, at, kept)

    with two.monkeypatch.context() as slow:
        slow.setattr(test_hook_inputs.hook_inputs, "_keep", keeps)
        two.tells(ONE)
    assert inside and two.tells(ONE, "planning") == PLANNING


def test_in_the_vault_a_starts_own_merge_is_told_once_by_a_start_that_couldnt_read_the_sessions_state(two, held):
    def start(source: str) -> str:
        return two.run("session-start", source=source, session_id=ONE, cwd=str(two.vault))["hookSpecificOutput"]["additionalContext"]

    two.started.add(ONE)
    start("startup")
    [state] = two.states
    two.behind.play()
    two.pushed(NOTE)
    git(two.vault, "fetch", "-q")
    held.add(state.name)
    said = start("resume")
    held.clear()
    assert [one for one in (said, two.tells(ONE), two.tells(ONE)) if "Pulled 1 commit" in one] == ["Pulled 1 commit into the vault since this session began."]


def test_a_failure_behind_another_start_is_told_once_after_a_start_that_couldnt_read_the_sessions_state(two, held):
    two.start(session_id=ONE)
    [state] = two.states
    two.behind.play()
    two.pushed(NOTE)
    git(two.vault, "fetch", "-q")
    arrivals.keep(two.vault, "merge", "⚠️ git merge failed: it lasts")
    held.add(state.name)
    with syncing.lock(two.vault, 0):
        said = two.start("resume", session_id=ONE)
    held.clear()
    assert [one.count("it lasts") for one in (said, two.tells(ONE), two.tells(ONE))] == [0, 1, 0]


def test_a_failed_fetch_that_cant_be_read_at_first_isnt_taken_for_none(two, held):
    """A start finds a wish that nobody served, and would write that down as the failure if there was no other."""
    two.start(session_id=ONE)
    two.behind.play()
    arrivals.keep(two.vault, "fetch", "⚠️ git fetch failed: it lasts")
    assert two.tells(ONE) == IN_THE_REPO + "git fetch failed: it lasts"
    os.utime(catchup._wish(two.vault), (time.time() - 3600,) * 2)
    fetch = arrivals.folder(two.vault) / "fetch.json"
    before = fetch.read_bytes()
    held.add(fetch.name)
    keep = arrivals.keep

    def keeps(vault, step, said):
        if step == "fetch":
            held.clear()
        keep(vault, step, said)

    two.monkeypatch.setattr(arrivals, "keep", keeps)
    two.start("resume", session_id=ONE)
    held.clear()
    assert fetch.read_bytes() == before


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_a_starts_own_conflict_whose_file_is_held_for_a_moment_isnt_told_again(two, held, viewer):
    two.viewer = viewer
    _conflict(two)
    git(two.vault, "fetch", "-q")
    write, scanned = dailynote.write_atomic, []

    def writes(vault, target, *given, **more):
        write(vault, target, *given, **more)
        if target.name == "merge.json" and not scanned:
            scanned.append(target)
            held.add(target.name, 1)

    two.monkeypatch.setattr(dailynote, "write_atomic", writes)
    said = two.start(session_id=ONE)
    assert scanned and ("conflict" in said.lower() or SYNC_FAILED in said)
    two.behind.clear()
    for wish in arrivals.wishes(two.vault):
        wish.unlink()
    assert two.tells(ONE) == ""


def test_the_program_behind_a_start_names_nobody_when_the_manifest_doesnt_load(two):
    """Any account may read what it writes."""
    manifest = two.vault / "System/machines.toml"
    write(manifest, manifest.read_text(encoding="utf-8").replace('zone = "professional/acme"', 'zone = "professional/gone"'))
    arrivals.folder(two.vault).mkdir(parents=True, exist_ok=True)
    catchup._wish(two.vault)
    two.capsys.readouterr()
    two.run("catch-up")
    assert "ManifestError" in two.err
    assert not any(name in two.err for name in ("acme", "professional", "gone"))


def test_a_failure_that_cant_be_read_hides_no_other_and_is_told_later(two, held):
    two.start(session_id=ONE)
    two.behind.play()
    two.pushed(DIARY, "# Diary\n\nOne more.\n")
    git(two.vault, "fetch", "-q")
    for step in ("fetch", "merge"):
        arrivals.keep(two.vault, step, f"⚠️ git {step} failed: it lasts")
    held.add("fetch.json")
    assert two.tells(ONE) == IN_THE_REPO + "git merge failed: it lasts"
    held.clear()
    assert (two.tells(ONE), two.tells(ONE)) == (IN_THE_REPO + "git fetch failed: it lasts", "")


def test_a_failure_that_a_start_cant_read_isnt_told_anew(two, held):
    two.start(session_id=ONE)
    two.behind.play()
    arrivals.keep(two.vault, "fetch", "⚠️ git fetch failed: it lasts")
    assert two.tells(ONE) == IN_THE_REPO + "git fetch failed: it lasts"
    held.add("fetch.json")
    two.start("resume", session_id=ONE)
    two.behind.clear()
    arrivals.wishes(two.vault).pop().unlink()
    held.clear()
    assert two.tells(ONE) == ""


def test_a_failure_is_over_although_another_program_holds_its_file_for_a_moment(two):
    unlink, refused = Path.unlink, []

    def unlinks(path: Path, *given, **more):
        if path.name == "fetch.json" and len(refused) < 3:
            refused.append(path)
            raise PermissionError(13, "It is being used by another process", str(path))
        return unlink(path, *given, **more)

    arrivals.keep(two.vault, "fetch", "⚠️ git fetch failed: once")
    two.monkeypatch.setattr(Path, "unlink", unlinks)
    arrivals.keep(two.vault, "fetch", None)
    assert arrivals.troubles(two.vault) == ([], True)


def test_a_conflict_that_was_resolved_by_hand_is_over_with_the_next_sync(two):
    """Which has nothing to merge. The remote is ahead again before the session's next message."""
    two.start(session_id=ONE)
    _conflict(two)
    two.behind.play()
    git(two.vault, "merge", "-q", "--no-edit", "-X", "ours", "origin/main")
    _by_the_pages_sync(two)
    two.pushed("02-Areas/later.md")
    git(two.vault, "fetch", "-q")
    assert two.tells(ONE) == ""


@pytest.mark.parametrize("merger", ["a Stop", "the page's Sync"])
def test_a_merge_that_failed_is_over_with_the_next_that_works(two, merger):
    """Also once the remote is ahead again."""
    two.start(session_id=ONE)
    two.behind.play()
    arrivals.keep(two.vault, "merge", "⚠️ git sync skipped: a git command timed out")
    two.pushed("02-Areas/one.md")
    MERGERS[merger](two)
    two.pushed("02-Areas/two.md")
    git(two.vault, "fetch", "-q")
    assert two.tells(ONE) == "Pulled 1 commit into the vault since this session began."


def test_a_conflict_is_told_in_todays_words(two):
    two.start(session_id=ONE)
    _conflict(two)
    two.behind.play()
    assert (two.tells(ONE), two.tells(ONE)) == (IN_THE_REPO + ABORTED, "")
    two.start(session_id=TWO, cwd=str(two.vault))
    assert two.tells(TWO, cwd=str(two.vault)) == f"{IN_THE_VAULT}Pull conflicted and was aborted; resolve by hand"
    assert said_by_git(two.vault, "status", "--porcelain") == ""


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_a_conflict_that_somebody_resolved_is_told_to_nobody(two, viewer):
    """By hand, or with another program: nothing of Erudition's ran since."""
    two.viewer = viewer
    two.start(session_id=ONE)
    _conflict(two)
    two.behind.play()
    git(two.vault, "merge", "-q", "--no-edit", "-X", "ours", "origin/main")
    with syncing.lock(two.vault, 0):
        assert "conflict" not in two.start(session_id=TWO), "a start that can't merge, since another sync runs"
    assert two.tells(ONE) == ""


@pytest.mark.parametrize("fails", ["a fetch", "a merge"])
def test_an_account_is_told_a_failure_in_the_fixed_words(two, network, fails):
    two.viewer = "acme"
    two.start(session_id=ONE)
    if fails == "a fetch":
        network.broken = True
    else:
        _conflict(two)
    two.behind.play()
    assert (two.tells(ONE), two.tells(ONE)) == (hook_account.SCOPE_STATUS["sync" if fails == "a fetch" else "conflict"], "")


LAST_TIME = "⚠️ The vault's last fetch failed, and it is being tried again: "


def test_without_a_prompt_hook_the_next_start_says_it(two, network):
    two.start(session_id=ONE)
    network.broken = True
    two.behind.play()
    assert LAST_TIME in two.start(session_id=TWO)
    assert LAST_TIME in two.start(session_id=THREE), "no message told it"
    two.behind.play()
    assert "git fetch failed" in two.tells(ONE)
    assert LAST_TIME not in two.start(session_id="four"), "a message did"


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_a_failure_is_not_told_as_todays_while_the_fetch_is_tried_again(two, network, viewer):
    """The laptop was closed in a train and is opened at home: the first start of the day finds last night's failure."""
    two.viewer = viewer
    two.start(session_id=ONE)
    network.broken = True
    two.behind.play()
    network.broken = False
    said = two.start(session_id=TWO)
    assert (LAST_TIME in said) is (viewer == "personal") and SYNC_FAILED not in said and "git fetch failed" not in said
    assert (two.tells(ONE), two.tells(TWO)) == ("", "")
    two.behind.play()
    assert (two.tells(ONE), two.tells(TWO)) == ("", "")


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_a_failure_that_lasts_is_told_as_soon_as_the_next_fetch_failed_too(two, network, viewer):
    two.viewer = viewer
    two.start(session_id=ONE)
    network.broken = True
    two.behind.play()
    two.start(session_id=TWO)
    assert (two.tells(ONE), two.tells(TWO)) == ("", "")
    two.behind.play()
    for session in (ONE, TWO):
        said = two.tells(session)
        assert "git fetch failed" in said if viewer == "personal" else said == SYNC_FAILED
        assert two.tells(session) == ""


def test_a_program_that_cant_be_started_is_a_failure_of_now(two, monkeypatch):
    def refuses(vault: Path, account: str | None) -> None:
        raise OSError("no more programs")

    monkeypatch.setattr(launch, "launch_catch_up", refuses)
    assert f"{IN_THE_REPO}git fetch failed: it couldn't be started (no more programs)" in two.start(session_id=ONE).splitlines()
    assert two.is_quiet()


@pytest.mark.parametrize("ended", ["killed", "still at work"])
def test_a_fetch_that_was_never_done_is_told_by_the_next_start(two, ended):
    """Of a program that is still at work after a minute, for the vault is in another one's hands, nothing is said."""
    catchup.at_start(two.vault)
    two.behind.clear()
    for wish in arrivals.wishes(two.vault):
        os.utime(wish, (time.time() - 61,) * 2)
    with syncing.lock(two.vault, 0, catchup.LOCK) if ended == "still at work" else contextlib.nullcontext():
        said = two.start(session_id=ONE)
    assert (f"{LAST_TIME}the program behind an earlier start ended before it was done" in said.splitlines()) is (ended == "killed")
    if ended == "killed":
        assert two.behind.play() == 1
        assert two.tells(ONE) == "" and two.is_quiet()


def test_notes_that_nobody_has_committed_are_left_to_the_stop_without_a_line(two):
    two.start(session_id=ONE)
    two.pushed(DIARY, "# Diary\n\nTheirs.\n\n\n\nEnd.\n")
    write(two.vault / TODAY, f"## Log\n{OURS}\n")
    two.pushed(TODAY, f"## Log\n{THEIRS}\n")
    two.behind.play()
    assert two.tells(ONE) == "" and not two.is_level()
    assert two.stop(session_id=ONE) == ""
    assert two.is_level() and {OURS, THEIRS} <= set((two.vault / TODAY).read_text(encoding="utf-8").splitlines())
    assert two.tells(ONE) == "Pulled 2 commits into the vault since this session began."


# --- a change of access holds with the merge -----------------------------------------------------------------------


@pytest.mark.parametrize("merger", ["behind a start", "a Stop", "a repo-stop", "the page's Sync", "a start itself"])
def test_a_zone_that_was_taken_is_closed_as_soon_as_the_lock_came_in(two, capsys, merger):
    """The guard, the tools, the deny rules and the hints, without a further start; the merging start's own hints too."""
    without_the_guards_clock(two.monkeypatch)
    two.viewer = "acme"
    transcript = str(two.tmp / "home/.claude-acme/projects/x/one.jsonl")
    two.start(session_id=ONE)
    two.behind.play()
    assert guard(capsys, "git push", two.repo, transcript)[0] == 0
    assert "code/App/**" not in two.acmes_settings.read_text(encoding="utf-8")
    two.took_the_zone()
    two.viewer = "personal" if merger in ("a repo-stop", "the page's Sync") else "acme"
    two.monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)

    MERGERS[merger](two)

    assert two.is_level()
    two.viewer = "acme"
    code, said = guard(capsys, "git push", two.repo, transcript)
    assert code == 2 and "BLOCKED" in said
    assert "code/App/**" in two.acmes_settings.read_text(encoding="utf-8")
    for session in (ONE, "another"):
        two.started.add(session)
        assert two.tells(session, "planning the menu") in ("", NEWER)
    two.monkeypatch.setenv("ERUDITION_SCOPE", "acme")
    server = importlib.reload(importlib.import_module("erudition.server"))
    assert "Refused" in server.read_note("01-Projects/my-app/my-app.md")


@pytest.mark.parametrize("merger", ["behind a start", "the page's Sync"])
def test_no_accounts_rules_are_named_in_a_log(two, capsys, merger):
    """What the page's server and the program behind a start say goes into a file, and any account may have started them."""
    two.took_the_zone()
    capsys.readouterr()
    MERGERS[merger](two)
    assert "code/App/**" in two.acmes_settings.read_text(encoding="utf-8")
    assert capsys.readouterr() == ("", "")


def test_a_start_that_waited_for_anothers_merge_shows_nothing_of_a_zone_it_took(two, monkeypatch):
    """That one's lock was held for a moment: this start has merged nothing itself and has nothing to say of it."""
    two.viewer = "acme"
    assert "my-app" in two.start(session_id=ONE)
    two.took_the_zone()

    def waits(vault: Path, account: str | None) -> list[str]:
        git(vault, "pull", "-q")
        return []

    monkeypatch.setattr(catchup, "at_start", waits)
    said = two.start(session_id=TWO)
    assert "my-app" not in said and "Scope acme" in said


def test_a_zone_that_is_taken_while_an_accounts_start_runs_gives_no_hint(two, monkeypatch):
    """After the start read the rights, before it judges the session's repo for the messages to come."""
    two.viewer = "acme"

    def takes(*asked: object) -> list[str]:
        two.took_the_zone()
        git(two.vault, "pull", "-q")
        return []

    with monkeypatch.context() as meanwhile:
        meanwhile.setattr(hook_start, "page_line", takes)
        assert "Declared in" not in two.start(session_id=ONE)
    assert two.tells(ONE, "planning") == ""


# --- one program, and no start without a fetch after it --------------------------------------------------------------


@pytest.mark.parametrize("killed", ["before it wrote its name", "while it took a dead one's lock"])
def test_a_start_after_a_program_that_was_killed_has_a_fetch_of_its_own(two, killed):
    """Whatever the killed one left of its lock. One without a name is known by its age alone (Windows can tell at once
    whether anybody has it open), and a takeover that ended halfway too: each is old enough three seconds from here."""
    two.pushed(NOTE)
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait(60)
    lock = two.vault / ".erudition" / catchup.LOCK
    lock.parent.mkdir(exist_ok=True)
    if killed.startswith("before"):
        lock.touch()
        os.utime(lock, (time.time() - 27,) * 2)
    else:
        lock.write_text(f"{ended.pid} {logline.machine_name()}", encoding="utf-8")
        guard = lock.with_name(f"{lock.name}.takeover")
        guard.touch()
        os.utime(guard, (time.time() - 2,) * 2)
    two.process("repo-start", session_id=ONE)
    until(two.is_quiet)
    assert two.is_level()


@pytest.mark.parametrize("named", ["already", "a moment later"])
def test_a_program_beside_one_at_work_leaves_its_wish_to_it(two, monkeypatch, named):
    """As soon as it can tell, and not after the time that it gives the lock of a killed one: an hour here. The lock is
    from the future, so it doesn't get old meanwhile."""
    lock = two.vault / ".erudition" / catchup.LOCK
    catchup._wish(two.vault)

    def writes(name: str) -> None:
        lock.write_text(name, encoding="utf-8")
        os.utime(lock, (time.time() + 3600,) * 2)

    ours = f"{os.getpid()} {logline.machine_name()}"
    looks, looked = syncing.holder, threading.Event()

    def holder(vault: Path, name: str) -> str:
        said = looks(vault, name)
        looked.set()
        return said

    monkeypatch.setattr(syncing, "holder", holder)
    monkeypatch.setattr(catchup, "LEFT_LOCK_SECONDS", 3600)
    writes(ours if named == "already" else "")
    program = threading.Thread(target=catchup.catch_up, args=({},), daemon=True)
    program.start()
    assert looked.wait(60)
    writes(ours)
    program.join(60)
    assert not program.is_alive() and len(arrivals.wishes(two.vault)) == 1


def test_ten_starts_within_one_fetch_are_one_program_and_two_fetches(two, network):
    """The first one's program is a process, which each of the others finds at work; what was pushed after its first fetch
    began is there when the second is done."""
    network.silent = True
    two.process("repo-start", session_id="first")
    until(lambda: network.asked)
    two.pushed(NOTE)
    for n in range(9):
        two.start(session_id=f"s{n}")
    last = time.time_ns()
    assert len(network.asked) == 1 and two.behind == []
    network.silent = False
    until(two.is_quiet)
    assert len(network.asked) == 2 and network.asked[1] > last
    assert two.is_level()


@pytest.mark.parametrize("moment", ["after its last look, before it let go", "during its second fetch"])
def test_a_start_at_a_bad_moment_gets_a_fetch_that_began_after_it(two, network, monkeypatch, moment):
    """The program is stopped there, and the start comes: it sees the program's lock and begins none of its own."""
    came: list[int] = []

    def comes() -> None:
        came.append(len(network.asked))
        catchup.at_start(two.vault)
        assert two.behind == [], "the program holds its lock"

    if moment.startswith("after"):
        looks = arrivals.wishes

        def look(vault: Path) -> set[Path]:
            found = looks(vault)
            if not found and not came and syncing.is_held(vault, catchup.LOCK):
                comes()
            return found

        monkeypatch.setattr(arrivals, "wishes", look)
    else:
        fetch = syncing.fetch

        def fetches(vault: Path) -> str | None:
            said = fetch(vault)
            if len(network.asked) == 1:
                catchup._wish(vault)
            elif not came:
                comes()
            return said

        monkeypatch.setattr(syncing, "fetch", fetches)
    catchup.at_start(two.vault)
    assert two.behind.play() == 1
    assert len(came) == 1 and len(network.asked) == came[0] + 1 and two.is_quiet()


def test_a_start_that_finds_a_program_at_work_has_wished_before_it_looked(two, network, monkeypatch):
    """The program looks for wishes a last time while the start asks whether it runs, and is gone when the start has the answer."""
    looks, ends = syncing.holder, [lambda: catchup.catch_up({})]

    def holder(vault: Path, name: str) -> str:
        if not ends:
            return looks(vault, name)
        ends.pop()()
        return "at work"

    catchup._wish(two.vault)
    monkeypatch.setattr(syncing, "holder", holder)
    catchup.at_start(two.vault)
    assert len(network.asked) == 1 and arrivals.wishes(two.vault) == set()


def test_a_start_after_a_fetch_that_hung_asks_again(two, network, monkeypatch):
    with monkeypatch.context() as hangs:
        hangs.setattr(git_utils, "fetch_upstream", lambda vault: git_utils.FETCH_HUNG)
        _behind_a_start(two)
    assert json.loads((two.vault / ".erudition/sync-hung.json").read_text(encoding="utf-8")).keys() == {"fetch"}
    program(two)
    until(two.is_quiet)
    assert len(network.asked) == 1 and not (two.vault / ".erudition/sync-hung.json").exists()


def program(two: Two, *, wished: bool = True) -> subprocess.Popen:
    """The program behind a start, on its own."""
    if wished:
        catchup._wish(two.vault)
    return subprocess.Popen([sys.executable, "-P", "-m", "erudition", "hook", "catch-up"], cwd=two.vault, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=sys.platform != "win32")


# --- a fetch that another one overtakes, or that never ends ----------------------------------------------------------


OVERTAKES = """
import os, pathlib
moved = pathlib.Path({count!r})
n = len(moved.read_text()) if moved.exists() else 0
if n < {times}:
    moved.write_text("x" * (n + 1))
    here = {{name: value for name, value in os.environ.items() if name != "GIT_DIR"}}
    def git(folder, *args):
        subprocess.run(["git", "-C", folder, *args], check=True, env=here, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    for when in ("before", "after"):
        git({other!r}, "commit", "-q", "--allow-empty", "-m", when)
        git({other!r}, "push", "-q")
        if when == "before":
            git({vault!r}, "fetch", "-q", {remote!r}, "+main:refs/remotes/origin/main")
"""
"""Another program fetches while this one's notes are sent, and something newer is pushed after that."""


def _overtaken(two: Two, network: Network, times: int) -> None:
    two.pushed(NOTE)
    where = {"other": two.other, "vault": two.vault, "remote": two.remote, "count": two.tmp / "moved"}
    network.runs_during_a_fetch(OVERTAKES.format(times=times, **{name: path.as_posix() for name, path in where.items()}))


@pytest.mark.parametrize("times", [1, 2, 9])
def test_a_fetch_that_others_overtake_is_no_failure(two, network, times):
    """Who overtook it a second time asked the remote after this one had begun."""
    _overtaken(two, network, times)
    assert git_utils.fetch_upstream(two.vault) is None
    assert len(network.asked) == min(times + 1, 2)
    git(two.vault, "merge", "-q", "--ff-only", "origin/main")
    assert (two.vault / NOTE).exists() and two.is_level() is (times == 1)


def test_a_start_that_waits_for_its_notes_gets_them_when_another_fetch_overtakes_its_own(two, network):
    two.monkeypatch.setattr(hook_start, "_is_the_machines", lambda vault: False)
    _overtaken(two, network, 1)
    said = two.run("session-start", cwd=str(two.vault), source="startup")["hookSpecificOutput"]["additionalContext"]
    assert "Pulled 3 commits\n" in said and "⚠️" not in said and two.is_level()


@pytest.mark.parametrize("lasts", [False, True])
def test_a_reference_that_another_git_holds_is_waited_for_a_moment(two, network, monkeypatch, lasts):
    """What a killed git left there stays, and is told by its name."""
    monkeypatch.setattr(git_utils, "_LOCK_RETRY_DELAY_SECONDS", 0)
    two.pushed(NOTE)
    lock, runs = write(two.vault / ".git/refs/remotes/origin/main.lock", ""), git_utils.run_git

    def run_git(repo: Path, *args: str, **options: object) -> subprocess.CompletedProcess:
        done = runs(repo, *args, **options)
        if len(network.asked) == 2 and not lasts:
            lock.unlink(missing_ok=True)
        return done

    monkeypatch.setattr(git_utils, "run_git", run_git)
    said = git_utils.fetch_upstream(two.vault)
    if lasts:
        assert said is not None and "main.lock" in said and len(network.asked) == 4
    else:
        assert said is None and len(network.asked) == 3
        assert two.head(ref="origin/main") == two.head(two.remote, "main")


@pytest.mark.parametrize("asks", ["fetch", "push", "a checked push"])
def test_what_a_hanging_git_had_started_is_ended_with_it(two, monkeypatch, asks):
    """Here a program of the remote's, there `ssh` or git's own for https: on Windows one that lived on held up the hook, and
    every later fetch with it, for as long as it liked."""
    lines = Lifelines()
    hangs = write(two.tmp / "hangs.py", f"{lines.line}\nimport time\ntime.sleep(60)\n")
    command = f'"{Path(sys.executable).as_posix()}" "{hangs.as_posix()}"'
    for name in ("uploadpack", "receivepack"):
        git(two.vault, "config", f"remote.origin.{name}", command)
    write(two.vault / DIARY, "# Diary\n\nOurs.\n")
    git(two.vault, "commit", "-q", "-a", "-m", "ours")
    for limit in ("_FETCH_TIMEOUT_SECONDS", "_PUSH_TIMEOUT_SECONDS"):
        monkeypatch.setattr(git_utils, limit, 2)
    monkeypatch.setattr(git_utils, "_GRACE_SECONDS", 1)
    if asks == "fetch":
        assert git_utils.fetch_upstream(two.vault) == git_utils.FETCH_HUNG
    elif asks == "a checked push":
        assert git_utils._push(two.vault, lambda tip: True).warning == git_utils.PUSH_HUNG
    else:
        with pytest.raises(subprocess.TimeoutExpired):
            git_utils._push(two.vault, None)
    assert lines.told(1) == "1 began, 1 ended"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows moves no folder in which a program holds a file")
@pytest.mark.parametrize("ends", ["works", "fails", "hangs"])
def test_a_vault_that_is_moved_during_a_fetch_leaves_nothing_behind(two, monkeypatch, ends):
    moved = two.tmp / "elsewhere/moved"

    def fetches(vault: Path) -> str | None:
        vault.rename(moved)
        return {"works": None, "fails": "⚠️ git fetch failed: gone", "hangs": git_utils.FETCH_HUNG}[ends]

    monkeypatch.setattr(git_utils, "fetch_upstream", fetches)
    catchup.at_start(two.vault)
    two.behind.play()
    assert moved.is_dir() and not two.vault.exists()


MOVED_BEFORE = {"the hook": None, "a program it starts": (subprocess.Popen, "__init__"),
                "a folder it makes": (os, "mkdir"), "a file it replaces": (os, "replace")}


@pytest.mark.parametrize("moment", MOVED_BEFORE)
@pytest.mark.parametrize("hook", ["session-start", "prompt", "stop", "session-end", "repo-start", "repo-stop"])
def test_no_hook_makes_a_vault_that_was_moved(two, hook, moment):
    """What a hook wrote into a new folder at the vault's old place, nobody
    would ever read, and the page would show that folder as an empty vault."""
    moved = two.tmp / "elsewhere/moved"
    write(two.vault / "00-Inbox/New.md", "x\n")

    def goes() -> None:
        if not moved.exists():
            two.vault.rename(moved)

    with two.monkeypatch.context() as patched:
        if MOVED_BEFORE[moment] is None:
            goes()
        else:
            place, name = MOVED_BEFORE[moment]
            was = getattr(place, name)
            patched.setattr(place, name, lambda *args, **more: (goes(), was(*args, **more))[1])
        two.run(hook, cwd=str(two.repo if hook.startswith("repo") else two.vault), prompt="planning", source="startup")
    goes()
    assert not two.vault.exists()
    assert (moved / "00-Inbox/New.md").read_text(encoding="utf-8") == "x\n"


# --- the Stop that comes first -------------------------------------------------------------------------------------


@pytest.mark.parametrize("brings", ["a note", "a manifest too"])
@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_a_stop_before_the_fetch_is_done_loses_nothing_and_warns_of_nothing(two, network, viewer, brings):
    two.viewer = viewer
    two.pushed(TODAY, f"## Log\n{THEIRS}\n")
    if brings == "a manifest too":
        two.pushed("System/machines.toml", SHARED.format(code=(two.tmp / "code").as_posix()) + "\n[hosts.another]\n", is_access=True)
    network.silent = True
    two.process("session-start", cwd=str(two.vault), source="startup")
    until(lambda: network.asked)
    threading.Timer(0.5, setattr, (network, "silent", False)).start()
    write(two.vault / TODAY, f"## Log\n{OURS}\n")

    assert two.stop() == ""

    assert two.is_level()
    assert set(said_by_git(two.remote, "show", f"main:{TODAY}").splitlines()) == {"## Log", OURS, THEIRS}
    until(two.is_quiet)
    assert two.is_level() and arrivals.troubles(two.vault) == ([], True)


def _stop_while(two: Two, happens: Callable[[], object]) -> str:
    """What a Stop warns of, with `happens` in the middle of its fetch."""
    fetch = git_utils.fetch_upstream

    def fetches(vault: Path) -> str | None:
        happens()
        return fetch(vault)

    with two.monkeypatch.context() as during:
        during.setattr(git_utils, "fetch_upstream", fetches)
        return two.stop()


def test_a_manifest_that_changes_here_while_an_accounts_stop_fetches_holds_its_push(two):
    two.viewer = "acme"
    two.pushed(TODAY, f"## Log\n{THEIRS}\n")
    write(two.vault / TODAY, f"## Log\n{OURS}\n")
    manifest, before = two.vault / "System/machines.toml", two.head(two.remote, "main")

    def forged() -> None:
        manifest.write_text(manifest.read_text(encoding="utf-8") + "\n# a line more\n", encoding="utf-8")
        git(two.vault, "commit", "-q", "-m", "vault backup", "--", "System/machines.toml")

    assert _stop_while(two, forged) == hook_account.SCOPE_STATUS["access"]
    assert two.head(two.remote, "main") == before


def test_what_another_session_writes_while_a_stop_fetches_goes_out_with_the_next(two):
    two.pushed(TODAY, f"## Log\n{THEIRS}\n")
    write(two.vault / "02-Areas/New.md", "ours\n")
    assert _stop_while(two, lambda: write(two.vault / TODAY, f"## Log\n{A_THIRDS}\n")) == ""
    assert (two.vault / TODAY).read_text(encoding="utf-8") == f"## Log\n{A_THIRDS}\n"
    assert two.stop() == ""
    assert two.is_level()
    assert set(said_by_git(two.remote, "show", f"main:{TODAY}").splitlines()) == {"## Log", A_THIRDS, THEIRS}


# --- those that wait as before --------------------------------------------------------------------------------------


@pytest.mark.parametrize("own", ["another", "one that is gone"])
def test_a_session_in_another_vault_than_the_machines_waits_for_its_notes(two, network, own):
    second = two.tmp / "second/my-vault"
    git(two.tmp, "clone", "-q", str(two.remote), str(second))
    two.pushed(NOTE)
    two.monkeypatch.delenv("ERUDITION_VAULT_PATH")
    machines = two.vault if own == "another" else two.tmp / "gone/my-vault"
    write(two.tmp / "home/.config/erudition/erudition.toml", f"vault_path = '{machines.as_posix()}'\n")
    two.monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(second))
    said = two.run("session-start", cwd=str(second), source="startup")["hookSpecificOutput"]["additionalContext"]
    assert "Pulled 1 commit\n" in said and (second / NOTE).exists()
    assert two.behind == []


def test_a_vault_that_tracks_what_a_start_renders_never_conflicts_in_it(two):
    """The other machine is first each time, and its render says another minute."""
    git(two.other, "add", "-f", write(two.other / "CURRENT.md", "# Current (rendered elsewhere)\n").name)
    two.pushed(".gitignore", ".erudition/\nDashboard.md\nSystem/Installed.md\n")
    git(two.vault, "pull", "-q")
    for n in range(3):
        two.pushed("CURRENT.md", f"# Current (rendered 2026-01-0{n + 1} elsewhere)\n")
        said = two.run("session-start", cwd=str(two.vault), source="startup", session_id=f"s{n}")["hookSpecificOutput"]["additionalContext"]
        assert "⚠️" not in said and "Pulled 1 commit\n" in said
        assert two.stop(session_id=f"s{n}") == "" and two.is_level()
    assert two.behind == []


@pytest.mark.parametrize("why", ["the sync is off", "no upstream", "no repo", "the digest's own"])
def test_where_there_is_nothing_to_pull_nothing_is_started_and_nothing_said(two, network, why):
    manifest = two.vault / "System/machines.toml"
    if why == "the sync is off":
        manifest.write_text(manifest.read_text(encoding="utf-8").replace("enabled = true", "enabled = false"), encoding="utf-8")
    elif why == "no upstream":
        git(two.vault, "branch", "--unset-upstream")
    elif why == "no repo":
        (two.vault / ".git").rename(two.tmp / "gone")
    else:
        two.monkeypatch.setenv("ERU_AUTOMATION", "1")
    assert "⚠️" not in two.start(session_id=ONE)
    two.run("session-start", cwd=str(two.vault), session_id=TWO)
    assert two.behind == [] and network.asked == [] and not (two.vault / ".erudition/arrivals").exists()


# --- all at once, and killed ---------------------------------------------------------------------------------------


def test_the_program_outlives_its_start_and_opens_no_window_nor_holds_the_sessions_folder(two, network):
    """The session's worktree can be removed while the program runs, on Windows too."""
    tree = two.tmp / "tree"
    git(two.repo, "add", "-A")
    git(two.repo, "commit", "-q", "-m", "app")
    git(two.repo, "worktree", "add", "-q", "-b", "side", str(tree))
    two.pushed(NOTE)
    network.silent = True
    two.monkeypatch.chdir(tree)
    two.process("repo-start", cwd=str(tree))
    two.monkeypatch.chdir(two.tmp)
    until(lambda: network.asked)

    shutil.rmtree(tree)

    assert not two.is_quiet()
    network.silent = False
    until(two.is_quiet)
    assert two.is_level() and network.windows == []


ROUNDS = int(os.environ.get("CATCHUP_ROUNDS", "2"))
"""200 were run once on each system (specs/v23/evidence)."""


def test_a_stop_a_repo_stop_and_the_program_at_once_lose_nothing(two):
    lines = []
    for n in range(ROUNDS):
        here, there = (f"- [[my-app]] {who} {n} (manual)" for who in ("Ours", "Theirs"))
        git(two.other, "pull", "-q", "--no-rebase", "--no-edit")
        two.pushed(TODAY, (two.other / TODAY).read_text(encoding="utf-8") + f"{there}\n")
        write(two.vault / TODAY, (two.vault / TODAY).read_text(encoding="utf-8") + f"{here}\n")
        write(two.vault / f"02-Areas/{n}.md", f"{n}\n")
        lines += [here, there]
        ran = [program(two), *(_hook(two, name, cwd) for name, cwd in (("stop", two.vault), ("repo-stop", two.repo)))]
        for one in ran:
            out, err = one.communicate(timeout=120)
            assert (one.returncode, json.loads(out or "{}"), err) == (0, {}, ""), n
        assert not (two.vault / ".git/index.lock").exists()
    assert two.stop() == ""
    assert two.is_level()
    assert sorted(said_by_git(two.remote, "show", f"main:{TODAY}").splitlines()) == sorted(["## Log", *lines])


MOMENTS = int(os.environ.get("CATCHUP_MOMENTS", "4"))
"""50 were played once on each system (specs/v23/evidence)."""


def test_a_program_killed_at_any_moment_leaves_a_whole_vault(two):
    """By itself, as when it fails, and with the gits it runs, as when the machine is shut off. What a killed git leaves
    locked is told by its name, and is deleted here as that line says."""
    notes = {f"02-Areas/{n}.md": f"{n}\n" * 2000 for n in range(40)}
    began = time.monotonic()
    assert program(two).wait(120) == 0
    whole_run = time.monotonic() - began
    for moment in range(MOMENTS):
        git(two.other, "pull", "-q", "--no-rebase", "--no-edit")
        for rel, text in notes.items():
            write(two.other / rel, f"{moment}\n{text}")
        two.pushed(NOTE, f"{moment}\n")
        running = program(two)
        time.sleep(whole_run * 1.5 * moment / MOMENTS)
        _kill(running, with_its_gits=bool(moment % 2))

        lock = two.vault / ".git/index.lock"
        if moment % 2:
            lock.unlink(missing_ok=True)
        until(lambda lock=lock: not lock.exists())
        two.process("repo-start", session_id=f"s{moment}")
        until(two.is_quiet)
        write(two.vault / DIARY, f"# Diary\n\n{moment}\n")
        assert two.stop(session_id=f"s{moment}") == ""
        assert two.is_level(), moment
        assert all((two.vault / rel).read_text(encoding="utf-8") == f"{moment}\n{text}" for rel, text in notes.items())


def _kill(running: subprocess.Popen, *, with_its_gits: bool) -> None:
    if with_its_gits and sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(running.pid)], capture_output=True)
    elif with_its_gits:
        # platform: macOS refuses to signal a group of which only ended processes are left; Linux takes it.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(running.pid, signal.SIGKILL)
    running.kill()
    running.communicate(timeout=60)


def _hook(two: Two, name: str, cwd: Path) -> subprocess.Popen:
    asked = subprocess.Popen([sys.executable, "-P", "-m", "erudition", "hook", name], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=cwd)
    asked.stdin.write(json.dumps(two.stdin(cwd=str(cwd), session_id=name)))
    asked.stdin.close()
    asked.stdin = None
    return asked
