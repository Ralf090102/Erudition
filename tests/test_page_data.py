"""What v17's page reads that 0.17 didn't give (erudition/threadpage.py,
erudition/home.py, erudition/ui.py): active threads and their state, the
five context groups, the rail, Waiting on you, the settings keys and the
mark of what is new. The routes' whole answers are in
tests/fixtures/page/; the account sweep is tests/test_canary_v6.py."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import hashlib
import http.client
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import TypeVar

import pytest

import pace
import page_world
import shape_files
import ui_world
from erudition import access, changes, home, project, projectnote, sessions, threadpage, ui
from erudition.access import personal_config_dir
from test_decisionline import WRITTEN

T = TypeVar("T")
BAKERY, GARDEN = "01-Projects/Bakery/Bakery.md", "01-Projects/Garden/Garden.md"


@pytest.fixture
def vault(tmp_path, monkeypatch):
    return page_world.build(tmp_path, monkeypatch)


def test_old_settings_without_the_new_keys_load_with_their_defaults(vault):
    (vault / ".erudition/ui-settings.json").write_text(json.dumps({"personal": {"theme": "ridge", "idle_hours": 25}}),
                                                       encoding="utf-8")
    kept = threadpage.settings(vault, "personal")
    assert {name: kept[name] for name in ("idle_hours", "today_lines", "near_limit", "motion", "breakdown_open")} == {
        "idle_hours": 2, "today_lines": 12, "near_limit": 80, "motion": "system", "breakdown_open": "largest"}
    assert "linked_machines" not in kept


@pytest.mark.parametrize("name, good, bad", [
    ("idle_hours", [0, 24], [25, -1, 2.5, True, "2"]),
    ("today_lines", [5, 50], [4, 51]),
    ("near_limit", [50, 95], [0, 49, 96]),
    ("motion", ["system", "on", "reduced"], ["off", ""]),
    ("breakdown_open", ["largest", "all", "none"], ["some"]),
])
def test_each_new_setting_takes_only_its_values(name, good, bad):
    assert [threadpage.valid_setting(name, value) for value in good] == [True] * len(good)
    assert [threadpage.valid_setting(name, value) for value in bad] == [False] * len(bad)


class Page:
    """`erudition ui` in this process, `account` logged in. Its doctor is a
    stand-in that prints nothing; no sync runs. Two of them say the same of the
    same, so a server's `own_salt`, which is another in each, is put aside."""

    def __init__(self, account: str = "personal", **limits: float):
        self.server = ui.Server(ui_world.config(), ui.Limits(**limits), (sys.executable, "-c", "print('{}')"))
        self.own_salt, self.server.salt = self.server.salt, bytes(16)
        self.server.syncer.ask = lambda *args, **kwargs: None  # type: ignore[method-assign]
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.key, _ = self.server.session.log_in(self.server.session.new_token(account))

    def ask(self, path: str, body: object = None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        headers = {"X-Erudition-Key": self.key, "Origin": self.server.origin, "Content-Type": "application/json"}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        try:
            return answer.status, json.loads(answer.read())
        finally:
            connection.close()

    def close(self) -> None:
        self.server.finish()


@pytest.fixture
def page(vault):
    opened: list[Page] = []

    def _page(account: str = "personal", **limits: float) -> Page:
        opened.append(Page(account, **limits))
        return opened[-1]

    yield _page
    for one in opened:
        one.close()


@pytest.mark.parametrize("body, said", [
    ({"idle_hours": 25}, "idle_hours is a whole number from 0 to 24."),
    ({"near_limit": 0}, "near_limit is a whole number from 50 to 95."),
    ({"theme": "ridge", "linked_machines": True}, "There's no setting linked_machines."),
])
def test_settings_refuse_a_wrong_value_and_an_unknown_key_with_the_rule(vault, page, body, said):
    before = threadpage.settings(vault, "personal")
    assert page().ask("/api/settings", body) == (400, {"error": said})
    assert threadpage.settings(vault, "personal") == before


def said(status: str = "completed", pending: int = 0, questions: tuple[str, ...] = (), link: str | None = None):
    """What the background refresh kept of T3 Code's `t3 thread show --json`
    (01 §1); it stands in for T3 Code, whose real answers are in
    specs/v17/evidence/facts.md."""
    return threadpage.T3Said(status=status, pending=pending, questions=questions, link=link, at=time.monotonic())


def last_write(vault, thread: str) -> dt.datetime:
    bound = threadpage.lookup(vault, thread)
    assert bound is not None
    stamp = sessions._timestamp(threadpage.Threads(ui_world.config())._record(bound).updated)
    assert stamp is not None
    return stamp


def active(vault, now: dt.datetime, told: dict | None = None, view=None, **kept) -> list[dict]:
    """The listing, T3 Code's word on each thread as `told` (a thread left
    out: T3 Code didn't answer)."""
    settings = {**threadpage.DEFAULTS, **kept}
    return threadpage.Threads(ui_world.config()).active(view, settings, now, (told or {}).get)


def test_a_session_not_bound_to_a_thread_is_never_listed(vault, tmp_path):
    loose = page_world.Transcript("33333333-2222-4333-8444-555555555555", tmp_path / "code/Garden")
    loose.prompt("Not in T3 Code")
    loose.tool("Read", {"file_path": "README.md"}, "z" * 200, 9_000)
    loose.save(personal_config_dir())
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    listed = active(vault, now, {"thread-garden": said("running"), "thread-bakery": said("running")})
    assert sorted(row["thread"] for row in listed) == ["thread-bakery", "thread-garden"]


@pytest.mark.parametrize("idle, hours, listed", [
    (dt.timedelta(hours=1, minutes=59), 2, True), (dt.timedelta(hours=2, minutes=1), 2, False),
    (dt.timedelta(minutes=5), 0, False)])
def test_an_idle_thread_is_listed_for_idle_hours_after_its_last_write(vault, idle, hours, listed):
    now = last_write(vault, "thread-garden") + idle
    rows = active(vault, now, {"thread-garden": said("completed")}, idle_hours=hours)
    assert ("thread-garden" in [row["thread"] for row in rows]) is listed
    assert [row["state"] for row in rows if row["thread"] == "thread-garden"] in ([], ["idle"])


@pytest.mark.parametrize("told, state", [(said("running"), "working"), (said("waiting"), "working"),
                                         (said("running", pending=1), "waiting"), (said("completed", pending=2), "waiting")])
def test_working_and_waiting_threads_are_listed_whatever_their_age_and_idle_hours(vault, told, state):
    now = last_write(vault, "thread-garden") + dt.timedelta(hours=30)
    rows = active(vault, now, {"thread-garden": told}, idle_hours=0)
    assert [(row["thread"], row["state"], row["waiting_known"]) for row in rows] == [("thread-garden", state, True)]


def test_a_thread_with_an_open_request_and_a_fresh_transcript_is_waiting(vault):
    now = last_write(vault, "thread-garden") + dt.timedelta(seconds=10)
    rows = active(vault, now, {"thread-garden": said("running", pending=1)})
    assert [row["state"] for row in rows if row["thread"] == "thread-garden"] == ["waiting"]


@pytest.mark.parametrize("age, state", [(dt.timedelta(seconds=90), "working"), (dt.timedelta(minutes=3), "idle")])
def test_without_t3_codes_word_the_transcript_decides_and_nothing_is_waiting(vault, age, state):
    now = last_write(vault, "thread-garden") + age
    rows = [row for row in active(vault, now, {}) if row["thread"] == "thread-garden"]
    assert [(row["state"], row["waiting_known"]) for row in rows] == [(state, False)]


def test_threads_are_ordered_by_share_full_with_an_unknown_share_last(vault):
    """Garden compacted by itself at 167k; nothing has told acme's limit yet."""
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    told = {"thread-garden": said("running"), "thread-bakery": said("running")}
    garden = ("thread-garden", round(56_500 / 167_000, 4))
    assert [(row["thread"], row["share"]) for row in active(vault, now, told)] == [garden, ("thread-bakery", None)]
    cache = vault / ".erudition/sessions"
    limit = sessions._cache_file(cache, "limit", sessions.PROVIDERS["claude"], f"acme\n{page_world.MODEL}")
    limit.write_text(json.dumps({"limit": 50_000, "at": "2026-03-10T07:00:00Z"}), encoding="utf-8")
    assert [(row["thread"], row["share"]) for row in active(vault, now, told)] == [("thread-bakery", 0.97), garden]


def append(vault, thread: str, *lines: dict) -> None:
    bound = threadpage.lookup(vault, thread)
    assert bound is not None
    with bound.transcript.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(json.dumps(line) + "\n" for line in lines))


def test_a_row_has_its_whole_title_without_skill_words_and_its_project(vault):
    title = "$assignment $tdd There is a mismatch on the app's order form between the price list and what the oven page says"
    append(vault, "thread-garden", {"type": "custom-title", "customTitle": title})
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    rows = {row["thread"]: row for row in active(vault, now)}
    assert rows["thread-garden"]["title"] == title.removeprefix("$assignment $tdd ")
    assert rows["thread-bakery"]["project"] == {"letter": "B", "name": "Bakery", "path": "01-Projects/Bakery/Bakery.md"}
    assert rows["thread-bakery"]["machine"] == "my-laptop"


