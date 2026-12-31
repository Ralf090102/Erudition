"""scripts/page_speed.py, and with it the page's targets (v21 D7), on a built
vault of 1,000 notes and 60 sessions. The server runs in this process, and
times are processor times held to the machine's pace: a machine that is busy
with other tests is no slower by them. `erudition` is this checkout's, which
starts no server here. T3 Code is `page_world`'s stand-in, no sync runs, and
the transcripts are made up in the shape tests/test_sessions_loads.py holds
against real ones."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

import pace
import page_world
import ui_world
from erudition import changes, inputsread, project, sessionrepo, sessions, threadpage, ui, vaultscan
from test_page_data import Page

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "page_speed.py"
_spec = importlib.util.spec_from_file_location("page_speed", SCRIPT)
assert _spec is not None and _spec.loader is not None
page_speed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(page_speed)

BAKERY = "01-Projects/Bakery/Bakery.md"
REFERENCE_PASS, REFERENCE_WALK = 0.09, 0.006
"""`pace.a_pass()`, and a bare walk of such a vault as the page's server goes
through it, on the Mac whose times the targets are."""
ROOM = 1.3 if sys.platform == "win32" else 1.0
OLD_DECISIONS = "".join(f"- 2025-{1 + n // 28:02}-{1 + n % 28:02}: {'the old way of it, told at length; ' * 14}number {n}.\n" for n in range(120))
CLI = ("import sys\nfrom erudition import launch\nlaunch.launch_server = lambda vault: None\n"
       "from erudition import cli\nsys.exit(cli.main(sys.argv[1:]))\n")
ERUDITION = (sys.executable, "-P", "-c", CLI)


def session(tmp: Path, folder: str, n: int) -> Path:
    log = page_world.Transcript(str(uuid.uuid4()), tmp / folder)
    log.prompt("Plan the next version" if n % 2 else "Mend the prices")
    for turn in range(12):
        log.tool("Read", {"file_path": str(tmp / "code/Shop-Site/docs" / f"page-{(n + turn) % 30}.md")}, "x" * 500, 1000)
        log.tool("mcp__my-notes__read_note", {"path": f"02-Areas/A{(turn * 7) % 60}/Note {(turn * 7 + 1) % 960}.md"}, "y" * 500, 1000)
    path = log.save(tmp / "home/.claude")
    at = time.time() - 3600 * (n + 1)
    os.utime(path, (at, at))
    return path


@pytest.fixture
def built(tmp_path, monkeypatch) -> Path:
    """`page_world`'s vault with 960 more notes, forty projects and 120 old
    decisions of the Bakery, 62 KB of them. Its sessions were in the repo's
    folder and in worktrees that are gone."""
    vault = page_world.build(tmp_path, monkeypatch)
    assert tmp_path in Path.home().parents
    for n in range(960):
        links = " ".join(f"[[Note {(n * k + 7) % 960}]]" for k in range(1, 6))
        ui_world.write(vault, f"{f'01-Projects/P{n % 40}' if n % 5 == 0 else f'02-Areas/A{n % 60}'}/Note {n}.md",
                       f"---\ntype: note\n---\n\n# Note {n}\n\n{links}\n" + "Some text of the note, a line.\n" * 40)
    for n in range(40):
        ui_world.write(vault, f"01-Projects/P{n}/P{n}.md", ui_world.project("building", "", "### Now\n- [ ] One\n- [ ] Two\n"))
    page_world.declare_inputs(vault)
    note = vault / BAKERY
    note.write_text(note.read_text(encoding="utf-8").replace("## Decisions\n", f"## Decisions\n{OLD_DECISIONS}"), encoding="utf-8", newline="\n")
    for n in range(55):
        session(tmp_path, f"home/.t3/worktrees/Shop-Site/t3-{n % 12:04}" if n % 3 else "code/Shop-Site", n)
    ui_world.write(vault, page_speed.MARKER, "Built for a measurement.\n")
    return vault


@pytest.fixture
def server(built) -> Iterator[ui.Server]:
    page = Page(split_after=3600)
    ui._write_state(built / ".erudition/ui.json", page.server, "personal")
    yield page.server
    page.close()


def slower() -> float:
    """How many times as long as that Mac this machine takes, by what is
    slower here: its processor or its file system. The walk is the server's
    own: `lint`'s asks each file, which takes Python 3.11 on Windows so long
    that a limit held to it let pass a page that reads every note again.

    Windows gets `ROOM` besides. Processor time moves there in steps of
    15.6 ms, and a limit is taken at another moment than what it is for: in
    44 measurements Home came as near as 1.38 times below its limit (94 ms
    under 130), and with its improvement taken out no nearer than 2.4 times
    above it. This leaves some 1.8 on both sides (2026-12-24)."""
    vault, looks = Path(os.environ["ERUDITION_VAULT_PATH"]), vaultscan._Files()
    looks.look()
    walk = pace.seconds(lambda: vaultscan._Walk(vault, looks.look()))
    return ROOM * max(pace.a_pass() / REFERENCE_PASS, walk / REFERENCE_WALK)


NO_LIMIT = 1_000
"""`slower` for a run whose answers count and whose times don't."""


