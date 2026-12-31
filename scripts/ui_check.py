#!/usr/bin/env python3
"""Browser checks of the page, run by hand (not in CI):

  uv run --with playwright --with axe-playwright-python python scripts/ui_check.py [--shots <folder>] [--only <word>]

This file holds the runner, the worlds and the helpers the checks share; the
checks themselves live in `scripts/ui_checks/<view>.py`, one file a view, so
the views can be built side by side (v17, T9).

Each check starts the real server on a made-up vault in a temp home
(`tests/ui_world.py`; for threads, notes and memories `tests/page_world.py`)
and drives the page with headless Chromium (install it once with
`playwright install chromium`). The clocks of the server and of the browser
start at `ui_world.NOW`, so the vault's dates stay "today". Doctor and the
`claude` that says what fills a context are stand-ins."""

from __future__ import annotations

import argparse
import atexit
import datetime as dt
import functools
import importlib
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import page_world  # noqa: E402
import ui_world  # noqa: E402
from axe_playwright_python.sync_playwright import Axe  # noqa: E402
from playwright.sync_api import Browser, Locator, Page, Request, Route, sync_playwright  # noqa: E402
from playwright.sync_api import Error as PlaywrightError  # noqa: E402

from erudition import logline, pending, themes, threadpage, ui, verdicts  # noqa: E402
from erudition.interface import load_interface  # noqa: E402
from erudition.manifest import load_manifest  # noqa: E402

CHILD = """\
import os
import sys
import ui_world
ui_world.shift_clock()
import erudition
from erudition import tailscale, ui
tailscale.installed = lambda: None
erudition.__version__ = os.environ.get("UI_CHECK_VERSION") or erudition.__version__
first = int(os.environ["UI_CHECK_PORTS"])
ui.PORTS = range(first, first + 99)
sys.exit(ui.run(sys.argv[1:] or ["--no-open"], ui.Limits(split_after=float(os.environ["UI_CHECK_SPLIT_AFTER"])), (sys.executable, "-c", "print('{}')")))
"""
SWEEPER = """\
import json, os, shutil, signal, socket, sys, time
folder, over = sys.argv[1], []

def lets_be_deleted(path):
    # platform: Windows deletes no read-only file, as git's objects are; elsewhere it is the folder that has to be writable.
    if not os.path.islink(path):
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass

def is_gone(path):
    lets_be_deleted(path)
    for place, folders, files in os.walk(path):
        for name in [*folders, *files]:
            lets_be_deleted(os.path.join(place, name))
    shutil.rmtree(path, ignore_errors=True)
    return not os.path.lexists(path)

def end_servers():
    for place, folders, files in os.walk(folder):
        if os.path.basename(place) == ".erudition" and "ui.json" in files:
            try:
                with open(os.path.join(place, "ui.json"), encoding="utf-8") as file:
                    said = json.load(file)
                socket.create_connection(("127.0.0.1", said["port"]), 1).close()
                os.kill(said["pid"], signal.SIGTERM if sys.platform == "win32" else signal.SIGKILL)
            except (OSError, ValueError, KeyError, TypeError):
                pass

for line in sys.stdin:
    over = [path for path in (*over, line.rstrip("\\n")) if not is_gone(path)]
away = 0
for _ in range(200):
    end_servers()
    was_away = not os.path.lexists(folder)
    away = away + 1 if is_gone(folder) and was_away else 0
    if away == 5:
        break
    time.sleep(0.2)
"""
"""Deletes one run's folder: of each check that is over, named on a line, and
all of it once the run has ended, also when that was killed, which is when no
line can come any more. Until then what still runs writes on, a git that a
server began among it, so the folder has to stay away for a moment. The
servers that it ends are those that the folder names and that answer."""
STARTS_AND_ENDS = """\
import subprocess, sys
subprocess.Popen([sys.executable, "-I", "-S", "-c", *sys.argv[1:]], stdin=sys.stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=subprocess.CREATE_NO_WINDOW)
"""
"""What starts the `SWEEPER` on Windows. A program that is ended there with
all it started (`taskkill /T`) is followed from each process to the ones it
started, and one whose starter has ended isn't found."""
EVIL = "<img src=x onerror=alert(1)>"
WIDTHS = (1280, 560, 400)


