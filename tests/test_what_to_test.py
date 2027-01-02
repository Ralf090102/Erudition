"""What a run has left to test (`scripts/what_to_test.py`). Each test has a repo of its own, whose HEAD is what GitHub checks out: its merge of a
pull request with `main`, or the push. GitHub's answers are written down here with the fields that the script reads; `ask` stands in for the program
`gh`, so nothing here shows that GitHub answers so (`specs/v24/evidence/once.md` does)."""

from __future__ import annotations

import datetime as dt
import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

from page_world import git

ROOT = Path(__file__).resolve().parent.parent
URL = "https://github.com/o/r/actions/runs"
FOUR = ["Windows-3.11", "Windows-3.15", "Linux-3.11", "Linux-3.15"]
OF_A_PR = ["Windows-3.11", "Linux-3.11", "Linux-3.15"]


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("what_to_test", ROOT / "scripts" / "what_to_test.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules[spec.name]


class Repo:
    """`main` with one commit, and a branch that is merged into it."""

    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir()
        git(folder, "init", "-q", "-b", "main")
        for name, text in {"README.md": "a\n", "specs/v1/plan.md": "a\n", "specs/v1/cage.sb": "a\n", "erudition/__init__.py": '__version__ = "1.0.0"\n',
                           "erudition/a.py": "a = 1\n", "tests/fixtures/vault/note.md": "a\n", "uv.lock": "a\n"}.items():
            self.write(name, text)
        self.commit("start")
        self.start = self.name_of("HEAD")

    def write(self, name: str, text: str) -> None:
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text, encoding="utf-8", newline="\n")

    def commit(self, message: str) -> None:
        git(self.folder, "add", "-A")
        git(self.folder, "commit", "-q", "--allow-empty", "-m", message)

    def name_of(self, what: str) -> str:
        return git(self.folder, "rev-parse", what).strip()

    def change(self, files: dict[str, str | None]) -> None:
        git(self.folder, "switch", "-q", "-c", "branch")
        for name, text in files.items():
            if text is None:
                (self.folder / name).unlink()
            else:
                self.write(name, text)
        self.commit("change")
        self.join()

    def join(self) -> None:
        git(self.folder, "switch", "-q", "main")
        git(self.folder, "merge", "-q", "--no-ff", "-m", "merge", "branch")

    @property
    def tree(self) -> str:
        return self.name_of("HEAD^{tree}")


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Repo:
    made = Repo(tmp_path / "repo")
    monkeypatch.chdir(made.folder)
    return made


class GitHub:
    """Its answers by address. One that is an error is raised, and one nobody wrote down is an error of the test."""

    def __init__(self):
        self.answers: dict[str, object] = {}

    def __call__(self, path: str) -> bytes:
        answer = self.answers[path]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, bytes) else json.dumps(answer).encode()

    def runs(self, workflow: str, sha: str, *runs: dict) -> None:
        self.answers[f"repos/o/r/actions/workflows/{workflow}/runs?head_sha={sha}&per_page=100"] = {"workflow_runs": list(runs)}

    def took(self, number: int, name: str, tree: str, cells: list[str], artifact: int = 9, **its) -> None:
        """A run that another one relies on."""
        self.answers[f"repos/o/r/actions/runs/{number}"] = run(number, "b" * 40, **its)
        self.file(number, name, tree, cells, artifact)

    def file(self, run: int, name: str, tree: str, cells: list[str], number: int = 9) -> None:
        self.answers[f"repos/o/r/actions/runs/{run}/artifacts?name={name}&per_page=100"] = {"artifacts": [{"id": number, "name": name, "expired": False, "created_at": "2026-12-30T13:00:00Z"}]}
        self.answers[f"repos/o/r/actions/artifacts/{number}/zip"] = packed(json.dumps({"tree": tree, "cells": cells}))


def packed(text: str, name: str = "tested.json") -> bytes:
    with zipfile.ZipFile(into := io.BytesIO(), "w") as archive:
        archive.writestr(name, text)
    return into.getvalue()


def run(number: int, sha: str, workflow: str = "tests.yml", event: str = "pull_request", status: str = "completed", conclusion: str | None = "success",
        source: str = "o/r", hours_ago: float = 1) -> dict:
    began = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)
    return {"id": number, "run_number": number, "path": f".github/workflows/{workflow}", "event": event, "head_sha": sha, "status": status,
            "conclusion": conclusion, "created_at": began.strftime("%Y-%m-%dT%H:%M:%SZ"), "head_repository": {"full_name": source}, "html_url": f"{URL}/{number}"}


@pytest.fixture
def github() -> GitHub:
    return GitHub()


