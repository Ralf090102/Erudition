"""One account's context settings, read from and written to that account's
own `settings.json` (v16 D10–D13, A1).

A server is off when the account's `permissions.deny` holds the bare entry
`mcp__<server>` (`<server>` as `/context`'s Server column prints it); a skill
is off or name-only through `skillOverrides[<skill>]` (the Skill column as
printed), and on when it has no entry. There is no third server state.

`account(vault, name)` resolves the account's config folder from the
approved lock and what its sessions require from the manifest, never from a
path the caller passes. `state`, `set_server`, `set_skill` and `undo` take
that `Account`. A change rewrites the file in one rename after checking it
is still what was read (three tries, then `Refused("changed elsewhere")`);
threads of one process take one lock per settings file around that, but a
write by another process landing between that last check and the rename
is lost, which only a lock shared with every writer (Claude Code included)
could prevent. Every key and entry the change doesn't own keeps its value
and order. Each change is recorded as its own file under the vault's
`.erudition/sessions/changes/<account>/`, saved `pending` before the
settings rename and confirmed after it; `undo` puts its `before` back only
while the setting still equals its `after`. A record's name starts with its
thread's `thread_key`, so one thread's records are found without opening
the rest (`thread_records`; one named before v17 is opened until it is
renamed). Each record written also drops the records
undone more than `UNDONE_KEPT_DAYS` ago and those made more than
`SUPERSEDED_KEPT_DAYS` ago that a newer change took over from, and renames a
record named before v17 to carry its thread's key. The newer one says what
the dropped ones had set (`Change.under`), so dropping them changes no
item's state, nor what Undo gives back.

Refusals raise `Refused`: a required item (`bootstrap`'s MCP server, a
server a `bootstrap` hook needs, a linked vault skill), a deny entry or
`skillOverrides` key the vault's settings fragment or `denyrules` writes, a
deny entry this module didn't record adding, a settings file that isn't a
JSON object (comments and trailing commas included) or is a symlink.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from erudition import access, bootstrap, dailynote, denyrules
from erudition.manifest import ManifestError, host_key
from erudition.vault import Vault

SERVER_STATES = ("on", "off")
SKILL_STATES = ("on", "off", "name-only")
TRIES = 3
CHANGES = Path(dailynote.WORKDIR) / "sessions" / "changes"
UNDONE_KEPT_DAYS = 30
SUPERSEDED_KEPT_DAYS = 90

Kind = Literal["server", "skill"]

_SERVER_KEY = re.compile(r"[A-Za-z0-9_.-]+")
_STAMP = "%Y%m%dT%H%M%S%fZ"
_NOW = "%Y-%m-%dT%H:%M:%S.%fZ"
_RECORD_NAME = re.compile(r"(?:(?P<key>[0-9a-f]{16})-)?(?P<stamp>\d{8}T\d{12}Z)-[0-9a-f]{8}")
_HOOK_SERVER = re.compile(r"^mcp__([\w-]+)__")


SETUP_UNREADABLE = "can't read this account's setup"


class Refused(Exception):
    """A change or undo that wasn't made. `reason` is one line for the page,
    without paths; `detail` is what was found, for logs."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason)
        self.reason, self.detail = reason, detail


@dataclass(frozen=True)
class Protected:
    """What the account's sessions require (v16 D12, fact 5), derived from
    the manifest, the approved lock and the vault's fragment on each call."""

    servers: frozenset[str]
    skills: frozenset[str]
    deny: frozenset[str]
    skill_keys: frozenset[str]


@dataclass(frozen=True)
class Account:
    """An account as this module changes it: its name, the vault holding its
    change records, its config folder on this host, and what is protected."""

    vault: Path
    name: str
    config_dir: Path
    protected: Protected

    @property
    def settings(self) -> Path:
        return self.config_dir / "settings.json"

    @property
    def changes(self) -> Path:
        return self.vault / CHANGES / self.name


@dataclass(frozen=True)
class Change:
    """One change made here, as its record file holds it. `id` is the
    record's file name without `.json`; `undone` is when it was undone;
    `pending` marks a record saved before its settings write, which counts
    only while the settings hold its `after`. `under` is what `before` stood
    on when earlier changes here had set it: the states that undoing them one
    by one gives back, up to the first that nobody set here or that is `on`.
    Empty when the person set `before` by hand; None when `before` is `on`,
    and in a record from before v21."""

    id: str
    at: str
    account: str
    item: str
    kind: Kind
    before: str
    after: str
    thread: str | None = None
    undone: str | None = None
    pending: bool = False
    under: list[str] | None = None


