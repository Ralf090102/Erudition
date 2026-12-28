"""What a thread's Story says of a shell command (v19/04): its first line for
the personal account, only words of fixed lists for any other."""

from __future__ import annotations

import secrets
from typing import NamedTuple

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from erudition import commands, shellfiles, shellread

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
    Told("ls() { rm x; }; ls", named="rm"),
    Told("ls() ( rm x )\nls", named="rm"),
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
    # A checkout of files, not of a branch.
    Told("git checkout *", named="git checkout"),
    Told("git checkout 'src/*'", named="git checkout"),
    Told("git checkout [ab]?", named="git checkout"),
    Told("git checkout {a,b}", named="git checkout"),
    Told("git checkout Makefile", named="git checkout"),
    Told("git checkout docker/Dockerfile", named="git checkout"),
    Told("git checkout -q LICENSE", named="git checkout"),
    Told("git checkout feature/x", routine=True, named="git checkout"),
    Told("git checkout src", routine=True, named="git checkout"),
    Told("git checkout HEAD~1", routine=True, named="git checkout"),
    Told("git checkout -", routine=True, named="git checkout"),
    Told("git checkout -b x origin/main", routine=True, named="git checkout"),
    Told("git checkout -b x --force", named="git checkout"),
    Told("git checkout -m main", named="git checkout"),
    Told("git checkout -qm main", named="git checkout"),
    Told("git checkout --merge main", named="git checkout"),
    Told("git checkout --orphan fresh", named="git checkout"),
    Told("git switch -m main", named="git switch"),
    Told("git switch --merge main", named="git switch"),
    Told("git switch --orphan fresh", named="git switch"),
    Told("git checkout -b x origin/main a", named="git checkout"),
    # git's other ways to lose work or run what isn't shown.
    Told("git pull && git pull --ff-only origin main", routine=True, named="git pull"),
    Told("git pull --rebase", named="git pull"),
    Told("git pull origin main --rebase=merges", named="git pull"),
    Told("git pull -qr", named="git pull"),
    Told("git pull --force", named="git pull"),
    Told("git pull origin +main:main", named="git pull"),
    Told("git fetch --prune origin main", routine=True, named="git fetch"),
    Told("git fetch https://example.org/x.git main", routine=True, named="git fetch"),
    Told("git fetch -f origin main", named="git fetch"),
    Told("git fetch --force origin", named="git fetch"),
    Told("git fetch origin +main", named="git fetch"),
    Told("git fetch . HEAD:main", named="git fetch"),
    Told("git fetch --upload-pack=./x origin", named="git fetch"),
    Told("git worktree add -f ../x x", named="git worktree"),
    Told("git worktree add --force ../x x", named="git worktree"),
    Told("git worktree add -B x ../x", named="git worktree"),
    Told("git --exec-path=./bin status", named="git status"),
    Told("git branch {-D,x}", named="git branch"),
    Told("git -C ../{a,b} status", named="git status"),
    # What a program's own words write or run.
    Told("sort a.txt | uniq -c -f 1 | uniq -w 3 - | head", routine=True, named="sort"),
    Told("uniq a.txt b.txt", named="a script"),
    Told("uniq {a,b}.txt", named="a script"),
    Told("sort --compress-program=./x a.txt", named="sort"),
    Told("sed 's/a/b/w c.txt' a.txt", read="a.txt", named="sed"),
    Told("sed -n 'w c.txt' a.txt", read="a.txt", named="sed"),
    Told("sed -n '/x/,$ W c.txt' a.txt", read="a.txt", named="sed"),
    Told("sed -n -e 5p -e '/x/{w c.txt' -e '}' a.txt", read="a.txt", named="sed"),
    Told("sed '1e date' a.txt", read="a.txt", named="sed"),
    Told("sed 's/a/b/ge' a.txt", read="a.txt", named="sed"),
    Told("sed -f x.sed a.txt", read="a.txt", named="sed"),
    Told("sed \"$X\" a.txt", read="a.txt", named="sed"),
    Told("sed -n \"${A},${B}p\" a.txt; sed -n '/^## /p;$d' a.txt", read="a.txt", routine=True, named="sed"),
    Told("sed -E 's|w (.*)|e \\1|g; s/[^a-z]+/w/2p' a.txt", read="a.txt", routine=True, named="sed"),
    Told("sed -n -e '1,5!{/x/d' -e 's/^w/e/;=' -e '}' -e 'y/ab/we/' a.txt", read="a.txt", routine=True, named="sed"),
    Told("awk '$1 ~ /a|b/ {print $2}' a.txt", read="a.txt", routine=True, named="awk"),
    Told("awk -F'|' '{gsub(/\"/, \"\"); print $2 / 2 \"|\"}' a.txt", read="a.txt", routine=True, named="awk"),
    Told("awk '{print ($1 > 3) ? \"a\" : \"b\"}' a.txt", read="a.txt", routine=True, named="awk"),
    Told("awk '{print /;/ > \"b.txt\"}' a.txt", read="a.txt", named="awk"),
    Told("awk '{print($1)>\"b.txt\"}' a.txt", read="a.txt", named="awk"),
    Told("awk '{print $1 / 2 | \"sh\"; x = 4 / 2}' a.txt", read="a.txt", named="awk"),
    Told("awk '{print a[\"}\"] > \"b.txt\"}' a.txt", read="a.txt", named="awk"),
    Told("awk -v x=1 -d '{print x}' a.txt", read="a.txt", named="awk"),
    Told("rg --hostname-bin ./x y", named="rg"),
    # Where a redirect leads, and a file that is opened to be written.
    Told("cat <> a.txt", named="cat"),
    Told("ls > \"1\"", named="ls"),
    Told("ls > -", named="ls"),
    Told("ls >& a.txt", named="ls"),
    Told("ls 2>&1 | head; ls >&2; ls 3>&-", routine=True, named="ls"),
    Told("(ls; pwd) > a.txt", named="ls"),
    # What the shell itself is told: a variable a program acts on, a function.
    Told("X=5; echo $X; Y=$(git log -1) && echo \"$Y\"", routine=True, named="echo"),
    Told("LC_ALL=C sort a.txt | NO_COLOR=1 grep x", routine=True, named="sort"),
    Told("while IFS= read -r line; do echo \"$line\"; done < a.txt", routine=True, named="echo"),
    Told("PATH=./bin:$PATH ls", named="ls"),
    Told("PATH=./bin; ls", named="ls"),
    Told("export PATH=./bin:$PATH; ls", named="ls"),
    Told("export X=1; ls", named="ls"),
    Told("X=1 ls", named="ls"),
    Told("LD_PRELOAD=./x.so ls", named="ls"),
    Told("GIT_EXTERNAL_DIFF=./x git diff", named="git diff"),
    Told("env GIT_PAGER=./x git log", named="git log"),
    Told("for PATH in ./bin; do ls; done", named="ls"),
    Told("read PATH < a.txt; ls", named="ls"),
    Told("set -a; X=1; ls", named="ls"),
    Told("env -S'rm x' ls", named="ls"),
    Told("env --split-string='rm x' ls", named="ls"),
    Told("cat =(rm x)", named="rm"),
    Told("cat =(ls)", routine=True, named="cat"),
    Told("ls() rm x; ls", named="rm"),
    Told("function ls { rm x; }; ls", named="rm"),
    # What the shell's own words only ask or count.
    Told("command -v uv >/dev/null && ls", routine=True, named="which"),
    Told("command -v ls > a.txt", named="which"),
    Told("command -v rm; rm x", named="rm"),
    Told("[[ -f a.md && -n $X ]] && echo yes", routine=True, named="echo"),
    Told("if [[ $X =~ ^(a|b)$ || \"$X\" < b ]]; then ls; fi", routine=True, named="ls"),
    Told("[[ -n $(rm x) ]]", named="rm"),
    Told("[[ a > b ]] > c", named="a command"),
    Told("echo [[ a > b ]]", named="echo"),
    Told("case $X in a) ls;; b|\"c d\") pwd ;; (*) echo no; esac | head", routine=True, named="ls"),
    Told("case $X in\n  a)\n    ls > b\n    ;;\nesac", named="ls"),
    Told("case $X in a) ls;; esac > b", named="ls"),
    Told("case x in $(rm x)) ls;; esac", named="rm"),
    Told("for f in a b; do [ -f $f ] || continue; ls $f; break; done", routine=True, named="ls"),
    Told("n=0; ((n++)); for ((i=0; i<3; i++)); do echo $((n << 2)) $i; done", routine=True, named="echo"),
    Told("((PATH=1)); ls", named="ls"),
    Told("(( $(rm x) ))", named="a script"),
    Told("files=(a.txt 'b c.txt'); ls \"${files[@]}\"", routine=True, named="ls"),
    Told("files=($(rm x)); ls", named="a script"),
    Told("cat {a,b}.txt; mkdir -p x/{c,d}", routine=True, named="cat"),
    Told("sort {-o,}b.txt", named="sort"),
    Told("{rm,x}", named="a script"),
    # A merge that drops one side's changes or itself, and work put in the stash.
    Told("git merge --quit", named="git merge"),
    Told("git merge -X theirs main", named="git merge"),
    Told("git merge --no-edit -Xours main", named="git merge"),
    Told("git merge --strategy-option=theirs main", named="git merge"),
    Told("git merge -s ours main", named="git merge"),
    Told("git merge --strategy ours main", named="git merge"),
    Told("git merge --autostash main", named="git merge"),
    Told("git pull --autostash", named="git pull"),
    Told("git pull -X theirs origin main", named="git pull"),
    Told("git pull -s ours origin main", named="git pull"),
    Told("git merge --no-ff --squash --stat -m x main", routine=True, named="git merge"),
    # What loses nothing and can be set or moved back, as with `git branch -u` and `mv`.
    Told("git branch -u origin/x && git branch --unset-upstream", routine=True, named="git branch"),
    Told("git worktree move ../x ../y", routine=True, named="git worktree"),
    # What prints every variable, a token's too.
    Told("env | grep X", named="grep"),
    Told("env -u X Y=1 | sort", named="sort"),
    Told("export -p | grep X", named="grep"),
    Told("set | grep X", named="grep"),
    Told("env LC_ALL=C ls; set -euo pipefail; export LANG=C", routine=True, named="ls"),
    # What only looks, and the shell's other ways to a folder.
    Told("pushd build >/dev/null && ls; popd", routine=True, named="ls"),
    Told("pushd build && make && popd", named="make"),
    Told("du -sh build | sort -h", routine=True, named="a script"),
    Told("type -a uv", routine=True, named="a script"),
    Told("od -c a.txt | head -3", routine=True, named="a script"),
    Told("od -c a.txt > b.txt", named="a script"),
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
    found = shellfiles.reading(told.command, "/code/widget", powershell=told in POWERSHELL).told()
    assert {one.path for one in found if not one.searched} == files(told.read)
    assert {one.path for one in found if one.searched} == files(told.searched)


