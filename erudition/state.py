"""The digest's per-machine state: `.erudition/digest-state.json` in the vault.

Untracked (everything under `.erudition/` is), so two machines never merge
it. Shape: `{"last_run": iso | null, "sessions": {short_id: {"last_seen":
iso, "status": str}}}`. Reads never fail: a missing or corrupt file is an
empty state. Writes go through a lock and an atomic replace.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from erudition.logline import file_lock
from erudition.workdir import ensure as ensure_workdir

STATE_NAME = "digest-state.json"
_PRUNE_DAYS = 60


def state_path(vault: Path) -> Path:
    return Path(vault) / ".erudition" / STATE_NAME


def load(vault: Path) -> dict:
    try:
        data = json.loads(state_path(vault).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("last_run", None)
    if not isinstance(data.get("sessions"), dict):
        data["sessions"] = {}
    return data


def save(vault: Path, data: dict, now: dt.datetime | None = None) -> None:
    now = now or dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=_PRUNE_DAYS)
    sessions = {}
    for key, entry in data.get("sessions", {}).items():
        seen = _parse(entry.get("last_seen")) if isinstance(entry, dict) else None
        if seen is None or seen >= cutoff:
            sessions[key] = entry
    data = {**data, "sessions": sessions}
    path = state_path(vault)
    ensure_workdir(path.parent)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def editing(vault: Path) -> Iterator[dict]:
    """Load, let the caller change, save: all under the state lock."""
    with file_lock(Path(vault) / ".erudition" / "state.lock"):
        data = load(vault)
        yield data
        save(vault, data)


def mark(vault: Path, short_id: str, status: str, last_seen: str | None = None) -> None:
    with editing(vault) as data:
        entry = data["sessions"].setdefault(short_id, {})
        entry["status"] = status
        entry["last_seen"] = last_seen or entry.get("last_seen") or dt.datetime.now(dt.timezone.utc).isoformat()


def _parse(value) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)
