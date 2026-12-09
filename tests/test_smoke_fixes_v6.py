"""Bugs the v6 smoke run (ticket 10) found in real sessions.

A work account's hooks live in its user-level settings, so they fire in every
repo, where $CLAUDE_PROJECT_DIR is the repo, not the vault. Its settings carry
no ERUDITION_VAULT_PATH (only its MCP entry does): the vault comes from the
user config file `erudition bootstrap` writes. The account must still be
decided against that vault's lock, not against a lock the repo doesn't have.
"""

from __future__ import annotations

import pytest
from repo_world import build, guard

from erudition import hooks


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    config = world.home / ".config" / "erudition" / "erudition.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"vault_path = '{world.vault.as_posix()}'\n", encoding="utf-8")
    return world


@pytest.fixture
def in_repo(world, monkeypatch):
    def enter(name: str):
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.code / name))
        monkeypatch.chdir(world.code / name)
        return world.code / name
    return enter


def test_git_guard_in_a_work_repo_allows_the_work_account(world, in_repo, capsys):
    repo = in_repo("Playground")
    code, err = guard(capsys, "git commit -m x", repo, world.work_transcript)
    assert (code, err) == (0, "")


def test_git_guard_in_a_personal_repo_names_the_work_account(world, in_repo, capsys):
    repo = in_repo("Kioku")
    code, err = guard(capsys, "git commit -m x", repo, world.work_transcript)
    assert code == 2 and "tuncarp can't commit to Kioku" in err


def test_a_scoped_hook_in_a_repo_runs_as_the_work_account(world, in_repo):
    in_repo("Playground")
    assert hooks._active_scope("tuncarp", {"transcript_path": world.work_transcript}, "session-start") == "tuncarp"


def test_without_a_configured_vault_the_project_folder_is_still_the_vault(world, monkeypatch):
    (world.home / ".config" / "erudition" / "erudition.toml").unlink()
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.vault))
    assert hooks._active_scope("tuncarp", {"transcript_path": world.work_transcript}, "session-start") == "tuncarp"
