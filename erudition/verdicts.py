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


def append(vault: Path, verdicts: list[Verdict]) -> None:
    """Append `verdicts`, skipping ids the file already holds. Raises
    OSError when the file can't be written."""
    seen = {record.id for record in read(vault)[0]}
    fresh = [v for v in verdicts if v.id not in seen]
    if not fresh:
        return
    path = verdicts_path(vault)
    path.parent.mkdir(parents=True, exist_ok=True)
    torn = path.is_file() and path.read_bytes()[-1:] not in (b"", b"\n")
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
    lines = [line for line in text.splitlines() if line.strip()]
    records: list[Verdict] = []
    for line in lines:
        try:
            data = json.loads(line)
            record = Verdict(**{k: data[k] for k in Verdict.__dataclass_fields__})
            dt.datetime.fromisoformat(record.resolved_at)
        except (ValueError, KeyError, TypeError):
            continue
        if record.verdict in ("approved", "edited", "discarded") and all(
                isinstance(getattr(record, name), str) for name in ("id", "project", "draft", "date", "resolved_at")):
            records.append(record)
    return records, len(lines) - len(records)


def _counts(records: list[Verdict]) -> str:
    c = Counter(r.verdict for r in records)
    return f"{len(records)} ({c['approved']} approved, {c['edited']} edited, {c['discarded']} discarded)"


def stats(vault: Path, days: int) -> str:
    records, skipped = read(vault)
    if not records and not skipped:
        return "no verdicts recorded yet"
    oldest = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    recent = [r for r in records if dt.datetime.fromisoformat(r.resolved_at).astimezone() >= oldest]
    lines = [f"verdicts, last {days} days: {_counts(recent)}"]
    if recent:
        c = Counter(r.verdict for r in recent)
        lines.append(f"discard rate {c['discarded'] / len(recent):.0%}, edit rate {c['edited'] / len(recent):.0%}")
        for project in sorted({r.project for r in recent}):
            lines.append(f"- {project}: {_counts([r for r in recent if r.project == project])}")
    if skipped:
        lines.append(f"skipped {skipped} unreadable lines")
    return "\n".join(lines)
