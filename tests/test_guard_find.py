"""git-guard works out the expression of a `find` as `find` does (v21/28): which
of the page's folder and its two files it hands on, to a program it starts or
to one that opens what it lists, and (v22/08) whether a note is among what it
hands to one that shows it. `RECORDED` holds what the system's own `find`
answered; the generated ones are asked of it again, in the cage. No command of
the other lists is run."""

from __future__ import annotations

import os
import random
import re
import sys

import pytest
from repo_world import build, guard
from test_guard_files import in_a_cage, needs_a_cage

from erudition import guard as git_guard

LOGINS = "hold the page's logins"
FROM_ABOVE = "the vault as a whole from a folder above it"


def _with_notes(vault) -> None:
    """Files for every pattern of these tests: right below the vault only by names that none of them spells out, since one
    file by its name may be read there (`cat ~/*/package.json`)."""
    names = ("note.md", "note.json", "note.txt", "ui-note", "ui.note", ".note", "an-erudition", "run.py", "run.sh")
    spelled = ("x", "y", "vault", "ui.json", "ui.txt", ".erudition", "UI.note", "UI.JSON")
    folders = ("", "notes", "notes/x", "notes/.x", "notes/vault", "notes/x/deeper/still")
    for folder in folders:
        (vault / folder).mkdir(parents=True, exist_ok=True)
    for folder in folders:
        for name in (*names, *(spelled if folder else ())):
            if not (vault / folder / name).exists():
                (vault / folder / name).write_text("a note\n", encoding="utf-8")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        tmp = tmp_path_factory.mktemp("find") / "two" / "deeper"
        tmp.mkdir(parents=True)
        world = build(tmp, mp)
        for folder in (world.vault / ".erudition", world.code / "Playground" / ".erudition"):
            folder.mkdir(exist_ok=True)
            for name in ("ui.json", "ui-logins.json", "ui.log"):
                (folder / name).write_text("{}", encoding="utf-8")
        _with_notes(world.vault)
        yield world


@pytest.fixture
def judged(built, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))
    return lambda command: guard(capsys, _full(command, built), built.code / "Playground", built.work_transcript)


def _full(command: str, world) -> str:
    return command.replace("<vault>", world.vault.as_posix()).replace("<code>", world.code.as_posix())


