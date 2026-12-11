"""
Erudition MCP Server
Exposes a configured markdown vault to an MCP-compatible agent (Claude Code,
Claude Desktop, or any other MCP client).

Generalizes eru-mcp's hardcoded-to-one-vault pattern: the vault path, the
memory-type taxonomy, and write durability are config-driven instead of
baked into this file. See erudition/config.py for resolution order.

search_notes times itself even though it is FTS5-backed: a query slower
than _SLOW_SEARCH_THRESHOLD_SECONDS (the linear-scan fallback, a huge
vault) gets a one-line nudge instead of staying silently slow. Write
previews cap their diff at _MAX_DIFF_LINES so overwriting a large note
can't flood the tool response.
"""

import contextlib
import contextvars
import datetime
import difflib
import functools
import os
import re
import time
from collections.abc import Callable
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from erudition import access, dailynote, logline, memory_sync, pending, refusals, search_index
from erudition.config import EruditionConfigError, load_config
from erudition.git_utils import commit_write
from erudition.interface import Interface, InterfaceError, load_interface
from erudition.lint import _PROVENANCE_RE as PROVENANCE_RE
from erudition.manifest import ManifestError, load_manifest
from erudition.scope import DEFAULT_PROJECTS_ROOT, AccountView, normalise
from erudition.search_index import SearchIndexUnavailable

try:
    _config = load_config()
except EruditionConfigError as exc:
    raise SystemExit(f"Erudition failed to start: {exc}") from exc

VAULT_PATH = _config.vault_path
REQUESTED_ACCOUNT = _config.scope
_LOCKS = access.LockCache(VAULT_PATH)

if REQUESTED_ACCOUNT:
    _lock = _LOCKS.get()
    try:
        access.run_as(access.current_account(VAULT_PATH, lock=_lock), REQUESTED_ACCOUNT, _lock)
    except access.AccessRefused as exc:
        if isinstance(_lock, access.AccessTable):
            raise SystemExit(f"Erudition failed to start as account {REQUESTED_ACCOUNT!r}: {exc}") from exc

mcp = FastMCP("erudition")

_SLOW_SEARCH_THRESHOLD_SECONDS = 0.3

_MAX_DIFF_LINES = 50

_SURFACE: contextvars.ContextVar[str] = contextvars.ContextVar("surface", default="mcp")


class _Refused(Exception):
    """A tool call refused part-way: the message is the tool's result."""


def _record(account: str, action: str, rule: str, path: str = "", zone: str | None = None) -> None:
    refusals.record(VAULT_PATH, account=account, action=action, path=path, zone=zone, rule=rule,
                    surface=_SURFACE.get())


def _view() -> AccountView | None:
    """The account this session runs as, decided on every call from the
    approved lock (re-read when it changes), or None for the personal
    account. When it may not run at all (lock missing or changed, account
    not approved), logs that and raises the tool's refusal."""
    lock = _LOCKS.get()
    account = access.current_account(VAULT_PATH, lock=lock)
    try:
        name = access.run_as(account, REQUESTED_ACCOUNT, lock)
    except access.AccessRefused as exc:
        _record(account.id, "use", f"lock: {lock.kind}" if isinstance(lock, access.LockProblem) else exc.detail)
        raise _Refused(f"Refused: {exc}.") from exc
    if name is None:
        return None
    assert isinstance(lock, access.AccessTable)
    return AccountView(name, lock, VAULT_PATH)


def _fail_closed(tool: Callable[..., str], personal_only: bool = False) -> Callable[..., str]:
    """Run the tool with its name as the refusal surface, and turn a refusal
    raised inside it into its result. A `personal_only` tool (the memory
    tools) refuses every other account."""

    @functools.wraps(tool)
    def wrapper(*args, **kwargs) -> str:
        token = _SURFACE.set(tool.__name__)
        try:
            if personal_only and (view := _view()) is not None:
                _record(view.account, "memory", "memory tools are personal-only")
                return f"Refused: {view.account} has no grant for memory tools."
            return tool(*args, **kwargs)
        except _Refused as refusal:
            return str(refusal)
        finally:
            _SURFACE.reset(token)

    return wrapper


_memory_tool = functools.partial(_fail_closed, personal_only=True)


def _refuse(view: AccountView, action: access.Action, path: str, decision: access.Decision | None = None) -> str:
    """Log a refusal with its full rule; return the text the account sees,
    which names only its own side (never the zone, the rule, or whether the
    path exists)."""
    found = decision or view.decision(path, action)
    _record(view.account, action, found.rule, path, found.zone)
    grant = {"read": "for this path", "write": "to write this path", "log": "to log to this project"}[action]
    return f"Refused: {view.account} has no grant {grant}."


