"""The other views' checks: the note reader, search and memories.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

import contextlib
import io
import tarfile
import uuid

import update_world
from ui_check import *  # noqa: F403
from ui_checks import shell
from update_world import NEXT, NOW

from erudition import lint

LOADS.update({"note": "/api/note", "objectives": "/api/objectives", "memories": "/api/memories", "memory-tidy": "/api/memory-tidy",
              "look": "/api/look"})
"""What `poll` waits for in the views that follow these."""


@contextlib.contextmanager
def unaware(page: Page) -> Iterator[None]:
    """The page hears of no change meanwhile: each of its questions is
    answered with the tags it named, and the one on its way before was
    answered. For a press on what a change just made takes away: two seconds
    later at most the page takes it away itself."""
    def the_same(route: Route) -> None:
        route.fulfill(json={"tags": route.request.post_data_json["have"]})

    page.route("**/api/changes", the_same)
    try:
        with page.expect_response("**/api/changes"):
            pass
        yield
    finally:
        page.unroute("**/api/changes", the_same)


def check_every_view_looks_right(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s = site(shop, page_world, color_scheme=scheme)
        page = s.beside(SHOP)
        page.locator(KNOWN).wait_for(timeout=12_000)

        def shoot(name: str, page: Page = page, scheme: str = scheme) -> None:
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(50)
                fits(page, name)
                page.screenshot(path=shots / f"{name}-{scheme}-{width}.png", full_page=True)
            no_findings(page)

        assert not page.get_by_text("A second oven").is_visible(), "Someday stands open"
        shoot("thread")
        page.locator("summary", has_text="Read 4 notes").click()
        page.locator("summary", has_text="Later").click()
        page.get_by_role("button", name="Show all 2 changes").click()
        page.get_by_role("button", name="Change: Holiday menu page").click()
        shoot("thread-open")
        go(page, f"#/note/{OVEN}")
        page.locator("img").wait_for()
        page.get_by_text("couldn't be shown").wait_for()
        page.locator("summary", has_text="Properties").click()
        shoot("note")
        go(page, f"#/note/{BAKERY}")
        page.locator(".objective").first.wait_for()
        shoot("note-project")
        go(page, "#/search/oven")
        page.locator(".hit").first.wait_for()
        shoot("search")
        go(page, "#/search/zebra")
        page.locator("#app").get_by_text("Nothing found").wait_for()
        shoot("search-nothing")
        go(page, "#/memories")
        page.locator(".memory summary").first.click()
        page.get_by_role("button", name="Edit").click()
        page.locator(".memory summary").nth(1).click()
        shoot("memories")
        go(page, "#/")
        page.locator("#working .thread-card a").first.wait_for()
        shoot("home-threads")
        go(page, "#/note/Nope.md")
        shoot("note-gone")
        shoot("thread-unknown", s.beside("thread-nobody"))
        theirs = s.beside("thread-bakery", "acme")
        theirs.locator(KNOWN).wait_for(timeout=12_000)
        shoot("thread-acme", theirs)
        not_found(s)
        s.close()


def check_a_note_reads_well(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at=f"#/note/{OVEN}")
    page.locator("img").wait_for()
    page.get_by_text("Image: broken.png (it couldn't be shown)").wait_for()
    assert page.get_by_role("heading", name="Oven", exact=True).count() == 1, "the title is there twice"
    assert "Projects / Bakery · changed " in page.locator(".note").inner_text()
    assert not page.locator("details").first.evaluate("el => el.open")
    assert page.locator(".task input:checked").count() == 1 and page.locator(".note input:enabled").count() == 0
    assert page.get_by_role("link", name="https://example.com/oven").get_attribute("rel") == "noopener noreferrer"
    assert inner_texts(page.locator("#linked a")) == ["Bakery"]
    page.evaluate("scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(100)
    top = page.evaluate("scrollY")
    page.locator(".text a", has_text="Bakery").last.click()
    title(page, "Bakery")
    assert page.evaluate("scrollY") == 0 and top > 500
    page.locator("#bar").get_by_role("link", name="Oven").click()
    title(page, "Oven")
    page.wait_for_timeout(400)
    assert abs(page.evaluate("scrollY") - top) < 3, (page.evaluate("scrollY"), top)
    page.set_viewport_size({"width": 560, "height": 400})
    page.get_by_role("link", name="the decisions").click()
    title(page, "Bakery")
    page.wait_for_timeout(100)
    at = page.get_by_role("heading", name="Decisions").evaluate("el => el.getBoundingClientRect().top")
    assert -1 < at < 400, f"the heading is at {at}"


def check_a_heading_in_a_note_has_more_room_above_it_than_a_paragraph(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at=f"#/note/{OVEN}")
    page.locator(".note .text h2").first.wait_for()
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        gaps = page.evaluate("""[...document.querySelectorAll('.note .text > *')].slice(1).map(el => [
            /^H[12]$/.test(el.tagName), el.getBoundingClientRect().top - el.previousElementSibling.getBoundingClientRect().bottom])""")
        above = [gap for heading, gap in gaps if heading]
        others = [gap for heading, gap in gaps if not heading]
        assert above and others and min(above) > max(others), f"at {width} px: headings {above}, the rest {others}"


def check_obsidian_opens_and_is_counted(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at=f"#/note/{OVEN}")
    link = page.locator(".row").get_by_role("link", name="Open in Obsidian")
    assert (link.get_attribute("href") or "").startswith("obsidian://open?path=")
    link.evaluate("el => el.addEventListener('click', event => event.preventDefault())")
    link.click()
    go(page, "#/search/oven")
    page.locator(".hit").first.wait_for()
    go(page, "#/")
    page.get_by_text("Last 7 days: opened 2 times, 1 search, 1 note opened in Obsidian.").wait_for()


def check_search_as_you_type(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.keyboard.press("/")
    page.keyboard.type("oven")
    page.wait_for_url("**/#/search/oven")
    page.locator(".hit mark", has_text=re.compile("^oven$", re.IGNORECASE)).first.wait_for()
    assert page.evaluate("document.activeElement.id") == "q"
    names = inner_texts(page.locator(".hit a"))
    assert names[0] == "Oven" and "Deploying the shop" in names and page.locator(".hit mark").first.inner_text().lower() == "oven", names
    assert "Old oven" not in names
    page.get_by_label("Include archive").check()
    page.get_by_role("link", name="Old oven").wait_for()
    assert page.locator("#projects-known option").evaluate_all("all => all.map(one => one.value)") == ["Bakery", "Garden"]
    page.get_by_label("Project").fill("Bakery")
    page.get_by_role("link", name="Old oven").wait_for(state="detached")
    assert page.evaluate("document.activeElement.dataset.k") == "only project"
    page.get_by_label("Project").fill("")
    page.get_by_role("link", name="Deploying the shop").wait_for()
    page.locator("#q").focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement === document.querySelectorAll('.hit a')[1]")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    assert page.evaluate("document.activeElement.id") == "q"
    page.keyboard.press("Enter")
    read_on(page)
    title(page, "Oven")
    page.locator("#bar").get_by_role("link", name="Search").click()
    page.get_by_role("link", name="Deploying the shop").click()
    title(page, "What agents remember")
    page.get_by_text("Push to main, then wait for the oven page.").wait_for()
    go(page, "#/search/frost")
    page.get_by_role("link", name="10 Mar").click()
    read_on(page)
    title(page, "2026-03-10")
    theirs = s.beside("thread-bakery", "acme", at="#/search/form")
    theirs.locator(".hit", has_text="10 Mar").first.wait_for()
    theirs.get_by_role("link", name="10 Mar").first.click()
    theirs.locator("#log mark", has_text="form").first.wait_for()
    assert "#/log?day=2026-03-10" in theirs.url, "a day the account can't open isn't a link to the whole log"


def check_a_snippet_is_one_line_of_text(site: Callable[..., Site]) -> None:
    """Each match sits right after the text before it, or starts a new line
    at the snippet's left edge: the snippet wraps as text, never as columns."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    page.locator(".hit mark").first.wait_for()
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        gaps = page.evaluate("""[...document.querySelectorAll('.hit mark')].map(mark => {
            const before = mark.previousSibling, own = mark.getClientRects()[0];
            if (!before || before.nodeType !== Node.TEXT_NODE || !before.textContent.trim()) return 0;
            const range = document.createRange();
            range.selectNodeContents(before);
            const end = [...range.getClientRects()].at(-1);
            return Math.abs(own.top - end.top) < 2 ? own.left - end.right : own.left - mark.parentElement.getBoundingClientRect().left;
        })""")
        assert gaps and all(abs(gap) < 2 for gap in gaps), f"at {width} px a match stands apart from its text: {gaps}"
        assert page.evaluate("document.querySelector('.hit').getBoundingClientRect().height") < 200, f"at {width} px a result is a column"


def check_a_later_answer_never_replaces_a_newer_one(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    slow: list[Route] = []
    page.route("**/api/search", lambda route: slow.append(route) if '"fro"' in (route.request.post_data or "") else route.continue_())
    page.locator("#q").fill("fro")
    soon(page, lambda: bool(slow))
    page.locator("#q").fill("oven")
    page.locator(".hit a", has_text="Oven").first.wait_for()
    slow[0].continue_()
    page.wait_for_timeout(500)
    assert page.locator(".hit a", has_text="Oven").count() and page.locator(".hit", has_text="frost").count() == 0


def check_memories_are_corrected_and_deleted(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    tools = s.vault.parent / "home/.claude/projects/-code-garden/memory/tools.md"
    page = s.beside(SHOP, at="#/memories")
    assert inner_texts(page.locator(".card:not(#new) h2"))[0] == "In your notes"
    only, text = page.get_by_label("Show only memories with this text"), page.get_by_label("The text of Garden tools")
    only.press_sequentially("shed")
    assert page.locator(".memory").count() == 1 and only.input_value() == "shed"
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()
    text.fill(text.input_value().replace("shed", "cellar"))
    page.get_by_role("button", name="Save").click()
    page.get_by_text("Saved.").wait_for()
    assert "In the cellar." in tools.read_text(encoding="utf-8")
    only.fill("")
    page.get_by_role("button", name="Edit").click()
    text.fill("Mine")
    tools.write_text("---\nname: Garden tools\n---\n\nOn the roof.\n", encoding="utf-8")
    page.get_by_role("button", name="Save").click()
    page.get_by_text("This changed meanwhile.").wait_for()
    page.get_by_text("On the roof.").wait_for()
    assert text.input_value() == "Mine" and "roof" in tools.read_text(encoding="utf-8")
    page.get_by_role("button", name="Cancel").click()
    page.get_by_role("button", name="Delete").click()
    assert tools.exists() and page.get_by_text("Delete this memory?").count() == 1
    page.get_by_role("button", name="Delete", exact=True).click()
    page.locator(".toast", has_text="Deleted.").wait_for()
    assert not tools.exists()
    page.locator("summary", has_text="Deleted in the last 30 days, 1").click()
    page.locator(".item").get_by_role("button", name="Undo").click()
    page.get_by_text("It is back.").wait_for()
    assert "roof" in tools.read_text(encoding="utf-8")
    theirs = s.beside("thread-bakery", "acme", at="#/memories")
    assert "Garden tools" not in theirs.locator("#app").inner_text()
    answers(theirs, "/api/memories", lambda said: [one.update(writable=False) for one in said["memories"]])
    poll(theirs)
    memory(theirs, "Deploying").locator("summary").click()
    theirs.get_by_text("Only the personal account can change this one.").wait_for()
    assert theirs.get_by_role("button", name="Edit").count() == 0


def check_undo_changes_back_what_was_changed(site: Callable[..., Site]) -> None:
    """With lines the agent put above it since the page was drawn."""
    s, page = working(site)
    go(page, f"#/note/{BAKERY}")
    objective(page, "Third").wait_for()
    for act, told in ((lambda: reword(page, "Third", "Third, better"), "Reworded."), (lambda: objective(page, "Third").get_by_role("checkbox").click(), "Ticked."),
                      (lambda: (page.get_by_role("button", name="Change: Third").click(), page.get_by_role("button", name="Move to Later").click()), "Moved to Later.")):
        before = note_of(s).replace("- [ ] First\n", f"- [x] {told} by the agent ✅ 2026-03-02\n- [ ] First\n")
        (s.vault / BAKERY).write_text(before, encoding="utf-8", newline="\n")
        act()
        if told == "Reworded.":
            page.keyboard.press("Enter")
        toast = page.locator(".toast", has_text=told)
        toast.wait_for()
        assert note_of(s) != before
        toast.get_by_role("button", name="Undo").click()
        soon(page, lambda before=before: note_of(s) == before)
        page.wait_for_timeout(200)


def check_a_correction_saved_twice_is_no_change_by_another(site: Callable[..., Site]) -> None:
    """What stands there is the person's own text: from the save before, while
    they typed on, and from one of which nobody knows whether it was done."""
    s, page = working(site, at="#/memories")
    tools, form = s.vault.parent / "home/.claude/projects/-code-garden/memory/tools.md", page.locator("form.edit")
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()

    def types(old: str, new: str) -> None:
        form.locator("textarea").fill(form.locator("textarea").input_value().replace(old, new))

    held: list[Route] = []
    page.route("**/api/memories/change", held.append)
    types("shed", "cellar")
    form.get_by_role("button", name="Save").click()
    soon(page, lambda: len(held) == 1)
    types("cellar", "cellar, behind the door")
    held[0].continue_()
    toast(page, "Saved.")
    page.unroute("**/api/memories/change")
    ends = iter((True, False))

    def lost(route: Route) -> None:
        if next(ends, None):
            route.fetch()
        route.abort()

    page.route("**/api/memories/change", lost)
    form.get_by_role("button", name="Save").click()
    form.get_by_text("No answer came, so this may be saved already.").wait_for()
    assert "In the cellar, behind the door." in tools.read_text(encoding="utf-8")
    page.unroute("**/api/memories/change")
    types("behind", "right behind")
    form.get_by_role("button", name="Save").click()
    form.wait_for(state="detached")
    assert page.get_by_text("This changed meanwhile.").count() == 0 and "In the cellar, right behind the door." in tools.read_text(encoding="utf-8")
    s.trouble[:] = [one for one in s.trouble if "ERR_FAILED" not in one]


def check_a_question_about_one_memory_outlasts_the_answer_about_another(site: Callable[..., Site]) -> None:
    def two(vault: Path) -> None:
        shop(vault)
        folder = vault.parent / "home/.claude/projects/-code-garden/memory"
        (folder / "seeds.md").write_text("---\nname: Garden seeds\n---\n\nIn the drawer.\n", encoding="utf-8")

    s = site(two, page_world)
    folder, page, held = s.vault.parent / "home/.claude/projects/-code-garden/memory", s.beside(SHOP, at="#/memories"), []
    page.route("**/api/memories/delete", held.append)
    tools, seeds = memory(page, "Garden tools"), memory(page, "Garden seeds")
    for one in (tools, seeds):
        one.locator("summary").click()
    tools.get_by_role("button", name="Delete").click()
    tools.get_by_role("button", name="Delete", exact=True).click()
    soon(page, lambda: len(held) == 1)
    seeds.get_by_role("button", name="Delete").click()
    seeds.get_by_text("Delete this memory?").wait_for()
    held[0].continue_()
    page.locator(".toast", has_text="Deleted.").wait_for()
    assert tools.count() == 0 and seeds.get_by_text("Delete this memory?").count() == 1
    page.unroute("**/api/memories/delete")
    seeds.get_by_role("button", name="Delete", exact=True).click()
    soon(page, lambda: seeds.count() == 0)
    assert not list(folder.glob("tools.md")) and not list(folder.glob("seeds.md"))


def check_typed_text_outlives_its_memory(site: Callable[..., Site]) -> None:
    s, page = working(site, at="#/memories")
    tools = s.vault.parent / "home/.claude/projects/-code-garden/memory/tools.md"
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()
    page.locator("textarea").fill("In my words")
    with unaware(page):
        tools.unlink()
        page.get_by_role("button", name="Save").click()
        page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
    assert page.locator("textarea").input_value() == "In my words" and memory(page, "Garden tools").count() == 0
    s.trouble[:] = [text for text in s.trouble if "404" not in text]


def check_typed_text_isnt_called_gone_while_its_memory_is_held(site: Callable[..., Site], shots: Path) -> None:
    """The list says that it leaves one out, and the text can be saved once
    the memory can be read."""
    s, page = working(site, at="#/memories")
    tools = s.vault.parent / "home/.claude/projects/-code-garden/memory/tools.md"
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()
    page.locator("textarea").fill(tools.read_text(encoding="utf-8").replace("shed", "cellar"))
    page.locator("textarea").blur()
    held = {"now": True}

    def without(said: dict) -> None:
        if held["now"]:
            said.update(left_out=True, memories=[one for one in said["memories"] if one["title"] != "Garden tools"])

    answers(page, "/api/memories", without)
    page.goto(page.url.split("#")[0] + "#/")
    page.goto(page.url.split("#")[0] + "#/memories")
    page.get_by_text("It may still be there, but it can't be read now. Your text is kept.").wait_for()
    page.get_by_text("Not every memory is listed: one can't be read now.").wait_for()
    assert not page.get_by_text("This is gone").count() and "cellar" in page.locator("textarea").input_value()
    page.screenshot(path=shots / "memory-held.png")
    held["now"] = False
    page.goto(page.url.split("#")[0] + "#/")
    page.goto(page.url.split("#")[0] + "#/memories")
    page.get_by_role("button", name="Save").click()
    page.get_by_text("Saved.").wait_for()
    assert "cellar" in tools.read_text(encoding="utf-8") and not page.get_by_text("can't be read now").count()


def handled(page: Page) -> None:
    """Until the page has read every answer it asked for (`ANSWERS_HANDLED`).
    Polled from here: the page's CSP refuses the string `wait_for_function`
    evaluates once an init script is in place."""
    for _ in range(600):
        if page.evaluate("window.asking") == 0:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"{page.evaluate('window.asking')} answers never read")


FAILS_ONCE = {
    "/api/note": ("#/note/01-Projects/Bakery/Oven.md", None, ".card.note .text"),
    "/api/roadmap": ("#/project/01-Projects/Bakery/Bakery.md", None, "[aria-label=Roadmap] ol, [aria-label=Roadmap] .muted"),
    "/api/search": ("#/search/oven", None, ".hit"),
    "/api/access": ("#/settings/access", None, "[data-k='access look']"),
    "/api/load-tree": ("", "how", "#fills.how .turn"),
    "/api/split": ("", None, "#fills"),
}
"""Each question's view, what is pressed for it, and what stands there once it was answered."""


def fails_once(asked: list[int], status: int) -> Callable[[Route], None]:
    def handle(route: Route) -> None:
        asked.append(1)
        route.fulfill(status=status, json={"error": "Not now"}) if len(asked) == 1 else route.continue_()

    return handle


def check_what_the_server_couldnt_answer_is_asked_again(site: Callable[..., Site]) -> None:
    """An error of the server's own passes; what it refuses is asked once,
    until a person tries again. A document has a tag, which says by itself
    that there is something to load. What fills the thread is known, but
    where it is what is asked for: its answer is news for how it got here."""
    s, document = site(shop, page_world), "/api/note"
    for path, (at, press, there) in FAILS_ONCE.items():
        for status in (500, 400) if path != document else (500,):
            page, asked = s.beside(SHOP), list[int]()

            page.route(re.compile(re.escape(path) + r"(\?.*)?$"), fails_once(asked, status))
            if path == "/api/split":
                answers(page, "/api/thread", lambda said: said["context"].update(split=None))
            go(page, at) if at else page.reload()
            page.locator(f"[data-k='{press}']").click() if press else None
            soon(page, lambda asked=asked: len(asked) == 1)
            page.wait_for_timeout(200)
            page.clock.fast_forward(2_000)
            if status == 500:
                soon(page, lambda asked=asked: len(asked) == 2)
                page.locator(there).first.wait_for()
                assert not page.get_by_role("button", name="Try again").count(), path
            else:
                page.wait_for_timeout(300)
                page.clock.fast_forward(10_000)
                page.wait_for_timeout(300)
                assert len(asked) == 1, (path, len(asked))
            close_tab(page)
    s.trouble[:] = [text for text in s.trouble if "500" not in text and "400" not in text]


def check_an_age_goes_on_while_nothing_changes(site: Callable[..., Site]) -> None:
    """Health stays open from the morning on: nothing of it changes and no
    midnight comes."""
    page = site(shop, page_world).page
    checked = (ui_world.NOW - dt.timedelta(hours=2, minutes=5)).isoformat()
    answers(page, "/api/home", lambda home: home["health"].update(lint={"errors": 0, "warnings": 1, "checked_at": checked}))
    page.reload()
    go(page, "#/health")
    page.get_by_text("checked 2 hours ago").wait_for()
    shell.settled(page)
    asked = shell.requests_of(page)
    page.clock.fast_forward(5 * 3_600_000)
    page.get_by_text("checked 7 hours ago").wait_for(timeout=3_000)
    assert "/api/home?poll=1" not in [path for _, path in asked], "something did change"


def check_what_goes_on_failing_is_asked_ever_more_seldom(site: Callable[..., Site]) -> None:
    """Two of them side by side: the project's roadmap, and the project itself
    without a tag that would say when it is over."""
    s, asked = site(shop, page_world), list[str]()
    page = s.page
    fails = lambda route: (asked.append(route.request.url.rpartition("/")[2]), route.fulfill(status=500, json={"error": "The disk is full"}))  # noqa: E731
    for path in ("roadmap", "project"):
        page.route(f"**/api/{path}", fails)
    go(page, f"#/project/{BAKERY}")
    soon(page, lambda: len(asked) >= 1)
    for _ in range(25):
        page.clock.fast_forward(1_000)
        page.wait_for_timeout(120)
    assert all(3 <= asked.count(one) <= 6 for one in ("project", "roadmap")), asked
    go(page, "#/memories")
    page.wait_for_timeout(300)
    gone = asked.count("roadmap")
    page.clock.fast_forward(120_000)
    page.wait_for_timeout(500)
    assert asked.count("roadmap") == gone, "nobody looks at it any more"
    shell.expected_trouble(s, "500")


def check_an_unchanged_answer_draws_nothing(site: Callable[..., Site]) -> None:
    """Waits for the page to have handled every answer it asked for, not for
    a fixed time: under load a view's first answers came after 500 ms and
    were counted as a redraw. The count starts before the page asks
    anything, so a slow first answer (the thread's split) is waited for too."""
    s, page = working(site, at="#/memories")
    count = "window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})"
    page.evaluate(count)
    for at, path in (("", "memories"), (f"#/note/{OVEN}", "note"), (f"#/note/{BAKERY}", "note"), ("#/objectives", "objectives")):
        if at:
            with page.expect_response(f"**/api/{path}"):
                go(page, at)
        handled(page)
        page.evaluate("window.drawn = 0")
        with page.expect_response(f"**/api/{path}"):
            poll(page)
        handled(page)
        assert page.evaluate("drawn") == 0, path


def check_a_result_stays_open_after_typing(site: Callable[..., Site]) -> None:
    """What a typed letter asks for comes after the click: neither the peek
    nor the note opened from it gives way to that search."""
    s, page = working(site, at="#/search/oven")
    click = """isRead => {
        const box = document.querySelector("[data-k='only project']"), hit = document.querySelector(".hit a");
        box.value = "Bak";
        box.dispatchEvent(new Event("input"));
        hit.click();
        if (isRead) document.querySelector("#peek [data-k='open peek']").click();
    }"""
    page.evaluate(click, False)
    soon(page, lambda: "project=Bak" in page.url)
    page.wait_for_timeout(300)
    peek_of(page).get_by_role("heading", name="Oven").first.wait_for()
    page.keyboard.press("Escape")
    go(page, "#/search/oven")
    page.locator(".hit").first.wait_for()
    page.evaluate(click, True)
    page.wait_for_timeout(700)
    assert "#/note/" in page.url, page.url


def check_a_project_typed_slowly_keeps_every_letter(site: Callable[..., Site]) -> None:
    """The answer for the first letter comes just after the second key."""
    s, page = working(site, at="#/search/oven")
    page.locator(".hit").first.wait_for()
    page.evaluate("""() => {
        const real = window.fetch;
        window.fetch = async (path, options) => {
            const answer = await real(path, options);
            if (path === "/api/search" && JSON.parse(options.body).project === "B") {
                const box = document.querySelector("[data-k='only project']");
                box.value = "Ba";
                box.dispatchEvent(new Event("input"));
                setTimeout(() => { window.kept = document.querySelector("[data-k='only project']").value; }, 80);
            }
            return answer;
        };
    }""")
    page.get_by_label("Project").fill("B")
    page.wait_for_timeout(700)
    assert page.evaluate("window.kept") == "Ba", "a letter typed while the search ran is lost"
    page.wait_for_timeout(300)
    assert page.url.endswith("#/search/oven?project=Ba"), page.url
    page.evaluate("""() => {
        const type = (box, text) => { box.value = text; box.dispatchEvent(new Event("input")); };
        type(document.querySelector("[data-k='only project']"), "Garden");
        type(document.querySelector("#q"), "oven x");
    }""")
    page.wait_for_timeout(400)
    assert page.url.endswith("#/search/oven%20x?project=Garden"), page.url


def check_images_arrive_without_redrawing_the_note(site: Callable[..., Site]) -> None:
    """Counted once every listed thread's context is measured, so what the
    background measuring brings (a bar's colours) isn't counted as a redraw
    the images caused."""
    def many(vault: Path) -> None:
        shop(vault)
        for i in range(12):
            (vault / f"01-Projects/Bakery/p{i}.png").write_bytes(picture(60, 10 + i))
        ui_world.write(vault, OVEN, "# Oven\n\n" + "".join(f"![[p{i}.png]]\n\n" for i in range(12)))

    s = site(many, page_world)
    page = s.beside(SHOP)
    page.wait_for_function("import('/server.js').then(m => m.call('/api/active', {})).then(a => a.threads.every(t => t.groups))",
                           polling=200)
    page.wait_for_timeout(500)
    page.evaluate("window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})")
    go(page, f"#/note/{OVEN}")
    page.locator(".text img").nth(11).wait_for()
    assert page.evaluate("drawn") <= 3, page.evaluate("drawn")


def check_an_image_that_never_comes_is_given_up(site: Callable[..., Site]) -> None:
    """After the time that every document has, which is short here."""
    def one(vault: Path) -> None:
        shop(vault)
        (vault / "01-Projects/Bakery/p.png").write_bytes(picture(60, 10))
        ui_world.write(vault, OVEN, "# Oven\n\n![[p.png]]\n")

    page = site(one, page_world).beside(SHOP)
    page.evaluate("const real = AbortSignal.timeout.bind(AbortSignal); AbortSignal.timeout = ms => real(ms === 20000 ? 1500 : ms)")
    page.route("**/api/image*", lambda route: None)
    go(page, f"#/note/{OVEN}")
    page.locator("[data-image]", has_text="(it couldn't be shown)").wait_for(timeout=6_000)


# --- v17/10: the other views in Ridge ------------------------------------------

READING = "01-Projects/Bakery/Reading.md"
IDENT = "the-fullest-thread.frees-about-this-much-before-it-compacts-"
FITS = "frees-about-this-much-before-it-compacts"
"""A name in inline code narrower than the column at 400 px, where IDENT is wider."""
assert len(IDENT) == 60
FAR = "sourdough"
"""A word only the Reading note's last part holds, far below its start."""
WORDY = ("The oven keeps a steady heat once the stone has soaked for an hour, and the loaves that go in first take the most of it, "
         "so the order of the trays matters more than the minutes on the dial or the colour of the crust at the end of the day.")


def reading_text() -> str:
    """Over three screens at every width: long paragraphs, a 60-character
    name in inline code at several places in a line, a table wider than any
    column, and headings for a contents list."""
    parts = ["---\ntype: note\n---\n\n# Reading\n"]
    for section in range(4):
        parts.append(f"## Part {section + 1}\n")
        for i in range(3):
            lead = "word " * (i * 3 + section)
            parts.append(f"{WORDY} {lead}Then `{IDENT}`, and {WORDY}\n")
        parts.append(f"### Notes on part {section + 1}\n\n{WORDY} {'word ' * section}Then `{FITS}`, and {WORDY}\n")
    parts.append("## Times\n\n| " + " | ".join(f"Column {i} with a long name" for i in range(8)) + " |\n|"
                 + "--|" * 8 + "\n| " + " | ".join(f"value {i} of the row" for i in range(8)) + " |\n")
    long_line = "Starter " * 30 + f"then the {FAR} goes in with " + "flour " * 40 + "at the very end."
    parts.append(f"## The end\n\n{WORDY}\n\n{long_line}\n\nA `code` word, a | pipe and **bold** {FAR} text.\n")
    return "\n".join(parts)


def reading(vault: Path) -> None:
    shop(vault)
    ui_world.write(vault, READING, reading_text())
    page_world.git(vault, "add", "-A")
    page_world.git(vault, "commit", "-qm", "reading")
    page_world.git(vault, "push", "-q")


def check_a_notes_contents_follow_a_resize(site: Callable[..., Site]) -> None:
    """A note is long when it is over three screens tall: the window grows
    or shrinks without a reload, and the contents list comes and goes with
    it (10's critic)."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/note/{READING}")
    page.locator(".note .text p").first.wait_for()
    nav = page.locator("nav.contents")
    tall = page.evaluate("document.querySelector('.reading .note').offsetHeight")
    for height, shown in ((tall // 3 + 200, False), (tall // 3 - 200, True), (tall // 3 + 200, False)):
        page.set_viewport_size({"width": 1280, "height": height})
        soon(page, lambda shown=shown: nav.is_visible() == shown)


def check_a_line_of_note_text_is_at_most_75_characters(site: Callable[..., Site]) -> None:
    """F10, R10: the text is set to a measure; at 1280 no line holds more than 75 characters."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/note/{READING}")
    page.locator(".note .text p").first.wait_for()
    widest = page.evaluate("""() => {
        let most = 0;
        for (const p of document.querySelectorAll('.note .text p')) {
            const lines = new Map(), walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
            for (let node = walker.nextNode(); node; node = walker.nextNode()) {
                for (let i = 0; i < node.length; i++) {
                    const range = document.createRange();
                    range.setStart(node, i);
                    range.setEnd(node, i + 1);
                    const rect = range.getClientRects()[0];
                    if (!rect) continue;
                    const top = Math.round(rect.top);
                    lines.set(top, (lines.get(top) ?? 0) + 1);
                }
            }
            most = Math.max(most, ...lines.values());
        }
        return most;
    }""")
    assert 55 <= widest <= 75, f"the widest line holds {widest} characters"


