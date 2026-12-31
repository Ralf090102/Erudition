"""Who may change what on the disk, and what was changed beside it.

"Done" can be true and something else harmed by it: a memory is saved and its
other half is gone. So the whole disk is compared at each look with how it
stood at the last one. What another program wrote meanwhile is the walk's own
doing, and is taken over as it stands (`others`); what another machine pushed
may come with a sync, just as it was pushed. All else has to be the right of
something that a person did in the page: a `Right` names the files, and which
of their lines may go, come, or turn into another one at their place. All the
others stay as they were, in their order. What nobody had a right to is harm.

It knows files as lines: a JSON or TOML file as one line for each value, by its
way there, and text without blank lines, which a write may set anew."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from collections import Counter
from collections.abc import Callable, Container, Iterator
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

Files = dict[str, str]
Lines = list[str]
INDEX = "MEMORY.md"
BOOKS = re.compile(r"my-vault/\.erudition/(?!ui-settings\.json$|ui-machines\.json$|ui-paired\.json$|memory-trash/|memory-keep/|verdicts\.jsonl$|ui-marked[\w-]*\.json$|threads/\w+\.json$)")
"""What the server keeps for itself, and nobody reads as theirs: it isn't held here."""
KINDS = (
    ("my-vault/Daily/", "a Daily"), ("my-vault/00-Inbox/Acme/", "the account's inbox"), ("my-vault/00-Inbox/", "the owner's inbox"), ("my-vault/01-Projects/", "a project's note"),
    ("my-vault/Memory/", "a memory"), ("my-vault/System/", "the access and the machines"), ("my-vault/.erudition/ui-settings.json", "the page's settings"),
    ("my-vault/.erudition/ui-machines.json", "the switch and who is paired"), ("my-vault/.erudition/ui-paired.json", "whose page this machine opens"),
    ("my-vault/.erudition/memory-trash/", "the trash"), ("my-vault/.erudition/memory-keep/", "what was kept"), ("my-vault/.erudition/verdicts", "the record of drafts"),
    ("my-vault/.erudition/ui-marked", "what was seen"), ("my-vault/.erudition/threads/", "whose a thread is"), ("bin/", "what T3 Code was sent"),
)
"""How a file is called in the name of a finding, by what its place begins with."""


def _none(line: str, beside: Lines) -> bool:
    return False


def _any(line: str, beside: Lines) -> bool:
    return True


@dataclass(frozen=True)
class Right:
    """What a person's action may change, and from which tab. A line that may
    both go and come may stand anywhere afterwards: where, is its claim's to judge."""

    tab: int
    verb: str
    files: re.Pattern[str]
    goes: Callable[[str, Lines], bool] = _none
    """Whether this line may go, given the file as it is afterwards."""
    comes: Callable[[str, Lines], bool] = _none
    """Whether this line may come, given the file as it was."""
    turns: Callable[[str, str], bool] = _none  # type: ignore[assignment]
    """Whether this line may become that one, at its place."""
    whole: Callable[[str, Files], bool] | None = None
    """Whether the file may hold this, given all files as they are afterwards."""
    is_new: bool = False
    """Whether it may only make a file, and change none that is there."""


@dataclass(frozen=True)
class Harm:
    verb: str
    rel: str
    seen: str

    @property
    def place(self) -> str:
        return f"{self.verb or 'nothing was done'}, with harm to {kind_of(self.rel)}"


def kind_of(rel: str) -> str:
    if rel.endswith("settings.json") and rel.startswith("home/"):
        return "an account's settings"
    if rel.startswith("home/"):
        return "a memory" if "/memory/" in rel else "a transcript"
    return next((name for begins, name in KINDS if rel.startswith(begins)), "another file")


def _flat(held: Any, at: str = "") -> Iterator[str]:
    if isinstance(held, dict) and held:
        for name in sorted(held):
            yield from _flat(held[name], f"{at}/{name}")
    elif isinstance(held, list) and held:
        for one in held:
            yield from _flat(one, f"{at}/·")
    else:
        yield f"{at}: {json.dumps(held, ensure_ascii=False)}"


