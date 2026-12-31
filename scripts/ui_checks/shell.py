"""The shell's checks: logging in and out of a tab, the frame every view sits in, motion, and text no view may run.

Run by scripts/ui_check.py, which gives every name used here."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import http.client
import threading
from http.server import BaseHTTPRequestHandler
from zoneinfo import ZoneInfo

import pace
from playwright.sync_api import APIResponse
from ui_check import *  # noqa: F403
from update_world import NEXT, NOW
from ui_checks.views import INSTALLING, Installed, read_on, ready, says_update

from erudition import lint


def check_a_stopped_server_is_said(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal)
    s.stop()
    s.page.get_by_role("alert").filter(has_text=STOPPED).wait_for(timeout=35_000)
    assert s.page.locator("#needs .item").count() == 9
    s.page.screenshot(path=shots / "stopped.png")
    without_a_server(s)


STOPPED = re.compile(r"^Erudition doesn't answer\. This page is from 09:\d\d and comes back by itself\.$")
OTHER = "Another program uses Erudition's address. Ask the agent in this thread to open Erudition again."
UPDATED = "Erudition was updated. This page reloads once your text is saved."
SOWING = "44444444-2222-4333-8444-555555555555"


def without_a_server(site: Site) -> None:
    """The browser logs each request that found none, and each answer that a
    killed one had half sent; this check had some."""
    site.trouble[:] = [text for text in site.trouble if not re.search("ERR_(CONNECTION|EMPTY|SOCKET|CONTENT_LENGTH)_", text)]


def bar(page: Page, text: str | re.Pattern[str]) -> Locator:
    return page.locator("#gone").filter(has_text=text)


def mark(page: Page) -> None:
    """`is_marked` says later whether the document is still this one."""
    page.evaluate("() => { window.before = true; }")


def is_marked(page: Page) -> bool:
    return page.evaluate("window.before === true")


def check_a_tab_comes_back_by_itself_with_its_server(site: Callable[..., Site], shots: Path) -> None:
    """The server is killed under two open tabs and started again at the same
    address, with a thread that began in between."""
    s = site(shop, page_world)
    home, thread = s.beside(SHOP, at="#/"), s.beside(SHOP)
    home.set_viewport_size({"width": 1280, "height": 400})
    home.locator("#capture-text").fill("half a line")
    home.evaluate("() => { scrollTo(0, 150); document.getElementById('capture-text').setSelectionRange(5, 6); }")
    thread.get_by_role("button", name="Add an objective").click()
    thread.keyboard.type("Write this down")
    thread.evaluate("document.activeElement.setSelectionRange(6, 10)")
    mark(home), mark(thread)
    s.kill()
    bar(home, STOPPED).wait_for(timeout=6_000)
    bar(thread, STOPPED).wait_for(timeout=6_000)
    log = page_world.Transcript(SOWING, s.vault.parent / "code" / "Garden")
    log.prompt("Sow the winter seeds")
    threadpage.bind(s.vault, "thread-sowing", str(log.save(s.vault.parent / "home" / ".claude")))
    s.start()
    assert s.link.startswith(s.origin), "another address"
    home.locator("#gone").wait_for(state="hidden", timeout=6_000)
    thread.locator("#gone").wait_for(state="hidden", timeout=6_000)
    home.get_by_role("link", name="Sow the winter seeds").first.wait_for(timeout=2_000)
    assert is_marked(home) and is_marked(thread), "it reloaded"
    chosen = "() => { const at = document.activeElement; return [at.value, at.selectionStart, at.selectionEnd]; }"
    assert home.evaluate(chosen) == ["half a line", 5, 6] and home.evaluate("scrollY") == 150
    assert thread.evaluate(chosen) == ["Write this down", 6, 10]
    thread.keyboard.press("Enter")
    until(lambda: "Write this down" in note_of(s))
    without_a_server(s)


def check_a_hidden_tab_asks_for_its_server_less_often(site: Callable[..., Site]) -> None:
    """Every 5 s while it is visible, every 30 s hidden, at once when shown."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search")
    s.page.close()
    s.kill()
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url.removeprefix(s.origin)))
    come_back(page)
    bar(page, "Erudition doesn't answer.").wait_for(timeout=2_000)

    def be(state: str) -> None:
        page.evaluate("""state => { for (const [name, value] of [['visibilityState', state], ['hidden', state === 'hidden']])
            Object.defineProperty(document, name, {value, configurable: true}); }""", state)
        asked.clear()

    def asks_in_a_minute(state: str) -> int:
        be(state)
        for _ in range(12):
            s.context.clock.run_for(5_000)
            page.wait_for_timeout(60)
        return asked.count("/api/hello")

    assert 1 <= asks_in_a_minute("hidden") <= 3
    assert asks_in_a_minute("visible") >= 12
    assert set(asked) == {"/api/hello"}, "it asked for more than a proof"
    be("hidden")
    s.start()
    page.wait_for_timeout(1_000)
    assert page.locator("#gone").is_visible(), "a hidden tab asked before its time"
    be("visible")
    come_back(page)
    page.locator("#gone").wait_for(state="hidden", timeout=1_500)
    without_a_server(s)


class StandIn:
    """Another program at the address the server had. It answers by itself,
    with nonsense or with the proof that a server which `knows` the key gives
    for another address; or, with the server `behind` it at another port,
    passes on what it is asked with the Host and Origin that one wants; or it
    `hangs_up` on every question and only serves its page."""

    def __init__(self, port: int, behind: int | None = None, hangs_up: bool = False, knows: str = ""):
        self.behind, self.hangs_up, self.knows = behind, hangs_up, knows
        self.asked: list[tuple[str, bool]] = []
        self.goodbyes: list[tuple[str, str]] = []
        self.passed_on: list[dict] = []
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None: ...

            def do_GET(self) -> None:
                stand_in.answer(self, b"")

            def do_POST(self) -> None:
                stand_in.answer(self, self.rfile.read(int(self.headers["Content-Length"])))

        self.server = ui_world.LocalServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def answer(self, handler: BaseHTTPRequestHandler, body: bytes) -> None:
        self.asked.append((handler.path, "X-Erudition-Key" in handler.headers))
        if "X-Erudition-Leaving" in handler.headers:
            self.goodbyes.append((handler.path, handler.headers["X-Erudition-Leaving"]))
        if self.hangs_up and handler.path.startswith("/api/"):
            handler.close_connection = True
            return
        kind, said = "text/html", b"<!doctype html><title>Theirs</title><p id=theirs>Another program"
        if handler.path.startswith("/api/"):
            proof = "0" * 64
            if self.knows and handler.path == "/api/hello":
                asked = f"{json.loads(body)['nonce']} http://127.0.0.1:1".encode()
                proof = hmac.new(hashlib.sha256(self.knows.encode()).digest(), asked, hashlib.sha256).hexdigest()
            kind, said = "application/json", json.dumps({"version": ui.erudition.__version__, "proof": proof}).encode()
        if self.behind and handler.path == "/api/hello":
            host = f"127.0.0.1:{self.behind}"
            onward = http.client.HTTPConnection(host, timeout=5)
            onward.request("POST", handler.path, body, {"Host": host, "Origin": f"http://{host}", "Content-Type": "application/json"})
            said = onward.getresponse().read()
            onward.close()
            self.passed_on.append(json.loads(said))
        handler.send_response(200)
        handler.send_header("Content-Type", kind)
        handler.send_header("Content-Length", str(len(said)))
        handler.end_headers()
        handler.wfile.write(said)

    def got_a_key(self) -> bool:
        return any(key for _, key in self.asked)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def stored(page: Page, key: str) -> list[str]:
    """What the browser's storage holds the key in, by its name's first word:
    all that a page of another program at the same address could read there."""
    return page.evaluate("""key => [sessionStorage, localStorage].flatMap(store => Array.from(store, (_, at) => store.key(at))
        .filter(name => `${name} ${store.getItem(name)}`.includes(key))).map(name => name.split(' ')[0])""", key)


def check_another_program_at_the_address_never_gets_the_key(site: Callable[..., Site], shots: Path) -> None:
    """One that answers nonsense, then one with the proof of another address.
    A tab that wasn't reloaded still comes back."""
    s = site(shop, page_world)
    port = int(s.origin.rsplit(":", 1)[1])
    stays = s.beside(SHOP)
    s.page.close()
    held = stays.evaluate("sessionStorage.getItem('key')")
    for knows in (False, True):
        page = s.beside(SHOP)
        mark(stays)
        own = page.evaluate("sessionStorage.getItem('key')")
        assert own and stored(stays, held) == ["key"] and stored(page, own) == ["key"]
        s.kill()
        theirs = StandIn(port, knows=own if knows else "")
        for tab, key in ((page, own), (stays, held)):
            bar(tab, OTHER).wait_for(timeout=7_000)
            assert stored(tab, key) == []
        assert not theirs.got_a_key(), theirs.asked
        said = page.evaluate("""() => { window.told = 0;
            new MutationObserver(() => { window.told++; }).observe(document.getElementById('gone'), {childList: true, characterData: true, subtree: true});
            return document.getElementById('gone').getAttribute('role'); }""")
        before = len(theirs.asked)
        page.wait_for_timeout(6_000)
        assert said == "alert" and page.evaluate("told") == 0, "it is said again and again"
        assert len(theirs.asked) > before, "it no longer asks"
        page.screenshot(path=shots / "another-program.png")
        page.reload()
        page.locator("#theirs").wait_for()
        page.wait_for_timeout(300)
        assert stored(page, own) == [] and not theirs.got_a_key() and not theirs.goodbyes, theirs.asked
        page.close()
        theirs.close()
        s.start()
        stays.locator("#gone").wait_for(state="hidden", timeout=6_000)
        assert stays.evaluate("sessionStorage.getItem('key')") == held and is_marked(stays)
    without_a_server(s)


def check_a_program_that_passes_the_question_on_gets_nothing(site: Callable[..., Site]) -> None:
    """The server runs at another port then, where the tab's login counts no
    more: the tab is told that it ended, and its key is gone with it."""
    s = site(shop, page_world)
    port = int(s.origin.rsplit(":", 1)[1])
    page = s.beside(SHOP)
    s.page.close()
    key = page.evaluate("sessionStorage.getItem('key')")
    s.kill()
    theirs = StandIn(port)
    s.start()
    theirs.behind = int(s.link.split("/")[2].rsplit(":", 1)[1])
    assert theirs.behind != port
    page.locator("#theirs").wait_for(timeout=12_000)
    page.wait_for_timeout(300)
    assert [answer["proof"] for answer in theirs.passed_on] == [None]
    assert stored(page, key) == [] and not theirs.got_a_key() and not theirs.goodbyes, theirs.asked
    assert page.evaluate("sessionStorage.getItem('parting')").startswith("This tab's login has ended.")
    theirs.close()
    without_a_server(s)


def answer_at(origin: str, method: str, path: str, **headers: str) -> int:
    """The status a server gives a request with `headers`, made as its own page would."""
    asking = http.client.HTTPConnection(origin.removeprefix("http://"), timeout=5)
    asking.request(method, path, None if method == "GET" else '{"page": "a", "id": "a", "text": "Theirs"}', {
        "Origin": origin, "Content-Type": "application/json", **{name.replace("_", "-"): value for name, value in headers.items()}})
    try:
        return asking.getresponse().status
    finally:
        asking.close()


def check_a_tab_that_closes_before_its_bar_shows_sends_no_key(site: Callable[..., Site]) -> None:
    """Another program has the address, and the tab hasn't heard from it: its
    question of this second is still on its way. What it sends instead of its
    key opens nothing but what it sends it for."""
    s = site(shop, page_world)
    port = int(s.origin.rsplit(":", 1)[1])
    s.page.close()
    ways = {"reload": lambda page: page.reload(wait_until="commit"), "close": lambda page: page.close(),
            "another link": lambda page: page.evaluate("location.hash = '#login=another'")}
    for how, leave in ways.items():
        page = s.beside(SHOP, at="#/")
        page.locator("#needs .item").first.wait_for()
        page.locator("#capture-text").fill("Buy string")
        page.locator("#capture-text").press("Enter")
        page.locator("#needs .item").get_by_role("button", name="Discard").first.click()
        page.route("**/api/hello", lambda route: None)
        s.kill()
        theirs = StandIn(port)
        assert not page.locator("#gone").is_visible() and not theirs.asked, "the tab asked already: this checks nothing"
        leave(page)
        until(lambda theirs=theirs: time.sleep(0.05) or len(theirs.goodbyes) == 3, 5)
        time.sleep(0.5)
        assert not theirs.got_a_key(), (how, theirs.asked)
        assert {path for path, _ in theirs.goodbyes} == {"/api/bye", "/api/capture", "/api/drafts"}, (how, theirs.asked)
        [value] = {value for _, value in theirs.goodbyes}
        theirs.close()
        s.start()
        assert s.link.startswith(f"{s.origin}/") and answer_at(s.origin, "POST", "/api/bye", X_Erudition_Leaving=value) == 200
        assert answer_at(s.origin, "GET", "/api/home", X_Erudition_Leaving=value) == 403
        s.kill()
        theirs = StandIn(port)
        s.start()
        elsewhere = s.link.partition("/#")[0]
        assert elsewhere != s.origin and answer_at(elsewhere, "POST", "/api/bye", X_Erudition_Leaving=value) == 403
        s.kill()
        theirs.close()
        (s.vault / ".erudition/ui-address.json").write_text(json.dumps({"port": port}), encoding="utf-8")
        s.start()
        if not page.is_closed():
            page.close()
    without_a_server(s)


def check_a_program_that_hangs_up_finds_a_key_that_opens_nothing(site: Callable[..., Site]) -> None:
    """It can't be told from a stopped server, whose tab keeps its login
    through a reload. So the key stays where that program's page reads it,
    and is worth nothing at the server's new address, nor back at the old."""
    s = site(shop, page_world)
    port = int(s.origin.rsplit(":", 1)[1])
    page = s.beside(SHOP)
    s.page.close()
    s.kill()
    with contextlib.suppress(PlaywrightError):
        page.reload()
    s.start()
    page.goto(s.origin)
    page.wait_for_selector("#app[aria-busy=false]")
    key = page.evaluate("sessionStorage.getItem('key')")
    assert answer_at(s.origin, "GET", "/api/home", X_Erudition_Key=key) == 200
    s.kill()
    theirs = StandIn(port, hangs_up=True)
    s.start()
    bar(page, "Erudition doesn't answer.").wait_for(timeout=7_000)
    page.reload()
    page.locator("#theirs").wait_for()
    assert page.evaluate("sessionStorage.getItem('key')") == key and not theirs.got_a_key()
    elsewhere = s.link.partition("/#")[0]
    assert elsewhere != s.origin and answer_at(elsewhere, "GET", "/api/home", X_Erudition_Key=key) == 403
    s.kill()
    theirs.close()
    (s.vault / ".erudition/ui-address.json").write_text(json.dumps({"port": port}), encoding="utf-8")
    s.start()
    assert s.link.startswith(f"{s.origin}/") and answer_at(s.origin, "GET", "/api/home", X_Erudition_Key=key) == 403
    without_a_server(s)


def check_a_tab_that_never_had_a_proof_sends_nothing_as_it_closes(site: Callable[..., Site]) -> None:
    """Its server took the link and ended before it proved itself."""
    s = site(shop, page_world)
    s.page.close()
    s.context.route("**/api/hello", lambda route: None)
    page = s.context.new_page()
    with page.expect_request("**/api/hello"):
        page.goto(s.new_link())
    assert page.evaluate("sessionStorage.getItem('key')")
    s.kill()
    theirs = StandIn(int(s.origin.rsplit(":", 1)[1]))
    page.reload()
    page.locator("#theirs").wait_for()
    page.wait_for_timeout(500)
    assert [path for path, _ in theirs.asked if path.startswith("/api/")] == [] and not theirs.got_a_key()
    theirs.close()


def check_a_server_that_does_not_know_the_login_ends_it(site: Callable[..., Site]) -> None:
    """One whose logins are gone, and one that knows it for an account that
    lost its access meanwhile."""
    s = site(ui_world.with_acme)
    theirs = s.open(s.new_link("acme"))
    s.kill()
    kept = s.vault / ".erudition/ui-logins.json"
    logins = json.loads(kept.read_text(encoding="utf-8"))
    kept.write_text(json.dumps([login for login in logins if login["account"] == "acme"]), encoding="utf-8")
    ui_world.break_lock(s.vault)
    s.start()
    come_back(s.page), come_back(theirs)
    s.page.get_by_text("This tab's login has ended. Run `erudition ui` again.").wait_for(timeout=2_000)
    assert s.page.evaluate("sessionStorage.getItem('key')") is None
    theirs.get_by_text("This account no longer has access.").wait_for(timeout=2_000)
    s.trouble[:] = [text for text in s.trouble if "403" not in text]
    without_a_server(s)


def check_two_accounts_tabs_come_back_as_themselves(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    theirs = s.beside("thread-bakery", "acme", at="#/")
    mine = s.beside(SHOP, at="#/")
    seen = [squeeze(tab.locator("#rail").inner_text()) for tab in (mine, theirs)]
    assert seen[0] != seen[1]
    s.kill()
    for tab in (mine, theirs):
        bar(tab, STOPPED).wait_for(timeout=7_000)
    s.start()
    for tab, before in zip((mine, theirs), seen, strict=True):
        tab.locator("#gone").wait_for(state="hidden", timeout=7_000)
        soon(tab, lambda tab=tab, before=before: squeeze(tab.locator("#rail").inner_text()) == before)
    without_a_server(s)


def loads(page: Page) -> list[str]:
    """Every time the page itself is asked for from now on."""
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url) if request.is_navigation_request() else None)
    return asked


@contextmanager
def another_version(s: Site, page: Page) -> Iterator[None]:
    """Another version runs from here on, and `page` learns of it at the end
    of the block: it asks every second, and would reload before a click."""
    held: list[Route] = []
    page.route("**/api/hello", held.append)
    s.kill()
    s.start("99.0.0")
    yield
    page.unroute("**/api/hello")
    for route in held:
        with maybe_given_up():
            route.continue_()


def check_another_version_reloads_the_page_once(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search")
    reloads = loads(page)
    s.kill()
    s.start("99.0.0")
    until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 8)
    page.wait_for_selector("#app[aria-busy=false]")
    page.wait_for_timeout(7_000)
    assert len(reloads) == 1 and page.url == f"{s.origin}/#/search" and not page.locator("#gone").is_visible()
    assert page.evaluate("document.querySelector('meta[name=version]').content") == "99.0.0"
    without_a_server(s)


def pressed_install(page: Page) -> None:
    page.get_by_role("button", name="Install", exact=True).click()
    page.get_by_role("button", name=f"Install {NEXT}", exact=True).click()


def check_a_server_that_an_install_takes_away_has_not_stopped(site: Callable[..., Site], shots: Path) -> None:
    """The tab that saw the install begin and hid its window says so in the
    bar, as calmly as it says that a new version waits, and on Home for as long as it runs. A
    server that doesn't come back is told of apart, in the bar and in the line."""
    here = Installed(site(shop, page_world), ready)
    s, page = here.s, here.tab("#/")
    says = page.locator("#needs .installing")
    pressed_install(page)
    page.locator("#steps").get_by_role("button", name="Hide").click()
    says.wait_for()
    assert says.inner_text() == INSTALLING and page.locator("#needs").get_by_text("ready to install").count() == 0
    shots_at(page, shots, "installing-home")
    go(page, "#/waiting")
    page.locator("#app .installing").get_by_text(INSTALLING).wait_for()

    s.kill()
    bar(page, INSTALLING).wait_for(timeout=7_000)
    assert "calm" in (page.locator("#gone").get_attribute("class") or "")
    shots_at(page, shots, "installing-bar")
    no_findings(page)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.locator("#capture-text").fill("Buy string")
    page.locator("#capture-text").press("Enter")
    toast(page, "Not added to the inbox: Erudition is being updated.").wait_for(timeout=12_000)
    assert page.get_by_text("doesn't answer").count() == 0

    s.context.clock.run_for(95_000)
    late = f"Erudition hasn't come back since the install of {NEXT} began. Run `erudition ui` again."
    bar(page, late).wait_for(timeout=7_000)
    page.locator("#app .installing").get_by_text(late).wait_for()
    assert "calm" not in (page.locator("#gone").get_attribute("class") or "")
    here.comes_back(NOW)
    page.locator("#gone").wait_for(state="hidden", timeout=7_000)
    without_a_server(s)


def check_a_tab_whose_server_an_install_took_away_asks_each_second(site: Callable[..., Site]) -> None:
    """The server is away for a second or two then. After the 90 seconds, and
    while the tab is hidden, it asks as seldom as any other."""
    here = Installed(site(shop, page_world), ready)
    s, page, asked = here.s, here.tab("#/"), list[str]()
    pressed_install(page)
    page.locator("#steps").get_by_role("button", name="Hide").wait_for()
    s.kill()
    page.on("request", lambda request: asked.append(request.url.removeprefix(s.origin)))
    come_back(page)
    page.locator("#steps").get_by_text("This page comes back by itself.").wait_for()

    def asks_in(seconds: int) -> int:
        asked.clear()
        for _ in range(seconds):
            s.context.clock.run_for(1_000)
            page.wait_for_timeout(60)
        return asked.count("/api/hello")

    assert 18 <= asks_in(20) <= 22
    page.evaluate(SEE, False)
    assert asks_in(30) <= 2, "a hidden tab asks each second"
    page.evaluate(SEE, True)
    s.context.clock.run_for(60_000)
    bar(page, f"Erudition hasn't come back since the install of {NEXT} began. Run `erudition ui` again.").wait_for()
    assert 3 <= asks_in(20) <= 5, "it asks each second for good"
    without_a_server(s)


def check_no_answer_to_the_install_button_is_said_until_the_server_is_back(site: Callable[..., Site]) -> None:
    here = Installed(site(shop, page_world), ready)
    page = here.tab()
    page.get_by_role("button", name="Install", exact=True).click()
    here.s.kill()
    page.get_by_role("button", name=f"Install {NEXT}", exact=True).click()
    said = page.locator("#app .update").get_by_text("Erudition doesn't answer.")
    said.wait_for()
    here.comes_back(NOW)
    page.locator("#gone").wait_for(state="hidden", timeout=7_000)
    said.wait_for(state="detached", timeout=3_000)
    says_update(page, f"Erudition {NEXT} is ready to install.")
    page.get_by_role("button", name="Install", exact=True).wait_for()
    assert here.machine.ran() == []
    without_a_server(here.s)


def check_health_says_its_version_before_the_vault_is_read(site: Callable[..., Site], shots: Path) -> None:
    """As after an update: a server that has just started takes seconds."""
    s, held = site(shop, page_world), []
    s.page.route("**/api/home*", held.append)
    s.page.goto(f"{s.origin}/#/health")
    s.page.reload()
    line = s.page.locator("#health").get_by_text(f"This page runs Erudition {ui.erudition.__version__}.")
    line.wait_for()
    shots_at(s.page, shots, "health-early")
    s.page.unroute("**/api/home*")
    for route in held:
        with maybe_given_up():
            route.continue_()
    s.page.get_by_role("heading", name="Machines").wait_for()
    assert line.count() == 0


