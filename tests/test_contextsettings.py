"""`contextsettings` (v16/06): an account's context settings in its own
`settings.json`. A server is off through a bare `permissions.deny` entry
`mcp__<server>`, a skill through `skillOverrides` (v16 A1, facts 3 and 6).

Every test runs on a temp vault with an approved lock and temp config
folders under the temp HOME (conftest). Green here proves what the module
writes and refuses; that Claude Code honours those keys is fact 3 and the
ticket's real check, not these tests."""

from __future__ import annotations

import builtins
import datetime as dt
import io
import json
import os
import random
import shutil
from pathlib import Path

import pytest

from conftest import approve

import erudition
from erudition import bootstrap, contextsettings as cs, threadpage
from erudition.manifest import DEFAULT_MANIFEST_PATH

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
    assert json.loads(_settings(world).read_text(encoding="utf-8"))["skillOverrides"] == {"anthropic-skills:deep-research": "off"}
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

    assert json.loads(_settings(world).read_text(encoding="utf-8")) == {"skillOverrides": {"simplify": "name-only"}}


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
    merged = json.loads(_settings(world).read_text(encoding="utf-8"))
    assert "mcp__claude_ai_Meetings" in merged["permissions"]["deny"]
    assert merged["skillOverrides"]["docs"] == "off"

    cs.undo(acct, server.id)

    after = json.loads(_settings(world).read_text(encoding="utf-8"))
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
    assert "permissions" not in json.loads(_settings(world).read_text(encoding="utf-8"))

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

    with pytest.raises(cs.Refused) as refused:
        cs.set_skill(acct, "docs", "off")

    assert refused.value.reason == "settings.json isn't valid JSON"

    assert _settings(world).read_text(encoding="utf-8") == text


def test_a_symlinked_settings_file_is_refused_and_left_alone(world, tmp_path):
    real = tmp_path / "elsewhere.json"
    real.write_text("{}\n", encoding="utf-8")
    try:
        _settings(world).symlink_to(real)
    except OSError:
        pytest.skip("this machine can't make symlinks")
    acct = _account(world)

    with pytest.raises(cs.Refused) as refused:
        cs.set_skill(acct, "docs", "off")

    assert refused.value.reason == "settings.json is a link"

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

    assert json.loads(_settings(world).read_text(encoding="utf-8")) == {"model": "sonnet", "skillOverrides": {"docs": "off"}}
    assert len(reads) > 2


