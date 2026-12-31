"""What the page says of a newer Erudition and how it installs one (v21/10:
erudition/updates.py, `/api/upgrade`), on `update_world`'s made-up machine:
its `erudition upgrade` is a stand-in, and so is PyPI. Nothing is installed."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import platform
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import erudition
import ui_world
import update_world
from erudition import access, changes, home, launch, logline, pins, refusals, threadpage, ui, updates, upgrade, versions
from erudition.access import AccountView
from erudition.dailynote import WORKDIR, read_json
from erudition.manifest import DEFAULT_MANIFEST_PATH
from erudition.vault import Vault
from test_changes import Clock, Tab, unnamed
from test_page_data import Page
from test_pins import StandIn
from test_ui_accounts import approved_without_acme
from update_world import BEGAN, LATER, NEXT, NOW, OLD, SITE, until

CANNOT_BEGIN = f"another run has put {OLD} in use meanwhile; run it again"
"""What `erudition upgrade` can refuse with before it has written anything."""
ASK = "Running sessions keep the version they began with until they end."
INSTALL = {"label": "Install", "to": NEXT, "ask": f"Install {NEXT}? {ASK}"}
AGAIN = {**INSTALL, "label": "Try again"}
BACK = {"label": f"Go back to {OLD}", "to": OLD, "ask": f"Go back to {OLD}? {ASK}"}


class Machine(update_world.Machine):
    """This process is the Erudition that runs there."""

    def page(self, account: str = access.PERSONAL) -> dict:
        view = None if account == access.PERSONAL else AccountView(account, access.load_lock(self.vault), self.vault)
        return home.build(ui_world.config(), ui_world.NOW, home.SeenStore(self.vault, account, record=False), view)

    def update(self, account: str = access.PERSONAL) -> dict:
        return self.page(account)["update"]


@pytest.fixture
def machine(tmp_path, monkeypatch) -> Machine:
    machine = Machine(tmp_path, ui_world.build(tmp_path, monkeypatch))
    monkeypatch.setattr(sys, "prefix", str(machine.prefix))
    monkeypatch.setattr(erudition, "__version__", NOW)
    monkeypatch.setattr(pins, "PYPI", "http://127.0.0.1:9")
    return machine


# --- the row of this machine (eval 1) ---------------------------------------


def a_failed_install(machine: Machine) -> None:
    machine.pins(NEXT)
    machine.says(result="failed", was=NOW, to=NEXT, check="server")


def a_cut_short_install(machine: Machine) -> None:
    machine.pins(NEXT)
    machine.says(result="installing", was=NOW, to=NEXT)


def held_back(machine: Machine) -> None:
    machine.pins(NEXT)
    machine.says(result="back", was=NEXT, to=NOW, previous=NEXT, held=NEXT)


def newer_on_pypi(machine: Machine) -> None:
    machine.pins(NOW)
    machine.looked(LATER)


def newest_on_pypi(machine: Machine) -> None:
    machine.pins(None)
    machine.looked(NOW)


def without_a_pin(machine: Machine) -> None:
    machine.pins(None)


def pinned(version: str):
    def pin(machine: Machine) -> None:
        machine.pins(version)
        machine.says()
    return pin


ROWS = {
    "pin above installed": (pinned(NEXT), "ready", f"Erudition {NEXT} is ready to install.", INSTALL),
    "last install failed": (a_failed_install, "failed", f"{NEXT} wasn't installed: its MCP server doesn't answer. {NOW} is still in use.", AGAIN),
    "last install cut short": (a_cut_short_install, "failed", f"{NEXT} wasn't installed: the run was cut short. {NOW} is still in use.", AGAIN),
    "newer on PyPI than the pin": (newer_on_pypi, "out", f"{LATER} is out, not pinned yet.", None),
    "held back": (held_back, "held", f"{NEXT} is held back on this machine.", INSTALL),
    "level": (pinned(NOW), "level", f"{NOW}, up to date.", BACK),
    "level with PyPI": (newest_on_pypi, "level", f"{NOW}, up to date.", None),
    "nobody knows a newest": (without_a_pin, "level", f"{NOW} is in use.", None),
}


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("row", ROWS)
def test_the_row_says_what_can_be_installed_here(machine, row, account):
    """Going back is the personal account's alone (rule 5)."""
    build, state, line, button = ROWS[row]
    build(machine)
    said = machine.update(account)
    assert (said["state"], said["line"]) == (state, line)
    assert said["button"] == (None if button == BACK and account == "acme" else button)


def test_a_vault_without_a_machine_manifest_says_it_too(machine):
    """Health is off there, and what waits can still be installed."""
    machine.pins(NEXT)
    (machine.vault / DEFAULT_MANIFEST_PATH).unlink()
    page = machine.page()
    assert (page["health"]["state"], page["update"]["button"]) == ("off", INSTALL)


def test_a_manifest_that_cannot_be_read_is_the_rows_own_error(machine):
    """Its words are the personal account's."""
    machine.pins(None)
    (machine.vault / DEFAULT_MANIFEST_PATH).write_text("the-garden = [", encoding="utf-8")
    said = machine.page()
    assert (said["update"]["state"], said["activity"]["state"]) == ("error", "error")
    path = Path(DEFAULT_MANIFEST_PATH)
    assert str(path) in said["update"]["message"] and path.name not in json.dumps(machine.update("acme"))


def test_a_run_that_has_the_lock_is_said_as_installing(machine):
    machine.pins(NEXT)
    machine.says(result="installing", was=NOW, to=NEXT)
    with machine.versions.locked():
        said = machine.update()
    assert (said["line"], said["button"]) == (f"Installing {NEXT}. This page comes back by itself.", None)


@pytest.mark.parametrize("before", ["gone", "not whole", "a link", "newer"])
def test_only_an_older_version_that_can_run_is_offered_to_go_back_to(machine, before):
    machine.pins(NOW)
    machine.says(previous=NEXT if before == "newer" else OLD)
    folder = machine.versions.folder(OLD)
    if before == "newer":
        machine.has(NEXT)
    elif before == "not whole":
        (folder / versions.PYTHON).unlink()
    else:
        elsewhere = folder.rename(machine.home / "elsewhere")
        if before == "a link":
            ui_world.link(folder, elsewhere)
    assert machine.update()["button"] is None


def test_going_back_leads_where_the_command_goes_after_a_run_that_was_cut_short(machine):
    """The version was switched to and nothing written of it: `--back` ends
    that run first, and then takes the version from before it."""
    machine.pins(NEXT)
    machine.has(NEXT)
    machine.uses(NEXT)
    machine.says(result="installing", was=NOW, to=NEXT, previous=OLD)
    assert machine.update()["button"]["to"] == NOW


@pytest.mark.parametrize("url", ["a checkout", None])
def test_an_install_that_uv_did_not_make_says_where_to_update_it(machine, tmp_path, monkeypatch, url):
    """It has no button, whatever the vault pins."""
    info = tmp_path / "venv" / SITE / f"erudition_mcp-{NOW}.dist-info"
    info.mkdir(parents=True)
    if url:
        (info / "direct_url.json").write_text('{"url": "file:///somewhere"}', encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "venv"))
    machine.pins(NEXT)
    said = machine.update()
    line = "Runs from source; update it there." if url else "Not installed with uv; update it where it was installed."
    assert (said["state"], said["line"], said["button"]) == ("source", line, None)


def test_uvs_own_install_of_a_release_can_be_updated_from_the_page(machine, tmp_path, monkeypatch):
    """Its first upgrade moves it into a folder of the versions."""
    tool = tmp_path / "tools" / "erudition-mcp"
    (tool / SITE / f"erudition_mcp-{NOW}.dist-info").mkdir(parents=True)
    (tool / "uv-receipt.toml").write_text('[tool]\nrequirements = [{ name = "erudition-mcp" }]\n', encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(tool))
    monkeypatch.setenv("ERUDITION_HOME", str(tmp_path / "not there yet"))
    machine.pins(NEXT)
    assert machine.update()["button"] == INSTALL


