"""Unit tests for erudition/search_index.py — the FTS5 layer directly, no
server/config involved.
"""

import sqlite3
from contextlib import closing

import pytest

from erudition import search_index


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


def test_update_file_returns_a_warning_and_does_not_raise_when_locked(tmp_path, monkeypatch):
    # By the time update_file() runs, the note write to disk has already
    # succeeded (see _write_vault_file in server.py) — a locked database
    # (e.g. a concurrent writer) must degrade to a warning, mirroring
    # commit_write()'s best-effort pattern in git_utils.py, never propagate
    # and turn an already-successful write into an unhandled exception.
    note = tmp_path / "a.md"
    note.write_text("hello", encoding="utf-8")

    def _raise_locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(search_index, "_upsert_file", _raise_locked)

    warning = search_index.update_file(tmp_path, "a.md", "hello", note.stat().st_mtime)

    assert warning is not None
    assert "search index update skipped" in warning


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
