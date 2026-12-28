"""`erudition bootstrap` (ticket v1/05). Every test runs with --home tmp_path
and a fixture vault; `claude` is a fake on PATH that records its arguments.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from erudition import bootstrap, denyrules, doctor
from test_access_runs import really_held

FAKE_CLAUDE = textwrap.dedent(
    """
    import json, os, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps(args) + "\\n")
    if os.environ.get("FAKE_CLAUDE_FAIL") == args[1]:
        sys.exit("boom")
    home = os.environ.get("USERPROFILE") if os.name == "nt" else os.environ["HOME"]
    path = os.path.join(home, ".claude.json")
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    servers = data.setdefault("mcpServers", {})
    if args[:4] == ["mcp", "add", "-s", "user"]:
        name, cmd = args[4], args[6:]
        servers[name] = {"type": "stdio", "command": cmd[0], "args": cmd[1:], "env": {}}
    elif args[:4] == ["mcp", "remove", "-s", "user"]:
        servers.pop(args[4], None)
    json.dump(data, open(path, "w", encoding="utf-8"))
    """
)

MANIFEST = """\
[hosts.thisbox]
projects_root = '{root}'

[hosts.otherbox]
projects_root = '/Users/me/Code'
eru_files = '/Users/me/Files'

[bootstrap]
mcp = true
claude_md_import = "System/Claude/CLAUDE.md"
skills_dir = "System/Claude/skills"
settings_fragment = "System/Claude/settings.fragment.json"

[checks.commands]
git = "https://git-scm.com/downloads"
"""

FRAGMENT = {
    "attribution": {"commit": "", "pr": ""},
    "permissions": {"allow": ["Bash(git status:*)", "Read({vault_path}/**)"]},
    "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": "erudition hook stop"}]}],
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "erudition hook git-guard"}]}
        ],
    },
    "env": {"PROJECTS": "{projects_root}", "HOME_DIR": "{home}"},
}

REPO_START = {"hooks": [{"type": "command", "command": "erudition hook repo-start", "timeout": 300}]}
REPO_STOP = {"hooks": [{"type": "command", "command": "erudition hook repo-stop", "timeout": 900}]}
PROMPT = {"hooks": [{"type": "command", "command": "erudition hook prompt", "timeout": 10}]}
MERGE_GUARD = {"matcher": "mcp__.*__(pull_request_merge|merge_pull_request)",
               "hooks": [{"type": "command", "command": "erudition hook git-guard"}]}
POWERSHELL_GUARD = {"matcher": "PowerShell", "hooks": [{"type": "command", "command": "erudition hook git-guard"}]}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A fixture vault, an empty home, and a fake `claude` first on PATH."""
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    vault, home, root, bin_dir = (tmp_path / n for n in ("vault", "home", "Code", "bin"))
    for folder in (home, root, bin_dir):
        folder.mkdir()
    claude_dir = vault / "System" / "Claude"
    (claude_dir / "skills" / "tdd").mkdir(parents=True)
    (claude_dir / "skills" / "tdd" / "SKILL.md").write_text("tdd\n", encoding="utf-8")
    (claude_dir / "skills" / "ticket").mkdir()
    (claude_dir / "CLAUDE.md").write_text("# Global\n", encoding="utf-8")
    (claude_dir / "settings.fragment.json").write_text(json.dumps(FRAGMENT), encoding="utf-8")
    (vault / "System" / "machines.toml").write_text(MANIFEST.format(root=root), encoding="utf-8")

    (bin_dir / "fake_claude.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(
            f'@"{sys.executable}" "{bin_dir / "fake_claude.py"}" %*\n', encoding="utf-8"
        )
    else:
        script = bin_dir / "claude"
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "fake_claude.py"}" "$@"\n')
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    log = tmp_path / "claude-calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.chdir(tmp_path)
    return {"vault": vault, "home": home, "root": root, "log": log, "tmp": tmp_path}


def _run(setup, capsys, *extra, ask=None):
    def no_prompt(question):
        raise AssertionError(f"unexpected prompt: {question}")

    argv = ["--vault", str(setup["vault"]), "--home", str(setup["home"]), *extra]
    exit_code = bootstrap.run(argv, ask=ask or no_prompt)
    return exit_code, capsys.readouterr().out


def _claude_calls(setup):
    if not setup["log"].exists():
        return []
    return [json.loads(line) for line in setup["log"].read_text(encoding="utf-8").splitlines()]


def test_fresh_home_writes_the_user_config(setup, capsys):
    exit_code, out = _run(setup, capsys)

    config = setup["home"] / ".config" / "erudition" / "erudition.toml"
    data = tomllib.loads(config.read_text(encoding="utf-8"))
    assert os.path.samefile(data["vault_path"], setup["vault"])
    assert exit_code == 0, out
    assert "✅ user config" in out
    assert "erudition doctor" in out
    assert "\n\nChanged: user config, mcp, CLAUDE.md, skills, settings, hooks, merge_guard, powershell_guard.\n" in out


def test_fresh_home_registers_the_mcp_server(setup, capsys):
    _run(setup, capsys)

    assert _claude_calls(setup) == [["mcp", "add", "-s", "user", "erudition", "--", "erudition"]]


def test_an_old_eru_entry_is_replaced(setup, capsys):
    (setup["home"] / ".claude.json").write_text(
        json.dumps({"mcpServers": {"erudition": {"type": "stdio", "command": "python",
                                           "args": ["-m", "erudition.server"],
                                           "env": {"ERUDITION_VAULT_PATH": "x"}}}}),
        encoding="utf-8",
    )

    _, out = _run(setup, capsys)

    assert _claude_calls(setup) == [
        ["mcp", "remove", "-s", "user", "erudition"],
        ["mcp", "add", "-s", "user", "erudition", "--", "erudition"],
    ]
    assert "✅ mcp" in out


def test_a_matching_eru_entry_is_left_alone(setup, capsys):
    (setup["home"] / ".claude.json").write_text(
        json.dumps({"mcpServers": {"erudition": {"type": "stdio", "command": "erudition", "args": [], "env": {}}}}),
        encoding="utf-8",
    )

    _, out = _run(setup, capsys)

    assert _claude_calls(setup) == []
    assert "↷ mcp" in out


def test_the_mcp_name_comes_from_the_manifest(setup, capsys):
    manifest = setup["vault"] / "System" / "machines.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("mcp = true\n", 'mcp = true\nmcp_name = "notes"\n'),
        encoding="utf-8",
    )

    _run(setup, capsys)

    assert _claude_calls(setup) == [["mcp", "add", "-s", "user", "notes", "--", "erudition"]]


def test_missing_claude_cli_fails_the_mcp_step_and_the_run_goes_on(setup, capsys, monkeypatch):
    monkeypatch.setenv("PATH", str(setup["tmp"] / "empty"))

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1
    assert "❌ mcp: claude not found" in out
    assert "✅ user config" in out