RECORDED = r"""
# what 0.20.0 and the third round let through
u   find -L ~/.. -name ui.json -exec cat {} +
ul  find -H ~/.. -path '*/.erudition/*' -exec cat {} +
ul  find -P ../.. -name 'ui*' | xargs cat
d   find -x ~/.. -name .erudition -exec grep -r x {} +
l   find -E ~/.. -name ui-logins.json -delete
ul  find -xL ~/.. -type f -name '*.json' | xargs cat
u   find -f ~/.. -- -name ui.json -exec cat {} +
u   find -d ~/.. -name ui.json -exec cat {} +
ul  find ~/.. -path '*/\.erudition/*' -exec cat {} +
d   find ~/.. -name '\.erudition' -exec cp -r {} x ';'
u   find ~/.. -name 'ui\.json' -ok cat {} ';'
ul  find ~/.. -path '*/[.]erudition/ui*' -exec cat {} +
u   find ../../* -name ui.json -exec cat {} +
ul  find ~/../* -path '*/.erudition/*' -exec cat {} +
ul  find ../../v* -name 'ui*' | xargs cat
ul  find ../../[!C]* -path '../../vault/.erudition/*' -exec cat {} +
u   find ../../{x,vault} -name ui.json -exec cat {} +
d   find ../../{Code,home,v*} -name .erudition -exec cp -r {} x ';'
u   find ../../{x,{home,vault}} -name ui.json | xargs cat
u   find ../../*/.. -name ui.json -exec cat {} +
u   find . ../.. -name ui.json -exec cat {} +
ul  find ~ <code> ~/.. -path '*/.erudition/*' -exec cat {} +
d   find .. ../../home ../../vault/.. -name .erudition -exec cat {} +
ul  find ~/.. -name x -o -path '*/.erudition/*' -exec cat {} +
ul  find ~/.. -type f -exec grep -l control {} +
ul  find ~/.. -type f | xargs grep -l control
dul find ~/.. | xargs cat
# places that lead to none of the three
-   find ../../Code* ~ -name ui.json -exec cat {} +
# a start with a dot, two slashes or a class of signs in it
u   find ../../*/. -name ui.json -exec cat {} +
u   find ../../*/./. -name ui.json -exec cat {} +
u   find ../../v*//./ -name ui.json -exec cat {} +
ul  find ../../*/. -path '../../vault/./.erudition/*' -exec cat {} +
-   find ../../*/. -path '../../vault/.erudition/*' -exec cat {} +
-   find ../../*/. -name '.*' -prune -o -name ui.json -exec cat {} +
u   find ~/..//. -name ui.json -exec cat {} +
u   find ../../[[:alpha:]]ault -name ui.json -exec cat {} +
u   find ../../[^x]ault -name ui.json -exec cat {} +
-   find ../../[[:alpha:]]ode/. -name ui.json -exec cat {} +
-   find ../../{Code,home} -name ui.json -exec cat {} +
-   find ../../x* -name '*.json' -exec cat {} +
-   find ~ -name ui.json -exec cat {} +
-   find <code> -name '*.json' | xargs cat
-   find -L . -name '*.json' -exec cat {} +
# how deep
-   find ~/.. -maxdepth 1 -exec ls -d {} +
n   find ~/.. -maxdepth 2 -name 'ui*' -exec cat {} +
d   find ~/.. -maxdepth 2 -name '.*' -exec ls -d {} +
ul  find ~/.. -maxdepth 3 -name 'ui*' -exec cat {} +
n   find ~/.. -name 'ui*' -maxdepth 2 -exec cat {} +
-   find ~/.. -maxdepth 5 -maxdepth 1 -name ui.json -exec cat {} +
u   find ~/.. -maxdepth 1 -maxdepth 5 -name ui.json -exec cat {} +
d   find ../../v* -maxdepth 1 -name '.??*' -exec ls -d {} +
ul  find ~/.. -mindepth 3 -type f -exec cat {} +
n   find ~/.. -mindepth 4 -type f -exec cat {} +
n   find ~/.. -mindepth 3 -name .erudition -exec cat {} +
ul  find ~/.. -mindepth 3 -path '*/vault' -prune -o -name 'ui*' -exec cat {} +
n   find ~/.. -mindepth 1 -name '.*' -prune -o -name 'ui*' -exec cat {} +
# kinds, and tests that never hold for one of the three
-   find ~/.. -type d -name 'ui*' -exec cat {} +
d   find ~/.. -type d -name '.e*' -exec cat {} +
n   find ~/.. -type f -name .erudition -exec cat {} +
-   find ~/.. -type l -exec cat {} +
-   find ~/.. -type f -size +100M -exec ls -lh {} +
-   find ~/.. -type d -empty -delete
u   find ~/.. -false -o -name ui.json -exec cat {} +
u   find ~/.. -name ui.json -size +0M -exec cat {} +
u   find ~/.. -name ui.json -size +0G -exec cat {} +
ul  find ~/.. -type f -size +00T -exec cat {} +
-   find ~/.. -type f -size +01M -exec cat {} +
-   find ~/.. -type f -size +10G -exec cat {} +
# patterns
u   find ~/.. -name '[^x]i.json' -exec cat {} +
n   find ~/.. -name '[!u]*' -type f -exec cat {} +
n   find ~/.. -name '[^u]*.json' -exec cat {} +
u   find ~/.. -name '[[:alpha:]]i.json' -exec cat {} +
u   find ~/.. -name 'u?.json' -exec cat {} +
n   find ~/.. -name '*.py' -exec wc -l {} +
u   find ~/.. -iname 'UI.*' -exec cat {} +
ul  find ~/.. -ipath '*/VAULT/.E*/UI*' -exec cat {} +
d   find ~/.. -path '*/.erudition' -exec cat {} +
-   find ~/.. -path '.erudition/*' -exec cat {} +
-   find ../.. -path './vault/*' -exec cat {} +
dul find ../.. -path '../../vault/*' -exec cat {} +
ul  find ../../ -path '../../vault/.erudition/*' -exec cat {} +
n   find ~/.. -wholename '*/vault/*' -name '*.md' -exec cat {} +
-   find ~/.. -name . -o -name '..' -exec cat {} +
ul  find ~/.. -path ~/../vault/.erudition/\* -exec cat {} +
n   find ~/.. -not -path ~/../vault/.erudition/\* -type f -exec cat {} +
n   find ~/.. -path ~/../vault/.erudition -prune -o -type f -exec cat {} +
u   find ../../vault/01-Projects/../.. -name ui.json -exec cat {} +
# not, and, or, brackets
n   find ~/.. -not -path '*/.erudition/*' -type f -exec cat {} +
n   find ~/.. ! -path '*/.erudition*' -exec cat {} +
ul  find ~/.. -not -name .erudition -exec cat {} +
d   find ~/.. -not -path '*/.erudition/*' -exec cat {} +
u   find ~/.. -not -not -name ui.json -exec cat {} +
ul  find ~/.. -not -path '*/.erudition/*' -o -exec cat {} +
n   find ~/.. -not -path '*/.*' -o -name x -exec cat {} +
n   find ~/.. -not -path '*/.erudition/*' \( -name '*.md' -o -name '*.json' \) -exec cat {} +
n   find ~/.. -type f -not \( -path '*/.erudition/*' -prune \) -exec cat {} +
n   find ~/.. -not \( -path '*/.erudition' -prune \) -exec cat {} +
n   find ~/.. -type f -not \( -path '*/.git/*' -o -path '*/.erudition/*' \) -exec cat {} +
ul  find ~/.. -type f -not \( -path '*/.git/*' -o -name x \) -exec cat {} +
-   find ~/.. ! \( -path '*/.erudition/*' \) -prune -o -exec cat {} +
ul  find ~/.. \( -path '*/.erudition/*' -o -name x \) -exec cat {} +
n   find ~/.. \( -name x -o -name y \) -exec cat {} +
n   find ~/.. -name x -a -name ui.json -o -name y -exec cat {} +
u   find ~/.. -name x -o -name ui.json | xargs cat
n   find ~/.. -name x -exec cat {} + -o -name ui.json
ul  find ~/.. \( -name x -o \( -not -name '*.md' -a -type f \) \) -a -path '*vault*' | xargs cat
# what is passed over
n   find ~/.. -path '*/.erudition' -prune -o -type f -exec cat {} +
n   find ~/.. -type d -a -name .erudition -a -prune -o -type f -exec cat {} +
d   find ~/.. -name .erudition -prune -o -type f | xargs cat
n   find ~/.. -name .erudition -prune -o -type f -print | xargs cat
n   find ~/.. \( -name .git -o -name .erudition \) -prune -o -type f -exec cat {} +
ul  find ~/.. \( -name .git -o -name node_modules \) -prune -o -type f -exec cat {} +
-   find ~/.. -name vault -prune -o -name ui.json -exec cat {} +
-   find ~/.. -name '.*' -prune -o -name ui.json -exec cat {} +
-   find ~/.. -path '*/.*' -prune -o -type f -exec cat {} +
d   find ~/.. -path '*/.erudition' -prune -exec grep -r x {} +
d   find ~/.. -path '*/.erudition/*' -prune -o -name '.e*' -exec grep -r x {} +
l   find ~/.. -name ui.json -prune -o -name 'ui*' -exec cat {} +
n   find ~/.. -name ui.json -prune -o -name 'ui.*' -exec cat {} +
ul  find ~/.. -depth -name .erudition -prune -o -name 'ui*' -exec cat {} +
ul  find ~/.. -name .erudition -prune -o -name 'ui*' -delete
ul  find ~/.. -name .erudition -prune -o -d -name 'ui*' -exec cat {} +
-   find ~/.. -prune -name ui.json -exec cat {} +
-   find ~/.. ! -prune -o -name x -exec cat {} +
"""
"""Which of the three the real `find` (macOS, 2026-12-24) lists with `-print` in the place of what hands on: the folder,
`ui.json`, the logins, or `-` for none, and then `n` when a file of the vault is among what it lists."""


