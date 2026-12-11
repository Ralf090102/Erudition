"""The vault's note interface: what lint, the renderers, the log tool and the
memory checks read.

A vault declares its note interface in a TOML file and names it in the
manifest (`[notes] interface = "System/note-interface.toml"`). No key means
the features built on it are off. The file says where things live, which
note type each location holds, what each type must contain, the size tiers,
which paths are exempt, which Log-line sources are allowed, how strict
`save_memory` is, and where rendered files go.

Every section is optional; omitted keys take the defaults below. A file that
exists but can't be read, or that has a value of the wrong shape, raises
`InterfaceError` with a one-line message naming the file; callers show it as
a warning and carry on (fail open).
"""

from __future__ import annotations

import dataclasses
import fnmatch
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

from erudition.manifest import Manifest

_ACCOUNT_ID = re.compile(r"[a-z0-9-]+")


class InterfaceError(RuntimeError):
    """Raised when the interface file named by the manifest is missing or malformed."""


@dataclass(frozen=True)
class Folders:
    """Where things live, vault-relative, with forward slashes. In `daily`,
    {yyyy}, {mm} and {dd} are the date's year, month and day, zero-padded."""

    projects: str = "01-Projects"
    areas: str = "02-Areas"
    daily: str = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
    daily_template: str = "Templates/Daily.md"
    memory: str = "Memory"
    archive: str = "04-Archive"
    threads: str = "Memory/threads.md"
    attachments: str = "Attachments"


@dataclass(frozen=True)
class NoteType:
    """What a note of one `type` must hold."""

    name: str
    required: tuple[str, ...] = ()
    enums: dict[str, tuple[str, ...]] = field(default_factory=dict)
    sections: tuple[str, ...] = ()
    optional_sections: tuple[str, ...] = ()
    tier: str | None = None


@dataclass(frozen=True)
class Tier:
    """Size thresholds in KB: a target, a warning, and a flag for the user."""

    ideal: float
    caution: float
    action: float


@dataclass(frozen=True)
class LogSpec:
    """`sources` are fnmatch patterns, e.g. "manual", "auto:*". A tag may
    add an account ID after a comma (`manual, tuncarp`); the source part is
    matched and the suffix must be shaped like an account ID."""

    sources: tuple[str, ...] = ("manual",)

    def allows(self, source: str) -> bool:
        part, comma, account = (s.strip() for s in source.partition(","))
        if comma and not _ACCOUNT_ID.fullmatch(account):
            return False
        return any(fnmatch.fnmatchcase(part, pattern) for pattern in self.sources)


@dataclass(frozen=True)
class MemorySpec:
    """`types` lists the allowed memory `type` values; empty means any."""

    require_sessions: bool = True
    require_provenance: bool = True
    types: tuple[str, ...] = ()


@dataclass(frozen=True)
class RenderSpec:
    current: str = "CURRENT.md"
    dashboard: str = "Dashboard.md"
    installed: str = "System/Installed.md"


@dataclass(frozen=True)
class Interface:
    """A vault's note interface.

    `locations` maps a glob to a note type, in file order; the first match
    wins. A segment may use {folder}, the name of the folder that holds it
    (`01-Projects/*/{folder}.md`), and `**` matches any number of folders.
    `exempt` is `[exempt] paths`: a trailing slash means "this folder and
    everything in it"; anything else is a glob as in `locations`.
    `accounts` are the non-personal account IDs the manifest declares, which
    a `touched_by` key or a Log tag may name; None means unknown (not
    checked). The interface TOML holds no closed list of frontmatter keys,
    so `touched_by` needs no declaration there.
    """

    path: Path
    folders: Folders = field(default_factory=Folders)
    locations: dict[str, str] = field(default_factory=dict)
    types: dict[str, NoteType] = field(default_factory=dict)
    tiers: dict[str, Tier] = field(default_factory=dict)
    exempt: tuple[str, ...] = ()
    log: LogSpec = field(default_factory=LogSpec)
    memory: MemorySpec = field(default_factory=MemorySpec)
    render: RenderSpec = field(default_factory=RenderSpec)
    accounts: frozenset[str] | None = None

    def is_exempt(self, path: str | Path) -> bool:
        rel = _rel(path)
        return any(
            rel.startswith(entry) or rel == entry.rstrip("/") if entry.endswith("/") else _match(entry, rel)
            for entry in self.exempt
        )

    def type_for(self, path: str | Path) -> str | None:
        """The note type a vault-relative path should have, or None when the
        path is exempt or no location maps it."""
        rel = _rel(path)
        if self.is_exempt(rel):
            return None
        return next((type_name for pattern, type_name in self.locations.items() if _match(pattern, rel)), None)

    def tier_for(self, kind: str) -> Tier | None:
        """The size tier for a note type (through its `tier` key, else a
        tier of the same name) or for a non-type kind such as `CLAUDE.md`."""
        note_type = self.types.get(kind)
        return self.tiers.get(note_type.tier if note_type and note_type.tier else kind)

    def daily_path(self, day: date) -> str:
        """The vault-relative path of the Daily note for `day`."""
        return (
            self.folders.daily.replace("{yyyy}", f"{day.year:04d}")
            .replace("{mm}", f"{day.month:02d}")
            .replace("{dd}", f"{day.day:02d}")
        )

    def daily_date(self, path: str | Path) -> date | None:
        """The date a Daily-note path stands for, or None if it isn't one."""
        match = _daily_regex(self.folders.daily).fullmatch(_rel(path))
        if match is None:
            return None
        try:
            return date(*(int(match[key]) for key in ("yyyy", "mm", "dd")))
        except (IndexError, ValueError):
            return None


