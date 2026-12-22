"""Reads a Bash command into the words a shell would see, for `guard`.

`read(command)` gives one `Pipeline` per pipeline, those run inside `$(…)`,
backticks and `<(…)` included, or None when the command can't be read (an
unbalanced quote or parenthesis, a heredoc with no end). A quoted heredoc
body and a comment are text, so they give no words. Nothing is expanded: a
`$` or a backtick the shell would act on becomes `LIVE` in the word, so a
caller can tell `'$D'` from `"$D"`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

LIVE = "\ue000"
"""Stands for a part of a word only the shell knows: a variable, a command's
output."""

_HEREDOC = re.compile(r"<<(-?)[ \t]*")
_WORD_END = " \t\n;&|<>()"
_PLAIN = re.compile(r"[\w./=,:+%@~-]+")
_PLAIN_IN_QUOTES = re.compile(r'[^"\\$`]+')


@dataclass
class Command:
    """One simple command: its words (redirect targets too), which of them,
    by position, an output redirect writes to, the text fed to it by heredocs
    and here-strings, and the pipelines its words run."""

    words: list[str] = field(default_factory=list)
    written: list[int] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    inner: list[Pipeline] = field(default_factory=list)


@dataclass
class Pipeline:
    commands: list[Command] = field(default_factory=lambda: [Command()])

    def walk(self) -> Iterator[Pipeline]:
        yield self
        for command in self.commands:
            for pipeline in command.inner:
                yield from pipeline.walk()


class _UnreadableError(Exception):
    pass


def read(command: str) -> list[Pipeline] | None:
    """Every pipeline of `command`, nested ones after the one that runs them;
    None when it can't be read."""
    try:
        top = _Reader(command).commands(closing="")
    except (_UnreadableError, RecursionError):
        return None
    return [p for pipeline in top for p in pipeline.walk()]


@dataclass
class _Heredoc:
    command: Command
    delimiter: str
    quoted: bool
    tabs: bool