def test_fresh_home_gets_the_claude_md_import(setup, capsys):
    _run(setup, capsys)

    text = (setup["home"] / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
    assert text == f"@{setup['vault'].as_posix()}/System/Claude/CLAUDE.md\n"


def test_claude_md_also_imports_rtk_when_present(setup, capsys):
    (setup["home"] / ".claude").mkdir()
    (setup["home"] / ".claude" / "RTK.md").write_text("rtk\n", encoding="utf-8")

    _run(setup, capsys)

    lines = (setup["home"] / ".claude" / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    assert lines == [f"@{setup['vault'].as_posix()}/System/Claude/CLAUDE.md", "@RTK.md"]


def test_an_existing_claude_md_is_backed_up(setup, capsys):
    (setup["home"] / ".claude").mkdir()
    (setup["home"] / ".claude" / "CLAUDE.md").write_text("# my old rules\n", encoding="utf-8")

    _, out = _run(setup, capsys)

    backups = list((setup["home"] / ".claude").glob("CLAUDE.md.bak-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "# my old rules\n"
    assert re.fullmatch(r"CLAUDE\.md\.bak-\d{8}-\d{6}", backups[0].name)
    assert f"Backup: {backups[0]}" in out


def test_a_missing_import_target_fails_the_step(setup, capsys):
    (setup["vault"] / "System" / "Claude" / "CLAUDE.md").unlink()

    shutil.rmtree(setup["vault"] / "System" / "Claude" / "skills")
    exit_code, out = _run(setup, capsys)

    assert exit_code == 1
    assert "❌ CLAUDE.md:" in out and "System/Claude/CLAUDE.md" in out
    assert "❌ skills: System/Claude/skills is not in the vault" in out and "✅ settings" in out
    assert not (setup["home"] / ".claude" / "CLAUDE.md").exists()


def _skills(setup):
    return setup["home"] / ".claude" / "skills"


def _vault_skill(setup, name):
    return setup["vault"] / "System" / "Claude" / "skills" / name


def _is_link(path):
    return os.path.realpath(path) != os.path.abspath(path)


def test_fresh_home_links_each_vault_skill(setup, capsys):
    _run(setup, capsys)

    for name in ("tdd", "ticket"):
        link = _skills(setup) / name
        assert _is_link(link)
        assert os.path.samefile(link, _vault_skill(setup, name))
    assert (_skills(setup) / "tdd" / "SKILL.md").read_text(encoding="utf-8") == "tdd\n"


def test_a_real_skill_folder_is_moved_aside_before_linking(setup, capsys):
    old = _skills(setup) / "tdd"
    old.mkdir(parents=True)
    (old / "SKILL.md").write_text("my local tdd\n", encoding="utf-8")

    _, out = _run(setup, capsys)

    assert _is_link(_skills(setup) / "tdd")
    moved = list((_skills(setup) / ".bak").glob("tdd-*"))
    assert len(moved) == 1
    assert (moved[0] / "SKILL.md").read_text(encoding="utf-8") == "my local tdd\n"
    assert f"Backup: {moved[0]}" in out


def test_skills_not_in_the_vault_are_left_alone(setup, capsys):
    other = _skills(setup) / "pdf"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("pdf\n", encoding="utf-8")

    _run(setup, capsys)

    assert not _is_link(other)
    assert (other / "SKILL.md").read_text(encoding="utf-8") == "pdf\n"


def test_a_link_to_somewhere_else_is_repointed(setup, capsys):
    elsewhere = setup["tmp"] / "old-skills" / "tdd"
    elsewhere.mkdir(parents=True)
    _run(setup, capsys)  # links everything
    link = _skills(setup) / "tdd"
    bootstrap._remove_link(link)
    bootstrap._make_link(link, elsewhere)

    _run(setup, capsys)

    assert os.path.samefile(link, _vault_skill(setup, "tdd"))
    assert elsewhere.is_dir()  # the old target itself is untouched


def _settings(setup):
    return json.loads((setup["home"] / ".claude" / "settings.json").read_text(encoding="utf-8"))


def _write_settings(setup, data):
    (setup["home"] / ".claude").mkdir(exist_ok=True)
    (setup["home"] / ".claude" / "settings.json").write_text(json.dumps(data), encoding="utf-8")


def _guarded(settings):
    """The matchers of the groups that run git-guard."""
    return [group.get("matcher") for group in settings["hooks"]["PreToolUse"]
            if any(hook["command"].startswith("erudition hook git-guard") for hook in group["hooks"])]


def _guard_warnings(setup):
    report = doctor.Report(setup["home"], False, echo=False)
    doctor.check_merge_guard(report)
    doctor.check_merge_guard(report, "powershell_guard")
    return [(record.id, record.status) for record in report.records]


GIT_GUARD = {"type": "command", "command": "erudition hook git-guard"}


def test_settings_with_the_guard_on_bash_alone_get_the_one_on_powershell(setup, capsys):
    _write_settings(setup, {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [GIT_GUARD]}, MERGE_GUARD]}})
    assert _guard_warnings(setup) == [("powershell_guard", "warn")]

    exit_code, out = _run(setup, capsys)

    assert exit_code == 0 and "✅ powershell_guard: added git-guard on the PowerShell tool" in out
    assert _guarded(_settings(setup)) == ["Bash", MERGE_GUARD["matcher"], "PowerShell"]
    assert _guard_warnings(setup) == []
    before = _snapshot(setup["home"], setup["vault"])
    _run(setup, capsys)
    assert _snapshot(setup["home"], setup["vault"]) == before


@pytest.mark.parametrize("group", [
    {"matcher": "PowerShell"}, {"matcher": "Bash|PowerShell"}, {"matcher": "Bash, PowerShell"},
    {"matcher": "PowerShell | Bash"}, {"matcher": "*"}, {"matcher": ""}, {}, {"matcher": None}, {"matcher": ".*"},
    {"matcher": "^(Bash|PowerShell)$"}, {"matcher": "Shell$|Bash$"}, {"matcher": "^(?!Edit)"},
], ids=str)
def test_a_group_that_takes_powershell_already_gets_no_second_one(setup, capsys, group):
    _write_settings(setup, {"hooks": {"PreToolUse": [{**group, "hooks": [{**GIT_GUARD, "timeout": 30}]}, MERGE_GUARD]}})
    assert _guard_warnings(setup) == []
    _run(setup, capsys)
    assert _guarded(_settings(setup))[0] == group.get("matcher") and "PowerShell" not in _guarded(_settings(setup))[1:]


@pytest.mark.parametrize("group", [
    {"matcher": "Bash"}, {"matcher": "Power"}, {"matcher": "powershell"}, {"matcher": "Bash|Power Shell"},
    {"matcher": "^Bash$"}, {"matcher": "^Shell"}, {"matcher": "[P"}, {"matcher": 7}, {"matcher": ["PowerShell"]},
    # JavaScript, which reads these, takes neither for the tool's name
    {"matcher": r"\APowerShell"}, {"matcher": "(?i)powershell"},
    {"matcher": "PowerShell", "hooks": [{**GIT_GUARD, "if": "PowerShell(git push *)"}]},
    {"matcher": "PowerShell", "hooks": [{"type": "command", "command": "erudition hook ticket-gate"}]},
], ids=str)
def test_a_group_that_doesnt_take_every_powershell_command_doesnt_count(setup, group):
    _write_settings(setup, {"hooks": {"PreToolUse": [{"hooks": [GIT_GUARD], **group}, MERGE_GUARD]}})
    assert _guard_warnings(setup) == [("powershell_guard", "warn")]


def test_doctor_reports_a_guard_that_isnt_on_powershell(setup, capsys):
    _run(setup, capsys)
    doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"])])
    assert "PowerShell guard" not in capsys.readouterr().out
    settings = _settings(setup)
    settings["hooks"]["PreToolUse"].remove(POWERSHELL_GUARD)
    _write_settings(setup, settings)
    doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"])])
    line, = [line for line in capsys.readouterr().out.splitlines() if "PowerShell guard" in line]
    assert line.startswith("⚠️ PowerShell guard:") and "erudition bootstrap" in line


def test_fresh_home_gets_the_fragment_with_placeholders_filled(setup, capsys):
    _run(setup, capsys)

    settings = _settings(setup)
    vault, home, root = (setup[k].as_posix() for k in ("vault", "home", "root"))
    assert settings["permissions"]["allow"] == ["Bash(git status:*)", f"Read({vault}/**)"]
    assert settings["env"] == {"PROJECTS": root, "HOME_DIR": home}
    assert settings["hooks"]["Stop"][0]["hooks"][0]["command"] == "erudition hook stop"


def test_settings_merge_into_what_is_already_there(setup, capsys):
    _write_settings(setup, {
        "model": "opus",
        "attribution": {"commit": "Co-Authored-By: Claude", "keep": True},
        "permissions": {"allow": ["Bash(ls:*)", "Bash(git status:*)"], "deny": ["Read(.env)"]},
        "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "erudition hook stop"}]}],
            "PreToolUse": [
                {"matcher": "Bash", "hooks": [{"type": "command", "command": "rtk hook"}]}
            ],
        },
    })

    _run(setup, capsys)

    settings = _settings(setup)
    assert settings["model"] == "opus"
    assert settings["attribution"] == {"commit": "", "pr": "", "keep": True}
    assert settings["permissions"]["deny"] == ["Read(.env)"]
    assert settings["permissions"]["allow"] == [
        "Bash(ls:*)", "Bash(git status:*)", f"Read({setup['vault'].as_posix()}/**)"
    ]
    assert settings["hooks"]["Stop"] == [
        {"hooks": [{"type": "command", "command": "erudition hook stop"}]}, REPO_STOP
    ]
    assert settings["hooks"]["PreToolUse"] == [
        {"matcher": "Bash", "hooks": [
            {"type": "command", "command": "rtk hook"},
            {"type": "command", "command": "erudition hook git-guard"},
        ]},
        MERGE_GUARD,
        POWERSHELL_GUARD,
    ]
    backups = list((setup["home"] / ".claude").glob("settings.json.bak-*"))
    assert len(backups) == 1
    original = json.loads(backups[0].read_text(encoding="utf-8"))
    assert original["model"] == "opus" and "pr" not in original["attribution"]


