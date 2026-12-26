"""The checks of another machine's page (v22/06): its name in the sidebar
leads there, the strip leads back, and Settings holds the switch, the codes
and the pairings.

Run by scripts/ui_check.py, which gives every name used here. Two real servers
play the two machines; `ui_world.Tailnet` stands in for Tailscale between
them, so a pass says nothing of the real `tailscale serve`."""

from __future__ import annotations

from urllib.parse import urlsplit

from playwright.sync_api import Dialog
from ui_check import *  # noqa: F403

LAPTOP, DESK = "my-laptop", "desk-pc"
ACCOUNTS = ("", "acme")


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
        page.on("console", lambda message: self.trouble.append(message.text) if message.type in ("error", "warning") else None)
        page.on("pageerror", lambda error: self.trouble.append(str(error)))
        page.on("request", lambda request: self._stays(page, request))
        page.on("response", lambda answer: self.refused.append((answer.status, urlsplit(answer.url).path)) if answer.status >= 400 else None)
        page.goto(self.new_link(name, account, thread))
        page.wait_for_selector("#app[aria-busy=false]")
        if at:
            go(page, at)
        return page

    def _stays(self, page: Page, request: Request) -> None:
        """No page asks anyone but the server it came from."""
        if not request.is_navigation_request() and urlsplit(request.url).netloc not in ("", urlsplit(page.url).netloc) and not request.url.startswith("blob:"):
            self.trouble.append(f"{page.url} asked {request.url}")

    def tell(self, name: str, what: str, account: str = "", **body: object) -> dict:
        """What a person does there in another tab, without drawing one."""
        page = self.open(name, account)
        try:
            return page.evaluate("""([what, body]) => fetch(`/api/machines/${what}`, {method: "POST", body: JSON.stringify(body),
                headers: {"Content-Type": "application/json", "X-Erudition-Key": sessionStorage.getItem("key")}}).then(said => said.json())""", [what, body])
        finally:
            page.close()

    def pair(self, host: str = LAPTOP, visitor: str = DESK) -> None:
        """The switch is on at `host`, and `visitor` may open its page."""
        said = self.tell(host, "switch", on=True)
        assert said["why"] is None, said
        self.machines.sync()
        paired = self.tell(visitor, "pair", machine=host, code=self.tell(host, "code")["code"])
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