def test_two_changes_from_two_threads_of_one_process_both_land(world, monkeypatch):
    """The page serves each request on its own thread. Each write waits
    (up to a second) for the other to reach its rename too: without one
    lock per settings file both pass the compare and one change is lost."""
    import threading

    _settings(world).write_text("{}\n")
    acct = _account(world)
    real_write, both_compared = cs.dailynote.write_bytes_atomic, threading.Barrier(2, timeout=1)

    def meet_then_write(vault, path, *rest):
        if path == _settings(world):
            try:
                both_compared.wait()
            except threading.BrokenBarrierError:
                pass
        return real_write(vault, path, *rest)

    monkeypatch.setattr(cs.dailynote, "write_bytes_atomic", meet_then_write)
    threads = [threading.Thread(target=cs.set_server, args=(acct, name, "off")) for name in ("one", "two")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(json.loads(_settings(world).read_text(encoding="utf-8"))["permissions"]["deny"]) == ["mcp__one", "mcp__two"]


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

    assert "skillOverrides" not in json.loads(_settings(world).read_text(encoding="utf-8"))
    assert not (world["vault"] / ".erudition" / "sessions").exists()


def test_a_crash_before_the_rename_leaves_the_file_as_it_was(world, monkeypatch):
    _settings(world).write_text(OTHER_KEYS, encoding="utf-8")
    acct = _account(world)

    def crash(*_args):
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(KeyboardInterrupt):
        cs.set_skill(acct, "docs", "off")
    monkeypatch.undo()

    assert _settings(world).read_text(encoding="utf-8") == OTHER_KEYS
    assert list(world["work"].iterdir()) == [_settings(world)]
    assert not [p for p in (world["vault"] / ".erudition").rglob("*") if p.name.endswith(".tmp")]


def test_a_crash_saving_the_pending_record_leaves_the_settings_unwritten(world, monkeypatch):
    acct = _account(world)

    def crash(*_args, **_kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cs, "_save_record", crash)
    with pytest.raises(KeyboardInterrupt):
        cs.set_skill(acct, "docs", "off")
    monkeypatch.undo()

    now = cs.state(acct)
    assert not _settings(world).exists() and now["skills"] == {} and now["changed"] == []


def test_a_crash_after_the_settings_write_still_lets_the_page_turn_the_server_back_on(world, monkeypatch):
    """The crash lands after the rename into `settings.json`, before the
    change record is confirmed: the deny entry is ours and On removes it."""
    acct = _account(world)
    real_save, saves = cs._save_record, []

    def crash_on_confirm(*args, **kwargs):
        saves.append(args)
        if len(saves) == 2:
            raise KeyboardInterrupt
        return real_save(*args, **kwargs)

    monkeypatch.setattr(cs, "_save_record", crash_on_confirm)
    with pytest.raises(KeyboardInterrupt):
        cs.set_server(acct, "claude_ai_Meetings", "off")
    monkeypatch.undo()
    assert cs.state(acct)["servers"] == {"claude_ai_Meetings": "off"}
    assert [c["item"] for c in cs.state(acct)["changed"]] == ["claude_ai_Meetings"]

    cs.set_server(acct, "claude_ai_Meetings", "on")

    assert "permissions" not in json.loads(_settings(world).read_text(encoding="utf-8"))


def test_a_change_record_whose_settings_write_never_landed_is_ignored(world, monkeypatch):
    """Off is recorded and written; a later On crashes after its pending
    record and before the rename. The deny entry stays, and the earlier
    Off still counts as ours."""
    acct = _account(world)
    cs.set_server(acct, "claude_ai_Meetings", "off")

    real_write = cs.dailynote.write_bytes_atomic

    def crash_on_settings(vault, path, *rest):
        if path == _settings(world):
            raise KeyboardInterrupt
        return real_write(vault, path, *rest)

    monkeypatch.setattr(cs.dailynote, "write_bytes_atomic", crash_on_settings)
    with pytest.raises(KeyboardInterrupt):
        cs.set_server(acct, "claude_ai_Meetings", "on")
    assert len(list(acct.changes.iterdir())) == 2
    monkeypatch.undo()
    assert [c["after"] for c in cs.state(acct)["changed"]] == ["off"]

    cs.set_server(acct, "claude_ai_Meetings", "on")

    assert "permissions" not in json.loads(_settings(world).read_text(encoding="utf-8"))


@pytest.mark.parametrize("bad", [{"at": 3}, {"before": None}, {"thread": ["x"]}, {"undone": 1}, {"pending": "yes"}])
def test_a_change_record_with_a_field_of_another_type_is_skipped(world, bad):
    acct = _account(world)
    good = cs.set_skill(acct, "docs", "off")
    record = json.loads((acct.changes / f"{good.id}.json").read_text())
    (acct.changes / "20990101T000000000000Z-0000beef.json").write_text(json.dumps({**record, "item": "other", **bad}))

    assert [c["id"] for c in cs.state(acct)["changed"]] == [good.id]
    cs.undo(acct, good.id)


def test_a_skill_two_sources_list_under_one_key_has_one_state_and_one_entry(world):
    """02 may list `tdd` as a User and a Built-in skill with one key: one
    `skillOverrides` entry covers both, and a protected key stays protected."""
    acct = _account(world)

    cs.set_skill(acct, "tidy", "off")
    assert cs.set_skill(acct, "tidy", "off") is None
    with pytest.raises(cs.Refused, match="required"):
        cs.set_skill(acct, "tdd", "off")

    assert json.loads(_settings(world).read_text(encoding="utf-8")) == {"skillOverrides": {"tidy": "off"}}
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


@pytest.mark.parametrize("call", [
    lambda a: cs.set_skill(a, "docs", "on"),
    lambda a: cs.set_server(a, "claude-artifacts", "on"),
])
def test_undoing_a_turn_on_is_refused_once_the_item_is_required(world, call):
    """An item that became required after it was turned back on (a scope
    gained the skill, the manifest renamed its server) stays on."""
    from dataclasses import replace

    acct = _account(world)
    cs.set_skill(acct, "docs", "off")
    cs.set_server(acct, "claude-artifacts", "off")
    on = call(acct)
    required = replace(acct, protected=replace(
        acct.protected, servers=acct.protected.servers | {"claude-artifacts"}, skills=acct.protected.skills | {"docs"}))
    before = _snapshot(world)

    with pytest.raises(cs.Refused, match="required"):
        cs.undo(required, on.id)

    assert _snapshot(world) == before


@pytest.mark.parametrize("call", [
    lambda a: cs.set_server(a, "claude-artifacts", "when used"),
    lambda a: cs.set_skill(a, "docs", "loud"),
])
def test_a_state_that_doesnt_exist_is_refused_with_one_line(world, call):
    acct = _account(world)

    with pytest.raises(cs.Refused) as refused:
        call(acct)

    assert "\n" not in refused.value.reason and not _settings(world).exists()


def test_state_lists_what_the_setup_requires_apart_from_what_it_sets(world):
    """`eru` is required: Erudition needs it. `fragment_server` is off
    because the vault's fragment says so, which is a choice of the setup."""
    protected = cs.state(_account(world))["protected"]

    assert {"eru", "t3-code"} <= set(protected["servers"]) and "fragment_server" not in protected["servers"]
    assert "tdd" in protected["skills"] and "fragment-skill" not in protected["skills"]
    assert protected["set_off"] == {"servers": ["fragment_server"], "skills": ["fragment-skill"]}


def test_a_scope_fragment_in_the_default_folder_is_protected_without_a_personal_fragment(world):
    """With no `settings_fragment`, bootstrap reads the scope fragment from
    `System/Global-Claude-Setup`; protection reads the same file."""
    manifest = world["vault"] / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text().replace('settings_fragment = "System/Claude/settings.fragment.json"\n', ""))
    default = world["vault"] / "System" / "Global-Claude-Setup"
    default.mkdir()
    (default / "settings.scope.json").write_text(json.dumps({"skillOverrides": {"default-skill": "off"}}))

    with pytest.raises(cs.Refused, match="bootstrap"):
        cs.set_skill(_account(world), "default-skill", "on")


