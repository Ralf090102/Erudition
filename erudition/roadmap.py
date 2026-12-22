"""A project's Roadmap (v19 D5, D11): the versions its repo's `specs/` plans,
read from `specs/board.md` and each `specs/vN/plan.md`. No HTTP here, and
nothing is stored.

`repo_folder` is the one rule for which folder a project note's `repo:`
names; the Dashboard's boards (`render`) follow it too. It lets a note name
one folder under this machine's `projects_root` and nothing else, since an
account can write its own project note. For an account other than personal,
the folder must also be a repo of a zone it may read: that is judged before
the folder is looked for, so a refused name and a repo that isn't there get
the same answer.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from typing import Any

from erudition import access, lint
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.interface import load_interface
from erudition.manifest import load_manifest

_FOLDER_NAME = re.compile(r"(?!~)[^/\\:\0]+")
_VERSION = re.compile(r"v(\d{1,6})(?![\w-]|\.\d)")
_WAVE = re.compile(r"(?<!\d)\d{1,6}(?!\d)")
_TITLE = re.compile(r"v\d+\s*:\s*(?P<title>.+)")
_CELL_END = re.compile(r"(?<!\\)\|")
_LINK = re.compile(r"\[([^\[\]]*)\]\([^()]*\)")
_STATUS_END = re.compile(r"[:.,;(]")
_ITEM = re.compile(r"(?:[-*+]|\d+[.)])\s+")
_RULE = re.compile(r"([-*_])(?:\s*\1){2,}")
_GOAL = re.compile(r"\*\*Goal:\*\*\s*")
STATUS_WORDS = 4


def repo_folder(name: str, projects_root: str | Path | None) -> Path | None:
    """The folder `repo: <name>` means on this machine, links followed,
    whether or not it is there. None for anything but the name of one folder
    that lies inside `projects_root`."""
    if not projects_root or not _FOLDER_NAME.fullmatch(name):
        return None
    try:
        root = Path(projects_root).expanduser().resolve()
        folder = (root / name).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return folder if folder != root and access.inside(folder, root) else None


def spec(repo: Path, name: str) -> str | None:
    """The text of `specs/<name>`, None when there is none. A file that lies
    outside the repo once links are followed, or a link that leads to itself,
    counts as not there; one that can't be read raises OSError or
    UnicodeDecodeError. `repo` is a path with its links followed and isn't
    followed again: a repo that became a link since it was judged holds
    nothing."""
    try:
        path = (repo / "specs" / name).resolve()
    except RuntimeError:
        return None
    if not path.is_relative_to(repo) or not path.is_file():
        return None
    return path.read_text(encoding="utf-8-sig")


def document(config: EruditionConfig, rel: str, view: AccountView | None) -> dict[str, Any] | None:
    """The roadmap of the project note at `rel` for the viewer, None for a
    project with no repo it may see. Raises as `project.document` does."""
    from erudition import project, reader

    vault = Path(config.vault_path)
    clean, path = project._files(vault, view).locate(rel, (".md",))
    try:
        text = reader._read(path)
    except OSError:
        raise reader.NoNote from None
    note = lint.parse_note(clean, text, len(text))
    manifest = load_manifest(vault, config.manifest_path)
    project._refuse_other_types(clean, note, load_interface(vault, manifest))
    root = (manifest.current_host()[1] or {}).get("projects_root")
    named = note.frontmatter.get("repo")
    repo = repo_folder(named, root) if isinstance(named, str) else None
    if repo is None or root is None or not _may_read(repo, Path(root), vault, view):
        return None
    if not repo.is_dir():
        return {"state": "missing", "versions": [], "board_unread": False}
    return read(repo)


def _may_read(repo: Path, root: Path, vault: Path, view: AccountView | None) -> bool:
    if view is None:
        return True
    from erudition import denyrules

    zone = denyrules.folder_zone(view.table, repo, root, vault)
    return zone is not None and view.table.accounts[view.account].allows(zone, "read")


def read(repo: Path) -> dict[str, Any]:
    """The roadmap of the repo at `repo`, a path with its links followed:
    every version the board or a plan names, the newest first. `open` marks
    those being built, or the newest when none is."""
    plans = _plans(repo)
    try:
        board, board_unread = _board(spec(repo, "board.md") or ""), False
    except (OSError, UnicodeDecodeError):
        board, board_unread = {}, True
    found = [_version(number, board.get(number, {}), plans.get(number, {})) for number in sorted({*board, *plans}, reverse=True)]
    building = [version for version in found if (version["status"] or "").casefold() == "building"]
    for version in building or found[:1]:
        version["open"] = True
    return {"state": "ok" if found else "empty", "versions": found, "board_unread": board_unread}


def _version(number: int, board: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    known = {"title": None, "status": None, "build": None, "goal": None, "waves": [], "skipped": 0, "amendments": [], "unread": False, **board, **plan}
    if known["unread"]:
        known |= {"status": None, "build": None, "goal": None, "waves": [], "skipped": 0, "amendments": []}
    return {"name": f"v{number}", "open": False, **known}


def _title(line: str) -> str:
    """A heading line's words after `vN: `, else all of them, as written:
    `Note.headings` has them without their code."""
    heading = line.strip().lstrip("#").strip()
    unclosed = heading.rstrip("#")
    if unclosed[-1:].isspace():
        heading = unclosed.rstrip()
    said = _TITLE.fullmatch(heading)
    return said["title"] if said else heading


def _plans(repo: Path) -> dict[int, dict[str, Any]]:
    try:
        names = [folder.name for folder in (repo / "specs").iterdir()]
    except OSError:
        return {}
    found = {}
    for name in names:
        number = _VERSION.fullmatch(name)
        if number and (plan := _plan(repo, name)) is not None:
            found[int(number[1])] = plan
    return found


def _plan(repo: Path, version: str) -> dict[str, Any] | None:
    try:
        text = spec(repo, f"{version}/plan.md")
    except (OSError, UnicodeDecodeError):
        return {"unread": True}
    if text is None:
        return None
    note = lint.parse_note("", text, len(text))
    title = next((_title(note.lines[index]) for index, level, _ in note.headings if level == 1), None)
    status, build = (value if isinstance(value, str) and value else None for value in (note.frontmatter.get("status"), note.frontmatter.get("build")))
    return {"status": status, "build": build, "goal": _goal(note), "amendments": _entries(note, "Amendments"), "unread": status is None,
            **({"title": title} if title else {})}


def _goal(note: lint.Note) -> str | None:
    """The first paragraph under `## Goal`, else the one that starts
    `**Goal:**`."""
    lines = note.lines
    own = [lines[index].strip() for index, _ in note.section("Goal")]
    if not any(own):
        prose = [lines[index].strip() for index, _ in note.prose]
        start = next((at for at, line in enumerate(prose) if _GOAL.match(line)), len(prose))
        own = [_GOAL.sub("", line, count=1) if at == 0 else line for at, line in enumerate(prose[start:])]
    paragraph: list[str] = []
    for line in own:
        if line and not line.startswith("#"):
            paragraph.append(line)
        elif paragraph:
            break
    return " ".join(paragraph) or None


def _entries(note: lint.Note, title: str) -> list[str]:
    """Each top-level list item or paragraph under a heading as one line, what
    is nested in an item after it. Headings, tables and code are left out."""
    lines, found = note.lines, list[list[str]]()
    last, in_item, is_going, set_in = -1, False, False, 0
    for index, _ in note.section(title):
        line = lines[index].expandtabs(4)
        said, start = line.strip(), len(line) - len(line.lstrip())
        was_going, is_going = is_going and index == last + 1, bool(said) and not said.startswith(("#", "|")) and not _RULE.fullmatch(said)
        last = index
        if not is_going:
            in_item = in_item and not said
            continue
        item = _ITEM.match(said)
        if in_item and start >= set_in + 2:
            found[-1].append(f"· {said[item.end():]}" if item else said)
        elif item or not was_going:
            found.append([said[item.end():] if item else said])
            in_item, set_in = item is not None, start
        else:
            found[-1].append(said)
    return [" ".join(entry) for entry in found]


def _board(text: str) -> dict[int, dict[str, Any]]:
    """Each `## vN` of the board with the tickets of the first table under it
    that has them."""
    note = lint.parse_note("", text, len(text))
    lines, prose = note.lines, [index for index, _ in note.prose]
    tops = [(start, heading if level == 2 else "") for start, level, heading in note.headings if level <= 2]
    found = dict[int, dict[str, Any]]()
    for (start, heading), (end, _) in pairwise([*tops, (len(lines), "")]):
        number = _VERSION.match(heading)
        if number is None:
            continue
        rows = [(index, lines[index].strip()) for index in prose[bisect_right(prose, start):bisect_left(prose, end)]]
        known = found.setdefault(int(number[1]), {"title": _title(lines[start]), "waves": [], "skipped": 0})
        if not known["waves"]:
            tickets, known["skipped"] = next((read for table in _tables(rows) if (read := _tickets(table)) is not None), ([], 0))
            known["waves"] = _waves(tickets)
    return found


def _tables(rows: list[tuple[int, str]]) -> Iterator[list[list[str]]]:
    table: list[list[str]] = []
    last = -1
    for index, line in rows:
        if line.startswith("|") and (not table or index == last + 1):
            table.append(_cells(line))
        elif table:
            yield table
            table = [_cells(line)] if line.startswith("|") else []
        last = index
    if table:
        yield table


def _cells(line: str) -> list[str]:
    cells = _CELL_END.split(line)[1:]
    return [cell.replace("\\|", "|").strip() for cell in (cells[:-1] if cells and not cells[-1].strip() else cells)]


def _tickets(table: list[list[str]]) -> tuple[list[dict[str, Any]], int] | None:
    """The table's tickets and how many rows couldn't be read; None for a
    table that names no tickets."""
    header = [cell.casefold() for cell in table[0]]
    if "ticket" not in header or "status" not in header:
        return None
    tickets, skipped, status_at = [], 0, header.index("status")
    for cells in table[1:]:
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        over = len(cells) - len(header)
        if over < 0:
            skipped += 1
            continue
        cells = [*cells[:status_at], " | ".join(cells[status_at:status_at + over + 1]), *cells[status_at + over + 1:]]
        row = dict(zip(header, cells, strict=True))
        status, evidence = split_status(row["status"])
        wave = _WAVE.search(row.get("wave", ""))
        depends = row.get("depends on", "")
        link = _LINK.search(row["ticket"])
        tickets.append({"number": row.get("#", ""), "name": link[1] if link else row["ticket"], "status": status, "evidence": evidence,
                        "depends": depends if re.search(r"\w", depends) else "", "wave": int(wave[0]) if wave else None})
    return tickets, skipped


def split_status(cell: str) -> tuple[str, str]:
    """A status cell's words before the first `:`, `.`, `,`, `;` or `(`, and
    the evidence after them. More than `STATUS_WORDS` words before it are a
    sentence, whose first word is the status."""
    end = _STATUS_END.search(cell)
    said = (cell[:end.start()] if end else cell).strip()
    if len(said.split()) > STATUS_WORDS:
        said = said.split()[0]
        return said, cell.strip()[len(said):].strip()
    if end is None:
        return said, ""
    return said, cell[end.start() if end[0] == "(" else end.end():].strip()


def _waves(tickets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    waves: dict[int | None, list[dict[str, Any]]] = {}
    for ticket in tickets:
        waves.setdefault(ticket.pop("wave"), []).append(ticket)
    return [{"wave": wave, "tickets": waves[wave]} for wave in sorted(waves, key=lambda wave: (wave is None, wave or 0))]
