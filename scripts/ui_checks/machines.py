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

import update_world
from playwright.sync_api import Dialog
from ui_check import *  # noqa: F403
from ui_checks.views import INSTALLING, LOOKS, bar_of, by_steps, line_of, show_steps, until_steps, until_window, window_of
from update_world import NEXT, NOW

from erudition import door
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
        self.browser = browser.browser_type.launch(args=self.machines.tailnet.browser_args)
        self.context = self.browser.new_context(**{"viewport": {"width": 1280, "height": 900}, "timezone_id": "Europe/Paris", "reduced_motion": "reduce", **context})
        self.context.set_default_timeout(12_000)
        self.context.clock.install(time=ui_world.NOW)
        self.context.add_init_script(f"({ANSWERS_HANDLED})()")

    def _environment(self, name: str, account: str) -> dict[str, str]:
        return {**self.machines.environment(name, f".claude-{account}" if account else None), "UI_WORLD_CLOCK": "1"}

    def start(self, name: str, account: str = "", version: str = "") -> str:
        """Starts the server of a machine, as another `version` when one is
        given; the link it prints."""
        serves = f"import erudition\nerudition.__version__ = {version!r}\n{ui_world.SERVES}" if version else ui_world.SERVES
        self.processes[name] = subprocess.Popen([sys.executable, "-c", serves, "--no-open"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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
        freed(self.links[name])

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


SIGN_OUT_HERE_ONLY = "Ends this tab's login. To open the page again, run erudition ui, or ask the agent in the thread."


def of_signing_out(page: Page) -> str:
    """What Settings says beside the button."""
    go(page, "#/settings/about")
    return squeeze(page.locator("#set-sign_out").inner_text()).removeprefix("Sign out ").removesuffix(" Sign out of this page")


GARDEN_NOTE = "01-Projects/Garden/Garden.md"


def much_done(vault: Path) -> None:
    """The garden's page is several screens long once all that is done is shown."""
    ui_world.write(vault, GARDEN_NOTE, ui_world.project("building", "", "".join(f"- [x] Bed {i} dug ✅ 2026-03-01\n" for i in range(60))))


def many_memories(vault: Path) -> None:
    """The personal account's of thirty beds in the garden, and one of the work account."""
    home, memory = vault.parent / "home", "---\nname: {}\ndescription: What grows there.\n---\n\nBeans.\n"
    ui_world.write(home, ".claude-acme/projects/-code-shop/memory/shop.md", memory.format("The shop"))
    for i in range(30):
        ui_world.write(home, f".claude/projects/-code-garden/memory/bed-{i}.md", memory.format(f"Bed {i}."))


# --- there and back ---------------------------------------------------------------


def check_another_machines_page_opens_and_back_finds_the_view_as_it_was(site: Callable[..., Site]) -> None:
    """Eval 1, from the click on: the strip names the host, whose list of the
    machines leads nowhere, also to one that it is paired with. The browser's
    Back finds the view, its scroll, what was opened and closed, the filter
    and a half-typed line; another login in the tab finds none of it."""
    s = two(site, many_memories)
    s.pair()
    s.pair(DESK, LAPTOP)
    page = s.open(DESK, at="#/memories")
    bed = lambda number: page.locator(".memory", has=page.locator("b", has_text=f"Bed {number}."))  # noqa: E731
    only, line, marked = page.get_by_label("Show only memories with this text"), page.get_by_label("Add to inbox", exact=True), page.locator("#rail .machines li[aria-current=true]")
    go(page, f"#/memories?open={bed(20).get_attribute('id').removeprefix('memory-')}")
    only.fill("beans")
    bed(20).locator("summary").click()
    bed(7).locator("summary").click()
    line.fill("Half a line")
    page.evaluate("scrollTo(0, 300)")
    assert marked.locator(".name").inner_text() == DESK
    goes_to(page, LAPTOP)
    assert urlsplit(page.url).fragment in ("", "/"), page.url
    title(page, "Tuesday 10 March")
    assert page.title().startswith(f"{LAPTOP} · "), page.title()
    assert marked.locator(".name").inner_text() == LAPTOP
    rail = page.locator("#rail .machines")
    assert rail.locator("a, button, [role=link]").count() == 0 and rail.locator("ul + p").inner_text() == f"Other machines open from {DESK}"
    page.go_back()
    page.wait_for_url(re.compile(r"^http://127\.0\.0\.1:\d+/#/memories\?open="))
    page.wait_for_selector("#app[aria-busy=false]")
    soon(page, lambda: page.evaluate("scrollY") == 300)
    assert (only.input_value(), line.input_value()) == ("beans", "Half a line")
    assert [bed(number).evaluate("el => el.open") for number in (7, 8, 20)] == [True, False, False]
    assert strip(page).is_hidden() and not page.title().startswith(LAPTOP) and marked.locator(".name").inner_text() == DESK
    page.evaluate("""name => {
        const field = document.querySelector("[data-k=filter]");
        field.value = "peas";
        field.dispatchEvent(new Event("input", {bubbles: true}));
        document.querySelector(`[data-k='rail machine ${name}']`).click();
    }""", LAPTOP)
    page.wait_for_url(re.compile(rf"^https://{LAPTOP}\."))
    strip(page).get_by_text(LAPTOP, exact=True).wait_for()
    page.go_back()
    page.wait_for_url(re.compile(r"^http://127\.0\.0\.1:\d+/#/memories\?"))
    page.wait_for_selector("#app[aria-busy=false]")
    assert only.input_value() == "peas", "a word that was typed right before the tab left"
    goes_to(page, LAPTOP)
    page.goto(s.new_link(DESK, "acme"))
    page.wait_for_selector("#app[aria-busy=false]")
    assert urlsplit(page.url).fragment in ("", "/") and page.locator("#capture-text").input_value() == "", page.url
    go(page, "#/memories")
    assert only.input_value() == ""


VIEWS_OF_FIVE = ("#/memories", f"#/project/{BAKERY}", "#/health", "#/log", "#/settings/about")


def check_the_strips_link_leads_back_to_the_view_too(site: Callable[..., Site]) -> None:
    """Eval 1: after five views there, and 30 s, with the visitor's server in a
    terminal, whose only tab is the one that left. By Back from the first view
    as well. The view has a list that was shown whole."""
    s = two(site, much_done)
    s.pair()
    page = s.open(DESK, at=f"#/project/{GARDEN_NOTE}")
    page.get_by_role("button", name="Show all (60)").click()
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
        page.wait_for_url(re.compile(rf"^http://127\.0\.0\.1:\d+/#/project/{re.escape(GARDEN_NOTE)}$"))
        page.wait_for_selector("#app[aria-busy=false]")
        soon(page, lambda: page.evaluate("scrollY") == 500)
        assert page.get_by_label("Add to inbox", exact=True).input_value() == "Half a line" and page.locator(".goal-list li").count() == 60, way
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
        assert of_signing_out(page) == SIGN_OUT_HERE_ONLY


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


def check_that_this_machines_server_was_gone_isnt_said_of_another_one(site: Callable[..., Site]) -> None:
    """Pressed while it was gone. It stands there until the server is back,
    also when it is back as another version while the cursor is in a field."""
    s = two(site)
    s.pair()
    for version in ("", "99.0.0"):
        page = s.open(DESK, at=f"#/note/{BAKERY}")
        s.kill(DESK)
        page.locator("#gone").wait_for()
        machine_link(page, LAPTOP).click()
        said = of_row(page, LAPTOP).locator(".bad")
        said.wait_for()
        assert squeeze(said.inner_text()) == "Erudition doesn't answer."
        if version:
            page.get_by_role("button", name="Add an objective").first.click()
            page.keyboard.type("half a line")
        s.start(DESK, version=version)
        page.locator("#gone", has_text="Erudition was updated").wait_for() if version else page.locator("#gone").wait_for(state="hidden")
        said.wait_for(state="detached", timeout=1_000)
        page.close(run_before_unload=False)
    s.expects_no_answers()


def check_nor_when_an_older_question_is_answered_after_all(site: Callable[..., Site]) -> None:
    """Nobody said that the server is there when the machine was pressed."""
    s = two(site)
    s.pair()
    page, held = s.open(DESK, at="#/log"), []
    page.wait_for_timeout(2_000)
    page.context.route("**/api/changes", lambda route: held.append(route) if not held else route.fallback())
    soon(page, lambda: held)
    page.context.route("**/api/hello", lambda route: route.abort())
    machine_link(page, LAPTOP).click()
    said = of_row(page, LAPTOP).locator(".bad")
    said.wait_for()
    page.context.unroute("**/api/hello")
    held[0].continue_()
    page.locator("#gone").wait_for(state="hidden")
    said.wait_for(state="detached", timeout=1_000)
    s.expects_no_answers()


def home_comes_again(page: Page) -> None:
    with page.expect_response(re.compile("/api/home")):
        poll(page)
    page.wait_for_timeout(100)


def check_not_paired_any_more_is_said_until_it_is_paired_again(site: Callable[..., Site]) -> None:
    """Rule 3, from the answer on: by a code typed in this tab, and by one
    typed in another. When the visitor can't write its file, its list has the
    machine paired all along: that is played in Home's answers."""
    s = two(site)
    s.pair()
    page, there, another = s.open(DESK, at="#/log"), s.open(LAPTOP), s.open(DESK)
    sentence = of_row(page, LAPTOP).get_by_text(f"This machine isn't paired with {LAPTOP} any more.")
    can_write = [False]
    answers(page, "/api/home", lambda home: can_write[0] or [one.update(paired=True) for one in home["rail"]["machines"] if one["name"] == LAPTOP])
    for way in ("this tab", "another tab"):
        s.asks(there, "remove", id=s.asks(there, "state")["paired"][0]["id"])
        machine_link(page, LAPTOP).click()
        sentence.wait_for()
        if not can_write[0]:
            home_comes_again(page)
            assert sentence.is_visible()
            can_write[0] = True
            home_comes_again(page)
        machine_link(page, LAPTOP).wait_for(state="hidden")
        assert sentence.is_visible(), way
        code = s.asks(there, "code")["code"]
        if way == "this tab":
            page.get_by_role("link", name="Pair it again in Settings").click()
            code_field(page, LAPTOP).fill(code)
            assert sentence.is_visible()
            page.keyboard.press("Enter")
            page.locator("#app").get_by_text(f"Paired. {LAPTOP} is in the sidebar now.").wait_for()
        else:
            s.asks(another, "pair", machine=LAPTOP, code=code)
            home_comes_again(page)
        machine_link(page, LAPTOP).wait_for()
        assert sentence.count() == 0, way


# --- what differs there -----------------------------------------------------------


EVERY_VIEW = ("#/", "#/waiting", "#/memories", "#/memories/tidy", "#/health", "#/log", f"#/project/{BAKERY}", f"#/project/{GARDEN_NOTE}", f"#/note/{BAKERY}",
              "#/search/beds", *(f"#/settings/{tab}" for tab in ("appearance", "home", "context", "access", "machines", "about")))
OF_ANOTHER_MACHINE = re.compile(r"this machine|your own terminal|erudition ui\b", re.IGNORECASE)
WRONG_MACHINE_AT_THE_DOOR = {"Open in Obsidian on this machine"}
"""The one sentence that means the machine a person sits at."""


def much_to_do(home: dict) -> None:
    """What waits for a word at the machine itself: access files that a sync
    would push, and a version to install."""
    home["sync"] = {"state": "held", "at": None, "lines": [], "files": ["System/machines.toml"], "version": "first"}
    update = {"state": "ready", "line": "Erudition 0.99.0 is ready to install.", "installed": "0.98.0", "to": "0.99.0", "looked": None,
              "button": {"label": "Install", "to": "0.99.0", "ask": "Install 0.99.0? Running sessions keep the version they began with until they end."}}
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
    """Rule 5: an access change, a sync that would push access files, a
    version to install, a command to copy. Going back a version isn't even
    said. A command for the machine one sits at can be copied."""
    s, page = at_the_laptop(site)
    ui_world.doctor_result(s.vaults[LAPTOP], [ui_world.check("skills", "fail", "not linked: recipes", "erudition bootstrap")])
    ui_world.machine(s.vaults[LAPTOP], DESK, "2026-03-09T20:00:00Z", ["settings"], [])
    newest = {"state": "level", "line": "0.99.0, up to date.", "to": "0.98.0", "button": {"label": "Go back to 0.98.0", "to": "0.98.0", "ask": "Go back to 0.98.0?"}}
    is_newest: list[bool] = []
    answers(page, "/api/home", lambda home: (much_to_do(home), is_newest and home["update"].update(newest)))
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
    is_newest.append(True)
    poll(page)
    row = page.locator("tr", has_text="0.99.0, up to date.")
    row.wait_for()
    assert row.get_by_role("button").count() == row.get_by_text(there).count() == 0, row.inner_text()
    go(page, "#/waiting")
    with_a_command = page.locator("#app li", has=page.locator("p.command"))
    assert with_a_command.locator(".title").all_inner_texts()[:2] == [f"Skills failed on {LAPTOP}", f"Settings failed on {DESK}"]
    assert with_a_command.filter(has=page.get_by_role("button", name="Copy command")).locator(".title").all_inner_texts() == [f"Settings failed on {DESK}"]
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


def check_what_a_machine_lacks_is_said_of_that_machine(site: Callable[..., Site]) -> None:
    """A project whose repo it doesn't have, and a thread whose account has no
    config folder there. The answers stand in for such a machine, and the one
    of `/api/look` for a page that was opened from another."""
    s = site(shop, page_world)
    page = s.page
    is_there: list[bool] = []
    answers(page, "/api/look", lambda said: said.update(elsewhere={"host": LAPTOP, "visitor": DESK} if is_there else None))
    answers(page, "/api/roadmap", lambda said: said.update(roadmap={"state": "missing", "versions": [], "board_unread": False}))
    answers(page, "/api/inputs", lambda said: said.update(inputs={"state": "ready", "inputs": [], "repo": "away", "days": 30, "sessions": 0, "undeclared": [], "more": 0}))
    answers(page, "/api/context-settings", lambda said: (said.clear(), said.update(settings=None, refused="this account has no config folder on this machine")))
    for where, seen_there in (("this machine", False), (LAPTOP, True)):
        is_there[:] = [True] * seen_there
        page.reload()
        page.wait_for_selector("#app[aria-busy=false]")
        go(page, f"#/project/{BAKERY}")
        soon(page, lambda where=where: page.get_by_text(f"The repo isn't on {where}.").count() == 2)
        go(page, f"#/thread/{SHOP}")
        page.get_by_text(f"Nothing can be changed here: this account has no config folder on {where}.").wait_for()


def check_a_note_there_says_whose_it_is_and_opens_in_the_vault_one_sits_at(site: Callable[..., Site]) -> None:
    """Rule 4 as well: the strip stays above what is read and is printed with
    it, in none of the red that stands for what wants a person."""
    s, page = at_the_laptop(site)
    go(page, f"#/note/{BAKERY}")
    page.set_viewport_size({"width": 1280, "height": 300})
    page.evaluate("scrollTo(0, 150)")
    assert page.evaluate("scrollY") == 150 and strip(page).bounding_box()["y"] == 0
    assert not [use for use in red_uses(page) if "#away" in use["at"]]
    page.emulate_media(media="print")
    assert strip(page).is_visible() and strip(page).inner_text().startswith(LAPTOP)
    page.emulate_media(media="screen")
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
    """Rule 5's last: the pairing removed, the switch turned off, signed out,
    the account's access taken away. Back then finds the visitor's own page,
    whose login goes on, as the row beside Sign out says on both."""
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
    assert of_signing_out(page) == (f"Ends this tab's login on {LAPTOP}. Its login on {DESK} stays: sign out there too, or close the tab. "
                                    f"To open the page again, go back to {DESK} and open {LAPTOP} again.")
    page.get_by_role("button", name="Sign out of this page").click()
    page.get_by_text(f"You signed out of this page. To open it again, go back to {DESK} and open {LAPTOP} again.").wait_for()
    page.go_back()
    page.go_back()
    page.wait_for_url(re.compile("^http://127"))
    page.wait_for_selector("#app[aria-busy=false]")
    assert of_signing_out(page) == (f"Ends this tab's login on {DESK}. If this tab also opened the page of {LAPTOP}, its login there stays: sign out there too, or close the tab. "
                                    "To open the page again, run erudition ui, or ask the agent in the thread.")
    acme = s.open(DESK, "acme")
    goes_to(acme, LAPTOP)
    without_acme(s.vaults[LAPTOP])
    acme.get_by_text(f"This account no longer has access on {LAPTOP}.").wait_for()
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


# --- Settings: the switch, the codes and the paired machines ------------------------


MACHINES_TAB = "#/settings/machines"


def its_part(page: Page, name: str) -> Locator:
    return page.locator(".tab-machines .access-part", has=page.get_by_role("heading", name=name, exact=True))


def its_switch(page: Page) -> Locator:
    return page.get_by_role("switch", name="Open this machine's page from your other machines")


def code_field(page: Page, name: str) -> Locator:
    return page.get_by_role("textbox", name=f"Code that {name} shows")


def show_a_code(page: Page) -> str:
    """A code as a person reads it: two groups of four."""
    its_part(page, "Pair another machine").get_by_role("button", name=re.compile("^Show a")).click()
    code = page.locator(".code")
    code.wait_for()
    text = squeeze(code.locator("[aria-hidden=true]").inner_text())
    assert re.fullmatch(r"[A-Z2-9]{4} [A-Z2-9]{4}", text), text
    assert re.fullmatch(r"(10:00|9:\d\d) left\. It is good for one machine\.", squeeze(page.locator("p:has(> #code-left)").inner_text()))
    return text


def check_the_whole_way_from_the_switch_to_the_other_machines_page(site: Callable[..., Site], shots: Path) -> None:
    """Eval 1, all of it on the pages: the switch, the code, typed at the other
    machine, the name that becomes a link, and there."""
    s = two(site)
    laptop, desk = s.open(LAPTOP, at=MACHINES_TAB), s.open(DESK, at=MACHINES_TAB)
    assert not its_switch(laptop).is_checked() and its_part(laptop, "Pair another machine").count() == 0
    laptop.locator("#set-pages").get_by_text("It goes through Tailscale, to you and nobody else. Each machine is paired once, with a code. Changing access, installing versions and pairing machines stay here.").wait_for()
    its_part(desk, "Enter a code").locator("li", has_text=LAPTOP).get_by_text(NO_PAGE).wait_for()
    assert machine_link(desk, LAPTOP).count() == code_field(desk, LAPTOP).count() == 0
    laptop.screenshot(path=shots / "machines-off.png", full_page=True)
    its_switch(laptop).click()
    laptop.locator("#app").get_by_text("On, at https://my-laptop.tail0000.ts.net:").wait_for()
    assert its_switch(laptop).is_checked() and focused(laptop) == "machine pages"
    s.machines.sync()
    its_part(laptop, "Pair another machine").get_by_text(WHO_ELSE, exact=True).wait_for()
    code = show_a_code(laptop)
    assert its_part(laptop, "Pair another machine").get_by_text(WHO_ELSE, exact=True).count() == 1
    laptop.screenshot(path=shots / "machines-code.png", full_page=True)
    field = code_field(desk, LAPTOP)
    field.fill("wrong")
    field.press("Enter")
    desk.locator("#app").get_by_text(f"That isn't the code that {LAPTOP} shows. Look again, and try once more.").wait_for()
    assert field.input_value() == "wrong" and focused(desk) == f"typed code {LAPTOP}"
    desk.screenshot(path=shots / "machines-wrong.png", full_page=True)
    played = [""]
    answers(desk, "/api/machines/pair", lambda said: played[0] and said.update(reason=played[0]))
    for played[0], words in WHY_NOT_PAIRED.items():
        field.press("Enter")
        desk.locator("#app").get_by_text(words, exact=True).wait_for()
    played[0] = ""
    field.fill(code.lower())
    desk.get_by_role("button", name="Pair", exact=True).click()
    desk.locator("#app").get_by_text(f"Paired. {LAPTOP} is in the sidebar now.").wait_for()
    its_part(laptop, "Pair another machine").get_by_text(f"{DESK} is paired now.").wait_for(timeout=4_000)
    row = its_part(laptop, "Paired machines").locator("li")
    assert re.fullmatch(rf"{DESK} Paired \d+ \w+, last used \d+ \w+\. Ends \d+ \w+ if it isn't used\. Remove", squeeze(row.inner_text())), row.inner_text()
    laptop.screenshot(path=shots / "machines-paired.png", full_page=True)
    machine_link(desk, LAPTOP).wait_for()
    assert code_field(desk, LAPTOP).count() == 0
    desk.screenshot(path=shots / "machines-entered.png", full_page=True)
    goes_to(desk, LAPTOP)
    go(desk, MACHINES_TAB)
    desk.locator("#app").get_by_text(f"Which machines may open this page is set at {LAPTOP}.").wait_for()
    assert its_switch(desk).count() == 0 and not s.refused, s.refused
    desk.screenshot(path=shots / "machines-at-the-door.png", full_page=True)


WHO_ELSE = ("Pair only a machine that you trust with your personal page. Every program that runs there under your login, a work session's script included, "
            "can then use it as you do: read every note, approve drafts, change memories.")
"""What a pairing gives away is told before the code that makes one."""
NO_PAGE = "Its page isn't open to other machines, or that hasn't reached this machine yet."
WHY_NOT_PAIRED = {
    "none": f'{LAPTOP} shows no code. Press "Show a code" there first.',
    "used": f"That code was used already. Show a new one on {LAPTOP}.",
    "late": f"That code has run out. Show a new one on {LAPTOP}.",
}
"""The server's reasons are played: each wrong code counts there."""


def check_remove_asks_and_ends_the_other_tab_within_two_seconds(site: Callable[..., Site]) -> None:
    """Eval 5, by the keyboard alone at the machine that removes."""
    s, there = at_the_laptop(site)
    page = s.open(LAPTOP, at=MACHINES_TAB)
    part = its_part(page, "Paired machines")
    remove = part.get_by_role("button", name="Remove")
    for way in ("Escape", "Not now"):
        remove.focus()
        page.keyboard.press("Enter")
        part.get_by_text(f"Remove {DESK}? It can't open this page until it is paired again.").wait_for()
        assert focused(page) == f"remove no {DESK}"
        page.keyboard.press("Escape" if way == "Escape" else "Enter")
        part.get_by_role("button", name="Not now").wait_for(state="hidden")
        assert focused(page) == f"remove {DESK}", (way, focused(page))
    page.keyboard.press("Enter")
    page.keyboard.press("Shift+Tab")
    assert focused(page) == f"remove yes {DESK}"
    page.keyboard.press("Enter")
    began = time.monotonic()
    there.get_by_text(GO_BACK).first.wait_for()
    assert time.monotonic() - began < 2.5, time.monotonic() - began
    page.locator("#app").get_by_text(f"{DESK} is removed.").wait_for()
    assert focused(page) == "paired" and part.locator("li").count() == 0
    s.expects_no_answers()


def check_the_machines_tab_follows_another_tab(site: Callable[..., Site]) -> None:
    """Two tabs of the owner's: what one removes or switches, the other shows
    without being asked."""
    s = two(site)
    s.pair()
    page, other = s.open(LAPTOP, at=MACHINES_TAB), s.open(LAPTOP, at=MACHINES_TAB)
    listed = its_part(other, "Paired machines").locator("li b")
    listed.wait_for()
    its_part(page, "Paired machines").get_by_role("button", name="Remove").click()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Enter")
    page.locator("#app").get_by_text(f"{DESK} is removed.").wait_for()
    listed.wait_for(state="detached", timeout=WITHIN)
    assert its_switch(other).is_checked()
    its_switch(page).click()
    soon(other, lambda: not its_switch(other).is_checked())
    s.expects_no_answers()


def check_a_machine_that_cant_be_removed_now_stays_and_says_why(site: Callable[..., Site]) -> None:
    """Another program holds the file with the switch, as one that nobody may
    read stands for: the machine stays listed, and Remove works once it is free."""
    s = two(site)
    s.pair()
    page = s.open(LAPTOP, at=MACHINES_TAB)
    part = its_part(page, "Paired machines")
    switch = s.vaults[LAPTOP] / ".erudition/ui-machines.json"
    mode = switch.stat().st_mode

    def remove() -> None:
        part.get_by_role("button", name="Remove").click()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Enter")

    switch.chmod(0)
    try:
        remove()
        part.get_by_text(f"{DESK} wasn't removed. {door.HELD}").wait_for(timeout=25_000)
        assert part.locator("li b").all_inner_texts() == [DESK] and focused(page) == f"remove {DESK}"
        assert "ui-machines.json" not in page.locator("#app").inner_text()
    finally:
        switch.chmod(mode)
    remove()
    page.locator("#app").get_by_text(f"{DESK} is removed.").wait_for()
    assert part.locator("li").count() == 0 and part.get_by_text("wasn't removed").count() == 0
    s.expects_no_answers()


def loses(page: Page, what: str, *ways: str) -> None:
    """The next requests to `/api/machines/<what>` get no answer: one never
    reaches the server ("asked"), the other is done there all the same ("answered")."""
    left = list(ways)

    def lose(one: ThroughTheTailnet) -> None:
        if not left:
            return one.fallback()
        if left.pop(0) == "answered":
            one.fetch()
        one.route.abort()

    page.route(f"**/api/machines/{what}", lose)


def check_what_was_done_is_told_by_the_server_when_its_answer_is_lost(site: Callable[..., Site]) -> None:
    """The page asks once more by itself, so one lost answer isn't noticed."""
    s = two(site)
    laptop, desk = s.open(LAPTOP, at=MACHINES_TAB), s.open(DESK)
    its_switch(laptop).click()
    laptop.locator("#app").get_by_text("On, at https://").wait_for()
    s.machines.sync()
    loses(laptop, "code", "answered", "asked")
    asks = its_part(laptop, "Pair another machine")
    asks.get_by_role("button", name="Show a code").click()
    asks.get_by_text("No answer came. Try again.").wait_for()
    asks.get_by_text("A code can still be used that isn't shown here. A new one takes its place.").wait_for()
    code = show_a_code(laptop)
    assert asks.get_by_text("No answer came.").count() == 0
    go(desk, MACHINES_TAB)
    loses(desk, "pair", "asked", "asked", "answered")
    field = code_field(desk, LAPTOP)
    field.fill(code)
    field.press("Enter")
    desk.locator("#app").get_by_text("No answer came. Try again.").wait_for()
    assert squeeze(field.input_value()) == code
    field.press("Enter")
    desk.locator("#app").get_by_text(f"Paired. {LAPTOP} is in the sidebar now.").wait_for()
    machine_link(desk, LAPTOP).wait_for()
    loses(laptop, "remove", "asked", "asked", "answered", "asked")
    part = its_part(laptop, "Paired machines")
    for said in (f"{DESK} wasn't removed. Try again.", f"{DESK} is removed."):
        part.get_by_role("button", name="Remove").click()
        laptop.keyboard.press("Shift+Tab")
        laptop.keyboard.press("Enter")
        laptop.locator("#app").get_by_text(said).wait_for()
        assert laptop.locator("#app").get_by_text("wasn't removed").count() == ("wasn't" in said)
    s.expects_no_answers()


def check_a_tab_that_is_shown_again_shows_how_it_stands(site: Callable[..., Site]) -> None:
    """Another tab removed the machine and turned the page off meanwhile."""
    s, there = at_the_laptop(site)
    page = s.open(LAPTOP, at=MACHINES_TAB)
    row = its_part(page, "Paired machines").locator("li")
    row.wait_for()
    remove_all(s)
    s.tell(LAPTOP, "switch", on=False)
    come_back(page)
    page.locator('[data-k="machine pages"]:not(:checked)').wait_for(timeout=4_000)
    row.wait_for(state="hidden")
    s.expects_no_answers()


def check_a_code_that_is_typed_stays_when_that_machine_closes_its_page(site: Callable[..., Site]) -> None:
    s = two(site)
    s.tell(LAPTOP, "switch", on=True)
    s.machines.sync()
    page = s.open(DESK, at=MACHINES_TAB)
    field = code_field(page, LAPTOP)
    field.fill("CVBH")
    ui_world.with_page(s.vaults[DESK], LAPTOP, None)
    go(page, "#/")
    poll(page)
    go(page, MACHINES_TAB)
    row = its_part(page, "Enter a code").locator("li", has_text=LAPTOP)
    row.get_by_text(NO_PAGE).wait_for()
    assert field.input_value() == "CVBH"
    field.fill("")
    field.blur()
    poll(page)
    field.wait_for(state="hidden")
    row.get_by_text(NO_PAGE).wait_for()


def check_a_code_ends_while_one_looks(site: Callable[..., Site]) -> None:
    """Eval 5: it runs out, it is typed wrong five times, a newer one of
    another tab takes its place, a reload forgets it. Time is played in the
    server's answers, since a code is timed by its own clock."""
    s = two(site)
    s.tell(LAPTOP, "switch", on=True)
    s.machines.sync()
    page = s.open(LAPTOP, at=MACHINES_TAB)
    left = [30.0]
    said_left = lambda said: said.get("code") and left and said["code"]["state"] == "open" and said["code"].update(left=left[0], state="open" if left[0] else "late")  # noqa: E731
    answers(page, "/api/machines/state", said_left)
    show_a_code_quickly(page)
    page.locator("#code-left", has_text=re.compile(r"^0:(30|2\d)$")).wait_for(timeout=4_000)
    page.clock.fast_forward(27_000)
    page.locator("#code-left", has_text=re.compile(r"^0:0\d$")).wait_for()
    left[0] = 0.0
    part = its_part(page, "Pair another machine")
    part.get_by_text("The code has run out.").wait_for()
    assert part.locator(".code").count() == 0
    left.clear()
    part.get_by_role("button", name="Show a new code").click()
    page.locator(".code").wait_for()
    assert focused(page) == "code"
    with s.tab(DESK) as desk:
        for _ in range(5):
            s.asks(desk, "pair", machine=LAPTOP, code="ABCDEFGH")
    part.get_by_text("The code was typed wrong too often, so it is good no longer.").wait_for()
    show_a_code_quickly(page)
    page.reload()
    page.wait_for_selector("#app[aria-busy=false]")
    part.get_by_text("A code can still be used that isn't shown here. A new one takes its place.").wait_for()
    assert part.locator(".code").count() == 0
    show_a_code_quickly(page)
    left.append(540.0)
    page.clock.fast_forward(60_000)
    page.locator("#code-left", has_text=re.compile(r"^(9:00|8:5\d)$")).wait_for()
    asked: list[str] = []
    page.on("requestfinished", lambda request: asked.append(request.url) if request.url.endswith("/api/machines/state") else None)
    soon(page, lambda: len(asked) == 1)
    assert part.locator(".code").is_visible()
    s.tell(LAPTOP, "code")
    left.clear()
    part.get_by_text("A code can still be used that isn't shown here. A new one takes its place.").wait_for()
    assert part.locator(".code").count() == 0


def show_a_code_quickly(page: Page) -> None:
    its_part(page, "Pair another machine").get_by_role("button", name=re.compile("^Show a")).click()
    page.locator(".code").wait_for()


def check_a_reload_in_the_middle_of_turning_on_tells_the_truth(site: Callable[..., Site]) -> None:
    """Eval 5: Tailscale takes six seconds at the one machine, and never
    answers at the other, whose failure is told once the server gave up."""
    s = two(site)
    script, changes = s.machines.tailnet.machine(LAPTOP).script, 'if "silent" in plays:\n'
    text = script.read_text(encoding="utf-8")
    assert text.count(changes) == 1
    script.write_text(text.replace(changes, f'if "slow" in plays:\n    time.sleep(6)\n{changes}'), encoding="utf-8")
    for name, plays in ((LAPTOP, "slow"), (DESK, "silent")):
        s.machines.tailnet.machine(name).plays(plays)
    pages = [s.open(name, at=MACHINES_TAB) for name in (LAPTOP, DESK)]
    for page in pages:
        its_switch(page).click()
        page.locator("#set-pages").get_by_text("Turning on…").wait_for()
        page.wait_for_timeout(1_500)
        page.reload()
        page.wait_for_selector("#app[aria-busy=false]")
        page.locator("#set-pages").get_by_text("Turning on…").wait_for()
        assert its_switch(page).is_checked()
    laptop, desk = pages
    laptop.locator("#app").get_by_text("On, at https://my-laptop.tail0000.ts.net:").wait_for(timeout=20_000)
    assert laptop.locator("#set-pages").get_by_role("status").count() == 0
    while s.asks(desk, "state")["turning"] is not None:
        desk.wait_for_timeout(300)
    since = time.monotonic()
    desk.locator("#set-pages").get_by_text("The page wasn't turned on. Try again.").wait_for()
    assert time.monotonic() - since < 3 and not its_switch(desk).is_checked()
    s.machines.tailnet.machine(DESK).plays()
    desk.locator("#set-pages").get_by_role("button", name="Try again").click()
    desk.locator("#app").get_by_text("On, at https://desk-pc.tail0000.ts.net:").wait_for(timeout=40_000)


def check_the_last_click_on_the_switch_is_what_it_ends_on(site: Callable[..., Site]) -> None:
    """Off, on, off and on, off, on, while Tailscale still works on the first
    click: the third asks for the same as that one, and is a wish of its own."""
    s = two(site)
    mine = s.machines.tailnet.machine(LAPTOP)
    text, changes = mine.script.read_text(encoding="utf-8"), 'if "silent" in plays:\n'
    assert text.count(changes) == 1
    mine.script.write_text(text.replace(changes, f'if "slow" in plays:\n    time.sleep(1)\n{changes}'), encoding="utf-8")
    page = s.open(LAPTOP, at=MACHINES_TAB)
    its_switch(page).click()
    page.locator("#set-pages").get_by_text("On, at https://").wait_for()
    mine.plays("slow")
    on_its_way: list[Request] = []
    page.on("request", lambda one: on_its_way.append(one) if one.url.endswith("/api/machines/switch") else None)
    for done in ("requestfinished", "requestfailed"):
        page.on(done, lambda one: on_its_way.remove(one) if one in on_its_way else None)
    for apart, ends_on in ((400, False), (400, True), (150, False), (150, True)):
        for wait in (apart, apart, 50):
            its_switch(page).click()
            page.wait_for_timeout(wait)
        assert len(on_its_way) == 3, "the first click is done already"
        until(lambda: page.wait_for_timeout(200) or not on_its_way, within=40)
        case = f"{apart} ms apart, last {'on' if ends_on else 'off'}"
        assert s.asks(page, "state")["on"] is ends_on is its_switch(page).is_checked(), case
        assert page.locator("#set-pages .bad").count() == 0, case
    s.expects_no_answers()


def check_why_the_page_isnt_open_is_said_by_the_switch(site: Callable[..., Site], shots: Path) -> None:
    """Rule 6: no Tailscale; stopped after it was on; an entry that stays;
    turned on and straight back off, where the first answer doesn't count."""
    s = two(site)
    mine = s.machines.tailnet.machine(LAPTOP)
    mine.becomes(backend="Stopped")
    page = s.open(LAPTOP, at=MACHINES_TAB)
    row = page.locator("#set-pages")
    its_switch(page).focus()
    page.keyboard.press("Space")
    row.get_by_text("Tailscale isn't running on this machine. Start it and log in, then try again.").wait_for()
    assert not its_switch(page).is_checked() and row.locator(".bad").count() == 1
    page.screenshot(path=shots / "machines-no-tailscale.png", full_page=True)
    mine.becomes(backend="Running")
    row.get_by_role("button", name="Try again").click()
    row.get_by_text("On, at https://").wait_for()
    assert row.locator(".bad").count() == 0 and row.get_by_role("button").count() == 0
    mine.plays("denied")
    its_switch(page).click()
    row.get_by_text("Tailscale didn't take back its entry for it").wait_for()
    assert not its_switch(page).is_checked()
    mine.plays()
    row.get_by_role("button", name="Turn it off again").click()
    row.locator(".bad, [role=status]").wait_for(state="hidden")
    held: list[ThroughTheTailnet] = []
    page.route("**/api/machines/switch", held.append)
    for sent, says in ((1, "Turning on…"), (2, "Turning off…")):
        its_switch(page).click()
        row.get_by_text(says).wait_for()
        soon(page, lambda sent=sent: len(held) == sent)
    for one, is_on in zip(held, (True, False), strict=True):
        answer = one.fetch()
        assert answer.json()["on"] is is_on
        one.fulfill(answer, answer.json())
        page.wait_for_timeout(200)
        assert not its_switch(page).is_checked() and row.get_by_text("Turning off…").is_visible() is is_on


def check_what_is_tried_again_is_what_failed(site: Callable[..., Site]) -> None:
    """Turning it off fails: "Try again" turns it off, not on. The same when
    a reload lost the answer, and with it what the page remembers."""
    s = two(site)
    page = s.open(LAPTOP, at=MACHINES_TAB)
    row = page.locator("#set-pages")
    its_switch(page).click()
    row.get_by_text("On, at https://").wait_for()
    asked: list[dict] = []

    def fails_twice(one: ThroughTheTailnet) -> None:
        asked.append(one.request.post_data_json)
        if len(asked) == 2:
            one.fulfill(SimpleNamespace(status=500), {"error": "The disk is full"})
        elif len(asked) > 2:
            one.fallback()

    page.route("**/api/machines/switch", fails_twice)
    its_switch(page).click()
    soon(page, lambda: len(asked) == 1)
    page.reload()
    row.get_by_text("The page wasn't turned off. Try again.").wait_for()
    row.get_by_role("button", name="Try again").click()
    row.get_by_text("The disk is full.").wait_for()
    assert its_switch(page).is_checked()
    row.get_by_role("button", name="Try again").click()
    row.locator(".bad, [role=status]").wait_for(state="hidden")
    row.get_by_text("On, at https://").wait_for(state="hidden")
    assert [one["on"] for one in asked] == [False, False, False]
    assert not s.asks(page, "state")["on"] and not its_switch(page).is_checked()
    s.expects_no_answers()


def check_pair_pressed_too_early_does_no_harm(site: Callable[..., Site]) -> None:
    """With an empty field, by Enter and by a click, and the page draws itself
    again while the button has the focus. The code that is typed then pairs."""
    s = two(site)
    laptop, desk = s.open(LAPTOP, at=MACHINES_TAB), s.open(DESK)
    its_switch(laptop).click()
    laptop.locator("#app").get_by_text("On, at https://").wait_for()
    s.machines.sync()
    code = show_a_code(laptop)
    go(desk, MACHINES_TAB)
    field, press = code_field(desk, LAPTOP), its_part(desk, "Enter a code").get_by_role("button", name="Pair", exact=True)
    press.click()
    poll(desk)
    home_comes_again(desk)
    assert desk.evaluate("document.activeElement.dataset.k") == f"pair code {LAPTOP}"
    field.fill(code)
    press.click()
    desk.locator("#app").get_by_text(f"Paired. {LAPTOP} is in the sidebar now.").wait_for()
    s.expects_no_answers()


def check_who_cant_change_the_switch_is_told_who_can(site: Callable[..., Site]) -> None:
    """Rule 6's last: the work account, and the owner's tab beside a thread of
    another account. An address, a code and a day of last use aren't told."""
    s = two(site, ui_world.with_acme)
    s.pair()
    acme = s.open(LAPTOP, "acme", at=MACHINES_TAB)
    row = acme.locator("#set-pages")
    row.get_by_text("Only the personal account can change this.").wait_for()
    assert "On. Paired with desk-pc." in squeeze(row.inner_text()) and "tail0000" not in acme.evaluate(HELD)
    assert acme.locator(".tab-machines").get_by_role("button").count() == its_switch(acme).count() == 0
    assert of_signing_out(acme) == SIGN_OUT_HERE_ONLY
    mine = s.open(LAPTOP, at=MACHINES_TAB)
    its_switch(mine).wait_for()
    s.kill(LAPTOP)
    s.start(LAPTOP, "acme")
    mine.reload()
    mine.wait_for_selector("#app[aria-busy=false]")
    mine.locator("#set-pages").get_by_text("This can't be changed here: this page was started by a work session.").wait_for()
    assert its_switch(mine).count() == 0 and not [one for one in s.refused if one[0] == 403], s.refused
    s.expects_no_answers()


def check_in_a_release_that_shuts_it_the_tab_is_what_it_was(site: Callable[..., Site]) -> None:
    """Nothing but the list of the machines, and nothing is asked. The same
    without a second machine where it isn't shut (rule 7)."""
    def alone(vault: Path) -> None:
        manifest = vault / DEFAULT_MANIFEST_PATH
        text = manifest.read_text(encoding="utf-8")
        for host in ("desk-pc", "old-pc", "attic"):
            text = re.sub(rf"\[hosts\.{host}\][^\[]*", "", text)
        manifest.write_text(text, encoding="utf-8")
        shutil.rmtree(vault / "System/health", ignore_errors=True)

    for s in (two(site, released=False), two(site, alone, alone)):
        page = s.open(LAPTOP, at=MACHINES_TAB)
        asked: list[str] = []
        page.on("request", lambda request, asked=asked: asked.append(request.url))
        page.reload()
        page.wait_for_selector("#app[aria-busy=false]")
        page.locator("#set-machine-1").wait_for()
        page.wait_for_timeout(1_500)
        assert page.locator(".settings-tab > *").evaluate_all("all => all.every(el => el.matches('h2, .set[id^=set-machine-]'))")
        assert not [url for url in asked if "/api/machines" in url] and page.locator("#rail .machines").locator("button, [aria-current], p").count() == 0
        assert of_signing_out(page) == SIGN_OUT_HERE_ONLY


# --- the look ----------------------------------------------------------------------


LONG = "the-machine-under-the-stairs-of-the-old-bakery-that-nobody-wants-to-move"


def with_more_machines(vault: Path) -> None:
    """Five others: one with a page but not paired, one with a name longer
    than any place for it."""
    manifest = vault / DEFAULT_MANIFEST_PATH
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace("[hosts.old-pc]", f'[hosts.{LONG}]\n[hosts.old-pc]', 1), encoding="utf-8")
    ui_world.machine(vault, LONG, "2026-03-09T20:00:00Z", [], [])


def check_the_machines_tab_and_the_door_look_right(site: Callable[..., Site], shots: Path) -> None:
    """Eval 6: Settings and another machine's page, day and night, with axe."""
    s = two(site, with_more_machines)
    s.pair()
    ui_world.with_page(s.vaults[DESK], LONG, f"https://{LONG[:60]}.tail0000.ts.net:{s.machines.doors.start}")
    for scheme in ("light", "dark"):
        laptop, desk, there = s.open(LAPTOP, at=MACHINES_TAB), s.open(DESK, at=MACHINES_TAB), s.open(DESK)
        for page in (laptop, desk, there):
            page.emulate_media(color_scheme=scheme)  # type: ignore[arg-type]
        show_a_code_quickly(laptop)
        its_part(laptop, "Paired machines").get_by_role("button", name="Remove").click()
        code_field(desk, LONG).fill("ABCDEFGH")
        desk.get_by_role("button", name="Pair", exact=True).click()
        desk.locator(".enter .bad").wait_for()
        goes_to(there, LAPTOP)
        for name, page in (("host", laptop), ("visitor", desk), ("door", there)):
            for width in (1280, 900, 560, 400):
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(80)
                fits(page, name)
                no_findings(page)
                page.screenshot(path=shots / f"machines-{name}-{scheme}-{width}.png", full_page=True)
                if width < 900 and name != "host":
                    page.get_by_role("button", name="Menu").click()
                    page.wait_for_timeout(80)
                    fits(page, f"{name}'s menu")
                    page.screenshot(path=shots / f"machines-{name}-menu-{scheme}-{width}.png")
                    page.keyboard.press("Escape")
        for page in (laptop, desk, there):
            page.on("dialog", lambda dialog: dialog.accept())
            page.close()


def check_a_click_while_another_is_answered(site: Callable[..., Site]) -> None:
    """A second name is pressed while the first is still being opened: the
    last click is the one that counts, and the first answer moves nothing."""
    s = two(site, with_more_machines)
    s.pair()
    ui_world.with_page(s.vaults[DESK], LONG, f"https://{LONG[:60]}.tail0000.ts.net:{s.machines.doors.start}")
    ui_world.paired(s.vaults[DESK], LAPTOP, LONG)
    page = s.open(DESK, at="#/log")
    held: list[Route] = []
    page.route("**/api/machines/open", lambda route: held.append(route.route))
    machine_link(page, LAPTOP).click()
    soon(page, lambda: len(held) == 1)
    machine_link(page, LONG).click()
    soon(page, lambda: len(held) == 2)
    assert of_row(page, LAPTOP).inner_text().strip().startswith(LAPTOP) and f"Opening {LONG}…" in of_row(page, LONG).inner_text()
    held[0].fulfill(json={"link": f"https://{LAPTOP}.tail0000.ts.net/#login=x", "reason": None, "detail": None})
    page.wait_for_timeout(400)
    assert page.url.startswith("http://127.0.0.1"), page.url
    held[1].fulfill(json={"link": None, "reason": "stopped", "detail": None})
    of_row(page, LONG).get_by_text(f"Erudition isn't running on {LONG}.").wait_for()


def check_look_again_asks_for_a_sync_and_says_what_came(site: Callable[..., Site]) -> None:
    """Rule 6: the other machine's address comes with a sync. The tab asks for
    one when it opens; the end of a sync is played in the Home document."""
    s = two(site)
    s.tell(LAPTOP, "switch", on=True)
    page = s.open(DESK)
    asked: list[Request] = []
    page.on("request", lambda request: asked.append(request) if request.url.endswith("/api/sync") else None)
    state, lines = ["synced"], ["The remote didn't answer"]
    answers(page, "/api/home", lambda home: home.update(sync={"state": state[0], "at": None, "lines": lines, "files": []}))
    poll(page)
    go(page, MACHINES_TAB)
    again = its_part(page, "Enter a code").get_by_role("button", name="Look again")
    soon(page, lambda: len(asked) == 1)
    again.wait_for()
    state[0] = "syncing"
    again.click()
    busy = its_part(page, "Enter a code").get_by_role("button", name="Looking…")
    busy.wait_for()
    soon(page, lambda: len(asked) == 2)
    busy.click()
    page.wait_for_timeout(300)
    assert len(asked) == 2 and focused(page) == "look for pages"
    state[0] = "synced"
    poll(page)
    its_part(page, "Enter a code").get_by_text("Nothing new.").wait_for()
    state[0] = "failed"
    for why, said in ((lines[:], "Not synced: The remote didn't answer."), ([], "Not synced.")):
        lines[:] = why
        again.click()
        its_part(page, "Enter a code").get_by_text(said, exact=True).wait_for()
        assert its_part(page, "Enter a code").get_by_text("Nothing new.").count() == 0 and page.locator("#said").inner_text() == said
    state[0], is_lost = "synced", [True]
    poll(page)
    its_part(page, "Enter a code").get_by_text("Not synced.").wait_for(state="hidden")
    page.route("**/api/sync", lambda one: one.route.abort() if is_lost else one.fallback())
    again.click()
    its_part(page, "Enter a code").get_by_text("No answer came. Try again.").wait_for()
    is_lost.clear()
    s.expects_no_answers()
    state[0] = "syncing"
    again.click()
    busy.wait_for()
    s.machines.sync()
    state[0] = "synced"
    poll(page)
    code_field(page, LAPTOP).wait_for()
    assert its_part(page, "Enter a code").get_by_text("Nothing new.").count() == 0


def installs_at_the_laptop(s: Two) -> update_world.Machine:
    """`my-laptop`'s server is one of a made-up machine whose install waits before each step."""
    s.kill(LAPTOP)
    vault, given = s.vaults[LAPTOP], s._environment
    machine = update_world.Machine(vault.parent, vault)
    by_steps(machine)
    own = vault.parent / "runs-from"
    ui_world.write(own, "sitecustomize.py", f"import sys\nsys.prefix = {str(machine.prefix)!r}\nimport erudition\nerudition.__version__ = {NOW!r}\n")

    def environment(name: str, account: str) -> dict[str, str]:
        env = given(name, account)
        return {**env, "PYTHONPATH": f"{own}{os.pathsep}{env['PYTHONPATH']}", "https_proxy": "http://127.0.0.1:9"} if name == LAPTOP else env

    s._environment = environment  # type: ignore[method-assign]
    s.links[LAPTOP] = s.start(LAPTOP)
    return machine


def check_an_install_shows_its_steps_on_another_machine_too(site: Callable[..., Site], shots: Path) -> None:
    """v25/03, 3: by "Show steps" alone, without a running time, since the two
    clocks can differ, and without what is done at the machine itself."""
    s = two(site)
    machine = installs_at_the_laptop(s)
    s.pair()
    page = s.open(DESK)
    goes_to(page, LAPTOP)
    machine.clock_is(time.time() - page.evaluate("Date.now()") / 1000)
    machine.upgrades(check="server", at="checked", waits=("checked",))
    run = subprocess.Popen([*update_world.versions.command(machine.prefix), "upgrade", "--to", NEXT], cwd=s.vaults[LAPTOP],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    show_steps(page).wait_for()
    assert window_of(page) is None
    show_steps(page).click()
    window = until_steps(page, "checked")
    assert (window["title"], window["time"], window["buttons"]) == (f"Installing {NEXT}", "", ["Hide"]), window
    page.screenshot(path=shots / "window-elsewhere.png")
    machine.go("checked")
    window = until_steps(page, "checked", "failed")
    assert run.wait(20) == 1 and (window["title"], window["buttons"]) == (f"{NEXT} wasn't installed", ["Close"]), window
    left = {"state": "done", "to": NEXT, "why": None, "details": None, "steps": [{**step, "done": True, "seconds": 1.0} for step in LOOKS["left"]["steps"]],
            "left": [{"account": "personal", "to_do": [{"line": "erudition bootstrap, since it asks for it", "command": "erudition bootstrap"}]}]}
    answers(page, "/api/install", lambda doc: doc.update(left))
    poll(page)
    until_window(page, f"{NEXT} is in use")
    window = window_of(page)
    assert window and window["notes"] == ["To do: erudition bootstrap, since it asks for it.", f"Do this at {LAPTOP}."] and window["buttons"] == ["Close"], window
    s.expects_no_answers()


def check_an_install_that_keeps_another_machines_server_says_the_way_back(site: Callable[..., Site]) -> None:
    """v25/04: the words of the bar and of the line there, 90 seconds after the last answer."""
    s = two(site)
    machine = installs_at_the_laptop(s)
    s.pair()
    page = s.open(DESK)
    goes_to(page, LAPTOP)
    run = subprocess.Popen([*update_world.versions.command(machine.prefix), "upgrade", "--to", NEXT], cwd=s.vaults[LAPTOP],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    machine.go("begin")
    show_steps(page).wait_for()
    s.kill(LAPTOP)
    soon(page, lambda: bar_of(page) == line_of(page) == INSTALLING)
    page.clock.run_for(95_000)
    late = f"Erudition hasn't come back since the install of {NEXT} began. Go back to {DESK} and open {LAPTOP} again."
    soon(page, lambda: bar_of(page) == line_of(page) == late)
    run.kill()
    run.wait(20)
    s.expects_no_answers()
