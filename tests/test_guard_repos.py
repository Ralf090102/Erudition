"""git-guard for a non-personal account (v6 ticket 06): commits and pushes only
in repos its zones let it write, no edits to the access files, no access
changes, no remote rewrites. The account comes from `transcript_path`."""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest
from repo_world import build, clone, git, guard, with_grant

from erudition import access
from erudition import guard as git_guard


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


def _as(world, who: str) -> str:
    return world.work_transcript if who == "tundra" else world.personal_transcript


def test_push_in_an_unclaimed_personal_repo_is_blocked(world, capsys):
    code, err = guard(capsys, "git push", world.code / "Kestrel", _as(world, "tundra"))
    assert code == 2 and "tundra can't commit to Kestrel: it is not in a zone tundra can write" in err


def test_push_is_allowed_once_a_zone_claims_the_repo_with_write(world, capsys):
    world.write_manifest(with_grant("shared/kestrel", '"read", "write", "log"'))
    world.approve()
    assert guard(capsys, "git push", world.code / "Kestrel", _as(world, "tundra"))[0] == 0


def test_a_read_only_grant_does_not_allow_a_commit(world, capsys):
    world.write_manifest(with_grant("shared/kestrel", '"read"'))
    world.approve()
    assert guard(capsys, "git commit -m x", world.code / "Kestrel", _as(world, "tundra"))[0] == 2


def test_commit_with_dash_c_into_a_personal_repo_is_blocked(world, capsys):
    code, err = guard(capsys, f"git -C {(world.code / 'JAT').as_posix()} commit -m x", world.home,
                      _as(world, "tundra"))
    assert code == 2 and "can't commit to JAT" in err