def account(vault: Path, name: str) -> Account:
    """Account `name` of the vault's approved lock, its config folder on this
    host (`access.account_config_dir`; the personal account's is `~/.claude`
    when the vault has no lock) and what its sessions require. Refused for an
    unknown account, a missing config folder or a manifest that can't be read
    (nothing can be told apart as required then)."""
    vault = Path(vault)
    lock = access.load_lock(vault)
    if isinstance(lock, access.AccessTable):
        if name not in lock.accounts:
            raise Refused(f"unknown account {name!r}")
        folder = access.account_config_dir(lock, name, host_key())
    elif name == access.PERSONAL:
        folder = access.personal_config_dir()
    else:
        raise Refused(SETUP_UNREADABLE, f"{access.LOCK_PATH} is {lock.kind}")
    if folder is None or not folder.is_dir():
        raise Refused("this account has no config folder on this machine", str(folder))
    try:
        manifest = Vault(vault).manifest
    except ManifestError as exc:
        raise Refused(SETUP_UNREADABLE, str(exc)) from exc
    return Account(vault, name, folder, _protected(vault, manifest, name))


def _protected(vault: Path, manifest, name: str) -> Protected:
    servers = {manifest.bootstrap.mcp_name}
    for _event, matcher, _hook in bootstrap.SCOPE_HOOKS:
        found = _HOOK_SERVER.match(matcher or "")
        if found:
            servers.add(found.group(1))
    rel = manifest.bootstrap.skills_dir
    if name == access.PERSONAL:
        source = vault / rel if rel else None
        skills = {p.name for p in source.iterdir() if p.is_dir()} if source and source.is_dir() else set()
        fragment_rel = manifest.bootstrap.settings_fragment
        deny_owned: set[str] = set()
    else:
        scope = bootstrap.approved_scope(vault, manifest, name)
        if isinstance(scope, str):
            raise Refused(SETUP_UNREADABLE, scope)
        skills = set(scope.skills)
        fragment_rel = bootstrap.scope_fragment_rel(manifest)
        record = dailynote.read_json(denyrules.record_path(vault, name))
        deny_owned = {r for key in ("owned", "wanted") for r in record.get(key) or [] if isinstance(r, str)}
    fragment = _fragment(vault, fragment_rel, manifest)
    perms = fragment.get("permissions")
    perms = perms if isinstance(perms, dict) else {}
    deny = {r for r in perms.get("deny") or [] if isinstance(r, str)} | deny_owned
    overrides = fragment.get("skillOverrides")
    return Protected(frozenset(servers), frozenset(skills), frozenset(deny),
                     frozenset(overrides) if isinstance(overrides, dict) else frozenset())


def _fragment(vault: Path, rel: str | None, manifest) -> dict:
    if not rel or not (vault / rel).is_file():
        return {}
    try:
        fragment = bootstrap.filled_fragment(Path.home(), vault, rel, manifest.current_host()[1] or {})
    except bootstrap.SettingsError as exc:
        raise Refused(SETUP_UNREADABLE, exc.reason) from exc
    return fragment if isinstance(fragment, dict) else {}


def state(acct: Account) -> dict:
    """What the account's `settings.json` says now: `servers` (each bare deny
    entry `off`, and each server changed here and since turned back on
    `on`), `skills` (each `skillOverrides` entry by its value, and each
    skill changed here and now without one `on`), `changed` (the changes
    made here still in effect, newest first, as dicts) and `protected`
    (`servers`, `skills`: what the account's sessions require; `set_off`:
    the servers and skills the vault's setup writes off or name-only, which
    can't be changed here either). Hand edits show too."""
    settings = _load(acct.settings)[1]
    records = _records(acct, settings)
    servers = {key: "off" for key in _denied_servers(settings)}
    skills = {key: str(value) for key, value in _overrides(settings).items()}
    for change in records:
        (servers if change.kind == "server" else skills).setdefault(change.item, "on")
    latest: dict[tuple[str, str], Change] = {}
    for change in records:
        if not change.undone:
            latest.setdefault((change.kind, change.item), change)
    changed = [_shown(c) for c in latest.values() if _current(settings, c.kind, c.item) == c.after]
    return {
        "servers": servers, "skills": skills, "changed": changed,
        "protected": {"servers": sorted(acct.protected.servers), "skills": sorted(acct.protected.skills),
                      "set_off": {"servers": sorted(_servers(acct.protected.deny)),
                                  "skills": sorted(acct.protected.skill_keys)}},
    }


