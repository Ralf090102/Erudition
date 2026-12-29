"""A session start in a T3 Code thread, run as Claude Code runs it: the hook
as a process, a real page server, and a toy `t3` that says who started the
thread. What the model does with the text it is given isn't shown here."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, threadpage, ui
from erudition.manifest import DEFAULT_MANIFEST_PATH
from page_world import BAKERY, GARDEN
from test_ui_server import Ui, keeps_a_port_of_its_own

LINK = re.compile(r"http://127\.0\.0\.1:(\d+)/#login=([\w-]+)")
OPEN, ASK, REOPEN = "Open it once, before you answer", "If the user asks you to open Erudition", "Call the T3 Code tool `preview_status` once"
HOOKS = {"personal": ["session-start"], "repo": ["repo-start"], "acme": ["session-start", "--scope", "acme"]}
TOY = """\
import json, os, sys, time
made = json.loads(os.environ["TOY_T3"])
if made == "slow":
    time.sleep(30)
if made is None:
    sys.exit("Thread not found.")
print(json.dumps({"thread": {"threadId": sys.argv[3], "projectId": "p", "providerInstanceId": "i", **made}}))
"""
PATIENT = "from erudition import threadpage\nthreadpage.at_start.__defaults__ = (40.0,)\n"
"""For a test of what a hook says: on a machine busy with other tests, the
page's server can take longer to start than `OPEN_SECONDS`. The tests of that
limit run without this."""
NO_SERVER = "from erudition import launch\nlaunch.launch_server = lambda vault: None\n"
SLACK = 10.0
"""What a loaded machine may add to a hook's run beyond the step under test:
starting Python, importing, the session's other lines. It stays below the
gap to the next wait the page step could fall back on (`Limits.link_wait`),
so a step that loses its own limit still fails."""
WITHIN = threadpage.OPEN_SECONDS + SLACK
HANG = 120
CLI = "import sys\nfrom erudition import cli\nsys.exit(cli.main(sys.argv[1:]))\n"


class Thread:
    """A thread and the sessions that start in it."""

    def __init__(self, tmp: Path, vault: Path):
        self.tmp, self.vault, self.home = tmp, vault, tmp / "home"
        self.env = {**os.environ, "T3CODE_THREAD_ID": "t-1", "TOY_T3": json.dumps({"createdBy": "user", "parentThreadId": None}),
                    "PYTHONIOENCODING": "utf-8"}
        script = tmp / "t3.py"
        script.write_text(TOY, encoding="utf-8")
        command = tmp / ("t3.cmd" if sys.platform == "win32" else "t3")
        command.write_text(f'@"{sys.executable}" "{script}" %*\n' if sys.platform == "win32" else
                           f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        command.chmod(0o755)
        self.env["T3CODE_CLI_PATH"] = str(command)
        self.errors = ""

    def run(self, *argv: str, stdin: str = "", before: str = "", **env: str | None) -> str:
        given = {name: value for name, value in {**self.env, **env}.items() if value is not None}
        done = subprocess.run([sys.executable, "-P", "-c", before + CLI, *argv], input=stdin, capture_output=True, text=True,
                              encoding="utf-8", env=given, timeout=60, cwd=self.tmp)
        assert done.returncode == 0, done.stderr + done.stdout
        self.errors += done.stderr
        return done.stdout

    def start(self, who: str = "acme", source: str = "startup", session: str = "", before: str = PATIENT, **env: str | None) -> str:
        folder = ".claude-acme" if who == "acme" else ".claude"
        session = session or (BAKERY if who == "acme" else GARDEN)
        cwd = self.vault if who == "personal" else self.tmp / "code/Shop-Site"
        if who == "acme":
            env = {"CLAUDE_CONFIG_DIR": str(self.home / folder), **env}
        if who == "personal":
            env = {"CLAUDE_PROJECT_DIR": str(self.vault), **env}
        stdin = json.dumps({"session_id": session, "source": source, "cwd": str(cwd), "hook_event_name": "SessionStart",
                            "transcript_path": str(self.home / folder / "projects/-code" / f"{session}.jsonl")})
        out = self.run("hook", *HOOKS[who], stdin=stdin, before=before, **env)
        said = json.loads(out) if out.strip() else {}
        return said.get("hookSpecificOutput", {}).get("additionalContext", "")

    def opened(self, text: str) -> Ui:
        """What the browser does with the link in `text`."""
        found = LINK.search(text)
        assert found, text
        page = Ui.__new__(Ui)
        page.port, page.key, page.link = int(found[1]), "", found[0]
        status, answer, _ = page.use_link()
        assert status == 200, answer
        page.key = json.loads(answer)["key"]
        page.thread = json.loads(answer)["thread"]
        return page

    def state(self) -> dict:
        path = self.vault / ".erudition/ui.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def stop(self) -> None:
        if state := self.state():
            ui._ask(state, "stop", 5, {})
            for _ in range(200):
                if not (self.vault / ".erudition/ui.json").exists():
                    break
                time.sleep(0.05)

    def end(self) -> None:
        """Leaves no server behind. Of two that hooks launched at once, the
        second waits for the first, and would run on for hours after it: it
        finds a file where the vault was, and gives up. One that begins just
        then makes the vault's folder again before the file is there, and that
        folder goes the same way. Windows moves no folder that a process is
        in, so there this goes on until the last one ended."""
        until, was, moved = time.monotonic() + 30, self.vault, list[Path]()
        while True:
            self.vault = was
            self.stop()
            try:
                moved.append(was.rename(self.tmp / f"vault-of-before-{len(moved)}"))
                was.touch(exist_ok=False)
                break
            except (PermissionError, FileExistsError):
                assert time.monotonic() < until, "a server never ended"
                time.sleep(0.1)
        for self.vault in moved:
            self.stop()


@pytest.fixture
def thread(tmp_path, monkeypatch):
    vault = page_world.build(tmp_path, monkeypatch)
    keeps_a_port_of_its_own(vault)
    made = Thread(tmp_path, vault)
    yield made
    made.end()


@pytest.mark.parametrize("who, account, shown", [
    ("acme", "acme", "Order form"), ("personal", "personal", "Plan the beds"), ("repo", "personal", "Plan the beds")])
def test_a_thread_a_person_starts_opens_its_page(thread, who, account, shown):
    """No server runs yet. The link works once, for this account and thread."""
    text = thread.start(who)
    assert OPEN in text and ASK in text
    page = thread.opened(text)
    assert page.thread == "t-1" and page.use_link()[0] == 403
    document = json.loads(page.ask("POST", "/api/thread", {"thread": "t-1"})[1])
    assert (document["state"], document["account"], document["title"]) == ("ok", account, shown)
    assert page.home().get("viewer", "personal") == account


@pytest.mark.parametrize("made", [{"createdBy": "agent"}, {"createdBy": "user", "parentThreadId": "t-0"}])
def test_a_thread_an_agent_starts_does_not_open(thread, made):
    text = thread.start(TOY_T3=json.dumps(made))
    assert ASK in text and not LINK.search(text) and thread.state() == {}
    assert threadpage.lookup(thread.vault, "t-1") is not None


@pytest.mark.parametrize("env", [{"TOY_T3": "null"}, {"TOY_T3": '{"createdBy": 3}'}, {"T3CODE_CLI_PATH": "/nowhere/t3"}])
def test_a_thread_t3_code_says_nothing_about_opens(thread, env):
    assert OPEN in thread.start(**env)


@pytest.mark.parametrize("source", ["resume", "clear", "compact"])
def test_other_starts_bind_and_open_nothing(thread, source):
    text = thread.start(source=source)
    assert ASK in text and not LINK.search(text) and thread.state() == {}
    assert threadpage.lookup(thread.vault, "t-1") is not None


@pytest.mark.parametrize("source", ["startup", "resume"])
def test_a_page_that_was_open_before_gets_a_new_link_once_its_login_ended(thread, source):
    """A closed tab keeps its login, so there is nothing to tell the agent."""
    page = thread.opened(thread.start())
    page.ask("POST", "/api/ping", {"page": "tab", "thread": "t-1"})
    text = thread.start(source=source)
    assert ASK in text and not LINK.search(text)
    page.ask("POST", "/api/bye", {"page": "tab", "thread": "t-1"})
    text = thread.start(source=source)
    assert ASK in text and not LINK.search(text)

    page.ask("POST", "/api/bye", {"page": "tab", "thread": "t-1", "sign_out": True})
    for other in ("clear", "compact"):
        assert not LINK.search(thread.start(source=other))
    text = thread.start(source=source)
    assert REOPEN in text and OPEN not in text
    thread.opened(text).home()


@pytest.mark.parametrize("source", ["startup", "resume"])
def test_a_session_start_brings_back_the_server_a_tab_waits_for(thread, source):
    """No server runs, and the tab beside the thread is still logged in: it
    finds the new one by itself, and the agent isn't told of an ended login."""
    page = thread.opened(thread.start())
    thread.stop()
    assert thread.state() == {}
    text = thread.start(source=source)
    assert ASK in text and not LINK.search(text)
    page.port = thread.state()["port"]
    assert page.home()["viewer"] == "acme"


