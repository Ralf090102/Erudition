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

import contextlib
import datetime as dt
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from erudition import lint, roadmap
from erudition.dailynote import is_left, read_json, write_atomic
from erudition.interface import Interface
from erudition.lint import Note, VaultScan, parse_frontmatter, scan_vault
from erudition.git_utils import hot_spots
from erudition.manifest import Manifest

_TASK_RE = re.compile(r"^\s*[-*+]\s+\[(?P<mark>.)\]\s*(?P<text>.*)$")
_DUE_RE = re.compile(r"📅\s*\d{4}-(\d{2}-\d{2})")
_DONE_RE = re.compile(r"✅\s*(\d{4}-\d{2}-\d{2})")
_BLOCK_ID_RE = re.compile(r"\s+\^[A-Za-z0-9-]+\s*$")
RECENT_WIDTH = 120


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
    board: Board | None = None
    repo_missing: bool = False
    repo_path: Path | None = None
    parent: str | None = None

    @property
    def open_tasks(self) -> list[Task]:
        return [t for t in self.tasks if not t.done]

    @property
    def next(self) -> str | None:
        if self.board is not None:
            return self.board.next
        return next((t.text for t in self.open_tasks if t.bucket == "Now"), None)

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
    """A Log line: `text` without the leading "- ", `targets` its link
    targets as written."""

    day: dt.date
    text: str
    targets: list[str]

    @property
    def subject(self) -> str | None:
        """The note a well-formed line is about: its leading `[[link]]`.
        Lines that don't start with one never count as activity (W3)."""
        return self.targets[0] if self.text.startswith("[[") and self.targets else None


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
        return max((line.day for line in self.lines_about(name)), default=None)


def _names(target: str, name: str) -> bool:
    target = lint.link_target(target)
    return target == name or target.rsplit("/", 1)[-1] == name


def build_model(
    vault: Path, interface: Interface, manifest: Manifest, scan: VaultScan | None = None
) -> VaultModel:
    scan = scan or scan_vault(vault)
    projects_root = (manifest.current_host()[1] or {}).get("projects_root")

    projects, not_migrated = [], []
    migrated = set()
    for folder in lint.child_folders(scan, interface.folders.projects, depth=2):
        top, name = folder.split("/", 1)[0], folder.rsplit("/", 1)[-1]
        note = _typed_note(scan, interface.folders.projects, folder, "project")
        if note is None:
            if top == folder:
                not_migrated.append(name)
            continue
        entry = _entry(name, note)
        _attach_board(entry, projects_root)
        if top != folder and top in migrated:
            entry.parent = top
        migrated.add(folder)
        projects.append(entry)

    areas = [
        _entry(name, note)
        for name in lint.child_folders(scan, interface.folders.areas, depth=1)
        if (note := _typed_note(scan, interface.folders.areas, name, "area"))
    ]
    return VaultModel(projects, areas, not_migrated, _log_lines(scan, interface), scan)


def _typed_note(scan: VaultScan, root: str, folder: str, kind: str) -> Note | None:
    """The folder's own note (`<root>/<folder>/<name>.md`) when its type is `kind`."""
    note = scan.notes.get(f"{root.strip('/')}/{folder}/{folder.rsplit('/', 1)[-1]}.md")
    return note if note is not None and note.frontmatter.get("type") == kind else None


def _entry(name: str, note: Note) -> Entry:
    fm = note.frontmatter
    return Entry(
        name=name,
        rel=note.rel,
        status=_text(fm.get("status")),
        blocked=_text(fm.get("blocked")),
        repo=_text(fm.get("repo")),
        tasks=_tasks(note, "Objectives"),
        milestones=_tasks(note, "Milestones"),
    )


def _text(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value or "").strip()


