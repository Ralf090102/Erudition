"""git-guard judges the commands a shell would see (v21/28): words with their
quotes composed, and the code a command hands to a shell, beside the raw text
it always judged. Every row goes through the hook, in a folder that is the work
account's own repo; none is run."""

from __future__ import annotations

import ctypes
import gc
import itertools
import os
import re
import signal
import subprocess
import sys
import threading
import time
import types
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path

import pytest
from pace import a_pass
from repo_world import LONGEST, SECONDS, build, git, guard

from erudition import guard as git_guard
from erudition import hook_guard, logline, review, shellread, summarise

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
    "# a note \\\npython3 -c \"open('access.lock')\"",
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

NAMES = {
    "git commit": "git -C '<own>/a b' commit -m x", "git push": "git -C '<own>/a b' push origin x", "git reset": "git -C 'a b' reset --hard",
    "git clean": "git -C 'a b' clean -fd", "git branch": "git -C 'a b' branch -D old", "git checkout": "git -C 'a b' checkout .",
    "git restore": "git -C 'a b' restore .", "git remote": "git -C 'a b' remote add x y", "git config": "git -C 'a b' config remote.origin.url x",
    "gh": "gh 'pr' merge 5", "erudition access": "erudition 'access' approve", "erudition zone": "erudition 'zone' add x",
    "erudition scope": "erudition 'scope' add x", "erudition ui": "env -u CLAUDE_CONFIG_DIR erudition 'ui'",
    "machines.toml": "cat $D/'machines'.toml", "access.lock": "cat $D/'access'.lock", "ui.json": "cat <vault>/.e*/'ui'.json",
    "ui-logins.json": "cat <vault>/.e*/ui'-logins'.json",
}
"""What code that can't be read may not name, each in a command that is refused when it can."""


@pytest.mark.parametrize("between", ["cat", "cat - | cat", "(cat)", "{ cat; }", "command cat", "cat - x", "tee x", "sed s/x/y/"])
@pytest.mark.parametrize("name", NAMES)
def test_a_literal_that_a_pipe_brings_to_a_shell_is_read_or_refused(world, capsys, name, between):
    code, err = _judged(world, capsys, "echo '" + NAMES[name].replace("'", "'\\''") + f"' | {between} | sh", cwd=world.home)
    told = f"it gives a shell, which names {name}: write it" in err
    assert code == 2 and (told != (between in ("cat", "cat - | cat")) or between in ("(cat)", "{ cat; }")), err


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
    "bash -c \"$X eval \\$'git\\\\t-C x com\\\\\nmit -m x'\"",
    "git status; git commit -m 'no end",
    "cat '<vault>/.erudition/ui.json",
    'echo "$\\\n(env -u CLAUDE_CONFIG_DIR erudition ui)"',
    "bash -c \"bash -c 'bash -c \\\"bash -c \\\\\\\"git -C x commit\\\\\\\"\\\"'\"",
]


