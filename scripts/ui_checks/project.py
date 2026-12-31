"""The project view's checks (v17/11, v25/09): a project note as its panel,
its facts, its work, its activity and its links, from `/api/project`.

Run by scripts/ui_check.py, which gives every name used here. The worlds are
`page_world`'s Bakery (a project the personal account and acme may both
read) and Garden (personal only); a state the vault can't easily hold is
made by changing the server's answer (`answers`), which stands in for a
vault in that state."""

from __future__ import annotations

import datetime as dt
import shutil
from itertools import pairwise

from ui_check import *  # noqa: F403
from ui_checks.home import baking, folds, group, is_unfolded
from ui_checks.shell import ALL_VIEWS, from_the_top, labels_of, reloads_once, settled, waits_as_another_version, with_room, without_a_server
from ui_checks.views import Installed, by_steps, peek_of, peeks, pressed, read_on, unaware

PROJECT = f"#/project/{BAKERY}"
GARDEN_NOTE, KILN = "01-Projects/Garden/Garden.md", "01-Projects/Kiln/Kiln.md"
PARTS = ("facts", "work", "activity", "links")


def kiln(vault: Path) -> None:
    """A project note with nothing in it yet: no Why, State, Decisions,
    objectives, threads, links or activity, and nothing waiting."""
    ui_world.write(vault, KILN, "---\ntype: project\n---\n\n# Kiln\n")


def view_of(page: Page) -> Locator:
    return page.locator("#app .project")


def exactly(page: Page, words: str) -> Locator:
    """The objective that says `words`, and no more."""
    return page.locator(".objective").filter(has=page.get_by_text(words, exact=True))


def said(rows: Locator) -> list[str]:
    return [squeeze(text) for text in inner_texts(rows)]


def check_the_rails_project_row_opens_the_project_view(site: Callable[..., Site]) -> None:
    """Not the note reader: the project's facts, work and activity."""
    s = site(normal, page_world)
    page = s.page
    page.locator("#rail .projects a", has_text="Bakery").click()
    title(page, "Bakery")
    assert page.url.endswith(PROJECT), page.url
    view_of(page).wait_for()
    assert page.locator("#app .note").count() == 0
    for name in ("Why", "State", "Decisions", "Objectives", "Threads", "Activity", "Links"):
        view_of(page).get_by_role("heading", name=name, exact=True).wait_for()


