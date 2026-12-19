"""What v17's page reads that 0.17 didn't give (erudition/threadpage.py,
erudition/home.py, erudition/ui.py): active threads and their state, the
five context groups, the rail, Waiting on you, the settings keys and the
mark of what is new. The routes' whole answers are in
tests/fixtures/page/; the account sweep is tests/test_canary_v6.py."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import sys
import threading
import time

import pytest

import page_world
import ui_world
from erudition import access, sessions, threadpage, ui
from erudition.access import personal_config_dir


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
    stand-in that prints nothing; no sync runs."""

    def __init__(self, account: str = "personal", **limits: float):
        self.server = ui.Server(ui_world.config(), ui.Limits(**limits), (sys.executable, "-c", "print('{}')"))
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


@pytest.mark.parametrize("thread, accepted", [
    ("thread:delegated-task:command%3Amcp%3A" + "a1b2c3%3A" * 20, True), ("mcp:e0340701-cff5-4791-9d89-4dbe87e69140", True),
    ("02297d24-7428-4171-99f1-76a83385943f", True), ("thread:../../etc", False), ("thread:a/b", False), ("a\\b", False),
    ("-flag", False), ("%2e%2e", False)])
def test_t3_codes_delegated_thread_ids_are_asked_about_and_no_path_is(tmp_path, monkeypatch, thread, accepted):
    page_world.fake_t3(tmp_path / "bin", monkeypatch)
    assert (threadpage.t3_thread(thread) is not None) is accepted


DEFERRED = page_world.CONTEXT.replace("| MCP tools | 2.1k | 1.1% |", "| MCP tools | 766 | 0.4% |\n| MCP tools (deferred) | 19k | 9.5% |").replace(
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
    servers = 766 if context == DEFERRED else 2100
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
