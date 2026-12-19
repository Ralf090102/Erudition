#!/usr/bin/env python3
"""Browser checks of the page, run by hand (not in CI):

  uv run --with playwright --with axe-playwright-python python scripts/ui_check.py [--shots <folder>] [--only <word>]

Each check starts the real server on a made-up vault in a temp home
(`tests/ui_world.py`; for threads, notes and memories `tests/page_world.py`)
and drives the page with headless Chromium (install it once with
`playwright install chromium`). The clocks of the server and of the browser
start at `ui_world.NOW`, so the vault's dates stay "today". Doctor and the
`claude` that says what fills a context are stand-ins."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import page_world  # noqa: E402
import ui_world  # noqa: E402
from axe_playwright_python.sync_playwright import Axe  # noqa: E402
from playwright.sync_api import Browser, Locator, Page, Route, sync_playwright  # noqa: E402

from erudition import logline, pending, themes, threadpage, ui, verdicts  # noqa: E402
from erudition.interface import load_interface  # noqa: E402
from erudition.manifest import load_manifest  # noqa: E402

CHILD = """\
import sys
import ui_world
ui_world.shift_clock()
from erudition import ui
sys.exit(ui.run(sys.argv[1:] or ["--no-open"], ui.Limits(), (sys.executable, "-c", "print('{}')")))
"""
EVIL = "<img src=x onerror=alert(1)>"
WIDTHS = (1280, 560, 400)


class Env:
    """What `ui_world.build` needs of pytest's monkeypatch."""

    def setenv(self, name: str, value: str) -> None:
        os.environ[name] = value

    def delenv(self, name: str, raising: bool = False) -> None:
        os.environ.pop(name, None)


class Site:
    """One server on one vault, and the pages open on it."""

    def __init__(self, browser: Browser, vault: Path, **context):
        self.vault = vault
        self.trouble: list[str] = []
        self.env = {**os.environ, "PYTHONPATH": f"{REPO}{os.pathsep}{REPO / 'tests'}"}
        self.process = subprocess.Popen(
            [sys.executable, "-c", CHILD], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.env)
        said = []
        for line in self.process.stdout or []:
            said.append(line)
            if line.startswith("http://"):
                break
        else:
            raise SystemExit(f"the server didn't start: {''.join(said)}")
        self.link = said[-1].strip()
        self.origin = "/".join(self.link.split("/")[:3])
        self.context = browser.new_context(**{"viewport": {"width": 1280, "height": 900}, "timezone_id": "Europe/Paris",
                                              "reduced_motion": "reduce", **context})
        self.context.clock.install(time=ui_world.NOW)
        self.page = self.open(self.link)

    def open(self, url: str | None = None) -> Page:
        page = self.context.new_page()
        page.on("console", lambda message: self.trouble.append(message.text) if message.type in ("error", "warning") else None)
        page.on("pageerror", lambda error: self.trouble.append(str(error)))
        page.on("dialog", lambda dialog: (self.trouble.append("a dialog opened"), dialog.dismiss()))
        page.on("request", lambda request: None if request.url.removeprefix("blob:").startswith(self.origin) else self.trouble.append(request.url))
        page.goto(url or self.origin)
        page.wait_for_selector("#app[aria-busy=false]")
        return page

    def new_link(self, account: str = "") -> str:
        """What a second `erudition ui` prints, run as `account` ("" is personal)."""
        folder = {"CLAUDE_CONFIG_DIR": str(Path(os.environ["HOME"]) / f".claude-{account}")} if account else {}
        again = subprocess.run([sys.executable, "-c", CHILD], capture_output=True, text=True, timeout=30, env={**self.env, **folder})
        return again.stdout.strip().splitlines()[-1]

    def beside(self, thread: str, account: str = "", at: str = "") -> Page:
        """The tab an agent opens beside `thread`, then moved to the hash `at`."""
        folder = {"CLAUDE_CONFIG_DIR": str(Path(os.environ["HOME"]) / f".claude-{account}")} if account else {}
        said = subprocess.run([sys.executable, "-c", CHILD, "--link"], capture_output=True, text=True, timeout=30,
                              env={**self.env, **folder, "T3CODE_THREAD_ID": thread})
        page = self.open(said.stdout.strip().splitlines()[-1])
        if at:
            go(page, at)
        return page

    def document(self) -> dict:
        return self.page.evaluate("""fetch('/api/home', {headers: {'X-Erudition-Key': sessionStorage.getItem('key')}})
            .then(answer => answer.json())""")

    def ended(self, within: float) -> bool:
        try:
            self.process.wait(within)
        except subprocess.TimeoutExpired:
            return False
        return True

    def close(self) -> None:
        self.context.close()
        self.process.kill()
        self.process.wait(10)


