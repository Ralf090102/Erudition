"""The workflow files: the properties actionlint can't check.

`release.yml` as text (v8 bug sweep). A group keeps one pending job, so publish and tag need groups of
their own, per version. The pulls fetch puts the dispatch input in a URL, so it runs only for a full
lowercase sha.

Then every workflow, parsed (v21/11): each job's rights, what its shell gets to see, and the pins. Each
rule is a function from a file's text to what breaks it, and is shown to catch a broken file."""

import importlib.util
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

GITHUB = Path(__file__).resolve().parent.parent / ".github"
WORKFLOW = GITHUB / "workflows" / "release.yml"


def _jobs() -> dict[str, str]:
    text = WORKFLOW.read_text(encoding="utf-8")
    body = text[text.index("\njobs:\n"):]
    parts = re.split(r"^  ([A-Za-z_-]+):\n", body, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def _group(job: str) -> str:
    groups = re.findall(r"^    concurrency:\n      group: (.+)$", _jobs()[job], flags=re.MULTILINE)
    assert len(groups) == 1, f"{job} has {len(groups)} concurrency groups"
    return groups[0].strip()


def test_publish_and_tag_concurrency_groups_are_per_version_and_differ():
    publish, tag = _group("publish"), _group("tag")
    for group in (publish, tag):
        assert "${{ needs.decide.outputs.version }}" in group
    assert publish != tag


def test_the_pulls_fetch_runs_only_for_a_full_lowercase_sha():
    decide = _jobs()["decide"]
    step = decide[decide.index("- name: Merged PR for the commit"):]
    step = step[:step.index("\n      - ", 1)]
    lines = [line.strip() for line in step.splitlines()]
    guard = lines.index('if [[ "$SHA" =~ ^[0-9a-f]{40}$ ]]; then')
    fetch = next(i for i, line in enumerate(lines) if line.startswith("gh api "))
    otherwise = lines.index("else", guard)
    assert guard < fetch < otherwise
    assert lines[otherwise + 1] == "echo '[]' > \"$RUNNER_TEMP/pulls.json\""
    assert "if:" not in step  # the fetch runs for a dispatch as well as a workflow_run


def test_decide_reads_mains_runs_and_its_own_run_id():
    """`released_from` is `none` only while the release merge's runs are pending, which needs main's runs
    and this run's id (to leave itself out)."""
    decide = _jobs()["decide"]
    assert "      actions: read\n" in decide
    step = decide[decide.index("- name: Merged PR for the commit"):]
    step = step[:step.index("\n      - ", 1)]
    lines = [line.strip() for line in step.splitlines()]
    assert ('gh api "repos/$REPO/actions/runs?branch=main&per_page=100" > "$RUNNER_TEMP/runs.json" '
            '|| : > "$RUNNER_TEMP/runs.json"') in lines
    assert "RUN_ID: ${{ github.run_id }}" in decide
    assert decide.rstrip().endswith('--pulls "$RUNNER_TEMP/pulls.json" --runs "$RUNNER_TEMP/runs.json" --run-id "$RUN_ID"')


def test_each_release_run_names_its_commit_in_its_title():
    """A workflow_run's head_sha is main's tip at its start, so the title is how a later run finds this one."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "\nrun-name: Release ${{ github.event.workflow_run.head_sha || inputs.sha }}\n" in text


# A reader for the YAML these files use. The dev group has no YAML package; anything else fails here.

def _flow(text: str):
    """A scalar, or a `[...]` or `{...}` on one line."""
    value, rest = _flow_value(text.strip())
    assert not rest, f"can't read {text!r}"
    return value


def _flow_value(text: str, inside: str = ""):
    if text[:1] in ("'", '"'):
        end = text.index(text[0], 1)
        return text[1:end], text[end + 1:].lstrip()
    if text[:1] in ("[", "{"):
        closing = {"[": "]", "{": "}"}[text[0]]
        items, rest = [], text[1:].lstrip()
        while not rest.startswith(closing):
            key = re.match(r"([\w-]+): +", rest) if closing == "}" else None
            assert (closing == "]") or key, f"can't read {text!r}"
            value, rest = _flow_value(rest[key.end():] if key else rest, ",]}")
            items.append((key[1], value) if key else value)
            rest = rest.removeprefix(",").lstrip()
        return (dict(items) if closing == "}" else items), rest[1:].lstrip()
    end = next((i for i, char in enumerate(text) if char in inside), len(text)) if inside else len(text)
    plain = text[:end].strip()
    assert plain[:1] not in ("&", "*", "!", "|", ">", "%", "@", "`"), f"can't read {text!r}"
    return {"true": True, "false": False}.get(plain, int(plain) if plain.isdigit() else plain), text[end:]


def _yaml(text: str):
    lines = [(len(line) - len(line.lstrip(" ")), line.strip(" ")) for line in text.split("\n")]
    assert "\t" not in text and "\r" not in text
    value, end = _block(lines, _next(lines, 0), 0)
    assert _next(lines, end) == len(lines), f"can't read line {end + 1}: {lines[end]}"
    return value


def _next(lines, at: int) -> int:
    while at < len(lines) and (not lines[at][1] or lines[at][1].startswith("#")):
        at += 1
    return at


def _block(lines, at: int, indent: int):
    """The mapping or list whose lines start at `indent`, and the line after it."""
    is_list = lines[at][1].startswith("- ")
    found: list | dict = [] if is_list else {}
    while at < len(lines) and lines[at][0] == indent and lines[at][1].startswith("- ") == is_list:
        text = lines[at][1]
        if is_list:
            item = text[2:].lstrip()
            if re.match(r"[\w-]+:( |$)", item):
                inner = indent + len(text) - len(item)
                lines[at] = (inner, item)
                value, at = _block(lines, at, inner)
            else:
                value, at = _flow(_uncommented(item)), at + 1
            found.append(value)
        else:
            key = re.match(r"([\w-]+):( +|$)", text)
            assert key and key[1] not in found, f"can't read line {at + 1}: {text}"
            found[key[1]], at = _value(lines, at, indent, _uncommented(text[key.end():]))
        at = _next(lines, at)
    assert at == len(lines) or lines[at][0] <= indent, f"can't read line {at + 1}: {lines[at]}"
    return found, at


def _value(lines, at: int, indent: int, text: str):
    if text in ("|", ">-"):
        end = at + 1
        while end < len(lines) and (not lines[end][1] or lines[end][0] > indent):
            end += 1
        body = lines[at + 1:end]
        margin = min(depth for depth, line in body if line)
        whole = [" " * (depth - margin) + line if line else "" for depth, line in body]
        return ("\n".join(whole).rstrip("\n") + "\n" if text == "|" else " ".join(line for line in whole if line)), end
    if text:
        return _flow(text), at + 1
    child = _next(lines, at + 1)
    if child < len(lines) and (lines[child][0] > indent or lines[child][0] == indent and lines[child][1].startswith("- ")):
        return _block(lines, child, lines[child][0])
    return None, at + 1


def _uncommented(text: str) -> str:
    return "" if text.startswith("#") else re.sub(r" +#.*$", "", text) if text[:1] not in ("'", '"') else text


WORKFLOWS = sorted((GITHUB / "workflows").glob("*.yml"))


def _read(name: str) -> str:
    return (GITHUB / "workflows" / f"{name}.yml").read_text(encoding="utf-8")


def _steps(job: dict) -> list[dict]:
    return job.get("steps", [])


READ = {"contents": "read"}
MAY_MERGE = {"contents": "write", "pull-requests": "write"}
RIGHTS = {
    "dependencies": {"auto-merge-off": MAY_MERGE, "judge": {"contents": "read", "pull-requests": "read"}, "act": MAY_MERGE},
    "mutation": {"mutmut": READ},
    "release": {"decide": {"contents": "read", "pull-requests": "read", "actions": "read"}, "build": READ,
                "publish": {"id-token": "write"}, "tag": {"contents": "write"}},
    "tests": dict.fromkeys(["release-check", "test", "tests-summary", "smoke", "lint", "bootstrap-smoke", "locked"], READ),
}


def rights(text: str) -> dict[str, dict | None]:
    """Each job's token. None: what the repository's setting gives, which no file shows."""
    workflow = _yaml(text)
    return {name: job.get("permissions", workflow.get("permissions")) for name, job in workflow["jobs"].items()}


def writers_with_code(text: str) -> list[str]:
    """Jobs whose token can write and that get a copy of the repository or of a PR."""
    given = rights(text)
    fetches = re.compile(r"(^|[\s;&|(])git |\bgh (pr checkout|repo clone|run download)\b|/(tarball|zipball)/")
    return [name for name, job in _yaml(text)["jobs"].items()
            if (given[name] is None or "write" in str(given[name]))
            and any("actions/checkout" in step.get("uses", "") or fetches.search(step.get("run", "")) for step in _steps(job))]


def shell_gets_text(text: str) -> list[str]:
    """Expressions pasted into a shell script. Only the matrix's own values may be; the rest goes through `env:`."""
    return [found for job in _yaml(text)["jobs"].values() for step in _steps(job)
            for found in re.findall(r"\$\{\{\s*(.*?)\s*\}\}", step.get("run", ""), flags=re.DOTALL)
            if not re.fullmatch(r"matrix\.[a-z-]+|env\.SHARDS", found)]


def unpinned(text: str) -> list[str]:
    """Actions that aren't pinned to a full commit with the version beside it."""
    used = [step["uses"] for job in _yaml(text)["jobs"].values() for step in _steps(job) if "uses" in step]
    used += [job["uses"] for job in _yaml(text)["jobs"].values() if "uses" in job]
    pinned = re.findall(r"^ *(?:- )?uses: ([\w./-]+@[0-9a-f]{40}) # v\d+\.\d+\.\d+$", text, flags=re.MULTILINE)
    return [action for action in used if action not in pinned]


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.stem)
def test_each_job_has_only_the_rights_listed_here(path):
    assert rights(path.read_text(encoding="utf-8")) == RIGHTS[path.stem]


