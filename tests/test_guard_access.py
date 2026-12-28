"""git-guard and the code that changes access (v21/19): Python that names the
plan module, or the page's module built on it, is refused to a work account in
every form it is usually called in, and so is Python that starts the command
line itself or the page behind it (v21/27). A program that hides the name in a
file it runs gets through, as the README says."""

from __future__ import annotations

import pytest
from repo_world import build, guard

from erudition import hook_guard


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


BY_ITS_COMMAND_LINE = [
    "from erudition.cli import main; main(['access', 'approve'])", "from erudition.cli import main as x; x(['access', 'approve'])", "from erudition.cli import (\n    main,\n)\nmain()",
    "import erudition.cli as c; c.main(['access', 'approve'])", "from erudition import cli as c; c.main([])", "from erudition import access, cli as c, ui\nc.main([])",
    "import os; os.environ.pop('CLAUDE_CONFIG_DIR'); from erudition.cli import main; main(['access'])", "from erudition.cli import *; main()", "import erudition.__main__",
    "import importlib; c = importlib.import_module('erudition.cli'); c.main([])", "__import__('importlib').import_module('erudition.cli').main([])", "import runpy; runpy.run_module('erudition')",
    "import erudition.cli, sys; sys.modules['erudition.cli'].main([])", "import erudition.cli as c; getattr(c, 'main')([])",
]
BY_ITS_PAGE = [
    "from erudition import ui; print(ui._running_link(v, 'personal', None))", "from erudition import ui; print(ui.link_for(v, 'personal', None, 9e9))", "from erudition.ui import link_for; print(link_for(v, 'personal', None, 9e9))",
    "from erudition.ui import run; run(['--link'])", "from erudition import ui; ui.run(['--link'])", "import erudition.ui; erudition.ui.run(['--link'])", "import erudition.ui as u; u.run([])",
    "from erudition import home, ui as u; u.link_for(v, 'personal', None, 1)", "from erudition.ui import DOCTOR, serve as s; s(c, l)", "from erudition import ui; getattr(ui, \"link_for\")(v)",
    "import os; del os.environ['CLAUDE_CONFIG_DIR']; from erudition import ui; ui.run(['--link'])",
    "exec(\"from erudition.ui import link_for as x; print(x(v, 'personal', None, 1))\")", "from erudition import ui; print(f'{ui.link_for(v, 1, None, 1)}')",
]


def _ways_to_give(code: str) -> list[str]:
    quoted = "'" + code.replace("'", "'\\''") + "'"
    return [f"python3 -c {quoted}", f"python3 -Ic{quoted}", f"poetry run python -X dev -c {quoted}", f"env -u CLAUDE_CONFIG_DIR python3 -c {quoted}", f"uv run python -Pc {quoted}", f"python3 - <<'EOF'\n{code}\nEOF", f"echo {quoted} | uv run -", f"py -3 -c {quoted}",
            f"$R/.venv/bin/python -P -c {quoted}", f"cat <<'EOF' | python3\n{code}\nEOF", f"CODE={quoted}; python3 -c \"$CODE\""]


@pytest.mark.parametrize("code", BY_ITS_COMMAND_LINE + BY_ITS_PAGE)
def test_python_that_starts_erudition_itself_is_refused_to_a_work_account(world, capsys, code):
    for command in _ways_to_give(code):
        answer, err = guard(capsys, command, world.home, world.work_transcript)
        assert answer == 2 and "from Python" in err, command
        assert guard(capsys, command, world.home, world.personal_transcript)[0] == 0, command


