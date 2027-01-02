"""The brief a work account's session starts with: what its repo's project
note, ticket board and recent Log lines say, in at most BRIEF_LIMIT bytes."""

from __future__ import annotations

import re
from pathlib import Path

from erudition import access, projectnote
from erudition.dailynote import bytes_in
from erudition.manifest import text_in


BRIEF_LIMIT = 4000
_BRIEF_ITEM_CHARS = 120
_BRIEF_WHERE_ITEMS = 6
_BRIEF_GOTCHA_CHARS = 200
_BRIEF_GOTCHAS_BYTES = 1000
WHERE_LABEL = "Where to look first"
_HELD_WITHIN_SECONDS = 1.0
_MOVED_ITEM_RE = re.compile(r"[-*] (?!\s*\[[ xX]\])\s*\S")
_SPILLED_RE = re.compile(
    r"spilled to\s*(?P<links>\[\[[^\[\]\n]+\]\](?:(?:\s|[,;&+]|\band\b)*\[\[[^\[\]\n]+\]\])*)", re.IGNORECASE)


def scope_brief(vault: Path, interface, manifest, view, cwd: str) -> str:
    """The scoped session-start brief, at most BRIEF_LIMIT bytes: a header
    naming the repo's project, its open `### Now` objectives, the
    `**Where to look first:**` list in its `## State`, its newest gotchas
    (clipped to _BRIEF_GOTCHAS_BYTES with a link to the rest), its newest
    Decisions, the repo board's first ready ticket and the scope's recent
    Log lines. Gotchas and Decisions that were moved to notes of their own
    are read there. A section with nothing to tell is left out; sections are
    dropped from the bottom to fit."""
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
            ("Gotchas:", _gotchas(vault, view, note)),
            ("Recent decisions:", _last_decisions(vault, view, note)),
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


def _more_line(items: list[str], shown: list[str], targets: list[str], unread: list[str] | None = None) -> list[str]:
    """A last line linking `targets` when `shown` left out or clipped any of
    `items`, else one linking `unread`, the notes that couldn't be read."""
    clipped = any(" ".join(a.split()) != b for a, b in zip(items, shown, strict=False))
    if len(shown) == len(items) and not clipped:
        return [f"- (more in {_links(unread)})"] if unread else []
    rest = len(items) - len(shown)
    more = f"{rest} more, and " if rest else ""
    return [f"- ({more}full text in {_links(targets)})"]


def _links(targets: list[str]) -> str:
    return ", ".join(f"[[{target}]]" for target in targets)


def _where_to_look(note) -> list[str]:
    """The bullets under the bold `**Where to look first:**` line (a line
    of its own) in `## State`, at most _BRIEF_WHERE_ITEMS, each clipped."""
    indexes = [i for i, _ in note.section("State")]
    for n, i in enumerate(indexes):
        if re.fullmatch(rf"\*\*{WHERE_LABEL}:?\*\*:?", note.lines[i].strip()):
            items = _bullets_after(note, indexes[n + 1 :])
            shown = [_clip(item) for item in items[:_BRIEF_WHERE_ITEMS]]
            return shown + _more_line(items, shown, [f"{Path(note.rel).stem}#State"]) if shown else []
    return []


def _gotchas(vault: Path, view, note) -> list[str]:
    """The newest gotchas, each clipped, at most _BRIEF_GOTCHAS_BYTES; when
    any is clipped, left out or couldn't be read, a last line says where."""
    items, sources, unread = _section(vault, view, note, "Gotchas")
    items.reverse()
    shown: list[str] = []
    size = 0
    for item in items:
        clipped = _clip(item, _BRIEF_GOTCHA_CHARS)
        size += len(clipped.encode("utf-8")) + 1
        if size > _BRIEF_GOTCHAS_BYTES:
            break
        shown.append(clipped)
    return shown + _more_line(items, shown, sources, unread)


