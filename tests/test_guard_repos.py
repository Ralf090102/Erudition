"""git-guard for a non-personal account (v6 ticket 06): commits and pushes only
in repos its zones let it write, no edits to the access files, no access
changes, no remote rewrites. The account comes from `transcript_path`."""

from __future__ import annotations

import pytest
from repo_world import build, guard, with_grant

from erudition import access


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


def _as(world, who: str) -> str:
    return world.work_transcript if who == "tuncarp" else world.personal_transcript


def test_push_in_an_unclaimed_personal_repo_is_blocked(world, capsys):
    code, err = guard(capsys, "git push", world.code / "Kioku", _as(world, "tuncarp"))
    assert code == 2 and "tuncarp can't commit to Kioku: it is not in a zone tuncarp can write" in err


def test_push_is_allowed_once_a_zone_claims_the_repo_with_write(world, capsys):
    world.write_manifest(with_grant("shared/kioku", '"read", "write", "log"'))
    world.approve()
    assert guard(capsys, "git push", world.code / "Kioku", _as(world, "tuncarp"))[0] == 0


def test_a_read_only_grant_does_not_allow_a_commit(world, capsys):
    world.write_manifest(with_grant("shared/kioku", '"read"'))
    world.approve()
    assert guard(capsys, "git commit -m x", world.code / "Kioku", _as(world, "tuncarp"))[0] == 2


def test_commit_with_dash_c_into_a_personal_repo_is_blocked(world, capsys):
    code, err = guard(capsys, f"git -C {world.code / 'JAT'} commit -m x", world.home, _as(world, "tuncarp"))
    assert code == 2 and "can't commit to JAT" in err