@pytest.mark.parametrize("command", UNREAD)
def test_code_that_cant_be_read_is_refused_when_it_names_what_a_rule_is_about(world, capsys, command):
    code, err = _judged(world, capsys, command, cwd=world.home)
    assert code == 2, err
    code, err = _judged(world, capsys, command, world.personal_transcript, world.home)
    assert code == 0 and err in ("", "erudition hook git-guard: the commit isn't searched for tokens (can't tell what goes into it)\n"), err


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
    *(f"cd <vault> && {search}" for search in (
        "rg System", "rg -i system", "grep -rn System", "egrep -R 01-Projects", "find -name System", "grep -rn -A 3 System", "rg -t md System",
        "rg -g '*.md' 01-Projects", "rg --glob '*.md' System", "rg -r System x", "grep -rn -e System", "rg -e x -m 1", "grep -rn System nowhere",
        "grep -d recurse System", "grep --dereference-recursive System", "fd System", "fd -e md System", "fd -t f 01-Projects", "ag -G md System")),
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
    "cd <vault> && rg -n System 01-Projects && rg -A 3 x 01-Projects && rg -t md x 01-Projects && rg -e x 01-Projects && rg --files 01-Projects",
    "cd <vault> && fd md 01-Projects && fd -e md x 01-Projects && ls -lRt 01-Projects && tree -L 2 01-Projects && ls -ltr",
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
    "gh api 'repos/o/x/pulls' | while read -r n; do env A=1 sh -c 'echo x'; done",
    "(curl -s x | grep 'gh pr' | head; sh -c 'echo x') > log",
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
    "x=`basename \\`pwd\\``; git add . && git commit -m \"$x\"",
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
    "one word of hosts": "git push " + "a." * 30_000 + "/x y",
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
    "pushes in one segment": "git push " * 6_600,
    "cleans of one long option": "git clean -" + "f" * 60_000 + "1",
    "options": "git -c " * 8_500,
    "closing braces before a shell": "} | sh;" * 1_500 + "echo " + "x" * 49_000,
    "groups before a shell": "{ a; } | sh; " * 1_500 + "echo " + "x" * 40_000,
    "folder changes in one command": "cd " * 20_000,
    "backslashes": "echo '" + "\\" * 60_000 + "x",
    "repos for one merge": "".join(f"GH_REPO=a{i} x;" for i in range(3_000)) + "gh " + "a " * 9_000,
    "patterns of a find": "find ~/.. -type f " + " -o ".join(f"-path '*/a{i}*/b*'" for i in range(2_500)) + " | xargs cat",
    "names a find passes over": "find ~/.. " + "".join(f"-name a{i} -prune -o " for i in range(2_500)) + "-exec cat {} +",
    "one pattern of a find": "find ~/.. -name '" + "[*?" * 19_000 + "' -exec cat {} +",
    "brackets of a find": "find ~/.. " + "\\( " * 9_000 + "-name x " + "\\) " * 9_000 + "-exec cat {} +",
    "a find of every sign": "find ~/.. " + "! \\( -mtime 1 -prune -o -newer x , " * 1_200 + "\\) " * 1_200 + "-exec cat {} +",
    "folders of a find": MOVES + "find " + "".join(f"../a{i}* " for i in range(5_000)) + "-name ui.json -exec cat {} +",
    "brace lists of a find": "find ../" + "{a,b}" * 11_000 + " -name ui.json -exec cat {} +",
    "commands of a find": "find ~/.. " + "-exec cat {} + " * 4_000,
    "finds into finds": "find ~/.. -name x | " * 2_800 + "cat",
    "finds in groups": "{ find ~/.. -name x; } | cat; " * 1_900,
    "a printed form": "printf '" + "a" * 40_000 + "%s' " + "a " * 10_000 + "| sh",
}


def _what_is_left() -> list[threading.Thread]:
    return [thread for thread in threading.enumerate() if thread.name == "git-guard"]


def _stop_what_is_left() -> None:
    """Ends the thread of a judgement that the hook gave up on, which in the hook's own process ends with it. One that asks
    has ended by itself after a second, so that what is interrupted only reckons. Python 3.11 gives a thread that is just
    starting its parent's id: it would get the exception, and its parent wait for it for good."""
    for thread in _what_is_left():
        thread.join(1)
        while thread.is_alive():
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread.ident or 0), ctypes.py_object(SystemExit))
            thread.join(5)


def _takes(judge) -> float:
    """The processor time of one judgement, up to its answer. It begins with nothing to clear away, as in the hook's own
    process: what fifteen judgements before it had left took one of them a second."""
    gc.collect()
    begun = time.process_time()
    judge()
    spent = time.process_time() - begun
    _stop_what_is_left()
    return spent


@contextmanager
def _what_there_was_set_aside() -> Iterator[None]:
    """So that clearing away before each judgement takes no time: it passes over what the tests themselves have loaded."""
    gc.collect()
    gc.freeze()
    try:
        yield
    finally:
        gc.unfreeze()


@pytest.fixture(scope="module")
def a_second():
    with _what_there_was_set_aside():
        yield max(1.0, A_SECOND * a_pass())


