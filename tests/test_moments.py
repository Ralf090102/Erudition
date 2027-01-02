"""Erudition's operations, interrupted at every moment (`moments.py`), and what that tool has to find.

The tool is held to operations that are wrong on purpose (`operations/broken.py`) in every run of the tests. Erudition's own are
played with `--moments all`, a part of them with `third-<n>` or `ends`, and one moment with `--moment`; CI does so in jobs of
their own. Nothing of this machine is played with: a made-up vault, home and remote, and Erudition's own code and git for real."""

from __future__ import annotations

import base64
import json
import os
import random
import re
import select
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

import moments
from moments import SYSTEM, Fault, Known, Moment, Operation, Player
from operations import writers

BROKEN = "operations.broken"
WAYS = ("killed", "moved", "held", "full")
NOBODY = "nobody"
"""The way of a fault that is there though nothing interrupts."""
REAL_HOME = Path.home()


@pytest.fixture(scope="session")
def player(tmp_path_factory) -> Iterator[Player]:
    """One for each worker, with a folder of its own. What one test learned of an operation is there for the next one."""
    one = Player(tmp_path_factory.mktemp("moments") / "with a blank")
    yield one
    one.end()


the_tools = pytest.mark.xdist_group("what moments.py finds")
"""For the tests of one wrong operation after another: together they need each world once."""


def _of_this_machine() -> dict[str, tuple[int, int]]:
    """Each file that Erudition, its installs or git could have written in the real home, with its size and time. What a
    session of Claude Code writes there all the time, and the page's own files, isn't among them."""
    places = [REAL_HOME / name for name in (".gitconfig", ".config/git", ".config/erudition/erudition.toml", ".local/bin", ".local/share/uv/tools",
                                            ".claude/settings.json", ".claude/CLAUDE.md", ".claude/skills", ".claude-work/.claude/settings.json", ".claude-work/.claude/CLAUDE.md")]
    found = {}
    for place in places:
        for path in (place, *(place.iterdir() if place.is_dir() else ())):
            if path.exists():
                now = path.stat()
                found[str(path)] = (now.st_size, now.st_mtime_ns)
    return found


@pytest.fixture(scope="session", autouse=True)
def _this_machine_stays_as_it_is() -> Iterator[None]:
    before = _of_this_machine()
    yield
    assert _of_this_machine() == before, "a play wrote into the home of this machine"


# --- the tool, held to operations whose faults are known -----------------------------------------------------------------


def found_in(player: Player, name: str, ways: tuple[str, ...] = WAYS) -> dict[str, set[str]]:
    """By the id of each moment that wasn't as it should be, the rules that it broke."""
    operation = moments.named(name, BROKEN)
    assert player.undisturbed(operation, BROKEN).faults == []
    found = {one.id: player.play(operation, BROKEN, one) for one in player.moments(operation, BROKEN)[0] if one.way in ways}
    return {moment: {fault.rule for fault in faults} for moment, faults in found.items() if faults}


def found_at(player: Player, name: str, event: str, way: str = "killed", more: str = "") -> dict[str, str]:
    """What the first moment at such an event showed: the rule by the file."""
    operation = moments.named(name, BROKEN)
    moment = next(one for one in player.moments(operation, BROKEN)[0] if (one.way, one.more) == (way, more) and fnmatchcase(one.event, event))
    return {fault.file: fault.rule for fault in player.play(operation, BROKEN, moment) or []}


WRONG = {
    "writes in place": ("R1", {"killed/1+half", "full/1"}),
    "changes a second note": ("R2", {"killed/3", "killed/5", "killed/6", "killed/8", "moved/3", "moved/4", "moved/5", "moved/6", "moved/7", "moved/8", "held/5", "held/8", "full/4", "full/7"}),
    "says so too early": ("R3", {"moved/1", "moved/2", "held/2", "full/1"}),
    "counts twice": ("R4", {"killed/3", "killed/5", "killed/4+half", "moved/3", "moved/4", "full/4"}),
    "leaves a temp file": ("R5", {"killed/2", "moved/2", "held/2", "full/1"}),
    "makes the vault": ("R6", {"moved/1"}),
    "tells the account": ("R7", {"killed/3", "moved/3", "moved/4", "held/4"}),
}


@the_tools
@pytest.mark.parametrize("name", WRONG)
def test_a_wrong_operation_is_found_by_its_rule_and_no_other(player, name):
    rule, where = WRONG[name]
    found = found_in(player, name)
    assert set().union(*found.values()) == {rule}
    if SYSTEM != "Windows":  # platform: there some folders can't be moved, and one file more is really held
        assert set(found) == where


TEMP = "open vault/.erudition/.write-broken.erudition.tmp#"
AT_ONE_MOMENT = {
    "what is there only in between": ("does much in between", f"{TEMP}1", "killed", "",
                                      {"vault/01-Projects/Garden/Garden.md": "R1", "vault/00-Inbox/Copy.md": "R2", "home/.claude-work/.claude/told.md": "R7", "home/shared/told.md": "R7"}),
    "a part of it is there": ("writes one of two", "rename to vault/00-Inbox/Letter.md#1", "held", "", {"vault/01-Projects/Garden/Garden.md": "R3"}),
    "what the next one says and tells": ("takes a mark for the work", "rename to vault/00-Inbox/New.md#1", "killed", "",
                                         {"vault/00-Inbox/New.md": "R3", "vault/01-Projects/Tundra/Tundra.md": "R7", "vault/.erudition/mark.json": "R4"}),
    "a lock of its own": ("keeps its lock", f"{TEMP}1", "killed", "", {"vault/.erudition/broken.lock": "R5", "vault/00-Inbox/New.md": "R4"}),
    "a temp file is committed": ("leaves much in git", "rename to vault/00-Inbox/New.md#1", "killed", "",
                                 {"committed files": "R5", "vault/00-Inbox/New.md.*.tmp": "R5"}),
    "git is left in the middle of something": ("leaves much in git", "rmdir vault/.git/rebase-merge#1", "killed", "",
                                               {"open in git": "R4", "git status": "R4", "committed files": "R4"}),
    "a process that ends without a word": ("ends otherwise", "rename to vault/01-Projects/Garden/Garden.md#1", "held", "", {"": "crash"}),
    "events in another order": ("by names that nobody knows, in one order", "open vault/.erudition/*", "killed", "", {"": "order"}),
}


