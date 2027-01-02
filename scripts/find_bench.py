"""How many of 60 questions with known answers does a search find?

    python scripts/find_bench.py play find_bench.search_notes               # the 20 that tune
    python scripts/find_bench.py play find_bench.search_notes --open "why"  # and the 40 that judge
    python scripts/find_bench.py play my_trial.search --each                # and question by question, by number alone
    python scripts/find_bench.py cuts erudition.passages.cut                # answers that a cutter cuts in two
    python scripts/find_bench.py check | prove | draw --seed N | vault FOLDER | leaks BASE

What is searched is a vault made of this repo's markdown texts at commit e5808d4c, without `specs/v27/`, which talks
about these searches, and of a note interface, which makes `04-Archive/` the archive. `play` builds it in a temp folder,
searches with a home folder and settings of its own, and deletes both. `vault` leaves one in FOLDER.

The questions lie outside every repo, in the folder that ERUDITION_FIND_BENCH names, else a search would find them:

- `questions.json`: a list of `{"id", "question", "file", "answer"}`, the answer copied letter for letter.
- `queries-1.json`, `-2`, `-3`: what three writers would type, each `{id: query}`.
- `second-reader.json`: the words that a second reader found, `{id: words}`. Only `check` reads it.
- `sets.json`: which 20 tune and which 40 judge, drawn by `draw`.
- `openings.md`: each opening of the 40, with its time and reason; `play --open` writes it.

A question is found when, for at least two of its three queries, the words that answer it stand in the first five results and
there within the first 6,000 characters. Only the results' texts count towards these, one after the other; of the one that
crosses the limit, what lies before it. Spaces are put aside, and each result is looked at by itself, so words split over two
aren't found. Every search is held to this, today's too: without the limit one wins by giving whole notes.

"Found at any length" is the same without the limit. Whether a search by meaning is worth building is read from "found"; a
new search by words is compared with what today's finds at any length. The right note is a result from any file that holds
the words.

To add a search, write a Python function and name it with its module (`PYTHONPATH` says where else modules lie):

    def search(vault: Path, query: str) -> list[tuple[str, str]]

It gives its results in order, each with the note's path in the vault and the text it shows. One that gives passages gives
each as a result of its own: many in one would count as one, and find twice as much for it. One that also shows something
beside them, such as a count of further notes, returns an `Answer` with the characters of all it gave. It raises
`Unreadable` for a query that it can't read, which counts as not found. Its first call isn't timed with the others: there
it may load a model or make an index, below `vault / ".erudition"`. A trial keeps its function in its own folder; once
`search_notes` gives passages, `search_notes` here has to read that form, and the old one goes.

The output has numbers and ids, and no word of a question, so it may be passed on.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import functools
import importlib
import json
import os
import random
import re
import sqlite3
import statistics
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from erudition.git_utils import run_git

FOLDER = "ERUDITION_FIND_BENCH"
COMMIT = "e5808d4c"
LEFT_OUT = "specs/v27"
QUESTIONS, TUNE = 60, 20
QUERIES, ENOUGH, FIRST = 3, 2, 5
WITHIN = 6000
INTERFACE = {"System/machines.toml": '[notes]\ninterface = "System/note-interface.toml"\n',
             "System/note-interface.toml": '[folders]\narchive = "04-Archive"\n'}
LONGEST_ANSWER = 300
LONGER_WORD = 5
FILES, NO_WORD_SHARED, NEWEST = 45, 15, 3
_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")


class Stop(Exception):
    """What ends the script, with its exit code."""

    def __init__(self, text: str, code: int = 1) -> None:
        super().__init__(text)
        self.code = code


class Unreadable(Exception):
    """Raised by a search for a query that it can't read."""


class Result(NamedTuple):
    path: str
    text: str


class Answer(NamedTuple):
    """`characters`: of all that the search gave, not only of its results. `otherwise`: it searched for something else than
    was typed."""

    results: Iterable[tuple[str, str]]
    characters: int
    otherwise: bool = False


Search = Callable[[Path, str], "Answer | Iterable[tuple[str, str]]"]


class Question(NamedTuple):
    id: str
    question: str
    file: str
    answer: str


# --- the questions' folder and the vault ----------------------------------------------------------------------


def questions_folder() -> Path:
    named = os.environ.get(FOLDER, "")
    if not named or not Path(named).is_dir():
        raise Stop(f"{FOLDER} {'names no folder that is there' if named else 'is not set'}. Make a folder outside every repo, with "
                   "questions.json, queries-1.json, queries-2.json, queries-3.json and sets.json as this script's docstring has "
                   f"them, and set {FOLDER} to its path.", 2)
    return Path(named).resolve()