def own_ports() -> tuple[socket.socket, int]:
    """A hundred ports of this run's own: the first one stays bound for as long
    as it runs, so no run beside it and no real vault's page takes a port that
    a stopped server is to come back on. Returns that socket and the next port."""
    for n in range(80):
        first, held = 23_000 + (os.getpid() + n) % 80 * 100, socket.socket()
        try:
            held.bind(("127.0.0.1", first))
            return held, first + 1
        except OSError:
            held.close()
    raise SystemExit("80 other runs have every port")


HELD, PORTS = own_ports()


class Env:
    """What `ui_world.build` needs of pytest's monkeypatch."""

    def setenv(self, name: str, value: str) -> None:
        os.environ[name] = value

    def delenv(self, name: str, raising: bool = False) -> None:
        os.environ.pop(name, None)


class Site:
    """One server on one vault, and the pages open on it. The server asks
    on its own what fills a thread once the thread was listed for
    `split_after` seconds."""

    def __init__(self, browser: Browser, vault: Path, split_after: float = 0, **context):
        self.vault = vault
        self.trouble: list[str] = []
        self.env = {**os.environ, "PYTHONPATH": f"{REPO}{os.pathsep}{REPO / 'tests'}", "UI_CHECK_SPLIT_AFTER": str(split_after),
                    "UI_CHECK_PORTS": str(PORTS)}
        self.start()
        self.origin = "/".join(self.link.split("/")[:3])
        self.context = browser.new_context(**{"viewport": {"width": 1280, "height": 900}, "timezone_id": "Europe/Paris",
                                              "reduced_motion": "reduce", **context})
        self.context.clock.install(time=ui_world.NOW)
        self.context.add_init_script(f"({ANSWERS_HANDLED})()")
        self.page = self.open(self.link)

    def start(self, version: str = "") -> None:
        """Starts the server, as another `version` when one is given. After
        `kill` it is at the address it had, unless another program took that:
        `origin` stays the first one, `link` says where it is now."""
        self.process = subprocess.Popen(
            [sys.executable, "-c", CHILD], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env={**self.env, "UI_CHECK_VERSION": version})
        said = []
        for line in self.process.stdout or []:
            said.append(line)
            if line.startswith("http://"):
                break
        else:
            raise SystemExit(f"the server didn't start: {''.join(said)}")
        self.link = said[-1].strip()

    def stop(self) -> None:
        """As Ctrl-C does, which on Windows can't be sent to one program alone."""
        self.process.kill() if sys.platform == "win32" else self.process.send_signal(signal.SIGINT)
        assert self.ended(10)

    def kill(self) -> None:
        """Ends the server at once. `start` brings one back at its address, so the port has to be free again."""
        self.end()
        freed(self.link)

    def end(self) -> None:
        self.process.kill()
        self.process.wait(10)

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
        """For good: the next site's server takes another port if a program that this one was just starting still holds its own.
        An answer that a route of this check still waits for would else fail the next one."""
        for page in self.context.pages:
            page.unroute_all(behavior="ignoreErrors")
        self.context.close()
        self.end()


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


# --- helpers the checks share ---------------------------------------------------


def show_everything(page: Page) -> None:
    while (button := page.get_by_role("button", name=re.compile(r"^Show all"))).count():
        button.first.click()
    for fold in page.locator("summary").all():
        if not fold.evaluate("el => el.parentElement.open"):
            fold.click()


def squeeze(text: object) -> str:
    return " ".join(str(text).split())


def inner_texts(rows: Locator) -> list[str]:
    """The text of each of `rows` as the page draws it. Playwright finds the
    elements first and reads them after: one the page replaced in between
    gives its text without the spaces between its parts, so they are then
    found again."""
    for _ in range(50):
        read = rows.evaluate_all("found => found.every(el => el.isConnected) ? found.map(el => el.innerText) : null")
        if read is not None:
            return read
    raise AssertionError(f"the page never stopped replacing {rows}")


def style(one: Locator, name: str) -> str:
    """The computed style `name` of `one`. An element the page replaced
    between being found and being read has none, so it is then found again."""
    for _ in range(50):
        read = one.evaluate("(el, name) => el.isConnected ? getComputedStyle(el)[name] : null", name)
        if read is not None:
            return read
    raise AssertionError(f"the page never stopped replacing {one}")


def says(site: Site, panel: str, *wanted: object) -> None:
    text = squeeze(site.page.locator(f"#{panel}").text_content())
    for want in wanted:
        assert squeeze(want) in text, f"{squeeze(want)!r} is not in {panel}: {text}"