# --- waiting on you ---------------------------------------------------------


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("row", ROWS)
def test_what_can_be_installed_waits_on_you(machine, row, account):
    """The first two rows alone. It comes once: doctor's check that says the
    same with a command waits only where this doesn't and the version it asks
    for isn't in use yet."""
    build, state, line, button = ROWS[row]
    build(machine)
    failed = [ui_world.check(id, "fail", "what it found", "erudition upgrade") for id in ("version", "skills")]
    ui_world.doctor_result(machine.vault, failed, account=account)
    waiting = machine.page(account)["waiting"]
    found = [(item["title"], item["state"], item["button"]) for item in waiting["items"] if item["kind"] == "update"]
    assert found == ([(line, state, button)] if state in ("ready", "failed") else [])
    assert waiting["totals"]["update"] == len(found)
    checks = [item["title"] for item in waiting["items"] if item["kind"] == "check" and item["title"].endswith("failed on this machine")]
    assert checks == [*(["Version failed on this machine"] if row == "held back" else []), "Skills failed on this machine"]


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_doctors_older_line_on_the_version_goes_once_that_is_in_use(machine, account):
    """Its next run is hours away, and it asked for what has happened since.
    The page of a machine says one thing of it in every place, also where the
    line was a warning: the version was held back, and then installed."""
    def says(status: str, by: str = NOW) -> dict:
        ui_world.doctor_result(machine.vault, [ui_world.check("version", status, f"{by} installed, the vault expects {NEXT}", "erudition upgrade"),
                                               ui_world.check("skills", "fail", "not linked", "erudition bootstrap")], account=account, by=by)
        page = machine.page(account)
        here = next(one for one in page["health"]["machines"] if one["this_machine"])
        mine = here["accounts"][account]
        return {"to fix": [problem["name"] for problem in page["health"]["problems"] if problem["account"] == account],
                "the machine": mine["failed"] + mine["warned"], "rail": page["rail"]["counts"]["health_to_fix"]}

    machine.pins(NEXT)
    for status in ("fail", "warn"):
        said = says(status)
        assert (sorted(said["to fix"]), sorted(said["the machine"])) == (["Skills", "Version"], ["Skills", "Version"]), status
        machine.has(NEXT)
        machine.uses(NEXT)
        now = says(status)
        assert (now["to fix"], now["the machine"], now["rail"]) == (["Skills"], ["Skills"], said["rail"] - 1), status
        machine.uses(NOW)


def test_a_machine_whose_only_trouble_was_the_version_is_fine_once_that_is_in_use(machine):
    machine.pins(NEXT)
    ui_world.doctor_result(machine.vault, [ui_world.check("version", "fail", f"{NOW} installed, the vault expects {NEXT}", "erudition upgrade")], by=NOW)
    state = lambda: next(one["state"] for one in machine.page()["health"]["machines"] if one["this_machine"])  # noqa: E731
    assert state() == "failed"
    machine.has(NEXT)
    machine.uses(NEXT)
    assert state() == "ok"


def test_what_doctor_says_of_the_version_that_is_in_use_stays(machine):
    """A pin that can't be read is no version that is in use, and what the
    version in use found itself is news."""
    machine.pins(NEXT)
    machine.has(NEXT)
    machine.uses(NEXT)
    warned = ui_world.check("version", "warn", f"{NEXT}; the pin's file can't be read")
    ui_world.doctor_result(machine.vault, [warned], by=NEXT)
    assert [problem["name"] for problem in machine.page()["health"]["problems"]] == ["Version"]


# --- a click (eval 2) -------------------------------------------------------


@pytest.fixture
def tab(machine):
    """A tab of the page, whose server runs in this process."""
    opened: list[Page] = []

    def _tab(account: str = "personal", **limits: float) -> Page:
        opened.append(Page(account, **limits))
        return opened[-1]

    yield _tab
    for one in opened:
        one.close()


def row_of(tab: Page) -> dict:
    status, home = tab.ask("/api/home?poll=1")
    assert status == 200
    return home["update"]


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_click_installs_what_the_vault_pins(machine, tab, account):
    """In a process of its own, told the version that the button named."""
    machine.pins(NEXT)
    machine.says()
    machine.upgrades(waits=("begin", "install"))
    page = tab(account)
    status, said = page.ask("/api/upgrade", {"to": NEXT})
    installing = f"Installing {NEXT}. This page comes back by itself."
    assert (status, said["update"]["line"], said["update"]["button"]) == (200, installing, None)
    run, = until(machine.ran)
    assert run["args"] == ["upgrade", "--vault", str(machine.vault), "--to", NEXT]
    assert os.path.samefile(run["cwd"], machine.vault)
    assert row_of(page)["line"] == installing
    machine.go("begin")
    until(machine.versions.is_busy)
    assert row_of(page)["line"] == installing
    machine.go("install")
    until(lambda: row_of(page)["state"] != "installing")
    assert (row_of(page)["line"], machine.versions.current()) == (f"{NEXT}, up to date.", NEXT)


def test_going_back_takes_the_version_before_and_is_the_personal_accounts_alone(machine, tab):
    machine.pins(NOW)
    machine.says()
    machine.upgrades()
    status, said = tab("acme").ask("/api/upgrade", {"to": OLD})
    assert (status, said) == (403, {"error": "Only the personal account goes back to an older version."})
    refused = json.loads((machine.vault / refusals.LOG_PATH).read_text(encoding="utf-8"))
    assert (refused["account"], refused["action"], refused["surface"]) == ("acme", "upgrade", "ui")
    page = tab()
    assert page.ask("/api/upgrade", {"to": OLD})[0] == 200
    until(lambda: row_of(page)["state"] == "held")
    assert [run["args"][3:] for run in machine.ran()] == [["--back"]]


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_no_other_version_is_installed(machine, tab, account):
    machine.pins(NEXT)
    machine.says(previous=None)
    machine.upgrades()
    page = tab(account)
    for body in ({"to": LATER}, {"to": NOW}, {"to": OLD}, {"to": "--back"}, {"to": "latest"}, {"to": 1}, {"to": ""}, {}):
        status, said = page.ask("/api/upgrade", body)
        assert (status, list(said)) == (400, ["error"]), body
    only = "Only the version that the vault pins can be installed here, or the one before it."
    assert page.ask("/api/upgrade", {"to": LATER})[1]["error"] == only
    machine.pins(NOW)
    assert page.ask("/api/upgrade", {"to": NOW}) == (400, {"error": f"{NOW} is in use already."})
    assert machine.ran() == []


def test_a_second_click_while_one_runs_changes_nothing(machine, tab):
    """From another tab, of another account."""
    machine.pins(NEXT)
    machine.upgrades(waits=("begin",))
    pages = [tab(), tab(), tab("acme")]
    answers = [page.ask("/api/upgrade", {"to": NEXT}) for page in pages]
    assert [(status, said["update"]["state"]) for status, said in answers] == [(200, "installing")] * 3
    machine.go("begin")
    until(lambda: row_of(pages[0])["state"] != "installing")
    assert len(machine.ran()) == 1


def test_clicks_at_the_same_moment_start_one_run(machine, tab):
    """Each click has the lock to itself while it asks `ps`, and gives up after ten seconds: three are done by then on a slow machine too."""
    machine.pins(NEXT)
    machine.upgrades(waits=("begin",))
    pages = [tab() for _ in range(3)]
    together, answers = threading.Barrier(len(pages)), []

    def click(page: Page) -> None:
        together.wait()
        answers.append(page.ask("/api/upgrade", {"to": NEXT})[1]["update"]["state"])

    clicks = [threading.Thread(target=click, args=(page,)) for page in pages]
    for one in clicks:
        one.start()
    for one in clicks:
        one.join()
    assert answers == ["installing"] * len(pages)
    machine.go("begin")
    until(lambda: row_of(pages[0])["state"] != "installing")
    assert len(machine.ran()) == 1


def test_an_account_that_left_installs_nothing(machine, tab):
    machine.pins(NEXT)
    machine.upgrades()
    page = tab("acme")
    approved_without_acme(machine.vault)
    assert page.ask("/api/upgrade", {"to": NEXT})[0] == 403 and machine.ran() == []


