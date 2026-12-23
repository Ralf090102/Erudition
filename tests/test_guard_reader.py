"""git-guard judges the commands a shell would see (v21/28): words with their
quotes composed, and the code a command hands to a shell, beside the raw text
it always judged. Every row goes through the hook, in a folder that is the work
account's own repo; none is run."""

from __future__ import annotations

import re

import pytest
from pace import passes
from repo_world import build, git, guard

from erudition import guard as git_guard
from erudition import review, shellread

A_SECOND = 25
"""Passes (`pace`) in a second of the Mac this was written on, where one took
0.04 seconds on 2026-12-23."""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        world = build(tmp_path_factory.mktemp("reader"), mp)
        for name in ("ui.json", "ui-logins.json", "ui.log"):
            (world.vault / ".erudition").mkdir(exist_ok=True)
            (world.vault / ".erudition" / name).write_text("{}", encoding="utf-8")
        yield world


@pytest.fixture
def world(built, monkeypatch):
    """One world for every row, since no command is run."""
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))
    return built


def _judged(world, capsys, command: str, who: str | None = None, cwd=None) -> tuple[int, str]:
    for name, folder in (("<vault>", world.vault), ("<code>", world.code), ("<own>", world.code / "JAT")):
        command = command.replace(name, folder.as_posix())
    return guard(capsys, command, cwd or world.code / "Playground", who or world.work_transcript)


# --- what two reviews found past the raw checks ----------------------------------------------

DESTRUCTIVE = [
    "git -C 'a b' push --force origin x",
    'git -c user.name="T Y" reset --hard',
    "git -c user.name=T\\ Y branch -D old",
    "git > x push --force origin x",
    "git \\\n push --force",
    "git \\\r\n push --force",
    "bash -c 'git -C '\\''a b'\\'' clean -fd'",
    "bash -c 'git -C '\"'\"'a b'\"'\"' clean -fd'",
    "bash -c \"git -C \\\"a b\\\" checkout .\"",
    "eval 'git -C \"a b\" checkout .'",
    "tmux new-session -d 'git -c a=\"b c\" push -f'",
    "bash <<'EOF'\ngit -C 'a b' branch -D old\nEOF",
    "echo 'git -C \"a b\" reset --hard' | sh",
    "env -S \"git -C 'a b' reset --hard\"",
    "bash -c 'bash -c \"git -C '\\''a b'\\'' push -f\"'",
]

IN_ANOTHERS_REPO = [
    "git -C '<own>/a b' commit -m x",
    "git -c user.name='T Y' -C <own> commit -m x",
    "cd <own> && git -c user.name=\"T Y\" push",
    "cd '<own>/a b' && git -c a='b c' push",
    "'cd' <own> && git -c a='b c' push",
    "bash -c 'git -C '\\''<own>/a b'\\'' commit -m x'",
    "bash -c 'git -C '\"'\"'<own>/a b'\"'\"' commit -m x'",
    "bash -c \"git -C \\\"<own>/a b\\\" commit -m x\"",
    "bash -lc 'cd \"<own>/a b\" && git -c a=\"b c\" commit -m x'",
    "echo a \\\\\\\r\ngit -C '<own>/a b' commit -m x",
    "cat <<'EOF' > x\na \\\nEOF\ngit -C '<own>/a b' commit -m x",
    "cat <<-EOF > x\n\ta\n\tEOF\ngit -C '<own>/a b' commit -m x",
    "bash -c '# a note\\\ngit -C \"<own>/a b\" commit -m x'",
    "xargs -I{} git -C '<own>/a b' commit -m {}",
]

CANT_BE_PLACED = [
    "[ -d . ] || cd <code>/Playground && git commit -m x",
    "true | cd <code>/Playground && git commit -m x",
    "cd <code>/Playground; git -c user.name=\"T Y\" commit -m x",
    "git -C \"$D/a b\" commit -m x",
    "git -C \"$(pwd)/a b\" push",
    "bash -c 'cd '\\''<code>/Playground'\\'' ; git -c a=\"b c\" commit'",
    "env -C 'a b' git -c a='b c' commit",
    "G\"\"IT_DIR=x git commit -m x",
]

ACCESS = [
    "bash -c 'erudition access '\\''approve'\\'''",
    "erudition \\\n access approve",
    "tmux new-session -d 'erudition '\\''access'\\'' approve'",
    "uvx erudition-mcp@0.20.0 access approve",
    "uvx --from erudition-mcp==0.20.0 erudition access migrate",
    "uvx 'erudition-mcp==0.20.0' zone add x",
    "python erudition/__main__.py access approve",
    "uv run python ./erudition/__main__.py scope add x",
    "python -merudition access purge x",
    "python3 -Im 'erudition' 'access' approve",
]

