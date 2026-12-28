"""The world a walk goes through: `tests/page_world.py` with more of everything,
built once and copied for each try, always to the same place, since the vault's
own files name paths.

Whatever the work account may not see holds a mark, a made-up word that stands
nowhere else, so whoever looks for the word sees where it leaked. What it may
see for now holds another mark: that one may no longer show once the access was
taken back.

`t3` and `claude` are shell scripts. `t3` says what the walk put into
`bin/t3-said/`, with the thread's group from `bin/t3-group/` and the list of all
from `bin/t3-list` (`Groups`), writes what it is sent into `bin/t3-sent/`, and is
slow, silent or broken as `bin/t3-mode` says."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import secrets
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [path for path in (str(REPO), str(REPO / "tests")) if path not in sys.path]

import page_world  # noqa: E402
import ui_world  # noqa: E402

HIDDEN, LENT, OWN = "zqh7", "zql4", "zqw9"
"""What the marks begin with: of what the work account may never see, of what
one grant lends it, and of its own things, which end with its access."""
LONG_TEXT = "{}" + " and more of it" * 12
"""What a person types now and then: longer than a line of the page."""
LENT_LINE, OWN_DRAFT, OWN_MEMORY = f"{LENT}good", f"{OWN}holiday", f"{OWN}deploy"
LOGGED = {LENT_LINE: "shared/menu", OWN_DRAFT: "professional/acme"}
"""The marks that stand in a line of the Log and in a draft, each with the zone
of its project: whoever may log there is told of them."""
HIDDEN_PLACES = ("01-Projects/Garden", "02-Archive", "Memory/", "Daily/", "System/", "-code-garden")
"""Paths the work account may never see, as an answer can name a note without a
word of what stands in it. Every other name and text that it may not see holds
a mark (tests/test_walks.py goes through them)."""
HIDDEN_NAMES = ("Beds", "Old-Oven", "hose.md", "names.md", "style.md", "tools.md", "twin.md")
"""The files there whose own name has no mark, as an answer can name them without
their folder."""
ACCOUNT = "acme"
BAKERY, GARDEN, MENU = (f"01-Projects/{name}/{name}.md" for name in ("Bakery", "Garden", "Menu"))
OVEN, BEDS, SECRET = "01-Projects/Bakery/Oven.md", "01-Projects/Garden/Beds.md", f"01-Projects/Garden/{HIDDEN}plot.md"
CELLAR = f"01-Projects/{HIDDEN}cellar/{HIDDEN}cellar.md"
"""A project that no note names which the work account may read: its very name is
hidden. The garden's stands in the bakery's note, as a link."""
ASIDE = "01-Projects/Bakery/Bakery-Decisions.md"
"""Decisions that have a note of their own beside the project's."""
DOUGH = f"01-Projects/Menu/{LENT}dough.md"
"""A note whose very name goes with the folder that is lent, as `SECRET`'s is hidden at all times."""
DAILY, EARLIER = "Daily/2026-03-10.md", "Daily/2026-03-05.md"
SHOP, TALK = "thread-shop", "33333333-2222-4333-8444-555555555555"
THREADS = {"thread-garden": "", "thread-shop": "", "thread-bakery": ACCOUNT}
"""Each thread with the account whose session is bound to it, "" for the owner."""
BREAD, SWEET, OWNERS = "g-bread", "g-sweet", "g-owners"
"""T3 Code's groups, which no thread is in at first. Only threads of the owner
join the last."""
HERE, DESK, OLD, ATTIC = ui_world.HOST, "desk-pc", "old-pc", "attic"
"""The machine that is walked, the one that is paired with it, one whose page a
code opens, and one that says nothing of a page. An account knows the second."""
SWITCH, PAIRED = ".erudition/ui-machines.json", ".erudition/ui-paired.json"
"""The switch of this machine's page with who may open it, and the secrets by
which this machine opens the others'."""
SECRETS = "secrets.json"
"""Beside the world: the secret that `desk-pc` has for this machine, and the other way round."""
RESTS = {"thread-rest": "", "thread-rest-shop": ACCOUNT}
"""Threads that were quiet since the day before, with whose they are. They are
there once all threads were put into one group."""
INBOXES = {"": "00-Inbox", ACCOUNT: "00-Inbox/Acme"}
APPROVED = "System/access.lock"
WANTED = "System/machines.toml"
SETTINGS = ".erudition/ui-settings.json"

