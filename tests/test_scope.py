"""Scopes (v5 ticket 01): erudition/scope.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from erudition.bootstrap import Scope
from erudition.config import load_config

def note(vault: Path, rel: str, note_type: str = "project") -> None:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntype: {note_type}\n---\n\n# {path.stem}\n", encoding="utf-8")


@pytest.fixture
def tundra(tmp_path) -> Scope:
    return Scope("tundra", ("01-Projects/Tundra", "00-Inbox/Tundra"), vault_path=tmp_path)


# --- readable / writable ---------------------------------------------------


READABLE_WRITABLE_CASES = [
    ("01-Projects/Tundra/Tundra.md", True, True),
    ("01-Projects/Tundra/Amber/Amber.md", True, True),
    ("00-Inbox/Tundra/capture.md", True, True),
    ("Memory/writing.md", True, False),
    ("Templates/Daily.md", True, False),
    ("Templates", True, False),
    ("02-Areas/x.md", False, False),
    ("Memory/user_profile.md", False, False),
    ("Daily/2026-12-07.md", False, False),
    ("01-Projects/TundraOther/x.md", False, False),
    ("01-Projects", False, False),
    ("", False, False),
    (".", False, False),
    ("01-Projects/Tundra/../../02-Areas/x.md", False, False),
    ("../outside.md", False, False),
    ("/etc/passwd", False, False),
    ("C:/Windows/win.ini", False, False),
    ("01-Projects\\Tundra\\Tundra.md", True, True),
    ("Memory\\writing.md", True, False),
    ("./01-Projects/Tundra/./Tundra.md", True, True),
]


@pytest.mark.parametrize(("rel", "readable", "writable"), READABLE_WRITABLE_CASES)
def test_readable_writable_truth_table(tundra, rel, readable, writable):
    assert tundra.writable(rel) is writable


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-sensitive filesystem")
def test_paths_compare_case_insensitively_off_linux(tundra):
    assert tundra.writable("01-projects/tundra/Tundra.md")


def _link_dir(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))  # type: ignore[attr-defined]
    else:
        os.symlink(target, link, target_is_directory=True)


def test_a_link_inside_notes_pointing_outside_is_neither(tmp_path, tundra):
    areas = tmp_path / "02-Areas"
    areas.mkdir()
    (areas / "secret.md").write_text("personal\n", encoding="utf-8")
    link = tmp_path / "01-Projects" / "Tundra" / "escape"
    link.parent.mkdir(parents=True)
    try:
        _link_dir(link, areas)
    except OSError as exc:
        pytest.skip(f"can't create a directory link here: {exc}")

    assert (link / "secret.md").is_file()
    assert not tundra.writable("01-Projects/Tundra/escape/secret.md")
    assert not tundra.writable("01-Projects/Tundra/escape/new.md")
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    _link_dir(link.parent / "away", outside)
    assert tundra.writable("01-Projects/Tundra/away/new.md") is False


# --- projects --------------------------------------------------------------


def test_projects_finds_depth_one_and_two_project_notes_only(tmp_path, tundra):
    note(tmp_path, "01-Projects/Tundra/Tundra.md")
    note(tmp_path, "01-Projects/Tundra/Amber/Amber.md")
    note(tmp_path, "01-Projects/Tundra/Amber-Rewrite/Amber-Rewrite.md")
    note(tmp_path, "01-Projects/Tundra/Brand/Brand.md", note_type="resource")
    note(tmp_path, "01-Projects/Tundra/Amber/Deep/Deep.md")
    note(tmp_path, "01-Projects/Erudition/Erudition.md")

    assert sorted(tundra.projects()) == ["Amber", "Amber-Rewrite", "Tundra"]


def test_projects_drops_a_name_a_note_outside_the_scope_shares(tmp_path, tundra):
    note(tmp_path, "01-Projects/Tundra/Tundra.md")
    note(tmp_path, "01-Projects/Tundra/Website/Website.md")
    note(tmp_path, "01-Projects/Website/Website.md")

    assert tundra.projects() == ["Tundra"]


def test_projects_drops_a_shared_name_whatever_its_unicode_form(tmp_path, tundra):
    note(tmp_path, "01-Projects/Tundra/Caf\u00e9/Caf\u00e9.md")
    note(tmp_path, "01-Projects/Cafe\u0301/Cafe\u0301.md")

    assert tundra.projects() == []


def test_projects_is_read_fresh_each_call(tmp_path, tundra):
    assert tundra.projects() == []
    note(tmp_path, "01-Projects/Tundra/Tundra.md")
    assert tundra.projects() == ["Tundra"]


# --- ERUDITION_SCOPE -------------------------------------------------------


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name in ("ERUDITION_CONFIG", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path))
    home = tmp_path.parent / f"{tmp_path.name}-home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return monkeypatch


def test_unset_scope_is_personal_mode(tmp_path, env):
    config = load_config()
    assert config.scope is None


def test_empty_scope_counts_as_unset(tmp_path, env):
    env.setenv("ERUDITION_SCOPE", "  ")
    assert load_config().scope is None


def test_scope_is_never_read_from_erudition_toml(tmp_path, env):
    cfg = tmp_path / "erudition.toml"
    cfg.write_text('scope = "tundra"\n', encoding="utf-8")
    env.setenv("ERUDITION_CONFIG", str(cfg))
    assert load_config().scope is None