def _read(name: str) -> Any:
    try:
        return json.loads((questions_folder() / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Stop(f"{name} isn't in the folder that {FOLDER} names", 2) from None


def questions() -> list[Question]:
    return [Question(**each) for each in _read("questions.json")]


def queries() -> dict[str, list[str]]:
    written = [_read(f"queries-{number}.json") for number in range(1, QUERIES + 1)]
    return {each.id: [by_one[each.id] for by_one in written] for each in questions()}


def repo() -> Path:
    return Path(os.environ.get("FIND_BENCH_REPO") or Path(__file__).resolve().parent.parent)


def build(folder: Path) -> Path:
    """The vault, in a folder that is empty or not there yet."""
    if folder.exists() and any(folder.iterdir()):
        raise Stop(f"{folder} isn't empty")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=place()) as made:
        packed = Path(made) / "texts.tar"
        commit = os.environ.get("FIND_BENCH_COMMIT") or COMMIT
        as_committed = ("-c", "core.autocrlf=false", "-c", "core.eol=lf")
        done = run_git(repo(), *as_committed, "archive", "--format=tar", "-o", str(packed), commit, "--", "*.md", f":(exclude){LEFT_OUT}",
                       timeout=60)
        if done.returncode:
            raise Stop(f"git gave no texts of {commit}: {done.stderr.strip()}", 2)
        with tarfile.open(packed) as texts:
            texts.extractall(folder, filter="data")
    for name, text in INTERFACE.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def place() -> str | None:
    """Where the temp folders lie. macOS empties its own each night of files with old dates, which those of a commit
    have, but not the folder beside it."""
    if sys.platform != "darwin":
        return None
    return os.confstr(65538)  # platform: CS_DARWIN_USER_CACHE_DIR, which Python has no name for


@contextlib.contextmanager
def a_vault() -> Iterator[Path]:
    """The vault, in a process that knows no other: a home folder of its own, none of the person's settings, and a working
    folder that holds no `erudition.toml`."""
    before, here = dict(os.environ), os.getcwd()
    with tempfile.TemporaryDirectory(prefix="find-bench-", dir=place(), ignore_cleanup_errors=True) as made:
        vault, home = build(Path(made).resolve() / "my-vault"), Path(made).resolve() / "home"
        home.mkdir()
        for name in before:
            if name.startswith(("ERUDITION_", "CLAUDE_")):
                del os.environ[name]
        os.environ.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home), APPDATA=str(home),
                          ERUDITION_VAULT_PATH=str(vault))
        os.chdir(home)
        try:
            yield vault
        finally:
            os.chdir(here)
            os.environ.clear()
            os.environ.update(before)


def texts_of(vault: Path) -> dict[str, str]:
    return {path.relative_to(vault).as_posix(): path.read_bytes().decode("utf-8", "replace") for path in sorted(vault.rglob("*.md"))}


# --- today's search -------------------------------------------------------------------------------------------


def search_notes(vault: Path, query: str) -> Answer:
    """The MCP tool `search_notes` as it is today: each result is a note, with the lines it shows."""
    os.environ["ERUDITION_VAULT_PATH"] = str(vault)
    from erudition import server

    if server.VAULT_PATH != vault:
        importlib.reload(server)
    given = server.search_notes(query)
    found = given.split("\n\n")[1:] if given.startswith("Found ") else []
    return Answer([_note(block) for block in found if not block.startswith("(Took ")], len(given), not _reads(query))


def _note(block: str) -> Result:
    """Without the lines' numbers, which would stand between words that go over two lines."""
    path, *lines = block.split("\n")
    return Result(path, "\n".join(re.sub(r"^  L\d+: ", "", line) for line in lines))


@functools.cache
def _empty_index() -> sqlite3.Connection:
    made = sqlite3.connect(":memory:")
    made.execute("CREATE VIRTUAL TABLE notes_fts USING fts5(path UNINDEXED, content, tokenize='porter unicode61')")
    return made


def _reads(query: str) -> bool:
    """Whether FTS5 takes the query as typed. Today's search takes any other for a phrase, and doesn't say so."""
    try:
        _empty_index().execute("SELECT path FROM notes_fts WHERE notes_fts MATCH ?", (query,)).fetchall()
    except sqlite3.OperationalError:
        return False
    return True


# --- the score ------------------------------------------------------------------------------------------------


def squeezed(text: str) -> str:
    return "".join(text.split())


