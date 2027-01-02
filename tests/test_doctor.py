"""`erudition doctor` (ticket v1/06). Each test bootstraps a fixture vault into
--home tmp_path (the healthy baseline), breaks one thing, and reads the report.
"""

import datetime as dt
import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import erudition
import ui_world
from erudition import bootstrap, doctor, gitsource, state, versions
from erudition.manifest import DEFAULT_MANIFEST_PATH, AutomationSpec, Manifest
from test_bootstrap import _snapshot, setup  # noqa: F401  (setup is a fixture)

# A fake `claude` whose `mcp get` only reads, like the real one.
FAKE_CLAUDE = textwrap.dedent(
    """
    import json, os, sys
    args = sys.argv[1:]
    home = os.environ.get("USERPROFILE") if os.name == "nt" else os.environ["HOME"]
    path = os.path.join(home, ".claude.json")
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    servers = data.get("mcpServers", {})
    if args[:2] == ["mcp", "get"]:
        entry = servers.get(args[2])
        if entry is None:
            print(f"No MCP server found with name: {args[2]}", file=sys.stderr)
            sys.exit(1)
        scope = entry.get("_scope", "User config (available in all your projects)")
        print(f"{args[2]}:")
        print(f"  Scope: {scope}")
        print("  Status: Connected")
        print(f"  Type: {entry['type']}")
        print(f"  Command: {entry['command']}")
        print(f"  Args: {' '.join(entry.get('args', []))}")
        sys.exit(0)
    if args[:4] == ["mcp", "add", "-s", "user"]:
        name, cmd = args[4], args[6:]
        servers[name] = {"type": "stdio", "command": cmd[0], "args": cmd[1:], "env": {}}
    data["mcpServers"] = servers
    json.dump(data, open(path, "w", encoding="utf-8"))
    """
)


