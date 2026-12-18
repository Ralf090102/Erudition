"""`contextsettings` (v16/06): an account's context settings in its own
`settings.json`. A server is off through a bare `permissions.deny` entry
`mcp__<server>`, a skill through `skillOverrides` (v16 A1, facts 3 and 6).

Every test runs on a temp vault with an approved lock and temp config
folders under the temp HOME (conftest). Green here proves what the module
writes and refuses; that Claude Code honours those keys is fact 3 and the
ticket's real check, not these tests."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from conftest import approve

import erudition
from erudition import bootstrap, contextsettings as cs

MANIFEST = """\
erudition_version = "{version}"

[hosts.thisbox]
projects_root = '{root}'

[bootstrap]
mcp = true
mcp_name = "eru"
skills_dir = "System/Claude/skills"
settings_fragment = "System/Claude/settings.fragment.json"

[access]
schema = 2

[zones."professional/tundra"]
notes = ["01-Projects/Tundra"]

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [{{ zone = "professional/tundra", allow = ["read", "write", "log"] }}]
skills = ["tdd"]
"""

SCOPE_FRAGMENT = {"permissions": {"deny": ["mcp__fragment_server"]}, "skillOverrides": {"fragment-skill": "off"}}

OTHER_KEYS = """\
{
  "model": "opus",
  "env": {
    "A": "é"
  },
  "permissions": {
    "allow": [
      "Bash(ls:*)"
    ],
    "deny": [
      "Read(//x/**)"
    ]
  },
  "hooks": {}
}
"""


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    vault, root = tmp_path / "vault", tmp_path / "Code"
    root.mkdir()
    claude = vault / "System" / "Claude"
    for skill in ("eru-catchup", "tdd"):
        (claude / "skills" / skill).mkdir(parents=True)
    (claude / "settings.fragment.json").write_text(json.dumps({"skillOverrides": {"personal-fixed": "name-only"}}))
    (claude / "settings.scope.json").write_text(json.dumps(SCOPE_FRAGMENT))
    (vault / "System" / "machines.toml").write_text(MANIFEST.format(root=root, version=erudition.__version__))
    (vault / "01-Projects" / "Tundra").mkdir(parents=True)
    approve(vault)
    home = Path(os.environ["HOME"])
    work = home / ".claude-work" / ".claude"
    work.mkdir(parents=True)
    (home / ".claude").mkdir()
    return {"vault": vault, "work": work, "personal": home / ".claude"}


def _account(world, name="tundra"):
    return cs.account(world["vault"], name)


def _settings(world, name="work"):
    return world[name] / "settings.json"


def test_server_off_adds_a_bare_deny_entry_and_keeps_other_keys_byte_equal(world):
    _settings(world).write_text(OTHER_KEYS, encoding="utf-8")
    acct = _account(world)

    change = cs.set_server(acct, "claude_ai_Meetings", "off")

    after = _settings(world).read_text(encoding="utf-8")
    assert json.loads(after)["permissions"]["deny"] == ["Read(//x/**)", "mcp__claude_ai_Meetings"]
    expected = OTHER_KEYS.replace('"Read(//x/**)"\n', '"Read(//x/**)",\n      "mcp__claude_ai_Meetings"\n')
    assert after == expected
    assert change is not None and change.after == "off" and change.before == "on"
    assert cs.state(acct)["servers"]["claude_ai_Meetings"] == "off"


def _snapshot(world):
    """The settings file's bytes and every change record's bytes."""
    path = _settings(world)
    changes = world["vault"] / ".erudition" / "sessions" / "changes"
    records = {p.name: p.read_bytes() for p in changes.rglob("*.json")} if changes.is_dir() else {}
    return (path.read_bytes() if path.exists() else None), records


def test_skill_change_then_undo_restores_the_bytes_and_leaves_no_empty_key(world):
    _settings(world).write_text(OTHER_KEYS, encoding="utf-8")
    acct = _account(world)

    off = cs.set_skill(acct, "anthropic-skills:deep-research", "off")
    assert json.loads(_settings(world).read_text())["skillOverrides"] == {"anthropic-skills:deep-research": "off"}
    assert cs.state(acct)["skills"]["anthropic-skills:deep-research"] == "off"
    cs.undo(acct, off.id)

    assert _settings(world).read_text(encoding="utf-8") == OTHER_KEYS
    assert cs.state(acct)["changed"] == []


def test_server_off_then_undo_on_a_file_without_permissions_drops_the_keys_it_made(world):
    _settings(world).write_text('{\n  "model": "opus"\n}\n', encoding="utf-8")
    acct = _account(world)

    change = cs.set_server(acct, "claude-artifacts", "off")
    cs.undo(acct, change.id)

    assert _settings(world).read_text(encoding="utf-8") == '{\n  "model": "opus"\n}\n'


def test_missing_settings_file_is_created_with_only_our_key(world):
    acct = _account(world)

    cs.set_skill(acct, "simplify", "name-only")

    assert json.loads(_settings(world).read_text()) == {"skillOverrides": {"simplify": "name-only"}}


def test_setting_the_current_state_writes_and_records_nothing(world):
    _settings(world).write_text(OTHER_KEYS, encoding="utf-8")
    acct = _account(world)
    cs.set_server(acct, "claude_ai_Meetings", "off")
    cs.set_skill(acct, "docs", "off")
    before = _snapshot(world)

    assert cs.set_server(acct, "claude_ai_Meetings", "off") is None
    assert cs.set_skill(acct, "docs", "off") is None
    assert cs.set_skill(acct, "pdf", "on") is None
    assert cs.set_server(acct, "never-denied", "on") is None

    assert _snapshot(world) == before


def test_bootstrap_and_deny_rules_between_two_changes_keep_ours(world):
    """The real `scope_settings` merge and `denyrules.regenerate_account`
    (what `bootstrap --scope` and the hooks run) leave our entries alone."""
    from erudition import access, denyrules
    from erudition.manifest import load_manifest

    acct = _account(world)
    server = cs.set_server(acct, "claude_ai_Meetings", "off")
    cs.set_skill(acct, "docs", "off")

    vault = world["vault"]
    manifest = load_manifest(vault)
    scope = bootstrap.approved_scope(vault, manifest, "tundra")
    fragment = bootstrap.filled_fragment(Path.home(), vault, "System/Claude/settings.scope.json", {})
    current = bootstrap.current_settings(_settings(world))
    _settings(world).write_text(json.dumps(bootstrap.scope_settings(current, vault, scope, fragment), indent=2))
    lock = access.load_lock(vault)
    denyrules.regenerate_account(vault, lock, "tundra", _settings(world), denyrules.lock_sha(lock), "thisbox")
    merged = json.loads(_settings(world).read_text())
    assert "mcp__claude_ai_Meetings" in merged["permissions"]["deny"]
    assert merged["skillOverrides"]["docs"] == "off"

    cs.undo(acct, server.id)

    after = json.loads(_settings(world).read_text())
    assert "mcp__claude_ai_Meetings" not in after["permissions"]["deny"]
    assert "mcp__fragment_server" in after["permissions"]["deny"]
    assert cs.state(acct)["servers"].get("claude_ai_Meetings") == "on"


def test_undo_is_refused_once_the_setting_changed_since(world):
    acct = _account(world)
    change = cs.set_skill(acct, "docs", "off")
    cs.set_skill(acct, "docs", "name-only")
    before = _snapshot(world)

    with pytest.raises(cs.Refused, match="changed since"):
        cs.undo(acct, change.id)

    assert _snapshot(world) == before


def test_undo_of_turning_back_on_turns_the_server_off_again(world):
    acct = _account(world)
    cs.set_server(acct, "claude_ai_Meetings", "off")
    on = cs.set_server(acct, "claude_ai_Meetings", "on")
    assert "permissions" not in json.loads(_settings(world).read_text())

    cs.undo(acct, on.id)

    assert cs.state(acct)["servers"]["claude_ai_Meetings"] == "off"
    assert [c["after"] for c in cs.state(acct)["changed"]] == ["off"]


@pytest.mark.parametrize(("name", "call", "reason"), [
    ("tundra", lambda a: cs.set_server(a, "eru", "off"), "required"),
    ("tundra", lambda a: cs.set_server(a, "t3-code", "off"), "required"),
    ("tundra", lambda a: cs.set_skill(a, "tdd", "off"), "required"),
    ("tundra", lambda a: cs.set_skill(a, "tdd", "name-only"), "required"),
    ("tundra", lambda a: cs.set_server(a, "fragment_server", "on"), "bootstrap"),
    ("tundra", lambda a: cs.set_skill(a, "fragment-skill", "on"), "bootstrap"),
    ("personal", lambda a: cs.set_skill(a, "eru-catchup", "off"), "required"),
    ("personal", lambda a: cs.set_skill(a, "personal-fixed", "on"), "bootstrap"),
    ("personal", lambda a: cs.set_server(a, "eru", "off"), "required"),
])
def test_what_bootstrap_requires_or_writes_is_refused_and_nothing_written(world, name, call, reason):
    folder = "work" if name == "tundra" else "personal"
    _settings(world, folder).write_text(
        json.dumps({"permissions": {"deny": ["mcp__fragment_server"]},
                    "skillOverrides": {"fragment-skill": "off", "personal-fixed": "name-only"}}, indent=2))
    acct = _account(world, name)
    before = _settings(world, folder).read_bytes()

    with pytest.raises(cs.Refused, match=reason):
        call(acct)

    assert _settings(world, folder).read_bytes() == before
    assert not (world["vault"] / ".erudition" / "sessions").exists()


def test_a_deny_rule_denyrules_writes_is_refused(world):
    from erudition import denyrules

    record = denyrules.record_path(world["vault"], "tundra")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"owned": ["mcp__locked"], "wanted": ["mcp__locked"]}))
    _settings(world).write_text(json.dumps({"permissions": {"deny": ["mcp__locked"]}}))
    before = _settings(world).read_bytes()

    with pytest.raises(cs.Refused, match="bootstrap"):
        cs.set_server(_account(world), "locked", "on")

    assert _settings(world).read_bytes() == before


def test_a_deny_entry_written_by_hand_is_shown_but_not_removed(world):
    _settings(world).write_text(json.dumps({"permissions": {"deny": ["mcp__claude_ai_Meetings"]}}))
    acct = _account(world)
    before = _snapshot(world)

    assert cs.state(acct)["servers"] == {"claude_ai_Meetings": "off"}
    with pytest.raises(cs.Refused, match="wasn't added here"):
        cs.set_server(acct, "claude_ai_Meetings", "on")

    assert _snapshot(world) == before


@pytest.mark.parametrize("text", [
    '{\n  // mine\n  "model": "opus"\n}\n',
    '{"model": "opus",}\n',
    '{"model": \n',
    '["not", "an", "object"]\n',
])
def test_a_file_that_isnt_a_json_object_is_refused_and_left_alone(world, text):
    _settings(world).write_text(text, encoding="utf-8")
    acct = _account(world)

    with pytest.raises(cs.Refused, match="nothing changed"):
        cs.set_skill(acct, "docs", "off")

    assert _settings(world).read_text(encoding="utf-8") == text


def test_a_symlinked_settings_file_is_refused_and_left_alone(world, tmp_path):
    real = tmp_path / "elsewhere.json"
    real.write_text("{}\n", encoding="utf-8")
    try:
        _settings(world).symlink_to(real)
    except OSError:
        pytest.skip("this machine can't make symlinks")
    acct = _account(world)

    with pytest.raises(cs.Refused, match="symlink"):
        cs.set_skill(acct, "docs", "off")

    assert real.read_text(encoding="utf-8") == "{}\n" and _settings(world).is_symlink()


def test_a_write_elsewhere_between_read_and_compare_is_seen_and_retried(world, monkeypatch):
    """Another writer is simulated by writing the file during the module's
    second read (the compare); the retry must keep that writer's key."""
    _settings(world).write_text('{\n  "model": "opus"\n}\n')
    acct = _account(world)
    real_read, reads = cs._read, []

    def racing(path):
        reads.append(path)
        if len(reads) == 2:
            path.write_text('{\n  "model": "sonnet"\n}\n')
        return real_read(path)

    monkeypatch.setattr(cs, "_read", racing)
    cs.set_skill(acct, "docs", "off")

    assert json.loads(_settings(world).read_text()) == {"model": "sonnet", "skillOverrides": {"docs": "off"}}
    assert len(reads) > 2


