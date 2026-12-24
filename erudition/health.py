"""Each machine's doctor result, for the vault's other machines to read.

Doctor caches its results under `.erudition/`, which git ignores. `publish`
writes a summary of them (check IDs, no detail, no path) beside the machine
manifest, where the vault's own git sync carries it. Every machine writes
only its own file, so two machines never conflict on one.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from erudition import access, doctor
from erudition.dailynote import write_atomic
from erudition.manifest import Manifest, host_key
from erudition.vault import Vault

SCHEMA = 1
REWRITE_AFTER = dt.timedelta(hours=24)
SILENT_AFTER = dt.timedelta(days=7)
_CHECK_ID = re.compile(r"[a-z0-9_]{1,64}")

State = Literal["ok", "warn", "failed", "silent", "never", "unreadable"]


@dataclass(frozen=True)
class AccountHealth:
    checked_at: str
    failed: list[str]
    warned: list[str]


@dataclass(frozen=True)
class MachineHealth:
    """`erudition` is the version that ran the newest check; `pin` is the
    version the vault asks for. `accounts` is empty for `never` and
    `unreadable`."""

    host: str
    this_machine: bool
    state: State
    erudition: str | None
    pin: str | None
    accounts: dict[str, AccountHealth] = field(default_factory=dict)


@dataclass(frozen=True)
class _Summary:
    erudition: str
    accounts: dict[str, AccountHealth]


def publish(vault: Path, manifest: Manifest, manifest_path: str, now: dt.datetime) -> Path | None:
    """Write this machine's summary. None, writing nothing, when no other
    machine could read it (git sync off, or a machine the manifest doesn't
    list), when doctor has no result, or when the file already says the same
    and is less than a day older: each rewrite becomes a commit."""
    host, section = manifest.current_host()
    path = _summary_path(vault, manifest_path, host)
    if not manifest.git_sync_enabled or section is None or path is None:
        return None
    new = _cached(vault, host)
    if not isinstance(new, _Summary) or _same_news(_published(path, host), new, now):
        return None
    doc = {"schema": SCHEMA, "host": host, **asdict(new)}
    write_atomic(vault, path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n", newline="\n")
    return path


def read_all(vault: Vault, manifest_path: str, now: dt.datetime) -> list[MachineHealth]:
    """This machine, from its local doctor results, then every other machine
    the manifest lists, by name. Without git sync this machine alone: the
    others have no way to report, so they aren't silent."""
    here, manifest, pin = host_key(), vault.manifest, vault.pin.version
    machines = [_machine(here, True, _cached(vault.path, here), pin, now)]
    for host in sorted(manifest.hosts) if manifest.git_sync_enabled else []:
        if host != here:
            path = _summary_path(vault.path, manifest_path, host)
            found = "unreadable" if path is None else _published(path, host)
            machines.append(_machine(host, False, found, pin, now))
    return machines


def _summary_path(vault: Path, manifest_path: str, host: str) -> Path | None:
    """None for a host name that isn't a plain file name."""
    if Path(host).name != host or host in ("", ".", ".."):
        return None
    return (Path(vault) / manifest_path).parent / "health" / f"{host}.json"


def _cached(vault: Path, host: str) -> _Summary | Literal["missing", "unreadable"]:
    """The doctor results cached on this machine, for the personal account
    and every account the approved lock still names."""
    lock = access.load_lock(vault)
    names = [access.PERSONAL, *(sorted(lock.accounts) if isinstance(lock, access.AccessTable) else [])]
    found = {name: doctor.read_cached(vault, host, name) for name in dict.fromkeys(names)}
    docs = {name: doc for name, doc in found.items() if isinstance(doc, dict)}
    if not docs:
        return "unreadable" if "unreadable" in found.values() else "missing"
    newest = max(docs.values(), key=lambda doc: doc["generated_at"])
    return _Summary(str(newest.get("erudition")), {
        name: AccountHealth(doc["generated_at"], _ids(doc, "fail"), _ids(doc, "warn")) for name, doc in docs.items()})


def _ids(doc: dict, status: doctor.Status) -> list[str]:
    return list(dict.fromkeys(check["id"] for check in doc["checks"] if check["status"] == status))


def _published(path: Path, host: str) -> _Summary | Literal["missing", "unreadable"]:
    """A summary file's content. A check ID this version doesn't know is
    kept: the other machine may run a newer one."""
    if not path.is_file():
        return "missing"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        accounts = {
            str(name): AccountHealth(entry["checked_at"], list(entry["failed"]), list(entry["warned"]))
            for name, entry in doc["accounts"].items()}
        valid = (
            type(doc["schema"]) is int and doc["schema"] == SCHEMA and doc["host"] == host
            and isinstance(doc["erudition"], str) and bool(accounts)
            and all(_time(entry.checked_at) for entry in accounts.values())
            and all(_CHECK_ID.fullmatch(check) for entry in accounts.values() for check in entry.failed + entry.warned)
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return "unreadable"
    return _Summary(doc["erudition"], accounts) if valid else "unreadable"


def _time(text: str) -> dt.datetime:
    return dt.datetime.strptime(text, doctor.CACHE_TIME).replace(tzinfo=dt.timezone.utc)


def _same_news(old: _Summary | str, new: _Summary, now: dt.datetime) -> bool:
    """Whether `old` differs from `new` only by times less than a day apart."""
    if not isinstance(old, _Summary) or old.erudition != new.erudition or old.accounts.keys() != new.accounts.keys():
        return False
    pairs = [(old.accounts[name], entry) for name, entry in new.accounts.items()]
    return all(a.failed == b.failed and a.warned == b.warned
               and min(_time(b.checked_at), now) - _time(a.checked_at) < REWRITE_AFTER for a, b in pairs)


def _machine(host: str, here: bool, found: _Summary | Literal["missing", "unreadable"], pin: str | None,
             now: dt.datetime) -> MachineHealth:
    if not isinstance(found, _Summary):
        state: State = "never" if found == "missing" else "unreadable"
        return MachineHealth(host, here, state, None, pin)
    entries = found.accounts.values()
    if now - max(_time(entry.checked_at) for entry in entries) > SILENT_AFTER:
        state = "silent"
    elif any(entry.failed for entry in entries):
        state = "failed"
    else:
        state = "warn" if any(entry.warned for entry in entries) else "ok"
    return MachineHealth(host, here, state, found.erudition, pin, found.accounts)