def test_without_a_server_an_ended_login_is_still_said(thread):
    page = thread.opened(thread.start())
    page.ask("POST", "/api/bye", {"page": "tab", "thread": "t-1", "sign_out": True})
    thread.stop()
    text = thread.start(source="resume")
    assert REOPEN in text
    thread.opened(text).home()


@pytest.mark.parametrize("who", ["acme", "nobody"])
def test_a_session_that_starts_while_no_server_runs_ends_the_personal_tab(thread, who):
    """acme's, and one of an account nobody approved, whose hook leaves no
    record of the thread. The next server doesn't take the login over."""
    personal = thread.opened(thread.start("repo"))
    thread.stop()
    if who == "acme":
        thread.start("acme", source="clear")
    else:
        folder = thread.home / ".claude-other"
        thread.run("hook", "repo-start", CLAUDE_CONFIG_DIR=str(folder), CLAUDE_PROJECT_DIR=str(thread.vault), stdin=json.dumps({
            "session_id": BAKERY, "source": "startup", "cwd": str(thread.tmp), "hook_event_name": "SessionStart",
            "transcript_path": str(folder / "projects/-x" / f"{BAKERY}.jsonl")}))
    assert thread.state() == {}
    thread.run("ui", "--link", T3CODE_THREAD_ID=None)
    personal.port = thread.state()["port"]
    status, text, _ = personal.ask("GET", "/api/home")
    assert status == 403 and json.loads(text)["reason"] == "login"


