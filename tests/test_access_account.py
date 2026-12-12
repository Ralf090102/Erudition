"""Who is running (v6 ticket 02): current_account, run_as, approval_line."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from erudition import access, cli
from erudition.access import (
    NOT_APPROVED,
    AccessRefused,
    Account,
    approval_line,
    current_account,
    load_lock,
    run_as,
    write_lock,
)
from erudition.manifest import load_manifest

MANIFEST = """\
[access]
schema = 2

[accounts.personal]
github = ["Me"]

[accounts.tuncarp]
config_dir = '{work}'
grants = [
  {{ zone = "professional/tuncarp", allow = ["read", "write", "log"] }},
  {{ zone = "shared/reference", allow = ["read"] }},
]

[zones."professional/tuncarp"]
notes = ["01-Projects/Tuncarp"]

[zones."shared/reference"]
notes = ["Memory/writing.md"]

[hosts.box]
projects_root = '{code}'
"""


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "box")
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    vault, work = tmp_path / "vault", tmp_path / "work-config"
    work.mkdir()
    (vault / "System").mkdir(parents=True)
    write(vault, MANIFEST.format(work=work.as_posix(), code=(tmp_path / "code").as_posix()))
    write_lock(vault, load_manifest(vault).access)
    return {"vault": vault, "work": work, "home": home, "tmp": tmp_path, "mp": monkeypatch}


def write(vault: Path, text: str) -> None:
    (vault / "System" / "machines.toml").write_text(text, encoding="utf-8")


def edit(vault: Path, old: str, new: str) -> None:
    path = vault / "System" / "machines.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


TUNCARP = Account("tuncarp", "account")


# --- current_account ------------------------------------------------------------


def test_unset_env_is_personal(world):
    assert current_account(world["vault"]) == access.PERSONAL_IDENTITY


def test_env_naming_the_work_folder_is_tuncarp(world):
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    assert current_account(world["vault"]) == TUNCARP


@pytest.mark.parametrize("spell", ["{work}/", "{work}//", "{work}/./"])
def test_env_spellings_of_the_work_folder(world, spell):
    world["mp"].setenv("CLAUDE_CONFIG_DIR", spell.format(work=world["work"]))
    assert current_account(world["vault"]) == TUNCARP


def test_tilde_env_matches(world):
    folder = world["home"] / ".claude-work"
    folder.mkdir()
    edit(world["vault"], f"config_dir = '{world['work'].as_posix()}'", "config_dir = '~/.claude-work'")
    write_lock(world["vault"], load_manifest(world["vault"]).access)
    world["mp"].setenv("CLAUDE_CONFIG_DIR", "~/.claude-work")
    assert current_account(world["vault"]) == TUNCARP


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-sensitive filesystem")
def test_env_in_another_case_matches_off_linux(world):
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]).upper())
    assert current_account(world["vault"]) == TUNCARP


def test_transcript_inside_the_work_folder_is_tuncarp(world):
    transcript = world["work"] / "projects" / "-x" / "s.jsonl"
    assert current_account(world["vault"], str(transcript)) == TUNCARP
    edit(world["vault"], f"config_dir = '{world['work'].as_posix()}'", "config_dir = '~/.claude/work'")
    write_lock(world["vault"], load_manifest(world["vault"]).access)
    assert current_account(world["vault"], str(world["home"] / ".claude/work/projects/s.jsonl")) == TUNCARP


def test_transcript_beats_env(world):
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["home"] / ".claude"))
    assert current_account(world["vault"], str(world["work"] / "projects/s.jsonl")) == TUNCARP
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    personal = world["home"] / ".claude" / "projects" / "s.jsonl"
    assert current_account(world["vault"], str(personal)) == access.PERSONAL_IDENTITY


def test_a_transcript_in_no_known_folder_falls_back_to_env(world):
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    assert current_account(world["vault"], str(world["tmp"] / "elsewhere/s.jsonl")) == TUNCARP


def test_lock_recorded_custom_personal_folder_is_personal(world):
    custom = world["tmp"] / "my-claude"
    custom.mkdir()
    edit(world["vault"], '[accounts.personal]\n', f"[accounts.personal]\nconfig_dir = '{custom.as_posix()}'\n")
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(custom))
    assert current_account(world["vault"]).kind == "foreign"
    with pytest.raises(AccessRefused):
        write_lock(world["vault"], load_manifest(world["vault"]).access)
    world["mp"].delenv("CLAUDE_CONFIG_DIR")
    write_lock(world["vault"], load_manifest(world["vault"]).access)
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(custom))
    assert current_account(world["vault"]) == access.PERSONAL_IDENTITY
    world["mp"].setenv("ERUDITION_VAULT_PATH", str(world["vault"]))
    world["mp"].chdir(world["tmp"])
    assert cli.account_refusal("erudition doctor", []) is None
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    assert cli.account_refusal("erudition doctor", []) == (
        "Refused: only the personal account can run erudition doctor (this is tuncarp).")
    world["mp"].delenv("ERUDITION_VAULT_PATH")
    world["mp"].chdir(world["vault"])
    assert cli.account_refusal("erudition doctor", []) == (
        "Refused: only the personal account can run erudition doctor (this is tuncarp).")


def test_unknown_folder_is_foreign(world):
    other = world["tmp"] / "client"
    other.mkdir()
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(other))
    assert current_account(world["vault"]) == access.FOREIGN


def test_no_lock_only_unset_or_dot_claude_is_personal(world):
    (world["vault"] / access.LOCK_PATH).unlink()
    assert current_account(world["vault"]) == access.PERSONAL_IDENTITY
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["home"] / ".claude"))
    assert current_account(world["vault"]) == access.PERSONAL_IDENTITY
    assert cli.account_refusal("erudition doctor", ["--vault", str(world["vault"])]) is None
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    assert current_account(world["vault"]) == access.FOREIGN
    assert current_account(world["vault"], str(world["work"] / "projects/s.jsonl")) == access.FOREIGN


@pytest.mark.parametrize("how", ["unreadable", "hash_mismatch"])
def test_a_problem_lock_and_a_transcript_outside_the_personal_folder_is_foreign(world, how):
    """With no readable lock no work folder is known, so a transcript outside
    the personal folder may be a work account's: it is foreign, whatever
    CLAUDE_CONFIG_DIR says. A vault with no lock has approved no account and
    keeps the environment's answer."""
    lock = world["vault"] / access.LOCK_PATH
    text = lock.read_text(encoding="utf-8")
    broken = "not = [valid" if how == "unreadable" else text.replace('allow = ["read"]', 'allow = ["read", "write"]')
    lock.write_text(broken, encoding="utf-8")
    assert load_lock(world["vault"]).kind == how
    work_transcript = str(world["work"] / "projects/s.jsonl")
    personal_transcript = str(world["home"] / ".claude/projects/s.jsonl")
    for env in (None, world["home"] / ".claude"):
        if env:
            world["mp"].setenv("CLAUDE_CONFIG_DIR", str(env))
        assert current_account(world["vault"], work_transcript) == access.FOREIGN
        assert current_account(world["vault"], personal_transcript) == access.PERSONAL_IDENTITY
        assert current_account(world["vault"]) == access.PERSONAL_IDENTITY
    world["mp"].delenv("CLAUDE_CONFIG_DIR")
    lock.unlink()
    assert current_account(world["vault"], work_transcript) == access.PERSONAL_IDENTITY


