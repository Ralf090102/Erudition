"""The project document (`/api/project`, v17 ticket 08) on fixture vaults:
`ui_world`'s vault with project notes written per test. `live` stands for
what the page knows beside the vault (the listed threads); nothing here
asks T3 Code or a program."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

import pytest

import ui_world
from page_world import git
from test_ui_server import start  # noqa: F401  (fixture)
from erudition import access, home, objectives, project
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


def decided(vault: Path, rel: str = SHOP, view: access.AccountView | None = None) -> list[dict]:
    """All of its decisions, as `/api/decisions` gives them."""
    return project.decisions(ui_world.config(), rel, view)["items"]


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
The order form is live at `/order` (`erudition-shop` on PyPI).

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
    assert found["state"]["text"] == "The order form is live at `/order` (`erudition-shop` on PyPI)." and found["state"]["more"] is True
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
    every = decided(vault)
    assert every[-1] == {"date": None, "decision": None, "why": None, "beat": None, "line": "Keep the oven page"}
    assert [item["date"] for item in every] == ["2026-03-08", "2026-03-05", "2026-03-02", "2026-03-01", None]


def test_a_note_without_its_sections_gives_each_part_as_absent(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n# Shop\n")
    found = doc(vault)
    assert [found[part] for part in ("why", "state", "decisions", "objectives")] == [None, None, None, None]
    assert decided(vault) == []


def test_a_note_that_is_not_a_project_is_refused_with_its_reason(vault):
    note(vault, "01-Projects/Shop/Oven.md", "---\ntype: note\n---\n\n# Oven\n")
    with pytest.raises(project.NotAProject, match="its type is note"):
        doc(vault, "01-Projects/Shop/Oven.md")


def eighty_decisions(vault: Path, rel: str = SHOP) -> None:
    """Each as long as a real one: about 400 characters."""
    lines = "".join(f"- 2026-01-{n % 28 + 1:02}: Decision {n}. Why: {'a reason that is told at length ' * 8}. Beat: {'another way ' * 8}.\n"
                    for n in range(80))
    note(vault, rel, f"---\ntype: project\n---\n\n## Decisions\n{lines}")


def test_eighty_decisions_give_the_newest_three_and_their_number(vault):
    """The others are asked for on their own; the activity has them all."""
    eighty_decisions(vault)
    found = doc(vault)
    assert {key for key in found["decisions"]} == {"items", "total", "stamp"} and found["decisions"]["total"] == 80
    assert [item["date"] for item in found["decisions"]["items"]] == ["2026-01-28", "2026-01-28", "2026-01-27"]
    assert len(json.dumps(found["decisions"], ensure_ascii=False).encode()) < 6_000
    assert found["activity"]["total"] == 80
    every = decided(vault)
    assert every[:3] == found["decisions"]["items"]
    assert sorted(item["decision"] for item in every) == sorted(f"Decision {n}." for n in range(80))


def test_decisions_spilled_to_a_note_beside_it_are_read_as_its_own(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n## Decisions\nSpilled to [[Shop-Decisions]].\n")
    note(vault, "01-Projects/Shop/Shop-Decisions.md", "---\ntags:\n- shop\n---\n# Shop decisions\n\nPart of [[Shop]].\n\n"
         "- 2026-03-01: One form. Why: simpler.\n- 2026-03-04: Two ovens. Beat: one oven.\n")
    assert [item["decision"] for item in decided(vault)] == ["Two ovens.", "One form."]


def test_an_old_decision_that_is_reworded_changes_the_document(vault):
    """It isn't among those the document brings, nor on the activity's first
    page: an open page, which has them all, learns from it that they changed."""
    eighty_decisions(vault)
    before = doc(vault)
    assert doc(vault) == before
    text = (vault / SHOP).read_text(encoding="utf-8")
    note(vault, SHOP, text.replace("Decision 0. Why: a reason", "Decision 0. Why: another reason"))
    after = doc(vault)
    assert after["decisions"]["items"] == before["decisions"]["items"] and after["decisions"]["stamp"] != before["decisions"]["stamp"]
    assert after["activity"] == before["activity"]
    note(vault, SHOP, text.replace("Decision 0. Why", "Decision nought. Why"))
    later = doc(vault)
    assert later["activity"]["items"] == before["activity"]["items"] and later["activity"]["stamp"] != before["activity"]["stamp"]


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


ODD_LINES = ["- [ ] Retry a failed card payment twice", "- [x] Queue failed payments \u2705 2026-03-09", "* [X] A star \u2705 2026-03-01 ^star  ",
             "- [ ] Water daily \u27052026-01-01 \U0001f4c5 2027-01-01 ^water", "- [ ] ", "  - [ ] Bake \U0001f370 for ten", "\t- [ ] - [ ] twice"]


def test_an_objective_is_told_once_and_a_tick_can_still_name_its_line(vault):
    """`before` and `after` are what its line holds around its text. Only a
    line with a stamp in the middle of its text is given whole beside it."""
    note(vault, SHOP, "---\ntype: project\n---\n\n## Objectives\n### Now\n" + "\n".join(ODD_LINES) + "\n### Later\n")
    goals = doc(vault)["objectives"]
    lines = {item["text"]: item.get("line") or item["before"] + item["text"] + item["after"] for item in goals["items"]}
    assert sorted(lines.values()) == sorted(ODD_LINES)
    assert [text for item in goals["items"] if "line" in item for text in [item["text"]]] == ["Water daily \U0001f4c5 2027-01-01"]
    told = json.dumps(goals, ensure_ascii=False)
    assert all(told.count(text) == 1 for text in ("Retry a failed card payment twice", "Queue failed payments", "A star", "Bake"))
    assert goals["sections"] == ["Now", "Later"]
    for text in ("Retry a failed card payment twice", "Water daily \U0001f4c5 2027-01-01", "Bake \U0001f370 for ten"):
        said = objectives.change(ui_world.config(), SHOP, {"do": "tick", "line": lines[text]}, today=NOW.date())
        assert said["state"] == "done", (text, said)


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


def test_its_links_are_the_notes_linked_from_or_to_it_with_one_step_further_as_points(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n## Links\n- [[Oven]]\n- [rules](../../Memory/oven-rules.md)\n"
         "- [[Cafe]]\n- [[Nowhere]]\n- [the site](https://example.com/shop)\n")
    note(vault, "01-Projects/Shop/Oven.md", "# Oven\n\nSee [[Shop]], [[Recipes]] and [[Cafe]].\n")
    note(vault, "01-Projects/Cafe/Cafe.md", "---\ntype: project\n---\n\n# Cafe\n")
    note(vault, "03-Resources/Recipes.md", "# Recipes\n\nCakes.\n")
    note(vault, "Memory/oven-rules.md", "---\nname: Oven rules\n---\n\n# Oven rules\n\nHot.\n")
    ui_world.daily(vault, "2026-03-09", "- [[Shop]] Baked (manual)\n")
    links = doc(vault)["links"]
    assert [(node["title"], node["kind"], node["path"], node["links"]) for node in links["nodes"]] == [
        ("Oven", "note", "01-Projects/Shop/Oven.md", 3),
        ("Cafe", "project", "01-Projects/Cafe/Cafe.md", 2),
        ("2026-03-09", "daily", "Daily/2026-03-09.md", 1),
        ("Oven rules", "memory", "Memory/oven-rules.md", 1),
    ]
    assert links["edges"] == [["01-Projects/Cafe/Cafe.md", "01-Projects/Shop/Oven.md"]]
    assert links["points"] == [{"of": ["01-Projects/Shop/Oven.md"]}]
    assert (links["total"], links["more"]) == (4, 0)


def test_fifty_five_linked_notes_give_the_forty_with_most_links_and_fifteen_more(vault):
    note(vault, SHOP, "---\ntype: project\n---\n\n## Links\n" + "".join(f"- [[Note {n:02}]]\n" for n in range(55)))
    for n in range(55):
        far = "".join(f" [[Far {n:02}-{k}]]" for k in range(n % 4))
        note(vault, f"03-Resources/Note {n:02}.md", f"# Note {n:02}\n\nOne of many.{far}\n")
    for n in range(55):
        for k in range(n % 4):
            note(vault, f"03-Resources/Far/Far {n:02}-{k}.md", f"# Far {n:02}-{k}\n")
    links = doc(vault)["links"]
    assert (len(links["nodes"]), links["more"], links["total"]) == (40, 15, 55)
    assert [node["links"] for node in links["nodes"]] == [4] * 13 + [3] * 14 + [2] * 13
    assert links["nodes"][0]["title"] == "Note 03" and len(links["points"]) == 13 * 3 + 14 * 2 + 13


def test_the_counts_for_the_header_band(vault):
    note(vault, SHOP, ACTIVE + "\n## Links\n")
    ui_world.daily(vault, "2026-03-09", "- [[Shop]] 09:10 Started the day (manual)\n")
    live = home.Live(rows=[row("One", state="waiting", thread="t-1"), row("Two", thread="t-2")])
    assert doc(vault, live=live)["counts"] == {"objectives_done": 2, "objectives_total": 2, "waiting": 1, "threads": 2,
                                                "last_touched": "2026-03-09T09:10"}
    note(vault, "01-Projects/Empty/Empty.md", "---\ntype: project\n---\n")
    assert doc(vault, "01-Projects/Empty/Empty.md")["counts"] == {"objectives_done": 0, "objectives_total": 0, "waiting": 0, "threads": 0,
                                    "last_touched": None}


SECRET = "05-Self/Secret.md"
WORK = """\
---
type: project
---

