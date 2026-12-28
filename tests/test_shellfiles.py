"""Which files a shell command reads (v20 ticket 01, behaviour 1): a table of
commands, each with the files a reader of the command would name. The commands
are never run and no file exists, so this holds the reading of the text, not
what a program really opens."""

from __future__ import annotations

import ntpath
import posixpath
import sys
import time
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import pace
from erudition.shellfiles import (
    LONGEST_COMMAND, MOST_FILES, Read, Reading, is_whole, names_a_file, opened_by, place, reach, read_by, reading, system_of,
)

HERE = "/code/widget"
WINDOWS = "C:\\code"


def at(*names: str) -> list[str]:
    return [name if name.startswith("/") else f"{HERE}/{name}" for name in names]


@pytest.fixture(autouse=True)
def home(request, monkeypatch) -> str:
    """The home folder of the system that a test's session ran on: a POSIX
    one, unless the test asks for `windows_home`."""
    is_windows = "windows_home" in request.fixturenames
    folder = PureWindowsPath("C:/Users/me") if is_windows else PurePosixPath("/home/me")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: folder))
    return str(folder)


@pytest.fixture
def windows_home() -> None:
    """Asked for by a test whose session ran on Windows."""


NOWHERE = [
    "", " x.md", "x.md ", "\tx.md", "x.md\n", "a\nb.md", "a\x00b.md", "/code/widget/a\x00b.md", "/code/widget/x.md ", " /code/widget/x.md",
    "~me/x.md", "~x.md", "~+/x.md", "~/ x.md", "$HOME/x.md", "%USERPROFILE%/x.md",
    "\\Users\\x.md", "\\x.md", "\\\\server\\share\\x.md", "//server/share/x.md", "//x.md", "\\\\?\\C:\\code\\x.md", "//?/C:/code/x.md", "\\\\.\\C:\\x.md",
    "C:x.md", "C:", "Temp:\\x.md", "HKCU:\\x.md", "file:///code/x.md", "x.md:stream", "docs/x.md::$DATA", "FileSystem::C:\\code\\x.md",
    "Microsoft.PowerShell.Core\\FileSystem::C:\\code\\x.md", "Microsoft.PowerShell.Core\\FileSystem::/code/x.md",
]
"""Forms that say on no system where a file is: a leading or trailing space,
a control character, another's home, a variable, the root of a drive nobody named,
another machine, a device, a drive without its folder, a provider, a stream."""


@pytest.mark.parametrize("system, folder", [(posixpath, HERE), (ntpath, WINDOWS)])
@pytest.mark.parametrize("name", NOWHERE)
def test_a_name_of_a_form_nobody_knows_has_no_place(system, folder, name):
    assert (place(name, folder, system), reach(name, folder, system)) == (None, None)


@pytest.mark.parametrize("name, found", [
    ("x.md", "/code/widget/x.md"), ("./docs//x.md", "/code/widget/docs/x.md"), ("../x.md", "/code/x.md"), ("a b/x y.md", "/code/widget/a b/x y.md"),
    ("LINKTO~1.MD", "/code/widget/LINKTO~1.MD"), ("📥 Inbox/x.md", "/code/widget/📥 Inbox/x.md"), ("a$b.md", "/code/widget/a$b.md"),
    ("/etc/x.md", "/etc/x.md"), ("/etc//./y/../x.md", "/etc/x.md"), ("/", "/"), ("/c/code/x.md", "/c/code/x.md"),
    ("~", "/home/me"), ("~/", "/home/me"), ("~/x.md", "/home/me/x.md"), ("~//etc/x.md", "/home/me/etc/x.md"), ("~/../you/x.md", "/home/you/x.md"),
    ("C:/code/x.md", None), ("C:\\code\\x.md", None), ("a\\b.md", None), ("..\\x.md", None), ("~\\x.md", None),
])
def test_where_a_name_lies_on_a_posix_system(name, found):
    assert place(name, HERE, posixpath) == found


@pytest.mark.parametrize("name, found", [
    ("x.md", "C:\\code\\x.md"), (".\\docs\\x.md", "C:\\code\\docs\\x.md"), ("docs/x.md", "C:\\code\\docs\\x.md"), ("..\\x.md", "C:\\x.md"),
    ("LINKTO~1.MD", "C:\\code\\LINKTO~1.MD"), ("C:\\a\\x.md", "C:\\a\\x.md"), ("d:/a/x.md", "d:\\a\\x.md"), ("C:/", "C:\\"),
    ("/c/a/x.md", "C:\\a\\x.md"), ("/c", "C:\\"), ("/d/", "D:\\"), ("~", "C:\\Users\\me"), ("~/x.md", "C:\\Users\\me\\x.md"), ("~\\x.md", "C:\\Users\\me\\x.md"),
    ("~//etc/x.md", "C:\\Users\\me\\etc\\x.md"),
    ("/", None), ("/Users/me/x.md", None), ("/tmp/x.md", None), ("/cc/x.md", None), ("/c//server/x.md", "C:\\server\\x.md"),
    ("x.md.", None), ("docs.\\x.md", None), ("docs \\x.md", None), ("...\\x.md", None),
    ("C:\\a\\x.md:s", None), ("C:\\a\\x.md::$DATA", None), ("C:\\a.\\x.md", None), ("C:\\a\\x.md ", None),
])
def test_where_a_name_lies_on_windows(windows_home, name, found):
    assert place(name, WINDOWS, ntpath) == found