@pytest.mark.parametrize("rule", [writers_with_code, shell_gets_text, unpinned], ids=lambda rule: rule.__name__)
@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.stem)
def test_no_workflow_breaks_a_rule(path, rule):
    assert rule(path.read_text(encoding="utf-8")) == []


def test_every_workflow_is_in_the_list_of_rights():
    assert {path.stem for path in WORKFLOWS} == set(RIGHTS)


GOOD = """on: push
permissions:
  contents: read
jobs:
  one:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0
      - run: echo "$TITLE"
        env:
          TITLE: ${{ github.event.pull_request.title }}
"""


@pytest.mark.parametrize("rule, before, after", [
    (writers_with_code, "contents: read", "contents: write"),
    (writers_with_code, "permissions:\n  contents: read\n", ""),
    (writers_with_code, "    runs-on", "    permissions: write-all\n    runs-on"),
    (shell_gets_text, 'echo "$TITLE"', 'echo "${{ github.event.pull_request.title }}"'),
    (shell_gets_text, 'echo "$TITLE"', "echo ${{ github.head_ref }}"),
    (shell_gets_text, 'echo "$TITLE"', "|\n          echo\n          echo ${{\n            github.head_ref }}"),
    (shell_gets_text, 'echo "$TITLE"', "echo ${{ env.TITLE }}"),
    (unpinned, "11d5960a326750d5838078e36cf38b85af677262 # v4.4.0", "v4.4.0"),
    (unpinned, " # v4.4.0", ""),
    (unpinned, " # v4.4.0", " # v4"),
    (unpinned, "11d5960a326750d5838078e36cf38b85af677262", "11d5960"),
    (unpinned, "11d5960a326750d5838078e36cf38b85af677262", "main"),
])
def test_each_rule_catches_a_file_that_breaks_it(rule, before, after):
    assert rule(GOOD) == []
    assert before in GOOD
    assert rule(GOOD.replace(before, after, 1)) != []