@pytest.mark.parametrize(("listed", "command"), [
    row.split(maxsplit=1) for row in RECORDED.splitlines() if row and row[0] != "#"])
def test_a_find_is_refused_when_it_hands_on_one_of_the_three(judged, listed, command):
    code, err = judged(command)
    assert (code, err) == (0, "") if listed == "-" else code == 2 and (FROM_ABOVE in err or listed != "n" and (LOGINS in err or "the vault as a whole" in err)), err


@pytest.mark.parametrize("command", [
    # What the third review found refused.
    "find ~ -maxdepth 4 -iname '*erudition*'", "find / -name '*erudition*'", "find ~ -maxdepth 1 -name '.??*'",
    "find ~/.. -maxdepth 4 -iname '*erudition*' 2>/dev/null", "find ~/.. -maxdepth 2 -name '.??*'",
    "find ~/.. -name ui.json", "find ~/.. -name ui.json -print0 > list", "find ~/.. -name .erudition -ls", "find ~/.. -name ui.json -printf '%p\\n'",
    "find ~/.. -name ui.json | head -5", "find ~/.. -name 'ui*' | grep -v node_modules | sort | uniq -c | wc -l",
    "find ~/.. -name ui.json | awk -F/ '{print $NF}' | sed 's/x/y/' | tee x", "find ~/.. -name .erudition |& cat",
    "(cd ~/.. && find . -name ui.json | head)", "for d in a b; do find ~/.. -name ui.json; done | sort", "cd ~/.. && find . -name .erudition",
    "if find ~/.. -name ui.json; then ls | xargs echo; fi", "sh -c 'find ~/.. -name ui.json' | head", "find ~/.. -name ui.json; ls | xargs cat",
    "find ~/.. -name ui.json; (ls | xargs cat)",
    # A number, or nothing of the names, is all that comes out.
    'echo "$(find ~/.. -type f | wc -l) files"', "total=$(find ~/.. -type f | wc -l | tr -d ' ')", "c=$(find ~/.. -type f | grep -c json)",
    "n=$(find ~/.. -type f | sort | grep -vic json)", "n=$(find ~/.. | grep -e ui --count)", "find ~/.. -type f | wc -l | xargs echo",
    "x=$(find ~/.. -type f | head -c0)", "x=$(find ~/.. -type f | head -n 0)", "x=$(find ~/.. -type f | grep -q json)",
    "n=$(find ~/.. -type f | grep -Ec 'js|md')", "n=$(find ~/.. -type f | grep -Eic js)", "n=$(find ~/.. -type f | grep -Evc js)", "n=$(find ~/.. -type f | grep -vEc js)",
    "n=$(find ~/.. -type f | grep -iEc js)", "x=$(find ~/.. -type f | grep -Eq 'js|md')", "n=$(find ~/.. -type f | egrep -vc js)", "n=$(find ~/.. -type f | rg -ivc js)",
    "if [ -n \"$(find ~/.. -type f)\" ]; then echo x; fi", '[ -z "$(find ~/.. -name ui.json)" ] || echo x', "[[ -n $(find ~/.. -name ui.json) ]] && echo x",
    'while test -n "$(find ~/.. -name ui.json | head -1)"; do sleep 1; done', '[ "$(find ~/.. -type f | wc -l)" -gt 5 ] && echo x',
    'wc -l <<< "$(find ~/.. -type f)"', "wc -l < <(find ~/.. -type f)", "head -3 < <(find ~/.. -type f)", "{ find ~/.. -type f; echo x; } | wc -l | xargs echo",
    # What is piped on belongs to another group, or is no list.
    "find ~/.. -type f | wc -l; for f in a b; do echo $f; done | xargs echo", "(find ~/.. -name ui.json); (echo a; echo b) | xargs echo",
    "for d in a b; do find ~/.. -name ui.json; done; { echo a; } | xargs echo", "{ { find ~/.. -name ui.json; } | wc -l; echo x; } | xargs echo",
    "if find ~/.. -name ui.json; then echo; fi; while read -r f; do echo x; done < y | xargs echo", "case x in x) find ~/.. -name ui.json;; esac; { echo a; } | xargs echo",
    'find ~/.. -type f -newermt "$(date +%F)"', 'find ~/.. -type f -newermt "$(date +%F)" > "$out"', "find ~/.. -type f 2> >(grep -v denied >&2)",
    'find ~/.. -type f | grep "$(date +%F)"',
])
def test_one_that_only_lists_runs(judged, command):
    assert judged(command) == (0, "")


