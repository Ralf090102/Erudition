"""Memories to tidy (erudition/memoryuse.py, v21/15): which nearly repeat each
other, which no session opened, and what a person keeps out of the list.

The world is `page_world` without its memories and sessions: each test writes
its own. The transcripts are made up in the shape tests/test_sessions_loads.py
holds against real ones, and a session's age is its file's time."""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
import os
import random
import shutil
import sys
import threading
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

import own_temp
import page_world
import test_changes
import ui_world
from erudition import access, changes, dailynote, hook_start, memories, memoryuse, sessions, threadpage, vaultscan
from erudition.access import AccountView
from erudition.memoryuse import Tidying
from pace import a_pass, seconds

GARDEN, SHOP = "-code-garden", "-code-shop"
WORDS = [f"{a}{b}{c}" for a, b, c in itertools.product("bdfgklmnprst", "aeiou", "dgklmnrst")]
"""Words that are no others' parts, for texts whose runs can be counted by hand."""


@pytest.fixture
def world(tmp_path, monkeypatch) -> Path:
    page_world.build(tmp_path, monkeypatch)
    assert own_temp.holds(Path.home())
    for path in [*(tmp_path / "home").rglob("*.jsonl"), *(tmp_path / "home").rglob("memory/*.md"), *(tmp_path / "my-vault/Memory").glob("*.md")]:
        path.unlink()
    return tmp_path


@pytest.fixture
def tidying(world) -> Iterator[Tidying]:
    made = Tidying(ui_world.config())
    yield made
    made.stop()


def config_dir(world: Path, account: str) -> Path:
    return world / f"home/.claude{f'-{account}' if account else ''}"


def folder(world: Path, account: str = "", project: str = GARDEN) -> Path:
    return config_dir(world, account) / "projects" / project / "memory"


def remember(folder: Path, name: str, text: str, title: str = "", days: float = 0, created: str = "") -> Path:
    """A memory whose file is `days` old, titled by its name unless told."""
    head = "".join(f"{key}: {value}\n" for key, value in (("name", title or name), ("created", created)) if value)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.md"
    path.write_text(f"---\n{head}---\n\n{text}\n", encoding="utf-8", newline="\n")
    at = time.time() - days * 86400
    os.utime(path, (at, at))
    return path


def acme(world: Path, *reads: str) -> AccountView:
    """The work account, that also `reads` these notes of the vault."""
    lock = access.load_lock(world / "my-vault")
    assert isinstance(lock, access.AccessTable)
    zone = lock.zones["professional/acme"]
    return AccountView("acme", replace(lock, zones={**lock.zones, zone.id: replace(zone, notes=(*zone.notes, *reads))}), world / "my-vault")


def answer(tidying: Tidying, view: AccountView | None = None) -> dict:
    """What the page has once it has asked until the sessions are read."""
    until = time.monotonic() + 60
    while time.monotonic() < until:
        said = tidying.document(view)
        assert said.keys() == {"state", "same", "unopened", "untold", "days", "kept"}
        if said["state"] == "ready":
            return said
        assert said["unopened"] == [], "told before the sessions are read"
        time.sleep(0.005)
    raise AssertionError("never ready")


def ids(world: Path, view: AccountView | None = None) -> dict[str, str]:
    """Each memory's id with its title, as `/api/memories` lists them."""
    found = memories.Memories(ui_world.config(), threadpage.config_dirs(world / "my-vault", view), view).listing()
    return {memory["id"]: memory["title"] for memory in found}


def same(world: Path, tidying: Tidying, view: AccountView | None = None) -> list[set[str]]:
    named = ids(world, view)
    return [{named[id] for id in group} for group in answer(tidying, view)["same"]]


# --- nearly the same (eval 1) ------------------------------------------------------------------


def text_of(start: int, words: int, tail: int = 0, tail_from: int = 0) -> str:
    """`words` words of `WORDS` from `start` on, then `tail` from another place."""
    return " ".join([*WORDS[start:start + words], *WORDS[tail_from:tail_from + tail]])


def sharing(runs: int, at: int) -> tuple[str, str]:
    """Two texts of 102 words, so of 100 runs of three, that share the first
    `runs` of them: they are `runs / (200 - runs)` alike."""
    shared = runs + 2
    return (text_of(at, shared, 102 - shared, at + 110), text_of(at, shared, 102 - shared, at + 220))


def test_ten_memories_make_the_groups_counted_by_hand(world, tidying):
    """74 of 126 runs are 58.7%, 77 of 123 are 62.6%. The short ones say the
    same in eleven words, which counts for nothing; `notes` is two memories
    by its title alone; and `first` is like `third` only through `second`."""
    memory, garden, shop = world / "my-vault/Memory", folder(world), folder(world, "acme", SHOP)
    below, above = sharing(74, 0), sharing(77, 45)
    first, second = sharing(80, 90)
    third = " ".join([*second.split()[20:], *WORDS[520:540]])
    remember(memory, "below one", below[0])
    remember(garden, "below two", below[1])
    remember(memory, "above one", above[0])
    remember(shop, "above two", above[1])
    remember(garden, "short one", text_of(400, 11))
    remember(shop, "short two", text_of(400, 11))
    remember(garden, "notes-a", text_of(420, 30), title="Our notes")
    remember(shop, "notes-b", text_of(460, 30), title="our_notes")
    remember(memory, "first", first)
    remember(garden, "second", second)
    remember(shop, "third", third)
    (shop / ".erudition-mirror.json").write_text(json.dumps({
        "schema": 1, "files": {"first.md": hashlib.sha256((memory / "first.md").read_bytes()).hexdigest()}}), encoding="utf-8")
    (shop / "first.md").write_bytes((memory / "first.md").read_bytes())
    said = answer(tidying)
    named = ids(world)
    assert len(named) == 11, "the copy is no memory"
    assert [[named[id].replace("our_notes", "Our notes") for id in group] for group in said["same"]] == [
        ["above one", "above two"], ["first", "second", "third"], ["Our notes", "Our notes"]], "not in the order of their titles"


@pytest.mark.parametrize("words, groups", [(11, []), (12, [{"one", "two"}])])
def test_a_text_of_a_few_words_counts_by_its_title_alone(world, tidying, words, groups):
    """A word with an apostrophe is one word."""
    text = "Don't " + text_of(0, words - 1)
    remember(folder(world), "one", text)
    remember(folder(world), "two", text)
    assert same(world, tidying) == groups


@pytest.mark.parametrize("words, groups", [(61, []), (62, [{"part", "whole"}])])
def test_a_text_that_is_60_percent_of_another_is_the_same(world, tidying, words, groups):
    """59 and 60 of 100 runs."""
    remember(folder(world), "part", text_of(0, words))
    remember(folder(world), "whole", text_of(0, 102))
    assert same(world, tidying) == groups


def test_runs_are_of_three_words(world, tidying):
    """Every tenth word is another: 80% of the runs of two stay, and 70% of
    those of three, so the texts are 54% alike."""
    changed = [WORDS[at + 200] if at % 10 == 5 else WORDS[at] for at in range(100)]
    remember(folder(world), "one", text_of(0, 100))
    remember(folder(world), "two", " ".join(changed))
    assert same(world, tidying) == []


SEVEN = {
    "Hindi": "हिन्दी में लिखा एक छोटा सा नोट",
    "Tamil": "நான் தமிழில் ஒரு சிறிய குறிப்பு எழுதினேன் இன்று",
    "Hebrew with points": "שָׁלוֹם עוֹלָם זֶה פֶּתֶק קָצָר מְאֹד הַיּוֹם",
    "Thai": "สวัสดี ครับ นี่ คือ บันทึก สั้น วันนี้",
    "Persian with joiners": "می\u200cخواهم یادداشت\u200cهای کوتاه\u200cتر را نگه\u200cدارم و می\u200cخوانم",
    "English with soft hyphens": "photo\u00adsyn\u00adthe\u00adsis hap\u00adpens in the green leaves on\u00adly",
    "Vietnamese": "Đây là mười một chữ thôi nhé",
}


@pytest.mark.parametrize("language", SEVEN)
def test_a_word_is_one_with_the_marks_in_it(world, tidying, language):
    """Seven words are too few to compare, however many marks they hold;
    fourteen are enough."""
    text = unicodedata.normalize("NFD", SEVEN[language])
    assert len(text.split()) == 7
    for project in (GARDEN, SHOP):
        remember(folder(world, project=project), "few", text, title=f"{project} few")
        remember(folder(world, project=project), "enough", f"{text} {SEVEN['Hindi']}", title=f"{project} enough")
    assert same(world, tidying) == [{f"{project} enough" for project in (GARDEN, SHOP)}]


def test_words_that_differ_in_a_mark_differ(world, tidying):
    """Points tell Hebrew words apart, and signs those of Hindi."""
    remember(folder(world), "one", "कि " * 5 + "का " * 5 + "के " * 5 + "को " * 5)
    remember(folder(world), "two", "कू " * 5 + "कै " * 5 + "कौ " * 5 + "कं " * 5)
    assert same(world, tidying) == []


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_a_text_is_the_same_in_every_unicode_form(world, tidying, form):
    text = " ".join([SEVEN["Hindi"], "Ἀρχὴ ᾄδω ΐ ǰ Å Đường क़लम", SEVEN["Vietnamese"]])
    remember(folder(world), "one", unicodedata.normalize(form, text))
    remember(folder(world), "two", unicodedata.normalize("NFD", text.upper()))
    assert same(world, tidying) == [{"one", "two"}]


def test_a_mark_that_no_word_holds_is_no_word(world, tidying):
    """The sign that has an emoji drawn in colour is a mark, too."""
    for name in ("one", "two"):
        remember(folder(world), name, "⚠\ufe0f " * 9 + text_of(0, 11))
    assert same(world, tidying) == []


def test_case_marks_frontmatter_and_link_brackets_are_no_difference(world, tidying):
    said = "Der Ofen läuft heiß, so the [[Shop prices|price list]] says don't open the door before *noon* on any Friday."
    spelled = "DER OFEN LÄUFT HEISS (so the shop prices price list says: don’t open the _door_ before noon, on any friday)"
    remember(folder(world), "one", said, created="2026-01-02")
    remember(folder(world), "two", f"# {spelled}", title="Another one")
    assert same(world, tidying) == [{"one", "Another one"}]


def test_frontmatter_alone_makes_no_two_memories_alike(world, tidying):
    """Two texts that share nothing under twenty equal lines of frontmatter."""
    for name, start in (("one", 0), ("two", 100)):
        path = remember(folder(world), name, text_of(start, 20))
        same_lines = "".join(f"key{line}: {text_of(200, 5)}\n" for line in range(20))
        path.write_text(path.read_text(encoding="utf-8").replace("---\n\n", f"{same_lines}---\n\n"), encoding="utf-8")
    assert same(world, tidying) == []


@pytest.mark.parametrize("one, other, are_same", [
    ("Short commits", "short-commits", True), ("Short  commits", "short_commits", True), ("Übung", "U\u0308BUNG", True),
    ("C++", "C#", False), ("Short commits", "Short commit", False), ("---", "___", False)])
def test_titles_are_the_same_when_they_read_the_same(world, tidying, one, other, are_same):
    remember(folder(world), "a", "Few words.", title=one)
    remember(folder(world), "b", "Other few.", title=other)
    assert len(answer(tidying)["same"]) == are_same


def held(texts: list[str]) -> list[memories.Held]:
    place = memories.Place("vault", access.PERSONAL, Path("Memory"), "Memory")
    return [memories.Held(f"{at:032x}", place, f"{at}.md", f"memory {at}", text, str(at), "") for at, text in enumerate(texts)]


