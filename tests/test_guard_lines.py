"""git-guard and how a command is split into words (v21 ticket 05, 14 and 16).
Bash removes a backslash and the line break after it, and a quoted value is one
word, so a rule that reads either otherwise judges another command than the one
that runs. The rows are the tables of the guard's other tests, split after each
word or with a quoted value put in; bash itself is asked in `test_guard_page`,
whose generated commands are split anywhere."""

from __future__ import annotations

import re

import pytest
import test_guard
import test_guard_files
import test_guard_page
import test_guard_repos
from repo_world import REPOS, build, clone, git, guard

from erudition import guard as git_guard
from erudition import review

BREAKS = {"a line break": "\\\n", "a Windows line break": "\\\r\n"}


def _rows(test) -> list[str]:
    """The commands a test of another file is run with, less those it holds back for Windows."""
    marks = [mark for mark in test.pytestmark if mark.name == "parametrize"]
    return [row if isinstance(row, str) else row[0] for mark in marks for row in mark.args[1]]


REFUSED = [
    *_rows(test_guard.test_blocks_each_dangerous_command),
    *_rows(test_guard_repos.test_access_changes_are_blocked),
    *_rows(test_guard_repos.test_remote_rewrites_are_blocked),
    *_rows(test_guard_repos.test_more_remote_redirects_are_blocked),
    *_rows(test_guard_repos.test_a_repo_the_guard_cant_follow_blocks_commit_and_push),
    *test_guard_files.REFUSED, *test_guard_page.ANOTHERS_PAGE, *test_guard_page.THE_PAGES_FILES,
    *(f"cd <vault> && {row}" for row in _rows(test_guard_repos.test_the_access_files_are_off_limits)),
    "cd <code>/JAT && git commit -m x",
    "bash -c 'git push --force origin main'",
    "bash -c 'erudition access purge x --apply'",
    "bash <<'EOF'\n# it's the old branch\ngit branch -D old\nEOF",
    "cat <<EOF\nit's text\nEOF\ngit reset --hard",
    "cat <<-'EOF' | tr a b\n\tdon't\n\tEOF\ncat <vault>/.erudition/ui.json",
    "echo \"$(cat <<EOF\ndon't\nEOF\n)\" && cat <vault>/.erudition/ui.json",
    "echo \"it's $(cat <vault>/.erudition/ui.json)\"",
    "echo ${#HOME} $((16#ff)); cat <vault>/.erudition/ui.json",
    "echo $'it\\'s'; cat <vault>/.erudition/ui.json",
]
RUNS = [
    *(f"cd <code>/.. && {row}" for test in (test_guard.test_lets_safe_commands_through, test_guard.test_non_destructive_relatives_go_through)
      for row in _rows(test) if row),
    *_rows(test_guard_repos.test_reading_access_is_not_blocked), *_rows(test_guard_repos.test_remote_reads_are_allowed),
    *_rows(test_guard_repos.test_config_reads_with_options_are_allowed),
    *test_guard_files.RUNS, *test_guard_page.RUNS,
    "cd <code>/Playground && git commit -m x",
]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        world = build(tmp_path_factory.mktemp("lines"), mp)
        test_guard_page._with_logins(world.vault)
        yield world


@pytest.fixture
def world(built, monkeypatch):
    """One world for every row, since no command is run."""
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))
    return built


def _splits(command: str, broken: str) -> list[str]:
    """`command` split after each of its words by turns, and after all of
    them. A comment ends with its line, so its words stay together."""
    text = command.partition(" #")[0]
    gaps = [gap.start() for gap in re.finditer(r"(?<=\S) ", text)]
    return [*(f"{command[:at]} {broken} {command[at:]}" for at in gaps),
            re.sub(r"(?<=\S) ", lambda _: f" {broken}", text) + command[len(text):]]


def _judged(world, capsys, command: str) -> int:
    for name, folder in (("<vault>", world.vault), ("<code>", world.code), ("{code}", world.code), ("{jat}", world.code / "JAT")):
        command = command.replace(name, folder.as_posix())
    return guard(capsys, command, world.code / "Playground", world.work_transcript)[0]