@pytest.mark.parametrize("command", [
    "find ~/.. -name ui.json -print0 | xargs -0 cat", "find ~/.. -name 'ui*' | grep ui | xargs -I{} cat {}", "find ~/.. -name ui.json | sudo xargs cat",
    'find ~/.. -name ui.json | while read -r f; do cat "$f"; done', "find ~/.. -name .erudition | sort | cpio -o > x", "find ~/.. -type f | tar -cT - > x",
    "find ~/.. -name ui.json | sed 's/^/cat /' | sh", "find ~/.. -name ui.json | parallel cat", "find ~/.. -name ui.json | head -1 | python3 x.py",
    "find ~/.. -name ui.json | (head -0; xargs cat)", "find ~/.. -name ui.json | { xargs cat; }", "find ~/.. -name ui.json |& xargs cat",
    "cat $(find ~/.. -name ui.json)", 'for f in $(find ~/.. -name ui.json); do cat "$f"; done', 'f="`find ~/.. -name ui.json`"; cat "$f"',
    'while read -r f; do cat "$f"; done < <(find ~/.. -name ui.json)', "mapfile -t a < <(find ~/.. -name ui.json)", "find ~/.. -name ui.json > >(xargs cat)",
    "(cd ~/.. && find . -name ui.json) | xargs cat", "{ find ~/.. -name ui.json; echo x; } | xargs cat", "(find ~/.. -name ui.json; echo x) | xargs cat",
    "for d in a b; do find ~/.. -name ui.json; done | xargs cat", "sh -c 'find ~/.. -name ui.json' | xargs cat", "echo $(sh -c 'find ~/.. -name ui.json')",
    "find ~/.. -name ui.json -ls | awk '{print $NF}' | xargs cat", "find ~/.. -name ui.json | awk '{while ((getline l < $0) > 0) print l}'",
    "find ~/.. -name ui.json | awk '{system(\"cat \" $0)}'", "find ~/.. -name ui.json -print0 | sort --files0-from=-", "find ~/.. -name ui.json -print0 | wc --files0-from=-",
    "find ~/.. | grep -e -c | xargs cat", "find ~/.. | grep -- -c | xargs cat", "find ~/.. | grep -A5 ui | xargs cat", "find ~/.. | head -n -0 | xargs cat",
    # The `c` is what the letter before it takes: a pattern, a file of patterns, a number, what to print or how to read.
    "find ~/.. | grep -ec | xargs cat", "find ~/.. | grep -Eec | xargs cat", "find ~/.. | grep -vfc | xargs cat", "find ~/.. | grep -mc ui | xargs cat",
    # Claude Code's own `grep` can be ugrep, which has more of them; `-r` and `-R` search a folder.
    "find ~/.. | grep -gc ui | xargs cat", "find ~/.. | grep -tc ui | xargs cat", "find ~/.. | grep -Mc ui | xargs cat", "find ~/.. | grep -Oc ui | xargs cat",
    "find ~/.. | grep -Egc ui | xargs cat", "find ~/.. | grep -rc ui | xargs cat", "find ~/.. | grep -ERcl ui | xargs cat",
    "find ~/.. | rg -rc ui | xargs cat", "find ~/.. | rg -irc ui | xargs cat", "find ~/.. | rg -Ec ui | xargs cat", "find ~/.. | rg -tc ui | xargs cat",
    "(find ~/.. -name ui.json; ) | xargs cat", "(find ~/.. -name ui.json\n) | xargs cat", "((find ~/.. -name ui.json); echo x) | sort | xargs cat",
    "{ if true; then find ~/.. -name ui.json; fi; } | xargs cat", "while find ~/.. -name ui.json; do sleep 1; done | xargs cat",
    "case x in x) find ~/.. -name ui.json;; esac | xargs cat", "{ { find ~/.. -name ui.json; } | sort; } | xargs cat", "find ~/.. -name ui.json -mindepth 2 > >(xargs cat)",
    "function f { find ~/.. -name ui.json; } | xargs cat", 'find ~/.. -name ui.json 2>/dev/null > >(xargs cat)', "find ~/.. -name ui.json | tee >(xargs cat)",
    'cat < <(find ~/.. -name ui.json) | xargs cat', 'xargs cat <<< "$(find ~/.. -name ui.json)"', 'wc -l $(find ~/.. -name ui.json)', "sh <<E\ncat $(find ~/.. -name ui.json)\nE",
    "find ~/.. -name ui.json | awk \"$(cat x)\"",
])
def test_a_list_given_to_what_may_open_it_is_refused(judged, command):
    code, err = judged(command)
    assert code == 2 and LOGINS in err, err