# --- vaults -------------------------------------------------------------------


def normal(vault: Path) -> None:
    """`ui_world` as it is."""


def much(vault: Path) -> None:
    """Forty drafts, long texts, many lines, and a project whose path needs
    encoding in a link."""
    long = "Compared three ways to store the watering schedule and kept the plain text one because it survives a lost phone. " * 4
    lines = "".join(f"- [[Garden]] Line {i} of the day → done (manual) ^m{i}\n" for i in range(30))
    drafts = "".join(f"- [[Garden]] {long if i % 5 == 0 else f'Draft {i}'} → ok (auto:session) ^q{i}\n" for i in range(40))
    odd = f"- [[Garden]] {EVIL} and [[Bakery|the bakery]] with `code` and **bold** (manual) ^evil\n"
    ui_world.daily(vault, "2026-03-10", odd + lines, drafts)
    for i in range(12):
        ui_world.write(vault, f"01-Projects/P{i}/P{i}.md", ui_world.project("paused", "", f"- [ ] Task of {i}\n"))
    ui_world.write(vault, "01-Projects/Bits & bolts #2/Bits & bolts #2.md",
                   ui_world.project("active", "", "- [ ] Sort **bolts**\n"))


STATES: dict[str, Callable[[Path], None]] = {
    "normal": normal, "quiet": ui_world.quiet, "failed": ui_world.break_lock, "off": ui_world.drop_interface, "much": much}


# --- checks -------------------------------------------------------------------


def show_everything(page: Page) -> None:
    while (button := page.get_by_role("button", name=re.compile(r"^Show all"))).count():
        button.first.click()
    for fold in page.locator("summary").all():
        if not fold.evaluate("el => el.parentElement.open"):
            fold.click()


def squeeze(text: object) -> str:
    return " ".join(str(text).split())


def says(site: Site, panel: str, *wanted: object) -> None:
    text = squeeze(site.page.locator(f"#{panel}").text_content())
    for want in wanted:
        assert squeeze(want) in text, f"{squeeze(want)!r} is not in {panel}: {text}"


def plain(site: Site, text: str) -> str:
    return site.page.evaluate("text => import('/format.js').then(format => format.plain(text))", text)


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


def no_findings(page: Page) -> None:
    found = [v for v in Axe().run(page).response["violations"] if v["impact"] in ("serious", "critical")]
    assert not found, [(v["id"], v["nodes"][0]["html"]) for v in found]


def fits(page: Page, what: str) -> None:
    content, window = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    widest = "[...document.querySelectorAll('body *')].filter(el => !el.parentElement.closest('.wide') && el.getBoundingClientRect().right > innerWidth).map(el => el.parentElement.tagName + '.' + el.parentElement.className + ' > ' + el.tagName + '.' + el.className + ' ' + el.textContent.slice(0, 30)).slice(0, 8)"
    assert content <= window, f"{what} at {window} px is {content} px wide: {page.evaluate(widest)}"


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
        assert story and projects and box
        assert (projects["x"] > story["x"] + story["width"]) == beside, f"{width} px"
        assert (box["x"] == projects["x"]) and (box["y"] < projects["y"]), f"{width} px"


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


LOGGED_OUT = "This tab isn't logged in. Run `erudition ui` again, or go back to the tab that is."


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


def check_an_account_without_access_is_told(site: Callable[..., Site]) -> None:
    s = site(ui_world.with_acme)
    theirs = s.open(s.new_link("acme"))
    ui_world.break_lock(s.vault)
    theirs.get_by_role("button", name="Refresh").click()
    theirs.get_by_text("This account no longer has access.").wait_for()
    assert squeeze(theirs.locator("body").inner_text()) == "This account no longer has access."
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


def bound_by(site: Site, account: str, thread: str) -> None:
    """What the hook of `account`'s session start in `thread` tells the server."""
    ui.tell_bound(site.vault, account, thread)


