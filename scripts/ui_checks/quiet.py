"""The checks of a page that nobody has touched for five minutes (v23/10): how seldom it asks, what makes it ask as before,
and that it shows no more than one that is used.

Five minutes pass on the page's clock alone; the server's goes on by itself. Headless Chromium hides no tab, so a script says
that one is hidden or shown, and `AS_THE_BROWSERS` hands that to the page as an event of the browser's own.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

from playwright.sync_api import CDPSession
from ui_check import *  # noqa: F403
from ui_checks.machines import DESK, GO_BACK, LAPTOP, at_the_laptop
from ui_checks.settings import appearance_tab, approve_all, manifest_of
from ui_checks.shell import OTHER, StandIn, bar, loads, settled, without_a_server
from ui_checks.views import Installed, ready

ASKS, PINGS, PROOFS = "/api/changes", "/api/ping", "/api/hello"
LISTENS = """() => { window.asks = []; const real = window.fetch;
  window.fetch = (path, how) => { window.asks.push([Date.now(), String(path)]); return real(path, how); }; }"""
"""Notes from now on what the page asks for, and when by its own clock."""


def asked(page: Page, path: str = ASKS) -> list[int]:
    return [at for at, one in page.evaluate("window.asks") if one == path]


def answered(page: Page) -> None:
    """The page has read the answer to all that it asked; what a check holds back is waited for a second at most.

    Before its clock goes on: the page gives up what takes ten seconds, and turned clocks pass those in no time."""
    for _ in range(40):
        if not page.evaluate("window.asking"):
            return
        page.wait_for_timeout(25)


def goes_on(page: Page, until: int) -> None:
    """The page's clock runs to that time, no faster than its questions are answered."""
    while (left := until - page.evaluate("Date.now()")) > 0:
        answered(page)
        page.clock.run_for(min(left, 1_000))
        page.wait_for_timeout(30)
    answered(page)


def forward(page: Page, ms: int) -> None:
    """So much passes at once, as for a page whose timers slept."""
    answered(page)
    page.clock.fast_forward(ms)


def passes(page: Page, seconds: int) -> dict[str, list[int]]:
    """What the page asks for in so many seconds of its clock."""
    page.evaluate("window.asks.length = 0")
    goes_on(page, page.evaluate("Date.now()") + seconds * 1_000)
    return {path: asked(page, path) for path in (ASKS, PINGS, PROOFS)}


def is_used(page: Page) -> bool:
    return len(passes(page, 6)[ASKS]) >= 5


def between_two_questions(page: Page) -> None:
    """Three seconds after a quarter of the clock's minute, whose question is answered."""
    goes_on(page, page.evaluate("Date.now() - Date.now() % 15_000") + 18_000)
    page.evaluate("window.asks.length = 0")


def left_alone(page: Page, minutes: float = 5.5) -> Page:
    """Nobody has touched the page for so long, and it is quiet."""
    if not page.evaluate("!!window.asks"):
        page.evaluate(LISTENS)
    forward(page, int(minutes * 60_000))
    page.wait_for_timeout(300)
    between_two_questions(page)
    assert not passes(page, 5)[ASKS], "the page isn't quiet"
    between_two_questions(page)
    return page


def gets_quiet_after(page: Page, ends: Callable[[], object], what: str) -> None:
    """Six minutes on it still asks once a second. Five minutes after what was unfinished `ends` it no longer does."""
    forward(page, 6 * 60_000)
    page.wait_for_timeout(300)
    assert is_used(page), what
    ends()
    passes(page, 8)
    forward(page, 4 * 60_000)
    assert is_used(page), f"{what}: quiet before five minutes went by"
    forward(page, 60_000)
    page.wait_for_timeout(300)
    between_two_questions(page)
    assert not passes(page, 5)[ASKS], f"{what}: it never gets quiet"


def asks_at_once(page: Page) -> None:
    page.wait_for_timeout(250)
    answered(page)
    page.wait_for_timeout(50)
    assert asked(page), "it waits for the next second"
    assert is_used(page), "it asked once and is quiet again"


