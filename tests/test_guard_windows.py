"""git-guard on Windows, judged on any system (v21/28): `sys.platform` and what
asks the disk are replaced, so a pass says how the guard places a path and what
it asks about, never what Windows answers. Its first run there found that a URL
was looked up as a network share, which contacts the host."""

from __future__ import annotations

import os
import sys
from pathlib import Path, PureWindowsPath

import pytest

from erudition import guard as git_guard
from erudition import review

HERE, VAULT = "C:/Users/me/code", "C:/Users/me/vault"


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    """Every path the disk is asked about. `Z:` is a drive that stands for `//nas/home`, and nothing else is a link."""
    paths: list[str] = []

    def answers(name, answer):
        def ask(path, *more, **options):
            paths.append(str(path))
            return answer(str(path).replace("/", "\\"))
        monkeypatch.setattr(os.path, name, ask)

    git_guard.JUDGED_VAULT.set(None)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "C:/Users/me/.claude-own")
    for home in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(home, "C:/Users/me")
    answers("realpath", lambda path: path.replace("Z:", "\\\\nas\\home"))
    for name in ("lexists", "exists", "isdir", "isfile"):
        answers(name, lambda path: False)
    answers("samefile", lambda path: "claude-own" in path)
    return paths


def _reason(command: str, vault: str = VAULT, here: str = HERE, repos: list[str] | None = None) -> str | None:
    def can_write(repo: Path) -> None:
        if repos is not None:
            repos.append(repo.as_posix())

    said = (git_guard.account_block(command, here, "tundra", can_write, Path(vault), composed) for composed in (False, True))
    return next(filter(None, said), None)


def _shares(paths: list[str]) -> set[str]:
    return {drive.lower() for path in paths if (drive := PureWindowsPath(path).drive)[:2] == "\\\\"}


@pytest.mark.parametrize("command", [
    "git clone https://example.com/o/r.git",
    "git push https://example.com/o/r.git main",
    "gh pr view https://example.com/o/r/pull/5",
    "pip install -i https://example.com/simple x && wget https://example.com/a/ui.json",
    "curl -o ui.json https://example.com/locales/ui.json",
    "cat //example.com/share/x '\\\\example.com\\share\\x' file://example.com/share/x",
    "cat //example.com/share/.erudition/ui.json",
    "cd //example.com/share && ls && cat x/ui.json",
    "cd //example.com/share && rg x //example.com/other",
    "find //example.com/share -name '*.json' -exec cat {} +",
    "git commit -m 'machines.toml, see https://example.com/o/r'",
])
def test_a_host_that_is_not_the_vaults_is_not_asked(asked, command):
    assert _reason(command) is None
    assert _shares(asked) == set()


@pytest.mark.parametrize(("command", "says"), [
    ("git -C //example.com/share/r push", "can't tell which repo"),
    ("cd //example.com/share/r && git commit -m x", "can't tell which repo"),
    ("cat //example.com/share/access.lock", "the access files are the personal account's"),
    ("CLAUDE_CONFIG_DIR=//example.com/share/x erudition ui", "can't start the page as another account"),
])
def test_what_a_rule_needs_to_know_of_it_is_not_known(asked, command, says):
    assert says in (_reason(command) or "")
    assert _shares(asked) == set()


def test_the_review_policy_does_not_ask_it_either(asked):
    for composed in (False, True):
        assert review.command_block("git -C //example.com/share/r push; cd //example.com/share && git commit -m x", HERE, Path(VAULT),
                                    lambda target: review.REQUIRED, False, composed) is None
    assert _shares(asked) == set()


@pytest.mark.parametrize("vault", ["//nas/home/vault", "Z:/vault"])
@pytest.mark.parametrize("command", [
    "cat //nas/home/vault/.erudition/ui.json", "cat '\\\\NAS\\Home\\vault\\.erudition\\ui.json'", "cp -r //nas/home/vault x",
    "cd //nas/home/vault/.erudition && cat ui.json", "find //nas/home -name ui.json -exec cat {} +",
])
def test_the_vaults_own_share_is_judged(asked, vault, command):
    assert _reason(command, vault)
    assert _reason("cat //nas/home/x; git clone https://example.com/o/r.git", vault) is None
    assert _shares(asked) <= {"\\\\nas\\home"}


def test_the_review_policy_asks_the_vaults_own(asked, monkeypatch):
    repos: list[str] = []
    monkeypatch.setattr(review.Checkout, "find", lambda repo: repos.append(repo.as_posix()))
    review.command_block("git -C //nas/home/r push; git -C //example.com/share/r push", HERE, Path("Z:/vault"), lambda target: review.REQUIRED, False)
    assert repos == ["//nas/home/r"]


def test_a_repo_on_the_share_one_stands_on_is_placed(asked):
    repos: list[str] = []
    assert _reason("git -C //nas/code/other push && git -C sub push", here="//nas/code/r", repos=repos) is None
    assert set(repos) == {"//nas/code/other", "//nas/code/r/sub"}


