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
    ## Recent (7 days) up to 5 Log lines, newest first, each cut to 120 chars
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from erudition import lint
from erudition.interface import Interface
from erudition.lint import Note, VaultScan, parse_frontmatter, scan_vault
from erudition.git_utils import hot_spots
from erudition.manifest import Manifest

_TASK_RE = re.compile(r"^\s*[-*+]\s+\[(?P<mark>.)\]\s*(?P<text>.*)$")
_DUE_RE = re.compile(r"📅\s*\d{4}-(\d{2}-\d{2})")
_DONE_RE = re.compile(r"✅\s*(\d{4}-\d{2}-\d{2})")
_BLOCK_ID_RE = re.compile(r"\s+\^[A-Za-z0-9-]+\s*$")
RECENT_LINES = 5
RECENT_WIDTH = 120
_URL_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)
_STATUS_ORDER = {"building": 1, "paused": 2}


@dataclass
class Task:
    """An objective or milestone. `bucket` is the `###` heading it sits
    under: Now, Later, Someday, or ""."""

    text: str
    done: bool
    bucket: str
    done_on: dt.date | None = None


@dataclass
class Board:
    """The newest version table of a `/ticket` project's `specs/board.md`."""

    version: str
    open: int
    next: str | None


@dataclass
class Entry:
    """One project or area. `board` is its `/ticket` board; `repo_missing`
    says `repo:` names a folder this host doesn't have; `repo_path` is the
    repo folder when this host has it."""

    name: str
    rel: str
    status: str = ""
    blocked: str = ""
    repo: str = ""
    tasks: list[Task] = field(default_factory=list)
    milestones: list[Task] = field(default_factory=list)
    size: int = 0
    board: Board | None = None
    repo_missing: bool = False
    repo_path: Path | None = None
    parent: str | None = None
    children: list[str] = field(default_factory=list)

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

    def done_since(self, since: dt.date) -> int:
        return sum(1 for t in self.tasks if t.done and t.done_on is not None and t.done_on >= since)

    @property
    def has_active_objectives(self) -> bool:
        return any(t.bucket in ("Now", "Later") for t in self.open_tasks)

    @property
    def parked(self) -> bool:
        """Only Someday objectives open (nothing at all open counts too)."""
        return all(t.bucket == "Someday" for t in self.open_tasks)


@dataclass
class LogLine:
    """A Log line: `text` without the leading "- ", `targets` its link
    targets as written."""

    day: dt.date
    text: str
    targets: list[str]

    @property
    def subject(self) -> str | None:
        """The note a well-formed line is about: its leading `[[link]]`.
        Lines that don't start with one never count as activity (W3)."""
        if not self.text.startswith("[[") or not self.targets:
            return None
        return self.targets[0]


@dataclass
class VaultModel:
    """What the renders read. `log` is oldest first; within a day, in file order."""

    projects: list[Entry]
    areas: list[Entry]
    not_migrated: list[str]
    log: list[LogLine]
    scan: VaultScan

    def lines_about(self, name: str) -> list[LogLine]:
        return [line for line in self.log if line.subject and _names(line.subject, name)]

    def last_log(self, name: str) -> dt.date | None:
        days = [line.day for line in self.lines_about(name)]
        return max(days) if days else None


def _names(target: str, name: str) -> bool:
    target = lint.link_target(target)
    return target == name or target.rsplit("/", 1)[-1] == name




def build_model(
    vault: Path, interface: Interface, manifest: Manifest, scan: VaultScan | None = None
) -> VaultModel:
    scan = scan or scan_vault(vault)
    _, host = manifest.current_host()
    projects_root = (host or {}).get("projects_root")

    root = interface.folders.projects.strip("/")
    projects, not_migrated = [], []
    by_folder: dict[str, Entry] = {}
    for folder in _child_folders(scan, root, depth=2):
        name = folder.rsplit("/", 1)[-1]
        note = scan.notes.get(f"{root}/{folder}/{name}.md")
        if note is None or note.frontmatter.get("type") != "project":
            if "/" not in folder:
                not_migrated.append(name)
            continue
        entry = _entry(name, note)
        _attach_board(entry, projects_root)
        parent = by_folder.get(folder.split("/", 1)[0]) if "/" in folder else None
        if parent is not None:
            entry.parent = parent.name
            parent.children.append(name)
        by_folder[folder] = entry
        projects.append(entry)

    areas = []
    for name in _child_folders(scan, interface.folders.areas, depth=1):
        note = scan.notes.get(f"{interface.folders.areas.strip('/')}/{name}/{name}.md")
        if note is not None and note.frontmatter.get("type") == "area":
            areas.append(_entry(name, note))

    return VaultModel(projects, areas, not_migrated, _log_lines(scan, interface), scan)


