"""Changing one objective of a note (v15/05): the diff is exactly the lines
meant, and an edit someone else made first survives."""

from __future__ import annotations

import datetime as dt
import multiprocessing
import subprocess
import threading
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest
from conftest import approve
from hypothesis import given
from hypothesis import strategies as st

from within import in_short
from erudition import access, config, lint, logline, objectives, search_index, vaultscan
from erudition.interface import load_interface
from erudition.manifest import load_manifest
from erudition.render import build_model

TODAY = dt.date(2026, 12, 17)
NOTE = "01-Projects/Garden/Garden.md"
GARDEN = """\
---
type: project
status: building
---

# Garden

## Why
- [ ] not an objective

```md
## Objectives
### Now
- [ ] in a fence
```

## Objectives

- [ ] loose one

### Now
- [ ] plant beans
  - [ ] buy seeds
    - note about [[Garden]]
\t- [x] old pot ✅ 2026-12-01
* [ ] star bullet  \n\
+ [ ] water daily ✅2026-01-01 📅 2027-01-01 ^water

```sh
- [ ] plant beans
```

### Later
- [ ] compost
  ```sh
echo at column zero
  ```
  more on compost
- [link](https://example.invalid)

---

## Decisions
- [ ] plant beans

## Extra
last line without newline"""


def conf(vault: Path, auto_commit: bool = False) -> config.EruditionConfig:
    return config.EruditionConfig(vault, auto_commit, config.DEFAULT_TAXONOMY, "Memory", None, "Memory/CURRENT.md",
                                  "System/machines.toml", None)


def put(vault: Path, text: str, rel: str = NOTE) -> Path:
    target = vault / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))
    return target


def change(vault: Path, request: dict, **kwargs) -> dict:
    return objectives.change(conf(vault), NOTE, request, today=TODAY, **kwargs)


def texts(answer: dict) -> dict:
    return {section["name"]: [item["text"] for item in section["items"]] for section in answer["sections"]}


@pytest.fixture(params=["\n", "\r\n"], ids=["lf", "crlf"])
def garden(request, tmp_path):
    """(vault, apply): `apply(request, old, new)` makes the change and checks
    the file is the note with `old` replaced by `new`, byte for byte."""
    put(tmp_path, GARDEN.replace("\n", request.param))

    def apply(asked: dict, old: str, new: str) -> dict:
        assert GARDEN.count(old) == 1
        answer = change(tmp_path, asked)
        assert (tmp_path / NOTE).read_bytes().decode() == GARDEN.replace(old, new).replace("\n", request.param)
        assert (answer["state"], answer["warnings"]) == ("done", [])
        assert answer == {"state": "done", "warnings": [], "line": answer["line"], **objectives.read(tmp_path, NOTE)}
        return answer

    return tmp_path, apply


def test_read_groups_the_items_by_heading(garden):
    vault, _ = garden
    assert objectives.read(vault, NOTE) == {
        "writable": True,
        "sections": [
            {"name": None, "items": [{"line": "- [ ] loose one", "text": "loose one", "done": False, "depth": 0}]},
            {"name": "Now", "items": [
                {"line": "- [ ] plant beans", "text": "plant beans", "done": False, "depth": 0},
                {"line": "  - [ ] buy seeds", "text": "buy seeds", "done": False, "depth": 1},
                {"line": "\t- [x] old pot ✅ 2026-12-01", "text": "old pot", "done": True, "depth": 2},
                {"line": "* [ ] star bullet  ", "text": "star bullet", "done": False, "depth": 0},
                {"line": "+ [ ] water daily ✅2026-01-01 📅 2027-01-01 ^water", "text": "water daily 📅 2027-01-01",
                 "done": False, "depth": 0},
            ]},
            {"name": "Later", "items": [{"line": "- [ ] compost", "text": "compost", "done": False, "depth": 0}]},
        ],
    }