def run(capsys, *argv: object, seconds: int = 1, slower: Callable[[], float] = slower) -> tuple[int, list[str]]:
    code = page_speed.main([*map(str, argv), "--seconds", str(seconds), "--slower", f"{slower():.2f}"], ERUDITION, time.process_time)
    return code, capsys.readouterr().out.splitlines()


SAID = {
    "questions": r"\d s of questions: vault files read \d+, documents sent \d+",
    "home": r"Home after one note's change: (\d+) ms, under (\d+) ms",
    "project": r"The largest of \d+ project pages: [\d.]+ KB, under 45 KB",
    "inputs": r"Inputs of the project with most sessions \(\d+\), asked again: (\d+) ms, under (\d+) ms",
}
AGAIN = r"  Something changed in these \d s: vault files read \d+, documents sent \d+\. Asking again\."


def notes(vault: Path) -> dict[str, bytes]:
    return {path.relative_to(vault).as_posix(): path.read_bytes() for path in vault.rglob("*")
            if path.is_file() and not {".git", ".erudition"} & set(path.parts)}


def test_a_built_vault_meets_the_four_targets(built, server, capsys):
    """And what it says names nothing of the vault, which is as it was. The
    two that are times have no limit here: they are the next test's."""
    before, logins = notes(built), dict(server.session.logins)
    code, said = run(capsys, "--built", built, seconds=3, slower=lambda: NO_LIMIT)
    said = [line for line in said if not re.fullmatch(AGAIN, line)]
    assert (code, [line.partition(" ")[0] for line in said]) == (0, ["met"] * 4), said
    assert all(re.fullmatch(rf"met +{pattern}", line) for line, pattern in zip(said, SAID.values(), strict=True)), said
    assert said[0].endswith("read 0, documents sent 0") and "(60)" in said[3]
    assert notes(built) == before and server.session.logins == logins


@pytest.mark.speed
@pytest.mark.parametrize("target", ["home", "inputs"])
def test_a_built_vault_meets_the_targets_in_time(built, server, capsys, within, target):
    said = run(capsys, "--built", built, "--only", target)[1]
    found = re.fullmatch(rf"(?:met|missed) +{SAID[target]}", said[-1])
    assert found, said
    took, limit = map(int, found.groups())
    within(took / 1000, limit / 1000, target)


def keeps_its_ticked_objectives(vault: Path) -> None:
    """The Bakery's note with 110 more, each ticked and as long as a real one."""
    note = vault / BAKERY
    done = "".join(f"- [x] Objective {n}: what was to be done, told in the words of a person who plans, and why it mattered then \u2705 2026-02-{1 + n % 28:02}\n"
                   for n in range(110))
    note.write_text(note.read_text(encoding="utf-8").replace("### Later\n", f"{done}### Later\n"), encoding="utf-8", newline="\n")


def threads_at_work(vault: Path, tmp: Path, count: int) -> None:
    """On the Bakery's site, begun half an hour ago."""
    began = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=30)
    for n in range(count):
        log = page_world.Transcript(str(uuid.uuid4()), tmp / "code/Shop-Site")
        log.prompt("Build the next part")
        log.title(f"Build part {n} of the holiday menu and its prices")
        for turn in range(12):
            log.tool("Read", {"file_path": f"docs/page-{turn}.md"}, "x" * 500, 1000 * (turn + 1))
        log.lines = [line.replace("2026-03-10T07:", f"{began:%Y-%m-%dT%H:}") for line in log.lines]
        threadpage.bind(vault, f"thread-at-work-{n}", str(log.save(tmp / "home/.claude")))