def check_inline_code_breaks_only_when_wider_than_its_column(site: Callable[..., Site]) -> None:
    """F10: a name in inline code moves to the next line whole; it is cut
    only when it is wider than the column itself. At 400 px IDENT is wider
    than the column, so FITS, which isn't, is held to it there (10's critic)."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/note/{READING}")
    page.locator(".note .text code").first.wait_for()
    for width, name, count in [*((width, IDENT, 12) for width in WIDTHS), *((width, FITS, 4) for width in WIDTHS)]:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        found = page.evaluate("""name => [...document.querySelectorAll('.note .text code')].filter(el => el.textContent === name).map(el => {
            const inside = document.createRange();
            inside.selectNodeContents(el);
            const rects = [...inside.getClientRects()].filter(rect => rect.width > 0), column = el.closest('p').clientWidth, range = document.createRange();
            range.setStart(el.nextSibling, 0);
            range.setEnd(el.nextSibling, 1);
            const [own, last] = [range.getClientRects()[0], rects.at(-1)], comma = own.top < last.bottom - 2 && own.bottom > last.top + 2;
            const style = getComputedStyle(el), padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
            return [new Set(rects.map(rect => Math.round(rect.top))).size, rects.reduce((sum, rect) => sum + rect.width, padding), column, comma];
        })""", name)
        assert len(found) == count, found
        if name == FITS:
            assert all(wide <= column for _, wide, column, _ in found), f"at {width} px {name} is wider than its column: {found}"
        split = [(lines, round(wide), column) for lines, wide, column, _ in found if lines > 1 and wide <= column]
        assert not split, f"at {width} px a name that fits its column is cut: {split}"
        assert all(comma for *_, comma in found), f"at {width} px a comma stands alone on a line"
        print(f"  {width} px: {name[:12]}… is {round(found[0][1])} px, the column {found[0][2]} px")
        if width == 1280 and name == IDENT:
            assert found[0][1] <= found[0][2], "the name is wider than the column even at 1280"


def check_a_wide_table_scrolls_inside_itself(site: Callable[..., Site]) -> None:
    """F10, R10: the page never scrolls sideways; the table does, its cells unwrapped."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/note/{READING}")
    table = page.locator(".note .wide").first
    table.wait_for()
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        fits(page, "the note")
        inside, shown = table.evaluate("el => [el.scrollWidth, el.clientWidth]")
        assert inside > shown, f"at {width} px the table doesn't scroll: {inside} in {shown}"
        tall = table.evaluate("el => [...el.querySelectorAll('th, td')].filter(cell => cell.getClientRects().length && cell.scrollHeight > 40).length")
        assert tall == 0, f"at {width} px {tall} cells wrap"


def check_a_long_note_has_a_contents_list(site: Callable[..., Site]) -> None:
    """R10: a note over three screens lists its h2 and h3; a short one has none."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/note/{READING}")
    contents = page.get_by_role("navigation", name="Contents")
    contents.wait_for()
    names = inner_texts(contents.get_by_role("link"))
    assert names[:3] == ["Part 1", "Notes on part 1", "Part 2"] and names[-2:] == ["Times", "The end"], names
    contents.get_by_role("link", name="Part 3", exact=True).click()
    page.wait_for_timeout(200)
    at = page.get_by_role("heading", name="Part 3", exact=True).evaluate("el => el.getBoundingClientRect().top")
    assert -1 < at < 300, f"the heading is at {at}"
    go(page, f"#/note/{BAKERY}")
    page.locator(".objective").first.wait_for()
    page.wait_for_timeout(100)
    assert page.get_by_role("navigation", name="Contents").count() == 0


def check_a_search_result_lands_on_its_line_marked(site: Callable[..., Site]) -> None:
    """F8: the note opens with the matched line in view and its words marked."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/search/{FAR}")
    page.locator(".hit a", has_text="Reading").click()
    read_on(page)
    title(page, "Reading")
    marked = page.locator(".note .text mark", has_text=FAR).first
    marked.wait_for()
    page.wait_for_timeout(300)
    top = marked.evaluate("el => el.getBoundingClientRect().top")
    assert 0 <= top <= page.viewport_size["height"] - 20, f"the match is at {top}"  # type: ignore[index]
    assert page.evaluate("scrollY") > 900


def check_a_search_line_no_longer_in_the_note_says_so(site: Callable[..., Site]) -> None:
    """The note changed after the search: the line it found is gone, and the
    note says so at its top rather than open as if nothing was asked
    (10's critic)."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/search/{FAR}")
    hit = page.locator(".hit a", has_text="Reading")
    hit.wait_for()
    ui_world.write(s.vault, READING, reading_text().replace(FAR, "rye"))
    hit.click()
    read_on(page)
    title(page, "Reading")
    page.locator(".note .text p").first.wait_for()
    said = page.locator(".note [role=status]")
    said.wait_for()
    assert squeeze(said.inner_text()) == f"\u201c{FAR}\u201d isn't in this note now: it changed after the search.", said.inner_text()
    assert page.locator(".note mark").count() == 0


def check_a_log_result_is_a_link_to_its_day(site: Callable[..., Site]) -> None:
    """F8: also for an account that can't open the day's note."""
    s = site(shop, page_world)
    for page in (s.beside(SHOP, at="#/search/frost"), s.beside("thread-bakery", "acme", at="#/search/form")):
        hit = page.locator(".hit", has=page.locator(".tag, span", has_text="Log")).first
        hit.wait_for()
        assert hit.locator("a").count() == 1, hit.inner_html()
        assert hit.locator("b").count() == 0


def check_no_snippet_shows_a_backtick_or_ends_inside_a_word(site: Callable[..., Site]) -> None:
    s = site(reading, page_world)
    source = reading_text()
    page = s.beside(SHOP, at=f"#/search/{FAR}")
    page.locator(".hit").first.wait_for()
    snippets = inner_texts(page.locator(".hit .snippet"))
    assert snippets and not any("`" in text or "|" in text or "**" in text for text in snippets), snippets
    words = set(re.findall(r"\w+", source))
    for text in snippets:
        for end in (re.findall(r"\w+", text)[:1] + re.findall(r"\w+", text)[-1:]):
            assert end in words, f"{end!r} is a cut word: {text}"


def check_health_names_errors_and_gives_every_command_copy(site: Callable[..., Site]) -> None:
    """F5, F11: errors first in the summary; an older machine marked; code drawn as code; Copy on every command."""
    def linted(vault: Path) -> None:
        shop(vault)
        lint.write_state(vault, [lint.Finding("error", f"n{i}.md", "x", "m") for i in range(2)] + [lint.Finding("warn", "w.md", "x", "m")], {})

    s = site(linted, page_world)
    page = s.beside(SHOP, at="#/health")
    summary = page.locator("#health .summary")
    summary.wait_for()
    said = squeeze(summary.inner_text())
    assert said.startswith("6 checks failed, 2 errors in notes, 3 warnings, 1 warning in notes;"), said
    page.get_by_text("older than this one").first.wait_for()
    assert page.locator("#health").get_by_text("`").count() == 0, "a backtick is drawn"
    commands = page.locator("#health code.command")
    assert commands.count() >= 2
    for i in range(commands.count()):
        row = commands.nth(i).locator("xpath=..")
        assert row.get_by_role("button", name="Copy command").count() == 1, row.inner_text()


def check_health_expects_the_pin_only_of_a_machine_below_it(site: Callable[..., Site]) -> None:
    """v21/08: as doctor and the session start have it, by the numbers and not
    as text. A build of one's own counts as below each version."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    versions = {"0.21.9": "0.21.9, expected 0.22.0", "0.22.0": "0.22.0", "0.100.0": "0.100.0",
                "0.22.0.dev1": "0.22.0.dev1, expected 0.22.0 · older than this one (0.1.0)"}

    def pinned(home: dict) -> None:
        home["health"] |= {"pin": "0.22.0", "installed": "0.1.0"}
        for machine, version in zip(home["health"]["machines"], versions, strict=True):
            machine["erudition"] = version
    answers(page, "/api/home", pinned)
    go(page, "#/health")
    cells = page.locator("#health .machine-table tr td:last-child")
    page.locator("#health .machine-table").get_by_text("0.100.0").wait_for()
    assert [squeeze(text) for text in inner_texts(cells)] == list(versions.values()), inner_texts(cells)


LATER = "Memory/later.md"


def check_new_without_a_mark_names_the_servers_days(site: Callable[..., Site]) -> None:
    """With no mark, the heading names the days the server counts back, as
    `/api/memories` sends them; the page holds no number of its own."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    answers(page, "/api/memories", lambda said: said["new"].update(days=3))
    go(page, "#/memories")
    page.locator("#new li").first.wait_for()
    assert squeeze(page.locator("#new h2").text_content()) == "New in the last 3 days", page.locator("#new h2").text_content()


def check_new_since_you_last_looked(site: Callable[..., Site]) -> None:
    """D17: what is new sits at the top of Memories, newest first, under "New
    in the last 7 days" until a mark, then "New since" the mark in any tab;
    "Mark all 4 seen" empties it and the rail's count; a memory saved after the list
    was drawn is still new after it. The decision is the Bakery's dated line of
    2026-03-09, the memories page_world's, all dated before the server's
    clock (`ui_world.NOW`)."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/memories")
    new = page.locator("#new")
    new.locator("li").first.wait_for()
    assert squeeze(new.locator("h2").text_content()) == "New in the last 7 days", new.locator("h2").text_content()
    rows = [squeeze(text).lower() for text in inner_texts(new.locator("li"))]
    assert len(rows) == 4 and rows[0].startswith("decision") and "prices in one table." in rows[0] and "bakery" in rows[0], rows
    assert new.get_by_role("link", name="prices in one table.").get_attribute("href") == f"#/project/{BAKERY}"
    page.locator("#rail .places a", has_text="4 new").wait_for()
    with unaware(page), page.expect_request("**/api/seen") as asked:
        ui_world.write(s.vault, LATER, "---\nname: Later\ncreated: 2026-03-10T09:01:00+01:00\n---\n\nSaved after the list was drawn.\n")
        new.get_by_role("button", name=re.compile("^Mark ")).click()
    assert asked.value.post_data_json == {"at": "2026-03-09T08:00:00+00:00", "decided": "2026-03-09"}, asked.value.post_data_json
    page.locator("#new").wait_for(state="detached")
    page.locator("#rail .places a", has_text="1 new").wait_for()
    come_back(page)
    page.locator("#new li", has_text="Later").wait_for()
    assert page.locator("#new li").count() == 1
    other = s.beside(SHOP, at="#/memories")
    other.locator("#new li", has_text="Later").wait_for()
    assert squeeze(other.locator("#new h2").text_content()) == "New since 9 Mar, 09:00", other.locator("#new h2").text_content()
    other.close()
    page.route("**/api/seen", lambda route: route.fulfill(status=500, json={"error": "disk full"}))
    page.locator("#new").get_by_role("button", name=re.compile("^Mark ")).click()
    page.locator("#new").get_by_text("Couldn't mark them seen").wait_for()
    assert page.locator("#new li").count() == 1
    poll(page)
    page.wait_for_timeout(300)
    page.locator("#rail .places a", has_text="1 new").wait_for()
    page.unroute("**/api/seen")
    page.locator("#new").get_by_role("button", name=re.compile("^Mark ")).click()
    page.locator("#new").wait_for(state="detached")
    soon(page, lambda: "new" not in page.locator("#rail .places a", has_text="Memories").inner_text())
    not_found(s)
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


def check_memories_list_when_what_is_new_cant_be_read_and_say_so(site: Callable[..., Site]) -> None:
    """A note interface that can't be read fails the new part alone: the
    memories list, and the new part says it couldn't be read, with a word."""
    def broken(vault: Path) -> None:
        shop(vault)
        ui_world.write(vault, "System/note-interface.toml", "[folders\n")

    s = site(broken, page_world)
    page = s.beside(SHOP, at="#/memories")
    page.locator(".memory summary").first.wait_for()
    new = page.locator("#new")
    new.get_by_text("This part couldn't be read.").wait_for()
    assert new.get_by_role("button", name=re.compile("^Mark ")).count() == 0, new.inner_text()


def check_a_memory_created_on_a_day_alone_is_seen_once_marked(site: Callable[..., Site]) -> None:
    """`created:` with a day and no time is a memory, not a decision: the
    button sends its moment and it stays off the list."""
    def dated(vault: Path) -> None:
        shop(vault)
        ui_world.write(vault, LATER, "---\nname: Day only\ncreated: 2026-03-10\n---\n\nSaved today.\n")
        saved = (ui_world.NOW - dt.timedelta(hours=1)).timestamp()
        os.utime(vault / LATER, (saved, saved))

    s = site(dated, page_world)
    page = s.beside(SHOP, at="#/memories")
    row = page.locator("#new li", has_text="Day only")
    row.wait_for()
    assert squeeze(row.locator(".mono").text_content()) == "Memory", row.inner_text()
    page.locator("#new").get_by_role("button", name=re.compile("^Mark ")).click()
    page.locator("#new").wait_for(state="detached")
    come_back(page)
    page.wait_for_timeout(500)
    assert page.locator("#new li", has_text="Day only").count() == 0, inner_texts(page.locator("#new"))


def check_a_decision_dated_today_is_seen_once_marked_and_a_later_memory_stays_new(site: Callable[..., Site]) -> None:
    """D17 with a decision dated the server's day: the button takes it off the
    list for good, and a memory saved after the list was drawn stays new."""
    def today(vault: Path) -> None:
        shop(vault)
        ui_world.write(vault, "01-Projects/Bakery/Bakery Decisions.md", "# Bakery decisions\n\n- 2026-03-10: ovens on at six.\n")

    s = site(today, page_world)
    page = s.beside(SHOP, at="#/memories")
    new = page.locator("#new")
    new.locator("li").first.wait_for()
    assert "ovens on at six." in new.locator("li").first.inner_text(), new.inner_text()
    assert new.locator("li a").first.get_attribute("href") == "#/note/01-Projects/Bakery/Bakery%20Decisions.md"
    with unaware(page), page.expect_request("**/api/seen") as asked:
        ui_world.write(s.vault, LATER, "---\nname: Later\ncreated: 2026-03-10T09:01:00+01:00\n---\n\nSaved after the list was drawn.\n")
        new.get_by_role("button", name=re.compile("^Mark ")).click()
    assert asked.value.post_data_json.get("decided") == "2026-03-10", asked.value.post_data_json
    page.locator("#new").wait_for(state="detached")
    come_back(page)
    page.locator("#new li", has_text="Later").wait_for()
    assert page.locator("#new li").count() == 1, page.locator("#new").inner_text()
    page.locator("#rail .places a", has_text="1 new").wait_for()


def check_new_items_are_drawn_newest_first(site: Callable[..., Site]) -> None:
    """With the server's list stubbed out of order."""
    s = site(shop, page_world)
    items = [{"kind": "memory", "title": "Middle", "path": None, "project": None, "at": "2026-03-09T12:00:00+00:00", "id": "m1"},
             {"kind": "decision", "title": "Newest", "path": BAKERY, "project": "Bakery", "at": "2026-03-10", "id": None},
             {"kind": "memory", "title": "Oldest", "path": None, "project": None, "at": "2026-03-08T07:00:00Z", "id": "m2"}]
    answers(s.context, "/api/memories", lambda said: said.update(new={"items": items, "total": 3}))
    page = s.beside(SHOP, at="#/memories")
    page.locator("#new li").first.wait_for()
    titles = inner_texts(page.locator("#new li .title"))
    assert titles == ["Newest", "Middle", "Oldest"], titles
    assert page.locator("#new li a").first.get_attribute("href") == f"#/project/{BAKERY}"
    page.get_by_role("link", name="Middle").click()
    soon(page, lambda: "open=m1" in page.url)
    s.context.unroute_all(behavior="ignoreErrors")


def check_memories_group_by_project(site: Callable[..., Site]) -> None:
    """A project folder's memories sit under the project the server names
    for them, two folders of one project in one group, and a copy says that
    name; a folder with no project keeps its place (11's critic)."""
    s = site(shop, page_world)
    bakery = {"letter": "B", "name": "Bakery", "path": BAKERY}

    def change(said: dict) -> None:
        first = said["memories"][0]
        said["memories"] = [{**first, "id": "p1", "title": "Oven times", "text": "One.", "where": "-code-shop", "project": bakery},
                            {**first, "id": "p2", "title": "Prices", "text": "Two.", "where": "Shop-Site", "project": bakery},
                            {**first, "id": "p3", "title": "Prices", "text": "Two.", "where": "-code-loose", "project": None}]
    answers(s.context, "/api/memories", change)
    page = s.beside(SHOP, at="#/memories")
    page.locator(".memory").first.wait_for()
    places = [squeeze(text) for text in inner_texts(page.locator("#app section.card > h2"))]
    assert [place.split(" ")[0] for place in places] == ["Bakery", "code-loose"], places
    assert page.locator("section.card", has=page.locator("h2", has_text="Bakery")).locator(".memory").count() == 2
    copies = [squeeze(text) for text in inner_texts(page.locator(".memory summary", has_text="Prices"))]
    assert sorted("also in Bakery" in text for text in copies) == [False, True], copies
    assert any("also in code-loose" in text for text in copies), copies
    s.context.unroute_all(behavior="ignoreErrors")


def check_memory_names_are_words_and_copies_say_where_else(site: Callable[..., Site]) -> None:
    """R12: a file's name joined by `_` reads as words, one written with
    hyphens stays as written; a project's place is named without the leading
    dash of Claude Code's folder name (10's and 11's critics)."""
    s = site(shop, page_world)

    def change(said: dict) -> None:
        first = said["memories"][0]
        said["memories"] += [{**first, "id": "x1", "title": "feedback_no_trailers", "where": "vault"},
                             {**first, "id": "x2", "where": "-code-elsewhere"},
                             {**first, "id": "x3", "title": "follow-up-plan", "text": "Another text.", "where": "vault"}]
        copied.append(first["title"])
    copied: list[str] = []
    answers(s.context, "/api/memories", change)
    page = s.beside(SHOP, at="#/memories")
    page.locator(".memory").first.wait_for()
    assert memory(page, "Feedback no trailers").count() == 1 and page.get_by_text("feedback_no_trailers").count() == 0
    assert memory(page, "follow-up-plan").count() == 1, "a hyphenated name stays as written"
    copies = [squeeze(text) for text in inner_texts(memory(page, copied[0]).locator("summary"))]
    assert len(copies) == 2 and all("also in" in text for text in copies), copies
    places = [squeeze(text) for text in inner_texts(page.locator("#app section.card > h2"))]
    assert "code-garden" in places and not [place for place in places if place.startswith("-")], places
    assert any("also in code-elsewhere" in text for text in copies), copies
    s.context.unroute_all(behavior="ignoreErrors")


