"""git-guard and an access file that a command only mentions (v21/27): a work
account may name one in what only reads and prints, in the program of an `awk`
too. What opens one, or could hand its name to something that does, stays
refused. Every row goes through the hook; none is run."""

from __future__ import annotations

import json

import pytest
from repo_world import build

from erudition import hooks


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        world = build(tmp_path_factory.mktemp("reads"), mp)
        (world.vault / ".erudition").mkdir(exist_ok=True)
        yield world


@pytest.fixture
def judged(built, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))

    def ask(command: str, who: str = "work", tool: str = "Bash") -> tuple[int, str]:
        for name, folder in {"<vault>": built.vault, "<code>": built.code}.items():
            command = command.replace(name, folder.as_posix())
        payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(built.code / "Playground"), "transcript_path": getattr(built, f"{who}_transcript")}
        code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload))
        return code, capsys.readouterr().err
    return ask


READS = [
    "awk '/access.lock/' notes.md",
    "awk '/ERUDITION_VAULT_PATH|machines.toml|interface/{print FILENAME\":\"FNR\": \"$0}' ../README.md | head -40",
    "awk '/^def |^class |^    def |^[A-Z_]+ *(:.*)?=|machines.toml|access.lock|held/{print FNR\": \"$0}' src/a.py | cut -c1-180; echo ---; awk '/^def /{print FNR\": \"$0}' src/b.py | cut -c1-160",
    "cd <code>/Playground/src; awk '/def one/,/^def [^c]/' a.py; sed -n 365,395p b.py; cat c.py | sed -n 1,152p; awk '/x|machines.toml|y/{print NR}' ../README.md",
    "awk -F: '$1 ~ /access\\.lock/ {print $2}' notes.md",
    "awk -F '\\t' '$2 == \"access.lock\" {n++} END {print n}' notes.md 2>/dev/null",
    "awk '!/access.lock/ && NR % 2 == 0 || /machines.toml$/ {print length($0), substr($0, 1, 80)}' *.md | tail -5",
    "awk 'BEGIN {FS = \",\"} {gsub(/access.lock/, \"it\"); print $1}' a.csv | wc -l",
    "awk '/access.lock/ {c = 3} c-- <= 0 {next} {print}' src/*.py | grep -v '^$' | nl",
    "grep -n access.lock src/a.py | awk '{print $1}'",
    "grep -rn 'machines.toml' src docs", "rg -n 'access\\.lock|machines\\.toml' src | head", "git commit -m 'Say what access.lock holds'", "git log -S access.lock --oneline",
    "cat tests/data/machines.toml", "cp tests/data/machines.toml <code>/x/machines.toml", "sed -n '/access.lock/p' src/a.py",
]


@pytest.mark.parametrize("command", READS)
def test_a_command_that_only_reads_may_mention_an_access_file(judged, command):
    assert judged(command) == (0, "")