def _child_folders(scan: VaultScan, root: str, depth: int) -> list[str]:
    """Folders under `root` that hold files, as paths relative to it, from
    one to `depth` levels down; sorted, so a parent comes before its children."""
    root = root.strip("/")
    base = root.count("/") + 1
    found = set()
    for rel in scan.files:
        if not rel.startswith(root + "/"):
            continue
        parts = rel.split("/")[base:-1]
        for level in range(1, min(depth, len(parts)) + 1):
            found.add("/".join(parts[:level]))
    return sorted(found)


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
    entry.repo_path = path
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
        is_separator_row = all(set(c) <= set("-: ") for c in row)
        if is_separator_row:
            continue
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
    shown = [
        p for p in _parents_first(model.projects, lambda p: (0 if p.blocked else _STATUS_ORDER.get(p.status, 3), p.name.lower()))
        if p.status != "done"
    ]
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
    recent = list(reversed(recent))[:RECENT_LINES]
    out += [f"- {line.day:%m-%d} {_cut(_BLOCK_ID_RE.sub('', line.text))}" for line in recent] or ["- nothing logged"]

    text = "\n".join(out) + "\n"
    tier = interface.tier_for("CURRENT.md")
    size_kb = len(text.encode("utf-8")) / 1024
    if tier and size_kb > tier.action:
        lines = text.split("\n")
        lines.insert(1, f"⚠ Action: {interface.render.current} is {size_kb:.1f} KB (options: shorten threads or notes it lists, or accept)")
        text = "\n".join(lines)
    return text


def _parents_first(projects: list[Entry], key) -> list[Entry]:
    """Top-level projects sorted by `key`, each followed by its children
    sorted by `key`."""
    names = {p.name for p in projects}
    roots = sorted((p for p in projects if p.parent not in names), key=key)
    out = []
    for root in roots:
        out.append(root)
        out += sorted((p for p in projects if p.parent == root.name and p is not root), key=key)
    return out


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


def _cut(text: str, limit: int = RECENT_WIDTH) -> str:
    """`text` cut at the last word that fits in `limit` characters, with an ellipsis."""
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip() + "…"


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


def _write(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="")  # platform: newline="" stops Windows writing CRLF
    tmp.replace(target)


def write_current(vault: Path, interface: Interface, manifest: Manifest, host: str, model: VaultModel | None = None) -> Path:
    """Render CURRENT.md and write it (atomically) where the interface says."""
    text = render_current(vault, interface, manifest, dt.datetime.now(), host, model)
    target = Path(vault) / interface.render.current
    _write(target, text)
    return target


def write_dashboard(vault: Path, interface: Interface, manifest: Manifest, host: str, model: VaultModel | None = None) -> Path:
    text = render_dashboard(vault, interface, manifest, dt.datetime.now(), host, model)
    target = Path(vault) / interface.render.dashboard
    _write(target, text)
    return target



HOTSPOTS_FILE = ".erudition/hotspots.json"
_STALE_DAYS = 14