@pytest.mark.parametrize("asked, old, new", [
    ({"do": "tick", "line": "- [ ] plant beans"},
     "### Now\n- [ ] plant beans", "### Now\n- [x] plant beans ✅ 2026-12-17"),
    ({"do": "tick", "line": "* [ ] star bullet  "}, "* [ ] star bullet  ", "* [x] star bullet ✅ 2026-12-17  "),
    ({"do": "tick", "line": "+ [ ] water daily ✅2026-01-01 📅 2027-01-01 ^water"},
     "+ [ ] water daily ✅2026-01-01 📅 2027-01-01 ^water", "+ [x] water daily 📅 2027-01-01 ✅ 2026-12-17 ^water"),
    ({"do": "untick", "line": "\t- [x] old pot ✅ 2026-12-01"}, "- [x] old pot ✅ 2026-12-01", "- [ ] old pot"),
    ({"do": "reword", "line": "\t- [x] old pot ✅ 2026-12-01", "text": " clay\r\npot\n"},
     "old pot ✅", "clay pot ✅"),
    ({"do": "reword", "line": "+ [ ] water daily ✅2026-01-01 📅 2027-01-01 ^water", "text": "water"},
     "water daily ✅2026-01-01 📅 2027-01-01 ^water", "water ✅2026-01-01 ^water"),
    ({"do": "add", "section": None, "text": "dig"}, "- [ ] loose one\n", "- [ ] loose one\n- [ ] dig\n"),
    ({"do": "add", "section": "Later", "text": "dig"},
     "invalid)\n", "invalid)\n- [ ] dig\n"),
    ({"do": "add", "section": "Someday", "text": "- [ ] # dig"},
     "invalid)\n", "invalid)\n\n### Someday\n- [ ] - [ ] # dig\n"),
], ids=["tick", "tick-trailing", "tick-stamped", "untick", "reword", "reword-tail", "add-loose", "add", "add-section"])
def test_a_change_is_exactly_the_lines_meant(garden, asked, old, new):
    garden[1](asked, old, new)


def test_move_takes_the_nested_lines_along_and_a_fence_whole(garden):
    vault, apply = garden
    block = "- [ ] compost\n  ```sh\necho at column zero\n  ```\n  more on compost\n"
    assert texts(apply({"do": "move", "line": "- [ ] compost", "section": None},
                       "- [ ] loose one\n" + GARDEN.split("- [ ] loose one\n")[1].split(block)[0] + block,
                       "- [ ] loose one\n" + block + GARDEN.split("- [ ] loose one\n")[1].split(block)[0])
                 )[None] == ["loose one", "compost"]


def test_a_nested_item_moves_to_the_top_level_of_the_other_section(tmp_path):
    put(tmp_path, "## Objectives\n### Now\n- [ ] a\n    - [ ] b\n        - c\n\n          more\n- [ ] d\n### Later")
    change(tmp_path, {"do": "move", "line": "    - [ ] b", "section": "Later"})
    assert (tmp_path / NOTE).read_bytes() == \
        b"## Objectives\n### Now\n- [ ] a\n- [ ] d\n### Later\n- [ ] b\n    - c\n\n      more"


def test_moving_to_a_missing_section_makes_it_and_to_its_own_changes_nothing(tmp_path):
    target = put(tmp_path, "## Objectives\n\n### Now\n- [ ] a\n- [ ] b\n")
    before = target.stat()
    assert change(tmp_path, {"do": "move", "line": "- [ ] a", "section": "Now"})["state"] == "done"
    assert target.stat().st_ino == before.st_ino
    assert texts(change(tmp_path, {"do": "move", "line": "- [ ] a", "section": "Later"})) == {"Now": ["b"], "Later": ["a"]}
    assert target.read_bytes() == b"## Objectives\n\n### Now\n- [ ] b\n\n### Later\n- [ ] a\n"


INTERFACE = """\
[folders]
projects = "01-Projects"

[types.project]
location = "01-Projects/{P}/{P}.md"
sections = ["Why", "State", "Objectives", "Decisions", "Links"]
"""


