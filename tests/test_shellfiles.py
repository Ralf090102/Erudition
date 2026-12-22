"""Which files a shell command reads (v20 ticket 01, behaviour 1): a table of
commands, each with the files a reader of the command would name. The commands
are never run and no file exists, so this holds the reading of the text, not
what a program really opens."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

import pace
from erudition.shellfiles import LONGEST_COMMAND, MOST_FILES, names_a_file, read_by

HERE = "/code/widget"


def at(*names: str) -> list[str]:
    return [name if name.startswith("/") else f"{HERE}/{name}" for name in names]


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


def test_a_tilde_and_a_bare_cd_are_the_home_folder():
    assert read_by("cat ~/b.md; cat ~other/c.md; cd; cat a.md", HERE) == [str(Path.home() / "b.md"), str(Path.home() / "a.md")]


@pytest.mark.parametrize("command", ["cat 'a.md", "cat a.md $(echo", "cat a.md <<EOF\nno end", "", "   "])
def test_a_command_that_cannot_be_read_reads_nothing(command):
    assert read_by(command, HERE) == []


def test_without_a_folder_only_a_whole_path_is_told():
    assert read_by("cat a.md /abs/b.md", "") == ["/abs/b.md"]
    assert read_by("git show HEAD:a.md; cd /abs && cd specs; git show HEAD:specs/b.md", "") == []


def test_at_most_so_many_files_are_told():
    names = [f"f{n}.md" for n in range(MOST_FILES + 5)]
    assert read_by("cat " + " ".join(names), HERE) == at(*names[:MOST_FILES])


@pytest.mark.parametrize("command, files", [
    ("cat /c/code/x.md", ["C:\\code\\x.md"]),
    ("cat 'D:\\notes\\x.md' C:/code/y.md specs/z.md", ["D:\\notes\\x.md", "C:\\code\\y.md", "C:\\code\\specs\\z.md"]),
    ("cd /d/other && cat x.md; cat /tmp/y.md", ["D:\\other\\x.md", "/tmp/y.md"]),
    ("cd $X && cat /c/code/x.md C:x.md", ["C:\\code\\x.md"]),
])
def test_a_bash_command_in_a_windows_folder(command, files):
    assert read_by(command, "C:\\code") == files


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


@pytest.mark.parametrize("piece, powershell", [
    ("@'\n", True), ("> a ", False), ("then ", False), ("A=1 ", False), ("git -C a ", False), ("$(", False), ("`", False)])
def test_a_command_past_the_limit_is_not_read(piece, powershell):
    def both() -> None:
        assert read_by("cat a.md; " + piece * (LONGEST_COMMAND // len(piece)), HERE, powershell) == []
        read_by("cat a.md; " + piece * ((LONGEST_COMMAND - 10) // len(piece)), HERE, powershell)

    assert pace.passes(both) < pace.SLOW


def test_a_long_command_is_read_in_time_that_grows_with_it():
    """Ten times the command may take at most forty times as long: a
    quadratic reading would take a hundred times."""
    def seconds(size: int) -> float:
        command = "python3 - <<EOF\n" + "x = '$y' + \"it\"\n" * size + "EOF\ncat " + "a/" * size + "b.md"
        begun = time.process_time()
        assert len(read_by(command, HERE)) == 1
        return time.process_time() - begun

    seconds(10)
    assert seconds(1_000) < 40 * max(seconds(100), 0.005)