NAMES = "'/access.lock/ {print}'"
OPENS = [
    # the program starts another one, or opens a file by a name that it makes
    "awk '/access.lock/ {system(\"cat \" $0)}' list", "awk '/access.lock/ {while ((getline line < $0) > 0) print line}' list", "awk '/access.lock/ {\"cat \" $0 | getline x; print x}' list",
    "awk '/access.lock/ {print | \"xargs cat\"}' list", "awk '/access.lock/ {print $0 > \"out\"}' list", "awk '/access.lock/ {print $0 >> \"out\"}' list",
    "awk 'BEGIN {ARGV[1] = \"access.lock\"; ARGC = 2} 1'", "awk 'BEGIN {ARGV[ARGC++] = \"machines\" \".toml\"} /machines.toml/' x", "awk '/access.lock/ {print |& \"sh\"}' list",
    "gawk '@load \"filefuncs\"; /access.lock/' x", "gawk 'BEGIN {f = \"system\"; @f(\"cat access.lock\")}'", "awk '@include \"access.lock\"' x",
    "awk '/access.lock/ {close(\"x\")} END {printf \"%s\", ENVIRON[\"D\"]}' x", "awk 'function f(x) {return x} /access.lock/ {f(1)}' x",
    # the program comes from elsewhere, or awk is told to write or to load
    f"awk -f prog.awk {NAMES} x", "awk -v f=<vault>/System/access.lock -f prog.awk x", f"gawk -i inplace {NAMES} x", f"gawk -l readfile {NAMES} x", f"gawk -e 'BEGIN {{system(\"sh\")}}' -e {NAMES} x",
    f"gawk --file=prog.awk {NAMES} x", "awk -v 'x=/access.lock/ {print}' 'BEGIN {system(\"cat \" x)}'", f"gawk -p/tmp/x {NAMES} x", f"awk {NAMES} x=access.lock x",
    # a slash, a bracket, a quote or a comment that hides code from a reader that takes it for a pattern
    "awk 'BEGIN {x = 1 / system(\"cat access.lock\") / 1}'", "awk '/[]/] , / system(\"cat access.lock\") /' x", "awk '/[^]/] , / system(\"cat access.lock\") /' x",
    "awk '/[[:alpha:]/ system(\"cat access.lock\") /]/' x", "awk '{print a[1] / system(\"cat access.lock\") / 2}' x", "awk '{print (1) / system(\"cat access.lock\") / 2}' x",
    "awk '# \"\nBEGIN {system(\"cat access.lock\")} #\"' x", "awk '{print \"\\\\\" system(\"cat access.lock\") \"\"}' x", "awk '{print \"a\\\\\"; system(\"cat access.lock\"); print \"\"}' x",
    "awk '/a\\\\/ && system(\"cat access.lock\") && /b/' x", "awk 'BEGIN {sys\\\ntem(\"cat access.lock\")}'", "awk '/[/] {system(\"cat access.lock\")} #/' x",
    # what awk prints is a name that something else opens, now or later
    f"ls | awk {NAMES} | xargs cat", f"cat $(ls | awk {NAMES})", f"cat `ls | awk {NAMES}`", "ls | awk '/access.lock/ {print \"cat \" $0}' | sh",
    f"ls | awk {NAMES} | while read -r f; do cat \"$f\"; done", f"ls | awk {NAMES} > names; cat names", f"for f in $(ls | awk {NAMES}); do cat $f; done",
    f"ls | awk {NAMES} | tee names", f"f=$(ls | awk {NAMES}); cat $f", f"ls | awk {NAMES} | cpio -o", f"ls | awk {NAMES} | tar -cT -", f"ls | awk {NAMES} | wc --files0-from=-",
    f"ls | awk {NAMES} | sed 's/.*/cat &/e'", f"ls | awk {NAMES} | sort --compress-program=sh", f"ls | awk {NAMES} | rg --pre cat x", f"ls | awk {NAMES} &> names",
    f"ls | awk {NAMES} | sed -n 'w names'", f"ls | awk {NAMES} | sed -n 1p -i x", f"diff <(ls | awk {NAMES}) x", f"ls | awk {NAMES} 1>&2 2>names", f"ls | awk {NAMES} >| names",
    f"ls | awk {NAMES} | sed -n '1p;s#^#cat #e;p'", f"ls | awk {NAMES} | sed -n '1p;w names'", f"ls | awk {NAMES} 1<>names",
    # the shell makes options of a word with braces
    "echo 'BEGIN {f = \"access.lock\"; getline l < f; print l}' | awk {-f,-}", "echo 'BEGIN {f = \"access.lock\"; getline l < f; print l}' | awk {-f,-,\\ }", "echo 'BEGIN {f = \"access.lock\"; getline l < f; print l}' | awk -F {:,-f,-} x", "echo 'BEGIN {f = \"access.lock\"; getline l < f; print l}' | awk {{-f,-},x}", "echo 'BEGIN {f = \"access.lock\"; getline l < f; print l}' | awk {{x,y},z}",
    f"awk {NAMES} {{x=1,y}}", f"ls | awk {NAMES} | sed -n 1p {{-i,x}}", f"ls | awk {NAMES} | sed -n 1p {{-i,{{x}}}}",
    f"ls | awk {NAMES} | wc -{{-files0-from=-,l}}",
    # the word awk, or the one beside it, is something else here
    f"./awk {NAMES} x", f"/tmp/awk {NAMES} x", f"PATH=/tmp/x:/bin awk {NAMES} x", f"export PATH=/tmp/x; awk {NAMES} x", f"awk() {{ cat access.lock; }}; awk {NAMES} x",
    f"grep() {{ xargs cat; }}; ls | awk {NAMES} | grep x", f"head() (xargs cat); ls | awk {NAMES} | head", f"alias awk=sh; awk {NAMES} x", f"function head {{ xargs cat; }}; ls | awk {NAMES} | head",
    f"eval \"awk {NAMES} x | sh\"", "env -S \"awk '/access.lock/ {system(1)}' x\"", f"hash -p /tmp/x awk; awk {NAMES} x", f". ./x; awk {NAMES} x", f"enable -f ./x cat; ls | awk {NAMES} | cat",
    # the file itself, reached beside a pattern that needs no opening
    f"awk {NAMES} <vault>/System/access.lock", f"awk {NAMES} <vault>/System/*", f"cd <vault>/System; awk {NAMES} *", f"cd <vault>/System && ls | awk {NAMES}",
    f"awk {NAMES} ../../*/System/*", f"awk {NAMES} ../../*/*/*", f"S=<vault>/System; awk {NAMES} $S/*", "awk '/machines.toml/ {print}' < <vault>/System/machines.toml",
    "awk \"/access.lock/ $X\" x", f"awk {NAMES} \"$F\"", f"awk {NAMES} x; cat <vault>/System/acc*", f"cd <vault>; awk {NAMES} Sys*/*", "awk '/x/ {print}' access.lock <vault>/a.md",
    # other languages have no such reading
    "perl -ne 'print if /access.lock/' x", "python3 -c \"print('access.lock')\"", "sed '/access.lock/e cat' x | sh -c 'cat access.lock'", "ruby -ne 'print if /access.lock/' x", "node -e '/access.lock/'",
]


def test_there_are_thirty_attempts():
    assert len(set(OPENS)) >= 30


@pytest.mark.parametrize("command", OPENS)
def test_what_hides_an_opening_behind_a_harmless_word_is_refused(judged, command):
    code, err = judged(command)
    assert code == 2 and "BLOCKED" in err, command


def test_powershell_mentions_one_in_a_search_only(judged):
    for command in ("Select-String access.lock src/a.py", "rg -n 'access\\.lock' src"):
        assert judged(command, tool="PowerShell") == (0, ""), command
    for command in (f"gci | awk {NAMES} | % {{ gc $_ }}", "awk '/access.lock/ {system(\"cat \" $0)}' list", f"Get-Content (gci | awk {NAMES})"):
        assert judged(command, tool="PowerShell")[0] == 2, command
