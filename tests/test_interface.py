"""Unit tests for erudition/interface.py: the vault's declared note interface."""

import dataclasses
from datetime import date
from pathlib import Path

import pytest

from erudition.interface import (
    Folders,
    InterfaceError,
    LogSpec,
    MemorySpec,
    RenderSpec,
    Tier,
    load_interface,
)
from erudition.manifest import Manifest, ManifestError, load_manifest

FIXTURE_VAULT = Path(__file__).parent / "fixtures" / "vault"
FIXTURE_REL = "System/note-interface.toml"


@pytest.fixture
def interface():
    return load_interface(FIXTURE_VAULT, Manifest(notes_interface=FIXTURE_REL))


def _write(vault, rel, body):
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


# --- loading ---------------------------------------------------------------


def test_manifest_notes_key_names_the_interface(tmp_path):
    _write(tmp_path, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')

    assert load_manifest(tmp_path).notes_interface == "System/note-interface.toml"


def test_no_notes_key_means_no_interface(tmp_path):
    assert load_manifest(tmp_path).notes_interface is None
    assert load_interface(tmp_path, Manifest()) is None


def test_fixture_sections_are_typed(interface):
    assert interface.path == FIXTURE_VAULT / FIXTURE_REL
    assert interface.folders.projects == "01-Projects"
    assert interface.folders.daily_template == "Templates/Daily.md"

    project = interface.types["project"]
    assert project.required == ("type", "status", "blocked")
    assert project.enums == {"status": ("building", "paused", "done")}
    assert project.sections == ("Why", "State", "Objectives", "Decisions", "Links")
    assert project.optional_sections == ("Milestones", "Gotchas")
    assert project.tier == "note"

    assert interface.tiers["note"] == Tier(4.0, 8.0, 12.0)
    assert interface.tiers["CLAUDE.md"] == Tier(6.0, 8.0, 10.0)
    assert interface.exempt == ("00-Inbox/", "Templates/", "System/Setup/", "Memory/")
    assert interface.log.allows("manual")
    assert interface.log.allows("auto:session@win")
    assert not interface.log.allows("auto:cron")
    assert interface.render.current == "CURRENT.md"


def test_defaults_fill_omitted_keys(interface):
    assert interface.folders.memory == Folders.memory
    assert interface.folders.archive == Folders.archive
    assert interface.folders.threads == Folders.threads
    assert interface.memory == MemorySpec(require_sessions=True, require_provenance=False)
    assert interface.render.dashboard == RenderSpec.dashboard
    assert interface.render.installed == RenderSpec.installed


def test_empty_file_is_all_defaults(tmp_path):
    _write(tmp_path, "iface.toml", "")

    loaded = load_interface(tmp_path, Manifest(notes_interface="iface.toml"))

    assert loaded.folders == Folders()
    assert loaded.locations == {} and loaded.types == {} and loaded.tiers == {}
    assert loaded.exempt == ()
    assert loaded.log == LogSpec()
    assert loaded.memory == MemorySpec()
    assert loaded.render == RenderSpec()


def test_missing_file_names_the_path(tmp_path):
    with pytest.raises(InterfaceError, match="nope.toml"):
        load_interface(tmp_path, Manifest(notes_interface="System/nope.toml"))


def test_malformed_toml_names_the_path(tmp_path):
    _write(tmp_path, "System/bad.toml", "[types.project\n")

    with pytest.raises(InterfaceError, match="bad.toml"):
        load_interface(tmp_path, Manifest(notes_interface="System/bad.toml"))


@pytest.mark.parametrize(
    ("body", "where"),
    [
        ("[types.project]\nrequired = \"type\"\n", "types.project.required"),
        ("[tiers.note]\nideal = 4\ncaution = 8\n", "tiers.note needs action"),
        ("[memory]\nrequire_sessions = \"yes\"\n", "memory.require_sessions"),
        ("folders = 3\n", "folders must be a table"),
        ("[locations]\n\"a/*.md\" = 1\n", "locations"),
        ("[types]\nproject = 1\n", "types.project must be a table"),
        ("[tiers]\nnote = 1\n", "tiers.note must be a table"),
    ],
)
def test_wrong_shapes_raise_one_line_error_with_path(tmp_path, body, where):
    _write(tmp_path, "iface.toml", body)

    with pytest.raises(InterfaceError) as excinfo:
        load_interface(tmp_path, Manifest(notes_interface="iface.toml"))

    message = str(excinfo.value)
    assert "iface.toml" in message and where in message
    assert "\n" not in message


# --- type_for ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("01-Projects/Alpha/Alpha.md", "project"),
        ("01-Projects\\Alpha\\Alpha.md", "project"),
        ("02-Areas/Health/Health.md", "area"),
        ("03-Resources/Tools/Deep/Note.md", "resource"),
        ("03-Resources/Top.md", "resource"),
        ("System/Note-Interface.md", "resource"),
        ("Daily/2026-12/2026-12-05.md", "daily"),
        # Unmapped: a side file in a project, a project file one level too
        # deep, a folder name that only looks like the file's, a non-.md file.
        ("01-Projects/Alpha/Alpha-Decisions.md", None),
        ("01-Projects/Alpha/sub/Alpha.md", None),
        ("01-Projects/Alpha/alpha.md", None),
        ("03-Resources/image.png", None),
        ("README.md", None),
        # Exempt.
        ("00-Inbox/idea.md", None),
        ("Templates/Project.md", None),
        ("Memory/MEMORY.md", None),
        ("System/Setup/CLAUDE.md", None),
    ],
)
def test_type_for(interface, path, expected):
    assert interface.type_for(path) == expected