def test_the_largest_project_keeps_its_size_with_ten_more_threads(built, server, capsys, tmp_path):
    """Its note keeps every objective it ever ticked."""
    keeps_its_ticked_objectives(built)
    threads_at_work(built, tmp_path, 10)
    code, said = run(capsys, "--built", built, "--only", "project")
    assert code == 0 and re.fullmatch(rf"met +{SAID['project']}", said[-1]), said
    document, _, size = tab_of(server).load("/api/project", {"path": BAKERY})
    assert len(document["threads"]) == 10 and len(document["objectives"]["items"]) > 110 and size < page_speed.PROJECT_BYTES


def tab_of(server: ui.Server) -> Any:
    page = page_speed.Page()
    page.port, (page.key, _) = server.server_port, server.session.log_in(server.session.new_token("personal"))
    return page


def two_hundred_new(vault: Path) -> None:
    """Decisions of this week in the Bakery's note, each as long as a real
    one."""
    note, today = vault / BAKERY, dt.datetime.now().astimezone().date()
    new = "".join(f"- {today - dt.timedelta(days=n % 5)} (user): Number {n}. Why: {'a reason that is told at length ' * 8}. Beat: {'another way ' * 8}.\n"
                  for n in range(200))
    note.write_text(note.read_text(encoding="utf-8").replace("## Decisions\n", f"## Decisions\n{new}"), encoding="utf-8", newline="\n")


def memories_after_a_change(built: Path, server: ui.Server) -> list[float]:
    """What the memories took after each of ten changes of the note with two
    hundred new decisions, which each show at once."""
    two_hundred_new(built)
    page, note, took = tab_of(server), built / BAKERY, []
    text = note.read_text(encoding="utf-8")
    page.load("/api/memories", {})
    for turn in range(10):
        note.write_text(text.replace("Number 0.", f"Turn {turn}."), encoding="utf-8", newline="\n")
        began = time.process_time()
        new = page.load("/api/memories", {})[0]["new"]
        took.append(time.process_time() - began)
        assert f"Turn {turn}." in [item["title"] for item in new["items"]]
        assert 200 <= new["total"] <= 210 and len(new["items"]) >= 150 and len(json.dumps(new, ensure_ascii=False).encode()) < 100_000
    return took


def test_the_memories_show_a_change_among_two_hundred_new_decisions(built, server):
    """The time is the next test's."""
    memories_after_a_change(built, server)


@pytest.mark.speed
def test_the_memories_with_two_hundred_new_decisions_are_there_in_no_time(built, server, within):
    """In the time that Home has, the other document that reads every
    project's decisions."""
    within(sorted(memories_after_a_change(built, server))[5], page_speed.HOME_MS / 1000 * slower(), "the memories")


def reads_every_note(monkeypatch) -> None:
    """Without `vaultscan`'s memory: each look opens every note."""
    real = vaultscan.Kept._walk

    def walk(self, before):
        self._read = {}
        return real(self, before)

    monkeypatch.setattr(vaultscan.Kept, "_walk", walk)


def places_every_session_again(monkeypatch) -> None:
    """Whose repo a session was in is looked up in every project's note, for
    each of the folders. Only the project with most sessions is asked for: all
    42 took a busy Windows machine up to 581 s (2026-12-24), and CI ends a
    test after 300."""
    monkeypatch.setattr(page_speed.Speed, "projects", [(0, BAKERY)])

    def of(self, folder: str, ask: sessionrepo.Ask) -> tuple[str, str] | None:
        found = sessionrepo.of(ui_world.config(), folder, None)
        return (found.repo, found.note.rel) if found else None

    monkeypatch.setattr(sessionrepo.Projects, "of", of)


