"""The second entrance of the page's server (v22/01): its switch, the pairings
of other machines, and what one machine's server asks another's. Tailscale is
`ui_world`'s stand-in, and between two servers stands its relay, which adds and
removes headers as the real one did (specs/v22/evidence/connection.md): that
the real one still does is seen by the ticket's check 14 alone."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import errno
import itertools
import json
import os
import re
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

import ui_world
from erudition import dailynote, door, tailscale
from test_ui_server import _own_doors

SECRET = "s" * 43


@pytest.fixture
def book(tmp_path):
    return door.Book(tmp_path / ".erudition/ui-machines.json")


def on_disk(book: door.Book) -> dict:
    return json.loads(book.path.read_text(encoding="utf-8"))


# --- the file of the switch and the pairings --------------------------------------------


def test_until_it_is_turned_on_there_is_no_file_and_it_is_off(book):
    assert book.now() == door.Switch() and not book.now().on and not book.path.exists()


def test_what_the_file_says_is_read_by_the_next_server(book):
    pairing = door.Pairing("desk-pc", door.hash_of(SECRET), dt.date(2026, 3, 1), dt.date(2026, 3, 9))
    said = door.Switch(True, 21712, "my-laptop.tail0000.ts.net", (21712,), (pairing,))
    book.change(lambda _: said)
    assert book.now() == said == door.Book(book.path).now()
    assert SECRET not in book.path.read_text(encoding="utf-8")
    if sys.platform != "win32":
        assert book.path.stat().st_mode & 0o777 == 0o600


GOOD = {"on": True, "port": 21712, "name": "my-laptop.tail0000.ts.net", "entries": [21712], "pairings": [
    {"name": "desk-pc", "hash": "a" * 64, "paired": "2026-03-01", "used": "2026-03-09"}]}


def test_a_good_file_is_on(book):
    ui_world.write(book.path.parent, book.path.name, json.dumps(GOOD))
    assert book.now().on and book.now().problem is None


@pytest.mark.parametrize("text", [
    "", "{", "[]", "null", json.dumps(GOOD)[:-20], "[" * 100_000, "\udcff",
    *(json.dumps({**GOOD, **broken}) for broken in (
        {"on": "yes"}, {"on": 1}, {"port": None}, {"port": 443}, {"port": 21800}, {"port": True}, {"name": 3}, {"name": ""}, {"entries": None},
        {"entries": [443]}, {"entries": ["21712"]}, {"pairings": {}}, {"pairings": [3]}, {"pairings": [{"name": "desk-pc"}]},
        *({"pairings": [{**GOOD["pairings"][0], **wrong}]} for wrong in ({"hash": "a"}, {"hash": None}, {"name": ""}, {"name": "a\nb"}, {"used": "soon"}, {"used": None})))),
    json.dumps({name: value for name, value in GOOD.items() if name != "pairings"})])
def test_a_file_that_is_cut_short_or_edited_is_closed_and_says_so(book, text):
    book.path.parent.mkdir(parents=True)
    book.path.write_bytes(text.encode(errors="surrogateescape"))
    found = book.now()
    assert not found.on and found.pairings == () and found.port is None
    assert found.problem == door.BROKEN


def test_the_file_counts_as_it_is_now(book):
    """Removed, or edited by hand, while the server runs."""
    book.change(lambda _: door.Switch(True, 21712, "a.tail0000.ts.net", (21712,)))
    assert book.now().on
    book.path.write_text("{", encoding="utf-8")
    assert not book.now().on and book.now().problem
    book.path.write_text(json.dumps({**GOOD, "on": False}), encoding="utf-8")
    assert not book.now().on and book.now().problem is None and len(book.now().pairings) == 1
    book.path.unlink()
    assert book.now() == door.Switch()


def test_a_file_that_another_program_holds_is_closed_until_it_can_be_read(book, monkeypatch):
    """On Windows. It isn't taken for a broken one: that would forget who is paired."""
    book.change(lambda _: door.Switch(True, 21712, "a.tail0000.ts.net", (21712,)))
    fresh = door.Book(book.path)

    def held(path: Path) -> str:
        raise PermissionError(13, "held")

    with monkeypatch.context() as patched:
        patched.setattr(door, "read_text", held)
        assert not fresh.now().on and fresh.now().problem == door.HELD
        with pytest.raises(PermissionError):
            fresh.change(lambda switch: switch)
    assert fresh.now().on


def test_a_held_file_isnt_taken_for_what_it_said_before(book, monkeypatch):
    """It was turned off since this server last read it, and nobody can tell."""
    book.change(lambda _: door.Switch(True, 21712, "a.tail0000.ts.net", (21712,)))
    assert book.now().on
    door.Book(book.path).change(lambda switch: dataclasses.replace(switch, on=False))

    def held(path: Path) -> str:
        raise PermissionError(13, "held")

    with monkeypatch.context() as patched:
        patched.setattr(door, "read_text", held)
        assert not book.now().on and book.now().problem == door.HELD
    assert not book.now().on and book.now().problem is None


