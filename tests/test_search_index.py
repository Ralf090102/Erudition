"""Unit tests for erudition/search_index.py — the FTS5 layer directly, no
server/config involved.
"""

import contextlib
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import pytest

import pace
from erudition import logline, search_index


def test_open_index_creates_the_db_file(tmp_path):
    conn = search_index.open_index(tmp_path)
    conn.close()
    assert (tmp_path / ".erudition" / "search.db").exists()


def test_open_index_raises_search_index_unavailable_without_fts5(tmp_path, monkeypatch):
    real_connect = sqlite3.connect

    class _NoFTS5Connection:
        def execute(self, sql, *a, **kw):
            if "fts5" in sql.lower():
                raise sqlite3.OperationalError("no such module: fts5")
            return real_connect(":memory:").execute(sql, *a, **kw)

        def close(self):
            pass

    monkeypatch.setattr(search_index.sqlite3, "connect", lambda *a, **kw: _NoFTS5Connection())
    with pytest.raises(search_index.SearchIndexUnavailable):
        search_index.open_index(tmp_path)


def test_sync_index_indexes_new_files(tmp_path):
    (tmp_path / "a.md").write_text("hello widgets\n", encoding="utf-8")
    conn = search_index.open_index(tmp_path)
    changed = search_index.sync_index(conn, tmp_path)
    assert changed == 1
    row = conn.execute("SELECT path FROM file_meta").fetchone()
    assert row == ("a.md",)
    conn.close()


def test_sync_index_is_a_no_op_when_nothing_changed(tmp_path):
    (tmp_path / "a.md").write_text("hello\n", encoding="utf-8")
    conn = search_index.open_index(tmp_path)
    search_index.sync_index(conn, tmp_path)
    assert search_index.sync_index(conn, tmp_path) == 0
    conn.close()


def test_sync_index_reindexes_on_mtime_change(tmp_path):
    note = tmp_path / "a.md"
    note.write_text("original\n", encoding="utf-8")
    conn = search_index.open_index(tmp_path)
    search_index.sync_index(conn, tmp_path)

    note.write_text("updated content\n", encoding="utf-8")
    note.touch()  # force a distinct mtime even on fast filesystems
    changed = search_index.sync_index(conn, tmp_path)

    assert changed == 1
    content = conn.execute("SELECT content FROM notes_fts WHERE path = 'a.md'").fetchone()[0]
    assert "updated content" in content
    conn.close()


def test_sync_index_drops_deleted_files(tmp_path):
    note = tmp_path / "a.md"
    note.write_text("hello\n", encoding="utf-8")
    conn = search_index.open_index(tmp_path)
    search_index.sync_index(conn, tmp_path)

    note.unlink()
    changed = search_index.sync_index(conn, tmp_path)

    assert changed == 1
    assert conn.execute("SELECT * FROM file_meta").fetchall() == []
    assert conn.execute("SELECT * FROM notes_fts").fetchall() == []
    conn.close()


def test_sync_index_excludes_obsidian_and_erudition_folders(tmp_path):
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "config.md").write_text("x", encoding="utf-8")
    (tmp_path / ".erudition").mkdir()
    (tmp_path / ".erudition" / "notes.md").write_text("x", encoding="utf-8")
    (tmp_path / "real.md").write_text("x", encoding="utf-8")

    conn = search_index.open_index(tmp_path)
    search_index.sync_index(conn, tmp_path)
    paths = {row[0] for row in conn.execute("SELECT path FROM file_meta").fetchall()}
    conn.close()

    assert paths == {"real.md"}


def test_search_finds_exact_term(tmp_path):
    (tmp_path / "a.md").write_text("something about widgets\n", encoding="utf-8")
    matched, count = search_index.search(tmp_path, "widgets")
    assert matched == ["a.md"]
    assert count == 1


def test_search_supports_prefix_queries(tmp_path):
    (tmp_path / "a.md").write_text("talking about widgetry today\n", encoding="utf-8")
    matched, _ = search_index.search(tmp_path, "widget*")
    assert matched == ["a.md"]