Broken = Callable[[pytest.MonkeyPatch], None]
WITHOUT: dict[str, tuple[str, Broken]] = {
    "what was read of the vault": ("questions", reads_every_note),
    "decisions on demand": ("project", lambda monkeypatch: monkeypatch.setattr(project, "DECISIONS_SHOWN", 1000)),
}
SLOWER_WITHOUT: dict[str, tuple[str, Broken]] = {
    "the notes that didn't change": ("home", reads_every_note),
    "where each session belongs": ("inputs", places_every_session_again),
}


@pytest.mark.speed
@pytest.mark.parametrize("improvement", list(SLOWER_WITHOUT))
def test_a_target_in_time_takes_much_longer_without_what_it_was_reached_by(built, server, capsys, monkeypatch, within, improvement):
    """Held to the time with it, here and now. The target's own limit doesn't
    tell the two apart on every machine: a Linux runner that takes half as
    long again over a text opens files so fast that Home had read all notes
    in 57 ms, under its limit of 76 (2026-12-24)."""
    target, take_out = SLOWER_WITHOUT[improvement]

    def took() -> int:
        said = run(capsys, "--built", built, "--only", target)[1]
        found = re.fullmatch(rf"(?:met|missed) +{SAID[target]}", said[-1])
        assert found, said
        return int(found[1])

    with_it = took()
    take_out(monkeypatch)
    within(1.5 * with_it / 1000, took() / 1000, "half as long again with it")


@pytest.mark.parametrize("improvement", list(WITHOUT))
def test_a_target_is_missed_without_what_it_was_reached_by(built, server, capsys, monkeypatch, improvement):
    target, take_out = WITHOUT[improvement]
    take_out(monkeypatch)
    code, said = run(capsys, "--built", built, "--only", target)
    assert code == 1 and re.fullmatch(rf"missed +{SAID[target]}", said[-1]), said
    assert len(said) == (5 if target == "questions" else 1)


def test_documents_that_are_sent_again_unchanged_are_a_miss(built, server, capsys, monkeypatch):
    """A tag that says something else at each question."""
    real, asked = changes.tag_of, iter(range(10**6))
    monkeypatch.setattr(ui.Server, "_tag", lambda self, topic, view, look: real(f"{topic} {next(asked)}"))
    code, said = run(capsys, "--only", "questions")
    assert code == 1 and re.fullmatch(rf"missed +{SAID['questions']}", said[-1]), said
    assert " read 0, " in said[-1] and not said[-1].endswith(" 0")


def test_a_run_in_which_something_changed_is_said_and_starts_again(built, server, capsys, monkeypatch):
    asked, real = [], page_speed.Page.changed

    def changed(self, tags):
        asked.append(tags)
        if len(asked) == 1:
            ui_world.write(built, "02-Areas/A1/Note 1.md", "Another program wrote this.\n")
        return real(self, tags)

    monkeypatch.setattr(page_speed.Page, "changed", changed)
    code, said = run(capsys, "--only", "questions")
    assert code == 0 and re.fullmatch(AGAIN, said[0]) and re.fullmatch(rf"met +{SAID['questions']}", said[-1]), said


def test_a_vault_that_wasnt_built_is_only_read(built, server, capsys):
    """Home then has no limit: nothing may be changed for it."""
    (built / page_speed.MARKER).unlink()
    before = {path: path.stat().st_mtime_ns for path in built.rglob("*") if path.is_file() and ".erudition" not in path.parts}
    code, said = run(capsys, "--only", "home")
    assert code == 0 and len(said) == 1 and re.fullmatch(r" +Home, the median of 10 polls: \d+ ms", said[0]), said
    code, said = run(capsys, "--built", built)
    assert code == 2 and said == [f"Not measured: --built is for a vault that was built for this, with the file {page_speed.MARKER}."]
    assert {path: path.stat().st_mtime_ns for path in built.rglob("*") if path.is_file() and ".erudition" not in path.parts} == before


def test_a_vault_the_server_doesnt_read_is_left_as_it_was(built, server, capsys, tmp_path):
    other = tmp_path / "other"
    ui_world.write(other, page_speed.MARKER, "Built.\n")
    ui_world.write(other, "Note.md", "A note.\n")
    code, said = run(capsys, "--built", other, "--only", "home")
    assert (code, said) == (2, ["Not measured: the server doesn't read the vault that --built names."])
    assert (other / "Note.md").read_text(encoding="utf-8") == "A note.\n"