def _executable(bin_dir, name, body_py):
    """A command `name` on PATH that runs the Python file `body_py`."""
    if os.name == "nt":
        (bin_dir / f"{name}.cmd").write_text(f'@"{sys.executable}" "{body_py}" %*\n', encoding="utf-8")
    else:
        script = bin_dir / name
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{body_py}" "$@"\n')
        script.chmod(0o755)


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def healthy(setup, capsys):  # noqa: F811
    """The bootstrap fixture, extended with what doctor also checks, then set up for real."""
    vault, tmp = setup["vault"], setup["tmp"]
    bin_dir = tmp / "bin"
    (bin_dir / "fake_claude.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    (bin_dir / "fake_erudition.py").write_text("", encoding="utf-8")
    _executable(bin_dir, "erudition", bin_dir / "fake_erudition.py")

    manifest = vault / "System" / "machines.toml"
    manifest.write_text(
        f'erudition_version = "{erudition.__version__}"\n'
        + manifest.read_text(encoding="utf-8")
        + '\n[checks.skills]\ntdd = "erudition bootstrap"\n'
        + 'pdf = "claude plugin install pdf"\n'
        + '\n[checks]\nuntracked = [".obsidian/workspace.json"]\n',
        encoding="utf-8",
    )
    # pdf comes from outside the vault: a real folder, as a marketplace install leaves it.
    (setup["home"] / ".claude" / "skills" / "pdf").mkdir(parents=True)

    _git(vault, "init", "-q")
    _git(vault, "add", "System")
    _git(vault, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    (vault / ".obsidian").mkdir()
    (vault / ".obsidian" / "workspace.json").write_text("{}", encoding="utf-8")

    assert bootstrap.run(["--vault", str(vault), "--home", str(setup["home"]), "--yes"]) == 0
    capsys.readouterr()
    return setup


def _doctor(setup, capsys, *extra):
    code = doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"]), *extra])
    return code, capsys.readouterr().out


def _line(out, check):
    """The report line for one check (asserts there is exactly one)."""
    lines = [l for l in out.splitlines() if l.split(" ", 1)[-1].startswith(f"{check}:")]
    assert len(lines) == 1, out
    return lines[0]


@pytest.mark.parametrize("event", ["SessionStart", "UserPromptSubmit"])
def test_the_repo_hooks_warn_until_bootstrap_put_them_right(healthy, capsys, event):
    settings = healthy["home"] / ".claude" / "settings.json"
    data = json.loads(settings.read_text(encoding="utf-8"))
    del data["hooks"][event]
    settings.write_text(json.dumps(data), encoding="utf-8")

    code, out = _doctor(healthy, capsys)
    assert code == 0 and _line(out, "hooks").startswith("⚠️") and "erudition bootstrap" in _line(out, "hooks")

    manifest = healthy["vault"] / "System" / "machines.toml"
    for turned_off in (False, True):
        if turned_off:
            text = manifest.read_text(encoding="utf-8")
            manifest.write_text(text.replace("[bootstrap]\n", "[bootstrap]\nrepo_hooks = false\n"), encoding="utf-8")
            assert "turns them off" in _line(_doctor(healthy, capsys)[1], "hooks")
        assert bootstrap.run(["--vault", str(healthy["vault"]), "--home", str(healthy["home"]), "--yes"]) == 0
        capsys.readouterr()
        code, out = _doctor(healthy, capsys)
        assert code == 0 and " hooks:" not in out


CHECKS = ["commands", "version", "user config", "host", "mcp", "CLAUDE.md",
          "skills", "required skills", "settings", "untracked"]


def test_a_freshly_bootstrapped_machine_passes_every_check(healthy, capsys):
    code, out = _doctor(healthy, capsys)

    for check in CHECKS:
        assert _line(out, check).startswith("✅"), out
    assert code == 0


def test_doctor_writes_nothing(healthy, capsys):
    before = _snapshot(healthy["home"], healthy["vault"])

    _doctor(healthy, capsys)

    assert _snapshot(healthy["home"], healthy["vault"]) == before


def test_doctor_writes_nothing_on_a_broken_machine(healthy, capsys):
    import shutil

    (healthy["home"] / ".claude" / "settings.json").unlink()
    (healthy["home"] / ".claude.json").unlink()
    (healthy["home"] / ".claude" / "CLAUDE.md").unlink()
    shutil.rmtree(healthy["vault"] / "System" / "Claude" / "skills")
    shutil.rmtree(healthy["vault"] / ".git", onerror=_writable_then_retry)
    before = _snapshot(healthy["home"], healthy["vault"])

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _snapshot(healthy["home"], healthy["vault"]) == before
    assert _line(out, "settings").startswith("❌ settings: ") and "is missing" in _line(out, "settings")
    assert _line(out, "CLAUDE.md").startswith("❌ CLAUDE.md: ") and "is missing" in _line(out, "CLAUDE.md")
    assert _line(out, "skills").startswith("❌ skills: System/Claude/skills is not in the vault")
    assert _line(out, "untracked").startswith("⚠️ untracked: can't list tracked files")


def _writable_then_retry(func, path, _exc):
    # platform: git writes its objects read-only, and Windows won't delete a read-only file.
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _append_manifest(setup, text):
    path = setup["vault"] / "System" / "machines.toml"
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def _set_manifest(setup, old, new):
    path = setup["vault"] / "System" / "machines.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_missing_command_fails_with_its_install_hint(healthy, capsys):
    _set_manifest(healthy, "[checks.commands]\n", '[checks.commands]\nno-such-tool-xyz = "https://example.com/x"\n')

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert "❌ commands: no-such-tool-xyz not found → install it: https://example.com/x" in out


def test_a_hint_that_is_not_a_string_is_shown_as_written(healthy, capsys):
    _set_manifest(healthy, "[checks.commands]\n", "[checks.commands]\nno-such-tool-xyz = 1\n")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert "❌ commands: no-such-tool-xyz not found → install it: 1" in out


def test_no_version_pin_warns(healthy, capsys):
    _set_manifest(healthy, f'erudition_version = "{erudition.__version__}"\n', "")

    code, out = _doctor(healthy, capsys)

    assert _line(out, "version").startswith("⚠️")
    assert code == 0


FIX = "run erudition upgrade"


def went_back_to(tmp, version, held, monkeypatch):
    """Have this process be `version`, on a machine that went back to it."""
    home = tmp / "erudition"
    for site in ("Lib/site-packages", "lib/python3.12/site-packages"):
        (home / "versions" / version / site / f"erudition_mcp-{version}.dist-info").mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(home / "versions" / version))
    monkeypatch.setattr(erudition, "__version__", version)
    said = {"result": "back", "from": "0.23.0", "to": version, "check": None, "at": "2026-12-24T10:00:00+01:00", "previous": "0.23.0", "held": held}
    (home / "state.json").write_text(json.dumps(said) + "\n", encoding="utf-8")


def test_a_pin_above_the_installed_version_fails_with_the_upgrade_command(healthy, capsys):
    _set_manifest(healthy, f'erudition_version = "{erudition.__version__}"', 'erudition_version = "9.9.9"')

    code, out = _doctor(healthy, capsys)

    assert code == 1
    line = _line(out, "version")
    assert line.startswith("❌") and line.endswith(f"→ {FIX}")


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
@pytest.mark.parametrize("prefix", ["uv/tools/erudition-mcp", "erudition/versions/0.22.0"])
def test_the_version_fix_is_upgrade_and_never_an_install_by_number(tmp_path, capsys, monkeypatch, platform, prefix):
    """A work account may have written the number: only `erudition upgrade`
    asks who published it. No session has to be closed for it, on Windows
    either: a uv tool install moves into a folder of its own."""
    from erudition.pins import Pin

    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / prefix))
    for site in ("Lib/site-packages", "lib/python3.12/site-packages"):
        (tmp_path / prefix / site / "erudition_mcp-0.22.0.dist-info").mkdir(parents=True, exist_ok=True)
    r = doctor.Report(tmp_path, False)

    doctor.check_version(r, Pin("9.9.9", "file"))

    assert capsys.readouterr().out.rstrip("\n").endswith(f"→ {FIX}")