@pytest.mark.parametrize("told", TOLD, ids=lambda told: told.command[:40])
def test_only_a_command_that_can_destroy_nothing_is_routine(told):
    assert commands.is_routine(told.command) is told.routine


@pytest.mark.parametrize("told", TOLD, ids=lambda told: told.command[:40])
def test_an_account_reads_the_first_part_that_is_not_routine(told):
    assert commands.named(told.command) == told.named


PIECES = ["ls", "rm x", "echo ", " ", "; ", " && ", " || ", " | ", " |& ", " & ", "\n", "(", ")", "{ ", "; }", "$(", "`", "'", '"', "\\", "\\\n", "#",
          " <<EOF\n", "\nEOF\n", " <<'EOF'\n", " 2>&1", " >&2", " &>/dev/null", " <(", " >/dev/null", "if ", "; then ", "; fi", "$X", "$((1 + 2))", "{a,b}",
          "case $X in a) ", ";; ", " esac", "<<<"]


@settings(max_examples=1500, deadline=None)
@given(st.lists(st.sampled_from(PIECES), max_size=9))
def test_no_command_is_lost_where_the_joins_are_spelled(pieces):
    """The words written for `shellread.read` are put in by a reading of the
    text with its own idea of quotes and heredocs. A program that `read` finds
    in the text as it is still counts once they are in. (A comment after a
    joined line is one to a shell and to that reading, not to `read`.)"""
    def programs(found) -> set[str]:
        words = (commands._from_program(commands._arguments(part)) for pipeline in found or [] for part in pipeline.commands)
        return {one[0] for one in words if one}

    command = "".join(pieces)
    if "\\\n#" not in command and "rm" in programs(shellread.read(command)):
        assert not commands.is_routine(command)