def test_the_groups_are_those_of_comparing_every_pair():
    """Texts that share from none to all of their words, in every size, held
    against each pair compared one by one."""
    chance = random.Random(15)
    texts = []
    for _ in range(40):
        base = chance.choices(WORDS, k=chance.randint(12, 60))
        for _ in range(chance.randint(1, 5)):
            cut = chance.randint(0, len(base) // 3)
            texts.append(" ".join([*base[cut:], *chance.choices(WORDS, k=chance.randint(0, 25))]))
    runs = [{tuple(words[at:at + 3]) for at in range(len(words) - 2)} if len(words) >= 12 else set() for words in map(str.split, texts)]
    alike = {(a, b) for a, b in itertools.combinations(range(len(texts)), 2)
             if runs[a] and runs[b] and len(runs[a] & runs[b]) / len(runs[a] | runs[b]) >= 0.6}
    assert 40 < len(alike) < 400
    groups = [{at} for at in range(len(texts))]
    for a, b in alike:
        one, other = (next(group for group in groups if at in group) for at in (a, b))
        if one is not other:
            one |= other
            groups.remove(other)
    found = memoryuse.repeating(held(texts))
    assert sorted(sorted(int(id, 16) for id in group) for group in found) == sorted(sorted(group) for group in groups if len(group) > 1)


def many_alike(memories: int) -> list[tuple[list[memoryuse.Held], int]]:
    """As many that share nothing but words, and half as many of the worst kind found: a template that all share, and each
    filled in twice, so that every pair is nearly alike enough. With how many groups repeat one another."""
    chance = random.Random(15)

    def text(words: int) -> str:
        return " ".join(chance.choices(WORDS, k=words))

    template = text(210)
    filled = [f"{template} {text(100)}" for _ in range(memories // 4)]
    return [(held([text(300) for _ in range(memories)]), 0), (held(filled + filled), memories // 4)]


def test_two_thousand_memories_are_compared_in_a_moment():
    """And only those that are alike are told, of two hundred here. The time is the next test's."""
    for texts, groups in many_alike(200):
        assert len(memoryuse.repeating(texts)) == groups


@pytest.mark.speed
def test_every_two_of_two_thousand_memories_are_compared_in_no_time(within):
    """That is two million pairs, and comparing each took 450 passes. The two
    kinds took 5 and 8 passes on 2026-12-24."""
    for texts, groups in many_alike(2_000):
        found = within.passes(lambda texts=texts: memoryuse.repeating(texts), 60, f"{groups} groups")
        assert len(found) == groups


# --- not opened (eval 2) -----------------------------------------------------------------------


class Session(page_world.Transcript):
    """A session of Claude Code in the Garden's folder."""

    def __init__(self, world: Path):
        super().__init__(str(uuid.uuid4()), world / "code/Garden")
        self.world = world
        self.prompt("Go on")

    def reads(self, path: Path) -> Session:
        self.tool("Read", {"file_path": str(path)}, "text", 1000)
        return self

    def reads_note(self, rel: str) -> Session:
        self.tool("mcp__my-notes__read_note", {"path": rel}, "text", 1000)
        return self

    def runs(self, command: str) -> Session:
        self.tool("Bash", {"command": command}, "text", 1000)
        return self

    def attaches(self, *paths: Path) -> Session:
        self.add("attachment", attachment={"type": "instructions", "files": [{"path": str(path), "content": "text"} for path in paths]})
        return self

    def shows(self, kind: str, path: Path) -> Session:
        """As Claude Code 2.1 writes down an @ mention, a file that changed
        and is shown again, and one it only names after a compaction."""
        held = {"file": {"content": {"type": "text", "file": {"filePath": str(path), "content": "text"}}}, "edited_text_file": {"snippet": "1\ttext"},
                "compact_file_reference": {"pathOnly": True}}[kind]
        self.add("attachment", attachment={"type": kind, "filename": str(path), "displayPath": path.name, **held})
        return self

    def edits(self, path: Path, error: bool = False) -> Session:
        given = {"file_path": str(path), "old_string": "Short", "new_string": "Long"}
        self.tool("Edit", given, "String to replace not found" if error else "The file has been updated.", 1000, error)
        return self

    def calls_for(self, tool: str, given: dict, result: str = "text") -> Session:
        self.tool(tool, given, result, 1000)
        return self

    def writes(self, tool: str, rel: str) -> Session:
        given = {"path": rel, "content": "Long.", "old_string": "Short", "new_string": "Long"}
        return self.calls_for(f"mcp__my-notes__{tool}", given, f"Written: {rel}")

    def ends(self, account: str = "", days: float = 0) -> Path:
        path = self.save(config_dir(self.world, account))
        at = time.time() - days * 86400
        os.utime(path, (at, at))
        return path


OPENS = {
    "the read tool": lambda session, path: session.reads(path),
    "the read tool, for a copy": lambda session, path: session.reads(folder(session.world, project=SHOP) / path.name),
    "the vault's tool": lambda session, path: session.reads_note(f"Memory/{path.name}"),
    "a shell command": lambda session, path: session.runs(f"cat {path.as_posix()}"),
    "an attachment": lambda session, path: session.attaches(path),
    "an @ mention": lambda session, path: session.shows("file", path),
    "a changed file shown again": lambda session, path: session.shows("edited_text_file", path),
    "a file named after a compaction": lambda session, path: session.shows("compact_file_reference", path),
    "an Edit": lambda session, path: session.edits(path),
    "a Write": lambda session, path: session.calls_for("Write", {"file_path": str(path), "content": "Long."}, "The file has been updated."),
    **{tool: lambda session, path, tool=tool: session.writes(tool, f"Memory/{path.name}")
       for tool in ("write_note", "append_to_note", "str_replace_in_note", "save_memory")},
    "a glob": lambda session, path: session.runs(f"cat {path.parent.as_posix()}/st*.md"),
    "a glob, for a copy": lambda session, path: session.runs(f"cat {folder(session.world, project=SHOP).as_posix()}/st*.md"),
    "a search of the copy's folder": lambda session, path: session.calls_for(
        "Grep", {"pattern": "words", "path": str(folder(session.world, project=SHOP))}),
}


def unopened(world: Path, tidying: Tidying, view: AccountView | None = None) -> set[str]:
    named = ids(world, view)
    return {named[id] for id in answer(tidying, view)["unopened"]}


@pytest.mark.parametrize("way", OPENS)
@pytest.mark.parametrize("days, is_listed", [(59, False), (61, True)])
def test_a_memory_a_session_opened_in_the_last_60_days_isnt_listed(world, tidying, way, days, is_listed):
    vault = world / "my-vault/Memory"
    path = remember(vault, "style", "Short words.", days=70)
    remember(vault, "other", "Another.", days=70)
    copied = remember(folder(world, project=SHOP), "style", "Short words.")
    copied.write_bytes(path.read_bytes())
    (copied.parent / ".erudition-mirror.json").write_text(
        json.dumps({"schema": 1, "files": {"style.md": memories.digest(path.read_bytes())}}), encoding="utf-8")
    OPENS[way](Session(world), path).ends(days=days)
    Session(world).ends(days=80)
    assert answer(tidying)["days"] == 60
    left = set() if way == "a glob" else {"other"}
    assert unopened(world, tidying) == ({"style", "other"} if is_listed else left)


def test_a_file_is_known_by_every_name_a_tool_takes(many, tidying):
    """A path from the home folder, Windows' slashes, and its short name of
    eight signs, which can be any file's there."""
    place, code = folder(many).as_posix(), many / "code/Garden"
    for tool, given, opened in (
            ("Read", {"file_path": "~/.claude/projects/-code-garden/memory/style.md"}, {"style"}),
            ("Read", {"file_path": "~\\.claude\\projects\\-code-garden\\memory\\style.md"}, {"style"} if sys.platform == "win32" else set()),
            ("Edit", {"file_path": "~/.claude/projects/-code-garden/memory/style.md", "old_string": "a", "new_string": "b"}, {"style"}),
            ("Read", {"file_path": "~/.claude/projects/-code-other/memory/style.md"}, set()), ("Read", {"file_path": f"{place}/STYLE~1.MD"}, GARDENS),
            ("mcp__my-notes__read_note", {"path": "Memory\\writing.md"}, VAULTS), ("mcp__my-notes__read_note", {"path": "Memory/WRITIN~1.MD"}, VAULTS)):
        assert opened_by(many, tidying, code, tool, given) == opened, given


def test_an_edit_that_failed_opened_nothing(world, tidying):
    one, _ = aged(world, "one", "two")
    Session(world).edits(one, error=True).ends(days=1)
    assert unopened(world, tidying) == {"one", "two"}


GARDENS, SHOPS, VAULTS = {"style", "other"}, {"till"}, {"writing"}
PROJECTS = GARDENS | SHOPS
FOLDER_READ = {
    # Its files by a glob, a variable or braces, however the folder is written.
    "cat <F>/*.md": GARDENS, "cat ~/.claude/projects/-code-garden/memory/*.md": GARDENS, "head -5 <F>/st?le.md": GARDENS, "cat <F>/[so]*.md": GARDENS,
    'cat "$HOME/.claude/projects/-code-garden/memory/"*.md': GARDENS, "cat ${HOME}/.claude/projects/-code-garden/memory/{style,other}.md": GARDENS,
    "sed -n 1,5p <F>/*.md": GARDENS, "wc -l <F>/*.md": GARDENS, "awk 1 <F>/*": GARDENS, "tail -n +2 -q <F>/*": GARDENS,
    'cat <F>/"$NAME".md': GARDENS, 'cat "<F>/$(date +%F).md"': GARDENS, "cat <F>/style": GARDENS,
    "M=<F>; cat $M/*.md": GARDENS, 'M="<F>"\nfor f in "$M"/*.md; do echo "== $f"; cat "$f"; done': GARDENS,
    'cat "$CLAUDE_CONFIG_DIR/projects/-code-garden/memory/"*.md': GARDENS,
    # A loop, a pipe, `find` and `xargs`.
    'for f in <F>/*.md; do head -3 "$f"; done': GARDENS, "for n in style other; do cat <F>/$n.md; done": GARDENS,
    "ls <F>/*.md | xargs cat": GARDENS, 'ls <F> | while read -r f; do cat "<F>/$f"; done': GARDENS, "ls <F> | sort | xargs -I% cat <F>/%": GARDENS,
    "find <F> -name '*.md' -exec cat {} +": GARDENS, "find <F> -name '*.md' | xargs grep -l words": GARDENS, "find <F> -type f -print0 | xargs -0 cat": GARDENS,
    "cat $(ls <F>/*.md)": GARDENS, 'while read -r f; do cat "$f"; done < <(ls <F>/*)': GARDENS, "echo `cat <F>/*.md`": GARDENS,
    "case $1 in\n all) cat <F>/\"$NAME\".md\n ;;\nesac": GARDENS, "bash -c 'cat <F>/\"$NAME\".md'": GARDENS, "case $1 in all) cat ~/.claude/projects/{-code-garden,-x}/memory/*;; esac": PROJECTS,
    "case x in *) find <P> -type d -name memory | xargs -I% cat %/style.md;; esac": GARDENS, "case x in *) find ~/.claude -path '*garden*memory*' | xargs cat;; esac": PROJECTS,
    "case $1 in *) cat <F>/style.md;; esac": {"style"}, "echo \"$(case $1 in a) cat <F>/style.md;; esac)\"": {"style"}, "case x in *) cat ~/.claude/{projects,x}/-code-garden/memory/*;; esac": GARDENS, "cd <V>\ncase $1 in *) git show HEAD:Memory/writing.md;; esac": {"writing"},
    "case x in *) fd -t d '^memory$' <P> | xargs -I% cat %/style.md;; esac": GARDENS, "case x in *) cat \"$(dirname \"$(ls <P>/x)\")\"/memory/*.md;; esac": PROJECTS | VAULTS,
    "case x in *) cat `dirname <P>/x`/memory/*.md;; esac": PROJECTS | VAULTS, "bash -c 'ls | xargs -INAME cat <F>/NAME.md'": GARDENS,
    "python - <<'E'\nshow(base, 'projects', 'memory')\nE": PROJECTS, "python - <<'E'\nshow('projects', 'memory/style.md')\nE": {"style"},
    # A search of the folder, and a command that stands in it.
    "grep -rn words <F>": GARDENS, "grep words <F>/*.md": GARDENS, "rg words <F>": GARDENS, "rg -l words <F>/": GARDENS, "ls | grep -r words <F>": GARDENS,
    "cd <F> && cat *.md": GARDENS, "cd <F>; grep -rn words .": GARDENS, "cd <F> && rg words": GARDENS, "cd <F> && grep -rn style.md": GARDENS,
    "(cd <F> && tail -3 *.md)": GARDENS, "cd <F> && python tool.py": GARDENS, "cd <F> && ./tool.py": GARDENS, "pushd <F>; cat *": GARDENS,
    "cd <P> && cat memory/*.md": GARDENS, "cd <P>/memory/../memory && cat ./*.md": GARDENS, "cd ~/.claude/projects; cat ./-code-garden/memory/*": GARDENS,
    "cd /tmp || exit; cd <P>; cat memory/*.md": GARDENS, "cd <P>; (cd /tmp && ls); cat memory/*.md": GARDENS,
    # A program that is given the folder, or a script that names it.
    "python tool.py <F>": GARDENS, "python tool.py --folder=<F>": GARDENS, "FOLDER=<F> python tool.py": GARDENS, "export FOLDER=<F>; python tool.py": GARDENS,
    "tar czf m.tgz -C <F> .": GARDENS, "cp -r <F> copy": GARDENS, "bash -c 'cat <F>/*.md'": GARDENS, 'eval "cat <F>/*.md"': GARDENS,
    "bash -lc 'cd ~/.claude/projects/-code-garden/memory && cat *.md'": GARDENS, "env -C <F> sh -c 'cat *'": GARDENS,
    "cat > s.sh <<'E'\ncat <F>/*.md\nE\nsh s.sh": GARDENS, "echo 'cat <F>/*.md' > s.sh; sh s.sh": GARDENS, "echo 'cat <F>/*.md' | sh": GARDENS,
    "ls <F> > names; python all.py names": GARDENS, "cat <F>/*.md 'not closed": GARDENS,
    "python -c \"import glob; [print(open(p).read()) for p in glob.glob('<F>/*.md')]\"": GARDENS,
    'python - <<\'E\'\nfrom pathlib import Path\nfor p in Path("<F>").glob("*.md"): print(p.read_text())\nE': GARDENS,
    'python - <<\'E\'\nfrom pathlib import Path\nd = Path.home() / ".claude" / "projects" / "-code-garden" / "memory"\nE': GARDENS,
    'python - <<\'E\'\nfrom pathlib import Path\nd = Path.home() / ".claude/projects/-code-garden" / "memory"\nE': GARDENS,
    "python - <<'E'\nimport os\nd = os.path.join(os.path.expanduser('~'), '.claude', 'projects', '-code-garden', 'memory')\nE": GARDENS,
    "python - <<'E'\nimport os\nd = os.path.expanduser('~/.claude/projects/-code-garden/memory')\nE": GARDENS,
    'python - <<\'E\'\nd = f"{home}/.claude/projects/-code-garden/memory/{name}.md"\nE': GARDENS,
    "python - <<E\nd = '$HOME/.claude/projects/-code-garden/memory'\nE": GARDENS,
    "node -e 'const d = `${process.env.HOME}/.claude/projects/-code-garden/memory`'": GARDENS,
    'python - ~/.claude/projects/-code-garden <<\'E\'\nimport sys\nfrom pathlib import Path\nd = Path(sys.argv[1]) / "memory"\nE': GARDENS,
    # A variable that the command sets itself, in the shell or in a script.
    "D=<P>; cat $D/memory/*.md": GARDENS, "D=<P>; for f in ${D}/memory/*; do cat $f; done": GARDENS, "for d in <P> /tmp; do cat $d/memory/*.md; done": GARDENS,
    "D=/tmp; [ -d <P> ] && D=<P>; cat $D/memory/*.md": GARDENS, "D=<P>; D+=/memory; cat $D/*.md": GARDENS, "A=<P>; B=$A/memory; cat $B/*.md": GARDENS,
    'python - <<\'E\'\nbase = "<P>"\nfor p in glob.glob(f"{base}/memory/*.md"): print(open(p).read())\nE': GARDENS,
    "python - <<'E'\nbase = os.environ['HOME'] + '/.claude/projects/-code-garden'\nfor p in glob.glob(base + '/memory/*.md'): print(open(p).read())\nE": GARDENS,
    "node -e \"const b='<P>'; fs.readdirSync(b+'/memory/').forEach(show)\"": GARDENS,
    'FOLDER=<P> python - <<\'E\'\nimport os\nprint(os.listdir(os.environ["FOLDER"] + "/memory"))\nE': GARDENS,
    "D=<P>; ls | while read -r D; do cat $D/memory/*; done": PROJECTS | VAULTS,
    'python - <<\'E\'\nbase = Path("~/.claude/projects").expanduser() / NAME\nprint(*glob.glob(f"{base}/memory/*.md"))\nE': PROJECTS | VAULTS,
    # More than one folder.
    "cat ~/.claude/projects/*/memory/*.md": PROJECTS, "cat ~/.claude/projects/-code-garden/*/*.md": GARDENS, "cat ~/.claude/projects/-code-*/mem*/*.md": PROJECTS,
    "cat ~/.claude/projects/{-code-garden,-code-shop}/memory/*": PROJECTS,
    "cat ~/.claude/projects/**/*.md": PROJECTS, "cat <P>/**/*.md": GARDENS, "cat <F>/**/*.md": GARDENS, "cat <P>/*/*.{md,txt}": GARDENS,
    'python - <<\'E\'\nfrom pathlib import Path\nfor d in (Path.home() / ".claude/projects").iterdir():\n    print(*(d / "memory").glob("*"))\nE': PROJECTS,
    'python - <<\'E\'\nfrom pathlib import Path\nfor p in Path.home().glob(".claude/projects/*/memory/*.md"): print(p.read_text())\nE': PROJECTS,
    'cat "$SOMEWHERE/memory/"*.md': PROJECTS | VAULTS, "cd $SOMEWHERE && cat memory/*": PROJECTS | VAULTS,
    "find ~/.claude/projects -path '*/memory/*' | xargs cat": PROJECTS,
    "cat <V>/Memory/*.md": VAULTS, "cd <V> && rg words Memory": VAULTS, 'python - <<\'E\'\nimport os\nd = os.path.join("<V>", "Memory")\nE': VAULTS,
    # The folder above it in a word of its own, whatever a program calls that.
    "cd <V> && git diff -- Memory/": VAULTS, "cd <V> && git log -p -- Memory": VAULTS, "cd <V> && git show HEAD -- Memory": VAULTS,
    "git -C <V> diff -- Memory/": VAULTS, "git -C <V> log -p -3 -- Memory": VAULTS, "git -C <V> show HEAD -- Memory": VAULTS, "git -C <V> grep -n words Memory/": VAULTS,
    "git -C <V> diff HEAD~3 -- 'Memory/*.md'": VAULTS, 'V=<V>; git -C "$V" diff -- Memory': VAULTS, "git --git-dir=<V>/.git --work-tree=<V> diff -- Memory": VAULTS,
    "git -C ../../my-vault diff -- Memory": VAULTS, 'git -C "$SOMEWHERE" diff -- Memory': PROJECTS | VAULTS, "git -C <V> add Memory && git -C <V> diff --cached -- Memory": VAULTS,
    "tar czf m.tgz -C <P> memory": GARDENS, "tar -cf - -C<P> memory | gzip > m.tgz": GARDENS, "tar -C <P> -cf - memory | tar xf - -C /opt": GARDENS,
    "env -C <P> cat memory/*.md": GARDENS, "env -C <F> cat *.md": GARDENS, "uv run --directory <P> python tool.py memory": GARDENS,
    "npm --prefix <P> exec prettier memory": GARDENS, "rg --glob 'memory/*.md' words <P>": GARDENS, "bash -c 'git -C <V> diff -- Memory'": VAULTS,
    "bash -c 'cd <V> && cat Memory/*.md'": VAULTS, 'V=<V>; sh -c "cd $V && cat Memory/*.md"': VAULTS, 'sh -c "cd $SOMEWHERE && cat memory/*.md"': PROJECTS | VAULTS,
    # `find` and `fd`, that are given the folder's name alone.
    "find ~/.claude/projects -type d -name memory | while read -r d; do cat \"$d\"/*.md; done": PROJECTS, "for d in $(find <P> -type d -name memory); do cat $d/*.md; done": GARDENS,
    "find ~/.claude/projects -type d -name memory | xargs -I{} sh -c 'cat {}/*.md'": PROJECTS, "find <P> -type d -name memory | xargs grep -r words": GARDENS,
    "find ~/.claude/projects -type d -name memory -exec grep -rl words {} +": PROJECTS, "find <V> -maxdepth 1 -name Memory -exec tar czf m.tgz {} +": VAULTS,
    "fd -t d '^memory$' ~/.claude/projects -x sh -c 'cat {}/*.md'": PROJECTS, "cd ~/.claude/projects && fd -t d memory -x sh -c 'cat {}/*.md'": PROJECTS,
    "cd ~/.claude/projects && find . -name memory | xargs grep -r words": PROJECTS, "find ~/.claude/projects -regex '.*/memory/.*\\.md' | xargs cat": PROJECTS,
    "find <V> -path '*/Memory/*' -name '*.md' -exec head -5 {} +": VAULTS, "find ~/.claude -path '*garden*memory*' | xargs cat": PROJECTS,
    # The names of files, sifted or handed on in another way before one is read.
    "find ~/.claude/projects -name '*.md' | grep /memory/ | xargs cat": PROJECTS, "for f in $(find <P> -name '*.md' | grep memory); do cat $f; done": GARDENS,
    "ls -R ~/.claude/projects | awk '/memory/' | while read -r f; do cat \"$f\"; done": PROJECTS, "ls <F> |\n  xargs cat": GARDENS,
    "for f in <F>/*.md; do echo $f; done | xargs cat": GARDENS, "for f in <F>/*.md; do echo $f; done | while read -r f; do cat $f; done": GARDENS,
    # Behind `--`, for the names of these folders begin as an option does.
    "cd ~/.claude/projects && cat -- -code-garden/memory/*.md": GARDENS, "cd ~/.claude/projects && grep -rl words -- -code-garden/memory": GARDENS,
    "cd ~/.claude/projects && cd -- -code-garden/memory && cat *.md": GARDENS,
    # A name that the command makes later, takes from a file's path or hands on.
    "i=1; while [ $i -lt 3 ]; do cat <F>/$i.md; i=$((i+1)); done": GARDENS, 'cd "$(dirname <F>/style.md)" && cat *.md': GARDENS,
    "f=<F>/style.md; cat ${f%/*}/*.md": GARDENS, 'names=$(ls <F>/*.md); echo "$names" | xargs cat': GARDENS, "echo $(ls <F>/*.md) | xargs cat": GARDENS,
    "python -c \"from pathlib import Path; [print(p.read_text()) for p in Path('<F>/style.md').parent.glob('*.md')]\"": GARDENS, "cat <F>/STYLE~1.MD": GARDENS,
    "F=<F>/style.md; cat ${F/style/other}": GARDENS, "(ls <F>; ls /tmp) | xargs cat": GARDENS, "function r { cat $1/memory/*.md; }; r <P>": PROJECTS | VAULTS,
    "cd <V> && git show HEAD:Memory/writing.md": VAULTS,
    "cat $(cd <F> && pwd)/*.md": GARDENS, "find <F> -name '*.md' -execdir cat {} +": GARDENS, "echo style | xargs -INAME cat <F>/NAME.md": GARDENS,
    "cd <P>; cd /tmp; cd - && cat memory/*.md": PROJECTS | VAULTS, "cat $SOMEWHERE/../memory/*.md": PROJECTS | VAULTS,
    # A text that another program runs, in whatever language.
    "cat <<'E' | sh\ncat <F>/*.md\nE": GARDENS, "x=$(ls <F>/*.md)\nsh <<E\ncat $x\nE": GARDENS,
    "timeout 5 bash -c 'cd <P>; cat memory/*.md'": GARDENS, "sh <<'E'\ncd <V>\ncat Memory/*.md\nE": VAULTS, "ssh box 'cd <V> && cat Memory/*.md'": VAULTS,
    "ls <F> | awk '{system(\"cat <F>/\"$1)}'": GARDENS, "perl -e 'print <$ENV{HOME}/.claude/projects/-code-garden/memory/*.md>'": GARDENS,
    "ruby -e 'puts Dir[\"#{ENV[\"HOME\"]}/.claude/projects/-code-garden/memory/*.md\"].map { |f| File.read(f) }'": GARDENS,
    "ruby -e \"puts Dir[\\\"#{ENV['HOME']}/.claude/projects/-code-garden/memory/*.md\\\"].map { |f| File.read(f) }\"": GARDENS,
    # What a script joins, when what it joins it to can be told and when not.
    "python - <<'E'\nimport subprocess\nsubprocess.run('git -C <V> diff -- Memory', shell=True)\nE": VAULTS,
    "python - <<'E'\nimport subprocess\nsubprocess.run(['git', '-C', '<V>', 'diff', '--', 'Memory'])\nE": VAULTS,
    "python - <<'E'\nfor p in glob.glob(os.environ['HOME'] + '/.claude/projects/-code-garden/memory/*.md'): print(open(p).read())\nE": GARDENS,
    "python - <<'E'\nroot = os.path.expanduser('~/.claude/projects')\nfor p in os.listdir(root):\n    m = os.path.join(root, p, 'memory')\nE": PROJECTS,
    "python - <<'E'\nfor p in Path('<P>').expanduser().rglob('memory/*.md'): print(p.read_text())\nE": GARDENS,
    "python - <<'E'\nfor p in (Path(os.environ['SOMEWHERE']) / 'memory').glob('*.md'): print(p.read_text())\nE": PROJECTS | VAULTS,
    "python - <<'E'\nroot = find_root('src')\nfor p in (root / 'memory').glob('*.md'): print(p.read_text())\nE": PROJECTS | VAULTS,
    "python - <<'E'\nfor name in os.listdir(os.path.join(root, 'memory')): print(name)\nE": PROJECTS | VAULTS,
    "node -e \"fs.readdirSync(process.env.SOMEWHERE + '/memory').forEach(show)\"": PROJECTS | VAULTS,
    "python - <<'E'\nfor p in glob.glob(os.environ.get('SOMEWHERE') + '/memory/*.md'): print(open(p).read())\nE": PROJECTS | VAULTS,
    "python - <<'E'\nfor p in root.rglob('memory/*.md'): print(p.read_text())\nE": PROJECTS | VAULTS,
    # A script in a word, run in the folder that an option names; braces that hold a step; the names a loop is fed.
    "env -C <P> sh -c 'cat memory/*.md'": GARDENS, "uv run --directory <P> python -c \"import glob; print(*map(open, glob.glob('memory/*.md')))\"": GARDENS,
    "uv run --directory=<V> python -c \"print(open('Memory/writing.md').read())\"": VAULTS, "cat <P>/{memory/*,notes/x.md}": GARDENS,
    "cat ~/.claude/{projects/{-code-garden,-code-x}/memory/*,x}.md": GARDENS, "while read -r d; do cat \"$d\"/*.md; done <<< \"<F>\"": GARDENS,
    "while read -r d; do cat \"$d\"/*.md; done <<'E'\n<F>\nE": GARDENS, "read -r M <<< \"<F>\"; cat \"$M\"/style.md": GARDENS,
    "git --git-dir <V>/.git show HEAD:Memory/writing.md": VAULTS, "GIT_DIR=<V>/.git git show HEAD:Memory/writing.md": VAULTS,
    "echo -ne \"<F>\" > dirs.txt; python3 tool.py dirs.txt": GARDENS,
}
FILE_READ = {
    f"cat '/tmp/{'a' * 300}/memory/x.md'; cat <F>/style.md": {"style"},
    "cat <F>/style.md": {"style"}, "cat ~/.claude/projects/-code-garden/memory/style.md": {"style"}, "cd <F> && cat style.md": {"style"},
    "cd <F> && grep -n words style.md": {"style"}, 'grep -n "$WORD" <F>/style.md': {"style"}, "grep '<F>/*' <F>/style.md": {"style"},
    "python tool.py <F>/style.md": {"style"}, "cp <F>/style.md copy.md": {"style"}, "diff <F>/style.md <F>/other.md": GARDENS,
    "python tool.py < <F>/style.md": {"style"}, 'while read -r l; do echo "$l"; done < <F>/style.md': {"style"}, "cat < <F>/style.md": {"style"},
    "python -c \"print(open('<F>/style.md').read())\"": {"style"}, 'cat "$SOMEWHERE/memory/style.md"': {"style"},
    'for f in <F>/style.md <F>/MEMORY.md; do cat "$f"; done': {"style"}, "ls <F>/style.md | xargs cat": {"style"},
    "D=<P>; cat $D/memory/style.md": {"style"}, "FILES='<F>/style.md <F>/MEMORY.md'; cat $FILES": {"style"}, "for n in style; do cat <F>/$n.md; done": {"style"},
    "echo more >> <F>/style.md": {"style"}, "cat > <F>/style.md <<'E'\nLong.\nE": {"style"}, "sed -i s/a/b/ <F>/style.md": {"style"},
    "ls <F> && cat <F>/style.md": {"style"}, "cat <F>/style.md; git status": {"style"}, "ls <F>; cat <F>/MEMORY.md; git log -1": set(),
    "git -C <P> diff memory/style.md": {"style"}, "git -C <P> show HEAD~2 -- memory/style.md": {"style"}, "git -C <P> log -p -3 -- memory/style.md | head": {"style"},
    "env -C <P> cat memory/style.md": {"style"}, "cd ~/.claude/projects && cat -- -code-garden/memory/style.md": {"style"}, "cd <F> && head -n 20 style.md": {"style"},
    "bash -c 'cd <P> && cat memory/style.md'": {"style"}, "awk 'BEGIN{while((getline l < \"<F>/style.md\") > 0) print l}'": {"style"},
    "env -C <P> python -c \"print(open('memory/style.md').read())\"": {"style"}, "uv run --directory <P> python -c \"print(open('memory/style.md').read())\"": {"style"},
    "cat <P>/{memory/style,notes/x}.md": {"style"}, "cat <P>/{memory/style.md,notes/x.md}": {"style"}, "cat <P>/{memory/{style,x},notes/x}.md": {"style"},
    "while read -r f; do cat \"$f\"; done <<'E'\n<F>/style.md\nE": {"style"}, "while read -r f; do echo \"== $f\"; cat \"$f\"; done <<E\n<F>/style.md\n<F>/x.md\nE": {"style"},
    "while read -r f; do cat \"$f\"; done <<< \"<F>/style.md\"": {"style"},
}
NOTHING_READ = dict.fromkeys((
    "ls <F>", "ls -la <F>/*.md", "ls <F> | head -20", "ls <F>/*.md | wc -l", "ls <F> | grep style", "ls <F> | sort | tail -3", "ls -la <F>/style.md",
    "find <F> -name '*.md'", "find <F> -type f | sort | head", "cd <F> && ls", "cd <F> && ls && cd /tmp && python tool.py", "du -sh <F>", "echo <F>",
    "ls <F> && git status", "test -d <F> && echo yes", "[ -f <F>/style.md ] && echo yes", 'for f in <F>/*.md; do echo "$f"; done', "ls <F> | awk '{print $1}'",
    "ls <F>; for i in 1 2; do python tool.py $i; done", "cd <F> && git status", "cd <V> && git add Memory", "git -C <V> add Memory/", "rm -f <F>/*.tmp",
    "cat <F>/MEMORY.md", "cat <P>/../-code-other/memory/*.md", "cat <F>-old/*.md", "cat <F>/archive/old.md", "cat <F>/archive/*.md",
    "cat <P>/*/*.jsonl", "cat ~/.claude/projects/**/*.jsonl", "cat <F>/*.txt", 'cat "<F>/$NAME.json"', "cat <F>/*/old.md", "cat <P>/*/subagents/*.md",
    "cat memory/*.md", "cat *.md", "cat src/memory/*.md", "cat garden/memory/*.md", "grep -rn memory src/", "python tool.py --name memory",
    "git commit -m 'Tidy the memory folder'", "pytest tests/test_memory.py -k memory", "python -c \"print('memory')\"",
    "ls -t <P>/*.jsonl | head -1 | xargs tail -5", "rg words ~/.claude/projects", "rg words <V>", "cd <V> && grep -rn words .", "", "cat", "'",
    # A folder of that name that is known to lie elsewhere, and the name alone.
    "cat */memory/*.md", "cat **/memory/*.md", "grep -rn words --include='*.md' */memory", 'docker run -v "$(pwd)/memory":/data img', "docker run --memory 2g img",
    "git -C ~/other diff -- memory", "git -C <V> diff -- src/memory", "git -C <V> diff", "git -C <V> log -p -- 01-Projects", "git diff $BASE...HEAD -- packages/memory",
    "cat $REPO/src/memory/store.ts", "npx vitest run $ROOT/packages/memory", "cd $ROOT/packages/memory && npm test", "cat <V>/Home.md memory/notes.md",
    "cat /sys/fs/cgroup/$SLICE/memory/usage", "curl -s https://example.org/memory/a.md", "kubectl top pod --sort-by=memory", "rg -l memory $REPO",
    "mkdir -p $TMPDIR/memory && python run.py $TMPDIR/memory", "sed -n '/memory/,/end/p' src/app.py", "awk -v m=\"$MEM\" '/memory/ {print $2/m}' stats.txt",
    "psql $DB -c 'select * from memory'", "gh pr create --title 'Memory tidying' --body 'It reads the memory folder'", "git commit -m 'Read <F>/*.md first'",
    "gh pr create --body \"$(cat <<'E'\n- reads the memory/ folder\n- `memory/*.md`\nE\n)\"", "echo 'see <F>/*.md' >> notes.md", "cat >> notes.md <<'E'\nThey lie in <F>/*.md.\nE",
    "python - <<'E'\nd = pathlib.Path(tempfile.mkdtemp())\n(d / 'memory').mkdir()\nE", "python - <<'E'\np = Path('src') / 'memory' / 'cache.py'\nprint(p.read_text())\nE",
    "python - <<'E'\nprint(os.path.join('src', 'memory'), open('src/memory/cache.py').read())\nE",
    "cat ~/memory/*.md $USERPROFILE/memory/*.md", "python -c \"print(*(Path.home() / 'memory').glob('*'))\"", "node -e \"fs.readdirSync(path.join(os.homedir(), 'memory')).forEach(show)\"",
    'D=$(cd "$(dirname "$0")" && pwd); cat memory/notes.md', "cat {docs,notes}/memory/*.md", "git ls-files | grep memory | xargs cat", "ps aux | grep memory | xargs kill",
    "ls <F> |\n  head", "ls <F>\ncat notes.md", "ls <F>; cat data.json | python -m json.tool", "git -C <V> checkout HEAD -- Memory",
    "while read -r f; do echo \"$f\"; done <<'E'\n<F>/style.md\nE", "cat <P>/{notes/memory,x/y}.md", "env -C ~/other sh -c 'cat memory/*.md'", "cat {src/memory,docs}/*.md",
    "git --git-dir ~/other/.git show HEAD:memory/a.md", "npm --prefix ~/other run lint -- 'memory/*.md'",
    # What is written to a file is no script.
    "echo 'cat <F>/*.md' | tee -a notes.md", "ls <F> | tee names.txt", "tee notes.md <<'E'\nThey lie in <F>/*.md.\nE",
    # Lists alone, by any program.
    "dir <F>", "find ~/.claude/projects -type d -name memory", "find ~/.claude/projects -name memory -type d | wc -l", "git -C <V> status --short Memory",
    "find ~/.claude/projects -name '*.md' | grep memory | wc -l",
    "ls $(dirname <F>/style.md)", 'names=$(ls <F>); echo "$names"', "git -C <V> add Memory && git -C <V> commit -m x"), set[str]())


@pytest.fixture
def many(world) -> Path:
    """Old memories in the Garden's folder, the shop's and the vault's."""
    Session(world).ends(days=80)
    for place, names in ((folder(world), GARDENS), (folder(world, project=SHOP), SHOPS), (world / "my-vault/Memory", VAULTS)):
        for name in names:
            remember(place, name, f"About {name}.", days=70)
    return world


def opened_by(world: Path, tidying: Tidying, cwd: Path, tool: str, given: dict) -> set[str]:
    """What a session opened that called the tool once."""
    session = Session(world)
    session.base["cwd"] = str(cwd)
    path = session.calls_for(tool, given).ends()
    found = (PROJECTS | VAULTS) - unopened(world, tidying)
    path.unlink()
    return found


def told_wrongly(world: Path, tidying: Tidying, cwd: Path, commands: dict[str, set[str]], tool: str = "Bash") -> dict[str, set[str]]:
    """`<F>` is the Garden's memory folder, `<P>` the one above it and `<V>` the vault."""
    def said(command: str) -> str:
        for name, place in (("<F>", folder(world)), ("<P>", folder(world).parent), ("<V>", world / "my-vault")):
            command = command.replace(name, place.as_posix())
        return command

    found = {command: opened_by(world, tidying, cwd, tool, {"command": said(command)}) for command in commands}
    return {command: opened for command, opened in found.items() if opened != commands[command]}


@pytest.mark.parametrize("commands", [FOLDER_READ, FILE_READ, NOTHING_READ], ids=["the folder", "a file", "nothing"])
def test_what_a_shell_command_opened(many, tidying, commands):
    """One that names the folder and doesn't spell out what it read there
    opened all of it; one that lists names opened nothing."""
    assert told_wrongly(many, tidying, many / "code/Garden", commands) == {}


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has drives")
@pytest.mark.parametrize("slash", ["/", "\\\\"], ids=["Git Bash", "PowerShell"])
def test_a_script_reads_from_the_drive_its_folder_is_named_by(many, tidying, slash):
    """`/c/x`, and `C:\\x` in quotes, as a program is given its folder."""
    above = folder(many).parent
    named = f"/{above.drive[0].lower()}{above.as_posix()[2:]}" if slash == "/" else str(above)
    command = f"uv run --directory '{named}' python -c \"print(open('memory/style.md').read())\""
    assert opened_by(many, tidying, many / "code/Garden", "Bash", {"command": command}) == {"style"}


def test_what_a_command_opened_where_it_stands(many, tidying):
    """It started in the folder, above it, in the vault."""
    inside = {"cat *.md": GARDENS, "cat style.md": {"style"}, "rg words": GARDENS, "python tool.py": GARDENS, "cat ../memory/*": GARDENS, "ls": set(),
              "ls | head": set(), "cat $NAME": GARDENS, "cd /tmp; python tool.py": set(), "cat ~/*.md": set()}
    above = {"cat memory/*.md": GARDENS, "grep -rn words memory": GARDENS, "rg words memory/": GARDENS, "cat memory/style.md": {"style"}, "ls memory": set(),
             "cat $NAME": set(), "python -c \"from pathlib import Path; print(*Path('memory').glob('*'))\"": GARDENS}
    vault = {"cat Memory/*.md": VAULTS, "cat Memory/writing.md": VAULTS, "ls Memory": set(), "rg words": set(), "python tool.py Memory": VAULTS,
             "cat Memory/$NAME.md": VAULTS}
    assert told_wrongly(many, tidying, folder(many), inside) == {}
    assert told_wrongly(many, tidying, folder(many).parent, above) == {}
    assert told_wrongly(many, tidying, many / "my-vault", vault) == {}
    assert told_wrongly(many, tidying, many, {"python -c \"show('my-vault', 'Memory')\"": VAULTS}) == {}


def test_what_a_search_opened(many, tidying):
    code, place, above = many / "code/Garden", folder(many), folder(many).parent
    for given, opened in (({"path": str(place)}, GARDENS), ({"path": str(above), "glob": "memory/*.md"}, GARDENS), ({"path": str(place / "style.md")}, {"style"}),
                          ({"path": str(above.parent), "glob": "**/memory/*.md"}, PROJECTS), ({"path": str(many / "my-vault")}, set()), ({}, set())):
        assert opened_by(many, tidying, code, "Grep", {"pattern": "words", **given}) == opened, given
    assert opened_by(many, tidying, place, "Grep", {"pattern": "words"}) == GARDENS
    ui_world.link(many / "written down", place)
    for given in {"path": str(many / "written down")}, {"path": str(many / "written down"), "glob": "*.md"}, {"path": "../../written down"}:
        assert opened_by(many, tidying, code, "Grep", {"pattern": "words", **given}) == GARDENS, given
    assert opened_by(many, tidying, code, "Glob", {"pattern": f"{place}/*.md"}) == set()


def test_a_command_nobody_can_read_that_empties_the_list_is_told_with_its_day(many, tidying, monkeypatch):
    """The day of the newest such session, and only when it is what empties
    the list."""
    def untold(*commands: str, view: AccountView | None = None) -> str | None:
        made = [Session(many).runs(command).ends(days=days) for days, command in enumerate(commands, 3)]
        said = answer(tidying, view)
        for path in made:
            path.unlink()
        assert not said["untold"] or said["unopened"] == []
        return said["untold"] and dt.datetime.fromisoformat(said["untold"]).astimezone().date().isoformat()

    def day(days: int) -> str:
        return dt.date.fromtimestamp(time.time() - days * 86400).isoformat()

    every = "cat ~/.claude/projects/*/memory/*.md", f"cat {(many / 'my-vault/Memory').as_posix()}/*.md"
    assert untold("cat $X/memory/*.md") == day(3)
    assert untold("cat $X/src/memory/*.md", "cat $X/memory/*.md", "cat $X/memory/*.md") == day(4)
    one, others = "cat $X/memory/style.md", f"cat <F>/other.md ~/.claude/projects/-code-shop/memory/*.md {(many / 'my-vault/Memory').as_posix()}/*.md"
    for told in ("ls",), (one,), (one, others.replace("<F>", folder(many).as_posix())), every, ("cat $X/memory/*.md", *every):
        assert untold(*told) is None, told
    Session(many).ends("acme", days=80)
    assert untold("cat $X/memory/*.md", view=acme(many, "Memory/writing.md")) is None
    remember(many / "my-vault/Facts", "sowing", "In rows.", days=70)
    monkeypatch.setenv("ERUDITION_MEMORY_FOLDER", "Facts")
    tidying = Tidying(ui_world.config())
    assert untold("cat $X/memory/*.md") is None and untold("cat $X/facts/*.md", "cat $X/memory/*.md") == day(3)
    tidying.stop()


def test_an_empty_list_is_told_by_a_command_only_once_every_session_is_read(many, tidying, provider, monkeypatch):
    """The newest session's command empties it; the two that opened every
    memory are still to be read, and a page isn't told the day meanwhile."""
    monkeypatch.setattr(memoryuse, "WAIT", 0)
    vaults = (many / "my-vault/Memory").as_posix()
    newest, *_ = [Session(many).runs(command).ends(days=days) for days, command in enumerate(
        ("cat $X/memory/*.md", "cat ~/.claude/projects/*/memory/*.md", f"cat {vaults}/*.md"), 3)]
    provider.holds_after(newest)
    while newest not in tidying.sessions.kept:
        assert tidying.document(None)["state"] == "reading"
    assert tidying.document(None)["state"] == "reading"
    provider.may_read.set()
    assert (answer(tidying)["unopened"], answer(tidying)["untold"]) == ([], None)


_CODE = "".join(f"show({{'a/{n}', to: 'b'}})\n" for n in range(6)) + "".join(
    f"one[{n}] = read('src/{n}.md')[0]\nconst two{n} = root + 'src/{n}/two' + '/three'\n" for n in range(200))
_NAMES = "\n".join(['exempt = ["Inbox/", "Memory/"]', "[memory]", 'folder = "memory"', "assert note.folders.memory == Folders.memory", 'KINDS = [["memory", "Memories"]]'])
IN_POWERSHELL = {
    # A text with braces in it that is written, over several lines.
    f"@'\n{_CODE}\n'@ | Set-Content x.ts": set(),
    # What is written to a file is no script, unless it is run; a memory that is written counts.
    f"@'\n{_NAMES}\n'@ | Set-Content x.toml": set(), f"Set-Content -Path x.toml -Value @'\n{_NAMES}\n'@": set(), f"@'\n{_NAMES}\n'@ | Out-File -Append x.toml; ls": set(),
    "Set-Content x.md -Value @'\n<F>/*.md\nis where they lie\n'@": set(), "'gc <F>/*.md' | Set-Content x.txt": set(), "gci <F> | Out-File names.txt": set(), "gc <F>/style.md | Set-Content x.md": {"style"},
    "@'\ngc <F>/*.md\n'@ | Set-Content x.ps1; ./x.ps1": GARDENS, "Add-Content x.ps1 'gc <F>/*.md'; pwsh x.ps1": GARDENS,
    "'words' | Set-Content <F>/style.md": {"style"}, "Set-Content -Path '<F>/style.md' -Value 'words'": {"style"}, "'words' | Tee-Object -FilePath <F>/style.md": {"style"},
    "gci <F> | % { 'words' | Add-Content $_ }": GARDENS,
    "gci ~/.claude/projects -Recurse *.md | ? { $_.Directory.Name -eq 'memory' -and $_.Name -ne 'MEMORY.md' } | gc": PROJECTS,
    "cd ~/.claude/projects; gci -Recurse *.md | ? { $_.Directory.Name -eq 'memory' } | gc": PROJECTS,
    "Get-Content <F>/*.md": GARDENS, "Get-ChildItem <F> | Get-Content": GARDENS, "$m = '<F>'; Get-ChildItem $m | % { Get-Content $_ }": GARDENS,
    'Get-Content "$env:USERPROFILE/.claude/projects/-code-garden/memory/*.md"': GARDENS, "gc $HOME/.claude/projects/-code-garden/memory/*": GARDENS,
    "Get-Content ~/.claude/projects/-code-garden/memory/*.md": GARDENS, "Select-String -Path <F>/*.md -Pattern words": GARDENS,
    "cd <F>; gc *.md": GARDENS, "Get-Content <F>/style.md": {"style"}, "Get-Content <F>/style.md | Select-Object -First 3": {"style"},
    "$d = '<P>'; gc $d/memory/*.md": GARDENS, "Get-Content (Join-Path <P> 'memory' '*.md')": GARDENS, "gc (Join-Path -Path <P> -ChildPath memory/style.md)": {"style"},
    "foreach ($f in Get-ChildItem <F>) { gc $f }": GARDENS, "git -C <V> diff -- Memory": VAULTS, 'bash -c "cat <F>/*.md"': GARDENS,
    # A folder in a variable of any scope.
    r"gc $env:CLAUDE_CONFIG_DIR\projects\-code-garden\memory\*.md": GARDENS, r'gc "$env:NOTES\Memory\*.md"': PROJECTS | VAULTS,
    r"gc ${env:CLAUDE_CONFIG_DIR}\projects\-code-garden\memory\*.md": GARDENS, r"$script:X = '<P>'; gc $script:X\memory\*.md": GARDENS,
    # What stands in parentheses.
    "gc (gci <F>)": GARDENS, "(gci <F>).FullName | gc": GARDENS, "gc @(gci <F>)": GARDENS, "gc (gci <F>).FullName": GARDENS, "sls words (gci <F> -Recurse)": GARDENS,
    "Select-String -Pattern words -Path (gci <F> -Filter *.md)": GARDENS, "(gci <F>) | % { gc $_ }": GARDENS, r'gci <P>/.. | % { gc "$($_.FullName)\memory\*.md" }': PROJECTS | VAULTS,
    r'Write-Host "$(gc <F>\style.md)"': {"style"}, "foreach ($line in gc <F>/style.md) { $line }": {"style"}, "(gi <F>/style.md).OpenText().ReadToEnd()": {"style"},
    r"[IO.File]::ReadAllText('<F>\style.md')": {"style"}, "[IO.Directory]::GetFiles('<F>') | % { [IO.File]::ReadAllText($_) }": GARDENS, "if (Test-Path <F>) { gc <F>/*.md }": GARDENS,
    # A command behind `=`, by any name.
    "$t = gc <F>/*.md": GARDENS, "$t=gc <F>/style.md": {"style"}, "$t = type <F>/*.md; $t": GARDENS, "$x = gci <F>; gc $x.FullName": GARDENS, "$x = gci <F>; $x | gc": GARDENS,
    "$t += cat <F>/*.md": GARDENS, "[string]$t = gc <F>/*.md": GARDENS, "$o.Text = gc <F>/*.md": GARDENS, "$t = git -C <V> diff -- Memory": VAULTS,
    # A command on more than one line.
    "gci <F> |\n  gc": GARDENS, "gci <F>\n  | gc": GARDENS, "gci <F> `\n  | gc": GARDENS, "gc `\r\n  <F>/*.md": GARDENS, "gci `\r\n  <F>": set(), "$x = 1; $x = gci <F>; gc $x.FullName": GARDENS, "$a = $b = gc <F>/*.md": GARDENS,
    r"$out = & .\tool.ps1 -Path <F>": GARDENS, r"$out = .\tool.ps1 -Path <F>": GARDENS, r"cmd /c type %USERPROFILE%\.claude\projects\-code-garden\memory\*.md": GARDENS,
    "$a = @'\nit's\n'@\ngci <P>/.. | % { gc \"$($_.FullName)\\memory\\*.md\" }": PROJECTS | VAULTS,
    "$a = @'\nit's\n'@\ngc <F>/*.md # it's read": GARDENS, "gci /tmp # it's here\n$x = gci <F>; $x | % { gc $_ }\n# it's there": GARDENS, "<# it's here #> gc <F>/*.md <# it's read #>": GARDENS,
    "@'\nd = root / 'projects' / '-code-garden'\nshow(d / 'memory')\n'@ | python -": GARDENS, "# it's in <F>/*.md\ngc README.md # it's not": set(),
    r"$out = [IO.File]::ReadAllText('<F>\style.md')": {"style"}, "$out = (gi <F>/style.md).OpenText().ReadToEnd()": {"style"}, "<# it's\n what's here #>\ngc \"$env:NOTES\\Memory\\*.md\"": VAULTS | PROJECTS,
    "gci /tmp \ngc <F>/*.md": GARDENS, "gci /tmp\r\ngc <F>/*.md": GARDENS, "gci <F> \n\n | gc": GARDENS, r"Remove-Item <F>\style.md": set(),
    # Joined strings.
    r"gc ($HOME + '\.claude\projects\-code-garden\memory\*.md')": GARDENS, r"$d = $HOME + '\.claude\projects\-code-garden\memory'; gc $d\*.md": GARDENS,
    r"gc ('{0}\.claude\projects\-code-garden\memory\*.md' -f $HOME)": GARDENS, r"$d = '{0}\.claude\projects\-code-garden\memory' -f $HOME; gc $d\*.md": GARDENS,
    r"$d = [Environment]::GetFolderPath('UserProfile') + '\.claude\projects\-code-garden\memory'; gc $d\*.md": GARDENS,
    r"gc ([IO.Path]::Combine($HOME, '.claude\projects\-code-garden\memory\*.md'))": GARDENS,
    # Its folder, from a file's; a block that moves; a text for another program.
    "cd (Split-Path <F>/style.md); gc *.md": GARDENS, "if ($x) { cd <F> }\ngc *.md": GARDENS, "@'\nprint(open('<F>/style.md').read())\n'@ | python -": {"style"},
    # A program behind `&`, a command in a string, and a reader beside a list.
    r"& 'C:\Program Files\Git\bin\git.exe' -C <V> diff -- Memory": VAULTS, r"& .\tool.ps1 -Path <F>": GARDENS, r"iex 'gc <F>\*.md'": GARDENS,
    r"$d = '<P>' + '\memory'; gc $d\style.md": {"style"}, "gc <F>/style.md | Out-File x.md; gci <F>": {"style"},
    "(gi <F>/style.md).Directory | gci | gc": GARDENS, "gc (Join-Path <P> memory/*.md)": GARDENS,
    # The folder above it from a property.
    r"gci ~\.claude\projects -Directory | % { gc (Join-Path $_.FullName 'memory\*.md') }": PROJECTS | VAULTS, r"$v = gi <P>; gc (Join-Path $v.FullName 'memory\style.md')": {"style"},
    r"foreach ($d in gci ~\.claude\projects) { $m = Join-Path $d.FullName 'memory'; if (Test-Path $m) { gci $m | gc } }": PROJECTS | VAULTS,
    r"gci <P>/.. | % { gc ($_.FullName + '\memory\*.md') }": PROJECTS | VAULTS, r"gci <P>/.. | % { gc ($_.FullName+'\memory\*.md') }": PROJECTS | VAULTS,
    r"gc (Join-Path (Get-Item <P>).FullName 'memory\style.md')": {"style"}, r'gc "$((Get-Item <P>).FullName)\memory\style.md"': {"style"},
    r"gc ($cfg.notes + '\memory\style.md')": {"style"}, r"gc (Join-Path $x[0].FullName 'memory\style.md')": {"style"}, r"gc ($HOME+'\.claude\projects\-code-garden\memory\*.md')": GARDENS,
    # Its name in what sifts or completes the names that a pipe hands on.
    r"gci ~\.claude\projects -Recurse -Filter *.md | ? { $_.Directory.Name -eq 'memory' } | gc": PROJECTS, "cd <V>; gci -Recurse *.md | ? { $_.Directory.Name -eq 'Memory' } | gc": VAULTS,
    r"gci ~\.claude\projects -Recurse -Filter *.md | ? { $_.FullName -match '\\memory\\' } | % { gc $_.FullName }": PROJECTS, r"gci <V> -Recurse | ? { $_.FullName -like '*\Memory\*' } | gc": VAULTS,
    r"gci ~\.claude\projects -Recurse *.md | % { if ($_.FullName -match 'memory') { gc $_.FullName } }": PROJECTS, "gci <P>/.. -Recurse | ? { $_.FullName.Contains('memory') } | gc": PROJECTS,
    r"foreach ($f in gci ~\.claude\projects -Recurse) { if ($f.FullName -match '\\memory\\') { gc $f.FullName } }": PROJECTS | VAULTS,
    r"gc (Join-Path ~\.claude\projects -code-garden | Join-Path -ChildPath memory\*.md)": PROJECTS, r"gci <P>/.. | ? { $_.FullName -eq '<F>' } | gci | gc": PROJECTS,
    "gci src | ? { $_.Name -match 'memory' } | gc": set(), r"gci ~\.claude\projects -Recurse *.md | ? { $_.FullName -notmatch 'memory' } | gc": set(),
    r"gci ~\.claude\projects -Recurse | ? { $_.Name -eq 'memory' }": set(), "if ($name -eq 'memory') { gc README.md }": set(), "foreach ($y in 1..3) { if ($y -eq 2) { gc $x } }": set(),
    # A comment within a command, a command within a string, and two more ways to read a file.
    "gci <F> | # list them\n  gc": GARDENS, "gci <F> |\n  # it's them\n  gc": GARDENS, "gci <F> # list them\n  | gc": GARDENS, "gci <F> # list them\ngc README.md": set(),
    '"$(gci <F> | % { gc $_.FullName })"': GARDENS, '$t = @"\nNotes: $(gci <F> | % { gc $_.FullName })\n"@': GARDENS, '"$(gci <F> | % { $_.Name })"': set(),
    r"switch -File <F>\style.md { 'x' { $_ } }": {"style"}, r"switch -Regex -File <F>\style.md { 'x' { $_ } }": {"style"}, "switch ($x) { 'memory' { gc README.md } }": set(),
    r"([IO.FileInfo]'<F>\style.md').OpenText().ReadToEnd()": {"style"},
    # A list alone, by any name and handed to anything that only shows it.
    'Write-Host "`nThe `"memory`" folder:"; gci <F>': set(), '"Files: $((gci <F>).Count)"': set(), "gci (Join-Path <P> memory)": set(),
    "New-Item -ItemType Directory -Force <F> | Out-Null": set(),
    "Push-Location <F>; gci; Pop-Location": set(), "if (!(Test-Path <F>)) { mkdir <F> }": set(), "$n = (gci <F>).Count; echo $n": set(), "$n = @(gci <F> -Filter *.md).Count; echo $n": set(), "Get-ChildItem <F>": set(), "ls <F> | Select-Object Name": set(), "Set-Location <F>; dir": set(),
    "Get-ChildItem <F>; Get-Content <F>/MEMORY.md": set(), "Get-Item <F>/style.md": set(), "Resolve-Path <F>": set(), "gci <F> | % { $_.Name }": set(),
    "gci <F> | ? { $_.Length -gt 100 }": set(), "gci <F> | ? { $_.Length -gt 100 } | gc": GARDENS, "gci <F> | Where-Object Name -like 's*' | Select-Object -First 3 | gc": GARDENS,
    "foreach ($f in gci <F>) { $f.Name }": set(), 'gci <F> | % { "$($_.Name): $($_.Length)" }': set(), "$d = '<F>'; gci $d": set(), "if (Test-Path <F>) { gci <F> }": set(),
    "(gci <F>).Count": set(), "gci <F> 2>$null; gc README.md 2>$null": set(), "Write-Host '<F>/*.md'": set(), "# gc <F>/*.md\ngci src": set(), r"gc $env:TEMP\memory\*.md": set(),
    r"gc src\memory\*.cs": set(), "git commit -m 'Tidy the memory folder'": set(),
}


def test_what_a_powershell_command_opened(many, tidying):
    assert told_wrongly(many, tidying, many / "code/Garden", IN_POWERSHELL, "PowerShell") == {}


@pytest.mark.parametrize("tool, commands, around", [
    ("Bash", ['cat <F>/"$NAME".md', "cd <F> && cat *.md", "find <P> -type d -name memory | xargs -I% cat %/x.md"], [
        "# it's what's there\n{}", "case $1 in\n a) {}\n ;;\nesac", "echo \"$(case $1 in a) {};; esac)\"", "look() {{\n{}\n}}\nlook", "if [ -d src ]; then {}\nfi", "{{ {}\n}} | head -50", "x=$({}\n); echo \"$x\""]),
    ("PowerShell", ["gc <F>/*.md", "$x = gci <F>; gc $x.FullName", "gci <F> | % { gc $_ }", 'gc "$env:NOTES\\memory\\*.md"', "[IO.File]::ReadAllText($(gci <F>)[0])"], [
        "gci src \r\n{}", "# it's here\n{}\n# it's there", "<# it's\n what's there #>\n{}", "$a = @'\nit's\n'@\n{} # it's read", "$b = 'it''s'; {}", "$out = $({}); $out", "$x = 1\n{}", "param([string]$x = 'a')\n{}",
        "try {{ {} }} catch {{ $_ }}", "function Look {{\n{}\n}}\nLook"])], ids=["Bash", "PowerShell"])
def test_what_stands_around_a_command_hides_nothing(many, tidying, tool, commands, around):
    """It may make the reader take more for opened, never less."""
    table = {one.format(command): GARDENS for one in around for command in commands}
    assert {command: opened for command, opened in told_wrongly(many, tidying, many / "code/Garden", table, tool).items() if not opened >= GARDENS} == {}


@pytest.mark.parametrize("tool, command", [
    ("Bash", "cat /c/Users/me/.claude/projects/-g/memory/*.md"), ("Bash", r"cat 'C:\Users\me\.claude\projects\-g\memory\'*"),
    ("Bash", "cd /c/Users/me/.claude/projects/-g && cat memory/*"), ("Bash", "cat ../.claude/projects/-g/memory/*"),
    ("PowerShell", r"Get-Content C:\Users\me\.claude\projects\-g\memory\*.md"), ("PowerShell", r"cd ..\.claude\projects\-g; gc .\memory\*.md")])
def test_a_folder_is_known_in_every_way_windows_writes_it(tool, command):
    ran = sessions.Ran(tool, {"command": command}, r"C:\Users\me\code")
    assert ("c:/users/me/.claude/projects/-g/memory", "") in {(folder.casefold(), name) for folder, name in memoryuse.named_by(ran, {"memory"})}


def test_a_folder_a_link_leads_to_is_the_one_a_command_named(many, tidying):
    """As with a config folder or a vault that lies elsewhere."""
    ui_world.link(many / "linked", many / "my-vault")
    ui_world.link(many / "claude", config_dir(many, ""))
    linked, claude = (many / "linked").as_posix(), (many / "claude").as_posix()
    assert told_wrongly(many, tidying, many / "code", {
        f"cat {linked}/Memory/*.md": VAULTS, f"cat {linked}/Mem*/*.md": VAULTS,
        f"cat {claude}/projects/-code-garden/memory/*": GARDENS, f"cat {claude}/projects/*/memory/*": PROJECTS}) == {}


def test_a_link_of_another_name_to_a_memory_folder_is_the_folder(many, tidying):
    link = many / "home/written down"
    for path in (link, many / "home/notes"):
        ui_world.link(path, folder(many))
    assert told_wrongly(many, tidying, many / "code", {
        f"cat '{link.as_posix()}'/*.md": GARDENS, f"rg words '{link.as_posix()}'": GARDENS, f"cat '{link.as_posix()}/style.md'": {"style"},
        f"cd '{link.as_posix()}' && cat style.md": {"style"}, f"L='{link.as_posix()}'; grep -r words \"$L\"": GARDENS, f"ls '{link.as_posix()}'": set(),
        "cat ~/notes/*.md $HOME/notes/*": GARDENS, 'cat "$HOME/written down"/*.md': GARDENS, "python -c \"print(open(os.path.expanduser('~/written down/style.md')).read())\"": {"style"},
        f"python -c \"print(open('{link.as_posix()}/style.md').read())\"": {"style"}}) == {}
    assert told_wrongly(many, tidying, link, {"cat *.md": GARDENS, "cat style.md": {"style"}, "ls": set()}) == {}
    assert told_wrongly(many, tidying, many / "code", {f"gc '{link}/*.md'": GARDENS, f"gci '{link}'": set()}, "PowerShell") == {}


def test_a_link_with_a_space_in_its_name_is_the_folder_on_a_windows_drive(many, monkeypatch):
    """Where there are no drives, a folder `C:` where the process stands is
    one, so that the link can be followed."""
    drive = many.as_posix() if sys.platform == "win32" else "C:/Users/me"
    monkeypatch.chdir(many)
    Path(drive).mkdir(parents=True, exist_ok=True)
    ui_world.link(many / drive / "written down", folder(many))
    for tool, command, name in (("Bash", f"cat '{drive}/written down'/*.md", ""), ("Bash", f'grep -n words "{drive}/written down/style.md"', "style.md"),
                                ("PowerShell", f"gc '{drive}/written down/*.md'", "")):
        named = memoryuse.named_by(sessions.Ran(tool, {"command": command}, "C:/Users/me/code"), {"memory"})
        assert {(os.path.realpath(place), file) for place, file in named} == {(os.path.realpath(folder(many)), name)}, command


def long_or_wild(place: str) -> dict[str, set[str]]:
    """Each command, and the memories it opens."""
    wild = "$A*" * 400
    script = "\n".join(f'line{n} = "words {n}" + memory[{n}] / "{WORDS[n % len(WORDS)]}"' for n in range(2000))
    joins = "\n".join(f"p{n} = os.path.join(root{n}, 'a{n}', 'memory')" for n in range(800))
    return {
        f"cat {place}/{wild}": GARDENS, f"cat {wild}/memory/{wild}": PROJECTS | VAULTS, "(" * 5000 + place: GARDENS,
        f"python - <<'E'\n{script}\nE": set[str](), f"python - <<'E'\n{script}\nx = '{place}'\nE": GARDENS,
        f"A=x; {'A=$A$A; ' * 60} cat {place}/$A": GARDENS, f"A=xx; {'A+=$A; ' * 60} cat {place}/$A": GARDENS,
        f"{'A=x; B=y; ' * 900} cat {place}/$A$B.md": set[str](),
        f"a || b; {'cd x*; ' * 50} python -c '{' '.join(f'memory/{n}' for n in range(1500))}'": PROJECTS | VAULTS,
        f"python - <<'E'\n{joins}\nd = root / 'memory'.parent\nE": PROJECTS | VAULTS, f"$x = {'(' * 200}gci {place}{')' * 200}": set[str](),
        f"$x = {'(' * 200}gc (gci {place}){')' * 200}": GARDENS, "@'\n" * 5000 + place: set[str](), "<# " * 5000 + place: set[str](), f"gc `\n{' +' * 9000} {place}": GARDENS,
        "python -c \"" + ".glob('memory')" * 3900 + '"': set[str](), "node -e \"" + "'memory' + " * 5000 + '"': set[str](), "gc 'a'" + " + 'memory/'" * 4900: set[str](),
        f"cat {place}/" + "{a/b,c/d}" * 2000: GARDENS, f"cat {place}/{{" + "/" * 19_000: GARDENS, f"cat {place}/" + "{a/" * 6000: set[str](),
        "cat " + "{a/x," * 3000 + "}" * 3000 + f" {place}/*": GARDENS, "python tool.py " + "'a memory' " * 1700: set[str](), "python tool.py " + " ".join(f"'memory/a b{n}'" for n in range(1000)): PROJECTS | VAULTS,
        "gci a | " + "? { $_ -match 'x' } | " * 880 + "? { $_ -match 'memory' } | gc": PROJECTS | VAULTS, '"' + "$(a) " * 3900 + 'memory"': set[str](),
        "@'\n" + _CODE + "\n'@ | Set-Content x.ts": set[str](), "node -e '" + _CODE + "'": set[str](),
        "gc $a" + "[" * 19_000 + "memory": set[str](), "gci x | % { " * 700 + f"gc {place}/*.md" + " }" * 700: GARDENS,
    }


def shell_of(command: str) -> str:
    return "PowerShell" if command.startswith(("$x", "@", "gc", "<#", '"')) else "Bash"


def test_a_long_or_wild_command_takes_no_time(many, tidying):
    """And counts when it names the folder: for it alone, or for all when it
    would take too long to tell which. The time is the next test's."""
    for command, opened in long_or_wild(folder(many).as_posix()).items():
        assert opened_by(many, tidying, many / "code", shell_of(command), {"command": command}) == opened, command[:80]


@pytest.mark.speed
def test_no_command_is_long_or_wild_enough_to_take_time(many, within):
    """What each opens, at this length too, is the test's above."""
    took = []
    for command in long_or_wild(folder(many).as_posix()):
        ran = sessions.Ran(shell_of(command), {"command": command}, str(many / "code"))
        took.append((f"{command[:80]} … {command[-40:]}", seconds(lambda ran=ran: memoryuse.named_by(ran, {"memory"}))))
    within.each(took, 5 * a_pass())


def test_a_project_memory_is_opened_in_its_own_folder_alone(world, tidying):
    """Two of one name: the session opened one."""
    one, _ = (remember(folder(world, project=project), "notes", f"Of {project}.", title=project, days=70) for project in (GARDEN, SHOP))
    Session(world).reads(one).ends(days=1)
    Session(world).ends(days=80)
    assert unopened(world, tidying) == {SHOP}


def test_the_index_naming_a_memory_doesnt_open_it(world, tidying):
    remember(folder(world), "style", "Short words.", days=70)
    index = folder(world) / "MEMORY.md"
    index.write_text("- [Style](style.md): short words\n", encoding="utf-8")
    Session(world).attaches(index).reads(index).runs(f"cat {index.as_posix()}").ends(days=1)
    Session(world).ends(days=80)
    assert unopened(world, tidying) == {"style"}


@pytest.mark.parametrize("setup", ["as it comes", "named otherwise", "no interface", "a broken interface"])
def test_what_every_session_is_given_is_never_listed(world, monkeypatch, setup):
    """The start note and the threads file: a hook adds their text, which no
    transcript says where it is from."""
    vault, start, threads = world / "my-vault", "Memory/CURRENT.md", "Memory/threads.md"
    if setup == "named otherwise":
        start, threads = "Memory/Begin here.md", "Memory/open.md"
        monkeypatch.setenv("ERUDITION_SESSION_START_NOTE", f"./{start}")
        ui_world.write(vault, "System/note-interface.toml", ui_world.INTERFACE.replace("[folders]", f'[folders]\nthreads = "{threads}"'))
    elif setup == "no interface":
        ui_world.drop_interface(vault)
    elif setup == "a broken interface":
        ui_world.write(vault, "System/note-interface.toml", "[folders\n")
    for rel in (start, threads, "Memory/other.md"):
        remember(vault / "Memory", Path(rel).stem, f"About {rel}.", days=70)
    remember(folder(world), Path(start).stem, "Of the garden.", title="another CURRENT", days=70)
    for day in range(29):
        session = Session(world)
        context = hook_start.session_start_payload(vault, start)["hookSpecificOutput"]["additionalContext"]
        session.add("attachment", attachment={"type": "hook_additional_context", "hookName": "SessionStart", "hookEvent": "SessionStart",
                                              "content": [context]})
        session.ends(days=day)
    Session(world).ends(days=80)
    made = Tidying(ui_world.config())
    left = {"other", "another CURRENT"} | ({Path(threads).stem} if setup == "no interface" else set())
    assert unopened(world, made) == left
    made.stop()


def test_the_render_that_is_a_sessions_start_is_never_listed(world, tidying):
    """With a note interface the hook adds what `[render] current` names,
    whatever the config calls the start note."""
    vault = world / "my-vault"
    ui_world.write(vault, "System/note-interface.toml", ui_world.INTERFACE + '\n[render]\ncurrent = "Memory/Now.md"\n')
    for name in ("Now", "CURRENT", "other"):
        remember(vault / "Memory", name, f"About {name}.", days=70)
    Session(world).ends(days=80)
    assert unopened(world, tidying) == {"other"}


def test_sessions_that_reach_back_34_days_say_only_that(world, tidying):
    remember(folder(world), "style", "Short words.", days=70)
    Session(world).ends(days=34.5)
    Session(world).ends(days=1)
    said = answer(tidying)
    assert (said["days"], said["unopened"]) == (34, [])


@pytest.mark.parametrize("days, created_days, is_listed", [(10, None, False), (59.9, None, False), (60.1, None, True), (10, 70, True), (70, 10, False),
                                                           (10, 60, False), (10, 61, True)])
def test_a_memory_is_as_old_as_it_says_or_else_as_its_file(world, tidying, days, created_days, is_listed):
    """A day alone is over when it ends."""
    created = "" if created_days is None else (dt.datetime.now() - dt.timedelta(days=created_days)).date().isoformat()
    remember(folder(world), "style", "Short words.", days=days, created=created)
    Session(world).ends(days=80)
    assert unopened(world, tidying) == ({"style"} if is_listed else set())


@pytest.fixture
def clock(monkeypatch) -> test_changes.Clock:
    """The time of now, moved on by a test."""
    made = test_changes.Clock(monkeypatch)
    made.ahead = dt.timedelta(0)
    return made


class Watched(sessions.ClaudeCode):
    """Claude Code's provider that keeps which transcripts were read from
    their start, and holds each back until `may_read` is set."""

    def __init__(self) -> None:
        super().__init__()
        self.opened: list[Path] = []
        self.lets_through: Path | None = None
        self.begun, self.may_read = threading.Event(), threading.Event()
        self.may_read.set()

    def open(self, transcript: Path) -> sessions.ClaudeReader:
        self.opened.append(transcript)
        self.begun.set()
        assert transcript == self.lets_through or self.may_read.wait(60)
        return super().open(transcript)

    def holds_after(self, first: Path) -> None:
        self.lets_through = first
        self.may_read.clear()


@pytest.fixture
def provider(monkeypatch) -> Iterator[Watched]:
    made = Watched()
    monkeypatch.setitem(sessions.PROVIDERS, "claude", made)
    yield made
    made.may_read.set()


def aged(world: Path, *names: str) -> list[Path]:
    """Memories of the Garden's folder that are old enough to ask about, in
    a world whose sessions reach back far enough."""
    Session(world).ends(days=80)
    return [remember(folder(world), name, f"About {name}.", days=70) for name in names]


def grow(transcript: Path, session: Session, path: Path) -> None:
    written = len(session.lines)
    session.reads(path)
    with transcript.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(line + "\n" for line in session.lines[written:]))


def test_a_session_that_goes_on_is_read_on_from_where_it_was(world, tidying, provider):
    one, two, _ = aged(world, "one", "two", "three")
    session = Session(world).reads(one)
    transcript = session.ends()
    Session(world).ends(days=2)
    assert unopened(world, tidying) == {"two", "three"}
    assert len(provider.opened) == 2
    grow(transcript, session, two)
    assert unopened(world, tidying) == {"three"}
    assert len(provider.opened) == 2


def test_a_session_that_goes_on_meanwhile_doesnt_keep_the_answer_from_being_ready(world, tidying, provider, monkeypatch):
    monkeypatch.setattr(memoryuse, "WAIT", 0)
    one, _ = aged(world, "one", "two")
    session = Session(world).reads(one)
    transcript = session.ends()
    until = time.monotonic() + 60
    while (said := tidying.document(None))["state"] == "reading" and time.monotonic() < until:
        grow(transcript, session, one)
        time.sleep(0.01)
    assert said["state"] == "ready"
    assert unopened(world, tidying) == {"two"}


def test_many_sessions_are_looked_at_again_after_a_moment_and_at_once_for_a_person(world, tidying, monkeypatch):
    """A page asks every second: with 600 sessions, of which each of three
    stands for 200, it sees after three seconds that one went on."""
    monkeypatch.setattr(memoryuse, "A_SECOND", 1)
    at = 0.0
    tidying.shelves.clock = lambda: at
    one, two = aged(world, "one", "two")
    Session(world).ends(days=61)
    session = Session(world)
    transcript, named = session.ends(), ids(world, None)

    def followed() -> set[str]:
        document = tidying._ask(None).content
        assert document["state"] == "ready"
        return {named[id] for id in document["unopened"]}

    assert unopened(world, tidying) == followed() == {"one", "two"}
    grow(transcript, session, one)
    at = 2.9
    assert followed() == {"one", "two"}
    at = 3.0
    assert followed() == {"two"}
    grow(transcript, session, two)
    assert followed() == {"two"}
    assert unopened(world, tidying) == set()


def test_no_session_is_read_when_nothing_is_left_to_find_out(world, tidying, provider):
    """No memory is old; or the newest session opened each that is."""
    remember(folder(world), "young", "About it.", days=3)
    Session(world).ends(days=80)
    Session(world).ends(days=9)
    assert unopened(world, tidying) == set()
    assert provider.opened == []


def test_while_it_reads_the_groups_are_there_already(world, tidying, provider, monkeypatch):
    monkeypatch.setattr(memoryuse, "WAIT", 0.05)
    one, _ = aged(world, "one", "two")
    remember(folder(world, project=SHOP), "one", "Of the shop.")
    Session(world).reads(one).ends(days=1)
    provider.may_read.clear()
    said = tidying.document(None)
    assert (said["state"], len(said["same"]), said["unopened"], said["days"]) == ("reading", 1, [], 60)
    provider.may_read.set()
    assert unopened(world, tidying) == {"two"}


@pytest.mark.parametrize("refusals", [1, 2])
def test_a_transcript_that_cant_be_opened_for_a_moment_is_waited_for(world, tidying, monkeypatch, refusals):
    """Not told meanwhile that its memory wasn't opened. The refusal stands
    in for a file Windows holds, or too many open ones."""
    one, _ = aged(world, "one", "two")
    path = Session(world).reads(one).ends(days=1)
    real, left = Path.open, [refusals]

    def refuses(self, *args, **kwargs):
        if self == path and left[0]:
            left[0] -= 1
            raise PermissionError(13, "Permission denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuses)
    assert unopened(world, tidying) == {"two"}
    assert left == [0]


def test_a_transcript_that_cant_be_read_is_left_out_and_said_once(world, tidying, monkeypatch, capsys):
    """Until it can be read. What was known of it before still counts."""
    one, two, _ = aged(world, "one", "two", "three")
    session = Session(world).reads(one)
    path = session.ends(days=1)
    assert unopened(world, tidying) == {"two", "three"}
    grow(path, session, two)
    real = sessions.ClaudeReader.read

    def fails(self) -> sessions.Record:
        if self.path == path:
            raise KeyError("secret")
        return real(self)

    monkeypatch.setattr(sessions.ClaudeReader, "read", fails)
    assert unopened(world, tidying) == unopened(world, tidying) == {"two", "three"}
    told = capsys.readouterr().err
    assert told.count("(KeyError)") == 1 and "secret" not in told and path.name not in told
    monkeypatch.setattr(sessions.ClaudeReader, "read", real)
    assert unopened(world, tidying) == {"three"}


def test_a_page_that_only_follows_tries_a_broken_transcript_once_a_minute(world, tidying, monkeypatch, clock):
    """It asks every second. A person who loads Memories has it tried at once."""
    one, _ = aged(world, "one", "two")
    path, tried, real = Session(world).reads(one).ends(days=1), list[Path](), sessions.ClaudeReader.read

    def fails(self) -> sessions.Record:
        if self.path == path:
            tried.append(path)
            raise KeyError("a line nobody knows")
        return real(self)

    def follow() -> None:
        for _ in range(5):
            assert tidying._ask(None).content["state"] == "ready"

    monkeypatch.setattr(sessions.ClaudeReader, "read", fails)
    assert unopened(world, tidying) == {"one", "two"}
    follow()
    before, built = len(tried), tidying.documents.built
    follow()
    assert (len(tried), tidying.documents.built) == (before, built)
    clock.passes(seconds=memoryuse.ROUND + 1)
    follow()
    assert len(tried) == before + 1
    assert unopened(world, tidying) == {"one", "two"} and len(tried) == before + 2


@pytest.mark.parametrize("raised", [SystemExit(3), KeyboardInterrupt(), MemoryError(), GeneratorExit()])
def test_whatever_a_reader_raises_the_answer_gets_ready(world, tidying, provider, monkeypatch, capsys, raised):
    """The one it can't read is left out, and the rest is read."""
    one, two = aged(world, "one", "two")
    sick, well = Session(world).reads(one).ends(days=1), Session(world).reads(two).ends(days=2)
    whole = provider.open

    def opens(transcript: Path) -> sessions.ClaudeReader:
        if transcript == sick:
            raise raised
        return whole(transcript)

    monkeypatch.setattr(provider, "open", opens)
    assert unopened(world, tidying) == {"one"}
    assert well in provider.opened
    assert capsys.readouterr().err.count(type(raised).__name__) == 1


def test_a_thread_that_didnt_start_is_tried_again(world, tidying, monkeypatch):
    one, _ = aged(world, "one", "two")
    Session(world).reads(one).ends(days=1)

    def refuses(self):
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as during:
        during.setattr(threading.Thread, "start", refuses)
        with pytest.raises(changes.NotBuilt):
            tidying.document(None)
    assert unopened(world, tidying) == {"two"}


def test_transcripts_that_are_gone_are_forgotten(world, tidying, provider):
    """And not those of another viewer, which this one doesn't ask about."""
    aged(world, "one")
    remember(folder(world, "acme", SHOP), "own", "About it.", days=70)
    Session(world).ends("acme", days=80)
    theirs, own = [Session(world).ends(days=day) for day in range(1, 4)], Session(world).ends("acme", days=50)
    assert unopened(world, tidying) == {"one", "own"}
    held = tidying.sessions
    assert {path.name for path in held.kept} == {path.name for path in (*theirs, own)}
    for path in theirs[1:]:
        path.unlink()
    assert unopened(world, tidying, acme(world)) == {"own"}
    assert len(held.kept) == 4
    assert unopened(world, tidying) == {"one", "own"}
    assert {path.name for path in held.kept} == {path.name for path, _ in held.readers} == {theirs[0].name, own.name}
    assert len(provider.opened) == 4


def test_a_folder_a_session_named_counts_for_where_it_leads_now(world, tidying):
    aged(world, "one")
    remember(folder(world, project=SHOP), "one", "Of the shop.", title="shop", days=70)
    shortcut = world / "code/remembered"
    ui_world.link(shortcut, folder(world))
    Session(world).reads(shortcut / "one.md").ends(days=1)
    assert unopened(world, tidying) == {"shop"}
    os.unlink(shortcut)
    ui_world.link(shortcut, folder(world, project=SHOP))
    assert unopened(world, tidying) == {"one"}


def test_the_answer_moves_on_with_the_clock(world, tidying, clock):
    """A memory gets old, and the session that opened another is long over."""
    one, _ = aged(world, "one", "two")
    remember(folder(world), "young", "About it.", days=58)
    Session(world).reads(one).ends(days=55)
    assert unopened(world, tidying) == {"two"}
    clock.passes(days=3)
    assert unopened(world, tidying) == {"two", "young"}
    clock.passes(days=3)
    assert unopened(world, tidying) == {"one", "two", "young"}


def test_the_sessions_reach_back_a_day_further_each_day(world, tidying, clock):
    aged(world, "one")
    for path in (world / "home").rglob("*.jsonl"):
        path.unlink()
    Session(world).ends(days=58.5)
    assert answer(tidying)["days"] == 58
    clock.passes(days=1)
    assert (answer(tidying)["days"], unopened(world, tidying)) == (59, set())
    clock.passes(days=1)
    assert (answer(tidying)["days"], unopened(world, tidying)) == (60, {"one"})


def test_every_account_must_have_sessions_that_far_back(world, tidying):
    """Its sessions of before could have opened what the personal account's
    didn't. One without any session hides none."""
    aged(world, "one")
    assert unopened(world, tidying) == {"one"}
    Session(world).ends("acme", days=20.5)
    assert (answer(tidying)["days"], unopened(world, tidying)) == (20, set())


def test_a_text_changed_at_once_to_one_as_long_is_seen(world, tidying, monkeypatch):
    """Two writes in one tick of the clock that dates files, and the page's
    look between them, however late this machine comes to it."""
    one = remember(folder(world), "one", text_of(0, 20))
    remember(folder(world), "two", text_of(0, 20))
    before = one.stat()
    monkeypatch.setattr(vaultscan, "time", SimpleNamespace(time_ns=lambda: before.st_mtime_ns, monotonic=time.monotonic))
    assert same(world, tidying) == [{"one", "two"}]
    one.write_text(one.read_text(encoding="utf-8").replace(text_of(0, 20), text_of(100, 20)), encoding="utf-8", newline="\n")
    os.utime(one, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert one.stat().st_size == before.st_size
    assert same(world, tidying) == []


def test_the_server_ends_while_a_transcript_is_read(world, provider):
    aged(world, "one")
    Session(world).ends(days=1)
    provider.may_read.clear()
    made = Tidying(ui_world.config())
    asking = threading.Thread(target=made.document, args=(None,))
    asking.start()
    assert provider.begun.wait(60)
    made.stop()
    asking.join(60)
    provider.may_read.set()
    assert made.sessions.worker is not None
    made.sessions.worker.join(60)
    assert not asking.is_alive() and not made.sessions.worker.is_alive()


# --- each account its own (eval 3) -------------------------------------------------------------


WRITING = "Memory/writing.md"


def test_an_account_is_told_nothing_of_a_memory_it_cant_see(world, tidying):
    """Its answer is the same, letter by letter, before and after the
    personal account has memories that repeat its own and sessions that
    opened what both may read."""
    view = acme(world, WRITING)
    shared = remember(world / "my-vault/Memory", "writing", "Short words.", days=70)
    own = remember(folder(world, "acme", SHOP), "oven", text_of(0, 40), days=70)
    remember(folder(world, "acme", SHOP), "till", "The till.", days=70)
    Session(world).ends("acme", days=80)
    before = answer(tidying, view)
    assert {ids(world, view)[id] for id in before["unopened"]} == {"writing", "oven", "till"}
    assert (before["same"], before["kept"]) == ([], 0)
    remember(world / "my-vault/Memory", "personal oven", text_of(0, 40), days=70)
    remember(folder(world), "oven", text_of(0, 40), days=70)
    remember(folder(world), "till", "Another till.", days=70)
    Session(world).reads(shared).reads(own).ends(days=1)
    Session(world).ends(days=90)
    assert sorted(map(sorted, same(world, tidying))) == [["oven", "personal oven"], ["till"]]
    assert unopened(world, tidying) == {"personal oven", "oven", "till"}
    assert answer(tidying, view) == before
    assert json.dumps(answer(Tidying(ui_world.config()), view)) == json.dumps(before)


def test_what_an_account_opened_is_said_by_its_own_sessions(world, tidying):
    """The personal account sees the sessions of all."""
    shared = remember(world / "my-vault/Memory", "writing", "Short words.", days=70)
    remember(world / "my-vault/Memory", "private", "Long words.", days=70)
    for account in ("", "acme"):
        Session(world).ends(account, days=80)
    Session(world).reads(shared).ends("acme", days=1)
    assert unopened(world, tidying, acme(world, WRITING)) == set()
    assert unopened(world, tidying) == {"private"}


def test_an_account_that_lost_a_memory_hears_no_more_of_it(world, tidying):
    remember(world / "my-vault/Memory", "writing", text_of(0, 40), days=70)
    remember(folder(world, "acme", SHOP), "own", text_of(0, 40), days=10)
    Session(world).ends("acme", days=80)
    assert unopened(world, tidying, acme(world, WRITING)) == {"writing"}
    assert same(world, tidying, acme(world, WRITING)) == [{"writing", "own"}]
    said = answer(tidying, acme(world))
    assert (said["same"], said["unopened"]) == ([], [])


def test_a_link_in_an_accounts_folder_shows_it_no_other_accounts_session(world, tidying):
    shared = remember(world / "my-vault/Memory", "writing", "Short words.", days=70)
    Session(world).ends("acme", days=80)
    Session(world).ends(days=90)
    Session(world).reads(shared).ends(days=1)
    ui_world.link(config_dir(world, "acme") / "projects/-linked", config_dir(world, "") / "projects/-code")
    assert unopened(world, tidying, acme(world, WRITING)) == {"writing"}


def test_the_account_that_asks_last_is_read_for_first(world, tidying, provider, monkeypatch):
    """However many sessions the personal account's question has still to read."""
    monkeypatch.setattr(memoryuse, "WAIT", 0)
    aged(world, "one")
    remember(folder(world, "acme", SHOP), "own", "About it.", days=70)
    Session(world).ends("acme", days=80)
    theirs = [Session(world).ends(days=day) for day in range(1, 4)]
    own = Session(world).ends("acme", days=50)
    provider.may_read.clear()
    assert tidying.document(None)["state"] == "reading"
    assert provider.begun.wait(60)
    assert tidying.document(acme(world))["state"] == "reading"
    provider.may_read.set()
    assert unopened(world, tidying, acme(world)) == {"own"}
    assert provider.opened[:2] == [theirs[0], own]
    assert unopened(world, tidying) == {"one", "own"}


# --- what a person keeps (eval 4) --------------------------------------------------------------


def kept_files(world: Path, account: str = "personal") -> set[str]:
    return {path.stem for path in (world / "my-vault/.erudition/memory-keep" / account).glob("*")}


def group_id(ids: list[str]) -> str:
    """As the prd says it, so that the page can make it of an answer."""
    return hashlib.sha256("".join(sorted(ids)).encode()).hexdigest()[:16]


@pytest.fixture
def untidy(world, tidying) -> dict:
    """Two memories that say the same, and `old`, that no session opened."""
    aged(world, "old")
    for project in (GARDEN, SHOP):
        remember(folder(world, project=project), "beds", text_of(0, 40), days=1)
    said = answer(tidying)
    assert (len(said["same"]), len(said["unopened"]), said["kept"]) == (1, 1, 0)
    return said


def test_what_is_kept_is_out_of_the_list_until_it_is_brought_back(world, tidying, untidy):
    memory, group = untidy["unopened"][0], group_id(untidy["same"][0])
    assert tidying.keep(None, memory, True) == {**untidy, "unopened": [], "kept": 1}
    assert tidying.keep(None, group, True) == {**untidy, "unopened": [], "same": [], "kept": 2}
    assert kept_files(world) == {memory, group}
    assert answer(Tidying(ui_world.config()))["kept"] == 2
    assert tidying.keep(None, memory, False) == {**untidy, "same": [], "kept": 1}
    assert tidying.keep(None, memory, False) == {**untidy, "same": [], "kept": 1}
    assert tidying.keep(None, memory, True)["kept"] == 2
    assert tidying.bring_back(None) == untidy
    assert kept_files(world) == set()


@pytest.mark.parametrize("days, is_kept", [(179, True), (181, False)])
def test_a_keep_runs_out_after_180_days(world, tidying, untidy, clock, days, is_kept):
    """And its file goes the first time it is read after that."""
    group = group_id(untidy["same"][0])
    tidying.keep(None, group, True)
    clock.passes(days=days)
    assert (answer(tidying)["same"] == [], kept_files(world)) == (is_kept, {group} if is_kept else set())


def test_a_keep_ends_when_a_text_changes(world, tidying, untidy):
    """A group's when any of its memories does."""
    memory, group = untidy["unopened"][0], group_id(untidy["same"][0])
    tidying.keep(None, memory, True)
    tidying.keep(None, group, True)
    remember(folder(world), "old", "About it, corrected.", days=70)
    assert (answer(tidying)["unopened"], kept_files(world)) == ([memory], {group})
    remember(folder(world), "beds", text_of(0, 41), days=1)
    assert (answer(tidying), kept_files(world)) == (untidy, set())


@pytest.mark.parametrize("changed", [GARDEN, SHOP])
def test_a_groups_keep_ends_with_the_text_of_any_in_it(world, tidying, untidy, changed):
    group = group_id(untidy["same"][0])
    tidying.keep(None, group, True)
    remember(folder(world, project=changed), "beds", text_of(0, 41), days=1)
    assert (answer(tidying), kept_files(world)) == (untidy, set())


def test_what_is_kept_is_changed_by_one_at_a_time(world, tidying, untidy, monkeypatch):
    """Another server's "Bring back" waits until a Keep is written, and then
    brings that back, too."""
    other, write, waited = Tidying(ui_world.config()), memoryuse.write_atomic, []
    bringing = threading.Thread(target=other.bring_back, args=(None,))

    def writes(*args) -> None:
        bringing.start()
        bringing.join(0.5)
        waited.append(bringing.is_alive())
        write(*args)

    monkeypatch.setattr(memoryuse, "write_atomic", writes)
    tidying.keep(None, untidy["unopened"][0], True)
    bringing.join(60)
    other.stop()
    assert (waited, answer(tidying), kept_files(world)) == ([True], untidy, set())


@pytest.mark.parametrize("which", ["memory-keep", "memory-keep/personal"])
def test_a_folder_that_leads_elsewhere_is_never_followed(world, tidying, untidy, which):
    """What lies there keeps nothing, isn't dropped when it is over and isn't
    brought back; a Keep puts a folder of its own in the link's place."""
    memory, workdir, elsewhere = untidy["unopened"][0], world / "my-vault/.erudition", world / "elsewhere"
    tidying.keep(None, memory, True)
    written = (workdir / f"memory-keep/personal/{memory}.json").read_text(encoding="utf-8")
    beside = elsewhere if which.endswith("personal") else elsewhere / "personal"
    beside.mkdir(parents=True)
    for name, days in ((memory, 0), ("a" * 32, 0), ("b" * 32, 400)):
        (beside / f"{name}.json").write_text(written, encoding="utf-8")
        os.utime(beside / f"{name}.json", (time.time() - days * 86400,) * 2)
    shutil.rmtree(workdir / which)
    ui_world.link(workdir / which, elsewhere)
    there = {path.name: path.read_bytes() for path in beside.iterdir()}
    assert answer(tidying) == untidy
    assert tidying.bring_back(None) == untidy
    assert tidying.keep(None, memory, False) == untidy
    assert {path.name: path.read_bytes() for path in beside.iterdir()} == there
    assert tidying.keep(None, memory, True) == {**untidy, "unopened": [], "kept": 1}
    assert {path.name: path.read_bytes() for path in beside.iterdir()} == there
    assert not ui_world.is_link(workdir / which) and kept_files(world) == {memory}


def test_a_kept_file_that_leads_elsewhere_is_never_followed(world, tidying, untidy):
    memory, elsewhere = untidy["unopened"][0], world / "elsewhere.json"
    tidying.keep(None, memory, True)
    path = world / f"my-vault/.erudition/memory-keep/personal/{memory}.json"
    path.rename(elsewhere)
    ui_world.link(path, elsewhere)
    there = elsewhere.read_bytes()
    assert answer(tidying) == untidy
    assert tidying.bring_back(None) == untidy and path.is_symlink(), "it is none of the viewer's"
    assert tidying.keep(None, memory, True) == {**untidy, "unopened": [], "kept": 1}
    assert elsewhere.read_bytes() == there and not path.is_symlink()


def test_a_keep_dated_in_the_future_counts_from_now(world, tidying, untidy, clock):
    """The clock was 400 days ahead when it was made, and was put right."""
    memory = untidy["unopened"][0]
    clock.passes(days=400)
    assert tidying.keep(None, memory, True)["kept"] == 1
    clock.passes(days=-400)
    assert answer(tidying)["kept"] == 1
    clock.passes(days=179)
    assert answer(tidying)["kept"] == 1
    clock.passes(days=2)
    assert (answer(tidying)["kept"], kept_files(world)) == (0, set())


def test_a_kept_memory_that_is_deleted_and_brought_back_is_still_kept(world, tidying, untidy):
    memory = untidy["unopened"][0]
    tidying.keep(None, memory, True)
    path = folder(world) / "old.md"
    path.rename(path.with_suffix(".away"))
    assert (answer(tidying)["kept"], kept_files(world)) == (0, {memory})
    path.with_suffix(".away").rename(path)
    assert (answer(tidying)["unopened"], answer(tidying)["kept"]) == ([], 1)


@pytest.mark.parametrize("what", ["", "{", "[]", "null", '{"schema": 1}', "\x00\x00", '{"schema": 9, "id": "ID", "text": "TEXT", "at": "NOW"}',
                                  '{"schema": 1, "id": "other", "text": "TEXT", "at": "NOW"}', '{"schema": 1, "id": "ID", "text": 3, "at": "NOW"}',
                                  '{"schema": 1, "id": "ID", "text": "TEXT", "at": "yesterday"}', '{"schema": 1, "id": "ID", "text": "TEXT", "at": 4}',
                                  '{"schema": 1, "id": "ID", "text": "TEXT", "at": "2026-01-01T00:00:00"}', "[" * 100_000])
def test_a_broken_file_keeps_nothing_and_breaks_nothing(world, tidying, untidy, what):
    """It lies there until it is as old as a keep gets, or is replaced."""
    memory = untidy["unopened"][0]
    tidying.keep(None, memory, True)
    path = next((world / "my-vault/.erudition/memory-keep/personal").iterdir())
    whole = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(what.replace("ID", memory).replace("TEXT", whole["text"]).replace("NOW", whole["at"]), encoding="utf-8")
    assert answer(tidying) == untidy
    assert kept_files(world) == {memory}
    assert tidying.keep(None, memory, True)["kept"] == 1
    path.write_text(what, encoding="utf-8")
    os.utime(path, (time.time() - 181 * 86400,) * 2)
    assert answer(tidying) == untidy
    assert kept_files(world) == set()


def test_other_files_beside_the_kept_ones_are_left_alone(world, tidying, untidy):
    tidying.keep(None, untidy["unopened"][0], True)
    beside = world / "my-vault/.erudition/memory-keep/personal"
    names = ["notes.txt", "0123.json", f"{'g' * 32}.json", f"{'a' * 32}.json.tmp"]
    for name in names:
        (beside / name).write_text("mine", encoding="utf-8")
        os.utime(beside / name, (0, 0))
    (beside / f"{'b' * 32}.json").mkdir()
    assert answer(tidying)["kept"] == 1
    tidying.bring_back(None)
    assert {path.name for path in beside.iterdir()} == {*names, f"{'b' * 32}.json"}


@pytest.fixture
def no_wait(monkeypatch):
    """Waiting for a file that another program holds takes no time."""
    now = [0.0]
    monkeypatch.setattr(dailynote, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds)))


def says_busy(told: Exception) -> bool:
    """Whether it says that another program was in the way, as the page's
    server tells it from any other failure, and names no path."""
    why = told.why if isinstance(told, changes.NotBuilt) else told
    return isinstance(why, TimeoutError) and "memory-keep" not in str(why)


def busy(work: Callable[[], object]) -> bool:
    with pytest.raises((TimeoutError, changes.NotBuilt)) as told:
        work()
    return says_busy(told.value)


def pressed_until_it_is_done(work: Callable[[], object]) -> None:
    """As a person does who is told that it is busy."""
    until = time.monotonic() + 60
    while True:
        try:
            work()
            return
        except (TimeoutError, changes.NotBuilt) as told:
            if not says_busy(told) or time.monotonic() > until:
                raise


def test_a_kept_file_that_cant_be_read_is_waited_for_and_never_called_not_kept(world, tidying, untidy, monkeypatch, no_wait):
    memory = untidy["unopened"][0]
    tidying.keep(None, memory, True)
    path, real, held = world / f"my-vault/.erudition/memory-keep/personal/{memory}.json", Path.open, [10**6]
    os.utime(path, (time.time() - 181 * 86400,) * 2)

    def refuses(self, *args, **kwargs):
        if self == path and held[0]:
            held[0] -= 1
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuses)
    assert busy(lambda: tidying.document(None))
    held[0] = 2
    assert (answer(tidying)["kept"], kept_files(world)) == (1, {memory})


def test_a_kept_group_is_never_called_not_kept_while_a_file_of_it_is_held(world, tidying, monkeypatch, no_wait):
    """Without it the rest of the group is another one. A held file of a
    memory that nothing kept needs is only left out."""
    three = [remember(folder(world), name, text_of(0, 30), days=5) for name in ("one", "two", "three")]
    loose = remember(folder(world), "loose", text_of(200, 30))
    tidying.keep(None, group_id(answer(tidying)["same"][0]), True)
    real, held = Path.open, list[Path]()

    def refuses(self, *args, **kwargs):
        if self in held:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuses)
    for path in (three[1], loose):
        os.utime(path, (time.time() - 86400,) * 2)
        held[:] = [path]
        if path == loose:
            assert (answer(tidying)["same"], answer(tidying)["kept"]) == ([], 1)
        else:
            assert busy(lambda: tidying.document(None))
        held.clear()
        assert (answer(tidying)["same"], answer(tidying)["kept"]) == ([], 1)


@pytest.mark.parametrize("keep", [True, False])
def test_a_keep_whose_file_another_program_holds_is_busy(world, tidying, untidy, monkeypatch, no_wait, keep):
    memory = untidy["unopened"][0]
    tidying.keep(None, memory, True)
    path = world / f"my-vault/.erudition/memory-keep/personal/{memory}.json"
    real, held = {"replace": os.replace, "unlink": Path.unlink}, [10**6]

    def refuses(what, target, *args, **kwargs):
        if path in (Path(target), *map(Path, args)) and held[0]:
            held[0] -= 1
            raise PermissionError(13, "in use", str(path))
        return real[what](target, *args, **kwargs)

    monkeypatch.setattr(os, "replace", partial(refuses, "replace"))
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: refuses("unlink", self, missing_ok=missing_ok))
    change = (lambda: tidying.keep(None, memory, True)) if keep else lambda: tidying.bring_back(None)
    assert busy(change) and (keep or busy(lambda: tidying.keep(None, memory, False)))
    assert kept_files(world) == {memory}
    held[0] = 2
    assert change()["kept"] == int(keep)


@pytest.mark.parametrize("what", ["keep", "bring back"])
def test_what_is_done_is_said_though_the_list_cant_be_told_then(world, tidying, monkeypatch, no_wait, what):
    """Another program takes a file of a kept group right after the change was
    written: whether that group is still the same can't be told, and the
    change was made all the same. Before it is made, "busy" is the truth."""
    aged(world, "old")
    three = [remember(folder(world), name, text_of(0, 30), days=5) for name in ("one", "two", "three")]
    group, [one] = group_id(answer(tidying)["same"][0]), answer(tidying)["unopened"]
    tidying.keep(None, group, True)
    if what == "bring back":
        tidying.keep(None, one, True)
    held, real = list[Path](), Path.open

    def refuses(self, *args, **kwargs):
        if self in held:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    def is_taken(work: Callable[..., None]) -> Callable[..., None]:
        def and_then(*args: object) -> None:
            work(*args)
            os.utime(three[1], (time.time() - 86400,) * 2)
            held[:] = [three[1]]
        return and_then

    monkeypatch.setattr(Path, "open", refuses)
    if what == "keep":
        monkeypatch.setattr(tidying, "_write", is_taken(tidying._write))
        assert tidying.keep(None, one, True) == {"state": "done"}
        assert kept_files(world) == {group, one}
    else:
        monkeypatch.setattr(memoryuse, "_remove", is_taken(memoryuse._remove))
        assert tidying.keep(None, one, False) == {"state": "done"}
        assert kept_files(world) == {group}
    assert busy(lambda: tidying.document(None)) and busy(lambda: tidying.keep(None, one, True))
    held.clear()
    assert answer(tidying)["kept"] == (2 if what == "keep" else 1)


def test_two_tabs_and_two_servers_at_once_leave_whole_files(world, tidying, untidy):
    """Each keeps and brings back what the other does; at last all is kept."""
    named, other = [untidy["unopened"][0], group_id(untidy["same"][0])], Tidying(ui_world.config())
    failed: list[Exception] = []

    def tab(server: Tidying, turn: int) -> None:
        try:
            for step in range(12):
                if (step + turn) % 4 == 3:
                    pressed_until_it_is_done(lambda: server.bring_back(None))
                else:
                    pressed_until_it_is_done(partial(server.keep, None, named[(step + turn) % 2], (step + turn) % 3 > 0))
            for id in named:
                pressed_until_it_is_done(partial(server.keep, None, id, True))
        except Exception as exc:  # noqa: BLE001
            failed.append(exc)

    tabs = [threading.Thread(target=tab, args=(server, turn)) for turn, server in enumerate((tidying, other, tidying, other))]
    for one in tabs:
        one.start()
    for one in tabs:
        one.join(120)
    other.stop()
    assert failed == []
    assert answer(tidying) == {**untidy, "same": [], "unopened": [], "kept": 2}
    assert kept_files(world) == set(named)
    assert not list((world / "my-vault/.erudition").glob("*.tmp"))


@pytest.mark.parametrize("step", ["replace", "fsync"])
def test_a_crash_while_it_is_written_keeps_nothing_or_all(world, tidying, untidy, monkeypatch, step):
    memory = untidy["unopened"][0]

    def dies(*args):
        raise KeyboardInterrupt

    with monkeypatch.context() as during:
        during.setattr(os, step, dies)
        with pytest.raises(KeyboardInterrupt):
            tidying.keep(None, memory, True)
    assert (answer(tidying), kept_files(world)) == (untidy, set())
    assert tidying.keep(None, memory, True)["kept"] == 1


@pytest.mark.parametrize("keep", [True, False])
def test_an_id_the_viewer_has_no_memory_for_is_no_memory(world, tidying, untidy, keep):
    """Also for one that is another account's, or a group that only the
    personal account sees; and nothing is written down of it."""
    Session(world).ends("acme", days=80)
    remember(folder(world, "acme", SHOP), "till", "The till.", days=70)
    named = [untidy["unopened"][0], group_id(untidy["same"][0]), *untidy["same"][0]]
    for view, ids in ((acme(world), [*named, "0" * 32]), (None, ["0" * 32, "0" * 16, "../personal", ""])):
        for id in ids:
            with pytest.raises(memories.NoMemory) as told:
                tidying.keep(view, id, keep)
            assert str(told.value) == str(memories.NoMemory())
    assert not (world / "my-vault/.erudition/memory-keep").exists()


def test_what_one_account_keeps_hides_nothing_from_another(world, tidying):
    remember(world / "my-vault/Memory", "writing", "Short words.", days=70)
    for account in ("", "acme"):
        Session(world).ends(account, days=80)
    view = acme(world, WRITING)
    shared = answer(tidying, view)["unopened"]
    assert tidying.keep(None, shared[0], True)["kept"] == 1
    assert (answer(tidying, view)["unopened"], answer(tidying, view)["kept"]) == (shared, 0)
    assert tidying.keep(view, shared[0], True)["kept"] == 1
    assert tidying.bring_back(None)["unopened"] == shared
    assert (answer(tidying, view)["unopened"], kept_files(world, "acme")) == ([], set(shared))