# Bakery

## Why
Cakes.

## Objectives
- [x] Order form ✅ 2026-03-10

## Decisions
Spilled to [[Bakery-Decisions]].

## Links
- [[Secret]]
- [[Oven]]
"""


def plant_secret(vault: Path) -> None:
    """A personal note linked from and to acme's project, a spilled
    decision acme may not read, and a note one step further that only the
    personal note links to. No Daily links to it."""
    for daily in (vault / "Daily").glob("*.md"):
        daily.unlink()
    note(vault, BAKERY, WORK)
    note(vault, "01-Projects/Bakery/Oven.md", "# Oven\n\nSee [[Bakery]].\n")
    note(vault, SECRET, "# Secret\n\nSee [[Bakery]] and [[Diary]].\n")
    note(vault, "05-Self/Diary.md", "# Diary\n")
    note(vault, "05-Self/Other.md", "# Other\n\nSee [[Bakery]].\n")
    note(vault, "01-Projects/Bakery/Bakery-Decisions.md", "- 2026-03-04: Two ovens. Why: speed.\n")


def test_the_personal_account_and_an_account_get_the_same_shape(vault):
    plant_secret(vault)
    mine, theirs = doc(vault, BAKERY), doc(vault, BAKERY, view=acme(vault))

    def shape(value: object) -> object:
        if isinstance(value, dict):
            return {key: shape(kept) for key, kept in value.items()}
        return type(value).__name__ if not isinstance(value, list) else "list"

    assert shape(mine) == shape(theirs)
    assert [node["path"] for node in mine["links"]["nodes"]] == [SECRET, "01-Projects/Bakery/Bakery-Decisions.md", "05-Self/Other.md", "01-Projects/Bakery/Oven.md"]
    assert mine["links"]["points"] == [{"of": [SECRET]}]


def test_a_note_an_account_may_not_read_leaves_no_trace(vault, monkeypatch):
    """Bakery is acme's; the personal notes beside it are not, nor is a
    spill note acme's zone doesn't hold."""
    plant_secret(vault)
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'notes = ["01-Projects/Bakery"]', 'notes = ["01-Projects/Bakery/Bakery.md", "01-Projects/Bakery/Oven.md"]'),
        encoding="utf-8")
    ui_world.write_lock(vault, ui_world.load_manifest(vault).access)
    found = doc(vault, BAKERY, view=acme(vault))
    assert found["links"] == {"nodes": [{"path": "01-Projects/Bakery/Oven.md", "title": "Oven", "kind": "note", "links": 1}],
                              "edges": [], "points": [], "total": 1, "more": 0}
    assert found["decisions"]["total"] == 0 and [item["kind"] for item in found["activity"]["items"]] == ["tick"]
    assert decided(vault, BAKERY, acme(vault)) == [] and len(decided(vault, BAKERY)) == 1
    assert "Secret" not in str(found) and "05-Self" not in str(found) and "Two ovens" not in str(found)


def commit(vault: Path, when: str) -> None:
    os.environ["GIT_COMMITTER_DATE"] = os.environ["GIT_AUTHOR_DATE"] = when
    try:
        git(vault, "add", "-A")
        git(vault, "commit", "-qm", "notes")
    finally:
        del os.environ["GIT_COMMITTER_DATE"], os.environ["GIT_AUTHOR_DATE"]


def test_state_gives_the_day_its_lines_last_changed(vault):
    """By git: a later change elsewhere in the note isn't one to State, a
    change not yet committed is the file's own time, and committing it
    gives the commit's."""
    note(vault, SHOP, FULL)
    assert doc(vault)["state"]["changed"] is None
    git(vault, "init", "-q", "-b", "main")
    commit(vault, "2026-03-02T10:00:00+00:00")
    note(vault, SHOP, FULL.replace("People order", "Everyone orders"))
    commit(vault, "2026-03-06T10:00:00+00:00")
    assert doc(vault)["state"]["changed"] == "2026-03-02"
    note(vault, SHOP, FULL.replace("Prices come next.", "Prices are in."))
    stamp = dt.datetime(2026, 3, 9, 12, tzinfo=dt.timezone.utc).timestamp()
    os.utime(vault / SHOP, (stamp, stamp))
    assert doc(vault)["state"]["changed"] == "2026-03-09"
    commit(vault, "2026-03-11T10:00:00+00:00")
    assert doc(vault)["state"]["changed"] == "2026-03-11"