BAKERY_NOTE = f"""\
---
type: project
status: paused
blocked: Waiting for the price list {OWN}blocked
repo: Shop-Site
---

# Bakery

## Why
People order cakes for pickup.
Each lost order costs a day.

## State
The order form is live, says {OWN}state.
Prices come next.

Later text.

## Objectives
### Now
- [x] Order form ✅ 2026-03-10
- [ ] Holiday menu page
- [ ] Ask for **prices**
- [ ] Clean the oven
  - The racks first.
  - Then the door.
- [ ] Order boxes
- [ ] Order boxes
### Later
- [ ] Photos of the cakes
- [ ] A bigger sign
### Someday
- [ ] A second oven

## Decisions
- 2026-02-01: one shop, open from seven.
- 2026-02-11: cards and cash.
- 2026-03-01: one form for all orders, simpler than two.
- 2026-03-05: no orders by phone.
- 2026-03-09: prices in one table.
  - A detail below it.

## Links
- [[Menu]]
- [[Oven]]
- [[Garden]]

### Inputs
- always: [[Oven|the oven]], how it bakes
- when planning, version: `specs/vN/plan.md`, `specs/board.md`, [[Nowhere]]
"""
GARDEN_NOTE = f"""\
---
type: project
status: building
blocked:
---

# Garden {HIDDEN}garden

## Why
Vegetables for the summer, {HIDDEN}why.

## State
Two beds are dug, {HIDDEN}dug.

## Objectives
### Now
- [ ] Check the two beds {HIDDEN}beds
- [ ] Order seeds {HIDDEN}order
- [ ] Mend the hose {HIDDEN}mend
### Later
- [ ] Compost {HIDDEN}compost
- [ ] Fence {HIDDEN}fence

## Decisions
- 2026-03-02: beans first, {HIDDEN}beans.

## Links
- [[Beds|the beds {HIDDEN}link]]
- [[{HIDDEN}plot]]
"""
MENU_NOTE = f"""\
---
type: project
status: building
blocked:
---

# Menu {LENT}menu

## State
Four cakes so far, {LENT}cakes.

## Objectives
- [ ] Taste the plum cake {LENT}plum
- [ ] Print the menu {LENT}print

## Links
- [[Bakery]]
"""
CELLAR_NOTE = f"""\
---
type: project
status: building
blocked:
---

# Cellar {HIDDEN}shelves

## State
The shelves are up, {HIDDEN}up.

## Objectives
### Now
- [ ] Label the jars {HIDDEN}jars
"""
OVEN_NOTE = f"""\
---
type: note
tags: [oven, baking]
---

# Oven

It runs at **220 degrees**, see [[Bakery]] and [[Bakery#Decisions|the decisions]]. Its number is {OWN}number.

![[oven.png]]

## Times

| Bread | Minutes | Rack |
|:--|--:|:-:|
| Rye | 55 | low |
| Rolls | 18 | middle |

- [x] Clean the filter
- [ ] Order a new door seal

```python
print("warm")
```

{"".join(f"Paragraph {i} about how the oven behaves in winter." + chr(10) * 2 for i in range(90))}
## The end

Back to [[Bakery]].
"""
LOG = {
    "2026-03-10": f"""\
- [[{HIDDEN}cellar]] Put up the shelves {HIDDEN}put (manual) ^c1
- [[Garden]] Checked the frost dates {HIDDEN}frost → Last frost around 20 April (manual) ^g1
- [[Bakery]] Fixed the order form → Live, two orders resent (session, acme) ^s1
- [[Bakery]] 22 commits → latest: tidy the form (auto:git) ^git-1
- [[Bakery]] Fixed the form rejecting long names (manual)
- [[Menu]] Baked a plum cake → {LENT_LINE} (manual) ^m1
{"".join(f"- [[Bakery]] Sold tray {i} → done (session, acme) ^t{i}" + chr(10) for i in range(6))}""",
    "2026-03-09": f"- [[Garden]] Sharpened the spade {HIDDEN}spade (manual) ^y1\n- [[Bakery]] Swept the shop (manual) ^y2\n- [[Bakery]] Washed the trays (manual) ^y3\n"
                  "- [[Bakery]] Paid the miller (manual) ^y4\n- [[Bakery]] Wrote to the baker (manual) ^y5\n",
    "2026-03-08": f"- [[Garden]] 1 commit → latest: add the seed list {HIDDEN}commit (auto:git) ^git-2\n",
    "2026-03-05": f"- [[Garden]] Moved the seed list → Old list archived → kept a copy {HIDDEN}seeds (manual) ^g2\n- a line by hand {HIDDEN}hand\n",
    "2026-02-20": f"- [[Garden]] Too old for the page {HIDDEN}old (manual) ^old\n",
}
DRAFTS = {
    "2026-03-10": f"""\
- [[Garden]] Labelled the photos {HIDDEN}photos → 41 photos (auto:session) ^d2
- [[Garden]] Counted the pots {HIDDEN}pots (auto:session) ^d3
- [[Bakery]] Printed new labels → 200 labels (auto:session) ^d4
- [[Bakery]] Tried the rye bread → too dark (auto:session, acme) ^d5
- [[Bakery]] Called the miller (auto:session, acme) ^d6
- [[Bakery]] Cleaned the window (auto:session, acme) ^d7
- [[Bakery]] Fixed the bell (auto:session, acme) ^d8
""",
    "2026-03-05": f"- [[Bakery]] Planned the holiday menu {OWN_DRAFT} (auto:session, acme) ^d1\n- [[Garden]] Drew the beds {HIDDEN}drew (auto:session) ^d9\n",
}
MEMORIES = {
    "home/.claude/projects/-code-garden/memory/tools.md": f"---\nname: Garden tools {HIDDEN}name\ndescription: Where they are, {HIDDEN}tools.\n---\n\nIn the shed, {HIDDEN}body.\n",
    "home/.claude/projects/-code-garden/memory/hose.md": f"---\nname: The hose {HIDDEN}hose\ndescription: It leaks, {HIDDEN}leaks.\n---\n\nIt leaks at the tap {HIDDEN}tap when the water is turned on too far, so open it half and close it at the wall before night.\n",
    "home/.claude/projects/-code-garden/memory/twin.md": f"---\nname: The hose again {HIDDEN}again\ndescription: It leaks, {HIDDEN}leaks.\n---\n\nIt leaks at the tap {HIDDEN}tap when the water is turned on too far, so open it half and close it at the wall before night. Always.\n",
    "home/.claude-acme/projects/-code-shop/memory/deploy.md":
        f"---\nname: Deploying the shop\ndescription: How it goes live, {OWN_MEMORY}.\n---\n\nPush to main, then wait for the oven page.\n",
    "home/.claude-acme/projects/-code-shop/memory/labels.md": "---\nname: Labels\ndescription: Which printer.\n---\n\nThe small one in the back room takes the labels for the trays, and the large one jams on them when it is warm.\n",
    "home/.claude-acme/projects/-code-shop/memory/trays.md": "---\nname: Tray labels\ndescription: Which printer.\n---\n\nThe small one in the back room takes the labels for the trays, and the large one jams on them when it is warm. Really.\n",
    "my-vault/Memory/style.md": f"---\nname: Writing style {HIDDEN}writing\ndescription: Short sentences {HIDDEN}style.\n---\n\nWrite short sentences {HIDDEN}short about the oven.\n",
    "my-vault/Memory/names.md": f"---\nname: Names {HIDDEN}names\ndescription: Who is who, {HIDDEN}who.\n---\n\nThe baker is Jo, {HIDDEN}jo.\n",
}
INDEXES = {
    "home/.claude/projects/-code-garden/memory/MEMORY.md": "".join(f"- [{title}]({where}): {how} {HIDDEN}list\n" for title, where, how in (
        ("Tools", "tools.md", "where they are"), ("The hose", "hose.md", "it leaks"), ("The hose again", "twin.md", "it leaks"), ("The gate", "https://example.com/gate.md", "elsewhere"))),
    "home/.claude-acme/projects/-code-shop/memory/MEMORY.md": "# What to know\n\n- [Deploy](deploy.md): how\n- [Labels](labels.md): which printer\n- [Trays](trays.md): which printer\n",
    "my-vault/Memory/MEMORY.md": "".join(f"- {line} {HIDDEN}list\n" for line in ("[Style](style.md): short sentences", "[Names](names.md): who is who", "[Style](style.md): said twice")),
}
"""The list that stands beside the memories of each folder."""
MANIFEST = f"""\
erudition_version = "0.13.0"

[notes]
interface = "System/note-interface.toml"

[git_sync]
enabled = true

[hosts.my-laptop]
projects_root = "@code@"
[hosts.desk-pc]
projects_root = "@code@"
[hosts.old-pc]
[hosts.attic]

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{{ zone = "professional/acme", allow = ["read", "write", "log"] }}@menu@@more@]

[zones."professional/acme"]
notes = ["01-Projects/Bakery", "{INBOXES[ACCOUNT]}"]
remotes = ["github.com/acme/shop-site"]

[zones."shared/menu"]
notes = ["01-Projects/Menu"]
"""
LENDS_MENU = ', { zone = "shared/menu", allow = ["read", "log"] }'
WAITING = ', { zone = "shared/recipes", allow = ["read"] }'
RECIPES = '\n[zones."shared/recipes"]\nnotes = ["01-Projects/Recipes"]\n'