def test_what_the_program_says_when_it_fails_is_not_repeated(capsys):
    """It can name the vault, and the script's output is passed around."""
    fails = (sys.executable, "-c", "print('my-notes is broken'); raise SystemExit(1)")
    assert page_speed.main([], fails) == 2
    assert capsys.readouterr().out == "Not measured: `erudition ui --link` failed. Run it to see why.\n"
    assert page_speed.main(["--erudition", "no-such-program-here"]) == 2
    assert capsys.readouterr().out == "Not measured: `erudition ui --link` didn't run.\n"


def the_note(vault: Path) -> Path:
    """The one that `--built` changes: the first in the order of paths."""
    return min(path for path in vault.rglob("*.md") if not any(part.startswith(".") for part in path.relative_to(vault).parts))


@pytest.mark.parametrize("when", ["at once", "half way"])
def test_a_note_that_cant_be_written_ends_it_in_order(built, server, capsys, monkeypatch, when):
    """Half way the disk is full, as the refusal stands for."""
    note, logins, left = the_note(built), dict(server.session.logins), [3]
    whole, real = note.read_bytes(), Path.open

    def opens(self, mode="r", *args, **kwargs):
        if self == note and mode != "rb":
            left[0] -= 1
            if left[0] < 0:
                raise OSError(28, "No space left on device", str(self))
        return real(self, mode, *args, **kwargs)

    note.chmod(0o444) if when == "at once" else monkeypatch.setattr(Path, "open", opens)
    code, said = run(capsys, "--built", built, "--only", "home")
    assert (code, said) == (2, ["Not measured: a note of the built vault couldn't be written."])
    assert note.read_bytes() == whole and server.session.logins == logins
    note.chmod(0o644)


def test_a_note_that_cant_be_put_back_is_said(built, server, capsys, monkeypatch):
    note, real = the_note(built), page_speed.Page.topic

    def topic(self, topic: str) -> str:
        note.chmod(0o444)
        return real(self, topic)

    monkeypatch.setattr(page_speed.Page, "topic", topic)
    code, said = run(capsys, "--built", built, "--only", "inputs")
    note.chmod(0o644)
    assert (code, said) == (2, ["Not measured: the note of the built vault that was changed couldn't be put back: it has empty lines more at its end."])