def switchable_server(key: str) -> bool:
    """Whether a deny entry can name server `key` alone: `mcp__a__b` reads
    as tool `b` of server `a`, so a name holding `__` has none."""
    return bool(_SERVER_KEY.fullmatch(key)) and "__" not in key


def set_server(acct: Account, key: str, to: str, thread: str | None = None) -> Change | None:
    """Turn server `key` (the Server column) `on` or `off` for the account.
    Returns the recorded change, or None when it already was so (nothing
    written, nothing recorded). `on` removes the deny entry only when a
    change here added it."""
    if to not in SERVER_STATES:
        raise Refused("a server is on or off")
    if not switchable_server(key):
        raise Refused(f"{key!r} isn't a server name")
    if to == "off" and key in acct.protected.servers:
        raise Refused(f"{key} is required by this account's setup")
    entry = f"mcp__{key}"
    if entry in acct.protected.deny:
        raise Refused(f"{entry} is written by bootstrap")

    def change(settings: dict) -> dict:
        if to == "on" and key in _denied_servers(settings) and not _added_here(acct, key, settings):
            raise Refused(f"{entry} wasn't added here; remove it where it was written")
        return _with_deny(settings, entry, to == "off")

    return _change(acct, "server", key, to, change, thread)


def set_skill(acct: Account, key: str, to: str, thread: str | None = None) -> Change | None:
    """Set skill `key` (the Skill column as printed, e.g.
    `anthropic-skills:deep-research`) `on`, `off` or `name-only` for the
    account. Returns the recorded change, or None when it already was so."""
    if to not in SKILL_STATES:
        raise Refused("a skill is on, off or name-only")
    if not key or not key.isprintable() or key != key.strip():
        raise Refused(f"{key!r} isn't a skill name")
    if to != "on" and key in acct.protected.skills:
        raise Refused(f"{key} is required by this account's setup")
    if key in acct.protected.skill_keys:
        raise Refused(f"skillOverrides {key} is written by bootstrap")
    return _change(acct, "skill", key, to, lambda settings: _with_skill(settings, key, to), thread)


def undo(acct: Account, change_id: str) -> None:
    """Put change `change_id`'s `before` back, only while the setting still
    equals its `after`; else `Refused("changed since")`. The record stays,
    marked `undone`. When `before` was set here and the record that did it
    was dropped as superseded, a new one takes its place, of no thread, so
    the setting still counts as changed here; a setting made by hand gets
    none. Looked at again at the end: another process may have dropped that
    record since."""
    path = _record_path(acct, change_id)
    if path is None:
        raise Refused("no such change")
    change = _record(path)
    if change is None or change.account != acct.name:
        raise Refused("no such change")
    if change.undone:
        raise Refused("already undone")
    if change.kind == "server":
        entry = f"mcp__{change.item}"
        if entry in acct.protected.deny:
            raise Refused(f"{entry} is written by bootstrap")

        def apply(settings: dict) -> dict:
            return _with_deny(settings, entry, change.before == "off")
    else:
        if change.item in acct.protected.skill_keys:
            raise Refused(f"skillOverrides {change.item} is written by bootstrap")

        def apply(settings: dict) -> dict:
            return _with_skill(settings, change.item, change.before)

    required = acct.protected.servers if change.kind == "server" else acct.protected.skills
    if change.before != "on" and change.item in required:
        raise Refused(f"{change.item} is required by this account's setup")

    def guarded(settings: dict) -> dict:
        if _current(settings, change.kind, change.item) != change.after:
            raise Refused("changed since")
        return apply(settings)

    stamp = _now()
    others = [c for c in _all_records(acct) if c.id != change.id]
    under = _under(others, change.kind, change.item, change.before) if change.under is None else change.under
    again = Change(_new_id(None, stamp), stamp, acct.name, change.item, change.kind, under[0], change.before,
                   under=under[1:] if under[0] != "on" else None) if under else None
    recorded = again is None or _recorded(others, change)
    _write_recorded(acct, guarded, lambda: None if recorded else again)
    _save_record(acct, path, Change(**{**asdict(change), "undone": stamp}))
    if again is not None and not _recorded([c for c in _all_records(acct) if c.id != change.id], change):
        _save_record(acct, acct.changes / f"{again.id}.json", again)
    _tidy(acct)


