"""`.github/workflows/release.yml` read as text: the properties actionlint can't check (v8 bug sweep).

A group keeps one pending job, so publish and tag need groups of their own, per version. The pulls
fetch puts the dispatch input in a URL, so it runs only for a full lowercase sha."""

import re
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "release.yml"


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