def test_a_file_that_keeps_changing_fails_after_three_tries(world, monkeypatch):
    _settings(world).write_text("{}\n")
    acct = _account(world)
    real_read, count = cs._read, [0]

    def always(path):
        count[0] += 1
        if count[0] % 2 == 0:
            path.write_text(json.dumps({"n": count[0]}))
        return real_read(path)

    monkeypatch.setattr(cs, "_read", always)
    with pytest.raises(cs.Refused, match="changed elsewhere"):
        cs.set_skill(acct, "docs", "off")

    assert "skillOverrides" not in json.loads(_settings(world).read_text())
    assert not (world["vault"] / ".erudition" / "sessions").exists()


def test_a_crash_before_the_rename_leaves_the_file_as_it_was(world, monkeypatch):
    _settings(world).write_text(OTHER_KEYS)
    acct = _account(world)

    def crash(*_args):
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(KeyboardInterrupt):
        cs.set_skill(acct, "docs", "off")
    monkeypatch.undo()

    assert _settings(world).read_text() == OTHER_KEYS
    assert list(world["work"].iterdir()) == [_settings(world)]


def test_a_crash_between_write_and_record_leaves_the_file_as_the_truth(world, monkeypatch):
    acct = _account(world)

    def crash(*_args, **_kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cs, "_save_record", crash)
    with pytest.raises(KeyboardInterrupt):
        cs.set_skill(acct, "docs", "off")
    monkeypatch.undo()

    now = cs.state(acct)
    assert now["skills"] == {"docs": "off"} and now["changed"] == []