def test_an_undefined_placeholder_fails_and_leaves_settings_alone(setup, capsys):
    fragment = dict(FRAGMENT, env={"FILES": "{eru_files}"})
    (setup["vault"] / "System" / "Claude" / "settings.fragment.json").write_text(
        json.dumps(fragment), encoding="utf-8"
    )
    _write_settings(setup, {"model": "opus"})

    exit_code, out = _run(setup, capsys, "--yes")

    assert exit_code == 1
    assert "❌ host: [hosts.thisbox] lacks eru_files" in out
    assert "❌ settings:" in out and "{eru_files}" in out
    assert _settings(setup) == {"model": "opus", "hooks": {"SessionStart": [REPO_START], "Stop": [REPO_STOP],
                                                          "UserPromptSubmit": [PROMPT], "PreToolUse": [MERGE_GUARD, POWERSHELL_GUARD]}}


# --- host values the fragment needs (0.4.2) -------------------------------------


def _manifest_text(setup):
    return (setup["vault"] / "System" / "machines.toml").read_text(encoding="utf-8")


def _use_fragment(setup, **env):
    (setup["vault"] / "System" / "Claude" / "settings.fragment.json").write_text(
        json.dumps(dict(FRAGMENT, env=env)), encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("path", "windows", "rule"),
    [
        ("D:\\GitHub\\Eru", True, "//d/GitHub/Eru"),
        ("C:/Users/me/My Vault", True, "//c/Users/me/My Vault"),
        ("/Users/me/GitHub/Eru", False, "//Users/me/GitHub/Eru"),
        ("/home/me/eru", False, "//home/me/eru"),
    ],
)
def test_vault_rule_per_os(path, windows, rule):
    assert bootstrap.vault_rule(path, windows=windows) == rule


def test_vault_rule_is_built_in(setup, capsys):
    """The Mac case: a host section without vault_rule still fills it."""
    _use_fragment(setup, RULE="{vault_rule}")

    exit_code, out = _run(setup, capsys)

    assert exit_code == 0, out
    assert _settings(setup)["env"]["RULE"] == bootstrap.vault_rule(setup["vault"])
    assert "vault_rule" not in tomllib.loads(_manifest_text(setup))["hosts"]["thisbox"]


def test_a_host_vault_rule_wins(setup, capsys):
    _use_fragment(setup, RULE="{vault_rule}")
    text = _manifest_text(setup).replace("[hosts.thisbox]\n", "[hosts.thisbox]\nvault_rule = '//x/custom'\n")
    (setup["vault"] / "System" / "machines.toml").write_text(text, encoding="utf-8")

    _run(setup, capsys)

    assert _settings(setup)["env"]["RULE"] == "//x/custom"


def test_a_known_host_is_asked_for_a_missing_key_and_it_goes_in_its_section(setup, capsys):
    _use_fragment(setup, FILES="{eru_files}")
    text = _manifest_text(setup).replace("[hosts.otherbox]", "# other machine\n[hosts.otherbox]")
    (setup["vault"] / "System" / "machines.toml").write_text(text, encoding="utf-8")
    exit_code, out = _run(setup, capsys, "--dry-run")
    assert "• host: would ask for eru_files and add eru_files to [hosts.thisbox]" in out
    assert _manifest_text(setup) == text
    questions = []

    def ask(question):
        questions.append(question)
        return "/data/files"

    exit_code, out = _run(setup, capsys, ask=ask)

    assert exit_code == 0, out
    assert questions == ["eru_files for thisbox (e.g. otherbox: /Users/me/Files), required by the settings fragment: "]
    manifest = tomllib.loads(_manifest_text(setup))
    assert manifest["hosts"]["thisbox"]["eru_files"] == "/data/files"
    assert manifest["hosts"]["otherbox"] == {"projects_root": "/Users/me/Code", "eru_files": "/Users/me/Files"}
    assert "eru_files = '/data/files'\n\n# other machine\n[hosts.otherbox]" in _manifest_text(setup)
    assert _settings(setup)["env"]["FILES"] == "/data/files"
    assert "✅ host: added eru_files to [hosts.thisbox]" in out


def test_a_required_key_left_blank_twice_fails_and_writes_nothing(setup, capsys):
    _use_fragment(setup, FILES="{eru_files}", MORE="{more_files}")
    before = _manifest_text(setup)
    asked = []

    exit_code, out = _run(setup, capsys, ask=lambda q: asked.append(q) or "  ")

    assert exit_code == 1
    assert len(asked) == 2
    assert "❌ host: no value for eru_files, which the settings fragment needs" in out
    assert _manifest_text(setup) == before