@pytest.mark.parametrize("system, folder, name, found", [
    (posixpath, None, "x.md", None), (posixpath, "", "x.md", None), (posixpath, "docs", "x.md", None), (posixpath, "//server/share", "x.md", None),
    (posixpath, WINDOWS, "x.md", None), (posixpath, None, "/a/x.md", "/a/x.md"), (posixpath, "/", "c/Users/x.md", "/c/Users/x.md"), (posixpath, "/", "../x.md", "/x.md"),
    (ntpath, None, "x.md", None), (ntpath, "\\\\server\\share", "x.md", None), (ntpath, "/", "c/Users/x.md", None), (ntpath, HERE, "x.md", None),
    (ntpath, "C:", "x.md", None), (ntpath, None, "C:/a/x.md", "C:\\a\\x.md"), (ntpath, "C:\\", "Users/x.md", "C:\\Users\\x.md"), (ntpath, "C:\\", "..\\x.md", "C:\\x.md"),
])
def test_a_relative_name_counts_from_a_folder_that_has_a_place_itself(system, folder, name, found):
    assert place(name, folder, system) == found


def test_the_way_to_a_file_keeps_its_steps_back():
    """A link on the way can turn them, and only the disk knows of links."""
    assert reach("link/../x.md", HERE, posixpath) == f"{HERE}/link/../x.md"
    assert reach("link\\..\\x.md", WINDOWS, ntpath) == "C:\\code\\link\\..\\x.md"
    assert reach("/a//b/../x.md", HERE, posixpath) == "/a//b/../x.md"


@settings(max_examples=300, deadline=None)
@example("/", "c/x.md")
@example("//", "x.md")
@example("", "/ /")
@example("/", "c /")
@given(st.text("/\\:~. cx$?\x00", max_size=9), st.text("/\\:~. cx$?\x00", max_size=9))
def test_no_place_names_another_machine_or_needs_the_folder_of_the_moment(folder, name):
    for system in (posixpath, ntpath):
        for found in (place(name, folder, system), reach(name, folder, system)):
            assert found is None or is_whole(found, system) and found[:2] not in ("//", "\\\\") and system.isabs(found)


@pytest.mark.parametrize("cwd, system", [
    ("/code/widget", posixpath), ("//server/share", posixpath), ("C:\\code", ntpath), ("c:/code", ntpath), ("\\\\server\\share", ntpath)])
def test_a_sessions_folder_tells_the_system_it_ran_on(cwd, system):
    assert system_of(cwd) is system


@pytest.mark.parametrize("command, files", [
    ("cat a.md b.md", at("a.md", "b.md")),
    ("cat b.md a.md b.md ./a.md", at("b.md", "a.md")),
    ("bat -p a.md; less a.txt; more b.txt; nl c.txt", at("a.md", "a.txt", "b.txt", "c.txt")),
    ("cat /etc/app.conf ../other/x.md", ["/etc/app.conf", "/code/other/x.md"]),
    ("python3 a.py; cp a.md b.md; echo a.md; find . -name a.md", []),
    ("cat 'my notes.md' \"b.md\"", at("my notes.md", "b.md")),
])
def test_the_file_arguments_of_a_reading_program(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command, files", [
    ("NO_COLOR=1 env -u X timeout 5 /bin/cat a.md", at("a.md")),
    ("sudo -u me nice -n 5 head a.md", at("a.md")),
    ("if true; then cat a.md; fi", at("a.md")),
    ("make build && cat a.md || tail b.log", at("a.md", "b.log")),
])
def test_a_program_is_found_past_what_starts_it(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command, files", [
    ("head -n 20 CLAUDE.md", at("CLAUDE.md")),
    ("head -20 CLAUDE.md && tail -n+3 a.md && tail -c 5.kb b.md", at("CLAUDE.md", "a.md", "b.md")),
    ("tail -n x.md a.md", at("a.md")),
    ("nl -ba -s x.md a.md", at("a.md")),
    ("less -p x.md a.md", at("a.md")),
    ("bat --language x.md --style=y.md a.md", at("a.md")),
    ("bat -pl x.md a.md", at("a.md")),
    ("cat -- -a.md", at("-a.md")),
    ("cat -n.md a.md", at("a.md")),
])
def test_an_option_and_its_value_are_no_files(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command, files", [
    ("grep -n x README.md", at("README.md")),
    ("grep notes.md README.md", at("README.md")),
    ("grep -A 3 -m1 --include x.md notes.md README.md", at("README.md")),
    ("egrep a.b c.md; fgrep a.b d.md", at("c.md", "d.md")),
    ("grep -e a.b README.md", at("README.md")),
    ("grep -rne a.b README.md", at("README.md")),
    ("grep --regexp=a.b README.md", at("README.md")),
    ("grep -f words.txt README.md", at("README.md")),
    ("rg -e x WHY.md", at("WHY.md")),
    ("rg -g a.md -t py x.y WHY.md", at("WHY.md")),
    ("sed -n '1,40p' erudition/access.py", at("erudition/access.py")),
    ("sed -ne 1,4p -e 9p a.md", at("a.md")),
    ("sed -f x.sed a.md", at("a.md")),
    ("awk -F, '{print $1}' a.csv", at("a.csv")),
    ("awk -v n=x.md -f x.awk a.csv", at("a.csv")),
    ("jq .name.first a.json", at("a.json")),
    ("jq -e .name.first a.json", at("a.json")),
    ("jq --arg who x.md --indent 2 .name.first a.json", at("a.json")),
    ("jq -f x.jq a.json", at("a.json")),
])
def test_the_pattern_is_no_file(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command", [
    "sed -i s/a/b/ x.md", "sed -i '' s/a/b/ x.md", "sed -i.bak s/a/b/ x.md", "sed -Ei s/a/b/ x.md",
    "sed --in-place=.bak s/a/b/ x.md", "sed -e s/a/b/ --in-place x.md",
])
def test_an_edit_in_place_reads_nothing(command):
    assert read_by(command, HERE) == []


