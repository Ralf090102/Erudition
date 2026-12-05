"""Render a vault's derived views from its authored notes.

`build_model` reads the vault once (through lint's `scan_vault`) into
projects, areas and Daily Log lines; the renderers turn that into markdown.
The layout is one documented "projects + areas + daily log" layout: project
notes at `<projects>/<P>/<P>.md`, area notes at `<areas>/<A>/<A>.md`, and a
Daily note per day with a `## Log`, all as the vault's interface places them.

`render_current` writes the session-start view, `CURRENT.md`:

    # Current (rendered 2026-12-05 09:14, host)
    ⚠ Action: <path> is 13.0 KB (options: spill Decisions, trim, or accept)
    Lint: 2 errors, 40 warnings (erudition lint)

    ## Open threads
    ## Projects        building/paused, blocked first; `Not migrated:` line
    ## Areas           `Parked:` line for areas with only Someday open
    ## Recent (7 days) up to 10 Log lines, newest first
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from erudition import lint
from erudition.interface import Interface
from erudition.lint import Note, VaultScan, parse_frontmatter, scan_vault
from erudition.manifest import Manifest

_TASK_RE = re.compile(r"^\s*[-*+]\s+\[(?P<mark>.)\]\s*(?P<text>.*)$")
_DUE_RE = re.compile(r"📅\s*\d{4}-(\d{2}-\d{2})")
_DONE_RE = re.compile(r"✅\s*(\d{4}-\d{2}-\d{2})")
_BLOCK_ID_RE = re.compile(r"\s+\^[A-Za-z0-9-]+\s*$")
_URL_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)
_STATUS_ORDER = {"building": 1, "paused": 2}


@dataclass
class Task:
    text: str
    done: bool
    bucket: str  # the `###` heading it sits under: Now, Later, Someday, or ""
    done_on: dt.date | None = None


@dataclass
class Board:
    """The newest version table of a `/ticket` project's `specs/board.md`."""

    version: str
    open: int
    next: str | None


@dataclass
class Entry:
    """One project or area."""

    name: str
    rel: str
    status: str = ""
    blocked: str = ""
    repo: str = ""
    tasks: list[Task] = field(default_factory=list)
    milestones: list[Task] = field(default_factory=list)
    size: int = 0
    # A `/ticket` board, or "missing" when `repo:` names a folder this host
    # doesn't have.
    board: Board | None = None
    repo_missing: bool = False

    @property
    def open_tasks(self) -> list[Task]:
        return [t for t in self.tasks if not t.done]

    @property
    def next(self) -> str | None:
        if self.board is not None:
            return self.board.next
        now = [t for t in self.open_tasks if t.bucket == "Now"]
        return now[0].text if now else None

    @property
    def open_count(self) -> int | None:
        if self.repo_missing:
            return None
        if self.board is not None:
            return self.board.open
        return len(self.open_tasks)

    @property
    def parked(self) -> bool:
        """Only Someday objectives open (nothing at all open counts too)."""
        return all(t.bucket == "Someday" for t in self.open_tasks)


@dataclass
class LogLine:
    day: dt.date
    text: str  # without the leading "- "
    targets: list[str]  # link targets, as written


@dataclass
class VaultModel:
    projects: list[Entry]
    areas: list[Entry]
    not_migrated: list[str]
    log: list[LogLine]  # oldest first; within a day, in file order
    scan: VaultScan

    def last_log(self, name: str) -> dt.date | None:
        days = [line.day for line in self.log if any(_names(t, name) for t in line.targets)]
        return max(days) if days else None


def _names(target: str, name: str) -> bool:
    target = lint.link_target(target)
    return target == name or target.rsplit("/", 1)[-1] == name


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------


def build_model(
    vault: Path, interface: Interface, manifest: Manifest, scan: VaultScan | None = None
) -> VaultModel:
    scan = scan or scan_vault(vault)
    _, host = manifest.current_host()
    projects_root = (host or {}).get("projects_root")

    projects, not_migrated = [], []
    for name in _child_folders(scan, interface.folders.projects):
        note = scan.notes.get(f"{interface.folders.projects.strip('/')}/{name}/{name}.md")
        if note is None or note.frontmatter.get("type") != "project":
            not_migrated.append(name)
            continue
        entry = _entry(name, note)
        _attach_board(entry, projects_root)
        projects.append(entry)

    areas = []
    for name in _child_folders(scan, interface.folders.areas):
        note = scan.notes.get(f"{interface.folders.areas.strip('/')}/{name}/{name}.md")
        if note is not None and note.frontmatter.get("type") == "area":
            areas.append(_entry(name, note))

    return VaultModel(projects, areas, not_migrated, _log_lines(scan, interface), scan)


