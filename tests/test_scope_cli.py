"""`erudition scope add|show|export`, the v5 commands kept as aliases of
`erudition access` (v5 ticket 06, v6 ticket 05), run as subprocesses."""

from __future__ import annotations

import tomllib

import pytest
from access_world import TODAY, build, cli, tree


@pytest.fixture
def world(tmp_path):
    w = build(tmp_path)
    (w.vault / "Templates/Project.md").write_text(
        "---\ntype: project\nstatus: building\n---\n\n# {{title}}\n\n## Decisions\n- {{date:YYYY-MM-DD}}: x\n",
        encoding="utf-8")
    return w


def test_add_fills_the_template_keeps_the_manifest_and_a_rerun_after_a_crash_finishes_the_folders(world, tmp_path):
    """A crash after the manifest write leaves the tables but no folders; the
    rerun creates them and leaves the manifest alone."""
    manifest = world.manifest.read_text(encoding="utf-8")
    result = cli(world, "scope", "add", "Acme")
    assert result.returncode == 0, result.stdout
    note = (world.vault / "01-Projects/Acme/Acme.md").read_text(encoding="utf-8")
    assert "# Acme" in note and f"- {TODAY.isoformat()}: x" in note and "{{" not in note
    assert "erudition bootstrap --scope acme" in result.stdout
    after = world.manifest.read_text(encoding="utf-8")
    assert after.startswith(manifest.rstrip("\n"))
    assert tomllib.loads(after)["accounts"]["acme"]["config_dir"] == "~/.claude-acme/.claude"
    out = tmp_path / "out"
    result = cli(world, "scope", "export", "acme", "--out", str(out))
    assert result.returncode == 0, result.stdout
    assert "No Log lines for this zone." in (out / "Log.md").read_text(encoding="utf-8")
    assert {"01-Projects/Acme/Acme.md", "README.md", "Log.md"} <= set(tree(out))
    for rel in ("01-Projects/Acme/Acme.md", "00-Inbox/Acme/.gitkeep"):
        (world.vault / rel).unlink()
    (world.vault / "00-Inbox/Acme").rmdir()
    before = world.manifest.read_bytes()
    result = cli(world, "scope", "add", "Acme")
    assert result.returncode == 0 and "already exists; finished its folders" in result.stdout
    assert (world.vault / "01-Projects/Acme/Acme.md").is_file() and (world.vault / "00-Inbox/Acme/.gitkeep").is_file()
    assert world.manifest.read_bytes() == before


def test_add_adopts_an_existing_folder(world):
    (world.vault / "01-Projects/Beta").mkdir()
    (world.vault / "01-Projects/Beta/Beta.md").write_text("mine\n", encoding="utf-8")
    result = cli(world, "scope", "add", "Beta")
    assert result.returncode == 0 and "Adopted" in result.stdout
    assert (world.vault / "01-Projects/Beta/Beta.md").read_text(encoding="utf-8") == "mine\n"


def test_add_of_an_overlapping_zone_or_a_name_that_is_no_account_id_fails_and_restores(world):
    before = world.manifest.read_bytes()
    for name, said in [("Kioku", "Nothing changed"), ("Café", "Pick another name"), ("personal", "Pick another name"),
                       ("Skills", "Pick another name")]:
        result = cli(world, "scope", "add", name)
        assert result.returncode == 1 and said in result.stdout
        assert world.manifest.read_bytes() == before


def test_show_unknown_account_fails(world):
    result = cli(world, "scope", "show", "nope")
    assert result.returncode == 1 and "Known accounts: personal, tuncarp" in result.stdout


def test_export_into_a_non_empty_folder_refuses(world, tmp_path):
    out = tmp_path / "full"
    out.mkdir()
    (out / "x").write_text("x", encoding="utf-8")
    result = cli(world, "scope", "export", "tuncarp", "--out", str(out))
    assert result.returncode == 1 and "not an empty folder" in result.stdout