def check_a_note_has_one_way_back(site: Callable[..., Site]) -> None:
    """R2: the band names where one came from, the view draws no back
    control of its own, and the way back keeps where one was."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    band = page.locator("#bar .crumbs")
    for start, word in (("#/search/oven", "Search"), ("#/memories", "Memories"), ("#/log", "Log"), (f"#/project/{BAKERY}", "Bakery")):
        go(page, start)
        go(page, f"#/note/{OVEN}")
        title(page, "Oven")
        assert page.locator("#app").get_by_role("button", name=re.compile("^Back")).count() == 0
        band.get_by_role("link", name=word).wait_for()
        band.get_by_role("link", name=word).click()
        soon(page, lambda start=start: page.url.endswith(start))
    go(page, "#/thread")
    page.locator(".change").wait_for()
    page.get_by_role("link", name="Oven").first.click()
    read_on(page)
    title(page, "Oven")
    band.get_by_role("link", name="Thread").click()
    title(page, "Order form and prices")


def check_the_whole_log_shows_every_line(site: Callable[..., Site]) -> None:
    s = site(much)
    home = s.document()
    total = sum(len(group["lines"]) for day in home["activity"]["days"] for group in day["projects"])
    go(s.page, "#/log")
    s.page.locator("#log .log").first.wait_for()
    assert s.page.locator("#log .log").count() == total > 12
    assert s.page.get_by_role("button", name=re.compile("^Show all")).count() == 0


def check_the_objectives_list_shows_each_projects_open_ones(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/objectives")
    page.locator(".objective").first.wait_for()
    text = page.locator("#app").inner_text()
    assert "Bakery" in text and "Garden" in text and "Holiday menu page" in text, text


def check_the_other_views_look_right(site: Callable[..., Site], shots: Path) -> None:
    """Each of 10's views, night and day, at 400, 560 and 1280: nothing
    scrolls sideways, axe finds nothing serious at each width (10's critic),
    and a screenshot of each."""
    for scheme in ("light", "dark"):
        s = site(reading, page_world, color_scheme=scheme)
        page = s.beside(SHOP)
        for name, at, ready in (("v10-note-long", f"#/note/{READING}", ".note .text p"), ("v10-note-project", f"#/note/{BAKERY}", ".objective"),
                                ("v10-search", f"#/search/{FAR}", ".hit"), ("v10-memories", "#/memories", "#new li"),
                                ("v10-health", "#/health", "#health .summary"), ("v10-log", "#/log", "#log .log"),
                                ("v10-objectives", "#/objectives", ".objective")):
            go(page, at)
            page.locator(ready).first.wait_for()
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(80)
                fits(page, name)
                page.screenshot(path=shots / f"{name}-{scheme}-{width}.png", full_page=True)
                try:
                    no_findings(page)
                except AssertionError as found:
                    raise AssertionError(f"{name}, {scheme}, {width} px: {found}") from None
        s.close()


def check_a_match_in_the_frontmatter_opens_the_properties(site: Callable[..., Site]) -> None:
    """F8: the Oven note's best line for "baking" is its `tags:` line."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/baking")
    page.locator(".hit a", has_text="Oven").first.click()
    read_on(page)
    title(page, "Oven")
    page.locator(".note details[open] mark", has_text="baking").wait_for()


def check_leaving_search_takes_its_count_off_the_status_line(site: Callable[..., Site]) -> None:
    """The status line is read out where it stands: a count left there would
    be said on Home, and so would a slow answer that comes after leaving."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    page.locator(".hit").first.wait_for()
    assert "result" in page.locator("#said").inner_text()
    go(page, "#/")
    page.locator("#app h2", has_text=re.compile("^Working now$", re.IGNORECASE)).wait_for()
    assert page.locator("#said").inner_text() == "", page.locator("#said").inner_text()


def check_memories_say_when_a_project_couldnt_be_found(site: Callable[..., Site]) -> None:
    """The memories still list, each without its project, and one line says
    why, with the route's own words."""
    s = site(shop, page_world)
    answers(s.context, "/api/memories", lambda said: said.update(problems=[{"part": "project", "message": "No vault here."}]))
    page = s.beside(SHOP, at="#/memories")
    page.locator(".memory summary").first.wait_for()
    page.locator("#app .bad").get_by_text("Some memories' projects couldn't be found.").wait_for()
    assert "No vault here." in page.locator("#app .bad").inner_text()


# --- v18/04: red off decoration --------------------------------------------


def check_search_names_a_hits_kind_in_words_and_a_memorys_place_plainly(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    page.locator(".hit").first.wait_for()
    assert page.locator(".hit .tag").count() == 0
    muted = role_color(page, "--text-muted")
    kinds = page.locator(".hit .kind").evaluate_all("all => all.map(kind => [kind.textContent, getComputedStyle(kind).color])")
    assert kinds and len(kinds) == page.locator(".hit").count() and {colour for _, colour in kinds} == {muted}, kinds
    memory = page.locator(".hit", has_text="Deploying the shop")
    assert "code-shop" in memory.inner_text() and "-code-shop" not in memory.inner_text(), memory.inner_text()
    in_vault = page.locator(".hit", has=page.locator("a[data-k*=\"Memory/style.md\"]"))
    assert "In your notes" in in_vault.inner_text(), in_vault.inner_text()


def check_a_ticked_box_is_in_the_text_colour(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at=f"#/note/{BAKERY}")
    page.locator("#app input[type=checkbox]").first.wait_for()
    text = role_color(page, "--text")
    assert style(page.locator("#app input[type=checkbox]").first, "accentColor") == text
    drawn = page.evaluate("""() => { const at = document.querySelector('#app .text') ?? document.querySelector('#app');
      const box = Object.assign(document.createElement('input'), {type: 'checkbox', disabled: true, checked: true});
      const holder = document.createElement('div'); holder.className = 'text'; holder.append(box); at.append(holder);
      const said = getComputedStyle(box).backgroundColor; holder.remove(); return said; }""")
    assert drawn == text, (drawn, text)


def check_the_projects_first_waiting_item_has_a_muted_index(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at=f"#/project/{BAKERY}")
    n = page.locator(".first-wait .kind .n")
    n.wait_for()
    assert n.text_content() == "01" and style(n, "color") == role_color(page, "--panel-muted")


# --- v19/05: the peek ---------------------------------------------------------


def peek_of(page: Page) -> Locator:
    """The panel a note opens in beside the view."""
    return page.get_by_role("dialog")


def read_on(page: Page) -> None:
    """From the peek a click opened to its note's own view."""
    peek_of(page).get_by_role("link", name="Open note").click()


def peeks(page: Page, link: Locator, name: str, words: str) -> None:
    """A click on `link` shows the note `name` with `words` in it, over a view
    that stays where it is; Escape gives the focus back to the link."""
    before, key = page.url, link.get_attribute("data-k")
    link.click()
    peek = page.get_by_role("dialog", name=name, exact=True)
    peek.get_by_text(words).first.wait_for()
    assert peek.get_by_role("heading", name=name, exact=True).count() == 1, peek.inner_text()
    assert (peek.locator(".peek-head").get_by_role("link", name="Open in Obsidian").get_attribute("href") or "").startswith("obsidian://open?path=")
    assert page.url == before, page.url
    page.keyboard.press("Escape")
    assert peek_of(page).count() == 0 and page.locator("#peek").text_content() == "", "Escape left it open, or its words in the page"
    assert page.url == before and focused(page) == key, (page.url, focused(page))


def check_a_search_result_opens_a_peek(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    page.locator(".hit").first.wait_for()
    peeks(page, page.locator(".hit a", has_text="Oven").first, "Oven", "It stays hot for an hour.")


def is_marked_in_view(page: Page, words: str) -> None:
    """The peek shows `words` marked, inside the part of it one sees."""
    peek_of(page).locator("mark", has_text=words).first.wait_for()
    page.wait_for_timeout(300)
    top, bottom = peek_of(page).evaluate("el => [el.querySelector('.peek-head').getBoundingClientRect().bottom, innerHeight]")
    at = peek_of(page).locator("mark", has_text=words).first.bounding_box()
    assert at and top <= at["y"] <= bottom - 20, (at, top, bottom)


def check_a_search_results_peek_shows_its_line_marked(site: Callable[..., Site]) -> None:
    """Far down a long note, in its properties, and gone since the search
    (v19/05, eval 4)."""
    s = site(reading, page_world)
    page = s.beside(SHOP, at=f"#/search/{FAR}")
    hit = page.locator(".hit a", has_text="Reading")
    hit.click()
    is_marked_in_view(page, FAR)
    assert peek_of(page).evaluate("el => el.scrollTop") > 900 and page.evaluate("scrollY") == 0
    assert peek_of(page).locator("details").count() == 0, "its properties are drawn without a match in them"
    page.keyboard.press("Escape")
    go(page, "#/search/baking")
    page.locator(".hit a", has_text="Oven").first.click()
    is_marked_in_view(page, "baking")
    assert peek_of(page).locator("details[open] mark").count() == 1
    page.keyboard.press("Escape")
    go(page, "#/search/writing style")
    page.locator(".hit a[href^='#/note/Memory/style.md']").click()
    is_marked_in_view(page, "Writing")
    for _ in range(4):
        page.keyboard.press("Tab")
    assert focused(page).startswith("fold properties "), f"Tab passed over the properties' own line: {focused(page)}"
    page.keyboard.press("Escape")
    go(page, f"#/search/{FAR}")
    hit.wait_for()
    ui_world.write(s.vault, READING, reading_text().replace(FAR, "rye"))
    hit.click()
    said = peek_of(page).locator(".note [role=status]")
    said.wait_for()
    assert squeeze(said.inner_text()) == f"\u201c{FAR}\u201d isn't in this note now: it changed after the search.", said.inner_text()
    assert peek_of(page).locator("mark").count() == 0


def check_enter_in_the_search_box_opens_a_peek_and_comes_back_to_it(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    for width in (1280, 400):
        page.set_viewport_size({"width": width, "height": 900})
        go(page, "#/thread")
        page.keyboard.press("/")
        page.keyboard.type("oven")
        page.locator(".hit a").first.wait_for()
        page.keyboard.press("Enter")
        peek_of(page).get_by_role("heading", name="Oven").wait_for()
        page.keyboard.press("Escape")
        assert peek_of(page).count() == 0
        if width == 1280:
            assert page.evaluate("document.activeElement.id") == "q"
        else:
            assert focused(page).startswith("hit note "), "the box is in the closed sheet, so its first result has the focus"


def check_the_peek_is_modal(site: Callable[..., Site]) -> None:
    """Over the view until it is closed (v19/05, eval 3)."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    go(page, "#/search/oven")
    hit = page.locator(".hit a", has_text="Oven").first
    behind = "['skip', 'rail', 'bar', 'app'].map(id => document.getElementById(id).inert)"
    in_peek = "document.getElementById('peek').contains(document.activeElement)"
    for how in ({"modifiers": ["ControlOrMeta"]}, {"modifiers": ["Shift"]}, {"button": "middle"}):
        with page.context.expect_page() as opened:
            hit.click(**how)
        opened.value.wait_for_url("**/#/note/**")
        assert peek_of(page).count() == 0, how
        opened.value.close()
    hit.click()
    peek_of(page).get_by_text("Clean the filter").wait_for()
    assert page.evaluate(behind) == [True] * 4 and page.evaluate(in_peek), focused(page)
    page.evaluate("import('/toasts.js').then(toasts => { toasts.notify('Ticked.', 'Undo', () => { window.undone = true; }); })")
    page.locator(".toast").wait_for()
    reached = []
    for _ in range(12):
        page.keyboard.press("Tab")
        assert page.evaluate(in_peek), (reached, focused(page))
        reached.append(focused(page))
    assert reached[0] == "close peek" and "open peek" in reached and reached.count("close peek") > 1, reached
    page.get_by_role("button", name="Close").focus()
    page.keyboard.press("Shift+Tab")
    assert page.evaluate(in_peek) and focused(page) != "close peek", focused(page)
    page.set_viewport_size({"width": 400, "height": 900})
    page.locator(".toast").get_by_role("button", name="Undo").click()
    assert page.evaluate("window.undone") is True and peek_of(page).count() == 1, "the toast can't be clicked where the panel is under it"
    page.keyboard.press("Tab")
    assert page.evaluate(in_peek), focused(page)
    for width in (400, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(100)
        page.keyboard.press("/")
        page.wait_for_timeout(100)
        assert page.evaluate(in_peek) and page.locator("#rail.open").count() == 0, (width, focused(page))
        assert page.evaluate(behind) == [True] * 4, width
    page.mouse.click(300, 500)
    assert peek_of(page).count() == 0 and page.evaluate(behind) == [False] * 4
    hit.click()
    page.get_by_role("button", name="Close").click()
    assert peek_of(page).count() == 0 and page.evaluate(behind) == [False] * 4
    hit.dblclick()
    peek_of(page).get_by_role("heading", name="Oven").wait_for()
    page.wait_for_timeout(100)
    assert peek_of(page).count() == 1, "the second click of a double click closed it"
    page.go_back()
    page.locator(".thread-panel").wait_for()
    assert peek_of(page).count() == 0 and page.evaluate(behind) == [False] * 4


def check_a_peeks_links_go_to_the_note_view(site: Callable[..., Site]) -> None:
    """"Open note" and a link in the text; the way back gives the focus to
    the link the peek was opened by."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    hit = page.locator(".hit a", has_text="Oven").first
    for name, lands in (("Open note", "Oven"), ("the decisions", "Bakery")):
        hit.click()
        peek_of(page).get_by_role("link", name=name).click()
        page.locator("#app .note").wait_for()
        title(page, lands)
        assert peek_of(page).count() == 0 and "#/note/" in page.url, page.url
        page.go_back()
        hit.wait_for()
        soon(page, lambda: focused(page) == hit.get_attribute("data-k"))


def check_a_project_notes_objectives_are_read_in_a_peek(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator("#story li", has_text="Read Bakery").first.get_by_role("link", name="Bakery").first.click()
    peek = peek_of(page)
    peek.get_by_text("Holiday menu page").wait_for()
    assert peek.locator("input").count() == 0 and inner_texts(peek.get_by_role("button")) == ["\u2715"], peek.inner_html()
    struck = peek.locator("li div").evaluate_all("all => all.map(el => [el.textContent, getComputedStyle(el).textDecorationLine])")
    assert [squeeze(words) for words, line in struck if line == "line-through"] == ["Done: Order form \u2705 2026-03-10"], struck
    assert "Flour" in [squeeze(words) for words, _ in struck]
    page.keyboard.press("Escape")
    page.locator("#story li", has_text="Changed Oven").get_by_role("link").click()
    peek.get_by_text("Clean the filter").wait_for()
    boxes = peek.locator("input").evaluate_all("all => all.map(el => [el.disabled, el.checked])")
    assert boxes == [[True, True], [True, False]], boxes


def listed(vault: Path) -> None:
    """The Bakery's note with bullets that have no box and a list that starts
    at 3, under Objectives and under Decisions."""
    shop(vault)
    note = vault / BAKERY
    text, lists = note.read_text(encoding="utf-8"), "- plan the menu\n- pi\n- p **and** q\n\nThen:\n\n3. Ship the menu\n4. Print it\n\n"
    note.write_text(text.replace("## Decisions\n", f"{lists}## Decisions\n{lists}"), encoding="utf-8")


def check_a_short_bullet_and_a_later_number_are_drawn_whole(site: Callable[..., Site]) -> None:
    """In the peek and in the note's own view."""
    s = site(listed, page_world)
    page = s.beside(SHOP)
    page.locator("#story li", has_text="Read Bakery").first.get_by_role("link", name="Bakery").first.click()
    for text in (peek_of(page), page.locator("#app .note")):
        text.get_by_text("Print it").first.wait_for()
        drawn = [squeeze(item) for item in inner_texts(text.locator("li"))]
        for item in ("plan the menu", "pi", "p and q", "Ship the menu", "Print it"):
            assert drawn.count(item) == 2, (item, drawn)
        assert text.locator("ol").evaluate_all("all => all.map(el => el.start)") == [3, 3], text.inner_html()
        if text.page.locator("#app .note").count() == 0:
            read_on(page)


def check_a_peek_shows_nothing_the_account_may_not_read(site: Callable[..., Site]) -> None:
    """No view links such a note, unless the grant was narrowed after the
    page was drawn. The changed search answer stands in for that page; the
    refusal is the server's own (v19/05, eval 7)."""
    beds = "01-Projects/Garden/Beds.md"
    s = site(shop, page_world)
    theirs = s.beside("thread-bakery", "acme")
    answers(theirs, "/api/search", lambda said: [hit.update(path=beds) for hit in said["results"] if hit["path"] == OVEN])
    go(theirs, "#/search/oven")
    theirs.locator(".hit a", has_text="Oven").first.click()
    alert = peek_of(theirs).get_by_role("alert")
    alert.wait_for()
    said = squeeze(alert.inner_text())
    assert "3 m long" not in theirs.evaluate(HELD) and peek_of(theirs).get_by_role("link", name="Open in Obsidian").count() == 0
    peek_of(theirs).get_by_role("link", name="Open note").click()
    alert = theirs.locator("#app").get_by_role("alert")
    alert.wait_for()
    assert squeeze(alert.inner_text()) == said, (said, alert.inner_text())
    s.trouble[:] = [text for text in s.trouble if "404" not in text]


def check_a_login_that_ends_empties_the_peek(site: Callable[..., Site]) -> None:
    """At once, before the reload that follows, and after it."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    page.locator(".hit a", has_text="Oven").first.click()
    peek_of(page).get_by_text("It stays hot for an hour.").wait_for()
    page.evaluate("""() => addEventListener('pagehide', () => {
        const peek = document.getElementById('peek'), scrim = document.getElementById('peek-scrim');
        localStorage.setItem('left', JSON.stringify([peek.hidden, scrim.hidden, peek.textContent])); })""")
    bound_by(s, "acme", SHOP)
    page.get_by_text(ENDED).wait_for(timeout=7_000)
    assert json.loads(page.evaluate("localStorage.getItem('left')")) == [True, True, ""]
    assert peek_of(page).count() == 0 and "hot for an hour" not in page.evaluate(HELD)
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def check_the_peek_reads_well_night_and_day(site: Callable[..., Site], shots: Path) -> None:
    """480 px at the right; under 900 px the whole screen (v19/05, eval 6)."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(shop, page_world, color_scheme=scheme)
        page = s.beside(SHOP)
        for note, row, words in (("oven", "Changed Oven", "Clean the filter"), ("bakery", "Read Bakery", "Holiday menu page")):
            page.locator("#story li", has_text=row).first.get_by_role("link").first.click()
            peek_of(page).get_by_text(words).wait_for()
            for width in (1280, 900, 560, 400):
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(80)
                box, wide = peek_of(page).bounding_box(), 480 if width >= 900 else width
                assert box == {"x": width - wide, "y": 0, "width": wide, "height": 900}, (width, box)
                assert peek_of(page).evaluate("el => el.scrollWidth <= el.clientWidth"), f"{note} at {width} px scrolls sideways"
                fits(page, f"the peek at {width}")
                no_findings(page)
                page.screenshot(path=shots / f"peek-{note}-{name}-{width}.png")
            page.set_viewport_size({"width": 1280, "height": 900})
            page.keyboard.press("Escape")
        s.close()


def check_a_search_hit_in_the_objectives_is_marked(site: Callable[..., Site]) -> None:
    """In the peek, whose list is the note's own, and in the note view,
    whose list is the one to tick."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/holiday menu")
    page.locator(".hit a", has_text="Bakery").first.click()
    is_marked_in_view(page, "Holiday")
    read_on(page)
    page.locator(".note .objective").first.wait_for()
    assert page.locator(".note [role=status]").count() == 0, page.locator(".note [role=status]").inner_text()
    page.locator(".note .objective mark", has_text="Holiday").wait_for()
    go(page, "#/search/order form")
    hit = page.locator(".hit a", has_text="Bakery").first
    hit.evaluate("el => el.setAttribute('href', el.getAttribute('href').replace(/find=[^&]*/, 'find=done'))")
    hit.click()
    peek_of(page).get_by_role("status").wait_for()
    assert peek_of(page).locator("mark").count() == 0, "the word only a screen reader hears is marked"


def check_a_peek_while_and_after_its_note_loads(site: Callable[..., Site]) -> None:
    """Loading, a note that couldn't be read and is tried again, an answer
    that comes after the next peek was opened, and an empty note."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search/oven")
    peek, asked = peek_of(page), []
    page.route("**/api/note", asked.append)
    page.locator(".hit a", has_text="Oven").first.click()
    peek.get_by_text("Loading").wait_for()
    assert page.get_by_role("dialog", name="Oven").count() == 1 and inner_texts(peek.get_by_role("link")) == ["Open note"]
    soon(page, lambda: len(asked) == 1)
    asked.pop().fulfill(status=500, json={"error": "The disk is full."})
    peek.get_by_text("This note couldn't be loaded.").wait_for()
    again = peek.get_by_role("button", name="Try again")
    again.click()
    again.click()
    soon(page, lambda: len(asked) == 2)
    for route in (asked.pop(), asked.pop()):
        route.continue_()
    peek.get_by_text("It stays hot for an hour.").wait_for()
    page.wait_for_timeout(200)
    assert inner_texts(peek.locator(".peek-head").get_by_role("link")) == ["Open note", "Open in Obsidian"]
    assert page.evaluate("document.activeElement.id") == "peek", "the focus went with the button"
    page.keyboard.press("Escape")
    page.locator(".hit a", has_text="Oven").first.click()
    soon(page, lambda: len(asked) == 1)
    page.keyboard.press("Escape")
    page.locator(".hit a[href*='style.md']").click()
    soon(page, lambda: len(asked) == 2)
    asked.pop().continue_()
    peek.get_by_text("Write short sentences").wait_for()
    asked.pop().continue_()
    page.wait_for_timeout(300)
    assert "hot for an hour" not in peek.inner_text() and "Write short sentences" in peek.inner_text(), peek.inner_text()
    page.keyboard.press("Escape")
    page.unroute("**/api/note")
    answers(page, "/api/note", lambda said: said.update(blocks=[]))
    page.locator(".hit a[href*='Oven.md']").first.click()
    peek.get_by_role("link", name="Open in Obsidian").wait_for()
    assert squeeze(peek.locator(".note > h1").inner_text()) == "Oven" and squeeze(peek.locator(".note .text").inner_text()) == "", peek.inner_text()
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


# --- what is open stays current (v22/08) ----------------------------------------------

NOTHING = "There is nothing here to show: no such file, or no access to it."
THEIRS = "This is gone. Your text is still here to copy."


def changed_to(path: Path, old: str, new: str) -> None:
    """Another program puts the file in its place, whole."""
    text = path.read_text(encoding="utf-8")
    assert old in text, (path.name, old)
    fresh = path.with_suffix(".new")
    fresh.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    fresh.replace(path)


def caret(page: Page) -> list[object]:
    """What has the focus, its text and where the caret stands in it."""
    return page.evaluate("[document.activeElement.dataset.k, document.activeElement.value, document.activeElement.selectionStart]")


def typed_in(page: Page) -> list[str]:
    """What stands in the view's fields for text."""
    return page.evaluate("[...document.querySelectorAll('#app form.edit input, #app form.edit textarea')].map(el => el.value)")


def check_an_open_note_follows_the_vault(site: Callable[..., Site]) -> None:
    """Another program changes a paragraph far down, where the person reads:
    the page stays where it is. A note that goes is gone from the page, and
    one that comes back is read again."""
    s = site(reading, page_world)
    page, note = s.beside(SHOP, at=f"#/note/{READING}"), s.vault / READING
    page.locator(".note .text p").first.wait_for()
    page.get_by_role("heading", name="Notes on part 3").scroll_into_view_if_needed()
    top = "Math.round(document.querySelector('#app .note').getBoundingClientRect().top)"
    before = page.evaluate(top)
    assert before < -500, before
    changed_to(note, "at the very end.", "at the start.")
    page.get_by_text("at the start.").wait_for(timeout=WITHIN)
    assert page.evaluate(top) == before
    text = note.read_text(encoding="utf-8")
    note.unlink()
    page.get_by_role("alert").get_by_text(NOTHING).wait_for(timeout=WITHIN)
    assert WORDY not in page.evaluate(HELD)
    note.write_text(text, encoding="utf-8", newline="\n")
    page.get_by_text("at the start.").wait_for(timeout=2 * WITHIN)
    assert page.get_by_text(NOTHING).count() == 0


def check_a_note_that_is_held_stays_with_a_word_about_it(site: Callable[..., Site]) -> None:
    """The server can't read it for a while: what was read stays."""
    s = site(shop, page_world)
    page, busy = s.beside(SHOP, at=f"#/note/{OVEN}"), "Another program is writing to the vault. Try again."
    words = page.get_by_text("220 degrees")
    words.wait_for()
    page.route("**/api/note", lambda route: route.fulfill(status=503, json={"error": busy}))
    poll(page)
    page.get_by_text("Not up to date: Another program is writing to the vault.").wait_for(timeout=2 * WITHIN)
    assert words.is_visible()
    page.unroute("**/api/note")
    page.get_by_text("Not up to date").wait_for(state="detached", timeout=5_000)
    assert words.is_visible()
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


def check_objectives_follow_the_vault(site: Callable[..., Site]) -> None:
    """While a person types a new one, nothing on the page moves; what
    changed meanwhile is there once the field is left, and their words are
    still in it."""
    s, page = working(site, at="#/objectives")
    note = s.vault / BAKERY
    changed_to(note, "- [ ] Second\n", "- [ ] Second to none\n")
    objective(page, "Second to none").wait_for(timeout=WITHIN)
    page.locator(".project-objectives", has_text="Bakery").get_by_role("button", name="Add an objective").first.click()
    page.keyboard.type("Half a thought")
    for _ in range(3):
        page.keyboard.press("ArrowLeft")
    before, field = caret(page), page.locator(":focus").element_handle()
    changed_to(note, "- [ ] Third\n", "- [ ] The third way\n")
    page.wait_for_timeout(WITHIN + 500)
    assert field.evaluate("el => el.isConnected && el === document.activeElement") and caret(page) == before
    page.keyboard.press("Tab")
    objective(page, "The third way").wait_for(timeout=WITHIN)
    assert typed_in(page) == ["Half a thought"]
    (s.vault / "01-Projects/Garden/Garden.md").unlink()
    page.get_by_role("heading", name="Garden").wait_for(state="detached", timeout=WITHIN)
    note.unlink()
    page.get_by_role("heading", name="Bakery").wait_for(state="detached", timeout=WITHIN)
    page.get_by_text(THEIRS).wait_for(timeout=1_000)
    assert typed_in(page) == ["Half a thought"]


def check_memories_follow_the_vault(site: Callable[..., Site]) -> None:
    """A memory an agent writes shows, one it changes is another text, and
    one it takes away is gone. A person who writes in one goes on writing."""
    s, page = working(site, at="#/memories")
    folder = s.vault.parent / "home/.claude/projects/-code-garden/memory"
    ui_world.write(folder, "hose.md", "---\nname: The hose\n---\n\nIt leaks at the tap.\n")
    memory(page, "The hose").wait_for(timeout=WITHIN)
    memory(page, "The hose").locator("summary").click()
    changed_to(folder / "hose.md", "at the tap", "at the wall")
    page.get_by_text("It leaks at the wall.").wait_for(timeout=WITHIN)
    memory(page, "Garden tools").locator("summary").click()
    memory(page, "Garden tools").get_by_role("button", name="Edit").click()
    page.keyboard.type("Mine. ")
    before, field = caret(page), page.locator(":focus").element_handle()
    assert "Mine. " in str(before[1])
    ui_world.write(folder, "rake.md", "---\nname: The rake\n---\n\nBehind the door.\n")
    page.wait_for_timeout(WITHIN + 500)
    assert field.evaluate("el => el.isConnected && el === document.activeElement") and caret(page) == before
    (folder / "hose.md").unlink()
    page.get_by_text("It leaks at the wall.").wait_for(state="detached", timeout=WITHIN)
    assert caret(page) == before, caret(page)
    page.locator(":focus").evaluate("el => el.blur()")
    memory(page, "The rake").wait_for(timeout=WITHIN)
    assert typed_in(page) == [before[1]]


def check_what_there_is_to_tidy_follows_the_vault(site: Callable[..., Site]) -> None:
    """Without a timer of its own: a second memory of the same name, and a
    session that opens one nobody opened."""
    s, page = tidying(site)
    ui_world.write(s.vault, "Memory/key.md", "---\nname: Old shed\n---\n\nPaint it in May.\n")
    page.locator("#tidy summary", has_text="To tidy, 6").wait_for(timeout=2 * WITHIN)
    assert candidate(page, "Fence posts").count() == 1
    log = page_world.Transcript(str(uuid.uuid4()), s.vault.parent / "code/Garden")
    log.prompt("Go on")
    log.tool("Read", {"file_path": str(s.vault.parent / "home/.claude/projects/-code-garden/memory/fence.md")}, "text", 1000)
    log.save(s.vault.parent / "home/.claude")
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for(timeout=2 * WITHIN)
    assert candidate(page, "Fence posts").count() == 0


# --- memories to tidy (v21/15) --------------------------------------------------------


FROST = ("The last frost here falls around the twentieth of April. Beans, courgettes and tomatoes stay under glass until then, and the fleece "
         "stays by the door for a week after. The forecast on the radio is for the valley: it is two degrees colder up here.")
OLD = "Not known to have been opened by a thread on this machine in 60 days"
UNSEEN = "A search through a whole folder, or a script, may have read one unseen."


def untidy(vault: Path) -> None:
    """`shop` with two memories that say the same, three that hang together,
    three that no session opened in 60 days, and one that a session did."""
    shop(vault)
    home, days = vault.parent / "home", lambda n: ((ui_world.NOW - dt.timedelta(days=n)).timestamp(),) * 2
    garden = home / ".claude/projects/-code-garden/memory"
    texts = {
        vault / "Memory/frost.md": ("Frost dates", FROST, 40), garden / "frost_in_april.md": ("frost_in_april", f"{FROST} Ask first.", 3),
        garden / "watering.md": ("Watering", "In the evening, at the roots, and never on the leaves of the tomatoes or the beans.", 9),
        vault / "Memory/watering.md": ("Watering", "Twice a week in July.", 30),
        home / ".claude/projects/-code-attic/memory/water.md": ("Watering", "The tap by the shed drips.", 20),
        garden / "old_shed.md": ("old_shed", "The key hangs behind the door.", 90), garden / "fence.md": ("Fence posts", "Oak, 2 m apart.", 400),
        vault / "Memory/seeds.md": ("Seed list", "In the blue tin.", 75), garden / "compost.md": ("Compost", "Turned in March.", 80)}
    for path, (name, text, age) in texts.items():
        ui_world.write(path.parent, path.name, f"---\nname: {name}\n---\n\n{text}\n")
        os.utime(path, days(age))
    for account, age, reads in (("", 85, None), ("-acme", 85, None), ("", 5, garden / "compost.md")):
        log = page_world.Transcript(str(uuid.uuid4()), vault.parent / "code/Garden")
        log.prompt("Go on")
        if reads:
            log.tool("Read", {"file_path": str(reads)}, "text", 1000)
        os.utime(log.save(home / f".claude{account}"), days(age))


def tidying(site: Callable[..., Site], change: Callable[[Path], None] = untidy, **context: object) -> tuple[Site, Page]:
    """The Memories view with "To tidy" open, once the sessions were read."""
    s = site(change, page_world, **context)
    page = s.beside(SHOP, at="#/memories")
    page.set_default_timeout(8_000)
    page.locator("#tidy summary", has_text="To tidy, 5").click()
    return s, page


def candidate(page: Page, words: str) -> Locator:
    return page.locator("#tidy .candidate", has=page.locator("b", has_text=words))


def check_memories_to_tidy_look_like_the_view_they_are_in(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s = site(untidy, page_world, color_scheme=scheme)
        page = s.beside(SHOP, at="#/memories")
        head = page.locator("#tidy summary").first
        page.locator("#tidy summary", has_text="To tidy, 5").wait_for()
        assert not page.locator("#tidy > details").evaluate("el => el.open"), "it stands open"
        below = page.evaluate("[...document.querySelectorAll('#app > *')].map(el => el.id || el.className || el.tagName)")
        assert below.index("tidy") == below.index("new") + 1 < below.index("card"), below
        shots_at(page, shots, f"tidy-closed-{scheme}")
        no_findings(page)
        head.click()
        candidate(page, "Frost dates").locator("summary").click()
        candidate(page, "Frost in april").locator("summary").click()
        candidate(page, "Old shed").get_by_role("button", name="Delete").click()
        shots_at(page, shots, f"tidy-open-{scheme}")
        no_findings(page)
        at = [candidate(page, words).bounding_box() for words in ("Frost dates", "Frost in april")]
        assert at[0] and at[1] and at[0]["x"] == at[1]["x"], "on a phone one stands below the other"
        page.set_viewport_size({"width": 1280, "height": 900})
        at = [candidate(page, words).bounding_box() for words in ("Frost dates", "Frost in april")]
        assert at[0] and at[1] and at[0]["y"] == at[1]["y"] and at[0]["x"] < at[1]["x"], "they don't stand side by side"
        assert {use["at"] for use in red_uses(page) if "tidy" in use["at"] and "button.main" not in use["at"]} == set()
        candidate(page, "Frost dates").get_by_role("button", name="Edit").click()
        shots_at(page, shots, f"tidy-edit-{scheme}")
        s.close()


def check_a_memory_to_tidy_says_where_it_is_and_how_old(site: Callable[..., Site]) -> None:
    """And its text is folded. The list below stands as it was."""
    s, page = tidying(site)
    said = [squeeze(text) for text in inner_texts(page.locator("#tidy .candidate summary"))]
    assert said[:2] == ["Frost dates In your notes · 29 Jan", "Frost in april code-garden · 7 Mar"], said
    assert sorted(said[2:5]) == ["Watering In your notes · 8 Feb", "Watering code-attic · 18 Feb", "Watering code-garden · 1 Mar"], said
    assert said[5:] == ["Seed list In your notes · 25 Dec 2025", "Fence posts code-garden · 3 Feb 2025", "Old shed code-garden · 10 Dec 2025"], said
    assert page.locator("#tidy").get_by_text(OLD, exact=True).is_visible() and page.locator("#tidy").get_by_text(UNSEEN, exact=True).is_visible()
    assert not candidate(page, "Old shed").get_by_text("The key hangs behind the door.").is_visible()
    assert page.locator("#app section.card:not(#tidy) .memory").count() == 12
    assert inner_texts(page.locator("#tidy .acts"))[-1].split() == ["Delete", "Keep"]


def check_what_repeats_is_corrected_and_deleted_where_it_is_shown(site: Callable[..., Site]) -> None:
    """The focus stays by what was pressed, and after Undo is where it was."""
    s, page = tidying(site)
    copy = s.vault.parent / "home/.claude/projects/-code-garden/memory/frost_in_april.md"
    one = candidate(page, "Frost in april")
    one.get_by_role("button", name="Edit").click()
    text = page.get_by_label("The text of frost_in_april")
    assert text.count() == 1, "the list holds the same form"
    text.fill(text.input_value().replace("Ask first.", "Ask at the gate."))
    one.get_by_role("button", name="Save").click()
    page.get_by_text("Saved.").wait_for()
    assert "Ask at the gate." in copy.read_text(encoding="utf-8")
    soon(page, lambda: focused(page).startswith("same edit "))
    page.keyboard.press("Tab")
    was = focused(page)
    assert was.startswith("same delete ")
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page).startswith("same cancel "))
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == was)
    page.keyboard.press("Enter")
    one.get_by_role("button", name="Delete", exact=True).click()
    page.locator(".toast", has_text="Deleted.").wait_for()
    assert not copy.exists() and candidate(page, "Frost").count() == 0, "one alone repeats nothing"
    page.locator("#tidy summary", has_text="To tidy, 4").wait_for()
    soon(page, lambda: focused(page).startswith("toast "))
    page.keyboard.press("Enter")
    page.get_by_text("It is back.").wait_for()
    soon(page, lambda: focused(page) == was)
    assert copy.exists() and candidate(page, "Frost").count() == 2


def check_text_typed_in_a_group_outlives_the_group(site: Callable[..., Site]) -> None:
    """The other memory of the two goes meanwhile: the form moves to the list."""
    s, page = tidying(site)
    candidate(page, "Frost in april").get_by_role("button", name="Edit").click()
    page.get_by_label("The text of frost_in_april").fill("In my words")
    page.locator("#tidy summary").first.focus()
    (s.vault / "Memory/frost.md").unlink()
    come_back(page)
    page.locator("#tidy summary", has_text="To tidy, 4").wait_for()
    kept = page.get_by_label("The text of frost_in_april")
    assert kept.count() == 1 and kept.is_visible() and kept.input_value() == "In my words"
    assert page.locator("#tidy textarea").count() == 0


def check_what_is_kept_leaves_the_list_and_comes_back(site: Callable[..., Site]) -> None:
    """By the keyboard: the next one's Keep has the focus."""
    s, page = tidying(site)
    candidate(page, "Seed list").get_by_role("button", name="Keep").focus()
    page.keyboard.press("Enter")
    page.locator("#tidy summary", has_text="To tidy, 4").wait_for()
    soon(page, lambda: focused(page).startswith("unopened keep "))
    assert page.evaluate("document.activeElement.closest('.candidate').querySelector('b').textContent") == "Fence posts"
    page.keyboard.press("Enter")
    page.locator("#tidy summary", has_text="To tidy, 3").wait_for()
    page.get_by_role("button", name="Keep both").click()
    page.get_by_role("button", name="Keep all 3").click()
    page.locator("#tidy summary", has_text="To tidy, 1").wait_for()
    assert page.locator("#tidy .candidate").count() == 1
    assert page.locator("#app section.card:not(#tidy) .memory").count() == 12, "the list lost one"
    come_back(page)
    page.locator("#tidy").get_by_text("4 kept").wait_for()
    page.locator("#tidy").get_by_role("button", name="Bring back").click()
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for()
    assert "kept" not in page.locator("#tidy").inner_text() and page.locator("#tidy .candidate").count() == 8


def check_what_was_kept_goes_though_the_list_cant_be_told(site: Callable[..., Site]) -> None:
    """The server did it and says so alone, since another program holds a
    file of the list. Until that is over the page asks for it in vain."""
    s, page = tidying(site)
    busy = {"error": "Another program is writing to the vault. Try again."}
    page.route("**/api/memory-tidy", lambda route: route.fulfill(status=503, json=busy))

    def alone(route: Route) -> None:
        assert route.fetch().ok
        route.fulfill(json={"state": "done"})

    page.route("**/api/memory-keep", alone)
    candidate(page, "Seed list").get_by_role("button", name="Keep").focus()
    page.keyboard.press("Enter")
    page.locator("#tidy summary", has_text="To tidy, 4").wait_for()
    soon(page, lambda: focused(page).startswith("unopened keep "))
    page.get_by_role("button", name="Keep both").click()
    page.locator("#tidy summary", has_text="To tidy, 3").wait_for()
    page.locator("#tidy").get_by_text("2 kept").wait_for()
    assert candidate(page, "Seed list").count() == 0 and candidate(page, "Frost").count() == 0 and page.get_by_text("Not kept").count() == 0
    page.locator("#tidy").get_by_role("button", name="Bring back").click()
    page.locator("#tidy").get_by_text("2 kept").wait_for(state="detached")
    assert page.get_by_text("Not brought back").count() == 0
    page.unroute_all(behavior="ignoreErrors")
    come_back(page)
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for()
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


def check_the_answer_to_an_older_keep_brings_nothing_back(site: Callable[..., Site]) -> None:
    s, page = tidying(site)
    page.route("**/api/memory-tidy", lambda route: None)
    held: list[Route] = []
    page.route("**/api/memory-keep", lambda route: route.fallback() if held else held.append(route))
    candidate(page, "Seed list").get_by_role("button", name="Keep").click()
    soon(page, lambda: len(held) == 1)
    older = held[0].fetch()
    candidate(page, "Fence posts").get_by_role("button", name="Keep").click()
    candidate(page, "Fence posts").wait_for(state="detached")
    held[0].fulfill(response=older)
    page.wait_for_timeout(500)
    assert candidate(page, "Fence posts").count() == candidate(page, "Seed list").count() == 0
    page.locator("#tidy").get_by_text("2 kept").wait_for()


def check_a_keep_that_fails_says_why_where_it_was_pressed(site: Callable[..., Site]) -> None:
    s, page = tidying(site)
    page.route("**/api/memory-keep", lambda route: route.fulfill(status=503, json={"error": "Another program is writing to the vault. Try again."}))
    candidate(page, "Seed list").get_by_role("button", name="Keep").click()
    candidate(page, "Seed list").get_by_text("Not kept: Another program is writing to the vault. Try again.").wait_for()
    assert focused(page).startswith("unopened keep ")
    page.unroute("**/api/memory-keep")
    candidate(page, "Seed list").get_by_role("button", name="Keep").click()
    candidate(page, "Seed list").wait_for(state="detached")
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


def check_a_memory_the_account_cant_write_can_only_be_kept(site: Callable[..., Site]) -> None:
    s, page = tidying(site)
    answers(page, "/api/memories", lambda said: [one.update(writable=False) for one in said["memories"] if one["title"] in ("Seed list", "Frost dates")])
    poll(page)
    soon(page, lambda: candidate(page, "Seed list").get_by_role("button").count() == 1)
    assert candidate(page, "Seed list").get_by_role("button", name="Keep").count() == 1
    assert candidate(page, "Frost dates").get_by_role("button").count() == 0
    assert candidate(page, "Frost in april").get_by_role("button").count() == 2
    page.unroute_all(behavior="ignoreErrors")


def check_what_there_is_to_tidy_says_that_it_reads_fails_or_is_nothing(site: Callable[..., Site], shots: Path) -> None:
    """Each with the list below it. While the page asks again, what was
    known of the sessions stands."""
    s = site(untidy, page_world)
    told: dict[str, object] = {"state": "reading", "unopened": []}
    answers(s.context, "/api/memory-tidy", lambda said: said.update(told))
    s.context.route("**/api/memory-tidy", lambda route: route.fulfill(status=500, json={"error": "The disk is gone."}) if "error" in told else route.fallback())
    page = s.beside(SHOP, at="#/memories")
    head, tidy = page.locator("#tidy summary").first, page.locator("#tidy")
    page.locator("#tidy summary", has_text="To tidy, 2 Looking through sessions").wait_for()
    head.click()
    assert tidy.get_by_text(OLD).count() == 0
    told.clear()
    poll(page)
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for(timeout=12_000)
    assert tidy.get_by_text("Looking through sessions").count() == 0
    told.update(state="reading", unopened=[])
    with page.expect_response("**/api/memory-tidy"):
        poll(page)
    page.wait_for_timeout(300)
    assert squeeze(head.inner_text()) == "To tidy, 5" and tidy.get_by_text(OLD).count() == 1
    told.update(state="ready", days=34)
    poll(page)
    tidy.get_by_text("This machine keeps sessions for 34 days, too few to tell.").wait_for(timeout=12_000)
    assert squeeze(head.inner_text()) == "To tidy, 2" and tidy.get_by_text(OLD).count() == 1 and tidy.get_by_text(UNSEEN).count() == 0
    told.update(same=[])
    poll(page)
    page.locator("#tidy summary", has_text="Nothing to tidy.").wait_for()
    told.update(days=60, untold="2026-03-08T12:00:00+00:00")
    poll(page)
    why = "A command that can't be read, in a thread of 8 Mar, may have opened any of them."
    tidy.get_by_text(why).wait_for()
    assert tidy.get_by_text(OLD).count() == 1 and tidy.get_by_text("too few to tell").count() == 0 and tidy.get_by_text(UNSEEN).count() == 0
    shots_at(page, shots, "tidy-untold")
    told.update(state="reading", untold=None)
    with page.expect_response("**/api/memory-tidy"):
        poll(page)
    page.wait_for_timeout(300)
    assert tidy.get_by_text(why).count() == 1, "what was known of the sessions went"
    told.update(state="ready")
    poll(page)
    page.locator("#tidy summary").wait_for(state="detached")
    assert squeeze(tidy.inner_text()) == "Nothing to tidy." and page.locator(".memory").count() == 12
    told["error"] = True
    poll(page)
    tidy.get_by_text("Not up to date: The disk is gone.").wait_for()
    again = s.beside(SHOP, at="#/memories")
    again.locator("#tidy").get_by_text("What there is to tidy couldn't be found: The disk is gone.").wait_for()
    assert again.locator(".memory").count() == 12
    told.clear()
    again.locator("#tidy").get_by_role("button", name="Try again").click()
    again.locator("#tidy summary", has_text="To tidy, 5").wait_for()
    s.context.unroute_all(behavior="ignoreErrors")
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


def check_what_there_is_to_tidy_comes_back_once_the_vault_is_free(site: Callable[..., Site]) -> None:
    """Without anything pressed, with a list from before and without one."""
    s = site(untidy, page_world)
    busy, vault = [True], "Another program is writing to the vault. Try again."
    s.context.route("**/api/memory-tidy", lambda route: route.fulfill(status=503, json={"error": vault}) if busy else route.fallback())
    page = s.beside(SHOP, at="#/memories")
    tidy = page.locator("#tidy")
    tidy.get_by_text(vault).wait_for()
    busy.clear()
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for(timeout=5_000)
    busy.append(True)
    poll(page)
    tidy.get_by_text(f"Not up to date: {vault}").wait_for()
    busy.clear()
    tidy.get_by_text(vault).wait_for(state="detached", timeout=5_000)
    s.context.unroute_all(behavior="ignoreErrors")
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


def check_what_there_is_to_tidy_moves_nothing_that_is_typed(site: Callable[..., Site]) -> None:
    """The sessions are read while a person types in the list's own field."""
    s = site(untidy, page_world)
    told = {"state": "reading", "unopened": []}
    answers(s.context, "/api/memory-tidy", lambda said: said.update(told))
    page = s.beside(SHOP, at="#/memories")
    page.locator("#tidy summary", has_text="Looking through sessions").wait_for()
    only = page.get_by_label("Show only memories with this text")
    only.press_sequentially("frost")
    field = only.element_handle()
    told.clear()
    with page.expect_response("**/api/memory-tidy", timeout=12_000):
        poll(page)
    page.wait_for_timeout(300)
    assert field.evaluate("el => el.isConnected && el === document.activeElement") and only.input_value() == "frost"
    only.evaluate("el => el.blur()")
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for()
    assert page.get_by_label("Show only memories with this text").input_value() == "frost"
    s.context.unroute_all(behavior="ignoreErrors")


def check_memories_opened_first_say_whose_threads_were_asked(site: Callable[..., Site]) -> None:
    """Before Home was ever shown, and while who looks isn't known yet."""
    theirs = "Not known to have been opened by this account's threads on this machine in 60 days"

    def with_theirs(vault: Path) -> None:
        untidy(vault)
        path = ui_world.write(vault.parent / "home/.claude-acme/projects/-code-bakery/memory", "ovens.md", "---\nname: Ovens\n---\n\nThe left one runs hot.\n")
        os.utime(path, ((ui_world.NOW - dt.timedelta(days=90)).timestamp(),) * 2)

    s = site(with_theirs, page_world)
    for thread, account, own, others in ((SHOP, "", OLD, theirs), ("thread-bakery", "acme", theirs, OLD)):
        page = s.beside(thread, account, at="#/memories")
        page.locator("#tidy summary", has_text="To tidy").first.click()
        page.locator("#tidy").get_by_text(own).wait_for()
        assert page.locator("#tidy").get_by_text(others).count() == 0
        held: list[Route] = []
        page.route("**/api/home*", held.append)
        page.reload()
        page.locator("#tidy summary", has_text="To tidy").first.click()
        page.locator("#tidy").get_by_text(theirs).wait_for()
        page.wait_for_timeout(300)
        assert held, "nobody asked who looks"
        for route in held:
            route.continue_()
        words = page.evaluate("""() => new Promise(told => {
            const look = () => document.getElementById("version").textContent ? told(document.getElementById("tidy").innerText) : requestAnimationFrame(look);
            look();
        })""")
        assert own in squeeze(words), "not drawn again when the page learned who looks"
        page.unroute_all(behavior="ignoreErrors")


def said_once(page: Page, words: str, at: Locator | None = None) -> None:
    """`words` stand once on the page, at `at` or else as a toast, and are
    read out once: by the toasts, or by the line for screen readers."""
    seen = page.locator("#app, #toasts").get_by_text(words)
    seen.wait_for()
    page.wait_for_timeout(200)
    assert seen.count() == 1, inner_texts(seen)
    heard = page.locator("#said").inner_text().count(words) + page.locator("#toasts").inner_text().count(words) + page.locator("#app [role=status]").get_by_text(words).count()
    assert heard == 1, heard
    assert (at or page.locator("#toasts")).get_by_text(words).count() == 1, "said elsewhere"


def check_an_undo_that_is_refused_says_so_where_it_was_pressed(site: Callable[..., Site]) -> None:
    """In the toast of a deletion, wherever that was made, or in the list of
    what was deleted."""
    s, page = tidying(site)
    folder, words = s.vault.parent / "home/.claude/projects/-code-garden/memory", "Not undone: another memory has its name now."
    listed = memory(page, "Fence posts").last
    for name, pressed in (("frost_in_april.md", candidate(page, "Frost in april")), ("old_shed.md", candidate(page, "Old shed")), ("fence.md", listed)):
        if pressed is listed:
            listed.locator("summary").click()
        pressed.get_by_role("button", name="Delete").click()
        pressed.get_by_role("button", name="Delete", exact=True).click()
        page.locator(".toast", has_text="Deleted.").wait_for()
        ui_world.write(folder, name, "---\nname: Another\n---\n\nOf the same name.\n")
        page.locator(".toast", has_text="Deleted.").get_by_role("button", name="Undo").click()
        said_once(page, words)
        page.locator(".toast").wait_for(state="detached", timeout=9_000)
        (folder / name).unlink()
        come_back(page)
    page.locator("summary", has_text="Deleted in the last 30 days, 3").click()
    ui_world.write(folder, "old_shed.md", "---\nname: Another\n---\n\nOf the same name.\n")
    gone = page.locator("#app .item", has=page.get_by_role("button", name="Undo"), has_text="old_shed")
    gone.get_by_role("button", name="Undo").click()
    said_once(page, words, gone)


def check_what_goes_wrong_is_said_once_where_it_was_pressed(site: Callable[..., Site]) -> None:
    """In a group, among the unopened ones and in the list; as a toast when
    what was pressed went meanwhile and the page hadn't heard of it."""
    s, page = tidying(site)
    busy = "Another program is writing to the vault. Try again."
    memory(page, "Garden tools").locator("summary").click()
    twins = page.locator("#tidy .item", has=page.get_by_role("button", name="Keep both"))
    page.route(re.compile("/api/(memory-keep|memories/)"), lambda route: route.fulfill(status=503, json={"error": busy}))
    for place in (candidate(page, "Frost in april"), candidate(page, "Seed list"), memory(page, "Garden tools")):
        place.get_by_role("button", name="Delete").click()
        place.get_by_role("button", name="Delete", exact=True).click()
        said_once(page, f"Not deleted: {busy}", place)
    for place, button in ((twins, "Keep both"), (candidate(page, "Seed list"), "Keep")):
        place.get_by_role("button", name=button, exact=True).click()
        said_once(page, f"Not kept: {busy}", place)
    for place, name in ((candidate(page, "Frost in april"), "frost_in_april"), (memory(page, "Garden tools"), "Garden tools")):
        place.get_by_role("button", name="Edit").click()
        page.get_by_label(f"The text of {name}").fill("In my words")
        place.get_by_role("button", name="Save").click()
        said_once(page, f"Not saved: {busy}", place)
        place.get_by_role("button", name="Cancel").click()
    page.unroute_all(behavior="ignoreErrors")
    folder = s.vault.parent / "home/.claude/projects/-code-garden/memory"
    for name, words, button in (("frost_in_april.md", "Frost in april", "Delete"), ("fence.md", "Fence posts", "Delete"), ("old_shed.md", "Old shed", "Keep")):
        place = candidate(page, words)
        if button == "Delete":
            place.get_by_role("button", name="Delete").click()
        with unaware(page):
            if name == "frost_in_april.md":
                ui_world.write(folder, name, "---\nname: frost_in_april\n---\n\nNo frost this year.\n")
            else:
                (folder / name).unlink()
            place.get_by_role("button", name=button, exact=True).click()
            place.wait_for(state="detached")
        said_once(page, "Not kept:" if button == "Keep" else "Not deleted: it changed meanwhile." if name == "frost_in_april.md" else "Not deleted:")
        page.locator(".toast").wait_for(state="detached", timeout=9_000)
    s.trouble[:] = [text for text in s.trouble if "503" not in text and "404" not in text]


def check_what_there_is_to_tidy_is_asked_again_after_a_change_in_the_list(site: Callable[..., Site]) -> None:
    s, page = tidying(site)
    tools = memory(page, "Garden tools")
    tools.locator("summary").click()
    tools.get_by_role("button", name="Edit").click()
    text = page.get_by_label("The text of Garden tools")
    text.fill(text.input_value().replace("Garden tools", "Compost"))
    tools.get_by_role("button", name="Save").click()
    page.locator("#tidy summary", has_text="To tidy, 6").wait_for()
    again = page.locator("#app section.card:not(#tidy) .memory", has_text="Compost").first
    again.get_by_role("button", name="Delete").first.click()
    again.get_by_role("button", name="Delete", exact=True).click()
    page.locator("#tidy summary", has_text="To tidy, 5").wait_for()


def check_why_an_objective_failed_is_said_once_when_its_group_opens(site: Callable[..., Site]) -> None:
    """In the thread's list, whose group for later is closed: at the foot, and
    beside the objective as soon as the group is open."""
    s, page = working(site)
    busy = "Not saved: Another program is writing to the vault. Try again."
    held: list[Route] = []
    page.route("**/api/objectives", lambda route: held.append(route) if "request" in route.request.post_data_json else route.continue_())
    later, row = page.locator("summary", has_text="Later"), objective(page, "Photos of the cakes")
    reasons = page.locator("#app").get_by_text(busy).locator("visible=true")
    later.click()
    row.get_by_role("checkbox").click()
    soon(page, lambda: len(held) == 1)
    later.click()
    held[0].fulfill(status=503, json={"error": "Another program is writing to the vault. Try again."})
    reasons.first.wait_for()
    for is_open in (False, True, False, True):
        if is_open != row.is_visible():
            later.click()
        page.wait_for_timeout(50)
        assert (row.is_visible(), inner_texts(reasons)) == (is_open, [busy if is_open else f"“Photos of the cakes”: {busy}"]), (is_open, inner_texts(reasons))
        poll(page)
        page.wait_for_timeout(100)
        assert reasons.count() == 1, inner_texts(reasons)
    s.trouble[:] = [text for text in s.trouble if "503" not in text]


# --- installing a version that is ready (v21/10) -----------------------------


INSTALLING = f"Installing {NEXT}. This page comes back by itself."
BEFORE, AFTERWARDS = update_world.OLD, "0.24.0"
KEEP = "Running sessions keep the version they began with until they end."


class Installed:
    """`s`, whose server is the Erudition of `update_world`'s made-up machine:
    its `erudition upgrade` is the stand-in, which installs nothing. What the
    real one does to the page's server, the check does: `comes_back`. Nothing
    here reaches PyPI: the server's way to any https address leads nowhere."""

    def __init__(self, s: Site, stage: Callable[[update_world.Machine], object]):
        self.s, self.machine = s, update_world.Machine(s.vault.parent, s.vault)
        s.page.close()
        s.kill()
        stage(self.machine)
        own = s.vault.parent / "runs-from"
        ui_world.write(own, "sitecustomize.py", "import os, sys\nsys.prefix = os.environ['UI_CHECK_PREFIX']\n")
        s.env |= {"PYTHONPATH": f"{own}{os.pathsep}{s.env['PYTHONPATH']}", "UI_CHECK_PREFIX": str(self.machine.prefix),
                  "https_proxy": "http://127.0.0.1:9"}
        s.env.pop("HTTPS_PROXY", None)
        self.comes_back(NOW)

    def comes_back(self, version: str) -> None:
        """The upgrade stopped the server, and `version` starts its own."""
        self.s.kill()
        self.s.env["UI_CHECK_VERSION"] = version
        self.s.start(version)
        shell.without_a_server(self.s)

    def tab(self, at: str = "#/health", account: str = "") -> Page:
        page = self.s.open(self.s.new_link(account))
        self.machine.clock_is(time.time() - page.evaluate("Date.now()") / 1000)
        go(page, at)
        return page

    def in_use(self, version: str) -> None:
        until(lambda: self.machine.versions.current() == version)


WINDOW = """() => {
  const el = document.getElementById("steps"), words = el => el.textContent.replace(/\\s+/g, " ").trim();
  return el.hidden ? null : {title: words(el.querySelector("h2")), time: words(el.querySelector("header .took")),
    steps: [...el.querySelectorAll("li")].map(li => [li.className, words(li.children[1]), words(li.querySelector(".took"))]),
    notes: [...el.querySelectorAll(".notes p")].map(words), buttons: [...el.querySelectorAll("button")].map(words)};
}"""


def window_of(page: Page) -> dict | None:
    """What the install's window shows, None while there is none. A page that
    loads itself anew at that moment is asked once it is there."""
    try:
        return page.evaluate(WINDOW)
    except PlaywrightError as error:
        if "because of a navigation" not in str(error):
            raise
    page.locator("#steps").wait_for(state="attached")
    return page.evaluate(WINDOW)


def documents(page: Page) -> list[str]:
    """Every document that the page has read from now on. A request for one
    (`shell.loads`) goes out while the one before it is still there."""
    read: list[str] = []
    page.on("domcontentloaded", lambda page: read.append(page.url))
    return read


def until_window(page: Page, title: str | None) -> None:
    soon(page, lambda: (window_of(page) or {}).get("title") == title)


def ready(machine: update_world.Machine) -> None:
    machine.pins(NEXT)
    machine.upgrades(waits=("begin", "install", "page"))


def says_update(page: Page, line: str) -> None:
    """What the view says of this machine's version, without its buttons."""
    page.locator("#app .update .line").filter(has_text=re.compile(rf"^{re.escape(line)}$")).wait_for()


def toasts_of(page: Page) -> list[str]:
    """Every message at the foot from now on, over reloads too."""
    told: list[str] = []
    page.expose_function("told", told.append)
    watch = """() => {
      const foot = document.getElementById("toasts");
      if (foot) new MutationObserver(all => all.forEach(one => one.addedNodes.forEach(el => window.told(el.textContent)))).observe(foot, {childList: true});
    }"""
    page.add_init_script(f"addEventListener('DOMContentLoaded', {watch})")
    page.evaluate(watch)
    return told


def check_a_click_installs_the_version_that_is_ready(site: Callable[..., Site], shots: Path) -> None:
    """v21/10: the page asks once in place, says that it installs, is gone with
    its server, and comes back in the new version, which it tells once."""
    here = Installed(site(shop, page_world), ready)
    machine, page, other = here.machine, here.tab(), here.tab("#/waiting")
    told, told_too = toasts_of(page), toasts_of(other)
    says_update(page, f"Erudition {NEXT} is ready to install.")
    page.get_by_role("button", name="Install", exact=True).click()
    page.locator("#app").get_by_text(f"Install {NEXT}? {KEEP}").wait_for()
    page.wait_for_timeout(300)
    assert machine.ran() == [], "it began before the question was answered"
    page.screenshot(path=shots / "update-asked.png", full_page=True)
    page.get_by_role("button", name="Not now").click()
    page.get_by_role("button", name="Install", exact=True).wait_for()
    assert page.locator("#app").get_by_text(KEEP).count() == 0 and machine.ran() == []

    page.get_by_role("button", name="Install", exact=True).click()
    page.get_by_role("button", name=f"Install {NEXT}", exact=True).dblclick()
    says_update(page, INSTALLING)
    assert page.locator("#app .update button").count() == 0
    until_window(page, f"Installing {NEXT}")
    page.screenshot(path=shots / "update-installing.png", full_page=True)
    other.locator("#app").get_by_text("is ready to install").wait_for(state="detached")
    page.reload()
    says_update(page, INSTALLING)

    machine.go("begin", "install")
    here.in_use(NEXT)
    reloads = shell.loads(page)
    here.comes_back(NEXT)
    until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 9)
    says_update(page, INSTALLING)
    assert told == [], told
    machine.go("page")
    says_update(page, f"{NEXT}, up to date.")
    done = f"Erudition {NEXT} is in use now."
    until_window(page, f"{NEXT} is in use")
    soon(other, lambda: told_too == [done])
    page.screenshot(path=shots / "update-done.png", full_page=True)
    page.reload()
    says_update(page, f"{NEXT}, up to date.")
    page.wait_for_timeout(1_500)
    assert (told, told_too) == ([], [done]), "the outcome is told twice"
    assert [run["args"][-2:] for run in machine.ran()] == [["--to", NEXT]]
    shell.without_a_server(here.s)


def check_a_failed_install_says_why_and_can_be_tried_again(site: Callable[..., Site], shots: Path) -> None:
    """The server comes back in the version it was. Then a run that refuses."""
    def stage(machine: update_world.Machine) -> None:
        machine.pins(NEXT)
        machine.upgrades(check="server", waits=("install",))

    here = Installed(site(shop, page_world), stage)
    machine, page = here.machine, here.tab()
    told = toasts_of(page)

    def press(button: str) -> None:
        page.locator("#app").get_by_role("button", name=button, exact=True).click()
        page.locator("#app").get_by_role("button", name=f"Install {NEXT}", exact=True).click()

    press("Install")
    says_update(page, INSTALLING)
    until_window(page, f"Installing {NEXT}")
    here.comes_back(NOW)
    machine.go("install")
    failed = page.locator("#app .update .line").filter(has_text=re.compile(rf"^{NEXT} wasn't installed: .+\. {NOW} is still in use\.$"))
    failed.wait_for()
    until_window(page, f"{NEXT} wasn't installed")
    page.screenshot(path=shots / "update-failed.png", full_page=True)
    machine.upgrades(check="install", why="uv not found")
    press("Try again")
    says_update(page, f"{NEXT} wasn't installed: it couldn't be installed (uv not found). {NOW} is still in use.")
    machine.upgrades()
    press("Try again")
    says_update(page, f"{NEXT}, up to date.")
    assert told == [], "a page of the version before says that the new one is in use"
    here.comes_back(NEXT)
    until_window(page, f"{NEXT} is in use")
    assert told == [], "the window and a message both tell the end"
    shell.without_a_server(here.s)


def check_an_answer_that_refuses_the_install_is_said_in_place(site: Callable[..., Site]) -> None:
    here = Installed(site(shop, page_world), ready)
    page = here.tab()
    page.route("**/api/upgrade", lambda route: route.fulfill(
        status=400, content_type="application/json", body=json.dumps({"error": f"{NEXT} is in use already."})))
    page.get_by_role("button", name="Install", exact=True).click()
    page.get_by_role("button", name=f"Install {NEXT}", exact=True).click()
    page.locator("#app .update").get_by_text(f"{NEXT} is in use already.").wait_for()
    soon(page, lambda: focused(page) == f"install {NEXT} health")
    assert page.locator("#app").get_by_text(KEEP).count() == 0
    here.machine.pins(NOW)
    says_update(page, f"{NOW}, up to date.")
    assert page.locator("#app").get_by_text("is in use already").count() == 0, "it answers a button that is gone"
    shell.expected_trouble(here.s, "400")


def check_a_version_is_installed_with_tab_and_enter(site: Callable[..., Site]) -> None:
    """From Home's list. Escape and "Not now" lead back to the button, and an
    Enter that is held installs nothing."""
    here = Installed(site(shop, page_world), ready)
    page = here.tab("#/")
    install = page.locator("#needs").get_by_role("button", name="Install", exact=True)
    install.wait_for()
    for _ in range(80):
        page.keyboard.press("Tab")
        if focused(page) == f"install {NEXT} waiting":
            break
    assert focused(page) == f"install {NEXT} waiting"
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == f"install no {NEXT} waiting")
    page.keyboard.press("Escape")
    soon(page, lambda: focused(page) == f"install {NEXT} waiting")
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == f"install no {NEXT} waiting")
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == f"install {NEXT} waiting")
    for _ in range(7):
        page.keyboard.down("Enter")
    page.keyboard.up("Enter")
    page.wait_for_timeout(300)
    assert here.machine.ran() == [], "a held Enter answers the question that it opened"
    if focused(page) == f"install {NEXT} waiting":
        page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == f"install no {NEXT} waiting")
    page.keyboard.press("Shift+Tab")
    assert focused(page) == f"install yes {NEXT} waiting"
    page.keyboard.press("Enter")
    until_window(page, f"Installing {NEXT}")
    page.locator("#needs").get_by_text("is ready to install").wait_for(state="detached")
    assert page.evaluate("document.activeElement.matches('#app a, #app h1, #app summary')"), focused(page)
    until(here.machine.ran)
    go(page, "#/health")
    says_update(page, INSTALLING)