def test_the_route_answers_a_project_the_account_may_read_and_nothing_else(start, vault, tmp_path, monkeypatch):  # noqa: F811
    """As acme: a personal project's path is answered as one that doesn't
    exist, byte for byte; a note of its own that isn't a project is
    refused with the reason."""
    note(vault, "01-Projects/Diary/Diary.md", "---\ntype: project\n---\n\n# Diary\n\n## Why\nPERSONAL-why-7f3a\n")
    note(vault, "01-Projects/Bakery/Oven.md", "---\ntype: note\n---\n\n# Oven\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home/.claude-acme"))
    server = start().login()
    answers = {path: server.ask("POST", "/api/project", {"path": path})[:2]
               for path in ("01-Projects/Diary/Diary.md", "01-Projects/Nope/Nope.md", BAKERY, "01-Projects/Bakery/Oven.md")}
    assert answers["01-Projects/Diary/Diary.md"] == answers["01-Projects/Nope/Nope.md"]
    assert answers["01-Projects/Nope/Nope.md"][0] == 404
    status, text = answers[BAKERY]
    assert status == 200 and json.loads(text)["name"] == "Bakery"
    assert answers["01-Projects/Bakery/Oven.md"] == (400, json.dumps(
        {"error": "01-Projects/Bakery/Oven.md isn't a project note: its type is note."}))
    for page in ("1", -1, True, 1.5):
        assert server.ask("POST", "/api/project", {"path": BAKERY, "page": page})[0] == 400
    status, text = server.ask("POST", "/api/project", {"path": BAKERY, "page": 1})[:2]
    assert status == 200 and json.loads(text)["activity"]["page"] == 1