def test_folder_names_with_glob_characters_match_literally(tmp_path):
    _write(tmp_path, "i.toml", '[locations]\n"P/*/{folder}.md" = "project"\n"**/{folder}.md" = "area"\n')
    loaded = load_interface(tmp_path, Manifest(notes_interface="i.toml"))

    assert loaded.type_for("P/[x]/[x].md") == "project"
    assert loaded.type_for("P/[x]/x.md") is None
    assert loaded.type_for("top.md") is None


def test_is_exempt_covers_the_folder_itself(interface):
    assert interface.is_exempt("00-Inbox")
    assert not interface.is_exempt("00-Inbox-old/x.md")
    assert dataclasses.replace(interface, exempt=("03-Resources/",)).type_for("03-Resources/Top.md") is None


def test_tier_for_type_and_kind(interface):
    assert interface.tier_for("project") == Tier(4.0, 8.0, 12.0)
    assert interface.tier_for("resource") == Tier(8.0, 12.0, 16.0)
    assert interface.tier_for("CLAUDE.md") == Tier(6.0, 8.0, 10.0)
    assert interface.tier_for("daily") is None


# --- Daily path pattern ---------------------------------------------------------


def test_daily_path_formats_a_date(interface):
    assert interface.daily_path(date(2026, 1, 9)) == "Daily/2026-01/2026-01-09.md"


def test_daily_date_parses_back(interface):
    day = date(2026, 12, 5)
    assert interface.daily_date(interface.daily_path(day)) == day
    assert interface.daily_date("Daily\\2026-12\\2026-12-05.md") == day


@pytest.mark.parametrize(
    "path",
    [
        "Daily/2026-12/2026-11-05.md",  # folder and file disagree
        "Daily/2026-02/2026-02-30.md",  # no such day
        "Daily/2026-12/notes.md",
        "01-Projects/Alpha/Alpha.md",
    ],
)
def test_daily_date_rejects_non_daily_paths(interface, path):
    assert interface.daily_date(path) is None


def test_a_broken_access_table_is_not_read_as_no_accounts(tmp_path):
    """`load_manifest` refuses such a manifest, so this one is built by hand:
    the access error reaches the caller instead of switching the account
    checks (lint L15) off."""
    _write(tmp_path, "i.toml", "")
    manifest = Manifest(notes_interface="i.toml", access_source={"accounts": {}})

    with pytest.raises(ManifestError, match=r"need an \[access\] table"):
        load_interface(tmp_path, manifest)


def test_an_interface_with_a_byte_order_mark_is_read_as_without(tmp_path):
    manifest = Manifest(notes_interface="System/marked.toml")
    text = '[folders]\nprojects = "10-Work"\n'
    _write(tmp_path, "System/marked.toml", text)
    plain = load_interface(tmp_path, manifest)
    _write(tmp_path, "System/marked.toml", "\ufeff" + text)
    assert load_interface(tmp_path, manifest) == plain
    assert plain is not None and plain.folders.projects == "10-Work"


@pytest.mark.parametrize(("encoding", "line"), [("utf-16", 1), ("cp1252", 2)])
def test_an_interface_in_another_encoding_is_said_with_its_line(tmp_path, encoding, line):
    path = tmp_path / "System/other.toml"
    path.parent.mkdir()
    path.write_text("[folders]\n# für\n", encoding=encoding)
    with pytest.raises(InterfaceError, match=rf"^System/other\.toml isn't UTF-8 text \(line {line}\)\. Save it as UTF-8\.$"):
        load_interface(tmp_path, Manifest(notes_interface="System/other.toml"))


@pytest.mark.parametrize("tag, allowed", [
    ("manual, tundra", True),
    ("auto:session@win, acme-2", True),
    ("manual, Tundra", False),
    ("manual, see PR 12", False),
    ("manual,", False),
])
def test_a_comma_suffix_must_be_shaped_like_an_account(tag, allowed):
    assert LogSpec(("manual", "auto:*")).allows(tag) is allowed