def test_a_pr_fetched_into_a_job_that_can_write_is_caught():
    for command in ("git fetch origin x", "cd x && git clone y", "gh pr checkout 7", "gh api repos/o/r/tarball/x"):
        text = GOOD.replace("contents: read", "contents: write").replace("uses: actions/checkout@", "uses: actions/cache@")
        assert writers_with_code(text) == []
        assert writers_with_code(text.replace('run: echo "$TITLE"', f"run: {command}")) == ["one"]


DEPENDENCIES = GITHUB / "workflows" / "dependencies.yml"


@pytest.fixture(scope="module")
def dependencies() -> dict:
    return _yaml(DEPENDENCIES.read_text(encoding="utf-8"))


def _step(job: dict, name: str) -> dict:
    return next(step for step in _steps(job) if step.get("name") == name)


def test_the_dependency_workflow_is_main_s_copy_at_each_new_commit_of_a_pr(dependencies):
    assert dependencies["on"] == {
        "pull_request_target": {"types": ["opened", "synchronize", "reopened"], "branches": ["main"]}}
    assert dependencies["permissions"] == {}
    [checkout] = [step for job in dependencies["jobs"].values() for step in _steps(job) if "uses" in step]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"fetch-depth": 0, "persist-credentials": False}


def test_the_dependency_workflow_acts_on_dependabot_s_prs_from_this_repository_only(dependencies):
    assert dependencies["env"]["BY_DEPENDABOT"] == (
        "${{ github.event.pull_request.user.login == 'dependabot[bot]' "
        "&& github.event.pull_request.head.repo.full_name == github.repository }}")
    for job in dependencies["jobs"].values():
        for step in _steps(job):
            assert step["if"] == "env.BY_DEPENDABOT == 'true'"


