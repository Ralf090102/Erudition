"""How a line under a project's Decisions is taken apart. That Home's list and
the project's page both go by it is held in tests/test_page_data.py."""

from __future__ import annotations

import hashlib

import pytest

import pace
from erudition import decisionline

NOTE = "01-Projects/Shop/Shop.md"


def read(*lines: str, nested: bool = False) -> list[decisionline.Decision]:
    return list(decisionline.of_note(NOTE, lines, nested))


WRITTEN = {
    "both parts": ("2026-03-08: Email the baker. Why: they know them. Beat: an automatic email.",
                   ("2026-03-08", None, "Email the baker.", "they know them.", "an automatic email.")),
    "a reason alone": ("2026-03-05: Prices in one table. Why: one place to change them.",
                       ("2026-03-05", None, "Prices in one table.", "one place to change them.", None)),
    "what it beat alone": ("2026-03-02: Retry twice. Beat: retry until midnight.",
                           ("2026-03-02", None, "Retry twice.", None, "retry until midnight.")),
    "neither": ("2026-03-02: Retry twice.", ("2026-03-02", None, "Retry twice.", None, None)),
    "brackets after the day": ("2026-03-08 (user): One menu. Why: it is shorter.",
                               ("2026-03-08", "user", "One menu.", "it is shorter.", None)),
    "several words in brackets": ("2026-03-08 (user, after a council): One menu.", ("2026-03-08", "user, after a council", "One menu.", None, None)),
    "brackets later on": ("2026-03-08: One menu (user). Why: shorter.", ("2026-03-08", None, "One menu (user).", "shorter.", None)),
    "brackets in the middle": ("2026-03-08: One menu (user) and two.", ("2026-03-08", None, "One menu (user) and two.", None, None)),
    "brackets in brackets": ("2026-03-08 (user (both)): One menu.", ("2026-03-08", None, "(user (both)): One menu.", None, None)),
    "empty brackets": ("2026-03-08 ( ): One menu.", ("2026-03-08", None, "One menu.", None, None)),
    "brackets and nothing after": ("2026-03-08 (user):", ("2026-03-08", None, "(user):", None, None)),
    "Why: twice": ("2026-03-08: One menu. Why: shorter. Why: cheaper. Beat: two.",
                   ("2026-03-08", None, "One menu.", "shorter. Why: cheaper.", "two.")),
    "what it beat before the reason": ("2026-03-08: One menu. Beat: two. Why: shorter.", ("2026-03-08", None, "One menu.", "shorter.", "two.")),
    "a reason without words": ("2026-03-08: One menu. Why: Beat: two.", ("2026-03-08", None, "One menu.", None, "two.")),
    "a reason and nothing decided": ("2026-03-08: Why: shorter.", ("2026-03-08", None, "Why: shorter.", None, None)),
    "Why: inside a word": ("2026-03-08: One menu, see theWhy: page.", ("2026-03-08", None, "One menu, see theWhy: page.", None, None)),
    "no colon after the day": ("2026-03-08 one menu. Why: shorter.", ("2026-03-08", None, "one menu.", "shorter.", None)),
    "spaces that don't break after the day": ("2026-03-08:\u00a0One menu. Why:\u00a0shorter.", ("2026-03-08", None, "One menu.", "shorter.", None)),
    "a comma after the day": ("2026-03-08, one menu.", ("2026-03-08", None, "one menu.", None, None)),
    "a full stop after the day": ("2026-03-08. One menu. Why: shorter.", ("2026-03-08", None, "One menu.", "shorter.", None)),
    "a hyphen after the day": ("2026-03-08 - One menu.", ("2026-03-08", None, "One menu.", None, None)),
    "a hyphen without a space before it": ("2026-03-08- One menu.", ("2026-03-08", None, "One menu.", None, None)),
    "a dash without spaces": ("2026-03-08\u2014One menu.", ("2026-03-08", None, "One menu.", None, None)),
    "a dash after the brackets": ("2026-03-08 (user) \u2013 One menu.", ("2026-03-08", "user", "One menu.", None, None)),
    "a full stop after the brackets": ("2026-03-08 (user). One menu.", ("2026-03-08", "user", "One menu.", None, None)),
    "a bracket that closes after the day": ("2026-03-08) One menu.", ("2026-03-08", None, "One menu.", None, None)),
    "two days": ("2026-03-08/09: One menu.", ("2026-03-08", None, "/09: One menu.", None, None)),
    "from one day to another": ("2026-03-08..2026-03-09: One menu.", ("2026-03-08", None, "..2026-03-09: One menu.", None, None)),
    "a sign that belongs to what was decided": ("2026-03-08: -5 degrees is the limit.", ("2026-03-08", None, "-5 degrees is the limit.", None, None)),
    "a name that begins with a full stop": ("2026-03-08 .env stays.", ("2026-03-08", None, ".env stays.", None, None)),
    "a day and a full stop": ("2026-03-08.", (None, None, None, None, None)),
    "a file named by its day": ("2026-03-08.md is split.", (None, None, None, None, None)),
    "a note named by its day": ("2026-03-08-ovens is split.", (None, None, None, None, None)),
    "no day": ("Keep the oven page. Why: it is read.", (None, None, None, None, None)),
    "a day there isn't": ("2026-02-31: One menu. Why: shorter.", (None, None, None, None, None)),
    "a day further on": ("On 2026-03-08: one menu.", (None, None, None, None, None)),
    "a day alone": ("2026-03-08:", (None, None, None, None, None)),
    "a day that owns something": ("2026-03-08's menu stays.", (None, None, None, None, None)),
    "a moment": ("2026-03-08T09:00 one menu.", (None, None, None, None, None)),
    "digits of another script": ("٢٠٢٦-٠٣-٠٨: One menu.", (None, None, None, None, None)),
}