def test_a_new_host_is_not_asked_for_built_ins(setup, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    _use_fragment(setup, RULE="{vault_rule}", CODE="{projects_root}")
    text = _manifest_text(setup).replace("[hosts.otherbox]\n", "[hosts.otherbox]\nvault_rule = '//Users/me/Eru'\n")
    (setup["vault"] / "System" / "machines.toml").write_text(text, encoding="utf-8")
    asked = []

    def ask(question):
        asked.append(question.split(" ")[0])
        return "" if question.startswith("eru_files") else "/code"

    exit_code, out = _run(setup, capsys, ask=ask)

    assert exit_code == 0, out
    assert asked == ["eru_files", "projects_root"]
    assert tomllib.loads(_manifest_text(setup))["hosts"]["newbox"] == {"projects_root": "/code"}
    assert _settings(setup)["env"]["RULE"] == bootstrap.vault_rule(setup["vault"])


def test_unknown_host_is_asked_for_and_appended(setup, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    (setup["vault"] / "System" / "machines.toml").write_text(_manifest_text(setup).rstrip("\n"), encoding="utf-8")
    answers = {"eru_files": "E:/Files", "projects_root": "E:/Code"}
    asked = []

    def ask(question):
        key = next(k for k in answers if k in question)
        asked.append(key)
        return answers[key]

    exit_code, out = _run(setup, capsys, ask=ask)

    assert exit_code == 0, out
    assert sorted(asked) == ["eru_files", "projects_root"]
    manifest = tomllib.loads((setup["vault"] / "System" / "machines.toml").read_text(encoding="utf-8"))
    assert manifest["hosts"]["newbox"] == answers
    assert manifest["hosts"]["thisbox"]  # the rest of the file is intact
    assert '"https://git-scm.com/downloads"\n\n[hosts.newbox]\n' in _manifest_text(setup)
    assert _settings(setup)["env"]["PROJECTS"] == "E:/Code"
    assert "✅ host" in out


def test_an_added_host_is_read_back_from_where_it_was_written(setup, capsys, monkeypatch):
    """The config may name a manifest elsewhere; bootstrap goes by the default place."""
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    config = setup["home"] / ".config/erudition/erudition.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f"vault_path = '{setup['vault']}'\nmanifest_path = 'System/this-vault.toml'\n", encoding="utf-8")
    (setup["vault"] / "System/this-vault.toml").write_text("not = [toml\n", encoding="utf-8")

    exit_code, out = _run(setup, capsys, ask=lambda question: "E:/Code" if "projects_root" in question else "E:/Files")

    assert exit_code == 0, out
    assert _settings(setup)["env"]["PROJECTS"] == "E:/Code"


def test_unknown_host_under_yes_fails_and_appends_nothing(setup, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    before = (setup["vault"] / "System" / "machines.toml").read_bytes()

    exit_code, out = _run(setup, capsys, "--yes")

    assert exit_code == 1
    assert "❌ host: newbox is not in" in out
    assert (setup["vault"] / "System" / "machines.toml").read_bytes() == before


@pytest.mark.parametrize("extra", [["--yes"], []])
def test_a_manifest_without_hosts_skips_the_host_step(setup, capsys, extra):
    _use_fragment(setup, HOME_DIR="{home}")
    text = "[bootstrap]" + _manifest_text(setup).split("[bootstrap]")[1].replace("mcp = true", "mcp = false")
    (setup["vault"] / "System" / "machines.toml").write_text(text, encoding="utf-8")

    exit_code, out = _run(setup, capsys, *extra)

    assert exit_code == 0, out
    assert "↷ host: System/machines.toml lists no hosts\n" in out
    assert "↷ mcp: not enabled in the manifest\n" in out
    assert _manifest_text(setup) == text


def test_known_host_is_left_alone(setup, capsys):
    _, out = _run(setup, capsys)

    assert "↷ host: thisbox" in out


def _snapshot(*roots):
    """Every path under the roots with its bytes and mtime (links not followed)."""
    state = {}
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            for name in dirnames + filenames:
                path = os.path.join(dirpath, name)
                st = os.lstat(path)
                data = open(path, "rb").read() if os.path.isfile(path) and name in filenames else None
                state[path] = (data, st.st_mtime_ns, os.path.realpath(path))
    return state


def _status_lines(out):
    return [line for line in out.splitlines() if line[:1] in ("✅", "↷", "❌", "•")]


def test_second_run_changes_nothing(setup, capsys):
    (setup["home"] / ".claude").mkdir()
    (setup["home"] / ".claude" / "CLAUDE.md").write_text("# old\n", encoding="utf-8")
    _write_settings(setup, {"model": "opus"})
    _run(setup, capsys)
    before = _snapshot(setup["home"], setup["vault"])
    calls = len(_claude_calls(setup))

    exit_code, out = _run(setup, capsys)

    assert exit_code == 0
    assert all(line.startswith("↷") for line in _status_lines(out)), out
    assert [line.split(":")[0] for line in _status_lines(out)] == [
        "↷ vault", "↷ prerequisites", "↷ host", "↷ user config", "↷ mcp", "↷ CLAUDE.md", "↷ skills", "↷ settings",
        "↷ hooks", "↷ merge_guard", "↷ powershell_guard"]
    assert "↷ skills: 2 already linked" in out
    assert _snapshot(setup["home"], setup["vault"]) == before
    assert len(_claude_calls(setup)) == calls
    assert "Backup:" not in out


def test_dry_run_changes_nothing(setup, capsys):
    (setup["home"] / ".claude").mkdir()
    (setup["home"] / ".claude" / "CLAUDE.md").write_text("# old\n", encoding="utf-8")
    before = _snapshot(setup["home"], setup["vault"])

    exit_code, out = _run(setup, capsys, "--dry-run")

    assert exit_code == 0
    assert _snapshot(setup["home"], setup["vault"]) == before
    assert _claude_calls(setup) == []
    planned = [line.split(":")[0] for line in _status_lines(out) if line.startswith("•")]
    assert planned == ["• user config", "• mcp", "• CLAUDE.md", "• skills", "• settings", "• hooks", "• merge_guard",
                       "• powershell_guard"]


def test_a_dry_run_says_what_it_would_change_in_each_file(setup, capsys):
    config = setup["home"] / ".config" / "erudition" / "erudition.toml"
    config.parent.mkdir(parents=True)
    config.write_text('vault_path = "/an/old/place"\nmemory_mirror = "everywhere"\n', encoding="utf-8")
    (setup["home"] / ".claude").mkdir()
    (setup["home"] / ".claude" / "CLAUDE.md").write_text("# old\nmine\n", encoding="utf-8")
    _write_settings(setup, {"env": {"PROJECTS": "/x"}, "permissions": {"allow": ["Bash(ls:*)"]}, "attribution": {}})

    _, out = _run(setup, capsys, "--dry-run")

    home, vault = setup["home"], setup["vault"].as_posix()
    assert (f"• user config: would write vault_path to {config}\n    vault_path: /an/old/place → {vault}\n") in out
    assert (f"• CLAUDE.md: would back up and write {home / '.claude' / 'CLAUDE.md'} as an import of System/Claude/CLAUDE.md\n"
            "    lines: 1 added, 2 of the 2 that are there taken out\n") in out
    assert (f"• settings: would back up and merge System/Claude/settings.fragment.json into {home / '.claude' / 'settings.json'}\n"
            "    keys added: env.HOME_DIR, attribution.commit, attribution.pr\n"
            "    keys changed: env.PROJECTS\n"
            "    permissions.allow: 2 added (Bash(git …), Read(…))\n"
            "    hooks added: stop on Stop, git-guard on Bash\n") in out


def test_missing_prerequisite_shows_its_hint_and_the_run_goes_on(setup, capsys):
    manifest = setup["vault"] / "System" / "machines.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + 'no-such-tool-xyz = "https://example.com/install"\n',
        encoding="utf-8",
    )

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1
    assert "❌ prerequisites: no-such-tool-xyz not found → install it: https://example.com/install" in out
    assert "✅ settings" in out


def test_vault_defaults_to_the_current_folder(setup, capsys, monkeypatch):
    monkeypatch.chdir(setup["vault"])

    exit_code = bootstrap.run(["--home", str(setup["home"]), "--yes"])

    assert exit_code == 0
    assert (setup["home"] / ".config" / "erudition" / "erudition.toml").is_file()


def test_no_vault_found_under_yes_fails(setup, capsys):
    exit_code = bootstrap.run(["--home", str(setup["home"]), "--yes"])

    assert exit_code == 1
    assert "❌ vault: no vault found" in capsys.readouterr().out


def _configure_vault(setup, monkeypatch, source, vault):
    if source == "env":
        monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    else:
        config = setup["home"] / ".config" / "erudition" / "erudition.toml"
        config.parent.mkdir(parents=True)
        config.write_text(f"vault_path = '{vault.as_posix()}'\n", encoding="utf-8")


@pytest.mark.parametrize("source", ["env", "user config"])
def test_vault_falls_back_to_the_configured_vault(setup, capsys, monkeypatch, tmp_path, source):
    """Run from a folder that isn't a vault (the home folder, say), bootstrap
    sets up the vault this machine is configured for and says where it came from."""
    monkeypatch.chdir(tmp_path)
    _configure_vault(setup, monkeypatch, source, setup["vault"])

    exit_code = bootstrap.run(["--home", str(setup["home"]), "--yes"])

    out = capsys.readouterr().out
    assert exit_code == 0, out
    assert f"vault: {setup['vault'].resolve()} (configured)" in out


def test_a_configured_folder_that_is_not_a_vault_fails_naming_it(setup, capsys, monkeypatch, tmp_path):
    not_vault = tmp_path / "Code"
    monkeypatch.chdir(tmp_path)
    _configure_vault(setup, monkeypatch, "user config", not_vault)

    exit_code = bootstrap.run(["--home", str(setup["home"]), "--yes"])

    assert exit_code == 1
    assert f"❌ vault: {not_vault.resolve()} has neither" in capsys.readouterr().out


def test_the_erudition_command_runs_bootstrap(setup):
    import subprocess

    # Piped output with the platform's default encoding (cp1252 on Windows),
    # as when Claude Code or a shell pipe reads it: ✅/↷ must not crash it.
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    result = subprocess.run(
        [sys.executable, "-m", "erudition", "bootstrap", "--dry-run", "--yes",
         "--vault", str(setup["vault"]), "--home", str(setup["home"])],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )

    assert result.returncode == 0, result.stderr
    assert "Dry run: nothing was changed." in result.stdout
    assert "↷ vault:" in result.stdout


# --- failure paths (v11 unreached probe) -------------------------------------


def test_a_host_table_without_its_header_fails_and_writes_nothing(setup, capsys):
    _use_fragment(setup, FILES="{eru_files}")
    text = _manifest_text(setup).replace("[hosts.thisbox]\nprojects_root", "hosts.thisbox.projects_root")
    (setup["vault"] / "System" / "machines.toml").write_text(text, encoding="utf-8")

    exit_code, out = _run(setup, capsys, ask=lambda question: "/data/files")

    assert exit_code == 1
    assert ("❌ host: can't find the [hosts.thisbox] header to add eru_files → "
            "add them to [hosts.thisbox] in System/machines.toml by hand") in out
    assert _manifest_text(setup) == text


def test_a_user_config_without_vault_path_keeps_its_other_keys(setup, capsys):
    config = setup["home"] / ".config" / "erudition" / "erudition.toml"
    config.parent.mkdir(parents=True)
    config.write_text("auto_commit = true\n", encoding="utf-8")

    _run(setup, capsys)

    assert config.read_text(encoding="utf-8") == f"vault_path = '{setup['vault'].as_posix()}'\nauto_commit = true\n"
    every_control = "".join(map(chr, [*range(32), 127]))
    for value in ("it's", 'C:\\Users\\o\'brien "x"', "a\tb", "a\r\nb", f"it's {every_control}", *every_control):
        assert tomllib.loads(f"v = {bootstrap._toml_string(value)}")["v"] == value


@pytest.mark.parametrize(("fail", "line", "calls"), [
    ("remove", "❌ mcp: claude mcp remove failed: boom → remove erudition by hand", ["remove"]),
    ("add", "❌ mcp: claude mcp add failed: boom → add it by hand", ["remove", "add"]),
])
def test_a_failing_claude_mcp_command_fails_the_step(setup, capsys, monkeypatch, fail, line, calls):
    (setup["home"] / ".claude.json").write_text(
        json.dumps({"mcpServers": {"erudition": {"type": "stdio", "command": "python", "args": []}}}), encoding="utf-8")
    monkeypatch.setenv("FAKE_CLAUDE_FAIL", fail)

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1
    assert line in out.splitlines()
    assert [call[1] for call in _claude_calls(setup)] == calls


def test_a_skill_link_that_cant_be_made_stops_the_skills_step(setup, capsys):
    (setup["home"] / ".claude").mkdir()
    (setup["home"] / ".claude" / "skills").write_text("not a folder\n", encoding="utf-8")

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1
    (line,) = [line for line in out.splitlines() if line.startswith("❌ skills:")]
    assert line.startswith("❌ skills: can't link tdd: ")
    assert line.endswith(f"→ link {_skills(setup) / 'tdd'} → {_vault_skill(setup, 'tdd')} by hand")
    assert "✅ settings" in out


@pytest.mark.parametrize(("break_it", "reason"), [
    ("settings", "{settings} isn't valid JSON ("),
    ("missing fragment", "System/Claude/settings.fragment.json is not in the vault → "
                         "add it or fix [bootstrap] settings_fragment"),
    ("bad fragment", "System/Claude/settings.fragment.json isn't valid JSON ("),
])
def test_unreadable_settings_or_fragment_fail_and_write_nothing(setup, capsys, break_it, reason):
    settings = setup["home"] / ".claude" / "settings.json"
    fragment = setup["vault"] / "System" / "Claude" / "settings.fragment.json"
    if break_it == "settings":
        settings.parent.mkdir()
        settings.write_text("{not json", encoding="utf-8")
    elif break_it == "missing fragment":
        fragment.unlink()
    else:
        fragment.write_text("{not json", encoding="utf-8")

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1
    assert "❌ settings: " + reason.format(settings=settings) in out
    assert "↷ host: thisbox" in out
    if break_it == "settings":
        assert settings.read_text(encoding="utf-8") == "{not json"
    else:
        assert _settings(setup) == {"hooks": {"SessionStart": [REPO_START], "Stop": [REPO_STOP],
                                              "UserPromptSubmit": [PROMPT], "PreToolUse": [MERGE_GUARD, POWERSHELL_GUARD]}}


def test_a_hook_already_there_in_another_shape_is_not_added_again(setup, capsys):
    stop = {"type": "command", "command": "erudition hook stop", "timeout": 30}
    _write_settings(setup, {"hooks": {"Stop": [{"hooks": [stop]}]}})
    (setup["vault"] / "System" / "Claude" / "settings.fragment.json").write_text(
        json.dumps(dict(FRAGMENT, cleanupPeriodDays=30, includeCoAuthoredBy=False)), encoding="utf-8")

    _run(setup, capsys)

    settings = _settings(setup)
    assert settings["hooks"]["Stop"] == [{"hooks": [stop]}, REPO_STOP]
    assert (settings["cleanupPeriodDays"], settings["includeCoAuthoredBy"]) == (30, False)


def _turn_repo_hooks_off(setup):
    path = setup["vault"] / "System" / "machines.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("[bootstrap]\n", "[bootstrap]\nrepo_hooks = false\n"), encoding="utf-8")


def test_repo_hooks_are_added_once_and_taken_out_alone(setup, capsys):
    """A user's own hook shares the group and the event with ours."""
    mine = {"type": "command", "command": "my-hook"}
    _write_settings(setup, {"hooks": {"Stop": [{"hooks": [mine, *REPO_STOP["hooks"]]}], "Notification": [{"hooks": [mine]}],
                                      "UserPromptSubmit": [{"hooks": [mine]}]}})
    _run(setup, capsys)
    once = _settings(setup)
    assert "↷ hooks: repo-start, repo-stop and prompt already in place" in _run(setup, capsys)[1]
    assert _settings(setup) == once

    hooks = _settings(setup)["hooks"]
    assert json.dumps(hooks).count("repo-stop") == json.dumps(hooks).count("repo-start") == 1
    assert hooks["SessionStart"] == [REPO_START]
    assert hooks["UserPromptSubmit"] == [{"hooks": [mine]}, PROMPT]

    _turn_repo_hooks_off(setup)
    exit_code, out = _run(setup, capsys)
    hooks = _settings(setup)["hooks"]
    assert exit_code == 0 and "✅ hooks: removed repo-start, repo-stop and prompt" in out
    assert hooks["Stop"] == [{"hooks": [mine, {"type": "command", "command": "erudition hook stop"}]}]
    assert hooks["Notification"] == hooks["UserPromptSubmit"] == [{"hooks": [mine]}] and "SessionStart" not in hooks
    _, out = _run(setup, capsys)
    assert "↷ hooks: repo_hooks is off in the manifest" in out


def test_an_old_timeout_of_a_repo_hook_is_replaced(setup, capsys):
    _write_settings(setup, {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "erudition hook repo-stop"}]}]}})

    _run(setup, capsys)

    assert REPO_STOP in _settings(setup)["hooks"]["Stop"]
    assert json.dumps(_settings(setup)).count("repo-stop") == 1