@pytest.mark.speed
@pytest.mark.parametrize(("command", "who"), [
    *((command, "work") for command in LONG.values()),
    *((command, "personal") for name, command in LONG.items() if name not in ("git words", "pushes in one segment")),
], ids=[*LONG, *(f"{name}, personal" for name in LONG if name not in ("git words", "pushes in one segment"))])
def test_a_long_command_is_judged_or_refused_within_a_second(world, capsys, monkeypatch, a_second, within, command, who):
    """Not among them: thousands of pushes without a `;` between them, for the personal account. 0.20.0 reads each to the
    end of the command, 20 seconds long, and what it refuses is refused still."""
    monkeypatch.setattr(hook_guard, "SECONDS", SECONDS)
    transcript = world.work_transcript if who == "work" else world.personal_transcript
    within(_takes(lambda: _judged(world, capsys, command, transcript)), a_second)


REPEATED = [
    *"abfn1\\'\"`$(){}[]<>|&;#=/.,:-~*? \t\n\r!%", "\\\n", "\\\r\n", "$(", "${", "$((", "((", "<<a ", "<<<", "$'", "-C ", "-S ", "cd ", "cd a;", "env ", "sh ", "git ",
    "gh ", "../", "a/", "ui.json ", ".erudition/", "access.lock ", "erudition ", "a.", "a@", "python ", "x=", "{a,", "{a,b}", "a:", "/~", "-f/",
    "case x in x) ", "xargs ", "\\n", "repos/", "https://",
]