@pytest.fixture
def look(script, repo, github, tmp_path, monkeypatch, capsys):
    """What the job `look` hands on, and what it says. The operations are so few that each job plays all of them: how many
    there really are grows, and with it what is said of their parts."""
    monkeypatch.setattr(script, "operations_there", lambda folder: 6)

    def _look(*options: str) -> tuple[dict[str, str], str]:
        for name in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY"):
            (tmp_path / name).unlink(missing_ok=True)
            monkeypatch.setenv(name, str(tmp_path / name))
        assert script.main([*options, "--repo", "o/r"], github) == 0
        said = (tmp_path / "GITHUB_STEP_SUMMARY").read_text(encoding="utf-8")
        assert said.strip() in capsys.readouterr().out
        lines = (tmp_path / "GITHUB_OUTPUT").read_text(encoding="utf-8").splitlines()
        return dict(line.split("=", 1) for line in lines), said
    return _look


ORDINARY = ("tests", "--event", "pull_request", "--head-ref", "fix/a-thing")


def cells(given: dict[str, str]) -> list[str]:
    return [cell.split("/")[0] for cell in given["cells"].split()]


@pytest.mark.parametrize("files", [{"README.md": "b\n"}, {"CLAUDE.md": "new\n"}, {"specs/v1/plan.md": None}, {"specs/new.md": "b\n", "README.md": "b\n"},
                                   {"tests/CLAUDE.md": "b\n"}, {f"{folder}/CLAUDE.md": "b\n" for folder in ("erudition", "erudition/ui_static", "scripts", ".github")}],
                         ids=["the README", "a new one", "one deleted", "two of them", "the tests' rules", "the other folders' rules"])
def test_a_pull_request_of_texts_alone_runs_only_the_tests_that_read_them(look, repo, files):
    repo.change(files)
    given, said = look(*ORDINARY)
    assert given == {"asked": "texts", "cells": "", "tests": '{"include": []}', "shards": given["shards"], "upgrades": "[]", "relied-on": "",
                     "moments": '{"include": []}'}
    assert said == "Only texts changed, so the tests that read them run.\n"


def moved(repo: Repo) -> None:
    git(repo.folder, "switch", "-q", "-c", "branch")
    git(repo.folder, "mv", "erudition/a.py", "specs/v1/a.md")
    repo.commit("move")
    repo.join()


def made_executable(repo: Repo) -> None:
    git(repo.folder, "switch", "-q", "-c", "branch")
    git(repo.folder, "update-index", "--chmod=+x", "README.md")
    git(repo.folder, "commit", "-q", "-m", "rights")
    git(repo.folder, "checkout", "-q", "--", ".")
    repo.join()


def nothing_changed(repo: Repo) -> None:
    repo.change({})


NOT_TEXTS_ALONE = {
    "a file moved from the code to the specs": moved,
    "a text and a line of code": lambda repo: repo.change({"specs/v1/plan.md": "b\n", "erudition/a.py": "a = 2\n"}),
    "a file of the specs that a test on macOS reads": lambda repo: repo.change({"specs/v1/cage.sb": "b\n"}),
    "a text of the tests": lambda repo: repo.change({"tests/fixtures/vault/note.md": "b\n"}),
    "a text in the package": lambda repo: repo.change({"erudition/a.md": "b\n"}),
    "the rules of a made-up vault": lambda repo: repo.change({"tests/fixtures/vault/CLAUDE.md": "b\n"}),
    "a change of rights alone": made_executable,
    "no change at all": nothing_changed,
}


@pytest.mark.parametrize("change", NOT_TEXTS_ALONE.values(), ids=NOT_TEXTS_ALONE)
def test_a_pull_request_that_changes_anything_else_runs_everything(look, repo, change):
    change(repo)
    given, said = look(*ORDINARY)
    assert (given["asked"], cells(given), json.loads(given["upgrades"])) == ("everything", OF_A_PR, ["windows-latest", "ubuntu-latest"])
    assert said == "More than texts changed, so everything runs.\n"


def test_a_list_of_changes_that_cant_be_read_runs_everything(look, repo, monkeypatch):
    """A checkout without the parents, as `actions/checkout` makes it when nobody asks for more."""
    repo.change({"README.md": "b\n"})
    git(repo.folder.parent, "clone", "-q", "--depth=1", repo.folder.as_uri(), "shallow")
    monkeypatch.chdir(repo.folder.parent / "shallow")
    given, said = look(*ORDINARY)
    assert (given["asked"], cells(given)) == ("everything", OF_A_PR)
    assert said == "What is checked out is no merge of a branch into `main`, so everything runs.\n"


def test_the_parts_of_a_cell_are_handed_on_to_the_jobs_and_to_the_summary(look, repo):
    repo.change({"erudition/a.py": "a = 2\n"})
    given, _ = look(*ORDINARY)
    parts = json.loads(given["tests"])["include"]
    assert given["cells"] == "Windows-3.11/10 Linux-3.11/3 Linux-3.15/3"
    assert parts[:2] == [{"os": "windows-latest", "python-version": "3.11", "shard": 1}, {"os": "windows-latest", "python-version": "3.11", "shard": 2}]
    assert len(parts) == 16 and json.loads(given["shards"]) == {"windows-latest": 10, "ubuntu-latest": 3, "macos-26-intel": 6}


