"""The map of the walks (v22/03, `scripts/walks/maps/`) against the page's
scripts: a control that joins the page joins the map, or its left-out list with
a reason, or this fails and says where it is drawn."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parent.parent / "scripts"))

from walks import around, mapping  # noqa: E402
from walks.mapping import Map, drawn, render, unmapped  # noqa: E402


@pytest.fixture(scope="module")
def whole() -> Map:
    return Map.load()


def test_every_control_is_on_the_map(whole: Map) -> None:
    said = unmapped(whole, drawn())
    assert not said, "\n".join(said)


@pytest.mark.parametrize("line, key", [
    ('btn("Archive", () => archive(item), `archive ${item.id}`);', "archive *"),
    ('h("a", {href: "#/new", "data-k": "brand new"}, "New");', "brand new"),
    ('el.setAttribute("data-k", isOpen ? "shut" : "ajar");', "ajar"),
    ('button.dataset.k = `row ${row} ${cell}`;', "row *"),
    ('field(edit, "colour", "Colour");', "colour *"),
    ('fold(`secrets ${path}`, "Secrets", rows);', "fold secrets *"),
])
def test_a_control_that_joins_the_page_is_missed(whole: Map, tmp_path: Path, line: str, key: str) -> None:
    scripts = tmp_path / "ui_static"
    shutil.copytree(mapping.SCRIPTS, scripts, ignore=shutil.ignore_patterns("fonts"))
    with open(scripts / "home.js", "a", encoding="utf-8") as home:
        home.write(f"\nfunction joins(item, isOpen, row, cell, edit, path, rows, el, button) {{ {line} }}\n")
    said = unmapped(whole, drawn(scripts))
    assert any(f"`{key}`" in one or key.split(" ")[0] in one for one in said) and all(one.startswith("home.js:") for one in said), said


def test_a_control_given_by_name_is_asked_for(whole: Map, tmp_path: Path) -> None:
    scripts = tmp_path / "ui_static"
    shutil.copytree(mapping.SCRIPTS, scripts, ignore=shutil.ignore_patterns("fonts"))
    with open(scripts / "log.js", "a", encoding="utf-8") as log:
        log.write('\nfunction joins(mystery) { return btn("Go", go, mystery); }\n')
    assert [one for one in unmapped(whole, drawn(scripts)) if "`mystery`" in one and one.startswith("log.js:")]


def test_a_control_that_left_the_page_leaves_the_map(whole: Map) -> None:
    gone = [one for one in drawn() if one.k != "refresh"]
    assert unmapped(whole, gone) == ["the map has `refresh`, which no script draws"]


def test_the_map_holds_together(whole: Map) -> None:
    """Each place, control and disturbance that the map names is there."""
    places = {one["name"] for one in whole.places}
    for one in whole.controls:
        assert one.kind in mapping.KINDS, one.k
        assert set(one.more["on"]) | set(one.more.get("from", ())) <= places, one.k
        named = [one.more["open"]] if "open" in one.more else []
        for step in (*one.more.get("before", ()), *one.more.get("first", ())):
            if step["do"] == "outside":
                assert step["what"] in around.OUTSIDE, step
            named += [step["k"]] if isinstance(step.get("k"), str) else step.get("k", [])
        for k in named:
            assert whole.find(k) or any(mapping.pattern(k).fullmatch(other.k) for other in whole.controls), f"{one.k} needs {k}, which isn't on the map"
    assert {one["what"] for one in whole.around if one["do"] == "outside"} == around.OUTSIDE.keys()
    assert {place for one in whole.around for place in one.get("on", ())} <= places
    assert {kind for one in whole.around for kind in one.get("aims", ())} == around.ABOUT.keys()


def test_a_step_is_counted_by_the_name_that_the_map_gives_it(whole: Map) -> None:
    """The late evening was counted as the night, and stood as never walked in the table of every hour."""
    names = [mapping.title(one) for one in [*whole.around, *whole.moves]]
    assert len(set(names)) == len(names)
    for one in whole.around:
        if one["do"] in ("outside", "server", "night"):
            step = {key: one[key] for key in ("do", "what", "late") if key in one}
            assert mapping.title(step) == mapping.title(one)


def test_nothing_that_is_left_out_hides_a_control(whole: Map) -> None:
    """A reason once named `*keep *`, and no walk ever pressed "Keep writing"."""
    for one in whole.controls:
        for place in one.more["on"]:
            assert whole.find(one.k.replace("*", "x"), place) is not None, f"{one.k} is on the map and left out"


@pytest.mark.texts
def test_the_map_to_read_is_as_the_data() -> None:
    assert mapping.RENDERED.read_text(encoding="utf-8") == render(Map.load()), "run `python scripts/walks/mapping.py`"