@pytest.mark.parametrize("command, files", [
    ("cat a.md > b.md", at("a.md")),
    ("cat a.md >> b.md 2> c.log", at("a.md")),
    ("cat > new.md <<'EOF'\ncat a.md\nEOF", []),
    ("cat <<EOF > new.md\nhello\nEOF\ncat a.md", at("a.md")),
    ("cat a.md 2>/dev/null | head -5", at("a.md")),
    ("jq .x < a.json", at("a.json")),
    ("cat a.md > a.md b.md", at("a.md", "b.md")),
])
def test_what_a_redirect_writes_to_is_not_read(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command, files", [
    ("cat $S/x.md \"${S}.md\" $(ls).md `ls`.md a.md", at("a.md")),
    ("cat specs/*.md b?.md c[12].md {a,b}.md a.md", at("a.md")),
    ('grep -rn "x" erudition/', []),
    ("grep -rn x erudition specs/v19 v0.19 . .. .github a.d/ a.md", at("a.md")),
    ("cat Makefile docker/Dockerfile LICENSE .gitignore README", at("Makefile", "docker/Dockerfile", "LICENSE", ".gitignore")),
])
def test_a_word_that_spells_no_file_out_is_left_out(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command, files", [
    ("git show HEAD~2:specs/v19/plan.md", at("specs/v19/plan.md")),
    ("git -C ../other show main:README.md", ["/code/other/README.md"]),
    ("git -c core.pager=cat -C /code -C other --no-pager show --stat main:a.md", ["/code/other/a.md"]),
    ("cd specs && git show HEAD:specs/board.md", at("specs/board.md")),
    ("cd specs && git show HEAD:./board.md", at("specs/board.md")),
    ("cd /code/other && git -C sub show HEAD:./a.md", ["/code/other/sub/a.md"]),
    ("cd /code/other && git show HEAD:README.md", ["/code/other/README.md"]),
    ("cd ../other/specs/.. && git show HEAD:README.md", ["/code/other/README.md"]),
    ('git -C "$X" show main:README.md', []),
    ('cd "$X" && git show HEAD:README.md', []),
    ("cd - && git show HEAD:README.md; cd /code/other; git show HEAD:README.md", ["/code/other/README.md"]),
    ("git show HEAD; git show HEAD:specs; git show $R:a.md; git show HEAD -- x:a.md", []),
    ("git diff main:a.md b.md; git log a.md; git add a.md", []),
    ("git show a:x.md b:y.md | head", at("x.md", "y.md")),
])
def test_git_show_reads_the_file_at_its_place_in_the_repo(command, files):
    assert read_by(command, HERE) == files


@pytest.mark.parametrize("command, files", [
    ("cd specs && cat board.md", at("specs/board.md")),
    ("cd specs\ncd ..; cd /tmp/x; cat board.md", ["/tmp/x/board.md"]),
    ('cd "$X" && cat board.md /abs/y.md', ["/abs/y.md"]),
    ("cd - ; cat board.md; cd /abs; cat z.md", ["/abs/z.md"]),
    ("cd $X && cd sub && cat board.md", []),
    ("X=$(cd /tmp && pwd); cat a.md", at("a.md")),
    ("X=`cd /tmp; cat b.md`; cat a.md", ["/tmp/b.md", f"{HERE}/a.md"]),
    ("cd sub && echo $(cat b.md) && cat a.md", at("sub/b.md", "sub/a.md")),
    ("cd sub | cat; cat a.md", at("a.md")),
])
def test_cd_moves_the_folder_of_what_follows_it(command, files):
    assert read_by(command, HERE) == files


def named(reads: list[Read]) -> list[str]:
    """Each file by its path, or in `<>` by the name the command gave when that has no place; "?" before one that was only searched."""
    return [("?" if one.searched else "") + (one.path or f"<{one.given}>") for one in reads]


def told(command: str, result: str = "", here: str = HERE, powershell: bool = False) -> list[str]:
    """What the Story tells."""
    return named(reading(command, here, powershell).told(result))


def where(*names: str) -> list[str]:
    """`at`, with "?" kept in front."""
    return ["?" * name.startswith("?") + at(name.removeprefix("?"))[0] for name in names]


@pytest.mark.parametrize("command, files", [
    # Each way to move, and back.
    ("pushd docs && cat a.md && popd && cat b.md", ["docs/a.md", "b.md"]),
    ("pushd docs >/dev/null; pushd ../specs >/dev/null; cat a.md; popd; cat b.md; popd; cat c.md", ["specs/a.md", "docs/b.md", "c.md"]),
    ("builtin cd docs && cat a.md", ["docs/a.md"]),
    ("command cd docs && cat a.md", ["docs/a.md"]),
    ("CDPATH= cd docs && cat a.md", ["docs/a.md"]),
    ("X=1; \\cd -L -- docs; cat a.md", ["docs/a.md"]),
    ("time cd docs; cat a.md", ["docs/a.md"]),
    ("cd docs; cat a.md; cd - >/dev/null; cat b.md", ["docs/a.md", "b.md"]),
    ("env -C docs cat a.md; cat b.md", ["docs/a.md", "b.md"]),
    ("env -u X --chdir=docs head a.md", ["docs/a.md"]),
    ("git -C ../other show HEAD:a.md; cat b.md; make -C docs; cat c.md", ["/code/other/a.md", "b.md", "c.md"]),
    # A move ends with its brackets, its `$(…)` and its part of a pipe.
    ("(cd docs && cat a.md); cat b.md", ["docs/a.md", "b.md"]),
    ("cd docs && (cd ../specs && ls); cat a.md", ["docs/a.md"]),
    ("(pushd docs; (cd x; cat a.md); cat b.md) | head; cat c.md", ["docs/x/a.md", "docs/b.md", "c.md"]),
    ("echo $(cd docs; cat a.md) $(cat b.md); cat c.md", ["docs/a.md", "b.md", "c.md"]),
    ("cat <<EOF\n$( (cd docs; ls); cat a.md)\nEOF\ncat b.md", ["a.md", "b.md"]),
    ("cd docs | cat a.md; cat b.md", ["a.md", "b.md"]),
    ("{ cd docs; ls; } | head; cat a.md", ["a.md"]),
    ("{ cd docs; ls; }; cat a.md", ["docs/a.md"]),
    ("cd docs && { cd ../specs; cat a.md; }; cat b.md", ["specs/a.md", "specs/b.md"]),
])
def test_a_move_counts_as_far_as_it_reaches(command, files):
    assert told(command) == where(*files)


