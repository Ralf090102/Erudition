"""The work CLAUDE.md re-rendered at approve and at a scoped SessionStart
(v7 ticket 06): one render shared with `bootstrap --scope`, written only when
it differs from the file."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from test_bootstrap_scope import _doctor, _run
from test_bootstrap_scope import setup as setup  # noqa: F401

from conftest import approve as write_lock_now

from erudition import access, access_cli, bootstrap, hook_start, refusals
from erudition.manifest import load_manifest

MANIFEST = """\
erudition_version = "{version}"

[hosts.thisbox]
projects_root = '{root}'

[bootstrap]
mcp = true
mcp_name = "eru"
claude_md_import = "System/Claude/CLAUDE.md"
skills_dir = "System/Claude/skills"
settings_fragment = "System/Claude/settings.fragment.json"

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme/.claude"
claude_md = "System/Claude/CLAUDE.scope.md"
skills = ["tdd"]
grants = [
{grants}]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]

[zones."shared/garden"]
notes = ["Shared/Garden"]
"""

ACME = '  { zone = "professional/acme", allow = ["read", "write", "log"] },\n'
GARDEN = '  { zone = "shared/garden", allow = ["read"] },\n'
REFRESHED = "CLAUDE.md re-rendered for the approved access"


def _manifest(acme, grants: str, claude_md: bool = True) -> None:
    import erudition

    text = MANIFEST.format(version=erudition.__version__, root=acme["tmp"] / "Code", grants=grants)
    if not claude_md:
        text = text.replace('claude_md = "System/Claude/CLAUDE.scope.md"\n', "")
    (acme["vault"] / "System" / "machines.toml").write_text(text, encoding="utf-8")


@pytest.fixture
def acme(setup, capsys, monkeypatch):  # noqa: F811
    """`setup`'s vault turned into one v6 account, acme, bootstrapped with
    --home; HOME is that home too, so `~` names the same folder for approve
    and the hooks as for bootstrap."""
    monkeypatch.setenv("HOME", str(setup["home"]))
    monkeypatch.setenv("USERPROFILE", str(setup["home"]))
    for rel in ("01-Projects/Acme/Acme.md", "Shared/Garden/Garden.md"):
        (setup["vault"] / rel).parent.mkdir(parents=True, exist_ok=True)
        (setup["vault"] / rel).write_text("---\ntype: project\n---\n", encoding="utf-8")
    _manifest(setup, ACME)
    write_lock_now(setup["vault"])
    code, out = _run(setup, capsys, "--scope", "acme")
    assert code == 0, out
    setup["config"] = setup["home"] / ".claude-acme" / ".claude"
    return setup


def _claude_md(acme) -> str:
    return (acme["config"] / "CLAUDE.md").read_text(encoding="utf-8")


def _approve(acme) -> str:
    return access_cli.approve(acme["vault"], yes=True)


def _hook_run(acme) -> subprocess.CompletedProcess:
    child_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE")}
    child_env.update(CLAUDE_CONFIG_DIR=str(acme["config"]), ERUDITION_VAULT_PATH=str(acme["vault"]),
                     ERUDITION_HOST="thisbox")
    done = subprocess.run([sys.executable, "-m", "erudition", "hook", "session-start", "--scope", "acme"],
                          input=json.dumps({"cwd": str(acme["tmp"])}), capture_output=True, text=True,
                          encoding="utf-8", env=child_env, timeout=60)
    assert done.returncode == 0, done.stderr
    return done


def _hook(acme):
    done = _hook_run(acme)
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"], done.stderr


# --- approve ---------------------------------------------------------------


def test_approve_re_renders_the_claude_md_of_a_bootstrapped_account(acme, capsys):
    assert "- Shared/Garden" not in _claude_md(acme)
    _manifest(acme, ACME + GARDEN)

    out = _approve(acme)

    assert "CLAUDE.md: re-rendered for acme" in out
    assert "Shared, read-only:\n- Shared/Garden" in _claude_md(acme)
    code, text = _doctor(acme, capsys, "--scope", "acme")
    assert "✅ CLAUDE.md: matches System/Claude/CLAUDE.scope.md" in text, text


def test_an_approve_that_changes_nothing_for_the_file_prints_nothing_about_it(acme):
    _manifest(acme, ACME + '  { zone = "shared/garden", allow = ["log"] },\n')
    out = _approve(acme)
    assert out.startswith("Approved")
    assert "CLAUDE.md" not in out


def test_the_already_approved_path_re_renders_after_a_template_edit(acme):
    template = acme["vault"] / "System/Claude/CLAUDE.scope.md"
    template.write_text(template.read_text(encoding="utf-8") + "One more line.\n", encoding="utf-8")

    out = _approve(acme)

    assert out.startswith("The live access table is already approved")
    assert "CLAUDE.md: re-rendered for acme" in out
    assert _claude_md(acme).endswith("One more line.\n")


def test_approve_names_a_missing_template(acme):
    (acme["vault"] / "System/Claude/CLAUDE.scope.md").unlink()
    before = _claude_md(acme)
    _manifest(acme, ACME + GARDEN)

    with pytest.raises(access_cli.AccessCliError) as failed:
        _approve(acme)

    out = str(failed.value)
    assert "The approval stands" in out
    assert "CLAUDE.md: acme has no template at System/Claude/CLAUDE.scope.md" in out
    assert _claude_md(acme) == before


def test_approve_skips_an_account_without_claude_md(acme):
    before = _claude_md(acme)
    _manifest(acme, ACME + GARDEN, claude_md=False)

    out = _approve(acme)

    assert "CLAUDE.md" not in out
    assert _claude_md(acme) == before


def test_approve_skips_an_account_whose_config_folder_is_not_on_this_host(acme):
    for path in sorted(acme["config"].rglob("*"), reverse=True):
        path.unlink() if path.is_file() or path.is_symlink() else path.rmdir()
    acme["config"].rmdir()
    _manifest(acme, ACME + GARDEN)

    out = _approve(acme)

    assert "CLAUDE.md" not in out
    assert not acme["config"].exists()
    assert bootstrap.refresh_scope_claude_md(acme["vault"], load_manifest(acme["vault"]), "acme") is False


def test_approve_writes_into_the_hosts_config_folder_override(acme):
    other = acme["home"] / "elsewhere" / ".claude"
    other.mkdir(parents=True)
    _manifest(acme, ACME + GARDEN)
    path = acme["vault"] / "System" / "machines.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("[bootstrap]", f"account_config_dir.acme = '{other.as_posix()}'\n\n[bootstrap]"),
                    encoding="utf-8")

    out = _approve(acme)

    assert "CLAUDE.md: re-rendered for acme" in out
    assert "- Shared/Garden" in (other / "CLAUDE.md").read_text(encoding="utf-8")
    assert "- Shared/Garden" not in _claude_md(acme)


def test_a_failing_refresh_at_approve_keeps_the_approved_line(acme, monkeypatch):
    def boom(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(bootstrap, "refresh_scope_claude_md", boom)
    _manifest(acme, ACME + GARDEN)

    with pytest.raises(access_cli.AccessCliError) as failed:
        _approve(acme)

    out = str(failed.value)
    assert out.startswith("Approved: wrote") and "The approval stands" in out
    assert "CLAUDE.md: acme not re-rendered: OSError: disk full" in out


# --- one render ------------------------------------------------------------


def test_bootstrap_and_the_refresh_write_the_same_bytes(acme):
    rendered = (acme["config"] / "CLAUDE.md").read_bytes()
    (acme["config"] / "CLAUDE.md").unlink()

    assert bootstrap.refresh_scope_claude_md(acme["vault"], load_manifest(acme["vault"]), "acme") is True
    assert (acme["config"] / "CLAUDE.md").read_bytes() == rendered
    assert bootstrap.refresh_scope_claude_md(acme["vault"], load_manifest(acme["vault"]), "acme") is False


def test_the_render_is_none_without_a_valid_lock(acme):
    lock = acme["vault"] / access.LOCK_PATH
    lock.write_text(lock.read_text(encoding="utf-8").replace("sha256 = \"", "sha256 = \"0"), encoding="utf-8")
    manifest = load_manifest(acme["vault"])
    before = _claude_md(acme)
    template = acme["vault"] / "System/Claude/CLAUDE.scope.md"
    template.write_text("changed\n", encoding="utf-8")

    assert bootstrap.render_scope_claude_md(acme["vault"], manifest, "acme") is None
    assert bootstrap.refresh_scope_claude_md(acme["vault"], manifest, "acme") is False
    assert _claude_md(acme) == before


# --- scoped SessionStart ---------------------------------------------------


def test_session_start_re_renders_after_a_pulled_lock(acme):
    _manifest(acme, ACME + GARDEN)
    write_lock_now(acme["vault"])

    context, _ = _hook(acme)

    assert REFRESHED in context
    assert "Shared, read-only:\n- Shared/Garden" in _claude_md(acme)

    context, _ = _hook(acme)
    assert REFRESHED not in context

    template = acme["vault"] / "System/Claude/CLAUDE.scope.md"
    template.write_text(template.read_text(encoding="utf-8") + "Edited.\n", encoding="utf-8")
    context, _ = _hook(acme)
    assert REFRESHED in context
    assert _claude_md(acme).endswith("Edited.\n")


def test_session_start_ignores_a_grant_that_is_not_approved(acme):
    before = _claude_md(acme)
    _manifest(acme, ACME + GARDEN)

    context, _ = _hook(acme)

    assert REFRESHED not in context
    assert _claude_md(acme) == before


def test_session_start_with_a_bad_lock_writes_nothing_and_still_starts(acme):
    lock = acme["vault"] / access.LOCK_PATH
    lock.write_text(lock.read_text(encoding="utf-8").replace("sha256 = \"", "sha256 = \"0"), encoding="utf-8")
    before = _claude_md(acme)
    template = acme["vault"] / "System/Claude/CLAUDE.scope.md"
    template.write_text("changed\n", encoding="utf-8")

    done = _hook_run(acme)

    assert REFRESHED not in done.stdout
    assert _claude_md(acme) == before


def test_a_failing_refresh_fails_open_with_a_fixed_line(acme, monkeypatch, capsys):
    secret = "the-error-text-names-a-private-note"

    def boom(*_args):
        raise RuntimeError(secret)

    monkeypatch.setattr(bootstrap, "refresh_scope_claude_md", boom)
    assert hook_start._refresh_claude_md(acme["vault"], load_manifest(acme["vault"]), "acme") is False
    err = capsys.readouterr().err
    assert err.startswith("CLAUDE.md not refreshed: RuntimeError")
    assert secret not in err
    assert any(secret in entry["rule"] for entry in refusals.read(acme["vault"]))