class Played(NamedTuple):
    """One query. `of_the_first`: the characters of the first five results' texts."""

    found: bool
    at_any_length: bool
    right_note: bool
    characters: int
    of_the_first: int
    seconds: float
    unread: bool
    otherwise: bool


class Score(NamedTuple):
    each: dict[str, list[Played]]

    def of(self, ids: Iterable[str]) -> Score:
        return Score({key: self.each[key] for key in ids})

    @property
    def single(self) -> list[Played]:
        return [one for three in self.each.values() for one in three]

    def holds(self, key: str, what: str) -> bool:
        return sum(getattr(one, what) for one in self.each[key]) >= ENOUGH

    def tally(self, what: str) -> str:
        return f"{sum(self.holds(key, what) for key in self.each)} of {len(self.each)}"


def asked_of(search: Search, vault: Path, query: str) -> Answer:
    """What the search gives, with its results taken: one may work only then."""
    given = search(vault, query)
    if isinstance(given, Answer):
        return given._replace(results=list(given.results))
    results = list(given)
    return Answer(results, sum(len(path) + len(text) for path, text in results))


def one_query(search: Search, vault: Path, query: str, answer: str, notes: set[str]) -> Played:
    began = time.perf_counter()
    try:
        given = asked_of(search, vault, query)
    except Unreadable:
        return Played(False, False, False, 0, 0, time.perf_counter() - began, True, False)
    seconds = time.perf_counter() - began
    first = list(given.results)[:FIRST]
    wanted, left, found = squeezed(answer), WITHIN, False
    for _, text in first:
        found = found or wanted in squeezed(text[:left])
        left = max(0, left - len(text))
    return Played(found, any(wanted in squeezed(text) for _, text in first), any(path in notes for path, _ in first),
                  given.characters, sum(len(text) for _, text in first), seconds, False, given.otherwise)


def play(search: Search, vault: Path, asked: Sequence[Question], typed: dict[str, list[str]]) -> Score:
    texts = {path: squeezed(text) for path, text in texts_of(vault).items()}
    each = {}
    for one in asked:
        notes = {path for path, text in texts.items() if squeezed(one.answer) in text}
        each[one.id] = [one_query(search, vault, query, one.answer, notes) for query in typed[one.id]]
    return Score(each)


EACH = {"found": "found", "at_any_length": "found at any length", "right_note": "right note"}


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines)


def score_table(name: str, scores: dict[str, Score], first: float) -> str:
    def line(title: str, number: Callable[[Score], str]) -> list[str]:
        return [title, *map(number, scores.values())]

    def milliseconds(pick: Callable[[list[float]], float]) -> Callable[[Score], str]:
        return lambda score: f"{pick([one.seconds for one in score.single]) * 1000:.1f} ms"

    rows = [
        line("found", lambda score: score.tally("found")),
        line("found at any length", lambda score: score.tally("at_any_length")),
        line("right note", lambda score: score.tally("right_note")),
        line("single queries that found", lambda score: f"{sum(one.found for one in score.single)} of {len(score.single)}"),
        line("queries it couldn't read", lambda score: str(sum(one.unread for one in score.single))),
        line("queries it searched otherwise than typed", lambda score: str(sum(one.otherwise for one in score.single))),
        line("characters in all", lambda score: f"{sum(one.characters for one in score.single):,}"),
        line("characters a search, median", lambda score: f"{statistics.median(one.characters for one in score.single):,.0f}"),
        line("characters of the first five, median", lambda score: f"{statistics.median(one.of_the_first for one in score.single):,.0f}"),
        line("time of a search, median", milliseconds(statistics.median)),
        line("time of a search, slowest", milliseconds(max)),
    ]
    return f"{table([name, *scores], rows)}\n\nThe first search of all, with what it loads and makes: {first:.1f} s"


# --- commands -------------------------------------------------------------------------------------------------


def named(dotted: str) -> Callable[..., Any]:
    module, _, function = dotted.rpartition(".")
    try:
        return getattr(importlib.import_module(module), function)
    except (ImportError, AttributeError, ValueError) as exc:
        raise Stop(f"no function {dotted}: {exc}", 2) from exc