def render_dashboard(
    vault: Path,
    interface: Interface,
    manifest: Manifest,
    now: dt.datetime,
    host: str,
    model: VaultModel | None = None,
    hot_spot_fn=hot_spots,
) -> str:
    """The hub: one row per project and area, then hot spots per repo."""
    model = model or build_model(vault, interface, manifest)
    today = now.date()
    caution = {
        f.path for f in lint.size_findings(model.scan, interface)
    }

    rows = [_dashboard_row(e, "area", model, today, e.rel in caution) for e in model.areas]
    names = {p.name for p in model.projects}
    children: dict[str, list[dict]] = {}
    for entry in model.projects:
        row = _dashboard_row(entry, "project", model, today, entry.rel in caution)
        if entry.parent in names:
            children.setdefault(entry.parent, []).append(row)
        else:
            rows.append(row)
    rows.sort(key=lambda r: r["sort"])
    rows = [
        nested
        for row in rows
        for nested in [row] + sorted(
            children.get(row["name"], []) if row["kind"] == "project" else [], key=lambda r: r["sort"]
        )
    ]

    out = [
        f"# Dashboard (rendered {now:%Y-%m-%d %H:%M}, {host})",
        "",
        "Rendered by Erudition from the project and area notes; edits here are overwritten.",
        "",
        "| Name | Status | Next | Open | Done (30d) | Milestones | Blocked | Last activity | Log (7d) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    out += [r["line"] for r in rows] or ["| – | | | | | | | | |"]
    if model.not_migrated:
        out += ["", f"Not migrated: {', '.join(model.not_migrated)}"]

    spots = _hot_spots(vault, [p for p in model.projects if p.repo_path is not None], today, hot_spot_fn)
    if spots:
        out += ["", "## Hot spots (30 days)"]
        for name, files in spots:
            if files is None:
                out.append(f"- [[{name}]]: –")
            elif not files:
                out.append(f"- [[{name}]]: no changes")
            else:
                out.append(f"- [[{name}]]: " + ", ".join(f"`{path}` ({n})" for path, n in files))
    return "\n".join(out) + "\n"


def _dashboard_row(entry: Entry, kind: str, model: VaultModel, today: dt.date, over_caution: bool) -> dict:
    """The entry's table line and sort key: by group, then newest activity
    first, never-logged last within the group."""
    last = model.last_log(entry.name)
    week = sum(1 for line in model.lines_about(entry.name) if line.day >= today - dt.timedelta(days=6))
    parked = kind == "area" and entry.parked
    status = ("parked" if parked else "area") if kind == "area" else (entry.status or "–")
    stale = (
        not parked
        and not entry.blocked
        and entry.status != "done"
        and entry.has_active_objectives
        and (last is None or (today - last).days >= _STALE_DAYS)
    )
    if entry.blocked:
        group = 0
    elif parked:
        group = 3
    elif stale:
        group = 1
    else:
        group = 2
    recency = -(last.toordinal()) if last else 0

    open_count = entry.open_count
    if entry.board is not None or entry.repo_missing:
        done = "–"
    else:
        done = str(entry.done_since(today - dt.timedelta(days=29)))
    checked = sum(1 for m in entry.milestones if m.done)
    milestones = f"{checked}/{len(entry.milestones)}" if entry.milestones else "–"
    name = ("↳ " if entry.parent else "") + f"[[{entry.name}]]" + (" ⚠" if over_caution else "")
    if stale:
        name += " (stale)"
    cells = [
        name,
        status,
        _cell(_short(entry.next)) if entry.next else "–",
        "–" if open_count is None else str(open_count),
        done,
        milestones,
        _cell(entry.blocked) or "",
        last.isoformat() if last else "–",
        str(week),
    ]
    return {
        "sort": (group, recency, entry.name.lower()),
        "line": "| " + " | ".join(cells) + " |",
        "kind": kind,
        "name": entry.name,
    }


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _hot_spots(vault: Path, projects: list[Entry], today: dt.date, fn) -> list[tuple[str, list | None]]:
    """Per project: its repo's hot spots, from a cache kept for the day.
    Uncached repos are read side by side, one git process each (a cold
    cache is the slow part of the day's first SessionStart). A failed
    lookup (None) isn't cached: it retries next render instead of showing
    "–" for the rest of the day."""
    if not projects:
        return []
    cache_path = Path(vault) / HOTSPOTS_FILE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        if cache.get("date") != today.isoformat():
            cache = None
    except (OSError, ValueError, AttributeError):
        cache = None
    repos = dict(cache.get("repos", {})) if cache else {}
    missing = sorted({str(p.repo_path) for p in projects} - set(repos))
    if missing:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=min(8, len(missing))) as pool:
            for key, files in zip(missing, pool.map(lambda k: _safe(fn, Path(k)), missing), strict=True):
                repos[key] = files
    changed = bool(missing)
    out = []
    for project in projects:
        files = repos[str(project.repo_path)]
        out.append((project.name, [tuple(f) for f in files] if files is not None else None))
    if changed:
        try:
            ok = {key: files for key, files in repos.items() if files is not None}
            _write(cache_path, json.dumps({"date": today.isoformat(), "repos": ok}))
        except OSError:
            pass
    return out


def _safe(fn, repo: Path):
    try:
        return fn(repo)
    except Exception as exc:  # noqa: BLE001
        print(f"erudition: dashboard git lookup failed for {repo}: {exc}", file=sys.stderr)
        return None


def dashboard_is_stale(vault: Path, interface: Interface) -> bool:
    """True when a vault `.md` outside `.erudition/`, the archive and the
    rendered files is newer than the Dashboard (or there is none yet)."""
    vault = Path(vault)
    target = vault / interface.render.dashboard
    try:
        rendered = target.stat().st_mtime
    except OSError:
        return True
    skip = {interface.render.current, interface.render.dashboard, interface.render.installed}
    archive = interface.folders.archive.strip("/")
    for dirpath, dirnames, filenames in os.walk(vault):
        rel_dir = Path(dirpath).relative_to(vault).as_posix()
        dirnames[:] = [
            d for d in dirnames
            if not d.startswith(".") and (f"{rel_dir}/{d}" if rel_dir != "." else d) != archive
        ]
        for name in filenames:
            if not name.endswith(".md"):
                continue
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if rel in skip:
                continue
            try:
                if os.stat(os.path.join(dirpath, name)).st_mtime > rendered:
                    return True
            except OSError:
                continue
    return False
