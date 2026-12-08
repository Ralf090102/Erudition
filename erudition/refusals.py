"""The refusal log: one JSON line per access refusal, for the user.

Every refusal for any account appends `{ts, account, action, path, zone,
rule, surface}` to `.erudition/access-refusals.jsonl` under the vault writer
lock. Past `CAP_BYTES` the file is rewritten keeping the newest half. The
log is per machine (`.erudition/` is untracked) and hard-denied to every
non-personal account. Recording never blocks the refusal: a failure goes to
stderr.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from erudition.dailynote import write_atomic
from erudition.logline import vault_lock
from erudition.workdir import ensure as ensure_workdir

LOG_PATH = ".erudition/access-refusals.jsonl"
CAP_BYTES = 1_000_000


def record(
    vault: Path, *, account: str, action: str, path: str, zone: str | None, rule: str, surface: str,
    now: dt.datetime | None = None,
) -> None:
    entry = {
        "ts": (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account": account,
        "action": action,
        "path": path,
        "zone": zone,
        "rule": rule,
        "surface": surface,
    }
    try:
        target = Path(vault) / LOG_PATH
        with vault_lock(Path(vault)):
            ensure_workdir(target.parent)
            with target.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            if target.stat().st_size > CAP_BYTES:
                _keep_newest_half(Path(vault), target)
    except Exception as exc:  # noqa: BLE001
        print(f"refusal not logged: {exc}", file=sys.stderr)


def _keep_newest_half(vault: Path, target: Path) -> None:
    lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
    kept, size = [], 0
    for line in reversed(lines):
        if size + len(line.encode("utf-8")) > CAP_BYTES // 2:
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
            entries.append(json.loads(line))
        except ValueError:
            continue
    return entries


__all__ = ["CAP_BYTES", "LOG_PATH", "read", "record"]
