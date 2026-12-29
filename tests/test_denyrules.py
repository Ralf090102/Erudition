"""`denyrules` (v6 ticket 06): a work account's Read/Edit deny rules for the
vault and every repo it may not open, rewritten from the approved lock
without touching the user's own rules."""

from __future__ import annotations

import errno
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import ui_world
from lifelines import Lifelines
from repo_world import HOST, MANIFEST, REPOS, build, clone, git, with_grant
from test_access_runs import clock, really_held, refused

from erudition import access, dailynote, denyrules, doctor, hook_account, hooks, vault
from erudition.access import load_lock
from erudition.bootstrap import vault_rule
from erudition.manifest import load_manifest


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


def _rules(path) -> list[str]:
    return [f"Read({vault_rule(path)}/**)", f"Edit({vault_rule(path)}/**)"]


def _both(folder, *entries: str) -> list[str]:
    return [f"{tool}({vault_rule(folder)}/{entry})" for entry in entries for tool in ("Read", "Edit")]


CONVERSATIONS = ["projects/**", "history.jsonl", "file-history/**", "plans/**", "tasks/**", "todos/**",
                 "paste-cache/**", "image-cache/**", "debug/**"]
T3 = ["userdata/*.sqlite*", "userdata/logs/**", "userdata/db-backup/**", "userdata/browser-artifacts/**"]


def _outside(world, *folders: str) -> list[str]:
    """The rules outside the vault and the repos: the conversations in each
    config folder named, then T3 Code's records."""
    return [r for f in folders or (".claude",) for r in _both(world.home / f, *CONVERSATIONS)] + _both(
        world.home / ".t3", *T3)


def _deny(world) -> list[str]:
    return json.loads(world.settings.read_text(encoding="utf-8"))["permissions"]["deny"]


def _refresh(world) -> list[denyrules.Change]:
    return denyrules.refresh(world.vault, HOST)


def test_rules_cover_the_vault_and_the_personal_repos_only(world):
    lock = load_lock(world.vault)
    rules = denyrules.deny_rules(lock, "tundra", world.vault, HOST)
    assert rules == _rules(world.vault) + _rules(world.code / "JAT") + _rules(world.code / "Kestrel") + _outside(world)


def test_a_shared_read_grant_drops_the_repo(world):
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert _rules(world.code / "Kestrel")[0] not in rules and _rules(world.code / "JAT")[0] in rules


def test_a_zone_without_read_keeps_the_repo_denied(world):
    world.write_manifest(with_grant("shared/reference", '"read"', extra=(
        '\n[zones."shared/reference"]\nnotes = ["Memory"]\n'
        '\n[zones."shared/kestrel"]\nnotes = ["01-Projects/Kestrel"]\nrepos = ["Kestrel"]\n')))
    world.approve()
    assert _rules(world.code / "Kestrel")[0] in denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)


def test_regenerate_writes_the_rules_and_its_record(world):
    (world.home / ".claude").mkdir()
    changes = _refresh(world)
    assert not denyrules.record_path(world.vault, "personal").exists()
    assert not (world.home / ".claude" / "settings.json").exists()
    assert {c.rule for c in changes if c.added} == set(_rules(world.vault) + _rules(world.code / "JAT")
                                                         + _rules(world.code / "Kestrel") + _outside(world))
    assert _deny(world) == _rules(world.vault) + _rules(world.code / "JAT") + _rules(
        world.code / "Kestrel") + _outside(world)
    record = json.loads(denyrules.record_path(world.vault, "tundra").read_text(encoding="utf-8"))
    assert record["settings"] == str(world.settings) and len(record["owned"]) == 32
    assert denyrules.record_path(world.vault, "tundra").parent == world.vault / ".erudition"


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
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()
    changes = _refresh(world)
    assert {c.rule for c in changes if not c.added} == set(_rules(world.code / "Kestrel"))
    assert not set(_rules(world.code / "Kestrel")) & set(_deny(world))


def test_a_matching_fingerprint_changes_nothing(world):
    _refresh(world)
    before = world.settings.stat().st_mtime_ns, world.settings.read_bytes()
    record = denyrules.record_path(world.vault, "tundra")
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
    repos = [] if broken == "host" else _rules(world.code / "JAT") + _rules(world.code / "Kestrel")
    assert _deny(world) == _rules(world.vault) + repos + _outside(world)


def test_a_folder_without_git_has_no_origin_even_inside_a_repo(world):
    (world.code / "JAT" / "docs").mkdir()
    assert denyrules.origin_of(world.code / "JAT" / "docs") is None


SIGNS = ["Pay[slips]", "a[b", "[!a]", "[]"] + ([] if os.name == "nt" else [
    "*", "**", "a*b", "[a-z]*", "?", "a?b", "a\\b", "\\[a]", "a\\", "x ", " ", "!x", "a{b,c}", "a(b)"])
SIBLINGS = ["Payslip", "Pays", "a", "b", "ab", "axb", "a.b", "x", "zz", "a-b"]


@pytest.mark.parametrize("name", SIGNS)
def test_the_rule_on_a_folder_means_that_folder_whatever_signs_its_name_holds(world, name):
    """Claude Code reads the path in a rule as a gitignore pattern, so git is
    the judge here. Claude Code 2.1.356 itself was asked too, on 2026-12-24:
    it agrees, and with the backslash that git also takes it does not."""
    git(world.code, "init", "-q")
    for rule in denyrules.path_rules(Path("/", name)):
        (world.code / ".gitignore").write_text(rule.partition("(")[2][1:-1] + "\n", encoding="utf-8")
        asked = "".join(f"{folder}/deep/note.md\0" for folder in (name, *SIBLINGS))
        ignored = subprocess.run(["git", "-C", str(world.code), "check-ignore", "--no-index", "-z", "--stdin"],
                                 input=asked, capture_output=True, encoding="utf-8")
        assert ignored.stdout == f"{name}/deep/note.md\0"


@pytest.mark.parametrize("name", ["Pay[slips]"] if os.name == "nt" else ["Pay[slips]", "*", "a?b", "a\\b"])
def test_a_rule_in_the_spelling_of_an_older_release_is_replaced(world, monkeypatch, name):
    repo = clone(world.code, name, None)
    plain = [rule.replace(vault_rule(repo), f"{vault_rule(repo.parent)}/{name}") for rule in _rules(repo)]
    assert plain != _rules(repo)
    with monkeypatch.context() as older:
        older.setattr(denyrules, "RULES_VERSION", 4)
        older.setattr(denyrules, "_AS_ITSELF", {})
        _refresh(world)
    assert set(plain) <= set(_deny(world)) and not set(_rules(repo)) & set(_deny(world))
    assert {(change.rule, change.added) for change in _refresh(world)} == {
        *((rule, False) for rule in plain), *((rule, True) for rule in _rules(repo))}
    assert set(_rules(repo)) <= set(_deny(world)) and not set(plain) & set(_deny(world))


def test_settings_with_a_byte_order_mark_are_read_and_keep_it(world):
    """PowerShell 5 and older editors on Windows put one there."""
    mark = "\ufeff".encode()
    world.settings.write_bytes(mark + b'{"theme": "dark"}')
    _refresh(world)
    data = world.settings.read_bytes()
    assert data.startswith(mark) and not data.removeprefix(mark).startswith(mark)
    saved = json.loads(data.removeprefix(mark))
    assert saved["theme"] == "dark" and set(_rules(world.vault)) <= set(saved["permissions"]["deny"])
    assert _refresh(world) == [] and world.settings.read_bytes() == data


def _saved_meanwhile(world, monkeypatch, texts: list[str]) -> None:
    """Another program saves the settings, one of `texts` each time that
    something of ours is on its way to the disk."""
    flushed = os.fsync

    def saving(file) -> None:
        flushed(file)
        if texts:
            world.settings.write_text(texts.pop(0), encoding="utf-8")

    monkeypatch.setattr(dailynote.os, "fsync", saving)


def _themed(world, theme: str) -> str:
    return json.dumps({**json.loads(world.settings.read_text(encoding="utf-8")), "theme": theme})


@pytest.mark.parametrize("times", [1, 4, 10])
def test_what_another_program_saved_since_the_settings_were_read_is_kept(world, monkeypatch, times):
    _refresh(world)
    repo = clone(world.code, "New", None)
    _saved_meanwhile(world, monkeypatch, [_themed(world, f"dark {n}") for n in range(times)])
    assert [change.rule for change in _refresh(world)] == _rules(repo)
    assert json.loads(world.settings.read_text(encoding="utf-8"))["theme"] == f"dark {times - 1}"
    assert set(_rules(repo)) <= set(_deny(world)) and _refresh(world) == []
    shutil.rmtree(repo)
    assert [(change.rule, change.added) for change in _refresh(world)] == [(rule, False) for rule in _rules(repo)]


def test_a_rule_that_another_programs_older_copy_brings_back_stays_erudition_s(world, monkeypatch):
    """Only some of those that are missing, so it isn't this run's own write."""
    old = clone(world.code, "Old", None)
    _refresh(world)
    older = world.settings.read_text(encoding="utf-8")
    world.settings.write_text(json.dumps({"permissions": {"deny": []}}), encoding="utf-8")
    new = clone(world.code, "New", None)
    _saved_meanwhile(world, monkeypatch, [older])
    assert [change.rule for change in _refresh(world)] == _rules(new)
    for repo in (old, new):
        shutil.rmtree(repo)
    assert {(change.rule, change.added) for change in _refresh(world)} == {(rule, False) for rule in _rules(old) + _rules(new)}


def test_settings_that_are_saved_again_and_again_are_left_as_they_are_and_named(world, monkeypatch, capsys):
    _refresh(world)
    repo = clone(world.code, "New", None)
    with monkeypatch.context() as busy:
        _saved_meanwhile(world, busy, [_themed(world, f"dark {n}") for n in range(100)])
        capsys.readouterr()
        assert _refresh(world) == []
        assert capsys.readouterr().err == (
            f"erudition: deny rules for tundra not updated: {world.settings} was changed by another program meanwhile\n")
        assert "theme" in json.loads(world.settings.read_text(encoding="utf-8")) and not set(_rules(repo)) & set(_deny(world))
    assert [change.rule for change in _refresh(world)] == _rules(repo)
    shutil.rmtree(repo)
    assert [change.rule for change in _refresh(world)] == _rules(repo)


def _home_is(monkeypatch, home: Path) -> None:
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))


@pytest.mark.parametrize("config", ["under the home folder", "named in full"])
@pytest.mark.parametrize("code", ["under the home folder", "named in full"])
def test_a_run_with_another_home_folder_leaves_the_rules_as_they_are(world, monkeypatch, capsys, config, code):
    """A hook in a sandbox or a test: `~` leads it to other repos and other
    config folders, or to none. The next one with the real home goes on."""
    text = MANIFEST if config == "under the home folder" else MANIFEST.replace("~/", f"{world.home.as_posix()}/")
    if code == "under the home folder":
        text = text.replace("{code}", "~/Code")
        shutil.move(world.code, world.home / "Code")
    world.write_manifest(text)
    world.approve()
    _refresh(world)
    before, record = world.settings.read_bytes(), denyrules.record_path(world.vault, "tundra")
    known = record.read_bytes()
    with monkeypatch.context() as sandbox:
        for folder in (other := world.home.parent / "other", other / "Code", other / ".claude"):
            folder.mkdir()
        _home_is(sandbox, other)
        capsys.readouterr()
        assert _refresh(world) == []
        assert f"its rules in {world.settings} are of the home folder {world.home}" in capsys.readouterr().err
    assert (world.settings.read_bytes(), record.read_bytes()) == (before, known)
    assert _refresh(world) == [] and capsys.readouterr().err == ""