def _child_folders(scan: VaultScan, root: str) -> list[str]:
    root = root.strip("/")
    return sorted(
        {
            rel[len(root) + 1:].split("/", 1)[0]
            for rel in scan.files
            if rel.startswith(root + "/") and rel.count("/") > root.count("/") + 1
        }
    )


def _entry(name: str, note: Note) -> Entry:
    fm = note.frontmatter
    entry = Entry(
        name=name,
        rel=note.rel,
        status=_text(fm.get("status")),
        blocked=_text(fm.get("blocked")),
        repo=_text(fm.get("repo")),
        size=note.size,
    )
    entry.tasks = _tasks(note, "Objectives")
    entry.milestones = _tasks(note, "Milestones")
    return entry


def _text(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value or "").strip()


def _tasks(note: Note, section: str) -> list[Task]:
    lines = note.section(section)
    if not lines:
        return []
    first = lines[0][0]
    subheads = {i: t for i, level, t in note.headings if level == 3 and i >= first}
    out, bucket = [], ""
    for index, line in lines:
        if index in subheads:
            bucket = subheads[index]
            continue
        match = _TASK_RE.match(line)
        if not match:
            continue
        raw = _TASK_RE.match(note.lines[index])
        text = raw.group("text").strip() if raw else match.group("text").strip()
        done = match.group("mark").lower() == "x"
        stamp = _DONE_RE.search(text)
        done_on = None
        if stamp:
            try:
                done_on = dt.date.fromisoformat(stamp.group(1))
            except ValueError:
                pass
        out.append(Task(text=text, done=done, bucket=bucket, done_on=done_on))
    return out


def _attach_board(entry: Entry, projects_root: str | None) -> None:
    """Point a project at its `/ticket` board when `repo:` names a folder
    under this host's projects_root (or, leniently, an existing absolute
    path). A URL gives no board; a folder this host lacks shows `–`."""
    repo = entry.repo
    if not repo or _URL_RE.match(repo):
        return
    path = Path(repo).expanduser()
    if not path.is_absolute():
        if not projects_root:
            return
        path = Path(projects_root) / repo
    if not path.is_dir():
        entry.repo_missing = True
        return
    board_file = path / "specs" / "board.md"
    if board_file.is_file():
        try:
            entry.board = parse_board(board_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            entry.board = None


def parse_board(text: str) -> Board | None:
    """The last `## ` section with a ticket table: its open tickets (status
    not starting with "done") and the first open one."""
    sections: list[tuple[str, list[str]]] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections and line.lstrip().startswith("|"):
            sections[-1][1].append(line)
    for title, rows in reversed(sections):
        tickets = _board_rows(rows)
        if tickets is None:
            continue
        open_rows = [(number, name) for number, name, status in tickets if not status.lower().startswith("done")]
        nxt = f"{open_rows[0][0]} {open_rows[0][1]}".strip() if open_rows else None
        return Board(version=title.split(":", 1)[0].strip(), open=len(open_rows), next=nxt)
    return None


def _board_rows(rows: list[str]) -> list[tuple[str, str, str]] | None:
    cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows]
    if len(cells) < 2:
        return None
    header = [c.lower() for c in cells[0]]
    if "status" not in header or "ticket" not in header:
        return None
    number_col = header.index("#") if "#" in header else None
    ticket_col, status_col = header.index("ticket"), header.index("status")
    out = []
    for row in cells[1:]:
        if all(set(c) <= set("-: ") for c in row):
            continue  # the separator row
        if len(row) <= max(ticket_col, status_col):
            continue
        name = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", row[ticket_col])
        number = row[number_col] if number_col is not None and number_col < len(row) else ""
        out.append((number, name, row[status_col]))
    return out


def _log_lines(scan: VaultScan, interface: Interface) -> list[LogLine]:
    out = []
    dailies = []
    for rel, note in scan.notes.items():
        day = interface.daily_date(rel)
        if day is not None:
            dailies.append((day, note))
    for day, note in sorted(dailies, key=lambda pair: pair[0]):
        for index, line in note.section("Log"):
            raw = note.lines[index].rstrip()
            if not raw.startswith("- ") or raw.strip() == "-":
                continue
            targets = [m.group(2) for m in lint._WIKILINK_RE.finditer(line)]
            out.append(LogLine(day=day, text=raw[2:].strip(), targets=targets))
    return out


# ---------------------------------------------------------------------------
# CURRENT.md
# ---------------------------------------------------------------------------


