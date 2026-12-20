"""The project view's checks (v17/11): a project note as its facts, its
work, its activity and its links, from `/api/project`.

Run by scripts/ui_check.py, which gives every name used here. The worlds are
`page_world`'s Bakery (a project the personal account and acme may both
read) and Garden (personal only); a state the vault can't easily hold is
made by changing the server's answer (`answers`), which stands in for a
vault in that state."""

from __future__ import annotations

from ui_check import *  # noqa: F403
from ui_checks.shell import from_the_top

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
    return [squeeze(row.inner_text()) for row in rows.all()]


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
    """The Bakery waits on two things (blocked, a draft): the card is the
    first, and "and 1 more" opens Waiting on you for the Bakery alone."""
    s = site(normal, page_world)
    go(s.page, PROJECT)
    card = view_of(s.page).locator(".first-wait")
    assert squeeze(card.locator(".kind").text_content()) == "01 · Blocked"
    assert "Bakery is blocked" in squeeze(card.text_content()) and "Planned the holiday menu" not in squeeze(card.text_content())
    first_in_work = s.page.evaluate("document.querySelector('#app .work').firstElementChild.className")
    assert first_in_work == "first-wait", first_in_work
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


def check_nothing_waiting_starts_the_work_with_objectives(site: Callable[..., Site]) -> None:
    """The Garden waits on one draft; once it is put out of the answer
    nothing waits, as when the draft is approved elsewhere."""
    s = site(normal, page_world)
    answers(s.page, "/api/project", lambda said: said["waiting"].update(items=[], total=0) or said["counts"].update(waiting=0))
    go(s.page, f"#/project/{GARDEN_NOTE}")
    view_of(s.page).wait_for()
    assert s.page.locator("#app .first-wait").count() == 0
    first = s.page.evaluate("document.querySelector('#app .work').firstElementChild.getAttribute('aria-label')")
    assert first == "Objectives", first
    count = s.page.locator("#bar .counts div", has_text="Waiting on you").locator("dd")
    assert count.text_content() == "0" and "accent" not in (count.get_attribute("class") or "")


def check_ticking_an_objective_moves_it_to_done_and_undo_puts_it_back(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    rows = view_of(page).locator(".goal-list .objective")
    assert said(rows) == ["Holiday menu page NEXT", "Photos of the cakes", "Order form TODAY"], said(rows)
    objective(page, "Holiday menu page").get_by_role("checkbox").check()
    toast(page, "Ticked.")
    today = ui_world.NOW.date().isoformat()
    soon(page, lambda: f"- [x] Holiday menu page ✅ {today}\n" in note_of(s))
    soon(page, lambda: said(rows)[0] == "Photos of the cakes NEXT")
    holiday = objective(page, "Holiday menu page")
    assert holiday.get_by_role("checkbox").is_checked() and squeeze(holiday.inner_text()) == "Holiday menu page TODAY"
    assert "done" in (holiday.get_attribute("class") or "")
    assert view_of(page).locator(".goals .head").text_content().endswith("2 of 3")
    page.get_by_role("button", name="Undo").click()
    toast(page, "Unticked.")
    soon(page, lambda: "- [ ] Holiday menu page\n" in note_of(s) and said(rows)[0] == "Holiday menu page NEXT")
    assert not objective(page, "Holiday menu page").get_by_role("checkbox").is_checked()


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
    soon(page, lambda: activity.locator(".timeline li").count() > 20)
    objective(page, "Holiday menu page").get_by_role("checkbox").check()
    toast(page, "Ticked.")
    soon(page, lambda: activity.locator(".timeline li", has_text="Ticked \u201cHoliday menu page\u201d").count() == 1)
    while activity.locator(".earlier button").count():
        before = activity.locator(".timeline li").count()
        activity.locator(".earlier button").click()
        soon(page, lambda: activity.locator(".timeline li").count() > before)
    lines = said(activity.locator(".timeline li"))
    total = int(activity.get_by_text(re.compile(r"^\d+ in all$")).inner_text().split()[0])
    assert len(lines) == len(set(lines)) == total, (len(lines), len(set(lines)), total)


def check_a_note_changed_under_a_tick_says_so_and_reads_the_list_again(site: Callable[..., Site]) -> None:
    """The list is read again by the tick itself: the rail's answers are held
    while it ticks, and Home's sync watcher (it reloads the view shown 2 s
    after Home saw a sync running) has had its turn before."""
    s = site(normal, page_world)
    page = s.page
    go(page, PROJECT)
    objective(page, "Holiday menu page").wait_for()
    page.locator("#rail .projects a").first.wait_for()
    page.wait_for_timeout(2_500)
    held: list[Route] = []
    page.route(re.compile(r"/api/home(\?.*)?$"), held.append)
    write_objectives(s.vault, "- [ ] Holiday menu page\n", "- [ ] Holiday menu pages\n")
    exactly(page, "Holiday menu page").get_by_role("checkbox").click()
    view_of(page).get_by_role("status").filter(has_text="This changed meanwhile, so it wasn't saved.").wait_for()
    objective(page, "Holiday menu pages").wait_for()
    assert not objective(page, "Holiday menu pages").get_by_role("checkbox").is_checked()
    assert "- [ ] Holiday menu pages\n" in note_of(s) and "✅ 2026-03-10\n- [x] Holiday" not in note_of(s)
    page.unroute(re.compile(r"/api/home(\?.*)?$"))
    for route in held:
        route.continue_()


def check_objectives_the_account_may_not_change_cant_be_ticked(site: Callable[..., Site]) -> None:
    """`writable` false in the answer stands in for an account whose access
    lets it read the note and not write it."""
    s = site(normal, page_world)
    answers(s.page, "/api/project", lambda said: said["objectives"].update(writable=False))
    go(s.page, PROJECT)
    boxes = view_of(s.page).locator(".goal-list input[type=checkbox]")
    assert boxes.count() == 3 and all(box.is_disabled() for box in boxes.all())
    view_of(s.page).get_by_text("This account may read this note but not change it, so its objectives can't be ticked here.").wait_for()


def check_an_empty_project_says_what_is_missing(site: Callable[..., Site]) -> None:
    """No objectives, no threads, no Why, State or Decisions, no links,
    nothing waiting: each part says so or is absent, and the rest moves up."""
    s = site(kiln, page_world)
    go(s.page, f"#/project/{KILN}")
    view = view_of(s.page)
    view.get_by_text("No objectives yet.").wait_for()
    assert "under ## Objectives" in squeeze(view.locator(".goals").text_content())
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
        assert abs(bottom - page) <= 1 and page >= window, (at, bottom, page, window)


def check_the_project_view_reads_well_wide_and_narrow(site: Callable[..., Site], shots: Path) -> None:
    """Axe finds nothing serious, night and day; Tab goes band, facts, work,
    Activity, Links at 1280 and at 400; nothing scrolls sideways at 400, 560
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
                assert order == ["band", *PARTS], (width, order)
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
            const part = el.closest('#app .project-grid > *');
            return part ? part.className.split(' ')[0] : el.closest('#app') ? 'view' : el === document.body ? 'end' : 'frame'; })()""")
        if part == "end" or part == "frame" and seen:
            break
        if part != "frame" and (not seen or seen[-1] != part):
            seen.append(part)
        page.keyboard.press("Tab")
    return seen
