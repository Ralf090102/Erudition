"""The owner's verdict on each digest draft: `.erudition/verdicts.jsonl`.

`resolve_pending` appends one record per resolved id (the draft as it was,
the line it became, and approved, edited or discarded), so discard and edit
rates can be measured later. Untracked, like everything under `.erudition/`,
so each machine keeps its own. `erudition digest --stats` reads it back.
"""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

VERDICTS = ("approved", "edited", "discarded")


@dataclass(frozen=True)
class Verdict:
    id: str
    project: str
    draft: str
    final: str | None
    verdict: str
    date: str
    resolved_at: str


def verdicts_path(vault: Path) -> Path:
    return Path(vault) / ".erudition" / "verdicts.jsonl"


def recorded_ids(vault: Path) -> set[str]:
    records, _ = read(vault)
    return {record.id for record in records}


def append(vault: Path, verdicts: list[Verdict]) -> None:
    """Append `verdicts`, skipping ids the file already holds. Raises
    OSError when the file can't be written."""
    if not verdicts:
        return
    seen = recorded_ids(vault)
    fresh = [v for v in verdicts if v.id not in seen]
    if not fresh:
        return
    path = verdicts_path(vault)
    path.parent.mkdir(parents=True, exist_ok=True)
    torn = path.is_file() and path.stat().st_size > 0 and not path.read_bytes().endswith(b"\n")
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        if torn:
            handle.write("\n")
        for verdict in fresh:
            handle.write(json.dumps(asdict(verdict), ensure_ascii=False) + "\n")


def read(vault: Path) -> tuple[list[Verdict], int]:
    """The readable records and the number of lines that weren't."""
    path = verdicts_path(vault)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return [], 0
    except (OSError, UnicodeDecodeError):
        return [], 1
    records: list[Verdict] = []
    skipped = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            record = Verdict(**{k: data[k] for k in Verdict.__dataclass_fields__})
            dt.datetime.fromisoformat(record.resolved_at)
        except (ValueError, KeyError, TypeError):
            skipped += 1
            continue
        if record.verdict not in VERDICTS or not all(
                isinstance(getattr(record, name), str) for name in ("id", "project", "draft", "date", "resolved_at")):
            skipped += 1
            continue
        records.append(record)
    return records, skipped


def _counts(records: list[Verdict]) -> str:
    c = Counter(r.verdict for r in records)
    return f"{len(records)} ({c['approved']} approved, {c['edited']} edited, {c['discarded']} discarded)"


def _resolved(record: Verdict) -> dt.datetime:
    when = dt.datetime.fromisoformat(record.resolved_at)
    return when if when.tzinfo else when.astimezone()


def stats(vault: Path, days: int = 30, now: dt.datetime | None = None) -> str:
    records, skipped = read(vault)
    if not records and not skipped:
        return "no verdicts recorded yet"
    now = now or dt.datetime.now(dt.timezone.utc)
    recent = [r for r in records if _resolved(r) >= now - dt.timedelta(days=days)]
    lines = [f"verdicts, last {days} days: {_counts(recent)}"]
    if recent:
        c = Counter(r.verdict for r in recent)
        lines.append(f"discard rate {c['discarded'] / len(recent):.0%}, edit rate {c['edited'] / len(recent):.0%}")
        for project in sorted({r.project for r in recent}):
            lines.append(f"- {project}: {_counts([r for r in recent if r.project == project])}")
    if skipped:
        lines.append(f"skipped {skipped} unreadable lines")
    return "\n".join(lines)