def _section(vault: Path, view, note, title: str) -> tuple[list[str], list[str], list[str]]:
    """The bullets of one section of a project's note, the links to where they
    stand, and those to the notes that couldn't be read, all in the order of
    the links. The bullets of the notes it was moved to come first, each once;
    then the note's own."""
    from erudition import lint

    written = note.lines
    prose = note.section(title)
    own = [written[i].strip() for i, _ in prose if written[i].startswith(("- ", "* "))]
    moved: dict[tuple[str, int], str] = {}
    linked: dict[str, str] = {}
    unread: dict[str, str] = {}
    for _, line in prose:
        spilled = _SPILLED_RE.match(line)
        for _, raw in lint._WIKILINK_RE.findall(spilled["links"]) if spilled else []:
            target = lint.link_target(raw)
            rel = _linked_note(vault, view, note.rel, target)
            if rel is None or access.same_path_key(rel) == access.same_path_key(note.rel):
                continue
            try:
                items = _moved_items(vault, rel, _link_heading(raw))
            except (OSError, UnicodeDecodeError):
                linked.setdefault(rel, target)
                unread[rel] = target
                continue
            if items:
                linked.setdefault(rel, target)
                moved.update(((rel, i), item) for i, item in items)
    sources = [f"{Path(note.rel).stem}#{title}"] if own else []
    return [*moved.values(), *own], [*sources, *linked.values()], list(unread.values())


def _linked_note(vault: Path, view, source: str, target: str) -> str | None:
    """The note that a link to `target` in the note `source` means, among
    those the account may read: by path, else by name, the one beside
    `source` first."""
    from erudition import lint

    def may(rel: str) -> bool:
        return view.may(rel, "read")

    folder = source.rpartition("/")[0]
    if "/" not in target:
        beside = (f"{folder}/{path.name}" for path in (vault / folder).glob("*.md") if path.is_file())
        found = lint.Resolver(beside).resolve_among(target, may)
        if found:
            return found
    notes = (at + name for at, _, names in lint.names_by_folder(vault) for name in names if name.endswith(".md"))
    return lint.Resolver(notes).resolve_among(target, may)


def _link_heading(raw: str) -> str:
    """The heading a wikilink names: the last of `#a#b`, none for a block."""
    last = raw.split("|", 1)[0].rstrip("\\").partition("#")[2].rsplit("#", 1)[-1].strip()
    return "" if last.startswith("^") else last


def _moved_items(vault: Path, rel: str, heading: str) -> list[tuple[int, str]]:
    """(line index, text) of the top-level bullets of a note that a section
    was moved to, tasks aside, in every section but `Links`; with `heading`,
    only those under it."""
    from erudition import lint

    text = text_in(bytes_in(vault / rel, _HELD_WITHIN_SECONDS)).replace("\r\n", "\n")
    note = lint.parse_note(rel, text, len(text))
    body = lint.parse_frontmatter(text)[1]
    wanted = _under(note, heading) if heading else None
    left_out = _under(note, "Links")
    written = note.lines
    return [(i, written[i].strip()) for i, _ in note.prose
            if i >= body and i not in left_out and (wanted is None or i in wanted) and _MOVED_ITEM_RE.match(written[i])]


def _under(note, title: str) -> set[int]:
    """The indexes of the lines under each heading named `title`, of whatever level."""
    found: set[int] = set()
    end_of_note = note.text.count("\n") + 1
    for place, (start, level, name) in enumerate(note.headings):
        if name.casefold() == title.casefold():
            end = next((i for i, other, _ in note.headings[place + 1 :] if other <= level), end_of_note)
            found.update(range(start + 1, end))
    return found


def _now_items(note) -> list[str]:
    from erudition.render import _tasks

    return [t.text for t in _tasks(note, "Objectives") if not t.done and t.bucket == "Now"][:5]


def _last_decisions(vault: Path, view, note) -> list[str]:
    """The three newest decisions, each clipped: by their day, the later line
    among those of one day, and one without a day older than all with one."""
    from erudition import decisionline

    def age(at: tuple[int, str]) -> tuple[str, int]:
        place, line = at
        return decisionline.Decision("", line[1:].lstrip()).day or "", place

    items, _, _ = _section(vault, view, note, "Decisions")
    return [_clip(line) for _, line in sorted(enumerate(items), key=age, reverse=True)[:3]]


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