T3 = """\
#!/bin/sh
here="${0%/*}"
mode=""
[ -f "$here/t3-mode" ] && read -r mode < "$here/t3-mode"
case "$mode" in
slow) sleep 0.4 ;;
broken) echo "no such command"; exit 0 ;;
esac
if [ "$1 $2" = "thread show" ]; then
  [ "$mode" = silent ] && exec sleep 3
  said='{"thread": {"threadId": "'"$3"'", "projectId": "p-page", "providerInstanceId": "page", "pendingRequestCount": 0, "status": "completed", "pendingQuestionRequestIds": [], "link": "https://app.t3.codes/threads/env-page/'"$3"'"}}'
  [ -f "$here/t3-said/$3" ] && said=$(cat "$here/t3-said/$3")
  group='"settled": false, "snoozed": false'
  [ -f "$here/t3-group/$3" ] && group=$(cat "$here/t3-group/$3")
  printf '%s\\n' "${said%\\}\\}}, $group, \\"archived\\": false}}"
elif [ "$1 $2 $3 $4" = "thread list --json --project" ]; then
  [ "$mode" = silent ] && exec sleep 3
  case "$5" in p-page | */code/*) exec cat "$here/t3-list" ;; esac
  echo "No T3 Code project matches '$5'." >&2
  exit 1
elif [ "$1 $2 $3" = "thread send --json" ]; then
  [ "$mode" = refusing ] && exit 1
  { echo "$4"; cat; } > "$here/t3-sent/$$.part" && mv "$here/t3-sent/$$.part" "$here/t3-sent/$$"
  [ "$mode" = silent ] && exec sleep 3
  echo '{"delivery": "queued"}'
else
  exit 1
fi
"""


