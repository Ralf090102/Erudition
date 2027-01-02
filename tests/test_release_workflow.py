"""The workflow files: the properties actionlint can't check.

`release.yml` as text (v8 bug sweep). A group keeps one pending job, so publish and tag need groups of
their own, per version. The pulls fetch puts the dispatch input in a URL, so it runs only for a full
lowercase sha.

Then every workflow, parsed (v21/11): each job's rights, what its shell gets to see, and the pins. Each
rule is a function from a file's text to what breaks it, and is shown to catch a broken file."""

import importlib.util
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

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


def test_a_commit_is_judged_by_mains_rules():
    """With its own copy of them, a commit that never came to main could let itself through at a dispatch."""
    [checkout] = [step for step in _steps(_yaml(_read("release"))["jobs"]["decide"]) if step.get("uses", "").startswith("actions/checkout@")]
    assert (checkout["with"]["ref"], str(checkout["with"]["fetch-depth"])) == ("main", "0")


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


# What GitHub makes of the expressions in them, as far as these files use them.

SAYS = {"startsWith": lambda text, start: (text or "").lower().startswith(start.lower()), "fromJSON": json.loads, "cancelled": lambda: False}


def _said(expression: str, facts: dict[str, object]) -> object:
    """`&&` and `||` hand on one of their values, as Python's `and` and `or`. A name that `facts` lacks is an error here,
    where GitHub would take it for null."""
    def in_python(part: re.Match[str]) -> str:
        if part["text"]:
            return repr(part["text"][1:-1].replace("''", "'"))
        if part["name"]:
            return f"facts[{part['name']!r}]"
        return {"&&": " and ", "||": " or ", "!": " not "}[part["sign"]]

    parts = r"(?P<text>'(?:[^']|'')*')|(?P<name>[A-Za-z_][\w-]*(?:\.[\w-]+)+)|(?P<sign>&&|\|\||!(?!=))"
    return eval(re.sub(parts, in_python, expression.strip()), {**SAYS, "facts": facts})  # noqa: S307


def _filled(value: object, facts: dict[str, object]) -> object:
    """A value of the file with its expressions worked out."""
    if not isinstance(value, str):
        return value
    if whole := re.fullmatch(r"\$\{\{((?:(?!\}\}).)*)\}\}", value.strip()):
        return _said(whole[1], facts)
    return re.sub(r"\$\{\{(.*?)\}\}", lambda found: str(_said(found[1], facts) or ""), value)


def _cells(job: dict, facts: dict[str, object]) -> list[dict[str, object]]:
    whole = _filled(job.get("strategy", {}).get("matrix", {}), facts)
    if "include" in whole:
        assert whole.keys() == {"include"}
        return whole["include"]
    matrix = {axis: _filled(values, facts) for axis, values in whole.items()}
    return [dict(zip(matrix, cell, strict=True)) for cell in itertools.product(*matrix.values())]


def runs(name: str, facts: dict[str, object]) -> list[str]:
    """The jobs of a workflow that run, under the names that GitHub shows."""
    shown = []
    for key, job in _yaml(_read(name))["jobs"].items():
        condition = job.get("if", True)
        if not (_said(re.sub(r"^\$\{\{(.*)\}\}$", r"\1", condition), facts) if isinstance(condition, str) else condition):
            continue
        for cell in _cells(job, facts):
            given = _filled(job["name"], {**facts, **{f"matrix.{axis}": value for axis, value in cell.items()}}) if "name" in job else None
            shown.append(str(given) if given else f"{key} ({', '.join(map(str, cell.values()))})" if cell else key)
    return shown


WORKFLOWS = sorted((GITHUB / "workflows").glob("*.yml"))


def _read(name: str) -> str:
    return (GITHUB / "workflows" / f"{name}.yml").read_text(encoding="utf-8")


def _steps(job: dict) -> list[dict]:
    return job.get("steps", [])


READ = {"contents": "read"}
READ_RUNS = {"contents": "read", "actions": "read"}
MAIN_ONLY = {"ref": "main", "persist-credentials": False}
RIGHTS = {
    "daily-mac": {**dict.fromkeys(["look", "mac"], READ_RUNS), "report": {**READ_RUNS, "issues": "write"}},
    "dependencies": {"judge": {"contents": "read", "pull-requests": "read", "checks": "read"},
                     "act": {"contents": "write", "pull-requests": "write"}},
    "moments": {"look": READ_RUNS, "played": READ, "moments": READ},
    "mutation": {"mutmut": READ},
    "new-tests": {"report": READ},
    "release": {"decide": {"contents": "read", "pull-requests": "read", "actions": "read"}, "build": READ,
                "publish": {"id-token": "write"}, "tag": {"contents": "write"}, "macs": {"actions": "write"}},
    "speed": {"look": READ_RUNS, "measure": READ, "speed": READ},
    "stalls": {"look": READ_RUNS, "stalled": READ, "stalls": READ},
    "tests": {**dict.fromkeys(["look", "tests-summary"], READ_RUNS),
              **dict.fromkeys(["release-check", "test", "texts", "smoke", "lint", "bootstrap-smoke", "upgrade", "walks", "moments"], READ)},
}


def rights(text: str) -> dict[str, dict | None]:
    """Each job's token. None: what the repository's setting gives, which no file shows."""
    workflow = _yaml(text)
    return {name: job.get("permissions", workflow.get("permissions")) for name, job in workflow["jobs"].items()}


