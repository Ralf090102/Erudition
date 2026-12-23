"""What a thread's Story says of a shell command (v19/04): its first line for
the personal account, only words of fixed lists for any other."""

from __future__ import annotations

import secrets
from typing import NamedTuple

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from erudition import commands, shellfiles

NAMED = {
    "git push origin client-x": "git push",
    "git frobnicate x": "git",
    "git -C /code/acme-app status": "git status",
    "git -c user.name=acme commit -m x": "git commit",
    "gh -R acme/app pr list": "gh pr",
    "kubectl -n acme-prod get pods": "kubectl get",
    "uv run pytest -q": "uv run pytest",
    "uv run --with acme-pkg pytest": "uv run pytest",
    "uv run acme_job.py": "uv run a script",
    "uv run python -m pytest": "uv run python -m pytest",
    "uv run \\\n  pytest": "uv run pytest",
    "uv run \\\r\n  pytest": "uv run pytest",
    "uv run -m pytest": "uv run a script",
    "uv run": "uv run",
    "python -m acme.job": "python -m a script",
    "python -u -m pytest": "python -m pytest",
    "npx vitest run": "npx a script",
    "npx @acme/deploy": "npx a script",
    "npm run acme-build": "npm run",
    "./acme-prod-migrate.sh": "a script",
    '"/Clients/Acme Corp/run"': "a script",
    'TOKEN="a b" curl x': "curl",
    "cd /code && FOO=1 make build": "make",
    "cd /code; ls": "ls",
    "(cd acme && git log)": "git log",
    "for f in acme/*; do grep x $f; done": "grep",
    "time python acme.py": "python",
    "env sudo docker compose up": "docker compose",
    "sudo -u acme git status": "git status",
    "timeout 60 pytest -q": "pytest",
    "nice -n 10 make": "make",
    "cat secrets.txt | grep key": "cat",
    "cat <<'EOF' > acme.txt\nrm -rf acme\nEOF": "cat",
    "# build acme\npytest -q": "pytest",
    'echo "unclosed': "echo",
    "export ACME=1": "a command",
    "": "a command",
    "\n \n": "a command",
    "/opt/acme/bin/git status": "git status",
    "git -C '' status": "git status",
    "uvx --from acme-tools ruff check": "uvx ruff",
    "uv run " * 400 + "pytest": "uv run uv run uv run",
    "uv --project /code/acme run --directory acme --group acme --extra acme pytest": "uv run pytest",
    "docker -H acme --context acme ps": "docker ps",
    "git --git-dir acme/.git --work-tree acme diff": "git diff",
    "pnpm exec acme && ls": "pnpm exec a script",
    "pnpm dlx vitest": "pnpm dlx a script",
    "npm exec -- tar acme": "npm exec tar",
    "python3 -m pip install acme": "python3 -m pip",
    "! grep -q acme x": "grep",
    "{ git log; }": "git log",
    "nohup make acme &": "make",
    "cd acme || exit 1; make": "make",
    "while :; do git fetch acme; done": "git fetch",
}


@pytest.mark.parametrize("command, said", NAMED.items(), ids=[command[:40] for command in NAMED])
def test_an_account_reads_words_of_fixed_lists(command, said):
    assert commands.named(command) == said


WORDS = {"a", "script", "command", "-m", *commands.KNOWN_TOOLS, *(word for words in commands.SUBCOMMANDS.values() for word in words)}


@settings(max_examples=400, deadline=None)
@given(st.lists(st.tuples(st.sampled_from([*NAMED, *(f"acme{sign}" for sign in "'\"\\;&|()#=$ \n")]), st.integers(0, 60),
                          st.integers(0, 60)), max_size=5))
def test_no_other_word_is_ever_said(pieces):
    """The table's commands, cut anywhere and put together."""
    said = commands.named("".join(command[start:start + length] for command, start, length in pieces))
    assert set(said.split()) <= WORDS and len(said) < 80


def test_the_personal_page_reads_the_first_line():
    assert commands.first_line("git log origin client-x") == "git log origin client-x"
    assert commands.first_line("\n  \n  cd /code && make\n") == "cd /code && make"
    assert commands.first_line("cat <<'EOF' > a.txt\nhi\nEOF") == "cat <<'EOF' > a.txt…"
    assert commands.first_line("x" * 200) == "x" * 200
    assert commands.first_line("x" * 300) == "x" * 200 + "…"
    assert commands.first_line(" \n") == "a command"


def test_a_word_too_long_to_read_is_left_out():
    """`redact` takes 20 seconds for a file of 60,000 hex digits on a line."""
    assert commands.first_line(f"echo {'1a' * 30_000} | xxd -r -p > logo.png") == "echo…"
    assert commands.first_line(f"curl -H 'Authorization: Bearer {'1a' * 600}' x") == "curl -H 'Authorization: Bearer…"
    assert commands.first_line("1a" * 30_000) == "a command"


@pytest.mark.parametrize("before", [0, 170, 186])
def test_a_secret_is_masked_also_where_the_line_is_cut(before):
    secret = secrets.token_hex(24)
    said = commands.first_line(f"{'x' * before} API_KEY={secret} make")
    assert len(said) <= 201 and secret[:4] not in said
    assert before or said == "API_KEY=[REDACTED:secret-assignment] make"


