"""`erudition hook git-guard` (ticket v1/04): a port of the bash git guardrail."""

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
        ("git push origin main", "git push"),
        ("git reset --hard HEAD~1", "git reset --hard"),
        ("git clean -fd", "git clean -fd"),
        ("git clean -f", "git clean -f"),
        ("git branch -D feature", "git branch -D"),
        ("git checkout .", "git checkout \\."),
        ("git restore .", "git restore \\."),
        ("git -C repo push --force", "push --force"),
        ("cd repo && git -C x reset --hard", "reset --hard"),
    ],
)
def test_blocks_each_dangerous_pattern(capsys, command, pattern):
    exit_code, captured = _guard(capsys, command)

    assert exit_code == 2
    assert captured.err.strip() == (
        f"BLOCKED: '{command}' matches dangerous pattern '{pattern}'. "
        "The user has prevented you from doing this."
    )


@pytest.mark.parametrize("command", ["git status", "git log --oneline -3", "ls -la", ""])
def test_lets_safe_commands_through(capsys, command):
    exit_code, captured = _guard(capsys, command)

    assert exit_code == 0
    assert captured.err == ""


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"tool_input": null}'])
def test_never_blocks_on_its_own_bad_input(capsys, raw):
    exit_code, _ = _guard(capsys, raw=raw)

    assert exit_code == 0
