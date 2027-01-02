"""A note's passages, its outline and one of its sections (`erudition/passages.py`)."""

from __future__ import annotations

import os
import random
import re
import statistics
import subprocess
import sys
import tracemalloc
from pathlib import Path

import pytest

from erudition import lint, passages

SEEDS = int(os.environ.get("PASSAGES_SEEDS", "150"))
A_SECOND = 15
"""Passes of `pace` that make a second on the owner's Mac when it is quiet, and 15 at most."""


def brief(found):
    return [(one.headings, one.first, one.last, one.text) for one in found]


def filled(piece, head="", length=1_000_000):
    """`head` and then `piece` over and over, `length` characters in all."""
    return head + (piece * (length // len(piece) + 1))[:length - len(head)]


def run_within(work, most):
    """What `work` gives, unless it runs more than `most` lines of the module: a loop that never ends fails here at once,
    before it holds more than that many steps can make."""
    ran = 0

    def trace(frame, event, arg):
        nonlocal ran
        if frame.f_code.co_filename != passages.__file__:
            return None
        ran += event == "line"
        if ran > most:
            raise AssertionError(f"over {most:,} lines of the module ran")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        return work()
    finally:
        sys.settrace(before)


GROWING = {
    "a word longer than a passage": "x" * 5000,
    "long words": filled("w" * 1300 + " ", length=5000),
    "long lines": filled("x" * 1300 + "\n", length=5000),
    "blanks in a line": "a" + " " * 5000 + "b",
    "headings": filled("#\t\n", length=5000),
    "short lines": filled("a\n", length=5000),
    "items": filled("- \n", length=5000),
    "quotes": filled("> a\n", length=5000),
    "fences": filled("```\n", length=5000),
    "empty lines": "a" + "\n" * 5000 + "b",
}


@pytest.mark.parametrize("kind", GROWING)
def test_the_steps_and_what_is_held_grow_with_the_text_only(kind):
    text = GROWING[kind]
    for work in (lambda: passages.cut(text), lambda: passages.outline(text).as_text(), lambda: passages.section(text, "a")):
        run_within(work, 50 * len(text))
        tracemalloc.start()
        try:
            answer = work()
            held = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert held < 400 * len(text), (held, answer is None)


def test_a_note_is_cut_at_its_headings():
    text = "---\ntype: plan\n---\nBefore all headings.\n\n# Launch\n\nSoon.\n\n## Order\n\n1. ship\n"
    assert brief(passages.cut(text)) == [
        ((), 1, 4, "---\ntype: plan\n---\nBefore all headings."),
        (("Launch",), 6, 8, "# Launch\n\nSoon."),
        (("Launch", "Order"), 10, 12, "## Order\n\n1. ship"),
    ]


def test_levels_that_jump_keep_what_is_above():
    assert [one.headings for one in passages.cut("# A\n#### B\n## C\n")] == [("A",), ("A", "B"), ("A", "C")]


def test_headings_in_code_front_matter_and_comments_are_none():
    text = "---\n# yaml\n---\n```\n# in code\n```\n<!--\n# in a comment\n-->\n%%\n# in Obsidian's\n%%\n~~~\n# in tildes\n~~~\n"
    assert [one.headings for one in passages.cut(text)] == [()]


def test_a_comment_that_is_never_closed_or_stands_in_code_hides_nothing():
    for opening in ("<!-- open", "%% open", "`<!--` in code", "```\n<!--\n```"):
        assert passages.cut(f"{opening}\n\n# Real\n\n-->\n"if "code" in opening else f"{opening}\n\n# Real\n")[-1].headings == ("Real",), opening


def test_only_a_comment_that_opens_a_line_hides_headings():
    for opening in ("text <!-- mid line", "`a` <!-- after code", "50% %% sure"):
        assert passages.cut(f"{opening}\n\n# Real\n\n-->\n%%\n")[1].headings == ("Real",), opening
    assert [one.headings for one in passages.cut("  <!-- a\n# in it\nb --> # not one\n# Real\n")] == [(), ("Real",)]


def test_a_comment_mark_inside_another_comment_opens_nothing():
    assert [one.headings for one in passages.cut("<!--\n%%\n-->\n# Real\n%%\n")] == [(), ("Real",)]


def test_front_matter_may_end_in_dots():
    assert [one.headings for one in passages.cut("---\n# of yaml\n...\n# Real\n")] == [(), ("Real",)]


def test_a_block_is_closed_by_its_own_kind_of_fence():
    for opening, other in (("```", "~~~"), ("~~~", "```")):
        block = f"{opening}\n{words('b', 300)}\n{other}\n\n# not a heading\n{words('c', 300)}\n{opening}"
        found = passages.cut(f"{words('a', 700)}\n\n{block}\n\n# Real\n")
        assert [one.text for one in found] == [words("a", 700), block, "# Real"], opening
        assert [one.headings for one in found] == [(), (), ("Real",)], opening


def test_a_tab_may_follow_the_marks_of_a_heading():
    assert [one.headings for one in passages.cut("#\tA\n##\tB\n")] == [("A",), ("A", "B")]


def test_underlined_headings_are_none_and_hashes_at_the_end_are_dropped():
    assert [one.headings for one in passages.cut("Title\n=====\n\nSub\n---\n")] == [()]
    assert [one.headings for one in passages.cut("## Closed ##\n#no heading\n ## indented\n")] == [("Closed",)]


def test_a_title_keeps_the_code_that_it_begins_with():
    text = "# `cut`\na\n## `cut` and more ##\nb\n### a `b` c\nd\n"
    titles = ("`cut`", "`cut` and more", "a `b` c")
    assert [one.headings for one in passages.cut(text)] == [titles[:1], titles[:2], titles]
    assert [one.title for one in passages.outline(text).sections] == [*titles]
    for name, first in (("`cut`", 1), ("cut", 1), ("cut and more", 3), ("cut > `cut` and more", 3)):
        assert [place.first for place in passages.section(text, name).places] == [first]
    assert passages.section(text, "and more") is None


def test_empty_front_matter_only_and_windows_line_ends():
    assert passages.cut("") == [] == passages.cut("\n \n\n")
    assert brief(passages.cut("---\na: 1\n---\n")) == [((), 1, 3, "---\na: 1\n---")]
    assert brief(passages.cut("# A\r\none\r\n\r\n# B\r\ntwo")) == [
        (("A",), 1, 2, "# A\r\none"), (("B",), 4, 5, "# B\r\ntwo")]


def texts(text):
    return [one.text for one in passages.cut(text)]


def words(letter, length):
    """A line of `length` characters that begins and ends with `letter`."""
    return (f"{letter} " * length)[:length - 1] + letter


def test_a_long_part_is_cut_at_empty_lines_and_neighbours_are_joined():
    a, b, c = words("a", 500), words("b", 500), words("c", 500)
    assert texts(f"# H\n\n{a}\n\n{b}\n\n{c}\n") == [f"# H\n\n{a}\n\n{b}", c]


def test_a_code_block_stays_whole_when_it_fits():
    before, one, two = words("a", 700), words("b", 300), words("c", 300)
    block = f"```\n{one}\n\n{two}\n```"
    assert texts(f"{before}\n\n{block}\n") == [before, block]
    assert texts(f"{before}\n{block}\n") == [before, block]


def test_a_list_item_stays_whole_with_what_belongs_to_it():
    first = f"- {words('a', 500)}\n  - {words('b', 200)}\n\n  {words('c', 200)}\nand its lazy line"
    second, third = f"- {words('d', 500)}", "- e"
    assert texts(f"# H\n\n{words('x', 600)}\n{first}\n{second}\n{third}\n") == [
        f"# H\n\n{words('x', 600)}", first, f"{second}\n{third}"]


def test_a_callout_stays_whole_when_it_fits():
    callout = f"> [!note] Keep\n> {words('a', 400)}\n>\n> {words('b', 400)}"
    assert texts(f"{words('x', 600)}\n\n{callout}\n") == [words("x", 600), callout]


def test_a_code_block_inside_a_callout_stays_whole():
    before = f"> [!note] Keep\n> {words('a', 700)}"
    for fence in ("```", "~~~"):
        block = f"> {fence}\n> {words('b', 300)}\n>\n> {words('c', 300)}\n> {fence}"
        assert texts(f"{before}\n{block}\n") == [before, block]


def test_a_fence_in_a_quote_ends_with_the_quote_and_closes_no_block_outside():
    quote = f"> ```\n> never closed\n{words('a', 600)}"
    block = f"```\n{words('b', 300)}\n\n{words('c', 300)}\n```"
    assert texts(f"{quote}\n\n{block}\n") == [quote, block]
    assert texts(f"{quote}\n{block}\n") == [quote, block]
    unclosed = f"> ```\n> never closed\n> {words('a', 600)}"
    again = f"> ```\n> {words('b', 300)}\n>\n> {words('c', 300)}\n> ```"
    assert texts(f"{unclosed}\n\n{again}\n") == [unclosed, again]
    block = f"```\n{words('b', 300)}\n> ```\n\n{words('c', 300)}\n```"
    assert texts(f"{words('a', 700)}\n\n{block}\n") == [words("a", 700), block]


def test_an_empty_line_of_a_quote_inside_code_is_no_empty_line():
    begun = f"> ```\n> {words('a', 500)}\n>\n> {words('b', 500)}"
    assert texts(f"{begun}\n> {words('c', 500)}\n> ```\n") == [begun, f"> {words('c', 500)}\n> ```"]


def test_a_line_end_is_a_place_to_cut_before_a_space_in_the_line_before():
    long, below = f"- {words('a', 2397)}", f"  {words('b', 300)}"
    assert [(one.first, one.text) for one in passages.cut(f"{long}\n{below}\n")][1:] == [(1, long[1200:]), (2, below)]


def test_an_empty_line_is_the_place_to_cut_before_an_item_is():
    a, b, c = (f"- {words(letter, 500)}" for letter in "abc")
    assert texts(f"{a}\n\n{b}\n{c}\n") == [a, f"{b}\n{c}"]


def test_a_nested_item_stays_whole_with_what_belongs_to_it():
    first = f"- top\n  - {words('a', 400)}"
    second = f"  - {words('b', 500)}\n\n    {words('c', 500)}"
    assert texts(f"{first}\n{second}\n") == [first, second]


def test_an_item_in_a_callout_stays_whole_with_what_belongs_to_it():
    first = f"> [!note] Keep\n> - {words('a', 400)}"
    second = f"> - {words('b', 500)}\n>\n>   {words('c', 500)}"
    assert texts(f"{first}\n{second}\n") == [first, second]


CLOSED = {
    "a code block": ["```", words("b", 220), "```"],
    "a code block that is never closed": ["```", words("b", 220)],
    "a table": ["| a |", "| --- |", f"| {words('b', 220)} |"],
    "a heading": [f"## {words('b', 220)}"],
    "a rule": [words("b", 220), "", "***"],
    "an item without words": [words("b", 220), "", "-  "],
    "an item that is a heading": [words("b", 220), "", "-  # b"],
    "a rule of stars with blanks": [words("b", 220), "", "* * *"],
    "a rule of dashes with blanks, also behind it": [words("b", 220), "", "- \t- - "],
    "a title by its underline": [words("b", 220), "==="],
    "a table without bars around it": ["b | b", "--- | ---", f"{words('b', 220)} | b"],
    "a comment": [words("b", 220), "", "<!-- b -->"],
    "a comment of several lines": [words("b", 220), "", "<!-- b", "b", "- b", "-->"],
    "code by its indent": [words("b", 220), "", "    b"],
    "code by its indent that looks like an item": [words("b", 220), "", "    - b"],
    "code by two tabs": [words("b", 220), "", "\t\tb"],
    "an item that is code by its indent": [words("b", 220), "", "-     b"],
}

GOES_ON = {
    "a bar and no table": [f"|b| is {words('b', 220)}"],
    "an underline without a title": [words("b", 220), "", "==="],
    "three dashes inside a line": [words("b", 220), "", "- - - b"],
    "a comment that is never closed, and a line below it": ["<!-- b", words("b", 220)],
    "text behind a comment": ["<!-- b", "b -->", words("b", 220)],
    "text below a table that has ended": ["| b |", "| --- |", "", words("b", 220)],
    "three blanks more": [words("b", 220), "", "   b"],
    "a tab, which is two blanks there": [words("b", 220), "", "\tb"],
    "a line further in": [words("b", 220), "      b"],
    "the second line of a table without the first": [words("b", 220), "", "--- | ---"],
}
CONTAINERS = (("> [!note] Run this", "> "), ("- Run this:", "  "), ("-\tRun this:", "\t"))


@pytest.mark.parametrize(("opening", "inside", "end"), [
    (*container, end) for container in CONTAINERS for end in CLOSED if container[1] == "> " or end != "a code block that is never closed"])
def test_text_right_below_belongs_to_a_callout_or_an_item_only_where_a_paragraph_goes_on(opening, inside, end):
    above, below = words("a", 1000), words("c", 1100)
    block = "\n".join([opening, *(f"{inside}{line}" for line in CLOSED[end])])
    assert texts(f"{above}\n\n{block}\n{below}\n") == [above, block, below]
    assert texts(f"{above}\n\n{block}\n\n{below}\n") == [above, block, below]


@pytest.mark.parametrize("below", [words("c", 400), f"| {words('c', 400)} |", f"c\n===\n{words('c', 400)}"],
                         ids=["text", "a bar", "text with an underline, which is text there"])
@pytest.mark.parametrize(("opening", "inside", "end"), [
    (*container, end) for container in CONTAINERS for end in GOES_ON if container[1] != "\t" or not end.startswith("a tab")])
def test_what_goes_on_with_the_last_paragraph_of_a_callout_or_an_item_belongs_to_it(opening, inside, end, below):
    above, last = words("a", 900), words("d", 700)
    block = "\n".join([opening, *(f"{inside}{line}".rstrip() for line in GOES_ON[end])])
    assert len(f"{above}\n{block}") <= 1200 < len(f"{block}\n{below}\n---\n{last}")
    assert texts(f"{above}\n{block}\n{below}\n---\n{last}\n") == [above, f"{block}\n{below}\n---", last]


def test_an_underline_right_below_a_callout_is_text_of_it():
    above, block, last = words("a", 900), f"> {words('b', 220)}\n===\n{words('c', 400)}", words("d", 700)
    assert texts(f"{above}\n{block}\n---\n{last}\n") == [above, f"{block}\n---", last]


@pytest.mark.parametrize("begun", [f"> - {words('b', 120)}\n> {words('b', 120)}", f"> > {words('b', 120)}\n> {words('b', 120)}"],
                         ids=["an item", "a quote"])
def test_a_line_that_goes_on_with_what_stands_deeper_in_a_callout_takes_no_underline(begun):
    above, block, last = words("a", 900), f"{begun}\n> ===\n{words('c', 400)}", words("d", 700)
    assert texts(f"{above}\n{block}\n---\n{last}\n") == [above, f"{block}\n---", last]


def test_an_item_in_a_callout_keeps_a_line_that_is_not_indented_and_ends_with_the_quote_around_it():
    first, item = f"> {words('a', 900)}", f"> - {words('b', 250)}\n> {words('b', 250)}"
    assert texts(f"{first}\n{item}\n") == [first, item]
    first, item = words("a", 900), f"- {words('b', 100)}\n  > - {words('b', 100)}"
    assert texts(f"{first}\n{item}\n> {words('c', 300)}\n---\n{words('d', 700)}\n")[0] == f"{first}\n{item}"


def test_an_item_in_a_callout_ends_with_it():
    first, second = f"> - {words('a', 900)}", f">\n> {words('b', 500)}\n> {words('b', 500)}"
    assert texts(f"{first}\n\n{second}\n") == [first, second]


def test_a_comment_in_an_item_ends_with_it():
    begun = f"{words('a', 700)}\n- {words('b', 220)}\n  <!-- b"
    second, last = f"- {words('c', 220)}\n{words('c', 400)}\n---", f"{words('d', 700)}\n\n-->"
    assert texts(f"{begun}\n{second}\n{last}\n") == [begun, second, last]


def test_a_rule_right_below_a_callout_or_an_item_is_no_part_of_it():
    above, below = words("a", 1000), f"---\n{words('c', 1100)}"
    for block in (f"> [!note] N\n> {words('b', 184)}", f"- {words('b', 90)}\n  {words('b', 103)}"):
        assert len(f"{above}\n\n{block}") == 1200
        assert texts(f"{above}\n\n{block}\n{below}\n") == [f"{above}\n\n{block}", below]


@pytest.mark.parametrize(("block", "below"), [
    (f"- {words('b', 200)}\n\n  > {words('c', 200)}", f"> [!note] N\n> {words('d', 900)}"),
    (f"- {words('b', 200)}\n\n  | c |\n  | --- |\n  | {words('c', 200)} |", f"| d |\n| --- |\n| {words('d', 900)} |"),
    (f"> {words('b', 200)}\n>\n> | c |\n> | --- |\n> | {words('c', 200)} |", f"| d |\n| --- |\n| {words('d', 900)} |"),
], ids=["a quote in an item", "a table in an item", "a table in a callout"])
def test_what_begins_in_an_item_or_a_callout_ends_with_it(block, below):
    above = words("a", 900)
    assert texts(f"{above}\n\n{block}\n{below}\n") == [above, block, below]


def test_a_code_block_right_below_a_quote_is_no_part_of_it():
    begun = f"{words('a', 400)}\n> {words('b', 500)}"
    block = f"```\n{words('c', 400)}\n```"
    assert texts(f"{begun}\n{block}\n") == [begun, block]


def test_a_lazy_line_stays_with_the_nested_item_that_it_goes_on_with():
    first, second = f"- {words('a', 500)}", f"  - {words('b', 400)}\n{words('c', 400)}"
    assert texts(f"{first}\n{second}\n") == [first, second]


def test_a_table_ends_with_its_last_row():
    above, below = words("a", 900), words("c", 1000)
    table = f"| a |\n| --- |\n| {words('b', 300)} |"
    assert texts(f"{above}\n\n{table}\n{below}\n") == [above, table, below]


def test_a_code_block_that_is_never_closed_stays_whole():
    block = f"```\n{words('b', 300)}\n\n{words('c', 400)}"
    assert texts(f"{words('a', 600)}\n\n{block}\n") == [words("a", 600), block]


@pytest.mark.parametrize("marks", [("-", "-"), ("*", "*"), ("+", "+"), ("1.", "2."), ("1)", "2)")])
def test_each_mark_of_a_list_makes_an_item(marks):
    first = f"{marks[0]} {words('a', 500)}"
    second = f"{marks[1]} {words('b', 500)}\n   {words('c', 500)}"
    assert texts(f"{first}\n{second}\n") == [first, second]


def test_a_table_is_cut_between_its_rows():
    rows = [f"| {n:02} | {words('a', 290)} |" for n in range(7)]
    assert texts("\n".join(["Before:", *rows]) + "\n") == ["\n".join(["Before:", *rows[:3]]), "\n".join(rows[3:])]
    fits = rows[:3]
    assert texts("\n".join([words("x", 600), *fits]) + "\n") == [words("x", 600), "\n".join(fits)]


def test_a_part_without_other_places_is_cut_at_line_ends():
    lines = [words(letter, 300) for letter in "abcdefg"]
    assert texts("\n".join(lines)) == ["\n".join(lines[:3]), "\n".join(lines[3:6]), lines[6]]


def test_a_longer_line_is_cut_at_spaces_and_a_single_word_is_not():
    long = "abcdefghi " * 300
    found = passages.cut(f"# H\n{long}\n")
    assert [(one.first, one.last) for one in found] == [(1, 2), (2, 2), (2, 2)]
    assert all(len(one.text) <= 1200 for one in found)
    assert found[0].text.startswith("# H\nabcdefghi ")
    assert " ".join(one.text for one in found) == f"# H\n{long.rstrip()}"
    word = "x" * 3000
    assert texts(f"before {word} after\n") == ["before", word, "after"]
    assert texts(f"    {'y ' * 700}\n")[0].startswith("    y y")


def test_no_passage_holds_only_blanks():
    assert texts("a" + " " * 5000 + "b\n") == ["a", "b"]
    assert texts("a\n" + "\n" * 5000 + "b\n") == ["a", "b"]


def item(n):
    return f"- D{n} {words('a', 300)}"


def begins(n):
    """What the outline shows of the item `n`: 80 characters."""
    return f"- D{n} " + "a " * 37 + "…"


def plan():
    """Twenty lines and then three sections that make the note long enough for all of its outline."""
    rest = "".join(f"\n## More {n}\n\n{words('b', 1300)}\n" for n in range(1, 4))
    return ("---\ntype: plan\n---\n\n# Plan\n\nShort.\n\n## Decisions\n\n" + "".join(f"{item(n)}\n" for n in range(1, 7))
            + "\n## Links\n\n- x\n" + rest)


def test_the_outline_has_each_heading_with_its_lines_and_size():
    made = passages.outline(plan())
    assert [(one.level, one.title, one.first, one.last) for one in made.sections] == [
        (1, "Plan", 5, 32), (2, "Decisions", 9, 16), (2, "Links", 18, 20),
        (2, "More 1", 22, 24), (2, "More 2", 26, 28), (2, "More 3", 30, 32)]
    assert [one.chars for one in made.sections[1:4]] == [1849, 13, 1311]
    assert made.sections[1].beginnings == tuple((10 + n, begins(n)) for n in range(1, 7))
    assert [one.beginnings for one in made.sections if one.title != "Decisions"] == [()] * 5
    assert made.head_text == "---\ntype: plan\n---"
    assert (made.head.level, made.head.first, made.head.last) == (0, 1, 3)


def test_the_outline_as_text():
    assert passages.outline(plan()).as_text() == "\n".join([
        "---", "type: plan", "---",
        "L5-32 # Plan (5,819)",
        "L9-16 ## Decisions (1,849)",
        *(f"  L{10 + n} {begins(n)}" for n in range(1, 7)),
        "L18-20 ## Links (13)",
        "L22-24 ## More 1 (1,311)",
        "L26-28 ## More 2 (1,311)",
        "L30-32 ## More 3 (1,311)",
    ])


def test_paragraphs_items_and_rows_give_a_beginning_each_and_what_belongs_to_them_none():
    body = f"{words('a', 900)}\nsecond line\n\n```\ncode\n\n| in code |\n```\n\n- one\n\n  of one\n- two\n\n| a |\n|---|\n| b |\n\n{words('b', 900)}\n"
    (only,) = passages.outline(f"# H\n\n{body}").sections
    assert [line for line, _ in only.beginnings] == [3, 6, 12, 15, 17, 19, 21]
    assert [begun for _, begun in only.beginnings][1:6] == ["```", "- one", "- two", "| a |", "| b |"]


def test_a_head_of_over_600_characters_is_shown_as_far_as_its_lines_fit():
    head = "\n".join(words(letter, 250) for letter in "abc")
    made = passages.outline(f"{head}\n\n# H\n\n{words('d', 1400)}\n" + "".join(f"## {n}\n{words('e', 1000)}\n" for n in range(3)))
    assert made.head_text == "\n".join(head.split("\n")[:2])
    assert made.as_text().split("\n")[2:4] == ["… (the head is L1-3, 752 characters)", "L5-13 # H (4,423)"]


def test_what_follows_a_long_first_line_of_the_head_has_its_beginnings():
    made = passages.outline("\n\n".join([words("a", 700), *(words(letter, 500) for letter in "bcd")]))
    assert made.head_text == ("a " * 300).rstrip()
    assert [line for line, _ in made.head.beginnings] == [3, 5, 7]


def test_a_note_without_headings_gives_the_beginnings_of_its_head():
    note = "\n\n".join(words(letter, 500) for letter in "abcdefghijkl")
    made = passages.outline(note)
    assert made.sections == () and made.head_text == words("a", 500)
    assert [line for line, _ in made.head.beginnings] == list(range(3, 24, 2))
    assert made.as_text().split("\n")[2] == "  L3 " + "b " * 39 + "b…"


@pytest.mark.parametrize(("length", "listed"), [(1500, 0), (1501, 2)])
def test_only_a_section_over_1500_characters_gets_beginnings(length, listed):
    start = f"## S\n\n- {words('a', 700)}\n- "
    text = start + words("b", length - len(start))
    (only,) = passages.outline(text + "\n").sections
    assert (only.chars, len(only.beginnings)) == (length, listed)


def test_a_head_of_600_characters_stands_whole_and_one_of_601_does_not():
    for length, whole in ((600, True), (601, False)):
        head = f"{words('a', 300)}\n{words('b', length - 301)}"
        made = passages.outline(f"{head}\n\n# H\n\n{words('c', 7000)}\n")
        assert (made.head_text == head, made.head.chars) == (whole, length)


def test_the_beginnings_go_before_the_deepest_headings_do():
    note = "## Items\n\n" + "- a\n" * 600 + "## Parent\n" + "".join(f"### {'t' * 200} {n}\n" for n in range(40))
    shown = passages.outline(note).as_text()
    assert "## Items" in shown and "## Parent" in shown and "\n  L" not in shown
    assert shown.endswith("headings and 600 beginnings aren't shown)")


def test_over_the_limit_the_beginnings_go_first():
    note = "".join(f"## S{n}\n\n" + "".join(f"{item(i)}\n" for i in range(6)) for n in range(10))
    shown = passages.outline(note).as_text()
    assert len(shown) <= 4000 and len(re.findall(r"^L\d+-\d+ ## ", shown, re.M)) == 10
    assert len(re.findall(r"^  L", shown, re.M)) + int(re.search(r"\((\d+) beginnings aren't shown\)$", shown)[1]) == 60
    assert len(re.findall(r"^  L\d+ - D0 ", shown, re.M)) == 10, "each section gets its first before one gets its last"


def test_no_beginning_is_shown_while_a_heading_is_left_out_even_where_one_would_fit():
    note = "## Short items\n\n" + "- a\n" * 600 + "".join(f"## {'t' * 200} {n}\n" for n in range(40))
    shown = passages.outline(note).as_text().split("\n")
    assert [line for line in shown if line.startswith("  L")] == []
    assert shown[-1] == f"({41 - len(shown) + 1} headings and 600 beginnings aren't shown)"
    assert len("\n".join(shown)) <= len(note) // 3 - 100, "room for a beginning is left"


def test_then_the_deepest_headings_go():
    note = "".join(f"# P{n}\n" + "".join(f"## M{n}.{i}\n### D{n}.{i}\n{words('a', 100)}\n" for i in range(80)) for n in range(3))
    shown = passages.outline(note).as_text()
    assert len(shown) <= 4000
    assert len(re.findall(r" # P\d \(", shown)) == 3
    assert "###" not in shown and 0 < len(re.findall(r" ## M", shown)) < 240
    assert len(re.findall(r" ## M", shown)) + int(re.search(r"\((\d+) headings aren't shown\)$", shown)[1]) == 480


def test_the_outline_is_at_most_a_third_of_the_note_but_for_what_says_what_is_left_out():
    for note in ("", "x", "# H\n", "head\n" * 30, "# A heading\n\ntext\n" * 4):
        shown = [line for line in passages.outline(note).as_text().split("\n") if not line.startswith(("(", "… ("))]
        assert len("\n".join(shown)) <= len(note) // 3, note
    long_title = f"# {'t' * 5000}\n\n{words('a', 30_000)}\n"
    assert len(passages.outline(long_title).as_text()) < 400


def test_the_line_that_says_what_is_left_out_stands_even_when_it_alone_is_over_the_third():
    assert passages.outline("# H\n").as_text() == "(1 heading isn't shown)"
    assert passages.outline("# A heading\n\ntext\n" * 4).as_text() == "(4 headings aren't shown)"
    assert passages.outline("x").as_text() == "… (the head is L1-1, 1 character)"


def test_in_a_short_note_the_head_gives_way_before_the_headings_do():
    front = "---\n" + "".join(f"key{n:02}: {'v' * 40}\n" for n in range(11)) + "---\n"
    note = front + "".join(f"## H{n:02}\n\n{words('a', 70)}\n\n" for n in range(12))
    shown = passages.outline(note).as_text()
    assert re.findall(r"## (H\d\d) ", shown) == [f"H{n:02}" for n in range(12)]
    head = shown[:shown.index("\nL14-")]
    assert head.startswith("---\nkey00: ") and head.endswith("\n… (the head is L1-13, 535 characters)")
    assert len(head) <= len(note) // 3 // 2 and len(shown) <= len(note) // 3


TWICE = "# Launch\n\nIntro.\n\n## Order\n\n1. ship\n\n### Detail\n\nd\n\n## Links\n\n# Other\n\n## Order\n\nx\n"


def asked(text, name):
    found = passages.section(text, name)
    return found and ([tuple(place) for place in found.places], found.text)


def test_a_section_comes_with_all_below_it():
    assert asked(TWICE, "Launch") == ([(("Launch",), 1, 13)], TWICE[:TWICE.index("\n\n# Other")])
    assert asked(TWICE, "links") == ([(("Launch", "Links"), 13, 13)], "## Links")


def test_a_name_that_fits_several_gives_their_places():
    assert asked(TWICE, "order") == ([(("Launch", "Order"), 5, 11), (("Other", "Order"), 17, 19)], None)


def test_a_path_names_a_section_below_another():
    assert asked(TWICE, "Launch > Order") == ([(("Launch", "Order"), 5, 11)], "## Order\n\n1. ship\n\n### Detail\n\nd")
    assert asked(TWICE, "launch >  detail") == ([(("Launch", "Order", "Detail"), 9, 11)], "### Detail\n\nd")
    assert asked(TWICE, "Other > Detail") is None and asked(TWICE, "Launch / Order") is None
    assert asked("# A\n##  \nx\n", "A > ") is None
    assert asked("## a > b\nt\n", "a > b") == ([(("a > b",), 1, 2)], "## a > b\nt")


def test_a_name_copied_from_the_outline_with_its_marks_is_found():
    assert asked(TWICE, "## Links") == asked(TWICE, "Links")
    assert asked(TWICE, "# Launch > ## Order") is None and asked(TWICE, "## Launch > Order") == asked(TWICE, "Launch > Order")
    assert asked("## # of items\n## of items\n", "# of items") == ([(("# of items",), 1, 1)], "## # of items")
    assert asked(TWICE, "## Nope") is None and asked(TWICE, "## ") is None


def test_a_path_may_pass_through_titles_that_hold_its_sign():
    text = "# X\n## a > b\nx\n# Y\n## a > b\ny\n"
    assert asked(text, "X > a > b") == ([(("X", "a > b"), 2, 3)], "## a > b\nx")
    assert asked(text, "Y > a > b") == ([(("Y", "a > b"), 5, 6)], "## a > b\ny")
    assert len(asked(text, "a > b")[0]) == 2
    assert passages.section("# p > q\n## r\n", "p > q > r").places[0].first == 2
    assert passages.section("# p > q\n## r\n", "q > r") is None


def test_a_path_names_the_headings_above_in_their_order():
    text = "# A\n## B\n### C\nx\n"
    assert passages.section(text, "A > B > C").places[0].first == 3
    assert passages.section(text, "B > A > C") is None


def test_a_path_goes_on_from_each_heading_above_that_fits():
    text = "# a\n## b\n### a\n#### c\n"
    for name in ("a > b > c", "a > c", "b > a > c"):
        assert passages.section(text, name).places[0].first == 4, name


def titles_alike(length):
    """A heading of each level and then only the deepest, all with one title."""
    return filled("###### a\n", "".join(f"{'#' * level} a\n" for level in range(1, 6)), length)


def test_a_path_through_titles_alike_costs_few_steps():
    text = titles_alike(5000)
    assert len(run_within(lambda: passages.section(text, "a > a > a"), 9 * len(text)).places) > 500
    assert run_within(lambda: passages.section(text, "b > a > a > a > a > a"), 9 * len(text)) is None


def test_a_name_loses_its_closing_hashes_as_a_title_does():
    text = "## C#\nx\n## **F#**\ny\n## Order\n"
    assert [passages.section(text, name).places[0].first for name in ("C#", "F#", "Order ##")] == [1, 3, 5]
    assert passages.section("# A\n## C#\n", "A > C#").places[0].first == 2
    assert passages.section("# F#\n## C#\n", "F# > C#").places[0].first == 2


def test_lines_are_named_as_the_outline_gives_them():
    assert asked(TWICE, "L5-7") == ([(("Launch", "Order"), 5, 7)], "## Order\n\n1. ship")
    assert asked(TWICE, "L18-99") == ([(("Other", "Order"), 18, 19)], "\nx")
    assert [asked(TWICE, name) for name in ("L20-30", "L7-5", "L0-3", "Nope", "", "  ", "L3")] == [None] * 7
    assert asked("a\r\nb\r\n", "L1-2") == ([((), 1, 2)], "a\r\nb")


def test_a_title_that_looks_like_lines_is_found_where_the_note_has_no_such_lines():
    text = "# Review\n## L41-58\nx\n## L1-2\ny\n"
    assert asked(text, "L41-58") == ([(("Review", "L41-58"), 2, 3)], "## L41-58\nx")
    assert asked(text, "L1-2") == ([(("Review",), 1, 2)], "# Review\n## L41-58")


def test_an_accent_counts_the_same_however_it_is_written():
    one, two = "## Caf\u00e9_r\u00e9 x\n", "## Cafe\u0301_re\u0301 x\n"
    for text in (one, two):
        for name in ("Caf\u00e9_r\u00e9 x", "CAFE\u0301_RE\u0301 X"):
            assert passages.section(text, name), (text, name)


def test_headings_are_compared_without_case_emphasis_links_and_spaces():
    text = "## The **big**  [[Notes/Plan|plan]] of `cut_here` [v2](http://a.example/x_(y)) ~~old~~ _new_ ==here==\n"
    for name in ("the big plan of cut_here v2 old new here", "THE *big* plan of `cut_here`  v2 old new here"):
        assert passages.section(text, name).places[0].first == 1, name
    assert passages.section(text, "the big plan of cuthere v2 old new here") is None
    assert passages.section("## [[Plan]] and [[A#B]]\n", "plan and a#b").text
    assert passages.section("## 🚀\n## 𝔄𝔅\n## [x](y)\n", "🚀").places == (passages.Place(("🚀",), 1, 1),)
    assert passages.section("## 🚀\n## 𝔄𝔅\n## [x](y)\n", "x").text == "## [x](y)"


def test_importing_it_loads_no_other_part_of_erudition():
    asks = "import sys\nimport erudition.passages\nprint(*sorted(n for n in sys.modules if n.split('.')[0] == 'erudition'))"
    said = subprocess.run([sys.executable, "-c", asks], capture_output=True, check=True, stdin=subprocess.DEVNULL, text=True)
    assert said.stdout.split() == ["erudition", "erudition.passages"]


def lines_of(found):
    return [(one.first, one.last) for one in found]


def test_an_empty_text_and_front_matter_alone():
    assert passages.outline("") == passages.Outline(0, None, "", ())
    assert passages.outline("").as_text() == "" and passages.section("", "a") is None and passages.section("", "L1-1") is None
    made = passages.outline("---\na: 1\n---\n")
    assert made == passages.Outline(13, passages.Entry(0, "", 1, 3, 12), "---\na: 1\n---", ())
    assert passages.section("---\na: 1\n---\n", "a") is None


def test_a_code_block_that_is_never_closed():
    text = "# A\n```\n# b\n\nc"
    assert brief(passages.cut(text)) == [(("A",), 1, 5, text)]
    assert [one.title for one in passages.outline(text).sections] == ["A"]
    assert passages.section(text, "b") is None


def test_five_thousand_headings():
    text = "".join(f"# H{n}\n" for n in range(5000))
    found = passages.cut(text)
    assert len(found) == 5000 and found[-1] == (("H4999",), 5000, 5000, "# H4999")
    made = passages.outline(text)
    assert len(made.sections) == 5000
    shown = made.as_text().split("\n")
    assert shown[:2] == ["L1-1 # H0 (4)", "L2-2 # H1 (4)"] and len("\n".join(shown)) <= 4000
    assert shown[-1] == f"({5000 - len(shown) + 1:,} headings aren't shown)"
    assert passages.section(text, "h4999").places == (passages.Place(("H4999",), 5000, 5000),)


def test_a_line_of_a_megabyte():
    line = "x" * 1_000_000
    assert brief(passages.cut(line)) == [((), 1, 1, line)]
    assert passages.section(line, "L1-1").text == line
    assert passages.outline(line).as_text() == "x" * 600 + "\n… (the head is L1-1, 1,000,000 characters)"


def test_a_table_of_three_thousand_rows():
    text = "".join(f"| {n:04} | abcdefgh |\n" for n in range(3000))
    assert lines_of(passages.cut(text)) == [(first, first + 59) for first in range(1, 3000, 60)]


def test_letters_that_take_two_code_units_count_as_one():
    (only,) = passages.outline("# 𝔄𝔅\n\n𝔄\n").sections
    assert (only.title, only.chars) == ("𝔄𝔅", 7)
    assert lines_of(passages.cut("𝔄" * 1200)) == [(1, 1)] and len(passages.cut("𝔄𝔅 " * 500)) == 2


def test_the_head_of_a_windows_note_is_counted_as_it_stands():
    made = passages.outline("ab\r\ncd\r\nef\r\n\r\n# H\r\n")
    assert (made.head.chars, made.head_text) == (10, "ab\ncd\nef")


def test_windows_line_ends_in_the_outline():
    made = passages.outline("# A\r\none\r\n## B\r\n")
    assert [(one.level, one.title, one.first, one.last) for one in made.sections] == [(1, "A", 1, 3), (2, "B", 3, 3)]


def test_a_name_of_signs_alone_is_compared_as_written():
    assert passages.section("## **\n## ==\n", "**").places == (passages.Place(("**",), 1, 1),)


WORDS = ("launch", "order", "ship", "a", "the", "x_y", "100%", "π", "🚀", "𝔄𝔅", "#260", "a>b", "-", "|", "`", "`<!--`", "...", "[[", "](")
TITLES = ("Launch", "Order", "Order", "**Bold** one", "[[Plan|the plan]]", "[a link](http://a.example)", "🚀", "`code` here",
          "a > b", "Closed ##", "snake_case", "**", "`x` y", "5% left %%", "<!-- noted -->")


def sentence(rng, longest):
    return " ".join(rng.choice(WORDS) for _ in range(rng.randrange(1, longest)))


def block(rng, hidden):
    """The lines of one block of a made-up note. `hidden` gets the lines of it that look like headings in a comment."""
    kind = rng.choices(
        ["heading", "text", "list", "table", "code", "callout", "long", "comment", "empty", "underlined", "odd"],
        [18, 22, 14, 7, 9, 7, 4, 3, 10, 2, 4])[0]
    if kind == "heading":
        return [f"{'#' * rng.choice((1, 2, 2, 2, 3, 3, 4, 6))} {rng.choice(TITLES)}{rng.choice(('', '', f' {rng.randrange(9)}'))}"]
    if kind == "text":
        return [sentence(rng, rng.choice((8, 40, 120))) for _ in range(rng.choice((1, 1, 3, 30)))]
    if kind == "list":
        lines = []
        for n in range(rng.choice((2, 5, 25))):
            deep = " " * rng.choice((0, 0, 2, 4))
            lines.append(f"{deep}{rng.choice(('-', '*', f'{n + 1}.'))} {sentence(rng, rng.choice((10, 60)))}")
            if rng.random() < 0.2:
                lines += ["", f"{deep}   {sentence(rng, 20)}"]
        return lines
    if kind == "table":
        return [f"| {n} | {sentence(rng, 15)} |" for n in range(rng.choice((2, 8, 40)))]
    if kind == "code":
        fence = rng.choice(("```", "```", "~~~", "  ```"))
        other = "```" if "~" in fence else "~~~"
        inside = [rng.choice(("", "# not one", "<!--", "%%", "- x", other, sentence(rng, 30))) for _ in range(rng.choice((2, 10, 60)))]
        return [f"{fence}text", *inside, fence]
    if kind == "callout":
        body = [f"> {rng.choice(('', '- x ', '## no'))}{sentence(rng, 40)}" for _ in range(rng.choice((2, 20)))]
        if rng.random() < 0.4:
            fence = rng.choice(("```", "~~~"))
            body += [f"> {fence}", f"> {sentence(rng, 40)}", ">", "> # not one", *([f"> {fence}"] if rng.random() < 0.8 else [])]
        return ["> [!note] Keep", *body]
    if kind == "long":
        return [rng.choice(("", "- ", "## ")) + rng.choice((" ", "\t", "  ")).join(
            rng.choice((*WORDS[:8], "w" * rng.choice((3, 300, 2000)))) for _ in range(rng.choice((50, 600))))]
    if kind == "comment":
        opening, closing = rng.choice((("<!--", "-->"), ("%%", "%%")))
        inside = [f"## hidden {rng.randrange(99)}", sentence(rng, 10), f"# hidden {rng.randrange(99)}"]
        hidden.update(id(line) for line in inside if line.startswith("#"))
        return [opening, *inside, closing]
    if kind == "underlined":
        return [sentence(rng, 5), rng.choice(("===", "---"))]
    if kind == "odd":
        return [rng.choice(("#no", " ## indented", "####### seven", "##", "> # quoted", "---", "    ", "\t", "#`a` b"))]
    return [""] * rng.choice((1, 1, 2, 5))


def made_up(seed):
    """A note and the numbers, from 0, of its lines that look like headings and stand in a comment."""
    rng = random.Random(seed)
    lines, hidden = [], set()
    front = rng.random() < 0.4
    if front:
        lines += ["---", "type: plan", *rng.choice((["# a comment of YAML"], ["tags: [a, b]"])), rng.choice(("---", "..."))]
    for _ in range(rng.choice((0, 1, 5, 20, 60, 150))):
        lines += block(rng, hidden)
        if rng.random() < 0.6:
            lines.append("")
    if rng.random() < 0.05:
        lines += [rng.choice(("```", "<!-- never closed", "%% never closed")), "# after it", sentence(rng, 9)]
    if not front and lines[:1] == ["---"]:
        lines.insert(0, "")
    numbers = {i for i, line in enumerate(lines) if id(line) in hidden}
    end = rng.choice(("\n", "\r\n"))
    return end.join(lines) + rng.choice((end, "")), numbers


def repo_texts():
    root = Path(__file__).parent.parent
    listed = subprocess.run(["git", "ls-files", "-z", "*.md"], cwd=root, capture_output=True, check=True, stdin=subprocess.DEVNULL)
    return [(name, (root / name).read_bytes().decode("utf-8")) for name in listed.stdout.decode("utf-8").split("\0") if name]


def headings_of_lint(text, hidden):
    """Line, from 1, level and title of each heading that `lint` finds in the note. The title is the one in the text, since
    `lint` blanks the code in it."""
    note, lines = lint.parse_note("n.md", text.replace("\r\n", "\n"), len(text)), text.split("\n")
    return [(line + 1, level, lines[line].lstrip("#").strip().rstrip("#").rstrip()) for line, level, _ in note.headings if line not in hidden]


def paths(headings, count):
    """For each line, from 1, the titles of the headings above it."""
    at, open_ones, found = {line: (level, title) for line, level, title in headings}, [], [()]
    for line in range(1, count + 1):
        if line in at:
            open_ones = [one for one in open_ones if one[0] < at[line][0]] + [at[line]]
        found.append(tuple(title for _, title in open_ones))
    return found


def holds_the_passages(name, text, headings):
    """Check 1: every line that isn't empty, once and in order; its lines give its text; none is too long."""
    found = passages.cut(text)
    lines = text.split("\n")
    above = paths(headings, len(lines))
    end = 0
    for one in found:
        at = text.index(one.text, end)
        assert not text[end:at].strip(), (name, "a line is left out before", one.first)
        end = at + len(one.text)
        assert (one.first, one.last) == (text.count("\n", 0, at) + 1, text.count("\n", 0, end) + 1), name
        named = "\n".join(lines[one.first - 1:one.last]).removesuffix("\r")
        if max(len(lines[one.first - 1]), len(lines[one.last - 1])) > passages.LIMIT:
            assert one.text in named, (name, one.first)
        else:
            assert one.text == named, (name, one.first, one.last)
        assert len(one.text) <= passages.LIMIT or len(one.text.split()) == 1, (name, one.first, len(one.text))
        assert one.headings == above[one.first], (name, one.first)
    assert not text[end:].strip(), (name, "the end is left out")
    assert {line for line, _, _ in headings} <= {one.first for one in found}, name
    for one in found[:1] + found[-1:]:
        assert passages.section(text, f"L{one.first}-{one.last}").text == "\n".join(lines[one.first - 1:one.last]).removesuffix("\r")


def holds_the_outline(name, text, headings, asked_for):
    """Check 2: every section that the outline names comes by its name or by its lines, and is what the outline said."""
    made = passages.outline(text)
    lines = text.split("\n")
    assert [(one.first, one.level, one.title) for one in made.sections] == headings, name
    for one in [*made.sections, *([made.head] if made.head else [])]:
        held = "\n".join(lines[one.first - 1:one.last]).removesuffix("\r")
        assert len(held) == one.chars, (name, one.first)
        for line, begun in one.beginnings:
            assert one.first <= line <= one.last and lines[line - 1].strip().startswith(begun.removesuffix("…")), (name, line)
    for one in asked_for(made.sections):
        held = "\n".join(lines[one.first - 1:one.last]).removesuffix("\r")
        found = passages.section(text, one.title) if one.title else None
        if found is None or len(found.places) > 1:
            assert not one.title or found and found.text is None and one.first in [place.first for place in found.places], (name, one.title)
            found = passages.section(text, f"L{one.first}-{one.last}")
        assert (found.places[0].first, found.places[0].last, found.text) == (one.first, one.last, held), (name, one.title)


def within_the_limits(name, text):
    """Check 3: how much of a long text its outline is, or None for a short one."""
    if len(text) <= 6000:
        return None
    shown = passages.outline(text).as_text()
    assert len(shown) <= min(passages.OUTLINE_LIMIT, len(text) // 3), (name, len(shown))
    return len(shown) / len(text)


def check(texts_and_hidden, asked_for):
    shares = []
    for name, text, hidden in texts_and_hidden:
        headings = headings_of_lint(text, hidden)
        holds_the_passages(name, text, headings)
        holds_the_outline(name, text, headings, asked_for)
        if (share := within_the_limits(name, text)) is not None:
            shares.append(share)
    return shares


def test_made_up_notes_are_cut_outlined_and_asked_for(record_property):
    rng = random.Random(1)
    shares = check(((seed, *made_up(seed)) for seed in range(SEEDS)),
                   lambda sections: rng.sample(sections, min(len(sections), 12)))
    record_property("median share", f"{statistics.median(shares):.3f} of {len(shares)} long notes of {SEEDS}")
    assert len(shares) > SEEDS // 5
    print(f"made up: {SEEDS} notes, {len(shares)} over 6,000 characters, median share {statistics.median(shares):.3f}")


@pytest.mark.texts
def test_the_texts_of_this_repo_are_cut_outlined_and_asked_for(record_property):
    found = repo_texts()
    assert len(found) > 100
    everything = "PASSAGES_SEEDS" in os.environ
    shares = check(((name, text, set()) for name, text in found),
                   lambda sections: sections if everything else sections[:2] + sections[-1:])
    record_property("median share", f"{statistics.median(shares):.3f} of {len(shares)} long texts of {len(found)}")
    print(f"repo: {len(found)} texts, {len(shares)} over 6,000 characters, median share {statistics.median(shares):.3f}")


def nested_lists():
    lines, length = [], 0
    while length < 1_000_000:
        lines.append(f"{' ' * len(lines)}- x")
        length += len(lines[-1]) + 1
    return "\n".join(lines)


HARD = {
    "one line of words": lambda: filled("word "),
    "one line of one word": lambda: "x" * 1_000_000,
    "headings only": lambda: filled("# a\n"),
    "one long heading": lambda: "# " + filled("[]( [[ *_ ` <!-- "),
    "a table": lambda: filled("| a | b |\n"),
    "nested lists": nested_lists,
    "a flat list": lambda: filled("- \n"),
    "short lines": lambda: filled("a\n"),
    "unclosed code": lambda: filled("x\n\ny\n", "```\n"),
    "brackets on one line": lambda: filled("[[ ]( [ ( "),
    "brackets on many lines": lambda: filled("[\n"),
    "unclosed comments": lambda: filled("<!--\n"),
    "unclosed front matter": lambda: filled("a: 1\n", "---\n"),
    "blank lines": lambda: "a\n" + "\n" * 1_000_000 + "b",
    "empty quotes": lambda: filled(">\n"),
    "headings of a sign": lambda: filled("# _\n"),
}


@pytest.mark.speed
@pytest.mark.parametrize("kind", HARD)
def test_a_megabyte_of_a_hard_kind_takes_a_second_at_most(kind, within):
    text = HARD[kind]()
    last = text.rstrip("\n").count("\n") + 1
    found = within.passes(lambda: passages.cut(text), A_SECOND, "cut")
    shown = within.passes(lambda: passages.outline(text).as_text(), A_SECOND, "outline")
    named = within.passes(lambda: passages.section(text, "a"), A_SECOND, "section by name")
    within.passes(lambda: passages.section(text, f"L{last}-{last}"), A_SECOND, "section by lines")
    assert found[0].first == 1 and found[-1].last == last
    assert 0 < len(shown) <= passages.OUTLINE_LIMIT
    assert (len(named.places) == last) if kind == "headings only" else named is None


@pytest.mark.speed
@pytest.mark.parametrize("path", ["a > a", "b > a > a > a", "b > a > a > a > a > a"])
def test_a_path_in_a_megabyte_of_titles_alike_takes_a_second_at_most(path, within):
    text = titles_alike(1_000_000)
    found = within.passes(lambda: passages.section(text, path), A_SECOND, "section by path")
    assert found is None if path.startswith("b") else len(found.places) > 100_000
