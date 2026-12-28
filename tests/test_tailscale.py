"""What Erudition asks of Tailscale (v22/01, rule 2), against `ui_world`'s
stand-in, which answers as 1.106.4 did on 2026-12-25: that the real one still
does is seen by check 14 of the ticket alone."""

from __future__ import annotations

import os
import sys
import time

import pytest

import ui_world
from erudition import tailscale

INSTALLED = tailscale.installed
"""The real one, which no other test calls (`conftest._no_real_tailscale`)."""
PORT = 21712
TARGET = f"http://127.0.0.1:{PORT}"


@pytest.fixture
def stand_in(tmp_path):
    return ui_world.Tailscale(tmp_path / "tailnet", "desk-pc")


@pytest.fixture
def program(stand_in):
    return tailscale.Tailscale(stand_in.command)


def test_it_says_who_this_machine_is_and_who_owns_it(stand_in, program, tmp_path):
    ui_world.Tailscale(tmp_path / "tailnet", "my-laptop").becomes(online=False)
    me = program.me()
    assert (me.name, me.tailnet, me.owner, me.has_certificate) == ("desk-pc.tail0000.ts.net", "tail0000.ts.net", ui_world.OWNER, True)
    assert me.online == {"my-laptop.tail0000.ts.net": False}
    assert stand_in.asked == [["status", "--json"]]


@pytest.mark.parametrize("changed, said", [
    ({"backend": "Stopped"}, "isn't running"), ({"backend": "NeedsLogin"}, "isn't running"), ({"plays": ["no daemon"]}, "isn't running"),
    ({"name": ""}, "can't be read"), ({"login": ""}, "belongs to no person"), ({"plays": ["tagged"]}, "belongs to no person")])
def test_a_tailscale_that_is_no_use_says_why(stand_in, program, changed, said):
    stand_in.becomes(**changed)
    with pytest.raises(tailscale.Unavailable, match=said) as raised:
        program.me()
    assert not raised.value.is_silent


NO_ANSWER = ["", "[]", "{", "[" * 100_000]


@pytest.mark.parametrize("printed", [*NO_ANSWER, '{"BackendState": "Running"}', '{"BackendState": "Running", "Self": 3}'])
def test_a_status_of_another_shape_is_no_answer(printed):
    with pytest.raises(tailscale.Unavailable):
        tailscale.Tailscale((sys.executable, "-c", f"print({printed!r})")).me()


@pytest.mark.parametrize("printed", [*NO_ANSWER, '{"TCP": 3}', '{"TCP": {"x": {}}}', '{"Web": {"desk-pc": {}}}', '{"Foreground": [1]}'])
def test_entries_of_another_shape_are_no_answer(printed):
    with pytest.raises(tailscale.Unavailable):
        tailscale.Tailscale((sys.executable, "-c", f"print({printed!r})")).entry(PORT, "desk-pc.tail0000.ts.net")


def test_one_that_is_not_installed_or_says_nothing(stand_in, tmp_path):
    with pytest.raises(tailscale.Unavailable, match="isn't installed"):
        tailscale.Tailscale((str(tmp_path / "nowhere"),)).me()
    stand_in.plays("mute")
    begun = time.monotonic()
    with pytest.raises(tailscale.Unavailable, match="didn't answer in 1 second") as raised:
        tailscale.Tailscale(stand_in.command, answers_in=1).me()
    assert raised.value.is_silent and time.monotonic() - begun < 10


def test_an_entry_is_added_and_removed_by_its_port_and_no_other_is_touched(stand_in, program):
    stand_in.entry(443, "http://127.0.0.1:3000")
    me = program.me()
    assert program.entry(PORT, me.name) == "none"
    program.add(PORT)
    assert program.entry(PORT, me.name) == "ours"
    assert stand_in.entries == {f"{me.name}:443": {"/": "http://127.0.0.1:3000"}, f"{me.name}:{PORT}": {"/": TARGET}}
    program.remove(PORT)
    assert program.entry(PORT, me.name) == "none" and stand_in.entries == {f"{me.name}:443": {"/": "http://127.0.0.1:3000"}}
    assert stand_in.changes == [["serve", "--bg", f"--https={PORT}", TARGET], ["serve", f"--https={PORT}", "off"]]