def check_a_reload_that_takes_its_time_is_asked_for_once(site: Callable[..., Site]) -> None:
    """The document lives on until the next one comes, and what brought the
    reload comes again meanwhile: the timer, and each answer of the server.
    One that somebody stops, as with Esc, is asked for again."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/search")
    reloads, held = loads(page), []
    page.route(f"{s.origin}/", held.append)
    s.kill()
    s.start("99.0.0")
    until(lambda: page.wait_for_timeout(50) or bool(held), 8)
    page.wait_for_timeout(3_000)
    assert len(reloads) == 1, reloads

    s.context.new_cdp_session(page).send("Page.stopLoading")
    until(lambda: page.wait_for_timeout(50) or len(held) == 2, 12)
    held[1].continue_()
    page.wait_for_selector("#app[aria-busy=false]")
    page.wait_for_timeout(1_500)
    assert len(reloads) == 2 and not page.locator("#gone").is_visible()
    without_a_server(s)


def check_another_version_waits_for_text_that_is_not_saved(site: Callable[..., Site], shots: Path) -> None:
    """An open edit, a line typed for the inbox, then on its way there. Each is
    saved by the new server before the reload."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    version = 98

    def comes_back_as_another_version() -> list[str]:
        nonlocal version
        version += 1
        reloads = loads(page)
        s.kill()
        s.start(f"{version}.0.0")
        bar(page, UPDATED).wait_for(timeout=7_000)
        page.wait_for_timeout(2_500)
        assert not reloads, "it reloaded over text that isn't saved"
        return reloads

    def reloaded(reloads: list[str]) -> None:
        until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 9)
        page.wait_for_selector("#app[aria-busy=false]")
        assert not page.locator("#gone").is_visible()

    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Write this down")
    reloads = comes_back_as_another_version()
    page.screenshot(path=shots / "updated.png")
    no_findings(page)
    page.keyboard.press("Enter")
    reloaded(reloads)
    assert "Write this down" in note_of(s)

    page.locator("#capture-text").fill("Buy string")
    reloads = comes_back_as_another_version()
    page.locator("#capture-text").press("Enter")
    page.wait_for_timeout(2_000)
    assert not reloads, "its undo time isn't over"
    reloaded(reloads)
    inbox = [path.read_text(encoding="utf-8") for path in s.vault.rglob("*.md") if "Buy string" in path.read_text(encoding="utf-8")]
    assert len(inbox) == 1 and inbox[0].count("Buy string") == 1
    without_a_server(s)


def waits_as_another_version(s: Site, page: Page, version: str = "99.0.0") -> list[str]:
    """The server comes back as `version` while something isn't saved: the
    page says so and stays. What it is asked for from then on."""
    reloads = loads(page)
    s.kill()
    s.start(version)
    come_back(page)
    bar(page, UPDATED).wait_for(timeout=2_000)
    page.wait_for_timeout(1_500)
    assert not reloads, "it reloaded over text that isn't saved"
    return reloads


def reloads_once(page: Page, reloads: list[str]) -> None:
    until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 9)
    page.wait_for_selector("#app[aria-busy=false]")
    assert not page.locator("#gone").is_visible()


def check_another_version_waits_for_what_a_compaction_should_keep(site: Callable[..., Site]) -> None:
    """Also while another view is shown, which has no such field."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    keep = page.get_by_role("textbox", name="What the compaction should keep, if anything")
    keep.fill("the oven measurements")
    go(page, "#/search")
    reloads = waits_as_another_version(s, page)
    page.go_back()
    assert keep.input_value() == "the oven measurements"
    keep.fill("")
    reloads_once(page, reloads)
    without_a_server(s)


def check_another_version_waits_for_a_field_that_is_being_typed_in(site: Callable[..., Site]) -> None:
    """Any field but the search field, whose text is in the address. A
    setting is saved when its field is left, and one that was refused stays."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/settings/home")
    lines = page.get_by_role("spinbutton", name="Lines in Today")
    lines.fill("17")
    reloads = waits_as_another_version(s, page)
    lines.press("Tab")
    left = time.monotonic()
    reloads_once(page, reloads)
    assert lines.input_value() == "17" and time.monotonic() - left > 0.9, "it doesn't wait until the setting is sent"

    go(page, "#/settings/appearance")
    colour = page.get_by_role("textbox", name="Accent as a hex colour")
    colour.fill("#8458d")
    colour.press("Tab")
    reloads = waits_as_another_version(s, page, "100.0.0")
    colour.fill("#8458d8")
    colour.press("Tab")
    reloads_once(page, reloads)
    assert colour.input_value() == "#8458d8"

    page.locator("#q").fill("oven")
    page.wait_for_url("**/#/search/oven")
    reloads = loads(page)
    s.kill()
    s.start("101.0.0")
    come_back(page)
    reloads_once(page, reloads)
    assert page.locator("#q").input_value() == "oven"
    without_a_server(s)


def check_a_field_that_only_has_the_focus_holds_no_reload(site: Callable[..., Site]) -> None:
    """Nobody typed in it, so there is nothing to keep. What is typed in it
    then does hold the next one."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/settings/home")
    page.get_by_role("spinbutton", name="Lines in Today").focus()
    reloads = loads(page)
    s.kill()
    s.start("99.0.0")
    come_back(page)
    soon(page, lambda: len(reloads) == 1)
    without_a_server(s)


def check_a_word_that_narrows_the_memories_goes_through_the_reload(site: Callable[..., Site]) -> None:
    """It stands in the address, so it holds up no reload and is there after it."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/memories")
    box = page.get_by_label("Show only memories with this text")
    box.press_sequentially("oven")
    narrowed = inner_texts(page.locator(".memory summary b"))
    reloads = loads(page)
    s.kill()
    s.start("99.0.0")
    come_back(page)
    soon(page, lambda: len(reloads) == 1)
    page.locator(".memory").first.wait_for()
    assert box.input_value() == "oven" and inner_texts(page.locator(".memory summary b")) == narrowed
    without_a_server(s)


def check_a_click_that_meets_another_version_keeps_its_undo(site: Callable[..., Site]) -> None:
    """The server was replaced since the tab last asked. The page reloads for
    it once the click was answered and its Undo is gone."""
    s = site(shop, page_world)
    tools = s.vault.parent / "home/.claude/projects/-code-garden/memory/tools.md"
    page = s.beside(SHOP, at="#/memories")
    memory(page, "Garden tools").locator("summary").click()
    page.get_by_role("button", name="Delete").click()
    sure = page.get_by_role("button", name="Delete", exact=True)
    sure.wait_for()
    reloads = loads(page)
    page.route("**/api/memories/delete", lambda route: (time.sleep(1), route.continue_()))
    with another_version(s, page):
        sure.click()
    undo = page.locator("#toasts").get_by_role("button", name="Undo")
    undo.wait_for()
    assert not tools.exists() and not reloads, reloads
    undo.click()
    soon(page, lambda: tools.exists() and len(reloads) == 1)
    without_a_server(s)


def check_another_version_waits_while_a_draft_is_being_saved(site: Callable[..., Site]) -> None:
    """Its undo time is over, so the message has no button, and the server
    hasn't answered yet."""
    s = reviewing(site)
    reloads, held = loads(s.page), []
    s.page.route("**/api/drafts", held.append)
    with another_version(s, s.page):
        draft(s, "Labelled").get_by_role("button", name="Approve").click()
    until(lambda: s.page.wait_for_timeout(50) or bool(held), 9)
    toast(s.page, "Saving")
    s.page.wait_for_timeout(1_500)
    assert not reloads and bar(s.page, UPDATED).is_visible() and s.page.locator("#toasts button").count() == 0
    held[0].continue_()
    reloads_once(s.page, reloads)
    s.page.wait_for_selector("#needs .item")
    assert draft(s, "Labelled").count() == 0
    without_a_server(s)


def bars_shown(page: Page) -> Callable[[], list[str]]:
    """What the bar said since then, however short it stood there."""
    page.evaluate("""() => { const bar = document.getElementById("gone"); window.said = [];
        new MutationObserver(() => { if (bar.checkVisibility()) window.said.push(bar.innerText); }).observe(bar, {attributes: true, childList: true}); }""")
    return lambda: page.evaluate("window.said.splice(0)")


def check_another_version_asks_only_for_a_text_that_can_be_saved(site: Callable[..., Site]) -> None:
    """The draft was settled elsewhere, so nothing takes its text any more: the
    bar doesn't ask for it, here or in another view, nor while somebody types
    on in it or leaves another field, and the page keeps it."""
    for settled_after in (False, True):
        s = reviewing(site)
        page = s.page
        draft(s, "Labelled").get_by_role("button", name="Edit").click()
        page.get_by_label("What happened").press_sequentially("In my words: ")
        typed, reloads = page.get_by_label("What happened").input_value(), loads(page)
        with another_version(s, page):
            pass
        bar(page, UPDATED).wait_for()
        if settled_after:
            page.get_by_role("button", name="Save and approve").click()
            go(page, "#/search")
        pending.resolve_pending(s.vault, load_interface(s.vault, load_manifest(s.vault)), ["d2"], today=ui_world.NOW.date())
        if settled_after:
            page.clock.fast_forward(UNDO_MS + 100)
            toast(page, "Already handled elsewhere: “Labelled the photos”.")
        else:
            page.locator("#needs").get_by_role("button", name="Cancel").focus()
            page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
        page.locator("#gone").wait_for(state="hidden", timeout=9_000)
        shown = bars_shown(page)
        if not settled_after:
            page.get_by_label("What happened").press_sequentially(" and more", delay=100)
            page.keyboard.press("Tab")
            typed = page.get_by_label("What happened").input_value()
            page.wait_for_timeout(1_500)
            assert not shown(), "it asks for the text that somebody types on in"
        page.locator("#q").press_sequentially("beds")
        page.keyboard.press("Tab")
        page.wait_for_timeout(1_500)
        assert not shown(), "it asks as another field is left"

        page.locator("#capture-text").fill("Buy string")
        bar(page, UPDATED).wait_for()
        page.locator("#capture-text").fill("")
        page.locator("#gone").wait_for(state="hidden", timeout=9_000)
        page.wait_for_timeout(1_500)
        assert not reloads and not page.locator("#gone").is_visible(), reloads
        go(page, "#/")
        assert page.get_by_label("What happened").input_value() == typed
        page.locator("#needs").get_by_role("button", name="Close").click()
        reloads_once(page, reloads)
        without_a_server(s)


def check_another_version_asks_for_a_text_whose_field_came_back(site: Callable[..., Site]) -> None:
    """A thread that couldn't be loaded isn't gone, and one that couldn't be
    compacted for a while can be again."""
    s = site(shop, page_world)
    page = s.page
    keep = page.get_by_role("textbox", name="What the compaction should keep, if anything")
    keep.fill("the oven measurements")
    gone = page.get_by_text("This is gone. Your text is still here to copy.")
    page.route("**/api/thread", lambda route: route.abort())
    page.evaluate(f"location.hash = '#/thread/{SHOP}'")
    page.get_by_text("This thread couldn't be loaded.").wait_for(timeout=3_000)
    assert keep.input_value() == "the oven measurements" and gone.count() == 0
    page.unroute("**/api/thread")
    page.get_by_role("button", name="Try again").click()
    form = page.locator("form.compact")
    form.wait_for()

    can = [False]
    answers(page, "/api/thread", lambda said: said["context"].update(compact=can[0] and said["context"]["compact"]))
    poll(page)
    gone.wait_for()
    can[0] = True
    poll(page)
    form.wait_for()
    reloads = waits_as_another_version(s, page)
    assert keep.input_value() == "the oven measurements"
    keep.fill("")
    reloads_once(page, reloads)
    without_a_server(s)
    s.trouble[:] = [text for text in s.trouble if "ERR_FAILED" not in text]


def check_another_version_waits_for_no_list_that_is_only_looked_at(site: Callable[..., Site]) -> None:
    """Its server can take long over them, and the next page asks again."""
    s = site(shop, page_world)
    page, held = s.beside(SHOP), []
    page.route("**/api/memories", held.append)
    page.route("**/api/memory-tidy", held.append)
    page.evaluate("location.hash = '#/memories'")
    until(lambda: page.wait_for_timeout(50) or len(held) == 2, 5)
    reloads = loads(page)
    with another_version(s, page):
        pass
    until(lambda: page.wait_for_timeout(50) or len(reloads) == 1, 9)
    page.unroute_all(behavior="ignoreErrors")
    without_a_server(s)


