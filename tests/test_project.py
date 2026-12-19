"""The project document (`/api/project`, v17 ticket 08) on fixture vaults:
`ui_world`'s vault with project notes written per test. `live` stands for
what the page knows beside the vault (the listed threads); nothing here
asks T3 Code or a program."""

from __future__ import annotations

from pathlib import Path

import pytest

import ui_world
from erudition import access, home, project
from erudition.access import load_lock

NOW = ui_world.NOW
SHOP = "01-Projects/Shop/Shop.md"


@pytest.fixture
def vault(tmp_path, monkeypatch):
    return ui_world.build(tmp_path, monkeypatch)


def note(vault: Path, rel: str, text: str) -> None:
    ui_world.write(vault, rel, text)


def doc(vault: Path, rel: str = SHOP, view: access.AccountView | None = None, live: home.Live | None = None,
        page: int = 0) -> dict:
    return project.document(ui_world.config(), rel, view, NOW, live or home.Live(), page)


def acme(vault: Path) -> access.AccountView:
    lock = load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return access.AccountView("acme", lock, vault)


FULL = """\
---
type: project
status: building
blocked:
---

# Shop

## Why
People order cakes online.
Each lost order costs a day.

The rest of why.

## State
The order form is live.

Prices come next.

## Objectives
### Now
- [ ] Retry a failed card payment twice
- [x] Queue failed payments ✅ 2026-03-09

## Decisions
- 2026-03-01: One form for all orders. Why: simpler than two. Beat: a form per cake.
- 2026-03-05: Prices in one table. Why: one place to change them.
- Keep the oven page
- 2026-03-08: Email the baker, not the customer. Why: the baker knows them. Beat: an automatic email.
- 2026-03-02: Retry twice. Beat: retry until midnight.

## Links
- [[Oven]]
"""


def test_the_facts_of_a_project(vault):
    note(vault, SHOP, FULL)
    found = doc(vault)
    assert (found["name"], found["title"], found["letter"], found["path"]) == ("Shop", "Shop", "S", SHOP)
    assert found["why"] == {"text": "People order cakes online. Each lost order costs a day.", "more": True}
    assert found["state"]["text"] == "The order form is live." and found["state"]["more"] is True
    assert found["decisions"]["total"] == 5
    assert found["decisions"]["items"] == [
        {"date": "2026-03-08", "decision": "Email the baker, not the customer.", "why": "the baker knows them.",
         "beat": "an automatic email.", "line": "2026-03-08: Email the baker, not the customer. Why: the baker knows them. "
                                                "Beat: an automatic email."},
        {"date": "2026-03-05", "decision": "Prices in one table.", "why": "one place to change them.", "beat": None,
         "line": "2026-03-05: Prices in one table. Why: one place to change them."},
        {"date": "2026-03-02", "decision": "Retry twice.", "why": None, "beat": "retry until midnight.",
         "line": "2026-03-02: Retry twice. Beat: retry until midnight."},
    ]


def test_a_decision_line_that_does_not_parse_is_given_whole_after_the_dated_ones(vault):
    note(vault, SHOP, FULL)
    every = doc(vault)["decisions"]["all"]
    assert every[-1] == {"date": None, "decision": None, "why": None, "beat": None, "line": "Keep the oven page"}
    assert [item["date"] for item in every] == ["2026-03-08", "2026-03-05", "2026-03-02", "2026-03-01", None]