@the_tools
@pytest.mark.parametrize("what", AT_ONE_MOMENT)
def test_what_only_one_moment_shows_is_found_there(player, what):
    name, event, way, more, faults = AT_ONE_MOMENT[what]
    assert player.undisturbed(moments.named(name, BROKEN), BROKEN).faults == []
    assert found_at(player, name, event, way, more) == faults


@the_tools
def test_another_folder_is_moved_away_too(player):
    assert found_at(player, "makes the code", "mkdir code/Garden#1", "moved code")["code"] == "R6"


@the_tools
def test_a_play_that_hangs_is_found(player, monkeypatch):
    """The time holds for the start of its process too, where that is no copy."""
    operation = moments.named("ends otherwise", BROKEN)
    player.undisturbed(operation, BROKEN)
    monkeypatch.setattr(moments, "HANGS", 3.0 if moments.FORKS else 12.0)
    assert found_at(player, operation.name, "rename to vault/00-Inbox/Letter.md#1", "held") == {"": "hangs"}


@the_tools
def test_an_answer_that_tells_what_its_account_may_not_read_is_found(player):
    found = player.undisturbed(moments.named("tells the account in its answer", BROKEN), BROKEN).faults
    assert [(fault.rule, fault.file) for fault in found] == [("R7", "answer to tundra")]


@the_tools
def test_each_kind_of_event_is_a_moment(player):
    here, operation = "vault/.erudition/each", moments.named("does each thing", BROKEN)
    heard = [event.label for event in player.undisturbed(operation, BROKEN).events if here in event.label or event.label.startswith("start ")]
    assert heard[:9] == [f"mkdir {here}", f"open {here}/a", f"open {here}/a", f"truncate {here}/a", f"link to {here}/b", f"link to {here}/c", f"rename to {here}/d", f"database {here}/e",
                         f"start {moments.name_of_program([sys.executable])}"]
    assert set(heard[9:-1]) <= {f"remove {here}/{name}" for name in "bcde"} and heard[-1] == f"rmdir {here}"


@the_tools
def test_what_comes_after_a_write_is_a_moment_though_the_clock_stood_still(player, monkeypatch):
    """Two texts of one length that are written within one tick of Windows' clock look like one."""
    operation = moments.named("does each thing", BROKEN)
    known = player.undisturbed(operation, BROKEN)
    unseen = known._replace(events=[event._replace(state="") for event in known.events])
    monkeypatch.setattr(player, "undisturbed", lambda *_: unseen)
    killed = {one.event for one in player.moments(operation, BROKEN)[0] if one.way == "killed" and not one.more}
    assert {"truncate vault/.erudition/each/a#1", "open vault/.erudition/each/a#2"} <= killed


def test_a_file_that_is_as_long_as_before_can_have_changed(tmp_path):
    """A text written through a handle that was open before, other rights, and another file in its place: no opening for writing comes just before."""
    path, other = tmp_path / "a", tmp_path.parent / f"{tmp_path.name}-other"
    for file in (path, other):
        file.write_text("one", encoding="utf-8")
        os.utime(file, (1_800_000_000, 1_800_000_000))
    sums = [moments.sum_of(tmp_path)]
    assert moments.sum_of(tmp_path) == sums[0]
    if SYSTEM != "Windows":  # platform: a listing there doesn't tell a file's number
        os.replace(other, path)
        sums.append(moments.sum_of(tmp_path))
    os.utime(path, (1_800_000_001, 1_800_000_001))
    sums.append(moments.sum_of(tmp_path))
    path.chmod(0o400)
    sums.append(moments.sum_of(tmp_path))
    assert len(set(sums)) == len(sums)


def test_time_goes_by_also_in_what_eruditions_files_say(tmp_path):
    """A clock that reads the moment in a file finds it as much older as one that asks when the file was written."""
    stage = moments.Stage(tmp_path)
    own, note = stage.write("vault/.erudition/looked.json", '{"at": 1800003600.5, "on": "2027-01-15T09:00:00Z", "n": 12}'), stage.write("vault/Note.md", "1800003600\n")
    was = [path.stat().st_mtime for path in (own, note)]
    moments.time_goes_by(stage, 3600)
    assert own.read_text(encoding="utf-8") == '{"at": 1800000000.5, "on": "2027-01-15T08:00:00Z", "n": 12}'
    assert note.read_text(encoding="utf-8") == "1800003600\n"
    assert [path.stat().st_mtime for path in (own, note)] == [pytest.approx(time - 3600, abs=60) for time in was]


@the_tools
@pytest.mark.parametrize("name", ["writes in place", "changes a second note"])
def test_the_stand_in_for_a_full_disk_refuses_what_a_full_disk_refuses(player, name, monkeypatch):
    """From the very file on at whose opening the disk is full. `WRONG` was found with a disk that the system itself held full."""
    monkeypatch.setattr(moments, "FORKS", False)
    rule, where = WRONG[name]
    operation = moments.named(name, BROKEN)
    full = [one for one in player.moments(operation, BROKEN)[0] if one.way == "full"]
    found = {one.id: {fault.rule for fault in player.play(operation, BROKEN, one) or []} for one in full}
    assert {one: rules for one, rules in found.items() if rules} == {one: {rule} for one in where if one.startswith("full")}


@the_tools
def test_a_right_operation_is_found_right(player):
    assert found_in(player, "is right") == {}


@the_tools
def test_half_a_file_is_found_though_nothing_dies_between_two_events(player):
    """At its only event nothing is written yet, and after it all is."""
    found = found_in(player, "writes in place")
    assert "killed/1" not in found
    assert "killed/2" not in found
    assert found["killed/1+half"] == {"R1"}


@the_tools
def test_half_a_line_is_found_in_a_note_that_was_replaced_before(player):
    assert found_in(player, "adds in place", ("killed",)) == {"killed/4+half": {"R1"}}


@the_tools
def test_a_text_in_between_is_neither_old_nor_new_unless_the_operation_names_it(player):
    between = "remove vault/.erudition/.write-broken.erudition.tmp#1"
    assert found_at(player, "writes in two steps", between) == {"vault/01-Projects/Garden/Garden.md": "R1"}
    assert found_at(player, "writes in two steps, and says so", between) == {}


