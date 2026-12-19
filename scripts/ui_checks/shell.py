"""The shell's checks: logging in and out of a tab, the frame every view sits in, motion, and text no view may run.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from ui_check import *  # noqa: F403


def check_a_stopped_server_is_said(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.process.send_signal(signal.SIGINT)
    assert s.ended(10)
    bar = s.page.get_by_role("alert").filter(has_text="Erudition has stopped. Run `erudition ui` again. This page is from 09:")
    bar.wait_for(timeout=35_000)
    assert s.page.locator("#needs .item").count() == 9
    s.trouble[:] = [text for text in s.trouble if "ERR_CONNECTION_REFUSED" not in text]


def check_a_reload_keeps_it_and_a_closed_tab_stops_it(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert not s.ended(12), "a reload stopped the server"
    second = s.open(s.new_link())
    s.page.close()
    assert not s.ended(12), "closing one of two tabs stopped the server"
    second.close()
    assert s.ended(15) and s.process.returncode == 0


def check_a_login_is_for_one_tab(site: Callable[..., Site]) -> None:
    s = site(normal)
    assert s.page.url == f"{s.origin}/", "the address still holds the token"
    s.page.reload()
    s.page.wait_for_selector("#needs .item")
    given: list[str] = []
    s.context.on("response", lambda answer: given.append(answer.url) if "/api/" in answer.url and answer.status == 200 else None)
    second = s.open()
    second.wait_for_timeout(500)
    assert squeeze(second.locator("body").inner_text()) == LOGGED_OUT
    used = s.open(s.link)
    assert squeeze(used.locator("body").inner_text()) == LOGGED_OUT and used.url == f"{s.origin}/"
    assert not given, given
    s.trouble[:] = [text for text in s.trouble if "403" not in text]
    s.page.reload()
    s.page.wait_for_selector("#needs .item")


def check_an_account_without_access_is_told(site: Callable[..., Site]) -> None:
    s = site(ui_world.with_acme)
    theirs = s.open(s.new_link("acme"))
    ui_world.break_lock(s.vault)
    theirs.get_by_role("button", name="Refresh").click()
    theirs.get_by_text("This account no longer has access.").wait_for()
    assert squeeze(theirs.locator("body").inner_text()) == "This account no longer has access."
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def check_a_work_session_clears_the_personal_tab_in_every_view(site: Callable[..., Site], shots: Path) -> None:
    """Within 5 s, whatever is on screen, open in an editor or waiting in a
    message, and what the scripts held with it: going back to where the tab
    was, with a login of the other account, shows nothing of it."""
    s = site(shop, page_world)
    secrets = re.compile("Garden|Bakery|Oven|seeds|beds|my own words", re.IGNORECASE)
    for at in ("#/thread", "#/", f"#/note/{OVEN}", "#/search/oven", "#/search", "#/memories"):
        page = s.beside(SHOP, at=at)
        page.wait_for_timeout(500)
        if at == "#/memories":
            memory(page, "Garden tools").locator("summary").click()
            page.get_by_role("button", name="Edit").first.click()
            page.locator("textarea").fill("my own words")
        assert secrets.search(page.evaluate(HELD)), at
        page.evaluate("() => { window.before = true; }")
        bound_by(s, "acme", SHOP)
        page.get_by_text(ENDED).wait_for(timeout=7_000)
        assert not page.evaluate("window.before"), "the scripts still hold what they held"
        assert not secrets.search(page.evaluate(HELD)), f"{at}: {page.evaluate(HELD)}"
        assert squeeze(page.locator("body").inner_text()) == ENDED
        page.screenshot(path=shots / "login-ended.png")
        page.close()
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def check_a_tab_that_is_shown_again_asks_at_once(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search")
    with page.expect_request("**/api/ping", timeout=1_000):
        come_back(page)
    bound_by(s, "acme", SHOP)
    come_back(page)
    page.get_by_text(ENDED).wait_for(timeout=1_500)
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def check_a_link_of_another_account_shows_nothing_of_the_login_before(site: Callable[..., Site]) -> None:
    """The agent opens its link in the tab a personal session left: the words
    the scripts held are gone before the new login draws."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator("#project").wait_for()
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("my own words")
    go(page, "#/")
    page.locator("#projects", has_text="Garden").wait_for()
    link = ui.link_for(s.vault, "acme", SHOP, time.monotonic() + 5)
    page.evaluate("""() => { window.before = true; }""")
    held: list[Route] = []
    page.route("**/api/home", held.append)
    page.evaluate("link => { location.href = link; }", link)
    page.wait_for_function("() => !window.before && document.querySelector('#app h1')")
    go_to_home = "() => { location.hash = '#/'; }"
    page.evaluate("import('/state.js').then(state => { window.typed = state.edits.size; })")
    page.evaluate(go_to_home)
    page.wait_for_timeout(500)
    assert page.evaluate("typed") == 0 and "Garden" not in page.evaluate(HELD) and "Loading" in page.locator("#app").inner_text()
    for route in held:
        route.continue_()