def test_hooks_in_another_shape_are_left_alone(setup, capsys):
    (setup["vault"] / "System" / "Claude" / "settings.fragment.json").unlink()
    _write_settings(setup, {"hooks": {"Stop": "nonsense"}})

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1 and "❌ hooks:" in out
    assert _settings(setup) == {"hooks": {"Stop": "nonsense"}}


def test_a_failed_junction_raises_mklinks_first_line(tmp_path, monkeypatch):
    """`capture` stands in for `cmd /c mklink /J`: green proves the handling
    of a refusal, not what Windows prints."""
    import subprocess
    from types import SimpleNamespace

    monkeypatch.setattr(bootstrap, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(bootstrap.programs, "require", lambda name, path=None: name)
    monkeypatch.setattr(bootstrap, "capture", lambda argv, timeout: subprocess.CompletedProcess(
        argv, 1, "", "Cannot create a file when that file already exists.\nmore\n"))

    with pytest.raises(OSError, match=r"^Cannot create a file when that file already exists\.$"):
        bootstrap._make_link(tmp_path / "link", tmp_path)


def test_no_vault_found_asks_for_one(setup, capsys):
    nowhere = setup["tmp"] / "nowhere"
    asked = []
    for answer, line in (("", "❌ vault: no vault found"), (str(nowhere), f"❌ vault: {nowhere.resolve()} is not a folder")):
        exit_code = bootstrap.run(["--home", str(setup["home"])], ask=lambda q, a=answer: asked.append(q) or a)

        assert exit_code == 1
        assert line in capsys.readouterr().out
    assert asked == ["Vault path: ", "Vault path: "]


# --- files replaced whole ----------------------------------------------------


@pytest.mark.parametrize("rel", ["home/.claude/settings.json", "vault/System/machines.toml"])
def test_a_crash_while_writing_leaves_the_file_whole(setup, capsys, monkeypatch, tmp_path, rel):
    """The disk fills up (or the machine stops) before the new text is down.
    The first is a write of bootstrap's own, the second the host's section."""
    _write_settings(setup, {"model": "opus"})
    monkeypatch.setenv("ERUDITION_HOST", "newbox" if rel.startswith("vault") else "thisbox")
    path = tmp_path / rel
    before = path.read_bytes()
    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("no space left")))

    exit_code, out = _run(setup, capsys, ask=lambda question: str(tmp_path / "Code"))

    assert exit_code == 1 and "no space left" in out and "✅ settings" not in out and "✅ host" not in out
    assert path.read_bytes() == before
    assert not [f.name for f in path.parent.iterdir() if f.name.endswith(".tmp")]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes, and a symlink needs a right there")