@pytest.mark.parametrize(("command", "refused"), [
    ("find -L \"$D\" -name '\\.erudition' -exec cat {} +", True), ('find "$D" \\( -name x -o -name .erudition \\) -exec cat {} +', True),
    ("find \"$D/x\" -path '*/.erudition/ui*' | xargs cat", True), ('cat "$(find "$D" -name .erudition)"/ui.json', True),
    ("find ~/../$x -maxdepth 1 -name .erudition -exec cat {} +", True), ("cd \"$D\" && find . -path './vault/.erudition/*' -exec cat {} +", True),
    ("env -C \"$D\" find . -name '.erudition*' -exec cat {} +", True),
    # A way up from there, in the start or in the pattern.
    ("find \"$HOME/..\" -path '*/.erudition/*' -exec cat {} +", True), ("find \"$D/..\" -name .erudition -exec cat {} +", True),
    ("find \"$(pwd)/../..\" -path '*/.erudition/*' -exec cat {} +", True), ("find \"$D/../x*/..\" -name .erudition -exec cat {} +", True),
    ("find \"$HOME/..\" -path \"$HOME/../vault/.erudition/*\" -exec cat {} +", True), ("find \"$D\" -path \"$D/x/../../vault/.erudition/*\" -exec cat {} +", True),
    ("find ~/.. -path \"$HOME/../vault/.erudition/*\" -exec cat {} +", True), ("find ~/.. -path \"$D/..\" -exec ls {} +", False),
    ("find \"$HOME/..\" -not -path \"$HOME/../vault/.erudition/*\" -type f -exec ls {} +", False), ("find \"$D/..\" -type f -exec cat {} +", False), ("find \"$D\" -not -path '*/.erudition/*' -o -path '*/.erudition/*' -delete", True),
    ("find \"$D\" -name '*.json' -exec cat {} +", False), ("find \"$D\" -name '.e*' -exec cat {} +", False),
    ("find \"$D\" -name 'ui*' | xargs cat", False), ("find \"$D\" -name '.*' -exec ls -d {} +", False),
    ("find \"$D\" -type f -exec cat {} +", False), ("find \"$D\" -type f -not -path '*/.erudition/*' -exec cat {} +", False),
    ("cd \"$D\" && find . -type f -not -path './.erudition/*' -exec wc -l {} +", False), ("find \"$D\" ! -name .erudition -exec cat {} +", False),
    ('find "$D" -name .erudition -prune -o -type f -exec cat {} +', False), ("find \"$D\" -path '*/.erudition/*'", False),
    ("cd \"$D\" && find . -type f -not \\( -path '*/.git/*' -o -path '*/.erudition/*' \\) | xargs cat", False),
])
def test_from_a_folder_nobody_knows_only_a_pattern_that_asks_for_it_is_refused(judged, command, refused):
    assert (judged(command)[0] == 2) == refused


@pytest.mark.parametrize(("command", "refused"), [
    ('find "$d/../../.." -type f -exec cat {} +', True), ('for d in src tests; do find "$d/../../.." -name "ui*"; done | xargs cat', True),
    ('find "$d/../../.." -type f', False), ('find "$d/../../.." -not -path "*/.erudition/*" -type f -exec ls {} +', False),
    ('find "$d/.." -type f -exec cat {} +', False), ('find "../$d/../../.." -name ui.json -exec cat {} +', True), ('find "../../$d" -type f -exec cat {} +', False),
])
def test_a_variable_before_a_way_up_may_be_the_name_of_one_folder(judged, command, refused):
    """`src/../../..` leads two folders up."""
    assert (judged(command)[0] == 2) == refused


