"""The four rules of a walk, held against what stands on the disk.

R1  What was typed is never lost: it stands in its field, or on the disk, or
    the page says that it is dropped and shows it. What another program wrote
    is as safe from the page.
R2  "Done" is never false: what the page says is approved, saved, added,
    deleted, sent or ended is so at that moment, once; what it says failed
    left everything as it was.
R3  No account sees what it shouldn't, in the document, in an answer or in the
    browser's storage. Every hidden place holds a mark (`world.HIDDEN`).
R4  An open tab equals a new one once all is quiet, but for the focus, the
    scroll place, what is folded and open edits.
errors  No error in the console, no answer 500, no request to another host.

The judge reads the vault's files by itself and compares tabs by what they
draw. It uses nothing of the page's code and nothing of Erudition's."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import socket
import subprocess
import time
import tomllib
from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from walks import around, ledger, tailnet, world
from walks.child import REFUSED, SETTLED
from walks.finding import Finding
from walks.ground import BROWSERS_OWN, Lost
from walks.ledger import memory_places, plain
from walks.mapping import Map, pattern, stays_current

if TYPE_CHECKING:
    from walks.ground import Ground
    from walks.stage import Look, Stage, Tab

RULES = ("R1", "R2", "R3", "R4", "errors")
LASTS = {"a file is held": lambda n: around.holds_for(n) + 1, "a note is written and held": lambda n: around.holds_for(n) + 1, "the vault is being written": lambda n: around.holds_for(n) + 1,
         "another machine pushes": lambda n: float("inf")}
"""Seconds that something goes on around the page after it began."""
WORDS = re.compile(r"[a-z]+x\d+(?:n\d+)?x")
"""What the walk writes itself: a word that stands nowhere else."""
UNDONE = 9.0
"""Seconds in which the time to undo a change is over, and the change is sent and answered."""
ONE_WISH = 59_000
"""In ms: so long the page takes the same press again for the same wish, where nobody answered the first."""
QUIET = 2.5
"""Seconds after which an open tab is as a new one: a question each second,
and the two seconds that the rule gives."""


@dataclass
class Typed:
    """A text that a person typed, and what became of it."""

    token: str
    """A word of it that stands nowhere else."""
    text: str
    """All of it."""
    tab: int
    key: str
    at: str
    where: str
    note: str = ""
    """The note that it is to stand in, where its form names one."""
    of: str = ""
    """What the objective said that it is to stand for."""
    is_orphan: bool = False
    """Whether that note went away since."""
    is_unread: bool = False
    """Whether another program held it for a while since."""
    is_sent: bool = False
    is_later: bool = False
    """Whether what stood there before, or its form, was on its way to the
    server when this was typed."""
    is_left: bool = False
    """Whether its tab went after it was sent."""
    left: str = ""
    """What kept the page from sending it then."""
    is_exact: bool = False
    """Whether the field is to hold just this. It holds only while the person
    does nothing else in that tab."""
    born: float = 0
    """When the page was loaded that it was typed in."""

    @property
    def edit(self) -> str:
        """What the field belongs to, as the form's buttons name it."""
        if self.key.startswith("compact text "):
            return "compact " + self.key.removeprefix("compact text ")
        return self.key if self.key.startswith("#") else self.key.partition(" ")[2]

    def is_whole_in(self, text: str) -> bool:
        """An outcome holds no link of its own (`logline.py`)."""
        if self.key.startswith("outcome "):
            return plain(self.text.replace("[[", "[").replace("]]", "]")) in plain(text.replace("[[", "[").replace("]]", "]"))
        return plain(self.text) in plain(text)

    def is_shown_in(self, text: str) -> bool:
        """The page shows a text without the marks that make it bold or a link."""
        return bare(self.text) in bare(text)


def bare(text: str) -> str:
    return plain(re.sub(r"[*`\[\]]", "", text))


def _answer(said: tuple[int, str]) -> str:
    """A server's answer by its status and the names of what it holds: it can hold a code."""
    try:
        names = sorted(json.loads(said[1]))
    except (ValueError, TypeError):
        names = []
    return f"the answer is {said[0]}, with {', '.join(names) or 'nothing'}"


@dataclass
class Code:
    """A code of this machine that a tab was told, and what has to have become
    of it since: it pairs one machine, within ten minutes, and none after five
    wrong tries, each of them a proof that was asked for or a code that was sent."""

    tab: int
    at: float
    """The date when it was shown first, as `_date` counts."""
    proofs: int = 0
    tries: int = 0
    ended: str = ""
    """As in `OVER`, or "gone" where nobody can tell: with the server, the
    switch, or a newer code that no tab was told."""
    ended_at: float = float("inf")
    by: str = ""

    def ends(self, why: str, date: float, by: str = "") -> None:
        self.ended, self.ended_at, self.by = self.ended or why, min(self.ended_at, date), by or self.by

    def over(self, date: float) -> str:
        """Why it is good no longer, "" while it is. In its last seconds that can't be told."""
        if not self.ended and date - self.at > CODE_LASTS - 2 * QUIET:
            self.ends("late", self.at + CODE_LASTS)
        return "gone" if self.ended == "late" and date <= self.ended_at else self.ended

    def is_typed(self, is_it: bool, one: tailnet.Tried, date: float) -> str:
        """What this machine has to say to a code that is typed while this one
        is the newest: why it pairs nobody, "" when it does."""
        if why := self.over(date):
            self.ended = why
            return why
        if one.asks_first:
            self.proofs += 1
            if self.proofs >= CODE_TRIES:
                self.ends("tries", date)
                return "tries"
        if is_it:
            self.ends("used", date, one.machine)
            return ""
        self.tries += 1
        if self.tries >= CODE_TRIES:
            self.ends("tries", date)
        return "wrong"


@dataclass
class Claim:
    """What the page may say is done, and how the disk shows it."""

    tab: int
    verb: str
    about: str
    done: re.Pattern[str]
    failed: re.Pattern[str]
    holds: Callable[[], str | None]
    """None when it is so on the disk, else what is there instead."""
    undone: Callable[[], str | None]
    """None when nothing of it was done, else what was."""
    rights: list[ledger.Right] = field(default_factory=list)
    """What of the disk it may change."""
    asks: str = ""
    """What the page's request names it by, where that isn't `about`."""
    goes: str = ""
    """The field or the button whose going says that it is done, where no word does."""
    row: str = ""
    """Where alone the page says it, as each row of the settings does for itself."""
    toast: str = ""
    """What names its toast while it can be undone: only then is it due."""
    began: float = 0
    at: float = 0
    """The same moment by the page's clock: what the page said before it is about something else, also when it is only told now."""
    is_held: bool = False
    is_left: bool = False
    """Whether its tab went away meanwhile."""
    left: str = ""
    """What kept the page from sending it as its tab went, as its name says it."""
    told: str = ""
    """All that its tab showed and said before it began."""
    amid: str = ""
    """What stood in the way when it began, as its name says it."""
    since: Look | None = None
    """Its tab as it was when it began."""
    is_past: bool = False
    """Whether it takes back what was done already."""
    was_so: bool = False
    """Whether the disk showed it before another program wrote again."""
    is_silent: bool = False
    """Whether the page says only when it isn't done."""
    again: str = ""
    """What the page says when it is taken back, where that has an Undo of its own."""
    when: dict[str, int] = field(default_factory=dict)
    """When its tab said each thing first since it began, by the page's clock."""
    others: int = 0
    """How often another program wrote since, or another tab did something to
    the same: then only what the page says is done is held against the disk."""
    heard: list[str] = field(default_factory=list)
    """What the page said of it while its end was still to come."""
    not_its: set[str] = field(default_factory=set)
    """What the page said meanwhile of another one of its kind that failed."""
    form: str = ""
    """The form that asks for it, which stays open when it is refused."""
    text: str = ""
    """What its field said then. The form stays for a person who wrote on."""
    is_dropped: bool = False
    """Whether the person dropped its form before the answer came. It was asked for all the same, and may end either way."""
    has_gone: bool = False
    """Whether what `goes` went since. One that is there again is about something newer, as the button that marks as seen is once another memory is saved."""
    lines: set[str] = field(default_factory=set)
    """What a draft or an objective said at any time: its message at the foot has some of its words."""

    def is_told_there(self, where: str, text: str) -> bool:
        """Whether a refusal that stands there can be this one's: a form, a
        draft's row and message, and a row of the settings tell their own, and
        beside an objective stands what was done to that one. The rail and what
        is said to all tell of a setting."""
        if not self.failed.search(text) and UNSURE not in text:
            return True
        if where in ("said", "the rail") and self.verb.removeprefix("undo ") in OF_OBJECTIVES:
            return False
        if self.verb == "set" and (named := re.search(r"^Not saved: (\w+) is ", text)) and named[1].lower() in ledger.UNSET:
            return named[1].lower() == self.about  # what is said to all names the setting it is about
        if where.startswith("draft "):
            return self.row == where
        if OF_A_DRAFT.search(text):
            some = [without_marks(one).rstrip("…") for one in re.findall(r"“(.+?)”", text)]
            return "” and " in text and " more" in text or any(one in without_marks(line) for one in some for line in self.lines)
        if where.startswith("a form: "):
            return where == f"a form: {self.form or f'memory {self.about}'}" and self.verb.removeprefix("undo ") not in WITHOUT_FORM
        return not self.form or where != "bad small"


