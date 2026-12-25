"""Which words of a command an output redirect writes to (v20 ticket 01).
What the words are is held by `guard`'s tests."""

from __future__ import annotations

import shlex

import pytest

from erudition import shellread


@pytest.mark.parametrize("command, words, written", [
    ("cat a.md > b.md", ["cat", "a.md", "b.md"], ["b.md"]),
    ("cat a.md>>b.md c.md", ["cat", "a.md", "b.md", "c.md"], ["b.md"]),
    ("> b.md cat a.md", ["b.md", "cat", "a.md"], ["b.md"]),
    ("cat x > x", ["cat", "x", "x"], ["x"]),
    ("cat a.md 2>/dev/null >| b.md", ["cat", "a.md", "2", "/dev/null", "b.md"], ["/dev/null", "b.md"]),
    ("cat a.md &> b.md", ["cat", "a.md", "b.md"], ["b.md"]),
    ("cat < a.md", ["cat", "a.md"], []),
    ("cat <> a.md", ["cat", "a.md"], []),
    ("cat > 'my b.md' <<'EOF'\n> c.md\nEOF", ["cat", "my b.md"], ["my b.md"]),
])
def test_the_words_a_redirect_writes_to_are_marked(command, words, written):
    first = shellread.read(command)[0].commands[0]
    assert first.words == words
    assert [first.words[at] for at in first.written] == written


def test_what_a_quoted_word_runs_is_read():
    outer, first, second = shellread.read('echo "a `git push` b.md $(rm x) \\`c\\`"')
    assert outer.commands[0].words == ["echo", f"a {shellread.LIVE} b.md {shellread.LIVE} `c`"]
    assert [first.commands[0].words, second.commands[0].words] == [["git", "push"], ["rm", "x"]]


def test_the_mark_is_on_the_redirects_word_and_not_on_an_equal_one():
    (pipeline,) = shellread.read("grep x a.md > x")
    assert pipeline.commands[0].written == [3]


def test_a_redirect_ends_with_its_own_command():
    pipelines = shellread.read("cat a.md > b.md; cat c.md | cat d.md")
    assert [command.written for pipeline in pipelines for command in pipeline.commands] == [[2], [], []]


# --- as bash reads it, with the code a command hands to a shell (v21/28) ----------------------

V = shellread.LIVE


def _said(command: str) -> list[list[str]]:
    """The words, redirects left out, of every command that `scripts` finds, deepest last."""
    return [found.args for script in shellread.scripts(command) for inner in script.within() for pipeline in inner.walk()
            for found in pipeline.commands if found.args]


@pytest.mark.parametrize("command, words", [
    ("for f do cat x; done", [["for", "f"], ["do", "cat", "x"], ["done"]]), ("for ((i=0;i<1;i++)) do cat x; done", [["for"], ["do", "cat", "x"], ["done"]]),
    ("select f do cat x; done", [["select", "f"], ["do", "cat", "x"], ["done"]]), ("if true; then for f do cat x; done; fi", [["if", "true"], ["then", "for", "f"], ["do", "cat", "x"], ["done"], ["fi"]]),
    # as zsh takes it too
    ("for a b do cat x; done", [["for", "a", "b"], ["do", "cat", "x"], ["done"]]), ("for f { cat x; }", [["for", "f"], ["{", "cat", "x"], ["}"]]), ("for f (a b) cat x", [["for", "f", "a", "b"], ["cat", "x"]]),
    # words like any other
    ("for f in a do b; do cat x; done", [["for", "f", "in", "a", "do", "b"], ["do", "cat", "x"], ["done"]]), ("echo wait for f do x", [["echo", "wait", "for", "f", "do", "x"]]),
])
def test_a_loop_that_names_no_list_ends_where_its_commands_begin(command, words):
    assert _said(command) == words


def _unread(command: str) -> list[str]:
    return [inner.unread for script in shellread.scripts(command) for inner in script.within() if inner.unread]


@pytest.mark.parametrize("command, words", [
    ("a 'b'\\''c' \"d\"'e f'", ["a", "b'c", "de f"]),
    ("a \\\n b\\\nc", ["a", "bc"]),
    ("a \"b\\\nc\" 'd\\\ne'", ["a", "bc", "d\\\ne"]),
    ('a "b\\"c" "\\$d" "\\x"', ["a", 'b"c', "$d", "\\x"]),
    ("a $'b\\'c\\x41\\n'", ["a", "b'cA\n"]),
    ("a $'\\$b \\\\$c\\\nd'", ["a", "\\$b \\$c\\\nd"]),
    ("a $b.c \"$d\"e k$ $.l", ["a", f"{V}.c", f"{V}e", "k$", "$.l"]),
    ("a 2>&1 >b <c --d 3>>e &>f g", ["a", "--d", "g"]),
    ("a > b 2 c", ["a", "2", "c"]),
    ("a $'b\\0c'd $'\\0'", ["a", "bd", ""]),
    ("a $((1<<2)) $((16#ff))", ["a", V, V]),
    ("a <<E\\\nF\nx\nEF", ["a"]),
])
def test_a_word_is_composed_from_its_pieces(command, words):
    assert _said(command) == [words]