@pytest.mark.parametrize("title, shown", [
    ("Bug reports $assignment 1) Model: N/A", "Bug reports 1) Model: N/A"),
    ("$tdd Fix $HOME when it costs $5", "Fix $HOME when it costs $5"),
], ids=["a skill word inside", "a variable and a price stay"])
def test_skill_words_leave_the_title_wherever_they_are_on_home_and_the_thread_page(vault, title, shown):
    append(vault, "thread-garden", {"type": "custom-title", "customTitle": title})
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    assert {row["thread"]: row["title"] for row in active(vault, now)}["thread-garden"] == shown
    assert thread_page(vault, None)["title"] == shown


@pytest.mark.parametrize("thread, accepted", [
    ("thread:delegated-task:command%3Amcp%3A" + "a1b2c3%3A" * 20, True), ("mcp:e0340701-cff5-4791-9d89-4dbe87e69140", True),
    ("02297d24-7428-4171-99f1-76a83385943f", True), ("thread:../../etc", False), ("thread:a/b", False), ("a\\b", False),
    ("-flag", False), ("%2e%2e", False)])
def test_t3_codes_delegated_thread_ids_are_asked_about_and_no_path_is(tmp_path, monkeypatch, thread, accepted):
    page_world.fake_t3(tmp_path / "bin", monkeypatch)
    assert (threadpage.t3_thread(thread) is not None) is accepted


DEFERRED = page_world.CONTEXT.replace("| MCP tools | 3.3k | 1.6% |", "| MCP tools | 766 | 0.4% |\n| MCP tools (deferred) | 19k | 9.5% |").replace(
    "| mcp__my__tracker__list_tasks | my__tracker | 1.2k |",
    "| mcp__my__tracker__list_tasks | my__tracker | 1.2k |\n" + "".join(
        f"| mcp__big__tool_{n} | big | 1.6k |\n" for n in range(10)).rstrip("\n"))
"""`/context` with tool search on (v16 A1): the MCP tools row is what the
tools' names cost, while its table lists each tool's whole schema."""


def split_of(vault, thread: str, view=None) -> dict:
    split = threadpage.Threads(ui_world.config()).split(thread, view)
    assert split is not None
    return split


def groups_of(vault, thread: str, view=None) -> tuple[dict, int]:
    document = threadpage.Threads(ui_world.config()).document(thread, view, ui_world.NOW)
    return document["context"]["groups"], document["context"]["tokens"]


@pytest.mark.parametrize("context", [page_world.CONTEXT, DEFERRED], ids=["tables", "deferred tools"])
@pytest.mark.parametrize("thread, viewer", [("thread-garden", None), ("thread-bakery", "acme")])
def test_the_five_groups_add_up_to_the_total_the_bar_shows(vault, tmp_path, monkeypatch, context, thread, viewer):
    page_world.fake_claude(tmp_path / "bin", monkeypatch, vault, tmp_path / "code", context)
    view = acme_view(vault) if viewer else None
    assert groups_of(vault, thread, view)[0] is None
    split = split_of(vault, thread, view)
    groups, tokens = groups_of(vault, thread, view)
    assert list(groups) == ["conversation", "tools", "servers", "memory", "system"]
    assert sum(groups.values()) == tokens and min(groups.values()) >= 0
    notes = sum(part["tokens"] for part in split["parts"] if part["name"] == "Vault notes")
    servers = 766 if context == DEFERRED else 3300
    assert (groups["system"], groups["servers"], groups["memory"]) == (2700, servers, 2200 + notes)
    assert groups["conversation"] > 0 and groups["tools"] > 0


def acme_view(vault):
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return access.AccountView("acme", lock, vault)


def test_a_parent_is_the_sum_of_its_children_deferred_tools_included(vault, tmp_path, monkeypatch):
    page_world.fake_claude(tmp_path / "bin", monkeypatch, vault, tmp_path / "code", DEFERRED)
    parts = {part["name"]: part for part in split_of(vault, "thread-garden")["parts"]}
    servers = parts["MCP tools"]["items"]
    assert parts["MCP tools"]["tokens"] == sum(server["tokens"] for server in servers) == 766
    assert all(server["tokens"] == sum(tool["tokens"] for tool in server["items"]) for server in servers)
    assert {server["name"]: server["listed"] for server in servers}["big"] == 16_000
    for part in parts.values():
        assert sum(item["tokens"] for item in part.get("items", [])) in (0, part["tokens"])
    assert {name: part["fill_group"] for name, part in parts.items()} == {
        "System prompt": "system", "MCP tools": "servers", "Memory files": "memory", "Skills": "memory",
        "Messages": "conversation", "Vault notes": "memory", "Free space": None, "Autocompact buffer": None}
    assert {item["fill_group"] for item in servers} == {"servers"}


@pytest.mark.parametrize("left, frees", [(None, 73_600), (5_000, 75_000), (0, None)],
                         ids=["never compacted", "compacted", "compacted, what it left not recorded"])
def test_frees_is_the_talk_less_what_the_last_compaction_left_or_eight_percent_of_it(left, frees):
    """A compaction whose `postTokens` Claude Code didn't record leaves 0:
    what it kept isn't known, so neither is what compacting frees."""
    found = {"conversation": 30_000, "tools": 50_000, "servers": 9_000, "memory": 4_000, "system": 12_000}
    assert threadpage.frees_about(found, left) == {"tokens": frees, "mark": "≈"}


def test_a_compacted_threads_frees_counts_all_its_last_compaction_left_not_only_the_summary(vault):
    split_of(vault, "thread-garden")
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    garden = active(vault, now, {"thread-garden": said("running")})[0]
    talk = garden["groups"]["conversation"] + garden["groups"]["tools"]
    assert garden["frees"]["tokens"] == talk - 12_000


def steps(*tokens: int) -> list[dict]:
    return [{"at": f"2026-03-10T07:{n:02}:00Z", "tokens": size, "items": []} for n, size in enumerate(tokens)]


@pytest.mark.parametrize("record, limit, left", [
    (sessions.Record("s", tokens=28_000, step_start=10_000, steps=steps(20_000, 21_000, 23_000, 24_000, 27_000, 28_000)),
     40_000, 8),
    (sessions.Record("s", tokens=24_000, step_start=10_000, steps=steps(20_000, 21_000, 23_000, 24_000)), 40_000, None),
    (sessions.Record("s", tokens=28_000, steps=steps(*range(19_000, 28_001, 1_000))), 40_000, 12),
    (sessions.Record("s", tokens=28_000, steps=steps(*range(19_000, 28_001, 1_000))), None, None),
    (sessions.Record("s", tokens=28_000, steps=steps(28_000, 28_000, 28_000, 28_000, 28_000, 28_000)), 40_000, None),
], ids=["from 5 steps", "under 5 steps", "a first step from nothing doesn't count", "no limit", "no growth"])
def test_turns_left_is_the_room_over_the_median_step_of_the_last_ten(record, limit, left):
    assert threadpage.turns_left(record, limit) == (None if left is None else {"turns": left, "mark": "≈"})


ROW_KEYS = ["thread", "title", "project", "machine", "state", "since", "waiting_known", "tokens", "compactions", "compacts_at", "share",
            "near", "groups", "reserve", "frees", "turns_left", "ridge"]


def test_a_row_has_the_contracts_keys_and_only_the_fullest_has_its_ridge(vault):
    split_of(vault, "thread-garden")
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    rows = active(vault, now, {"thread-garden": said("running", link="https://app.t3.codes/threads/e/thread-garden")})
    assert [list(row)[:len(ROW_KEYS)] for row in rows] == [ROW_KEYS, ROW_KEYS]
    garden, bakery = rows
    assert (garden["thread"], garden["link"], bakery["link"]) == ("thread-garden", "https://app.t3.codes/threads/e/thread-garden", None)
    assert garden["groups"] and sum(garden["groups"].values()) == garden["tokens"] and bakery["groups"] is None
    assert garden["reserve"] == bakery["reserve"] == 200_000 - 167_000
    assert garden["frees"]["mark"] == "≈" and 0 < garden["frees"]["tokens"] < garden["tokens"]
    assert garden["turns_left"]["turns"] >= 0 and bakery["ridge"] is None
    marks = garden["ridge"]["marks"]
    assert (garden["compactions"], bakery["compactions"]) == (1, 0)
    assert [mark["kind"] for mark in marks].count("compaction") == 1 and [mark["kind"] for mark in marks].count("step") == 3
    assert next(mark for mark in marks if mark["kind"] == "compaction")["tokens"] == 167_000
    assert all(mark["label"] and mark["at"] for mark in marks)
    steps = [mark["label"] for mark in marks if mark["kind"] == "step"]
    assert "Beds.md" in steps and not [label for label in steps if "/" in label or "\\" in label], steps
    assert garden["ridge"]["points"][0] == [garden["ridge"]["points"][0][0], 20_000]


