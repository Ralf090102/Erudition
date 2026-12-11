"""The digest's per-machine state: `.erudition/digest-state.json` in the vault.

Untracked (everything under `.erudition/` is), so two machines never merge
it. Shape: `{"last_run": iso | null, "sessions": {short_id: {"last_seen":
iso, "status": str}}}`. Reads never fail: a missing or corrupt file is an
empty state. Writes go through a lock and an atomic replace.
"""

from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from erudition import dailynote
from erudition.logline import file_lock

def state_path(vault: Path) -> Path:
    return Path(vault) / ".erudition" / "digest-state.json"


def read_json(path: Path) -> dict:
    """The JSON object in `path`; empty when the file is missing, unreadable
    or holds anything else."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load(vault: Path) -> dict:
    data = read_json(state_path(vault))
    data.setdefault("last_run", None)
    if not isinstance(data.get("sessions"), dict):
        data["sessions"] = {}
    return data


def save(vault: Path, data: dict) -> None:
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=60)
    sessions = {}
    for key, entry in data["sessions"].items():
        seen = _parse(entry.get("last_seen")) if isinstance(entry, dict) else None
        if seen is None or seen >= cutoff:
            sessions[key] = entry
    text = json.dumps({**data, "sessions": sessions}, indent=1, sort_keys=True)
    dailynote.write_atomic(vault, state_path(vault), text)


@contextmanager
def editing(vault: Path) -> Iterator[dict]:
    """Load, let the caller change, save: all under the state lock."""
    with file_lock(Path(vault) / ".erudition" / "state.lock"):
        data = load(vault)
        yield data
        save(vault, data)


def mark(vault: Path, short_id: str, status: str) -> None:
    with editing(vault) as data:
        entry = data["sessions"].setdefault(short_id, {})
        entry["status"] = status
        entry["last_seen"] = entry.get("last_seen") or dt.datetime.now(dt.timezone.utc).isoformat()


def _parse(value) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)