def plain(site: Site, text: str) -> str:
    return site.page.evaluate("text => import('/format.js').then(format => format.plain(text))", text)


def no_findings(page: Page) -> None:
    found = [v for v in Axe().run(page).response["violations"] if v["impact"] in ("serious", "critical")]
    assert not found, [(v["id"], v["nodes"][0]["html"]) for v in found]


def fits(page: Page, what: str) -> None:
    content, window = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    widest = "[...document.querySelectorAll('body *')].filter(el => !el.parentElement.closest('.wide') && el.getBoundingClientRect().right > innerWidth).map(el => el.parentElement.tagName + '.' + el.parentElement.className + ' > ' + el.tagName + '.' + el.className + ' ' + el.textContent.slice(0, 30)).slice(0, 8)"
    assert content <= window, f"{what} at {window} px is {content} px wide: {page.evaluate(widest)}"


LOGGED_OUT = "This tab isn't logged in. Run `erudition ui` again, or go back to the tab that is."


def bound_by(site: Site, account: str, thread: str) -> None:
    """What the hook of `account`'s session start in `thread` tells the server."""
    ui.tell_bound(site.vault, account, thread)


ENDED = "This tab's login has ended. Ask the agent in this thread to open Erudition again."
HELD = """() => document.documentElement.outerHTML + [...document.querySelectorAll('input, textarea')].map(el => el.value).join()
    + JSON.stringify(history.state) + document.title + location.href + JSON.stringify({...sessionStorage})"""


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
    """The drafts under the heading, which stays when the last one is gone."""
    return (site.vault / rel).read_text(encoding="utf-8").partition("## Log (pending)")[2].strip()


def until(holds: Callable[[], bool], within: float = 12) -> None:
    end = time.monotonic() + within
    while not holds():
        assert time.monotonic() < end, "never happened"
        time.sleep(0.1)


def is_free(port: int) -> bool:
    """Whether a server can take `port`, as Python's own takes one."""
    with socket.socket() as asked:
        if sys.platform != "win32":
            asked.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            asked.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def freed(link: str) -> None:
    """Waits for the port of a killed server: a program that it was just
    starting holds it for some milliseconds more."""
    port = int(link.split("/")[2].rsplit(":", 1)[1])
    end = time.monotonic() + 5
    while not is_free(port):
        if time.monotonic() > end:
            holds = subprocess.run(["lsof", "-nP", f"-iTCP:{port}"], capture_output=True, text=True).stdout if shutil.which("lsof") else "?"
            raise AssertionError(f"port {port} is still held after its server was killed, by\n{holds}")
        time.sleep(0.02)


