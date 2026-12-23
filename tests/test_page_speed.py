"""scripts/page_speed.py, and with it the page's targets (v21 D7), on a built
vault of 1,000 notes and 60 sessions. The server runs in this process, and
times are processor times held to the machine's pace: a machine that is busy
with other tests is no slower by them. `erudition` is this checkout's, which
starts no server here. T3 Code is `page_world`'s stand-in, no sync runs, and
the transcripts are made up in the shape tests/test_sessions_loads.py holds
against real ones."""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import pace
import page_world
import ui_world
from erudition import changes, inputsread, project, sessions, ui, vaultscan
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
    assert "pytest-of" in str(Path.home())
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
    that a limit held to it let pass a page that reads every note again."""
    vault, looks = Path(os.environ["ERUDITION_VAULT_PATH"]), vaultscan._Files()
    looks.look()
    walk = pace.seconds(lambda: vaultscan._Walk(vault, looks.look()))
    return max(pace.a_pass() / REFERENCE_PASS, walk / REFERENCE_WALK)


def run(capsys, *argv: object, seconds: int = 1) -> tuple[int, list[str]]:
    code = page_speed.main([*map(str, argv), "--seconds", str(seconds), "--slower", f"{slower():.2f}"], ERUDITION, time.process_time)
    return code, capsys.readouterr().out.splitlines()


SAID = {
    "questions": r"\d s of questions: vault files read \d+, documents sent \d+",
    "home": r"Home after one note's change: \d+ ms, under \d+ ms",
    "project": r"The largest of \d+ project pages: [\d.]+ KB, under 45 KB",
    "inputs": r"Inputs of the project with most sessions \(\d+\), asked again: \d+ ms, under \d+ ms",
}
AGAIN = r"  Something changed in these \d s: vault files read \d+, documents sent \d+\. Asking again\."


def notes(vault: Path) -> dict[str, bytes]:
    return {path.relative_to(vault).as_posix(): path.read_bytes() for path in vault.rglob("*")
            if path.is_file() and not {".git", ".erudition"} & set(path.parts)}


def test_a_built_vault_meets_the_four_targets(built, server, capsys):
    """And what it says names nothing of the vault, which is as it was."""
    before, logins = notes(built), dict(server.session.logins)
    code, said = run(capsys, "--built", built, seconds=3)
    said = [line for line in said if not re.fullmatch(AGAIN, line)]
    assert (code, [line.partition(" ")[0] for line in said]) == (0, ["met"] * 4), said
    assert all(re.fullmatch(rf"met +{pattern}", line) for line, pattern in zip(said, SAID.values(), strict=True)), said
    assert said[0].endswith("read 0, documents sent 0") and "(60)" in said[3]
    assert notes(built) == before and server.session.logins == logins


def reads_every_note(monkeypatch) -> None:
    """Without `vaultscan`'s memory: each look opens every note."""
    real = vaultscan.Kept._walk

    def walk(self, before):
        self._read = {}
        return real(self, before)

    monkeypatch.setattr(vaultscan.Kept, "_walk", walk)


def places_every_session_again(monkeypatch) -> None:
    """After each change of the vault, whatever it was: whose repo a session
    was in is looked up in every project's note."""
    real = inputsread.Comparison._placed

    def placed(self, asked):
        kept = self.placed.get(asked.viewer)
        if kept and kept.vault != asked.scan.version:
            kept.folders.clear()
        return real(self, asked)

    monkeypatch.setattr(inputsread.Comparison, "_placed", placed)


WITHOUT: dict[str, tuple[str, Callable[[pytest.MonkeyPatch], None]]] = {
    "what was read of the vault": ("questions", reads_every_note),
    "the notes that didn't change": ("home", reads_every_note),
    "decisions on demand": ("project", lambda monkeypatch: monkeypatch.setattr(project, "DECISIONS_SHOWN", 1000)),
    "where each session belongs": ("inputs", places_every_session_again),
}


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


@pytest.mark.parametrize("read_on", [True, False])
def test_a_long_session_that_goes_on_costs_what_it_added(built, monkeypatch, read_on):
    """What took the most of an answer from within a running session: all it
    held, 12 MB here, was read again at each question."""
    log = page_world.Transcript(str(uuid.uuid4()), built.parent / "code/Shop-Site")
    log.prompt("Go on")
    log.tool("Bash", {"command": "cat README.md"}, "z" * 4000, 1000)
    turn = "".join(line + "\n" for line in log.lines[1:])
    log.lines += (turn * (12_000_000 // len(turn))).splitlines()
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
    assert (sorted(took)[2] < whole / 2) is read_on, (took, whole)
