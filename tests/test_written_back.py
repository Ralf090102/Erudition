"""A file that Erudition reads, changes and writes back holds more than what
is changed. Another program can hold it for a moment (a virus scanner on
Windows does): what couldn't be read is never written over."""

import dataclasses
import datetime as dt
import json
import os
import subprocess
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, capture, dailynote, digest, door, git_utils, gitsource, home, memories, memory_sync, pending, refusals, sessions, state, summarise, syncing, threadpage, threads, ui, vaultscan
from erudition.dailynote import WORKDIR
from erudition.vault import Vault
from test_digest import WIDGET_SID, git, transcript
from test_digest import world as digested  # noqa: F401
from test_memory_mirror import world as mirrored  # noqa: F401
from test_page_data import Page, acme_view
from test_sync_cut_off import _all_came_in, behind, cut_off, machines, session, world  # noqa: F401

NOW = dt.datetime(2026, 3, 10, 9, tzinfo=dt.timezone.utc)
TODAY = NOW.date()
OLD = "2026-03-09"


def _groups(vault: Path) -> None:
    threadpage.fold_group(vault, "personal", "bread", True)


def _settings(vault: Path) -> None:
    threadpage.save_settings(vault, "personal", {"near_limit": 70})


def _counts(vault: Path) -> None:
    threadpage.count(vault, "personal", next(iter(threadpage.COUNTED)), TODAY)


def _map(vault: Path) -> None:
    threads._remember(vault, {"p-new": "/code/new"})


def _digest(vault: Path) -> None:
    state.mark(vault, {"new": "approved"})


def _mark(vault: Path) -> None:
    home.MarkStore(vault).mark(NOW, NOW)


def _visit(vault: Path) -> None:
    home.SeenStore(vault).visit({"new": TODAY.isoformat()}, NOW)


def _capture(vault: Path) -> None:
    capture._Ids(vault, "personal").keep("new", capture._Kept("00-Inbox/New.md", True))


def _commits(vault: Path) -> None:
    counted = gitsource.load_counted(vault, TODAY)
    gitsource.store_counted(vault, {**counted, OLD: {**counted.get(OLD, {}), "New": [{"key": "b"}]}}, TODAY)


SEEN = {"schema": home._SEEN_SCHEMA, "baseline": {"old": OLD}, "shown": {"old": OLD}, "visit": OLD, "previous_visit": OLD, "last_build": f"{OLD}T09:00:00+00:00"}
KEPT: dict[str, tuple[Callable[[Path], None], object, str]] = {
    "ui-settings.json": (_settings, {"acme": {"near_limit": 79}, "personal": {"theme": "ridge"}}, "acme"),
    "ui-settings.json, a group": (_groups, {"acme": {"near_limit": 79}, "personal": {"theme": "ridge"}}, "acme"),
    threadpage.COUNTS: (_counts, {OLD: {"old": 4}}, OLD),
    threads.MAP: (_map, {"another-machine": {"projects": {"p-old": "/code/old"}}}, "another-machine"),
    "digest-state.json": (_digest, {"sessions": {"old": {"status": "discarded"}}}, "old"),
    home.MARK_STORE: (_mark, {"marked_at": f"{OLD}T09:00:00+00:00", "decided": OLD}, OLD),
    home.SEEN_STORE: (_visit, SEEN, "old"),
    "captures/personal.json": (_capture, {"ids": {"old": {"path": "00-Inbox/Old.md", "written": True}}}, "old"),
    f"git-counted/{OLD}.json": (_commits, {"Old": [{"key": "a"}]}, "Old"),
}


@pytest.fixture(params=KEPT)
def kept(request, tmp_path) -> tuple[Path, Path, Callable[[Path], None], str]:
    """A vault, a file of it with what stood there before, the change to it,
    and a word that only what stood there has."""
    change, before, word = KEPT[request.param]
    path = tmp_path / WORKDIR / request.param.partition(",")[0]
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(before), encoding="utf-8")
    return tmp_path, path, change, word


def test_a_change_keeps_what_else_the_file_holds(kept):
    vault, path, change, word = kept
    before = path.read_text(encoding="utf-8")
    change(vault)
    after = path.read_text(encoding="utf-8")
    assert after != before and word in after


def test_a_file_that_another_program_holds_is_left_as_it_is(kept, held):
    vault, path, change, _ = kept
    before = path.read_text(encoding="utf-8")
    held.add(path.name)
    if path.name == home.SEEN_STORE:
        change(vault)  # Home shows what is new, whether the visit is remembered or not
    else:
        with pytest.raises(dailynote.Held):
            change(vault)
    held.clear()
    assert path.read_text(encoding="utf-8") == before


def test_a_file_that_is_held_for_a_moment_is_waited_for(kept, held):
    vault, path, change, word = kept
    before = path.read_text(encoding="utf-8")
    held.add(path.name, reads=1)
    change(vault)
    after = path.read_text(encoding="utf-8")
    assert after != before and word in after


def test_a_file_that_isnt_there_or_is_broken_begins_anew(kept):
    vault, path, change, word = kept
    for before in (None, "{ broken", "[]"):
        path.unlink() if before is None else path.write_text(before, encoding="utf-8")
        change(vault)
        assert isinstance(json.loads(path.read_text(encoding="utf-8")), dict)