def play_command(args: argparse.Namespace) -> int:
    folder, search, drawn, typed = questions_folder(), named(args.search), _read("sets.json"), queries()
    sets = {f"{len(drawn['tune'])} that tune": drawn["tune"]}
    if args.open:
        sets[f"{len(drawn['judge'])} that judge"] = drawn["judge"]
        with (folder / "openings.md").open("a", encoding="utf-8") as openings:
            openings.write(f"- {dt.datetime.now():%Y-%m-%d %H:%M} · {args.open} · {args.search}\n")
    ids = {key for each in sets.values() for key in each}
    asked = [one for one in questions() if one.id in ids]
    with a_vault() as vault:
        began = time.perf_counter()
        with contextlib.suppress(Unreadable):
            asked_of(search, vault, "first")
        first = time.perf_counter() - began
        score = play(search, vault, asked, typed)
    print(score_table(args.search, {title: score.of(each) for title, each in sets.items()}, first))
    if args.each:
        print()
        for key in score.each:
            print(f"{key:5}", next((said for what, said in EACH.items() if score.holds(key, what)), "-"))
    return 0


def prove_command(_: argparse.Namespace) -> int:
    """Five searches that know the answers, over all the questions: what the script makes of them is known beforehand."""
    asked, typed = questions(), queries()
    with a_vault() as vault:
        wanted = {query: [one for one in asked if query in typed[one.id]] for three in typed.values() for query in three}
        texts = texts_of(vault)

        def right(_: Path, query: str) -> list[tuple[str, str]]:
            return [(one.file, one.answer) for one in wanted[query]]

        def beside(_: Path, query: str) -> list[tuple[str, str]]:
            return [(one.file, next(line for line in texts[one.file].splitlines() if squeezed(one.answer) not in squeezed(line)))
                    for one in wanted[query]]

        searches: dict[str, Search] = {
            "the right passage": right,
            "nothing": lambda *_: [],
            "the right passage in sixth place": lambda *given: [("no-such-note.md", "")] * FIRST + right(*given),
            "the right note with other lines": beside,
            f"the answer after {WITHIN:,} other characters": lambda *given: [(path, "." * WITHIN + text) for path, text in right(*given)],
        }
        scores = {name: play(search, vault, asked, typed) for name, search in searches.items()}
    print(table(["a search that gives", "found", "at any length", "right note"],
                [[name, *map(score.tally, EACH)] for name, score in scores.items()]))
    return 0


def longer_words(text: str) -> set[str]:
    """Words of five letters and more by their first five, so that `release` and `releasing` are one."""
    return {word[:LONGER_WORD] for word in re.findall(r"[^\W\d_]{%d,}" % LONGER_WORD, text.casefold())}


def version_of(file: str) -> int:
    found = re.match(r"specs/v(\d+)/", file)
    return int(found[1]) if found else 0


def faults(one: Question, texts: dict[str, str]) -> Iterator[str]:
    if one.answer not in texts.get(one.file, "") or not one.answer.strip():
        yield "isn't in its file, letter for letter"
    if len(one.answer) > LONGEST_ANSWER:
        yield f"is over {LONGEST_ANSWER} characters"
    if not in_one_piece(one.answer):
        yield "goes over more than one paragraph or list item"


def in_one_piece(answer: str) -> bool:
    return not any(not line.strip() or _ITEM.match(line) for line in answer.splitlines()[1:])


def check_command(_: argparse.Namespace) -> int:
    asked = questions()
    with a_vault() as vault:
        texts = texts_of(vault)
    newest = sorted({version_of(file) for file in texts} - {0})[-NEWEST:]
    wrong = [f"{one.id}: {fault}" for one in asked for fault in faults(one, texts)]
    wrong += [f"{key}: an id twice" for key in sorted({one.id for one in asked}) if sum(one.id == key for one in asked) > 1]
    files, late = len({one.file for one in asked}), sum(version_of(one.file) in newest for one in asked)
    apart = sum(not longer_words(one.question) & longer_words(one.answer) for one in asked)
    there = sum(one.answer in texts.get(one.file, "") for one in asked)
    whole, longest = sum(in_one_piece(one.answer) for one in asked), max(len(one.answer) for one in asked)
    rows = [("questions", len(asked), QUESTIONS, len(asked) == QUESTIONS),
            ("answers that stand in their file", there, "all", there == len(asked)),
            ("answers from one paragraph or list item", whole, "all", whole == len(asked)),
            ("characters of the longest answer", longest, f"at most {LONGEST_ANSWER}", longest <= LONGEST_ANSWER),
            ("files", files, f"at least {FILES}", files >= FILES),
            ("from the newest three versions", late, "at most a third", late * 3 <= len(asked)),
            ("no longer word shared", apart, f"at least {NO_WORD_SHARED}", apart >= NO_WORD_SHARED)]
    if (questions_folder() / "second-reader.json").exists():
        read = _read("second-reader.json")
        other = [one.id for one in asked if not same_words(one.answer, read.get(one.id, ""))]
        wrong += [f"{key}: the second reader found other words" for key in other]
        rows.append(("same words found by the second reader", len(asked) - len(other), "all", not other))
    print(table(["", "counted", "wanted", ""], [[*row[:3], "pass" if row[3] else "fail"] for row in rows]))
    print("\n".join(wrong))
    return int(bool(wrong) or not all(row[3] for row in rows))