@pytest.mark.parametrize(("pin", "held", "is_held"), [
    ("0.23.0", "0.23.0", True), ("0.22.5", "0.23.0", True), ("0.23.1", "0.23.0", False), ("0.23.0", None, False), ("0.23.0", "a word", False)])
def test_a_version_that_was_gone_back_from_is_held_until_a_newer_one_is_pinned(tmp_path, capsys, monkeypatch, pin, held, is_held):
    from erudition.pins import Pin

    went_back_to(tmp_path, "0.22.0", held, monkeypatch)
    r = doctor.Report(tmp_path, False)

    doctor.check_version(r, Pin(pin, "file"))

    said = "⚠️ version: 0.22.0 installed; 0.23.0 is held back on this machine" if is_held else (
        f"❌ version: 0.22.0 installed, the vault expects {pin} → {FIX}")
    assert capsys.readouterr().out == f"{said}\n"


def test_a_uv_tool_install_holds_no_version_back(tmp_path, capsys, monkeypatch):
    """Nothing that a session's environment names is asked."""
    from erudition.pins import Pin

    went_back_to(tmp_path, "0.22.0", "0.23.0", monkeypatch)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "uv" / "tools" / "erudition-mcp"))
    monkeypatch.setenv("ERUDITION_HOME", str(tmp_path / "erudition"))
    r = doctor.Report(tmp_path, False)

    doctor.check_version(r, Pin("0.23.0", "file"))

    assert "held" not in capsys.readouterr().out


def test_missing_user_config_fails(healthy, capsys):
    (healthy["home"] / ".config" / "erudition" / "erudition.toml").unlink()

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "user config").startswith("❌")
    assert _line(out, "user config").endswith("→ erudition bootstrap")


def test_user_config_pointing_elsewhere_fails(healthy, capsys):
    other = healthy["tmp"] / "other-vault"
    other.mkdir()
    (healthy["home"] / ".config" / "erudition" / "erudition.toml").write_text(
        f"vault_path = '{other.as_posix()}'\n", encoding="utf-8"
    )

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "user config").startswith("❌")


def test_a_user_config_may_name_the_vault_from_the_home_folder(healthy, capsys, monkeypatch):
    """As the README's quickstart writes it, and as the server reads it."""
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(healthy["vault"].parent))
    (healthy["home"] / ".config" / "erudition" / "erudition.toml").write_text(
        f'vault_path = "~/{healthy["vault"].name}"\n', encoding="utf-8"
    )

    assert _line(_doctor(healthy, capsys)[1], "user config").startswith("✅")