def _tasks(note: Note, section: str) -> list[Task]:
    subheads = {i: t for i, level, t in note.headings if level == 3}
    out, bucket = [], ""
    for index, line in note.section(section):
        bucket = subheads.get(index, bucket)
        match = _TASK_RE.match(line)
        if not match:
            continue
        text = (_TASK_RE.match(note.lines[index]) or match)["text"].strip()
        stamp = _DONE_RE.search(text)
        done_on = None
        if stamp:
            try:
                done_on = dt.date.fromisoformat(stamp.group(1))
            except ValueError:
                pass
        out.append(Task(text=text, done=match["mark"].lower() == "x", bucket=bucket, done_on=done_on))
    return out


def _attach_board(entry: Entry, projects_root: str | None) -> None:
    """Point a project at its `/ticket` board when `repo:` names a folder
    under this host's projects_root (`roadmap.repo_folder`). Anything else
    gives no board; a folder this host lacks shows `–`."""
    folder = roadmap.repo_folder(entry.repo, projects_root)
    if folder is None:
        return
    if not folder.is_dir():
        entry.repo_missing = True
        return
    entry.repo_path = folder
    try:
        entry.board = parse_board(roadmap.spec(folder, "board.md") or "")
    except (OSError, UnicodeDecodeError):
        pass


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
        open_rows = [f"{number} {name}".strip() for number, name, status in tickets if not status.lower().startswith("done")]
        return Board(version=title.split(":", 1)[0].strip(), open=len(open_rows), next=next(iter(open_rows), None))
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
        if is_separator_row or len(row) <= max(ticket_col, status_col):
            continue
        name = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", row[ticket_col])
        number = row[number_col] if number_col is not None and number_col < len(row) else ""
        out.append((number, name, row[status_col]))
    return out


def _log_lines(scan: VaultScan, interface: Interface) -> list[LogLine]:
    dailies = [(day, note) for rel, note in scan.notes.items() if (day := interface.daily_date(rel)) is not None]
    out = []
    for day, note in sorted(dailies, key=lambda pair: pair[0]):
        for index, line in note.section("Log"):
            raw = note.lines[index].rstrip()
            if raw.startswith("- "):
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

    out = [f"# Current (rendered {now:%Y-%m-%d %H:%M}, {host})"]
    out += [
        _action_line(model.scan.notes[f.path], interface)
        for f in lint.size_findings(model.scan, interface)
        if f.level == "error"
    ]
    state = lint.read_state(vault)
    if state is not None:
        out.append(f"Lint: {lint.count_text(state.get('errors', 0), state.get('warnings', 0))} (erudition lint)")
    out += ["", "## Open threads", _threads(vault, interface)]

    out += ["", "## Projects"]
    out += [_project_line(p) for p in _parents_first(model.projects) if p.status != "done"] or ["- none"]
    if model.not_migrated:
        out.append(f"Not migrated: {', '.join(model.not_migrated)}")

    out += ["", "## Areas"]
    out += [_area_line(a, model.last_log(a.name), today) for a in model.areas if not a.parked] or ["- none"]
    parked = [a.name for a in model.areas if a.parked]
    if parked:
        out.append(f"Parked: {', '.join(parked)}")

    out += ["", "## Recent (7 days)"]
    since = today - dt.timedelta(days=6)
    recent = [line for line in reversed(model.log) if since <= line.day <= today][:5]
    out += [f"- {line.day:%m-%d} {_cut(_BLOCK_ID_RE.sub('', line.text))}" for line in recent] or ["- nothing logged"]

    tier = interface.tier_for("CURRENT.md")
    size_kb = len(("\n".join(out) + "\n").encode("utf-8")) / 1024
    if tier and size_kb > tier.action:
        out.insert(1, f"⚠ Action: {interface.render.current} is {size_kb:.1f} KB (options: shorten threads or notes it lists, or accept)")
    return "\n".join(out) + "\n"


def _parents_first(projects: list[Entry]) -> list[Entry]:
    """Top-level projects, blocked first, then by status and name, each
    followed by its children in the same order."""

    def key(p: Entry) -> tuple[int, str]:
        return 0 if p.blocked else {"building": 1, "paused": 2}.get(p.status, 3), p.name.lower()

    out = []
    for root in sorted((p for p in projects if not p.parent), key=key):
        out += [root, *sorted((p for p in projects if p.parent == root.name), key=key)]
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


