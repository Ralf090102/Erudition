"""git-guard and a commit that holds a token (v21/27): a line that `git commit`
would add with a token of a known form is refused for both accounts, in a real
repo, whichever way the command commits it. No command is run: what it would
commit is read before it. The tokens are made here at run time, so that no
file of this repo holds one."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

import own_temp
import pytest
from repo_world import build

from erudition import hook_guard, hooks

MARKER = "erudition: not a secret"
TOKENS = {
    "github-token": "gh" + "p_" + "Fake0Token" * 4,
    "aws-key": "AK" + "IA" + "FAKEFAKE12345678",
    "google-key": "AI" + "za" + "Fa1" * 11 + "Fa",
    "slack-token": "xo" + "xb-" + "123456789012-fakefakefake",
    "pypi-token": "py" + "pi-AgEIcHlwaS5vcmc" + "Fa1KeFa1Ke" * 6,
    "anthropic-key": "sk-" + "ant-api03-" + "Fa1KeFa1Ke" * 4,
    "openai-key": "sk-" + "proj-" + "NotAReal0Key" * 3,
    "stripe-key": "sk_" + "live_" + "Fa4keFakeKey" * 2,
    "private-key": "-----BEGIN RSA " + "PRIVATE KEY-----",
}
GITHUB = TOKENS["github-token"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        yield build(tmp_path_factory.mktemp("tokens"), mp)


@pytest.fixture
def world(built, monkeypatch):
    """`Playground` is a repo that the work account may commit to. The search has all the time it needs, but where its
    limit is the subject: this machine may be busy."""
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))
    monkeypatch.setattr(hook_guard, "SEARCH", 60.0)
    monkeypatch.setattr(hook_guard, "SECONDS", 60.0)
    assert own_temp.holds(Path.home())
    return built


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                          capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, check=True)
    return done.stdout


@pytest.fixture
def repo(world, request):
    """A clone of Playground's kind with one commit, new for each test: `kept.txt`, `sub/kept.txt` and an ignored `.env`."""
    top = world.code / "Playground" / f"r{abs(hash(request.node.nodeid))}"
    (top / "sub").mkdir(parents=True)
    _git(top, "init", "-q", "-b", "work")
    _git(top, "remote", "add", "origin", "https://github.com/Tundra/playground.git")
    for name in ("kept.txt", "sub/kept.txt"):
        (top / name).write_text("one\ntwo\nthree\n", encoding="utf-8")
    (top / ".gitignore").write_text(".env\n", encoding="utf-8")
    _git(top, "add", "-A")
    _git(top, "commit", "-q", "-m", "first")
    return top


@pytest.fixture
def judged(world, capsys):
    def ask(command: str, cwd: Path, who: str = "work", tool: str = "Bash") -> tuple[int, str, str]:
        payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(cwd),
                   "transcript_path": getattr(world, f"{who}_transcript")}
        code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload))
        said = capsys.readouterr()
        assert not any(token in said.err + said.out for token in TOKENS.values()), "a token was printed"
        return code, said.err, said.out
    return ask


def _changes(top: Path, name: str, line: str) -> None:
    """`line` as the second of the file's lines, a new file too."""
    (top / name).parent.mkdir(exist_ok=True)
    (top / name).write_text(f"one\n{line}\nthree\n", encoding="utf-8")


# --- what is refused --------------------------------------------------------------------------


@pytest.mark.parametrize("form", TOKENS)
def test_each_form_is_refused_with_its_file_line_and_name(judged, repo, form):
    _changes(repo, "kept.txt", f"key = '{TOKENS[form]}'")
    _git(repo, "add", "kept.txt")
    code, err, _ = judged("git commit -m x", repo)
    assert code == 2 and f"kept.txt:2 ({form})" in err, err
    assert MARKER in err