def test_an_account_that_left_while_its_click_waited_installs_nothing(machine, tab):
    """Behind the click of another."""
    machine.pins(NEXT)
    machine.upgrades()
    page, answers = tab("acme"), []
    row_of(page)
    click = threading.Thread(target=lambda: answers.append(page.ask("/api/upgrade", {"to": NEXT})[0]))
    with logline.file_lock(machine.vault / WORKDIR / f"{updates.RUN}.lock"):
        click.start()
        click.join(1)
        assert click.is_alive()
        approved_without_acme(machine.vault)
    click.join()
    assert answers == [403] and machine.ran() == []


# --- how a run ended --------------------------------------------------------


def clicked(machine: Machine, tab: Page, to: str = NEXT) -> None:
    """A click, and its run is over."""
    assert tab.ask("/api/upgrade", {"to": to})[0] == 200
    until(lambda: row_of(tab)["state"] != "installing")


def test_a_run_that_refuses_says_why_to_the_personal_account_alone(machine, tab):
    """It wrote no `state.json`: only what it printed tells."""
    machine.pins(NEXT)
    machine.says()
    machine.upgrades(refuses=f"nothing can be written in {machine.home}")
    page = tab()
    clicked(machine, page)
    assert row_of(page) == {"state": "failed", "message": None, "fix": None, "installed": NOW, "to": NEXT, "button": AGAIN, "looked": None,
                            "line": f"{NEXT} wasn't installed: nothing can be written in {machine.home}. {NOW} is still in use."}
    acme = tab("acme").ask("/api/home?poll=1")[1]
    assert acme["update"]["line"] == f"{NEXT} wasn't installed: it couldn't begin. {NOW} is still in use."
    assert str(machine.home) not in json.dumps(acme)


NO_ANSWER = "PyPI didn't prove who published it"


@pytest.mark.parametrize("lacks", ["PyPI", "uv"])
def test_the_real_commands_own_reason_is_told_to_the_personal_account(machine, monkeypatch, lacks):
    """As a click has it run, with its output in `upgrade.log`. It names what
    failed in fixed words, which another account gets alone: the reason can
    hold a path."""
    machine.pins(NEXT)
    machine.says()
    program = str(machine.prefix / versions.PROGRAM)
    host = upgrade.Host(prefix=machine.prefix, which=lambda name: None, found=lambda prefix: program, stop_page=lambda vault: None,
                        start_page=lambda *page: None)
    if lacks == "uv":
        monkeypatch.setattr(upgrade, "judged", lambda version: None)
    before = machine.versions.state()
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        assert upgrade.run(["--to", NEXT, "--vault", str(machine.vault)], host) == 1
    ui_world.write(machine.vault, ".erudition/upgrade.log", printed.getvalue())
    updates.Run(own_dead_process(), None, NEXT, updates._now(), before.text()).write(machine.vault)
    words = NO_ANSWER if lacks == "PyPI" else "it couldn't be installed"
    line = machine.update()["line"]
    assert line.startswith(f"{NEXT} wasn't installed: {words} ({lacks} ") and line.endswith(f"). {NOW} is still in use."), line
    assert machine.update("acme")["line"] == f"{NEXT} wasn't installed: {words}. {NOW} is still in use."
    assert told(machine)["details"].startswith(f"Erudition {NEXT} wasn't installed: {words}. {NOW} is still in use.\n{MORE_OF_IT}\n")


def own_dead_process() -> int:
    ended = subprocess.Popen([sys.executable, "-c", ""], stdin=subprocess.DEVNULL)
    ended.wait(timeout=30)
    return ended.pid


def test_what_a_terminal_run_failed_with_later_is_not_told_with_the_clicks_reason(machine, tab):
    machine.pins(NEXT)
    machine.upgrades(check="install", why="uv not found")
    page = tab()
    clicked(machine, page)
    assert "it couldn't be installed (uv not found)" in row_of(page)["line"]
    machine.says(result="failed", was=NOW, to=NEXT, check="server")
    assert row_of(page)["line"] == f"{NEXT} wasn't installed: its MCP server doesn't answer. {NOW} is still in use."


def test_try_again_after_a_failed_check_can_install_it(machine, tab):
    machine.pins(NEXT)
    machine.upgrades(check="doctor")
    page = tab("acme")
    clicked(machine, page)
    assert row_of(page)["line"] == f"{NEXT} wasn't installed: its doctor fails what the version before didn't. {NOW} is still in use."
    assert row_of(tab())["line"] == f"{NEXT} wasn't installed: its doctor fails what the version before didn't (it said so). {NOW} is still in use."
    machine.upgrades()
    clicked(machine, page)
    assert row_of(page)["line"] == f"{NEXT}, up to date."


@pytest.mark.parametrize("step", ["begin", "install"])
def test_a_run_that_is_killed_was_cut_short(machine, tab, step):
    machine.pins(NEXT)
    machine.upgrades(waits=(step,))
    page = tab()
    page.ask("/api/upgrade", {"to": NEXT})
    run, = until(machine.ran)
    if step == "install":
        until(machine.versions.is_busy)
    os.kill(run["pid"], signal.SIGTERM)
    until(lambda: row_of(page)["state"] != "installing")
    assert row_of(page)["line"] == f"{NEXT} wasn't installed: the run was cut short. {NOW} is still in use."


@pytest.mark.skipif(versions.WINDOWS, reason="a session of processes is not a thing of Windows")
def test_a_run_has_a_session_of_its_own(machine, tab):
    """Else it ends with the terminal that the server was started in."""
    machine.pins(NEXT)
    machine.upgrades(waits=("begin",))
    tab().ask("/api/upgrade", {"to": NEXT})
    run, = until(machine.ran)
    assert os.getsid(run["pid"]) == run["pid"] != os.getsid(0)
    machine.go("begin")
    until(lambda: not logline._pid_alive(run["pid"]))


def test_the_server_that_comes_next_knows_of_the_run(machine, tab):
    """The one that began it is stopped by it, at any step."""
    machine.pins(NEXT)
    machine.upgrades(waits=("begin",))
    first = tab()
    first.ask("/api/upgrade", {"to": NEXT})
    until(machine.ran)
    assert row_of(tab())["state"] == "installing"
    machine.go("begin")
    until(lambda: row_of(first)["state"] != "installing")


def test_a_run_that_says_nothing_is_not_told_with_the_last_ones_words(machine, tab):
    machine.pins(NEXT)
    machine.upgrades(refuses=CANNOT_BEGIN)
    page = tab()
    clicked(machine, page)
    assert CANNOT_BEGIN in row_of(page)["line"]
    machine.upgrades(waits=("begin",))
    page.ask("/api/upgrade", {"to": NEXT})
    os.kill(until(lambda: machine.ran()[1:])[0]["pid"], signal.SIGTERM)
    until(lambda: row_of(page)["state"] == "failed")
    assert row_of(page)["line"] == f"{NEXT} wasn't installed: the run was cut short. {NOW} is still in use."


def test_another_program_that_has_the_runs_number_is_not_the_run(machine, tab):
    """The system gives a number again, above all after a restart. The server
    that asks is another one than began the run. macOS says to the second when
    a process began."""
    machine.pins(NEXT)
    machine.upgrades(waits=("begin",))
    tab().ask("/api/upgrade", {"to": NEXT})
    run, = until(machine.ran)
    os.kill(run["pid"], signal.SIGTERM)
    note = machine.vault / ".erudition/upgrade-run.json"
    said = json.loads(note.read_text(encoding="utf-8"))
    assert said["pid"] == run["parent" if versions.WINDOWS and said["pid"] != run["pid"] else "pid"] and said["began"]
    time.sleep(1.1)
    with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as other:
        note.write_text(json.dumps({**said, "pid": other.pid}), encoding="utf-8")
        assert row_of(tab())["line"] == f"{NEXT} wasn't installed: the run was cut short. {NOW} is still in use."
        assert logline._pid_alive(other.pid)
        other.communicate(b"\n", timeout=30)