def step_of(name: str, target: str | None = None, kind: str = "path") -> dict:
    item = {"name": name, "kind": "file", "tokens": 900, **({"target": target, "target_kind": kind} if target else {})}
    return {"items": [{"name": "Grep", "kind": "tool", "tokens": 10}, item]}


@pytest.mark.parametrize("step, viewer, label", [
    (step_of("Read", "01-Projects/Garden/Beds.md"), None, "Beds.md"),
    (step_of("Read", "/code/garden/beds.py"), None, "beds.py"),
    (step_of("Read", "C:\\code\\beds.py"), None, "beds.py"),
    (step_of("Read", "/code/notes/Read me.v2.md"), None, "Read me.v2.md"),
    (step_of("MultiEdit"), None, "MultiEdit"),
    (step_of("Grep", "garden/beds", kind="text"), None, "garden/beds"),
    (step_of("Read", "05-Self/Journal.md"), "acme", threadpage.HIDDEN_NOTE),
    ({"items": [{"name": "Read", "kind": "file", "tokens": 900, "target": "", "target_kind": "path"}]}, None, "Read"),
], ids=["vault note", "posix path", "windows path", "spaces and dots", "tool", "text target", "hidden from acme", "empty path"])
def test_a_step_is_named_by_its_file_name_as_the_viewer_may_see_it(vault, step, viewer, label):
    """v18/03: the ridge's tip has room for a name, not a path."""
    shown = threadpage.Shown(vault, acme_view(vault) if viewer else None)
    assert threadpage._label(step, shown) == label


ASKED = {"type": "assistant", "timestamp": "2026-03-10T07:59:00.000Z", "message": {"model": page_world.MODEL, "content": [
    {"type": "tool_use", "id": "toolu_q1", "name": "AskUserQuestion", "input": {"questions": [
        {"question": "Which bed gets the tomatoes?", "header": "Bed", "multiSelect": False,
         "options": [{"label": "North", "description": "North"}, {"label": "South", "description": "South"}]}]}}],
    "usage": {"input_tokens": 57_000}}}
REQUEST = "runtime-request:provider:claudeAgent:provider-turn:t1:native-request:toolu_q1:a4100fc3-1111"


def thread_page(vault, told, view=None, thread: str = "thread-garden") -> dict:
    now = last_write(vault, thread) + dt.timedelta(minutes=1)
    return threadpage.Threads(ui_world.config()).document(thread, view, now, told, threadpage.DEFAULTS)


@pytest.mark.parametrize("told, answered, question", [
    (said("running", 1, (REQUEST,)), False, "Which bed gets the tomatoes?"),
    (said("running", 1, (REQUEST.replace("toolu_q1", "toolu_q2"),)), False, None),
    (said("running", 1, ()), False, None),
    (said("running", 1, (REQUEST,)), True, None)], ids=["its question", "another id", "an approval", "answered"])
def test_the_question_is_given_only_when_t3_codes_open_request_names_it(vault, told, answered, question):
    answer = {"type": "user", "timestamp": "2026-03-10T08:00:00.000Z", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "toolu_q1", "content": "South"}]}}
    append(vault, "thread-garden", ASKED, *([answer] if answered else []))
    document = thread_page(vault, told)
    assert (document["thread_state"], document["waiting"]) == ("waiting", {"question": question})
    assert document["waiting_known"] is True


def test_the_thread_page_gives_state_near_frees_and_turns_left(vault):
    split_of(vault, "thread-garden")
    link = "https://app.t3.codes/threads/e/thread-garden"
    document = thread_page(vault, said("completed", link=link))
    row = active(vault, last_write(vault, "thread-garden") + dt.timedelta(minutes=1), {"thread-garden": said("completed")})[0]
    assert {key: document[key] for key in ("thread_state", "waiting_known", "waiting", "link", "near")} == {
        "thread_state": "idle", "waiting_known": True, "waiting": None, "link": link, "near": False}
    assert (document["frees"], document["turns_left"], document["context"]["groups"]) == (row["frees"], row["turns_left"], row["groups"])
    unknown = thread_page(vault, None)
    assert (unknown["thread_state"], unknown["waiting_known"], unknown["link"]) == ("working", False, None)


def plant_threads(vault, tmp_path, count: int, first: int = 0) -> list[str]:
    """`count` more personal threads like Garden's, each its own session,
    numbered from `first`."""
    planted = []
    for n in range(first, first + count):
        session = f"44444444-2222-4333-8444-{n:012}"
        log = page_world.garden_session(vault, tmp_path / "code")
        log.base["sessionId"] = session
        log.lines = [json.dumps({**json.loads(line), "sessionId": session}) for line in log.lines]
        threadpage.bind(vault, f"thread-planted-{n}", str(log.save(personal_config_dir())))
        planted.append(f"thread-planted-{n}")
    return planted


@pytest.fixture
def clock(vault, monkeypatch):
    """`datetime.now()` a minute after Garden's last write, running on."""
    real = dt.datetime
    late = real.now(dt.timezone.utc) - (last_write(vault, "thread-garden") + dt.timedelta(minutes=1))

    class Shifted(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) - late

    monkeypatch.setattr(dt, "datetime", Shifted)


WAITED = 3.0
"""Seconds an answer may take by the wall clock, however busy the machine."""


def an_answer_costs_little(within, server: Page) -> None:
    """The CPU time this process spends on it, in every thread. Unlike the
    wall clock it doesn't grow while other programs keep the machine busy (a
    parallel run in another session), and what the spies don't see, work,
    still shows in it. A wait (a lock, a sleep, a program run) costs no CPU,
    so the wall clock still has a loose bound."""
    assert server.ask("/api/active", {})[0] == 200
    started, wall = time.process_time(), time.perf_counter()
    server.ask("/api/active", {})
    took, waited = time.process_time() - started, time.perf_counter() - wall
    within(took, 8 * pace.a_pass(), "the processor")
    within(waited, WAITED, "the answer")


def left_alone(page: Callable[..., Page]) -> Page:
    """A server that nothing but a question keeps busy."""
    server = page(t3_every=3600)
    server.server.t3.stop()
    server.server.warmer.stop()
    return server


def test_active_answers_fast_and_asks_neither_the_program_nor_t3_code(vault, tmp_path, page, monkeypatch, clock):
    """Spies on every way out: `summarise.run` (T3 Code and the program's
    `/context`) and the program's split. How fast is the next test's."""
    plant_threads(vault, tmp_path, 10)
    calls: list[str] = []
    real_run, real_split = summarise_run(), sessions.ClaudeCode.split
    monkeypatch.setattr("erudition.summarise.run", lambda *a, **k: calls.append(threading.current_thread().name) or real_run(*a, **k))
    monkeypatch.setattr(sessions.ClaudeCode, "split", lambda *a, **k: calls.append("split") or real_split(*a, **k))
    server = left_alone(page)
    status, first = server.ask("/api/active", {})
    assert status == 200 and len(first["threads"]) == 12
    status, again = server.ask("/api/active", {})
    assert status == 200 and calls == []
    assert {row["waiting_known"] for row in again["threads"]} == {False}


@pytest.mark.speed
def test_active_with_ten_threads_more_is_answered_in_no_time(vault, tmp_path, page, within, clock):
    plant_threads(vault, tmp_path, 10)
    an_answer_costs_little(within, left_alone(page))


def bind_sixty_old_threads(vault: Path, tmp_path: Path) -> None:
    long_ago = (last_write(vault, "thread-garden") - dt.timedelta(days=3)).timestamp()
    for thread in plant_threads(vault, tmp_path, 60):
        bound = threadpage.lookup(vault, thread)
        assert bound is not None
        bound.transcript.write_text(bound.transcript.read_text(encoding="utf-8").replace('"2026-03-10T', '"2026-03-07T'),
                                    encoding="utf-8", newline="\n")
        os.utime(bound.transcript, (long_ago, long_ago))


def test_active_reads_no_transcript_idle_past_idle_hours_with_sixty_threads_bound(vault, tmp_path, page, monkeypatch, clock):
    """Bindings are kept 60 days: one whose transcript wasn't written within
    `idle_hours` is left unread unless T3 Code's kept word says it works or
    waits, so a poll never rereads old transcripts from their start. The time
    is the next test's."""
    bind_sixty_old_threads(vault, tmp_path)
    read: list[str] = []
    real_read = sessions.ClaudeReader.read
    monkeypatch.setattr(sessions.ClaudeReader, "read", lambda self: read.append(self.path.name) or real_read(self))
    server = left_alone(page)
    assert sorted(row["thread"] for row in server.ask("/api/active", {})[1]["threads"]) == ["thread-bakery", "thread-garden"]
    read.clear()
    status, again = server.ask("/api/active", {})
    assert status == 200 and len(again["threads"]) == 2
    assert sorted(read) == sorted(f"{session}.jsonl" for session in (page_world.GARDEN, page_world.BAKERY))