def writers_with_code(text: str) -> list[str]:
    """Jobs whose token can write and that may hold other code than main's: a checkout of anything but `main`
    alone, or a fetch in the shell."""
    given = rights(text)
    fetches = re.compile(r"(^|[\s;&|(])git |\bgh (pr checkout|repo clone|run download)\b|/(tarball|zipball)/")
    return [name for name, job in _yaml(text)["jobs"].items()
            if (given[name] is None or "write" in str(given[name]))
            and any("actions/checkout" in step.get("uses", "") and step.get("with") != MAIN_ONLY
                    or fetches.search(step.get("run", "")) for step in _steps(job))]


def shell_gets_text(text: str) -> list[str]:
    """Expressions pasted into a shell script. Only the matrix's own values may be; the rest goes through `env:`."""
    return [found for job in _yaml(text)["jobs"].values() for step in _steps(job)
            for found in re.findall(r"\$\{\{\s*(.*?)\s*\}\}", step.get("run", ""), flags=re.DOTALL)
            if not re.fullmatch(r"matrix\.[a-z-]+|env\.SHARDS", found)]


def unpinned(text: str) -> list[str]:
    """Actions that aren't pinned to a full commit with the version beside it. A file of this repo is of the same commit."""
    used = [step["uses"] for job in _yaml(text)["jobs"].values() for step in _steps(job) if "uses" in step]
    used += [job["uses"] for job in _yaml(text)["jobs"].values() if "uses" in job]
    pinned = re.findall(r"^ *(?:- )?uses: ([\w./-]+@[0-9a-f]{40}) # v\d+\.\d+\.\d+$", text, flags=re.MULTILINE)
    return [action for action in used if action not in pinned and not action.startswith("./")]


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
    (unpinned, "    runs-on: ubuntu-latest\n", "    uses: someone/else/.github/workflows/tests.yml@main\n"),
])
def test_each_rule_catches_a_file_that_breaks_it(rule, before, after):
    assert rule(GOOD) == []
    assert before in GOOD
    assert rule(GOOD.replace(before, after, 1)) != []


@pytest.mark.parametrize("inputs, caught", [
    ("ref: main\n          persist-credentials: false", []),
    ("ref: main", ["one"]),
    ("ref: main\n          persist-credentials: false\n          fetch-depth: 0", ["one"]),
    ("ref: main\n          persist-credentials: false\n          repository: ${{ github.event.pull_request.head.repo.full_name }}", ["one"]),
    ("ref: ${{ github.event.pull_request.head.sha }}\n          persist-credentials: false", ["one"]),
])
def test_a_job_that_can_write_may_check_out_main_and_nothing_else(inputs, caught):
    text = GOOD.replace("contents: read", "contents: write").replace("# v4.4.0\n", f"# v4.4.0\n        with:\n          {inputs}\n")
    assert writers_with_code(text) == caught


def test_a_pr_fetched_into_a_job_that_can_write_is_caught():
    for command in ("git fetch origin x", "cd x && git clone y", "gh pr checkout 7", "gh api repos/o/r/tarball/x"):
        text = GOOD.replace("contents: read", "contents: write").replace("uses: actions/checkout@", "uses: actions/cache@")
        assert writers_with_code(text) == []
        assert writers_with_code(text.replace('run: echo "$TITLE"', f"run: {command}")) == ["one"]


@pytest.fixture(scope="module")
def dependencies() -> dict:
    return _yaml(_read("dependencies"))


def _step(job: dict, name: str) -> dict:
    return next(step for step in _steps(job) if step.get("name") == name)


def test_the_dependency_workflow_runs_main_s_copy_once_a_day_and_by_hand(dependencies):
    assert dependencies["on"] == {"schedule": [{"cron": "23 5 * * *"}], "workflow_dispatch": None}
    assert dependencies["permissions"] == {}
    judge, act = dependencies["jobs"]["judge"], dependencies["jobs"]["act"]
    assert judge["if"] == "github.ref == 'refs/heads/main'"
    assert act["needs"] == "judge" and "if" not in act
    assert _steps(judge)[0]["with"] == {"ref": "main", "fetch-depth": 0, "persist-credentials": False}
    assert _steps(act)[0]["with"] == MAIN_ONLY


def test_two_runs_of_the_dependency_workflow_never_overlap(dependencies):
    """The second one reads the comments of the first, and judges against the main that it left."""
    assert dependencies["concurrency"] == {"group": "dependencies", "cancel-in-progress": False}