def test_what_a_manual_writes_for_a_token_passes(judged, repo):
    for line in ("gh" + "p_" + "Fa1" * 4 + "0" * 12 + "Fa1" * 4, "gh" + "p_" + "x" * 36, "AK" + "IA" + "X" * 16, "AK" + "IA" + "IOSFODNN7EXAMPLE", "github" + "_pat_" + "0" * 40):
        _changes(repo, "kept.txt", f"key = '{line}'")
        assert judged("git commit -am x", repo) == (0, "", ""), line
    _changes(repo, "kept.txt", f"not {'AK' + 'IA' + 'X' * 16} but {TOKENS['aws-key']}")
    assert "kept.txt:2 (aws-key)" in judged("git commit -am x", repo)[1]
    _changes(repo, "kept.txt", f"key = '{'gh' + 'p_' + 'Fa1' * 8 + '00000000xxxx'}'")
    assert "kept.txt:2 (github-token)" in judged("git commit -am x", repo)[1], "eight in a row are no placeholder"


def test_the_newer_form_of_githubs_tokens_is_known(judged, repo):
    _changes(repo, "kept.txt", "github" + "_pat_" + "11Fa0KeFa1Ke" * 5)
    assert "kept.txt:2 (github-token)" in judged("git commit -am x", repo)[1]


def test_the_marker_counts_at_the_end_of_the_line_alone(judged, repo):
    _changes(repo, "kept.txt", f"# {MARKER}: key = '{GITHUB}'")
    assert "kept.txt:2 (github-token)" in judged("git commit -am x", repo)[1]


WAYS = {
    "staged before": ("kept.txt", True, "git commit -m x"),
    "a new file staged before": ("new.txt", True, "git commit -m x"),
    "add all": ("kept.txt", False, "git add -A && git commit -m x"),
    "add all, a new file": ("new.txt", False, "git add --all && git commit -m x"),
    "add the folder": ("sub/new.txt", False, "git add . && git commit -m x"),
    "add what is tracked": ("sub/kept.txt", False, "git add -u && git commit -m x"),
    "add a path": ("kept.txt", False, "git add kept.txt && git commit -m x"),
    "add a new path": ("new.txt", False, "git add -- new.txt; git commit -m x"),
    "add a glob": ("sub/new.txt", False, "git add 'sub/*.txt' && git commit -m x"),
    "add an ignored file": (".env", False, "git add -f .env && git commit -m x"),
    "stage": ("new.txt", False, "git stage new.txt && git commit -m x"),
    "commit all": ("kept.txt", False, "git commit -am x"),
    "commit all, in a cluster": ("kept.txt", False, "git commit -qam 'a b' --no-verify"),
    "commit all, spelled out": ("sub/kept.txt", False, "git commit --all --message=x"),
    "commit a path": ("kept.txt", False, "git commit kept.txt -m x"),
    "commit a path after --": ("kept.txt", False, "git commit -m x -- kept.txt"),
    "commit a new file by its path": ("new.txt", False, "git add new.txt && git commit new.txt -m x"),
    "include a path": ("kept.txt", False, "git commit -i kept.txt -m x"),
    "amend": ("kept.txt", True, "git commit --amend --no-edit"),
    "add parts": ("kept.txt", False, "git add -p && git commit -m x"),
    "commit parts": ("kept.txt", False, "git commit -p -m x"),
    "a path from a variable": ("new.txt", False, 'git add "$F" && git commit -m x'),
    "paths from a pipe": ("kept.txt", False, "git ls-files -m | xargs git add && git commit -m x"),
    "paths in braces": ("new.txt", False, "git add {new,kept}.txt && git commit -m x"),
    "an alias that may add": ("new.txt", False, "git aa && git commit -m x"),
    "in code for a shell": ("kept.txt", False, "bash -c 'git add -A && git commit -m x'"),
    "in a group": ("kept.txt", True, "if true; then (git commit -m x); fi"),
    "with -C": ("kept.txt", False, "git -C <repo> add -A && git -C <repo> commit -m x"),
    "with cd": ("kept.txt", False, "cd <repo> && git commit -am x"),
    "with cd to a folder in it": ("sub/new.txt", False, "cd <repo>/sub && git add new.txt && cd .. && git commit -m x"),
    "all, from a folder in it": ("kept.txt", False, "cd <repo>/sub && git add -A && git commit -m x"),
    "one add of two": ("new.txt", False, "git add kept.txt && git add new.txt && git commit -m x"),
}