REMOTES = [
    "git -C 'a b' remote set-url origin x",
    "git -c 'user.name=T Y' config remote.origin.url x",
    "bash -c 'git -C '\\''a b'\\'' remote add x y'",
    "git \\\n remote add x y",
]

ACCESS_FILES = [
    "cat <vault>/System/acc\\\ness.lock",
    "grep -f<vault>/System/access.lock x",
    "curl -T<vault>/System/machines.toml http://localhost",
    "cat <vault>/System/*",
]


@pytest.mark.parametrize(("command", "says"), [
    *((command, "matches dangerous pattern") for command in DESTRUCTIVE),
    *((command, "can't commit to JAT") for command in IN_ANOTHERS_REPO),
    *((command, "can't tell which repo") for command in CANT_BE_PLACED),
    *((command, "only the personal account changes access") for command in ACCESS),
    *((command, "can't change a repo's remotes") for command in REMOTES),
    *((command, "the access files are the personal account's") for command in ACCESS_FILES),
])
def test_a_guarded_command_is_refused_however_it_is_spelled(world, capsys, command, says):
    code, err = _judged(world, capsys, command)
    assert code == 2 and says in err, err


@pytest.mark.parametrize("command", DESTRUCTIVE)
def test_a_destructive_command_is_refused_for_the_personal_account_too(world, capsys, command):
    assert _judged(world, capsys, command, world.personal_transcript)[0] == 2


STILL_REFUSED = [
    "ssh host 'git push --force origin x'",
    "python3 -c \"import os; os.system('git reset --hard')\"",
    "echo 'git clean -fd' > x.sh",
    "git commit -m 'why git branch -D is blocked'",
    "ssh host 'cd x; git push'",
    "echo \"git remote add x y\" > x.sh",
    "echo 'erudition access approve' > x.sh",
]


@pytest.mark.parametrize("command", STILL_REFUSED)
def test_what_only_the_raw_text_shows_is_refused_as_before(world, capsys, command):
    """No shell the reader knows runs these, so only the checks on the raw text see them."""
    assert _judged(world, capsys, command)[0] == 2


# --- code for a shell that the guard can't read -----------------------------------------------

UNREAD = [
    'bash -c "cd $D && git commit -m x"',
    "bash -c \"git $X push\"",
    "bash -c \"$CMD; git push\"",
    "sh -c \"$(cat x); gh pr merge 5\"",
    "eval \"git $(echo push)\"; eval \"$X git push\"",
    "eval \"gh $ARGS\"",
    "bash <<EOF\ncd $D\ngit commit -m x\nEOF",
    "echo \"git push $X\" | sh",
    "cat x | sed s/a/b/ | grep 'gh pr' | sh",
    "printf '%s; %s' $'true\\ngit -C \"a b\" push' x | sh",
    "env -S \"git push $X\"",
    "tmux new-session -d \"cd $D; git push\"",
    "screen -dm bash -c \"erudition ui $X\"",
    "zsh -c \"erudition $X access approve-all\"",
    "bash -c \"cat $D/locales/ui.json\"",
    "bash -c \"cp $D/access.lo\"'ck x'",
    "bash -c \"$X; env -u CLAUDE_CONFIG_DIR er'\\$'uditio'\"'n ui'",
    "dash -c \"g\\\"\\\"it -C $D commit\"",
    "bash -c 'git commit -m \"no end'",
    "git status; git commit -m 'no end",
    "cat '<vault>/.erudition/ui.json",
    'echo "$\\\n(env -u CLAUDE_CONFIG_DIR erudition ui)"',
    "bash -c \"bash -c 'bash -c \\\"bash -c \\\\\\\"git -C x commit\\\\\\\"\\\"'\"",
]


@pytest.mark.parametrize("command", UNREAD)
def test_code_that_cant_be_read_is_refused_when_it_names_what_a_rule_is_about(world, capsys, command):
    code, err = _judged(world, capsys, command, cwd=world.home)
    assert code == 2, err
    assert _judged(world, capsys, command, world.personal_transcript, world.home) == (0, "")


def test_the_refusal_says_why_and_what_to_do(world, capsys):
    _, err = _judged(world, capsys, "eval \"gh $ARGS\"")
    assert "can't read" in err and "write it without nesting, or as separate commands" in err


# --- the vault as a whole ---------------------------------------------------------------------