@pytest.mark.parametrize("body, expected", [
    ("", "## Objectives\n\n### Now\n- [ ] dig\n"),
    ("---\ntype: project\n---\n", "---\ntype: project\n---\n\n## Objectives\n\n### Now\n- [ ] dig\n"),
    ("# T\n\n## Links\n- x", "# T\n\n## Links\n- x\n\n## Objectives\n\n### Now\n- [ ] dig"),
    ("---\ntype: project\n---\n\n## Why\nx\n\n## Decisions\n\n## Links\n",
     "---\ntype: project\n---\n\n## Why\nx\n\n## Objectives\n\n### Now\n- [ ] dig\n\n## Decisions\n\n## Links\n"),
], ids=["empty", "frontmatter-only", "no-type", "in-the-interface's-order"])
def test_objectives_is_made_where_the_notes_type_wants_it(tmp_path, body, expected):
    put(tmp_path, '[notes]\ninterface = "System/note-interface.toml"\n', "System/machines.toml")
    put(tmp_path, INTERFACE, "System/note-interface.toml")
    target = put(tmp_path, body)
    assert change(tmp_path, {"do": "add", "section": "Now", "text": "dig"})["state"] == "done"
    assert target.read_bytes().decode() == expected


@pytest.mark.parametrize("asked, state", [
    ({"do": "tick", "line": "- [ ] in a fence"}, "changed"),
    ({"do": "tick", "line": "* [ ] star bullet"}, "changed"),
    ({"do": "untick", "line": "- [ ] not an objective"}, "changed"),
    ({"do": "reword", "line": "- [ ] compost", "text": " \n "}, "refused"),
    ({"do": "reword", "line": "- [ ] compost", "text": "✅ 2026-12-12"}, "refused"),
    ({"do": "reword", "line": "- [ ] compost", "text": "bad \ud800"}, "refused"),
    ({"do": "reword", "line": "- [ ] compost"}, "refused"),
    ({"do": "add", "section": "Now", "text": ""}, "refused"),
    ({"do": "add", "section": "Later", "text": "plant beans"}, "refused"),
    ({"do": "add", "section": 3, "text": "x"}, "refused"),
    ({"do": "delete", "line": "- [ ] compost"}, "refused"),
    ({}, "refused"),
])
def test_a_change_not_made_leaves_the_file_alone(garden, asked, state):
    vault, _ = garden
    before = (vault / NOTE).read_bytes()
    answer = change(vault, asked)
    assert answer["state"] == state
    assert {k: answer[k] for k in ("sections", "writable")} == objectives.read(vault, NOTE)
    assert (vault / NOTE).read_bytes() == before
    assert bool(answer["warnings"]) == (state == "refused")


@pytest.mark.parametrize("asked, line", [
    ({"do": "tick", "line": "- [ ] b"}, "- [x] b ✅ 2026-12-17"),
    ({"do": "untick", "line": "- [x] d ✅ 2026-12-01"}, "- [ ] d"),
    ({"do": "tick", "line": "- [x] d ✅ 2026-12-01"}, "- [x] d ✅ 2026-12-01"),
    ({"do": "reword", "line": "- [ ] b", "text": "new\nb"}, "- [ ] new b"),
    ({"do": "add", "section": "Later", "text": "e"}, "- [ ] e"),
    ({"do": "move", "line": "  - [ ] c", "section": "Later"}, "- [ ] c"),
    ({"do": "move", "line": "- [ ] b", "section": "Now"}, "- [ ] b"),
    ({"do": "tick", "line": "- [ ] gone"}, None),
    ({"do": "reword", "line": "- [ ] b", "text": " "}, None),
])
def test_the_answer_names_the_changed_item_by_its_new_line(tmp_path, asked, line):
    """So an undo finds it wherever it stands now."""
    put(tmp_path, "## Objectives\n### Now\n- [ ] a\n- [ ] b\n  - [ ] c\n### Later\n- [x] d ✅ 2026-12-01\n")
    answer = change(tmp_path, asked)
    assert answer["line"] == line
    assert line is None or [item["line"] for item in items(answer)].count(line) == 1