def test_the_setting_turns_it_off_for_one_account(thread):
    threadpage.save_settings(thread.vault, "acme", {"open_in_threads": False})
    text = thread.start()
    assert ASK in text and not LINK.search(text) and thread.state() == {}
    assert OPEN in thread.start("repo")


@pytest.mark.parametrize("who", list(HOOKS))
def test_outside_t3_code_nothing_is_added(thread, who):
    text = thread.start(who, T3CODE_THREAD_ID=None)
    assert "Erudition has a page" not in text and ASK not in text and "preview_open" not in text
    assert not (thread.vault / ".erudition/threads" / threadpage._file(thread.vault, "t-1", ".json").name).exists()
    assert thread.state() == {}


@pytest.mark.parametrize("effort", [{"CLAUDE_EFFORT": "high"}, {}], ids=["effort", "a model without effort"])
@pytest.mark.parametrize("who", list(HOOKS))
def test_a_claude_run_inside_the_thread_changes_nothing(thread, who, effort):
    thread.start()
    bound = threadpage.lookup(thread.vault, "t-1")
    inside = {"CLAUDE_CODE_EXECPATH": "/x/claude", "CLAUDE_CODE_ENTRYPOINT": "t3-code", **effort}
    text = thread.start(who, session="99999999-2222-4333-8444-555555555555", **inside)
    assert not LINK.search(text) and ASK not in text
    assert threadpage.lookup(thread.vault, "t-1") == bound


def test_two_threads_starting_at_once_share_one_server(thread):
    said: dict[str, str] = {}

    def start(name: str) -> None:
        said[name] = thread.start(T3CODE_THREAD_ID=name)

    both = [threading.Thread(target=start, args=(name,)) for name in ("t-a", "t-b")]
    for one in both:
        one.start()
    for one in both:
        one.join(60)
    pages = [thread.opened(said[name]) for name in ("t-a", "t-b")]
    assert [page.thread for page in pages] == ["t-a", "t-b"] and pages[0].port == pages[1].port == thread.state()["port"]


def test_a_work_session_ends_the_personal_tab_of_its_thread(thread):
    personal = thread.opened(thread.start("repo"))
    personal.home()
    thread.start("acme")
    assert personal.ask("GET", "/api/home")[0] == 403
    assert personal.ask("POST", "/api/thread", {"thread": "t-1"})[0] == 403


def broken_bind(thread: Thread) -> None:
    shutil.rmtree(thread.vault / ".erudition/threads")
    (thread.vault / ".erudition/threads").write_text("not a folder", encoding="utf-8")


def broken_file(rel: str, text: str):
    return lambda thread: (thread.vault / rel).write_text(text, encoding="utf-8")