@pytest.mark.parametrize(("target", "text", "expected"), [
    ("config", "vault_path = [\n",  # the parser's wording varies by Python version
     "❌ user config: {config} isn't valid TOML (*) → fix it, or delete it and run erudition bootstrap"),
    ("config", "editor = 'vim'\n", "❌ user config: {config} has no vault_path → erudition bootstrap"),
    ("config", "vault_path = '{tmp}/no-such-vault'\n",
     "❌ user config: vault_path is {tmp}/no-such-vault, not this vault → erudition bootstrap"),
    ("config", "vault_path = 5\n", "❌ user config: {config} has no vault_path that is a path → erudition bootstrap"),
    ("config", "vault_path = ['{tmp}']\n", "❌ user config: {config} has no vault_path that is a path → erudition bootstrap"),
    ("config", 'vault_path = "a\\u0000b"\n', "❌ user config: {config} has no vault_path that is a path → erudition bootstrap"),
    ("settings", "{{", "❌ settings: {settings} isn't valid JSON (Expecting property name enclosed in double quotes:"
                      " line 1 column 2 (char 1)) → fix it by hand"),
    ("manifest", 'settings_fragment = "System/Claude/settings.fragment.json"\n',
     "✅ settings: not set up by this manifest"),
    ("git", "", "⚠️ untracked: can't list tracked files (Command * timed out after 10 seconds)"),
], ids=["config not TOML", "config without vault_path", "config naming a missing folder", "a number for a path",
        "a list for a path", "no path can be that", "settings not JSON",
        "settings unset", "git hangs"])
def test_a_broken_or_unset_file_gets_its_own_line(healthy, capsys, monkeypatch, target, text, expected):
    paths = {"config": healthy["home"] / ".config" / "erudition" / "erudition.toml",
             "settings": healthy["home"] / ".claude" / "settings.json"}
    tmp = healthy["tmp"].as_posix()
    if target == "manifest":
        _set_manifest(healthy, text, "")
    elif target == "git":  # stands in for a git that hangs past run_git's timeout

        def hang(repo, *args, **kwargs):
            raise subprocess.TimeoutExpired(["git", *args], 10)

        monkeypatch.setattr(doctor, "run_git", hang)
    else:
        paths[target].write_text(text.format(tmp=tmp), encoding="utf-8")

    _, out = _doctor(healthy, capsys)

    assert fnmatch.filter(out.splitlines(), expected.format(tmp=tmp, **paths)), out


def test_unknown_host_fails(healthy, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "host") == "❌ host: newbox has no [hosts.newbox] section → erudition bootstrap"


@pytest.mark.parametrize("name", ["newbox", "new box"])
def test_a_manifest_that_lists_no_machine_gets_its_section_by_hand(setup, capsys, monkeypatch, name):  # noqa: F811
    """`bootstrap` has nothing to ask there and leaves the file as it is, so what
    doctor says is done here as it says."""
    monkeypatch.setenv("ERUDITION_HOST", name)
    manifest = setup["vault"] / "System/machines.toml"
    text = f'erudition_version = "{erudition.__version__}"\n\n[notes]\n'
    manifest.write_text(text, encoding="utf-8")
    assert bootstrap.run(["--vault", str(setup["vault"]), "--home", str(setup["home"])]) == 0
    assert "lists no hosts" in capsys.readouterr().out

    said = _line(_doctor(setup, capsys)[1], "host")

    section = re.fullmatch(r'❌ host: System/machines\.toml lists no machine → add the line (\[hosts\..+\]) at its end \(README, "Machine manifest"\)', said)
    assert section, "above what the file begins with, the pin would become that machine's: " + said
    manifest.write_text(f"{text}{section[1]}\n", encoding="utf-8")
    assert _line(_doctor(setup, capsys)[1], "host") == f"✅ host: {name} is in System/machines.toml"


