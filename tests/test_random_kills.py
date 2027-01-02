"""`scripts/random_kills.py`, which kills an installed Erudition at random instants: what it sees in a vault afterwards, the
calls it makes from a seed, which processes it ends, and where it refuses to work. Erudition isn't started here. The
vaults below are written by hand, in the shapes that the installed program left in a trial; that it still writes them so
is shown by each real run, which would find every line at fault."""

from __future__ import annotations

import ast
import importlib.util
import itertools
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from lifelines import Lifelines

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
        self.git("config", "maintenance.auto", "false")  # its lock, in the background, would be seen as one that was left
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


def _move(line: str, under: str):
    """To the place right below a heading, or to the top of the file."""
    def change(clone):
        text = clone.read(DAY).replace(line + "\n", "")
        clone.write(DAY, text.replace(under + "\n", f"{under}\n{line}\n", 1) if under else f"{line}\n{text}")
    return change


WRONG = {
    "an answered line is missing": (_drop(DAY, log_line("zqanswered")), 1, "lost"),
    "an answered line is there twice": (_add(DAY, log_line("zqanswered"), log_line("zqbykilled")), 1, "twice"),
    "an answered line is there again in another note": (_add(WORK, log_line("zqanswered"), "- row zqrowaaaaa"), 1, "twice"),
    "half of an answered line": (lambda c: c.change(DAY, log_line("zqanswered"), log_line("zqanswered")[:30]), 1, "in part"),
    "an unanswered line is there twice": (_add(DAY, log_line("zqbykilled"), log_line("zqbykilled")), 2, "twice"),
    "half of an unanswered line": (lambda c: c.change(DAY, log_line("zqbykilled"), log_line("zqbykilled")[:30]), 2, "in part"),
    "an answered line stands under another heading": (_move(log_line("zqanswered"), "## Goals"), 1, "out of place"),
    "an answered line waits like a draft": (_move(log_line("zqanswered"), PENDING), 1, "out of place"),
    "an answered line stands above the first heading": (_move(log_line("zqanswered"), ""), 1, "out of place"),
    "an unanswered line stands under another heading": (_move(log_line("zqbykilled"), "## Goals"), 2, "out of place"),
    "the pin's file is gone": (lambda c: (c.folder / "System/pins.toml").unlink(), 0, "pin"),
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


def test_a_file_that_came_in_with_a_merge_or_under_another_name_is_named(clone):
    for name, stays in ((".erudition/x.json", True), ("Notes/.new.md.tmp", False)):
        start = clone.git("rev-parse", "HEAD").strip()
        clone.git("switch", "-q", "-c", "elsewhere")
        clone.git("commit", "-q", "--allow-empty", "-m", "on one side")
        clone.git("switch", "-q", "main")
        clone.git("commit", "-q", "--allow-empty", "-m", "on the other")
        clone.git("merge", "-q", "--no-commit", "--no-ff", "elsewhere")
        clone.write(name, "{}")
        clone.git("add", "-f", name)
        clone.git("commit", "-q", "-m", "merged")
        assert clone.git("rev-parse", "HEAD^2"), "a merge"
        if not stays:
            clone.git("rm", "-q", "-f", name)
            clone.git("commit", "-q", "-m", "dropped")
        assert seen(clone) == [(0, "name")], name
        clone.git("reset", "-q", "--hard", start)
        clone.git("branch", "-q", "-D", "elsewhere")
    for old, new in ((NEW, "Notes/new.md.tmp"), ("Notes/new.md.tmp", NEW)):
        clone.git("mv", old, new)
        clone.git("commit", "-q", "-m", "renamed")
    assert seen(clone) == [(0, "name")], "renamed and back"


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


# --- the calls it makes -----------------------------------------------------------------------------------


def calls(seed: int, number: int) -> list:
    return list(itertools.islice(random_kills.calls(seed), number))


def test_a_seed_plays_the_same_calls_in_the_same_order():
    assert calls(7, 400) == calls(7, 400)
    assert calls(7, 400)[:100] == calls(7, 100), "how many are played changes none"
    assert calls(7, 50) != calls(8, 50)


def test_the_calls_reach_every_kind_and_follow_a_draft_from_its_session_to_its_decision():
    played = calls(3, 1000)
    assert {call.kind for call in played} == set(random_kills.KINDS)
    words = [word for call in played for word in call.words]
    assert len(words) == len(set(words)) and all(random_kills.WORD.fullmatch(word) for word in words)
    assert 150 < sum(call.alone for call in played) < 250, "one in five ends the program alone"
    drafted, decided, went_on = set(), set(), 0
    for call in played:
        if call.kind in random_kills.DECISIONS:
            assert call.target in drafted and call.target not in decided
            decided.add(call.target)
        elif call.target is not None and call.kind in random_kills.DRAFTING:
            went_on += call.target in decided
            drafted.add(call.target)
    assert went_on > 20, "sessions go on after their draft was decided"


def test_a_kill_counts_when_the_program_still_had_something_to_write():
    times = random_kills.Times()
    for last in (0.1, 0.2, 0.9):
        times.first("Stop", last_change=last, end=1.0)
    assert times.usual_end("Stop") == 1.0
    times.killed("Stop", 0.19)
    times.killed("Stop", 0.21)
    assert times.met == {"Stop": 1} and times.kills == {"Stop": 2}


# --- what it may end --------------------------------------------------------------------------------------

SLEEPS = "import time; time.sleep(60)"


@pytest.fixture
def family(tmp_path) -> Iterator:
    made = random_kills.Family(random_kills.a_word())
    yield made
    made.end_all()


def started(argv: list[str], **env: str) -> subprocess.Popen:
    return subprocess.Popen(argv, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _has_ended(connection) -> bool:
    with connection:
        connection.settimeout(10)
        try:
            return connection.recv(1) == b""
        except ConnectionResetError:  # platform: how Windows tells that a program was ended
            return True
        except TimeoutError:
            return False


def test_it_ends_all_that_it_started_and_nothing_else(family):
    """Programs that sleep stand in for Erudition and for those of other agents and of the user."""
    held, others = Lifelines(), Lifelines()
    name, sleeps = random_kills.MARK, [sys.executable, "-c", others.line + "; " + SLEEPS]
    strangers = {
        "without the word": started(sleeps),
        "with another run's": started(sleeps, **{name: random_kills.a_word()}),
        "with a longer one": started(sleeps, **{name: family.word + "a"}),
        "with the beginning of it": started(sleeps, **{name: family.word[:-1]}),
        "with the word under another name": started(sleeps, SOMETHING=family.word),
        "with the word in its command": started([*sleeps, f"{name}={family.word}"]),
    }
    try:
        child = f"{held.line}; {SLEEPS}"
        in_its_own_session = f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {child!r}], start_new_session=True); {child}"
        program = family.start([sys.executable, "-c", in_its_own_session], env=dict(os.environ))
        assert [others._listener.accept()[0] for _ in strangers]
        both = [held._listener.accept()[0] for _ in range(2)]
        assert family.running() == 2
        family.end(program)
        assert [_has_ended(one) for one in both] == [True, True]
        assert family.running() == 0
        assert {what: one.poll() for what, one in strangers.items()} == dict.fromkeys(strangers)
    finally:
        for one in strangers.values():
            one.kill()
            one.wait(10)