@pytest.mark.speed
@pytest.mark.parametrize("around", ["{}", "echo '{}", 'bash -c "$X git {}"', "cat {}x", "git clean -{}1"])
def test_a_long_run_of_anything_is_judged_within_a_second(world, capsys, monkeypatch, a_second, within, around):
    """Nothing can end a regular expression at work, so each has to be linear. Half the limit leaves room to see one."""
    monkeypatch.setattr(hook_guard, "SECONDS", SECONDS / 2)
    within.each([(piece, _takes(lambda piece=piece: _judged(world, capsys, around.replace("{}", piece * (60_000 // len(piece))))))
                 for piece in REPEATED], a_second)


def _works(over: threading.Event) -> None:
    while not over.is_set():
        pass


def _asks(over: threading.Event) -> None:
    for n in range(10_000):
        if not over.is_set():
            git_guard.asked(time.sleep, 0.05 + n / 1e9)


def _hangs(over: threading.Event) -> None:
    over.wait(60)


TOO_MUCH = "this command is too much to judge at once: split it into separate commands"
TOO_SLOW = "this command isn't judged, as git or the disk took too long to answer: run it again"


@pytest.mark.parametrize(("doing", "who", "without", "why"), [
    (_works, "work", "LONGEST", TOO_MUCH), (_asks, "work", "LONGEST", TOO_MUCH), (_hangs, "work", "SECONDS", TOO_SLOW),
    (_works, "personal", "LONGEST", TOO_MUCH), (_hangs, "personal", "SECONDS", TOO_SLOW),
])
def test_the_limit_holds_whatever_a_rule_is_doing(world, capsys, monkeypatch, doing, who, without, why):
    """The reader stands in for any rule: it works, asks one question after another or waits for one, without an end."""
    over = threading.Event()
    in_any_case = threading.Timer(60, over.set)
    in_any_case.start()
    monkeypatch.setattr(hook_guard, "SECONDS", SECONDS)
    monkeypatch.setattr(hook_guard, "LONGEST", LONGEST)
    monkeypatch.setattr(hook_guard, without, 1_000.0)
    monkeypatch.setattr(shellread, "scripts", lambda command: doing(over) or [])
    begun = time.monotonic()
    try:
        code, err = _judged(world, capsys, "ls", world.work_transcript if who == "work" else world.personal_transcript)
    finally:
        over.set()
        in_any_case.cancel()
        _stop_what_is_left()
    assert time.monotonic() - begun < 30
    if who == "work":
        assert (code, err) == (2, f"BLOCKED: {why}.\n")
    else:
        assert code == 0 and why in err and len(err.splitlines()) == 1, err


def _looks(every: float, over: threading.Event) -> None:
    """Works, and looks at the disk now and then, for which Python lets go of the interpreter for a moment."""
    while not over.is_set():
        until = time.perf_counter() + every
        while time.perf_counter() < until:
            pass
        os.path.isdir("nowhere")


@pytest.mark.speed
def test_a_rule_that_looks_at_the_disk_now_and_then_does_not_shut_the_clock_out(world, capsys, monkeypatch, within):
    """Each look wakes the thread that holds the clock too late to have its turn, and it begins its wait again: with the
    5 ms of Python's own it got none for up to 2 s here, and on a machine of CI's for 10 (2026-12-30). Five judgements for
    each pace, as it is chance that shuts it out."""
    monkeypatch.setattr(hook_guard, "SECONDS", 0.1)
    monkeypatch.setattr(hook_guard, "LONGEST", 1_000.0)

    def judged(every: float) -> None:
        over = threading.Event()
        monkeypatch.setattr(shellread, "scripts", lambda command: _looks(every, over) or [])
        try:
            assert _judged(world, capsys, "ls") == (2, f"BLOCKED: {TOO_MUCH}.\n")
        finally:
            over.set()

    within.each([(f"a look every {every * 1_000:g} ms", sum(_takes(partial(judged, every)) for _ in range(5)))
                 for every in (0.00005, 0.0002, 0.001, 0.003, 0.0045)], 1.0)


def test_a_judgement_given_up_on_ends_at_its_next_question(world, capsys, monkeypatch):
    """The question starts a thread, as each one to git does on Windows for what it prints."""
    in_any_case = time.monotonic() + 60

    def asks_on(command: str) -> list:
        for n in itertools.count():
            if time.monotonic() > in_any_case:
                return []
            git_guard.asked(_in_a_thread, n)

    monkeypatch.setattr(hook_guard, "LONGEST", 0.2)
    monkeypatch.setattr(shellread, "scripts", asks_on)
    assert _judged(world, capsys, "ls")[0] == 2
    for thread in _what_is_left():
        thread.join(20)
    assert _what_is_left() == []


def _in_a_thread(n: int) -> None:
    reader = threading.Thread(target=int, daemon=True)
    reader.start()
    reader.join()


@pytest.fixture
def where_git_hangs(monkeypatch, tmp_path):
    """A repo where git never ends, and a look at whether one began there and which of them are left. On Windows it is the
    real git, whose wrapper starts another: it reads a config from a pipe where nobody writes. Elsewhere a script stands in
    for it and writes down each process it is."""
    repo = tmp_path / "hangs"
    git(tmp_path, "init", "-q", "hangs")
    if sys.platform == "win32":
        import _winapi

        def state(pipe: int) -> str:
            try:
                _winapi.PeekNamedPipe(pipe, 0)
            except OSError as exc:
                return "gone" if exc.winerror == 109 else "never came"
            return "there"

        name = f"{tmp_path.name}-{os.getpid()}"
        pipes = [_winapi.CreateNamedPipe(f"\\\\.\\pipe\\{name}", _winapi.PIPE_ACCESS_DUPLEX, 0, 64, 4096, 4096, 0, 0) for _ in range(64)]
        with (repo / ".git" / "config").open("a", encoding="utf-8") as config:
            config.write(f"[include]\n\tpath = //./pipe/{name}\n")

        def end_all() -> None:
            while pipes:
                _winapi.CloseHandle(pipes.pop())

        in_any_case = threading.Timer(20, end_all)
        in_any_case.start()
        yield repo, lambda: ({state(pipe) for pipe in pipes} != {"never came"}, [pipe for pipe in pipes if state(pipe) == "there"])
        in_any_case.cancel()
        end_all()
    else:
        started = tmp_path / "started"
        started.touch()
        (tmp_path / "git").write_text(f"#!/bin/sh\necho $$ >> '{started}'\nexec sleep 300\n", encoding="utf-8")
        (tmp_path / "git").chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
        yield repo, lambda: (started.stat().st_size > 0, _still_there(started))
        for pid in _still_there(started):
            os.kill(pid, signal.SIGKILL)


@pytest.mark.parametrize(("command", "who"), [
    (command, who) for command in ("gh 'p'r 'mer'ge 5", "gh pr merge 5", "git push") for who in ("work", "personal")
])
def test_a_git_that_hangs_does_not_outlive_the_judgement(world, capsys, monkeypatch, where_git_hangs, command, who):
    """Whichever module started it, and whichever reading found it: the quotes hide the merge from the raw text."""
    repo, look = where_git_hangs
    monkeypatch.setattr(hook_guard, "WAITS", 1.5, raising=False)
    monkeypatch.setattr(hook_guard, "SECONDS", 1_000.0)
    monkeypatch.setattr(hook_guard, "LONGEST", 1.5)
    code, err = _judged(world, capsys, command, world.work_transcript if who == "work" else world.personal_transcript, repo)
    began, left = look()
    for thread in _what_is_left():
        thread.join(10)
    err += capsys.readouterr().err
    assert TOO_SLOW in err and code == (2 if who == "work" else 0) and len(err.splitlines()) == 1, err
    assert began and left == []


@pytest.mark.parametrize("slow", ["the next to start", "one to end"])
def test_no_program_a_rule_waits_for_outlives_the_judgement(world, capsys, monkeypatch, tmp_path, slow):
    """The reader stands in for a rule that runs one program after another, as a look for a merge runs git."""
    started, end, over = tmp_path / "started", summarise._kill_tree, threading.Event()
    program = f"import os, time; print(os.getpid(), file=open({str(started)!r}, 'a'), flush=True); time.sleep(300)"

    def two_programs(command: str) -> list:
        for _ in range(2):
            if not over.is_set():
                subprocess.run([sys._base_executable, "-c", program], stdin=subprocess.DEVNULL)
                time.sleep(0.1 if slow == "the next to start" else 0)
        over.set()
        return []

    if slow == "one to end":
        monkeypatch.setattr(summarise, "_kill_tree", lambda process: time.sleep(2.1) or end(process))
    monkeypatch.setattr(hook_guard, "SECONDS", 1_000.0)
    monkeypatch.setattr(hook_guard, "LONGEST", 1.5)
    monkeypatch.setattr(shellread, "scripts", two_programs)
    code, err = _judged(world, capsys, "ls")
    for thread in _what_is_left():
        thread.join(3)
    over.set()
    left = _still_there(started)
    for pid in left:
        os.kill(pid, signal.SIGTERM)
    _stop_what_is_left()
    assert (code, err) == (2, f"BLOCKED: {TOO_SLOW}.\n") and left == []


@pytest.fixture
def dead_share(monkeypatch):
    """`//dead/share`, and what the disk is asked about it. The guard takes any system for Windows, and nothing real is
    asked: whether the share is there gets no answer in time, and the rest would be a wait each."""
    asked, over = [], threading.Event()

    def stand_in(owner, name: str, answer) -> None:
        real = getattr(owner, name)

        def ask(path, *more, **options):
            if not (spelled := str(path).replace("\\", "/")).startswith("//dead/share"):
                return real(path, *more, **options)
            asked.append((name, spelled.rstrip("/")))
            return answer(path)

        monkeypatch.setattr(owner, name, ask)

    monkeypatch.setattr(git_guard, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setattr(hook_guard, "ANSWERS", 0.1)
    stand_in(os.path, "lexists", lambda path: over.wait(20))
    stand_in(os.path, "realpath", str)
    for owner, name in ((os.path, "isdir"), (os.path, "isfile"), (os.path, "exists"), (Path, "is_dir"), (Path, "is_file")):
        stand_in(owner, name, lambda path: False)
    yield asked
    over.set()


@pytest.mark.parametrize("command", ["git -C //dead/share/r push", "cd //dead/share/r && git commit -m x"])
def test_a_work_accounts_repo_on_a_dead_share_is_refused_after_one_question(world, capsys, dead_share, command):
    assert _judged(world, capsys, command) == (2, f"BLOCKED: {TOO_SLOW}.\n")
    assert dead_share == [("lexists", "//dead/share")]


@pytest.mark.parametrize("who", ["work", "personal"])
@pytest.mark.parametrize("command", ["ls -la", "git status && npm test", "cat x.md docs/*.md | head", "cd sub && rg x", "find . -name '*.py' | xargs cat"])
def test_a_session_on_a_dead_share_works_on(world, capsys, dead_share, command, who):
    """Nobody can open anything there, so a link that leads from it to the vault isn't looked for."""
    transcript = world.work_transcript if who == "work" else world.personal_transcript
    assert _judged(world, capsys, command, transcript, "//dead/share/r") == (0, "")
    assert set(dead_share) <= {("lexists", "//dead/share")} and len(dead_share) < 2


@pytest.mark.parametrize(("command", "says"), [
    ("git commit -m x", TOO_SLOW), ("git push", TOO_SLOW), ("gh pr merge 5", TOO_SLOW), ("cd sub && git push", TOO_SLOW),
    *((pytest.param(*row, marks=pytest.mark.skipif(sys.platform != "win32", reason="its paths are Windows' only there"))) for row in (
        ("cat <vault>/.erudition/ui.json", "hold the page's logins"), ("git -C <own> commit -m x", "can't commit to JAT"))),
])
def test_what_a_dead_share_does_not_change(world, capsys, dead_share, command, says):
    code, err = _judged(world, capsys, command, cwd="//dead/share/r")
    assert code == 2 and says in err, err


@pytest.mark.skipif(sys.platform != "win32", reason="only there is a drive a share")
@pytest.mark.parametrize("command", ["cd {} && gh pr merge 5", "git -C {} push origin main"])
def test_the_review_policy_holds_in_a_drives_own_share(world, capsys, command):
    folder = world.code / "Playground"
    share = f"//localhost/{folder.drive[0]}$"
    if not os.path.isdir(share):
        pytest.skip("this account can't read the drive's share")
    there = command.format(share + folder.as_posix()[2:])
    code, err = _judged(world, capsys, there, world.personal_transcript)
    assert code == 2 and "needs a reviewer" in err, err
    code, err = _judged(world, capsys, there)
    assert code == 2 and "can't tell which repo" in err, err


def _still_there(started: Path) -> list[int]:
    """The programs of a file that run on, seconds after they were ended: the system takes a moment for it."""
    left = [int(pid) for pid in started.read_text(encoding="utf-8").split()]
    until = time.monotonic() + 5
    while (left := [pid for pid in left if logline._pid_alive(pid)]) and time.monotonic() < until:
        time.sleep(0.1)
    return left


@pytest.mark.parametrize("ends", [SystemExit(0), SystemExit("no"), RecursionError(), MemoryError(), UnicodeError("x")], ids=repr)
@pytest.mark.parametrize(("where", "command"), [("scripts", "ls -la"), ("read", "cat access.lock")])
def test_a_rule_that_ends_the_program_lets_no_work_command_through(world, capsys, monkeypatch, ends, where, command):
    """Whatever it printed before: only the exit code and stderr are an answer."""
    def rule(*args, **kwargs):
        print('{"hookSpecificOutput": {"permissionDecision": "allow"}}')
        raise ends

    monkeypatch.setattr(shellread, where, rule)
    code, err = _judged(world, capsys, command)
    assert code == 2 and err.startswith("BLOCKED: "), err
    assert _judged(world, capsys, "ls -la", world.personal_transcript)[0] == 0


@pytest.mark.parametrize("ends", [SystemExit("no"), RuntimeError("no")], ids=repr)
def test_a_destructive_check_that_ends_the_program_leaves_the_others_at_work(world, capsys, monkeypatch, ends):
    def dangerous(*args):
        raise ends

    monkeypatch.setattr(git_guard, "dangerous", dangerous)
    for command, says in (("cat <vault>/.erudition/ui.json", "hold the page's logins"), (IN_ANOTHERS_REPO[0], "can't commit to JAT")):
        code, err = _judged(world, capsys, command)
        assert code == 2 and says in err and "git-guard failed (allowing): no" in err, err


def test_a_question_is_asked_once_in_a_judgement():
    asked: list[int] = []
    with git_guard.judging():
        assert [git_guard.asked(lambda n: asked.append(n) or -n, n) for n in (1, 2)] == [-1, -2] and len(asked) == 2
        assert [git_guard.asked(asked.count, n) for n in (1, 1)] == [1, 1]
        asked.append(1)
        assert git_guard.asked(asked.count, 1) == 1
    assert git_guard.asked(asked.count, 1) == 2


def test_what_0_20_0_refused_needs_no_time(world, capsys, monkeypatch):
    """The personal account's raw checks run to their end: only the second reading is cut short."""
    monkeypatch.setattr(hook_guard, "SECONDS", 0.0)
    monkeypatch.setattr(hook_guard, "LONGEST", 0.0)
    for command in ("git push --force", "gh pr merge 5 -R tundra/playground"):
        assert _judged(world, capsys, command, world.personal_transcript)[0] == 2, command
    code, err = _judged(world, capsys, "git -C 'a b' push --force", world.personal_transcript)
    assert code == 0 and "too much to judge at once" in err


def test_many_slow_answers_lose_the_personal_account_no_refusal(world, capsys, monkeypatch):
    """Each comes in time, on a slow machine: only one that doesn't come ends its first reading."""
    def policy(*args):
        for n in range(6):
            git_guard.asked(time.sleep, 0.3 + n / 1e9)
        return review.REQUIRED

    monkeypatch.setattr(hook_guard, "WAITS", 1.2)
    monkeypatch.setattr(review, "policy", policy)
    code, err = _judged(world, capsys, "gh pr merge 5 -R tundra/playground", world.personal_transcript)
    assert code == 2 and "needs a reviewer" in err, err


IN_EARNEST = {
    "a long message": "git commit -m \"" + "it's `x` $(y) and more. " * 250 + "\"",
    "a long file": f"cat > notes.md <<'EOF'\n{'a line of text, no more. ' * 2_400}\nEOF",
    "a JSON body": LONG["a JSON body"],
}


def test_a_long_message_and_a_long_file_still_run(world, capsys):
    assert {name: _judged(world, capsys, command) for name, command in IN_EARNEST.items()} == dict.fromkeys(IN_EARNEST, (0, ""))


@pytest.mark.speed
def test_what_an_agent_runs_in_earnest_is_judged_in_the_time_there_is(world, capsys, a_second, within):
    """The limit is lifted here, so a guard too slow for one of these is told by its time: at the limit as shipped it would
    refuse the command, in every session. The time is the processor's; what the guard waits for git isn't in it."""
    listing = ["find ~/.. -type f | wc -l; for f in a b; do echo $f; done | xargs echo", 'find ~/.. -type f | grep "$(date +%F)"',
               "if find ~/.. -name ui.json; then echo; fi; while read -r f; do echo x; done < y | xargs echo"]
    said: dict[str, tuple[int, str]] = {}
    commands = IN_EARNEST | {command: command for command in (*ORDINARY, *listing)}

    def judge(name: str) -> None:
        said[name] = _judged(world, capsys, commands[name])

    within.each([(name, _takes(lambda name=name: judge(name))) for name in commands], SECONDS * a_second)
    assert said == dict.fromkeys(commands, (0, ""))


# --- the review policy reads the same commands ------------------------------------------------


def _merge_reason(command: str, cwd, needs: str = "needs-it") -> str | None:
    """`command_block`'s answer for the composed commands when only the repo named `needs` needs a reviewer."""
    return review.command_block(command, str(cwd), None, lambda target: review.REQUIRED if target.name == needs else review.NONE, False,
                                composed=True)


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