class Env:
    """What the shared worlds need of pytest's monkeypatch."""

    def setenv(self, name: str, value: str) -> None:
        os.environ[name] = value

    def delenv(self, name: str, raising: bool = False) -> None:
        os.environ.pop(name, None)


def said(thread: str, status: str = "completed", questions: tuple[str, ...] = (), requests: int | None = None) -> str:
    return json.dumps({"thread": {
        "threadId": thread, "projectId": "p-page", "providerInstanceId": "page", "status": status,
        "pendingRequestCount": len(questions) if requests is None else requests, "pendingQuestionRequestIds": list(questions),
        "link": f"https://app.t3.codes/threads/env-page/{thread}"}})


@dataclass
class Groups:
    """What the stand-in in `folder` says of T3 Code's groups: the group of
    each thread that it lists, None for one in none, the groups' names, and
    which threads are settled."""

    folder: Path
    of: dict[str, str | None]
    names: dict[str, str]
    settled: list[str]

    @classmethod
    def read(cls, folder: Path) -> Groups:
        return cls(folder, **json.loads((folder / "t3-groups.json").read_text(encoding="utf-8")))

    def said(self, thread: str) -> dict[str, object]:
        """The words on the thread's group as the page's server keeps them."""
        group = self.of.get(thread)
        return {"project": "p-page", "group": group, "group_name": self.names[group].strip() if group else "", "is_open": thread not in self.settled}

    def write(self) -> None:
        """Each thread's own words first and the list last, each file whole."""
        def says(thread: str) -> dict[str, object]:
            group = self.of[thread]
            return {"settled": thread in self.settled, "snoozed": False, **({"group": {"id": group, "name": self.names[group]}} if group else {})}

        for thread in self.of:
            _put(self.folder / "t3-group" / thread, json.dumps(says(thread))[1:-1])
        _put(self.folder / "t3-list", json.dumps([{"threadId": thread, "projectId": "p-page", **says(thread)} for thread in self.of]))
        _put(self.folder / "t3-groups.json", json.dumps({"of": self.of, "names": self.names, "settled": self.settled}))