def check_a_page_that_nobody_touches_asks_four_times_a_minute(site: Callable[..., Site]) -> None:
    """Once a second for five minutes. Then at the quarters of the minute, a tab beside a thread and one without at the
    same moment, and once a second whether the login still stands."""
    s = site(shop, page_world)
    tabs = [s.beside(SHOP), s.page]
    for tab in tabs:
        settled(tab)
        tab.evaluate(LISTENS)
    s.context.clock.fast_forward(4 * 60_000)
    for tab in tabs:
        assert is_used(tab)
        answered(tab)
    s.context.clock.fast_forward(60_000)
    between_two_questions(tabs[0])
    tabs[1].evaluate("window.asks.length = 0")
    passes(tabs[0], 60)
    for tab in tabs:
        answered(tab)
        begun = asked(tab, PROOFS)  # a question begins with it, and a ping brings its own
        assert len(asked(tab)) == len(begun) == 4 and all(at % 15_000 < 100 for at in begun), begun
        assert 50 <= len(asked(tab, PINGS)) <= 62, len(asked(tab, PINGS))


def fingers(cdp: CDPSession, kind: str, y: int = 300) -> None:
    cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": 300, "y": y}]})


def check_each_touch_makes_it_ask_at_once_and_go_on(site: Callable[..., Site]) -> None:
    s = site(shop, page_world, has_touch=True)
    page, cdp = s.page, s.context.new_cdp_session(s.page)
    settled(page)
    page.mouse.move(200, 200)
    ways: dict[str, Callable[[], object]] = {
        "the pointer moves": lambda: page.mouse.move(210, 200), "it presses": lambda: page.mouse.down(button="middle"),
        "the wheel": lambda: page.mouse.wheel(0, 40), "a key": lambda: page.keyboard.press("Shift"), "a finger": lambda: fingers(cdp, "touchStart"),
        "it scrolls": lambda: fingers(cdp, "touchMove", 260)}
    for name, touches in ways.items():
        left_alone(page)
        touches()
        try:
            asks_at_once(page)
        except AssertionError as error:
            raise AssertionError(f"{name}: {error}") from None


def asks_once(page: Page) -> None:
    """At once, and then no oftener than any quiet page."""
    page.wait_for_timeout(250)
    answered(page)
    page.wait_for_timeout(50)
    assert len(asked(page)) == 1, asked(page)
    between_two_questions(page)
    assert not passes(page, 5)[ASKS], "it isn't quiet any more"


SAYS_VISIBLE = "document.dispatchEvent(new Event('visibilitychange'))"
AS_THE_BROWSERS = """() => { const real = document.addEventListener.bind(document);
  document.addEventListener = (what, then, how) => real(what, what === 'visibilitychange' ? () => then({isTrusted: true, target: document}) : then, how); }"""
"""Every `visibilitychange` that a script sends reaches the page as a trusted one, as T3 Code's do."""


@contextmanager
def behind_another_window(s: Site) -> Iterator[tuple[Page, CDPSession]]:
    """A quiet page without the focus. In the browser's other headless mode: in the one of these checks every page has
    the focus at all times."""
    browser = s.context.browser.browser_type.launch(channel="chromium")  # type: ignore[union-attr]
    try:
        context = browser.new_context()
        context.clock.install(time=ui_world.NOW)
        context.add_init_script(f"({ANSWERS_HANDLED})(); ({AS_THE_BROWSERS})()")
        page = context.new_page()
        page.goto(s.new_link())
        cdp = context.new_cdp_session(page)
        cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": False})
        settled(page)
        left_alone(page)
        context.new_page()
        page.wait_for_timeout(300)
        assert not page.evaluate("document.hasFocus()") and not asked(page)
        yield page, cdp
    finally:
        browser.close()


def check_a_window_that_comes_to_the_front_asks_once_and_a_touch_wakes_it(site: Callable[..., Site]) -> None:
    with behind_another_window(site(shop, page_world)) as (page, _):
        page.bring_to_front()
        asks_once(page)
        page.mouse.move(210, 200)
        asks_at_once(page)


