"""Home's checks: what waits, the drafts, the story beside the projects, health and access.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from ui_check import *  # noqa: F403


def check_the_page_says_what_the_document_says(site: Callable[..., Site]) -> None:
    for change in STATES.values():
        s = site(change)
        show_everything(s.page)
        home = s.document()
        items = home["needs_you"]["items"]
        says(s, "needs", f"Waiting for you, {len(items)}" if items else "Nothing is waiting for you.")
        assert s.page.title() == (f"({len(items)}) Erudition" if items else "Erudition")
        assert s.page.locator("#needs .item").count() == len(items)
        for item in items:
            says(s, "needs", plain(s, item["title"]), item["command"] or "", item.get("project", ""))
        for panel in ("activity", "health", "access", "projects"):
            if home[panel]["state"] != "ok":
                says(s, "story" if panel == "activity" else panel, home[panel]["message"], "couldn't be read" if home[panel]["state"] == "error" else "Off")
        if home["activity"]["state"] == "ok":
            new, groups = home["activity"]["new_count"], [g for day in home["activity"]["days"] for g in day["projects"]]
            assert s.page.locator("#story p.new").count() == bool(new)
            assert s.page.locator("#story .log").count() == sum(len(group["lines"]) for group in groups)
            for group in groups:
                says(s, "story", group["name"], f"{group['commits']} commit" if group["commits"] else "",
                     *(plain(s, line["what"]) for line in group["lines"]))
            if not groups:
                says(s, "story", "Nothing in the last 14 days.")
        if home["health"]["state"] == "ok":
            lint = home["health"]["lint"]
            says(s, "health", f"{lint['errors']} errors, {lint['warnings']} warnings",
                 *(problem["detail"] for problem in home["health"]["problems"]))
            for machine in home["health"]["machines"]:
                says(s, "health", machine["host"], *(check for account in machine["accounts"].values()
                                                     for check in account["failed"] + account["warned"]))
        if home["access"]["state"] == "ok":
            says(s, "access", f"{len(home['access']['in_force'])} accounts", *home["access"]["pending_lines"])
        if home["projects"]["state"] == "ok":
            for project in home["projects"]["projects"]:
                state = "blocked" if project["blocked"] else project["status"] if project["status"] == "paused" else f"{project['next_count']} next"
                says(s, "projects", f"{project['name']}{state}")
        s.close()


def check_a_fold_sums_up_its_panel(site: Callable[..., Site]) -> None:
    for change, health, access in ((normal, "4 of 4 machines need a look", "2 accounts, 2 changes to approve"),
                                   (ui_world.quiet, "All 4 machines fine", "2 accounts, nothing to approve")):
        s = site(change)
        assert squeeze(s.page.locator("#health summary").inner_text()) == f"Health {health}"
        assert squeeze(s.page.locator("#access summary").inner_text()) == f"Access {access}"


def check_note_text_is_text(site: Callable[..., Site]) -> None:
    s = site(much)
    show_everything(s.page)
    assert s.page.locator("img").count() == 0
    says(s, "story", f"{EVIL} and the bakery with code and bold")


def check_every_state_looks_right(site: Callable[..., Site], shots: Path) -> None:
    for name, change in STATES.items():
        for scheme in ("light", "dark"):
            s = site(change, color_scheme=scheme)
            for width in WIDTHS:
                s.page.set_viewport_size({"width": width, "height": 900})
                fits(s.page, name)
                s.page.screenshot(path=shots / f"home-{name}-{scheme}-{width}.png", full_page=True)
            show_everything(s.page)
            no_findings(s.page)
            fits(s.page, f"{name}, opened,")
            s.page.screenshot(path=shots / f"home-{name}-{scheme}-{width}-open.png", full_page=True)
            s.close()


def check_long_text_is_cut_and_opens(site: Callable[..., Site]) -> None:
    s = site(much)
    needs = s.page.locator("#needs")
    show_everything(s.page)
    more = needs.get_by_role("button", name="More", exact=True)
    assert more.count() == 8, more.count()
    more.first.click()
    assert (more.count(), needs.get_by_role("button", name="Less", exact=True).count()) == (7, 1)


def check_every_draft_is_listed(site: Callable[..., Site]) -> None:
    """However many other items wait: those alone are cut to 8."""
    def crowded(vault: Path) -> None:
        much(vault)
        for i in range(5):
            ui_world.write(vault, f"01-Projects/B{i}/B{i}.md", ui_world.project("paused", f"Reason {i}", "- [ ] Task\n"))

    s = site(crowded)
    items = s.document()["needs_you"]["items"]
    drafts = [item for item in items if item["kind"] == "draft"]
    assert len(drafts) > 40 and s.page.locator("#needs .item input[type=checkbox]").count() == len(drafts)
    assert s.page.locator("#needs .item").count() == 8 + len(drafts)
    s.page.locator("#needs").get_by_role("button", name=f"Show all ({len(items) - len(drafts)})").click()
    assert s.page.locator("#needs .item").count() == len(items)


def check_home_has_a_second_column_from_900_px(site: Callable[..., Site]) -> None:
    s = site(normal)
    for width, beside in ((1280, True), (900, True), (899, False), (400, False)):
        s.page.set_viewport_size({"width": width, "height": 900})
        story, projects, box = (s.page.locator(id).bounding_box() for id in ("#story", "#projects", "#q"))
        assert story and projects
        assert (projects["x"] > story["x"] + story["width"]) == beside, f"{width} px"
        assert (box is not None and box["x"] + box["width"] < story["x"]) == beside, f"{width} px: search sits in the rail"


def check_only_commands_for_this_machine_are_copied(site: Callable[..., Site]) -> None:
    s = site(normal)
    for words, buttons in (("Skills failed on this machine", 1), ("An access change", 1), ("Settings failed on desk-pc", 0),
                           ("attic has never reported", 0), ("old-pc has stopped reporting", 0)):
        item = s.page.locator("#needs .item", has_text=words)
        assert item.locator("code").count() == 1 and item.get_by_role("button", name="Copy command").count() == buttons, words


def check_links_name_existing_notes(site: Callable[..., Site]) -> None:
    s = site(much)
    show_everything(s.page)
    paths = s.page.eval_on_selector_all("a[href^='#/note/']", "links => links.map(link => decodeURIComponent(link.hash.slice(7)))")
    assert paths and all((s.vault / path).is_file() for path in paths), paths
    assert any("Bits & bolts #2" in path for path in paths)


def check_a_command_is_copied(site: Callable[..., Site]) -> None:
    s = site(normal, permissions=["clipboard-read", "clipboard-write"])
    s.page.get_by_role("button", name="Copy command").first.click()
    s.page.get_by_role("button", name="Copied").wait_for()
    assert s.page.evaluate("navigator.clipboard.readText()") == "erudition bootstrap"


def check_coming_back_shows_new_lines_in_place(site: Callable[..., Site]) -> None:
    """The check sends the event a browser fires for a tab that is shown
    again: headless Chromium never hides a tab."""
    s = site(much)
    s.page.locator("#health summary").click()
    s.page.evaluate("scrollTo(0, 300)")
    note = s.vault / "Daily/2026-03-10.md"
    note.write_text(note.read_text(encoding="utf-8").replace("## Log\n", "## Log\n- [[Bakery]] Back again (manual) ^back\n", 1),
                    encoding="utf-8")
    s.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    s.page.wait_for_selector("#story p.new")
    assert s.page.evaluate("scrollY") == 300
    assert s.page.evaluate("document.querySelector('#health details').open")
    show_everything(s.page)
    assert s.page.locator("#story .log", has_text="Back again").locator(".new").inner_text().strip() == "New"


def check_a_refresh_keeps_focus(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.page.get_by_role("button", name="Refresh").focus()
    with s.page.expect_response("**/api/refresh"):
        s.page.keyboard.press("Enter")
    s.page.wait_for_timeout(300)
    assert s.page.evaluate("document.activeElement.dataset.k") == "refresh"


def check_two_accounts_side_by_side(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        s = site(ui_world.with_acme, color_scheme=scheme)
        theirs = s.open(s.new_link("acme"))
        show_everything(theirs)
        text = squeeze(theirs.locator("#app").inner_text())
        for shown in ("acme's view", "Bakery is blocked", "Planned the holiday menu", "Skills failed on desk-pc", "Access 1 zone"):
            assert shown in text, f"{shown!r} is not in {text}"
        for hidden in ("Garden", "personal:", "not linked", "attic", "old-pc", "shared/recipes"):
            assert hidden not in text, hidden
        assert theirs.get_by_role("button", name="Copy command").count() == 0
        s.page.reload()
        s.page.wait_for_selector("#needs .item")
        assert "Garden" in s.page.locator("#app").inner_text() and "view" not in s.page.locator(".top").inner_text()
        no_findings(theirs)
        for width in WIDTHS:
            theirs.set_viewport_size({"width": width, "height": 900})
            fits(theirs, "acme's home")
            theirs.screenshot(path=shots / f"home-acme-{scheme}-{width}.png", full_page=True)


def check_approve_edit_and_discard(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Planned the holiday menu").get_by_role("button", name="Edit").click()
    assert s.page.evaluate("document.activeElement.value") == "Planned the holiday menu"
    s.page.keyboard.press("ControlOrMeta+a")
    s.page.keyboard.type("Planned the spring menu")
    s.page.get_by_label("Outcome").fill("Two questions")
    s.page.get_by_role("button", name="Save and approve").click()
    draft(s, "Labelled the photos").get_by_role("button", name="Discard").click()
    assert s.page.locator("#needs h2").inner_text() == "Waiting for you, 7" and s.page.title() == "(7) Erudition"
    assert s.page.locator(".toast").all_inner_texts() == ["Approved.\nUndo", "Discarded.\nUndo"]
    assert D1 in waiting_in(s, MARCH_5), "sent before the undo time was over"
    until(lambda: not waiting_in(s, MARCH_5) and not waiting_in(s, MARCH_10) and len(verdicts.read(s.vault)[0]) == 2)
    assert "- [[Bakery]] Planned the spring menu → Two questions (auto:session, acme) ^d1" in log_of(s, MARCH_5)
    assert "^d2" not in log_of(s, MARCH_10)
    assert {r.id: r.verdict for r in verdicts.read(s.vault)[0]} == {"d1": "edited", "d2": "discarded"}, "the two are sent apart, in either order"


def check_an_untouched_edit_is_an_approval(site: Callable[..., Site]) -> None:
    """The fields show links without their brackets; saving them untouched
    must keep the links."""
    line = "- [[Garden]] Labelled the [[Bakery|shop]] photos → 41 photos (auto:session) ^d2"
    s = site(lambda vault: ui_world.daily(vault, "2026-03-10", "", f"{line}\n"))
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    assert s.page.get_by_label("What happened").input_value() == "Labelled the shop photos"
    s.page.keyboard.press("Enter")
    answered(s)
    assert line in log_of(s, MARCH_10) and verdicts.read(s.vault)[0][0].verdict == "approved"


def check_an_empty_text_is_not_saved(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    s.page.keyboard.press("ControlOrMeta+a")
    s.page.keyboard.press("Backspace")
    s.page.keyboard.press("Enter")
    s.page.get_by_text("Say what happened.").wait_for()
    s.page.keyboard.press("Escape")
    s.page.get_by_role("button", name="Drop it").click()
    assert draft(s, "Labelled the photos").count() == 1 and s.page.locator(".toast").count() == 0


def check_typing_survives_a_refresh(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    s.page.keyboard.press("Home")
    s.page.keyboard.type("We ")
    with s.page.expect_response("**/api/home"):
        s.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    s.page.wait_for_timeout(300)
    s.page.keyboard.type("all ")
    assert s.page.get_by_label("What happened").input_value() == "We all Labelled the photos"


def check_two_ticked_at_once(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    for box in s.page.locator("#needs").get_by_role("checkbox").all():
        box.check()
    assert squeeze(s.page.locator(".bulk").inner_text()) == "2 selected: Approve Discard"
    s.page.locator(".bulk").get_by_role("button", name="Approve").click()
    assert s.page.locator(".toast").inner_text() == "Approved 2 drafts.\nUndo" and s.page.locator(".bulk").count() == 0
    answered(s)
    assert D1 in log_of(s, MARCH_5) and D2 in log_of(s, MARCH_10)


def check_undo_changes_nothing(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    before = [(s.vault / rel).read_bytes() for rel in (MARCH_5, MARCH_10)]
    draft(s, "Planned").get_by_role("button", name="Approve").click()
    draft(s, "Labelled").get_by_role("button", name="Discard").click()
    with s.page.expect_response("**/api/home"):
        s.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    s.page.wait_for_timeout(300)
    assert draft(s, "Labelled").count() == draft(s, "Planned").count() == 0, "a refresh brought a waiting draft back"
    for _ in range(2):
        s.page.get_by_role("button", name="Undo").first.click()
    assert draft(s, "Labelled").count() == draft(s, "Planned").count() == 1
    s.page.wait_for_timeout(7000)
    assert [(s.vault / rel).read_bytes() for rel in (MARCH_5, MARCH_10)] == before


def check_closing_the_tab_saves_what_waits(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    s.page.wait_for_timeout(2000)
    s.page.close()
    until(lambda: D2 in log_of(s, MARCH_10), within=3)
    assert s.ended(15) and s.process.returncode == 0


def check_a_changed_draft_comes_back(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    note = s.vault / MARCH_10
    note.write_text(note.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    answered(s)
    back = draft(s, "42 photos")
    back.wait_for()
    assert "This draft changed. Read it again." in back.inner_text() and "42 photos" not in log_of(s, MARCH_10)


def check_a_draft_handled_elsewhere_is_said(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    interface = load_interface(s.vault, load_manifest(s.vault))
    pending.resolve_pending(s.vault, interface, ["d2"], today=ui_world.NOW.date())
    s.page.locator(".toast", has_text="Already handled elsewhere.").wait_for(timeout=12_000)
    assert draft(s, "Labelled").count() == 0 and log_of(s, MARCH_10).count("^d2") == 1


def check_a_busy_vault_gives_the_draft_back(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    with logline.vault_lock(s.vault):
        s.page.get_by_text("Not saved: another program is writing to the vault; try again.").wait_for(timeout=25_000)
    assert draft(s, "Labelled").count() == 1 and D2 in waiting_in(s, MARCH_10)


def check_a_stopped_server_gives_the_draft_back(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Approve").click()
    s.process.send_signal(signal.SIGINT)
    assert s.ended(10)
    s.page.get_by_text("Not saved: Erudition has stopped.").wait_for(timeout=12_000)
    assert s.page.locator("#gone").is_visible() and draft(s, "Labelled").count() == 1
    s.trouble[:] = [text for text in s.trouble if "ERR_CONNECTION_REFUSED" not in text]


def check_every_story_line_has_the_rows_width_beside_its_dot(site: Callable[..., Site]) -> None:
    """Home's day with and without times, at every width: each line's text
    starts right of the dot and takes the rest of the row."""
    timed = ui_world.LOG["2026-03-10"] + "- 09:15 [[Garden]] Watered the beds (manual)\n"
    for change, kind in ((normal, ".untimed"), (lambda vault: ui_world.daily(vault, "2026-03-10", timed, ui_world.DRAFTS["2026-03-10"]),
                                                 ":not(.untimed)")):
        s = site(change)
        s.page.locator(f"#story .story{kind}").wait_for()
        for width in WIDTHS:
            s.page.set_viewport_size({"width": width, "height": 900})
            for row in s.page.locator("#story .story > li").all():
                dot = row.evaluate("li => parseFloat(getComputedStyle(li, '::before').left) + li.getBoundingClientRect().left + 9")
                text, whole = row.locator(":scope > div").bounding_box(), row.bounding_box()
                assert text and whole and text["x"] >= dot and text["x"] + text["width"] >= whole["x"] + whole["width"] - 1, \
                    (kind, width, row.inner_text())


def check_the_sync_line(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/")
    page.locator("#sync").get_by_text("Synced 09:").wait_for(timeout=10_000)
    ui_world.write(s.vault, ACCESS_LIST, (s.vault / ACCESS_LIST).read_text(encoding="utf-8") + "\n# one more line\n")
    page.get_by_role("button", name="Sync now").click()
    page.get_by_text(f"Not synced: the list of machines and accounts ({ACCESS_LIST}) changed here and waits for your word.").wait_for(timeout=15_000)
    with page.expect_request("**/api/sync") as asked:
        page.get_by_role("button", name="Sync now").click()
    assert json.loads(asked.value.post_data or "")["push_access"]
    page.locator("#sync").get_by_text("Synced 09:").wait_for(timeout=15_000)
    assert "# one more line" in page_world.git(s.vault, "show", f"origin/main:{ACCESS_LIST}")
    theirs = s.beside("thread-bakery", "acme")
    answers(theirs, "/api/thread", lambda said: said.update(sync={"state": "failed", "at": None}))
    theirs.get_by_text("Not synced.", exact=True).wait_for(timeout=8_000)


def check_typed_text_comes_back_with_its_draft(site: Callable[..., Site]) -> None:
    """On Undo, and when the draft changed before it was sent; saving it again
    then puts it over the text that was shown."""
    s = reviewing(site)
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    s.page.get_by_label("What happened").fill("My words")
    s.page.keyboard.press("Enter")
    s.page.get_by_role("button", name="Undo").click()
    assert s.page.get_by_label("What happened").input_value() == "My words"
    s.page.keyboard.press("Enter")
    note = s.vault / MARCH_10
    note.write_text(note.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    answered(s)
    s.page.get_by_text("This draft changed. Read it again.").wait_for()
    s.page.get_by_text("Labelled the photos → 42 photos").wait_for()
    assert s.page.get_by_label("What happened").input_value() == "My words" and "My words" not in note.read_text(encoding="utf-8")
    s.page.get_by_role("button", name="Save and approve").click()
    answered(s)
    until(lambda: "My words → 41 photos" in log_of(s, MARCH_10))


def check_home_loads_all_of_itself_again(site: Callable[..., Site]) -> None:
    s, page = working(site)
    go(page, "#/")
    page.locator("#threads").get_by_text("53% full").wait_for()
    agent(s, 150_000)
    page.get_by_role("button", name="Refresh").click()
    page.locator("#threads").get_by_text("90% full").wait_for(timeout=3_000)
    agent(s, 100_000)
    ui_world.write(s.vault, "Memory/frost.md", "---\nname: Frost dates\n---\n\nApril.\n")
    come_back(page)
    page.locator("#threads").get_by_text("60% full").wait_for(timeout=3_000)
    page.locator("#memories").get_by_text("Frost dates").wait_for(timeout=3_000)