class Told(NamedTuple):
    """A command and what a thread's Story makes of it (v21/04): the files it
    read, those it only searched, whether it is routine, and what an account
    reads of it."""

    command: str
    read: str = ""
    searched: str = ""
    routine: bool = False
    named: str = ""


TOLD = [
    # What it reads and what it only searches.
    Told("cat a.md b.md", read="a.md b.md", routine=True, named="cat"),
    Told("grep x a.md | head", searched="a.md", routine=True, named="grep"),
    Told("egrep x a.md; fgrep y b.md; rg z c.md", searched="a.md b.md c.md", routine=True, named="a script"),
    Told("grep x a.md && cat a.md", read="a.md", routine=True, named="grep"),
    Told("cat a.md | grep x", read="a.md", routine=True, named="cat"),
    Told("grep -c x a.md b.md; tail -3 b.md", read="b.md", searched="a.md", routine=True, named="grep"),
    Told("sed -n 1,5p a.md", read="a.md", routine=True, named="sed"),
    Told("cd specs && head -40 plan.md 2>/dev/null", read="specs/plan.md", routine=True, named="head"),
    Told("git show HEAD:specs/a.md", read="specs/a.md", routine=True, named="git show"),
    Told("wc -l a.md; ls -la; pwd", routine=True, named="wc"),
    Told('echo "$(cat a.md)"', read="a.md", routine=True, named="echo"),
    Told("for f in a b; do cat $f.md; done", routine=True, named="cat"),
    Told("less a.md", read="a.md", named="a script"),
    Told("cat a.md | python3 -c 'print(1)'", read="a.md", named="python3"),
    # What a redirect, `tee` or an option writes.
    Told("cat <<EOF > a.md\nhello\nEOF", named="cat"),
    Told("cat a.md > b.md", read="a.md", named="cat"),
    Told("echo x >> a.md", named="echo"),
    Told("ls > 1", named="ls"),
    Told("ls 2> errors.log", named="ls"),
    Told("ls &> all.log", named="ls"),
    Told("ls >/dev/null 2>&1", routine=True, named="ls"),
    Told("echo failed >&2", routine=True, named="echo"),
    Told("echo x | tee a.md", named="a script"),
    Told("sed -i s/a/b/ a.md", named="sed"),
    Told("sed -Ei.bak s/a/b/ a.md", named="sed"),
    Told("sed --in-place s/a/b/ a.md", named="sed"),
    Told("sort -o a.txt a.txt", named="sort"),
    Told("sort -uoa.txt b.txt", named="sort"),
    Told("sort --output=a.txt b.txt", named="sort"),
    Told("find . -name '*.md' | sort | head -5", routine=True, named="find"),
    Told("find . -delete", named="find"),
    Told("find . -name x -exec rm {} \\;", named="find"),
    Told("find . -execdir rm {} +", named="find"),
    Told("find . -ok rm {} \\;", named="find"),
    Told("find . -okdir rm {} \\;", named="find"),
    Told("find . -fprint out", named="find"),
    Told("find . -fprintf out %p", named="find"),
    Told("find . -fls out", named="find"),
    Told("awk -F, '{print $1}' a.csv", read="a.csv", routine=True, named="awk"),
    Told("awk '$3 >= 5 || $1 > 2 {n++} END {print n}' a.txt", read="a.txt", routine=True, named="awk"),
    Told("""awk '{system("rm " $1)}' a.txt""", read="a.txt", named="awk"),
    Told("""awk '{"date" | getline d; print d}' a.txt""", read="a.txt", named="awk"),
    Told("""awk '{print $1 | "sh"}' a.txt""", read="a.txt", named="awk"),
    Told("""awk '{print $1 > "b.txt"}' a.txt""", read="a.txt", named="awk"),
    Told("""awk '{print "a;" > "b.txt"}' a.txt""", read="a.txt", named="awk"),
    Told("awk -f job.awk a.txt", read="a.txt", named="awk"),
    # git, form by form.
    Told("git status && git diff --stat | tail -3 && git log --oneline -5", routine=True, named="git status"),
    Told("git add -A && git commit -m x", named="git commit"),
    Told("git merge main", routine=True, named="git merge"),
    Told("git merge --abort", named="git merge"),
    Told("git diff --output=a.patch", named="git diff"),
    Told("git -C ../other fetch origin", routine=True, named="git fetch"),
    Told("git -c alias.x='!rm x' status", named="git status"),
    Told("git checkout main", routine=True, named="git checkout"),
    Told("git checkout -b fix/x", routine=True, named="git checkout"),
    Told("git checkout main 2>&1 | tail -1", routine=True, named="git checkout"),
    Told("git checkout -- .", named="git checkout"),
    Told("git checkout .", named="git checkout"),
    Told("git checkout -- main", named="git checkout"),
    Told("git checkout HEAD src", named="git checkout"),
    Told("git checkout src/app.py", named="git checkout"),
    Told("git checkout src/", named="git checkout"),
    Told("git checkout $WHAT", named="git checkout"),
    Told("git checkout -f main", named="git checkout"),
    Told("git checkout -qf main", named="git checkout"),
    Told("git checkout --force main", named="git checkout"),
    Told("git switch -c fix/x", routine=True, named="git switch"),
    Told("git switch -f main", named="git switch"),
    Told("git switch --force main", named="git switch"),
    Told("git switch -C fix/x", named="git switch"),
    Told("git switch --discard-changes main", named="git switch"),
    Told("git branch -vv --merged", routine=True, named="git branch"),
    Told("git branch -d x", named="git branch"),
    Told("git branch -rD x", named="git branch"),
    Told("git branch -m x y", named="git branch"),
    Told("git branch -M x y", named="git branch"),
    Told("git branch -f x HEAD~3", named="git branch"),
    Told("git branch --delete x", named="git branch"),
    Told("git worktree add ../x -b x", routine=True, named="git worktree"),
    Told("git worktree remove ../x", named="git worktree"),
    Told("git worktree prune", named="git worktree"),
    Told("git tag v1 && git tag -l", routine=True, named="git tag"),
    Told("git tag -d v1", named="git tag"),
    Told("git tag -f v1", named="git tag"),
    Told("git remote; git remote -v; git remote show origin; git remote get-url origin", routine=True, named="git remote"),
    Told("git remote remove origin", named="git remote"),
    Told("git remote -v update", named="git remote"),
    Told("git push", named="git push"),
    Told("git reset --hard", named="git reset"),
    Told("git stash", named="git stash"),
    # What can stand behind a routine word.
    Told("rm -r x", named="rm"),
    Told("ls; rm x", named="rm"),
    Told('echo "$(rm x)"', named="rm"),
    Told("ls | xargs rm", named="a script"),
    Told("cd build && (ls; make)", named="make"),
    Told("ls() { rm x; }; ls", named="ls"),
    Told("ls() ( rm x )\nls", named="ls"),
    Told("case $1 in a) rm b;; esac; ls", named="rm"),
    Told("trap 'rm x' EXIT; ls", named="ls"),
    Told(". ./env.sh; ls", named="ls"),
    Told("./ls x", named="ls"),
    Told("/bin/ls x", routine=True, named="ls"),
    Told("$TOOL x", named="a script"),
    Told("timeout 5 grep -q x a.txt", searched="a.txt", routine=True, named="grep"),
    Told("sudo ls", named="ls"),
    Told("sudo -n rm ls", named="ls"),
    Told("cat <<'EOF' | python3 -\nls\nEOF", named="python3"),
    Told("mkdir -p a && cp x a/ && mv y a/ && chmod +x a/y && ln -s a b && touch c", routine=True, named="mkdir"),
    Told("ls -l \\\n  build", routine=True, named="ls"),
    Told("# see the notes \\\nrm x", named="rm"),
    # What can't be read, and what holds nothing to run.
    Told("cat 'a.md", named="cat"),
    Told("make && cat $(ls", named="make"),
    Told("", named="a command"),
]
POWERSHELL = [
    Told("Get-Content a.md", read="a.md"),
    Told("Select-String x a.md; gc b.md", read="b.md", searched="a.md"),
    Told("Select-String x a.md; type a.md", read="a.md"),
]


