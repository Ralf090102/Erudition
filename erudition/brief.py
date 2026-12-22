"""The brief a work account's session starts with: what its repo's project
note, ticket board and recent Log lines say, in at most BRIEF_LIMIT bytes."""

from __future__ import annotations

import re
from pathlib import Path

from erudition import projectnote


BRIEF_LIMIT = 4000
_BRIEF_ITEM_CHARS = 120
_BRIEF_WHERE_ITEMS = 6
_BRIEF_GOTCHA_CHARS = 200
_BRIEF_GOTCHAS_BYTES = 1000
WHERE_LABEL = "Where to look first"


def scope_brief(vault: Path, interface, manifest, view, cwd: str) -> str:
    """The scoped session-start brief, at most BRIEF_LIMIT bytes: a header
    naming the repo's project, its open `### Now` objectives, the
    `**Where to look first:**` list in its `## State`, its `## Gotchas`
    (clipped to _BRIEF_GOTCHAS_BYTES with a link to the rest), its last
    Decisions, the repo board's first ready ticket and the scope's recent
    Log lines. A section the note lacks is left out; sections are dropped
    from the bottom to fit."""
    from erudition import doctor, logline

    root = interface.folders.projects if interface else "01-Projects"
    projects = view.projects(root)
    repo, repo_dir = projectnote.repo_of(manifest, cwd)
    mapped = manifest.automation.project_for(repo) if repo else None
    if mapped not in projects:
        mapped = projectnote.project_by_repo(vault, view, root, projects, repo) if repo else None
    project = mapped if mapped in projects else projectnote.index_project(view, root, projects)

    header = f"Scope {view.name} · repo {repo or Path(cwd).name or cwd} → [[{project or view.name}]]"
    status_line = doctor.doctor_line_for(vault, view.name)
    head = [header, status_line] if status_line else [header]
    blocks: list[tuple[str, list[str]]] = []
    note = projectnote.project_note(vault, view, root, project) if project else None
    if note is not None:
        blocks = [
            ("Now:", [f"- {_clip(item)}" for item in _now_items(note)]),
            (f"{WHERE_LABEL}:", _where_to_look(note)),
            ("Gotchas:", _gotchas(note)),
            ("Recent decisions:", _last_decisions(note)),
        ]
    sections = [[title, *items] for title, items in blocks if items]
    ticket = _ready_ticket(repo_dir) if repo_dir else None
    if ticket:
        sections.append([f"Next ticket: {ticket}"])
    if interface is not None and projects:
        entries = logline.read_log_lines(vault, interface, set(projects), 30, "newest")[:4]
        if entries:
            sections.append(["Recent Log:"] + [f"- {e.date:%m-%d} {_clip(e.line[2:])}" for e in entries])

    def text(parts: list[list[str]]) -> str:
        return "\n\n".join(["\n".join(part) for part in [head, *parts]])

    while sections and len(text(sections).encode("utf-8")) > BRIEF_LIMIT:
        sections.pop()
    return text(sections).encode("utf-8")[:BRIEF_LIMIT].decode("utf-8", errors="ignore")


def _clip(text: str, limit: int = _BRIEF_ITEM_CHARS) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _bullets_after(note, indexes: list[int]) -> list[str]:
    """The top-level bullets of the list that starts `indexes`: blank lines
    before and between bullets and indented sub-lines are passed over; any
    other line, or a gap in `indexes` (a fenced block), ends it."""
    out: list[str] = []
    previous = indexes[0] - 1 if indexes else 0
    for i in indexes:
        if i != previous + 1 and out:
            break
        previous = i
        raw = note.lines[i]
        if raw.startswith(("- ", "* ")):
            out.append(raw.strip())
        elif raw.strip() and not (out and raw.startswith((" ", "\t"))):
            break
    return out


def _more_line(items: list[str], shown: list[str], target: str) -> list[str]:
    """A last line linking `target` when `shown` left out or clipped any of `items`."""
    clipped = any(" ".join(a.split()) != b for a, b in zip(items, shown, strict=False))
    if len(shown) == len(items) and not clipped:
        return []
    rest = len(items) - len(shown)
    more = f"{rest} more, and " if rest else ""
    return [f"- ({more}full text in [[{target}]])"]


def _where_to_look(note) -> list[str]:
    """The bullets under the bold `**Where to look first:**` line (a line
    of its own) in `## State`, at most _BRIEF_WHERE_ITEMS, each clipped."""
    indexes = [i for i, _ in note.section("State")]
    for n, i in enumerate(indexes):
        if re.fullmatch(rf"\*\*{WHERE_LABEL}:?\*\*:?", note.lines[i].strip()):
            items = _bullets_after(note, indexes[n + 1 :])
            shown = [_clip(item) for item in items[:_BRIEF_WHERE_ITEMS]]
            return shown + _more_line(items, shown, f"{Path(note.rel).stem}#State") if shown else []
    return []


def _gotchas(note) -> list[str]:
    """`## Gotchas` bullets, each clipped, at most _BRIEF_GOTCHAS_BYTES; when
    any is clipped or left out, a last line links to the full section."""
    items = [
        line.strip() for line in (note.lines[i] for i, _ in note.section("Gotchas")) if line.startswith(("- ", "* "))
    ]
    shown: list[str] = []
    size = 0
    for item in items:
        clipped = _clip(item, _BRIEF_GOTCHA_CHARS)
        size += len(clipped.encode("utf-8")) + 1
        if size > _BRIEF_GOTCHAS_BYTES:
            break
        shown.append(clipped)
    return shown + _more_line(items, shown, f"{Path(note.rel).stem}#Gotchas") if shown else []


def _now_items(note) -> list[str]:
    from erudition.render import _tasks

    return [t.text for t in _tasks(note, "Objectives") if not t.done and t.bucket == "Now"][:5]


def _last_decisions(note) -> list[str]:
    lines = [note.lines[i].strip() for i, _ in note.section("Decisions")]
    return [_clip(line) for line in lines if line.startswith(("- ", "* "))][-3:]


def _ready_ticket(repo_dir: Path) -> str | None:
    """The first `ready` row of the repo's `specs/board.md`, or None."""
    from erudition.render import _board_rows

    try:
        text = (repo_dir / "specs" / "board.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    table: list[str] = []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            table.append(line)
            continue
        rows = _board_rows(table) if table else None
        table = []
        for number, name, status in rows or []:
            if status.strip().lower().startswith("ready"):
                return f"{number} {name}".strip()
    return None