@pytest.mark.skipif(sys.platform == "win32", reason="a job ends what was started in it, and what starts it isn't")
def test_it_outlives_its_own_word(tmp_path):
    word = random_kills.a_word()
    code = f"import runpy, sys; it = runpy.run_path({str(SCRIPT)!r}); family = it['Family']({word!r}); family.end_all(); print('still here', family.running())"
    done = subprocess.run([sys.executable, "-c", code], env={**os.environ, random_kills.MARK: word}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    assert done.stdout.strip() == "still here 0", done.stderr


def test_the_program_alone_leaves_what_it_started(family):
    held = Lifelines()
    child = f"{held.line}; {SLEEPS}"
    program = family.start([sys.executable, "-c", f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)"], env=dict(os.environ))
    connection = held._listener.accept()[0]
    with connection:
        family.end(program, alone=True)
        assert program.poll() is not None
        assert family.running() == 1


def test_an_answer_is_cut_at_a_megabyte_and_a_program_that_hangs_is_ended(family):
    loud = family.start([sys.executable, "-c", "import sys; sys.stdout.write('a' * 3_000_000)"], env=dict(os.environ))
    loud.communicated.wait(30)
    assert loud.wait(30) == 0 and len(loud.said()) == 1_000_000
    hangs = family.start([sys.executable, "-c", SLEEPS], env=dict(os.environ))
    assert family.wait(hangs, limit=0.2) is False
    assert hangs.poll() is not None and family.running() == 0


# --- where it works ---------------------------------------------------------------------------------------


def test_its_world_lies_in_its_own_folder_and_its_programs_are_told_of_nothing_else(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "real"))
    monkeypatch.setenv("T3CODE_THREAD_ID", "real")
    world = random_kills.World(tmp_path / "kills")
    env = world.env("here")
    assert not {"CLAUDE_CONFIG_DIR", "T3CODE_THREAD_ID", "ERUDITION_VAULT_PATH"} & set(env)
    for name in ("HOME", "TMPDIR") if sys.platform != "win32" else ("USERPROFILE", "TEMP", "LOCALAPPDATA"):
        assert Path(env[name]).is_relative_to(world.root)
    random_kills.refuse_what_leads_out(world)


@pytest.mark.parametrize("name", ["home", "vault", "other", "remote.git", "tmp"])
def test_it_refuses_a_world_that_leads_out_of_its_folder(tmp_path, name):
    (tmp_path / "real").mkdir()
    (tmp_path / "kills").mkdir()
    try:
        (tmp_path / "kills" / name).symlink_to(tmp_path / "real", target_is_directory=True)
    except OSError:
        pytest.skip("this Windows makes no links without a right")
    with pytest.raises(SystemExit, match="leads out of"):
        random_kills.refuse_what_leads_out(random_kills.World(tmp_path / "kills"))


def test_it_refuses_a_folder_that_holds_something(tmp_path):
    (tmp_path / "my-notes").mkdir()
    (tmp_path / "my-notes" / "one.md").write_text("mine", encoding="utf-8")
    with pytest.raises(SystemExit, match="isn't empty"):
        random_kills.World(tmp_path / "my-notes").make()
    assert (tmp_path / "my-notes" / "one.md").read_text(encoding="utf-8") == "mine"


def test_it_takes_nothing_from_the_package():
    text = SCRIPT.read_text(encoding="utf-8")
    imports = {alias.name.split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Import) for alias in node.names}
    imports |= {(node.module or "").split(".")[0] for node in ast.walk(ast.parse(text)) if isinstance(node, ast.ImportFrom)}
    assert imports <= sys.stdlib_module_names
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), "--help"], cwd=Path(sys.executable).anchor, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0 and "--seed" in done.stdout