def test_a_manifest_that_lists_no_machine_is_bootstraps_when_the_settings_need_a_value(healthy, capsys):
    """There it asks for the value and writes the section."""
    manifest = healthy["vault"] / "System/machines.toml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text("".join(part for part in re.split(r"(?m)^(?=\[)", text) if not part.startswith("[hosts")), encoding="utf-8")
    assert "[hosts" not in manifest.read_text(encoding="utf-8")

    assert _line(_doctor(healthy, capsys)[1], "host").endswith(" → erudition bootstrap")


def test_missing_mcp_entry_fails(healthy, capsys):
    (healthy["home"] / ".claude.json").unlink()

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "mcp").startswith("❌") and _line(out, "mcp").endswith("→ erudition bootstrap")
    assert "no erudition server (No MCP server found with name: erudition)" in _line(out, "mcp")


def test_mcp_check_looks_up_the_manifests_name(healthy, capsys):
    _set_manifest(healthy, "mcp = true\n", 'mcp = true\nmcp_name = "notes"\n')

    code, out = _doctor(healthy, capsys)

    assert code == 1  # bootstrap registered "erudition", the manifest now wants "notes"
    assert "notes" in _line(out, "mcp") and _line(out, "mcp").startswith("❌")


def test_mcp_entry_in_the_wrong_scope_fails(healthy, capsys):
    path = healthy["home"] / ".claude.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["mcpServers"]["erudition"]["_scope"] = "Local config (private to you in this project)"
    path.write_text(json.dumps(data), encoding="utf-8")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert "Local config" in _line(out, "mcp") and _line(out, "mcp").startswith("❌")


def test_mcp_command_not_on_path_fails(healthy, capsys):
    path = healthy["home"] / ".claude.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["mcpServers"]["erudition"]["command"] = "no-such-server-xyz"
    path.write_text(json.dumps(data), encoding="utf-8")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert "no-such-server-xyz" in _line(out, "mcp") and _line(out, "mcp").startswith("❌")


def test_claude_missing_from_path_fails_the_mcp_check(healthy, capsys, monkeypatch):
    monkeypatch.setenv("PATH", str(healthy["tmp"] / "empty"))

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "mcp").startswith("❌ mcp: claude not found")
    assert _line(out, "untracked") == "❌ untracked: git not found → install git"


def test_a_changed_claude_md_fails(healthy, capsys):
    (healthy["home"] / ".claude" / "CLAUDE.md").write_text("# my own rules\n", encoding="utf-8")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "CLAUDE.md").startswith("❌") and _line(out, "CLAUDE.md").endswith("→ erudition bootstrap")


def test_a_real_skill_folder_warns(healthy, capsys):
    link = healthy["home"] / ".claude" / "skills" / "ticket"
    bootstrap._remove_link(link)
    link.mkdir()

    code, out = _doctor(healthy, capsys)

    line = _line(out, "skills")
    assert line.startswith("⚠️") and "ticket" in line
    assert code == 0


def test_a_skill_linked_elsewhere_warns(healthy, capsys):
    elsewhere = healthy["tmp"] / "old-skills" / "ticket"
    elsewhere.mkdir(parents=True)
    link = healthy["home"] / ".claude" / "skills" / "ticket"
    bootstrap._remove_link(link)
    bootstrap._make_link(link, elsewhere)

    code, out = _doctor(healthy, capsys)

    assert _line(out, "skills").startswith("⚠️")
    assert code == 0


def test_a_missing_skill_link_fails(healthy, capsys):
    bootstrap._remove_link(healthy["home"] / ".claude" / "skills" / "ticket")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "skills").startswith("❌") and "ticket" in _line(out, "skills")


def test_a_missing_required_skill_fails_with_its_hint(healthy, capsys):
    (healthy["home"] / ".claude" / "skills" / "pdf").rmdir()

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert "❌ required skills: pdf not found → claude plugin install pdf" in out


def test_settings_missing_a_fragment_value_fail(healthy, capsys):
    path = healthy["home"] / ".claude" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["attribution"]["commit"] = "Co-Authored-By: Claude"
    path.write_text(json.dumps(data), encoding="utf-8")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert _line(out, "settings").startswith("❌") and _line(out, "settings").endswith("→ erudition bootstrap")


def test_settings_with_extra_entries_pass(healthy, capsys):
    path = healthy["home"] / ".claude" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["model"] = "opus"
    data["permissions"]["allow"].insert(0, "Bash(ls:*)")
    path.write_text(json.dumps(data), encoding="utf-8")

    code, out = _doctor(healthy, capsys)

    assert _line(out, "settings").startswith("✅")
    assert code == 0