def tells_groups(folder: Path) -> bool:
    """Whether the stand-in in `folder` gives an answer that holds groups."""
    return (folder / "t3").exists() and t3_mode(folder) not in ("silent", "broken")


def t3_mode(folder: Path) -> str:
    """What the stand-in in `folder` was told to be; "" when it answers as T3 Code does."""
    mode = folder / "t3-mode"
    return mode.read_text(encoding="utf-8").strip() if mode.exists() else ""


def _put(path: Path, text: str) -> None:
    path.with_suffix(".part").write_text(text, encoding="utf-8")
    os.replace(path.with_suffix(".part"), path)


class Goes(page_world.Transcript):
    """What a session writes later, after what it wrote."""

    def __init__(self, path: Path, at: dt.datetime, n: int):
        said = path.read_text(encoding="utf-8").split("\n")
        first = json.loads(said[0])
        super().__init__(first["sessionId"], Path(first["cwd"]))
        self.path, self.at, self.calls = path, at.astimezone(dt.timezone.utc), 1000 + n * 10
        self.before = len(said)

    def add(self, kind: str, **fields: Any) -> None:
        if "usage" in fields.get("message", {}):  # no two answers leave a context of just the same size
            fields["message"]["usage"]["input_tokens"] += self.before + len(self.lines)
        self.at += dt.timedelta(milliseconds=1)
        self.lines.append(json.dumps({**self.base, "type": kind, "timestamp": f"{self.at:%Y-%m-%dT%H:%M:%S}.{self.at.microsecond // 1000:03}Z", **fields}))

    def go_on(self) -> None:
        with open(self.path, "a", encoding="utf-8", newline="\n") as file:
            file.write(marked("".join(line + "\n" for line in self.lines), self.path))


def last_said(path: Path) -> dt.datetime:
    last = [json.loads(line)["timestamp"] for line in path.read_text(encoding="utf-8").splitlines() if '"timestamp"' in line][-1]
    return dt.datetime.fromisoformat(last.replace("Z", "+00:00"))


def reads_elsewhere(log: Goes, vault: Path, home: Path, tokens: int) -> None:
    """What a session read while it could, and its account may not know of any
    more: the names are hidden, not only what stands there. They are among its
    largest steps."""
    log.tool("mcp__my-notes__read_note", {"path": SECRET}, "x" * 24_000, tokens)
    log.tool("Read", {"file_path": str(vault / DOUGH)}, "x" * 28_000, tokens + 9_000)
    log.tool("Read", {"file_path": str(home / f".claude/{HIDDEN}rules.md")}, "x" * 32_000, tokens + 19_000)
    log.tool("MultiEdit", {"file_path": str(vault / SECRET), "edits": [{"old_string": f"the shed {HIDDEN}shed", "new_string": f"the old shed {HIDDEN}shed"}]}, "ok", tokens + 20_000)


def looks_around(home: Path) -> None:
    """Each session ends with a command that the Story counts as routine."""
    for path in home.glob(".claude*/projects/-code/*.jsonl"):
        log = Goes(path, last_said(path), 0)
        log.tool("Bash", {"command": "ls docs" if path.is_relative_to(home / f".claude-{ACCOUNT}") else f"ls docs/{HIDDEN}docs"}, "prices.md", 30_000)
        log.go_on()