def test_a_setup_that_cant_be_read_is_refused_without_paths(world):
    (world["vault"] / DEFAULT_MANIFEST_PATH).write_text("not [toml")

    with pytest.raises(cs.Refused) as refused:
        cs.account(world["vault"], "tundra")

    assert refused.value.reason == "can't read this account's setup"


# --- the records as they grow (v17/03 P3) ---------------------------------------------------


def _days_ago(days: float) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def test_a_threads_story_opens_only_that_threads_records(world, monkeypatch):
    """500 changes from 12 threads; one thread's story reads its own."""
    acct = _account(world)
    made: dict[str, set[str]] = {}
    for i in range(500):
        thread = f"thread-{i % 12}"
        change = cs.set_skill(acct, f"skill-{i}", "off", thread=thread)
        made.setdefault(thread, set()).add(change.id)
    opened: list[Path] = []
    for module in (io, builtins):
        real = module.open

        def spy(file, *args, _real=real, **kwargs):
            if isinstance(file, str | os.PathLike) and Path(file).parent == acct.changes:
                opened.append(Path(file))
            return _real(file, *args, **kwargs)

        monkeypatch.setattr(module, "open", spy)
    bound = threadpage.Bound("thread-5", "claude", "tundra", world["work"], world["work"] / "x.jsonl", "")

    events = threadpage.setting_events(world["vault"], bound)

    assert {path.stem for path in opened} == made["thread-5"] and len(opened) == len(made["thread-5"])
    assert sorted(event["item"] for event in events) == sorted(f"skill-{i}" for i in range(5, 500, 12))


def test_an_undone_change_older_than_30_days_is_dropped_at_the_next_write(world, monkeypatch):
    acct = _account(world)
    kept = {}
    for days in (31, 29):
        monkeypatch.setattr(cs, "_now", lambda days=days: _days_ago(days))
        kept[days] = cs.set_skill(acct, f"skill-{days}", "off", thread="thread-1")
        cs.undo(acct, kept[days].id)
    monkeypatch.setattr(cs, "_now", lambda: _days_ago(31))
    still = cs.set_skill(acct, "skill-still", "off", thread="thread-1")
    monkeypatch.undo()
    assert {p.stem for p in acct.changes.glob("*.json")} == {kept[31].id, kept[29].id, still.id}

    cs.set_skill(acct, "skill-new", "off", thread="thread-1")

    assert {p.stem for p in acct.changes.glob("*.json")} >= {kept[29].id, still.id}
    assert kept[31].id not in {p.stem for p in acct.changes.glob("*.json")}