BROKEN = {"bind": broken_bind, "manifest": broken_file(DEFAULT_MANIFEST_PATH, "[notes\nbroken"),
          "interface": broken_file("System/note-interface.toml", "[folders\nbroken"),
          "lock": broken_file(access.LOCK_PATH, "<<<<<<< HEAD\n"), "no lock": lambda thread: (thread.vault / access.LOCK_PATH).unlink()}


@pytest.mark.parametrize("breaks", list(BROKEN))
def test_a_work_session_whose_start_fails_still_ends_the_personal_tab(thread, breaks):
    personal = thread.opened(thread.start("repo"))
    personal.home()
    BROKEN[breaks](thread)
    thread.start("acme")
    assert personal.ask("GET", "/api/home")[0] == 403


@pytest.mark.parametrize("hook", ["repo-start", "session-start"])
def test_an_account_nobody_approved_ends_the_personal_tab_of_its_thread(thread, hook):
    personal = thread.opened(thread.start("repo"))
    folder = thread.home / ".claude-other"
    stdin = json.dumps({"session_id": BAKERY, "source": "startup", "cwd": str(thread.tmp), "hook_event_name": "SessionStart",
                        "transcript_path": str(folder / "projects/-x" / f"{BAKERY}.jsonl")})
    out = thread.run("hook", hook, stdin=stdin, CLAUDE_CONFIG_DIR=str(folder), CLAUDE_PROJECT_DIR=str(thread.vault))
    assert json.loads(out) == {} and personal.ask("GET", "/api/home")[0] == 403


def test_a_hook_that_does_not_run_as_the_account_leaves_its_own_link(thread):
    """Claude Code also runs the vault's own unscoped hook in a work session."""
    text = thread.start("acme")
    thread.run("hook", "session-start", stdin=json.dumps({"source": "startup"}),
               CLAUDE_CONFIG_DIR=str(thread.home / ".claude-acme"), CLAUDE_PROJECT_DIR=str(thread.vault))
    thread.opened(text).home()


@pytest.mark.parametrize("state", ["", "[", "[" * 100_000, '{"port": "x"}', '{"port": 1, "control": "x", "version": "0", "protocol": 0}'],
                         ids=["empty", "cut", "deep", "no port", "another version"])
def test_a_state_file_that_says_nothing_costs_no_session(thread, state):
    (thread.vault / ".erudition/ui.json").write_text(state, encoding="utf-8")
    assert thread.start("acme", source="clear").startswith("Scope acme")
    (thread.vault / ".erudition/ui.json").unlink(missing_ok=True)


@pytest.mark.parametrize("source, opens", [("clear", True), ("compact", True), ("resume", True), ("startup", False)])
def test_neither_the_setting_nor_the_kind_of_start_keeps_a_personal_tab(thread, source, opens):
    personal = thread.opened(thread.start("repo"))
    threadpage.save_settings(thread.vault, "acme", {"open_in_threads": opens})
    thread.start("acme", source=source)
    assert personal.ask("GET", "/api/home")[0] == 403


def test_a_tab_that_was_logged_out_is_no_open_page(thread):
    page = thread.opened(thread.start("repo"))
    page.ask("POST", "/api/ping", {"page": "tab", "thread": "t-1"})
    thread.start("acme", source="clear")
    text = thread.start("repo", source="resume")
    assert REOPEN in text
    thread.opened(text).home()


@pytest.mark.skipif(sys.platform == "win32", reason="no SIGSTOP")
def test_a_server_that_hangs_hears_of_a_work_session_when_it_wakes(thread):
    personal, pid = thread.opened(thread.start("repo")), thread.state()["pid"]
    os.kill(pid, signal.SIGSTOP)
    try:
        begun = time.monotonic()
        thread.start("acme", source="clear", before="")
        assert time.monotonic() - begun < WITHIN
    finally:
        os.kill(pid, signal.SIGCONT)
    status = 0
    for _ in range(100):
        status = personal.ask("GET", "/api/home")[0]
        if status == 403:
            break
        time.sleep(0.05)
    assert status == 403


@pytest.mark.speed
def test_the_server_is_up_in_a_few_times_what_importing_it_takes(thread, within):
    """A session's start waits `OPEN_SECONDS` for it, and most tests here
    allow it more. Against the import, since seconds are the machine's."""
    def seconds(work: Callable[[], object]) -> float:
        begun = time.monotonic()
        work()
        return time.monotonic() - begun

    def imports() -> None:
        subprocess.run([sys.executable, "-P", "-c", "import erudition.cli, erudition.ui"], check=True, timeout=60, cwd=thread.tmp)

    imported, up = [], []
    for _ in range(3):
        imported.append(seconds(imports))
        up.append(seconds(lambda: thread.run("ui", "--link")))
        thread.stop()
        assert thread.state() == {}, "the next round would find this one's server"
    within(min(up), 8 * min(imported))