def check_open_the_note_lands_on_the_note_reader(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    go(s.page, PROJECT)
    view_of(s.page).get_by_role("link", name="Open the note").click()
    s.page.locator("#app .note").wait_for()
    assert s.page.url.endswith(f"#/note/{BAKERY}"), s.page.url
    title(s.page, "Bakery")


def check_two_waiting_items_show_the_first_and_one_more(site: Callable[..., Site]) -> None:
    """The Bakery waits on two things (blocked, a draft): the panel leads with
    the first, and "and 1 more" opens Waiting on you for the Bakery alone."""
    s = site(normal, page_world)
    go(s.page, PROJECT)
    card = view_of(s.page).locator(".first-wait")
    assert squeeze(card.locator(".kind").text_content()) == "01 · Blocked"
    assert "Bakery is blocked" in squeeze(card.text_content()) and "Planned the holiday menu" not in squeeze(card.text_content())
    first = s.page.evaluate("[document.querySelector('#app .project').firstElementChild.className, document.querySelector('#app .leads').firstElementChild.className]")
    assert first == ["project-panel on-panel both", "first-wait"], first
    card.get_by_role("link", name="and 1 more").click()
    s.page.get_by_text("Only Bakery.").wait_for()
    assert s.page.url.endswith("#/waiting?project=Bakery"), s.page.url
    s.page.locator("#app .item", has_text="Planned the holiday menu").wait_for()


def check_a_waiting_question_leads_with_the_open_in_t3_button(site: Callable[..., Site]) -> None:
    """A question first: its words and the view's one filled button, a link
    to the thread in T3 Code. The question is put into the server's answer,
    standing in for T3 Code holding a request open."""
    s = site(normal, page_world)
    link = "https://app.t3.codes/threads/env-page/thread-bakery"
    question = {"kind": "question", "title": "Order form is waiting on your answer", "detail": None, "note": None, "command": None,
                "thread": "thread-bakery", "question": "Prices with tax or without?", "link": link, "project": "Bakery"}
    answers(s.page, "/api/project", lambda said: said["waiting"].update(items=[question, *said["waiting"]["items"]], total=3))
    go(s.page, PROJECT)
    card = view_of(s.page).locator(".first-wait")
    assert "“Prices with tax or without?”" in squeeze(card.text_content())
    button = card.get_by_role("link", name="Open in T3 Code")
    assert button.get_attribute("href") == link and "filled" in (button.get_attribute("class") or "")
    assert card.get_by_role("link", name="and 2 more").count() == 1
    assert s.page.locator("#app .filled, #app button.main").count() == 1


def check_nothing_waiting_leads_with_what_is_next(site: Callable[..., Site]) -> None:
    """The Garden waits on one draft; once it is put out of the answer
    nothing waits, as when the draft is approved elsewhere."""
    s = site(normal, page_world)
    answers(s.page, "/api/project", lambda said: said["waiting"].update(items=[], total=0) or said["counts"].update(waiting=0))
    go(s.page, f"#/project/{GARDEN_NOTE}")
    view_of(s.page).wait_for()
    assert s.page.locator("#app .first-wait").count() == 0
    assert said(view_of(s.page).locator(".next-up")) == ["NEXT Check the two beds"]
    first = s.page.evaluate("document.querySelector('#app .work').firstElementChild.getAttribute('aria-label')")
    assert first == "Objectives", first
    count = s.page.locator("#bar .counts div", has=s.page.locator("dt [aria-hidden=true]", has_text=re.compile("^Waiting$", re.IGNORECASE))).locator("dd")
    assert count.text_content() == "0" and "accent" not in (count.get_attribute("class") or "")


def check_a_ticked_objective_is_done_at_once_and_among_the_done_ones_on_the_next_visit(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    rows = view_of(page).locator(".goal-list .objective")
    assert said(rows) == ["Holiday menu page NEXT", "Photos of the cakes", "Order form TODAY"], said(rows)
    objective(page, "Holiday menu page").get_by_role("checkbox").check()
    toast(page, "Ticked.")
    today = ui_world.NOW.date().isoformat()
    soon(page, lambda: f"- [x] Holiday menu page ✅ {today}\n" in note_of(s))
    soon(page, lambda: said(rows) == ["Holiday menu page TODAY", "Photos of the cakes", "Order form TODAY"])
    holiday = objective(page, "Holiday menu page")
    soon(page, lambda: squeeze(holiday.inner_text()) == "Holiday menu page TODAY")
    assert holiday.get_by_role("checkbox").is_checked()
    assert "done" in (holiday.get_attribute("class") or "")
    assert view_of(page).locator(".goals .head").text_content().endswith("1 open")
    page.get_by_role("button", name="Undo").click()
    toast(page, "Unticked.")
    soon(page, lambda: "- [ ] Holiday menu page\n" in note_of(s) and said(rows)[0] == "Holiday menu page NEXT")
    assert not objective(page, "Holiday menu page").get_by_role("checkbox").is_checked()
    objective(page, "Holiday menu page").get_by_role("checkbox").check()
    soon(page, lambda: f"- [x] Holiday menu page ✅ {today}\n" in note_of(s))
    go(page, "#/")
    go(page, PROJECT)
    soon(page, lambda: said(rows)[0] == "Photos of the cakes" and "Holiday menu page TODAY" in said(rows)[1:])


def check_only_what_was_ticked_here_keeps_its_place(site: Callable[..., Site]) -> None:
    """The rest follows the note: one that another program ticks goes among
    the done ones. One that was unticked here stays where it was, and in sight
    when that is past the done ones the page shows."""
    def many(vault: Path) -> None:
        normal(vault)
        done = "".join(f"- [x] Tray {i} \u2705 2026-03-0{9 - i}\n" for i in range(5))
        write_objectives(vault, "- [ ] Holiday menu page\n", f"- [ ] Holiday menu page\n- [ ] Rye loaf\n{done}")

    s = site(many, page_world)
    page = s.page
    go(page, PROJECT)
    rows = view_of(page).locator(".goal-list .objective")
    assert said(rows) == ["Holiday menu page NEXT", "Rye loaf", "Photos of the cakes", "Order form TODAY", "Tray 0 9 MAR", "Tray 1 8 MAR"], said(rows)
    objective(page, "Tray 1").get_by_role("checkbox").uncheck()
    toast(page, "Unticked.")
    soon(page, lambda: said(rows)[-1] == "Tray 1")
    write_objectives(s.vault, "- [ ] Rye loaf\n", f"- [x] Rye loaf \u2705 {ui_world.NOW.date().isoformat()}\n")
    poll(page)
    soon(page, lambda: "Rye loaf TODAY" in said(rows))
    assert said(rows)[:2] == ["Holiday menu page NEXT", "Photos of the cakes"], said(rows)
    assert not objective(page, "Tray 1").get_by_role("checkbox").is_checked()


def busy(vault: Path) -> None:
    """The Bakery with 25 more Log lines on 8 March, so Activity has pages."""
    normal(vault)
    ui_world.daily(vault, "2026-03-08", "".join(f"- [[Bakery]] Older line {i} (manual)\n" for i in range(25)))


def check_a_tick_after_opening_earlier_lines_keeps_every_line_once(site: Callable[..., Site]) -> None:
    """A re-read (a tick, a poll) puts a new line on top: the earlier pages
    already opened are read again, so no line is lost or shown twice."""
    s = site(busy, page_world)
    page = s.page
    go(page, PROJECT)
    activity = view_of(page).locator(".activity")
    activity.locator(".earlier button").click()
    soon(page, lambda: activity.locator(".entries li").count() > 20)
    objective(page, "Holiday menu page").get_by_role("checkbox").check()
    toast(page, "Ticked.")
    soon(page, lambda: activity.locator(".entries li", has_text="Ticked \u201cHoliday menu page\u201d").count() == 1)
    total = int(activity.get_by_text(re.compile(r"^\d+ in all$")).inner_text().split()[0])
    soon(page, lambda: activity.locator(".entries li").count() == total)
    lines = said(activity.locator(".entries li"))
    assert len(lines) == len(set(lines)) == total <= 40, (len(lines), len(set(lines)), total)


def check_a_note_changed_under_a_tick_says_so_and_reads_the_list_again(site: Callable[..., Site]) -> None:
    """The list is read again by the tick itself: the page hears of no change
    and the rail's answers are held while it ticks, and Home's sync watcher (it reloads the view shown 2 s
    after Home saw a sync running) has had its turn before."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    objective(page, "Holiday menu page").wait_for()
    page.locator("#rail .projects a").first.wait_for()
    page.wait_for_timeout(2_500)
    held: list[Route] = []
    page.route(re.compile(r"/api/home(\?.*)?$"), held.append)
    with unaware(page):
        write_objectives(s.vault, "- [ ] Holiday menu page\n", "- [ ] Holiday menu pages\n")
        exactly(page, "Holiday menu page").get_by_role("checkbox").click()
        view_of(page).get_by_role("status").filter(has_text="This changed meanwhile, so it wasn't saved.").wait_for()
        objective(page, "Holiday menu pages").wait_for()
    assert not objective(page, "Holiday menu pages").get_by_role("checkbox").is_checked()
    assert "- [ ] Holiday menu pages\n" in note_of(s) and "✅ 2026-03-10\n- [x] Holiday" not in note_of(s)
    page.unroute(re.compile(r"/api/home(\?.*)?$"))
    for route in held:
        with maybe_given_up():
            route.continue_()


def check_a_box_holds_still_while_its_tick_is_on_its_way(site: Callable[..., Site]) -> None:
    """A second click would name the line as it was before the first. The box
    shows the tick until the list is read again, however slow the line is, and
    then takes the next click."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    box = objective(page, "Holiday menu page").get_by_role("checkbox")
    ticks, lists = list[Route](), list[Route]()
    page.route("**/api/objectives", ticks.append)
    page.route(re.compile(r"/api/project(\?.*)?$"), lists.append)
    box.click()
    soon(page, lambda: len(ticks) == 1)
    box.click(force=True)
    page.wait_for_timeout(300)
    assert box.is_checked() and box.get_attribute("aria-disabled") == "true" and len(ticks) == 1
    ticks[0].continue_()
    toast(page, "Ticked.")
    soon(page, lambda: len(lists) > 0)
    box.click(force=True)
    page.wait_for_timeout(300)
    assert box.is_checked() and len(ticks) == 1
    page.unroute("**/api/objectives")
    page.unroute(re.compile(r"/api/project(\?.*)?$"))
    for route in lists:
        with maybe_given_up():
            route.continue_()
    soon(page, lambda: box.get_attribute("aria-disabled") is None)
    box.click()
    toast(page, "Unticked.")
    soon(page, lambda: "- [ ] Holiday menu page\n" in note_of(s) and not box.is_checked())
    assert view_of(page).get_by_text("This changed meanwhile").count() == 0


def check_a_click_that_began_before_the_ticked_list_came_changes_nothing(site: Callable[..., Site]) -> None:
    """A double click: the list comes while the button is down for the second
    press, so it is drawn after it. The box that takes the press is the old
    one, and its line is no longer in the note. Until the view is left the
    ticked objective stays where it was: the second press ticked the one that
    came into its place."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    box = objective(page, "Holiday menu page").get_by_role("checkbox")
    goals = view_of(page).locator(".goal-list > li")
    were = [text.split("\n")[0] for text in goals.all_inner_texts()]
    lists, ticks = list[Route](), list[str]()
    page.on("request", lambda asked: ticks.append(asked.url) if asked.url.endswith("/api/objectives") else None)
    page.route(re.compile(r"/api/project(\?.*)?$"), lists.append)
    box.click()
    toast(page, "Ticked.")
    soon(page, lambda: len(lists) > 0)
    page.mouse.down()
    page.unroute(re.compile(r"/api/project(\?.*)?$"))
    for route in lists:
        with maybe_given_up():
            route.continue_()
    page.wait_for_timeout(700)
    page.mouse.up()
    page.wait_for_timeout(300)
    assert len(ticks) == 1 and view_of(page).get_by_text("This changed meanwhile").count() == 0
    soon(page, lambda: box.get_attribute("aria-disabled") is None and box.is_checked())
    box.click()
    toast(page, "Unticked.")
    soon(page, lambda: "- [ ] Holiday menu page\n" in note_of(s) and not box.is_checked())
    box.click()
    soon(page, lambda: "- [x] Holiday menu page" in note_of(s) and box.get_attribute("aria-disabled") is None)
    assert [text.split("\n")[0] for text in goals.all_inner_texts()] == were
    go(page, "#/")
    go(page, PROJECT)
    soon(page, lambda: goals.count() and not goals.first.inner_text().startswith("Holiday menu page"))
    assert box.is_checked()


def check_objectives_the_account_may_not_change_cant_be_ticked(site: Callable[..., Site]) -> None:
    """`writable` false in the answer stands in for an account whose access
    lets it read the note and not write it."""
    s = site(normal, page_world)
    answers(s.page, "/api/project", lambda said: said["objectives"].update(writable=False))
    go(s.page, PROJECT)
    boxes = view_of(s.page).locator(".goal-list input[type=checkbox]")
    assert boxes.count() == 3 and all(box.is_disabled() for box in boxes.all())
    view_of(s.page).get_by_text("This account may read this note but not change it, so its objectives can't be ticked here.").wait_for()


def adder_of(page: Page) -> Locator:
    return view_of(page).locator(".goals").get_by_role("button", name="Add an objective")


def open_of(page: Page) -> str:
    """What the band says of the open objectives, such as "3"."""
    return squeeze(page.locator("#bar .counts div", has=page.locator("dt [aria-hidden=true]", has_text=re.compile("^Open$", re.IGNORECASE))).locator("dd").text_content())


def check_an_objective_is_added_from_the_project(site: Callable[..., Site]) -> None:
    """With the note view's own control (v19/02): under `### Now` where the
    note has it, else under `## Objectives` itself. The list and the band
    follow without a reload, and the control has the focus again."""
    for world, before, after, above, below in ((shop, "5", "6", "### Now", "### Later"), (normal, "2", "3", "## Objectives", "### Later")):
        s = site(world, page_world)
        page = s.page
        go(page, PROJECT)
        adder_of(page).wait_for()
        assert open_of(page) == before, open_of(page)
        rows = view_of(page).locator(".goal-list .objective").count()
        adder_of(page).click()
        page.keyboard.type("Ask the baker")
        page.keyboard.press("Enter")
        exactly(page, "Ask the baker").wait_for()
        text = note_of(s)
        assert text.index(above) < text.index("- [ ] Ask the baker\n") < text.index(below), text
        assert view_of(page).locator(".goal-list .objective").count() == rows + 1 and open_of(page) == after, open_of(page)
        soon(page, lambda page=page: focused(page) == f"add {BAKERY}")
        no_findings(page)
        page.keyboard.press("Enter")
        page.keyboard.press("Escape")
        assert view_of(page).locator(".goals form").count() == 0 and adder_of(page).count() == 1
        s.close()


def changes_to(held: list[Route]) -> Callable[[Route], object]:
    """Holds back each change to the objectives; the view's own reading of
    them goes on."""
    return lambda route: held.append(route) if "request" in route.request.post_data_json else route.continue_()


def check_an_answer_after_leaving_asks_for_no_project(site: Callable[..., Site]) -> None:
    """A tick or an add answered once another view is open: the project is
    read again when it is next opened, and nothing is asked for that view."""
    s = site(normal, page_world)
    page = s.page
    for act in ("tick", "add"):
        go(page, PROJECT)
        adder_of(page).wait_for()
        held: list[Route] = []
        page.route("**/api/objectives", changes_to(held))
        if act == "tick":
            objective(page, "Holiday menu page").get_by_role("checkbox").check()
        else:
            adder_of(page).click()
            page.keyboard.type("Ask the baker")
            page.keyboard.press("Enter")
        soon(page, lambda held=held: len(held) == 1)
        go(page, "#/memories")
        page.locator(".memory").first.wait_for()
        asked: list[str] = []
        page.on("request", lambda request, asked=asked: asked.append(request.url.rpartition("/")[2]))
        held[0].continue_()
        page.unroute("**/api/objectives")
        soon(page, lambda act=act: ("- [x] Holiday menu page" if act == "tick" else "- [ ] Ask the baker\n") in note_of(s))
        page.wait_for_timeout(500)
        assert "project" not in asked, (act, asked)
    go(page, PROJECT)
    exactly(page, "Ask the baker").wait_for()
    assert objective(page, "Holiday menu page").get_by_role("checkbox").is_checked()


def check_an_objective_is_added_only_where_it_can_be(site: Callable[..., Site]) -> None:
    """`writable` false in the answer stands in for an account that may only
    read the note, a 503 for a vault that can't be written just then: what
    was typed stays."""
    s = site(normal, page_world)
    answers(s.page, "/api/project", lambda said: said["objectives"].update(writable=False))
    go(s.page, PROJECT)
    view_of(s.page).get_by_text("This account may read this note but not change it").wait_for()
    s.page.wait_for_timeout(300)
    assert adder_of(s.page).count() == 0
    s.close()

    s = site(normal, page_world)
    s.page.route("**/api/objectives", lambda route: route.fulfill(status=503, json={"error": "The vault is busy."}))
    go(s.page, PROJECT)
    adder_of(s.page).click()
    s.page.keyboard.type("Ask the baker")
    s.page.keyboard.press("Enter")
    view_of(s.page).get_by_text("Not saved: The vault is busy.").wait_for()
    assert s.page.get_by_label("New objective").input_value() == "Ask the baker"
    s.trouble[:] = [text for text in s.trouble if "503" not in text]
    s.close()

    s = site(lambda vault: ui_world.write(vault, KILN, "---\ntype: project\n---\n\n# Kiln\n\n## Objectives\n\n## State\nCold.\n"), page_world)
    go(s.page, f"#/project/{KILN}")
    adder_of(s.page).wait_for()
    goals = view_of(s.page).locator(".goals")
    assert goals.get_by_text("No objectives yet.").count() == 1 and "under ## Objectives" not in squeeze(goals.text_content())
    adder_of(s.page).click()
    s.page.keyboard.type("Fire it")
    s.page.keyboard.press("Enter")
    exactly(s.page, "Fire it").wait_for()
    text = (s.vault / KILN).read_text(encoding="utf-8")
    assert text.index("## Objectives") < text.index("- [ ] Fire it\n") < text.index("## State") and open_of(s.page) == "1", text


def check_an_empty_project_says_what_is_missing(site: Callable[..., Site]) -> None:
    """No objectives, no threads, no Why, State or Decisions, no links,
    nothing waiting: each part says so or is absent, and the rest moves up."""
    s = site(kiln, page_world)
    go(s.page, f"#/project/{KILN}")
    view = view_of(s.page)
    view.get_by_text("No objectives yet.").wait_for()
    assert "under ## Objectives" in squeeze(view.locator(".goals").text_content())
    assert adder_of(s.page).count() == 0
    view.get_by_text("No thread is working on this.").wait_for()
    for gone in ("Why", "State", "Decisions", "Links"):
        assert view.get_by_role("heading", name=gone, exact=True).count() == 0, gone
    assert view.locator(".links, .first-wait, .fact").count() == 0
    view.locator(".facts").get_by_role("link", name="Open the note").wait_for()
    view.get_by_text("Nothing has happened here yet.").wait_for()


def check_a_project_without_why_or_state_starts_with_its_decisions(site: Callable[..., Site]) -> None:
    def without(vault: Path) -> None:
        text = (vault / BAKERY).read_text(encoding="utf-8")
        ui_world.write(vault, BAKERY, text[:text.index("## Why")] + text[text.index("## Objectives"):])

    s = site(without, page_world)
    go(s.page, PROJECT)
    facts = view_of(s.page).locator(".facts > .fact")
    assert [fact.get_attribute("aria-label") for fact in facts.all()] == ["Decisions"]
    facts.first.locator(".head").get_by_role("link", name="Open the note").wait_for()


def decided(vault: Path) -> None:
    """The Bakery with 80 decisions of last year under its two of this one."""
    normal(vault)
    note = vault / BAKERY
    old = "".join(f"- 2025-{1 + n // 28:02}-{1 + n % 28:02}: old way number {n}. Why: it was at hand.\n" for n in range(80))
    note.write_text(note.read_text(encoding="utf-8").replace("## Decisions\n", f"## Decisions\n{old}"), encoding="utf-8")


def decisions_of(page: Page) -> Locator:
    return view_of(page).get_by_role("region", name="Decisions")


def decisions_say(page: Page) -> tuple[int, list[str]]:
    """How many decisions are listed, and what the button beside them reads,
    which the page sets in capitals."""
    part = decisions_of(page)
    return len(inner_texts(part.locator(".decisions li"))), [words.capitalize() for words in inner_texts(part.locator(".head").get_by_role("button"))]


def check_all_decisions_are_asked_for_when_a_person_opens_them(site: Callable[..., Site]) -> None:
    """The project brings the newest six. While the others load the button
    says so and they stay; it keeps the focus all the way."""
    s = site(decided, page_world)
    page = s.page
    asked: list[Route] = []
    page.route("**/api/decisions", asked.append)
    go(page, PROJECT)
    soon(page, lambda: decisions_say(page) == (6, ["All 82"]))
    assert not asked
    decisions_of(page).get_by_role("button", name="All 82").click()
    soon(page, lambda: decisions_say(page) == (6, ["Loading"]) and len(asked) == 1)
    decisions_of(page).get_by_role("button", name="Loading").click()
    page.wait_for_timeout(200)
    assert len(asked) == 1 and decisions_say(page) == (6, ["Loading"])
    asked[0].continue_()
    soon(page, lambda: decisions_say(page) == (82, ["Close"]))
    assert focused(page) == f"decisions {BAKERY}"
    oldest = decisions_of(page).locator(".decisions li").last
    oldest.get_by_role("button").click()
    soon(page, lambda: squeeze(oldest.inner_text()) == "1 JAN 2025 old way number 0. Why: it was at hand.")
    decisions_of(page).get_by_role("button", name="Close").click()
    soon(page, lambda: decisions_say(page) == (6, ["All 82"]))


def check_decisions_that_cant_be_read_leave_the_newest(site: Callable[..., Site]) -> None:
    """The server refuses, then doesn't answer, then does."""
    s = site(decided, page_world)
    page = s.page
    go(page, PROJECT)
    for refuse, words in ((lambda route: route.fulfill(status=503, json={"error": "The vault is busy."}), "The vault is busy."),
                          (lambda route: route.abort(), "")):
        page.route("**/api/decisions", refuse)
        decisions_of(page).get_by_role("button", name="All 82").click()
        said = decisions_of(page).get_by_text("The decisions couldn't be read: ")
        said.wait_for()
        soon(page, lambda said=said, words=words: words in inner_texts(said)[0])
        assert decisions_say(page) == (6, ["All 82"])
        page.unroute("**/api/decisions")
    decisions_of(page).get_by_role("button", name="All 82").click()
    soon(page, lambda: decisions_say(page) == (82, ["Close"]))
    assert decisions_of(page).get_by_text("couldn't be read").count() == 0
    s.trouble.clear()


def check_an_old_decision_that_is_reworded_shows_in_the_list_that_is_open(site: Callable[..., Site]) -> None:
    """Another program rewords one of last year's: the newest six, which the
    project brings, stay as they were, and so do the places of all others.
    The same for a line of the activity on a page that a person opened."""
    s = site(decided, page_world)
    page, note = s.page, s.vault / BAKERY
    go(page, PROJECT)
    decisions_of(page).get_by_role("button", name="All 82").click()
    soon(page, lambda: decisions_say(page) == (82, ["Close"]))
    activity = view_of(page).locator(".activity")
    while (more := activity.locator(".earlier button")).count():
        shown = activity.locator(".entries li").count()
        more.click()
        soon(page, lambda shown=shown: activity.locator(".entries li").count() > shown)
    assert activity.get_by_text("Decided: old way number 3.").count() == 1
    text = note.read_text(encoding="utf-8")
    decisions_of(page).get_by_role("button", name="old way number 3.").click()
    decisions_of(page).get_by_text("Why: it was at hand.").wait_for()
    note.write_text(text.replace("old way number 3. Why: it was at hand.", "old way number 3. Why: nobody knew better."), encoding="utf-8")
    soon(page, lambda: decisions_of(page).get_by_text("nobody knew better.").count() == 1)
    note.write_text(text.replace("old way number 3.", "third old way."), encoding="utf-8")
    soon(page, lambda: decisions_of(page).get_by_text("third old way.").count() == 1)
    soon(page, lambda: activity.get_by_text("Decided: third old way.").count() == 1)
    assert decisions_say(page) == (82, ["Close"]) and page.get_by_text("old way number 3.").count() == 0


def check_a_projects_objectives_come_with_the_project(site: Callable[..., Site]) -> None:
    """In one request, each text once; a line that holds a date in the middle
    of its text can be ticked as the others."""
    odd = "- [ ] Water daily \u27052026-01-01 \U0001f4c5 2027-01-01 ^water"

    def with_an_odd_one(vault: Path) -> None:
        normal(vault)
        note = vault / BAKERY
        note.write_text(note.read_text(encoding="utf-8").replace("- [ ] Holiday menu page\n", f"- [ ] Holiday menu page\n{odd}\n"), encoding="utf-8")

    s = site(with_an_odd_one, page_world)
    page, asked = s.page, []
    page.on("request", lambda request: asked.append(request.url.rpartition("/")[2]))
    go(page, PROJECT)
    exactly(page, "Water daily \U0001f4c5 2027-01-01").get_by_role("checkbox").click()
    toast(page, "Ticked.")
    soon(page, lambda: "- [x] Water daily" in note_of(s) and exactly(page, "Water daily \U0001f4c5 2027-01-01").get_by_role("checkbox").is_checked())
    assert asked.count("objectives") == 1 and "project" in asked, asked


def check_opened_decisions_stay_open_over_a_change_that_arrives(site: Callable[..., Site]) -> None:
    """The project is loaded again and its decisions after it: until those are
    there the ones that are open stay, and a refusal leaves them too."""
    s = site(decided, page_world)
    page = s.page
    go(page, PROJECT)
    decisions_of(page).get_by_role("button", name="All 82").click()
    soon(page, lambda: decisions_say(page) == (82, ["Close"]))
    note, asked = s.vault / BAKERY, list[Route]()
    page.route("**/api/decisions", asked.append)

    def decide(words: str) -> None:
        text = note.read_text(encoding="utf-8")
        note.write_text(text.replace("## Decisions\n", f"## Decisions\n- 2026-03-10: {words}.\n"), encoding="utf-8")
        poll(page)
        soon(page, lambda: len(asked) >= 1)
        assert decisions_say(page) == (82, ["Close"])

    decide("candles too")
    asked.pop().fulfill(status=503, json={"error": "The vault is busy."})
    decisions_of(page).get_by_text("The decisions couldn't be read: The vault is busy.").wait_for()
    assert decisions_say(page) == (82, ["Close"])
    decide("no candles after all")
    page.unroute("**/api/decisions")
    for route in asked:
        route.continue_()
    soon(page, lambda: decisions_say(page) == (84, ["Close"]))
    assert "no candles after all" in inner_texts(decisions_of(page).locator(".decisions li"))[0]
    assert decisions_of(page).get_by_text("couldn't be read").count() == 0
    s.trouble.clear()


def check_an_answer_that_comes_late_changes_no_list_of_decisions(site: Callable[..., Site]) -> None:
    """After the list was closed, whether it is an answer or a refusal; and
    after a newer one."""
    s = site(decided, page_world)
    page = s.page
    go(page, PROJECT)
    note, asked, total = s.vault / BAKERY, list[Route](), 82

    def decide() -> None:
        nonlocal total
        before, total = len(asked), total + 1
        text = note.read_text(encoding="utf-8")
        note.write_text(text.replace("## Decisions\n", f"## Decisions\n- 2026-03-10: way number {total}.\n"), encoding="utf-8")
        poll(page)
        soon(page, lambda: len(asked) == before + 1)

    def opens() -> None:
        page.unroute("**/api/decisions")
        decisions_of(page).get_by_role("button", name=f"All {total}").click()
        soon(page, lambda: decisions_say(page) == (total, ["Close"]))
        page.route("**/api/decisions", asked.append)

    for late in (lambda route: route.continue_(), lambda route: route.fulfill(status=503, json={"error": "The vault is busy."})):
        opens()
        decide()
        decisions_of(page).get_by_role("button", name="Close").click()
        soon(page, lambda: decisions_say(page) == (6, [f"All {total}"]))
        late(asked.pop())
        page.wait_for_timeout(300)
        assert decisions_say(page) == (6, [f"All {total}"]) and decisions_of(page).get_by_text("couldn't be read").count() == 0
    opens()
    decide()
    decide()
    asked.pop().continue_()
    soon(page, lambda: decisions_say(page) == (total, ["Close"]))
    asked.pop().fulfill(json={"items": []})
    page.wait_for_timeout(300)
    assert decisions_say(page) == (total, ["Close"])
    s.trouble.clear()


def check_what_the_project_view_couldnt_read_is_told_to_a_screen_reader(site: Callable[..., Site]) -> None:
    s = site(decided, page_world)
    page = s.page
    busy = {"status": 503, "json": {"error": "The vault is busy."}}
    for part in ("decisions", "roadmap", "inputs"):
        page.route(f"**/api/{part}", lambda route: route.fulfill(**busy))
    page.route("**/api/project", lambda route: route.fulfill(**busy) if "page" in route.request.post_data_json else route.continue_())
    go(page, PROJECT)
    decisions_of(page).get_by_role("button", name="All 82").click()
    view_of(page).get_by_role("button", name="66 earlier").click()
    told = view_of(page).get_by_role("alert")
    soon(page, lambda: sorted(map(squeeze, inner_texts(told))) == [
        f"The {part} couldn't be read: The vault is busy." for part in ("decisions", "earlier lines", "inputs", "roadmap")])
    s.trouble.clear()


def check_the_decisions_read_well_wide_and_narrow(site: Callable[..., Site], shots: Path) -> None:
    """The six newest, all of them, and the words of a refusal."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(decided, page_world, color_scheme=scheme)
        page = s.page
        go(page, PROJECT)
        page.route("**/api/decisions", lambda route: route.fulfill(status=503, json={"error": "The vault is busy."}))
        for state in ("-refused", "", "-all"):
            if state != "":
                decisions_of(page).get_by_role("button", name="All 82").click()
                (decisions_of(page).get_by_text("couldn't be read") if state == "-refused" else decisions_of(page).get_by_role("button", name="Close")).wait_for()
            else:
                page.unroute("**/api/decisions")
                go(page, "#/memories")
                go(page, PROJECT)
                soon(page, lambda: decisions_of(page).get_by_text("couldn't be read").count() == 0)
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(80)
                fits(page, f"decisions{state} at {width}")
                no_findings(page)
                page.screenshot(path=shots / f"decisions{state}-{name}-{width}.png")
        s.trouble.clear()
        s.close()


def check_while_it_loads_it_says_so(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    held: list[Route] = []
    s.page.route("**/api/project", held.append)
    s.page.evaluate("at => { location.hash = at; }", PROJECT)
    soon(s.page, lambda: bool(held))
    assert s.page.locator("#app").get_attribute("aria-busy") == "true"
    s.page.locator("#app").get_by_text("Loading").wait_for()
    held[0].continue_()
    view_of(s.page).wait_for()


def check_a_work_account_asking_for_a_personal_project_sees_no_such_page(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    theirs = s.beside("thread-bakery", "acme", at=f"#/project/{GARDEN_NOTE}")
    title(theirs, "No such page")
    theirs.get_by_text("Nothing is at this address").wait_for()
    assert theirs.locator("#app .project").count() == 0 and "Garden" not in (theirs.locator("#app").text_content() or "")
    assert theirs.title().endswith("No such page"), theirs.title()
    not_found(s)


def check_activity_reaches_the_bottom_of_the_view_at_1280(site: Callable[..., Site]) -> None:
    s = site(kiln, page_world)
    for at in (f"#/project/{KILN}", PROJECT):
        go(s.page, at)
        view_of(s.page).wait_for()
        bottom, page, window = s.page.evaluate("""[document.querySelector('#app .activity').getBoundingClientRect().bottom + scrollY,
            document.documentElement.scrollHeight, innerHeight]""")
        assert abs(bottom - page) < 1 and page >= window, (at, bottom, page, window)


def check_the_project_view_reads_well_wide_and_narrow(site: Callable[..., Site], shots: Path) -> None:
    """Axe finds nothing serious, night and day; Tab goes band, panel, facts,
    work, Activity, Links at 1280 and at 400; nothing scrolls sideways at 400, 560
    and 1280. The Activity total is raised in the answer, so its "earlier"
    button stands in the tab order."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(normal, page_world, color_scheme=scheme)
        page = s.page
        answers(page, "/api/project", lambda said: said["activity"].update(total=26) if said["activity"]["page"] == 0 else None)
        go(page, PROJECT)
        view_of(page).wait_for()
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(80)
            fits(page, f"project at {width}")
            no_findings(page)
            if width != 560:
                order = parts_in_tab_order(page)
                assert order == ["band", "project-panel", *PARTS], (width, order)
            page.screenshot(path=shots / f"ridge-{name}-project-{width}.png", full_page=True)
        s.close()


def parts_in_tab_order(page: Page) -> list[str]:
    """The parts Tab passes through from the top of the page, each once,
    leaving the rail out (it is the frame's)."""
    seen: list[str] = []
    from_the_top(page)
    for _ in range(80):
        part = page.evaluate("""(() => { const el = document.activeElement;
            if (el.closest('#bar')) return 'band';
            const part = el.closest('#app .project-panel, #app .project-grid > *');
            return part ? part.className.split(' ')[0] : el.closest('#app') ? 'view' : el === document.body ? 'end' : 'frame'; })()""")
        if part == "end" or part == "frame" and seen:
            break
        if part != "frame" and (not seen or seen[-1] != part):
            seen.append(part)
        page.keyboard.press("Tab")
    return seen


# --- the links graph (v17/12) ----------------------------------------------------

MILL = "01-Projects/Mill/Mill.md"
MILL_PAGE = f"#/project/{MILL}"
ASKED_PROJECT = "**/api/project"
LONG = "Grinding stones and their upkeep"
EIGHT = ("Garden", "2026-03-10", "style", "Flour", LONG, "Water wheel", "Sacks", "Sluice gate")
CANARY = "Planted canary 4417"


def note(title: str, body: str = "") -> str:
    return f"---\ntype: note\n---\n\n# {title}\n\n{body}\n"


def mill(names: tuple[str, ...], notes: dict[str, str]) -> Callable[[Path], None]:
    """A project, Mill, whose Links name `names`, and the notes `notes`
    (by file name in Mill's folder, or by path)."""
    def change(vault: Path) -> None:
        ui_world.write(vault, MILL, "---\ntype: project\n---\n\n# Mill\n\n## Links\n" + "".join(f"- [[{name}]]\n" for name in names))
        for name, text in notes.items():
            ui_world.write(vault, name if "/" in name else f"01-Projects/Mill/{name}.md", text)
    return change


eight = mill(EIGHT, {"Flour": note("Flour", "Kept in [[Sacks]], baked in the [[Oven]]."), LONG: note(LONG),
                     "Water wheel": note("Water wheel", "Turned by the [[Sluice gate]]."), "Sacks": note("Sacks", "Stacked by the [[Beds]]."),
                     "Sluice gate": note("Sluice gate")})
"""Eight links of four kinds (a project, a Daily note, a memory, five notes),
two edges between them, one title over 22 characters, and notes one step
further (Oven, Beds, Garden's Daily notes)."""
one = mill(("Flour",), {"Flour": note("Flour")})
TWELVE = (*EIGHT, "Millpond", "Grain prices this season", "Miller's cottage", "Bran")
twelve = mill(TWELVE, {"Flour": note("Flour", "Kept in [[Sacks]]."), LONG: note(LONG), "Water wheel": note("Water wheel"),
                       "Sacks": note("Sacks"), "Sluice gate": note("Sluice gate", "Fed by the [[Millpond]]."), "Millpond": note("Millpond"),
                       "Grain prices this season": note("Grain prices this season"), "Miller's cottage": note("Miller's cottage"),
                       "Bran": note("Bran")})
"""Twelve links, the most whose labels the prd keeps apart: the eight and
four more notes, one of them over 22 characters."""
PARTS_55 = tuple(f"Part {i:02d}" for i in range(1, 56))
fifty_five = mill(PARTS_55, {name: note(name, f"Next: [[Part {i + 2:02d}]]." + (" By the [[Beds]]." if i % 9 == 0 else ""))
                             for i, name in enumerate(PARTS_55)})
twins = mill(("Sketch one", "Sketch two"), {"01-Projects/Mill/Plans/Sketch one.md": note("Sketch"),
                                            "01-Projects/Mill/Yard/Sketch two.md": note("Sketch")})
"""Two notes with the same title, in two folders."""


def graph_of(page: Page) -> Locator:
    return page.locator("#app .links .graph")


def nodes_of(page: Page) -> Locator:
    return graph_of(page).locator(".node-link")


def boxes(locator: Locator) -> list[list[float]]:
    return locator.evaluate_all("els => els.map(el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")


def drawn(page: Page, at: str = MILL_PAGE) -> None:
    go(page, at)
    graph_of(page).locator("svg").wait_for()


def mill_links(page: Page) -> dict:
    return page.evaluate("""path => fetch('/api/project', {method: 'POST', headers: {'X-Erudition-Key': sessionStorage.getItem('key'),
        'Content-Type': 'application/json'}, body: JSON.stringify({path})}).then(answer => answer.json()).then(doc => doc.links)""", MILL)


def check_the_links_graph_draws_the_same_picture_on_every_load(site: Callable[..., Site]) -> None:
    """Two loads of one world, and the same world built again, put every
    node, dot and label on the same pixel, once the fonts are there: until
    then a label has another font's width."""
    def picture(page: Page) -> list:
        page.evaluate("document.fonts.ready.then(() => null)")
        return graph_of(page).locator(".node-link, .dot, .label, .node").evaluate_all(
            "els => els.map(el => { const r = el.getBoundingClientRect(); return [el.getAttribute('class'), r.left, r.top, r.width, r.height]; })")

    s = site(eight, page_world)
    drawn(s.page)
    first = picture(s.page)
    assert len(first) > 20, first
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    graph_of(s.page).locator("svg").wait_for()
    assert picture(s.page) == first
    again = site(eight, page_world)
    drawn(again.page)
    assert picture(again.page) == first


def check_every_node_of_the_links_graph_stays_inside_the_band(site: Callable[..., Site]) -> None:
    """At 1280 and 700 px, with 8 nodes and with 40, every node's box, dot
    and label lies inside the Links band."""
    for world in (eight, fifty_five):
        s = site(world, page_world)
        for width in (1280, 700):
            s.page.set_viewport_size({"width": width, "height": 900})
            drawn(s.page)
            s.page.wait_for_timeout(100)
            band = boxes(s.page.locator("#app .links"))[0]
            parts = graph_of(s.page).locator(".node-link, .dot, .label, .node")
            assert parts.count() > 8
            outside = [box for box in boxes(parts) if box[0] < band[0] - 0.5 or box[1] < band[1] - 0.5 or box[2] > band[2] + 0.5 or box[3] > band[3] + 0.5]
            assert not outside, (width, band, outside[:5])
        s.close()


def overlapping(found: list[list[float]]) -> list[tuple[int, int]]:
    return [(i, j) for i, a in enumerate(found) for j, b in enumerate(found) if i < j and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]


def check_eight_labels_of_the_links_graph_never_overlap(site: Callable[..., Site]) -> None:
    """Every node keeps its label (the project's too), cut at 22 characters,
    and no two labels' boxes meet, wide, at 700 px and at 400 as a graph."""
    s = site(eight, page_world)
    for width in (1280, 700, 400):
        s.page.set_viewport_size({"width": width, "height": 900})
        drawn(s.page) if width != 400 else go(s.page, MILL_PAGE)
        if width == 400:
            s.page.locator("#app .links").get_by_role("button", name="As a graph").click()
            graph_of(s.page).locator("svg").wait_for()
        s.page.wait_for_timeout(100)
        labels = graph_of(s.page).locator("text.label")
        texts = labels.all_text_contents()
        assert len(texts) == 9 and "Mill" in texts, (width, texts)
        assert f"{LONG[:21]}…" in texts and all(len(text) <= 22 for text in texts), texts
        assert not overlapping(boxes(labels)), (width, overlapping(boxes(labels)), texts)
    s.close()


def check_twelve_labels_of_the_links_graph_never_overlap(site: Callable[..., Site]) -> None:
    """Up to 12 first-step nodes every node keeps its label and no two
    labels meet (12's prd, item 2), wide and at 700 px."""
    s = site(twelve, page_world)
    for width in (1280, 700):
        s.page.set_viewport_size({"width": width, "height": 900})
        drawn(s.page)
        s.page.wait_for_timeout(100)
        labels = graph_of(s.page).locator("text.label")
        texts = labels.all_text_contents()
        assert len(texts) == 13, (width, texts)
        assert not overlapping(boxes(labels)), (width, overlapping(boxes(labels)), texts)
    s.close()


def check_a_hovered_node_is_marked_but_not_as_focused(site: Callable[..., Site]) -> None:
    """Hover marks a node and its edges in the text's colour; only focus
    draws the focus colour, as the link's ring, so the two never read alike
    (12's critic)."""
    s = site(eight, page_world)
    page = s.page
    drawn(page)
    stroke = "n => { const el = document.querySelector(`#app .links .graph .node[data-n='${n}']`), style = getComputedStyle(el); return [style.stroke, style.strokeWidth]; }"
    graph_of(page).get_by_role("link", name="Flour", exact=True).hover()
    flour = graph_of(page).get_by_role("link", name="Flour", exact=True).evaluate("el => [...el.closest('ul').children].indexOf(el.parentElement)")
    hovered, width = page.evaluate(stroke, flour)
    text = page.evaluate("getComputedStyle(document.querySelector('#app .links')).color")
    page.mouse.move(0, 0)
    nodes_of(page).first.focus()
    page.keyboard.press("ArrowRight")
    ring = style(graph_of(page).locator(".node-link:focus"), "outlineColor")
    assert width != "0px" and hovered == text, (hovered, width, text)
    assert hovered != ring, (hovered, ring)


def check_the_graph_says_how_the_arrow_keys_move(site: Callable[..., Site]) -> None:
    """Each node is described by a hint that the arrow keys move between
    the notes, shown while the focus is in the graph."""
    s = site(eight, page_world)
    page = s.page
    drawn(page)
    hint = graph_of(page).locator(".graph-hint")
    assert not hint.is_visible()
    nodes_of(page).first.focus()
    assert hint.is_visible() and "arrow keys" in squeeze(hint.inner_text()).lower(), hint.inner_text()
    described = nodes_of(page).evaluate_all("els => els.map(el => document.getElementById(el.getAttribute('aria-describedby'))?.textContent)")
    assert set(described) == {hint.text_content()}, described
    page.keyboard.press("Tab")
    assert not hint.is_visible()


def check_a_redraw_under_the_pointer_keeps_its_tip(site: Callable[..., Site]) -> None:
    """A rail poll redraws the graph; the node under the still pointer
    keeps its tip and its marks (12's critic)."""
    s = site(eight, page_world)
    page = s.page
    drawn(page)
    graph_of(page).get_by_role("link", name=LONG, exact=True).hover()
    tip = graph_of(page).locator(".graph-tip")
    assert tip.is_visible()
    svg = graph_of(page).locator("svg").element_handle()
    with page.expect_response(ASKED_PROJECT):
        poll(page)
    soon(page, lambda: not svg.evaluate("el => el.isConnected"))
    page.wait_for_timeout(100)
    assert tip.is_visible() and squeeze(tip.inner_text()) == LONG, tip.inner_text() if tip.count() else "no tip"
    assert graph_of(page).locator("line.on").count() >= 1


def check_a_node_of_the_links_graph_opens_its_note(site: Callable[..., Site]) -> None:
    s = site(eight, page_world)
    drawn(s.page)
    graph_of(s.page).get_by_role("link", name="Water wheel", exact=True).click()
    read_on(s.page)
    s.page.locator("#app .note").wait_for()
    assert s.page.url.endswith("#/note/01-Projects/Mill/Water%20wheel.md"), s.page.url
    s.page.go_back()
    graph_of(s.page).get_by_role("link", name="Garden", exact=True).click()
    view_of(s.page).wait_for()
    assert s.page.url.endswith(f"#/project/{GARDEN_NOTE}"), s.page.url


def check_arrow_keys_visit_every_node_and_focus_marks_its_edges(site: Callable[..., Site]) -> None:
    """One node takes Tab; the arrow keys go through every node in the
    list's order and back. A focused node marks its edges and shows its
    whole title."""
    s = site(eight, page_world)
    page = s.page
    drawn(page)
    hits = nodes_of(page)
    assert [hit.get_attribute("tabindex") for hit in hits.all()].count("0") == 1
    order = hits.evaluate_all("els => els.map(el => el.dataset.k)")
    hits.first.focus()
    visited = [focused(page)]
    for _ in range(len(order) - 1):
        page.keyboard.press("ArrowRight")
        visited.append(focused(page))
    assert visited == order, (visited, order)
    page.keyboard.press("ArrowRight")
    assert focused(page) == order[0]
    page.keyboard.press("ArrowLeft")
    assert focused(page) == order[-1]
    long = graph_of(page).get_by_role("link", name=LONG, exact=True)
    long.focus()
    tip = graph_of(page).locator(".graph-tip")
    assert tip.is_visible() and squeeze(tip.inner_text()) == LONG, tip.inner_text()
    assert graph_of(page).locator("line.on").count() >= 1
    page.keyboard.press("Tab")
    assert graph_of(page).locator("line.on").count() == 0 and not tip.is_visible()


def check_the_graph_keeps_a_tab_stop_when_its_focused_node_goes(site: Callable[..., Site]) -> None:
    """The node last focused is the Tab stop; when the next read no longer
    has it, the first node takes the stop."""
    s = site(eight, page_world)
    page = s.page
    drawn(page)
    hits = nodes_of(page)
    gone = hits.nth(2).get_attribute("data-k").removeprefix("node ")
    hits.nth(2).focus()
    answers(s.context, "/api/project", lambda doc: doc["links"].update(nodes=[node for node in doc["links"]["nodes"] if node["path"] != gone]))
    go(page, "#/")
    drawn(page)
    soon(page, lambda: nodes_of(page).count() == 7)
    assert [hit.get_attribute("tabindex") for hit in nodes_of(page).all()].count("0") == 1


def check_fifty_five_links_draw_forty_nodes_and_fifteen_more_not_shown(site: Callable[..., Site]) -> None:
    """The data gives 40 and a count of the rest; the list holds the same
    40, so the rest are "not shown", never promised "in the list"."""
    s = site(fifty_five, page_world)
    drawn(s.page)
    assert nodes_of(s.page).count() == 40 and graph_of(s.page).locator(".node").count() == 40
    s.page.locator("#app .links").get_by_text("15 more not shown", exact=True).wait_for()
    assert "in the list" not in (graph_of(s.page).locator("svg").get_attribute("aria-label") or "")


def check_the_arrow_key_hint_never_covers_more_not_shown(site: Callable[..., Site]) -> None:
    """While the focus is in the graph its hint shows under it, beside
    "15 more not shown", at every width the graph is drawn at; both stay
    visible and apart."""
    s = site(fifty_five, page_world)
    page = s.page
    drawn(page)
    for width in [width for width in WIDTHS if width >= 560]:
        page.set_viewport_size({"width": width, "height": 900})
        nodes_of(page).first.focus()
        hint, more = graph_of(page).locator(".graph-hint"), page.locator("#app .links").get_by_text("15 more not shown", exact=True)
        assert hint.is_visible() and more.is_visible(), width
        (hint_box,), (more_box,) = boxes(hint), boxes(more)
        apart = hint_box[3] <= more_box[1] or more_box[3] <= hint_box[1] or hint_box[2] <= more_box[0] or more_box[2] <= hint_box[0]
        assert apart, (width, hint_box, more_box)


def check_with_reduced_motion_the_links_graph_never_moves(site: Callable[..., Site]) -> None:
    """From the first look at the graph to 700 ms later, nothing in it moves
    or fades (measured from the graph's own corner, so a shift of the page
    around it isn't counted), and nothing in it has a transition or
    animation. Sampled from here: the page's own timers and frames run on
    the stand-in clock."""
    s = site(eight, page_world)
    look = """() => { const graph = document.querySelector('#app .links .graph');
        if (!graph?.querySelector('svg')) return null;
        const at = graph.getBoundingClientRect();
        return JSON.stringify([at.width, at.height, ...[...graph.querySelectorAll('*')].map(el => {
          const r = el.getBoundingClientRect(), style = getComputedStyle(el);
          return [el.tagName, r.left - at.left, r.top - at.top, r.width, r.height, style.opacity, style.transform]; })]); }"""
    s.page.evaluate("at => { location.hash = at; }", MILL_PAGE)
    frames: list[str] = []
    started, deadline = None, time.monotonic() + 15
    while started is None or time.monotonic() - started < 0.7:
        assert time.monotonic() < deadline, "the graph never showed"
        frame = s.page.evaluate(look)
        if frame:
            started = started or time.monotonic()
            frames.append(frame)
    assert len(frames) > 5 and len(set(frames)) == 1, (len(frames), len(set(frames)))
    first = graph_of(s.page).screenshot()
    s.page.wait_for_timeout(400)
    assert graph_of(s.page).screenshot() == first
    moving = s.page.evaluate(MOVING.replace("document.querySelectorAll('*')", "document.querySelectorAll('#app .links .graph *')"))
    assert not moving, moving


def annex(links: str) -> Callable[[Path], None]:
    def change(vault: Path) -> None:
        ui_world.write(vault, "01-Projects/Bakery/Annex.md", f"---\ntype: project\n---\n\n# Annex\n\n## Links\n{links}")
    return change


def check_links_the_account_may_not_read_draw_as_no_links(site: Callable[..., Site]) -> None:
    """Acme's Annex links only to the personal Garden: its page is the page
    of an Annex with no links at all, to the byte."""
    pages = []
    for world in (annex("- [[Garden]]\n- [[Beds]]\n"), annex("")):
        s = site(world, page_world)
        theirs = s.beside("thread-bakery", "acme", at="#/project/01-Projects/Bakery/Annex.md")
        view_of(theirs).wait_for()
        theirs.wait_for_timeout(200)
        pages.append(theirs.evaluate("[document.querySelector('#app').outerHTML, document.querySelector('#bar').outerHTML]"))
    assert pages[0] == pages[1]
    assert 'class="links"' not in pages[0][0] and "Garden" not in pages[0][0]


def canary(vault: Path) -> None:
    """A personal note acme may not read, linked from the Bakery and linking
    to the Bakery's own notes, beside two notes acme may read."""
    ui_world.write(vault, "01-Projects/Garden/Canary.md", note(CANARY, "See [[Oven]], [[Proofing]] and [[Flour bin]]."))
    ui_world.write(vault, "01-Projects/Bakery/Proofing.md", note("Proofing", "Next to the [[Oven]], fed from the [[Flour bin]]."))
    ui_world.write(vault, "01-Projects/Bakery/Flour bin.md", note("Flour bin"))
    text = (vault / BAKERY).read_text(encoding="utf-8")
    ui_world.write(vault, BAKERY, text.replace("- [[Oven]]\n", "- [[Oven]]\n- [[Proofing]]\n- [[Canary]]\n"))


def check_the_canary_note_stays_out_of_the_work_accounts_graph(site: Callable[..., Site]) -> None:
    """The personal account sees the planted note; acme's page holds its
    title nowhere, in the DOM or the accessible names, and draws as many
    nodes, dots and edges as acme's data has."""
    s = site(canary, page_world)
    drawn(s.page, PROJECT)
    graph_of(s.page).get_by_role("link", name=CANARY).wait_for()
    theirs = s.beside("thread-bakery", "acme", at=PROJECT)
    graph_of(theirs).locator("svg").wait_for()
    seen = theirs.evaluate("document.documentElement.outerHTML") + theirs.locator("body").aria_snapshot()
    assert CANARY.lower() not in seen.lower() and "Canary" not in seen
    data = theirs.evaluate("""path => fetch('/api/project', {method: 'POST', headers: {'X-Erudition-Key': sessionStorage.getItem('key'),
        'Content-Type': 'application/json'}, body: JSON.stringify({path})}).then(answer => answer.json()).then(doc => doc.links)""", BAKERY)
    graph = graph_of(theirs)
    assert (len(data["nodes"]), len(data["points"]), len(data["edges"])) == (2, 1, 1), data
    assert (graph.locator(".node").count(), graph.locator(".dot").count(), graph.locator("line.edge").count()) == (2, 1, 1)
    assert graph.locator(".node-link").count() == 2 and graph.locator("line.spoke").count() == 2


WALL_MS = 250
"""Wall time per call, with Playwright's round trip in it: a loose bound beside the 50 ms of script time the eval measures."""


def check_forty_nodes_settle_in_under_fifty_ms(site: Callable[..., Site]) -> None:
    """The 40-node layout, and a whole redraw of the view that holds it,
    each under 50 ms of script time, the slowest of 10. The page's own
    clocks (`performance`, `Date`) follow the stand-in, so the time is the
    browser's profiler's: its samples, idle left out; and the wall time
    here, which holds the script time, under 50 ms too."""
    s = site(fifty_five, page_world)
    drawn(s.page)
    s.page.evaluate("() => Promise.all([import('/graph.js'), import('/state.js')]).then(([graph, state]) => { window.timed = {graph, state}; })")
    links = mill_links(s.page)
    assert len(links["nodes"]) == 40
    cdp = s.context.new_cdp_session(s.page)
    cdp.send("Profiler.enable")
    cdp.send("Profiler.setSamplingInterval", {"interval": 100})

    def profiled(code: str) -> tuple[float, float]:
        cdp.send("Profiler.start")
        started = time.perf_counter()
        s.page.evaluate(f"links => {{ {code}; }}", links)
        wall = time.perf_counter() - started
        profile = cdp.send("Profiler.stop")["profile"]
        idle = {node["id"] for node in profile["nodes"] if node["callFrame"]["functionName"] in ("(idle)", "(program)")}
        busy = sum(delta for sample, delta in zip(profile["samples"], profile["timeDeltas"]) if sample not in idle)
        return busy / 1000, wall * 1000

    for name, code in (("layout", "window.timed.graph.picture(links, 'Mill', 686)"), ("redraw", "window.timed.state.draw()")):
        profiled(code)
        runs = [profiled(code) for _ in range(10)]
        took, wall = max(run[0] for run in runs), max(run[1] for run in runs)
        print(f"     40 nodes, {name}: slowest {took:.1f} ms of script time, {wall:.1f} ms of wall time")
        assert 0 < took < 50 and wall < WALL_MS, (name, runs)
    assert nodes_of(s.page).count() == 40


def check_the_links_graph_says_its_counts_and_has_the_list_behind_it(site: Callable[..., Site]) -> None:
    """To a screen reader: one image named with the counts by kind, then
    the list of nodes. Wide, "As a list" shows the list; under 560 px the
    list comes first and "As a graph" shows the graph."""
    s = site(eight, page_world)
    page = s.page
    drawn(page)
    links = mill_links(page)
    dots = len(links["points"])
    image = graph_of(page).get_by_role("img")
    assert image.get_attribute("aria-label") == f"Mill's links: 1 project, 5 notes, 1 memory, 1 daily note, and {dots} notes one step further.", \
        image.get_attribute("aria-label")
    tree = graph_of(page).aria_snapshot()
    assert tree.index('img "') < tree.index("- list:"), tree
    band = page.locator("#app .links")
    band.get_by_role("button", name="As a list").click()
    band.locator(".link-groups").wait_for()
    assert not graph_of(page).is_visible() and focused(page) == f"links as graph {MILL}"
    band.get_by_role("button", name="As a graph").click()
    graph_of(page).locator("svg").wait_for()
    assert not band.locator(".link-groups").is_visible()
    narrow = site(eight, page_world, viewport={"width": 400, "height": 900})
    drawn_list = narrow.page
    go(drawn_list, MILL_PAGE)
    band = drawn_list.locator("#app .links")
    band.locator(".link-groups").wait_for()
    assert not graph_of(drawn_list).is_visible()
    band.get_by_role("button", name="As a graph").click()
    graph_of(drawn_list).locator("svg").wait_for()


def check_one_link_draws_the_project_and_its_node_centred(site: Callable[..., Site]) -> None:
    s = site(one, page_world)
    drawn(s.page)
    graph = boxes(graph_of(s.page))[0]
    parts = boxes(graph_of(s.page).locator(".node, .ring, .label"))
    left, right = min(box[0] for box in parts), max(box[2] for box in parts)
    top, bottom = min(box[1] for box in parts), max(box[3] for box in parts)
    assert abs((left + right) / 2 - (graph[0] + graph[2]) / 2) <= 2 and abs((top + bottom) / 2 - (graph[1] + graph[3]) / 2) <= 2, (graph, parts)


def check_two_notes_with_one_title_are_told_apart_by_their_folder(site: Callable[..., Site]) -> None:
    s = site(twins, page_world)
    drawn(s.page)
    names = nodes_of(s.page).evaluate_all("els => els.map(el => el.textContent)")
    assert sorted(names) == ["Sketch (Projects / Mill / Plans)", "Sketch (Projects / Mill / Yard)"], names
    band = s.page.locator("#app .links")
    band.get_by_role("button", name="As a list").click()
    assert sorted(band.locator(".link-groups a").all_text_contents()) == names and len(set(names)) == 2


def check_the_links_graph_reads_well_night_and_day(site: Callable[..., Site], shots: Path) -> None:
    """Axe finds nothing serious; nothing scrolls sideways. Shots of the 1,
    8 and 40 node worlds at 1280, 560 and 400 (400 as a graph and as the
    list it opens on), night and day."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        for world, called in ((one, "1"), (eight, "8"), (fifty_five, "40")):
            s = site(world, page_world, color_scheme=scheme)
            page = s.page
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                drawn(page) if width != 400 else go(page, MILL_PAGE)
                page.wait_for_timeout(100)
                fits(page, f"links {called} at {width}")
                no_findings(page)
                band = page.locator("#app .links")
                band.screenshot(path=shots / f"links-{name}-{called}-{width}.png")
                if width == 400:
                    band.get_by_role("button", name="As a graph").click()
                    graph_of(page).locator("svg").wait_for()
                    page.wait_for_timeout(100)
                    fits(page, f"links {called} as a graph at 400")
                    no_findings(page)
                    band.screenshot(path=shots / f"links-{name}-{called}-400-graph.png")
            page.set_viewport_size({"width": 1280, "height": 900})
            page.screenshot(path=shots / f"links-{name}-{called}-page-1280.png", full_page=True)
            s.close()


# --- v19/05: the peek ---------------------------------------------------------


def check_a_note_in_the_projects_links_opens_a_peek(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at=PROJECT)
    peeks(page, graph_of(page).get_by_role("link", name="Oven", exact=True), "Oven", "It stays hot for an hour.")
    page.locator("#app .links").get_by_role("button", name="As a list").click()
    peeks(page, page.locator("#app .link-groups").get_by_role("link", name="Oven", exact=True), "Oven", "It stays hot for an hour.")


def check_only_the_named_links_open_a_peek(site: Callable[..., Site]) -> None:
    """The rest go where they went (v19/05, eval 2): out of a project's
    facts, a project in its Links, a day of the Log, a draft's note, a search
    result that opens the Log."""
    def wordy(vault: Path) -> None:
        shop(vault)
        note = (vault / BAKERY).read_text(encoding="utf-8")
        ui_world.write(vault, BAKERY, note.replace("Each lost order costs a day.\n", "Each lost order costs a day.\n\nMore of the why.\n"))

    s = site(wordy, page_world)
    page = s.beside(SHOP)

    def goes(at: str, link: Callable[[Page], Locator], to: str, page: Page = page) -> None:
        go(page, at)
        link(page).click()
        page.wait_for_function("to => decodeURIComponent(location.hash).startsWith(to)", arg=to)
        assert peek_of(page).count() == 0, at

    goes(PROJECT, lambda page: page.get_by_role("link", name="Open the note"), f"#/note/{BAKERY}")
    goes(PROJECT, lambda page: page.get_by_role("link", name=re.compile(r"^The rest of \w+ in the note$")).first, f"#/note/{BAKERY}?at=")
    goes(PROJECT, lambda page: graph_of(page).get_by_role("link", name="Garden", exact=True), f"#/project/{GARDEN_NOTE}")
    goes("#/waiting", lambda page: page.locator("#app .item a[href^='#/note/']").first, "#/note/")
    goes("#/log", lambda page: page.locator("#log h2 a").first, "#/note/Daily/")
    theirs = s.beside("thread-bakery", "acme")
    goes("#/search/form", lambda page: page.locator(".hit").get_by_role("link", name="10 Mar").first, "#/log?day=2026-03-10", theirs)


# --- v19/03: the roadmap --------------------------------------------------------

LONG_EVIDENCE = "Every 🥖 oven kept its heat for two days: " + "an hour of `baking`, then a rest, " * 9 + "and the last loaf was as good as the first"
BOARD_ROW = "| {n:02d} | [step-{n:02d}](v5/tickets/{n:02d}/prd.md) | {status} | {depends} | {wave} |\n"
CLEAN_ROWS = "".join(BOARD_ROW.format(n=n, status=f"done: {LONG_EVIDENCE}" if n == 1 else "done: PR 9", depends="—" if n == 1 else "01", wave=1) for n in range(1, 14))


def specs(vault: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        ui_world.write(vault.parent / "code" / "Shop-Site", f"specs/{rel}", text)


def planned(vault: Path) -> None:
    """The Bakery's repo with a long version, a second one being built, one
    whose plan can't be read, one only the board names, and v10 after v9."""
    normal(vault)
    amendments = "".join(f"- 2026-03-{day:02d}: change {day}{', told at length' * (30 if day == 1 else 0)}.\n" for day in range(1, 11))
    specs(vault, {
        "board.md": page_world.SPECS["board.md"] + "\n## v5: Ovens, kept warm through a long winter night without anyone who looks after them\n\n"
                    "| # | Ticket | Status | Depends on | Wave |\n|---|---|---|---|---|\n" + CLEAN_ROWS
                    + BOARD_ROW.format(n=14, status="ready on `v5/build`", depends="01, `13`", wave=2) + "| 15 | too short |\n\n## v9: Named by the board alone\n",
        "v4/plan.md": "# v4: A plan without a status\n\n## Goal\n\nNot to be read.\n",
        "v5/plan.md": f"---\nstatus: building\nbuild: orchestrated\n---\n\n# v5: Ovens, kept warm through a long winter night without anyone who looks after them\n\n"
                      f"## Goal\n\nThe ovens stay warm.\n\n## Amendments\n\n{amendments}",
        "v10/plan.md": "---\nstatus: planning\n---\n\n# v10: Tarts\n\n## Goal\n\nTarts, too.\n"})


def shouted(vault: Path) -> None:
    """`Building`, as a person may write it."""
    normal(vault)
    specs(vault, {"v2/plan.md": page_world.SPECS["v2/plan.md"].replace("status: building", "status: Building")})


def built(vault: Path) -> None:
    """The Bakery's repo with every version done."""
    normal(vault)
    specs(vault, {rel: re.sub(r"(?m)^status: \w+$", "status: done", text) for rel, text in page_world.SPECS.items() if rel.endswith("plan.md")})


def roadmap_of(page: Page) -> Locator:
    return view_of(page).locator(".roadmap")


def version_of(page: Page, name: str) -> Locator:
    return roadmap_of(page).locator(".timeline > li").filter(has=page.locator(".version b", has_text=re.compile(f"^{name}$")))


def is_open(version: Locator) -> bool:
    return version.locator("details").evaluate("el => el.open")


def check_the_roadmap_opens_the_version_being_built(site: Callable[..., Site]) -> None:
    """After Threads, the newest version first, the one being built open with
    its goal, its waves and what changed; an earlier one opens on a click and
    both stay as they were left."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    roadmap_of(page).wait_for()
    order = page.evaluate("[...document.querySelectorAll('#app .work > section')].map(el => el.getAttribute('aria-label'))")
    assert order == ["Objectives", "Threads", "Roadmap"], order
    lines = said(roadmap_of(page).locator(".version"))
    assert lines == ["v3 Delivery PLANNING", "v2 Holiday menu BUILDING", "v1 Order form DONE"], lines
    assert [is_open(version_of(page, name)) for name in ("v3", "v2", "v1")] == [False, True, False]
    building = version_of(page, "v2")
    text = squeeze(building.locator("details > div").inner_text())
    assert text == ("The holiday cakes are on the page, with their prices. SEQUENTIAL BUILD WAVE 1 01 prices DONE PR 7, every price comes from one table "
                    "WAVE 2 02 menu-page BUILDING · AFTER 01 03 photos READY · AFTER 01 "
                    "AMENDMENTS 2026-03-09: the photos come last, since the baker takes them on Friday."), text
    first = version_of(page, "v1")
    first.locator("summary").click()
    first.get_by_text("A customer orders a cake for pickup.").wait_for()
    assert said(first.locator(".tickets li")) == ["01 form DONE PR 3", "02 mail DONE PR 4"] and "WAVE" not in first.inner_text().upper()
    assert is_open(building)
    building.locator("summary").click()
    poll(page)
    page.wait_for_timeout(500)
    assert is_open(first) and not is_open(building)
    go(page, "#/memories")
    go(page, PROJECT)
    roadmap_of(page).wait_for()
    page.wait_for_timeout(300)
    assert is_open(version_of(page, "v1")) and not is_open(version_of(page, "v2"))


def check_only_a_version_being_built_has_the_filled_dot(site: Callable[..., Site]) -> None:
    """With none being built the newest one opens, and nothing says it is
    being built."""
    filled = "[...document.querySelectorAll('#app .roadmap .timeline > li.now .version b')].map(el => el.textContent)"
    for vault, opened, building in ((shouted, "v2", ["v2"]), (built, "v3", [])):
        page = site(vault, page_world).page
        go(page, PROJECT)
        roadmap_of(page).wait_for()
        assert is_open(version_of(page, opened)) and page.evaluate(filled) == building, (opened, page.evaluate(filled))


def check_a_long_roadmap_is_cut_and_shows_the_rest_on_a_click(site: Callable[..., Site]) -> None:
    s = site(planned, page_world)
    page = s.page
    go(page, PROJECT)
    roadmap_of(page).wait_for()
    names = [row.split()[0] for row in said(roadmap_of(page).locator(".version"))]
    assert names == ["v10", "v9", "v5", "v4", "v3", "v2", "v1"], names
    assert [name for name in ("v10", "v5", "v3", "v2", "v1") if is_open(version_of(page, name))] == ["v5", "v2"]
    assert said(version_of(page, "v4").locator(".version")) == ["v4 A plan without a status Couldn't be read"]
    for name in ("v4", "v9"):
        assert version_of(page, name).locator("details").count() == 0, name
    assert "Not to be read" not in roadmap_of(page).text_content()
    long = version_of(page, "v5")
    rows, changes = long.locator(".tickets").first.locator("li"), long.locator(".amendments li")
    assert (rows.count(), changes.count()) == (12, 8)
    evidence, whole = rows.first.locator(".evidence"), LONG_EVIDENCE.replace("`", "")
    assert evidence.inner_text() == whole[:160].rstrip() + "…" and evidence.get_attribute("title") == whole, evidence.inner_text()
    assert squeeze(rows.nth(1).inner_text()) == "02 step-02 DONE PR 9" and rows.nth(1).locator(".evidence").get_attribute("title") is None
    assert [change.get_by_role("button", name="More", exact=True).count() for change in changes.all()] == [1] + [0] * 7
    long.get_by_role("button", name="1 more").click()
    assert (rows.count(), changes.count(), long.get_by_role("button", name="1 more").count()) == (13, 8, 0)
    assert focused(page), "the focus was lost with the button"
    long.get_by_role("button", name="2 more").click()
    assert changes.count() == 10
    long.get_by_text("1 row couldn't be read", exact=True).wait_for()
    assert squeeze(long.locator(".tickets").nth(1).locator("li").inner_text()) == "14 step-14 READY ON V5/BUILD · AFTER 01, 13"


def check_a_project_without_a_roadmap_says_why(site: Callable[..., Site]) -> None:
    """No `repo:`: no section. A repo that isn't here, one that plans
    nothing, a board that isn't text and a failure each say so, with the rest
    of the page as it is; a failure can be asked again."""
    def without(vault: Path) -> None:
        shutil.rmtree(vault.parent / "code" / "Shop-Site" / "specs")

    def moved(vault: Path) -> None:
        ui_world.write(vault, BAKERY, (vault / BAKERY).read_text(encoding="utf-8").replace("repo: Shop-Site", "repo: Shop-Gone"))

    s = site(normal, page_world)
    with s.page.expect_response("**/api/roadmap") as answered:
        go(s.page, f"#/project/{GARDEN_NOTE}")
    assert answered.value.json() == {"roadmap": None}
    s.page.wait_for_timeout(200)
    view_of(s.page).get_by_role("heading", name="Threads").wait_for()
    assert roadmap_of(s.page).count() == 0
    s.close()
    for change, words in ((moved, "The repo isn't on this machine."), (without, "No roadmap yet.")):
        s = site(change, page_world)
        go(s.page, PROJECT)
        roadmap_of(s.page).get_by_text(words, exact=True).wait_for()
        assert roadmap_of(s.page).locator(".timeline").count() == 0
        s.close()
    s = site(lambda vault: (vault.parent / "code/Shop-Site/specs/board.md").write_bytes(b"\xff"), page_world)
    go(s.page, PROJECT)
    version_of(s.page, "v2").get_by_text("The holiday cakes are on the page").wait_for()
    roadmap_of(s.page).get_by_text("The board couldn't be read.", exact=True).wait_for()
    shutil.rmtree(s.vault.parent / "code/Shop-Site/specs/v1")
    shutil.rmtree(s.vault.parent / "code/Shop-Site/specs/v2")
    shutil.rmtree(s.vault.parent / "code/Shop-Site/specs/v3")
    go(s.page, "#/memories")
    go(s.page, PROJECT)
    soon(s.page, lambda: roadmap_of(s.page).locator(".timeline").count() == 0)
    assert squeeze(roadmap_of(s.page).inner_text()).upper() == "ROADMAP THE BOARD COULDN'T BE READ."
    s.close()
    s = site(normal, page_world)
    s.page.route("**/api/roadmap", lambda route: route.fulfill(status=503, json={"error": "The vault is busy."}))
    go(s.page, PROJECT)
    roadmap_of(s.page).get_by_text("The roadmap couldn't be read: The vault is busy.", exact=True).wait_for()
    objective(s.page, "Holiday menu page").wait_for()
    s.page.unroute("**/api/roadmap")
    roadmap_of(s.page).get_by_role("button", name="Try again").click()
    version_of(s.page, "v2").wait_for()
    assert "couldn't be read" not in roadmap_of(s.page).inner_text()
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


def check_the_roadmap_is_asked_once_a_visit_and_once_a_minute(site: Callable[..., Site]) -> None:
    """A project that changed, a tab shown again and an older Activity page
    leave the roadmap; until its answer nothing is drawn. One that comes once
    the view was left counts for no minute."""
    s = site(busy, page_world)
    page, asked = s.page, []
    page.on("request", lambda request: asked.append(request.url.rpartition("/")[2]))
    held: list[Route] = []
    page.route("**/api/roadmap", held.append)
    go(page, PROJECT)
    view_of(page).wait_for()
    soon(page, lambda: len(held) == 1)
    assert roadmap_of(page).count() == 0 and page.locator("#app").get_attribute("aria-busy") == "false"
    held[0].continue_()
    roadmap_of(page).wait_for()
    for again, route in ((lambda: poll(page), "project"), (lambda: poll(page), "project"), (lambda: come_back(page), "changes"),
                         (view_of(page).locator(".earlier button").click, "project")):
        before = asked.count(route)
        again()
        soon(page, lambda before=before, route=route: asked.count(route) > before)
        page.wait_for_timeout(100)
    assert asked.count("roadmap") == 1, asked
    page.clock.fast_forward(60_000)
    soon(page, lambda: len(held) == 2)
    go(page, "#/memories")
    with page.expect_response("**/api/roadmap") as late:
        held[1].continue_()
    late.value.finished()
    news: list[Route] = []
    page.route("**/api/changes", news.append)
    page.clock.fast_forward(60_000)
    soon(page, lambda: len(news) > 0)
    go(page, PROJECT)
    soon(page, lambda: len(held) >= 3)
    page.unroute("**/api/changes")
    with page.expect_response("**/api/changes"):
        news[-1].continue_()
    page.wait_for_timeout(300)
    assert asked.count("roadmap") == 3, "an answer that came after its view was left has it asked twice"
    held[2].continue_()
    roadmap_of(page).wait_for()


def check_a_work_account_sees_the_roadmap_of_its_own_repo(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    theirs = s.beside("thread-bakery", "acme", at=PROJECT)
    version_of(theirs, "v2").get_by_text("menu-page").wait_for()


HEIGHTS = """() => Object.fromEntries([...document.querySelectorAll(".timeline .version")]
    .map(line => [line.querySelector("b").textContent, line.getBoundingClientRect().height]))"""
"""Each version's line, measured in one step: a redraw can take a line away
between finding and measuring it."""


def check_the_roadmap_reads_well_wide_and_narrow(site: Callable[..., Site], shots: Path) -> None:
    """Every version open and nothing cut: axe finds nothing serious, night
    and day, nothing scrolls sideways, and a closed version is one line."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(planned, page_world, color_scheme=scheme)
        page = s.page
        go(page, PROJECT)
        roadmap_of(page).wait_for()
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(80)
            version_of(page, "v5").locator("summary").click()
            high = page.evaluate(HEIGHTS)
            assert 0 < high["v5"] <= high["v10"] + 1, (width, high)
            version_of(page, "v5").locator("summary").click()
            fits(page, f"roadmap at {width}")
            no_findings(page)
            roadmap_of(page).screenshot(path=shots / f"roadmap-{name}-{width}.png")
        s.close()


# --- v20/05: the inputs ----------------------------------------------------------

CLOSING = "Reads by subagents are counted apart. A search in a file counts as reading it."


def declaring(vault: Path) -> None:
    """`page_world.declare_inputs` beside a long Oven note, which `talk` and
    acme's session read."""
    shop(vault)
    page_world.declare_inputs(vault)


def target(said: str, kind: str = "repo", read: int = 0, by_subagent: int = 0, **more: object) -> dict:
    return {"said": said, "kind": kind, "read": read, "by_subagent": by_subagent, **more}


def told(state: str = "ready", **more: object) -> dict:
    """An answer with every kind of row in it."""
    return {
        "state": state, "done": 109, "of": 109, "days": 30, "sessions": 109, "repo": "here", "more": 2, "inputs": [
            {"label": "always", "why": "what holds in **every** session", "matched": 109, "targets": [
                target("`README.md`", read=30, tokens=22_852), target("[[Oven|the oven]]", "note", 1, path=OVEN, tokens=110)]},
            {"label": "when planning, version, backlog", "why": "", "matched": 60, "targets": [
                target("`specs/vN/plan.md`", read=38, tokens=6_100), target("`WHY.md`", tokens=6_000),
                target("`a/path/no-one/ever/shortened/because-it-names/what-is-in-it/and-goes-on/for-longer-than-a-phone-is-wide.md`", missing=True),
                target("[[Nowhere]]", "note", missing=True)]},
            {"label": "when frost", "why": "", "matched": 2, "targets": [target("`docs/frost.md`", tokens=900)]},
            {"label": "when moon", "why": "", "matched": 0, "targets": [target("`docs/moon.md`", tokens=900)]},
            {"label": "when form", "why": "just words", "matched": 1, "targets": []}],
        "undeclared": [{"name": "Oven", "path": OVEN, "sessions": 16, "tokens": 110},
                       *({"name": f"docs/page-{n}.md", "sessions": 10 - n, "tokens": 1500} for n in range(7))], **more}


def inputs_of(page: Page) -> Locator:
    return view_of(page).locator(".inputs")


def tells(page: Page, *answers: dict | None) -> list[str]:
    """The server's answers to `/api/inputs`, the last one again and again.
    They stand in for what a vault with many sessions says. Gives the
    requests so far."""
    asked: list[str] = []

    def handle(route: Route) -> None:
        asked.append(route.request.post_data or "")
        route.fulfill(json={"inputs": answers[min(len(asked), len(answers)) - 1]})

    page.route("**/api/inputs", handle)
    return asked


def check_the_inputs_show_what_the_sessions_read(site: Callable[..., Site]) -> None:
    """From the note and the transcripts themselves. A note opens the peek,
    a repo's file is text."""
    s = site(declaring, page_world)
    page = s.page
    go(page, PROJECT)
    inputs_of(page).get_by_text("in 4 sessions").wait_for()
    order = page.evaluate("[...document.querySelectorAll('#app .work > section')].map(el => el.getAttribute('aria-label'))")
    assert order == ["Objectives", "Threads", "Roadmap", "Inputs"], order
    assert squeeze(inputs_of(page).locator(".head").inner_text()).upper() == "INPUTS LAST 30 DAYS, 6 SESSIONS"
    rows = [row.lower() for row in said(inputs_of(page).locator(".declared > li"))]
    assert rows == [
        "always how it bakes the oven read in 2 of 6 matching sessions ≈561 tokens",
        "when planning, version specs/vn/plan.md read in 2 of 3 matching sessions ≈23 tokens specs/board.md never read ≈137 tokens "
        "why.md never read ≈6k tokens nowhere no such note",
        "when frost no session matched readme.md not in the repo"], rows
    assert [row.lower() for row in said(inputs_of(page).locator(".undeclared li"))] == ["docs/ovens.md in 4 sessions ≈2k tokens"]
    inputs_of(page).get_by_text(CLOSING, exact=True).wait_for()
    links = inputs_of(page).get_by_role("link")
    assert inner_texts(links) == ["the oven"]
    peeks(page, links.first, "Oven", "how the oven behaves in winter")


def check_inputs_say_never_read_only_once_every_session_was(site: Callable[..., Site]) -> None:
    """Until then the page asks every two seconds, and no longer once it is
    ready or the view is left."""
    s = site(shop, page_world)
    page = s.page
    asked = tells(page, told("reading", done=40), told("reading", done=80), told())
    go(page, PROJECT)
    inputs_of(page).get_by_text("Reading sessions: 40 of 109", exact=True).wait_for()
    text = squeeze(inputs_of(page).inner_text()).lower()
    for words in ("specs/vn/plan.md", "≈6k tokens", "no such note", "not in the repo", "just words"):
        assert words in text, (words, text)
    for words in ("read in", "never read", "matched", "session yet", "read often", "in 16 sessions", "last 30 days"):
        assert words not in text, (words, text)
    inputs_of(page).get_by_text("Reading sessions: 80 of 109", exact=True).wait_for()
    inputs_of(page).get_by_text("never read").wait_for()
    assert "reading sessions" not in inputs_of(page).inner_text().lower() and len(asked) == 3, asked
    page.clock.fast_forward(5_000)
    page.wait_for_timeout(200)
    assert len(asked) == 3, asked
    page.unroute("**/api/inputs")
    asked = tells(page, told("reading", done=40))
    go(page, "#/memories")
    go(page, PROJECT)
    inputs_of(page).get_by_text("Reading sessions: 40 of 109", exact=True).wait_for()
    go(page, "#/memories")
    before = len(asked)
    page.clock.fast_forward(5_000)
    page.wait_for_timeout(200)
    assert len(asked) == before, asked


ALONE = [{"label": "always", "why": "", "matched": 60, "targets": [
    target("`a.md`", read=9, by_subagent=4), target("`b.md`", by_subagent=1), target("`c.md`"), target("`d.md`", read=9)]},
    {"label": "when frost", "why": "", "matched": 1, "targets": [target("`e.md`", by_subagent=1), target("`f.md`")]}]
"""Inputs that a subagent alone read, beside the session and instead of it."""


def check_each_state_of_the_inputs_says_what_it_is(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.page

    def shows(given: dict) -> tuple[list[str], str]:
        page.unroute("**/api/inputs")
        tells(page, given)
        go(page, "#/memories")
        with page.expect_response("**/api/inputs"):
            go(page, PROJECT)
        page.wait_for_timeout(200)
        return [row.lower() for row in said(inputs_of(page).locator(".declared > li"))], squeeze(inputs_of(page).inner_text()).lower()

    rows, text = shows(told())
    assert rows[0] == "always what holds in every session readme.md read in 30 of 109 matching sessions ≈23k tokens the oven read in 1 of 109 matching sessions ≈110 tokens"
    assert "specs/vn/plan.md read in 38 of 60 matching sessions ≈6k tokens why.md never read ≈6k tokens" in rows[1], rows[1]
    assert rows[1].endswith("wide.md not in the repo nowhere no such note"), rows[1]
    assert rows[2:] == ["when frost docs/frost.md read in 0 of 2 matching sessions ≈900 tokens",
                        "when moon no session matched docs/moon.md ≈900 tokens", "when form just words"], rows[2:]
    assert "last 30 days, 109 sessions" in text and "read often, not declared oven in 16 sessions ≈110 tokens" in text, text
    assert text.endswith(f"docs/page-6.md in 4 sessions ≈2k tokens 2 more {CLOSING.lower()}"), text
    rows, text = shows(told(inputs=[]))
    assert rows == [] and "this note declares no inputs. read often, not declared oven" in text, text
    rows, text = shows(told(sessions=0, done=0, of=0, undeclared=[], more=0, inputs=[{**one, "matched": 0} for one in told()["inputs"]]))
    assert [row.count("no session yet") for row in rows] == [1] * 5 and "matched" not in text and "read often" not in text, text
    away = [{"label": "always", "why": "", "matched": 109, "targets": [target("`README.md`", read=30)]}]
    rows, text = shows(told(repo="away", inputs=away))
    assert rows == ["always readme.md read in 30 of 109 matching sessions"] and "the repo isn't on this machine." in text, text
    rows, _ = shows(told(inputs=ALONE))
    assert rows == ["always a.md read in 9 of 60 matching sessions, by a subagent alone in 4 more b.md read by a subagent alone in 1 of 60 matching sessions "
                    "c.md never read d.md read in 9 of 60 matching sessions",
                    "when frost e.md read by a subagent alone in 1 of 1 matching session f.md read in 0 of 1 matching session"], rows
    assert "isn't on this machine" not in shows(told())[1]
    page.unroute("**/api/inputs")
    tells(page, None)
    go(page, "#/memories")
    with page.expect_response("**/api/inputs"):
        go(page, PROJECT)
    page.wait_for_timeout(200)
    assert inputs_of(page).count() == 0
    page.unroute("**/api/inputs")
    page.route("**/api/inputs", lambda route: route.fulfill(status=503, json={"error": "The vault is busy."}))
    go(page, "#/memories")
    go(page, PROJECT)
    inputs_of(page).get_by_text("The inputs couldn't be read: The vault is busy.", exact=True).wait_for()
    objective(page, "Holiday menu page").wait_for()
    roadmap_of(page).wait_for()
    page.unroute("**/api/inputs")
    tells(page, told())
    inputs_of(page).get_by_role("button", name="Try again").click()
    inputs_of(page).get_by_text("never read").wait_for()
    assert "couldn't be read" not in inputs_of(page).inner_text()
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


def check_the_inputs_are_asked_once_a_visit_and_once_a_minute(site: Callable[..., Site]) -> None:
    """The home poll asks for the project and leaves the inputs; until their
    answer nothing is drawn."""
    s = site(declaring, page_world)
    page, asked = s.page, []
    page.on("request", lambda request: asked.append(request.url.rpartition("/")[2]))
    held: list[Route] = []
    page.route("**/api/inputs", held.append)
    go(page, PROJECT)
    roadmap_of(page).wait_for()
    soon(page, lambda: len(held) == 1)
    assert inputs_of(page).count() == 0 and page.locator("#app").get_attribute("aria-busy") == "false"
    held[0].fulfill(json={"inputs": told()})
    inputs_of(page).wait_for()
    for _ in range(2):
        before = asked.count("project")
        poll(page)
        soon(page, lambda before=before: asked.count("project") > before)
        page.wait_for_timeout(100)
    assert asked.count("inputs") == 1, asked
    page.unroute("**/api/inputs")
    tells(page, told())
    page.clock.fast_forward(60_000)
    soon(page, lambda: asked.count("inputs") == 2)
    go(page, "#/memories")
    page.clock.fast_forward(60_000)
    go(page, PROJECT)
    soon(page, lambda: asked.count("inputs") == 3)


def check_the_inputs_stay_when_a_later_look_fails(site: Callable[..., Site]) -> None:
    """An answer that didn't come takes nothing from the list. One that
    refuses it does: the project may be somebody else's by now."""
    s = site(shop, page_world)
    page = s.page
    tells(page, told())
    go(page, PROJECT)
    rows = inputs_of(page).locator(".declared > li")
    rows.first.wait_for()
    shown = rows.count()

    def then(status: int) -> None:
        page.unroute("**/api/inputs")
        page.route("**/api/inputs", lambda route: route.fulfill(status=status, json={"error": "The disk is full."}))
        page.clock.fast_forward(60_000)
        inputs_of(page).get_by_text("The inputs couldn't be read: The disk is full.", exact=True).wait_for()

    then(500)
    assert shown == rows.count() == 5
    page.unroute("**/api/inputs")
    tells(page, told())
    page.clock.fast_forward(5_000)
    inputs_of(page).get_by_text("couldn't be read").wait_for(state="hidden")
    then(404)
    assert rows.count() == 0
    s.trouble[:] = [text for text in s.trouble if "500" not in text and "404" not in text]


def check_the_inputs_read_well_wide_and_narrow(site: Callable[..., Site], shots: Path) -> None:
    """Night and day axe finds nothing serious, nothing scrolls sideways,
    and nothing in the section is red but the mark every section's name has.
    It looks once the page is at rest, and the page's next question, which it
    has while the inputs are read, gets no answer: a section that is drawn
    anew while its picture is taken fails the picture."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(shop, page_world, color_scheme=scheme)
        page = s.page
        for state, given in (("", told()), ("-reading", told("reading", done=40)), ("-none", told(inputs=[])), ("-alone", told(inputs=ALONE))):
            page.unroute("**/api/inputs")
            tells(page, given)
            go(page, "#/memories")
            with page.expect_response("**/api/inputs"):
                go(page, PROJECT)
            inputs_of(page).wait_for()
            page.unroute("**/api/inputs")
            page.route("**/api/inputs", lambda route: None)
            settled(page)
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(80)
                fits(page, f"inputs{state} at {width}")
                no_findings(page)
                inside = "el => el.scrollWidth <= el.clientWidth"
                assert all(row.evaluate(inside) for row in inputs_of(page).locator("li").all()), width
                assert [use for use in red_uses(page) if re.search(r"\.(inputs|declared|undeclared|file)\b", use["at"])] == []
                inputs_of(page).screenshot(path=shots / f"inputs{state}-{name}-{width}.png")
        s.close()


def check_a_project_whose_note_is_deleted_says_so(site: Callable[..., Site]) -> None:
    """While it is open, and without a load: there is nothing to load. A note
    that comes back is shown again."""
    s = site(shop, page_world)
    page = s.page
    go(page, PROJECT)
    exactly(page, "Holiday menu page").wait_for()
    page.wait_for_timeout(WITHIN + 500)
    asked, text = requests_of(page), note_of(s)
    (s.vault / BAKERY).unlink()
    page.get_by_text("Nothing is at this address").wait_for(timeout=WITHIN)
    title(page, "No such page")
    assert "/api/project" not in {path for _, path in asked}, asked
    page.wait_for_timeout(WITHIN)
    (s.vault / BAKERY).write_text(text, encoding="utf-8", newline="\n")
    exactly(page, "Holiday menu page").wait_for(timeout=WITHIN)



THEIRS = "This is gone. Your text is still here to copy."


def fields_with(page: Page, words: str) -> int:
    """How many fields in the view hold `words`."""
    return page.evaluate("words => [...document.querySelectorAll('#app input, #app textarea')].filter(el => el.value === words && el.offsetParent).length", words)


def check_a_text_stays_when_its_projects_note_is_deleted(site: Callable[..., Site]) -> None:
    """Half an objective, typed and left. It can be copied, given up, and is
    back in its place with the note."""
    s = site(shop, page_world)
    page, note = s.page, s.vault / BAKERY
    go(page, PROJECT)
    settled(page)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Half a thought")
    text = note.read_text(encoding="utf-8")
    note.unlink()
    page.wait_for_timeout(WITHIN + 500)
    assert page.get_by_label("New objective").input_value() == "Half a thought"
    page.get_by_role("button", name="Cancel").focus()
    page.get_by_text("Nothing is at this address").wait_for(timeout=WITHIN)
    page.get_by_text(THEIRS).wait_for(timeout=1_000)
    assert fields_with(page, "Half a thought") == 1
    parts = page.locator("#app > *").evaluate_all("els => els.map(el => el.getBoundingClientRect()).map(({top, bottom}) => [top, bottom])")
    assert max(below[0] - above[1] for above, below in pairwise(parts)) <= 24 and max(bottom - top for top, bottom in parts) < 200, parts
    no_findings(page)
    note.write_text(text, encoding="utf-8", newline="\n")
    page.get_by_label("New objective").wait_for(timeout=2 * WITHIN)
    assert page.get_by_label("New objective").input_value() == "Half a thought"
    note.unlink()
    page.get_by_text(THEIRS).wait_for(timeout=2 * WITHIN)
    page.get_by_role("button", name="Close").click()
    page.get_by_text(THEIRS).wait_for(state="hidden", timeout=1_000)


def check_a_text_stays_when_the_project_loses_its_objectives(site: Callable[..., Site]) -> None:
    """The note stays and the heading they stood under goes."""
    s = site(shop, page_world)
    page, note = s.page, s.vault / BAKERY
    go(page, PROJECT)
    settled(page)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Half a thought")
    page.get_by_role("button", name="Cancel").focus()
    text = note.read_text(encoding="utf-8")
    note.write_text(text[:text.index("## Objectives")] + text[text.index("## Decisions"):], encoding="utf-8", newline="\n")
    exactly(page, "Holiday menu page").wait_for(state="hidden", timeout=2 * WITHIN)
    assert fields_with(page, "Half a thought") == 1


def check_a_draft_that_is_edited_keeps_its_place_on_the_project(site: Callable[..., Site]) -> None:
    """The project's panel shows the first thing that waits. Something more
    pressing comes while a draft is edited there: the draft stays until the
    person is done with it. Handled elsewhere, its text is still there."""
    s = site(shop, page_world)
    page, note, daily = s.page, s.vault / GARDEN_NOTE, s.vault / MARCH_10
    go(page, f"#/project/{GARDEN_NOTE}")
    settled(page)
    card = page.locator("#app .first-wait")
    card.get_by_role("button", name="Edit").click()
    page.get_by_label("Outcome").fill("42 photos")
    card.get_by_role("button", name="Cancel").focus()
    note.write_text(re.sub("^blocked:.*$", "blocked: No rain yet", note.read_text(encoding="utf-8"), flags=re.MULTILINE), encoding="utf-8", newline="\n")
    page.wait_for_timeout(WITHIN + 500)
    assert fields_with(page, "42 photos") == 1 and "Draft Log line" in (card.text_content() or ""), card.text_content()
    lines = daily.read_text(encoding="utf-8")
    daily.write_text(re.sub(r"^.*Labelled the photos.*\n", "", lines, flags=re.MULTILINE), encoding="utf-8", newline="\n")
    page.get_by_text(THEIRS).wait_for(timeout=2 * WITHIN)
    assert fields_with(page, "42 photos") == 1
    page.locator("#app .first-wait", has_text="No rain yet").wait_for(timeout=1_000)


def check_a_button_of_the_projects_card_stays_under_the_focus(site: Callable[..., Site]) -> None:
    """The next Enter is for the draft a person stands on, not for what came
    in its place."""
    s = site(shop, page_world)
    page, note = s.page, s.vault / GARDEN_NOTE
    go(page, f"#/project/{GARDEN_NOTE}")
    settled(page)
    card = page.locator("#app .first-wait")
    card.get_by_role("button", name="Approve").focus()
    note.write_text(re.sub("^blocked:.*$", "blocked: No rain yet", note.read_text(encoding="utf-8"), flags=re.MULTILINE), encoding="utf-8", newline="\n")
    page.wait_for_timeout(WITHIN + 500)
    assert focused(page) == "approve d2" and "Labelled the photos" in (card.text_content() or ""), (focused(page), card.text_content())
    page.get_by_role("link", name="Open the note").first.focus()
    page.locator("#app .first-wait", has_text="No rain yet").wait_for(timeout=WITHIN)


# --- the groups of T3 Code (v22/07) ----------------------------------------------------------


def check_a_project_shows_its_own_threads_of_a_group(site: Callable[..., Site], shots: Path) -> None:
    """The Bakery's page counts the Bakery's, says how many are elsewhere at
    the end of the open row, and opens it for Home too."""
    s = site(baking, page_world)
    page = s.page
    go(page, "#/project/01-Projects/Bakery/Bakery.md")
    row = group(page)
    row.locator(".where", has_text="3 threads").wait_for(timeout=8_000)
    assert "elsewhere" not in row.inner_text() and "other projects" not in row.inner_text()
    folds(page).click()
    row.locator("h4").first.wait_for()
    assert inner_texts(row.locator("h4")) == ["Mix the dough", "Score the crust"]
    assert row.locator("> p").last.inner_text() == "1 more in other projects"
    row.get_by_role("button", name="1 more open").click()
    assert inner_texts(row.locator(".others a")) == ["Order the flour"]
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(50)
            fits(page, "a project's group")
            page.screenshot(path=shots / f"project-group-{'day' if scheme == 'light' else 'night'}-{width}.png", full_page=True)
        no_findings(page)
    page.set_viewport_size({"width": 1280, "height": 900})
    go(page, "#/project/01-Projects/Garden/Garden.md")
    group(page).locator(".where", has_text="1 thread").wait_for(timeout=8_000)
    assert squeeze(group(page).locator("> p").last.inner_text()) == "3 more in other projects", group(page).inner_text()
    go(page, "#/")
    folds(page).wait_for()
    assert is_unfolded(page), "it is one group, wherever it was opened"


# --- open counts, one face for labels, and two ticks at once (v25/06) ----------------------

CELLAR = "01-Projects/Cellar/Cellar.md"


def trays(vault: Path) -> None:
    """The Bakery with 20 objectives open and 4 done, the Cellar with 30 done,
    and the Kiln without any."""
    kiln(vault)
    ui_world.write(vault, CELLAR, "---\ntype: project\n---\n\n# Cellar\n\n## Objectives\n" + "".join(f"- [x] Shelf {n}\n" for n in range(30)))
    normal(vault)
    write_objectives(vault, "- [ ] Holiday menu page\n", "- [ ] Holiday menu page\n" + "".join(f"- [ ] Tray {n}\n" for n in range(18)) + "".join(f"- [x] Cake {n}\n" for n in range(3)))


def check_what_is_open_is_counted_and_not_the_share_done(site: Callable[..., Site]) -> None:
    """The same number in the sidebar, the project's band and its head, with
    no bar. 0 where all are done, and nothing where a note has none."""
    s = site(trays, page_world)
    page = s.page
    rail = page.locator("#rail .projects")
    rail.locator("li").first.wait_for()
    assert squeeze(rail.locator(".rail-label").inner_text()).upper() == "PROJECTS OPEN", rail.locator(".rail-label").inner_text()
    for name, at, count, band in (("Bakery", BAKERY, "20 open", "20"), ("Cellar", CELLAR, "0 open", "0"), ("Kiln", KILN, None, "None")):
        row = rail.locator("li", has_text=name)
        counts = [count.upper()] if count else []
        assert said(row.locator(".count")) == counts, (name, row.inner_text())
        if count:
            assert row.get_by_role("link", name=re.compile(rf"{count}$")).count() == 1, name
        go(page, f"#/project/{at}")
        view_of(page).locator(".goals").wait_for()
        assert open_of(page) == band, (name, open_of(page))
        assert said(view_of(page).locator(".goals .head .mono")) == counts, name
    go(page, PROJECT)
    view_of(page).get_by_role("button", name="1 more", exact=True).wait_for()
    shares = {}
    for at in ALL_VIEWS:
        go(page, at)
        page.wait_for_timeout(100)
        found = re.findall(r"\b\d+ ?(?:of|/) ?(?:24|30)\b", page.locator("body").inner_text(), re.IGNORECASE)
        if found or page.locator(".mini, .progress").count():
            shares[at] = found
    assert not shares, shares
    not_found(s)


def check_a_projects_small_labels_have_one_face(site: Callable[..., Site]) -> None:
    """Under a long list, in a head and in the activity, where they are
    buttons and links."""
    def long(vault: Path) -> None:
        planned(vault)
        note = vault / BAKERY
        old = "".join(f"- 2025-01-{1 + n:02}: old way number {n}. Why: it was at hand.\n" for n in range(20))
        note.write_text(note.read_text(encoding="utf-8").replace("## Decisions\n", f"## Decisions\n{old}"), encoding="utf-8")
        ui_world.daily(vault, "2026-03-08", "".join(f"- [[Bakery]] Older line {i} (manual)\n" for i in range(25)))

    page = site(long, page_world).page
    go(page, PROJECT)
    roadmap_of(page).wait_for()
    version_of(page, "v5").locator("summary").click()
    faces = labels_of(page)
    pressed = " ".join(faces["pressed"])
    assert re.search(r"\d+ earlier", pressed) and re.search(r"\d+ more", pressed) and "Open the note" in pressed, pressed
    assert not faces["wrong"], faces["wrong"]


WATCHED = """names => {
  window.unticked = [];
  window.looks = 0;
  setInterval(() => {
    for (const row of document.querySelectorAll('.objective')) {
      const name = names.find(name => row.textContent.includes(name));
      if (!name) continue;
      window.looks++;
      if (!row.querySelector('input').checked) window.unticked.push(name);
    }
  }, 20);
}"""


def check_two_objectives_ticked_at_once_keep_their_ticks(site: Callable[..., Site]) -> None:
    """Each from its press until its own answer, in whichever order the two
    come, also when the list is read in between and when the view was left
    and opened again. The boxes are looked at every 20 ms."""
    both = ("Holiday menu page", "Photos of the cakes")
    lost = []
    for first, away in ((0, False), (1, False), (0, True), (1, True)):
        s = site(normal, page_world)
        page = s.page
        go(page, PROJECT)
        held: list[Route] = []
        page.route("**/api/objectives", changes_to(held))
        boxes = [objective(page, name).get_by_role("checkbox") for name in both]
        for n, box in enumerate(boxes):
            box.click()
            soon(page, lambda n=n, held=held: len(held) == n + 1)
        page.evaluate(WATCHED, list(both))
        poll(page)
        if away:
            go(page, "#/memories")
            go(page, PROJECT)
            view_of(page).locator(".goals").wait_for()
        held[first].continue_()
        soon(page, lambda s=s, first=first: f"- [x] {both[first]}" in note_of(s))
        poll(page)
        page.wait_for_timeout(600)
        other = boxes[1 - first]
        kept = (other.is_checked(), other.get_attribute("aria-disabled"))
        held[1 - first].continue_()
        soon(page, lambda s=s, first=first: f"- [x] {both[1 - first]}" in note_of(s))
        page.wait_for_timeout(600)
        looks, unticked = page.evaluate("[window.looks, [...new Set(window.unticked)]]")
        assert looks > 40, looks
        if unticked or kept != (True, "true") or not all(box.is_checked() for box in boxes):
            lost.append(f"the answer to {both[first]} first{', view left' if away else ''}: {unticked or 'none'} stood without its tick, the other {kept}")
        soon(page, lambda boxes=boxes: all(box.get_attribute("aria-disabled") is None for box in boxes))
        s.close()
    assert not lost, "\n".join(lost)


def check_a_tick_that_is_written_but_not_answered_takes_no_second_press(site: Callable[..., Site]) -> None:
    """The list that is read in between has the objective on another line,
    as done: its box keeps the tick there, and a press sends nothing."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    held: list[Route] = []
    page.route("**/api/objectives", changes_to(held))
    menu = objective(page, "Holiday menu page").get_by_role("checkbox")
    menu.click()
    soon(page, lambda: len(held) == 1)
    written = held[0].fetch()
    assert "- [x] Holiday menu page" in note_of(s)
    poll(page)
    page.wait_for_timeout(600)
    menu.click(force=True)
    page.wait_for_timeout(300)
    kept = (len(held), menu.is_checked(), menu.get_attribute("aria-disabled"))
    assert kept == (1, True, "true"), kept
    held[0].fulfill(response=written)
    toast(page, "Ticked.")
    soon(page, lambda: menu.is_checked() and menu.get_attribute("aria-disabled") is None)


def check_undo_before_the_list_was_read_again_empties_the_box(site: Callable[..., Site]) -> None:
    """At the press, not at its answer: the box still stands for the line as
    it was before the tick."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    menu = objective(page, "Holiday menu page").get_by_role("checkbox")
    menu.wait_for()
    reads: list[Route] = []
    holds = [True]
    page.route(re.compile(r"/api/project(\?|$)"), lambda route: reads.append(route) if holds[0] else route.continue_())
    menu.click()
    undo = toast(page, "Ticked.").get_by_role("button", name="Undo")
    held: list[Route] = []
    page.route("**/api/objectives", changes_to(held))
    undo.click()
    soon(page, lambda: len(held) == 1)
    assert not menu.is_checked()
    held[0].continue_()
    toast(page, "Unticked.")
    assert not menu.is_checked() and "- [ ] Holiday menu page\n" in note_of(s)
    holds[0] = False
    for read in reads:
        read.continue_()
    soon(page, lambda: not menu.is_checked() and menu.get_attribute("aria-disabled") is None)


def check_undo_or_a_refusal_of_one_tick_leaves_the_other(site: Callable[..., Site]) -> None:
    """Undo of the first while the second has no answer, and then the second
    is refused: its box is empty again, with the reason once."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    held: list[Route] = []
    page.route("**/api/objectives", changes_to(held))
    menu, photos = (objective(page, name).get_by_role("checkbox") for name in ("Holiday menu page", "Photos of the cakes"))
    menu.click()
    soon(page, lambda: len(held) == 1)
    photos.click()
    soon(page, lambda: len(held) == 2)
    held[0].continue_()
    toast(page, "Ticked.").get_by_role("button", name="Undo").click()
    soon(page, lambda: len(held) == 3)
    assert (menu.is_checked(), photos.is_checked()) == (False, True)
    held[2].continue_()
    toast(page, "Unticked.")
    poll(page)
    page.wait_for_timeout(400)
    assert (menu.is_checked(), photos.is_checked()) == (False, True)
    assert (menu.get_attribute("aria-disabled"), photos.get_attribute("aria-disabled")) == (None, "true")
    held[1].fulfill(status=503, json={"error": "The vault is busy."})
    view_of(page).get_by_text("Not saved: The vault is busy.").wait_for()
    soon(page, lambda: not photos.is_checked() and photos.get_attribute("aria-disabled") is None)
    assert "- [ ] Holiday menu page\n" in note_of(s) and "- [ ] Photos of the cakes" in note_of(s)
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


# --- the panel, and everything under it on one line (v25/09) ---------------------------------

TODAY = ui_world.NOW.date()
WORK = ("Ask the miller what a sack costs from April on, and write it into the table, so that the prices on the order form are right before the first of the month",
        "Look at the hints on the order form",
        "Try the rye with less water: the crumb was too dense three times in a row, and the note about the second rise says that 72 % was fine in the old oven, where the bottom heat was lower",
        "Compare a week of real orders with the one before, day by day, and say which cakes are ordered most",
        "Halve the text on the first page (the opening hours twice, the way to the shop, the line about the car park), since on a phone nobody gets as far as the order form",
        "Write the holiday menu, with prices that hold until the new year and a line for people who can't have nuts: twelve cakes at most, and each of them one that two people can finish before ten",
        "A bigger sign")
"""As long as a project's lines are: in this repo's own backlog the middle one has 248 characters."""


def day_before(days: int) -> str:
    return (TODAY - dt.timedelta(days=days)).isoformat()


def noted(objectives: str, more: str = "", blocked: str = "") -> Callable[[Path], None]:
    """The Bakery with these objectives, waiting on nothing but `blocked`."""
    def change(vault: Path) -> None:
        normal(vault)
        for note in (vault / "Daily").glob("*.md"):
            ui_world.write(vault, f"Daily/{note.name}", re.sub(r"(?s)\n## Log \(pending\)\n.*", "\n", note.read_text(encoding="utf-8")))
        text = (vault / BAKERY).read_text(encoding="utf-8")
        text = text.replace("blocked: Waiting for the price list\n", f"blocked: {blocked}\n")
        ui_world.write(vault, BAKERY, text[:text.index("## Objectives")] + f"## Objectives\n{objectives}\n{more or text[text.index('## Decisions'):]}")
    return change


def full(vault: Path) -> None:
    """The Bakery after a year: 60 objectives open in three groups, 85
    decisions and 480 entries, and nothing waits."""
    many = [f"{WORK[n % len(WORK)]} ({n})" for n in range(60)]
    now = [f"2026-03-09: {many[0]}", f"2026-03-17: {many[1]}", f"2026-04-02: {many[3]}", *many[4:14]]
    groups = {None: [many[2]], "Now": now, "Later": many[14:52], "Someday": many[52:]}
    open_ones = "".join((f"### {name}\n" if name else "") + "".join(f"- [ ] {text}\n" for text in texts) for name, texts in groups.items())
    done = "".join(f"- [x] {WORK[n % len(WORK)]}, the first time ({n}) \u2705 {day_before(n)}\n" for n in range(40))
    decisions = "".join(f"- {day_before(n)}: {WORK[n % len(WORK)]} was decided for good ({n}). Why: the other way took a day each week and nobody read it. "
                        f"Beat: asking each time.\n" for n in reversed(range(85)))
    noted(open_ones + done, f"## Decisions\n{decisions}\n## Links\n- [[Garden]]\n- [[Oven]]\n")(vault)
    for note in (vault / "Daily").glob("*.md"):
        note.unlink()
    per_day = [7, 3, 0, 9, 5, 1, 0, 12, 4, 6, 2, 8, 0, 3, 5, 10, 1, 6, 0, 4, 9, 2, 7, 3, 5, 0, 8, 6]
    left, day = 480 - 85 - 40, 0
    while left:
        n = min(left, per_day[day % len(per_day)])
        lines = "".join(f"- [[Bakery]] {f'{9 + i:02}:15 ' if i % 3 == 0 else ''}{WORK[(day + i) % len(WORK)]}, tried on day {day} \u2192 it holds, and the oven stays warm for the second round (manual) ^e{day}x{i}\n" for i in range(n))
        ui_world.daily(vault, day_before(day), lines)
        left, day = left - n, day + 1


def panel_of(page: Page) -> Locator:
    return page.locator("#app .project-panel")


QUESTION = {"kind": "question", "title": "Order form is waiting on your answer", "detail": None, "note": None, "command": None, "thread": "thread-bakery",
            "question": "Prices with tax or without?", "link": "https://app.t3.codes/threads/env-page/thread-bakery", "project": "Bakery"}


def asking(said: dict) -> None:
    """A question waits before all else, as when T3 Code holds one open."""
    said["waiting"].update(items=[QUESTION, *said["waiting"]["items"]], total=said["waiting"]["total"] + 1)


def drafting(*drafts: str, objectives: str = "- [ ] Order flour") -> Callable[[Path], None]:
    """The Bakery with these drafts of 5 March, and nothing else that waits."""
    def change(vault: Path) -> None:
        noted(objectives)(vault)
        ui_world.daily(vault, "2026-03-05", "- a line by hand\n", "".join(f"- [[Bakery]] {words} (auto:session) ^w{n}\n" for n, words in enumerate(drafts)))
    return change


GROUNDS = """() => { const probe = document.createElement('i'), colour = role => { probe.style.color = `var(--${role})`; return getComputedStyle(probe).color; };
    document.body.append(probe);
    const [panel, fill, ...inks] = ['panel', 'accent-fill', 'panel-text', 'panel-muted', 'panel-accent', 'accent-fill-fg'].map(colour);
    probe.remove();
    const all = [...document.querySelectorAll('#app *')].filter(el => el.checkVisibility()), ground = el => getComputedStyle(el).backgroundColor;
    const says = el => el.matches('input') || [...el.childNodes].some(node => node.nodeType === 3 && node.data.trim());
    return {panels: all.filter(el => ground(el) === panel && !el.parentElement.closest('.project-panel')).length,
      filled: all.filter(el => el.matches('a, button') && ground(el) === fill).length,
      strangers: all.filter(el => el.closest('.project-panel') && says(el) && !inks.includes(getComputedStyle(el).color)).map(el => el.outerHTML.slice(0, 120)),
      reds: all.filter(el => el.closest('.project-panel') && says(el) && getComputedStyle(el).color === inks[2]).map(el => el.textContent.replace(/\\s+/g, ' '))}; }"""
"""How many panels the view has, how many filled buttons, which texts in the
panel have another ink than its own, and which are red."""


def check_the_panel_shows_the_one_thing_that_leads(site: Callable[..., Site]) -> None:
    """v25/09, eval 3: what waits, else what is next, else the last days alone,
    else no panel. One panel at most, in its own inks, and one filled button,
    also while an objective is being added. Red is only what waits."""
    plain_ones = "### Now\n- [ ] 2026-04-01: Order flour\n- [ ] Look at the prices\n### Later\n- [ ] A bigger sign"
    states = {
        "a question": (noted(plain_ones), PROJECT, asking, "01 \u00b7 A THREAD STOPPED TO ASK \u201cPrices with tax or without?\u201d Open in T3 Code", ["01 \u00b7 A thread stopped to ask"]),
        "a draft": (drafting("Planned the menu \u2192 Twelve cakes", "Cleaned the oven"), PROJECT, None,
                    "01 \u00b7 DRAFT LOG LINE Bakery, 5 Mar Planned the menu \u2192 Twelve cakes Approve Edit Discard and 1 more", []),
        "a blocked project": (noted(plain_ones, blocked="No flour"), PROJECT, None, "01 \u00b7 BLOCKED Bakery is blocked No flour", []),
        "next, due": (noted(plain_ones + "\n- [ ] A light\n### Soon\n- [ ] 2026-03-10: Try the rye"), PROJECT, None, "NEXT \u00b7 DUE 10 MAR Try the rye", []),
        "next, without a day": (noted(plain_ones), PROJECT, None, "NEXT Look at the prices", []),
        "next, on a day to come": (noted("- [ ] 2026-04-01: Order flour"), PROJECT, None, "NEXT \u00b7 1 APR Order flour", []),
        "the last days alone": (noted("### Later\n- [ ] A bigger sign"), PROJECT, None, None, []),
        "nothing": (kiln, f"#/project/{KILN}", None, None, []),
    }
    for name, (world, at, change, leads, reds) in states.items():
        s = site(world, page_world)
        page = s.page
        if change:
            answers(page, "/api/project", change)
        go(page, at)
        view_of(page).wait_for()
        page.wait_for_timeout(100)
        assert said(page.locator("#app .leads")) == ([leads] if leads else []), (name, said(page.locator("#app .leads")))
        found = page.evaluate(GROUNDS)
        assert found == {"panels": int(name != "nothing"), "filled": int(name == "a question"), "strangers": [], "reds": reds}, (name, found)
        assert panel_of(page).get_by_role("heading").count() == int(name != "nothing"), name
        if adder_of(page).count():
            adder_of(page).click()
            assert page.evaluate(GROUNDS)["filled"] == 1, f"{name}: {page.evaluate(GROUNDS)}"
        no_findings(page)
        s.close()


def check_a_draft_is_changed_approved_and_discarded_in_the_panel(site: Callable[..., Site]) -> None:
    """v25/09, eval 4. Each leaves the panel to the next, and the last one to
    what is next."""
    s = site(drafting("Planned the menu", "Cleaned the oven", "Weighed the flour"), page_world)
    page, note = s.page, s.vault / MARCH_5
    go(page, PROJECT)
    card = panel_of(page).locator(".first-wait")
    card.get_by_text("Planned the menu").wait_for()
    card.get_by_role("button", name="Edit").click()
    found = page.evaluate(GROUNDS)
    assert (found["panels"], found["filled"], found["strangers"]) == (1, 1, []), found
    no_findings(page)
    page.get_by_label("Outcome").fill("Ten cakes")
    card.get_by_role("button", name="Save and approve").click()
    card.get_by_text("Cleaned the oven").wait_for()
    card.get_by_role("button", name="Approve").click()
    card.get_by_text("Weighed the flour").wait_for()
    card.get_by_role("button", name="Discard").click()
    soon(page, lambda: said(page.locator("#app .leads")) == ["NEXT Order flour"])
    page.wait_for_timeout(6_500)
    log, _, drafts = note.read_text(encoding="utf-8").partition("## Log (pending)")
    assert re.search(r"Planned the menu \u2192 Ten cakes", log) and "Cleaned the oven" in log and "Weighed the flour" not in log + drafts, (log, drafts)


def check_a_text_begun_in_the_panel_stays(site: Callable[..., Site]) -> None:
    """v25/09, eval 4: through news, the arrival of a question, which waits
    until the draft is done with, and another version; with the focus on the
    form's button, since nothing is drawn while a person stands in a text."""
    s = site(drafting("Planned the menu"), page_world)
    page, asks = s.page, [False]
    answers(page, "/api/project", lambda said: asking(said) if asks[0] else None)
    go(page, PROJECT)
    settled(page)
    card = panel_of(page).locator(".first-wait")
    card.get_by_role("button", name="Edit").click()
    page.get_by_label("Outcome").focus()
    page.keyboard.type("Ten cakes")
    page.keyboard.press("Tab")
    held = focused(page)
    assert held.startswith("save draft "), held

    def stays(when: str) -> None:
        assert (card.get_by_label("Outcome").input_value(), focused(page)) == ("Ten cakes", held) and "Draft Log line" in (card.text_content() or ""), (when, focused(page), card.text_content())

    write_objectives(s.vault, "- [ ] Order flour", "- [ ] Order flour\n- [ ] Order sugar")
    exactly(page, "Order sugar").wait_for(timeout=2 * WITHIN)
    stays("after news")
    asks[0] = True
    write_objectives(s.vault, "- [ ] Order sugar", "- [ ] Order salt")
    exactly(page, "Order salt").wait_for(timeout=2 * WITHIN)
    stays("after a question")
    assert page.evaluate(GROUNDS)["filled"] == 1
    reloads = waits_as_another_version(s, page)
    stays("after another version")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Escape")
    card.get_by_role("button", name="Drop it").click()
    reloads_once(page, reloads)
    card.get_by_text("Prices with tax or without?").wait_for()
    without_a_server(s)


def check_an_edited_draft_keeps_the_panel_once_nobody_stands_on_it(site: Callable[..., Site]) -> None:
    """The project gets blocked, which leads before a draft, while a text for
    the draft is typed and the focus is elsewhere. Once it is dropped, what
    blocks the project has the panel."""
    s = site(drafting("Planned the menu"), page_world)
    page, card, note = s.page, panel_of(s.page).locator(".first-wait"), s.vault / BAKERY
    go(page, PROJECT)
    card.get_by_role("button", name="Edit").click()
    page.get_by_label("Outcome").fill("Ten cakes")
    page.locator("#q").focus()
    note.write_text(re.sub("^blocked:.*$", "blocked: No flour", note.read_text(encoding="utf-8"), flags=re.MULTILINE), encoding="utf-8", newline="\n")
    page.locator("#q").blur()
    card.get_by_text("and 1 more").wait_for(timeout=2 * WITHIN)
    assert focused(page) == "BODY" and card.get_by_label("Outcome").input_value() == "Ten cakes", (focused(page), card.text_content())
    card.get_by_role("button", name="Cancel").click()
    card.get_by_role("button", name="Edit").wait_for()
    page.evaluate("document.activeElement.blur()")
    card.get_by_text("Bakery is blocked").wait_for(timeout=WITHIN)


def check_next_is_the_following_one_once_the_view_was_left(site: Callable[..., Site]) -> None:
    """The one that was ticked keeps the panel only until then."""
    s = site(noted("- [ ] Order flour\n- [ ] Order sugar\n- [ ] Order salt"), page_world)
    page, leads = s.page, s.page.locator("#app .leads")
    go(page, PROJECT)
    soon(page, lambda: said(leads) == ["NEXT Order flour"])
    exactly(page, "Order flour").get_by_role("checkbox").click()
    soon(page, lambda: said(leads) == ["NEXT \u00b7 DONE Order flour"] and "- [x] Order flour" in note_of(s))
    poll(page)
    go(page, "#/")
    go(page, PROJECT)
    soon(page, lambda: said(leads) == ["NEXT Order sugar"])
    poll(page)
    page.wait_for_timeout(300)
    assert said(leads) == ["NEXT Order sugar"], said(leads)


def check_each_more_says_whether_its_text_is_open(site: Callable[..., Site]) -> None:
    """For a screen reader: what is next and a draft in the panel, and State."""
    long_state = "## State\n" + "The order form is live, and prices come next. " * 12 + "\n"

    def stated(change: Callable[[Path], None]) -> Callable[[Path], None]:
        def both(vault: Path) -> None:
            change(vault)
            text = (vault / BAKERY).read_text(encoding="utf-8")
            ui_world.write(vault, BAKERY, re.sub(r"(?s)## State\n.*?(?=\n## )", lambda _: long_state, text))
        return both

    for name, world in (("next", noted(f"- [ ] {LONG_ONE}, and what follows from that for the order form")), ("a draft", drafting(f"{LONG_ONE}. {LONG_ONE}. {LONG_ONE}"))):
        s = site(stated(world), page_world)
        page = s.page
        page.set_viewport_size({"width": 400, "height": 900})
        go(page, PROJECT)
        view_of(page).wait_for()
        page.wait_for_timeout(150)
        for part in (panel_of(page).locator(".leads"), page.get_by_role("region", name="State")):
            more = part.locator("button[data-k^='more ']")
            assert (more.is_visible(), more.get_attribute("aria-expanded")) == (True, "false"), (name, more.evaluate("el => el.outerHTML"))
            more.press("Enter")
            soon(page, lambda more=more: more.get_attribute("aria-expanded") == "true" and (more.text_content() or "") == "Less")
            assert not part.locator(".clamp").count()
            more.press("Enter")
            soon(page, lambda more=more: more.get_attribute("aria-expanded") == "false" and (more.text_content() or "") == "More")
        s.close()


LONG_ONE = "Compare a week of real orders with the one before, day by day, and say which cakes are ordered most, which are never ordered, and what each of them costs us in the end"


def check_only_the_box_ticks_an_objective(site: Callable[..., Site]) -> None:
    """v25/09, eval 5, with the mouse: a press on a text opens it, as "More"
    does, and one up to 16 px from the middle of the box ticks. Choosing words
    is no press."""
    s = site(noted(f"- [ ] 2026-03-20: {LONG_ONE}\n- [ ] A bigger sign"), page_world)
    page = s.page
    changes = list[str]()
    page.on("request", lambda request: changes.append(request.url) if request.url.endswith("/api/objectives") else None)
    go(page, PROJECT)
    row, note = objective(page, "Compare a week"), note_of(s)
    words, box = row.locator(".words"), row.get_by_role("checkbox")
    one_line = words.bounding_box()["height"]
    row.get_by_role("button", name=f"More: {LONG_ONE[:20]}").wait_for()
    words.click()
    row.get_by_role("button", name=f"Less: {LONG_ONE[:20]}").wait_for()
    assert words.bounding_box()["height"] > 1.5 * one_line and row.get_by_role("button").get_attribute("aria-expanded") == "true"
    left, top = words.bounding_box()["x"], words.bounding_box()["y"]
    page.mouse.move(left + 5, top + 8)
    page.mouse.down()
    page.mouse.move(left + 120, top + 8, steps=4)
    page.mouse.up()
    assert page.evaluate("getSelection().toString().length") > 5 and row.get_by_role("button", name="Less").count() == 1
    page.mouse.click(left + 5, top + 8)
    row.get_by_role("button", name="Less").click()
    row.get_by_role("button", name="More").click()
    row.get_by_role("button", name="Less").click()
    row.get_by_role("button", name="More").wait_for()
    exactly(page, "A bigger sign").locator(".words").click()
    page.wait_for_timeout(200)
    assert not changes and note_of(s) == note and not box.is_checked()
    assert exactly(page, "A bigger sign").get_by_role("button").count() == 0, "a text that is whole has nothing to open"
    is_ticked = False
    for x, y in ((-15, 0), (15, 0), (0, -15), (0, 15), (-11, -11), (15, 15)):
        soon(page, lambda: box.get_attribute("aria-disabled") is None)
        square = box.bounding_box()
        page.mouse.click(square["x"] + square["width"] / 2 + x, square["y"] + square["height"] / 2 + y)
        is_ticked = not is_ticked
        soon(page, lambda is_ticked=is_ticked: ("- [x] 2026-03-20: Compare" in note_of(s)) == is_ticked)
        assert box.is_checked() == is_ticked, (x, y)


def check_the_objectives_go_by_the_keyboard_alone(site: Callable[..., Site]) -> None:
    """v25/09, eval 5: from the box Tab goes to "More", which Enter and Space
    open and close under the focus; Space ticks on the box."""
    s = site(noted(f"- [ ] {LONG_ONE}\n- [ ] A bigger sign"), page_world)
    page, key = s.page, f"objective {BAKERY} {LONG_ONE}"
    go(page, PROJECT)
    objective(page, "Compare a week").get_by_role("checkbox").focus()
    page.keyboard.press("Tab")
    assert focused(page) == f"more {key}", focused(page)
    for press, word in (("Enter", "Less"), ("Space", "More"), ("Enter", "Less")):
        page.keyboard.press(press)
        objective(page, "Compare a week").get_by_role("button", name=word).wait_for()
        assert focused(page) == f"more {key}", (press, focused(page))
    page.keyboard.press("Tab")
    assert focused(page) == f"objective {BAKERY} A bigger sign", focused(page)
    assert "- [x]" not in note_of(s).split("## Objectives")[1]
    page.keyboard.press("Space")
    soon(page, lambda: "- [x] A bigger sign" in note_of(s))
    assert focused(page) == f"objective {BAKERY} A bigger sign"


ROWS = """() => [...document.querySelectorAll('.goal-list > li')].map(row => [row.querySelector('.words').textContent, Math.round(row.getBoundingClientRect().top + scrollY),
    parseFloat(getComputedStyle(row).paddingLeft)])"""


def check_ticks_and_an_undo_leave_every_row_where_it_is(site: Callable[..., Site]) -> None:
    """v25/09, eval 5 (and v25/06, check 7): two ticks in one group and one
    Undo, the first on what is next and due, which stands in full: no row
    moves, also once the list was read again. The panel keeps it as long.
    After the view was left all follow the note."""
    due = f"- [ ] 2026-03-01: {LONG_ONE}\n  - [ ] Ask the driver\n- [ ] 2026-03-10: {LONG_ONE[:110]} again\n"
    for blocked in ("", "No flour"):
        s = site(noted("### Now\n" + due + "".join(f"- [ ] Tray {n}\n" for n in range(9)) + "### Later\n- [ ] A bigger sign\n", blocked=blocked), page_world)
        page = s.page
        go(page, PROJECT)
        page.get_by_role("button", name="6 more").wait_for()
        rows, leads = page.evaluate(ROWS), said(page.locator("#app .leads"))
        assert (len(rows), rows[1][2]) == (7, 22), rows
        first, second = (page.locator(".goal-list .objective").nth(n).get_by_role("checkbox") for n in (0, 4))
        first.click()
        undo = toast(page, "Ticked.").get_by_role("button", name="Undo").first
        soon(page, lambda first=first: first.get_attribute("aria-disabled") is None)
        assert page.evaluate(ROWS) == rows, "after the first tick"
        assert blocked or said(page.locator("#app .leads"))[0].startswith("NEXT \u00b7 DONE Compare a week"), said(page.locator("#app .leads"))
        second.click()
        soon(page, lambda s=s: "- [x] Tray 1" in note_of(s))
        poll(page)
        page.wait_for_timeout(300)
        assert page.evaluate(ROWS) == rows, "after the second"
        undo.click()
        toast(page, "Unticked.")
        soon(page, lambda first=first: first.get_attribute("aria-disabled") is None and not first.is_checked())
        poll(page)
        page.wait_for_timeout(300)
        assert page.evaluate(ROWS) == rows and said(page.locator("#app .leads")) == leads, "after Undo"
        assert second.is_checked() and page.get_by_role("button", name="6 more").count() == 1
        go(page, "#/memories")
        go(page, PROJECT)
        page.get_by_role("button", name="5 more").wait_for()
        assert "Tray 1" not in [row[0] for row in page.evaluate(ROWS)][:7]
        s.close()


def check_what_stands_under_a_ticked_one_is_no_child_of_the_row_above(site: Callable[..., Site]) -> None:
    """Under one ticked here it stays in; one whose ticked one is gone stands
    as far in as the open ones it is under."""
    s = site(noted("- [ ] Order flour\n- [ ] Clean the oven\n  - [ ] Buy a brush\n    - [ ] A stiff one\n- [ ] A bigger sign"), page_world)
    page = s.page
    go(page, PROJECT)

    def stand() -> dict[str, float]:
        return {words: left for words, _, left in page.evaluate(ROWS)}

    before = {"Order flour": 0, "Clean the oven": 0, "Buy a brush": 22, "A stiff one": 44, "A bigger sign": 0}
    soon(page, lambda: stand() == before)
    exactly(page, "Clean the oven").get_by_role("checkbox").click()
    soon(page, lambda: "- [x] Clean the oven" in note_of(s))
    poll(page)
    page.wait_for_timeout(300)
    assert stand() == before
    exactly(page, "Order flour").get_by_role("checkbox").click()
    soon(page, lambda: "- [x] Order flour" in note_of(s))
    poll(page)
    page.wait_for_timeout(300)
    assert stand() == before
    go(page, "#/memories")
    go(page, PROJECT)
    exactly(page, "Buy a brush").wait_for()
    assert {name: left for name, left in stand().items() if name in ("Buy a brush", "A stiff one")} == {"Buy a brush": 0, "A stiff one": 22}


def check_the_same_objective_twice_keeps_two_boxes(site: Callable[..., Site]) -> None:
    """The one that is ticked is the one that shows the tick. (Of two lines that
    are the same to the letter the server changes none.)"""
    s = site(noted("### Now\n- [ ] Clean the oven ^front\n- [ ] Order flour\n### Later\n- [ ] Clean the oven ^back\n- [ ] A bigger sign"), page_world)
    page = s.page
    go(page, PROJECT)
    boxes = exactly(page, "Clean the oven").get_by_role("checkbox")
    soon(page, lambda: boxes.count() == 2)
    boxes.first.click()
    soon(page, lambda: note_of(s).count("- [x] Clean the oven") == 1)
    poll(page)
    page.wait_for_timeout(300)
    assert [box.is_checked() for box in boxes.all()] == [True, False]
    assert note_of(s).index("- [x] Clean the oven") < note_of(s).index("### Later")


def check_an_objective_with_a_day_is_ticked_with_its_day(site: Callable[..., Site]) -> None:
    """v25/09, eval 1: the row says the day at its right and not in its text;
    the note's line keeps it and gets its tick."""
    s = site(noted("- [ ] 2026-03-09: Look at the prices\n- [ ] 2026-03-20: Order flour\n- [ ] 2025-01-02: Pay the baker\n- [ ] 2026-02-31: is no day"), page_world)
    page = s.page
    go(page, PROJECT)
    rows = page.locator(".goal-list .objective")
    soon(page, lambda: said(rows) == ["Pay the baker DUE 2 JAN 2025", "Look at the prices DUE 9 MAR", "Order flour 20 MAR", "2026-02-31: is no day"])
    exactly(page, "Look at the prices").get_by_role("checkbox").click()
    soon(page, lambda: f"- [x] 2026-03-09: Look at the prices \u2705 {TODAY.isoformat()}\n" in note_of(s))
    exactly(page, "Order flour").get_by_role("checkbox").click()
    soon(page, lambda: f"- [x] 2026-03-20: Order flour \u2705 {TODAY.isoformat()}\n" in note_of(s))


HEIGHT_OF_TEXT = """() => [...document.querySelectorAll('.goal-list .words, .decisions .words, .entries .words, .to-one')].map(el => {
    const row = el.closest('li'), style = getComputedStyle(el);
    return [el.closest('section').getAttribute('aria-label'), el.textContent.slice(0, 40), Math.round(el.getBoundingClientRect().height / parseFloat(style.lineHeight)),
      /due|in a thread/i.test(row?.querySelector('.says')?.textContent ?? '')]; })"""


HIGH = """() => ['Objectives', 'Decisions', 'Activity'].map(name => { const part = document.querySelector(`.project section[aria-label=${name}]`), top = part.getBoundingClientRect().top;
    return Math.max(...[...part.querySelectorAll('*')].filter(el => el.checkVisibility()).map(el => el.getBoundingClientRect().bottom)) - top; }).reduce((all, one) => all + one)"""
HIGH_BEFORE = 7_841
"""Objectives, Decisions and Activity of `full` together at 1380 px, in 0.29.0."""


def check_every_text_is_one_line_until_it_is_opened(site: Callable[..., Site]) -> None:
    """v25/09, eval 6: 60 objectives, 85 decisions and 480 entries take at most
    a third of the height that they took. In full are only those that are due
    or in a thread. A decision and an entry open at
    a press on their line, with what stands under them; an entry of 3,000
    characters does too."""
    essay = "All that was said about the oven. " * 88

    def with_an_essay(vault: Path) -> None:
        full(vault)
        ui_world.daily(vault, day_before(0), f"- [[Bakery]] 23:10 {essay}\u2192 it stays (manual)\n")

    s = site(with_an_essay, page_world)
    page = s.page
    go(page, PROJECT)
    page.set_viewport_size({"width": 1380, "height": 900})
    page.get_by_role("button", name="All 85").wait_for()
    page.wait_for_timeout(150)
    assert page.evaluate(HIGH) <= HIGH_BEFORE / 3, page.evaluate(HIGH)
    page.get_by_role("button", name="All 85").click()
    page.get_by_role("button", name="Close").wait_for()
    for width in (1380, 400):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(150)
        found = page.evaluate(HEIGHT_OF_TEXT)
        assert len(found) > 85 + 20 + 20 + 1 and [row for row in found if row[2] != 1 and not row[3]] == [], (width, [row for row in found if row[2] != 1])
        fits(page, f"all decisions at {width}")
    page.set_viewport_size({"width": 1380, "height": 900})
    decision = page.locator(".decisions li").nth(3)
    decision.get_by_role("button").click()
    decision.get_by_text("Why: the other way took a day each week and nobody read it.").wait_for()
    assert "Beat: asking each time." in inner_texts(decision)[0] and decision.get_by_role("button").get_attribute("aria-expanded") == "true"
    entry = page.locator(".entries li").first
    assert entry.locator(".mono").inner_text() == "23:10" and "it stays" not in entry.inner_text()
    entry.get_by_role("button").click()
    entry.get_by_text("it stays").wait_for()
    assert entry.bounding_box()["height"] > 500 and squeeze(essay) in squeeze(entry.inner_text())
    entry.get_by_role("button").press("Enter")
    soon(page, lambda: entry.bounding_box()["height"] < 40)
    heads = said(page.locator(".activity h3"))
    assert heads[:3] == ["TODAY", "9 MAR", "8 MAR"], heads


def check_a_line_with_nothing_under_it_takes_no_press(site: Callable[..., Site]) -> None:
    """A short decision without its why and a short entry are whole: no stop of
    Tab, and no button that does nothing."""
    s = site(noted("- [ ] Order flour", "## Decisions\n- 2026-03-09: prices in one table.\n- 2026-03-08: one form. Why: simpler.\n- Ask first.\n"), page_world)
    page = s.page
    go(page, PROJECT)
    lines = page.locator(".decisions .line")
    soon(page, lambda: [line.is_enabled() for line in lines.all()] == [False, True, False])
    assert said(lines) == ["9 MAR prices in one table.", "8 MAR one form.", "Ask first."], said(lines)
    entries = {squeeze(line.inner_text()): line.is_enabled() for line in page.locator(".entries .line").all()}
    assert entries["Fixed the form rejecting long names"] is False and entries["Fixed the order form"] is True, entries


BARS = """el => { const {bottom, height} = el.getBoundingClientRect(); return [...el.querySelectorAll('b')].map(bar => { const box = bar.getBoundingClientRect();
    return [Math.round(box.height * 10) / 10, Math.abs(box.bottom - bottom) < 0.6, bar.parentElement.className.includes('none'), getComputedStyle(bar).backgroundColor, height]; }); }"""


def check_the_last_days_are_bars_by_their_share_of_the_fullest(site: Callable[..., Site]) -> None:
    """v25/09, prd 4: the days are the server's, also where the browser has
    another date. One stop of Tab, in which the arrow keys go from day to day;
    the tip under the pointer and at the focus, gone on Escape; none is red."""
    days = [0] * 7 + [1, 0, 200, 3, 0, 50, 100] + [0] * 13 + [4]
    s = site(noted("- [ ] 2026-03-12: Order flour"), page_world)
    page = s.page
    answers(page, "/api/project", lambda said: said.update(day="2026-03-12") or said["activity"].update(days=days))
    go(page, PROJECT)
    bars = page.locator(".day-bars")
    bars.wait_for()
    page.wait_for_timeout(100)
    assert bars.get_attribute("aria-label") == "358 entries in 28 days, most on 22 February: 200", bars.get_attribute("aria-label")
    assert said(page.locator(".last-days")) == ["358 ENTRIES IN 28 DAYS"] and said(page.locator(".leads")) == ["NEXT \u00b7 DUE 12 MAR Order flour"]
    found = bars.evaluate(BARS)
    whole = found[0][4]
    assert [bar[0] for bar in found] == [1 if not n else round(max(2.0, whole * n / 200), 1) for n in days], found
    assert all(bar[1] for bar in found) and [bar[2] for bar in found] == [not n for n in days]
    assert [bar[3] for bar in found] == [role_color(page, "--panel-text" if n else "--panel-muted") for n in days], found
    assert page.evaluate(GROUNDS)["reds"] == []
    tip = bars.locator(".tip")
    assert not tip.is_visible()
    bars.focus()
    assert said(tip) == ["Today 4 entries"], said(tip)
    for keys, words in ((["ArrowLeft"], "Yesterday No entries"), (["ArrowRight", "ArrowRight"], "Today 4 entries"), (["Home"], "Friday 13 February No entries"),
                        (["ArrowLeft", *["ArrowRight"] * 7], "Friday 20 February 1 entry"), (["End"], "Today 4 entries")):
        for key in keys:
            page.keyboard.press(key)
        assert said(tip) == [words], (keys, said(tip))
    assert page.locator("#said").text_content() == "Today: 4 entries"
    page.keyboard.press("ArrowLeft")
    poll(page)
    page.wait_for_timeout(300)
    assert focused(page) == f"days {BAKERY}" and said(tip) == ["Yesterday No entries"], (focused(page), said(tip))
    page.keyboard.press("Escape")
    assert not tip.is_visible()
    page.keyboard.press("Tab")
    assert not page.evaluate("!!document.activeElement.closest('.project-panel')"), focused(page)
    page.keyboard.press("Shift+Tab")
    assert focused(page) == f"days {BAKERY}" and said(tip) == ["Yesterday No entries"]
    box, room = bars.bounding_box(), panel_of(page).bounding_box()
    for n in (9, 27, 0):
        page.mouse.move(box["x"] + box["width"] * (n + 0.5) / 28, box["y"] + 5)
        assert said(tip) == [{9: "Sunday 22 February 200 entries", 27: "Today 4 entries", 0: "Friday 13 February No entries"}[n]], (n, said(tip))
        edges = tip.bounding_box()
        assert edges["x"] >= room["x"] and edges["x"] + edges["width"] <= room["x"] + room["width"], (n, edges, room)
    page.mouse.move(5, 400)
    assert said(tip) == ["Yesterday No entries"], "the focus has its tip again"


ORDER = """() => [...document.querySelectorAll('.leads, .day-bars, .project-grid section[aria-label]')].filter(el => !el.parentElement.closest('.project-grid section') && el.checkVisibility())
    .map(el => [el.matches('.leads') ? 'Leads' : el.matches('.day-bars') ? 'Days' : el.getAttribute('aria-label'), el.getBoundingClientRect().top + scrollY])"""


def check_the_project_fits_at_every_width(site: Callable[..., Site], shots: Path) -> None:
    """v25/09, eval 7: nothing wider than the view, the parts in their order,
    the bars one stop of Tab, and axe finds nothing; at each of the ticket's
    widths, and at 979 and 980 px of room, where the form changes."""
    parts = ["Leads", "Days", "State", "Why", "Decisions", "Objectives", "Threads", "Roadmap", "Activity", "Links"]
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(full, page_world, color_scheme=scheme)
        page = s.page
        go(page, PROJECT)
        roadmap_of(page).wait_for()
        for width in (400, 700, 979, 980, 1380, 1616, "room 979", "room 980"):
            if isinstance(width, int):
                page.set_viewport_size({"width": width, "height": 1000})
            else:
                with_room(page, int(width.split()[1]))
            page.wait_for_timeout(150)
            fits(page, f"project at {width}")
            no_findings(page)
            order = page.evaluate(ORDER)
            is_wide = page.locator(".project").evaluate("el => el.clientWidth") >= 980
            assert is_wide == (width in (1380, 1616, "room 980")), width
            assert [part for part, _ in order] == parts, (width, order)
            if not is_wide:
                assert [part for part, _ in sorted(order, key=lambda one: one[1])] == parts, (width, order)
            else:
                assert max(top for part, top in order if part in ("Leads", "Days")) < min(top for part, top in order if part not in ("Leads", "Days")), order
            assert page.locator(".day-bars").evaluate("el => [el.tabIndex, ...[...el.querySelectorAll('*')].map(one => one.tabIndex)].filter(n => n >= 0).length") == 1
            if isinstance(width, int):
                page.screenshot(path=shots / f"project-{width}-{name}.png", full_page=True)
        s.close()


def check_a_part_that_isnt_there_leaves_no_gap(site: Callable[..., Site]) -> None:
    """v25/09, eval 8: no empty half of the panel and no head without content,
    without objectives, Why or State, or any entry."""
    def without(*names: str) -> Callable[[Path], None]:
        def change(vault: Path) -> None:
            noted("- [ ] Order flour")(vault)
            text = (vault / BAKERY).read_text(encoding="utf-8")
            for name in names:
                text = re.sub(rf"(?ms)^## {name}\n.*?(?=^## |\Z)", "", text)
            ui_world.write(vault, BAKERY, text)
        return change

    def silent(vault: Path) -> None:
        without("Decisions")(vault)
        for note in (vault / "Daily").glob("*.md"):
            note.unlink()

    all_heads = ["State", "Why", "Decisions", "Objectives", "Threads", "Roadmap", "Activity", "Links"]
    for name, world, panel, gone in (("objectives", without("Objectives"), ["last-days"], ()), ("why", without("Why"), ["leads", "last-days"], ("Why",)),
                                     ("why and state", without("Why", "State"), ["leads", "last-days"], ("Why", "State")), ("entries", silent, ["leads"], ("Decisions",))):
        s = site(world, page_world)
        page = s.page
        go(page, PROJECT)
        roadmap_of(page).wait_for()
        assert page.evaluate("[...document.querySelector('.project-panel').children].map(el => el.className)") == panel, name
        spans = page.evaluate("(el => [el.clientWidth - 36, [...el.children].reduce((sum, one) => sum + one.offsetWidth, 0)])(document.querySelector('.project-panel'))")
        assert spans[0] - spans[1] <= (40 if len(panel) > 1 else 0), (name, spans)
        assert [section.get_attribute("aria-label") for section in page.locator(".project-grid section:has(> .head)").all()] == [head for head in all_heads if head not in gone], name
        empty = page.evaluate("[...document.querySelectorAll('.project-grid section:has(> .head)')].filter(el => ![...el.children].slice(1).some(one => one.innerText.trim())).map(el => el.getAttribute('aria-label'))")
        assert empty == [], (name, empty)
        first = page.locator(".facts > :first-child")
        assert first.get_by_role("link", name="Open the note").count() == 1, name
        s.close()


def check_a_group_shows_six_and_keeps_a_family_together(site: Callable[..., Site]) -> None:
    """The groups are the note's, those without an open one left out; what
    stands under the sixth comes with it."""
    lines = ("- [ ] First of all\n### Now\n" + "".join(f"- [ ] Tray {n}\n" for n in range(6)) + "  - [ ] Grease it\n  - [ ] Dry it\n- [ ] Tray 6\n- [ ] Tray 7\n"
             "### Empty\n### All done\n- [x] An old one\n### Later\n- [ ] A bigger sign")
    page = site(noted(lines), page_world).page
    go(page, PROJECT)
    groups = page.locator(".goal-group")
    soon(page, lambda: groups.count() == 4)
    assert [squeeze(text) for text in page.locator(".goal-head").all_inner_texts()] == ["Now 10 OPEN", "Later 1 OPEN", "Done 1"]
    assert said(groups.nth(1).locator(".words")) == [*(f"Tray {n}" for n in range(6)), "Grease it", "Dry it"]
    groups.nth(1).get_by_role("button", name="2 more").click()
    assert said(groups.nth(1).locator(".words"))[-2:] == ["Tray 6", "Tray 7"] and groups.nth(1).get_by_role("button").count() == 0
    levels = page.evaluate("[...document.querySelectorAll('#app :is(h1, h2, h3, h4)')].map(el => el.tagName).filter((tag, at, all) => at && Number(tag[1]) > Number(all[at - 1][1]) + 1)")
    assert levels == [], levels


def check_a_word_as_long_as_a_line_widens_nothing(site: Callable[..., Site]) -> None:
    """An address in Why, a decision, an entry, an objective and what is next;
    folded and opened."""
    word = "https://example.com/" + "the-way-to-the-shop-" * 12

    def change(vault: Path) -> None:
        noted(f"- [ ] 2026-03-10: {word}\n- [ ] {word}again", f"## Decisions\n- 2026-03-09: {word} it is. Why: {word}. Beat: {word}.\n")(vault)
        ui_world.write(vault, BAKERY, (vault / BAKERY).read_text(encoding="utf-8").replace("## Why\n", f"## Why\n{word}\n"))
        ui_world.daily(vault, "2026-03-10", f"- [[Bakery]] {word} \u2192 {word} (manual)\n")

    page = site(change, page_world).page
    go(page, PROJECT)
    view_of(page).wait_for()
    for width in (400, 980, 1380):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(150)
        fits(page, f"folded at {width}")
    page.set_viewport_size({"width": 400, "height": 900})
    closed = page.locator(".project [aria-expanded=false]:enabled:visible")
    for _ in range(closed.count()):
        closed.first.click()
        page.wait_for_timeout(50)
    assert closed.count() == 0 and page.locator(".project [aria-expanded=true]").count() >= 5
    for width in (400, 980, 1380):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(150)
        fits(page, f"opened at {width}")


def check_a_server_that_went_back_leaves_the_text_in_the_panel(site: Callable[..., Site]) -> None:
    """The page waits with its reload for a text in hand, and is given an
    older version's document meanwhile: without a day, bars or what is next."""
    s = site(drafting("Planned the menu"), page_world)
    page, is_old = s.page, [False]

    def older(said: dict) -> None:
        if is_old[0]:
            del said["day"], said["activity"]["days"], said["objectives"]["next"]
            for item in said["objectives"]["items"]:
                item.pop("due", None)

    answers(page, "/api/project", older)
    go(page, PROJECT)
    settled(page)
    card = panel_of(page).locator(".first-wait")
    card.get_by_role("button", name="Edit").click()
    page.get_by_label("Outcome").fill("Ten cakes")
    card.get_by_role("button", name="Cancel").focus()
    is_old[0] = True
    write_objectives(s.vault, "- [ ] Order flour", "- [ ] Order flour\n- [ ] Order sugar")
    exactly(page, "Order sugar").wait_for(timeout=2 * WITHIN)
    assert card.get_by_label("Outcome").input_value() == "Ten cakes" and page.locator(".day-bars").count() == 0


def check_the_end_of_a_project_can_be_read_beside_an_installs_window(site: Callable[..., Site]) -> None:
    """Whatever the view ends with, also in one column, where that is the graph of its links."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab("#/")
    pressed(page)
    page.locator("#steps").wait_for()
    go(page, f"#/project/{BAKERY}")
    page.locator("#app .links svg").wait_for()
    for width in (1380, 700):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(150)
        page.evaluate("scrollTo(0, 1e6)")
        page.wait_for_timeout(150)
        ends, top = page.evaluate("""() => [[...document.querySelectorAll("#app .project-grid > *")].map(el => [el.className, el.getBoundingClientRect().bottom]),
            document.getElementById("steps").getBoundingClientRect().top]""")
        assert ends and top < 700 and all(bottom <= top for _, bottom in ends), (width, ends, top)