@pytest.mark.parametrize("line, before, at", [
    ("- [ ] a", "- [ ] b", 0), ("- [ ] b", "- [ ] d", 1), ("  - [ ] c", "  - [ ] c2", 2),
])
def test_a_move_with_the_line_it_stood_before_undoes_a_move(tmp_path, line, before, at):
    text = "## Objectives\n### Now\n- [ ] a\n- [ ] b\n  - [ ] c\n  - [ ] c2\n- [ ] d\n### Later\n- [ ] e\n"
    target = put(tmp_path, text)
    moved = change(tmp_path, {"do": "move", "line": line, "section": "Later"})
    assert target.read_bytes().decode() != text
    back = change(tmp_path, {"do": "move", "line": moved["line"], "section": "Now", "before": before})
    assert target.read_bytes().decode() == text
    assert back["line"] == line == items(back)[at]["line"]


@pytest.mark.parametrize("before", ["- [ ] gone", "- [ ] twin", "- [ ] e", 3, None])
def test_a_move_before_a_line_that_is_not_there_once_goes_last(tmp_path, before):
    put(tmp_path, "## Objectives\n### Now\n- [ ] twin\n- [ ] twin\n- [ ] b\n### Later\n- [ ] e\n- [ ] f\n")
    answer = change(tmp_path, {"do": "move", "line": "- [ ] f", "section": "Now", "before": before})
    assert answer["state"] == "done"
    assert texts(answer) == {"Now": ["twin", "twin", "b", "f"], "Later": ["e"]}


HOSTILE = ["### " + "#" * 100_000 + " x", "- [ ] a" + " " * 100_000 + "b", "- [ ] a" + " ^a" * 30_000 + " b"]


@pytest.mark.parametrize("line", HOSTILE)
def test_a_hostile_line_is_read_in_linear_time(tmp_path, line):
    """And what stands after it is read. The time is the next test's."""
    put(tmp_path, f"## Objectives\n{in_short(line)}\n- [ ] last\n")
    assert items(objectives.read(tmp_path, NOTE))[-1]["text"] == "last"


@pytest.mark.speed
@pytest.mark.parametrize("line", HOSTILE)
def test_a_long_hostile_line_is_read_in_no_time(tmp_path, within, line):
    """The note is read under the vault's lock: every other writer waits."""
    put(tmp_path, f"## Objectives\n{line}\n- [ ] last\n")
    started = time.monotonic()
    said = objectives.read(tmp_path, NOTE)
    within(time.monotonic() - started, 5)
    assert items(said)[-1]["text"] == "last"


def test_a_line_that_is_there_twice_is_changed(tmp_path):
    target = put(tmp_path, "## Objectives\n### Now\n- [ ] a\n### Later\n- [ ] a\n")
    assert change(tmp_path, {"do": "tick", "line": "- [ ] a"})["state"] == "changed"
    assert b"[x]" not in target.read_bytes()


def test_an_add_that_would_land_in_an_open_fence_is_refused(tmp_path):
    target = put(tmp_path, "## Objectives\n### Now\n- [ ] a\n```\nnever closed\n")
    assert change(tmp_path, {"do": "add", "section": "Now", "text": "b"})["state"] == "refused"
    assert target.read_bytes().endswith(b"never closed\n")


def test_a_move_that_would_hide_a_heading_in_an_open_fence_is_refused(tmp_path):
    target = put(tmp_path, "## Objectives\n### Now\n- [ ] a\n### Later\n- [ ] b\n  ```\nnever closed\n")
    before = target.read_bytes()
    assert change(tmp_path, {"do": "move", "line": "- [ ] b", "section": "Now"})["state"] == "refused"
    assert target.read_bytes() == before


def test_mixed_newlines_and_a_bom_stay(tmp_path):
    target = put(tmp_path, "\ufeff# T\r\nx\n## Objectives\r\n- [ ] a\n- [ ] b\r\n\n")
    change(tmp_path, {"do": "tick", "line": "- [ ] a"})
    assert target.read_bytes().decode() == \
        "\ufeff# T\r\nx\n## Objectives\r\n- [x] a ✅ 2026-12-17\n- [ ] b\r\n\n"