def played(given: dict[str, str]) -> set[tuple[str, str]]:
    """Which moments are played on which system."""
    return {(one["os"], one["which"]) for one in json.loads(given["moments"])["include"]}


def test_a_pull_request_plays_all_moments_on_linux_and_the_ends_on_windows_and_a_release_all_on_both(look, repo):
    repo.change({"erudition/a.py": "a = 2\n"})
    assert played(look(*ORDINARY)[0]) == {("ubuntu-latest", "all"), ("windows-latest", "ends")}
    assert played(look("tests", "--event", "pull_request", "--head-ref", "release/1.0.0")[0]) == {("ubuntu-latest", "all"), ("windows-latest", "all")}
    assert played(look("tests", "--event", "schedule", "--only-macos", "true")[0]) == {("macos-26-intel", "all")}


def test_a_pull_request_that_plays_a_third_takes_them_in_turn_and_the_daily_run_plays_the_rest(script, look, repo, monkeypatch):
    """D12 of v26: how it is cut when all of them take too long."""
    repo.change({"erudition/a.py": "a = 2\n"})
    monkeypatch.setattr(script, "ON_A_PULL_REQUEST_LINUX_PLAYS", "a third")
    for number, third in ((6, "third-0"), (7, "third-1"), (8, "third-2")):
        monkeypatch.setenv("GITHUB_RUN_NUMBER", str(number))
        assert played(look(*ORDINARY)[0]) == {("ubuntu-latest", third), ("windows-latest", "ends")}
    assert played(look("tests", "--event", "pull_request", "--head-ref", "release/1.0.0")[0]) == {("ubuntu-latest", "all"), ("windows-latest", "all")}
    assert played(look("moments", "--event", "schedule")[0]) == {("ubuntu-latest", "all"), ("windows-latest", "all")}
    monkeypatch.undo()


def on_windows(given: dict[str, str]) -> list[tuple[int, int]]:
    return [(one["part"], one["parts"]) for one in json.loads(given["moments"])["include"] if one["os"] == "windows-latest"]


@pytest.mark.parametrize(("operations", "parts"), [(6, 1), (15, 2), (20, 3), (150, 6)])
def test_a_pull_request_never_takes_more_than_one_job_of_windows_and_a_few_of_them_play_every_part(script, look, repo, monkeypatch, operations, parts):
    """The account has 20 machines, and each job of Windows takes one from the tests that the pull request waits for."""
    repo.change({"erudition/a.py": "a = 2\n"})
    monkeypatch.setattr(script, "operations_there", lambda folder: operations)
    seen: set[int] = set()
    for number in range(71, 71 + 6):
        monkeypatch.setenv("GITHUB_RUN_NUMBER", str(number))
        given, said = look(*ORDINARY)
        its = on_windows(given)
        [(part, of)] = its
        assert of == parts
        seen.add(part)
        assert look(*ORDINARY)[0] == given, "a run that is started again plays the same"
        rest = "" if parts == 1 else f"The interrupted operations on Windows: part {part} of {parts} is played here, in turn by the run's number. All are played each day.\n"
        assert said == f"More than texts changed, so everything runs.\n{rest}"
    assert seen == set(range(1, parts + 1))


def test_a_release_and_the_day_play_every_part_on_windows(script, look, repo, monkeypatch):
    repo.change({"erudition/a.py": "a = 2\n"})
    monkeypatch.setattr(script, "operations_there", lambda folder: 150)
    for asked in (("tests", "--event", "pull_request", "--head-ref", "release/1.0.0"), ("moments", "--event", "schedule")):
        given, said = look(*asked)
        assert on_windows(given) == [(part, script.MOST_PARTS) for part in range(1, script.MOST_PARTS + 1)]
        assert "in turn" not in said


def test_the_daily_run_plays_all_moments_on_windows(look, repo):
    given, said = look("moments", "--event", "schedule")
    assert set(given) == {"moments"} and played(given) == {("windows-latest", "all")}
    assert said == "Every moment of every operation is played.\n"


def test_the_moments_get_more_jobs_with_more_operations_and_never_all_machines(script, tmp_path):
    """Whoever adds operations changes no workflow."""
    def parts(operations: int) -> list[dict]:
        lines = [f"pins.py pin\tpin {number}\n" for number in range(operations)]
        (tmp_path / "one.seen").write_text("".join(lines[::2]), encoding="utf-8")
        (tmp_path / "two.seen").write_text("".join([*lines[1::2], *lines[:1]]), encoding="utf-8")
        return script.played_in([("Linux", "all")], tmp_path)

    assert script.operations_there(tmp_path) == 0 and len(parts(0)) == len(parts(6)) == 1
    assert 1 < len(parts(150)) < 7
    assert len(parts(5000)) == script.MOST_PARTS
    assert parts(150)[1] == {"os": "ubuntu-latest", "which": "all", "part": 2, "parts": len(parts(150))}


# A push to `main`.

