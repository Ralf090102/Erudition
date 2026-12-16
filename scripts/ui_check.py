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
from playwright.sync_api import Browser, Page, sync_playwright  # noqa: E402

CHILD = """\
import datetime, sys
import ui_world
real = datetime.datetime
late = real.now(datetime.timezone.utc) - ui_world.NOW
class Shifted(real):
    @classmethod
    def now(cls, tz=None):
        return real.now(tz) - late
datetime.datetime = Shifted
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
        self.process = subprocess.Popen(
            [sys.executable, "-c", CHILD], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env={**os.environ, "PYTHONPATH": f"{REPO}{os.pathsep}{REPO / 'tests'}"})
        said = []
        for line in self.process.stdout or []:
            said.append(line)
            if line.startswith("http://"):
                break
        else:
            raise SystemExit(f"the server didn't start: {''.join(said)}")
        self.origin = said[-1].split("/login")[0]
        self.context = browser.new_context(**{"viewport": {"width": 1280, "height": 900}, "timezone_id": "Europe/Paris", **context})
        self.page = self.open(said[-1].strip())

    def open(self, url: str | None = None) -> Page:
        page = self.context.new_page()
        page.on("console", lambda message: self.trouble.append(message.text) if message.type in ("error", "warning") else None)
        page.on("pageerror", lambda error: self.trouble.append(str(error)))
        page.on("dialog", lambda dialog: (self.trouble.append("a dialog opened"), dialog.dismiss()))
        page.on("request", lambda request: None if request.url.startswith(self.origin) else self.trouble.append(request.url))
        page.goto(url or self.origin)
        page.wait_for_selector("#app[aria-busy=false]")
        return page

    def document(self) -> dict:
        return self.page.evaluate("fetch('/api/home').then(answer => answer.json())")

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
    assert s.page.locator("#needs .item").count() == 8
    s.trouble[:] = [text for text in s.trouble if "ERR_CONNECTION_REFUSED" not in text]


def check_a_reload_keeps_it_and_a_closed_tab_stops_it(site: Callable[..., Site]) -> None:
    s = site(normal)
    s.page.reload()
    s.page.wait_for_selector("#app[aria-busy=false]")
    assert not s.ended(12), "a reload stopped the server"
    second = s.open()
    s.page.close()
    assert not s.ended(12), "closing one of two tabs stopped the server"
    second.close()
    assert s.ended(15) and s.process.returncode == 0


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
