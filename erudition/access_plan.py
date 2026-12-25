"""A change of access as a plan that is looked at first, and an apply that
writes that plan or nothing. No prompt and no print: `erudition access` and
`erudition zone` ask their questions around it.

`plan_approve`, `plan_grant`, `plan_revoke` and `plan_grants` read the manifest
and `System/access.lock` once and give a `Plan`: the manifest's new text, what
approving it changes, the notes each account gains and loses, what the content
scan finds in what is gained, and the linked files that could join. A plan
writes nothing. What it doesn't need to write (`gains`, `losses`, `hits`,
`offers`) is worked out when it is first asked for, and kept.

`apply` works nothing out again. Under the vault's lock it compares both files
with the digests the plan was made from, raises `Changed` when either is
another, and else writes the manifest, then the lock; the deny rules and the
CLAUDE.md files follow. A crash between the manifest and the lock leaves a
difference the next `access approve` shows and finishes.

`write_manifest` is the one writer of the manifest for every command here.

A plan names personal notes and quotes what the scan found in them. It is for
the personal account's own screen: no class here shows its contents when it is
printed, and no error names a note that the manifest doesn't.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import functools
import hashlib
import io
import json
import os
import re
import tomllib
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any, Literal, NamedTuple

from erudition import access, bootstrap, dailynote, denyrules, lint, logline, suggest
from erudition.access import ACTIONS, PERSONAL, AccessTable
from erudition.git_utils import git_output
from erudition.interface import Interface, InterfaceError
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, ManifestError, host_key, path_under, same_path_key, text_in
from erudition.vault import Vault

NAMED = 200
"""How many of the notes that change hands a plan names; it counts them all."""

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SECRET_NAME_RE = re.compile(r"^(\.env.*|.*\.pem|.*\.key|credentials.*|id_rsa.*)$", re.IGNORECASE)


class AccessCliError(Exception):
    """A refusal: the message is printed and the command exits `code`. It is
    one line, with `more` below it."""

    def __init__(self, message: str, code: int = 1, more: Iterable[str] = ()) -> None:
        super().__init__("\n".join(map(access.shown, (message, *more))))
        self.code = code


class Changed(AccessCliError):
    """The manifest or the lock is no longer the one the change was made
    from. Nothing was written."""

    def __init__(self, what: str = "manifest") -> None:
        super().__init__(f"The {what} changed meanwhile; look again.")


class NotOneTable(AccessCliError):
    """An offer that can't be written, for the way the manifest spells the
    table it belongs in. The plan stays as it is."""


def _require_personal(vault: Path, what: str) -> None:
    account = access.current_account(vault)
    if account.kind != "personal":
        raise AccessCliError(f"Refused: only the personal account can {what} (this is {account.id}).")


def _interface(vault: Path) -> Interface | None:
    """None also for one that isn't valid, which `erudition lint` says. Raises
    AccessCliError for one in another encoding: that is a file saved wrong a
    moment ago, and a change planned meanwhile would look in other folders."""
    try:
        return Vault(vault).interface
    except (InterfaceError, ManifestError) as exc:
        if isinstance(exc.__cause__, UnicodeDecodeError):
            raise AccessCliError(str(exc)) from exc
        return None


def _projects_root(interface: Interface | None) -> str:
    return interface.folders.projects.strip("/") if interface else access.DEFAULT_PROJECTS_NOTES


def _header_key(row: str) -> tuple[str, ...] | None:
    match = re.match(r"^\s*\[(?!\[)(?P<inner>[^\[\]]+)\]\s*(?:#.*)?$", row)
    if match is None:
        return None
    try:
        data: object = tomllib.loads(f"[{match['inner']}]\n")
    except tomllib.TOMLDecodeError:
        return None
    key: list[str] = []
    while isinstance(data, dict) and len(data) == 1:
        ((name, data),) = data.items()
        key.append(name)
    return tuple(key)


def _array_key(row: str) -> tuple[str, ...] | None:
    """The key of a `[[array.of.tables]]` header row, else None."""
    match = re.match(r"^\s*\[\[(?P<inner>[^\[\]]+)\]\]\s*(?:#.*)?$", row)
    return _header_key(f"[{match['inner']}]") if match else None


def _table_spans(rows: list[str], wanted: Callable[[tuple[str, ...]], bool]) -> list[tuple[int, int]]:
    """(header row, past-last row) of every table whose key `wanted` accepts.
    Blank and comment rows just above the next header belong to that header."""
    spans = []
    for start, row in enumerate(rows):
        key = _header_key(row)
        if key is None or not wanted(key):
            continue
        end = next((i for i in range(start + 1, len(rows)) if re.match(r"^\s*\[", rows[i])), len(rows))
        if end < len(rows):
            while end > start + 1 and (not rows[end - 1].strip() or rows[end - 1].lstrip().startswith("#")):
                end -= 1
        spans.append((start, end))
    return spans


def _toml_key(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else json.dumps(name, ensure_ascii=False)


def _toml_value(value: object) -> str:
    if isinstance(value, (bool, str)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, Mapping):
        return "{ " + ", ".join(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise AccessCliError(f"can't write {value!r} to the manifest")


def set_table(text: str, key: tuple[str, ...], block: Mapping[str, object]) -> str:
    """`text` with table `key` replaced by `block` (appended when missing);
    every other row unchanged."""
    rows = text.split("\n")
    table = ["[" + ".".join(map(_toml_key, key)) + "]", *(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in block.items())]
    spans = _table_spans(rows, lambda found: found == key)
    if not spans:
        return text.rstrip("\n") + "\n\n" + "\n".join(table) + "\n"
    start, end = spans[0]
    rows[start:end] = table
    return "\n".join(rows)


def _account_raw(text: str, data: dict, account_id: str) -> dict:
    """The account's keys, when the manifest declares it as one plain
    `[accounts.<id>]` table: the only shape `set_table` can rewrite."""
    raw = (data.get("accounts") or {}).get(account_id)
    if account_id == PERSONAL:
        raise AccessCliError("The personal account holds every grant; nothing to change.")
    if not isinstance(raw, dict):
        raise AccessCliError(f"Unknown account {account_id!r}; add it with `erudition scope add <Name>`.")
    _require_plain(text, ("accounts", account_id))
    return dict(raw)


def _require_plain(text: str, key: tuple[str, ...]) -> None:
    """Refuses unless table `key` is written as one plain table."""
    rows = text.split("\n")
    headers = [_header_key(rows[start]) for start, _ in _table_spans(rows, lambda found: found[:2] == key)]
    arrays = [k for k in map(_array_key, rows) if k is not None and k[:2] == key]
    if headers != [key] or arrays:
        raise AccessCliError(
            f"[{'.'.join(_toml_key(k) for k in key)}] isn't one plain table in {DEFAULT_MANIFEST_PATH} (sub-tables, "
            "an inline table or dotted keys); edit it by hand, then run `erudition access approve`."
        )


def _grant(text: str, data: dict, account_id: str, zone_id: str) -> tuple[dict, dict | None]:
    """The account's keys (`_account_raw`) with its `grants` copied, and of
    those the grant on `zone_id`, if any."""
    raw = _account_raw(text, data, account_id)
    raw["grants"] = [dict(g) for g in raw.get("grants", [])]
    return raw, next((g for g in raw["grants"] if g.get("zone") == zone_id), None)


def _with_exactly(text: str, data: dict, account_id: str, zone_id: str, allow: list[str]) -> str:
    """`text` with the account's grant on `zone_id` allowing `allow`, or
    without that grant when it is empty."""
    raw, current = _grant(text, data, account_id, zone_id)
    if not allow:
        raw["grants"] = [g for g in raw["grants"] if g is not current]
    elif current is None:
        raw["grants"].append({"zone": zone_id, "allow": allow})
    else:
        current["allow"] = allow
    return set_table(text, ("accounts", account_id), raw)


def _with_grant(text: str, data: dict, account_id: str, zone_id: str, wanted: Sequence[str]) -> str:
    """`text` with `wanted` merged into the account's grant on `zone_id`."""
    _, current = _grant(text, data, account_id, zone_id)
    held = current.get("allow", []) if current else []
    return _with_exactly(text, data, account_id, zone_id, [a for a in ACTIONS if a in {*held, *wanted}])