# --- what an answer is ------------------------------------------------------------------------------------


def answer(text: str, is_error: bool = False) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": "call", "result": {"content": [{"type": "text", "text": text}], "isError": is_error}})


@pytest.mark.parametrize("said, is_done", [
    ("Written: Memory/feedback_one.md; indexed in Memory/MEMORY.md", True),
    ("Written: Memory/feedback_one.md; not indexed: Memory/MEMORY.md is locked by another Erudition writer. Try again.", False),
    ("Written: Memory/feedback_one.md (it was there already)", True),
    ("Written: Memory/feedback_one.md (it was there already); not indexed: Memory/MEMORY.md is locked. Try again.", False),
    ("Note already exists: Memory/feedback_one.md", True),
    ("Nothing written: Memory/feedback_one.md is locked by another Erudition writer. Try again.", False),
], ids=["new", "not indexed", "again", "again and not indexed", "again, in 0.30.1", "refused"])
def test_a_memory_is_answered_once_it_is_indexed_too(said, is_done):
    """The words of 0.30.1, and those that D19 gives a second saving."""
    assert (random_kills.re.search(random_kills.SAVED, said) is not None) == is_done


@pytest.mark.parametrize("line, is_done, is_refused", [
    (answer("Logged to Daily/2027-01/2027-01-02.md: - [[Boat]] ..."), True, False),
    (answer("Another writer holds the vault"), False, True),
    (answer("Logged to nothing", is_error=True), False, True),
    (None, False, False),
], ids=["done", "refused", "an error", "no answer before the kill"])
def test_only_an_answer_that_says_done_counts_as_one(line, is_done, is_refused):
    play = random_kills.Play(calls(1, 1)[0], tool="append_log_line", good="^Logged to ")
    judged = random_kills.judged(play, line, None)
    assert (judged.is_done, judged.is_refused) == (is_done, is_refused)


def test_the_last_change_counts_from_the_call_and_not_from_the_servers_start(tmp_path):
    """A program that waits a second before it takes calls stands in for the server."""
    server = tmp_path / "slow.py"
    server.write_text("import json, sys, time, pathlib\ntime.sleep(1)\nfor line in sys.stdin:\n    asked = json.loads(line)\n    if asked.get('method') == 'tools/call': pathlib.Path(sys.argv[1]).touch()\n"
                      "    if 'id' in asked: print(json.dumps({'id': asked['id'], 'result': {'content': [{'text': 'Written: it'}], 'isError': False}}, separators=(',', ':')), flush=True)\n", encoding="utf-8")
    world = random_kills.World(tmp_path / "kills")
    for folder in (world.vaults["here"], world.homes["here"], world.remote):
        folder.mkdir(parents=True)
    run = random_kills.Run(world, [sys.executable, str(server), str(world.vaults["here"] / "note.md")], seed=1, kills=1, every=1, first_times=1, same_day=False)
    try:
        outcome = run.make(random_kills.Play(calls(1, 1)[0], tool="write_note", good="^Written: "))
    finally:
        run.family.end_all()
        run.log.close()
    assert outcome.is_done
    # platform: Linux dates a file by its clock's last tick, so up to 10 ms before now.
    assert -0.05 < run.last_change() - outcome.called_at < 0.9


def test_a_lock_of_the_programs_own_is_named_once_nothing_can_hold_it_any_more(clone):
    (clone.folder / ".erudition").mkdir()
    (clone.folder / ".erudition" / "sync.lock").write_text("4711 here", encoding="utf-8")
    assert seen(clone) == [], "between two kills it may lie there: the next one that needs it takes it over"
    (fault,) = random_kills.own_locks(clone.folder)
    assert fault.point == "lock" and ".erudition/sync.lock" in fault.says