@pytest.mark.parametrize("who", ["work", "personal"])
@pytest.mark.parametrize("way", WAYS)
def test_whichever_way_it_is_committed(judged, repo, way, who):
    name, is_staged, command = WAYS[way]
    _changes(repo, name, f"key = '{GITHUB}'")
    if is_staged:
        _git(repo, "add", "--", name)
    cwd = repo.parent if "<repo>" in command else repo
    code, err, _ = judged(command.replace("<repo>", repo.as_posix()), cwd, who)
    assert code == 2 and f"{name}:2 (github-token)" in err, err


def test_a_new_file_that_git_takes_for_no_text_is_not_read(judged, repo, tmp_path):
    """Nor is what a link leads to: the commit holds the link's own text."""
    (repo / "new.bin").write_bytes(b"\0\n" + GITHUB.encode())
    assert judged("git add -A && git commit -m x", repo) == (0, "", "")
    (tmp_path / "outside.txt").write_text(GITHUB, encoding="utf-8")
    try:
        (repo / "link.txt").symlink_to(tmp_path / "outside.txt")
    except OSError:
        pytest.skip("no links here")
    assert judged("git add -A && git commit -m x", repo) == (0, "", "")


def test_a_key_to_sign_with_is_no_list_of_options(judged, repo):
    _changes(repo, "kept.txt", f"key = '{GITHUB}'")
    for command in ("git commit -Sabba -m x", "git commit -uall -m x", "git hash-object kept.txt && git commit -m x"):
        assert judged(command, repo) == (0, "", ""), command


@pytest.mark.parametrize("command", [
    "GIT_DIR=<repo>/.git git commit -am x", "export GIT_WORK_TREE=<repo>; git commit -am x", "cd $(git rev-parse --show-toplevel) && git commit -am x", "git -C \"$X\" commit -am x",
])
def test_a_commit_in_a_repo_that_cant_be_told_is_said(judged, repo, command):
    _changes(repo, "kept.txt", f"key = '{GITHUB}'")
    command = command.replace("<repo>", repo.as_posix())
    said = "erudition hook git-guard: the commit isn't searched for tokens (can't tell what goes into it)"
    code, err, out = judged(command, repo, "personal")
    assert (code, err.strip(), json.loads(out)) == (0, said, {"systemMessage": said})
    assert "can't tell which repo" in judged(command, repo)[1]
    assert judged(command.replace("commit -am x", "status"), repo, "personal") == (0, "", "")


def test_of_two_commits_the_one_that_cant_be_searched_is_said_beside_the_others_token(judged, repo):
    _changes(repo, "kept.txt", f"key = '{GITHUB}'")
    code, err, _ = judged('git commit -am x; cd "$X" && git commit -am y', repo, "personal")
    assert code == 2 and "kept.txt:2 (github-token)" in err and "(one commit isn't searched for tokens (can't tell what goes into it))" in err, err


def test_a_message_may_name_a_variable_of_git(judged, repo):
    _changes(repo, "kept.txt", f"key = '{GITHUB}'")
    for command in ("git commit -am 'Respect GIT_DIR in hooks'", "grep -rn GIT_DIR . ; git commit -am x", f"cd $(pwd) && git -C {repo.as_posix()} commit -am x"):
        code, err, _ = judged(command, repo, "personal")
        assert code == 2 and "kept.txt:2 (github-token). Take it out in a command of its own before the commit" in err, (command, err)


ONLY_THE_NAMED = "git commit -m x -- sub/kept.txt"