def answered(site: Site) -> None:
    """The undo time is over and the server has answered."""
    with site.page.expect_response("**/api/drafts", timeout=12_000):
        pass
    site.page.locator(".toast", has_text="Saving").wait_for(state="detached")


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
    or without a query. An answer still on its way when the check ends
    meets a closed page, and is dropped; a failure while it is open (the
    server gone) is raised. A context that closes disposes its answers
    before its pages say they are closed."""
    def gone(error: PlaywrightError) -> bool:
        closed = page.is_closed() if hasattr(page, "is_closed") else "net::ERR" not in str(error)
        return "disposed" in str(error) or closed and "closed" in str(error)

    def handle(route: Route) -> None:
        try:
            got = route.fetch()
            document = got.json()
        except PlaywrightError as error:
            if not gone(error):
                raise
            return
        change(document)
        try:
            route.fulfill(response=got, json=document)
        except PlaywrightError as error:
            if not gone(error):
                raise

    page.route(re.compile(rf"{re.escape(path)}(\?.*)?$"), handle)


SEE = """seen => { for (const [name, value] of [['visibilityState', seen ? 'visible' : 'hidden'], ['hidden', !seen]])
        Object.defineProperty(document, name, {value, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); }"""
"""Hides or shows the tab. Headless Chromium never hides one: the check sets what the page reads and sends the browser's
event."""


def come_back(page: Page) -> None:
    """The tab was hidden and is shown again. One that reloads at that moment
    has already asked by itself."""
    try:
        page.evaluate(f"() => {{ const see = {SEE}; see(false); see(true); }}")
    except PlaywrightError as error:
        if "because of a navigation" not in str(error):
            raise


def close_tab(page: Page) -> float:
    """Closes a tab once it answers at once, and says how many seconds that
    took. Chrome gives a closing tab half a second to say goodbye and then
    ends it unheard, so one that a busy machine holds up says none."""
    def answers() -> bool:
        asked = time.monotonic()
        page.evaluate("0")
        return time.monotonic() - asked < 0.1

    until(answers)
    began = time.monotonic()
    page.close()
    return time.monotonic() - began


def ends_with(s: Site, page: Page) -> None:
    """The server ends by itself after `page`, its last tab, was closed."""
    took = close_tab(page)
    ended = s.ended(15)
    assert ended and s.process.returncode == 0, f"ended: {ended}, {s.process.returncode}; closing the tab took {took:.2f} s, and from 0.5 s on it says no goodbye"


def soon(page: Page, holds: Callable[[], bool]) -> None:
    """`until`, while the page goes on."""
    for _ in range(100):
        if holds():
            return
        page.wait_for_timeout(50)
    raise AssertionError("never happened")


def title(page: Page, words: str) -> None:
    page.locator("h1").first.filter(has_text=re.compile(rf"^{re.escape(words)}$")).wait_for()


def not_found(site: Site) -> None:
    """The browser logs each 404 it was given; this check asked for one."""
    site.trouble[:] = [text for text in site.trouble if "404" not in text]


def themed(theme: str, **more: str) -> Callable[[Path], None]:
    def change(vault: Path) -> None:
        shop(vault)
        threadpage.save_settings(vault, "personal", {"theme": theme, **more})
    return change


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


MOVING = """[...document.querySelectorAll('*')].filter(el => {
  const style = getComputedStyle(el), long = list => list.split(',').some(d => parseFloat(d) > 0);
  return long(style.transitionDuration) || style.animationName !== 'none' && long(style.animationDuration);
}).map(el => el.tagName + '.' + el.className).slice(0, 5)"""


def luminance(color: str) -> float:
    parts = [int(part) / 255 for part in re.findall(r"\d+", color)[:3]]
    red, green, blue = (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a: float, b: float) -> float:
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def objective(page: Page, words: str) -> Locator:
    return page.locator(".objective", has_text=words)


def note_of(site: Site, rel: str = BAKERY) -> str:
    return (site.vault / rel).read_text(encoding="utf-8")


def memory(page: Page, words: str) -> Locator:
    return page.locator(".memory", has_text=words)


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
    page.locator(KNOWN).wait_for() if not at else None
    return s, page


def reword(page: Page, words: str, text: str) -> None:
    page.get_by_role("button", name=f"Change: {words}").click()
    page.get_by_role("button", name="Reword", exact=True).click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type(text)


def agent(site: Site, size: int, rel: str = BAKERY, log: page_world.Transcript | None = None) -> page_world.Transcript:
    """The agent beside the tab reads one more note, which fills its context to `size`."""
    log = log or talk(site.vault)
    log.tool("mcp__my-notes__read_note", {"path": rel}, "x", size)
    save(site.vault, log)
    return log


def drawn_after(page: Page, happens: Callable[[], object]) -> None:
    """`happens`, and the page has loaded what it changed."""
    happens()
    up_to_date(page)
    page.wait_for_timeout(150)


def up_to_date(page: Page) -> None:
    """The page has every document as it is now: a question sent from here
    on is answered with the tags it named. The first answer may be to one
    that was on its way. The server may answer with what it saw a moment ago,
    so it is asked once that is no longer from before the change."""
    page.wait_for_timeout(1_000 * ui.Limits().look_every)
    for n in range(20):
        with page.expect_response("**/api/changes", timeout=12_000) as answered:
            page.clock.fast_forward(1_000)
        if n and answered.value.json()["tags"] == answered.value.request.post_data_json["have"]:
            return
    raise AssertionError("the page never caught up")


ANSWERS_HANDLED = """() => {
  window.asking = 0;
  const fetched = window.fetch;
  window.fetch = (...args) => {
    window.asking++;
    const done = () => setTimeout(() => window.asking--);
    return fetched(...args).then(answer => { answer.clone().text().then(done, done); return answer; }, error => { done(); throw error; });
  };
}"""
"""Counts the page's requests whose answers it hasn't read yet: each is
counted down a task after its body arrived, so the page's own handling of it,
and any redraw, has run by then."""


def focused(page: Page) -> str:
    return page.evaluate("document.activeElement.dataset.k ?? document.activeElement.tagName")


# --- what fills it, item by item (v16) -----------------------------------------

GARDEN = "thread-garden"
KNOWN = ".thread-panel .bar > .system"
"""The thread page's bar once what fills the context is known (v17/07)."""


def filled_in(site: Callable[..., Site], scheme: str = "light", before: Callable[[Site], object] = lambda s: None,
              wait: str = KNOWN, settled: bool = True) -> tuple[Site, Page]:
    """The garden thread's tab (ten prompts, a repeat, servers and skills it
    never used). `before` runs before the tab opens, to change what the
    server answers. Settled, the thread was asked again once the split was
    known, as the page does, and the account's settings are drawn. Not
    settled, only the page asks for the split: the server's own asking would
    make it known before the tab opens, now and then."""
    s = site(normal, page_world, color_scheme=scheme, split_after=0 if settled else 3600)
    before(s)
    page = s.beside(GARDEN)
    page.locator(wait).wait_for(timeout=12_000)
    if settled:
        page.locator("#fills .free").wait_for(timeout=12_000)
    return s, page


def rows(page: Page, within: str = "#fills .groups") -> list[str]:
    """The names on one level of the list, in order."""
    return inner_texts(page.locator(f"{within} > li > .line .name"))


def opens(page: Page, name: str) -> None:
    page.locator(".twisty", has=page.locator(".name", has_text=re.compile(rf"^{re.escape(name)}$"))).first.click()


def shots_at(page: Page, shots: Path, name: str, widths: tuple[int, ...] = WIDTHS) -> None:
    for width in widths:
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(50)
        fits(page, name)
        lines = page.evaluate("""[...document.querySelectorAll('#fills .line')].filter(el => el.offsetParent)
            .filter(el => el.scrollHeight > el.clientHeight + 2 || [...el.children].some(kid => kid.getBoundingClientRect().height > 26))
            .map(el => el.textContent)""")
        assert not lines, f"{name} at {width} px: rows wrap: {lines}"
        page.screenshot(path=shots / f"{name}-{width}.png", full_page=True)


# --- changing the set-up and compacting now (v16/07, 08) ---------------------------

LIVE = "for this account from each thread's next turn."


def settings_json(s: Site) -> dict:
    path = s.vault.parent / "home/.claude/settings.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def control(page: Page, name: str) -> Locator:
    return page.get_by_role("group", name=name)


def pressed(group: Locator) -> list[str]:
    return [b.inner_text() for b in group.get_by_role("button").all() if b.get_attribute("aria-pressed") == "true"]


def switch(page: Page, name: str) -> Locator:
    return page.get_by_role("switch", name=f"{name}, server")


def opened_setup(site: Callable[..., Site], scheme: str = "light", before: Callable[[Site], object] = lambda s: None) -> tuple[Site, Page]:
    """The garden thread with its servers and skills open, their controls drawn."""
    s, page = filled_in(site, scheme, before)
    opens(page, "Connected servers")
    opens(page, "Memory and notes")
    opens(page, "Skills")
    switch(page, "weather").wait_for(timeout=8_000)
    return s, page


def toast(page: Page, words: str) -> Locator:
    found = page.locator("#toasts .toast", has_text=words)
    found.wait_for(timeout=8_000)
    return found


def checked(toggle: Locator) -> bool:
    return toggle.get_attribute("aria-checked") == "true"


def server_off_and_on(s: Site, page: Page, shots: Path, scheme: str) -> None:
    weather = switch(page, "weather")
    assert checked(weather)
    tidy = control(page, "tidy, skill")
    assert inner_texts(tidy.get_by_role("button")) == ["On", "Name only", "Off"] and pressed(tidy) == ["On"]
    weather.click()
    said = toast(page, f"Off {LIVE}")
    assert not checked(weather)
    assert "mcp__weather" in settings_json(s)["permissions"]["deny"], settings_json(s)
    changed = page.locator("#fills .changed")
    changed.wait_for()
    assert squeeze(changed.locator("li").inner_text()) == "weather server, off Turn back on", changed.inner_text()
    no_findings(page)
    shots_at(page, shots, f"setting-{scheme}", (1280, 400))
    said.get_by_role("button", name="Undo").click()
    soon(page, lambda: checked(weather))
    assert "mcp__weather" not in json.dumps(settings_json(s)) and page.locator("#fills .changed").count() == 0
    weather.click()
    toast(page, f"Off {LIVE}")
    page.get_by_role("button", name="Turn back on weather").click()
    toast(page, f"On {LIVE}")
    soon(page, lambda: checked(weather) and page.locator("#fills .changed").count() == 0)
    assert "mcp__weather" not in json.dumps(settings_json(s))
    s.close()


def sent(s: Site) -> list[dict]:
    log = s.vault.parent / "bin/t3-sent.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


KEPT = {"id", "thread", "path", "kind", "state", "at", "date", "day", "generated_at", "modified", "updated", "checked_at", "deleted", "undo",
        "version", "line", "key", "group", "session", "host", "status", "type", "since"}
"""Fields the page works with. Every other text is one a note, a name or a
program could fill. The times among them (`since` with `at`, `modified` and
the rest) are times the server parsed: a row's `since` is its transcript's
last timestamp, taken only when it reads as a time."""


# --- the rail's data (v17/05's `rail` key, stubbed until it lands) --------------

RAIL = {
    "counts": {"memories": 214, "log_today": 12, "health_to_fix": 2, "new": 3, "waiting": 0, "near": 0},
    "projects": [{"letter": "B", "name": "Bakery", "path": "01-Projects/Bakery/Bakery.md", "threads": "1 thread working", "done": 2, "total": 5},
                 {"letter": "G", "name": "Garden", "path": "01-Projects/Garden/Garden.md", "threads": "1 thread idle", "done": 4, "total": 5}],
    "machines": [{"name": "This Mac", "state": "ok", "threads": 2, "last_seen": "2026-03-10T09:00:00+01:00"},
                 {"name": "Laptop", "state": "silent", "threads": None, "last_seen": "2026-03-01T09:00:00+01:00"}],
    "account": {"vault": "my-notes", "name": "Work", "reads": 5},
}
"""The plan's example of `/api/home`'s `rail`, on `page_world`'s projects."""


def railed(page: Page | object, rail: dict | None = None, **counts: int) -> dict:
    """Every `/api/home` answer to `page` (or a context) gains `rail`, as
    05 will give it. The dict returned is the one sent: change it and the
    next answer carries the change."""
    given = json.loads(json.dumps(rail or RAIL))
    given["counts"].update(counts)
    answers(page, "/api/home", lambda said: said.update(rail=given))  # type: ignore[arg-type]
    return given


def role_color(page: Page, role: str) -> str:
    """The computed colour a role (`--text-muted`) gives on this page now:
    `getPropertyValue` gives the unresolved `light-dark(...)`, a probe the
    colour itself."""
    return page.evaluate("""role => { const probe = document.createElement("i"); probe.style.color = `var(${role})`;
      document.body.append(probe); const said = getComputedStyle(probe).color; probe.remove(); return said; }""", role)


RED_ROLES = ("--accent", "--accent-fill", "--accent-surface", "--panel-accent", "--error")
"""The colour roles that are red, whatever the theme makes them."""


def red_uses(page: Page, allowed: dict[str, str] | None = None) -> list[dict]:
    """Every rendered element whose resting colour, background, border,
    outline, `accent-color` or SVG fill or stroke is one of `RED_ROLES`, each
    `{"at": a short selector path, "red": the property, "allowed": the reason
    from `allowed` (selector to reason) whose selector it matches, or None}`.
    The focused element is blurred first; hover, focus, selection and
    pseudo-elements are not walked. `color` counts where the element holds
    text of its own; a border or outline only where it is drawn."""
    return page.evaluate("""([roles, allowed]) => {
      document.activeElement?.blur?.();
      const reds = new Set(roles.map(role => { const probe = document.createElement("i"); probe.style.color = `var(${role})`;
        document.body.append(probe); const said = getComputedStyle(probe).color; probe.remove(); return said; }));
      const path = el => { const parts = []; for (let at = el; at && at !== document.body && parts.length < 4; at = at.parentElement) {
          parts.unshift(at.tagName.toLowerCase() + (at.id ? `#${at.id}` : "") + [...at.classList].map(c => `.${c}`).join("")); }
        return parts.join(" > "); };
      const ownText = el => [...el.childNodes].some(node => node.nodeType === 3 && node.textContent.trim());
      const uses = [];
      for (const el of document.body.querySelectorAll("*")) {
        if (!el.getClientRects().length) continue;
        const style = getComputedStyle(el);
        if (style.visibility !== "visible" || Number(style.opacity) === 0) continue;
        const red = [];
        if (ownText(el) && reds.has(style.color)) red.push("color");
        if (reds.has(style.backgroundColor)) red.push("background-color");
        for (const side of ["top", "right", "bottom", "left"])
          if (style[`border-${side}-style`] !== "none" && parseFloat(style[`border-${side}-width`]) > 0 && reds.has(style[`border-${side}-color`])) red.push(`border-${side}-color`);
        if (style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0 && reds.has(style.outlineColor)) red.push("outline-color");
        if (el.matches("input[type=checkbox], input[type=radio], input[type=range], progress") && reds.has(style.accentColor)) red.push("accent-color");
        if (el instanceof SVGElement) for (const paint of ["fill", "stroke"]) if (style[paint] !== "none" && reds.has(style[paint])) red.push(paint);
        if (!red.length) continue;
        const reason = Object.entries(allowed).find(([selector]) => el.matches(selector));
        for (const property of red) uses.push({at: path(el), red: property, allowed: reason ? reason[1] : null});
      }
      return uses;
    }""", [list(RED_ROLES), allowed or {}])


LOADS = {"home": "/api/home?poll=1", "active": "/api/active", "thread": "/api/thread", "settings": "/api/context-settings", "project": "/api/project"}
polls: dict[Page, Callable[[], None]] = {}


def poll(page: Page) -> None:
    """The page loads all it follows again, as when each had changed, without
    waiting for it: its questions are answered with tags of no document. The
    page pays no heed to an answer that crosses a load of its own, so it is
    told until each document was asked for, four times at most."""
    polls.pop(page, lambda: None)()
    tag_of_none, told, asked, times = f"changed {time.monotonic_ns()}", set[str](), set[str](), []

    def heard(request: Request) -> None:
        asked.update(kind for kind in told if LOADS[kind] in request.url)

    def stop() -> None:
        page.unroute("**/api/changes", other)
        page.remove_listener("request", heard)

    def other(route: Route) -> None:
        try:
            if len(times) == 4 or told and asked >= told:
                polls.pop(page, stop)()
                return route.fallback()
            got = route.fetch()
            tags = got.json()["tags"]
            told.update(topic.partition(":")[0] for topic, tag in tags.items() if tag)
            times.append(1)
            route.fulfill(response=got, json={**got.json(), "tags": {topic: tag and tag_of_none for topic, tag in tags.items()}})
        except PlaywrightError as error:
            if "disposed" not in str(error) and not page.is_closed():
                raise

    polls[page] = stop
    page.on("request", heard)
    page.route("**/api/changes", other)
    page.clock.fast_forward(2_000)


@contextmanager
def maybe_given_up() -> Iterator[None]:
    """For answering a load that was held: the page waits for one it starts
    by itself no longer than a few seconds, and then it is gone."""
    try:
        yield
    except PlaywrightError as error:
        if "already handled" not in str(error):
            raise


# --- a page that is left open (v21/25) ------------------------------------------

WITHIN = 2_000
"""What changed is on an open page this many ms later."""
QUESTIONS = {"/api/changes", "/api/hello"}
"""What a tab sends to ask whether anything changed: the question, and the
proof the server gives before it gets the key."""


def requests_of(page: Page) -> list[tuple[float, str]]:
    """Every request `page` sends from now on: when, and its path with the query."""
    sent: list[tuple[float, str]] = []
    page.on("request", lambda request: sent.append((time.monotonic(), "/" + request.url.split("/", 3)[3])))
    return sent


def set_seen(page: Page, seen: bool) -> None:
    page.evaluate(SEE, seen)


def log_line(site: Site, words: str) -> None:
    """Another program adds a line to today's Log."""
    note = site.vault / MARCH_10
    text = note.read_text(encoding="utf-8").replace("\n## Log (pending)", f"- [[Bakery]] {words} (manual)\n\n## Log (pending)", 1)
    fresh = note.with_suffix(".new")
    fresh.write_text(text, encoding="utf-8", newline="\n")
    fresh.replace(note)


def all_the_while(page: Page, seconds: int, change: Callable[[int], object]) -> None:
    """`change`, once a second."""
    for n in range(seconds):
        change(n)
        page.wait_for_timeout(1_000)


# --- running ------------------------------------------------------------------


@functools.cache
def this_run() -> tuple[Path, Callable[[Path], None]]:
    """The one folder that everything this run makes is in, and how to say
    that a folder in it is no longer needed. A process of its own deletes
    them (`SWEEPER`), by the Python below this environment, which `uv run
    --with` takes away with the run."""
    folder = Path(tempfile.mkdtemp(prefix="ui-check-"))
    apart: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    script = [STARTS_AND_ENDS, SWEEPER] if sys.platform == "win32" else [SWEEPER]
    sweeper = subprocess.Popen([getattr(sys, "_base_executable", None) or sys.executable, "-I", "-S", "-c", *script, str(folder)], stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", cwd=folder.parent, **apart)
    assert sweeper.stdin
    said = sweeper.stdin

    def is_over(one: Path) -> None:
        said.write(f"{one}\n")
        said.flush()

    def ends() -> None:
        said.close()
        until = time.monotonic() + 60
        sweeper.wait(60)
        while sys.platform == "win32" and folder.exists() and time.monotonic() < until:
            time.sleep(0.1)
        if folder.exists():
            print(f"left behind: {folder}", file=sys.stderr)

    atexit.register(ends)
    return folder, is_over


@contextmanager
def world(browser: Browser) -> Iterator[Callable[..., Site]]:
    """Makes servers for one check, each on a fresh vault that goes with it.
    At its end no page may have logged an error or asked another host for
    anything."""
    sites: list[Site] = []
    folders: list[Path] = []
    run, is_over = this_run()

    def another_folder() -> Path:
        folders.append(Path(tempfile.mkdtemp(prefix="", dir=run)))
        return folders[-1]

    def site(change: Callable[[Path], None], base: ModuleType = ui_world, **context) -> Site:
        vault = base.build(another_folder(), Env())
        change(vault)
        sites.append(Site(browser, vault, **context))
        return sites[-1]

    def beside(made: Callable[[Browser, Path], Site]) -> Site:
        """Another kind of `Site`, in a folder of its own."""
        sites.append(made(browser, another_folder()))
        return sites[-1]

    site.beside, site.made = beside, sites  # type: ignore[attr-defined]
    try:
        yield site
        trouble = [text for s in sites for text in s.trouble]
        assert not trouble, trouble
    finally:
        for s in sites:
            s.close()
        for folder in folders:
            is_over(folder)


VIEWS = ("shell", "home", "thread", "project", "settings", "views", "machines", "quiet")


def all_checks() -> list[tuple[str, Callable[..., None]]]:
    """Every check of every view's file, in the files' order and each file's own."""
    sys.modules.setdefault("ui_check", sys.modules[__name__])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    found = []
    for view in VIEWS:
        module = importlib.import_module(f"ui_checks.{view}")
        found += [(name.removeprefix("check_"), check) for name, check in vars(module).items()
                  if name.startswith("check_") and getattr(check, "__module__", "") == module.__name__]
    return found


@contextmanager
def pictured(site: Callable[..., Site], path: Path) -> Iterator[None]:
    """Every page as it is when a check fails, and what they logged."""
    try:
        yield
    except Exception:
        for n, page in enumerate(page for one in site.made for page in one.context.pages):  # type: ignore[attr-defined]
            with suppress(PlaywrightError):
                page.screenshot(path=f"{path}-{n}.png", full_page=True)
        print("the pages logged:", *[text for one in site.made for text in one.trouble], sep="\n  ")  # type: ignore[attr-defined]
        raise


def main() -> int:
    # What a shell starts in the background ignores Ctrl-C, and so do its children: two checks stop their server with it.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--shots", type=Path, default=Path(tempfile.gettempdir()) / "erudition-ui-shots")
    parser.add_argument("--only", default="", help="run the checks whose name holds this word (or one of these, comma-separated)")
    args = parser.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    checks = [(name, check) for name, check in all_checks() if any(word in f"check_{name}" for word in args.only.split(","))]
    red = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, check in checks:
            started = time.monotonic()
            try:
                with world(browser) as site, pictured(site, args.shots / f"failed-{name}"):
                    check(*[site, args.shots][: 1 + ("shots" in check.__annotations__)])
                print(f"ok   {name.replace('_', ' ')} ({time.monotonic() - started:.0f} s)", flush=True)
            except Exception:  # noqa: BLE001
                red += 1
                print(f"FAIL {name.replace('_', ' ')}\n{traceback.format_exc()}", flush=True)
        browser.close()
    print(json.dumps({"checks": len(checks), "failed": red, "shots": str(args.shots)}))
    return 1 if red or not checks else 0


if __name__ == "__main__":
    raise SystemExit(main())
