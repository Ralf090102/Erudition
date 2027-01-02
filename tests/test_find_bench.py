"""scripts/find_bench.py, through its command line, on a repo of seven made-up texts and five questions of its own.

The searches it scores are written here with their results by hand, so a score is compared with what was counted by
reading, never with what the script worked out. What green doesn't prove: that the 60 real questions are good ones, and
that commit e5808d4c gives the vault they are about."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from erudition.git_utils import run_git

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "find_bench.py"

TEXTS = {
    "specs/v1/plan.md": "# Launch\n\n- The bakery opens on a Tuesday,\n  since flour comes on Monday.\n- Nobody paints the door.\n",
    "specs/v2/plan.md": "# Oven\n\nThe oven is rented for two years.\n\nIt stands in the back room.\n",
    "specs/v3/plan.md": "# Prices\n\nA loaf costs four coins.\n",
    "specs/v4/plan.md": "# Staff\n\nTwo people knead at night.\n\nA loaf costs four coins.\n",
    "README.md": "# Bakery\n\nBread for the whole street.\n",
    "04-Archive/old.md": "# Before\n\nOnce the bakery opens on a Tuesday, flour was dear.\n",
    "specs/v27/plan.md": "# Search\n\nThe bakery opens on a Tuesday, says this plan too.\n",
}
QUESTIONS = [
    ("q1", "On which day do we start selling?", "specs/v1/plan.md", "The bakery opens on a Tuesday,\n  since flour comes on Monday."),
    ("q2", "Did we buy the big machine for baking?", "specs/v2/plan.md", "The oven is rented for two years."),
    ("q3", "What does a customer pay for bread?", "specs/v3/plan.md", "A loaf costs four coins."),
    ("q4", "Who works while others sleep?", "specs/v4/plan.md", "Two people knead at night."),
    ("q5", "Whom is the bread for?", "README.md", "Bread for the whole street."),
]
QUERIES = {
    "q1": ["bakery opens", "opening day", "Tuesday"],
    "q2": ["oven", "oven rented", "oven bought"],
    "q3": ["loaf costs", "price of a loaf", "coins"],
    "q4": ["knead at night", "night shift", "knead"],
    "q5": ["whole street", "street", "customers"],
}
SIXTY = [(f"specs/v{1 if at < 40 else 2 + at % 3}/{at}.md", f"The harbour number {at:02} closes early" + " and" * 90 + ".") for at in range(60)]
SEARCHES = '''
import math
from pathlib import Path

import find_bench
from find_bench import Answer, Result, Unreadable

def two_of_three(vault, query):
    """q1 by two queries and spaced otherwise, q2 by one, q3 in another file that holds the words."""
    return {
        "bakery opens": [Result("specs/v1/plan.md", "The bakery opens on a Tuesday, since flour comes on Monday.")],
        "Tuesday": [("specs/v1/plan.md", "- The bakery opens on a Tuesday,\\n  since flour  comes on Monday.\\n- Nobody")],
        "oven": [("specs/v2/plan.md", "The oven is rented for two years.")],
        "oven rented": [("specs/v2/plan.md", "It stands in the back room.")],
        "loaf costs": [("specs/v4/plan.md", "A loaf costs four coins.")],
        "coins": [("specs/v4/plan.md", "A loaf costs four coins.")],
    }.get(query, [])

def fifth(vault, query):
    return [("specs/v9/plan.md", "nothing here")] * 4 + two_of_three(vault, query)

def sixth(vault, query):
    return [("specs/v9/plan.md", "nothing here")] * 5 + two_of_three(vault, query)

def breaks(vault, query):
    raise ValueError("half way")

def unreadable(vault, query):
    if query in ("bakery opens", "opening day"):
        raise Unreadable("brackets")
    return two_of_three(vault, query)

def counts_its_own(vault, query):
    return Answer(two_of_three(vault, query), characters=1000)

def split_over_two(vault, query):
    return [("specs/v2/plan.md", "The oven is rented"), ("specs/v2/plan.md", "for two years.")]

def after(*lengths):
    """q2's answer behind results, or other words, of these lengths."""
    *results, last = lengths
    return [("specs/v9/plan.md", "x" * length) for length in results] + [("specs/v2/plan.md", "x" * last + "The oven is rented for two years.")]