@pytest.mark.parametrize("command", [
    "cd -P docs/..; {}", "cd a b; {}", "cd +1; {}", "cd *; {}", "cd {{a,b}}; {}", "pushd; {}", "pushd +1; {}", "pushd -n docs; {}",
    "popd; {}", "popd +1; {}", "pushd docs; popd; popd; {}", "cd -; {}",
    "CDPATH=../x; cd docs; {}", "export CDPATH=../x && cd docs && {}", "HOME=../x; cd; {}", "set -P; cd docs/..; {}",
    "z docs; {}", "chdir2 docs; {}", "../other; {}", "..; {}", "$GO docs; {}", "eval 'cd docs'; {}", "source ./go.sh; {}", ". go.sh && {}",
    "alias cat=ls; {}", "shopt -s cdable_vars; cd docs; {}", "f() {{ cd docs; }}; f; {}", "function f {{ cd docs; }}; f; {}", "trap 'cd docs' DEBUG; {}",
    "sudo -i {}", "env -S 'cat a.md'", "sudo -D docs {}", "env -iC docs {}",
    # It may have happened or not.
    "ls | cd docs; {}", "ls | {{ cd docs; ls; }}; {}", "ls | while read d; do cd $d; done; {}", "[ -d docs ] && cd docs; {}", "cd docs || cd specs; {}",
    "[ -d docs ] && {{ cd docs; ls; }}; {}", "if [ -d docs ]; then cd docs; fi; {}", "case $X in a) cd docs;; esac; {}", "for d in a b; do cd $d; done; {}",
    "cd docs 2>/dev/null; {}", "cd docs >/dev/null 2>&1 || true; {}",
])
def test_after_a_move_that_isnt_clear_nothing_is_told_by_a_name_alone(command):
    command = command.format("cat a.md /abs/b.md")
    assert told(command) in ([], ["/abs/b.md"])


@pytest.mark.parametrize("command, reached", [
    ("cat docs/a.md; git show HEAD:docs/a.md", None),
    ("cd docs && cat a.md", None),
    ("cat ../docs/a.md", f"{HERE}/../docs/a.md"),
    ("cat link/../a.md", f"{HERE}/link/../a.md"),
    ("cd link && cat ../a.md", f"{HERE}/link/../a.md"),
    ("cd link && cd .. && cat a.md", None),
    ("cd link && git show HEAD:a.md", f"{HERE}/link/../a.md"),
    ("git -C link/.. show HEAD:a.md", f"{HERE}/link/../a.md"),
    ("env -C link/.. cat a.md", f"{HERE}/link/../a.md"),
])
def test_a_way_that_a_link_can_turn_is_told_with_the_file(command, reached):
    """`cd link; cd ..` is where it was, but `link/../a.md` lies beside what
    the link leads to. Which it is, only the disk says."""
    assert {one.reached or None for one in reading(command, HERE).told()} == {reached}


GONE = "cat: gone.md: No such file or directory"


def test_each_result_is_asked_for_itself():
    read = reading("cat gone.md; cat a.md; ls", HERE)
    assert [[one.path for one in read.told(result)] for result in ("text", GONE, GONE.replace("gone", "a"), "text")] == [
        at("gone.md", "a.md"), at("a.md"), at("gone.md"), at("gone.md", "a.md")]
    moved, path = reading("cd gone.md; cat a.md", HERE), at("gone.md/a.md")
    assert [list(moved.placed(result)) for result in ("text", GONE, "text")] == [path, [], path]


@pytest.mark.parametrize("command, powershell", [("exit; cat a.md", False), ("alias cat=less; cat a.md", False), ("exit; gc a.md", True), ("sal gc more; gc a.md", True)])
def test_what_surely_was_not_read_surely_lies_nowhere(command, powershell):
    """The Story asks the one and "How it got here" the other: neither names a file that the other leaves out for the way there."""
    assert (told(command, "text", powershell=powershell), reading(command, HERE, powershell).placed("text")) == ([], {})


@pytest.mark.parametrize("path", ["/code/widget/a.md", "~/a.md", "C:/code/a.md", "/c/code/a.md"])
@pytest.mark.parametrize("here", [HERE, WINDOWS])
def test_git_counts_a_path_from_no_root_and_no_home(here, path):
    command = f"git show 'HEAD:{path}'"
    assert (read_by(command, here), told(command, "text", here)) == ([], [])