def test_what_a_terminal_did_later_counts_and_not_the_click_before(machine, tab):
    """The click's run refused; `erudition upgrade` then installed the
    version, and `--back` held it back."""
    machine.pins(NEXT)
    machine.says()
    machine.upgrades(refuses=CANNOT_BEGIN)
    page = tab()
    clicked(machine, page)
    assert row_of(page)["state"] == "failed"
    machine.says(result="back", was=NEXT, to=NOW, previous=NEXT, held=NEXT)
    assert row_of(page)["state"] == "held"


def test_a_click_that_refuses_after_an_older_run_was_tidied_up_says_its_own_reason(machine, tab):
    """Every run begins with writing that the one before was cut short."""
    machine.pins(NEXT)
    machine.says(result="installing", was=NOW, to=NEXT)
    machine.upgrades(refuses=CANNOT_BEGIN, waits=("begin",))
    page = tab()
    page.ask("/api/upgrade", {"to": NEXT})
    machine.says(result="failed", was=NOW, to=NEXT, check=None)
    machine.go("begin")
    until(lambda: row_of(page)["state"] != "installing")
    assert CANNOT_BEGIN in row_of(page)["line"]


def test_going_back_that_fails_is_said_for_a_day(machine):
    """No version waits to be installed, so it stands in Health alone."""
    machine.pins(NOW)
    machine.says(result="failed", was=NOW, to=OLD, previous=OLD, check="server")
    line = f"{OLD} isn't in use again: its MCP server doesn't answer. {NOW} is still in use."
    assert (machine.update()["line"], machine.update()["button"]) == (line, {**BACK, "label": "Try again"})
    assert (machine.update("acme")["line"], machine.update("acme")["button"]) == (line, None)
    assert [item for item in machine.page()["waiting"]["items"] if item["kind"] == "update"] == []
    yesterday = dt.datetime.now().astimezone() - dt.timedelta(hours=25)
    machine.says(result="failed", was=NOW, to=OLD, previous=OLD, check="server", at=yesterday.isoformat(timespec="seconds"))
    assert machine.update()["line"] == f"{NOW}, up to date."


@pytest.mark.parametrize("kept", ["[]", "{", '{"pid": "1", "began": null, "to": "0.23.0", "at": "2026-03-10T09:00:00+01:00", "before": null}', '{"pid": -1, "began": null, "to": "0.23.0", "at": "2026-03-10T09:00:00+01:00", "before": null}',
                                  '{"pid": 1, "began": null, "to": "<b>", "at": "2026-03-10T09:00:00+01:00", "before": null}',
                                  '{"pid": 1, "began": null, "to": "0.23.0", "at": "2026-03-10T09:00:00", "before": null}'])
def test_a_note_of_a_run_that_says_anything_else_counts_as_none(machine, kept):
    machine.pins(NEXT)
    ui_world.write(machine.vault, ".erudition/upgrade-run.json", kept)
    assert machine.update()["state"] == "ready"


@pytest.mark.parametrize("began", ["known", "not told"])
def test_a_run_from_hours_ago_got_stuck(machine, began):
    machine.pins(NEXT)
    at = dt.datetime.now().astimezone() - dt.timedelta(hours=2)
    ui_world.write(machine.vault, ".erudition/upgrade-run.json", json.dumps(
        {"pid": os.getpid(), "began": updates.process_began(os.getpid()) if began == "known" else None, "to": NEXT, "at": at.isoformat(), "before": None}))
    assert machine.update()["state"] == "failed"


# --- the document of an install's steps (v25/02) -----------------------------

NOTHING = {"state": "none", "to": None, "from": None, "back": False, "at": None, "steps": None, "again": False, "why": None, "left": [], "details": None}
AT = "2026-03-10T09:00:05+01:00"
"""When a run wrote `state.json`, to the second."""


def steps(plan: list[str], done: int | None, **seconds: float | None) -> list[dict]:
    """The first `done` of them are done, all without a number."""
    done = len(plan) if done is None else done
    took = {**update_world.SECONDS, **seconds}
    return [{"key": key, "done": at < done, "seconds": took[key] if at < done else None} for at, key in enumerate(plan)]


def told(machine: Machine, account: str = "personal", now: dt.datetime | None = None) -> dict:
    """The document of now. What Home's line says at the same moment is the
    same, whatever lies on the disk (eval 2)."""
    pin = Vault.of(ui_world.config()).pin.version
    said = updates.install(machine.vault, pin, account, changes.Sources(now=now))
    line = updates.row(machine.vault, pin, account == "personal", changes.Sources(now=now))
    if line["state"] in ("installing", "failed", "not back"):
        assert said["state"] == line["state"]
    else:
        assert said["state"] in ("done", "none")
    what = {"failed": "wasn't installed", "not back": "isn't in use again"}.get(said["state"])
    assert what is None or line["line"] == f"{said['to']} {what}: {said['why']}. {line['installed']} is still in use."
    assert [name for name in ("why", "details") if said[name] is not None] == (["why", "details"] if what else [])
    json.dumps(said, allow_nan=False)
    return said


def in_use(machine: Machine, version: str) -> None:
    machine.has(version)
    machine.uses(version)
    machine.pins(version)


def a_click_that_wrote_nothing_yet(machine: Machine) -> dict:
    return {"state": "installing", "to": NEXT, "from": NOW, "at": machine.clicked(NEXT), "steps": steps(update_world.INSTALL, 0)}


def a_click_that_goes_back_and_wrote_nothing_yet(machine: Machine) -> dict:
    machine.pins(NOW)
    before = machine.says()
    return {"state": "installing", "to": OLD, "from": NOW, "back": True, "at": machine.clicked(OLD, before), "steps": steps(update_world.BACK, 0)}


def a_click_at_work(machine: Machine) -> dict:
    machine.clicked(NEXT, before=machine.says())
    machine.stepped(machine.says(result="installing", was=NOW, to=NEXT, at=AT), done=2)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, 2)}


def a_click_that_tidies_up(machine: Machine) -> dict:
    """The new version is in use, and its page is there again."""
    machine.clicked(NEXT, before=machine.says())
    in_use(machine, NEXT)
    machine.stepped(machine.says(was=NOW, to=NEXT, previous=NOW, at=AT), done=6)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, 6)}


def a_click_by_a_version_that_writes_no_steps_after_its_switch(machine: Machine) -> dict:
    """0.26.x installs this one, whose server answers already."""
    at = machine.clicked(NEXT, before=machine.says())
    in_use(machine, NEXT)
    machine.says(result="installing", was=NOW, to=NEXT, at=AT)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": at}


def a_click_by_a_version_that_writes_no_steps_which_tidies_up(machine: Machine) -> dict:
    at = machine.clicked(NEXT, before=machine.says())
    in_use(machine, NEXT)
    machine.says(was=NOW, to=NEXT, previous=NOW, at=AT)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": at}


def a_second_try_that_wrote_nothing_yet(machine: Machine) -> dict:
    """The record is that of the first, for the same version."""
    failed = machine.says(result="failed", was=NOW, to=NEXT, check="server", at=AT)
    machine.stepped(failed, done=3)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": machine.clicked(NEXT, before=failed), "steps": steps(update_world.INSTALL, 0)}


def a_click_that_first_tidies_up_after_another(machine: Machine) -> dict:
    """It said in the same second that the run before was cut short, whose
    record is there until its own begins."""
    began = machine.says(result="installing", was=NOW, to=NEXT, at=AT)
    machine.stepped(began, done=3)
    machine.says(result="failed", was=NOW, to=NEXT, check=None, at=AT)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": machine.clicked(NEXT, before=began), "steps": steps(update_world.INSTALL, 0)}


def a_click_behind_a_terminals_run(machine: Machine) -> dict:
    """That one is for another version, and has the lock."""
    at = machine.clicked(NEXT, before=machine.says())
    machine.stepped(machine.says(result="installing", was=NOW, to=LATER, at=AT), done=4)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": at, "steps": steps(update_world.INSTALL, 0)}