def test_the_second_job_acts_on_what_the_first_one_judged(dependencies):
    judge, act = dependencies["jobs"]["judge"], dependencies["jobs"]["act"]
    script = "python3 scripts/dependency_check.py"
    assert judge["outputs"] == {"plan": "${{ steps.judge.outputs.plan }}"}
    [judging], [acting] = ([step for step in _steps(job) if "run" in step] for job in (judge, act))
    assert (judging["id"], judging["run"]) == ("judge", f'{script} judge --repo "$GITHUB_REPOSITORY"')
    assert judging["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert acting["run"] == f'{script} act --repo "$GITHUB_REPOSITORY"'
    assert acting["env"] == {"GH_TOKEN": "${{ github.token }}", "PLAN": "${{ needs.judge.outputs.plan }}"}


def test_no_workflow_starts_on_an_event_that_gives_a_pr_from_outside_a_token_that_can_write():
    for path in WORKFLOWS:
        assert "pull_request_target" not in _yaml(path.read_text(encoding="utf-8"))["on"]


def test_dependabot_opens_small_updates_together_and_none_in_its_first_week():
    config = _yaml((GITHUB / "dependabot.yml").read_text(encoding="utf-8"))
    each = {"directory": "/", "schedule": {"interval": "weekly"}, "cooldown": {"default-days": 7}, "open-pull-requests-limit": 5}
    small = {"update-types": ["minor", "patch"]}
    assert config == {"version": 2, "updates": [
        {"package-ecosystem": "uv", "versioning-strategy": "lockfile-only", **each, "groups": {
            "no-publisher": {"patterns": ["ruff", "mypy", "hypothesis", "pytest-split", "pytest-timeout"], **small},
            "small": {"patterns": ["*"], **small}}},
        {"package-ecosystem": "github-actions", **each, "groups": {"small": {"patterns": ["*"], **small}}}]}


def test_the_packages_without_a_publisher_are_ones_this_repo_asks_for():
    """Dependabot groups by name, so a name with a slip in it, or one that left, would go unnoticed."""
    config = _yaml((GITHUB / "dependabot.yml").read_text(encoding="utf-8"))
    project = (GITHUB.parent / "pyproject.toml").read_text(encoding="utf-8")
    for name in config["updates"][0]["groups"]["no-publisher"]["patterns"]:
        assert f'"{name}>=' in project, name


NOT_DAILY = "${{ !inputs.only-macos }}"


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, GITHUB.parent / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ASKS = _script("what_to_test")


def _event(name: str, *answer: object, head_ref: str = "", only_macos: bool | None = None) -> dict[str, object]:
    """What GitHub knows of a run, and what its job `look` hands on: `answer`, or everything."""
    given = SimpleNamespace(event=name, head_ref=head_ref, only_macos=bool(only_macos), before="0" * 40)
    said = ASKS.Answer(*answer) if answer else ASKS.everything(given)
    return {"github.event_name": name, "github.head_ref": head_ref, "github.sha": "a" * 40, "github.event.pull_request.number": 7 if head_ref else None,
            "inputs.only-macos": only_macos, **{f"needs.look.outputs.{one}": value for one, value in ASKS.for_the_jobs(said, given).items()}}


FOUR = ("Windows-3.11", "Windows-3.15", "Linux-3.11", "Linux-3.15")
EVENTS = {
    "an ordinary PR": _event("pull_request", head_ref="fix/a-thing"),
    "a PR of texts": _event("pull_request", "texts", "", head_ref="fix/a-text"),
    "a release PR": _event("pull_request", head_ref="release/1.0.0"),
    "a push to main": _event("push", "everything", "", FOUR, ("Windows", "Linux")),
    "a push of a version that nobody tested": _event("push", "everything", "", FOUR, ("Windows", "Linux", "macOS")),
    "an ordinary PR's merge": _event("push", "the rest", "", ("Windows-3.15",)),
    "a release PR's merge": _event("push", "nothing", ""),
    "a merge of texts": _event("push", "texts", ""),
    "the daily Mac run": _event("schedule", only_macos=True),
    "the daily Mac run, by hand": _event("workflow_dispatch", only_macos=True),
}


def _shards(os: str, *pythons: str, of: int) -> list[str]:
    return [f"test ({os}, {python}, {shard})" for python in pythons for shard in range(1, of + 1)]


LINUX, BOTH = _shards("ubuntu-latest", "3.11", "3.15", of=3), ("windows-latest", "ubuntu-latest")
REPORT = ["look", *(f"smoke ({os})" for os in BOTH), "lint", "bootstrap-smoke", "Tests summary"]
"""What reports also when nothing is asked of it: all that `main` requires, but for the PR's own `release-check`."""
ALWAYS = [*REPORT, *LINUX, *(f"upgrade ({os})" for os in BOTH), *(f"walks ({what}, {part})" for what in ("teeth", "saved") for part in (1, 2))]


def _played(*those: tuple[str, str]) -> list[str]:
    return [f"moments ({SYSTEMS[one['os']]}, {one['which']}, {one['part']} of {one['parts']})" for one in ASKS.played_in(those)]


SYSTEMS = {"windows-latest": "Windows", "ubuntu-latest": "Linux", "macos-26-intel": "macOS"}
ON_MACS = [*_shards("macos-26-intel", "3.11", "3.15", of=6), "upgrade (macos-26-intel)", *_played(("macOS", "all"))]
PUSH = [*ALWAYS, *_shards("windows-latest", "3.11", "3.15", of=6), *_played(("Linux", "all"), ("Windows", "ends"))]
JOBS = {"an ordinary PR": [*ALWAYS, *_shards("windows-latest", "3.11", of=10), "release-check", *_played(("Linux", "all"), ("Windows", "ends"))],
        "a PR of texts": [*REPORT, "texts", "release-check"],
        "a release PR": [*ALWAYS, *_shards("windows-latest", "3.11", "3.15", of=6), *_played(("Linux", "all"), ("Windows", "all")), "upgrade (macos-26-intel)", "release-check"],
        "a push to main": PUSH,
        "a push of a version that nobody tested": [*PUSH, "upgrade (macos-26-intel)"],
        "an ordinary PR's merge": [*REPORT, *_shards("windows-latest", "3.15", of=6)],
        "a release PR's merge": REPORT,
        "a merge of texts": [*REPORT, "texts"],
        "the daily Mac run": ["look", *ON_MACS, "Tests summary"], "the daily Mac run, by hand": ["look", *ON_MACS, "Tests summary"]}


@pytest.mark.parametrize("event", EVENTS)
def test_each_event_runs_these_jobs_of_tests(event):
    """By the names that GitHub shows, which `main` requires and Dependabot's check reads."""
    assert sorted(runs("tests", EVENTS[event])) == sorted(JOBS[event])


@pytest.mark.parametrize("event", EVENTS)
def test_the_summary_wants_what_the_event_runs(event):
    """Its list of cells, how many shards each has, and how the jobs before it end."""
    facts, workflow = EVENTS[event], _yaml(_read("tests"))
    test, summary = workflow["jobs"]["test"], workflow["jobs"]["tests-summary"]
    shards = {}
    for cell in _cells(test, facts):
        said = _filled(test["env"]["SHARDS"], {**facts, **{f"matrix.{axis}": value for axis, value in cell.items()}})
        shards.setdefault(f"{SYSTEMS[cell['os']]}-{cell['python-version']}/{said}", []).append(cell["shard"])
    assert all(ran == list(range(1, int(cell.split("/")[1]) + 1)) for cell, ran in shards.items())
    assert sorted(_filled(summary["env"]["CELLS"], facts).split()) == sorted(shards)
    ended = {f"needs.{job}.result": "success" if any(name.split(" (")[0] == job for name in JOBS[event]) else "skipped" for job in summary["needs"]}
    results = _filled(_step(summary, "What ran is what had to")["env"]["RESULTS"], {**facts, **ended})
    assert results == (ASKS.ENDS_ON_MACS if facts["inputs.only-macos"] else ASKS.ENDS[facts["needs.look.outputs.asked"]])


def _given(run: str) -> dict[str, str]:
    """The options that a step gives a script, with the variable that each comes from."""
    return dict(re.findall(r'--([\w-]+)="\$(\w+)"', run))


def test_the_summary_proves_what_look_said_of_this_very_run():
    jobs = _yaml(_read("tests"))["jobs"]
    [checkout, asked], proved = _steps(jobs["look"]), _step(jobs["tests-summary"], "What ran is what had to")
    assert checkout["with"] == _steps(jobs["tests-summary"])[0]["with"] == {"fetch-depth": 2}, "without its parents a merge doesn't say what changed"
    assert asked["run"].startswith("python3 scripts/what_to_test.py tests ") and proved["run"].startswith("python3 scripts/what_to_test.py prove ")
    occasion = {"repo": "GITHUB_REPOSITORY", "event": "GITHUB_EVENT_NAME", "head-ref": "HEAD_REF", "before": "BEFORE", "only-macos": "ONLY_MACOS"}
    told = {"GH_TOKEN": "${{ github.token }}", "HEAD_REF": "${{ github.head_ref }}", "BEFORE": "${{ github.event.before }}", "ONLY_MACOS": "${{ inputs.only-macos }}"}
    assert (_given(asked["run"]), asked["env"]) == (occasion, told)
    said = {"asked": "ASKED", "upgrades": "UPGRADES", "relied-on": "RELIED_ON"}
    assert _given(proved["run"]) == {**occasion, **said, "cells": "CELLS", "results": "RESULTS"}
    results = " ".join(f"{job}=${{{{ needs.{job}.result }}}}" for job in jobs["tests-summary"]["needs"])
    assert proved["env"] == {**told, "RESULTS": results, **{name: f"${{{{ needs.look.outputs.{one} }}}}" for one, name in said.items()}}
    assert jobs["look"]["outputs"] == {one: f"${{{{ steps.look.outputs.{one} }}}}" for one in ASKS.for_the_jobs(ASKS.Answer("", ""), SimpleNamespace(event="push", only_macos=False, head_ref=""))}


@pytest.mark.parametrize("name", ["smoke", "lint", "bootstrap-smoke"])
def test_a_required_job_with_nothing_to_do_reports_and_does_nothing(name):
    """A required check that never comes holds a merge up for good, and GitHub takes one that was skipped for a passed one."""
    job = _yaml(_read("tests"))["jobs"][name]
    says_so, *works = _steps(job)
    assert (job["if"], job["needs"], says_so["if"]) == (NOT_DAILY, ["look"], "env.IS_ASKED != 'true'")
    assert works and all(step["if"].startswith("env.IS_ASKED == 'true'") and "||" not in step["if"] for step in works)
    asked = {event: _filled(job["env"]["IS_ASKED"], facts) for event, facts in EVENTS.items() if not facts["inputs.only-macos"]}
    whole = {event for event in asked if EVENTS[event]["needs.look.outputs.asked"] == "everything"}
    assert {event for event, is_asked in asked.items() if is_asked} == (whole | {"a PR of texts", "a merge of texts"} if name == "lint" else whole)
    for event, facts in EVENTS.items():
        machine = _filled(job["runs-on"], {**facts, "matrix.os": "windows-latest"})
        assert machine == ("windows-latest" if name == "smoke" and event in whole | {"the daily Mac run", "the daily Mac run, by hand"} else "ubuntu-latest")


def test_the_texts_job_runs_the_tests_that_carry_the_marker():
    texts = _yaml(_read("tests"))["jobs"]["texts"]
    assert _steps(texts)[-1]["run"].startswith("pytest -m texts ") and not any("if" in step or "continue-on-error" in step for step in _steps(texts))


COLLECTED = "tests/test_a.py::test_one\ntests/test_a.py::test_two\n\n2 tests collected in 0.1s\n"


def _log(*tests: str) -> str:
    return "".join(json.dumps({"$report_type": "TestReport", "nodeid": f"tests/test_a.py::{test}", "when": "setup"}) + "\n" for test in tests)


@pytest.mark.skipif(sys.platform == "win32", reason="the step runs on Ubuntu")
@pytest.mark.parametrize("cells, ran, why", [
    ("", {}, None),
    ("Linux-3.11/2", {"Linux-3.11-1": ["test_one"], "Linux-3.11-2": ["test_two"]}, None),
    ("Linux-3.11/2 Windows-3.15/1", {"Linux-3.11-1": ["test_one"], "Linux-3.11-2": ["test_two"], "Windows-3.15-1": ["test_one", "test_two"]}, None),
    ("Linux-3.11/2 Windows-3.15/1", {"Linux-3.11-1": ["test_one"], "Linux-3.11-2": ["test_two"]}, "cells: wanted 'Linux-3.11 Windows-3.15', uploaded 'Linux-3.11'"),
    ("", {"Linux-3.11-1": ["test_one", "test_two"]}, "cells: wanted '', uploaded 'Linux-3.11'"),
    ("Linux-3.11/2", {"Linux-3.11-1": ["test_one", "test_two"]}, "missing: Linux-3.11 shard 2's collected.txt"),
    ("Linux-3.11/2", {"Linux-3.11-1": ["test_one"], "Linux-3.11-2": ["test_one"]}, "missing: tests/test_a.py::test_two"),
], ids=["nothing asked", "one cell", "two cells", "a cell that didn't run", "one that nobody asked for", "a shard that didn't run", "a test that didn't"])
def test_the_summary_counts_the_cells_and_their_shards(tmp_path, cells, ran, why):
    """The step's own text, run by bash as GitHub does."""
    shutil.copytree(GITHUB.parent / "scripts", tmp_path / "scripts", ignore=shutil.ignore_patterns("__pycache__", "walks", "ui_checks"))
    for shard, tests in ran.items():
        (tmp_path / "shards" / f"shard-{shard}").mkdir(parents=True)
        (tmp_path / "shards" / f"shard-{shard}" / "collected.txt").write_text(COLLECTED, encoding="utf-8")
        (tmp_path / "shards" / f"shard-{shard}" / "shard.jsonl").write_text(_log(*tests), encoding="utf-8")
    (tmp_path / "step.sh").write_text(_step(_yaml(_read("tests"))["jobs"]["tests-summary"], "Every cell's shards ran every collected test once")["run"], encoding="utf-8")
    done = subprocess.run(["bash", "-e", "step.sh"], cwd=tmp_path, env={**os.environ, "CELLS": cells}, capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60, check=False)
    assert (done.returncode, why or "") == (1 if why else 0, why or "") and (not why or why in done.stdout), done.stdout + done.stderr


def test_the_summary_is_red_when_what_it_checks_is():
    """It runs also after a job that failed (GitHub takes a required check that was skipped for a passed one), and Tests
    carries on after two errors alone: the first try to hand in what ran, which has a second, and handing in what the run
    tested, without which the push that follows tests it again."""
    jobs = _yaml(_read("tests"))["jobs"]
    summary = jobs["tests-summary"]
    assert summary["if"] == "${{ !cancelled() }}"
    *_, proves, _, counts, notes, hands_in = _steps(summary)
    assert (proves["name"], counts["name"]) == ("What ran is what had to", "Every cell's shards ran every collected test once")
    assert [step for step in summary["steps"] if "if" in step] == [notes, hands_in]
    for step in (notes, hands_in):
        assert {event for event, facts in EVENTS.items() if _filled(step["if"], facts)} == {
            "an ordinary PR", "a release PR", "a push to main", "a push of a version that nobody tested"}
    assert notes["run"] == 'python3 scripts/what_to_test.py hand-in --cells="$CELLS"'
    assert hands_in["with"] == {"name": "tested", "path": "tested.json", "overwrite": True}, "a second attempt hands it in again"
    assert [(name, one.get("id") or one["name"]) for name, job in jobs.items() for one in (job, *job["steps"]) if "continue-on-error" in one] == [
        ("test", "handed-in"), ("tests-summary", "Hand that in")]


def test_the_daily_run_neither_waits_for_a_pushs_run_nor_ends_one():
    group = _yaml(_read("tests"))["concurrency"]
    groups = {event: _filled(group["group"], facts) for event, facts in EVENTS.items()}
    assert groups["a push to main"] == f"tests-{'a' * 40}" != groups["the daily Mac run"]
    assert [event for event, facts in EVENTS.items() if _filled(group["cancel-in-progress"], facts)] == ["an ordinary PR", "a PR of texts", "a release PR"]


def test_the_daily_run_starts_by_the_clock_and_by_hand_and_calls_tests_for_the_macs_alone():
    """No push starts it: on `main` each would take a dozen Macs."""
    daily, tests = _yaml(_read("daily-mac")), _yaml(_read("tests"))
    assert (daily["name"], set(daily["on"]), len(daily["on"]["schedule"])) == ("Daily Mac", {"schedule", "workflow_dispatch"}, 1)
    assert set(tests["on"]) == {"push", "pull_request", "workflow_call"}
    assert tests["on"]["workflow_call"] == {"inputs": {"only-macos": {"type": "boolean", "required": True}}}
    look, mac = daily["jobs"]["look"], daily["jobs"]["mac"]
    assert (mac["uses"], mac["with"], mac["needs"]) == ("./.github/workflows/tests.yml", {"only-macos": True}, ["look"])
    assert not {"name", "secrets"} & mac.keys()
    assert look["outputs"] == {"covered": "${{ steps.look.outputs.covered }}"}
    [asked] = [step["run"] for step in _steps(look) if "run" in step]
    assert asked.startswith(f'python3 scripts/already_tested.py --workflow daily-mac.yml --last-job "mac / {tests["jobs"]["tests-summary"]["name"]}" ')


@pytest.mark.parametrize("covered, goes_on", [("true", False), ("false", True), ("", True)])
@pytest.mark.parametrize("workflow, job", [("daily-mac", "mac"), ("stalls", "stalled"), ("moments", "played")])
def test_a_daily_run_is_left_out_only_when_the_look_says_so(workflow, job, covered, goes_on):
    """`""`: the look failed, or its machine was lost."""
    condition = _yaml(_read(workflow))["jobs"][job]["if"]
    assert bool(_filled(condition, {"needs.look.outputs.covered": covered})) is goes_on and "!cancelled()" in condition


def test_the_run_with_stalls_starts_by_the_clock_and_by_hand_and_is_full_once_its_last_job_ran():
    """That one is skipped with the tests, or the run would count as one that tested the commit. No pull request starts
    it, so it is no check that `main` could wait for."""
    stalls = _yaml(_read("stalls"))
    look, stalled, last = (stalls["jobs"][name] for name in ("look", "stalled", "stalls"))
    assert (stalls["name"], set(stalls["on"]), len(stalls["on"]["schedule"])) == ("Stalls", {"schedule", "workflow_dispatch"}, 1)
    [asked] = [step["run"] for step in _steps(look) if "run" in step]
    assert asked.startswith(f"python3 scripts/already_tested.py --workflow stalls.yml --last-job {last['name']} ")
    assert look["outputs"] == {"covered": "${{ steps.look.outputs.covered }}"}
    assert [bool(_filled(last["if"], {"needs.stalled.result": result})) for result in ("success", "failure", "skipped")] == [True, True, False]
    assert (stalled["env"]["SEED"], len(stalled["strategy"]["matrix"]["shard"])) == ("${{ github.run_number }}", stalled["env"]["SHARDS"])
    assert _steps(stalled)[-1]["run"].startswith('pytest -p stalls --stalls="$SEED" ')


def test_the_daily_moments_start_by_the_clock_and_by_hand_and_are_full_once_their_last_job_ran():
    daily = _yaml(_read("moments"))
    look, played, last = (daily["jobs"][name] for name in ("look", "played", "moments"))
    assert (daily["name"], set(daily["on"]), len(daily["on"]["schedule"])) == ("Moments", {"schedule", "workflow_dispatch"}, 1)
    asked, cut = [step["run"] for step in _steps(look) if "run" in step]
    assert asked.startswith(f"python3 scripts/already_tested.py --workflow moments.yml --last-job {last['name']} ")
    assert cut == 'python3 scripts/what_to_test.py moments --repo="$GITHUB_REPOSITORY" --event="$GITHUB_EVENT_NAME"'
    assert look["outputs"] == {"covered": "${{ steps.look.outputs.covered }}", "moments": "${{ steps.cut.outputs.moments }}"}
    assert [bool(_filled(last["if"], {"needs.played.result": result})) for result in ("success", "failure", "skipped")] == [True, True, False]
    assert _steps(last)[0]["run"] == 'test "$RESULT" = "success"'


def test_the_moments_are_played_alike_by_every_workflow():
    """In Tests and each day: the same steps, which play the part that the matrix names, and nothing in them may fail unseen."""
    a_run, a_day = _yaml(_read("tests"))["jobs"]["moments"], _yaml(_read("moments"))["jobs"]["played"]
    assert _steps(a_run) == _steps(a_day) and a_run["name"] == a_day["name"] and a_run["strategy"] == a_day["strategy"]
    assert not any("continue-on-error" in step for step in _steps(a_run))
    play, told = _steps(a_run)[-2:]
    plays = play["run"]
    assert plays.startswith("pytest tests/test_moments.py -k every_moment --moments=${{ matrix.which }} --splits=${{ matrix.parts }} --group=${{ matrix.part }} ")
    assert "--moments-log=moments.jsonl" in plays and (told["run"], told["if"]) == ("cat moments.jsonl", "${{ !cancelled() }}"), "a green job has to say what each play found"
    assert "--max-worker-restart=0" in plays and "if" not in play


def test_linux_with_the_oldest_python_installs_what_the_lock_names():
    """An update of `uv.lock` is tested by that cell alone: every other one installs the newest that `pyproject.toml` allows."""
    test = _yaml(_read("tests"))["jobs"]["test"]
    cells = {(cell["os"], cell["python-version"]) for facts in EVENTS.values() for cell in _cells(test, facts)}
    locked = {cell for cell in cells if _filled(test["env"]["IS_LOCKED"], {"matrix.os": cell[0], "matrix.python-version": cell[1]})}
    oldest = re.search(r'requires-python = ">=([\d.]+)"', (GITHUB.parent / "pyproject.toml").read_text(encoding="utf-8"))[1]
    assert locked == {("ubuntu-latest", oldest)} and len(cells) == 6
    of_the_lock = _step(test, "Install what uv.lock names, and show it")
    [newest] = [step for step in _steps(test) if step.get("run") == "uv pip install --system -e . --group dev"]
    assert (of_the_lock["if"], newest["if"]) == ("env.IS_LOCKED == 'true'", "env.IS_LOCKED != 'true'")
    assert of_the_lock["env"]["UV_PYTHON"] == "${{ matrix.python-version }}"
    first, shows, *activates = of_the_lock["run"].splitlines()
    assert (first, shows) == ("uv sync --locked", "uv pip list") and [line.split(" >> ")[1] for line in activates] == ['"$GITHUB_PATH"', '"$GITHUB_ENV"']


def test_the_names_that_main_requires_are_jobs_of_tests_speed_and_the_report_on_new_tests():
    assert (_yaml(_read("tests"))["name"], _yaml(_read("release"))["name"]) == ("Tests", "Release")
    required = set(_script("dependency_check").REQUIRED_CHECKS)
    assert required == {"lint", "bootstrap-smoke", "smoke (ubuntu-latest)", "smoke (windows-latest)", "release-check", "Tests summary", "Speed", "New tests"}
    for event in ("an ordinary PR", "a PR of texts", "a release PR"):
        for is_measured in ("true", "false"):
            facts = {**EVENTS[event], "needs.look.outputs.is-measured": is_measured}
            assert required <= {name for workflow in ("tests", "speed", "new-tests") for name in runs(workflow, facts)}, event


def test_speed_reports_on_every_pull_request_and_is_green_only_when_each_system_is():
    """A job that an `if` of its own leaves out is no success to the merge gate, and GitHub lets it pass as one."""
    tests, speed = _yaml(_read("tests")), _yaml(_read("speed"))
    on = "on" if "on" in speed else True
    assert speed[on] == {event: given for event, given in tests[on].items() if event != "workflow_call"}
    measure, summed_up = speed["jobs"]["measure"], speed["jobs"]["speed"]
    assert (summed_up["name"], summed_up["needs"], summed_up["if"], "if" in measure) == ("Speed", ["look", "measure"], "${{ !cancelled() }}", False)
    step, *hands_in = _steps(summed_up)
    assert (step["env"], step["run"], "if" in step) == ({"RESULT": "${{ needs.measure.result }}"}, 'test "$RESULT" = "success"', False)
    assert hands_in and {one["if"] for one in hands_in} == {"needs.look.outputs.is-measured == 'true'"}, "a green run that measured nothing says nothing"
    assert hands_in[1]["run"] == f'python3 scripts/what_to_test.py hand-in --cells="{" ".join(sorted(ASKS.MEASURED))}"'
    assert hands_in[2]["with"] == {"name": "measured", "path": "tested.json", "overwrite": True}


def test_a_part_that_failed_or_ran_out_of_time_on_a_mac_hands_in_what_ran():
    """The report on the Macs names the failed tests by it. `cancelled()` is also true of a job that is past its limit."""
    test = _yaml(_read("tests"))["jobs"]["test"]
    first, pause, second = (_step(test, name) for name in ("Hand in what ran", "Wait for the network", "Hand in what ran, second try"))
    assert [step["if"] for step in (first, pause, second)] == [
        "${{ !cancelled() || runner.os == 'macOS' }}", "${{ !cancelled() && steps.handed-in.outcome == 'failure' }}", "${{ !cancelled() && steps.handed-in.outcome == 'failure' }}"]
    assert first["with"] == second["with"] and first["with"]["overwrite"] is True, "a second attempt of the run hands in under the same name"
    assert first["with"]["name"] == "shard-${{ runner.os }}-${{ matrix.python-version }}-${{ matrix.shard }}"


TAG = "refs/tags/v1.0.0"


@pytest.mark.parametrize("result, ref, tells", [
    ("success", "refs/heads/main", True), ("failure", "refs/heads/main", True), ("cancelled", "refs/heads/main", True), ("failure", TAG, True),
    ("skipped", "refs/heads/main", False), ("failure", "refs/heads/try/a-thing", False), ("failure", "refs/heads/v24/a-thing", False), ("failure", "refs/tags/trial", False)])
def test_the_daily_run_reports_of_main_and_of_releases_when_it_tested(result, ref, tells):
    report = _yaml(_read("daily-mac"))["jobs"]["report"]
    assert bool(_filled(report["if"], {"needs.mac.result": result, "github.ref": ref})) is tells and "!cancelled()" in report["if"]


def test_the_report_holds_mains_copy_and_runs_nothing_else():
    report = _yaml(_read("daily-mac"))["jobs"]["report"]
    checkout, tells = _steps(report)
    assert (checkout["with"], report["needs"]) == (MAIN_ONLY, ["mac"])
    assert tells["run"] == 'python3 scripts/mac_report.py --repo "$GITHUB_REPOSITORY" --run "$GITHUB_RUN_ID"'
    assert tells["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert report["concurrency"] == {"group": "mac-report", "cancel-in-progress": False}, "two at once would open two issues"


@pytest.mark.parametrize("action, tag, begins", [("publish", "success", True), ("publish", "failure", False), ("publish", "skipped", False), ("none", "skipped", False), ("", "skipped", False)])
def test_a_release_starts_the_macs_on_its_tag_once_that_is_made(action, tag, begins):
    macs = _yaml(_read("release"))["jobs"]["macs"]
    assert macs["needs"] == ["decide", "tag"]
    assert bool(_filled(macs["if"], {"needs.decide.outputs.action": action, "needs.tag.result": tag})) is begins and "!cancelled()" in macs["if"]
    [start] = _steps(macs)
    assert start["run"] == 'gh workflow run daily-mac.yml --repo "$REPO" --ref "v$VERSION"'
    assert start["env"] == {"GH_TOKEN": "${{ github.token }}", "REPO": "${{ github.repository }}", "VERSION": "${{ needs.decide.outputs.version }}"}


def test_release_waits_for_tests_alone():
    release = _yaml(_read("release"))
    assert release["on" if "on" in release else True]["workflow_run"] == {"workflows": ["Tests"], "types": ["completed"], "branches": ["main"]}


def test_speed_is_measured_where_look_says_so_one_test_at_a_time():
    jobs = _yaml(_read("speed"))["jobs"]
    [checkout, asked], measure = _steps(jobs["look"]), jobs["measure"]
    assert checkout["with"] == {"fetch-depth": 2} and asked["run"].startswith("python3 scripts/what_to_test.py speed ")
    assert _given(asked["run"]) == {"repo": "GITHUB_REPOSITORY", "event": "GITHUB_EVENT_NAME", "head-ref": "HEAD_REF", "before": "BEFORE"}
    assert jobs["look"]["outputs"] == {"is-measured": "${{ steps.look.outputs.is-measured }}"}
    assert (measure["needs"], measure["env"]) == (["look"], {"IS_MEASURED": "${{ needs.look.outputs.is-measured }}"})
    assert [_cells(measure, {"needs.look.outputs.is-measured": said}) for said in ("true", "false")] == [
        [{"os": "ubuntu-latest"}, {"os": "windows-latest"}], [{"os": "ubuntu-latest"}]]
    pythons = {_filled(_steps(measure)[2]["with"]["python-version"], {"matrix.os": os}): SYSTEMS[os] for os in BOTH}
    assert {f"{system}-{python}" for python, system in pythons.items()} == set(ASKS.MEASURED)
    says_so, *measures = _steps(measure)
    assert says_so["if"] == "env.IS_MEASURED != 'true'"
    assert all(step["if"].startswith("env.IS_MEASURED == 'true'") for step in measures)
    assert measures[-1]["run"].startswith("python scripts/speed_run.py -q --numprocesses=0 ")


def test_the_report_on_new_tests_is_red_when_any_of_its_steps_is():
    """It is a required check of `main` since 2026-12-30: no step's failure may pass for a report without a finding, and none is left out."""
    workflow = _yaml(_read("new-tests"))
    [report] = workflow["jobs"].values()
    steps = _steps(report)
    assert "if" not in report and not any({"if", "continue-on-error"} & step.keys() for step in [report, *steps])
    assert steps[-1]["run"] == 'python scripts/new_tests.py --base "origin/$BASE" --copies 5 --minutes 10'
    assert steps[-1]["env"] == {"BASE": "${{ github.base_ref }}"}, "beside itself no branch has a new test"
    assert steps[-2]["run"] == "uv pip install --system -e . --group dev" and not any("shell" in step for step in steps)
    assert sum(step["timeout-minutes"] for step in steps) < report["timeout-minutes"], "a job that is ended says less than a step that is"
    assert steps[0]["with"] == {"ref": "${{ github.event.pull_request.head.sha }}", "fetch-depth": 0}
    on = workflow["on" if "on" in workflow else True]
    assert on == {"pull_request": {"branches": ["main"]}}, "with a filter of paths the check would never come, and the merge wait for it"


def test_the_walks_job_plays_the_saved_paths_with_the_playwright_that_the_walker_names():
    walks = _yaml(_read("tests"))["jobs"]["walks"]
    runs = [step["run"] for step in _steps(walks) if "run" in step]
    [pin] = set(re.findall(r"playwright==[\d.]+", (GITHUB.parent / "scripts/walks/run.py").read_text(encoding="utf-8")))
    assert pin in runs[0].split()
    assert runs[-1].split(" --walkers")[0] == "python scripts/walks/run.py --${{ matrix.what }} --part ${{ matrix.part }}/2"
    assert walks["strategy"] == {"fail-fast": False, "matrix": {"what": ["teeth", "saved"], "part": [1, 2]}}
    assert not any("if" in step or "continue-on-error" in step for step in _steps(walks))
