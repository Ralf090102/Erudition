"""Who may change what on the disk, and what was changed beside it.

"Done" can be true and something else harmed by it: a memory is saved and its
other half is gone. So the whole disk is compared at each look with how it
stood at the last one. What another program wrote meanwhile is the walk's own
doing, and is taken over as it stands (`others`); what another machine pushed
may come with a sync, just as it was pushed. All else has to be the right of
something that a person did in the page: a `Right` names the files and the lines
in them. A line that nobody had a right to is harm.

It knows files as lines: a JSON file as one line for each value, by its way
there, and text without blank lines, which a write may set anew."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

Files = dict[str, str]
INDEX = "MEMORY.md"
BOOKS = re.compile(r"my-vault/\.erudition/(?!ui-settings\.json$|memory-trash/|memory-keep/|verdicts\.jsonl$)")
"""What the server keeps for itself, and nobody reads as theirs: it isn't held here."""
KINDS = (
    ("my-vault/Daily/", "a Daily"), ("my-vault/00-Inbox/Acme/", "the account's inbox"), ("my-vault/00-Inbox/", "the owner's inbox"), ("my-vault/01-Projects/", "a project's note"),
    ("my-vault/Memory/", "a memory"), ("my-vault/System/", "the access and the machines"), ("my-vault/.erudition/ui-settings.json", "the page's settings"),
    ("my-vault/.erudition/memory-trash/", "the trash"), ("my-vault/.erudition/memory-keep/", "what was kept"), ("my-vault/.erudition/verdicts", "the record of drafts"),
    ("bin/", "what T3 Code was sent"),
)
"""How a file is called in the name of a finding, by what its place begins with."""


@dataclass(frozen=True)
class Right:
    """What a person's action may change, and from which tab."""

    tab: int
    verb: str
    files: re.Pattern[str]
    lines: Callable[[str], bool]
    """Which of their lines may come, go or move."""
    texts: tuple[str, ...] = ()
    """What such a file may hold as a whole afterwards."""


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


def lines(rel: str, text: str) -> list[str]:
    """The text as this module compares it."""
    if rel.endswith(".json") and text:
        try:
            return list(_flat(json.loads(text)))
        except ValueError:
            pass
    return [line.rstrip() for line in text.split("\n") if line.strip()]


def is_heading(line: str) -> bool:
    return bool(re.match(r"#{2,3} ", line))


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


def not_back(rel: str, text: str | None, entries: set[str], now: Files) -> str | None:
    """What a memory that was deleted lacks to be as it was. `text` is None
    when there was none by then."""
    if now.get(rel) != text:
        return f"{rel} doesn't hold what went to the trash" if rel in now else "its file is gone"
    return None if entries <= listed(rel, now) else "the list of the memories doesn't name it again"


def is_over(mark: str, now: Files) -> bool:
    """What is kept counts for the words that its memories had: once one of
    them has others, the server takes the mark out. It stays for one that
    went, which can come back."""
    kept, says = json.loads(mark), {id: _sha(now[rel]) for id, rel in memory_places(now).items()}
    for ids in (ids for size in (2, 3, 4) for ids in combinations(sorted(says), size) if _sha("".join(ids))[:16] == kept["id"]):
        says[kept["id"]] = _sha(" ".join(f"{id} {says[id]}" for id in ids))
        break
    return says.get(kept["id"], kept["text"]) != kept["text"]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Ledger:
    files: Files = field(default_factory=dict)
    """The disk as it stood at the last look."""
    rights: list[Right] = field(default_factory=list)

    def may(self, right: Right) -> None:
        self.rights.append(right)

    def others(self, now: Files) -> None:
        """Another program wrote just now, and nothing else happened."""
        self.files = dict(now)

    def end(self, lives: Callable[[Right], bool]) -> None:
        """The rights of what is over end with it."""
        self.rights = [one for one in self.rights if lives(one)]

    def harms(self, now: Files, pushed: Files) -> list[Harm]:
        """What changed since the last look without anybody's right to it."""
        found = [harm for rel in sorted({*self.files, *now}) if self.files.get(rel) != now.get(rel) and not BOOKS.match(rel) and (harm := self._harm(rel, now, pushed))]
        self.files = dict(now)
        return found

    def _harm(self, rel: str, files: Files, pushed: Files) -> Harm | None:
        was, now = self.files.get(rel), files.get(rel)
        if was is None and now is not None and pushed.get(rel) == now:
            return None
        if was is not None and now is None and rel.startswith("my-vault/.erudition/memory-keep/") and is_over(was, files):
            return None
        rights = [one for one in self.rights if one.files.fullmatch(rel)]
        after = lines(rel, now or "")
        if any(lines(rel, text) == after for one in rights for text in one.texts):
            return None
        before, after = ([line for line in them if not any(one.lines(line) for one in rights)] for them in (lines(rel, was or ""), after))
        if before == after and rights:
            return None
        verb = (rights or self.rights)[-1].verb if self.rights else ""
        return Harm(verb, rel, _told(rel, before, after, was is None, now is None))


def _told(rel: str, before: list[str], after: list[str], is_new: bool, is_gone: bool) -> str:
    """The first line that went, or came, or stands elsewhere now."""
    left = list(after)
    lost = [line for line in before if line not in left or left.remove(line)]  # type: ignore[func-returns-value]
    if lost:
        return f"{rel}: “{lost[0][:120]}” is gone{f', with {len(lost) - 1} lines more' if len(lost) > 1 else ''}"
    if left:
        return f"{rel}{' is new and' if is_new else ''}: “{left[0][:120]}” was written"
    return f"{rel} {'is new' if is_new else 'is gone' if is_gone else 'has its lines in another order'}"