def a_click_whose_record_is_cut_off(machine: Machine) -> dict:
    at = machine.clicked(NEXT, before=machine.says())
    machine.stepped(machine.says(result="installing", was=NOW, to=NEXT, at=AT), done=2)
    record = machine.home / "steps.json"
    record.write_bytes(record.read_bytes()[:90])
    return {"state": "installing", "to": NEXT, "from": NOW, "at": at, "steps": steps(update_world.INSTALL, 0)}


def a_second_time_without_uvs_cache(machine: Machine) -> dict:
    machine.clicked(NEXT)
    machine.stepped(machine.says(result="installing", was=NOW, to=NEXT, at=AT), done=2, again=True)
    return {"state": "installing", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, 2), "again": True}


def one_that_failed(machine: Machine) -> dict:
    machine.stepped(machine.says(result="failed", was=NOW, to=NEXT, check="server", at=AT), done=3)
    return {"state": "failed", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, 3), "why": "its MCP server doesn't answer"}


def one_that_failed_and_left_no_record(machine: Machine) -> dict:
    """An older one lies there."""
    machine.stepped(versions.State("failed", NOW, NEXT, "server", at="2026-03-09T21:00:00+01:00"), done=3)
    machine.says(result="failed", was=NOW, to=NEXT, check="files", at=AT)
    return {"state": "failed", "to": NEXT, "from": NOW, "why": "its files aren't what was judged"}


def one_that_failed_in_the_second_of_another(machine: Machine) -> dict:
    """Two runs that share the moment to the second, and the second couldn't
    write its record: the first was for another version."""
    machine.stepped(versions.State("failed", NOW, LATER, "server", at=AT), done=3)
    machine.says(result="failed", was=NOW, to=NEXT, check="published", at=AT)
    return {"state": "failed", "to": NEXT, "from": NOW, "why": "PyPI didn't prove who published it"}


def one_that_was_killed(machine: Machine) -> dict:
    machine.stepped(machine.says(result="installing", was=NOW, to=NEXT, at=AT), done=1)
    return {"state": "failed", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, 1), "why": "the run was cut short"}


def a_click_that_refused_after_one_that_failed(machine: Machine) -> dict:
    """The steps are those of the first try, and this one has none."""
    failed = machine.says(result="failed", was=NOW, to=NEXT, check="server", at=AT)
    machine.stepped(failed, done=3)
    ui_world.write(machine.vault, ".erudition/upgrade.log", f"❌ upgrade: {CANNOT_BEGIN}\n")
    return {"state": "failed", "to": NEXT, "from": NOW, "at": machine.clicked(NEXT, before=failed, goes_on=False), "why": CANNOT_BEGIN}


def one_that_isnt_back(machine: Machine) -> dict:
    machine.pins(NOW)
    machine.stepped(machine.says(result="failed", was=NOW, to=OLD, previous=OLD, check="doctor", at=dt.datetime.now().astimezone().isoformat(timespec="seconds")), done=0)
    return {"state": "not back", "to": OLD, "from": NOW, "back": True, "at": BEGAN, "steps": steps(update_world.BACK, 0),
            "why": "its doctor fails what the version before didn't"}


def one_that_wasnt_back_yesterday(machine: Machine) -> dict:
    one_that_isnt_back(machine)
    yesterday = (dt.datetime.now().astimezone() - dt.timedelta(hours=25)).isoformat(timespec="seconds")
    machine.stepped(machine.says(result="failed", was=NOW, to=OLD, previous=OLD, check="doctor", at=yesterday), done=0)
    return {}


def one_that_worked(machine: Machine) -> dict:
    in_use(machine, NEXT)
    machine.stepped(machine.says(was=NOW, to=NEXT, previous=NOW, at=AT))
    return {"state": "done", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, None)}


def one_that_worked_and_didnt_write_its_last_step(machine: Machine) -> dict:
    one_that_worked(machine)
    state = machine.versions.state()
    assert state is not None
    machine.stepped(state, done=6)
    return {"state": "done", "to": NEXT, "from": NOW, "at": BEGAN, "steps": steps(update_world.INSTALL, None, tidied=None)}


def one_that_was_killed_after_the_switch(machine: Machine) -> dict:
    in_use(machine, NEXT)
    machine.stepped(machine.says(result="installing", was=NOW, to=NEXT, at=AT), done=5)
    done = steps(update_world.INSTALL, 5)
    return {"state": "done", "to": NEXT, "from": NOW, "at": BEGAN, "steps": [*done[:-1], {"key": "tidied", "done": True, "seconds": None}]}


def one_that_went_back(machine: Machine) -> dict:
    """The version that it left is pinned still."""
    machine.has(NEXT)
    machine.pins(NEXT)
    machine.stepped(machine.says(result="back", was=NEXT, to=NOW, previous=NEXT, held=NEXT, at=AT))
    return {"state": "done", "to": NOW, "from": NEXT, "back": True, "at": BEGAN, "steps": steps(update_world.BACK, None)}


def one_that_worked_while_another_is_pinned(machine: Machine) -> dict:
    said = one_that_worked(machine)
    machine.pins(LATER)
    return said


def one_whose_version_is_no_longer_in_use(machine: Machine) -> dict:
    """Somebody changed `current` by hand."""
    one_that_worked(machine)
    machine.uses(NOW)
    return {}


def one_of_a_version_that_writes_no_steps(machine: Machine) -> dict:
    """An older record lies there, of the same version."""
    in_use(machine, NEXT)
    machine.says(was=NOW, to=NEXT, previous=NOW, at=AT)
    machine.stepped(versions.State("installed", NOW, NEXT, at="2026-03-09T21:00:00+01:00"))
    return {}


def one_that_failed_before_another_was_pinned(machine: Machine) -> dict:
    one_that_failed(machine)
    machine.pins(LATER)
    return {}


def one_that_didnt_make_the_version_in_use_anew(machine: Machine) -> dict:
    """It stays in use, and Home says that it is: nothing was installed."""
    machine.pins(NOW)
    machine.stepped(machine.says(result="failed", was=NOW, to=NOW, check="install", at=AT), done=2)
    return {}


def one_by_a_version_that_knows_more(machine: Machine) -> dict:
    said = one_that_failed(machine)
    state = machine.versions.state()
    assert state is not None
    plan = ["published", "scanned", "fetched", "installed", "checked", "in use", "page", "tidied", "told"]
    machine.stepped(state, plan=plan, done=[{"key": key, "seconds": update_world.SECONDS.get(key, 9)} for key in plan[:4]], by="0.99.0")
    return said


def nothing_at_all(machine: Machine) -> dict:
    return {}


ON_THE_DISK = {build.__name__.replace("_", " "): build for build in (
    a_click_that_wrote_nothing_yet, a_click_that_goes_back_and_wrote_nothing_yet, a_click_at_work, a_click_that_tidies_up,
    a_click_by_a_version_that_writes_no_steps_after_its_switch, a_click_by_a_version_that_writes_no_steps_which_tidies_up,
    a_second_try_that_wrote_nothing_yet, a_click_that_first_tidies_up_after_another, a_click_behind_a_terminals_run, a_click_whose_record_is_cut_off,
    a_second_time_without_uvs_cache, one_that_failed, one_that_failed_and_left_no_record, one_that_failed_in_the_second_of_another, one_that_was_killed,
    a_click_that_refused_after_one_that_failed, one_that_isnt_back, one_that_wasnt_back_yesterday, one_that_worked,
    one_that_worked_and_didnt_write_its_last_step, one_that_was_killed_after_the_switch, one_that_went_back, one_that_worked_while_another_is_pinned,
    one_whose_version_is_no_longer_in_use, one_of_a_version_that_writes_no_steps, one_that_failed_before_another_was_pinned, one_that_didnt_make_the_version_in_use_anew,
    one_by_a_version_that_knows_more, nothing_at_all)}


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("row", ON_THE_DISK)
def test_the_document_says_what_the_last_install_did(machine, row, account):
    """What lies on the disk against the document (eval 1). A refusal's own
    words are the personal account's."""
    machine.pins(NEXT)
    expected = {**NOTHING, **ON_THE_DISK[row](machine)}
    if expected["why"] == CANNOT_BEGIN and account == "acme":
        expected["why"] = "it couldn't begin"
    said = told(machine, account)
    assert {**said, "details": None, "left": []} == expected