@pytest.mark.parametrize("broken", BREAKS.values(), ids=BREAKS)
@pytest.mark.parametrize("command", REFUSED)
def test_a_refused_command_is_refused_when_split(world, capsys, command, broken):
    assert _judged(world, capsys, command) == 2
    assert [split for split in _splits(command, broken) if _judged(world, capsys, split) != 2] == []


@pytest.mark.parametrize("broken", BREAKS.values(), ids=BREAKS)
@pytest.mark.parametrize("command", RUNS)
def test_a_command_that_runs_runs_when_split(world, capsys, command, broken):
    assert _judged(world, capsys, command) == 0
    assert [split for split in _splits(command, broken) if _judged(world, capsys, split) != 0] == []


@pytest.mark.parametrize("command", ["git push --force", "git reset --hard HEAD~1"])
def test_the_personal_accounts_command_is_joined_too(world, capsys, command):
    for split in (*_splits(command, "\\\n"), command.replace("push", "pu\\\nsh").replace("reset", "re\\\nset")):
        assert guard(capsys, split, world.code / "Playground", None)[0] == 2, split


@pytest.mark.parametrize(("command", "refused"), [
    ("echo 'a \\\n b'; cat <vault>/.erudition/u\\\ni.json", True),
    ("echo a \\\\\ncat <vault>/.erudition/ui.json", True),
    ("# a note \\\ncat <vault>/.erudition/ui.json", True),
    ("# a note\\\ngit push --force", True),
    ("bash -c '# a note\\\ngit push --force'", True),
    ("echo \"a # b\"; git push \\\n --force", True),
    ("bash -c 'echo \"a # b\"; git push \\\n --force'", True),
    ("cat <<'EOF' > x\na \\\nEOF\ncat <vault>/.erudition/ui.json", True),
    ("cat <<EOF > x\na \\\nEOF\nEOF\ncat <vault>/.erudition/ui.json", True),
    ("python3 -c \"open('<vault>/.eru\\\ndition/ui.json')\"", True),
    ("sh -c 'cat <vault>/.eru\\\ndition/ui.json'", True),
    ("sh <<'EOF'\ncat <vault>/.eru\\\ndition/ui.json\nEOF", True),
    ("cat '<vault>/.erudition/\\\nui.json'", False),
    ("env -u CLAUDE_CONFIG_DIR printf 'erudition \\\n ui'", False),
])
def test_only_what_bash_joins_is_joined(world, capsys, command, refused):
    """A pair stays as it is in single quotes, in a comment, after a quoted
    heredoc's delimiter and behind another backslash; code in single quotes
    is joined by the program that runs it."""
    assert (_judged(world, capsys, command) == 2) is refused


def test_a_repo_is_followed_over_a_line_break():
    """`walk` also gives the review policy its commands."""
    calls = [call for call in git_guard.walk("cd /srv/app && \\\n  gh pr \\\r\n merge 5", "/") if call.program == "gh"]
    assert [(call.args, call.here.as_posix()) for call in calls] == [(["pr", "merge", "5"], "/srv/app")]


def test_the_review_policy_sees_the_joined_command(world):
    def needs_review(target) -> str:
        return review.REQUIRED

    reason = review.command_block("gh pr \\\n merge 5", str(world.code / "Playground"), world.vault, needs_review, True)
    assert reason is not None


# --- a quoted value hides no git command ------------------------------------------------------

WITH_A_VALUE = [
    '-c user.name="T"', "-c user.name='T'", '-c user.name="T Y Z"', "-c user.name='T Y Z'", '-c "user.name=T Y"', "-c 'user.name=T Y'",
    '-c user.name="it\'s; T && Y"', '-c user.name="$(git config user.name)"', "-c user.name=$(whoami)", "-c user.name=`id -un`",
    "-c user.name=T\\ Y", '-c user.name="T \\"Y\\""', "-c user.name=$'T Y'",
]
GIT_ROWS = [row for row in REFUSED if re.search(r"(?:^|&& |; )(?:\S+ )?git ", row) and "sh -c" not in row and "<<" not in row]
OF_BOTH = _rows(test_guard.test_blocks_each_dangerous_command)


def _before_each_subcommand(command: str, option: str) -> str:
    return re.sub(r"\bgit(?= )", lambda _: f"git {option}", command)