@pytest.mark.parametrize("command", [
    # A pattern that spells the way to the folder, which the disk gives with backslashes.
    "find C:/Users/me -path '*/me/vault/.er*/*' -exec cat {} +", "find /c/Users/me -path '/c/Users/me/vault/.erudition/*' | xargs cat",
    "find .. -wholename '../vault/.erudition/ui*' -delete", "find 'C:\\Users\\me' -name '.erud*' -exec cp -r {} x ';'",
    # Git Bash writes the home folder with its drive as a folder, wherever a word starts with it.
    "find ~ -path '/c/Users/me/vault/.erudition/*' -exec cat {} +", "find ~ -path ~/vault/.erudition/\\* | xargs cat",
    # Glued to more than one option letter, by its drive.
    f"grep -rnf{VAULT}/.erudition/ui.json x", f"grep -f{VAULT}/.erudition/ui.json x",
    # The spellings that open a path without its rules.
    "cat '\\\\?\\C:\\Users\\me\\vault\\.erudition\\ui.json'", "cat //./C:/Users/me/vault/.erudition/ui.json",
    "cd '\\\\?\\C:\\Users\\me\\vault\\.erudition' && cat ui.json", "cp -r '\\\\?\\C:\\Users\\me\\vault' x",
    "ls '..\\vault/'*", "cat '..\\..\\me\\vault'/*/*.md",
    # The device prefix in a start of `find`, where its `?` is no glob, and in a pattern the drive with its backslash escaped.
    "find '\\\\?\\C:\\Users\\me' -name ui.json -exec cat {} +", "find '\\\\?\\C:\\Users\\me\\'v* -name ui.json | xargs cat",
    "find '\\\\.\\C:\\Users' -type f -exec cat {} +", "find 'C:\\Users\\me' -path 'C:\\\\Users\\\\me/vault/.erudition/*' -exec cat {} +",
    # Glued to options, a URL of a file, a path from the root of the drive one stands on, and this machine by its name.
    "grep -rnf'\\\\?\\C:\\Users\\me\\vault\\.erudition\\ui.json' x", "grep -f'\\Users\\me\\vault\\.erudition\\ui.json' x",
    f"curl file:///{VAULT}/.erudition/ui.json", f"curl file:/{VAULT}/.erudition/ui.json", f"curl file://localhost/{VAULT}/.erudition/ui.json",
    "cat '\\Users\\me\\vault\\.erudition\\ui.json'", "cp -r '\\Users\\me\\vault\\.erudition' x", "find '\\Users' -name ui.json -exec cat {} +",
    "find '\\' -type f -exec cat {} +", "cd '\\Users\\me\\vault\\.erudition' && cat ui.json", "grep -r x '\\Users\\me\\vault'",
    "cat //localhost/C$/Users/me/vault/.erudition/ui.json", "cat '\\\\127.0.0.1\\c$\\Users\\me\\vault\\.erudition\\ui.json'",
    "cat '\\\\?\\UNC\\localhost\\C$\\Users\\me\\vault\\.erudition\\ui.json'", "cd //LOCALHOST/C$/Users/me/vault/.erudition && cat ui.json",
    "find //localhost/C$/Users -name ui.json -exec cat {} +", "cp -r //127.0.0.1/C$/Users/me/vault x",
])
def test_a_windows_spelling_of_the_vault_is_refused(asked, command):
    assert _reason(command)
    assert _shares(asked) == set()


@pytest.mark.parametrize("command", [
    "claude_config_dir=x erudition ui", "env -u Claude_Config_Dir erudition ui", "env claude_config_dir=x erudition ui",
    "unset claude_config_dir; erudition ui",
])
def test_the_account_variable_is_known_in_any_letters(asked, monkeypatch, command):
    assert "can't start the page as another account" in (_reason(command) or "")
    assert _reason("claude_config_dir=C:/Users/me/.claude-own erudition ui") is None
    monkeypatch.setattr(sys, "platform", "linux")
    assert _reason(command, "/home/me/vault", "/home/me/code") is None


@pytest.mark.parametrize("command", [
    "find . -name '*.py' -exec wc -l {} +", f"find {HERE} -path '*/src/*' | xargs cat", "ls '..\\x'/* ../code/*", "cat C:/Users/me/x.md",
    "erudition ui --link", f"grep -rn x {HERE}", f"cat {VAULT}/01-Projects/x.md '\\\\?\\C:\\x'",
    "cat /tmp/x /usr/share/dict/words /c/x.md /proc/version '\\Users\\me\\x.md' //localhost/C$/Users/me/x.md //localhost/share/x",
    "find '\\\\?\\C:\\Users\\me\\code' -name '*.json' -exec cat {} +", "find /usr -name '*.json' | xargs cat", "find '\\Users\\me\\code' -type f | xargs cat",
    "grep -n'\\.x' a.md; grep -e'\\d' b.md; curl file:///C:/Users/me/x.json", "curl http://localhost/ui.json http://127.0.0.1:8000/C/x",
])
def test_ordinary_work_runs(asked, command):
    assert _reason(command) is None
