"""The second entrance of the page's server (v22/01): its switch, the pairings
of other machines, and what one machine's server asks another's. Tailscale is
`ui_world`'s stand-in, and between two servers stands its relay, which adds and
removes headers as the real one did (specs/v22/evidence/connection.md): that
the real one still does is seen by the ticket's check 14 alone."""

from __future__ import annotations

import datetime as dt
import json
import sys
import threading
from pathlib import Path

import pytest

import ui_world
from erudition import door, tailscale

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
        self.tailscale = ui_world.Tailscale(folder / "tailnet", "my-laptop")
        self.entrance, self.told, self.cannot_tell = Entrance(), [], None
        self.now = dt.datetime(2026, 3, 9, 12, tzinfo=dt.timezone.utc).timestamp()
        self.host = self.starts()

    def starts(self, **limits: float) -> door.Host:
        """The host of a server that starts on what is there."""
        self.entrance = Entrance(*self.entrance.taken)
        asked = tailscale.Tailscale(self.tailscale.command, answers_in=5, changes_in=limits.pop("changes_in", 5))
        return door.Host(self.vault, asked, self.entrance, lambda: self.cannot_tell, self.tells, door.Limits(**limits), lambda: self.now)

    def tells(self) -> None:
        self.told.append(door.address_of(self.vault))

    @property
    def book(self) -> door.Switch:
        return door.Book(self.vault / ".erudition" / door.SWITCH).now()

    @property
    def address(self) -> str:
        return f"my-laptop.{ui_world.TAILNET}:{self.book.port}"


@pytest.fixture
def released(monkeypatch):
    monkeypatch.setattr(door, "RELEASED", True)


@pytest.fixture
def world(tmp_path, released):
    world = World(tmp_path)
    yield world
    world.host.finish()


def test_it_isnt_released_before_the_user_has_seen_it(tmp_path):
    """Ticket 10 records that they have, and changes the constant and this."""
    assert door.RELEASED is False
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


@pytest.mark.parametrize("changed, says", [
    ({"backend": "Stopped"}, "isn't running"), ({"backend": "NeedsLogin"}, "isn't running"), ({"certs": []}, "HTTPS"), ({"plays": ["no daemon"]}, "isn't running"),
    ({"plays": ["tagged"]}, "no person"), ({"plays": ["denied"]}, "administrator"), ({"plays": ["mute"]}, "didn't answer"), ({"plays": ["silent"]}, "didn't answer"),
    ({"plays": ["after"]}, "didn't answer")])
def test_when_tailscale_cant_it_says_so_and_leaves_nothing_half_on(world, changed, says):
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
