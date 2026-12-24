"""`erudition hook ticket-gate` (ticket v1/04): a port of ~/.claude/hooks/ticket-gate.py
that takes its projects root and exempt list from the vault's machine manifest.
"""

import json
import sys

import pytest

from erudition import bootstrap, hooks

_ENV_VARS = (
    "ERUDITION_VAULT_PATH",
    "ERUDITION_CONFIG",
    "ERUDITION_HOST",
    "CLAUDE_PROJECT_DIR",
)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A set-up machine: the user config points at a vault whose manifest gives
    this host a projects root. Returns the projects root.
    """
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    vault = tmp_path / "vault"
    projects = tmp_path / "Code"
    for folder in (home / ".config" / "erudition", vault / "System", projects):
        folder.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    monkeypatch.chdir(tmp_path)
    (home / ".config" / "erudition" / "erudition.toml").write_text(
        f'vault_path = "{vault.as_posix()}"\n', encoding="utf-8"
    )
    (vault / "System" / "machines.toml").write_text(
        f"[hosts.thisbox]\nprojects_root = '{projects}'\n\n"
        '[ticket_gate]\nexempt = ["OldApp"]\n',
        encoding="utf-8",
    )
    return projects


def _project(root, name, plans=None):
    """A project folder; plans maps version -> status, e.g. {"v1": "building"}."""
    project = root / name
    project.mkdir(parents=True, exist_ok=True)
    for version, status in (plans or {}).items():
        plan = project / "specs" / version / "plan.md"
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text(f"---\nversion: {version}\nstatus: {status}\n---\n", encoding="utf-8")
    return project


def _gate(capsys, path, tool="Edit"):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    stdin = json.dumps({"tool_name": tool, "tool_input": {key: str(path)}})
    exit_code = hooks.run_hook_cli(["hook", "ticket-gate"], stdin_text=stdin)
    return exit_code, capsys.readouterr().err


def test_paths_outside_the_projects_root_pass(machine, capsys, tmp_path):
    assert _gate(capsys, tmp_path / "elsewhere" / "x.py") == (0, "")
    assert _gate(capsys, machine / "notes.md") == (0, "")


def test_no_projects_root_for_this_machine_gates_nothing(machine, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    project = _project(machine, "NewApp")

    assert _gate(capsys, project / "app.py") == (0, "")


def test_no_vault_configured_gates_nothing(machine, capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "empty-home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "empty-home"))
    project = _project(machine, "NewApp")

    exit_code, _ = _gate(capsys, project / "app.py")

    assert exit_code == 0


def test_exempt_project_without_specs_passes(machine, capsys):
    project = _project(machine, "OldApp")

    assert _gate(capsys, project / "app.py") == (0, "")


def test_exempt_project_with_specs_is_gated_again(machine, capsys):
    project = _project(machine, "OldApp", {"v1": "planning"})

    exit_code, err = _gate(capsys, project / "app.py")

    assert exit_code == 2
    assert "OldApp v1 is still planning." in err


@pytest.mark.parametrize(
    "rel", ["specs/v1/plan.md", ".claude/settings.json", "docs/x.md", "CLAUDE.md", "AGENTS.md", "CONTEXT.md"]
)
def test_planning_files_are_always_editable(machine, capsys, rel):
    project = _project(machine, "NewApp")

    assert _gate(capsys, project / rel) == (0, "")


@pytest.mark.parametrize("status", ["building", "maintenance"])
def test_an_open_plan_allows_edits(machine, capsys, status):
    project = _project(machine, "App", {"v1": "done", "v2": status})

    assert _gate(capsys, project / "app.py") == (0, "")


def test_a_plan_still_being_planned_blocks(machine, capsys):
    project = _project(machine, "App", {"v1": "planning"})

    exit_code, err = _gate(capsys, project / "app.py", tool="Write")

    assert exit_code == 2
    assert err.startswith("TICKET GATE: App v1 is still planning. Code edits wait")
    assert "[ticket_gate] exempt in" in err and "machines.toml" in err


def test_done_version_allows_polish_to_existing_files(machine, capsys):
    project = _project(machine, "App", {"v1": "done"})
    (project / "app.py").write_text("x = 1\n", encoding="utf-8")

    assert _gate(capsys, project / "app.py") == (0, "")


@pytest.mark.parametrize(("plans", "latest"), [
    ({"v11": "done", "v11.1": "done", "v12": "planning"}, "v12 is still planning"),
    ({"v11": "done", "v11.1": "planning"}, "v11.1 is still planning"),
    ({"v11.9": "done", "v11.10": "planning"}, "v11.10 is still planning"),
    ({"v2": "done", "v10": "planning"}, "v10 is still planning"),
])
def test_the_latest_version_is_judged_part_by_part(machine, capsys, plans, latest):
    """v21/05: `v11.1` lies between `v11` and `v12`, not after `v12` as 111."""
    project = _project(machine, "App", plans)

    exit_code, err = _gate(capsys, project / "app.py", tool="Write")

    assert exit_code == 2 and f"App {latest}." in err


def test_done_version_blocks_new_files(machine, capsys):
    project = _project(machine, "App", {"v1": "done"})

    exit_code, err = _gate(capsys, project / "feature.py", tool="Write")

    assert exit_code == 2
    assert err.startswith(
        "TICKET GATE: App v1 is done, and this creates a new file (feature.py)."
    )


def test_a_file_that_a_shell_makes_on_a_done_version_is_not_blocked(machine, capsys):
    """What the gate can't see (v21/21): it is asked before a tool that edits
    files, never before a shell, and a shell's call names no file to judge.
    The file that the shell made is then an existing one, whose edits pass as
    polish. That no shell makes one is a rule of the `ticket` skill."""
    assert [matcher for _, matcher, hook in bootstrap.SCOPE_HOOKS if hook == "ticket-gate"] == ["Edit|Write|NotebookEdit"]
    project = _project(machine, "App", {"v1": "done"})
    made = project / "feature.py"
    assert _gate(capsys, made, tool="Write")[0] == 2
    call = json.dumps({"tool_name": "Bash", "tool_input": {"command": f"echo x > '{made}'"}})
    assert (hooks.run_hook_cli(["hook", "ticket-gate"], stdin_text=call), capsys.readouterr().err) == (0, "")
    made.write_text("x\n", encoding="utf-8")
    assert _gate(capsys, made) == _gate(capsys, made, tool="Write") == (0, "")
    assert _gate(capsys, project / "another.py", tool="Write")[0] == 2


def test_v10_is_newer_than_v2(machine, capsys, monkeypatch):
    project = _project(machine, "App", {"v2": "building", "v10": "done"})
    # v10 is the latest and done, but v2 is still open, so edits pass.
    assert _gate(capsys, project / "new.py") == (0, "")
    project = _project(machine, "App2", {"v2": "done", "v10": "planning"})
    exit_code, err = _gate(capsys, project / "new.py")
    assert exit_code == 2 and "App2 v10 is still planning." in err
    import glob

    listed = glob.glob
    monkeypatch.setattr(glob, "glob", lambda *a, **k: sorted(listed(*a, **k)))  # v10 listed before v2
    exit_code, err = _gate(capsys, project / "new.py")
    assert exit_code == 2 and "App2 v10 is still planning." in err


def test_macos_paths_match_the_root_in_any_case(machine, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    project = _project(machine, "NewApp")

    assert _gate(capsys, str(project / "app.py").lower())[0] == 2
    assert _gate(capsys, str(project / "Specs" / "v1" / "plan.md")) == (0, "")


def test_notebook_edits_are_gated_too(machine, capsys):
    project = _project(machine, "NewApp")

    exit_code, _ = _gate(capsys, project / "nb.ipynb", tool="NotebookEdit")

    assert exit_code == 2


@pytest.mark.parametrize("raw", ["", "not json", '{"tool_input": "x"}', '{"tool_input": {}}'])
def test_never_blocks_on_its_own_bad_input(machine, capsys, raw):
    exit_code = hooks.run_hook_cli(["hook", "ticket-gate"], stdin_text=raw)

    assert exit_code == 0
    assert capsys.readouterr().err == ""


@pytest.mark.skipif(not __import__("sys").platform.startswith("win"), reason="Windows paths")
def test_windows_paths_match_the_root_in_any_case(machine, capsys):
    project = _project(machine, "NewApp")
    shouted = str(project / "Specs" / "v1" / "plan.md").upper()

    assert _gate(capsys, str(project / "app.py").lower())[0] == 2
    assert _gate(capsys, shouted) == (0, "")


def test_blocks_code_edits_in_a_project_with_no_plan(machine, capsys):
    project = _project(machine, "NewApp")

    exit_code, err = _gate(capsys, project / "app.py")

    assert exit_code == 2
    assert err.startswith(
        "TICKET GATE: NewApp has no version plan yet. Code edits wait until the version's "
        "plan is signed off. Invoke the `ticket` skill to plan it."
    )


def _worktree(project, outside):
    """`project` made a git repo with one commit, plus a linked worktree at
    `outside`, a folder whose name says nothing about the repo."""
    import subprocess

    def git(*args):
        subprocess.run(["git", "-C", str(project), "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                       capture_output=True, check=True, timeout=30)

    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    git("worktree", "add", "-q", "-b", "thread", str(outside))
    return outside


@pytest.mark.parametrize(("worktree_status", "blocked"), [("planning", True), ("building", False)])
def test_a_linked_worktree_is_gated_by_its_own_plan_under_its_repos_name(machine, capsys, tmp_path, monkeypatch,
                                                                        worktree_status, blocked):
    import subprocess

    project = _project(machine, "NewApp", {"v1": "planning"})
    worktree = _worktree(project, tmp_path / "t3-worktrees" / "t3-1234")
    (worktree / "specs/v1/plan.md").write_text(f"---\nversion: v1\nstatus: {worktree_status}\n---\n",
                                                encoding="utf-8")
    code, err = _gate(capsys, worktree / "src" / "app.py")
    if blocked:
        assert code == 2 and "TICKET GATE: NewApp v1 is still planning." in err
    else:
        assert (code, err) == (0, "")
    assert _gate(capsys, worktree / "specs" / "v1" / "plan.md") == (0, "")
    inner = worktree / "vendor" / "lib"  # a repo of its own inside the worktree
    inner.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(inner)], capture_output=True, check=True, timeout=30)
    assert _gate(capsys, inner / "a.py") == (0, "")
    monkeypatch.chdir(worktree)  # a relative path is judged as given, not from the cwd
    assert _gate(capsys, "src/app.py") == (0, "")


@pytest.mark.skipif(sys.platform == "win32", reason="symlinked folders need admin rights on Windows")
def test_a_worktree_is_gated_when_projects_root_is_reached_through_a_symlink(machine, capsys, tmp_path, monkeypatch):
    """Git writes the resolved path into a worktree's `.git` file."""
    real = tmp_path / "real-code"
    machine.rename(real)
    machine.symlink_to(real, target_is_directory=True)
    project = _project(machine, "NewApp", {"v1": "planning"})
    worktree = _worktree(project, tmp_path / "t3-worktrees" / "t3-1234")
    code, err = _gate(capsys, worktree / "src" / "app.py")
    assert code == 2 and "TICKET GATE: NewApp v1 is still planning." in err


def test_a_worktree_under_projects_root_of_a_repo_outside_it_is_gated_by_its_folder(machine, capsys, tmp_path):
    elsewhere = tmp_path / "src" / "App"
    elsewhere.mkdir(parents=True)
    (elsewhere / "README.md").write_text("x\n", encoding="utf-8")
    worktree = _worktree(elsewhere, machine / "App-feature")
    code, err = _gate(capsys, worktree / "src" / "x.py")
    assert code == 2 and "TICKET GATE: App-feature has no version plan yet." in err


def test_an_unreadable_plan_counts_as_the_latest_version(machine, capsys):
    """v11/03 fix 10: a plan.md that can't be read is `unknown`, so the done v1 is not the latest."""
    project = _project(machine, "App", {"v1": "done"})
    (project / "specs" / "v2" / "plan.md").mkdir(parents=True)
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    exit_code, err = _gate(capsys, project / "a.py")
    assert exit_code == 2
    assert "App v2 is still unknown." in err