HOSTILE = [
    ("git checkout .", "a", "!"), ("git checkout ", ".a", "!"), ("git checkout ", "a/", "!"), ("awk '", '"\\', "'"), ("awk '", "print ( ", "'"),
    ("sed -n '", "/x/", "'"), ("sed '", "s/a/b/;", "w"), ("", "env ", "ls"), ("", "A=1 ", "ls"), ("ls ", "1 >a ", ""), ("ls ", "`", "")]


def judged_anew(command: str) -> tuple[bool, str]:
    commands.pipelines.cache_clear()
    commands._judged.cache_clear()
    return commands.is_routine(command), commands.named(command)


def as_one_of_its_kind(before: str, piece: str) -> tuple[bool, str]:
    git = before.startswith("git")
    return git or piece in ("print ( ", "env ", "`"), "git checkout" if git else before.partition(" ")[0] or "ls"


@pytest.mark.parametrize("before, piece, after", HOSTILE)
def test_a_command_is_judged_in_time_whatever_it_says(before, piece, after):
    """As a short one of its kind is: a branch is switched to, awk prints, and `ls` runs with nothing round it that
    writes. An open string, a script of sed that isn't known, a variable and a redirect aren't routine. The time is the
    next test's."""
    assert judged_anew(before + piece * 20 + after) == as_one_of_its_kind(before, piece)


@pytest.mark.speed
@pytest.mark.parametrize("before, piece, after", HOSTILE)
def test_the_longest_command_of_any_kind_is_judged_in_no_time(within, before, piece, after):
    """The pattern for a file's name took 43 passes over the first of these
    while it tried each letter as the extension's. The most that one takes now
    is 3 (2026-12-24)."""
    command = before + piece * ((commands.LONGEST_COMMAND - 40) // len(piece)) + after
    assert within.passes(lambda: judged_anew(command), 20) == as_one_of_its_kind(before, piece)


def test_a_command_too_long_to_read_is_named_by_its_start():
    assert commands.named("make build " + "a" * 200_000) == "make"


@pytest.mark.speed
def test_a_command_too_long_to_read_is_named_in_no_time(within):
    assert within.passes(lambda: commands.named("echo " + "a" * 200_000), 3) == "echo"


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