def same_words(one: str, other: str) -> bool:
    """Whether one of them holds the other: a reader may copy a sentence more or less."""
    one, other = squeezed(one), squeezed(other)
    return bool(one and other) and (one in other or other in one)


def draw_command(args: argparse.Namespace) -> int:
    drawn = questions_folder() / "sets.json"
    if drawn.exists():
        raise Stop("the sets were drawn already")
    ids = sorted(one.id for one in questions())
    tune = sorted(random.Random(args.seed).sample(ids, TUNE))
    sets = {"seed": args.seed, "drawn": f"{dt.date.today()}", "tune": tune, "judge": [key for key in ids if key not in tune]}
    drawn.write_text(json.dumps(sets, indent=1) + "\n", encoding="utf-8")
    print(f"{len(sets['tune'])} tune and {len(sets['judge'])} judge, drawn with seed {args.seed}")
    return 0


def cuts_command(args: argparse.Namespace) -> int:
    """The cutter takes a note's text and gives its passages: texts, or records with a `text`."""
    cut, asked = named(args.cutter), questions()
    with a_vault() as vault:
        texts = texts_of(vault)
    whole = 0
    for one in asked:
        passages = (squeezed(getattr(passage, "text", passage)) for passage in cut(texts[one.file]))
        whole += any(squeezed(one.answer) in passage for passage in passages)
    print(f"answers that no passage holds whole: {len(asked) - whole} of {len(asked)}")
    return 0


def vault_command(args: argparse.Namespace) -> int:
    print(f"{len(texts_of(build(args.folder)))} texts")
    return 0


def leaks_command(args: argparse.Namespace) -> int:
    """Questions, answers and queries in what the commits since BASE added, or in their messages, by number alone."""
    done = run_git(repo(), "log", "-p", "--no-color", "--format=", f"{args.base}..HEAD", timeout=60)
    if done.returncode:
        raise Stop(f"git can't compare with {args.base}", 2)
    messages = run_git(repo(), "log", "--format=%B", f"{args.base}..HEAD", timeout=60)
    if messages.returncode:
        raise Stop(f"git gave no messages since {args.base}", 2)
    added = [line[1:] for line in done.stdout.splitlines() if line.startswith("+")]
    text = " ".join("\n".join([*added, messages.stdout]).casefold().split())
    typed, found = queries(), []
    for one in questions():
        parts = {"the question": one.question, "the answer": one.answer, **{f"query {at}": query for at, query in enumerate(typed[one.id], 1)}}
        for name, words in parts.items():
            if re.search(rf"(?<!\w){re.escape(' '.join(words.casefold().split()))}(?!\w)", text):
                found.append(f"{one.id}: {name}")
    print("\n".join(found) or f"nothing of {len(typed)} questions in {len(text):,} characters")
    return int(bool(found))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="How many of 60 questions with known answers does a search find?")
    commands = parser.add_subparsers(required=True)

    def command(name: str, runs: Callable[[argparse.Namespace], int], does: str) -> argparse.ArgumentParser:
        made = commands.add_parser(name, help=does)
        made.set_defaults(runs=runs)
        return made

    playing = command("play", play_command, "score a search")
    playing.add_argument("search", help="a function with its module, such as find_bench.search_notes")
    playing.add_argument("--open", metavar="WHY", help="play the 40 that judge as well, and write down when and why")
    playing.add_argument("--each", action="store_true", help="also say which questions were found, by number")
    command("prove", prove_command, "score five made searches whose score is known")
    command("check", check_command, "count what the questions have to hold to")
    command("draw", draw_command, "draw which questions tune and which judge, once").add_argument("--seed", type=int, required=True)
    command("cuts", cuts_command, "count the answers that a cutter cuts in two").add_argument("cutter")
    command("vault", vault_command, "build the vault and leave it").add_argument("folder", type=Path)
    command("leaks", leaks_command, "look for questions in the commits since a base").add_argument("base")
    args = parser.parse_args(argv)
    try:
        return args.runs(args)
    except Stop as exc:
        print(exc, file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    # platform: a search imports `Answer` from `find_bench`, and Python would load this file a second time beside `__main__`.
    from find_bench import main as as_a_module

    raise SystemExit(as_a_module())