def load_interface(vault_path: Path, manifest: Manifest) -> Interface | None:
    """Read the interface the manifest names; None when it names none."""
    if not manifest.notes_interface:
        return None
    path = Path(vault_path) / manifest.notes_interface
    if not path.is_file():
        raise InterfaceError(f"Note interface {path} not found ([notes] interface in the manifest)")
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise InterfaceError(f"Can't read the note interface {path}: {exc}") from exc
    try:
        interface = _parse(path, data)
    except (TypeError, ValueError) as exc:
        raise InterfaceError(f"Note interface {path}: {exc}") from exc
    return dataclasses.replace(interface, accounts=_accounts(manifest))


def _accounts(manifest: Manifest) -> frozenset[str] | None:
    from erudition.access import PERSONAL

    try:
        table = manifest.access
    except Exception:  # noqa: BLE001
        return None
    return frozenset(name for name in table.accounts if name != PERSONAL)


def _parse(path: Path, data: dict[str, Any]) -> Interface:
    folders, log, memory, render = (_table(data, key) for key in ("folders", "log", "memory", "render"))

    types = {}
    for name, spec in _table(data, "types").items():
        spec = _as_table(spec, f"types.{name}")
        enums = _as_table(spec.get("enums", {}), f"types.{name}.enums")
        types[name] = NoteType(
            name=name,
            required=_strs(spec.get("required", []), f"types.{name}.required"),
            enums={key: _strs(values, f"types.{name}.enums.{key}") for key, values in enums.items()},
            **_fields(NoteType, spec, f"types.{name}", "sections", "optional_sections", "tier"),
        )

    tiers = {}
    for kind, spec in _table(data, "tiers").items():
        spec = _as_table(spec, f"tiers.{kind}")
        try:
            tiers[kind] = Tier(*(float(spec[key]) for key in ("ideal", "caution", "action")))
        except KeyError as exc:
            raise ValueError(f"tiers.{kind} needs {exc.args[0]}") from None

    locations = {pattern: _str(type_name, "locations") for pattern, type_name in _table(data, "locations").items()}
    return Interface(
        path=path,
        folders=Folders(**_fields(Folders, folders, "folders")),
        locations=locations,
        types=types,
        tiers=tiers,
        exempt=_strs(_table(data, "exempt").get("paths", []), "exempt.paths"),
        log=LogSpec(**_fields(LogSpec, log, "log")),
        memory=MemorySpec(**_fields(MemorySpec, memory, "memory")),
        render=RenderSpec(**_fields(RenderSpec, render, "render")),
    )


def _fields(spec: type, table: dict[str, Any], where: str, *names: str) -> dict[str, Any]:
    """The table's values for the dataclass's fields (all, or `names`), each
    checked against the field's annotation; an omitted key keeps its default."""
    return {
        f.name: _CHECKS[str(f.type)](table[f.name], f"{where}.{f.name}")
        for f in dataclasses.fields(spec)
        if f.name in table and f.name in (names or table)
    }


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    return _as_table(data.get(key, {}), key)


def _as_table(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{where} must be a table")
    return value


def _str(value: Any, where: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{where} must be a string")
    return value


def _strs(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise TypeError(f"{where} must be a list of strings")
    return tuple(value)


def _bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{where} must be true or false")
    return value


_CHECKS = {"str": _str, "str | None": _str, "bool": _bool, "tuple[str, ...]": _strs}


def _rel(path: str | Path) -> str:
    """A vault-relative path in forward-slash form."""
    text = str(path).replace("\\", "/")
    return str(PurePosixPath(text)) if text else text


def _match(pattern: str, rel: str) -> bool:
    return _match_parts(pattern.split("/"), rel.split("/"), parent=None)


def _match_parts(pattern: list[str], parts: list[str], parent: str | None) -> bool:
    if not pattern:
        return not parts
    head, rest = pattern[0], pattern[1:]
    if head == "**":
        matches_zero_folders = _match_parts(rest, parts, parent)
        return matches_zero_folders or (bool(parts) and _match_parts(pattern, parts[1:], parts[0]))
    if not parts:
        return False
    if "{folder}" in head:
        if parent is None:
            return False
        head = head.replace("{folder}", re.sub(r"([*?\[])", r"[\1]", parent))
    return fnmatch.fnmatchcase(parts[0], head) and _match_parts(rest, parts[1:], parts[0])


def _daily_regex(pattern: str) -> re.Pattern[str]:
    out, seen = "", set()
    for index, piece in enumerate(re.split(r"\{(yyyy|mm|dd)\}", pattern)):
        if index % 2 == 0:
            out += re.escape(piece)
        else:
            out += f"(?P={piece})" if piece in seen else f"(?P<{piece}>\\d{{{len(piece)}}})"
            seen.add(piece)
    return re.compile(out)
