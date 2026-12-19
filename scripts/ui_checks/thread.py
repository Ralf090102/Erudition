"""The thread page's checks: how full it is, what fills it, the set-up's switches, compacting, objectives and the story.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from ui_check import *  # noqa: F403


def check_the_bar_shows_its_parts_while_closed(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    for scheme in ("light", "dark"):
        page = s.beside(SHOP)
        page.emulate_media(color_scheme=scheme)
        page.locator(".part.setup").wait_for()
        assert page.locator("#fills").count() == 0 and page.get_by_text("53% full, compacted once", exact=True).count() == 1
        drawn = page.evaluate("""[...document.querySelectorAll('.part')].map(part => [part, part.getBoundingClientRect()])
            .map(([part, box]) => [part.className.split(' ')[1], getComputedStyle(part).backgroundColor, box.left, box.right])""")
        assert [name for name, *_ in drawn] == ["setup", "conversation", "notes", "free"]
        assert all(after[2] - before[3] >= 1.9 for before, after in zip(drawn, drawn[1:], strict=False)), drawn
        used = (drawn[2][3] - drawn[0][2]) / (drawn[-1][3] - drawn[0][2])
        assert abs(used - 88.5 / 167) < 0.02, f"{used:.0%} of the bar is filled"
        surface = luminance(page.evaluate("getComputedStyle(document.querySelector('.context')).backgroundColor"))
        lights = [luminance(color) for name, color, *_ in drawn if name != "free"]
        assert all(contrast(light, surface) >= 3 for light in lights), lights
        assert all(contrast(a, b) >= 1.25 for i, a in enumerate(lights) for b in lights[i + 1:]), f"{scheme}: equally light {lights}"
    page.get_by_role("button", name="Show what fills it").click()
    said = squeeze(page.locator("#fills").inner_text())
    for words in ("Conversation", "Set-up: tools, skills, CLAUDE.md", "Vault notes, estimated", "Free 47%",
                  "Compacts at about 167k tokens. The model can hold 200k.", "How it grew", "compacted 08:10"):
        assert words in said, f"{words!r} is not in {said}"
    page.get_by_role("button", name="Hide what fills it").click()
    assert page.locator("#fills").count() == 0


def check_fullness_in_words(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    now: dict = {}
    page = s.beside(SHOP)
    page.locator(".part.setup").wait_for()
    answers(page, "/api/split", lambda said: said.update(split=None))
    answers(page, "/api/thread", lambda said: said["context"].update(now))
    for change, words in (
        ({"tokens": 150_000, "share": 0.8982, "compactions": 2, "split": None}, "90% full, compacts soon, compacted twice"),
        ({"tokens": 182_000, "share": None, "limit": None, "window": None, "compactions": 0, "split": None}, "182k tokens"),
        ({"tokens": 182_000, "share": 0.4946, "limit": 368_000, "window": 1_000_000, "compactions": 3, "split": None}, "49% full, compacted 3 times"),
    ):
        now.clear()
        now.update(change)
        page.get_by_text(words, exact=True).wait_for(timeout=8_000)
        assert page.locator(".part.used").count() == 1 and page.locator(".part.setup").count() == 0
    page.get_by_role("button", name="Show what fills it").click()
    assert "Compacts at about 368k tokens. The model can hold 1M." in page.locator("#fills").inner_text()


def check_the_thread_refreshes_only_on_a_change(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".part.setup").wait_for()
    page.wait_for_timeout(6_000)
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url.rpartition("/")[2]))
    page.evaluate("window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})")
    page.wait_for_timeout(11_000)
    assert page.evaluate("drawn") == 0 and asked.count("thread") >= 2 and "split" not in asked, (page.evaluate("drawn"), asked)
    log = talk(s.vault)
    log.tool("mcp__my-notes__write_note", {"path": "01-Projects/Bakery/Prices.md", "content": "# Prices"}, "Written: 01-Projects/Bakery/Prices.md", 99_000)
    save(s.vault, log)
    page.get_by_text("Wrote Prices").wait_for(timeout=8_000)
    page.get_by_text("59% full").wait_for()
    page.wait_for_timeout(500)
    assert asked.count("split") == 1 and page.locator(".part.setup").count() == 1


def check_the_story(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".change").wait_for()
    rows = [squeeze(text) for text in page.locator("#story .story > li").all_inner_texts()]
    for row, words in zip(rows, ("Bakery Logged: Fixed the order form → Live", "Read Bakery", "Changed Oven", "Compacted From 100% to 14%",
                                 "Read 4 notes", "The thread started"), strict=True):
        assert row.split(" ", 1)[1].startswith(words), rows
    change = page.locator(".change")
    assert change.locator("ins").count() == 1 and "# Oven" not in change.inner_text(), "the lines that stayed the same are shown"
    change.get_by_role("button", name="Show all 2 changes").click()
    assert change.locator("ins").count() == 2
    page.locator("summary", has_text="Read 4 notes").click()
    assert page.locator("#story details a").all_inner_texts() == ["Beds", "Garden", "Oven", "Bakery"]
    many = [{"kind": "logged", "at": f"2026-03-{9 - i // 30:02}T10:{59 - i % 30}:00Z", "project": "Bakery", "what": f"Line {i}", "outcome": ""}
            for i in range(70)]
    answers(page, "/api/thread", lambda said: said.update(story={"events": many, "more": True}))
    page.get_by_text("Line 29").wait_for(timeout=8_000)
    assert page.locator("#story .story > li").count() == 30 and page.locator("#story h3").first.inner_text() == "Yesterday"
    page.get_by_role("button", name="Show more").click()
    page.get_by_role("button", name="Show more").click()
    assert page.locator("#story .story > li").count() == 70 and page.get_by_text("What happened before this isn't listed.").count() == 1


def check_a_thread_without_a_story_says_why(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside("thread-nobody")
    page.get_by_text("Erudition doesn't know what runs in this thread.").wait_for()
    assert page.locator("#needs").count() == 1, "the drafts are known all the same"
    threadpage.bind(s.vault, "thread-new", str(s.vault.parent / "home/.claude/projects/-code/44444444-2222-4333-8444-555555555555.jsonl"))
    new = s.beside("thread-new")
    new.get_by_text("This thread has just started.").wait_for()
    go(s.page, "#/thread")
    s.page.get_by_text("This tab was opened without a thread.").wait_for()
    answers(page, "/api/thread", lambda said: said.update(problems=[{"part": "story", "message": "disk full"}]))
    page.get_by_text("The story couldn't be read. disk full").wait_for(timeout=8_000)


def check_objectives_tick_and_undo(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".objective").first.wait_for()
    assert page.locator(".objective label:visible").all_inner_texts() == ["Holiday menu page", "Ask for prices", "Flour"]
    objective(page, "Holiday menu").get_by_role("checkbox").check()
    page.locator(".toast", has_text="Ticked.").wait_for()
    assert f"- [x] Holiday menu page ✅ {ui_world.NOW.date().isoformat()}" in note_of(s)
    page.get_by_role("button", name="Undo").click()
    soon(page, lambda: "- [ ] Holiday menu page\n" in note_of(s) and not objective(page, "Holiday menu").get_by_role("checkbox").is_checked())
    page.get_by_role("link", name="Open project").click()
    title(page, "Bakery")
    objective(page, "Order form").wait_for()
    assert page.locator(".objective label").all_inner_texts() == ["Order form", "Holiday menu page", "Ask for prices", "Flour", "Photos of the cakes", "A second oven"]
    assert page.get_by_role("heading", name="Objectives").count() == 1 and page.get_by_text("Holiday menu page").count() == 1
    objective(page, "Order form").get_by_role("checkbox").uncheck()
    page.get_by_text("Unticked.").wait_for()
    assert "- [ ] Order form\n" in note_of(s)


def check_objectives_are_added_reworded_and_moved(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Ask the baker")
    page.keyboard.press("Enter")
    objective(page, "Ask the baker").wait_for()
    assert note_of(s).index("Ask the baker") < note_of(s).index("### Later")
    objective(page, "Ask the baker").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type("Ask both bakers")
    page.keyboard.press("Enter")
    page.get_by_text("Reworded.").wait_for()
    objective(page, "Ask both bakers").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Move to Later").click()
    page.get_by_text("Moved to Later.").wait_for()
    assert note_of(s).index("Ask both bakers") > note_of(s).index("### Later")
    page.locator(".toast", has_text="Moved").get_by_role("button", name="Undo").click()
    soon(page, lambda: note_of(s).index("Ask both bakers") < note_of(s).index("### Later"))


def check_a_changed_objective_is_shown_not_overwritten(site: Callable[..., Site]) -> None:
    """The polling is held, so the page still shows the old line when the
    person acts on it."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".objective").first.wait_for()
    page.route("**/api/thread", lambda route: None)
    objective(page, "Holiday menu").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("End")
    page.keyboard.type(" soon")
    write_objectives(s.vault, "Holiday menu page", "Winter menu page")
    page.keyboard.press("Enter")
    page.get_by_text("This changed meanwhile.").wait_for()
    assert objective(page, "Winter menu page").count() == 1 and "soon" not in note_of(s)
    assert page.get_by_label("Objective", exact=True).input_value() == "Holiday menu page soon", "what was typed is lost"
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert "soon" not in note_of(s), "a second Enter wrote it over another line"
    page.get_by_role("button", name="Cancel").or_(page.get_by_role("button", name="Close")).click()
    write_objectives(s.vault, "Winter menu page", "Summer menu page")
    objective(page, "Winter menu page").get_by_role("checkbox").click()
    page.get_by_text("This changed meanwhile.").wait_for()
    assert not objective(page, "Summer menu page").get_by_role("checkbox").is_checked() and "- [ ] Summer menu page" in note_of(s)