def _accepted_text(text: str, offer: suggest.Offer) -> str:
    """`text` with `offer` written in: `read` merged into each reader's grant,
    or the personal target appended to the source zone's `notes`."""
    if isinstance(offer, suggest.ZoneOffer):
        for reader in offer.readers:
            text = _with_grant(text, tomllib.loads(text), reader, offer.zone, ["read"])
        return text
    key = ("zones", offer.source_zone)
    raw = tomllib.loads(text)["zones"][offer.source_zone]
    _require_plain(text, key)
    return set_table(text, key, {**raw, "notes": [*raw.get("notes", []), offer.target]})


def _actions(raw: str | Sequence[str]) -> list[str]:
    wanted = [a.strip() for a in (raw.split(",") if isinstance(raw, str) else raw) if a.strip()]
    unknown = [a for a in wanted if a not in ACTIONS]
    if unknown or not wanted:
        raise AccessCliError(f"Actions are a comma-separated list of {', '.join(ACTIONS)}; got {raw!r}.")
    return [a for a in ACTIONS if a in wanted]


@dataclasses.dataclass(frozen=True)
class Digests:
    """The sha256 of the manifest's bytes and of the lock's; None for a file
    that isn't there. One that can't be read has none and equals nothing: no
    plan is made from it, and an `apply` that meets it raises `Unreadable`."""

    manifest: str | None
    lock: str | None


@dataclasses.dataclass(frozen=True, repr=False)
class ManifestText:
    """One read of the manifest: its text with `\\n` newlines and no byte
    order mark, the newline the file uses, its bytes, and their digest (None:
    no file)."""

    text: str
    newline: str
    data: bytes
    digest: str | None


class Unreadable(AccessCliError):
    """The manifest or the lock is there and can't be read."""

    def __init__(self, rel: str, why: OSError) -> None:
        super().__init__(f"Can't read {rel} ({why.strerror or type(why).__name__}), so nothing was changed.")


def _bytes(vault: Path, rel: str) -> bytes | None:
    path = vault / rel
    try:
        return denyrules.when_free(path.read_bytes, path)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return None
    except OSError as exc:
        raise Unreadable(rel, exc) from exc


def _digest(data: bytes | None) -> str | None:
    return None if data is None else hashlib.sha256(data).hexdigest()


def _manifest_text(vault: Path) -> ManifestText:
    data = _bytes(vault, DEFAULT_MANIFEST_PATH)
    text = text_in(data or b"")
    return ManifestText(text.replace("\r\n", "\n"), "\r\n" if "\r\n" in text else "\n", data or b"", _digest(data))


def _lock(vault: Path) -> tuple[str | None, AccessTable | access.LockProblem]:
    """The lock's digest, and the table those same bytes approve or why there
    is none (`access.load_lock`)."""
    data = _bytes(vault, access.LOCK_PATH)
    if data is None:
        return None, access.LockProblem("missing")
    try:
        text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8").read()
    except UnicodeDecodeError as exc:
        return _digest(data), access.LockProblem("unreadable", str(exc))
    return _digest(data), access.parse_lock(text)


def _refuse_unless(vault: Path, before: Digests) -> None:
    """Raises `Changed` for a file that isn't the one `before` was taken of,
    and `Unreadable` for one that nobody can tell it of."""
    for rel, what, digest in ((DEFAULT_MANIFEST_PATH, "manifest", before.manifest),
                              (access.LOCK_PATH, "approved access", before.lock)):
        if _digest(_bytes(vault, rel)) != digest:
            raise Changed(what)


def _raw(vault: Path) -> tuple[ManifestText, dict]:
    """The manifest as text with `\n` newlines, and parsed."""
    path = vault / DEFAULT_MANIFEST_PATH
    read = _manifest_text(vault)
    try:
        data = tomllib.loads(read.text)
    except tomllib.TOMLDecodeError as exc:
        raise AccessCliError(f"Can't read {DEFAULT_MANIFEST_PATH}: {exc}") from exc
    try:
        access.refuse_legacy(data, data.get("hosts"))
    except ManifestError as exc:
        raise ManifestError(f"{path}: {exc}") from exc
    return read, data


def _live(vault: Path) -> tuple[ManifestText, dict]:
    """`_raw`, with the text ready for v6 tables: `[access] schema = 2` is
    added when missing."""
    read, data = _raw(vault)
    if "access" in data:
        return read, data
    return dataclasses.replace(read, text=set_table(read.text, ("access",), {"schema": access.SCHEMA})), data