def check_a_quiet_tab_that_was_hidden_wakes_when_it_is_shown(site: Callable[..., Site]) -> None:
    with behind_another_window(site(shop, page_world)) as (page, _):
        set_seen(page, False)
        page.wait_for_timeout(300)
        assert not asked(page)
        set_seen(page, True)
        asks_at_once(page)


def check_a_focus_that_a_program_lends_the_page_leaves_it_quiet(site: Callable[..., Site]) -> None:
    """T3 Code does so for ten seconds whenever a page gets another title or address: the page is told that it is visible,
    which it was, and that it has the focus. Here Chromium lends the focus, and a script says "visible"."""
    with behind_another_window(site(shop, page_world)) as (page, cdp):
        page.evaluate("() => { window.got = []; for (const what of ['focus', 'blur']) addEventListener(what, event => got.push([what, event.isTrusted])); }")
        page.evaluate(SAYS_VISIBLE)
        cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
        page.wait_for_timeout(300)
        others = {path for _, path in page.evaluate("window.asks")} - {ASKS, PINGS, PROOFS}
        assert not others, f"it loads its view again: {others}"
        asks_once(page)
        between_two_questions(page)
        page.evaluate(SAYS_VISIBLE)
        cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": False})
        page.wait_for_timeout(300)
        assert page.evaluate("got") == [["focus", True], ["blur", True]]
        assert not passes(page, 5)[ASKS]


def check_what_a_script_or_the_browser_does_by_itself_is_no_touch(site: Callable[..., Site]) -> None:
    """Also not that the pointer is where it was, which a browser says when the page moves below it, nor that the page
    puts the focus somewhere."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    page.mouse.move(200, 200)
    left_alone(page)
    page.evaluate("""() => {
      for (const what of ['pointermove', 'pointerdown']) dispatchEvent(new PointerEvent(what, {bubbles: true, screenX: 7, screenY: 7}));
      for (const what of ['wheel', 'keydown', 'focus', 'pageshow']) dispatchEvent(new Event(what, {bubbles: true}));
      document.querySelector('#q').focus(); document.querySelector('#app a').focus(); scrollTo(0, 200); }""")
    page.mouse.move(200, 200)
    page.wait_for_timeout(300)
    assert not asked(page) and not passes(page, 8)[ASKS]


def check_what_changes_is_on_a_quiet_page_within_16_s_and_at_once_after_a_touch(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.page
    settled(page)
    left_alone(page)
    log_line(s, "Greased the tins")
    page.wait_for_timeout(1_000 * ui.Limits().look_every)  # the server may answer with what it saw so long ago
    passes(page, 13)
    page.locator("#today li", has_text="Greased the tins").wait_for(timeout=WITHIN)
    assert not passes(page, 5)[ASKS], "it is as if somebody had touched the page"
    between_two_questions(page)
    log_line(s, "Weighed the flour")
    page.wait_for_timeout(500)
    assert not page.locator("#today li", has_text="Weighed the flour").count()
    page.mouse.move(310, 310)
    page.locator("#today li", has_text="Weighed the flour").wait_for(timeout=WITHIN)


def check_a_page_with_something_unfinished_isnt_quiet(site: Callable[..., Site]) -> None:
    """Six minutes later it still asks once a second, and it is quiet five minutes after the end."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.get_by_role("button", name="Compact", exact=True).first.wait_for()
    settled(page)
    page.evaluate(LISTENS)

    said: dict[str, object] = {"sync": {"state": "syncing"}}
    answers(page, "/api/home", lambda home: home.update(said))
    page.route("**/api/sync", lambda route: route.fulfill(json=said))
    go(page, "#/")
    page.evaluate("import('/sync.js').then(sync => document.querySelector('#app').append(sync.syncLine({state: 'synced', at: new Date().toISOString()}, 'played')))")
    page.locator("[data-k=played]").click()
    go(page, "#/thread")  # Home itself looks again while it shows a sync
    gets_quiet_after(page, lambda: (said.update(sync={"state": "synced", "at": "2026-03-10T09:00:00Z"}), log_line(s, "Synced")), "a sync")
    go(page, "#/")

    page.route("**/api/refresh", lambda route: route.fulfill(json={**route.fetch().json(), **said}))
    said.update(doctor_running=True)
    page.get_by_role("button", name="Refresh").click()
    gets_quiet_after(page, lambda: said.update(doctor_running=False), "doctor's run")

    page.route("**/api/compact", lambda route: route.fulfill(json={"asked": True}))
    go(page, "#/thread")
    page.get_by_role("button", name="Compact", exact=True).first.click()
    page.get_by_text("Compaction asked").first.wait_for()
    for minutes in (4, 2):  # it is waited for five minutes
        forward(page, minutes * 60_000)
        assert is_used(page), "a compaction"

    go(page, "#/thread")
    page.get_by_role("button", name="Add an objective").click()
    gets_quiet_after(page, lambda: page.keyboard.press("Escape"), "an open edit")

    held: list[Route] = []
    page.route("**/api/capture", held.append)
    page.locator("#capture-text").fill("Buy string")
    page.locator("#capture-text").press("Enter")
    page.clock.run_for(6_100)
    soon(page, lambda: bool(held))

    def arrives() -> None:
        page.unroute("**/api/capture")
        for route in held:
            with suppress(PlaywrightError):  # the page gave this one up and asked again
                route.continue_()

    gets_quiet_after(page, arrives, "a line on its way")

    go(page, "#/settings/appearance")
    field = page.get_by_label("Accent as a hex colour")
    field.fill("#84")
    gets_quiet_after(page, lambda: field.fill(""), "a field that is half filled in")


