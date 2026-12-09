"""`denyrules` (v6 ticket 06): a work account's Read/Edit deny rules for the
vault and every repo it may not open, rewritten from the approved lock
without touching the user's own rules."""

from __future__ import annotations

import json

import pytest
from repo_world import HOST, build, clone, with_grant

from erudition import denyrules, doctor, hooks
from erudition.access import load_lock
from erudition.bootstrap import vault_rule
from erudition.manifest import load_manifest


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


def _rules(path) -> list[str]:
    return [f"Read({vault_rule(path)}/**)", f"Edit({vault_rule(path)}/**)"]


def _deny(world) -> list[str]:
    return json.loads(world.settings.read_text(encoding="utf-8"))["permissions"]["deny"]


def _refresh(world) -> list[denyrules.Change]:
    return denyrules.refresh(world.vault, HOST)


def test_rules_cover_the_vault_and_the_personal_repos_only(world):
    lock = load_lock(world.vault)
    rules = denyrules.deny_rules(lock, "tuncarp", world.vault, HOST)
    assert rules == _rules(world.vault) + _rules(world.code / "JAT") + _rules(world.code / "Kioku")


def test_a_shared_read_grant_drops_the_repo(world):
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    rules = denyrules.deny_rules(load_lock(world.vault), "tuncarp", world.vault, HOST)
    assert _rules(world.code / "Kioku")[0] not in rules and _rules(world.code / "JAT")[0] in rules


def test_a_zone_without_read_keeps_the_repo_denied(world):
    world.write_manifest(with_grant("shared/reference", '"read"', extra=(
        '\n[zones."shared/reference"]\nnotes = ["Memory"]\n'
        '\n[zones."shared/kioku"]\nnotes = ["01-Projects/Kioku"]\nrepos = ["Kioku"]\n')))
    world.approve()
    assert _rules(world.code / "Kioku")[0] in denyrules.deny_rules(load_lock(world.vault), "tuncarp", world.vault, HOST)


def test_regenerate_writes_the_rules_and_its_record(world):
    changes = _refresh(world)
    assert {c.rule for c in changes if c.added} == set(_rules(world.vault) + _rules(world.code / "JAT")
                                                         + _rules(world.code / "Kioku"))
    assert _deny(world) == _rules(world.vault) + _rules(world.code / "JAT") + _rules(world.code / "Kioku")
    record = json.loads(denyrules.record_path(world.vault, "tuncarp").read_text(encoding="utf-8"))
    assert record["settings"] == str(world.settings) and len(record["owned"]) == 6
    assert denyrules.record_path(world.vault, "tuncarp").parent == world.vault / ".erudition"


def test_user_rules_and_a_pre_existing_identical_rule_survive(world):
    jat = _rules(world.code / "JAT")[0]
    world.settings.write_text(json.dumps({"theme": "dark", "permissions": {"deny": ["Bash(rm -rf:*)", jat]}}),
                              encoding="utf-8")
    _refresh(world)
    assert _deny(world)[:2] == ["Bash(rm -rf:*)", jat]
    world.write_manifest(with_grant("shared/jat", '"read"', extra='\n[zones."shared/jat"]\nnotes = ["Memory"]\nrepos = ["JAT"]\n'))
    world.approve()
    _refresh(world)
    deny = _deny(world)
    assert "Bash(rm -rf:*)" in deny and jat in deny
    assert _rules(world.code / "JAT")[1] not in deny
    assert json.loads(world.settings.read_text(encoding="utf-8"))["theme"] == "dark"


def test_own_stale_rules_are_removed(world):
    _refresh(world)
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    changes = _refresh(world)
    assert {c.rule for c in changes if not c.added} == set(_rules(world.code / "Kioku"))
    assert not set(_rules(world.code / "Kioku")) & set(_deny(world))


def test_a_matching_fingerprint_changes_nothing(world):
    _refresh(world)
    before = world.settings.stat().st_mtime_ns, world.settings.read_bytes()
    assert _refresh(world) == []
    assert (world.settings.stat().st_mtime_ns, world.settings.read_bytes()) == before


def test_a_new_clone_changes_the_fingerprint_and_adds_its_rules(world):
    _refresh(world)
    clone(world.code, "Diary", "https://github.com/Ralf090102/diary.git")
    changes = _refresh(world)
    assert {c.rule for c in changes} == set(_rules(world.code / "Diary"))


