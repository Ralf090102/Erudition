"""The digest's per-machine state: `.erudition/digest-state.json` in the vault.

Untracked (everything under `.erudition/` is), so two machines never merge
it. Shape: `{"last_run": iso (from the first backfill on), "sessions": {short_id: {"last_seen":
iso, "status": str, "date": the day of its Daily, "wrote": [the sum of
each line that the digest wrote for it], "is_gone": whether it was found to be in its note no more}},
"owed": {name: {"since": iso, ...}}}`, where what is owed is as `digest.Owed` has it. A state of before 0.31 has
no `wrote`. Reads never fail: a missing or corrupt file is an empty state. Writes go through a lock and an atomic replace.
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


def load(vault: Path) -> dict:
    return _with_sessions(dailynote.read_json(state_path(vault)))


def _with_sessions(data: dict) -> dict:
    if not isinstance(data.get("sessions"), dict):
        data["sessions"] = {}
    return data


def load_to_write(vault: Path) -> dict:
    """The state for a caller that writes a note by it: without it every draft
    that was decided would come back. Raises `dailynote.Held`."""
    return _with_sessions(dailynote.json_to_change(state_path(vault)))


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
        data = load_to_write(vault)
        yield data
        save(vault, data)


def mark(vault: Path, decided: dict[str, str]) -> None:
    """Keep the status of each draft in `decided`, by its id."""
    with editing(vault) as data:
        for short_id, status in decided.items():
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