@pytest.fixture
def push(look, repo, github):
    """What is left to test after a merge, given the runs that GitHub knows on the branch's last commit."""
    def _push(*runs: dict, workflow: str = "tests.yml", job: str = "tests", before: str = "HEAD^1") -> tuple[dict[str, str], str]:
        github.runs(workflow, repo.name_of("HEAD^2"), *runs)
        return look(job, "--event", "push", "--before", repo.name_of(before))
    return _push


@pytest.fixture
def merge(repo) -> str:
    """A merge of code. The branch's last commit, which its pull request's run was made for."""
    repo.change({"erudition/a.py": "a = 2\n"})
    return repo.name_of("HEAD^2")


def test_files_that_a_green_run_tested_in_all_four_cells_arent_tested_again(push, repo, github, merge):
    github.file(3, "tested", repo.tree, [*FOUR, "macOS-3.11"])
    given, said = push(run(3, merge))
    assert (given["asked"], given["cells"], given["upgrades"], given["relied-on"]) == ("nothing", "", "[]", "3")
    assert said == f"{URL}/3 was green for these very files, so nothing is left.\n"


def test_the_cells_that_the_run_lacked_are_left(push, repo, github, merge):
    github.file(3, "tested", repo.tree, OF_A_PR)
    given, said = push(run(3, merge))
    assert (given["asked"], given["cells"], given["upgrades"], given["relied-on"]) == ("the rest", "Windows-3.15/6", "[]", "3")
    assert said == f"{URL}/3 was green for these very files, so only Windows-3.15 is left.\n"


FILE = json.dumps({"tree": "a" * 40, "cells": FOUR})
LISTED = {"id": 9, "name": "tested", "expired": False, "created_at": "2026-12-30T13:00:00Z"}
NO_RUN = "No run of the merged branch's last commit is known"
NOT_GREEN = f"The merged branch's last run isn't green ({URL}/3)"
UNREAD = "GitHub's answer couldn't be read ("
NO_FILE = "Run 3 handed in no `tested`, or GitHub keeps it no longer"


@pytest.mark.parametrize("runs, why", [
    (lambda sha: [], NO_RUN),
    (lambda sha: [run(3, sha, conclusion="failure")], NOT_GREEN),
    (lambda sha: [run(3, sha, conclusion="cancelled")], NOT_GREEN),
    (lambda sha: [run(3, sha, status="in_progress", conclusion=None)], NOT_GREEN),
    (lambda sha: [run(3, sha, status="in_progress", conclusion=None), run(2, sha)], NOT_GREEN),
    (lambda sha: [run(2, sha), run(3, sha, conclusion="failure")], NOT_GREEN),
    (lambda sha: [run(3, sha, source="someone/r")], NO_RUN),
    (lambda sha: [run(3, sha, workflow="daily-mac.yml", event="workflow_dispatch")], NO_RUN),
    (lambda sha: [run(3, sha, workflow="other.yml")], NO_RUN),
    (lambda sha: [run(3, sha, event="push")], NO_RUN),
    (lambda sha: [run(3, "c" * 40)], NO_RUN),
], ids=["none", "red", "ended by hand", "going on", "a newer one going on", "a newer one red", "a fork's", "the daily Mac run's", "another workflow's",
        "one of a push", "another commit's"])
def test_a_run_that_isnt_the_branchs_own_last_and_green_leaves_everything(push, repo, github, merge, runs, why):
    for number in (2, 3):
        github.file(number, "tested", repo.tree, FOUR)
    given, said = push(*runs(merge))
    assert (given["asked"], cells(given), given["relied-on"]) == ("everything", FOUR, "")
    assert said == f"{why}, so everything runs.\n"


@pytest.mark.parametrize("listed, file, why", [
    ({"artifacts": [LISTED]}, packed(FILE), f"The merged branch's last run had other files, since `main` had moved ({URL}/3)"),
    ({"artifacts": []}, b"", NO_FILE),
    ({"artifacts": [{**LISTED, "expired": True}]}, b"", NO_FILE),
    ({"artifacts": [{**LISTED, "name": "measured"}]}, b"", NO_FILE),
    ({"message": "Not Found"}, b"", UNREAD),
    (b'{"artifacts": [{"id": 9, "na', b"", UNREAD),
    (OSError("no answer"), b"", UNREAD),
    ({"artifacts": [LISTED]}, OSError("no answer"), UNREAD),
    ({"artifacts": [LISTED]}, packed(FILE)[:60], UNREAD),
    ({"artifacts": [LISTED]}, packed(FILE, "another.json"), UNREAD),
    ({"artifacts": [LISTED]}, packed(FILE[:40]), UNREAD),
    ({"artifacts": [LISTED]}, packed('{"tree": "HEAD", "cells": ["Linux-3.11"]}'), UNREAD),
    ({"artifacts": [LISTED]}, packed(json.dumps({"tree": "a" * 40, "cells": []})), UNREAD),
    ({"artifacts": [LISTED]}, packed(json.dumps({"tree": "a" * 40, "cells": ["BeOS-3.11"]})), UNREAD),
], ids=["another tree", "none", "one GitHub keeps no longer", "one of another name", "an error's text", "a list cut off", "no answer", "no answer for the file",
        "a file cut off", "another file in it", "its text cut off", "no tree", "no cell", "an unknown cell"])