def render_current(
    vault: Path,
    interface: Interface,
    manifest: Manifest,
    now: dt.datetime,
    host: str,
    model: VaultModel | None = None,
) -> str:
    model = model or build_model(vault, interface, manifest)
    today = now.date()

    top = [_action_line(note, interface) for note in _action_notes(model.scan, interface)]
    count_line = _lint_count_line(vault)
    if count_line:
        top.append(count_line)

    out = [f"# Current (rendered {now:%Y-%m-%d %H:%M}, {host})"]
    out += top
    out += ["", "## Open threads", _threads(vault, interface)]

    out += ["", "## Projects"]
    shown = [p for p in model.projects if p.status != "done"]
    shown.sort(key=lambda p: (0 if p.blocked else _STATUS_ORDER.get(p.status, 3), p.name.lower()))
    out += [_project_line(p) for p in shown] or ["- none"]
    if model.not_migrated:
        out.append(f"Not migrated: {', '.join(model.not_migrated)}")

    out += ["", "## Areas"]
    active = [a for a in model.areas if not a.parked]
    parked = [a for a in model.areas if a.parked]
    out += [_area_line(a, model.last_log(a.name), today) for a in active] or ["- none"]
    if parked:
        out.append(f"Parked: {', '.join(a.name for a in parked)}")

    out += ["", "## Recent (7 days)"]
    since = today - dt.timedelta(days=6)
    recent = [line for line in model.log if since <= line.day <= today]
    recent = list(reversed(recent))[:10]
    out += [f"- {line.day:%m-%d} {_BLOCK_ID_RE.sub('', line.text)}" for line in recent] or ["- nothing logged"]

    text = "\n".join(out) + "\n"
    tier = interface.tier_for("CURRENT.md")
    size_kb = len(text.encode("utf-8")) / 1024
    if tier and size_kb > tier.action:
        lines = text.split("\n")
        lines.insert(1, f"⚠ Action: {interface.render.current} is {size_kb:.1f} KB (options: shorten threads or notes it lists, or accept)")
        text = "\n".join(lines)
    return text


def _project_line(p: Entry) -> str:
    parts = [p.status or "no status"]
    if p.blocked:
        parts.append(f"blocked: {p.blocked}")
    else:
        if p.next:
            parts.append(f"next: {_short(p.next)}")
        count = p.open_count
        parts.append("– open" if count is None else f"{count} open")
    return f"- [[{p.name}]] " + " · ".join(parts)


def _area_line(a: Entry, last: dt.date | None, today: dt.date) -> str:
    parts = []
    if a.next:
        parts.append(f"next: {_short(a.next)}")
    if last is None:
        parts.append("no log yet")
    else:
        days = (today - last).days
        parts.append("last log today" if days <= 0 else f"last log {days}d ago")
    return f"- [[{a.name}]] " + " · ".join(parts)


def _short(text: str) -> str:
    return _DUE_RE.sub(r"📅 \1", text)


def _threads(vault: Path, interface: Interface) -> str:
    try:
        text = (vault / interface.folders.threads).read_text(encoding="utf-8")
    except OSError:
        return "- none"
    text = text.replace("\r\n", "\n")
    _, start = parse_frontmatter(text)
    body = "\n".join(text.split("\n")[start:]).strip()
    return body or "- none"


def _action_notes(scan: VaultScan, interface: Interface) -> list[Note]:
    return [
        scan.notes[f.path]
        for f in lint.size_findings(scan, interface)
        if f.level == "error" and f.path in scan.notes
    ]


def _action_line(note: Note, interface: Interface) -> str:
    kb = note.size / 1024
    options = "trim, or accept"
    _, effective = lint.note_type(note, interface)
    if effective in ("project", "area"):
        biggest = _biggest_section(note)
        if biggest:
            options = f"spill {biggest}, trim, or accept"
    return f"⚠ Action: {note.rel} is {kb:.1f} KB (options: {options})"


def _biggest_section(note: Note) -> str | None:
    level2 = [(i, t) for i, level, t in note.headings if level == 2]
    if not level2:
        return None
    lines = note.lines
    sizes = []
    for n, (start, title) in enumerate(level2):
        end = level2[n + 1][0] if n + 1 < len(level2) else len(lines)
        sizes.append((sum(len(line.encode("utf-8")) + 1 for line in lines[start:end]), title))
    return max(sizes)[1]


def _lint_count_line(vault: Path) -> str | None:
    state = lint.read_state(vault)
    if state is None:
        return None
    errors, warnings = state.get("errors", 0), state.get("warnings", 0)
    return (
        f"Lint: {errors} error{'s' if errors != 1 else ''}, "
        f"{warnings} warning{'s' if warnings != 1 else ''} (erudition lint)"
    )


def write_current(vault: Path, interface: Interface, manifest: Manifest, host: str) -> Path:
    """Render CURRENT.md and write it (atomically) where the interface says."""
    text = render_current(vault, interface, manifest, dt.datetime.now(), host)
    target = Path(vault) / interface.render.current
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(target)
    return target