def check_only_the_personal_account_is_offered_to_go_back(site: Callable[..., Site], shots: Path) -> None:
    """The server can be gone before the page has asked once after the click."""
    def stage(machine: update_world.Machine) -> None:
        machine.pins(NOW)
        machine.says()
        machine.upgrades()

    here = Installed(site(shop, page_world), stage)
    theirs = here.tab(account="acme")
    says_update(theirs, f"{NOW}, up to date.")
    assert theirs.locator("#app .update button").count() == 0
    theirs.screenshot(path=shots / "update-work-account.png", full_page=True)
    page = here.tab()
    told = toasts_of(page)
    page.get_by_role("button", name=f"Go back to {BEFORE}", exact=True).click()
    page.locator("#app").get_by_text(f"Go back to {BEFORE}? {KEEP}").wait_for()
    unanswered: list[str] = []

    def gone(route: Route) -> None:
        unanswered.append(route.request.url)
        route.abort()

    page.route("**/api/home*", gone)
    page.get_by_role("group").get_by_role("button", name=f"Go back to {BEFORE}", exact=True).click()
    here.in_use(BEFORE)
    soon(page, lambda: unanswered)
    page.wait_for_timeout(300)
    page.unroute("**/api/home*")
    here.comes_back(BEFORE)
    until_window(page, f"{BEFORE} is in use")
    assert told == []
    assert [run["args"][-1] for run in here.machine.ran()] == ["--back"]
    shell.without_a_server(here.s)
    shell.expected_trouble(here.s, "ERR_FAILED")


