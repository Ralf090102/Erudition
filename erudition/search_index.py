"""Rebuildable SQLite FTS5 search index for Erudition, layered on top of the
vault purely as a derived cache. Never a second source of truth: the index
lives at "{vault_path}/.erudition/search.db", excluded from search/list
results the same way ".obsidian" already is, and any file changed outside
Erudition (hand-edited, git checkout) is caught on the next search via a
cheap mtime comparison and reindexed automatically.

See WHY.md's "Search: an index, kept honest about its trade-offs" section
for the reasoning and the token-based-matching trade-off worth knowing about.

Two sets of tables share the database. `notes_fts` holds word stems and
answers the MCP tools. The page's reader (`reader.py`) uses `pages`,
`pages_fts` (whole words, so a word is found from its first letters) and
`page_links`. Each set keeps its own mtimes: an older Erudition that still
runs on the machine updates only the first.
"""

from __future__ import annotations

import fnmatch
import re
import sqlite3
import stat
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from erudition import access, lint
from erudition.dailynote import ensure_workdir

MAX_LINK_CHARS = 1000
MAX_HEADING_MARKS = 8
MAX_LINKED_LINE = 10_000
MAX_EMBED_SCAN = 400_000

_MD_LINK_RE = re.compile(r"\]\(<?((?:(?!\]\()[^)>\n]){1,1000}?)>?(?:(?<!\s)\s++\"[^\"]*+\")?\)")
_EXTERNAL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|//")
_PAGE_TABLES = (
    "CREATE TABLE IF NOT EXISTS pages (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, mtime REAL NOT NULL)",
    "CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(title, name, content, tokenize='unicode61')",
    "CREATE TABLE IF NOT EXISTS page_links (page INTEGER NOT NULL, name TEXT NOT NULL, "
    "target TEXT NOT NULL, wiki INTEGER NOT NULL)",
    "CREATE INDEX IF NOT EXISTS page_links_by_name ON page_links (name)",
    "CREATE INDEX IF NOT EXISTS page_links_by_page ON page_links (page)",
)


class SearchIndexUnavailable(RuntimeError):
    """Raised when the sqlite3 build in use doesn't have FTS5 compiled in."""


@dataclass(frozen=True)
class Page:
    """One note as the page's reader searches it."""

    path: str
    title: str
    content: str


@dataclass(frozen=True)
class Link:
    """A link as its note has it: a wikilink's inside (`wiki`), or the
    target of a markdown link."""

    source: str
    title: str
    target: str
    wiki: bool


def parsed(rel: str, content: str) -> lint.Note:
    """The note as the index reads it, in time that grows with its length."""
    lines = content.replace("\r\n", "\n").split("\n")
    return lint.parse_note(rel, "\n".join(map(_bounded_line, lines)), len(content))


def _bounded_line(line: str) -> str:
    """The line without what costs lint's patterns the square of its length:
    empty when it is very long, and without the `!` of its images (which no
    index holds) when they are too many for the pattern that looks for them."""
    if len(line) > MAX_LINKED_LINE:
        return ""
    return line.replace("![", " [") if line.count("![") * len(line) > MAX_EMBED_SCAN else line


def page_title(rel: str, note: lint.Note) -> str:
    """A note's H1 without link brackets or emphasis, else its file name."""
    heading = next((title for _, level, title in note.headings if level == 1), "")
    return re.sub(r"\[\[|\]\]|[*_`]", "", heading).strip() or stem(rel)