def test_a_record_named_before_v17_is_in_its_threads_story_before_and_after_the_next_write(world):
    """0.17 named a record `<time>-<random>`; the story shows it until the
    next write renames it, the page may still hold that name, and undo
    takes it."""
    acct = _account(world)
    change = cs.set_skill(acct, "tidy", "off", thread="thread-1")
    old_id = change.id.split("-", 1)[1]
    (acct.changes / f"{change.id}.json").rename(acct.changes / f"{old_id}.json")
    bound = threadpage.Bound("thread-1", "claude", "tundra", world["work"], world["work"] / "x.jsonl", "")
    other = threadpage.Bound("thread-2", "claude", "tundra", world["work"], world["work"] / "x.jsonl", "")
    assert [event["item"] for event in threadpage.setting_events(world["vault"], bound)] == ["tidy"]
    assert threadpage.setting_events(world["vault"], other) == []

    cs.set_skill(acct, "docs", "off", thread="thread-2")

    assert [event["item"] for event in threadpage.setting_events(world["vault"], bound)] == ["tidy"]
    cs.undo(acct, old_id)
    assert [event["state"] for event in threadpage.setting_events(world["vault"], bound)] == ["off", "on"]


def test_a_record_name_that_holds_no_real_time_is_left_alone(world):
    acct = _account(world)
    change = cs.set_skill(acct, "tidy", "off", thread="thread-1")
    odd = acct.changes / f"{cs.thread_key('thread-1')}-20261399T250000000000Z-0000beef.json"
    odd.write_bytes((acct.changes / f"{change.id}.json").read_bytes())

    cs.set_skill(acct, "docs", "off", thread="thread-1")

    assert odd.exists()


def test_an_old_record_that_cant_be_read_keeps_its_name(world, monkeypatch):
    """A read that fails (Windows, while another writer renames the file)
    must not rename the record under the no-thread key: it would leave its
    thread's story for good."""
    acct = _account(world)
    change = cs.set_skill(acct, "tidy", "off", thread="thread-1")
    old = acct.changes / f"{change.id.split('-', 1)[1]}.json"
    (acct.changes / f"{change.id}.json").rename(old)
    reads = cs.dailynote.read_json
    monkeypatch.setattr(cs.dailynote, "read_json", lambda path: {} if path == old else reads(path))

    cs.set_skill(acct, "docs", "off", thread="thread-2")

    assert old.exists()


# --- records another change took over from (v21/05) ------------------------------------------


def _at(monkeypatch, days: float, *change):
    """`change` made `days` ago."""
    make, *args = change
    with monkeypatch.context() as then:
        then.setattr(cs, "_now", lambda: _days_ago(days))
        return make(*args)


def _kept(acct):
    return {path.stem for path in acct.changes.glob("*.json")}