@pytest.mark.speed
def test_active_with_sixty_old_threads_bound_is_answered_in_no_time(vault, tmp_path, page, within, clock):
    bind_sixty_old_threads(vault, tmp_path)
    an_answer_costs_little(within, left_alone(page))


def summarise_run():
    from erudition import summarise

    return summarise.run


def test_the_background_refresh_gives_t3_codes_word_to_the_route(vault, tmp_path, page, clock):
    (tmp_path / "bin/t3-status").write_text("running", encoding="utf-8")
    (tmp_path / "bin/t3-pending").write_text("1", encoding="utf-8")
    server = page(t3_every=0.2)
    for _ in range(100):
        rows = {row["thread"]: row for row in server.ask("/api/active", {})[1]["threads"]}
        if rows and all(row["waiting_known"] for row in rows.values()):
            break
        time.sleep(0.1)
    assert {thread: (row["state"], row["waiting_known"]) for thread, row in rows.items()} == {
        "thread-garden": ("waiting", True), "thread-bakery": ("waiting", True)}
    assert rows["thread-garden"]["link"] == "https://app.t3.codes/threads/env-page/thread-garden"
    shown = [asked.read_text(encoding="utf-8") for asked in (tmp_path / "bin/t3-shown").iterdir()]
    assert set(filter(None, shown)) == {"thread-garden", "thread-bakery"}, "a file still empty is of an ask that has only begun"



def said_long_ago(status: str, pending: int = 0) -> threadpage.T3Said:
    """A word the background refresh kept a minute ago: stale by now."""
    return threadpage.T3Said(status=status, pending=pending, questions=(), link=None, at=time.monotonic() - 60)


@pytest.mark.parametrize("last, asked", [(said_long_ago("running", pending=1), True), (said_long_ago("running"), True),
                                         (said_long_ago("completed"), False)], ids=["waiting", "working", "idle"])
def test_a_thread_whose_last_word_was_waiting_or_working_is_asked_about_however_long_ago_it_wrote(vault, last, asked):
    """A thread waiting on a question writes nothing while it waits: past
    `t3_written` it is still asked about, so it stays in Waiting on you.
    `ask` stands in for T3 Code's `t3 thread show`."""
    garden = threadpage.lookup(vault, "thread-garden")
    assert garden is not None
    hours_ago = time.time() - 30 * 3600
    os.utime(garden.transcript, (hours_ago, hours_ago))
    told: list[str] = []
    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(),
                       lambda thread: told.append(thread) or said("running", pending=1))
    watch.kept["thread-garden"] = last
    watch.refresh()
    assert sorted(told) == (["thread-bakery", "thread-garden"] if asked else ["thread-bakery"])
    assert (watch.said("thread-garden") is not None) is asked


def watching(answers: dict[str, threadpage.T3Said | None], **limits) -> tuple[ui.T3Watch, list[str]]:
    """A watch over the world's threads and the list of whom it asked about,
    which the test empties. `answers` stands in for `t3 thread show`; a
    thread without one is done."""
    told: list[str] = []

    def ask(thread: str) -> threadpage.T3Said | None:
        told.append(thread)
        word = answers.get(thread, said())
        return dataclasses.replace(word, at=time.monotonic()) if word else None

    return ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(**{"t3_settles": 0, **limits}), ask), told


def round_of(watch: ui.T3Watch, told: list[str]) -> list[str]:
    told.clear()
    watch.refresh()
    return sorted(told)


def test_a_thread_that_is_done_is_asked_about_again_only_once_it_writes(vault):
    """Each ask starts a program for a second of processor time, and a day
    of delegates leaves a hundred threads that are done."""
    ui_world.let_the_clock_tick()
    watch, told = watching({})
    assert round_of(watch, told) == ["thread-bakery", "thread-garden"]
    assert round_of(watch, told) == round_of(watch, told) == []
    append(vault, "thread-garden", ASKED)
    assert round_of(watch, told) == ["thread-garden"]


def test_a_thread_that_wrote_just_before_it_was_asked_about_is_asked_about_again(vault):
    """T3 Code can still say done of a thread whose turn has just begun, and
    a turn can go on for long without writing."""
    def written(thread: str, ago: float) -> None:
        bound = threadpage.lookup(vault, thread)
        assert bound is not None
        os.utime(bound.transcript, (time.time() - ago,) * 2)

    answers: dict[str, threadpage.T3Said | None] = {}
    watch, told = watching(answers, t3_settles=60)
    written("thread-bakery", 600)
    written("thread-garden", 1)
    assert round_of(watch, told) == ["thread-bakery", "thread-garden"]
    answers["thread-garden"] = said("running")
    assert round_of(watch, told) == ["thread-garden"]
    word = watch.said("thread-garden")
    assert word is not None and threadpage.busy(word)
    del answers["thread-garden"]
    written("thread-garden", 600)
    assert round_of(watch, told) == ["thread-garden"] and round_of(watch, told) == []


@pytest.mark.parametrize("word", [said("running"), said("waiting"), said("completed", pending=1), None],
                         ids=["working", "waiting", "asking", "nothing said"])
def test_a_thread_that_may_change_without_writing_is_asked_about_each_round(vault, word):
    ui_world.let_the_clock_tick()
    watch, told = watching({"thread-garden": word})
    assert round_of(watch, told) == ["thread-bakery", "thread-garden"]
    assert round_of(watch, told) == round_of(watch, told) == ["thread-garden"]


@pytest.fixture
def later(monkeypatch) -> Callable[[float], None]:
    """Moves on by so many seconds the clock that Erudition tells an age by."""
    real, ahead = time.monotonic, [0.0]

    def moves(seconds: float) -> None:
        ahead[0] += seconds

    monkeypatch.setattr(time, "monotonic", lambda: real() + ahead[0])
    return moves


def test_a_done_threads_word_holds_until_it_writes_and_only_while_the_watch_looks(vault, later):
    """The word itself is too old each time: what holds it is that the round
    found the transcript as it was. A watch that has rested knows nothing of
    what was written since."""
    ui_world.let_the_clock_tick()
    watch, told = watching({})
    watch.refresh()
    for _ in range(2):
        later(ui.Limits.t3_stale + 1)
        assert watch.said("thread-garden") is None, "no round has looked since"
        assert round_of(watch, told) == [] and watch.said("thread-garden") is not None
    append(vault, "thread-garden", ASKED)
    watch.ask = lambda thread: None
    watch.refresh()
    assert watch.said("thread-garden") is None and watch.said("thread-bakery") is not None


def test_a_done_threads_word_is_asked_for_again_after_an_hour_and_holds_meanwhile(vault, later):
    ui_world.let_the_clock_tick()
    watch, told = watching({})
    watch.refresh()
    later(ui.Limits.t3_quiet + 1)
    kept_meanwhile = []
    answer, watch.ask = watch.ask, lambda thread: kept_meanwhile.append(watch.said(thread)) or answer(thread)
    assert round_of(watch, told) == ["thread-bakery", "thread-garden"]
    assert len(kept_meanwhile) == 2 and None not in kept_meanwhile


def test_the_first_round_asks_about_what_was_written_last_first(vault, tmp_path):
    planted = plant_threads(vault, tmp_path, 8)
    for n, thread in enumerate(planted):
        bound = threadpage.lookup(vault, thread)
        assert bound is not None
        os.utime(bound.transcript, (time.time() - 3600 * (n % 4 + 1), time.time() - 3600 * (n % 4 + 1)))
    watch, _ = watching({})
    asked = [bound.thread for bound, _ in watch._to_ask()]
    hours = [int(thread.removeprefix("thread-planted-")) % 4 for thread in asked if "planted" in thread]
    assert len(hours) == 8 and hours == sorted(hours)


def test_the_refresh_asks_forty_slow_threads_at_once_and_a_hanging_one_holds_up_none(vault, tmp_path):
    """`ask` stands in for `t3 thread show`: 0.2 s each, one that hangs. The
    open page's account's threads are asked about first: the first ones wait
    for each other, so a slow asker isn't overtaken by what was behind it."""
    plant_threads(vault, tmp_path, 40)
    binding = threadpage._file(vault, "thread-bakery", ".json")
    binding.write_text(json.dumps({**json.loads(binding.read_text(encoding="utf-8")), "at": "2099-01-01T00:00:00+00:00"}),
                       encoding="utf-8")
    hangs, told, at_once = threading.Event(), [], threading.Event()

    def ask(thread: str) -> threadpage.T3Said | None:
        told.append(thread)
        if len(told) >= ui.T3_ASKS_AT_ONCE:
            at_once.set()
        at_once.wait(ui_world.PATIENT)
        if thread == "thread-planted-7":
            hangs.wait(60)
            return None
        time.sleep(0.2)
        return said("running")

    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(), ask)
    watch.asked("acme")
    refresh = threading.Thread(target=watch.refresh, daemon=True)
    started = time.perf_counter()
    refresh.start()
    try:
        while len(watch.kept) < 41 and time.perf_counter() - started < ui.Limits().t3_stale:
            time.sleep(0.05)
        took = time.perf_counter() - started
    finally:
        hangs.set()
    refresh.join(5)
    assert len(watch.kept) == 41 and "thread-planted-7" not in watch.kept and took < 6, f"{took:.1f} s"
    assert not refresh.is_alive() and "thread-bakery" in told[:ui.T3_ASKS_AT_ONCE]