@pytest.mark.parametrize("command, result, files", [
    # The result says that a name isn't there, whatever the exit code.
    ("cat gone.md | head -50", GONE, []),
    ("cat gone.md; ls", f"{GONE}\na.md", []),
    ("ls; cat gone.md a.md; echo done", f"a.md\n{GONE}\ntext\ndone", ["a.md"]),
    ("sed -n 1,40p gone.md 2>&1 | head -5", "sed: gone.md: No such file or directory", []),
    ("cat x/gone.md 'my gone.md' gone.md-old.md agone.md", GONE, ["x/gone.md", "my gone.md", "gone.md-old.md", "agone.md"]),
    ("cat ~/gone.md; ls", "cat: {home}/gone.md: No such file or directory", []),
    ("grep -n x gone.md a.md | head", "grep: gone.md: No such file or directory\na.md:1:x", ["?a.md"]),
    ("cat docs.md | head", "cat: docs.md: Is a directory", []),
    ("cat gone.md | head", "zsh: permission denied: gone.md", []),
    ("git show HEAD:gone.md 2>&1 | head", "fatal: path 'gone.md' does not exist in 'HEAD'", []),
    ("git show HEAD:docs/gone.md | head; git show HEAD:a.md", "fatal: path 'docs/gone.md' exists on disk, but not in 'HEAD'\ntext", ["a.md"]),
    ("git show gone:a.md | head", "fatal: invalid object name 'gone'.", []),
    ("git show HEAD:a.md | head", "fatal: not a git repository (or any of the parent directories): .git", []),
    ("cat a.md", "Read gone.md first.\nThere is No such file as b.md", ["a.md"]),
    # Claude Code cut the result, so an error may be in the part left out.
    ("cat gone.md; cat a.md", "<persisted-output>\nOutput too large (58.6KB). Full output saved to: /x\n\nPreview (first 2KB):\ntext", ["a.md"]),
    ("cat gone.md; ls", "a.md\n\n... [1200 characters truncated] ...\n\nb.md", []),
    # What stood on a name that wasn't there wasn't run, or ran elsewhere.
    ("cat gone.md && cat a.md; cat b.md", f"{GONE}\ntext", ["b.md"]),
    ("cd gone && cat a.md; cat /abs/b.md", "cd: no such file or directory: gone", ["/abs/b.md"]),
    ("cd gone; cat a.md", "bash: cd: gone: No such file or directory\ntext", []),
    # Without a word from it, only the end of the command tells.
    ("cat gone.md 2>/dev/null | head -50", "", []),
    ("cat gone.md 2>/dev/null; ls", "a.md", []),
    ("cat gone.md 2>/dev/null || echo none", "none", []),
    ("cat gone.md &>/dev/null; ls", "a.md", []),
    ("{ cat gone.md; ls; } 2>/dev/null", "a.md", []),
    ("(cat gone.md; ls) 2>&1 | grep x", "", []),
    ("exec 2>/dev/null; cat gone.md; ls", "a.md", []),
    ("cat gone.md 2>&1 | grep x", "", []),
    ("cat gone.md |& tail -3", "", []),
    ("cat a.md gone.md 2>&1 | head -3", "text", ["a.md"]),
    ("echo; cat 2>&- gone.md; ls", "a.md", []),
    ("! cat gone.md 2>/dev/null", "", []),
    ("cat a.md 2>/dev/null", "text", ["a.md"]),
    ("cd docs && head -40 a.md 2>/dev/null", "text", ["docs/a.md"]),
    ("(cd docs && cat a.md) 2>/dev/null", "text", ["docs/a.md"]),
    ("cat a.md 2>/dev/null &", "", []),
    # What may not have run: after `||`, a test, or anything that fails in silence.
    ("cat a.md || cat b.md", "text", ["a.md"]),
    ("cat a.md || true", "text", ["a.md"]),
    ("true || cat a.md", "", []),
    ("cat a.md 2>/dev/null || cat gone.md", "text", []),
    ("[ -f gone.md ] && cat gone.md; ls", "a.md", []),
    ("test -e gone.md && cat gone.md || echo none", "none", []),
    ("[ -f gone.md ] || exit 0; cat gone.md", "", []),
    ("[ -f a.md ] && cat a.md", "text", ["a.md"]),
    ("[ -f a.md ] && cat a.md | head -3", "text", ["a.md"]),
    ("[ -f gone.md ] && cat gone.md &", "", []),
    ("[ -f gone.md ] && { cat gone.md; }; ls", "a.md", []),
    ("[ -f gone.md ] || { echo none; exit; }; cat gone.md", "none", []),
    ("grep -q x a.md && cat b.md; ls", "a.md", ["?a.md"]),
    ("if [ -f gone.md ]; then cat gone.md; else echo none; fi", "none", []),
    ("if cat a.md; then cat b.md; elif cat c.md; then ls; else cat d.md; fi", "text", ["a.md"]),
    ("while read f; do cat gone.md; done < b.txt", "", []),
    ("for f in $(ls); do cat gone.md; done", "", []),
    ("for f in 1 2; do cat a.md; continue; cat b.md; done; cat c.md", "text", ["a.md", "c.md"]),
    ("for f in 1 2; do [ -f $f ] || break; cat gone.md; done", "", []),
    ("case $X in a) cat gone.md;; esac", "", []),
    ("false && cat a.md; ls", "a.md", []),
    ("exit 0; cat a.md", "", []),
    ("(exit 0; cat a.md); cat b.md", "text", ["b.md"]),
    ("cat a.md; exec cat b.md; cat c.md", "text", ["a.md", "b.md"]),
    ("f() { cat gone.md; }; ls", "a.md", []),
    ("trap 'cat gone.md' EXIT; ls", "a.md", []),
    ("command -v cat a.md", "/bin/cat", []),
    ("./cat a.md; sed --in-pl s/a/b/ b.md", "", []),
    # What surely ran all the same.
    ("cd docs || exit 1\ncat a.md", "text", ["docs/a.md"]),
    ("echo '== a'; cat a.md; echo '== b' && cat b.md; ls", "text", ["a.md", "b.md"]),
    ("cat a.md && sed -n 1,5p b.md && head -3 c.md; ls", "text", ["a.md", "b.md", "c.md"]),
    ("X=1; set -euo pipefail; cat a.md", "text", ["a.md"]),
    ("source .venv/bin/activate && cat a.md", "text", ["a.md"]),
    ("if true; then ls; fi; cat a.md", "text", ["a.md"]),
    ("git commit -m \"$(cat <<'EOF'\nsee a.md (new)\nEOF\n)\" && cat b.md", "text", ["b.md"]),
])
def test_only_what_was_surely_read_is_told(command, result, files):
    """`result` is what came back of a command that ended well. A wrong row
    is worse than a missing one."""
    assert told(command, result.replace("{home}", "/home/me")) == where(*files)