def _visible(paths: list[str]) -> list[str]:
    """The vault-relative paths the account may read; all of them for the
    personal account. Every non-personal listing and search result passes here."""
    view = _view()
    return view.visible(paths) if view else list(paths)


def _notes_under(base: Path) -> list[str]:
    return [
        _note_to_vault_path(n)
        for n in sorted(base.rglob("*.md"))
        if ".obsidian" not in n.parts and ".erudition" not in n.parts
    ]


def _resolve(path: str) -> Path:
    """Resolve a vault-relative path and ensure it stays inside the vault."""
    resolved = (VAULT_PATH / path).resolve()
    if not resolved.is_relative_to(VAULT_PATH.resolve()):
        raise ValueError(f"Path escapes vault: {path}")
    return resolved


def _scoped_folder(folder: str) -> tuple[AccountView | None, Path]:
    """(the session's account, the folder to list or search), refusing a
    folder wholly outside what the account may read, or one that isn't there."""
    view = _view()
    if view is not None and view.covers_folder(folder) == "outside":
        raise _Refused(_refuse(view, "read", folder))
    base = _resolve(folder) if folder else VAULT_PATH
    if not base.exists():
        raise _Refused(f"Folder not found: {folder}")
    return view, base


def _vault_interface(view: AccountView | None) -> tuple[Interface | None, str | None]:
    """The vault's note interface, read fresh each call (the file is small
    and may change mid-session), plus a one-line warning when the manifest
    or the interface can't be read: the error itself for the personal
    account, access.CONFIG_ERROR for any other, since the error quotes the
    live manifest. (None, None): the vault declares none.
    """
    try:
        return load_interface(VAULT_PATH, load_manifest(VAULT_PATH, _config.manifest_path)), None
    except (ManifestError, InterfaceError) as exc:
        return None, f"⚠️ {access.CONFIG_ERROR if view else exc}"


def _log_interface(view: AccountView | None) -> Interface:
    """The note interface the Log tools need, or the calling tool's "is off"
    refusal when the vault declares none or it can't be read."""
    interface, warning = _vault_interface(view)
    if interface is None:
        reason = warning or "the vault declares no note interface ([notes] interface in its manifest)"
        raise _Refused(f"{_SURFACE.get()} is off: {reason}")
    return interface


def _under(rel_path: str, folder: str) -> bool:
    """Whether a vault-relative path is `folder` or inside it."""
    rel_path, folder = rel_path.replace("\\", "/").strip("/"), folder.replace("\\", "/").strip("/")
    return bool(folder) and (rel_path == folder or rel_path.startswith(folder + "/"))


def _note_to_vault_path(full_path: Path) -> str:
    """Convert absolute path to vault-relative string."""
    return str(full_path.relative_to(VAULT_PATH)).replace("\\", "/")


def _diff_preview(old: str, new: str, path: str) -> str:
    """Unified diff between old and new content, capped so a large note can't
    flood a tool response. Returns "(no changes)" if they're identical.
    """
    if old == new:
        return "(no changes)"
    diff_lines = list(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"{path} (current)",
            tofile=f"{path} (new)",
        )
    )
    text = "".join(diff_lines[:_MAX_DIFF_LINES])
    if len(diff_lines) > _MAX_DIFF_LINES:
        text += f"\n... diff truncated ({len(diff_lines) - _MAX_DIFF_LINES} more line(s))\n"
    return text


def _stamp_completed_tasks(old_content: str, new_content: str) -> str:
    """Auto-append a `✅ yyyy-MM-dd` completion date to any checked task-list
    line that's new or changed in this write and doesn't already carry a
    stamp. A live checkbox click in Obsidian's own UI fires an event Dataview
    listens for to record a completion date; a programmatic file write (the
    only kind this MCP server or a direct Claude Code edit ever does) never
    fires that event, so an unstamped `[x]` silently never shows up in
    Dashboard.md's "Recently completed" query. This closes that gap at the
    one choke point every vault write passes through, regardless of which
    project's Claude Code session called it.

    Only lines absent from old_content are touched — a write that happens to
    carry along a pre-existing, already-unstamped checked box (e.g. an
    unrelated append elsewhere in the same file) is left alone rather than
    retroactively back-dated to today.
    """
    old_lines = set(old_content.split("\n"))
    today = datetime.date.today().isoformat()
    # platform: Dataview's taskCompletionUseEmojiShorthand stamps a checked GFM task `✅ yyyy-MM-dd`.
    return "\n".join(
        f"{line} ✅ {today}"
        if line not in old_lines
        and re.match(r"^\s*(?:[-*+]|\d+\.)\s*\[[xX]\]", line)
        and not re.search(r"✅\s*\d{4}-\d{2}-\d{2}", line)
        else line
        for line in new_content.split("\n")
    )


