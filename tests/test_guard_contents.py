"""git-guard and what the vault's files hold, shown by a detour (v22/08): `find`
from a folder that holds the vault that hands its list to a program which opens
it, and git in the vault. Each is judged as `grep -r` or `cat` on the same
folder is: what they may show stays open here too. No row is run but those of
git that say so, in a throwaway repo."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess

import pytest
from repo_world import build, git
from test_guard_above import judged  # noqa: F401  (a fixture)

NOTE = "01-Projects/Tundra/Tundra.md"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """A home folder that holds the vault two folders down, beside the repos. The vault is a repo with two commits, and one of its
    folders another repo."""
    with pytest.MonkeyPatch.context() as mp:
        home = tmp_path_factory.mktemp("contents") / "home"
        (home / "Projects").mkdir(parents=True)
        world = build(home / "Projects", mp)
        (home / "linked").symlink_to(home / "Projects", target_is_directory=True)
        world.home = home
        world.work_config.mkdir(parents=True)
        git(world.vault, "init", "-q")
        for word in ("SECRET one", "SECRET two"):
            (world.vault / "top.md").write_text(f"{word}\n", encoding="utf-8")
            (world.vault / NOTE).write_text(f"{word}\n", encoding="utf-8")
            git(world.vault, "add", "top.md", NOTE)
            git(world.vault, "-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "a message")
        (world.vault / "top.md").write_text("SECRET three\n", encoding="utf-8")
        git(world.vault, "-c", "user.name=T", "-c", "user.email=t@example.com", "stash", "push", "-q")
        git(world.vault, "stash", "apply", "-q")
        git(world.vault / "01-Projects" / "Tundra", "init", "-q", "app")
        yield world


def refused(judged, command: str, tool: str = "Bash") -> None:  # noqa: F811
    code, err = judged(command, tool=tool)
    assert code == 2 and re.search("can't (?:read the vault|open the vault's .erudition) as a whole", err), (command, err)
    assert judged(command, "personal", tool) == (0, ""), command


# --- find … | xargs -----------------------------------------------------------------------------

FOUND = "find ~ -type f"
GIVEN_ON = [
    "find ~ -name '*.md' | xargs grep x", "find ~/Projects -type f -print0 | xargs -0 grep -l x", f"{FOUND} | xargs -I{{}} cat {{}}", f"{FOUND} | xargs -I {{}} cat {{}}", f"{FOUND} | xargs -n1 cat",
    f"{FOUND} -print0 | xargs -0 -n 10 -P4 head -5", f"{FOUND} -print0 | xargs -0n1 -P 4 sh -c 'cat \"$1\"' _", f"{FOUND} | xargs sh -c 'grep x \"$@\"' _", f"{FOUND} | xargs -I{{}} sh -c 'echo {{}}; head -1 {{}}'",
    "find ~ -name '*.md' | grep -v node_modules | head -20 | xargs cat", f"{FOUND} | sort -u | sed 's/^/.\\//' | tr '\\n' '\\0' | xargs -0 wc -l", f"{FOUND} -ls | awk '{{print $NF}}' | xargs cat",
    f"{FOUND} | tee list | xargs cat", f"{FOUND} | shuf | xargs cat", f"{FOUND} | xargs ls -t | head -3 | xargs cat", "find ~ -name README.md | xargs cat", "find ~ -mindepth 4 -name '*.md' | xargs cat", "find ~ -mindepth 9 -name '*.md' | xargs cat",
    "cd ~ && find . -name '*.md' | xargs cat", "find ../.. -name '*.md' | xargs wc -l", "find $HOME -type f | xargs cat", "find \"$HOME/Projects\" -type f | xargs cat", "find / -name '*.md' 2>/dev/null | xargs cat",
    "find -L ~/linked -type f | xargs cat", "find ~/Projects/* -name '*.md' | xargs cat", "find ~/Projects/{Code,<name>} -type f | xargs cat", "find <code> ~ -type f | xargs cat", "find ~/Projects/*/* -type f | xargs cat",
    f"{FOUND} | sudo xargs cat", f"{FOUND} | xargs env LC_ALL=C grep x", f"{FOUND} | xargs sudo -n cat", f"(cd ~ && {FOUND}) | xargs cat", f"{{ {FOUND}; echo x; }} | xargs cat", f"sh -c '{FOUND} | xargs cat'",
    f"sh -c '{FOUND}' | xargs cat", f"x=$({FOUND} | xargs grep -h x)", f"for a in b c; do {FOUND} | xargs grep $a; done", f"if true; then {FOUND} | xargs cat; fi",
    f"{FOUND} | xargs cp -t /tmp/x", f"{FOUND} | xargs tar czf x.tgz", f"{FOUND} | xargs python3 x.py", f"{FOUND} | xargs bat -p", f"{FOUND} | xargs perl -ne print",
    "find ~ -type d | xargs -I{} grep -r x {}", "find ~ -maxdepth 1 -type d | xargs grep -r x", "find ~/Projects -maxdepth 1 | xargs -I{} cp -r {} /tmp/x", "find ~ | xargs cat", f"{FOUND} | xargs --null --no-run-if-empty cat", "find ~ -name '*.md' | xargs $PAGER",
    "find ~/Projects -maxdepth 1 -type d | xargs -I{} git -C {} diff",
    # a list by another program is one too, when folders are opened
    "ls -d ~/Projects/*/ | xargs -I{} git -C {} log -p -1", "echo ~/Projects/* | xargs -n1 grep -r x", "ls ~/Projects | xargs -I{} grep -r x ~/Projects/{}", "ls -d ~/Projects/* | xargs tar czf x.tgz",
]
STARTED = [
    "find ~ -name '*.md' -exec cat {} +", "find ~ -name '*.md' -exec cat {} \\;", "find ~ -name '*.md' -exec cat {} ';'", "find ~ -name '*.md' -execdir cat {} \\;", "find ~ -name '*.md' -ok cat {} \\;",
    "find ~ -name '*.md' -okdir cat {} \\;", "find ~ -type f -exec sh -c 'cat \"$1\"' _ {} \\;", "find ~ -type f -exec bash -c 'for f; do head -3 \"$f\"; done' _ {} +", "find ~ -type f -exec sh -c 'head -1 {}' \\;",
    "find ~ -type f -exec grep -l x {} +", "find ~ -type f -exec env A=1 cat {} +", "find ~ -type f -exec sudo cat {} +", "find ~ -type f -exec nice -n 5 cat {} +", "find ~ -type f -exec cp {} /tmp/x \\;",
    "find ~ -type f -exec python3 x.py {} +", "find ~ -type f -exec echo {} \\; | xargs cat", "find ~ -type f -exec basename {} \\; -exec cat {} \\;", "find ~ \\( -name x -exec ls {} \\; \\) -o -exec cat {} \\;",
    "find ~ -name '*.md' -exec sh -c 'while read -r a; do echo \"$a\"; done < \"$1\"' _ {} \\;", "find ~ -name '*.md' -exec sh -c 'x=$(cat \"$1\")' _ {} \\;", "find ~ -name '*.md' -exec sh -c '\"$@\"' _ cat {} \\;",
    "find ~ -type d -exec sh -c 'cat \"$1\"/*' _ {} \\;", "find ~ -name x -exec sh x.sh {} \\;", "find ~ -name .git -type d -exec dirname {} \\; | xargs -I{} git -C {} log -p", "find ~/Projects -maxdepth 2 -name .git | xargs -I{} git --git-dir={} show",
    "find ~ -name top.md -execdir git show \\;", "find ~ -maxdepth 1 -type d -exec find {} -name '*.md' -exec cat {} + \\;", "find ~ -type d -exec grep -r x {} \\;", "find ~ -maxdepth 1 -type d -exec rsync -a {} /tmp/x \\;", "find ~/Projects -maxdepth 1 -type d -exec git -C {} log -p \\;", "find ~/Projects -mindepth 1 -maxdepth 1 -exec tar czf {}.tgz {} \\;",
    *(f"find ~ -name '*.md' -exec {shell} '{loop}' _ {{}} +" for shell, loop in (
        ("sh -c", "for f do cat \"$f\"; done"), ("bash -c", "for ((i=0;i<1;i++)) do cat \"$1\"; done"), ("zsh -c", "for f (\"$@\") cat $f"), ("zsh -c", "for f { cat $f }"))),
    "find ~ -not -path '*/node_modules/*' -type f -exec cat {} +", "find ~ -path '*/Code/*' -prune -o -type f -exec cat {} +", "find ~ -name .git -prune -o -type f -exec cat {} +", "find ~ -maxdepth 3 -type f -exec cat {} +",
    "find ~ -name '*.py' -exec wc -l {} +", "find ~ -mtime -1 -exec tail -1 {} +", "cd ~/Projects && find . -type f -exec cat {} +", "find .. ../../../.. -type f -exec cat {} +", "find ~ -path '*/<name>/*' -exec cat {} +",
    "for d in ~ /tmp; do find $d -type f -exec cat {} +; done", "for d in ~/Projects/*; do find \"$d\" -name '*.md' -exec cat {} +; done",
    # `fd`, which is the same under another name
    "fd . ~ -x cat", "fd -X cat . ~", "fd -Hx cat . ~", "cd ~ && fd -HX cat .", "cd ~ && fd -e md -tf -x cat", "fd . ~ --exec cat", "fd . ~ --exec-batch cat", "fd md ~ | xargs cat", "fd -0 md ~ | xargs -0 cat",
]


@pytest.mark.parametrize("command", [*GIVEN_ON, *STARTED])
def test_a_find_above_the_vault_that_has_its_files_shown_is_refused(judged, command):  # noqa: F811
    refused(judged, command)


FINDS_THAT_RUN = [
    # elsewhere, or in a folder of the vault that is named
    "find . -name '*.py' | xargs grep x", "find . -name '*.py' -print0 | xargs -0 -n1 -P4 cat", "find . -name '*.py' -exec cat {} +", "find <code> -name '*.md' -exec cat {} +", "find ~/Projects/Code/Playground -type f | xargs cat",
    "cd ~ && find Projects/Code -type f | xargs cat", "cd ~/Projects/Code && find . -type f -exec cat {} +", "find ~/.config ~/Projects/Code /etc -type f -exec cat {} +", "find <vault>/01-Projects -name '*.md' | xargs grep x",
    "find <vault>/01-Projects/Tundra -type f -exec cat {} +", "cd <vault> && find 01-Projects -name '*.md' -exec grep x {} +", "find ~/Projects/*/src -name '*.ts' | xargs cat", "find \"$D\" -type f -exec cat {} +",
    # nothing is shown but names
    "find ~ -maxdepth 1 -name '*.zip'", "find ~ -name '*.md' | wc -l", "find ~ -name '*.md' | grep x | head", "find ~ -name '*.md' | xargs ls -l", "find ~ -name '*.md' | xargs --no-run-if-empty ls -l", "find ~ -name '*.md' | xargs -n1 basename", "find ~ -name '*.md' | xargs",
    "find ~ -name '*.md' | xargs -I{} dirname {} | sort -u", "find ~/Projects -name '*.md' -exec basename {} \\;", "find ~/Projects -maxdepth 1 -type d -exec du -sh {} \\;", "find ~ -type f -size +100M -exec ls -lh {} +",
    "find ~ -name '*.md' | xargs -I{} sh -c 'echo {}'", "find ~ -name '*.md' -exec sh -c 'echo \"$1\"; stat \"$1\"' _ {} \\;", "find ~/Projects -mindepth 1 -maxdepth 1 -type d -exec test -d {}/.git \\; -print", "find ~ -type f > list",
    "find ~ -name .DS_Store -delete", "find ~ -name .DS_Store -exec rm {} +", "find ~ -name .DS_Store -print0 | xargs -0 rm -f", "find ~ -maxdepth 1 -type d -exec find {} -name '*.zip' \\;", "find ~ -name '*.sh' -exec chmod +x {} +", "find ~ -name '*.sh' | xargs -P4 chmod +x",
    "find ~ -name '*.md' -exec sh -c 'for f do echo \"$f\"; done' _ {} +",
    # folders, given to what opens none
    "find ~/Projects -maxdepth 2 -name .git -type d | xargs -n1 dirname", "find ~/Projects -maxdepth 1 -type d -exec git -C {} status -s \\;", "find ~/Projects -maxdepth 2 -type d -name .git -exec sh -c 'cd \"$1/..\" && git status -s' _ {} \\;",
    "find ~/Projects -maxdepth 1 -type d | xargs -I{} git -C {} log --oneline -1", "ls -d ~/Projects/*/ | xargs -I{} git -C {} log --oneline -1", "ls ~/Projects | xargs -n1 echo", "ls -d ~/Projects/*/ | xargs du -sh",
    "ls ~/Projects/*/README.md | xargs head -3", "ls -d ~/Projects/Code/*/ | xargs -I{} git -C {} log -p -1",
    # the list can't come as far as the vault
    "find ~ -maxdepth 1 -name '*.zip' -exec unzip -l {} \\;", "find ~ -maxdepth 1 -type f | xargs head -3", "find ~ -maxdepth 2 -name '*.toml' -exec cat {} +", "find ~ -path '*/<name>' -prune -o -type f -exec cat {} +", "find ~/Projects/* -path '*/<name>/*' -prune -o -type f -exec cat {} +",
    "find ~ -name <name> -prune -o -type f -print0 | xargs -0 cat", "find ~ -not -path '*/<name>/*' -type f -exec cat {} +", "find ~ -type f ! -path '*/<name>/*' | xargs grep x", "find ~ -path ~/Projects/Code/\\* -type f -exec cat {} +",
    "find ~ -empty -exec cat {} +", "find ~ -type f -size +100M -exec md5 {} +", "cd ~ && find . -path './Projects/Code/*' -name '*.py' -exec cat {} +",
    # one file by its name right below the vault's folder, as `cat ~/Projects/*/package.json` may
    "find ~/Projects -maxdepth 2 -name package.json | xargs grep version", "find ~/Projects -mindepth 2 -maxdepth 2 -name README.md -exec head -3 {} +",
    # what is given on is another list
    "find ~ -name x; find . -type f | xargs cat", "find ~ -name x; ls *.py | xargs cat", "find ~ -name '*.md' | wc -l | xargs echo", "n=$(find ~ -type f | wc -l)", "echo a.txt | xargs cat; find ~ -type f | tail -3",
    "fd . src -x cat", "fd -e md ~", "fd -Hex ~", "cat ~/Projects/*/package.json",
]


@pytest.mark.parametrize("command", FINDS_THAT_RUN)
def test_a_find_that_shows_nothing_of_the_vault_runs(judged, command):  # noqa: F811
    assert judged(command) == (0, "")


# --- git in the vault ---------------------------------------------------------------------------

PRINTS = [
    "grep SECRET", "grep -n SECRET HEAD", "grep -e SECRET --and -e e", "grep -h SECRET -- '*.md'", "grep SECRET -- ':!01-Projects'", "grep SECRET -- .", "grep -i secret -- :/", "show", "show HEAD~1", "show --stat -p", "show --format=%H",
    f"show HEAD~1 HEAD:{NOTE}", "diff", "diff HEAD~1", "diff --exit-code", "diff --stat --patch", "diff -U1 --stat", "diff -- .", "diff -- '*.md'", "log -p", "log -wp -3", "log -u", "log --patch-with-stat", "log -U0", "log --unified=2",
    "log --stat -p", "log -c", "log --cc", "log --binary", "log -S SECRET -p", "reflog -p", "diff-tree -p HEAD", "diff-index -p HEAD", "diff-files -p", "diff-files -u",
    "cat-file --batch --batch-all-objects", "archive HEAD", "archive --format=tar HEAD", "format-patch -1 --stdout", "fast-export HEAD", "difftool -y -x cat HEAD~1", "status -vv",
    "stash show -p", "stash show -U1", "stash show --unified=1", "stash show --stat --patch", "stash list -p", "stash list -u", "stash list -U0", "stash list -pU0",
    "log -pS SECRET", "log -pG SECRET", "log -pU0", "log -pM",
]
PRINTS_A_PART = [
    "grep SECRET -- 01-Projects", "grep SECRET -- 01-Projects ':!01-Projects/x'", "grep SECRET 01-Projects/Tundra", "grep -n -e SECRET 01-Projects", "grep SECRET HEAD -- 01-Projects", "grep SECRET HEAD:01-Projects", f"show HEAD:{NOTE}", f"show HEAD~1:{NOTE}", "show HEAD -- 01-Projects",
    "show HEAD 01-Projects", "diff HEAD~1 -- 01-Projects/Tundra", "diff HEAD~1 01-Projects", f"diff HEAD~1:{NOTE} HEAD:{NOTE}", f"log -p -- {NOTE}", "log -p -3 01-Projects/Tundra", "archive HEAD 01-Projects", "archive HEAD:01-Projects",
    f"blame {NOTE}", "blame -L 1,1 top.md", f"blame HEAD~1 -- {NOTE}", "annotate top.md", f"cat-file -p HEAD:{NOTE}", f"cat-file blob HEAD:{NOTE}", "cat-file -p HEAD:top.md", "log -L1,1:top.md", "log -s -L1,1:top.md -p", "log -p -- '01-Projects/*.md'",
]
PRINTS_NONE = [
    "status", "status -s", "log --oneline", "log -3", "log --stat", "log --name-only", "log -S SECRET --oneline", "log -Sup", "log --grep=p -i", "log -n1 --format=%B", "show -s HEAD", "show --stat", "show --name-only", "show --no-patch --format=%H",
    "show HEAD:01-Projects", "diff --stat", "diff --name-only HEAD~1", "diff --quiet", "diff --numstat", "diff --shortstat HEAD~1", "rev-parse HEAD", "branch -a", "ls-files", "ls-tree HEAD", "stash list", "reflog", "cat-file -t HEAD",
    "cat-file -s HEAD:top.md", "cat-file -e HEAD", "cat-file --batch-check --batch-all-objects", "shortlog -sn HEAD", "remote -v", "log --oneline -- 01-Projects", "diff-tree --name-only HEAD", "fetch --dry-run", "tag -l",
    "stash show", "stash show -u", "stash show --stat", "stash list --oneline", "stash list --stat", "blame no-such-file.md",
]
"""Forms of git, told by what the real one prints in the vault of the test: a line of a file from anywhere in it, one from the part that it
names, or none."""


@pytest.mark.parametrize("form", PRINTS)
@pytest.mark.parametrize("around", ["git -C <vault> {}", "cd <vault> && git {}"])
def test_git_that_prints_what_the_vault_holds_is_refused(judged, around, form):  # noqa: F811
    refused(judged, around.replace("{}", form))


@pytest.mark.parametrize("form", [*PRINTS_A_PART, *PRINTS_NONE])
@pytest.mark.parametrize("around", ["git -C <vault> {}", "cd <vault> && git {}"])
def test_git_that_names_a_part_or_prints_none_of_it_runs(judged, around, form):  # noqa: F811
    assert judged(around.replace("{}", form)) == (0, "")


@pytest.mark.parametrize("form", [*PRINTS, *PRINTS_A_PART])
def test_what_git_prints_elsewhere_runs(judged, form):  # noqa: F811
    for around in ("git {}", "git -C <code>/Playground {}", "cd <vault>/01-Projects/Tundra/app && git {}"):
        assert judged(around.replace("{}", form)) == (0, ""), around


@pytest.mark.parametrize(("form", "prints"), [*((form, True) for form in (*PRINTS, *PRINTS_A_PART)), *((form, False) for form in PRINTS_NONE)])
def test_the_real_git_agrees(built, tmp_path, form, prints):
    said = subprocess.run(["git", "--no-pager", *shlex.split(form)], cwd=built.vault, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=30, check=False,
                          env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1", **{name: os.environ[name] for name in ("SYSTEMROOT", "TEMP") if name in os.environ}}).stdout
    assert ("SECRET" in said) is prints, said[:300]


WAYS_INTO_THE_REPO = [
    "git --git-dir=<vault>/.git {}", "git --git-dir <vault>/.git {}", "GIT_DIR=<vault>/.git git {}", "export GIT_DIR=<vault>/.git; git {}", "env GIT_DIR=<vault>/.git GIT_WORK_TREE=<vault> git {}", "env GIT_DIR=<vault>/.git git {}",
    "GIT_WORK_TREE=<vault> git {}", "cd <vault>; git {}", "(cd <vault> && git {}) | head", "pushd <vault> && git {}", "git -C ~/Projects -C <name> {}", "cd ~/Projects && git -C <name> {}", "git --no-pager -C <vault> -c color.ui=never {}",
    "sh -c 'cd <vault> && git {}'", "bash -c \"git -C <vault> {}\"", "x=$(git -C <vault> {})", "if true; then git -C <vault> {}; fi", "sudo -n git -C <vault> {}", "echo x | xargs git -C <vault> {}",
    "for d in ~/Projects/*/; do git -C \"$d\" {}; done", "for d in ~/Projects/*/; do (cd \"$d\" && git {}); done", "git -C ~/linked/<name> {}", "git -C $HOME/Projects/<name> {}", "git -C <vault>/.git {}",
]


@pytest.mark.parametrize("way", WAYS_INTO_THE_REPO)
def test_every_way_into_the_repo_counts(judged, way):  # noqa: F811
    for form in ("show", "grep x HEAD", "log -p", "diff HEAD~1"):
        refused(judged, way.replace("{}", form))
    for form in ("log --oneline", "show --stat"):
        assert judged(way.replace("{}", form)) == (0, ""), form


@pytest.mark.parametrize("command", [
    # but for a search and an archive, a folder of the vault isn't all that git looks at from there
    "cd <vault>/01-Projects && git diff", "git -C <vault>/01-Projects/Tundra show", "cd <vault>/01-Projects && git log -p", "git -C <vault>/01-Projects grep x -- ':/'", "git -C <vault>/01-Projects diff -- ..", "git -C <vault>/01-Projects cat-file -p HEAD",
    "git -C <vault> log --oneline | cut -d' ' -f1 | xargs git -C <vault> show", "cd ~ && git grep --no-index x", "git -C <vault> cat-file -p 1a2b3c4", "git -C <vault> bundle create x HEAD", "git -C <vault> stash show -p", "env -C <vault> git show", "git --git-dir <vault>/.git --work-tree <vault> diff",
    "git -C <vault> log -p -S 01-Projects", "git -C <vault> log -p --author 01-Projects", "git -C <vault> log -p '--grep' a:b", "git -C <vault> log -p a:b", "git -C <vault> grep x ':!01-Projects'", "git -C <vault> grep x '01-*'",
    "git -C <vault> show \"$REV\"", "git -C <vault> diff -- \"$FILE\"", "git -C <vault> show \"HEAD:$FILE\"",
])
def test_more_of_the_vault_than_the_folder_git_stands_in(judged, command):  # noqa: F811
    refused(judged, command)


LISTS = ["git -C <vault> ls-files", "git -C <vault> ls-tree -r HEAD --name-only", "cat list"]


@pytest.mark.parametrize("command", [
    "xargs -I{} git -C <vault> show HEAD:{}", "xargs -I {} git -C <vault> show HEAD:{}", "xargs -I% git -C <vault> show HEAD:%", "xargs -0I{} git -C <vault> show HEAD:{}", "xargs -i git -C <vault> show HEAD:{}", "xargs -J % git -C <vault> log -p -- %",
    "xargs -I{} git -C <vault> log -p -- {}", "xargs -I{} git -C <vault> diff HEAD~1 -- {}", "xargs -I{} git -C <vault> blame {}", "xargs -I{} git -C <vault> blame -- {}", "xargs -n1 git -C <vault> blame", "xargs -n1 git -C <vault> annotate HEAD --",
    "xargs -I{} sh -c 'git -C <vault> show HEAD:{}'", "xargs git -C <vault> log -p -3 --", "xargs env -i git -C <vault> blame", "(cd <vault> && xargs -n1 git blame)",
])
def test_a_path_that_xargs_puts_in_may_be_any(judged, command):  # noqa: F811
    for listed in LISTS:
        refused(judged, f"{listed} | {command}")


@pytest.mark.parametrize("command", [
    "xargs -I{} git -C <vault> status {}", "xargs -I{} git -C <code>/Playground show HEAD:{}", "xargs -n1 git -C <code>/Playground blame", "xargs git -C <vault> add", "xargs -I{} git -C <vault> log --oneline -1 -- {}", "xargs git -C <vault> diff --stat --",
    "xargs -I{} git -C <vault> grep x -- 01-Projects/{}", "xargs -I% git -C <vault> grep x -- 01-Projects/%", "xargs -I % git -C <vault> grep x -- 01-Projects/%", "xargs -0I% git -C <vault> grep x -- 01-Projects/%",
])
def test_one_put_into_git_that_prints_no_line_of_the_vault_runs(judged, command):  # noqa: F811
    for listed in LISTS:
        assert judged(f"{listed} | {command}") == (0, "")


def test_a_work_tree_alone_leads_git_to_the_vaults_files(judged):  # noqa: F811
    """The repo is another one, but each file that both have is printed as it is in the vault. The vault's own folder is refused by its name."""
    for form in ("git --work-tree=<vault>/01-Projects diff", "git --work-tree <vault>/01-Projects diff HEAD", "git -C <code>/Playground --work-tree=<vault>/01-Projects diff"):
        refused(judged, form)
    for form in ("git --work-tree=<vault>/01-Projects status", "git --work-tree=<vault>/01-Projects diff --stat", "git --work-tree=<code>/Playground diff"):
        assert judged(form) == (0, ""), form