@pytest.mark.parametrize("command", ["git push", "git commit -m 'fix'", "git add . && git commit -m x && git push"])
def test_work_repo_is_allowed(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tundra"))[0] == 0


def test_nested_folder_is_judged_by_its_top_folder(world, capsys):
    nested = world.code / "JAT" / "packages" / "x"
    nested.mkdir(parents=True)
    assert guard(capsys, "git commit -m x", nested, _as(world, "tundra"))[0] == 2
    assert guard(capsys, "cd ../../.. && cd Playground && git push", nested, _as(world, "tundra"))[0] == 0


def test_a_third_party_clone_is_not_judged(world, capsys):
    assert guard(capsys, "git push", world.code / "ThirdParty", _as(world, "tundra"))[0] == 0


def test_outside_projects_root_is_not_judged(world, capsys, tmp_path):
    assert guard(capsys, "git commit -m x", tmp_path, _as(world, "tundra"))[0] == 0


def test_a_new_repo_without_a_remote_is_personal(world, capsys):
    (world.code / "Fresh").mkdir()
    assert guard(capsys, "git init && git commit -m x", world.code / "Fresh", _as(world, "tundra"))[0] == 2


def test_cd_into_a_variable_cant_be_placed(world, capsys):
    code, err = guard(capsys, 'cd "$X" && git push', world.code / "Playground", _as(world, "tundra"))
    assert code == 2 and "can't tell which repo" in err


@pytest.mark.parametrize("command", [
    "sed -i s/x/y/ System/machines.toml",
    "cat System/access.lock",
    "cp /tmp/x '../vault/System/access.lock'",
])
def test_the_access_files_are_off_limits(world, capsys, command):
    code, err = guard(capsys, command, world.vault, _as(world, "tundra"))
    assert code == 2 and "the access files are the personal account's" in err


@pytest.mark.parametrize("command", [
    "env -u CLAUDE_CONFIG_DIR erudition access approve --yes",
    "erudition zone grant tundra shared/reference write",
    "uv run erudition access migrate",
    "python -m erudition scope add Acme",
    "erudition access purge tundra --apply --yes",
    "env -u CLAUDE_CONFIG_DIR erudition access suggest shared/alpha",
    "env -u CLAUDE_CONFIG_DIR erudition access show acme",
    "erudition access show tundra",
    "env -u CLAUDE_CONFIG_DIR erudition scope show acme",
    "env -u CLAUDE_CONFIG_DIR python -m erudition scope show acme",
    "env -u CLAUDE_CONFIG_DIR erudition access export shared/alpha /tmp/out",
    "env -u CLAUDE_CONFIG_DIR erudition scope export acme /tmp/out",
])
def test_access_changes_are_blocked(world, capsys, command):
    code, err = guard(capsys, command, world.home, _as(world, "tundra"))
    assert code == 2 and "only the personal account changes access" in err


@pytest.mark.parametrize("command", ["erudition access --help", "erudition doctor --scope tundra"])
def test_reading_access_is_not_blocked(world, capsys, command):
    assert guard(capsys, command, world.home, _as(world, "tundra"))[0] == 0


@pytest.mark.parametrize("command", [
    "git -C {jat} remote set-url origin git@github.com:Tundra/x",
    "git remote add work https://github.com/Tundra/x",
    "git remote rename origin old",
    "git remote remove origin",
    "git config remote.origin.url https://github.com/Tundra/x",
    "git config --add remote.work.url x",
    "git config set remote.origin.url x",
    "git config --unset remote.origin.url",
    "git -c remote.origin.url=https://github.com/Tundra/x push",
    "git config -e",
])
def test_remote_rewrites_are_blocked(world, capsys, command):
    code, err = guard(capsys, command.format(jat=world.code / "JAT"), world.code / "Playground", _as(world, "tundra"))
    assert code == 2 and "can't change a repo's remotes" in err


@pytest.mark.parametrize("command", ["git config --get remote.origin.url", "git remote -v", "git config user.email"])
def test_remote_reads_are_allowed(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tundra"))[0] == 0


def test_without_a_lock_every_commit_under_projects_root_is_blocked(world, capsys, monkeypatch):
    (world.vault / access.LOCK_PATH).unlink()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    code, err = guard(capsys, "git commit -m x", world.code / "Playground", _as(world, "tundra"))
    assert code == 2 and access.NOT_APPROVED in err
    assert guard(capsys, "git commit -m x", world.home, _as(world, "tundra"))[0] == 0


def test_a_repo_check_that_raises_fails_closed_for_the_account_only(world, capsys, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(access, "repo_zone", broken)
    code, err = guard(capsys, "git push", world.code / "Playground", _as(world, "tundra"))
    assert code == 2 and "git-guard couldn't check this command" in err
    assert guard(capsys, "git push", world.code / "Playground", _as(world, "personal"))[0] == 0


ALL_BLOCKED = [
    ("git push", "Kestrel"),
    ("git -C {code}/JAT commit -m x", "Playground"),
    ('cd "$X" && git push', "Playground"),
    ("sed -i s/x/y/ System/machines.toml", "Playground"),
    ("cat System/access.lock", "Playground"),
    ("env -u CLAUDE_CONFIG_DIR erudition access approve --yes", "Playground"),
    ("erudition zone grant tundra shared/reference write", "Playground"),
    ("git -C {code}/JAT remote set-url origin git@github.com:Tundra/x", "Playground"),
]


@pytest.mark.parametrize(("command", "where"), ALL_BLOCKED)
def test_the_personal_account_is_never_blocked(world, capsys, command, where):
    command = command.format(code=world.code)
    assert guard(capsys, command, world.code / where, _as(world, "personal"))[0] == 0
    assert guard(capsys, command, world.code / where, None)[0] == 0


@pytest.mark.parametrize("who", ["tundra", "personal"])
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
    "env -C {code}/JAT git commit -am x",
    "env --chdir={code}/JAT git push",
    "git status; (cd {code}/JAT && git commit -m x)",
    "cd {code}/JAT && cd {code}/Playground && cd - && git commit -m x",
])
def test_a_repo_the_guard_cant_follow_blocks_commit_and_push(world, capsys, command):
    start = world.code / ("JAT" if "Playground" in command else "Playground")
    code, err = guard(capsys, command.format(code=world.code), start, _as(world, "tundra"))
    assert code == 2, err


@pytest.mark.parametrize("command", [
    "git config -f .git/config remote.origin.url git@github.com:Ralf090102/x.git",
    "git config --file .git/config remote.origin.url x",
    "git config --type bool remote.origin.mirror true",
    "git --config-env=remote.origin.pushurl=X push",
    "git --config-env remote.origin.url=X push",
    "git -c url.git@github.com:Ralf090102/.pushInsteadOf=git@github.com:Tundra/ push",
    "git -c url.x.insteadOf=y push",
    "git config url.git@github.com:Ralf090102/.insteadOf git@github.com:Tundra/",
])
def test_more_remote_redirects_are_blocked(world, capsys, command):
    code, err = guard(capsys, command, world.code / "Playground", _as(world, "tundra"))
    assert code == 2 and "can't change a repo's remotes" in err, err


@pytest.mark.parametrize("command", ["git config -f .git/config --get remote.origin.url", "git config --list"])
def test_config_reads_with_options_are_allowed(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tundra"))[0] == 0


def _git_bash(path: Path, prefix: str = "") -> str:
    """`path` as Git Bash (or, with `prefix="/cygdrive"`, Cygwin) writes it: `C:/x` as `/c/x`."""
    drive, rest = path.as_posix().split(":", 1)
    return f"{prefix}/{drive.lower()}{rest}"


@pytest.mark.skipif(sys.platform != "win32", reason="Git Bash drive paths exist only on Windows")
@pytest.mark.parametrize("command", [
    "git -C {jat} commit -m x",
    "cd {jat} && git commit -m x",
    "pushd {jat} && git push",
    "git -C {cyg_jat} commit -m x",
])
def test_a_git_bash_drive_path_into_a_personal_repo_is_blocked(world, capsys, command):
    command = command.format(jat=_git_bash(world.code / "JAT"), cyg_jat=_git_bash(world.code / "JAT", "/cygdrive"))
    code, err = guard(capsys, command, world.home, _as(world, "tundra"))
    assert code == 2 and "can't commit to JAT" in err, err


@pytest.mark.skipif(sys.platform != "win32", reason="Git Bash drive paths exist only on Windows")
def test_a_git_bash_drive_path_into_a_work_repo_is_allowed(world, capsys):
    playground = _git_bash(world.code / "Playground")
    for command in (f"git -C {playground} push", f"cd {playground} && git commit -m x"):
        assert guard(capsys, command, world.home, _as(world, "tundra"))[0] == 0, command


@pytest.mark.parametrize(("target", "native"), [
    ("/d/GitHub/personal-repo", "D:/GitHub/personal-repo"),
    ("/D/GitHub/personal-repo", "D:/GitHub/personal-repo"),
    ("/cygdrive/d/GitHub/personal-repo", "D:/GitHub/personal-repo"),
    ("/d", "D:/"),
    ("/c/", "C:/"),
    ("D:/GitHub/personal-repo", "D:/GitHub/personal-repo"),
    ("D:\\GitHub\\personal-repo", "D:/GitHub/personal-repo"),
    ("sub/dir", "sub/dir"),
    ("..", ".."),
    ("~/x", "~/x"),
    ("/srv/personal-repo", None),
    ("\\GitHub\\personal-repo", None),
    ("//?/D:/GitHub/personal-repo", None),
    ("\\\\?\\D:\\GitHub\\personal-repo", None),
    ("//./D:/GitHub/personal-repo", None),
    ("/dd/personal-repo", None),
    ("/cygdrive", None),
    ("/cygdrive/personal-repo", None),
    ("D:GitHub/personal-repo", None),
])
def test_windows_paths_are_mapped_to_a_drive_or_refused(target, native):
    assert git_guard.windows_target(target) == native


def _placed_repos(monkeypatch, platform: str, command: str, cwd: str) -> tuple[str | None, list[str]]:
    """`account_block`'s answer under `platform`, and the repos it asked `can_write` about."""
    monkeypatch.setattr(sys, "platform", platform)
    asked: list[str] = []

    def can_write(repo: Path) -> str | None:
        asked.append(repo.as_posix())
        return f"can't commit to {repo.name}"

    return git_guard.account_block(command, cwd, "tundra", can_write), asked


@pytest.mark.parametrize("command", [
    "git -C /d/GitHub/personal-repo commit -m x",
    "cd /d/GitHub/personal-repo && git commit -m x",
    "pushd /cygdrive/d/GitHub/personal-repo && git push",
    "git -C /d/GitHub -C personal-repo commit -m x",
    "cd /d/GitHub && cd personal-repo && git push",
    "cd /srv && git -C /d/GitHub/personal-repo push",
])
def test_on_windows_a_git_bash_drive_path_places_the_repo(monkeypatch, command):
    reason, asked = _placed_repos(monkeypatch, "win32", command, "C:/Users/me")
    assert reason == "can't commit to personal-repo" and asked == ["D:/GitHub/personal-repo"], (reason, asked)


@pytest.mark.parametrize("command", [
    "git -C /srv/personal-repo commit -m x",
    "cd /srv/personal-repo && git commit -m x",
    "pushd \\srv\\personal-repo && git push",
    "git -C D:GitHub/personal-repo commit -m x",
    "cd /srv && git -C personal-repo push",
])
def test_on_windows_a_rooted_path_without_a_drive_cant_be_placed(monkeypatch, command):
    reason, asked = _placed_repos(monkeypatch, "win32", command, "C:/Users/me")
    assert reason is not None and "can't tell which repo" in reason and asked == [], (reason, asked)


@pytest.mark.parametrize(("command", "cwd"), [
    ("cd /c/../d/GitHub/personal-repo && git commit -m x", "C:/Users/me"),
    ("cd /c && cd ../d/GitHub/personal-repo && git commit -m x", "C:/Users/me"),
    ("cd /c/.. && cd d/GitHub/personal-repo && git push", "C:/Users/me"),
    ("cd .. && cd d/GitHub/personal-repo && git push", "C:/"),
    ("git -C /c/../d/GitHub/personal-repo commit -m x", "C:/Users/me"),
    ("cd //?/D:/GitHub/personal-repo && git commit -m x", "C:/Users/me"),
])
def test_on_windows_climbing_above_a_drive_root_or_a_device_path_cant_be_placed(monkeypatch, command, cwd):
    """Git Bash's `/c/..` is its own install folder, from which `d/…` is
    drive D:; a `\\\\?\\` path is D: to Windows but not to the zone check."""
    reason, asked = _placed_repos(monkeypatch, "win32", command, cwd)
    assert reason is not None and "can't tell which repo" in reason and asked == [], (reason, asked)


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("command", [
    "cd \\/d/GitHub/personal-repo && git commit -m x",
    "cd /d/GitHub/work-repo/\\.\\./personal-repo && git commit -m x",
    "git -C /srv/work-repo/\\.\\./personal-repo commit -m x",
    "git -C D:\\GitHub\\personal-repo commit -m x",
    "cd 'D:\\GitHub\\personal-repo' && git push",
])
def test_a_backslash_in_a_cd_or_dash_c_path_cant_be_placed(monkeypatch, platform, command):
    """The guard sees words with their quotes stripped, so it can't tell an
    escaping backslash (`\\.` is `.` to the shell) from a literal one."""
    reason, asked = _placed_repos(monkeypatch, platform, command, "C:/Users/me")
    assert reason is not None and "can't tell which repo" in reason and asked == [], (reason, asked)


@pytest.mark.parametrize("command", [
    "cd {nowhere}; git commit -m x",
    "cd {nowhere}\ngit commit -m x",
    "cd {nowhere} || git commit -m x",
    "cd {nowhere} & git push",
    "cd {nowhere} | git push",
    "cd {nowhere} && false || git commit -m x",
    "cd {nowhere} && true; git push",
    "cd {work} && git commit -m x; git push",
])
def test_a_cd_that_may_have_failed_leaves_the_repo_unknown(tmp_path, command):
    """Only `&&` runs the next command in the folder a `cd` reached: after
    `;`, `||`, `&`, `|` or a newline it may run where the shell started."""
    command = command.format(nowhere=(tmp_path / "nowhere").as_posix(), work=(tmp_path / "work").as_posix())
    asked: list[str] = []

    def can_write(repo: Path) -> str | None:
        asked.append(repo.name)
        return None

    reason = git_guard.account_block(command, (tmp_path / "personal").as_posix(), "tundra", can_write)
    assert reason is not None and "can't tell which repo" in reason, (reason, asked)


def test_a_cd_followed_only_by_and_and_carries(tmp_path):
    asked: list[str] = []

    def can_write(repo: Path) -> str | None:
        asked.append(repo.name)
        return None

    work = (tmp_path / "work").as_posix()
    command = f"cd {work} && git add . && git commit -m x && git push"
    assert git_guard.account_block(command, (tmp_path / "personal").as_posix(), "tundra", can_write) is None
    assert asked == ["work", "work"]
    asked.clear()  # a bare `cd` goes home
    assert git_guard.account_block("cd && git commit -m x", work, "tundra", can_write) is None
    assert asked == [Path.home().name]


@pytest.mark.parametrize(("command", "repos"), [
    ("cd $X && git -C {work} commit -m x", ["work"]),
    ("cd && git status", []),
    ('git commit -m "cd docs" && git push', ["personal", "personal"]),
    ("which git", []),
    ("ls ~/src/git", []),
])
def test_commands_the_guard_can_place_are_not_refused(tmp_path, command, repos):
    """An absolute `-C` places the repo from an unknown folder, a bare `cd` goes home,
    a `cd` inside git's arguments moves nothing, and a bare `git` word is no git call."""
    asked: list[str] = []

    def can_write(repo: Path) -> str | None:
        asked.append(repo.name)
        return None

    command = command.format(work=(tmp_path / "work").as_posix())
    assert git_guard.account_block(command, (tmp_path / "personal").as_posix(), "tundra", can_write) is None
    assert asked == repos


@pytest.mark.skipif(sys.platform == "win32", reason="on POSIX /d and /srv are ordinary folders")
@pytest.mark.parametrize(("command", "repo"), [
    ("git -C /d/GitHub/personal-repo commit -m x", "/d/GitHub/personal-repo"),
    ("cd /cygdrive/d/x && git push", "/cygdrive/d/x"),
    ("git -C /srv/personal-repo commit -m x", "/srv/personal-repo"),
    ("cd /srv && git -C personal-repo push", "/srv/personal-repo"),
])
def test_on_posix_rooted_paths_are_unchanged(monkeypatch, command, repo):
    reason, asked = _placed_repos(monkeypatch, sys.platform, command, "/home/me")
    assert asked == [repo] and reason is not None


def test_a_linked_worktree_is_judged_as_its_main_checkout(world, capsys, tmp_path):
    """A worktree outside projects_root is still the repo it was added from."""
    kestrel = world.code / "Kestrel"
    git(kestrel, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
    worktree = tmp_path / "t3-worktrees" / "t3-1234"
    git(kestrel, "worktree", "add", "-q", "-b", "thread", str(worktree))
    code, err = guard(capsys, "git push", worktree, _as(world, "tundra"))
    assert code == 2 and "tundra can't commit to Kestrel" in err


# --- v11/03: an unreadable command, a crashing destructive check, no vault ----------


@pytest.mark.parametrize("raw", ["not json", "[]", '{{"transcript_path": {transcript}, "tool_input": {{"cmd": "git push"}}}}',
                                 '{{"transcript_path": {transcript}, "tool_input": {{"command": 7}}}}'])
def test_an_unreadable_command_is_blocked_for_a_work_account(world, capsys, monkeypatch, raw):
    import json

    from erudition import hooks

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    stdin = raw.format(transcript=json.dumps(world.work_transcript)) if raw.startswith("{") else raw
    code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=stdin)
    assert code == 2
    assert capsys.readouterr().err.splitlines() == [
        "erudition hook git-guard: no readable command in the hook input",
        "BLOCKED: git-guard couldn't read this command.",
    ]


def test_a_crashing_destructive_check_still_judges_the_repo_for_a_work_account(world, capsys, monkeypatch):
    def boom(hook_input):
        raise RuntimeError("guard blew up")

    monkeypatch.setattr(git_guard, "check", boom)
    code, err = guard(capsys, "git commit -m x", world.code / "Kestrel", _as(world, "tundra"))
    assert code == 2
    assert "erudition hook git-guard failed (allowing): guard blew up" in err
    assert "tundra can't commit to Kestrel" in err


def test_a_guard_failure_with_no_vault_says_the_error_was_recorded_nowhere(world, capsys, monkeypatch):
    """v11/03 fix 12: the full error has no refusal log to go to, so stderr names its type."""
    from erudition import hook_account

    def no_vault():
        raise LookupError("vault path with a private name")

    monkeypatch.setattr(hook_account, "access_vault", no_vault)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.home / "elsewhere"))
    code, err = guard(capsys, "git commit -m x", world.code / "Kestrel", None)
    assert code == 2
    assert "erudition hook: RuntimeError; no vault to record it in (LookupError)" in err.splitlines()
    assert "private name" not in err