def stem(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    return name[:-3] if name.lower().endswith(".md") else name


def wiki_splits(raw: str) -> Iterator[tuple[str, str]]:
    """Each way to read a wikilink's target as (note, heading): a file name
    may hold a `#`, so the longest note name comes first."""
    target = raw.split("|", 1)[0].rstrip("\\").strip()
    yield target, ""
    for at in reversed([m.start() for m in re.finditer("#", target)][:MAX_HEADING_MARKS]):
        yield target[:at].strip(), target[at + 1:].strip()


def link_names(target: str, wiki: bool) -> set[str]:
    """The note names (lower case, no folder, no `.md`) a link may mean."""
    notes = [note for note, _ in wiki_splits(target)] if wiki else [target.split("#", 1)[0]]
    paths = {form.replace("\\", "/") for note in notes for form in (note, unquote(note))}
    return {stem(path).strip().lower() for path in paths} - {""}


def _links(note: lint.Note) -> set[tuple[str, bool]]:
    """The note's links into the vault, as (target, is a wikilink)."""
    found = {(raw, True) for _, raw in note.links}
    for _, line in note.prose:
        found |= {(raw, False) for raw in _MD_LINK_RE.findall(line) if not _EXTERNAL_RE.match(raw)}
    return {(raw, wiki) for raw, wiki in found if len(raw) <= MAX_LINK_CHARS}


def open_index(vault_path: Path) -> sqlite3.Connection:
    """Open (creating if needed) the FTS index for a vault.

    Raises SearchIndexUnavailable if this Python's sqlite3 build doesn't
    have FTS5 compiled in — callers should catch this and fall back to a
    plain linear scan rather than let the server crash over it.
    """
    conn = sqlite3.connect(ensure_workdir(vault_path / ".erudition") / "search.db")
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS file_meta (path TEXT PRIMARY KEY, mtime REAL NOT NULL)")
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts "
            "USING fts5(path UNINDEXED, content, tokenize='porter unicode61')"
        )
        for statement in _PAGE_TABLES:
            conn.execute(statement)
    except sqlite3.OperationalError as exc:
        conn.close()
        raise SearchIndexUnavailable(
            f"FTS5 is not available in this Python's sqlite3 build: {exc}"
        ) from exc
    except BaseException:
        conn.close()
        raise
    return conn


FAILED = (sqlite3.Error, UnicodeDecodeError)
"""What an index that is held or damaged raises. platform: Python can't read the text of some errors of a damaged index, and raises the second for it."""

_NOT_DAMAGED = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_NOMEM,
                sqlite3.SQLITE_READONLY}


def _is_damaged(exc: BaseException | None) -> bool:
    """Whether an error means that the index itself is broken: not one that is
    held, a full disk, or a sqlite3 without FTS5."""
    if isinstance(exc, SearchIndexUnavailable):
        exc = exc.__cause__
    if not isinstance(exc, sqlite3.OperationalError):
        return isinstance(exc, FAILED)
    code = getattr(exc, "sqlite_errorcode", None)
    return code is not None and code & 0xFF not in _NOT_DAMAGED and "no such module" not in str(exc)


def _upsert_file(conn: sqlite3.Connection, rel_path: str, content: str, mtime: float) -> None:
    _upsert_note(conn, rel_path, content, mtime)
    _upsert_page(conn, rel_path, content, mtime)


def _upsert_note(conn: sqlite3.Connection, rel_path: str, content: str, mtime: float) -> None:
    conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel_path,))
    conn.execute("INSERT INTO notes_fts (path, content) VALUES (?, ?)", (rel_path, content))
    conn.execute(
        "INSERT INTO file_meta (path, mtime) VALUES (?, ?) "
        "ON CONFLICT(path) DO UPDATE SET mtime = excluded.mtime",
        (rel_path, mtime),
    )


def _upsert_page(conn: sqlite3.Connection, rel_path: str, content: str, mtime: float) -> None:
    _drop_page(conn, rel_path)
    note = parsed(rel_path, content)
    page = conn.execute("INSERT INTO pages (path, mtime) VALUES (?, ?)", (rel_path, mtime)).lastrowid
    conn.execute("INSERT INTO pages_fts (rowid, title, name, content) VALUES (?, ?, ?, ?)",
                 (page, page_title(rel_path, note), stem(rel_path), content))
    conn.executemany("INSERT INTO page_links (page, name, target, wiki) VALUES (?, ?, ?, ?)",
                     [(page, name, raw, wiki) for raw, wiki in _links(note) for name in link_names(raw, wiki)])


def _drop_page(conn: sqlite3.Connection, rel_path: str) -> None:
    for (page,) in conn.execute("SELECT id FROM pages WHERE path = ?", (rel_path,)).fetchall():
        conn.execute("DELETE FROM pages_fts WHERE rowid = ?", (page,))
        conn.execute("DELETE FROM page_links WHERE page = ?", (page,))
        conn.execute("DELETE FROM pages WHERE id = ?", (page,))


