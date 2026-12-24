"""`psread` reads a command as PowerShell 7 does (v21/30). What the words are was
asked of PowerShell's own parser (`Parser.ParseInput`, 7.7.1 and 5.1, on
2026-12-24): the rows below by hand, and a hundred generated commands with the
parser's answers in `PARSED`. Nothing here runs PowerShell."""

from __future__ import annotations

import json

import pytest

from erudition import psread
from erudition.shellread import LIVE as V


def _said(command: str) -> list[list[str]] | None:
    """The words of every command, those it runs before it told first; redirects left out."""
    pipelines = psread.read(command)
    return None if pipelines is None else [c.args for p in pipelines for c in p.commands if c.args]


@pytest.mark.parametrize(("command", "words"), [
    ("git push origin x", [["git", "push", "origin", "x"]]),
    # Quotes: curly ones too, doubled, and within a word.
    ("git pu'sh' 'a''b' \"a`\"b\"\"c\" a'b c'd", [["git", "push", "a'b", 'a"b"c', "ab cd"]]),
    ("echo ‘a’’b’ –force “a b” —x", [["echo", "a’b", "-force", "a b", "-x"]]),
    ("echo 'a'b \"a\"\"b\" 'c'\"d\"", [["echo", "a", "b", 'a"b', "c", "d"]]),
    # What a string runs is read too, and a variable in it isn't known.
    ('echo "$x.y $(git b) ${env:Z}\\q $ a$ $x[0]" \'$x\'', [["git", "b"], ["echo", f"{V}.y {V} {V}\\q $ a$ {V}[0]", "$x"]]),
    ("git commit -m @'\n it's \"x\" $(git push) \n'@", [["git", "commit", "-m", " it's \"x\" $(git push) "]]),
    ('git commit -m @"\n $a "q" $(git y) `$c\n"@', [["git", "y"], ["git", "commit", "-m", f' {V} "q" {V} $c']]),
    # A backtick, its line break, and comments.
    ("git pu`sh `\n  --amend `\r\n x", [["git", "push", "--amend", "x"]]),
    ("echo a`n`t`u{41}`$b a`  b", [["echo", "a\n\tA$b", "a ", "b"]]),
    ("echo a#b # c\nb <# x\n y #> c", [["echo", "a#b"], ["b", "c"]]),
    # What parts commands.
    ("a; b | c && d || e\nf & g", [["a"], ["b"], ["c"], ["d"], ["e"], ["f"], ["g"]]),
    ("a |\n # x\n b\n| c", [["a"], ["b"], ["c"]]),
    # Redirects: `>` is one only where a word may begin.
    ("echo a > b 2>&1 *> 'c d' e", [["echo", "a", "e"]]),
    ("echo a>b", [["echo", "a>b"]]),
    # Commas and parameters.
    ("gc a, b ,c -Path:x,y -Path: z --force-with-lease=a:b", [["gc", "a", "b", "c", "-Path:x", "y", "-Path:z", "--force-with-lease=a:b"]]),
    ("git --% push \"a b\" %X% & x | cat", [["git", "--%", "push \"a b\" %X% & x "], ["cat"]]),
    # Variables, members and what is worked out.
    ("echo $x/foo $x.foo $x[0] a$x $x\"b\" $x.f('a').g $env:X\\y $x-y @args", [
        [V, "0"], [V, "a"], ["echo", f"{V}/foo", V, V, f"a{V}", f"{V}b", V, f"{V}\\y", f"{V}-y", V]]),
    ("echo ('a') @('a','b') (git x).y", [["a"], ["a", "b"], ["git", "x"], ["echo", "a", "a", "b", V]]),
    ("echo $('a' | b; c | d) $('a'; 'b')", [["a"], ["b"], ["c"], ["d"], ["a"], ["b"], ["echo", V, V]]),
    # Assignments, blocks, functions and expressions.
    ("$x = git push; $env:X = 'a'; [int]$y, $z = 1, 2", [["git", "push"], ["a"], ["1", "2"]]),
    ("if ($?) { git a } elseif (git b) { c } else { d } e f", [[V], ["git", "a"], ["git", "b"], ["c"], ["d"], ["e", "f"]]),
    ("foreach ($a in git x) { git $a }; while (b) { c }; do { d } until (e)", [["git", "x"], ["git", V], ["b"], ["c"], ["d"], ["e"]]),
    ("function f($a='q') { param($b) git push }; try { a } catch [X] { b } finally { c }", [["q"], ["git", "push"], ["a"], ["b"], ["c"]]),
    ("switch -regex ($x) { 'a' { git b } default { c } }", [[V], ["git", "b"], ["c"]]),
    ("& 'C:\\a b\\git.exe' push; . .\\x.ps1; &{ git y }; ls | % { git z }", [
        ["C:\\a b\\git.exe", "push"], [".\\x.ps1"], ["git", "y"], [V], ["git", "z"], ["ls"], ["%", V]]),
    ("[IO.File]::ReadAllText('C:\\a', 5).Trim() + $x -eq (git y)", [["git", "y"], ["C:\\a", "5", V, V]]),
    ("@{a = git x; 'b' = 1}.a; return git z; exit 1", [["git", "x"], ["1"], [V], ["return"], ["git", "z"], ["exit"], ["1"]]),
    ("7z x; -5; 1..3; ,'a'", [["7z", "x"], ["-5"], ["1", "3"], ["a"]]),
])
def test_the_words_powershell_sees(command, words):
    assert _said(command) == words


@pytest.mark.parametrize("command", ["git 'push", 'git "push', "git @'\npush", "git (push", "if (a) { git push", "git push }", "a )", "'git' push", "$x git", "<# git",
                                     "| git", "@{a", "git push && ", "class A { b() { git push } }", "echo (if (a) { git push })"])
def test_what_powershell_refuses_or_this_reader_does_not_know_is_not_read(command):
    assert psread.read(command) is None


def test_a_statement_that_is_only_a_string_is_text():
    (pipeline,) = psread.read("'git push' | bash") or []
    text, command = pipeline.commands
    assert (text.is_value, text.words, text.texts, command.is_value) == (True, ["git push"], ["git push"], False)