@pytest.mark.parametrize("command", [
    "GIT_DIR={jat}/.git git -C {play} commit -m x",
    "git --git-dir={jat}/.git -C {play} commit -m x",
    "git --work-tree={jat} -C {play} commit -m x",
])
def test_an_absolute_dash_c_does_not_undo_a_redirected_git_dir(world, capsys, command):
    command = command.format(jat=(world.code / "JAT").as_posix(), play=(world.code / "Playground").as_posix())
    code, err = guard(capsys, command, world.home, world.work_transcript)
    assert code == 2 and "can't tell which repo" in err


def test_a_host_the_lock_has_no_projects_root_for_refuses_commits(world, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    code, err = guard(capsys, "git commit -m x", world.code / "JAT", world.work_transcript)
    assert code == 2 and "newbox" in err
    assert guard(capsys, "git status", world.code / "JAT", world.work_transcript)[0] == 0
    assert guard(capsys, "git commit -m x", world.code / "JAT", world.personal_transcript)[0] == 0


@pytest.mark.parametrize("origin", ["/srv/git/notes-tool.git", "file:///srv/git/notes-tool.git", "../bare/notes.git"])
def test_a_repo_with_a_local_origin_is_personal(world, capsys, origin):
    clone(world.code, "notes-tool", origin)
    table = access.load_lock(world.vault)
    assert isinstance(table, access.AccessTable)
    assert access.repo_zone(table, world.code / "notes-tool", origin, world.code) == access.PERSONAL
    assert guard(capsys, "git commit -m x", world.code / "notes-tool", world.work_transcript)[0] == 2


def test_a_zone_can_still_claim_a_local_origin_repo_by_name(world):
    table = access.load_lock(world.vault)
    assert isinstance(table, access.AccessTable)
    zones = dict(table.zones)
    work = zones["professional/tundra"]
    zones["professional/tundra"] = dataclasses.replace(work, repos=(*work.repos, "notes-tool"))
    claimed = dataclasses.replace(table, zones=zones)
    assert access.repo_zone(claimed, world.code / "notes-tool", "/srv/git/notes-tool.git", world.code) \
        == "professional/tundra"