def check_a_page_that_saw_an_install_begin_isnt_quiet(site: Callable[..., Site]) -> None:
    here = Installed(site(shop, page_world), ready)
    page = here.tab("#/")
    page.evaluate(LISTENS)
    page.evaluate("sessionStorage.setItem('installing', '99.0.0')")
    said = {"state": "installing", "to": "99.0.0"}
    answers(page, "/api/home", lambda home: home["update"].update(said))
    log_line(here.s, "Greased the tins")
    gets_quiet_after(page, lambda: (said.update(state="failed"), log_line(here.s, "Weighed the flour")), "an install")


SECRETS = re.compile("Garden|Bakery|Oven|seeds|beds", re.IGNORECASE)


def shown(page: Page) -> str:
    """All that the page holds, but for the names of its threads, which are the reader's own."""
    return re.sub("thread-[a-z]+", "", page.evaluate(HELD))


def ends(page: Page, happens: Callable[[], object], says: str | re.Pattern[str]) -> None:
    """Within two seconds the page shows nothing but why, and so it stays when what it was still loading comes."""
    held: list[Route] = []
    page.route(re.compile(r"/api/(home|thread|project|active)"), held.append)
    page.evaluate("import('/state.js').then(state => state.reload())")
    page.wait_for_timeout(200)
    assert SECRETS.search(shown(page)), "there is nothing to be hidden"
    happens()
    page.get_by_text(says).first.wait_for(timeout=WITHIN)
    for route in held:
        with suppress(PlaywrightError):
            route.continue_()
    page.wait_for_timeout(500)
    left = SECRETS.search(shown(page))
    assert not left, left.string[max(left.start() - 200, 0):left.end() + 200]