def test_settings_keep_their_mode_and_the_link_they_are_behind(setup, capsys):
    kept = setup["home"] / "dotfiles" / "claude-settings.json"
    kept.parent.mkdir()
    kept.write_text('{"model": "opus"}', encoding="utf-8")
    kept.chmod(0o600)
    link = setup["home"] / ".claude" / "settings.json"
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(kept)

    _run(setup, capsys)

    assert link.is_symlink() and json.loads(kept.read_text(encoding="utf-8"))["attribution"]
    assert kept.stat().st_mode & 0o777 == 0o600
    assert [f.name for f in kept.parent.iterdir()] == [kept.name]


# --- what another program holds or changes (v22/08, fix 10) -------------------


KEPT = {"model": "opus", "env": {"MINE": "1"}, "permissions": {"deny": ["Read(//etc/**)"]}}


def _unread(monkeypatch, path, times):
    """`path` is refused to its first `times` readers, as while another program has it open."""
    left = [times]

    def held(read):
        def reads(self, *args, **more):
            if self == path and left[0] > 0:
                left[0] -= 1
                raise PermissionError(13, "Permission denied", str(self))
            return read(self, *args, **more)
        return reads

    for name in ("read_text", "read_bytes"):
        monkeypatch.setattr(Path, name, held(getattr(Path, name)))


def _user_config_with_more(setup):
    config = bootstrap.user_config_path(setup["home"])
    config.parent.mkdir(parents=True)
    config.write_text('vault_path = "/an/old/place"\nmemory_mirror = "everywhere"\n', encoding="utf-8")
    return config


def test_settings_held_for_an_instant_keep_all_they_had(setup, capsys, monkeypatch):
    """One read in vain was taken for an empty file, which was then written over."""
    _write_settings(setup, KEPT)
    _unread(monkeypatch, setup["home"] / ".claude" / "settings.json", 1)

    exit_code, out = _run(setup, capsys)

    now = _settings(setup)
    assert now.get("model") == "opus" and now["env"]["MINE"] == "1" and "Read(//etc/**)" in now["permissions"]["deny"], out
    assert exit_code == (0 if sys.platform == "win32" else 1), out


@pytest.mark.parametrize("which", ["settings", "user config", "CLAUDE.md"])
@pytest.mark.parametrize("why", ["held", "utf-16", "a code page"])
def test_a_file_that_cant_be_read_is_named_and_left(setup, capsys, monkeypatch, which, why):
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 0.05)
    if which == "user config":
        path = _user_config_with_more(setup)
    else:
        _write_settings(setup, KEPT)
        path = setup["home"] / ".claude" / ("settings.json" if which == "settings" else "CLAUDE.md")
    if why != "held":
        path.write_text('{\n "note": "café"\n}\n', encoding="utf-16" if why == "utf-16" else "cp1252")
    elif which == "CLAUDE.md":
        path.write_text("# Mine\n", encoding="utf-8")
    before = path.read_bytes()
    with monkeypatch.context() as patched:
        if why == "held":
            _unread(patched, path, 10_000)
        exit_code, out = _run(setup, capsys)

    said = f"can't read {path} (Permission denied) → close the program that has it open, or mend who may read and write it, then run again"
    if why != "held":
        said = f"{path} isn't UTF-8 text (line {1 if why == 'utf-16' else 2}) → save it as UTF-8, then run again"
    assert f"❌ {which}: {said}\n" in out
    assert exit_code == 1 and path.read_bytes() == before
    assert not list(path.parent.glob(f"{path.name}.bak-*")), "nothing was replaced"
    assert "already set up" not in out and out.count("Not everything was done") == 1


