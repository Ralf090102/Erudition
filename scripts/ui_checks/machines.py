"""The checks of another machine's page (v22/06): its name in the sidebar
leads there, the strip leads back, and Settings holds the switch, the codes
and the pairings.

Run by scripts/ui_check.py, which gives every name used here. Two real servers
play the two machines; `ui_world.Tailnet` stands in for Tailscale between
them, so a pass says nothing of the real `tailscale serve`."""

from __future__ import annotations

import http.client
import ssl
from types import SimpleNamespace
from urllib.parse import urlsplit

from playwright.sync_api import Dialog
from ui_check import *  # noqa: F403

from erudition.access import write_lock
from erudition.manifest import DEFAULT_MANIFEST_PATH

LAPTOP, DESK = "my-laptop", "desk-pc"
ACCOUNTS = ("", "acme")


class ThroughTheTailnet:
    """A question of the page, for `answers` and `poll`: Playwright's own
    `fetch` doesn't know the made-up names that the browser was given."""

    def __init__(self, route: Route, relay: int):
        self.route, self.relay, self.request = route, relay, route.request

    def fetch(self) -> object:
        to = urlsplit(self.request.url)
        if to.hostname == "127.0.0.1":
            return self.route.fetch()
        there = http.client.HTTPSConnection(str(to.hostname), to.port, timeout=30, context=ssl._create_unverified_context())
        there._create_connection = lambda _, within, *__: socket.create_connection(("127.0.0.1", self.relay), within)  # type: ignore[attr-defined]
        try:
            headers = {key: value for key, value in self.request.all_headers().items() if key not in ("host", "content-length", "accept-encoding") and key[0] != ":"}
            there.request(self.request.method, f"{to.path}?{to.query}".rstrip("?"), self.request.post_data_buffer, headers)
            answer = there.getresponse()
            body = answer.read()
            return SimpleNamespace(status=answer.status, headers=dict(answer.getheaders()), json=lambda: json.loads(body))
        finally:
            there.close()

    def fulfill(self, response: object, json: dict) -> None:
        self.route.fulfill(status=response.status, json=json)  # type: ignore[attr-defined]

    def fallback(self) -> None:
        self.route.fallback()