SWITCH, PAIRED = "my-vault/.erudition/ui-machines.json", "my-vault/.erudition/ui-paired.json"
"""Whether this machine's page is open to others and to whom, and whose page it opens."""
OWN_REPORT = "my-vault/System/health/my-laptop.json"


def report_of(machine: str) -> str:
    """Where this machine says how it is, and where its page is open."""
    return f"my-vault/System/health/{machine}.json"


def _machines(rel: str, text: str) -> Lines:
    """Whether the page is open, and who is paired. The port, the name,
    Tailscale's entries and the day of the last use are the door's own. No
    line holds a secret or the hash of one."""
    try:
        said = json.loads(text)
        if rel == PAIRED:
            return [f"/{machine}: {_sha(secret)[:12]}" for machine, secret in sorted(said.items())]
        return [f"/on: {json.dumps(said['on'])}", *(f"/paired/{one['name']}: {_sha(one['hash'])[:12]}, since {one['paired']}" for one in said["pairings"])]
    except (ValueError, KeyError, TypeError, AttributeError):
        return ["it can't be read"]


def lines(rel: str, text: str, own_report: str = OWN_REPORT) -> Lines:
    """The text as this module compares it, on the machine whose report this is."""
    if rel in (SWITCH, PAIRED) and text:
        return _machines(rel, text)
    if rel == own_report:  # where its page is open goes with the switch, and is held against that
        return [line for line in lines(".json", text) if not line.startswith("/page: ")]
    if rel.endswith((".json", ".toml", ".lock")) and text:
        try:
            if rel.endswith(".json"):
                return list(_flat(json.loads(text)))
            return [*_flat(tomllib.loads(text)), *(line.strip() for line in text.split("\n") if line.lstrip().startswith("#"))]
        except ValueError:
            pass
    return [line.rstrip() for line in text.split("\n") if line.strip()]


def is_heading(line: str) -> bool:
    return bool(re.match(r"#{1,6} ", line))


def part(them: Lines, heading: str, deeper: bool = False) -> Lines:
    """What stands under this heading, until the next one; with `deeper` also under those below it."""
    if heading not in them:
        return []
    under, level = them[them.index(heading) + 1:], heading.index(" ")
    return under[:next((i for i, line in enumerate(under) if is_heading(line) and (not deeper or line.index(" ") <= level)), len(under))]


def memory_places(found: dict[str, str]) -> dict[str, str]:
    """Each memory file by the id that the page knows it by."""
    ids = {}
    for rel in found:
        if match := re.fullmatch(r"home/\.claude(-(\w+))?/projects/([^/]+)/memory/(.+\.md)", rel):
            place, name = f"{match[2] or 'personal'}/{match[3]}", match[4]
        elif match := re.fullmatch(r"my-vault/Memory/(.+\.md)", rel):
            place, name = "vault", match[1]
        else:
            continue
        if name == INDEX:
            continue
        ids[hashlib.sha256(f"{place}\0{name}".encode()).hexdigest()[:32]] = rel
    return ids


def listed(rel: str, now: Files) -> set[str]:
    """The lines of the list beside this memory that name it."""
    folder, _, name = rel.rpartition("/")
    return {line.strip() for line in now.get(f"{folder}/{INDEX}", "").split("\n") if f"]({name})" in line}


def listed_before(undo: str, now: Files) -> set[str]:
    """The lines that went with a deleted memory, as its record in the trash has them."""
    return {one["line"].strip() for one in json.loads(now.get(f"my-vault/.erudition/memory-trash/{undo}.json", "{}")).get("index", [])}


def list_of(rel: str, now: Files) -> Lines:
    """The list of the memories beside this one."""
    return lines(INDEX, now.get(f"{rel.rpartition('/')[0]}/{INDEX}", ""))