def test_what_was_saved_is_what_the_answer_says_though_the_file_is_held_again(tmp_path, held, monkeypatch):
    writes = threadpage._write

    def written_then_held(vault, path, data):
        writes(vault, path, data)
        held.add(path.name)

    monkeypatch.setattr(threadpage, "_write", written_then_held)
    assert threadpage.save_settings(tmp_path, "acme", {"near_limit": 79})["near_limit"] == 79


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_the_page_is_told_that_the_file_is_in_use_and_not_its_name(tmp_path, monkeypatch, held, account):
    vault = page_world.build(tmp_path, monkeypatch)
    page = Page(account)
    try:
        assert page.ask("/api/settings", {"near_limit": 79})[0] == 200
        before = (vault / WORKDIR / threadpage.SETTINGS).read_bytes()
        held.add(threadpage.SETTINGS)
        said = [page.ask("/api/settings", {"near_limit": 70}), page.ask("/api/fold-group", {"group": "bread", "open": True})]
        assert said == [(503, {"error": "Another program is writing to the vault. Try again."})] * 2
        held.clear()
        assert (vault / WORKDIR / threadpage.SETTINGS).read_bytes() == before
    finally:
        page.close()


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_folder_without_rights_isnt_called_a_file_in_use(tmp_path, monkeypatch, account):
    """Trying again never helps, and the owner finds the cause where what an
    account isn't told is written down."""
    vault = page_world.build(tmp_path, monkeypatch)
    page = Page(account)

    def refuses(_vault, path, _data):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(threadpage, "_write", refuses)
    try:
        status, said = page.ask("/api/settings", {"near_limit": 70})
    finally:
        page.close()
    assert status == 500 and ("PermissionError" in said["error"], threadpage.SETTINGS in said["error"]) == (account == "personal",) * 2
    assert account == "personal" or any("PermissionError" in one["rule"] for one in refusals.read(vault))


# --- what is read before something else is written ----------------------------------------------------


@pytest.mark.parametrize("reads", [1, float("inf")])
def test_a_draft_that_was_discarded_never_comes_back(digested, held, reads):  # noqa: F811
    digest.run_digest(digested.ctx(), backfill=True)
    [day] = (digested.vault / "Daily").rglob("*.md")
    pending.resolve_pending(digested.vault, digested.interface, [], ["111111112222"], today=dt.date(2026, 12, 5))
    decided = day.read_text(encoding="utf-8")
    held.add("digest-state.json", reads)
    said = digest.run_digest(digested.ctx(), session_id=WIDGET_SID)
    held.clear()
    assert day.read_text(encoding="utf-8") == decided and state.load(digested.vault)["sessions"]["111111112222"]["status"] == "discarded"
    assert [("may be using it" in one, "nothing was digested" in one) for one in said.errors] == [(True, True)] * (reads > 1)


class Digests:
    """Runs of the digest on made-up days: the session and both commits of
    `digested` are of December 5th."""

    def __init__(self, world, monkeypatch) -> None:
        self.world, self.asked = world, []
        self.daily = world.vault / "Daily/2026-12/2026-12-05.md"
        self.daily.parent.mkdir(parents=True, exist_ok=True)
        self.daily.write_text("# Today\n\n## Log\n", encoding="utf-8")
        summarise = digest.summarise
        monkeypatch.setattr(digest, "summarise", lambda *given, **more: self.asked.append(given) or summarise(*given, **more))

    def run(self, day: int, hour: int = 12, **more) -> digest.Report:
        now = dt.datetime(2026, 12, 1, hour, tzinfo=dt.timezone.utc) + dt.timedelta(days=day - 1)
        return digest.run_digest(self.world.ctx(now=now, **more), backfill=True)

    def commit(self, day: int, repo: str = "Widget") -> None:
        when = {name: f"2026-12-{day:02}T03:00:00+00:00" for name in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")}
        git(self.world.root / repo, "commit", "-q", "--allow-empty", "-m", f"{repo} of the {day}th", env=when)

    def add_repo(self, name: str, project: str) -> None:
        self.world.spec.projects[name] = project
        (self.world.root / name).mkdir()
        for asked in (("init", "-q"), ("config", "user.email", "me@example.com"), ("config", "user.name", "Me"), ("config", "commit.gpgsign", "false")):
            git(self.world.root / name, *asked)

    def said_of(self, day: int) -> str:
        note = self.world.vault / f"Daily/2026-12/2026-12-{day:02}.md"
        return note.read_text(encoding="utf-8") if note.exists() else ""

    @property
    def owed(self) -> dict[str, dict]:
        return state.load(self.world.vault)["owed"]


@pytest.fixture
def digests(digested, monkeypatch) -> Digests:  # noqa: F811
    return Digests(digested, monkeypatch)


@pytest.mark.parametrize("cleaned", [True, False], ids=["a reply", "a line that nobody cleaned"])
def test_half_a_character_costs_no_other_line_of_its_day(digests, monkeypatch, cleaned):
    """UTF-8 has no such half, and a reply that was cut can end in one. The
    whole day counted as a Daily that can't be written, for 45 days."""
    said = summarise.Summary("Drew a \ud83d", "", "llm")
    if cleaned:
        monkeypatch.setattr(summarise, "_parse_reply", lambda _: (said.what, ""))
    else:
        monkeypatch.setattr(digest, "summarise", lambda *_, **__: said)
    errors = digests.run(5).errors
    drew, commits = "Drew a \N{REPLACEMENT CHARACTER}" in digests.said_of(5), "^git-20261205" in digests.said_of(5)
    assert (drew, commits, len(errors)) == (cleaned, True, not cleaned)


def test_a_daily_that_cant_be_read_costs_only_its_own_lines_and_only_until_it_can(digests, held):
    held.add(digests.daily.name)
    for day in (7, 8, 9):
        digests.commit(day)
        [session, commits] = digests.run(day, 1).errors
        assert WIDGET_SID in session and "2026-12-05" in commits
    assert not digests.asked, "the summariser costs money"
    assert all("1 commit" in digests.said_of(day) for day in (7, 8, 9))
    held.clear()
    assert digests.run(20).errors == [] and not digests.owed
    assert "^111111112222" in digests.said_of(5) and "2 commits" in digests.said_of(5) and len(digests.asked) == 1
    digests.run(21)
    assert len(digests.asked) == 1


def test_a_daily_that_isnt_text_gets_its_lines_once_it_is_mended(digests, monkeypatch):
    good, tried, daily = digests.daily.read_bytes(), [], digest.Owed.daily
    digests.daily.write_bytes(good + b"\xff\n")

    @contextmanager
    def looked_at(owed, day):
        with daily(owed, day):
            tried.append(day)
            yield

    monkeypatch.setattr(digest.Owed, "daily", looked_at)
    assert len(digests.run(7, 1).errors) == 2 and tried.count("2026-12-05") == 1, "each try waits, and other writers with it"
    digests.daily.write_bytes(good)
    assert digests.run(20).errors == [] and "2 commits" in digests.said_of(5) and "^111111112222" in digests.said_of(5)


def test_a_transcript_that_was_held_is_drafted_by_a_later_run(digests, monkeypatch):
    opened, names = Path.open, [f"{WIDGET_SID}.jsonl"]

    def held_once(path, *given, **more):
        if path.name in names:
            names.remove(path.name)
            raise PermissionError(13, "It is being used by another process", str(path))
        return opened(path, *given, **more)

    monkeypatch.setattr(Path, "open", held_once)
    assert any(WIDGET_SID in one for one in digests.run(5).errors) and list(digests.owed) == [WIDGET_SID]
    assert digests.run(20).pending == ["111111112222"] and not digests.owed


class Unlisted:
    """A folder whose files can't be listed now."""

    def __init__(self, monkeypatch) -> None:
        self.names: set[str] = set()
        for of, name in ((os, "listdir"), (os, "scandir")):
            monkeypatch.setattr(of, name, self._asked(getattr(of, name)))

    def _asked(self, lists):
        def listed(path=".", *given):
            if Path(os.fsdecode(path)).name in self.names:
                raise PermissionError(13, "Permission denied", str(path))
            return lists(path, *given)
        return listed


@pytest.mark.parametrize("folder", ["transcripts", "slug"], ids=["all of them", "one project's"])
def test_the_sessions_of_a_folder_that_cant_be_listed_are_looked_at_by_the_next_run(digests, monkeypatch, folder):
    """It looked as if there were none, and the next run asked only for those after it."""
    unlisted = Unlisted(monkeypatch)
    digests.run(4)
    unlisted.names.add(folder)
    [said] = [one for day in (6, 20) for one in digests.run(day).errors if "can't be listed" in one][1:]
    assert folder in said and "the next run" in said
    unlisted.names.clear()
    assert digests.run(30).pending == ["111111112222"] and not digests.owed


def test_a_session_that_ended_while_its_folder_couldnt_be_listed_is_owed(digests, monkeypatch):
    unlisted = Unlisted(monkeypatch)
    unlisted.names.add("slug")
    now = dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc)
    [said] = digest.run_digest(digests.world.ctx(now=now), session_id=WIDGET_SID).errors
    assert WIDGET_SID in said and "slug: Permission denied" in said and WIDGET_SID in digests.owed
    unlisted.names.clear()
    digests.run(4)
    assert digests.run(21).pending == ["111111112222"] and not digests.owed