def test_search_no_match_returns_empty(tmp_path):
    (tmp_path / "a.md").write_text("nothing relevant\n", encoding="utf-8")
    matched, count = search_index.search(tmp_path, "zzz")
    assert matched == []
    assert count == 1


def test_search_falls_back_to_phrase_on_invalid_fts5_syntax(tmp_path):
    # A bare unbalanced quote is invalid FTS5 syntax; search() should retry
    # it as a literal phrase instead of raising.
    (tmp_path / "a.md").write_text('a note with a " quote in it\n', encoding="utf-8")
    matched, _ = search_index.search(tmp_path, '"unbalanced')
    assert isinstance(matched, list)  # didn't raise


def test_update_file_makes_a_write_immediately_searchable(tmp_path):
    # update_file() is only ever called right after the caller actually wrote
    # the file to disk (see _write_vault_file in server.py) — search()'s own
    # staleness sync would otherwise treat a DB-only entry as a deleted file
    # and drop it again, so the test has to create the file too.
    note = tmp_path / "new.md"
    note.write_text("brand new gizmology content", encoding="utf-8")
    search_index.update_file(tmp_path, "new.md", "brand new gizmology content", note.stat().st_mtime)
    with closing(search_index.open_index(tmp_path)) as conn:
        assert conn.execute("SELECT path FROM notes_fts").fetchall() == [("new.md",)]
    matched, _ = search_index.search(tmp_path, "gizmology")
    assert matched == ["new.md"]


@pytest.mark.parametrize("step", ["_upsert_file", "sqlite3.connect"])
def test_update_file_returns_a_warning_and_does_not_raise_when_locked(tmp_path, monkeypatch, step):
    # By the time update_file() runs, the note write to disk has already
    # succeeded (see _write_vault_file in server.py) — a locked database
    # (e.g. a concurrent writer) must degrade to a warning, mirroring
    # commit_write()'s best-effort pattern in git_utils.py, never propagate
    # and turn an already-successful write into an unhandled exception.
    note = tmp_path / "a.md"
    note.write_text("hello", encoding="utf-8")

    def _raise_locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(f"erudition.search_index.{step}", _raise_locked)

    warning = search_index.update_file(tmp_path, "a.md", "hello", note.stat().st_mtime)

    assert warning is not None
    assert "search index update skipped" in warning


def damaged(vault, how="what its error can't be read for"):
    """The index of this vault, its file damaged."""
    search_index.rebuild_index(vault)
    db = vault / ".erudition/search.db"
    db.write_bytes(DAMAGES[how](db.read_bytes()))
    return db


DAMAGES = {
    "no index at all": lambda whole: b"not a database, " * 200,
    "its middle overwritten": lambda whole: whole[:8192] + b"\xa5" * (len(whole) - 8192),
    "what its error can't be read for": lambda whole: whole.replace(b"CREATE TABLE file_meta", b"CREATE T\xadBLE file_meta"),
    "a format that isn't known": lambda whole: whole[:44] + b"\0\0\0\x09" + whole[48:],
}


@pytest.mark.parametrize("how", DAMAGES)
def test_a_damaged_index_is_a_warning_for_a_write_and_is_made_anew_by_a_rebuild(tmp_path, how):
    """A write that raises here is made again by the agent, though the note has it."""
    for number in range(40):
        (tmp_path / f"{number}.md").write_text(f"hello {number} " * 200, encoding="utf-8")
    db = damaged(tmp_path, how)
    note = tmp_path / "0.md"
    said = search_index.update_file(tmp_path, "0.md", "hello", note.stat().st_mtime)
    assert said is None if how == "a format that isn't known" else said and said.startswith("search index update skipped: ")
    db.with_name("search.db-journal").write_bytes(b"of the damaged one")
    assert search_index.rebuild_index(tmp_path) == 40
    assert search_index.search(tmp_path, "hello")[1] == 40
    assert search_index.update_file(tmp_path, "0.md", "hello", note.stat().st_mtime) is None


