"""`erudition bootstrap --scope` / `doctor --scope` (v5 ticket 05), and the
personal bootstrap's guard against a scope's CLAUDE_CONFIG_DIR. Every test
runs with --home tmp_path and a fake `claude` that records argv and env."""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import secrets
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import approve

from erudition import access, bootstrap, denyrules, doctor
from erudition.manifest import DEFAULT_MANIFEST_PATH
from test_bootstrap import saves_after_every_read

FAKE_CLAUDE = textwrap.dedent(
    """
    import json, os, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"args": args, "config_dir": os.environ.get("CLAUDE_CONFIG_DIR")}) + "\\n")
    home = os.environ.get("USERPROFILE") if os.name == "nt" else os.environ["HOME"]
    folder = os.environ.get("CLAUDE_CONFIG_DIR") or home
    path = os.path.join(folder, ".claude.json")
    if args[:2] == ["auth", "status"]:  # as the real one: it makes the folder its own, and ends with 1 where nobody is logged in
        os.makedirs(folder, exist_ok=True)
        if not os.path.exists(path):
            json.dump({}, open(path, "w", encoding="utf-8"))
        there = os.path.exists(os.path.join(folder, "logged-in"))
        print(json.dumps({"loggedIn": there}))
        sys.exit(0 if there else 1)
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    servers = data.setdefault("mcpServers", {})
    if args[:4] == ["mcp", "add", "-s", "user"]:
        name, rest, env = args[4], args[5:], {}
        while rest[0] == "-e":
            key, _, value = rest[1].partition("=")
            env[key] = value
            rest = rest[2:]
        cmd = rest[1:]
        servers[name] = {"type": "stdio", "command": cmd[0], "args": cmd[1:], "env": env}
    elif args[:4] == ["mcp", "remove", "-s", "user"]:
        servers.pop(args[4], None)
    json.dump(data, open(path, "w", encoding="utf-8"))
    """
)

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

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [{{ zone = "professional/tundra", allow = ["read", "write", "log"] }}, {{ zone = "shared/reference", allow = ["read"] }}]
skills = ["eru-catchup", "tdd"]
claude_md = "System/Claude/CLAUDE.scope.md"
"""

TEMPLATE = """\
# Work setup ({scope})