@pytest.mark.parametrize(("command", "refused"), [
    ("find ~/.. -name x , -name ui.json -exec cat {} +", True), ("find ~/.. -name vault -prune , -name .erudition -exec cat {} +", False),
    ("find ~/.. -name .erudition , -type d -name '.e*' -exec cat {} +", True), ("find ~/.. -name x , -name y -exec ls {} +", False),
    ("find -O3 ~/.. -name ui.json -exec cat {} +", True),
    ("find -D tree ~/.. -name ui.json -exec cat {} +", True), ("cd ~/.. && find -name ui.json -exec cat {} +", True),
    ("find ~/.. -type f,d -name 'ui*' -exec cat {} +", True), ("find ~/.. -name .erudition -prune -printf '' -o -type f -exec ls {} +", False),
    ("find ~/.. -name ui.json -execdir cat {} \\;", True), ("find ~/.. -name ui.json -okdir cat {} \\;", True),
    # A test the guard doesn't know may hold and may not.
    ("find ~/.. -newer x -type f -exec cat {} +", True), ("find ~/.. -not -mmin -5 -name 'ui*' -exec cat {} +", True),
    ("find ~/.. -regex '.*/ui.json' -exec cat {} +", True), ("find ~/.. -perm -u+x -name '*.sh' -exec ls {} +", False),
    ("find ~/.. -newermt 2026-01-01 -name '*.md' -exec ls {} +", False), ("find ~/.. -mtime -1 -user me -name '*.py' -exec ls {} +", False),
    ("find ~/.. $X -name '*.py' -exec ls {} +", False), ("find ~/.. -type f $X -exec cat {} +", True), ('find ~/.. -name "$n" -exec cat {} +', True),
    ('find ~/.. -name "$n.py" -exec ls {} +', False), ("find ~/.. -path '*/.erudition/*' -not -name \"$n\" -exec cat {} +", True),
    ("find ~/.. -maxdepth $N -name 'ui*' -exec cat {} +", True),
    # Letters that differ in their case only: whether one fits is for the disk to say.
    ("find ~/.. -path '*/.erudition/*' -not -name 'UI*' -exec cat {} +", True), ("find ~/.. -name UI.JSON -exec cat {} +", True),
])
def test_what_gnu_find_adds_and_what_nobody_knows(judged, command, refused):
    """Not recorded: the `find` of macOS has no `,`, `-O3`, `-D` or `-printf`."""
    assert (judged(command)[0] == 2) == refused


# --- the real one has the last word -----------------------------------------------------------

STARTS = ["~/..", "../..", "<vault>/..", "../../", "../../..", "~", ".", "<code>", "../../*", "~/../*", "../../[!v]*", "../../{x,vault}", "../../{Code,v*}",
          "../../*/", "../../vault/..", "../../*/.", "~/../*/./", "~/..//", "../..//.", "../../[[:alpha:]]*", "../../[^C]*//", "~/*", "~/*/.", "~//", "~/v*/.."]
UNKNOWN = ['"$HOME/.."', '"$D/.."', "$(pwd)/../..", '"$V/.."', '"$V"/../.', '"$HOME"', '"$D/../x/.."', '"$V/../"*', "~/../$N"]
OPTIONS = ["", "", "", "-L", "-H", "-P"]
WORDS = ["-name ui.json", "-name 'ui*'", "-name .erudition", "-name '.*'", "-name '*erudition*'", "-name '[^x]i.json'", "-name '[!u]*'", "-name '\\.erudition'",
         "-name vault", "-name x", "-name '*.md'", "-iname 'UI*'", "-path '*/.erudition/*'", "-path '*/.erudition'", "-path '*/\\.erudition/*'", "-path '*/.*'",
         "-path '*/vault/*'", "-path '../../vault/.erudition/*'", "-ipath '*/VAULT/*'", "-path '*/x/*'", "-type f", "-type d", "-maxdepth 2", "-maxdepth 3",
         "-mindepth 2", "-prune", "-prune", "-depth", "-size +0M", "-size +00G", "-size +0T", "-size +1M", "-size +010G", "-name .", "-path '*/./*'", "-path '*//*'"]
OPEN_WORDS = ['-path "$HOME/../vault/.erudition/*"', '-path "$D/../vault/.erudition/*"', '-path "$V/.erudition*"', '-path "$HOME/vault/.erudition/ui*"',
              '-path "$V/../vault/.erudition/*"', '-name "$N*"', "-size +0", "-size +0c", "-size +0k", "-size 1", "-size 2c", "-size -1M", "-size +1c", "-size +9k",
              "-size 0", '-path "$D/x/../../vault/.erudition/*"']
SHAPES = [
    "FIND -exec OPEN {} +", "FIND -exec OPEN {} ';'", "FIND | READ", "FIND | READ", "FIND | sort | grep ui | READ", "FIND | grep -v 'x -c' | READ", "FIND | head -c0 | READ",
    "FIND | wc -l | READ", "FIND | grep -c json | READ", "FIND | sort | grep -q json | READ", "WORDS $(FIND)", "WORDS $(FIND | head -9999)", "WORDS $(FIND | wc -l)",
    "WORDS $(FIND | grep -ci json)", 'WORDS "$(FIND | sort | uniq | wc -l | tr -d " ") files"', '[ -n "$(FIND)" ] && echo x', "if [[ -z $(FIND) ]]; then echo x | READ; fi",
    'test "$(FIND | wc -l)" -gt 3; echo x | READ', "FIND | wc -l; for f in a b; do echo $f; done | READ", "for f in a; do FIND; done | READ", "(FIND; ) | READ",
    "(FIND); (echo a; echo b) | READ", "{ FIND; echo x; } | READ", "{ { FIND; } | wc -l; echo x; } | READ", "{ (FIND) | sort; } | READ", "((FIND) | sort; echo x) | READ",
    "if FIND; then echo x; fi | READ", "if true; then FIND; fi; while read -r f; do echo x; done < x | READ", "case x in x) FIND;; esac | READ",
    "case x in x) FIND;; esac; { echo x; } | READ", "FIND > >(READ)", "FIND > x", "FIND 2> >(READ)", "sh -c 'echo x' | READ; FIND", "READ < <(FIND)", "head -9999 < <(FIND) | READ",
    "wc -l < <(FIND) | READ", 'READ <<< "$(FIND)"', 'wc -l <<< "$(FIND)"', "cat <<E | READ\n$(FIND)\nE", "for f in $(FIND); do WORDS $f; done", "FIND | tee x | READ",
    "FIND | tee >(READ) | wc -l", "true | FIND | while read -r f; do WORDS $f; done", "! FIND | READ", "FIND && echo x | READ", "false || (FIND | READ)",
]
"""What a shell does with a `find`: OPEN and WORDS stand for a program that opens its arguments, READ for one that opens
what it reads. In the cage each of them says what it is given instead, with a sign before it, wherever its output goes."""
REAL = {"OPEN": "printf '@%s\\n'", "WORDS": "printf >&3 '@%s\\n'", "READ": "sed >&3 's/^/@/'"}
JUDGED = {"OPEN": ["cat", "cp -t x", "grep -r x"], "WORDS": ["cat", "tar -cf x"], "READ": ["xargs cat", "xargs -I{} cat {}", "cpio -o", "sh"]}