def test_an_error_nobody_foresaw_names_nothing(built, server, capsys, monkeypatch):
    logins = dict(server.session.logins)

    def changed(self, tags):
        raise KeyError(f"project:{BAKERY}")

    monkeypatch.setattr(page_speed.Page, "changed", changed)
    code, said = run(capsys, "--only", "questions")
    assert code == 2 and len(said) == 1 and re.fullmatch(r"Not measured: a KeyError in line \d+ of the script\.", said[0]), said
    assert capsys.readouterr().err == "" and server.session.logins == logins


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a program without telling it")
@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT", "SIGHUP"])
def test_a_signal_ends_it_in_order(built, server, tmp_path, name):
    """It comes while the note is changed. The program then ends as one does
    that the signal itself ended."""
    note, logins = the_note(built), dict(server.session.logins)
    whole, number = note.read_bytes(), getattr(signal, name)
    erudition = tmp_path / "erudition"
    erudition.write_text(f"#!/bin/sh\nexec {shlex.join(ERUDITION)} \"$@\"\n", encoding="utf-8")
    erudition.chmod(0o755)
    asked = [sys.executable, str(SCRIPT), "--erudition", str(erudition), "--built", str(built), "--only", "home"]
    script = subprocess.Popen(asked, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                              preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
    try:
        until = time.monotonic() + 60
        while note.read_bytes() == whole and time.monotonic() < until:
            time.sleep(0.005)
        assert len(server.session.logins) == len(logins) + 1
        script.send_signal(number)
        said = script.communicate(timeout=60)[0]
    finally:
        script.kill()
    assert (script.returncode, said) == (-number, "")
    assert note.read_bytes() == whole and server.session.logins == logins


@pytest.mark.parametrize("step", ["the note is put back", "it signs out"])
def test_a_signal_that_comes_while_it_ends_leaves_no_step_out(built, server, capsys, monkeypatch, step):
    """Ctrl-C at the first of what the step does."""
    note, logins, sent = the_note(built), dict(server.session.logins), []
    whole = note.read_bytes()

    def once_with_a_signal(real):
        def does(*args, **kwargs):
            if not sent and (step == "the note is put back" or "/api/bye" in args):
                sent.append(True)
                signal.raise_signal(signal.SIGINT)
            return real(*args, **kwargs)
        return does

    if step == "the note is put back":
        monkeypatch.setattr(page_speed.os, "truncate", once_with_a_signal(os.truncate))
    else:
        monkeypatch.setattr(page_speed.Page, "ask", once_with_a_signal(page_speed.Page.ask))
    with pytest.raises(page_speed.Ended):
        run(capsys, "--built", built, "--only", "home")
    assert sent and note.read_bytes() == whole and server.session.logins == logins


@pytest.mark.parametrize("step", ["the note is put back", "it signs out"])
def test_no_later_signal_breaks_into_the_way_out(built, server, capsys, monkeypatch, step):
    """Ctrl-C while it measures, and again each time it begins the step."""
    note, logins, sent = the_note(built), dict(server.session.logins), []
    whole = note.read_bytes()

    def with_a_signal(real, number, when=lambda args: True):
        def does(*args, **kwargs):
            if (len(sent) == number or (number and sent)) and when(args):
                sent.append(True)
                signal.raise_signal(signal.SIGINT)
            return real(*args, **kwargs)
        return does

    monkeypatch.setattr(page_speed.Page, "topic", with_a_signal(page_speed.Page.topic, 0, lambda args: note.read_bytes() != whole))
    if step == "the note is put back":
        monkeypatch.setattr(page_speed.os, "truncate", with_a_signal(os.truncate, 1))
    else:
        monkeypatch.setattr(page_speed.Page, "ask", with_a_signal(page_speed.Page.ask, 1, lambda args: "/api/bye" in args))
    with pytest.raises(page_speed.Ended):
        run(capsys, "--built", built, "--only", "home")
    assert len(sent) >= 2 and note.read_bytes() == whole and server.session.logins == logins


def asked_five_times_more(built: Path, monkeypatch, read_on: bool, size: int) -> tuple[float, list[float]]:
    """What a session of `size` bytes takes to read, and what each question
    took after it went on by one turn."""
    log = page_world.Transcript(str(uuid.uuid4()), built.parent / "code/Shop-Site")
    log.prompt("Go on")
    log.tool("Bash", {"command": "cat README.md"}, "z" * 4000, 1000)
    turn = "".join(line + "\n" for line in log.lines[1:])
    log.lines += (turn * (size // len(turn))).splitlines()
    path = log.save(built.parent / "home/.claude")
    if not read_on:
        monkeypatch.setattr(inputsread, "READ_ON", 0)
    monkeypatch.setattr(inputsread, "WAIT", 60.0)
    whole = pace.seconds(lambda: sessions.PROVIDERS["claude"].open(path).read())
    asked = inputsread.Comparison(ui_world.config())
    first, took = asked.document(BAKERY, None), []
    for _ in range(5):
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(turn)
        began = time.process_time()
        said = asked.document(BAKERY, None)
        took.append(time.process_time() - began)
    asked.stop()
    assert first and said and first["sessions"] == said["sessions"] == 61
    return whole, took


@pytest.mark.parametrize("read_on", [True, False])
def test_a_long_session_that_goes_on_costs_what_it_added(built, monkeypatch, read_on):
    """It counts once, however often it goes on. The time is the next test's."""
    asked_five_times_more(built, monkeypatch, read_on, 60_000)


@pytest.mark.speed
@pytest.mark.parametrize("read_on", [True, False])
def test_a_question_after_a_long_session_went_on_takes_no_time(built, monkeypatch, within, read_on):
    """What took the most of an answer from within a running session: all it
    held, 12 MB here, was read again at each question. Without `READ_ON` it
    still is, or the limit would tell nothing."""
    whole, took = asked_five_times_more(built, monkeypatch, read_on, 12_000_000)
    usual = sorted(took)[2]
    within(*((usual, whole / 2, "a question") if read_on else (whole / 2, usual, "half a reading")))