@pytest.fixture
def opened(monkeypatch) -> list[str]:
    """Which transcripts were read from their start, by the session's last digits."""
    names: list[str] = []
    real = sessions.ClaudeCode.open

    def noted(self, transcript: Path) -> sessions.ClaudeReader:
        names.append(transcript.stem[-2:])
        return real(self, transcript)

    monkeypatch.setattr(sessions.ClaudeCode, "open", noted)
    return names


def test_however_many_threads_are_listed_each_is_read_from_its_start_once(vault, tmp_path, monkeypatch, opened):
    """A day of delegates lists more threads than are kept when nobody lists
    them, and each account's page lists its own. Reading them all again took
    seconds at every question, so a new thread came late."""
    monkeypatch.setattr(threadpage, "READERS_KEPT", 4)
    planted = plant_threads(vault, tmp_path, 9)
    threads, now = threadpage.Threads(ui_world.config()), last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    acme = access.AccountView("acme", access.load_lock(vault), vault)

    def listed(view: access.AccountView | None, now: dt.datetime = now) -> int:
        return len(threads.active(view, threadpage.DEFAULTS, now, {}.get))

    assert (listed(None), listed(acme)) == (11, 1)
    opened.clear()
    for thread in (planted[0], planted[8]):
        append(vault, thread, ASKED)
        assert (listed(None), listed(acme)) == (11, 1)
    assert opened == []
    for thread in planted:
        assert threads.session(thread, None) is not None
    assert opened == []


def test_a_day_of_threads_isnt_kept_once_none_is_listed(vault, tmp_path, monkeypatch):
    monkeypatch.setattr(threadpage, "READERS_KEPT", 4)
    planted = plant_threads(vault, tmp_path, 9)
    threads, now = threadpage.Threads(ui_world.config()), last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    assert len(threads.active(None, threadpage.DEFAULTS, now, {}.get)) == 11 and len(threads._readers) == 11
    for thread in (*planted, "thread-garden", "thread-bakery"):
        bound = threadpage.lookup(vault, thread)
        assert bound is not None
        os.utime(bound.transcript, (now.timestamp(),) * 2)
    assert threads.active(None, threadpage.DEFAULTS, now + dt.timedelta(days=1), {}.get) == []
    for thread in planted:
        assert threads.session(thread, None) is not None
    assert len(threads._readers) == 4


@pytest.mark.parametrize("hours, lined_up", [(20, True), (30, False)], ids=["the round has it last in line", "the round leaves it out"])
def test_a_thread_with_news_is_asked_about_before_the_rest_of_the_round(vault, tmp_path, hours, lined_up):
    """A server that just started asks about a day of threads first, for ten
    seconds and more, and a question of the page waits for the news."""
    planted = plant_threads(vault, tmp_path, 8)
    append(vault, "thread-garden", ASKED)
    garden = threadpage.lookup(vault, "thread-garden")
    assert garden is not None
    os.utime(garden.transcript, (time.time() - hours * 3600,) * 2)
    let_go, told = threading.Semaphore(0), []

    def ask(thread: str) -> threadpage.T3Said | None:
        told.append(thread)
        let_go.acquire(timeout=30)
        return said("running")

    def has_told(count: int) -> bool:
        until = time.monotonic() + 10
        while len(told) < count and time.monotonic() < until:
            time.sleep(0.01)
        return len(told) == count

    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(), ask)
    refresh = threading.Thread(target=watch.refresh, daemon=True)
    refresh.start()
    try:
        assert has_told(ui.T3_ASKS_AT_ONCE)
        assert "thread-garden" not in told and ("thread-garden" in watch.asking) is lined_up
        stamp = changes.stamp(garden.transcript)
        assert stamp is not None
        watch.follow(garden, stamp, lambda: watch.threads._record(garden))
        (thread, answered), = watch.ask_at_once(None)
        let_go.release()
        assert has_told(ui.T3_ASKS_AT_ONCE + 1)
        assert (thread, told[-1]) == ("thread-garden", "thread-garden")
        assert watch.ask_at_once(None) == [(thread, answered)] and not answered.is_set()
    finally:
        let_go.release(40)
    refresh.join(10)
    assert not refresh.is_alive() and answered.wait(5) and sorted(told) == sorted({*planted, "thread-bakery", "thread-garden"})


@pytest.mark.parametrize("known", [False, True], ids=["T3 Code said nothing of it yet", "T3 Code spoke of it before"])
def test_a_turn_that_ended_goes_ahead_of_the_round_only_when_t3_codes_word_is_old(vault, tmp_path, known):
    """Every thread of a day shows a turn that ended to a server that just
    started: were each news, a question would wait behind all of them."""
    plant_threads(vault, tmp_path, 8)
    ended = {"type": "assistant", "uuid": "u-done", "timestamp": "2026-03-10T08:01:00.000Z", "message": {
        "model": page_world.MODEL, "stop_reason": "end_turn", "content": [{"type": "text", "text": "Done."}], "usage": {"input_tokens": 57_000}}}
    append(vault, "thread-garden", ended)
    garden = threadpage.lookup(vault, "thread-garden")
    assert garden is not None
    let_go = threading.Event()
    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(), lambda thread: let_go.wait(30) and None)
    if known:
        watch.kept["thread-garden"] = said("running")
    with watch.lock:
        watch._line_up("thread-garden", ui._ROUND)
    stamp = changes.stamp(garden.transcript)
    assert stamp is not None
    watch.follow(garden, stamp, lambda: watch.threads._record(garden))
    try:
        assert [thread for thread, _ in watch.ask_at_once(None)] == ["thread-garden"] * known
    finally:
        let_go.set()


def test_a_refresh_that_fails_leaves_the_watch_running_and_says_so(vault, monkeypatch, capsys):
    """`ask` stands in for `t3 thread show`; the first look for threads to
    ask about fails as a vault being rewritten under it would."""
    looks = []
    real = threadpage.Threads.to_watch

    def to_watch(self, *args):
        looks.append(1)
        if len(looks) == 1:
            raise OSError("WATCH-broke-5c1e")
        return real(self, *args)

    monkeypatch.setattr(threadpage.Threads, "to_watch", to_watch)
    asked = threading.Event()
    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(t3_every=0.05),
                       lambda thread: asked.set() or said("running"))
    watch.asked()
    try:
        assert asked.wait(5) and watch.worker is not None and watch.worker.is_alive()
    finally:
        watch.stop()
    told = capsys.readouterr().err
    assert "failed (OSError)" in told and "WATCH-broke-5c1e" not in told



def test_a_watch_that_begins_late_starts_with_one_round_however_often_it_was_asked_for(vault, monkeypatch):
    """Each round starts a program for every thread that works."""
    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(), lambda thread: said("running"))
    begins, rounds, run, refresh = threading.Event(), [], watch._run, watch.refresh
    monkeypatch.setattr(watch, "_run", lambda: begins.wait(60) and run())
    monkeypatch.setattr(watch, "refresh", lambda: (refresh(), rounds.append(1)))
    watch.asked()
    watch.asked()
    begins.set()
    try:
        ui_world.until(lambda: rounds)
        time.sleep(0.3)
        assert len(rounds) == 1
    finally:
        watch.stop()
    ui_world.until(lambda: not watch.worker.is_alive())


def test_a_failure_that_lasts_is_said_once_and_again_after_a_round_that_worked(vault, monkeypatch, capsys):
    """Rounds 1-4 fail, 5 works, 6-7 fail, then it works: two lines, not six."""
    looks = []
    real = threadpage.Threads.to_watch

    def to_watch(self, *args):
        looks.append(1)
        if len(looks) in (1, 2, 3, 4, 6, 7):
            raise OSError("broke")
        return real(self, *args)

    monkeypatch.setattr(threadpage.Threads, "to_watch", to_watch)
    watch = ui.T3Watch(threadpage.Threads(ui_world.config()), ui.Limits(t3_every=0.02), lambda thread: said("running"))
    watch.asked()
    try:
        for _ in range(500):
            if len(looks) >= 9:
                break
            time.sleep(0.01)
    finally:
        watch.stop()
    assert len(looks) >= 9
    assert capsys.readouterr().err.count("failed (OSError)") == 2

def home_of(vault, view=None, live: home.Live | None = None) -> dict:
    seen = home.SeenStore(vault, view.account if view else "personal")
    return home.build(ui_world.config(), ui_world.NOW, seen, view, live or home.Live())