def test_what_a_command_says_besides_its_words():
    first, second, third = [p.commands[0] for p in psread.read("gc a,b c > d 2>&1\nif (1) { $x = gc e 2> $null }") or []]
    assert (psread.values(first), first.is_merged, first.is_quiet, first.depth) == ([["gc"], ["a", "b"], ["c"]], True, False, 0)
    assert [first.words[at] for at in first.written] == ["d"] and (second.is_value, second.depth) == (True, 1)
    assert (third.assigned, third.is_quiet, third.is_merged, third.depth) == ("$x", True, False, 1)


@pytest.mark.parametrize(("command", "joiners"), [
    ("a && b || c; d", ["", "&&", "||", ""]),
    # What a command of a chain runs first is as sure as the chain.
    ("a && b (c; d)", ["", "&&", "", "&&"]),
])
def test_how_pipelines_are_joined(command, joiners):
    assert [pipeline.joiner for pipeline in psread.read(command) or []] == joiners


def _given(command: str) -> tuple[list[list[str]], bool]:
    """The words of the commands that `command` hands on, and whether all of them could be read."""
    (whole,) = psread.scripts(command)
    _, *given = whole.within()
    return [c.words for script in given for p in script.pipelines for c in p.commands], not any(script.unread for script in given)


@pytest.mark.parametrize(("command", "words", "is_read"), [
    ("cmd /c 'echo one \"a b\" & echo two \"c\"'", [["echo", "one", "a b"], ["echo", "two", "c"]], True),
    ("cmd /c '\"echo one && echo two\"'", [["echo", "one"], ["echo", "two"]], True),
    ("cmd /c echo one \"a b\" '&&' echo two", [["echo", "one", "a b"], ["echo", "two"]], True),
    ("cmd /c \"echo one\" \"&&\" echo two", [["echo", "one"], ["echo", "two"]], True),
    ("cmd /c \"echo one ^& still & echo two^\"", [["echo", "one", "&", "still"], ["echo", "two"]], True),
    ("cmd /c \"echo \"\"a & echo b\"", [["echo", "a & echo b"]], True),
    ("cmd /c '\"echo unclosed'", [["echo", "unclosed"]], True),
    ("cmd /c '\"C:\\Windows\\System32\\where.exe\" where'", [["C:/Windows/System32/where.exe", "where"]], True),
    ("cmd /c \"C:\\Program Files\\x.exe\" where", [["C:/Program Files/x.exe", "where"]], True),
    ("cmd /c '\"C:\\Program Files\\x.exe\" \"a b\"'", [["C:/Program Files/x.exe", "a b"]], True),
    ("cmd /c \"cd/d C:\\Windows && cd\"", [["cd", "C:/Windows"], ["cd"]], True),
    ("cmd /c \"@echo at&@echo at2\"", [["echo", "at"], ["echo", "at2"]], True),
    # What only `cmd` knows: read as far as it goes, and said to be unsure.
    ("cmd /c \"echo %X% & echo x^y \"\"a^b\"\"\"", [["echo", V], ["echo", "xy", "a^b"]], False),
    ("cmd /c \"echo it's & echo a\"", [["echo", "it's"], ["echo", "a"]], False),
    ("cmd /c '(echo one) & echo \"(c)\"'", [["echo", "one"], ["echo", "(c)"]], False),
])
def test_the_line_cmd_is_given_reads_as_cmd_echoes_it(command, words, is_read):
    """Seen on 2026-12-24 in Windows PowerShell 5.1 and `cmd` 10.0.26300, for commands that only echo."""
    assert _given(command) == (words, is_read)


@pytest.mark.parametrize(("arguments", "words"), [
    ("-ArgumentList '-C \"a b\" push'", ["-C", "a b", "push"]),
    ("-ArgumentList '-C', 'a b', 'push \"--x\"' -Wait", ["-C", "a", "b", "push", "--x"]),
    ("'\"c\\\"d e\" \\\"q r\\\"' -NoNewWindow", ['c"d e', '"q', 'r"']),
    ("-WindowStyle Hidden -Verb RunAs -ArgumentList:'-a','-b' -PassThru", ["-a", "-b"]),
])
def test_start_process_joins_its_arguments_as_they_are(arguments, words):
    """Seen on 2026-12-24 in Windows PowerShell 5.1, by a program that says what it was given."""
    assert _given(f"Start-Process x {arguments}")[0] == _given(f"Start-Process -FilePath x {arguments}")[0] == [["x", *words]]


def test_a_hundred_generated_commands_read_as_powershell_parses_them():
    """For each command of a pipeline: a value or a command with how deep it stands (and `q`uiet, `m`erged), what it is
    assigned to, its words with those a comma joins, and where it writes to."""
    differ = []
    for command, parsed in map(json.loads, PARSED.strip().splitlines()):
        read = [[["cv"[c.is_value] + str(c.depth) + "q" * c.is_quiet + "m" * c.is_merged, c.assigned, psread.values(c),
                  [c.words[at] for at in sorted(c.redirects)]] for c in pipeline.commands] for pipeline in psread.read(command) or []]
        if [pipeline for pipeline in read if any(c[2] or c[3] for c in pipeline)] != parsed:
            differ.append(command)
    assert (len(PARSED.strip().splitlines()), differ) == (100, [])


