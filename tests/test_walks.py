"""The walks' own machinery (v22/03, `scripts/walks/`), and the paths of the
server's walker, each played against a server that `child.py` forks, on a built
vault with a home of its own. T3 Code and Claude are shell scripts there, so a
pass says nothing about how the real ones answer. The page's paths need a
browser: CI's job `walks` plays them."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_ui_server import OWN_PORTS

sys.path.append(str(Path(__file__).resolve().parent.parent / "scripts"))

from erudition import ui  # noqa: E402
from walks import around, run  # noqa: E402
from walks.finding import Finding, is_it, save, shorten, without  # noqa: E402
from walks.mapping import Map  # noqa: E402
from walks.oracle import alone, differences  # noqa: E402

PATHS = run.PATHS / "server"
LONG = 60
"""Seconds after which something that was waited for never comes."""
forks = pytest.mark.skipif(not hasattr(os, "fork"), reason="a walk's server is a fork, and its T3 Code a shell script")


# --- shortening ---------------------------------------------------------------------------------


def step(do: str, **more: object) -> dict:
    return {"do": do, **more}


def test_a_walk_is_cut_to_the_steps_that_its_end_needs() -> None:
    noise = [step("outside", n=n) for n in range(20)]
    steps = [step("open"), *noise[:9], step("open"), *noise[9:], step("write", tab=1), step("read", tab=0), step("read", tab=1)]
    found, tried = Finding("R2", "capture", "", "", "read"), []

    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding] | None:
        tried.append(them)
        if not them or them[-1]["do"] != "read":
            return None
        last = max((at for at, one in enumerate(them) if one["do"] == "write"), default=None)
        return (them, found) if last is not None and any(one["do"] == "read" and one["tab"] == them[last]["tab"] for one in them[last:]) else None

    assert shorten(plays, found.name, steps) == ([step("open"), step("write", tab=0), step("read", tab=0)], found)
    assert len(tried) < 40


def test_a_walk_that_doesnt_end_so_again_has_no_short_way() -> None:
    assert shorten(lambda them, name: None, ("R4", "note", "wait"), [step("open"), step("wait")]) is None


def test_a_step_that_the_walks_end_puts_on_again_is_no_shorter_way() -> None:
    tries = []

    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding] | None:
        tries.append(them)
        played = them if them[-1]["do"] == "go" else [*them, step("go")]
        return (played, Finding("R1", "text", "", "", "go")) if step("type") in them else None

    steps = [step("open"), step("read"), step("type"), step("window"), step("go")]
    assert shorten(plays, ("R1", "text", "go"), steps) == ([step("type"), step("go")], Finding("R1", "text", "", "", "go"))
    assert len(tries) < 20


def test_a_step_that_only_lets_time_go_by_is_cut_and_the_one_before_names_the_failure() -> None:
    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding] | None:
        at = next((at for at, one in enumerate(them) if one["do"] == "write"), None)
        ends = None if at is None else at if "then" not in them[at] else at + 1 if at + 1 < len(them) else None
        found = Finding("R2", "set", "", "", them[ends]["do"]) if ends is not None else None
        return (them, found) if found and is_it(found.name, name) else None

    steps = [step("open"), step("read"), step("write", then=0), step("window"), step("read")]
    assert shorten(plays, ("R2", "set", "window"), steps) == ([step("write")], Finding("R2", "set", "", "", "write"))


def test_steps_go_with_their_tab_and_the_tabs_left_keep_theirs() -> None:
    steps = [step("open"), step("open"), step("read", tab=0), step("read", tab=1), step("wait")]
    assert without(steps, {0}) == [step("open"), step("read", tab=0), step("wait")]
    assert without(steps, {1}) == [step("open"), step("read", tab=0), step("wait")]
    assert without(steps, {4}) == steps[:4]


# --- what is known, and what is written down ------------------------------------------------------


def test_a_failure_is_known_by_its_rule_place_and_last_step(tmp_path: Path) -> None:
    (tmp_path / "open").mkdir()
    for name, held in {"R1-1": {"name": ["R1", "any/#capture-text", "reload"], "also": [["R1", "any/#capture-text", "close"]]}, "R4-2": {"name": ["R4", "note, until *", ""]}}.items():
        (tmp_path / "open" / f"{name}.json").write_text(json.dumps({**held, "steps": []}), encoding="utf-8")
    known = run.known_ones(tmp_path)
    assert run.which(known, ("R1", "any/#capture-text", "close")) == "open/R1-1.json"
    assert run.which(known, ("R4", "note, until its tab is shown again", "")) == "open/R4-2.json"
    assert run.which(known, ("R1", "home/#capture-text", "reload")) is None and run.which(known, ("R4", "note", "")) is None


def test_what_two_tabs_differ_in_alone_has_a_name() -> None:
    def said(own: list[str], new: list[str]) -> str:
        tabs = [{"app": [["", text, "", "Tree"] for text in texts]} for texts in (own, new)]
        return alone(differences(*tabs, Map.load()), *tabs)

    assert said(["40 items", "137k", "Reply"], ["41 items", "189k", "Reply"]) == ", only a number"
    assert said(["2 items", "44k", "Reply", "5k"], ["3 items", "52k", "Not in the transcript", "8k", "Reply", "5k"]) == ", only a number"
    assert said(["the model · declared: always", "5k"], ["the model", "5k"]) == ", only what is declared"
    assert said(["40 items", "Reply"], ["41 items", "Reply", "The rest"]) == ""
    assert said(["Reply", "Tool"], ["Tool", "Reply"]) == ""


def test_a_new_path_gets_the_next_number_of_its_rule_and_reads_as_it_was_found(tmp_path: Path) -> None:
    (tmp_path / "paths/open").mkdir(parents=True)
    (tmp_path / "paths/open/R4-6.json").write_text("{}", encoding="utf-8")
    steps = [step("open", account="acme", thread="thread-bakery"), step("read", tab=0, what="note Ofen “groß”")]
    path = save(tmp_path / "found", Finding("R4", "server: note", "as new", "old", "read note"), steps)
    held = json.loads(path.read_text(encoding="utf-8"))
    assert path.name == "R4-7.json" and held["steps"] == steps
    assert (held["name"], held["walker"], held["expected"], held["seen"]) == (["R4", "server: note", "read note"], "server", "as new", "old")


@pytest.mark.parametrize("path", sorted(run.PATHS.rglob("*.json")), ids=lambda path: path.relative_to(run.PATHS).as_posix())
def test_a_saved_path_says_who_plays_it_and_what_it_is(path: Path) -> None:
    held = json.loads(path.read_text(encoding="utf-8"))
    assert held["walker"] == ("server" if "server" in path.parts else "page") and held["steps"]
    if path.parent.name == "open":
        assert len(held["name"]) == 3 and held["expected"] and held["seen"]
    else:
        assert isinstance(held["name"], str) and held["name"]


# --- the server's walker ----------------------------------------------------------------------------


def test_every_question_a_server_answers_is_asked_or_left_out_with_a_reason() -> None:
    from walks import server, world

    tab = server.Tab("", world.SHOP, "", "", world.BAKERY)
    asked = {find("x y")[0].partition("?")[0] for find in server.READS.values()} | {find("x")[0].partition("?")[0] for find in server.TOPIC.values()}
    listed = {"needs_you": {"items": [{"kind": "draft", "id": "d1", "line": "- x"}]}}
    objectives = {"objectives": {"writable": True, "items": [{"line": "- [ ] x", "text": "x", "done": False, "section": "Now"}]}}
    memory = {"id": "a", "version": "b", "text": "c", "title": "d", "writable": True}
    tab.held = {"home": server.Answer(200, listed), f"project:{world.BAKERY}": server.Answer(200, objectives),
                f"settings:{world.SHOP}": server.Answer(200, {"settings": {"servers": {"weather": "on"}, "changed": [{"id": "c1", "key": "weather"}]}})}
    tab.read = {"memories": server.Answer(200, {"memories": [memory], "trash": [{"undo": "u", "title": "t"}]}), "memory-tidy": server.Answer(200, {"same": [["a", "b"]], "kept": 0})}
    found = dict(server.writes(tab, 1, "2026-03-10"))
    assert {what.partition(" ")[0] for what in found} | {"untick"} == set(server.WRITES)
    asked |= {make("x").path for make in found.values()}
    assert set(ui._ROUTES) - asked == set(server.NOT_ASKED) - asked and all(server.NOT_ASKED.values())


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory):
    """A world, and the environment that holds it."""
    from walks import server, world

    before, root = dict(os.environ), tmp_path_factory.mktemp("walk").resolve()
    for name in [name for name in os.environ if name.startswith(("ERUDITION", "CLAUDE", "T3"))]:
        del os.environ[name]
    world.build(root)
    inside, asks = dict(os.environ), server.Asks(root, OWN_PORTS[0])
    os.environ.clear()
    os.environ.update(before)
    yield asks, inside
    asks.close()


@pytest.fixture
def asks(built, monkeypatch: pytest.MonkeyPatch):
    one, inside = built
    for name in {*os.environ, *inside}:
        monkeypatch.setenv(name, inside[name]) if name in inside else monkeypatch.delenv(name)
    assert Path.home().is_relative_to(one.root)
    yield one
    one.broken = ""
    one.clear()


def played(asks, steps: list[dict]) -> tuple[Finding | None, int]:
    from walks import server

    found, one = server.play(asks, steps)
    return found, len(one.steps)


@forks
@pytest.mark.parametrize("path", sorted(PATHS.glob("*.json")), ids=lambda path: path.stem)
def test_a_saved_path_of_the_server_holds(asks, path: Path) -> None:
    held = json.loads(path.read_text(encoding="utf-8"))
    assert played(asks, held["steps"]) == (None, len(held["steps"]))


@forks
@pytest.mark.parametrize("path", sorted((PATHS / "open").glob("*.json")), ids=lambda path: path.stem)
def test_a_path_that_is_known_to_fail_fails_as_it_did(asks, path: Path) -> None:
    """Once it holds, the path moves up to `paths/server/` and stays there."""
    held = json.loads(path.read_text(encoding="utf-8"))
    found, _ = played(asks, held["steps"])
    assert found is not None and list(found.name) == held["name"]


OWNER, ACCOUNT = step("open", account="", thread="thread-garden"), step("open", account="acme", thread="thread-bakery")


@forks
@pytest.mark.parametrize("broken, rule, steps", [
    ("a document stays old", "R4", [OWNER, step("outside", what="a Log line is added", n=3)]),
    ("done is said and nothing is written", "R2", [OWNER, step("write", tab=0, what="capture", text="flour")]),
    ("not done is said and it is written", "R2", [OWNER, step("write", tab=0, what="capture", text="flour")]),
    ("an account reads all", "R3", [ACCOUNT, step("read", tab=0, what="note 01-Projects/Garden/Garden.md")]),
    ("a question breaks", "errors", [OWNER, step("read", tab=0, what="decisions 01-Projects/Garden/Garden.md")]),
])
def test_a_server_that_breaks_a_rule_is_found_out_by_that_rule(asks, broken: str, rule: str, steps: list[dict]) -> None:
    from walks import server

    assert played(asks, steps) == (None, len(steps))
    asks.broken = broken
    one = server.Try(asks)
    for each in steps:
        one.take(each)
    assert {found.rule for found in one.found} == {rule}


@forks
def test_the_same_seed_takes_the_same_steps(asks) -> None:
    from walks import server

    def walked() -> list[dict]:
        said: list[dict] = []
        walker = server.Walker(lambda: asks, "seed", lambda name: True, said.append, lambda: sum("step" in one for one in said) >= 12, lambda: True)
        walker.number = 1
        walker._walk(asks)
        return [one["step"] for one in said if "step" in one]

    assert (first := walked()) == walked() and len(first) == 12


# --- what happens beside the page -----------------------------------------------------------------------

MEMORY = "home/.claude/projects/-code/memory/tray.md"
HANDS = {
    "what draft d2": ("a draft changes", 3, "my-vault/Daily/2026-03-10.md", "- [[Bakery]] Two and changedx3x (auto:session) ^d2"),
    "menu 01-Projects/Shop/Shop.md - [ ] Order **rye**": ("an objective is reworded", 3, "my-vault/01-Projects/Shop/Shop.md", "- [ ] Order **rye** rewordedx3x"),
    "#/note/01-Projects/Shop/Shop.md": ("a project's state changes", 3, "my-vault/01-Projects/Shop/Shop.md", "Now statex3x. "),
    "text memory " + "ab" * 16: ("a memory changes", 3, MEMORY, "And memoryx3x."),
}


@pytest.mark.parametrize("said", HANDS)
def test_another_program_changes_exactly_what_a_person_has_in_hand(tmp_path: Path, said: str) -> None:
    what, n, rel, line = HANDS[said]
    texts = {"my-vault/Daily/2026-03-10.md": "## Log (pending)\n- [[Bakery]] One (auto:session) ^d1\n- [[Bakery]] Two (auto:session) ^d2\n- [[Bakery]] Three (auto:session) ^d22\n",
             "my-vault/01-Projects/Shop/Shop.md": "## State\n\n## Objectives\n- [ ] Order oats\n- [ ] Order **rye**\n- [ ] Order **rye** bread\n", MEMORY: "Keep it.\n", "my-vault/Memory/other.md": "Keep it.\n"}
    for name, text in texts.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    ground = SimpleNamespace(vault=tmp_path / "my-vault", elapsed=0.0, jumped=0.0, about=around.subject(said, {"ab" * 16: MEMORY}))
    assert around.OUTSIDE[what](ground, n) == (line.split("x3x")[0].split()[-1] + "x3x",)
    now = {name: (tmp_path / name).read_text(encoding="utf-8") for name in texts}
    assert line in now[rel].split("\n") and now[rel].count("x3x") == 1
    assert {name for name in texts if now[name] != texts[name]} == {rel}


# --- nothing stays ------------------------------------------------------------------------------------


def inside(folder: Path) -> list[str]:
    return [one[4] for one in run.processes() if str(folder) in one[4]]


@forks
@pytest.mark.parametrize("how", [signal.SIGKILL, signal.SIGINT])
def test_a_run_that_is_ended_leaves_no_process_and_no_folder(tmp_path: Path, how: signal.Signals) -> None:
    """The runner alone is killed, as by a person or the system: what it
    started runs in groups of its own."""
    log = tmp_path / "log.jsonl"
    process = subprocess.Popen([sys.executable, str(run.HERE / "run.py"), "--server", "--minutes", "5", "--walkers", "1", "--log", str(log)],
                               env={**os.environ, "TMPDIR": str(tmp_path)}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        until = time.monotonic() + LONG
        while not list(tmp_path.glob(f"{run.FOLDER}*/0-0/w/my-vault")):
            assert process.poll() is None and time.monotonic() < until, "it never began"
            time.sleep(0.05)
        folder, = tmp_path.glob(f"{run.FOLDER}*")
        assert inside(folder)
        process.send_signal(how)
        process.wait(LONG)
        until = time.monotonic() + LONG
        while folder.exists() or inside(folder):
            assert time.monotonic() < until, (folder.exists(), inside(folder))
            time.sleep(0.05)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