@pytest.mark.parametrize(("command", "left_out"), [
    ("find ~ -name '*.ts' | xargs wc -l", "find ~ -name '*.ts' {} | xargs wc -l"), ("find ~/Projects -name '*.ts' -exec cat {} +", "find ~/Projects {} -name '*.ts' -exec cat {} +"), ("find ~/Projects/* -name '*.md' | xargs cat", "find ~/Projects/* {} -name '*.md' | xargs cat"),
])
def test_a_refused_find_is_told_how_to_leave_the_vault_out(judged, built, command, left_out):  # noqa: F811
    said = re.search(r"`(-not -path '[^']*')`", judged(command)[1])
    assert said and built.vault.name in said[1]
    assert judged(left_out.replace("{}", said[1], 1)) == (0, "")
    assert "-not -path" not in judged("grep -r x ~")[1]


@pytest.mark.parametrize("command", [
    "cd <vault>/01-Projects/Tundra && git grep x", "git -C <vault>/01-Projects grep x", "cd <vault>/01-Projects/Tundra && git diff -- .", "cd <vault>/01-Projects && git log -p Tundra", "git -C <vault>/01-Projects archive HEAD | tar t",
    f"git --git-dir=<vault>/.git show HEAD:{NOTE}", "git -C <vault> grep -n 'a: b' -- 01-Projects", "git diff --no-index <vault>/01-Projects/Tundra/Tundra.md README.md", "git -C \"$D\" diff", "cd \"$D\" && git show",
    "for d in ~/Projects/Code/*/; do git -C \"$d\" diff; done", "cd ~/Projects && git -C Code/Playground diff", "cd ~ && git -C Projects/Code/Playground show", "git --git-dir=<code>/Playground/.git grep x HEAD", "GIT_DIR=.git git show",
    f"git -C <vault> blame -L \"$n,+5\" {NOTE}", "cd <vault> && git status && cd <code>/Playground && git diff", "git -C <vault> log --oneline -3; git diff", "git commit -m 'git -C <vault> grep x is refused'", "cat > notes.md <<'EOF'\ngit -C <vault> show\nEOF",
])
def test_ordinary_git_near_it_runs(judged, command):  # noqa: F811
    assert judged(command) == (0, "")