def test_a_record_older_than_90_days_goes_once_a_newer_one_took_over(world, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    acct = _account(world)

    def off(kind, item, days):
        return _at(monkeypatch, days, cs.set_server if kind == "server" else cs.set_skill, acct, item, "off")

    def on(item, days):
        return _at(monkeypatch, days, cs.set_server, acct, item, "on")

    replaced = [off("server", "both", 100), on("both", 95)]
    last = off("server", "both", 92)
    recent = [off("server", "young", 89), on("young", 88)]
    alone = off("server", "alone", 200)
    other_kind = off("skill", "alone", 100)
    taken_back = [off("server", "taken", 100), on("taken", 99)]
    _at(monkeypatch, 1, cs.undo, acct, taken_back[1].id)
    unsure = off("server", "unsure", 100)
    crashed = on("unsure", 99)
    path = acct.changes / f"{crashed.id}.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "pending": True}), encoding="utf-8")
    before = cs.state(acct)

    new = cs.set_skill(acct, "next", "off")

    assert {change.id for change in replaced} & _kept(acct) == set()
    assert _kept(acct) == {c.id for c in (last, *recent, alone, other_kind, *taken_back, unsure, crashed, new)}
    after = cs.state(acct)
    assert after["skills"].pop("next") == "off" and after["changed"].pop(0)["item"] == "next"
    assert after == before


def test_undo_after_the_older_record_went_leaves_the_server_ours(world, monkeypatch):
    """Off long ago, on now, and Undo: the page still says it is off, still
    lists it as changed here, and can still turn it on. The thread's story
    tells the change and its undo, and nothing more."""
    acct = _account(world)
    first = _at(monkeypatch, 120, cs.set_server, acct, "weather", "off")
    back = cs.set_server(acct, "weather", "on", "thread-1")
    assert _kept(acct) == {back.id}, first

    cs.undo(acct, back.id)

    said = cs.state(acct)
    assert said["servers"] == {"weather": "off"}
    assert [(one["item"], one["before"], one["after"]) for one in said["changed"]] == [("weather", "on", "off")]
    bound = threadpage.Bound("thread-1", "claude", "tundra", world["work"], world["work"] / "x.jsonl", "")
    assert [event["state"] for event in threadpage.setting_events(world["vault"], bound)] == ["on", "off"]
    assert cs.set_server(acct, "weather", "on") is not None
    assert cs.state(acct)["servers"] == {"weather": "on"}


def _by_hand(world, skill: str, to: str) -> None:
    """The person edits `skillOverrides` themselves."""
    path = _settings(world)
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.write_text(json.dumps({**settings, "skillOverrides": {**settings.get("skillOverrides", {}), skill: to}}), encoding="utf-8")


def _listed(acct) -> list[tuple[str, str, str]]:
    return sorted((c["item"], c["before"], c["after"]) for c in cs.state(acct)["changed"])


def _from_before_v21(acct) -> None:
    """Every record as the versions before v21 wrote it."""
    for path in acct.changes.glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        record.pop("under", None)
        path.write_text(json.dumps(record), encoding="utf-8")


@pytest.mark.parametrize("earlier", [False, True])
def test_undo_never_claims_a_setting_made_by_hand(world, monkeypatch, earlier):
    acct = _account(world)
    if earlier:
        _at(monkeypatch, 120, cs.set_skill, acct, "mine", "off")
    _by_hand(world, "mine", "name-only")
    cs.undo(acct, cs.set_skill(acct, "mine", "off").id)
    assert cs.state(acct)["skills"] == {"mine": "name-only"} and _listed(acct) == []


@pytest.mark.parametrize("old_records", [False, True])
def test_undo_goes_back_through_what_was_set_here_to_what_was_by_hand(world, monkeypatch, old_records):
    """Though the records of the two older changes went after 90 days."""
    acct = _account(world)
    _by_hand(world, "mine", "user-invocable-only")
    _at(monkeypatch, 120, cs.set_skill, acct, "mine", "off")
    if old_records:
        _from_before_v21(acct)
    _at(monkeypatch, 110, cs.set_skill, acct, "mine", "name-only")
    last = cs.set_skill(acct, "mine", "on")
    assert _kept(acct) == {last.id}

    cs.undo(acct, last.id)

    assert _listed(acct) == [("mine", "off", "name-only")]
    cs.undo(acct, cs.state(acct)["changed"][0]["id"])
    assert _listed(acct) == [("mine", "user-invocable-only", "off")]
    cs.undo(acct, cs.state(acct)["changed"][0]["id"])
    assert cs.state(acct)["skills"] == {"mine": "user-invocable-only"} and _listed(acct) == []


def test_a_record_that_one_from_before_v21_stands_on_is_kept(world, monkeypatch):
    acct = _account(world)
    first = _at(monkeypatch, 120, cs.set_server, acct, "weather", "off")
    monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 10_000)
    back = cs.set_server(acct, "weather", "on")
    _from_before_v21(acct)
    monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 90)
    cs.set_skill(acct, "other", "off")
    assert {first.id, back.id} <= _kept(acct)
    cs.undo(acct, back.id)
    assert ("weather", "on", "off") in _listed(acct)


def test_a_writer_that_prunes_beside_an_undo_leaves_no_item_off_without_a_record(world, monkeypatch):
    """Another process drops the older record after Undo looked at it and before Undo writes."""
    acct = _account(world)
    _at(monkeypatch, 120, cs.set_server, acct, "weather", "off")
    monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 10_000)
    back = cs.set_server(acct, "weather", "on")
    monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 90)
    write = cs._write

    def after_another(*args):
        monkeypatch.setattr(cs, "_write", write)
        cs.set_skill(acct, "other", "off")
        return write(*args)

    monkeypatch.setattr(cs, "_write", after_another)
    cs.undo(acct, back.id)

    assert ("weather", "on", "off") in _listed(acct)
    assert cs.set_server(acct, "weather", "on") is not None