@pytest.mark.parametrize("command, words", [
    ("a # b \\\nc", [["a"], ["c"]]),
    ("a \\\\\nb", [["a", "\\"], ["b"]]),
    ("a <<'E'\nx \\\nE\nb", [["a"], ["b"]]),
    ("a <<E\nx \\\nE\nE\nb", [["a"], ["b"]]),
    ("a <<-E\n\tx\n\tE\nb", [["a"], ["b"]]),
    ("a <<E\nx", [["a"]]),
    ("case a in b) c d;; (e) f;; esac; g", [["case", "a", "in", "b"], ["c", "d"], ["e"], ["f"], ["esac"], ["g"]]),
    ("case a in b) (c d) | e;; esac", [["case", "a", "in", "b"], ["c", "d"], ["e"], ["esac"]]),
    ("a() { b c; }; d", [["a"], ["{", "b", "c"], ["}"], ["d"]]),
    ('a "$(case b in b) c;; esac)" d', [["a", V, "d"], ["case", "b", "in", "b"], ["c"], ["esac"]]),
    ("((1<<2)); a", [["a"]]),
    ("a $((b c) )", [["a", V], ["b", "c"]]),
    ('a "$(c d)" `e`', [["a", V, V], ["c", "d"], ["e"]]),
    ("a `b \\`c d\\` e` f; g", [["a", V, "f"], ["b", V, "e"], ["c", "d"], ["g"]]),
    ('a "`b \\\\\\`c \\\\\\`d`"', [["a", V], ["b", "`c", "`d"]]),
    ('a "`b \\"c d\\"`"', [["a", V], ["b", "c d"]]),
    ("a ${b:-c d}e", [["a", f"{V}e"], ["b", "c", "d"]]),
    ("a \"${b:-it's}\" c", [["a", V, "c"], ["b", "it's"]]),
    ('a "${b:-$(c d)}"', [["a", V], ["c", "d"], ["b", "$(c", "d)"]]),
])
def test_commands_are_told_apart(command, words):
    assert _said(command) == words


@pytest.mark.parametrize("command", [
    "bash -c 'a '\\''b c'\\'''", "bash -c 'a '\"'\"'b c'\"'\"''", 'sh -c "a \'b c\'"', "sh -c 'a \"b c\"'", "bash -lc 'a \"b c\"'",
    "zsh -eo pipefail -c 'a \"b c\"'", "dash -c -e 'a \"b c\"'", "bash --rcfile x -c 'a \"b c\"'", "/bin/bash -c 'a \"b c\"'",
    "env X=/bin/sh bash -c 'a \"b c\"'", "sudo -u me sh -c 'a \"b c\"'", "eval 'a \"b c\"'", "eval a \"'b c'\"", "eval a '\"b' 'c\"'",
    "bash <<'E'\na \"b c\"\nE", "bash <<E\na \"b c\"\nE", "bash -s <<-'E'\n\ta \"b c\"\n\tE", "bash <<< 'a \"b c\"'",
    "echo 'a \"b c\"' | sh", "( echo 'a \"b c\"' | sh\n)", "env -iS 'a \"b c\"'", "printf 'a \"b c\"\\n' | bash", "echo 'a \"b c\"' |\n sudo bash", "cat <<'E' | sh\na \"b c\"\nE",
    "env -S 'a \"b c\"'", "env -S'a \"b c\"'", "env -u X --split-string='a \"b c\"'", "env -S a 'b c'",
    "tmux new -d 'a \"b c\"'", "screen -dm bash -c 'a \"b c\"'", "xargs sh -c 'a \"b c\"'", "echo 'a \"b c\"' | xargs -I{} sh -c {}",
    "bash -c 'bash -c \"a '\\''b c'\\''\"'", "x=\"$(bash -c 'a \"b c\"')\"", "bash -c 'a \\\n \"b c\"'",
    "bash <<-'E'\n\tx <<F\n\ty\n\tF\n\ta \"b c\"\n\tE", "bash <<'E'\n# x \\\na \"b c\"\nE", "bash -c '# x \\\na \"b c\"'",
    "echo 'a \"b c\"' | cat | sh", "echo 'a \"b c\"' | cat - | cat | bash -s", "cat <<'E' | cat | sh\na \"b c\"\nE", "cat <<< 'a \"b c\"' | sh",
    "echo 'a \"b c\"' | cat | xargs -I{} sh -c {}", "xargs -0 sh -c <<< 'a \"b c\"'", "printf 'a \"b c\"%s\\n' | sh",
    "f(){ sh <<'E'\na \"b c\"\nE\n}; f", "f ( ) (sh <<< 'a \"b c\"')", "f()\n{ echo 'a \"b c\"' | sh; }", "function f { sh <<< 'a \"b c\"'; }",
    "case x in(x)sh <<'E'\na \"b c\"\nE\nesac", "case x in y) z;; (w|x) sh <<< 'a \"b c\"';; esac", "case x in y) z;&\n(x) sh <<< 'a \"b c\"';; esac",
    "case x in y) z;;& (x) sh <<< 'a \"b c\"';; esac", "coproc sh <<< 'a \"b c\"'", "bash -c \"x \\\\\r\na 'b c'\"",
])
def test_code_for_a_shell_is_read_as_commands(command):
    assert ["a", "b c"] in [words[words[0] == "env" :] for words in _said(command)]
    assert _unread(command) == []