def check_every_state_of_this_machines_version_reads_well(site: Callable[..., Site], shots: Path) -> None:
    """Day and night, 400 to 1280 px, in Health and in what waits: nothing
    scrolls sideways, axe finds nothing serious, and nothing of it is red."""
    at_hours = (ui_world.NOW - dt.timedelta(hours=50)).isoformat()

    def failed(machine: update_world.Machine) -> None:
        machine.pins(NEXT)
        machine.looked(None, looked_at=None, tried_at=ui_world.NOW.isoformat(), failed=True)
        machine.says(result="failed", was=NOW, to=NEXT, check="server")

    def level(machine: update_world.Machine) -> None:
        machine.pins(NOW)
        machine.says()
        machine.looked(NOW, looked_at=at_hours, tried_at=ui_world.NOW.isoformat(), failed=True)

    never = "Couldn't look for new versions yet."
    for stage in (failed, level):
        for scheme in ("dark", "light"):
            here = Installed(site(shop, page_world, color_scheme=scheme), stage)
            page = here.tab()
            if stage is level:
                page.get_by_text("Last looked for new versions 2 days ago.").wait_for()
            mine = page.locator("#health .machine-table tr").first
            assert "older than this one" not in squeeze(mine.inner_text()), "it says the last report's version beside the one in use"
            for view in ("health", *(["waiting", ""] if stage is failed else [])):
                go(page, f"#/{view}")
                page.locator("#app .update .line").first.wait_for()
                assert page.locator("#app").get_by_text(never).locator("visible=true").count() == (stage is failed and view == "health"), view
                for asked in (False, True):
                    if asked:
                        page.locator("#app .update .acts button").first.click()
                        page.locator("#app").get_by_text(KEEP).wait_for()
                    name = f"update-{stage.__name__}-{view or 'home'}{'-asked' if asked else ''}-{scheme}"
                    shots_at(page, shots, name)
                    no_findings(page)
                    assert [use for use in red_uses(page) if ".update" in use["at"]] == [], name
                page.get_by_role("button", name="Not now").click()
            here.s.close()


def check_health_says_this_machines_version_where_it_has_no_report(site: Callable[..., Site]) -> None:
    """A vault without a machine manifest has no Health, and one version."""
    here = Installed(site(shop, page_world), ready)
    page = here.s.open(here.s.new_link())
    answers(page, "/api/home", lambda home: home.update(health={"state": "off", "message": "This vault has no machine manifest."}))
    go(page, "#/health")
    says_update(page, f"Erudition {NEXT} is ready to install.")
    page.get_by_text("This vault has no machine manifest.").wait_for()


# --- the install's window (v25/03) -------------------------------------------


STEPS = {"published": ("Checking who published it", "Publisher checked"), "fetched": ("Downloading", "Downloaded"),
         "installed": (f"Installing beside {NOW}", f"Installed beside {NOW}"), "checked": ("Checking that it works", "Checked that it works"),
         "in use": ("Putting it in use", "In use"), "page": ("Restarting this page", "Page restarted"), "tidied": ("Tidying up", "Tidied up")}
"""The table of `specs/v25/tickets/03-window/prd.md`: each step at work, and finished or to come."""


def doctor_of(here: Installed, version: str, **found: list[dict]) -> None:
    """What the doctor of `version` found when the install checked it: nothing, but for the accounts named."""
    for account in ("personal", "acme"):
        ui_world.doctor_result(here.s.vault, found.get(account, [ui_world.check("vault", "ok", "")]), account=account, by=version)


def by_steps(machine: update_world.Machine) -> None:
    """An install that waits before each step."""
    machine.pins(NEXT)
    machine.upgrades(waits=("begin", *STEPS))


def lines_at(at: str | None, state: str = "at-work", plan: tuple[str, ...] = tuple(STEPS)) -> list[tuple[str, str]]:
    """The lines of the window while the step `at` is at work, or once it failed; all are done without one."""
    done = plan.index(at) if at else len(plan)
    failed = ": failed" if state == "failed" else ""
    return [("done", f"{STEPS[key][1]}, done") if i < done else (state, f"{STEPS[key][0]}{failed or ', at work'}") if i == done else ("to-come", f"{STEPS[key][1]}, to come")
            for i, key in enumerate(plan)]


def until_steps(page: Page, *at: object) -> dict:
    """The window once its lines are those of `lines_at(*at)`."""
    want = lines_at(*at)  # type: ignore[arg-type]
    seen: list[object] = []

    def is_there() -> bool:
        window = window_of(page)
        seen[:] = [[tuple(step[:2]) for step in window["steps"]] if window else None]
        return seen == [want]

    try:
        soon(page, is_there)
    except AssertionError:
        raise AssertionError(f"the window has {seen[0]}, not {want}") from None
    window = window_of(page)
    assert window and all(bool(took) == (state == "done") for state, _, took in window["steps"]), window
    return window


def pressed(page: Page, label: str = "Install", yes: str = f"Install {NEXT}", within: str = "#app") -> None:
    page.locator(within).get_by_role("button", name=label, exact=True).click()
    page.locator(within).get_by_role("group").get_by_role("button", name=yes, exact=True).click()


def show_steps(page: Page) -> Locator:
    return page.locator("#app").get_by_role("button", name="Show steps", exact=True)


def heard_by(page: Page) -> list[str]:
    """What a screen reader is told beside the messages, over reloads too."""
    heard: list[str] = []
    page.expose_function("heard", heard.append)
    watch = """() => {
      const said = document.getElementById("said");
      if (said) new MutationObserver(() => window.heard(said.textContent)).observe(said, {childList: true});
    }"""
    page.add_init_script(f"addEventListener('DOMContentLoaded', {watch})")
    page.evaluate(watch)
    return heard


def check_the_window_shows_an_install_step_by_step(site: Callable[..., Site], shots: Path) -> None:
    """03/1: held against the ticket's table before each step, over the reload
    into the new version, until it closes by itself after 6 seconds."""
    here = Installed(site(shop, page_world), by_steps)
    machine, page = here.machine, here.tab()
    told, heard = toasts_of(page), heard_by(page)
    pressed(page)
    window = until_steps(page, "published")
    assert (window["title"], window["notes"], window["buttons"]) == (f"Installing {NEXT}", [], ["Hide"]), window
    soon(page, lambda: focused(page) == "update health")
    assert show_steps(page).count() == 0
    machine.go("begin")
    before = 0
    for step, after in zip(STEPS, list(STEPS)[1:], strict=False):
        if step == "page":
            break
        until_steps(page, step)
        machine.go(step)
        time_said = until_steps(page, after)["time"]
        minutes, seconds = map(int, time_said.split(":"))
        assert before <= minutes * 60 + seconds < 60, time_said
        before = minutes * 60 + seconds
    page.screenshot(path=shots / "window-at-work.png")
    doctor_of(here, NEXT)
    here.s.kill()
    soon(page, lambda: (window_of(page) or {}).get("notes") == ["This page comes back by itself."])
    page.wait_for_timeout(6_000)
    window = until_steps(page, "page")
    assert window["title"] == f"Installing {NEXT}" and page.locator("#gone").is_hidden(), "the bar says it too"
    page.screenshot(path=shots / "window-away.png")
    reloads = documents(page)
    here.comes_back(NEXT)
    until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 9)
    until_steps(page, "page")
    machine.go("page")
    window = until_steps(page, "tidied")
    assert window["title"] == f"Installing {NEXT}" and window["buttons"] == ["Hide"], window
    machine.go("tidied")
    window = until_steps(page, None)
    ended = time.monotonic()
    assert (window["title"], window["notes"], window["buttons"]) == (f"{NEXT} is in use", [], ["Close"]), window
    page.screenshot(path=shots / "window-done.png")
    soon(page, lambda: page.evaluate("document.getElementById('steps').hidden") or time.monotonic() - ended > 4.5)
    assert window_of(page), "it closed before its time"
    until_window(page, None)
    assert 5.5 < time.monotonic() - ended < 8, time.monotonic() - ended
    page.wait_for_timeout(1_500)
    assert told == [] and heard == [f"Installing {NEXT}.", f"{NEXT} is in use."], (told, heard)
    page.reload()
    says_update(page, f"{NEXT}, up to date.")
    page.wait_for_timeout(1_500)
    assert window_of(page) is None and told == [], told
    shell.without_a_server(here.s)


LOADS["install"] = "/api/install"
"""`poll` has the page load the window's document too."""
FAILS_AT = {"published": "published", "fetched": "install", "installed": "files", "checked": "server", "in use": "install"}
"""A check that can fail at each step. After those the version is in use, and what goes wrong isn't a failure of the install."""


def until_line(page: Page, starts: str) -> str:
    """This machine's line in the view, once it begins with that."""
    line = page.locator("#app .update .line").filter(has_text=re.compile(rf"^{re.escape(starts)}"))
    line.wait_for()
    return line.inner_text()


def in_window(page: Page, name: str) -> Locator:
    return page.locator("#steps").get_by_role("button", name=name, exact=True)


def until_buttons(page: Page, *names: str) -> None:
    """"Try again" comes with Home's line, which is another document than the window's."""
    soon(page, lambda: (window_of(page) or {}).get("buttons") == [*names])


def copies(page: Page) -> str:
    in_window(page, "Copy details").click()
    in_window(page, "Copied").wait_for()
    text = page.evaluate("navigator.clipboard.readText()")
    in_window(page, "Copy details").wait_for()
    return text


def on_a_terminal(here: Installed, to: str = NEXT) -> subprocess.Popen:
    """`erudition upgrade`, as a person starts it."""
    return subprocess.Popen([*update_world.versions.command(here.machine.prefix), "upgrade", "--to", to], cwd=here.s.vault,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def goes_well(here: Installed, *pages: Page, **found: list[dict]) -> None:
    """The install goes on to its end, and each of `pages` comes back in the new version. The checks that it had wait for `found`."""
    here.machine.go("begin", "install", *(step for step in STEPS if step not in ("page", "tidied")))
    here.in_use(NEXT)
    doctor_of(here, NEXT, **found)
    reloads = [shell.loads(page) for page in pages]
    here.comes_back(NEXT)
    for page, asked in zip(pages, reloads, strict=True):
        until(lambda page=page, asked=asked: page.wait_for_timeout(50) or len(asked) > 0, 12)
        page.wait_for_selector("#app[aria-busy=false]")


def ends(here: Installed) -> None:
    here.machine.go("page", "tidied")


def check_the_window_says_at_which_step_an_install_failed(site: Callable[..., Site], shots: Path) -> None:
    """03/2: at each step, for the owner and for a work account. The reason is
    that of Home's line; what is copied has the bare one and names no path."""
    here = Installed(site(shop, page_world, permissions=["clipboard-read", "clipboard-write"]), by_steps)
    machine = here.machine
    place = str(machine.home / "versions")
    for account in ("", "acme"):
        page = here.tab(account=account)
        told, heard = toasts_of(page), heard_by(page)
        for n, (step, check) in enumerate(FAILS_AT.items()):
            machine.upgrades(check=check, at=step, why=f"nothing at {place}")
            heard.clear()
            if n:
                pressed(page, "Try again", within="#steps")
                soon(page, lambda: focused(page) == "steps title")
            else:
                pressed(page, "Try again" if account else "Install")
            window = until_steps(page, step, "failed")
            assert window["title"] == f"{NEXT} wasn't installed" and window["time"] == "", window
            why, still = window["notes"]
            line = until_line(page, f"{NEXT} wasn't installed: ")
            assert still == f"{NOW} is still in use." and line.casefold() == f"{NEXT} wasn't installed: {why} {still}".casefold(), (line, why)
            until_buttons(page, "Try again", "Copy details", "Close")
            assert (place in why) == (not account), why
            details = copies(page)
            assert f"{step}: failed" in details and details.startswith(f"Erudition {NEXT} wasn't installed: "), details
            assert str(here.s.vault.parent) not in details and ("upgrade.log" in details) == (not account), details
            soon(page, lambda: heard == [f"Installing {NEXT}.", f"{NEXT} wasn't installed. {why}"])
        page.screenshot(path=shots / f"window-failed-{account or 'owner'}.png")
        assert told == [], told
        page.close()


def check_the_window_of_a_run_without_steps_has_its_reason(site: Callable[..., Site]) -> None:
    """03/2: one that refused before it wrote any, and one that goes back: a
    work account can't try that again."""
    def stage(machine: update_world.Machine) -> None:
        machine.pins(NEXT)
        machine.upgrades(refuses="uv isn't on this machine.")

    here = Installed(site(shop, page_world), stage)
    page, theirs = here.tab(), here.tab(account="acme")
    pressed(page)
    until_window(page, f"{NEXT} wasn't installed")
    until_buttons(page, "Try again", "Copy details", "Close")
    window = window_of(page)
    assert window == {"title": f"{NEXT} wasn't installed", "time": "", "steps": [], "notes": ["Uv isn't on this machine.", f"{NOW} is still in use."],
                      "buttons": ["Try again", "Copy details", "Close"]}, window
    show_steps(theirs).click()
    until_window(theirs, f"{NEXT} wasn't installed")
    window = window_of(theirs)
    assert window and window["steps"] == [] and window["notes"][0] == "It couldn't begin.", window

    here.machine.pins(NOW)
    here.machine.says()
    here.machine.upgrades(check="server", at="checked")
    page.locator("#app").get_by_role("button", name=f"Go back to {BEFORE}", exact=True).wait_for()
    pressed(page, f"Go back to {BEFORE}", f"Go back to {BEFORE}")
    plan = tuple(update_world.BACK)
    assert until_steps(page, "checked", "failed", plan)["title"] == f"{BEFORE} isn't in use again"
    until_line(theirs, f"{BEFORE} isn't in use again: ")
    if window_of(theirs) is None:
        show_steps(theirs).click()
    window = until_steps(theirs, "checked", "failed", plan)
    assert (window["title"], window["buttons"]) == (f"{BEFORE} isn't in use again", ["Copy details", "Close"]), window
    until_buttons(page, "Try again", "Copy details", "Close")


def check_the_window_opens_by_itself_only_where_install_was_pressed(site: Callable[..., Site]) -> None:
    """03/3: not in a second tab, nor in a work account's, and nowhere for a
    run from a terminal. Those have "Show steps" beside each line about it."""
    here = Installed(site(shop, page_world), by_steps)
    page, other, theirs = here.tab("#/"), here.tab("#/"), here.tab("#/", "acme")
    pressed(page)
    until_steps(page, "published")
    here.machine.go("begin", "published")
    until_steps(page, "fetched")
    for tab in (other, theirs):
        for at in ("#/waiting", "#/health", "#/"):
            go(tab, at)
            show_steps(tab).wait_for()
            assert show_steps(tab).count() == 1 and window_of(tab) is None, at
        show_steps(tab).click()
        until_steps(tab, "fetched")
        assert show_steps(tab).count() == 0
        in_window(tab, "Hide").click()
        show_steps(tab).wait_for()
        assert window_of(tab) is None
    assert show_steps(page).count() == 0
    here.machine.go(*STEPS)
    here.in_use(NEXT)

    here = Installed(site(shop, page_world), by_steps)
    theirs = here.tab(account="acme")
    pressed(theirs)
    until_steps(theirs, "published")
    here.machine.go("begin", *STEPS)
    here.in_use(NEXT)

    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()
    run = on_a_terminal(here)
    here.machine.go("begin", "published")
    show_steps(page).wait_for()
    assert window_of(page) is None
    show_steps(page).click()
    until_steps(page, "fetched")
    here.machine.go(*STEPS)
    assert run.wait(20) == 0


def check_two_tabs_that_both_press_install_show_one_run(site: Callable[..., Site]) -> None:
    here = Installed(site(shop, page_world), by_steps)
    tabs = [here.tab(), here.tab("#/waiting")]
    for tab in tabs:
        tab.locator("#app").get_by_role("button", name="Install", exact=True).click()
    for tab in tabs:
        tab.locator("#app").get_by_role("group").get_by_role("button", name=f"Install {NEXT}", exact=True).click()
    here.machine.go("begin")
    for tab in tabs:
        until_steps(tab, "published")
    until(here.machine.ran)
    goes_well(here, *tabs)
    assert len(here.machine.ran()) == 1
    ends(here)
    for tab in tabs:
        until_window(tab, f"{NEXT} is in use")
    shell.without_a_server(here.s)


def check_a_hidden_window_leaves_the_end_to_a_message(site: Callable[..., Site]) -> None:
    """03/4: over a reload, and "Hide" while the server is away. The message
    of one that failed has "Show steps", and so has the line for as long as it stands."""
    here = Installed(site(shop, page_world), by_steps)
    machine, page = here.machine, here.tab()
    told = toasts_of(page)
    machine.upgrades(check="server", at="checked", waits=("checked",))
    pressed(page)
    until_steps(page, "checked")
    in_window(page, "Hide").click()
    show_steps(page).wait_for()
    assert window_of(page) is None and told == []
    page.reload()
    show_steps(page).wait_for()
    page.wait_for_timeout(1_200)
    assert window_of(page) is None and told == [], "hidden doesn't outlive a reload"
    machine.go("checked")
    toast(page, f"{NEXT} wasn't installed.").get_by_role("button", name="Show steps").click()
    until_steps(page, "checked", "failed")
    assert told == [f"{NEXT} wasn't installed.Show steps"] and page.locator("#toasts .toast").count() == 0, told
    in_window(page, "Close").click()
    later = here.tab("#/")
    for tab in (page, later):
        show_steps(tab).click()
        until_steps(tab, "checked", "failed")
    later.close()

    told.clear()
    by_steps(machine)
    pressed(page, "Try again", within="#steps")
    machine.go("begin")
    until_steps(page, "published")
    here.s.kill()
    soon(page, lambda: (window_of(page) or {}).get("notes") == ["This page comes back by itself."])
    assert page.locator("#gone").is_hidden()
    in_window(page, "Hide").click()
    shell.bar(page, INSTALLING).wait_for()
    goes_well(here, page)
    ends(here)
    done = f"Erudition {NEXT} is in use now."
    soon(page, lambda: told == [done])
    page.wait_for_timeout(1_500)
    assert told == [done] and window_of(page) is None and page.evaluate("sessionStorage.getItem('window')") is None, told
    shell.without_a_server(here.s)


def check_an_open_window_shows_the_last_install_and_the_next_one_opens_none(site: Callable[..., Site]) -> None:
    """03/1 and 2. The window of a failure goes on with a run from a terminal.
    It goes once there is nothing to show, and neither a later run nor the old
    failure brings it back."""
    here = Installed(site(shop, page_world), ready)
    machine, page = here.machine, here.tab()
    machine.upgrades(check="server", at="checked")
    pressed(page)
    until_steps(page, "checked", "failed")
    by_steps(machine)
    run = on_a_terminal(here)
    machine.go("begin")
    until_steps(page, "published")
    run.kill()
    run.wait(20)
    until_window(page, f"{NEXT} wasn't installed")
    page.locator("#app .update .line", has_text=f"{NEXT} wasn't installed").wait_for()
    machine.pins(AFTERWARDS)
    until_window(page, None)
    says_update(page, f"Erudition {AFTERWARDS} is ready to install.")
    assert page.evaluate("sessionStorage.getItem('window')") is None
    run = on_a_terminal(here, AFTERWARDS)
    machine.go("begin")
    says_update(page, f"Installing {AFTERWARDS}. This page comes back by itself.")
    show_steps(page).wait_for()
    page.wait_for_timeout(1_500)
    assert window_of(page) is None, "it came for a run that began elsewhere"
    run.kill()
    run.wait(20)


def check_the_window_stays_while_somebody_is_at_it(site: Callable[..., Site]) -> None:
    """03/5: under the pointer and with the focus in it. It closes 6 seconds
    after both left. With something left to do it stays."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()
    pressed(page)
    until_window(page, f"Installing {NEXT}")
    goes_well(here, page)
    until_window(page, f"Installing {NEXT}")
    page.locator("#steps").hover()
    ends(here)
    until_window(page, f"{NEXT} is in use")
    page.clock.run_for(20_000)
    assert window_of(page), "it closed under the pointer"
    page.mouse.move(300, 300)
    page.wait_for_timeout(200)
    page.clock.run_for(4_000)
    in_window(page, "Close").focus()
    page.wait_for_timeout(100)
    page.clock.run_for(20_000)
    assert window_of(page), "it closed with the focus in it"
    page.locator("[data-k=title]").first.focus()
    page.wait_for_timeout(100)
    page.clock.run_for(4_500)
    assert window_of(page), "the six seconds don't begin again"
    for hidden_for in (1_000, 20_000):
        set_seen(page, False)
        page.wait_for_timeout(100)
        page.clock.run_for(hidden_for)
        assert window_of(page), "it closed while nobody could see it"
        set_seen(page, True)
        page.wait_for_timeout(100)
        page.clock.run_for(4_500)
        assert window_of(page), "the six seconds don't begin again when the tab is shown"
    page.clock.run_for(2_000)
    assert window_of(page) is None
    shell.without_a_server(here.s)


def check_the_window_stays_with_what_is_left_to_do(site: Callable[..., Site], shots: Path) -> None:
    """03/5: a line for each account, with the command to copy for the owner;
    a work account is told of its own."""
    here = Installed(site(shop, page_world, permissions=["clipboard-read", "clipboard-write"]), by_steps)
    page, theirs = here.tab(), here.tab(account="acme")
    pressed(page)
    until_window(page, f"Installing {NEXT}")
    show_steps(theirs).click()
    asks = [ui_world.check("hooks", "warn", "two are missing", "erudition bootstrap")]
    goes_well(here, page, theirs, personal=asks, acme=asks)
    ends(here)
    for tab in (page, theirs):
        until_window(tab, f"{NEXT} is in use")
        tab.wait_for_timeout(200)
        tab.clock.run_for(15_000)
    window = window_of(page)
    assert window and [note.startswith("To do: erudition bootstrap") for note in window["notes"]] == [True, True], window
    assert "--scope acme" in window["notes"][1] and window["buttons"] == ["Copy command", "Copy command", "Close"], window
    page.screenshot(path=shots / "window-left.png")
    in_window(page, "Copy command").last.click()
    soon(page, lambda: "bootstrap --scope acme" in page.evaluate("navigator.clipboard.readText()"))
    window = window_of(theirs)
    assert window and len(window["notes"]) == 1 and window["buttons"] == ["Close"], window
    in_window(page, "Close").click()
    assert window_of(page) is None
    page.reload()
    says_update(page, f"{NEXT}, up to date.")
    page.wait_for_timeout(1_200)
    assert window_of(page) is None, "it comes again after it was closed"
    shell.without_a_server(here.s)


def tabs_to(page: Page, key: str, back: bool = False) -> None:
    for _ in range(120):
        page.keyboard.press("Shift+Tab" if back else "Tab")
        if focused(page) == key:
            return
    raise AssertionError(f"no Tab leads to {key}")


def check_the_window_is_used_with_the_keyboard_alone(site: Callable[..., Site]) -> None:
    """03/6: from the line to "Show steps", through the window, Escape, and
    where the focus goes then."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab("#/")
    here.machine.upgrades(check="server", at="checked", waits=("checked",))
    run = on_a_terminal(here)
    show_steps(page).wait_for()
    tabs_to(page, "steps show")
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == "steps title")
    page.get_by_role("region", name=f"Installing {NEXT}", exact=True).wait_for()
    assert page.evaluate("!!(document.getElementById('app').compareDocumentPosition(document.getElementById('steps')) & 4)"), "it stands before the view"
    page.keyboard.press("Tab")
    assert focused(page) == "steps leave"
    page.keyboard.press("Escape")
    soon(page, lambda: focused(page) == "steps show")
    assert window_of(page) is None
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == "steps title")
    tabs_to(page, "steps leave")
    here.machine.go("checked")
    until_steps(page, "checked", "failed")
    assert run.wait(20) == 1 and focused(page) == "steps leave", "the focus is lost as the window changes"
    until_buttons(page, "Try again", "Copy details", "Close")
    tabs_to(page, f"install {NEXT} window", back=True)
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == f"install no {NEXT} window")
    page.keyboard.press("Escape")
    soon(page, lambda: focused(page) == f"install {NEXT} window")
    assert window_of(page), "Escape in the question closes the window too"
    page.keyboard.press("Tab")
    assert focused(page) == "steps details"
    page.keyboard.press("Escape")
    soon(page, lambda: focused(page) == "steps show")
    page.keyboard.press("Enter")
    soon(page, lambda: focused(page) == "steps title")
    page.evaluate("location.hash = '#/memories'")
    title(page, "What agents remember")
    page.wait_for_selector("#app[aria-busy=false]")
    in_window(page, "Close").focus()
    page.keyboard.press("Enter")
    soon(page, lambda: window_of(page) is None)
    soon(page, lambda: page.evaluate("document.activeElement.matches('#app [data-k=title]')"))


