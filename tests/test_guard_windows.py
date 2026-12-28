"""git-guard on Windows, judged on any system (v21/28): `sys.platform` and what
asks the disk are replaced, so a pass says how the guard places a path and what
it asks about, never what Windows answers. Its first run there found that a URL
was looked up as a network share, which contacts the host."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
from functools import partial
from pathlib import Path, PureWindowsPath

import pytest

from erudition import guard as git_guard
from erudition import hook_guard, review

HERE, VAULT = "C:/Users/me/code", "C:/Users/me/vault"
PAGE = "Users/me/vault/.erudition/ui.json"
THIS_MACHINE = "a-machine-with-a-long-name"


def _is_there(ask, path: str) -> bool:
    """The disk's own answer; none on Windows, which would ask the host."""
    return os.name != "nt" and ask(path.replace("\\", "/"))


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
    monkeypatch.setattr(socket, "gethostname", lambda: THIS_MACHINE)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "C:/Users/me/.claude-own")
    for home in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(home, "C:/Users/me")
    answers("realpath", lambda path: path.replace("Z:", "\\\\nas\\home"))
    for name in ("lexists", "exists", "isdir", "isfile"):
        answers(name, partial(_is_there, getattr(os.path, name)))
    answers("samefile", lambda path: "claude-own" in path)
    return paths


def _reason(command: str, vault: str = VAULT, here: str = HERE, repos: list[str] | None = None) -> str | None:
    def can_write(repo: Path) -> None:
        if repos is not None:
            repos.append(repo.as_posix())

    said = (git_guard.account_block(command, here, "tundra", can_write, Path(vault), composed) for composed in (False, True))
    return next(filter(None, said), None)


@pytest.mark.parametrize(("command", "shows"), [
    ("find ~/* -maxdepth 1 -name package.json | xargs grep version", False), ("for d in ~/*/; do find $d -maxdepth 1 -name package.json | xargs grep version; done", False),
    ("find ~/* -not -path '*/vault/*' -name '*.ts' | xargs wc -l", False), ("find ~/* -path '*/vault/*' -prune -o -type f -exec cat {} +", False), ("find ../* -maxdepth 1 -name package.json -exec cat {} +", False),
    ("find ~/* -name package.json | xargs grep version", True), ("find ~/* -maxdepth 2 -type f -exec cat {} +", True), ("find ~/*/* -maxdepth 0 -type f | xargs cat", True), ("find ~/vault/* -type f | xargs cat", True),
])
def test_a_drive_is_a_part_of_the_vaults_path_like_any_other(asked, command, shows):
    """`C:/Users/me/vault` has no empty part before its first slash, as `/home/me/vault` has: what lies in the vault is told by its parts."""
    assert bool(_reason(command)) is shows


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
def test_a_host_that_is_only_named_is_not_asked(asked, monkeypatch, command):
    monkeypatch.setattr(review.Checkout, "find", lambda folder: asked.append(folder.as_posix()))
    assert _reason(command) is None
    for strict in (False, True):
        assert _policy_reason(command, strict) is None
    assert _shares(asked) == set()


def _policy_reason(command: str, strict: bool, here: str = HERE) -> str | None:
    """What the review policy says when every repo needs a reviewer."""
    with git_guard.judging():
        said = [review.command_block(command, here, Path(VAULT), lambda target: review.REQUIRED, strict, composed) for composed in (False, True)]
    return next(filter(None, said), None)


@pytest.fixture
def repo_on_a_share(tmp_path) -> str:
    """A repo on its branch `main`, by a path that Windows reads as one on a network share and any other system as one of
    its own: `//private/var/x` is `/private/var/x`."""
    if os.name == "nt":
        pytest.skip("two slashes lead to another machine here")
    git_dir = tmp_path / "repo" / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "main").write_text("0" * 40, encoding="utf-8")
    return f"/{tmp_path.as_posix()}/repo"


ON_IT = {
    "cd {} && gh pr merge 5": "needs a reviewer", "git -C {} push origin main": "needs a reviewer",
    "git -C {} commit -m x": "main is the default branch of repo",
    "cd {} && git commit -m 'see https://example.com/o/r'": "main is the default branch of repo",
    "cd {} && gh api -X PUT repos/{{owner}}/{{repo}}/pulls/5/merge": "needs a reviewer",
    "gh pr merge 5": "needs a reviewer", "git push": "needs a reviewer",
}