def test_a_skill_two_sources_list_under_one_key_has_one_state_and_one_entry(world):
    """02 may list `tdd` as a User and a Built-in skill with one key: one
    `skillOverrides` entry covers both, and a protected key stays protected."""
    acct = _account(world)

    cs.set_skill(acct, "tidy", "off")
    assert cs.set_skill(acct, "tidy", "off") is None
    with pytest.raises(cs.Refused, match="required"):
        cs.set_skill(acct, "tdd", "off")

    assert json.loads(_settings(world).read_text()) == {"skillOverrides": {"tidy": "off"}}
    assert cs.state(acct)["skills"] == {"tidy": "off"}


def test_the_account_is_resolved_from_the_lock_not_a_path(world):
    assert _account(world).config_dir == world["work"]
    assert _account(world, "personal").config_dir == world["personal"]
    with pytest.raises(cs.Refused, match="unknown account"):
        cs.account(world["vault"], "stranger")


def test_a_change_record_holds_what_the_story_reads(world):
    acct = _account(world)

    change = cs.set_server(acct, "claude_ai_Meetings", "off", thread="thread-1")

    files = list((world["vault"] / ".erudition" / "sessions" / "changes" / "tundra").iterdir())
    assert [f.stem for f in files] == [change.id]
    record = json.loads(files[0].read_text())
    assert {k: record[k] for k in ("account", "item", "kind", "before", "after", "thread")} == {
        "account": "tundra", "item": "claude_ai_Meetings", "kind": "server", "before": "on", "after": "off",
        "thread": "thread-1"}
    assert record["at"].endswith("Z")


@pytest.mark.parametrize("text", ['{\n    "model": "opus"\n}', '{\r\n  "model": "opus"\r\n}\r\n'])
def test_change_then_undo_keeps_the_files_indent_and_line_endings(world, text):
    _settings(world).write_bytes(text.encode())
    acct = _account(world)

    change = cs.set_skill(acct, "docs", "off")
    cs.undo(acct, change.id)

    assert _settings(world).read_bytes() == text.encode()
