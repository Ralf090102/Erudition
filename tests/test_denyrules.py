"""`denyrules` (v6 ticket 06): a work account's Read/Edit deny rules for the
vault and every repo it may not open, rewritten from the approved lock
without touching the user's own rules."""

from __future__ import annotations

import json

import pytest
from repo_world import HOST, build, clone, with_grant

from erudition import access, denyrules, doctor, hooks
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
    (world.home / ".claude").mkdir()
    changes = _refresh(world)
    assert not denyrules.record_path(world.vault, "personal").exists()
    assert not (world.home / ".claude" / "settings.json").exists()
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
    world.write_manifest(with_grant("shared/jat", '"read", "write"',
                                    extra='\n[zones."shared/jat"]\nnotes = ["Memory"]\nrepos = ["JAT"]\n'))
    world.approve()
    _refresh(world)
    deny = _deny(world)
    assert "Bash(rm -rf:*)" in deny and jat in deny
    assert _rules(world.code / "JAT")[1] not in deny
    assert json.loads(world.settings.read_text(encoding="utf-8"))["theme"] == "dark"


def test_own_stale_rules_are_removed(world):
    _refresh(world)
    world.write_manifest(with_grant("shared/kioku", '"read", "write"'))
    world.approve()
    changes = _refresh(world)
    assert {c.rule for c in changes if not c.added} == set(_rules(world.code / "Kioku"))
    assert not set(_rules(world.code / "Kioku")) & set(_deny(world))


def test_a_matching_fingerprint_changes_nothing(world):
    _refresh(world)
    before = world.settings.stat().st_mtime_ns, world.settings.read_bytes()
    record = denyrules.record_path(world.vault, "tuncarp")
    record_before = record.stat().st_mtime_ns
    assert _refresh(world) == []
    assert (world.settings.stat().st_mtime_ns, world.settings.read_bytes()) == before
    assert record.stat().st_mtime_ns == record_before


def test_a_new_clone_changes_the_fingerprint_and_adds_its_rules(world):
    _refresh(world)
    clone(world.code, "Diary", "https://github.com/Ralf090102/diary.git")
    changes = _refresh(world)
    assert {c.rule for c in changes} == set(_rules(world.code / "Diary"))


def test_a_moved_vault_gets_its_rules(world, tmp_path):
    """The record moves with the vault, so the fingerprint must name the vault's path."""
    import shutil

    _refresh(world)
    moved = shutil.copytree(world.vault, tmp_path / "moved-vault")
    changes = denyrules.refresh(moved, HOST)
    assert {(c.rule, c.added) for c in changes} == {(r, True) for r in _rules(moved)} | {
        (r, False) for r in _rules(world.vault)}
    assert _deny(world)[-2:] == _rules(moved)


@pytest.mark.parametrize("broken", ["manifest", "interface", "host"])
def test_rules_come_from_the_lock_when_the_live_hints_or_the_root_are_missing(world, broken):
    """A broken live manifest or note interface, or a host the lock gives no
    projects_root, still denies what the lock says."""
    host = "otherbox" if broken == "host" else HOST
    if broken != "host":
        path = world.manifest if broken == "manifest" else world.vault / "System" / "note-interface.toml"
        path.write_text("[not toml", encoding="utf-8")
    denyrules.refresh(world.vault, host)
    repos = [] if broken == "host" else _rules(world.code / "JAT") + _rules(world.code / "Kioku")
    assert _deny(world) == _rules(world.vault) + repos


def test_a_folder_without_git_has_no_origin_even_inside_a_repo(world):
    (world.code / "JAT" / "docs").mkdir()
    assert denyrules.origin_of(world.code / "JAT" / "docs") is None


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
    err = capsys.readouterr().err.splitlines()
    assert f"deny rule removed for tuncarp: {_rules(world.code / 'Kioku')[0]}" in err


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