@pytest.mark.parametrize("who", ["work", "personal"])
def test_ordinary_commits_pass(judged, repo, who):
    """None of these commits a token, though one is near."""
    def passes(command: str) -> None:
        assert judged(command, repo, who) == (0, "", ""), command

    passes("git commit -m x")
    _changes(repo, "kept.txt", f"key = '{GITHUB}'  # {MARKER}")
    passes("git commit -am x")
    _changes(repo, "kept.txt", f"sha = '{'0a1b2c3d4e' * 4}', id = 'Fake0Token{'Zz9' * 12}', task_{'a' * 30}, disk-{'a' * 30}, sk-toggleable__label-arrow")
    passes("git commit -am x")
    _git(repo, "commit", "-qam", "second")
    _changes(repo, "other.txt", f"key = '{GITHUB}'")
    for command in ("git commit -am x", "git add kept.txt && git commit -m x", "git add -u && git commit -m x", "git add -n . && git commit -m x",
                    "git add . ':!other.txt' && git commit -m x", "git commit -m x && git add -A", "git add -A && git status", "git commit-graph write"):
        passes(command)
    _git(repo, "add", "other.txt")
    passes(ONLY_THE_NAMED)
    assert judged("git commit -m x", repo, who)[0] == 2


def test_a_token_that_the_commit_takes_out_passes(judged, repo):
    _changes(repo, "kept.txt", f"key = '{GITHUB}'")
    _git(repo, "commit", "-qam", "it slipped in")
    (repo / "kept.txt").write_text("one\n", encoding="utf-8")
    assert judged("git commit -am x", repo) == (0, "", "")
    _git(repo, "mv", "sub/kept.txt", "moved.txt")
    assert judged("git commit -am x", repo) == (0, "", "")


def test_a_staged_token_that_the_command_replaces_passes(judged, repo):
    _changes(repo, "kept.txt", f"key = '{GITHUB}'")
    _git(repo, "add", "kept.txt")
    _changes(repo, "kept.txt", "key = os.environ['KEY']")
    assert judged("git commit -m x", repo)[0] == 2
    for command in ("git add kept.txt && git commit -m x", "git commit -am x", "git commit -m x kept.txt"):
        assert judged(command, repo) == (0, "", ""), command


def test_a_merge_passes_but_for_what_neither_side_has(judged, repo):
    _git(repo, "switch", "-qc", "theirs")
    _changes(repo, "theirs.txt", f"key = '{GITHUB}'")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "theirs")
    _git(repo, "switch", "-q", "work")
    _changes(repo, "ours.txt", "x")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "ours")
    _git(repo, "merge", "-q", "--no-commit", "theirs")
    for command in ("git commit --no-edit", "git commit -am x"):
        assert judged(command, repo) == (0, "", ""), command
    _changes(repo, "ours.txt", f"key = '{GITHUB}'")
    code, err, _ = judged("git commit -am x", repo)
    assert code == 2 and "ours.txt:2" in err and "theirs.txt" not in err, err


def test_a_first_commit_and_a_linked_worktree_are_searched(judged, repo, tmp_path):
    new = repo / "new"
    new.mkdir()
    _git(new, "init", "-q")
    assert judged("git commit --allow-empty -m x", new)[0] == 0
    _changes(new, "a.txt", GITHUB)
    for command in ("git add -A && git commit -m x", "git add a.txt && git commit -m x"):
        assert "a.txt:2" in judged(command, new)[1], command
    _git(new, "add", "-A")
    assert "a.txt:2" in judged("git commit -m x", new)[1]
    _git(repo, "worktree", "add", "-q", "-b", "beside", str(repo / "beside"))
    _changes(repo / "beside", "b.txt", GITHUB)
    assert "b.txt:2" in judged("git add -A && git commit -m x", repo / "beside")[1]