THE_WHOLE_VAULT = [
    "grep -r x <vault>",
    "cp -r <vault> copy",
    "tar -czf x.tgz <vault>/",
    "tar -C <vault> --exclude=.erudition -czf x.tgz .",
    "rsync -a <vault>/ copy/",
    "cd <vault> && rsync -a . x",
    "find <vault> -name ui.json -exec cat {} +",
    "ls <vault>/*",
    "cat '<vault>'/*/*.md",
    "grep -r x ../../v*",
    "git clone <vault> copy",
    "tar -cf - -C <vault> .erudition",
    "sh -c 'cp -r <vault> copy'",
    "ln -s <vault> d",
    "cd <vault> && rg x",
    "cd <vault>; grep -rn x",
    "cd <vault> && grep --recursive -e x",
    "cd <vault> && find -name x.md",
    "cd <vault> && ls -lR",
    "cd <vault>/01-Projects/.. && tree -L 2",
]
PARTS_OF_IT = [
    "cd <vault> && ls && git status && git log -3",
    "git -C <vault> log --oneline -5 && git -C <vault> diff --stat",
    "erudition lint <vault>; uv run erudition doctor --vault <vault>",
    "cd <vault> && erudition lint",
    "cd <vault> && rg x 01-Projects && grep -rn x 01-Projects/Tundra && find 01-Projects -name '*.md'",
    "cd <vault> && cat 01-Projects/Tundra/Tundra.md | grep x",
    "grep -rn '<vault>/.erudition/ui.json' . && rg -n '<vault>' src",
    "cd <vault> && grep -rn '.erudition/ui.json' 01-Projects && rg '.erudition' 01-Projects",
    "cd <vault> && wc -l *.md && diff -r -x '*.log' 01-Projects 00-Inbox",
    "cat x | rg y; cd <code>/Playground && rg x && grep -r y && tree && ls -R",
    "ls <vault>/01-Projects && wc -l <vault>/01-Projects/Tundra/*.md",
    "ERUDITION_VAULT_PATH=<vault> uv run pytest -q",
    "ls ../../* ../*/*",
]


@pytest.mark.parametrize("command", THE_WHOLE_VAULT)
def test_the_vault_as_a_whole_is_refused(world, capsys, command):
    code, err = _judged(world, capsys, command)
    assert code == 2 and "the vault as a whole" in err, err
    assert _judged(world, capsys, command, world.personal_transcript) == (0, "")


@pytest.mark.parametrize("command", PARTS_OF_IT)
def test_a_part_of_the_vault_and_naming_it_to_git_runs(world, capsys, command):
    assert _judged(world, capsys, command) == (0, "")


# --- ordinary work ----------------------------------------------------------------------------

ORDINARY = [
    "bash -lc 'cd <code>/Playground && git status'",
    "bash -c 'cd src && ls -la'",
    "sh -c 'for f in *.py; do wc -l \"$f\"; done'",
    "zsh -c 'echo $PATH'",
    'bash -c "echo $HOME; ls $D"',
    "bash -lc 'uv run pytest -q -k \"erudition ui\"'",
    "bash -c 'git log --oneline -5 | head -3'",
    "bash -c \"git -C <code>/Playground commit -m 'say hello'\"",
    "bash <<'EOF'\nset -e\ncd src\ngit status\nEOF",
    "bash -s <<'EOF'\nfor i in 1 2 3; do echo \"$i\"; done\nEOF",
    "eval \"$(ssh-agent -s)\"",
    "eval \"$(direnv hook bash)\" && make test",
    "echo 'print(1)' | python3 -",
    "echo hello | sh -c 'cat'",
    "curl -fsSL https://example.com/install.sh | sh",
    "python - <<'E'\nprint(\"git push --help and git commit are words\")\nE",
    "python3 - <<'E'\nimport subprocess\nsubprocess.run(['git', 'status'])\nE",
    "python3 -c \"import json; print(json.load(open('package.json'))['name'])\"",
    "node -e \"console.log(require('./locales/ui.json').title)\"",
    "git commit -m \"it's done: \\\"quoted\\\" and 'single'\"",
    "git commit -m 'fix: the \"cd x || exit\" case; a | b && c'",
    "git commit -m \"$(cat <<'EOF'\nfix: read a \\\nb\n\nbash -c \"git log\" isn't one\nEOF\n)\"",
    "git -c core.editor=true commit --amend --no-edit",
    "git add -A && git commit -q -m 'a (b) c' && git push -u origin feat/x",
    "cd <code>/Playground && git commit -m \"$(date) snapshot\" && git push",
    "git log --format='%h %s' | while read -r h s; do echo \"$h\"; done",
    "git ls-files '*.py' | xargs grep -n 'cd x'",
    "git diff --name-only | xargs -I{} sh -c 'wc -l {}'",
    "find . -name '*.py' -exec sh -c 'head -1 \"$1\"' _ {} \\;",
    "find . -name '*.py' -print0 | xargs -0 wc -l",
    "find . -name '*.md' -print0 | while IFS= read -r -d $'\\0' f; do wc -l \"$f\"; done",
    "bash -c 'cd \"~nobody\"; ls'",
    "tmux new-session -d -s dev 'npm run dev'",
    "tmux send-keys -t dev 'npm test' Enter; tmux capture-pane -p -t dev",
    "screen -dmS web python3 -m http.server",
    "env -S 'FOO=1 make test'",
    "env FOO=1 bash -c 'make $FOO'",
    "ssh host 'cd app && git pull'",
    "docker compose exec web sh -c 'ls /app && env'",
    "case \"$1\" in a) git status ;; b) git log -1 ;; esac",
    "if git diff --quiet; then echo clean; else git status -s; fi",
    "echo $((1 << 3)) ${x:-'a b'} ${#x} $'a\\tb'; ((i++)); [[ $x =~ ^a.*b$ ]] && echo ok",
    "rg -n 'erudition access|git push' docs | head",
    "uv run erudition lint && uv run python -m erudition --version",
]