def ends_at_the_limit(vault, query):
    return after(3000, 2000, 1000 - 33)

def ends_past_the_limit(vault, query):
    return after(3000, 2000, 1000 - 32)

def goes_on_past_the_limit(vault, query):
    *before, (path, text) = after(3000, 2000, 0)
    return [*before, (path, text + "x" * 5000)]

def uneven(vault, query):
    """Five short answers and a long one."""
    return Answer([("README.md", "x" * (900 if query == "oven" else 20)), ("README.md", "x" * 10)], 5000 if query == "oven" else 70)

def says_where_it_is(vault, query):
    print("home", Path.home().parent == vault.parent, "folder", Path.cwd().parent == vault.parent)
    return []

def _with_slowness_from(seconds, vault, query):
    find_bench.search_notes(vault, query)
    from erudition import server
    server._SLOW_SEARCH_THRESHOLD_SECONDS = seconds
    return find_bench.search_notes(vault, query)

def always_slow(vault, query):
    answer = _with_slowness_from(0, vault, query)
    print("results", *(path for path, _ in answer.results))
    return answer

def never_slow(vault, query):
    return _with_slowness_from(math.inf, vault, query)

def halves(text):
    middle = text.index("Tuesday") if "Tuesday" in text else len(text)
    return [text[:middle], text[middle:]]
'''


CLOCKED = '''
"""A search in a process whose clock only it moves: 9 s for the first of all, 7 s for one query and 1 s for the others."""
import find_bench

class Clock:
    now = 0.0

    @classmethod
    def perf_counter(cls):
        return cls.now

find_bench.time = Clock

def search(vault, query):
    Clock.now += {"first": 9, "oven": 7}.get(query, 1)
    return []

def gives_one_by_one(vault, query):
    def results():
        yield from search(vault, query)

    return find_bench.Answer(results(), 0)
