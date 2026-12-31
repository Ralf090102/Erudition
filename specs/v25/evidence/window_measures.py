"""What the install's window costs, measured in a real browser (v25/03, checks 10 and 12):

    python specs/v25/evidence/window_measures.py late 10       ten installs of the stand-in: how long after the record the window has a step
    python specs/v25/evidence/window_measures.py idle          what a page asks for that nobody touches, over twice five minutes of its clock
    python specs/v25/evidence/window_measures.py idle 0.26.3   the same of that release

Run it as scripts/ui_check.py is run: with playwright and axe-playwright-python."""

from __future__ import annotations

import json
import os
import random
import statistics
import sys
import threading
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "tests"), str(REPO)]

import ui_check  # noqa: E402

ui_check.all_checks()
from playwright.sync_api import sync_playwright  # noqa: E402
from ui_check import page_world, shop, soon, world  # noqa: E402
from ui_checks import quiet, views  # noqa: E402
from update_world import NEXT, NOW  # noqa: E402

WATCH = """() => { const el = document.getElementById("steps"); window.seen = [];
  const look = () => { const done = el.hidden ? -1 : el.querySelectorAll("li.done").length;
    if (window.seen.at(-1)?.[1] !== done) window.seen.push([Date.now(), done]); };
  new MutationObserver(look).observe(el, {childList: true, subtree: true, attributes: true, characterData: true}); look(); }"""


class Record(threading.Thread):
    """When the record had how many steps done, by the real clock, looked at every 5 ms."""

    def __init__(self, path: Path):
        super().__init__(daemon=True)
        self.path, self.seen, self.is_over = path, [], False
        self.start()

    def run(self) -> None:
        while not self.is_over:
            try:
                done = len(json.loads(self.path.read_text(encoding="utf-8"))["done"])
            except (OSError, ValueError, KeyError):
                done = 0
            if not self.seen or self.seen[-1][1] != done:
                self.seen.append((time.time(), done))
            time.sleep(0.005)


def late(site, runs: int) -> None:
    lot, all_lags = random.Random(25), []
    here = views.Installed(site(shop, page_world), lambda machine: machine.pins(NEXT))
    machine = here.machine
    pages = [here.tab(), here.tab("#/")]
    for run in range(runs):
        takes = {step: round(lot.uniform(0.3, 3), 2) for step in views.STEPS}
        machine.uses(NOW)
        machine.says()
        machine.upgrades(takes=takes)
        (machine.home / "steps.json").unlink(missing_ok=True)
        views.says_update(pages[0], f"Erudition {NEXT} is ready to install.")
        views.pressed(pages[0])
        views.until_window(pages[0], f"Installing {NEXT}")
        views.show_steps(pages[1]).click()
        ahead = []
        for page in pages:
            before = time.time()
            ahead.append(page.evaluate("Date.now()") / 1000 - (before + time.time()) / 2)
            page.evaluate(WATCH)
        record = Record(machine.home / "steps.json")
        for page in pages:
            for _ in range(8):  # `soon` waits five seconds
                try:
                    soon(page, lambda page=page: views.window_of(page)["title"] == f"{NEXT} is in use")
                    break
                except AssertionError:
                    pass
        record.is_over = True
        written = {done: at for at, done in reversed(record.seen)}
        for page, late_by in zip(pages, ahead, strict=True):
            shown = {}
            for at, done in page.evaluate("window.seen"):
                for n in range(1, done + 1):
                    shown.setdefault(n, at / 1000 - late_by)
            lags = [shown[n] - written[n] for n in range(2, 8) if n in written and n in shown]
            all_lags += lags
            print(f"install {run + 1}, tab {pages.index(page) + 1}: {len(lags)} steps, at most {max(lags):.2f} s late", flush=True)
            page.locator("#steps").get_by_role("button", name="Close").click()
    ordered = sorted(all_lags)
    print(f"{len(ordered)} steps: median {statistics.median(ordered):.2f} s, 95 % within {ordered[int(len(ordered) * 0.95)]:.2f} s, at most {ordered[-1]:.2f} s")


def idle(site, version: str | None) -> None:
    def level(machine) -> None:
        machine.pins(NOW)
        machine.says()

    here = views.Installed(site(shop, page_world), level)
    if version:
        here.s.env |= {"PYTHONPATH": f"{views.released(here.s.vault.parent / 'as-released', version)}{os.pathsep}{here.s.env['PYTHONPATH']}", "PYTHONSAFEPATH": "1"}
        here.comes_back(NOW)
    page = here.tab("#/")
    assert (page.locator("#steps").count() == 0) == bool(version)
    page.wait_for_timeout(1_500)
    page.evaluate(quiet.LISTENS)
    for what in ("the first five minutes", "the five after them"):
        page.evaluate("window.asks.length = 0")
        quiet.goes_on(page, page.evaluate("Date.now()") + 300_000)
        asked = Counter(path.split("?")[0] for _, path in page.evaluate("window.asks"))
        print(f"{version or 'this version'}, {what}: " + ", ".join(f"{path} {asked[path]}" for path in ("/api/changes", "/api/ping", "/api/install")) + f", all {sum(asked.values())}", flush=True)


with sync_playwright() as play:
    browser = play.chromium.launch()
    with world(browser) as site:
        late(site, int(sys.argv[2])) if sys.argv[1] == "late" else idle(site, sys.argv[2] if len(sys.argv) > 2 else None)
    browser.close()