@pytest.mark.parametrize("why, said", [
    ("held", "database is locked"), ("not to be written", "readonly database"), ("without FTS5", "no such module"),
])
def test_a_rebuild_keeps_an_index_that_is_not_damaged(tmp_path, monkeypatch, why, said):
    """It would take the index away from the program that writes it, or for good."""
    (tmp_path / "a.md").write_text("hello", encoding="utf-8")
    search_index.rebuild_index(tmp_path)
    db = tmp_path / ".erudition/search.db"
    was, real = (db.stat().st_ino, db.read_bytes()), sqlite3.connect
    with closing(real(db, isolation_level=None)) as other:
        if why == "held":
            monkeypatch.setattr(sqlite3, "connect", lambda path: real(path, timeout=0))
            other.execute("BEGIN IMMEDIATE")
        elif why == "not to be written":
            db.chmod(0o444)
        else:
            monkeypatch.setattr(search_index, "_PAGE_TABLES", ["CREATE VIRTUAL TABLE new USING fts_of_another_python(text)"])
        with pytest.raises((sqlite3.OperationalError, search_index.SearchIndexUnavailable), match=said):
            search_index.rebuild_index(tmp_path)
    db.chmod(0o644)
    assert (db.stat().st_ino, db.read_bytes()) == was


def test_search_degrades_gracefully_when_sync_index_is_locked(tmp_path, monkeypatch):
    (tmp_path / "a.md").write_text("something about widgets\n", encoding="utf-8")

    def _raise_locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(search_index, "sync_index", _raise_locked)

    # Must not raise — search() should fall back to whatever's already
    # indexed rather than let lock contention turn a read into an error.
    matched, count = search_index.search(tmp_path, "widgets")
    assert isinstance(matched, list)
    assert isinstance(count, int)