def test_changes_at_once_lose_none(book):
    def pair(n: int) -> None:
        book.change(lambda switch: switch.with_pairing(door.Pairing(f"pc-{n}", f"{n:064x}", dt.date(2026, 3, 1), dt.date(2026, 3, 1))))

    threads = [threading.Thread(target=pair, args=(n,)) for n in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(book.now().pairings) == len(on_disk(book)["pairings"]) == 12


@pytest.mark.parametrize("days, lives", [(0, True), (29, True), (30, False), (400, False), (-1, True), (-2, False)])
def test_a_pairing_ends_30_days_after_its_last_use(days, lives):
    """The day before today is one across midnight; a use that lies further
    ahead is from before the clock was set back."""
    used = dt.date(2026, 3, 1)
    assert door.Pairing("desk-pc", "a" * 64, used, used).lives(used + dt.timedelta(days=days)) is lives


def test_a_visitor_that_is_paired_again_is_there_once():
    day = dt.date(2026, 3, 1)
    switch = door.Switch().with_pairing(door.Pairing("desk-pc", "a" * 64, day, day)).with_pairing(door.Pairing("old-pc", "b" * 64, day, day))
    switch = switch.with_pairing(door.Pairing("desk-pc", "c" * 64, day, day))
    assert sorted((one.name, one.hash[0]) for one in switch.pairings) == [("desk-pc", "c"), ("old-pc", "b")]


# --- the switch ---------------------------------------------------------------------------


class Entrance:
    """The door's listener, without its HTTP. `taken`: the ports that other
    programs hold."""

    def __init__(self, *taken: int):
        self.taken, self.port, self.opened = set(taken), None, []

    def open(self, port: int) -> None:
        self.close()
        if port in self.taken:
            raise OSError(48, "taken")
        self.port = port
        self.opened.append(port)

    def close(self) -> None:
        self.port = None


class World:
    """One machine, whose name is my-laptop: its door, and its Tailscale."""

    def __init__(self, folder: Path):
        self.vault = folder / "vault"
        self.vault.mkdir()
        self.tailscale = ui_world.Tailscale(folder / "tailnet", "my-laptop")
        self.entrance, self.told, self.cannot_tell = Entrance(), [], None
        self.now = dt.datetime(2026, 3, 9, 12, tzinfo=dt.timezone.utc).timestamp()
        self.host = self.starts()

    def starts(self, **limits: float) -> door.Host:
        """The host of a server that starts on what is there."""
        self.entrance = Entrance(*self.entrance.taken)
        asked = tailscale.Tailscale(self.tailscale.command, answers_in=ui_world.PATIENT, changes_in=limits.pop("changes_in", ui_world.PATIENT))
        return door.Host(self.vault, asked, self.entrance, lambda: self.cannot_tell, self.tells, door.Limits(**limits), lambda: self.now)

    def tells(self) -> None:
        self.told.append(door.address_of(self.vault))

    @property
    def book(self) -> door.Switch:
        return door.Book(self.vault / ".erudition" / door.SWITCH).now()

    @property
    def address(self) -> str:
        return f"{self.book.name}:{self.book.port}"


@pytest.fixture
def released(monkeypatch):
    monkeypatch.setattr(door, "RELEASED", True)


@pytest.fixture
def world(tmp_path, released, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "my-laptop")
    world = World(tmp_path)
    yield world
    world.host.finish()


def test_a_release_that_shuts_it_leaves_no_way_in(tmp_path, monkeypatch):
    """Whatever the files of an earlier one say."""
    monkeypatch.setattr(door, "RELEASED", False)
    world = World(tmp_path)
    with pytest.raises(door.Cannot, match="can't"):
        world.host.turn_on()
    ui_world.write(world.vault, f".erudition/{door.SWITCH}", json.dumps(GOOD))
    world.host = world.starts()
    world.host.begin()
    assert world.entrance.opened == [] and world.tailscale.asked == [] and world.told == [] and door.address_of(world.vault) is None
    assert not world.host.is_on
    world.host.finish()


def test_never_turned_on_it_asks_nothing(world):
    world.host.begin()
    assert not world.host.is_on and world.entrance.opened == [] and world.tailscale.asked == [] and world.told == []
    assert threading.active_count() == len([one for one in threading.enumerate() if one.name != "door"])


def test_on_leads_tailscale_to_the_door_and_off_takes_that_back(world):
    world.host.turn_on()
    port = world.entrance.port
    assert port in tailscale.PORTS and world.host.is_on
    assert world.tailscale.entries == {world.address: {"/": f"http://127.0.0.1:{port}"}}
    assert world.told == [f"https://{world.address}"]
    assert world.host.turn_off() is None
    assert world.entrance.port is None and not world.host.is_on and world.tailscale.entries == {} and world.told[1:] == [None]
    assert world.book == door.Switch(False, port, f"my-laptop.{ui_world.TAILNET}")


def test_it_keeps_its_port(world):
    world.host.turn_on()
    port = world.entrance.port
    world.host.turn_off()
    world.host.turn_on()
    assert world.entrance.port == port
    world.host.finish()
    world.host = world.starts()
    world.host.begin()
    assert world.entrance.port == port and world.host.is_on


@pytest.mark.parametrize("is_leaving", [True, False])
def test_a_start_waits_for_the_door_of_the_server_before_it(world, is_leaving):
    """Which is told to stop and lets go of it as it ends. For a port that
    anyone else has it doesn't wait: the door moves."""
    world.host.turn_on()
    port, looks = world.entrance.port, itertools.count(1)
    world.host.finish()
    world.entrance.taken = {port}
    world.host = world.starts()

    def leaving() -> bool:
        if next(looks) == 5:
            world.entrance.taken.clear()
        return bool(world.entrance.taken)

    world.host.begin(*[leaving] * is_leaving)
    assert world.host.is_on and (world.entrance.port == port) == is_leaving


@pytest.mark.parametrize("changed, says", [
    ({"backend": "Stopped"}, "isn't running"), ({"backend": "NeedsLogin"}, "isn't running"), ({"certs": []}, "HTTPS"), ({"plays": ["no daemon"]}, "isn't running"),
    ({"plays": ["tagged"]}, "no person"), ({"plays": ["denied"]}, "administrator"), ({"plays": ["mute"]}, "didn't answer"), ({"plays": ["silent"]}, "didn't answer"),
    ({"plays": ["after"]}, "didn't answer")])
def test_when_tailscale_cant_it_says_so_and_leaves_nothing_half_on(world, changed, says):
    if says == "didn't answer":
        world.host = world.starts(changes_in=1)
        world.host.tailscale.answers_in = 1
    world.tailscale.becomes(**changed)
    with pytest.raises(door.Cannot, match=says):
        world.host.turn_on()
    assert world.entrance.port is None and not world.host.is_on and not world.book.on and not any(world.told)
    world.tailscale.plays()
    world.tailscale.becomes(backend="Running")
    world.host.settle()
    assert world.tailscale.entries == {} and world.book.entries == ()


def test_without_tailscale_it_says_that_too(world, monkeypatch):
    monkeypatch.setattr(tailscale, "installed", lambda: None)
    world.host.tailscale = tailscale.Tailscale()
    with pytest.raises(door.Cannot, match="isn't installed"):
        world.host.turn_on()
    assert world.entrance.port is None and not world.host.is_on


def test_where_no_other_machine_would_hear_of_it_it_cant_be_turned_on(world):
    world.cannot_tell = "The vault isn't synced."
    with pytest.raises(door.Cannot, match="isn't synced"):
        world.host.turn_on()
    assert world.entrance.opened == [] and world.tailscale.asked == [] and not world.book.on


def test_beside_a_vault_that_was_moved_it_cant_be_turned_on_and_says_why(world):
    world.vault.rename(world.vault.with_name("moved"))
    with pytest.raises(door.Cannot) as told:
        world.host.turn_on()
    assert str(told.value) == "The vault isn't at its place"
    assert world.entrance.port is None and not world.host.is_on and not world.vault.exists()


def test_a_vault_that_is_moved_and_put_back_has_its_door_as_before(world):
    world.host.turn_on()
    address, moved = world.host.state()["address"], world.vault.with_name("moved")
    world.vault.rename(moved)
    world.host.settle()
    assert not world.host.state()["on"] and not world.vault.exists()
    moved.rename(world.vault)
    world.host.settle()
    assert world.host.state()["on"] and world.host.state()["address"] == address


def _names(vault: Path, named: object) -> Path:
    (vault / ".erudition").mkdir(parents=True, exist_ok=True)
    (vault / ".erudition" / door.ADDRESS).write_text(json.dumps({"port": 21600, "vault": named}), encoding="utf-8")
    return vault


def test_only_the_page_of_another_vault_makes_a_vault_a_copy(tmp_path):
    """Any other folder at the place that the vault names stands where the vault itself was."""
    first, moved, stray = _names(tmp_path / "first", str(tmp_path / "first")), tmp_path / "moved", tmp_path / "stray"
    assert door.is_a_copy(_names(moved, str(first))) and not door.is_a_copy(first)
    (stray / ".erudition").mkdir(parents=True)
    for named in (str(stray), str(tmp_path / "none"), "C:\\my-vault" if os.name != "nt" else "/mnt/c/my-vault", "first", "", None, 3):
        assert not door.is_a_copy(_names(moved, named)), named
    _names(stray, str(tmp_path / "first"))
    assert not door.is_a_copy(_names(moved, str(stray))), "a folder whose own file names another place is no page's either"
    for left in ({"port": 21600}, {"port": 21600, "vault": 3}):
        (stray / ".erudition" / door.ADDRESS).write_text(json.dumps(left), encoding="utf-8")
        assert not door.is_a_copy(moved), f"a page of 0.26.0 left no name there: {left}"


@pytest.mark.parametrize("reads", [1, float("inf")], ids=["for a moment", "for good"])
def test_a_copy_whose_own_file_is_held(tmp_path, held, reads):
    """Its start writes the copy's own name into that file, so a copy that isn't seen as one now would keep the first
    vault's logins and paired machines for good. A file that stays held fails no start."""
    copy = _names(tmp_path / "copy", str(_names(tmp_path / "first", str(tmp_path / "first"))))
    held.add(door.ADDRESS, reads)
    assert door.is_a_copy(copy) is (reads == 1)


@pytest.mark.parametrize("stands", ["a file", "a closed folder", "a folder in a closed one", "a folder that fails"])
def test_a_vault_whose_old_place_cant_be_looked_into_is_no_copy(tmp_path, monkeypatch, request, stands):
    """A file with the vault's old name kept the page from opening at the new place, and a folder that was another
    person's cost it the logins and the paired machines. A mount whose server is gone fails in ways of its own."""
    moved, old = tmp_path / "moved", tmp_path / "home/vault"
    old.parent.mkdir()
    _names(moved, str(old))
    if stands == "a file":
        old.write_text("", encoding="utf-8")
    elif stands == "a folder that fails":
        _names(old, str(old))
        read = dailynote.bytes_in

        def reads(path: Path, within: float | None = None) -> bytes:
            if path.is_relative_to(old):
                raise OSError(errno.EIO, "Input/output error", str(path))
            return read(path, within)

        monkeypatch.setattr(dailynote, "bytes_in", reads)
    else:
        if os.name == "nt" or os.geteuid() == 0:
            pytest.skip("no folder is closed to this account by its mode")
        _names(old, str(old))
        closed = old if stands == "a closed folder" else old.parent
        closed.chmod(0)
        request.addfinalizer(lambda: closed.chmod(0o700))
    assert not door.is_a_copy(moved)


def test_a_vault_that_is_reached_by_a_link_is_no_copy_of_itself(tmp_path):
    vault, link = tmp_path / "vault", tmp_path / "link"
    vault.mkdir()
    try:
        link.symlink_to(vault, target_is_directory=True)
    except OSError:
        pytest.skip("this account may not create symlinks")
    assert not door.is_a_copy(_names(vault, str(link))) and not door.is_a_copy(_names(link, str(vault)))


def test_a_copy_stays_one_while_another_program_holds_the_firsts_file(tmp_path, monkeypatch):
    """Else its server would take over the first vault's page."""
    first = _names(tmp_path / "first", str(tmp_path / "first"))
    copy, read = _names(tmp_path / "copy", str(first)), dailynote.json_to_change

    def reads(path: Path, within: float | None = None) -> dict:
        if path.parent.parent == first:
            raise dailynote.Held(13, "it can't be read", str(path))
        return read(path, within)

    monkeypatch.setattr(dailynote, "json_to_change", reads)
    assert door.is_a_copy(copy)


def test_a_file_that_cant_be_written_to_other_machines_turns_nothing_on(world):
    def fails() -> None:
        world.host.tell = world.tells
        raise OSError(28, "No space left")

    world.host.tell = fails
    with pytest.raises(door.Cannot):
        world.host.turn_on()
    assert world.entrance.port is None and not world.book.on and world.tailscale.entries == {}


def test_a_port_that_another_program_or_another_entry_has_is_passed_over(world):
    first = next(door.in_turn(world.vault, None, tailscale.PORTS))
    after = [port for port in door.in_turn(world.vault, None, tailscale.PORTS)][1:5]
    world.entrance.taken = {first}
    world.tailscale.entry(443, "http://127.0.0.1:3000")
    world.tailscale.entry(after[0], "http://127.0.0.1:9000")
    world.tailscale.entry(after[1], f"http://127.0.0.1:{after[1]}")
    world.tailscale.entry(after[2], f"http://127.0.0.1:{after[2]}", **{"/more": {"Proxy": "http://127.0.0.1:9000"}})
    before = world.tailscale.entries
    world.host.turn_on()
    assert world.entrance.port == after[3]
    world.host.turn_off()
    assert world.tailscale.entries == before


def test_with_none_of_the_hundred_free_it_stays_closed(world):
    world.entrance.taken = set(tailscale.PORTS)
    with pytest.raises(door.Cannot, match="free"):
        world.host.turn_on()
    assert not world.book.on and world.tailscale.changes == []


def test_off_while_tailscale_is_silent_closes_the_door_and_the_next_start_removes_the_entry(world):
    world.host.turn_on()
    world.host.tailscale.answers_in = 0.5
    world.tailscale.plays("mute")
    said = world.host.turn_off()
    assert said and "still" in said and "next start" in said
    assert world.entrance.port is None and not world.host.is_on and len(world.tailscale.entries) == 1 and world.told[-1] is None
    world.host.finish()
    world.tailscale.plays()
    world.host = world.starts()
    world.host.begin()
    ui_world.until(lambda: world.tailscale.entries == {} and world.book.entries == ())
    assert world.entrance.opened == []


def test_an_entry_that_the_server_before_took_back_meanwhile_is_no_trouble(world, monkeypatch):
    """Tailscale refuses to remove what isn't there any more."""
    world.host.turn_on()
    real = tailscale.Tailscale.remove

    def twice(asked, port: int) -> None:
        real(asked, port)
        real(asked, port)

    monkeypatch.setattr(tailscale.Tailscale, "remove", twice)
    assert world.host.turn_off() is None
    assert world.tailscale.entries == {} and world.book.entries == () and world.host.is_settled


def test_off_wins_over_an_on_that_is_still_at_it(world):
    world.host = world.starts(changes_in=3)
    world.tailscale.plays("after")
    refused: list[Exception] = []

    def on() -> None:
        try:
            world.host.turn_on()
        except door.Cannot as exc:
            refused.append(exc)

    turning = threading.Thread(target=on)
    turning.start()
    ui_world.until(lambda: world.tailscale.changes)
    world.tailscale.plays()
    world.host.turn_off()
    turning.join(30)
    assert refused and not world.host.is_on and world.entrance.port is None and not world.book.on
    world.host.settle()
    assert world.tailscale.entries == {} and world.told[-1:] in ([], [None])


@contextlib.contextmanager
def held(monkeypatch):
    """The switch's file, by another program, as on Windows: each read waits
    its time and gets nothing. Yields those that were tried."""
    tried: list[Path] = []

    def read(path: Path) -> str:
        tried.append(path)
        raise PermissionError(13, "held")

    with monkeypatch.context() as patched:
        patched.setattr(door, "read_text", read)
        yield tried


def test_a_file_that_is_held_through_a_whole_start_opens_the_door_once_it_is_free(world, monkeypatch):
    world.host.turn_on()
    world.host.finish()
    world.host = world.starts(look=0.1)
    with held(monkeypatch) as tried:
        world.host.begin()
        ui_world.until(lambda: len(tried) >= 12)  # it goes on looking
        assert world.host.state()["trouble"] == door.HELD and world.entrance.port is None
    ui_world.until(lambda: world.entrance.port == world.book.port)
    ui_world.until(lambda: world.host.state()["trouble"] is None)
    assert None not in world.told, "nobody knew that it is off"


def test_a_file_that_is_held_for_a_while_doesnt_end_the_looking(world, monkeypatch):
    """Of a door that is open: its entry, when it is lost later, is still
    mended. The file is another than the one that the server remembers."""
    world.host = world.starts(look=0.1)
    world.host.turn_on()
    port = world.entrance.port
    with held(monkeypatch) as tried:
        os.utime(world.host.book.path, (1, 1))
        ui_world.until(lambda: len(tried) >= 12)  # it goes on looking
    world.tailscale.becomes(serve={})
    ui_world.until(lambda: list(world.tailscale.entries) == [world.address])
    assert world.entrance.port == port and world.told == [f"https://{world.address}"]


def test_turned_off_while_its_file_is_held_the_other_machines_hear_of_it_once_it_is_free(world, monkeypatch):
    """The file still says "on" as they are told for the first time."""
    world.host = world.starts(look=0.1)
    world.host.turn_on()

    def is_held(*args) -> None:
        raise PermissionError(13, "held")

    with monkeypatch.context() as patched:
        patched.setattr(door, "write_private", is_held)
        patched.setattr(door.Book, "forget", is_held)
        assert world.host.turn_off()
        assert world.entrance.port is None and world.book.on
    ui_world.until(lambda: not world.book.on)
    ui_world.until(lambda: world.told[-1] is None)


def test_nor_does_one_that_is_held_just_after_a_look(world, monkeypatch):
    world.host = world.starts(look=0.1)
    looks, settle, real = [], world.host.settle, door.read_text

    def looks_and_the_file_changes() -> None:
        settle()
        looks.append(world.host.is_settled)
        os.utime(world.host.book.path, (len(looks),) * 2)

    def read(path: Path) -> str:
        if world.host.is_settled:
            raise PermissionError(13, "held")
        return real(path)

    monkeypatch.setattr(world.host, "settle", looks_and_the_file_changes)
    monkeypatch.setattr(door, "read_text", read)
    world.host.turn_on()
    ui_world.until(lambda: len(looks) >= 3)
    assert all(looks)


def test_one_look_at_a_held_file_is_all_that_a_question_waits_for(world, monkeypatch):
    """Each takes five seconds."""
    world.host.turn_on()
    fresh = world.starts()
    with held(monkeypatch) as tried:
        assert fresh.state() == {"on": False, "address": None, "trouble": door.HELD, "code": None, "paired": []}
        assert len(tried) == 1


def test_a_turning_on_that_fails_late_tells_the_other_machines_so(world, monkeypatch):
    """At the entry of a former port, which Tailscale won't give up."""
    world.host.turn_on()
    former = world.book.port
    world.host.tailscale.answers_in = 0.5
    world.tailscale.plays("mute")
    assert world.host.turn_off()
    world.tailscale.plays()
    world.host.finish()
    world.entrance.taken = {former}
    world.host = world.starts()

    def refuses(asked, port: int) -> None:
        raise tailscale.Unavailable("Tailscale refused.")

    monkeypatch.setattr(tailscale.Tailscale, "remove", refuses)
    with pytest.raises(door.Cannot, match="refused"):
        world.host.turn_on()
    assert not world.host.is_on and world.told[-2:] == [f"https://{world.book.name}:{world.book.port}", None]


def test_pressing_on_while_the_file_is_held_doesnt_turn_it_off(world, monkeypatch):
    """The file comes free right after the first look at it, and Tailscale doesn't answer."""
    world.host.turn_on()
    world.host.tailscale.answers_in = 0.5
    world.tailscale.plays("mute")
    looks, real = [], door.read_text

    def read(path: Path) -> str:
        looks.append(path)
        if len(looks) == 1:
            raise PermissionError(13, "held")
        return real(path)

    monkeypatch.setattr(door, "read_text", read)
    os.utime(world.host.book.path, (1, 1))
    with pytest.raises(door.Cannot):
        world.host.turn_on()
    assert world.host.is_on and world.told == [f"https://{world.address}"]


def test_a_server_that_ends_while_tailscale_is_asked_stays_closed(world, monkeypatch):
    world.host.turn_on()
    asked, ended, real = threading.Event(), threading.Event(), tailscale.Tailscale.me

    def slowly(*args):
        asked.set()
        assert ended.wait(20)
        return real(*args)

    monkeypatch.setattr(tailscale.Tailscale, "me", slowly)
    looking = threading.Thread(target=world.host.settle)
    looking.start()
    assert asked.wait(20)
    world.host.finish()
    ended.set()
    looking.join(20)
    assert world.entrance.port is None and world.entrance.opened == [world.book.port]


def test_turned_on_twice_at_once_it_is_on_once(world):
    turning = [threading.Thread(target=world.host.turn_on) for _ in range(2)]
    for thread in turning:
        thread.start()
    for thread in turning:
        thread.join(30)
    assert world.host.is_on and list(world.tailscale.entries) == [world.address] and world.book.entries == (world.entrance.port,)


@pytest.mark.parametrize("step", range(1, 8))
@pytest.mark.parametrize("does", ["on", "off"])
def test_a_crash_after_any_step_leaves_what_the_switch_says(world, monkeypatch, does, step):
    """What is written, and what is asked of Tailscale, ends at the `step`th
    of these, as it would with the process: the next start begins with that."""
    world.tailscale.entry(443, "http://127.0.0.1:3000")
    if does == "off":
        world.host.turn_on()
    steps = iter(range(1, 100))

    class Crash(BaseException):
        pass

    def crashing(real):
        def acts(*args, **kwargs):
            done = real(*args, **kwargs)
            if next(steps) >= step:
                raise Crash
            return done
        return acts

    with monkeypatch.context() as patched:
        patched.setattr(door, "write_private", crashing(door.write_private))
        for name in ("add", "remove"):
            patched.setattr(tailscale.Tailscale, name, crashing(getattr(tailscale.Tailscale, name)))
        world.host.tell = crashing(world.tells)
        try:
            (world.host.turn_on if does == "on" else world.host.turn_off)()
        except (Crash, door.Cannot):
            pass
        world.host.finish()
    is_on = world.book.on
    world.host = world.starts()
    world.host.begin()
    ui_world.until(lambda: world.book.entries == ((world.book.port,) if is_on else ()) and world.host.is_settled)
    assert world.host.is_on is is_on and (world.entrance.port is not None) is is_on
    assert set(world.tailscale.entries) == {f"my-laptop.{ui_world.TAILNET}:443", *([world.address] if is_on else [])}
    assert (world.told[-1] if world.told else None) == (f"https://{world.address}" if is_on else None)


# --- who gets in at all -------------------------------------------------------------------


class Asks(list):
    """A request's headers, each as often as it is there."""

    def get_all(self, name: str, default: object = None) -> object:
        return [value for key, value in self if key == name] or default


def headers(world: World, *without: str, **changed: object) -> Asks:
    """What a visitor's request carries; `Tailscale_User_Login=(...)` for several."""
    right = {"Host": world.address, "Origin": f"https://{world.address}", "Tailscale-User-Login": ui_world.OWNER}
    right |= {name.replace("_", "-"): value for name, value in changed.items()}
    return Asks((name, one) for name, value in right.items() if name not in without for one in (value if isinstance(value, tuple) else (value,)))


def lets_in(world: World, asks: Asks, posts: bool = True, port: int | None = None) -> str | None:
    found = world.host.lets_in(port or world.book.port, posts, asks)
    return str(found) if found else None


def test_the_owner_gets_in_at_the_address(world):
    world.host.turn_on()
    assert lets_in(world, headers(world)) == f"https://{world.address}"
    assert lets_in(world, headers(world, "Origin"), posts=False) == f"https://{world.address}"


@pytest.mark.parametrize("wrong", [
    {"Host": "127.0.0.1:21712"}, {"Host": "my-laptop.tail0000.ts.net"}, {"Host": "MY-LAPTOP.tail0000.ts.net:21712"}, {"Host": "desk-pc.tail0000.ts.net:21712"},
    {"Origin": "http://127.0.0.1:21600"}, {"Origin": "null"}, {"Origin": "https://my-laptop.tail0000.ts.net"},
    {"Tailscale_User_Login": "someone.else@example.com"}, {"Tailscale_User_Login": ""}, {"Tailscale_User_Login": "Someone@example.com"},
    {"Tailscale_User_Login": (ui_world.OWNER, ui_world.OWNER)}, {"Tailscale_User_Login": (ui_world.OWNER, "someone.else@example.com")},
    {"Tailscale_Funnel_Request": "?1"}, {"Tailscale_Funnel_Request": ""}])
def test_nobody_else_does(world, wrong):
    world.host.turn_on()
    assert lets_in(world, headers(world, **wrong)) is None
    twice = headers(world)
    assert lets_in(world, twice) and lets_in(world, Asks([*twice, ("Host", world.address)])) is None
    assert lets_in(world, Asks([*twice, ("Origin", "https://" + world.address)])) is None


@pytest.mark.parametrize("missing", ["Host", "Origin", "Tailscale-User-Login"])
def test_nor_a_request_that_lacks_something(world, missing):
    world.host.turn_on()
    assert lets_in(world, headers(world, missing)) is None


def test_nobody_gets_in_at_another_port_or_while_it_is_off(world):
    world.host.turn_on()
    asks, port = headers(world), world.book.port
    assert lets_in(world, asks, port=port + 1 if port + 1 in tailscale.PORTS else port - 1) is None
    world.host.turn_off()
    assert lets_in(world, asks, port=port) is None


def test_a_file_that_was_cut_short_lets_nobody_in(world):
    world.host.turn_on()
    asks, port = headers(world), world.book.port
    world.host.book.path.write_text("", encoding="utf-8")
    assert lets_in(world, asks, port=port) is None and not world.host.is_on


def test_who_doesnt_match_has_tailscale_asked_again_once_a_minute(world):
    """So that neither a renamed machine is shut out for long, nor somebody's
    requests start a program each."""
    world.host.turn_on()
    world.tailscale.becomes(login="new.name@example.com")
    before = len(world.tailscale.asked)
    for _ in range(5):
        assert lets_in(world, headers(world, Tailscale_User_Login="new.name@example.com")) is None
    assert len(world.tailscale.asked) == before
    world.host.limits = door.Limits(look=0.2)
    time.sleep(0.25)
    assert lets_in(world, headers(world, Tailscale_User_Login="new.name@example.com"))
    assert lets_in(world, headers(world)) is None
    assert len([one for one in world.tailscale.asked[before:] if one == ["status", "--json"]]) in (1, 2)


def test_tailscale_that_comes_up_after_the_server_is_heard_of(world):
    world.host.turn_on()
    world.host.finish()
    world.tailscale.plays("no daemon")
    world.host = world.starts(look=0.3)
    world.host.begin()
    assert lets_in(world, headers(world)) is None
    ui_world.until(lambda: world.host.trouble)
    assert world.host.is_on and "isn't running" in world.host.trouble
    world.tailscale.plays()
    ui_world.until(lambda: lets_in(world, headers(world)))
    ui_world.until(lambda: world.host.trouble is None)


def test_a_renamed_machine_has_a_new_address_and_no_entry_of_the_old_one(world):
    world.host = world.starts(look=0.3)
    world.host.turn_on()
    old, name = world.address, f"new-laptop.{ui_world.TAILNET}"
    world.tailscale.becomes(name=name, certs=[name])
    ui_world.until(lambda: world.book.name == name)
    assert world.address.startswith("new-laptop.") and world.address in world.tailscale.entries
    ui_world.until(lambda: world.told[-1] == f"https://{world.address}")
    assert lets_in(world, headers(world)) and lets_in(world, headers(world, Host=old, Origin=f"https://{old}")) is None


def test_an_entry_that_leads_elsewhere_moves_the_door(world):
    """The door ends at the port where another program was put in front of it,
    and what stands there stays."""
    world.host = world.starts(look=0.3)
    world.host.turn_on()
    old = world.book.port
    world.tailscale.entry(old, "http://127.0.0.1:9000")
    ui_world.until(lambda: world.book.port != old and old not in world.book.entries)
    ui_world.until(lambda: world.told[-1] == f"https://{world.address}")
    assert world.entrance.port == world.book.port and lets_in(world, headers(world))
    assert world.tailscale.entries[f"my-laptop.{ui_world.TAILNET}:{old}"] == {"/": "http://127.0.0.1:9000"}


def test_turning_it_off_leaves_an_entry_that_took_its_port_meanwhile(world):
    world.host.turn_on()
    world.tailscale.entry(world.book.port, "http://127.0.0.1:9000")
    assert world.host.turn_off() is None
    assert world.tailscale.entries == {world.address: {"/": "http://127.0.0.1:9000"}} and world.book.entries == ()


# --- pairing, at the host -----------------------------------------------------------------


NONCE = "0123456789abcdef" * 2


def holds_no_secret(vault: Path) -> None:
    """The host's file: only its owner reads it, and what it says of a
    visitor is a hash."""
    file = vault / ".erudition" / door.SWITCH
    if sys.platform != "win32":
        assert file.stat().st_mode & 0o777 == 0o600
    said = json.loads(file.read_text(encoding="utf-8"))
    assert set(said) == {"on", "port", "name", "entries", "pairings"} and all(set(one) == {"name", "hash", "paired", "used"} for one in said["pairings"])
    assert all(re.fullmatch("[0-9a-f]{64}", one["hash"]) for one in said["pairings"])


@pytest.fixture
def opened(world):
    world.host.turn_on()
    yield world
    holds_no_secret(world.vault)


def here(world: World) -> door.Origin:
    found = door.Origin.of(f"https://{world.address}")
    assert found
    return found


def pairs(world: World, code: str, name: str = "desk-pc", secret: str = SECRET) -> dict:
    return world.host.asked_to_pair({"code": code, "name": name, "secret": secret}, here(world))


def proves(world: World, nonce: str = NONCE) -> dict:
    return world.host.asked_to_pair({"nonce": nonce}, here(world))


def test_a_code_can_be_read_out_and_is_never_the_same(opened):
    codes = {opened.host.new_code() for _ in range(20)}
    assert len(codes) == 20
    assert all(len(code) == 8 and not set(code) - set("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for code in codes)


def test_a_code_is_asked_for_only_while_it_is_on(world):
    with pytest.raises(door.Cannot):
        world.host.new_code()
    world.host.turn_on()
    code = world.host.new_code()
    origin = here(world)
    world.host.turn_off()
    assert "reason" in world.host.asked_to_pair({"nonce": NONCE}, origin)
    world.host.turn_on()
    assert pairs(world, code) == {"reason": "none"} and world.book.pairings == ()


def test_the_right_code_pairs_a_machine_once(opened):
    code = opened.host.new_code()
    assert proves(opened) == {"proof": door.code_proof(code, NONCE, here(opened))}
    assert pairs(opened, code) == {"paired": True}
    assert opened.book.pairings == (door.Pairing("desk-pc", door.hash_of(SECRET), dt.date(2026, 3, 9), dt.date(2026, 3, 9)),)
    assert SECRET not in opened.host.book.path.read_text(encoding="utf-8")
    assert pairs(opened, code, "old-pc") == proves(opened) == {"reason": "used"}
    assert opened.host.code == {"state": "used", "by": "desk-pc", "left": 0}


def test_two_visitors_with_one_code_at_the_same_moment(opened):
    code, answers = opened.host.new_code(), []
    asking = [threading.Thread(target=lambda n=n: answers.append(pairs(opened, code, f"pc-{n}", f"{n}" * 43))) for n in range(6)]
    for thread in asking:
        thread.start()
    for thread in asking:
        thread.join()
    assert sorted(map(str, answers)) == ["{'paired': True}", *["{'reason': 'used'}"] * 5] and len(opened.book.pairings) == 1


def test_five_wrong_tries_end_a_code(opened):
    """However near they come."""
    code = opened.host.new_code()
    first, last = ("A" if sign != "A" else "B" for sign in (code[0], code[-1]))
    wrong = (code[:4], code[4:], code[:-1] + last, first + code[1:], code + code[-1])
    assert [pairs(opened, one) for one in wrong] == [{"reason": "wrong"}] * 5
    assert pairs(opened, code) == {"reason": "tries"} and opened.book.pairings == () and opened.host.code["state"] == "tries"


def test_five_proofs_asked_for_end_a_code(opened):
    """Each could be taken along to guess the code from."""
    code = opened.host.new_code()
    assert [set(proves(opened, f"{n:032x}")) for n in range(5)] == [{"proof"}] * 4 + [{"reason"}]
    assert pairs(opened, code) == {"reason": "tries"} and opened.book.pairings == ()


@pytest.mark.parametrize("later", [601, 86_400, -5])
def test_a_code_is_good_for_ten_minutes(opened, later):
    """And no longer when the clock is set back."""
    code = opened.host.new_code()
    opened.now += 599
    assert 0 < opened.host.code["left"] <= 1 and "proof" in proves(opened)
    opened.now += later - 599
    assert proves(opened) == pairs(opened, code) == {"reason": "late"} and opened.book.pairings == () and opened.host.code["state"] == "late"


def test_a_new_code_ends_the_one_before(opened):
    old = opened.host.new_code()
    new = opened.host.new_code()
    assert pairs(opened, old) == {"reason": "wrong"} and pairs(opened, new) == {"paired": True}


@pytest.mark.parametrize("wrong", [{"code": None}, {"name": ""}, {"name": "a\nb"}, {"name": "x" * 65}, {"name": None}, {"secret": "short"}, {"secret": 3},
                                   {"name": "my-laptop"}])
def test_what_isnt_a_visitors_request_pairs_nothing(opened, wrong):
    code = opened.host.new_code()
    assert opened.host.asked_to_pair({"code": code, "name": "desk-pc", "secret": SECRET, **wrong}, here(opened))["reason"] in ("other", "wrong")
    assert opened.book.pairings == ()


@pytest.mark.parametrize("nonce", ["", "x" * 32, "0" * 31, 5, None])
def test_a_proof_is_given_for_a_nonce_only(opened, nonce):
    opened.host.new_code()
    assert proves(opened, nonce) == {"reason": "other"}


def test_paired_anew_the_secret_before_opens_nothing(opened):
    pairs(opened, opened.host.new_code())
    pairs(opened, opened.host.new_code(), secret="t" * 43)
    assert opened.host.asked_to_open({"id": door.hash_of(SECRET)[:16], "nonce": NONCE}, here(opened), token_for) == {"reason": "unpaired"}
    assert [one.hash for one in opened.book.pairings] == [door.hash_of("t" * 43)]


def test_a_code_is_harder_to_guess_than_a_plain_hash():
    """A program at a wrong address that got a proof could try codes against
    it. With a plain proof it has all that end in the right five characters in
    no time; here each try costs a stretch."""
    alphabet, origin, code = "ABCDEFGHJKMNPQRSTUVWXYZ23456789", door.Origin.of("https://my-laptop.tail0000.ts.net:21712"), "K7PMABCD"
    plain = door.proof(door.hash_of(code), NONCE, str(origin))
    begun = time.process_time()
    tried = next(n for n, end in enumerate(itertools.product(alphabet, repeat=3)) if door.proof(door.hash_of("K7PMA" + "".join(end)), NONCE, str(origin)) == plain)
    a_plain_try = (time.process_time() - begun) / (tried + 1)
    begun = time.process_time()
    door.code_proof(code, NONCE, origin)
    assert time.process_time() - begun > 500 * a_plain_try


# --- opening, at the host -----------------------------------------------------------------


ASKED = {"secret": SECRET, "account": "personal", "visitor": "desk-pc", "page": "http://127.0.0.1:21600/", "vault": "my-vault"}


def token_for(account: str, visit: door.Visit) -> str | None:
    return None if account == "gone" else door.hash_of(f"{account} {visit}")[:43]


@pytest.fixture
def paired(opened):
    assert pairs(opened, opened.host.new_code()) == {"paired": True}
    return opened


def opens(world: World, **changed: object) -> dict:
    return world.host.asked_to_open({**ASKED, **changed}, here(world), token_for)


def test_the_host_proves_itself_and_then_gives_a_token(paired):
    id = door.hash_of(SECRET)[:16]
    first = paired.host.asked_to_open({"id": id, "nonce": NONCE}, here(paired), token_for)
    assert first == {"proof": door.proof(door.hash_of(SECRET), NONCE, f"https://{paired.address}")}
    assert opens(paired) == {"token": token_for("personal", door.Visit(id, "desk-pc", "http://127.0.0.1:21600/", "my-vault"))}


@pytest.mark.parametrize("changed, reason", [
    ({"secret": "t" * 43}, "unpaired"), ({"secret": door.hash_of(SECRET)}, "unpaired"), ({"secret": None}, "unpaired"), ({"account": "gone"}, "account"),
    ({"account": 3}, "other"), ({"visitor": "a\nb"}, "other"), ({"vault": ""}, "other"), ({"vault": "a/b"}, "other"), ({"page": "http://127.0.0.1:21600"}, "other"),
    *(({"page": page}, "other") for page in ("https://127.0.0.1:21600/", "http://localhost:21600/", "http://127.0.0.1:80/", "http://127.0.0.1:21700/", "javascript:alert(1)",
                                             "http://127.0.0.1:21600/#login=x", "http://127.0.0.1:021600/", "http://127.0.0.1:21600/\n", None))])
def test_what_it_refuses(paired, changed, reason):
    assert opens(paired, **changed) == {"reason": reason}


@pytest.mark.parametrize("days, opens_it", [(29, True), (30, False)])
def test_a_pairing_that_isnt_used_ends(paired, days, opens_it):
    paired.now += days * 86_400
    assert ("token" in opens(paired)) is opens_it
    assert bool(paired.host.pairings()) is opens_it
    if opens_it:
        assert paired.book.pairings[0].used == dt.date(2026, 3, 9) + dt.timedelta(days=days) and paired.book.pairings[0].paired == dt.date(2026, 3, 9)


def test_removed_at_the_host_it_opens_nothing(paired):
    [pairing] = paired.host.pairings()
    assert paired.host.lives(pairing.id)
    paired.host.remove(pairing.id)
    assert opens(paired) == {"reason": "unpaired"} and paired.host.pairings() == [] == list(paired.book.pairings) and not paired.host.lives(pairing.id)


def test_turning_it_off_keeps_the_pairings(paired):
    [pairing] = paired.host.pairings()
    paired.host.turn_off()
    assert not paired.host.lives(pairing.id)
    paired.host.turn_on()
    assert paired.host.lives(pairing.id) and "token" in opens(paired)


@pytest.mark.parametrize("put_between", [
    lambda world: world.tailscale.entry(world.book.port, "http://127.0.0.1:9000"),
    lambda world: world.tailscale.entry(world.book.port, f"http://127.0.0.1:{world.book.port}", **{"/more": {"Proxy": "http://127.0.0.1:9000"}}),
    lambda world: world.tailscale.becomes(serve={**world.tailscale.is_now["serve"], "AllowFunnel": {world.address: True}}),
    lambda world: world.tailscale.becomes(serve={}),
    lambda world: world.tailscale.plays("mute")], ids=["another program", "a second path", "open to all", "nothing", "no answer"])
def test_with_anything_else_between_tailscale_and_the_door_it_opens_nothing(request, paired, put_between):
    if "no answer" in request.node.name:
        paired.host.tailscale.answers_in = 1
    code = paired.host.new_code()
    put_between(paired)
    assert opens(paired) == {"reason": "between"}
    assert paired.host.asked_to_open({"id": door.hash_of(SECRET)[:16], "nonce": NONCE}, here(paired), token_for) == {"reason": "between"}
    assert proves(paired) == pairs(paired, code, "old-pc") == {"reason": "between"} and len(paired.book.pairings) == 1
    assert paired.host.trouble == ("Tailscale didn't answer in 1 second." if "no answer" in request.node.name else door.BETWEEN)


def test_a_use_is_written_once_a_day(paired):
    [pairing] = paired.host.pairings()
    before = paired.host.book.path.stat().st_mtime_ns
    for _ in range(5):
        paired.host.used(pairing.id)
    assert paired.host.book.path.stat().st_mtime_ns == before
    paired.now += 86_400
    paired.host.used(pairing.id)
    assert paired.book.pairings[0].used == dt.date(2026, 3, 10)


@pytest.mark.parametrize("zone, used_at", [("EST-08", "2026-03-09T23:00:00+00:00"), ("EST08", "2026-03-11T00:00:00+00:00")], ids=["07:00 far in the east", "16:00 far in the west"])
def test_the_days_of_a_pairing_are_those_of_this_machine(paired, in_zone, zone, used_at):
    """It is the 10th there, while UTC has the 9th still, or the 11th already."""
    in_zone(zone)
    [pairing] = paired.host.pairings()
    paired.now = dt.datetime.fromisoformat(used_at).timestamp()
    paired.host.used(pairing.id)
    paired.now += 1800
    assert paired.host.state()["paired"][0]["used"] == dt.datetime.fromtimestamp(paired.now).date().isoformat() == "2026-03-10"


# --- the visitor --------------------------------------------------------------------------


class Host:
    """A program behind a door's entry: ours answers as the page's server
    does, and another `says` what it likes."""

    def __init__(self, port: int, says):
        def answers(handler) -> None:
            body = json.loads(handler.rfile.read(int(handler.headers["Content-Length"])) or b"{}")
            self.heard.append((handler.path, body))
            status, answer, *more = says(handler.path, body, handler.headers)
            data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
            handler.send_response_only(status)
            for name, value in more:
                handler.send_header(name, value)
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)

        self.heard: list[tuple[str, dict]] = []
        kind = type("Answers", (BaseHTTPRequestHandler,), {"do_POST": answers, "do_GET": answers, "log_message": lambda *_: None})
        self.server = ui_world.LocalServer(("127.0.0.1", port), kind)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def closes(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Two:
    """my-laptop, whose page is opened, and desk-pc, where the person sits."""

    def __init__(self, folder: Path):
        self.folder, self.tailnet = folder, ui_world.Tailnet(folder)
        self.desk = self.tailnet.machine("desk-pc")
        self.world = World.__new__(World)
        self.world.vault = folder / "vault"
        for vault in (self.world.vault, folder / "desk"):
            vault.mkdir()
        self.world.tailscale = self.tailnet.machine("my-laptop")
        self.world.entrance, self.world.told, self.world.cannot_tell = Entrance(), [], None
        self.world.now = time.time()
        self.world.host = self.world.starts()
        self.world.host.turn_on()
        self.serving = self.serves(self.answers)
        self.visitor = self.visits()

    def visits(self, within: float = ui_world.PATIENT, **changed) -> door.Visitor:
        way = {"tailscale": tailscale.Tailscale(self.desk.command), "dial": ui_world.dialer(self.tailnet.folder, self.tailnet.port),
               "trust": lambda: ssl.create_default_context(cafile=self.tailnet.trusted), "within": within}
        return door.Visitor(self.folder / "desk", door.Way(**{**way, **changed}), "desk-pc")

    def serves(self, says) -> Host:
        if serving := getattr(self, "serving", None):
            serving.closes()
        self.serving = Host(self.world.book.port, says)
        return self.serving

    def answers(self, path: str, body: dict, headers) -> tuple:
        origin = self.world.host.lets_in(self.world.book.port, True, headers)
        if origin is None:
            return 403, b"no"
        if path == "/door/pair":
            return 200, self.world.host.asked_to_pair(body, origin)
        return 200, self.world.host.asked_to_open(body, origin, token_for)

    @property
    def address(self) -> str:
        return f"https://{self.world.address}"

    def pairs(self, code: str | None = None, address: str | None = None) -> door.Answer:
        return self.visitor.pair("my-laptop", address or self.address, code or self.world.host.new_code())

    def has_paired(self) -> None:
        """Where the pairing isn't what the test is about."""
        assert self.pairs() == door.Answer()

    def opens(self, address: str | None = None, account: str = "personal") -> door.Answer:
        return self.visitor.open("my-laptop", address or self.address, account, "http://127.0.0.1:21600/", "my-vault")

    def closes(self) -> None:
        self.serving.closes()
        self.world.host.finish()
        self.tailnet.closes()


@pytest.fixture
def two(tmp_path, released, monkeypatch):
    """At a port of this run's own: something does listen there."""
    monkeypatch.setenv("ERUDITION_HOST", "my-laptop")
    monkeypatch.setattr(tailscale, "PORTS", _own_doors()[1])
    both = Two(tmp_path)
    yield both
    both.closes()
    holds_no_secret(both.world.vault)


def test_a_paired_machine_gets_a_link_to_the_page(two):
    assert two.opens() == door.Answer("unpaired")
    assert two.pairs() == door.Answer()
    file = two.folder / "desk/.erudition" / door.PAIRED
    if sys.platform != "win32":
        assert file.stat().st_mode & 0o777 == 0o600
    [secret] = json.loads(file.read_text(encoding="utf-8")).values()
    assert two.world.book.pairings[0].hash == door.hash_of(secret) and two.world.book.pairings[0].name == "desk-pc"
    visit = door.Visit(two.world.book.pairings[0].id, "desk-pc", "http://127.0.0.1:21600/", "my-vault")
    assert two.opens() == door.Answer(link=f"{two.address}/#login={token_for('personal', visit)}")
    assert door.paired_with(two.folder / "desk") == {"my-laptop"}


def test_the_code_as_a_person_types_it(two):
    code = two.world.host.new_code()
    assert two.pairs(f" {code[:4].lower()} - {code[4:].lower()} ") == door.Answer()


def test_a_wrong_code_is_never_sent(two):
    """The other machine can't prove that it knows it, so it isn't told it."""
    code = two.world.host.new_code()
    wrong = ("A" if code[0] != "A" else "B") + code[1:]
    assert two.pairs(wrong) == door.Answer("wrong") and two.pairs("no code") == door.Answer("wrong")
    assert [body.keys() for _, body in two.serving.heard] == [{"nonce"}]
    assert two.pairs(code) == door.Answer()
    assert two.pairs(code) == door.Answer("used")
    two.world.host.new_code()
    assert [two.pairs(wrong).reason for _ in range(5)] == ["wrong"] * 4 + ["tries"]


def test_who_or_what_stands_in_the_way_is_told_apart(two):
    two.has_paired()
    seen, answers = {}, threading.Event()

    def tries(cause: str, address: str | None = None, account: str = "personal", within: float = ui_world.PATIENT) -> None:
        two.visitor, begun = two.visits(within), time.monotonic()
        seen[cause] = two.opens(address, account).reason
        assert time.monotonic() - begun < ui_world.PATIENT / 2, cause

    laptop, desk = two.world.tailscale, two.desk
    tries("no access there", account="gone")
    desk.becomes(backend="Stopped")
    tries("Tailscale is stopped here")
    desk.becomes(backend="Running")
    desk.plays("mute")
    tries("Tailscale is silent here", within=4)
    desk.plays()
    tries("no such name", f"https://attic.{ui_world.TAILNET}:{two.world.book.port}")
    serve = laptop.is_now["serve"]
    laptop.becomes(serve={})
    tries("refused")
    laptop.plays("drops")
    tries("dropped, though it is online", within=4)
    laptop.becomes(online=False)
    tries("asleep", within=4)
    laptop.becomes(online=True, serve=serve, plays=[])
    two.serves(lambda path, body, headers: (500, b"{}"))
    tries("an answer of another kind")
    two.serves(lambda path, body, headers: (200, {"waited": answers.wait(ui_world.PATIENT)}))
    tries("no answer once connected", within=4)
    answers.set()
    two.serves(two.answers)
    two.world.host.remove(two.world.host.pairings()[0].id)
    tries("removed there")
    two.has_paired()
    two.serving.closes()
    tries("the page's server is gone")
    two.serves(two.answers)
    assert seen == {"no access there": "account", "Tailscale is stopped here": "here", "Tailscale is silent here": "here", "no such name": "away", "refused": "off",
                    "dropped, though it is online": "off", "asleep": "away", "an answer of another kind": "other", "no answer once connected": "other",
                    "removed there": "unpaired", "the page's server is gone": "stopped"}


def test_a_machine_that_knows_the_pairing_no_more_can_be_paired_again(two):
    two.has_paired()
    two.world.host.remove(two.world.host.pairings()[0].id)
    assert two.opens() == door.Answer("unpaired") and door.paired_with(two.folder / "desk") == frozenset()
    assert two.pairs() == door.Answer() and two.opens().link


@pytest.mark.parametrize("address", [
    "https://my-laptop.tail9999.ts.net:{port}", "https://desk-pc.tail0000.ts.net:{port}", "https://127.0.0.1:{port}", "https://100.64.0.1:{port}", "https://[::1]:{port}",
    "http://my-laptop.tail0000.ts.net:{port}", "https://my-laptop.tail0000.ts.net:443", "https://my-laptop.tail0000.ts.net", "https://my-laptop.tail0000.ts.net:{port}/",
    "https://my-laptop.tail0000.ts.net:{port}@example.com", "https://example.com:{port}", "https://my-laptop.tail0000.ts.net.example.com:{port}",
    "https://a.b.tail0000.ts.net:{port}", "https://MY-LAPTOP.tail0000.ts.net:{port}", "https://my-laptop.tail0000.ts.net:{port}\n", "https://my-laptop.tail0000.ts.net:{wide}",
    "", None, 5])
def test_it_connects_to_no_other_address(two, address):
    dialed, port = [], str(two.world.book.port)
    if isinstance(address, str):
        address = address.format(port=port, wide="".join(chr(ord(digit) + 0xFEE0) for digit in port))
    two.has_paired()
    two.visitor = two.visits(dial=lambda *asked: dialed.append(asked))
    assert two.visitor.open("my-laptop", address, "personal", "http://127.0.0.1:21600/", "my-vault").reason == "other"
    assert two.visitor.pair("my-laptop", address, "ABCDEFGH").reason == "other" and dialed == []


def test_nothing_is_sent_to_who_has_another_names_certificate(two):
    two.has_paired()
    two.serving.heard.clear()
    dial = ui_world.dialer(two.tailnet.folder, two.tailnet.port)
    two.tailnet._made_by.contexts[f"my-laptop.{ui_world.TAILNET}"] = two.tailnet._made_by.of(f"desk-pc.{ui_world.TAILNET}")
    two.visitor = two.visits(dial=dial)
    assert two.opens().reason == two.pairs().reason == "other" and two.serving.heard == []
    two.visitor = two.visits(trust=door.system_trust)
    del two.tailnet._made_by.contexts[f"my-laptop.{ui_world.TAILNET}"]
    assert two.opens().reason == "other" and two.serving.heard == []


def as_the_systems(monkeypatch, root: Path) -> None:
    """The made-up authority as the one certificate that this machine trusts."""
    if sys.platform == "win32":
        certificate = ssl.PEM_cert_to_DER_cert(root.read_text(encoding="ascii"))
        monkeypatch.setattr(ssl, "enum_certificates", lambda store: [(certificate, "x509_asn", True)] if store == "ROOT" else [])
        return
    paths = ssl.get_default_verify_paths()
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: paths._replace(openssl_cafile=str(root), openssl_capath=None))


def test_a_certificate_the_system_trusts_is_good_for_its_own_name_only(two, monkeypatch):
    """Of what a release trusts: any machine of any tailnet has a certificate
    that the system trusts, so the name in it tells the host from the others."""
    as_the_systems(monkeypatch, two.tailnet.trusted)
    two.visitor = two.visits(trust=door.system_trust)
    assert two.pairs() == door.Answer() and two.opens().link
    two.serving.heard.clear()
    two.tailnet._made_by.contexts[f"my-laptop.{ui_world.TAILNET}"] = two.tailnet._made_by.of(f"desk-pc.{ui_world.TAILNET}")
    for answer in (two.opens(), two.pairs()):
        assert answer.reason == "other" and "certificate is not valid for" in answer.detail
    assert two.serving.heard == []


def test_the_environment_changes_neither_whom_it_trusts_nor_its_way(two, monkeypatch, tmp_path):
    two.has_paired()
    two.serving.heard.clear()
    for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        monkeypatch.setenv(name, str(two.tailnet.trusted))
    monkeypatch.setenv("SSLKEYLOGFILE", str(tmp_path / "keys"))
    two.visitor = two.visits(trust=door.system_trust)
    assert two.opens().reason == "other" and two.serving.heard == [] and not (tmp_path / "keys").exists()
    for name in ("https_proxy", "HTTPS_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    two.visitor = two.visits()
    assert two.opens().link


def test_a_redirect_is_not_followed(two):
    two.has_paired()
    elsewhere = Host(0, lambda path, body, headers: (200, {}))
    two.serves(lambda path, body, headers: (307, b"", ("Location", f"http://127.0.0.1:{elsewhere.server.server_address[1]}{path}")))
    assert two.opens().reason == "other" and two.pairs("ABCDEFGH").reason == "other" and elsewhere.heard == []
    elsewhere.closes()


@pytest.mark.parametrize("answer", [{}, {"proof": None}, {"proof": "0" * 64}, {"proof": 3}, {"token": "x"}, {"paired": True}, [], b"\xff", b"[" * 60_000, b"x" * 9_000_000])
def test_a_program_in_its_place_gets_a_nonce_and_no_more(two, answer):
    two.has_paired()
    program = two.serves(lambda path, body, headers: (200, answer))
    assert two.opens().reason == "other" and two.pairs("ABCDEFGH").reason in ("other", "wrong")
    assert all(body.keys() <= {"id", "nonce"} for _, body in program.heard) and program.heard
    assert SECRET not in str(program.heard) and door.paired_with(two.folder / "desk") == {"my-laptop"}


def test_one_that_passes_everything_on_from_another_address_gets_no_secret(two):
    """It holds a machine of the tailnet, and the synced file leads to it."""
    two.has_paired()
    real, heard = two.serving, []
    attic = two.tailnet.machine("attic")

    def passes_on(path: str, body: dict, headers) -> tuple:
        heard.append(body)
        right = Asks([("Host", two.world.address), ("Origin", two.address), ("Tailscale-User-Login", ui_world.OWNER)])
        return two.answers(path, body, right)

    between = Host(0, passes_on)
    port = next(port for port in tailscale.PORTS if port != two.world.book.port)
    attic.entry(port, f"http://127.0.0.1:{between.server.server_address[1]}")
    address = f"https://attic.{ui_world.TAILNET}:{port}"
    assert two.opens(address).reason == "other" and two.pairs(address=address).reason == "wrong"
    assert [body.keys() for body in heard] == [{"id", "nonce"}, {"nonce"}] and real.heard
    between.closes()


def test_a_link_is_made_of_a_token_alone(two, monkeypatch):
    two.has_paired()
    monkeypatch.setitem(globals(), "token_for", lambda account, visit: "x&next=https://example.com")
    assert two.opens().reason == "other"


def test_the_hosts_file_alone_opens_nothing(two):
    two.has_paired()
    [pairing] = two.world.book.pairings
    ui_world.write(two.folder / "desk", f".erudition/{door.PAIRED}", json.dumps({"my-laptop": pairing.hash}))
    assert two.opens().reason in ("unpaired", "other")
    assert two.world.host.asked_to_open({**ASKED, "secret": pairing.hash}, here(two.world), token_for) == {"reason": "unpaired"}


@pytest.mark.parametrize("text", ["", "[]", "{", '{"my-laptop": 3}', '{"my-laptop": "short"}'])
def test_a_visitors_file_that_is_cut_short_pairs_with_nobody(two, text):
    two.has_paired()
    ui_world.write(two.folder / "desk", f".erudition/{door.PAIRED}", text)
    assert door.paired_with(two.folder / "desk") == frozenset() and two.opens() == door.Answer("unpaired")
    assert two.pairs() == door.Answer() and two.opens().link


def test_a_visitors_file_that_another_program_holds_forgets_no_machine(two, monkeypatch):
    """On Windows. Read as an empty one, the next pairing would write the
    others away, and a machine that is paired would count as one that isn't."""
    file, others = two.folder / "desk/.erudition" / door.PAIRED, {"garden-pc": "s" * 43}
    ui_world.write(two.folder / "desk", f".erudition/{door.PAIRED}", json.dumps(others))
    reads = door.read_text

    def held(path: Path, *within: float) -> str:
        if path == file:
            raise PermissionError(13, "held")
        return reads(path, *within)

    code = two.world.host.new_code()
    with monkeypatch.context() as patched:
        patched.setattr(door, "read_text", held)
        for answer in (two.pairs(code), two.opens()):
            assert answer.reason == "other" and "can't be read" in answer.detail and str(file) not in answer.detail
        with pytest.raises(PermissionError):
            door.paired_with(two.folder / "desk")
    assert json.loads(file.read_text(encoding="utf-8")) == others
    assert two.pairs(code) == door.Answer(), "the code wasn't spent on it"
    assert two.opens().link and door.paired_with(two.folder / "desk") == {"garden-pc", "my-laptop"}


def test_it_is_paired_with_nobody_once_a_release_shuts_it(two, monkeypatch):
    two.has_paired()
    monkeypatch.setattr(door, "RELEASED", False)
    assert door.paired_with(two.folder / "desk") == frozenset()