def test_a_tracked_derived_path_fails_with_the_untrack_command(healthy, capsys):
    _git(healthy["vault"], "add", ".obsidian/workspace.json")

    code, out = _doctor(healthy, capsys)

    assert code == 1
    assert "❌ untracked: .obsidian/workspace.json is tracked → git rm --cached .obsidian/workspace.json" in out


def test_vault_comes_from_the_user_config_when_not_given(healthy, capsys):
    code = doctor.run(["--home", str(healthy["home"])])

    out = capsys.readouterr().out
    assert code == 0, out
    assert _line(out, "user config").startswith("✅")


@pytest.mark.parametrize("value", ["5", "['a']", '"a\\u0000b"'])
def test_a_configured_vault_that_no_path_can_be_is_none(healthy, capsys, monkeypatch, value):
    """The vault is then the one the shell stands in."""
    (healthy["home"] / ".config/erudition/erudition.toml").write_text(f"vault_path = {value}\n", encoding="utf-8")
    monkeypatch.chdir(healthy["vault"])
    doctor.run(["--home", str(healthy["home"])])
    assert "has no vault_path that is a path" in _line(capsys.readouterr().out, "user config")


def _other_vault(tmp_path):
    other = tmp_path / "other-vault"
    (other / "System").mkdir(parents=True)
    (other / "System" / "machines.toml").write_text("", encoding="utf-8")
    return other


