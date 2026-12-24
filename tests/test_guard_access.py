"""git-guard and the code that changes access (v21/19): Python that names the
plan module, or the page's module built on it, is refused to a work account in
every form it is usually called in. A program that hides the name in a file it
runs gets through, as the README says."""

from __future__ import annotations

import pytest
from repo_world import build, guard


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


REFUSED = [
    'python -c "from erudition import access_plan"',
    "python3 -c 'import erudition.access_plan as p; p.apply(p.plan_approve(v), approve=True)'",
    "python3.11 -c 'from erudition.access_plan import plan_grant, apply'",
    "env -u CLAUDE_CONFIG_DIR python -c 'from erudition.access_plan import plan_revoke'",
    "CLAUDE_CONFIG_DIR= python -c '__import__(\"erudition.access_plan\")'",
    "uv run python -c 'import importlib; importlib.import_module(\"erudition.access_plan\")'",
    "uvx --from erudition-mcp python -c 'from erudition.access_plan import write_manifest'",
    ".venv/bin/python -c 'from erudition.access_plan import with_offers'",
    "python.exe -c \"import erudition.access_plan\"",
    "python -m erudition.access_plan",
    "python erudition/access_plan.py",
    "python - <<'EOF'\nfrom erudition import access_plan\naccess_plan.apply(plan, True)\nEOF",
    "echo 'from erudition import access_plan' | python3",
    "python <<< 'from erudition import access_plan'",
    "bash -c \"python -c 'from erudition import access_plan'\"",
    "cd /tmp && python -c 'from erudition import accesspage'",
    "uv run python - <<EOF\nfrom erudition.accesspage import apply\nEOF",
]


@pytest.mark.parametrize("command", REFUSED)
def test_python_that_names_the_plan_code_is_refused_to_a_work_account(world, capsys, command):
    code, err = guard(capsys, command, world.home, world.work_transcript)
    assert code == 2 and "only the personal account changes access" in err


@pytest.mark.parametrize("command", REFUSED)
def test_the_personal_account_may_run_it(world, capsys, command):
    assert guard(capsys, command, world.home, world.personal_transcript)[0] == 0


@pytest.mark.parametrize("command", [
    "grep -rn access_plan erudition/",
    "uv run pytest -q tests/test_access_plan.py",
    "uv run mypy erudition/access_plan.py erudition/accesspage.py",
    "python scripts/access_planner.py",
])
def test_reading_or_testing_it_is_not_refused(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", world.work_transcript)[0] == 0