def test_a_file_that_cant_be_relied_on_leaves_everything(push, github, merge, listed, file, why):
    github.file(3, "tested", "", [])
    github.answers |= {"repos/o/r/actions/runs/3/artifacts?name=tested&per_page=100": listed, "repos/o/r/actions/artifacts/9/zip": file}
    given, said = push(run(3, merge))
    assert (given["asked"], cells(given)) == ("everything", FOUR)
    assert said.startswith(why) and said.endswith(", so everything runs.\n")


def test_the_file_of_a_second_attempt_counts(push, repo, github, merge):
    """GitHub lists both when the first wasn't written over, and gives the later one no greater number."""
    github.file(3, "tested", repo.tree, FOUR, number=8)
    github.answers["repos/o/r/actions/runs/3/artifacts?name=tested&per_page=100"] = {"artifacts": [LISTED, {**LISTED, "id": 8, "created_at": "2026-12-30T14:00:00Z"}]}
    assert push(run(3, merge))[0]["asked"] == "nothing"


@pytest.mark.parametrize("hours_ago, asked", [(47, "nothing"), (49, "everything")])
def test_a_run_of_days_ago_isnt_relied_on(push, repo, github, merge, hours_ago, asked):
    """It installed the packages of that day."""
    github.file(3, "tested", repo.tree, FOUR)
    given, said = push(run(3, merge, hours_ago=hours_ago))
    assert given["asked"] == asked and ("is from days ago, and packages may be newer now" in said) == (asked == "everything")


def test_a_run_that_tested_none_of_the_cells_asked_for_leaves_everything(push, repo, github, merge):
    """`the rest` would leave out the upgrades and the walks."""
    github.file(3, "tested", repo.tree, ["macOS-3.11"])
    given, _ = push(run(3, merge))
    assert (given["asked"], cells(given), given["relied-on"]) == ("everything", FOUR, "")


def test_a_branch_merged_after_main_had_moved_is_tested_in_full(push, repo, github):
    """Its run saw GitHub's merge with the `main` of then."""
    git(repo.folder, "switch", "-q", "-c", "branch")
    repo.write("erudition/a.py", "a = 2\n")
    repo.commit("change")
    git(repo.folder, "switch", "-q", "-c", "merged-by-github", "main")
    git(repo.folder, "merge", "-q", "--no-ff", "-m", "merge", "branch")
    tested = repo.tree
    git(repo.folder, "switch", "-q", "main")
    repo.write("erudition/b.py", "b = 1\n")
    repo.commit("another merge")
    repo.join()
    github.file(3, "tested", tested, FOUR)
    given, said = push(run(3, repo.name_of("HEAD^2")))
    assert given["asked"] == "everything" and "since `main` had moved" in said


def test_two_branches_merged_in_one_commit_are_tested_in_full(push, repo, github):
    """git can do it, GitHub's button doesn't: the second parent's run knows nothing of the third."""
    for name in ("one", "two"):
        git(repo.folder, "switch", "-q", "-c", name, "main")
        repo.write(f"erudition/{name}.py", "a = 1\n")
        repo.commit(name)
    git(repo.folder, "switch", "-q", "main")
    git(repo.folder, "merge", "-q", "--no-ff", "-m", "merge", "one", "two")
    github.file(3, "tested", repo.tree, FOUR)
    given, said = push(run(3, repo.name_of("HEAD^2")))
    assert given["asked"] == "everything" and said.startswith("What is checked out is no merge ")


@pytest.mark.parametrize("text", ["README.md", "erudition/a.py"])
def test_a_push_that_is_no_merge_or_holds_two_is_tested_in_full(look, push, repo, github, text):
    repo.write(text, "b\n")
    repo.commit("by hand")
    given, said = look("tests", "--event", "push", "--before", repo.start)
    assert (given["asked"], cells(given)) == ("everything", FOUR) and said.startswith("What is checked out is no merge ")
    repo.change({text: "c\n"})
    github.file(3, "tested", repo.tree, FOUR)
    given, said = push(run(3, repo.name_of("HEAD^2")), before=repo.start)
    assert (given["asked"], cells(given)) == ("everything", FOUR) and said == "This is no push of one merge, so everything runs.\n"


@pytest.fixture
def texts(repo, github):
    """A merge of texts, and the runs that GitHub knows on what was there before it."""
    repo.change({"README.md": "b\n", "specs/v1/plan.md": "b\n"})
    before = repo.name_of("HEAD^1")
    return lambda *runs, workflow="tests.yml": github.runs(workflow, before, *(run(4, before, workflow=workflow, **{"event": "push", **one}) for one in runs))