def check_a_tab_that_waits_to_reload_stays_while_no_server_runs(site: Callable[..., Site]) -> None:
    """The text is given up while the server is gone again: a reload then
    would leave the browser's own error page. Once the first version runs
    again there is nothing to reload for."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator("#capture-text").fill("Buy string")
    s.kill()
    s.start("99.0.0")
    bar(page, UPDATED).wait_for(timeout=7_000)
    reloads = loads(page)
    s.kill()
    come_back(page)
    bar(page, STOPPED).wait_for(timeout=2_000)
    page.locator("#capture-text").fill("")
    page.wait_for_timeout(1_500)
    assert not reloads, "it reloaded without a server"
    s.start()
    page.locator("#gone").wait_for(state="hidden", timeout=7_000)
    page.wait_for_timeout(1_500)
    assert not reloads and not page.locator("#gone").is_visible()
    without_a_server(s)


def check_another_version_waits_for_a_draft_in_its_undo_time(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    reloads = loads(s.page)
    with another_version(s, s.page):
        draft(s, "Labelled").get_by_role("button", name="Approve").click()
    come_back(s.page)
    bar(s.page, UPDATED).wait_for(timeout=2_000)
    s.page.wait_for_timeout(2_000)
    assert not reloads
    until(lambda: s.page.wait_for_timeout(50) or len(reloads) == 1, 9)
    s.page.wait_for_selector("#needs .item")
    assert draft(s, "Labelled").count() == 0
    without_a_server(s)


def check_a_reload_keeps_it_and_a_closed_tab_stops_it(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert not s.ended(12), "a reload stopped the server"
    second = s.open(s.new_link())
    close_tab(s.page)
    assert not s.ended(12), "closing one of two tabs stopped the server"
    ends_with(s, second)


def check_a_login_is_for_one_tab(site: Callable[..., Site]) -> None:
    s = site(normal)
    assert s.page.url == f"{s.origin}/", "the address still holds the token"
    s.page.reload()
    s.page.wait_for_selector("#needs .item")
    given: list[str] = []
    s.context.on("response", lambda answer: given.append(answer.url)
                 if "/api/" in answer.url and answer.status == 200 and answer.frame.page != s.page else None)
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
    assert theirs.evaluate("Object.keys(sessionStorage).filter(name => ['key', 'look'].includes(name))") == []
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
    with page.expect_response("**/api/changes"):
        pass
    with page.expect_request("**/api/changes", timeout=500):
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
    page.locator(".home", has_text="Garden").wait_for()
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
    ends_with(s, s.page)


def check_a_new_link_in_a_logged_in_tab_replaces_its_login(site: Callable[..., Site]) -> None:
    s = site(normal)
    before = s.page.evaluate("sessionStorage.getItem('key')")
    s.page.wait_for_function("sessionStorage.getItem('look')")
    s.page.route("**/api/look", lambda route: route.fulfill(status=500, json={"error": "gone"}))
    s.page.goto(s.new_link())
    s.page.wait_for_function("before => ![null, before].includes(sessionStorage.getItem('key'))", arg=before)
    s.page.wait_for_selector("#needs .item")
    assert s.page.url == f"{s.origin}/" and s.page.evaluate("sessionStorage.getItem('look')") is None, "the look of the login before"
    s.page.unroute("**/api/look")
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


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
    page.locator("#bar").get_by_role("link", name="Home").click()
    page.get_by_role("link", name="Plan the beds").click()
    title(page, "Plan the beds")
    page.go_back()
    title(page, "Tuesday 10 March")
    page.get_by_role("link", name="Back to the thread").click()
    title(page, "Order form and prices")
    assert page.url == f"{s.origin}/#/thread"
    page.reload()
    title(page, "Order form and prices")
    page.locator(".change").wait_for()
    page.get_by_role("link", name="Oven").first.click()
    read_on(page)
    title(page, "Oven")
    page.locator("#bar").get_by_role("link", name="Thread").click()
    title(page, "Order form and prices")
    assert page.evaluate("document.activeElement.textContent") == "Oven", "the focus isn't on the link that was followed"


def check_reduced_motion_moves_nothing(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    for at in ("", "#/", f"#/note/{OVEN}"):
        if at:
            go(page, at)
        assert page.evaluate(MOVING) == [], at or "thread"


def check_the_motion_setting_reduced_moves_nothing(site: Callable[..., Site]) -> None:
    """The system asks for motion, the account's setting says Reduced: the
    bar, a new view and the controls move nothing (09's report). Set from
    Settings, it holds at once, without a reload."""
    def reduced(vault: Path) -> None:
        shop(vault)
        threadpage.save_settings(vault, "personal", {"motion": "reduced"})

    s = site(reduced, page_world, reduced_motion="no-preference")
    page = s.beside(SHOP)
    page.locator(".thread-panel .bar").wait_for()
    for at in ("", "#/", f"#/note/{OVEN}"):
        if at:
            go(page, at)
        assert page.evaluate(MOVING) == [], at or "thread"
    go(page, "#/settings/appearance")
    page.get_by_role("radio", name="On").check()
    soon(page, lambda: page.evaluate(MOVING) != [])
    page.get_by_role("radio", name="Reduced").check()
    soon(page, lambda: page.evaluate(MOVING) == [])


def check_the_motion_setting_holds_before_the_server_answers(site: Callable[..., Site]) -> None:
    """A reload paints this tab's kept look before `/api/look` answers, the
    Motion setting with the colours: with the server's answer refused, the
    account's Reduced still holds."""
    def reduced(vault: Path) -> None:
        shop(vault)
        threadpage.save_settings(vault, "personal", {"motion": "reduced"})

    s = site(reduced, page_world, reduced_motion="no-preference")
    page = s.beside(SHOP)
    page.locator(".thread-panel .bar").wait_for()
    page.route("**/api/look", lambda route: route.fulfill(status=500, json={"error": "gone"}))
    page.reload()
    page.locator(".thread-panel .bar").wait_for()
    assert page.evaluate("document.documentElement.dataset.motion") == "reduced"
    assert page.evaluate(MOVING) == [], page.evaluate(MOVING)
    page.unroute("**/api/look")
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


def check_with_motion_everything_settles(site: Callable[..., Site]) -> None:
    """Motion on: the bar fills to its size, a fold opens to show its notes,
    and a new view is fully there, each within half a second of its end."""
    s = site(shop, page_world, reduced_motion="no-preference")
    page = s.beside(SHOP)
    page.locator(".thread-panel .bar").wait_for()
    assert page.evaluate(MOVING) != [], "nothing moves"
    page.locator(KNOWN).wait_for(timeout=12_000)
    page.wait_for_timeout(900)
    drawn = page.evaluate("[...document.querySelectorAll('.thread-panel .bar > i')].map(part => part.getBoundingClientRect()).map(b => [b.left, b.right])")
    used = (drawn[4][1] - drawn[0][0]) / (drawn[-1][1] - drawn[0][0])
    assert abs(used - 88.5 / 200) < 0.02, f"{used:.0%} of the bar is filled"
    page.locator("summary", has_text="Read 4 notes").click()
    page.wait_for_timeout(500)
    assert inner_texts(page.locator("#story details a")) == ["Beds", "Garden", "Oven", "Bakery"]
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
    """Every free text of every answer, on every view and in the rail:
    markup, an address that runs a script, then one word of 500 characters,
    still wider than any width the page is drawn at (01 §6: 10,000 cost 175 s
    in Chromium's layout and tested nothing more). The tags and attributes in
    `odd` are ones the server never sends: they stand in for a server that
    lets one through."""
    odd = [["script", {}, ["alert(1)"]], ["iframe", {"src": "https://evil.example"}, []], ["a", {"href": "javascript:alert(1)"}, ["go"]],
           ["p", {"onclick": "alert(1)", "style": "position:fixed"}, ["words"]], ["image", {"path": "https://evil.example/x.png", "alt": EVIL}, []]]
    s = site(shop, page_world)
    for text in (f"{EVIL}<script>alert(1)</script>", "javascript:alert(1)", "w" * 500):
        page = s.beside(SHOP)
        for path in ("home", "thread", "active", "note", "search", "memories", "objectives"):
            def change(said: dict, path: str = path, text: str = text) -> None:
                if path == "home":
                    said["rail"] = json.loads(json.dumps(RAIL))
                for key, value in said.items():
                    said[key] = value if key in KEPT and isinstance(value, str) else poisoned(value, text)
                if path == "note":
                    said["blocks"] += odd
                    said["properties"] = [["type", "project"], [text, text]]
            answers(page, f"/api/{path}", change)
        for at in ("#/", "#/thread", f"#/note/{OVEN}", "#/search/oven", "#/memories", "#/health", "#/log"):
            go(page, at)
            page.wait_for_timeout(600)
            if page.get_by_role("button", name="Show what fills it").count():
                page.get_by_role("button", name="Show what fills it").click()
            page.evaluate("for (const el of document.querySelectorAll('details')) el.open = true")
            assert page.locator("body :is(script, iframe, object, [onerror], [onclick])").count() == 0, at
            assert page.locator("a[href^='javascript'], #app [style*=fixed]").count() == 0, at
            assert text[:40] in (page.locator("#app").text_content() or ""), f"{at} shows none of it"
            assert text[:40] in (page.locator("#rail").text_content() or ""), f"{at}: the rail shows none of it"
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                fits(page, at)
        page.close()
    s.trouble[:] = [text for text in s.trouble if not re.search(r"\b40[04]\b", text)]


# --- the frame every view sits in (v17/04) ------------------------------------

ROUTES = {"home": "#/", "thread": "#/thread", "note": f"#/note/{OVEN}", "search": "#/search/oven", "memories": "#/memories",
          "log": "#/log", "health": "#/health", "waiting": "#/waiting", "objectives": "#/objectives",
          "settings": "#/settings", "project": f"#/project/{BAKERY}"}
NAV = ["Home", "Memories", "Log", "Health", "Settings"]
TITLE = re.compile(r"^(Near limit · )?(\(\d+\) )?Erudition( · .+)?$")
ASKED_HOME = re.compile(r"/api/home(\?poll=1)?$")
"""`/api/home` as a view asks it, or as the rail polls it."""


def check_an_unknown_address_keeps_it_and_says_so(site: Callable[..., Site]) -> None:
    """F9: not Home under the wrong address, and a tab title of its own."""
    s = site(normal)
    for at in ("#/nowhere", "#/nowhere/at/all?x=1", "#/Thread"):
        go(s.page, at)
        s.page.get_by_role("heading", name="No such page").wait_for()
        assert s.page.url == f"{s.origin}/{at}", s.page.url
        assert TITLE.match(s.page.title()) and s.page.title().endswith("Erudition · No such page"), s.page.title()
        s.page.locator("#app").get_by_role("link", name="Home").click()
        title(s.page, "Tuesday 10 March")
        assert s.page.url == f"{s.origin}/#/"


def check_every_route_has_its_own_tab_title(site: Callable[..., Site]) -> None:
    """Every route 04 registers answers, none of the stubs throws (the world
    fails on any page error), and no two views share a tab title."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    seen: dict[str, str] = {}
    for name, at in ROUTES.items():
        go(page, at)
        seen[name] = page.title()
        assert TITLE.match(seen[name]), (name, seen[name])
        assert (" · " in seen[name]) == (name != "home"), (name, seen[name])
    print(f"  titles: {json.dumps(seen)}")
    assert len(set(seen.values())) == len(seen), seen
    not_found(s)


def check_the_rails_current_item_follows_the_route(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    railed(s.context)
    page = s.beside(SHOP)
    for at, current in (("#/", "Home"), ("#/memories", "Memories"), ("#/log", "Log"), ("#/health", "Health"), ("#/settings", "Settings"),
                        (f"#/project/{BAKERY}", "Bakery"), ("#/thread", None), (f"#/note/{OVEN}", None), ("#/search/oven", None)):
        go(page, at)
        page.locator("#rail .projects a").first.wait_for()
        marked = page.locator("#rail [aria-current=page]")
        assert marked.count() == (1 if current else 0), (at, inner_texts(marked))
        if current:
            assert marked.locator(".name").inner_text() == current, (at, marked.inner_text())


def check_the_banner_leads_home(site: Callable[..., Site], shots: Path) -> None:
    """From any view, by mouse and by keyboard. In the menu under 900 px it
    closes it, as a place does, also when Home is shown already."""
    s = site(shop, page_world)
    railed(s.context)
    page = s.beside(SHOP)
    banner = page.locator("#rail").get_by_role("link", name="Erudition", exact=True)
    for at in ("#/memories", f"#/project/{BAKERY}", "#/thread"):
        go(page, at)
        banner.click()
        page.wait_for_url("**/#/")
        soon(page, lambda: inner_texts(page.locator("#rail [aria-current=page] .name")) == ["Home"])
    go(page, "#/log")
    banner.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/#/")
    banner.hover()
    assert banner.evaluate("el => getComputedStyle(el).textDecorationLine") == "none"
    page.screenshot(path=shots / "banner-hover.png", clip={"x": 0, "y": 0, "width": 240, "height": 150})
    page.set_viewport_size({"width": 400, "height": 900})
    for at in ("#/memories", "#/"):
        go(page, at)
        page.get_by_role("button", name="Menu", exact=True).click()
        banner.click()
        page.locator("#rail").wait_for(state="hidden")
        page.wait_for_url("**/#/")
        assert not page.evaluate("document.getElementById('main').inert"), at


def check_at_400_px_the_rail_is_behind_the_menu(site: Callable[..., Site], shots: Path) -> None:
    """T10: under 900 px the rail is a sheet the header band's menu opens;
    nothing scrolls sideways; Escape and a chosen place close it."""
    s = site(shop, page_world)
    railed(s.context)
    page = s.beside(SHOP)
    menu = page.get_by_role("button", name="Menu", exact=True)
    for width in (400, 899):
        page.set_viewport_size({"width": width, "height": 900})
        for at in ("#/", "#/thread", f"#/note/{OVEN}", "#/settings"):
            go(page, at)
            assert not page.locator("#rail").is_visible() and menu.is_visible(), (width, at)
            assert page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"), (width, at)
    page.set_viewport_size({"width": 400, "height": 900})
    menu.click()
    page.locator("#rail").wait_for()
    assert menu.get_attribute("aria-expanded") == "true" and page.evaluate("document.activeElement.id") == "q"
    fits(page, "the open menu")
    page.keyboard.press("Escape")
    page.locator("#rail").wait_for(state="hidden")
    assert menu.get_attribute("aria-expanded") == "false" and focused(page) == "rail menu"
    menu.click()
    page.locator("#rail").get_by_role("link", name="Memories").click()
    page.locator(".memory").first.wait_for()
    assert not page.locator("#rail").is_visible() and page.url.endswith("#/memories")
    page.set_viewport_size({"width": 900, "height": 900})
    assert page.locator("#rail").is_visible() and not menu.is_visible()


def check_the_sidebar_says_the_whole_version_at_every_width(site: Callable[..., Site], shots: Path) -> None:
    """v22/08, rule 2: as Health and Settings do, beside the name, on one line
    and whole. Under 900 px the sidebar is the menu's sheet."""
    s = site(shop, page_world)
    says = {"erudition": "0.25.0"}
    answers(s.context, "/api/home", lambda home: home.update(says))
    page = s.beside(SHOP, at="#/")
    version, name = page.locator("#version"), page.locator("#rail .brand-name")
    for given in ("0.25.0", "0.25.10", "10.25.10"):
        says["erudition"] = given
        poll(page)
        soon(page, lambda given=given: version.text_content() == given)
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            for width in (1280, 900, 560, 400):
                page.set_viewport_size({"width": width, "height": 900})
                if width < 900 and not page.locator("#rail").is_visible():
                    page.get_by_role("button", name="Menu", exact=True).click()
                page.locator("#rail").wait_for()
                inner = page.locator("#rail .rail-top").evaluate("el => el.getBoundingClientRect().right - parseFloat(getComputedStyle(el).paddingRight)")
                here, beside = version.bounding_box(), name.bounding_box()
                assert here and beside and here["x"] >= beside["x"] + beside["width"] + 4 and here["x"] + here["width"] <= inner + 0.5, (given, width, here, beside, inner)
                assert here["height"] < 24 and version.evaluate("el => el.scrollWidth <= el.clientWidth || getComputedStyle(el).display === 'inline'"), (given, width, here)
                if given == "0.25.10":
                    page.screenshot(path=shots / f"version-{width}-{scheme}.png")


def check_slash_focuses_search_at_every_width(site: Callable[..., Site]) -> None:
    s = site(normal)
    for width in (1280, 400):
        s.page.set_viewport_size({"width": width, "height": 900})
        s.page.evaluate("document.activeElement.blur()")
        s.page.keyboard.press("/")
        s.page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        assert s.page.evaluate("document.activeElement.id") == "q", width
        assert s.page.locator("#q").is_visible() and s.page.get_by_placeholder("Search notes").count() == 1


def check_the_skip_link_leads_to_the_view(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    for at in (f"#/note/{OVEN}", "#/health"):
        go(page, at)
        from_the_top(page)
        skip = page.get_by_role("link", name="Skip to the view")
        assert page.evaluate("document.activeElement.textContent") == "Skip to the view" and skip.is_visible(), at
        page.keyboard.press("Enter")
        assert page.url.endswith(at), page.url
        assert page.evaluate("document.querySelector('#app, #bar h1') && (document.getElementById('app').contains(document.activeElement) "
                             "|| document.activeElement.matches('#bar [data-k=title]'))"), (at, focused(page))
        page.keyboard.press("Tab")
        assert page.evaluate("document.getElementById('app').contains(document.activeElement)"), (at, focused(page))


def from_the_top(page: Page) -> None:
    """Tab as a fresh page takes it: from the start of the document, wherever
    the last focus was."""
    page.evaluate("(() => { const start = document.createElement('span'); start.id = 'start'; start.tabIndex = -1; document.body.prepend(start); start.focus(); })()")
    page.keyboard.press("Tab")
    page.evaluate("document.getElementById('start').remove()")


def tab_order(page: Page, stops: int = 40) -> list[str]:
    """What Tab reaches from the top of the page, until it enters the view."""
    order = []
    for stop in range(stops):
        if stop:
            page.keyboard.press("Tab")
        else:
            from_the_top(page)
        said = page.evaluate("""(() => { const el = document.activeElement;
            return [el.closest('#app') ? 'view' : el.closest('#rail') ? 'rail' : el.closest('#bar') ? 'band' : 'page',
                    (el.getAttribute('aria-label') || el.textContent || el.placeholder || el.id).trim().replace(/\\s+/g, ' ').slice(0, 40)]; })()""")
        order.append(f"{said[0]}: {said[1]}")
        if said[0] == "view":
            break
    return order


def check_the_shell_reads_well_in_both_appearances(site: Callable[..., Site], shots: Path) -> None:
    """Axe finds nothing serious in the frame, night and day, wide and as the
    open menu; the tab order goes skip link, rail, band, view."""
    for scheme, name in (("dark", "night"), ("light", "day")):
        s = site(shop, page_world, color_scheme=scheme)
        railed(s.context, waiting=2)
        page = s.beside(SHOP, at="#/")
        page.locator("#rail .projects a").first.wait_for()
        no_findings(page)
        order = tab_order(page)
        print(f"  tab order, {name}: {' → '.join(order)}")
        places = [stop.split(":")[0] for stop in order]
        assert places[0] == "page" and order[0].endswith("Skip to the view"), order
        assert places[1:] == sorted(places[1:], key=["rail", "band", "view"].index), order
        for at, view in (("#/", "home"), ("#/thread", "thread"), (f"#/project/{BAKERY}", "project"), ("#/settings", "settings")):
            go(page, at)
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(50)
                fits(page, f"{view} at {width}")
                page.screenshot(path=shots / f"ridge-{name}-{view}-{width}.png")
            page.set_viewport_size({"width": 1280, "height": 900})
        page.set_viewport_size({"width": 400, "height": 900})
        page.get_by_role("button", name="Menu", exact=True).click()
        page.locator("#rail").wait_for()
        no_findings(page)
        page.screenshot(path=shots / f"ridge-{name}-menu-400.png")
        s.close()


def check_the_tab_title_counts_what_waits(site: Callable[..., Site]) -> None:
    """D18, from `rail.counts` at each answer of `/api/home`; the view's own
    part stays after it."""
    s = site(shop, page_world)
    given = railed(s.context, waiting=0, near=0)
    page = s.beside(SHOP, at="#/")
    soon(page, lambda: page.title() == "Erudition")
    for counts, said in (({"waiting": 3}, "(3) Erudition"), ({"near": 1}, "Near limit · (3) Erudition"),
                         ({"waiting": 0}, "Near limit · Erudition"), ({"near": 0, "waiting": 3}, "(3) Erudition")):
        given["counts"].update(counts)
        poll(page)
        soon(page, lambda said=said: page.title() == said)
    go(page, "#/settings")
    assert page.title() == "(3) Erudition · Settings", page.title()


def check_the_rail_draws_its_names_without_its_data(site: Callable[..., Site]) -> None:
    """Before 05 lands `rail` is absent, and the route may fail: the rail
    still names its places and the view still loads. With the data it
    draws counts, projects and machines; no count is in the accent, and
    Health's carries its red dot (v18/01)."""
    s = site(shop, page_world)
    page = s.beside(SHOP, at="#/memories")
    rail = page.locator("#rail")

    def without_rail(route) -> None:
        """A poll still on its way when the check closes the page is dropped."""
        try:
            answer = route.fetch()
            route.fulfill(response=answer, json={key: value for key, value in answer.json().items() if key != "rail"})
        except PlaywrightError as error:
            if "disposed" not in str(error) and not page.is_closed():
                raise

    page.route(ASKED_HOME, without_rail)
    with page.expect_response(ASKED_HOME):
        poll(page)
    page.locator(".memory").first.wait_for()
    assert inner_texts(rail.locator(".places .name")) == NAV
    assert rail.locator(".places .count").count() == rail.locator(".projects, .machines").count() == 0
    page.unroute(ASKED_HOME)
    page.route(ASKED_HOME, lambda route: route.fulfill(status=500, json={"error": "disk full"}))
    with page.expect_response(ASKED_HOME):
        poll(page)
    page.locator(".memory").first.wait_for()
    assert inner_texts(rail.locator(".places .name")) == NAV
    page.unroute(ASKED_HOME)
    railed(page)
    poll(page)
    rail.locator(".projects a").first.wait_for()
    counts = said(rail.locator(".places a"))
    assert counts == ["home", "memories 3 new", "log 12 today", "health 2 to fix", "settings"], counts
    assert rail.locator(".places .count.accent").count() == 0
    assert rail.locator(".places a", has_text="Health").locator(".count .dot.accent").count() == 1
    projects = said(rail.locator(".projects li"))
    assert projects == ["b bakery 1 thread working 3 open", "g garden 1 thread idle 1 open"], projects
    machines = said(rail.locator(".machines li"))
    assert machines == ["this mac 2", "laptop, silent"], machines
    railed(page, log_today=0)
    poll(page)
    # A day with no Log lines shows no count, as Health with nothing to fix (10's critic).
    soon(page, lambda: said(rail.locator(".places a"))[2] == "log")
    assert said(rail.locator(".account"))[0].startswith("my-notes work account · reads 5 folders")
    rail.get_by_role("link", name="Bakery").click()
    title(page, "Bakery")
    assert page.url.endswith(f"#/project/{BAKERY}")
    s.trouble[:] = [text for text in s.trouble if "500" not in text]


# --- which form a view is drawn in: room.js ---------------------------------------

ROOM = """() => { const app = getComputedStyle(document.getElementById('app'));
  return document.getElementById('main').getBoundingClientRect().width - parseFloat(app.paddingLeft) - parseFloat(app.paddingRight); }"""
"""The width that the page gives a view: that of `#main` less the page's two sides (v25/07)."""


def with_room(page: Page, room: int, height: int = 900) -> None:
    """A window that leaves a view `room` px, with the sidebar where the page has it."""
    for _ in range(4):
        page.set_viewport_size({"width": round(room + page.evaluate(f"innerWidth - ({ROOM})()")), "height": height})
        page.wait_for_timeout(50)
        if page.evaluate(ROOM) == room:
            return
    raise AssertionError(f"no window leaves {room} px, the last one left {page.evaluate(ROOM)}")


def check_the_room_says_which_form_is_drawn(site: Callable[..., Site]) -> None:
    """v25/07, prd 1: from 1100 px of room on a view is drawn in its wide
    form. One that asked is drawn anew when the room crosses that, and only
    then, whichever way; one that never asked isn't."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    asks = "() => import('/room.js').then(room => room.isWide())"
    for room, is_wide in ((400, False), (1048, False), (1099, False), (1100, True), (1616, True)):
        with_room(page, room)
        assert page.evaluate(asks) is is_wide, room
    page.evaluate("""() => { const app = document.getElementById('app'), set = app.setAttribute.bind(app);
        app.setAttribute = (name, value) => { if (name === 'aria-busy' && new Error().stack.includes('/room.js')) window.drawn += 1; set(name, value); }; }""")

    def drawn_at(room: int, asked: bool = True, crosses: bool = False) -> int:
        page.evaluate(asks) if asked else None
        page.evaluate("window.drawn = 0")
        with_room(page, room)
        if crosses:
            soon(page, lambda: page.evaluate("drawn") > 0)
        page.wait_for_timeout(100)
        return page.evaluate("drawn")

    assert [drawn_at(room) for room in (1300, 1101, 1100)] == [0, 0, 0], "drawn without a crossing"
    times = [drawn_at(1099, crosses=True), drawn_at(1000), drawn_at(1100, crosses=True), drawn_at(1500)]
    assert times == [1, 0, 1, 0], times
    page.evaluate(asks)
    go(page, "#/health")
    page.wait_for_timeout(300)
    assert drawn_at(1000, asked=False) == 0 and drawn_at(1200, asked=False) == 0, "a view that has one form is drawn anew"
    page.evaluate(asks)
    times = [drawn_at(1000, asked=False, crosses=True), drawn_at(900, asked=False), drawn_at(1200, asked=False)]
    assert times == [1, 0, 0], f"a view that asked once and not again: {times}"


# --- the drawing every view shares: ridge.js -------------------------------------

DRAW = """async ([what, args, width, ground]) => {
  const ridge = await import('/ridge.js');
  let box = document.getElementById('drawn');
  if (!box) {
    box = document.body.appendChild(document.createElement('div'));
    box.id = 'drawn';
  }
  box.className = ground === 'panel' ? 'panel' : '';
  box.style.width = `${width}px`;
  box.replaceChildren(ridge[what](...args));
}"""


def draw(page: Page, what: str, args: list, width: int = 400, ground: str = "canvas") -> Locator:
    page.evaluate(DRAW, [what, args, width, ground])
    return page.locator("#drawn")


GROUPS = {"conversation": 441_000, "tools": 238_000, "servers": 61_000, "memory": 24_000, "system": 19_000}


def widths(box: Locator) -> list[tuple[str, float]]:
    return [(part, width) for part, width in box.evaluate(
        "box => [...box.querySelectorAll('.bar > *')].map(el => [el.dataset.part, el.getBoundingClientRect().width])")]


def check_the_bar_draws_the_data_to_a_pixel(site: Callable[..., Site]) -> None:
    s = site(normal)
    for ground in ("canvas", "panel"):
        box = draw(s.page, "bar", [GROUPS, 100_000, {"total": 1_000_000, "ground": ground}], 500)
        drawn = widths(box)
        assert [part for part, _ in drawn] == [*GROUPS, "free", "reserve"], drawn
        whole = box.locator(".bar").evaluate("el => el.getBoundingClientRect().width")
        room = whole - 2 * (len(drawn) - 1)
        for (part, width), tokens in zip(drawn, [*GROUPS.values(), 1_000_000 - sum(GROUPS.values()) - 100_000, 100_000], strict=True):
            assert abs(width - room * tokens / 1_000_000) <= 1, (ground, part, width, room * tokens / 1_000_000)
        assert abs(sum(width for _, width in drawn) - room) < 0.5, (drawn, room)
    box = draw(s.page, "bar", [{**GROUPS, "servers": 2_000}, 100_000, {"total": 1_000_000}], 300)
    assert dict(widths(box))["servers"] == 1, widths(box)
    box = draw(s.page, "bar", [None, 100_000, {"tokens": 500_000, "total": 1_000_000}], 300)
    assert [part for part, _ in widths(box)] == ["unknown", "free", "reserve"], widths(box)
    assert "what fills it isn't known yet" in (box.locator(".bar").get_attribute("aria-label") or "")


def said(where: Locator) -> list[str]:
    """Each element's words, in lower case: mono labels draw in capitals."""
    return [squeeze(text).lower() for text in inner_texts(where)]


def kilo(tokens: int) -> str:
    """format.js's `tokens` under a million: thousands, half up."""
    return f"{int(tokens / 1000 + 0.5)}k"


def local(stamp: str) -> str:
    """A stamp's HH:MM where the checks' browser lives."""
    return dt.datetime.fromisoformat(stamp).astimezone(ZoneInfo("Europe/Paris")).strftime("%H:%M")


START = dt.datetime(2026, 3, 10, 9, 12, tzinfo=dt.timezone.utc)


def grown(steps: int, idle_at: int | None = None, falls: tuple[int, ...] = ()) -> list:
    """`steps` points two minutes apart (nine hours apart at `idle_at`),
    growing, dropping to a tenth at each step in `falls`."""
    points, at, size = [], START, 20_000
    for step in range(steps):
        at += dt.timedelta(hours=9) if step == idle_at else dt.timedelta(minutes=2)
        size = size // 10 if step in falls else size + 2_500
        points.append([at.isoformat(), size])
    return points


INSIDE = """box => {
  const svg = box.querySelector('svg'), plot = box.querySelector('.plot').getBoundingClientRect(), to = svg.getScreenCTM();
  return [...box.querySelector('.line').points].map(point => point.matrixTransform(to))
    .filter(at => at.x < plot.left - 0.5 || at.x > plot.right + 0.5 || at.y < plot.top - 0.5 || at.y > plot.bottom + 0.5)
    .map(at => [Math.round(at.x - plot.left), Math.round(at.y - plot.top), Math.round(plot.width), Math.round(plot.height)]);
}"""


def check_every_ridge_point_is_inside_its_plot(site: Callable[..., Site]) -> None:
    """F12 and R6: one step, two, three hundred, and a nine-hour pause."""
    s = site(normal)
    for name, points in (("one", grown(1)), ("two", grown(2)), ("300", grown(300, falls=(150,))), ("idle", grown(40, idle_at=20))):
        for width, ground in ((400, "panel"), (260, "canvas")):
            box = draw(s.page, "ridge", [points, [], 900_000, {"ground": ground}], width, ground)
            assert box.evaluate("box => box.querySelector('.line').points.length") == len(points), name
            outside = box.evaluate(INSIDE)
            assert not outside, (name, width, outside[:5])
    idle = draw(s.page, "ridge", [grown(40, idle_at=20), [], 900_000, {}])
    xs = idle.evaluate("box => [...box.querySelector('.line').points].map(point => point.x)")
    steps = [b - a for a, b in zip(xs, xs[1:], strict=False)]
    assert max(steps) <= 3 * min(steps), f"the pause takes the plot: {max(steps):.1f} against {min(steps):.1f}"


MARKS = [{"at": grown(30)[at][0], "tokens": grown(30)[at][1], "label": label, "kind": kind} for at, label, kind in (
    (3, "Read 14 files · +96k", "step"), (4, "Test run · +41k", "step"), (5, "Compacted to 58k", "compaction"),
    (6, "Read 3 files · +12k", "step"), (28, "Wrote the plan · +8k", "step"))]


def check_no_two_ridge_labels_overlap(site: Callable[..., Site]) -> None:
    s = site(normal)
    for width in (400, 300):
        box = draw(s.page, "ridge", [grown(30), MARKS, 120_000, {"ground": "panel"}], width, "panel")
        boxes = box.evaluate("box => [...box.querySelectorAll('.label rect')].map(r => r.getBoundingClientRect()).map(b => [b.left, b.top, b.right, b.bottom])")
        assert len(boxes) >= 3, boxes
        clash = [(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:] if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
        assert not clash, (width, clash)
        whole = box.locator("svg").bounding_box()
        assert whole and all(b[0] >= whole["x"] - 0.5 and b[2] <= whole["x"] + whole["width"] + 0.5 for b in boxes), (boxes, whole)


def check_the_ridge_boxes_only_the_limit_compactions_and_now(site: Callable[..., Site]) -> None:
    """v18/03, the plan's S4: a step is a dot, named in its tip and in the
    text alternative; every mark keeps its dot."""
    s = site(normal)
    points = grown(30)
    for width in (400, 1280):
        box = draw(s.page, "ridge", [points, MARKS, 120_000, {"ground": "panel", "interactive": True}], width, "panel")
        kinds = box.evaluate("box => [...box.querySelectorAll('g.label')].map(g => g.getAttribute('class'))")
        assert sorted(kinds) == ["label compaction", "label limit", "label now"], (width, kinds)
        assert box.locator("circle.mark").count() == len(MARKS)
        alt = box.locator("svg").get_attribute("aria-label") or ""
        steps = ", ".join(f"{local(mark['at'])} {mark['label']}" for mark in MARKS if mark["kind"] == "step")
        assert alt.endswith(f"; the costliest steps: {steps}."), alt
        box.locator(".at").first.focus()
        assert MARKS[0]["label"] in box.locator(".tip").inner_text()


def check_the_ridge_tip_and_its_words(site: Callable[..., Site]) -> None:
    """The tip shows on hover and focus and is gone after Escape and after
    the focus leaves; the text alternative names the total, the limit and
    each compaction."""
    s = site(normal)
    page = s.page
    points = grown(60, falls=(20, 45))
    box = draw(page, "ridge", [points, MARKS[:2], 900_000, {"ground": "panel", "interactive": True}], 400, "panel")
    alt = box.locator("svg").get_attribute("aria-label") or ""
    falls = [(at, before, after) for (_, before), (at, after) in zip(points, points[1:], strict=False) if after < before / 2]
    assert len(falls) == 2
    expected = [f"now {kilo(points[-1][1])} of 900k", "compacts at 900k",
                *(f"compacted at {local(at)} from {kilo(before)} to {kilo(after)}" for at, before, after in falls)]
    for words in expected:
        assert words in alt, (words, alt)
    tip, dot = box.locator(".tip"), box.locator(".at").first
    dot.focus()
    assert tip.is_visible() and "Read 14 files" in tip.inner_text(), tip.inner_text()
    page.keyboard.press("Escape")
    assert not tip.is_visible(), "Escape left the tip"
    box.locator(".at").nth(1).focus()
    assert tip.is_visible() and "Test run" in tip.inner_text(), tip.inner_text()
    page.evaluate("document.activeElement.blur()")
    assert not tip.is_visible(), "the tip stayed after the focus left"
    box.locator(".at").last.hover()
    assert tip.is_visible() and "Now" in tip.inner_text(), tip.inner_text()
    page.mouse.move(0, 0)
    assert not tip.is_visible()
    still = draw(page, "ridge", [points, MARKS[:2], 900_000, {"ground": "panel"}], 400, "panel")
    assert still.locator(".at").count() == 0 and still.locator(".tip").count() == 0


def check_the_tip_is_styled_by_the_shared_sheet(site: Callable[..., Site]) -> None:
    """Home's panel draws the ridge too, so its tip's base style lives in
    style.css, not in a view's sheet (07's critic)."""
    s = site(normal)
    sheets = s.page.evaluate("""[...document.styleSheets].flatMap(sheet => [...sheet.cssRules]
        .filter(rule => rule.selectorText === '.tip').map(() => new URL(sheet.href).pathname))""")
    assert sheets == ["/style.css"], sheets


def check_the_nearest_ridge_mark_wins_the_hover(site: Callable[..., Site]) -> None:
    """Marks two minutes apart on a narrow ridge have overlapping hover
    areas: the pointer on a mark's dot, or nearer it than the next, shows
    that mark's label and the running total there (07's critic)."""
    s = site(normal)
    page = s.page
    points = grown(30)
    box = draw(page, "ridge", [points, MARKS[:2], 900_000, {"ground": "panel", "interactive": True}], 300, "panel")
    box.scroll_into_view_if_needed()
    dots = box.locator("circle.mark")
    tip = box.locator(".tip")
    for i, (mark, lean) in enumerate(((MARKS[0], 2), (MARKS[1], -2), (MARKS[0], 0), (MARKS[1], 0))):
        at = dots.nth(i % 2).bounding_box()
        assert at
        page.mouse.move(at["x"] + at["width"] / 2 + lean, at["y"] + at["height"] / 2)
        words = squeeze(tip.inner_text()) if tip.is_visible() else "no tip"
        assert mark["label"] in words and f"{local(mark['at'])} · {kilo(mark['tokens'])}" in words, (mark["label"], lean, words)
    page.mouse.move(0, 0)
    assert not tip.is_visible()
    untold = [{**mark, "tokens": None} for mark in MARKS[:2]]
    box = draw(page, "ridge", [points, untold, 900_000, {"ground": "panel", "interactive": True}], 400, "panel")
    box.locator(".at").first.focus()
    assert f"· {kilo(points[3][1])}" in box.locator(".tip").inner_text(), "a mark without tokens shows the running total at its point"


ROW = {"thread": "thread-shop", "title": "Order form and prices", "project": {"letter": "B", "name": "Bakery", "path": "01-Projects/Bakery/Bakery.md"},
       "machine": "This Mac", "state": "working", "since": "2026-03-10T09:12:00+01:00", "waiting_known": True, "tokens": 324_000,
       "compactions": 0, "compacts_at": 900_000, "share": 0.36, "near": False, "groups": {"conversation": 140_000, "tools": 90_000, "servers": 61_000, "memory": 14_000, "system": 19_000},
       "reserve": 100_000, "frees": 210_000, "turns_left": None, "ridge": None}


def check_a_thread_card_opens_its_thread(site: Callable[..., Site]) -> None:
    s = site(normal)
    box = draw(s.page, "threadCard", [ROW], 380)
    text = squeeze(box.inner_text()).lower()
    for words in ("b bakery · this mac", "order form and prices", "36%", "324k of 900k", "working"):
        assert words in text, (words, text)
    assert box.get_by_role("link", name="Order form and prices").get_attribute("href") == "#/thread/thread-shop"
    assert box.locator(".bar > *").count() == 7
    box = draw(s.page, "threadCard", [{**ROW, "share": None, "groups": None, "near": True, "state": "waiting"}], 380)
    text = squeeze(box.inner_text()).lower()
    assert "36%" not in text and "waiting on your answer" in text and box.locator("[data-part=unknown]").count() == 1, text


POLLED = re.compile(r"/api/home\?poll=1$")


def check_the_rail_polls_only_a_shown_tab_and_says_so(site: Callable[..., Site]) -> None:
    """Each `/api/home` call records a visit, so the rail's look every 30 s
    says it is a poll, and a hidden tab doesn't look at all. Headless
    Chromium never hides a tab: the check sets `document.hidden`, standing
    in for a tab in the background."""
    s = site(normal)
    go(s.page, "#/memories")
    asked: list[str] = []
    s.page.on("request", lambda request: asked.append(request.url) if "/api/home" in request.url else None)
    poll(s.page)
    soon(s.page, lambda: len(asked) == 1)
    s.page.wait_for_timeout(200)
    assert asked == [f"{s.origin}/api/home?poll=1"], asked
    s.page.evaluate("""for (const [name, value] of [['hidden', true], ['visibilityState', 'hidden']])
        Object.defineProperty(document, name, {configurable: true, get: () => value})""")
    asked.clear()
    for _ in range(3):
        poll(s.page)
    s.page.wait_for_timeout(300)
    assert asked == [], asked


def check_a_slow_rail_answer_doesnt_undo_a_newer_home(site: Callable[..., Site]) -> None:
    """The rail asked before Home did; its answer comes last and is older:
    the tab title keeps Home's count."""
    s = site(shop, page_world)
    given = railed(s.context, waiting=1)
    page = s.beside(SHOP, at="#/")
    soon(page, lambda: page.title() == "(1) Erudition")
    held: list[tuple[Route, object, dict]] = []
    older = json.loads(json.dumps(given))

    def hold(route: Route) -> None:
        if given["counts"]["waiting"] == 5:
            return route.fallback()
        got = route.fetch()
        held.append((route, got, {**got.json(), "rail": older}))
    page.route(POLLED, hold)
    poll(page)
    soon(page, lambda: bool(held))
    given["counts"]["waiting"] = 5
    with page.expect_response(re.compile(r"/api/home$")):
        come_back(page)
    soon(page, lambda: page.title() == "(5) Erudition")
    for route, got, document in held:
        with maybe_given_up():
            route.fulfill(response=got, json=document)  # type: ignore[arg-type]
    page.wait_for_timeout(300)
    assert page.title() == "(5) Erudition", page.title()


INSIDE_RAIL = "document.getElementById('rail').contains(document.activeElement)"


def check_the_open_menu_holds_the_focus_and_gives_it_back(site: Callable[..., Site]) -> None:
    """The sheet under 900 px is modal: Tab and Shift+Tab stay in it and the
    page behind is inert; Escape and the scrim give the focus back to the
    menu button, a chosen place to the new view's title."""
    s = site(shop, page_world)
    railed(s.context)
    page = s.beside(SHOP, at="#/")
    page.set_viewport_size({"width": 400, "height": 900})
    menu = page.get_by_role("button", name="Menu", exact=True)
    menu.click()
    page.locator("#rail").wait_for()
    assert page.evaluate("document.getElementById('main').inert && document.getElementById('skip').inert")
    for key in ("Tab", "Shift+Tab"):
        for _ in range(25):
            page.keyboard.press(key)
            assert page.evaluate(INSIDE_RAIL), (key, focused(page))
    page.locator("#scrim").click(position={"x": 380, "y": 450})
    page.locator("#rail").wait_for(state="hidden")
    assert focused(page) == "rail menu" and not page.evaluate("document.getElementById('main').inert")
    menu.click()
    page.locator("#rail").get_by_role("link", name="Memories").click()
    page.locator(".memory").first.wait_for()
    soon(page, lambda: focused(page) == "title")
    assert not page.evaluate("document.getElementById('main').inert || document.getElementById('skip').inert")
    menu.click()
    page.locator("#rail").get_by_role("link", name="Memories").click()
    page.locator("#rail").wait_for(state="hidden")
    soon(page, lambda: focused(page) == "title")


def check_the_rail_cuts_long_names_on_its_own_rules(site: Callable[..., Site]) -> None:
    """A long project or machine name ends in an ellipsis on the rail's own
    rules: with the thread view's stylesheet off, as a rewrite of it may
    leave it, the rail is unchanged and nothing spills sideways."""
    s = site(shop, page_world)
    given = json.loads(json.dumps(RAIL))
    given["projects"][0]["name"] = "The bakery's whole long project name " * 3
    given["machines"][0]["name"] = "A machine with a very long name indeed " * 3
    railed(s.context, given)
    page = s.beside(SHOP, at="#/")
    page.locator("#rail .projects a").first.wait_for()
    page.evaluate("document.querySelector('link[href=\"/thread.css\"]').disabled = true")
    for name in (page.locator("#rail .projects .name").first, page.locator("#rail .machines .name").first):
        assert name.evaluate("""el => { const style = getComputedStyle(el);
            return style.textOverflow === 'ellipsis' && style.whiteSpace === 'nowrap' && el.scrollWidth > el.clientWidth; }"""), name.inner_text()
    assert page.evaluate("document.getElementById('rail').scrollWidth <= document.getElementById('rail').clientWidth")


# --- v18/01: a quiet ground ---------------------------------------------------


def check_no_view_draws_a_grid_behind_it(site: Callable[..., Site]) -> None:
    """The ruler is the one divider (v18 D3)."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    for appearance in ("light", "dark"):
        page.emulate_media(color_scheme=appearance)
        for at in ("#/", "#/thread", f"#/project/{BAKERY}", "#/settings", "#/memories", "#/search/oven", f"#/note/{OVEN}", "#/log", "#/health"):
            go(page, at)
            assert page.evaluate("getComputedStyle(document.body).backgroundImage") == "none", (appearance, at)


def check_the_rails_counts_are_muted_and_health_carries_a_dot(site: Callable[..., Site]) -> None:
    """DIRECTION.md: counts and "new" are never red; what waits on you is,
    as Health's dot."""
    s = site(shop, page_world)
    rail = railed(s.context, new=3, health_to_fix=2)
    page = s.beside(SHOP)
    for at in ("#/", "#/health"):
        go(page, at)
        page.locator("#rail .places .count").first.wait_for()
        muted = role_color(page, "--text-muted")
        counts = page.locator("#rail .places .count")
        for n in range(counts.count()):
            assert style(counts.nth(n), "color") == muted, (at, counts.nth(n).inner_text())
        health = page.locator("#rail .places a", has_text="Health")
        assert health.locator(".count .dot.accent[aria-hidden=true]").count() == 1, (at, health.inner_html())
        assert style(health.locator(".count .dot.accent"), "backgroundColor") == role_color(page, "--accent")
    rail["counts"]["health_to_fix"] = 0
    poll(page)
    page.locator("#rail .places a", has_text="Health").locator(".count").wait_for(state="detached")
    assert page.locator("#rail .dot.accent").count() == 0


def check_new_in_the_log_is_in_the_text_colour(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    def first_new(said: dict) -> None:
        said["activity"]["days"][0]["projects"][0]["lines"][0]["new"] = True

    answers(s.context, "/api/home", first_new)  # type: ignore[arg-type]
    page = s.beside(SHOP, at="#/log")
    new = page.locator("#app .new").first
    new.wait_for()
    assert style(new, "color") == role_color(page, "--text")


# --- v18/05: red only where DIRECTION.md lets it be ---------------------------

WAITS, HERE, ACTION, PREVIEW, NEAR, RIDGE = ("what waits on you", "where you are", "the one action of a view", "a preview of the theme",
                                             "the fullness number of a thread near its limit", "the ridge line")
RED_ALLOWED: dict[str, str] = {
    "#bar dd.numeral.accent": f"{WAITS}: the Waiting tile's value",
    ".kind.accent, .item.question .kind": f"{WAITS}: a question's kind word",
    ".item.failed .kind": f"{WAITS}: a failure's kind word",
    ".bad, .bad *": f"{WAITS}: a failure's error text",
    "#rail .count .dot.accent": f"{WAITS}: Health's rail dot",
    ".state .dot.accent": f"{WAITS}: Home's \"Waiting on your answer\"",
    ".question": f"{WAITS}: the thread page's question border",
    ".first-wait": f"{WAITS}: the project view's first waiting item",
    ".settings-tabs a[aria-current=page]": f"{HERE}: Settings' current tab",
    ".graph .centre, .graph .ring": f"{HERE}: the links graph's current note",
    "button.main, a.main, a.button.filled": ACTION,
    ".tile.on": f"{ACTION}: the picked tile",
    ".swatches i, .sample, .sample *": f"{PREVIEW}: Settings' Appearance swatches and sample",
    ".numeral.big.accent": NEAR,
    ".ridge-plot .line, .ridge-plot line.limit, .ridge-plot circle.end": RIDGE,
    ".ridge-plot .label.limit *, .ridge-plot .label.now *": f"{RIDGE}: its COMPACTS AT and NOW labels",
    ".brand .mark rect": "the brand mark",
    ".counted p.accent, .counted li, .access-part > p.accent": "Settings' plan of access: what it opens, and what it found",
}
"""Each red DIRECTION.md's "What the accent may mark" permits: a selector the
red element matches, and the reason. Drawn by pseudo-elements or box
shadows, and so not walked: the rail's current-page edge (where you are), the
square before a section label, the newest timeline dot, the project's tile."""

ONE_ACTION = "#app button.main, #app a.main, #app a.button.filled"
RED_VIEWS = ("#/", "#/thread", f"#/project/{BAKERY}", *(f"#/settings/{tab}" for tab in ("appearance", "home", "context", "access", "machines", "about")),
             "#/memories", "#/search/oven", f"#/note/{OVEN}", "#/log", "#/health")


ALL_VIEWS = (*RED_VIEWS, "#/waiting", "#/objectives")
LABELS = """() => {
  const all = [...document.querySelectorAll('.mono')].filter(el => el.textContent.trim());
  const isPressed = el => el.matches('button, a');
  return {
    pressed: all.filter(isPressed).map(el => el.textContent.trim()),
    wrong: [...new Set(all.filter(el => !getComputedStyle(el).fontFamily.startsWith('"DM Mono"')).map(el => `${el.localName}.${el.className}: ${el.textContent.trim().slice(0, 40)}`))],
  };
}"""


def labels_of(page: Page) -> dict[str, list[str]]:
    """What of the page's mono labels can be `pressed`, and which of all of
    them have another face."""
    return page.evaluate(LABELS)


def check_a_small_label_has_one_face_whatever_it_is(site: Callable[..., Site]) -> None:
    """Text, a button or a link, in every view. The lists of a long project
    have a check of their own."""
    s = site(shop, page_world)
    railed(s.context)
    page = s.beside(SHOP)
    page.locator(KNOWN).wait_for(timeout=12_000)
    events = [{"kind": "logged", "at": f"2026-03-09T10:{59 - n}:00Z", "project": "Bakery", "what": f"Line {n}", "outcome": ""} for n in range(40)]
    ran = [{"kind": "command", "at": "2026-03-09T10:59:30Z", "said": "make bread", "failed": False}]
    answers(page, "/api/thread", lambda said: said.update(story={"events": events, "more": False, "commands": ran, "commands_more": 0}))
    wrong, pressed = {}, set[str]()

    def look(at: str) -> None:
        said = labels_of(page)
        pressed.update(said["pressed"])
        if said["wrong"]:
            wrong[at] = said["wrong"]

    for at in ALL_VIEWS:
        go(page, at)
        page.wait_for_timeout(150)
        look(at)
    go(page, "#/thread")
    for name in ("Show commands", "How it got here"):
        page.get_by_role("button", name=name).click()
        page.wait_for_timeout(300)
        look(name)
    assert {"All 40", "Hide commands", "How it got here", "What fills it", "Whole log"} <= pressed, pressed
    assert not wrong, "\n".join(f"{at}: {', '.join(labels)}" for at, labels in wrong.items())
    not_found(s)


def check_red_marks_only_what_direction_lets_it(site: Callable[..., Site]) -> None:
    """Every red on every view, night and day at 1280 px, is one
    DIRECTION.md names; a view holds at most one filled action."""
    s = site(shop, page_world)
    rail = json.loads(json.dumps(RAIL))
    rail["counts"].update(waiting=2, health_to_fix=2, near=1)
    asked = [{"kind": "question", "title": f"{title} is waiting on your answer", "question": words, "thread": thread, "project": "Bakery",
              "link": f"https://app.t3.codes/threads/env-page/{thread}", "detail": None, "note": None, "command": None}
             for thread, title, words in (("thread-z", "Plan the beds", "Water at dawn or at dusk?"), ("thread-y", "Price list", None))]

    def waiting_and_railed(home: dict) -> None:
        home["rail"] = rail
        if "items" not in home.get("waiting", {}):
            return
        home["waiting"]["items"][:0] = json.loads(json.dumps(asked))
        home["waiting"]["totals"]["question"] = home["waiting"]["totals"].get("question", 0) + len(asked)
        home["waiting"]["total"] += len(asked)

    answers(s.context, "/api/home", waiting_and_railed)  # type: ignore[arg-type]
    page = s.beside(SHOP, at="#/")
    page.set_viewport_size({"width": 1280, "height": 900})
    page.get_by_role("link", name="Open in T3 Code").first.wait_for()
    stray: list[str] = []
    for appearance in ("dark", "light"):
        page.emulate_media(color_scheme=appearance)
        for at in RED_VIEWS:
            go(page, at)
            page.wait_for_timeout(150)
            stray += [f"{appearance} {at}: {use['at']} ({use['red']})" for use in red_uses(page, RED_ALLOWED) if not use["allowed"]]
            actions = page.locator(ONE_ACTION).count()
            assert actions <= 1, f"{appearance} {at}: {actions} filled actions"
    assert not stray, "red outside DIRECTION.md's list:\n" + "\n".join(dict.fromkeys(stray))


# --- add to inbox (v19/01) ------------------------------------------------------

UNDO_MS = 6_000
ANSWER_503 = {"status": 503, "content_type": "application/json",
              "body": '{"error": "Another program is writing to the vault. Try again."}'}


def capture_field(page: Page) -> Locator:
    return page.get_by_label("Add to inbox", exact=True)


def add_line(page: Page, text: str) -> None:
    capture_field(page).fill(text)
    capture_field(page).press("Enter")


def inbox(s: Site) -> list[str]:
    """The line each captured note holds, in name order."""
    folder = s.vault / "00-Inbox"
    return [path.read_text(encoding="utf-8").split("---\n\n", 1)[1].rstrip("\n") for path in sorted(folder.glob("*.md"))]


def asked_captures(page: Page) -> list[dict]:
    """The body of each capture `page` sends from now on."""
    bodies: list[dict] = []
    page.on("request", lambda request: bodies.append(request.post_data_json) if request.url.endswith("/api/capture") else None)
    return bodies


def expected_trouble(s: Site, *words: str) -> None:
    """The browser logs each answer the check broke on purpose."""
    s.trouble[:] = [text for text in s.trouble if not any(word in text for word in words)]


def check_a_capture_waits_out_its_undo(site: Callable[..., Site]) -> None:
    s = site(normal)
    page, field = s.page, capture_field(s.page)
    add_line(page, "  ")
    add_line(page, "")
    page.wait_for_timeout(200)
    assert page.locator(".toast").count() == 0 and inbox(s) == []

    add_line(page, "Ask about the seeds")
    toast(page, "Added to inbox").wait_for()
    assert field.input_value() == "" and page.evaluate("document.activeElement.id") == "capture-text"
    toast(page, "Added to inbox").get_by_role("button", name="Undo").click()
    assert field.input_value() == "Ask about the seeds" and page.evaluate("document.activeElement.id") == "capture-text"
    page.clock.fast_forward(UNDO_MS + 1_000)
    page.wait_for_timeout(500)
    assert inbox(s) == [] and page.locator(".toast").count() == 0

    field.press("Enter")
    page.keyboard.type("and the pots")
    page.get_by_role("button", name="Undo").click()
    assert field.input_value() == "Ask about the seeds and the pots"
    field.press("Enter")
    page.clock.fast_forward(UNDO_MS + 100)
    soon(page, lambda: inbox(s) == ["Ask about the seeds and the pots"])
    page.wait_for_timeout(300)
    assert page.locator(".toast").count() == 0 and field.input_value() == ""


def check_undoing_a_capture_closes_the_peek_over_it(site: Callable[..., Site]) -> None:
    """The peek keeps the rail from the reader, and the line goes back there."""
    s = site(normal, page_world)
    page, field = s.page, capture_field(s.page)
    for width in (1280, 400):
        page.set_viewport_size({"width": width, "height": 900})
        go(page, "#/search/oven")
        hit = page.locator(".hit a", has_text="Oven").first
        hit.wait_for()
        if width == 400:
            page.get_by_role("button", name="Menu", exact=True).click()
        add_line(page, "Ask about the seeds")
        hit.click()
        page.get_by_role("dialog", name="Oven").wait_for()
        toast(page, "Added to inbox").get_by_role("button", name="Undo").click()
        assert page.locator("#peek").is_hidden() and page.evaluate("document.activeElement.id") == "capture-text", (width, focused(page))
        assert field.is_visible() and field.input_value() == "Ask about the seeds" and not page.evaluate("document.getElementById('rail').inert"), width
        page.keyboard.press("Escape")
        assert page.evaluate("document.getElementById('main').inert") is False, width


def check_a_second_capture_sends_the_first_at_once(site: Callable[..., Site]) -> None:
    s = site(normal)
    add_line(s.page, "First")
    add_line(s.page, "Second")
    soon(s.page, lambda: inbox(s) == ["First"])
    assert s.page.locator(".toast").count() == 1
    s.page.get_by_role("button", name="Undo").click()
    assert capture_field(s.page).input_value() == "Second"
    s.page.clock.fast_forward(UNDO_MS + 1_000)
    s.page.wait_for_timeout(300)
    assert inbox(s) == ["First"]


def check_a_slow_answer_leaves_what_is_typed(site: Callable[..., Site]) -> None:
    s = site(normal)
    page, held = s.page, []
    page.route("**/api/capture", held.append)
    add_line(page, "First")
    page.clock.fast_forward(UNDO_MS + 100)
    soon(page, lambda: len(held) == 1)
    page.keyboard.type("Sec")
    held[0].continue_()
    soon(page, lambda: inbox(s) == ["First"])
    page.wait_for_timeout(300)
    page.keyboard.type("ond")
    assert capture_field(page).input_value() == "Second" and page.evaluate("document.activeElement.id") == "capture-text"


def check_a_capture_outlives_its_page(site: Callable[..., Site]) -> None:
    """Closed, reloaded or logged in anew before the undo time is over, or
    while the answer is on its way: the note is written, once."""
    s = site(normal)
    s.open(s.new_link()).wait_for_timeout(100)
    second = s.open(s.new_link())
    add_line(second, "Closed")
    second.close()
    until(lambda: inbox(s) == ["Closed"])
    add_line(s.page, "Reloaded")
    s.page.reload()
    until(lambda: inbox(s) == ["Closed", "Reloaded"])
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert capture_field(s.page).input_value() == ""

    held: list[Route] = []
    s.page.route("**/api/capture", lambda route: route.continue_() if held else held.append(route))
    bodies = asked_captures(s.page)
    add_line(s.page, "Slow")
    s.page.clock.fast_forward(UNDO_MS + 100)
    soon(s.page, lambda: len(held) == 1)
    capture_field(s.page).fill("words of the login before")
    s.page.evaluate("link => { location.href = link; }", s.new_link())
    soon(s.page, lambda: inbox(s) == ["Closed", "Reloaded", "Slow"])
    assert len(bodies) == 2 and bodies[0] == bodies[1]
    s.page.wait_for_function("() => document.querySelector('#app')?.getAttribute('aria-busy') === 'false'")
    assert "words of the login before" not in s.page.evaluate(HELD)


def check_signing_out_waits_for_the_captures(site: Callable[..., Site]) -> None:
    s = site(normal)
    page, sign_out = s.page, s.page.get_by_role("button", name="Sign out of this page")
    go(page, "#/settings/about")
    page.route("**/api/capture", lambda route: route.fulfill(**ANSWER_503))
    add_line(page, "Held")
    sign_out.click()
    toast(page, "Not added to the inbox: Another program is writing to the vault. Try again.").wait_for()
    assert capture_field(page).input_value() == "Held" and page.evaluate("sessionStorage.getItem('key')")
    assert sign_out.is_visible() and inbox(s) == []
    page.unroute("**/api/capture")
    capture_field(page).press("Enter")
    sign_out.click()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    assert inbox(s) == ["Held"] and page.evaluate("sessionStorage.getItem('key')") is None
    expected_trouble(s, "503")


def check_signing_out_stops_for_a_line_that_failed_meanwhile(site: Callable[..., Site]) -> None:
    """Three lines on their way as the sign-out waits: the first slow, the
    second refused before it answers. Then a line entered as the page says
    goodbye stays in the field."""
    s = site(normal)
    page, slow, goodbyes = s.page, [], []
    sign_out = page.get_by_role("button", name="Sign out of this page")
    go(page, "#/settings/about")

    def answer(route: Route) -> None:
        text = route.request.post_data_json["text"]
        slow.append(route) if text == "First" else route.fulfill(**ANSWER_503) if text == "Second" else route.continue_()

    page.route("**/api/capture", answer)
    add_line(page, "First")
    page.clock.fast_forward(UNDO_MS + 100)
    soon(page, lambda: len(slow) == 1)
    sign_out.click()
    page.wait_for_timeout(200)
    assert page.evaluate("sessionStorage.getItem('key')"), "it didn't wait for the answer"
    add_line(page, "Second")
    add_line(page, "Third")
    toast(page, "Not added to the inbox").wait_for()
    slow[0].continue_()
    soon(page, lambda: inbox(s) == ["First", "Third"])
    page.wait_for_timeout(300)
    assert capture_field(page).input_value() == "Second" and sign_out.is_visible()

    page.unroute("**/api/capture")
    page.route("**/api/bye", goodbyes.append)
    sign_out.click()
    soon(page, lambda: len(goodbyes) == 1)
    capture_field(page).press("Enter")
    assert capture_field(page).input_value() == "Second"
    goodbyes[0].continue_()
    page.get_by_text("You signed out of this page.", exact=False).wait_for()
    expected_trouble(s, "503")


def check_a_refused_capture_comes_back(site: Callable[..., Site]) -> None:
    """Sent again as it was it keeps its id; changed, it is another line."""
    s = site(normal)
    page, field, bodies = s.page, capture_field(s.page), asked_captures(s.page)
    page.route("**/api/capture", lambda route: route.fulfill(**ANSWER_503))
    for n, text in enumerate(("Seeds", "Seeds", "Seeds, soon"), 1):
        field.fill(text)
        field.press("Enter")
        page.clock.fast_forward(UNDO_MS + 100)
        soon(page, lambda n=n, text=text: len(bodies) == n and field.input_value() == text)
        toast(page, "Not added to the inbox").first.wait_for()
    assert [body["text"] for body in bodies] == ["Seeds", "Seeds", "Seeds, soon"]
    assert bodies[0]["id"] == bodies[1]["id"] != bodies[2]["id"]
    field.press("Enter")
    page.keyboard.type("typed since")
    page.evaluate("document.activeElement.setSelectionRange(5, 5)")
    page.clock.fast_forward(UNDO_MS + 100)
    soon(page, lambda: field.input_value() == "Seeds, soon typed since")
    page.keyboard.type("!")
    assert field.input_value() == "Seeds, soon typed! since" and inbox(s) == []
    for text in ("Pots", "", "Pots"):
        field.fill(text)
        field.press("Enter")
        page.clock.fast_forward(UNDO_MS + 100)
        page.wait_for_timeout(200)
    assert [body["text"] for body in bodies[-2:]] == ["Pots", "Pots"] and bodies[-1]["id"] != bodies[-2]["id"]
    expected_trouble(s, "503")


def check_a_capture_whose_answer_is_lost_is_asked_once_more(site: Callable[..., Site]) -> None:
    s = site(normal)
    page, lost = s.page, []

    def lose_the_first(route: Route) -> None:
        if lost:
            return route.continue_()
        lost.append(route.fetch().status)
        route.abort()

    page.route("**/api/capture", lose_the_first)
    bodies = asked_captures(page)
    add_line(page, "Seeds")
    page.clock.fast_forward(UNDO_MS + 100)
    soon(page, lambda: len(bodies) == 2)
    page.wait_for_timeout(300)
    assert lost == [200] and bodies[0] == bodies[1] and inbox(s) == ["Seeds"]
    assert capture_field(page).input_value() == "" and page.locator(".toast").count() == 0 and page.locator("#gone").is_hidden()
    expected_trouble(s, "ERR_FAILED")


def check_a_step_that_failed_after_a_capture_is_said(site: Callable[..., Site]) -> None:
    s = site(normal)
    answers(s.page, "/api/capture", lambda said: said.update(warnings=["auto-commit skipped: git command timed out"]))
    add_line(s.page, "Seeds")
    s.page.clock.fast_forward(UNDO_MS + 100)
    toast(s.page, "auto-commit skipped: git command timed out").wait_for()
    assert capture_field(s.page).input_value() == "" and inbox(s) == ["Seeds"]


def check_an_ended_login_takes_the_typed_line_along(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.beside(SHOP)
    add_line(page, "my own words")
    capture_field(page).fill("my own next words")
    bound_by(s, "acme", SHOP)
    come_back(page)
    page.get_by_text(ENDED).wait_for(timeout=7_000)
    assert "my own" not in page.evaluate(HELD)
    page.clock.fast_forward(UNDO_MS + 100)
    page.wait_for_timeout(300)
    assert inbox(s) == []
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def check_a_capture_is_one_line_of_500_characters(site: Callable[..., Site]) -> None:
    s = site(normal)
    page, field, left = s.page, capture_field(s.page), s.page.locator("#capture-left")
    field.fill("x" * 400)
    assert left.is_hidden()
    field.press("End")
    page.keyboard.type("y")
    assert left.is_visible() and left.text_content() == "99 left"
    field.fill("x" * 499)
    field.press("End")
    page.keyboard.type("yz")
    assert len(field.input_value()) == 500 and left.text_content() == "0 left"
    field.press("Enter")
    assert left.is_hidden()
    page.keyboard.type("z" * 100)
    page.get_by_role("button", name="Undo").click()
    assert len(field.input_value()) == 601 and left.text_content() == "101 too many"
    field.press("Enter")
    assert len(field.input_value()) == 601 and page.locator(".toast").count() == 0
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("navigator.clipboard.writeText('one\\ntwo\\r\\nthree')")
    field.fill("")
    field.press("ControlOrMeta+v")
    assert field.input_value() == "one two three"


def check_the_field_is_there_for_who_has_an_inbox(site: Callable[..., Site]) -> None:
    """Acme's own zone lists none. While Home's answer is an error the field
    stays as it was."""
    s = site(ui_world.with_acme)
    theirs = s.open(s.new_link("acme"))
    theirs.locator("#rail-body .account").wait_for()
    assert theirs.locator("#capture").is_hidden() and capture_field(s.page).is_visible()
    capture_field(s.page).fill("Half a line")
    s.page.route(re.compile(r"/api/home"), lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "no"}'))
    poll(s.page)
    s.page.wait_for_timeout(300)
    assert capture_field(s.page).is_visible() and capture_field(s.page).input_value() == "Half a line"
    expected_trouble(s, "500")


def check_a_capture_from_the_sheet_at_400_px(site: Callable[..., Site], shots: Path) -> None:
    """Enter closes the sheet, so its message can be reached; Undo opens it
    again at the field."""
    for scheme in ("light", "dark"):
        s = site(normal, color_scheme=scheme, viewport={"width": 1280, "height": 900})
        page, field = s.page, capture_field(s.page)
        field.fill("x" * 440)
        no_findings(page)
        page.screenshot(path=shots / f"capture-{scheme}-1280.png")
        page.set_viewport_size({"width": 400, "height": 900})
        page.get_by_role("button", name="Menu", exact=True).click()
        field.fill("Ask about the seeds")
        page.screenshot(path=shots / f"capture-{scheme}-400-sheet.png")
        no_findings(page)
        field.press("Enter")
        page.locator("#rail").wait_for(state="hidden")
        toast(page, "Added to inbox").wait_for()
        assert page.evaluate("document.activeElement.classList.contains('menu')")
        fits(page, "home with the toast")
        no_findings(page)
        page.screenshot(path=shots / f"capture-{scheme}-400-toast.png")
        page.get_by_role("button", name="Undo").click()
        page.locator("#rail").wait_for()
        assert field.input_value() == "Ask about the seeds" and page.evaluate("document.activeElement.id") == "capture-text"
        s.close()


# --- a page that is left open shows what changes (v21/25) -------------------------


def sowing(site: Site, name: str = "Sow the winter seeds") -> page_world.Transcript:
    """An agent starts in a thread of its own."""
    log = page_world.Transcript(SOWING, site.vault.parent / "code" / "Garden")
    log.prompt(name)
    threadpage.bind(site.vault, "thread-sowing", str(log.save(site.vault.parent / "home" / ".claude")))
    return log


def settled(page: Page) -> None:
    """The view has all of its documents, and none was asked for in the last 2 s."""
    page.wait_for_selector("#app[aria-busy=false]")
    page.wait_for_timeout(WITHIN + 500)


def check_an_open_home_shows_a_new_thread_then_a_log_line(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    settled(s.page)
    sowing(s)
    s.page.locator("#working").get_by_role("link", name="Sow the winter seeds").first.wait_for(timeout=WITHIN)
    settled(s.page)
    log_line(s, "Greased the tins")
    s.page.locator("#today li", has_text="Greased the tins").wait_for(timeout=WITHIN)


def check_an_open_project_shows_an_objective_ticked_in_the_file(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    go(s.page, f"#/project/{BAKERY}")
    box = s.page.get_by_role("checkbox", name="Holiday menu page")
    box.wait_for()
    assert not box.is_checked()
    settled(s.page)
    write_objectives(s.vault, "- [ ] Holiday menu page", "- [x] Holiday menu page ✅ 2026-03-10")
    s.page.locator(".objective input:checked").and_(box).wait_for(timeout=WITHIN)


def check_an_open_thread_shows_a_server_switched_off_in_a_terminal(site: Callable[..., Site]) -> None:
    s, page = opened_setup(site)
    settled(page)
    path = s.vault.parent / "home/.claude/settings.json"
    path.write_text(json.dumps({**settings_json(s), "permissions": {"deny": ["mcp__weather"]}}), encoding="utf-8")
    page.locator("#fills [role=switch][aria-checked=false]").and_(switch(page, "weather")).wait_for(timeout=WITHIN)


def check_an_open_tab_shows_a_question_asked_in_a_transcript(site: Callable[..., Site]) -> None:
    """Both the thread's own page and Home, which stand open one after the
    other. The stand-in for T3 Code knows of the question when the transcript
    does; how long the real one takes isn't known from this."""
    s = site(shop, page_world)
    page = s.beside(SHOP)
    s.page.close()
    for at, shown in (("#/thread", page.locator("#app").get_by_text("aiting on your answer").first),
                      ("#/", page.locator("#needs, #working").get_by_text("Which oven do we heat?").first)):
        go(page, at)
        settled(page)
        assert not shown.is_visible()
        log = asks_which_oven(s)
        shown.wait_for(timeout=WITHIN)
        for name in ("t3-pending", "t3-questions"):
            (s.vault.parent / "bin" / name).unlink()
        answers_it(s, log)
        shown.wait_for(state="hidden", timeout=2 * WITHIN)


def asks_which_oven(s: Site) -> page_world.Transcript:
    log = talk(s.vault)
    given = {"questions": [{"question": "Which oven do we heat?", "options": [{"label": "The left one"}, {"label": "The right one"}]}]}
    log.add("assistant", message={"model": page_world.MODEL, "content": [{"type": "tool_use", "id": "toolu_ask", "name": "AskUserQuestion", "input": given}],
                                  "usage": {"input_tokens": 88_600}})
    (s.vault.parent / "bin/t3-pending").write_text("1", encoding="utf-8")
    (s.vault.parent / "bin/t3-questions").write_text("toolu_ask", encoding="utf-8")
    save(s.vault, log)
    return log


def answers_it(s: Site, log: page_world.Transcript) -> None:
    log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_ask", "content": "The left one"}]})
    save(s.vault, log)


def check_what_a_person_holds_survives_ten_seconds_of_changes(site: Callable[..., Site]) -> None:
    """A selection, a half-typed text and an opened list on a project's page,
    while a line is added to its Log each second. The page moves once each is
    let go."""
    s = site(shop, page_world)
    page = s.page
    go(page, f"#/project/{BAKERY}")
    first_version, activity = page.locator(".roadmap details", has_text="Order form"), page.locator("section.activity")
    first_version.locator("summary").click()
    ticket = first_version.get_by_text("mail").first
    ticket.wait_for()
    settled(page)

    page.evaluate("getSelection().selectAllChildren(document.querySelector('.project .fact p'))")
    chosen = page.evaluate("String(getSelection())")
    all_the_while(page, 10, lambda n: log_line(s, f"Tray {n}"))
    assert chosen and page.evaluate("String(getSelection())") == chosen
    assert activity.get_by_text("Tray").count() == 0, "it moved under the selection"
    page.evaluate("getSelection().removeAllRanges()")
    activity.get_by_text("Tray 9").wait_for(timeout=WITHIN)

    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("Half a th")
    all_the_while(page, 10, lambda n: log_line(s, f"Mould {n}"))
    field = page.get_by_label("New objective")
    assert field.input_value() == "Half a th" and activity.get_by_text("Mould").count() == 0
    page.keyboard.type("ought")
    assert field.input_value() == "Half a thought"
    page.get_by_role("button", name="Cancel").focus()
    activity.get_by_text("Mould 9").wait_for(timeout=WITHIN)
    assert field.input_value() == "Half a thought" and ticket.is_visible(), "the opened list closed"


def chosen(page: Page) -> str:
    return page.evaluate("String(getSelection())")


def check_a_selection_dragged_while_news_comes_is_kept(site: Callable[..., Site]) -> None:
    """What waited for the end of the press waits on for what the press
    leaves behind: the news of the page itself, and the answer to something
    the person did before. It is drawn once the selection is let go."""
    s = site(shop, page_world)
    page = s.page
    go(page, f"#/project/{BAKERY}")
    activity = page.locator("section.activity")
    answers_late = "import('/state.js').then(state => state.draw())"
    for what in ("news before the drag", "news within the drag", "an answer before the drag", "an answer after the drag"):
        settled(page)
        line = f"Told by {what}"
        box = page.locator(".project .fact p").first.bounding_box()
        assert box
        page.mouse.move(box["x"] + 2, box["y"] + 8)
        page.mouse.down()
        if what == "news within the drag":
            page.mouse.move(box["x"] + 60, box["y"] + 8)
        if what != "an answer after the drag":
            log_line(s, line)
            page.wait_for_timeout(WITHIN)
        if what == "an answer before the drag":
            page.evaluate(answers_late)
        page.mouse.move(box["x"] + 160, box["y"] + 8, steps=5)
        held = chosen(page)
        page.mouse.up()
        if what == "an answer after the drag":
            log_line(s, line)
            page.wait_for_timeout(WITHIN)
            page.evaluate(answers_late)
        page.wait_for_timeout(300)
        assert held and chosen(page) == held, f"{what}: {held!r} became {chosen(page)!r}"
        assert activity.get_by_text(line).count() == 0, f"{what}: it moved under the selection"
        page.evaluate("getSelection().removeAllRanges()")
        activity.get_by_text(line).wait_for(timeout=WITHIN)


def check_a_control_with_the_focus_holds_nothing_back(site: Callable[..., Site]) -> None:
    """Only a field a person types text in does. Each kind of control the
    page uses, as a click leaves it: a radio button and a switch of Settings, a
    drop-down that is closed again, and an objective's box."""
    s = site(shop, page_world)
    page = s.page
    lines = page.locator("#rail .places a", has_text="Log").locator(".count")
    counted = lambda: int(lines.inner_text().split()[0])  # noqa: E731
    for at, kind, control in (("#/settings/appearance", "radio", page.locator("#app label:has(input[type=radio])").first),
                              ("#/settings/home", "checkbox", page.get_by_role("switch").first),
                              ("#/settings/appearance", "select-one", page.get_by_role("combobox", name="Theme")),
                              (f"#/project/{BAKERY}", "checkbox", page.get_by_role("checkbox", name="Holiday menu page"))):
        go(page, at)
        control.wait_for()
        settled(page)
        control.click()
        if kind == "select-one":
            control.click()
        page.wait_for_timeout(1_200)
        had = page.evaluate("[document.activeElement.type, document.activeElement.dataset.k]")
        assert had[0] == kind, had
        before = counted()
        log_line(s, f"Tray beside a {kind}")
        soon(page, lambda now=before: counted() == now + 1)
        assert page.evaluate("[document.activeElement.type, document.activeElement.dataset.k]") == had


def listen_in(page: Page) -> None:
    """What a screen reader would read out by itself from now on: `focused`
    counts each time an element gets the focus, `spoken` holds each message
    that is put in a live region of the page or comes with one."""
    page.evaluate("""() => { window.spoken = []; window.focused = 0; const live = '[role=status], [role=alert], [aria-live]';
        addEventListener('focusin', () => { focused++; }, true);
        new MutationObserver(all => { for (const {addedNodes} of all) for (const node of addedNodes) {
            const el = node.nodeType === 1 ? node : node.parentElement;
            for (const region of [el?.closest(live), ...(el?.querySelectorAll(live) ?? [])]) if (region?.textContent.trim()) spoken.push(region.textContent.trim());
        } }).observe(document.body, {childList: true, subtree: true, characterData: true}); }""")


def stands_on(site: Callable[..., Site], at: str, stops: Callable[[Locator], dict[str, Locator]]) -> tuple[Page, Callable[[int], None]]:
    """The focus stands on each of the `stops` in the view `at` for three
    changes of the vault and of the thread beside: it is never set again and
    nothing is said. What a screen reader really says isn't known from this."""
    s = site(shop, page_world)
    page, log, more = s.beside(SHOP), talk(s.vault), iter(range(1, 1_000))
    s.page.close()

    def change(_: int) -> None:
        n = next(more)
        log_line(s, f"Tray {n}")
        log.tool("mcp__my-notes__read_note", {"path": OVEN}, "x" * 400, 89_000 + 100 * n)
        save(s.vault, log)

    go(page, at)
    settled(page)
    for what, stop in stops(page.locator("#app")).items():
        stop.focus()
        had = focused(page)
        listen_in(page)
        all_the_while(page, 4, change)
        assert page.evaluate("[focused, spoken]") == [0, []] and focused(page) == had, (at, what, page.evaluate("[focused, spoken]"), focused(page))
    return page, change


def check_nothing_is_read_out_twice_on_home(site: Callable[..., Site]) -> None:
    stands_on(site, "#/", lambda app: {
        "a link": app.get_by_role("link", name="Whole log"), "a button": app.get_by_role("button", name="Compact", exact=True),
        "the end of the ridge": app.locator(".ridge .at").last, "a draft's button": app.get_by_role("button", name="Approve").first})


def check_nothing_is_read_out_twice_on_a_thread(site: Callable[..., Site]) -> None:
    stands_on(site, "#/thread", lambda app: {
        "the title": app.locator("h1"), "a part that opens": app.locator("#fills .twisty").first,
        "an objective": app.get_by_role("checkbox", name="Holiday menu page"), "a button": app.get_by_role("button", name="How it got here")})


def check_nothing_is_read_out_twice_on_a_project(site: Callable[..., Site]) -> None:
    """Nor is a message that stays, such as that a tick wasn't saved."""
    page, change = stands_on(site, f"#/project/{BAKERY}", lambda app: {
        "an objective": app.get_by_role("checkbox", name="Holiday menu page"), "a note of the graph": app.locator(".graph .node-link[tabindex='0']")})
    page.route("**/api/objectives", lambda route: route.fulfill(json={"state": "changed", "warnings": []})
               if "request" in (route.request.post_data or "") else route.continue_())
    page.get_by_role("checkbox", name="Holiday menu page").click()
    page.get_by_text("This changed meanwhile, so it wasn't saved.").wait_for()
    settled(page)
    listen_in(page)
    all_the_while(page, 4, change)
    assert page.evaluate("[focused, spoken]") == [0, []], page.evaluate("[focused, spoken]")
    assert page.get_by_text("This changed meanwhile, so it wasn't saved.").is_visible()


def check_a_number_left_with_the_back_button_is_saved_and_the_view_before_it_shows(site: Callable[..., Site]) -> None:
    """The field goes in the middle of the redraw that shows the other view,
    says then that it changed, and saving it asks for a redraw of its own."""
    s = site(normal)
    page = s.page
    go(page, "#/settings/home")
    page.get_by_label("Idle threads").press("ControlOrMeta+a")
    page.keyboard.type("5")
    page.go_back()
    page.locator("#needs").wait_for(timeout=2_000)
    settled(page)
    assert page.locator("#needs").count() == 1 and page.get_by_label("Idle threads").count() == 0
    soon(page, lambda: threadpage.settings(s.vault, "personal")["idle_hours"] == 5)


def check_a_control_that_keeps_the_focus_acts_on_what_it_shows(site: Callable[..., Site]) -> None:
    """The page was drawn around it: its press is for the note, the thread
    and the lines as they are now."""
    s = site(shop, page_world)
    page = s.page
    go(page, f"#/project/{BAKERY}")
    box = page.get_by_role("checkbox", name="Photos of the cakes")
    settled(page)
    box.focus()
    page.evaluate("window.pressed = document.activeElement")
    write_objectives(s.vault, "- [ ] Photos of the cakes", "- [ ] Photos of the cakes ^cakes")
    log_line(s, "Greased the tins")
    page.locator("section.activity").get_by_text("Greased the tins").wait_for(timeout=WITHIN)
    assert page.evaluate("pressed === document.activeElement"), "the box didn't stay"
    page.keyboard.press("Space")
    toast(page, "Ticked.")
    assert re.search(r"^- \[x\] Photos of the cakes .*\^cakes$", (s.vault / BAKERY).read_text(encoding="utf-8"), re.MULTILINE)


def check_a_control_that_had_the_focus_acts_for_the_thread_it_shows(site: Callable[..., Site]) -> None:
    """The browser's Back leads to another thread, whose page has the same
    button: the press asks for that thread, not for the one that was left."""
    s = site(shop, page_world)
    page = s.page
    for thread in (SHOP, GARDEN):
        go(page, f"#/thread/{thread}")
        page.get_by_role("button", name="How it got here").wait_for()
        settled(page)
    page.get_by_role("button", name="How it got here").focus()
    page.evaluate("window.pressed = document.activeElement")
    page.go_back()
    title(page, "Order form and prices")
    settled(page)
    assert page.evaluate("pressed.isConnected") is False, "the other thread's button stayed"
    asked = []
    page.on("request", lambda request: asked.append((request.url.rsplit("/", 1)[1], request.post_data_json)) if request.url.endswith("/api/load-tree") else None)
    page.get_by_role("button", name="How it got here").focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="What fills it").wait_for()
    soon(page, lambda: bool(asked))
    assert {body["thread"] for _, body in asked} == {SHOP}, asked


def check_a_space_bar_let_go_beside_option_holds_nothing_back(site: Callable[..., Site]) -> None:
    """On a Mac the release of the space bar then types another character."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    page.get_by_role("link", name="Whole log").focus()
    page.keyboard.down("Space")
    page.evaluate("document.activeElement.dispatchEvent(new KeyboardEvent('keyup', {key: '\\u00a0', code: 'Space', altKey: true, bubbles: true}))")
    log_line(s, "Greased the tins")
    page.locator("#today li", has_text="Greased the tins").wait_for(timeout=2 * WITHIN)
    page.keyboard.up("Space")


def takes(page: Page, path: str, ms: int) -> None:
    """Every answer to `path` comes `ms` later than the server gives it."""
    def late(route: Route) -> None:
        with contextlib.suppress(PlaywrightError):
            got = route.fetch()
            page.wait_for_timeout(ms)
            route.fulfill(response=got)

    page.route(f"**{path}", late)


def check_a_project_whose_reads_take_long_together_appears(site: Callable[..., Site]) -> None:
    """Each of the two answers well within the limit, both together after it."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    for path in ("/api/project", "/api/objectives"):
        takes(page, path, 3_200)
    page.evaluate("at => { location.hash = at; }", f"#/project/{BAKERY}")
    page.get_by_role("checkbox", name="Holiday menu page").wait_for(timeout=9_000)
    page.wait_for_timeout(12_000)
    assert page.get_by_role("checkbox", name="Holiday menu page").is_visible()
    assert page.get_by_text("Not up to date").count() == 0


def check_threads_that_take_long_appear_when_they_are_there(site: Callable[..., Site]) -> None:
    """The first answer counts although a second question was asked meanwhile,
    and that one's end without an answer is no news."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    takes(page, "/api/active", 7_000)
    page.reload()
    began = time.monotonic()
    page.locator("#working .feature h3").wait_for(timeout=9_500)
    print(f"  threads that take 7 s show after {time.monotonic() - began:.1f} s")
    for _ in range(6):
        page.wait_for_timeout(2_000)
        assert page.get_by_text("Not up to date").count() == 0


def replaced(words: str) -> Callable[[str, str], str]:
    return lambda text, new: text.replace(words, new)


def comes_back_to(page: Page, at: str) -> None:
    """By way of another view, which is seen in between."""
    page.evaluate("location.hash = '#/memories'")
    title(page, "What agents remember")
    page.evaluate("at => { location.hash = at; }", at)


def an_answer_counts_unless_a_newer_one_came(site: Callable[..., Site], at: str, path: str, place: str, says: Callable[[str, str], str]) -> None:
    """Two questions for the document of the view at `at` are under way, as
    when a person leaves it and comes back. One that nobody answers takes
    nothing from the other, whichever ends first. `says` puts new words into
    an answer, which stand in `place` then."""
    s = site(shop, page_world)
    page, held = s.page, list[Route]()
    log_line(s, "Greased the tins")
    settled(page)
    page.route(re.compile(path), held.append)

    def asks() -> Route:
        before = len(held)
        comes_back_to(page, at)
        soon(page, lambda: len(held) > before)
        return held[-1]

    def answered(route: Route, new: str) -> None:
        got = route.fetch()
        route.fulfill(response=got, json=json.loads(says(got.text(), new)))

    def shows(new: str) -> bool:
        page.wait_for_timeout(300)
        return page.locator(place, has_text=new).count() > 0 and page.get_by_text(re.compile("Not up to date|couldn't be")).count() == 0

    first, second = asks(), asks()
    second.abort()
    page.wait_for_timeout(200)
    answered(first, "Came after nothing")
    assert shows("Came after nothing"), "the answer was dropped for a question nobody answered"
    first, second = asks(), asks()
    answered(first, "Came before nothing")
    assert shows("Came before nothing")
    second.abort()
    assert shows("Came before nothing"), "the question nobody answered was news"
    first, second = asks(), asks()
    answered(second, "Newest")
    assert shows("Newest")
    answered(first, "Too late")
    assert shows("Newest"), "an older answer took the place of a newer one"
    expected_trouble(s, "ERR_FAILED")


def check_homes_answers_count_in_turn(site: Callable[..., Site]) -> None:
    an_answer_counts_unless_a_newer_one_came(site, "#/", r"/api/home$", "#today", replaced("Greased the tins"))


def check_the_threads_answers_count_in_turn(site: Callable[..., Site]) -> None:
    an_answer_counts_unless_a_newer_one_came(site, "#/", r"/api/active$", "#working", replaced("Order form and prices"))


def check_the_sidebars_answers_count_in_turn(site: Callable[..., Site]) -> None:
    an_answer_counts_unless_a_newer_one_came(site, "#/log", r"/api/home$", "main", replaced("Greased the tins"))


def check_a_projects_answers_count_in_turn(site: Callable[..., Site]) -> None:
    an_answer_counts_unless_a_newer_one_came(site, f"#/project/{BAKERY}", r"/api/project$", ".activity", replaced("Greased the tins"))


def check_a_threads_answers_count_in_turn(site: Callable[..., Site]) -> None:
    an_answer_counts_unless_a_newer_one_came(site, f"#/thread/{SHOP}", r"/api/thread$", "h1", replaced("Order form and prices"))


def check_a_threads_settings_count_in_turn(site: Callable[..., Site]) -> None:
    an_answer_counts_unless_a_newer_one_came(site, f"#/thread/{SHOP}", r"/api/context-settings\?", "#fills",
                                             lambda text, new: json.dumps({**json.loads(text), "refused": new}))


def a_failure_is_asked_about_again(site: Callable[..., Site], at: str, path: str) -> None:
    """The newest of two questions was refused, and the older one is answered
    after that. Its answer is dropped, and the page doesn't take it for the
    end of the failure: it loads the document again."""
    s = site(shop, page_world)
    page, held = s.page, list[Route]()
    comes_back_to(page, at)
    settled(page)
    page.route(re.compile(path), lambda route: held.append(route) if len(held) < 2 else route.fallback())
    for n in (1, 2):
        comes_back_to(page, at)
        soon(page, lambda n=n: len(held) == n)
    before = held[0].fetch()
    held[1].fulfill(status=500, json={"error": "The disk is busy"})
    said = page.get_by_text(re.compile("The disk is busy")).first
    said.wait_for()
    held[0].fulfill(response=before)
    said.wait_for(state="hidden", timeout=3 * WITHIN)
    expected_trouble(s, "500")


def check_home_that_failed_is_asked_for_again(site: Callable[..., Site]) -> None:
    a_failure_is_asked_about_again(site, "#/", r"/api/home$")


def check_the_threads_that_failed_are_asked_for_again(site: Callable[..., Site]) -> None:
    a_failure_is_asked_about_again(site, "#/", r"/api/active$")


def check_a_project_that_failed_is_asked_for_again(site: Callable[..., Site]) -> None:
    a_failure_is_asked_about_again(site, f"#/project/{BAKERY}", r"/api/project$")


def check_a_thread_that_failed_is_asked_for_again(site: Callable[..., Site]) -> None:
    a_failure_is_asked_about_again(site, f"#/thread/{SHOP}", r"/api/thread$")


def a_change_is_loaded_after_all(site: Callable[..., Site], at: str, path: str, place: str) -> None:
    """The page itself asked for what changed. A visit asked later is
    refused, without a tag, and then the first answer comes: it is dropped,
    and the change counts as not loaded."""
    s = site(shop, page_world)
    page, held = s.page, list[Route]()
    comes_back_to(page, at)
    settled(page)
    page.route(re.compile(path), lambda route: held.append(route) if len(held) < 2 else route.fallback())
    log_line(s, "Greased the tins")
    soon(page, lambda: len(held) == 1)
    comes_back_to(page, at)
    soon(page, lambda: len(held) == 2)
    before = held[0].fetch()
    held[1].fulfill(status=500, json={"error": "The disk is busy"})
    page.get_by_text(re.compile("The disk is busy")).first.wait_for()
    held[0].fulfill(response=before)
    page.locator(place, has_text="Greased the tins").first.wait_for(timeout=3 * WITHIN)
    assert page.get_by_text("Not up to date").count() == 0
    expected_trouble(s, "500")


def check_a_change_on_home_is_loaded_after_all(site: Callable[..., Site]) -> None:
    a_change_is_loaded_after_all(site, "#/", r"/api/home(\?poll=1)?$", "#today")


def check_a_change_of_a_project_is_loaded_after_all(site: Callable[..., Site]) -> None:
    a_change_is_loaded_after_all(site, f"#/project/{BAKERY}", r"/api/project$", ".activity")


def a_late_visit_is_no_news(site: Callable[..., Site], refusal: dict | None) -> None:
    """Home was gone back to, and its answer comes after that of a poll which
    was asked later: once the visit has been under way for its 5 s."""
    s = site(shop, page_world)
    page, held = s.page, list[Route]()
    settled(page)
    page.route(re.compile(r"/api/home$"), held.append)
    comes_back_to(page, "#/")
    soon(page, lambda: bool(held))
    answer = refusal or {"response": held[0].fetch()}
    log_line(s, "Greased the tins")
    line = page.locator("#today li", has_text="Greased the tins")
    line.wait_for(timeout=20_000)
    held[0].fulfill(**answer)  # type: ignore[arg-type]
    for _ in range(10):
        page.wait_for_timeout(100)
        assert line.is_visible() and page.get_by_text("The disk is busy").count() == 0
    expected_trouble(s, "500")


def check_threads_that_nobody_answers_about_are_said_and_come(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    page = s.page
    settled(page)
    page.route("**/api/active", lambda route: route.abort())
    page.reload()
    said = page.locator("#working").get_by_text(re.compile("^Threads couldn't be read: "))
    said.wait_for()
    page.unroute("**/api/active")
    page.locator("#working .feature h3").wait_for(timeout=20_000)
    assert said.count() == 0
    expected_trouble(s, "ERR_FAILED")


def check_a_late_visit_takes_nothing_from_a_newer_poll(site: Callable[..., Site]) -> None:
    a_late_visit_is_no_news(site, None)


def check_a_late_visit_that_failed_says_nothing_after_a_newer_poll(site: Callable[..., Site]) -> None:
    a_late_visit_is_no_news(site, {"status": 500, "json": {"error": "The disk is busy"}})


def check_a_first_visit_that_was_overtaken_draws_home(site: Callable[..., Site]) -> None:
    """Home is opened, left for the Log and opened again. The Log's answer is
    newer than the first one to Home, which comes last: Home draws from the
    Log's and doesn't wait for the third."""
    page, held = site(shop, page_world).beside(SHOP, at="#/log"), list[Route]()
    settled(page)
    page.route(re.compile(r"/api/home$"), held.append)
    for n, at in enumerate(("#/", "#/log", "#/")):
        page.evaluate("at => { location.hash = at; }", at)
        soon(page, lambda n=n: len(held) == n + 1)
    held[1].fulfill(response=held[1].fetch())
    held[0].fulfill(response=held[0].fetch())
    page.wait_for_selector("#app[aria-busy=false]")
    assert page.locator("#today .skeleton").count() == 0 and page.locator("#today li").count() > 0
    held[2].fulfill(response=held[2].fetch())


def check_a_note_that_is_gone_stays_gone_for_the_newest_question(site: Callable[..., Site]) -> None:
    """The only question under way is answered with what stood in the note
    before the server said that there is none any more."""
    s = site(shop, page_world)
    page, held = s.page, list[Route]()
    go(page, f"#/project/{BAKERY}")
    settled(page)
    page.route("**/api/project", held.append)
    comes_back_to(page, f"#/project/{BAKERY}")
    soon(page, lambda: len(held) == 1)
    before = held[0].fetch()
    (s.vault / BAKERY).unlink()
    gone = page.get_by_text("Nothing is at this address")
    gone.wait_for(timeout=9_000)
    page.evaluate("""() => { new MutationObserver(() => { window.cameBack ||= !document.body.innerText.includes("Nothing is at this address"); })
        .observe(document.getElementById("app"), {childList: true, subtree: true}); }""")
    held[0].fulfill(response=before)
    page.wait_for_timeout(1_500)
    assert gone.is_visible() and not page.evaluate("window.cameBack ?? false")
    expected_trouble(s, "404")


def check_a_note_that_is_gone_stays_gone(site: Callable[..., Site]) -> None:
    """Two questions about it were under way when the server said so: one
    ends without an answer, the other brings what stood in it before."""
    s = site(shop, page_world)
    page, held = s.page, list[Route]()
    go(page, f"#/project/{BAKERY}")
    settled(page)
    page.route("**/api/project", held.append)
    for n in (1, 2):
        comes_back_to(page, f"#/project/{BAKERY}")
        soon(page, lambda n=n: len(held) == n)
    before = held[0].fetch()
    (s.vault / BAKERY).unlink()
    gone = page.get_by_text("Nothing is at this address")
    gone.wait_for(timeout=9_000)
    for ends in (held[1].abort, lambda: held[0].fulfill(response=before)):
        ends()
        page.wait_for_timeout(300)
        assert gone.is_visible()
    expected_trouble(s, "ERR_FAILED", "404")


def a_note_comes_back_as_it_was(site: Callable[..., Site], is_late: bool) -> None:
    """A change of it was being loaded when it was deleted, and the load is
    answered before (its own 404) or after (`is_late`, what stood in it) the
    page was told that it is gone. Put back with that change it shows again."""
    s = site(shop, page_world)
    page, held, note = s.page, list[Route](), s.vault / BAKERY
    go(page, f"#/project/{BAKERY}")
    settled(page)
    page.route("**/api/project", lambda route: route.fallback() if held else held.append(route))
    text = note.read_text(encoding="utf-8").replace("Prices come next.", "Prices are in.")
    note.write_text(text, encoding="utf-8", newline="\n")
    soon(page, lambda: len(held) == 1)
    before = held[0].fetch() if is_late else None
    note.unlink()
    if before is None:
        held[0].continue_()
    else:
        comes_back_to(page, f"#/project/{BAKERY}")
    gone = page.get_by_text("Nothing is at this address")
    gone.wait_for(timeout=9_000)
    if before is not None:
        held[0].fulfill(response=before)
    page.wait_for_timeout(WITHIN)
    assert gone.is_visible()
    note.write_text(text, encoding="utf-8", newline="\n")
    page.get_by_text("Prices are in.").first.wait_for(timeout=3 * WITHIN)
    assert gone.count() == 0
    expected_trouble(s, "404")


def check_a_note_that_is_gone_comes_back_as_it_was(site: Callable[..., Site]) -> None:
    a_note_comes_back_as_it_was(site, is_late=False)


def check_a_note_that_is_gone_comes_back_after_a_late_answer(site: Callable[..., Site]) -> None:
    a_note_comes_back_as_it_was(site, is_late=True)


def check_after_a_slow_answer_the_next_gets_the_time_it_needs(site: Callable[..., Site]) -> None:
    """A page that was opened waited 7 s for its threads, and nothing was
    given up meanwhile. What changes then isn't given up after the
    usual 5 s."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    takes(page, "/api/active", 7_000)
    page.route("**/api/changes", lambda route: route.fulfill(json={"tags": route.request.post_data_json["have"]}))
    page.reload()
    page.locator("#working .feature h3").wait_for(timeout=9_500)
    page.unroute("**/api/changes")
    settled(page)
    given_up: list[str] = []
    page.on("requestfailed", lambda request: given_up.append(request.url))
    sowing(s)
    page.locator("#working").get_by_role("link", name="Sow the winter seeds").first.wait_for(timeout=2 * 10_500)
    assert given_up == []


def check_an_unchanged_bar_is_left_alone(site: Callable[..., Site]) -> None:
    """Each answer says that the server is there. The bar for when it isn't
    is touched only when that changes."""
    s = site(normal)
    settled(s.page)
    s.page.evaluate("""() => { window.touched = 0; new MutationObserver(all => { touched += all.length; })
        .observe(document.getElementById('gone'), {attributes: true, childList: true, characterData: true, subtree: true}); }""")
    asked = requests_of(s.page)
    s.page.wait_for_timeout(3_000)
    assert len(asked) > 3 and s.page.evaluate("touched") == 0, s.page.evaluate("touched")


def check_a_dropped_down_list_stays_while_things_change(site: Callable[..., Site]) -> None:
    """The page's one drop-down, in Settings, which draws again with Home's
    answer. Its element has to stay while the list is down: the browser
    closes the list of one that is replaced. Closed, it holds nothing back,
    also with the focus still on it."""
    s = site(shop, page_world)
    go(s.page, "#/settings/appearance")
    theme = s.page.get_by_role("combobox", name="Theme")
    lines = s.page.locator("#rail .places a", has_text="Log").locator(".count")
    settled(s.page)
    before = int(lines.inner_text().split()[0])
    theme.click()
    theme.evaluate("el => { window.dropped = el; }")
    all_the_while(s.page, 5, lambda n: log_line(s, f"Tray {n}"))
    assert s.page.evaluate("dropped.isConnected && dropped.matches(':open')"), "the list was closed"
    assert lines.inner_text().split()[0] == str(before)
    theme.click()
    soon(s.page, lambda: lines.inner_text().split()[0] == str(before + 5))
    assert s.page.evaluate("document.activeElement.dataset.k") == "theme"
    log_line(s, "Tray 5")
    lines.get_by_text(str(before + 6)).wait_for(timeout=2 * WITHIN)


def check_a_hidden_tab_asks_nothing_but_its_ping(site: Callable[..., Site]) -> None:
    """For a minute of the page's clock with changes in the vault. Shown, it
    has them at once."""
    s = site(shop, page_world)
    settled(s.page)
    set_seen(s.page, False)
    s.page.wait_for_timeout(500)
    asked = requests_of(s.page)
    for n in range(12):
        log_line(s, f"Tray {n}")
        s.page.clock.run_for(5_000)
        s.page.wait_for_timeout(60)
    assert {path for _, path in asked} == {"/api/ping", "/api/hello"}, asked
    assert s.page.locator("#today li", has_text="Tray 11").count() == 0
    set_seen(s.page, True)
    s.page.locator("#today li", has_text="Tray 11").wait_for(timeout=WITHIN)


def check_a_page_where_nothing_changes_only_asks(site: Callable[..., Site]) -> None:
    """Home, a thread, a project and a thread bound to nobody, side by side
    for 20 s. The look at the theme every 5 s is `settings.js`'s own and stays.
    Of the thread bound to nobody the server can't tell whether anything
    changed, so it is loaded every ten seconds."""
    s = site(shop, page_world)
    tabs = {"home": s.page, "thread": s.beside(SHOP), "project": s.beside(SHOP, at=f"#/project/{BAKERY}"),
            "nobody's": s.open(s.new_link())}
    go(tabs["nobody's"], "#/thread/thread-of-nobody")
    for tab in tabs.values():
        settled(tab)
    asked = {name: requests_of(tab) for name, tab in tabs.items()}
    s.page.wait_for_timeout(20_000)
    for name, sent in asked.items():
        paths = [path for _, path in sent]
        others = [path for path in paths if path not in {*QUESTIONS, "/api/look"}]
        untold = ("/api/thread", "/api/context-settings?thread=thread-of-nobody") if name == "nobody's" else ()
        assert all(others.count(path) <= 2 for path in untold) and set(others) == set(untold), f"{name} asked for {others}"
        assert 14 <= paths.count("/api/changes") <= 21, f"{name} asked {paths.count('/api/changes')} times in 20 s"


def check_what_changes_ten_times_a_second_is_loaded_every_one_and_a_half(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    settled(s.page)
    asked = requests_of(s.page)
    for n in range(100):
        log_line(s, f"Tray {n}")
        s.page.wait_for_timeout(100)
    s.page.locator("#today li", has_text="Tray 99").wait_for(timeout=2 * WITHIN)
    for topic in ("/api/home", "/api/active"):
        at = [when for when, path in asked if path.startswith(topic)]
        assert all(later - earlier > 1.45 for earlier, later in zip(at, at[1:], strict=False)), (topic, [round(when - at[0], 2) for when in at])
    homes = [path for _, path in asked if path.startswith("/api/home")]
    assert 5 <= len(homes) <= 10 and set(homes) == {"/api/home?poll=1"}, homes


def check_an_answer_older_than_the_document_loads_nothing(site: Callable[..., Site]) -> None:
    """A question and a load cross: the answer says that Home changed, and
    Home was loaded with the change before it came, long enough ago that it
    could be loaded again."""
    s = site(shop, page_world)
    page, held = s.page, []
    settled(page)
    page.route("**/api/changes", held.append, times=1)
    soon(page, lambda: len(held) == 1)
    page.wait_for_timeout(WITHIN)
    log_line(s, "Greased the trays")
    got = held[0].fetch()
    assert got.json()["tags"]["home"] != held[0].request.post_data_json["have"]["home"]
    page.evaluate("import('/state.js').then(state => state.reload())")
    page.locator("#today li", has_text="Greased the trays").wait_for()
    page.wait_for_timeout(2_500)
    asked = requests_of(page)
    held[0].fulfill(response=got)
    page.wait_for_timeout(3_000)
    assert {path for _, path in asked} <= {*QUESTIONS, "/api/look"}, asked


def check_an_answer_about_a_view_that_was_left_is_dropped(site: Callable[..., Site]) -> None:
    """The project changed, and the person has gone on to the search meanwhile."""
    s = site(shop, page_world)
    page, held = s.page, []
    go(page, f"#/project/{BAKERY}")
    settled(page)
    page.route("**/api/changes", held.append, times=1)
    soon(page, lambda: len(held) == 1)
    page.wait_for_timeout(WITHIN)
    write_objectives(s.vault, "- [ ] Holiday menu page", "- [ ] Winter menu page")
    got = held[0].fetch()
    assert got.json()["tags"][f"project:{BAKERY}"] != held[0].request.post_data_json["have"][f"project:{BAKERY}"]
    go(page, "#/search")
    asked = requests_of(page)
    held[0].fulfill(response=got)
    page.wait_for_timeout(1_500)
    assert not [path for _, path in asked if path in ("/api/project", "/api/objectives")], asked


def check_a_document_that_fails_is_asked_for_once_a_tag(site: Callable[..., Site]) -> None:
    """The routes stand in for a server that can't build the project's
    document: its question and its load name the same tag, made of what is
    wrong (`ui.failed_tag`). The page says it once and leaves it at that
    until something else is wrong, or nothing: then the document is loaded
    although it is the one the page has."""
    s = site(shop, page_world)
    page, wrong = s.page, [""]
    go(page, f"#/project/{BAKERY}")
    settled(page)

    def told(route: Route) -> None:
        got = route.fetch()
        said = got.json()["tags"]
        route.fulfill(response=got, json={"tags": {topic: wrong[0] if topic.startswith("project:") and wrong[0] else tag for topic, tag in said.items()}})

    page.route("**/api/changes", told)
    page.route("**/api/project", lambda route: route.fulfill(status=500, json={"error": wrong[0]}, headers={"X-Erudition-Tag": wrong[0]}) if wrong[0] else route.continue_())
    asked = requests_of(page)
    loads_of = lambda: [path for _, path in asked].count("/api/project")  # noqa: E731
    for n, what in enumerate(("The note is locked", "The disk is full"), 1):
        wrong[0] = what
        page.get_by_text(f"Not up to date: {what}.").wait_for(timeout=2 * WITHIN)
        log_line(s, f"Tray {n}")
        page.wait_for_timeout(5_000)
        assert loads_of() == n, asked
    wrong[0] = ""
    page.get_by_text("Not up to date").wait_for(state="hidden", timeout=2 * WITHIN)
    page.wait_for_timeout(3_000)
    assert loads_of() == 3, asked
    expected_trouble(s, "500")


def check_a_question_that_is_refused_loads_each_document_once(site: Callable[..., Site]) -> None:
    """The server answers the question with an error, for whatever reason, and
    each document as ever. It is loaded once, not again and again; what
    changes is shown once the question works again, and the next refusal is
    another one."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    refusal = {"status": 500, "json": {"error": "The disk is full"}}
    page.route("**/api/changes", lambda route: route.fulfill(**refusal))
    asked = requests_of(page)
    page.wait_for_timeout(8_000)
    loads_of = lambda: {path: [one for _, one in asked].count(path) for path in ("/api/home?poll=1", "/api/active")}  # noqa: E731
    assert loads_of() == {"/api/home?poll=1": 1, "/api/active": 1}, loads_of()
    assert [path for _, path in asked].count("/api/changes") >= 6, "it stopped asking"
    log_line(s, "Greased the tins")
    page.unroute("**/api/changes")
    page.locator("#today li", has_text="Greased the tins").wait_for(timeout=2 * WITHIN)
    page.wait_for_timeout(WITHIN)
    asked.clear()
    page.route("**/api/changes", lambda route: route.fulfill(**refusal))
    page.wait_for_timeout(4_000)
    assert loads_of() == {"/api/home?poll=1": 1, "/api/active": 1}, loads_of()
    expected_trouble(s, "500")


def check_another_refusal_loads_each_document_once_more(site: Callable[..., Site]) -> None:
    """One question fails and the documents load well. Then the account can't
    be served any more, before a question was answered: each view says so, and
    doesn't stay as it was."""
    s = site(shop, page_world)
    page, says = s.page, ["The disk is full"]
    settled(page)
    page.route("**/api/changes", lambda route: route.fulfill(status=500, json={"error": says[0]}))
    asked = requests_of(page)
    loads_of = lambda: [path for _, path in asked].count("/api/home?poll=1")  # noqa: E731
    soon(page, lambda: loads_of() == 1)
    settled(page)
    says[0] = "The access can't be read"
    page.route(POLLED, lambda route: route.fulfill(status=503, json={"error": says[0]}))
    page.get_by_text("Not up to date: The access can't be read.").wait_for(timeout=2 * WITHIN)
    page.wait_for_timeout(4_000)
    assert loads_of() == 2, loads_of()
    expected_trouble(s, "500", "503")


def check_a_vault_that_was_moved_is_said_and_never_shown_as_empty(site: Callable[..., Site], shots: Path) -> None:
    """A person moves the vault's folder while its page is open. The page
    keeps what it had, gives a typed line back, says after a reload why it
    shows nothing, and goes on by itself once the folder is back."""
    s = site(shop, page_world)
    page, away, gone = s.page, s.vault.with_name("elsewhere"), "The vault isn't at its place: it was moved or renamed"
    settled(page)
    s.vault.rename(away)
    page.get_by_text(f"Not up to date: {gone}").first.wait_for(timeout=3 * WITHIN)
    assert page.locator("#today li").count() > 0
    add_line(page, "Greased the tins")
    page.get_by_text(f"Not added to the inbox: {gone}").first.wait_for(timeout=12_000)
    assert capture_field(page).input_value() == "Greased the tins"
    page.screenshot(path=shots / "vault-gone.png")
    capture_field(page).fill("")
    page.reload()
    page.get_by_text(gone).first.wait_for(timeout=3 * WITHIN)
    page.wait_for_timeout(WITHIN)
    page.screenshot(path=shots / "vault-gone-anew.png")
    assert not s.vault.exists()
    away.rename(s.vault)
    log_line(s, "Fed the oven")
    page.locator("#today li", has_text="Fed the oven").wait_for(timeout=5 * WITHIN)
    assert page.get_by_text(gone).count() == 0
    expected_trouble(s, "503")


def check_an_address_that_names_nothing_asks_for_nothing(site: Callable[..., Site]) -> None:
    """A project's address without a project. The sidebar beside it goes on
    following the vault."""
    s = site(shop, page_world)
    page = s.page
    go(page, "#/project/")
    settled(page)
    asked = requests_of(page)
    lines = page.locator("#rail .places a", has_text="Log").locator(".count")
    before = int(lines.inner_text().split()[0])
    page.wait_for_timeout(3_000)
    assert not [path for _, path in asked if path not in {*QUESTIONS, "/api/look", "/api/home?poll=1"}], asked
    log_line(s, "Greased the tins")
    soon(page, lambda: int(lines.inner_text().split()[0]) == before + 1)
    expected_trouble(s, "400")


def check_a_load_that_nobody_answers_holds_nothing_up_for_long(site: Callable[..., Site]) -> None:
    """One load hangs while the questions are answered. What changes after it
    shows as soon as that load is given up, and the next change as ever."""
    s = site(shop, page_world)
    page, held = s.page, []
    settled(page)
    page.route(POLLED, held.append, times=1)
    log_line(s, "Hung one")
    soon(page, lambda: len(held) == 1)
    log_line(s, "Hung two")
    began = time.monotonic()
    page.locator("#today li", has_text="Hung two").wait_for(timeout=9_000)
    print(f"  a load hangs: the change after it shows after {time.monotonic() - began:.1f} s")
    settled(page)
    log_line(s, "Hung three")
    page.locator("#today li", has_text="Hung three").wait_for(timeout=WITHIN)
    assert not page.locator("#gone").is_visible()


def check_loads_given_up_together_are_one_missed_answer(site: Callable[..., Site]) -> None:
    """A project asks for itself, its roadmap and its inputs at once. That
    all three take too long says nothing of the server, which answers what
    else it is asked. Time runs out ten times as fast here."""
    s = site(shop, page_world)
    page = s.page
    page.add_init_script("const wait = AbortSignal.timeout.bind(AbortSignal); AbortSignal.timeout = ms => wait(ms / 10);")
    page.reload()
    settled(page)
    page.evaluate("""() => { window.wasGone = false; new MutationObserver(() => { wasGone ||= !document.getElementById('gone').hidden; })
        .observe(document.getElementById('gone'), {attributes: true}); }""")
    late: list[str] = []
    page.on("requestfailed", lambda request: late.append(request.url.removeprefix(s.origin)))
    for path in ("project", "roadmap", "inputs"):
        page.route(f"**/api/{path}", lambda route: None)
    go(page, f"#/project/{BAKERY}")
    soon(page, lambda: {"/api/project", "/api/roadmap", "/api/inputs"} <= set(late))
    page.wait_for_timeout(500)
    assert not page.evaluate("wasGone"), late


def check_a_slow_server_is_given_the_time_it_needs(site: Callable[..., Site]) -> None:
    """Every load takes 8 s, longer than the first may take: the next is
    given twice as long, so the page gets there."""
    s = site(shop, page_world)
    page = s.page
    settled(page)

    def late(route: Route) -> None:
        got = route.fetch()
        page.wait_for_timeout(8_000)
        with contextlib.suppress(PlaywrightError):
            route.fulfill(response=got)

    page.route(POLLED, late)
    log_line(s, "Slow but sure")
    page.locator("#today li", has_text="Slow but sure").wait_for(timeout=22_000)


def check_the_third_question_nobody_answers_brings_the_bar(site: Callable[..., Site]) -> None:
    """Another request says at once whether the server is there, so whatever
    the page asks beside its questions is held here. From the third one on
    nobody says that the server is there, or the page would soon ask again."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    refused: list[Route] = []
    beside, held = re.compile("/api/(look|home|active)"), []
    page.route(beside, held.append)
    page.route("**/api/changes", lambda route: refused.append(route) or route.abort())
    questions = lambda: len(refused)  # noqa: E731
    page.route("**/api/hello", lambda route: route.abort() if questions() >= 3 else route.fallback())
    soon(page, lambda: questions() == 2)
    page.wait_for_timeout(500)
    assert not page.locator("#gone").is_visible(), "one question that fails is no news"
    bar(page, STOPPED).wait_for(timeout=2_000)
    assert questions() == 3, questions()
    page.wait_for_timeout(2_500)
    assert questions() == 3, "it goes on asking while the server is gone"
    for asked in ("**/api/changes", "**/api/hello", beside):
        page.unroute(asked)
    for route in held:
        route.continue_()
    page.locator("#gone").wait_for(state="hidden", timeout=7_000)
    log_line(s, "Greased the trays")
    page.locator("#today li", has_text="Greased the trays").wait_for(timeout=2 * WITHIN)
    s.trouble[:] = [text for text in s.trouble if "ERR_FAILED" not in text]


def check_another_version_reloads_a_tab_that_asks_every_second(site: Callable[..., Site]) -> None:
    """While the vault goes on changing, and with a load on its way that
    nobody answers: neither a question nor a load holds the reload back."""
    s = site(shop, page_world)
    page = s.page
    settled(page)
    reloads = loads(page)
    page.route(POLLED, lambda route: None)
    log_line(s, "Tray 0")
    page.wait_for_timeout(WITHIN)
    s.kill()
    s.start("99.0.0")
    started = time.monotonic()
    for n in range(1, 30):
        if reloads:
            break
        log_line(s, f"Tray {n}")
        page.wait_for_timeout(200)
    assert len(reloads) == 1, f"no reload in {time.monotonic() - started:.1f} s"
    print(f"  the page reloaded {time.monotonic() - started:.1f} s after the server was back as another version")
    page.wait_for_selector("#app[aria-busy=false]")
    without_a_server(s)



def a_thousand_notes(vault: Path) -> None:
    """Forty projects among them, and links between all."""
    shop(vault)
    for n in range(960):
        links = " ".join(f"[[Note {(n * k + 7) % 960}]]" for k in range(1, 6))
        ui_world.write(vault, f"{f'01-Projects/P{n % 40}' if n % 5 == 0 else f'02-Areas/A{n % 60}'}/Note {n}.md",
                       f"---\ntype: note\n---\n\n# Note {n}\n\n{links}\n" + "Some text of the note, a line.\n" * 40)
    for n in range(40):
        ui_world.write(vault, f"01-Projects/P{n}/P{n}.md", ui_world.project("building", "", "### Now\n- [ ] One\n- [ ] Two\n"))


def check_five_open_tabs_cost_next_to_nothing(site: Callable[..., Site]) -> None:
    """Five tabs of one login on a vault of 1,000 notes, each asking for
    itself over 20 s in which nothing changes. The limit is D6's 3% of a
    core on a Mac whose walk of the vault takes 6 ms and whose pass 90. Both
    are taken here once a second beside the server: what a machine does now
    and then takes it up to twice as long as the same work back to back."""
    s = site(a_thousand_notes, page_world)
    tabs = [s.page, s.beside(SHOP), s.beside(GARDEN), s.beside(SHOP, at=f"#/project/{BAKERY}"), s.beside(GARDEN, at="#/memories")]
    tabs[1].locator(KNOWN).wait_for(timeout=12_000)
    for page in tabs:
        settled(page)

    def spent() -> float:
        """The server's processor time so far, in seconds."""
        said = subprocess.run(["ps", "-o", "cputime=", "-p", str(s.process.pid)], capture_output=True, text=True, check=True).stdout
        return sum(float(part) * 60 ** n for n, part in enumerate(reversed(said.strip().split(":"))))

    walks: list[float] = []
    passes: list[float] = []

    def paced(_: int) -> None:
        for took, work in ((walks, lambda: lint.file_mtimes(s.vault)), (passes, lambda: re.findall(r"\w+|\W", pace.MEGABYTE))):
            began = time.process_time()
            work()
            took.append(time.process_time() - began)

    asked = [requests_of(page) for page in tabs]
    began, before = time.monotonic(), spent()
    all_the_while(s.page, 20, paced)
    seconds = time.monotonic() - began
    share = (spent() - before) / seconds
    questions = [[path for _, path in one].count("/api/changes") for one in asked]
    walk, a_pass = (sum(took) / len(took) for took in (walks, passes))
    limit = 2 * walk + a_pass / 5
    print(f"  the server took {share:.1%} of a core for five tabs' {sum(questions)} questions in {seconds:.0f} s; the limit is {limit:.1%}, "
          f"for a walk of {1000 * walk:.0f} ms and a pass of {1000 * a_pass:.0f}")
    assert all(0.7 * seconds <= many <= seconds + 1 for many in questions), questions
    assert share < limit


# --- a change without an answer, and what goes with a tab (v22/09) --------------

UNKNOWN = "No answer came, so this may be saved already."
MAY_NOT = "What you approved, discarded or added in the last seconds may not be saved."


def asked_changes(page: Page, path: str, *ends: str) -> list[tuple[str | None, dict]]:
    """The id and the body of each change that `page` asks `path` for from now
    on. One after the other they meet these `ends`: the server does it and its
    answer never arrives ("lost"), it never gets there ("failed"), or the
    server says that it is still at it ("working"). All later ones are
    answered."""
    asked: list[tuple[str | None, dict]] = []

    def meet(route: Route) -> None:
        body = route.request.post_data_json
        if path == "/api/objectives" and "request" not in body:
            return route.fallback()
        asked.append((route.request.headers.get("x-erudition-change"), body))
        end = ends[len(asked) - 1] if len(asked) <= len(ends) else ""
        if not end:
            return route.fallback()
        if end == "working":
            return route.fulfill(status=503, json={"error": "This is still at work.", "reason": "working"})
        if end == "lost":
            route.fetch()
        route.abort()

    page.route(f"**{path}", meet)
    return asked


def watch_the_bar(page: Page) -> None:
    """`window.bars` holds whatever the bar at the top says from now on."""
    page.evaluate("""() => { window.bars = []; new MutationObserver(() => window.bars.push(document.getElementById('gone').textContent))
        .observe(document.getElementById('gone'), {childList: true, attributes: true}); }""")


def add_objective(page: Page, words: str) -> None:
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type(words)
    page.keyboard.press("Enter")


def check_a_change_whose_answer_is_lost_is_asked_again_by_itself(site: Callable[..., Site]) -> None:
    """By the same id, so it is done once, and the page never says that its server is gone."""
    s, page = working(site)
    watch_the_bar(page)
    asked = asked_changes(page, "/api/objectives", "lost", "", "failed")
    for words in ("Fourth", "Fifth"):
        add_objective(page, words)
        objective(page, words).wait_for()
        page.locator("form.edit").wait_for(state="detached")
        assert note_of(s).count(words) == 1, words
    assert [body["request"]["text"] for _, body in asked] == ["Fourth", "Fourth", "Fifth", "Fifth"]
    ids = [id for id, _ in asked]
    assert ids[0] == ids[1] != ids[2] == ids[3] and None not in ids
    assert page.get_by_text("Not saved").count() == page.get_by_text("No answer").count() == 0 and page.evaluate("window.bars") == []
    expected_trouble(s, "ERR_FAILED")


def reworded_unheard(site: Callable[..., Site], at: str = "", ends: tuple[str, ...] = ("lost", "failed")) -> tuple[Site, Page]:
    """The answers to saving "In my words" over Second ended as `ends` says."""
    s, page = working(site, at=at)
    asked_changes(page, "/api/objectives", *ends)
    reword(page, "Second", "In my words")
    page.get_by_role("button", name="Save").click()
    page.locator("form.edit").get_by_text(UNKNOWN).wait_for()
    if "lost" in ends:
        objective(page, "In my words").wait_for()
        until(lambda: page.locator("form.edit input").count() == 1)
    return s, page


def would_ask(page: Page) -> bool:
    """Whether the browser asks before this tab goes."""
    return page.evaluate("!dispatchEvent(new Event('beforeunload', {cancelable: true}))")


def check_a_text_that_another_program_took_out_again_is_only_in_its_field(site: Callable[..., Site]) -> None:
    """Nobody heard that the reworded line was saved. The page saw it in the
    note, and then it went: the text counts as typed all along, so the page
    doesn't load another version over it."""
    s, page = reworded_unheard(site)
    write_objectives(s.vault, "- [ ] In my words\n", "")
    page.get_by_role("button", name="Add as a new objective").wait_for()
    reloads = loads(page)
    with another_version(s, page):
        pass
    bar(page, UPDATED).wait_for()
    page.wait_for_timeout(1_500)
    assert not reloads and page.get_by_label("Objective", exact=True).input_value() == "In my words", reloads
    page.get_by_role("button", name="Close").click()
    reloads_once(page, reloads)
    expected_trouble(s, "ERR_FAILED")
    without_a_server(s)


def check_it_is_only_there_too_when_its_whole_note_went(site: Callable[..., Site]) -> None:
    for at in ("", f"#/note/{BAKERY}"):
        s, page = reworded_unheard(site, at)
        (s.vault / BAKERY).unlink()
        page.get_by_text("This is gone. Your text is still here to copy.").wait_for()
        assert page.locator("form.edit input").input_value() == "In my words" and would_ask(page), at
        expected_trouble(s, "ERR_FAILED")


def check_it_is_only_there_too_when_nobody_saw_the_line_go(site: Callable[..., Site]) -> None:
    """The person is in another view, or the server was gone meanwhile."""
    for is_elsewhere in (True, False):
        s, page = reworded_unheard(site)
        if is_elsewhere:
            go(page, "#/search")
            assert would_ask(page)
        reloads = loads(page)
        s.kill()
        write_objectives(s.vault, "- [ ] In my words\n", "")
        s.start("99.0.0")
        bar(page, UPDATED).wait_for()
        page.wait_for_timeout(2_500)
        assert not reloads and would_ask(page), is_elsewhere
        if not is_elsewhere:
            assert page.locator("form.edit input").input_value() == "In my words"
        expected_trouble(s, "ERR_FAILED")
        without_a_server(s)


def check_a_form_whose_line_comes_back_another_way_finds_it_again(site: Callable[..., Site]) -> None:
    """The save never got there. The line is cut out and pasted back ticked,
    or under another one: the form is in its row again, to be saved."""
    for back in ("- [x] Second\n", "  - [ ] Second\n"):
        s, page = reworded_unheard(site, ends=("failed", "failed"))
        write_objectives(s.vault, "- [ ] Second\n", "")
        page.get_by_role("button", name="Add as a new objective").wait_for()
        write_objectives(s.vault, "- [ ] First\n", f"- [ ] First\n{back}")
        page.get_by_role("button", name="Add as a new objective").wait_for(state="detached")
        page.locator("form.edit").get_by_role("button", name="Save").click()
        page.locator("form.edit").wait_for(state="detached")
        assert back.replace("Second", "In my words") in note_of(s)
        expected_trouble(s, "ERR_FAILED")


def check_every_text_that_a_form_sent_unheard_stays_the_persons(site: Callable[..., Site]) -> None:
    """The first save was done, the second never got there, and then the first
    words are typed again: they stand in the note, and nobody heard of it."""
    s, page = reworded_unheard(site)
    page.wait_for_timeout(1_500)
    asked = asked_changes(page, "/api/objectives", "failed", "failed")
    page.locator("form.edit input").fill("In other words")
    page.locator("form.edit").get_by_role("button", name="Save").click()
    soon(page, lambda: len(asked) == 2)
    page.wait_for_timeout(1_500)
    page.locator("form.edit input").fill("In my words")
    page.locator("h1").first.click()
    write_objectives(s.vault, "- [ ] Third\n", "- [ ] Third\n- [ ] Fourth\n")
    objective(page, "Fourth").wait_for()
    assert would_ask(page)
    expected_trouble(s, "ERR_FAILED")


def check_a_form_stays_with_the_line_that_has_what_it_sent(site: Callable[..., Site]) -> None:
    """Another objective has the words that it began with."""
    s, page = working(site)
    write_objectives(s.vault, "- [ ] Third\n", "- [ ] Third\n- [x] Second \u2705 2026-03-09\n")
    page.wait_for_timeout(1_500)
    asked_changes(page, "/api/objectives", "lost", "failed")
    page.locator(".objective:not(.done)", has_text="Second").get_by_role("button", name="Change").click()
    page.get_by_role("button", name="Reword").click()
    page.locator("form.edit input").fill("In my words")
    page.get_by_role("button", name="Save").click()
    page.locator("form.edit").get_by_text(UNKNOWN).wait_for()
    objective(page, "In my words").locator("form.edit").wait_for()
    page.locator("form.edit input").fill("In my own words")
    page.get_by_role("button", name="Save").click()
    page.locator("form.edit").wait_for(state="detached")
    assert "- [ ] In my own words\n" in note_of(s) and "- [x] Second" in note_of(s)
    expected_trouble(s, "ERR_FAILED")


def check_a_form_never_moves_to_a_line_that_stood_beside_its_own(site: Callable[..., Site]) -> None:
    """It sent the words that another objective has, and nobody heard of it.
    Then its own line changes: it is still that one that Save changes."""
    s, page = working(site)
    asked_changes(page, "/api/objectives", "failed", "failed")
    reword(page, "Second", "Third")
    page.get_by_role("button", name="Save").click()
    page.locator("form.edit").get_by_text(UNKNOWN).wait_for()
    page.locator("h1").first.click()
    write_objectives(s.vault, "- [ ] Second\n", "- [x] Second\n- [ ] Fourth\n")
    objective(page, "Fourth").wait_for()
    objective(page, "Second").locator("form.edit input").fill("Third, and Second with it")
    page.locator("form.edit").get_by_role("button", name="Save").click()
    page.locator("form.edit").wait_for(state="detached")
    assert "- [x] Third, and Second with it\n" in note_of(s) and "- [ ] Third\n" in note_of(s)
    expected_trouble(s, "ERR_FAILED")


def old_menu(site: Callable[..., Site], old: str, new: str, before: str = "- [ ] Second\n") -> tuple[Site, Page]:
    """Second's menu, in a note that said `before`. While a person types
    nothing is drawn, so it still stands there after an agent changed `old`
    to `new`."""
    s, page = working(site)
    menus = page.get_by_role("button", name="Change: Second")
    if before != "- [ ] Second\n":
        write_objectives(s.vault, "- [ ] Second\n", before)
        soon(page, lambda: menus.count() == before.count("Second"))
    menus.first.click()
    page.get_by_role("button", name="Add an objective").click()
    page.keyboard.type("half a line")
    with page.expect_response(POLLED):
        write_objectives(s.vault, old, new)
    page.wait_for_timeout(300)
    return s, page


def in_its_row(page: Page, words: str, text: str, is_done: bool) -> None:
    """The only form with `text` stands under the objective `words`, a second later too."""
    row = page.locator(".objective.done" if is_done else ".objective:not(.done)", has_text=words)
    row.locator("form.edit").wait_for()
    page.wait_for_timeout(1_200)
    assert row.locator("form.edit input").input_value() == text and page.get_by_text("This changed meanwhile.").count() == 0


def check_reword_opens_from_a_menu_that_is_older_than_the_list(site: Callable[..., Site]) -> None:
    """The line was ticked meanwhile. Then it is unticked, by the agent again
    or by the person."""
    for is_person in (False, True):
        s, page = old_menu(site, "- [ ] Second\n", "- [x] Second \u2705 2026-03-10\n")
        page.get_by_role("button", name="Reword").click()
        page.locator(".objective.done").locator("form.edit input").fill("Mine")
        page.locator("h1").first.click()
        if is_person:
            objective(page, "Second").get_by_role("checkbox").click()
            toast(page, "Unticked.")
        else:
            write_objectives(s.vault, "- [x] Second \u2705 2026-03-10\n", "- [ ] Second\n")
        in_its_row(page, "Second", "Mine", is_done=False)


def check_reword_opens_from_a_menu_whose_line_was_there_twice(site: Callable[..., Site]) -> None:
    s, page = old_menu(site, "- [ ] Second\n- [ ] Second\n", "- [ ] Second\n", before="- [ ] Second\n- [ ] Second\n")
    page.get_by_role("button", name="Reword").click()
    in_its_row(page, "Second", "Second", is_done=False)


def check_reword_says_so_when_there_is_no_such_objective_any_more(site: Callable[..., Site]) -> None:
    s, page = old_menu(site, "- [ ] Second\n", "- [ ] Theirs\n")
    page.get_by_role("button", name="Reword").click()
    page.get_by_text("\u201cSecond\u201d: This changed meanwhile.").wait_for()
    assert objective(page, "Theirs").count() == 1 and page.locator("form.edit input").input_value() == "half a line"


def check_a_form_stays_in_its_row_when_its_line_is_ticked(site: Callable[..., Site]) -> None:
    """The page can read the note with the tick in it before its own tick is
    answered, as when the vault's commit takes a while."""
    s, page = working(site)
    reword(page, "Second", "Mine")
    held = list[tuple[Route, APIResponse]]()
    page.route("**/api/objectives", lambda route: held.append((route, route.fetch())))
    for is_done in (True, False):
        with page.expect_response("**/api/thread"):
            objective(page, "Second").get_by_role("checkbox").click()
        soon(page, lambda: bool(held))
        page.wait_for_timeout(300)
        route, answer = held.pop()
        route.fulfill(response=answer)
        in_its_row(page, "Second", "Mine", is_done)
    page.unroute("**/api/objectives")
    page.locator("form.edit").get_by_role("button", name="Save").click()
    page.locator("form.edit").wait_for(state="detached")
    assert "- [ ] Mine\n" in note_of(s) and "Second" not in note_of(s)


def check_an_objective_added_unheard_from_a_loose_form_stays_typed(site: Callable[..., Site]) -> None:
    s, page = working(site)
    reword(page, "Second", "In my words")
    page.locator("h1").first.click()
    write_objectives(s.vault, "- [ ] Second\n", "- [ ] Theirs\n")
    adds = page.get_by_role("button", name="Add as a new objective")
    adds.wait_for()
    asked_changes(page, "/api/objectives", "lost", "failed")
    adds.click()
    page.locator("form.edit").get_by_text(UNKNOWN).wait_for()
    objective(page, "In my words").wait_for()
    page.locator("h1").first.click()
    write_objectives(s.vault, "- [ ] Theirs\n", "- [ ] Theirs\n- [ ] Fourth\n")
    objective(page, "Fourth").wait_for()
    assert would_ask(page) and page.locator("form.edit input").input_value() == "In my words"
    expected_trouble(s, "ERR_FAILED")


def check_the_first_words_typed_again_after_an_unheard_save_are_typed(site: Callable[..., Site]) -> None:
    """The note has others by now, so they stand in the form only."""
    s, page = reworded_unheard(site)
    page.locator("form.edit input").fill("Second")
    assert would_ask(page)
    page.locator("form.edit").get_by_role("button", name="Save").click()
    page.locator("form.edit").wait_for(state="detached")
    assert "- [ ] Second\n" in note_of(s) and not would_ask(page)
    expected_trouble(s, "ERR_FAILED")


def check_a_blank_at_the_end_doesnt_take_a_form_from_its_line(site: Callable[..., Site]) -> None:
    """Typed on while the save was on its way, which cuts the blank."""
    s, page = working(site)
    held: list[Route] = []
    page.route("**/api/objectives", lambda route: held.append(route) if "request" in route.request.post_data_json and not held else route.fallback())
    reword(page, "Second", "Mine ")
    page.get_by_role("button", name="Save").click()
    soon(page, lambda: held)
    page.locator("form.edit input").fill("Mine and more")
    held[0].continue_()
    objective(page, "Mine").wait_for()
    page.locator("h1").first.click()
    write_objectives(s.vault, "- [ ] Mine\n", "- [x] Mine\n- [ ] Fourth\n")
    objective(page, "Fourth").wait_for()
    assert objective(page, "Mine").locator("form.edit input").input_value() == "Mine and more"


def check_a_change_that_stays_without_an_answer_may_be_saved(site: Callable[..., Site]) -> None:
    """The page says what it knows. Asked for again it is the same change; once
    something else was asked for, the same words are a new wish."""
    s, page = working(site)
    asked = asked_changes(page, "/api/objectives", "lost", "failed")
    add_objective(page, "Fourth")
    page.locator("form.edit").get_by_text(UNKNOWN).wait_for()
    assert page.get_by_text("Not saved").count() == 0 and note_of(s).count("Fourth") == 1
    page.locator("form.edit input").press("Enter")
    page.locator("form.edit").wait_for(state="detached")
    assert len({id for id, _ in asked}) == 1 and len(asked) == 3 and note_of(s).count("Fourth") == 1

    go(page, "#/settings/appearance")
    asked = asked_changes(page, "/api/settings", "lost", "lost")
    row, rail = page.locator("#set-appearance"), page.locator("#rail .switch")
    rail.get_by_role("button", name="Night").click()
    told = page.locator("#rail .account").get_by_text(UNKNOWN)
    told.wait_for()
    assert page.locator("#gone").is_visible()
    assert told.evaluate("el => { const at = el.getBoundingClientRect(); return at.top >= 0 && at.bottom <= innerHeight; }")
    for name in ("Day", "Night"):
        rail.get_by_role("button", name=name).click()
        rail.locator("[aria-pressed=true]", has_text=name).wait_for()
        page.locator("#rail .account .bad").wait_for(state="detached")
    row.locator("input[value=dark]:checked").wait_for()
    assert [body["appearance"] for _, body in asked] == ["dark", "dark", "light", "dark"] and len({id for id, _ in asked}) == 3
    expected_trouble(s, "ERR_FAILED")


def check_the_same_words_a_minute_later_are_a_new_wish(site: Callable[..., Site]) -> None:
    """The answers to the first were both lost. By then another tab can have
    changed it, and who asks for a compaction an hour later wants another one."""
    s, page = working(site)
    asked = asked_changes(page, "/api/compact", "lost", "lost")
    box = page.locator("form.compact").first
    for times in (2, 3):
        box.get_by_role("button", name="Compact").click()
        soon(page, lambda times=times: len(asked) == times)
        box.locator(".bad" if times == 2 else "p").first.wait_for()
        page.clock.fast_forward(61_000)
    assert asked[0][0] == asked[1][0] != asked[2][0]
    expected_trouble(s, "ERR_FAILED")

    s = site(normal)
    page, other = s.page, s.open(s.new_link())
    asked_changes(page, "/api/settings", "lost", "lost")
    day_or_night = lambda one, name: one.locator("#rail .switch").get_by_role("button", name=name)  # noqa: E731
    day_or_night(page, "Night").click()
    page.locator("#rail .account").get_by_text(UNKNOWN).wait_for()
    day_or_night(other, "Day").click()
    other.locator("#rail .switch [aria-pressed=true]", has_text="Day").wait_for()
    other.wait_for_timeout(500)
    page.clock.fast_forward(61_000)
    day_or_night(page, "Night").click()
    page.locator("#rail .switch [aria-pressed=true]", has_text="Night").wait_for()
    other.reload()
    other.locator("#rail .switch [aria-pressed=true]", has_text="Night").wait_for()
    expected_trouble(s, "ERR_FAILED")


def check_two_drafts_on_their_way_are_each_approved_once(site: Callable[..., Site]) -> None:
    """The second is asked for while the first is still out. Both answers to
    the first get lost, and it is approved again on a Home that is as old as
    that: the server knows that it was done."""
    s = reviewing(site)
    page, asked, held = s.page, list[tuple[str, str | None]](), list[Route]()

    def meet(route: Route) -> None:
        [name] = route.request.post_data_json["approve"]
        asked.append((name, route.request.headers.get("x-erudition-change")))
        if name != asked[0][0] or len(held) == 2:
            return route.fallback()
        route.fetch()
        held.append(route)

    def approves(words: str) -> None:
        draft(s, words).get_by_role("button", name="Approve").click()
        page.clock.fast_forward(UNDO_MS + 100)

    for path in ("changes", "home*"):
        page.route(f"**/api/{path}", lambda route: None)
    page.route("**/api/drafts", meet)
    approves("Labelled")
    soon(page, lambda: len(held) == 1)
    approves("Planned")
    soon(page, lambda: len(asked) == 2)
    held[0].abort()
    soon(page, lambda: len(held) == 2)
    held[1].abort()
    draft(s, "Labelled").get_by_text(UNKNOWN).wait_for()
    approves("Labelled")
    toast(page, "Already handled elsewhere: “Labelled the photos”.")
    first, second = ([id for one, id in asked if one == name] for name in (asked[0][0], asked[1][0]))
    assert len(first) == 3 and first[0] == first[1] and len(second) == 1 and second[0] not in first, asked
    assert log_of(s, MARCH_10).count("Labelled the photos") == log_of(s, MARCH_5).count("Planned the holiday menu") == 1
    expected_trouble(s, "ERR_FAILED")


def check_two_drafts_still_out_as_the_tab_closes_are_each_approved_once(site: Callable[..., Site]) -> None:
    """The tab sends both once more as it goes. The server did both and knows
    a draft that was handled, also by another id."""
    s = reviewing(site)
    page, sent, held = s.page, list[dict](), list[Route]()

    def meet(route: Route) -> None:
        sent.append(route.request.headers)
        if len(sent) > 2:
            return route.continue_()
        route.fetch()
        held.append(route)

    page.route("**/api/drafts", meet)
    for number, words in enumerate(("Labelled", "Planned"), 1):
        draft(s, words).get_by_role("button", name="Approve").click()
        page.clock.fast_forward(UNDO_MS + 100)
        soon(page, lambda number=number: len(held) == number)
    page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
    soon(page, lambda: len(sent) == 4)
    page.wait_for_timeout(500)
    assert all("x-erudition-leaving" in headers for headers in sent[2:]) and len({headers["x-erudition-change"] for headers in sent}) > 2
    assert log_of(s, MARCH_10).count("Labelled the photos") == log_of(s, MARCH_5).count("Planned the holiday menu") == 1


def check_a_change_that_the_server_is_still_at_is_waited_for(site: Callable[..., Site]) -> None:
    """A long one, such as a write that waits for a held file. It isn't said to
    be unknown as long as the server knows of it, also when an answer in
    between gets lost."""
    s, page = working(site)
    page.evaluate("""() => { window.told = []; new MutationObserver(() => window.told.push(document.body.innerText))
        .observe(document.body, {childList: true, subtree: true, characterData: true}); }""")
    asked = asked_changes(page, "/api/objectives", "failed", "working", "failed", "working", "working", "failed")
    add_objective(page, "Fourth")
    objective(page, "Fourth").wait_for()
    page.locator("form.edit").wait_for(state="detached")
    assert len({id for id, _ in asked}) == 1 and len(asked) == 7 and note_of(s).count("Fourth") == 1
    told = "\n".join(page.evaluate("window.told"))
    assert "No answer came" not in told and "Not saved" not in told and "has stopped" not in told
    expected_trouble(s, "ERR_FAILED", "503")


def check_a_change_that_is_never_answered_is_given_up(site: Callable[..., Site]) -> None:
    """Twice by the same id, within half a minute. The server answers
    everything else, so the page doesn't take it for gone."""
    _, page = working(site)
    watch_the_bar(page)
    asked: list[str | None] = []
    page.route("**/api/settings", lambda route: asked.append(route.request.headers.get("x-erudition-change")))
    page.locator("#rail .switch").get_by_role("button", name="Night").click()
    page.locator("#rail .account").get_by_text(UNKNOWN).wait_for(timeout=30_000)
    assert len(asked) == 2 and len(set(asked)) == 1 and page.evaluate("window.bars") == []


def check_a_save_on_its_way_isnt_sent_twice_or_taken_for_anothers(site: Callable[..., Site]) -> None:
    """The news that shows the reword comes before its answer. What is typed
    until then stays."""
    s, page = working(site)
    held: list[Route] = []
    page.route("**/api/objectives", held.append)
    reword(page, "Second", "Seventh")
    page.keyboard.press("Enter")
    soon(page, lambda: len(held) == 1)
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert len(held) == 1
    answer = held[0].fetch()
    page.keyboard.type(" and more")
    assert "- [ ] Seventh\n" in note_of(s)
    poll(page)
    page.evaluate("document.activeElement.blur()")
    page.wait_for_timeout(600)
    assert page.get_by_text("This changed meanwhile.").count() == 0
    held[0].fulfill(response=answer)
    toast(page, "Reworded.")
    assert page.locator("form.edit input").input_value() == "Seventh and more" and page.locator("form.edit .bad").count() == 0
    page.unroute("**/api/objectives")
    page.locator("form.edit input").press("Enter")
    until(lambda: "- [ ] Seventh and more\n" in note_of(s))


def check_an_older_answer_never_takes_a_newer_ones_place(site: Callable[..., Site]) -> None:
    s, page = working(site)
    page.route("**/api/changes", lambda route: None)
    held: list[Route] = []
    page.route("**/api/objectives", lambda route: route.fallback() if held else held.append(route))
    objective(page, "First").get_by_role("checkbox").click()
    soon(page, lambda: len(held) == 1)
    older = held[0].fetch()
    add_objective(page, "Fourth")
    objective(page, "Fourth").wait_for()
    held[0].fulfill(response=older)
    toast(page, "Ticked.")
    page.wait_for_timeout(300)
    assert objective(page, "Fourth").count() == 1 and objective(page, "First").get_by_role("checkbox").is_checked()


def check_a_list_read_beside_a_change_loses_neither_of_the_two(site: Callable[..., Site]) -> None:
    """The list is read while the change is on its way. Read before it was
    done, it hasn't what the change made; read after, it can have more than
    the change's answer. No later look helps here: none is answered."""
    def crossed(does: Callable[[Page], object]) -> tuple[Site, Page, Route, Callable[[], None]]:
        s, page = working(site)
        held, reads = list[Route](), [1]
        page.route("**/api/changes", lambda route: route.fulfill(json={"tags": {
            topic: tag if reads else "another" for topic, tag in route.request.post_data_json["have"].items()}}))
        page.route("**/api/thread", lambda route: None if reads else (reads.append(1), route.fallback()))
        page.route("**/api/objectives", held.append)
        does(page)
        soon(page, lambda: len(held) == 1)

        def the_agent_adds() -> None:
            (s.vault / BAKERY).write_text(note_of(s).replace("- [ ] Third\n", "- [ ] Third\n- [ ] By the agent\n"), encoding="utf-8", newline="\n")
            after = list[Request]()
            page.on("request", after.append)
            with page.expect_event("requestfinished", lambda request: request in after and request.url.endswith("/api/thread")):
                reads.clear()
                page.clock.fast_forward(2_000)
            page.wait_for_timeout(200)

        return s, page, held[0], the_agent_adds

    s, page, change, the_agent_adds = crossed(lambda page: add_objective(page, "Fourth"))
    the_agent_adds()
    change.continue_()
    page.locator("form.edit").wait_for(state="detached")
    assert objective(page, "Fourth").count() == objective(page, "By the agent").count() == 1

    s, page, change, the_agent_adds = crossed(lambda page: objective(page, "First").get_by_role("checkbox").click())
    older = change.fetch()
    the_agent_adds()
    change.fulfill(response=older)
    toast(page, "Ticked.")
    page.wait_for_timeout(200)
    assert objective(page, "By the agent").count() == 1 and objective(page, "First").get_by_role("checkbox").is_checked()


def check_day_and_night_say_that_they_werent_kept(site: Callable[..., Site]) -> None:
    s = site(normal)
    page, account = s.page, s.page.locator("#rail .account")
    page.route("**/api/settings", lambda route: route.fulfill(**ANSWER_503))
    account.get_by_role("button", name="Night").click()
    account.get_by_text("Not saved: Another program is writing to the vault. Try again.").wait_for()
    assert page.locator("#said").inner_text() == "Not saved: Another program is writing to the vault. Try again."
    assert account.get_by_role("button", name="Day").get_attribute("aria-pressed") == "true"
    page.unroute("**/api/settings")
    account.get_by_role("button", name="Night").click()
    account.locator("[aria-pressed=true]", has_text="Night").wait_for()
    assert account.locator(".bad").count() == 0
    expected_trouble(s, "503")


def check_a_day_or_night_that_is_saved_ends_what_was_said_of_one_before(site: Callable[..., Site]) -> None:
    """Wherever it is saved. Another setting says nothing about it, and what
    fails in Settings is told there alone."""
    s = site(normal)
    page, account, row = s.page, s.page.locator("#rail .account"), s.page.locator("#set-appearance")
    go(page, "#/settings/appearance")

    def picks(where: Locator, name: str) -> None:
        where.get_by_role("radio", name=name, exact=True).check(force=True)

    refuses, nobody = lambda route: route.fulfill(**ANSWER_503), lambda route: route.abort()  # noqa: E731
    for ends, says, saved in ((refuses, "Not saved: Another program", "Night"), (nobody, UNKNOWN, "Day")):
        page.route("**/api/settings", ends)
        account.get_by_role("button", name="Night").click()
        account.get_by_text(says).wait_for()
        page.unroute("**/api/settings")
        picks(page.locator("#set-motion"), "Reduced")
        page.locator("#set-motion").get_by_text("Saved").wait_for()
        assert account.locator(".bad").count() == 1
        picks(row, saved)
        row.get_by_text("Saved").wait_for()
        account.locator(".bad").wait_for(state="detached")
        account.locator("[aria-pressed=true]", has_text=saved).wait_for()
    page.route("**/api/settings", refuses)
    picks(row, "Night")
    row.get_by_text("Not saved: Another program").wait_for()
    assert account.locator(".bad").count() == 0
    expected_trouble(s, "503", "ERR_FAILED")


def is_asked_as_it_goes(s: Site, page: Page) -> bool:
    """Reloads the tab by its own doing. The browser's question is answered with staying."""
    asked = s.trouble.count("a dialog opened")
    page.evaluate("window.isHere = true; setTimeout(() => location.reload())")
    for _ in range(100):
        page.wait_for_timeout(50)
        if s.trouble.count("a dialog opened") > asked:
            s.trouble.remove("a dialog opened")
            return True
        with contextlib.suppress(PlaywrightError):
            if page.evaluate("!window.isHere && document.querySelector('#app')?.getAttribute('aria-busy') === 'false'"):
                return False
    raise AssertionError("it neither asked nor went")


def check_the_browser_asks_before_something_is_lost_and_not_else(site: Callable[..., Site]) -> None:
    s = reviewing(site)
    page, field = s.page, capture_field(s.page)
    page.locator("h1").first.click()
    assert not is_asked_as_it_goes(s, page)
    field.press_sequentially("half a line")
    assert is_asked_as_it_goes(s, page) and field.input_value() == "half a line"
    field.fill("")
    add_line(page, "Ask about the seeds")
    draft(s, "Labelled").get_by_role("button", name="Discard").click()
    assert not is_asked_as_it_goes(s, page), "what waits goes out with the page"
    until(lambda: inbox(s) == ["Ask about the seeds"] and "Labelled" not in waiting_in(s, MARCH_10))

    draft(s, "Planned").get_by_role("button", name="Edit").click()
    page.get_by_label("What happened").fill("My words")
    page.keyboard.press("Enter")
    toast(page, "Approved.")
    assert is_asked_as_it_goes(s, page), "a refusal would find nobody with the words"
    toast(page, "Approved.").get_by_role("button", name="Undo").click()
    page.get_by_role("button", name="Cancel").click()

    draft(s, "Planned").get_by_role("button", name="Discard").click()
    s.context.set_offline(True)
    assert is_asked_as_it_goes(s, page), "the browser is offline"
    s.context.set_offline(False)
    toast(page, "Discarded.").get_by_role("button", name="Undo").click()
    page.route("**/api/**", lambda route: route.abort())
    come_back(page)
    page.locator("#gone").get_by_text("Erudition doesn't answer.").wait_for()
    draft(s, "Planned").get_by_role("button", name="Discard").click()
    assert is_asked_as_it_goes(s, page), "the page knows that nobody answers"
    toast(page, "Discarded.").get_by_role("button", name="Undo").click()
    page.unroute("**/api/**")
    expected_trouble(s, "ERR_FAILED", "ERR_INTERNET_DISCONNECTED")


def check_the_browser_asks_for_a_change_on_its_way_only_until_it_is_over(site: Callable[..., Site]) -> None:
    """While the browser is offline. The event stands in for a reload, which
    without a net would lead away from the page."""
    s = site(normal)
    page, held, account = s.page, list[Route](), s.page.locator("#rail .account")
    asks = lambda: page.evaluate("!dispatchEvent(new Event('beforeunload', {cancelable: true}))")  # noqa: E731
    page.route("**/api/settings", held.append)
    account.get_by_role("button", name="Night").click()
    soon(page, lambda: len(held) == 1)
    assert not asks()
    s.context.set_offline(True)
    assert asks()
    held[0].fulfill(**ANSWER_503)
    account.get_by_text("Not saved: ").wait_for()
    assert not asks()
    s.context.set_offline(False)
    expected_trouble(s, "503", "ERR_INTERNET_DISCONNECTED")


def check_a_refusal_is_told_where_the_person_is(site: Callable[..., Site], shots: Path) -> None:
    """The view that is open shows no drafts: the foot names those that came
    back, says why and that they wait, or gives the words of one that is gone."""
    s = site(normal, permissions=["clipboard-read", "clipboard-write"])
    page, note = s.page, s.vault / MARCH_10

    def acts(words: str, name: str) -> None:
        go(page, "#/")
        draft(s, words).get_by_role("button", name=name, exact=True).click()
        go(page, "#/memories")

    def waits_out() -> None:
        page.clock.fast_forward(UNDO_MS + 100)

    acts("Labelled", "Discard")
    note.write_text(note.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    waits_out()
    toast(page, "“Labelled the photos” still waits. This draft changed. Read it again.")
    page.screenshot(path=shots / "refused-elsewhere.png")

    page.route("**/api/drafts", lambda route: route.fulfill(**ANSWER_503))
    acts("Labelled", "Approve")
    waits_out()
    toast(page, "“Labelled the photos” still waits. Not saved: Another program is writing to the vault. Try again.")
    page.unroute("**/api/drafts")
    asked = asked_changes(page, "/api/drafts", "failed", "failed")
    acts("Labelled", "Approve")
    waits_out()
    toast(page, f"“Labelled the photos”: {UNKNOWN}")
    assert len(asked) == 2 and page.get_by_text("Not saved").count() == 0

    go(page, "#/")
    draft(s, "Labelled").get_by_text(UNKNOWN).wait_for()
    draft(s, "Labelled").get_by_role("button", name="Edit").click()
    page.get_by_label("What happened").fill("My words")
    page.get_by_role("button", name="Save and approve").click()
    go(page, "#/memories")
    pending.resolve_pending(s.vault, load_interface(s.vault, load_manifest(s.vault)), ["d2"], today=ui_world.NOW.date())
    waits_out()
    gone = toast(page, "Already handled elsewhere: “Labelled the photos”.")
    gone.get_by_role("button", name="Copy your text").click()
    assert page.evaluate("navigator.clipboard.readText()") == "My words → 42 photos"
    go(page, "#/")
    assert page.get_by_label("What happened").input_value() == "My words"
    expected_trouble(s, "503", "ERR_FAILED")


def check_a_refused_objective_is_told_where_the_person_is(site: Callable[..., Site], shots: Path) -> None:
    """The view that is open doesn't show it: the foot names it and says why,
    and the note's view doesn't say it a second time."""
    s, page = working(site)
    thread, away, project, busy = page.evaluate("location.hash"), "#/memories", f"#/project/{BAKERY}", "Not saved: Another program is writing to the vault. Try again."

    def tick(words: str) -> None:
        objective(page, words).get_by_role("checkbox").click()

    def move(words: str) -> None:
        page.get_by_role("button", name=f"Change: {words}").click()
        page.get_by_role("button", name="Move to Later").click()

    def goes_on(start: str, does: Callable[[], object], says: str) -> None:
        held = list[Route]()
        go(page, start)
        page.route("**/api/objectives", held.append)
        does()
        soon(page, lambda: len(held) == 1)
        go(page, away)
        held[0].fulfill(**ANSWER_503)
        toast(page, says)
        page.unroute("**/api/objectives")

    def saves_a_reword() -> None:
        reword(page, "Third", "Fifth")
        page.keyboard.press("Enter")

    goes_on(thread, lambda: tick("First"), f"“First”: {busy}")
    page.screenshot(path=shots / "objective-refused-elsewhere.png")
    go(page, thread)
    assert page.locator("#app").get_by_text("Not saved").count() == 0 and not objective(page, "First").get_by_role("checkbox").is_checked()
    goes_on(thread, lambda: move("Second"), f"“Second”: {busy}")
    goes_on(project, lambda: tick("Flour"), f"“Flour”: {busy}")
    goes_on(thread, saves_a_reword, f"“Third”: {busy}")
    go(page, thread)
    assert page.locator("form.edit input").input_value() == "Fifth" and page.locator("form.edit").get_by_text(busy).count() == 1

    for start in (thread, project):
        page.clock.fast_forward(UNDO_MS + 100)
        go(page, start)
        tick("First")
        undo = toast(page, "Ticked.").get_by_role("button", name="Undo")
        go(page, away)
        page.route("**/api/objectives", lambda route: route.fulfill(**ANSWER_503))
        undo.click()
        toast(page, f"“First”: {busy}")
        page.unroute("**/api/objectives")
        (s.vault / BAKERY).write_text(note_of(s).replace("- [x] First", "- [ ] First").replace(" ✅ 2026-03-10", ""), encoding="utf-8", newline="\n")

    go(page, thread)
    reword(page, "Second", "Sixth")
    page.keyboard.press("Enter")
    undo = toast(page, "Reworded.").get_by_role("button", name="Undo")
    go(page, away)
    page.route("**/api/objectives", lambda route: route.fulfill(**ANSWER_503))
    undo.click()
    toast(page, f"“Sixth”: {busy}")
    expected_trouble(s, "503")


def check_a_refusal_whose_objective_is_out_of_sight_stands_under_the_list(site: Callable[..., Site], shots: Path) -> None:
    """Others came before it, so it is behind "Show all" by now, or the person
    closed its group. The foot doesn't repeat it, and nor does the list once
    the objective shows."""
    twice, before = "This objective is there twice", "".join(f"- [ ] Before {n}\n" for n in range(12))

    def refused(page: Page, words: str, meanwhile: Callable[[], object]) -> Locator:
        held = list[Route]()
        page.route("**/api/objectives", held.append)
        objective(page, words).get_by_role("checkbox").click()
        soon(page, lambda: len(held) == 1)
        meanwhile()
        held[0].continue_()
        told = page.get_by_text(f"“{words}”: {twice}")
        told.wait_for()
        assert page.locator(":visible", has_text=twice).and_(page.locator("p")).count() == 1 and page.locator("#toasts .toast").count() == 0
        page.unroute("**/api/objectives")
        return told

    s, page = working(site)
    told = refused(page, "Third", lambda: write_objectives(s.vault, THREE, f"{before}{THREE}- [ ] Third\n"))
    assert page.locator(".objective:visible").count() == 8
    page.screenshot(path=shots / "objective-refused-behind-show-all.png")
    page.get_by_role("button", name="Show all (18)").click()
    objective(page, "Third").get_by_text(twice).wait_for()
    assert told.count() == 0 and page.get_by_text(twice).count() == 1

    s, page = working(site)
    photos, later = "- [ ] Photos of the cakes\n", page.locator("summary", has_text="Later, ")
    later.click()

    def closes() -> None:
        write_objectives(s.vault, photos, photos + photos)
        later.click()

    refused(page, "Photos of the cakes", closes)


def check_a_refused_tick_is_told_where_a_project_has_no_objective_left(site: Callable[..., Site]) -> None:
    s = site(normal, page_world)
    page = s.page
    go(page, f"#/project/{BAKERY}")
    held = list[Route]()
    page.route("**/api/objectives", held.append)
    objective(page, "Holiday menu page").get_by_role("checkbox").click()
    soon(page, lambda: len(held) == 1)
    note = s.vault / BAKERY
    note.write_text(re.sub(r"(?m)^\s*- \[.\] .*\n", "", note_of(s)), encoding="utf-8", newline="\n")
    held[0].continue_()
    page.get_by_text("No objectives yet.").wait_for()
    page.get_by_text("This changed meanwhile, so it wasn't saved.").wait_for()


def check_a_lost_access_says_what_may_not_be_saved(site: Callable[..., Site]) -> None:
    """Only where something waited, and without a word of the vault. It may
    have got there all the same."""
    s = site(normal)
    refused = {"status": 403, "json": {"error": "This account no longer has access.", "reason": "access"}}
    for does, says in ((lambda page: add_line(page, "Ask about the seeds"), f"This account no longer has access. {MAY_NOT}"),
                       (lambda page: page.get_by_role("button", name="Discard").first.click(), f"This account no longer has access. {MAY_NOT}"),
                       (lambda page: None, "This account no longer has access.")):
        page = s.open(s.new_link())
        does(page)
        page.route("**/api/ping", lambda route: route.fulfill(**refused))
        come_back(page)
        page.get_by_text("This account no longer has access.").wait_for()
        assert squeeze(page.locator("body").inner_text()) == says
        assert "seeds" not in page.evaluate("JSON.stringify([{...sessionStorage}, {...localStorage}])")
    expected_trouble(s, "403")