@pytest.mark.parametrize("command, result, files", [
    ("gc gone.md; ls", "Get-Content: Cannot find path 'C:\\code\\gone.md' because it does not exist.", []),
    ("gc .\\docs\\gone.md, a.md", "Get-Content : Cannot find path 'C:\\code\\do\ncs\\gone.md' because it does not exist.\ntext", ["a.md"]),
    ("gc a.md 2>$null; ls", "", []),
    ("gc a.md -ErrorAction SilentlyContinue", "", []),
    ("$ErrorActionPreference = 'SilentlyContinue'; gc a.md", "", []),
    ("if (Test-Path a.md) {\n  gc a.md\n}\ngc b.md", "text", ["b.md"]),
    ("ls | % {\n  gc a.md\n}", "text", []),
    ("gc a.md || gc b.md", "text", ["a.md"]),
    ("cd docs && gc a.md; gc b.md", "text", ["docs\\a.md", "docs\\b.md"]),
    ("Test-Path a.md && gc a.md; ls", "text", []),
    ("pushd docs; gc a.md; popd; gc b.md; Push-Location specs; gc c.md; Pop-Location; gc d.md", "text", ["docs\\a.md", "b.md", "specs\\c.md", "d.md"]),
    ("exit; gc a.md", "", []),
    ("(cd docs); gc a.md", "", []),
    ("$x = cd docs; gc a.md", "", []),
    ("iex 'cd docs'; gc a.md", "", []),
    (". .\\go.ps1; gc a.md", "", []),
    ("jump docs; gc a.md", "", []),
    ("cd HKCU:\\x; gc a.md", "", ["<a.md>"]),
    # From the root of a drive nobody named, or through a provider: which file it is, only the shell knew.
    ("gc \\Users\\x.md; gc /Users/y.md", "text", ["<\\Users\\x.md>", "</Users/y.md>"]),
    ("gc \\Users\\gone.md, a.md", "Get-Content: Cannot find path 'C:\\Users\\gone.md' because it does not exist.\ntext", ["a.md"]),
    ("cd \\Users; gc x.md", "text", ["<x.md>"]),
    ("Set-Location /; gc Users/x.md; gc C:\\code\\a.md", "text", ["<Users/x.md>", "a.md"]),
    ("Push-Location \\gone; gc x.md; Pop-Location; gc a.md", "Push-Location: Cannot find path 'C:\\gone' because it does not exist.", []),
    ("Push-Location \\Users; gc x.md; Pop-Location; gc a.md", "text", ["<x.md>", "a.md"]),
    ("gc Microsoft.PowerShell.Core\\FileSystem::C:\\code\\x.md", "text", ["<Microsoft.PowerShell.Core\\FileSystem::C:\\code\\x.md>"]),
    ("gc FileSystem::C:\\code\\gone.md; ls", "Get-Content: Cannot find path 'C:\\code\\gone.md' because it does not exist.", []),
    ("popd; gc a.md", "", []),
    ("Get-ChildItem docs; $x = 1; gc a.md | Select-String y | Out-Host; gc b.md", "text", ["a.md", "b.md"]),
    # What stands in braces or brackets may not have run, and what a variable was given wasn't shown.
    ("gc a.md; '== b'; gc b.md, `\n  c.md; $x[1..3]; gc d.md", "text", ["a.md", "b.md", "c.md", "d.md"]),
    ("if ($x) { gc a.md } else { gc b.md }; gc c.md", "text", ["c.md"]),
    ("if (-not $x) { exit 1 }; gc a.md", "text", []),
    ("if ($x) { cd docs }; gc a.md", "text", []),
    ("$x = gc a.md; $y = (gc b.md).Count; gc c.md", "text", ["c.md"]),
    ("Test-Path a.md && gc \"$(ls; ls)\" a.md; gc b.md", "text", ["b.md"]),
    ("git commit -m @'\nit's text; gc a.md\n'@; gc b.md", "text", ["b.md"]),
])
def test_a_powershell_command_tells_what_it_surely_read(command, result, files):
    assert told(command, result, WINDOWS, powershell=True) == [name if name[0] == "<" else f"C:\\code\\{name}" for name in files]


@pytest.mark.parametrize("command, result, files", [
    ("cat ~/a.md; cat b.md", "text", ["C:\\Users\\me\\a.md", "C:\\code\\b.md"]),
    ("cat ~/gone.md; ls", "cat: /c/Users/me/gone.md: No such file or directory", []),
    ("cat ~/gone.md; ls", "cat: C:/Users/me/gone.md: No such file or directory", []),
    ("cat ~/gone.md; ls", "cat: 'C:\\Users\\me\\gone.md': No such file or directory", []),
    ("cat ~/a.md; ls", "cat: /c/Users/me/gone.md: No such file or directory", ["C:\\Users\\me\\a.md"]),
    ("cd ~/gone; cat a.md; ls", "bash: line 1: cd: /c/Users/me/gone: No such file or directory\ntext", []),
    ("cd ~/gone && cat /c/code/b.md; cat C:/code/a.md", "bash: cd: /c/Users/me/gone: No such file or directory", ["C:\\code\\a.md"]),
    ("rg x /d/gone.md; ls", "rg: D:/gone.md: The system cannot find the file specified. (os error 2)", []),
    ("cat '\\Users\\x.md'; cat //server/share/y.md; ls", "text", ["<\\Users\\x.md>", "<//server/share/y.md>"]),
    ("cat '\\Users\\gone.md'; ls", "cat: '\\Users\\gone.md': No such file or directory", []),
    ("cd / && cat c/Users/x.md; cat /c/code/a.md", "text", ["<c/Users/x.md>", "C:\\code\\a.md"]),
    ("cd '\\Users' && cat x.md; cd docs; cat y.md", "text", ["<x.md>", "<y.md>"]),
    ("cd '\\gone'; cat x.md", "bash: cd: \\gone: No such file or directory", []),
])
def test_a_bash_command_on_windows_tells_what_it_surely_read(windows_home, command, result, files):
    """Git Bash calls `C:\\Users` `/c/Users`, and hands it as `C:/Users` to a
    program that isn't its own: an error can say either."""
    assert told(command, result, WINDOWS) == files


def test_a_tilde_and_a_bare_cd_are_the_home_folder():
    assert read_by("cat ~/b.md; cat ~other/c.md; cd; cat a.md", HERE) == ["/home/me/b.md", "/home/me/a.md"]