def test_a_home_folder_that_was_renamed_takes_the_rules_along(world, monkeypatch, capsys):
    config = _made(world.home.parent / "claude-work")
    world.write_manifest(MANIFEST.replace("~/.claude-work/.claude", config.as_posix()))
    world.approve()
    _refresh(world)
    was, now = world.home, world.home.rename(world.home.parent / "renamed")
    _home_is(monkeypatch, now)
    capsys.readouterr()
    _refresh(world)
    deny = set(json.loads((config / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"])
    assert set(_both(now / ".t3", *T3)) <= deny and not set(_both(was / ".t3", *T3)) & deny and capsys.readouterr().err == ""


def test_a_projects_folder_that_is_gone_for_a_while_loses_no_rule(world):
    """It lies on a disk that isn't there just now."""
    _refresh(world)
    before = _deny(world)
    away = world.code.rename(world.code.parent / "unmounted")
    assert _refresh(world) == [] and _deny(world) == before
    away.rename(world.code)
    assert _refresh(world) == [] and _deny(world) == before
    shutil.rmtree(world.code / "JAT")
    assert {change.rule for change in _refresh(world)} == set(_rules(world.code / "JAT"))


@pytest.mark.parametrize("name", ["testbox-2", "otherbox"])
def test_a_run_under_another_machines_name_loses_no_rule(world, capsys, name):
    """macOS adds "-2" to its name when another machine has it, and a session
    can set `ERUDITION_HOST` to that of a machine the manifest knows."""
    world.write_manifest('[hosts.otherbox]\nprojects_root = "~/On/another"\n\n' + MANIFEST)
    world.approve()
    _refresh(world)
    before = _deny(world)
    capsys.readouterr()
    for _ in range(2):
        assert denyrules.refresh(world.vault, name) == [] and _deny(world) == before
        why = f"{world.home / 'On/another'} isn't there"
        if name == "testbox-2":
            why = "the rules were made as testbox, and testbox-2 has no projects_root"
        assert f"deny rules for tundra not updated: {why}, so no rule was taken away" in capsys.readouterr().err
    assert _refresh(world) == [] and _deny(world) == before and capsys.readouterr().err == ""


def test_a_projects_folder_given_up_on_another_machine_takes_its_rules_along(world, capsys):
    """The lock came by a pull, and nobody approves anything here."""
    _refresh(world)
    world.write_manifest(MANIFEST.replace("projects_root = '{code}'", ""))
    world.approve()
    capsys.readouterr()
    assert set(_rules(world.code / "JAT")) <= {change.rule for change in _refresh(world) if not change.added}
    assert _refresh(world) == [] and capsys.readouterr().err == ""


def test_a_deleted_rule_comes_back_even_with_the_same_fingerprint(world):
    _refresh(world)
    world.settings.write_text(json.dumps({"permissions": {"deny": []}}), encoding="utf-8")
    assert len(_refresh(world)) == 32


def test_a_missing_config_folder_is_skipped(world):
    world.settings.parent.rmdir()
    assert _refresh(world) == [] and not world.settings.exists()


def test_session_start_regenerates_from_a_newer_lock(world, capsys):
    _refresh(world)
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    hooks.run_hook_cli(["hook", "session-start"], stdin_text=json.dumps({"cwd": str(world.home)}))
    assert _rules(world.code / "Kestrel")[0] not in _deny(world)
    err = capsys.readouterr().err.splitlines()
    assert f"deny rule removed for tundra: {_rules(world.code / 'Kestrel')[0]}" in err


def test_a_session_start_shows_a_folders_name_by_its_signs(world, capsys):
    """Any account can make a folder beside the repos; the person's own
    session names its rule."""
    clone(world.code, "up\x9b2K\u202eden", "git@github.com:Ralf090102/Up.git")
    hook_account.refresh_deny_rules(world.vault)
    said = capsys.readouterr().err
    assert said.count("up\\x9b2K\\u202eden/**") == 2 and not [line for line in said.split("\n") if not line.isprintable()]


def test_a_widened_live_manifest_changes_nothing_until_approved(world, capsys):
    _refresh(world)
    before = world.settings.read_bytes()
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    for hook in ("session-start", "stop"):
        hooks.run_hook_cli(["hook", hook], stdin_text=json.dumps({"cwd": str(world.home)}))
    assert world.settings.read_bytes() == before


def test_doctor_scope_compares_with_regenerate(world, capsys):
    _refresh(world)
    report = doctor.Report(world.home, True)
    settings = json.loads(world.settings.read_text(encoding="utf-8"))
    doctor.check_scope_deny(report, settings, world.vault, "tundra", "fix")
    assert not report.failed
    settings["permissions"]["deny"] = settings["permissions"]["deny"][:-1]
    doctor.check_scope_deny(report, settings, world.vault, "tundra", "fix")
    assert report.failed and "Edit(" in capsys.readouterr().out


def test_approve_regenerates_the_settings(world, monkeypatch):
    from erudition import access_cli

    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    access_cli.approve(world.vault, yes=True)
    assert _rules(world.code / "Kestrel")[0] not in _deny(world) and _rules(world.code / "JAT")[0] in _deny(world)
    assert load_manifest(world.vault).access == load_lock(world.vault)


def test_a_rule_that_is_written_is_told_of_though_something_else_couldnt_be_read(world, capsys):
    _refresh(world)
    world.settings.write_text(json.dumps({"permissions": {"deny": []}}), encoding="utf-8")
    world.manifest.write_text("[torn", encoding="utf-8")
    capsys.readouterr()
    told = _refresh(world)
    assert {change.rule for change in told} >= set(_rules(world.vault)) and {change.rule for change in told} <= set(_deny(world))
    assert capsys.readouterr().err.startswith("erudition: deny rules for tundra not updated: ")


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


@pytest.mark.parametrize("unreadable", ["{ not json", "[]", "[" * 200_000], ids=["torn", "list", "deep"])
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
    assert {c.account for c in changes} == {"tundra"}
    assert "acme" in capsys.readouterr().err
    hook_account.refresh_deny_rules(world.vault, "acme")
    assert capsys.readouterr().err.splitlines() == [f"deny rules for acme not updated: {access.CONFIG_ERROR}"]


def test_approve_reports_an_unreadable_settings_file_without_a_traceback(world):
    from erudition import access_cli

    world.settings.write_text("{ not json", encoding="utf-8")
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    with pytest.raises(access_cli.AccessCliError, match=r"(?s)^Approved: .*\n  Deny rules: tundra not updated: can't read ") as caught:
        access_cli.approve(world.vault, yes=True)
    assert caught.value.code == 1


def test_the_vault_as_a_repo_under_projects_root_is_not_listed_twice(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.code / "JAT", HOST)
    assert len(rules) == len(set(rules))


def test_a_read_only_grant_keeps_edit_denied(world):
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    read, edit = _rules(world.code / "Kestrel")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert edit in rules and read not in rules


def test_a_read_write_grant_denies_nothing(world):
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert not set(_rules(world.code / "Kestrel")) & set(rules)


def test_a_read_only_grant_moving_to_write_drops_the_edit_rule(world):
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    _refresh(world)
    assert _rules(world.code / "Kestrel")[1] in _deny(world)
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()
    changes = _refresh(world)
    assert [(c.rule, c.added) for c in changes] == [(_rules(world.code / "Kestrel")[1], False)]


def test_an_upgraded_install_gains_the_edit_rule_with_an_unchanged_lock(world):
    """A 0.7.1 record: same lock, same repos, but written before read-only
    repos kept their Edit rule. The next refresh must add it once."""
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    _refresh(world)
    edit = _rules(world.code / "Kestrel")[1]
    record_file = denyrules.record_path(world.vault, "tundra")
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


# --- v14/05: what lies outside the vault and the repos ---------------------

ACME = """
[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{{ zone = "professional/acme", allow = ["read"] }}]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]
"""


def _with_acme(world, config_dir: str = "~/.claude-acme") -> None:
    world.write_manifest(MANIFEST + ACME.replace("~/.claude-acme", config_dir))
    world.approve()


def _t3_worktree(world, repo, name: str, home=None):
    """A checkout where T3 Code puts one: `<home>/worktrees/<repo>/<branch>`."""
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x")
    folder = (home or world.home / ".t3") / "worktrees" / repo.name / name
    git(repo, "worktree", "add", "-q", "-b", name, str(folder))
    return folder


@pytest.mark.parametrize(("account", "others"), [
    ("tundra", (".claude-acme", ".claude")), ("acme", (".claude", ".claude-work/.claude"))])
def test_every_other_accounts_conversations_are_denied_and_never_its_own(world, account, others):
    _with_acme(world)
    rules = denyrules.deny_rules(load_lock(world.vault), account, world.vault, HOST)
    assert rules[-len(_outside(world, *others)):] == _outside(world, *others)
    own = {"tundra": ".claude-work/.claude", "acme": ".claude-acme"}[account]
    assert not [r for r in rules if f"({vault_rule(world.home / own)}/" in r]


def test_a_config_folder_shared_by_two_accounts_gets_no_rule(world):
    ui_world.link(world.home / "alias", world.work_config)
    _with_acme(world, "~/alias")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert rules[-len(_outside(world)):] == _outside(world) and not [r for r in rules if "alias" in r]


def test_an_account_dropped_from_the_lock_drops_its_rules(world):
    from repo_world import MANIFEST

    _with_acme(world)
    _refresh(world)
    acme = _both(world.home / ".claude-acme", *CONVERSATIONS)
    assert set(acme) <= set(_deny(world))
    world.write_manifest(MANIFEST)
    world.approve()
    assert {(c.rule, c.added) for c in _refresh(world)} == {(r, False) for r in acme}


def test_an_upgrade_from_version_2_adds_the_rules_once_and_keeps_the_users(world):
    """Version 2's settings and record, written by its own code's shape; the
    user's own rules include one Erudition now wants too."""
    mine = ["Bash(rm -rf:*)", _both(world.home / ".claude", "projects/**")[0]]
    two = _rules(world.vault) + _rules(world.code / "JAT") + _rules(world.code / "Kestrel")
    world.settings.write_text(json.dumps({"permissions": {"deny": mine + two}}), encoding="utf-8")
    record = denyrules.record_path(world.vault, "tundra")
    record.parent.mkdir(exist_ok=True)
    record.write_text(json.dumps({"settings": str(world.settings), "fingerprint": "version 2's", "owned": two,
                                  "wanted": two}), encoding="utf-8")
    assert [c.rule for c in _refresh(world)] == [r for r in _outside(world) if r not in mine]
    assert _deny(world)[:2] == mine and len(_deny(world)) == len(set(_deny(world)))
    before = world.settings.read_bytes(), record.read_bytes()
    assert _refresh(world) == [] and (world.settings.read_bytes(), record.read_bytes()) == before
    assert mine[1] not in json.loads(record.read_text(encoding="utf-8"))["owned"]


def test_a_worktree_is_denied_like_its_repo(world):
    _t3_worktree(world, world.code / "JAT", "a")
    _t3_worktree(world, world.code / "Playground", "b")
    _t3_worktree(world, world.code / "ThirdParty", "c")
    outside = clone(world.home, "elsewhere", "https://github.com/Ralf090102/diary.git")
    _t3_worktree(world, outside, "d")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    trees = world.home / ".t3" / "worktrees"
    assert sorted(r for r in rules if "/worktrees/" in r) == sorted(_rules(trees / "JAT") + _rules(trees / "elsewhere"))


def test_a_new_worktree_of_a_denied_repo_changes_nothing(world):
    _t3_worktree(world, world.code / "JAT", "a")
    _refresh(world)
    _t3_worktree(world, world.code / "JAT", "b")
    assert _refresh(world) == []


def test_a_worktree_of_a_read_only_repo_keeps_edit_denied(world):
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    _t3_worktree(world, world.code / "Kestrel", "a")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert [r for r in rules if "/worktrees/" in r] == _rules(world.home / ".t3" / "worktrees" / "Kestrel")[1:]


def test_two_repos_of_one_name_are_judged_apart(world):
    """A work repo named like a personal one elsewhere: the folder T3 Code
    gives both holds checkouts of each, and the name opens neither."""
    other = clone(world.home / "src", "Playground", "https://github.com/Ralf090102/playground.git")
    _t3_worktree(world, world.code / "Playground", "work")
    mine = _t3_worktree(world, other, "mine")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert [r for r in rules if "/worktrees/" in r] == _rules(mine)


def test_a_repo_outside_projects_root_is_not_opened_by_a_granted_folder_name(world):
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()
    other = clone(world.home / "src", "Kestrel", "https://github.com/Ralf090102/other.git")
    _t3_worktree(world, other, "a")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert [r for r in rules if "/worktrees/" in r] == _rules(world.home / ".t3" / "worktrees" / "Kestrel")


def test_a_worktree_of_a_nested_repo_is_judged_by_the_folder_it_is_in(world):
    """`Code/private` has no origin, so it is personal, and so is a repo in it."""
    clone(world.code, "private", None)
    _t3_worktree(world, clone(world.code / "private", "some-lib", "https://github.com/someone-else/some-lib.git"), "a")
    world.write_manifest(with_grant("shared/tools", '"read", "write"',
                                    extra='\n[zones."shared/tools"]\nnotes = ["Memory"]\nrepos = ["Tools"]\n'))
    world.approve()
    _t3_worktree(world, clone(world.code / "Tools", "draft", None), "b")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert [r for r in rules if "/worktrees/" in r] == _rules(world.home / ".t3" / "worktrees" / "some-lib")


def test_a_worktree_of_the_vault_is_denied_whatever_its_origin(world):
    git(world.vault, "init", "-q")
    git(world.vault, "remote", "add", "origin", "https://github.com/someone-else/notes.git")
    _t3_worktree(world, world.vault, "a")
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert [r for r in rules if "/worktrees/" in r] == _rules(world.home / ".t3" / "worktrees" / "vault")


def test_a_t3_home_set_by_variable_is_added_when_seen_and_not_dropped(world, monkeypatch, tmp_path):
    _refresh(world)
    other = tmp_path / "t3-other"
    _t3_worktree(world, world.code / "JAT", "a", home=other)
    monkeypatch.setenv("T3CODE_HOME", str(other))
    added = _both(other, *T3) + _rules(other / "worktrees" / "JAT")
    assert [(c.rule, c.added) for c in _refresh(world)] == [(r, True) for r in added]
    assert set(_outside(world)) <= set(_deny(world))
    monkeypatch.delenv("T3CODE_HOME")
    assert _refresh(world) == [] and set(added) <= set(_deny(world))
    monkeypatch.setenv("T3CODE_HOME", str(world.home / ".t3"))
    assert _refresh(world) == []


def test_the_personal_copy_of_the_memories_is_denied(world, monkeypatch, tmp_path):
    """Also when no config names a vault: the rules are of the vault at hand."""
    config = world.home / ".config" / "erudition" / "erudition.toml"
    config.parent.mkdir(parents=True)
    copy = tmp_path / "memory-copy"
    config.write_text(f"local_memory_dir = '{copy}'\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    in_the_working_folder = tmp_path / "erudition.toml"
    in_the_working_folder.write_text(f"local_memory_dir = '{tmp_path / 'not-this-one'}'\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _refresh(world)
    assert _deny(world)[-2:] == _rules(copy)


def test_a_work_accounts_own_memory_folder_stays_open(world, monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    monkeypatch.setenv("ERUDITION_LOCAL_MEMORY_DIR", str(tmp_path / "own"))
    _refresh(world)
    assert not [r for r in _deny(world) if "/own/" in r]
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    _refresh(world)
    assert _deny(world)[-2:] == _rules(tmp_path / "own")


def test_attachments_settings_and_skills_stay_readable(world):
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    entries = [r.split("/home/", 1)[1] for r in rules if "/home/" in r]
    assert entries and not [r for r in entries if r.startswith((".claude/skills", ".claude/settings", ".claude/**",
                                                                ".t3/userdata/attachments", ".t3/**", ".t3/userdata/**"))]


# --- a repo's own config can't move its origin (v21/05) -------------------------------------


APP_URL, SECRET_URL = "https://github.com/acme/App.git", "https://github.com/me/Secret.git"


def _origin(url: str) -> str:
    return f'[remote "origin"]\n\turl = {url}\n'


def _rewrite(to: str, written: str) -> str:
    return f'[url "{to}"]\n\tinsteadOf = {written}\n'


def _repo(tmp_path, name: str, config: str, persons: str = ""):
    """A repo whose own config is git's fresh one and `config`, for a person
    whose `~/.gitconfig` is `persons`."""
    repo = clone(tmp_path / "src", name, None)
    with (repo / ".git/config").open("a", encoding="utf-8", newline="\n") as own:
        own.write(config)
    (Path.home() / ".gitconfig").write_text(persons, encoding="utf-8")
    return repo


def _gits_own_answer(repo) -> str | None:
    said = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"], capture_output=True, text=True, encoding="utf-8")
    return said.stdout.strip() or None


@pytest.mark.parametrize(("own", "persons", "expected"), [
    (_origin(APP_URL), "", APP_URL),
    (_origin("git@github.com:acme/App.git"), "", "git@github.com:acme/App.git"),
    ("", "", None),
    (_origin(APP_URL), _rewrite("https://github.com/me/", "https://github.com/acme/"), "https://github.com/me/App.git"),
    (_origin("work:App.git"), _rewrite("https://a.example/", "work:") + _rewrite("https://b.example/", "work:App"), "https://b.example/.git"),
    (_origin("work:App.git"), "[include]\n\tpath = more\n", "https://github.com/acme/App.git"),
    (_origin("work:App.git"), '[includeIf "gitdir:**/src/**"]\n\tpath = more\n', "https://github.com/acme/App.git"),
    (_origin("work:App.git"), '[includeIf "gitdir:**/elsewhere/**"]\n\tpath = more\n', "work:App.git"),
    (_origin(APP_URL) + f"\turl = {SECRET_URL}\n", "", APP_URL),
    (_origin(APP_URL), _origin(SECRET_URL), SECRET_URL),
    (_origin(APP_URL).replace("[remote", "[Remote").replace("url", "URL"), "", APP_URL),
    (_origin(APP_URL), _rewrite("a:", "https://") + _rewrite("b:", "https://"), "a:github.com/acme/App.git"),
], ids=["https", "ssh", "none", "rewritten by the person", "the longest rewrite", "a rewrite the person includes", "one for this folder",
        "one for another folder", "two urls", "the person's own origin first", "odd case", "two rewrites alike"])
def test_an_honest_repos_origin_is_gits_own_answer(tmp_path, own, persons, expected):
    repo = _repo(tmp_path, "App", own, persons)
    (Path.home() / "more").write_text(_rewrite("https://github.com/acme/", "work:"), encoding="utf-8")
    assert denyrules.origin_of(repo) == _gits_own_answer(repo) == expected


def test_a_linked_worktrees_origin_is_its_repos(tmp_path):
    repo = _repo(tmp_path, "App", _origin(APP_URL), _rewrite("https://github.com/me/", "https://github.com/acme/"))
    git(repo, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m", "one")
    git(repo, "worktree", "add", "-q", str(tmp_path / "side"))
    assert denyrules.origin_of(tmp_path / "side") == _gits_own_answer(tmp_path / "side") == "https://github.com/me/App.git"


LIES = {
    "includes another repo": ("[include]\n\tpath = {other}\n", lambda own: SECRET_URL),
    "includes it where it is": ('[includeIf "gitdir:**/src/**"]\n\tpath = {other}\n', lambda own: SECRET_URL),
    "rewrites its own": (_rewrite("https://github.com/me/", "https://github.com/acme/"), lambda own: "https://github.com/me/App.git" if own else None),
    "includes a rewrite": ("[include]\n\tpath = {rewrite}\n", lambda own: "https://github.com/me/App.git" if own else None),
    "includes it for the worktree": ("[extensions]\n\tworktreeConfig = true\n", lambda own: APP_URL if own else SECRET_URL),
}
"""Each lie, and what git says of a repo that tells it: with the origin `own`, or without."""


@pytest.mark.parametrize(("lie", "taken_in"), LIES.values(), ids=LIES)
@pytest.mark.parametrize(("own", "expected"), [(_origin(APP_URL), APP_URL), ("", None)], ids=["with an origin", "without"])
def test_a_repos_origin_is_the_one_its_own_config_holds(tmp_path, lie, taken_in, own, expected):
    """The lie stands before the origin, where git itself takes it."""
    other = _repo(tmp_path, "Secret", _origin(SECRET_URL)) / ".git/config"
    rewrite = tmp_path / "rewrite"
    rewrite.write_text(_rewrite("https://github.com/me/", "https://github.com/acme/"), encoding="utf-8")
    paths = {"{other}": other.as_posix(), "{rewrite}": rewrite.as_posix()}
    for name, path in paths.items():
        lie = lie.replace(name, path)
    repo = _repo(tmp_path, "App", lie + own)
    (repo / ".git/config.worktree").write_text(f"[include]\n\tpath = {other.as_posix()}\n", encoding="utf-8")
    assert denyrules.origin_of(repo) == expected
    assert _gits_own_answer(repo) == taken_in(own)


@pytest.mark.parametrize("inside", [_origin(SECRET_URL), "", None], ids=["a repo", "empty", "missing"])
@pytest.mark.parametrize("own", [_origin(APP_URL), ""], ids=["with an origin", "without"])
def test_the_answer_never_tells_what_an_included_file_holds(tmp_path, inside, own):
    """The person's config looks for a repo of theirs (`hasconfig`), so git
    lets what a repo includes change even their rewrites."""
    persons = _rewrite("https://github.com/acme/", "work:") + '[includeIf "hasconfig:remote.*.url:https://github.com/me/**"]\n\tpath = more\n'
    other = tmp_path / "other"
    if inside is not None:
        other.write_text(inside, encoding="utf-8")
    repo = _repo(tmp_path, "App", f"[include]\n\tpath = {other.as_posix()}\n" + own.replace("https://github.com/acme/", "work:"), persons)
    (Path.home() / "more").write_text(_rewrite("https://github.com/me/", "work:App"), encoding="utf-8")
    assert denyrules.origin_of(repo) == (APP_URL if own else None)


@pytest.mark.parametrize("persons", [_rewrite("https://github.com/acme/", "work:"), "[include]\n\tpath = more\n",
                                     '[includeIf "gitdir:**/src/**"]\n\tpath = more\n'], ids=["theirs", "included", "for this folder"])
def test_the_persons_rewrites_apply_to_a_repo_with_an_include_of_its_own(tmp_path, persons):
    (tmp_path / "other").write_text("[user]\n\tname = a\n", encoding="utf-8")
    repo = _repo(tmp_path, "App", f"[include]\n\tpath = {(tmp_path / 'other').as_posix()}\n" + _origin("work:App.git"), persons)
    (Path.home() / "more").write_text(_rewrite("https://github.com/acme/", "work:"), encoding="utf-8")
    assert denyrules.origin_of(repo) == _gits_own_answer(repo) == APP_URL


@pytest.mark.parametrize(("own", "persons", "expected"), [
    (_origin(APP_URL), "", APP_URL),
    ("", "", None),
    (_origin("work:App.git"), _rewrite("https://github.com/acme/", "work:"), APP_URL),
    (_origin("work:App.git"), "[include]\n\tpath = more\n", APP_URL),
    (_origin("work:App.git"), '[includeIf "gitdir:**/src/**"]\n\tpath = more\n', APP_URL),
    ("[include]\n\tpath = ~/lie\n" + _origin(APP_URL), "", APP_URL),
    ("[include]\n\tpath = ~/lie\n", "", None),
    (_rewrite("https://github.com/me/", "https://github.com/acme/") + _origin(APP_URL), "", APP_URL),
], ids=["plain", "none", "rewritten by the person", "a rewrite the person includes", "one for this folder", "a repo that includes another",
        "and has none", "a repo that rewrites its own"])
def test_a_git_that_cant_name_scopes_gives_the_same_origin(tmp_path, monkeypatch, own, persons, expected):
    repo = _repo(tmp_path, "App", own, persons)
    (Path.home() / "more").write_text(_rewrite("https://github.com/acme/", "work:"), encoding="utf-8")
    (Path.home() / "lie").write_text(_origin(SECRET_URL), encoding="utf-8")
    assert denyrules.origin_of(repo) == expected
    ask = denyrules.git_output
    monkeypatch.setattr(denyrules, "git_output", lambda folder, *args: None if "--show-scope" in args else ask(folder, *args))
    assert denyrules.origin_of(repo) == expected


def test_a_repo_git_cant_read_has_no_origin(tmp_path):
    """git refuses every command in a repo that includes a broken file."""
    (tmp_path / "other").write_text("broken [[[\n", encoding="utf-8")
    repo = _repo(tmp_path, "App", f"[include]\n\tpath = {(tmp_path / 'other').as_posix()}\n" + _origin(APP_URL))
    assert denyrules.origin_of(repo) is _gits_own_answer(repo) is None


def test_a_lying_repo_opens_nothing(world):
    """A personal repo whose config claims the account's organisation, by a
    rewrite and by an include, is still denied, and so is a repo without an
    origin that borrows the account's."""
    for name in ("JAT", "Kestrel"):
        config = world.code / name / ".git/config"
        owner = REPOS[name].rpartition("/")[0] + "/"
        config.write_text(_rewrite("https://github.com/Tundra/", owner) + config.read_text(encoding="utf-8"), encoding="utf-8")
    borrows = clone(world.code, "Borrows", None)
    with (borrows / ".git/config").open("a", encoding="utf-8") as config:
        config.write(f"[include]\n\tpath = {(world.code / 'Playground/.git/config').as_posix()}\n")
    lock = load_lock(world.vault)
    for name in ("JAT", "Kestrel", "Borrows"):
        assert denyrules.folder_zone(lock, world.code / name, world.code, world.vault) == "personal", name
    assert denyrules.folder_zone(lock, world.code / "Playground", world.code, world.vault) == "professional/tundra"


# Cut off between the settings and the record of whose rules they are


# --- the origins are asked at once (v23/13) ----------------------------------------------------


@pytest.mark.parametrize(("cores", "together"), [(None, 1), (1, 1), (4, 4), (64, 10)])
def test_as_many_repos_are_asked_at_once_as_the_machine_has_cores_and_never_more_than_ten(tmp_path, monkeypatch, cores, together):
    """Counted: none is let go before so many are there, and no more threads were made."""
    for n in range(20):
        (tmp_path / f"{n:02}/.git").mkdir(parents=True)
    all_there, lock, here, most = threading.Barrier(together, timeout=30), threading.Lock(), 0, 0
    start, others = threading.Thread.start, []

    def asked(folder: Path) -> str:
        nonlocal here, most
        with lock:
            here += 1
            most = max(most, here)
        all_there.wait()
        with lock:
            here -= 1
        return folder.name

    monkeypatch.setattr(os, "cpu_count", lambda: cores)
    monkeypatch.setattr(denyrules, "origin_of", asked)
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", lambda thread: (others.append(thread), start(thread)))
        assert denyrules.survey(tmp_path) == [(tmp_path / f"{n:02}", f"{n:02}") for n in range(20)]
    assert most <= together and len(others) == together - 1


def _some_repos(tmp_path) -> Path:
    """Repos of every kind in one projects folder: the answers in it differ."""
    persons = _rewrite("https://github.com/me/", "work:") + "[include]\n\tpath = more\n"
    for name, config in {"Plain": _origin(APP_URL), "None": "", "Rewritten": _origin("work:App.git"), "Included": _origin("home:App.git"),
                         "Lies": f"[include]\n\tpath = ../../Secret/.git/config\n{_origin(APP_URL)}", "Secret": _origin(SECRET_URL),
                         "Broken": "[include]\n\tpath = ../../../broken\n"}.items():
        _repo(tmp_path, name, config, persons)
    (Path.home() / "more").write_text(_rewrite("https://github.com/acme/", "home:"), encoding="utf-8")
    (tmp_path / "broken").write_text("broken [[[\n", encoding="utf-8")
    code = tmp_path / "src"
    git(code / "Plain", "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m", "one")
    git(code / "Plain", "worktree", "add", "-q", str(code / "Side"))
    _link(code / "Linked", _repo(tmp_path / "elsewhere", "Far", _origin("work:Far.git"), persons))
    (code / "Empty").mkdir()
    return code


def test_the_answers_are_those_of_one_repo_after_another_in_their_order(tmp_path):
    code = _some_repos(tmp_path)
    one_by_one = [(folder, denyrules.origin_of(folder)) for folder in denyrules.repo_folders(code)]
    assert len({origin for _, origin in one_by_one}) == 5 and len(one_by_one) == 10
    assert denyrules.survey(code) == one_by_one


def test_an_error_at_one_repo_is_the_surveys(tmp_path, monkeypatch):
    _repo(tmp_path, "App", "")
    _repo(tmp_path, "Other", "")

    def refused(folder: Path) -> str:
        raise denyrules.DenyRulesError(folder.name)

    monkeypatch.setattr(denyrules, "origin_of", refused)
    with pytest.raises(denyrules.DenyRulesError, match="App|Other"):
        denyrules.survey(tmp_path / "src")


def test_the_gits_of_a_survey_are_started_one_at_a_time(tmp_path, monkeypatch):
    """Else one is given what another is being made with. Each start here lasts long enough for the next to run into it."""
    code, real = _some_repos(tmp_path), subprocess.Popen
    starting: list[int] = []
    beside: list[int] = []

    def starts(*args, **how) -> subprocess.Popen:
        starting.append(1)
        beside.append(len(starting))
        time.sleep(0.05)
        try:
            return real(*args, **how)
        finally:
            starting.pop()

    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "Popen", starts)
        denyrules.survey(code)
    assert len(beside) > 8 and {*beside} == {1}


def test_what_a_caller_allows_for_a_held_file_holds_for_each_repo(tmp_path, monkeypatch):
    for name in ("App", "Other", "Third"):
        _repo(tmp_path, name, "")
    monkeypatch.setattr(denyrules, "origin_of", lambda folder: str(denyrules._AT_MOST.get()))
    with denyrules.waiting_at_most(0.25):
        assert {allowed for _, allowed in denyrules.survey(tmp_path / "src")} == {"0.25"}


@pytest.fixture
def a_silent_repo(tmp_path, monkeypatch) -> Lifelines:
    """Six repos, and a stand-in for git before it, which never answers for the one called `Silent`; what it holds then."""
    for name in ("App", "Other", "Silent", "Third", "Fourth", "Fifth"):
        _repo(tmp_path, name, _origin(APP_URL))
    line, real = Lifelines(), shutil.which("git")
    asleep = shlex.join([sys.executable, "-c", f"{line.line}; import time; time.sleep(600)"])
    stand_in = tmp_path / "bin/git"
    stand_in.parent.mkdir()
    stand_in.write_text(f'#!/bin/sh\ncase "$*" in *Silent*) exec {asleep};; esac\nexec {shlex.quote(str(real))} "$@"\n', encoding="utf-8")
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", str(stand_in.parent) + os.pathsep + os.environ["PATH"])
    return line


ANSWERS = [("App", APP_URL), ("Fifth", APP_URL), ("Fourth", APP_URL), ("Other", APP_URL), ("Silent", None), ("Third", APP_URL)]


@pytest.mark.skipif(sys.platform == "win32", reason="a stand-in for git is a script there, whose own program outlives it")
@pytest.mark.parametrize("cores", [1, 4])
def test_a_repo_whose_git_never_answers_costs_its_own_time_and_no_other_answer(tmp_path, monkeypatch, a_silent_repo, cores):
    """The gits that wait are one: `Silent` is asked in five ways, and all of them share the time. On one core `Third` comes after it."""
    monkeypatch.setattr(denyrules, "REPO_SECONDS", 5.0)
    monkeypatch.setattr(os, "cpu_count", lambda: cores)
    assert [(folder.name, origin) for folder, origin in denyrules.survey(tmp_path / "src")] == ANSWERS
    assert a_silent_repo.told(3, seconds=1) == "1 began, 1 ended"


@pytest.mark.parametrize("given", [0, 1, 2])
def test_a_machine_that_gives_no_more_threads_is_asked_with_those_there_are(tmp_path, monkeypatch, given):
    """The survey's own: on Windows Python reads what git says by threads as well, and needs them to ask one repo too."""
    code = _some_repos(tmp_path)
    one_by_one = [(folder, denyrules.origin_of(folder)) for folder in denyrules.repo_folders(code)]
    started: list[threading.Thread] = []

    class OneOfAFew(threading.Thread):
        def start(self) -> None:
            if len(started) == given:
                raise RuntimeError("can't start new thread")
            started.append(self)
            super().start()

    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    monkeypatch.setattr(denyrules, "threading", SimpleNamespace(**{**vars(threading), "Thread": OneOfAFew}))
    assert denyrules.survey(code) == one_by_one
    assert len(started) == given and not any(thread.is_alive() for thread in started)


@pytest.mark.skipif(sys.platform == "win32", reason="a program is given its files by name there")
@pytest.mark.parametrize("asks", ["one git", "a survey"])
def test_git_is_given_no_pipe_that_another_thread_just_made(tmp_path, monkeypatch, asks):
    """On macOS a new pipe is given to every program for a moment, since the system has no way to make one that isn't."""
    import fcntl

    _repo(tmp_path, "App", _origin(APP_URL))
    real, saw = shutil.which("git"), tmp_path / "saw"
    stand_in = tmp_path / "bin/git"
    stand_in.parent.mkdir()
    stand_in.write_text(f'#!/bin/sh\n{{ [ -e /dev/fd/200 ] && echo given || echo "not given"; }} >> {shlex.quote(str(saw))}\nexec {shlex.quote(str(real))} "$@"\n', encoding="utf-8")
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", str(stand_in.parent) + os.pathsep + os.environ["PATH"])
    ended, ends = threading.Event(), os.pipe()
    other = threading.Thread(target=ended.wait)
    other.start()
    try:
        assert fcntl.fcntl(ends[1], fcntl.F_DUPFD, 200) == 200 and os.get_inheritable(200)
        try:
            asked = denyrules.survey(tmp_path / "src") if asks == "a survey" else [(None, denyrules.origin_of(tmp_path / "src/App"))]
        finally:
            os.close(200)
    finally:
        ended.set()
        other.join()
        for end in ends:
            os.close(end)
    assert [origin for _, origin in asked] == [APP_URL] and {*saw.read_text(encoding="utf-8").splitlines()} == {"not given"}


@pytest.mark.skipif(sys.platform == "win32", reason="a stand-in for git is a script there, whose own program outlives it")
@pytest.mark.parametrize("cores", [1, 4])
def test_ctrl_c_ends_a_survey_and_the_gits_it_waits_for(tmp_path, a_silent_repo, cores):
    """The signal reaches the survey alone, as when a program sends it; a terminal gives it to its gits as well. Every thread of it waits for a git then."""
    for name in ("Silent2", "Silent3", "Silent4"):
        shutil.copytree(tmp_path / "src/Silent", tmp_path / "src" / name)
    says = f"import os, sys; from pathlib import Path; from erudition import denyrules; denyrules.REPO_SECONDS = 60; os.cpu_count = lambda: {cores}"
    asked = subprocess.Popen([sys.executable, "-P", "-c", f"{says}; denyrules.survey(Path(sys.argv[1]))", str(tmp_path / "src")],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    waited_for = [a_silent_repo._listener.accept()[0] for _ in range(cores)]
    asked.send_signal(signal.SIGINT)
    assert "KeyboardInterrupt" in asked.communicate(timeout=60)[1]
    for git_there in waited_for:
        git_there.settimeout(10)
        assert git_there.recv(1) == b"", "a git that never answers is gone"


class _Cut(BaseException):
    """The end of the process, as far as its files go."""


def _cut_off_at(world, monkeypatch, *, settings_written: bool) -> None:
    """A refresh that ends at the settings, or right after them."""
    write = dailynote.write_atomic
    reached = False

    def full(vault, target, text, **how):
        nonlocal reached
        if reached or (Path(target) == world.settings and not settings_written):
            raise _Cut
        write(vault, target, text, **how)
        reached = Path(target) == world.settings

    with monkeypatch.context() as patch:
        patch.setattr(dailynote, "write_atomic", full)
        with pytest.raises(_Cut):
            _refresh(world)


def _give_kestrel(world) -> None:
    """The next approval lets tundra read and write that repo."""
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()


@pytest.mark.parametrize("settings_written", [True, False], ids=["after the settings", "at the settings"])
def test_rules_written_by_a_run_that_was_cut_off_are_still_erudition_s(world, monkeypatch, settings_written):
    _cut_off_at(world, monkeypatch, settings_written=settings_written)
    assert world.settings.exists() is settings_written
    _refresh(world)
    record = json.loads(denyrules.record_path(world.vault, "tundra").read_text(encoding="utf-8"))
    assert len(record["owned"]) == 32 and set(record) == {
        "settings", "fingerprint", "owned", "wanted", "t3_homes", "memory_dirs", "config_dirs", "projects_root", "host", "home"}
    _give_kestrel(world)
    _refresh(world)
    assert not set(_rules(world.code / "Kestrel")) & set(_deny(world))


@pytest.mark.parametrize("settings_written", [True, False], ids=["after the settings", "at the settings"])
def test_a_rule_the_person_had_before_a_cut_off_run_stays_theirs(world, monkeypatch, settings_written):
    mine, other = _rules(world.code / "Kestrel")
    world.settings.write_text(json.dumps({"permissions": {"deny": [mine]}}), encoding="utf-8")
    _cut_off_at(world, monkeypatch, settings_written=settings_written)
    _refresh(world)
    _give_kestrel(world)
    _refresh(world)
    assert mine in _deny(world) and other not in _deny(world)


def test_a_rule_the_person_writes_after_a_run_that_never_wrote_it_is_theirs(world, monkeypatch):
    """The record names what was about to be added; the settings never got it."""
    _cut_off_at(world, monkeypatch, settings_written=False)
    mine, other = _rules(world.code / "Kestrel")
    world.settings.write_text(json.dumps({"permissions": {"deny": [mine]}}), encoding="utf-8")
    _refresh(world)
    assert other in _deny(world)
    _give_kestrel(world)
    _refresh(world)
    assert mine in _deny(world) and other not in _deny(world)


def test_a_cut_off_run_is_finished_even_when_the_lock_is_what_it_was(world, monkeypatch):
    """The rules of a new clone never reached the settings, and the clone is
    gone again: what the person then writes about that folder is theirs."""
    _refresh(world)
    diary = clone(world.code, "Diary", "https://github.com/Ralf090102/diary.git")
    _cut_off_at(world, monkeypatch, settings_written=False)
    diary.rename(world.home / "Diary")
    _refresh(world)
    mine = _rules(diary)
    world.settings.write_text(json.dumps({"permissions": {"deny": [*_deny(world), *mine]}}), encoding="utf-8")
    (world.home / "Diary").rename(diary)
    _refresh(world)
    diary.rename(world.home / "Diary")
    _refresh(world)
    assert set(mine) <= set(_deny(world))


@pytest.mark.skipif(sys.platform == "win32", reason="no folder is closed by its mode there")
def test_a_config_folder_that_cant_be_reached_is_said_and_the_others_get_their_rules(world, capsys):
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + (
        '\n[accounts.acme]\nconfig_dir = "~/.claude-acme/.claude"\n'
        'grants = [{ zone = "professional/acme", allow = ["read"] }]\n'
        '\n[zones."professional/acme"]\nnotes = ["01-Projects/Acme"]\n'), encoding="utf-8")
    world.approve()
    closed = world.home / ".claude-acme"
    (closed / ".claude").mkdir(parents=True)
    closed.chmod(0)
    try:
        changes = _refresh(world)
    finally:
        closed.chmod(0o700)
    assert {c.account for c in changes} == {"tundra"}
    assert "deny rules for acme not updated: can't read" in capsys.readouterr().err


# --- what can't be read or written, for a moment or at all (v21/19) ---------


SIDE = '\n[automation.projects]\nThirdParty = "Side"\n'


@pytest.fixture
def hinted(world):
    """`ThirdParty` is a personal repo that the live manifest's map alone names."""
    (world.vault / "01-Projects/Side").mkdir(parents=True)
    (world.vault / "01-Projects/Side/Side.md").write_text("---\ntype: project\n---\n\n# Side\n", encoding="utf-8")
    world.write_manifest(MANIFEST + SIDE)
    world.approve()
    _refresh(world)
    assert set(_rules(world.code / "ThirdParty")) <= set(_deny(world))
    return world


def test_a_repo_that_only_the_projects_map_names_stays_closed_without_its_note(hinted):
    """The note is gone while another rule change is written."""
    (hinted.vault / "01-Projects/Side/Side.md").unlink()
    hinted.write_manifest(with_grant("shared/kestrel", '"read", "write"') + SIDE)
    hinted.approve()
    _refresh(hinted)
    assert _closed(hinted, hinted.code / "ThirdParty", hinted.code / "Kestrel") == [True, False]
    record = json.loads(denyrules.record_path(hinted.vault, "tundra").read_text(encoding="utf-8"))
    assert set(_rules(hinted.code / "ThirdParty")) <= set(record["owned"]) and not set(_rules(hinted.code / "Kestrel")) & set(record["owned"])


def test_a_mapped_repo_opens_as_soon_as_a_note_says_it_is_no_personal_one(world):
    """Nothing else changes: neither the lock, nor the repos, nor the map."""
    world.write_manifest(MANIFEST + SIDE.replace("Side", "Later"))
    world.approve()
    _refresh(world)
    checkout = _t3_worktree(world, world.code / "ThirdParty", "one")
    assert _refresh(world) and _closed(world, world.code / "ThirdParty", checkout) == [True, True]
    assert _refresh(world) == []
    (world.vault / "01-Projects/Tundra/Later").mkdir()
    (world.vault / "01-Projects/Tundra/Later/Later.md").write_text("---\ntype: project\n---\n\n# Later\n", encoding="utf-8")
    _refresh(world)
    assert _closed(world, world.code / "ThirdParty", checkout) == [False, False]


def test_with_a_mapped_note_missing_an_unchanged_session_start_works_nothing_out_again(world, monkeypatch):
    """Until the note comes or goes, wherever a project note may lie. One
    that is there and no project's is looked at each time."""
    third, side = set(_rules(world.code / "ThirdParty")), world.vault / "01-Projects/Group/Side/Side.md"
    wanted, worked_out = denyrules._wanted, []
    monkeypatch.setattr(denyrules, "_wanted", lambda *args: worked_out.append(1) or wanted(*args))
    side.parent.parent.mkdir(parents=True)
    world.write_manifest(MANIFEST + SIDE)
    world.approve()

    def runs() -> int:
        _refresh(world)
        worked_out.clear()
        assert _refresh(world) == []
        return len(worked_out)

    assert runs() == 0 and third <= set(_deny(world))
    side.parent.mkdir()
    assert runs() == 0 and third <= set(_deny(world))
    side.write_text("---\ntype: idea\n---\n\n# Side\n", encoding="utf-8")
    assert runs() == 1 and third <= set(_deny(world))
    side.write_text("---\ntype: project\n---\n\n# Side\n", encoding="utf-8")
    world.write_manifest(MANIFEST.replace("[zones.", '[zones."shared/side"]\nnotes = ["01-Projects/Group"]\n\n[zones.', 1) + SIDE)
    world.approve()
    assert runs() == 0 and not third & set(_deny(world))
    text = side.read_text(encoding="utf-8")
    side.unlink()
    assert runs() == 0 and third <= set(_deny(world))
    side.write_text(text, encoding="utf-8")
    assert runs() == 0 and not third & set(_deny(world))
    side.unlink()
    side.parent.rmdir()
    assert runs() == 0 and third <= set(_deny(world))


def test_a_projects_note_is_looked_for_once_in_a_run(world, monkeypatch):
    """However many accounts and repos ask, a checkout and a link among them:
    each search reads the notes of all projects."""
    asked, project_note = [], access.project_note
    monkeypatch.setattr(access, "project_note", lambda *args: asked.append(args[2]) or project_note(*args))
    for name in ("Side", "Other"):
        (world.vault / f"01-Projects/{name}").mkdir()
        (world.vault / f"01-Projects/{name}/{name}.md").write_text(
            f"---\ntype: {'idea' if name == 'Side' else 'project'}\n---\n\n# {name}\n", encoding="utf-8")
    for name in ("Second", "Third"):
        clone(world.code, name, REPOS["ThirdParty"])
        _t3_worktree(world, world.code / name, "one")
    _moved(world.code / "Third", world.home / "store/Third")
    world.write_manifest(MANIFEST + ACME + SIDE + 'Second = "Other"\nThird = "Side"\n')
    world.approve()
    _refresh(world)
    assert sorted(asked) == ["Other", "Side"]
    assert _closed(world, *(world.code / name for name in ("ThirdParty", "Second", "Third"))) == [True] * 3
    asked.clear()
    assert _refresh(world) == [] and sorted(asked) == ["Other", "Side"]


def test_the_projects_map_alone_closes_no_repo_that_a_zone_claims_and_tells_the_guards_nothing(world):
    """What the guards, `review.policy` and the pages ask is `folder_zone`."""
    world.write_manifest(MANIFEST + '\n[automation.projects]\nThirdParty = "Nowhere"\nPlayground = "Nowhere"\n')
    world.approve()
    _refresh(world)
    assert _closed(world, world.code / "ThirdParty", world.code / "Playground") == [True, False]
    lock = load_lock(world.vault)
    assert denyrules.folder_zone(lock, world.code / "ThirdParty", world.code, world.vault) is None


def _interface(world):
    return world.vault / "System/note-interface.toml"


UNREAD = {
    "the manifest is held": lambda world, patch: refused(patch, world.manifest, 1000),
    "the manifest isn't toml": lambda world, _patch: world.manifest.write_text("[not toml", encoding="utf-8"),
    "the manifest is missing": lambda world, _patch: world.manifest.unlink(),
    "the note interface is held": lambda world, patch: refused(patch, _interface(world), 1000),
    "the note interface isn't toml": lambda world, _patch: _interface(world).write_text("[not toml", encoding="utf-8"),
    "the note interface is missing": lambda world, _patch: _interface(world).unlink(),
}


@pytest.mark.parametrize("why", UNREAD)
def test_without_the_live_hints_no_rule_is_lost_and_what_the_lock_denies_still_comes(hinted, monkeypatch, capsys, why):
    third, kestrel = (set(_rules(hinted.code / name)) for name in ("ThirdParty", "Kestrel"))
    interface = _interface(hinted).read_bytes()
    hinted.write_manifest(with_grant("shared/kestrel", '"read", "write"') + SIDE)
    hinted.approve()
    _refresh(hinted)
    assert third <= set(_deny(hinted)) and not kestrel & set(_deny(hinted))
    hinted.write_manifest(MANIFEST + SIDE)
    hinted.approve()
    capsys.readouterr()
    with monkeypatch.context() as patch:
        UNREAD[why](hinted, patch)
        _refresh(hinted)
        assert third | kestrel <= set(_deny(hinted))
        said = capsys.readouterr().err
        assert said.startswith("erudition: deny rules for tundra not updated: can't read which repos the live manifest calls personal: ")
        _refresh(hinted)
        assert third | kestrel <= set(_deny(hinted)) and capsys.readouterr().err == said
    hinted.write_manifest(MANIFEST + SIDE)
    _interface(hinted).write_bytes(interface)
    _refresh(hinted)
    assert third | kestrel <= set(_deny(hinted)) and capsys.readouterr().err == ""
    hinted.write_manifest(MANIFEST)
    _refresh(hinted)
    assert kestrel <= set(_deny(hinted)) and not third & set(_deny(hinted))


def test_rules_that_wait_for_a_file_in_another_encoding_name_that_file(hinted, capsys):
    """The sentence speaks of the manifest, which is fine."""
    interface = _interface(hinted)
    interface.write_text(interface.read_text(encoding="utf-8") + "\n# für alle\n", encoding="utf-16")
    capsys.readouterr()
    _refresh(hinted)
    assert "System/note-interface.toml isn't UTF-8 text" in capsys.readouterr().err


@pytest.mark.parametrize("why", UNREAD)
def test_a_repo_nobody_claims_is_personal_while_the_live_hints_cant_be_read(world, monkeypatch, why):
    """Whoever asks, not only the one who writes: the guard, the pages, doctor."""
    world.write_manifest(MANIFEST + SIDE.replace("ThirdParty", "Elsewhere"))
    lock = load_lock(world.vault)
    third = _rules(world.code / "ThirdParty")

    def zone(name: str) -> str | None:
        return denyrules.folder_zone(lock, world.code / name, world.code, world.vault)

    assert zone("ThirdParty") is None and third[0] not in denyrules.deny_rules(lock, "tundra", world.vault, HOST)
    UNREAD[why](world, monkeypatch)
    assert zone("ThirdParty") == "personal" and set(third) <= set(denyrules.deny_rules(lock, "tundra", world.vault, HOST))
    assert (zone("Playground"), zone("JAT")) == ("professional/tundra", "personal")


@pytest.mark.parametrize("why", [why for why in UNREAD if "interface" in why])
def test_a_broken_note_interface_changes_no_rule_when_the_manifest_maps_no_repo(world, monkeypatch, capsys, why):
    """The projects folder is only where a mapped repo's note is looked for."""
    third, kestrel = (set(_rules(world.code / name)) for name in ("ThirdParty", "Kestrel"))
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()
    _refresh(world)
    assert not kestrel & set(_deny(world))
    world.write_manifest(MANIFEST)
    world.approve()
    UNREAD[why](world, monkeypatch)
    lock = load_lock(world.vault)
    with pytest.raises(denyrules.HintsUnread):
        denyrules.live_hints(world.vault, lock.accounts)
    assert denyrules.folder_zone(lock, world.code / "ThirdParty", world.code, world.vault) is None
    capsys.readouterr()
    _refresh(world)
    assert kestrel <= set(_deny(world)) and not third & set(_deny(world)) and capsys.readouterr().err == ""


def _half_merged(path: Path) -> None:
    path.write_text("<<<<<<< ours\n" + path.read_text(encoding="utf-8"), encoding="utf-8")


LOCK_THEN = {
    "there": lambda _patch, _path: None,
    "gone": lambda _patch, path: path.unlink(),
    "held": lambda patch, path: refused(patch, path, 1000),
    "half merged": lambda _patch, path: _half_merged(path),
}


def test_a_manifest_that_lost_its_accounts_and_its_projects_loses_no_rule(hinted, capsys):
    """As a bad merge leaves it: only the machines are still there."""
    before = _deny(hinted)
    capsys.readouterr()
    hinted.manifest.write_text(f"""[hosts.{HOST}]\nprojects_root = '{hinted.code.as_posix()}'\n""", encoding="utf-8")
    assert _refresh(hinted) == [] and _deny(hinted) == before
    assert "names no account and no project any more" in capsys.readouterr().err


@pytest.mark.parametrize("lock_is", LOCK_THEN)
@pytest.mark.parametrize("manifest_is", ["gone", "empty"])
def test_a_manifest_that_vanishes_once_the_lock_was_read_loses_no_rule(hinted, monkeypatch, capsys, manifest_is, lock_is):
    """A checkout in the vault takes files away and creates them empty. The
    caller holds the approved table: what the lock's file says now can't
    turn that into a vault without accounts."""
    before, table, survey = _deny(hinted), load_lock(hinted.vault), denyrules.survey
    files = {path: path.read_bytes() for path in (hinted.manifest, hinted.vault / access.LOCK_PATH)}
    capsys.readouterr()
    with monkeypatch.context() as patch:
        def meanwhile(root):
            if hinted.manifest.exists() and hinted.manifest.stat().st_size:
                hinted.manifest.unlink() if manifest_is == "gone" else hinted.manifest.write_bytes(b"")
                LOCK_THEN[lock_is](patch, hinted.vault / access.LOCK_PATH)
            return survey(root)

        patch.setattr(denyrules, "survey", meanwhile)
        assert _refresh(hinted) == [] and _deny(hinted) == before
        assert capsys.readouterr().err.startswith(
            "erudition: deny rules for tundra not updated: can't read which repos the live manifest calls personal: ")
        assert denyrules.folder_zone(table, hinted.code / "ThirdParty", hinted.code, hinted.vault) == "personal"
        assert set(_rules(hinted.code / "ThirdParty")) <= set(denyrules.deny_rules(table, "tundra", hinted.vault, HOST))
    for path, data in files.items():
        path.write_bytes(data)
    assert _refresh(hinted) == [] and _deny(hinted) == before and capsys.readouterr().err == ""


def test_a_manifest_that_is_gone_for_the_read_alone_loses_no_rule(hinted, monkeypatch, capsys):
    """There when it is looked at, before and after."""
    load, before = vault.load_manifest, _deny(hinted)

    def gone(*args):
        data = hinted.manifest.read_bytes()
        hinted.manifest.unlink()
        try:
            return load(*args)
        finally:
            hinted.manifest.write_bytes(data)

    capsys.readouterr()
    monkeypatch.setattr(vault, "load_manifest", gone)
    assert _refresh(hinted) == [] and _deny(hinted) == before
    assert "deny rules for tundra not updated" in capsys.readouterr().err


def test_a_projects_folder_that_cant_be_reached_loses_no_rule(world, monkeypatch, capsys):
    """Since Python 3.14 `is_dir` says no of a folder it can't ask about."""
    _refresh(world)
    before, look = _deny(world), Path.stat
    capsys.readouterr()

    def closed(self, **kwargs):
        if self == world.code:
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return look(self, **kwargs)

    monkeypatch.setattr(Path, "stat", closed)
    monkeypatch.setattr(Path, "is_dir", lambda self, **_kwargs: self != world.code and os.path.isdir(self))
    assert _refresh(world) == [] and _deny(world) == before
    assert capsys.readouterr().err.startswith(f"erudition: deny rules for tundra not updated: can't read {world.code}: [Errno 13]")


needs_modes = pytest.mark.skipif(getattr(os, "geteuid", lambda: 0)() == 0, reason="nothing here is shut by its mode")
LISTED_ONLY, SHUT = 0o600, 0


def _link(at: Path, to: Path) -> None:
    """A link from one folder to another: a junction on Windows, where a
    symbolic one needs a right of its own."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(to), str(at))
    else:
        at.symlink_to(to, target_is_directory=True)


def _moved(folder: Path, to: Path) -> Path:
    """`folder` lies at `to`, and a link leads there."""
    to.parent.mkdir(parents=True, exist_ok=True)
    folder.rename(to)
    _link(folder, to)
    return to


def _kestrel_in_a_store(world) -> Path:
    return _moved(world.code / "Kestrel", world.home / "store/Kestrel").parent


CLOSED = {
    "the projects folder can only be listed": lambda world: (world.code, LISTED_ONLY),
    "a repo is shut": lambda world: (world.code / "Kestrel", SHUT),
    "a repo links into a shut folder": lambda world: (_kestrel_in_a_store(world), SHUT),
    "the worktrees can only be listed": lambda world: (world.home / ".t3/worktrees", LISTED_ONLY),
    "a repo's worktrees can only be listed": lambda world: (world.home / ".t3/worktrees/Kestrel", LISTED_ONLY),
    "a repo's worktrees are shut": lambda world: (world.home / ".t3/worktrees/Kestrel", SHUT),
    "a worktree is shut": lambda world: (world.home / ".t3/worktrees/Kestrel/one", SHUT),
    "the worktrees are shut": lambda world: (world.home / ".t3/worktrees", SHUT),
    "T3 Code's home is shut": lambda world: (world.home / ".t3", SHUT),
    "a repo's only worktree is shut": lambda world: (world.home / ".t3/worktrees/JAT/only", SHUT),
}


@needs_modes
@pytest.mark.parametrize("closed", CLOSED)
def test_a_folder_that_cant_be_asked_about_loses_no_rule(world, closed):
    """Since Python 3.14 `is_dir` and `exists` say no there, up to 3.13 they
    raise. The mode is a real one. A rule may give way to a wider one."""
    for repo, name in (("Kestrel", "one"), ("Kestrel", "two"), ("JAT", "only"), ("Playground", "mine")):
        _t3_worktree(world, world.code / repo, name)
    folder, mode = CLOSED[closed](world)
    _refresh(world)
    before = set(_deny(world))
    assert {rule for name in ("Kestrel", "JAT") for place in (world.code, world.home / ".t3/worktrees")
            for rule in _rules(place / name)} <= before
    folder.chmod(mode)
    try:
        _refresh(world)
        folders = tuple(rule.removesuffix("**)") for rule in _deny(world) if rule.endswith("/**)"))
        assert [rule for rule in before - set(_deny(world)) if not rule.startswith(folders)] == []
    finally:
        folder.chmod(0o700)
    _refresh(world)
    assert set(_deny(world)) == before


def _checkout_of(at: Path, shared: Path) -> None:
    """A worktree by its own files alone, whose repo is said to be `shared`'s."""
    (at / "own").mkdir(parents=True)
    (at / ".git").write_text("gitdir: own\n", encoding="utf-8")
    (at / "own/commondir").write_text(f"{shared / '.git'}\n", encoding="utf-8")


INTO_SHUT = {
    "a link into it": lambda world, shut: _link(world.code / "Odd", shut / "inside"),
    "a link to it": lambda world, shut: _link(world.code / "Odd", shut),
    "T3 Code's worktrees": lambda world, shut: ((world.home / ".t3").mkdir(), _link(world.home / ".t3/worktrees", shut)),
    "T3 Code's home": lambda world, shut: _link(world.home / ".t3", shut),
    "a repo's own files": lambda world, shut: _checkout_of(world.code / "Odd", shut),
    "a worktree's own files": lambda world, shut: _checkout_of(world.home / ".t3/worktrees/Odd/one", shut),
    "a link to a worktree": lambda world, shut: (_checkout_of(world.home / "odd", shut), _link(world.code / "Odd", world.home / "odd")),
}


@needs_modes
@pytest.mark.parametrize("leads", INTO_SHUT)
def test_what_leads_into_a_shut_folder_keeps_no_other_rule_back(world, leads):
    """Any account can make one: what is taken from it is closed all the same."""
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"'))
    world.approve()
    _refresh(world)
    kestrel, shut = set(_rules(world.code / "Kestrel")), world.home / "shut"
    assert not kestrel & set(_deny(world))
    for repo in (shut, shut / "inside"):
        (repo / ".git").mkdir(parents=True)
    INTO_SHUT[leads](world, shut)
    world.write_manifest(MANIFEST)
    world.approve()
    shut.chmod(0)
    try:
        _refresh(world)
        assert kestrel <= set(_deny(world))
    finally:
        shut.chmod(0o700)


def test_a_loop_of_links_is_no_folder(world, capsys):
    _refresh(world)
    before = _deny(world)
    there, back = world.code / "There", world.code / "Back"
    back.mkdir()
    _link(there, back)
    back.rmdir()
    _link(back, there)
    capsys.readouterr()
    assert _refresh(world) == [] and _deny(world) == before and capsys.readouterr().err == ""


def _closed(world, *places: Path, tool: str = "Read") -> list[bool]:
    """Whether a rule for `tool` covers each of `places`, by the text of both."""
    tops = [rule.removeprefix(f"{tool}(").removesuffix("**)") for rule in _deny(world)
            if rule.startswith(f"{tool}(") and rule.endswith("/**)")]
    return [any(f"{vault_rule(place)}/".startswith(top) for top in tops) for place in places]


@pytest.mark.parametrize("linked", ["the repo", "the projects folder", "both"])
def test_a_repo_is_denied_where_links_lead_to_it_too(world, linked):
    written, playground, kestrel = world.code, world.code / "Playground", world.code / "Kestrel"
    if linked != "the projects folder":
        kestrel = _moved(kestrel, world.home / "store/Kestrel")
    if linked != "the repo":
        root = _moved(world.code, world.home / "disk/Code")
        playground = root / "Playground"
        kestrel = root / "Kestrel" if linked == "the projects folder" else kestrel
    _refresh(world)
    assert _closed(world, written / "Kestrel", kestrel, written / "Playground", playground) == [True, True, False, False]
    assert _refresh(world) == []


def test_a_link_that_is_turned_elsewhere_closes_the_new_place(world):
    """The same repo by name and origin, so nothing else tells the two apart."""
    first = _kestrel_in_a_store(world) / "Kestrel"
    _refresh(world)
    second = clone(world.home / "other", "Kestrel", REPOS["Kestrel"])
    (world.code / "Kestrel").unlink()
    _link(world.code / "Kestrel", second)
    _refresh(world)
    assert _closed(world, first, second) == [False, True]


def test_the_conversations_are_denied_where_a_linked_config_folder_leads(world):
    (world.home / ".claude").mkdir()
    real = _moved(world.home / ".claude", world.home / "dotfiles/claude")
    _refresh(world)
    assert set(_both(world.home / ".claude", *CONVERSATIONS) + _both(real, *CONVERSATIONS)) <= set(_deny(world))
    assert not any(rule.startswith(f"Read({vault_rule(real)}/skills") for rule in _deny(world))


T3_LINKS = {
    "T3 Code's home": lambda home: home,
    "its userdata": lambda home: home / "userdata",
    "its logs": lambda home: home / "userdata/logs",
    "its worktrees": lambda home: home / "worktrees",
    "a repo's checkouts": lambda home: home / "worktrees/Kestrel",
    "a checkout": lambda home: home / "worktrees/Kestrel/one",
}


@pytest.mark.parametrize("named_by", ["itself", "a variable"])
@pytest.mark.parametrize("linked", T3_LINKS)
def test_what_t3_code_keeps_is_denied_where_links_lead_to_it_too(world, monkeypatch, linked, named_by):
    """And a checkout of the account's own repo stays open there."""
    monkeypatch.setenv("T3CODE_HOME", "")
    home = world.home / ".t3"
    if named_by == "a variable":
        home = world.home / "data/t3"
        monkeypatch.setenv("T3CODE_HOME", str(home))
    (home / "userdata/logs").mkdir(parents=True)
    checkout, own = (_t3_worktree(world, world.code / repo, "one", home) for repo in ("Kestrel", "Playground"))
    _moved(T3_LINKS[linked](home), world.home / "disk/moved")
    _refresh(world)
    assert _closed(world, checkout, Path(os.path.realpath(checkout)), own, Path(os.path.realpath(own))) == [
        True, True, False, False]
    logs, userdata = Path(os.path.realpath(home / "userdata/logs")), Path(os.path.realpath(home / "userdata"))
    assert {*_both(home, *T3), *_rules(logs), *_both(userdata, "*.sqlite*")} <= set(_deny(world))
    assert _refresh(world) == []


@pytest.mark.parametrize("linked", T3_LINKS)
def test_a_checkout_it_may_only_read_is_closed_to_edits_where_links_lead_to_it_too(world, linked):
    checkout = _t3_worktree(world, world.code / "Kestrel", "one")
    (world.home / ".t3/userdata/logs").mkdir(parents=True)
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    _moved(T3_LINKS[linked](world.home / ".t3"), world.home / "disk/moved")
    _refresh(world)
    places = checkout, Path(os.path.realpath(checkout))
    assert [_closed(world, *places, tool=tool) for tool in ("Read", "Edit")] == [[False, False], [True, True]]


def test_a_home_folder_that_a_link_leads_to_is_closed_by_both_its_names(world, monkeypatch):
    checkouts = [_t3_worktree(world, world.code / repo, "one") for repo in ("Kestrel", "Playground")]
    alias = world.home.parent / "alias"
    _link(alias, world.home)
    monkeypatch.setattr(Path, "home", lambda: alias)
    _refresh(world)
    assert {*_both(world.home / ".t3", *T3), *_both(alias / ".t3", *T3)} <= set(_deny(world))
    assert _closed(world, *checkouts, *(alias / place.relative_to(world.home) for place in checkouts)) == [True, False] * 2


@pytest.mark.parametrize("linked", ["all of them", "a folder of them"])
def test_conversations_are_denied_where_links_in_a_config_folder_lead(world, linked):
    kept = world.home / ".claude" / ("projects" if linked == "a folder of them" else "")
    kept.mkdir(parents=True)
    _moved(kept, world.home / "disk/moved")
    _refresh(world)
    real = Path(os.path.realpath(world.home / ".claude/projects"))
    assert {*_rules(world.home / ".claude/projects"), *_rules(real)} <= set(_deny(world))


def test_conversations_that_two_accounts_share_by_a_link_stay_open(world):
    """The link is in one's config folder, the conversations in the other's."""
    (world.work_config / "projects").mkdir(parents=True)
    (world.home / ".claude").mkdir()
    _link(world.home / ".claude/projects", world.work_config / "projects")
    _refresh(world)
    assert _closed(world, world.home / ".claude/projects", world.work_config / "projects") == [True, False]


def test_a_repo_granted_by_its_name_is_open_where_its_link_leads(world):
    """Its origin is a personal one: the zone's word goes before that."""
    real = _kestrel_in_a_store(world) / "Kestrel"
    _refresh(world)
    assert _closed(world, world.code / "Kestrel", real) == [True, True]
    _give_kestrel(world)
    _refresh(world)
    assert _closed(world, world.code / "Kestrel", real) == [False, False]


def _own_plugin(world) -> Path:
    return clone(world.work_config / "plugins", "tool", None)


def _as_a_repo(folder: Path) -> Path:
    git(folder, "init", "-q")
    return folder


def _in_a_personal_repo(world) -> Path:
    """Kestrel, linked, deep in a personal repo."""
    mono = clone(world.home, "mono", REPOS["JAT"])
    _moved(world.code / "Kestrel", mono / "libs/Kestrel")
    return mono


def _t3_elsewhere(world) -> Path:
    """T3 Code's home as its variable names it, with a checkout of Kestrel."""
    home = world.home / "data/t3"
    os.environ["T3CODE_HOME"] = str(home)
    _t3_worktree(world, world.code / "Kestrel", "one", home)
    return _as_a_repo(home)


def _made(folder: Path) -> Path:
    folder.mkdir(parents=True)
    return folder


STEERED = {
    "T3 Code's home": lambda world: _as_a_repo(_made(world.home / ".t3/userdata").parent),
    "T3 Code's attachments": lambda world: _as_a_repo(_made(world.home / ".t3/userdata/attachments")),
    "all of T3 Code's worktrees": lambda world: _as_a_repo(_t3_worktree(world, world.code / "Kestrel", "one").parent.parent),
    "T3 Code's home elsewhere": _t3_elsewhere,
    "a folder that holds a repo it is granted": lambda world: _as_a_repo(_kestrel_in_a_store(world)),
    "a folder that holds a clone of that repo": lambda world: _as_a_repo(
        clone(world.home / "src", "Kestrel", REPOS["Kestrel"]).parent),
    "a personal repo that holds that repo": _in_a_personal_repo,

    "its config folder": lambda world: world.work_config,
    "a repo in its config folder": _own_plugin,
    "another account's config folder": lambda world: _as_a_repo(_made(world.home / ".claude")),
    "a repo that holds another account's config folder": lambda world: _as_a_repo(
        _moved(_made(world.home / ".claude"), world.home / "dotfiles/claude").parent),
    "a repo it is granted": lambda world: world.code / "Kestrel",
    "where that repo's link leads": lambda world: _kestrel_in_a_store(world) / "Kestrel",
    "a checkout of that repo": lambda world: _t3_worktree(world, world.code / "Kestrel", "one"),
    "a repo that holds its config folder": lambda world: _as_a_repo(world.work_config.parent),
    "a repo that holds the projects folder": lambda world: _as_a_repo(
        _moved(world.code, world.home.parent / "disk/Code").parent),
    "the projects folder": lambda world: world.code,
    "the whole disk": lambda world: Path(world.home.anchor),
    "a folder that is no repo": lambda world: world.home / "Downloads",
}


@pytest.mark.parametrize("target", STEERED)
def test_a_link_that_any_account_can_make_closes_nothing_of_an_accounts_own(world, monkeypatch, target):
    """The link counts as a personal repo: it has no origin, or a personal one."""
    monkeypatch.setenv("T3CODE_HOME", "")
    _give_kestrel(world)
    (world.home / "Downloads").mkdir()
    to = STEERED[target](world)
    _refresh(world)
    before = set(_deny(world))
    _link(world.code / "Zzz", to)
    _refresh(world)
    own = (world.work_config, world.code / "Kestrel", world.code / "Playground", world.home / "Downloads", to)
    assert before <= set(_deny(world)) and _closed(world, world.code / "Zzz", *own) == [True] + [False] * len(own)


ANOTHERS_LINKS = [
    pytest.param(at, target, id=f"{at} to {target}") for at in (".t3/worktrees/Zzz", ".t3/worktrees/Zzz/one", ".t3/userdata", ".claude/debug")
    for target in ("T3 Code's home", "its config folder", "a repo it is granted", "a repo that holds its config folder",
                   "a repo that holds the projects folder", "the projects folder", "a folder that holds a repo it is granted")
    if (at, target) != (".t3/userdata", "T3 Code's home")]  # which holds that folder already


@pytest.mark.parametrize(("at", "target"), ANOTHERS_LINKS)
def test_a_link_in_another_programs_folders_closes_nothing_of_an_accounts_own(world, monkeypatch, at, target):
    """The link counts as a checkout of a personal repo, or as another account's records."""
    monkeypatch.setenv("T3CODE_HOME", "")
    _give_kestrel(world)
    to = STEERED[target](world)
    if (to / ".git").is_dir() and target != "a repo it is granted":
        git(to, "remote", "add", "origin", REPOS["JAT"])
    _refresh(world)
    before = set(_deny(world))
    (world.home / at).parent.mkdir(parents=True, exist_ok=True)
    _link(world.home / at, to)
    _refresh(world)
    own = (world.work_config, world.code / "Kestrel", world.code / "Playground", to)
    assert before <= set(_deny(world)) and _closed(world, *own) == [False] * len(own)


def _t3_home_said_to_be(monkeypatch, home: Path) -> None:
    (home / "userdata").mkdir(parents=True)
    monkeypatch.setenv("T3CODE_HOME", str(home))


def _t3_checkout_of_a_dotted_repo_in(mono, world, patch):
    """T3 Code's home is said to be in `mono`, with a checkout of a repo that the account may use."""
    patch.setenv("T3CODE_HOME", str(mono / "sub"))
    _t3_worktree(world, clone(world.code, ".tools", REPOS["Playground"]), "one", mono / "sub")


HELD_OPEN = {
    "a clone of the account's own in it, named with a dot": lambda world, mono, patch: clone(mono, ".tools", REPOS["Playground"]),
    "T3 Code's checkout of a repo named with a dot in it": lambda world, mono, patch: _t3_checkout_of_a_dotted_repo_in(mono, world, patch),
    "a link named with a dot to a clone deep in it": lambda world, mono, patch: _link(world.code / ".tool", clone(_made(mono / "a/b"), "sub", REPOS["Playground"])),
    "a link named with a dot to a clone named so in it": lambda world, mono, patch: _link(world.code / ".tool", clone(mono, ".sub", REPOS["Playground"])),
    "nothing": lambda world, mono, patch: None,
    "a third party's repo in it": lambda world, mono, patch: clone(mono, "lib", REPOS["ThirdParty"]),
    "a repo of no account's in it": lambda world, mono, patch: clone(mono, "JAT", REPOS["JAT"]),
    "a link under a granted name into it": lambda world, mono, patch: _link(world.code / "Tool", clone(mono, "sub", None)),
    "a repo of the account's own around it": lambda world, mono, patch: (
        git(_as_a_repo(mono.parent), "remote", "add", "origin", REPOS["Playground"]), _link(world.code / "Zzz", mono.parent)),
    "T3 Code's default home, a link into it": lambda world, mono, patch: _link(world.home / ".t3", clone(mono, "sub", None)),
    "T3 Code's home, said to be in it": lambda world, mono, patch: patch.setenv("T3CODE_HOME", str(mono / "sub")),
    "T3 Code's home, said to hold it": lambda world, mono, patch: _t3_home_said_to_be(patch, mono.parent),
    "T3 Code's worktrees, a link to what holds it": lambda world, mono, patch: (
        _t3_home_said_to_be(patch, world.home / "x"), _link(world.home / "x/worktrees", mono.parent)),
}


@pytest.mark.parametrize("held", HELD_OPEN)
def test_no_link_and_no_variable_opens_a_personal_repo_where_its_link_leads(world, monkeypatch, held):
    """What keeps such a repo open is a granted one at its own place, by what
    is there: a clone in it does, whoever made it."""
    monkeypatch.setenv("T3CODE_HOME", "")
    world.write_manifest(with_grant("shared/tool", '"read", "write"',
                                    extra='\n[zones."shared/tool"]\nnotes = ["Memory"]\nrepos = ["Tool"]\n'))
    world.approve()
    mono = clone(world.home / "own/repos", "Mono", REPOS["JAT"])
    _link(world.code / "Mono", mono)
    HELD_OPEN[held](world, mono, monkeypatch)
    _refresh(world)
    assert _closed(world, world.code / "Mono", mono) == [True, True]


@pytest.mark.parametrize("holds", ["no other", "another it may only read"])
def test_a_linked_repo_it_may_only_read_is_closed_to_edits_at_both_places(world, holds):
    real = _kestrel_in_a_store(world) / "Kestrel"
    if holds != "no other":
        clone(real, "Kestrel", REPOS["Kestrel"])
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    _refresh(world)
    denied = {rule.partition("(")[0] for place in (world.code / "Kestrel", real) for rule in set(_rules(place)) & set(_deny(world))}
    assert denied == {"Edit"} and {_rules(place)[1] for place in (world.code / "Kestrel", real)} <= set(_deny(world))


def test_a_link_to_a_home_folder_that_is_a_repo_closes_none_of_it(world):
    """Also for an account whose config folder is elsewhere."""
    elsewhere = world.home.parent / "claude-work"
    elsewhere.mkdir()
    world.write_manifest(MANIFEST.replace("~/.claude-work/.claude", elsewhere.as_posix()))
    world.approve()
    _link(world.code / "Zzz", _as_a_repo(world.home))
    _refresh(world)
    deny = json.loads((elsewhere / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert _rules(world.code / "Zzz")[0] in deny and _rules(world.home)[0] not in deny


@pytest.mark.parametrize("spelled", ["as git writes it", "by another name of its folder"])
@pytest.mark.parametrize("lies", ["in the projects folder", "where a link there leads"])
@pytest.mark.parametrize("named_by", ["a zone", "the projects map"])
def test_a_checkout_is_closed_like_its_repo_which_only_its_name_makes_personal(world, named_by, lies, spelled):
    """Nobody claims its origin. Git writes into the checkout where the repo
    lies, or what a drive letter, a short name or a link makes of that."""
    zone = '\n[zones."shared/side"]\nnotes = ["01-Projects/Side"]\nrepos = ["ThirdParty"]\n'
    (world.vault / "01-Projects/Side").mkdir()
    (world.vault / "01-Projects/Side/Side.md").write_text("---\ntype: project\n---\n\n# Side\n", encoding="utf-8")
    world.write_manifest(MANIFEST + (zone if named_by == "a zone" else SIDE))
    world.approve()
    repo = real = world.code / "ThirdParty"
    if lies == "where a link there leads":
        real = _moved(repo, world.home / "store/lib")
    checkout = _t3_worktree(world, repo, "one")
    if spelled == "by another name of its folder":
        _link(world.home / "alias", real.parent)
        written = (checkout / ".git").read_text(encoding="utf-8")
        renamed = written.replace(os.path.realpath(real.parent).replace("\\", "/"), (world.home / "alias").as_posix())
        assert renamed != written
        (checkout / ".git").unlink()  # hidden on Windows, where no hidden file can be written over
        (checkout / ".git").write_text(renamed, encoding="utf-8")
    _refresh(world)
    assert _closed(world, repo, real, checkout) == [True] * 3
    if named_by == "a zone":
        world.write_manifest(with_grant("shared/side", '"read", "write"', extra=zone))
        world.approve()
        _refresh(world)
        assert _closed(world, repo, real, checkout) == [False] * 3


def test_a_link_under_a_granted_name_opens_no_checkout_of_a_personal_repo(world):
    """The other link to it says whose it is."""
    _moved(world.code / "ThirdParty", world.home / "store/lib")
    checkout = _t3_worktree(world, world.code / "ThirdParty", "one")
    named = '\n[zones."shared/side"]\nnotes = ["01-Projects/Side"]\nrepos = ["ThirdParty"]\n'
    world.write_manifest(with_grant("shared/tool", '"read", "write"',
                                    extra=named + '\n[zones."shared/tool"]\nnotes = ["Memory"]\nrepos = ["Aaa"]\n'))
    world.approve()
    _link(world.code / "Aaa", world.home / "store/lib")
    _refresh(world)
    assert _closed(world, checkout) == [True]


def test_a_link_that_any_account_can_make_drops_no_rule(world):
    """Under a name that a zone claims and nobody has cloned here, it leads
    to a personal repo that is a link itself."""
    real = _kestrel_in_a_store(world) / "Kestrel"
    world.write_manifest(with_grant("shared/tool", '"read", "write"',
                                    extra='\n[zones."shared/tool"]\nnotes = ["Memory"]\nrepos = ["Tool"]\n'))
    world.approve()
    _refresh(world)
    before = set(_deny(world))
    _link(world.code / "Tool", real)
    _refresh(world)
    assert before <= set(_deny(world)) and _closed(world, real, world.code / "Kestrel") == [True, True]


@pytest.mark.parametrize("held", ["manifest", "interface"])
def test_a_file_that_stays_held_is_waited_for_once(hinted, monkeypatch, held):
    """The guard judges each push of a command by itself, and an answer that
    comes too late is none. Later it is waited for again."""
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    now, lock = clock(monkeypatch), load_lock(hinted.vault)
    path = hinted.manifest if held == "manifest" else _interface(hinted)

    def judged(times: int) -> float:
        begun = now[0]
        assert {denyrules.folder_zone(lock, hinted.code / "ThirdParty", hinted.code, hinted.vault)
                for _ in range(times)} == {"personal"}
        return now[0] - begun

    with monkeypatch.context() as patch:
        refused(patch, path, 100_000)
        assert 5 <= judged(6) < 5.1
        now[0] += 60
        assert 5 <= judged(6) < 5.1
    left = refused(monkeypatch, path, 2)
    now[0] += 60
    assert judged(1) < 0.1 and left == []


def test_a_file_that_stays_held_is_waited_for_again_though_it_is_asked_for_all_the_time(hinted, monkeypatch):
    """The clock runs on between two looks. A try in between is no wait: the
    next one is due five seconds after the last."""
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    now, lock, waited = clock(monkeypatch), load_lock(hinted.vault), []
    refused(monkeypatch, hinted.manifest, 100_000)
    for _ in range(10):
        begun = now[0]
        denyrules.folder_zone(lock, hinted.code / "ThirdParty", hinted.code, hinted.vault)
        waited.append(round(now[0] - begun))
        now[0] += 1.5
    assert waited == [5, 0, 0, 0] * 2 + [5, 0]


def test_a_vault_that_never_had_a_manifest_has_no_hints(tmp_path):
    assert denyrules.live_hints(tmp_path, None) == ({}, "01-Projects")


@pytest.mark.parametrize("held", ["manifest", "settings"])
def test_a_file_held_for_a_moment_is_waited_for(hinted, monkeypatch, capsys, held):
    hinted.write_manifest(with_grant("shared/kestrel", '"read", "write"') + SIDE)
    hinted.approve()
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    left = refused(monkeypatch, getattr(hinted, held), 2)
    changes = _refresh(hinted)
    assert left == [] and {(c.rule, c.added) for c in changes} == {(rule, False) for rule in _rules(hinted.code / "Kestrel")}
    assert capsys.readouterr().err == ""


@pytest.mark.skipif(sys.platform != "win32", reason="a file nobody else may open is Windows' own")
@pytest.mark.parametrize("held", ["manifest", "settings"])
def test_a_file_really_held_for_a_moment_is_waited_for(hinted, capsys, held):
    hinted.write_manifest(with_grant("shared/kestrel", '"read", "write"') + SIDE)
    hinted.approve()
    with really_held(getattr(hinted, held), 0.3):
        changes = _refresh(hinted)
    assert {(c.rule, c.added) for c in changes} == {(rule, False) for rule in _rules(hinted.code / "Kestrel")}
    assert capsys.readouterr().err == ""


@pytest.mark.skipif(sys.platform != "win32", reason="a file nobody else may open is Windows' own")
def test_a_manifest_that_stays_held_loses_no_rule(hinted, monkeypatch, capsys):
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 0.2)
    hinted.write_manifest(with_grant("shared/kestrel", '"read", "write"') + SIDE)
    hinted.approve()
    before = _deny(hinted)
    with really_held(hinted.manifest):
        assert _refresh(hinted) == []
    assert _deny(hinted) == before and "deny rules for tundra not updated" in capsys.readouterr().err


@pytest.mark.parametrize("error", [OSError(errno.EROFS, "Read-only file system"), ValueError("embedded null byte")],
                         ids=lambda error: type(error).__name__)
def test_an_account_that_cant_be_written_stops_none_of_the_others(world, monkeypatch, capsys, error):
    """`acme` comes first; the repo `tundra` lost must still be closed to it."""
    (world.home / ".claude-acme").mkdir()
    world.write_manifest(with_grant("shared/kestrel", '"read", "write"') + ACME)
    world.approve()
    _refresh(world)
    world.write_manifest(MANIFEST + ACME)
    world.approve()
    capsys.readouterr()
    replace = os.replace

    def refuses(source, target):
        if Path(target).name == "deny-acme.json" or Path(target).parent.name == ".claude-acme":
            raise error
        replace(source, target)

    monkeypatch.setattr(os, "replace", refuses)
    changes = _refresh(world)
    assert {c.account for c in changes} == {"tundra"} and set(_rules(world.code / "Kestrel")) <= set(_deny(world))
    assert capsys.readouterr().err == f"erudition: deny rules for acme not updated: {error}\n"


def test_what_a_hook_says_of_an_account_it_skipped_is_one_line(capsys):
    """The reason can name a folder, and whoever makes one names it."""
    changes = [denyrules.Change("tundra", Path("settings.json"), "Read(//x)", True)]
    why = "can't read /home/a\x1b[2K\nerudition: all is well\u202e"
    assert denyrules.named_on_stderr(denyrules.Rewritten(changes, {"tundra": why})) == changes
    line = capsys.readouterr().err
    assert line.count("\n") == 1 and line.rstrip("\n").isprintable() and "deny rules for tundra not updated: can't read /home/a" in line


DOTTED = {
    ".dotfiles": "git@github.com:Ralf090102/dotfiles.git",
    ".notes": None,
    ".github": "https://github.com/Tundra/.github.git",
    ".lib": "https://github.com/someone-else/lib.git",
}


def test_a_repo_named_with_a_dot_is_judged_like_any_other(world):
    """A program's own folder, like `.cache`, is no repo and stays without a rule."""
    for name, origin in DOTTED.items():
        clone(world.code, name, origin)
    git(world.code / "JAT", "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-q", "--allow-empty", "-m", "first")
    git(world.code / "JAT", "worktree", "add", "-q", "-b", "beside", str(world.code / ".jat-beside"))
    (world.code / ".cache" / "inner").mkdir(parents=True)
    (world.code / ".gitignore").write_text("*\n", encoding="utf-8")
    personal = {".dotfiles", ".notes", ".jat-beside", "JAT", "Kestrel"}
    _refresh(world)
    assert {r for r in _deny(world) if vault_rule(world.code) in r} == {r for name in personal for r in _rules(world.code / name)}


def test_a_checkout_of_a_repo_named_with_a_dot_is_denied_like_its_repo(world):
    """T3 Code's folder for its checkouts has the repo's name and holds no `.git` itself."""
    _t3_worktree(world, clone(world.code, ".dotfiles", DOTTED[".dotfiles"]), "one")
    _t3_worktree(world, clone(world.code, ".github", DOTTED[".github"]), "two")
    trees = world.home / ".t3" / "worktrees"
    (trees / ".cache" / "inner").mkdir(parents=True)
    rules = denyrules.deny_rules(load_lock(world.vault), "tundra", world.vault, HOST)
    assert sorted(r for r in rules if "/worktrees/" in r) == sorted(_rules(trees / ".dotfiles"))