def test_all_decisions_are_given_under_the_projects_own_access(start, vault, tmp_path, monkeypatch):  # noqa: F811
    """As acme: all eighty of its own project; a personal project is
    answered as one that doesn't exist, and a note that is no project as
    the project's route answers it."""
    eighty_decisions(vault, BAKERY)
    eighty_decisions(vault, "01-Projects/Diary/Diary.md")
    note(vault, "01-Projects/Bakery/Oven.md", "---\ntype: note\n---\n\n# Oven\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home/.claude-acme"))
    server = start().login()

    def ask(route: str, body: object) -> tuple[int, dict]:
        status, text, _ = server.ask("POST", route, body)
        return status, json.loads(text)

    status, given = ask("/api/decisions", {"path": BAKERY})
    assert (status, list(given), len(given["items"])) == (200, ["items"], 80)
    newest = ask("/api/project", {"path": BAKERY})[1]["decisions"]
    assert (newest["items"], newest["total"]) == (given["items"][:3], 80)
    for path in ("01-Projects/Diary/Diary.md", "01-Projects/Nope/Nope.md", "01-Projects/Bakery/Oven.md"):
        assert ask("/api/decisions", {"path": path}) == ask("/api/project", {"path": path})
    assert ask("/api/decisions", {"path": "01-Projects/Diary/Diary.md"})[0] == 404
    for body in ({}, {"path": 3}, {"path": ""}):
        assert ask("/api/decisions", body)[0] == 400