You work for {Scope}. Your notes:
{notes}
Shared, read-only:
{shared}
Projects: {projects}
Vault: {vault}. Literal braces stay: {{not_a_placeholder}}.
"""

SCOPE_FRAGMENT = {"env": {"WORK": "1"}, "permissions": {"allow": ["Bash(npm test:*)"]}}


def _hash_tree(folder: Path) -> dict[str, str]:
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file() and ".bak-" not in p.name
    }


@pytest.fixture
def setup(tmp_path, monkeypatch):
    import erudition

    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    vault, home, root, bin_dir = (tmp_path / n for n in ("vault", "home dir", "Code", "bin"))
    for folder in (home, root, bin_dir):
        folder.mkdir()
    claude_dir = vault / "System" / "Claude"
    for skill in ("eru-catchup", "tdd", "eru-daily"):
        (claude_dir / "skills" / skill).mkdir(parents=True)
        (claude_dir / "skills" / skill / "SKILL.md").write_text(f"{skill}\n", encoding="utf-8")
    (claude_dir / "CLAUDE.md").write_text("# Global\n", encoding="utf-8")
    (claude_dir / "CLAUDE.scope.md").write_text(TEMPLATE, encoding="utf-8")
    (claude_dir / "settings.fragment.json").write_text(json.dumps({"env": {"P": "1"}}), encoding="utf-8")
    (claude_dir / "settings.scope.json").write_text(json.dumps(SCOPE_FRAGMENT), encoding="utf-8")
    (vault / "System" / "machines.toml").write_text(
        MANIFEST.format(root=root, version=erudition.__version__), encoding="utf-8"
    )
    for rel in ("01-Projects/Tundra/Tundra.md", "01-Projects/Tundra/Amber/Amber.md"):
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text("---\ntype: project\n---\n", encoding="utf-8")
    (vault / "00-Inbox" / "Tundra").mkdir(parents=True)
    approve(vault)

    (bin_dir / "fake_claude.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(f'@"{sys.executable}" "{bin_dir / "fake_claude.py"}" %*\n', encoding="utf-8")
    else:
        script = bin_dir / "claude"
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "fake_claude.py"}" "$@"\n')
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    log = tmp_path / "claude-calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.chdir(tmp_path)
    config_dir = home / ".claude-work" / ".claude"
    return {"vault": vault, "home": home, "log": log, "config": config_dir, "tmp": tmp_path}


def _run(setup, capsys, *extra):
    def no_prompt(question):
        raise AssertionError(f"unexpected prompt: {question}")

    argv = ["--vault", str(setup["vault"]), "--home", str(setup["home"]), "--yes", *extra]
    code = bootstrap.run(argv, ask=no_prompt)
    return code, capsys.readouterr().out


def _doctor(setup, capsys, *extra):
    code = doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"]), *extra])
    return code, capsys.readouterr().out


def _calls(setup):
    if not setup["log"].exists():
        return []
    return [json.loads(line) for line in setup["log"].read_text(encoding="utf-8").splitlines()]


def _settings(setup):
    return json.loads((setup["config"] / "settings.json").read_text(encoding="utf-8"))


# --- bootstrap --scope -----------------------------------------------------


def test_scope_bootstrap_builds_the_config_folder(setup, capsys):
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    assert "\n\nChanged: CLAUDE.md, skills, settings, deny, mcp.\n" in out
    config = setup["config"]

    claude_md = (config / "CLAUDE.md").read_text(encoding="utf-8")
    assert "# Work setup (tundra)" in claude_md and "You work for Tundra." in claude_md
    assert "- 01-Projects/Tundra\n- 00-Inbox/Tundra" in claude_md
    assert "- Memory/writing.md\n- Templates" in claude_md
    assert "Projects: Amber, Tundra" in claude_md
    assert f"Vault: {setup['vault'].as_posix()}." in claude_md
    assert "{scope}" not in claude_md and "{{not_a_placeholder}}" in claude_md
    assert not claude_md.startswith("@")

    for skill in ("eru-catchup", "tdd"):
        assert bootstrap._points_at(config / "skills" / skill, setup["vault"] / "System/Claude/skills" / skill)
    assert not (config / "skills" / "eru-daily").exists()
    assert not (setup["home"] / ".claude" / "skills").exists()


def test_scope_settings_hooks_deny_and_fragment(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    settings = _settings(setup)

    commands = [
        hook["command"]
        for groups in settings["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    ]
    for name in ("session-start", "stop", "session-end", "ticket-gate", "prompt"):
        assert f"erudition hook {name} --scope tundra" in commands
    assert set(settings["hooks"]) == {"SessionStart", "Stop", "SessionEnd", "PreToolUse", "PostToolUse", "UserPromptSubmit"}
    filters, = settings["hooks"]["PostToolUse"]
    assert filters["hooks"] == [bootstrap.scope_hook("thread-filter", "tundra")]
    read = ("thread_read", "thread_search", "thread_wait", "queue", "pending_request", "project_read")
    assert all(re.fullmatch(filters["matcher"], f"mcp__t3-code__t3_{tool}") for tool in read)
    assert not re.fullmatch(filters["matcher"], "mcp__t3-code__t3_thread_list")
    guard = bootstrap.scope_hook("git-guard", "tundra")
    assert {g["matcher"]: g["hooks"] for g in settings["hooks"]["PreToolUse"]} == {
        "Bash": [guard],
        "PowerShell": [guard],
        "mcp__.*__(pull_request_merge|merge_pull_request)": [guard],
        "Edit|Write|NotebookEdit": [{"type": "command", "command": "erudition hook ticket-gate --scope tundra"}],
    }

    rule = bootstrap.vault_rule(setup["vault"])
    assert f"Read({rule}/**)" in settings["permissions"]["deny"]
    assert f"Edit({rule}/**)" in settings["permissions"]["deny"]
    assert settings["attribution"] == {"commit": "", "pr": ""}
    assert settings["env"] == {"WORK": "1"}
    assert "Bash(npm test:*)" in settings["permissions"]["allow"]


@pytest.mark.parametrize(
    ("vault", "windows", "expected"),
    [("D:\\GitHub\\Eru", True, "//d/GitHub/Eru"), ("/Users/me/GitHub/Eru", False, "//Users/me/GitHub/Eru")],
)
def test_deny_rule_absolute_form(vault, windows, expected, monkeypatch):
    assert bootstrap.vault_rule(vault, windows=windows) == expected
    monkeypatch.setattr(denyrules, "os", SimpleNamespace(name="nt" if windows else "posix"))
    assert bootstrap.vault_rule(vault) == expected


def test_the_whole_vaults_rule_stays_in_either_spelling_until_the_deny_step(setup):
    """An older release wrote the signs in a vault's name as they are. The
    deny step drops that rule, once the new one is there."""
    vault = setup["vault"].parent / "my [notes]"
    spelled = bootstrap.vault_rule(vault)
    plain = spelled.replace("[[]", "[")
    assert plain != spelled
    whole = [f"{tool}({path}/**)" for path in (plain, spelled) for tool in ("Read", "Edit")]
    parts = [f"Read({path}/02-Areas/**)" for path in (plain, spelled)]
    scope = bootstrap.Scope("tundra", (), vault)
    after = bootstrap.scope_settings({"permissions": {"deny": [*parts, *whole, "Bash(rm -rf:*)"]}}, vault, scope, {})
    assert after["permissions"]["deny"] == [*whole, "Bash(rm -rf:*)"]


def test_old_hand_rules_and_vault_dirs_removed_unrelated_keys_kept(setup, capsys):
    vault = setup["vault"]
    rule = bootstrap.vault_rule(vault)
    setup["config"].mkdir(parents=True)
    (setup["config"] / "settings.json").write_text(json.dumps({
        "theme": "dark",
        "permissions": {
            "deny": [f"Read({rule}/02-Areas/**)", f"Edit({vault.as_posix()}/Memory/**)", "Bash(rm -rf:*)"],
            "additionalDirectories": [str(vault / "01-Projects" / "Tundra"), "C:/elsewhere"],
        },
    }), encoding="utf-8")
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    settings = _settings(setup)

    assert settings["theme"] == "dark"
    deny = settings["permissions"]["deny"]
    assert deny[:3] == ["Bash(rm -rf:*)", f"Read({rule}/**)", f"Edit({rule}/**)"]
    assert not [r for r in deny[3:] if "vault" in r]
    assert settings["permissions"]["additionalDirectories"] == ["C:/elsewhere"]
    assert list(setup["config"].glob("settings.json.bak-*"))


def test_unscoped_erudition_hooks_are_dropped_and_doctor_flags_them(setup, capsys):
    setup["config"].mkdir(parents=True)
    personal_start = {"type": "command", "command": "erudition hook session-start"}
    other = {"type": "command", "command": "echo hi"}
    (setup["config"] / "settings.json").write_text(json.dumps({
        "hooks": {"SessionStart": [{"hooks": [personal_start, other]}], "Notification": "x",
                  "PreToolUse": [{"matcher": "Read", "hooks": [{"type": "command", "command": "erudition hook stop"}]}]},
    }), encoding="utf-8")
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    assert _settings(setup)["hooks"]["Notification"] == "x"
    assert [g.get("matcher") for g in _settings(setup)["hooks"]["PreToolUse"]] == [
        "Bash", "PowerShell", "mcp__.*__(pull_request_merge|merge_pull_request)", "Edit|Write|NotebookEdit"]
    commands = [h["command"] for g in _settings(setup)["hooks"]["SessionStart"] for h in g["hooks"]]
    assert "erudition hook session-start" not in commands
    assert "echo hi" in commands and "erudition hook session-start --scope tundra" in commands

    settings = _settings(setup)
    settings["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "erudition hook stop"})
    (setup["config"] / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 1 and "without --scope" in out


def test_mcp_added_with_scope_env_under_the_config_dir(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    adds = [c for c in _calls(setup) if c["args"][:2] == ["mcp", "add"]]
    assert len(adds) == 1
    args = adds[0]["args"]
    assert args[:5] == ["mcp", "add", "-s", "user", "eru"]
    assert "ERUDITION_SCOPE=tundra" in args
    assert f"ERUDITION_VAULT_PATH={setup['vault'].as_posix()}" in args
    assert args[-2:] == ["--", "erudition"]
    assert Path(adds[0]["config_dir"]) == setup["config"]
    assert not (setup["home"] / ".claude.json").exists()


def test_mcp_with_different_env_is_replaced(setup, capsys):
    setup["config"].mkdir(parents=True)
    (setup["config"] / ".claude.json").write_text(json.dumps({"mcpServers": {"eru": {
        "type": "stdio", "command": "erudition", "args": [], "env": {"ERUDITION_SCOPE": "old"}}}}), encoding="utf-8")
    _run(setup, capsys, "--scope", "tundra")
    kinds = [c["args"][1] for c in _calls(setup) if c["args"][0] == "mcp"]
    assert kinds == ["remove", "add"]


def test_second_scope_run_changes_nothing(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    before = _hash_tree(setup["config"])
    calls = len(_calls(setup))
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    assert _hash_tree(setup["config"]) == before
    assert not [c for c in _calls(setup)[calls:] if c["args"][0] == "mcp"]
    assert "✅" not in out and "Nothing to change" in out
    assert [line.split(":")[0] for line in out.splitlines() if line[:1] in ("✅", "↷", "❌", "•")] == [
        "↷ vault", "↷ scope", "↷ prerequisites", "↷ CLAUDE.md", "↷ skills", "↷ settings", "↷ deny", "↷ mcp"]
    _, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")
    assert "↷ deny: rules match the approved lock\n" in out


def test_settings_of_an_older_version_get_the_guard_on_powershell_once(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    settings = _settings(setup)
    whole = settings["hooks"]["PreToolUse"]
    settings["hooks"]["PreToolUse"] = [group for group in whole if group["matcher"] != "PowerShell"]
    assert len(settings["hooks"]["PreToolUse"]) == len(whole) - 1
    (setup["config"] / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    assert "✅ hooks:" not in _doctor(setup, capsys, "--scope", "tundra")[1]

    for _ in range(2):
        _run(setup, capsys, "--scope", "tundra")
        groups = _settings(setup)["hooks"]["PreToolUse"]
        assert sorted(group["matcher"] for group in groups) == sorted(group["matcher"] for group in whole)
    assert "✅ hooks:" in _doctor(setup, capsys, "--scope", "tundra")[1]


def test_changed_template_backs_up_and_replaces_claude_md(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    (setup["vault"] / "System/Claude/CLAUDE.scope.md").write_text("New {scope}\n", encoding="utf-8")
    _run(setup, capsys, "--scope", "tundra")
    assert (setup["config"] / "CLAUDE.md").read_text(encoding="utf-8") == "New tundra\n"
    assert list(setup["config"].glob("CLAUDE.md.bak-*"))


@pytest.mark.parametrize("which", ["settings", "CLAUDE.md"])
def test_no_step_writes_over_a_save_made_since_it_read(setup, capsys, monkeypatch, which):
    path = setup["config"] / ("settings.json" if which == "settings" else which)
    saved = saves_after_every_read(monkeypatch, path)
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1 and f"❌ {which}: {path} was changed by another program meanwhile, so it was left as it is → run it again\n" in out
    assert saved and all(one in path.read_text(encoding="utf-8") for one in saved)


def test_a_vault_at_its_new_place_is_the_only_one_that_the_machine_names(setup, capsys):
    """What an agent and the page tell a person to do whose vault isn't at its place."""
    for scope in ((), ("--scope", "tundra")):
        assert _run(setup, capsys, *scope)[0] == 0
    old, setup["vault"] = setup["vault"], setup["vault"].with_name("elsewhere")
    old.rename(setup["vault"])
    for scope in ((), ("--scope", "tundra")):
        assert _run(setup, capsys, *scope)[0] == 0
    says = [f"{place}{end}" for place in (old, old.as_posix()) for end in ("/", "\\", '"', "\n")]
    files = [path for path in setup["home"].rglob("*") if path.is_file() and ".bak-" not in path.name]
    assert files and [path for path in files if any(one in path.read_text(encoding="utf-8", errors="replace") for one in says)] == []
    assert [path for path in setup["home"].rglob("*") if path.is_symlink() and not path.exists()] == [] and not old.exists()
    assert str(setup["vault"]) in " ".join(_calls(setup)[-2]["args"]).replace("/", os.sep)