def test_waiting_caps_drafts_at_five_with_their_total(vault):
    drafts = "".join(f"- [[Garden]] Draft number {n} (auto:session) ^p{n:02}\n" for n in range(46))
    ui_world.daily(vault, "2026-03-09", "- [[Garden]] Watered (manual)\n", drafts)
    waiting = home_of(vault)["waiting"]
    assert [item["kind"] for item in waiting["items"]].count("draft") == 5
    assert waiting["totals"]["draft"] == 48 and waiting["total"] == sum(waiting["totals"].values())


RANK = ["question", "error", "check", "access", "blocked", "machine", "draft"]


def test_waiting_is_ordered_by_kind_and_keeps_every_source(vault):
    row = {"thread": "thread-garden", "title": "Plan the beds", "state": "waiting", "link": "https://app.t3.codes/threads/e/g",
           "project": {"letter": "G", "name": "Garden", "path": "01-Projects/Garden/Garden.md"}}
    (vault / "Daily/2026-03-04.md").write_bytes(b"\xff\xfe not text")
    found = home_of(vault, live=home.Live(rows=[row], questions={"thread-garden": "Which bed?"}))["waiting"]
    kinds = [item["kind"] for item in found["items"]]
    assert kinds == sorted(kinds, key=RANK.index) and set(kinds) == set(RANK)
    assert found["items"][0] == {"kind": "question", "title": "Plan the beds is waiting on your answer", "question": "Which bed?",
                                 "thread": "thread-garden", "link": "https://app.t3.codes/threads/e/g", "project": "Garden"}
    assert {item["project"] for item in found["items"] if item["kind"] in ("blocked", "draft")} <= {"Bakery", "Garden"}
    assert all("project" in item for item in found["items"] if item["kind"] in ("blocked", "draft"))


def test_the_rail_of_a_work_account_holds_its_own_projects_and_machines(vault):
    rows = [{"thread": "thread-bakery", "state": "working", "machine": "my-laptop", "near": True,
             "project": {"letter": "B", "name": "Bakery", "path": "01-Projects/Bakery/Bakery.md"}}]
    rail = home_of(vault, acme_view(vault), home.Live(rows=rows, memories=[memory(f"m{n}", ui_world.NOW - dt.timedelta(days=30)) for n in range(3)]))["rail"]
    assert rail["projects"] == [{"letter": "B", "name": "Bakery", "path": "01-Projects/Bakery/Bakery.md",
                                 "threads": "1 thread working", "done": 1, "total": 3}]
    assert [(m["name"], m["this_machine"], m["threads"]) for m in rail["machines"]] == [("my-laptop", True, 1), ("desk-pc", False, None)]
    assert rail["account"] == {"vault": "my-vault", "name": "acme", "reads": 1}
    counts = rail["counts"]
    assert (counts["memories"], counts["near"], counts["log_today"]) == (3, 1, 3)
    assert counts["waiting"] == home_of(vault, acme_view(vault))["waiting"]["total"]
    personal = home_of(vault)["rail"]
    assert [p["name"] for p in personal["projects"]] == ["Bakery", "Garden"] and personal["account"]["reads"] is None
    assert sorted(m["name"] for m in personal["machines"]) == ["attic", "desk-pc", "my-laptop", "old-pc"]


def memory(title: str, modified: dt.datetime, created: str | None = None) -> dict:
    """A memory as `memories.Memories.listing` gives it."""
    front = f"name: {title}\n" + (f"created: {created}\n" if created else "")
    return {"id": f"id-{title}", "title": title, "where": "vault", "account": "personal", "text": f"---\n{front}---\n\nx\n",
            "modified": modified.astimezone(dt.timezone.utc).isoformat(timespec="seconds")}


def new_of(vault, live: home.Live, view=None) -> tuple[int, list[dict]]:
    document = home_of(vault, view, live)
    return document["rail"]["counts"]["new"], home.new_since(ui_world.config(), ui_world.NOW, view, live)["items"]


def test_without_a_mark_what_came_in_the_last_seven_days_is_new(vault):
    mems = [memory("Fresh", ui_world.NOW - dt.timedelta(days=6)), memory("Stale", ui_world.NOW - dt.timedelta(days=8)),
            memory("Backdated", ui_world.NOW, created="2026-02-01")]
    count, items = new_of(vault, home.Live(memories=mems))
    assert [(item["kind"], item["title"]) for item in items] == [("decision", "prices in one table."), ("memory", "Fresh")]
    assert count == 2 and items[0] == {"kind": "decision", "title": "prices in one table.", "path": BAKERY, "project": "Bakery", "at": "2026-03-09",
                                       "id": id_of(BAKERY, "2026-03-09: prices in one table."), "aside": None, "why": None, "beat": None}


def id_of(rel: str, line: str) -> str:
    return hashlib.sha256(f"{rel}\n{line}".encode()).hexdigest()[:16]


def decides(vault, lines: list[str], rel: str = GARDEN) -> None:
    ui_world.write(vault, rel, "---\ntype: project\n---\n\n## Decisions\n" + "".join(f"- {line}\n" for line in lines))


@pytest.mark.parametrize("rel", [GARDEN, "01-Projects/Garden/Garden Decisions.md"])
def test_what_is_new_and_the_projects_page_say_the_same_of_each_decision(vault, rel):
    """Of every form that a line can have, in the note and in one its
    decisions spilled to. A line without a day is on the page alone, whole."""
    decides(vault, [])
    decides(vault, [line for line, _ in WRITTEN.values()], rel)
    new = [item for item in new_of(vault, home.Live(marked=ui_world.NOW - dt.timedelta(days=30)))[1] if item["project"] == "Garden"]
    shown = project.decisions(ui_world.config(), GARDEN, None)["items"]
    assert {item["id"]: (item["at"], item["aside"], item["title"], item["why"], item["beat"]) for item in new} == {
        item["id"]: (item["date"], item["aside"], item["decision"], item["why"], item["beat"]) for item in shown if item["date"]}
    assert {item["id"]: item["line"] or item["date"] for item in shown} == {id_of(rel, line): parts[0] or line for line, parts in WRITTEN.values()}
    assert {(item["path"], item.get("side", False)) for item in new} == {(rel, rel != GARDEN)}


@pytest.mark.parametrize("count", [0, 12, 13, 51, 200, 250])
def test_two_hundred_new_ones_are_listed_and_all_are_counted(vault, count):
    (vault / BAKERY).unlink()
    decides(vault, [f"2026-03-0{4 + n % 5}: Number {n} of them. Why: it is shorter." for n in range(count)])
    new = home.new_since(ui_world.config(), ui_world.NOW, None, home.Live())
    assert (len(new["items"]), new["total"]) == (min(count, 200), count)
    days = [item["at"] for item in new["items"]]
    assert days == sorted(days, reverse=True) and len({item["id"] for item in new["items"]}) == len(days)


@pytest.mark.parametrize("words, fewest, most", [(20, 200, 200), (120, 75, 100)])
def test_what_is_new_stays_under_100_kb_however_long_the_lines_are(vault, words, fewest, most):
    """Then fewer are named, the newest, and the others are counted."""
    lines = [f"2026-03-0{4 + n % 5}: Number {n}. Why: {'naïve ' * words}. Beat: {'other ' * (words // 4)}." for n in range(250)]
    decides(vault, lines)
    new = home.new_since(ui_world.config(), ui_world.NOW, None, home.Live())
    whole = home.new_since(ui_world.config(), ui_world.NOW, None, home.Live(marked=ui_world.NOW - dt.timedelta(days=2, hours=9)))
    assert new["total"] == 251 and whole["total"] == 51 == len(whole["items"])
    assert fewest <= len(new["items"]) <= most and new["items"][:51] == whole["items"]
    assert len(json.dumps(new, ensure_ascii=False).encode()) < 100_000


def test_one_new_decision_is_listed_whatever_its_length(vault):
    decides(vault, ["2026-03-10: " + "long " * 30_000])
    new = home.new_since(ui_world.config(), ui_world.NOW, None, home.Live())
    assert [item["at"] for item in new["items"]] == ["2026-03-10"] and new["total"] == 2


def test_a_decision_dated_today_and_one_in_a_spill_note_count_after_the_mark(vault):
    """Also one under another item, which the project's page leaves out."""
    ui_world.write(vault, "01-Projects/Garden/Garden Decisions.md", "# Garden decisions\n\n- Beds\n  - 2026-03-10: raised beds, they drain.\n")
    marked = ui_world.NOW.replace(hour=0)
    count, items = new_of(vault, home.Live(marked=marked))
    assert [(item["title"], item["project"], item["side"]) for item in items] == [("raised beds, they drain.", "Garden", True)] and count == 1
    assert new_of(vault, home.Live(marked=marked), acme_view(vault)) == (0, [])