def update_file(vault_path: Path, rel_path: str, content: str, mtime: float) -> str | None:
    """Update a single file's index entry immediately after Erudition writes
    it, so writes made through the tool don't have to wait for the next
    search's staleness pass to become searchable.

    By the time this runs, the note write to disk has already succeeded (see
    _write_vault_file in server.py) — so this has to be best-effort past the
    FTS5-availability check too: a locked database (e.g. a concurrent writer,
    the same class of contention git_utils.py's commit_write already guards
    against for git's own lock file) or a damaged one must degrade to a
    warning, never propagate and turn an already-successful write into an
    unhandled exception. Returns None on success (or when the index is
    unavailable at all — search_notes falls back to a linear scan
    regardless), or a short warning string, the same shape as commit_write()'s
    return value in git_utils.py.
    """
    try:
        conn = open_index(vault_path)
    except SearchIndexUnavailable:
        return None
    except FAILED as exc:
        return f"search index update skipped: {exc}"
    with closing(conn):
        try:
            with _writing(conn):
                _upsert_file(conn, rel_path, content, mtime)
        except FAILED as exc:
            return f"search index update skipped: {exc}"
    return None


def sync_index(conn: sqlite3.Connection, vault_path: Path) -> int:
    """Bring the index up to date with the vault via a cheap mtime scan:
    reindex anything new or changed, drop anything deleted. Returns the
    number of files reindexed.

    The write lock is taken only when something is stale, and what is stale
    is looked up again under it: another process may have indexed it while
    this one waited.
    """
    on_disk = _note_mtimes(vault_path)
    if _is_current(conn, vault_path, on_disk):
        return 0
    with _writing(conn):
        return _reindex_stale(conn, vault_path)