@the_tools
@pytest.mark.skipif(SYSTEM == "Windows", reason="Windows knows no rights of others in a file's mode")
@pytest.mark.parametrize("name", ["readable for a moment", "readable for a moment, by its number"])
def test_rights_that_are_wrong_for_a_moment_are_found_at_that_moment(player, name):
    """A change of rights is a moment too, so what was asked for is asked for before it and after it."""
    operation = moments.named(name, BROKEN)
    assert [(fault.rule, fault.file) for fault in player.undisturbed(operation, BROKEN).faults] == [("asked", "others can read the secret")]
    killed = [one for one in player.moments(operation, BROKEN)[0] if one.way == "killed" and not one.more]
    found = {one.event: {fault.rule for fault in player.play(operation, BROKEN, one) or []} for one in killed}
    assert {event for event, rules in found.items() if rules} == {"chmod home/secret.json#1"}
    assert {rule for rules in found.values() for rule in rules} == {"asked"}


@the_tools
def test_a_file_that_is_held_while_it_is_read_is_no_empty_one(player):
    """Held to the end it can't be written either, and nothing is lost. So it is played free again too, once its reader gave up."""
    assert found_in(player, "takes held for empty", ("held",)) == {"held/r1+read": {"R4"}}
    assert found_in(player, "says that it is held", ("held",)) == {}


@the_tools
def test_a_file_is_held_at_each_reading_and_not_at_the_first_alone(player):
    """Who checks first, and refuses, never comes to the second one while the first is held."""
    assert found_in(player, "takes held for empty later", ("held",)) == {"held/r2+read": {"R4"}}


@the_tools
def test_what_it_writes_is_held_while_it_is_read_though_nobody_names_it(player):
    settings = "home/.claude/settings.json"
    assert found_at(player, "takes held settings for none", f"read {settings}#1", "held", "read") == {settings: "R4"}


@the_tools
def test_a_lock_that_a_process_keeps_which_goes_on_is_found(player):
    """Each step here is a process that ends, so the next one takes over what the server would still have."""
    assert found_in(player, "keeps its lock while it lives", ("full",)) == {"full/1": {"R5"}, "full/2": {"R5"}}
    assert found_in(player, "keeps its lock while it lives, and says so", ("full",)) == {}


@the_tools
def test_a_lock_that_stays_and_stops_nobody_is_no_fault(player):
    """The vault went while it was given back, and the next one takes it over. So nobody has to name it in `apart`, which would
    hide a lock that its process keeps."""
    assert found_in(player, "keeps its lock while it lives", ("moved",)) == {}


@the_tools
def test_what_an_interruption_took_away_isnt_put_back_by_ready(player):
    """Or a lost file would be there again before anybody looks."""
    settings = "home/.claude/settings.json"
    found = found_at(player, "takes the settings away first", "rename to home/.claude/settings.json#1")
    assert found["ready"] == "crash"
    assert found_at(player, "takes the settings away first, and names them", "rename to home/.claude/settings.json#1")[settings] == "R1"


def test_a_tool_may_have_an_argument_called_name():
    """As `save_memory` has."""
    assert callable(moments.tool("save_memory", name="pond", content="By the wall."))


@the_tools
def test_what_is_there_before_the_first_moment_was_there_before(player):
    """Also when `ready` made it, in the process that is interrupted then."""
    assert found_in(player, "adds a setting", ("killed",)) == {}


@the_tools
def test_half_a_file_is_found_where_the_one_before_was_renamed_away(player):
    settings = "home/.claude/settings.json"
    assert found_at(player, "lays the settings aside", f"open {settings}#1", "killed", "half") == {settings: "R4"}


@the_tools
@pytest.mark.skipif(SYSTEM == "Windows", reason="Windows knows no rights of others in a file's mode")
def test_rights_that_differ_in_the_end_are_found_though_nobody_asks(player):
    found = found_in(player, "leaves it readable", ("killed",))
    assert found == {"killed/2": {"R4"}, "killed/1+half": {"R4"}}


@the_tools
def test_what_follows_has_to_end_well(player):
    found = player.undisturbed(moments.named("what follows ends with 1", BROKEN), BROKEN).faults
    assert [(fault.rule, fault.file) for fault in found] == [("crash", "then")]
    assert player.undisturbed(moments.named("what follows ends with 1, and it says so", BROKEN), BROKEN).faults == []


@the_tools
def test_nothing_goes_on_in_a_page_s_server_but_what_was_asked_for(player):
    assert player.undisturbed(moments.named("asks the page", BROKEN), BROKEN).faults == []


def test_a_page_s_answer_is_known_by_its_body():
    """It says 200 also when it did nothing."""
    world = moments.named("is right", BROKEN).world
    for nothing in (r"^200", r"200", r"^2\d\d ", r"."):
        with pytest.raises(ValueError, match="body"):
            Operation("a switch", world, moments.page("/api/x", {}), (nothing,), is_there=lambda stage: True)
    Operation("a switch", world, moments.page("/api/x", {}), (r'^200.*"on": true',), is_there=lambda stage: True)


@the_tools
def test_what_is_held_while_it_is_read_are_eruditions_own_files_and_the_notes_it_touches(player):
    """Not each note that a look over the whole vault reads."""
    operation = moments.named("reads all there is", BROKEN)
    read = [one for one in player.moments(operation, BROKEN)[0] if one.is_read]
    files = sorted(["home/.config/erudition/erudition.toml", "vault/System/access.lock", "vault/System/machines.toml", "vault/System/note-interface.toml",
                    "vault/.erudition/.gitignore", "vault/.erudition/ids.json", "vault/01-Projects/Garden/Garden.md", "vault/Memory/MEMORY.md"])
    for more in ("", "read"):
        assert sorted(one.event for one in read if one.more == more) == [f"read {file}#{nth}" for file in files for nth in (1, 2)]
    assert len({one.id for one in read}) == 4 * len(files)


@the_tools
def test_the_first_operation_of_a_world_reads_what_the_second_one_reads(tmp_path):
    """The server keeps the accounts' lock for as long as its file is the same one, and each world is laid once more for the second."""
    first, second = Player(tmp_path / "first"), Player(tmp_path / "second")
    by_it = moments.named("by the second account", BROKEN)
    try:
        second.undisturbed(moments.named("tells the account in its answer", BROKEN), BROKEN)
        assert first.undisturbed(by_it, BROKEN).reads == second.undisturbed(by_it, BROKEN).reads == ["vault/System/access.lock#1", "vault/01-Projects/Tundra/Herd.md#1"]
    finally:
        first.end()
        second.end()