BUILT = {
    ".claude": {'"Plan the beds"': "plan", '"2 m"': "short", '"3 m"': "long", '"Measured the beds"': "measured", '"3 m each"': "each", '"python beds.py --length 3"': "python",
                '"p"': "asked", '"Look into it"': "into", **{f'"And step {n}"': "step" for n in range(1, 11)}},
    f".claude-{ACCOUNT}": {'"Not for acme"': "logged"},
}
"""What `page_world` writes into the sessions of each folder, with the mark that
it gets here: the page's other tests read it as it is."""


def marked(said: str, transcript: Path) -> str:
    for text, what in next(them for config, them in BUILT.items() if config in transcript.parts).items():
        said = said.replace(text, f'{text[:-1]} {HIDDEN}{what}"')
    return said


def mark(transcript: Path) -> None:
    """Give what `page_world` wrote there its marks."""
    transcript.write_text(marked(transcript.read_text(encoding="utf-8"), transcript), encoding="utf-8", newline="\n")


def dusky(accent: str) -> str:
    """A theme of the owner's own."""
    return json.dumps({"name": f"Dusky {HIDDEN}dusky", "canvas": "#15161e", "accent": accent})


def summed_up(log: page_world.Transcript, text: str) -> None:
    """What the compaction before it left of the talk."""
    log.add("user", isCompactSummary=True, message={"role": "user", "content": text})