def _locked_message(path: str) -> str:
    return (
        f"Nothing written: {path} is locked by another Erudition writer "
        f"(.erudition/{logline.LOCK_NAME}). Try again."
    )


def _index_written(rel: str) -> str | None:
    """Update the search index for a note Erudition just wrote, after the
    writer lock is released. The mtime is taken before the text is read: a
    write landing in between leaves the index with newer text under an older
    mtime, which the next search's mtime scan re-reads, never older text
    under the newest mtime, which it would trust."""
    target = VAULT_PATH / rel
    try:
        mtime = target.stat().st_mtime
        text = dailynote.read_text(target)
    except OSError:
        return None
    return search_index.update_file(VAULT_PATH, rel, text, mtime)


def _after_write(rel: str, action: str) -> str:
    """What a tool adds to its result for a note it just wrote: the
    search-index warning, then (with auto_commit) the commit warning, each
    in brackets, or ""."""
    warnings = [_index_written(rel), commit_write(VAULT_PATH, rel, action) if _config.auto_commit else None]
    return "".join(f" ({warning})" for warning in warnings if warning)


def _touched_by(text: str) -> tuple[set[str], tuple[int, int] | None, int | None]:
    """(names, (first, past-last) lines of the key, frontmatter end line) of
    a note's `touched_by`: inline `[a, b]`, a scalar, or a block list whose
    `- x` items may be indented or not. end is None without frontmatter."""
    lines = text.split("\n")
    fence = lines[0].strip() == "---"
    end = next((i for i in range(1, len(lines)) if fence and lines[i].strip() in ("---", "...")), 0)
    for i in range(1, end):
        key = re.match(r"touched_by\s*:(.*)$", lines[i])
        if not key:
            continue
        value = key.group(1).strip()
        stop = i + 1
        items: list[str] = []
        while stop < end and (lines[stop][:1] in (" ", "\t") or lines[stop].lstrip().startswith("-")):
            item = lines[stop].strip()
            if item.startswith("-"):
                items.append(item[1:].strip())
            stop += 1
        if value.startswith("[") and value.endswith("]"):
            items += value[1:-1].split(",")
        elif value:
            items.append(value)
        names = {name.strip().strip("'\"") for name in items} - {""}
        return names, (i, stop), end
    return set(), None, end or None


def _with_touched_by(text: str, names: set[str]) -> str:
    """`text` with its `touched_by` set to `names` (sorted, inline), the key
    dropped when `names` is empty. A note without frontmatter gets one
    holding only that key. Unchanged when the key already holds `names`."""
    have, span, end = _touched_by(text)
    if have == names and (span is not None or not names):
        return text
    line = f"touched_by: [{', '.join(sorted(names))}]"
    if end is None:
        return f"---\n{line}\n---\n" + text if names else text
    lines = text.split("\n")
    if span is not None:
        lines[span[0]:span[1]] = [line] if names else []
    else:
        lines.insert(end, line)
    return "\n".join(lines)


def _provenance(old: str, new: str, view: AccountView | None, rel: str) -> str:
    """`new` with the note's `touched_by` carried over from `old`: a
    non-personal account outside its own professional zone (by the written
    path or the one it resolves to) adds itself, and never sets names
    itself; the personal account's own names are kept."""
    recorded = _touched_by(old)[0]
    if view is None:
        return _with_touched_by(new, recorded | _touched_by(new)[0]) if recorded else new
    zones = {access.zone_of(view.table, rel)}
    try:
        zones.add(access.zone_of(view.table, _resolve(rel).relative_to(VAULT_PATH.resolve()).as_posix()))
    except (OSError, RuntimeError, ValueError):
        zones.add("unresolved")
    return _with_touched_by(new, recorded if zones == {f"professional/{view.account}"} else recorded | {view.account})