def test_a_merge_of_texts_alone_runs_the_tests_that_read_them_on_main_too(push, texts):
    texts({})
    given, said = push()
    assert (given["asked"], given["cells"], given["upgrades"], given["relied-on"]) == ("texts", "", "[]", "")
    assert said == "Only texts changed, so the tests that read them run.\n"


@pytest.mark.parametrize("before", [[], [{"conclusion": "failure"}], [{"conclusion": "cancelled"}], [{"event": "pull_request"}], [{"status": "in_progress", "conclusion": None}]],
                         ids=["none, as after a workflow's own merge", "red", "ended", "only its pull request's", "going on"])
def test_texts_on_top_of_code_that_no_run_on_main_tested_run_everything(push, texts, before):
    """Were one that goes on taken for green, the next texts after these would rely on these, however that one ended."""
    texts(*before)
    given, said = push()
    assert (given["asked"], cells(given)) == ("everything", FOUR)
    assert said == "Only texts changed, but no green run on `main` tested what was there before them, so everything runs.\n"


# A release, and the version.

def test_a_release_pull_request_runs_both_pythons_and_of_macos_the_upgrade_alone(look, repo):
    repo.change({"erudition/__init__.py": '__version__ = "1.1.0"\n'})
    given, _ = look("tests", "--event", "pull_request", "--head-ref", "release/1.1.0")
    assert (given["asked"], cells(given)) == ("everything", FOUR)
    assert json.loads(given["upgrades"]) == ["windows-latest", "ubuntu-latest", "macos-26-intel"]
    assert json.loads(given["shards"])["windows-latest"] == 6


@pytest.mark.parametrize("tested", [None, OF_A_PR], ids=["never", "in some cells"])
def test_a_push_that_changes_the_version_and_wasnt_tested_in_full_runs_everything_and_the_upgrade_on_macs(push, repo, github, tested):
    repo.change({"erudition/__init__.py": '__version__ = "1.1.0"\n'})
    github.file(3, "tested", repo.tree, tested or FOUR)
    given, _ = push(run(3, repo.name_of("HEAD^2"), conclusion="success" if tested else "failure"))
    assert (given["asked"], cells(given)) == ("everything", FOUR)
    assert json.loads(given["upgrades"]) == ["windows-latest", "ubuntu-latest", "macos-26-intel"]


def test_a_push_whose_changes_cant_be_read_runs_the_upgrade_on_macs_too(look, repo):
    given, _ = look("tests", "--event", "push", "--before", "0" * 40)
    assert json.loads(given["upgrades"])[-1] == "macos-26-intel"


def test_the_daily_run_has_the_macs_alone_and_asks_nobody(look):
    given, _ = look("tests", "--event", "schedule", "--only-macos", "true")
    assert (given["asked"], given["cells"], json.loads(given["upgrades"])) == ("everything", "macOS-3.11/6 macOS-3.15/6", ["macos-26-intel"])


# Speed.

def test_speed_is_measured_for_a_release_and_on_no_other_pull_request(look, repo):
    repo.change({"erudition/a.py": "a = 2\n"})
    assert look("speed", "--event", "pull_request", "--head-ref", "release/1.1.0")[0] == {"is-measured": "true"}
    assert look("speed", *ORDINARY[1:])[0] == {"is-measured": "false"}


def test_main_takes_over_what_a_release_was_measured_at(push, repo, github, merge):
    github.file(3, "measured", repo.tree, ["Windows-3.11", "Linux-3.15"])
    given, said = push(run(3, merge, workflow="speed.yml"), workflow="speed.yml", job="speed")
    assert given == {"is-measured": "false"} and said == f"{URL}/3 was green for these very files, so nothing is left.\n"


def test_a_green_run_of_speed_that_measured_nothing_is_no_measurement(push, github, merge):
    """An ordinary pull request's: green, and it hands in nothing."""
    github.answers["repos/o/r/actions/runs/3/artifacts?name=measured&per_page=100"] = {"artifacts": []}
    given, said = push(run(3, merge, workflow="speed.yml"), workflow="speed.yml", job="speed")
    assert given == {"is-measured": "true"} and said == "Run 3 handed in no `measured`, or GitHub keeps it no longer, so everything runs.\n"


def test_speed_that_was_measured_on_one_system_alone_is_measured_again_on_both(push, repo, github, merge):
    github.file(3, "measured", repo.tree, ["Linux-3.15"])
    assert push(run(3, merge, workflow="speed.yml"), workflow="speed.yml", job="speed")[0] == {"is-measured": "true"}


def test_speed_isnt_measured_for_texts(push, texts):
    texts({}, workflow="speed.yml")
    assert push(workflow="speed.yml", job="speed") == ({"is-measured": "false"}, "Only texts changed, so nothing is measured.\n")


# What the summary proves.