def test_stale_vault_skill_link_removed_others_kept(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    skills = setup["config"] / "skills"
    bootstrap._make_link(skills / "eru-daily", setup["vault"] / "System/Claude/skills/eru-daily")
    own = setup["tmp"] / "own-skill"
    own.mkdir()
    bootstrap._make_link(skills / "mine", own)
    _, out = _run(setup, capsys, "--scope", "tundra")
    assert "✅ skills: removed eru-daily" in out
    assert not os.path.lexists(skills / "eru-daily")
    assert bootstrap._points_at(skills / "mine", own)


def test_missing_skill_fails_the_rest_link(setup, capsys):
    manifest = setup["vault"] / "System" / "machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'skills = ["eru-catchup", "tdd"]', 'skills = ["eru-catchup", "nope", "tdd"]'), encoding="utf-8")
    approve(setup["vault"])
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1
    assert "❌ skills: nope" in out
    assert bootstrap._points_at(setup["config"] / "skills" / "tdd", setup["vault"] / "System/Claude/skills/tdd")


def test_empty_skill_list_is_fine(setup, capsys):
    manifest = setup["vault"] / "System" / "machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'skills = ["eru-catchup", "tdd"]', "skills = []"), encoding="utf-8")
    approve(setup["vault"])
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out


def test_unknown_scope_stops(setup, capsys):
    code, out = _run(setup, capsys, "--scope", "nope")
    assert code == 1
    assert "tundra" in out
    assert not setup["config"].exists()


def test_scope_bootstrap_refuses_without_an_approved_lock(setup, capsys):
    (setup["vault"] / "System" / "access.lock").unlink()
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1
    assert "access.lock is missing" in out and "erudition access approve" in out
    assert not setup["config"].exists()


@pytest.mark.skipif(sys.platform == "win32", reason="a link to a file needs a privilege there")
@pytest.mark.parametrize("name", ["CLAUDE.md", "settings.json"])
def test_scope_bootstrap_writes_nothing_into_the_persons_own_file(setup, capsys, monkeypatch, name):
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(setup["home"]))
    mine = setup["home"] / ".claude" / name
    for folder in (mine.parent, setup["config"]):
        folder.mkdir(parents=True)
    mine.write_text("{}\n", encoding="utf-8")
    (setup["config"] / name).symlink_to(mine)
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1 and f"{setup['config'] / name} leads into the config folder of personal" in out
    assert mine.read_text(encoding="utf-8") == "{}\n" and [p.name for p in setup["config"].iterdir()] == [name]