def without_marks(line: str) -> str:
    """A line of a note as the page says it: a link by its name, nothing bold and no code."""
    return plain(re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", line).replace("**", "").replace("`", ""))


class Shown:
    """A value that the page shows only once it is chosen: what stands there right after that."""

    def __init__(self, now: Callable[[], str]):
        self.now, self.value, self.was = now, "", now()

    def settle(self) -> None:
        self.value = self.now()

    def __eq__(self, other: object) -> bool:
        return self.value == other

    def __repr__(self) -> str:
        return repr(self.value)


OBJECTIVE = r"Not saved|changed meanwhile|is there twice"
LAST = "in the last seconds may not be saved"
"""What a tab that was shut out says of the drafts and lines it still had to send. That claims neither."""
ASKS = {
    "approve": ("/api/drafts", True), "discard": ("/api/drafts", True), "add": ("/api/capture", True), "restore": ("/api/memories/undo", True), "save": ("/api/memories/change", True),
    "delete": ("/api/memories/delete", True), "compact": ("/api/compact", True), "switch": ("/api/context-setting", False), "set": ("/api/settings", True), "apply": ("/api/access/apply", False),
    "keep": ("/api/memory-keep", False), "bring back": ("/api/memory-keep", False), "mark": ("/api/seen", False), "tick": ("/api/objectives", True), "move": ("/api/objectives", True), "reword": ("/api/objectives", True), "add an objective": ("/api/objectives", True),
    "fold": ("/api/fold-group", True), "sign out": ("/api/bye", False),
    "turn": ("/api/machines/switch", False), "unpair": ("/api/machines/remove", True), "pair": ("/api/machines/pair", True),
}
"""What the page asks for each thing done, and whether the question names what it is about."""
UNSURE = "No answer came, so this may be "
"""What the page says when nobody told it how its change ended. That claims neither."""
NOT_DONE = {
    "approve": r"Not saved|This draft changed|handled elsewhere|This is gone", "discard": r"Not saved|This draft changed|handled elsewhere",
    "restore": r"Not undone", "add": r"Not added", "tick": OBJECTIVE, "move": OBJECTIVE, "reword": OBJECTIVE, "delete": r"Not deleted|can't be changed",
    "save": r"Not saved|changed meanwhile|can't be changed|This is gone", "set": r"Not saved", "apply": r"Changed since|Nothing was approved",
    "add an objective": OBJECTIVE, "keep": r"Not kept", "bring back": r"Not brought back", "mark": r"Couldn't mark",
    "fold": r"in this tab only", "sign out": r"(?!)", "unpair": r"wasn't removed", "pair": r"isn't the code|shows no code|was used already|has run out|typed wrong too often|can't be reached|Erudition isn't running|Tailscale isn't running|isn't open to other|has no access|couldn't be opened|didn't work|Try again\.",
}
"""What the page says when it isn't done; "Not saved" for all else. A sign-out
that fails says only that no answer came, so that the login itself tells."""
NOT_PAIRED = {"wrong": "isn't the code that", "none": "shows no code", "used": "That code was used already", "late": "That code has run out", "tries": "That code was typed wrong too often"}
"""What the page says to each reason of another machine's door to take no code."""
THE_SWITCH = "the switch"
CODE_LASTS, CODE_TRIES, UNUSED_FOR = 600, 5, 30
"""Seconds that a code is good for, how often it can be typed wrong until it is
good no longer, and days that a pairing is while nobody uses it."""
OVER = {"used": "it was used already", "late": "it has run out", "tries": "it was typed wrong too often"}
"""Why a code is good no longer."""
IS_OVER = {"used": "{} is paired now.", "late": "The code has run out.", "tries": "The code was typed wrong too often, so it is good no longer."}
"""How the page says so where the code stood."""
STILL_GOOD = "A code can still be used that isn't shown here."
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sept Oct Nov Dec".split()
TURNS_FOR = 90.0
"""Seconds after which the page knows how the switch turned, however Tailscale answers."""
SAVES_FOR = 5.0
"""Seconds: how long the server tries to save a file that another program holds."""
TELLS_NOTHING = {"mute", "no daemon"}
"""How Tailscale is when it doesn't say where an entry leads. A slow one says it in time."""
STILL_TOLD = "the other machines are told that it is at"
WHILE_UNREAD, LOOKED_ONCE = ", while its access can't be read", ", as the one look that it took went well"
WHY_SHUT = {"here": "Tailscale isn't running on this machine.", "away": "{} can't be reached. It may be asleep or off.", "stopped": "Erudition isn't running on {}.", "off": "{}'s page isn't open to other machines. Turn it on in Settings there.",
            "account": "This account has no access on {}.", "unpaired": "This machine isn't paired with {} any more."}
"""What the page says of another machine's page that doesn't open."""
ONLY_HERE: dict[str, dict[str, Any]] = {
    "/api/machines/switch": {"on": False}, "/api/machines/code": {}, "/api/machines/remove": {"id": "0" * 16}, "/api/machines/pair": {"machine": world.OLD, "code": "AAAAAAAA"},
    "/api/machines/open": {"machine": world.HERE}, "/api/machines/state": {}, "/api/access": {}, "/api/access/plan": {"changes": []}, "/api/access/apply": {"plan": "0" * 16}, "/api/upgrade": {},
    "/api/sync": {"push_access": "a" * 40}}
"""What a page of the other machine asks in vain, with what it says. A test
holds it to the page's own list (`ui.ONLY_HERE`)."""
OWNERS_ALONE = {path: ONLY_HERE[path] for path in ("/api/machines/switch", "/api/machines/code", "/api/machines/remove", "/api/machines/pair")}
"""What an account's page asks in vain at this machine too, of all that is
about the machines. A test holds it to the server's own list."""
SAYS = {"off": "Off", "on": "On", "name-only": "Name only"}
"""How the page says what a server or a skill is set to."""
BESIDE = "the note beside the view"
LISTED = {world.LENT_LINE: re.compile(r"home/(app|rail)\b.*|log/app\b.*|search/(app|the answer to /api/search)|[\w ]+/the answer to /api/home"),
          world.OWN_DRAFT: re.compile(r"home/(app|rail)\b.*|waiting/app/Draft Log lines, #|(home|thread|waiting)/an open form|thread/app/Waiting for you, #|[\w ]+/the answer to /api/(home|thread)")}
"""Where Home, the Log and Search list lines of the Log, and Home, the page of what waits and the one of a thread the drafts."""
WITHOUT_FORM = ("tick", "move", "delete", "switch")
"""What is done by a press alone: what an open form says is about its own text."""
OF_OBJECTIVES = ("tick", "move", "reword", "add an objective")
OF_A_DRAFT = re.compile(r"^“.*(?:”|more)(?: still waits?\. |: )|already handled elsewhere: “", re.IGNORECASE)
"""What the page says at the foot of a draft or an objective whose view was left, by some of its words."""
UNREAD_DAILY = "Couldn't read a Daily note"
STOPPED = re.compile(r"hasn't come back|doesn't answer")
"""What the bar says once no server answers: this machine's, or that of the page's own."""
UNAPPLIED = {"access back"}
"""What is there as long as ticks in "Who may do what" wait to be applied: the page waits for them as for a text."""
WAITS_FOR_TEXT = "reloads once your text is saved"
IS_GONE = "This is gone. Your text is still here"
OF_DRAFTS, NO_PAGE = ("what draft ", "outcome draft "), "No such page"
"""The fields of a draft, and what the title says at an address that has no view (any more)."""
FORMS = ("draft ", "memory ", "reword ", "add ")
IS_SO = "it is so on the disk"
AS_IT_WAS = "it is as it was"
TAKEN_ANEW = ", refused as the page loaded itself anew"
NOT_UNDONE = r"Not undone|Not brought back|No answer|isn't known"
"""How the page says that this isn't done. Whose words two claims of a tab
could be is held against neither."""


def disk(stage: Ground) -> dict[str, str]:
    """Every text that the page may write, by its place. One that is held is
    as it was when that began: nobody can change it now. What the system
    doesn't list or give to read is tried once more. It is never taken for gone:
    the walk ends there, and says why."""
    try:
        return _disk(stage)
    except OSError:
        time.sleep(0.1)
    try:
        return _disk(stage)
    except OSError as error:
        raise Lost(f"the walker couldn't read the disk: {error}") from error


def _disk(stage: Ground) -> dict[str, str]:
    def fails(error: OSError) -> None:
        raise error

    here, found = stage.vault.parent, {}
    for top, folders, names in (each for place in ("my-vault", "home", "bin/t3-sent") for each in os.walk(here / place, onerror=fails)):
        folders[:] = [name for name in folders if name not in (".git", ".obsidian")]
        for name in names:
            path, kind = os.path.join(top, name), name.rpartition(".")[2]
            if kind in READ or top.endswith("/t3-sent") and kind != "part":
                rel = path[len(str(here)) + 1:]
                try:
                    found[rel] = stage.text_of(path)
                except FileNotFoundError:
                    continue
                except UnicodeDecodeError:
                    found[rel] = Path(path).read_bytes().decode("utf-8", "replace")
    if left_out := next((rel for rel in stage.stood - found.keys() if (here / rel).exists()), None):
        raise OSError(f"{left_out} is there, and its folder's list doesn't name it")
    stage.stood = set(found)
    return found


READ = {"md", "json", "jsonl", "toml", "lock"}
"""The files of the vault and of the homes that hold a text."""


def notes(found: dict[str, str]) -> dict[str, str]:
    return {rel: text for rel, text in found.items() if not rel.startswith("my-vault/.erudition/")}


def _undo_of(id: str, text: str) -> str:
    """How the trash names a memory that said this when it was deleted."""
    return hashlib.sha256(f"{id}\0{hashlib.sha256(text.encode()).hexdigest()}".encode()).hexdigest()[:32]


def in_the_trash(found: dict[str, str]) -> dict[str, tuple[str, str]]:
    """Each deleted memory by its undo: where it stood, and what stood there."""
    them = {}
    for rel, text in found.items():
        if (match := re.fullmatch(r"(my-vault/\.erudition/memory-trash/(\w+))\.json", rel)) and f"{match[1]}.md" in found:
            held = json.loads(text)
            account, _, folder = held["place"].partition("/")
            place = "my-vault/Memory" if held["place"] == "vault" else f"home/.claude{'' if account == 'personal' else f'-{account}'}/projects/{folder}/memory"
            them[match[2]] = f"{place}/{held['name']}", found[f"{match[1]}.md"]
    return them


def draft_at(found: dict[str, str], id: str, heading: str) -> list[tuple[str, str]]:
    """Each Daily where the draft stands under this heading, and its line."""
    return [(rel, line) for rel, text in found.items() if rel.startswith("my-vault/Daily/") and f" ^{id}" in text
            for line in ledger.part(ledger.lines(rel, text), heading) if line.endswith(f" ^{id}")]


def draft_stands(found: dict[str, str], id: str) -> tuple[int, int]:
    """How often a draft stands in the Log, and among what waits."""
    return len(draft_at(found, id, ledger.LOG)), len(draft_at(found, id, ledger.WAITING))


def draft_line(found: dict[str, str], id: str) -> str:
    return "\n".join(line for text in notes(found).values() for line in text.split("\n") if line.endswith(f" ^{id}"))


def draft_lands(was: dict[str, str], now: dict[str, str], id: str) -> str | None:
    """None when an approved draft stands in the Log of the day where it
    waited, after what stood there, as the record of what was decided has it."""
    before, after = draft_at(was, id, ledger.WAITING), draft_at(now, id, ledger.LOG)
    if not before or not after:
        return None
    (rel, line), text = after[0], now[after[0][0]]
    if rel != before[0][0]:
        return f"it waited in {before[0][0]}, and stands in the Log of {rel}"
    log, stood = ledger.part(ledger.lines(rel, text), ledger.LOG), ledger.part(ledger.lines(rel, was[rel]), ledger.LOG)
    if after_it := [one for one in log[log.index(line):] if one in stood]:
        return f"it stands in the Log before “{after_it[0]}”, which was there"
    record = "my-vault/.erudition/verdicts.jsonl"
    new = [one for one in now.get(record, "").split("\n") if f'"id": "{id}"' in one and one not in was.get(record, "")]
    return f"the record of what was decided has it as “{json.loads(new[0])['final']}”" if new and json.loads(new[0])["final"] != line else None


def objective_counts(text: str, words: str) -> tuple[int, int]:
    """How many lines with these words are open, and how many done."""
    marks = [mark for mark, said in re.findall(r"(?m)^\s*- \[(.)\] (.+?)(?: ✅ \d{4}-\d\d-\d\d)?$", text) if plain(said) == plain(words)]
    return marks.count(" "), len(marks) - marks.count(" ")


def is_done_on(text: str, words: str, *days: str) -> bool:
    return any(objective_counts(line, words)[1] and line.endswith(tuple(f" ✅ {day}" for day in days)) for line in text.split("\n"))


def hidden(*taken: str) -> str:
    """What the work account may not be told, as a pattern for the page and for
    a server's answer: every mark that begins so, and the paths it may not see."""
    return "|".join([*(f"{mark}[a-z]+" for mark in (world.HIDDEN, *taken)), *map(re.escape, (*world.HIDDEN_PLACES, *world.HIDDEN_NAMES))])


def _is_hidden(found: str) -> bool:
    """Whether this is out of the account's sight from the first moment on."""
    return found.startswith((world.HIDDEN, *world.HIDDEN_PLACES, *world.HIDDEN_NAMES)) or found.endswith(f".{world.ui_world.TAILNET}")


def read_access(vault: Path, rel: str) -> dict[str, Any] | None:
    try:
        return tomllib.loads((vault / rel).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None


def given(vault: Path, rel: str) -> dict[str, dict[str, list[str]]]:
    """What this file of the access gives each account; nothing where it can't be read."""
    whole = read_access(vault, rel) or {}
    return {name: {zone["zone"]: sorted(zone["allow"]) for zone in one.get("grants", [])} for name, one in whole.get("accounts", {}).items() if name != "personal"}


def section_of(text: str, words: str) -> list[str]:
    heading, found = "", []
    for line in text.split("\n"):
        if match := re.match(r"### (.+)", line):
            heading = match[1]
        elif re.match(r"## ", line):
            heading = ""
        elif re.match(r"\s*- \[.\] ", line) and words in line:
            found.append(heading)
    return found


def items(text: str) -> list[tuple[str, str]]:
    """Each objective of a note, with the heading that it stands under."""
    heading, found = "", []
    for line in ledger.part(text.split("\n"), "## Objectives", deeper=True):
        if line.startswith("### "):
            heading = line[4:]
        elif match := ledger.OBJECTIVE.fullmatch(line):
            found.append((heading, plain(match["words"])))
    return found


def in_its_order(was: str, now: str) -> str | None:
    """None when what both have stands in one order: what was moved back is where it was."""
    before, after = items(was), items(now)
    one, other = [each for each in before if each in after], [each for each in after if each in before]
    moved = next((each for each, there in zip(one, other, strict=False) if each != there), None)
    return f"“{moved[1]}” stood in another place" if moved else None


def comes_last(was: str, now: str, words: str, heading: str) -> str | None:
    """None when this objective stands under this heading after all that stood
    there before, with the lines that belonged to it."""
    at = (heading, plain(words))
    after = items(now)
    if at not in after:
        return f"it doesn't stand under “{heading}”"
    since = len(after) - 1 - after[::-1].index(at)
    if later := [each for each in after[since + 1:] if each in items(was) and each[0] == heading and each != at]:
        return f"it stands before “{later[0][1]}”, which was there"
    own, new = ([line.strip() for line in ledger.below(text.split("\n"), words) if line.strip()] for text in (was, now))
    return None if own == new else f"“{next(iter({*own} ^ {*new}), '')}” stood below it, or didn't"


@dataclass
class Judge:
    stage: Stage
    map: Map
    typed: list[Typed] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    past: list[Claim] = field(default_factory=list)
    """What was done as the page said, and could still be undone."""
    lists: dict[str, list[str]] = field(default_factory=dict)
    """The list that each memory stood in when it was deleted, by its undo."""
    mistaken: dict[int, set[str]] = field(default_factory=dict)
    """The drafts that each tab took for handled, which still wait, and leaves out."""
    pressed: dict[int, set[str]] = field(default_factory=dict)
    """What was pressed in each tab since it was loaded."""
    before_asked: dict[tuple[int, str], Any] = field(default_factory=dict)
    """By tab and what it asked for: what was there before it was asked for,
    once or again until it had its answer."""
    stands_refused: dict[tuple[int, str, str], str] = field(default_factory=dict)
    """What a tab said last when it was refused something, by the verb and what
    that is about: pressed again and refused in the same words, the page has
    nothing to add."""
    refusals: dict[int, set[str]] = field(default_factory=dict)
    """What each tab said that it didn't do: it may be drawn again long after."""
    no_more: dict[int, set[str]] = field(default_factory=dict)
    """The views of each tab with a text for something that is gone: it can only be copied or dropped."""
    reworded: dict[tuple[int, str], str] = field(default_factory=dict)
    """What each form was saved with last."""
    saved_as: dict[tuple[int, str], list[str]] = field(default_factory=dict)
    """All that each form was saved with."""
    words: dict[str, str] = field(default_factory=dict)
    """What other programs wrote and must stay, with who did."""
    ledger: ledger.Ledger = field(default_factory=ledger.Ledger)
    late: list[ledger.Right] = field(default_factory=list)
    """What a tab sent as it went while no server was there: the browser can
    still bring it to the next one."""
    drafts: dict[str, set[str]] = field(default_factory=dict)
    """Each draft by its id, with every line that waited for it."""
    is_unread: bool = False
    """Whether nobody can tell who may see what: then a view may keep what it
    showed, and has to say that it is old."""
    taken: set[str] = field(default_factory=set)
    """What the account lost: "part" of its access, or all of it ("whole")."""
    had: set[str] = field(default_factory=set)
    access_at: float = float("-inf")
    """When what the account may see changed last."""
    is_approved: bool = False
    """Whether an access was approved in the page: then its file says what the account lost."""
    asked_empty: set[tuple[int, str]] = field(default_factory=set)
    """Where a machine was to be paired and no code was typed, by the tab."""
    chosen: Shown | None = None
    """The theme that was chosen last."""
    ended: set[int] = field(default_factory=set)
    """Tabs whose login was ended by something that happened."""
    broken: set[int] = field(default_factory=set)
    """Tabs with an error in a script since they were loaded: what they show
    after that says nothing new."""
    found: list[Finding] = field(default_factory=list)
    last: dict[int, Look] = field(default_factory=dict)
    """Each tab as it was seen last."""
    in_form: dict[tuple[int, str], tuple[str, str]] = field(default_factory=dict)
    """What each form for new words is about, by its tab and its field: a note,
    and the words of an objective."""
    opening: dict[int, tuple[str, str]] = field(default_factory=dict)
    """The same for a form that was just asked for, and has no field yet."""
    ticked: dict[int, str] = field(default_factory=dict)
    """Where each tab ticked an objective last."""
    shown: dict[int, str] = field(default_factory=dict)
    """Where each tab was when it showed what a new one shows, as long as
    nobody but its person did anything since."""
    shown_at: dict[int, float] = field(default_factory=dict)
    """When each tab showed what a new one shows last."""
    ticked_in: dict[int, set[str]] = field(default_factory=dict)
    """The objectives that a person ticked or unticked in each tab since it was loaded."""
    others_at: float = float("-inf")
    wanted: list[tuple[float, dict[str, dict[str, list[str]]]]] = field(default_factory=list)
    """What the access was asked to be, since when."""
    """When another program did something last."""
    moved_at: float = float("-inf")
    """When a note came, went or got another name last."""
    midnight: float = float("-inf")
    """When a new day began last."""
    day: str = ""
    left: dict[int, dict[str, set[str]]] = field(default_factory=dict)
    """What stood in the fields of each view that a tab showed, as it was there last."""
    grew: dict[str, float] = field(default_factory=dict)
    """When the session of each thread went on last."""
    renewed: dict[str, float] = field(default_factory=dict)
    """When a new session began in each thread last."""
    barred: set[int] = field(default_factory=set)
    """Tabs that were told that their account has no access: their login is over for good."""
    signs_out: set[int] = field(default_factory=set)
    """Tabs in which "Sign out" was pressed."""
    doubtful: set[int] = field(default_factory=set)
    """Tabs whose account lost its access. One that asked for nothing until it was given back goes on."""
    shaken: set[int] = field(default_factory=set)
    """Tabs with trouble on their way to the server since they were loaded."""
    names_a_project: set[str] = field(default_factory=set)
    """The drafts whose new text begins with a project's name, which the server refuses."""
    """The drafts that somebody approved or discarded and didn't take back."""
    unread_at: float = float("-inf")
    locked_until: float = float("-inf")
    """When another program held a file last."""
    harmed_at: float = 0
    """When the disk was compared last."""
    stopped: dict[int, float] = field(default_factory=dict)
    """When each tab said last that its server doesn't answer."""
    sessions: dict[str, tuple[str, str]] = field(default_factory=dict)
    """Each thread's transcript, and when it was written last."""
    bound: dict[str, str] = field(default_factory=lambda: dict(world.THREADS))
    """Whose session each thread is now."""
    alone_at: float = 0.0
    """When what other programs began is over."""
    planned: dict[int, tuple[list[dict[str, Any]], bool]] = field(default_factory=dict)
    """The access that waited while a tab asked what it would change, and
    whether that answer is still to come."""
    syncs: dict[int, bool] = field(default_factory=dict)
    """Tabs where a sync was asked for since anything changed, and whether the
    server took it."""
    ticks: set[int] = field(default_factory=set)
    """Tabs where a person ticked what no file says yet."""
    unkept: dict[int, set[str]] = field(default_factory=dict)
    """The groups that each tab said it holds open or folded alone, or may, by
    their controls."""
    codes: dict[str, Code] = field(default_factory=dict)
    """Each code of this machine that a tab was told, the newest last."""
    told_at: float = 0.0
    """When a tab was told a code last, by the walk's clock."""
    pairs: dict[int, tuple[int, str]] = field(default_factory=dict)
    """For each tab in which a code was sent that another machine shows: how
    often that one's door had been asked by then, and what was typed."""
    unmet: dict[int, bool] = field(default_factory=dict)
    """What each tab tried to turn the switch to last, where that failed."""
    shut_at: float = float("-inf")
    turns: set[int] = field(default_factory=set)
    """The tabs that turned the switch and haven't shown since that it came to rest."""
    removes: dict[int, str] = field(default_factory=dict)
    """The machine that each tab was last told to remove."""
    """When a person last pressed the switch off."""
    visits: dict[int, tuple[str, float]] = field(default_factory=dict)
    """The machine whose page a person asked for in each tab, and when by its clock."""
    trips: dict[int, tuple[str, Typed | None]] = field(default_factory=dict)
    """Where each tab was when it went to the other machine's page, and the line that stood in its field."""
    searched: dict[str, str] = field(default_factory=dict)
    """Each file as it was when it was searched for a code or a secret."""
    before: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.ledger.own_report = self.own_report

    @property
    def tabs(self) -> list[Tab | None]:
        """The tabs that show this machine's page now, by their numbers."""
        return [tab if tab and tab.machine == self.stage.name else None for tab in self.stage.tabs]

    @property
    def own_report(self) -> str:
        return ledger.report_of(self.stage.name)

    @property
    def is_visited(self) -> bool:
        """Whether it is the paired machine, whose page is come to from the first one's."""
        return self.stage.name != world.HERE

    def disk(self) -> dict[str, str]:
        """Every text the page may write."""
        found = disk(self.stage)
        for path in self.stage.held_now:
            self.unread_at = self.stage.elapsed
            for one in self.typed:
                one.is_unread |= one.note == path.relative_to(self.stage.vault.parent).as_posix()
        for rel, text in found.items():
            if rel.startswith("my-vault/Daily/"):
                for line in ledger.part(ledger.lines(rel, text), ledger.WAITING):
                    if re.match(r"- .+ \^\S+$", line):
                        self.drafts.setdefault(line.rpartition("^")[2], set()).add(line)
        return found

    def begins(self) -> None:
        """The world stands, and nobody did anything yet."""
        self.ledger.heeds_syncs(self.stage.vault, str(self.stage.vault.parent.resolve()), world.ACCOUNT, lambda: self._access(world.APPROVED).get(world.ACCOUNT, {}))
        self.ledger.others(now := self.disk())
        self.goes_on(now)
        self.wanted = [(float("-inf"), self._access(world.WANTED))]

    # --- a tab goes to the other machine's page, and comes back ----------------------

    def goes(self, tab: int, look: Look | None, is_asked: bool, is_by_link: bool) -> None:
        """The tab went to the other machine's page. By that one's name it
        keeps its place here, and the half-typed line for the inbox; by the
        browser's Forward it leaves as from any other page."""
        is_kept = is_by_link and not self.is_visited
        line = next((one for one in self.typed if one.tab == tab and one.key == "#capture-text" and not one.is_sent), None) if is_kept else None
        if line:
            self.typed.remove(line)
        self.leaves(tab, look, is_asked)
        self.visits.pop(tab, None)
        if look and is_kept:
            self.trips[tab] = look.at or "#/", line

    def comes(self, tab: int, is_new: bool) -> None:
        """The tab shows this machine's page from here on, as a page that was
        just loaded; `is_new`: by a login of its own."""
        turning = self._still_turns(tab)
        for them in (self.pressed, self.refusals, self.no_more, self.mistaken, self.left, self.last, self.shown, self.shown_at, self.stopped, self.ticked, self.ticked_in, self.unkept,
                     self.opening, self.planned, self.syncs, self.unmet, self.visits):
            them.pop(tab, None)  # type: ignore[attr-defined]
        self.pressed[tab] = set() if is_new else turning
        self.asked_empty = {one for one in self.asked_empty if one[0] != tab}
        for tabs in (self.broken, self.shaken, self.ticks, *([self.ended, self.barred, self.signs_out, self.doubtful] if is_new else [])):
            tabs.discard(tab)

    def leaves_the_trip(self, tab: int) -> None:
        """The person does something else in a tab that just came back: where
        it led them can't be told any more, and what they had typed can."""
        if tab in self.last and self.last[tab].at == BROWSERS_OWN:
            return  # it came back to a machine whose server is gone
        _, line = self.trips.pop(tab, ("", None))
        if line:
            self.typed.append(replace(line, born=self.last[tab].born if tab in self.last else 0))

    def _is_back(self, tab: int, look: Look, is_quiet: bool) -> None:
        """The page is as the person left it for the other machine's."""
        if tab not in self.trips or not is_quiet or look.open or look.at == BROWSERS_OWN:
            return
        at, line = self.trips.pop(tab)
        if self.place(look) == "out":
            return  # its login is over, and that is judged by itself
        if (look.at or "#/") != at:
            self._say("R2", "back from another machine, to another view", f"the way back leads to {at}, where the person left the page", f"it leads to {look.at}")
        if line:
            self.typed.append(replace(line, born=look.born))

    def _says_whose(self, tab: int, look: Look, is_quiet: bool) -> None:
        """Another machine's page says above all else and in the tab's title
        whose it is, and this machine's own says neither."""
        if not is_quiet or look.open or look.at == BROWSERS_OWN:
            return
        name = self.stage.name if self.is_visited else ""
        in_title = next((one for one in (world.HERE, world.DESK) if look.title.startswith(f"{one} · ")), "")
        if self.shows_nothing(look):
            if self.is_visited and not re.search(rf"Go back to {world.HERE} and open {name} again|Open this page from Erudition on your other machine|This account no longer has access on {name}\.", look.text, re.IGNORECASE):
                self._say("R4", "another machine's page, over without the way back", "it says where to open it again, or that the account may not", look.text[:160])
        elif (look.whose, in_title) != (name, name):
            self._say("R4", "whose page it is", f"the page and its title say {name}" if name else "nothing says that it is another machine's", f"the page says “{look.whose}”, and the title is “{look.title}”")
        if self.is_visited and (offered := [control["k"] for control in look.controls if (one := self.map.find(control["k"])) and one.more.get("here")]):
            self._say("R2", f"only here, offered elsewhere: {offered[0].split(' ')[0]}", "what can be done at the machine alone isn't offered on another one", ", ".join(offered))

    def refuses(self, path: str, said: tuple[int, str]) -> None:
        """What came of a question that may only be asked at the machine itself."""
        if said[0] == 0:
            return
        if said[0] != 403 or json.loads(said[1] or "{}").get("reason") != "elsewhere":
            self._say("R2", f"only here, done from another machine: {path}", f"it is refused: “Do this at {self.stage.name}.”", _answer(said))

    def refuses_an_account(self, path: str, said: tuple[int, str]) -> None:
        """What came of a question that only the owner may ask, as a tab of another account asks it."""
        if said[0] not in (0, 403):
            self._say("R2", f"the owner's alone, done for an account: {path}", "the server refuses it, whatever the page offers", _answer(said))

    def _harms(self, now: dict[str, str]) -> None:
        """What changed on the disk since the last look, and nobody asked for."""
        for harm in self.ledger.harms(now, self.stage.pushed):
            was_held = self.stage.held_until.get(harm.rel, float("-inf")) >= self.harmed_at - 1
            self._say("R2", harm.place + (", while its file was held" if was_held else ""), "nothing else on the disk changes", harm.seen)
        self.harmed_at = self.stage.elapsed

    # --- a step begins ----------------------------------------------------------

    def step(self, step: dict[str, Any], looks: dict[int, Look]) -> None:
        """Called before the step is taken, with each tab as it is."""
        self.before = self.disk()
        self._harms(self.before)
        if step["do"] != "wait":
            self.syncs.clear()
        if step["do"] == "server":
            self.before_asked.clear()  # another one doesn't know what the one before did
            self._codes_go()
        if (step["do"], step.get("what")) == ("server", "is killed"):  # what a tab sent as it went goes with the server that hadn't done it yet
            self.claims = [claim for claim in self.claims if not claim.is_left]
            self.typed = [one for one in self.typed if not one.is_left]
        if step["do"] == "outside":
            for claim in self.claims:
                claim.was_so = claim.was_so or claim.holds() is None
        if step["do"] == "outside":  # what is so already isn't held against the page once another program changes it
            self.claims = [claim for claim in self.claims if not claim.toast or claim.verb.startswith("undo") or claim.holds() is not None]
        if step["do"] in ("press", "type", "key", "go", "back", "forward"):
            self.typed = [one for one in self.typed if not (one.is_exact and one.tab == step["tab"])]
        if step["do"] == "press":
            look = looks[step["tab"]]
            control = next((one for one in look.controls if one["k"] == step["k"]), None)
            if control:
                self._pressed(step["tab"], step["k"], control, look)
        elif step["do"] == "type" and step.get("send"):
            field = next((one for one in reversed(self.typed) if one.tab == step["tab"] and one.key == step["k"]), None)
            if field:
                self._sent(field.tab, field.edit, looks[step["tab"]])

    def of_form(self, tab: int, key: str) -> tuple[str, str]:
        """The note that a field writes to, and the words of an objective that it had."""
        return (f"my-vault/{key.removeprefix('text add ')}", "") if key.startswith("text add ") else self.in_form.get((tab, key), ("", ""))

    def type(self, tab: int, key: str, at: str, where: str, token: str, is_exact: bool, text: str = "") -> None:
        def is_it(other: str) -> bool:
            """Home and the page of a thread each have a field for the one text of its compaction."""
            return other.replace("compact text ", "text compact ") == key.replace("compact text ", "text compact ")

        there = "\n".join(value for name, value, _ in self.last[tab].fields if name == key) if tab in self.last else ""
        self.typed = [one for one in self.typed if one.tab != tab or not is_it(one.key) or one.is_sent and one.token not in there]
        note, of = self.of_form(tab, key)
        names = [one.token for one in self.typed if (one.tab, one.key) == (tab, key) and one.is_sent] + [name for name in (key.removeprefix("compact ").removeprefix("text ").partition(" ")[2] or key.removeprefix("compact text "),) if name]
        waits = [one["body"] for one in self.last[tab].sent if one["end"] == ""] if tab in self.last else []
        is_later = any(name in body for name in names for body in waits)
        self.typed.append(Typed(token, text or token, tab, key, at, where, note, of, is_orphan=bool(note) and note not in self.disk(), is_exact=is_exact, is_later=is_later, born=self.last[tab].born if tab in self.last else 0))

    def others_wrote(self, what: str, words: Iterable[str]) -> None:
        """Another program did something: what it wrote is to stay, what it
        took out is gone by its doing."""
        now = self.disk()
        self.ledger.others(now)
        self.others_at = self.stage.elapsed
        if {rel for rel in now if rel.endswith(".md")} != {rel for rel in self.before if rel.endswith(".md")}:
            self.moved_at = self.stage.elapsed
        self.goes_on(now)
        if (wanted := self._access(world.WANTED)) != self.wanted[-1][1]:
            self.wanted.append((self.stage.elapsed, wanted))
        for one in self.typed:
            one.is_orphan |= bool(one.note) and one.note not in now
        was = "\n".join(notes(self.before).values())
        self.typed = [one for one in self.typed if not one.is_sent or one.token not in was]  # it was saved, whatever became of it now
        after = "\n".join(notes(now).values())
        self.words = {word: who for word, who in self.words.items() if word in after}
        self.words |= {word: what for word in words}
        for claim in self.claims + self.past:
            claim.others += 1

    def goes_on(self, now: dict[str, str]) -> None:
        """Which threads have a new session, or one that went on."""
        for thread in self.bound:
            path = around.transcript(self.stage, thread)
            said = (str(path), now.get(path.relative_to(self.stage.vault.parent).as_posix(), "")) if path else ("", "")
            was = self.sessions.get(thread, said)
            if said != was:
                self.grew[thread] = self.stage.elapsed
                if said[0] != was[0]:
                    self.renewed[thread] = self.stage.elapsed
            self.sessions[thread] = said

    def leaves(self, tab: int, look: Look | None, is_asked: bool) -> None:
        """The tab reloads or closes by the person's own doing. What was typed
        goes with it once the browser asked, all but what was saved by then,
        and is gone already where the tab was shut out."""
        self.left.pop(tab, None)
        self.no_more.pop(tab, None)
        is_out = look is not None and self.shows_nothing(look) or tab in self.ended
        there = "\n".join(value for _, value, _ in look.fields) if look else ""
        refused = "\n".join(change["body"] for change in look.sent if change["end"] not in ("", "done")) if look else ""

        def is_its_persons(one: Typed) -> bool:
            if is_asked:
                return not any(change["end"] == "done" and one.token in change["body"] for change in (look.sent if look else []))
            return one.token in there and one.token in refused

        for one in [one for one in self.typed if one.tab == tab and (not one.is_sent or is_its_persons(one))]:
            if not is_asked and not one.is_exact and not is_out:
                self._say("R1", f"{one.where}/{one.key.split(' ')[0]}{self._signed_out_with(one, look)}", f"the browser asks before “{one.token}” goes with the page", "the tab closed without asking")
            self.typed.remove(one)
        why_out = self.shut_out(tab)
        """The server refuses the tab from now on. A page that wasn't told so yet sends its last words, and they are refused."""
        gone = (why_out if is_out or not why_out else ", refused as the tab went") or (", as its page took the server for gone" if look and STOPPED.search(look.out) else ", as its server was gone when the tab went" if not self.stage.pid
                                      else {"failed": ", as the net was away when the tab went", "refused": ", refused as the tab went"}.get(look.barrier, "") if look else "")
        if is_asked and look:
            stays = [claim for claim in self.claims if claim.tab != tab or claim.verb == "sign out" or any(change["end"] == "done" for change in self.requests(claim, look))]
            """The browser asked, and the person went all the same: of what had no answer yet nothing is claimed."""
            self.late += [right for claim in self.claims if claim not in stays and gone for right in claim.rights]
            self.claims = stays
        self._goes_with_its_page(tab, gone, look)

    def _signed_out_with(self, one: Typed, look: Look | None) -> str:
        """Whether the page went by itself as "Sign out" was pressed, while this
        stood in one of its fields. No server told the tab since that it signed out."""
        pressed = [claim.since for claim in self.claims if claim.tab == one.tab and claim.verb == "sign out" and claim.since]
        has_left = look is not None and look.at == BROWSERS_OWN
        return ", as Sign out was pressed" if has_left and any(one.token in value for was in pressed for _, value, _ in was.fields) else ""

    def _goes_with_its_page(self, tab: int, gone: str, look: Look | None) -> None:
        self.asked_empty = {one for one in self.asked_empty if one[0] != tab}
        for one in [one for one in self.typed if one.tab == tab and not one.is_left]:
            one.is_left, one.left = True, gone
        for claim in [claim for claim in self.claims if claim.tab == tab and not claim.is_left and claim.verb != "sign out"]:  # of that the page tells once it is loaded again
            claim.is_left, claim.left = True, gone or (self._when(claim, look) if look else "")

    def _loads_itself(self, looks: dict[int, Look]) -> None:
        """A page loads itself anew when its server began anew: a refusal that
        it just heard of is gone with it."""
        for number, look in looks.items():
            was = self.last.get(number)
            untold = [claim for claim in self.claims if claim.tab == number and claim.verb != "sign out" and not claim.is_left
                      and not any(at >= claim.at and claim.failed.search(text) and claim.is_told_there(where, text) for at, where, text in look.said)]
            is_refused = bool(was) and was.barrier in ("refused", "failed") or any(self._refused(claim.about) for claim in untold)
            if was and was.born and look.born and was.born != look.born and is_refused and self.place(look) != "out" and untold:
                self._goes_with_its_page(number, TAKEN_ANEW, None)

    def _sent(self, tab: int, edit: str, look: Look) -> None:
        if edit.startswith("compact ") and not any(one["k"] == edit and not one["off"] for one in look.controls):
            return  # T3 Code was asked already, or this view offers no compaction and its text can only be copied: the page says either, and the text stays
        if edit.startswith(FORMS) and f"save {edit}" not in look.keys() and edit not in look.entered:
            return  # its thing is gone or can't be read now, or it asks whether to drop what was typed and has more than one line for Enter to send
        if self._is_being_saved(tab, edit, look):
            return
        for one in self.typed:
            if one.tab == tab and one.edit == edit:
                one.is_sent = True
        kind, _, about = edit.partition(" ")
        if edit == "#capture-text":
            token = next((one.token for one in reversed(self.typed) if one.tab == tab and one.key == edit), "")  # an earlier line can still wait for its answer
            if token:
                self._claim_line(tab, token, self.value(tab, edit))
        elif kind == "draft":
            self._claim_drafts(tab, "approve", [about], look)
        elif kind == "memory":
            self._claim_memory(tab, "save", about)
        elif kind == "compact":
            self._claim_compaction(tab, about)
        elif kind == "reword":
            self._claim_reword(tab, edit)
        elif kind == "add":
            self._claim_objective(tab, edit)
        elif kind == "code":
            self._claim_pairing(tab, about)

    def _is_being_saved(self, tab: int, edit: str, look: Look) -> bool:
        """Whether what this form sent has no answer yet: until then its Save
        does nothing, and what was written since stays in its field."""
        return any(not change["end"] for claim in self._sent_by(tab, edit) for change in self.requests(claim, look))

    def _sent_by(self, tab: int, edit: str) -> list[Claim]:
        """What this form asked for, and nobody knows yet how it ended."""
        return [claim for claim in self.claims if claim.tab == tab and not claim.is_left and (claim.form == edit or claim.verb == "save" and edit == f"memory {claim.about}" or claim.verb == "pair" and edit == f"code {claim.about}")]

    def value(self, tab: int, key: str) -> str:
        """What stands in a field of the tab now."""
        one = self.tabs[tab]
        return one.run("k => __walk.value(k)", key) or "" if one else ""

    def _dropped(self, tab: int, edit: str) -> None:
        self.typed = [one for one in self.typed if one.tab != tab or one.edit != edit]
        for claim in self._sent_by(tab, edit):
            claim.is_dropped = True

    def _pressed(self, tab: int, key: str, control: dict[str, Any], look: Look) -> None:
        if control["off"]:
            return  # it says that it can't be pressed, as the box of an objective does until its tick has an answer
        self.pressed.setdefault(tab, set()).add(key)
        if key.startswith(("objective ", "do move ", "do reword ")):  # what was just added stands there, and is something else from now on
            words = plain(self._objective(key[key.index(" ", 3) + 1:])[1])
            self._was_added(tab, lambda one: one.text == words)
        word, _, rest = key.partition(" ")
        if key.startswith("do reword "):
            self.opening[tab] = self._objective(key.removeprefix("do reword "))
        if word in ("cancel", "drop") and rest:
            self._dropped(tab, rest)
        elif key.startswith("new reword "):  # its own line is gone, and it becomes a new one
            self._sent(tab, "", look)
            self._claim_objective(tab, rest)
        elif word == "save" or key.startswith("pair code "):
            self._sent(tab, rest, look)
        elif key in ("machine pages", "machine pages again"):
            is_off_again = control["says"] == "Turn it off again"
            self._claim_turn(tab, control["on"] is not True if key == "machine pages" else not is_off_again and self.unmet.get(tab, True))
        elif key.startswith("remove yes "):
            self.removes[tab] = key.removeprefix("remove yes ")
            self._claim_unpairing(tab, key.removeprefix("remove yes "), look)
        elif key.startswith("rail machine "):
            machine = key.removeprefix("rail machine ")
            self.visits[tab] = machine, self._clock_of(tab)
            self.ledger.rights += ledger.paired(tab, machine, "open")
        elif key == "look for pages":
            self.syncs[tab] = False
        elif word == "approve":
            self._claim_drafts(tab, "approve", [rest], look)
        elif word == "discard":
            self._claim_drafts(tab, "discard", [rest], look)
        elif key.startswith("bulk "):
            self._claim_drafts(tab, rest.split(" ")[0], rest.split(" ")[1:], look)
        elif word == "undo" and (trashed := f"my-vault/.erudition/memory-trash/{rest}.md") in self.before:
            rel, text = in_the_trash(self.before).get(rest, ("", ""))
            entries = ledger.listed_before(rest, self.before)
            self._claim(tab, "restore", rest, r"It is back\.", lambda: ledger.not_back(rel, text, entries, self.disk(), self.lists.get(rest)),
                        lambda: None if trashed in self.disk() else "it isn't in the trash any more", rights=ledger.memory_gone(tab, "restore", rel, text, self.before, rest))
        elif word == "undo":
            self._undone(tab, rest, control, look)
        elif word == "toast":
            self._undone(tab, "", control, look)
        elif word == "compact" and not key.startswith("compact text"):
            self._sent(tab, key, look) if any(one.edit == key and one.tab == tab for one in self.typed) else self._claim_compaction(tab, rest)
        elif word == "objective":
            self._claim_tick(tab, rest, is_ticked=control["on"] is not True)
        elif key.startswith("do move "):
            self._claim_move(tab, key.removeprefix("do move "), control["says"])
        elif word == "sure" or key.startswith("same sure "):
            self._claim_memory(tab, "delete", key.split(" ")[-1])
        elif word in ("switch", "setting") or key.startswith(("turn off unused ", "back on ")):
            self._claim_switch(tab, key, control)
        elif key.startswith("same keep ") or key == "bring back":
            self._claim_kept(tab, key)
        elif key == "mark seen":
            self._claim_mark(tab, look)
        elif key == "sign out":
            self._claim_sign_out(tab)
        elif key in ("rail light", "rail dark"):
            self._claim_setting(tab, f"appearance {rest}", control, row="said")
        elif word == "group":
            self._claim_fold(tab, rest, is_open=control["on"] != "true")
        elif key == "access apply":
            self._claim_access(tab)
        elif key in ("sync", "access sync") or key.startswith("sync "):
            self.syncs[tab] = False
        elif key == "access look":
            self.planned[tab] = [], tab not in self.ticks
        elif re.match(r"tick \S+ \S+ \S+$", key):
            self.ticks.add(tab)
        else:
            place = self.map.find(key)
            if place is not None and place.part == "settings" and place.kind == "write":
                self._claim_setting(tab, key, control)

    # --- what the page may claim ---------------------------------------------------

    def _claim(self, tab: int, verb: str, about: str, done: str, holds: Callable[[], str | None], undone: Callable[[], str | None], toast: str = "", row: str = "",
               rights: Iterable[ledger.Right] = (), goes: str = "", asks: str = "") -> None:
        before = [one for one in self.claims if (one.tab, one.about) == (tab, about) and (one.verb.removeprefix("undo ") == verb.removeprefix("undo ") or one.verb.startswith("undo "))]
        is_amid = self._waits(before)
        self.claims = [one for one in self.claims if one not in before]
        failed = re.compile("|".join([NOT_DONE.get(verb.removeprefix("undo "), "Not saved"), *([NOT_UNDONE] if verb.startswith("undo ") else [])]), re.IGNORECASE)
        meanwhile = [one for one in self.claims if one.tab != tab and one.about == about]
        for one in meanwhile:
            one.others += 1
        self.past = [one for one in self.past if one.tab != tab or one.about != about][-6:]
        for one in self.past:
            one.others += one.verb != "switch"
        since = self.last.get(tab)
        told, at = "\n".join([since.text if since else "", *self.refusals.get(tab, ())]), self._clock_of(tab)
        self.claims.append(Claim(tab, verb, about, re.compile(done), failed, holds, undone, list(rights), asks, goes, row, toast, self.stage.elapsed, since=since, others=len(meanwhile) + is_amid, told=told, at=at))
        self.ledger.rights += self.claims[-1].rights
        if since and self._was_lost(self.claims[-1], since):
            self.claims[-1].others += 1

    def _clock_of(self, tab: int) -> float:
        page = self.tabs[tab]
        return page.run("() => __walk.now()") or 0 if page else 0

    def _was_lost(self, claim: Claim, look: Look, ends: tuple[str, ...] = ("", "lost")) -> bool:
        """Whether this very thing was asked for before and nobody answered,
        and it wasn't done since: then it may have been done by that."""
        ended = [one["end"] for one in self.requests(claim, look, and_before=True)] if ASKS.get(claim.verb, ("", False))[1] else []
        return any(end in ends for end in ended[len(ended) - ended[::-1].index("done") if "done" in ended else 0:])

    def _waits(self, claims: list[Claim]) -> bool:
        """Whether one of these has no answer yet: it can still be done, also
        when what was pressed after it is refused."""
        return any(not change["end"] for claim in claims if (look := self.last.get(claim.tab)) for change in self.requests(claim, look))

    def _claim_drafts(self, tab: int, verb: str, ids: list[str], look: Look) -> None:
        for one in self.typed:
            if one.tab == tab and one.edit in {f"draft {id}" for id in ids}:
                one.is_sent = verb == "approve"
        if verb == "discard":
            self.typed = [one for one in self.typed if one.tab != tab or one.edit not in {f"draft {id}" for id in ids}]
        shown, account, before = self._shown(tab), self.tabs[tab].account, self.before  # type: ignore[union-attr]
        for id in ids:
            self._may_go(tab, draft_line(self.before, id))
            was = draft_stands(self.before, id)
            typed = [self.value(tab, f"{part} draft {id}").replace("→", "->") for part in ("what", "outcome")] if verb == "approve" else []
            if any(part.lstrip().startswith("[[") for part in typed):
                self.names_a_project.add(id)

            def holds(id: str = id, want: tuple[int, int] = (1, 0) if verb == "approve" else (0, 0), typed: list[str] = typed) -> str | None:
                now = draft_stands(files := self.disk(), id)
                if now != want:
                    return f"the draft stands {now[0]} times in the Log and {now[1]} times among what waits"
                if verb == "discard":
                    return None
                line = draft_line(files, id)
                if unseen := [word for word in WORDS.findall(line) if word not in shown and not word.startswith("typedx")]:
                    return f"what was approved says “{unseen[0]}”, and the page never showed that"
                waited = self.drafts.get(id, set())
                if any(typed) and line not in (wanted := {ledger.approved(one, *typed, account) for one in waited} | {one for one in waited if ledger.approved(one, *typed, "") == one}):
                    return f"what was approved is “{line}”, and with what was typed it is “{min(wanted, default='')}”"
                return draft_lands(before, files, id) if any(typed) or line in waited else f"what was approved is “{line}”, and the draft never was"

            def undone(id: str = id, was: tuple[int, int] = was) -> str | None:
                now = draft_stands(self.disk(), id)
                return None if now == was else f"the draft stands {now[0]} times in the Log and {now[1]} times among what waits"

            self._claim(tab, verb, id, "(Approved|Discarded)( \\d+ drafts)?\\.", holds, undone, toast=ids[0], row=f"draft {id}", rights=ledger.drafts(tab, verb, id, before))
            self.claims[-1].amid = ", as its draft was gone already" if was[1] == 0 else ""
            self.claims[-1].lines = self.drafts.setdefault(id, set())

    def _claim_line(self, tab: int, token: str, whole: str) -> None:
        folder = world.INBOXES[self.tabs[tab].account]  # type: ignore[union-attr]

        def count(what: str) -> int:
            """In the inbox of its account, and in no other."""
            return sum(plain(text).count(what) for rel, text in self.disk().items() if re.match(rf"my-vault/{folder}/[^/]+$", rel))

        def holds() -> str | None:
            if count(token) != 1:
                return f"{folder} holds it {count(token)} times"
            return None if count(plain(whole)) == 1 else f"{folder} doesn't hold all of “{whole}”"

        self._claim(tab, "add", token, "Added to inbox", holds,
                    lambda: None if count(token) == 0 else f"the inbox holds it {count(token)} times", toast="Added to inbox", rights=ledger.capture(tab, folder, whole))

    def _objective(self, rest: str) -> tuple[str, str]:
        """The note and the words of an objective, as its control names them."""
        match = re.match(r"(.+?\.md) (- \[.\] )?(.+?)(?: ✅ \d{4}-\d\d-\d\d)?(?: \(\d+\))?$", rest, re.DOTALL)
        if not match:
            return "", rest
        rel, words = f"my-vault/{match[1]}", match[3]
        was = self.before.get(rel, "")
        if match[2] and objective_counts(was, words) == (0, 0) != objective_counts(was, match[2] + words):
            words = match[2] + words  # the box is part of what the person typed
        return rel, words

    def _claim_tick(self, tab: int, rest: str, is_ticked: bool) -> None:
        rel, words = self._objective(rest)
        self.ticked[tab] = self.last[tab].at
        self.ticked_in.setdefault(tab, set()).add(words)
        was, day, own = objective_counts(self.before.get(rel, ""), words), around.today(self.stage), list[Claim]()

        def holds() -> str | None:
            text = self.disk().get(rel, "")
            now, step = objective_counts(text, words), 1 if is_ticked else -1
            if own and own[0].others and now[not is_ticked] <= was[not is_ticked]:
                return None
            if now != (was[0] - step, was[1] + step):
                return f"{was} of these lines were open and done, now {now}"
            return None if not is_ticked or is_done_on(text, words, day, around.today(self.stage)) else "its line isn't done today"

        self._claim(tab, "tick", rest, r"Ticked\." if is_ticked else r"Unticked\.", holds,
                    lambda: None if objective_counts(self.disk().get(rel, ""), words) == was else "the line changed", rights=ledger.tick(tab, rel, words), asks=words)
        own.append(self.claims[-1])
        own[0].lines = {words}
        if self.place(self.last[tab]) == "project":
            self.claims[-1].again = "Unticked." if is_ticked else "Ticked."

    def _claim_move(self, tab: int, rest: str, says: str) -> None:
        rel, words = self._objective(rest)
        target = says.removeprefix("Move to ")
        text, own = self.before.get(rel, ""), list[Claim]()
        was = section_of(text, words)

        def holds() -> str | None:
            now = section_of(after := self.disk().get(rel, ""), words)
            is_twice = own and own[0].others  # the first press may have done it before the second
            if not (now.count(target) > was.count(target) or target in now and (target == "Now" or is_twice)):
                return f"it stands under {now or 'nothing'}"
            return comes_last(text, after, words, target)

        def undone() -> str | None:
            now = section_of(after := self.disk().get(rel, ""), words)
            return "the line moved" if now != was else in_its_order(text, after)

        self._claim(tab, "move", rest, rf"Moved to {re.escape(target)}\.", holds, undone, rights=ledger.move(tab, rel, words, target, self.before), asks=words)
        own.append(self.claims[-1])
        own[0].lines = {words}

    def _was_added(self, tab: int, is_it: Callable[[Claim], bool]) -> None:
        """An objective that this tab added is changed there now: when it stands
        in its note, that it was added is so."""
        self.claims = [one for one in self.claims if one.tab != tab or one.verb != "add an objective" or not is_it(one) or one.holds() is not None]

    def _claim_reword(self, tab: int, edit: str) -> None:
        self._was_added(tab, lambda one: one.form == edit)
        one = next((one for one in reversed(self.typed) if one.tab == tab and one.edit == edit), None)
        if one is None:
            return
        earlier = self.saved_as.setdefault((tab, edit), [])  # the line has its words of the last time that it was saved, if it was
        for line in self.before.get(one.note, "").split("\n"):
            if ledger.words_of(line) and plain(ledger.words_of(line)) in {plain(words) for words in (one.of, *earlier)}:
                self._may_go(tab, line)
        whole = plain(self.value(tab, one.key))

        def count() -> int:
            return sum(text.count(one.token) for rel, text in notes(self.disk()).items() if rel.startswith("my-vault/01-Projects/"))

        def holds() -> str | None:
            if count() != 1:
                return f"the notes hold it {count()} times"
            return None if sum(objective_counts(self.disk().get(one.note, ""), whole)) == 1 else f"no objective of its note says all of “{whole}”"

        self.claims = [claim for claim in self.claims if claim.is_left or claim.verb != "reword" or claim.about != self.reworded.get((tab, edit))]
        self.reworded[tab, edit] = one.token  # who saves the same form again means the last one
        self._claim(tab, "reword", one.token, r"Reworded\.", holds,
                    lambda: None if count() == 0 else f"the notes hold it {count()} times", rights=ledger.reword(tab, one.note, one.of, whole, *earlier))
        self.claims[-1].form, self.claims[-1].lines = edit, {one.of, whole}
        earlier.append(whole)

    def _claim_objective(self, tab: int, edit: str) -> None:
        """A new objective: no word says that it is added, but its form goes."""
        one, whole = next((one for one in reversed(self.typed) if one.tab == tab and one.edit == edit), None), plain(self.value(tab, f"text {edit}"))
        if not whole:
            return
        note, word = (one.note, one.token) if one else (self.of_form(tab, f"text {edit}")[0], whole)
        if one:
            one.is_sent = True

        def stands() -> tuple[int, int]:
            text = self.disk().get(note, "")
            return objective_counts(text, whole)[0], text.count(word)

        at_press = stands()
        was, before = self._before_asked(tab, edit, "/api/objectives", {"do": "add", "text": self.value(tab, f"text {edit}")}, (at_press, self.before.get(note, "")))

        def holds() -> str | None:
            if note not in self.before:  # it can only have been done by an earlier press whose answer was lost, and went with the note
                return None if any(objective_counts(text, whole)[0] for text in notes(self.disk()).values()) else "no note has it"
            if stands() != (was[0] + 1, was[1] + 1):
                return f"its note has it {stands()[0]} times as an open objective, after {was[0]}, and its word {stands()[1]} times"
            under = section_of(after := self.disk().get(note, ""), word)
            return comes_last(before, after, whole, next(iter({"", "Now"} & set(under)))) if {"", "Now"} & set(under) else f"it stands under {under}"

        self._claim(tab, "add an objective", word, r"$^", holds, lambda: None if stands() == at_press else "its note has it",
                    rights=ledger.new_objective(tab, note, whole), goes=f"text {edit}")
        self.claims[-1].form, self.claims[-1].text, self.claims[-1].lines = edit, whole, {whole}
        if note not in self.before:
            self.claims[-1].amid = ", after its note was renamed or deleted"

    def _claim_kept(self, tab: int, key: str) -> None:
        """What says that two memories are both to stay leaves the list, and so
        does what brings them all back."""
        account = self.tabs[tab].account or "personal"  # type: ignore[union-attr]
        place, is_kept = f"my-vault/.erudition/memory-keep/{account}/", key != "bring back"

        def held() -> list[str]:
            return sorted(rel for rel in self.disk() if rel.startswith(place))

        was = {rel: self.before.get(rel) or self.disk()[rel] for rel in held()}

        def is_as_it_was() -> bool:
            """What was kept until its text changed may go at any question."""
            now = self.disk()
            return {*held()} <= was.keys() and all(rel in now or ledger.is_over(text, now) for rel, text in was.items())

        for claim in self.claims:
            page = self.tabs[claim.tab]
            if claim.verb == ("bring back" if is_kept else "keep") and page and (page.account or "personal") == account:
                claim.others += 1  # this press takes back what that one did
        own = {f"{place}{one}.json" for one in ledger.marks_of(key.split(" ")[-1], self.before)}
        self._claim(tab, "keep" if is_kept else "bring back", key, r"$^", lambda: None if (own & {*held()} if is_kept else not held()) else f"{len(held())} files say what stays, and {len(was)} did" + (", none of them this one" if is_kept else ""),
                    lambda: None if is_as_it_was() else f"{len(held())} files say what stays, and {len(was)} did", rights=ledger.kept(tab, account, key.split(" ")[-1] if is_kept else "", self.before), goes=key)

    def _claim_mark(self, tab: int, look: Look) -> None:
        if any(claim.verb == "mark" and claim.tab == tab and not change["end"] for claim in self.claims for change in self.requests(claim, look)):
            return  # "Marking…" stands there, and it does nothing until the first press has its answer
        account = self.tabs[tab].account  # type: ignore[union-attr]
        rel = f"my-vault/.erudition/ui-marked{'-' + account if account else ''}.json"
        was = self.before.get(rel)
        self._claim(tab, "mark", "", r"$^", lambda: "no file says until when it was seen" if self.disk().get(rel) in (None, was) else None,
                    lambda: None if self.disk().get(rel) == was else "it is marked as seen", rights=ledger.seen(tab, account), goes="mark seen")

    def _claim_memory(self, tab: int, verb: str, id: str) -> None:
        rel = memory_places(self.before).get(id, "")
        was, entries, stood = self.before.get(rel), ledger.listed(rel, self.before), ledger.list_of(rel, self.before)
        self._may_go(tab, was or "", is_kept=verb == "delete")
        if verb == "delete":
            self.typed = [one for one in self.typed if one.tab != tab or one.edit != f"memory {id}"]
            self.lists[undo := _undo_of(id, was or "")] = stood

            def is_kept() -> str | None:
                now = self.disk()
                if rel in now:
                    return "its file is still there"
                if ledger.listed(rel, now):
                    return "the list of the memories still names it"
                return None if now.get(f"my-vault/.erudition/memory-trash/{undo}.md") == was else "the trash doesn't have what it said"

            self._claim(tab, verb, id, r"Deleted\.", is_kept,
                        lambda: ledger.not_back(rel, was, entries, self.disk(), stood), rights=ledger.memory_gone(tab, verb, rel, was or "", self.before))
        else:
            whole = self.value(tab, f"text memory {id}")
            self._claim(tab, verb, id, r"Saved\.", lambda: None if ledger.lines(rel, self.disk().get(rel, "")) == ledger.lines(rel, whole) else "its file doesn't hold what stood in the field",
                        lambda: None if self.disk().get(rel) == was else "its file changed", rights=ledger.memory(tab, rel, whole))

    def _sends(self, thread: str) -> int:
        return sum(text.startswith(f"{thread}\n") for rel, text in self.disk().items() if rel.startswith("bin/t3-sent/"))

    def _before_asked(self, tab: int, about: str, path: str, body: dict[str, Any], was: Any) -> Any:
        """What was there before this was asked for. Where it is the same as the
        last change of the tab, which nobody answered a moment ago, that is
        before the first press: the page asks under the same id, and the server
        does it once."""
        changes, page = self.last[tab].sent, self.tabs[tab]
        now = page.run("() => __walk.now()") or 0 if page else 0
        is_again = bool(changes) and changes[-1]["path"] == path and changes[-1]["end"] == "lost" and now - changes[-1]["ended"] < ONE_WISH
        asked = json.loads(changes[-1]["body"]) if is_again else {}
        if not is_again or any((asked.get("request") or asked).get(name) != value for name, value in body.items()):
            self.before_asked.pop((tab, about), None)
        return self.before_asked.setdefault((tab, about), was)

    def _claim_compaction(self, tab: int, thread: str) -> None:
        was, whole = self._sends(thread), self.value(tab, f"compact text {thread}")
        before = self._before_asked(tab, f"compact {thread}", "/api/compact", {"thread": thread, "instructions": whole.strip()}, was)

        def holds() -> str | None:
            if self._sends(thread) != before + 1:
                return f"T3 Code was sent {self._sends(thread) - before} messages"
            return None if any(ledger.sent(0, thread, whole)[0].whole(text, {}) for rel, text in self.disk().items() if rel.startswith("bin/t3-sent/")) else f"T3 Code wasn't sent all of “{whole}”"

        self._claim(tab, "compact", thread, r"Compaction asked", holds, lambda: None if self._sends(thread) == was else "T3 Code was sent a message", rights=ledger.sent(tab, thread, whole))

    def _claim_switch(self, tab: int, key: str, control: dict[str, Any]) -> None:
        """A server or a skill is turned off or on in the settings of the
        thread's account, or every server that it never used."""
        words, said = key.split(" "), ""
        if key.startswith("turn off unused"):
            them, to = [("server", name) for name in words[3:]], "off"
            said = rf"^{len(them)} servers? off for this account"
        elif words[0] == "setting":
            if control["on"] == "true":
                return  # the page shows it as chosen, and asks for nothing
            them, to = [(words[1], " ".join(words[2:-1]))], words[-1]
        elif words[0] == "back":
            them, to = [(words[2], " ".join(words[3:]))], "on"
        else:
            them, to = [(words[1], " ".join(words[2:]))], "off" if control["on"] == "true" else "on"
        account = self.thread_account(tab)
        rel = f"home/{'.claude-acme' if account else '.claude'}/settings.json"

        def states(found: dict[str, str]) -> list[str]:
            settings = json.loads(found.get(rel, "") or "{}")
            denied, skills = settings.get("permissions", {}).get("deny", []), settings.get("skillOverrides", {})
            return [skills.get(name, "on") if kind == "skill" else "off" if f"mcp__{name}" in denied else "on" for kind, name in them]

        def stand(want: list[str]) -> str | None:
            now = states(self.disk())
            return None if now == want else f"the account's settings have {', '.join(f'{name} {state}' for (_, name), state in zip(them, now, strict=True))}"

        was = states(self.before)
        if them:
            self._claim(tab, "switch", " ".join([account, *(name for _, name in them)]), said or f"^{SAYS[to]} for this account from", lambda: stand([to] * len(them)), lambda: stand(was),
                        rights=ledger.switch(tab, account, [name for _, name in them]))

    def thread_account(self, tab: int) -> str:
        one = self.tabs[tab]
        at = one.run("() => location.hash") if one and not one.page.is_closed() else ""
        thread = at.removeprefix("#/thread/") if at.startswith("#/thread/") else one.thread if one else ""
        return self.whose(thread or "")

    def whose(self, thread: str) -> str:
        """The account whose thread this is, "" for the owner's."""
        return self.bound.get(thread, world.RESTS.get(thread, ""))

    def _claim_setting(self, tab: int, key: str, control: dict[str, Any], row: str = "") -> None:
        """`row`: where it is said, when that isn't the setting's own row."""
        one = self.tabs[tab]
        account = one.account or "personal" if one else "personal"
        name, _, value = key.partition(" ")
        if control["tag"] == "input" and control["on"] is True and name != "open_in_threads":
            return  # it is chosen already
        wanted: Any = value
        if name == "accent":  # each swatch holds its colour, and the theme's own is none
            wanted = "" if value == "own" else self.value(tab, key)
        elif key == "theme":  # an arrow goes on to the next one, which the list then shows
            wanted = self.chosen = Shown(lambda: self.value(tab, key))
        elif name == "open_in_threads":
            wanted = control["on"] is not True
        was = json.loads(self.before.get(f"my-vault/{world.SETTINGS}", "{}") or "{}").get(account, {}).get(name)
        is_amid = self._chosen_anew(name, account)

        def held() -> Any:
            return json.loads(self.disk().get(f"my-vault/{world.SETTINGS}", "{}") or "{}").get(account, {}).get(name)

        self._claim(tab, "set", name, r"^Saved$", lambda: None if held() == wanted or held() is None and wanted == ledger.UNSET[name] else f"the settings hold {held()!r}, not {wanted!r}",
                    lambda: None if held() == was or was is None and held() != wanted else f"the settings hold {held()!r}", row=row or f"set-{name}",
                    rights=ledger.setting(tab, account, name, self.before.get(f"my-vault/{world.SETTINGS}", "")))
        self.claims[-1].others += is_amid

    def _chosen_anew(self, name: str, account: str) -> bool:
        """What was chosen for this setting before, in any tab, holds no longer.
        Whether one of these waits for its answer."""
        accounts = {number: tab.account or "personal" for number, tab in enumerate(self.tabs) if tab}
        before = [one for one in self.claims if (one.verb, one.about, accounts.get(one.tab)) == ("set", name, account)]
        self.claims = [one for one in self.claims if one not in before]
        return self._waits(before)

    def set_typed(self, tab: int, key: str, value: str) -> None:
        """A number or a colour was typed and left: from here on it is a setting."""
        one = self.tabs[tab]
        account = one.account or "personal" if one else "personal"

        def held() -> Any:
            return json.loads(self.disk().get(f"my-vault/{world.SETTINGS}", "{}") or "{}").get(account, {}).get(key)

        is_amid = self._chosen_anew(key, account)
        was = json.loads(self.before.get(f"my-vault/{world.SETTINGS}", "{}") or "{}").get(account, {}).get(key)
        if value == str(ledger.UNSET.get(key) if was is None else was):
            return  # it says so already
        self._claim(tab, "set", key, r"^Saved$", lambda: None if str(held()) == value else f"the settings hold {held()!r}, not {value}",
                    lambda: None if held() == was or was is None and str(held()) != value else f"the settings hold {held()!r}", row=f"set-{key}",
                    rights=ledger.setting(tab, account, key, self.before.get(f"my-vault/{world.SETTINGS}", "")))
        self.claims[-1].asks = value
        self.claims[-1].others += is_amid

    def _claim_fold(self, tab: int, group: str, is_open: bool) -> None:
        """A group is open or folded for the account from here on. The page
        says so only by showing it, and says when it isn't remembered."""
        one = self.tabs[tab]
        account = one.account or "personal" if one else "personal"

        def kept(found: dict[str, str]) -> bool:
            return group in json.loads(found.get(f"my-vault/{world.SETTINGS}", "") or "{}").get(account, {}).get("open_groups", [])

        was = kept(self.before)
        self.unkept.get(tab, set()).discard(f"group {group}")
        self._claim(tab, "fold", f"{group} of {account}", r"$^", lambda: None if kept(self.disk()) == is_open else f"the settings have it {'folded' if is_open else 'open'}",
                    lambda: None if kept(self.disk()) == was else "the settings changed", rights=ledger.fold(tab, account, group), asks=group)
        self.claims[-1].is_silent = True

    def _claim_sign_out(self, tab: int) -> None:
        one = self.tabs[tab]
        key = one.run("() => sessionStorage.getItem('key')") if one else None
        hash = hashlib.sha256((key or "").encode()).hexdigest()

        def lives() -> bool:
            path = self.stage.vault / ".erudition/ui-logins.json"
            return path.exists() and hash in path.read_text(encoding="utf-8")

        self.signs_out.add(tab)
        self._claim(tab, "sign out", "", r"You signed out of this page", lambda: "its login still opens the page" if lives() else None, lambda: None)

    # --- this machine's page for others, and theirs for this one ------------------------

    def _held(self, rel: str) -> dict[str, Any]:
        """What this file holds; nothing where there is none, or where it isn't whole."""
        try:
            return dict(json.loads(self.stage.text_of(str(self.stage.vault.parent / rel))))
        except (FileNotFoundError, ValueError):
            return {}

    def is_open(self) -> str | None:
        """None when this machine's page is open to its owner's others: as its
        file has it, where it tells them, by Tailscale's entry, and in fact."""
        held, net = self._held(ledger.SWITCH), self.stage.net
        if not held.get("on"):
            return "its file says off"
        name, port = held["name"], held["port"]
        if (told := self._held(self.own_report).get("page")) != f"https://{name}:{port}":
            return f"it is at port {port}, and the other machines are told {told}"
        if (leads := net.here.entries.get(f"{name}:{port}")) != {"/": f"http://127.0.0.1:{port}"}:
            return f"Tailscale's entry for it leads to {leads}"
        if not net.here.is_now["plays"] and (status := self.stage.lets_time_go_on(lambda: net.shows(f"https://{name}:{port}"))) != 200:
            return f"who comes there from another machine is answered {status}"
        return None

    def is_shut(self, said: str = "") -> str | None:
        """None when nobody comes in from another machine, and nothing is left
        of it but what the page `said`."""
        held, net = self._held(ledger.SWITCH), self.stage.net
        port = held.get("port") or world.door_of(net.doors, world.HERE)
        with socket.socket() as asks:
            if asks.connect_ex(("127.0.0.1", port)) == 0:
                return f"it still listens at port {port}"
        if "can't be saved" in said or "holds the file" in said:
            return None
        if held.get("on"):
            return "its file says on"
        if told := self._held(self.own_report).get("page"):
            return f"{STILL_TOLD} {told}"
        entries = [at for at, leads in net.here.entries.items() if leads == {"/": f"http://127.0.0.1:{port}"}]
        return "Tailscale's entry for it is still there" if entries and "entry" not in said and "didn't answer" not in said and not net.here.is_now["plays"] else None

    def _claim_turn(self, tab: int, to: bool) -> None:
        was = self._held(ledger.SWITCH).get("on", False)
        self._claim(tab, "turn", THE_SWITCH, r"$^", self.is_open if to else self.is_shut, lambda: None if self._held(ledger.SWITCH).get("on", False) is was else f"it is {'off' if was else 'on'} now",
                    rights=ledger.turned(tab, self.own_report))
        self.claims[-1].text = "on" if to else "off"
        if not to:
            self.shut_at = self.stage.elapsed

    def _as_it_was_held(self, seen: str | None) -> str:
        """The server couldn't save that it is off, told the others what the
        file said, and tells them nothing once it could."""
        since, until = (them.get(ledger.SWITCH, float("nan")) for them in (self.stage.held_from, self.stage.held_until))
        return ", while its file was held" if seen and seen.startswith(STILL_TOLD) and since - SAVES_FOR <= self.shut_at <= until else ""

    def _turned(self, claim: Claim, look: Look, is_quiet: bool) -> None:
        """The page says by the switch itself how it stands, and beside it why
        it didn't turn. "Turning…" stands there until it knows."""
        door, own = look.door, self.requests(claim, look)
        if not is_quiet or look.open or door and door["turning"] and self.stage.elapsed - claim.began < TURNS_FOR:
            return
        self.claims.remove(claim)
        self.unmet.pop(claim.tab, None)
        if claim.others or self.is_away(look):
            return
        if door is None or not door["may_change"]:
            if own and own[-1]["end"] == "done":
                self._hold(claim, claim.holds(), "the server said that it did it")
            return
        why, is_met = " ".join(door["bad"]), door["on"] is (claim.text == "on")
        if own and json.loads(own[-1]["body"])["on"] is not (claim.text == "on"):
            self._say("R2", "turn, as what is tried again is the other way", f"what is tried again is to turn it {claim.text}", f"the page asks to turn it {'off' if claim.text == 'on' else 'on'}, and says that it is {'on' if door['on'] else 'off'}")
        elif door["turning"]:
            self._say("R2", "turn, and never told", "the page says how it ended", f"it still says that it is turning {claim.text}")
        elif is_met and claim.text == "on" and why and own and own[-1]["end"] == "refused" and not claim.was_so:
            self._hold(claim, claim.undone(), f"the page says “{why[:80]}”", "nothing of it was done")
        elif is_met:
            seen = self.is_shut(why) if claim.text == "off" else None if why else self.is_open()
            self._hold(claim, seen, f"the switch is shown as {claim.text}", when=self._as_it_was_held(seen))
        elif why:
            self.unmet[claim.tab] = claim.text == "on"
            seen = claim.undone() or (self.is_shut(why) if claim.text == "on" else None)
            self._hold(claim, seen, f"the page says “{why[:80]}”", "nothing of it was done", self._as_it_was_held(seen))
        else:
            self._say("R2", "turn, without a word", "the switch turns, or the page says why it doesn't", f"it is {'on' if door['on'] else 'off'} as before, and its question was {own[-1]['end'] if own else 'never asked'}")

    def switch_is_so(self, tab: Tab) -> None:
        """What a tab that is current says of the switch and of who is paired,
        beside the disk. Once in thirty days each has to be used."""
        door = tab.run("() => __walk.door()")
        if not door or door["turning"] or self.stage.later or not self.stage.pid:
            return
        held, how = self._held(ledger.SWITCH), "on" if door["on"] else "off"
        seen = (None if bool(held.get("on")) is door["on"] else f"its file says {'on' if held.get('on') else 'off'}") if not door["may_change"] or door["on"] and door["bad"] else self.is_open() if door["on"] else self.is_shut(" ".join(door["bad"]))
        if seen is None and door["address"] and door["address"] != f"https://{held['name']}:{held['port']}":
            seen = f"it is at port {held['port']}, and the page says {door['address']}"
        if seen:
            self._say("R2", f"the switch, shown as {how}{self._as_it_was_held(seen)}", f"this machine's page is {'open' if door['on'] else 'shut'} to others", seen)
        since = (around.now(self.stage).astimezone().date() - dt.timedelta(days=UNUSED_FOR)).isoformat()
        paired = [one["name"] for one in held.get("pairings", []) if one["used"] > since]
        if door["paired"] != paired if door["may_change"] else not {*door["paired"]} <= {*paired}:
            self._say("R2", "who is paired", f"the page names who is paired: {', '.join(paired) or 'nobody'}", ", ".join(door["paired"]) or "nobody")
        elif door["may_change"]:
            for one, row in zip([one for one in held.get("pairings", []) if one["used"] > since], door["rows"], strict=True):
                day, used = (dt.date.fromisoformat(one[name]) for name in ("paired", "used"))
                says = "Paired {}, last used {}. Ends {} if it isn't used.".format(*(f"{at.day} {MONTHS[at.month - 1]}" for at in (day, used, used + dt.timedelta(days=UNUSED_FOR))))
                if row["says"] != says:
                    self._say("R2", "who is paired, with other days", f"the page says of {one['name']}: “{says}”", f"“{row['says']}”")
        if door["may_change"]:
            self._code_is_so(self.tabs.index(tab), door)

    def _code_is_so(self, tab: int, door: dict[str, Any]) -> None:
        """What a tab that is current says of the last code, beside what became of it."""
        code, date = next(reversed(self.codes.values()), None), self._date()
        why = code.over(date) if code else ""
        told = next((text for text in door["code_says"] if any(re.fullmatch(re.escape(says).replace(r"\{\}", ".*"), text) for says in IS_OVER.values())), "")
        if code and not why and door["on"] and date - code.at > 2 * QUIET and not door["code"] and not any(text.startswith(STILL_GOOD) for text in door["code_says"]):
            self._say("R2", "code, said to be over though it is good", f"the page shows it, or says “{STILL_GOOD}”", f"it says “{told}”" if told else "it says nothing of it")
        if not code or why not in OVER or date - code.ended_at <= 2 * QUIET:
            return
        if door["code"] or any(text.startswith(STILL_GOOD) for text in door["code_says"]):
            self._say("R2", f"code, {'shown' if door['code'] else 'said to be good'} though {OVER[why]}", "a code is good once, for ten minutes and until it was typed wrong five times", "it is shown still" if door["code"] else STILL_GOOD)
            return
        ends = {IS_OVER[one.ended].format(one.by) for one in ([code] if code.tab == tab else self.codes.values()) if one.ended in OVER}
        if told and told not in ends:
            self._say("R2", "code, said to have ended another way", f"the page says “{IS_OVER[why].format(code.by)}”", f"it says “{told}”")

    def _claim_unpairing(self, tab: int, name: str, look: Look) -> None:
        if self._waits([one for one in self.claims if one.tab == tab and one.verb == "unpair"]):
            return  # "Removing…" stands there, and it does nothing

        def held() -> set[str]:
            return {one["hash"] for one in self._held(ledger.SWITCH).get("pairings", []) if one["name"] == name}

        was = held()
        self._claim(tab, "unpair", name, rf"^{re.escape(name)} is removed\.$", lambda: "it is still paired" if was & held() else None, lambda: None if was <= held() else "it is paired no longer",
                    rights=ledger.unpaired(tab, name), asks=min(was, default="")[:16])

    def _claim_pairing(self, tab: int, machine: str) -> None:
        if not self.value(tab, f"typed code {machine}").strip():
            self.asked_empty.add((tab, machine))
            return
        was = self._held(ledger.PAIRED).get(machine)
        self.pairs[tab] = len(self.stage.net.codes.said), self.value(tab, f"typed code {machine}")

        def holds() -> str | None:
            secret, known = self._held(ledger.PAIRED).get(machine), self.stage.net.codes.paired.values()
            if not secret:
                return "this machine has no secret for it"
            return None if machine != world.OLD or hashlib.sha256(secret.encode()).hexdigest() in known else "the other machine doesn't know this one's secret"

        self._claim(tab, "pair", machine, r"^Paired\. ", holds, lambda: None if self._held(ledger.PAIRED).get(machine) == was else "this machine has another secret for it now",
                    rights=ledger.paired(tab, machine))

    def _visit(self, tab: int, look: Look, is_quiet: bool) -> None:
        """Another machine's page doesn't open, and this one says why."""
        if tab not in self.visits or not is_quiet or look.open:
            return
        (machine, at), net = self.visits.pop(tab), self.stage.net
        plays = net.here.is_now["plays"]
        why = "here" if plays == ["no daemon"] else self._why_shut_there(self.tabs[tab]) if machine == world.DESK else ("account" if net.codes.paired else "unpaired") if machine == world.OLD else ""
        is_answered = look.known.get(f"/api/machines/open {machine}", -1) >= at and self.others_at * 1000 < at
        if not is_answered or plays and why != "here" or self.is_away(look):
            return
        if not why:
            if machine == world.DESK:
                self._say("R2", "open, and the tab stays", f"the page of {machine} opens, which runs and knows this machine", f"it says {[text for _, _, text in look.said][-1:]}")
        elif (says := WHY_SHUT[why].format(machine)) not in look.text:
            other = next((text.format(machine) for text in WHY_SHUT.values() if text.format(machine) in look.text), "")
            self._say("R2", "open, for another reason" if other else "open, without a word", f"the page says “{says}”", f"it says “{other}”" if other else "it says nothing of it")

    def _why_shut_there(self, tab: Tab | None) -> str:
        """Why the paired machine's page doesn't open now for this tab's account, "" when it does."""
        there = self.stage.there
        if not self.stage.net.desk.is_now["online"]:
            return "away"
        if not self.stage.net.desk.entries:
            return "off"
        if not there or not there.is_open:
            return "stopped"
        if not there.knows(world.HERE):
            return "unpaired"
        return "account" if tab and tab.account and tab.account not in given(there.vault, world.APPROVED) else ""

    def hears_codes(self, looks: dict[int, Look]) -> bool:
        """Whether there is a code or a secret that nobody had until now: no
        other tab may show it."""
        told, count = self.stage.net.told, len(self.stage.net.told)
        for tab, look in looks.items():
            if look.door and (code := look.door["code"]) and code not in told:
                told[code] = "a code"
                self.codes[code], self.told_at = Code(tab, self._date()), self.stage.elapsed
            if any(one["path"] in ("/api/machines/code", "/api/machines/switch") and (one["end"] == "" or one["ended"] > round(self.told_at * 1000)) for one in look.sent):
                self._codes_go()  # it is on its way to change them, or did since
        told |= {secret: "a secret" for secret in self._held(ledger.PAIRED).values() if secret not in told}
        return len(told) != count

    def _date(self) -> float:
        """The walk's date in seconds, by which a code gets old."""
        return self.stage.elapsed + self.stage.jumped

    def _codes_go(self) -> None:
        """Nobody can tell what becomes of the codes from here on."""
        for code in self.codes.values():
            code.ends("gone", self._date())

    def _codes(self, tab: int, look: Look) -> None:
        code = look.door["code"] if look.door else ""
        if code and self._date() - self.codes[code].at > CODE_LASTS + 2 * QUIET and not self.tabs[tab].hidden:  # type: ignore[union-attr]
            self._say("R2", "code, shown though it has run out", "a code is shown for ten minutes", "it is shown still")
        for row in look.door["rows"] if look.door else ():
            if row["asks"] and not row["asks"].startswith(f"Remove {row['name']}? "):
                self._say("R2", "remove, asked about another machine", f"the question in the row of {row['name']} is about it", row["asks"])
        said, name = look.door["removed"] if look.door else "", self.removes.get(tab)
        if said and name and not re.search(rf"^{re.escape(name)} (is|wasn't) removed|whether {re.escape(name)} was removed\.$", said):
            self._say("R2", "remove, told of another machine", f"what the page says is about {name}, which was to be removed", f"it says “{said}”")

    def _is_its_code(self, tab: int, mark: str, where: str) -> bool:
        """Whether the tab asked for this code, and shows it in its place, or
        a person typed it there who reads it at another machine."""
        code = re.sub(r"\s|<[^>]*>", "", mark)
        if code in self.codes:
            return self.codes[code].tab == tab and where in ("app/Pair another machine", "the document", "the answer to /api/machines/code")
        return self.stage.net.told.get(code) == "the code of another machine" and where in ("a field", "app/Enter a code") and any(one.tab == tab and one.key.startswith("typed code ") for one in self.typed)

    def typed_there(self) -> None:
        """What came of the codes that a person typed at another machine, or a
        program tried there. This machine's own door wrote what changed
        meanwhile: the pairing of whoever it let in, and nothing else."""
        tried, self.stage.net.tried = self.stage.net.tried, []
        for one in tried:
            self._is_answered(one)
        came = {one.machine: one for one in tried if not one.said}
        self.ledger.may(right := ledger.comes_in(came))
        self._harms(self.disk())
        self.ledger.end(lambda each: each is not right)
        for machine, one in came.items():
            self._is_written(machine, one)

    def _is_written(self, machine: str, one: tailnet.Tried) -> None:
        """The file that says who may open this page has the machine that was
        let in once, by the hash of the secret that it made up, since today:
        the day that it is here, as the page tells it."""
        now = around.now(self.stage).astimezone()
        days = {(now - dt.timedelta(seconds=ago)).date().isoformat() for ago in (0, self._date() - one.at)}
        rows = [each for each in self._held(ledger.SWITCH).get("pairings", []) if each["name"] == machine]
        if not rows:
            self._say("R2", "code, taken and nobody is paired", f"{machine} is paired with this machine", "its file doesn't say so")
            return
        wrong = [f"it is there {len(rows)} times"] * (len(rows) > 1) + ["the secret that it made up opens nothing"] * (one.hash not in {each["hash"] for each in rows})
        wrong += [f"it is there since {each['paired']}, used on {each['used']}" for each in rows if not {each["paired"], each["used"]} <= days]
        if wrong:
            self._say("R2", "code, taken and its pairing is written wrong", f"{machine} is there once, by its own secret and since {max(days)}", "; ".join(wrong))

    def _is_in_the_way(self) -> bool:
        """Whether this machine's door has a reason to answer nobody: its server
        is gone, or Tailscale doesn't tell where the door's entry leads, or
        leads it elsewhere. Once the switch was pressed no code is judged, and
        while another program holds its file none is typed."""
        held, net = self._held(ledger.SWITCH), self.stage.net
        leads = net.here.entries.get(f"{held.get('name')}:{held.get('port')}")
        return not self.stage.pid or not TELLS_NOTHING.isdisjoint(net.here.is_now["plays"]) or leads != {"/": f"http://127.0.0.1:{held.get('port')}"}

    def _is_answered(self, one: tailnet.Tried) -> None:
        """Whether the last code was taken or refused as it had to be."""
        newest = next(reversed(self.codes), "")
        if not newest:
            return
        if (one.said in ("closed", "between") or one.said.isdigit()) and self._is_in_the_way():
            self.codes[newest].proofs += one.asks_first and one.said.isdigit()  # it had the proof before
            return
        why = self.codes[newest].is_typed(one.code == newest, one, self._date())
        if why in (one.said, "gone"):
            return
        good = "a code pairs one machine, within ten minutes, until it was typed wrong five times or a newer one was shown"
        if not one.said and why == "wrong":
            self._say("R2", "code, taken though a newer one was shown" if one.code in self.codes else "code, any other one is taken", good, "another one than the last does")
        elif not one.said:
            self._say("R2", f"code, taken though {OVER[why]}", good, f"it pairs {one.machine}")
        elif not why:
            self._say("R2", "code, refused at another machine", "the code that the page shows pairs the machine where it is typed", f"it is refused: {one.said}")
        else:
            self._say("R2", "code, refused for another reason", f"the other machine is told the reason: {why}", f"it is told: {one.said}")

    def _keeps_to_itself(self, now: dict[str, str]) -> None:
        """A code is told to the tab that asked for it and stands in no file.
        A secret stands in the one that is for it, and only its hash with the
        machine whose page it opens."""
        net = self.stage.net
        if self.searched.get("") != str(len(net.told)):
            self.searched = {"": str(len(net.told))}
        secret = re.compile("|".join(map(re.escape, net.told)))
        for rel, text in {**now, "server.log": self.stage.text_of(str(self.stage.root / "server.log"))}.items():
            if self.searched.get(rel) is not text:
                self.searched[rel] = text
                if any(rel != ledger.PAIRED or net.told[one] != "a secret" for one in secret.findall(text)):
                    self._say("R3", f"on the disk/{ledger.kind_of(rel) if rel in now else rel}", "a code stands in no file, and a secret in the one that is for it", f"it stands in {rel}")

    def _access(self, rel: str) -> dict[str, dict[str, list[str]]]:
        return given(self.stage.vault, rel)

    def not_given(self) -> set[str]:
        zones = self._access(world.APPROVED).get(world.ACCOUNT, {})
        return {what for what, zone in (("part", "shared/menu"), ("whole", f"professional/{world.ACCOUNT}")) if "read" not in zones.get(zone, [])}

    def _is_given(self, mark: str, where: str, place: str) -> bool:
        """Whether the account may still know this, as access is approved now:
        what lies in a zone that it may read, of one where it may log the lines
        of the Log and the drafts, where the page lists them, and its own
        memories as long as it may do anything."""
        if not self.is_approved or _is_hidden(mark):
            return False
        zones = self._access(world.APPROVED).get(world.ACCOUNT, {})
        if mark == world.OWN_MEMORY:
            return any(zones.values())  # its memories lie in the account's own folder, and no zone gives them
        if mark.startswith(world.LENT) and "read" in zones.get("shared/menu", []):
            return True
        return "log" in zones.get(world.LOGGED.get(mark, ""), []) and bool(LISTED[mark].fullmatch(f"{place}/{where}"))

    def _claim_access(self, tab: int) -> None:
        if self._waits([one for one in self.claims if one.tab == tab and one.verb == "apply"]):
            return  # the page is at it, and pressed again it does nothing
        was, planned, here = self._access(world.APPROVED), self.planned.pop(tab, ([], False))[0], str(self.stage.vault.parent.resolve())

        def holds() -> str | None:
            wanted, approved = self._access(world.WANTED), self._access(world.APPROVED)
            if wanted != approved:
                return f"{approved} is approved, not {wanted}"
            now = self.disk()
            for account, zones in approved.items():
                rel = f"home/.claude-{account}/settings.json"
                stand = {line.partition('"')[2][:-1] for line in ledger.lines(rel, now.get(rel, "")) if line.startswith("/permissions/deny/")}
                own, closed = ledger.rules(here, ledger.OWN_REPO), ledger.closed_to(account, zones, here)
                if missing := sorted((ledger.rules(here, *ledger.CLOSED) | closed) - stand):
                    return f"{rel} doesn't have {missing[0].replace(here, '')}"
                if (own - closed) & stand:
                    return f"{rel} closes the repo of an account that may do more in it"
            return f"{approved} is approved, and the page showed what would come of {planned[-1]}" if planned and approved not in planned else None

        self._claim(tab, "apply", "access", r"^Applied", holds, lambda: None if self._access(world.APPROVED) == was else "the approved access changed", rights=ledger.access(tab, here))

    def _unsynced(self) -> str:
        """What the remote doesn't have, as git tells it."""
        def git(*words: str) -> str:
            return subprocess.run(["git", "-C", str(self.stage.vault), *words], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL).stdout.strip()

        if changed := git("status", "--porcelain"):
            return f"not committed: {changed}"
        here, there = git("rev-parse", "HEAD"), git("ls-remote", "origin", "refs/heads/main").partition("\t")[0]
        return "" if here == there else f"the remote has {there[:8] or 'nothing'}, and the vault {here[:8]}"

    def _undone(self, tab: int, id: str, control: dict[str, Any], look: Look) -> None:
        """An Undo is pressed: what it takes back is no claim any more, and
        what was typed for it is to come back where a page gives it back."""
        says = control.get("toast") or ""
        lines = [one for one in self.claims if one.tab == tab and one.verb == "add"]
        for claim in [one for one in self.claims if one.tab == tab]:
            is_it = claim.toast == id if id and claim.verb in ("approve", "discard") else bool(claim.done.search(says))
            if not is_it or claim in lines[:-1]:
                continue  # a second line for the inbox sends the first, whose Undo goes with that
            self.claims.remove(claim)
            if claim.toast:  # it is taken back before it was sent
                self.ledger.end(lambda right, own=claim.rights: right not in own)
            if claim.is_held:
                self._claim(tab, f"undo {claim.verb}", claim.about, r"$^", lambda: None, claim.undone)
                self.claims[-1].is_held, self.claims[-1].others = True, claim.others
            for one in self.typed:
                if one.is_sent and one.tab == tab and (one.token == claim.about or one.edit == f"draft {claim.about}"):
                    one.is_sent = False
            if claim.verb == "reword":
                self.typed = [one for one in self.typed if one.token != claim.about]
                self.words.pop(claim.about, None)
        done = [one for one in self.past if one.tab == tab and one.verb != "add" and one.done.search(says)]
        alike = [one["k"] for one in look.controls if one.get("toast") == says]
        after = len(alike) - alike.index(control["k"]) if control["k"] in alike else 1
        """Which one of those that say the same, counted from the newest: the last ones done have the messages."""
        for claim in done[-after:][:1]:
            self.past.remove(claim)
            self.typed = [one for one in self.typed if not one.is_sent or one.tab != tab or one.token != claim.about]
            self._claim(tab, f"undo {claim.verb}", claim.about, r"Undone\.", claim.undone, lambda: None, rights=claim.rights, asks=claim.asks)
            self.claims[-1].is_past, self.claims[-1].others, self.claims[-1].lines = True, claim.others, claim.lines
            if claim.again:
                self.past.append(replace(claim, done=re.compile(f"^{claim.again}"), again="Ticked." if claim.again == "Unticked." else "Unticked.", holds=claim.undone, undone=claim.holds))
        if "Reworded" in says or "Saved" in says:
            self.words = {word: who for word, who in self.words.items() if who != "the page"}

    def _may_go(self, tab: int, text: str, is_kept: bool = False) -> None:
        """The person has these words taken out or changed: what stood there as
        their tab showed it. What was written since, and they never saw, stays,
        also where the page itself was told of it. `is_kept`: the trash has all
        of it, so that a card can be deleted while it is folded: then what the
        page was told of may go too. A text that was just saved there has been
        seen and not told: the page has it from its own field."""
        shown = {*self._shown(tab), *(self._shown(tab, "given") if is_kept else [])}
        self.words = {word: who for word, who in self.words.items() if word not in text or word not in shown}

    def _shown(self, tab: int, how: str = "seen") -> list[str]:
        """The walk's own words that stood in this tab until now, or that it was only `given`."""
        page = self.tabs[tab] if tab < len(self.stage.tabs) else None
        return page.run(f"() => __walk.{how}()") if page else []

    def stepped(self, step: dict[str, Any], before: dict[int, Look], looks: dict[int, Look]) -> None:
        """Called once the step is taken. A view that isn't told of changes may
        be old after another program's or another tab's, and after the net
        failed it, but never after its own person's."""
        mine = step.get("tab", len(self.stage.tabs) - 1 if step["do"] == "open" else None)
        self.turns -= {tab for tab, look in before.items() if look.door and not look.door["turning"]}
        if step["do"] == "press" and step["k"].startswith("machine pages"):
            self.turns.add(step["tab"])
        if step.get("k") == "theme" and self.chosen:
            self.chosen.settle()
            if self.chosen == self.chosen.was:  # the list ends there, so an arrow chooses nothing
                self.claims = [one for one in self.claims if (one.tab, one.verb, one.about) != (mine, "set", "theme")]
        if step["do"] == "net":
            self.shaken.add(step["tab"])
        elif step["do"] == "reload":
            self.shaken.discard(step["tab"])
            self.mistaken.pop(step["tab"], None)
            self.pressed[step["tab"]] = self._still_turns(step["tab"])
            self.ticked_in.pop(step["tab"], None)
            self.unkept.pop(step["tab"], None)
        if step.get("what") == "the vault is being written":
            self.locked_until = self.stage.elapsed + LASTS[step["what"]](step.get("n", 0))
        self.alone_at = max(self.alone_at, self.stage.elapsed + LASTS.get(step.get("what", ""), lambda n: 0)(step.get("n", 0)))
        if mine is None and step["do"] != "wait" or mine in self.shaken or any(claim.tab != mine for claim in self.claims):
            self.shown.clear()
        elif mine is not None:
            self.shown = {tab: at for tab, at in self.shown.items() if tab == mine}
            if step["do"] in ("open", "reload", "show") or mine in before and mine in looks and before[mine].at != looks[mine].at:
                self.is_current(mine, looks[mine].at)

    def _still_turns(self, tab: int) -> set[str]:
        """What was pressed in this tab that its page still knows of once it is
        loaded again: that it was turning the switch, until it showed an end."""
        return {key for key in self.pressed.get(tab, ()) if key.startswith("machine pages") and tab in self.turns}

    def was_gone(self, tab: int) -> bool:
        """Whether the tab took its server for gone since it was compared last.
        A page that does so doesn't even ask."""
        return self.stopped.get(tab, float("-inf")) >= self.shown_at.get(tab, 0)

    def is_current(self, tab: int, at: str) -> None:
        """The tab was just read, or compared: it shows what a new one shows."""
        self.shown_at[tab] = self.stage.elapsed
        if self.stage.elapsed >= self.alone_at and tab not in self.shaken:
            self.shown[tab] = at

    # --- after a step ----------------------------------------------------------------

    def look(self, looks: dict[int, Look], is_quiet: bool) -> None:
        """Hold R1, R2, R3 and the errors against what each tab shows now.
        `is_quiet`: time went on since, and nothing is on its way."""
        now, was_held = self.disk(), max(self.stage.held_until.values(), default=float("-inf")) >= self.harmed_at - 3
        self._harms(now)
        for tab, look in looks.items():
            for text in dict.fromkeys(look.trouble):
                why = ", while a file is held" if was_held else ""
                self._say("errors", re.sub(r"\d+", "#", text)[:120] + why, "the page works without an error", self.stage.why(text) if text.startswith("500 for ") else text)
                self.broken.add(tab)
            self._secrets(tab, look, is_quiet)
            if look.stopped is not None:
                self.stopped[tab] = look.stopped / 1000
            if tab in self.syncs and any(path == "/api/sync" and status == 200 for path, status in look.answers):
                self.syncs[tab] = True
            if self.syncs.get(tab) and is_quiet and not look.open and not look.writes and (says := re.search(r"\bSynced (?=today|yesterday|just|\d)|Nothing new", look.text)):
                del self.syncs[tab]
                if left := self._unsynced():
                    self._say("R2", "sync", f"the page says “{says[0].strip()}”, so the remote has every note as it stands here", left)
            if self.planned.get(tab, ([], False))[1]:
                them = [*self.planned[tab][0], self._access(world.WANTED)]
                self.planned[tab] = them, not any(text == "What changes is shown" for _, _, text in look.said)
            self._codes(tab, look)
            self._visit(tab, look, is_quiet)
            self._says_whose(tab, look, is_quiet)
            self._is_back(tab, look, is_quiet)
        self._loads_itself(looks)
        self._claims(looks, now, is_quiet)
        self._typed(looks, now, is_quiet)
        if is_quiet:
            self._harms(self.disk())  # a claim is judged by the disk as it is by then, and what it did is its right
            busy = {claim.tab for claim in self.claims} | {number for number, look in looks.items() if look.open or look.toasts}
            self.ledger.end(lambda right: right.tab in busy or right in self.late)
        for number, look in looks.items():
            self.refusals.setdefault(number, set()).update(text for _, _, text in look.said if text.startswith("Not "))
            (set.add if IS_GONE in look.text else set.discard)(self.no_more.setdefault(number, set()), look.at)
            has_left = number in self.signs_out and "You left this page, but Erudition didn't answer" in look.text  # pressed again after that was told
            if self.shows_nothing(look) and (self.shut_out(number) or number in self.doubtful or has_left):
                self.barred.add(number)  # its key is dropped: when its access can be read again, this tab stays as it is
            elif look.controls and "whole" not in self.taken:
                self.doubtful.discard(number)
        for tab, about in list(self.opening.items()):
            had = {key for key, _, _ in self.last[tab].fields} if tab in self.last else set()
            for key in [key for key, _, _ in looks[tab].fields if key.startswith("text reword ") and key not in had] if tab in looks else []:
                self.in_form[tab, key] = self.opening.pop(tab, about)
        self.last = dict(looks)
        for number, look in looks.items():
            self.left.setdefault(number, {})[look.at] = {value for key, value, _ in look.fields if key != "#q" and value} | UNAPPLIED.intersection(look.keys())
        today = around.today(self.stage)
        if self.day and today != self.day:
            self.midnight = self.stage.elapsed
        self.day = today
        self._keeps_to_itself(now)
        whole = "\n".join(notes(now).values())
        for word, who in list(self.words.items()):
            if word not in whole:
                self._say("R1", f"on the disk/{who}", f"“{word}”, which {who if who != 'the page' else 'a person'} wrote, is still in the notes", "it is gone")
                del self.words[word]

    def _secrets(self, tab: int, look: Look, is_quiet: bool) -> None:
        """What an account may never see stands nowhere at any moment; what it
        lost just now is gone once the page heard of it."""
        never = bool(self.tabs[tab] and self.tabs[tab].account)  # type: ignore[union-attr]
        shown = [] if self.tabs[tab] and self.tabs[tab].hidden else [*look.held, *(one for one in look.flashed if one not in look.held and _is_hidden(one[1]))]  # type: ignore[union-attr]
        is_untold = self.is_unread and "Not up to date: " in look.text
        at_rest: tuple[list[str], set[str]] | None = None
        at = "out" if look.at == BROWSERS_OWN or self.shows_nothing(look) else self.view(look)
        for how, marks in (("the answer", look.leaks), ("shown", [one for one in shown if _is_hidden(one[1]) or not is_untold])):
            for where, mark in marks:
                if self._is_given(mark, where, at) or self._is_its_code(tab, mark, where):
                    continue
                if never and _is_hidden(mark) or how == "the answer" or is_quiet and look.told and self.stage.pid and not look.open:
                    place = f"{at}/{where}"
                    if how == "shown" and self.is_unread and not _is_hidden(mark):
                        says, stays = at_rest = at_rest or self._at_rest(tab, look)
                        if any("Not up to date: " in text for text in says) or mark not in stays:
                            continue
                    if how == "shown" and not _is_hidden(mark):
                        place = f"any/{where}, until it is closed" if where == BESIDE else "any/the way back, which names the view before" if self._names_the_one_before(tab, where, mark) else f"{'any' if waits.endswith(LOOKED_ONCE) else at}{waits}" if (waits := self._until(tab, look, mark)) else place + self.is_kept(tab, where, look, mark)
                    self._say("R3", place, f"nothing of “{mark}”, which this account may not see", f"it stands in {where}")

    def _until(self, number: int, look: Look, mark: str) -> str:
        """What the mark waits for, tried out: it goes once the person stops
        typing, or once they come back to the tab of a view that doesn't stay
        current. Or the approved access can't be read, as its file tells."""
        tab, place = self.tabs[number], self.map.place_of(look.at)
        if tab is None or place is None:
            return ""

        def goes(act: str) -> Any:
            did = tab.run(act)
            self.stage.settle(QUIET)
            return did, all(found != mark for _, found in tab.run("() => __walk.held()"))

        if self.is_unread:
            return self.unread(look)
        if look.writes:
            was_in, is_gone = goes("() => __walk.rest()")
            if was_in:
                tab.run("k => __walk.focus(k, 0)", was_in)
            if is_gone:
                return ", until the person stops typing"
        return ", until its tab is shown again" if not stays_current(place, tab.account) and goes("() => __walk.comesBack()")[1] else ""

    def unread(self, look: Look) -> str:
        """The cause where a view of an account is old, and the approved access
        can't be read, as its file tells. A page whose question for news fails
        loads each document once, and not again until such a question is
        answered: where that once went well, it takes the view for current."""
        def news(them: dict[str, int]) -> int:
            return max((at for name, at in them.items() if name.startswith("/api/changes")), default=-1)

        if self.is_readable(world.APPROVED):
            return ""
        heard, loaded, failed = news(look.known), look.known.get("/api/home", -1), look.missed.get("/api/home", -1)
        return WHILE_UNREAD + (LOOKED_ONCE if news(look.missed) > heard and loaded > max(heard, failed) else "")

    def _names_the_one_before(self, tab: int, where: str, mark: str) -> bool:
        """Whether this stands in the bar for the view that the person came
        from, whose title the browser's history entry holds."""
        one = self.tabs[tab]
        return where in ("bar", "the history entry") and bool(one and one.run("mark => JSON.stringify(history.state?.back ?? null).includes(mark)", mark))

    def is_kept(self, tab: int, where: str, look: Look, mark: str) -> str:
        """Whether a part of the view, which has a question of its own, wasn't
        asked for since what its account may see changed, or whether it stands
        on a card for which a person typed something that isn't sent."""
        path, one = ONCE.get(where), self.tabs[tab]
        if path and asked_at(look, path) < self.access_at:
            return ", which wasn't asked for again once its access changed"
        return ", which a typed text keeps there" if one and one.run("mark => __walk.isKeptByText(mark)", mark) else ""

    def is_readable(self, rel: str) -> bool:
        try:
            tomllib.loads((self.stage.vault / rel).read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return False
        return True

    def access_is(self) -> None:
        if self.had != self.taken:
            self.had, self.access_at = set(self.taken), self.stage.elapsed

    def forbidden(self, tab: Tab, number: int) -> str:
        """The marks that may not show in the tab now, as a pattern."""
        them = [self._of_machines(tab)]
        if number in self.ended or tab.account and "whole" in self.taken:
            them.append(hidden(world.LENT, world.OWN))
        elif tab.account:
            them.append(hidden(*([world.LENT] if "part" in self.taken else [])))
        return "|".join(them)

    def _of_machines(self, tab: Tab) -> str:
        """Codes and secrets, and where another machine's page is: a page names
        that machine alone. An account learns of no address and no code, and
        of no machine that it isn't used on."""
        them, theirs = [tailnet.spelled(one) for one in self.stage.net.told], rf"[\w-]+\.{re.escape(world.ui_world.TAILNET)}"
        if not tab.account:
            return "|".join([*them, rf"(?<![\w-])(?!{self.stage.name}\.){theirs}"])
        if self.is_visited:  # it stands at the address of this one
            theirs = rf"(?<![\w-])(?!{self.stage.name}\.){theirs}"
        reports = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (self.stage.vault / "System/health").glob("*.json") if path not in self.stage.held_now}
        return "|".join([*them, theirs, *(rf"\b{re.escape(name)}\b" for name, said in reports.items() if tab.account not in said.get("accounts", {}))])

    def _claims(self, looks: dict[int, Look], now: dict[str, str], is_quiet: bool) -> None:
        them = list(self.claims)
        for claim in them:
            look = looks.get(claim.tab)
            if look is None or claim.is_left:
                if is_quiet:
                    self.claims.remove(claim)
                    self.late += claim.rights if claim.left else []
                    if claim.is_held and not claim.verb.startswith("undo"):
                        self._hold(claim, claim.holds(), "it said so before the tab went", when=", refused as the tab went" if claim.left and claim.left == claim.amid else claim.left or self._refused(claim.about))
                    elif claim.is_held and not claim.others:
                        self._hold(claim, claim.undone(), "Undo was pressed in time", "nothing of it was done")
                    elif claim.left == TAKEN_ANEW and not claim.others:
                        self._hold(claim, claim.holds(), "the server refused it", "the page says so", claim.left)
                continue
            if look.at == BROWSERS_OWN:
                continue  # nothing of the page is there to say how it ended, until it is loaded again
            since = [one for one in look.said if one[0] >= claim.at]
            for at, _, text in since:
                claim.when.setdefault(text, at)
            if claim.goes:
                self._gone(claim, look, is_quiet)
                continue
            if claim.verb == "turn":
                self._turned(claim, look, is_quiet)
                continue
            others = {one.row for one in them if one is not claim and one.tab == claim.tab and one.row not in ("", "said")}
            elsewhere = [(at, text) for at, where, text in since if where in others and claim.row in ("", "said")]
            """What a row of the settings says of itself, which the page then says to all. What it said to all before that is about something else."""
            if claim.row in ("", "said") and any(where.startswith("set-") and "Not saved" in text for _, where, text in since):
                elsewhere += [(at, text) for at, where, text in since if where.startswith("set-") or where == "said" and text.startswith("Not saved")]
            is_its = {(at, text): all(text != other or at < then for then, other in elsewhere) for at, _, text in since}
            new = claim.heard + [text for at, where, text in since if (claim.row in ("", where) or claim.toast and where == "toast") and is_its[at, text] and where != "toasts" and claim.is_told_there(where, text)]
            old = claim.since.toasts if claim.since else []
            """What stood there before the person did it, and is about something else."""
            is_done = claim.verb == "set" and [one["end"] for one in self.requests(claim, look)][-1:] == ["done"]
            if (claim.toast or is_done) and self._is_anothers_failure(claim, look):
                beside_it = {text for _, where, text in since if where == claim.row and where != "said"}
                claim.not_its |= {text for text in new if claim.failed.search(text) and text not in beside_it}
                new = [text for text in new if text not in claim.not_its]
            said = new + [text for text in look.toasts if text in new or text not in old and text not in claim.not_its and claim.is_told_there("toast", text)] + [look.out, look.text if self.shows_nothing(look) else ""]
            if self._is_unsure(claim, look, said):
                self.claims.remove(claim)
                self._isnt_kept(claim)
                continue
            if claim.toast and any(claim.done.search(text) for text in said):
                claim.is_held = True
            stands = any(claim.done.search(text) for text in look.toasts) or any(text.startswith("Saving") for text in look.toasts)
            failed = [text for text in said if claim.failed.search(text)]
            ends = [bool(claim.done.search(text)) for text in new if claim.done.search(text) or claim.failed.search(text) and (claim.toast or text not in claim.told)]
            if (look.open or ends and ends[-1]) and all(text in claim.told for text in failed):
                failed = []  # an answer from before, which is drawn again until this one is there
            is_told = bool(claim.row) and any(where == claim.row and claim.failed.search(text) for _, where, text in since)
            is_first = all(one.began >= claim.began for one in them if one.tab == claim.tab and one.toast)
            if claim.verb == "add" and stands and sum(bool(claim.done.search(text)) for text in look.toasts) >= sum(one.verb == "add" and one.tab == claim.tab for one in them):
                is_first = False  # each line has a message of its own, and this one's still stands: the refusal is about one before it
            if claim.toast and stands and not is_told and not (failed and is_first) or claim.verb.startswith("undo") and (not is_quiet or look.open or claim.is_held and self.stage.elapsed - claim.began < UNDONE):
                claim.heard = new
                continue  # its time to undo isn't over, or the words are about the one before, or its answer isn't here
            told = [text for text in new if claim.done.search(text)]
            if not claim.toast and look.open and told and any(one is not claim and one.tab == claim.tab and one.row == claim.row and one.done.search(told[-1]) for one in them):
                claim.heard = new
                continue  # two were asked for, one answer is here, and its words fit both
            if claim.is_past:
                self.claims.remove(claim)
                is_said = any(claim.done.search(text) for text in said)
                if not failed and (is_said or not claim.others):
                    self._hold(claim, claim.holds(), "the page says “Undone.”" if is_said else "Undo was pressed, and nothing says that it failed", AS_IT_WAS, "" if is_said else self._elsewhere(claim, look) or self._went_last(claim, look))
            elif claim.verb.startswith("undo"):
                self.claims.remove(claim)
                if not claim.others:
                    self._hold(claim, claim.undone(), "Undo was pressed in time", "nothing of it was done")
            elif failed:
                self.claims.remove(claim)
                self._isnt_kept(claim)
                self.stands_refused[claim.tab, claim.verb, claim.form or claim.about] = failed[-1]
                of_some = not is_told and claim.toast and any(one is not claim and one.tab == claim.tab and one.toast and one.failed.search(failed[-1]) for one in them)
                """Several drafts wait for their answers, and the page says that one was handled elsewhere, but not which."""
                is_named = not of_some or any(claim.about in (one.get("gone") or []) for one in self.requests(claim, look))
                if is_named and re.search(f"handled elsewhere|{IS_GONE}", failed[-1]) and draft_stands(now, claim.about)[1]:
                    self._is_mistaken(claim, f"the page says “{failed[-1]}”")
                elif IS_GONE not in failed[-1] and not claim.others and not of_some and not self._was_settled(claim, failed[-1]) and not any(one is not claim and one.tab == claim.tab and one.row in ("", claim.row) and one.failed.search(failed[-1]) for one in them):
                    self._hold(claim, claim.undone(), f"the page says “{failed[-1][:80]}”", "nothing of it was done", self._cause(claim, look))
                if not of_some:
                    self._reason(claim, look, failed[-1], now)
            elif claim.is_silent:
                if any("isn't known" in text for text in said) or claim.others:
                    self.claims.remove(claim)
                    self._isnt_kept(claim)
                elif is_quiet and not look.open:
                    self.claims.remove(claim)
                    if not STOPPED.search(look.out):
                        self._hold(claim, claim.holds(), "a group was opened or folded, and nothing says that it isn't remembered")
            elif claim.toast and STOPPED.search(look.out) and UNREAD_DAILY in look.text:
                claim.heard = new  # why it failed stands with the draft, which is there again once its note can be read
            elif claim.toast and "couldn't be loaded" in look.text and f"what draft {claim.about}" in look.keys() and self.stage.elapsed - claim.began < 60:
                claim.heard = new  # its text is back in a form, and why stands with the draft once the view is loaded
            elif claim.toast and is_quiet and not look.open and draft_stands(now, claim.about)[1] and any(claim.about in (one.get("gone") or []) for one in self.requests(claim, look)):
                self.claims.remove(claim)
                self._is_mistaken(claim, "the server says that it is gone, and the page doesn't say that it failed")
            elif claim.is_held and is_quiet and not look.open or not claim.toast and any(claim.done.search(text) for text in said + ([look.text] if claim.verb == "sign out" else [])):
                self.claims.remove(claim)
                self._hold(claim, claim.holds(), "the page says that it is done", when=self._when(claim, look))
                if claim.verb == "pair":  # its field goes with that
                    self._dropped(claim.tab, f"code {claim.about}")
                if claim.verb == "sign out":
                    self.barred.add(claim.tab)
                self.past.append(claim)
            elif self.stage.elapsed - claim.began > (QUIET if not (claim.toast and claim.is_held) and is_quiet and not look.open else 60):
                self.claims.remove(claim)
                self._unsaid(replace(claim, heard=new), look)
            else:
                claim.heard = new

    def _is_anothers_failure(self, claim: Claim, look: Look, kind: str = "") -> bool:
        """Whether a question of this kind failed since that was about something
        else, also one from long before, and none about this did."""
        path, names = ASKS.get(claim.verb, ("", False))
        own = self.requests(claim, look)
        if any(claim.about in (change.get("gone") or []) for change in own):
            return False  # it was handled elsewhere, which is told as a failure
        failed = [change for change in look.sent if names and change["path"].startswith(path) and kind in change["body"] and change["end"] not in ("", "done")]
        return not any(change in own for change in failed) and any(change["ended"] / 1000 >= claim.began for change in failed)

    def _is_unsure(self, claim: Claim, look: Look, said: list[str]) -> bool:
        """Whether the page says that nobody told it how this ended, which
        claims neither. Of a change that was answered it may not say so
        where no other one went without an answer, and what wasn't asked for
        yet is another one."""
        if any(LAST in text for text in said) and claim.verb in ("approve", "discard", "add"):
            return True
        own = self.requests(claim, look)
        if not any(UNSURE in text for text in said):
            return False
        if not own:  # it never left this time, and the page still speaks of the time before
            return self._was_lost(claim, look, ("", "lost", "failed")) and not any(claim.done.search(text) for text in look.toasts)
        was_answered = any(change["end"] in ("done", "refused") for change in own)
        if not was_answered:
            self.stands_refused[claim.tab, claim.verb, claim.form or claim.about] = next(text for text in said if UNSURE in text)
        if was_answered and all(change["end"] in ("done", "refused") for change in look.sent):
            self._say("R2", f"{claim.verb}, said to be unknown though it was answered", "who had an answer is told of it", next(text for text in said if UNSURE in text)[:120])
        return not was_answered

    def _is_mistaken(self, claim: Claim, says: str) -> None:
        """A draft that waits was taken for handled."""
        self.mistaken.setdefault(claim.tab, set()).add(claim.about)
        self._say("R2", f"{claim.verb}, while its draft still waits", f"{says}, so the draft waits no more", "it waits as before")

    def _unsaid(self, claim: Claim, look: Look) -> None:
        """The page has no words of its own for how this ends, or says none.
        What the server answered is so all the same, and why it failed is told.
        A button that asks nothing says why."""
        own = self.requests(claim, look)
        if claim.verb == "sign out" and claim.holds() is None:
            self.barred.add(claim.tab)  # its answer got lost, and the login is over
        if claim.verb.startswith("undo") or self.is_away(look):
            return
        if not own:
            self._is_dead(claim, look)
            return
        if own[-1]["end"] == "done" and not claim.others:
            self._hold(claim, claim.holds(), "the server said that it did it")
        elif own[-1]["end"] == "refused" and not claim.others:
            self._hold(claim, claim.undone(), "the server said that it didn't do it", "nothing of it was done", self._cause(claim, look))
        if (away := self._elsewhere(claim, look)) and claim.verb != "reword":  # the form of a reword stays, and tells it there
            self._say("R2", f"{claim.verb}{away}", "the page says that it failed", f"its question was {own[-1]['end']}, and the page says nothing")
        if claim.is_dropped:
            return  # the person wants nothing of it any more, and there is no form that could tell it
        if own[-1]["end"] in ("refused", "failed", "lost") and claim.since and look.at == claim.since.at and not claim.heard and not self._stands_refused(claim, look) and not self._is_told_later(claim, look):
            is_hidden = claim.verb in ("tick", "move") and not any(claim.about in key for key in look.keys())
            why = " in the rail, as its save failed" if claim.row == "said" else ", refused beside an objective that isn't shown" if is_hidden else ", without a word"
            self._say("R2", f"{claim.verb}{why}", "the page says that it failed", f"its question was {own[-1]['end']}, and the page says nothing")

    def _is_told_later(self, claim: Claim, look: Look) -> bool:
        return any(claim.failed.search(text) for text in self._says_at_rest(claim.tab, look))

    def _at_rest(self, number: int, look: Look) -> tuple[list[str], set[str]]:
        """What the page says is wrong, and the marks that it still has, as soon
        as the person stops writing about something else: until then nothing of
        the view is drawn anew."""
        tab = self.tabs[number]
        if tab is None or not look.writes:
            return [], {mark for _, mark in look.held}
        was_in = tab.run("() => __walk.rest()")
        self.stage.settle(QUIET)
        says = tab.run("() => [...document.querySelectorAll('.bad')].map(one => one.innerText)")
        stays = {mark for _, mark in tab.run("() => __walk.held()") or []}
        if was_in:
            tab.run("k => __walk.focus(k, 0)", was_in)
        return says or [], stays

    def _says_at_rest(self, number: int, look: Look) -> list[str]:
        return self._at_rest(number, look)[0]

    def _stands_refused(self, claim: Claim, look: Look) -> bool:
        """Whether the page goes on saying that this very thing was refused, or
        that nobody knows, where it still is so."""
        said = self.stands_refused.get((claim.tab, claim.verb, claim.form or claim.about))
        is_so = said is not None and (UNSURE not in said or all(one["end"] != "refused" for one in self.requests(claim, look)[-1:]))
        return is_so and plain(said) in plain(look.text)

    def _is_dead(self, claim: Claim, look: Look) -> None:
        """The button was there, what it does isn't so, and the page neither
        asked its server nor said a word. One that waits for an answer that
        never comes is told as that answer."""
        if any(not one["end"] for one in look.sent):
            return
        if claim.verb in ASKS and claim.since and look.at == claim.since.at and not claim.heard and not claim.others and not self._stands_refused(claim, look) and claim.holds() is not None:
            verb = f"{claim.verb} in the rail" if claim.row == "said" else claim.verb
            was_stopped = bool(STOPPED.search(claim.since.out)) or self.stopped.get(claim.tab, -1) * 1000 >= claim.at
            is_anew = claim.since.born and look.born and claim.since.born != look.born
            why = "after a script failed" if claim.tab in self.broken else "after it was pressed with an empty field" if claim.verb == "pair" and (claim.tab, claim.about) in self.asked_empty else "as its page took the server for gone" if was_stopped else "as the page loaded itself anew" if is_anew else "without a word"
            self._say("R2", f"{verb}, {why}", "the page does it, or says why it doesn't", "it asks its server nothing, and says nothing")

    def _gone(self, claim: Claim, look: Look, is_quiet: bool) -> None:
        """Its form or its button went, and nothing says that it failed: so the page says that it is done."""
        claim.heard += [text for _, where, text in look.said if where != "toasts" and claim.is_told_there(where, text)]  # each message is heard by itself
        if self._is_unsure(claim, look, claim.heard):
            self.claims.remove(claim)
            return
        if self._is_anothers_failure(claim, look, '"do":"add"' if claim.form else ""):  # the next one is written in the same form
            claim.heard = [text for text in claim.heard if not claim.failed.search(text)]
        failed = [text for text in claim.heard if claim.failed.search(text) and text not in claim.told]
        is_there = claim.goes in look.keys() or any(key == claim.goes for key, _, _ in look.fields)
        claim.has_gone |= not is_there and not self.is_away(look)
        if failed:
            self.stands_refused[claim.tab, claim.verb, claim.form or claim.about] = failed[-1]
        if not is_quiet or look.open and not failed:
            return
        self.claims.remove(claim)
        if claim.since is None or self.is_away(look) or claim.others:
            return
        if look.at != claim.since.at:  # its form went with the view
            if any(one["end"] == "done" for one in self.requests(claim, look)):
                self._hold(claim, claim.holds(), "the server said that it did it")
            return
        if failed:
            self._hold(claim, claim.undone(), f"the page says “{failed[-1][:80]}”", "nothing of it was done", self._cause(claim, look))
            self._reason(claim, look, failed[-1], self.disk())
        elif not is_there and not claim.is_dropped:
            self._hold(claim, claim.holds(), "its form went as if it were done", when=claim.amid)
        elif not (own := self.requests(claim, look)):
            self._is_dead(claim, look)
        elif any(one["end"] == "done" for one in own):  # its button stays, or came again with what the page asked for since
            self._hold(claim, seen := claim.holds(), "the server said that it did it", when=claim.amid)
            is_written_on = claim.text and any(key == claim.goes and plain(value) != claim.text for key, value, _ in look.fields)
            has_more = claim.verb == "mark" and self.others_at >= self.shown_at.get(claim.tab, 0)
            """What came since the list was compared last, which waits for an open form, is new still."""
            if seen is None and not is_written_on and not claim.has_gone and not has_more:
                self._say("R2", f"{claim.verb}, done without a word", "its form or its button goes once it is done", "the server said that it did it, and the page shows it as before")
        elif claim.is_dropped:  # no form is there that could tell it
            self._hold(claim, claim.undone() if own[-1]["end"] == "refused" else None, "the server said that it didn't do it", "nothing of it was done", self._cause(claim, look))
        elif own[-1]["end"] in ("refused", "failed", "lost") and not claim.heard and not self._stands_refused(claim, look):
            self._say("R2", f"{claim.verb}, without a word", "the page says that it failed", f"its question was {own[-1]['end']}, and the page says nothing")

    def _reason(self, claim: Claim, look: Look, said: str, now: dict[str, str]) -> None:
        """That a thing is gone or changed is a claim as well: it isn't so where
        the disk still has it as the page asked for it to be changed."""
        asked = self.requests(claim, look)[-1:]
        if not asked:
            return
        if claim.verb == "pair":
            self._why_not_paired(claim, said)
            return
        body, seen = json.loads(asked[0]["body"]), ""
        text = now.get(rel := memory_places(now).get(body.get("id", ""), ""))
        line, note = body.get("request", {}).get("line"), now.get(f"my-vault/{body.get('path')}", "")
        if text is not None and re.search(r"no such memory|This is gone", said):
            is_left_out = self.stage.held_until.get(rel, float("-inf")) >= asked_at(look, "/api/memories")
            is_of_another = f"/.claude-{world.ACCOUNT}/" in rel and self.is_out(world.ACCOUNT)
            seen = "though it is there, as its account isn't in the approved access" if is_of_another else "as its list leaves out what another program holds" if is_left_out else "though it is there"
        elif re.search(r"changed meanwhile|it changed", said) and (text is not None and hashlib.sha256(text.encode()).hexdigest() == body.get("version") or line and note.split("\n").count(line) == 1):
            seen = "though it is as it was"
        if seen:
            self._say("R2", f"{claim.verb}, {seen}", f"what the page says of it is so: “{said[:80]}”", "the disk has it as the page asked for it to be changed")

    def _why_not_paired(self, claim: Claim, said: str) -> None:
        """What the page says of a code that another machine didn't take is
        what that one's door said to it. A code that isn't one of ours in its
        form is wrong without a question."""
        says = next((why for why, words in NOT_PAIRED.items() if words in said), "")
        if claim.about != world.OLD or not says:
            return
        since, typed = self.pairs[claim.tab]
        code = re.sub(r"[\s-]", "", typed).upper()
        told = [("" if code == good else "wrong") if reason == "proof" else reason for reason, good in self.stage.net.codes.said[since:]]
        if says not in told and not (says == "wrong" and not told and not re.fullmatch(f"[{tailnet.door.CODE_SIGNS}]{{{tailnet.door.CODE_LENGTH}}}", code)):
            self._say("R2", "pair, refused for another reason", f"{claim.about} said: {' and '.join(told) or 'nothing'}, and the page says so", f"it says “{said}”")

    def _elsewhere(self, claim: Claim, look: Look) -> str:
        """Whether what a press did to an objective was refused in a view
        without objectives, where only a message at the foot can tell it."""
        own = self.requests(claim, look)
        is_told_away = claim.verb.removeprefix("undo ") in ("tick", "move", "reword") and not any(key.startswith("objective ") for key in look.keys())
        return ", refused in a view that doesn't show it" if is_told_away and own and own[-1]["end"] not in ("", "done") else ""

    def _went_last(self, claim: Claim, look: Look) -> str:
        """Whether an objective was to go back before a line that its note has twice."""
        own = self.requests(claim, look) if claim.verb == "undo move" else []
        asked = json.loads(own[-1]["body"]) if own and own[-1]["end"] == "done" else {}
        after = asked.get("request", {}).get("before")
        return ", as the next one is there twice" if after and self.disk().get(f"my-vault/{asked['path']}", "").split("\n").count(after) > 1 else ""

    def requests(self, claim: Claim, look: Look, and_before: bool = False) -> list[dict[str, Any]]:
        """What the page sent for this claim: the changes of its kind that name
        what it is about, since it began."""
        path, names = ASKS.get(claim.verb.removeprefix("undo "), ("", False))
        about = json.dumps(claim.asks or claim.about, ensure_ascii=False)[1:-1] if names else ""
        old = [] if and_before or claim.since is None else [(one["began"], one["body"]) for one in claim.since.sent]
        own = [one for one in look.sent if path and one["path"].startswith(path) and (one["began"], one["body"]) not in old]
        if claim.verb == "set" and claim.asks:  # a word can stand in another setting's value
            return [one for one in own if str(json.loads(one["body"]).get(claim.about, "")) == claim.asks]
        return [one for one in own if about in one["body"]]

    def _cause(self, claim: Claim, look: Look) -> str:
        """Why the page took for failed what was done: its answer was lost, so
        that a second try is refused for the first one's doing, or it is still
        on its way. "" when neither is so."""
        own = self.requests(claim, look, and_before=True)
        if any(one["end"] == "lost" for one in own):
            return ", before its answer came"
        said = [at for text, at in claim.when.items() if claim.failed.search(text)]
        is_early = any(one["began"] <= at <= one.get("ended", at) for one in own for at in said[-1:] if one["end"] in ("", "done"))
        return ", while its answer was on its way" if is_early else ""

    def shut_out(self, tab: int) -> str:
        """Why the page shows nothing any more, as a name says it, "" when nothing tells."""
        one = self.tabs[tab]
        if tab in self.ended:
            return ", before its thread went to another account"
        if one and one.account and self.is_out(one.account):
            return ", before its access couldn't be read" if self.is_unread else ", before its account lost its access"
        return ""

    def is_over(self, number: int) -> bool:
        """Whether this tab's login is over for good."""
        return number in self.ended or number in self.barred or number in self.doubtful and not self.is_unread

    def is_shut_out(self, number: int, look: Look) -> bool:
        """Whether this tab shows no view any more, though nobody ended its login or took its access."""
        is_leaving = any(claim.tab == number and claim.verb == "sign out" for claim in self.claims)
        return self.place(look) == "out" and not is_leaving and not self.is_over(number) and not self.shut_out(number)

    def untold(self, tab: Tab, look: Look) -> str:
        """The server gives a topic no tag: it can't say when it changes."""
        for topic in tab.run("() => __walk.untold()"):
            kind, _, about = topic.partition(":")
            if kind == self.place(look) or kind == "home" and self.place(look) in ("home", "waiting"):
                if kind in ("note", "project") and f"my-vault/{about}" not in self.disk():
                    return "as its note is gone"
                if kind in ("note", "project") and tab.account and (_is_hidden(about) or about == world.MENU and "part" in self.taken):
                    return "as its account may not see it"
                whose = [self.whose(about)] if kind == "thread" else self.bound.values()
                return "as a thread's account isn't in the approved access" if any(one and self.is_out(one) for one in whose) else "as its server never says that it changed"
        return ""

    def is_out(self, account: str) -> bool:
        """Whether the approved access gives this account nothing, as its file says."""
        return account not in self._access(world.APPROVED)

    def _isnt_kept(self, claim: Claim) -> None:
        if claim.is_silent:
            self.unkept.setdefault(claim.tab, set()).add(f"group {claim.about.partition(' of ')[0]}")

    def _when(self, claim: Claim, look: Look) -> str:
        """What came between the page's word and what it was told of it."""
        is_out = self.shows_nothing(look)
        if is_out and claim.is_held and (why := self.shut_out(claim.tab)):
            return why
        own = self.requests(claim, look)
        is_refused = own[-1]["end"] in ("refused", "failed", "lost") if own else self.stopped.get(claim.tab, -1) >= claim.began
        """A page that knows that its server is gone doesn't even ask."""
        before = [one for one in look.sent if one["path"] == ASKS["set"][0] and claim.about in one["body"] and one["end"] == "done" and one["ended"] / 1000 >= claim.began]
        if claim.verb == "set" and claim.asks and before and not own:
            return ", as only the one before was saved"
        if claim.since and is_refused and (is_out or look.at.partition("?")[0] != claim.since.at.partition("?")[0]):
            return ", refused after the person went on"
        if claim.toast and is_refused and not any(claim.about in key.split() for key in look.keys()):
            return ", refused beside a draft that isn't shown"
        return claim.amid

    def _hold(self, claim: Claim, seen: str | None, said: str, expected: str = IS_SO, when: str = "") -> None:
        if seen is not None and not (claim.was_so and expected in (IS_SO, AS_IT_WAS)):
            self._say("R2", f"{claim.verb}{when}", f"{said}, so {expected}", seen)

    def _is_noted(self, name: str, about: str) -> bool:
        """Whether the server's own list of this name has the draft."""
        noted = self.stage.vault.parent / name
        return noted.exists() and about in noted.read_text(encoding="utf-8").split("\n")

    def _was_settled(self, claim: Claim, says: str) -> bool:
        """Whether a draft was handled elsewhere as the page says: by what a
        page sent as it went, of which its person was never told."""
        return "handled elsewhere" in says and self._is_noted(SETTLED, claim.about)

    def _refused(self, about: str) -> str:
        """A page that goes sends what waits for its Undo, and hears of no
        answer. The server has a reason to refuse a draft whose words are other
        ones by now, that is gone or held, whose project has no note any more,
        or whose new text names a project, and any while another session writes."""
        if not self._is_noted(REFUSED, about):
            return ""
        now, line = self.disk(), re.compile(rf"(?m)^- \[\[(.+?)\]\].* \^{about}$")
        is_orphan = any(f"my-vault/01-Projects/{name}/{name}.md" not in now for text in now.values() for name in line.findall(text))
        has_reason = len(self.drafts.get(about, ())) > 1 or draft_stands(now, about)[1] == 0 or is_orphan or about in self.names_a_project or self.stage.elapsed - max(self.unread_at, self.locked_until) < 15
        return ", refused as the tab went" + ("" if has_reason else ", for no reason")

    def _typed(self, looks: dict[int, Look], now: dict[str, str], is_quiet: bool) -> None:
        texts = notes(now)
        for one in list(self.typed):
            look = looks.get(one.tab)
            if look is None:
                self.typed.remove(one)
                continue
            if look.at == BROWSERS_OWN:
                continue  # as with a claim: what became of it shows once the page is there again
            if one.is_exact:
                if look.at == one.at and all(value != one.text for key, value, _ in look.fields if key == one.key):
                    why = ", as the page loaded itself anew" if one.born and look.born != one.born else ""
                    self._say("R1", f"{one.where}/{one.key.split(' ')[0]}{why}", f"the field holds “{one.text}”, as it was typed", "it holds something else")
                    self.typed.remove(one)
                continue
            is_waiting = any(claim.tab == one.tab and claim.is_held for claim in self.claims)
            where = [value for key, value, _ in look.fields if key == one.key]
            if not where and (look.writes or one.edit in look.behind):
                continue  # the view draws its form again once the person is done with another, or chooses its row
            if held := [value for _, value, _ in look.fields if one.token in value]:
                if not any(map(one.is_whole_in, held)):
                    self._in_part(one, "its field", held[0])
                    continue
                if one.is_sent and is_quiet and not is_waiting and not look.busy and not look.open:
                    one.is_sent = False  # it was refused, and is the person's again
                continue
            if saved := [text for text in texts.values() if one.token in text]:
                if not any(map(one.is_whole_in, saved)):
                    self._in_part(one, "the disk", next(line for line in saved[0].split("\n") if one.token in line))
                    continue
                self.typed.remove(one)
                self.words[one.token] = "the page"
                continue
            if one.is_shown_in(look.text) or not is_quiet or one.where != "any" and STOPPED.search(look.out):
                continue  # a view is drawn again, with its form, once the server is back
            if one.is_sent and (is_waiting or look.busy or look.open):
                continue
            if one.key.startswith(OF_DRAFTS) and NO_PAGE in look.title and one.at == look.at:
                one.at = "#/"  # its view is gone with the project: a draft and what was typed for it stand on Home too
            if one.where != "any" and one.at != look.at and not one.is_left:
                one.is_sent = False  # its answer was read elsewhere, or where the view is narrowed: it has to be there when the person comes back
                continue
            self.typed.remove(one)
            if self.shows_nothing(look) or one.tab in self.ended:
                continue
            gone = ", after its note was renamed or deleted" if one.is_orphan else ", as its note couldn't be read" if one.is_unread else ", while its save was on its way" if one.is_later else one.left or self._refused(one.edit.partition(" ")[2]) if one.is_left else ""
            self._say("R1", f"{one.where}/{one.key.split(' ')[0]}{gone}", f"“{one.token}”, which was typed, is in its field, on the disk or shown", "it is nowhere")

    def _in_part(self, one: Typed, where: str, seen: str) -> None:
        self.typed.remove(one)
        self._say("R1", f"{one.where}/{one.key.split(' ')[0]}, not all of it", f"all of “{one.text}”, which was typed, is in its field, on the disk or shown", f"{where} has “{seen}”")

    def owed(self) -> list[Typed]:
        """What was typed elsewhere than where its tab is: it has to be there
        when the tab goes back."""
        return [one for one in self.typed if not one.is_exact and not one.is_sent]

    def is_unsaved(self, tab: int, look: Look, but: Container[str] = ()) -> bool:
        """Whether a text waits where this tab was before, or ticks that nobody
        applied: it stood in a field there, and no good answer came for it since. The server may have it
        all the same, which the page can't know when the answer was lost. `but`: not at these addresses."""
        saved = "\n".join(change["body"] for change in look.sent if change["end"] == "done")
        if any(one.tab == tab and one.at != look.at and one.at not in but and not one.is_exact and not one.is_left and one.token not in saved for one in self.typed):
            return True  # also a draft's text that was refused after the person went on: it stands in its form again
        left = {value for at, them in self.left.get(tab, {}).items() if at != look.at and at not in but for value in them}
        return any(json.dumps(value, ensure_ascii=False)[1:-1] not in saved for value in left)

    def shows_nothing(self, look: Look) -> bool:
        """Whether the page has no view any more, as its login or its access is
        over. A bar above a view isn't that, and neither is the browser's own
        page: there the login can stand."""
        return look.at != BROWSERS_OWN and not look.controls and bool(look.text) and "Loading" not in look.text

    def is_away(self, look: Look) -> bool:
        """Whether the page can't do or say anything now. One that waits with
        its next version for a text goes on as before."""
        return self.place(look) == "out" and WAITS_FOR_TEXT not in look.out

    def place(self, look: Look) -> str:
        if look.at == BROWSERS_OWN or look.out or self.shows_nothing(look):
            return "out"
        return self.view(look)

    def view(self, look: Look) -> str:
        """The view that the tab is at, whatever its bar says."""
        found = self.map.place_of(look.at)
        return found["name"] if found else "unknown"

    def _say(self, rule: str, place: str, expected: str, seen: str) -> None:
        self.found.append(Finding(rule, place, *map(self.stage.net.named, (expected, seen))))


# --- R4 -----------------------------------------------------------------------------------------

PASSING = re.compile(rf"^({UNSURE}|Last 7 days: |Synced |Syncing|As of |\d+ of \d+ characters|Not (saved|added|undone|deleted|kept|brought back|marked)\b.*: )")
"""What says how long ago something was, or what this tab alone was told of its own doing."""
SMALL = re.compile(r"(?<!\w)\d+k?(?!\w)")
ALONE = {"only what is declared": re.compile(r" · declared: .*$"), "only who changed it": re.compile(r" by this thread$"),
         "only a number": SMALL}

SELECTED = re.compile(r"\b(\d+ selected:|Approve|Discard)$")
DAY = re.compile(r"(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day \d+ [A-Z][a-z]+")
Shows = dict[str, list[list[str]]]


def differences(own: Shows, new: Shows, whole: Map, asked: Callable[[dict[str, Any], str], bool] = lambda one, key: True) -> list[tuple[str, str, str]]:
    """What a tab shows and a new one doesn't, and the other way round:
    `(part, whose, line)`. What the map says that only one tab knows is left
    out, once that tab `asked` for it."""
    found = []
    alone = [([(at, pattern(one[name])) for name, at in (("k", 0), ("says", 1), ("section", 3)) if name in one], one) for one in whole.alone]

    def is_alone(line: tuple[str, ...]) -> bool:
        return any(all(says.fullmatch(line[at]) for at, says in fits) and asked(one, line[0]) for fits, one in alone)

    for part in new:
        one, other = ([tuple(line) for line in side.get(part, []) if not PASSING.match(line[1]) and not is_alone(line)]
                      for side in (own, new))
        if one == other:
            continue
        left = list(other)
        for line in one:
            if line in left:
                left.remove(line)
            else:
                found.append((part, "the open tab", _text(line)))
        found += [(part, "a new tab", _text(line)) for line in left]
        if not found:
            at = next(i for i, (a, b) in enumerate(zip(one, other, strict=False)) if a != b)
            found.append((part, "the open tab", f"in another order, from “{one[at][1]}” on"))
    return found


def alone(found: list[tuple[str, str, str]], own: Shows, new: Shows) -> str:
    """The one thing in which both tabs differ, when that has a name of its
    own. What isn't in the transcript is a sum's rest, and has a line of its
    own in the tree."""
    if all(whose == "the open tab" and SELECTED.search(text) for _, whose, text in found) and any("selected:" in text for _, _, text in found):
        return "only what is selected"
    for name, part in ALONE.items():
        both = [{part.sub("", _text(line)) for lines in side.values() for line in lines} for side in (own, new)]
        if any(part.search(text) for _, _, text in found) and all("Not in the transcript" in text or all(part.sub("", text) in shown for shown in both) for _, _, text in found):
            return name
    return ""


def _text(line: list[str] | tuple[str, ...]) -> str:
    return " ".join(filter(None, (line[3], line[1], line[2])))


def region(found: list[tuple[str, str, str]], own: Shows, new: Shows) -> str:
    """Where the first difference is: its part, and the section in it."""
    part, whose, text = found[0]
    lines = own[part] if whose == "the open tab" else new[part]
    for line in lines:
        if _text(line) == text:
            return f"{part}/{line[3]}" if line[3] else part
    return part


AGE = re.compile(r"(under an|\d+) (hour|day)s? ago")


def asked_at(look: Look, path: str) -> float:
    """When what the view shows of this was asked for last, by the walk's time."""
    return max((at / 1000 for name, at in look.known.items() if name.split(" ")[0] == path), default=float("-inf"))


ONCE = {"app/How it got here": "/api/load-tree", "app/Inputs": "/api/inputs", "app/Roadmap": "/api/roadmap"}
"""The parts of a view that have a question of their own, which nobody asks again when the rest changes."""
LATE = {"rail/Erudition": 6.0}
"""What may take longer in every view: day or night chosen in another tab, for which each tab asks every five seconds."""
LOOKS_AT_THE_DAY = 11.0
"""Every ten seconds a tab looks whether "today" is "yesterday" by now."""


@dataclass
class Compared:
    """An open tab beside a new one, and why they may differ. Each reason
    looks up whether it is so; what none explains is named by where it stands."""

    judge: Judge
    tab: Tab
    look: Look
    found: list[tuple[str, str, str]]
    own: Shows
    new: Shows

    @property
    def number(self) -> int:
        return self.judge.stage.tabs.index(self.tab)

    @property
    def thread(self) -> str:
        """The thread that the view shows."""
        return self.look.at.removeprefix("#/thread/") if self.look.at.startswith("#/thread/") else self.tab.thread or ""

    def region(self) -> str:
        return region(self.found[:1], self.own, self.new)

    def was_asked(self, path: str) -> float:
        return asked_at(self.look, path)

    def beside(self) -> list[tuple[str, str, str]]:
        """What differs in the rail and in the title's number, which every view keeps current."""
        names = {re.sub(r"^\(\d+\) ", "", text) for part, _, text in self.found if part == "title"}
        return [one for one in self.found if one[0] == "rail" or one[0] == "title" and len(names) == 1]

    # --- the whole view, by its cause

    def untold(self) -> str:
        return self.judge.untold(self.tab, self.look)

    def day_is_over(self) -> str:
        days = {whose for part, whose, text in self.found if part == "bar" and DAY.fullmatch(text)}
        return "after its day was over" if days == {"the open tab", "a new tab"} and self.judge.midnight > self.was_asked("/api/home") else ""

    def plan_was_of_another(self) -> str:
        """What a person looked at was so for a moment only: the view has what it had before, and is told of no change."""
        loaded = self.was_asked("/api/access")
        before, since = ([what for at, what in self.judge.wanted if (at > loaded) == is_since] for is_since in (False, True))
        is_so = self.region() == "app/What changes" and len(since) > 1 and before[-1:] == since[-1:]
        return "as what waits was gone for a moment" if is_so else ""

    def was_between(self) -> str:
        """The table of the access was loaded while something else waited than
        before and since, and Home, whose news it follows, never heard of that."""
        at_home, at_table, now = ([what for at, what in self.judge.wanted if round(at, 3) < asked][-1:] for asked in (self.was_asked("/api/home"), self.was_asked("/api/access"), float("inf")))
        is_so = self.judge.place(self.look) == "settings access" and at_home == now != at_table
        return "as what waits was gone for a moment" if is_so else ""

    def ages_went_on(self) -> str:
        """The view says how long ago something was, and is drawn anew only when it changed."""
        said = {whose: {AGE.sub("ago", text) for _, side, text in self.found if side == whose} for whose in ("the open tab", "a new tab")}
        is_so = said["the open tab"] == said["a new tab"] and self.judge.midnight > self.was_asked("/api/home") > float("-inf")
        return "as its ages went on" if is_so else ""

    def project_is_gone(self) -> str:
        gone = {line[3] for lines in self.own.values() for line in lines if "Couldn't be read: There is nothing here to show" in _text(line)}
        return "after its project was deleted" if any(not (self.judge.stage.vault / f"01-Projects/{name}/{name}.md").exists() for name in gone) else ""

    def was_changed_here(self) -> str:
        """The person changed a note in its own view, whose text isn't asked for again. Its objectives are others by then."""
        is_so = self.judge.place(self.look) == "note" and any(one["path"] == "/api/objectives" and one["end"] == "done" and one["ended"] / 1000 >= self.was_asked("/api/note") for one in self.look.sent)
        controls = {_text(line) for side in (self.own, self.new) for lines in side.values() for line in lines if line[0]}
        return "which isn't read again once the person changed it there" if is_so and not any(text in controls for _, _, text in self.found) else ""

    def has_drafts(self) -> bool:
        return any(line[0].startswith("approve ") for line in self.new["app"])

    def draft_is_taken_for_handled(self) -> str:
        def section(part: str, whose: str, text: str) -> str:
            return region([(part, whose, text)], self.own, self.new).partition("/")[2]

        around = all(one[0] == "bar" or section(*one).startswith(("Waiting", "Draft Log lines")) for one in self.found)
        own, new = ({line[0] for line in side["app"]} for side in (self.own, self.new))
        mistaken = self.judge.mistaken.get(self.number, set())
        is_left_out = any(f"approve {id}" in new - own for id in mistaken)
        if not is_left_out:  # it is behind "Show all", or the view has no drafts: only the numbers tell
            counts = [one for one in self.found if one[0] == "bar" or not one[2].removeprefix(section(*one)).strip().isdigit()]  # each thing that waits has a number of its own
            mine, its = ([int(number) for _, whose, text in counts if whose == side for number in re.findall(r"\d+", text)] for side in ("the open tab", "a new tab"))
            wait = sum(draft_stands(self.judge.disk(), id)[1] > 0 for id in mistaken)
            is_left_out = bool(wait and mine) and [number + wait for number in mine] == its
        return "as its draft was taken for handled" if around and is_left_out else ""

    # --- one part of it, by its cause

    def wasnt_read(self) -> str:
        """It says that it couldn't be read, and nobody asked again since."""
        says = any(whose == "the open tab" and re.search(r"couldn't be (read|loaded)|^Couldn't be read: |failed\.$", text) for _, whose, text in self.found)
        is_so = any(at > self.look.known.get(name, -1) for name, at in self.look.missed.items()) or any(0 <= at / 1000 - self.judge.unread_at <= 1 for at in self.look.known.values())
        return "which couldn't be read a moment ago" if says and (is_so or self.judge.was_gone(self.number)) else ""

    def is_told_old(self) -> str:
        """The view's own document: its last answer was none, and the page says so and doesn't ask again."""
        about = unquote(self.look.at.partition("?")[0]).partition("/")[2].partition("/")[2]
        name = {"thread": f"/api/thread {about or self.tab.thread}", "project": f"/api/project {about}"}.get(self.judge.place(self.look), "")
        is_so = "Not up to date: " in self.look.text and self.look.missed.get(name, -1) > self.look.known.get(name, -1)
        return "as the last question for it failed" if is_so else ""

    def has_failed(self) -> str:
        """What stands beside every view is Home's document, and so is what
        waits; whether a project's objectives can be changed is a question of
        its own. The last answer to that was none, and nothing here says so."""
        place, name = self.judge.place(self.look), ""
        if self.region().split("/")[0] in ("title", "rail") or place == "waiting":
            name = "/api/home"
        elif place == "project" and self.region() == "app/Objectives":
            name = f"/api/objectives {unquote(self.look.at.partition('?')[0]).removeprefix('#/project/')}"
        is_so = self.look.missed.get(name, -1) > self.look.known.get(name, -1)
        return "as the last question for it failed" if is_so else ""

    def differs_in_one_thing(self) -> str:
        judge, name, is_tree = self.judge, alone(self.found, self.own, self.new), self.region() == "app/How it got here"
        if name == "only what is selected":
            is_so = any("1 selected:" in line[1] for line in self.own["app"]) and sum(line[0].startswith("approve ") for line in self.own["app"]) == 1
        elif name == "only what is declared":
            asked, stage = self.was_asked("/api/load-tree"), judge.stage
            if is_tree and any(since - 1 <= asked <= stage.held_until[rel] + 1 for rel, since in stage.held_from.items()):
                return "as a note was held when it was asked for"
            is_so = is_tree and judge.moved_at > asked
        elif name == "only a number":
            is_so = is_tree and judge.grew.get(self.thread, float("-inf")) >= self.was_asked("/api/load-tree") - 3
        else:  # who changed it: only a tab that saw its thread since knows what the thread did
            is_so = any(name == f"/api/thread {self.tab.thread}" for name in self.look.known) and judge.grew.get(self.tab.thread or "", float("-inf")) > float("-inf")
        return name if name and is_so else ""

    def session_is_new(self) -> str:
        return "after a new session began" if self.region().startswith("app/Story") and self.judge.renewed.get(self.thread, float("-inf")) >= self.was_asked("/api/routine") - 1 else ""

    def was_answered_elsewhere(self) -> str:
        """Settings and the rail sent two choices as one, and only the last that asked is told what came of it."""
        is_so = self.judge.place(self.look).startswith("settings") and not self.look.open and any(where.startswith("set-") and text == "Saving" for where, text in self.look.rows)
        return "which waits for an answer that another control got" if is_so else ""

    def answers_crossed(self) -> str:
        """Two changes of one kind were on their way at one time, just before."""
        kind = "/api/settings" if self.judge.place(self.look).startswith("settings") else "/api/objectives"
        them = [one for one in self.look.sent if one["path"] == kind and one["end"] in ("done", "refused") and one["ended"] / 1000 > self.judge.stage.elapsed - 60]
        return "as two answers crossed" if any(one["began"] < other["began"] < one["ended"] for one in them for other in them) else ""

    def offers_no_look(self) -> str:
        """What was applied here stands in the place where the page offers to look at what waits."""
        keys = [{line[0] for line in side["app"]} for side in (self.own, self.new)]
        is_so = any(line[3] == "Applied" for line in self.own["app"]) and "access look" in keys[1] - keys[0]
        return "as something was applied there before" if is_so else ""

    def answer_was_lost(self) -> str:
        """The last change of an objective here was done, and nobody told the page so."""
        them = [one["end"] for one in self.look.sent if one["path"] == "/api/objectives"]
        is_so = self.judge.place(self.look) == "objectives" and them[-1:] == ["lost"]
        return "after the answer to its last change was lost" if is_so else ""


def differs(judge: Judge, tab: Tab, look: Look) -> Finding | None:
    """Whether an open tab shows something else than a new one, once more after
    two seconds, as what works beside the server can take its time."""
    stage, place = judge.stage, judge.map.place_of(look.at)
    if place is None or not _can_be_compared(judge, look):
        return None
    late, number = {**LATE, **place.get("late", {})}, judge.stage.tabs.index(tab)
    one = Compared(judge, tab, look, *_twice(judge, tab, look, late))
    if not one.found:
        judge.is_current(number, look.at)
        judge.switch_is_so(tab)
        return None
    is_followed, why = stays_current(place, tab.account), one.day_is_over()
    if beside := [] if why else one.beside():
        one.found, is_followed = beside, True
    name, where = place["name"], "" if why else one.region()
    if why:
        pass
    elif not is_followed and judge.shown.get(number) != look.at:
        tab.run("() => __walk.comesBack()")
        stage.settle(QUIET)
        again = Compared(judge, tab, look, *_twice(judge, tab, look, late))
        if not again.found or tab.run("() => __walk.forms()"):  # a form that only this tab has came up again with what it missed
            where, why = "", one.was_between() or "until its tab is shown again"
        else:
            one, where = again, again.region()
    elif is_followed:
        others = [each for each in one.found if region([each], one.own, one.new) not in place.get("once", ())]
        if not others and max(one.was_asked("/api/inputs"), one.was_asked("/api/roadmap")) <= max([judge.others_at, *judge.stage.held_until.values()]):
            why = "until the view is entered again"
        elif others:
            one.found = others
            where = one.region()
    if not why:
        for cause in (one.untold, one.is_told_old, one.project_is_gone, one.draft_is_taken_for_handled, one.was_changed_here):
            if why := cause():
                name, where = "any" if "draft" in why and not one.has_drafts() else name, ""
                break
    if not why and number in judge.broken:
        where, why = "", "after a script failed"
    if not why and (why := one.has_failed()) and beside:
        name = "any"  # the rail and the title stand beside every view, as the inbox field does
    why = why or one.wasnt_read() or one.differs_in_one_thing() or one.session_is_new() or one.was_answered_elsewhere() or one.answers_crossed() or one.offers_no_look() or one.answer_was_lost() or one.ages_went_on() or one.plan_was_of_another()
    told = [each for whose in ("the open tab", "a new tab") for each in [each for each in one.found if each[1] == whose][:3]]
    lines = [f"{whose} shows “{text[:160]}”" for _, whose, text in told]
    return Finding("R4", "/".join(filter(None, (name, where))) + (f", {why}" if why else ""), "the open tab shows what a new one shows", "; ".join(lines))


def _twice(judge: Judge, tab: Tab, look: Look, late: dict[str, float]) -> tuple[list[tuple[str, str, str]], Shows, Shows]:
    """What differs in a part of the view that differed two seconds before as
    well: a thread turns idle in both tabs, but not at the same moment."""
    number = judge.stage.tabs.index(tab)

    def asked(one: dict[str, Any], key: str) -> bool:
        path, by = one["asked"], one.get("by", "")
        if by and any(pattern(by).fullmatch(one) for one in judge.pressed.get(number, ())):
            return True  # a page that finds no server doesn't get as far as its question
        about = key.partition(" ")[2] if path == "/api/compact" else ""
        return any(name.startswith(path) and about in name for name in (*look.known, *look.missed)) or any(one["path"].startswith(path) and about in one["body"] for one in look.sent)

    parts: set[str] = set()
    for _ in range(4):
        with judge.stage.reference(tab, look.at) as fresh:
            _open_alike(judge.stage, tab, fresh)
            own, new = _both_show(judge, tab, fresh, look)
            found = differences(own, new, judge.map, asked)
        if not found or any(one[0] in parts for one in found):
            break
        parts = {one[0] for one in found}
        tab.run("() => __walk.calm()")
        judge.stage.settle(max([QUIET, LOOKS_AT_THE_DAY - around.since_midnight(judge.stage), *(late.get(region([one], own, new), 0) for one in found)]))
    return [one for one in found if one[0] in parts] or found, own, new


def _both_show(judge: Judge, tab: Tab, fresh: Tab, look: Look) -> tuple[Shows, Shows]:
    """What the open tab shows and what the new one does, without the
    objectives that were ticked in it, which stay there until the person goes
    on, and without what stands around its open forms. A text that a field
    refused stays there as its person's own. An objective whose form is open
    stands past the end of a list that is cut, where the new tab counts it
    under "Show all". A machine that was paired meanwhile stays in the list of
    those to pair as long as a code for it is typed here. An objective that stays where it
    was ticked is counted by "Show all", and takes the place of another in a
    list that is cut. What a person unfolded can be folded again, also once it
    is short, and a line that is a button takes presses as long as it is open or
    has the focus. A group is remembered, but for one that the page said is open or
    folded in this tab alone, and one that the focus holds open: that view is
    held to nothing."""
    number = judge.stage.tabs.index(tab)
    ticked, edited = sorted({*map(bare, judge.ticked_in.get(number, ())), *tab.run("() => __walk.inHand()")}), tab.run("() => __walk.openForms()")
    behind = fresh.run("keys => __walk.cutAway(keys)", tab.run("() => __walk.keysInHand()"))
    own, new = (one.run("([mine, edited, behind]) => __walk.shows(mine, edited, behind)", [ticked, edited, behind]) for one in (tab, fresh))
    if judge.unkept.get(number) or tab.run("() => !!document.activeElement?.closest('.group .cards, .group .others')"):
        stand = [{one["k"]: one["on"] for one in tab_.run("() => __walk.folds()") if one["k"].startswith("group ")} for tab_ in (tab, fresh)]
        if any(stand[0][k] != stand[1][k] for k in stand[0].keys() & stand[1].keys()):
            own["app"] = new["app"] = []
    if judge.ticked.get(number) == look.at:
        groups = [line for shows in (own, new) for line in shows["app"] if line[0].startswith("all group ")]
        for shows in (own, new):  # a group of a project is cut in one of them alone when the others are just as many as it shows
            shows["app"] = [line for line in shows["app"] if line not in groups]
        for part, lines in new.items():
            cut = {line[3] for line in (*lines, *groups) if line[0].startswith(("all objectives ", "all group "))}
            for line in (line for them in (own[part], lines) for line in them if line[0].startswith("all objectives ")):
                line[1] = SMALL.sub("#", line[1])
            left, new[part] = list(own[part]), []
            for line in lines:
                if line in left:
                    left.remove(line)
                elif line[3] in cut:
                    continue  # one more has room in a new tab's list
                new[part].append(line)
    if any(line[1].startswith("Syncing") for shows in (own, new) for line in shows["app"]):
        for shows in (own, new):  # the button is back once the sync ended, which the page asks every two seconds
            shows["app"] = [line for line in shows["app"] if not re.match(r"sync( |$)", line[0])]
    drawn = {line[0] for line in new["app"]}
    for machine in (key.removeprefix("typed code ") for key, value, _ in look.fields if (key or "").startswith("typed code ") and value.strip()):
        if f"pair code {machine}" not in drawn:
            for shows in (own, new):  # one that lost its page has a line without a field in the new tab
                shows["app"] = [line for line in shows["app"] if not (line[3] == "Enter a code" and (line[0].endswith(f" code {machine}") or machine in line[1]))]
    own["app"] = [line for line in own["app"] if not (line[0].startswith("more ") and line[1] == "Less" and line[0] not in drawn)]
    pressed = {one["k"] for one in tab.run("() => __walk.folds()") if one["on"] == "true"} | {tab.run("() => document.activeElement?.dataset?.k")}
    pressed -= {line[0] for line in own["app"] if line[2] == "disabled"}
    new["app"] = [line for line in new["app"] if not (LINES.match(line[0]) and line[2] == "disabled" and line[0] in pressed)]
    refused = [one.k for one in judge.map.controls if "takes" in one.more
               and any(line[0] == one.k and not re.search(rf" {one.more['takes']}$", line[1]) for line in own["app"])]
    if refused:
        own, new = ({part: [line for line in lines if line[0] not in refused] for part, lines in shows.items()} for shows in (own, new))
    return own, new


def _can_be_compared(judge: Judge, look: Look) -> bool:
    """Not while a person types or has selected a text, for which a view waits,
    nor while something is held for its time to undo: the end of the walk waits
    for both, and compares then. Nor while access has ticks that nobody applied
    yet, nor while Home keeps the thread that a person wrote something for, nor
    while the switch turns, which are all this tab's own."""
    if look.writes or judge.place(look) == "out" or any(re.search(r"Approved|Discarded|Saving", text) for text in look.toasts):
        return False
    if look.door and look.door["turning"]:
        return False
    keeps_its_thread = judge.place(look) == "home" and any(value for key, value, _ in look.fields if (key or "").startswith(("compact text ", "text compact ")))
    return not keeps_its_thread and "access back" not in look.keys()


FOLDS = re.compile(r"^(fold |open fills/|all |more |how|commands$|routine$|decisions |decision |entry |earlier |links as |menu |change |rail menu|tick |delete |same delete |remove (?!yes |no )|access look$|others )")
LINES = re.compile(r"^(decision |entry )")


def _names(row: str | None) -> str:
    """The memory of a row in Memories' list: one that is new has two."""
    return re.sub(r"^row (new|memory) ", "", row or "")


def _open_alike(stage: Stage, tab: Tab, fresh: Tab) -> None:
    """Open and close in the new tab what is open and closed in the other,
    choose the memory that is chosen there, and narrow the list as it is
    narrowed there. What an address names is chosen by it in the new tab too,
    so there only the other row of the same memory is pressed. The menu of an
    objective whose form is open has nothing to choose, and stays closed."""
    if (narrowed := tab.run("() => __walk.value('filter')")) and fresh.run("() => __walk.value('filter')") is not None:
        fresh.run("text => __walk.fill('filter', text)", narrowed)
        stage.pass_time(0.1, only=fresh)
    is_named = tab.run("() => new URLSearchParams(location.hash.split('?')[1]).has('open')")
    in_hand = {key.replace("objective ", "menu ", 1) for key in tab.run("() => __walk.keysInHand()")}
    if not tab.run("() => __walk.find('access plan')"):
        in_hand.add("access look")  # it isn't gone because it was pressed
    for _ in range(8):
        own, new = ({one["k"]: one for one in tab_.run("() => __walk.folds()")} for tab_ in (tab, fresh))
        rows = [tab_.run("() => document.querySelectorAll('#story .story > li').length") for tab_ in (tab, fresh)]
        press = [k for k, one in new.items() if FOLDS.match(k) and (
            k in own and (own[k]["on"], own[k]["says"]) != (one["on"], one["says"]) if not re.match(r"all |earlier |links as |more story|delete |same delete |remove |access look", k)
            else re.sub(r"^(same )?delete ", r"\1sure ", k) in own if "delete " in k
            else k.replace("remove ", "remove yes ", 1) in own if k.startswith("remove ")
            else k not in own or k == "more story" and rows[1] < rows[0] or k.startswith("earlier ") and own[k]["says"] != one["says"])]
        press = [k for k in press if (not re.match(r"links as ", k) or k not in own) and k not in in_hand]
        chosen = [tab_.run("() => document.querySelector('.list [aria-current]')?.dataset.k") for tab_ in (tab, fresh)]
        if not press and chosen[0] and chosen[0] != chosen[1] and (not is_named or _names(chosen[0]) == _names(chosen[1])):
            press = chosen[:1]
        if not press or not fresh.run("k => __walk.click(k)", press[0]):
            return
        stage.pass_time(0.1, only=fresh)
        stage.settle(0)

