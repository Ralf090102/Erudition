"""Write an Obsidian vault of 30 made-up notes: python make_vault.py <folder>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOMS = {
    "Garden": ["Tomato varieties", "Compost log", "Watering plan", "Seed order 2026", "Slug defence", "Raised bed sizes"],
    "Cooking": ["Sourdough starter", "Lentil soup", "Knife sharpening", "Pickled radish", "Pizza dough 65 percent", "Menu ideas"],
    "Reading": ["Books 2026", "Notes on tidal charts", "Essay on maps", "Quotes", "Library loans"],
    "Projects": ["Bike repair", "Shelf for the hallway", "Photo archive", "Learn Portuguese"],
    "House": ["Meter readings", "Paint colours", "Boiler manual", "Tools lent out"],
}
DAYS = ["2026-11-02", "2026-11-09", "2026-11-21", "2026-12-06"]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    vault = Path(sys.argv[1])
    titles = [(room, title) for room, names in ROOMS.items() for title in names]
    for n, (room, title) in enumerate(titles):
        other = titles[(n * 7 + 3) % len(titles)][1]
        head = f"---\ntags: [{room.lower()}]\ncreated: 2026-0{n % 9 + 1}-1{n % 10}\n---\n\n" if n % 3 else ""
        write(vault / room / f"{title}.md",
              f"{head}# {title}\n\nSome lines about {title.lower()}. See also [[{other}]].\n\n"
              f"- [ ] Look at this again in week {n + 10}\n- [x] First version written\n")
    for n, day in enumerate(DAYS):
        write(vault / "Daily" / f"{day}.md", f"# {day}\n\n- Worked on [[{titles[n * 5][1]}]]\n- Rain, {n + 4} degrees\n")
    write(vault / "Start here.md", "# Start here\n\n" + "".join(f"- [[{t}]]\n" for _, t in titles[::4]))
    write(vault / ".obsidian/app.json", json.dumps({"alwaysUpdateLinks": True}))
    write(vault / ".obsidian/core-plugins.json", json.dumps({"file-explorer": True, "daily-notes": True, "graph": True}))
    write(vault / ".obsidian/daily-notes.json", json.dumps({"folder": "Daily"}))
    print(len(list(vault.rglob("*.md"))), "notes")


if __name__ == "__main__":
    main()
