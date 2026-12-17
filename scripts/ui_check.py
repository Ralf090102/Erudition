#!/usr/bin/env python3
"""Browser checks of the home screen, run by hand (not in CI):

  uv run --with playwright --with axe-playwright-python python scripts/ui_check.py [--shots <folder>] [--only <word>]

Each check starts the real server on `tests/ui_world.py`, a made-up vault,
in a temp home, and drives the page with headless Chromium (install it once
with `playwright install chromium`). The server's clock starts at
`ui_world.NOW`, so the vault's dates stay "today"; doctor is a stand-in."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import ui_world  # noqa: E402
from axe_playwright_python.sync_playwright import Axe  # noqa: E402
from playwright.sync_api import Browser, Locator, Page, sync_playwright  # noqa: E402

from erudition import logline, pending, verdicts  # noqa: E402
from erudition.interface import load_interface  # noqa: E402
from erudition.manifest import load_manifest  # noqa: E402

CHILD = """\
import sys
import ui_world
ui_world.shift_clock()
from erudition import ui
sys.exit(ui.run(["--no-open"], ui.Limits(), (sys.executable, "-c", "print('{}')")))
"""
EVIL = "<img src=x onerror=alert(1)>"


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
        self.context = browser.new_context(**{"viewport": {"width": 1280, "height": 900}, "timezone_id": "Europe/Paris", **context})
        self.page = self.open(self.link)

    def open(self, url: str | None = None) -> Page:
        page = self.context.new_page()
        page.on("console", lambda message: self.trouble.append(message.text) if message.type in ("error", "warning") else None)
        page.on("pageerror", lambda error: self.trouble.append(str(error)))
        page.on("dialog", lambda dialog: (self.trouble.append("a dialog opened"), dialog.dismiss()))
        page.on("request", lambda request: None if request.url.startswith(self.origin) else self.trouble.append(request.url))
        page.goto(url or self.origin)
        page.wait_for_selector("#app[aria-busy=false]")
        return page

    def new_link(self, account: str = "") -> str:
        """What a second `erudition ui` prints, run as `account` ("" is personal)."""
        folder = {"CLAUDE_CONFIG_DIR": str(Path(os.environ["HOME"]) / f".claude-{account}")} if account else {}
        again = subprocess.run([sys.executable, "-c", CHILD], capture_output=True, text=True, timeout=30, env={**self.env, **folder})
        return again.stdout.strip().splitlines()[-1]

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
    text = squeeze(site.page.locator(f"#{panel}").inner_text())
    for want in wanted:
        assert squeeze(want) in text, f"{squeeze(want)!r} is not in {panel}: {text}"


def plain(site: Site, text: str) -> str:
    return site.page.evaluate("text => plain(text)", text)


def check_the_page_says_what_the_document_says(site: Callable[..., Site]) -> None:
    for change in STATES.values():
        s = site(change)
        show_everything(s.page)
        home = s.document()
        items = home["needs_you"]["items"]
        says(s, "needs", f"Needs you ({len(items)})" if items else "Nothing needs you.")
        assert s.page.title() == (f"({len(items)}) Erudition" if items else "Erudition")
        assert s.page.locator("#needs .item").count() == len(items)
        for item in items:
            says(s, "needs", plain(s, item["title"]), item["command"] or "", item.get("project", ""))
        for panel in ("activity", "health", "access", "projects"):
            if home[panel]["state"] != "ok":
                says(s, panel, home[panel]["message"], "couldn't be read" if home[panel]["state"] == "error" else "Off")
        if home["activity"]["state"] == "ok":
            new, groups = home["activity"]["new_count"], [g for day in home["activity"]["days"] for g in day["projects"]]
            assert s.page.locator("#activity h2 .new").count() == bool(new)
            assert s.page.locator("#activity .log").count() == sum(len(group["lines"]) for group in groups)
            for group in groups:
                says(s, "activity", group["name"], f"{group['commits']} commit" if group["commits"] else "",
                     *(plain(s, line["what"]) for line in group["lines"]))
            if not groups:
                says(s, "activity", "No activity in the last 14 days.")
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
                says(s, "projects", project["name"], f"{project['open_count']} open", *(plain(s, text) for text in project["next"]))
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
    says(s, "activity", f"{EVIL} and the bakery with code and bold")


def check_every_state_looks_right(site: Callable[..., Site], shots: Path) -> None:
    for name, change in STATES.items():
        for scheme in ("light", "dark"):
            s = site(change, color_scheme=scheme)
            s.page.screenshot(path=shots / f"{name}-{scheme}.png", full_page=True)
            show_everything(s.page)
            s.page.screenshot(path=shots / f"{name}-{scheme}-open.png", full_page=True)
            found = [v for v in Axe().run(s.page).response["violations"] if v["impact"] in ("serious", "critical")]
            assert not found, [(v["id"], v["nodes"][0]["html"]) for v in found]
            for width in (900, 450):
                s.page.set_viewport_size({"width": width, "height": 800})
                content, window = s.page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
                assert content <= window, f"{name} at {width} px is {content} px wide"
            s.page.screenshot(path=shots / f"{name}-{scheme}-450.png", full_page=True)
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
    assert s.page.locator("#needs h3").inner_text() == f"Drafts ({len(drafts)})"
    assert s.page.locator("#needs .item").count() == 8 + len(drafts)
    s.page.locator("#needs").get_by_role("button", name=f"Show all ({len(items) - len(drafts)})").click()
    assert s.page.locator("#needs .item").count() == len(items)


def check_one_column_fills_the_window(site: Callable[..., Site]) -> None:
    s = site(normal)
    for width in (2200, 1280, 900):
        s.page.set_viewport_size({"width": width, "height": 900})
        boxes = [panel.bounding_box() for panel in s.page.locator("section").all()]
        assert len(boxes) == 5
        assert all(box and box["x"] <= 24 and box["x"] + box["width"] >= width - 24 for box in boxes), f"{width} px: {boxes}"


def check_only_commands_for_this_machine_are_copied(site: Callable[..., Site]) -> None:
    s = site(normal)
    for words, buttons in (("Skills failed on this machine", 1), ("An access change", 1), ("Settings failed on desk-pc", 0),
                           ("attic has never reported", 0), ("old-pc has stopped reporting", 0)):
        item = s.page.locator("#needs .item", has_text=words)
        assert item.locator("code").count() == 1 and item.get_by_role("button", name="Copy command").count() == buttons, words


def check_links_name_existing_notes(site: Callable[..., Site]) -> None:
    s = site(much)
    show_everything(s.page)
    paths = s.page.eval_on_selector_all("a", "links => links.map(link => new URL(link.href).searchParams.get('path'))")
    assert paths and all(Path(path).is_file() for path in paths), [path for path in paths if not Path(path).is_file()]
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
    s.page.wait_for_selector("#activity h2 .new")
    assert s.page.evaluate("scrollY") == 300
    assert s.page.evaluate("document.querySelector('#health details').open")
    show_everything(s.page)
    assert s.page.locator("#activity .log", has_text="Back again").locator(".new").inner_text().strip() == "New"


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
        found = [v for v in Axe().run(theirs).response["violations"] if v["impact"] in ("serious", "critical")]
        assert not found, [(v["id"], v["nodes"][0]["html"]) for v in found]
        theirs.screenshot(path=shots / f"acme-{scheme}.png", full_page=True)
        theirs.set_viewport_size({"width": 450, "height": 800})
        content, window = theirs.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        assert content <= window
        theirs.screenshot(path=shots / f"acme-{scheme}-450.png", full_page=True)


def check_an_account_without_access_is_told(site: Callable[..., Site]) -> None:
    s = site(ui_world.with_acme)
    theirs = s.open(s.new_link("acme"))
    ui_world.break_lock(s.vault)
    theirs.get_by_role("button", name="Refresh").click()
    theirs.get_by_text("This account no longer has access.").wait_for()
    assert squeeze(theirs.locator("body").inner_text()) == "This account no longer has access."
    s.trouble[:] = [text for text in s.trouble if "403" not in text]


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
    assert s.page.locator("#needs h2").inner_text() == "Needs you (7)" and s.page.title() == "(7) Erudition"
    assert s.page.locator(".toast").all_inner_texts() == ["Approved.\nUndo", "Discarded.\nUndo"]
    assert D1 in waiting_in(s, MARCH_5), "sent before the undo time was over"
    until(lambda: not waiting_in(s, MARCH_5) and not waiting_in(s, MARCH_10))
    assert "- [[Bakery]] Planned the spring menu → Two questions (auto:session, acme) ^d1" in log_of(s, MARCH_5)
    assert "^d2" not in log_of(s, MARCH_10)
    assert [(r.id, r.verdict) for r in verdicts.read(s.vault)[0]] == [("d1", "edited"), ("d2", "discarded")]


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
    for box in s.page.get_by_role("checkbox").all():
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


# --- running ------------------------------------------------------------------


@contextmanager
def world(browser: Browser) -> Iterator[Callable[..., Site]]:
    """Makes servers for one check, each on a fresh vault. At its end no page
    may have logged an error or asked another host for anything."""
    sites: list[Site] = []

    def site(change: Callable[[Path], None], **context) -> Site:
        vault = ui_world.build(Path(tempfile.mkdtemp(prefix="ui-check-")), Env())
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