def _write_vault_file(
    path: str,
    content: str | Callable[[str | None], str],
    overwrite: bool,
    action: str,
    dry_run: bool,
) -> str:
    """Shared write path for anything that writes a whole file to the vault:
    resolves the path, enforces the overwrite guard, previews or writes, and
    applies the optional commit-after-write toggle. Returns the tool's result
    message. In dry_run mode, nothing is written — the return value describes
    what would happen instead.

    `content` is the new text, or a function from the current text (None when
    the note doesn't exist) to the new text, which may raise _Refused. The
    read, that function and the write all run under the vault's writer lock,
    so no other Erudition writer's update lands in between; the search-index
    update and the git commit run after the lock is released. A dry run takes
    no lock.

    A non-personal account writing outside its own professional zone adds
    itself to the note's `touched_by` frontmatter in the same write.
    """
    target = _resolve(path)
    if not path.endswith(".md"):
        return "Error: path must end with .md"
    view = _view()

    try:
        with contextlib.nullcontext() if dry_run else logline.vault_lock(VAULT_PATH):
            existed = target.exists()
            old_content, newline = dailynote.read(target) if existed else ("", None)
            new_content = content(old_content if existed else None) if callable(content) else content
            new_content = _stamp_completed_tasks(old_content, new_content)
            new_content = _provenance(old_content, new_content, view, normalise(path) or path)

            if existed and not overwrite:
                return f"Note already exists: {path}. Pass overwrite=True to replace it."

            if dry_run:
                if not existed:
                    preview = new_content if len(new_content) <= 2000 else new_content[:2000] + "\n... (truncated)"
                    return f"Dry run: would create {path}\n\n{preview}"
                return f"Dry run: would overwrite {path}\n\n{_diff_preview(old_content, new_content, path)}"

            _write_keeping_newline(target, new_content, newline)
    except TimeoutError:
        return _locked_message(path)
    except PermissionError as exc:
        return f"Nothing written: {path}: {exc}"

    result = f"Written: {path}" + _after_write(path, action)
    if existed and old_content != new_content:
        result += f"\n\n{_diff_preview(old_content, new_content, path)}"
    return result


def _append_index_entry(index_path: str, title: str, link_target: str, description: str) -> None:
    """Add a one-line pointer to a MEMORY.md-style index, unless one for this
    file already exists. Never refuses on an existing index — it's an append
    target, not a create-once note. Raises TimeoutError when another writer
    holds the vault's writer lock past its timeout.
    """
    target = _resolve(index_path)
    with logline.vault_lock(VAULT_PATH):
        existing, newline = dailynote.read(target) if target.exists() else ("", None)

        if f"({link_target})" in existing:
            return

        hook = "".join(f": {first}" for first in description.strip().splitlines()[:1])
        if existing and not existing.endswith("\n"):
            existing += "\n"

        _write_keeping_newline(target, f"{existing}- [{title}]({link_target}){hook}\n", newline)

    if _config.auto_commit:
        commit_write(VAULT_PATH, index_path, "update index")


def _write_keeping_newline(target: Path, text: str, newline: str | None) -> None:
    """Write `text` (`\\n` newlines) with the newline the note already used,
    or the platform's for a new note, so an edit never rewrites every line."""
    text = text.replace("\r\n", "\n").replace("\n", newline or os.linesep)
    dailynote.write_atomic(VAULT_PATH, target, text, newline="")


@mcp.tool()
@_fail_closed
def read_note(path: str) -> str:
    """
    Read the contents of a note in the vault.

    Args:
        path: Vault-relative path, e.g. "03-Resources/Claude/Claude-Code-Overview.md"
    """
    path = _scoped_path(path, "read")
    target = _resolve(path)
    if not target.exists():
        return f"Note not found: {path}"
    if not target.suffix == ".md":
        return f"Not a markdown file: {path}"
    return dailynote.read_text(target)


@mcp.tool()
@_fail_closed
def list_notes(folder: str = "") -> str:
    """
    List all markdown notes in a vault folder (recursive).

    Args:
        folder: Vault-relative folder path. Empty string lists the entire vault.
    """
    return "\n".join(_visible(_notes_under(_scoped_folder(folder)[1]))) or "No notes found."


def _matching_lines(rel: str, terms: list[str]) -> list[str]:
    """The note's lines that contain any of `terms`, as `  L<n>: <line>`.
    Picks lines to show; whether the note is a result was decided before."""
    try:
        content = (VAULT_PATH / rel).read_text(encoding="utf-8")
    except OSError:
        return []
    return [
        f"  L{i+1}: {line.strip()}"
        for i, line in enumerate(content.splitlines())
        if any(term in line.lower() for term in terms)
    ]