def _recorded(others: list[Change], change: Change) -> bool:
    """Whether `others` say who set the state that undoing `change` goes back to."""
    latest = _latest(others, change.kind, change.item, change.before)
    return latest is not None and latest.after == change.before


def _latest(records: list[Change], kind: str, item: str, state: str) -> Change | None:
    """The newest of `records` that is about the item, which is in `state`, and not undone."""
    return next((c for c in records if (c.kind, c.item) == (kind, item) and not c.undone and (not c.pending or c.after == state)), None)


def _under(records: list[Change], kind: str, item: str, state: str) -> list[str] | None:
    """A new record's `under`, for a change of the item from `state`, with
    `records` newest first."""
    if state == "on":
        return None
    found: list[str] = []
    while state != "on" and (latest := _latest(records, kind, item, state)) is not None and latest.after == state:
        found.append(latest.before)
        if latest.under is not None:
            return found + latest.under
        records, state = records[records.index(latest) + 1 :], latest.before
    return found


def _new_id(thread: str | None, at: str) -> str:
    return f"{thread_key(thread)}-{at.replace(':', '').replace('-', '').replace('.', '')}-{uuid.uuid4().hex[:8]}"


def _change(acct: Account, kind: Kind, item: str, to: str, apply, thread: str | None) -> Change | None:
    at = _now()
    change_id = _new_id(thread, at)
    made: list[Change] = []

    def guarded(settings: dict) -> dict:
        before = _current(settings, kind, item)
        under = _under(_all_records(acct), kind, item, before) if before != "on" else None
        made[:] = [Change(change_id, at, acct.name, item, kind, before, to, thread, under=under)]
        return apply(settings)

    if not _write_recorded(acct, guarded, lambda: made[0]):
        return None
    _tidy(acct)
    return made[0]


def _write_recorded(acct: Account, apply, record: Callable[[], Change | None]) -> bool:
    """`_write`, with the change that `record` gives (if any) saved as
    pending just before the settings rename and confirmed after it, so a
    crash between the two leaves a record that still owns what the rename
    wrote."""
    def save(pending: bool) -> None:
        change = record()
        if change is not None:
            _save_record(acct, acct.changes / f"{change.id}.json", Change(**{**asdict(change), "pending": pending}))

    if not _write(acct, apply, lambda: save(True)):
        return False
    save(False)
    return True


def thread_key(thread: str | None) -> str:
    """The start of the name of every record made from `thread`; a change
    made from no thread has the key of the empty name."""
    return hashlib.sha256((thread or "").encode(errors="surrogatepass")).hexdigest()[:16]


def thread_records(vault: Path, account: str, thread: str) -> list[Path]:
    """The record files of `account`'s changes made from `thread`, found by
    name, and every record named before v17 that `_tidy` hasn't renamed
    yet; a key two threads share brings the other's too, so a reader still
    checks each record's `thread`."""
    folder = Path(vault) / CHANGES / account
    if not folder.is_dir():
        return []
    unkeyed = [path for path in folder.glob("*.json") if (found := _RECORD_NAME.fullmatch(path.stem)) and not found["key"]]
    return sorted(folder.glob(f"{thread_key(thread)}-*.json")) + sorted(unkeyed)


def _record_path(acct: Account, change_id: str) -> Path | None:
    """The record file of `change_id`, also when `_tidy` renamed it since
    the page was given its name from before v17."""
    found = _RECORD_NAME.fullmatch(change_id)
    if found is None:
        return None
    path = acct.changes / f"{change_id}.json"
    if path.is_file():
        return path
    renamed = [] if found["key"] else sorted(acct.changes.glob(f"*-{change_id}.json"))
    return renamed[0] if renamed else None


def _tidy(acct: Account) -> None:
    """Drop the records undone more than `UNDONE_KEPT_DAYS` ago and give a
    record named before v17 its thread's key. Only those two kinds are
    opened, and every record once one is old enough to be superseded: a
    record is undone after it was made, and its name holds when it was made.
    Another writer may have moved a file first; that file is left to it."""
    if not acct.changes.is_dir():
        return
    now = _parsed(_now())
    oldest = now - dt.timedelta(days=UNDONE_KEPT_DAYS)
    for path in acct.changes.glob("*.json"):
        found = _RECORD_NAME.fullmatch(path.stem)
        if found is None or (found["key"] and not _made_before(found["stamp"], oldest)):
            continue
        record = dailynote.read_json(path)
        undone = record.get("undone")
        with contextlib.suppress(OSError):
            if isinstance(undone, str) and _before(undone, oldest):
                path.unlink()
            elif not found["key"] and "thread" in record:
                thread = record["thread"]
                os.replace(path, path.with_name(f"{thread_key(thread if isinstance(thread, str) else None)}-{path.name}"))
    _drop_superseded(acct, now - dt.timedelta(days=SUPERSEDED_KEPT_DAYS))