@pytest.mark.parametrize("refusal", ["Nothing written. Try again.", "TimeoutError: Log lock /my-vault/.erudition/log.lock held for over 10s"])
def test_a_refusal_is_a_fault_only_when_it_holds_once_nothing_runs_any_more(tmp_path, refusal):
    """A stand-in for the server refuses its first two calls, as Erudition does while a lock is young."""
    server, count = tmp_path / "busy.py", tmp_path / "count"
    server.write_text("import json, sys, pathlib\ncount = pathlib.Path(sys.argv[1])\nfor line in sys.stdin:\n    asked = json.loads(line)\n    text = ''\n    if asked.get('method') == 'tools/call':\n"
                      "        n = int(count.read_text() or 0) + 1; count.write_text(str(n)); text = 'Written: it' if n > int(sys.argv[2]) else sys.argv[3]\n"
                      "    if 'id' in asked: print(json.dumps({'id': asked['id'], 'result': {'content': [{'text': text}], 'isError': False}}, separators=(',', ':')), flush=True)\n", encoding="utf-8")
    world = random_kills.World(tmp_path / "kills")
    world.vaults["here"].mkdir(parents=True)
    for refuses, faults in ((2, 0), (10**6, 1)):
        count.write_text("", encoding="utf-8")
        run = random_kills.Run(world, [sys.executable, str(server), str(count), str(refuses), refusal], seed=1, kills=1, every=1, first_times=1, same_day=False)
        run.patience, run.told = 1.5, lambda found, number, run=run: run.faults.extend(found)
        done = []
        play = random_kills.Play(calls(1, 1)[0], tool="write_note", good="^Written: ", done=lambda done=done: done.append(1))
        try:
            run.after(play, run.make(play), None, None)
        finally:
            run.family.end_all()
            run.log.close()
        assert ([fault.point for fault in run.faults], len(done)) == (["refused"] * faults, 1 - faults)


def test_a_look_waits_for_a_writers_lock_without_a_name_and_for_no_other(tmp_path):
    """The program frees such a lock once it is 30 seconds old, and says so to whoever comes before."""
    world = random_kills.World(tmp_path / "kills")
    own = world.vaults["here"] / ".erudition"
    own.mkdir(parents=True)
    run = random_kills.Run(world, ["none"], seed=1, kills=1, every=1, first_times=1, same_day=False)
    run.log.close()
    (own / "sync.lock").write_text("4711 here", encoding="utf-8")
    (own / "digest.lock").touch()
    run.let_nameless_locks_age()
    assert not run.looked_at
    (own / "log.lock").touch()
    os.utime(own / "log.lock", (time.time() - random_kills.NAMELESS + 0.3,) * 2)
    run.let_nameless_locks_age()
    assert time.time() - (own / "log.lock").stat().st_mtime >= random_kills.NAMELESS
    assert dict(run.looked_at) == {"waits for a writer's lock without a name": 1}


def test_a_digest_that_finds_its_draft_there_already_has_answered(tmp_path):
    """One in the background was quicker."""
    world = random_kills.World(tmp_path / "kills")
    world.root.mkdir()
    run = random_kills.Run(world, ["none"], seed=1, kills=1, every=1, first_times=1, same_day=False)
    run.log.close()
    play = run.play_of(random_kills.Call(1, "digest", ("zqkaaaaaaa", "zqkbbbbbbb"), 1, 0, 1, False, ""))
    for said, is_done in (("1 pending, 0 updated, 0 skipped", True), ("0 pending, 0 updated, 1 skipped (1 unchanged), 0 refused", True), ("digest: already running", False)):
        assert random_kills.judged(play, said, 0).is_done == is_done, said


# --- the run, with a stand-in for Erudition ---------------------------------------------------------------