@pytest.mark.parametrize("unreadable", ["{ not json", "[]"])
def test_one_unreadable_settings_file_does_not_stop_the_others(world, capsys, unreadable):
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + (
        '\n[accounts.acme]\nconfig_dir = "~/.claude-acme/.claude"\n'
        'grants = [{ zone = "professional/acme", allow = ["read"] }]\n'
        '\n[zones."professional/acme"]\nnotes = ["01-Projects/Acme"]\n'), encoding="utf-8")
    world.approve()
    acme = world.home / ".claude-acme" / ".claude"
    acme.mkdir(parents=True)
    (acme / "settings.json").write_text(unreadable, encoding="utf-8")
    world.settings.write_text("{}", encoding="utf-8")
    changes = _refresh(world)
    assert {c.account for c in changes} == {"tuncarp"}
    assert "acme" in capsys.readouterr().err
    hooks._refresh_deny_rules(world.vault, "acme")
    assert capsys.readouterr().err.splitlines() == [f"deny rules for acme not updated: {access.CONFIG_ERROR}"]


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


def test_a_read_only_grant_keeps_edit_denied(world):
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    read, edit = _rules(world.code / "Kioku")
    rules = denyrules.deny_rules(load_lock(world.vault), "tuncarp", world.vault, HOST)
    assert edit in rules and read not in rules


def test_a_read_write_grant_denies_nothing(world):
    world.write_manifest(with_grant("shared/kioku", '"read", "write"'))
    world.approve()
    rules = denyrules.deny_rules(load_lock(world.vault), "tuncarp", world.vault, HOST)
    assert not set(_rules(world.code / "Kioku")) & set(rules)


def test_a_read_only_grant_moving_to_write_drops_the_edit_rule(world):
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    _refresh(world)
    assert _rules(world.code / "Kioku")[1] in _deny(world)
    world.write_manifest(with_grant("shared/kioku", '"read", "write"'))
    world.approve()
    changes = _refresh(world)
    assert [(c.rule, c.added) for c in changes] == [(_rules(world.code / "Kioku")[1], False)]


def test_an_upgraded_install_gains_the_edit_rule_with_an_unchanged_lock(world):
    """A 0.7.1 record: same lock, same repos, but written before read-only
    repos kept their Edit rule. The next refresh must add it once."""
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    _refresh(world)
    edit = _rules(world.code / "Kioku")[1]
    record_file = denyrules.record_path(world.vault, "tuncarp")
    record = json.loads(record_file.read_text(encoding="utf-8"))
    repos = denyrules.survey(load_lock(world.vault).projects_root(HOST))
    old_stamp = _fingerprint_0_7_1(denyrules.lock_sha(load_lock(world.vault)), repos, world.vault)
    record.update(fingerprint=old_stamp, owned=[r for r in record["owned"] if r != edit],
                  wanted=[r for r in record["wanted"] if r != edit])
    record_file.write_text(json.dumps(record), encoding="utf-8")
    settings = json.loads(world.settings.read_text(encoding="utf-8"))
    settings["permissions"]["deny"] = [r for r in settings["permissions"]["deny"] if r != edit]
    world.settings.write_text(json.dumps(settings), encoding="utf-8")

    assert [(c.rule, c.added) for c in _refresh(world)] == [(edit, True)]
    assert _refresh(world) == []


def _fingerprint_0_7_1(lock_sha, repos, vault):
    import hashlib

    from erudition import access

    pairs = []
    for folder, url in repos:
        remote = access.normalise_remote(url)
        origin = f"{remote.host}/{remote.owner}/{remote.repo}" if remote else (url or "")
        pairs.append((denyrules.same_path_key(folder.name), origin))
    hints, notes = denyrules.live_hints(vault)
    body = [lock_sha, sorted(pairs), sorted((denyrules.same_path_key(k), v) for k, v in hints.items()), notes]
    return hashlib.sha256(json.dumps(body).encode("utf-8")).hexdigest()