@pytest.mark.parametrize("option", WITH_A_VALUE)
def test_a_quoted_value_hides_no_refused_git_command(world, capsys, option):
    assert [row for row in GIT_ROWS if _judged(world, capsys, _before_each_subcommand(row, option)) != 2] == []
    assert [row for row in OF_BOTH if not git_guard.dangerous(_before_each_subcommand(row, option)) and "sh -c" not in row] == []


@pytest.fixture
def repos(tmp_path, monkeypatch):
    """Repos on their default branch, in folders with a blank in the name:
    the personal account's own, and one of the work account's."""
    world = build(tmp_path, monkeypatch)
    for name, origin in (("my own", REPOS["Kestrel"].replace("Kestrel", "own")), ("at work", REPOS["Playground"].replace("playground", "at-work"))):
        repo = clone(world.code, name, origin)
        git(repo, "checkout", "-q", "-b", "main")
        git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "x")
    (world.code / "at work" / "some where").mkdir()
    return world


IN_THE_FOLDER = [
    'git -C "{}" {}', "git -C '{}' {}", 'git -c user.name="T Y" -C "{}" {}', 'cd "{}" && git -c user.name="T Y" {}', "cd '{}' && git {}",
    'pushd "{}" && git {}', 'sh -c \'git -C "{}" {}\'', "bash <<'EOF'\ngit -C \"{}\" {}\nEOF", 'echo "$(git -C "{}" {})"', 'if git -C "{}" {}; then :; fi',
]


@pytest.mark.parametrize("command", IN_THE_FOLDER)
def test_a_repo_in_a_folder_with_a_blank_is_judged(repos, capsys, command):
    own, work = repos.code / "my own", repos.code / "at work"

    def said(folder, what: str, who: str) -> tuple[int, str]:
        return guard(capsys, command.format(folder.as_posix(), what), repos.home, who)

    for what in ("commit -m x", "push origin feat/x"):
        code, err = said(own, what, repos.work_transcript)
        assert code == 2 and ("can't commit to my own" in err or "can't tell which repo" in err), err
    for who in (repos.work_transcript, repos.personal_transcript):
        code, err = said(work / "some where", "commit -m x", who)
        assert code == 2 and ("main is the default branch" in err or "can't tell which repo" in err), err
        code, err = said(work, "push origin HEAD:main", who)
        assert code == 2 and ("at work needs a reviewer" in err or "can't tell which repo" in err), err
    assert "can't tell" not in said(work, "commit -m x", repos.personal_transcript)[1]
    git(work, "checkout", "-q", "-b", "feat/x")
    assert said(work, "commit -m x", repos.personal_transcript) == (0, "")
    if not command.startswith(("cd", "pushd")):
        assert said(work, "commit -m x", repos.work_transcript) == (0, "")


@pytest.mark.parametrize("command", [
    'git -C "$(git rev-parse --show-toplevel)" commit -m x', "git -C $(pwd) push", 'git -C "$D/my repo" commit -m x', "git -C `pwd` commit -m x",
    "git -C <code>/JAT/some\\ where commit -m x",
])
def test_a_folder_only_the_shell_knows_cant_be_placed(world, capsys, command):
    assert _judged(world, capsys, command) == 2


def test_a_home_nobody_has_cant_be_placed(world, capsys):
    """For the personal account a crash here would skip the review policy."""
    command = "cd ~nobody-here/x && gh pr merge 5"
    assert [call.here for call in git_guard.walk(command, "/srv") if call.program == "gh"] == [None]
    assert _judged(world, capsys, "cd ~nobody-here/x && git push") == 2
    assert _judged(world, capsys, "git -C ~nobody-here/x status") == 0


@pytest.mark.parametrize("command", [
    'git -c user.name="T Y" commit -m "fix: the push --force case"', "git -C '<code>/Playground' commit -m 'say \"git status\"'",
    'git -c user.name="T Y" log -1 && git -c core.x="a b" push', "git commit -m \"it's $(date) o'clock\"", 'git -c "user.name=T Y" remote -v',
    "git -c user.name='T Y' checkout -b x; git -c user.name='T Y' config --get remote.origin.url",
    "> 'a file' ; <<< \"a b\" ; git status > 'a b' 2>&1",
])
def test_ordinary_git_with_quoted_values_runs(world, capsys, command):
    assert _judged(world, capsys, command) == 0