def table_of(text: str) -> AccessTable:
    """The access table `text` declares, validated as reading the manifest would."""
    data = tomllib.loads(text)
    hosts = data.get("hosts", {})
    return access.load_access(data, hosts if isinstance(hosts, dict) else {})


def _checked_table(text: str) -> AccessTable:
    try:
        return table_of(text)
    except (ManifestError, tomllib.TOMLDecodeError) as exc:
        raise AccessCliError(f"Nothing changed: {exc}") from exc


def write_manifest(vault: Path, text: str, read: str | None) -> str:
    """Write `text` (`\\n` newlines) over the manifest whose digest is `read`,
    with CRLF when the file has one anywhere, by a temp file in `.erudition/`
    and a rename; the digest it has then. Another program's change since then raises
    `Changed`; a manifest that isn't valid when read back is put back as it
    was, and one that can't be read is told of with where the change stands.

    Every command here writes the manifest through this function, and so does
    `bootstrap` for a new machine. An editor or a `git pull` takes no lock, so
    the file is compared once more right before the rename."""
    _require_personal(vault, "change access")
    _checked_table(text)
    path = vault / DEFAULT_MANIFEST_PATH
    with logline.vault_lock(vault):
        original = _manifest_text(vault)
        if original.digest != read:
            raise Changed
        written = text.replace("\n", original.newline).encode()
        _replace(vault, path, written, original.data)
        try:
            denyrules.when_free(lambda: Vault(vault).manifest, path)
        except OSError as exc:
            raise AccessCliError(f"The change is in {DEFAULT_MANIFEST_PATH} and waits for `erudition access approve`, "
                                 f"but the file can't be read back: {exc.strerror or type(exc).__name__}.") from exc
        except ManifestError as exc:
            if original.digest is not None:
                _replace(vault, path, original.data, written)
            raise AccessCliError(f"Nothing changed, manifest restored: {exc}") from exc
    return hashlib.sha256(written).hexdigest()


def _replace(vault: Path, manifest: Path, data: bytes, was: bytes) -> None:
    try:
        dailynote.write_bytes_atomic(vault, manifest, data, was)
    except dailynote.Overtaken as exc:
        raise Changed from exc


def _shown(value: object) -> str:
    if value is None:
        return "none"
    if isinstance(value, list):
        return ",".join(str(v) for v in value) or "none"
    if isinstance(value, dict):
        return ",".join(f"{k}={v}" for k, v in value.items()) or "none"
    return str(value)


def diff_lines(old: AccessTable, new: AccessTable) -> list[str]:
    """One `+`, `-` or `~` line per change from `old` to `new`, as
    `access.shown` has it. A new zone or account has one for each thing it
    says of itself, and so has one that goes: its name alone doesn't tell what
    it opens or held."""
    a, b = json.loads(access.canonical(old)), json.loads(access.canonical(new))
    out: list[str] = []
    for host in sorted(set(a["projects_roots"]) | set(b["projects_roots"])):
        was, now = a["projects_roots"].get(host), b["projects_roots"].get(host)
        if was != now:
            out.append(f"~ projects_root {host} {_shown(was)} -> {_shown(now)}")
    for kind in ("zone", "account"):
        for ident in sorted(set(a[f"{kind}s"]) | set(b[f"{kind}s"])):
            was, now = a[f"{kind}s"].get(ident), b[f"{kind}s"].get(ident)
            if now is None:
                out += _all_of("-", kind, ident, was)
                continue
            if was is None:
                out += _all_of("+", kind, ident, now)
                continue
            old_grants = {g["zone"]: g["allow"] for g in was.get("grants", [])}
            new_grants = {g["zone"]: g["allow"] for g in now.get("grants", [])}
            for zone_id in sorted(set(old_grants) | set(new_grants)):
                had, has = old_grants.get(zone_id), new_grants.get(zone_id)
                if had is None:
                    out.append(f"+ grant {ident} {zone_id} {_shown(has)}")
                elif has is None:
                    out.append(f"- grant {ident} {zone_id} {_shown(had)}")
                elif had != has:
                    out.append(f"~ grant {ident} {zone_id} {_shown(had)} -> {_shown(has)}")
            out += [f"~ {key} {ident} {_shown(was.get(key))} -> {_shown(now[key])}"
                    for key in sorted(now) if key != "grants" and was.get(key) != now[key]]
    return [access.shown(line) for line in out]


def _all_of(sign: str, kind: str, ident: str, said: Mapping[str, Any]) -> list[str]:
    return [f"{sign} {kind} {ident}",
            *(f"{sign} grant {ident} {grant['zone']} {_shown(grant['allow'])}"
              for grant in sorted(said.get("grants", []), key=lambda grant: grant["zone"])),
            *(f"{sign} {key} {ident} {_shown(said[key])}" for key in sorted(said)
              if key not in ("grants", "kind", "name") and said[key] and said[key] != said.get("name"))]


def _since(lock: AccessTable | access.LockProblem, table: AccessTable) -> tuple[str, ...]:
    """What approving `table` over `lock` changes, as `access approve` prints
    it. Without a lock that can be read that is all the table holds, below the
    line that says so."""
    if isinstance(lock, AccessTable):
        return tuple(diff_lines(lock, table))
    why = "first approval" if lock.kind == "missing" else f"first approval (access.lock {lock.kind})"
    return (why, *diff_lines(AccessTable(), table))


@dataclasses.dataclass(frozen=True, repr=False)
class Reach:
    """Notes that become or stop being reachable: how many, and the first
    `NAMED` of them by path. And repos, all by name: `read` stands for Claude
    Code's file tools opening them, `write` for their editing them."""

    count: int
    paths: tuple[str, ...]
    repos: tuple[str, ...] = ()


Moves = Mapping[str, Mapping[str, Reach]]
"""By account, then by action."""


def _every_note(vault: Path) -> list[str]:
    """Every note an account's tools could open, by path: those in dot
    folders too, which `list_notes` lists. What lies behind a linked folder
    is there under its own path. A note in a `.git` or `.erudition` folder,
    at whatever depth, is left out though a tool that is given its path opens
    it."""
    found: list[str] = []
    for folder, below, names in os.walk(vault):
        below[:] = [d for d in below if d not in (".git", dailynote.WORKDIR) and not lint.is_junction(os.path.join(folder, d))]
        inside = Path(folder).relative_to(vault)
        found += [(inside / name).as_posix() for name in names if name.lower().endswith(".md")]
    return sorted(found)


