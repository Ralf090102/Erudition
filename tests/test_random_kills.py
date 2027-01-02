"""`scripts/random_kills.py`, which kills an installed Erudition at random instants: what it sees in a vault afterwards, the
calls it makes from a seed, which processes it ends, and where it refuses to work. Erudition isn't started here. The
vaults below are written by hand, in the shapes that the installed program left in a trial; that it still writes them so
is shown by each real run, which would find every line at fault."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "random_kills.py"
_spec = importlib.util.spec_from_file_location("random_kills", SCRIPT)
assert _spec is not None and _spec.loader is not None
random_kills = importlib.util.module_from_spec(_spec)
sys.modules["random_kills"] = random_kills
_spec.loader.exec_module(random_kills)

from random_kills import Draft, Listed, Thing, look  # noqa: E402

DAY = "Daily/2027-01/2027-01-02.md"
PLAIN = "Notes/plain.md"
WORK = "Notes/work.md"
INDEX = "Memory/MEMORY.md"
MEMORY = "Memory/feedback_short.md"
NEW = "Notes/new.md"
PENDING = "## Log (pending)"


def log_line(word: str) -> str:
    return f"- [[Bakery]] {word} happened → {word} works (manual)"


def draft_line(word: str, number: str) -> str:
    return f"- [[Bakery]] Fixed the oven {word} → {word} works (auto:session@mac) ^{number}"


BASE = {
    PLAIN: "# Plain\n\nNobody writes here.\n",
    WORK: "# Work\n\n- row zqrowaaaaa\n- row zqrowbbbbb\n",
    INDEX: "# Memories\n\n- [Old](feedback_old.md): an old one\n",
    "Memory/feedback_old.md": "---\nname: old\n---\n\nOld.\n",
    "System/pins.toml": '[erudition]\nversion = "0.24.0"\n',
}

AFTER = {
    **BASE,
    WORK: "# Work\n\n- row zqrowaaaaa\n- new zqnewrowaa\n\n- added zqaddedaaa\n- and its end zqaddedaaa\n",
    INDEX: BASE[INDEX] + "- [Short](feedback_short.md): zqmemoryaa is short\n",
    MEMORY: "---\nname: short\ndescription: zqmemoryaa is short\nmetadata:\n  type: feedback\nsessions: 2027-01-02\nupdated: 2027-01-02\n---\n\nKeep zqmemoryaa short (stated 2027-01-02)\nalways\n",
    NEW: "# New zqnoteaaaa\n\nfirst\nlast zqnoteaaaa\n",
    "CURRENT.md": "# Current\n" + log_line("zqanswered") + "\n",
    DAY: "\n".join(["---", "type: daily", "---", "", "## Goals", "", "## Log", log_line("zqanswered"), log_line("zqbykilled"),
                    draft_line("zqapproved", "aaaaaaaa2222"), "", PENDING, draft_line("zqwaitingg", "bbbbbbbb2222"), ""]),
    "System/pins.toml": '[erudition]\nversion = "0.25.0"\n',
}


def listed() -> Listed:
    """What a run would have on its list by now: answered, unanswered, replaced, and drafts in each state."""
    old = Thing(0, "row", "zqrowbbbbb", [(WORK, "- row zqrowbbbbb")], "never")
    return Listed(
        base={path: text.encode() for path, text in BASE.items()}, daily=DAY, daily_template="---\ntype: daily\n---\n\n## Goals\n\n## Log\n",
        rendered={"CURRENT.md"}, pins={"0.25.0"},
        things=[
            Thing(1, "log line", "zqanswered", [(DAY, log_line("zqanswered"))]),
            Thing(2, "log line", "zqbykilled", [(DAY, log_line("zqbykilled"))], "maybe"),
            Thing(3, "log line", "zqneverwas", [(DAY, log_line("zqneverwas"))], "maybe"),
            Thing(4, "new note", "zqnoteaaaa", [(NEW, AFTER[NEW].strip("\n"))]),
            Thing(5, "text added", "zqaddedaaa", [(WORK, "- added zqaddedaaa\n- and its end zqaddedaaa")]),
            Thing(0, "row", "zqrowaaaaa", [(WORK, "- row zqrowaaaaa")]),
            old, Thing(6, "text replaced", "zqnewrowaa", [(WORK, "- new zqnewrowaa")], instead=old),
            Thing(7, "memory", "zqmemoryaa", [(MEMORY, "Keep zqmemoryaa short (stated 2027-01-02)\nalways"), (MEMORY, "description: zqmemoryaa is short"),
                                              (INDEX, "- [Short](feedback_short.md): zqmemoryaa is short")]),
        ],
        drafts=[
            Draft(8, "Bakery", {"zqapproved": "Fixed the oven zqapproved → zqapproved works"}, "approved", "Fixed the oven zqapproved → zqapproved works"),
            Draft(9, "Bakery", {"zqwaitingg": "Fixed the oven zqwaitingg → zqwaitingg works"}, "waiting"),
            Draft(10, "Bakery", {"zqdiscarde": "Fixed the oven zqdiscarde → zqdiscarde works"}, "discarded"),
            Draft(11, "Bakery", {"zqundrafte": "Fixed the oven zqundrafte → zqundrafte works"}, "maybe"),
        ])


class Clone:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Someone")
        self.git("config", "user.email", "someone@example.com")
        for path, text in AFTER.items():
            self.write(path, text)
        self.write(".gitignore", "CURRENT.md\n.erudition/\n")
        self.save()

    def git(self, *args: str) -> str:
        found = shutil.which("git")
        assert found
        return subprocess.run([found, "-C", str(self.folder), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=True).stdout

    def read(self, path: str) -> str:
        return (self.folder / path).read_text(encoding="utf-8")

    def write(self, path: str, text: str) -> None:
        (self.folder / path).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / path).write_text(text, encoding="utf-8", newline="\n")

    def change(self, path: str, old: str, new: str) -> None:
        assert old in self.read(path)
        self.write(path, self.read(path).replace(old, new))

    def save(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "saved")


@pytest.fixture
def clone(tmp_path) -> Clone:
    made = Clone(tmp_path / "my-vault")
    return made


def seen(clone: Clone, what: Listed | None = None) -> list[tuple[int, str]]:
    what = what or listed()
    what.base[".gitignore"] = b"CURRENT.md\n.erudition/\n"
    return [(fault.play, fault.point) for fault in look(clone.folder, what)]


def test_a_vault_as_the_list_has_it_is_well(clone):
    assert seen(clone) == []


def _drop(path: str, line: str):
    return lambda clone: clone.change(path, line + "\n", "")


def _add(path: str, line: str, before: str):
    return lambda clone: clone.change(path, before, line + "\n" + before)


WRONG = {
    "an answered line is missing": (_drop(DAY, log_line("zqanswered")), 1, "lost"),
    "an answered line is there twice": (_add(DAY, log_line("zqanswered"), log_line("zqbykilled")), 1, "twice"),
    "an answered line is there again in another note": (_add(WORK, log_line("zqanswered"), "- row zqrowaaaaa"), 1, "twice"),
    "half of an answered line": (lambda c: c.change(DAY, log_line("zqanswered"), log_line("zqanswered")[:30]), 1, "in part"),
    "an unanswered line is there twice": (_add(DAY, log_line("zqbykilled"), log_line("zqbykilled")), 2, "twice"),
    "half of an unanswered line": (lambda c: c.change(DAY, log_line("zqbykilled"), log_line("zqbykilled")[:30]), 2, "in part"),
    "a new note is missing": (lambda c: (c.folder / NEW).unlink(), 4, "lost"),
    "a new note ends too early": (lambda c: c.change(NEW, "last zqnoteaaaa\n", ""), 4, "in part"),
    "half of what was added": (_drop(WORK, "- and its end zqaddedaaa"), 5, "in part"),
    "what was replaced came back": (_add(WORK, "- row zqrowbbbbb", "- new zqnewrowaa"), 0, "came back"),
    "neither the old text nor the new one": (_drop(WORK, "- new zqnewrowaa"), 6, "lost"),
    "a memory isn't in the index": (_drop(INDEX, "- [Short](feedback_short.md): zqmemoryaa is short"), 7, "in part"),
    "an approved draft is in no Log": (_drop(DAY, draft_line("zqapproved", "aaaaaaaa2222")), 8, "approved"),
    "an approved draft is in the Log twice": (_add(DAY, draft_line("zqapproved", "aaaaaaaa2222"), log_line("zqanswered")), 8, "approved"),
    "an approved draft waits as well": (_add(DAY, draft_line("zqapproved", "aaaaaaaa2222"), draft_line("zqwaitingg", "bbbbbbbb2222")), 8, "approved"),
    "a waiting draft is gone": (_drop(DAY, draft_line("zqwaitingg", "bbbbbbbb2222")), 9, "lost"),
    "a waiting draft stands in the Log": (_add(DAY, draft_line("zqwaitingg", "bbbbbbbb2222"), log_line("zqanswered")), 9, "twice"),
    "a discarded draft waits again": (_add(DAY, draft_line("zqdiscarde", "cccccccc2222"), draft_line("zqwaitingg", "bbbbbbbb2222")), 10, "discarded"),
    "a discarded draft is in the Log": (_add(DAY, draft_line("zqdiscarde", "cccccccc2222"), log_line("zqanswered")), 10, "discarded"),
    "an unanswered draft waits twice": (_add(DAY, "\n".join([draft_line("zqundrafte", "dddddddd2222")] * 2), draft_line("zqwaitingg", "bbbbbbbb2222")), 11, "twice"),
    "an untouched note was changed": (lambda c: c.change(PLAIN, "Nobody", "nobody"), 0, "untouched"),
    "an untouched note lost its last line break": (lambda c: c.write(PLAIN, BASE[PLAIN].rstrip("\n")), 0, "untouched"),
    "an untouched note is gone": (lambda c: (c.folder / PLAIN).unlink(), 0, "untouched"),
    "a line of a note that was written to is gone": (lambda c: c.change(WORK, "# Work\n", ""), 0, "untouched"),
    "a line that nobody wrote": (_add(WORK, "- who wrote this", "- row zqrowaaaaa"), 0, "untouched"),
    "the pin is neither the old nor the new one": (lambda c: c.write("System/pins.toml", '[erudition]\nversion = "0.2'), 0, "pin"),
    "a temp file was committed": (lambda c: c.write("Notes/new.md.tmp4711", "# New"), 0, "name"),
}


@pytest.mark.parametrize("change, play, point", WRONG.values(), ids=WRONG)
def test_each_wrong_result_is_named(clone, change, play, point):
    change(clone)
    clone.save()
    assert (play, point) in (found := seen(clone)), found
    assert {point for _, point in found} == {point}, "one thing that is wrong is told once, by its own name"


def test_a_temp_file_that_was_committed_and_then_deleted_is_named(clone):
    clone.write("Notes/.new.md.tmp", "# New")
    clone.save()
    (clone.folder / "Notes/.new.md.tmp").unlink()
    clone.save()
    assert seen(clone) == [(0, "name")]


def test_what_git_was_left_with_is_named(clone):
    clone.write(NEW, AFTER[NEW])
    lock = clone.folder / ".git" / "refs" / "heads" / "main.lock"
    lock.touch()
    assert seen(clone) == [(0, "lock")]
    lock.unlink()
    (clone.folder / ".git" / "MERGE_HEAD").write_text(clone.git("rev-parse", "HEAD"), encoding="utf-8")
    assert seen(clone) == [(0, "git")]
    (clone.folder / ".git" / "MERGE_HEAD").unlink()
    _drop(DAY, log_line("zqbykilled"))(clone)
    assert seen(clone) == [(0, "git")], "a change that wasn't committed"


def test_a_replacement_without_an_answer_leaves_one_of_the_two(clone):
    what = listed()
    new = next(thing for thing in what.things if thing.instead)
    new.need = new.instead.need = "maybe"
    assert seen(clone, what) == []
    clone.change(WORK, "- new zqnewrowaa", "- row zqrowbbbbb")
    clone.save()
    assert seen(clone, what) == []
    _drop(WORK, "- row zqrowbbbbb")(clone)
    clone.save()
    assert seen(clone, what) == [(6, "lost")]


def test_doctors_new_faults_are_named_and_its_old_ones_arent():
    before = {"checks": [{"id": "skills", "status": "fail", "subject": None, "detail": "not linked"}, {"id": "access", "status": "ok", "subject": None, "detail": ""}]}
    after = {"checks": [*before["checks"][:1], {"id": "access", "status": "fail", "subject": None, "detail": "the lock can't be read"}]}
    assert random_kills.doctors_faults(before, before) == []
    (fault,) = random_kills.doctors_faults(before, after)
    assert fault.point == "doctor" and "the lock can't be read" in fault.says