STAND_IN = r'''"""Does what Erudition promises to the few calls of a run, in its words, and breaks one promise when it is told to. It
writes each file at once, and starts nothing that goes on."""
import hashlib, json, os, pathlib, re, subprocess, sys, time

broken, *args = sys.argv[1:]
home, host = pathlib.Path(os.environ["HOME"]), os.environ["ERUDITION_HOST"]
acme = ", acme" if "CLAUDE_CONFIG_DIR" in os.environ else ""
known, decided = home / "its-vault", home / "decided"


def read(path):
    return path.read_text("utf-8") if path.exists() else ""


vault = pathlib.Path(read(known))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    (home / "half").write_text(text, "utf-8", newline="\n")
    os.replace(home / "half", path)


def day():
    zone = 8 * 3600 if os.environ["TZ"] == "PHT-8" else 0
    return vault / time.strftime("Daily/%Y-%m/%Y-%m-%d.md", time.gmtime(time.time() + zone))


def put(line, under):
    lines = (read(day()) or read(vault / "Templates/Daily.md")).rstrip("\n").split("\n")
    if under not in lines:
        lines += ["", under]
    at = lines.index(under) + 1
    while at < len(lines) and lines[at].startswith("- "):
        at += 1
    write(day(), "\n".join([*lines[:at], line, *lines[at:]]) + "\n")


def digest(session, transcript):
    said = read(pathlib.Path(transcript))
    word, number = re.findall("zq[a-z]{8}", said)[-1], hashlib.sha256(session.encode()).hexdigest()[:12]
    project = pathlib.PurePath(json.loads(said.split("\n")[0])["cwd"]).name.capitalize()
    line = f"- [[{project}]] Fixed the oven {word} \u2192 {word} works (auto:session@{host}) ^{number}"
    old = re.search(rf"^.* \^{number}$", read(day()).partition("## Log (pending)")[2], re.M)
    if old:
        if broken != "keeps the old text":
            write(day(), read(day()).replace(old[0], line))
        return "0 pending, 1 updated"
    if number in read(decided):
        return "0 pending, 0 updated, 1 skipped"
    if broken != "answers without a draft":
        put(line, "## Log (pending)")
    return "1 pending, 0 updated"


def git(*asked):
    return subprocess.run(["git", "-c", "maintenance.auto=false", "-c", "gc.auto=0", "-C", str(vault), *asked], stdin=subprocess.DEVNULL, capture_output=True, text=True)


def stop():
    if broken == "puts right later" and read(home / "pin"):
        write(vault / "System/pins.toml", read(home / "pin"))
    git("add", "-A")
    has_new = git("commit", "-q", "-m", "its own").returncode == 0
    if broken != "never pulls" or host == "other":
        git("pull", "-q", "--no-rebase", "--no-edit")
    if host == "other" and broken == "loses a line elsewhere":
        write(day(), re.sub("(?m)^.*zqkmaybeaa.*\n", "", read(day())))
        git("commit", "-q", "-a", "-m", "lost")
    if host == "other" and broken == "drafts elsewhere":
        write(day(), read(day()).replace("## Log (pending)\n", "## Log (pending)\n- [[Library]] Fixed the oven zqkmaybeaa \u2192 zqkmaybeaa works (auto:session@other) ^aaaaaaaabbbb\n"))
        git("commit", "-q", "-a", "-m", "drafted")
    if host == "other" or broken != "never pushes" and (has_new or broken != "never pushes an older commit"):
        git("push", "-q")


def tool(name, asked):
    if name == "append_log_line":
        if broken != "forgets Log lines":
            put(f"- [[{asked['project']}]] {asked['what']} \u2192 {asked['outcome']} (manual{acme})", "## Log")
        if broken == "puts right later":
            logged, _, waiting = read(day()).partition("## Log (pending)")
            for line in waiting.split("\n"):
                if line and line in logged:
                    write(day(), logged + "## Log (pending)" + waiting.replace(line + "\n", ""))
        return "Logged to the day"
    if name == "write_note":
        write(vault / asked["path"], asked["content"])
    if name == "append_to_note":
        write(vault / asked["path"], read(vault / asked["path"]) + "\n" + asked["content"])
    if name == "str_replace_in_note":
        write(vault / asked["path"], read(vault / asked["path"]).replace(asked["old_string"], asked["new_string"]))
    if name == "save_memory":
        file, index = f"feedback_{asked['name']}.md", vault / "Memory/MEMORY.md"
        was_there = (vault / "Memory" / file).exists()
        if broken == "indexes only what was there" and not was_there:
            write(home / "asked", read(home / "asked") + "1")
            if read(home / "asked") == "1":
                return "Nothing written. Try again."
        write(vault / "Memory" / file, f"---\nname: {asked['name']}\ndescription: {asked['description']}\n---\n\n{asked['content']}\n")
        line = f"- [{asked['name']}]({file}): {asked['description']}\n"
        if line not in read(index) and (was_there or broken != "indexes only what was there"):
            write(index, read(index) + line)
        return "Written: it (it was there already)" if was_there else "Written: it; indexed in the index"
    if name == "resolve_pending":
        edits = asked.get("edits", {})
        (number,) = [*edits, *asked.get("approve", []), *asked.get("discard", [])]
        line = re.search(rf"^(- \[\[.*?\]\] )(.*)( \(auto:.*\) \^{number})$", read(day()), re.M)
        if not line:
            return "No such draft"
        write(decided, read(decided) + number + "\n")
        write(day(), read(day()).replace(line[0] + "\n", ""))
        if "discard" in asked:
            return "Discarded 1: it"
        put(line[1] + edits.get(number, line[2]) + line[3], "## Log")
        return "Approved 1: it"
    return "Written: it"


match args:
    case []:
        for line in sys.stdin:
            asked = json.loads(line)
            text = tool(asked["params"]["name"], asked["params"]["arguments"]) if asked["method"] == "tools/call" else ""
            if "id" in asked:
                print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], "result": {"content": [{"type": "text", "text": text}], "isError": False}}, separators=(",", ":")), flush=True)
    case ["bootstrap", "--yes", "--vault", place]:
        write(known, place)
        if broken == "changes a note at its beginning":
            write(pathlib.Path(place, "Memory/MEMORY.md"), "# Memories\n")
    case ["doctor", *_]:
        finds = broken == "breaks what doctor looks at" and "happened" in read(day())
        print(json.dumps({"checks": [{"id": "reach", "status": "fail", "subject": None, "detail": "not reached"}] * finds}))
    case ["hook", "stop" | "repo-stop", *_]:
        if broken == "hangs":
            time.sleep(60)
        stop()
    case ["hook", "session-end", *_]:
        asked = json.load(sys.stdin)
        if broken != "drafts nothing at a session's end":
            digest(asked["session_id"], asked["transcript_path"])
    case ["digest", "--session", session, "--transcript", transcript]:
        print(digest(session, transcript))
    case ["digest", "--backfill"]:
        if broken == "its last digest harms a note":
            write(vault / "Notes/00/note-0000.md", "harmed\n")
        if broken == "its last digest leaves its lock":
            write(vault / ".erudition/digest.lock", "4711 here")
    case ["pin", version]:
        if broken != "forgets the pin":
            write(vault / "System/pins.toml", f'[erudition]\nversion = "{version}"\n')
            write(home / "pin", read(vault / "System/pins.toml"))
        print("is pinned")
'''