def _files_under(vault: Path, entries: Sequence[str]) -> list[Path]:
    """Every file at or under `entries`, once each, whose link-resolved path is
    still under the same entry: a link out of the zone is left behind."""
    root = vault.resolve()
    found: dict[str, Path] = {}
    for entry in entries:
        path = vault / entry
        below = (folder / name for folder, _, names in access.walk(path) for name in names if not name.startswith(".git"))
        for candidate in [path] if os.path.isfile(path) else sorted(p for p in below if os.path.isfile(p)):
            try:
                real = candidate.resolve().relative_to(root).as_posix()
            except (OSError, ValueError):
                continue
            if path_under(real, entry):
                found.setdefault(same_path_key(candidate.relative_to(vault).as_posix()), candidate)
    return list(found.values())


_DIGITS_IN_A_ROW = re.compile(r"\+?[\d ().-]+")
_PHONE_BEGINS = re.compile(r"(?<![\w.])\+?\(?\d")
_PHONE_ENDS = re.compile(r"\d(?![\w.])")


def _phone_numbers(line: str) -> Iterator[str]:
    """What in `line` is written like a phone number. A row of digits and of
    signs that part them holds one at most, from the first digit that may
    begin it to the last that may end it. One pattern for it all would try
    each digit as the beginning, up to the row's end each time."""
    for row in _DIGITS_IN_A_ROW.finditer(line):
        begins = _PHONE_BEGINS.search(line, row.start(), row.end())
        ends = [end.start() for end in _PHONE_ENDS.finditer(line[row.start():row.end() + 1])]
        if begins and ends and row.start() + ends[-1] - begins.end() >= 5:
            yield line[begins.start():row.start() + ends[-1] + 1]


def _phone(match: str) -> bool:
    digits = sum(c.isdigit() for c in match)
    return digits >= 7 and any(c in " ().-" for c in match.strip("+"))


def _scan_text(label: str, text: str, checks: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        for kind, regex in checks:
            found: Iterable[str]
            if kind == "phone":
                found = filter(_phone, _phone_numbers(_DATE_RE.sub(lambda m: " " * len(m.group(0)), line)))
            else:
                found = (match.group(0) for match in regex.finditer(line))
            hits += [f"{label}:{number}: {kind}: {one.strip()}" for one in found]
    return hits


_NOT_SCANNED = ": not scanned: "
_RENDERS = 3


@dataclasses.dataclass(frozen=True, repr=False)
class Prescan:
    """What `prescan` found: a `path:line: kind: text` line per hit, and a
    `path: not scanned: why` line per file or folder it couldn't judge. Both
    as `access.shown` has them."""

    hits: list[str] = dataclasses.field(default_factory=list)
    unread: list[str] = dataclasses.field(default_factory=list)

    def hit(self, *lines: str) -> None:
        self.hits.extend(map(access.shown, lines))

    def unjudged(self, *lines: str) -> None:
        self.unread.extend(map(access.shown, lines))

    @property
    def lines(self) -> list[str]:
        return [*self.hits, *self.unread]

    def __str__(self) -> str:
        counts = [(self.hits, f"{len(self.hits)} hit(s)"), (self.unread, f"{len(self.unread)} file(s) not scanned")]
        return " and ".join(text for lines, text in counts if lines)

    def add_file(self, label: str, path: Path, checks: list[tuple[str, re.Pattern[str]]]) -> None:
        if _SECRET_NAME_RE.match(path.name):
            self.hit(f"{label}:0: secret file: {path.name}")
        try:
            data = path.read_bytes() if path.stat().st_size <= 1_000_000 else None
        except OSError as exc:
            self.unjudged(f"{label}{_NOT_SCANNED}{_unreadable(exc)}")
            return
        if data is None:
            self.unjudged(f"{label}{_NOT_SCANNED}larger than 1 MB")
        elif b"\x00" in data[:8192]:
            self.unjudged(f"{label}{_NOT_SCANNED}not text")
        else:
            self.hit(*_scan_text(label, data.decode("utf-8", errors="replace"), checks))


def _unreadable(exc: OSError) -> str:
    return f"can't be read ({exc.__class__.__name__})"


def _closed_on_the_way(vault: Path, to: str) -> OSError | None:
    """Why the first of the folders above `to` that can't be listed or
    entered can't be; None when they all can, or aren't there."""
    failed: list[OSError] = []
    for folder in reversed(PurePosixPath(to).parents):
        next(access.walk(vault / folder, failed.append), None)
        if failed:
            return failed[0]
    return None


def _not_scanned(vault: Path, failed: Iterable[OSError | None]) -> list[str]:
    """A line for each folder that hides something from the scan, but for one
    inside another of them."""
    why: dict[str, str] = {}
    for exc in filter(None, failed):
        folder = Path(exc.filename).relative_to(vault).as_posix()
        if not any(path_under(folder, known) for known in why):
            why[folder] = _unreadable(exc)
    return [f"{folder}{_NOT_SCANNED}{text}" for folder, text in why.items()]


def _words(kind: str, words: Sequence[str]) -> tuple[str, re.Pattern[str]]:
    return kind, re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, words)) + r")(?![\w-])", re.IGNORECASE)


def prescan(vault: Path, table: AccessTable, zone_id: str, deny_terms: Sequence[str] = ()) -> Prescan:
    """Every hit of personal content in what sharing `zone_id` would expose:
    its notes, and each repo it claims (tracked files, last 50 commit
    messages); and every file and folder it couldn't read. The zone's own notes,
    its repo names and the account IDs (`touched_by`, Log tags) are never
    personal terms."""
    zone = table.zones[zone_id]
    return _scanned(vault, table, zone, deny_terms, zone.notes, _files_under(vault, zone.notes), zone.repos)