def check_a_quiet_tab_shows_nothing_more_once_another_account_works_in_its_thread(site: Callable[..., Site], shots: Path) -> None:
    """In each view, within two seconds of the page's untouched stillness."""
    s = site(shop, page_world)
    for at in ("#/thread", "#/", f"#/note/{OVEN}", "#/search/oven", "#/memories", f"#/project/{BAKERY}", "#/objectives", "#/log", "#/waiting"):
        page = s.beside(SHOP, at=at)
        page.wait_for_timeout(500)
        left_alone(page)
        ends(page, lambda: bound_by(s, "acme", SHOP), ENDED)
        page.close()
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def check_a_quiet_tab_ends_with_its_login_and_its_account(site: Callable[..., Site]) -> None:
    """With and without a thread: a login that is signed out in a tab beside it, and an account that leaves the lock."""
    s = site(shop, page_world)
    signs_out = """key => fetch('/api/bye', {method: 'POST', body: JSON.stringify({page: 'x', sign_out: true}),
        headers: {'Content-Type': 'application/json', 'X-Erudition-Key': key}})"""
    for page in (s.open(s.new_link()), s.beside(SHOP)):
        page.wait_for_timeout(500)
        left_alone(page)
        ends(page, lambda page=page: s.page.evaluate(signs_out, page.evaluate("sessionStorage.getItem('key')")), "This tab's login has ended.")
    lock = s.vault / ui_world.LOCK_PATH
    approved = lock.read_bytes()
    for opens in (lambda: s.open(s.new_link("acme")), lambda: s.beside("thread-bakery", "acme")):
        lock.write_bytes(approved)
        page = opens()
        page.wait_for_timeout(500)
        left_alone(page)
        ends(page, lambda: ui_world.break_lock(s.vault), "This account no longer has access.")
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def narrows(vault: Path) -> None:
    """The owner takes everything from `acme` but the recipes."""
    manifest = manifest_of(vault)
    manifest.write_text(re.sub("^grants = .*$", 'grants = [{ zone = "shared/recipes", allow = ["read"] }]', manifest.read_text(encoding="utf-8"), count=1, flags=re.MULTILINE), encoding="utf-8")
    approve_all(vault)


def check_a_quiet_tab_of_an_account_loses_at_once_what_its_account_loses(site: Callable[..., Site]) -> None:
    """The word of its rights comes with the ping: it doesn't wait for a quarter of the minute."""
    s = site(shop, page_world)
    theirs = s.open(s.new_link("acme"))
    bakery = theirs.locator("#rail .projects a", has_text="Bakery")
    bakery.wait_for()
    settled(theirs)
    left_alone(theirs)
    narrows(s.vault)
    bakery.wait_for(state="detached", timeout=WITHIN)


def check_narrowed_rights_show_although_an_answer_is_lost(site: Callable[..., Site]) -> None:
    """The page can't reload, since a message offers to undo something, and the first document that it asks for then is
    lost: it asks on as if it were used."""
    s = site(shop, page_world)
    theirs = s.open(s.new_link("acme"))
    bakery = theirs.locator("#rail .projects a", has_text="Bakery")
    bakery.wait_for()
    settled(theirs)
    theirs.evaluate("document.querySelector('#toasts').append(Object.assign(document.createElement('button'), {textContent: 'Undo'}))")
    left_alone(theirs)
    lost: list[Route] = []

    def loses_one(route: Route) -> None:
        lost.append(route)
        route.abort() if len(lost) == 1 else route.continue_()

    theirs.route("**/api/home*", loses_one)
    narrows(s.vault)
    soon(theirs, lambda: bool(lost))
    passes(theirs, 6)
    assert not bakery.count(), "it waits for the next quarter of the minute"
    s.trouble[:] = [text for text in s.trouble if "ERR_FAILED" not in text]


def check_a_quiet_page_asks_again_when_its_question_got_no_answer(site: Callable[..., Site]) -> None:
    """The pings after it are answered, and say nothing of what changed."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    left_alone(page)
    lost: list[Route] = []

    def loses_one(route: Route) -> None:
        lost.append(route)
        route.abort() if len(lost) == 1 else route.continue_()

    page.route("**/api/changes*", loses_one)
    passes(page, 14)
    assert len(lost) >= 2, "it waits for the next quarter of the minute"
    s.trouble[:] = [text for text in s.trouble if "ERR_FAILED" not in text]


def check_another_program_that_says_yes_to_a_ping_is_noticed_and_gets_no_key(site: Callable[..., Site]) -> None:
    """Its answer has this version and a wrong proof."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    s.page.close()
    settled(page)
    left_alone(page)
    s.kill()
    theirs = StandIn(int(s.origin.rsplit(":", 1)[1]))
    try:
        passes(page, 4)
        bar(page, OTHER).wait_for(timeout=WITHIN)
        assert ("/api/ping", False) in theirs.asked and not theirs.got_a_key(), theirs.asked
    finally:
        theirs.close()
    without_a_server(s)