@pytest.mark.parametrize("ends", [None, 128], ids=["too slow", "fails"])
@pytest.mark.parametrize("asked", ["config", "worktree"])
def test_commits_are_looked_for_again_after_any_question_that_git_didnt_answer(digests, monkeypatch, asked, ends):
    """The first run is the last whose window holds them."""
    git(digests.world.repo, "worktree", "add", "-q", "--detach", str(digests.world.root / "beside"))
    when = {name: "2026-12-05T04:00:00+00:00" for name in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")}
    git(digests.world.root / "beside", "commit", "-q", "--allow-empty", "-m", "Beside it", env=when)
    run = git_utils.run_git

    def too_slow(repo, *args, **more):
        if args[0] == asked:
            if ends:
                return subprocess.CompletedProcess(args, ends, "", "fatal: it can't be read")
            raise subprocess.TimeoutExpired("git", 10)
        return run(repo, *args, **more)

    with monkeypatch.context() as slow:
        slow.setattr(git_utils, "run_git", too_slow)
        assert digests.run(7, 1).git_skipped["Widget"] == f"git {asked} failed"
    assert "commits git-20261205-widgetapp" in digests.owed
    digests.run(20)
    assert "3 commits" in digests.said_of(5) and not digests.owed


def test_commits_whose_count_couldnt_be_kept_are_counted_by_the_next_run(digests, monkeypatch):
    """They stood in the Daily and never again among those counted, so a
    branch that was deleted lowered the next count."""
    replace, counted = os.replace, gitsource.counted_dir(digests.world.vault) / "2026-12-05.json"

    def replaces(source, target, **more):
        if Path(target) == counted:
            raise PermissionError(13, "It is being used by another process", str(target))
        return replace(source, target, **more)

    with monkeypatch.context() as held:
        held.setattr(os, "replace", replaces)
        assert digests.run(7, 1).errors == ["git: counted commits not stored (PermissionError)"]
    assert "2 commits" in digests.said_of(5) and not counted.exists()
    digests.run(20)
    assert counted.exists() and digests.said_of(5).count("commits") == 1 and not digests.owed


@pytest.mark.parametrize("fails", ["the counted commits are held", "git"])
def test_commits_that_couldnt_be_looked_for_are_looked_for_again(digests, held, monkeypatch, fails):
    """The first run is the last whose window holds them."""
    counted = gitsource.counted_dir(digests.world.vault)
    with monkeypatch.context() as broken:
        if fails == "git":
            broken.setattr(gitsource, "commits", lambda *_, **__: (_ for _ in ()).throw(gitsource.GitFailed("git log failed")))
        else:
            counted.mkdir(parents=True)
            (counted / "2026-12-01.json").write_text("{}", encoding="utf-8")
            held.add("2026-12-01.json")
        digests.run(7, 1)
    held.clear()
    assert not (counted / "2026-12-05.json").exists() and "commits git-20261205-widgetapp" in digests.owed
    digests.run(20)
    assert "2 commits" in digests.said_of(5) and (counted / "2026-12-05.json").exists() and not digests.owed


def test_a_line_that_a_person_changed_stays_so_while_another_day_is_owed(digests):
    digests.commit(6)
    digests.run(7, 1)
    digests.run(10)
    note = digests.world.vault / "Daily/2026-12/2026-12-06.md"
    note.write_text("# Today\n\n## Log\n", encoding="utf-8")
    state.save(digests.world.vault, state.load(digests.world.vault) | {"owed": {"git-20261205-widgetapp": {"since": "2026-12-07T01:00:00+00:00"}}})
    digests.run(20)
    assert "commit" not in digests.said_of(6) and not digests.owed


def test_a_repo_that_fails_for_good_brings_back_no_line_of_its_project(digests, monkeypatch):
    commits = gitsource.commits
    digests.add_repo("Gadget", "WidgetApp")

    def fails(repo, *given, **more):
        if repo.name == "Gadget":
            raise gitsource.GitFailed("git log failed")
        return commits(repo, *given, **more)

    monkeypatch.setattr(gitsource, "commits", fails)
    digests.run(7, 1)
    digests.run(10)
    assert "2 commits" in digests.said_of(5)
    digests.daily.write_text("# Today\n\n## Log\n", encoding="utf-8")
    digests.run(11)
    assert "commit" not in digests.said_of(5) and "commits git-20261205-widgetapp" in digests.owed


@pytest.mark.parametrize("told", [["111111112222"], []], ids=["the same session", "one that went on"])
def test_a_daily_that_cant_be_replaced_costs_one_summary(digests, monkeypatch, told):
    replace, is_locked = os.replace, True

    def replaces(source, target, **more):
        if is_locked and Path(target) == digests.daily:
            raise PermissionError(13, "It is being used by another process", str(target))
        return replace(source, target, **more)

    monkeypatch.setattr(os, "replace", replaces)
    assert [len(digests.run(day).errors) for day in (5, 6, 7, 8)] == [2] * 4 and len(digests.asked) == 1
    if not told:
        transcript(digests.world.tdir, WIDGET_SID, str(digests.world.repo), "2026-12-05T04:00:00Z", prompts=("fix the widget", "and more"))
    is_locked = False
    assert digests.run(20).pending == ["111111112222"] and not digests.owed
    assert ("Fixed the widget →" in digests.said_of(5), "Fixed the widget fully →" in digests.said_of(5)) == (bool(told), not told)
    assert len(digests.asked) == (1 if told else 2)


def test_a_daily_that_failed_isnt_tried_twice_in_a_run(digests, held, monkeypatch):
    """Each try waits, and at a write every other writer of the vault with it."""
    transcript(digests.world.tdir, "22222222-2222-3333-4444-555555555555", str(digests.world.repo), "2026-12-05T03:30:00Z")
    digests.add_repo("Gadget", "GadgetApp")
    digests.commit(5, "Gadget")
    held.add(digests.daily.name)
    tried, read = [], dailynote.read
    monkeypatch.setattr(dailynote, "read", lambda path: tried.append(path) or read(path))
    assert len(digests.run(5).errors) == 3 and tried == [digests.daily], "two sessions, and the commits of two projects"
    assert {"git-20261205-widgetapp", "git-20261205-gadgetapp"} < set(digests.owed)


def test_what_one_session_or_another_account_owes_is_kept(digests, held):
    others = {"since": "2026-12-04T00:00:00+00:00"}
    state.save(digests.world.vault, {"sessions": {}, "owed": {"of another account": others}})
    held.add(digests.daily.name)
    digest.run_digest(digests.world.ctx(), session_id=WIDGET_SID)
    held.clear()
    assert set(digests.owed) == {"of another account", WIDGET_SID}
    digests.run(9)
    assert digests.owed == {"of another account": others} and "^111111112222" in digests.said_of(5)


def test_an_owed_session_that_is_still_written_waits_until_it_is_quiet(digests, held):
    held.add(digests.daily.name)
    digests.run(5)
    held.clear()
    now = dt.datetime(2026, 12, 9, 12, tzinfo=dt.timezone.utc).timestamp()
    os.utime(digests.world.widget, (now, now))
    assert digests.run(9).pending == [] and WIDGET_SID in digests.owed
    assert digests.run(9, 23).pending == ["111111112222"]


def test_a_clock_that_was_ahead_costs_no_commit_line(digests):
    digests.run(9)
    digests.daily.write_text("# Today\n\n## Log\n", encoding="utf-8")
    digests.run(5)
    assert "2 commits" in digests.said_of(5)


@pytest.mark.parametrize("owed", [None, [], "x", {"a": "b"}, {"a": {"since": "soon"}}, {"a": {}}, {WIDGET_SID: {"since": "2026-12-05T00:00:00+00:00", "summary": "x"}}])
def test_a_broken_list_of_what_is_owed_begins_anew(digests, owed):
    state.save(digests.world.vault, {"sessions": {}, "owed": owed})
    assert digests.run(5).errors == [] and digests.owed == {} and len(digests.asked) == 1


def test_what_can_never_be_read_is_given_up_before_a_decided_draft_is_forgotten(digests, held):
    held.add(digests.daily.name)
    assert digests.run(7, 1).errors and digests.run(51).errors
    assert digests.run(53).errors == [] and not digests.owed


def test_a_dry_run_owes_nothing(digests, held):
    held.add(digests.daily.name)
    assert digests.run(7, 1, dry_run=True).errors and "owed" not in state.load(digests.world.vault)


def test_a_digest_whose_state_is_held_at_its_end_still_says_what_it_did(digested, monkeypatch):  # noqa: F811
    save = state.save

    def held_once_it_is_drafted(vault, data):
        if any((vault / "Daily").rglob("*.md")):
            raise PermissionError(13, "It is being used by another process")
        save(vault, data)

    monkeypatch.setattr(state, "save", held_once_it_is_drafted)
    said = digest.run_digest(digested.ctx(), backfill=True)
    assert said.pending == ["111111112222"] and "wasn't kept" in said.errors[-1]


def test_a_daily_isnt_begun_while_its_template_is_held(digests, monkeypatch):
    """What was paid for waits, and the next run drafts it."""
    digests.daily.unlink()
    transcript(digests.world.tdir, "22222222-2222-3333-4444-555555555555", str(digests.world.repo), "2026-12-05T03:30:00Z", title="Session 2")

    def held(vault, *_):
        raise PermissionError(13, "It is being used by another process", str(vault / "Templates/Daily.md"))

    with monkeypatch.context() as patched:
        patched.setattr(pending.logline, "_from_template", held)
        said = digests.run(5)
    assert len(said.errors) == 3 and not said.pending and not digests.daily.exists() and len(digests.asked) == 1
    assert set(digests.owed) == {WIDGET_SID, "22222222-2222-3333-4444-555555555555", "git-20261205-widgetapp"}
    assert digests.owed[WIDGET_SID]["summary"][1:] == ["Fixed the widget", "tests pass"]
    assert digests.run(20).pending == ["111111112222", "222222222222"] and not digests.owed and len(digests.asked) == 2
    assert "## Goals" in digests.said_of(5) and "2 commits" in digests.said_of(5)


@pytest.mark.parametrize(("writes", "asks"), [(0, 0), (1, 1)], ids=["full from the start", "full after the first question"])
def test_no_further_summary_is_asked_for_once_one_cant_be_kept(digests, monkeypatch, writes, asks):
    """Each of them would be paid for again by the next run."""
    for n in (2, 3):
        transcript(digests.world.tdir, f"{n}2222222-2222-3333-4444-555555555555", str(digests.world.repo), "2026-12-05T03:30:00Z", title=f"Session {n}")
    save, left = state.save, [None] * writes

    def full(*given):
        if not left:
            raise OSError(28, "No space left on device")
        left.pop()
        save(*given)

    with monkeypatch.context() as patched:
        patched.setattr(state, "save", full)
        said = digests.run(5).errors
        assert len(digests.asked) == asks and "5 of the sessions wait for the next run" in said[0], "two of them are of no project"
        digests.run(5)
        assert len(digests.asked) == asks
    assert len(digests.run(6).pending) == 3 and len(digests.asked) == asks + 3


def test_what_one_failed_write_left_is_looked_at_by_a_run_that_comes_much_later(digests, monkeypatch):
    """By then none of them is among the new ones."""
    for n in (2, 3):
        transcript(digests.world.tdir, f"{n}2222222-2222-3333-4444-555555555555", str(digests.world.repo), "2026-12-05T03:30:00Z", title=f"Session {n}")
    save, asked = state.save, []

    def fails_once(*given):
        asked.append(given)
        if len(asked) == 1:
            raise OSError(28, "No space left on device")
        save(*given)

    monkeypatch.setattr(state, "save", fails_once)
    assert not digests.run(5).pending and not digests.asked
    assert len(digests.run(20).pending) == 3


@pytest.mark.parametrize("is_there", [False, True], ids=["which git took away", "which is there"])
def test_a_commit_line_begins_no_daily_while_git_is_at_work(digests, monkeypatch, is_there):
    """It kept the undoing of a merge that was cut off from bringing back the day's Log."""
    monkeypatch.setattr(digest, "PATIENCE_SECONDS", 0)
    whole = digests.daily.read_bytes()
    if not is_there:
        digests.daily.unlink()
    mark = git_utils.cut_off_path(digests.world.vault)
    mark.parent.mkdir(exist_ok=True)
    mark.write_text("{}", encoding="utf-8")
    said = digests.run(7, 1)
    assert said.git_skipped.get("WidgetApp") == (None if is_there else "waiting for git") and digests.daily.exists() is is_there
    assert ("git-20261205-widgetapp" in digests.owed) is not is_there and ("2 commits" in digests.said_of(5)) is is_there
    mark.unlink()
    if not is_there:
        digests.daily.write_bytes(whole)
    digests.run(20)
    assert "2 commits" in digests.said_of(5) and "git-20261205-widgetapp" not in digests.owed


@pytest.mark.parametrize(("skipped", "says"), [({"WidgetApp": "waiting for git", "Notes": "vault"}, "WidgetApp (waiting for git)"), ({"Notes": "vault"}, "Nothing to digest since")])
def test_a_run_that_only_left_commit_lines_waiting_says_so(skipped, says):
    assert says in digest.Report(git_skipped=skipped).text()


def test_a_session_that_waited_for_git_is_looked_at_by_a_run_that_comes_much_later(digests):
    mark = git_utils.cut_off_path(digests.world.vault)
    mark.parent.mkdir(exist_ok=True)
    mark.write_text("{}", encoding="utf-8")
    assert digests.run(5).skipped["waiting for git"] == 1
    mark.unlink()
    assert digests.run(20).pending == ["111111112222"]


@pytest.mark.parametrize("reads", [1, float("inf")])
def test_a_daily_that_cant_be_searched_for_secrets_isnt_committed(digested, held, reads):  # noqa: F811
    day = digested.vault / "Daily/2026-12/2026-12-07.md"
    day.parent.mkdir(parents=True, exist_ok=True)
    git_utils.run_git(digested.vault, "init", "-q")
    day.write_text("## Log\n- [[Bakery]] Hushed cake (auto:git) ^git-1\n", encoding="utf-8")
    held.add(day.name, reads)
    if reads > 1:
        with pytest.raises(git_utils.ScanFailed):
            git_utils.unsafe_daily_lines(digested.vault, digested.interface, ("hushed cake",))
    else:
        [found] = git_utils.unsafe_daily_lines(digested.vault, digested.interface, ("hushed cake",))
        assert day.name in found


def test_a_merge_that_was_cut_off_is_known_while_its_record_is_held(behind, cut_off, held):  # noqa: F811
    a = behind["a"]
    cut_off(died=True)
    head = git_utils.run_git(a, "rev-parse", "HEAD").stdout
    held.add(git_utils.cut_off_path(a).name)
    said = syncing.sync(behind["A"])
    assert said.state == "failed" and "a merge was cut off half-way and nothing is committed" in said.lines[0]
    assert git_utils.run_git(a, "rev-parse", "HEAD").stdout == head
    held.clear()
    assert syncing.sync(behind["A"]).state == "synced"
    _all_came_in(behind)


def test_drafts_are_decided_though_the_digest_cant_be_told(tmp_path, monkeypatch, held):
    """The notes are written first: a word that nothing was done would be
    untrue, and the second draft would be left behind. The digest reads the
    decision in the note."""
    vault = page_world.build(tmp_path, monkeypatch)
    page = Page()
    page.close()
    held.add("digest-state.json")
    asked, mark = [], state.mark
    monkeypatch.setattr(state, "mark", lambda *given: asked.append(given) or mark(*given))
    said = pending.resolve_pending(vault, Vault.of(page.server.config).interface, discard=["d1", "d2"], today=TODAY)
    assert said.discarded == ["d1", "d2"] and not said.failed and len(asked) == 1, "every other writer waits as long"
    assert not said.unrecorded
    assert not any(f"^{id}" in note.read_text(encoding="utf-8") for note in (vault / "Daily").rglob("*.md") for id in ("d1", "d2"))


@pytest.mark.parametrize("reads", [1, 4, float("inf")], ids=["for one look", "until it is waited for", "for longer"])
@pytest.mark.parametrize("verb", ["approve", "discard"])
def test_an_accounts_draft_isnt_gone_while_its_projects_note_is_held(tmp_path, monkeypatch, held, verb, reads):
    """The page left it out until it was loaded anew, and said that somebody
    else had handled it."""
    vault = page_world.build(tmp_path, monkeypatch)
    ui_world.daily(vault, dt.date.today().isoformat(), "", "- [[Bakery]] Fired the oven (auto:session, acme) ^b1\n")
    page = Page("acme")
    draft = next(item for item in page.ask("/api/home")[1]["needs_you"]["items"] if item["kind"] == "draft")
    held.add("Bakery.md", reads)
    body = {"approve": [], "discard": [], "edits": {}, "expected": {draft["id"]: draft["line"]}, verb: [draft["id"]]}
    said = page.ask("/api/drafts", body)[1]
    done = {"approve": "approved", "discard": "discarded"}[verb]
    assert (said["gone"], said[done], [one["id"] for one in said["failed"]]) == (([], [draft["id"]], []) if reads < 5 else ([], [], [draft["id"]]))
    held.clear()
    assert page.ask("/api/drafts", {**body, verb: ["nobodys"], "expected": {"nobodys": "x"}})[1]["gone"] == ["nobodys"]
    page.close()
    assert (f"^{draft['id']}" in "".join(note.read_text(encoding="utf-8") for note in (vault / "Daily").rglob("*.md"))) == (verb == "approve" or reads > 4)


def test_a_draft_acted_on_while_its_note_is_held_is_no_refusal(tmp_path, monkeypatch, held):
    """This server never showed it: its first look came while the note was held."""
    vault = page_world.build(tmp_path, monkeypatch)
    ui_world.daily(vault, dt.date.today().isoformat(), "", "- [[Bakery]] Fired the oven (auto:session, acme) ^b1\n")
    held.add("Bakery.md")
    page = Page("acme")
    said = page.ask("/api/drafts", {"approve": ["b1"], "discard": [], "edits": {}, "expected": {"b1": "x"}})[1]
    assert not said["gone"] and "can't be read" in said["failed"][0]["reason"] and not refusals.read(vault)
    held.clear()
    page.ask("/api/drafts", {"approve": ["nobodys"], "discard": [], "edits": {}, "expected": {"nobodys": "x"}})
    page.close()
    assert [one["path"] for one in refusals.read(vault)] == ["id nobodys"]


def test_an_accounts_draft_isnt_gone_while_the_daily_it_is_in_is_held(tmp_path, monkeypatch, held):
    vault, today = page_world.build(tmp_path, monkeypatch), dt.date.today().isoformat()
    ui_world.daily(vault, today, "", "- [[Bakery]] Fired the oven (auto:session, acme) ^b1\n")
    page = Page("acme")
    draft = next(item for item in page.ask("/api/home")[1]["needs_you"]["items"] if item["kind"] == "draft")
    body = {"approve": [], "discard": [draft["id"]], "edits": {}, "expected": {draft["id"]: draft["line"]}}
    held.add(f"{today}.md")
    said = page.ask("/api/drafts", body)[1]
    assert not said["gone"] and "can't be read" in said["failed"][0]["reason"] and not refusals.read(vault)
    held.clear()
    assert page.ask("/api/drafts", body)[1]["discarded"] == [draft["id"]]
    page.close()


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("verb", ["approve", "discard"])
def test_no_draft_is_called_gone_whenever_its_daily_can_be_read_again(tmp_path, monkeypatch, held, verb, account):
    """The page said "Already handled elsewhere." and left the draft out until
    it was loaded anew. `held` stands in for the other program, and gives the
    note back one read sooner each time."""
    vault, today = page_world.build(tmp_path, monkeypatch), dt.date.today().isoformat()
    ui_world.daily(vault, today, "", "- [[Bakery]] Fired the oven (auto:session, acme) ^b1\n")
    page, said = Page(account), {}
    body = {"approve": [], "discard": [], "edits": {}, "expected": {"b1": "- [[Bakery]] Fired the oven (auto:session, acme) ^b1"}, verb: ["b1"]}
    for reads in range(40, -1, -1):
        held.add(f"{today}.md", reads)
        said = page.ask("/api/drafts", body)[1]
        assert not said["gone"], reads
        if not said["failed"]:
            break
    assert said[{"approve": "approved", "discard": "discarded"}[verb]] == ["b1"] and reads < 40
    held.clear()
    assert page.ask("/api/drafts", body)[1]["gone"] == ["b1"], "now it is"
    page.close()


def test_an_accounts_draft_isnt_gone_when_its_daily_is_held_just_after_it_was_found(tmp_path, monkeypatch, held):
    """Between the look for what the account may touch and the change itself."""
    vault, today, scope_review = page_world.build(tmp_path, monkeypatch), dt.date.today().isoformat(), pending.scope_review
    ui_world.daily(vault, today, "", "- [[Bakery]] Fired the oven (auto:session, acme) ^b1\n")
    page = Page("acme")

    def then_held(*given, **more) -> pending.ScopedReview:
        share = scope_review(*given, **more)
        held.add(f"{today}.md")
        return share

    monkeypatch.setattr(pending, "scope_review", then_held)
    said = page.ask("/api/drafts", {"approve": ["b1"], "discard": [], "edits": {}, "expected": {"b1": "- [[Bakery]] Fired the oven (auto:session, acme) ^b1"}})[1]
    page.close()
    assert (said["gone"], said["failed"]) == ([], [{"id": "b1", "reason": ui._UNREAD}])


def test_an_account_is_told_that_a_projects_drafts_arent_listed(tmp_path, monkeypatch, held):
    vault = page_world.build(tmp_path, monkeypatch)
    ui_world.daily(vault, dt.date.today().isoformat(), "", "- [[Bakery]] Fired the oven (auto:session, acme) ^b1\n")
    (vault / "01-Projects/Bakery/Shop").mkdir()
    (vault / "01-Projects/Bakery/Shop/Shop.md").write_text("---\ntype: project\n---\n\n## Why\n\nSell bread.\n", encoding="utf-8")
    page = Page("acme")

    def told(route: str = "/api/home", **body) -> list[tuple[str, str]]:
        found = page.ask(route, body or None)[1]
        items = found["drafts"] if route == "/api/thread" else (found.get("waiting") or found["needs_you"])["items"]
        return [(item["kind"], item.get("id") or item["title"]) for item in items if item["kind"] in ("draft", "error")]

    held.add("Bakery.md")
    held.add("Garden.md")
    note = ("error", "Couldn't read the note of Bakery")
    assert told() == [note] and told("/api/thread", thread="thread-bakery") == [note]
    assert told("/api/project", path="01-Projects/Bakery/Shop/Shop.md") == [], "it is another project's"
    held.clear()
    assert ("draft", "b1") in told() and ("draft", "b1") in told("/api/thread", thread="thread-bakery") and note not in told()
    page.close()


def test_a_held_note_that_an_account_may_not_read_isnt_named(tmp_path, monkeypatch, held):
    """One that it may log to and nothing else."""
    vault = page_world.build(tmp_path, monkeypatch)
    may, page = access.AccountView.may, Page("acme")
    monkeypatch.setattr(access.AccountView, "may", lambda view, rel, action: action == "log" and may(view, rel, action))
    held.add("Bakery.md")
    said = json.dumps(page.ask("/api/home")[1]["needs_you"])
    page.close()
    assert "Couldn't read a project's note" in said and "Bakery" not in said, vault


@pytest.mark.parametrize("is_scanned", [True, False])
def test_the_held_projects_are_those_an_account_may_log_to(tmp_path, monkeypatch, held, is_scanned):
    vault = page_world.build(tmp_path, monkeypatch)
    for rel in ("Bakery/Shop/Shop.md", "Bakery/Open/Open.md", "Bakery/Shop/Deep/Deep.md"):
        (vault / "01-Projects" / rel).parent.mkdir(parents=True)
        (vault / "01-Projects" / rel).write_text("---\ntype: project\n---\n", encoding="utf-8")
    for name in ("Bakery.md", "Shop.md", "Deep.md", "Garden.md"):
        held.add(name)
    view = acme_view(vault)
    view = dataclasses.replace(view, scan=vaultscan.Kept(vault).scan()) if is_scanned else view
    assert list(pending.unread_projects(view, "01-Projects")) == ["01-Projects/Bakery/Bakery.md", "01-Projects/Bakery/Shop/Shop.md"]
    assert list(pending.unread_projects(view, "No-Such-Folder")) == [] and view.projects() == ["Open"]


def test_a_folder_that_goes_away_meanwhile_is_no_held_project(tmp_path, monkeypatch, held):
    vault = page_world.build(tmp_path, monkeypatch)
    listed = Path.iterdir

    def iterdir(path: Path):
        if path.name == "Garden":
            raise FileNotFoundError(2, "gone")
        return listed(path)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    held.add("Bakery.md")
    assert list(pending.unread_projects(acme_view(vault), "01-Projects")) == ["01-Projects/Bakery/Bakery.md"]


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_project_isnt_gone_while_its_note_is_held(tmp_path, monkeypatch, held, account):
    page_world.build(tmp_path, monkeypatch)
    page, path = Page(account), "01-Projects/Bakery/Bakery.md"
    routes = [f"/api/{one}" for one in ("project", "note", "objectives", "decisions", "roadmap", "inputs")]
    held.add("Bakery.md")
    answers = {route: page.ask(route, {"path": path}) for route in routes}
    assert {route: status for route, (status, _) in answers.items()} == dict.fromkeys(routes, 503), answers
    assert {said["error"] for _, said in answers.values()} == {ui._VAULT_BUSY}
    held.clear()
    assert [page.ask(route, {"path": path})[0] for route in routes] == [200] * len(routes)
    assert [page.ask(route, {"path": "01-Projects/None/None.md"})[0] for route in routes] == [404] * len(routes)
    page.close()


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_note_that_is_held_for_a_moment_is_shown_or_said_to_be_held(tmp_path, monkeypatch, held, account):
    """The look at the whole vault found it held, and the note itself could be
    read by then: the answer was a 500 with the error's own text. Windows
    tries again for a second, which is longer than any of these holds."""
    monkeypatch.setattr(vaultscan, "_REPLACED_WITHIN", 0.0)
    vault = page_world.build(tmp_path, monkeypatch)
    page, note, answers = Page(account), vault / "01-Projects/Bakery/Bakery.md", []
    for reads in range(9):
        note.write_text(f"{note.read_text(encoding='utf-8')}\n", encoding="utf-8")
        held.add("Bakery.md", reads)
        answers.append(page.ask("/api/note", {"path": "01-Projects/Bakery/Bakery.md"}))
        held.clear()
    page.close()
    assert {status for status, _ in answers} == {200, 503}, answers
    assert {said["error"] for status, said in answers if status == 503} == {ui._VAULT_BUSY}


@pytest.mark.parametrize("route", ["note", "objectives", "roadmap"])
def test_a_project_whose_note_goes_while_it_is_read_is_gone(tmp_path, monkeypatch, route):
    """The other parts of a project ask for another try, since they take the
    note from the look at the whole vault, and that finds it gone."""
    vault = page_world.build(tmp_path, monkeypatch)
    page, path = Page(), "01-Projects/Bakery/Bakery.md"
    assert page.ask(f"/api/{route}", {"path": path})[0] == 200
    note = vault / path
    note.write_text(note.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    def goes(reads: Callable) -> Callable:
        def read(self: Path, *given, **more):
            if self.name == "Bakery.md":
                self.unlink(missing_ok=True)
            return reads(self, *given, **more)
        return read

    monkeypatch.setattr(Path, "read_bytes", goes(Path.read_bytes))
    monkeypatch.setattr(Path, "read_text", goes(Path.read_text))
    status, said = page.ask(f"/api/{route}", {"path": path})
    page.close()
    assert status == 404, said


def test_the_list_of_memories_says_that_it_leaves_one_out(tmp_path, monkeypatch, held):
    page_world.build(tmp_path, monkeypatch)
    monkeypatch.setattr(memories, "_LISTING_WAIT", 0)
    page = Page()

    def listed() -> tuple[bool, int]:
        said = page.ask("/api/memories", {})[1]
        return said["left_out"], len(said["memories"])

    held.add("tools.md")
    is_left_out, number = listed()
    assert is_left_out
    held.clear()
    assert listed() == (False, number + 1)
    page.close()


def test_a_memory_that_was_deleted_goes_from_the_mirror_though_its_record_was_held(mirrored, held):  # noqa: F811
    source, target = mirrored.vault / "Memory", mirrored.vault.parent / "mirror"
    mirrored.memory("old.md", "Old.\n")
    assert memory_sync.mirror(source, target, "Memory").ok and (target / "old.md").exists()
    (source / "old.md").unlink()
    held.add(memory_sync.RECORD)
    said = memory_sync.mirror(source, target, "Memory")
    assert not said.ok and "may be using it" in said.notice and (target / "old.md").exists()
    held.add(memory_sync.RECORD, reads=1)
    assert memory_sync.mirror(source, target, "Memory").ok and not (target / "old.md").exists()


def test_the_port_that_a_page_kept_is_kept_while_its_file_is_held(tmp_path, held):
    kept = tmp_path / WORKDIR / door.ADDRESS
    kept.parent.mkdir()
    kept.write_text(json.dumps({"port": ui.PORTS[5]}), encoding="utf-8")
    held.add(door.ADDRESS, reads=1)
    assert ui.Address(tmp_path).kept == ui.PORTS[5]
    held.add(door.ADDRESS)
    once = ui.Address(tmp_path)
    once.keep(ui.PORTS[6])
    held.clear()
    assert ui.Address(tmp_path).kept == ui.PORTS[5]


def test_the_newest_limit_of_a_context_stays_while_its_file_is_held(tmp_path, held):
    """A session that is looked at again tells of an older compaction."""
    newest, older = (sessions.Record("s", model="opus", auto_compaction=sessions.AutoCompaction(f"2026-0{month}-10T09:00:00Z", "opus", tokens)) for month, tokens in ((3, 190_000), (1, 90_000)))
    assert sessions.compacts_at(sessions.PROVIDERS["claude"], newest, "acme", tmp_path) == 190_000
    [kept] = tmp_path.rglob("limit*")
    for reads in (1, 2, 1000):
        held.add(kept.name, reads)
        sessions.compacts_at(sessions.PROVIDERS["claude"], older, "acme", tmp_path)
        assert held[kept.name] == max(reads - 2, 0), "a list of threads would wait for each"
        held.clear()
        assert sessions.compacts_at(sessions.PROVIDERS["claude"], older, "acme", tmp_path) == 190_000
