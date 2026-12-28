"""Whether a scheduled run has anything new to test (`scripts/already_tested.py`), as the daily Mac run asks it. GitHub's answers are written down here,
with the fields that the script reads; `ask` stands in for the program `gh`."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HEAD, OTHER = "a" * 40, "b" * 40
RUNS = f"repos/o/r/actions/workflows/daily-mac.yml/runs?head_sha={HEAD}&per_page=100"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("already_tested", ROOT / "scripts" / "already_tested.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(number: int, sha: str = HEAD, status: str = "completed", conclusion: str | None = "success") -> dict:
    return {"id": number, "head_sha": sha, "status": status, "conclusion": conclusion, "html_url": f"https://github.com/o/r/actions/runs/{number}"}


def job(name: str, conclusion: str | None = "success") -> dict:
    return {"name": name, "conclusion": conclusion}


FULL = [job("anything new"), job("mac / test (macos-26-intel, 3.11, 1)"), job("mac / walks", "skipped"), job("mac / Tests summary")]
SKIPPED_THE_REST = [job("anything new"), job("mac", "skipped")]


@pytest.fixture
def look(script, tmp_path, monkeypatch, capsys):
    """What the job says, given GitHub's answers by address. One that is an error is raised."""
    def _look(runs: object, jobs: dict[int, object], event: str = "schedule") -> tuple[str, str]:
        answers = {RUNS: runs, **{f"repos/o/r/actions/runs/{number}/jobs?filter=latest&per_page=100": given for number, given in jobs.items()}}

        def ask(path: str) -> object:
            if isinstance(answers[path], Exception):
                raise answers[path]
            return answers[path]

        for name in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY"):
            (tmp_path / name).unlink(missing_ok=True)
            monkeypatch.setenv(name, str(tmp_path / name))
        assert script.main(["--workflow", "daily-mac.yml", "--last-job", "mac / Tests summary", "--repo", "o/r", "--sha", HEAD, "--event", event], ask) == 0
        said = (tmp_path / "GITHUB_STEP_SUMMARY").read_text(encoding="utf-8")
        assert said.strip() in capsys.readouterr().out
        return (tmp_path / "GITHUB_OUTPUT").read_text(encoding="utf-8"), said
    return _look


def test_nothing_runs_again_on_a_commit_whose_full_run_was_green(look):
    covered, said = look({"workflow_runs": [run(3), run(2), run(1, conclusion="failure")]}, {3: {"jobs": SKIPPED_THE_REST}, 2: {"jobs": FULL}})
    assert covered == "covered=true\n" and said.startswith("Nothing new: https://github.com/o/r/actions/runs/2 ")


@pytest.mark.parametrize("runs, jobs", [
    ([], {}),
    ([run(1, conclusion="failure")], {1: {"jobs": [*FULL[:-1], job("mac / Tests summary", "failure")]}}),
    ([run(1, conclusion="cancelled")], {1: {"jobs": [job("mac / test (macos-26-intel, 3.11, 1)", "cancelled"), job("mac / Tests summary", "failure")]}}),
    ([run(1, status="in_progress", conclusion=None)], {1: {"jobs": [job("mac / Tests summary", None)]}}),
    ([run(1, sha=OTHER)], {1: {"jobs": FULL}}),
    ([run(1)], {1: {"jobs": SKIPPED_THE_REST}}),
], ids=["none", "a red one", "one whose Mac was lost", "one going on", "another commit's", "one that skipped the rest"])
def test_a_commit_without_a_green_full_run_is_tested(look, runs, jobs):
    covered, said = look({"workflow_runs": runs}, jobs)
    assert covered == "covered=false\n" and said == "No full run on this commit was green, so everything runs.\n"


def test_one_started_by_hand_always_runs(look):
    assert look({"workflow_runs": [run(1)]}, {1: {"jobs": FULL}}, event="workflow_dispatch") == ("covered=false\n", "Started by hand, so everything runs.\n")


@pytest.mark.parametrize("runs, jobs", [
    (OSError("no answer"), {}),
    ({"message": "Not Found"}, {}),
    ([], {}),
    ({"workflow_runs": [{"id": 1}]}, {}),
    ({"workflow_runs": [run(1)]}, {1: OSError("no answer")}),
    ({"workflow_runs": [run(1)]}, {1: {"jobs": [{"name": "mac / Tests summary"}]}}),
], ids=["no answer", "an error's text", "a list", "a run without its fields", "no answer for the jobs", "a job without its fields"])
def test_an_answer_that_cant_be_read_runs_everything_and_says_so(look, runs, jobs):
    covered, said = look(runs, jobs)
    assert covered == "covered=false\n" and said.startswith("GitHub's answer couldn't be read (") and said.endswith("), so everything runs.\n")


@pytest.mark.parametrize("answer, why", [("print('{\"a\": 1}')", None), ("raise SystemExit('gh: Not Found (HTTP 404)')", "Not Found"), ("print('<html>')", "Expecting value")])
def test_gh_is_asked_and_its_failure_is_no_answer(script, tmp_path, monkeypatch, answer, why):
    """A script stands in for `gh`: it isn't on every machine that runs the tests, and it would ask GitHub."""
    import sys
    (tmp_path / "gh.py").write_text(answer, encoding="utf-8")
    monkeypatch.setattr(script, "GH", [sys.executable, str(tmp_path / "gh.py")])
    if why is None:
        assert script.gh("repos/o/r") == {"a": 1}
    else:
        with pytest.raises(script.UNREADABLE, match=why):
            script.gh("repos/o/r")