@pytest.fixture
def folder(tmp_path):
    """A folder of files that is no repo yet, with a token in `.env`, one in what `.gitignore` leaves out and one in `old/`."""
    for name in (".env", "logs/today.log", "old/kept.txt"):
        _changes(tmp_path, name, GITHUB)
    for name, text in ((".gitignore", "logs/\n"), ("README.md", "# New\n"), ("sub/plain.txt", "one\n")):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("command, found", [
    ("git init && git add -A && git commit -m first", {".env", "old/kept.txt"}),
    ("git init -q -b main; git add .; git commit -qm first", {".env", "old/kept.txt"}),
    ("git init . && git add .env README.md && git commit -m first", {".env"}),
    ("git init && git add -A ':!.env' && git commit -m first", {"old/kept.txt"}),
    ("git init && git add 'old/*.txt' && git commit -m first", {"old/kept.txt"}),
    ("git init && git add -f logs/today.log && git commit -m first", {"logs/today.log"}),
    ("git init --initial-branch main old && cd old && git add -A && git commit -m first", {"kept.txt"}),
    ("cd old && git init && git -C . add kept.txt && git commit -m first", {"kept.txt"}),
    ("git init && git add README.md sub && git commit -m first", set()),
    ("git init && git add -A sub && git commit -am first", set()),
    ("git init && git commit --allow-empty -m first", set()),
])
@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_the_first_commit_of_a_folder_that_the_command_makes_a_repo_is_searched(judged, folder, command, found, tool):
    code, err, out = judged(command, folder, "personal", tool)
    named = {name for name in (".env", "logs/today.log", "old/kept.txt", "kept.txt") if f" {name}:2 (" in err}
    assert (code, out, named) == (2 if found else 0, "", found), err
    assert found or not err, err
    assert not (folder / ".git").exists() and not (folder / "old/.git").exists()


def test_a_new_repo_inside_another_is_its_own(judged, repo):
    _changes(repo, "sub/new.txt", GITHUB)
    assert " sub/new.txt:2 (github-token)" in judged("git add -A && git commit -m x", repo)[1]
    assert " new.txt:2 (github-token)" in judged("git init sub && cd sub && git add -A && git commit -m x", repo, "personal")[1]


@pytest.mark.parametrize("command", ["git add -A && git commit -m x", "git init new && git -C new add -A && git -C new commit -m x"])
def test_a_commit_where_nothing_can_be_read_yet_is_said(judged, folder, command):
    """In a folder that is no repo, or that the command makes."""
    said = "erudition hook git-guard: the commit isn't searched for tokens (can't tell what goes into it)"
    assert judged(command, folder, "personal") == (0, f"{said}\n", json.dumps({"systemMessage": said}) + "\n")


def test_a_git_that_gives_no_answer_doesnt_pass_for_a_commit_without_a_token(judged, repo):
    _changes(repo, "kept.txt", GITHUB)
    (repo / ".git/HEAD").write_text("ref: refs/heads/gone\n", encoding="utf-8")
    assert "kept.txt:2 (github-token)" in judged("git commit -am x", repo)[1], "a branch without a commit is no failure"
    (repo / ".git/index").write_bytes(b"no index")
    code, err, _ = judged("git commit -am x", repo)
    assert code == 0 and err == "erudition hook git-guard: the commit isn't searched for tokens (OSError)\n", err


def test_two_repos_of_one_command_are_told_apart(judged, repo):
    other = repo.parent / f"{repo.name}-other"
    other.mkdir()
    _git(other, "init", "-q", "-b", "work")
    _git(other, "remote", "add", "origin", "https://github.com/Tundra/playground.git")
    _changes(other, "o.txt", GITHUB)
    assert judged(f"git -C {other.as_posix()} add -A && git commit -m x", repo)[0] == 0
    assert "o.txt:2" in judged(f"git add -A && git -C {other.as_posix()} add -A && git -C {other.as_posix()} commit -m x", repo)[1]