def test_what_a_pipe_gives_xargs_is_added_to_its_words():
    assert ["a", "b", "c"] in _said("echo b c | xargs a")


@pytest.mark.parametrize("command", [
    "bash script.sh <<E\na b\nE", "cat x | grep sh", "while read -r x; do c \"$x\"; done <<'E'\na b\nE", "echo 'a b' | { cat; }; c", "git log | xargs a", "cat <<'E'\na b\nE", "echo 'bash -c \"a b\"'",
])
def test_what_no_shell_runs_is_no_code(command):
    assert ["a", "b"] not in _said(command)
    assert _unread(command) == []


@pytest.mark.parametrize("command", [
    'bash -c "a $B"', 'bash -c "$B; a"', 'bash $B -c "a $C"', "bash -c 'a '\"$B\"", "eval \"$(a)\"", "sh -c 'a", "bash -c 'a \"b'", "a $(b", "bash -c 'a \"$@\"' _ b",
    "bash <<E\na $B\nE", "a | sed s/x/y/ | sh", "{ echo a; echo b; } | sh", "(echo a; echo b) | sh", "((echo a; echo b) | sh)", "printf '%s %s' a b | sh", "bash <<< \"a $B\"",
    'tmux new "a $B"', "env -S \"a $B\"", "sh -c \"a '\\\"$B\\\"'\"$C", 'b "$\\\n(a)"', "b $(\\\n(1<<2))\na",
    "a | cat | sh", "echo a | tee x | sh", "echo a | command cat | sh", "echo a | cat x - | sh", "(echo a) | cat | sh", "echo a | { cat; } | sh", "echo a | (cat) | cat | sh",
])
def test_code_that_isnt_literal_or_doesnt_close_is_told(command):
    (told, *_) = _unread(command)
    assert "a" in told


@pytest.mark.parametrize("command", [
    "{ sh; } <<'E'\na b\nE", "{ cd x; sh -s; c; } <<< 'a b'", "(sh; c) <<< 'a b'", "{ cat | sh; } <<< 'a b'", "{ sed s/x/y/ | sh; } <<< 'a b'",
    "if c; then sh; fi <<< 'a b'", "while read -r x; do eval \"$x\"; done <<'E'\na b\nE", "echo 'a b' | { cd x; sh; }", "echo 'a b' | (cd x; sh)",
    "echo 'a b' | while read -r x; do eval \"$x\"; done", "echo 'a b' | cat | for i in 1; do sh; done", "bash -c '{ sh; } <<< \"a b\"'",
])
def test_what_a_group_with_a_shell_is_fed_is_read_and_counts_as_unread(command):
    """Which of the group's commands gets it, and what the ones before leave of it, isn't told."""
    assert ["a", "b"] in _said(command) and "a b" in "".join(_unread(command))


def test_what_a_group_with_a_shell_is_fed_by_a_program_is_told_by_the_literals_before_it():
    assert _unread("echo 'a b' | tee x | { c; sh; }") == ["a b"]
    assert _unread("a b | tee x | { c; sh; }") == []


def _nested(levels: int) -> str:
    command = "a b"
    for _ in range(levels):
        command = f"bash -c {shlex.quote(command)}"
    return command


def test_code_is_read_three_levels_deep():
    assert ["a", "b"] in _said(_nested(3)) and _unread(_nested(3)) == []
    assert ["a", "b"] not in _said(_nested(4)) and len(_unread(_nested(4))) == 1


def test_a_backslash_before_a_windows_line_break_is_read_both_ways():
    """Bash on a Mac escapes the return and runs the next line; a shell that drops returns joins the two."""
    found = _said("a \\\r\nb c")
    assert ["a", "b", "c"] in found and ["b", "c"] in found
    assert _said("a\r\nb c") == [["a"], ["b", "c"]]


def test_what_joins_two_commands_is_told():
    (script,) = shellread.scripts("a && \n b || (c; d) | e & f")
    assert [p.joiner for p in script.pipelines if p.commands[0].args] == ["", "&&", "||", ";", "&"]
    assert [found.args[0] for p in script.pipelines for found in p.commands if found.grouped] == ["c", "d"]


def test_a_program_is_told_from_an_argument():
    for words in ("x", "env A=1 x", "sudo -u me x", "timeout 5 nohup x", "then x", "uv run --with y x", "python3 -m x"):
        args = words.split()
        assert shellread.program_at(args) >= len(args) - 1, words
    assert shellread.program_at(["env", "grep", "-r", "x"]) == 1 and shellread.program_at(["echo", "x"]) == 0