def not_back(rel: str, text: str | None, entries: set[str], now: Files, stood: Lines | None = None) -> str | None:
    """What a memory that was deleted lacks to be as it was. `text` is None
    when there was none by then, `stood` the list as it was, where that is known."""
    if now.get(rel) != text:
        return f"{rel} doesn't hold what went to the trash" if rel in now else "its file is gone"
    if not entries <= listed(rel, now):
        return "the list of the memories doesn't name it again"
    stands = list_of(rel, now)
    return None if [line for line in stands if line in (stood or ())] == [line for line in stood or () if line in stands] else "it stands elsewhere in the list of the memories"


def is_over(mark: str, now: Files) -> bool:
    """What is kept counts for the words that its memories had: once one of
    them has others, the server takes the mark out. It stays for one that
    went, which can come back."""
    kept = json.loads(mark)
    return marks(now).get(kept["id"], kept["text"]) != kept["text"]


def marks(now: Files, beside: str = "") -> dict[str, str]:
    """What the mark of each memory that is to stay says, by its id, and that
    of each group; with `beside` only of this memory, and of the groups that it is in."""
    says = {id: _sha(now[rel]) for id, rel in memory_places(now).items()}
    groups = {_sha("".join(ids))[:16]: _sha(" ".join(f"{id} {says[id]}" for id in ids)) for size in (2, 3, 4) for ids in combinations(sorted(says), size) if not beside or beside in ids}
    return {id: text for id, text in says.items() if beside in ("", id)} | groups


def marks_of(id: str, files: Files) -> dict[str, str]:
    """The marks that keep this memory, or a group that it is in, or the group with this id."""
    return marks(files, id) if id in memory_places(files) else {one: text for one, text in marks(files).items() if one == id}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Ledger:
    files: Files = field(default_factory=dict)
    """The disk as it stood at the last look."""
    rights: list[Right] = field(default_factory=list)
    own_report: str = OWN_REPORT
    sync: Right | None = None
    """What a sync may write once it took in what another machine pushed."""
    merges: Callable[[], int] = lambda: 0
    """How often the vault took such in, as its git has it now."""
    merged: int = 0
    """How often it had by the last look."""

    def heeds_syncs(self, vault: Path, here: str, account: str, approved: Callable[[], dict[str, list[str]]]) -> None:
        self.sync, self.merges = synced(here, account, approved), lambda: merges(vault)
        self.merged = self.merges()

    def may(self, right: Right) -> None:
        self.rights.append(right)

    def others(self, now: Files) -> None:
        """Another program wrote just now, and nothing else happened."""
        self.files = dict(now)

    def end(self, lives: Callable[[Right], bool]) -> None:
        """The rights of what is over end with it."""
        self.rights = [one for one in self.rights if lives(one)]

    def harms(self, now: Files, pushed: Files) -> list[Harm]:
        """What changed since the last look without anybody's right to it. The
        page's server syncs by itself, as a page opens and after each change.
        That right is the oldest, so that harm keeps the name of what a person did."""
        if (merged := self.merges()) > self.merged and self.sync:
            self.rights.insert(0, self.sync)
        self.merged = merged
        found = [harm for rel in sorted({*self.files, *now}) if self.files.get(rel) != now.get(rel) and not BOOKS.match(rel) and (harm := self._harm(rel, now, pushed))]
        self.files = dict(now)
        return found

    def _lines(self, rel: str, text: str) -> Lines:
        return lines(rel, text, self.own_report)

    def _harm(self, rel: str, files: Files, pushed: Files) -> Harm | None:
        was, now = self.files.get(rel), files.get(rel)
        if now is not None and pushed.get(rel) == now:
            return None
        if was is not None and now is None and rel.startswith("my-vault/.erudition/memory-keep/") and is_over(was, files):
            return None
        if rel in (SWITCH, self.own_report) and was and now and self._lines(rel, was) == self._lines(rel, now):  # the door keeps its own books in them
            return None
        rights = [one for one in self.rights if one.files.fullmatch(rel) and not (one.is_new and was is not None)]
        if now is not None and any(one.whole(now, files) for one in rights if one.whole):
            return None
        before, after = _left(self._lines(rel, was or ""), self._lines(rel, now or ""), rights)
        if rights and len(before) == len(after) and all(one == other or any(right.turns(one, other) for right in rights) for one, other in zip(before, after, strict=True)):
            return None
        verb = (rights or self.rights)[-1].verb if self.rights else ""
        return Harm(verb, rel, _told(rel, before, after, was is None, now is None, lambda one, other: any(right.turns(one, other) for right in rights)))