def check_a_server_that_stops_mid_edit_loses_no_text(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Write this down")
    s.process.kill()
    s.process.wait(10)
    page.keyboard.press("Enter")
    page.get_by_text("Not saved: Erudition has stopped.").wait_for()
    assert page.get_by_label("New objective").input_value() == "Write this down"
    assert "Erudition has stopped. Ask the agent in this thread to open Erudition again." in page.locator("#gone").inner_text()
    s.trouble[:] = [text for text in s.trouble if not re.search("ERR_(CONNECTION|EMPTY)_", text)]


def check_a_reword_never_lands_on_another_objective(site: Callable[..., Site]) -> None:
    s, page = working(site)
    reword(page, "First", "First, in my words")
    write_objectives(s.vault, "- [ ] First\n", "")
    for _ in range(2):
        page.keyboard.press("Enter")
        page.get_by_text("This changed meanwhile.").wait_for()
        page.wait_for_timeout(300)
    assert "- [ ] Second\n- [ ] Third\n" in note_of(s) and "my words" not in note_of(s)
    assert page.get_by_label("Objective", exact=True).input_value() == "First, in my words"
    page.get_by_role("button", name="Add as a new objective").click()
    objective(page, "First, in my words").wait_for()
    assert "- [ ] Second\n- [ ] Third\n" in note_of(s) and "- [ ] First, in my words\n" in note_of(s) and page.locator(".edit").count() == 0


def check_an_open_reword_follows_its_objective(site: Callable[..., Site]) -> None:
    """A line above it, then a tick of it by the agent."""
    s, page = working(site)
    reword(page, "First", "First, in my words")
    page.get_by_role("button", name="Cancel").focus()
    drawn_after(page, lambda: write_objectives(s.vault, "- [ ] First\n", "- [ ] Zero\n- [x] First ✅ 2026-03-10\n"))
    assert objective(page, "Zero").locator("form").count() == 0
    assert page.locator(".objective", has=page.locator("form")).locator("label").inner_text() == "First"
    page.get_by_role("button", name="Save").click()
    page.get_by_text("Reworded.").wait_for()
    assert "- [ ] Zero\n- [x] First, in my words ✅ 2026-03-10\n- [ ] Second" in note_of(s)


def check_typed_text_outlives_its_draft(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.locator("#needs").get_by_role("button", name="Edit").nth(1).click()
    page.keyboard.press("End")
    page.keyboard.type(", in my words")
    typed = page.get_by_label("What happened").input_value()
    day = s.vault / MARCH_10
    fresh = "".join(f"- [[Bakery]] New draft {i} (auto:session) ^n{i}\n" for i in range(4))
    page.locator("#needs").get_by_role("button", name="Cancel").focus()
    drawn_after(page, lambda: day.write_text(day.read_text(encoding="utf-8").replace("## Log (pending)\n", f"## Log (pending)\n{fresh}"), encoding="utf-8"))
    assert page.locator("#needs .item").count() == 4 and page.get_by_role("button", name="Show all (6)").count() == 1
    assert page.get_by_label("What happened").input_value() == typed, "cut off by the drafts above it"
    interface = load_interface(s.vault, load_manifest(s.vault))
    drawn_after(page, lambda: pending.resolve_pending(s.vault, interface, ["d1", "d2"], today=ui_world.NOW.date()))
    page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
    assert page.get_by_label("What happened").input_value() == typed and page.get_by_role("button", name="Save and approve").count() == 0
    go(page, "#/")
    assert page.get_by_label("What happened").input_value() == typed
    page.locator("#needs").get_by_role("button", name="Close").click()
    assert page.locator(".edit").count() == 0


def check_a_save_leaves_newer_text_open(site: Callable[..., Site]) -> None:
    """Typed while the save was on its way, or in another editor."""
    s, page = working(site)
    held: list[Route] = []
    page.route("**/api/objectives", held.append)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("One")
    page.keyboard.press("Enter")
    page.keyboard.type(" and more")
    soon(page, lambda: bool(held))
    held[0].continue_()
    page.unroute("**/api/objectives")
    objective(page, "One").wait_for()
    assert page.get_by_label("New objective").input_value() == "One and more" and "- [ ] One\n" in note_of(s)
    page.get_by_role("button", name="Cancel").click()
    objective(page, "Second").get_by_role("checkbox").check()
    page.locator(".toast", has_text="Ticked.").wait_for()
    reword(page, "First", "First, in my words")
    page.locator(".toast", has_text="Ticked.").get_by_role("button", name="Undo").click()
    soon(page, lambda: "- [ ] Second\n" in note_of(s))
    page.wait_for_timeout(200)
    assert page.get_by_label("Objective", exact=True).input_value() == "First, in my words"
    page.get_by_role("button", name="Cancel").click()

    go(page, "#/memories")
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Edit").click()
    page.route("**/api/memories/change", held.append)
    head = "---\nname: Garden tools\ndescription: Where they are.\n---\n\n"
    page.locator("textarea").fill(f"{head}Saved words\n")
    page.get_by_role("button", name="Save").click()
    page.locator("textarea").fill(f"{head}Newer words\n")
    soon(page, lambda: len(held) == 2)
    held[1].continue_()
    page.unroute("**/api/memories/change")
    page.get_by_text("Saved.").wait_for()
    assert page.locator("textarea").input_value() == f"{head}Newer words\n"
    page.get_by_role("button", name="Save").click()
    page.locator(".edit").wait_for(state="detached")
    page.locator(".lines", has_text="Newer words").wait_for()


def check_several_editors_stay_open_and_escape_asks(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("A new one")
    reword(page, "First", "First, in my words")
    assert page.get_by_label("New objective").input_value() == "A new one"
    page.keyboard.press("Escape")
    assert page.get_by_text("Drop what you typed?").count() == 1 and focused(page).startswith("keep")
    page.keyboard.press("Enter")
    assert page.get_by_label("Objective", exact=True).input_value() == "First, in my words"
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Drop it").click()
    assert page.locator(".edit").count() == 1 and "First\n" in note_of(s)
    assert focused(page).startswith("menu") and focused(page).endswith("First")
    page.get_by_role("button", name="Change: First").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("Escape")
    assert page.locator(".edit").count() == 1, "an untouched text asks nothing"
    go(page, "#/memories")
    for at in (0, 1):
        page.locator(".memory summary").nth(at).click()
        page.locator(".memory").nth(at).get_by_role("button", name="Edit").click()
        page.locator("textarea").nth(at).fill(f"Mine {at}")
    assert [area.input_value() for area in page.locator("textarea").all()] == ["Mine 0", "Mine 1"]
    assert not s.trouble
    page.evaluate("setTimeout(() => location.reload())")
    soon(page, lambda: s.trouble == ["a dialog opened"])
    assert page.locator("textarea").first.input_value() == "Mine 0"
    s.trouble.clear()


def check_news_waits_for_the_person(site: Callable[..., Site]) -> None:
    """Selected text, a button held down, a field with its own undo and its
    caret, and a word an input method composes: all while the agent works."""
    s, page = working(site)
    log = agent(s, 89_000)
    page.get_by_text("53% full").wait_for()
    page.evaluate("getSelection().selectAllChildren(document.querySelector('.decided'))")
    chosen = page.evaluate("String(getSelection())")
    drawn_after(page, lambda: agent(s, 95_000, log=log))
    assert chosen and page.evaluate("String(getSelection())") == chosen
    page.evaluate("getSelection().removeAllRanges()")
    page.get_by_text("57% full").wait_for(timeout=1_000)

    box = page.get_by_role("button", name="Show what fills it").bounding_box()
    assert box
    page.mouse.move(box["x"] + 5, box["y"] + 5)
    page.mouse.down()
    drawn_after(page, lambda: agent(s, 100_000, log=log))
    page.mouse.up()
    page.locator("#fills").wait_for(timeout=1_000)
    page.get_by_text("60% full").wait_for(timeout=1_000)

    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("abc")
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.press("Backspace")
    drawn_after(page, lambda: agent(s, 107_000, log=log))
    page.keyboard.press("ControlOrMeta+z")
    field = page.get_by_label("New objective")
    assert field.input_value() == "abc", "the redraw took the field's own undo"
    page.keyboard.press("ControlOrMeta+a")
    ime = page.context.new_cdp_session(page)
    ime.send("Input.imeSetComposition", {"selectionStart": 3, "selectionEnd": 3, "text": "かなか"})
    drawn_after(page, lambda: agent(s, 115_000, log=log))
    page.evaluate("import('/state.js').then(state => state.draw())")
    ime.send("Input.insertText", {"text": "仮名か"})
    assert field.input_value() == "仮名か"
    page.get_by_role("button", name="Cancel").focus()
    page.get_by_text("69% full").wait_for(timeout=1_000)


def check_the_keyboard_keeps_its_place(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.locator(".objective input").first.focus()
    page.keyboard.press("Space")
    page.get_by_text("Ticked.").wait_for()
    page.wait_for_timeout(200)
    assert focused(page).startswith("objective") and "First" in focused(page)
    reword(page, "Second", "Second, better")
    page.keyboard.press("Enter")
    page.get_by_text("Reworded.").wait_for()
    page.wait_for_timeout(200)
    assert focused(page).startswith("menu") and focused(page).endswith("Second, better")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Move to Later").press("Enter")
    page.get_by_text("Moved to Later.").wait_for()
    page.wait_for_timeout(200)
    assert page.evaluate("document.activeElement.closest('.toast')?.textContent") == "Moved to Later.Undo"
    page.keyboard.press("Enter")
    soon(page, lambda: note_of(s).index("Second, better") < note_of(s).index("### Later"))
    page.wait_for_timeout(300)
    assert focused(page).startswith("menu") and focused(page).endswith("Second, better")

    many = [{"kind": "changed", "at": f"2026-03-09T10:{59 - i}:00Z", "path": f"N{i}.md", "created": False, "parts": []} for i in range(40)]
    answers(page, "/api/thread", lambda said: said.update(story={"events": many, "more": False}))
    more = page.get_by_role("button", name="Show more")
    page.get_by_text("N29").wait_for(timeout=8_000)
    more.press("Enter")
    assert more.count() == 0 and focused(page) == "note N29.md", "the next Tab doesn't lead to what was just shown"
    page.keyboard.press("Tab")
    assert focused(page) == "note N30.md"

    go(page, "#/memories")
    page.locator(".memory summary").first.click()
    page.get_by_role("button", name="Delete").press("Enter")
    page.get_by_role("button", name="Delete", exact=True).press("Enter")
    page.get_by_text("Deleted.").wait_for()
    page.wait_for_timeout(300)
    assert page.evaluate("document.activeElement.closest('.toast')?.textContent") == "Deleted.Undo"
    page.locator(".toast", has_text="Deleted.").wait_for(state="detached", timeout=8_000)
    assert focused(page) == "title", "the focus went with the message"


def check_two_equal_messages_are_two(site: Callable[..., Site]) -> None:
    s, page = working(site)
    for words in ("First", "Second"):
        objective(page, words).get_by_role("checkbox").click()
        soon(page, lambda words=words: f"- [x] {words}" in note_of(s))
    page.locator(".toast").nth(1).wait_for()
    page.locator(".toast button").nth(1).focus()
    page.evaluate("import('/state.js').then(state => state.draw())")
    page.wait_for_timeout(100)
    page.keyboard.press("Enter")
    soon(page, lambda: "- [ ] Second\n" in note_of(s))
    assert "- [x] First" in note_of(s)


def check_open_reads_stay_open_when_one_more_is_read(site: Callable[..., Site]) -> None:
    s, page = working(site)
    log = agent(s, 90_000, log=agent(s, 89_000, OVEN))
    page.locator("summary", has_text="Read 2 notes").click(timeout=8_000)
    agent(s, 91_000, "01-Projects/Garden/Garden.md", log)
    group = page.locator("summary", has_text="Read 3 notes")
    group.wait_for(timeout=8_000)
    assert group.evaluate("el => el.parentElement.open")


def check_the_parts_of_a_full_context_add_up(site: Callable[..., Site]) -> None:
    s, page = working(site)
    groups = {"setup": 40_000, "conversation": 320_000, "notes": 9_000}
    split = {"parts": [{"group": group, "name": group, "tokens": size} for group, size in groups.items()]}
    now = {"tokens": 370_000, "limit": 350_000, "share": 1, "window": 1_000_000, "split": split}
    answers(page, "/api/thread", lambda said: said["context"].update(now))
    page.get_by_role("button", name="Show what fills it").click()
    page.get_by_text("370k tokens in use.").wait_for(timeout=8_000)
    shares = [int(text) for text in re.findall(r"(\d+)%", page.locator(".legend").inner_text())]
    assert sum(shares) in (99, 100, 101) and shares[-1] == 0, shares
    now.update(limit=None, share=None, tokens=182_000)
    page.get_by_text("182k tokens in use.").wait_for(timeout=8_000)
    assert page.locator(".part.free").count() == 0 and "Free" not in page.locator(".legend").inner_text()


def check_the_legend_and_the_tree_share_one_base(site: Callable[..., Site]) -> None:
    """Set-up 40k of a thread that compacts at 160k is 25 % in both, not
    20 % of the model's 200k window in the tree."""
    s, page = working(site)
    split = {"tokens": 100_000, "window": 200_000, "parts": [
        {"group": "setup", "name": "System prompt", "tokens": 40_000,
         "items": [{"name": "the prompt", "tokens": 40_000, "source": "reported"}]},
        {"group": "conversation", "name": "Messages", "tokens": 60_000}]}
    now = {"tokens": 100_000, "limit": 160_000, "share": 0.625, "window": 200_000, "split": split, "messages": None, "top": []}
    answers(page, "/api/thread", lambda said: said["context"].update(now))
    page.get_by_role("button", name="Show what fills it").click()
    page.get_by_text("100k tokens in use.").wait_for(timeout=8_000)
    legend = [squeeze(text) for text in page.locator(".legend li").all_inner_texts()]
    tree = [squeeze(text) for text in page.locator("#fills .items > .tree > li > .line").all_inner_texts()]
    assert "Set-up: tools, skills, CLAUDE.md 25%" in legend and "Conversation 38%" in legend, legend
    assert tree == ["Messages 60k 38% reported", "System prompt 40k 25% reported"], tree


def check_what_fills_it_item_by_item(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s, page = filled_in(site, scheme)
        page.locator("#fills .tree").first.wait_for()
        assert page.locator(".chips li").count() == 10, page.locator(".chips").inner_text()
        assert page.locator(".chips li").first.inner_text().split("\n") == ["Not in the transcript", "\u224843k"]
        assert rows(page) == ["Messages", "Vault notes", "System prompt", "MCP tools", "Memory files", "Skills"], rows(page)
        fills = page.locator("#fills")
        line = squeeze(fills.locator(".items > .tree > li").first.inner_text())
        assert line == "Messages 46k 27% \u2248", line
        assert squeeze(fills.locator(".items > .tree > li").nth(2).inner_text()) == "System prompt 3k 2% reported"
        key = fills.locator(".key")
        assert key.inner_text() == "No mark: exact. reported: as the program reported it. \u2248: Erudition's estimate.", key.inner_text()
        opens(page, "MCP tools")
        assert rows(page, "#fills .items > .tree > li > .tree") == ["my-notes", "my__tracker", "weather"]
        opens(page, "my-notes")
        assert page.get_by_text("write_note", exact=True).is_visible()
        opens(page, "my-notes")
        assert page.get_by_text("write_note", exact=True).count() == 0, "my-notes didn't fold"
        opens(page, "my-notes")
        opens(page, "Messages")
        assert fills.locator(".said").inner_text() == "Beds.md read 9 times, \u22484k"
        assert rows(page, "#fills .items > .tree > li:first-child > .tree") == ["Not in the transcript", "Replies", "The rest (2)"]
        opens(page, "Replies")
        assert page.locator(".items").get_by_text("Reply \u00b7 append_log_line", exact=True).is_visible()
        opens(page, "Vault notes")
        assert page.locator(".items").get_by_text("01-Projects/Garden/Beds.md", exact=True).is_visible()
        unused = fills.locator(".unused")
        assert squeeze(unused.locator("h3").inner_text()) == "Loaded, never used since the last compaction"
        unused.get_by_role("button").first.wait_for()
        assert [squeeze(text) for text in unused.locator("li").all_inner_texts()] == [
            "my__tracker server 1k 1% reported", "weather server Turn off 480 <1% reported", "plan-trip skill Turn off 120 <1% reported", "tidy skill Turn off 60 <1% reported"], unused.locator("li").all_inner_texts()
        assert page.locator(".step").count() == 11 and page.locator(".step.big").count() == 1
        no_findings(page)
        shots_at(page, shots, f"fills-{scheme}")
        s.close()


def check_a_long_list_shows_eight_then_more(site: Callable[..., Site], shots: Path) -> None:
    """Twelve tool results over 0.5 % of the window and three under it."""
    def many(said: dict) -> None:
        tools = [{"name": "Read", "kind": "tool", "tokens": 5_000 - i * 200, "source": "estimate", "times": 1,
                  "target": f"src/a-rather-long-folder-name/module_{i}_with_a_long_name.py", "target_kind": "path"} for i in range(12)]
        small = [{"name": "Grep", "kind": "tool", "tokens": 100 + i, "source": "estimate", "times": 1} for i in range(3)]
        said["context"]["messages"]["items"] = tools + small + said["context"]["messages"]["items"]

    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/thread", many))
    opens(page, "Messages")
    opens(page, "Tool results")
    level = "#fills .items > .tree > li:first-child > .tree > li:first-child > .tree"
    assert len(rows(page, level)) == 9 and rows(page, level)[-1] == "The rest (4)", rows(page, level)
    more = page.get_by_role("button", name="4 more")
    assert more.is_visible()
    name = page.locator(f"{level} .name").first
    assert name.locator(".head").evaluate("el => el.scrollWidth > el.clientWidth") is False
    shots_at(page, shots, "fills-many", (400,))
    assert name.locator(".head").evaluate("el => el.scrollWidth > el.clientWidth"), "a long name isn't cut at 400 px"
    assert name.evaluate("el => el.querySelector('.tail').clientWidth > 3 * el.querySelector('.head').clientWidth"), "a long name's file name isn't first"
    assert name.get_attribute("title") == "Read \u00b7 src/a-rather-long-folder-name/module_0_with_a_long_name.py"
    more.click()
    assert len(rows(page, level)) == 13 and page.get_by_role("button", name="Fewer").is_visible()
    opens(page, "The rest (4)")
    assert page.get_by_text("Grep", exact=True).count() == 3
    no_findings(page)


def check_the_four_states_of_what_fills_it(site: Callable[..., Site], shots: Path) -> None:
    # No split yet: the program is still being asked.
    s, page = filled_in(site, before=lambda s: s.context.route("**/api/split", lambda route: None), wait=".part.used", settled=False)
    setup = page.locator("#fills .items > .tree > li", has_text="Set-up")
    assert squeeze(setup.inner_text()) == "Set-up asking\u2026", setup.inner_text()
    assert page.locator("#fills .items > .tree > li", has_text="Messages").count() == 1
    shots_at(page, shots, "fills-asking", (400,))
    s.close()
    # The split failed: the set-up is what the rest leaves.
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/split", lambda said: said.update(split=None)), wait=".part.used", settled=False)
    page.get_by_text("What fills it isn't known right now.").wait_for()
    setup = page.locator("#fills .items > .tree > li", has_text="Set-up")
    assert re.fullmatch(r"Set-up \d+k? \d+% \u2248", squeeze(setup.inner_text())), setup.inner_text()
    shots_at(page, shots, "fills-failed", (400,))
    s.close()

    # A program that names no items: the bar's own list only.
    def plain(said: dict) -> None:
        context = said["context"]
        context.update(messages=None, top=[], notes={"items": [], "more": 0}, repeats={"items": [], "more": 0}, never_used={"items": [], "more": 0})
        if context["split"]:
            context["split"]["parts"] = [{key: value for key, value in part.items() if key not in ("items", "more")} for part in context["split"]["parts"]]

    def no_items(s: Site) -> None:
        answers(s.context, "/api/thread", plain)
        answers(s.context, "/api/split", lambda said: said.update(split=None))
    s, page = filled_in(site, before=no_items, wait=".part.used", settled=False)
    page.get_by_text("What fills it isn't known right now.").wait_for()
    assert page.locator("#fills .items, #fills .chips, .step").count() == 0
    assert page.locator("#fills .legend li").count() == 2
    shots_at(page, shots, "fills-no-items", (400,))
    s.close()

    # Just compacted: no step since.
    def compacted(said: dict) -> None:
        said["context"].update(messages={"items": [], "more": 0, "unplaced": 0, "steps": []}, top=[], notes={"items": [], "more": 0},
                               repeats={"items": [], "more": 0}, never_used={"items": [], "more": 0})
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/thread", compacted))
    page.get_by_text("Just compacted: the summary, \u2248").wait_for()
    said = page.locator("#fills .items").inner_text()
    assert re.search(r"^Just compacted: the summary, \u2248\d+k\.$", said, re.M) and "Messages" not in said, said
    shots_at(page, shots, "fills-compacted", (400,))
    no_findings(page)


def check_a_step_tells_what_came_in_by_keyboard(site: Callable[..., Site], shots: Path) -> None:
    s, page = filled_in(site)
    for _ in range(80):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.classList.contains('step')"):
            break
    else:
        raise AssertionError("no step takes the focus")
    tip = page.locator(".tip")
    assert tip.is_visible()
    assert tip.locator("p").all_inner_texts()[0] == "08:06: grew 43k", tip.inner_text()
    assert page.evaluate("document.activeElement.classList.contains('big')")
    page.keyboard.press("ArrowRight")
    said = tip.locator("p").all_inner_texts()
    assert said[0] == "08:09: grew 2k" and len(said) == 4, said
    assert [line.split("\n")[0] for line in said[1:]] == ["Reply \u00b7 append_log_line", "append_log_line", "Your prompt \u00b7 And step 1"], said
    label = page.evaluate("document.activeElement.getAttribute('aria-label')")
    assert label.startswith("08:09: grew 2k tokens. Reply \u00b7 append_log_line \u22481k"), label
    page.keyboard.press("End")
    assert tip.locator("p").first.inner_text() == "08:36: grew 500"
    page.set_viewport_size({"width": 400, "height": 900})
    page.wait_for_timeout(50)
    fits(page, "a step's tip")
    for _ in ("first", "last"):
        inside = page.evaluate("""(() => { const tip = document.querySelector('.tip').getBoundingClientRect(),
            card = document.querySelector('#fills').getBoundingClientRect();
            return tip.top >= card.top && tip.bottom <= card.bottom && tip.left >= card.left && tip.right <= card.right; })()""")
        assert inside, "the step's tip leaves its card"
        page.keyboard.press("Home")
    page.screenshot(path=shots / "fills-step-400.png", full_page=True)
    page.keyboard.press("Tab")
    assert not tip.is_visible()


def check_a_server_turns_off_with_undo_and_back_on(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        server_off_and_on(*opened_setup(site, scheme), shots, scheme)


def check_a_skill_is_set_to_name_only_and_the_story_says_so(site: Callable[..., Site], shots: Path) -> None:
    s, page = opened_setup(site)
    tidy = control(page, "tidy, skill")
    tidy.get_by_role("button", name="Name only").click()
    toast(page, f"Name only {LIVE}")
    assert settings_json(s)["skillOverrides"] == {"tidy": "name-only"} and pressed(tidy) == ["Name only"]
    page.locator("#story").get_by_text("Set skill tidy to name only").wait_for(timeout=12_000)
    page.get_by_role("button", name="Turn back on tidy").click()
    page.locator("#story").get_by_text("Turned back on skill tidy").wait_for(timeout=12_000)
    assert settings_json(s).get("skillOverrides", {}) == {} and pressed(tidy) == ["On"]
    page.set_viewport_size({"width": 400, "height": 900})
    page.locator("#story").scroll_into_view_if_needed()
    page.screenshot(path=shots / "setting-story-400.png", full_page=True)


def check_turn_off_on_what_was_never_used(site: Callable[..., Site]) -> None:
    s, page = opened_setup(site)
    unused = page.locator("#fills .unused")
    assert [b.get_attribute("aria-label") for b in unused.get_by_role("button").all()] == [
        "Turn off weather", "Turn off plan-trip", "Turn off tidy"], unused.inner_html()
    unused.get_by_role("button", name="Turn off plan-trip").click()
    toast(page, f"Off {LIVE}")
    soon(page, lambda: squeeze(unused.locator("li", has_text="plan-trip").locator(".off").inner_text()) == "Off")
    assert settings_json(s)["skillOverrides"] == {"plan-trip": "off"}
    assert pressed(control(page, "plan-trip, skill")) == ["Off"]
    assert page.locator("#fills .unused li[data-key]").count() == 4


def check_a_server_named_with_a_double_underscore_has_no_control(site: Callable[..., Site]) -> None:
    """No deny entry names `my__tracker` alone (v16 A1), so the page offers
    nothing that would be refused."""
    s, page = opened_setup(site)
    line = page.locator("#fills .items .line", has=page.locator(".name", has_text=re.compile(r"^my__tracker$"))).first
    line.wait_for()
    assert control(page, "my__tracker, server").count() == 0
    unused = page.locator("#fills .unused li", has_text="my__tracker")
    assert unused.get_by_role("button").count() == 0 and unused.locator(".setting").count() == 0, unused.inner_html()


def check_what_erudition_needs_has_no_control(site: Callable[..., Site], shots: Path) -> None:
    def needs(said: dict) -> None:
        if said.get("settings"):
            said["settings"]["protected"]["servers"].append("my-notes")
            said["settings"]["protected"]["skills"].append("tidy")
    s, page = opened_setup(site, before=lambda s: answers(s.context, "/api/context-settings", needs))
    for name in ("my-notes", "tidy"):
        line = page.locator("#fills .items .line", has=page.locator(".name", has_text=re.compile(rf"^{name}$"))).first
        setting = line.locator("xpath=following-sibling::*[1]")
        assert setting.get_attribute("class") == "setting small muted" and setting.inner_text() == "Erudition needs this", setting.inner_text()
    assert control(page, "my-notes, server").count() == control(page, "tidy, skill").count() == 0
    tidy = page.locator("#fills .unused li", has_text="tidy")
    assert tidy.locator(".setting").inner_text() == "Erudition needs this" and tidy.get_by_role("button").count() == 0
    shots_at(page, shots, "setting-needed", (400,))


def check_what_the_setup_sets_says_so_without_a_control(site: Callable[..., Site], shots: Path) -> None:
    def set_by_setup(said: dict) -> None:
        if said.get("settings"):
            said["settings"]["protected"]["set_off"] = {"servers": ["weather"], "skills": ["tidy"]}
            said["settings"]["servers"]["weather"] = "off"
            said["settings"]["skills"]["tidy"] = "name-only"
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/context-settings", set_by_setup))
    opens(page, "MCP tools")
    opens(page, "Skills")
    control(page, "my-notes, server").wait_for(timeout=8_000)
    for name, words in (("weather", "Off by your setup"), ("tidy", "Name only by your setup")):
        line = page.locator("#fills .items .line", has=page.locator(".name", has_text=re.compile(rf"^{name}$"))).first
        setting = line.locator("xpath=following-sibling::*[1]")
        assert setting.inner_text() == words, setting.inner_text()
        unused = page.locator("#fills .unused li", has_text=name)
        assert unused.locator(".setting").inner_text() == words and unused.get_by_role("button").count() == 0
    assert control(page, "weather, server").count() == control(page, "tidy, skill").count() == 0
    no_findings(page)
    shots_at(page, shots, "setting-set-by-setup", (400,))


def check_a_refused_change_goes_back_and_says_why(site: Callable[..., Site]) -> None:
    s, page = opened_setup(site)
    page.route("**/api/context-setting", lambda route: route.fulfill(json={"refused": "changed elsewhere"}))
    weather = control(page, "weather, server")
    weather.get_by_role("button", name="Off").click()
    toast(page, "Changed elsewhere, try again.")
    assert pressed(weather) == ["On"] and settings_json(s) == {}
    page.unroute("**/api/context-setting")
    page.route("**/api/context-setting", lambda route: route.fulfill(json={"refused": "settings.json isn't valid JSON"}))
    control(page, "tidy, skill").get_by_role("button", name="Off").click()
    said = toast(page, "Settings.json isn't valid JSON.")
    assert said.get_by_role("button").count() == 0 and pressed(control(page, "tidy, skill")) == ["On"]
    no_findings(page)


def check_settings_change_by_keyboard_only(site: Callable[..., Site]) -> None:
    s, page = opened_setup(site)
    page.locator("[data-k=title]").focus()
    for _ in range(120):
        page.keyboard.press("Tab")
        if focused(page) == "setting server weather off":
            break
    else:
        raise AssertionError("the weather server's Off takes no focus")
    page.keyboard.press("Enter")
    toast(page, f"Off {LIVE}")
    soon(page, lambda: pressed(control(page, "weather, server")) == ["Off"])
    assert focused(page) == "setting server weather off", focused(page)
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Space")
    soon(page, lambda: pressed(control(page, "weather, server")) == ["On"])
    assert "mcp__weather" not in json.dumps(settings_json(s))


def check_a_page_without_settings_shows_no_controls(site: Callable[..., Site]) -> None:
    s, page = filled_in(site, before=lambda s: answers(s.context, "/api/context-settings", lambda said: said.update(settings=None)))
    opens(page, "MCP tools")
    page.wait_for_timeout(600)
    assert page.locator("#fills .setting, #fills .unused button, #fills .changed").count() == 0


def check_compact_now(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    box, button = form.get_by_role("textbox", name="What the compaction should keep, if anything"), form.get_by_role("button", name="Compact", exact=True)
    assert box.get_attribute("maxlength") == "500"
    held: list[Route] = []
    page.route("**/api/compact", lambda route: held.append(route))
    box.fill("keep the bed sizes")
    button.click()
    soon(page, lambda: len(held) == 1)
    assert button.get_attribute("aria-disabled") == "true" and form.get_by_text("Asking T3 Code\u2026").is_visible()
    button.click(force=True)
    box.press("Enter")
    page.wait_for_timeout(300)
    assert len(held) == 1, "a second compaction was asked while one was out"
    held[0].continue_()
    page.unroute("**/api/compact")
    form.get_by_text("Compaction asked").wait_for()
    assert sent(s) == [{"thread": GARDEN, "text": "/compact keep the bed sizes"}], sent(s)
    assert button.get_attribute("aria-disabled") == "true" and box.input_value() == ""
    button.click(force=True)
    page.wait_for_timeout(300)
    assert len(sent(s)) == 1
    page.set_viewport_size({"width": 400, "height": 900})
    fits(page, "compaction asked")
    page.screenshot(path=shots / "compact-asked-400.png")
    page.clock.fast_forward("05:01")
    form.get_by_text("No compaction seen").wait_for()
    assert button.get_attribute("aria-disabled") is None
    page.screenshot(path=shots / "compact-none-400.png")
    s.close()

    s = site(normal, page_world, color_scheme="dark")
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.get_by_role("button", name="Compact", exact=True).click()
    form.get_by_text("Compaction asked").wait_for()
    answers(page, "/api/thread", lambda said: said["context"].update(compactions=said["context"]["compactions"] + 1))
    form.get_by_text("Compacted", exact=True).wait_for(timeout=12_000)
    assert form.get_by_role("button", name="Compact", exact=True).get_attribute("aria-disabled") is None
    page.set_viewport_size({"width": 400, "height": 900})
    no_findings(page)
    page.screenshot(path=shots / "compact-done-400-dark.png")
    (s.vault.parent / "bin/t3-pending").write_text("1")
    form.get_by_role("button", name="Compact", exact=True).click()
    form.get_by_text("The thread is waiting on a question.", exact=True).wait_for()
    assert len(sent(s)) == 1 and form.get_by_role("button", name="Compact", exact=True).get_attribute("aria-disabled") is None
    page.screenshot(path=shots / "compact-refused-400-dark.png")


def check_compact_now_that_t3_code_was_slow_to_take_keeps_watching(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    asks: list[Route] = []

    def slow(route: Route) -> None:
        asks.append(route)
        route.fulfill(json={"asked": True, "unsure": True})
    page.route("**/api/compact", slow)
    button = form.get_by_role("button", name="Compact", exact=True)
    button.click()
    form.get_by_text("T3 Code took long to answer; the compaction may still come").wait_for()
    assert button.get_attribute("aria-disabled") == "true"
    button.click(force=True)
    page.wait_for_timeout(300)
    assert len(asks) == 1, "a second compaction was asked while one may still come"
    page.set_viewport_size({"width": 400, "height": 900})
    no_findings(page)
    page.screenshot(path=shots / "compact-unsure-400.png")
    answers(page, "/api/thread", lambda said: said["context"].update(compactions=said["context"]["compactions"] + 1))
    form.get_by_text("Compacted", exact=True).wait_for(timeout=12_000)
    assert button.get_attribute("aria-disabled") is None
    s.close()


def check_compact_now_is_only_on_the_accounts_own_thread(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    page = s.beside("thread-bakery")
    page.locator(".part.setup").wait_for()
    assert page.locator("form.compact").count() == 0
    page = s.beside("thread-bakery", "acme")
    page.locator("form.compact").wait_for()


def check_a_long_path_keeps_its_file_name(site: Callable[..., Site], shots: Path) -> None:
    s, page = filled_in(site)
    opens(page, "Memory files")
    page.set_viewport_size({"width": 400, "height": 900})
    page.wait_for_timeout(50)
    name = page.locator("#fills .name.cut", has=page.locator(".tail", has_text="/CLAUDE.md")).first
    full = str(s.vault.parent / "code/Shop-Site/CLAUDE.md")
    assert name.get_attribute("title") == full and name.text_content() == full, name.get_attribute("title")
    assert name.locator(".head").evaluate("el => el.scrollWidth > el.clientWidth"), "the path isn't cut"
    assert name.locator(".tail").evaluate("el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().width > 0")
    shots_at(page, shots, "fills-path", (400,))


def check_the_largest_strip_shows_it_scrolls(site: Callable[..., Site]) -> None:
    s, page = filled_in(site)
    page.set_viewport_size({"width": 400, "height": 900})
    chips = page.locator(".chips")
    soon(page, lambda: chips.evaluate("el => el.classList.contains('more-after') && !el.classList.contains('more-before')"))
    assert chips.evaluate("el => getComputedStyle(el).maskImage") != "none"
    chips.evaluate("el => { el.scrollLeft = el.scrollWidth; }")
    soon(page, lambda: chips.evaluate("el => el.classList.contains('more-before') && !el.classList.contains('more-after')"))
    page.set_viewport_size({"width": 1280, "height": 900})
    soon(page, lambda: chips.evaluate("el => getComputedStyle(el).maskImage") == "none")


def check_midnight_names_the_day(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.wait_for_timeout(6_000)
    assert page.locator("#story h3").count() == 0
    page.context.clock.fast_forward(16 * 3_600_000)
    page.locator("#story h3", has_text="Yesterday").wait_for(timeout=15_000)


def check_equal_headings_and_equal_objectives(site: Callable[..., Site]) -> None:
    s, page = working(site)
    write_objectives(s.vault, "### Later\n", "### Phase\n- [ ] One\n- [ ] Twin\n\n### Phase\n- [ ] Two\n- [ ] Twin\n\n### Later\n")
    objective(page, "Two").wait_for(timeout=8_000)
    assert objective(page, "One").count() == objective(page, "Two").count() == 1 and objective(page, "Twin").count() == 2
    twice = page.get_by_text("This objective is there twice; change one of them in Obsidian.")
    objective(page, "Twin").nth(1).get_by_role("checkbox").click()
    twice.wait_for()
    assert page.get_by_text("This changed meanwhile.").count() == 0 and not objective(page, "Twin").nth(1).get_by_role("checkbox").is_checked()
    go(page, "#/")
    go(page, "#/thread")
    objective(page, "Twin").first.get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    assert twice.count() == 1 and page.locator(".edit").count() == 0


def check_another_thread_without_a_server_says_why(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("location.hash = '#/thread/thread-garden'")
    page.get_by_text("This thread couldn't be loaded.").wait_for(timeout=3_000)
    assert "Erudition has stopped." in page.locator("#app").inner_text()
    page.unroute("**/api/**")
    page.get_by_role("button", name="Try again").click()
    title(page, "Plan the beds")
    s.trouble[:] = [text for text in s.trouble if "ERR_FAILED" not in text]


def check_compact_counts_from_when_it_is_pressed(site: Callable[..., Site]) -> None:
    """The thread compacted on its own while the box held the focus (and the
    page held its redraws for the typing): the compaction asked for after
    it isn't taken for done by that one. The answers are changed in the
    browser, standing in for a thread that compacted and goes on working."""
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    box = form.get_by_role("textbox", name="What the compaction should keep, if anything")
    box.click()
    page.keyboard.type("keep the bed sizes")
    form.evaluate("el => { el.dataset.held = 'yes'; }")
    turns = iter(range(1, 1_000))

    def compacted_and_working(said: dict) -> None:
        context = said["context"]
        context.update(compactions=context["compactions"] + 1, tokens=context["tokens"] + next(turns))
    answers(page, "/api/thread", compacted_and_working)
    with page.expect_response("**/api/thread", timeout=12_000):
        pass
    with page.expect_response("**/api/thread", timeout=12_000):
        pass
    page.wait_for_timeout(200)
    assert form.evaluate("el => el.dataset.held") == "yes", "the form was drawn again: its count isn't the old one"
    box.press("Enter")
    form.get_by_text("Compaction asked").wait_for()
    page.keyboard.press("Tab")
    for _ in range(2):
        with page.expect_response("**/api/thread", timeout=12_000):
            pass
    page.wait_for_timeout(300)
    assert form.get_by_text("Compacted", exact=True).count() == 0, form.inner_text()
