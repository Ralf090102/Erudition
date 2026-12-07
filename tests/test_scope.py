"""Scopes (v5 ticket 01): the `[scopes]` manifest block and erudition/scope.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from erudition.config import load_config
from erudition.manifest import ManifestError, load_manifest
from erudition.scope import Scope, ScopeError, resolve_scope

EXAMPLE = """
[scopes]
shared = ["Memory/writing.md", "Memory/working-style.md",
          "System/Note-Interface.md", "Templates/"]
skills = ["eru-catchup", "eru-session-end", "eru-note", "tdd"]
claude_md = "System/Global-Claude-Setup/CLAUDE.scope.md"

[scopes.tuncarp]
notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]
config_dir = "~/.claude-work/.claude"

[scopes.client-b]
notes = ["01-Projects/ClientB"]
shared = ["Memory/writing.md"]
skills = ["tdd"]
claude_md = "System/ClientB.md"

[hosts.wingoat11]
scope_config_dir.tuncarp = "C:/Users/me/.claude-work/.claude"
"""


def write_manifest(vault: Path, text: str) -> None:
    (vault / "System").mkdir(parents=True, exist_ok=True)
    (vault / "System" / "machines.toml").write_text(text, encoding="utf-8")


def note(vault: Path, rel: str, note_type: str = "project") -> None:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntype: {note_type}\n---\n\n# {path.stem}\n", encoding="utf-8")


@pytest.fixture
def tuncarp(tmp_path) -> Scope:
    write_manifest(tmp_path, EXAMPLE)
    return Scope(spec=load_manifest(tmp_path).scopes["tuncarp"], vault_path=tmp_path)


# --- parsing ---------------------------------------------------------------


def test_example_block_parses_with_defaults_inherited(tmp_path):
    write_manifest(tmp_path, EXAMPLE)
    manifest = load_manifest(tmp_path)

    spec = manifest.scopes["tuncarp"]
    assert spec.notes == ("01-Projects/Tuncarp", "00-Inbox/Tuncarp")
    assert spec.shared == (
        "Memory/writing.md", "Memory/working-style.md", "System/Note-Interface.md", "Templates",
    )
    assert spec.skills == ("eru-catchup", "eru-session-end", "eru-note", "tdd")
    assert spec.claude_md == "System/Global-Claude-Setup/CLAUDE.scope.md"
    assert spec.config_dir == "~/.claude-work/.claude"


def test_a_per_scope_override_replaces_the_default_list(tmp_path):
    write_manifest(tmp_path, EXAMPLE)
    spec = load_manifest(tmp_path).scopes["client-b"]

    assert spec.shared == ("Memory/writing.md",)
    assert spec.skills == ("tdd",)
    assert spec.claude_md == "System/ClientB.md"
    assert spec.config_dir is None


def test_no_scopes_block_and_an_empty_one_are_valid(tmp_path):
    write_manifest(tmp_path, 'erudition_version = "0.6.0"\n')
    assert load_manifest(tmp_path).scopes == {}
    write_manifest(tmp_path, "[scopes]\n")
    assert load_manifest(tmp_path).scopes == {}


# --- validation ------------------------------------------------------------


@pytest.mark.parametrize(
    ("block", "fragment"),
    [
        ('[scopes.acme]\nconfig_dir = "~/x"\n', "notes"),
        ('[scopes.acme]\nnotes = []\n', "notes"),
        ('[scopes.acme]\nnotes = ["."]\n', "vault root"),
        ('[scopes.acme]\nnotes = ["/abs/Acme"]\n', "absolute"),
        ('[scopes.acme]\nnotes = ["C:/Vault/Acme"]\n', "absolute"),
        ('[scopes.acme]\nnotes = ["../Acme"]\n', "outside the vault"),
        ('[scopes.acme]\nnotes = ["01-Projects/Acme"]\nnote = ["x"]\n', "unknown key"),
    ],
)
def test_invalid_scope_raises_naming_the_scope(tmp_path, block, fragment):
    write_manifest(tmp_path, block)
    with pytest.raises(ManifestError, match="acme") as excinfo:
        load_manifest(tmp_path)
    assert fragment in str(excinfo.value)


def test_overlapping_notes_folders_raise_naming_both_scopes(tmp_path):
    write_manifest(
        tmp_path,
        '[scopes.acme]\nnotes = ["01-Projects/Acme"]\n'
        '[scopes.sub]\nnotes = ["01-Projects/Acme/Sub"]\n',
    )
    with pytest.raises(ManifestError, match="acme") as excinfo:
        load_manifest(tmp_path)
    assert "sub" in str(excinfo.value)
    assert "overlap" in str(excinfo.value)


def test_a_shared_entry_inside_another_scopes_notes_raises(tmp_path):
    write_manifest(
        tmp_path,
        '[scopes.acme]\nnotes = ["01-Projects/Acme"]\nshared = ["01-Projects/Beta/Beta.md"]\n'
        '[scopes.beta]\nnotes = ["01-Projects/Beta"]\n',
    )
    with pytest.raises(ManifestError, match="acme") as excinfo:
        load_manifest(tmp_path)
    assert "beta" in str(excinfo.value)


def test_a_shared_entry_holding_another_scopes_notes_raises(tmp_path):
    write_manifest(
        tmp_path,
        '[scopes]\nshared = ["00-Inbox"]\n'
        '[scopes.acme]\nnotes = ["01-Projects/Acme", "00-Inbox/Acme"]\n'
        '[scopes.beta]\nnotes = ["01-Projects/Beta", "00-Inbox/Beta"]\n',
    )
    with pytest.raises(ManifestError, match="00-Inbox/Beta|00-Inbox/Acme"):
        load_manifest(tmp_path)


def test_a_bad_scope_name_raises(tmp_path):
    write_manifest(tmp_path, '[scopes.Acme]\nnotes = ["01-Projects/Acme"]\n')
    with pytest.raises(ManifestError, match="Acme"):
        load_manifest(tmp_path)


# --- readable / writable ---------------------------------------------------


@pytest.mark.parametrize(
    ("rel", "readable", "writable"),
    [
        ("01-Projects/Tuncarp/Tuncarp.md", True, True),
        ("01-Projects/Tuncarp/Amblee/Amblee.md", True, True),
        ("00-Inbox/Tuncarp/capture.md", True, True),
        ("Memory/writing.md", True, False),
        ("Templates/Daily.md", True, False),
        ("Templates", True, False),
        ("02-Areas/x.md", False, False),
        ("Memory/user_profile.md", False, False),
        ("Daily/2026-12-07.md", False, False),
        ("01-Projects/TuncarpOther/x.md", False, False),
        ("01-Projects", False, False),
        ("", False, False),
        (".", False, False),
        ("01-Projects/Tuncarp/../../02-Areas/x.md", False, False),
        ("../outside.md", False, False),
        ("/etc/passwd", False, False),
        ("C:/Windows/win.ini", False, False),
        ("01-Projects\\Tuncarp\\Tuncarp.md", True, True),
        ("Memory\\writing.md", True, False),
        ("./01-Projects/Tuncarp/./Tuncarp.md", True, True),
    ],
)
def test_readable_writable_truth_table(tuncarp, rel, readable, writable):
    assert tuncarp.readable(rel) is readable
    assert tuncarp.writable(rel) is writable


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-sensitive filesystem")
def test_paths_compare_case_insensitively_off_linux(tuncarp):
    assert tuncarp.writable("01-projects/tuncarp/Tuncarp.md")


def _link_dir(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))  # type: ignore[attr-defined]
    else:
        os.symlink(target, link, target_is_directory=True)


def test_a_link_inside_notes_pointing_outside_is_neither(tmp_path, tuncarp):
    areas = tmp_path / "02-Areas"
    areas.mkdir()
    (areas / "secret.md").write_text("personal\n", encoding="utf-8")
    link = tmp_path / "01-Projects" / "Tuncarp" / "escape"
    link.parent.mkdir(parents=True)
    try:
        _link_dir(link, areas)
    except OSError as exc:
        pytest.skip(f"can't create a directory link here: {exc}")

    assert (link / "secret.md").is_file()
    assert not tuncarp.readable("01-Projects/Tuncarp/escape/secret.md")
    assert not tuncarp.writable("01-Projects/Tuncarp/escape/secret.md")
    assert not tuncarp.writable("01-Projects/Tuncarp/escape/new.md")


# --- covers_folder ---------------------------------------------------------


@pytest.mark.parametrize(
    ("folder", "expected"),
    [
        ("01-Projects", "contains"),
        ("", "contains"),
        ("Memory", "contains"),
        ("01-Projects/Tuncarp", "inside"),
        ("01-Projects/Tuncarp/Amblee", "inside"),
        ("Templates", "inside"),
        ("02-Areas", "outside"),
        ("Daily", "outside"),
        ("../x", "outside"),
    ],
)
def test_covers_folder(tuncarp, folder, expected):
    assert tuncarp.covers_folder(folder) == expected


# --- projects --------------------------------------------------------------


def test_projects_finds_depth_one_and_two_project_notes_only(tmp_path, tuncarp):
    note(tmp_path, "01-Projects/Tuncarp/Tuncarp.md")
    note(tmp_path, "01-Projects/Tuncarp/Amblee/Amblee.md")
    note(tmp_path, "01-Projects/Tuncarp/Amblee-Rewrite/Amblee-Rewrite.md")
    note(tmp_path, "01-Projects/Tuncarp/Brand/Brand.md", note_type="resource")
    note(tmp_path, "01-Projects/Tuncarp/Amblee/Deep/Deep.md")
    note(tmp_path, "01-Projects/Erudition/Erudition.md")

    assert sorted(tuncarp.projects()) == ["Amblee", "Amblee-Rewrite", "Tuncarp"]


def test_projects_drops_a_name_a_note_outside_the_scope_shares(tmp_path, tuncarp):
    note(tmp_path, "01-Projects/Tuncarp/Tuncarp.md")
    note(tmp_path, "01-Projects/Tuncarp/Website/Website.md")
    note(tmp_path, "01-Projects/Website/Website.md")

    assert tuncarp.projects() == ["Tuncarp"]


def test_projects_is_read_fresh_each_call(tmp_path, tuncarp):
    assert tuncarp.projects() == []
    note(tmp_path, "01-Projects/Tuncarp/Tuncarp.md")
    assert tuncarp.projects() == ["Tuncarp"]


# --- config_dir ------------------------------------------------------------


def test_host_override_wins_over_config_dir(tmp_path, tuncarp):
    manifest = load_manifest(tmp_path)
    assert tuncarp.config_dir(manifest.host("wingoat11")) == Path(
        "C:/Users/me/.claude-work/.claude"
    )


def test_config_dir_expands_home(tuncarp):
    assert tuncarp.config_dir({"projects_root": "D:/x"}) == Path.home() / ".claude-work/.claude"
    assert tuncarp.config_dir(None) == Path.home() / ".claude-work/.claude"


# --- resolve_scope ---------------------------------------------------------


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name in ("ERUDITION_CONFIG", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path))
    home = tmp_path.parent / f"{tmp_path.name}-home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    write_manifest(tmp_path, EXAMPLE)
    return monkeypatch


def test_unset_scope_is_personal_mode(tmp_path, env):
    config = load_config()
    assert config.scope is None
    assert resolve_scope(config, load_manifest(tmp_path)) is None


def test_empty_scope_counts_as_unset(tmp_path, env):
    env.setenv("ERUDITION_SCOPE", "  ")
    assert resolve_scope(load_config(), load_manifest(tmp_path)) is None


def test_known_scope_resolves(tmp_path, env):
    env.setenv("ERUDITION_SCOPE", "tuncarp")
    scope = resolve_scope(load_config(), load_manifest(tmp_path))
    assert scope is not None and scope.name == "tuncarp"


def test_unknown_scope_raises_listing_known_names(tmp_path, env):
    env.setenv("ERUDITION_SCOPE", "acme")
    with pytest.raises(ScopeError, match="acme") as excinfo:
        resolve_scope(load_config(), load_manifest(tmp_path))
    assert "client-b, tuncarp" in str(excinfo.value)


def test_scope_is_never_read_from_erudition_toml(tmp_path, env):
    cfg = tmp_path / "erudition.toml"
    cfg.write_text('scope = "tuncarp"\n', encoding="utf-8")
    env.setenv("ERUDITION_CONFIG", str(cfg))
    assert load_config().scope is None