@the_tools
def test_programs_that_it_starts_behind_it_are_played_whoever_starts_them(player):
    """By the operation, and by the same again after a kill. Between two starts no file changes, and it is a moment."""
    operation = moments.named("starts programs", BROKEN)
    daily = next(text for rel, text in player.undisturbed(operation, BROKEN).final.notes.items() if "## Log" in text and "Dug" in text)
    assert "Dug the bed and the pond" in daily
    killed = [one.event for one in player.moments(operation, BROKEN)[0] if one.way == "killed" and not one.more]
    assert "open vault/.erudition/digest.log#2" in killed and killed[-1] == "the end" and killed.count("the end") == 1
    found = {event: found_at(player, operation.name, event) for event in killed}
    assert found == {event: {} for event in killed}


@the_tools
def test_what_falls_over_afterwards_is_red_and_no_answer(player):
    found = found_in(player, "the next one falls over", ("killed",))
    assert set().union(*found.values()) == {"crash"}
    assert found_at(player, "the next one falls over", "the end", way="killed") == {}
    assert {"killed/3", "killed/5"} <= set(found) and "killed/1" not in found


@the_tools
@pytest.mark.parametrize("name", ["a hook falls over", "a tool falls over"])
def test_an_exception_that_falls_out_is_no_answer(player, name):
    """The server tells an agent of a slip as of any other error, so `tool` takes it for a crash by what caused it."""
    with pytest.raises(AssertionError, match="gave no answer(?s:.*)KeyError: 'sessions'"):
        player.undisturbed(moments.named(name, BROKEN), BROKEN)


def test_an_operation_that_nobody_can_hold_to_its_answer_is_refused():
    with pytest.raises(ValueError, match="is_there"):
        Operation("sets a setting", moments.named("is right", BROKEN).world, lambda stage: "Written", (r"^Written",))


@the_tools
def test_an_operation_whose_notes_stay_as_they_were_is_refused_too(player):
    with pytest.raises(AssertionError, match="is_there"):
        player.undisturbed(moments.named("says it changes a note", BROKEN), BROKEN)