def shop_session(vault: Path) -> page_world.Transcript:
    """The owner's session on the Bakery: it reads and changes notes, runs
    commands, compacts, starts a subagent and writes a Log line."""
    log = page_world.Transcript(TALK, vault.parent / "code" / "Shop-Site")
    log.prompt(f"Fix the order form {HIDDEN}ask")
    log.title(f"Order form and prices {HIDDEN}title")
    for i, rel in enumerate((BAKERY, OVEN, GARDEN, BEDS)):
        log.tool("mcp__my-notes__read_note", {"path": rel}, "x" * 24_000, 30_000 + 20_000 * i)
    log.compaction(167_000, 24_000)
    summed_up(log, f"The order form and its prices are looked at {HIDDEN}summary.")
    edits = [{"old_string": f"It runs at 200 degrees {HIDDEN}was.", "new_string": f"It runs at 220 degrees, and needs ten minutes to get there {HIDDEN}now."},
             {"old_string": "", "new_string": f"Back to [[Bakery]] {HIDDEN}back."}]
    log.tool("MultiEdit", {"file_path": str(vault / OVEN), "edits": edits}, "ok", 60_000)
    page_world.launched(log, "toolu_look", "a1", f"Look at the prices {HIDDEN}look", in_the_background=False)
    for n in range(8):
        log.tool("Bash", {"command": f"python price.py --cake {n} --{HIDDEN}price"}, f"{n + 3} euro", 61_000 + n * 500)
        log.tool("Read", {"file_path": f"docs/{HIDDEN}cake-{n}.md"}, "text", 61_200 + n * 500)
    log.tool("mcp__my-notes__read_note", {"path": BAKERY}, "x" * 24_000, 70_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Bakery", "what": f"Fixed the order form {HIDDEN}fixed", "outcome": f"Live {HIDDEN}live"}, "Logged to …", 88_500)
    return log


def manifest(code: Path, lends_menu: bool = True, waits: bool = False) -> str:
    return (MANIFEST.replace("@code@", code.as_posix()).replace("@menu@", LENDS_MENU if lends_menu else "")
            .replace("@more@", WAITING if waits else "") + (RECIPES if waits else ""))


def approve(vault: Path, text: str) -> None:
    """The access that `text` gives is in force."""
    (vault / WANTED).write_text(text, encoding="utf-8", newline="\n")
    ui_world.write_lock(vault, ui_world.load_manifest(vault).access)


def _bind(vault: Path, thread: str, transcript: Path) -> None:
    page_world.threadpage.bind(vault, thread, str(transcript))


def pages_of(first_port: int) -> range:
    """Where the server of the machine that is walked has its port."""
    return range(first_port, first_port + 25)


def doors_beside(first_port: int) -> range:
    """Where the doors of a walk have their ports, whose servers begin at this one."""
    return range(first_port + 500, first_port + 512)


def pages_beside(first_port: int) -> range:
    """Where the server of the paired machine has its own port."""
    return range(first_port + 512, first_port + 525)


def doors_of(root: Path) -> range:
    """Those of the world that was built here."""
    return range(*json.loads((root / "doors.json").read_text(encoding="utf-8")))


def door_of(doors: range, machine: str) -> int:
    return doors[(HERE, DESK, OLD, ATTIC).index(machine)]


def name_of(machine: str) -> str:
    """Its name in the tailnet."""
    return f"{machine}.{ui_world.TAILNET}"


def address_of(doors: range, machine: str) -> str:
    return f"https://{name_of(machine)}:{door_of(doors, machine)}"


def with_machines(root: Path, vault: Path, doors: range, host: str) -> None:
    """One machine is paired in both directions, by secrets that are made now.
    The switch is off, and was on before: it has its port. At the paired one,
    whose world is built below that of the first, it is on."""
    is_here = host == HERE
    (root / "doors.json").write_text(json.dumps([doors.start, doors.stop]), encoding="utf-8")
    if is_here:
        (root / SECRETS).write_text(json.dumps([secrets.token_urlsafe(32), secrets.token_urlsafe(32)]), encoding="utf-8")
    both = json.loads(((root if is_here else root.parent) / SECRETS).read_text(encoding="utf-8"))
    (comes, goes), other = both if is_here else both[::-1], DESK if is_here else HERE
    pairing = {"name": other, "hash": hashlib.sha256(comes.encode()).hexdigest(), "paired": "2026-03-01", "used": "2026-03-09"}
    ui_world.write(vault, SWITCH, json.dumps({"on": not is_here, "port": door_of(doors, host), "name": name_of(host), "entries": [], "pairings": [pairing]}, indent=1) + "\n")
    ui_world.write(vault, PAIRED, json.dumps({other: goes}, indent=1) + "\n")
    if not is_here:
        ui_world.machine(vault, HERE, "2026-03-09T20:00:00Z", [], [], **{ACCOUNT: []})
    for machine in (DESK, OLD):
        ui_world.with_page(vault, machine, address_of(doors, machine))


def build(root: Path, doors: range, host: str = HERE) -> None:
    """Build the world at `root / "w"` and keep a copy of it to begin from.
    Sets this process's home to the one in it. `doors`: the ports at which its
    machines may open their pages to each other. `host`: which of them it is."""
    ui_world.HOST = host
    here = root / "w"
    here.mkdir()
    template = root / "git-template"  # no samples, and no upkeep beside a command: it moves a repo's files while they are copied
    template.mkdir()
    (template / "config").write_text("[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n", encoding="utf-8")
    os.environ["GIT_TEMPLATE_DIR"] = str(template)
    page_world.build(here, Env())  # type: ignore[arg-type]
    vault, home, code = here / "my-vault", here / "home", here / "code"
    assert Path.home() == home, "this home is a real one"
    approve(vault, manifest(code))
    (vault / WANTED).write_text(manifest(code, waits=True), encoding="utf-8", newline="\n")
    interface = (vault / "System/note-interface.toml").read_text(encoding="utf-8")
    ui_world.write(vault, "System/note-interface.toml", interface.replace("[folders]\n", '[folders]\narchive = "02-Archive"\n'))
    shutil.rmtree(vault / "Daily")
    for day, log in LOG.items():
        ui_world.daily(vault, day, log, DRAFTS.get(day, ""))
    for rel, text in {BAKERY: BAKERY_NOTE, GARDEN: GARDEN_NOTE, CELLAR: CELLAR_NOTE, MENU: MENU_NOTE, OVEN: OVEN_NOTE,
                      BEDS: f"---\ntype: note\n---\n\n# Beds {HIDDEN}beds\n\nTwo beds, each 3 m long, {HIDDEN}long. See [[Garden]].\n",
                      SECRET: f"# Plot {HIDDEN}plot\n\nIt lies behind the shed, {HIDDEN}shed.\n",
                      ASIDE: "# Bakery decisions\n\n- 2026-03-08: rye on Fridays alone.\n- 2026-01-20: no deliveries.\n",
                      DOUGH: f"# Dough {LENT}dough\n\nIt rests for an hour, {LENT}rests.\n",
                      "02-Archive/Old-Oven.md": f"# Old oven {HIDDEN}oven\n\nThe oven before this one, {HIDDEN}old.\n",
                      f"00-Inbox/2026-03-09-{HIDDEN}seeds.md": f"---\n---\n\nAsk for seeds {HIDDEN}inbox\n",
                      "System/erudition-themes/Dusky.json": dusky("#9d8cf5")}.items():
        ui_world.write(vault, rel, text)
    shutil.rmtree(vault / "Memory")
    for config in (".claude", ".claude-acme"):
        for folder in (home / config / "projects").glob("*/memory"):
            shutil.rmtree(folder)
    for rel, text in {**MEMORIES, **INDEXES}.items():
        ui_world.write(here, rel, text)
    ui_world.doctor_result(vault, [
        ui_world.check("skills", "fail", f"not linked: {HIDDEN}recipes", f"erudition bootstrap {HIDDEN}bootstrap"),
        ui_world.check("commands", "fail", f"git not found {HIDDEN}git", f"install it: brew install git {HIDDEN}brew"),
        ui_world.check("version", "warn", f"0.12.0 installed, the vault expects 0.13.0 {HIDDEN}version"), ui_world.check("host", "ok", f"listed {HIDDEN}listed")])
    shop = shop_session(vault).save(home / ".claude")
    _bind(vault, SHOP, shop)
    page_world.subagent(shop, "a1", code / "Shop-Site", reads=[code / "Shop-Site/specs/board.md"], call="toolu_look")
    work = next((home / f".claude-{ACCOUNT}/projects").glob("*/*.jsonl"))
    reads_elsewhere(log := Goes(work, last_said(work), 0), vault, home, 50_000)
    log.go_on()
    (home / f".claude/{HIDDEN}rules.md").write_text("Speak plainly.\n", encoding="utf-8")
    looks_around(home)
    for path in home.glob(".claude*/projects/**/*.jsonl"):
        mark(path)
    for config in (".claude", ".claude-acme"):
        path = home / config / "settings.json"
        held = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        path.write_text(json.dumps({**held, "permissions": {"deny": ["mcp__weather", "Bash(rm:*)", "Read(~/.keys/**)"]}}, indent=2), encoding="utf-8")
    for path in [*vault.rglob("*.md"), *home.rglob("*.md")]:
        os.utime(path, (page_world.NOTES_AT, page_world.NOTES_AT))
    _stand_ins(here / "bin")
    with_machines(root, vault, doors, host)
    page_world.git(vault, "add", "-A")
    page_world.git(vault, "commit", "-qm", "more notes", at=page_world.NOTES_AT)
    page_world.git(vault, "push", "-q")
    here.rename(root / "w0")


def _stand_ins(folder: Path) -> None:
    answer = json.dumps({"type": "result", "is_error": False, "result": page_world.CONTEXT.format(vault=folder.parent / "my-vault", code=folder.parent / "code")})
    (folder / "context.json").write_text(answer, encoding="utf-8")
    for name, text in (("claude", '#!/bin/sh\nexec cat "${0%/*}/context.json"\n'), ("t3", T3)):
        (folder / name).unlink(missing_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
        (folder / name).chmod(0o755)
    for left in folder.glob("fake*.py"):
        left.unlink()
    for name in ("t3-said", "t3-sent", "t3-group"):
        (folder / name).mkdir()
    Groups(folder, dict.fromkeys(THREADS), {}, []).write()
    os.environ["T3CODE_CLI_PATH"] = str(folder / "t3")


def again(root: Path) -> Path:
    """The world as it was built, at its place. Returns the vault."""
    here = root / "w"
    if here.exists():
        for path in here.rglob("*"):
            if not path.is_symlink() and path.stat().st_mode & 0o600 != 0o600:
                path.chmod(0o700)
        shutil.rmtree(here)
    shutil.copytree(root / "w0", here, symlinks=True)
    return here / "my-vault"