@pytest.mark.parametrize("command", ["cat 'a.md", "cat a.md $(echo", "cat a.md <<EOF\nno end", "", "   "])
def test_a_command_that_cannot_be_read_reads_nothing(command):
    assert read_by(command, HERE) == []


def test_without_a_folder_only_a_whole_path_is_told():
    whole = r"C:\abs\b.md" if sys.platform == "win32" else "/abs/b.md"
    assert read_by(f"cat a.md '{whole}'", "") == [whole]
    assert read_by("git show HEAD:a.md; cd /abs && cd specs; git show HEAD:specs/b.md", "") == []


def test_at_most_so_many_files_are_told():
    names = [f"f{n}.md" for n in range(MOST_FILES + 5)]
    assert read_by("cat " + " ".join(names), HERE) == at(*names[:MOST_FILES])


@pytest.mark.parametrize("command, files", [
    ("cat /c/code/x.md", ["C:\\code\\x.md"]),
    ("cat 'D:\\notes\\x.md' C:/code/y.md specs/z.md", ["D:\\notes\\x.md", "C:\\code\\y.md", "C:\\code\\specs\\z.md"]),
    ("cd /d/other && cat x.md; cat /tmp/y.md", ["D:\\other\\x.md"]),
    ("cd $X && cat /c/code/x.md C:x.md", ["C:\\code\\x.md"]),
])
def test_a_bash_command_in_a_windows_folder(command, files):
    assert read_by(command, "C:\\code") == files


@pytest.mark.parametrize("command, here, files", [
    ("cat ' x.md' //x/y.md ~me/z.md 'C:\\a\\b.md' a.md", HERE, ["< x.md>", "<//x/y.md>", "<~me/z.md>", "<C:\\a\\b.md>", f"{HERE}/a.md"]),
    ("cd / && cat code/x.md", HERE, ["/code/x.md"]),
    ("cd / && cat c/Users/x.md", WINDOWS, ["<c/Users/x.md>"]),
    ("cd '\\Users'; cat x.md; cat '\\Users\\y.md' /tmp/z.md", WINDOWS, ["<x.md>", "<\\Users\\y.md>", "</tmp/z.md>"]),
    ("cd ~me; cat x.md", HERE, ["<x.md>"]), ("cat x.md", "//server/share", ["<x.md>"]), ("cat x.md", "\\\\server\\share", ["<x.md>"]),
    ("cd $X && cat x.md; cd -; cat y.md", HERE, []), ("cat x.md", "", []),
])
def test_a_file_without_a_place_keeps_the_name_the_command_gave(command, here, files):
    """But for one named from a folder that the command doesn't spell out."""
    assert named(opened_by(command, here)) == files
    assert read_by(command, here) == [name for name in files if name[0] != "<"]


@pytest.mark.parametrize("command, top", [
    ("git show HEAD:a.md", (HERE, HERE)), ("cd docs && git show HEAD:a.md", (f"{HERE}/docs", HERE)),
    ("git -C docs show HEAD:a.md", (f"{HERE}/docs", f"{HERE}/docs")), ("cd ../other; git show HEAD:docs/a.md", ("/code/other", "/code/other")),
    ("git show HEAD:./a.md", None), ("cd docs && git show HEAD:../a.md", None), ("git show HEAD:a.md; cat a.md", None), ("cat a.md", None),
])
def test_a_path_from_the_repos_top_says_what_it_takes_for_the_top(command, top):
    """And the folder git ran in: that the one is the other's top, only the disk says."""
    assert [one.top for one in reading(command, HERE).told()] == [top]
    if ";" not in command:
        assert [one.top for one in opened_by(command, HERE)] == [top]


def test_a_drives_folder_means_nothing_elsewhere():
    assert read_by("cat /c/code/x.md", HERE) == ["/c/code/x.md"]


@pytest.mark.parametrize("command, files", [
    ("Get-Content .\\specs\\board.md | Select-Object -First 5", ["C:\\code\\specs\\board.md"]),
    ('gc -Path "C:\\code\\my repo\\README.md"', ["C:\\code\\my repo\\README.md"]),
    ("GC a.md, 'b c.md' -Tail 5; type d.md\ncat e.md", [f"C:\\code\\{n}" for n in ("a.md", "b c.md", "d.md", "e.md")]),
    ("Get-Content -TotalCount 5 -Encoding x.md -LiteralPath:a.md -Raw", ["C:\\code\\a.md"]),
    ("Select-String notes.md a.md; sls -Pattern x.y b.md", ["C:\\code\\a.md", "C:\\code\\b.md"]),
    ("Select-String -Path a.md,b.md notes.md", ["C:\\code\\a.md", "C:\\code\\b.md"]),
    ("Get-Content $x\\a.md, *.md, \"$y.md\", specs, {a}.md, a`$b.md", ["C:\\code\\a$b.md"]),
    ("gc 'a;b|c.md'", ["C:\\code\\a;b|c.md"]),
    ("gc a.md > b.md; gc c.md 2>$null # gc d.md\ngc e.md 2>&1", [f"C:\\code\\{n}" for n in ("a.md", "c.md", "e.md")]),
    ("$t = @'\ngc a.md; it's text\n'@\ngc b.md", ["C:\\code\\b.md"]),
    ("Remove-Item a.md; Set-Content b.md x; echo c.md", []),
    ("cd ..\\other; gc a.md; Set-Location $x; gc b.md, D:\\c.md", ["C:\\other\\a.md", "D:\\c.md"]),
    ("gc 'a.md", []),
    ("(gc a.md).Count; $x = gc b.md; if ($x) { gc c.md }; (cd docs); gc d.md", ["C:\\code\\a.md", "C:\\code\\c.md"]),
])
def test_a_powershell_command(command, files):
    assert read_by(command, "C:\\code", powershell=True) == files