ANOTHERS = {
    "another program": {"TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9"}}}}},
    "a second path": {"TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {
        "Handlers": {"/": {"Proxy": TARGET}, "/api": {"Proxy": "http://127.0.0.1:9"}}}}},
    "a path below the door's": {"TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Proxy": f"{TARGET}/x"}}}}},
    "a program in the foreground": {
        "TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Proxy": TARGET}}}},
        "Foreground": {"a1": {"TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9"}}}}}}},
    "bare TCP": {"TCP": {"21712": {"TCPForward": "127.0.0.1:21712"}}},
    "TLS that ends at the port": {"TCP": {"21712": {"TCPForward": "127.0.0.1:21712", "TerminateTLS": "desk-pc.tail0000.ts.net"}}},
    "plain HTTP": {"TCP": {"21712": {"HTTP": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Proxy": TARGET}}}}},
    "the internet": {"TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Proxy": TARGET}}}},
                     "AllowFunnel": {"desk-pc.tail0000.ts.net:21712": True}},
    "a folder": {"TCP": {"21712": {"HTTPS": True}}, "Web": {"desk-pc.tail0000.ts.net:21712": {"Handlers": {"/": {"Path": "/tmp"}}}}},
}


@pytest.mark.parametrize("serve", ANOTHERS.values(), ids=ANOTHERS)
def test_whatever_else_stands_at_the_port_is_anothers(stand_in, program, serve):
    stand_in.becomes(serve=serve)
    assert program.entry(PORT, "desk-pc.tail0000.ts.net") == "another's"


def test_an_entry_under_the_machines_former_name_leads_nowhere_now(stand_in, program):
    """Tailscale keeps an entry by the machine's name of that moment."""
    program.add(PORT)
    assert program.entry(PORT, "new-name.tail0000.ts.net") == "former"
    stand_in.becomes(name="new-name.tail0000.ts.net")
    program.add(PORT)
    assert program.entry(PORT, "new-name.tail0000.ts.net") == "ours", "the old one beside it leads to the door as well"


@pytest.mark.parametrize("part, said", [("denied", "only an administrator"), ("silent", "didn't answer in 1 second"), ("no daemon", "isn't running")])
def test_a_change_that_fails_says_why(stand_in, part, said):
    program = tailscale.Tailscale(stand_in.command, changes_in=1)
    stand_in.plays(part)
    for change in (program.add, program.remove):
        with pytest.raises(tailscale.Unavailable, match=said) as raised:
            change(PORT)
        assert raised.value.is_silent == (part == "silent")


def test_on_linux_a_refused_change_names_the_command_that_allows_it(stand_in, program):
    """There a login other than root has to be named to Tailscale once
    (its CLI reference, `tailscale set --operator`); elsewhere it needn't."""
    stand_in.plays("denied")
    with pytest.raises(tailscale.Unavailable) as raised:
        program.add(PORT)
    assert ("sudo tailscale set --operator=$USER" in str(raised.value)) == sys.platform.startswith("linux")


def test_a_change_that_is_given_up_goes_on_nowhere(tmp_path):
    """Tailscale's own command is a script that starts the real program. It
    waits for as long as Serve isn't enabled, and would add the entry then."""
    late = tmp_path / "late"
    inner = f"import time, pathlib; time.sleep(2); pathlib.Path({str(late)!r}).write_text('x')"
    outer = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {inner!r}])"
    with pytest.raises(tailscale.Unavailable):
        tailscale.Tailscale((sys.executable, "-c", outer), changes_in=0.7).add(PORT)
    time.sleep(2.5)
    assert not late.exists()


def test_no_port_but_the_doors_is_ever_changed(stand_in, program):
    for port in (443, 21600, 21800, 0):
        for change in (program.add, program.remove):
            with pytest.raises(ValueError):
                change(port)
    assert stand_in.asked == []


def test_the_installed_one_is_found_beside_the_path_too(tmp_path, monkeypatch):
    """A server that a desktop program started has a short PATH."""
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    place = tmp_path / "place"
    place.mkdir()
    file = place / ("tailscale.exe" if sys.platform == "win32" else "tailscale")
    file.write_text("", encoding="utf-8")
    file.chmod(0o755)
    monkeypatch.setattr(tailscale, "PLACES", (str(place),))
    [found] = INSTALLED()
    assert os.path.normcase(found) == os.path.normcase(file), "Windows gives the suffix as PATHEXT has it"
    monkeypatch.setattr(tailscale, "PLACES", ())
    assert INSTALLED() is None