def test_a_note_that_is_not_utf8_is_shown_but_never_written(tmp_path):
    target = put(tmp_path, "")
    target.write_bytes(b"## Objectives\n- [ ] caf\xe9\n")
    assert objectives.read(tmp_path, NOTE)["writable"] is False
    assert change(tmp_path, {"do": "add", "section": None, "text": "b"})["state"] == "refused"
    assert target.read_bytes() == b"## Objectives\n- [ ] caf\xe9\n"


WORDS = st.text(st.characters(exclude_categories=["Cs", "Cc", "Zl", "Zp"], exclude_characters="^✅"), min_size=1,
                max_size=20).filter(str.strip)
LINES = st.one_of(
    st.builds("{}{} [ ] {}".format, st.sampled_from(["", "  ", "\t", "      "]), st.sampled_from("-*+"), WORDS),
    st.sampled_from(["", "### Now", "### Later", "#### deep", "```", "~~~", "text", "  text", "---", "## Objectives",
                     "## Links", "# top", "- plain", "1. [ ] numbered", "- [x] done ✅ 2026-01-02", "- [ ]", "- [ ] "]),
    WORDS,
)


@st.composite
def notes(draw) -> str:
    lines = draw(st.lists(LINES, max_size=12)) + ["## Objectives"] + draw(st.lists(LINES, max_size=20))
    return "".join(line + draw(st.sampled_from(["\n", "\r\n"])) for line in lines[:-1]) + lines[-1]


def items(answer: dict) -> list[dict]:
    return [item for section in answer["sections"] for item in section["items"]]


def is_subsequence(short: list[bytes], long: list[bytes]) -> bool:
    rest = iter(long)
    return all(line in rest for line in short)


@given(text=notes(), data=st.data())
def test_generated_notes_tick_and_untick_give_back_the_same_bytes(tmp_path_factory, text, data):
    vault = tmp_path_factory.mktemp("v")
    target = put(vault, text)
    before = target.read_bytes()
    current = items(objectives.read(vault, NOTE))
    lines = [item["line"] for item in current]
    unique = [item for item in current if not item["done"] and lines.count(item["line"]) == 1]
    if not unique:
        return
    asked = data.draw(st.sampled_from(unique))
    ticked = change(vault, {"do": "tick", "line": asked["line"]})
    if ticked["state"] == "refused":
        assert target.read_bytes() == before
        assert any(item["done"] and item["text"] == asked["text"] for item in current)
        return
    assert ticked["state"] == "done"
    old, new = before.split(b"\n"), target.read_bytes().split(b"\n")
    assert [a == b for a, b in zip(old, new, strict=True)].count(False) == 1
    place = lines.index(asked["line"])
    done = items(ticked)[place]
    assert (done["done"], done["text"], done["depth"]) == (True, asked["text"], asked["depth"])
    assert [item["line"] for item in items(ticked)].count(done["line"]) == 1
    assert change(vault, {"do": "untick", "line": done["line"]})["state"] == "done"
    assert target.read_bytes() == before


@pytest.mark.parametrize("text, request_", [
    ("- [x] a ✅ 2026-12-17\n- [ ] a\n", {"do": "tick", "line": "- [ ] a"}),
    ("- [x] a ✅ 2026-01-01\n- [ ] a\n", {"do": "untick", "line": "- [x] a ✅ 2026-01-01"}),
    ("### Now\n- [ ] p\n  - [ ] a\n### Later\n- [ ] a\n", {"do": "move", "line": "  - [ ] a", "section": "Later"}),
    ("### Now\n- [ ] p\n  - [ ] c\n    - [ ] a\n### Later\n- [ ] q\n  - [ ] a\n",
     {"do": "move", "line": "  - [ ] c", "section": "Later"}),
], ids=["tick", "untick", "move", "move, below the item"])
def test_no_change_makes_two_lines_the_same(tmp_path, text, request_):
    """Neither of the two could be changed again."""
    target = put(tmp_path, "## Objectives\n" + text)
    before = target.read_bytes()

    answer = change(tmp_path, request_)

    assert (answer["state"], answer["warnings"]) == ("refused", ["That objective is already there."])
    assert target.read_bytes() == before