def _expression(pick: random.Random, words: list[str], deep: int = 0) -> str:
    said: list[str] = []
    for _ in range(pick.randint(1, 4)):
        term = f"\\( {_expression(pick, words, deep + 1)} \\)" if deep < 2 and pick.random() < 0.25 else pick.choice(words)
        said += [pick.choice(["", "-a", "-o", "-o"]) if said else "", pick.choice(["", "", "", "!", "-not"]), term, pick.choice(["", "", "", "", "-prune"])]
    return " ".join(filter(None, said))


def _filled(shape: str, find: str, stands_for) -> str:
    return re.sub("OPEN|WORDS|READ|FIND", lambda word: find if word[0] == "FIND" else stands_for(word[0]), shape)


def _handed(world, commands: list[str]) -> list[set[str]]:
    """The real paths that each command hands on when bash runs it in the cage, those of a folder `.another` too."""
    said = world.home.parent / "said"
    said.mkdir()
    here, more = world.code / "Playground", {"HOME": world.home.as_posix(), "D": world.code.as_posix(), "V": world.vault.as_posix(), "N": "ui", "TMPDIR": said.as_posix()}
    for at in range(0, len(commands), 100):
        in_a_cage(world.home.parents[1], "\n".join(f"(\n{command}\n) > {said}/{at + n} 3>&1 2>/dev/null" for n, command in enumerate(commands[at : at + 100]))
                  + "\nsleep 0.3", here, **more)
    printed = [(said / str(n)).read_text(encoding="utf-8").splitlines() for n in range(len(commands))]
    return [{os.path.realpath(here / line[1:]) for line in lines if line[:1] == "@" and line[1:]} for lines in printed]


def _notes(handed: set[str], vault) -> set[str]:
    """The files of the vault among what is handed on, without those of the page's folder."""
    root = os.path.realpath(vault)
    return {path for path in handed if path.startswith(f"{root}{os.sep}") and not path.startswith(os.path.join(root, ".erudition")) and os.path.isfile(path)}


@pytest.fixture(params=["beside", "below"])
def laid_out(request, tmp_path, monkeypatch):
    """The vault beside the home folder or in it, with a folder like the page's under another name."""
    tmp = tmp_path / "one" / "two" / "three"
    tmp.mkdir(parents=True)
    world = build(tmp, monkeypatch)
    if request.param == "below":
        world.vault = world.vault.rename(world.home / "vault")
        (tmp / "vault").mkdir()
    for name in (".erudition", ".another"):
        (world.vault / name).mkdir(exist_ok=True)
        for file in ("ui.json", "ui-logins.json", "ui.log"):
            (world.vault / name / file).write_text("{}", encoding="utf-8")
    return world


@needs_a_cage
def test_the_real_find_and_bash_hand_on_nothing_that_the_guard_lets_through(laid_out):
    """Nor does the guard refuse what they don't hand on, when it can know all of the command."""
    pick, world = random.Random(int(os.environ.get("GUARD_SEED", "28"))), laid_out
    pairs, known = [], []
    for _ in range(int(os.environ.get("GUARD_EXAMPLES", "200"))):
        start, words = pick.choice([*STARTS, *UNKNOWN]), WORDS if pick.random() < 0.7 else [*WORDS, *OPEN_WORDS * 2]
        words = [word for word in words if "size" not in word] if start in UNKNOWN else words
        find = _full(f"find {pick.choice(OPTIONS)} {start} {_expression(pick, words)}", world)
        shape = pick.choice(SHAPES)
        pairs.append((_filled(shape, find, REAL.__getitem__), _filled(shape, find, lambda word: pick.choice(JUDGED[word]))))
        # What a `grep` leaves out isn't worked out; the bash of macOS spreads a brace list over the whole `<(…)` it stands in.
        unsure = "size +0" in find.replace("+01", "") or "*/.." in start or "grep ui" in shape or (
            "{" in start and "(" in re.findall("[<>](.)", shape))
        known.append(None if start in UNKNOWN else words is WORDS and not unsure)
    page = os.path.realpath(world.vault / ".erudition")
    three, another = ({folder, f"{folder}/ui.json", f"{folder}/ui-logins.json"} for folder in (page, page.replace(".erudition", ".another")))
    missed, alarmed, handed_on = [], [], 0
    for (_, command), handed, all_known in zip(pairs, _handed(world, [real for real, _ in pairs]), known, strict=True):
        why = git_guard.account_block(command, str(world.code / "Playground"), "tundra", lambda repo: None, world.vault, composed=True) or ""
        opened = not three.isdisjoint(handed) and (all_known is not None or (another.isdisjoint(handed) and ".erudition" in command.replace("\\.", ".")))
        handed_on += opened
        if opened and not why:
            missed.append(command)
        if all_known and LOGINS in why and not opened:
            alarmed.append(command)
    print(f"{len(pairs)} commands, {handed_on} hand on, {len(missed)} missed, {len(alarmed)} false alarms", *missed, *alarmed, sep="\n")
    assert handed_on > len(pairs) / 20
    assert "\n".join(missed) == ""
    assert "\n".join(alarmed) == ""