def _left(before: Lines, after: Lines, rights: list[Right]) -> tuple[Lines, Lines]:
    """The lines of both that stay where they are, or should have."""
    goes, comes = Counter(before) - Counter(after), Counter(after) - Counter(before)
    may_go = {line for line in before if any(one.goes(line, after) for one in rights)}
    may_come = {line for line in after if any(one.comes(line, before) for one in rights)}
    for one, other in [(one, other) for one in goes for other in comes if any(right.turns(one, other) for right in rights)]:
        if goes[one] > 0 < comes[other] and (one in may_go) != (other in may_come):  # it became the other one, where it stands: neither went or came alone
            goes[one] -= 1
            comes[other] -= 1
    stay: list[Lines] = []
    for whole, moved, may in ((before, goes, may_go), (after, comes, may_come)):
        stay.append([])
        for line in whole:
            if line in may_go and line in may_come:
                continue
            if line in may and moved[line]:
                moved[line] -= 1
                continue
            stay[-1].append(line)
    return stay[0], stay[1]


def _told(rel: str, before: Lines, after: Lines, is_new: bool, is_gone: bool, turns: Callable[[str, str], bool]) -> str:
    """The first line that went, or came, or stands elsewhere now. One that
    became another by right is neither gone nor new."""
    left = list(after)
    lost = [line for line in before if line not in left or left.remove(line)]  # type: ignore[func-returns-value]
    for line in list(lost):
        if other := next((one for one in left if turns(line, one)), None):
            lost.remove(line)
            left.remove(other)
    if lost:
        return f"{rel}: “{lost[0][:120]}” is gone{f', with {len(lost) - 1} lines more' if len(lost) > 1 else ''}"
    if left:
        return f"{rel}{' is new and' if is_new else ''}: “{left[0][:120]}” was written"
    if is_new or is_gone:
        return f"{rel} is {'new' if is_new else 'gone'}"
    moved = next((line for line, other in zip(before, after, strict=False) if line != other), "")
    return f"{rel}: “{moved[:120]}” stands elsewhere"


# --- the rights of what a page can do ---------------------------------------------------------------


def plain(text: str) -> str:
    """A text without what a field, a form or a file may set anew in it."""
    return re.sub(r"\s+", " ", text.replace("→", "->")).strip()


OBJECTIVE = re.compile(r"(?P<lead>\s*- \[)(?P<box>.)\] (?P<words>.*?)(?P<day> ✅ \d{4}-\d\d-\d\d)?$")


def words_of(line: str) -> str:
    """What an objective says, without its box and its day."""
    match = OBJECTIVE.match(line)
    return match["words"] if match else line


def _files(*places: str) -> re.Pattern[str]:
    return re.compile("|".join(places))


LOG, WAITING = "## Log", "## Log (pending)"
DRAFT = re.compile(r"- \[\[(?P<project>[^\]]*)\]\] .* \((?P<source>[^(),]*)(?:, (?P<account>[^()]*))?\) (?P<id>\^\S+)$")