@pytest.mark.parametrize("record", ["there", "not there"])
def test_a_run_in_a_terminal_is_told_as_long_as_it_has_the_lock(machine, record):
    """It leaves no note of a click. Without a record nobody knows its steps:
    it can be of another version than this server."""
    machine.pins(NEXT)
    began = machine.says(result="installing", was=NOW, to=NEXT, at=AT)
    if record == "there":
        machine.stepped(began, done=2)
    with machine.versions.locked():
        said = told(machine)
    has = record == "there"
    assert said == {**NOTHING, "state": "installing", "to": NEXT, "from": NOW, "at": BEGAN if has else AT.replace("+", ".000+"), "steps": steps(update_world.INSTALL, 2) if has else None}


def test_a_terminal_that_begins_after_a_killed_run_and_a_click_that_refused_has_told_nothing(machine):
    """It has the lock, and `state.json` and the record are the killed run's."""
    machine.pins(NEXT)
    killed = machine.says(result="installing", was=NOW, to=NEXT, at=AT)
    machine.stepped(killed, done=3)
    machine.clicked(NEXT, before=killed, goes_on=False)
    with machine.versions.locked():
        assert told(machine) == {**NOTHING, "state": "installing", "to": NEXT, "from": NOW}


HOOKS = ui_world.check("hooks", "warn", "settings.json lacks thread-filter (erudition bootstrap --scope acme adds it)")
GUARD = ui_world.check("powershell_guard", "warn", "settings.json lacks git-guard on PowerShell", "erudition bootstrap")
NOTES = ui_world.check("notes", "fail", "missing Projects")
BOOTSTRAP = {"command": "erudition bootstrap", "line": f"erudition bootstrap, since {NEXT}'s doctor asks for it (PowerShell guard)"}
FOR_ACME = [{"command": "erudition bootstrap --scope acme", "line": f"erudition bootstrap --scope acme, since {NEXT}'s doctor asks for it (hooks)"},
            {"command": "erudition doctor --scope acme", "line": "see erudition doctor --scope acme, which fails notes"}]


def to_ask(scope: str) -> list[dict]:
    return [{"command": f"erudition doctor{scope}", "line": f"erudition doctor{scope}, which says whether {NEXT} needs erudition bootstrap there"}]


@pytest.mark.parametrize("personal, acme, by, left", [
    ([], [], NEXT, {}),
    ([GUARD], [], NEXT, {"personal": [BOOTSTRAP]}),
    ([GUARD], [HOOKS, NOTES, ui_world.check("version", "fail", "another is pinned", "erudition bootstrap")], NEXT, {"personal": [BOOTSTRAP], "acme": FOR_ACME}),
    ([GUARD], [HOOKS], NOW, {"personal": to_ask(""), "acme": to_ask(" --scope acme")}),
], ids=["nothing", "in one account", "in both", "nobody has looked"])
def test_what_is_left_to_do_is_told_for_each_account_and_to_each_its_own(machine, tmp_path, personal, acme, by, left):
    (tmp_path / "home/.claude-acme").mkdir()
    one_that_worked(machine)
    for account, checks in (("personal", personal), ("acme", acme)):
        ui_world.doctor_result(machine.vault, checks, account=account, by=by)
    assert told(machine)["left"] == [{"account": name, "to_do": to_do} for name, to_do in left.items()]
    assert told(machine, "acme")["left"] == [{"account": "acme", "to_do": to_do} for name, to_do in left.items() if name == "acme"]


def test_only_an_install_that_worked_leaves_something_to_do(machine):
    machine.pins(NEXT)
    ui_world.doctor_result(machine.vault, [GUARD], by=NOW)
    for build in (one_that_failed, a_click_at_work, nothing_at_all):
        build(machine)
        assert told(machine)["left"] == []


MORE_OF_IT = "What the command said is in .erudition/upgrade.log, and can name folders and accounts."
SYSTEM = f"System: {platform.platform()}, Python {platform.python_version()}"


def test_what_is_copied_of_a_failure_says_all_but_where_things_lie(machine):
    """To hand on, also in public: no folder and nothing of a log."""
    machine.pins(NEXT)
    one_that_failed(machine)
    assert told(machine, "acme")["details"] == f"""\
Erudition {NEXT} wasn't installed: its MCP server doesn't answer. {NOW} is still in use.
Before: {NOW}
Began: 2026-03-10 08:59:58 +01:00
{SYSTEM}

published: 0.4 s
fetched: 1.1 s
installed: 2.3 s
checked: failed
in use: not begun
page: not begun
tidied: not begun
"""


def test_what_is_copied_says_as_much_as_is_known(machine):
    machine.pins(NEXT)
    one_that_failed_and_left_no_record(machine)
    line = f"Erudition {NEXT} wasn't installed: its files aren't what was judged. {NOW} is still in use."
    assert told(machine)["details"] == f"{line}\nBefore: {NOW}\n{SYSTEM}\n"
    state = machine.versions.state()
    assert state is not None
    machine.stepped(state, done=2, again=True)
    assert told(machine)["details"].splitlines()[5:9] == ["published: 0.4 s", "fetched: 1.1 s", "installed, once more without uv's cache: failed", "checked: not begun"]


def test_what_is_copied_leaves_out_what_a_refusal_said(machine):
    """Its words can name a folder and another account. The owner reads them
    on the page, and is told in the copy where they are."""
    machine.pins(NEXT)
    where = f"nothing can be written in {machine.home}"
    machine.clicked(NEXT, goes_on=False)
    ui_world.write(machine.vault, ".erudition/upgrade.log", f"a line of the log\n❌ upgrade: {where}\n")
    mine, theirs = told(machine), told(machine, "acme")
    bare = f"Erudition {NEXT} wasn't installed: it couldn't begin. {NOW} is still in use.\n"
    assert mine["why"] == where and theirs["why"] == "it couldn't begin"
    assert mine["details"].startswith(f"{bare}{MORE_OF_IT}\n") and theirs["details"].startswith(f"{bare}Before: ")
    assert str(machine.home) not in json.dumps([mine["details"], theirs]) and "a line of the log" not in json.dumps([mine, theirs])


def test_what_is_copied_leaves_out_what_a_check_found(machine):
    machine.pins(NEXT)
    found = "doctor --scope acme: hooks: /home/someone/.claude-acme/settings.json lacks git-guard"
    words = versions.WORDS["doctor"]
    machine.clicked(NEXT, goes_on=False)
    machine.says(result="failed", was=NOW, to=NEXT, check="doctor")
    ui_world.write(machine.vault, ".erudition/upgrade.log", f"❌ upgrade: {NEXT} wasn't installed: {words} ({found}); {NOW} is still in use\n")
    mine = told(machine)
    assert mine["why"] == f"{words} ({found})"
    assert mine["details"].startswith(f"Erudition {NEXT} wasn't installed: {words}. {NOW} is still in use.\n{MORE_OF_IT}\n")
    assert "acme" not in mine["details"] and "/" not in mine["details"].replace(MORE_OF_IT, "").replace(SYSTEM, "")


def test_an_erudition_that_the_page_cannot_update_has_no_install_to_show(machine, monkeypatch):
    one_that_worked(machine)
    monkeypatch.setattr(sys, "prefix", str(machine.home / "a checkout"))
    assert told(machine) == NOTHING


def installed(tab: Page) -> dict:
    status, said = tab.ask("/api/install")
    assert status == 200, said
    return said


def done(said: dict) -> list[str]:
    return [step["key"] for step in said["steps"] if step["done"]]


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_click_is_followed_from_step_to_step(machine, tab, account):
    """By the page that began it and by a server that began in the middle of
    it, as the old one is gone once the new version's page starts."""
    machine.pins(NEXT)
    machine.says()
    machine.upgrades(waits=("begin", "install", "page"))
    page = tab(account)
    assert installed(page) == NOTHING
    assert page.ask("/api/upgrade", {"to": NEXT})[0] == 200
    said = installed(page)
    assert {**said, "at": None} == {**NOTHING, "state": "installing", "to": NEXT, "from": NOW, "steps": steps(update_world.INSTALL, 0)}
    machine.go("begin")
    until(lambda: done(installed(page)) == ["published", "fetched"])
    machine.go("install")
    until(lambda: done(installed(page)) == ["published", "fetched", "installed", "checked", "in use"])
    assert installed(tab(account)) == installed(page) and installed(page)["state"] == "installing"
    machine.go("page")
    until(lambda: installed(page)["state"] == "done")
    until(lambda: all(step["seconds"] is not None for step in installed(page)["steps"]))
    assert done(installed(page)) == update_world.INSTALL and installed(page) == installed(tab(account))