def _scanned(vault: Path, table: AccessTable, zone: access.ZoneSpec, deny_terms: Sequence[str],
             entries: Sequence[str], files: Sequence[Path], repos: Sequence[str]) -> Prescan:
    """`prescan` of only those `files`, which are under `entries`, and `repos`
    of `zone`. A folder that can't be read counts when it may hold one of the
    files, or a note whose name they are searched for."""
    root = _projects_root(_interface(vault))
    repo_names = {name.casefold() for name in zone.repos}

    def shared(path: str | Path) -> bool:
        return any(path_under(Path(path).relative_to(vault).as_posix(), entry) for entry in zone.notes)

    failed = [_closed_on_the_way(vault, entry) for entry in entries]
    for entry in entries:
        for _ in access.walk(vault / entry, failed.append):
            pass
    unnamed: list[OSError] = []
    shared_notes = [note for note in access.personal_notes(vault, root, unnamed.append) if not shared(note)]
    failed += [_closed_on_the_way(vault, root), *(exc for exc in unnamed if not shared(exc.filename))]
    visible = repo_names | {account.casefold() for account in table.accounts}
    personal = access.note_terms(shared_notes, keep=lambda term: term.casefold() not in visible)
    checks = [_words("deny term", deny_terms)] if deny_terms else []
    checks += [("email", re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
               ("phone", _DIGITS_IN_A_ROW)]
    if personal:
        checks.append(_words("personal note", sorted(personal, key=len, reverse=True)))
    found = Prescan()
    found.unjudged(*_not_scanned(vault, failed))
    for path in files:
        found.add_file(path.relative_to(vault).as_posix(), path, checks)
    projects_root = table.projects_root(host_key())
    for name in repos:
        repo = projects_root / name if projects_root else None
        if repo is None or not repo.is_dir():
            found.hit(f"{name}:0: repo: not found under projects_root; not scanned")
            continue
        tracked = git_output(repo, "ls-files", "-z")
        if tracked is None:
            found.hit(f"{name}:0: repo: not a git repository; not scanned")
            continue
        for rel in sorted(filter(None, tracked.split("\0"))):
            found.add_file(f"{name}/{rel}", repo / rel, checks)
        log = git_output(repo, "log", "-50", "--format=%h%x00%B%x1e") or ""
        for record in filter(None, (r.strip("\n") for r in log.split("\x1e"))):
            sha, _, message = record.partition("\0")
            found.hit(*_scan_text(f"{name}@{sha}", message, checks))
    return found


def _prescan_target(vault: Path, table: AccessTable, zone_id: str, target: str) -> Prescan:
    """What `prescan` finds in personal file `target` alone, judged as if it
    had joined `zone_id`: the zone's own notes are no personal terms there."""
    zone = table.zones[zone_id]
    widened = dataclasses.replace(zone, notes=(*zone.notes, target), repos=())
    probe = dataclasses.replace(table, zones={**table.zones, zone_id: widened})
    deny_terms = Vault(vault).manifest.automation.deny_terms
    return _scanned(vault, probe, widened, deny_terms, [target], _files_under(vault, [target]), ())


Kind = Literal["approve", "grant", "revoke", "grants", "suggest"]


class _Repo(NamedTuple):
    """The zone of a repo, as the approved table has it and as the plan
    would; None where no deny rule closes it. No `folder`: only a zone names
    it, on this machine it isn't."""

    folder: Path | None
    before: str | None
    after: str | None


class _Judged:
    """The zones of the `repos` right in the projects folder `root`."""

    def __init__(self, table: AccessTable, vault: Path, root: Path | None, repos: denyrules.Survey) -> None:
        self.root = root
        self.zones = {same_path_key(name): zone for name, zone in denyrules.repo_zones(table, vault, repos).items()}

    def zone(self, folder: Path) -> str | None:
        top = access._top_folder(folder, self.root) if self.root else None
        return self.zones.get(same_path_key(top)) if top else None


@dataclasses.dataclass(frozen=True, repr=False)
class Plan:
    """One change of access, not written yet. `text` is the manifest it would
    leave and `table` what that declares; `lock` the approved table `before`
    stands for, or why there is none; `waiting` what the manifest held
    unapproved before this change, in the words of `lines`; `allow` the
    actions granted or revoked, where it is one grant; `rewrites` whether the
    manifest is written at all. `vault` is absolute. `linking` are the zones whose notes are searched for links (None:
    those the plan widens), `links` what that search found."""

    kind: Kind
    vault: Path
    before: Digests
    text: str
    table: AccessTable
    lock: AccessTable | access.LockProblem
    waiting: tuple[str, ...]
    rewrites: bool = False
    allow: tuple[str, ...] = ()
    linking: tuple[str, ...] | None = None
    links: suggest.Scan | None = None

    @functools.cached_property
    def lines(self) -> tuple[str, ...]:
        """What approving the plan changes, waiting changes included; none
        when it is approved already."""
        return _since(self.lock, self.table)

    @functools.cached_property
    def closed_by_map(self) -> tuple[str, ...]:
        """A line for each repo of this machine that the deny rules close to
        every account but the personal one for one reason alone: the manifest
        maps it to a project whose note can't be found."""
        try:
            found = denyrules.closed_by_map(self.table, self.vault, host_key())
        except (OSError, ValueError, RuntimeError):
            return ()
        return tuple(access.shown(
            f'{repo} is closed to every other account: [automation.projects] maps it to "{project}", '
            "whose project note can't be found, and no zone claims it.") for repo, project in found.items())

    @functools.cached_property
    def opens(self) -> tuple[str, ...]:
        """A line for each repo that the approval leaves without a rule and
        so open to accounts that no grant names: the diff shows only the zone
        that goes, or the other projects folder."""
        root = self.table.projects_root(host_key())
        lines = []
        for repo in self._repos.values():
            if repo.folder is None or repo.after is not None:
                continue
            accounts = [account for account in sorted(set(self.table.accounts) - {PERSONAL})
                        if (False, True) in (self._opened(account, repo, action) for action in ("read", "write"))]
            if accounts:
                why = "no zone claims it" + ("" if repo.before == PERSONAL else " any more")
                if root is None or access._top_folder(repo.folder, root) is None:
                    why = "it isn't in the projects folder any more"
                    if root is not None and access.same_folder(repo.folder, root):
                        why = "it is the projects folder now, and only what each repo in it is counts"
                lines.append(access.shown(f"{repo.folder} opens to {', '.join(accounts)}: {why}."))
        return tuple(sorted(lines))

    @property
    def gains(self) -> Moves:
        """The notes and repos each account can newly reach once the plan is
        approved. The personal account reaches them all and is never in it. A
        repo that nobody claims is open to every account, before and after."""
        return self._moved[0]

    @property
    def losses(self) -> Moves:
        return self._moved[1]

    @functools.cached_property
    def hits(self) -> Prescan:
        """What the content scan finds in the files an account can newly read,
        in whatever kind of zone, and in the repos of a zone it newly reads."""
        deny_terms = Vault(self.vault).manifest.automation.deny_terms
        found = Prescan()
        widened = suggest.source_zones(self._approved, self.table)
        for zone in self.table.zones.values():
            files = [f for f in _files_under(self.vault, zone.notes) if self._newly_read(f)]
            repos = [name for name in zone.repos if self._newly_read_repo(zone, name)]
            if files or repos or (zone.id in widened and suggest.readers(self.table, zone.id)):
                scanned = _scanned(self.vault, self.table, zone, deny_terms, zone.notes, files, repos)
                found.hits.extend(scanned.hits)
                found.unread.extend(line for line in scanned.unread if line not in found.unread)
        return found

    @functools.cached_property
    def offers(self) -> suggest.Findings:
        """The files the granted notes link to and their readers can't read:
        `offers()` are those `with_offers` takes, `reports` those that are
        only named, `kinds()` gives each file's kind."""
        return suggest.classify(self.vault, self.table, self._links)

    def hits_in(self, offer: suggest.PersonalOffer) -> Prescan:
        """What the content scan finds in an offered personal file, before it
        is taken."""
        return _prescan_target(self.vault, self.table, offer.source_zone, offer.target)

    def _once_written(self, after: Digests) -> Plan:
        """The same plan with its manifest written, which leaves the approval."""
        return dataclasses.replace(self, before=after, rewrites=False, waiting=self.lines)

    @property
    def _approved(self) -> AccessTable | None:
        return self.lock if isinstance(self.lock, AccessTable) else None

    @functools.cached_property
    def _links(self) -> suggest.Scan:
        if self.links is not None:
            return self.links
        zones = suggest.source_zones(self._approved, self.table) if self.linking is None else self.linking
        return suggest.scan(self.vault, self.table, zones)

    @functools.cached_property
    def _judged_anew(self) -> list[str]:
        """The accounts whose rights the plan could change."""
        old, new = self._approved or AccessTable(), self.table
        return [account for account in sorted({*old.accounts, *new.accounts} - {PERSONAL})
                if old.zones != new.zones or old.accounts.get(account) != new.accounts.get(account)]

    @functools.cached_property
    def _moved(self) -> tuple[Moves, Moves]:
        gains: dict[str, dict[str, Reach]] = {}
        losses: dict[str, dict[str, Reach]] = {}
        old = self._approved or AccessTable()
        notes = _every_note(self.vault) if self._judged_anew else []
        for account in sorted({*old.accounts, *self.table.accounts} - {PERSONAL}):
            for action in ACTIONS:
                moved = [(note, *self._before_and_after(account, note, action))
                         for note in notes if account in self._judged_anew]
                turned = [(name, *self._opened(account, repo, action)) for name, repo in sorted(self._repos.items()) if action != "log"]
                for found, side in ((gains, (False, True)), (losses, (True, False))):
                    these, repos = ([name for name, had, has in names if (had, has) == side] for names in (moved, turned))
                    if these or repos:
                        found.setdefault(account, {})[action] = Reach(len(these), tuple(these[:NAMED]), tuple(repos))
        return gains, losses

    @functools.cached_property
    def _repos(self) -> dict[str, _Repo]:
        """What the plan changes of repos: of this machine's by name, of those
        that only the projects folder of before holds by path, and of those
        that only a zone names. A repo is judged as the deny rules do, by the
        folder right in the projects folder that holds it: a folder that
        widens or narrows closes or opens what it had, or has now, in it."""
        if not self.lines:
            return {}
        old, host = self._approved or AccessTable(), host_key()
        was, now = denyrules.judged_root(self.vault, old, host), self.table.projects_root(host)
        if was and now and access.same_folder(was, now) or now is None and old.projects_root(host) is None:
            was = now
        here = _surveyed(now) or []
        there = here if was == now else _surveyed(was) or []
        before, after = _Judged(old, self.vault, was, there), _Judged(self.table, self.vault, now, here)
        left = [] if was == now else there
        repos = {name: _Repo(folder, before.zone(folder), after.zone(folder))
                 for name, folder in [*((folder.name, folder) for folder, _ in here), *((str(folder), folder) for folder, _ in left)]}
        known = {same_path_key(folder.name) for folder, _ in here}
        for name in sorted({name for table in (old, self.table) for zone in table.zones.values() for name in zone.repos
                            if same_path_key(name) not in known}):
            repos[name] = _Repo(None, _zone_naming(old, name), _zone_naming(self.table, name))
        return repos

    def _opened(self, account: str, repo: _Repo, action: access.Action) -> tuple[bool, bool]:
        """Whether the deny rules leave a repo open to `account`, before and
        after. One that is new gains what a zone opens to it, and one that
        goes loses that: what nobody claims stands open to both."""
        old = self._approved or AccessTable()
        return (_opens(old.accounts[account], repo.before, action) if account in old.accounts else repo.after is None,
                _opens(self.table.accounts[account], repo.after, action) if account in self.table.accounts else repo.before is None)

    def _before_and_after(self, account: str, rel: str, action: access.Action) -> tuple[bool, bool]:
        old = self._approved or AccessTable()
        return (access.decide(old, account, rel, action, self.vault).allowed,
                access.decide(self.table, account, rel, action, self.vault).allowed)

    def _newly_read(self, path: Path) -> bool:
        rel = path.relative_to(self.vault).as_posix()
        return any(self._before_and_after(account, rel, "read") == (False, True) for account in self._judged_anew)

    def _newly_read_repo(self, zone: access.ZoneSpec, name: str) -> bool:
        old = self._approved or AccessTable()
        had = {reader for was in old.zones.values() if name in was.repos for reader in suggest.readers(old, was.id)}
        return bool(set(suggest.readers(self.table, zone.id)) - had)


def _zone_naming(table: AccessTable, repo: str) -> str | None:
    """The zone that names a repo this machine doesn't have; the personal one
    when there is none."""
    return next((zone.id for zone in table.zones.values() if repo in zone.repos), PERSONAL)


def _opens(account: access.AccountSpec, zone: str | None, action: access.Action) -> bool:
    if zone is None or zone == PERSONAL:
        return zone is None
    return account.allows(zone, "read") and account.allows(zone, action)


def _planned(kind: Kind, vault: Path, read: ManifestText, text: str, table: AccessTable, *, rewrites: bool = False,
             allow: Sequence[str] = (), linking: tuple[str, ...] | None = None) -> Plan:
    digest, lock = _lock(vault)
    try:
        waiting = _since(lock, table_of(read.text))
    except (ManifestError, tomllib.TOMLDecodeError):
        waiting = _since(lock, table)
    return Plan(kind, vault.absolute(), Digests(read.digest, digest), text, table, lock, waiting, rewrites, tuple(allow), linking)


def plan_approve(vault: Path) -> Plan:
    """Approve the manifest's access table as it stands."""
    _require_personal(vault, "approve access")
    read = _manifest_text(vault)
    try:
        _ = Vault(vault).manifest.access
        table = table_of(read.text)
    except (ManifestError, tomllib.TOMLDecodeError) as exc:
        raise AccessCliError(f"Nothing approved: {exc}") from exc
    return _planned("approve", vault, read, read.text, table)


def plan_grant(vault: Path, account: str, zone: str, allow: str | Sequence[str]) -> Plan:
    """Add the actions `allow` (`"read,log"` or a list) to `account`'s grant
    on `zone`."""
    _require_personal(vault, "change access")
    read, data = _live(vault)
    _account_raw(read.text, data, account)
    _require_zone(data, zone)
    wanted = _actions(allow)
    text = _with_grant(read.text, data, account, zone, wanted)
    return _planned("grant", vault, read, text, _checked_table(text), rewrites=True, allow=wanted,
                    linking=(zone,) if "read" in wanted else ())


def plan_revoke(vault: Path, account: str, zone: str, allow: str | Sequence[str] | None = None) -> Plan:
    """Take the actions `allow` from `account`'s grant on `zone`, or the whole
    grant when none are given. Without a grant there nothing is planned: the
    refusal says so, with exit code 0."""
    _require_personal(vault, "change access")
    read, data = _live(vault)
    _, current = _grant(read.text, data, account, zone)
    if current is None:
        raise AccessCliError(f"{account} has no grant on {zone}; nothing changed.", 0)
    dropped = list(current.get("allow", [])) if allow is None or allow == "" else _actions(allow)
    text = _with_exactly(read.text, data, account, zone, [a for a in current.get("allow", []) if a not in dropped])
    return _planned("revoke", vault, read, text, _checked_table(text), rewrites=True, allow=dropped, linking=())


def plan_grants(vault: Path, wanted: Mapping[tuple[str, str], str | Sequence[str]]) -> Plan:
    """Set each grant `wanted` names, by account and zone, to exactly the
    actions given (as `plan_grant` takes them; none takes the grant away).
    Every other grant stays, and one that can't be set refuses them all.
    `offers` are those of the zones an account newly reads by it."""
    _require_personal(vault, "change access")
    read, declared = _live(vault)
    text, data = read.text, declared
    newly_read: set[str] = set()
    for (account, zone), allow in wanted.items():
        _, current = _grant(text, data, account, zone)
        _require_zone(data, zone)
        exactly = _actions(allow) if allow else []
        held = current.get("allow", []) if current else []
        if set(held) == set(exactly):
            continue
        if "read" in exactly and "read" not in held:
            newly_read.add(zone)
        text = _with_exactly(text, data, account, zone, exactly)
        data = tomllib.loads(text)
    return _planned("grants", vault, read, text, _checked_table(text), linking=tuple(sorted(newly_read)),
                    rewrites=text != read.text or "access" not in declared)


def _require_zone(data: dict, zone: str) -> None:
    if zone not in (data.get("zones") or {}):
        raise AccessCliError(f"Unknown zone {zone!r}; add it with `erudition zone add`.")


def plan_suggest(vault: Path, zone: str) -> Plan:
    """Nothing but the offers of shared zone `zone`, whatever the last
    approval held."""
    _require_personal(vault, "change access")
    read, declared = _live(vault)
    table = _checked_table(read.text)
    if zone not in table.zones or table.zones[zone].kind != "shared":
        known = ", ".join(sorted(z for z, spec in table.zones.items() if spec.kind == "shared")) or "none"
        raise AccessCliError(f"{zone!r} is not a shared zone; suggestions are for shared zones: {known}", 2)
    return _planned("suggest", vault, read, read.text, table, linking=(zone,), rewrites="access" not in declared)


def with_offers(plan: Plan, chosen: Iterable[suggest.Offer]) -> Plan:
    """`plan` with the `chosen` ones of `plan.offers.offers()` taken, in the
    order the plan lists them and as it shows them: none reaches a reader it
    didn't name, and a file that has just joined one zone joins no second one.
    Raises `NotOneTable` for one that can't be written, and refuses one the
    plan doesn't offer. A zone offer opens the whole zone, while `hits_in`
    looks at personal files only: show the new plan, with its `gains` and
    `hits`, before it is applied."""
    _require_personal(plan.vault, "change access")
    wanted, offered = set(chosen), plan.offers.offers()
    if not wanted <= set(offered):
        raise AccessCliError("A chosen file isn't one this plan offers; look again.")
    text = plan.text
    joined: list[str] = []
    for offer in (offer for offer in offered if offer in wanted):
        if isinstance(offer, suggest.PersonalOffer):
            if any(path_under(offer.target, target) for target in joined):
                continue
            joined.append(offer.target)
        try:
            text = _accepted_text(text, offer)
        except AccessCliError as exc:
            raise NotOneTable(str(exc)) from exc
    if text == plan.text:
        return plan
    return dataclasses.replace(plan, text=text, table=_checked_table(text), rewrites=True, links=plan._links)


@dataclasses.dataclass(frozen=True, repr=False)
class Outcome:
    """What `apply` did. `lines` is what `access approve` prints; `after` the
    digests the two files have now (the lock's is None too when it can't be
    read back); `failed` a line for everything that wasn't done once the lock
    was written, which stays written: who shows `lines` shows these too."""

    lines: tuple[str, ...]
    after: Digests
    failed: tuple[str, ...] = ()


def apply(plan: Plan, approve: bool, now: dt.datetime | None = None) -> Outcome:
    """Write `plan`: its manifest, and with `approve` the lock, then the deny
    rules and CLAUDE.md files that follow from it. Raises `Changed`, with
    nothing written, when the manifest or the lock isn't the one the plan was
    made from. Any other error comes before the lock is written, and leaves
    at most the change in the manifest, waiting for its approval; nothing is
    raised once it is written. What the plan denies anew is denied right
    before the lock is written, what it allows anew opens after it: a lock
    that never comes leaves rules the next hook takes back. An account whose
    rules couldn't be written before the lock is tried again after it, and
    named on stderr when the approval is ended in between. `now`: the time the
    lock records."""
    vault, after = plan.vault, plan.before
    _require_personal(vault, "approve access" if approve else "change access")
    if access.canonical(_checked_table(plan.text)) != access.canonical(plan.table):
        raise AccessCliError("The plan's table isn't the one its manifest declares; look again.")
    writes = plan.rewrites or (approve and bool(plan.lines))
    repos = _surveyed(plan.table.projects_root(host_key())) if approve and plan.lines else None
    ahead = denyrules.Rewritten([], {})
    try:
        with logline.vault_lock(vault) if writes else contextlib.nullcontext():
            _refuse_unless(vault, plan.before)
            if not plan.rewrites and _manifest_text(vault).text != plan.text:
                raise AccessCliError("The plan's text isn't the manifest's; look again.")
            if plan.rewrites:
                after = dataclasses.replace(after, manifest=write_manifest(vault, plan.text, after.manifest))
            if approve and plan.lines:
                ahead = denyrules.deny_ahead(vault, plan.table, host_key(), repos, plan._approved)
                try:
                    access.write_lock(vault, plan.table, None, now)
                except access.AccessRefused as exc:
                    raise AccessCliError(f"Refused: {exc} ({exc.detail})") from exc
                after = dataclasses.replace(after, lock=_read_back(vault))
        return _followed_through(plan, after, repos, ahead) if approve else Outcome((), after)
    except BaseException:
        if ahead.skipped and denyrules.approved_now(vault) == plan.table:
            denyrules.named_on_stderr(ahead)
        raise


def _surveyed(root: Path | None) -> denyrules.Survey | None:
    """The repos, looked through while the vault's lock is free. None when
    they can't be: `denyrules` tries again and says why."""
    try:
        return denyrules.survey(root)
    except (OSError, ValueError, RuntimeError):
        return None


def _read_back(vault: Path) -> str | None:
    try:
        return _lock(vault)[0]
    except Unreadable:
        return None


def _followed_through(plan: Plan, after: Digests, repos: denyrules.Survey | None, ahead: denyrules.Rewritten) -> Outcome:
    """The deny rules and CLAUDE.md files of the table that is approved now,
    after what was denied `ahead`. The vault's lock is free meanwhile: with
    many repos the rules take seconds, and every hook's Log line needs it."""
    vault = plan.vault
    table = plan.lock if not plan.lines and isinstance(plan.lock, AccessTable) else plan.table
    sha = denyrules.lock_sha(table)
    claude_mds: list[str] = []
    failed: list[str] = []
    stopped: list[str] = []
    denied, skipped = ahead
    try:
        (changes, skipped), approved = denyrules.follow_the_lock(vault, table, host_key(), repos, plan._approved)
        denied = denied + changes
        if approved is None:
            failed.append(f"{access.LOCK_PATH} {'was written and ' if plan.lines else ''}can't be read back; "
                          "the CLAUDE.md files that follow from it weren't refreshed.")
        else:
            claude_mds, not_rendered = _refresh_claude_mds(vault, approved, skipped)
            failed += not_rendered
    except Exception as exc:  # noqa: BLE001
        stopped = [f"The deny rules and CLAUDE.md files weren't all updated: {type(exc).__name__}: {exc}"]
    failed = [*(f"Deny rules: {account} not updated: {why}" for account, why in skipped.items()), *failed]
    rules = [f"Deny rules: {len(denied)} change(s)."] if denied else []
    if plan.lines:
        lines = [f"Approved: wrote {access.LOCK_PATH} (sha256 {sha[:12]}).", *rules, *claude_mds,
                 "Other machines pick it up on their next git pull."]
    else:
        lines = [" ".join(["The live access table is already approved; nothing changed.", *rules]), *claude_mds]
    return Outcome(tuple(map(access.shown, lines)), after, tuple(map(access.shown, (*failed, *stopped))))


def _refresh_claude_mds(vault: Path, table: AccessTable, named: Mapping[str, str]) -> tuple[list[str], list[str]]:
    """Re-render the CLAUDE.md of each non-personal account in `table`, the
    approved one, whose config folder is on this host. One line per file that
    isn't what it was (another approval may have written it), template missing
    or write failed, nothing for an unchanged account; and those of the lines
    that tell of a failure. A config folder that can't be reached is told of
    unless its account is `named` for that very reason already."""
    manifest = denyrules.live_manifest(vault, table.accounts)
    said: list[str] = []
    failed: list[str] = []
    for account_id in sorted(set(table.accounts) - {PERSONAL}):
        problem = ""
        try:
            folder, template = denyrules.config_folder(table, account_id, host_key()), table.accounts[account_id].claude_md
            if folder is None or not template:
                continue
            path = folder / "CLAUDE.md"
            was = _text_before(path)
            text = denyrules.when_free(
                functools.partial(_refresh_claude_md, vault, manifest, account_id, path, vault / template), folder)
            if text is None:
                problem = f"CLAUDE.md: {account_id} has no template at {template}"
            elif text != was:
                said.append(f"CLAUDE.md: re-rendered for {account_id}")
        except denyrules.DenyRulesError as exc:
            problem = "" if named.get(account_id) == str(exc) else f"CLAUDE.md: {account_id} not re-rendered: {exc}"
        except (OSError, UnicodeError) as exc:
            problem = f"CLAUDE.md: {account_id} not re-rendered: {type(exc).__name__}: {exc}"
        if problem:
            failed.append(problem)
            said.append(problem)
    return said, failed


def _text_before(path: Path) -> str | None:
    """The CLAUDE.md as it is: "" when there is none, None when it can't be
    read, which its render replaces all the same."""
    try:
        return denyrules.when_free(lambda: path.read_text(encoding="utf-8"), path.parent)
    except FileNotFoundError:
        return ""
    except PermissionError:
        return None


def _refresh_claude_md(vault: Path, manifest: Manifest, account_id: str, path: Path, template: Path) -> str | None:
    """The text of the account's CLAUDE.md at `path`, brought up to date; None
    when its `template` isn't there. `bootstrap` reads the lock anew in each
    step and has the same answer for "nothing to do" and "can't be read", and
    another approval may land between its render and its write. So up to date
    is only a file that equals its render, and anything else raises
    PermissionError."""
    for _ in range(_RENDERS):
        bootstrap.refresh_scope_claude_md(vault, manifest, account_id)
        rendered = bootstrap.render_scope_claude_md(vault, manifest, account_id)
        if rendered is not None and bootstrap._read(path) == rendered:
            return rendered
    try:
        template.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    raise PermissionError(f"it or {access.LOCK_PATH} changed or couldn't be read meanwhile")