def approved(draft: str, what: str, outcome: str, account: str) -> str:
    """The line of the Log that a draft becomes once a person gave it these
    words: its project stays, unless the words begin with another one, no other
    link, arrow or id stands in it, and an account that changed it is named."""
    match = DRAFT.match(draft)
    if not match:
        return ""
    said = " ".join(" → ".join(filter(None, (what.strip(), outcome.strip()))).split())
    project, said = found.groups() if (found := re.match(r"\[\[([^\]]+)\]\]\s+(.*)$", said)) else (match["project"], said)
    parts = [re.sub(r"(^|\s)\^(?=\S)", r"\1", one.replace("[[", "[").replace("]]", "]").replace("→", "->")).strip() for one in said.partition("→")[::2]]
    by = ", ".join(filter(None, (match["source"], account or match["account"])))
    return f"- [[{project}]] {' → '.join(filter(None, parts))} ({by}) {match['id']}"


def drafts(tab: int, verb: str, id: str, files: Files, asked: Container[str] = ()) -> list[Right]:
    """This draft goes from what waits, to the Log of its own day when it is
    approved. The heading of what waits goes with the last one: `asked` are the
    drafts that somebody approved or discarded, as their lines stand in the Log by then."""
    own, own_days = f" ^{id}", [rel for rel, text in files.items() if rel.startswith("my-vault/Daily/") and any(line.endswith(f" ^{id}") for line in part(lines(rel, text), WAITING))]

    waited = {line for rel in own_days for line in part(lines(rel, files[rel]), WAITING) if line.endswith(own)}

    def goes(line: str, after: Lines) -> bool:
        return line.endswith(own) or line == WAITING and not any(other in after for rel in own_days for other in part(lines(rel, files[rel]), WAITING) if not other.endswith(own) and other.rpartition(" ^")[2] not in asked)

    def comes(line: str, before: Lines) -> bool:
        return verb == "approve" and (line.endswith(own) or line == LOG and LOG not in before)

    def decided(line: str, before: Lines) -> bool:
        said = json.loads(line)
        was_kept = said["final"] is not None
        return said["id"] == id and said["draft"] in waited and was_kept is (verb == "approve") and (said["final"].endswith(own) and said["verdict"] in ("approved", "edited") if was_kept else said["verdict"] == "discarded")

    return [Right(tab, verb, _files(*map(re.escape, own_days or ["-"])), goes, comes), Right(tab, verb, _files(r"my-vault/\.erudition/verdicts\.jsonl"), comes=decided)]


def seen(tab: int, account: str) -> list[Right]:
    """Until when this account has seen what is new."""
    return [Right(tab, "mark", _files(rf"my-vault/\.erudition/ui-marked{'-' + account if account else ''}\.json"), whole=lambda held, now: True)]


def capture(tab: int, folder: str, text: str) -> list[Right]:
    """One new file with this text, and nothing else, in the inbox of its own account."""
    def is_it(held: str, now: Files) -> bool:
        head, _, line = held.partition("\n---\n")
        return plain(line) == plain(text) and bool(re.fullmatch(r"---\ntype: capture\ncaptured: .+", head))

    return [Right(tab, "add", _files(rf"my-vault/{re.escape(folder)}/[^/]+\.md"), whole=is_it, is_new=True)]


def tick(tab: int, rel: str, words: str) -> list[Right]:
    """The box and the day of the line that says this, where it stands. One
    that is open again has no day."""
    def turns(was: str, now: str) -> bool:
        one, other = OBJECTIVE.match(was), OBJECTIVE.match(now)
        return bool(one and other and one["lead"] == other["lead"] and one["box"] != other["box"] and one["words"] == other["words"] and plain(one["words"]) == plain(words)
                    and not (other["box"] == " " and other["day"]))

    return [Right(tab, "tick", _files(re.escape(rel)), turns=turns)]


def reword(tab: int, rel: str, *words: str) -> list[Right]:
    """The words of one line, from one of these to another, where it stands and with its box and its day."""
    own = {*map(plain, words)}

    def turns(was: str, now: str) -> bool:
        one, other = OBJECTIVE.match(was), OBJECTIVE.match(now)
        return bool(one and other and (one["lead"], one["box"], one["day"]) == (other["lead"], other["box"], other["day"]) and {plain(one["words"]), plain(other["words"])} <= own)

    return [Right(tab, "reword", _files(re.escape(rel)), turns=turns)]