def test_the_slack_is_below_the_next_wait_the_page_step_has():
    assert WITHIN < ui.Limits().link_wait < HANG


def test_a_server_that_never_comes_up_costs_five_seconds_and_no_session(thread):
    begun = time.monotonic()
    text = thread.start(before=NO_SERVER)
    took = time.monotonic() - begun
    assert threadpage.OPEN_SECONDS <= took < WITHIN and text.startswith("Scope acme") and ASK in text and not LINK.search(text)
    assert "page not opened" in thread.errors


def test_a_step_that_hangs_costs_no_more_than_that(thread):
    begun = time.monotonic()
    text = thread.start(before=f"import time\nfrom erudition import threadpage\nthreadpage.bind = lambda *a: time.sleep({HANG})\n")
    assert time.monotonic() - begun < WITHIN and ASK in text and not LINK.search(text)


def test_a_t3_that_hangs_is_one_that_says_nothing(thread):
    """The page's server runs already, so that only `t3` takes the hook's time."""
    thread.run("ui", "--link")
    assert OPEN in thread.start("repo", TOY_T3='"slow"', before="")


@pytest.mark.parametrize("who", list(HOOKS))
def test_a_page_that_breaks_costs_no_session(thread, who):
    usual = thread.start(who, T3CODE_THREAD_ID=None)
    shutil.rmtree(thread.vault / ".erudition/threads")
    (thread.vault / ".erudition/threads").write_text("not a folder private-words", encoding="utf-8")
    text = thread.start(who)
    assert ASK in text and not LINK.search(text)
    usual, text = (re.sub(r"\d\d:\d\d", "<time>", said) for said in (usual, text))
    assert [line for line in usual.splitlines() if line not in text.splitlines()] == []
    if who == "acme":
        assert ".erudition" not in thread.errors.split("page not opened")[1]


def test_no_link_is_kept_anywhere(thread):
    """Not in what Erudition writes, its logs included, nor on stderr."""
    tokens = []
    for who, source in (("acme", "startup"), ("repo", "startup"), ("acme", "startup")):
        text = thread.start(who, source)
        tokens += [found[2] for found in LINK.finditer(text)]
        thread.opened(text)
    tokens.append(LINK.search(thread.run("ui", "--link"))[2])
    assert len(tokens) == 4
    log = thread.vault / ".erudition/ui.log"
    assert log.exists()
    for folder in (thread.vault, thread.home):
        for path in folder.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                text = path.read_text(encoding="utf-8", errors="replace")
                assert not any(token in text for token in tokens) and "#login=" not in text, path
    assert "#login=" not in thread.errors and not any(token in thread.errors for token in tokens)


def test_the_link_command_starts_a_server_prints_the_threads_link_and_returns(thread):
    """As an agent's shell runs it: there the variables that mark a nested
    run are always set."""
    inside = {"CLAUDE_CODE_EXECPATH": "/x/claude", "CLAUDE_EFFORT": "high", "CLAUDE_CONFIG_DIR": str(thread.home / ".claude-acme")}
    out = thread.run("ui", "--link", **inside)
    assert LINK.fullmatch(out.strip())
    page = thread.opened(out)
    assert page.thread == "t-1" and page.home()["viewer"] == "acme"
    again = thread.opened(thread.run("ui", "--link", T3CODE_THREAD_ID=None))
    assert again.thread is None and again.port == page.port and "viewer" not in again.home()


def test_a_folder_named_erudition_is_not_what_the_server_runs(thread):
    for folder in (thread.tmp, thread.vault):
        ui_world.write(folder, "erudition/__init__.py", "raise SystemExit('the wrong one')\n")
    assert OPEN in thread.start()


def test_an_accounts_shell_may_run_the_link_command(thread):
    allowed = {"tool_name": "Bash", "tool_input": {"command": "erudition ui --link"}, "cwd": str(thread.tmp)}
    assert "BLOCKED" not in thread.run("hook", "git-guard", "--scope", "acme", stdin=json.dumps(allowed),
                                       CLAUDE_CONFIG_DIR=str(thread.home / ".claude-acme")) + thread.errors