@pytest.mark.parametrize("line, parts", WRITTEN.values(), ids=WRITTEN)
def test_a_line_is_taken_apart_or_stays_whole(line, parts):
    found, = read(f"- {line}")
    assert (found.day, found.aside, found.decided, found.why, found.beat) == parts
    assert found.line == line


def test_only_list_items_are_decisions_and_nested_ones_when_asked_for():
    lines = ["Spilled to [[Shop-Decisions]].", "- One", "* Two  ", "+ Three", "  - Under three", "\t* 2026-03-08: Under three too", "- [ ] A box", "-No space", "- ", ""]
    assert [found.line for found in read(*lines)] == ["One", "Two", "Three"]
    assert [found.line for found in read(*lines, nested=True)] == ["One", "Two", "Three", "Under three", "2026-03-08: Under three too"]


def test_an_id_is_a_hash_of_the_notes_path_and_the_line():
    found, = read("- 2026-03-08: One menu.")
    assert found.id == hashlib.sha256(f"{NOTE}\n2026-03-08: One menu.".encode()).hexdigest()[:16]
    other, = decisionline.of_note("01-Projects/Cafe/Cafe.md", ["- 2026-03-08: One menu."])
    reworded, = read("- 2026-03-08: One menu, printed.")
    assert len({found.id, other.id, reworded.id}) == 3


def test_an_id_stays_when_the_line_moves_and_two_of_the_same_line_have_two():
    once, = read("- 2026-03-08: One menu.")
    twice = read("- 2026-03-07: Two.", "* 2026-03-08: One menu.", "- 2026-03-08: One menu.")
    assert twice[1].id == once.id
    assert len({found.id for found in twice}) == 3 and [found.line for found in twice[1:]] == [once.line] * 2
    assert [found.id for found in twice] == [found.id for found in read(*(f"- {found.line}" for found in twice))]


def test_one_line_has_one_id_whether_nested_ones_are_asked_for_or_not():
    """Home asks for them and the project's page doesn't."""
    lines = ["- 2026-03-08: One menu.", "  - 2026-03-08: One menu.", "- 2026-03-08: One menu."]
    all_three, top = ([one.id for one in decisionline.of_note("menu.md", lines, nested)] for nested in (True, False))
    assert len(set(all_three)) == 3 and top == [all_three[0], all_three[2]]


@pytest.mark.speed
@pytest.mark.parametrize("line, decided", [
    ("2026-03-08: " + "a " * 400_000 + "end.", "a " * 400_000 + "end."),
    ("2026-03-08: a" + " " * 800_000 + "Why: end.", "a"),
    ("2026-03-08 " + "(" * 800_000 + "end.", "(" * 800_000 + "end."),
    ("2026-03-08 (" + " " * 800_000 + "end.", "(" + " " * 800_000 + "end."),
    ("2026-03-08" + " " * 800_000 + "(end.", "(end."),
    ("2026-03-08 " + "-" * 800_000 + "end.", "-" * 800_000 + "end."),
], ids=["words", "spaces", "brackets", "spaces in brackets", "spaces after the day", "hyphens"])
def test_a_line_of_any_length_is_taken_apart_in_no_time(within, line, decided):
    def taken_apart() -> tuple[str, str | None]:
        found, = read(f"- {line}")
        return found.line, found.decided

    assert within.passes(taken_apart, pace.SLOW) == (line, decided)