@pytest.fixture
def prove(script, repo, github, capsys):
    """What the last job of Tests says of a run, told what `look` said and how the jobs ended."""
    def _prove(asked: str, results: str, cells: str = "", upgrades: str = "[]", relied_on: str = "", event: str = "push", head_ref: str = "",
               only_macos: str = "") -> tuple[int, str]:
        code = script.main(["prove", "--repo", "o/r", "--event", event, "--head-ref", head_ref, "--before", repo.start, "--only-macos", only_macos, "--asked", asked,
                            "--cells", cells, "--upgrades", upgrades, "--relied-on", relied_on, "--results", results], github)
        return code, capsys.readouterr().out
    return _prove


RAN_ALL = "look=success test=success texts=skipped smoke=success upgrade=success walks=success moments=success"
RAN_THE_REST = "look=success test=success texts=skipped smoke=success upgrade=skipped walks=skipped moments=skipped"
RAN_NOTHING = "look=success test=skipped texts=skipped smoke=success upgrade=skipped walks=skipped moments=skipped"
RAN_TEXTS = "look=success test=skipped texts=success smoke=success upgrade=skipped walks=skipped moments=skipped"
RAN_ON_MACS = "look=success test=success texts=skipped smoke=skipped upgrade=success walks=skipped moments=success"
ON_BOTH, ON_THREE = '["windows-latest", "ubuntu-latest"]', '["windows-latest", "ubuntu-latest", "macos-26-intel"]'
WHOLE_PUSH = {"asked": "everything", "results": RAN_ALL, "cells": "Windows-3.11/6 Windows-3.15/6 Linux-3.11/3 Linux-3.15/3", "upgrades": ON_BOTH}
WHOLE_PULL = {"asked": "everything", "results": RAN_ALL, "cells": "Windows-3.11/10 Linux-3.11/3 Linux-3.15/3", "upgrades": ON_BOTH, "event": "pull_request"}


@pytest.mark.parametrize("said", [
    WHOLE_PUSH, WHOLE_PULL,
    {**WHOLE_PULL, "head_ref": "release/1.1.0", "cells": WHOLE_PUSH["cells"], "upgrades": ON_THREE},
    {"asked": "everything", "results": RAN_ON_MACS, "cells": "macOS-3.11/6 macOS-3.15/6", "upgrades": '["macos-26-intel"]', "event": "schedule", "only_macos": "true"},
    {"asked": "nothing", "results": RAN_NOTHING, "relied_on": "3"},
    {"asked": "the rest", "results": RAN_THE_REST, "cells": "Windows-3.15/6", "relied_on": "4"},
], ids=["a push", "a pull request", "a release", "the Macs", "nothing", "the rest"])
def test_what_ran_is_what_had_to(prove, repo, github, merge, said):
    github.took(3, "tested", repo.tree, FOUR)
    github.took(4, "tested", repo.tree, OF_A_PR, artifact=10)
    assert prove(**said) == (0, f"what ran is what had to ({said['asked']})\n")


@pytest.mark.parametrize("change, said, why", [
    ({}, {"asked": "nothing", "results": RAN_NOTHING, "relied_on": "5"}, "run 5 tested the tree " + "a" * 40),
    ({}, {"asked": "nothing", "results": RAN_NOTHING, "relied_on": "4"}, "nobody tested Windows-3.15"),
    ({}, {"asked": "nothing", "results": RAN_NOTHING, "relied_on": "6"}, "GitHub's answer couldn't be read"),
    ({}, {"asked": "nothing", "results": RAN_NOTHING, "relied_on": "7"}, "GitHub's answer couldn't be read"),
    ({}, {"asked": "nothing", "results": RAN_NOTHING, "relied_on": "3", "event": "pull_request"}, "only a push may leave out"),
    ({}, {"asked": "the rest", "results": RAN_THE_REST, "cells": "Windows-3.11/6 Windows-3.15/6", "relied_on": "4"}, "Windows-3.11 ran, though run 4 had tested it"),
    ({"erudition/__init__.py": "1"}, {"asked": "the rest", "results": RAN_THE_REST, "cells": "Windows-3.15/6", "relied_on": "4"}, "a push that changes the version"),
    ({"erudition/__init__.py": "1"}, WHOLE_PUSH, "everything is Windows-3.11 Windows-3.15 Linux-3.11 Linux-3.15 with upgrades on Windows, Linux, macOS"),
    ({}, {**WHOLE_PUSH, "cells": WHOLE_PULL["cells"]}, "everything is Windows-3.11 Windows-3.15 Linux-3.11 Linux-3.15 with upgrades on Windows, Linux, and"),
    ({}, {**WHOLE_PULL, "head_ref": "release/1.1.0"}, "everything is Windows-3.11 Windows-3.15 Linux-3.11 Linux-3.15 with upgrades on Windows, Linux, macOS"),
    ({}, {"asked": "texts", "results": RAN_TEXTS}, "more than texts changed"),
    ({}, {"asked": "nothing", "results": RAN_ON_MACS, "only_macos": "true", "relied_on": "3"}, "a run on macOS alone was asked for nothing"),
    ({}, {"asked": "", "results": "look=failure test=skipped texts=skipped smoke=skipped upgrade=skipped walks=skipped moments=skipped"}, "`look` said '', which is no answer"),
], ids=["another tree", "a cell that nobody tested", "no file", "no answer for the run", "a pull request", "a cell tested twice", "the rest of a release", "a release without the upgrade on Macs",
        "a push without a cell", "a release tested as an ordinary pull request", "code taken for texts", "the Macs left out", "no answer"])