@pytest.fixture
def run_of(tmp_path, monkeypatch) -> Iterator:
    """A run in a small vault. What Erudition itself answers and writes is shown by the real runs alone."""
    for name, number in (("NOTES", 60), ("DAILIES", 3), ("MEMORIES", 4), ("WORKED_ON", 10), ("ROWS", 3)):
        monkeypatch.setattr(random_kills, name, number)
    (tmp_path / "stand_in.py").write_text(STAND_IN, encoding="utf-8")
    runs: list = []

    def make(broken: str = "", ready: bool = True):
        world = random_kills.World(tmp_path / f"kills-{len(runs)}")
        world.make()
        run = random_kills.Run(world, [sys.executable, str(tmp_path / "stand_in.py"), broken], seed=1, kills=0, every=25, first_times=1, same_day=False)
        runs.append(run)
        if ready:
            run.set_up()
        return run
    yield make
    for run in runs:
        run.family.end_all()
        run.log.close()


def call(kind: str, word: str, target: int | None = None, number: int = 1):
    return random_kills.Call(number, kind, (word, "zqkotherrr"), target, 0, 1, False, "")


def played(run, *args, **more) -> None:
    """To its end, as the first calls are."""
    play = run.play_of(call(*args, **more))
    run.after(play, run.make(play), None, None)


def told(run) -> list[tuple[str, str]]:
    return [(fault.clone, fault.point) for fault in run.faults]


def in_the_day(run, old: str, new: str) -> None:
    day = run.vault / run.listed.daily
    text = day.read_text(encoding="utf-8")
    assert old in text
    day.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def drafted(word: str) -> str:
    return f"Fixed the oven {word} → {word} works"


def test_a_run_without_a_fault_ends_with_0(run_of, capsys):
    run = run_of(ready=False)
    assert run.go() == 0, capsys.readouterr().out
    assert capsys.readouterr().out.rstrip().endswith("no fault")
    assert set(run.times.ends) == set(random_kills.KINDS), "each kind ran to its end"


@pytest.mark.parametrize("broken, kinds, point", [
    ("forgets Log lines", ["log line"], "lost"),
    ("keeps the old text", ["digest", "draft approved"], "in part"),
    ("answers without a draft", ["digest", "draft approved"], "lost"),
    ("drafts nothing at a session's end", ["session's end"], "lost"),
    ("forgets the pin", ["pin"], "pin"),
    ("never pushes", [], "git"),
    ("never pulls", ["log line"], "lost"),
    ("hangs", ["Stop"], "hung"),
    ("changes a note at its beginning", [], "untouched"),
    ("its last digest harms a note", [], "untouched"),
    ("its last digest leaves its lock", [], "lock"),
    ("breaks what doctor looks at", ["log line"], "doctor"),
])
def test_a_run_of_a_broken_program_ends_with_1_and_names_the_fault(run_of, capsys, monkeypatch, broken, kinds, point):
    if broken == "hangs":
        monkeypatch.setattr(random_kills, "LIMIT", 2.0)
    first_calls = random_kills.first_calls
    monkeypatch.setattr(random_kills, "first_calls", lambda *args: (call for call in first_calls(*args) if call.kind in kinds))
    run = run_of(broken, ready=False)
    assert run.go() == 1
    assert point in {fault.point for fault in run.faults}, run.faults
    last = capsys.readouterr().out.rstrip().split("\n")[-1]
    assert "--seed 1 " in last and " --first 1 " in last and " --every 25" in last, "how to play it again"


@pytest.mark.parametrize("then", ["draft approved", "draft edited", "draft discarded", "digest", "session's end"])
@pytest.mark.parametrize("is_gone, point", [(True, "lost"), (False, "in part")], ids=["gone", "older"])
def test_what_was_answered_about_a_draft_is_held_against_the_note_before_anything_builds_on_it(run_of, then, is_gone, point):
    run = run_of()
    played(run, "digest", "zqkbeforea", 1)
    played(run, "digest", "zqkfirstaa", 1, number=2)
    line = next(line for line in (run.vault / run.listed.daily).read_text(encoding="utf-8").split("\n") if "zqkfirstaa" in line)
    in_the_day(run, line + "\n", "" if is_gone else line.replace("zqkfirstaa", "zqkbeforea") + "\n")
    play = run.play_of(call(then, "zqksecondb", 1, number=3))
    assert told(run) == [("vault", point)]
    if is_gone and then in random_kills.DECISIONS:
        assert play is None, "what is gone isn't drafted again for it"


@pytest.mark.parametrize("broken, points", [("", []), ("answers without a draft", [("vault", "lost")])])
def test_a_draft_that_nobody_answered_for_is_digested_again_and_then_held_to_its_answer(run_of, broken, points):
    run = run_of(broken)
    run.play_of(call("digest", "zqkfirstaa", 1))  # and killed before it did anything
    assert (run.play_of(call("draft approved", "zqksecondb", 1, number=2)) is None) == bool(points)
    assert told(run) == points


def test_a_decision_that_was_cut_off_leaves_the_draft_with_its_text(run_of):
    run = run_of()
    played(run, "digest", "zqkbeforea", 1)
    played(run, "digest", "zqkfirstaa", 1, number=2)
    for kind in ("draft approved", "draft edited", "draft discarded"):
        run.play_of(call(kind, "zqksecondb", 1, number=3)).killed()
        assert (run.drafts[1].state, run.drafts[1].text) == ("waiting", drafted("zqkfirstaa")), kind
    play = run.play_of(call("draft discarded", "zqksecondb", 1, number=4))
    run.make(play)
    play.killed()
    assert run.drafts[1].state == "discarded", "it took effect before its answer"