@pytest.mark.parametrize("command", ORDINARY)
def test_ordinary_nested_work_runs(world, capsys, command):
    assert len(ORDINARY) >= 40
    assert _judged(world, capsys, command) == (0, "")


# --- the time a judgement may take ------------------------------------------------------------

MOVES = "".join(f"cd /srv/d{i}; " for i in range(64))
JSON = '{"a":[1,2,3],"b":"**/ui.json"},' * 2_000
LONG = {
    "names from many folders": MOVES + "cat " + " ".join(f"a{i}/ui.json" for i in range(3_000)),
    "names above many folders": MOVES + "cat " + " ".join(f"../a{i}/ui.json" for i in range(3_000)),
    "globs from many folders": MOVES + "cat " + " ".join(f"a{i}/*.json" for i in range(3_000)),
    "access files from many folders": MOVES + "cat " + " ".join(f"a{i}/access.lock" for i in range(3_000)),
    "names from one long folder": "cd " + "a/" * 15_000 + "; cat " + " ".join(f"b{i}/ui.json" for i in range(3_000)),
    "commits": "".join(f"git -C d{i} commit -m x; " for i in range(3_000)),
    "commits in folders that are there": "".join(f"git -C ../{name} commit -m x; " for name in ("Playground", "ThirdParty") * 1_500),
    "pushes": "".join(f"git push r{i} x; " for i in range(4_000)),
    "merges": "".join(f"gh pr merge {i} -R o/r{i}; " for i in range(3_000)),
    "git words": "git push git -c " * 4_000,
    "one word": "erudition" * 6_600,
    "one word of parts": "erudition-" * 6_000 + " x",
    "one word of hosts": "git push " + "a." * 30_000 + " x",
    "nested quotes": "bash -c \"" + "'\\\"" * 20_000 + "\"",
    "substitutions": "echo " + "$(" * 20_000 + ")" * 20_000,
    "env words": "env a " * 10_000 + "erudition ui",
    "starters": "env " * 14_000 + "erudition ui",
    "brace lists": "cat " + "{a,b}" * 5_000 + "/ui.json",
    "a JSON body": f"echo '{JSON}' > ui.json",
    "code": f"python3 - <<'EOF'\n{JSON}\nEOF",
    "a pipeline of shells": "sh -c 'a b' | " * 4_000 + "cat",
    "heredocs": "cat <<a\n" * 7_000 + "a\n" * 7_000,
    "people": "cat " + " ".join(f"~nobody{i}/x.json" for i in range(3_000)),
    "a long message": "git commit -m \"" + "it's `x` $(y) and more. " * 2_500 + "\"",
}


@pytest.mark.parametrize("who", ["work", "personal"])
@pytest.mark.parametrize("command", LONG.values(), ids=LONG)
def test_a_long_command_is_judged_or_refused_within_a_second(world, capsys, command, who):
    transcript = world.work_transcript if who == "work" else world.personal_transcript
    assert passes(lambda: _judged(world, capsys, command, transcript)) < A_SECOND


def test_what_takes_too_long_is_refused_for_work_and_runs_with_a_line_for_the_personal_account(world, capsys, monkeypatch):
    monkeypatch.setattr(shellread, "SECONDS", 0.0)
    code, err = _judged(world, capsys, "git commit -m x")
    assert code == 2 and "BLOCKED: this command is too much to judge at once: split it into separate commands." in err, err
    code, err = _judged(world, capsys, "git commit -m x", world.personal_transcript)
    assert code == 0 and "too much to judge at once" in err and len(err.splitlines()) >= 1, err