def test_powershell_outside_windows_reads_either_separator():
    assert read_by("gc .\\specs\\a.md, b.md", HERE, powershell=True) == at("specs/a.md", "b.md")


@pytest.mark.parametrize("path, is_file", [
    ("/x/a.md", True), ("C:\\x\\a.py", True), ("/x/Makefile", True), ("/x/.env", True), ("/x/archive.tar.gz", True),
    ("/x", False), ("/x/a.d/", False), ("/x/.git", False), ("/x/v1.2", False), ("", False), ("..", False),
])
def test_a_name_with_an_extension_or_a_known_one_is_a_files(path, is_file):
    assert names_a_file(path) is is_file


def test_a_redirect_needs_no_space():
    assert read_by("cat<a.md; cat>b.md c.md; cat &>log.txt d.md; cat\\\n e.md", HERE) == at("a.md", "c.md", "d.md", "e.md")


LONG = pytest.mark.parametrize("piece, powershell", [
    ("@'\n", True), ("> a ", False), ("then ", False), ("A=1 ", False), ("git -C a ", False), ("$(", False), ("`", False)])


@LONG
def test_a_command_past_the_limit_is_not_read(piece, powershell):
    assert read_by("cat a.md; " + piece * (LONGEST_COMMAND // len(piece)), HERE, powershell) == []


@pytest.mark.speed
@LONG
def test_a_command_at_the_limit_takes_no_time(within, piece, powershell):
    def both() -> tuple[list[str], list[str]]:
        return (read_by("cat a.md; " + piece * (LONGEST_COMMAND // len(piece)), HERE, powershell),
                read_by("cat a.md; " + piece * ((LONGEST_COMMAND - 10) // len(piece)), HERE, powershell))

    past, at_it = within.passes(both, pace.SLOW)
    assert (past, at_it) == ([], [] if piece in ("@'\n", "$(") else at("a.md")), "what never ends takes in the file before it"


def a_heredoc_and_a_path(size: int) -> str:
    return "python3 - <<EOF\n" + "x = '$y' + \"it\"\n" * size + "EOF\ncat " + "a/" * size + "b.md"


def test_a_long_command_is_read_in_time_that_grows_with_it():
    """And its file is found. The time is the next test's."""
    assert len(read_by(a_heredoc_and_a_path(100), HERE)) == 1


@pytest.mark.speed
def test_ten_times_the_command_takes_forty_times_as_long_at_most(within):
    """A quadratic reading would take a hundred times."""
    found: dict[int, int] = {}

    def seconds(size: int) -> float:
        command = a_heredoc_and_a_path(size)
        begun = time.process_time()
        found[size] = len(read_by(command, HERE))
        return time.process_time() - begun

    seconds(10)
    within(seconds(1_000), 40 * max(seconds(100), 0.005))
    assert found == {10: 1, 100: 1, 1_000: 1}


PRINTED = "".join(f"    x{n} = 'cat a{n}.md' if y[{n}] else None  # it's one of [{n} files]\n" for n in range(16_000))
ALL_GONE = "".join(f"cat: {n}.md: No such file or directory\n" for n in range(2_000))


CHAIN = pytest.mark.parametrize("piece, powershell", [
    ("cd a && ", False), ("cd a && ", True), ("cd a; ", True), ("pushd a; ", False), ("cat a.md && ", False), ("cat a.md && ", True),
    ("cat a.md && cd a && ", False), ("(cat a.md && ", False), ("if cat a.md; then cd a; ", False), ("exit 3; ", False),
    ("alias a=b; ", False), ("cat $(cat a.md) && ", False), ("ls && ", False), ("exit; ", True)])


@CHAIN
def test_a_long_chain_is_followed_in_time(piece, powershell):
    """To its last command, where it can be followed: a bracket or an `if` that never ends, an alias and an `exit` that
    PowerShell obeys leave nothing. The time is the next test's."""
    ends = piece in ("(cat a.md && ", "if cat a.md; then cd a; ", "alias a=b; ", "exit; ")
    folders = "a/" * (30 if "cd a" in piece or "pushd" in piece else 0)
    assert [read.path for read in reading(piece * 30 + "cat a.md", HERE, powershell).told()][-1:] == ([] if ends else [f"{HERE}/{folders}a.md"])


@pytest.mark.speed
@CHAIN
def test_a_long_chain_takes_no_time(within, piece, powershell):
    """What a file was read after is part of whether it was: each command of
    a chain asks after all before it. Of one with as many parts as this nothing
    is told, but where they are no more than a listing."""
    command = piece * ((LONGEST_COMMAND - 10) // len(piece)) + "cat a.md"
    said = within.passes(lambda: reading(command, HERE, powershell).told(ALL_GONE), 8)
    assert [one.path for one in said] == (at("a.md") if piece == "ls && " else [])


@pytest.mark.parametrize("powershell", [False, True])
def test_a_large_result_is_hardly_looked_at(powershell):
    """And doesn't change what was read. The time is the next test's."""
    read = reading("cd specs && cat a.md | head -n 50", HERE, powershell)
    assert [one.path for one in read.told(PRINTED)] == list(read.placed(PRINTED)) == [f"{HERE}/specs/a.md"]


@pytest.mark.speed
@pytest.mark.parametrize("powershell", [False, True])
def test_a_large_result_takes_no_time(within, powershell):
    """A thread has read thousands of files, and loading a megabyte of
    results takes a tenth of a second as it is."""
    def read() -> Reading:
        return reading("cd specs && cat a.md | head -n 50", HERE, powershell)

    assert len(PRINTED) > 1_000_000
    within.passes(lambda: read().told(PRINTED), 0.3, "told")
    within.passes(lambda: read().placed(PRINTED), 0.3, "placed")


@pytest.mark.parametrize("powershell", [False, True])
def test_a_command_of_too_many_parts_tells_nothing(powershell):
    assert reading("cat a.md; " * 300, HERE, powershell).told()
    assert not reading("cat a.md; " * 1_000, HERE, powershell).told()