def below(them: Lines, words: str) -> Lines:
    """The lines that belong to the objective that says this: those after it that stand deeper."""
    at = next((i for i, line in enumerate(them) if OBJECTIVE.match(line) and plain(words_of(line)) == plain(words)), None)
    if at is None:
        return []
    rest, deep = them[at + 1:], _deep(them[at])
    return rest[:next((i for i, line in enumerate(rest) if _deep(line) <= deep), len(rest))]


def _deep(line: str) -> int:
    return len(line) - len(line.lstrip())


def move(tab: int, rel: str, words: str, to: str, files: Files) -> list[Right]:
    """The line that says this, with what stands below it, and the heading that it comes under where there was none."""
    own = {line.strip() for line in below(lines(rel, files.get(rel, "")), words)}

    def is_it(line: str, beside: Lines) -> bool:
        return line.strip() in own or bool(OBJECTIVE.match(line)) and plain(words_of(line)) == plain(words)

    return [Right(tab, "move", _files(re.escape(rel)), is_it, lambda line, before: is_it(line, before) or line == f"### {to}" and line not in before)]


def new_objective(tab: int, rel: str, words: str) -> list[Right]:
    """One open line that says this, and the headings that it comes under where there were none."""
    def comes(line: str, before: Lines) -> bool:
        match = OBJECTIVE.fullmatch(line)
        return bool(match and match["box"] == " " and plain(match["words"]) == plain(words)) or line in ("## Objectives", "### Now") and line not in before

    return [Right(tab, "add an objective", _files(re.escape(rel)), comes=comes)]


def memory(tab: int, rel: str, text: str) -> list[Right]:
    """The whole file, for this text alone."""
    return [Right(tab, "save", _files(re.escape(rel)), whole=lambda held, now: lines(rel, held) == lines(rel, text))]


def memory_gone(tab: int, verb: str, rel: str, text: str, files: Files, undo: str = "") -> list[Right]:
    """A memory goes to its own place in the trash or comes back from there,
    each as a whole, with its lines in the list of them."""
    folder, _, name = rel.rpartition("/")
    id = next((id for id, one in memory_places({rel: ""}).items()), "")
    undo = undo or _sha(f"{id}\0{_sha(text)}")[:32]
    entries = listed(rel, files) | listed_before(undo, files)
    trash = rf"my-vault/\.erudition/memory-trash/{undo}"

    def is_gone(line: str, after: Lines) -> bool:
        return not after

    def is_noted(held: str, now: Files) -> bool:
        said = json.loads(held)
        return (said["id"], said["name"], said["version"]) == (id, name, _sha(text)) and {one["line"].strip() for one in said["index"]} <= entries

    def is_listed(line: str, beside: Lines) -> bool:
        return line.strip() in entries

    return [Right(tab, verb, _files(re.escape(rel), rf"{trash}\.md"), is_gone, whole=lambda held, now: held == text),
            Right(tab, verb, _files(rf"{trash}\.json"), is_gone, whole=is_noted),
            Right(tab, verb, _files(re.escape(f"{folder}/{INDEX}")), is_listed, is_listed)]


def kept(tab: int, account: str, id: str, files: Files) -> list[Right]:
    """The mark that this memory, or a group that it is in, is to stay as it
    is. Without an id all of the account's marks go."""
    place = rf"my-vault/\.erudition/memory-keep/{account or 'personal'}/"
    if not id:
        return [Right(tab, "keep", _files(rf"{place}\w+\.json"), lambda line, after: not after)]
    own = marks_of(id, files)

    def says(held: str, now: Files) -> bool:
        said = json.loads(held)
        return own.get(said["id"]) == said["text"]

    return [Right(tab, "keep", _files(rf"{place}({'|'.join(own) or '-'})\.json"), whole=says)]