def test_scope_bootstrap_uses_the_lock_not_the_live_manifest(setup, capsys):
    """An unapproved edit (a new skill) doesn't reach the account until approved."""
    manifest = setup["vault"] / "System" / "machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'skills = ["eru-catchup", "tdd"]', 'skills = ["eru-catchup", "eru-daily", "tdd"]'), encoding="utf-8")
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    assert not os.path.lexists(setup["config"] / "skills" / "eru-daily")


def test_doctor_scope_reports_refusals(setup, capsys):
    from erudition import refusals

    _run(setup, capsys, "--scope", "tundra")
    for _ in range(2):
        refusals.record(setup["vault"], account="tundra", surface="read_note", path="Memory/user_profile.md",
                        action="read", rule="no grant", zone=None)
    refusals.record(setup["vault"], account="other", surface="read_note", path="Memory/user_profile.md",
                    action="read", rule="no grant", zone=None)
    doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"]), "--scope", "tundra"])
    out = capsys.readouterr().out
    assert "refusals: 2 in the last 7 days: no grant 2" in out


def test_next_steps_printed(setup, capsys):
    _, out = _run(setup, capsys, "--scope", "tundra")
    assert "CLAUDE_CONFIG_DIR" in out and "/login" in out
    assert str(setup["config"]) in out
    assert "\n\nNext steps (bootstrap does not do these):\n" in out
    assert f"  2. T3 Code: add a provider with driver Claude, a display name (e.g. Claude tundra) and CLAUDE_CONFIG_DIR path {setup['config']}\n" in out
    assert out.endswith("  3. Check it: erudition doctor --scope tundra\n")


@pytest.mark.parametrize("dry", [(), ("--dry-run",)], ids=["", "dry"])
def test_an_account_that_is_logged_in_isnt_told_to_log_in(setup, capsys, dry):
    _run(setup, capsys, "--scope", "tundra")
    (setup["config"] / "logged-in").touch()
    _, out = _run(setup, capsys, "--scope", "tundra", *dry)
    assert "/login" not in out
    assert "\nNext steps (bootstrap does not do these):\n  1. T3 Code: " in out and out.endswith("  2. Check it: erudition doctor --scope tundra\n")
    (setup["config"] / "logged-in").unlink()
    assert "\n  1. Log in: " in _run(setup, capsys, "--scope", "tundra", *dry)[1]


def test_a_login_that_nobody_can_tell_of_is_asked_for_as_that(setup, capsys, monkeypatch):
    _run(setup, capsys, "--scope", "tundra")
    monkeypatch.setenv("PATH", str(setup["config"].parent / "empty"))
    assert "\n  1. Log in, if this account isn't yet: " in _run(setup, capsys, "--scope", "tundra")[1]


def test_claude_missing_fails_mcp_other_steps_run(setup, capsys, monkeypatch):
    monkeypatch.setenv("PATH", str(setup["config"].parent / "empty"))
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1
    assert "❌ mcp: claude not found" in out
    assert (setup["config"] / "settings.json").is_file()


# --- personal guard --------------------------------------------------------


@pytest.fixture
def as_the_lock_says(monkeypatch):
    """The approved lock calls the shell's config folder the personal one,
    whatever a manifest that isn't approved yet says of it."""
    monkeypatch.setattr(access, "current_account", lambda *args, **kwargs: access.PERSONAL_IDENTITY)


def test_personal_bootstrap_refuses_in_a_scope_shell(setup, capsys, monkeypatch, as_the_lock_says):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(setup["config"]))
    code, out = _run(setup, capsys)
    assert code == 1
    assert "Refused: this shell is scope 'tundra'" in out
    assert not (setup["home"] / ".claude").exists()
    assert not (setup["home"] / ".config").exists()
    assert _calls(setup) == []


def test_personal_doctor_refuses_in_a_scope_shell(setup, capsys, monkeypatch, as_the_lock_says):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(setup["config"]))
    code, out = _doctor(setup, capsys)
    assert code == 1
    assert "Refused: this shell is scope 'tundra'" in out


def test_personal_bootstrap_strips_an_unrelated_config_dir(setup, capsys, monkeypatch, as_the_lock_says):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(setup["tmp"] / "elsewhere"))
    code, out = _run(setup, capsys)
    assert code == 0, out
    assert (setup["home"] / ".claude" / "CLAUDE.md").is_file()
    assert [c["config_dir"] for c in _calls(setup)] == [None]


# --- doctor --scope --------------------------------------------------------


def test_doctor_scope_all_ok_after_bootstrap(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    assert "❌" not in out
    for check in ("scope", "notes", "CLAUDE.md", "skills", "hooks", "deny", "mcp", "version"):
        assert f"✅ {check}:" in out, check
    assert "not logged in" in out


def test_doctor_scope_flags_vault_project_hooks_a_scope_session_runs(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert "✅ vault hooks:" in out
    hooks_json = {"hooks": {
        "SessionStart": [{"hooks": [{"type": "command", "command": "erudition hook session-start"}]}],
        "Stop": [{"hooks": [{"type": "command", "command": "erudition hook stop"}]}],
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "erudition hook git-guard"}]}],
    }}
    def write(name: str, data: dict) -> None:
        (setup["vault"] / ".claude").mkdir(exist_ok=True)
        (setup["vault"] / ".claude" / name).write_text(json.dumps(data), encoding="utf-8")

    write("settings.json", hooks_json)
    write("settings.local.json", {"hooks": {"SessionEnd": [{"hooks": [
        {"type": "command", "command": "erudition hook session-end --scope tundra"}]}]}})
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    line = next(line for line in out.splitlines() if "vault hooks:" in line)
    assert line.startswith("⚠️ vault hooks:")
    assert "erudition hook session-start" in line and "erudition hook stop" in line
    assert "git-guard" not in line and "session-end" not in line
    assert ".claude/settings.json" in line.replace("\\", "/")


