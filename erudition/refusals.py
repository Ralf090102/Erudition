"""The refusal log: one JSON line per access refusal, for the user.

Every refusal for any account appends `{ts, account, action, path, zone,
rule, surface}` to `.erudition/access-refusals.jsonl` under the vault writer
lock. Past `CAP_BYTES` the file is rewritten keeping the newest half. The
log is per machine (`.erudition/` is untracked) and hard-denied to every
non-personal account. Recording never blocks the refusal: a failure goes to
stderr. Entries are ASCII JSON with `path` and `rule` cut to `FIELD_CAP`
characters, so any path an account sends is logged and none can push the
others out; a torn last line loses only itself.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

from erudition.dailynote import write_atomic
from erudition.logline import vault_lock

LOG_PATH = ".erudition/access-refusals.jsonl"
CAP_BYTES = 1_000_000
FIELD_CAP = 1024
DAYS = 7


def record(
    vault: Path, *, account: str, action: str, path: str, zone: str | None, rule: str, surface: str,
    wait: float | None = None,
) -> None:
    """Append one entry. `wait`: how many seconds at most for the vault's
    lock, its own time when None."""
    entry = {
        "ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account": account,
        "action": action,
        "path": path[:FIELD_CAP],
        "zone": zone,
        "rule": rule[:FIELD_CAP],
        "surface": surface,
    }
    try:
        target = Path(vault) / LOG_PATH
        with vault_lock(Path(vault), wait):
            with target.open("a+b") as f:
                torn = f.tell() > 0 and (f.seek(-1, 2), f.read(1))[1] != b"\n"
                f.write(("\n" if torn else "").encode() + json.dumps(entry).encode("ascii") + b"\n")
            if target.stat().st_size > CAP_BYTES:
                _keep_newest_half(Path(vault), target)
    except Exception as exc:  # noqa: BLE001
        why = exc.strerror if isinstance(exc, OSError) and exc.strerror else exc
        print(f"refusal not logged: {why}", file=sys.stderr)


def _keep_newest_half(vault: Path, target: Path) -> None:
    lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
    kept: list[str] = []
    size = 0
    for line in reversed(lines):
        if kept and size + len(line.encode("utf-8")) > CAP_BYTES // 2:
            break
        kept.append(line)
        size += len(line.encode("utf-8"))
    write_atomic(vault, target, "".join(reversed(kept)), newline="")


def read(vault: Path) -> list[dict]:
    """Every logged refusal, oldest first; unreadable lines skipped."""
    target = Path(vault) / LOG_PATH
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return []
    entries = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def summary(vault: Path, account_id: str) -> tuple[int, Counter, Counter]:
    """(total, by rule, by path) of the account's refusals in the last `DAYS` days."""
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DAYS)
    rules: Counter = Counter()
    paths: Counter = Counter()
    for entry in read(vault):
        if entry.get("account") != account_id:
            continue
        try:
            when = dt.datetime.strptime(str(entry.get("ts")), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if when >= since:
            rules[str(entry.get("rule"))] += 1
            if entry.get("path"):
                paths[str(entry.get("path"))] += 1
    return rules.total(), rules, paths
