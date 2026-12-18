"""A thread's binding, its project, and this machine's settings and counts
(erudition/threadpage.py), on `page_world`. What the routes answer is in
tests/test_ui_routes.py."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, refusals, sessions, threadpage
from erudition.access import AccountView
from page_world import BAKERY, GARDEN

NOW = dt.datetime.now().astimezone()
TODAY = dt.date(2026, 3, 10)


@pytest.fixture
def vault(tmp_path, monkeypatch):
    return page_world.build(tmp_path, monkeypatch)


@pytest.fixture
def acme(vault):
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return AccountView("acme", lock, vault)


def binding(vault: Path, thread: str) -> Path:
    return threadpage._file(vault, thread, ".json")


def page(vault: Path, thread: str, view: AccountView | None = None) -> dict:
    return threadpage.Threads(ui_world.config()).document(thread, view, ui_world.NOW)


def test_the_account_is_the_one_whose_folder_holds_the_transcript(vault, acme):
    found = threadpage.lookup(vault, "thread-bakery")
    assert found is not None and (found.account, found.provider, found.transcript.stem) == ("acme", "claude", BAKERY)
    assert set(json.loads(binding(vault, "thread-bakery").read_text(encoding="utf-8"))) == {"thread", "transcript", "provider", "at"}
    own = threadpage.lookup(vault, "thread-garden")
    assert own is not None and own.account == "personal"
    assert threadpage.lookup(vault, "thread-bakery", acme) == found and threadpage.lookup(vault, "thread-garden", acme) is None


@pytest.mark.parametrize("thread, changes", [
    ("thread-garden", {"account": "acme"}),
    ("thread-bakery", {"thread": "another"}),
    ("thread-bakery", {"transcript": "{home}/.claude-acme/projects/-code/notes.jsonl"}),
    ("thread-bakery", {"transcript": "{home}/.claude-acme/projects/../../.claude/projects/-code/" + GARDEN + ".jsonl"}),
    ("thread-bakery", {"transcript": "{home}/elsewhere/" + BAKERY + ".jsonl"}),
    ("thread-bakery", {"transcript": "a\x00b"}),
    ("thread-bakery", {"transcript": 3}),
    ("thread-bakery", {"at": None}),
])
def test_a_forged_file_shows_an_account_nothing_of_another(vault, acme, tmp_path, thread, changes):
    """The account it claims counts for nothing, and a path that leaves the
    account's folder is where it really leads."""
    path = binding(vault, thread)
    changes = {key: value.replace("{home}", str(tmp_path / "home")) if isinstance(value, str) else value
               for key, value in changes.items()}
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **changes}), encoding="utf-8")
    assert threadpage.lookup(vault, thread, acme) is None
    document = page(vault, thread, acme)
    assert (document["state"], document["title"], document["account"]) == ("unknown", None, None)


@pytest.mark.skipif(os.name == "nt", reason="a link needs a right Windows doesn't give by default")
def test_a_link_out_of_the_accounts_folder_is_followed(vault, acme, tmp_path):
    link = tmp_path / "home/.claude-acme/projects/-code" / f"{GARDEN}.jsonl"
    link.symlink_to(tmp_path / "home/.claude/projects/-code" / f"{GARDEN}.jsonl")
    threadpage.bind(vault, "thread-linked", str(link))
    assert threadpage.lookup(vault, "thread-linked", acme) is None
    assert GARDEN not in json.dumps(threadpage.Threads(ui_world.config()).listing(acme))
    own = tmp_path / "home/.claude-acme/projects"
    own.rename(own.with_name("moved"))
    own.symlink_to(tmp_path / "home/.claude/projects", target_is_directory=True)
    assert threadpage.Threads(ui_world.config()).listing(acme) == []


def test_a_folder_two_accounts_share_is_shown_to_the_personal_one_only(vault, acme):
    shared = dataclasses.replace(acme.table.accounts["acme"], config_dir="~/.claude")
    view = AccountView("acme", dataclasses.replace(acme.table, accounts={**acme.table.accounts, "acme": shared}), vault)
    assert threadpage.config_dirs(vault, view) == {}
    assert threadpage.lookup(vault, "thread-garden", view) is None


def test_a_thread_belongs_to_the_session_that_started_in_it_last(vault, acme, tmp_path):
    threadpage.bind(vault, "thread-bakery", str(tmp_path / "home/.claude/projects/-code" / f"{GARDEN}.jsonl"))
    assert threadpage.lookup(vault, "thread-bakery", acme) is None
    assert page(vault, "thread-bakery")["title"] == "Plan the beds"


def test_old_threads_are_forgotten_with_their_marks(vault):
    for thread in ("thread-garden", "thread-bakery", "never-bound"):
        threadpage.mark_opened(vault, thread)
    long_ago = NOW.timestamp() - 61 * 86400
    opened = {thread: binding(vault, thread).with_suffix(".opened") for thread in ("thread-garden", "thread-bakery", "never-bound")}
    for path in (binding(vault, "thread-garden"), *opened.values()):
        os.utime(path, (long_ago, long_ago))
    threadpage.bind(vault, "new", "x")
    left = {path.name for path in (vault / ".erudition/threads").iterdir()}
    assert left == {binding(vault, "new").name, binding(vault, "thread-bakery").name, opened["thread-bakery"].name}