def test_a_run_that_left_out_what_it_had_to_test_is_red_and_says_why(prove, repo, github, change, said, why):
    repo.change({"erudition/a.py": "a = 2\n", **change})
    github.took(3, "tested", repo.tree, FOUR)
    github.took(4, "tested", repo.tree, OF_A_PR, artifact=10)
    github.took(5, "tested", "a" * 40, FOUR, artifact=11)
    github.took(6, "tested", repo.tree, FOUR, artifact=12)
    github.answers["repos/o/r/actions/runs/6/artifacts?name=tested&per_page=100"] = OSError("no answer")
    github.took(7, "tested", repo.tree, FOUR, artifact=13)
    github.answers["repos/o/r/actions/runs/7"] = {"message": "Not Found"}
    code, told = prove(**said)
    assert code == 1 and [line for line in told.splitlines() if line.startswith(why)], told


@pytest.mark.parametrize("its", [{"conclusion": "failure"}, {"conclusion": "cancelled"}, {"status": "in_progress", "conclusion": None}, {"event": "push"},
                                 {"workflow": "speed.yml"}, {"source": "someone/r"}], ids=lambda its: str(next(reversed(its.values()))))
def test_what_was_taken_over_from_a_run_that_doesnt_count_is_red(prove, repo, github, merge, its):
    """`lint` and the wheel's build, which the file doesn't name, hold only when the whole run was green."""
    github.took(3, "tested", repo.tree, FOUR, **its)
    code, told = prove("nothing", RAN_NOTHING, relied_on="3")
    assert code == 1 and "run 3 is no green one of a pull request in this repo" in told


@pytest.mark.parametrize("asked, results", {"everything": RAN_ALL, "the rest": RAN_THE_REST, "nothing": RAN_NOTHING, "texts": RAN_TEXTS}.items())
def test_a_job_that_ended_otherwise_than_asked_makes_the_run_red(prove, repo, github, asked, results):
    repo.change({"README.md": "b\n"} if asked == "texts" else {"erudition/a.py": "a = 2\n"})
    github.took(4, "tested", repo.tree, OF_A_PR if asked == "the rest" else FOUR)
    said = {**WHOLE_PUSH, "asked": asked, "relied_on": "4"} if asked == "everything" else {
        "asked": asked, "relied_on": "4", "cells": "Windows-3.15/6" if asked == "the rest" else ""}
    assert prove(**{**said, "results": results})[0] == 0
    for job in results.split():
        name, ended = job.split("=")
        for other in {"success", "skipped", "failure", "cancelled"} - {ended}:
            code, told = prove(**{**said, "results": results.replace(job, f"{name}={other}")})
            assert code == 1 and f"{name}={other}" in told and "the jobs ended otherwise than asked" in told


def test_what_a_run_hands_in_is_what_the_next_one_reads(script, repo, github, merge, push):
    assert script.main(["hand-in", "--cells", WHOLE_PUSH["cells"]]) == 0
    github.file(3, "tested", "", [])
    github.answers["repos/o/r/actions/artifacts/9/zip"] = packed((repo.folder / "tested.json").read_text(encoding="utf-8"))
    assert push(run(3, merge))[0]["asked"] == "nothing"


def test_gh_is_asked_again_before_it_counts_as_no_answer(script, tmp_path, monkeypatch):
    """A script stands in for `gh`: it isn't on every machine that runs the tests, and it would ask GitHub."""
    (tmp_path / "gh.py").write_text("import pathlib, sys\nasked = pathlib.Path(__file__).with_name('asked')\nasked.open('a').write('x')\n"
                                    "if len(asked.read_text()) < int(pathlib.Path(__file__).with_name('from').read_text()):\n    raise SystemExit('gh: Bad Gateway (HTTP 502)')\n"
                                    "print(sys.argv[1:])\n", encoding="utf-8")
    monkeypatch.setattr(script, "GH", [sys.executable, str(tmp_path / "gh.py")])
    monkeypatch.setattr(script, "TRIES", (0.01, 0.01, None))
    (tmp_path / "from").write_text("3", encoding="utf-8")
    assert script.gh("repos/o/r").split() == b"['api', 'repos/o/r']".split()
    (tmp_path / "asked").unlink()
    (tmp_path / "from").write_text("9", encoding="utf-8")
    with pytest.raises(OSError, match="Bad Gateway"):
        script.gh("repos/o/r")
    assert (tmp_path / "asked").read_text(encoding="utf-8") == "xxx"
