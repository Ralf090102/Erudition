"""What every writer of a vault note does around its write: `touched_by`
provenance before it, the search index and the commit after it. Shared by the
MCP server and the owner's page, which can't import the server (it resolves
its own vault at import).
"""

from __future__ import annotations

import re
from pathlib import Path

from erudition import access, dailynote, search_index
from erudition.access import AccountView
from erudition.git_utils import commit_write


def index_written(vault: Path, rel: str) -> str | None:
    """Update the search index for a note Erudition just wrote, after the
    writer lock is released. The mtime is taken before the text is read: a
    write landing in between leaves the index with newer text under an older
    mtime, which the next search's mtime scan re-reads, never older text
    under the newest mtime, which it would trust."""
    target = vault / rel
    try:
        mtime = target.stat().st_mtime
        text = dailynote.read_text(target)
    except OSError:
        return None
    return search_index.update_file(vault, rel, text, mtime)


def after_write(vault: Path, rel: str, action: str, auto_commit: bool) -> list[str]:
    """Index and (with auto_commit) commit a note just written; the warning
    of each step that failed, the search index's first."""
    warnings = [index_written(vault, rel), commit_write(vault, rel, action) if auto_commit else None]
    return [warning for warning in warnings if warning]


def touched_by(text: str) -> tuple[set[str], tuple[int, int] | None, int | None]:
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


def with_touched_by(text: str, names: set[str]) -> str:
    """`text` with its `touched_by` set to `names` (sorted, inline), the key
    dropped when `names` is empty. A note without frontmatter gets one
    holding only that key. Unchanged when the key already holds `names`."""
    have, span, end = touched_by(text)
    if have == names and (span is not None or not names):
        return text
    line = f"touched_by: [{', '.join(sorted(names))}]"
    if end is None:
        return f"---\n{line}\n---\n" + text
    lines = text.split("\n")
    first, past = span or (end, end)
    lines[first:past] = [line] if names else []
    return "\n".join(lines)


def provenance(vault: Path, old: str, new: str, view: AccountView | None, rel: str) -> str:
    """`new` with the note's `touched_by` carried over from `old`: a
    non-personal account outside its own professional zone (by the written
    path or the one it resolves to) adds itself, and never sets names
    itself; the personal account's own names are kept."""
    recorded = touched_by(old)[0]
    if view is None:
        return with_touched_by(new, recorded | touched_by(new)[0]) if recorded else new
    zones = {access.zone_of(view.table, rel)}
    try:
        zones.add(access.zone_of(view.table, (vault / rel).resolve().relative_to(vault.resolve()).as_posix()))
    except (OSError, RuntimeError, ValueError):
        zones.add("unresolved")
    return with_touched_by(new, recorded if zones == {f"professional/{view.account}"} else recorded | {view.account})