def _cut(text: str) -> str:
    """`text` cut at the last word that fits in RECENT_WIDTH characters, with an ellipsis."""
    if len(text) <= RECENT_WIDTH:
        return text
    head = text[: RECENT_WIDTH - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip() + "…"


def _short(text: str) -> str:
    return _DUE_RE.sub(r"📅 \1", text)


def _threads(vault: Path, interface: Interface) -> str:
    try:
        text = (vault / interface.folders.threads).read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return "- none"
    return "\n".join(text.split("\n")[parse_frontmatter(text)[1] :]).strip() or "- none"


def _action_line(note: Note, interface: Interface) -> str:
    biggest = _biggest_section(note) if lint.note_type(note, interface)[1] in ("project", "area") else None
    spill = f"spill {biggest}, " if biggest else ""
    return f"⚠ Action: {note.rel} is {note.size / 1024:.1f} KB (options: {spill}trim, or accept)"


def _biggest_section(note: Note) -> str | None:
    lines = note.lines
    level2 = [(i, t) for i, level, t in note.headings if level == 2]
    ends = [i for i, _ in level2[1:]] + [len(lines)]
    sizes = [
        (sum(len(line.encode("utf-8")) + 1 for line in lines[start:end]), title)
        for (start, title), end in zip(level2, ends, strict=True)
    ]
    return max(sizes)[1] if sizes else None


def _write(vault: Path, rel: str, text: str) -> None:
    target = vault / rel
    write_atomic(vault, target, text, newline="")  # platform: newline="" stops Windows writing CRLF
    if begins := _BEGINS_RE.match(text):
        _drop_old_temp(target.with_name(f"{target.name}.tmp"), begins[0].encode(), target)


_BEGINS_RE = re.compile(r'# \w+ \(rendered |\{"date": ')


def _drop_old_temp(left: Path, begins: bytes, written: Path) -> None:
    """Releases before 0.31 wrote a view by way of `left`, beside it, and a
    kill left that there for lint and the next commit. A file of that name
    that doesn't begin as the view does is somebody's own, and a new one is
    that of such a release which renders right now."""
    with contextlib.suppress(OSError):
        if not is_left(left, written.stat().st_mtime):
            return
        with open(left, "rb") as file:
            is_ours = file.read(len(begins)) == begins
        if is_ours:
            left.unlink()


def _write_view(render, rel: str, vault: Path, interface: Interface, manifest: Manifest, host: str, model) -> None:
    _write(Path(vault), rel, render(vault, interface, manifest, dt.datetime.now(), host, model))


def write_current(vault: Path, interface: Interface, manifest: Manifest, host: str, model: VaultModel | None = None) -> None:
    """Render CURRENT.md and write it (atomically) where the interface says."""
    _write_view(render_current, interface.render.current, vault, interface, manifest, host, model)


def write_dashboard(vault: Path, interface: Interface, manifest: Manifest, host: str, model: VaultModel | None = None) -> None:
    _write_view(render_dashboard, interface.render.dashboard, vault, interface, manifest, host, model)


HOTSPOTS_FILE = ".erudition/hotspots.json"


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
    caution = {f.path for f in lint.size_findings(model.scan, interface)}

    def row(entry: Entry, kind: str) -> tuple[tuple, str]:
        return _dashboard_row(entry, kind, model, today, entry.rel in caution)

    tops = [
        (row(e, kind), sorted(row(c, kind) for c in model.projects if kind == "project" and c.parent == e.name))
        for kind, entries in (("area", model.areas), ("project", model.projects))
        for e in entries
        if not e.parent
    ]
    tops.sort(key=lambda top: top[0][0])

    out = [
        f"# Dashboard (rendered {now:%Y-%m-%d %H:%M}, {host})",
        "",
        "Rendered by Erudition from the project and area notes; edits here are overwritten.",
        "",
        "| Name | Status | Next | Open | Done (30d) | Milestones | Blocked | Last activity | Log (7d) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    out += [line for top, children in tops for _, line in (top, *children)] or ["| – | | | | | | | | |"]
    if model.not_migrated:
        out += ["", f"Not migrated: {', '.join(model.not_migrated)}"]

    spots = _hot_spots(vault, [p for p in model.projects if p.repo_path is not None], today, hot_spot_fn)
    if spots:
        out += ["", "## Hot spots (30 days)"]
    for name, files in spots:
        changes = "–" if files is None else ", ".join(f"`{path}` ({n})" for path, n in files) or "no changes"
        out.append(f"- [[{name}]]: {changes}")
    return "\n".join(out) + "\n"


def _dashboard_row(entry: Entry, kind: str, model: VaultModel, today: dt.date, over_caution: bool) -> tuple[tuple, str]:
    """The entry's sort key and table line: by group, then newest activity
    first, never-logged last within the group."""
    last = model.last_log(entry.name)
    week = sum(1 for line in model.lines_about(entry.name) if line.day >= today - dt.timedelta(days=6))
    parked = kind == "area" and entry.parked
    status = ("parked" if parked else "area") if kind == "area" else (entry.status or "–")
    stale = (
        not parked
        and not entry.blocked
        and entry.status != "done"
        and any(t.bucket in ("Now", "Later") for t in entry.open_tasks)
        and (last is None or (today - last).days >= 14)
    )
    group = 0 if entry.blocked else 3 if parked else 1 if stale else 2

    open_count = entry.open_count
    if entry.board is not None or entry.repo_missing:
        done = "–"
    else:
        since = today - dt.timedelta(days=29)
        done = str(sum(1 for t in entry.tasks if t.done and t.done_on and t.done_on >= since))
    checked = sum(1 for m in entry.milestones if m.done)
    name = ("↳ " if entry.parent else "") + f"[[{entry.name}]]" + (" ⚠" if over_caution else "")
    cells = [
        name + (" (stale)" if stale else ""),
        status,
        _cell(_short(entry.next)) if entry.next else "–",
        "–" if open_count is None else str(open_count),
        done,
        f"{checked}/{len(entry.milestones)}" if entry.milestones else "–",
        _cell(entry.blocked),
        last.isoformat() if last else "–",
        str(week),
    ]
    return (group, -last.toordinal() if last else 0, entry.name.lower()), "| " + " | ".join(cells) + " |"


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
    cache = read_json(Path(vault) / HOTSPOTS_FILE)
    repos = dict(cache.get("repos", {})) if cache.get("date") == today.isoformat() else {}
    missing = sorted({str(p.repo_path) for p in projects} - set(repos))

    def lookup(repo: str):
        try:
            return fn(Path(repo))
        except Exception as exc:  # noqa: BLE001
            print(f"erudition: dashboard git lookup failed for {repo}: {exc}", file=sys.stderr)

    if missing:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=min(8, len(missing))) as pool:
            repos.update(zip(missing, pool.map(lookup, missing), strict=True))
        try:
            ok = {key: files for key, files in repos.items() if files is not None}
            _write(Path(vault), HOTSPOTS_FILE, json.dumps({"date": today.isoformat(), "repos": ok}))
        except OSError:
            pass
    return [(p.name, repos[str(p.repo_path)]) for p in projects]


def dashboard_is_stale(vault: Path, interface: Interface, mtimes: Mapping[str, float] | None = None) -> bool:
    """True when a vault `.md` outside `.erudition/`, the archive and the
    rendered files is newer than the Dashboard (or there is none yet), by
    `mtimes` or by a look at each file."""
    try:
        rendered = (Path(vault) / interface.render.dashboard).stat().st_mtime
    except OSError:
        return True
    skip = {interface.render.current, interface.render.dashboard, interface.render.installed}
    archive = interface.folders.archive.strip("/") + "/"
    return any(
        mtime > rendered
        for rel, mtime in (lint.file_mtimes(vault) if mtimes is None else mtimes).items()
        if rel.endswith(".md") and rel not in skip and not rel.startswith(archive)
    )