def test_a_deleted_rule_comes_back_even_with_the_same_fingerprint(world):
    _refresh(world)
    world.settings.write_text(json.dumps({"permissions": {"deny": []}}), encoding="utf-8")
    assert len(_refresh(world)) == 6


def test_a_missing_config_folder_is_skipped(world):
    world.settings.parent.rmdir()
    assert _refresh(world) == [] and not world.settings.exists()


def test_session_start_regenerates_from_a_newer_lock(world, capsys):
    _refresh(world)
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    hooks.run_hook_cli(["hook", "session-start"], stdin_text=json.dumps({"cwd": str(world.home)}))
    assert _rules(world.code / "Kioku")[0] not in _deny(world)


def test_a_widened_live_manifest_changes_nothing_until_approved(world, capsys):
    _refresh(world)
    before = world.settings.read_bytes()
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    for hook in ("session-start", "stop"):
        hooks.run_hook_cli(["hook", hook], stdin_text=json.dumps({"cwd": str(world.home)}))
    assert world.settings.read_bytes() == before


def test_doctor_scope_compares_with_regenerate(world, capsys):
    _refresh(world)
    report = doctor.Report(world.home, True)
    settings = json.loads(world.settings.read_text(encoding="utf-8"))
    doctor.check_scope_deny(report, settings, world.vault, "tuncarp", "fix")
    assert not report.failed
    settings["permissions"]["deny"] = settings["permissions"]["deny"][:-1]
    doctor.check_scope_deny(report, settings, world.vault, "tuncarp", "fix")
    assert report.failed and "Edit(" in capsys.readouterr().out


def test_approve_regenerates_the_settings(world, monkeypatch):
    from erudition import access_cli

    world.write_manifest(with_grant("shared/kioku", '"read"'))
    access_cli.approve(world.vault, yes=True)
    assert _rules(world.code / "Kioku")[0] not in _deny(world) and _rules(world.code / "JAT")[0] in _deny(world)
    assert load_manifest(world.vault).access == load_lock(world.vault)


def test_a_missing_unowned_wanted_rule_is_put_back(world):
    vault_read = _rules(world.vault)[0]
    world.settings.write_text(json.dumps({"permissions": {"deny": [vault_read]}}), encoding="utf-8")
    _refresh(world)
    world.settings.write_text(json.dumps({"permissions": {"deny": [r for r in _deny(world) if r != vault_read]}}),
                              encoding="utf-8")
    _refresh(world)
    assert vault_read in _deny(world)


def test_a_new_automation_mapping_to_a_personal_note_is_picked_up(world):
    _refresh(world)
    (world.vault / "01-Projects/Side").mkdir(parents=True)
    (world.vault / "01-Projects/Side/Side.md").write_text("---\ntype: project\n---\n\n# Side\n", encoding="utf-8")
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8")
                              + '\n[automation.projects]\nThirdParty = "Side"\n', encoding="utf-8")
    changes = _refresh(world)
    assert {c.rule for c in changes} == set(_rules(world.code / "ThirdParty"))


def test_one_unreadable_settings_file_does_not_stop_the_others(world, capsys):
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + (
        '\n[accounts.acme]\nconfig_dir = "~/.claude-acme/.claude"\n'
        'grants = [{ zone = "professional/acme", allow = ["read"] }]\n'
        '\n[zones."professional/acme"]\nnotes = ["01-Projects/Acme"]\n'), encoding="utf-8")
    world.approve()
    acme = world.home / ".claude-acme" / ".claude"
    acme.mkdir(parents=True)
    (acme / "settings.json").write_text("{ not json", encoding="utf-8")
    world.settings.write_text("{}", encoding="utf-8")
    changes = _refresh(world)
    assert {c.account for c in changes} == {"tuncarp"}
    assert "acme" in capsys.readouterr().err


def test_approve_reports_an_unreadable_settings_file_without_a_traceback(world, capsys):
    from erudition import access_cli

    world.settings.write_text("{ not json", encoding="utf-8")
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    out = access_cli.approve(world.vault, yes=True)
    assert "Approved" in out


def test_the_vault_as_a_repo_under_projects_root_is_not_listed_twice(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    rules = denyrules.deny_rules(load_lock(world.vault), "tuncarp", world.code / "JAT", HOST)
    assert len(rules) == len(set(rules))