def _drop_superseded(acct: Account, oldest: dt.datetime) -> None:
    """Drop each record made before `oldest` that a newer one for the same
    item took over from. One that was undone took nothing over, and of one
    still pending nobody can say. A record from before v21 doesn't say what
    it stands on, so the ones that do are kept with it. A record goes back
    when the newer one was undone meanwhile, by another process that still
    saw it there."""
    names = (_RECORD_NAME.fullmatch(path.stem) for path in acct.changes.glob("*.json"))
    if not any(found and _made_before(found["stamp"], oldest) for found in names):
        return
    newest: dict[tuple[str, str], Change] = {}
    needed: dict[tuple[str, str], str] = {}
    for change in _all_records(acct):
        item = (change.kind, change.item)
        if change.undone:
            continue
        if item in newest and _before(change.at, oldest) and needed.get(item) != change.after:
            path = acct.changes / f"{change.id}.json"
            with contextlib.suppress(OSError):
                path.unlink()
                newer = _record(acct.changes / f"{newest[item].id}.json")
                if newer is not None and newer.undone:
                    _save_record(acct, path, change)
            needed.pop(item, None)
        elif not change.pending:
            newest.setdefault(item, change)
            needed.pop(item, None)
            if change.under is None and change.before != "on":
                needed[item] = change.before


def _made_before(stamp: str, oldest: dt.datetime) -> bool:
    """Whether a record's name says it was made before `oldest`; a name
    that holds no real time says so too, so its record is opened."""
    try:
        return dt.datetime.strptime(stamp, _STAMP).replace(tzinfo=dt.timezone.utc) < oldest
    except ValueError:
        return True


def _before(stamp: str, oldest: dt.datetime) -> bool:
    try:
        return _parsed(stamp) < oldest
    except ValueError:
        return False


def _parsed(stamp: str) -> dt.datetime:
    """A time as `_now` writes it."""
    return dt.datetime.strptime(stamp, _NOW).replace(tzinfo=dt.timezone.utc)


_WRITING: dict[str, threading.Lock] = {}
_WRITING_GUARD = threading.Lock()


def _writing(path: Path) -> threading.Lock:
    """One lock per resolved settings file, shared by this process's threads
    (the page serves each request on its own thread)."""
    with _WRITING_GUARD:
        return _WRITING.setdefault(os.path.realpath(path), threading.Lock())


def _write(acct: Account, apply, before_rename=None) -> bool:
    """Read the settings, apply, write back in one rename if the result
    differs and the file is still what was read; True when it wrote.
    `before_rename` runs once the compare passed, right before the rename."""
    path = acct.settings
    with _writing(path):
        for _ in range(TRIES):
            raw, settings = _load(path)
            new = apply(json.loads(json.dumps(settings)))
            if new == settings:
                return False
            if _read(path) != raw:
                continue
            if before_rename is not None:
                before_rename()
            dailynote.write_bytes_atomic(acct.vault, path, _dump(new, raw).encode("utf-8"))
            return True
    raise Refused("changed elsewhere")