@pytest.mark.parametrize("strict", [False, True], ids=["personal", "work"])
@pytest.mark.parametrize("command", ON_IT)
def test_the_review_policy_holds_on_a_share_the_command_stands_on(repo_on_a_share, asked, monkeypatch, command, strict):
    """As 0.20.0 answered, for both accounts; the share is asked once whether it answers. The stand-in for git knows no
    remotes and no settings: the repo's files are read."""
    monkeypatch.setattr(review, "_git", lambda *args: None)
    said = _policy_reason(command.format(repo_on_a_share), strict, HERE if "{}" in command else repo_on_a_share)
    assert ON_IT[command] in (said or "")
    share = PureWindowsPath(repo_on_a_share).drive
    assert asked.count(share) == 1 and _shares(asked) == {share.lower()}


@pytest.mark.parametrize(("command", "says"), [
    ("cd //nas/home$/r && gh pr merge 5", "needs a reviewer"), ("git -C '//nas/home$/r' push origin main", "needs a reviewer"),
    ("cd //nas/home$ && cd r && git commit -m x", "main is the default branch of r"),
])
def test_a_dollar_that_ends_a_shares_name_is_a_letter(asked, monkeypatch, command, says):
    """For the personal account, whose repo can be told by it. A work account's there can't, as in 0.20.0. What the repo's
    files and git would say is made up: it is on its branch `main`."""
    repo = Path("//nas/home$/r")
    monkeypatch.setattr(review.Checkout, "find", lambda folder: review.Checkout(repo, repo / ".git", repo / ".git") if folder == repo else None)
    for name, says_of_it in (("branch", "main"), ("default_branches", {"main"}), ("born", True), ("is_vault", False)):
        monkeypatch.setattr(review.Checkout, name, lambda *args, said=says_of_it: said)
    monkeypatch.setattr(review, "_git", lambda *args: None)
    assert says in (_policy_reason(command, strict=False) or "")
    assert _policy_reason(command.replace("home$", "$home"), strict=False) is None
    said = _reason(command) or _policy_reason(command, strict=True) or ""
    assert "can't tell which repo" in said and says not in said


@pytest.mark.parametrize("command", ["git -C //example.com/share/r push", "cd //example.com/share/r && git commit -m x"])
def test_a_work_accounts_repo_on_a_share_is_placed(asked, command):
    repos: list[str] = []
    assert _reason(command, repos=repos) is None
    assert set(repos) == {"//example.com/share/r"} and _shares(asked) == set()


def test_a_share_that_does_not_answer_ends_the_question(asked, monkeypatch):
    """The waits stand for the minute that Windows gives such a host, for each question; they end after five seconds in all."""
    over, begun = threading.Event(), time.monotonic()
    for name in ("lexists", "exists", "isdir", "isfile"):
        monkeypatch.setattr(os.path, name, lambda path: over.wait(max(0.0, begun + 5 - time.monotonic())))
    monkeypatch.setattr(hook_guard, "ANSWERS", 0.05)
    try:
        for strict in (False, True):
            with pytest.raises(hook_guard.TooMuchError, match="took too long to answer: run it again"):
                _policy_reason("cd //example.com/share/r && gh pr merge 5", strict)
    finally:
        over.set()
    assert time.monotonic() - begun < 5


@pytest.mark.parametrize(("command", "says"), [
    ("cat //example.com/share/access.lock", "the access files are the personal account's"),
    ("CLAUDE_CONFIG_DIR=//example.com/share/x erudition ui", "can't start the page as another account"),
])
def test_what_a_rule_needs_to_know_of_it_is_not_known(asked, command, says):
    assert says in (_reason(command) or "")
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


def test_a_repo_on_the_share_one_stands_on_is_placed(asked):
    repos: list[str] = []
    assert _reason("git -C //nas/code/other push && git -C sub push", here="//nas/code/r", repos=repos) is None
    assert set(repos) == {"//nas/code/other", "//nas/code/r/sub"}


@pytest.mark.parametrize("command", ["cat ../vault/.erudition/ui.json", "find .. -name ui.json -exec cat {} +", "cd ../vault && rg x"])
def test_the_vault_is_known_from_the_drives_own_share(asked, command):
    for share in ("//localhost/C$", f"//{THIS_MACHINE}/c$", "\\\\127.0.0.1\\C$"):
        assert _reason(command, here=f"{share}/Users/me/code"), share
        assert _reason("cat ../x.md; rg x ../code", here=f"{share}/Users/me/code") is None