def test_rebuild_index_reindexes_everything(tmp_path):
    (tmp_path / "a.md").write_text("hello\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("world\n", encoding="utf-8")
    (tmp_path / "c.md").write_text("gone soon\n", encoding="utf-8")
    search_index.search(tmp_path, "gone")
    (tmp_path / "c.md").unlink()
    changed = search_index.rebuild_index(tmp_path)
    assert changed == 2
    assert search_index.search(tmp_path, "gone") == ([], 2)


def _pages(vault, words):
    with closing(search_index.open_index(vault)) as conn:
        search_index.sync_index(conn, vault)
        return [page.path for page in search_index.matching_pages(conn, words)]


def test_the_page_index_finds_every_prefix_of_a_word(tmp_path):
    (tmp_path / "a.md").write_text("The organization met.\n", encoding="utf-8")
    word = "organization"
    missed = [word[:n] for n in range(3, len(word) + 1) if _pages(tmp_path, [word[:n]]) != ["a.md"]]
    assert missed == []


def test_an_index_made_by_an_older_version_gains_its_pages(tmp_path):
    """The older version's tables say the note is up to date; only its own
    table is."""
    note = tmp_path / "a.md"
    note.write_text("widgets\n", encoding="utf-8")
    (tmp_path / ".erudition").mkdir()
    with closing(sqlite3.connect(tmp_path / ".erudition" / "search.db")) as conn:
        conn.execute("CREATE TABLE file_meta (path TEXT PRIMARY KEY, mtime REAL NOT NULL)")
        conn.execute("CREATE VIRTUAL TABLE notes_fts USING fts5(path UNINDEXED, content, tokenize='porter unicode61')")
        conn.execute("INSERT INTO file_meta VALUES ('a.md', ?)", (note.stat().st_mtime,))
        conn.execute("INSERT INTO notes_fts VALUES ('a.md', 'widgets')")
        conn.commit()
    assert _pages(tmp_path, ["widg"]) == ["a.md"]
    assert search_index.search(tmp_path, "widgets") == (["a.md"], 1)


def test_a_note_that_takes_the_id_of_a_found_one_is_not_shown_as_it(tmp_path):
    """Between finding a note and reading its text, another process may have
    put a hidden note in its row."""
    (tmp_path / "open.md").write_text("widgets\n", encoding="utf-8")
    with search_index.current_index(tmp_path) as conn:
        def reindexed(path: str) -> bool:
            search_index._drop_page(conn, "open.md")
            search_index._upsert_page(conn, "hidden.md", "widgets SECRET\n", 1.0)
            return path == "open.md"

        assert list(search_index.matching_pages(conn, ["widgets"], reindexed)) == []


def test_the_page_index_follows_update_delete_and_rebuild(tmp_path):
    note = tmp_path / "a.md"
    note.write_text("first\n", encoding="utf-8")
    assert _pages(tmp_path, ["first"]) == ["a.md"]
    note.write_text("second\n", encoding="utf-8")
    search_index.update_file(tmp_path, "a.md", "second\n", note.stat().st_mtime)
    assert (_pages(tmp_path, ["first"]), _pages(tmp_path, ["second"])) == ([], ["a.md"])
    search_index.rebuild_index(tmp_path)
    assert _pages(tmp_path, ["second"]) == ["a.md"]
    note.unlink()
    assert _pages(tmp_path, ["second"]) == []


def test_a_link_that_leads_nowhere_does_not_stop_the_index(tmp_path):
    (tmp_path / "a.md").write_text("widgets\n", encoding="utf-8")
    try:
        (tmp_path / "gone.md").symlink_to(tmp_path / "nothing.md")
    except OSError:
        pytest.skip("symlinks need a privilege here")
    assert search_index.search(tmp_path, "widgets") == (["a.md"], 1)


OLD_TABLES = (
    "CREATE TABLE file_meta (path TEXT PRIMARY KEY, mtime REAL NOT NULL)",
    "CREATE VIRTUAL TABLE notes_fts USING fts5(path UNINDEXED, content, tokenize='porter unicode61')",
)
SEARCHES = """\
import sys, time
from pathlib import Path
from erudition import search_index
vault, me = Path(sys.argv[1]), sys.argv[2]
(vault / f"ready-{me}").touch()
while not (vault / "go").exists():
    time.sleep(0.001)
found, count = search_index.search(vault, "widgets")
print(len(found), count)
"""


def test_processes_that_search_at_once_after_an_upgrade_all_get_their_answer(tmp_path):
    """Version 0.14.1's index has no pages, so each process finds every note
    missing there."""
    (tmp_path / ".erudition").mkdir()
    with closing(sqlite3.connect(tmp_path / ".erudition" / "search.db")) as conn:
        for statement in OLD_TABLES:
            conn.execute(statement)
        for n in range(400):
            note = tmp_path / f"{n}.md"
            note.write_text(f"# {n}\nwidgets [[{n + 1}]]\n", encoding="utf-8")
            conn.execute("INSERT INTO file_meta VALUES (?, ?)", (note.name, note.stat().st_mtime))
            conn.execute("INSERT INTO notes_fts VALUES (?, 'widgets')", (note.name,))
        conn.commit()
    running = [subprocess.Popen([sys.executable, "-c", SEARCHES, str(tmp_path), str(n)], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8") for n in range(4)]
    deadline = time.monotonic() + 60
    while len(list(tmp_path.glob("ready-*"))) < len(running) and time.monotonic() < deadline:
        time.sleep(0.01)
    (tmp_path / "go").touch()
    answers = [process.communicate(timeout=60) for process in running]
    assert answers == [("400 400\n", "")] * len(running)
    assert len(_pages(tmp_path, ["widgets"])) == 400


def test_a_search_with_nothing_new_waits_for_no_writer(tmp_path):
    (tmp_path / "a.md").write_text("widgets\n", encoding="utf-8")
    search_index.search(tmp_path, "widgets")
    with closing(sqlite3.connect(tmp_path / ".erudition" / "search.db")) as writer:
        writer.execute("BEGIN IMMEDIATE")
        start = time.perf_counter()
        assert search_index.search(tmp_path, "widgets") == (["a.md"], 1)
        assert time.perf_counter() - start < 4


@pytest.mark.parametrize("odd", ["a folder", "held open"])
def test_what_cant_be_indexed_makes_no_search_wait(tmp_path, monkeypatch, odd):
    """A folder named like a note, and a note another program holds open for
    itself. The second stands in for Windows' sharing violation: opening it
    fails although its permissions allow it."""
    (tmp_path / "a.md").write_text("widgets\n", encoding="utf-8")
    if odd == "a folder":
        (tmp_path / "x.md").mkdir()
    else:
        (tmp_path / "x.md").write_text("widgets\n", encoding="utf-8")
        real = Path.open

        def held(path, *args, **more):
            if path.name == "x.md":
                raise PermissionError(13, "used by another process")
            return real(path, *args, **more)

        monkeypatch.setattr(Path, "open", held)
    assert search_index.search(tmp_path, "widgets") == (["a.md"], 1)
    with closing(sqlite3.connect(tmp_path / ".erudition" / "search.db")) as writer:
        writer.execute("BEGIN IMMEDIATE")
        start = time.perf_counter()
        assert search_index.search(tmp_path, "widgets") == (["a.md"], 1)
        assert time.perf_counter() - start < 4
    monkeypatch.undo()
    if odd == "held open":
        assert search_index.search(tmp_path, "widgets")[1] == 2


def _linked(text: str) -> set[str]:
    return {raw for raw, wiki in search_index._links(search_index.parsed("a.md", text)) if not wiki}


@pytest.mark.parametrize("text, targets", [
    ("[a](b.md)", {"b.md"}), ("[a](<b c.md>)", {"b c.md"}), ('[a](b.md "A (b) title")', {"b.md"}),
    ("[a](b(1).md)", {"b(1"}), ("[a](b[1].md)", {"b[1].md"}), ("[a](b c.md) [d](e.md#f)", {"b c.md", "e.md#f"}),
    ("[![i](i.png)](b.md)", {"i.png", "b.md"}), ("[a](https://example.com) [b](//x)", set()), ("[a]() [b](c.md", set()),
    ('[a](b.md   "t")', {"b.md"}), ('[a](<b.md> "t")', {"b.md"}), ("[a](b.md 't')", {"b.md 't'"}),
    ('[a](b.md "t"x)', {'b.md "t"x'}), ("[a](" + "b" * 1000 + ")", {"b" * 1000}), ("[a](" + "b" * 1001 + ")", set()),
])
def test_the_links_of_ordinary_lines(text, targets):
    """What 0.15's first index found for them, kept."""
    assert _linked(text) == targets


UNCLOSED = pytest.mark.parametrize("piece", ["](", "](<", '](a "', "](" + " " * 900, "](a" + " " * 900 + '"', "[[", "[[a|", "`", "![](", "# "])


def found_after(tmp_path: Path, piece: str, lines: int) -> list[str]:
    """What a search finds of a new vault whose one note has these lines, and then the word."""
    vault = Path(tempfile.mkdtemp(dir=tmp_path))
    (vault / "a.md").write_text(((piece * 10_000)[:9_990] + "\n") * lines + "widgets\n", encoding="utf-8")
    return search_index.search(vault, "widgets")[0]


@UNCLOSED
def test_a_megabyte_of_unclosed_links_costs_little(tmp_path, piece):
    """And what stands after them is found. The time is the next test's."""
    assert found_after(tmp_path, piece, 2) == ["a.md"]


@pytest.mark.speed
@UNCLOSED
def test_a_megabyte_of_unclosed_links_takes_no_time(tmp_path, within, piece):
    """The first pattern took from 1 to 44 s on a machine where this takes 0.1."""
    assert within.passes(lambda: found_after(tmp_path, piece, 105), pace.SLOW) == ["a.md"]


def _write(vault: Path, rel: str, text: str) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_index_holds_the_newest_text_when_another_write_lands_after_the_lock(server, vault_path, monkeypatch):
    """Writer A releases the lock, writer B rewrites the note, then A updates
    the search index: the index must not pair A's text with B's mtime."""
    _write(vault_path, "03-Resources/X.md", "# X\n\nfirst version\n")
    real_lock = logline.vault_lock

    @contextlib.contextmanager
    def lock_then_other_writer(vault):
        with real_lock(vault):
            yield
        (vault_path / "03-Resources/X.md").write_text("# X\n\nwombat from writer B\n", encoding="utf-8")

    monkeypatch.setattr(logline, "vault_lock", lock_then_other_writer)
    server.write_note("03-Resources/X.md", "# X\n\nquokka from writer A\n", overwrite=True)
    monkeypatch.setattr(logline, "vault_lock", real_lock)

    assert "03-Resources/X.md" in server.search_notes("wombat")