@contextmanager
def _writing(conn: sqlite3.Connection) -> Iterator[None]:
    """One write transaction, its lock held from the start, so what is read
    in it stays true until the commit. Rolled back on any error."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _indexed(conn: sqlite3.Connection) -> tuple[dict[str, float], dict[str, float]]:
    """The mtimes of `notes_fts` and of `pages`, by path."""
    return (dict(conn.execute("SELECT path, mtime FROM file_meta").fetchall()),
            dict(conn.execute("SELECT path, mtime FROM pages").fetchall()))


def _is_current(conn: sqlite3.Connection, vault_path: Path, on_disk: dict[str, float]) -> bool:
    """Whether a writer would find nothing to do. A note nobody here may open
    stays unindexed, so it counts as nothing."""
    return all(table.keys() <= on_disk.keys()
               and not any(table.get(rel) != mtime and _readable(vault_path / rel)
                           for rel, mtime in on_disk.items())
               for table in _indexed(conn))


def _readable(note: Path) -> bool:
    # platform: os.access doesn't see that another program holds the file open for itself, as Windows lets it.
    try:
        with note.open("rb") as file:
            file.read(1)
    except OSError:
        return False
    return True


def _reindex_stale(conn: sqlite3.Connection, vault_path: Path) -> int:
    on_disk = _note_mtimes(vault_path)
    indexed, pages = _indexed(conn)
    changed = 0
    for rel_path, mtime in on_disk.items():
        stale_note, stale_page = indexed.get(rel_path) != mtime, pages.get(rel_path) != mtime
        if stale_note or stale_page:
            try:
                content = (vault_path / rel_path).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if stale_note:
                _upsert_note(conn, rel_path, content, mtime)
            if stale_page:
                _upsert_page(conn, rel_path, content, mtime)
            changed += 1

    for rel_path in (set(indexed) | set(pages)) - set(on_disk):
        conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel_path,))
        conn.execute("DELETE FROM file_meta WHERE path = ?", (rel_path,))
        _drop_page(conn, rel_path)
        changed += 1
    return changed


def notes_under(folder: Path) -> Iterator[Path]:
    """The notes in `folder` and below it, as they are named, but for those of
    Obsidian and Erudition; through no link and no junction, which can lead in
    a circle."""
    for at, _, names in access.walk(folder):
        if ".obsidian" not in at.parts and ".erudition" not in at.parts:
            yield from (at / name for name in names if fnmatch.fnmatch(name, "*.md"))


def _note_mtimes(vault_path: Path) -> dict[str, float]:
    """Every note's mtime. A note that went away meanwhile, a link that leads
    nowhere and a folder named like a note are left out."""
    found = {}
    for note in notes_under(vault_path):
        try:
            status = note.stat()
        except OSError:
            continue
        if stat.S_ISREG(status.st_mode):
            found[str(note.relative_to(vault_path)).replace("\\", "/")] = status.st_mtime
    return found


def rebuild_index(vault_path: Path) -> int:
    """Full rebuild: drop everything and reindex from scratch. The manual
    escape hatch behind the rebuild_search_index tool. An index that is
    damaged is removed first, and its journal, which would damage the next.
    """
    try:
        return _all_indexed(vault_path)
    except (*FAILED, SearchIndexUnavailable) as exc:
        if not _is_damaged(exc):
            raise
        for name in ("search.db-journal", "search.db-wal", "search.db-shm", "search.db"):
            (vault_path / ".erudition" / name).unlink(missing_ok=True)
        return _all_indexed(vault_path)


def _all_indexed(vault_path: Path) -> int:
    with closing(open_index(vault_path)) as conn, _writing(conn):
        conn.execute("DELETE FROM notes_fts")
        conn.execute("DELETE FROM file_meta")
        for table in ("pages_fts", "page_links", "pages"):
            conn.execute(f"DELETE FROM {table}")
        return _reindex_stale(conn, vault_path)


@contextmanager
def current_index(vault_path: Path) -> Iterator[sqlite3.Connection]:
    """The index, brought up to date with the vault first when no other
    writer holds it."""
    with closing(open_index(vault_path)) as conn:
        try:
            sync_index(conn, vault_path)
        except sqlite3.OperationalError:
            # platform: SQLite raises OperationalError while a concurrent writer locks it; search what's indexed.
            pass
        yield conn


def search(vault_path: Path, query: str) -> tuple[list[str], int]:
    """Return (vault-relative paths of notes whose content matches an FTS5
    query, total note count scanned for staleness), after syncing the index
    against any on-disk changes first.

    A query that isn't valid FTS5 syntax (an unbalanced quote, a bare
    leading hyphen, etc.) is retried as a literal phrase rather than
    erroring out — most callers just want to search for some text, not
    write an FTS5 query expression.
    """
    match = "SELECT path FROM notes_fts WHERE notes_fts MATCH ? ORDER BY rank"
    with current_index(vault_path) as conn:
        note_count = conn.execute("SELECT COUNT(*) FROM file_meta").fetchone()[0]
        try:
            rows = conn.execute(match, (query,)).fetchall()
        except sqlite3.OperationalError:
            rows = conn.execute(match, ('"' + query.replace('"', '""') + '"',)).fetchall()
        return [row[0] for row in rows], note_count


def matching_pages(conn: sqlite3.Connection, words: list[str],
                   wanted: Callable[[str], bool] = lambda path: True) -> Iterator[Page]:
    """The notes that hold every one of `words` from its start, in title,
    file name or text. `words` are letters and digits only. The text of a
    note whose path isn't `wanted` is never read."""
    query = " AND ".join(f'"{word}"*' for word in words)
    found = conn.execute("SELECT pages.id, pages.path FROM pages_fts "
                         "JOIN pages ON pages.id = pages_fts.rowid WHERE pages_fts MATCH ?", (query,)).fetchall()
    for page, path in found:
        if wanted(path):
            # platform: SQLite gives a deleted row's id to the next one, so another process may have put a note there.
            for row in conn.execute("SELECT pages.path, pages_fts.title, pages_fts.content FROM pages JOIN pages_fts "
                                    "ON pages_fts.rowid = pages.id WHERE pages.id = ? AND pages.path = ?", (page, path)):
                yield Page(*row)


def links_named(conn: sqlite3.Connection, name: str) -> list[Link]:
    """Every link that may mean a note of this name (as `link_names` has it)."""
    rows = conn.execute("SELECT pages.path, pages_fts.title, page_links.target, page_links.wiki FROM page_links "
                        "JOIN pages ON pages.id = page_links.page JOIN pages_fts ON pages_fts.rowid = pages.id "
                        "WHERE page_links.name = ?", (name,))
    return [Link(path, title, target, bool(wiki)) for path, title, target, wiki in rows]


def read_pages(vault_path: Path) -> Iterator[tuple[Page, list[Link]]]:
    """Every note with its links, read from disk: what the reader falls back
    to when there is no index."""
    for rel in _note_mtimes(vault_path):
        try:
            content = (vault_path / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        note = parsed(rel, content)
        title = page_title(rel, note)
        yield Page(rel, title, content), [Link(rel, title, raw, wiki) for raw, wiki in _links(note)]