LONG = "10.200.30000"
REASON = "it couldn't be installed (" + ("the folder of the new version couldn't be made, since the disk is full; " * 6)[:373] + ")"
"""400 characters."""


def shown_as(said: dict) -> dict:
    """The window's document of a run to a long version, with `said` in it."""
    done = 3 if said["state"] == "failed" else 7 if said["state"] == "done" else 2
    steps = [{"key": key, "done": n < done, "seconds": 12.345 if n < done else None} for n, key in enumerate(STEPS)]
    return {"to": LONG, "from": "10.200.29999", "steps": steps, "why": None, "left": [], "details": None, **said}


LOOKS = {
    "at-work": shown_as({"state": "installing"}),
    "failed": shown_as({"state": "failed", "why": REASON, "details": "Erudition"}),
    "left": shown_as({"state": "done", "left": [{"account": name, "to_do": [
        {"line": f"erudition bootstrap{scope}, since {LONG}'s doctor asks for it (hooks, settings)", "command": f"erudition bootstrap{scope}"}]}
        for name, scope in (("personal", ""), ("acme", " --scope acme"))]}),
}
PLACES = """() => {
  const box = el => { const {left, right, top, bottom} = el.getBoundingClientRect(); return {left, right, top, bottom}; }, steps = document.getElementById("steps");
  scrollTo(0, 1e6);
  const ends = [...document.querySelectorAll("#app *")].filter(el => el.checkVisibility() && !el.children.length && el.getBoundingClientRect().height);
  return {window: box(steps), toasts: [...document.querySelectorAll("#toasts .toast")].map(box), end: Math.max(...ends.map(el => el.getBoundingClientRect().bottom)),
    wide: steps.scrollWidth - steps.clientWidth, page: {right: document.documentElement.clientWidth, bottom: innerHeight},
    told: getComputedStyle(document.documentElement).getPropertyValue("--foot")};
}"""


def check_the_window_looks_right_at_every_width(site: Callable[..., Site], shots: Path) -> None:
    """03/7: day and night, and as at 200 % zoom (640 x 450). Nothing scrolls
    sideways, no message lies over the window or beyond the page, the end of
    each view can be read above it, and axe finds nothing."""
    for scheme in ("light", "dark"):
        here = Installed(site(shop, page_world, color_scheme=scheme), by_steps)
        page, said = here.tab(), dict(LOOKS["at-work"])
        pressed(page)
        until_steps(page, "published")

        def told_so(home: dict, said: dict = said) -> None:
            line = f"{LONG} wasn't installed: {REASON}. 10.200.29999 is still in use." if said["state"] == "failed" else f"Installing {LONG}. This page comes back by itself."
            state = said["state"] if said["state"] == "failed" else "installing"
            home["update"].update(state=state, line=line, to=LONG, button={"label": "Try again", "to": LONG, "ask": f"Install {LONG}? {KEEP}"} if state == "failed" else None)

        answers(page, "/api/install", lambda doc, said=said: doc.update(said))
        answers(page, "/api/home", told_so)
        for name, look in LOOKS.items():
            said.clear()
            said.update(look)
            titles = {"at-work": f"Installing {LONG}", "failed": f"{LONG} wasn't installed", "left": f"{LONG} is in use"}
            poll(page)
            until_window(page, titles[name])
            if name == "failed":
                in_window(page, "Try again").click()
                page.locator("#steps").get_by_role("group").wait_for()
            for at in ("project/01-Projects/Bakery/Bakery.md", "waiting", "", "health"):
                go(page, f"#/{at}")
                for width, height in ((1280, 900), (900, 900), (640, 450), (600, 900), (599, 900), (400, 900)):
                    page.set_viewport_size({"width": width, "height": height})
                    page.evaluate("import('/toasts.js').then(toasts => { toasts.notify('Added to inbox.', 'Undo', () => {}); toasts.notify('Compared three ways to store it. '.repeat(4)); })")
                    page.wait_for_timeout(80)
                    where = f"{name} at {width} px in {at or 'home'}, {scheme}"
                    fits(page, where)
                    seen = page.evaluate(PLACES)
                    box = seen["window"]
                    assert box["left"] >= 0 and box["top"] >= 0 and box["right"] <= seen["page"]["right"] and box["bottom"] <= seen["page"]["bottom"], (where, seen)
                    assert seen["wide"] <= 0, f"{where}: the window scrolls sideways"
                    assert (box["left"] == 0 and box["bottom"] == height) == (width < 600), (where, seen)
                    assert abs(height - box["top"] - float(seen["told"].removesuffix("px"))) < 1, (where, seen)
                    assert seen["end"] <= box["top"], f"{where}: the end of the view stands behind the window: {seen}"
                    for one in seen["toasts"]:
                        apart = one["bottom"] <= box["top"] or one["right"] <= box["left"]
                        assert apart and one["top"] >= 0, f"{where}: a message lies over the window: {seen}"
                    page.evaluate("scrollTo(0, 0)")
                    if at == "health":
                        page.screenshot(path=shots / f"window-{name}-{width}-{scheme}.png")
                        if width in (1280, 640, 400):
                            no_findings(page)
                    page.clock.run_for(9_000)
        page.close()


def check_the_window_comes_in_once_and_stands_still_with_reduced_motion(site: Callable[..., Site]) -> None:
    for motion, comes in (("no-preference", "rise"), ("reduce", "none")):
        here = Installed(site(shop, page_world, reduced_motion=motion), by_steps)
        page = here.tab()
        name = "getComputedStyle(document.getElementById('steps')).animationName"
        pressed(page)
        until_steps(page, "published")
        assert page.evaluate(name) == comes, motion
        page.reload()
        until_steps(page, "published")
        assert page.evaluate(name) == "none", "it moves in again after a reload"
        here.s.close()