PARSED = r"""
["g\u2019$x[0]ait``\u2019 <# c 'd #> a#b 5,$x?`(  \"$x.y\"\"}\"\"$x.y`a`\u2019\" \"{it\"\"\"\"@`\"\"||GIT",[[["c0","",[["g$x[0]ait``"],["a#b"],["5","\ue000("],["\ue000.y\"}\"\ue000.y\u0007\u2019"],["{it\"\"@\""]],[]]],[["c0","",[["GIT"]],[]]]]]
["gc $x?.Length ` $env:X\"\"!a `\r\n `(",[[["c0","",[["gc"],["\ue000"],["\ue000!a"],["("]],[]]]]]
["Set-Location ``\n| C:\\x\\git.exe @args <# c 'd #> ${env:Y}.f(\n'a',\n'b'\n)",[[["v0","",[["\ue000"],["a"],["b"]],[]]],[["c0","",[["Set-Location"],["`"]],[]],["c0","",[["C:\\x\\git.exe"],["\ue000"],["\ue000"]],[]]]]]
["exit & \u2018\\ \u00e9it\u2019 `\r\n --x=y $null['k']",[[["c0","",[["exit"]],[]]],[["v0","",[["\ue000"],["k"]],[]]],[["c0","",[["\\ \u00e9it"],["--x=y"],["\ue000"]],[]]]]]
[". git  -a.b `\n([X.Y]::new('a').where({a b}) -band -3)",[[["c2","",[["a"],["b"]],[]]],[["v1","",[["a"],["\ue000"],["-3"]],[]]],[["c0","",[["git"],["-a"],[".b"],["\ue000"]],[]]]]]
["gh a/b,\u2013Force\n| erudition  --% \"a b\" %X% & c",[[["c0","",[["gh"],["a/b","\u2013Force"]],[]],["c0","",[["erudition"],["--%"],["\"a b\" %X% & c"]],[]]]]]
["g'$x:y<#\\$' ` -a_b\t\u201egit push --force'`\u2019\u201d\t\u2019\u2019$script:y &&\n gh  \u201d\u201d,-a_b \u2018$x\u2019|7z\u00a0-Path",[[["c0","",[["g$x:y<#\\$"],["-a_b"],["git push --force'\u2019"],[""],["\ue000"]],[]]],[["c0","",[["gh"],["","-a_b"],["$x"]],[]],["c0","",[["7z"],["-Path"]],[]]]]]
["Remove-Item 1> x\n| gh\rg'<#}$' `\n@args $null.f(\n'a',\n'b'\n) `\n-Path:\\\\h\\s'\r\n}\u201d\u201c'\")$env:X\\y`u{41}%$x.y\"",[[["c0","",[["Remove-Item"]],["x"]],["c0","",[["gh"]],[]]],[["v0","",[["\ue000"],["a"],["b"]],[]]],[["c0","",[["g<#}$"],["\ue000"],["\ue000"],["-Path:\\\\h\\s\r\n}\u201d\u201c)\ue000\\yA%\ue000.y"]],[]]]]]
["GIT \u201c\u201d$^ (-not @\u201c\n\u00e9`\u201d`\u201d\n\u201c@) ` '$x.ygit push --force \u00e9\u2019 `\r\n $x?|Remove-Item\n| Set-Location",[[["v1","",[["\u00e9\u201d\u201d"]],[]]],[["c0","",[["GIT"],[""],["\ue000"],["\ue000"],["$x.ygit push --force \u00e9"],["\ue000"]],[]],["c0","",[["Remove-Item"]],[]],["c0","",[["Set-Location"]],[]]]]]
["ls $null['k'] ` :old `\r\n '\r\n&&|', @(echo |\ng\u2019$(\u2019)\u00a0$_.. |\n7z  `'\u00a0\u2018%a\u2019,b",[[["v0","",[["\ue000"],["k"]],[]]],[["c1","",[["echo"]],[]],["c1","",[["g$("]],[]]],[["c0","",[["ls"],["\ue000"],[":old"],["\r\n&&|","\ue000"],["\ue000"],[".."]],[]],["c0","",[["7z"],["'"],["%a","b"]],[]]]]]
["&C:\\g.exe <# c 'd #> $^\n| Set-Location\u00a0-a_b ` $x$^``|7z  $_\u201a`\u201d\u201b",[[["c0","",[["C:\\g.exe"],["\ue000"]],[]],["c0","",[["Set-Location"],["-a_b"],["\ue000\ue000`"]],[]],["c0","",[["7z"],["\ue000`\u201d"]],[]]]]]
["trap{-split ${env:Y} / [X.Y]::new('a') }",[[["v1","",[["\ue000"],["a"]],[]]]]]
["function script:h([Parameter(Mandatory=$true)][int]$a = 5){break\n}",[[["v1","",[["5"]],[]]],[["c1","",[["break"]],[]]]]]
["~/x | .\\x.ps1\u00a0$x\u00a0\u201e\u2018`\u201d$x[0]$x\u201d, $?.a <# c 'd #> push,\n@'\n`$\n'@,-ea",[[["c0","",[["~/x"]],[]],["c0","",[[".\\x.ps1"],["\ue000"],["\u2018\u201d\ue000[0]\ue000","\ue000.a"],["push","`$","-ea"]],[]]]]]
["g'\\`u{41}a'\u00a0-, --x=y,\n$script:y\u00a0\u201c$x[0]\r\n\n'git push --force\u201d return,\n(git) ${a b}.Length",[[["c1","",[["git"]],[]]],[["c0","",[["g\\`u{41}a"],["-","--x=y","\ue000"],["\ue000[0]\r\n\n'git push --force"],["return","\ue000"],["\ue000"]],[]]]]]
["g\u201a`\"\u2018\u2018\u201b  @args ` -, @\u2019\n$x:y$x\n\u2019@  `,",[[["c0","",[["g`\"\u2018"],["\ue000"],["-","$x:y$x"],[","]],[]]]]]
["[string]${env:Y};;g\u201a$x.y\u2019\u2019`\u2019\u2019 \u201b `\n'' !a",[[["v0","",[["\ue000"]],[]]],[["c0","",[["g$x.y\u2019`\u2019 "],[""],["!a"]],[]]]]]
["git  \u2013Force |\n. git ` '$x[0](',\u2018it}@(\u2019,HEAD~1",[[["c0","",[["git"],["-Force"]],[]],["c0","",[["git"],["$x[0](","it}@(","HEAD~1"]],[]]]]]
["$x = -split $(!$script:y.$y) & $x = \u201d\n \u201d.f()",[[["v1","",[["\ue000"],["\ue000"]],[]]],[["v0","$x",[["\ue000"]],[]]],[["v0","$x",[["\n "]],[]]]]]
["[int]$z += . $args - ` > x&&g'\u201d\u201cit`\u2019\u2019$x:y' `\r\n \")/}\" `\n$true?.z @'\n'git push --force\\%\n'@",[[["c0","[int]$z",[["\ue000"],["-"]],["x"]]],[["c0","",[["g\u201d\u201cit`\u2019$x:y"],[")/}"],["\ue000"],["'git push --force\\%"]],[]]]]]
["echo ` \u201d`a it\u201d;echo $^[0]  '`u{41}$x.y\u2019  '/\n $\u2019",[[["c0","",[["echo"],["\u0007 it"]],[]]],[["c0","",[["echo"],["\ue000[0]"],["`u{41}$x.y"],["/\n $"]],[]]]]]
["[int] \"$env:X\\y\"\"\" + [X.Y]::Z / \"\u00e9\r\n;\"||!\u2019`\"``$x.y;\u2019",[[["v0","",[["\ue000\\y\""],["\u00e9\r\n;"]],[]]],[["v0","",[["`\"``$x.y;"]],[]]]]]
["GIT\u00a07z$$`` ` gh, a $x?\n\n-[int][X.Y]::new('a').f('a').f('a')",[[["c0","",[["GIT"],["7z\ue000`"],["gh","a"],["\ue000"]],[]]],[["v0","",[["a"],["a"],["a"]],[]]]]]
["g'' '`\"''`a'  @\"\n`\u2019$x\n\"@ <# c 'd #> @{ }.f($x, 'b')",[[["v0","",[["\ue000"],["\ue000"],["b"]],[]]],[["c0","",[["g"],["`\"'`a"],["\u2019\ue000"],["\ue000"]],[]]]]]
[". \"$env:X\\y-m# `\u201d\" \"\\\n\" `\r\n '``\u2019, \u2019\u2018\u2018\u2019 \u201a\u2018\u2018\u201b @args",[[["c0","",[["\ue000\\y-m# \u201d"],["\\\n"],["``","\u2018"],["\u2018"],["\ue000"]],[]]]]]
["-\"`\u2019\"[1,2],\n(-split \u201c\u201d[$i]) ;\n& git `\r\n $_\n| x.y `\" $x1\u00a0\u201e|)@$\u201d",[[["v1","",[[""],["\ue000"]],[]]],[["v0","",[["\u2019"],["1"],["2"],["\ue000"]],[]]],[["c0","",[["git"],["\ue000"]],[]],["c0","",[["x.y"],["\""],["\ue000"],["|)@$"]],[]]]]]
["%\u00a0\u201c\u2018\n\"\"\u201d,'&&\u2019 `\r\n $x ` *.py\u201c$x.y\u201d7z $_a=b",[[["c0","",[["%"],["\u2018\n\"","&&"],["\ue000"],["*.py\ue000.y7z"],["\ue000"],["=b"]],[]]]]]
["GIT |\nls||x.y $x?\u2018\r\n<#\u20191..3 `'`\"",[[["c0","",[["GIT"]],[]],["c0","",[["ls"]],[]]],[["c0","",[["x.y"],["\ue000\r\n<#1..3"],["'\""]],[]]]]]
["throw & ${env:Y}|git\t\u00e9 `\r\n $x\u2019$x.y$x:y-m$x.y\u2019 `\n\"\" \"\"",[[["c0","",[["throw"]],[]]],[["c0","",[["\ue000"]],[]],["c0","",[["git"],["\u00e9"],["\ue000$x.y$x:y-m$x.y"],[""],[""]],[]]]]]
["g'\n'\u00a0b+main'\u2018\u2018' | ?  $`':old <# c 'd #> $x?[1,2] -a-b ` --% \"a b\" %X% & c\n| C:\\x\\git.exe 1> x",[[["v0","",[["\ue000"],["1"],["2"]],[]]],[["c0","",[["g\n"],["b+main\u2018"]],[]],["c0","",[["?"],["$':old"],["\ue000"],["-a-b"],["--%"],["\"a b\" %X% & c"]],[]],["c0","",[["C:\\x\\git.exe"]],["x"]]]]]
["cd  \";'\"'\u2019 -LiteralPath:$null\"\"\t5 a=b",[[["c0","",[["cd"],[";'"],[""],["-LiteralPath:\ue000"],["5"],["a=b"]],[]]]]]
[". $x? `\n\u2014x \u2019#\u2019 a=b ,\u201e$x.y\u201d\u201d\u2019`u{41}git push --force\u201d ` '`n'a#b",[[["c0","",[["\ue000"],["-x"],["#"],["a=b","\ue000.y\u201d\u2019Agit push --force"],["`n"],["a#b"]],[]]]]]
["echo `\n\"\n\"\"$x\u201d\u201d\"; ~/x\u00a0\u2018/\u00e9`\u2019\u2019\u2019 `\r\n \u2018\u2019.. |\n? $script:y\u00a0\u2013Force ` \"(`\u2019$env:X\\y\"",[[["c0","",[["echo"],["\n\"\ue000\u201d"]],[]]],[["c0","",[["~/x"],["/\u00e9`\u2019"],[""],[".."]],[]],["c0","",[["?"],["\ue000"],["-Force"],["(\u2019\ue000\\y"]],[]]]]]
["$x = erudition ` `` -a.b `\n$env:X.where({a b}) `\ngh!a\"$x\" || break",[[["c1","",[["a"],["b"]],[]]],[["c0","$x",[["erudition"],["`"],["-a"],[".b"],["\ue000"],["gh!a\ue000"]],[]]],[["c0","",[["break"]],[]]]]]
["& C:\\g.exe $true \"\" `\r\n $args |\ng\u2018;\u2019 @\"\n $`t\\\n\"@\ra_b",[[["c0","",[["C:\\g.exe"],["\ue000"],[""],["\ue000"]],[]],["c0","",[["g;"],[" $\t\\"]],[]]],[["c0","",[["a_b"]],[]]]]]
["$env:X += gh `\"\n| %\t\u201d)\u2018$env:X\\y\u201d",[[["c0","$env:X",[["gh"],["\""]],[]],["c0","$env:X",[["%"],[")\u2018\ue000\\y"]],[]]]]]
["gc  $x?\u2019(<#`\u2019\u2019git push --force\u2019`\";ls <# c 'd #> '', \u201c\n{&&`a\u201d & break",[[["c0","",[["gc"],["\ue000(<#`\u2019git push --force\""]],[]]],[["c0","",[["ls"],["","\n{&&\u0007"]],[]]],[["c0","",[["break"]],[]]]]]
["ForEach($i in g'\u2019 | x.y \u201c#$x:y$env:X\\y`tgit push --force\u201d  `(:old$env:X){echo ` ^a\n}",[[["c1","",[["g"]],[]],["c1","",[["x.y"],["#\ue000\ue000\\y\tgit push --force"],["(:old\ue000"]],[]]],[["c1","",[["echo"],["^a"]],[]]]]]
["GIT <# c 'd #> ${a b} `\r\n @\u2019\n\u2018\n\u2019@",[[["c0","",[["GIT"],["\ue000"],["\u2018"]],[]]]]]
["g\u201a&&`a%\u201b\t+maina.b% ^a, @\u2018 \n`\u2019\n\u2018@ ''",[[["c0","",[["g&&`a%"],["+maina.b%"],["^a","`\u2019"],[""]],[]]]]]
["erudition | & $script:y $$?.z <# c 'd #> -a-b $script:y.where({a b})",[[["c1","",[["a"],["b"]],[]]],[["c0","",[["erudition"]],[]],["c0","",[["\ue000"],["\ue000?.z"],["-a-b"],["\ue000"]],[]]]]]
["?\t2> x '$x:y-m' @\u2018\r\n%'@ \r\n\u2018@, :old, @\u2018\n\n\u2018@ `\r\n `{''",[[["c0q","",[["?"],["$x:y-m"],["%'@ ",":old",""],["{"]],["x"]]]]]
[".\\x.ps1 `\n*> $x/y\u00a0C:\\a,\u2019|\\<#\u2019\u2019\u2019 |\ng'/\u2019\t@\u201c\n\n\u201c@ :old,\n-a_b ''`(`\" | continue",[[["c0q","",[[".\\x.ps1"],["C:\\a","|\\<#\u2019"]],["\ue000/y"]],["c0","",[["g/"],[""],[":old","-a_b"],[""],["(\""]],[]],["c0","",[["continue"]],[]]]]]
["&C:\\g.exe ${a b}.$y -Path: \u2019$x\u00e9\u2019 `$ \u201a\u2018\u2018\\\\\u201b",[[["c0","",[["C:\\g.exe"],["\ue000"],["-Path:$x\u00e9"],["$"],["\u2018\\\\"]],[]]]]]
[". C:\\g.exe @{\n\n}.b.c $_ \" \\\n`\"\", \u201e`\u201d#\u201d <# c 'd #> *>&1 !a, [X.Y]::f($x)",[[["v1","",[["\ue000"]],[]]],[["c0m","",[["C:\\g.exe"],["\ue000"],["\ue000"],[" \\\n\"","\u201d#"],["!a","[X.Y]::f"],["\ue000"]],[]]]]]
["& C:\\g.exe *> $x/y @\u201c\n\u2018it\n\u201c@, a:b",[[["c0q","",[["C:\\g.exe"],["\u2018it","a:b"]],["\ue000/y"]]]]]
["throw GIT `\n@args <# c 'd #> $x  -a.b `\n@' \r\n`a\r\n'@, 'it@$x[0]\u201d\u201c', \u2018\n|\u2019\"-m\"",[[["c0","",[["throw"]],[]]],[["c0","",[["GIT"],["\ue000"],["\ue000"],["-a"],[".b"],["`a","it@$x[0]\u201d\u201c","\n|"],["-m"]],[]]]]]
[". {GIT|ls |\nx.y\t${a b}.f(\n'a',\n'b'\n)}",[[["v1","",[["\ue000"],["a"],["b"]],[]]],[["c1","",[["GIT"]],[]],["c1","",[["ls"]],[]],["c1","",[["x.y"],["\ue000"]],[]]],[["c0","",[["\ue000"]],[]]]]]
["g\u2018git push --force`n\u2019 `\r\n *>&1 '/ $x:y\r\n'",[[["c0m","",[["ggit push --force`n"],["/ $x:y\r\n"]],[]]]]]
["echo  > (a) | -foo `\r\n '\u2019\u2019`n\u2018\u2018' <# c 'd #> \"$x[0]\u2018\",\"\" <# c 'd #> '`\"\u2019|? 7z7z\u00a0> x $true[1,2]",[[["c1","",[["a"]],[]]],[["v0","",[["\ue000"],["1"],["2"]],[]]],[["c0","",[["echo"]],["\ue000"]],["c0","",[["-foo"],["\u2019`n\u2018"],["\ue000[0]\u2018",""],["`\""]],[]],["c0","",[["?"],["7z7z"],["\ue000"]],["x"]]]]]
["(g\u201a|$($x\u201b | C:\\x\\git.exe \u201a\u201b)[1,2]",[[["c1","",[["g|$($x"]],[]],["c1","",[["C:\\x\\git.exe"],[""]],[]]],[["v0","",[["\ue000"],["1"],["2"]],[]]]]]
[". git\u00a0-x[ $script:y.a 'git push --force'\u00a0-a_b",[[["c0","",[["git"],["-x"],["["],["\ue000"],["git push --force"],["-a_b"]],[]]]]]
["g\u2019$x.ygit push --force\\\u2019\t> x\treturn\u2018\u201d\u201c)\u2019\u201c\u201d\u00a0'\u2019\u2019$env:X\\y -m'HEAD~1 $x?.f($x, 'b')",[[["v0","",[["\ue000"],["\ue000"],["b"]],[]]],[["c0","",[["g$x.ygit push --force\\"],["return\u201d\u201c)"],["\u2019$env:X\\y -m"],["HEAD~1"],["\ue000"]],["x"]]]]]
["-not $(throw GIT $_\t{ a-b <# c 'd #> @args `\r\n -m}.'q r'  -?  $true.$y)",[[["c1","",[["throw"]],[]]],[["c2","",[["a-b"],["\ue000"],["-m"]],[]]],[["c1","",[["GIT"],["\ue000"],["\ue000"],["-?"],["\ue000"]],[]]],[["v0","",[["\ue000"]],[]]]]]
["&{. ';$\u00e9'\r\nx.y | 7z |\nSet-Location `\r\n `\n `\r\n \"$x[0]\u2019% /\"'-m}\r\n$env:X\\y'$x?} @args",[[["c1","",[[";$\u00e9"]],[]]],[["c1","",[["x.y"]],[]],["c1","",[["7z"]],[]],["c1","",[["Set-Location"],["\ue000[0]\u2019% /"],["-m}\r\n$env:X\\y"],["\ue000"]],[]]],[["c0","",[["\ue000"],["\ue000"]],[]]]]]
["[int]$z =\ng\u2018\"\"%\u2019\u00a0\u201a$x.y\"\"`\u2019\u2019\u201b, git,\nx.md`\" ` @args & g'\u2019",[[["c0","[int]$z",[["g\"\"%"],["$x.y\"\"`\u2019","git","x.md\""],["\ue000"]],[]]],[["c0","",[["g"]],[]]]]]
["$script:y.a |\nRemove-Item \u201e%\u201d\n| &@\u2019\n&&&&\n% \n\u2019@  $_[$i]\u00a0\u201aa&&\u201b",[[["v0","",[["\ue000"]],[]],["c0","",[["Remove-Item"],["%"]],[]],["c0","",[["&&&&\n% "],["\ue000"],["a&&"]],[]]]]]
["Set-Location ` \u2018 -m-m\u2019|g'it`\u201d;'\t$x  foreach, \u00e9,${env:Y}['k']\r\n/usr/git",[[["v0","",[["\ue000"],["k"]],[]]],[["c0","",[["Set-Location"],[" -m-m"]],[]],["c0","",[["git`\u201d;"],["\ue000"],["foreach","\u00e9","\ue000"]],[]]],[["c0","",[["/usr/git"]],[]]]]]
["-foo\u00a0\u201e\"\"git push --force$env:X\\y@$x.y\u201d.Length <# c 'd #> \u2019\n`u{41}`t-m\u2019  @args [X.Y]::f($x)",[[["v0","",[["\"git push --force\ue000\\y@\ue000.y"]],[]]],[["v1","",[["\ue000"]],[]]],[["c0","",[["-foo"],["\ue000"],["\n`u{41}`t-m"],["\ue000"],["[X.Y]::f"],["\ue000"]],[]]]]]
["g\u201a\u201b\u00a0*.pyHEAD~1.\\x `\r\n \u201e\u201d  '|`$it' `\n'$',git",[[["c0","",[["g"],["*.pyHEAD~1.\\x"],[""],["|`$it"],["$","git"]],[]]]]]
["[string]@'\r\n|;#`$\r\n'@ -band 1kb",[[["v0","",[["|;#`$"],["1kb"]],[]]]]]
["&git <# c 'd #> $``\"`\u2019\"\"&&%{\" `\n\u2018}\u2019`$`, <# c 'd #> \u201d\u201d|GIT \u2019\u2019 @args | g'$@\u2019",[[["c0","",[["git"],["$`\u2019\"&&%{"],["}"],["$,"],[""]],[]],["c0","",[["GIT"],[""],["\ue000"]],[]],["c0","",[["g$@"]],[]]]]]
["return gc <# c 'd #> [a] -LiteralPath:\"')\u00e9`$\"\u201a(`n@\u201b",[[["c0","",[["return"]],[]]],[["c0","",[["gc"],["[a]"],["-LiteralPath:')\u00e9$"],["(`n@"]],[]]]]]
["erudition |\necho\t\"%$x:y\u201d\u201dit<#\" $script:y.f($x, 'b')\u00a0\u2019\u2019 $env:X?.z\n| gc -? \"`\u2019/\u201d\u201d\"\"\" \u201c \u2019\u201d",[[["v0","",[["\ue000"],["\ue000"],["b"]],[]]],[["c0","",[["erudition"]],[]],["c0","",[["echo"],["%\ue000\u201dit<#"],["\ue000"],[""],["\ue000"]],[]],["c0","",[["gc"],["-?"],["\u2019/\u201d\""],[" \u2019"]],[]]]]]
["trap{cd @args\n}\n\ng'' $x? ` `(\t@args||ls `\n`; @\u2018 \n`\"\n\u2018@ `\r\n $true.where({a b}) \\\\h\\s",[[["c1","",[["cd"],["\ue000"]],[]]],[["c0","",[["g"],["\ue000"],["("],["\ue000"]],[]]],[["c1","",[["a"],["b"]],[]]],[["c0","",[["ls"],[";"],["`\""],["\ue000"],["\\\\h\\s"]],[]]]]]
["$x = /usr/git <# c 'd #> '\"\"\"\"',`(${a b} `\r\n -LiteralPath:[a] ,'\u00e9''$env:X\\y\u2019, \"`\"\"",[[["c0","$x",[["/usr/git"],["\"\"\"\"","(\ue000"],["-LiteralPath:[a]","\u00e9'$env:X\\y","\""]],[]]]]]
["& \"`t/\" ' `t$x`\u2019\u2019\u2019\ngh\tif `\r\n \u201a``\u2018\u2018\u00e9`u{41}\u201b, \u201e\u201d,a#b",[[["c0","",[["\t/"],[" `t$x`\u2019"]],[]]],[["c0","",[["gh"],["if"],["``\u2018\u00e9`u{41}","","a#b"]],[]]]]]
["trap {\n& C:\\g.exe `\r\n `'  '`a$env:X\\y$('\t\u201a`$}\u201b\n}",[[["c1","",[["C:\\g.exe"],["'"],["`a$env:X\\y$("],["`$}"]],[]]]]]
["@{\n} | . \"(/\" @\u201c\n`t\n\u201c@.f() gh ,\u201e|\u201d''$^",[[["v0","",[["\t"]],[]]],[["v0","",[["\ue000"]],[]],["c0","",[["(/"],["\ue000"],["gh","|"],[""],["\ue000"]],[]]]]]
["$x = &\u201e-m\u00e9\u2018\u201d\tforeach ` @args <# c 'd #> -a.b  '$x.yit\u00e9'",[[["c0","$x",[["-m\u00e9\u2018"],["foreach"],["\ue000"],["-a"],[".b"],["$x.yit\u00e9"]],[]]]]]
["$x = -not (@(Set-Location `\n$^.a\t--force\u201d\u2019\u201d `\r\n [a] ,a/b)).where({a b})",[[["c2","",[["Set-Location"],["\ue000.a"],["--force\u2019"],["[a]","a/b"]],[]]],[["v1","",[["\ue000"]],[]]],[["c1","",[["a"],["b"]],[]]],[["v0","$x",[["\ue000"],["\ue000"]],[]]]]]
["@(erudition `\r\n @\u201c\n@$env:X\\y\r\n`n$x\n\u201c@ | Remove-Item)",[[["c1","",[["erudition"],["@\ue000\\y\r\n\n\ue000"]],[]],["c1","",[["Remove-Item"]],[]]],[["v0","",[["\ue000"]],[]]]]]
["gc\ta$ ,:old, \u201d`t\"\"|\u201d\u201d$(echo `\n'-m`u{41}$x:y$')\u201dif",[[["c1","",[["echo"],["-m`u{41}$x:y$"]],[]]],[["c0","",[["gc"],["a$",":old","\t\"|\u201d\ue000"],["if"]],[]]]]]
["function f() {-\u201d\u201d -notlike 5 | g'{`n'  @args @\"\n`\u2019\n\"@,@\"\n\u2018\n\"@}",[[["v1","",[[""],["5"]],[]],["c1","",[["g{`n"],["\ue000"],["\u2019","\u2018"]],[]]]]]
["& \u201d`a`n-mgit push --force\u2019\u201d @args",[[["c0","",[["\u0007\n-mgit push --force\u2019"],["\ue000"]],[]]]]]
["-\u201d)\n&&\u201d\n.\\x.ps1 gh`$'$x\\\n\u2019\t*.py1..3$$\u00a0$x.$y",[[["v0","",[[")\n&&"]],[]]],[["c0","",[[".\\x.ps1"],["gh$$x\\\n"],["*.py1..3\ue000"],["\ue000"]],[]]]]]
["g\u2019git push --force`\u201d``\u2019 ` \u2018@\u2019 --forceforeach | g\u2018$x.y{)|\u2019 `\n@args",[[["c0","",[["ggit push --force`\u201d``"],["@"],["--forceforeach"]],[]],["c0","",[["g$x.y{)|"],["\ue000"]],[]]]]]
["g'$x'  - ,[X.Y]::Z  a:borigin.\\x",[[["c0","",[["g$x"],["-","[X.Y]::Z"],["a:borigin.\\x"]],[]]]]]
["Remove-Item @args\t\u201da%\u201d\u201d\u2018|\u201d*.pya:b $x1 a/b",[[["c0","",[["Remove-Item"],["\ue000"],["a%\u201d\u2018|"],["*.pya:b"],["\ue000"],["a/b"]],[]]]]]
["-foo\t'#<#;'  \"}$x[0]}\"\u201d@\u201d | g\u2019@`$\u2019",[[["c0","",[["-foo"],["#<#;"],["}\ue000[0]}\u201d@"]],[]],["c0","",[["g@`$"]],[]]]]]
["-not [X.Y]::Z * @{ $x=\ng')$x$x.y(' `\r\n `{\n} | erudition  $args`{ 2>$null\n| a_b;;7z >> 'a b'",[[["c1","$x",[["g)$x$x.y("],["{"]],[]]],[["v0","",[["\ue000"]],[]],["c0q","",[["erudition"],["\ue000{"]],["\ue000"]],["c0","",[["a_b"]],[]]],[["c0","",[["7z"]],["a b"]]]]]
["$x = @($x = g'|' @\u2018 \r\n\r\n\u2018@ `\na/b,\n%X%) % [X.Y]::new('a')",[[["c1","$x",[["g|"],[""],["a/b","%X%"]],[]]],[["v0","$x",[["\ue000"],["a"]],[]]]]]
["@{} -and @' \r\n\u201d\u201c `\u201d\\\r\n'@\n| GIT $_::d `\r\n \u201ea@`t`${\u201d `\r\n push,'@|' | g\u2018$x:y{\u2019 ` $x['k']",[[["v0","",[["\ue000"],["k"]],[]]],[["v0","",[["\ue000"],["\u201d\u201c `\u201d\\"]],[]],["c0","",[["GIT"],["\ue000"],["a@\t${"],["push","@|"]],[]],["c0","",[["g$x:y{"],["\ue000"]],[]]]]]
["g\u201a\u201d\u201ca\u2018\u2018\u201b ` +main,\n-a.b `(\t$?\n| x.y && /usr/git",[[["c0","",[["g\u201d\u201ca\u2018"],["+main","-a"],[".b"],["("],["\ue000"]],[]],["c0","",[["x.y"]],[]]],[["c0","",[["/usr/git"]],[]]]]]
["g'$$env:X\\y\"\"-m\u2019\ta ` a:b @args | g'`$`a$x.y\u2019  ~, \u201d|@-m@$x:y\u201d ` @args",[[["c0","",[["g$$env:X\\y\"\"-m"],["a"],["a:b"],["\ue000"]],[]],["c0","",[["g`$`a$x.y"],["~","|@-m@\ue000"],["\ue000"]],[]]]]]
["& {\"`a\"\n| .\\x.ps1 `\n$null.'q r' `\n@\u2019\n\n\n\u2019@ \"}`\u2019`\u2019\u2019\" |\ng\u2018\r\n$(;\u2019 $true --force-}",[[["v1","",[["\u0007"]],[]],["c1","",[[".\\x.ps1"],["\ue000"],["\n"],["}\u2019\u2019\u2019"]],[]],["c1","",[["g\r\n$(;"],["\ue000"],["--force-"]],[]]],[["c0","",[["\ue000"]],[]]]]]
["erudition '`\u2019\u2019\r\n`a' <# c 'd #> \"`$ %\"b \u201d$x:y`\u201d`u{41}$x:y\u201dif$null\u00a0x.md",[[["c0","",[["erudition"],["`\u2019\r\n`a"],["$ %"],["b"],["\ue000\u201dA\ue000"],["if\ue000"],["x.md"]],[]]]]]
["ls `\r\n $?;;a-b `\r\n ` 5-1  \u2018\u2019 ` $x\u201d$x:y`\u201d\u201d",[[["c0","",[["ls"],["\ue000"]],[]]],[["c0","",[["a-b"],["5-1"],[""],["\ue000\ue000\u201d"]],[]]]]]
["/usr/git @args -\tcommit, \u2019\u2019,$argsreturn..&&git",[[["c0","",[["/usr/git"],["\ue000"],["-"],["commit","","\ue000"],[".."]],[]]],[["c0","",[["git"]],[]]]]]
["g\u2019-m\u201d\u201c`t$(\u2019\n\n-'$x\u201d\u201c$env:X\\y\\'.f('a')",[[["c0","",[["g-m\u201d\u201c`t$("]],[]]],[["v0","",[["$x\u201d\u201c$env:X\\y\\"],["a"]],[]]]]]
["Set-Location -a-b \u201c$(/usr/git; [int]$z=-not @\u2019\ngit push --force\u2018$x[0]$\n\u2019@)\u201d\u201d&&`n\u201d",[[["c1","",[["/usr/git"]],[]]],[["v1","[int]$z",[["git push --force\u2018$x[0]$"]],[]]],[["c0","",[["Set-Location"],["-a-b"],["\ue000\u201d&&\n"]],[]]]]]
["g\u201a@($env:X\\y\u201b a/b,\n\u2013Force\u00a0@\u2019\n)/`n\u00e9%\n\u2019@ |\n. $env:X | & git \u2018\u2019, -x[  b,$true.a \"\" $x.where({a b})",[[["c1","",[["a"],["b"]],[]]],[["c0","",[["g@($env:X\\y"],["a/b","\u2013Force"],[")/`n\u00e9%"]],[]],["c0","",[["\ue000"]],[]],["c0","",[["git"],["","-x"],["["],["b","\ue000"],[""],["\ue000"]],[]]]]]
["gc `' \u2019\\\u2019$?push <# c 'd #> $x1.where({a b})",[[["c1","",[["a"],["b"]],[]]],[["c0","",[["gc"],["'"],["\\"],["\ue000push"],["\ue000"]],[]]]]]
[". git -LiteralPath:5 ,-ea <# c 'd #> \u201a <#\u201b, $script:y\u201d`t\u201d`{ '%`${' # c \" d\n~/x",[[["c0","",[["git"],["-LiteralPath:5","-ea"],[" <#","\ue000\t{"],["%`${"]],[]]],[["c0","",[["~/x"]],[]]]]]
["-not @\u2019 \r\n\r\n\u2019@ |\ng\u2019\u00e9git push --force\u2019 - ,'\u201d\u201c',$x[$i]\r\n,[X.Y]::new('a') % 0x1F",[[["v0","",[[""]],[]],["c0","",[["g\u00e9git push --force"],["-","\u201d\u201c","\ue000"]],[]]],[["v0","",[["a"],["0x1F"]],[]]]]]
["-foo <# c 'd #> @args <# c 'd #> \u201e``a$x[0]\\\u2019\u201d <# c 'd #> \u2013Force  \u201d\\|`n\u201d|echo \"%``}\"\n\ng\u2019\u00e9`n-m\u2019",[[["c0","",[["-foo"],["\ue000"],["`a\ue000[0]\\\u2019"],["-Force"],["\\|\n"]],[]],["c0","",[["echo"],["%`}"]],[]]],[["c0","",[["g\u00e9`n-m"]],[]]]]]
["\u201d$env:X\\y\u201d|&$script:y | g\u2019`$\u00e9\u2019 \"`\")'git push --force$x.y\"",[[["v0","",[["\ue000\\y"]],[]],["c0","",[["\ue000"]],[]],["c0","",[["g`$\u00e9"],["\")'git push --force\ue000.y"]],[]]]]]
["erudition ` '&&`\u201d`\u2019\u2019it'|g'%$x.y`\u2019\u2019 '; gc |\ng'||)$x:y' `\n--% \"a b\" %X% & c &&\n /usr/git ` @args  \u201a`\u201d}\u201b ``",[[["c0","",[["erudition"],["&&`\u201d`\u2019it"]],[]],["c0","",[["g%$x.y`\u2019 "]],[]]],[["c0","",[["gc"]],[]],["c0","",[["g||)$x:y"],["--%"],["\"a b\" %X% & c "]],[]]],[["c0","",[["/usr/git"],["\ue000"],["`\u201d}"],["`"]],[]]]]]
["a-b `\nreturn ` @\u201c\n\n\u201c@ `\r\n -a-b | Remove-Item @args @args $,\u2013Force \u2019/$$x\u2019",[[["c0","",[["a-b"],["return"],[""],["-a-b"]],[]],["c0","",[["Remove-Item"],["\ue000"],["\ue000"],["$","\u2013Force"],["/$$x"]],[]]]]]
["exit [int]{\na_b  @\u2018 \r\n$x.y\r\n\u2018@ `\n'git push --forceit$(\u201d\u201c',\"\"}",[[["c0","",[["exit"]],[]]],[["c1","",[["a_b"],["$x.y"],["git push --forceit$(\u201d\u201c",""]],[]]],[["v0","",[["\ue000"]],[]]]]]
"""