def test_twins_already_there_dont_block_other_changes(tmp_path):
    put(tmp_path, "## Objectives\n- [ ] a\n- [ ] a\n- [ ] b\n")

    assert change(tmp_path, {"do": "tick", "line": "- [ ] b"})["state"] == "done"


@given(text=notes(), words=WORDS, section=st.sampled_from([None, "Now", "Later", "Someday"]))
def test_generated_notes_add_shows_it_once_and_keeps_every_line(tmp_path_factory, text, words, section):
    vault = tmp_path_factory.mktemp("v")
    target = put(vault, text)
    before, shown = target.read_bytes(), objectives.read(vault, NOTE)
    answer = change(vault, {"do": "add", "section": section, "text": words})
    assert {k: answer[k] for k in ("sections", "writable")} == objectives.read(vault, NOTE)
    if answer["state"] == "refused":
        assert target.read_bytes() == before
        return
    old = [line.rstrip(b"\r") for line in before.split(b"\n")]
    new = [line.rstrip(b"\r") for line in target.read_bytes().split(b"\n")]
    line = f"- [ ] {words.strip()}"
    made = Counter(new) - Counter(old)
    assert is_subsequence(old, new)
    assert made[b""] <= 2 and made[line.encode()] == 1
    assert set(made) <= {b"", line.encode(), b"## Objectives", f"### {section}".encode()}
    assert [i["line"] for i in items(answer)].count(line) == [i["line"] for i in items(shown)].count(line) + 1 == 1
    first = next(s for s in answer["sections"] if s["name"] == section)
    assert line in [i["line"] for i in first["items"]]


@given(text=notes(), section=st.sampled_from([None, "Now", "Later", "Someday"]), data=st.data())
def test_generated_notes_move_loses_no_line(tmp_path_factory, text, section, data):
    vault = tmp_path_factory.mktemp("v")
    target = put(vault, text)
    before = target.read_bytes()
    current = items(objectives.read(vault, NOTE))
    if not current:
        return
    answer = change(vault, {"do": "move", "line": data.draw(st.sampled_from(current))["line"], "section": section})
    if answer["state"] != "done":
        assert target.read_bytes() == before
        return
    made = [b"", f"### {section}".encode()]
    old = sorted(line.strip() for line in before.split(b"\n"))
    new = sorted(line.strip() for line in target.read_bytes().split(b"\n"))
    assert new in (old, sorted(old + made), sorted(old + made[1:]))
    assert sorted(i["text"] for i in items(answer)) == sorted(i["text"] for i in current)


def test_the_note_is_read_again_under_the_lock(tmp_path):
    """Another writer holds the lock while the change waits: its edit stays,
    and the line it rewrote is `changed`."""
    target = put(tmp_path, "## Objectives\n- [ ] a\n- [ ] b\n")
    answers: list[dict] = []
    asked = [{"do": "tick", "line": "- [ ] a"}, {"do": "tick", "line": "- [ ] b"}]
    with logline.vault_lock(tmp_path):
        waiting = [threading.Thread(target=lambda r=r: answers.append(change(tmp_path, r))) for r in asked]
        for thread in waiting:
            thread.start()
        waiting[0].join(0.3)
        assert not answers
        target.write_bytes(b"## Objectives\n- [ ] a, by someone else\n- [ ] b\nnew line\n")
    for thread in waiting:
        thread.join(30)
    assert sorted(answer["state"] for answer in answers) == ["changed", "done"]
    assert [texts(a) for a in answers if a["state"] == "changed"] == [{None: ["a, by someone else", "b"]}]
    assert target.read_bytes().decode() == \
        "## Objectives\n- [ ] a, by someone else\n- [x] b ✅ 2026-12-17\nnew line\n"


def test_a_lock_held_too_long_is_busy(tmp_path, monkeypatch):
    target = put(tmp_path, "## Objectives\n- [ ] a\n")
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.05)
    answers: list[dict] = []
    with logline.vault_lock(tmp_path):
        thread = threading.Thread(target=lambda: answers.append(change(tmp_path, {"do": "tick", "line": "- [ ] a"})))
        thread.start()
        thread.join(30)
    assert (answers[0]["state"], texts(answers[0])) == ("busy", {None: ["a"]})
    assert answers[0]["warnings"]
    assert target.read_bytes() == b"## Objectives\n- [ ] a\n"


