"""Which words of a command an output redirect writes to (v20 ticket 01).
What the words are is held by `guard`'s tests."""

from __future__ import annotations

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