def test_a_transcript_that_is_not_written_yet_or_is_gone(vault, tmp_path):
    missing = tmp_path / "home/.claude/projects/-code/33333333-2222-4333-8444-555555555555.jsonl"
    threadpage.bind(vault, "new", str(missing))
    assert page(vault, "new")["state"] == "waiting"
    path = binding(vault, "new")
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "at": "2026-01-01T00:00:00+00:00"}), encoding="utf-8")
    document = page(vault, "new")
    assert document["state"] == "unreadable" and document["provider"] == "claude" and len(document["drafts"]) == 2


def test_a_session_of_a_program_without_an_adapter_is_unknown_with_the_rest_shown(vault):
    path = binding(vault, "thread-garden")
    path.write_text(path.read_text(encoding="utf-8").replace('"claude"', '"codex"'), encoding="utf-8")
    document = page(vault, "thread-garden")
    assert (document["state"], document["provider"], len(document["drafts"])) == ("unknown", "codex", 2)


def test_the_story_is_the_newest_300(vault, tmp_path):
    log = page_world.Transcript(GARDEN, tmp_path / "code/Garden")
    for n in range(301):
        for kind, block in (("assistant", {"type": "tool_use", "id": f"t{n}", "name": "Read", "input": {"file_path": str(vault / f"{n}.md")}}),
                            ("user", {"type": "tool_result", "tool_use_id": f"t{n}", "content": "ok"})):
            log.lines.append(json.dumps({**log.base, "type": kind, "timestamp": "2026-03-10T07:00:00Z", "message": {"content": [block]}}))
    log.save(tmp_path / "home/.claude")
    story = page(vault, "thread-garden")["story"]
    assert len(story["events"]) == 300 and story["more"] is True
    assert (story["events"][0]["path"], story["events"][-1]["path"]) == ("300.md", "1.md")


def test_a_part_that_fails_is_named_and_the_rest_is_shown(vault, acme, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("private words")

    monkeypatch.setattr(sessions, "story", fail)
    document = page(vault, "thread-bakery")
    assert document["problems"] == [{"part": "story", "message": "private words"}] and document["title"] == "Order form"
    threads = threadpage.Threads(ui_world.config())
    for _ in range(3):
        (problem,) = threads.document("thread-bakery", acme, ui_world.NOW)["problems"]
        assert problem == {"part": "story", "message": "The full error is in `erudition access show acme`, from the personal account."}
    assert json.dumps(refusals.read(vault)).count("private words") == 1


@pytest.mark.parametrize("folder, name", [
    ("code/Shop-Site", "Bakery"), ("code/Garden", None), ("code/Nowhere", None), ("my-vault", None),
    ("my-vault/01-Projects/Bakery", None), ("elsewhere", None)])
def test_the_project_is_the_one_whose_repo_the_session_runs_in(vault, tmp_path, folder, name):
    (tmp_path / folder).mkdir(parents=True, exist_ok=True)
    note = threadpage.project_of(ui_world.config(), str(tmp_path / folder), None)
    assert (Path(note.rel).stem if note else None) == name


def test_a_project_an_account_may_not_read_is_none(vault, acme, tmp_path):
    garden = vault / "01-Projects/Garden/Garden.md"
    garden.write_text(garden.read_text(encoding="utf-8").replace("status:", "repo: Garden\nstatus:"), encoding="utf-8")
    cwd = str(tmp_path / "code/Garden")
    note = threadpage.project_of(ui_world.config(), cwd, None)
    assert note is not None and note.rel == "01-Projects/Garden/Garden.md"
    assert threadpage.project_of(ui_world.config(), cwd, acme) is None


DEFAULT_SETTINGS = {"open_in_threads": True, "theme": "erudition", "appearance": "system", "accent": ""}


def test_settings_are_kept_per_account_and_default_to_on(vault):
    assert threadpage.settings(vault, "acme") == DEFAULT_SETTINGS
    assert threadpage.save_settings(vault, "acme", {"open_in_threads": False}) == {**DEFAULT_SETTINGS, "open_in_threads": False}
    assert threadpage.settings(vault, "personal") == DEFAULT_SETTINGS
    (vault / ".erudition/ui-settings.json").write_text(
        '{"acme": {"open_in_threads": "yes", "appearance": "sepia", "accent": "blue", "theme": 3}, "personal": 3}', encoding="utf-8")
    assert threadpage.settings(vault, "acme") == threadpage.settings(vault, "personal") == DEFAULT_SETTINGS


def test_a_look_is_kept_per_account_and_saving_twice_is_saving_once(vault):
    look = {"theme": "vault/Mine", "appearance": "dark", "accent": "#13837a"}
    once = threadpage.save_settings(vault, "acme", look)
    assert once == {**DEFAULT_SETTINGS, **look}
    assert threadpage.save_settings(vault, "acme", look) == once
    assert threadpage.settings(vault, "tundra") == DEFAULT_SETTINGS


def test_counts_are_of_the_last_week_and_kept_for_sixty_days(vault):
    for back in (61, 59, 7, 6, 0, 0):
        threadpage.count(vault, "open", TODAY - dt.timedelta(days=back))
    threadpage.count(vault, "search", TODAY)
    assert threadpage.counts(vault, TODAY) == {"open": 3, "search": 1, "obsidian": 0}
    kept = json.loads((vault / ".erudition/ui-counts.json").read_text(encoding="utf-8"))
    assert (TODAY - dt.timedelta(days=59)).isoformat() in kept and (TODAY - dt.timedelta(days=61)).isoformat() not in kept