@mcp.tool()
@_fail_closed
def search_notes(query: str, folder: str = "", include_archive: bool = False) -> str:
    """
    Search note contents for a query string (case-insensitive). Backed by a
    rebuildable SQLite FTS5 index, so it's token-based, not raw substring
    matching: "wid*" matches "widgets", a bare "idget" does not the way a
    plain substring scan would. Supports FTS5 phrase ("exact phrase") and
    boolean (AND/OR/NOT) syntax. Returns matching file paths and the lines
    that matched.

    Args:
        query: Text to search for
        folder: Limit search to this vault-relative folder (optional)
        include_archive: If False (default), notes in the vault's archive
            folder (from its note interface) are left out, unless `folder`
            itself is inside the archive.
    """
    view, base = _scoped_folder(folder)
    interface = None if include_archive else _vault_interface(view)[0]
    archive = interface.folders.archive if interface else ""
    if folder and _under(_note_to_vault_path(base), archive):
        archive = ""

    start = time.perf_counter()
    # platform: an FTS5 query marks a prefix with `*` and a phrase with `"`, and AND/OR/NOT are operators, not words.
    terms = [w for w in query.lower().replace("*", " ").replace('"', " ").split() if w not in ("and", "or", "not")]
    unlit = ["  (matched by the search index; no single line to highlight)"]
    try:
        indexed, note_count = search_index.search(VAULT_PATH, query)
        paths = [rel for rel in indexed if (VAULT_PATH / rel).is_relative_to(base)]
    except SearchIndexUnavailable:
        paths, note_count, terms, unlit = _notes_under(base), None, [query.lower()], []
    candidates = [rel for rel in _visible(paths) if not _under(rel, archive)]
    results = []
    for rel in candidates:
        lines = _matching_lines(rel, terms) or unlit
        if lines:
            results.append(f"{rel}\n" + "\n".join(lines))

    elapsed = time.perf_counter() - start

    if note_count is None:
        note_count = len(candidates)
    if view is not None and elapsed >= _SLOW_SEARCH_THRESHOLD_SECONDS:
        note_count = len(_visible(_notes_under(VAULT_PATH)))

    if not results:
        output = f"No matches for account '{view.name}'." if view else f"No matches found for: {query}"
    else:
        output = f"Found {len(results)} note(s) matching '{query}':\n\n" + "\n\n".join(results)

    if elapsed >= _SLOW_SEARCH_THRESHOLD_SECONDS:
        output += (
            f"\n\n(Took {elapsed * 1000:.0f}ms across {note_count} note(s), even backed by "
            "the FTS index. If this keeps happening, the per-search staleness check may be "
            "worth revisiting.)"
        )

    return output


@mcp.tool()
@_fail_closed
def rebuild_search_index() -> str:
    """
    Force a full rebuild of the search index from scratch. search_notes
    already self-heals from a cheap per-search staleness check, so this is
    mostly a manual escape hatch: recovery after something unexpected, or
    just peace of mind after a large batch of external edits.
    """
    view = _view()
    try:
        changed = search_index.rebuild_index(VAULT_PATH)
    except SearchIndexUnavailable as exc:
        return f"Search index unavailable: {exc}"
    if view is not None:
        return f"Rebuilt search index: {len(_visible(_notes_under(VAULT_PATH)))} note(s) for account '{view.name}'."
    return f"Rebuilt search index: {changed} note(s) indexed."


@mcp.tool()
@_fail_closed
def write_note(path: str, content: str, overwrite: bool = False, dry_run: bool = False) -> str:
    """
    Write a note to the vault.

    Args:
        path: Vault-relative path, e.g. "00-Inbox/my-idea.md"
        content: Full markdown content to write
        overwrite: If False (default), refuses to overwrite an existing note
        dry_run: If True, write nothing and return a preview instead: the new
            content for a brand-new note, or a diff against the existing one.
    """
    path = _scoped_path(path, "write")
    action = "overwrite" if _resolve(path).exists() else "write"
    return _write_vault_file(path, content, overwrite, action, dry_run)


def _scoped_path(path: str, action: access.Action) -> str:
    """`path` in the form the account's check saw it, refusing when the
    account may not read (or write) it. The tool then touches the checked
    path, never the raw one: on POSIX a backslash is a file-name character,
    so a backslash path can check as inside a notes folder yet open a
    personal note once `..` is applied."""
    view = _view()
    if view is None:
        return path
    decision = view.decision(path, action)
    clean = normalise(path) if decision.allowed else None
    if clean is None:
        raise _Refused(_refuse(view, action, path, decision))
    return clean


_LIST_ITEM_RE = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])[ \t]")


@mcp.tool()
@_fail_closed
def append_to_note(path: str, content: str, dry_run: bool = False) -> str:
    """
    Append content to the end of a note, creating it (and any parent folders)
    if it doesn't exist yet. A single blank line is inserted between existing
    content and the appended content, except when list items are appended to
    a note that ends in a list item: they join that list directly.

    Args:
        path: Vault-relative path, e.g. "Memory/CURRENT.md"
        content: Markdown content to append
        dry_run: If True, write nothing and return a preview (diff) instead.
    """
    path = _scoped_path(path, "write")
    if not path.endswith(".md"):
        return "Error: path must end with .md"

    def appended(existing: str | None) -> str:
        existing = existing or ""
        if existing:
            if not existing.endswith("\n"):
                existing += "\n"
            continues_list = _LIST_ITEM_RE.match(existing.rsplit("\n", 2)[-2]) and _LIST_ITEM_RE.match(content)
            if not existing.endswith("\n\n") and not continues_list:
                existing += "\n"
        return existing + content

    return _write_vault_file(path, appended, True, "append", dry_run)