ROUNDS = 50


def flip(vault: str, name: str, barrier, results) -> None:
    states = []
    for count in range(ROUNDS):
        barrier.wait(60)
        asked = {"do": "reword", "line": f"- [ ] {name} {count}", "text": f"{name} {count + 1}"}
        states.append(objectives.change(conf(Path(vault)), NOTE, asked)["state"])
        barrier.wait(60)
    results.put(states)


def test_two_processes_changing_two_lines_both_survive(tmp_path):
    target = put(tmp_path, "## Objectives\n### Now\n- [ ] a 0\n### Later\n- [ ] b 0\n")
    spawn = multiprocessing.get_context("spawn")
    barrier, results = spawn.Barrier(2), spawn.Queue()
    workers = [spawn.Process(target=flip, args=(str(tmp_path), name, barrier, results)) for name in "ab"]
    for worker in workers:
        worker.start()
    states = [results.get(timeout=120) for _ in workers]
    for worker in workers:
        worker.join(30)
    assert states == [["done"] * ROUNDS] * 2
    assert target.read_bytes() == f"## Objectives\n### Now\n- [ ] a {ROUNDS}\n### Later\n- [ ] b {ROUNDS}\n".encode()


SHARED = "01-Projects/Shared/Shared.md"
WORK = "01-Projects/Acme/Acme.md"
READ_ONLY = "01-Projects/Seen/Seen.md"
MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [
  { zone = "professional/acme", allow = ["read", "write"] },
  { zone = "shared/both", allow = ["read", "write"] },
  { zone = "shared/seen", allow = ["read"] },
]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]

[zones."shared/both"]
notes = ["01-Projects/Shared"]