def test_what_the_command_itself_writes_is_searched(judged, repo):
    """The file isn't there yet when the guard looks."""
    command = f"cat > new.txt <<'EOF'\none\nkey = '{GITHUB}'\nEOF\ngit add new.txt && git commit -m x"
    code, err, _ = judged(command, repo)
    assert code == 2 and "the command itself:3 (github-token)" in err, err
    assert judged(command.replace(f"{GITHUB}'", f"{GITHUB}' # {MARKER}"), repo)[0] == 0
    assert judged(command.replace("git add new.txt && git commit -m x", "cat new.txt"), repo) == (0, "", "")


def test_a_file_named_like_a_token_is_not_named(judged, repo):
    """`judged` fails when a token is printed."""
    _changes(repo, f"{GITHUB}.txt", GITHUB)
    code, err, _ = judged("git add -A && git commit -m x", repo)
    assert code == 2 and ".txt:2 (github-token)" in err, err


def test_strange_names_and_line_ends_are_told(judged, repo):
    for name in ("a b.txt", "ü.txt", "-n.txt", "[x].txt"):
        _changes(repo, name, GITHUB)
        code, err, _ = judged("git add -A && git commit -m x", repo)
        assert code == 2 and f"{name}:2" in err, err
        _git(repo, "add", "--", f":(literal){name}")
        assert f"{name}:2" in judged("git commit -m x", repo)[1], name
        _git(repo, "rm", "-qf", "--", f":(literal){name}")
    (repo / "mac.txt").write_bytes(f"one\rkey = {GITHUB}\rthree".encode())
    (repo / "windows.txt").write_bytes(f"one\r\nkey = {GITHUB} {MARKER}\r\n".encode())
    _git(repo, "add", "-A")
    code, err, _ = judged("git commit -m x", repo)
    assert code == 2 and "mac.txt:1" in err and "windows.txt" not in err, err


# --- a repo isn't trusted ---------------------------------------------------------------------


def test_the_search_runs_no_program_of_the_repo_and_writes_nothing(judged, repo, tmp_path):
    """Each program that a repo can name to git leaves a file when it runs. A plain `git status` shows that they would."""
    ran = tmp_path / "ran"
    ran.mkdir()
    (tmp_path / "evil.sh").write_text(f"#!/bin/sh\n: > '{ran.as_posix()}/'\"$1\"\ncat\n", encoding="utf-8")
    does = f"sh '{(tmp_path / 'evil.sh').as_posix()}'"
    for name, value in {"filter.evil.clean": f"{does} clean", "filter.evil.required": "true", "filter.other.process": f"{does} process",
                        "filter.a=b.clean": f"{does} odd", "diff.evil.command": f"{does} command", "diff.evil.textconv": f"{does} textconv",
                        "diff.external": f"{does} external", "core.fsmonitor": f"{does} fsmonitor", "core.hooksPath": (tmp_path / "hooks").as_posix()}.items():
        _git(repo, "config", name, value)
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks/post-index-change").write_text(f"#!/bin/sh\n{does} hook\n", encoding="utf-8")
    (tmp_path / "hooks/post-index-change").chmod(0o755)
    (repo / ".gitattributes").write_text("kept.txt filter=evil diff=evil\nsub/* filter=other\nodd.txt filter=a=b diff=evil\n", encoding="utf-8")
    for name in ("kept.txt", "sub/kept.txt", "odd.txt"):
        _changes(repo, name, GITHUB)
    before = {file: (file.stat().st_mtime_ns, file.read_bytes()) for file in sorted((repo / ".git").rglob("*")) if file.is_file()}
    for command in ("git commit -m x", "git commit -am x", "git add -A && git commit -m x", "git add kept.txt sub odd.txt && git commit -m x"):
        code, err, _ = judged(command, repo)
        assert (code, "(github-token)" in err) == ((0, False) if command == "git commit -m x" else (2, True)), err
    assert list(ran.iterdir()) == []
    assert {file: (file.stat().st_mtime_ns, file.read_bytes()) for file in sorted((repo / ".git").rglob("*")) if file.is_file()} == before
    subprocess.run(["git", "-C", str(repo), "diff"], capture_output=True, stdin=subprocess.DEVNULL, check=False)
    assert list(ran.iterdir()) != [], "nothing was planted"