class Two:
    """`my-laptop` and `desk-pc`, a server on each, and one browser that opens
    pages of both. `change` makes the vault of `my-laptop`, of which `desk-pc`
    starts with a copy; `only_desk` changes that copy."""

    def __init__(self, browser: Browser, folder: Path, change: Callable[[Path], None], only_desk: Callable[[Path], None], released: bool, **context):
        vault = ui_world.build(folder, Env())
        change(vault)
        self.machines = ui_world.Machines(folder, vault, range(PORTS, PORTS + 40), range(PORTS + 40, PORTS + 90), released)
        self.vaults, self.trouble, self.refused = self.machines.vaults, [], []
        self.processes: dict[str, subprocess.Popen] = {}
        only_desk(self.vaults[DESK])
        for name, its_vault in self.vaults.items():
            os.environ["ERUDITION_HOST"] = name
            ui_world.doctor_result(its_vault, [ui_world.check("vault", "ok", "")])
            ui_world.doctor_result(its_vault, [ui_world.check("vault", "ok", "")], account="acme")
        os.environ["ERUDITION_HOST"] = LAPTOP
        self.links = {name: self.start(name) for name in self.vaults}
        self.machines.sync()
        self.browser = browser.browser_type.launch(args=[f"--host-resolver-rules={self.machines.tailnet.browser_rules}"])
        self.context = self.browser.new_context(**{"viewport": {"width": 1280, "height": 900}, "timezone_id": "Europe/Paris", "reduced_motion": "reduce",
                                                   "ignore_https_errors": True, **context})
        self.context.set_default_timeout(12_000)
        self.context.clock.install(time=ui_world.NOW)

    def _environment(self, name: str, account: str) -> dict[str, str]:
        return {**self.machines.environment(name, f".claude-{account}" if account else None), "UI_WORLD_CLOCK": "1"}

    def start(self, name: str, account: str = "") -> str:
        """Starts the server of a machine; the link it prints."""
        self.processes[name] = subprocess.Popen([sys.executable, "-c", ui_world.SERVES, "--no-open"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                text=True, env=self._environment(name, account))
        said = []
        for line in self.processes[name].stdout or []:
            said.append(line)
            if line.startswith("http://"):
                return line.strip()
        raise SystemExit(f"the server of {name} didn't start: {''.join(said)}")

    def kill(self, name: str) -> None:
        self.processes[name].kill()
        self.processes[name].wait(10)

    def new_link(self, name: str, account: str = "", thread: str = "") -> str:
        """What `erudition ui` prints there as `account`, beside `thread` if one is given."""
        again = subprocess.run([sys.executable, "-c", ui_world.SERVES, "--link" if thread else "--no-open"], capture_output=True, text=True, timeout=30,
                               env={**self._environment(name, account), **({"T3CODE_THREAD_ID": thread} if thread else {})})
        return next(line.strip() for line in reversed(again.stdout.splitlines()) if line.startswith("http://"))

    def open(self, name: str, account: str = "", at: str = "", thread: str = "") -> Page:
        """A new tab at that machine's own page, moved to the hash `at`."""
        page = self.context.new_page()
        page.on("console", lambda message: self.trouble.append(f"{message.text} {message.location.get('url')}") if message.type in ("error", "warning") else None)
        page.on("pageerror", lambda error: self.trouble.append(str(error)))
        page.on("request", lambda request: self._stays(page, request))
        page.on("response", lambda answer: self.refused.append((answer.status, urlsplit(answer.url).path)) if answer.status >= 400 else None)
        self._routes_through_the_tailnet(page)
        page.goto(self.new_link(name, account, thread))
        page.wait_for_selector("#app[aria-busy=false]")
        if at:
            go(page, at)
        return page

    def _routes_through_the_tailnet(self, page: Page) -> None:
        route, unroute, wrapped = page.route, page.unroute, {}

        def routes(url: object, handler: Callable) -> None:
            wrapped[handler] = lambda one: handler(ThroughTheTailnet(one, self.machines.tailnet.port))
            route(url, wrapped[handler])

        page.route, page.unroute = routes, lambda url, handler: unroute(url, wrapped.pop(handler))

    def _stays(self, page: Page, request: Request) -> None:
        """No page asks anyone but the server it came from."""
        if not request.is_navigation_request() and urlsplit(request.url).netloc not in ("", urlsplit(page.url).netloc) and not request.url.startswith("blob:"):
            self.trouble.append(f"{page.url} asked {request.url}")

    def tell(self, name: str, what: str, account: str = "", **body: object) -> dict:
        """What a person does there in another tab, without drawing one."""
        with self.tab(name, account) as page:
            return self.asks(page, what, **body)

    @contextmanager
    def tab(self, name: str, account: str = "") -> Iterator[Page]:
        """Another tab there, for a while."""
        page = self.open(name, account)
        try:
            yield page
        finally:
            page.close()

    @staticmethod
    def asks(page: Page, what: str, **body: object) -> dict:
        return page.evaluate("""([what, body]) => fetch(`/api/machines/${what}`, {method: "POST", body: JSON.stringify(body),
                headers: {"Content-Type": "application/json", "X-Erudition-Key": sessionStorage.getItem("key")}}).then(said => said.json())""", [what, body])

    def expects_no_answers(self) -> None:
        """The browser logs each question that a closed page or a stopped
        server didn't answer; anything else stays trouble."""
        self.trouble[:] = [text for text in self.trouble if not text.startswith("Failed to load resource")]

    def pair(self, host: str = LAPTOP, visitor: str = DESK) -> None:
        """The switch is on at `host`, and `visitor` may open its page."""
        with self.tab(host) as there, self.tab(visitor) as here:
            said = self.asks(there, "switch", on=True)
            assert said["why"] is None, said
            self.machines.sync()
            paired = self.asks(here, "pair", machine=host, code=self.asks(there, "code")["code"])
            assert paired == {"reason": None, "detail": None}, paired

    def close(self) -> None:
        self.browser.close()
        for process in self.processes.values():
            process.kill()
            process.wait(10)
        self.machines.closes()


def two(site: Callable[..., Site], change: Callable[[Path], None] = normal, only_desk: Callable[[Path], None] = normal, released: bool = True, **context) -> Two:
    return site.beside(lambda browser, folder: Two(browser, folder, change, only_desk, released, **context))  # type: ignore[attr-defined]


def machine_link(page: Page, name: str) -> Locator:
    return page.locator("#rail").get_by_role("link", name=f"Open {name}'s page")


def strip(page: Page) -> Locator:
    return page.locator("#away")


def goes_to(page: Page, name: str) -> None:
    """By its name in the sidebar, to that machine's Home."""
    machine_link(page, name).click()
    page.wait_for_url(re.compile(rf"^https://{name}\."))
    page.wait_for_selector("#app[aria-busy=false]")
    strip(page).get_by_text(name, exact=True).wait_for()


def long_log(vault: Path) -> None:
    """Both accounts' Log is several screens long."""
    lines = "".join(f"- [[Bakery]] Line {i} of the day → done (manual) ^m{i}\n" for i in range(60))
    ui_world.daily(vault, "2026-03-10", lines)


# --- there and back ---------------------------------------------------------------


def check_another_machines_page_opens_and_back_finds_the_view_as_it_was(site: Callable[..., Site]) -> None:
    """Eval 1, from the click on: the strip names the host, and the browser's
    Back finds the view, its scroll, its opened parts and a half-typed line."""
    s = two(site, long_log)
    s.pair()
    page = s.open(DESK, at="#/log")
    page.get_by_text("Line 0 of the day").wait_for()
    page.evaluate("scrollTo(0, 700)")
    page.get_by_label("Add to inbox", exact=True).fill("Half a line")
    goes_to(page, LAPTOP)
    assert urlsplit(page.url).fragment in ("", "/"), page.url
    title(page, "Tuesday 10 March")
    assert page.title().startswith(f"{LAPTOP} · "), page.title()
    page.go_back()
    page.wait_for_url(re.compile(r"^http://127\.0\.0\.1:\d+/#/log$"))
    page.wait_for_selector("#app[aria-busy=false]")
    soon(page, lambda: page.evaluate("scrollY") == 700)
    assert page.get_by_label("Add to inbox", exact=True).input_value() == "Half a line"
    assert strip(page).is_hidden() and not page.title().startswith(LAPTOP)


VIEWS_OF_FIVE = ("#/memories", f"#/project/{BAKERY}", "#/health", "#/log", "#/settings/about")


def check_the_strips_link_leads_back_to_the_view_too(site: Callable[..., Site]) -> None:
    """Eval 1: after five views there, and 30 s, with the visitor's server in a
    terminal, whose only tab is the one that left. By Back from the first view
    as well."""
    s = two(site, long_log)
    s.pair()
    page = s.open(DESK, at="#/log")
    page.get_by_text("Line 0 of the day").wait_for()
    page.evaluate("scrollTo(0, 500)")
    page.get_by_label("Add to inbox", exact=True).fill("Half a line")
    for way in ("the strip's link", "Back"):
        goes_to(page, LAPTOP)
        for at in VIEWS_OF_FIVE:
            go(page, at)
            assert strip(page).inner_text().split("\n")[0] == LAPTOP and page.title().startswith(f"{LAPTOP} · "), (at, page.title())
        page.clock.fast_forward(30_000)
        if way == "Back":
            for _ in VIEWS_OF_FIVE:
                page.go_back()
            page.wait_for_url(re.compile(rf"^https://{LAPTOP}\.[^#]*(#/)?$"))
            page.go_back()
        else:
            strip(page).get_by_role("link", name=f"Back to {DESK}").click()
        page.wait_for_url(re.compile(r"^http://127\.0\.0\.1:\d+/#/log$"))
        page.wait_for_selector("#app[aria-busy=false]")
        soon(page, lambda: page.evaluate("scrollY") == 500)
        assert page.get_by_label("Add to inbox", exact=True).input_value() == "Half a line", way
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    assert s.processes[DESK].poll() is None


def check_typed_text_holds_the_way_to_another_machine_back(site: Callable[..., Site]) -> None:
    """Rule 2: an open edit that isn't saved is asked about by the browser, as
    at a reload. Who stays finds the text, and the name to press again."""
    s = two(site)
    s.pair()
    page = s.open(DESK, at="#/waiting")
    page.get_by_role("button", name="Edit").first.click()
    page.get_by_label("What happened").fill("Something else happened")
    asked: list[Dialog] = []
    page.once("dialog", lambda dialog: (asked.append(dialog), dialog.dismiss()))
    machine_link(page, LAPTOP).click()
    soon(page, lambda: len(asked) == 1)
    assert asked[0].type == "beforeunload"
    machine_link(page, LAPTOP).wait_for()
    assert page.url.startswith("http://127.0.0.1") and page.get_by_label("What happened").input_value() == "Something else happened"
    page.once("dialog", lambda dialog: dialog.accept())
    goes_to(page, LAPTOP)


def check_a_threads_tab_leads_to_no_other_machine(site: Callable[..., Site]) -> None:
    """D20: its agent uses the same browser. Both accounts."""
    s = two(site)
    s.pair()
    for account in ACCOUNTS:
        page = s.open(DESK, account, thread="thread-1")
        rail = page.locator("#rail .machines")
        rail.get_by_text(LAPTOP, exact=True).wait_for()
        assert rail.get_by_role("link").count() == rail.get_by_role("button").count() == 0
        assert squeeze(rail.locator("p").inner_text()) == "Open Erudition with erudition ui to go to another machine's page."


ACME_MAY_NOT = ("Garden", "Order seeds", "Check the two beds")
"""The personal account's own project and what stands in it."""


def check_a_work_account_opens_its_own_page_there(site: Callable[..., Site]) -> None:
    """Eval 1 for the work account: it sees there what it may see there, and
    comes back as itself."""
    s = two(site, ui_world.with_acme)
    s.pair()
    page = s.open(DESK, "acme")
    goes_to(page, LAPTOP)
    for at in ("#/", *VIEWS_OF_FIVE, "#/waiting", "#/settings/access", "#/settings/machines"):
        go(page, at)
        held = page.evaluate(HELD)
        assert not [word for word in ACME_MAY_NOT if word in held], (at, [held[max(held.index(word) - 80, 0):held.index(word) + 80] for word in ACME_MAY_NOT if word in held])
    assert "acme account" in page.locator("#rail").inner_text()
    strip(page).get_by_role("link", name=f"Back to {DESK}").click()
    page.wait_for_url(re.compile(r"^http://127"))
    page.wait_for_selector("#app[aria-busy=false]")
    assert "acme account" in page.locator("#rail").inner_text()


def without_acme(vault: Path) -> None:
    """The work account has no access there any more."""
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").split("[accounts.acme]")[0], encoding="utf-8")
    write_lock(vault, load_manifest(vault).access)


def of_row(page: Page, name: str) -> Locator:
    return page.locator("#rail .machines li", has_text=name)


def check_why_another_machines_page_didnt_open(site: Callable[..., Site]) -> None:
    """Eval 2: rule 3's seven reasons by their causes, by mouse and by the
    keyboard alone. The page stays where it was."""
    s = two(site)
    s.pair()
    laptop, desk = (s.machines.tailnet.machine(name) for name in (LAPTOP, DESK))
    page = s.open(DESK, at="#/log")
    acme = s.open(DESK, "acme", at="#/log")

    def says_why(by: Page, words: str, keys: bool = False) -> None:
        link = machine_link(by, LAPTOP)
        link.focus()
        by.keyboard.press("Enter") if keys else link.click()
        of_row(by, LAPTOP).get_by_text(f"Opening {LAPTOP}…").wait_for()
        of_row(by, LAPTOP).get_by_text(words).wait_for()
        assert by.evaluate("location.hash") == "#/log" and squeeze(words) in by.locator("#said").inner_text(), words
        assert focused(by) == f"rail machine {LAPTOP}" or "paired" in words, focused(by)

    desk.becomes(backend="Stopped")
    says_why(page, "Tailscale isn't running on this machine.")
    says_why(page, "Tailscale isn't running on this machine.", keys=True)
    desk.becomes(backend="Running")
    laptop.becomes(online=False)
    says_why(page, f"{LAPTOP} can't be reached. It may be asleep or off.", keys=True)
    laptop.becomes(online=True)
    s.kill(LAPTOP)
    says_why(page, f"Erudition isn't running on {LAPTOP}. Start a thread there, or run `erudition ui`.")
    s.start(LAPTOP)
    ui_world.with_page(s.vaults[DESK], LAPTOP, f"https://{LAPTOP}.tail9999.ts.net:{s.machines.doors.start}")
    says_why(page, f"{LAPTOP}'s page couldn't be opened. The address in that machine's file isn't one of a page in this machine's tailnet.", keys=True)
    says_why(acme, f"{LAPTOP}'s page couldn't be opened.")
    assert "tailnet" not in of_row(acme, LAPTOP).inner_text()
    s.machines.sync()
    without_acme(s.vaults[LAPTOP])
    says_why(acme, f"This account has no access on {LAPTOP}.")
    assert s.tell(LAPTOP, "switch", on=False)["on"] is False
    says_why(page, f"{LAPTOP}'s page isn't open to other machines. Turn it on in Settings there.")
    assert s.tell(LAPTOP, "switch", on=True)["on"] is True
    [pairing] = s.tell(LAPTOP, "state")["paired"]
    s.tell(LAPTOP, "remove", id=pairing["id"])
    says_why(page, f"This machine isn't paired with {LAPTOP} any more.")
    of_row(page, LAPTOP).get_by_role("link", name="Pair it again in Settings").click()
    page.locator(".settings-tab.tab-machines").wait_for()
    page.wait_for_function("name => ![...document.querySelectorAll('#rail .machines [role=link]')].some(el => el.textContent.includes(name))", arg=LAPTOP)


# --- what differs there -----------------------------------------------------------


EVERY_VIEW = ("#/", "#/waiting", "#/memories", "#/memories/tidy", "#/health", "#/log", f"#/project/{BAKERY}", "#/project/01-Projects/Garden/Garden.md", f"#/note/{BAKERY}",
              "#/search/beds", *(f"#/settings/{tab}" for tab in ("appearance", "home", "context", "access", "machines", "about")))
OF_ANOTHER_MACHINE = re.compile(r"this machine|your own terminal|erudition ui\b", re.IGNORECASE)
WRONG_MACHINE_AT_THE_DOOR = {"Open in Obsidian on this machine"}
"""The one sentence that means the machine a person sits at."""


def much_to_do(home: dict) -> None:
    """What waits for a word at the machine itself: access files that a sync
    would push, and a version to install."""
    home["sync"] = {"state": "held", "at": None, "lines": [], "files": ["System/machines.toml"], "version": "first"}
    update = {"state": "ready", "line": "Erudition 0.99.0 is ready to install.", "installed": "0.98.0", "to": "0.99.0", "looked": None,
              "button": {"label": "Install", "to": "0.99.0", "ask": "Install 0.99.0? Running sessions keep 0.98.0 until they end."}}
    home["update"] = update
    if home["waiting"]["state"] == "ok" and not any(item["kind"] == "update" for item in home["waiting"]["items"]):
        home["waiting"]["items"].insert(0, {**home["waiting"]["items"][0], "kind": "update", "title": update["line"], "detail": None, "note": None,
                                            "command": None, "fix": None, "host": None, "state": "ready", "button": update["button"]})
        home["waiting"]["totals"]["update"] = 1


def speaks_of_itself(vault: Path) -> None:
    """Doctor's results at `my-laptop` whose words mean that machine."""
    ui_world.doctor_result(vault, [ui_world.check("commands", "fail", "git isn't on this machine", "run `erudition bootstrap` in your own terminal"),
                                   ui_world.check("vault", "ok", "")])


def at_the_laptop(site: Callable[..., Site], change: Callable[[Path], None] = normal, account: str = "", **context) -> tuple[Two, Page]:
    """`my-laptop`'s page, opened from `desk-pc`."""
    s = two(site, change, **context)
    s.pair()
    page = s.open(DESK, account)
    goes_to(page, LAPTOP)
    return s, page


def check_what_is_done_at_the_machine_itself_is_said_and_not_offered(site: Callable[..., Site], shots: Path) -> None:
    """Rule 5: an access change, a sync that would push access files and a
    version to install."""
    s, page = at_the_laptop(site)
    answers(page, "/api/home", much_to_do)
    poll(page)
    there = f"Do this at {LAPTOP}."
    waiting = page.locator("#needs li")
    for words in ("An access change waits for your approval", "Erudition 0.99.0 is ready to install."):
        item = waiting.filter(has_text=words).first
        item.get_by_text(there).wait_for()
        assert item.get_by_role("button").count() == item.get_by_role("link").count() == 0, squeeze(item.inner_text())
    held = page.locator("#sync")
    held.get_by_text(f"changed on {LAPTOP} and waits for your word").wait_for()
    assert held.get_by_text(there).count() == 1 and held.get_by_role("button").count() == 0
    go(page, "#/health")
    row = page.locator("tr", has_text="Erudition 0.99.0 is ready to install.")
    row.get_by_text(there).wait_for()
    page.screenshot(path=shots / "door-health.png", full_page=True)
    assert "this page's machine" in row.inner_text() and row.get_by_role("button", name="Install").count() == 0
    go(page, "#/settings/access")
    page.get_by_text(there).wait_for()
    page.screenshot(path=shots / "door-access.png", full_page=True)
    table = page.locator(".access-of", has=page.get_by_role("heading", name="acme", exact=True)).locator("table")
    assert page.locator(".settings-tab input").count() == 0
    assert squeeze(table.inner_text()) == "Zone Read Write Log professional/acme Yes Yes Yes", table.inner_text()
    assert "acme gets access to shared/recipes: read" in squeeze(page.locator(".settings-tab").inner_text())
    assert not s.refused, s.refused


def check_no_sentence_there_means_the_machine_one_sits_at(site: Callable[..., Site]) -> None:
    """Eval 4, on the pages themselves: each view as both accounts see it."""
    s, page = at_the_laptop(site, ui_world.with_acme)
    speaks_of_itself(s.vaults[LAPTOP])
    acme = s.open(DESK, "acme")
    goes_to(acme, LAPTOP)
    for by in (page, acme):
        poll(by)
        for at in (at for at in EVERY_VIEW if by is page or "Garden" not in at):
            go(by, at)
            show_everything(by)
            text = by.evaluate("document.body.innerText")
            said = [line for line in text.splitlines() if OF_ANOTHER_MACHINE.search(line) and line.strip() not in WRONG_MACHINE_AT_THE_DOOR]
            assert not said, (at, said)
    go(page, "#/health")
    said_of_it = page.locator("#app").inner_text()
    assert f"git isn't on {LAPTOP}" in said_of_it and f"in a terminal on {LAPTOP}" in said_of_it, said_of_it


def check_a_note_there_opens_in_the_vault_one_sits_at(site: Callable[..., Site]) -> None:
    s, page = at_the_laptop(site)
    go(page, f"#/note/{BAKERY}")
    link = page.get_by_role("link", name="Open in Obsidian on this machine")
    assert link.get_attribute("href") == f"obsidian://open?vault={s.vaults[DESK].name}&file={BAKERY.replace('/', '%2F')}", link.get_attribute("href")


NOT_PRESSED = ("sign out", "back to visitor")
"""They end the page: each has a check of its own."""

USE_THE_NEXT = """([used, never]) => {
    const wasUsed = k => used.includes(k) || k.startsWith("toast ") && used.some(one => one.startsWith("toast "));
    const one = [...document.querySelectorAll("button[data-k], a[data-k], input[data-k], textarea[data-k], summary[data-k]")]
        .find(el => el.getClientRects().length && !el.disabled && !wasUsed(el.dataset.k) && !never.includes(el.dataset.k));
    if (!one) return null;
    if (one.matches("textarea, input:not([type=checkbox], [type=radio])")) {
        one.focus();
        one.value = one.type === "number" ? one.value : "beds";
        one.dispatchEvent(new Event("input", {bubbles: true}));
    } else if (one.localName !== "a" || one.getAttribute("href").startsWith("#")) one.dispatchEvent(new MouseEvent("click", {bubbles: true, cancelable: true, view: window}));
    return one.dataset.k;
}"""


def use_everything(page: Page, at: str, used: set[str]) -> None:
    """Uses each control of a view once, and those that come out by it. An
    Undo offers the next one: of the toasts' buttons one is used."""
    while (key := page.evaluate(USE_THE_NEXT, [sorted(used), list(NOT_PRESSED)])) is not None:
        used.add(key)
        assert len(used) < 400, (at, sorted(used))
        page.wait_for_timeout(30)
        page.wait_for_selector("#app[aria-busy=false]")
        if page.evaluate("location.hash") != at:
            go(page, at)


def check_every_control_there_is_answered(site: Callable[..., Site]) -> None:
    """Eval 3: each control of each view is used once. Nothing is refused, so
    nothing is offered that works at the machine itself only."""
    s, page = at_the_laptop(site)
    answers(page, "/api/home", much_to_do)
    poll(page)
    page.on("dialog", lambda dialog: dialog.accept())
    used: set[str] = set()
    for at in EVERY_VIEW:
        go(page, at)
        use_everything(page, at, used)
    assert not s.refused, s.refused
    assert len(used) > 60, sorted(used)


# --- the end of a page of another machine ------------------------------------------


GO_BACK = f"Go back to {DESK} and open {LAPTOP} again."


def remove_all(s: Two, name: str = LAPTOP) -> None:
    with s.tab(name) as page:
        for one in s.asks(page, "state")["paired"]:
            assert s.asks(page, "remove", id=one["id"])["paired"] == []


def check_a_page_there_ends_within_two_seconds_and_says_where_to_go(site: Callable[..., Site]) -> None:
    """Rule 5's last: the pairing removed, the switch turned off, signed out.
    Back then finds the visitor's own page, which can't open it any more."""
    s, page = at_the_laptop(site)

    def ends(by: Callable[[], object]) -> None:
        by()
        since = time.monotonic()
        page.get_by_text(GO_BACK).first.wait_for()
        assert time.monotonic() - since < 3, time.monotonic() - since
        assert "erudition ui" not in page.evaluate("document.body.innerText")

    ends(lambda: remove_all(s))
    page.go_back()
    page.wait_for_url(re.compile("^http://127"))
    page.wait_for_selector("#app[aria-busy=false]")
    s.pair()
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    goes_to(page, LAPTOP)
    ends(lambda: s.tell(LAPTOP, "switch", on=False))
    s.expects_no_answers()
    page.go_back()
    page.wait_for_url(re.compile("^http://127"))
    page.wait_for_selector("#app[aria-busy=false]")
    assert s.tell(LAPTOP, "switch", on=True)["why"] is None
    s.machines.sync()
    goes_to(page, LAPTOP)
    go(page, "#/settings/about")
    page.get_by_role("button", name="Sign out of this page").click()
    page.get_by_text(f"You signed out of this page. To open it again, go back to {DESK} and open {LAPTOP} again.").wait_for()
    s.expects_no_answers()


def check_a_stopped_server_there_is_told_apart_and_comes_back(site: Callable[..., Site]) -> None:
    """The strip stays while it is gone; and the visitor's Back after the
    host's page was reloaded."""
    s, page = at_the_laptop(site)
    go(page, "#/log")
    s.kill(LAPTOP)
    page.locator("#gone", has_text=f"Erudition on {LAPTOP} doesn't answer. This page is from 09:0").wait_for()
    assert GO_BACK in page.locator("#gone").inner_text() and strip(page).get_by_role("link", name=f"Back to {DESK}").is_visible()
    s.start(LAPTOP)
    page.locator("#gone").wait_for(state="hidden")
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    assert strip(page).inner_text().startswith(LAPTOP) and page.evaluate("location.hash") == "#/log"
    page.go_back()
    page.go_back()
    page.wait_for_url(re.compile("^http://127"))
    page.wait_for_selector("#app[aria-busy=false]")
    assert strip(page).is_hidden()
    s.expects_no_answers()


def check_a_tab_without_a_login_there_knows_no_names(site: Callable[..., Site]) -> None:
    s, page = at_the_laptop(site)
    other = s.context.new_page()
    other.goto(page.url.split("#")[0])
    other.get_by_text("This tab isn't logged in. Open this page from Erudition on your other machine.").wait_for()
    assert "erudition ui" not in other.evaluate("document.body.innerText") and strip(other).is_hidden()