def test_live_manifest_making_the_work_folder_personal_changes_nothing(world):
    edit(world["vault"], f"config_dir = '{world['work'].as_posix()}'", "config_dir = '~/.claude-moved'")
    edit(world["vault"], "[accounts.personal]\n", f"[accounts.personal]\nconfig_dir = '{world['work'].as_posix()}'\n")
    assert load_manifest(world["vault"]).access.accounts["personal"].config_dir == world["work"].as_posix()
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    assert current_account(world["vault"]) == TUNCARP


def test_an_account_in_the_manifest_but_not_the_lock_is_foreign(world):
    acme = world["tmp"] / "acme-config"
    acme.mkdir()
    edit(world["vault"], "[zones.", f"[accounts.acme]\nconfig_dir = '{acme.as_posix()}'\n\n[zones.")
    assert "acme" in load_manifest(world["vault"]).access.accounts
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(acme))
    assert current_account(world["vault"]) == access.FOREIGN


# --- run_as ---------------------------------------------------------------------------


def test_personal_may_narrow_and_reads_the_lock_table(world):
    vault = world["vault"]
    lock = load_lock(vault)
    assert run_as(access.PERSONAL_IDENTITY, None, lock) is None
    assert run_as(access.PERSONAL_IDENTITY, "personal", lock) is None
    assert run_as(access.PERSONAL_IDENTITY, "tuncarp", lock) == "tuncarp"


def test_personal_narrowing_to_an_unknown_account_names_the_approved_ones(world):
    with pytest.raises(AccessRefused, match="approved accounts: tuncarp"):
        run_as(access.PERSONAL_IDENTITY, "acme", load_lock(world["vault"]))


def test_tuncarp_runs_only_as_itself(world):
    lock = load_lock(world["vault"])
    assert run_as(TUNCARP, None, lock) == "tuncarp"
    assert run_as(TUNCARP, "tuncarp", lock) == "tuncarp"
    for other in ("personal", "acme"):
        with pytest.raises(AccessRefused, match="this Claude account is tuncarp"):
            run_as(TUNCARP, other, lock)


def test_a_hook_asked_for_personal_mode_in_tuncarp_does_nothing(world):
    with pytest.raises(AccessRefused, match="personal mode skipped: this Claude account is tuncarp"):
        run_as(TUNCARP, None, load_lock(world["vault"]), hook=True)


def test_foreign_never_narrows(world):
    lock = load_lock(world["vault"])
    with pytest.raises(AccessRefused) as excinfo:
        run_as(access.FOREIGN, "tuncarp", lock)
    assert str(excinfo.value) == NOT_APPROVED
    with pytest.raises(AccessRefused, match="not the personal Claude account"):
        run_as(access.FOREIGN, None, lock)


# --- write_lock and the approval line ------------------------------------------------


def test_write_lock_refuses_from_the_work_account(world):
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    before = (world["vault"] / access.LOCK_PATH).read_bytes()
    with pytest.raises(AccessRefused, match="only the personal account"):
        write_lock(world["vault"], load_manifest(world["vault"]).access)
    assert (world["vault"] / access.LOCK_PATH).read_bytes() == before


def test_approval_line(world):
    vault = world["vault"]
    assert approval_line(vault, load_manifest(vault)) is None
    edit(vault, '{ zone = "shared/reference", allow = ["read"] }', '{ zone = "shared/reference", allow = ["read", "write"] }')
    assert approval_line(vault, load_manifest(vault)) == 'access table changed: run "erudition access approve"'
    (vault / access.LOCK_PATH).unlink()
    assert approval_line(vault, load_manifest(vault)) == 'access.lock missing: run "erudition access approve"'


def test_no_approval_line_on_a_vault_without_access_or_a_lock(tmp_path):
    (tmp_path / "System").mkdir()
    write(tmp_path, 'erudition_version = "0.7.0"\n')
    assert approval_line(tmp_path, load_manifest(tmp_path)) is None