def sent(tab: int, thread: str, text: str) -> list[Right]:
    """One message to this thread, which asks for a compaction with these words."""
    return [Right(tab, "compact", _files(r"bin/t3-sent/\d+"), whole=lambda held, now: plain(held) == plain(f"{thread}\n/compact {text}"), is_new=True)]


def switch(tab: int, account: str, names: list[str]) -> list[Right]:
    """These servers and skills in the settings of this account."""
    own = {f'/permissions/deny/·: "mcp__{name}"' for name in names} | {"/permissions/deny: []", "/permissions: {}", "/skillOverrides: {}", ": {}"}

    def is_it(line: str, beside: Lines) -> bool:
        return line in own or any(line.startswith(f"/skillOverrides/{name}: ") for name in names)

    return [Right(tab, "switch", _files(rf"home/\.claude{'-' + account if account else ''}/settings\.json"), is_it, is_it)]


UNSET = {"accent": "", "appearance": "system", "breakdown_open": "largest", "idle_hours": 2, "motion": "system", "near_limit": 80, "new_versions": "daily",
         "open_in_threads": True, "theme": "ridge", "today_lines": 12}
"""What the settings are until somebody sets them: all are written with the first."""


def setting(tab: int, account: str, name: str, was: str) -> list[Right]:
    """One setting of this account, and each that it hadn't, as it is unset."""
    who = account or "personal"
    had = json.loads(was or "{}").get(who, {})
    free = {f"/{who}/{one}: {json.dumps(value)}" for one, value in UNSET.items() if one not in had} | {f"/{who}/open_groups: []"}

    def is_it(line: str, beside: Lines) -> bool:
        return line.startswith(f"/{who}/{name}: ") or line in free

    return [Right(tab, "set", _files(r"my-vault/\.erudition/ui-settings\.json"), is_it, is_it)]


def fold(tab: int, account: str, group: str) -> list[Right]:
    """This group among those that the account left open."""
    who = account or "personal"
    own = {f'/{who}/open_groups/·: "{group}"', f"/{who}/open_groups: []", f"/{who}: {{}}", ": {}"}

    def is_it(line: str, beside: Lines) -> bool:
        return line in own

    return [Right(tab, "fold", _files(r"my-vault/\.erudition/ui-settings\.json"), is_it, is_it)]


MANIFEST, IN_FORCE = "my-vault/System/machines.toml", "my-vault/System/access.lock"
"""Where a person says who may do what, beside much else, and what of it is approved."""
SAYS_WHO = ("accounts", "zones")
CLOSED = ("my-vault", "home/.claude/projects")
"""What Claude Code may never open for an account that isn't the owner's: the vault, and the owner's transcripts and memories."""
OWN_REPO = "code/Shop-Site"
"""What it may open as long as the account may read the zone that this belongs to."""


def rules(here: str, *places: str) -> set[str]:
    """The rules that close these, in a world that stands `here`."""
    return {f"{what}(/{here}/{place}/**)" for what in ("Read", "Edit") for place in places}


def is_in_force(held: str, now: Files) -> bool:
    """Whether what is approved gives each account and each zone just what the manifest says."""
    approved, wanted = tomllib.loads(held), tomllib.loads(now.get(MANIFEST, ""))
    return all(set(approved.get(kind, {})) - {"personal"} == set(wanted.get(kind, {})) - {"personal"}
               and all(approved[kind][name].get(key) == value for name, one in wanted.get(kind, {}).items() if name in approved[kind] for key, value in one.items())
               for kind in SAYS_WHO)


def access(tab: int, here: str) -> list[Right]:
    """What the manifest grants the accounts and nothing else of it, the
    approved access as the manifest has it then, and the rules that go with it."""
    def is_a_grant(line: str, beside: Lines) -> bool:
        return bool(re.match(r"/accounts/[^/]+/grants\b", line))

    return [Right(tab, "apply", _files(re.escape(MANIFEST)), is_a_grant, is_a_grant), Right(tab, "apply", _files(re.escape(IN_FORCE)), whole=is_in_force),
            closes_what_is_approved(tab, here)]