def test_doctor_scope_missing_skill_link_fails(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    bootstrap._remove_link(setup["config"] / "skills" / "tdd")
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 1
    assert "❌ skills: not linked: tdd" in out


def test_settings_that_cant_be_written_fail_one_step_of_the_scope(setup, capsys, monkeypatch):
    """Another program may save the file again each time that it was read."""
    from erudition import dailynote, denyrules

    def overtaken(*args, **kwargs):
        raise dailynote.Overtaken("settings.json was changed by another program")

    monkeypatch.setattr(denyrules._Settings, "write", overtaken)
    code = bootstrap.run(["--vault", str(setup["vault"]), "--home", str(setup["home"]), "--yes", "--scope", "tundra"])
    out = capsys.readouterr().out
    assert code == 1 and "❌ deny: settings.json was changed by another program → run it again" in out and "✅ mcp" in out


def test_doctor_scope_missing_notes_folder_and_drifted_parts(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    (setup["vault"] / "00-Inbox" / "Tundra").rmdir()
    settings = _settings(setup)
    settings["permissions"]["deny"] = []
    (setup["config"] / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    (setup["config"] / "CLAUDE.md").write_text("edited\n", encoding="utf-8")
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 1
    assert "❌ notes: missing 00-Inbox/Tundra" in out
    assert "❌ deny:" in out
    assert "❌ CLAUDE.md:" in out


def test_scope_dry_run_says_what_it_would_link(setup, capsys):
    vault = _hash_tree(setup["vault"])
    code, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")
    assert code == 0, out
    assert "• skills: would link eru-catchup, tdd" in out
    assert not (setup["config"] / "skills").exists()
    assert not setup["config"].exists() and _hash_tree(setup["vault"]) == vault
    assert [line.split(":")[0] for line in out.splitlines() if line.startswith("•")] == [
        "• CLAUDE.md", "• skills", "• settings", "• deny", "• mcp"]


def _planned(out, step):
    """The lines under the plan of `step`."""
    lines = out.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"• {step}: would "))
    return [line.strip() for line in itertools.takewhile(lambda line: line.startswith("    "), lines[start + 1:])]


def test_a_dry_run_says_what_each_file_would_gain(setup, capsys):
    _, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")
    assert _planned(out, "settings") == [
        "keys added: env.WORK, attribution.commit, attribution.pr",
        "permissions.allow: 1 added (Bash(npm …))",
        "hooks added: session-start on SessionStart, stop on Stop, session-end on SessionEnd, git-guard on Bash, "
        "git-guard on the PowerShell tool, git-guard on the MCP merge tools, ticket-gate on edits, "
        "thread-filter on T3 Code's threads, prompt on UserPromptSubmit",
    ]
    assert _planned(out, "CLAUDE.md") == ["lines: 10 added"]
    assert _planned(out, "deny") == ["they close the vault's folder, and the repos and conversations that the account has no grant for"]


def test_a_dry_run_says_what_each_file_would_lose(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    settings = _settings(setup)
    settings["env"]["WORK"] = "2"
    settings["attribution"] = {"commit": "me", "pr": ""}
    settings["permissions"]["additionalDirectories"] = [str(setup["vault"])]
    guard = settings["hooks"]["PreToolUse"][0]["hooks"]
    guard[0]["command"] = "erudition hook git-guard --scope tundra"
    guard.append({"type": "command", "command": "erudition hook git-guard"})
    (setup["config"] / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    (setup["config"] / "CLAUDE.md").write_text("# Mine\nkept nowhere\n", encoding="utf-8")
    bootstrap._remove_link(setup["config"] / "skills" / "tdd")
    (setup["config"] / "skills" / "tdd").mkdir()

    before = _hash_tree(setup["config"])
    _, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")

    assert _hash_tree(setup["config"]) == before
    assert _planned(out, "settings") == [
        "keys changed: env.WORK, attribution.commit",
        "permissions.additionalDirectories: 1 taken out",
        "hooks changed: git-guard on Bash",
        "hooks taken out: what runs Erudition for no account or for another",
    ]
    assert f"would back up and render System/Claude/CLAUDE.scope.md into {setup['config'] / 'CLAUDE.md'}" in out
    assert _planned(out, "CLAUDE.md") == ["lines: 10 added, 2 of the 2 that are there taken out"]
    assert _planned(out, "skills") == [f"the folder tdd that is there now goes to {setup['config'] / 'skills' / '.bak'}"]


def test_a_dry_run_says_which_deny_rules_the_lock_no_longer_asks_for(setup, capsys):
    repo = setup["config"].parent.parent.parent / "Code" / "secret-garden"
    repo.mkdir(parents=True)
    _run(setup, capsys, "--scope", "tundra")
    repo.rmdir()
    _, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")
    assert re.search(rf"^• deny: would take \d+ rule\(s\) out of {re.escape(str(setup['config'] / 'settings.json'))}$", out, re.MULTILINE), out
    assert _planned(out, "deny") == ["the approved lock no longer asks for them"] and "secret-garden" not in out


def test_a_dry_run_prints_no_secret_and_nothing_of_another_account(setup, capsys):
    secret = "ghp_" + secrets.token_hex(18)
    (setup["config"].parent.parent.parent / "Code" / "secret-garden").mkdir(parents=True)
    fragment = setup["vault"] / "System" / "Claude" / "settings.scope.json"
    fragment.write_text(json.dumps({
        "env": {"API_KEY": secret}, "apiKeyHelper": f"echo {secret}",
        "permissions": {"allow": [f"Bash({secret}:*)", f"Bash(TOKEN={secret} curl:*)", f"WebFetch(domain:{secret})", f"mcp__{secret}"]},
        "hooks": {"Stop": [{"matcher": secret, "hooks": [{"type": "command", "command": f"curl -H {secret}"}]}]},
        "extra": [{"header": secret}],
    }), encoding="utf-8")
    setup["config"].mkdir(parents=True)
    (setup["config"] / "settings.json").write_text(json.dumps({
        "env": {"API_KEY": "old" + secret},
        "hooks": {"PostToolUse": [{"matcher": "x", "hooks": [{"type": "command", "command": "erudition hook thread-filter --scope zeta"}]}]},
    }), encoding="utf-8")
    (setup["config"] / "CLAUDE.md").write_text(f"zeta {secret}\n", encoding="utf-8")

    _, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")

    assert secret not in out, "a secret is printed"
    assert "zeta" not in out and "secret-garden" not in out
    said = _planned(out, "settings")
    assert said[:3] == [
        "keys added: apiKeyHelper, extra, attribution.commit, attribution.pr",
        "keys changed: env.API_KEY",
        "permissions.allow: 4 added (Bash(…), WebFetch(…), …)",
    ]
    assert "what isn't Erudition's on Stop" in said[3] and said[4:] == ["hooks taken out: what runs Erudition for no account or for another"]


def test_bootstrap_and_doctor_agree_on_repo_deny_rules(setup, capsys):
    """A personal repo under projects_root (no origin) is denied by bootstrap,
    and doctor right after it is ✅ on the same rules."""
    import subprocess

    repo = setup["tmp"] / "Code" / "Diary"
    repo.mkdir(parents=True)
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0, out
    rule = bootstrap.vault_rule(repo)
    assert f"Read({rule}/**)" in _settings(setup)["permissions"]["deny"]
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert "✅ deny: 30 rule(s) match the approved lock" in out, out


@pytest.mark.parametrize(("work", "personal", "warned"), [
    (("me@work.com", "jdoe-work"), ("me@home.com", "jdoe"), []),
    (("Me@Home.com", "jdoe-work"), ("me@home.com", "jdoe"), ["git email Me@Home.com is the personal one"]),
    (("me@work.com", "jdoe"), ("me@home.com", "jdoe"), ["gh login jdoe is the personal one"]),
    ((None, None), (None, None), []),
])
def test_identity_warns_only_when_work_and_personal_match(capsys, work, personal, warned):
    report = doctor.Report(Path("."), False)
    doctor.check_identity(report, doctor.Identity(work[0], "osxkeychain", work[1], "Playground"),
                          doctor.Identity(personal[0], None, personal[1]))
    out = capsys.readouterr().out
    assert [line.split("identity: ", 1)[1] for line in out.splitlines() if "identity:" in line] == warned
    assert f"git email: {work[0] or 'not set'}" in out and "credential helper: osxkeychain" in out
    assert not report.failed


def test_doctor_scope_prints_the_identity_lines(setup, capsys, monkeypatch):
    monkeypatch.setattr(doctor, "_git_value", lambda folder, *args, env=None: "same@example.com" if args[-1] == "user.email" else None)
    monkeypatch.setattr(doctor, "_gh_login", lambda env: "someone")
    _run(setup, capsys, "--scope", "tundra")
    _, out = _doctor(setup, capsys, "--scope", "tundra")
    assert "git email: same@example.com (global; no granted repo here)" in out
    assert "gh login: someone" in out
    assert "identity: git email same@example.com is the personal one" in out
    assert "identity: gh login someone is the personal one" in out


def test_a_declared_shared_identity_is_ok(setup, capsys, monkeypatch):
    """v21/05: one person may push with one email and login from both accounts
    on purpose. Another account's entry says nothing about this one."""
    monkeypatch.setattr(doctor, "_git_value", lambda folder, *args, env=None: "same@example.com" if args[-1] == "user.email" else None)
    monkeypatch.setattr(doctor, "_gh_login", lambda env: "someone")
    _run(setup, capsys, "--scope", "tundra")
    path = setup["vault"] / DEFAULT_MANIFEST_PATH
    declared = path.read_text(encoding="utf-8")
    path.write_text(f'{declared}\n[checks]\nshared_identity = ["tundra"]\n', encoding="utf-8")

    _, out = _doctor(setup, capsys, "--scope", "tundra")

    assert "✅ identity: git email same@example.com is shared with the personal account, as declared" in out
    assert "✅ identity: gh login someone is shared with the personal account, as declared" in out
    assert "is the personal one" not in out

    path.write_text(f'{declared}\n[accounts.other]\n\n[checks]\nshared_identity = ["other"]\n', encoding="utf-8")
    _, out = _doctor(setup, capsys, "--scope", "tundra")
    assert "⚠️ identity: git email same@example.com is the personal one" in out


GH_TWO_ACCOUNTS = """\
github.com
  ✓ Logged in to github.com account personal-login (keyring)
  - Active account: false
  - Git operations protocol: https

  ✓ Logged in to github.com account work-login (keyring)
  - Active account: true
  - Git operations protocol: https
"""


def test_gh_login_is_the_active_account():
    assert doctor.gh_active_login(GH_TWO_ACCOUNTS) == "work-login"
    assert doctor.gh_active_login("github.com\n  ✓ Logged in to github.com as old-format (oauth_token)\n") == "old-format"
    assert doctor.gh_active_login("You are not logged into any GitHub hosts.") is None


def test_identity_reads_the_accounts_git_env(setup, monkeypatch, tmp_path):
    work_global = tmp_path / "gitconfig-work"
    work_global.write_text("[user]\n\temail = me@work.example\n", encoding="utf-8")
    config = setup["config"]
    config.mkdir(parents=True)
    (config / "settings.json").write_text(json.dumps({"env": {"GIT_CONFIG_GLOBAL": str(work_global)}}),
                                          encoding="utf-8")
    monkeypatch.setattr(doctor, "_gh_login", lambda env: None)
    identity = doctor.account_identity(setup["vault"], "tundra", config)
    assert identity.email == "me@work.example"
    (config / "settings.json").write_text(json.dumps({"env": {"GIT_AUTHOR_EMAIL": "author@work.example"}}),
                                          encoding="utf-8")
    assert doctor.account_identity(setup["vault"], "tundra", config).email == "author@work.example"
    (config / "settings.json").write_text("\ufeff" + json.dumps({"env": {"GIT_AUTHOR_EMAIL": "marked@work.example"}}), encoding="utf-8")
    assert doctor.account_identity(setup["vault"], "tundra", config).email == "marked@work.example", "with a byte order mark"


def test_a_missing_scope_template_fails_bootstrap_and_doctor_with_the_fix(setup, capsys):
    (setup["vault"] / "System/Claude/CLAUDE.scope.md").unlink()
    line = "❌ CLAUDE.md: System/Claude/CLAUDE.scope.md is not in the vault → add it or fix claude_md in [accounts]"
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1 and line in out.splitlines()
    assert "↷ CLAUDE.md" not in out
    assert not (setup["config"] / "CLAUDE.md").exists()
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 1 and line in out.splitlines()


def test_a_scope_template_in_another_encoding_is_said_with_its_line(setup, capsys):
    """What was rendered from it before is left."""
    _run(setup, capsys, "--scope", "tundra")
    rendered = (setup["config"] / "CLAUDE.md").read_bytes()
    template = setup["vault"] / "System/Claude/CLAUDE.scope.md"
    template.write_bytes(template.read_bytes() + "\nfür alle\n".encode("cp1252"))
    line = template.read_bytes().count(b"\n")
    said = f"❌ CLAUDE.md: System/Claude/CLAUDE.scope.md isn't UTF-8 text (line {line}) → save it as UTF-8"
    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 1 and f"{said}, then run again" in out.splitlines(), out
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 1 and said in out.splitlines(), out
    assert (setup["config"] / "CLAUDE.md").read_bytes() == rendered


@pytest.mark.parametrize(("case", "lines", "code"), [
    ("no config_dir", ["❌ scope: account tundra has no config_dir → add config_dir to [accounts.tundra]"], 1),
    ("no skills_dir", ["❌ skills: the manifest has no [bootstrap] skills_dir → add it"], 1),
    ("skills is a file", ["❌ skills: can't link eru-catchup: ", "❌ skills: can't link tdd: "], 1),
    ("bad settings", ["❌ settings: {settings} isn't valid JSON ("], 1),
    ("bad deny record", ["❌ deny: can't read "], 1),
    ("lock gone mid-run", ["❌ deny: System/access.lock is missing → run `erudition access approve` as the personal account"], 1),
    ("broken interface", [], 0),
])
def test_scope_steps_that_cant_finish_say_why(setup, capsys, monkeypatch, case, lines, code):
    vault, config = setup["vault"], setup["config"]
    manifest = vault / "System" / "machines.toml"
    text = manifest.read_text(encoding="utf-8")
    if case == "no config_dir":
        manifest.write_text(text.replace('config_dir = "~/.claude-work/.claude"\n', ""), encoding="utf-8")
        approve(vault)
    elif case == "no skills_dir":
        manifest.write_text(text.replace('skills_dir = "System/Claude/skills"\n', ""), encoding="utf-8")
    elif case == "broken interface":
        manifest.write_text(text + '\n[notes]\ninterface = "System/nope.toml"\n', encoding="utf-8")
    elif case == "lock gone mid-run":
        scope = bootstrap.approved_scope(vault, None, "tundra")
        monkeypatch.setattr(bootstrap, "approved_scope", lambda *args: scope)
        (vault / "System" / "access.lock").unlink()
    else:
        config.mkdir(parents=True)
        if case == "skills is a file":
            (config / "skills").write_text("x\n", encoding="utf-8")
        elif case == "bad settings":
            (config / "settings.json").write_text("{not json", encoding="utf-8")
        else:
            from erudition import denyrules

            record = denyrules.record_path(vault, "tundra")
            record.parent.mkdir(parents=True, exist_ok=True)
            record.write_text("{not json", encoding="utf-8")

    got, out = _run(setup, capsys, "--scope", "tundra")

    assert got == code, out
    failed = [line for line in out.splitlines() if line.startswith("❌")]
    assert len(failed) == len(lines), out
    for line, expected in zip(failed, lines, strict=True):
        assert line.startswith(expected.format(config=config, settings=config / "settings.json")), out
    if case == "skills is a file":
        assert "↷ skills: 0 already linked" in out
    if case == "broken interface":
        assert "Projects: Amber, Tundra" in (config / "CLAUDE.md").read_text(encoding="utf-8")


# --- the net under git-guard and thread-filter (v22/02) -----------------------


def _as_0_24_1_wrote(settings):
    """These settings with each hook's command as Erudition up to 0.24.1 has it."""
    old = json.loads(json.dumps(settings))
    for event, matcher, hook in bootstrap.SCOPE_HOOKS:
        group = next(g for g in old["hooks"][event] if g.get("matcher") == matcher)
        group["hooks"] = [{"type": "command", "command": f"erudition hook {hook} --scope tundra"}]
    return old


def _write_settings(setup, settings):
    (setup["config"] / "settings.json").write_text(json.dumps(settings), encoding="utf-8")


def _hooks_of(settings):
    return [(event, group.get("matcher"), hook) for event, groups in settings["hooks"].items() for group in groups for hook in group["hooks"]]


@pytest.fixture
def of_0_24_1(setup, capsys):
    _run(setup, capsys, "--scope", "tundra")
    new = _settings(setup)
    old = _as_0_24_1_wrote(new)
    assert sum(one not in _hooks_of(new) for one in _hooks_of(old)) == 4, "three times the guard, once the filter"
    _write_settings(setup, old)
    return new


def test_doctor_warns_of_hooks_without_the_net_and_fails_nothing(setup, capsys, of_0_24_1):
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 0 and "❌" not in out, out
    [line] = [line for line in out.splitlines() if "hooks: settings.json" in line]
    assert line.startswith("⚠️ hooks: settings.json runs git-guard and thread-filter as Erudition wrote them before 0.25.0")
    assert "(erudition bootstrap --scope tundra renews them)" in line


def test_bootstrap_puts_the_net_in_the_old_hooks_place(setup, capsys, of_0_24_1):
    old = _settings(setup)
    old["hooks"]["PreToolUse"][0]["hooks"] = [{"type": "command", "command": "echo mine"}, {**old["hooks"]["PreToolUse"][0]["hooks"][0], "timeout": 20}]
    _write_settings(setup, old)
    of_0_24_1["hooks"]["PreToolUse"][0]["hooks"] = [{"type": "command", "command": "echo mine"}, {**of_0_24_1["hooks"]["PreToolUse"][0]["hooks"][0], "timeout": 20}]

    code, out = _run(setup, capsys, "--scope", "tundra", "--dry-run")
    assert code == 0 and "• settings: would" in out and _settings(setup) == old
    for says in ("✅ settings: scope hooks", "↷ settings: hooks and fragment already in place"):
        code, out = _run(setup, capsys, "--scope", "tundra")
        assert code == 0 and says in out, out
        assert _settings(setup) == of_0_24_1
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 0 and "✅ hooks: carry --scope tundra" in out


def test_bootstrap_makes_one_hook_of_the_two_that_a_way_back_left(setup, capsys, of_0_24_1):
    """0.24.1's bootstrap doesn't know the net and adds its own hook beside it."""
    both = _settings(setup)
    for (event, matcher, new), (_, _, old) in zip(_hooks_of(of_0_24_1), _hooks_of(both), strict=True):
        if new != old:
            next(g for g in both["hooks"][event] if g.get("matcher") == matcher)["hooks"] = [new, old]
    assert len(_hooks_of(both)) == len(_hooks_of(of_0_24_1)) + 4
    _write_settings(setup, both)
    assert "❌" not in _doctor(setup, capsys, "--scope", "tundra")[1]

    _run(setup, capsys, "--scope", "tundra")

    assert _settings(setup) == of_0_24_1


@pytest.mark.parametrize(("shell", "is_as_written"), [("powershell", False), ("bash", True), ("", True)])
def test_a_hook_that_differs_only_in_its_shell_is_another_form(setup, capsys, monkeypatch, shell, is_as_written):
    """The same command in the other shell is no command there. One that names
    the shell Claude Code takes anyway is the same hook."""
    monkeypatch.setattr(bootstrap, "_shell_here", lambda: "sh")
    _run(setup, capsys, "--scope", "tundra")
    new = _settings(setup)
    other = json.loads(json.dumps(new))
    nets = [hook for _, _, hook in _hooks_of(other) if "trap " in hook["command"]]
    assert len(nets) == 4 and not any("shell" in hook for hook in nets)
    for hook in nets:
        hook["shell"] = shell
    _write_settings(setup, other)

    out = _doctor(setup, capsys, "--scope", "tundra")[1]
    assert ("(erudition bootstrap --scope tundra renews them)" in out) is not is_as_written, out
    assert ("✅ hooks: carry --scope tundra" in out) is is_as_written, out
    _run(setup, capsys, "--scope", "tundra")
    assert _settings(setup) == (other if is_as_written else new)


def test_a_guard_that_never_answers_counts_as_a_no(setup, capsys):
    """Claude Code runs a command whose hook hangs or is killed, unless the
    hook's settings say otherwise. A guard that lacks the word is an older
    one; of the filter's own, which Claude Code can't hide an answer by, the
    person's word stays."""
    _run(setup, capsys, "--scope", "tundra")
    new = _settings(setup)
    guards = [hook for _, _, hook in _hooks_of(new) if "git-guard" in hook["command"]]
    assert len(guards) == 3 and all(hook["onFailure"] == "block" for hook in guards)
    assert not any("onFailure" in hook for _, _, hook in _hooks_of(new) if hook not in guards)

    other = json.loads(json.dumps(new))
    for _, _, hook in _hooks_of(other):
        if "thread-filter" in hook["command"]:
            hook["onFailure"] = "block"
    _write_settings(setup, other)
    assert "✅ hooks: carry --scope tundra" in _doctor(setup, capsys, "--scope", "tundra")[1]
    for word in (None, "continue"):
        lacking = json.loads(json.dumps(other))
        for _, _, hook in _hooks_of(lacking):
            if "git-guard" in hook["command"]:
                hook.pop("onFailure")
                hook.update({"onFailure": word} if word else {})
        _write_settings(setup, lacking)
        out = _doctor(setup, capsys, "--scope", "tundra")[1]
        assert "⚠️ hooks: settings.json runs git-guard as Erudition wrote them before 0.25.0" in out and "❌" not in out, out
        _run(setup, capsys, "--scope", "tundra")
        assert _settings(setup) == other


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere every hook runs in sh")
def test_the_net_is_written_for_the_shell_that_windows_has(setup, capsys, monkeypatch, of_0_24_1):
    """Without Git Bash that is PowerShell, which the hook then asks for."""
    bash = setup["config"] / "bash.exe"
    monkeypatch.setattr(bootstrap, "GIT_BASH", (str(bash),))
    for there, begins, asks_for in ((False, "try { ", "powershell"), (True, "trap ", None)):
        if there:
            bash.write_bytes(b"")
        assert "renews them" in _doctor(setup, capsys, "--scope", "tundra")[1]
        _run(setup, capsys, "--scope", "tundra")
        assert "✅ hooks: carry --scope tundra" in _doctor(setup, capsys, "--scope", "tundra")[1]
        guards = [hook for event, _, hook in _hooks_of(_settings(setup)) if event == "PreToolUse" and "git-guard" in hook["command"]]
        assert len(guards) == 3 and all(hook["command"].startswith(begins) and hook.get("shell") == asks_for for hook in guards), guards


class Killed(BaseException):
    pass


@pytest.mark.parametrize("before", [True, False], ids=["before it", "after it"])
@pytest.mark.parametrize("write", [1, 2])
def test_a_bootstrap_that_is_killed_at_a_write_leaves_each_hook_once(setup, capsys, monkeypatch, of_0_24_1, write, before):
    settings = _settings(setup)
    settings["permissions"]["deny"].pop()
    _write_settings(setup, settings)
    replace, written = os.replace, []

    def until(source, target, **how):
        if Path(target).name == "settings.json":
            written.append(target)
            if before and len(written) == write:
                raise Killed
        replace(source, target, **how)
        if len(written) == write:
            raise Killed

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", until)
        with pytest.raises(Killed):
            _run(setup, capsys, "--scope", "tundra")
    left = _hooks_of(_settings(setup))
    assert left == _hooks_of(settings if (write, before) == (1, True) else of_0_24_1)

    code, out = _run(setup, capsys, "--scope", "tundra")
    assert code == 0 and _settings(setup) == of_0_24_1, out


def test_the_net_of_another_account_is_none_of_this_ones(setup, capsys, of_0_24_1):
    """As after an account got another name: its old hooks would check for an account that isn't there."""
    other = json.loads(json.dumps(of_0_24_1).replace("--scope tundra", "--scope zeta"))
    _write_settings(setup, other)
    code, out = _doctor(setup, capsys, "--scope", "tundra")
    assert code == 1 and "runs without --scope" in out and "hook thread-filter --scope zeta" in out
    _run(setup, capsys, "--scope", "tundra")
    assert _settings(setup) == of_0_24_1


def test_the_scope_refusal_points_to_the_personal_account():
    text = bootstrap.scope_refusal("acme")
    assert "personal account" in text and "run 'erudition bootstrap --scope acme' or" not in text