ENDED = "This tab's login has ended. Ask the agent in this thread to open Erudition again."
HELD = """() => document.documentElement.outerHTML + [...document.querySelectorAll('input, textarea')].map(el => el.value).join()
    + JSON.stringify(history.state) + document.title + location.href + JSON.stringify({...sessionStorage})"""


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


# --- drafts -------------------------------------------------------------------

MARCH_5, MARCH_10 = "Daily/2026-03-05.md", "Daily/2026-03-10.md"
D1, D2 = ui_world.DRAFTS["2026-03-05"].strip(), ui_world.DRAFTS["2026-03-10"].strip()


def reviewing(site: Callable[..., Site]) -> Site:
    """The normal vault, with both drafts in view."""
    return site(normal)


def draft(site: Site, words: str) -> Locator:
    return site.page.locator("#needs .item", has_text=words)


def log_of(site: Site, rel: str) -> str:
    return (site.vault / rel).read_text(encoding="utf-8").split("## Log (pending)")[0]


def waiting_in(site: Site, rel: str) -> str:
    return (site.vault / rel).read_text(encoding="utf-8").partition("## Log (pending)")[2]


def until(holds: Callable[[], bool], within: float = 12) -> None:
    end = time.monotonic() + within
    while not holds():
        assert time.monotonic() < end, "never happened"
        time.sleep(0.1)


def answered(site: Site) -> None:
    """The undo time is over and the server has answered."""
    with site.page.expect_response("**/api/drafts", timeout=12_000):
        pass
    site.page.locator(".toast", has_text="Saving").wait_for(state="detached")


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


# --- threads, notes, search, memories (v15) -----------------------------------

TALK = "33333333-2222-4333-8444-555555555555"
SHOP, BAKERY, OVEN = "thread-shop", "01-Projects/Bakery/Bakery.md", "01-Projects/Bakery/Oven.md"
ACCESS_LIST = "System/machines.toml"


def picture(width: int, height: int) -> bytes:
    """A grey PNG, so the screenshots show where an image stands."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = (b"\0" + b"\x99" * width) * height
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) + chunk(
        b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


LONG_NOTE = """\
---
type: note
tags: [oven, baking]
---

# Oven