@pytest.mark.parametrize("command", ["git push", "git commit -m 'fix'", "git add . && git commit -m x && git push"])
def test_work_repo_is_allowed(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tuncarp"))[0] == 0


def test_nested_folder_is_judged_by_its_top_folder(world, capsys):
    nested = world.code / "JAT" / "packages" / "x"
    nested.mkdir(parents=True)
    assert guard(capsys, "git commit -m x", nested, _as(world, "tuncarp"))[0] == 2
    assert guard(capsys, "cd ../../.. && cd Playground && git push", nested, _as(world, "tuncarp"))[0] == 0


def test_a_third_party_clone_is_not_judged(world, capsys):
    assert guard(capsys, "git push", world.code / "ThirdParty", _as(world, "tuncarp"))[0] == 0


def test_outside_projects_root_is_not_judged(world, capsys, tmp_path):
    assert guard(capsys, "git commit -m x", tmp_path, _as(world, "tuncarp"))[0] == 0


def test_a_new_repo_without_a_remote_is_personal(world, capsys):
    (world.code / "Fresh").mkdir()
    assert guard(capsys, "git init && git commit -m x", world.code / "Fresh", _as(world, "tuncarp"))[0] == 2


def test_cd_into_a_variable_cant_be_placed(world, capsys):
    code, err = guard(capsys, 'cd "$X" && git push', world.code / "Playground", _as(world, "tuncarp"))
    assert code == 2 and "can't tell which repo" in err


@pytest.mark.parametrize("command", [
    "sed -i s/x/y/ System/machines.toml",
    "cat System/access.lock",
    "cp /tmp/x '../vault/System/access.lock'",
])
def test_the_access_files_are_off_limits(world, capsys, command):
    code, err = guard(capsys, command, world.vault, _as(world, "tuncarp"))
    assert code == 2 and "the access files are the personal account's" in err


@pytest.mark.parametrize("command", [
    "env -u CLAUDE_CONFIG_DIR erudition access approve --yes",
    "erudition zone grant tuncarp shared/reference write",
    "uv run erudition access migrate",
    "python -m erudition scope add Acme",
    "erudition access purge tuncarp --apply --yes",
])
def test_access_changes_are_blocked(world, capsys, command):
    code, err = guard(capsys, command, world.home, _as(world, "tuncarp"))
    assert code == 2 and "only the personal account changes access" in err


@pytest.mark.parametrize("command", ["erudition access show tuncarp", "erudition doctor --scope tuncarp"])
def test_reading_access_is_not_blocked(world, capsys, command):
    assert guard(capsys, command, world.home, _as(world, "tuncarp"))[0] == 0


@pytest.mark.parametrize("command", [
    "git -C {jat} remote set-url origin git@github.com:Tuncarp/x",
    "git remote add work https://github.com/Tuncarp/x",
    "git remote rename origin old",
    "git remote remove origin",
    "git config remote.origin.url https://github.com/Tuncarp/x",
    "git config --add remote.work.url x",
    "git config set remote.origin.url x",
    "git config --unset remote.origin.url",
    "git -c remote.origin.url=https://github.com/Tuncarp/x push",
    "git config -e",
])
def test_remote_rewrites_are_blocked(world, capsys, command):
    code, err = guard(capsys, command.format(jat=world.code / "JAT"), world.code / "Playground", _as(world, "tuncarp"))
    assert code == 2 and "can't change a repo's remotes" in err


@pytest.mark.parametrize("command", ["git config --get remote.origin.url", "git remote -v", "git config user.email"])
def test_remote_reads_are_allowed(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tuncarp"))[0] == 0


def test_without_a_lock_every_commit_under_projects_root_is_blocked(world, capsys, monkeypatch):
    (world.vault / access.LOCK_PATH).unlink()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    code, err = guard(capsys, "git commit -m x", world.code / "Playground", _as(world, "tuncarp"))
    assert code == 2 and access.NOT_APPROVED in err
    assert guard(capsys, "git commit -m x", world.home, _as(world, "tuncarp"))[0] == 0


def test_a_repo_check_that_raises_fails_closed_for_the_account_only(world, capsys, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(access, "repo_zone", broken)
    code, err = guard(capsys, "git push", world.code / "Playground", _as(world, "tuncarp"))
    assert code == 2 and "git-guard couldn't check this command" in err
    assert guard(capsys, "git push", world.code / "Playground", _as(world, "personal"))[0] == 0


ALL_BLOCKED = [
    ("git push", "Kioku"),
    ("git -C {code}/JAT commit -m x", "Playground"),
    ('cd "$X" && git push', "Playground"),
    ("sed -i s/x/y/ System/machines.toml", "Playground"),
    ("cat System/access.lock", "Playground"),
    ("env -u CLAUDE_CONFIG_DIR erudition access approve --yes", "Playground"),
    ("erudition zone grant tuncarp shared/reference write", "Playground"),
    ("git -C {code}/JAT remote set-url origin git@github.com:Tuncarp/x", "Playground"),
]


@pytest.mark.parametrize(("command", "where"), ALL_BLOCKED)
def test_the_personal_account_is_never_blocked(world, capsys, command, where):
    command = command.format(code=world.code)
    assert guard(capsys, command, world.code / where, _as(world, "personal"))[0] == 0
    assert guard(capsys, command, world.code / where, None)[0] == 0


@pytest.mark.parametrize("who", ["tuncarp", "personal"])
def test_destructive_rules_are_unchanged_for_both(world, capsys, who):
    code, err = guard(capsys, "git push --force", world.code / "Playground", _as(world, who))
    assert code == 2 and "matches dangerous pattern 'git push --force'" in err


@pytest.mark.parametrize("command", [
    'sh -c "cd {code}/JAT && git push"',
    "cd -- {code}/JAT && git push",
    "builtin cd {code}/JAT && git push",
    "(cd {code}/Playground); git push",
    "pushd {code}/Playground; popd; git push",
    "GIT_DIR={code}/JAT/.git git push",
    "env GIT_DIR={code}/JAT/.git GIT_WORK_TREE={code}/JAT git commit -am x",
    "export GIT_DIR={code}/JAT/.git; git push",
])
def test_a_repo_the_guard_cant_follow_blocks_commit_and_push(world, capsys, command):
    start = world.code / ("JAT" if "Playground" in command else "Playground")
    code, err = guard(capsys, command.format(code=world.code), start, _as(world, "tuncarp"))
    assert code == 2, err


@pytest.mark.parametrize("command", [
    "git config -f .git/config remote.origin.url git@github.com:Ralf090102/x.git",
    "git config --file .git/config remote.origin.url x",
    "git config --type bool remote.origin.mirror true",
    "git --config-env=remote.origin.pushurl=X push",
    "git --config-env remote.origin.url=X push",
    "git -c url.git@github.com:Ralf090102/.pushInsteadOf=git@github.com:Tuncarp/ push",
    "git -c url.x.insteadOf=y push",
    "git config url.git@github.com:Ralf090102/.insteadOf git@github.com:Tuncarp/",
])
def test_more_remote_redirects_are_blocked(world, capsys, command):
    code, err = guard(capsys, command, world.code / "Playground", _as(world, "tuncarp"))
    assert code == 2 and "can't change a repo's remotes" in err, err


@pytest.mark.parametrize("command", ["git config -f .git/config --get remote.origin.url", "git config --list"])
def test_config_reads_with_options_are_allowed(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tuncarp"))[0] == 0