def test_a_renewal_that_was_cut_off_leaves_the_old_text_or_the_new_one_and_what_was_seen_stays(run_of):
    run = run_of()
    played(run, "digest", "zqkfirstaa", 1)
    run.play_of(call("digest", "zqksecondb", 1, number=2))
    run.look(25)
    assert told(run) == [], "the old one"
    in_the_day(run, drafted("zqkfirstaa"), drafted("zqksecondb"))
    run.look(75)
    assert told(run) == [], "the new one"
    in_the_day(run, drafted("zqksecondb"), drafted("zqkfirstaa"))
    run.look(125)
    assert told(run) == [("vault", "in part")], "back to the old one, and told once"


def test_a_session_that_goes_on_at_once_is_later_by_its_transcript(run_of):
    """Or a digest takes it for one that it knows already. Claude Code writes milliseconds."""
    run = run_of(ready=False)
    for number, word in enumerate(("zqkfirstaa", "zqksecondb", "zqkthirdcc"), 1):
        run._goes_on(call("digest", word, 1, number=number))
        time.sleep(0.002)
    (transcript,) = (run.home / ".claude" / "projects").rglob("*.jsonl")
    times = [json.loads(line)["timestamp"] for line in transcript.read_text(encoding="utf-8").splitlines()]
    assert len(set(times)) == 3 and times == sorted(times)


def test_a_pin_that_was_answered_is_held_against_the_file_before_the_next_one(run_of):
    run = run_of()
    played(run, "pin", "zqkfirstaa", 3)
    random_kills.write(run.vault / random_kills.PINS, f'[erudition]\nversion = "{random_kills.VERSIONS[1]}"\n')
    played(run, "pin", "zqksecondb", 4, number=2)
    assert told(run) == [("vault", "pin")]


def test_an_interrupted_memory_is_saved_again_before_a_look_judges_it(run_of):
    run = run_of()
    play = run.play_of(call("memory", "zqkfirstaa"))
    asked = play.arguments
    random_kills.write(run.vault / "Memory/feedback_zqkfirstaa.md", f"---\nname: {asked['name']}\ndescription: {asked['description']}\n---\n\n{asked['content']}\n")
    play.killed()
    run.look(25)
    assert told(run) == []
    assert next(thing for thing in run.listed.things if thing.word == "zqkfirstaa").need == "once"


def test_a_memory_that_was_answered_after_a_refusal_isnt_saved_again(run_of):
    """Or the look would put right what was answered and isn't there."""
    run = run_of("indexes only what was there")
    run.patience = 5
    played(run, "memory", "zqkfirstaa")
    run.look(25)
    assert told(run) == [("vault", "in part")]


@pytest.mark.parametrize("has_another_fault", [False, True])
@pytest.mark.parametrize("what", ["draft", "pin"])
def test_what_was_wrong_before_a_look_and_right_after_it_is_written_down_by_its_name(run_of, what, has_another_fault):
    run = run_of("puts right later")
    if what == "draft":
        played(run, "digest", "zqkfirstaa", 1)
        played(run, "draft approved", "zqksecondb", 1, number=2)
        line = next(line for line in (run.vault / run.listed.daily).read_text(encoding="utf-8").split("\n") if "zqkfirstaa" in line)
        in_the_day(run, "## Log (pending)\n", f"## Log (pending)\n{line}\n")
        then = call("digest", "zqkthirdcc", 1, number=50)
    else:
        played(run, "pin", "zqkfirstaa", 3)
        random_kills.write(run.vault / random_kills.PINS, f'[erudition]\nversion = "{random_kills.VERSIONS[1]}"\n')
        then = call("pin", "zqksecondb", 4, number=50)
    if has_another_fault:
        random_kills.write(run.vault / "Notes/00/note-0000.md", "changed\n")
    run.play_of(then)
    assert told(run) == [("vault", "untouched")] * has_another_fault, "what is right after a Stop is no fault"
    (gone,) = [said["right_after_a_look"] for line in (run.world.root / "plays.jsonl").read_text(encoding="utf-8").splitlines() if "right_after_a_look" in (said := json.loads(line))]
    assert len(gone) == 1 and ("zqkfirstaa" if what == "draft" else random_kills.PINS) in gone[0]
    assert run.looked_at["things that were wrong before a look and right after it"] == 1


@pytest.mark.parametrize("broken, points", [("", []), ("never pushes an older commit", [("vault", "git")])])
def test_every_other_look_leaves_the_stop_only_a_push_to_do(run_of, broken, points):
    run = run_of(broken)
    played(run, "log line", "zqkfirstaa")
    run.look(25)
    assert told(run) == points
    assert run.looked_at["commits that only waited for their push"] == 1