def _read(path: Path) -> bytes | None:
    if os.path.islink(path):
        raise Refused("settings.json is a link", str(path))
    try:
        return dailynote._retrying(path.read_bytes, path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise Refused("can't read settings.json", f"{path}: {exc}") from exc


def _load(path: Path) -> tuple[bytes | None, dict]:
    raw = _read(path)
    if raw is None or not raw.strip():
        return raw, {}
    try:
        data = bootstrap._json(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise Refused("settings.json isn't valid JSON", f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise Refused("settings.json isn't valid JSON", f"{path} isn't a JSON object")
    return raw, data


def _dump(settings: dict, raw: bytes | None) -> str:
    """`settings` as JSON in the file's own indent, line ending and final
    newline (two spaces and `\\n`, Claude Code's, for a new or one-line
    file)."""
    text = (raw or b"").decode("utf-8")
    found = re.search(r"\n([ \t]+)\S", text)
    indent = found.group(1) if found else "  "
    out = json.dumps(settings, indent=indent, ensure_ascii=False)
    out += "\n" if not text or text.endswith("\n") else ""
    return out.replace("\n", "\r\n") if "\r\n" in text else out


def _denied_servers(settings: dict) -> list[str]:
    perms = settings.get("permissions")
    deny = perms.get("deny") if isinstance(perms, dict) else None
    return _servers(deny or [])


def _servers(rules) -> list[str]:
    """The servers bare `mcp__<server>` rules among `rules` turn off."""
    return [r[5:] for r in rules if isinstance(r, str) and r.startswith("mcp__") and switchable_server(r[5:])]


def _overrides(settings: dict) -> dict:
    found = settings.get("skillOverrides")
    return found if isinstance(found, dict) else {}


def _current(settings: dict, kind: str, item: str) -> str:
    if kind == "server":
        return "off" if item in _denied_servers(settings) else "on"
    return str(_overrides(settings).get(item, "on"))


def _with_deny(settings: dict, entry: str, present: bool) -> dict:
    perms = settings.get("permissions")
    if perms is not None and not isinstance(perms, dict):
        raise Refused("permissions isn't an object; nothing changed")
    perms = dict(perms or {})
    deny = perms.get("deny", [])
    if not isinstance(deny, list):
        raise Refused("permissions.deny isn't a list; nothing changed")
    if present and entry not in deny:
        deny = [*deny, entry]
    elif not present:
        deny = [r for r in deny if r != entry]
    perms["deny"] = deny
    if not deny:
        del perms["deny"]
    out = dict(settings, permissions=perms)
    if not perms:
        del out["permissions"]
    return out


def _with_skill(settings: dict, key: str, to: str) -> dict:
    overrides = settings.get("skillOverrides")
    if overrides is not None and not isinstance(overrides, dict):
        raise Refused("skillOverrides isn't an object; nothing changed")
    overrides = dict(overrides or {})
    if to == "on":
        overrides.pop(key, None)
    else:
        overrides[key] = to
    out = dict(settings, skillOverrides=overrides)
    if not overrides:
        del out["skillOverrides"]
    return out


def _added_here(acct: Account, key: str, settings: dict) -> bool:
    """Whether the newest change here to server `key` not undone turned it off."""
    latest = next((c for c in _records(acct, settings) if c.kind == "server" and c.item == key and not c.undone), None)
    return latest is not None and latest.after == "off" and latest.before == "on"


def _records(acct: Account, settings: dict) -> list[Change]:
    """The account's changes, newest first; a pending one only while
    `settings` hold its `after`."""
    return [c for c in _all_records(acct) if not c.pending or _current(settings, c.kind, c.item) == c.after]


def _all_records(acct: Account) -> list[Change]:
    """Every record of the account's changes, newest first."""
    if not acct.changes.is_dir():
        return []
    found = [c for p in acct.changes.glob("*.json") if (c := _record(p)) is not None and c.account == acct.name]
    return sorted(found, key=lambda c: (c.at, c.id), reverse=True)


_TEXT_FIELDS = ("at", "account", "item", "before", "after")


def _record(path: Path) -> Change | None:
    """The change a record file holds, or None when a field is missing, of
    another type, or unknown."""
    data = dailynote.read_json(path)
    try:
        change = Change(id=path.stem, **{k: v for k, v in data.items() if k != "id"})
    except TypeError:
        return None
    well_typed = (
        all(isinstance(getattr(change, name), str) for name in _TEXT_FIELDS)
        and all(getattr(change, name) is None or isinstance(getattr(change, name), str) for name in ("thread", "undone"))
        and isinstance(change.pending, bool)
        and (change.under is None or (isinstance(change.under, list) and all(isinstance(state, str) for state in change.under)))
    )
    return change if well_typed and change.kind in ("server", "skill") else None


def _shown(change: Change) -> dict:
    return {k: v for k, v in asdict(change).items() if k not in ("pending", "under")}


def _save_record(acct: Account, path: Path, change: Change) -> None:
    body = {k: v for k, v in asdict(change).items() if k != "id" and (k, v) != ("under", None)}
    dailynote.write_atomic(acct.vault, path, json.dumps(body, indent=2, ensure_ascii=False) + "\n", newline="\n")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime(_NOW)
