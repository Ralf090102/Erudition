"""What the last job of `Daily Mac` tells (`scripts/mac_report.py`). How its jobs ended is written down here from real runs, whose numbers stand beside
them. `GitHub` stands in for the program `gh` and for GitHub's issues, with the fields that the script reads: that GitHub takes what the script sends is
shown by the runs in `specs/v24/evidence/mac-after.md`."""

from __future__ import annotations

import base64
import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
URL = "https://github.com/o/r/actions/runs"
HEAD, LATER = "ddc7afda" + "0" * 32, "e51b0c24" + "0" * 32
"""Two commits of `main`, the older one first."""
TITLE = "The tests are red on macOS"
BOT, A_PERSON = {"login": "github-actions[bot]", "type": "Bot"}, {"login": "someone", "type": "User"}


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("mac_report", ROOT / "scripts" / "mac_report.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules[spec.name]


# How a job ends: its conclusion, its steps' conclusions (of 16 or 17; None where GitHub gives none), and whether GitHub has its log.

GREEN = ("success", ["success"] * 17, True)
RED = ("failure", [*["success"] * 9, "failure", *["skipped"] * 4, *["success"] * 3], True)
"""Job 163070945522 of run 52691977433."""
LOST = ("cancelled", [*["success"] * 8, *[None] * 8], False)
"""Job 162764240695 of run 52600224541: the machine was gone in the middle of its tests."""
LOST_EARLY = ("cancelled", [*["success"] * 3, *[None] * 13], False)
"""Job 162043812959 of run 52387302095, as uv was set up."""
LOST_AT_THE_END = ("cancelled", [*["success"] * 15, None], False)
"""Job 161950108555 of run 52360221803: its tests had passed and were handed in."""
NEVER_BEGAN = ("cancelled", [], False)
"""Job 157245858701 of run 50937757130: no machine took it."""
HELD_UP = ("cancelled", [*["success"] * 9, "cancelled", *["skipped"] * 4, "skipped", "success", "success"], True)
"""Job 161647166756 of run 52270838209, ended after its 30 minutes."""
NOT_ASKED = ("skipped", [], False)

PARTS = [f"mac / test (macos-26-intel, {python}, {shard})" for python in ("3.11", "3.15") for shard in (1, 2)]
UPGRADE = "mac / upgrade (macos-26-intel)"
SUMMARY = "mac / Tests summary"


class GitHub:
    """A run, what it handed in, and the repo's issues."""

    def __init__(self, script):
        self.script = script
        self.version, self.ends, self.reports = "0.26.2", {}, {}
        self.issues: list[dict] = []
        self.heads: dict[int, str] = {}
        """The commit of a run, where it isn't `HEAD`."""
        self.compared = {(HEAD, HEAD): "identical", (HEAD, LATER): "ahead", (LATER, HEAD): "behind", (LATER, LATER): "identical"}
        self.lags = 0
        """How often GitHub still lists the jobs as not ended."""
        self.broken: str | None = None
        self.wrote: list[str] = []

    def ended(self, **ends: tuple) -> GitHub:
        """The jobs of a whole run, green where nothing else is said: `first` to `fourth` are parts of the suite."""
        names = dict(zip(("first", "second", "third", "fourth"), PARTS, strict=True)) | {"upgrade": UPGRADE, "summary": SUMMARY}
        summary = GREEN if all(end is GREEN for end in ends.values()) else RED
        self.ends = {"anything new": GREEN, "mac / look": GREEN, **dict.fromkeys(PARTS, GREEN), UPGRADE: GREEN, "mac / walks": NOT_ASKED, SUMMARY: summary,
                     **{names[key]: end for key, end in ends.items()}}
        self.reports = {}
        return self

    def handed_in(self, part: int, *failed: str, when: str = "2026-12-30T07:00:00Z", report: str | None = None) -> None:
        """The log of a part's tests, which has the ones that passed as well."""
        _, python, shard = PARTS[part].removesuffix(")").split(", ")
        lines = [{"$report_type": "SessionStart"}, {"$report_type": "TestReport", "nodeid": "tests/test_a.py::test_that_passed", "when": "call", "outcome": "passed"}]
        lines += [{"$report_type": "TestReport", "nodeid": test, "when": phase, "outcome": "failed"} for test in failed for phase in ("call", "teardown")]
        self.reports.setdefault(f"shard-macOS-{python}-{shard}", []).append((when, report if report is not None else "\n".join(map(json.dumps, lines)) + "\n"))

    def __call__(self, path: str, method: str = "GET", fields: dict | None = None) -> bytes:
        if self.broken and self.broken in f"{method} {path}":
            raise OSError("HTTP 502")
        what = path.removeprefix("repos/o/r/")
        if method != "GET":
            self.wrote.append(f"{method} {what}")
            return self.write(method, what, fields or {})
        return json.dumps(self.read(what)).encode() if not what.endswith("/zip") else self.zip(int(what.split("/")[2]))

    def read(self, what: str) -> object:
        jobs = list(self.ends.items())
        if what.startswith("actions/jobs/"):
            if not jobs[int(what.split("/")[2])][1][2]:
                raise self.script.NotThere(what)
            return "log"
        if what.startswith("actions/runs/") and what.endswith("/jobs?filter=latest&per_page=100"):
            self.lags -= 1
            return {"jobs": [{"id": at, "name": name, "conclusion": None if self.lags >= 0 else end, "started_at": "2026-12-30T06:30:00Z", "steps": [{"conclusion": one} for one in steps]}
                             for at, (name, (end, steps, _)) in enumerate(jobs)]}
        if what.startswith("actions/runs/") and "/artifacts?" in what:
            return {"artifacts": [{"id": at, "name": name, "created_at": when} for at, (name, when, _) in enumerate(self.files())]}
        if what.startswith("actions/runs/"):
            return {"head_sha": self.heads.get(int(what.split("/")[2]), HEAD)}
        if what.startswith("compare/"):
            return {"status": self.compared[tuple(what.removeprefix("compare/").removesuffix("?per_page=1").split("..."))]}
        if what in (f"contents/erudition/__init__.py?ref={HEAD}", f"contents/erudition/__init__.py?ref={LATER}"):
            return {"content": base64.encodebytes(f'"""Erudition."""\n\n__version__ = "{self.version}"\n'.encode()).decode()}
        if what == "issues?state=open&creator=github-actions%5Bbot%5D&per_page=100":
            return [{key: issue[key] for key in ("number", "title", "body", "user", "pull_request") if key in issue} for issue in self.issues if issue["state"] == "open"]
        number, page = int(what.split("/")[1]), int(what.rsplit("=", 1)[1])
        assert what == f"issues/{number}/comments?per_page=100&page={page}"
        return self.issue(number)["comments"][100 * (page - 1):100 * page]

    def files(self) -> list[tuple[str, str, str]]:
        return [(name, when, report) for name, given in self.reports.items() for when, report in given]

    def zip(self, number: int) -> bytes:
        with zipfile.ZipFile(into := io.BytesIO(), "w") as archive:
            archive.writestr("collected.txt", "tests/test_a.py::test_that_passed\n")
            if self.files()[number][2]:
                archive.writestr("shard.jsonl", self.files()[number][2])
        return into.getvalue()

    def issue(self, number: int) -> dict:
        return next(issue for issue in self.issues if issue["number"] == number)

    def write(self, method: str, what: str, fields: dict) -> bytes:
        if (method, what) == ("POST", "issues"):
            self.issues.append(made := {"number": len(self.issues) + 1, "state": "open", "user": BOT, "comments": [], **fields})
        elif method == "POST":
            self.issue(int(what.split("/")[1]))["comments"].append(made := {"user": BOT, **fields})
        else:
            assert method == "PATCH"
            (made := self.issue(int(what.split("/")[1]))).update(fields)
        return json.dumps(made).encode()


@pytest.fixture
def github(script, monkeypatch) -> GitHub:
    monkeypatch.setattr(script, "TRIES", (0, 0, None))
    return GitHub(script)


@pytest.fixture
def tell(script, github, tmp_path, monkeypatch, capsys):
    """What the job says of a run in its own log."""
    def _tell(run: int = 100, code: int = 0) -> str:
        (tmp_path / "summary").unlink(missing_ok=True)
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
        assert script.main(["--repo", "o/r", "--run", str(run)], github) == code
        said = (tmp_path / "summary").read_text(encoding="utf-8")
        assert said.strip() == capsys.readouterr().out.strip()
        return said.strip()
    return _tell


BROKEN, ANOTHER = "tests/test_versions.py::test_an_upgrade[runs-launcher-runs]", "tests/test_guard.py::TestReads::test_a_pipe"


def test_a_red_run_opens_an_issue_with_the_tests_the_version_and_a_link(tell, github):
    """It is the owner's: GitHub tells an assignee, and nobody else who doesn't watch the repo (#241 reached nobody)."""
    github.ended(third=RED).handed_in(2, BROKEN, ANOTHER)
    assert tell() == "Red, which issue 1 tells now."
    [issue] = github.issues
    assert (issue["title"], issue["state"], issue["comments"], issue["assignees"]) == (TITLE, "open", [], ["o"])
    assert issue["body"] == (f"The whole suite ran on macOS and was red: version 0.26.2 at ddc7afda.\n\n{URL}/100\n\n"
                             f"Failed:\n\n- `{ANOTHER}`\n- `{BROKEN}`")


def test_a_second_red_run_comments_on_the_open_issue_and_a_green_one_closes_it(tell, github):
    github.ended(third=RED).handed_in(2, BROKEN)
    tell(100)
    github.ended(first=RED).handed_in(0, ANOTHER)
    assert tell(101) == "Red, which issue 1 tells now."
    github.ended()
    github.version = "0.26.3"
    assert tell(102) == "Green, so issue 1 is closed."
    [issue] = github.issues
    first, second = issue["comments"]
    assert f"{URL}/101" in first["body"] and f"`{ANOTHER}`" in first["body"] and BROKEN not in first["body"]
    assert second["body"] == f"Green again: version 0.26.3 at ddc7afda.\n\n{URL}/102"
    assert issue["state"] == "closed"


def test_a_green_run_with_no_open_issue_writes_nothing(tell, github):
    github.ended()
    assert (tell(), github.wrote) == ("Green, and no issue is open.", [])


@pytest.mark.parametrize("ends, said", [
    ({"first": LOST}, "GitHub lost 1 Mac, and nothing else is wrong."),
    ({"first": LOST_EARLY}, "GitHub lost 1 Mac, and nothing else is wrong."),
    ({"fourth": LOST_AT_THE_END}, "GitHub lost 1 Mac, and nothing else is wrong."),
    ({"upgrade": NEVER_BEGAN}, "GitHub lost 1 Mac, and nothing else is wrong."),
    ({"first": LOST, "second": LOST}, "GitHub lost 2 Macs, and nothing else is wrong."),
    ({"first": HELD_UP, "second": NEVER_BEGAN, "third": NEVER_BEGAN, "summary": NEVER_BEGAN}, "Somebody ended the run."),
], ids=["in its tests", "as it was set up", "after its tests", "before it began", "two", "ended by somebody"])
def test_what_says_nothing_of_a_test_is_told_nobody(tell, github, ends, said):
    """The last one's jobs are those of run 52701877941, whose jobs that ran look like ones held up until their limit."""
    github.ended(**ends)
    assert (tell(), github.issues, github.wrote) == (f"{said} Nobody is told.", [], [])


@pytest.mark.parametrize("summary", [NEVER_BEGAN, LOST_EARLY, RED], ids=["never began", "lost", "red"])
def test_a_red_part_is_told_however_the_summary_ended(tell, github, summary):
    """No machine took it, or GitHub lost that one."""
    github.ended(first=RED, summary=summary).handed_in(0, BROKEN)
    assert tell() == "Red, which issue 1 tells now."
    assert github.issues[0]["body"].endswith(f"Failed:\n\n- `{BROKEN}`")


def test_a_run_that_had_nothing_to_test_is_told_nobody(tell, github):
    """Run 52653981754: the job `mac` is skipped as a whole."""
    github.ends = {"anything new": GREEN, "mac": NOT_ASKED}
    assert (tell(), github.wrote) == ("It tested nothing. Nobody is told.", [])


def test_a_lost_mac_beside_a_red_part_is_only_counted(tell, github):
    """Run 52460985180."""
    github.ended(first=LOST, fourth=RED).handed_in(3, BROKEN)
    tell()
    assert github.issues[0]["body"].endswith(f"Failed:\n\n- `{BROKEN}`\n\nGitHub lost 1 Mac besides, which says nothing of a test.")


@pytest.mark.parametrize("ends, parts", [
    ({"upgrade": RED}, "upgrade (macos-26-intel)"),
    ({"second": HELD_UP}, "test (macos-26-intel, 3.11, 2), ended before it was done"),
    ({"first": RED, "upgrade": HELD_UP}, "test (macos-26-intel, 3.11, 1); upgrade (macos-26-intel), ended before it was done"),
    ({"summary": RED}, "Tests summary"),
    ({"second": (*LOST[:2], True)}, "test (macos-26-intel, 3.11, 2), ended before it was done"),
    ({"second": (*HELD_UP[:2], False)}, "test (macos-26-intel, 3.11, 2), ended before it was done"),
    ({"second": ("failure", *LOST[1:])}, "test (macos-26-intel, 3.11, 2)"),
    ({"summary": HELD_UP}, "Tests summary, ended before it was done"),
], ids=["the upgrade", "one held up", "two", "the summary alone", "lost but for its log", "lost but for its steps", "lost but for its conclusion", "the summary held up"])
def test_what_failed_without_the_name_of_a_test_is_named_by_its_part(tell, github, ends, parts):
    """`CLAUDE.md` calls a Mac lost by three signs, and two of them are too few."""
    github.ended(**ends)
    tell()
    assert github.issues[0]["body"].endswith(f"/100\n\nFailed without the name of a test: {parts}.")


@pytest.mark.parametrize("name, shown", [
    ("tests/test_a.py::test_b", "tests/test_a.py::test_b"),
    ("tests/deep/test_a.py::TestC::test_b[1-two, three]", "tests/deep/test_a.py::TestC::test_b[1-two, three]"),
    ("tests/test_a.py", "tests/test_a.py"),
    ("tests/test_a.py::test_b[@someone]", "tests/test_a.py::test_b"),
    ("tests/test_a.py::test_b[`x` <img src=y>]", "tests/test_a.py::test_b"),
    ("tests/test_a.py::test_b[a\nb]", "tests/test_a.py::test_b"),
    ("tests/test_a.py::test_b[" + "x" * 200 + "]", "tests/test_a.py::test_b"),
    ("tests/test_a.py::test_b[\u0430]", "tests/test_a.py::test_b"),
])
def test_a_tests_name_is_shown_with_its_case_when_that_is_plain(tell, github, name, shown):
    github.ended(first=RED).handed_in(0, name)
    tell()
    assert github.issues[0]["body"].endswith(f"Failed:\n\n- `{shown}`")


def test_a_name_that_doesnt_look_like_a_tests_is_left_out_and_counted(tell, github):
    github.ended(first=RED).handed_in(0, BROKEN, "@someone look here", "tests/../../etc/passwd", "gw0", "tests/test_\u0430.py::test_b")
    tell()
    body = github.issues[0]["body"]
    assert body.endswith(f"Failed:\n\n- `{BROKEN}`\n- and 4 whose names don't look like a test's")
    assert "someone" not in body and "etc" not in body


def test_of_many_only_the_first_are_named(tell, github):
    github.ended(first=RED).handed_in(0, *(f"tests/test_a.py::test_{number:03}" for number in range(200)))
    tell()
    assert github.issues[0]["body"].count("\n- `") == 40 and github.issues[0]["body"].endswith("- `tests/test_a.py::test_039`\n- and 160 more")


@pytest.mark.parametrize("report", ["", '{"$report_type": "TestRep', "[1]\n"], ids=["none", "one cut off", "another"])
def test_a_part_whose_log_names_nothing_is_named_itself(tell, github, report):
    github.ended(first=RED).handed_in(0, report=report)
    tell()
    assert github.issues[0]["body"].endswith("Failed without the name of a test: test (macos-26-intel, 3.11, 1).")


def test_the_log_of_an_attempt_before_this_one_doesnt_count(tell, github):
    """GitHub keeps it when the later attempt ended before it handed in its own."""
    github.ended(first=RED).handed_in(0, BROKEN, when="2026-12-30T05:00:00Z")
    tell()
    assert BROKEN not in github.issues[0]["body"]
    github.ended(first=RED).handed_in(0, ANOTHER, when="2026-12-30T07:10:00Z")
    github.handed_in(0, BROKEN, when="2026-12-30T07:00:00Z")
    tell(101)
    assert ANOTHER in github.issues[0]["comments"][0]["body"] and BROKEN not in github.issues[0]["comments"][0]["body"]


def test_the_same_is_told_once_however_often_the_job_runs(tell, github):
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(100)
    assert tell(100) == "Red, which issue 1 tells already."
    github.ended(second=RED).handed_in(1, ANOTHER)
    tell(101)
    assert tell(101) == "Red, which issue 1 tells already."
    assert github.wrote == ["POST issues", "POST issues/1/comments"]


def test_an_issue_that_was_left_open_beside_its_last_words_is_closed(tell, github):
    """The job ended between the two."""
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(100)
    github.ended().broken = "PATCH"
    tell(101, code=1)
    github.broken = None
    assert tell(101) == "Green, so issue 1 is closed."
    assert len(github.issues[0]["comments"]) == 1 and github.issues[0]["state"] == "closed"


def test_a_green_run_from_before_the_red_one_leaves_the_issue_open(tell, github):
    """Two releases within the hour: the first one's run ends last."""
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(101)
    github.ended()
    assert tell(100) == "Green, but issue 1 tells of a later run, so it stays open."
    assert github.issues[0]["state"] == "open"
    assert tell(101) == "Green, so issue 1 is closed.", "a later attempt of the red run itself"


def test_only_a_green_run_with_the_red_commit_in_it_closes_the_issue(tell, github):
    """Somebody runs the version before by hand, to see whether the fault is new."""
    github.heads = {100: LATER, 102: LATER}
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(100)
    github.ended()
    assert tell(101) == "Green, but issue 1 tells of a commit that isn't in this one, so it stays open."
    assert github.issues[0]["state"] == "open" and github.issues[0]["comments"] == []
    assert tell(102) == "Green, so issue 1 is closed."


def test_each_red_commit_that_an_issue_tells_of_has_to_be_in_the_green_one(tell, github):
    """The version before is red as well, and is told last."""
    github.heads = {100: LATER, 103: LATER}
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(100)
    tell(101)
    github.ended()
    assert tell(102).endswith("so it stays open.") and tell(103) == "Green, so issue 1 is closed."


def test_an_issue_that_somebody_closed_while_the_fault_stands_is_followed_by_another(tell, github):
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(100)
    github.issues[0]["state"] = "closed"
    assert tell(101) == "Red, which issue 2 tells now."


def test_what_another_opened_by_the_same_name_is_left_alone(tell, github):
    github.issues.append({"number": 1, "state": "open", "title": TITLE, "body": "", "user": A_PERSON, "comments": []})
    github.issues.append({"number": 2, "state": "open", "title": "Another of the bot's", "body": "", "user": BOT, "comments": []})
    github.issues.append({"number": 3, "state": "open", "title": TITLE, "body": "", "user": BOT, "comments": [], "pull_request": {}})
    github.ended()
    assert tell(100) == "Green, and no issue is open."
    github.ended(first=RED).handed_in(0, BROKEN)
    assert tell(101) == "Red, which issue 4 tells now."


def test_what_a_person_writes_below_it_counts_for_nothing(tell, github):
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(100)
    github.issues[0]["comments"] += [{"user": A_PERSON, "body": f"See {URL}/999"}] * 100
    github.ended(first=RED).handed_in(0, BROKEN)
    tell(101)
    github.ended()
    assert tell(100).endswith("stays open."), "the bot's own words on the second page are read"
    assert tell(102) == "Green, so issue 1 is closed."


@pytest.mark.parametrize("broken", ["GET repos/o/r/actions/runs/100/jobs", "GET repos/o/r/issues", "POST"])
def test_an_answer_that_cant_be_read_makes_the_job_red_and_tells_nobody(tell, github, broken):
    github.ended(first=RED, second=LOST).handed_in(0, BROKEN)
    github.broken = broken
    assert tell(code=1) == "GitHub's answer couldn't be read (OSError: HTTP 502), so this job has to run again."
    assert github.issues == []


@pytest.mark.parametrize("broken, told", [
    ("actions/runs/100/artifacts", "Failed without the name of a test: test (macos-26-intel, 3.11, 1), whose log can't be read."),
    ("actions/artifacts", "Failed without the name of a test: test (macos-26-intel, 3.11, 1), whose log can't be read."),
    ("contents", f"Failed:\n\n- `{BROKEN}`"),
], ids=["the list of logs", "a log", "the version"])
def test_a_red_run_is_told_also_when_one_part_of_it_cant_be_read(tell, github, broken, told):
    github.ended(first=RED).handed_in(0, BROKEN)
    github.broken = broken
    assert tell() == "Red, which issue 1 tells now."
    version = "ddc7afda" if broken == "contents" else "version 0.26.2 at ddc7afda"
    assert github.issues[0]["body"] == f"The whole suite ran on macOS and was red: {version}.\n\n{URL}/100\n\n{told}"


def test_what_isnt_known_for_a_lost_mac_is_told(tell, github):
    """GitHub doesn't say whether that job has a log."""
    github.ended(second=LOST)
    github.broken = "actions/jobs/3/logs"
    assert tell() == "Red, which issue 1 tells now."
    assert github.issues[0]["body"].endswith("Failed without the name of a test: test (macos-26-intel, 3.11, 2), ended before it was done.")


@pytest.mark.parametrize("ends", [{"first": (None, [None], False)}, {"summary": (None, [None], False)}])
def test_a_run_that_isnt_over_is_no_answer(tell, github, ends):
    github.ended(**ends)
    assert "hasn't ended" in tell(code=1) and github.wrote == []


def test_the_jobs_are_asked_for_again_until_github_lists_them_as_ended(tell, github):
    github.ended(first=RED).handed_in(0, BROKEN)
    github.lags = 2
    assert tell() == "Red, which issue 1 tells now."
    github.lags = 3
    assert "hasn't ended" in tell(code=1)


def test_a_question_that_hangs_is_asked_again_and_a_write_isnt(script, monkeypatch):
    """`subprocess.run` is replaced: it says what it does once its time is over."""
    asked = []

    def hangs(command, *, timeout, **_):
        asked.append(command[3])
        raise script.subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(script.subprocess, "run", hangs)
    monkeypatch.setattr(script, "TRIES", (0, 0, None))
    for method in ("GET", "POST"):
        with pytest.raises(OSError, match="no answer within 60 s"):
            script.gh("repos/o/r", method)
    assert asked == ["GET", "GET", "GET", "POST"]


def test_gh_is_asked_again_and_a_missing_page_and_a_write_only_once(script, tmp_path, monkeypatch):
    """A program stands in for `gh`: it writes down what it is asked and fails as it is told to."""
    (tmp_path / "gh.py").write_text("import json, pathlib, sys\nhere = pathlib.Path(__file__).parent\nwith (here / 'asked').open('a') as file:\n"
                                    "    file.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + '\\n')\nsays = (here / 'says').read_text()\n"
                                    "sys.exit(says) if says else print('{}')\n", encoding="utf-8")
    monkeypatch.setattr(script, "GH", [sys.executable, str(tmp_path / "gh.py")])
    monkeypatch.setattr(script, "TRIES", (0.01, 0.01, None))

    def asked(says: str, *what) -> list:
        (tmp_path / "asked").unlink(missing_ok=True)
        (tmp_path / "says").write_text(says, encoding="utf-8")
        try:
            script.gh(*what)
        except OSError as error:
            assert says in str(error) and isinstance(error, script.NotThere) == ("404" in says)
        else:
            assert not says
        return [json.loads(line) for line in (tmp_path / "asked").read_text(encoding="utf-8").splitlines()]

    assert asked("", "repos/o/r") == [[["api", "--method", "GET", "repos/o/r"], ""]]
    assert asked("", "repos/o/r/actions/jobs/1/logs") == [[["api", "--method", "GET", "repos/o/r/actions/jobs/1/logs", "--silent"], ""]], "gh refuses to print a log"
    assert asked("", "repos/o/r/issues", "POST", {"title": "a"}) == [[["api", "--method", "POST", "repos/o/r/issues", "--input", "-"], '{"title": "a"}']]
    assert len(asked("gh: Bad Gateway (HTTP 502)", "repos/o/r")) == 3
    assert len(asked("gh: HTTP 404", "repos/o/r")) == 1
    assert len(asked("gh: Bad Gateway (HTTP 502)", "repos/o/r/issues", "POST", {"title": "a"})) == 1, "it may have been taken"
