"""Holds the ledger in `claude-md.md` to the old file and to the repo (v25/12, eval 3).

  python specs/v25/evidence/claude_md_ledger.py <the old CLAUDE.md>

Each paragraph and bullet of the old file has a row, by its line; each place that a row names exists and holds the words
in quotes behind it, wherever its lines break. Exit 1 when not."""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BECAME = {"kept", "shortened", "moved", "moved, shortened", "enforced"}
PLACE = re.compile(r"`([^`]+)`: “([^”]+)”")


def on_one_line(text: str) -> str:
    return " ".join(text.split())


def main(old: str) -> int:
    paragraphs = {at for at, line in enumerate(Path(old).read_text(encoding="utf-8").splitlines(), 1) if line.strip() and not line.startswith("#")}
    rows = [[cell.strip() for cell in line.strip("|").split(" | ")] for line in Path(__file__).with_name("claude-md.md").read_text(encoding="utf-8").splitlines()
            if re.match(r"\| \d+ \| ", line)]
    wrong, places = [], 0
    for line, rule, became, where in rows:
        if became not in BECAME:
            wrong.append(f"{line}: {became}?")
        found = PLACE.findall(where)
        if not found:
            wrong.append(f"{line} ({rule}): no place")
        for name, words in found:
            places += 1
            if not (REPO / name).is_file() or on_one_line(words) not in on_one_line((REPO / name).read_text(encoding="utf-8")):
                wrong.append(f"{line} ({rule}): {name} doesn't hold: {words}")
    told = {int(row[0]) for row in rows}
    wrong += [f"line {at} has no row" for at in sorted(paragraphs - told)] + [f"line {at} is no paragraph" for at in sorted(told - paragraphs)]
    print("\n".join([*wrong, f"{len(paragraphs)} paragraphs, {len(rows)} rows, {places} places looked at, {len(wrong)} wrong"]))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