def files(names: str) -> set[str]:
    return {f"/code/widget/{name}" for name in names.split()}


@pytest.mark.parametrize("told", [*TOLD, *POWERSHELL], ids=lambda told: told.command[:40])
def test_a_command_reads_and_searches_these_files(told):
    found = shellfiles.reads(told.command, "/code/widget", powershell=told in POWERSHELL)
    assert {one.path for one in found if not one.searched} == files(told.read)
    assert {one.path for one in found if one.searched} == files(told.searched)


@pytest.mark.parametrize("told", TOLD, ids=lambda told: told.command[:40])
def test_only_a_command_that_can_destroy_nothing_is_routine(told):
    assert commands.is_routine(told.command) is told.routine


@pytest.mark.parametrize("told", TOLD, ids=lambda told: told.command[:40])
def test_an_account_reads_the_first_part_that_is_not_routine(told):
    assert commands.named(told.command) == told.named


def test_a_powershell_command_that_reads_is_not_routine():
    assert not commands.is_routine("Get-Content a.md")


@pytest.mark.parametrize("command, answers", [
    ("grep -q x a.md", True), ("egrep x a", True), ("fgrep x a", True), ("rg x", True), ("diff a b", True), ("cmp a b", True),
    ("which uv", True), ("git diff --exit-code", True), ("git -C ../other diff --quiet 2>/dev/null", True),
    ("cd specs && cat a.md | grep x", True), ("ls; timeout 5 grep x $(ls build)", True), ("grep x a.md # nothing\n", True),
    ("grep x a.md | head", False), ("grep x a.md; ls build", False), ("echo $(grep x a.md)", False), ("git log | cat", False),
    ("git status", False), ("ls build", False), ("grep 'x", False), ("cd build", False), ("", False),
])
def test_the_last_program_says_whether_its_failure_is_an_answer(command, answers):
    assert commands.answers_by_failing(command) is answers