'''


def made_repo(folder: Path, texts: dict[str, str]) -> Path:
    """One in which git writes files with `\\r\\n`, as it does by itself on Windows."""
    for name, text in texts.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8", newline="")
    who = ("-c", "user.name=Anna", "-c", "user.email=anna@example.com", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false")
    for command in (("init", "-q"), ("add", "-A"), (*who, "commit", "-q", "-m", "texts"), ("config", "core.autocrlf", "true")):
        assert run_git(folder, *command).returncode == 0
    return folder


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    return made_repo(tmp_path_factory.mktemp("repo"), {**TEXTS, "code.py": "print()\n"})


@pytest.fixture(scope="module")
def sixty_texts(tmp_path_factory):
    """40 texts of v1 and 20 of the three versions after it."""
    return made_repo(tmp_path_factory.mktemp("sixty"), {file: f"# Port\n\n{text}\n" for file, text in SIXTY})


@pytest.fixture
def folder(tmp_path):
    """The questions' folder, and beside it a module with searches."""
    made = tmp_path / "questions"
    made.mkdir()
    keys = ("id", "question", "file", "answer")
    (made / "questions.json").write_text(json.dumps([dict(zip(keys, each, strict=True)) for each in QUESTIONS]), encoding="utf-8")
    for at in range(3):
        (made / f"queries-{at + 1}.json").write_text(json.dumps({key: three[at] for key, three in QUERIES.items()}), encoding="utf-8")
    (made / "sets.json").write_text(json.dumps({"tune": ["q1", "q2"], "judge": ["q3", "q4", "q5"]}), encoding="utf-8")
    (tmp_path / "made_searches.py").write_text(SEARCHES, encoding="utf-8")
    (tmp_path / "clocked.py").write_text(CLOCKED, encoding="utf-8")
    return made


@pytest.fixture
def bench(repo, folder, tmp_path):
    def run(*args, code=0, **env):
        done = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, timeout=120, cwd=tmp_path,
                              env={**os.environ, "PYTHONPATH": str(tmp_path), "ERUDITION_FIND_BENCH": str(folder),
                                   "FIND_BENCH_REPO": str(repo), "FIND_BENCH_COMMIT": "HEAD", **env})
        assert done.returncode == code, done.stdout + done.stderr
        return done.stdout + done.stderr

    return run


def row(printed: str, name: str) -> list[str]:
    """The cells of the table's line that begins with `name`."""
    line = next(line for line in printed.splitlines() if line.startswith(f"| {name} "))
    return [cell.strip() for cell in line.strip("|").split("|")][1:]


def test_the_vault_holds_the_texts_of_the_commit_without_v27(bench, repo, tmp_path):
    bench("vault", tmp_path / "vault")
    made = {path.relative_to(tmp_path / "vault").as_posix(): path.read_bytes().decode() for path in (tmp_path / "vault").rglob("*") if path.is_file()}
    declared = {name: made.pop(name) for name in ("System/machines.toml", "System/note-interface.toml")}
    assert all(declared.values())
    assert made == {name: text for name, text in TEXTS.items() if "v27" not in name}


def test_a_folder_that_holds_something_is_left_alone(bench, tmp_path):
    (tmp_path / "mine").mkdir()
    (tmp_path / "mine" / "note.md").write_text("mine", encoding="utf-8")
    assert "isn't empty" in bench("vault", tmp_path / "mine", code=1)
    assert [path.name for path in (tmp_path / "mine").iterdir()] == ["note.md"]


def test_found_is_two_of_three_queries_with_the_words_in_the_first_five(bench):
    printed = bench("play", "made_searches.two_of_three", "--open", "a test")
    assert row(printed, "found") == ["1 of 2", "1 of 3"]
    assert row(printed, "right note") == ["2 of 2", "1 of 3"]
    assert row(printed, "single queries that found") == ["3 of 6", "2 of 9"]


def test_the_fifth_result_counts_and_the_sixth_doesnt(bench):
    printed = bench("play", "made_searches.fifth", "--open", "a test")
    assert row(printed, "found") == ["1 of 2", "1 of 3"]
    assert row(printed, "right note") == ["2 of 2", "1 of 3"]

    printed = bench("play", "made_searches.sixth", "--open", "a test")
    assert row(printed, "found") == ["0 of 2", "0 of 3"]
    assert row(printed, "right note") == ["0 of 2", "0 of 3"]


@pytest.mark.parametrize(("search", "found"), [
    ("ends_at_the_limit", "1 of 2"), ("ends_past_the_limit", "0 of 2"), ("goes_on_past_the_limit", "1 of 2")])
def test_found_looks_at_the_first_6000_characters_one_result_after_the_other(bench, search, found):
    """Else a search wins by giving whole notes."""
    printed = bench("play", f"made_searches.{search}", "--each")
    assert row(printed, "found") == [found]
    assert row(printed, "found at any length") == ["1 of 2"]
    assert re.search(r"^q2 +(.+)$", printed, re.MULTILINE)[1] == ("found" if found == "1 of 2" else "found at any length")


def test_an_answer_split_over_two_results_isnt_found(bench):
    printed = bench("play", "made_searches.split_over_two")
    assert row(printed, "found") == row(printed, "found at any length") == ["0 of 2"]


def test_a_query_that_the_search_cant_read_is_not_found_and_counted_apart(bench):
    printed = bench("play", "made_searches.unreadable", "--open", "a test")
    assert row(printed, "found") == ["0 of 2", "1 of 3"]
    assert row(printed, "queries it couldn't read") == ["2", "0"]


def test_characters_are_those_of_path_and_text_unless_the_search_says(bench):
    of_q2 = len("specs/v2/plan.md") * 2 + len("The oven is rented for two years.") + len("It stands in the back room.")
    of_q1 = len("specs/v1/plan.md") * 2 + 59 + 73
    assert row(bench("play", "made_searches.two_of_three"), "characters in all") == [f"{of_q1 + of_q2:,}"]
    assert row(bench("play", "made_searches.counts_its_own"), "characters in all") == ["6,000"]


def test_the_median_is_of_single_queries(bench):
    printed = bench("play", "made_searches.uneven")
    assert row(printed, "characters in all") == ["5,350"]
    assert row(printed, "characters a search, median") == ["70"]
    assert row(printed, "characters of the first five, median") == ["30"]


@pytest.mark.parametrize("search", ["search", "gives_one_by_one"])
def test_the_first_search_isnt_timed_with_the_others(bench, search):
    """One that works only while its results are taken takes as long as one that gives them at once."""
    printed = bench("play", f"clocked.{search}")
    assert row(printed, "time of a search, median") == ["1000.0 ms"]
    assert row(printed, "time of a search, slowest") == ["7000.0 ms"]
    assert "makes: 9.0 s" in printed


def test_a_search_runs_in_a_home_and_a_folder_beside_the_vault(bench):
    printed = bench("play", "made_searches.says_where_it_is")
    assert "home True folder True" in printed and "False" not in printed


def test_the_judging_set_stays_shut_until_it_is_opened_with_a_reason(bench, folder):
    printed = bench("play", "made_searches.two_of_three", "--each")
    assert row(printed, "found") == ["1 of 2"]
    assert "q3" not in printed
    assert not (folder / "openings.md").exists()

    printed = bench("play", "made_searches.two_of_three", "--open", "the baseline")
    assert "q3" not in printed
    [line] = (folder / "openings.md").read_text(encoding="utf-8").splitlines()
    assert re.match(r"- \d{4}-\d\d-\d\d \d\d:\d\d\b", line)
    assert "the baseline" in line and "made_searches.two_of_three" in line

    bench("play", "made_searches.breaks", "--open", "one that broke", code=1)
    first, second = (folder / "openings.md").read_text(encoding="utf-8").splitlines()
    assert first == line and "one that broke" in second


def test_each_names_questions_by_their_number_alone(bench):
    printed = bench("play", "made_searches.two_of_three", "--each")
    assert re.search(r"^q1 +found", printed, re.MULTILINE)
    assert re.search(r"^q2 +right note", printed, re.MULTILINE)
    assert not any(words in printed for _, question, _, answer in QUESTIONS for words in (question, answer))


def test_todays_search_is_played_on_a_vault_and_a_home_of_its_own(bench, tmp_path):
    """From a work account, with a config of the person's that names another vault."""
    home, real = tmp_path / "home", tmp_path / "my-vault"
    real.mkdir()
    (home / ".config" / "erudition").mkdir(parents=True)
    (home / ".config" / "erudition" / "erudition.toml").write_text(f"vault_path = {json.dumps(str(real))}\n", encoding="utf-8")
    printed = bench("play", "find_bench.search_notes", "--open", "a test", HOME=str(home), USERPROFILE=str(home),
                    ERUDITION_VAULT_PATH=str(real), ERUDITION_SCOPE="tundra", CLAUDE_CONFIG_DIR=str(home / ".claude-work"))
    # q1's words go over two lines, and only the first has a word of a query, so the second isn't shown.
    assert row(printed, "found") == ["1 of 2", "3 of 3"]
    assert row(printed, "right note") == ["2 of 2", "3 of 3"]
    assert list(real.iterdir()) == []


def test_todays_characters_are_those_of_its_whole_answer(bench):
    tuesday = "specs/v1/plan.md\n  L3: - The bakery opens on a Tuesday,"
    oven = "specs/v2/plan.md\n  L1: # Oven\n  L3: The oven is rented for two years."
    answers = [f"Found 1 note(s) matching 'bakery opens':\n\n{tuesday}", "No matches found for: opening day",
               f"Found 1 note(s) matching 'Tuesday':\n\n{tuesday}", f"Found 1 note(s) matching 'oven':\n\n{oven}",
               f"Found 1 note(s) matching 'oven rented':\n\n{oven}", "No matches found for: oven bought"]
    assert row(bench("play", "made_searches.never_slow"), "characters in all") == [f"{sum(map(len, answers)):,}"]


def test_todays_line_about_a_slow_search_is_no_result_and_the_archive_is_left_out(bench):
    """An archived note holds the words of q1's first and third query."""
    told = re.findall(r"^results ?(.*)$", bench("play", "made_searches.always_slow"), re.MULTILINE)
    assert told[1:] == ["specs/v1/plan.md", "", "specs/v1/plan.md", "specs/v2/plan.md", "specs/v2/plan.md", ""]


def test_a_query_that_fts5_cant_read_is_told_though_todays_search_takes_it_for_a_phrase(bench, folder):
    queries = {"q1": "bakery opens", "q2": "years. It", "q3": "coins", "q4": "knead", "q5": "street"}
    (folder / "queries-1.json").write_text(json.dumps(queries), encoding="utf-8")
    printed = bench("play", "find_bench.search_notes")
    assert row(printed, "queries it searched otherwise than typed") == ["1"]


def test_words_over_two_lines_are_found_when_todays_search_shows_both(bench, folder):
    for number, query in ((1, "bakery flour"), (2, "Tuesday Monday")):
        queries = json.loads((folder / f"queries-{number}.json").read_text(encoding="utf-8"))
        (folder / f"queries-{number}.json").write_text(json.dumps({**queries, "q1": query}), encoding="utf-8")
    assert row(bench("play", "find_bench.search_notes"), "found") == ["2 of 2"]


def test_the_scorer_is_proved_by_five_made_searches(bench):
    printed = bench("prove")
    assert row(printed, "a search that gives") == ["found", "at any length", "right note"]
    assert row(printed, "the right passage") == ["5 of 5"] * 3
    assert row(printed, "nothing") == ["0 of 5"] * 3
    assert row(printed, "the right passage in sixth place") == ["0 of 5"] * 3
    assert row(printed, "the right note with other lines") == ["0 of 5", "0 of 5", "5 of 5"]
    assert row(printed, "the answer after 6,000 other characters") == ["0 of 5", "5 of 5", "5 of 5"]


def sixty_questions(apart: int = 15, files: int = 60, longest: int = 30, first: int = 0) -> list[dict[str, str]]:
    """`apart` share no longer word with their answer, and the questions are about `files` texts from the `first` on."""
    made = []
    for at in range(60):
        file, text = SIXTY[first + at % files]
        made.append({"id": f"q{at:02}", "question": "When is it shut?" if at < apart else "When does the harbour shut?",
                     "file": file, "answer": text[:longest if at == 0 else 30]})
    return made


@pytest.mark.parametrize(("questions", "fails"), [
    (sixty_questions(), None),
    (sixty_questions()[:59], "questions"),
    (sixty_questions(longest=300), None),
    (sixty_questions(longest=301), "characters of the longest answer"),
    (sixty_questions(apart=14), "no longer word shared"),
    (sixty_questions(files=45), None),
    (sixty_questions(files=44), "files"),
    (sixty_questions(files=59, first=1), "from the newest three versions"),
], ids=["good", "59", "300 long", "301 long", "14 apart", "45 files", "44 files", "21 new"])
def test_check_holds_each_limit_by_itself(bench, folder, sixty_texts, questions, fails):
    """20 of the 60 are from the newest three versions. With the first text left out, one of the later ones is asked about twice."""
    if fails == "from the newest three versions":
        questions = [{**each, **({"file": SIXTY[59][0], "answer": SIXTY[59][1][:30]} if each["id"] == "q59" else {})} for each in questions]
    (folder / "questions.json").write_text(json.dumps(questions), encoding="utf-8")
    printed = bench("check", code=int(fails is not None), FIND_BENCH_REPO=str(sixty_texts))
    judged = {cells[1].strip(): cells[-2].strip() for line in printed.splitlines() if (cells := line.split("|"))[-2:-1] in ([" pass "], [" fail "])}
    assert [name for name, said in judged.items() if said == "fail"] == ([fails] if fails else [])
    assert len(judged) == 7


def test_check_counts_the_shares_and_names_what_is_wrong(bench, folder):
    printed = bench("check", code=1)
    assert row(printed, "questions") == ["5", "60", "fail"]
    assert row(printed, "answers that stand in their file") == ["5", "all", "pass"]
    assert row(printed, "files") == ["5", "at least 45", "fail"]
    assert row(printed, "from the newest three versions") == ["3", "at most a third", "fail"]
    assert row(printed, "no longer word shared") == ["4", "at least 15", "fail"]

    questions = json.loads((folder / "questions.json").read_text(encoding="utf-8"))
    questions[1]["answer"] = "The oven is rented for two years.\n\nIt stands"
    questions[2]["answer"] = "A loaf costs five coins."
    questions[0]["answer"] += "\n- Nobody paints the door."
    (folder / "questions.json").write_text(json.dumps(questions), encoding="utf-8")
    printed = bench("check", code=1)
    assert "q1: goes over more than one paragraph or list item" in printed
    assert "q2: goes over more than one paragraph or list item" in printed
    assert "q3: isn't in its file" in printed


def test_check_compares_the_words_of_the_second_reader(bench, folder):
    """He may copy more or less of the sentence, and break the lines otherwise."""
    words = {"q1": "The bakery opens on a Tuesday", "q2": "It stands in the back room.", "q3": "A loaf\ncosts four coins.",
             "q4": "- Two people knead at night.", "q5": ""}
    (folder / "second-reader.json").write_text(json.dumps(words), encoding="utf-8")
    printed = bench("check", code=1)
    assert row(printed, "same words found by the second reader") == ["3", "all", "fail"]
    assert "q2: the second reader" in printed and "q5: the second reader" in printed


def test_the_lot_gives_twenty_and_forty_once(bench, folder):
    questions = [{"id": f"q{at:02}", "question": "?", "file": "README.md", "answer": "Bread"} for at in range(60)]
    (folder / "questions.json").write_text(json.dumps(questions), encoding="utf-8")
    (folder / "sets.json").unlink()
    bench("draw", "--seed", "7")
    sets = json.loads((folder / "sets.json").read_text(encoding="utf-8"))
    assert (len(sets["tune"]), len(sets["judge"]), sets["seed"]) == (20, 40, 7)
    assert sorted(sets["tune"] + sets["judge"]) == [each["id"] for each in questions]
    assert "were drawn" in bench("draw", "--seed", "8", code=1)
    assert json.loads((folder / "sets.json").read_text(encoding="utf-8")) == sets

    def drawn_again(seed: str) -> list[str]:
        (folder / "sets.json").unlink()
        bench("draw", "--seed", seed)
        return json.loads((folder / "sets.json").read_text(encoding="utf-8"))["tune"]

    assert drawn_again("7") == sets["tune"] != drawn_again("8")
    assert sets["tune"] != [each["id"] for each in questions[:20]]


def test_answers_that_a_cutter_cuts_in_two_are_counted(bench):
    assert "1 of 5" in bench("cuts", "made_searches.halves")


def test_what_the_branch_holds_of_the_questions_is_found(bench, repo, tmp_path):
    clone = tmp_path / "clone"
    assert run_git(tmp_path, "clone", "-q", str(repo), str(clone)).returncode == 0
    who = ("-c", "user.name=Anna", "-c", "user.email=anna@example.com", "-c", "commit.gpgsign=false")
    base = run_git(clone, "rev-parse", "HEAD").stdout.strip()
    (clone / "evidence.md").write_text("1 of 5\n", encoding="utf-8")
    run_git(clone, "add", "-A")
    assert run_git(clone, *who, "commit", "-q", "-m", "numbers").returncode == 0
    assert "nothing" in bench("leaks", base, FIND_BENCH_REPO=str(clone))

    (clone / "evidence.md").write_text("We asked: Who works while\nothers sleep?\n", encoding="utf-8")
    run_git(clone, "add", "-A")
    assert run_git(clone, *who, "commit", "-q", "-m", "played", "-m", "With 'night shift'").returncode == 0
    printed = bench("leaks", base, FIND_BENCH_REPO=str(clone), code=1)
    assert "q4: the question" in printed and "q4: query 2" in printed


@pytest.mark.parametrize("given", ["", "nowhere"])
def test_without_the_folder_it_says_how_to_make_it(bench, tmp_path, given):
    printed = bench("play", "find_bench.search_notes", code=2, ERUDITION_FIND_BENCH=given and str(tmp_path / given))
    assert "ERUDITION_FIND_BENCH" in printed and "questions.json" in printed and "Traceback" not in printed


def test_a_search_that_isnt_there_is_said(bench):
    assert "made_searches.absent" in bench("play", "made_searches.absent", code=2)