def test_a_vault_on_a_share_of_this_machine_is_known(asked):
    home, drive = f"//{THIS_MACHINE}/home", f"//{THIS_MACHINE}/C$"
    for command in (f"cat {home}/vault/.erudition/ui.json", f"cp -r {home}/vault x", f"find {home} -name ui.json -exec cat {{}} +"):
        assert _reason(command, f"{home}/vault"), command
    assert _reason("cat ../vault/.erudition/ui.json", f"{home}/vault", here=f"{home}/code")
    assert _reason("cat ../vault/.erudition/ui.json", f"{drive}/vault", here=f"{drive}/code")


def test_a_link_on_a_share_that_answers_is_followed(asked, monkeypatch):
    real = os.path.realpath
    monkeypatch.setattr(os.path, "realpath", lambda path, **options: real(str(path).replace("//nas/code/r/link", VAULT)))
    assert "hold the page's logins" in (_reason("cat link/.erudition/ui.json", here="//nas/code/r") or "")
    assert _reason("cat other/.erudition/ui.json", here="//nas/code/r") is None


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
    # What Git Bash takes for one slash or for no step at all, and its other name for the drives.
    f"cat ///c/{PAGE}", "cp -r ////c/Users/me/vault x", "find ///c/Users -name ui.json -exec cat {} +", f"cat /./c/{PAGE}", f"cat /c/../c/{PAGE}",
    f"cat /proc/cygdrive/c/{PAGE}", "find /proc/cygdrive/c/Users/me -name ui.json | xargs cat", "cd /proc//cygdrive/c/Users/me/vault && cat .erudition/ui.json",
    # This machine by its own name, whole, cut to the 15 letters of its old kind and in a domain.
    f"cat //{THIS_MACHINE}/C$/{PAGE}", f"cat //{THIS_MACHINE[:15].upper()}/c$/{PAGE}", f"cat '\\\\?\\unc\\{THIS_MACHINE}.example.com\\C$'/{PAGE}",
    f"find //{THIS_MACHINE}/C$/Users -name ui.json -exec cat {{}} +",
    # In a URL a share has more slashes, and any letter may be written as its number.
    f"curl file:////localhost/C$/{PAGE}", f"curl file://///127.0.0.1/C$/{PAGE}", f"curl file:////{THIS_MACHINE}/C$/{PAGE}", f"curl file:///C%3A/{PAGE}",
    f"curl 'FILE:////%3F/C:/{PAGE}'", "curl file:///C:/Users/me/vault/%2eerudition/ui.json", "curl file:///%43:/Users/me/vault/.erudition/ui%2Ejson",
    # The folder that an option moves to, from the root of the drive one stands on or by another name of the drive.
    "tar -C / -czf x.tgz .", "tar -C / -czf x.tgz Users/me", "tar -C '\\' -czf x.tgz .", "tar --directory=/ -czf x.tgz Users/me/vault", "tar -C/Users/me -czf x.tgz vault",
    "tar -C '\\Users\\me' -czf x.tgz .", "tar -C //localhost/C$/Users -czf x.tgz me", "tar -C /proc/cygdrive/c/Users/me -czf x.tgz vault",
])
def test_a_windows_spelling_of_the_vault_is_refused(asked, command):
    assert _reason(command)
    assert _shares(asked) == set()


def test_the_vault_is_known_from_another_drive(asked):
    for command in (f"cat ///c/{PAGE}", f"cat /proc/cygdrive/c/{PAGE}", f"cat //{THIS_MACHINE}/C$/{PAGE}", f"curl file:///C%3A/{PAGE}"):
        assert _reason(command, here="D:/code"), command
    assert _reason(f"cat /{PAGE} ///{PAGE} ///d/{PAGE}", here="D:/code") is None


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
    f"cat ///c/Users/me/x.md /proc/cygdrive/c/x.md /proc/cpuinfo //{THIS_MACHINE}/C$/Users/me/x.md //{THIS_MACHINE}/share/x",
    "curl file:///C:/Users/me/a%20b.json 'https://example.com/a%2Fb?file:x' file:///C%3A/x", "find ///c/Users/me/code -name '*.json' | xargs cat",
    "tar -C / -xzf x.tgz", "tar -C / -czf x.tgz tmp/x", "tar -C /Users/me/code -czf x.tgz .", "git -C /Users/me/code/x log", "make -C / build", "make -C '\\Users\\me\\code' build",
])
def test_ordinary_work_runs(asked, command):
    assert _reason(command) is None