def test_an_undo_beside_a_writer_that_prunes_leaves_no_item_off_without_a_record(world, monkeypatch):
    """Undo runs after the pruning writer read the records and before it drops the older one."""
    acct = _account(world)
    _at(monkeypatch, 120, cs.set_server, acct, "weather", "off")
    monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 10_000)
    back = cs.set_server(acct, "weather", "on")
    monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 90)
    read = cs._all_records

    def then_undone(*args):
        found = read(*args)
        monkeypatch.setattr(cs, "_all_records", read)
        cs.undo(acct, back.id)
        return found

    monkeypatch.setattr(cs, "_all_records", then_undone)
    cs.set_skill(acct, "other", "off")

    assert ("weather", "on", "off") in _listed(acct)
    assert cs.set_server(acct, "weather", "on") is not None


def _history(world, monkeypatch, seed: int, keep_days: int) -> list:
    """What the page shows after each step of one made-up year of changes,
    undos of anything it lists and edits by hand, with superseded records
    kept `keep_days`; for some seeds the first half is from before v21,
    which dropped none. No edit by hand gives a skill what a change here gave it before: an old
    record still there counts that as its own. As `context.js` reads it, an
    item without an entry is on."""
    rng = random.Random(seed)
    shutil.rmtree(world["vault"] / cs.CHANGES, ignore_errors=True)
    _settings(world).unlink(missing_ok=True)
    acct, last, shown, given = _account(world), None, [], {"x": set(), "y": set()}
    for days in sorted((rng.uniform(0, 365) for _ in range(18)), reverse=True):
        monkeypatch.setattr(cs, "_now", lambda days=days: _days_ago(days))
        before_v21 = seed % 3 == 0 and days > 180
        monkeypatch.setattr(cs, "SUPERSEDED_KEPT_DAYS", 10_000 if before_v21 else keep_days)
        roll, server, skill = rng.random(), rng.choice("ab"), rng.choice("xy")
        to, how = rng.choice(cs.SERVER_STATES), rng.choice(cs.SKILL_STATES)
        listed = sorted((c for c in cs.state(acct)["changed"] if c["after"] != "on"), key=lambda c: (c["kind"], c["item"]))
        try:
            if last and roll < 0.2:
                last = cs.undo(acct, last.id)
            elif listed and roll < 0.4:
                cs.undo(acct, listed[int(roll * 1000) % len(listed)]["id"])
            elif roll < 0.5:
                _by_hand(world, skill, rng.choice(sorted({"off", "name-only", "user-invocable-only"} - given[skill])))
            elif roll < 0.7:
                last = cs.set_server(acct, server, to)
            else:
                last = cs.set_skill(acct, skill, how)
                given[skill].add(how)
        except cs.Refused as exc:
            shown.append(exc.reason)
        if before_v21:
            _from_before_v21(acct)
        said = cs.state(acct)
        listed = sorted((c["kind"], c["item"], c["after"]) for c in said["changed"])
        shown.append([{one for one in of if one[-1] != "on"} for of in (said["servers"].items(), said["skills"].items(), listed)])
    return shown


@pytest.mark.parametrize("seed", range(40))
def test_dropping_superseded_records_never_changes_what_the_page_shows(world, monkeypatch, seed):
    assert _history(world, monkeypatch, seed, 90) == _history(world, monkeypatch, seed, 10_000)


def test_settings_with_a_byte_order_mark_are_changed_and_written_without(world):
    """The mark that PowerShell 5 puts there; what is written is what Claude Code writes itself."""
    _settings(world).write_text("\ufeff" + OTHER_KEYS, encoding="utf-8")
    cs.set_server(_account(world), "claude_ai_Meetings", "off")
    after = _settings(world).read_text(encoding="utf-8")
    assert json.loads(after)["permissions"]["deny"] == ["Read(//x/**)", "mcp__claude_ai_Meetings"]
    assert cs.state(_account(world))["servers"]["claude_ai_Meetings"] == "off"
