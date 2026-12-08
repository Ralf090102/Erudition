"""Terms that mark a note as personal: the H1 and the file name of every note
under `02-Areas/`, `05-Self/`, top-level `00-Inbox/` and every project
folder. `scripts/transcript_grep.py` greps a work session's transcript for
them; `erudition zone add`/`grant` scan a zone about to be shared for them.

Matching is whole-word and case-insensitive. Titles shorter than three
characters, a few generic words that would match ordinary code, and the
tool's own names (`Eru`, `Erudition`, `eru-*`, `mcp__*`) are never terms.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from pathlib import Path

FIXED = ("job search", "side hustle", "side-hustle", "Garmin")
GENERIC = {"self", "profile", "index", "notes", "readme", "inbox", "career"}
ALLOWED_NAMES = re.compile(r"^(eru|erudition|eruvoice|eru-.*|mcp__.*)$", re.IGNORECASE)
_H1 = re.compile(r"^# (.+)$", re.MULTILINE)


def title(note: Path) -> str:
    """A note's H1 without link brackets or emphasis, else its file name."""
    try:
        text = note.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return note.stem
    match = _H1.search(text)
    found = match.group(1).strip() if match else note.stem
    return re.sub(r"\[\[|\]\]|[*_`]", "", found).strip()


def notes_under(folder: Path, recursive: bool = True) -> list[Path]:
    if not folder.is_dir():
        return []
    found = folder.rglob("*.md") if recursive else folder.glob("*.md")
    return sorted(p for p in found if p.is_file())


def personal_notes(vault: Path, projects_root: str = "01-Projects") -> list[Path]:
    """Every note the personal-term list is built from."""
    notes = notes_under(vault / "02-Areas") + notes_under(vault / "05-Self") + notes_under(vault / "00-Inbox", False)
    projects = vault / projects_root
    if projects.is_dir():
        for folder in sorted(p for p in projects.iterdir() if p.is_dir()):
            notes += notes_under(folder)
    return notes


def is_term(text: str) -> bool:
    return len(text) >= 3 and text.lower() not in GENERIC and not ALLOWED_NAMES.match(text)


def note_terms(notes: Iterable[Path], keep: Callable[[str], bool] = lambda _term: True) -> list[str]:
    """The H1 and file name of each note that `is_term` and `keep` accept,
    deduplicated case-insensitively, sorted."""
    found: dict[str, str] = {}
    for note in notes:
        for candidate in {title(note), note.stem}:
            if is_term(candidate) and keep(candidate):
                found.setdefault(candidate.lower(), candidate)
    return sorted(found.values(), key=str.lower)


def pattern(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])", re.IGNORECASE)


__all__ = ["ALLOWED_NAMES", "FIXED", "GENERIC", "is_term", "note_terms", "notes_under", "pattern", "personal_notes", "title"]