SHAPE = Path(__file__).parents[1] / "specs/v17/evidence/project-data.md"
EXAMPLE = re.compile(r"(<!-- example: (?P<name>[a-z ,']+) -->\n```json\n)(?P<body>(?:(?!```).)*?)(\n?```)", re.DOTALL)


def shape_examples() -> dict[str, object]:
    """Each example of the shape file, cut from the page fixtures."""
    visits = {viewer: json.loads((Path(__file__).parent / f"fixtures/page/{viewer}.json").read_text(encoding="utf-8"))
              for viewer in ("personal", "acme")}

    def answer(viewer: str, **request: object) -> dict:
        return next(step["answer"] for step in visits[viewer]
                    if step["route"] == "POST /api/project" and step["request"] == request)

    return {
        "a project": answer("personal", path=BAKERY),
        "the same project for acme, its links": answer("acme", path=BAKERY)["links"],
        "a note that isn't a project": answer("acme", path="01-Projects/Bakery/Oven.md"),
        "a note that isn't there or can't be read": answer("acme", path="01-Projects/Garden/Garden.md"),
    }


@pytest.mark.texts
def test_each_example_in_the_shape_file_comes_from_the_fixtures():
    """`PAGE_FIXTURES=write` writes them in, after the fixtures."""
    text = SHAPE.read_text(encoding="utf-8")
    made = {name: json.dumps(value, indent=1, ensure_ascii=False) for name, value in shape_examples().items()}
    if os.environ.get("PAGE_FIXTURES") == "write":
        SHAPE.write_text(EXAMPLE.sub(lambda m: m[1] + made[m["name"]] + "\n```", text), encoding="utf-8", newline="\n")
        return
    assert {m["name"]: m["body"].removesuffix("\n") for m in EXAMPLE.finditer(text)} == made


def test_an_index_error_while_links_are_read_is_that_error_not_a_generator_fault(vault, monkeypatch):
    """Only opening the index falls back to a scan; an error once it is in
    use reaches the caller as itself."""
    import sqlite3
    note(vault, SHOP, "---\ntype: project\n---\n\n## Links\n- [[Oven]]\n")

    def broken(self, rel):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(project._Links, "neighbours", broken)
    with pytest.raises(sqlite3.OperationalError):
        doc(vault)


def test_a_short_objective_is_not_taken_for_a_log_line_that_holds_it(vault):
    """The same 12 characters as `in_thread`: "Ship" ticked on a day whose
    Log says "shipping" is still its own line."""
    note(vault, SHOP, "---\ntype: project\n---\n\n## Objectives\n- [x] Ship ✅ 2026-03-09\n")
    ui_world.daily(vault, "2026-03-09", "- [[Shop]] Started shipping (manual)\n")
    assert [item["kind"] for item in doc(vault)["activity"]["items"]] == ["log", "tick"]


def test_state_of_a_note_git_doesnt_track_yet_is_the_files_time(vault):
    git(vault, "init", "-q", "-b", "main")
    note(vault, SHOP, FULL)
    stamp = dt.datetime(2026, 3, 9, 12, tzinfo=dt.timezone.utc).timestamp()
    os.utime(vault / SHOP, (stamp, stamp))
    assert doc(vault)["state"]["changed"] == "2026-03-09"


def test_state_is_given_when_another_request_empties_the_kept_blames_meanwhile(vault, monkeypatch):
    """Requests run on threads of their own and share what blame found; one
    may empty it between another's store and read. `Emptied` stands in for
    that other request, clearing right after each store."""
    class Emptied(dict):
        def __setitem__(self, key, value):
            super().__setitem__(key, value)
            self.clear()

    monkeypatch.setattr(project, "_BLAMED", Emptied())
    git(vault, "init", "-q", "-b", "main")
    note(vault, SHOP, FULL)
    stamp = dt.datetime(2026, 3, 9, 12, tzinfo=dt.timezone.utc).timestamp()
    os.utime(vault / SHOP, (stamp, stamp))
    assert doc(vault)["state"]["changed"] == "2026-03-09"