It runs at **220 degrees**, see [[Bakery]] and [[Bakery#Decisions|the decisions]]. The maker is at <https://example.com/oven>.

![[oven.png]]
![[broken.png]]

## Times

| Bread | Minutes | Rack |
|:--|--:|:-:|
| Rye | 55 | low |
| Rolls with a name that is long enough to wrap in a narrow panel | 18 | middle |

- [x] Clean the filter
- [ ] Order a new door seal
  - the old one was 62 cm

```python
print("a line of code that is longer than a narrow panel can show without scrolling sideways in its own box")
```

```dataview
TABLE minutes FROM "Breads"
```

> [!note] Mind the door
> It stays hot for an hour.

""" + "\n\n".join(f"Paragraph {i} about how the oven behaves in winter." for i in range(30)) + "\n\n## The end\n\nBack to [[Bakery]].\n"
TODO = "\n".join(["## Objectives", "### Now", "- [x] Order form ✅ 2026-03-10", "- [ ] Holiday menu page", "- [ ] Ask for **prices**",
                  "  - [ ] Flour", "### Later", "- [ ] Photos of the cakes", "### Someday", "- [ ] A second oven", ""])


def talk(vault: Path) -> page_world.Transcript:
    """The personal account's session on the Bakery, bound to `SHOP`: reads
    in a row, two changes in one file, a compaction, and a Log line."""
    log = page_world.Transcript(TALK, vault.parent / "code" / "Shop-Site")
    log.prompt("Fix the order form")
    log.title("Order form and prices")
    for i, rel in enumerate((BAKERY, OVEN, "01-Projects/Garden/Garden.md", "01-Projects/Garden/Beds.md")):
        log.tool("mcp__my-notes__read_note", {"path": rel}, "x" * 24_000, 30_000 + 20_000 * i)
    log.compaction(167_000, 24_000)
    edits = [{"old_string": "# Oven\n\nIt runs at 200 degrees.", "new_string": "# Oven\n\nIt runs at 220 degrees, and needs ten minutes to get there."},
             {"old_string": "", "new_string": "Back to [[Bakery]]."}]
    log.tool("MultiEdit", {"file_path": str(vault / OVEN), "edits": edits}, "ok", 60_000)
    log.tool("mcp__my-notes__read_note", {"path": BAKERY}, "x" * 24_000, 70_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Bakery", "what": "Fixed the order form", "outcome": "Live"}, "Logged to …", 88_500)
    return log


def save(vault: Path, log: page_world.Transcript) -> None:
    threadpage.bind(vault, SHOP, str(log.save(vault.parent / "home" / ".claude")))


def write_objectives(vault: Path, old: str, new: str) -> None:
    """Someone else's change to the Bakery's note."""
    note = vault / BAKERY
    note.write_text(note.read_text(encoding="utf-8").replace(old, new), encoding="utf-8", newline="\n")


def shop(vault: Path) -> None:
    """`page_world` with that session, a long note, and objectives in Now and Later."""
    save(vault, talk(vault))
    text = (vault / BAKERY).read_text(encoding="utf-8")
    write_objectives(vault, text[text.index("## Objectives"):text.index("## Decisions")], TODO + "\n")
    ui_world.write(vault, OVEN, LONG_NOTE)
    (vault / "01-Projects/Bakery/oven.png").write_bytes(picture(600, 160))
    (vault / "01-Projects/Bakery/broken.png").write_bytes(page_world.PIXEL)
    ui_world.write(vault, "02-Archive/Old-Oven.md", "# Old oven\n\nThe oven before this one.\n")
    interface = (vault / "System/note-interface.toml").read_text(encoding="utf-8")
    ui_world.write(vault, "System/note-interface.toml", interface.replace("[folders]\n", '[folders]\narchive = "02-Archive"\n'))
    page_world.git(vault, "add", "-A")
    page_world.git(vault, "commit", "-qm", "more notes")
    page_world.git(vault, "push", "-q")


def go(page: Page, at: str) -> None:
    page.evaluate("at => { location.hash = at; }", at)
    page.wait_for_timeout(50)
    page.wait_for_selector("#app[aria-busy=false]")


def answers(page: Page, path: str, change: Callable[[dict], object]) -> None:
    """Make `change` to each answer the server gives to `path`, asked with
    or without a query."""
    def handle(route: Route) -> None:
        got = route.fetch()
        document = got.json()
        change(document)
        route.fulfill(response=got, json=document)

    page.route(re.compile(rf"{re.escape(path)}(\?.*)?$"), handle)


def come_back(page: Page) -> None:
    """What a browser sends when a hidden tab is shown again."""
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")


def soon(page: Page, holds: Callable[[], bool]) -> None:
    """`until`, while the page goes on."""
    for _ in range(100):
        if holds():
            return
        page.wait_for_timeout(50)
    raise AssertionError("never happened")


def title(page: Page, words: str) -> None:
    page.locator("h1").first.filter(has_text=re.compile(rf"^{re.escape(words)}$")).wait_for()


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


def not_found(site: Site) -> None:
    """The browser logs each 404 it was given; this check asked for one."""
    site.trouble[:] = [text for text in site.trouble if "404" not in text]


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


def themed(theme: str, **more: str) -> Callable[[Path], None]:
    def change(vault: Path) -> None:
        shop(vault)
        threadpage.save_settings(vault, "personal", {"theme": theme, **more})
    return change


def check_every_theme_reads_well(site: Callable[..., Site], shots: Path) -> None:
    """Each built-in theme, light and dark, beside a thread and at full width:
    it fits, axe finds nothing serious, the canvas is the theme's, and the
    0.17 bar's parts draw in the roles that answer for them (v17/02)."""
    for theme in themes.BUILT_IN:
        for scheme in ("light", "dark"):
            s = site(themed(theme), page_world, color_scheme=scheme)
            page = s.beside(SHOP)
            page.locator(".setup").wait_for()
            page.get_by_role("button", name="Show what fills it").click()
            page.locator("#fills .items").wait_for()
            for twisty in page.locator("#fills .items > .tree > li > .line .twisty").all():
                twisty.click()
            page.locator("#fills .setting").first.wait_for()
            colours = themes.palette(themes.BUILT_IN[theme], scheme)  # type: ignore[arg-type]
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(colours["canvas"]), theme
            for part, role in ((".setup", "contextSystem"), (".conversation", "contextConversation"), (".notes", "contextMemory")):
                drawn = page.locator(f".part{part}").first.evaluate("el => getComputedStyle(el).backgroundColor")
                assert drawn == rgb(colours[role]), (theme, scheme, part, drawn)
            for view in ("thread", "home"):
                if view == "home":
                    go(page, "#/")
                    title(page, "Today")
                for width in (400, 1280):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(50)
                    fits(page, f"{theme} {view}")
                    page.screenshot(path=shots / f"theme-{theme}-{view}-{scheme}-{width}.png", full_page=True)
                no_findings(page)
            s.close()


def rgb(colour: str) -> str:
    return "rgb({}, {}, {})".format(*(int(colour[i:i + 2], 16) for i in (1, 3, 5)))


DUSKY = '{"name": "Dusky", "canvas": "#15161e", "accent": "#9d8cf5"}'
"""A vault theme with a dark canvas: with one built-in, the choice between
themes is made with a theme of the vault's own."""


def dusky(vault: Path) -> None:
    shop(vault)
    folder = vault / themes.FOLDER
    folder.mkdir(parents=True)
    (folder / "Dusky.json").write_text(DUSKY, encoding="utf-8")


def check_the_look_changes_at_once_and_is_kept(site: Callable[..., Site]) -> None:
    s = site(dusky, page_world, color_scheme="light")
    page = s.page
    body = "getComputedStyle(document.body).backgroundColor"
    dusk = themes.theme_from("vault/Dusky", json.loads(DUSKY))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Dusky").check()
    until(lambda: page.evaluate(body) == rgb(themes.palette(dusk, "light")["canvas"]))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Dark").check()
    until(lambda: page.evaluate(body) == rgb(dusk.canvas or ""))
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Blue").check()
    blue = themes.palette(dusk, "dark", themes.ACCENTS["Blue"])["accent"]
    until(lambda: page.evaluate("getComputedStyle(document.querySelector('.segmented .choice:has(:checked)')).backgroundColor") == rgb(blue))
    assert threadpage.settings(s.vault, "personal") | {"open_in_threads": True} == {
        "open_in_threads": True, "theme": "vault/Dusky", "appearance": "dark", "accent": themes.ACCENTS["Blue"]}
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    assert page.evaluate(body) == rgb(dusk.canvas or "")
    for name in ("Dusky", "Dark", "Blue"):
        assert page.get_by_role("radio", name=name).is_checked(), name
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Theme's own").check()
    assert threadpage.settings(s.vault, "personal")["accent"] == ""
    with page.expect_response("**/api/settings"):
        page.get_by_role("radio", name="Ridge").check()
    until(lambda: page.evaluate(body) == rgb(themes.palette(themes.BUILT_IN["ridge"], "dark")["canvas"]))


def check_a_removed_built_in_draws_as_ridge(site: Callable[..., Site]) -> None:
    """A setting kept from 0.17 names a theme that is gone: the page draws
    Ridge and shows Ridge as the one chosen."""
    s = site(themed("dusk"), page_world, color_scheme="dark")
    ridge = themes.palette(themes.BUILT_IN["ridge"], "dark")
    assert s.page.evaluate("getComputedStyle(document.body).backgroundColor") == rgb(ridge["canvas"])
    assert s.page.get_by_role("radio", name="Ridge").is_checked()


FACES = {"Anton": "84px Anton", "Montserrat": "600 13px Montserrat", "DM Mono": "10.5px 'DM Mono'"}
TOKENS = {"section-label": "Anton, Impact, sans-serif", "body": "Montserrat, system-ui, sans-serif",
          "mono-label": "DM Mono, ui-monospace, monospace"}
APPLIED = """async families => {
  const width = family => {
    const probe = document.body.appendChild(document.createElement('span'));
    probe.textContent = 'Ridge 87% full, 783k of 900k';
    probe.style.fontFamily = family;
    probe.style.fontSize = '40px';
    return probe;
  };
  const probes = families.map(family => [width(family), width(family.split(',').slice(1).join(','))]);
  await document.fonts.ready;
  const told = probes.map(([face, fallback]) => face.getBoundingClientRect().width !== fallback.getBoundingClientRect().width);
  probes.flat().forEach(probe => probe.remove());
  return told;
}"""


def check_the_three_faces_load_with_the_network_blocked(site: Callable[..., Site]) -> None:
    """The bundled fonts come from the server itself: with every other host
    refused, each face loads, tokens.css names it, and text set in a token's
    family is drawn in the face and not in its fallback."""
    s = site(shop, page_world)
    s.context.route(re.compile(r"^(?!" + re.escape(s.origin) + r")https?://"), lambda route: route.abort())
    page = s.open()
    for family, font in FACES.items():
        loaded = page.evaluate("font => document.fonts.load(font).then(faces => faces.map(face => face.status))", font)
        assert loaded == ["loaded"], (family, loaded)
        assert page.evaluate("font => document.fonts.check(font)", font), family
    declared = page.evaluate("""names => names.map(name =>
        getComputedStyle(document.documentElement).getPropertyValue(`--typography-${name}-font-family`).trim())""", list(TOKENS))
    assert declared == list(TOKENS.values()), declared
    assert page.evaluate(APPLIED, declared) == [True, True, True]


def check_a_broken_theme_file_is_named_and_the_page_goes_on(site: Callable[..., Site]) -> None:
    def broken(vault: Path) -> None:
        shop(vault)
        folder = vault / themes.FOLDER
        folder.mkdir(parents=True)
        (folder / "Half.json").write_text('{"name": "Half", "accent": ', encoding="utf-8")
        (folder / "Mine.json").write_text('{"name": "Mine", "canvas": "#f4f1fb", "accent": "#7a3cc2"}', encoding="utf-8")

    s = site(broken, page_world)
    assert s.page.get_by_role("radio", name="Mine").count() == 1
    s.page.get_by_text("Not used: Half (isn't JSON (line 1)).").wait_for()


MOVING = """[...document.querySelectorAll('*')].filter(el => {
  const style = getComputedStyle(el), long = list => list.split(',').some(d => parseFloat(d) > 0);
  return long(style.transitionDuration) || style.animationName !== 'none' && long(style.animationDuration);
}).map(el => el.tagName + '.' + el.className).slice(0, 5)"""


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


def luminance(color: str) -> float:
    parts = [int(part) / 255 for part in re.findall(r"\d+", color)[:3]]
    red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a: float, b: float) -> float:
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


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
        assert page.locator(".hit").first.bounding_box()["height"] < 200, f"at {width} px a result is a column"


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


def objective(page: Page, words: str) -> Locator:
    return page.locator(".objective", has_text=words)


def note_of(site: Site, rel: str = BAKERY) -> str:
    return (site.vault / rel).read_text(encoding="utf-8")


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


def memory(page: Page, words: str) -> Locator:
    return page.locator(".memory", has_text=words)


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


def check_the_setting_is_kept(site: Callable[..., Site]) -> None:
    s = site(shop, page_world)
    box = s.page.get_by_label("Open this page in every new thread")
    assert box.is_checked()
    with s.page.expect_response("**/api/settings"):
        box.uncheck()
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert not box.is_checked() and threadpage.settings(s.vault, "personal")["open_in_threads"] is False


# --- what is typed stays, and lands where it was meant -------------------------

THREE = "- [ ] First\n- [ ] Second\n- [ ] Third\n"


def working(site: Callable[..., Site], at: str = "") -> tuple[Site, Page]:
    """The thread's tab, with First, Second and Third to do."""
    def change(vault: Path) -> None:
        shop(vault)
        write_objectives(vault, "- [ ] Holiday menu page\n", THREE)

    s = site(change, page_world)
    page = s.beside(SHOP, at=at)
    page.locator(".objective, .memory, .hit").first.wait_for()
    page.locator(".part.setup").wait_for() if not at else None
    return s, page


def reword(page: Page, words: str, text: str) -> None:
    page.get_by_role("button", name=f"Change: {words}").click()
    page.get_by_role("button", name="Reword").click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type(text)


def agent(site: Site, size: int, rel: str = BAKERY, log: page_world.Transcript | None = None) -> page_world.Transcript:
    """The agent beside the tab reads one more note, which fills its context to `size`."""
    log = log or talk(site.vault)
    log.tool("mcp__my-notes__read_note", {"path": rel}, "x", size)
    save(site.vault, log)
    return log


def drawn_after(page: Page, happens: Callable[[], object]) -> None:
    """`happens`, and the page has asked for the thread again since."""
    happens()
    for _ in range(2):
        with page.expect_response("**/api/thread", timeout=12_000):
            pass
    page.wait_for_timeout(150)


def focused(page: Page) -> str:
    return page.evaluate("document.activeElement.dataset.k ?? document.activeElement.tagName")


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


def check_an_unchanged_answer_draws_nothing(site: Callable[..., Site]) -> None:
    s, page = working(site, at="#/memories")
    page.wait_for_timeout(500)
    count = "window.drawn = 0; new MutationObserver(() => window.drawn++).observe(document.querySelector('#app'), {childList: true})"
    page.evaluate(count)
    for at, path in (("", "memories"), (f"#/note/{OVEN}", "note"), (f"#/note/{BAKERY}", "objectives")):
        if at:
            go(page, at)
            page.wait_for_timeout(500)
        page.evaluate("window.drawn = 0")
        with page.expect_response(f"**/api/{path}"):
            come_back(page)
        page.wait_for_timeout(300)
        assert page.evaluate("drawn") == 0, path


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


# --- what fills it, item by item (v16) -----------------------------------------

GARDEN = "thread-garden"


def filled_in(site: Callable[..., Site], scheme: str = "light", before: Callable[[Site], object] = lambda s: None,
              wait: str = ".part.setup", settled: bool = True) -> tuple[Site, Page]:
    """The garden thread's tab (ten prompts, a repeat, servers and skills it
    never used) with "Show what fills it" open. `before` runs before the
    tab opens, to change what the server answers. Settled, the thread was
    asked again once the split was known, as the page does."""
    s = site(normal, page_world, color_scheme=scheme)
    before(s)
    page = s.beside(GARDEN)
    page.locator(wait).wait_for()
    page.get_by_role("button", name="Show what fills it").click()
    if settled:
        page.locator("#fills").get_by_text("The model can hold 200k.", exact=False).wait_for(timeout=12_000)
    return s, page


def rows(page: Page, within: str = "#fills .items > .tree") -> list[str]:
    """The names on one level of the list, in order."""
    return page.locator(f"{within} > li > .line .name").all_inner_texts()


def opens(page: Page, name: str) -> None:
    page.locator(".twisty", has=page.locator(".name", has_text=re.compile(rf"^{re.escape(name)}$"))).first.click()


def shots_at(page: Page, shots: Path, name: str, widths: tuple[int, ...] = WIDTHS) -> None:
    for width in widths:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        fits(page, name)
        lines = page.evaluate("""[...document.querySelectorAll('#fills .line, #fills .chip')].filter(el => el.offsetParent)
            .filter(el => el.scrollHeight > el.clientHeight + 2 || [...el.children].some(kid => kid.getBoundingClientRect().height > 26))
            .map(el => el.textContent)""")
        assert not lines, f"{name} at {width} px: rows wrap: {lines}"
        page.screenshot(path=shots / f"{name}-{width}.png", full_page=True)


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


# --- changing the set-up and compacting now (v16/07, 08) ---------------------------

LIVE = "for this account from each thread's next turn."


def settings_json(s: Site) -> dict:
    path = s.vault.parent / "home/.claude/settings.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def control(page: Page, name: str) -> Locator:
    return page.get_by_role("group", name=name)


def pressed(group: Locator) -> list[str]:
    return [b.inner_text() for b in group.get_by_role("button").all() if b.get_attribute("aria-pressed") == "true"]


def opened_setup(site: Callable[..., Site], scheme: str = "light", before: Callable[[Site], object] = lambda s: None) -> tuple[Site, Page]:
    """The garden thread with its servers and skills open, their controls drawn."""
    s, page = filled_in(site, scheme, before)
    opens(page, "MCP tools")
    opens(page, "Skills")
    control(page, "weather, server").wait_for(timeout=8_000)
    return s, page


def toast(page: Page, words: str) -> Locator:
    found = page.locator("#toasts .toast", has_text=words)
    found.wait_for(timeout=8_000)
    return found


def check_a_server_turns_off_with_undo_and_back_on(site: Callable[..., Site], shots: Path) -> None:
    for scheme in ("light", "dark"):
        server_off_and_on(*opened_setup(site, scheme), shots, scheme)


def server_off_and_on(s: Site, page: Page, shots: Path, scheme: str) -> None:
    weather = control(page, "weather, server")
    assert weather.get_by_role("button").all_inner_texts() == ["On", "Off"] and pressed(weather) == ["On"]
    tidy = control(page, "tidy, skill")
    assert tidy.get_by_role("button").all_inner_texts() == ["On", "Name only", "Off"] and pressed(tidy) == ["On"]
    weather.get_by_role("button", name="Off").click()
    said = toast(page, f"Off {LIVE}")
    assert pressed(weather) == ["Off"]
    assert "mcp__weather" in settings_json(s)["permissions"]["deny"], settings_json(s)
    changed = page.locator("#fills .changed")
    changed.wait_for()
    assert squeeze(changed.locator("li").inner_text()) == "weather server, off Turn back on", changed.inner_text()
    unused = page.locator("#fills .unused li", has_text="weather")
    assert squeeze(unused.locator(".off").inner_text()) == "Off"
    no_findings(page)
    shots_at(page, shots, f"setting-{scheme}", (1280, 400))
    said.get_by_role("button", name="Undo").click()
    soon(page, lambda: pressed(weather) == ["On"])
    assert "mcp__weather" not in json.dumps(settings_json(s)) and page.locator("#fills .changed").count() == 0
    weather.get_by_role("button", name="Off").click()
    toast(page, f"Off {LIVE}")
    page.get_by_role("button", name="Turn back on weather").click()
    toast(page, f"On {LIVE}")
    soon(page, lambda: pressed(weather) == ["On"] and page.locator("#fills .changed").count() == 0)
    assert "mcp__weather" not in json.dumps(settings_json(s))
    s.close()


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


def sent(s: Site) -> list[dict]:
    log = s.vault.parent / "bin/t3-sent.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


def check_compact_now(site: Callable[..., Site], shots: Path) -> None:
    s = site(normal, page_world)
    page = s.beside(GARDEN)
    form = page.locator("form.compact")
    form.wait_for()
    box, button = form.get_by_role("textbox", name="What the compaction should keep, if anything"), form.get_by_role("button", name="Compact now")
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
    form.get_by_role("button", name="Compact now").click()
    form.get_by_text("Compaction asked").wait_for()
    answers(page, "/api/thread", lambda said: said["context"].update(compactions=said["context"]["compactions"] + 1))
    form.get_by_text("Compacted", exact=True).wait_for(timeout=12_000)
    assert form.get_by_role("button", name="Compact now").get_attribute("aria-disabled") is None
    page.set_viewport_size({"width": 400, "height": 900})
    no_findings(page)
    page.screenshot(path=shots / "compact-done-400-dark.png")
    (s.vault.parent / "bin/t3-pending").write_text("1")
    form.get_by_role("button", name="Compact now").click()
    form.get_by_text("The thread is waiting on a question.", exact=True).wait_for()
    assert len(sent(s)) == 1 and form.get_by_role("button", name="Compact now").get_attribute("aria-disabled") is None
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
    button = form.get_by_role("button", name="Compact now")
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


KEPT = {"id", "thread", "path", "kind", "state", "at", "date", "generated_at", "modified", "updated", "checked_at", "deleted", "undo",
        "version", "line", "key", "group", "session", "host", "status", "type"}
"""Fields the page works with. Every other text is one a note, a name or a
program could fill."""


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


# --- running ------------------------------------------------------------------


@contextmanager
def world(browser: Browser) -> Iterator[Callable[..., Site]]:
    """Makes servers for one check, each on a fresh vault. At its end no page
    may have logged an error or asked another host for anything."""
    sites: list[Site] = []

    def site(change: Callable[[Path], None], base: ModuleType = ui_world, **context) -> Site:
        vault = base.build(Path(tempfile.mkdtemp(prefix="ui-check-")), Env())
        change(vault)
        sites.append(Site(browser, vault, **context))
        return sites[-1]

    try:
        yield site
        trouble = [text for s in sites for text in s.trouble]
        assert not trouble, trouble
    finally:
        for s in sites:
            s.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--shots", type=Path, default=Path(tempfile.gettempdir()) / "erudition-ui-shots")
    parser.add_argument("--only", default="", help="run the checks whose name holds this word")
    args = parser.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    checks = [(name.removeprefix("check_"), check) for name, check in globals().items()
              if name.startswith("check_") and args.only in name]
    red = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, check in checks:
            started = time.monotonic()
            try:
                with world(browser) as site:
                    if "shots" in check.__annotations__:
                        check(site, args.shots)
                    else:
                        check(site)
                print(f"ok   {name.replace('_', ' ')} ({time.monotonic() - started:.0f} s)", flush=True)
            except Exception:  # noqa: BLE001
                red += 1
                print(f"FAIL {name.replace('_', ' ')}\n{traceback.format_exc()}", flush=True)
        browser.close()
    print(json.dumps({"checks": len(checks), "failed": red, "shots": str(args.shots)}))
    return 1 if red or not checks else 0


if __name__ == "__main__":
    raise SystemExit(main())