class _Reader:
    def __init__(self, text: str) -> None:
        self.text = text.replace(LIVE, "?").replace("\r\n", "\n")
        self.at = 0
        self.heredocs: list[_Heredoc] = []

    def _peek(self, length: int = 1) -> str:
        return self.text[self.at : self.at + length]

    def _take(self) -> str:
        if self.at >= len(self.text):
            raise _UnreadableError
        self.at += 1
        return self.text[self.at - 1]

    def _until(self, end: str) -> str:
        stop = self.text.find(end, self.at)
        if stop < 0:
            raise _UnreadableError
        found, self.at = self.text[self.at : stop], stop + len(end)
        return found

    def commands(self, closing: str) -> list[Pipeline]:
        """The pipelines up to the unquoted `closing`, or to the end when it
        is empty."""
        done = [Pipeline()]
        word: str | None = None
        groups = 0
        writes = False

        while True:
            here = self._peek()
            current = done[-1].commands[-1]
            if word is not None and (not here or here in _WORD_END) and self._peek(2) not in ("<(", ">("):
                if writes:
                    current.written.append(len(current.words))
                current.words.append(word)
                word, writes = None, False
            if not here:
                if closing or groups or self.heredocs:
                    raise _UnreadableError
                return done
            if here == closing and not groups:
                self.at += 1
                return done
            if here in " \t":
                self.at += 1
            elif here == "#" and word is None:
                stop = self.text.find("\n", self.at)
                self.at = len(self.text) if stop < 0 else stop
            elif here == "\n":
                self.at += 1
                self._heredoc_bodies()
                done.append(Pipeline())
            elif self._peek(2) in ("<(", ">("):
                self.at += 2
                current.inner += self.commands(")")
                word = (word or "") + LIVE
            elif self._peek(3) == "<<<":
                self.at += 3
                current.texts.append(self._here_string(current))
            elif self._peek(2) == "<<":
                self._heredoc(current)
            elif here in "<>":
                writes = here == ">"
                self.at += 1
                if self._peek() in ("&", "|", ">"):
                    self.at += 1
            elif here in "()":
                self.at += 1
                groups += 1 if here == "(" else -1
                if groups < 0:
                    raise _UnreadableError
            elif here in ";&|":
                self._operator(done)
            else:
                word = (word or "") + self._piece(current)

    def _operator(self, done: list[Pipeline]) -> None:
        char = self._take()
        following = self._peek()
        if char == "&" and following == ">":
            return
        if following and following in ";&|":
            self.at += 1
        if char == "|" and following != "|":
            done[-1].commands.append(Command())
        else:
            done.append(Pipeline())

    def _here_string(self, command: Command) -> str:
        while self._peek() in (" ", "\t"):
            self.at += 1
        found = ""
        while self._peek() and self._peek() not in _WORD_END:
            found += self._piece(command)
        return found

    def _piece(self, command: Command) -> str:
        """The next run of plain characters, quoted string, expansion or other
        character of a word."""
        if plain := _PLAIN.match(self.text, self.at):
            self.at = plain.end()
            return plain.group()
        char = self._take()
        if char == "\\":
            escaped = self._take()
            return "" if escaped == "\n" else escaped
        if char == "'":
            return self._until("'")
        if char == '"':
            return self._double_quoted(command)
        if char == "$" and self._peek() == "'":
            self.at += 1
            return self._ansi_quoted()
        if char == "$" and self._peek() == '"':
            return ""
        return self._expansion(char, command)

    def _ansi_quoted(self) -> str:
        found = ""
        while (char := self._take()) != "'":
            if char == "\\":
                self._take()
                char = LIVE
            found += char
        return found

    def _double_quoted(self, command: Command) -> str:
        found = ""
        while True:
            if plain := _PLAIN_IN_QUOTES.match(self.text, self.at):
                self.at = plain.end()
                found += plain.group()
            if (char := self._take()) == '"':
                return found
            following = self._peek()
            if char == "\\" and following and following in '"\\$`\n':
                self.at += 1
                found += "" if following == "\n" else following
            else:
                found += self._expansion(char, command)

    def _expansion(self, char: str, command: Command) -> str:
        if char == "$" and self._peek() == "(":
            arithmetic = self._peek(2) == "(("
            self.at += 2 if arithmetic else 1
            command.inner += self.commands(")")
            if arithmetic and self._peek() == ")":
                self.at += 1
            return LIVE
        if char == "`":
            unescaped = re.sub(r"\\([`$\\])", r"\1", self._until("`"))
            command.inner += _Reader(unescaped).commands(closing="")
            return LIVE
        return LIVE if char == "$" else char

    def _heredoc(self, command: Command) -> None:
        match = _HEREDOC.match(self.text, self.at)
        assert match is not None
        self.at = match.end()
        start, delimiter = self.at, ""
        while self._peek() and self._peek() not in _WORD_END:
            char = self._take()
            if char == "\\":
                delimiter += self._take()
            else:
                delimiter += self._until(char) if char in ("'", '"') else char
        quoted = self.text[start : self.at] != delimiter
        self.heredocs.append(_Heredoc(command, delimiter, quoted, bool(match.group(1))))

    def _heredoc_bodies(self) -> None:
        waiting, self.heredocs = self.heredocs, []
        for doc in waiting:
            lines: list[str] = []
            while True:
                if self.at >= len(self.text):
                    raise _UnreadableError
                stop = self.text.find("\n", self.at)
                stop = len(self.text) if stop < 0 else stop
                line, self.at = self.text[self.at : stop], min(stop + 1, len(self.text))
                if (line.lstrip("\t") if doc.tabs else line) == doc.delimiter:
                    break
                lines.append(line)
            body = "\n".join(lines)
            doc.command.texts.append(body)
            if not doc.quoted:
                _Reader(body)._run_what_a_body_runs(doc.command)

    def _run_what_a_body_runs(self, command: Command) -> None:
        while self._peek():
            char = self._take()
            if char == "\\":
                self.at += 1
            else:
                self._expansion(char, command)