def test_no_job_of_the_dependency_workflow_is_skipped_on_another_pr(dependencies):
    """A skipped job leaves a check run that isn't success, and the merge gate needs every one green."""
    assert {name: job.get("if") for name, job in dependencies["jobs"].items()} == {
        "auto-merge-off": None, "judge": None, "act": "${{ !cancelled() }}"}


def test_auto_merge_is_off_before_anything_can_turn_it_on(dependencies):
    jobs = dependencies["jobs"]
    assert "needs" not in jobs["auto-merge-off"]
    assert jobs["act"]["needs"] == ["auto-merge-off", "judge"]
    assert jobs["act"]["env"]["VERDICT"] == (
        "${{ needs.auto-merge-off.result == 'success' && needs.judge.outputs.verdict || 'wait' }}")
    assert dependencies["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
    assert dependencies["concurrency"] == {
        "group": "dependencies-${{ github.event.pull_request.number }}", "cancel-in-progress": True}


@pytest.fixture
def shell(tmp_path, tmp_path_factory, dependencies):
    """Runs one step's script with a `gh` that plays the given answers, one a call, and notes each call.
    `PATH` holds that stand-in and nothing else, so no real program can be reached by name."""
    if os.name == "nt":
        pytest.skip("the steps run on Linux")
    assert Path.home().is_relative_to(tmp_path_factory.getbasetemp())
    programs = tmp_path / "bin"
    programs.mkdir()

    def run(job: str, name: str, answers: list[tuple[str, int]], **env: str) -> tuple[int, str, list[str]]:
        (tmp_path / "answers").write_text("".join(f"{text}|{code}\n" for text, code in answers), encoding="utf-8")
        (tmp_path / "calls").write_text("", encoding="utf-8")
        for program, body in (("sleep", "exit 0\n"), ("gh", (
                'echo "$*" >> "$CALLS"\n'
                'case "$*" in *--body-file*) while IFS= read -r line || [ -n "$line" ]; do echo "< $line" >> "$CALLS"; done;; esac\n'
                'n=0; while read -r _; do n=$((n+1)); done < "$COUNT"; echo x >> "$COUNT"\n'
                'i=0; while IFS="|" read -r text code; do\n'
                '  if [ "$i" = "$n" ]; then [ -z "$text" ] || echo "$text"; exit "$code"; fi; i=$((i+1))\n'
                'done < "$ANSWERS"\nexit 99\n'))):
            path = programs / program
            path.write_text("#!/bin/bash\n" + body, encoding="utf-8")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        (tmp_path / "count").write_text("", encoding="utf-8")
        script = _step(dependencies["jobs"][job], name)["run"]
        result = subprocess.run(
            ["/bin/bash", "-e", "-c", script], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
            timeout=30, check=False,
            env={"PATH": str(programs), "PR": "7", "REPO": "o/r", "HEAD_SHA": "a" * 40, "ANSWERS": str(tmp_path / "answers"),
                 "CALLS": str(tmp_path / "calls"), "COUNT": str(tmp_path / "count"), **env})
        return result.returncode, result.stdout, (tmp_path / "calls").read_text(encoding="utf-8").splitlines()

    return run


ASKED = "pr view 7 --repo o/r --json autoMergeRequest --jq .autoMergeRequest == null"
OFF = "pr merge 7 --repo o/r --disable-auto"


@pytest.mark.parametrize("answers, code, calls", [
    ([("true", 0)], 0, [ASKED]),
    ([("false", 0), ("", 0), ("true", 0)], 0, [ASKED, OFF, ASKED]),
    ([("", 1), ("", 1), ("false", 0), ("", 0), ("true", 0)], 0, [ASKED, OFF, ASKED, OFF, ASKED]),
    ([("false", 0), ("", 1)] * 5, 1, [ASKED, OFF] * 5),
])
def test_turning_auto_merge_off_succeeds_only_when_github_says_it_is_off(shell, answers, code, calls):
    result, _, asked = shell("auto-merge-off", "Turn auto-merge off until this commit is judged", answers)
    assert (result, asked) == (code, calls)


ON = f"pr merge 7 --repo o/r --auto --merge --match-head-commit {'a' * 40}"
SAID = "pr comment 7 --repo o/r --edit-last --create-if-none --body-file -"
ACT = "Merge once the required checks are green, or say why not"


def test_a_pr_that_passed_is_merged_on_green_at_the_commit_that_was_judged(shell):
    assert shell("act", ACT, [("", 0)], VERDICT="merge", COMMENT="") == (0, "", [ON])


def test_a_pr_that_waits_gets_the_reasons_as_they_are(shell):
    comment = "Checked at x\n\n- `a` $(touch pwned) `touch pwned`"
    code, _, calls = shell("act", ACT, [("", 0)], VERDICT="wait", COMMENT=comment)
    assert (code, calls) == (0, [SAID, "< Checked at x", "< ", "< - `a` $(touch pwned) `touch pwned`"])


def test_a_pr_that_github_wont_merge_by_itself_says_so(shell):
    code, _, calls = shell("act", ACT, [("", 1), ("", 0)], VERDICT="merge", COMMENT="")
    assert (code, calls[:2]) == (0, [ON, SAID])
    assert calls[2].startswith("< Checked at aaaaaaaaaaaa: every update passed, but GitHub refused to turn auto-merge on")


@pytest.mark.parametrize("verdict", ["wait", ""])
def test_a_check_that_didnt_finish_says_so(shell, verdict):
    code, _, calls = shell("act", ACT, [("", 0)], VERDICT=verdict, COMMENT="")
    assert (code, calls[0]) == (0, SAID)
    assert calls[1].startswith("< Checked at aaaaaaaaaaaa: the check didn't finish")


def test_dependabot_opens_small_updates_together_and_none_in_its_first_week():
    config = _yaml((GITHUB / "dependabot.yml").read_text(encoding="utf-8"))
    each = {"directory": "/", "schedule": {"interval": "weekly"}, "cooldown": {"default-days": 7},
            "open-pull-requests-limit": 5, "groups": {"small": {"patterns": ["*"], "update-types": ["minor", "patch"]}}}
    assert config == {"version": 2, "updates": [
        {"package-ecosystem": "uv", "versioning-strategy": "lockfile-only", **each},
        {"package-ecosystem": "github-actions", **each}]}


def test_the_job_from_the_lock_runs_on_the_oldest_python_and_the_summary_needs_it():
    jobs = _yaml(_read("tests"))["jobs"]
    locked, summary = jobs["locked"], jobs["tests-summary"]
    [python] = [step["with"]["python-version"] for step in _steps(locked) if "setup-python" in step.get("uses", "")]
    project = (GITHUB.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert f'requires-python = ">={python}"' in project
    assert locked["env"] == {"UV_PYTHON": python}
    runs = [step["run"] for step in _steps(locked) if "run" in step]
    assert runs[0] == "uv sync --locked"
    assert runs[-1].startswith("uv run --no-sync pytest ")
    assert summary["needs"] == ["test", "smoke", "locked"]
    passed = _step(summary, "Every test and smoke job passed")
    assert passed["env"]["RESULTS"] == " ".join(f"${{{{ needs.{job}.result }}}}" for job in summary["needs"])
    assert passed["run"] == 'test "$RESULTS" = "success success success"'


def test_the_names_that_main_requires_are_jobs_of_the_tests_workflow():
    spec = importlib.util.spec_from_file_location("dependency_check", GITHUB.parent / "scripts" / "dependency_check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    workflow = _yaml(_read("tests"))
    assert (workflow["name"], _yaml(_read("release"))["name"]) == ("Tests", "Release")
    jobs = {job.get("name", name): job for name, job in workflow["jobs"].items()}
    for name in check.REQUIRED_CHECKS:
        job, _, cell = name.partition(" (")
        assert name in jobs or cell.removesuffix(")") in jobs[job]["strategy"]["matrix"]["os"]