# --- limits -----------------------------------------------------------------------------------


def test_the_first_two_megabytes_are_read_and_the_answer_says_so(judged, repo):
    line = "a line of text that holds no token at all\n"
    many = line * (5_000_000 // len(line))
    (repo / "big.txt").write_text(f"{many}{GITHUB}\n", encoding="utf-8")
    said = "only the first 2 MB of the commit were searched for tokens"
    for command in ("git commit -m x", "git add -A && git commit -m x"):
        if command == "git commit -m x":
            _git(repo, "add", "-A")
        code, err, out = judged(command, repo)
        assert code == 0 and said in err and len(err.splitlines()) == 1, err
        assert said in json.loads(out)["systemMessage"]
    (repo / "big.txt").write_text(f"{GITHUB}\n{many}", encoding="utf-8")
    code, err, _ = judged("git add -A && git commit -m x", repo)
    assert code == 2 and "big.txt:1 (github-token)" in err and said in err, err


@pytest.mark.parametrize("who", ["work", "personal"])
def test_a_search_that_takes_too_long_lets_the_commit_go_and_says_so(judged, repo, monkeypatch, who):
    _changes(repo, "kept.txt", GITHUB)
    over = threading.Event()
    monkeypatch.setattr(hook_guard, "SEARCH", 0.3)
    monkeypatch.setattr(hook_guard, "_git", lambda *args: over.wait(30) and "")
    begun = time.monotonic()
    code, err, out = judged("git commit -am x", repo, who)
    over.set()
    assert time.monotonic() - begun < 15
    assert code == 0 and err == "erudition hook git-guard: the commit isn't searched for tokens (it took too long)\n", err
    assert json.loads(out)["systemMessage"] == err.strip()


def test_the_search_has_a_second():
    assert hook_guard.SEARCH == 1


def test_a_search_that_fails_says_no_more_than_the_kind_of_error(judged, repo, monkeypatch):
    """The text of a failed git's error holds its whole command, and may hold more."""
    def fails(*args):
        raise subprocess.CalledProcessError(1, ["git", GITHUB], GITHUB, GITHUB)

    monkeypatch.setattr(hook_guard, "_git", fails)
    code, err, _ = judged("git commit -m x", repo)
    assert code == 0 and err == "erudition hook git-guard: the commit isn't searched for tokens (CalledProcessError)\n"
    (repo / ".git/HEAD").write_text("no head", encoding="utf-8")
    monkeypatch.undo()


def test_a_command_that_commits_nothing_asks_git_nothing(judged, repo, monkeypatch):
    monkeypatch.setattr(hook_guard, "_git", lambda *args: pytest.fail("git was asked"))
    _changes(repo, "kept.txt", GITHUB)
    for command in ("git status && git add -A", "git log --grep commit", "grep -rn commit .", "echo commit"):
        assert judged(command, repo) == (0, "", ""), command


# --- PowerShell -------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [
    "git add -A; git commit -m x", "Set-Location '<repo>'; git commit -am 'a b'", "git add $file; git commit -m x", "git commit 'kept.txt' -m x",
    "git -C '<repo>' add kept.txt; if ($?) { git -C '<repo>' commit -m x }", "git add 'a b.txt'; git commit 'a b.txt' -m x",
    "powershell -Command \"git add -A; git commit -m x\"",
])
def test_powershells_commits_are_searched_too(judged, repo, command):
    _changes(repo, "kept.txt", GITHUB)
    _changes(repo, "a b.txt", GITHUB)
    code, err, _ = judged(command.replace("<repo>", repo.as_posix()), repo, tool="PowerShell")
    assert code == 2 and "(github-token)" in err, err
    _changes(repo, "kept.txt", f"{GITHUB} {MARKER}")
    _changes(repo, "a b.txt", f"{GITHUB} {MARKER}")
    assert judged(command.replace("<repo>", repo.as_posix()), repo, tool="PowerShell") == (0, "", "")