def test_an_account_that_left_during_an_install_hears_no_more_of_it(machine, tab):
    machine.pins(NEXT)
    machine.upgrades(waits=("begin",))
    page, own = tab("acme"), tab()
    assert page.ask("/api/upgrade", {"to": NEXT})[0] == 200
    assert installed(page)["state"] == "installing"
    approved_without_acme(machine.vault)
    status, said = page.ask("/api/install")
    assert (status, said["reason"]) == (403, "access") and NEXT not in json.dumps(said)
    assert installed(own)["state"] == "installing"
    machine.go("begin")
    until(lambda: installed(own)["state"] == "done")


# --- doctor keeps out of an install (v25/02) --------------------------------


def runs_of_doctor(page: Page, log: Path) -> Callable[[], list[str]]:
    """Has the page's doctor note each run, and end once no file `held` lies
    beside the `log`; what was noted."""
    code = (f"import os, sys, time\nopen({str(log)!r}, 'a', encoding='utf-8').write(' '.join(sys.argv[1:]) + chr(10))\n"
            f"while os.path.exists({str(log.with_name('held'))!r}): time.sleep(0.02)\nprint('{{}}')")
    page.server.doctor.command = (sys.executable, "-c", code)
    return lambda: log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@pytest.mark.parametrize("by", ["a click", "a terminal"])
def test_the_page_begins_no_doctor_while_an_install_goes_on(machine, tab, tmp_path, by):
    """Its results are old, so it would: the install has the new version look
    at the same machine meanwhile, and this one would write over that. Once it
    is over the next question begins one, which is held until it was seen."""
    machine.pins(NEXT)
    page, held = tab(), tmp_path / "held"
    runs = runs_of_doctor(page, tmp_path / "doctor.txt")
    if by == "a click":
        machine.upgrades(waits=("begin",), check="server")
        assert page.ask("/api/upgrade", {"to": NEXT})[0] == 200
        until(machine.ran)
        installs: contextlib.AbstractContextManager = contextlib.nullcontext()
    else:
        installs = machine.versions.locked()
    with installs:
        for path, body in (("/api/home", None), ("/api/refresh", {}), ("/api/home?poll=1", None)):
            assert page.ask(path, body)[1]["doctor_running"] is False
        time.sleep(0.5)
        assert runs() == []
        held.touch()
    if by == "a click":
        machine.go("begin")
        until(lambda: row_of(page)["state"] != "installing")
    assert page.ask("/api/refresh", {})[1]["doctor_running"] is True
    until(runs)
    held.unlink()


def test_a_round_of_doctors_ends_where_an_install_begins(machine, tab, tmp_path):
    """One run is left to its end, which finds the newer result
    (tests/test_doctor.py), and the next account's isn't begun."""
    (tmp_path / "home/.claude-acme").mkdir()
    page, held = tab(), tmp_path / "held"
    runs = runs_of_doctor(page, tmp_path / "doctor.txt")
    held.touch()
    page.ask("/api/refresh", {})
    until(runs)
    with machine.versions.locked():
        held.unlink()
        until(lambda: not page.server.doctor.running)
        assert len(runs()) == 1
    page.ask("/api/refresh", {})
    until(lambda: not page.server.doctor.running)
    assert [run.partition("--scope ")[2] for run in runs()] == ["", "", "acme"]


# --- the real command's account check ---------------------------------------


@pytest.mark.parametrize("env", ["as it is", "of the shell"])
def test_a_server_that_a_work_account_started_gets_past_the_commands_account_check(machine, tab, tmp_path, monkeypatch, env):
    """The real `erudition upgrade`, which looks for uv next and finds none on
    this PATH, so that it asks nobody and changes nothing. With the shell's
    own environment it says that it is the personal account's."""
    machine.pins(NEXT)
    page = tab("acme")
    nothing = tmp_path / "nothing"
    nothing.mkdir()
    monkeypatch.setenv("PATH", str(nothing))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home/.claude-acme"))
    monkeypatch.setattr(launch, "_this_install", lambda: [sys.executable, "-P", "-m", "erudition"])
    if env == "of the shell":
        monkeypatch.setattr(ui, "_personal_env", lambda: dict(os.environ))
    clicked(machine, page)
    said = (machine.vault / ".erudition/upgrade.log").read_text(encoding="utf-8")
    assert said.startswith("❌ upgrade: uv ") if env == "as it is" else "only the personal account can run" in said
    assert machine.versions.state() is None and machine.versions.names() == [OLD, NOW]


# --- the daily look at PyPI (eval 3) ----------------------------------------

PACKAGE = "/pypi/erudition-mcp/json"


@pytest.fixture
def pypi(monkeypatch):
    """Stands in for PyPI: its answer about the package names LATER the newest."""
    stand_in = StandIn()
    stand_in.answers[PACKAGE] = {"info": {"name": "erudition-mcp", "version": LATER}, "releases": {}}
    monkeypatch.setattr(pins, "PYPI", stand_in.url)
    monkeypatch.setenv("no_proxy", "*")
    yield stand_in
    stand_in.close()


def asks(*pages: Page, times: int = 5) -> None:
    """What an open tab asks once a second."""
    for _ in range(times):
        for page in pages:
            assert page.ask("/api/changes", {"page": "tab-1", "thread": None, "have": {"home": ""}})[0] == 200


def latest(machine: Machine) -> dict:
    """Nothing while the server puts another in its place, which Windows
    refuses to read."""
    return read_json(machine.vault / ".erudition/latest.json")


def test_pypi_is_asked_once_a_day_however_many_tabs_and_servers_there_are(machine, tab, pypi):
    machine.pins(NOW)
    pages = [tab(version_look=0) for _ in range(2)] + [tab("acme", version_look=0)]
    assert pypi.asked == []
    asks(*pages)
    until(lambda: latest(machine).get("version"))
    asks(*pages)
    time.sleep(0.2)
    assert [(path, sorted(headers.items())) for path, headers in pypi.asked] == [
        (PACKAGE, [("Accept-Encoding", "identity"), ("Connection", "close"), ("Host", pypi.url.removeprefix("http://")), ("User-Agent", "erudition-mcp")])]
    assert row_of(pages[0])["line"] == row_of(pages[2])["line"] == f"{LATER} is out, not pinned yet."


def test_two_servers_that_look_at_the_same_moment_ask_once(machine, tab, pypi):
    """Both find that a look is due, and one has to wait for the other's note."""
    machine.pins(NOW)
    path = machine.vault / ".erudition/latest.json.lock"
    with logline.file_lock(path):
        asks(tab(version_look=0), times=1)
        asks(tab(version_look=0), times=1)
        until(lambda: sum(thread.name == "newest version" for thread in threading.enumerate()) == 2)
    until(lambda: not any(thread.name == "newest version" for thread in threading.enumerate()))
    assert len(pypi.asked) == 1 and latest(machine)["version"] == LATER


@pytest.mark.parametrize("name", ["latest.json", "ui-settings.json"])
@pytest.mark.parametrize("reads", [2, float("inf")])
def test_what_another_program_holds_is_never_taken_for_a_look_that_is_due(machine, tab, pypi, held, name, reads):
    """Windows holds a file for the moment in which another takes its place.
    While this server waited, another one looked, or an account switched the
    look off."""
    machine.pins(NOW)
    with logline.file_lock(machine.vault / ".erudition/latest.json.lock"):
        asks(tab(version_look=0), times=1)
        until(lambda: any(thread.name == "newest version" for thread in threading.enumerate()))
        if name == "latest.json":
            machine.looked(LATER, hours_ago=0)
        else:
            threadpage.save_settings(machine.vault, "personal", {"new_versions": "off"})
        held.add(name, reads)
    until(lambda: not any(thread.name == "newest version" for thread in threading.enumerate()))
    assert pypi.asked == []