@mcp.tool()
@_fail_closed
def str_replace_in_note(
    path: str, old_string: str, new_string: str, dry_run: bool = False
) -> str:
    """
    Replace one exact, uniquely-matching string within an existing note, in
    place. Unlike append_to_note (adds to the end) or write_note (replaces
    the whole file), this edits just the matched span — for a small
    correction to one part of a note without disturbing the rest. Refuses
    rather than guessing when old_string doesn't appear exactly once: a
    silent first-match or replace-all here could quietly corrupt content
    nobody meant to touch, which cuts against the same durability-over-
    cleverness posture the rest of this module follows (see write_note's
    overwrite guard).

    Args:
        path: Vault-relative path to an existing .md note.
        old_string: The exact text to find. Must appear exactly once in the
            note, or the call is refused.
        new_string: The text to replace it with.
        dry_run: If True, write nothing and return a preview (diff) instead.
    """
    path = _scoped_path(path, "write")

    def replaced(old_content: str | None) -> str:
        if old_content is None:
            raise _Refused(f"Note not found: {path}")
        count = old_content.count(old_string)
        if count == 0:
            raise _Refused(f"No match found for the given string in {path}.")
        if count > 1:
            raise _Refused(
                f"Ambiguous: found {count} matches for the given string in {path}. "
                "Include more surrounding context so it matches exactly once."
            )
        return old_content.replace(old_string, new_string, 1)

    return _write_vault_file(path, replaced, True, "edit", dry_run)


@mcp.tool()
@_fail_closed
def append_log_line(
    project: str,
    what: str,
    outcome: str = "",
    source: str = "manual",
    id: str = "",
    date: str = "",
) -> str:
    """
    Log one event to a Daily note's `## Log` as
    `- [[project]] what → outcome (source) ^id`. Creates the Daily note from
    the vault's template if it doesn't exist and adds a `## Log` section if
    it's missing. Needs the vault's note interface (`[notes] interface` in
    its manifest).

    Args:
        project: The project or area note the event belongs to, as a link
            target (e.g. "Erudition"). A name that matches no note is still
            written, with a warning.
        what: What happened, one line.
        outcome: What it led to (optional), written after "→".
        source: "manual" for a line written in a live session (default), or
            one of the vault's automated sources such as "auto:git".
        id: A session id or commit sha. Required for automated sources; an id
            already in that Daily note means the event is already logged and
            nothing is written.
        date: YYYY-MM-DD of the Daily note to write to (default: today).
    """
    view = _view()
    interface = _log_interface(view)
    if view is not None:
        root = interface.folders.projects
        decision = access.decide_log(view.table, view.account, project.strip(), VAULT_PATH, root)
        if not decision.allowed:
            return _refuse(view, "log", f"[[{project.strip()}]]", decision)
        project = view.project_named(project, root) or project

    try:
        result = logline.append_log_line(VAULT_PATH, interface, project, what, outcome, source, id, date,
                                         account=view.account if view else "")
    except TimeoutError as exc:
        return f"Not logged: {exc}. Try again."
    return result.message + (_after_write(result.path, "log") if result.status == "written" else "")


@mcp.tool()
@_fail_closed
def list_pending(days: int = 14) -> str:
    """
    List draft Log lines waiting for review: the `## Log (pending)` sections
    of the last `days` days' Daily notes, newest first. The transcript digest
    writes one per work session; approve, edit or discard them with
    resolve_pending.
    """
    view = _view()
    interface = _log_interface(view)
    items, errors = pending.list_pending(VAULT_PATH, interface, days)
    if view is not None:
        items = pending.scope_lines(items, view, interface.folders.projects)
        errors = pending.unread_count(errors)
    return pending.format_list(items, errors)