def test_a_run_that_could_do_nothing_doesnt_say_all_is_set_up(setup, capsys):
    _run(setup, capsys)
    settings = setup["home"] / ".claude" / "settings.json"
    settings.write_text(settings.read_text(encoding="utf-8")[:40], encoding="utf-8")

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1 and f"❌ settings: {settings} isn't valid JSON (" in out
    assert "already set up" not in out
    assert "\nNot everything was done: put right what is marked ❌ above, then run it again.\n" in out


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows shuts a file that is open elsewhere")
def test_settings_really_held_are_waited_for(setup, capsys):
    _write_settings(setup, KEPT)
    with really_held(setup["home"] / ".claude" / "settings.json", 0.4):
        exit_code, out = _run(setup, capsys)
    assert exit_code == 0 and "✅ settings" in out, out
    assert _settings(setup)["model"] == "opus"


@pytest.mark.parametrize("which", ["settings", "user config", "CLAUDE.md"])
def test_what_another_program_saves_meanwhile_is_kept(setup, capsys, monkeypatch, which):
    """It saves the file while bootstrap's own text for it is on its way to the disk."""
    if which == "user config":
        path, theirs = _user_config_with_more(setup), 'vault_path = "/theirs"\n'
    else:
        _write_settings(setup, KEPT)
        path = setup["home"] / ".claude" / ("settings.json" if which == "settings" else "CLAUDE.md")
        theirs = json.dumps({**KEPT, "theme": "dark"}) if which == "settings" else "# Theirs\n"
    flushed, saved = os.fsync, []

    def saving(file):
        flushed(file)
        if list(path.parent.glob(f".{path.name}.*.tmp")) and not saved:
            saved.append(path.write_text(theirs, encoding="utf-8"))

    monkeypatch.setattr(os, "fsync", saving)
    exit_code, out = _run(setup, capsys)

    assert saved and exit_code == 1, out
    assert f"❌ {which}: {path} was changed by another program meanwhile, so it was left as it is → run it again\n" in out
    left = path.read_text(encoding="utf-8")
    assert json.loads(left)["theme"] == "dark" if which == "settings" else left == theirs


def test_a_file_that_is_deleted_meanwhile_isnt_written_anew(tmp_path, monkeypatch):
    """Whoever deleted it wanted it gone, and what it held is in the text."""
    path, flushed = tmp_path / "settings.json", os.fsync
    path.write_bytes(b"{}")
    monkeypatch.setattr(os, "fsync", lambda file: (flushed(file), path.unlink()))

    with pytest.raises(bootstrap.Overtaken):
        bootstrap.replace_text(path, '{"ours": 1}', b"{}")

    assert list(tmp_path.iterdir()) == []


def saves_after_every_read(monkeypatch, path):
    """Another program saves `path` each time bootstrap has read it: one more
    key of settings, one more line of a text. What it saved."""
    read, saved = bootstrap.text_and_bytes, []

    def reads(asked):
        found = read(asked)
        if asked == path:
            saved.append(f"theirs-{len(saved)}")
            text = found[0] or ""
            theirs = json.dumps({**json.loads(text or "{}"), saved[-1]: True}) if path.suffix == ".json" else f"{text}# {saved[-1]}\n"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(theirs, encoding="utf-8")
        return found

    monkeypatch.setattr(bootstrap, "text_and_bytes", reads)
    return saved


@pytest.mark.parametrize("name, steps", [
    (".claude/settings.json", ["settings", "hooks", *bootstrap.MERGE_GUARDS]), (".claude/CLAUDE.md", ["CLAUDE.md"]), (".config/erudition/erudition.toml", ["user config"])])
def test_no_step_writes_over_a_save_made_since_it_read(setup, capsys, monkeypatch, name, steps):
    path = setup["home"] / name
    saved = saves_after_every_read(monkeypatch, path)

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1 and re.findall(r"❌ (.+?): .* was changed by another program meanwhile", out) == steps, out
    assert len(saved) >= len(steps) and all(one in path.read_text(encoding="utf-8") for one in saved)


@pytest.mark.parametrize("which", ["settings", "user config", "CLAUDE.md"])
def test_a_save_made_while_the_rename_is_waited_for_is_kept(setup, capsys, monkeypatch, which):
    """Windows refuses the rename while the file is open elsewhere; that program saves, then closes it."""
    if which == "user config":
        path = _user_config_with_more(setup)
    else:
        _write_settings(setup, KEPT)
        path = setup["home"] / ".claude" / ("settings.json" if which == "settings" else "CLAUDE.md")
        if which == "CLAUDE.md":
            path.write_text("# Mine\n", encoding="utf-8")
    theirs = json.dumps({**KEPT, "theme": "dark"}) if which == "settings" else 'vault_path = "/theirs"\n'
    replaces, saved = os.replace, []

    def refused_once(source, target, **more):
        if Path(target).name == path.name and not saved:
            saved.append(path.write_text(theirs, encoding="utf-8"))
            raise PermissionError(13, "Permission denied", str(target))
        return replaces(source, target, **more)

    monkeypatch.setattr(os, "replace", refused_once)
    exit_code, out = _run(setup, capsys)

    assert saved and exit_code == 1, out
    assert f"❌ {which}: {path} was changed by another program meanwhile, so it was left as it is → run it again\n" in out
    left = path.read_text(encoding="utf-8")
    assert json.loads(left)["theme"] == "dark" if which == "settings" else left == theirs