def test_home_given_checks_its_vault_even_from_inside_another_vault(healthy, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(_other_vault(tmp_path))

    code = doctor.run(["--home", str(healthy["home"])])

    out = capsys.readouterr().out
    assert code == 0, out
    assert f"Vault: {healthy['vault']}" in out


def test_without_home_the_current_vault_wins(healthy, tmp_path, monkeypatch):
    other = _other_vault(tmp_path)
    monkeypatch.chdir(other)
    assert doctor._find_vault(None, healthy["home"]) == other.resolve()


def test_the_erudition_command_runs_doctor(healthy):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    result = subprocess.run(
        [sys.executable, "-m", "erudition", "doctor",
         "--vault", str(healthy["vault"]), "--home", str(healthy["home"])],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "✅ settings:" in result.stdout


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_doctor_flags_config_pointing_at_non_vault(tmp_path, monkeypatch, capsys):
    from erudition import doctor

    home = tmp_path / "home"
    write(home / ".config/erudition/erudition.toml", f"vault_path = '{tmp_path.as_posix()}'\n")
    monkeypatch.chdir(home)
    assert doctor.run(["--home", str(home)]) == 1
    assert "not a vault" in capsys.readouterr().out


def test_doctor_prefers_obsidian_vault_in_current_folder(tmp_path, monkeypatch):
    from erudition import doctor

    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    home = tmp_path / "home"
    write(home / ".config/erudition/erudition.toml", f"vault_path = '{(tmp_path / 'other').as_posix()}'\n")
    monkeypatch.chdir(vault)
    assert doctor._find_vault(None, home) == vault.resolve()


# --- a result that another version left while a run went on (v25/02) --------

RUNS, NEWER, OLDER = "0.23.0", "0.24.0", "0.22.0"
MEANWHILE = """\
import os, shutil
if os.path.exists(os.environ["OTHER"]):
    shutil.copy(os.environ["OTHER"], os.environ["KEPT"] + ".new")
    os.replace(os.environ["KEPT"] + ".new", os.environ["KEPT"])
"""
"""A `claude` that doctor asks, and while which another version's doctor ends."""


@pytest.fixture
def overtaken(tmp_path, monkeypatch, capsys):
    """Runs doctor as the version RUNS and says whose result is kept in the
    end. `before` it one of that version lies there, and while it runs one of
    `meanwhile` comes."""
    vault = ui_world.build(tmp_path, monkeypatch)
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("[git_sync]", "[automation]\nenabled = true\n\n[git_sync]"), encoding="utf-8")
    (tmp_path / "home/.claude-acme").mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "claude.py").write_text(MEANWHILE, encoding="utf-8")
    _executable(tmp_path / "bin", "claude", tmp_path / "claude.py")
    monkeypatch.setenv("PATH", str(tmp_path / "bin") + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("ERUDITION_HOME", str(tmp_path / "versions of this machine"))
    monkeypatch.setattr(erudition, "__version__", RUNS)

    def run(account: str, before: str, meanwhile: str | None) -> str:
        kept, other = doctor.cache_path(vault, account), tmp_path / "other.json"
        monkeypatch.setenv("KEPT", str(kept))
        monkeypatch.setenv("OTHER", str(other))
        if meanwhile:
            ui_world.doctor_result(vault, [], account=account, by=meanwhile)
            shutil.copy(kept, other)
        ui_world.doctor_result(vault, [], account=account, by=before)
        assert doctor.run(["--vault", str(vault), *([] if account == "personal" else ["--scope", account])]) in (0, 1)
        assert capsys.readouterr().err == ""
        return json.loads(kept.read_text(encoding="utf-8"))["erudition"]

    return run


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("before, meanwhile, kept", [
    (RUNS, NEWER, NEWER), (RUNS, OLDER, RUNS), (NEWER, None, RUNS), (NEWER, NEWER, NEWER), (RUNS, "a word", RUNS)],
    ids=["the newer one's stays", "an older one's goes", "one from before the run goes", "one that is written again stays", "of no version"])
def test_a_run_leaves_what_a_newer_version_found_while_it_ran(overtaken, account, before, meanwhile, kept):
    """An install checks the new version with its own doctor, while a run that
    the page began before still goes on in the old one. A result from before
    the run is another matter: the installer asks the old version last where
    it doesn't take the new one, and that has to replace the new one's."""
    assert overtaken(account, before, meanwhile) == kept


@pytest.mark.parametrize("result, kept", [("installing", OLDER), ("back", OLDER), ("failed", RUNS)])
def test_a_run_leaves_what_the_version_found_that_the_machine_goes_back_to(overtaken, tmp_path, result, kept):
    home = tmp_path / "versions of this machine"
    home.mkdir()
    check = "server" if result == "failed" else None
    (home / "state.json").write_text(versions.State(result, RUNS, OLDER, check, previous=RUNS).text(), encoding="utf-8")
    assert overtaken("personal", RUNS, OLDER) == kept


@pytest.mark.parametrize("result, kept", [("installing", RUNS), ("back", RUNS), ("failed", NEWER)])
def test_the_version_that_the_machine_goes_back_to_replaces_what_the_newer_one_found_meanwhile(overtaken, tmp_path, result, kept):
    """The newer version's page had begun a run before the click."""
    home = tmp_path / "versions of this machine"
    home.mkdir()
    check = "server" if result == "failed" else None
    (home / "state.json").write_text(versions.State(result, NEWER, RUNS, check, previous=NEWER).text(), encoding="utf-8")
    assert overtaken("personal", RUNS, NEWER) == kept


@pytest.mark.parametrize(("hours", "is_held", "is_on", "is_told"), [
    (25, True, True, True), (23, True, True, False), (25, False, True, False), (25, True, False, False), (None, True, True, False)])
def test_a_day_of_counted_commits_that_stays_held_is_named(tmp_path, held, hours, is_held, is_on, is_told):
    """No commit is counted meanwhile, and only the digest's own log said so."""
    day = gitsource.counted_dir(tmp_path) / "2026-12-01.json"
    day.parent.mkdir(parents=True)
    day.write_text("{}", encoding="utf-8")
    now = dt.datetime.now(dt.timezone.utc)
    owed = {} if hours is None else {gitsource.COUNTED: {"since": (now - dt.timedelta(hours=hours)).isoformat()}}
    state.save(tmp_path, {"sessions": {}, "owed": owed})
    if is_held:
        held.add(day.name, float("inf"))
    said = doctor.Report(tmp_path, True, echo=False)
    doctor.check_counted(said, tmp_path, Manifest(automation=AutomationSpec(enabled=is_on)))
    assert [(one.status, one.subject) for one in said.records] == ([("warn", "git-counted")] if is_told else [])
    assert not is_told or ".erudition/git-counted/2026-12-01.json can't be read" in said.records[0].detail and "delete it" in said.records[0].detail