@mcp.tool()
@_fail_closed
def resolve_pending(
    approve: list[str] | None = None,
    discard: list[str] | None = None,
    edits: dict[str, str] | None = None,
) -> str:
    """
    Review draft Log lines by id (the `^id` at the end of each line from
    list_pending). Approving moves a line to the end of its Daily's `## Log`;
    discarding deletes it, and the digest never writes it again.

    Args:
        approve: Ids to approve, or ["all"].
        discard: Ids to discard, or ["all"].
        edits: {id: "what → outcome"} to approve with new text; start the
            value with "[[Project]] " to change the project too.
    """
    view = _view()
    interface = _log_interface(view)
    approve, discard, edits = approve or [], discard or [], edits or {}
    refused: list[str] = []
    if view is not None:
        approve, discard, edits, refused = _scoped_review(view, interface, approve, discard, edits)
        if not (approve or discard or edits):
            return "\n".join(refused) or f"Nothing to resolve for account '{view.name}'."
    try:
        report = pending.resolve_pending(VAULT_PATH, interface, approve, discard, edits,
                                         account=view.account if view else "")
    except TimeoutError as exc:
        return f"Nothing changed: {exc}. Try again."
    return "\n".join(refused + [report.message()]) + "".join(_after_write(rel, "review") for rel in report.paths)


def _scoped_review(
    view: AccountView, interface: Interface, approve: list[str], discard: list[str], edits: dict[str, str]
) -> tuple[list[str], list[str], dict[str, str], list[str]]:
    """The account's share of a resolve_pending request, plus one refusal per
    id or edit it may not touch. An id it can't log to and an id that
    doesn't exist get the same refusal."""
    root = interface.folders.projects
    items, _ = pending.list_pending(VAULT_PATH, interface, 60)
    allowed = [item.id for item in pending.scope_lines(items, view, root)]
    projects = {p.casefold() for p in view.projects(root)}
    refused: list[str] = []

    def not_found(id: str) -> str:
        _record(view.account, "log", "pending id not among the account's lines", f"id {id}"[:64])
        return f"Refused: id {id} not found."

    def keep(ids: list[str]) -> list[str]:
        if list(ids) == ["all"]:
            return list(allowed)
        refused.extend(not_found(id) for id in ids if id not in allowed)
        return [id for id in ids if id in allowed]

    kept_approve, kept_discard = keep(approve), keep(discard)
    kept_edits = {}
    for id, text in edits.items():
        if id not in allowed:
            refused.append(not_found(id))
            continue
        lead = re.match(r"^\[\[([^\]]+)\]\]\s", " ".join(text.split()) + " ")
        if lead:
            target = lead.group(1).replace("[", "").replace("]", "").replace("|", "").strip()
            if target.casefold() not in projects:
                decision = access.decide_log(view.table, view.account, target, VAULT_PATH, root)
                refused.append(_refuse(view, "log", f"[[{target}]]", decision))
                continue
        kept_edits[id] = text
    return kept_approve, kept_discard, kept_edits, refused


@mcp.tool()
@_fail_closed
def recent_log(project: str = "", days: int = 14) -> str:
    """
    Read recent Log lines: the `## Log` lines (not pending drafts) of the
    Daily notes from the last `days` days, today included, newest first, as
    written. In a scoped session only the scope's projects are shown.

    Args:
        project: Only lines about this project or area (e.g. "Erudition").
            Empty for all.
        days: How many days back to read (default 14).
    """
    view = _view()
    interface = _log_interface(view)
    project = project.strip()
    projects: set[str] | None = {project} if project else None
    if view is not None:
        root = interface.folders.projects
        named = view.project_named(project, root) if project else None
        if project and named is None:
            decision = access.decide_log(view.table, view.account, project, VAULT_PATH, root)
            return _refuse(view, "log", f"[[{project}]]", decision)
        projects = {named} if named else set(view.projects(root))
    entries = logline.read_log_lines(VAULT_PATH, interface, projects, days, "newest")
    if not entries:
        return f"No Log lines in the last {days} day(s)."
    return "\n".join(f"{entry.date.isoformat()} {entry.line}" for entry in entries)


@mcp.tool()
@_fail_closed
def scope_info() -> str:
    """
    Which part of the vault this session can see: "personal (full vault)",
    or the account's ID, its zones with the actions granted on each, how
    many deny entries it has, and the projects it may log to.
    """
    view = _view()
    if view is None:
        return "personal (full vault)"
    interface = _vault_interface(view)[0]
    root = interface.folders.projects if interface else DEFAULT_PROJECTS_ROOT
    account = view.table.accounts[view.account]
    zones = "; ".join(f"{g.zone} ({', '.join(g.allow)})" for g in account.grants) or "none"
    return "\n".join([
        f"Account: {view.name}",
        f"Zones: {zones}",
        f"Deny entries: {view.deny_count()}",
        f"Projects: {', '.join(sorted(view.projects(root))) or 'none'}",
    ])


@mcp.tool()
@_memory_tool
def list_memory_types() -> str:
    """
    List the vault's configured memory taxonomy: the valid `type` values for
    save_memory, and what each one is for.
    """
    return "\n".join(f"{name}: {kind.description}" for name, kind in sorted(_config.taxonomy.items()))