def test_a_note_without_its_sections_gives_each_part_as_absent(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n# Shop\n")
    found = doc(vault)
    assert [found[part] for part in ("why", "state", "decisions", "objectives")] == [None, None, None, None]


def test_a_note_that_is_not_a_project_is_refused_with_its_reason(vault):
    note(vault, "01-Projects/Shop/Oven.md", "---\ntype: note\n---\n\n# Oven\n")
    with pytest.raises(project.NotAProject, match="its type is note"):
        doc(vault, "01-Projects/Shop/Oven.md")


def test_sixty_decisions_give_the_newest_three_and_sixty(vault):
    lines = "".join(f"- 2026-01-{day:02}: Decision {n}. Why: reason {n}.\n" for n, day in
                    ((n, n % 28 + 1) for n in range(60)))
    note(vault, SHOP, f"---\ntype: project\n---\n\n## Decisions\n{lines}")
    decisions = doc(vault)["decisions"]
    assert decisions["total"] == 60 and len(decisions["all"]) == 60
    assert [item["date"] for item in decisions["items"]] == ["2026-01-28", "2026-01-28", "2026-01-27"]


def test_decisions_spilled_to_a_note_beside_it_are_read_as_its_own(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n## Decisions\nSpilled to [[Shop-Decisions]].\n")
    note(vault, "01-Projects/Shop/Shop-Decisions.md", "# Shop decisions\n\nPart of [[Shop]].\n\n"
         "- 2026-03-01: One form. Why: simpler.\n- 2026-03-04: Two ovens. Beat: one oven.\n")
    assert [item["decision"] for item in doc(vault)["decisions"]["all"]] == ["Two ovens.", "One form."]


def row(title: str, rel: str | None = SHOP, state: str = "working", thread: str = "t-1") -> dict:
    """A row of `/api/active` as `threadpage.Threads.active` gives it, cut
    to what the project reads."""
    return {"thread": thread, "title": title, "state": state, "link": None,
            "project": {"letter": "S", "name": "Shop", "path": rel} if rel else None}


GOALS = """\
---
type: project
---

## Objectives
### Now
- [x] Record why a payment failed ✅ 2026-03-02
- [ ] Retry a failed card payment twice
- [x] Queue failed payments ✅ 2026-03-09
- [ ] Email the baker
### Later
- [ ] Ship cakes
- [x] An old one
"""


def test_objectives_open_first_then_done_newest_first(vault):
    note(vault, SHOP, GOALS)
    goals = doc(vault)["objectives"]
    assert [(item["text"], item["section"], item["done_on"]) for item in goals["items"]] == [
        ("Retry a failed card payment twice", "Now", None), ("Email the baker", "Now", None), ("Ship cakes", "Later", None),
        ("Queue failed payments", "Now", "2026-03-09"), ("Record why a payment failed", "Now", "2026-03-02"),
        ("An old one", "Later", None)]
    assert (goals["done"], goals["total"], goals["writable"]) == (3, 6, True)


@pytest.mark.parametrize("title, matched", [
    ("Retry  a FAILED card payment twice, then stop", True),
    ("Retry a failed card payment", False),
    ("Retry a failed\tcard payment twice", True),
])
def test_an_objective_is_in_a_thread_when_a_title_holds_its_whole_text(vault, title, matched):
    note(vault, SHOP, GOALS)
    live = home.Live(rows=[row(title), row("Retry a failed card payment twice", rel="01-Projects/Garden/Garden.md")])
    items = {item["text"]: item["in_thread"] for item in doc(vault, live=live)["objectives"]["items"]}
    assert items["Retry a failed card payment twice"] is matched
    assert not any(state for text, state in items.items() if text != "Retry a failed card payment twice")


def test_an_objective_under_twelve_characters_is_never_in_a_thread(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n## Objectives\n- [ ] Ship a cake\n- [ ] Ship a cakes\n")
    live = home.Live(rows=[row("Ship a cakes today")])
    assert {item["text"]: item["in_thread"] for item in doc(vault, live=live)["objectives"]["items"]} == {
        "Ship a cake": False, "Ship a cakes": True}


def test_its_threads_are_the_listed_rows_whose_project_it_is(vault):
    note(vault, SHOP, GOALS)
    rows = [row("One", thread="t-1"), row("Two", rel="01-Projects/Garden/Garden.md", thread="t-2"),
            row("Three", rel=None, thread="t-3"), row("Four", state="idle", thread="t-4")]
    assert [item["thread"] for item in doc(vault, live=home.Live(rows=rows))["threads"]] == ["t-1", "t-4"]


BAKERY = "01-Projects/Bakery/Bakery.md"


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_its_waiting_items_in_home_order_with_the_total(vault, viewer):
    """`ui_world`'s Bakery is blocked and has a draft; another project's
    draft and question stay out."""
    rows = [row("Price list", rel=BAKERY, state="waiting", thread="t-1"),
            row("Beds", rel="01-Projects/Garden/Garden.md", state="waiting", thread="t-2")]
    live = home.Live(rows=rows, questions={"t-1": "Which prices?", "t-2": "Which beds?"})
    waiting = doc(vault, BAKERY, view=None if viewer == "personal" else acme(vault), live=live)["waiting"]
    assert [(item["kind"], item["title"]) for item in waiting["items"]] == [
        ("question", "Price list is waiting on your answer"), ("blocked", "Bakery is blocked"),
        ("draft", "Planned the holiday menu")]
    assert waiting["items"][0]["question"] == "Which prices?" and waiting["total"] == 3


ACTIVE = """\
---
type: project
---

## Objectives
- [x] Record why a payment failed ✅ 2026-03-02
- [x] Queue failed payments ✅ 2026-03-09

## Decisions
- 2026-03-09: Retry twice.
- 2026-03-02: One form.
- 2026-03-05: Prices in one table.
- Undated, never in the activity.
"""


def test_activity_merges_its_three_sources_newest_first(vault):
    """Within a day the timed Log lines lead; then the untimed ones as Home
    lists them, the ticks and the decisions, each in its note's order. The
    tick named by a Log line of its day is that line."""
    note(vault, SHOP, ACTIVE)
    ui_world.daily(vault, "2026-03-09", "- [[Shop]] 09:10 Started the day (manual)\n"
                   "- [[Shop]] Ticked QUEUE FAILED payments → done (manual)\n"
                   "- [[Garden]] 15:00 Not this project (manual)\n- [[Shop]] 14:22 Edited the retry → ok (manual)\n")
    ui_world.daily(vault, "2026-03-02", "- [[Shop]] Untimed line (manual)\n")
    activity = doc(vault)["activity"]
    assert [(item["kind"], item["at"], item["text"]) for item in activity["items"]] == [
        ("log", "2026-03-09T14:22", "Edited the retry"),
        ("log", "2026-03-09T09:10", "Started the day"),
        ("log", "2026-03-09", "Ticked QUEUE FAILED payments"),
        ("decision", "2026-03-09", "Retry twice."),
        ("decision", "2026-03-05", "Prices in one table."),
        ("log", "2026-03-02", "Untimed line"),
        ("tick", "2026-03-02", "Record why a payment failed"),
        ("decision", "2026-03-02", "One form."),
    ]
    assert activity["items"][0]["outcome"] == "ok" and activity["total"] == 8


def test_a_tick_whose_day_has_a_log_line_naming_it_appears_once(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n## Objectives\n- [x] Queue failed payments ✅ 2026-03-09\n")
    ui_world.daily(vault, "2026-03-09", "- [[Shop]] Ticked queue  failed payments → done (manual)\n")
    ui_world.daily(vault, "2026-03-08", "- [[Shop]] Queue failed payments, planned (manual)\n")
    assert [item["kind"] for item in doc(vault)["activity"]["items"]] == ["log", "log"]


def test_activity_gives_twenty_and_the_total_and_the_rest_by_page(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n# Shop\n")
    for day in range(1, 26):
        ui_world.daily(vault, f"2026-02-{day:02}", f"- [[Shop]] Day {day} (manual)\n")
    pages = [doc(vault, page=n)["activity"] for n in (0, 1, 2)]
    assert [[item["text"] for item in page["items"]] for page in pages] == [
        [f"Day {day}" for day in range(25, 5, -1)], [f"Day {day}" for day in range(5, 0, -1)], []]
    assert {page["total"] for page in pages} == {25} and [page["page"] for page in pages] == [0, 1, 2]