def check_a_touch_waits_for_no_ping(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.page
    settled(page)
    left_alone(page)
    held: list[Route] = []
    page.route("**/api/ping", held.append)
    page.clock.run_for(2_000)
    soon(page, lambda: bool(held))
    page.evaluate("window.asks.length = 0")
    page.mouse.move(310, 310)
    asks_at_once(page)
    for route in held:
        with suppress(PlaywrightError):  # the page gave it up
            route.continue_()


def check_a_quiet_page_of_another_machine_ends_with_the_pairing(site: Callable[..., Site]) -> None:
    s, there = at_the_laptop(site)
    settled(there)
    left_alone(there)
    [paired] = s.tell(LAPTOP, "state")["paired"]
    s.tell(LAPTOP, "remove", id=paired["id"])
    there.get_by_text(GO_BACK).first.wait_for(timeout=2 * WITHIN)
    assert DESK == paired["name"]
    s.expects_no_answers()


def check_a_quiet_page_comes_back_with_its_server(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    settled(s.page)
    left_alone(s.page)
    s.kill()
    passes(s.page, 5)
    bar(s.page, "Erudition doesn't answer.").wait_for(timeout=5_000)
    s.start()
    s.page.locator("#gone").wait_for(state="hidden", timeout=7_000)
    log_line(s, "Greased the tins")
    passes(s.page, 16)
    s.page.locator("#today li", has_text="Greased the tins").wait_for(timeout=WITHIN)
    without_a_server(s)


def check_a_quiet_page_takes_another_version_and_another_time(site: Callable[..., Site]) -> None:
    """The machine's clock is set back an hour, and ahead two; then another version is installed."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    left_alone(page)
    for hours in (-1, 2):
        page.clock.set_system_time(dt.datetime.fromtimestamp(page.evaluate("Date.now()") / 1000 + hours * 3_600, dt.timezone.utc))
        between_two_questions(page)
        assert 4 <= len(passes(page, 60)[ASKS]) <= 5, f"{hours} h: {asked(page)}"
    reloads = loads(page)
    s.kill()
    s.start("99.0.0")
    soon(page, lambda: len(reloads) == 1)
    page.wait_for_selector("#app[aria-busy=false]")
    without_a_server(s)


def check_a_touch_takes_nothing_out_of_a_persons_hands(site: Callable[..., Site]) -> None:
    """A caret in an empty field, a selected text and a list that is down: each is there when the news comes that the
    touch asked for."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    field = page.locator("[data-k^='compact text']").first
    field.wait_for()
    settled(page)

    def stays(words: str, holds: str) -> None:
        left_alone(page)
        log_line(s, words)
        page.mouse.move(400, 500)
        page.mouse.move(402, 500)
        page.wait_for_timeout(WITHIN)
        assert page.evaluate(holds), words

    field.focus()
    page.evaluate("() => { window.had = document.activeElement; }")
    stays("One", "had.isConnected && document.activeElement === had")
    page.evaluate("() => { document.activeElement.blur(); getSelection().selectAllChildren(document.querySelector('#app h1')); window.had = String(getSelection()); }")
    stays("Two", "!!had && String(getSelection()) === had")
    page.evaluate("getSelection().removeAllRanges()")
    go(page, "#/settings/appearance")
    theme = page.get_by_role("combobox", name="Theme")
    theme.click()
    theme.evaluate("el => { window.had = el; }")
    stays("Three", "had.isConnected && had.matches(':open')")