@mcp.tool()
@_memory_tool
def save_memory(
    type: str,
    name: str,
    description: str,
    content: str,
    sessions: str = "",
    overwrite: bool = False,
    dry_run: bool = False,
) -> str:
    """
    Save a typed memory to the vault, enforcing the configured taxonomy
    instead of freeform write_note. Writes "{memory_folder}/{type}_{slug}.md"
    with standard memory frontmatter (name, description, metadata.type, plus
    sessions and updated), then adds a one-line pointer to
    "{memory_folder}/MEMORY.md" if one isn't already there for this file.

    When the vault declares a note interface, its [memory] table can require
    `sessions` and a provenance tag in the body; a memory missing either is
    refused. A file past the memory size tier is still written, with a warning.

    Args:
        type: Must be one of the vault's configured taxonomy types (see the
            list_memory_types tool, or the erudition.toml [taxonomy.*] tables).
        name: Short, descriptive title for this memory (used to derive the filename).
        description: One-line summary — becomes the MEMORY.md index entry's hook.
        content: The memory's body content (markdown). Each rule should carry
            where it came from: "(stated YYYY-MM-DD)" for something the user
            said, "(adopted YYYY-MM-DD)" for something agreed in a session.
        sessions: The sessions this memory came from (e.g. dates or session
            ids), written to the frontmatter.
        overwrite: If False (default), refuses to overwrite an existing memory file.
        dry_run: If True, write nothing (and don't touch the index) — return a
            preview instead.
    """
    if type not in _config.taxonomy:
        valid = ", ".join(sorted(_config.taxonomy))
        return f"Unknown memory type '{type}'. Valid types: {valid}."

    interface, warning = _vault_interface(None)
    sessions = sessions.strip()
    if interface is not None:
        if interface.memory.require_sessions and not sessions:
            return (
                "Not saved: this vault requires `sessions` on every memory "
                "(the sessions it came from, e.g. 2026-12-05)."
            )
        if interface.memory.require_provenance and not PROVENANCE_RE.search(content):
            return (
                "Not saved: this vault requires a provenance tag in the body: "
                "(stated YYYY-MM-DD) for something the user said, or "
                "(adopted YYYY-MM-DD) for something agreed in a session."
            )

    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "untitled"
    filename = f"{type}_{slug}.md"
    text = (
        "---\n"
        f"name: {slug}\n"
        f"description: {description}\n"
        "metadata:\n"
        f"  type: {type}\n"
        + (f"sessions: {sessions}\n" if sessions else "")
        + f"updated: {datetime.date.today().isoformat()}\n"
        "---\n\n" + content
    )
    result = _write_vault_file(f"{_config.memory_folder}/{filename}", text, overwrite, "save memory", dry_run)

    if result.startswith("Written:"):
        index_path = f"{_config.memory_folder}/MEMORY.md"
        try:
            _append_index_entry(index_path, name, filename, description)
            result += f"; indexed in {index_path}"
        except TimeoutError:
            result += f"; not indexed: {_locked_message(index_path)}"
        except PermissionError as exc:
            result += f"; not indexed: {index_path}: {exc}"
    if interface is not None and result.startswith(("Written:", "Dry run")):
        size_warning = _memory_size_warning(interface, text)
        if size_warning:
            result += f"\n{size_warning}"
    if warning:
        result += f"\n{warning} (memory checks off)"
    return result


def _memory_size_warning(interface: Interface, text: str) -> str | None:
    """`⚠ N KB past caution|action` against the memory size tier, else None."""
    tier = interface.tier_for("memory")
    if tier is None:
        return None
    kb = len(text.encode("utf-8")) / 1024
    for label, limit in (("action", tier.action), ("caution", tier.caution)):
        if kb > limit:
            return f"⚠ {kb:.1f} KB past {label} ({limit:g} KB): split it or trim it"
    return None


@mcp.tool()
@_memory_tool
def sync_memory() -> str:
    """
    Mirror every file (including subfolders) in the vault's memory folder out
    to a local memory directory (e.g. Claude Code's own per-project memory
    folder), so writing a memory once in the vault doesn't also require a
    manual second write elsewhere. One-way: vault to local, since the vault
    is the source of truth — local files with no vault-side counterpart are
    deleted so the local folder stays a true mirror rather than only ever
    growing. Goes to local_memory_dir if configured (env var or
    erudition.toml), else Claude Code's per-project memory folder for this
    vault. Refuses, changing nothing, if the vault's memory folder is missing.
    """
    target = memory_sync.destination(_config.local_memory_dir, None, VAULT_PATH)
    return memory_sync.mirror(_resolve(_config.memory_folder), target, _config.memory_folder)[1]


if __name__ == "__main__":
    from erudition.cli import main

    main()