def check_the_window_is_out_of_reach_behind_the_peek_and_the_rail(site: Callable[..., Site]) -> None:
    """One that fails meanwhile is seen once those are closed."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab("#/")
    here.machine.upgrades(check="server", at="checked", waits=("checked",))
    pressed(page)
    until_steps(page, "checked")
    is_inert, on_top = "document.getElementById('steps').inert", """() => { const {left, top, width} = document.getElementById("steps").getBoundingClientRect();
      return !!document.elementFromPoint(left + width / 2, top + 20)?.closest("#steps"); }"""
    assert page.evaluate(on_top) and not page.evaluate(is_inert)
    go(page, "#/search/oven")
    page.locator(".hit a").first.click()
    page.locator("#peek-scrim").wait_for()
    page.wait_for_timeout(400)
    assert page.evaluate(is_inert) and not page.evaluate(on_top)
    here.machine.go("checked")
    until_steps(page, "checked", "failed")
    page.keyboard.press("Escape")
    soon(page, lambda: not page.evaluate(is_inert) and page.evaluate(on_top))


def check_a_login_that_ends_takes_the_window_along(site: Callable[..., Site]) -> None:
    """03/8: signed out in a tab beside it, and an account that leaves the
    lock. An account whose rights are narrowed sees its page anew, with the
    window, which it may still see."""
    from ui_checks.quiet import narrows

    here = Installed(site(shop, page_world), by_steps)
    s, page, theirs = here.s, here.tab(), here.tab(account="acme")
    here.machine.go("begin", "published")
    pressed(page)
    until_steps(page, "fetched")
    show_steps(theirs).click()
    until_steps(theirs, "fetched")
    reloads = documents(theirs)
    narrows(s.vault)
    soon(theirs, lambda: bool(reloads))
    until_steps(theirs, "fetched")

    def holds_nothing(tab: Page, says: str) -> None:
        tab.get_by_text(says).first.wait_for(timeout=WITHIN)
        assert tab.evaluate("document.getElementById('steps').hidden && !document.getElementById('steps').textContent"), "the window is still there"
        kept = re.search(f".{{0,200}}(Publisher checked|Downloading|{re.escape(NEXT)}).{{0,200}}", tab.evaluate(HELD), re.DOTALL)
        assert not kept, kept[0]
        here.machine.go("fetched")
        tab.wait_for_timeout(1_500)
        assert window_of(tab) is None

    key = page.evaluate("sessionStorage.getItem('key')")
    beside = here.tab()
    beside.evaluate("""key => fetch('/api/bye', {method: 'POST', body: JSON.stringify({page: 'x', sign_out: true}),
        headers: {'Content-Type': 'application/json', 'X-Erudition-Key': key}})""", key)
    holds_nothing(page, "This tab's login has ended.")
    ui_world.break_lock(s.vault)
    holds_nothing(theirs, "This account no longer has access.")
    shell.expected_trouble(s, "403")


def released(folder: Path, version: str) -> Path:
    """The package as it was in that release, from the repo's tag."""
    text = subprocess.run(["git", "-C", str(REPO), "archive", f"v{version}", "erudition"], capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
    with tarfile.open(fileobj=io.BytesIO(text)) as packed:
        packed.extractall(folder, filter="data")
    return folder


def check_a_page_without_a_window_says_once_that_it_is_in_use(site: Callable[..., Site]) -> None:
    """03/9: going back to a version made of 0.26.3, whose page finds what it
    waited for. From there an install into this version is told as today too:
    what the window had kept for the run before opens nothing."""
    def stage(machine: update_world.Machine) -> None:
        machine.pins(NOW)
        machine.says()
        machine.upgrades(waits=("page",))

    here = Installed(site(shop, page_world), stage)
    page = here.tab()
    told = toasts_of(page)
    pressed(page, f"Go back to {BEFORE}", f"Go back to {BEFORE}")
    until_window(page, f"Going back to {BEFORE}")
    here.in_use(BEFORE)
    paths = here.s.env["PYTHONPATH"]
    here.s.env |= {"PYTHONPATH": f"{released(here.s.vault.parent / 'as-released', '0.26.3')}{os.pathsep}{paths}", "PYTHONSAFEPATH": "1"}
    here.comes_back(BEFORE)
    here.machine.go("page")
    soon(page, lambda: told == [f"Erudition {BEFORE} is in use now."])
    page.reload()
    says_update(page, f"{NOW} is held back on this machine.")
    page.wait_for_timeout(1_500)
    assert told == [f"Erudition {BEFORE} is in use now."] and page.locator("#steps").count() == 0, told

    told.clear()
    here.machine.pins(NEXT)
    here.machine.upgrades()
    says_update(page, f"Erudition {NEXT} is ready to install.")
    pressed(page)
    here.in_use(NEXT)
    here.s.env["PYTHONPATH"] = paths
    here.comes_back(NEXT)
    soon(page, lambda: told == [f"Erudition {NEXT} is in use now."])
    page.wait_for_timeout(1_500)
    assert told == [f"Erudition {NEXT} is in use now."] and window_of(page) is None, told
    shell.without_a_server(here.s)
    shell.expected_trouble(here.s, "400", "404")


def check_the_window_says_that_a_typed_text_holds_the_reload(site: Callable[..., Site]) -> None:
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()
    pressed(page)
    page.locator("#capture-text").fill("Buy string")
    here.machine.go("begin", *(step for step in STEPS if step not in ("page", "tidied")))
    here.in_use(NEXT)
    doctor_of(here, NEXT)
    here.comes_back(NEXT)
    waits = ["This page reloads once your text is saved."]
    soon(page, lambda: (window_of(page) or {}).get("notes") == waits)
    ends(here)
    until_window(page, f"{NEXT} is in use")
    page.clock.run_for(20_000)
    window = window_of(page)
    assert window and window["notes"] == waits and page.locator("#capture-text").input_value() == "Buy string", window
    reloads = documents(page)
    page.locator("#capture-text").fill("")
    soon(page, lambda: bool(reloads))
    until_window(page, f"{NEXT} is in use")
    assert window_of(page)["notes"] == []  # type: ignore[index]
    shell.without_a_server(here.s)


def check_the_window_draws_the_steps_that_the_document_has(site: Callable[..., Site]) -> None:
    """A click for a version that is there already shows seven steps until the
    run has written its record, and then six; `installed` can join again."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()
    pressed(page)
    until_steps(page, "published")
    taken_out: list[str] = ["installed"]
    answers(page, "/api/install", lambda doc: doc.update(steps=[step for step in doc["steps"] if step["key"] not in taken_out]))
    here.machine.go("begin", "published")
    six = tuple(step for step in STEPS if step != "installed")
    until_steps(page, "fetched", "at-work", six)
    taken_out.clear()
    here.machine.go("fetched")
    until_steps(page, "installed")


def check_the_window_leaves_out_a_step_that_a_later_version_added(site: Callable[..., Site]) -> None:
    """A typed text holds this page while a later version's server answers.
    None of its own steps is shown as another one's."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()

    def scans(doc: dict) -> None:
        at = [step["key"] for step in doc["steps"]].index("fetched") + 1
        doc["steps"].insert(at, {"key": "scanned", "done": doc["steps"][at]["done"], "seconds": 1.0 if doc["steps"][at]["done"] else None})

    answers(page, "/api/install", scans)
    pressed(page)
    here.machine.go("begin", "published")
    until_steps(page, "fetched")
    here.machine.go("fetched")
    nothing_at_work = [(state if state == "done" else "to-come", name if state == "done" else f"{STEPS['installed'][1]}, to come" if state == "at-work" else name)
                       for state, name in lines_at("installed")]
    soon(page, lambda: [tuple(line[:2]) for line in (window_of(page) or {}).get("steps", [])] == nothing_at_work)
    go(page, "#/log")
    assert window_of(page) and here.s.trouble == [], here.s.trouble


# --- what the page says while its server is away (v25/04) --------------------


NOBODY = "Erudition doesn't answer. This page is from 09:0"
LATE = f"Erudition hasn't come back since the install of {NEXT} began."
RUN_IT, ASK_THE_AGENT = "Run `erudition ui` again.", "Ask the agent in this thread to open Erudition again."
ABOUT_THE_SERVER = re.compile("doesn't answer|hasn't come back|has stopped\\.")
NOTES_ANSWERS = """() => { const real = window.fetch; window.heard = Date.now();
  window.fetch = async (path, how) => { const answer = await real(path, how); window.heard = Date.now(); return answer; };
  const bar = document.getElementById("gone"); window.turned = null;
  new MutationObserver(() => { if (bar.textContent.includes("hasn't come back")) window.turned ??= Date.now() - window.heard; }).observe(bar, {childList: true}); }"""
"""When the last answer came, and how long after it the bar said that the server hasn't come back."""


def silent_for(tabs: list[Page], seconds: float) -> None:
    """The pages' clock goes on until none of `tabs` has had an answer for so long. The last ones came within a second of each other."""
    left = max(seconds * 1000 - tab.evaluate("Date.now() - window.heard") for tab in tabs)
    if left > 0:
        tabs[0].context.clock.run_for(int(left))
    tabs[0].wait_for_timeout(200)


def without_an_answer(here: Installed, *tabs: Page) -> list[Page]:
    for tab in tabs:
        tab.evaluate(NOTES_ANSWERS)
    tabs[0].wait_for_timeout(2_500)
    here.s.kill()
    return list(tabs)


def line_of(page: Page) -> str:
    return page.locator("#app .installing, #app .update .line").first.inner_text()


def bar_of(page: Page) -> str:
    gone = page.locator("#gone")
    return gone.inner_text() if gone.is_visible() else ""


def check_a_tab_that_saw_no_install_says_only_that_nobody_answers(site: Callable[..., Site]) -> None:
    """04/1, the first fault: it can't know why. The same in one without a
    login, and for what isn't saved."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab("#/")
    tabs = [page]
    shell.settled(page)
    with unaware(page):
        run = on_a_terminal(here)
        here.machine.go("begin")
        until(lambda: (here.machine.home / "steps.json").exists())
        without_an_answer(here, page)
    for seconds in (5, 88, 91):
        silent_for(tabs, seconds)
        shell.bar(page, NOBODY).wait_for(timeout=7_000)
        assert re.fullmatch(rf"{re.escape(NOBODY)}\d and comes back by itself\.", bar_of(page)), bar_of(page)
        assert "Installing" not in page.locator("body").inner_text()
    page.locator("#capture-text").fill("Buy string")
    page.locator("#capture-text").press("Enter")
    toast(page, "Not added to the inbox: Erudition doesn't answer.").wait_for(timeout=12_000)
    run.kill()
    run.wait(20)
    shell.without_a_server(here.s)


def check_bar_home_and_health_say_the_same_while_an_install_has_the_server(site: Callable[..., Site], shots: Path) -> None:
    """04/1, the second fault, and 04/2: the words turn 90 seconds after the
    last answer, everywhere at once, also beside a thread."""
    here = Installed(site(shop, page_world), by_steps)
    home, health, waiting = here.tab("#/"), here.tab(), here.tab("#/waiting")
    beside = here.s.beside(SHOP, at="#/health")
    run = on_a_terminal(here)
    here.machine.go("begin")
    tabs = [home, health, waiting, beside]
    for tab in tabs:
        soon(tab, lambda tab=tab: line_of(tab) == INSTALLING)
    without_an_answer(here, *tabs)
    ends = dict.fromkeys(tabs, RUN_IT) | {beside: ASK_THE_AGENT}
    for seconds in (5, 88, 91):
        silent_for(tabs, seconds)
        for tab in tabs:
            words = f"{LATE} {ends[tab]}" if seconds > 90 else INSTALLING
            if seconds == 5:
                soon(tab, lambda tab=tab: bar_of(tab) != "")
            assert (bar_of(tab), line_of(tab)) == (words, words), (seconds, tab.url, bar_of(tab), line_of(tab))
            assert ("calm" in (tab.locator("#gone").get_attribute("class") or "")) == (seconds < 90)
    turned = [tab.evaluate("window.turned") for tab in tabs]
    assert all(90_000 <= ms < 90_600 for ms in turned), turned
    shots_at(home, shots, "server-away-home")
    no_findings(home)
    run.kill()
    run.wait(20)
    shell.without_a_server(here.s)


def check_the_window_and_its_line_say_what_the_bar_says(site: Callable[..., Site], shots: Path) -> None:
    """04/2: the title names the install, so the line leaves that out."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()
    pressed(page)
    here.machine.go("begin")
    until_steps(page, "published")
    tabs = without_an_answer(here, page)
    for seconds in (5, 88, 91):
        silent_for(tabs, seconds)
        if seconds < 90:
            words = (f"Installing {NEXT}", ["This page comes back by itself."], "", INSTALLING)
        else:
            words = (f"Installing {NEXT}", [f"Erudition hasn't come back since the install began. {RUN_IT}"], f"{LATE} {RUN_IT}", f"{LATE} {RUN_IT}")

        def said() -> tuple:
            window = window_of(page) or {}
            return window.get("title"), window.get("notes"), bar_of(page), line_of(page)

        if seconds == 5:
            soon(page, lambda words=words: said() == words)
        assert said() == words, (seconds, said())
        until_steps(page, "published")
    page.screenshot(path=shots / "server-away-window.png")
    no_findings(page)
    here.comes_back(NOW)
    soon(page, lambda: (window_of(page) or {}).get("notes") == [])
    shell.without_a_server(here.s)


def check_a_page_that_a_text_holds_blames_no_install_that_is_over(site: Callable[..., Site]) -> None:
    """The new version's server has answered. When it goes later, the install
    isn't why, though this page of the old version still awaits its reload."""
    here = Installed(site(shop, page_world), by_steps)
    page = here.tab()
    pressed(page)
    page.locator("#capture-text").fill("Buy string")
    here.machine.go("begin", *STEPS)
    here.in_use(NEXT)
    doctor_of(here, NEXT)
    here.comes_back(NEXT)
    shell.bar(page, shell.UPDATED).wait_for(timeout=7_000)
    ends(here)
    until_window(page, f"{NEXT} is in use")
    tabs = without_an_answer(here, page)
    for seconds in (5, 88, 91):
        silent_for(tabs, seconds)
        shell.bar(page, NOBODY).wait_for(timeout=7_000)
        window = window_of(page)
        assert re.fullmatch(rf"{re.escape(NOBODY)}\d and comes back by itself\.", bar_of(page)), (seconds, bar_of(page))
        assert window and window["title"] == f"{NEXT} is in use" and window["notes"] == [] and "hasn't come back" not in line_of(page), (window, line_of(page))
    assert page.locator("#capture-text").input_value() == "Buy string"
    here.s.start(NEXT)
    shell.bar(page, shell.UPDATED).wait_for(timeout=7_000)
    shell.without_a_server(here.s)


NOTES_THE_BAR = "() => { const bar = document.getElementById('gone'); window.barSaid = []; new MutationObserver(() => window.barSaid.push(bar.textContent)).observe(bar, {childList: true}); }"


def check_nothing_about_the_server_stays_once_it_is_back(site: Callable[..., Site]) -> None:
    """04/3: after 5 seconds, after 120, and in the new version. Between them it
    was back for a moment, from which the 90 seconds count again. What was to
    be said at their end isn't, once it is back."""
    here = Installed(site(shop, page_world), by_steps)
    page, unseen = here.tab("#/"), here.tab("#/health")
    pressed(page)
    here.machine.go("begin")
    until_steps(page, "published")
    in_window(page, "Hide").click()
    unseen.evaluate("import('/server.js').then(server => server.keep('installing', null))")
    tabs = [page, unseen]
    for seconds, version in ((5, NOW), (60, NOW), (60, NOW), (120, NOW), (120, NEXT)):
        without_an_answer(here, *tabs)
        if version == NEXT:
            here.machine.go("install", *STEPS)
            here.in_use(NEXT)
            doctor_of(here, NEXT)
        silent_for(tabs, seconds)
        for tab in tabs:
            soon(tab, lambda tab=tab: bar_of(tab) != "")
        assert bar_of(page) == (f"{LATE} {RUN_IT}" if seconds > 90 else INSTALLING), (seconds, bar_of(page))
        reloads = [shell.loads(tab) for tab in tabs]
        here.comes_back(version)
        began = time.monotonic()
        for tab, asked in zip(tabs, reloads, strict=True):
            until(lambda tab=tab, asked=asked: tab.wait_for_timeout(50) or (bool(asked) if version == NEXT else bar_of(tab) == ""), 7 - (time.monotonic() - began))
        for tab in tabs:
            tab.wait_for_selector("#app[aria-busy=false]")
            soon(tab, lambda tab=tab: not ABOUT_THE_SERVER.search(tab.locator("body").inner_text()) and bar_of(tab) == "")
        if version == NOW and seconds < 90:
            page.evaluate(NOTES_THE_BAR)
            for _ in range(seconds, 94, 2):
                page.clock.run_for(2_000)
                page.wait_for_timeout(60)
            assert page.evaluate("window.barSaid") == [], (seconds, page.evaluate("window.barSaid"))
    says_update(unseen, f"{NEXT}, up to date.")
    shell.without_a_server(here.s)


# --- Memories in two halves (v25/08) -------------------------------------------------


SIDE = "01-Projects/Bakery/Bakery Decisions.md"
MENU, KEY = "The menu is written in one file.", "One key for both machines."
OWN_FOLDER = "home/.claude/projects/-code-garden/memory"


def lately(new: int, more: str = "") -> Callable[[Path], None]:
    """`shop` with so many new ones, six at least. From the newest: two decisions of today, the Bakery's of yesterday, three
    memories, and steps of the days before. The newest memory by its file isn't new: it says that it was made in February."""
    def change(vault: Path) -> None:
        shop(vault)
        steps = "".join(f"- 2026-03-0{8 - n % 5}: Step {n} is done by hand. Why: the machine is slow at {n}. Beat: a second machine.\n" for n in range(new - 6))
        ui_world.write(vault, SIDE, "# Bakery decisions\n\n- 2026-03-10 (user): The menu is written in one file. Why: two of them said different things. "
                       f"Beat: a file for each day.\n- 2026-03-10: One key for both machines.\n{more}{steps}")
        newest = ui_world.write(vault, "Memory/rolls.md", "---\nname: The rolls\ncreated: 2026-02-01\n---\n\nTwenty each morning.\n")
        os.utime(newest, ((ui_world.NOW - dt.timedelta(minutes=30)).timestamp(),) * 2)
    return change


def in_halves(site: Callable[..., Site], change: Callable[[Path], None] | None = None, room: int = 1380, at: str = "#/memories", **context: object) -> tuple[Site, Page]:
    s = site(change or lately(13), page_world, **context)
    page = s.beside(SHOP)
    page.set_default_timeout(8_000)
    shell.with_room(page, room)
    go(page, at)
    page.locator(".reader").wait_for()
    return s, page


def boxes(page: Page, *where: str) -> list[dict[str, float] | None]:
    """Where these stand, all in one step of the page: one that is asked for and then measured has no place when the page was drawn between the two."""
    return page.evaluate("""all => all.map(where => { const el = document.querySelector(where); if (!el?.checkVisibility()) return null;
        const {x, y, width, height} = el.getBoundingClientRect(); return {x, y, width, height}; })""", list(where))


def chosen(page: Page) -> str:
    return squeeze(inner_texts(page.locator(".reader #chosen"))[0])


def marked(page: Page) -> list[str]:
    """The titles of the rows that are marked as chosen."""
    return inner_texts(page.locator(".list [aria-current=true] :is(.title, .section-label)"))


def listed_rows(page: Page, within: str = ".list") -> list[str]:
    return inner_texts(page.locator(f"{within} .one .title"))


def row(page: Page, words: str) -> Locator:
    return page.locator(".list .one", has_text=words)


def chooses(page: Page, words: str) -> None:
    row(page, words).first.click()
    soon(page, lambda: words in chosen(page))


WRITES = """() => { window.wrote = []; const real = history.replaceState.bind(history);
  history.replaceState = (state, title, url) => { if (url) window.wrote.push(url); real(state, title, url); }; }"""
"""Notes each address that the page writes from now on."""


def named(page: Page) -> str:
    """What the address calls the chosen one, once a last move is written."""
    page.wait_for_timeout(450)
    return page.evaluate("new URLSearchParams(location.hash.split('?')[1] ?? '').get('open') ?? ''")


def check_memories_stand_in_two_halves_in_a_wide_window(site: Callable[..., Site]) -> None:
    """Eval 3: the first new one is shown, and nothing says that it was seen but the button."""
    for room in (1100, 1380, 1616, 2200):
        s, page = in_halves(site, room=room)
        sent = requests_of(page)
        page.reload()
        page.locator(".reader").wait_for()
        assert chosen(page) == MENU and marked(page) == [MENU], (room, chosen(page), marked(page))
        assert named(page) == "" and page.url.endswith("#/memories"), page.url
        text = squeeze(page.locator(".reader").inner_text())
        assert text == "DECISION · BAKERY · 10 MAR (USER) The menu is written in one file. Why two of them said different things. What it beat a file for each day. Open the note Next", text
        view, half, reader, part = boxes(page, ".memories", ".list", ".reader", ".reader .lines")
        assert view and half and reader and part
        assert view["width"] == min(room, 1640) and abs(half["width"] - 0.42 * view["width"]) < 1, (room, view, half)
        assert abs(half["y"] - reader["y"]) < 8 and half["x"] + half["width"] < part["x"] and part["width"] <= 820, (half, reader, part)
        beside = view["x"] + view["width"] - part["x"] - part["width"]
        assert room > 1616 or beside <= 60, (room, beside)
        fits(page, f"Memories at {room}")
        for button in page.locator(".list .one").all()[1:4]:
            button.click()
        assert not [path for _, path in sent if "/api/seen" in path] and not list((s.vault / ".erudition").glob("ui-marked*")), "reading marks as seen"
        s.close()


def check_the_button_alone_marks_what_is_new_as_seen(site: Callable[..., Site]) -> None:
    """Eval 3: once, and the newest memory is what is shown then, unless a
    person had chosen a memory, which stays."""
    s, page = in_halves(site)
    sent = requests_of(page)
    mark = page.locator("#new").get_by_role("button", name="Mark all 13 seen")
    mark.click()
    page.locator("#new").wait_for(state="detached")
    assert [path for _, path in sent if "/api/seen" in path] == ["/api/seen"]
    assert chosen(page) == "The rolls" and marked(page) == ["The rolls"] and named(page) == "", (chosen(page), page.url)
    assert focused(page) == page.locator(".list [aria-current]").get_attribute("data-k"), focused(page)
    ui_world.write(s.vault, LATER, "---\nname: Later\ncreated: 2026-03-10T09:01:00+01:00\n---\n\nSaved after it.\n")
    page.locator("#new").get_by_role("button", name="Mark 1 seen").wait_for()
    ui_world.write(s.vault, SIDE, "# Bakery decisions\n\n- 2026-03-11: Doors open at six.\n")
    page.locator("#new").get_by_role("button", name="Mark all 2 seen").wait_for()
    chooses(page, "Writing style")
    page.locator("#new").get_by_role("button", name=re.compile("^Mark ")).click()
    page.locator("#new").wait_for(state="detached")
    assert chosen(page) == "Writing style" and marked(page) == ["Writing style"]


def check_news_above_the_views_own_choice_leaves_it_chosen(site: Callable[..., Site]) -> None:
    """Prd 6: the view chooses as it opens and as the button was pressed, and not again as something newer arrives."""
    s, page = in_halves(site)
    note = s.vault / SIDE
    ui_world.write(s.vault, SIDE, note.read_text(encoding="utf-8").replace("- 2026-03-10 (user)", "- 2026-03-11: Doors open at six.\n- 2026-03-10 (user)", 1))
    soon(page, lambda: listed_rows(page)[0] == "Doors open at six.")
    assert chosen(page) == MENU and marked(page) == [MENU] and named(page) == "", (chosen(page), page.url)
    page.locator("#new").get_by_role("button", name="Mark all 14 seen").click()
    page.locator("#new").wait_for(state="detached")
    assert chosen(page) == "The rolls"
    ui_world.write(s.vault, LATER, "---\nname: Later\ncreated: 2026-03-12T09:01:00+01:00\n---\n\nSaved after it.\n")
    row(page, "Later").first.wait_for()
    assert chosen(page) == "The rolls" and marked(page) == ["The rolls"] and named(page) == "", (chosen(page), page.url)


def check_an_edit_makes_the_views_own_choice_the_persons(site: Callable[..., Site]) -> None:
    """Prd 6 and 8: from the press on Edit on. What was chosen before and is back, and the button, leave the form where somebody types."""
    s, page = in_halves(site)
    tools, reader = s.vault.parent / OWN_FOLDER / "tools.md", page.locator(".reader")
    was, day = tools.read_text(encoding="utf-8"), tools.stat().st_mtime

    def goes_and_is_back(begin: Callable[[], None], name: str) -> None:
        chooses(page, "Garden tools")
        tools.unlink()
        soon(page, lambda: chosen(page) == name)
        begin()
        page.keyboard.type("Mine. ")
        os.utime(ui_world.write(tools.parent, tools.name, was), (day, day))
        page.locator("#rail").get_by_role("link", name="Log").focus()
        row(page, "Garden tools").first.wait_for()
        assert chosen(page) == name and "Mine. " in page.locator(".reader textarea").input_value(), chosen(page)

    goes_and_is_back(lambda: reader.get_by_role("button", name="Edit").click(), "Writing style")
    assert marked(page) == ["Writing style"] and len(named(page)) == 32
    goes_and_is_back(lambda: reader.locator("textarea").focus(), "Writing style")
    reader.get_by_role("button", name="Cancel").click()
    chooses(page, MENU)
    page.locator("#new").get_by_role("button", name=re.compile("^Mark ")).click()
    page.locator("#new").wait_for(state="detached")
    assert chosen(page) == "The rolls" and named(page) == ""
    reader.get_by_role("button", name="Edit").click()
    page.keyboard.type("Mine. ")
    ui_world.write(s.vault, LATER, "---\nname: Later\ncreated: 2026-03-12T09:01:00+01:00\n---\n\nSaved after it.\n")
    page.locator("#rail").get_by_role("link", name="Log").focus()
    page.locator("#new").get_by_role("button", name="Mark 1 seen").click()
    page.locator("#new").wait_for(state="detached")
    assert chosen(page) == "The rolls" and "Mine. " in page.locator(".reader textarea").input_value(), chosen(page)


def check_an_edit_that_was_left_is_chosen_again_where_the_view_shows_it(site: Callable[..., Site]) -> None:
    """Prd 6 and 8: without a focus in the form, neither the button nor what was chosen before and is back takes the text away."""
    s, page = in_halves(site)
    tools, text = s.vault.parent / OWN_FOLDER / "tools.md", page.locator(".reader textarea")

    def is_shown() -> bool:
        return text.count() == 1 and "Mine. " in text.input_value()

    def goes_away_and_back() -> None:
        go(page, "#/log")
        go(page, "#/memories")
        page.locator(".reader").wait_for()

    page.locator("#new").get_by_role("button", name="Mark all 13 seen").click()
    page.locator("#new").wait_for(state="detached")
    changed = time.time()
    for name, minute, late in (("Later", 5, 0), ("Changed last", 1, 60)):  # the first is the newest of what is new, the second the newest memory
        note = ui_world.write(s.vault, f"Memory/{name.replace(' ', '-').lower()}.md", f"---\nname: {name}\ncreated: 2026-03-12T09:0{minute}:00+01:00\n---\n\nSaved.\n")
        os.utime(note, (changed + late, changed + late))
    page.locator("#new").wait_for()
    goes_away_and_back()
    assert chosen(page) == "Later"
    page.locator(".reader").get_by_role("button", name="Edit").click()
    page.keyboard.type("Mine. ")
    goes_away_and_back()
    assert chosen(page) == "Later" and is_shown() and named(page), (chosen(page), page.url)
    page.locator("#new").get_by_role("button", name=re.compile("^Mark ")).click()
    page.locator("#new").wait_for(state="detached")
    assert chosen(page) == "Later" and is_shown(), chosen(page)
    chooses(page, "Garden tools")
    page.locator(".reader").get_by_role("button", name="Next").click()
    after = chosen(page)
    page.locator(".reader").get_by_role("button", name="Edit").click()
    page.keyboard.type("Mine. ")
    was, day = tools.read_text(encoding="utf-8"), tools.stat().st_mtime
    chooses(page, "Garden tools")
    tools.unlink()
    soon(page, lambda: chosen(page) == after)
    os.utime(ui_world.write(tools.parent, tools.name, was), (day, day))
    row(page, "Garden tools").first.wait_for()
    assert chosen(page) == after and is_shown(), chosen(page)


def check_a_row_that_the_keys_choose_is_in_sight_whole(site: Callable[..., Site]) -> None:
    s, page = in_halves(site)
    page.locator(".list [aria-current]").focus()
    foot, lowest = 0, 0
    for key in ["ArrowDown"] * 24 + ["ArrowUp"] * 24:
        page.keyboard.press(key)
        top, foot = page.locator(".list [aria-current]").evaluate("el => { const box = el.getBoundingClientRect(); return [box.top, box.bottom]; }")
        assert top >= 0 and foot <= 900, (key, chosen(page), top, foot)
        lowest = max(lowest, page.evaluate("scrollY"))
    assert lowest > 0, "no row was out of sight"


def check_tab_goes_to_a_row_where_the_chosen_one_has_none(site: Callable[..., Site]) -> None:
    """Prd's "Keyboard": the word leaves the chosen one out, and an address names what isn't there. Not to the button, which is a press from marking all as seen."""
    s, page = in_halves(site)
    only, at = page.get_by_label("Show only memories with this text"), "() => document.activeElement.querySelector('.title')?.innerText ?? document.activeElement.innerText"
    only.fill("shed")
    assert marked(page) == []
    only.press("Tab")
    assert page.evaluate(at) == "Garden tools", focused(page)
    go(page, "#/log")
    go(page, "#/memories?open=" + "0" * 32)
    page.locator(".reader").get_by_text("This one isn't there any more.").wait_for()
    only.press("Tab")
    assert page.evaluate(at) == MENU, focused(page)
    page.keyboard.press("ArrowUp")
    assert focused(page) == "mark seen", "it is still a row for the keys"


def check_a_press_on_a_half_shown_row_leaves_the_page_where_it_is(site: Callable[..., Site]) -> None:
    s, page = in_halves(site)
    foot = page.evaluate("""() => { const row = [...document.querySelectorAll('.list .one')].find(el => el.getBoundingClientRect().top > innerHeight);
        scrollTo(0, row.getBoundingClientRect().top - innerHeight + 20); return row.querySelector('.title, .section-label').innerText; }""")
    was = page.evaluate("scrollY")
    page.mouse.click(400, 900 - 5)
    soon(page, lambda: foot in marked(page))
    page.wait_for_timeout(200)
    assert page.evaluate("scrollY") == was > 0, (page.evaluate("scrollY"), was)


def check_what_was_opened_before_the_button_was_pressed_is_chosen(site: Callable[..., Site]) -> None:
    """Below 1100 px, where nothing was chosen yet; the reader said that it isn't there any more."""
    s, page = in_halves(site)
    shell.with_room(page, 1000)
    memory(page, "Garden tools").locator("summary").click()
    page.locator("#new").get_by_role("button", name="Mark all 13 seen").click()
    page.locator("#new").wait_for(state="detached")
    shell.with_room(page, 1380)
    page.locator(".reader").wait_for()
    assert chosen(page) == "Garden tools" and marked(page) == ["Garden tools"]


def check_the_fold_opened_last_is_what_is_chosen(site: Callable[..., Site]) -> None:
    """Eval 3 and 2: over the 1100 px and back."""
    s, page = in_halves(site)
    shell.with_room(page, 1000)
    page.locator(".memory").first.wait_for()
    assert page.locator("#app details[open]").count() == 0 and page.locator(".list, .reader").count() == 0
    assert memory(page, "Garden tools").locator("summary").inner_text() == "Garden tools Where they are."
    memory(page, "Garden tools").locator("summary").click()
    memory(page, "Writing style").locator("summary").click()
    shell.with_room(page, 1380)
    page.locator(".reader").wait_for()
    assert chosen(page) == "Writing style" and named(page) != ""
    chooses(page, "Deploying the shop")
    shell.with_room(page, 1000)
    memory(page, "Deploying the shop").get_by_text("Push to main").wait_for()
    shell.with_room(page, 1380)
    page.locator(".reader").wait_for()
    assert chosen(page) == "Deploying the shop"
    chooses(page, KEY)
    shell.with_room(page, 1000)
    page.locator(".memory").first.wait_for()
    shell.with_room(page, 1380)
    page.locator(".reader").wait_for()
    assert chosen(page) == KEY and marked(page) == [KEY], "a decision has no fold, and stays chosen"


def check_memories_are_read_and_corrected_by_keyboard(site: Callable[..., Site]) -> None:
    """Eval 4, with 200 new ones."""
    s = site(lately(200), page_world)
    page = s.beside(SHOP, at="#/")
    page.set_default_timeout(8_000)
    shell.with_room(page, 1380)
    go(page, "#/memories")
    page.locator(".reader").wait_for()
    page.get_by_role("button", name="All 200", exact=True).click()
    page.locator(".list input").focus()
    press = page.keyboard.press
    for key in ("ArrowDown", "End", "Home"):
        press(key)
    assert focused(page) == "filter" and chosen(page) == MENU
    press("Tab")
    assert page.evaluate("document.activeElement.closest('.list [aria-current]') !== null"), focused(page)
    page.wait_for_timeout(500)  # End and Home in a field scroll the page on a Mac, and it glides
    page.evaluate("scrollTo(0, 0)")
    for _ in range(5):
        press("ArrowDown")
    page.wait_for_timeout(200)
    assert page.evaluate("scrollY") == 0, "the page scrolls under rows that are in sight"
    assert chosen(page) == "Writing style" and page.evaluate("document.activeElement.querySelector('.title').innerText") == "Writing style"
    press("Tab")
    assert focused(page) == "reader"
    press("Tab")
    assert focused(page).startswith("edit ")
    press("Enter")
    soon(page, lambda: focused(page).startswith("text memory "))
    page.locator("textarea").evaluate("el => el.setSelectionRange(el.value.length, el.value.length)")
    page.keyboard.type("Mine.")
    press("ArrowDown")
    press("End")
    assert chosen(page) == "Writing style", "the list's keys work in a field"
    press("Shift+Tab")
    press("Shift+Tab")
    press("ArrowDown")
    assert chosen(page) != "Writing style" and page.locator("textarea").count() == 0
    assert "BEING CHANGED" in row(page, "Writing style").first.inner_text().upper()
    press("ArrowUp")
    assert chosen(page) == "Writing style" and "Mine." in page.locator("textarea").input_value()
    press("Tab")
    press("Tab")
    press("Tab")
    assert focused(page).startswith("save ")
    press("Enter")
    page.get_by_text("Saved.").wait_for()
    assert "Mine." in (s.vault / "Memory/style.md").read_text(encoding="utf-8")
    page.locator(".list [aria-current]").focus()
    press("End")
    last = chosen(page)
    assert last == listed_rows(page)[-1] and page.get_by_role("button", name="Next").is_disabled()
    press("ArrowDown")
    press("ArrowUp")
    press("ArrowUp")
    press("Tab")
    page.get_by_role("button", name="Next").focus()
    press("Enter")
    assert focused(page) == "next" and page.get_by_role("button", name="Next").is_enabled()
    press("Enter")
    assert chosen(page) == last and focused(page) == "next" and page.get_by_role("button", name="Next").is_disabled()
    press("Enter")
    assert chosen(page) == last
    page.go_back()
    page.locator("#working-title").wait_for()
    assert page.url.endswith("#/")


HOLDS_DOWN = """async times => { let took = 0;
  for (let n = 0; n < times; n++) {
    const began = performance.now();
    document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true, cancelable: true}));
    took += performance.now() - began;
    await new Promise(resolve => setTimeout(resolve, 25));
  }
  return [took / times, window.wrote.length]; }"""


def check_down_held_over_200_rows_writes_the_address_once(site: Callable[..., Site]) -> None:
    """Eval 4, over more than five seconds. How long one step takes is
    printed: a held key comes about every 30 ms."""
    s, page = in_halves(site, lately(200))
    page.get_by_role("button", name="All 200", exact=True).click()
    row(page, MENU).click()
    page.wait_for_timeout(450)
    page.evaluate(WRITES)
    took, written = page.evaluate(HOLDS_DOWN, 199)
    assert chosen(page) == listed_rows(page, "#new")[-1], chosen(page)
    assert written == 0, "it is written while the key is held"
    assert named(page).startswith("decision-") and len(page.evaluate("wrote")) == 1, page.evaluate("wrote")
    [box] = boxes(page, ".list [aria-current]")
    assert box and 0 <= box["y"] and box["y"] + box["height"] <= 900, f"the chosen row is out of sight: {box}"
    print(f"  one step: {took:.1f} ms")


def check_every_new_one_can_be_reached(site: Callable[..., Site]) -> None:
    """Eval 5 and prd 7: the first twelve, then all that the server named, and how many go beyond."""
    for new, first, all_of_them, beyond in ((12, 12, "", ""), (13, 12, "All 13", ""), (51, 12, "All 51", ""), (250, 12, "All 200", "and 50 more")):
        s, page = in_halves(site, lately(new))
        part = page.locator("#new")
        assert part.locator("[data-k='mark seen']").text_content() == f"Mark all {new} seen"
        assert len(listed_rows(page, "#new")) == first and part.locator("[data-k='all new']").count() == bool(all_of_them)
        if all_of_them:
            thirteenth = row(page, "Step 6 ").first
            assert part.locator("[data-k='all new']").text_content() == all_of_them
            if new == 51:
                page.locator(".list input").fill("is done by hand")
                assert part.locator("[data-k='all new']").text_content() == "All 45", "as many as the word leaves"
                page.locator(".list input").fill("")
            part.locator("[data-k='all new']").click()
            soon(page, lambda all_of_them=all_of_them: len(listed_rows(page, "#new")) == int(all_of_them.split()[1]))
            assert chosen(page) == MENU and thirteenth.count(), "All chooses nothing"
            assert page.evaluate("document.activeElement === document.querySelectorAll('#new .one')[12]"), focused(page)
        assert part.get_by_text(re.compile("^and .* more")).count() == bool(beyond) and beyond in part.inner_text()
        shell.with_room(page, 700)
        page.locator("#new li").first.wait_for()
        assert page.locator("#new li").count() == min(new, 200) and beyond in page.locator("#new").inner_text()
        s.close()


def check_next_goes_on_to_what_isnt_shown_yet(site: Callable[..., Site]) -> None:
    """From the twelfth of 13 to the thirteenth, and on to the memories."""
    s, page = in_halves(site)
    row(page, listed_rows(page, "#new")[11]).click()
    page.get_by_role("button", name="Next").click()
    assert marked(page) == listed_rows(page, "#new")[12:] and focused(page) == "next"
    page.get_by_role("button", name="Next").click()
    assert "TO TIDY" in marked(page)[0].upper() or marked(page)[0] in listed_rows(page)[13:], marked(page)


def check_200_new_ones_are_drawn_in_time(site: Callable[..., Site]) -> None:
    """Eval 5: the quickest of 20 drawings, since the machine does other work."""
    s, page = in_halves(site, lately(200))
    page.get_by_role("button", name="All 200", exact=True).click()
    soon(page, lambda: len(listed_rows(page, "#new")) == 200)
    took = page.evaluate("""() => import('/state.js').then(({draw}) => Array.from({length: 20}, () => {
        const began = performance.now(); draw(); document.body.offsetHeight; return performance.now() - began; }).sort((a, b) => a - b))""")
    print(f"  {took[0]:.0f} ms, half of them within {took[10]:.0f} ms")
    assert took[0] < 200, took


def check_the_word_in_the_field_stays(site: Callable[..., Site]) -> None:
    """Eval 6, in both forms: it is in the address, so the page loads itself
    anew under it, also in the moment in which it isn't written yet, and the
    way back from another view finds it."""
    for room, rows in ((1380, ".list .one .title"), (900, ".memory summary b")):
        s = site(lately(13), page_world)
        page = s.beside(SHOP)
        page.set_default_timeout(8_000)
        shell.with_room(page, room)
        go(page, "#/memories")
        page.locator(rows).first.wait_for()
        only = page.get_by_label("Show only memories with this text")
        only.press_sequentially("shed")
        narrowed = inner_texts(page.locator(rows))
        assert narrowed == ["Garden tools"] * (2 if room == 1380 else 1), narrowed
        page.wait_for_timeout(450)
        assert page.url.endswith("#/memories?with=shed"), page.url
        go(page, "#/log")
        page.go_back()
        soon(page, lambda only=only: only.input_value() == "shed")
        assert inner_texts(page.locator(rows)) == narrowed
        only.press("End")
        reloads = shell.loads(page)
        page.route("**/api/hello", lambda route: (time.sleep(0.05), route.continue_()))
        s.kill()
        s.start("99.0.0")
        only.press_sequentially(".")
        come_back(page)
        soon(page, lambda reloads=reloads: len(reloads) == 1)
        page.locator(rows).first.wait_for()
        assert only.input_value() == "shed." and inner_texts(page.locator(rows)) == narrowed
        shell.without_a_server(s)
        s.close()


def check_a_word_that_is_written_a_moment_late_isnt_lost(site: Callable[..., Site]) -> None:
    """The page wants to load itself anew while somebody types, and the view
    is left before the 300 ms are over: by a link, which takes no focus in
    Safari, and from another field."""
    s, page = in_halves(site)
    reloads = shell.loads(page)
    with shell.another_version(s, page):
        page.evaluate("""() => { const word = "in the shed.", field = () => document.querySelector(".list input"); let at = 0;
            const types = () => { field().value = word.slice(0, ++at); field().dispatchEvent(new Event("input", {bubbles: true}));
              if (at < word.length) setTimeout(types, 200); };
            types(); }""")
    soon(page, lambda: len(reloads) == 1)
    page.locator(".reader").wait_for()
    assert page.locator(".list input").input_value() == "in the shed." and page.url.endswith("?with=in+the+shed."), page.url
    assert listed_rows(page) == ["Garden tools"] * 2
    ways = {"Writing style": "document.querySelector('#rail a[href=\"#/log\"]').click()", "Deploying the shop": "document.getElementById('q').focus(); location.hash = '#/log'"}
    page.locator(".list input").fill("")
    for name, leaves in ways.items():
        page.evaluate("""([name, leaves]) => { [...document.querySelectorAll(".list .one")].find(el => el.innerText.includes(name)).click(); new Function(leaves)(); }""", [name, leaves])
        page.locator("#log").wait_for()
        page.go_back()
        soon(page, lambda name=name: page.locator(".reader").count() == 1 and chosen(page) == name)
    shell.without_a_server(s)


def check_the_word_narrows_what_is_new_and_all_memories(site: Callable[..., Site]) -> None:
    """Prd 2 and the table "States": a decision by its whole line. What was
    chosen stays in the reader without a row."""
    s, page = in_halves(site)
    only = page.get_by_label("Show only memories with this text")
    for word, rows, heads in (("DIFFERENT THINGS", [MENU], 1), ("(user)", [MENU], 1), ("slow at 3", ["Step 3 is done by hand."], 1), ("a second machine", [f"Step {n} is done by hand." for n in (0, 5, 1, 6, 2, 3, 4)], 1),
                              ("shed", ["Garden tools"] * 2, 2), ("oven", ["Deploying the shop", "Writing style"] * 2, 3)):
        only.fill(word)
        assert sorted(listed_rows(page)) == sorted(rows), (word, listed_rows(page))
        assert page.locator(".list .head h2").count() == heads and chosen(page) == MENU, word
        assert len(marked(page)) == (MENU in rows)
    only.fill("nothing holds this")
    page.locator(".list").get_by_text("No memory holds this text.").wait_for()
    assert listed_rows(page) == [] and chosen(page) == MENU and page.get_by_role("button", name="Next").count() == 1
    only.fill("shed")
    page.get_by_role("button", name="Next").click()
    assert chosen(page) == "Garden tools", "Next goes to what the word leaves"


def check_back_to_an_open_memory_shows_it(site: Callable[..., Site]) -> None:
    """Eval 7, in the wide and in the narrow form."""
    s, page = in_halves(site)
    chooses(page, "Garden tools")
    assert len(named(page)) == 32
    go(page, f"#/note/{OVEN}")
    title(page, "Oven")
    page.go_back()
    soon(page, lambda: page.locator(".reader").count() == 1 and chosen(page) == "Garden tools")
    assert marked(page) == ["Garden tools"]
    go(page, "#/log")
    shell.with_room(page, 900)
    page.go_back()
    tools = memory(page, "Garden tools")
    tools.get_by_text("In the shed.").wait_for()
    assert tools.evaluate("el => el.open")
    at = tools.get_attribute("id").removeprefix("memory-")
    page.close()
    for room in (900, 1380):
        page = s.beside(SHOP, at="#/log")
        shell.with_room(page, room)
        go(page, f"#/memories?open={at}")
        page.get_by_text("In the shed.").wait_for()
        [box] = boxes(page, f"#memory-{at}" if room == 900 else ".list [aria-current]")
        assert box and 0 <= box["y"] < 900, (room, box)
        for name, shows in (("tidy", "NOTHING TO TIDY"), ("trash", "DELETED IN THE LAST 30 DAYS")):
            if name == "trash":
                (page.locator(".reader") if room == 1380 else tools_of(page)).get_by_role("button", name="Delete").click()
                (page.locator(".reader") if room == 1380 else tools_of(page)).get_by_role("button", name="Delete", exact=True).click()
                toast(page, "Deleted.").get_by_role("button", name="Undo")
            go(page, "#/log")
            go(page, f"#/memories?open={name}")
            if room == 1380:
                soon(page, lambda shows=shows: chosen(page).upper() == shows)
            else:
                soon(page, lambda name=name: page.locator("details[open] > summary[data-k='fold trash'], details[open] > summary[data-k='fold to tidy']").count() >= 1)
            go(page, f"#/memories?open={at}")
        toast(page, "Deleted.").get_by_role("button", name="Undo").click()
        page.get_by_text("It is back.").wait_for()
        page.close()


def tools_of(page: Page) -> Locator:
    return memory(page, "Garden tools")


def check_what_goes_gives_its_place_to_the_row_after_it(site: Callable[..., Site]) -> None:
    """Eval 8: a file that goes, a line that goes from its note, one deleted
    here and brought back, and the last row, whose neighbour is above."""
    s, page = in_halves(site)
    folder = s.vault.parent / OWN_FOLDER
    ui_world.write(folder, "zinnias.md", "---\nname: Zinnias\n---\n\nIn May.\n")
    os.utime(folder / "zinnias.md", ((ui_world.NOW - dt.timedelta(days=20)).timestamp(),) * 2)
    row(page, "Zinnias").wait_for(timeout=WITHIN)
    page.locator(".list [aria-current]").focus()
    chooses(page, KEY)
    assert named(page).startswith("decision-")
    note = s.vault / SIDE
    note.write_text(note.read_text(encoding="utf-8").replace(f"- 2026-03-10: {KEY}\n", ""), encoding="utf-8", newline="\n")
    soon(page, lambda: chosen(page) == "prices in one table.")
    assert marked(page) == ["prices in one table."] and KEY not in page.evaluate(HELD) and named(page) == "", page.url
    assert page.evaluate("document.activeElement.querySelector('.title')?.innerText") == "prices in one table.", focused(page)
    rows = listed_rows(page)
    chooses(page, "Zinnias")
    after = rows[rows.index("Zinnias") + 1] if rows.index("Zinnias") + 1 < len(rows) else rows[rows.index("Zinnias") - 1]
    (folder / "zinnias.md").unlink()
    soon(page, lambda: chosen(page) != "Zinnias")
    assert chosen(page) == after and "Zinnias" not in page.evaluate(HELD), (chosen(page), after)
    page.locator("#rail").get_by_role("link", name="Log").focus()
    above, last = listed_rows(page)[-2:]
    chooses(page, last)
    page.locator(".reader").get_by_role("button", name="Delete").click()
    page.locator(".reader").get_by_role("button", name="Delete", exact=True).click()
    undo = toast(page, "Deleted.").get_by_role("button", name="Undo")
    page.locator(".list [data-k='row trash']").wait_for()
    assert chosen(page) == above and marked(page) == [above], chosen(page)
    undo.click()
    page.get_by_text("It is back.").wait_for()
    soon(page, lambda: chosen(page) == last)
    assert marked(page) == [last] and page.locator(".list [data-k='row trash']").count() == 0


def check_what_an_account_loses_leaves_the_reader_with_the_list(site: Callable[..., Site]) -> None:
    """Eval 8: in the drawing in which it leaves the list, though a person
    types and has chosen its words, and nothing of it is left on the page."""
    from ui_checks.quiet import narrows
    s = site(lately(13), page_world)
    page = s.beside("thread-bakery", "acme")
    page.set_default_timeout(8_000)
    shell.with_room(page, 1380)
    go(page, "#/memories")
    page.locator(".reader").wait_for()
    chooses(page, MENU)
    page.locator(".list input").press_sequentially("e")
    seen: list[tuple[bool, bool]] = []
    page.expose_function("shown", lambda *where: seen.append(where))
    page.evaluate("""() => { const has = where => document.querySelector(where)?.innerText.includes('menu is written') ?? false;
        new MutationObserver(() => window.shown(has('.list'), has('.reader'))).observe(document.getElementById('app'), {childList: true, subtree: true}); }""")
    narrows(s.vault)
    began = time.monotonic()
    soon(page, lambda: "menu is written" not in page.evaluate(HELD))
    took = time.monotonic() - began
    assert took < WITHIN / 1000, took
    assert seen and (False, True) not in seen and (True, False) not in seen, seen
    print(f"  gone after {took:.1f} s")


def check_no_word_of_a_lost_decision_stays_on_an_accounts_page(site: Callable[..., Site]) -> None:
    """Eval 8, also where no next one is told in its place: when nothing at all is left, when the window got narrow after it was
    chosen, and when the word in the field leaves no row. The whole document, what stands in fields, the tab's storage and its title are searched."""
    from ui_checks.quiet import narrows
    title_of_it, words, stays = "Quinces simmer overnight.", ("quinces", "simmer", "overnight"), {}
    for way in ("nothing is left", "the narrow form", "the word leaves no row"):
        def change(vault: Path, way: str = way) -> None:
            lately(13, f"- 2026-03-10: {title_of_it} Why: they soften.\n")(vault)
            if way == "nothing is left":
                (vault.parent / "home/.claude-acme/projects/-code-shop/memory/deploy.md").unlink()
        s = site(change, page_world)
        page = s.beside("thread-bakery", "acme")
        page.set_default_timeout(8_000)
        shell.with_room(page, 1380)
        go(page, "#/memories")
        page.locator(".reader").wait_for()
        chooses(page, title_of_it)
        assert page.locator("#said").inner_text() == title_of_it
        if way == "the narrow form":
            shell.with_room(page, 900)
            memory(page, "Deploying the shop").locator("summary").click()
        elif way == "the word leaves no row":
            page.locator(".list input").fill("soften")
            soon(page, lambda: listed_rows(page) == [title_of_it])
        page.evaluate("window.isTheSame = true")
        narrows(s.vault)
        began = time.monotonic()
        soon(page, lambda: "quinces" not in page.locator("#app").inner_text().lower())
        left = page.evaluate(HELD).lower()
        took, said = time.monotonic() - began, page.locator("#said").text_content()
        assert page.evaluate("window.isTheSame") is True, "it is gone by the drawing, and not because the page was loaded anew"
        assert took < WITHIN / 1000, (way, took)
        print(f"  {way}: gone after {took:.1f} s, the status says {said!r}")
        if any(word in left for word in words):
            stays[way] = said
        s.close()
    assert not stays, stays


def check_a_text_being_changed_outlives_another_choice(site: Callable[..., Site]) -> None:
    """Prd 8: another choice, a word that doesn't fit, another version, over
    the 1100 px and back, and its memory going."""
    s, page = in_halves(site)
    folder = s.vault.parent / OWN_FOLDER
    chooses(page, "Garden tools")
    page.locator(".reader").get_by_role("button", name="Edit").click()
    text = page.get_by_label("The text of Garden tools")
    text.fill("In my words")
    chooses(page, MENU)
    assert text.count() == 0 and "BEING CHANGED" in row(page, "Garden tools").first.inner_text().upper()
    reloads = shell.loads(page)
    s.kill()
    s.start("99.0.0")
    come_back(page)
    shell.bar(page, shell.UPDATED).wait_for(timeout=7_000)
    page.wait_for_timeout(1_200)
    assert not reloads and chosen(page) == MENU
    only = page.get_by_label("Show only memories with this text")
    only.fill("different things")
    assert sorted(listed_rows(page)) == sorted([MENU, "Garden tools", "Garden tools"])
    only.fill("")
    shell.with_room(page, 900)
    text.wait_for()
    shell.with_room(page, 1380)
    page.locator(".reader").wait_for()
    assert chosen(page) == MENU and text.count() == 0
    chooses(page, "Garden tools")
    assert text.input_value() == "In my words"
    text.press("End")
    text.press("ArrowLeft")
    before = caret(page)
    for room in (900, 1380):
        shell.with_room(page, room)
        page.locator(".memory" if room == 900 else ".reader").first.wait_for()
        assert caret(page) == before and text.count() == 1, (room, caret(page))
    chooses(page, MENU)
    (folder / "tools.md").unlink()
    page.locator(".reader .gone").wait_for()
    assert chosen(page) == MENU and text.input_value() == "In my words" and row(page, "Garden tools").count() == 0
    form, below = boxes(page, ".reader .gone", ".reader #chosen")
    assert form and below and form["y"] + form["height"] <= below["y"], "it stands above what is chosen"
    page.locator(".reader .gone").get_by_role("button", name="Close").click()
    soon(page, lambda: len(reloads) == 1)
    shell.without_a_server(s)


def check_a_text_typed_as_its_memory_goes_keeps_the_caret(site: Callable[..., Site]) -> None:
    s, page = in_halves(site)
    chooses(page, "Garden tools")
    page.locator(".reader").get_by_role("button", name="Edit").click()
    page.keyboard.type("Mine. ")
    before, tools = caret(page), s.vault.parent / OWN_FOLDER / "tools.md"
    was = tools.read_text(encoding="utf-8")
    tools.unlink()
    page.locator(".reader .gone").wait_for()
    assert caret(page) == before and chosen(page) != "Garden tools", caret(page)
    page.keyboard.type("More. ")
    ui_world.write(tools.parent, tools.name, was)
    page.locator("#rail").get_by_role("link", name="Log").focus()
    soon(page, lambda: page.locator(".reader .gone").count() == 0)
    assert chosen(page) == "Garden tools" and "Mine. More. " in page.locator(".reader textarea").input_value(), "it is back under its text"


def check_the_wide_forms_states(site: Callable[..., Site], shots: Path) -> None:
    """Eval 9: each row of the ticket's table."""
    s = site(lately(13), page_world)
    page = s.beside(SHOP, at="#/log")
    page.set_default_timeout(8_000)
    shell.with_room(page, 1380)
    held: list[Route] = []
    page.route("**/api/memories", held.append)
    go_without_waiting(page, "#/memories")
    page.locator("#app").get_by_text("Loading", exact=True).wait_for()
    soon(page, lambda: bool(held))
    assert page.locator(".list, .reader").count() == 0
    held[0].fulfill(status=500, json={"error": "The disk is gone."})
    page.get_by_text("The memories couldn't be loaded.").wait_for()
    assert page.locator(".list, .reader").count() == 0
    page.unroute_all(behavior="ignoreErrors")
    page.get_by_role("button", name="Try again").click()
    page.locator(".reader").wait_for()
    chooses(page, "Garden tools")
    fails = {"now": True}
    page.route("**/api/memories", lambda route: route.fulfill(status=500, json={"error": "The disk is gone."}) if fails["now"] else route.fallback())
    poll(page)
    over_both(page, "Not up to date: The disk is gone.")
    assert chosen(page) == "Garden tools"
    fails["now"] = False
    page.unroute_all(behavior="ignoreErrors")
    told: dict[str, Callable[[dict], object]] = {"now": lambda said: said.update(left_out=True, problems=[{"message": "One project's note is held."}])}
    answers(page, "/api/memories", lambda said: told["now"](said))
    poll(page)
    over_both(page, "Not every memory is listed: one can't be read now.")
    over_both(page, "Some memories' projects couldn't be found.")
    told["now"] = lambda said: said["new"].update(state="error", message="The note interface can't be read.", items=[], total=0)
    poll(page)
    over_both(page, "This part couldn't be read.")
    assert page.locator("#new").count() == 0 and chosen(page) == "Garden tools"
    told["now"] = lambda said: said.update(new={"items": [], "total": 0, "days": 7})
    poll(page)
    page.locator("#new").wait_for(state="detached")
    go(page, "#/log")
    go(page, "#/memories")
    soon(page, lambda: page.locator(".reader").count() == 1 and chosen(page) == "The rolls")
    told["now"] = lambda said: said.update(memories=[], trash=[], new={"items": [], "total": 0, "days": 7})
    poll(page)
    page.get_by_text("Nothing yet. What agents note down for later shows here.").wait_for()
    assert page.locator(".list, .reader").count() == 0
    told["now"] = lambda said: said.update(memories=[], trash=[])
    poll(page)
    page.locator(".list").get_by_text("Nothing yet.").wait_for()
    assert listed_rows(page)[0] == MENU and chosen(page) == MENU
    told["now"] = lambda said: None
    for name in ("0" * 32, "decision-0123456789abcdef"):
        go(page, f"#/memories?open={name}")
        page.locator(".reader", has_text="This one isn't there any more.").wait_for()
        assert marked(page) == [] and page.get_by_role("button", name="Next").count() == 0 and named(page) == name
    page.screenshot(path=shots / "memories-wide-not-there.png")
    told["now"] = lambda said: said.update(left_out=True)
    go(page, f"#/memories?open={'1' * 32}")
    page.locator(".reader", has_text="It may still be there, but it can't be read now.").wait_for()
    s.trouble[:] = [text for text in s.trouble if "500" not in text]
    page.unroute_all(behavior="ignoreErrors")


def go_without_waiting(page: Page, at: str) -> None:
    page.evaluate("at => { location.hash = at; }", at)


def over_both(page: Page, words: str) -> None:
    """These words stand above both halves."""
    said = page.locator("#app > *", has_text=words).first
    said.wait_for()
    above, below = said.bounding_box(), page.locator(".memories").bounding_box()
    assert above and below and above["y"] + above["height"] <= below["y"], (words, above, below)


SAYS = """() => { window.told = []; const said = document.getElementById('said');
  new MutationObserver(() => { if (said.textContent) window.told.push(said.textContent); }).observe(said, {childList: true, characterData: true, subtree: true}); }"""


def check_a_choice_is_told_once(site: Callable[..., Site]) -> None:
    """Eval 10: by the title of what is chosen, for a click, a key and Next; news tells nothing."""
    s, page = in_halves(site)
    page.evaluate(SAYS)
    told = lambda: page.evaluate("window.told.splice(0)")  # noqa: E731
    row(page, KEY).click()
    assert told() == [KEY]
    page.keyboard.press("ArrowDown")
    assert told() == ["prices in one table."]
    page.get_by_role("button", name="Next").click()
    assert told() == ["Deploying the shop"]
    poll(page)
    up_to_date(page)
    assert told() == [] and page.locator(".list [aria-current]").count() == 1
    region = page.get_by_role("region", name="Deploying the shop")
    assert region.count() == 1 and region.get_by_role("heading", name="Deploying the shop").count() == 1
    assert page.locator(".list :is(h2, h3)").count() == page.locator(".list > :is(section, h2)").count(), "a group without a heading"


def check_memories_in_two_halves_look_right(site: Callable[..., Site], shots: Path) -> None:
    """Eval 10 and 11: axe in the wide form, with each kind chosen, and the pictures for the owner."""
    for scheme in ("light", "dark"):
        s = site(lambda vault: (untidy(vault), lately_as_drawn(vault)), page_world, color_scheme=scheme)
        page = s.beside(SHOP)
        page.set_default_timeout(8_000)
        shell.with_room(page, 1380)
        go(page, "#/memories")
        page.locator(".list [data-k='row tidy']", has_text="5").wait_for()
        for name, words in (("decision", None), ("memory", "Garden tools"), ("tidy", "To tidy"), ("edit", "Compost")):
            if words:
                page.locator("[data-row]", has_text=words).last.click()
            if name == "edit":
                page.locator(".reader").get_by_role("button", name="Edit").click()
            for room in (1380, 1616):
                shell.with_room(page, room)
                fits(page, f"{name} at {room}")
                page.screenshot(path=shots / f"memories-{name}-{scheme}-{room}.png")
            shell.with_room(page, 1100)
            fits(page, f"{name} at 1100")
            no_findings(page)
            shell.with_room(page, 1380)
        assert {use["at"] for use in red_uses(page) if ".memories" in use["at"] and "button.main" not in use["at"]} == set()
        s.close()


def lately_as_drawn(vault: Path) -> None:
    """33 new ones in all, as the ticket's drawing has them."""
    kinds = [(" (user)", "Tests run once a night, and before each release.", " Why: they took half of each change's hour. Beat: running them at every change."),
             ("", "The menu is written in one file.", " Why: two of them said different things. Beat: a file for each day."), ("", "One key for both machines.", ""),
             ("", "The till's list of prices is printed from the table that the website shows, once a week on Monday before the shop opens, and never by hand.", " Beat: a second list.")]
    lines = "".join(f"- 2026-03-0{9 - n // 5}{aside}: {what}{why}\n" for n in range(28) for aside, what, why in [kinds[n % 4]])
    ui_world.write(vault, SIDE, f"# Bakery decisions\n\n{lines}")


def check_one_memory_in_two_places_is_marked_where_it_was_pressed(site: Callable[..., Site]) -> None:
    s, page = in_halves(site)
    both = row(page, "Garden tools")
    assert both.count() == 2
    for n in (1, 0):
        both.nth(n).click()
        assert [one.get_attribute("aria-current") == "true" for one in both.all()] == [at == n for at in range(2)]
        assert chosen(page) == "Garden tools" and len(named(page)) == 32


def check_two_decisions_of_the_same_words_are_two_rows(site: Callable[..., Site]) -> None:
    """Edge cases: word for word the same on one day, "Why:" twice, one of 2,000 letters, a title of one word of 200."""
    long, word = "Flour is weighed and never measured by the cup. " * 42, "w" * 200
    more = f"- 2026-03-10: Ovens on at six.\n- 2026-03-10: Ovens on at six.\n- 2026-03-10: Twice. Why: once. Why: again.\n- 2026-03-10: {long.strip()}\n"
    s, page = in_halves(site, lately(17, more))
    ui_world.write(s.vault, "Memory/word.md", f"---\nname: {word}\n---\n\n{word}\n")
    twins = row(page, "Ovens on at six.")
    assert twins.count() == 2
    for n in range(2):
        twins.nth(n).click()
        assert [one.get_attribute("aria-current") == "true" for one in twins.all()] == [at == n for at in range(2)], n
    chooses(page, "Twice.")
    assert "Why once. Why: again." in squeeze(page.locator(".reader").inner_text())
    chooses(page, "Flour is weighed")
    assert chosen(page) == long.strip() and row(page, "Flour is weighed").evaluate("el => el.offsetHeight") < 80, "a row has two lines of title at most"
    row(page, word).first.wait_for()
    row(page, word).last.click()
    fits(page, "a word of 200 letters")
    assert page.locator(".reader").evaluate("el => el.scrollWidth <= el.clientWidth")


def check_a_long_memory_scrolls_beside_the_list(site: Callable[..., Site]) -> None:
    """A memory of 40 KB: it scrolls by itself, news leaves it where it is, the keyboard reaches its end, and the next one, as long, begins at its top."""
    s, page = in_halves(site)
    for name in ("The longest", "The long one"):
        ui_world.write(s.vault, f"Memory/{name.split()[-1]}.md", f"---\nname: {name}\n---\n\n" + "\n\n".join(f"Line {n} of what is known about the dough and how it rises." for n in range(650)))
        row(page, name).first.wait_for()
    row(page, "The long one").first.wait_for()
    chooses(page, "The long one")
    reader, top = page.locator(".reader"), lambda: page.locator(".reader").evaluate("el => el.scrollTop")
    assert reader.evaluate("el => el.scrollHeight > 5 * el.clientHeight") and reader.evaluate("el => el.offsetHeight") <= 900
    page.evaluate("import('/room.js').then(room => room.besideTo(3000))")
    soon(page, lambda: top() == 3000)
    ui_world.write(s.vault, "Memory/news.md", "---\nname: News\n---\n\nJust in.\n")
    row(page, "News").first.wait_for()
    assert top() == 3000 and chosen(page) == "The long one"
    page.keyboard.press("Tab")
    assert focused(page) == "reader"
    page.keyboard.press("End")
    soon(page, lambda: reader.evaluate("el => el.scrollTop + el.clientHeight >= el.scrollHeight - 2"))
    assert page.get_by_role("button", name="Next").is_visible()
    page.get_by_role("button", name="Next").click()
    assert chosen(page) == "The longest" and top() == 0, top()
    chooses(page, "The long one")
    page.evaluate("import('/room.js').then(room => room.besideTo(2000))")
    (s.vault / "Memory/one.md").unlink()
    soon(page, lambda: chosen(page) == "The longest")
    assert top() == 0, "what came in its place begins in the middle"


def check_the_reader_stays_in_sight_beside_a_long_list(site: Callable[..., Site]) -> None:
    """Also under the strip of another machine's page, and above an install's window."""
    long = "---\nname: The long one\n---\n\n" + "\n\n".join(f"Line {n} of what is known about the dough." for n in range(200))
    here = Installed(site(lambda vault: (lately(200)(vault), ui_world.write(vault, "Memory/long.md", long)), page_world), by_steps)
    page = here.s.beside(SHOP)
    shell.with_room(page, 1380)
    for host, has_window in ((None, False), (None, True), ("my-laptop", True), ("my-laptop", False)):
        if host and has_window:
            answers(page, "/api/look", lambda look: look.update(elsewhere={"host": host, "visitor": "desk-pc"}))
            page.reload()
        elif has_window:
            go(page, "#/")
            pressed(page)
        elif host:
            page.locator("#steps").get_by_role("button", name="Hide").click()
        page.locator("#steps").wait_for(state="visible" if has_window else "hidden")
        go(page, "#/memories")
        page.locator(".reader").wait_for()
        chooses(page, "The long one")
        everything = page.get_by_role("button", name="All 200", exact=True)
        if everything.count():
            everything.click()
        for to in (600, 6_000, 1_000_000):
            page.evaluate("to => scrollTo(0, to)", to)
            page.wait_for_timeout(150)
            box, strip, window = boxes(page, ".reader", "#away", "#steps")
            above, foot = strip["height"] if strip else 0, window["y"] if window else 900
            assert box and (above > 20) is bool(host) and above <= box["y"] <= above + 40, (host, to, box, strip)
            assert (foot < 700) is has_window and foot - 40 <= box["y"] + box["height"] <= foot, (host, to, box, window)
    page.unroute_all(behavior="ignoreErrors")


def check_what_is_to_tidy_is_done_in_the_reader(site: Callable[..., Site]) -> None:
    """All that stands under the fold, with a text of a group that goes on when the group goes."""
    s, page = in_halves(site, untidy)
    page.locator(".list [data-k='row tidy']", has_text="5").click()
    reader = page.locator(".reader")
    assert reader.locator(".candidate").count() == 8 and reader.get_by_text(OLD, exact=True).count() == 1 and reader.get_by_text(UNSEEN, exact=True).count() == 1
    assert named(page) == "tidy"
    shell.with_room(page, 1100)
    first, second = boxes(page, ".reader .candidate", ".reader .candidate + .candidate")
    assert first and second and first["y"] == second["y"] and first["x"] + first["width"] < second["x"], "a group stands side by side"
    candidate(page, "Seed list").get_by_role("button", name="Keep").click()
    page.locator(".list [data-k='row tidy']", has_text="4").wait_for()
    reader.get_by_text("1 kept").wait_for()
    candidate(page, "Frost in april").get_by_role("button", name="Edit").click()
    text = page.get_by_label("The text of frost_in_april")
    text.fill("In my words")
    assert "BEING CHANGED" in row(page, "Frost in april").last.inner_text().upper()
    (s.vault / "Memory/frost.md").unlink()
    soon(page, lambda: chosen(page) == "Frost in april")
    assert text.count() == 1 and text.input_value() == "In my words" and focused(page).startswith("text memory ")
    page.locator(".reader").get_by_role("button", name="Cancel").click()
    page.locator(".list [data-k='row tidy']").click()
    reader.get_by_role("button", name="Bring back").click()
    reader.get_by_text("1 kept").wait_for(state="detached")
    chooses(page, "Compost")
    reader.get_by_role("button", name="Delete").click()
    assert reader.get_by_text("Delete this memory?").count() == 1
    reader.get_by_role("button", name="Keep it").click()
    assert focused(page).startswith("delete ")
    reader.get_by_role("button", name="Delete").click()
    reader.get_by_role("button", name="Delete", exact=True).click()
    page.locator(".list [data-k='row trash']", has_text="1").click()
    reader.get_by_role("button", name="Undo").click()
    page.get_by_text("It is back.").wait_for()
    page.locator(".list [data-k='row trash']").wait_for(state="detached")
    assert page.locator(".reader #chosen").count() == 1 and "Compost" in listed_rows(page)


def check_a_text_under_to_tidy_whose_memory_goes_stands_over_it(site: Callable[..., Site]) -> None:
    """What was chosen is To tidy, and that is still there."""
    s, page = in_halves(site, untidy)
    page.locator(".list [data-k='row tidy']").click()
    candidate(page, "Frost in april").get_by_role("button", name="Edit").click()
    text = page.get_by_label("The text of frost_in_april")
    text.fill("In my words")
    (s.vault.parent / OWN_FOLDER / "frost_in_april.md").unlink()
    page.locator(".reader").get_by_text("This is gone. Your text is still here to copy.").wait_for()
    assert chosen(page) == "To tidy" and marked(page) == ["TO TIDY"] and named(page) == "tidy", (chosen(page), marked(page))
    assert text.count() == 1 and text.input_value() == "In my words" and focused(page).startswith("text memory ")
    assert page.locator(".reader .candidate", has_text="Watering").count() == 3


def check_a_fold_whose_memory_is_gone_isnt_what_is_chosen(site: Callable[..., Site]) -> None:
    """Over the 1100 px after it went: another fold that is open, else what the view chooses by itself. What was deleted and is back has a fold too."""
    s, page = in_halves(site)

    def wide() -> None:
        shell.with_room(page, 1380)
        page.locator(".reader").wait_for()

    shell.with_room(page, 1000)
    memory(page, "Garden tools").locator("summary").click()
    memory(page, "Writing style").locator("summary").click()
    (s.vault / "Memory/style.md").unlink()
    memory(page, "Writing style").wait_for(state="detached")
    wide()
    assert chosen(page) == "Garden tools" and marked(page) == ["Garden tools"], (chosen(page), marked(page))
    shell.with_room(page, 1000)
    memory(page, "Garden tools").get_by_role("button", name="Edit").click()
    text = page.get_by_label("The text of Garden tools")
    text.fill("In my words")
    (s.vault.parent / OWN_FOLDER / "tools.md").unlink()
    page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
    wide()
    assert "isn't there" not in chosen(page) and len(marked(page)) == 1 and text.input_value() == "In my words", (chosen(page), marked(page))


def check_a_work_accounts_reader_says_what_it_may_do(site: Callable[..., Site]) -> None:
    s = site(lately(13), page_world)
    page = s.beside("thread-bakery", "acme")
    page.set_default_timeout(8_000)
    shell.with_room(page, 1380)
    answers(page, "/api/memories", lambda said: [one.update(writable=False) for one in said["memories"]])
    go(page, "#/memories")
    page.locator(".reader").wait_for()
    chooses(page, "Deploying the shop")
    assert squeeze(page.locator(".reader").inner_text()).endswith("Only the personal account can change this one. Next")
    page.unroute_all(behavior="ignoreErrors")


def check_an_old_servers_decision_is_shown_whole(site: Callable[..., Site]) -> None:
    """A page that is newer than its server: the whole line is the title, and no address names it."""
    s = site(lately(13), page_world)
    page = s.beside(SHOP)
    shell.with_room(page, 1380)
    whole = "The menu is written in one file. Why: two of them said different things. Beat: a file for each day."

    def old(said: dict) -> None:
        for item in said["new"]["items"]:
            if item["kind"] == "decision":
                item["title"] = whole if item["title"] == MENU else item["title"]
                for key in ("aside", "why", "beat"):
                    item.pop(key)
                item["id"] = None

    answers(page, "/api/memories", old)
    go(page, "#/memories")
    page.locator(".reader").wait_for()
    row(page, "The menu").click()
    assert chosen(page) == whole and named(page) == "" and page.locator(".reader h3").count() == 0
    row(page, KEY).click()
    assert chosen(page) == KEY and marked(page) == [KEY]
    page.unroute_all(behavior="ignoreErrors")