def test_a_decision_shown_when_marked_is_no_longer_new_but_a_memory_saved_after_the_list_is(vault):
    """A decision has only a day, so the mark keeps the newest decision day
    the page showed: decisions through that day are seen, memories after
    the shown memory's time are still new."""
    ui_world.write(vault, "01-Projects/Garden/Garden Decisions.md", "# Garden decisions\n\n- 2026-03-10: raised beds, they drain.\n")
    shown = ui_world.NOW - dt.timedelta(hours=2)
    store = home.MarkStore(vault, "personal")
    store.mark(shown, ui_world.NOW, decided=dt.date(2026, 3, 10))
    later = memory("Later", ui_world.NOW - dt.timedelta(hours=1))
    count, items = new_of(vault, home.Live(memories=[later], marked=store.read(), decided=store.decided()))
    assert [(item["kind"], item["title"]) for item in items] == [("memory", "Later")] and count == 1


def test_the_decided_day_never_moves_backwards_and_a_mark_without_it_keeps_it(vault):
    store = home.MarkStore(vault, "personal")
    assert store.decided() is None
    store.mark(ui_world.NOW, ui_world.NOW, decided=dt.date(2026, 3, 10))
    store.mark(ui_world.NOW, ui_world.NOW, decided=dt.date(2026, 3, 1))
    store.mark(ui_world.NOW, ui_world.NOW)
    assert store.decided() == dt.date(2026, 3, 10)


@pytest.mark.parametrize("saved_after", [dt.timedelta(hours=-1), dt.timedelta(days=2)])
def test_a_memory_created_on_a_day_alone_is_seen_once_marked(vault, saved_after):
    """`created:` with no time gets a moment (the file's, or the day's end
    when the file was saved later), so the page sends it as the mark like
    any memory and the server clears it."""
    created = (ui_world.NOW - dt.timedelta(days=2) * (saved_after.days > 0)).date().isoformat()
    dated = memory("Dated", ui_world.NOW + saved_after * (saved_after.days < 0), created=created)
    item, = [item for item in new_of(vault, home.Live(memories=[dated]))[1] if item["title"] == "Dated"]
    at = dt.datetime.fromisoformat(item["at"])
    assert at.tzinfo is not None and at.date().isoformat() == created
    store = home.MarkStore(vault, "personal")
    store.mark(at, ui_world.NOW)
    marked = home.Live(memories=[dated], marked=store.read(), decided=store.decided())
    assert [item["title"] for item in new_of(vault, marked)[1] if item["kind"] == "memory"] == []


def test_a_day_alone_ends_in_the_servers_own_zone(vault):
    """West of UTC, a memory saved in the evening with `created:` that day,
    after all was marked as seen earlier that evening, is still new: the
    day ends at the server's local midnight, not UTC's."""
    west = dt.timezone(dt.timedelta(hours=-8))
    marked = dt.datetime(2026, 3, 10, 19, 0, tzinfo=west)
    saved = memory("Evening", dt.datetime(2026, 3, 10, 20, 0, tzinfo=west), created="2026-03-10")
    item = home._new_memory(saved, west)
    assert home._after(item["at"], marked), item["at"]
    assert dt.datetime.fromisoformat(home._new_memory(memory("Later", dt.datetime(2026, 3, 12, 9, 0, tzinfo=west),
                                                                created="2026-03-10"), west)["at"]) == dt.datetime(2026, 3, 10, 23, 59, 59, tzinfo=west)


def test_marking_seen_stores_the_shown_moment_never_later_than_now(vault):
    store = home.MarkStore(vault, "personal")
    assert store.read() is None
    later = ui_world.NOW + dt.timedelta(days=2)
    assert store.mark(later, ui_world.NOW) == ui_world.NOW == store.read()
    assert json.loads((vault / ".erudition/ui-marked.json").read_text(encoding="utf-8")) == {"marked_at": ui_world.NOW.isoformat()}
    earlier = ui_world.NOW - dt.timedelta(hours=1)
    home.MarkStore(vault, "acme").mark(earlier, ui_world.NOW)
    assert (store.read(), home.MarkStore(vault, "acme").read()) == (ui_world.NOW, earlier)
    assert (vault / ".erudition/ui-marked-acme.json").is_file() and not list((vault / ".erudition").glob("ui-seen*.json"))


def test_a_mark_never_moves_backwards(vault):
    store = home.MarkStore(vault, "personal")
    store.mark(ui_world.NOW, ui_world.NOW)
    assert store.mark(ui_world.NOW - dt.timedelta(hours=1), ui_world.NOW) == ui_world.NOW == store.read()
    later = ui_world.NOW + dt.timedelta(minutes=5)
    assert store.mark(later, later + dt.timedelta(minutes=1)) == later == store.read()


def test_two_marks_at_once_never_move_it_backwards(vault, monkeypatch):
    """Two pages mark at the same moment, as `/api/seen` runs each request on
    its own thread. The barrier lets both read before either writes, when
    nothing keeps them apart; the earlier mark's write is made to land last."""
    store = home.MarkStore(vault, "personal")
    earlier, later = ui_world.NOW - dt.timedelta(hours=1), ui_world.NOW
    both_read = threading.Barrier(2, timeout=1)
    read, write = home.MarkStore.read, home.dailynote.write_atomic

    def read_together(self):
        found = read(self)
        with contextlib.suppress(threading.BrokenBarrierError):
            both_read.wait()
        return found

    def earlier_lands_last(vault_, path, text):
        if earlier.isoformat() in text:
            time.sleep(0.3)
        return write(vault_, path, text)

    monkeypatch.setattr(home.MarkStore, "read", read_together)
    monkeypatch.setattr(home.dailynote, "write_atomic", earlier_lands_last)
    marks = [threading.Thread(target=store.mark, args=(at, ui_world.NOW)) for at in (earlier, later)]
    for one in marks:
        one.start()
    for one in marks:
        one.join(5)
    monkeypatch.undo()
    assert store.read() == later


def test_a_crash_between_the_temp_file_and_the_rename_leaves_the_old_mark(vault, monkeypatch):
    store = home.MarkStore(vault, "personal")
    store.mark(ui_world.NOW - dt.timedelta(days=1), ui_world.NOW)

    def crash(*args, **kwargs):
        raise OSError("power cut")

    monkeypatch.setattr("os.replace", crash)
    with pytest.raises(OSError):
        store.mark(ui_world.NOW, ui_world.NOW)
    monkeypatch.undo()
    assert store.read() == ui_world.NOW - dt.timedelta(days=1)


def test_seen_sets_the_mark_and_a_memory_saved_after_it_is_new(vault, page, clock):
    server = page()
    count = lambda: server.ask("/api/home")[1]["rail"]["counts"]["new"]  # noqa: E731
    before = count()
    assert before > 0
    assert server.ask("/api/memories", {})[1]["new"]["marked_at"] is None
    assert server.ask("/api/memories", {})[1]["new"]["days"] == home.NEW_DAYS
    shown = dt.datetime.now(dt.timezone.utc).isoformat()
    status, said = server.ask("/api/seen", {"at": shown})
    assert status == 200
    assert count() == 0 and server.ask("/api/memories", {})[1]["new"] == {
        "state": "ok", "message": None, "fix": None, "items": [], "total": 0, "marked_at": said["marked_at"], "days": home.NEW_DAYS}
    time.sleep(1.1)
    ui_world.write(vault, "Memory/later.md", "---\nname: Saved later\ndescription: After the mark.\n---\n\nNew.\n")
    assert count() == 1
    assert [item["title"] for item in server.ask("/api/memories", {})[1]["new"]["items"]] == ["Saved later"]
    acme = page("acme")
    assert [item["title"] for item in acme.ask("/api/memories", {})[1]["new"]["items"]] == ["Deploying the shop", "prices in one table."]
    assert acme.ask("/api/home")[1]["rail"]["counts"]["new"] == 2
    assert home.MarkStore(vault, "acme").read() is None
    for wrong in ({}, {"at": "yesterday"}, {"at": "2026-03-10T09:00:00"}):
        assert server.ask("/api/seen", wrong)[0] == 400



