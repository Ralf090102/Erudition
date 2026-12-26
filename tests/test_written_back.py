"""A file that Erudition reads, changes and writes back holds more than what
is changed. Another program can hold it for a moment (a virus scanner on
Windows does): what couldn't be read is never written over."""

import datetime as dt
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import page_world
from erudition import capture, dailynote, gitsource, home, state, threadpage, threads
from erudition.dailynote import WORKDIR
from test_page_data import Page

NOW = dt.datetime(2026, 3, 10, 9, tzinfo=dt.timezone.utc)
TODAY = NOW.date()
OLD = "2026-03-09"


@pytest.fixture
def held(monkeypatch) -> Iterator[set[str]]:
    """The names of the files that another program holds. Whoever waits for
    one has waited its whole time after three tries."""
    names, tries, reads = set[str](), dict[str, int](), Path.read_bytes

    def read(path: Path) -> bytes:
        if path.name in names:
            tries[path.name] = tries.get(path.name, 0) + 1
            raise PermissionError(13, "It is being used by another process", str(path))
        return reads(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    monkeypatch.setattr(dailynote._retrying, "__defaults__", (0.02,))
    yield names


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
    try:
        change(vault)
    except PermissionError:
        pass
    held.clear()
    assert path.read_text(encoding="utf-8") == before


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