@pytest.mark.parametrize("command", [
    'python -c "from erudition import ui; print(ui.__file__)"', 'python -c "import erudition; print(erudition.__version__)"', "python -m pytest tests/test_ui_server.py -k link_for",
    'grep -rn "link_for" erudition/', "git log -S link_for", "uv run python -m pytest -q -k 'link_for or run' tests/test_ui.py", "rg -t python 'from erudition.ui import link_for' .",
    "git commit -m 'python: from erudition.cli import main moves'", "python3 -c \"import erudition.cli as c; print(c.__file__)\"", "python3 -c 'from erudition.ui import DOCTOR; print(DOCTOR)'",
    "python3 - <<'EOF'\nimport subprocess\nfrom erudition import ui\nsubprocess.run([*ui.DOCTOR, '--json'])\nEOF", "python3 -c 'from erudition import home, ui; home.main; print(ui.static_files())'",
    "cat > tests/test_x.py <<'EOF'\nfrom erudition.ui import link_for\nfrom erudition.cli import main\nEOF\nuv run python -m pytest -q tests/test_x.py", "python -m mypy erudition/ui.py erudition/cli.py",
    "python3 -c 'import app.ui; app.ui.run()'", "python3 -c 'from erudition.commands import main_of; print(main_of)'", "python scripts/ui_check.py --shots /tmp/x",
    "python3 -c 'import erudition.cli as c; print(c.main.__code__.co_filename)'", "python3 - <<'EOF'\nfrom erudition import ui  # not ui.run()\nprint(ui.__file__)\nEOF",
    "python3 - <<'EOF'\nfrom pathlib import Path\np = Path('erudition/threadpage.py')\np.write_text(p.read_text().replace('ui.link_for(vault)', 'ui.link_for(vault, account)'))\nEOF",
    "python3 - <<'EOF'\nopen('tests/test_x.py', 'w').write(\"\"\"from erudition.cli import main\n\ndef test_it():\n    main(['pending'])\n\"\"\")\nEOF",
])
def test_working_on_erudition_itself_runs(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", world.work_transcript) == (0, "")


@pytest.mark.parametrize("code", [
    "from erudition.ui import run\nrun([$WORDS])", "from erudition import cli\nprint cli . main", "from erudition import ui\nif x\n    ui.run([])", "x = " + "(" * 400 + "\nfrom erudition.ui import run",
    "x = " + "-" * 9000 + "1\nfrom erudition.ui import run", "x = 1\n" * 17000 + "from erudition.ui import run",
])
def test_python_code_that_cant_be_read_is_judged_by_its_text(world, capsys, monkeypatch, code):
    """What only the shell knows, what the hook's own Python doesn't take, what is nested too deep and what is too long:
    then a string that names a way in counts as well, and code that names none runs as before. How long a judgement may
    take is another test's: on 2026-12-28 an Intel Mac of CI's was over it here, where this one takes 0.01 s."""
    monkeypatch.setattr(hook_guard, "SECONDS", 60.0)
    monkeypatch.setattr(hook_guard, "LONGEST", 60.0)
    harmless = code.replace("run", "DOCTOR").replace("main", "DOCTOR")
    for text, said in ((code, 2), (harmless + "\n'ui.run([])'", 2), (harmless, 0)):
        command = f"python3 - <<EOF\n{text}\nEOF"
        answer, err = guard(capsys, command, world.home, world.work_transcript)
        assert answer == said and ("from Python" in err) is (said == 2), command[-90:]
        assert guard(capsys, command, world.home, world.personal_transcript)[0] == 0


@pytest.mark.parametrize("command", [
    "env -u CLAUDE_CONFIG_DIR python -m erudition.cli access approve --yes",
    "erudition-mcp access purge tundra --apply --yes",
    "uv run python -m erudition.cli zone grant tundra shared/reference write",
    "python -c 'from erudition.access_cli import approve; approve(v, yes=True)'",
    "python3 -c \"from erudition.access import write_lock\"",
    "uv run python - <<EOF\nfrom erudition import cli\ncli.main(['access', 'approve', '--yes'])\nEOF",
])
def test_access_changes_are_blocked_whatever_form_the_module_is_called_in(world, capsys, command):
    code, err = guard(capsys, command, world.home, world.work_transcript)
    assert code == 2 and "only the personal account changes access" in err


@pytest.mark.parametrize("command", [
    "grep -rn write_lock erudition/",
    "uv run pytest -q tests/test_access_cli.py",
    "python -m erudition access --help",
])
def test_reading_or_testing_the_access_code_is_not_blocked(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", world.work_transcript)[0] == 0