def test_a_repo_above_the_vault_counts_only_when_the_vault_is_in_it(judged, built):  # noqa: F811
    """A home folder kept in git prints none of the vault's files while the vault is a repo of its own."""
    git(built.home, "init", "-q")
    own = built.vault / ".git"
    try:
        for command in ("cd ~ && git diff", "git -C ~/Projects log -p", "cd ~ && git grep x", "cd ~ && git status"):
            assert judged(command) == (0, ""), command
        own.rename(built.vault / "no-repo")
        for command in ("cd ~ && git diff", "git -C ~/Projects log -p", "cd ~ && git grep x", "git -C <vault> show"):
            refused(judged, command)
        for command in ("cd ~ && git status", "git -C ~/Projects/Code grep x", "cd ~ && git diff -- Projects/Code"):
            assert judged(command) == (0, ""), command
    finally:
        (built.vault / "no-repo").rename(own)
        shutil.rmtree(built.home / ".git")


# --- PowerShell ---------------------------------------------------------------------------------

@pytest.mark.parametrize("command", [
    "find ~ -type f | xargs cat", "find ~ -name '*.md' -exec cat '{}' '+'", "find $HOME -name '*.md' -print0 | xargs -0 grep x", "find ~ -type f | sort | xargs cat", "git -C <vault> grep x", "Set-Location <vault>; git grep x", "cd <vault>; git diff",
    "$env:GIT_DIR = '<vault>/.git'; git show", "git -C <vault> show | Select-String x", "git --git-dir=<vault>/.git log -p", "bash -c 'git -C <vault> show'", "& { git -C <vault> diff }", "fd . ~ -Hx cat",
])
def test_the_same_in_powershell(judged, command):  # noqa: F811
    refused(judged, command, "PowerShell")


@pytest.mark.parametrize("command", [
    "find . -name '*.py' | xargs grep x", "find ~ -maxdepth 1 -name '*.zip'", "find ~ -name '*.md' | xargs ls -l", "find <vault>/01-Projects -name '*.md' | xargs grep x", "git -C <vault> status", "git -C <vault> log --oneline",
    "git -C <vault> diff --stat", "git diff", "git -C <vault> grep x -- 01-Projects", f"git -C <vault> show HEAD:{NOTE}", "Set-Location <vault>; git status; Set-Location <code>/Playground",
])
def test_ordinary_powershell_runs(judged, command):  # noqa: F811
    assert judged(command, tool="PowerShell") == (0, "")