def test_a_look_ends_nothing_of_gits_that_is_open_and_saves_no_file_that_nobody_knows(run_of):
    run = run_of()
    played(run, "log line", "zqkfirstaa")
    head = run.vault / ".git" / "refs" / "heads" / "main"
    before = head.read_text(encoding="utf-8")
    for name, text in (("MERGE_HEAD", before), ("index.lock", "")):
        random_kills.write(run.vault / ".git" / name, text)
        run.leave_a_push()
        assert head.read_text(encoding="utf-8") == before, name
        (run.vault / ".git" / name).unlink()
    random_kills.write(run.vault / "Notes" / "half.md.tmp", "half")
    random_kills.write(run.vault / "Notes" / "staged.md.tmp", "by a Stop that was killed before its commit")
    random_kills.git(run.vault, "add", "Notes/staged.md.tmp")
    run.leave_a_push()
    assert head.read_text(encoding="utf-8") != before
    assert random_kills.git(run.vault, "status", "--porcelain").split() == ["A", "Notes/staged.md.tmp", "??", "Notes/half.md.tmp"]


def test_every_other_look_renews_a_draft_that_waits(run_of):
    for broken, points in (("", []), ("keeps the old text", [("vault", "in part")])):
        run = run_of(broken)
        played(run, "digest", "zqkfirstaa", 1)
        run.look(50)
        assert told(run) == points
        assert len(run.drafts[1].texts) == 2


def test_what_a_look_has_seen_has_to_stay_and_what_it_hasnt_cant_come(run_of):
    run = run_of()
    played(run, "log line", "zqkanswera")
    for word in ("zqkthereaa", "zqkabsenta"):
        run.play_of(call("log line", word))
    lines = {thing.word: thing.parts[0][1] for thing in run.listed.things if thing.what == "log line"}
    in_the_day(run, "## Log\n", f"## Log\n{lines['zqkthereaa']}\n")
    run.look(25)
    assert told(run) == []
    in_the_day(run, lines["zqkthereaa"], lines["zqkabsenta"])
    run.look(75)
    assert sorted(told(run)) == [("vault", "came back"), ("vault", "lost")]


def test_what_came_from_the_other_machine_has_to_come_by_the_end_and_then_to_stay(run_of):
    for broken, number in (("", 50), ("never pulls", 25)):
        run = run_of(broken)
        run.other.writes(call("Stop", "zqkfirstaa", number=7), "zqkelsewhe")
        run.other.push()
        if broken:
            run.look(number)
            assert told(run) == [], "this look pulls nothing by itself"
            run.last_words(number)
        else:
            run.look(number)
            assert told(run) == []
            path, text = next(thing for thing in run.listed.things if thing.word == "zqkelsewhe").parts[0]
            random_kills.write(run.vault / path, (run.vault / path).read_text(encoding="utf-8").replace(text + "\n", ""))
            run.look(75)
        assert (7, "lost", "vault") in [(fault.play, fault.point, fault.clone) for fault in run.faults]


@pytest.mark.parametrize("broken, kind, point", [("loses a line elsewhere", "log line", "lost"), ("drafts elsewhere", "digest", "apart")])
def test_two_clones_cant_disagree_about_what_nobody_answered_for(run_of, broken, kind, point):
    run = run_of(broken)
    played(run, "digest", "zqkfirstaa", 1)
    play = run.play_of(call(kind, "zqkmaybeaa", 2, number=2))
    if kind == "log line":
        run.make(play)
    run.look(25)
    assert told(run) == [("other", point)]


def test_a_look_at_a_clone_that_hasnt_heard_of_the_newest_commit_goes_on(run_of):
    run = run_of()
    run.other.writes(call("Stop", "zqkfirstaa"), "zqkelsewhe")
    run.other.push()
    assert run.eyes("here", False) == []


def test_a_clone_that_git_cant_read_is_told(run_of):
    run = run_of()
    (run.vault / ".git" / "HEAD").write_text("nothing", encoding="utf-8")
    assert [fault.point for fault in run.eyes("here", True)] == ["git"]


def test_a_script_that_falls_over_still_reports_and_ends_with_1(run_of, capsys, monkeypatch):
    run = run_of(ready=False)
    monkeypatch.setattr(run, "set_up", lambda: {}["a mistake of the script's"])
    assert run.go() == 1
    said = capsys.readouterr().out.rstrip().split("\n")
    assert "a mistake of the script's" in said[-2] and said[-1].startswith("1 faults")


def test_an_answer_that_was_given_before_the_kill_counts_though_nobody_had_read_it(run_of, monkeypatch):
    run = run_of()
    play, reads = run.play_of(call("log line", "zqkfirstaa")), random_kills.Program.line_with
    monkeypatch.setattr(random_kills.Program, "line_with", lambda self, text, until: None if '"call"' in text and self.poll() is None else reads(self, text, until))
    assert run.make(play, kill_after=2.0).is_done


def test_the_longest_refusal_is_printed(run_of, capsys):
    run = run_of(ready=False)
    run.longest_refusal = 12.34
    run.report(0)
    assert "12.3 seconds" in capsys.readouterr().out


@pytest.mark.parametrize("place", [".claude/kills", ".config/kills", ".local/share/kills", "repo/kills", "notes/kills"])
def test_it_refuses_a_real_place_before_it_makes_anything(tmp_path, monkeypatch, place):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    (tmp_path / "notes" / ".obsidian").mkdir(parents=True)
    world = random_kills.World(tmp_path / place)
    with pytest.raises(SystemExit, match="lies in"):
        world.make()
    assert not world.root.exists()