def test_a_manifest_changed_while_the_questions_stood_is_kept(setup, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    manifest = setup["vault"] / "System" / "machines.toml"
    theirs = _manifest_text(setup) + "\n[hosts.newbox]\nprojects_root = '/theirs'\n"

    def ask(question):
        manifest.write_text(theirs, encoding="utf-8")
        return "/mine"

    exit_code, out = _run(setup, capsys, ask=ask)

    assert exit_code == 1 and _manifest_text(setup) == theirs
    assert "❌ host: The manifest changed meanwhile; look again. → run erudition bootstrap again\n" in out


def test_a_new_host_leaves_the_manifests_line_endings(setup, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    manifest = setup["vault"] / "System" / "machines.toml"
    before = _manifest_text(setup).encode().replace(b"\n", b"\r\n")
    manifest.write_bytes(before)

    exit_code, out = _run(setup, capsys, ask=lambda question: "/code")

    after = manifest.read_bytes()
    assert exit_code == 0 and after.startswith(before) and after.count(b"\n") == after.count(b"\r\n"), out


def test_files_with_windows_line_endings_are_already_set_up(setup, capsys):
    _run(setup, capsys)
    files = [bootstrap.user_config_path(setup["home"]), *(setup["home"] / ".claude").glob("*.*")]
    for path in files:
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    before = [path.read_bytes() for path in files]

    exit_code, out = _run(setup, capsys)

    assert exit_code == 0 and "Nothing to change: this machine is already set up." in out
    assert [path.read_bytes() for path in files] == before and len(files) >= 3


def test_a_user_config_that_isnt_toml_is_left(setup, capsys):
    """One line of ours in it made it no more valid, and it was called done."""
    path = _user_config_with_more(setup)
    path.write_text('vault_path = "/an/old/place"\nmemory_mirror = \n', encoding="utf-8")
    before = path.read_bytes()

    exit_code, out = _run(setup, capsys)

    assert exit_code == 1 and path.read_bytes() == before
    assert f"❌ user config: {path} isn't valid TOML (" in out and "(at line 2, " in out


def test_a_file_that_cant_be_replaced_fails_its_step_and_the_run_goes_on(setup, capsys, monkeypatch):
    _write_settings(setup, KEPT)
    settings = setup["home"] / ".claude" / "settings.json"
    replaced = os.replace

    def shut(source, target, **more):
        if Path(target).name == "settings.json":
            raise OSError(30, "Read-only file system", str(target))
        replaced(source, target, **more)

    monkeypatch.setattr(os, "replace", shut)
    exit_code, out = _run(setup, capsys)

    assert exit_code == 1 and _settings(setup) == KEPT
    assert f"❌ settings: can't write {settings} (Read-only file system) → " in out
    assert "✅ skills" in out and "✅ mcp" in out


# --- a byte order mark, and files that aren't valid (v22/08, fix 23) ----------


MARK = b"\xef\xbb\xbf"


def _marked(path):
    path.write_bytes(MARK + path.read_bytes())
    return path


def test_files_with_a_byte_order_mark_are_read_as_without_and_left(setup, capsys):
    """PowerShell 5's `Set-Content -Encoding utf8` puts one there. A file isn't
    written only to take it out."""
    _run(setup, capsys)
    files = [_marked(path) for path in (
        setup["home"] / ".claude" / "settings.json", setup["home"] / ".claude" / "CLAUDE.md",
        bootstrap.user_config_path(setup["home"]), setup["vault"] / "System" / "machines.toml",
        setup["vault"] / "System" / "Claude" / "settings.fragment.json")]
    before = [path.read_bytes() for path in files]

    exit_code, out = _run(setup, capsys)

    assert exit_code == 0 and "Nothing to change: this machine is already set up." in out, out
    assert [path.read_bytes() for path in files] == before
    doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"])])
    said = capsys.readouterr().out
    for check in ("host", "user config", "CLAUDE.md", "settings"):
        assert f"✅ {check}: " in said, said


def test_what_bootstrap_writes_back_has_no_byte_order_mark(setup, capsys):
    """Older releases, and every reader of plain TOML or JSON, stop at one."""
    _write_settings(setup, KEPT)
    settings, config = _marked(setup["home"] / ".claude" / "settings.json"), _marked(_user_config_with_more(setup))
    more = tomllib.loads(config.read_bytes().removeprefix(MARK).decode())

    exit_code, out = _run(setup, capsys)

    assert exit_code == 0, out
    assert _settings(setup)["model"] == "opus" and _settings(setup)["attribution"]
    assert tomllib.loads(config.read_text(encoding="utf-8")) == {**more, "vault_path": setup["vault"].resolve().as_posix()}
    assert not settings.read_bytes().startswith(MARK)


BROKEN = {
    "no TOML": (b'auto_commit = true\nvault_path = "x\n', r"isn't valid TOML \(.*\(at line 2, column \d+\)\)"),
    "utf-16": ('vault_path = "x"\n'.encode("utf-16"), r"isn't UTF-8 text \(line 1\)"),
}


@pytest.mark.parametrize(("data", "said"), BROKEN.values(), ids=BROKEN)
@pytest.mark.parametrize("command", ["bootstrap", "doctor"])
def test_a_user_config_that_isnt_valid_is_said_where_the_vault_would_come_from(setup, capsys, command, data, said):
    path = bootstrap.user_config_path(setup["home"])
    path.parent.mkdir(parents=True)
    path.write_bytes(data)

    args = ["--home", str(setup["home"])]
    exit_code = bootstrap.run([*args, "--yes"]) if command == "bootstrap" else doctor.run(args)

    out = capsys.readouterr().out
    assert exit_code == 1 and re.search(rf"❌ vault: {re.escape(str(path))} {said} → ", out), out
    assert "no vault found" not in out and path.read_bytes() == data


@pytest.mark.parametrize("command", ["bootstrap", "doctor"])
@pytest.mark.parametrize("why", ["utf-16", "held"])
def test_a_manifest_that_cant_be_read_is_named(setup, capsys, monkeypatch, command, why):
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 0.05)
    path = setup["vault"] / "System" / "machines.toml"
    if why == "utf-16":
        path.write_text(path.read_text(encoding="utf-8"), encoding="utf-16")
    with monkeypatch.context() as patched:
        if why == "held":
            _unread(patched, path, 10_000)
        run = bootstrap.run if command == "bootstrap" else doctor.run
        exit_code = run(["--vault", str(setup["vault"]), "--home", str(setup["home"])])
    out = capsys.readouterr().out
    assert exit_code == 1
    assert "❌ vault: " + ("System/machines.toml isn't UTF-8 text (line 1). Save it as UTF-8." if why == "utf-16"
                          else f"can't read {path} (Permission denied) → close the program that has it open") in out


@pytest.mark.parametrize(("data", "said"), [
    ('vault_path = "x"\n'.encode("utf-16"), "isn't UTF-8 text (line 1)"), (b"\xef\xbb\xbfa = 1\nb\n", "isn't valid TOML (")])
def test_doctor_says_what_is_wrong_with_the_user_config(setup, capsys, data, said):
    _run(setup, capsys)
    path = bootstrap.user_config_path(setup["home"])
    path.write_bytes(data)
    assert doctor.run(["--vault", str(setup["vault"]), "--home", str(setup["home"])]) == 1
    assert f"❌ user config: {path} {said}" in capsys.readouterr().out


def test_a_stalled_mklink_is_an_oserror(tmp_path, monkeypatch):
    def stalled(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 30)

    monkeypatch.setattr(bootstrap, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(bootstrap.programs, "require", lambda name, path=None: name)
    monkeypatch.setattr(subprocess, "run", stalled)
    with pytest.raises(OSError, match="mklink /J timed out"):
        bootstrap._make_link(tmp_path / "link", tmp_path)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_not_a_vault(tmp_path):
    from erudition.bootstrap import not_a_vault

    assert "not a vault" in not_a_vault(tmp_path)
    assert not_a_vault(tmp_path / "missing") == f"{tmp_path / 'missing'} is not a folder"
    (tmp_path / ".obsidian").mkdir()
    assert not_a_vault(tmp_path) is None
    other = tmp_path / "m"
    write(other / "System/machines.toml", "")
    assert not_a_vault(other) is None
    custom = tmp_path / "c"
    write(custom / "vault.toml", "")
    assert "not a vault" in not_a_vault(custom)
    assert not_a_vault(custom, "vault.toml") is None


def test_bootstrap_refuses_parent_folder(tmp_path, capsys):
    from erudition import bootstrap

    home = tmp_path / "home"
    home.mkdir()
    code = bootstrap.run(["--vault", str(tmp_path), "--home", str(home), "--yes"])
    assert code == 1 and "not a vault" in capsys.readouterr().out
    assert not (home / ".config").exists()


def test_bootstrap_finds_obsidian_vault_in_current_folder(tmp_path, monkeypatch, capsys):
    from erudition import bootstrap

    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(vault)
    bootstrap.run(["--home", str(home), "--yes", "--dry-run"])
    out = capsys.readouterr().out
    assert "no vault found" not in out and str(vault) in out