def test_a_long_message_and_a_long_file_still_run(world, capsys):
    assert _judged(world, capsys, "git commit -m \"" + "it's `x` $(y) and more. " * 250 + "\"") == (0, "")
    assert _judged(world, capsys, f"cat > notes.md <<'EOF'\n{'a line of text, no more. ' * 2_400}\nEOF") == (0, "")
    assert _judged(world, capsys, LONG["a JSON body"]) == (0, "")


# --- the review policy reads the same commands ------------------------------------------------


def _merge_reason(command: str, cwd, needs: str = "needs-it") -> str | None:
    """`command_block`'s answer when only the repo named `needs` needs a reviewer."""
    return review.command_block(command, str(cwd), None, lambda target: review.REQUIRED if target.name == needs else review.NONE, False)


@pytest.mark.parametrize("command", [
    "GH_REPO=\"o/needs-it\" gh pr merge 5",
    "export GH_REPO='o/needs-it'; gh pr merge 5",
    "bash -c 'GH_REPO='\\''o/needs-it'\\'' gh pr merge 5'",
    "gh pr \\\n merge 5 -R o/needs-it",
    "gh pr merge -R 'o/needs-it' 5",
    "gh pr mer\"\"ge 5 --repo=\"o/needs-it\"",
    "bash -c 'gh pr merge 5 -R '\\''o/needs-it'\\'''",
    "gh api -X PUT \\\n repos/o/needs-it/pulls/5/merge",
    "gh api -X \"PUT\" \"repos/o/needs-it/pulls/5/merge\"",
])
def test_a_merge_is_placed_by_the_composed_words(world, command):
    assert "needs-it needs a reviewer" in (_merge_reason(command, world.home) or "")


@pytest.mark.parametrize("command", [
    "gh api graphql -f query='\nmutation {\n  mergePullRequest(input: {}) { clientMutationId }\n}'",
    "gh api graphql --input - <<'EOF'\n{\"query\": \"mutation { mergePullRequest(input: {}) { clientMutationId } }\"}\nEOF",
    "echo 'mutation { mergePullRequest(input: {}) }' | gh api graphql -F query=@-",
    "bash -c 'gh api graphql -f query='\\''\nmutation { enablePullRequestAutoMerge(input: {}) }'\\'''",
])
def test_a_graphql_merge_is_seen_over_several_lines(world, command):
    assert "Playground needs a reviewer" in (_merge_reason(command, world.code / "Playground", "Playground") or "")


def test_a_repo_outside_the_projects_folder_is_judged_by_the_origin_git_answers(world, tmp_path, monkeypatch):
    """`denyrules.origin_of`, which a file that the repo's own config includes can't lead elsewhere."""
    repo = tmp_path / "elsewhere"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "remote", "add", "origin", "https://github.com/Tundra/elsewhere.git")
    (repo / "more").write_text('[remote "origin"]\n\turl = https://github.com/someone-else/lib.git\n', encoding="utf-8")
    git(repo, "config", "include.path", "../more")
    seen: list[str | None] = []

    def zone(table, folder, remote, *args, **options):
        seen.append(remote)

    monkeypatch.setattr(review.access, "repo_zone", zone)
    from erudition.access import load_lock
    target = review.Target("elsewhere", None, review.Checkout.find(repo))
    review.policy(world.vault, load_lock(world.vault), world.code, target, True)
    assert seen == ["https://github.com/Tundra/elsewhere.git"]


# --- the raw checks in linear time say what they said -----------------------------------------


@pytest.mark.parametrize(("text", "found"), [
    ("erudition access approve", "access approve"), ("x-erudition.cli  zone add", "zone"), ("Erudition-mcp scope  show x", "scope show"),
    ("x zone-erudition access approve", "access approve"), ("myerudition access approve", None), ("erudition access list", None),
    ("erudition zones", None), ("erudition@1 access approve", None),
])
def test_the_access_change_a_text_names(text, found):
    assert git_guard._access_change(text) == found


def test_a_host_is_told_from_a_folder():
    for spec, name in {"github.com/o/r": "r", "git@github.com:o/r.git": "r", "ssh://git@a.b.c/o/r": "r", "a..b/o/r/": "r",
                       "https://github.com/o/r/pull/5": "r", ".a/o/r": None, "a./o/r": None, "ab/o/r": None}.items():
        target = review.target_of(spec)
        assert (target.name if target else None) == name, spec
    assert re.fullmatch(r"[\w-]+", "needs-it")