def check_a_logged_out_tab_keeps_nothing_running(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.open()
    s.page.close()
    assert s.ended(15) and s.process.returncode == 0


def check_a_new_link_in_a_logged_in_tab_replaces_its_login(site: Callable[..., Site]) -> None:
    s = site(normal)
    before = s.page.evaluate("sessionStorage.getItem('key')")
    s.page.goto(s.new_link())
    s.page.wait_for_function("before => ![null, before].includes(sessionStorage.getItem('key'))", arg=before)
    s.page.wait_for_selector("#needs .item")
    assert s.page.url == f"{s.origin}/"


def check_blocked_storage_keeps_the_login_until_a_reload(site: Callable[..., Site]) -> None:
    s = site(normal)
    blocked = s.context.new_page()
    blocked.add_init_script("Object.defineProperty(window, 'sessionStorage', {get() { throw new DOMException('blocked', 'SecurityError'); }})")
    blocked.goto(s.new_link())
    blocked.wait_for_selector("#needs .item")
    blocked.reload()
    blocked.get_by_text(LOGGED_OUT).wait_for()


def check_a_tab_keeps_its_thread_and_back_works(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    title(page, "Order form and prices")
    assert page.url == f"{s.origin}/#/thread"
    page.get_by_role("link", name="Home").click()
    page.get_by_role("link", name="Plan the beds").click()
    title(page, "Plan the beds")
    page.go_back()
    title(page, "Today")
    page.get_by_role("link", name="Back to the thread").click()
    title(page, "Order form and prices")
    assert page.url == f"{s.origin}/#/thread"
    page.reload()
    title(page, "Order form and prices")
    page.locator(".change").wait_for()
    page.get_by_role("link", name="Oven").first.click()
    title(page, "Oven")
    page.get_by_role("button", name="Back to the thread").click()
    title(page, "Order form and prices")
    assert page.evaluate("document.activeElement.textContent") == "Oven", "the focus isn't on the link that was followed"


def check_reduced_motion_moves_nothing(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(".setup").wait_for()
    page.get_by_role("button", name="Show what fills it").click()
    for at in ("", "#/", f"#/note/{OVEN}"):
        if at:
            go(page, at)
        assert page.evaluate(MOVING) == [], at or "thread"


def check_with_motion_everything_settles(site: Callable[..., Site]) -> None:
    """Motion on: the bar fills to its size, a fold opens to show its notes,
    and a new view is fully there, each within half a second of its end."""
    s = site(shop, page_world, reduced_motion="no-preference")
    page = s.beside(SHOP)
    page.locator(".part.setup").wait_for()
    assert page.evaluate(MOVING) != [], "nothing moves"
    page.wait_for_timeout(900)
    drawn = page.evaluate("[...document.querySelectorAll('.part')].map(part => part.getBoundingClientRect()).map(b => [b.left, b.right])")
    used = (drawn[2][1] - drawn[0][0]) / (drawn[-1][1] - drawn[0][0])
    assert abs(used - 88.5 / 167) < 0.02, f"{used:.0%} of the bar is filled"
    page.locator("summary", has_text="Read 4 notes").click()
    page.wait_for_timeout(500)
    assert page.locator("#story details a").all_inner_texts() == ["Beds", "Garden", "Oven", "Bakery"]
    go(page, "#/")
    page.wait_for_timeout(500)
    assert page.evaluate("getComputedStyle(document.getElementById('app')).opacity") == "1"


def poisoned(value: object, text: str) -> object:
    """`value` with every free text in it replaced. A note's tree keeps its
    tags; a web link in it leads to `javascript:`."""
    if isinstance(value, str):
        return text
    if isinstance(value, dict):
        return {key: "javascript:alert(1)" if key == "href" else inner if key in KEPT and isinstance(inner, str) else poisoned(inner, text)
                for key, inner in value.items()}
    if isinstance(value, list):
        if len(value) == 2 and isinstance(value[1], int) and not isinstance(value[1], bool):
            return value
        is_node = len(value) == 3 and isinstance(value[0], str) and isinstance(value[1], dict)
        return [value[0] if is_node and at == 0 else poisoned(inner, text) for at, inner in enumerate(value)]
    return value


def check_hostile_text_stays_text(site: Callable[..., Site]) -> None:
    """Every free text of every answer, on every view: markup, an address
    that runs a script, then one word of 10,000 characters. The tags and
    attributes in `odd` are ones the server never sends: they stand in for a
    server that lets one through."""
    odd = [["script", {}, ["alert(1)"]], ["iframe", {"src": "https://evil.example"}, []], ["a", {"href": "javascript:alert(1)"}, ["go"]],
           ["p", {"onclick": "alert(1)", "style": "position:fixed"}, ["words"]], ["image", {"path": "https://evil.example/x.png", "alt": EVIL}, []]]
    s = site(shop, page_world)
    for text in (f"{EVIL}<script>alert(1)</script>", "javascript:alert(1)", "w" * 10_000):
        page = s.beside(SHOP)
        for path in ("home", "thread", "threads", "note", "search", "memories", "objectives"):
            def change(said: dict, path: str = path, text: str = text) -> None:
                for key, value in said.items():
                    said[key] = value if key in KEPT and isinstance(value, str) else poisoned(value, text)
                if path == "note":
                    said["blocks"] += odd
                    said["properties"] = [["type", "project"], [text, text]]
            answers(page, f"/api/{path}", change)
        for at in ("#/", "#/thread", f"#/note/{OVEN}", "#/search/oven", "#/memories"):
            go(page, at)
            page.wait_for_timeout(600)
            if page.get_by_role("button", name="Show what fills it").count():
                page.get_by_role("button", name="Show what fills it").click()
            page.evaluate("for (const el of document.querySelectorAll('details')) el.open = true")
            assert page.locator("body :is(script, iframe, object, [onerror], [onclick])").count() == 0, at
            assert page.locator("a[href^='javascript'], #app [style*=fixed]").count() == 0, at
            assert text[:40] in (page.locator("#app").text_content() or ""), f"{at} shows none of it"
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                fits(page, at)
        page.close()
    s.trouble[:] = [text for text in s.trouble if not re.search(r"\b40[04]\b", text)]