@pytest.mark.parametrize("looked, tried, asked", [(23, 23, False), (25, 25, True), (72, 0.5, False), (72, 1.5, True), (-3, -3, True), (None, 0.5, False)])
def test_a_look_is_due_a_day_after_the_last_and_an_hour_after_one_that_failed(machine, tab, pypi, looked, tried, asked):
    """Hours ago; a time ahead is from before the clock was set back."""
    at = {name: hours and (dt.datetime.now().astimezone() - dt.timedelta(hours=hours)).isoformat() for name, hours in (("looked_at", looked), ("tried_at", tried))}
    ui_world.write(machine.vault, ".erudition/latest.json", json.dumps({"version": NOW, "failed": looked != tried, **at}))
    asks(tab(version_look=0))
    if asked:
        until(lambda: latest(machine).get("version") == LATER)
    time.sleep(0.2)
    assert len(pypi.asked) == asked


@pytest.mark.parametrize("off", ["personal", "acme"])
def test_no_account_that_has_it_off_leaves_the_server_looking(machine, tab, pypi, off):
    """What an earlier look found isn't said then either."""
    machine.pins(NOW)
    machine.looked(LATER, hours_ago=30)
    page, acme = tab(version_look=0), tab("acme", version_look=0)
    assert {"personal": page, "acme": acme}[off].ask("/api/settings", {"new_versions": "off"})[0] == 200
    asks(page, acme)
    time.sleep(0.2)
    assert pypi.asked == [] and row_of(page)["line"] == row_of(acme)["line"] == f"{NOW}, up to date."


def test_an_account_that_left_keeps_nothing_off(machine, tab, pypi):
    threadpage.save_settings(machine.vault, "acme", {"new_versions": "off"})
    approved_without_acme(machine.vault)
    asks(tab(version_look=0))
    until(lambda: latest(machine).get("version") == LATER)


def test_an_erudition_that_the_page_cannot_update_asks_nobody(machine, tab, pypi, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(machine.home / "a checkout"))
    asks(tab(version_look=0))
    time.sleep(0.2)
    assert pypi.asked == [] and latest(machine) == {}


STRANGE = {
    "no JSON": b"<!DOCTYPE html>", "a list": [LATER], "no version": {"info": {"name": "erudition-mcp"}},
    "a version of another package": {"info": {"name": "another", "version": LATER}},
    "no plain version": {"info": {"name": "erudition-mcp", "version": "0.24.0rc1"}},
    "nothing": (404, "text/html", b"Not Found"), "a server that is down": (503, "text/html", b"Down"),
    "no answer in time": lambda handler: time.sleep(2.5),
}


@pytest.mark.parametrize("answer", STRANGE)
def test_a_look_that_fails_is_said_in_health_alone(machine, tab, pypi, monkeypatch, answer):
    """What was found before still counts."""
    pypi.answers[PACKAGE] = STRANGE[answer]
    monkeypatch.setattr(pins, "WAIT_SECONDS", 2)
    machine.pins(NOW)
    machine.looked(LATER, hours_ago=50)
    before, page = latest(machine)["looked_at"], tab(version_look=0)
    asks(page, times=1)
    until(lambda: latest(machine).get("failed"))
    row = row_of(page)
    assert (row["line"], row["looked"]) == (f"{LATER} is out, not pinned yet.", {"at": before})
    assert [item for item in page.ask("/api/home?poll=1")[1]["waiting"]["items"] if item["kind"] == "update"] == []


def test_no_answer_of_the_page_waits_for_pypi(machine, tab, pypi, monkeypatch):
    """PyPI is silent until the page has answered."""
    answered = threading.Event()
    pypi.answers[PACKAGE] = lambda handler: answered.wait(20)
    monkeypatch.setattr(pins, "WAIT_SECONDS", 15)
    machine.pins(NOW)
    machine.looked(LATER, hours_ago=50)
    asks(tab(version_look=0), times=1)
    is_silent = not latest(machine).get("failed")
    answered.set()
    until(lambda: latest(machine).get("failed"))
    assert is_silent


def test_a_first_look_that_fails_has_no_time_to_give(machine, tab, pypi):
    pypi.answers.clear()
    page = tab(version_look=0)
    asks(page)
    until(lambda: latest(machine).get("failed"))
    assert row_of(page)["looked"] == {"at": None}


@pytest.mark.parametrize("kept", ["", "[]", '{"version": "<b>", "looked_at": "yesterday", "tried_at": 3, "failed": "no"}', '{"looked_at": "2026-03-10T09:00:00"}'])
def test_a_note_of_the_look_that_says_anything_else_counts_as_none(machine, tab, pypi, kept):
    machine.pins(NOW)
    ui_world.write(machine.vault, ".erudition/latest.json", kept)
    page = tab(version_look=0)
    assert (row_of(page)["state"], row_of(page)["looked"]) == ("level", None)
    asks(page)
    until(lambda: latest(machine).get("version") == LATER)


# --- the row is old when what it is made from is (tests/test_changes.py) ----


@pytest.fixture
def refused(machine) -> Machine:
    """A click's run refused: every file that tells of an upgrade is there."""
    machine.pins(NEXT)
    said = machine.says()
    machine.looked(LATER, hours_ago=30, failed=True)
    ui_world.write(machine.vault, ".erudition/upgrade.log", "❌ upgrade: PyPI unreachable (timed out)\n")
    note = {"pid": 2**31 - 1, "began": None, "to": NEXT, "at": ui_world.NOW.isoformat(), "before": said.text()}
    ui_world.write(machine.vault, ".erudition/upgrade-run.json", json.dumps(note))
    return machine


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_every_file_the_row_is_built_from_makes_home_old(refused, account):
    page = Tab(account)
    try:
        assert "wasn't installed" in row_of(page)["line"]
        page.server.documents.built = 0
        page.server.documents._slots.clear()
        assert unnamed(page, "home", refused.vault) == []
    finally:
        page.close()


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("build", [a_click_at_work, one_that_failed, a_click_that_refused_after_one_that_failed])
def test_every_file_the_document_is_built_from_makes_it_old(machine, build, account):
    """One of an install that worked is looked at in tests/test_changes.py."""
    machine.pins(NEXT)
    build(machine)
    page = Tab(account)
    try:
        assert unnamed(page, "install", machine.vault) == []
    finally:
        page.close()


def test_a_run_that_never_ends_is_no_longer_said_after_an_hour(machine, monkeypatch):
    """By the clock alone: no file changes, and the tab is told."""
    machine.pins(NEXT)
    clock, page = Clock(monkeypatch), Tab()
    try:
        note = {"pid": os.getpid(), "began": updates.process_began(os.getpid()), "to": NEXT, "at": changes._now().isoformat(), "before": None}
        ui_world.write(machine.vault, ".erudition/upgrade-run.json", json.dumps(note))
        page.tags("home", "install")
        ui_world.let_the_clock_tick()
        first = page.tags("home", "install")
        clock.passes(minutes=50)
        assert (page.tags("home", "install"), row_of(page)["state"], installed(page)["state"]) == (first, "installing", "installing")
        clock.passes(minutes=11)
        then = page.tags("home", "install")
        assert not then.items() & first.items() and row_of(page)["state"] == installed(page)["state"] == "failed"
    finally:
        page.close()


def test_going_back_that_failed_leaves_the_row_by_the_clock(machine, monkeypatch):
    machine.pins(NOW)
    clock, page = Clock(monkeypatch), Tab()
    try:
        machine.says(result="failed", was=NOW, to=OLD, previous=OLD, check="server", at=changes._now().isoformat(timespec="seconds"))
        assert row_of(page)["state"] == installed(page)["state"] == "not back"
        clock.passes(hours=25)
        assert (row_of(page)["state"], installed(page)["state"]) == ("level", "none")
    finally:
        page.close()