def closed_to(account: str, zones: dict[str, list[str]], here: str) -> set[str]:
    """The rules that close the account's own repo, by what it is given in each zone."""
    own, may = rules(here, OWN_REPO), zones.get(f"professional/{account}", [])
    return own if "read" not in may else set() if "write" in may else {rule for rule in own if rule.startswith("Edit(")}


def _closes(here: str) -> Callable[[str, Lines], bool]:
    """A rule for a place of the vault, of the owner's or of T3 Code's that
    Claude Code may not open for an account."""
    closes = re.compile(rf'/permissions/deny/·: "(Read|Edit)\(/{re.escape(here)}/(my-vault|home/\.claude|home/\.t3)/')
    return lambda line, beside: bool(closes.match(line))


def closes_what_is_approved(tab: int, here: str) -> Right:
    """Whether Claude Code may open the account's own repo goes with the
    access that is applied, and is the claim's to judge."""
    is_closed, own = _closes(here), {f'/permissions/deny/·: "{rule}"' for rule in rules(here, OWN_REPO)}
    return Right(tab, "apply", _files(r"home/\.claude-[\w-]+/settings\.json"), lambda line, after: line == "/permissions/deny: []" or line in own,
                 lambda line, before: line in own or is_closed(line, before))


def merges(vault: Path) -> int:
    """How often this vault took in what was pushed elsewhere. Git writes that
    down beside its branch, and nothing of a look that found nothing new."""
    book = vault / ".git/logs/HEAD"
    return book.read_text(encoding="utf-8").count("\tmerge ") if book.exists() else 0


def synced(here: str, account: str, approved: Callable[[], dict[str, list[str]]]) -> Right:
    """A sync that brings something may have brought a change of access, and
    writes the rules for what is approved by then. It opens and closes the
    account's own repo as that says, and never otherwise."""
    is_closed, own = _closes(here), {f'/permissions/deny/·: "{rule}"': rule for rule in rules(here, OWN_REPO)}

    def goes(line: str, after: Lines) -> bool:
        return line == "/permissions/deny: []" or line in own and own[line] not in closed_to(account, approved(), here)

    def comes(line: str, before: Lines) -> bool:
        return own[line] in closed_to(account, approved(), here) if line in own else is_closed(line, before)

    return Right(-1, "sync", _files(re.escape(f"home/.claude-{account}/settings.json")), goes, comes)


def turned(tab: int, own_report: str = OWN_REPORT) -> list[Right]:
    """Whether this machine's page is open to its owner's other machines. They
    hear it by this machine's report, which says with it what its last checks
    came to."""
    def is_it(line: str, beside: Lines) -> bool:
        return line.startswith("/on: ")

    return [Right(tab, "turn", _files(re.escape(SWITCH)), is_it, is_it), Right(tab, "turn", _files(re.escape(own_report)), _any, _any)]


def unpaired(tab: int, name: str) -> list[Right]:
    """This machine is paired no longer, and every other one is."""
    return [Right(tab, "unpair", _files(re.escape(SWITCH)), lambda line, after: line.startswith(f"/paired/{name}: "))]


def comes_in(machines: Container[str]) -> Right:
    """What this machine's own door may write as codes are typed at others:
    the pairing of each that it lets in, in place of the one that it had."""
    def is_its(line: str, beside: Lines) -> bool:
        return line.startswith("/paired/") and line.removeprefix("/paired/").partition(": ")[0] in machines

    return Right(-1, "a code typed there", _files(re.escape(SWITCH)), is_its, is_its)


def paired(tab: int, machine: str, verb: str = "pair") -> list[Right]:
    """The secret by which this machine opens that one's page: another one, or
    none any more once that machine says that it isn't paired."""
    def is_it(line: str, beside: Lines) -> bool:
        return line.startswith(f"/{machine}: ")

    return [Right(tab, verb, _files(re.escape(PAIRED)), is_it, is_it if verb == "pair" else _none)]