def test_the_views_are_where_the_vault_has_them(tmp_path):
    stage = moments.Stage(tmp_path)
    assert moments.views_of(stage) == ("vault/CURRENT.md", "vault/Dashboard.md", "vault/System/Installed.md")
    stage.write("vault/System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    stage.write("vault/System/note-interface.toml", '[render]\ncurrent = "Memory/Now.md"\n')
    assert moments.views_of(stage) == ("vault/Memory/Now.md", "vault/Dashboard.md", "vault/System/Installed.md")


@the_tools
@pytest.mark.skipif(not moments.FORKS, reason="Windows has no largest size for a process's files")
@pytest.mark.parametrize(("name", "way", "said"), [("starts a git", "full/2", "File too large"), ("opens a database", "full/1", "disk I/O error")])
def test_git_and_a_database_fail_by_themselves_on_a_full_disk(player, name, way, said):
    operation = moments.named(name, BROKEN)
    moment = next(one for one in player.moments(operation, BROKEN)[0] if one.id == way)
    assert player.play(operation, BROKEN, moment) == []
    assert said in player.answered


@the_tools
def test_a_git_that_is_ended_leaves_its_lock(player):
    """On each system, so a cut git is the real one and not a program in front of it, and `KNOWN` may say so of all three."""
    operation = moments.named("holds git's lock", BROKEN)
    moment = next(one for one in player.moments(operation, BROKEN)[0] if one.more == "50%")
    assert moment.event == "start git update-index#1"
    assert "vault/.git/index.lock" in {fault.file for fault in player.play(operation, BROKEN, moment) or []}


@the_tools
def test_every_lock_of_gits_is_looked_for(player):
    """Also one for a branch, in a folder of its own, and one that was there for longer than the eleven minutes."""
    assert found_at(player, "leaves git's locks", "the end") == {}
    found = found_at(player, "leaves git's locks", "remove vault/.erudition/*")
    assert found == dict.fromkeys(("vault/.git/config.lock", "vault/.git/packed-refs.lock", "vault/.git/refs/remotes/origin/main.lock"), "R5")


@pytest.mark.parametrize("argv", [
    ["git", "add", "-A"], [r"C:\Program Files\Git\cmd\git.EXE", "-C", "D:\\t\\with a blank\\", "commit", "-m", 'He said "a loaf" \\', ""]], ids=["plain", "with blanks and quotes"])
def test_a_start_is_read_as_windows_tells_it(argv):
    """There the audit event has no program, and the arguments as the one line that Python made of them."""
    assert moments.argv_of(None, subprocess.list2cmdline(argv)) == argv
    assert moments.argv_of("git", argv) == argv
    assert moments.name_of_program(argv) == "git"


@the_tools
def test_an_operation_without_a_file_event_is_ended_before_its_answer(player):
    operation = moments.named("writes nothing", BROKEN)
    assert [one.id for one in player.moments(operation, BROKEN)[0]] == ["killed/1"]
    assert found_in(player, "writes nothing") == {}


@the_tools
@pytest.mark.parametrize("name", ["by the page", "by the second account"])
def test_the_page_and_the_second_account_are_played_too(player, name):
    """One moment of each way in the middle, where the note is there and its index isn't."""
    operation = moments.named(name, BROKEN)
    assert player.undisturbed(operation, BROKEN).faults == []
    played = player.moments(operation, BROKEN)[0]
    of_ways = [[one for one in played if one.way == way] for way in WAYS]
    assert {one.id: player.play(operation, BROKEN, one) or [] for way in of_ways for one in way[len(way) // 2:][:1]} == {way[len(way) // 2].id: [] for way in of_ways}


@the_tools
def test_the_page_is_played_in_a_tailnet_of_its_own(player):
    """A page that asks Tailscale gets the tests' stand-in by `way`, and this machine's own is never asked."""
    operation = moments.named("the switch of the page", BROKEN)
    assert player.undisturbed(operation, BROKEN).faults == []
    assert found_at(player, operation.name, "the end") == {}


@the_tools
def test_events_that_come_in_another_order_are_found_by_their_name(player):
    assert found_in(player, "by threads", ("killed", "held")) == {}


@the_tools
def test_what_hangs_is_ended_and_told(player, monkeypatch):
    monkeypatch.setattr(moments, "HANGS", 1.0)
    with pytest.raises(AssertionError, match="ended after 1 seconds"):
        player.undisturbed(moments.named("hangs", BROKEN), BROKEN)


@pytest.mark.skipif(not moments.FORKS, reason="platform: only a copy is waited for so")
def test_an_answer_that_comes_as_the_step_ends_is_heard(monkeypatch):
    """The step answers and ends after its pipe was looked at, and before it is asked whether it ended."""
    (told, tells), (said, says) = os.pipe(), os.pipe()
    step = subprocess.Popen([sys.executable, "-c", f"""import os; os.write({tells}, b'{{"answer": "Written"}}\\n')"""], pass_fds=[tells], start_new_session=True)
    os.close(tells)
    os.close(says)
    looked = select.select

    def looks_too_early(*asked):
        monkeypatch.setattr(select, "select", looked)
        ended = os.waitpid(step.pid, 0)
        monkeypatch.setattr(os, "waitpid", lambda *_: ended)
        return [], [], []
    monkeypatch.setattr(select, "select", looks_too_early)
    assert moments._waited_for(step.pid, told, said, 20.0, moments.MOST_HELD)["told"] == [{"answer": "Written"}]
    step.returncode = 0


@the_tools
@pytest.mark.skipif(SYSTEM == "Windows", reason="only where somebody works beside the tests is a process's size looked at")
def test_what_grows_without_end_is_ended_and_told(player, monkeypatch):
    monkeypatch.setattr(moments, "HANGS", 5.0)
    monkeypatch.setattr(moments, "MOST_HELD", 200_000_000)
    with pytest.raises(AssertionError, match="ended when it held more than 200 MB"):
        player.undisturbed(moments.named("grows", BROKEN), BROKEN)


@the_tools
@pytest.mark.skipif(SYSTEM == "Windows", reason="Windows has no such limit")
def test_what_nobody_watches_any_more_ends_by_itself(player, monkeypatch):
    """The system ends it at its processor time. Were it the one that waits for it, the message would say after how long."""
    monkeypatch.setattr(moments, "MOST_WORK", 1)
    with pytest.raises(AssertionError, match="gave no answer though nobody interrupted it:"):
        player.undisturbed(moments.named("spins", BROKEN), BROKEN)


@the_tools
@pytest.mark.skipif(not moments.FORKS, reason="platform: a process of its own doesn't show on Windows what it left behind")
@pytest.mark.parametrize("name", ["outlives", "outlives in silence"])
def test_what_goes_on_for_ever_is_ended_and_told(player, monkeypatch, name):
    monkeypatch.setattr(moments, "HANGS", 1.0)
    began = time.monotonic()
    found = player.undisturbed(moments.named(name, BROKEN), BROKEN).faults
    assert time.monotonic() - began >= 1, "it has its time to end"
    assert [fault.rule for fault in found] == ["hangs"]
    assert "went on for 1 seconds" in found[0].told


@the_tools
@pytest.mark.skipif(not moments.FORKS, reason="platform: a process of its own doesn't show on Windows what it left behind")
def test_what_ends_a_little_after_the_answer_doesnt_hang(player):
    assert player.undisturbed(moments.named("ends a little later", BROKEN), BROKEN).faults == []


@the_tools
def test_a_play_writes_nowhere_but_in_its_own_folder(player):
    found = player.undisturbed(moments.named("writes outside", BROKEN), BROKEN).faults
    assert "outside" in {fault.rule for fault in found}
    assert not (player.base / "outside.txt").exists()


@the_tools
def test_what_cant_differ_is_played_once_and_counted(player):
    """Its second event is a rename onto nothing: no file to hold, and no byte after it."""
    played, left_out = player.moments(moments.named("is right", BROKEN), BROKEN)
    of_way = {way: [one.number for one in played if one.way == way] for way in WAYS}
    assert of_way["killed"] == [1, 2, 3, 4]
    assert of_way["moved"] == [1, 2, 3]
    assert set(of_way["held"]) == {2}
    assert of_way["full"] == [1]
    assert left_out == {"killed": 0, "held": 2, "full": 2}


# --- what differs by chance between two runs -----------------------------------------------------------------------------------

TIME_IN_IT = ("1712345678", "1712345678901", "1712345678901234567")
"""Seconds, thousandths and billionths since 1970, as they can stand in the digits of anything random."""
LETTERS = "abcdefghijklmnopqrstuvwxyz"


def of_length(length: int, *parts: str, filled: str = "c4fe") -> str:
    text = "".join(parts)
    return text + (filled * length)[:length - len(text)]


RANDOM = {
    "a hash": (64, "fedcba98" * 8, [of_length(64, "ab", time, "d") for time in TIME_IN_IT] + [of_length(64, time, "a") for time in TIME_IN_IT] + ["1712345678" * 6 + "1712"]),
    "a commit": (40, "fedcba98" * 5, [of_length(40, "a", TIME_IN_IT[0], "b"), "1712345678" * 4]),
    "token_hex(16)": (32, "fedcba98" * 4, [of_length(32, TIME_IN_IT[1], "f"), "17123456789012345678901234567890"]),
    "token_hex(8)": (16, "fedcba9876543210", ["1712345678abcdef", "a1712345678bcdef", "abcdef1712345678", "1712345678901234"]),
    "token_urlsafe(32)": (43, "Zq_x-" * 8 + "Zqx", [of_length(43, "Zq-", TIME_IN_IT[0], "_Q", filled="Xy-_"), of_length(43, "Z", "0123456789abcdef0123", "Q", filled="Xy"),
                                                   of_length(43, LETTERS), of_length(43, "fedcba9876543210"), of_length(43, TIME_IN_IT[0], "Zq-12345678")]),
    "token_urlsafe(16)": (22, "Zq_x-Zq_x-Zq_x-Zq_x-Zq", [of_length(22, "Zq_", TIME_IN_IT[0]), of_length(22, "0123456789abcdef"), LETTERS[:22], of_length(22, "Z-12345678-")]),
}
"""By kind: its length, one that no mask for times could go wrong on, and those that are chosen against one."""
PLACES = ('"hash": "{}",', "secret={}; Path=/", "({})")


@pytest.mark.parametrize("kind", RANDOM)
def test_what_is_random_is_masked_whole_whatever_digits_it_holds(kind):
    length, easy, chosen_against = RANDOM[kind]
    assert {len(one) for one in (easy, *chosen_against)} == {length}
    for place in (*PLACES, *(() if "urlsafe" in kind else ("left-{}.json",))):
        masked = moments.plain(place.format(easy))
        assert easy not in masked and "<" in masked
        assert {moments.plain(place.format(one)) for one in chosen_against} == {masked}


def test_ten_thousand_random_values_of_each_kind_are_masked_alike():
    """Made as `secrets` makes them, from a seed."""
    made = random.Random(20270102)
    for bytes_, encoded in ((8, bytes.hex), (16, bytes.hex), (32, bytes.hex), (16, _urlsafe), (32, _urlsafe)):
        assert len({moments.plain(f'"{encoded(made.randbytes(bytes_))}"') for _ in range(10_000)}) == 1, (bytes_, encoded)
    assert len({moments.plain(f".settings.json-{made.randbytes(4).hex()}.new") for _ in range(10_000)}) == 1


def _urlsafe(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


BY_CHANCE = {
    "door.py": (".ui-98701.tmp", ".ui-412.tmp", ".ui-*.tmp"),
    "bootstrap.py, upgrade.py": (".settings.json.98701.tmp", ".settings.json.412.tmp", ".settings.json.*.tmp"),
    "sessions.py": ("summary.98701-6130249728.tmp", "summary.412-8345092.tmp", "summary.*.tmp"),
    "versions.py, installsteps.py": (".erudition.exe-1a2b3c4d.new", ".erudition.exe-17123456.new", ".erudition.exe-*.new"),
    "versions.py, on its way out": (".erudition.exe-1a2b3c4d.old", ".erudition.exe-17123456.old", ".erudition.exe-*.old"),
    "versions.py, a folder": (".new-0.23.0-1a2b3c4d/bin/erudition", ".new-0.23.0-17123456/bin/erudition", ".new-0.23.0-*/bin/erudition"),
    "versions.py, a wheel": (".new-0.23.0-1a2b3c4d.wheel", ".new-0.23.0-17123456.wheel", ".new-0.23.0-*.wheel"),
    "a backup": ("settings.json.bak-20270102-122923", "settings.json.bak-20270103-001500", "settings.json.bak-*"),
    "a skill laid aside": ("skills/.bak/tdd-20270102-122923/SKILL.md", "skills/.bak/tdd-20270103-001500/SKILL.md", "skills/.bak/tdd-*/SKILL.md"),
    "dailynote.py": (f".write-{'c4fe' * 8}.erudition.tmp", f".write-{'17123456' * 4}.erudition.tmp", ".write-*.erudition.tmp"),
    "catchup.py": ("wish-c4fec4fec4fec4fe", "wish-1712345678901234", "wish-*"),
    "a capture": ("2027-01-02 1229 Seeds.md", "2027-01-02 1230 Seeds.md", "2027-01-02 <minute> Seeds.md"),
}
"""What Erudition names by a process, a throw of the dice or the time, as two runs of it do, and what both become."""


@pytest.mark.parametrize("place", BY_CHANCE)
def test_a_name_by_chance_is_the_same_in_each_run(place):
    one, other, neutral = BY_CHANCE[place]
    assert moments.plain_name(f"home/{one}") == moments.plain_name(f"home/{other}") == f"home/{neutral}"


def test_what_a_name_says_stays():
    for name in ("vault/Daily/2027-01/2027-01-02.md", f"home/.claude/projects/garden/{'17123456-1712-4123-8123-171234567890'}.jsonl", "versions/0.23.0/bin/erudition", "vault/log.2027.tmp.md"):
        assert moments.plain_name(name) == name


@the_tools
def test_files_named_by_chance_differ_in_no_play(player):
    """A temp file by the process's number, and a copy of what was there by the time, which stays also when nobody interrupts."""
    assert found_in(player, "names by chance", ("killed", "full")) == {}


@the_tools
def test_a_moment_that_never_comes_is_red_though_its_events_come_in_another_order(player):
    """By names that no mask knows, so the play would be one that nobody interrupted."""
    assert "order" in found_at(player, "by names that nobody knows", "open vault/.erudition/?[0-9]*").values()


@the_tools
def test_a_new_file_that_stays_is_found_after_its_hour(player):
    assert found_at(player, "leaves a new file", "rename to *") == {"home/.claude/.settings.json-*.new": "R5"}


def test_an_id_that_says_which_is_never_masked_by_half():
    """A line's `^id` and a session's id come of what they stand for, so the same one is there in both runs, and another one is another."""
    for one, other in (("^a1712345678b", "^a1712345679b"), ("^171234567890", "^171234567891"), ("17123456-1712-4123-8123-171234567890", "17123456-1712-4123-8123-171234567891")):
        assert moments.plain(f"- Dug the bed (auto:session) {one}") == f"- Dug the bed (auto:session) {one}"
        assert moments.plain(one) != moments.plain(other)


@pytest.mark.parametrize("time", [*TIME_IN_IT[:2], "1712345678.25", "2027-01-02T04:18:12Z", "2027-01-02T04:18:12.123+00:00", "2027-01-02 04:18", "04:18"])
def test_a_time_by_itself_is_masked(time):
    assert moments.plain(f'{{"at": {time}, "n": 12}}') == '{"at": <time>, "n": 12}'


# --- what is known, and which of Erudition's own are played ------------------------------------------------------------------------------------


def chosen(found: list[Moment], which: str) -> list[Moment]:
    """The part of one way's moments that `which` names."""
    if which == "all" or not found:
        return found
    if which == "ends":
        return [one for at, one in enumerate(found) if at in (0, len(found) // 2, len(found) - 1)]
    if third := re.fullmatch(r"third-([012])", which):
        return [one for at, one in enumerate(found) if one.way == "killed" or at % 3 == int(third[1])]
    raise pytest.UsageError(f"--moments is all, third-0, third-1, third-2 or ends, not {which!r}")


def test_three_pull_requests_in_a_row_play_them_all():
    killed = [Moment("killed", at, "") for at in range(7)]
    held = [Moment("held", at, "") for at in range(7)]
    assert all(chosen(killed, f"third-{n}") == killed for n in range(3))
    parts = [chosen(held, f"third-{n}") for n in range(3)]
    assert sorted(one for part in parts for one in part) == held
    assert [one.number for one in chosen(held, "ends")] == [0, 3, 6]


def is_known(entry: Known, operation: str, moment: Moment, fault: Fault, faults: list[Fault]) -> bool:
    """`faults` is all that the play found."""
    return (entry.operation, entry.way, entry.rule) == (operation, moment.way, fault.rule) and SYSTEM in entry.systems \
        and entry.cut is moment.is_cut and fnmatchcase(moment.event, entry.event) and fnmatchcase(fault.file, entry.file) \
        and (not entry.line or bool(fault.lines) and all(re.search(entry.line, line) for line in fault.lines)) \
        and (not entry.beside or any(fnmatchcase(one.file, entry.beside) for one in faults))


def shows(entry: Known, operation: str, moment: Moment, faults: list[Fault] | None) -> bool:
    return any(is_known(entry, operation, moment, fault, faults or []) for fault in faults or [])


def no_longer(known: list[Known], operation: str, way: str, there: list[Moment], found: Mapping[Moment, list[Fault] | None]) -> list[Known]:
    """The entries that no moment showed, in a run that played every moment of the way. `found` has None for one that the
    system refused, which says nothing of an entry for it."""
    gone = []
    for entry in known:
        if (entry.operation, entry.way) != (operation, way) or SYSTEM not in entry.systems or entry.cut or not set(there) <= set(found):
            continue
        refused = any(found[one] is None and fnmatchcase(one.event, entry.event) for one in there)
        if not refused and not any(shows(entry, operation, one, found[one]) for one in there):
            gone.append(entry)
    return gone


def how_often(known: list[Known], operation: str, way: str, found: Mapping[Moment, list[Fault] | None]) -> list[dict[str, object]]:
    """For the log: in how many of the plays that an entry for cut gits is about it was seen."""
    lines: list[dict[str, object]] = []
    for entry in known:
        if entry.cut and (entry.operation, entry.way) == (operation, way) and SYSTEM in entry.systems:
            its = [one for one in found if one.is_cut and fnmatchcase(one.event, entry.event)]
            lines.append({"operation": operation, "known": f"{way} {entry.rule} {entry.file} at {entry.event!r} ({entry.cured_by})",
                          "seen": sum(shows(entry, operation, one, found[one]) for one in its), "of": len(its)})
    return lines


LOCK = "vault/.git/index.lock"


def known(event: str, file: str = "a", **more: object) -> Known:
    return Known("x", "killed", "R4", event, file, "ticket 05", **more)  # type: ignore[arg-type]


def test_an_entry_covers_only_the_file_and_the_kind_of_play_that_it_names():
    """A Stop that loses a commit when it is killed before its push was green once, by the entry for a git that is cut."""
    plain, cut = Moment("killed", 1, "start git push#1"), Moment("killed", 1, "start git push#1", "50%")
    fault, lock = Fault("R4", "the remote", ""), Fault("R5", LOCK, "")
    assert is_known(known("start git *", "the remote"), "x", plain, fault, [fault])
    assert not is_known(known("start git *", "git status"), "x", plain, fault, [fault])
    assert not is_known(known("start git *", "the remote"), "x", cut, fault, [fault])
    assert not is_known(known("start git *", "the remote", cut=True), "x", plain, fault, [fault])
    assert is_known(known("start git *", "the remote", cut=True), "x", cut, fault, [fault])
    beside = known("start git *", "the remote", cut=True, beside=LOCK)
    assert not is_known(beside, "x", cut, fault, [fault]), "without git's lock it is another fault"
    assert is_known(beside, "x", cut, fault, [fault, lock])
    any_lock = known("start git *", "the remote", cut=True, beside="vault/.git/*.lock")
    assert is_known(any_lock, "x", cut, fault, [fault, Fault("R5", "vault/.git/refs/heads/main.lock", "")])
    assert not is_known(any_lock, "x", cut, fault, [fault, Fault("R5", "vault/.erudition/sync.lock", "")])


def test_an_entry_names_its_file():
    for none in ("", "*"):
        with pytest.raises(ValueError, match="names no file"):
            known("open *", none)


def test_an_entry_covers_only_the_lines_that_it_names():
    """A Log line that stands there twice, in a play that also lost a goal: the goal is another fault, wherever in the note it stood."""
    daily, plain = "vault/Daily/2027-01/2027-01-02.md", Moment("killed", 1, "the end")
    entry = known("the end", daily, line=r"^\+ - \[\[Garden\]\] Pruned")
    twice, lost, other = "+ - [[Garden]] Pruned the apple tree", "- - Pick the marmalade oranges", "+ - [[Garden]] Planted"
    for lines, fits in (((twice,), True), ((twice, twice), True), ((lost, twice), False), ((twice, lost), False), ((other,), False), ((), False)):
        fault = Fault("R4", daily, "", lines)
        assert is_known(entry, "x", plain, fault, [fault]) is fits, lines


@pytest.mark.parametrize("file", ["vault/Daily/*", "vault/.erudition/digest-state.json", "home/.claude/settings.json", "vault/*"])
def test_an_entry_for_what_a_file_holds_names_the_line(file):
    for all_lines in (".", "^", r"^[-+] ", r"^\+ ", r"^- .*"):
        with pytest.raises(ValueError, match="fits any line"):
            known("the end", file, line=all_lines)
    with pytest.raises(ValueError, match="names no line"):
        known("the end", file)
    for of_itself in ("vault/.git/*.lock", "vault/.erudition/log.lock", "vault/.erudition/.write-*.erudition.tmp", "git status", "the remote"):
        known("the end", of_itself)


def test_every_line_that_differs_is_told():
    assert moments.lines_that_differ("a\nb\nc\nd", "a\nc\nx\nd\nd") == ("- b", "+ x", "+ d")
    assert moments.lines_that_differ(None, "a\nb") == ("+ a", "+ b") and moments.lines_that_differ("a", "a") == ()


def test_a_known_fault_that_is_gone_is_told_once_all_its_moments_were_played():
    there = [Moment("killed", 1, "open a#1"), Moment("killed", 2, "open b#1")]
    fault, entry = Fault("R4", "a", ""), known("open *")
    assert no_longer([entry], "x", "killed", there, {there[0]: [], there[1]: [fault]}) == []
    assert no_longer([entry], "x", "killed", there, {there[0]: [], there[1]: []}) == [entry]
    assert no_longer([entry], "x", "killed", there, {there[0]: []}) == []
    moved_on = known("remove *")
    assert no_longer([moved_on], "x", "killed", there, {one: [fault] for one in there}) == [moved_on]
    assert no_longer([moved_on], "x", "killed", there, {there[0]: []}) == [], "only a run that played every moment judges"
    other = tuple(system for system in moments.SYSTEMS if system != SYSTEM)
    assert no_longer([known("open *", systems=other)], "x", "killed", there, {one: [] for one in there}) == []


def test_an_entry_for_cut_gits_is_never_called_gone_and_the_log_says_how_often_it_was_seen():
    """How far a git comes differs each time, so one that no play of a whole day showed is for a reader of the log."""
    there = [Moment("killed", 1, "start git add#1", more) for more in ("", "25%", "50%", "75%")]
    fault, entry = Fault("R4", "a", ""), known("start git *", cut=True)
    found = {there[0]: [fault], there[1]: [], there[2]: [fault], there[3]: [fault]}
    assert no_longer([entry], "x", "killed", there, {one: [] for one in there}) == []
    assert how_often([entry, known("start git *")], "x", "killed", found) == [
        {"operation": "x", "known": "killed R4 a at 'start git *' (ticket 05)", "seen": 2, "of": 3}]


# --- what Erudition's own write ------------------------------------------------------------------------------------------------


def seen_by(player: Player, operation: Operation, module: str) -> set[str]:
    """The functions of `erudition/` that wrote when nobody interrupted it. Each event that writes has one that R12 sees."""
    found: set[str] = set()
    for event in player.undisturbed(operation, module).events:
        here = set(event.places) & writers.of_erudition().keys()
        assert here or event.label.startswith("start ") and not event.writes, f"{event.label}: R12 takes none of {event.places} for one that writes"
        found |= here
    return found


@the_tools
def test_what_an_operation_writes_is_on_its_list(player):
    """In the ordinary run for the cheapest one, and wherever the moments are played for each."""
    operation = moments.named("append a Log line", "operations.notes")
    assert seen_by(player, operation, "operations.notes") == writers.seen_by(operation.name, "notes", SYSTEM)


# --- Erudition's own ------------------------------------------------------------------------------------------------------------


def pytest_generate_tests(metafunc):
    if metafunc.function is not test_every_moment:
        return
    option = metafunc.config.getoption
    one = option("--moment")
    found = []
    for module, operation in moments.all_operations():
        for way in WAYS if option("--moments") or one else ():
            if not one or one.startswith(f"{operation.name}/{way}"):
                found.append(pytest.param(module, operation, way, id=f"{operation.name}/{way}", marks=pytest.mark.xdist_group(operation.name)))
        if option("--write-seen") and not option("--moments") and not one:
            found.append(pytest.param(module, operation, "seen", id=f"{operation.name}/seen", marks=pytest.mark.xdist_group("the lists")))
    if one and not found:
        raise pytest.UsageError(f"no operation is named as in {one!r}")
    metafunc.parametrize(("module", "operation", "way"), found)


def test_every_moment(player, request, module, operation, way):
    option = request.config.getoption
    area = module.rpartition(".")[2]
    undisturbed = player.undisturbed(operation, module)
    seen = seen_by(player, operation, module)
    if option("--write-seen"):
        writers.write_seen(operation.name, area, SYSTEM, seen)
    if way == "seen":
        return
    entries = [] if option("--moment") else [entry for entry in moments.all_known() if entry.operation == operation.name]
    nobody = Moment(NOBODY, 0, "")
    red = [] if option("--moment") else [
        told(operation, nobody, fault) for fault in undisturbed.faults if not any(is_known(entry, operation.name, nobody, fault, undisturbed.faults) for entry in entries)]
    if (listed := writers.seen_by(operation.name, area, SYSTEM)) != seen and way == "killed":
        red.append(f"{operation.name} wrote by other functions than tests/operations/{area}.seen says: new {sorted(seen - listed)}, gone {sorted(listed - seen)}. "
                   "Write the list again with `pytest tests/test_moments.py --write-seen`")
    every, left_out = player.moments(operation, module)
    there = [one for one in every if one.way.partition(" ")[0] == way]
    to_play = [one for one in there if f"{operation.name}/{one.id}" == option("--moment")] if option("--moment") else chosen(there, option("--moments"))
    if option("--moment") and not to_play:
        pytest.fail(f"{operation.name} has no such moment; its moments: {', '.join(one.id for one in there)}")
    found: dict[Moment, list[Fault] | None] = {}
    for one in to_play:
        begun = time.monotonic()
        faults = player.play(operation, module, one)
        took = time.monotonic() - begun
        new = [fault for fault in faults or [] if not any(is_known(entry, operation.name, one, fault, faults or []) for entry in entries)]
        red += [told(operation, one, fault) for fault in new]
        found[one] = faults
        written(option("--moments-log"), {"operation": operation.name, "moment": one.id, "event": one.event, "took": round(took, 3), "refused": faults is None,
                                          "found": sorted({f"{fault.rule} {fault.file}" for fault in faults or []}), "new": len(new)})
    for name in sorted({one.way for one in there}):
        red += [f"KNOWN says that {operation.name}/{name} breaks {entry.rule} by {entry.file} at {entry.event!r} ({entry.cured_by}), and it doesn't any more: take the entry out"
                for entry in no_longer(entries, operation.name, name, there, found)]
        for line in how_often(entries, operation.name, name, found):
            written(option("--moments-log"), line)
    written(option("--moments-log"), {"operation": operation.name, "way": way, "moments": len(there), "played": len(to_play), "left out": left_out.get(way, 0)})
    print(f"{operation.name}/{way}: {len(to_play)} of {len(there)} moments played, {left_out.get(way, 0)} left out since they can't differ")
    assert not red, "\n\n" + "\n\n".join(red)


def told(operation: Operation, moment: Moment, fault: Fault) -> str:
    """A red play: what it was, the rule, what differs, and how to play it again."""
    name = f"{operation.name}/{moment.id}"
    again = f'\n   again: uv run pytest tests/test_moments.py --moment "{name}"' if moment.way != NOBODY else ""
    return f"{name}, just before: {moment.event or 'nothing interrupted it'}\n   {fault.rule}: {fault.told}{again}"


def written(log: str | None, what: dict[str, object]) -> None:
    if log:
        with open(log, "a", encoding="utf-8") as file:
            file.write(json.dumps(what) + "\n")