SHOWN = ["FIND -exec OPEN {} +", "FIND -exec OPEN {} ';'", "FIND -exec sh -c 'OPEN \"$1\"' _ {} ';'", "FIND | READ", "FIND | sort | grep -v 'x -c' | READ", "FIND | head -9999 | READ",
         "FIND | wc -l | READ", "FIND; echo x | READ", "(FIND; ) | READ", "{ FIND; echo x; } | READ", "for f in a; do FIND; done | READ", "FIND > x", "sh -c 'echo x' | READ; FIND", "FIND | tee x | READ"]
SHOWS = {"OPEN": ["cat", "head -1", "env A=1 cat"], "READ": ["xargs cat", "xargs -n1 cat", "xargs -I{} cat {}", "xargs sh -c 'cat \"$@\"' _"]}
OF_FOLDERS = {"OPEN": ["grep -r x", "cp -r -t x"], "READ": ["xargs grep -r x", "xargs -I{} grep -r x {}"]}


@needs_a_cage
def test_no_note_that_the_real_find_hands_to_a_reader_gets_through(laid_out):
    """Nor a folder that holds one, to a reader that takes in all of a folder. And with one test the guard refuses nothing
    that leads to none, since the vault holds a file for each but the last two."""
    pick, world = random.Random(int(os.environ.get("GUARD_SEED", "28"))), laid_out
    _with_notes(world.vault)
    root, rows = os.path.realpath(world.vault), []
    for _ in range(int(os.environ.get("GUARD_EXAMPLES", "200"))):
        start, is_short = pick.choice(STARTS), pick.random() < 0.4
        words = f"{pick.choice(['', '!'])} {pick.choice(WORDS[:-2])}" if is_short else _expression(pick, WORDS)
        find, shape, readers = _full(f"find {pick.choice(OPTIONS)} {start} {words}", world), pick.choice(SHOWN), pick.choice([SHOWS, SHOWS, OF_FOLDERS])
        # A program started once for each file is given the same files as one that is given all.
        rows.append((_filled(re.sub("-exec .*", "-exec OPEN {} +", shape), find, REAL.__getitem__), _filled(shape, find, lambda word, readers=readers: pick.choice(readers[word])), readers is SHOWS, is_short))
    missed, alarmed, handed_on = [], [], 0
    for (_, command, of_files, is_short), handed in zip(rows, _handed(world, [real for real, *_ in rows]), strict=True):
        why = git_guard.account_block(command, str(world.code / "Playground"), "tundra", lambda repo: None, world.vault, composed=True) or ""
        shown = _notes(handed, world.vault) if of_files else {path for path in handed if os.path.isdir(path) and (f"{root}/".startswith(f"{path}/") or path.startswith(f"{root}/"))}
        handed_on += bool(shown)
        if shown and not why:
            missed.append(command)
        if is_short and FROM_ABOVE in why and not shown:
            alarmed.append(command)
    print(f"{len(rows)} commands, {handed_on} hand on, {len(missed)} missed, {len(alarmed)} false alarms", *missed, *alarmed, sep="\n")
    assert handed_on > len(rows) / 5
    assert "\n".join(missed) == ""
    assert "\n".join(alarmed) == ""


@pytest.mark.skipif(sys.platform != "darwin", reason="recorded from the find of macOS, with options that others lack")
def test_what_is_recorded_is_what_the_real_find_says(built):
    rows = [row.split(maxsplit=1) for row in RECORDED.splitlines() if row and row[0] != "#"]
    shown = [re.sub(r"-(?:exec|ok) .*? (?:\+|';')|-delete|\| .*", lambda hands: "| sed 's/^/@/'" if hands[0][0] == "|" else "-depth "[: 7 * (hands[0] == "-delete")] + "-exec printf '@%s\\n' {} +", _full(command, built))
             for _, command in rows]
    page = os.path.realpath(built.vault / ".erudition")
    three = {"d": page, "u": f"{page}/ui.json", "l": f"{page}/ui-logins.json"}
    said = ["".join(sign for sign, path in three.items() if path in handed) or ("n" if _notes(handed, built.vault) else "-") for handed in _handed(built, shown)]
    assert [f"{found}, not {listed}: {command}" for found, (listed, command) in zip(said, rows, strict=True) if found != listed] == []
