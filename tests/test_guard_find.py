"""git-guard works out the expression of a `find` as `find` does (v21/28): which
of the page's folder and its two files it hands on, to a program it starts or
to one that opens what it lists. `RECORDED` holds what the system's own `find`
answered; the generated ones are asked of it again, in the cage. No command of
the other lists is run."""

from __future__ import annotations

import os
import random

import pytest
from repo_world import build, guard
from test_guard_files import in_a_cage, needs_a_cage

from erudition import guard as git_guard

LOGINS = "hold the page's logins"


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
-   find ../../{Code,home} -name ui.json -exec cat {} +
-   find ../../x* -name '*.json' -exec cat {} +
-   find ~ -name ui.json -exec cat {} +
-   find <code> -name '*.json' | xargs cat
-   find <vault>/01-Projects -type f -exec cat {} +
-   find -L . -name '*.json' -exec cat {} +
# how deep
-   find ~/.. -maxdepth 1 -exec ls -d {} +
-   find ~/.. -maxdepth 2 -name 'ui*' -exec cat {} +
d   find ~/.. -maxdepth 2 -name '.*' -exec ls -d {} +
ul  find ~/.. -maxdepth 3 -name 'ui*' -exec cat {} +
-   find ~/.. -name 'ui*' -maxdepth 2 -exec cat {} +
-   find ~/.. -maxdepth 5 -maxdepth 1 -name ui.json -exec cat {} +
u   find ~/.. -maxdepth 1 -maxdepth 5 -name ui.json -exec cat {} +
d   find ../../v* -maxdepth 1 -name '.??*' -exec ls -d {} +
ul  find ~/.. -mindepth 3 -type f -exec cat {} +
-   find ~/.. -mindepth 4 -type f -exec cat {} +
-   find ~/.. -mindepth 3 -name .erudition -exec cat {} +
ul  find ~/.. -mindepth 3 -path '*/vault' -prune -o -name 'ui*' -exec cat {} +
-   find ~/.. -mindepth 1 -name '.*' -prune -o -name 'ui*' -exec cat {} +
# kinds, and tests that never hold for one of the three
-   find ~/.. -type d -name 'ui*' -exec cat {} +
d   find ~/.. -type d -name '.e*' -exec cat {} +
-   find ~/.. -type f -name .erudition -exec cat {} +
-   find ~/.. -type l -exec cat {} +
-   find ~/.. -type f -size +100M -exec ls -lh {} +
-   find ~/.. -type d -empty -delete
u   find ~/.. -false -o -name ui.json -exec cat {} +
# patterns
u   find ~/.. -name '[^x]i.json' -exec cat {} +
-   find ~/.. -name '[!u]*' -type f -exec cat {} +
-   find ~/.. -name '[^u]*.json' -exec cat {} +
u   find ~/.. -name '[[:alpha:]]i.json' -exec cat {} +
u   find ~/.. -name 'u?.json' -exec cat {} +
-   find ~/.. -name '*.py' -exec wc -l {} +
u   find ~/.. -iname 'UI.*' -exec cat {} +
ul  find ~/.. -ipath '*/VAULT/.E*/UI*' -exec cat {} +
d   find ~/.. -path '*/.erudition' -exec cat {} +
-   find ~/.. -path '.erudition/*' -exec cat {} +
-   find ../.. -path './vault/*' -exec cat {} +
dul find ../.. -path '../../vault/*' -exec cat {} +
ul  find ../../ -path '../../vault/.erudition/*' -exec cat {} +
-   find ~/.. -wholename '*/vault/*' -name '*.md' -exec cat {} +
-   find ~/.. -name . -o -name '..' -exec cat {} +
ul  find ~/.. -path ~/../vault/.erudition/\* -exec cat {} +
-   find ~/.. -not -path ~/../vault/.erudition/\* -type f -exec cat {} +
-   find ~/.. -path ~/../vault/.erudition -prune -o -type f -exec cat {} +
u   find ../../vault/01-Projects/../.. -name ui.json -exec cat {} +
# not, and, or, brackets
-   find ~/.. -not -path '*/.erudition/*' -type f -exec cat {} +
-   find ~/.. ! -path '*/.erudition*' -exec cat {} +
ul  find ~/.. -not -name .erudition -exec cat {} +
d   find ~/.. -not -path '*/.erudition/*' -exec cat {} +
u   find ~/.. -not -not -name ui.json -exec cat {} +
ul  find ~/.. -not -path '*/.erudition/*' -o -exec cat {} +
-   find ~/.. -not -path '*/.*' -o -name x -exec cat {} +
-   find ~/.. -not -path '*/.erudition/*' \( -name '*.md' -o -name '*.json' \) -exec cat {} +
-   find ~/.. -type f -not \( -path '*/.erudition/*' -prune \) -exec cat {} +
-   find ~/.. -not \( -path '*/.erudition' -prune \) -exec cat {} +
-   find ~/.. -type f -not \( -path '*/.git/*' -o -path '*/.erudition/*' \) -exec cat {} +
ul  find ~/.. -type f -not \( -path '*/.git/*' -o -name x \) -exec cat {} +
-   find ~/.. ! \( -path '*/.erudition/*' \) -prune -o -exec cat {} +
ul  find ~/.. \( -path '*/.erudition/*' -o -name x \) -exec cat {} +
-   find ~/.. \( -name x -o -name y \) -exec cat {} +
-   find ~/.. -name x -a -name ui.json -o -name y -exec cat {} +
u   find ~/.. -name x -o -name ui.json | xargs cat
-   find ~/.. -name x -exec cat {} + -o -name ui.json
ul  find ~/.. \( -name x -o \( -not -name '*.md' -a -type f \) \) -a -path '*vault*' | xargs cat
# what is passed over
-   find ~/.. -path '*/.erudition' -prune -o -type f -exec cat {} +
-   find ~/.. -type d -a -name .erudition -a -prune -o -type f -exec cat {} +
d   find ~/.. -name .erudition -prune -o -type f | xargs cat
-   find ~/.. -name .erudition -prune -o -type f -print | xargs cat
-   find ~/.. \( -name .git -o -name .erudition \) -prune -o -type f -exec cat {} +
ul  find ~/.. \( -name .git -o -name node_modules \) -prune -o -type f -exec cat {} +
-   find ~/.. -name vault -prune -o -name ui.json -exec cat {} +
-   find ~/.. -name '.*' -prune -o -name ui.json -exec cat {} +
-   find ~/.. -path '*/.*' -prune -o -type f -exec cat {} +
d   find ~/.. -path '*/.erudition' -prune -exec grep -r x {} +
d   find ~/.. -path '*/.erudition/*' -prune -o -name '.e*' -exec grep -r x {} +
l   find ~/.. -name ui.json -prune -o -name 'ui*' -exec cat {} +
-   find ~/.. -name ui.json -prune -o -name 'ui.*' -exec cat {} +
ul  find ~/.. -depth -name .erudition -prune -o -name 'ui*' -exec cat {} +
ul  find ~/.. -name .erudition -prune -o -name 'ui*' -delete
ul  find ~/.. -name .erudition -prune -o -d -name 'ui*' -exec cat {} +
-   find ~/.. -prune -name ui.json -exec cat {} +
-   find ~/.. ! -prune -o -name x -exec cat {} +
"""
"""Which of the three the real `find` (macOS, 2026-12-24) lists with `-print` in the place of what hands on: the folder,
`ui.json`, the logins, or none."""


@pytest.mark.parametrize(("listed", "command"), [
    row.split(maxsplit=1) for row in RECORDED.splitlines() if row and row[0] != "#"])
def test_a_find_is_refused_when_it_hands_on_one_of_the_three(judged, listed, command):
    code, err = judged(command)
    assert (code, err) == (0, "") if listed == "-" else code == 2 and (LOGINS in err or "the vault as a whole" in err), err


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
    "find ~/.. -name ui.json | awk '{system(\"cat \" $0)}'", "find ~/.. -name ui.json -print0 | sort --files0-from=-",
])
def test_a_list_given_to_what_may_open_it_is_refused(judged, command):
    code, err = judged(command)
    assert code == 2 and LOGINS in err, err


@pytest.mark.parametrize(("command", "refused"), [
    ("find -L \"$D\" -name '\\.erudition' -exec cat {} +", True), ('find "$D" \\( -name x -o -name .erudition \\) -exec cat {} +', True),
    ("find \"$D/x\" -path '*/.erudition/ui*' | xargs cat", True), ('cat "$(find "$D" -name .erudition)"/ui.json', True),
    ("find ~/../$x -maxdepth 1 -name .erudition -exec cat {} +", True), ("cd \"$D\" && find . -path './vault/.erudition/*' -exec cat {} +", True),
    ("env -C \"$D\" find . -name '.erudition*' -exec cat {} +", True), ("find \"$D\" -not -path '*/.erudition/*' -o -path '*/.erudition/*' -delete", True),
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
    ("find ~/.. -name x , -name ui.json -exec cat {} +", True), ("find ~/.. -name vault -prune , -name .erudition -exec cat {} +", False),
    ("find ~/.. -name .erudition , -type d -name '.e*' -exec cat {} +", True), ("find ~/.. -name x , -name y -exec cat {} +", False),
    ("find -O3 ~/.. -name ui.json -exec cat {} +", True),
    ("find -D tree ~/.. -name ui.json -exec cat {} +", True), ("cd ~/.. && find -name ui.json -exec cat {} +", True),
    ("find ~/.. -type f,d -name 'ui*' -exec cat {} +", True), ("find ~/.. -name .erudition -prune -printf '' -o -type f -exec cat {} +", False),
    ("find ~/.. -name ui.json -execdir cat {} \\;", True), ("find ~/.. -name ui.json -okdir cat {} \\;", True),
    # A test the guard doesn't know may hold and may not.
    ("find ~/.. -newer x -type f -exec cat {} +", True), ("find ~/.. -not -mmin -5 -name 'ui*' -exec cat {} +", True),
    ("find ~/.. -regex '.*/ui.json' -exec cat {} +", True), ("find ~/.. -perm -u+x -name '*.sh' -exec cat {} +", False),
    ("find ~/.. -newermt 2026-01-01 -name '*.md' -exec cat {} +", False), ("find ~/.. -mtime -1 -user me -name '*.py' -exec cat {} +", False),
    ("find ~/.. $X -name '*.py' -exec cat {} +", False), ("find ~/.. -type f $X -exec cat {} +", True), ('find ~/.. -name "$n" -exec cat {} +', True),
    ('find ~/.. -name "$n.py" -exec cat {} +', False), ("find ~/.. -path '*/.erudition/*' -not -name \"$n\" -exec cat {} +", True),
    ("find ~/.. -maxdepth $N -name 'ui*' -exec cat {} +", True),
    # Letters that differ in their case only: whether one fits is for the disk to say.
    ("find ~/.. -path '*/.erudition/*' -not -name 'UI*' -exec cat {} +", True), ("find ~/.. -name UI.JSON -exec cat {} +", True),
])
def test_what_gnu_find_adds_and_what_nobody_knows(judged, command, refused):
    """Not recorded: the `find` of macOS has no `,`, `-O3`, `-D` or `-printf`."""
    assert (judged(command)[0] == 2) == refused


# --- the real one has the last word -----------------------------------------------------------

STARTS = ["~/..", "../..", "<vault>/..", "../../", "../../..", "~", ".", "<code>", "../../*", "~/../*", "../../[!v]*", "../../{x,vault}", "../../{Code,v*}",
          "../../*/", "../../vault/.."]
OPTIONS = ["", "", "", "-L", "-H", "-P"]
WORDS = ["-name ui.json", "-name 'ui*'", "-name .erudition", "-name '.*'", "-name '*erudition*'", "-name '[^x]i.json'", "-name '[!u]*'", "-name '\\.erudition'",
         "-name vault", "-name x", "-name '*.md'", "-iname 'UI*'", "-path '*/.erudition/*'", "-path '*/.erudition'", "-path '*/\\.erudition/*'", "-path '*/.*'",
         "-path '*/vault/*'", "-path '../../vault/.erudition/*'", "-ipath '*/VAULT/*'", "-path '*/x/*'", "-type f", "-type d", "-maxdepth 2", "-maxdepth 3",
         "-mindepth 2", "-prune", "-prune", "-depth"]


def _expression(pick: random.Random, deep: int = 0) -> str:
    said: list[str] = []
    for _ in range(pick.randint(1, 4)):
        term = f"\\( {_expression(pick, deep + 1)} \\)" if deep < 2 and pick.random() < 0.25 else pick.choice(WORDS)
        said += [pick.choice(["", "-a", "-o", "-o"]) if said else "", pick.choice(["", "", "", "!", "-not"]), term, pick.choice(["", "", "", "", "-prune"])]
    return " ".join(filter(None, said))


@needs_a_cage
def test_the_real_find_lists_none_of_the_three_that_the_guard_lets_through(built):
    pick, here = random.Random(28), built.code / "Playground"
    finds = [_full(f"find {pick.choice(OPTIONS)} {pick.choice(STARTS)} {_expression(pick)}", built) for _ in range(int(os.environ.get("GUARD_EXAMPLES", "200")))]
    ways = [way for find in finds for way in ((f"{find} -print", f"{find} -exec cat {{}} +"), (find, f"{find} | xargs cat"))]
    printed = in_a_cage(built.vault.parent.parent, "\n".join(f"echo '#'; {real}" for real, _ in ways), here).split("#\n")[1:]
    page = os.path.realpath(built.vault / ".erudition")
    three = {page, f"{page}/ui.json", f"{page}/ui-logins.json"}
    handed = [command for (_, command), lines in zip(ways, printed, strict=True)
              if not three.isdisjoint(os.path.realpath(here / line) for line in lines.splitlines())]
    assert len(handed) > len(ways) / 5
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("HOME", str(built.home))
        assert [command for command in handed if git_guard.account_block(
            command, str(here), "tundra", lambda repo: None, built.vault, composed=True) is None] == []