def test_the_rails_poll_records_no_visit_and_a_load_does(vault, page):
    """The rail asks `/api/home?poll=1` every 30 s; only a load of the page
    is a visit that moves what the Log shows as new."""
    server, seen = page(), vault / ".erudition/ui-seen.json"
    status, polled = server.ask("/api/home?poll=1")
    assert status == 200 and polled["rail"]["state"] == "ok" and not seen.exists()
    assert server.ask("/api/home")[0] == 200
    visited = seen.read_bytes()
    assert server.ask("/api/home?poll=1")[0] == 200 and seen.read_bytes() == visited
    assert server.ask("/api/home")[0] == 200 and seen.read_bytes() != visited


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_home_tells_a_threads_project_that_couldnt_be_found_as_active_does(vault, page, clock, monkeypatch, account):
    def lost(*args, **kwargs):
        raise ValueError("PERSONAL-lost-7f3a")

    monkeypatch.setattr(threadpage, "projectnote", SimpleNamespace(**{**vars(projectnote), "project_of": lost}))
    server = page(account)
    rail, active = server.ask("/api/home")[1]["rail"], server.ask("/api/active", {})[1]
    assert rail["state"] == "ok" and rail["problems"] == active["problems"]
    said = "PERSONAL-lost-7f3a" if account == "personal" else home.where_the_error_is("acme")
    assert active["problems"] == [{"part": "project", "message": said}]


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_memories_list_with_no_project_when_a_folders_project_cant_be_found(vault, page, monkeypatch, account):
    def lost(*args, **kwargs):
        raise ValueError("PERSONAL-lost-7f3a")

    for folder in (".claude/projects/-code-garden", ".claude-acme/projects/-code-shop"):
        ui_world.write(personal_config_dir().parent, f"{folder}/s.jsonl", json.dumps({"cwd": str(vault.parent / "code/Garden")}) + "\n")
    monkeypatch.setattr(projectnote, "project_of", lost)
    status, answer = page(account).ask("/api/memories", {})
    assert status == 200 and answer["memories"] and {memory["project"] for memory in answer["memories"]} == {None}
    said = "PERSONAL-lost-7f3a" if account == "personal" else home.where_the_error_is("acme")
    assert answer["problems"] == [{"part": "project", "message": said}]


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("broken", ["manifest", "interface"])
def test_memories_list_when_what_is_new_cant_be_read_and_say_so_in_its_own_part(vault, page, account, broken):
    if broken == "manifest":
        (vault / "System/machines.toml").write_text('[notes]\ninterface = "broken\n', encoding="utf-8")
    else:
        (vault / "System/note-interface.toml").write_text("[folders\n", encoding="utf-8")
    status, answer = page(account).ask("/api/memories", {})
    assert status == 200 and answer["memories"]
    assert answer["new"]["state"] == "error" and answer["new"]["items"] == [] and answer["new"]["message"]
    if account == "acme":
        assert answer["new"]["message"] == home.where_the_error_is("acme")


def test_a_broken_manifest_fails_panels_and_projects_not_the_page(vault, page, clock):
    (vault / "System/machines.toml").write_text('[notes]\ninterface = "broken\n', encoding="utf-8")
    server = page("acme")
    status, document = server.ask("/api/home")
    assert status == 200 and document["rail"]["state"] == "error" and document["waiting"]["state"] == "error"
    status, answer = server.ask("/api/active", {})
    assert status == 200 and [row["project"] for row in answer["threads"]] == [None]
    assert answer["problems"] == [{"part": "project", "message": home.where_the_error_is("acme")}]


SHAPES = ["v17/evidence/page-data.md", "v25/evidence/memories-reader.md"]


def examples() -> dict[str, object]:
    """Each example of the shapes files, cut from the page fixtures."""
    visits = {viewer: json.loads((Path(__file__).parent / f"fixtures/page/{viewer}.json").read_text(encoding="utf-8"))
              for viewer in ("personal", "acme")}

    def answer(viewer: str, route: str, n: int = 0, **request: object) -> dict:
        found = [step for step in visits[viewer] if step["route"] == route and all(
            step.get("request", {}).get(key) == value for key, value in request.items())]
        return found[n]["answer"]

    document = answer("personal", "POST /api/thread", thread="thread-garden")
    parts = answer("personal", "POST /api/split", thread="thread-garden")["split"]["parts"]
    last_home = [step["answer"] for step in visits["personal"] if step["route"] == "GET /api/home"][-1]
    return {
        "a thread row": answer("personal", "POST /api/active")["threads"][0],
        "the thread document's new keys": {
            **{key: document[key] for key in ("thread_state", "waiting_known", "link", "waiting", "near", "frees", "turns_left")},
            "context": {"groups": document["context"]["groups"]}},
        "a part of the split": next(part for part in parts if part["name"] == "MCP tools"),
        "rail": last_home["rail"],
        "waiting on you": answer("acme", "GET /api/home")["waiting"],
        "about": last_home["about"],
        "new since the mark": answer("personal", "POST /api/memories")["new"],
        "seen": {"request": {"at": "2026-03-10T09:00:00+01:00"}, "answer": answer("personal", "POST /api/seen")},
    }


@pytest.mark.texts
def test_each_example_in_the_shapes_file_comes_from_the_fixtures():
    """`PAGE_FIXTURES=write` writes them in, after the fixtures."""
    shape_files.hold(SHAPES, examples())


def test_a_project_folders_memories_carry_the_project_its_sessions_work_on(vault, page):
    """Memories group by project (11's critic): a project folder's memories
    carry the project its sessions' repo is mapped to, read for the viewer;
    the vault's and a repo with no project carry none."""
    folders = vault.parent / "home/.claude-acme/projects"
    (folders / "-code-shop" / f"{page_world.BAKERY}.jsonl").write_bytes((folders / "-code" / f"{page_world.BAKERY}.jsonl").read_bytes())
    bakery = {"letter": "B", "name": "Bakery", "path": "01-Projects/Bakery/Bakery.md"}
    for account in ("personal", "acme"):
        found = {memory["title"]: memory["project"] for memory in page(account).ask("/api/memories", {})[1]["memories"]}
        assert found["Deploying the shop"] == bakery, account
    assert found == {"Deploying the shop": bakery}
    found = {memory["title"]: memory["project"] for memory in page().ask("/api/memories", {})[1]["memories"]}
    assert found["Garden tools"] is None and found["Writing style"] is None


def test_a_rows_bar_keeps_its_colours_as_the_thread_grows_until_it_compacts(vault):
    """The setup a split measures changes only with a compaction or a new
    model, so Home keeps a split the thread has outgrown; the thread page
    still asks again (D6)."""
    split_of(vault, "thread-garden")
    append(vault, "thread-garden", {**ASKED, "message": {**ASKED["message"], "content": [{"type": "text", "text": "More."}],
                                                           "usage": {"input_tokens": 190_000}}})
    now = last_write(vault, "thread-garden") + dt.timedelta(minutes=1)
    garden = active(vault, now, {"thread-garden": said("running")})[0]
    assert garden["tokens"] == 190_000
    assert garden["groups"] and sum(garden["groups"].values()) == garden["tokens"]


def test_a_listed_thread_with_no_split_gets_one_in_the_background(vault, page, clock):
    """D6: every listed thread's bar is coloured, the thread page opened or
    not. The program's `/context` is the world's stand-in `claude`."""
    server = page(t3_every=3600)
    assert {row["thread"]: row["groups"] for row in server.ask("/api/active", {})[1]["threads"]}["thread-bakery"] is None
    for _ in range(100):
        rows = server.ask("/api/active", {})[1]["threads"]
        if all(row["groups"] for row in rows):
            break
        time.sleep(0.1)
    assert all(row["groups"] and sum(row["groups"].values()) == row["tokens"] for row in rows)


def test_what_claude_code_attaches_mid_thread_is_grouped_as_the_setup_it_repeats():
    """T3: a skill list and CLAUDE.md are Memory, server instructions and
    deferred tools Connected servers, the environment System; only the rest
    of what is attached is Tool results."""
    split = sessions.Split(1_000, 10_000, [{"name": "System prompt", "group": "setup", "tokens": 100},
                                           {"name": "Messages", "group": "conversation", "tokens": 900}])
    items = [{"kind": kind, "tokens": size} for kind, size in (
        ("prompt", 100), ("tool", 100), ("skill_text", 200), ("memory_text", 100), ("server_text", 300), ("setup_text", 100))]
    assert threadpage.groups(1_000, split, items) == {
        "conversation": 100, "tools": 100, "servers": 300, "memory": 300, "system": 200}
    assert [threadpage.item_group({"kind": kind}) for kind in ("skill_text", "server_text", "setup_text", "other")] == [
        "memory", "servers", "system", "tools"]


def test_items_an_account_sees_without_their_text_are_one_row(vault):
    """An account's page drops what a command said; the commands it can't
    tell apart, the world's two and these three, are summed, not listed as
    rows of the same name."""
    calls = [("git status", 47_000), ("git log", 48_000), ("uv run pytest", 49_000)]
    lines = []
    for n, (command, tokens) in enumerate(calls):
        lines += [{"type": "assistant", "timestamp": f"2026-03-10T08:0{n}:00.000Z", "message": {"model": page_world.MODEL, "content": [
                      {"type": "tool_use", "id": f"toolu_b{n}", "name": "Bash", "input": {"command": command}}],
                      "usage": {"input_tokens": tokens}}},
                  {"type": "user", "timestamp": f"2026-03-10T08:0{n}:30.000Z", "message": {"content": [
                      {"type": "tool_result", "tool_use_id": f"toolu_b{n}", "content": "x" * 400}]}}]
    lines.append({"type": "assistant", "timestamp": "2026-03-10T08:09:00.000Z", "message": {
        "model": page_world.MODEL, "content": [{"type": "text", "text": "Done."}], "usage": {"input_tokens": 50_000}}})
    append(vault, "thread-bakery", *lines)
    document = threadpage.Threads(ui_world.config()).document("thread-bakery", acme_view(vault), ui_world.NOW)
    bash = [item for item in document["context"]["messages"]["items"] if item["name"] == "Bash"]
    assert [(item.get("target"), item["times"]) for item in bash] == [(None, 5)]
