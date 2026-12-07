"""`erudition scope add|show|export` (v5 ticket 06), run as subprocesses."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from erudition import scope_cli
from erudition.manifest import load_manifest

TODAY = dt.date.today()
MANIFEST = """\
# Machine manifest: keep this comment exactly.
[notes]
interface = "System/note-interface.toml"   # inline comment stays too

[scopes]
shared = ["Memory/writing.md"]

[scopes.tuncarp]
notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]
config_dir = "~/.claude-work/.claude"
"""
INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def vault(tmp_path):
    v = tmp_path / "vault"
    _write(v / "System/machines.toml", MANIFEST)
    _write(v / "System/note-interface.toml", INTERFACE)
    _write(v / "Templates/Project.md", "---\ntype: project\nstatus: building\n---\n\n# {{title}}\n\n## Decisions\n- {{date:YYYY-MM-DD}}: x\n")
    _write(v / "Memory/writing.md", "Write plainly.\n")
    _write(v / "Memory/user_profile.md", "Private profile.\n")
    for rel, body in (
        ("01-Projects/Tuncarp/Tuncarp.md", "Secret agency body text.\n"),
        ("01-Projects/Tuncarp/Amblee/Amblee.md", "Amblee body.\n"),
        ("01-Projects/Tuncarp/Amblee-Rewrite/Amblee-Rewrite.md", "Rewrite body.\n"),
    ):
        _write(v / rel, f"---\ntype: project\n---\n\n{body}")
    _write(v / "01-Projects/Tuncarp/Brand/guide.md", "---\ntype: resource\n---\n\nBrand.\n")
    _write(v / "02-Areas/Fitness/Fitness.md", "---\ntype: area\n---\n\nFitness plan.\n")
    old = TODAY.replace(day=1) - dt.timedelta(days=1)
    _write(v / f"Daily/{old.isoformat()}.md", "## Log\n- [[Tuncarp]] kickoff (manual)\n- [[Fitness]] ran 5k (manual)\n")
    _write(v / f"Daily/{TODAY.isoformat()}.md",
           "## Log\n- [[Amblee]] fixed deploy (manual)\n- [[Fitness]] swam (manual)\n\n## Log (pending)\n"
           "- [[Amblee]] draft (auto:session) ^abcd1234\n")
    return v


def _cli(vault: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ERUDITION_")}
    env["PYTHONIOENCODING"] = "utf-8"
    home = vault.parent / "home"
    home.mkdir(exist_ok=True)
    env["HOME"] = env["USERPROFILE"] = str(home)
    return subprocess.run(
        [sys.executable, "-m", "erudition", "scope", *args, "--vault", str(vault)],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
    )


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- add -------------------------------------------------------------------


def test_add_appends_the_block_and_creates_the_folders(vault):
    before = (vault / "System/machines.toml").read_text(encoding="utf-8")
    result = _cli(vault, "add", "Acme")
    assert result.returncode == 0, result.stdout + result.stderr
    after = (vault / "System/machines.toml").read_text(encoding="utf-8")
    assert after.startswith(before)
    assert '[scopes.acme]\nnotes = ["01-Projects/Acme", "00-Inbox/Acme"]\nconfig_dir = "~/.claude-acme/.claude"\n' in after
    note = (vault / "01-Projects/Acme/Acme.md").read_text(encoding="utf-8")
    assert "# Acme" in note and f"- {TODAY.isoformat()}: x" in note and "{{" not in note
    assert (vault / "00-Inbox/Acme/.gitkeep").is_file()
    assert load_manifest(vault).scopes["acme"].notes == ("01-Projects/Acme", "00-Inbox/Acme")
    assert "erudition bootstrap --scope acme" in result.stdout


def test_second_add_is_a_no_op(vault):
    _cli(vault, "add", "Acme")
    manifest = _hash(vault / "System/machines.toml")
    result = _cli(vault, "add", "Acme")
    assert result.returncode == 0
    assert result.stdout.strip() == "Scope 'acme' already exists."
    assert _hash(vault / "System/machines.toml") == manifest


def test_add_rerun_after_a_crash_finishes_the_folders(vault):
    """A crash after the manifest write leaves the block but no folders; the
    rerun creates them and leaves the manifest alone."""
    _write(vault / "System/machines.toml",
           (vault / "System/machines.toml").read_text(encoding="utf-8")
           + '\n[scopes.acme]\nnotes = ["01-Projects/Acme", "00-Inbox/Acme"]\nconfig_dir = "~/.claude-acme/.claude"\n')
    manifest = _hash(vault / "System/machines.toml")
    result = _cli(vault, "add", "Acme")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "# Acme" in (vault / "01-Projects/Acme/Acme.md").read_text(encoding="utf-8")
    assert (vault / "00-Inbox/Acme/.gitkeep").is_file()
    assert _hash(vault / "System/machines.toml") == manifest
    assert "already exists" in result.stdout and "Created" in result.stdout


def test_add_rerun_leaves_a_scope_with_other_notes_alone(vault):
    _write(vault / "System/machines.toml",
           (vault / "System/machines.toml").read_text(encoding="utf-8")
           + '\n[scopes.acme]\nnotes = ["01-Projects/Clients/Acme"]\n')
    result = _cli(vault, "add", "Acme")
    assert result.returncode == 0 and result.stdout.strip() == "Scope 'acme' already exists."
    assert not (vault / "01-Projects/Acme").exists() and not (vault / "00-Inbox/Acme").exists()


def test_add_adopts_an_existing_folder(vault):
    _write(vault / "01-Projects/Beta/Beta.md", "mine\n")
    result = _cli(vault, "add", "Beta")
    assert result.returncode == 0
    assert (vault / "01-Projects/Beta/Beta.md").read_text(encoding="utf-8") == "mine\n"
    assert "Adopted" in result.stdout


def test_add_overlapping_an_existing_scope_fails_and_restores(vault):
    manifest = _hash(vault / "System/machines.toml")
    result = _cli(vault, "add", "Tuncarp", "--config-dir", "~/x")
    assert result.returncode == 0 and "already exists" in result.stdout
    _write(vault / "System/machines.toml",
           (vault / "System/machines.toml").read_text(encoding="utf-8")
           + '\n[scopes.amblee-team]\nnotes = ["00-Inbox/Shared"]\n')
    manifest = _hash(vault / "System/machines.toml")
    result = _cli(vault, "add", "Shared")
    assert result.returncode == 1
    assert "restored" in result.stdout and "overlap" in result.stdout
    assert _hash(vault / "System/machines.toml") == manifest
    assert not (vault / "01-Projects/Shared").exists()


def test_add_rejects_a_non_ascii_key(vault):
    manifest = _hash(vault / "System/machines.toml")
    result = _cli(vault, "add", "Café")
    assert result.returncode == 1 and "ASCII" in result.stdout
    assert _hash(vault / "System/machines.toml") == manifest
    assert not (vault / "01-Projects/Café").exists()


# --- show ------------------------------------------------------------------


def test_show_lists_projects_and_counts_only(vault):
    result = _cli(vault, "show", "tuncarp")
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    assert "Projects: Tuncarp, Amblee, Amblee-Rewrite" in out
    assert "01-Projects/Tuncarp (4 notes)" in out
    assert "00-Inbox/Tuncarp (0 notes)" in out
    assert "Memory/writing.md (1 notes)" in out
    assert "missing" in out
    for body in ("Secret agency", "Amblee body", "Write plainly", "Fitness"):
        assert body not in out


def test_show_unknown_scope_fails(vault):
    result = _cli(vault, "show", "nope")
    assert result.returncode == 1 and "tuncarp" in result.stdout


# --- export ----------------------------------------------------------------


def test_export_writes_notes_log_and_readme(vault, tmp_path):
    out = tmp_path / "export"
    result = _cli(vault, "export", "tuncarp", "--out", str(out))
    assert result.returncode == 0, result.stdout + result.stderr
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert files == [
        "01-Projects/Tuncarp/Amblee-Rewrite/Amblee-Rewrite.md",
        "01-Projects/Tuncarp/Amblee/Amblee.md",
        "01-Projects/Tuncarp/Brand/guide.md",
        "01-Projects/Tuncarp/Tuncarp.md",
        "Log.md",
        "README.md",
    ]
    log = (out / "Log.md").read_text(encoding="utf-8")
    assert "- [[Tuncarp]] kickoff (manual)" in log and "- [[Amblee]] fixed deploy (manual)" in log
    assert log.index("kickoff") < log.index("fixed deploy")
    assert "Fitness" not in log and "draft" not in log
    assert f"## {TODAY:%Y-%m}" in log
    readme = (out / "README.md").read_text(encoding="utf-8")
    assert "From vault: vault" in readme
    assert str(vault) not in readme and vault.as_posix() not in readme


def test_export_into_the_vault_refuses(vault):
    result = _cli(vault, "export", "tuncarp", "--out", str(vault / "exports"))
    assert result.returncode == 1 and "inside the vault" in result.stdout
    assert not (vault / "exports").exists()


def test_export_into_a_non_empty_folder_refuses(vault, tmp_path):
    out = tmp_path / "full"
    _write(out / "x.txt", "x")
    result = _cli(vault, "export", "tuncarp", "--out", str(out))
    assert result.returncode == 1 and "not an empty folder" in result.stdout


def test_export_with_no_log_lines(vault, tmp_path):
    for daily in (vault / "Daily").iterdir():
        daily.unlink()
    out = tmp_path / "e"
    assert _cli(vault, "export", "tuncarp", "--out", str(out)).returncode == 0
    assert "No Log lines for this scope." in (out / "Log.md").read_text(encoding="utf-8")


def test_export_log_lines_seam_filters_by_scope(vault):
    from erudition.interface import load_interface
    from erudition.scope import Scope

    manifest = load_manifest(vault)
    scope = Scope(manifest.scopes["tuncarp"], vault)
    lines = [e.line for e in scope_cli.export_log_lines(scope, vault, load_interface(vault, manifest))]
    assert lines == ["- [[Tuncarp]] kickoff (manual)", "- [[Amblee]] fixed deploy (manual)"]
