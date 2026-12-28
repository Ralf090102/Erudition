"""What the server does for a page that is left open (v21/25): it asks T3 Code
about a thread at once when its transcript shows something T3 Code's last word
doesn't know of, and looks after doctor's result. Asked over HTTP of a server
in this process, on `page_world`'s vault with its two accounts. `Tab.words`
stands for what T3 Code says of a thread, and doctor is a stand-in: nothing
here proves when the real ones know of what a transcript shows."""

from __future__ import annotations

import itertools
import sys
import threading
import time
from collections.abc import Callable

import pytest

import page_world
import ui_world
from erudition import doctor, threadpage, ui
from test_changes import Tab, clock, tab, vault  # noqa: F401
from test_page_data import ASKED, REQUEST, append, said

ANSWERED = {"type": "user", "timestamp": "2026-03-10T08:00:00.000Z", "message": {"content": [
    {"type": "tool_result", "tool_use_id": "toolu_q1", "content": "South"}]}}


def spoken(text: str, stop: str | None, **more: object) -> dict:
    return {"type": "assistant", "uuid": f"u-{text}", "timestamp": "2026-03-10T08:01:00.000Z", **more, "message": {
        "model": page_world.MODEL, "stop_reason": stop, "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 57_000}}}


def prompted(text: str) -> dict:
    return {"type": "user", "timestamp": "2026-03-10T08:02:00.000Z", "message": {"content": [{"type": "text", "text": text}]}}


class Listened(Tab):
    """A tab whose T3 Code notes when it is asked about which thread, and
    answers once it `may_answer`."""

    def __init__(self, account: str = "personal", **limits: float):
        super().__init__(account, **{"t3_again": 0.3, "t3_hold": 5, **limits})
        self.asked: list[tuple[str, float]] = []
        self.may_answer = threading.Event()
        self.may_answer.set()
        self.server.t3.ask = self._show  # type: ignore[method-assign]

    def _show(self, thread: str) -> threadpage.T3Said | None:
        self.asked.append((thread, time.monotonic()))
        assert self.may_answer.wait(60)
        return self.words.get(thread)

    def says(self, status: str, *questions: str, thread: str = "thread-garden") -> None:
        self.words[thread] = said(status, len(questions), questions)

    def asked_about(self, thread: str = "thread-garden") -> list[float]:
        return [at for one, at in self.asked if one == thread]

    def shown(self, thread: str = "thread-garden") -> str:
        """The thread's state in Home's document, as the answer to one question names it."""
        self.tags("home", "active")
        rows = self.server.ask("active", None, self.server.documents.look(float("inf"))).content["threads"]
        return next(row["state"] for row in rows if row["thread"] == thread)

    def settle(self) -> None:
        """T3 Code's first round is over, and nothing is left to ask: the
        round asks about both threads, and the next one comes in an hour."""
        self.tags("home")
        ui_world.until(lambda: {thread for thread, _ in self.asked} == self.words.keys() and not self.server.t3.asking, 60)
        self.asked.clear()


@pytest.fixture
def listened(vault, clock):  # noqa: F811
    opened: list[Listened] = []

    def _listened(account: str = "personal", **limits: float) -> Listened:
        opened.append(Listened(account, **limits))
        opened[-1].says("running")
        opened[-1].says("running", thread="thread-bakery")
        opened[-1].settle()
        return opened[-1]

    yield _listened
    for one in opened:
        one.close()


# --- a thread that starts or stops waiting --------------------------------------------------


@pytest.mark.parametrize("before, written, word, state", [
    ([], ASKED, ("running", REQUEST), "waiting"),
    ([ASKED], ANSWERED, ("running",), "working"),
    ([], spoken("Done.", "end_turn"), ("completed",), "idle"),
    ([], {"type": "system", "subtype": "stop_hook_summary", "timestamp": "2026-03-10T08:01:00.000Z"}, ("completed",), "idle"),
    ([], prompted("[Request interrupted by user]"), ("completed",), "idle"),
], ids=["a question opened", "a question answered", "a turn ended", "a turn's hooks ran", "a turn was interrupted"])
def test_what_a_transcript_shows_is_asked_of_t3_code_at_once(vault, listened, before, written, word, state):  # noqa: F811
    """The first question after it has T3 Code's new word."""
    page = listened()
    if before:
        append(vault, "thread-garden", *before)
        page.says("running", REQUEST)
        assert page.shown() == "waiting"
        time.sleep(0.4)
        page.asked.clear()
    assert page.shown() == ("waiting" if before else "working") and page.asked == []
    append(vault, "thread-garden", written)
    page.says(*word)
    assert page.shown() == state
    assert len(page.asked_about()) == 1 and page.asked_about("thread-bakery") == []


@pytest.mark.parametrize("written", [
    spoken("I look at the beds first.", None), spoken("I look at the beds first.", "tool_use"),
    spoken("Found it.", "end_turn", isSidechain=True), ANSWERED, prompted("Now the other bed")],
    ids=["words", "words before a tool", "a subagent's end", "a tool's result", "a prompt"])
def test_a_thread_that_only_writes_on_is_left_to_the_round(vault, listened, written):  # noqa: F811
    page = listened()
    append(vault, "thread-garden", written)
    assert page.shown() == "working" and page.asked == []


def test_t3_code_that_knows_later_is_asked_again_a_few_times_and_not_too_often(vault, listened):  # noqa: F811
    """Its word can lag behind the transcript. One that never agrees is left
    to the round after three tries, until the transcript shows something else.
    The tries are 0.3 s apart by the server's clock, whenever each is heard;
    a fourth doesn't come however long ago the third was."""
    page = listened()
    append(vault, "thread-garden", ASKED)
    tries: list[float] = []

    def tried() -> int:
        page.tags("home")
        if (last := page.server.t3.followed["thread-garden"].asked) not in tries:
            tries.append(last)
        return len(page.asked_about())

    ui_world.until(lambda: tried() == 3)
    assert len(tries) == 3 and min(later - earlier for earlier, later in itertools.pairwise(tries)) >= 0.3
    page.server.t3.followed["thread-garden"].asked = float("-inf")
    assert page.server.t3.ask_at_once(None) == [] and tried() == 3
    append(vault, "thread-garden", ANSWERED, spoken("Done.", "end_turn"))
    page.says("completed")
    assert page.shown() == "idle" and len(page.asked_about()) == 4


@pytest.mark.own_clock("an answer of the page waits as long as `t3_hold` says for T3 Code's word")
def test_a_question_waits_a_moment_for_t3_code_and_no_longer(vault, listened):  # noqa: F811
    page = listened(t3_hold=0.3)
    page.may_answer.clear()
    append(vault, "thread-garden", ASKED)
    page.says("running", REQUEST)
    began = time.monotonic()
    page.tags("home")
    assert 0.3 <= time.monotonic() - began < 2 and "thread-garden" in page.server.t3.asking, "answered without T3 Code's word"
    page.may_answer.set()
    ui_world.until(lambda: page.shown() == "waiting")
    assert len(page.asked_about()) == 1


def test_an_accounts_question_never_waits_for_a_thread_it_may_not_see(vault, listened):  # noqa: F811
    """T3 Code is being asked about it: the page of the account whose thread
    it is waits for the word, up to a minute here, and nothing tells the
    other one."""
    page = listened(t3_hold=60)
    theirs = page.beside("acme")
    append(vault, "thread-garden", ASKED)
    page.may_answer.clear()
    ours = threading.Thread(target=page.tags, args=("home",))
    ours.start()
    ui_world.until(lambda: page.asked)
    began = time.monotonic()
    theirs.tags("home")
    assert time.monotonic() - began < 30 and page.asked_about() and ours.is_alive()
    page.may_answer.set()
    ours.join()


# --- doctor -------------------------------------------------------------------------------------


@pytest.fixture
def runs(vault, tmp_path) -> Callable[[Tab, bool], Callable[[], int]]:  # noqa: F811
    """Gives a tab a doctor that notes each run and, when it `answers`, leaves
    a result before it ends; then says how often it ran."""
    noted = tmp_path / "doctor-runs"

    def counted(page: Tab, answers: bool) -> Callable[[], int]:
        real = page.server.doctor._run

        def run(account: str | None = None) -> str | None:
            problem = real(account)
            if answers and account is None:
                ui_world.doctor_result(vault, [], hours_ago=(ui_world.NOW - doctor.dt.datetime.now(doctor.dt.timezone.utc)).total_seconds() / 3600)
            return problem

        page.server.doctor._run = run  # type: ignore[method-assign]
        page.server.doctor.command = (sys.executable, "-c", f"open({str(noted)!r}, 'a').write('x'); print('{{}}')")

        def ran() -> int:
            """Once it has ended, however long a busy machine takes to start its programs: one for each account."""
            while page.server.doctor.running:
                time.sleep(0.02)
            programs = noted.read_text(encoding="utf-8").count("x") if noted.exists() else 0
            for_each = len([None, *page.server.doctor._accounts_here()])
            runs, left_over = divmod(programs, for_each)
            assert not left_over, f"{programs} programs, and a run is {for_each}"
            return runs

        return ran

    return counted


@pytest.mark.parametrize("answers", [True, False], ids=["it leaves a result", "it leaves none"])
def test_an_old_doctor_result_is_asked_for_once_by_a_page_that_only_asks(vault, tab, clock, runs, answers):  # noqa: F811
    page = tab(doctor_look=0)
    ran = runs(page, answers)
    ui_world.doctor_result(vault, [], hours_ago=2)
    page.tags("home")
    assert ran() == 0
    ui_world.doctor_result(vault, [], hours_ago=25)
    page.beside("acme").tags("home")
    assert ran() == 0, "a work account's page started it"
    for _ in range(3):
        page.tags("home")
        assert ran() == 1
    clock.passes(hours=25)
    page.tags("home")
    assert ran() == (2 if answers else 1), "a result that got old again is asked for, and a run without one isn't tried again"


def test_doctors_result_is_looked_at_once_a_minute(vault, tab, monkeypatch):  # noqa: F811
    looked: list[float] = []
    page = tab()
    monkeypatch.setattr(page.server.doctor, "start_if_old", lambda: looked.append(time.monotonic()))
    for _ in range(5):
        page.tags("home")
    assert len(looked) == 1 and ui.Limits().doctor_look == 60
