"""A file that Erudition reads, changes and writes back holds more than what
is changed. Another program can hold it for a moment (a virus scanner on
Windows does): what couldn't be read is never written over."""

import datetime as dt
import json
from collections.abc import Callable
from pathlib import Path

import pytest

import page_world
from erudition import capture, dailynote, digest, git_utils, gitsource, home, memory_sync, pending, refusals, sessions, state, syncing, threadpage, threads, ui
from erudition.dailynote import WORKDIR
from erudition.vault import Vault
from test_digest import WIDGET_SID
from test_digest import world as digested  # noqa: F401
from test_memory_mirror import world as mirrored  # noqa: F401
from test_page_data import Page
from test_sync_cut_off import _all_came_in, behind, cut_off, machines, session, world  # noqa: F401

NOW = dt.datetime(2026, 3, 10, 9, tzinfo=dt.timezone.utc)
TODAY = NOW.date()
OLD = "2026-03-09"


class Holds(dict[str, float]):
    """The names of the files that another program holds, and how many more
    times each can't be read."""

    def add(self, name: str, reads: float = float("inf")) -> None:
        self[name] = reads


@pytest.fixture
def held(monkeypatch) -> Holds:
    """Whoever waits for a file has waited its whole time after three tries."""
    names, reads = Holds(), Path.read_bytes

    def read(path: Path) -> bytes:
        if names.get(path.name, 0) > 0:
            names[path.name] -= 1
            raise PermissionError(13, "It is being used by another process", str(path))
        return reads(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(dailynote._retrying, "__defaults__", (0.02,))
    return names


def _groups(vault: Path) -> None:
    threadpage.fold_group(vault, "personal", "bread", True)


def _settings(vault: Path) -> None:
    threadpage.save_settings(vault, "personal", {"near_limit": 70})


def _counts(vault: Path) -> None:
    threadpage.count(vault, "personal", next(iter(threadpage.COUNTED)), TODAY)


def _map(vault: Path) -> None:
    threads._remember(vault, {"p-new": "/code/new"})


def _digest(vault: Path) -> None:
    state.mark(vault, "new", "approved")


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
    assert [("in use" in one, "nothing was digested" in one) for one in said.errors] == [(True, True)] * (reads > 1)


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
    untrue, and the second draft would be left behind."""
    vault = page_world.build(tmp_path, monkeypatch)
    page = Page()
    page.close()
    held.add("digest-state.json")
    said = pending.resolve_pending(vault, Vault.of(page.server.config).interface, discard=["d1", "d2"], today=TODAY)
    assert said.discarded == ["d1", "d2"] and not said.failed
    assert all(f"{id}, which may be drafted again (Held)" in said.unrecorded for id in ("d1", "d2"))
    assert not any(f"^{id}" in note.read_text(encoding="utf-8") for note in (vault / "Daily").rglob("*.md") for id in ("d1", "d2"))


def test_a_memory_that_was_deleted_goes_from_the_mirror_though_its_record_was_held(mirrored, held):  # noqa: F811
    source, target = mirrored.vault / "Memory", mirrored.vault.parent / "mirror"
    mirrored.memory("old.md", "Old.\n")
    assert memory_sync.mirror(source, target, "Memory").ok and (target / "old.md").exists()
    (source / "old.md").unlink()
    held.add(memory_sync.RECORD)
    said = memory_sync.mirror(source, target, "Memory")
    assert not said.ok and "in use" in said.notice and (target / "old.md").exists()
    held.add(memory_sync.RECORD, reads=1)
    assert memory_sync.mirror(source, target, "Memory").ok and not (target / "old.md").exists()


def test_the_port_that_a_page_kept_is_kept_while_its_file_is_held(tmp_path, held):
    kept = tmp_path / WORKDIR / ui.ADDRESS
    kept.parent.mkdir()
    kept.write_text(json.dumps({"port": ui.PORTS[5]}), encoding="utf-8")
    held.add(ui.ADDRESS, reads=1)
    assert ui.Address(tmp_path).kept == ui.PORTS[5]
    held.add(ui.ADDRESS)
    once = ui.Address(tmp_path)
    once.keep(ui.PORTS[6])
    held.clear()
    assert ui.Address(tmp_path).kept == ui.PORTS[5]


def test_the_newest_limit_of_a_context_stays_while_its_file_is_held(tmp_path, held):
    """A session that is looked at again tells of an older compaction."""
    newest, older = (sessions.Record("s", model="opus", auto_compaction=sessions.AutoCompaction(f"2026-0{month}-10T09:00:00Z", "opus", tokens)) for month, tokens in ((3, 190_000), (1, 90_000)))
    assert sessions.compacts_at(sessions.PROVIDERS["claude"], newest, "acme", tmp_path) == 190_000
    [kept] = tmp_path.rglob("limit*")
    for reads in (1, 2, float("inf")):
        held.add(kept.name, reads)
        sessions.compacts_at(sessions.PROVIDERS["claude"], older, "acme", tmp_path)
        held.clear()
        assert sessions.compacts_at(sessions.PROVIDERS["claude"], older, "acme", tmp_path) == 190_000