[zones."shared/seen"]
notes = ["01-Projects/Seen"]
"""


@pytest.fixture
def world(tmp_path, monkeypatch):
    """(vault, the acme account's view)."""
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    put(tmp_path, MANIFEST, "System/machines.toml")
    put(tmp_path, INTERFACE, "System/note-interface.toml")
    for rel in (NOTE, SHARED, WORK, READ_ONLY):
        put(tmp_path, "---\r\ntype: project\r\n---\r\n\r\n## Objectives\r\n- [ ] a\r\n", rel)
    approve(tmp_path)
    table = access.load_lock(tmp_path)
    assert isinstance(table, access.AccessTable)
    return tmp_path, access.AccountView("acme", table, tmp_path)


TICK_A = {"do": "tick", "line": "- [ ] a"}


def test_an_account_without_write_is_refused(world):
    vault, view = world
    before = (vault / READ_ONLY).read_bytes()
    answer = objectives.change(conf(vault), READ_ONLY, TICK_A, view)
    assert (answer["state"], answer["writable"], texts(answer)) == ("refused", False, {None: ["a"]})
    assert answer["warnings"]
    assert (vault / READ_ONLY).read_bytes() == before


@pytest.mark.parametrize("rel", [NOTE, "01-Projects/Seen/../Garden/Garden.md", "../outside.md", "01-Projects\\Garden\\Garden.md"])
def test_a_hidden_note_and_a_missing_one_are_the_same_error(world, rel):
    vault, view = world
    (vault.parent / "outside.md").write_text("## Objectives\n- [ ] a\n", encoding="utf-8")
    before = (vault / NOTE).read_bytes()
    said = set()
    for asked in (rel, "01-Projects/Garden/Nothing.md", "01-Projects/Acme/Nothing.md"):
        for call in (lambda a=asked: objectives.read(vault, a, view),
                     lambda a=asked: objectives.change(conf(vault), a, TICK_A, view)):
            with pytest.raises(objectives.NoNote) as caught:
                call()
            said.add(str(caught.value))
    assert len(said) == 1
    assert (vault / NOTE).read_bytes() == before


@pytest.mark.parametrize("rel", ["../outside.md", "01-Projects/Garden", "System/machines.toml", "Nothing.md", "", "a\0.md"])
def test_the_personal_account_gets_the_error_too(world, rel):
    vault, _ = world
    (vault.parent / "outside.md").write_text("## Objectives\n- [ ] a\n", encoding="utf-8")
    with pytest.raises(objectives.NoNote):
        objectives.read(vault, rel)


def test_a_note_that_goes_while_the_page_reads_it_is_the_same_error(world, monkeypatch):
    vault, _ = world
    scan, new, ask = vaultscan.Kept(vault).scan(), vault / "01-Projects/Garden/New.md", objectives._readable
    new.write_text("## Objectives\n- [ ] a\n", encoding="utf-8")

    def and_then_it_goes(*args) -> str:
        found = ask(*args)
        new.unlink()
        return found

    monkeypatch.setattr(objectives, "_readable", and_then_it_goes)
    with pytest.raises(objectives.NoNote):
        objectives.read(vault, "01-Projects/Garden/New.md", None, scan)


def test_an_account_outside_its_own_zone_is_named_in_touched_by(world):
    vault, view = world
    for rel, stamp in ((SHARED, "touched_by: [acme]\r\n"), (WORK, "")):
        assert objectives.change(conf(vault), rel, TICK_A, view, TODAY)["state"] == "done"
        assert (vault / rel).read_bytes().decode() == \
            f"---\r\ntype: project\r\n{stamp}---\r\n\r\n## Objectives\r\n- [x] a ✅ 2026-12-17\r\n"


def test_lint_finds_nothing_new_and_the_dashboard_counts_it(world):
    vault, _ = world
    put(vault, GARDEN)
    manifest = load_manifest(vault)
    interface = load_interface(vault, manifest)
    assert interface is not None

    def found():
        return {f.key for f in lint.lint_vault(vault, interface) if f.path == NOTE}

    def counts():
        entry = next(p for p in build_model(vault, interface, manifest).projects if p.name == "Garden")
        return len(entry.open_tasks), len(entry.tasks)

    before, (opened, total) = found(), counts()
    for asked, expected in [
        ({"do": "tick", "line": "- [ ] plant beans"}, (opened - 1, total)),
        ({"do": "add", "section": "Later", "text": "dig"}, (opened, total + 1)),
        ({"do": "move", "line": "- [ ] compost", "section": "Someday"}, (opened, total + 1)),
        ({"do": "untick", "line": "- [x] plant beans ✅ 2026-12-17"}, (opened + 1, total + 1)),
    ]:
        assert change(vault, asked)["state"] == "done"
        assert counts() == expected
        assert found() <= before


def git(vault: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(vault), *args], capture_output=True, text=True, encoding="utf-8", timeout=30,
                          check=True).stdout


def test_a_change_is_searchable_and_committed(tmp_path):
    put(tmp_path, "## Objectives\n- [ ] a\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "dev@example.invalid")
    git(tmp_path, "config", "user.name", "Dev")
    answer = objectives.change(conf(tmp_path, True), NOTE, {"do": "add", "section": None, "text": "zucchini"})
    assert (answer["state"], answer["warnings"]) == ("done", [])
    assert git(tmp_path, "show", "--name-only", "--format=%s").split("\n") == [f"erudition: edit {NOTE}", "", NOTE, ""]
    with closing(search_index.open_index(tmp_path)) as conn:
        assert conn.execute("SELECT path FROM notes_fts WHERE notes_fts MATCH 'zucchini'").fetchall() == [(NOTE,)]


def test_a_failed_index_and_commit_are_warnings_on_a_done_change(tmp_path):
    target = put(tmp_path, "## Objectives\n- [ ] a\n")
    put(tmp_path, "not a database, " * 200, ".erudition/search.db")
    answer = objectives.change(conf(tmp_path, True), NOTE, TICK_A, today=TODAY)
    assert answer["state"] == "done"
    assert [w.split(":")[0] for w in answer["warnings"]] == ["search index update skipped", "auto-commit skipped"]
    assert target.read_bytes().decode() == "## Objectives\n- [x] a ✅ 2026-12-17\n"
