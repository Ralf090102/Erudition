"""The other views' checks: the note reader, search and memories.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from ui_check import *  # noqa: F403


def check_every_view_looks_right(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s = site(shop, page_world, color_scheme=scheme)
        page = s.beside(SHOP)
        page.locator(".setup").wait_for()

        def shoot(name: str, page: Page = page, scheme: str = scheme) -> None:
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(50)
                fits(page, name)
                page.screenshot(path=shots / f"{name}-{scheme}-{width}.png", full_page=True)
            no_findings(page)

        assert not page.get_by_text("A second oven").is_visible(), "Someday stands open"
        shoot("thread")
        page.get_by_role("button", name="Show what fills it").click()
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
        page.get_by_text("See all").wait_for()
        page.locator("#threads a").first.wait_for()
        shoot("home-threads")
        go(page, "#/note/Nope.md")
        shoot("note-gone")
        shoot("thread-unknown", s.beside("thread-nobody"))
        theirs = s.beside("thread-bakery", "acme")
        theirs.locator(".setup").wait_for()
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
    assert page.locator("#linked a").all_inner_texts() == ["Bakery"]
    page.evaluate("scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(100)
    top = page.evaluate("scrollY")
    page.locator(".text a", has_text="Bakery").last.click()
    title(page, "Bakery")
    assert page.evaluate("scrollY") == 0 and top > 500
    page.get_by_role("button", name="Back", exact=True).click()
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
    page.locator(".hit").first.wait_for()
    assert page.url.endswith("#/search/oven") and page.evaluate("document.activeElement.id") == "q"
    names = page.locator(".hit a").all_inner_texts()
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
    title(page, "Oven")
    page.get_by_role("button", name="Back to the search").click()
    page.get_by_role("link", name="Deploying the shop").click()
    title(page, "What agents remember")
    page.get_by_text("Push to main, then wait for the oven page.").wait_for()
    go(page, "#/search/frost")
    page.get_by_role("link", name="10 Mar").click()
    title(page, "2026-03-10")
    theirs = s.beside("thread-bakery", "acme", at="#/search/form")
    theirs.locator(".hit", has_text="10 Mar").first.wait_for()
    assert theirs.get_by_role("link", name="10 Mar").count() == 0, "a day the account can't open is a link"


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
    assert page.locator(".card h2").all_inner_texts()[0] == "In your notes"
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
    come_back(theirs)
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


def check_typed_text_outlives_its_memory(site: Callable[..., Site]) -> None:
    s, page = working(site, at="#/memories")
    tools = s.vault.parent / "home/.claude/projects/-code-garden/memory/tools.md"
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()
    page.locator("textarea").fill("In my words")
    tools.unlink()
    page.get_by_role("button", name="Save").click()
    page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
    assert page.locator("textarea").input_value() == "In my words" and memory(page, "Garden tools").count() == 0
    s.trouble[:] = [text for text in s.trouble if "404" not in text]


def handled(page: Page) -> None:
    """Until the page has read every answer it asked for (`ANSWERS_HANDLED`).
    Polled from here: the page's CSP refuses the string `wait_for_function`
    evaluates once an init script is in place."""
    for _ in range(600):
        if page.evaluate("window.asking") == 0:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"{page.evaluate('window.asking')} answers never read")


def check_an_unchanged_answer_draws_nothing(site: Callable[..., Site]) -> None:
    """Waits for the page to have handled every answer it asked for, not for
    a fixed time: under load a view's first answers came after 500 ms and
    were counted as a redraw. The count starts before the page asks
    anything, so a slow first answer (the thread's split) is waited for too."""
    s, page = working(site, at="#/memories", counted=True)
    count = "window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})"
    page.evaluate(count)
    for at, path in (("", "memories"), (f"#/note/{OVEN}", "note"), (f"#/note/{BAKERY}", "objectives")):
        if at:
            with page.expect_response(f"**/api/{path}"):
                go(page, at)
        handled(page)
        page.evaluate("window.drawn = 0")
        with page.expect_response(f"**/api/{path}"):
            come_back(page)
        handled(page)
        assert page.evaluate("drawn") == 0, path


def check_a_result_stays_open_after_typing(site: Callable[..., Site]) -> None:
    s, page = working(site, at="#/search/oven")
    page.evaluate("""() => {
        const box = document.querySelector("[data-k='only project']"), hit = document.querySelector(".hit a");
        box.value = "Bak";
        box.dispatchEvent(new Event("input"));
        hit.click();
    }""")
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
    def many(vault: Path) -> None:
        shop(vault)
        for i in range(12):
            (vault / f"01-Projects/Bakery/p{i}.png").write_bytes(picture(60, 10 + i))
        ui_world.write(vault, OVEN, "# Oven\n\n" + "".join(f"![[p{i}.png]]\n\n" for i in range(12)))

    s = site(many, page_world)
    page = s.beside(SHOP)
    page.evaluate("window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})")
    go(page, f"#/note/{OVEN}")
    page.locator(".text img").nth(11).wait_for()
    assert page.evaluate("drawn") <= 3, page.evaluate("drawn")


def check_the_health_page_leaves_homes_fold_as_it_was(site: Callable[..., Site]) -> None:
    """The `health` route shows the report open; Home's Health fold, closed
    before the visit, is still closed after it."""
    s = site(normal)
    fold = "document.querySelector('#health details')?.open"
    assert s.page.evaluate(fold) is False
    go(s.page, "#/health")
    s.page.locator("#health details[open]").wait_for()
    go(s.page, "#/")
    s.page.locator("#health summary").wait_for()
    assert s.page.evaluate(fold) is False, "Home's Health fold opened"
