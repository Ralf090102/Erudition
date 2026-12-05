"""Rebuildable SQLite FTS5 search index for Erudition, layered on top of the
vault purely as a derived cache. Never a second source of truth: the index
lives at "{vault_path}/.erudition/search.db", excluded from search/list
results the same way ".obsidian" already is, and any file changed outside
Erudition (hand-edited, git checkout) is caught on the next search via a
cheap mtime comparison and reindexed automatically.

See WHY.md's "Search: an index, kept honest about its trade-offs" section
for the reasoning and the token-based-matching trade-off worth knowing about.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from erudition.workdir import ensure as ensure_workdir


class SearchIndexUnavailable(RuntimeError):
    """Raised when the sqlite3 build in use doesn't have FTS5 compiled in."""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS file_meta (
    path TEXT PRIMARY KEY,
    mtime REAL NOT NULL
);
"""

_FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts
USING fts5(path UNINDEXED, content, tokenize='porter unicode61');
"""


def _index_path(vault_path: Path) -> Path:
    return vault_path / ".erudition" / "search.db"


def open_index(vault_path: Path) -> sqlite3.Connection:
    """Open (creating if needed) the FTS index for a vault.

    Raises SearchIndexUnavailable if this Python's sqlite3 build doesn't
    have FTS5 compiled in — callers should catch this and fall back to a
    plain linear scan rather than let the server crash over it.
    """
    db_path = _index_path(vault_path)
    ensure_workdir(db_path.parent)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(_SCHEMA)
        conn.execute(_FTS_SCHEMA)
        conn.commit()
    except sqlite3.OperationalError as exc:
        conn.close()
        raise SearchIndexUnavailable(
            f"FTS5 is not available in this Python's sqlite3 build: {exc}"
        ) from exc
    return conn


def _upsert_file(conn: sqlite3.Connection, rel_path: str, content: str, mtime: float) -> None:
    conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel_path,))
    conn.execute("INSERT INTO notes_fts (path, content) VALUES (?, ?)", (rel_path, content))
    conn.execute(
        "INSERT INTO file_meta (path, mtime) VALUES (?, ?) "
        "ON CONFLICT(path) DO UPDATE SET mtime = excluded.mtime",
        (rel_path, mtime),
    )


def _remove_file(conn: sqlite3.Connection, rel_path: str) -> None:
    conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel_path,))
    conn.execute("DELETE FROM file_meta WHERE path = ?", (rel_path,))


def update_file(vault_path: Path, rel_path: str, content: str, mtime: float) -> str | None:
    """Update a single file's index entry immediately after Erudition writes
    it, so writes made through the tool don't have to wait for the next
    search's staleness pass to become searchable.

    By the time this runs, the note write to disk has already succeeded (see
    _write_vault_file in server.py) — so this has to be best-effort past the
    FTS5-availability check too: a locked database (e.g. a concurrent writer,
    the same class of contention git_utils.py's commit_write already guards
    against for git's own lock file) must degrade to a warning, never
    propagate and turn an already-successful write into an unhandled
    exception. Returns None on success (or when the index is unavailable at
    all — search_notes falls back to a linear scan regardless), or a short
    warning string on lock-contention failure, the same shape as
    commit_write()'s return value in git_utils.py.
    """
    try:
        conn = open_index(vault_path)
    except SearchIndexUnavailable:
        return None
    try:
        _upsert_file(conn, rel_path, content, mtime)
        conn.commit()
        return None
    except sqlite3.OperationalError as exc:
        return f"search index update skipped: {exc}"
    finally:
        conn.close()


def sync_index(conn: sqlite3.Connection, vault_path: Path) -> int:
    """Bring the index up to date with the vault via a cheap mtime scan:
    reindex anything new or changed, drop anything deleted. Returns the
    number of files reindexed.
    """
    on_disk: dict[str, float] = {}
    for note_path in vault_path.rglob("*.md"):
        if ".obsidian" in note_path.parts or ".erudition" in note_path.parts:
            continue
        rel_path = str(note_path.relative_to(vault_path)).replace("\\", "/")
        on_disk[rel_path] = note_path.stat().st_mtime

    indexed = dict(conn.execute("SELECT path, mtime FROM file_meta").fetchall())

    changed = 0
    for rel_path, mtime in on_disk.items():
        if indexed.get(rel_path) != mtime:
            note_path = vault_path / rel_path
            try:
                content = note_path.read_text(encoding="utf-8")
            except OSError:
                continue
            _upsert_file(conn, rel_path, content, mtime)
            changed += 1

    for rel_path in set(indexed) - set(on_disk):
        _remove_file(conn, rel_path)
        changed += 1

    if changed:
        conn.commit()
    return changed


def rebuild_index(vault_path: Path) -> int:
    """Full rebuild: drop everything and reindex from scratch. The manual
    escape hatch behind the rebuild_search_index tool.
    """
    conn = open_index(vault_path)
    try:
        conn.execute("DELETE FROM notes_fts")
        conn.execute("DELETE FROM file_meta")
        conn.commit()
        return sync_index(conn, vault_path)
    finally:
        conn.close()


def search(vault_path: Path, query: str) -> tuple[list[str], int]:
    """Return (vault-relative paths of notes whose content matches an FTS5
    query, total note count scanned for staleness), after syncing the index
    against any on-disk changes first.

    A query that isn't valid FTS5 syntax (an unbalanced quote, a bare
    leading hyphen, etc.) is retried as a literal phrase rather than
    erroring out — most callers just want to search for some text, not
    write an FTS5 query expression.
    """
    conn = open_index(vault_path)
    try:
        try:
            sync_index(conn, vault_path)
        except sqlite3.OperationalError:
            # Best-effort: search against whatever's already indexed rather
            # than let lock contention (a concurrent writer) turn a
            # read-only search into an error. Deliberately a separate
            # try/except from the query retry below, which is about FTS5
            # syntax, not lock contention.
            pass
        note_count = conn.execute("SELECT COUNT(*) FROM file_meta").fetchone()[0]
        try:
            rows = conn.execute(
                "SELECT path FROM notes_fts WHERE notes_fts MATCH ? ORDER BY rank", (query,)
            ).fetchall()
        except sqlite3.OperationalError:
            phrase = '"' + query.replace('"', '""') + '"'
            rows = conn.execute(
                "SELECT path FROM notes_fts WHERE notes_fts MATCH ? ORDER BY rank", (phrase,)
            ).fetchall()
        return [row[0] for row in rows], note_count
    finally:
        conn.close()