# --- the rights of what a page can do ---------------------------------------------------------------


def plain(text: str) -> str:
    """A text without what a field, a form or a file may set anew in it."""
    return re.sub(r"\s+", " ", text.replace("→", "->")).strip()


def words_of(line: str) -> str:
    """What an objective says, without its box and its day."""
    return re.sub(r"(^\s*- \[.\] )|( ✅ \d{4}-\d\d-\d\d$)", "", line)


def _files(*places: str) -> re.Pattern[str]:
    return re.compile("|".join(places))


def drafts(tab: int, verb: str, ids: list[str]) -> list[Right]:
    """The lines of these drafts, and no other's."""
    ends = tuple(f" ^{id}" for id in ids)
    return [Right(tab, verb, _files(r"my-vault/Daily/[^/]+\.md"), lambda line: line.endswith(ends) or line in ("## Log", "## Log (pending)")),
            Right(tab, verb, _files(r"my-vault/\.erudition/verdicts\.jsonl"), lambda line: any(f'"id": "{id}"' in line for id in ids))]


def capture(tab: int, folder: str, text: str) -> list[Right]:
    """One new file with this text in the inbox of its own account."""
    own = {line.strip() for line in text.split("\n")}
    return [Right(tab, "add", _files(rf"my-vault/{re.escape(folder)}/[^/]+\.md"), lambda line: line.strip() in own or bool(re.match(r"---$|type: capture$|captured: ", line)))]


def objective(tab: int, verb: str, rel: str, *words: str) -> list[Right]:
    """The lines that say this, before it or after it, and the heading that they come under."""
    return [Right(tab, verb, _files(re.escape(rel)), lambda line: line.startswith("### ") or plain(words_of(line)) in {*map(plain, words)})]


def memory(tab: int, rel: str, text: str) -> list[Right]:
    """The whole file, for this text alone."""
    return [Right(tab, "save", _files(re.escape(rel)), lambda line: False, (text,))]


def memory_gone(tab: int, verb: str, rel: str, text: str) -> list[Right]:
    """A memory goes to the trash or comes back from there, with its line in the list of them."""
    folder, _, name = rel.rpartition("/")
    own = set(lines(rel, text))
    return [Right(tab, verb, _files(re.escape(rel), r"my-vault/\.erudition/memory-trash/\w+\.md"), own.__contains__),
            Right(tab, verb, _files(r"my-vault/\.erudition/memory-trash/\w+\.json"), lambda line: line.startswith("/")),
            Right(tab, verb, _files(re.escape(f"{folder}/MEMORY.md")), lambda line: f"({name})" in line)]


def kept(tab: int, account: str) -> list[Right]:
    return [Right(tab, "keep", _files(rf"my-vault/\.erudition/memory-keep/{account or 'personal'}/\w+\.json"), lambda line: True)]


def sent(tab: int, thread: str) -> list[Right]:
    """A message to this thread. What it holds is the claim's to judge."""
    return [Right(tab, "compact", _files(r"bin/t3-sent/\d+"), lambda line: line == thread or line.startswith("/compact"))]


def switch(tab: int, account: str, names: list[str]) -> list[Right]:
    """These servers and skills in the settings of this account."""
    own = {f'/permissions/deny/·: "mcp__{name}"' for name in names} | {"/permissions/deny: []", "/permissions: {}", "/skillOverrides: {}", ": {}"}
    return [Right(tab, "switch", _files(rf"home/\.claude{'-' + account if account else ''}/settings\.json"),
                  lambda line: line in own or any(line.startswith(f"/skillOverrides/{name}: ") for name in names))]


UNSET = {"accent": "", "appearance": "system", "breakdown_open": "largest", "idle_hours": 2, "motion": "system", "near_limit": 80, "new_versions": "daily",
         "open_in_threads": True, "theme": "ridge", "today_lines": 12}
"""What the settings are until somebody sets them: all are written with the first."""


def setting(tab: int, account: str, name: str, was: str) -> list[Right]:
    """One setting of this account, and each that it hadn't, as it is unset."""
    who = account or "personal"
    had = json.loads(was or "{}").get(who, {})
    free = {f"/{who}/{one}: {json.dumps(value)}" for one, value in UNSET.items() if one not in had} | {f"/{who}/open_groups: []"}
    return [Right(tab, "set", _files(r"my-vault/\.erudition/ui-settings\.json"), lambda line: line.startswith(f"/{who}/{name}: ") or line in free)]


def fold(tab: int, account: str, group: str) -> list[Right]:
    """This group among those that the account left open."""
    who = account or "personal"
    own = {f'/{who}/open_groups/·: "{group}"', f"/{who}/open_groups: []", f"/{who}: {{}}", ": {}"}
    return [Right(tab, "fold", _files(r"my-vault/\.erudition/ui-settings\.json"), own.__contains__)]


def access(tab: int) -> list[Right]:
    """The approved access, the change that waited for it, and the folders that Claude Code may not open for an account."""
    return [Right(tab, "apply", _files(r"my-vault/System/(access\.lock|machines\.toml)"), lambda line: True),
            Right(tab, "apply", _files(r"home/\.claude[\w-]*/settings\.json"), lambda line: bool(re.match(r'/permissions/deny(/·: "(?!mcp__)|: \[)', line)))]
