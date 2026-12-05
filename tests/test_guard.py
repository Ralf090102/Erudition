"""`erudition hook git-guard` (ticket v1/04; plain pushes allowed since 0.4.1)."""

import json

import pytest

from erudition import hooks


def _guard(capsys, command=None, raw=None):
    stdin = raw if raw is not None else json.dumps({"tool_input": {"command": command}})
    exit_code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=stdin)
    return exit_code, capsys.readouterr()


@pytest.mark.parametrize(
    ("command", "pattern"),
    [
        ("git push --force", "git push --force"),
        ("git push -f origin main", "git push -f"),
        ("git push -uf origin main", "git push -uf"),
        ("git push --force-with-lease origin main", "git push --force-with-lease"),
        ("git push --force-with-lease=main:abc origin main", "git push --force-with-lease=main:abc"),
        ("git push origin +main", "git push +main"),
        ("git push origin :old-branch", "git push :old-branch"),
        ("git push --delete origin old", "git push --delete"),
        ("git push -d origin old", "git push -d"),
        ("git push --mirror backup", "git push --mirror"),
        ("git push --prune origin", "git push --prune"),
        ("git reset --hard HEAD~1", "git reset --hard"),
        ("git clean -fd", "git clean -fd"),
        ("git clean -f", "git clean -f"),
        ("git clean -xfd", "git clean -xfd"),
        ("git clean --force", "git clean --force"),
        ("git branch -D feature", "git branch -D"),
        ("git branch --delete --force feature", "git branch --delete --force"),
        ("git checkout .", "git checkout ."),
        ("git checkout -- .", "git checkout ."),
        ("git restore .", "git restore ."),
        # Global options don't hide the subcommand.
        ("git -C repo push --force", "git push --force"),
        ("git -C D:/GitHub/x branch -D feature", "git branch -D"),
        ("git -c core.x=y -C repo clean -fd", "git clean -fd"),
        ("git --git-dir .git --no-pager reset --hard", "git reset --hard"),
        ("cd repo && git -C x reset --hard", "git reset --hard"),
        # Wrapped or chained.
        ("git status; git push -f", "git push -f"),
        ('sh -c "git push --force"', "git push --force"),
        ("echo $(git reset --hard)", "git reset --hard"),
        ("/usr/bin/git push --force", "git push --force"),
        ("rtk git push --force", "git push --force"),
    ],
)
def test_blocks_each_dangerous_command(capsys, command, pattern):
    exit_code, captured = _guard(capsys, command)

    assert exit_code == 2
    assert captured.err.strip() == (
        f"BLOCKED: '{command}' matches dangerous pattern '{pattern}'. "
        "The user has prevented you from doing this."
    )


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git log --oneline -3",
        "ls -la",
        "",
        "git push",
        "git push origin main",
        "git push -u origin feature",
        "git -C D:/GitHub/Erudition push",
        "git push --tags",
        "git push origin v0.4.1",
    ],
)
def test_lets_safe_commands_through(capsys, command):
    exit_code, captured = _guard(capsys, command)

    assert exit_code == 0, captured.err
    assert captured.err == ""


@pytest.mark.parametrize(
    "command",
    [
        "git reset --soft HEAD~1",
        "git clean -n",
        "git branch -d merged",
        "git checkout main",
        "git checkout ./src/a.py",
        "git restore --staged a.py",
        'git commit -m "push the thing"',
        "git pull --rebase",
    ],
)
def test_non_destructive_relatives_go_through(capsys, command):
    exit_code, captured = _guard(capsys, command)

    assert exit_code == 0, captured.err


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"tool_input": null}'])
def test_never_blocks_on_its_own_bad_input(capsys, raw):
    exit_code, _ = _guard(capsys, raw=raw)

    assert exit_code == 0
