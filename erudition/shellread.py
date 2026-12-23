"""Reads a Bash command into the words a shell would see, for `guard`.

`read(command)` gives one `Pipeline` per pipeline, those run inside `$(…)`,
backticks and `<(…)` included, or None when the command can't be read (an
unbalanced quote or parenthesis, a heredoc with no end). A quoted heredoc
body and a comment are text, so they give no words. Nothing is expanded: a
`$` or a backtick the shell would act on becomes `LIVE` in the word, so a
caller can tell `'$D'` from `"$D"`.

`scripts(command)` is the same reader, closer to bash (`case`, arithmetic,
`${…}`, `$'…'`, joined lines). Code that a command hands to a shell (`bash -c`,
`eval`, a heredoc or a literal piped into one, `env -S`, `xargs`, `tmux`) is
composed and read again, three levels deep; what can't be taken literally is
in `Script.unread`.

`judging()` bounds a judgement: every loop whose length the command decides
calls `step`, every question to git is `asked`.
"""

from __future__ import annotations

import re
import shlex
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache

LIVE = "\ue000"
"""Stands for a part of a word only the shell knows: a variable, a command's
output."""

SECONDS = 0.6
_QUESTION_COSTS = 0.02
_LONGEST_WAIT = 12.0

_HEREDOC = re.compile(r"<<(-?)[ \t]*")
_WORD_END = " \t\n;&|<>()"
_PLAIN = re.compile(r"[\w./=,:+%@~-]+")
_PLAIN_IN_QUOTES = re.compile(r'[^"\\$`]+')
_VARIABLE = re.compile(r"[A-Za-z_]\w*|[0-9@*#?$!-]|\\\n")
_SPACE = re.compile(r"\s")
_SPLIT_TOKEN = re.compile(r"\$\\\n|([()<])(?:\\\n)+\1")
_DEEPEST = 3
_SHELL = re.compile(r"(?:ba|z|da|k|a)?sh")
TAKES_CODE = re.compile(rf"{_SHELL.pattern}|eval|env|tmux|screen|xargs")
_SPLIT_STRING = re.compile(r"-[A-Za-z0]*S(.*)|--split-string(?:=(.*))?", re.DOTALL)
_KEYWORDS = frozenset("{ ! if then elif else while until do time".split())
_CLOSES_A_GROUP = frozenset("} done fi esac".split())
_STARTERS = _KEYWORDS | frozenset(
    "env sudo doas command builtin exec nohup nice timeout stdbuf setsid xargs uv uvx pipx tool run python".split())
_BEFORE_A_PROGRAM = re.compile(r"-.*|\w+\+?=.*|[\d.]+[smhd]?", re.DOTALL)


class TooMuchError(Exception):
    """A command that takes longer to judge than a judgement may."""


class _Limit:
    """What a judgement may still take, and git's answers. It counts processor
    time, so a busy machine refuses nothing, and the clock if git hangs."""

    def __init__(self) -> None:
        self.ends, self.latest = time.process_time() + SECONDS, time.monotonic() + _LONGEST_WAIT
        self.answers: dict = {}


_LIMIT: ContextVar[_Limit | None] = ContextVar("limit", default=None)


@contextmanager
def judging() -> Iterator[None]:
    """One judgement of a command. One inside another is a part of it."""
    token = _LIMIT.set(_LIMIT.get() or _Limit())
    try:
        yield
    finally:
        _LIMIT.reset(token)


def step(costs: float = 0) -> None:
    """Raises TooMuchError once the judgement's time is over."""
    if limit := _LIMIT.get():
        limit.ends -= costs
        if time.process_time() > limit.ends or time.monotonic() > limit.latest:
            raise TooMuchError("this command is too much to judge at once: split it into separate commands")


def asked(question: Callable, *about):
    """`question(*about)`, which may start git: asked once in a judgement."""
    answers = limit.answers if (limit := _LIMIT.get()) else {}
    if (question, *about) not in answers:
        step(_QUESTION_COSTS)
        answers[question, *about] = question(*about)
    return answers[question, *about]


@dataclass
class Command:
    """One simple command: its words (redirect targets too), which of them,
    by position, an output redirect writes to, the text fed to it by heredocs
    and here-strings, and the pipelines its words run. `scripts` adds which
    words a redirect takes, how many parentheses hold it, and what it hands
    to a shell."""

    words: list[str] = field(default_factory=list)
    written: list[int] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    inner: list[Pipeline] = field(default_factory=list)
    redirects: set[int] = field(default_factory=set)
    grouped: int = 0
    scripts: list[Script] = field(default_factory=list)

    @property
    def args(self) -> list[str]:
        return [word for at, word in enumerate(self.words) if at not in self.redirects]


@dataclass
class Pipeline:
    commands: list[Command] = field(default_factory=lambda: [Command()])
    joiner: str = ""

    def walk(self) -> Iterator[Pipeline]:
        yield self
        for command in self.commands:
            for pipeline in command.inner:
                yield from pipeline.walk()

    def said(self) -> str:
        """All its words and texts, those in `$(…)` too."""
        return " ".join(text for p in self.walk() for c in p.commands for text in (*c.words, *c.texts))


@dataclass
class Script:
    """What a shell runs when it is given a text: its pipelines, and in
    `unread` where the text comes from when they may not be all it runs."""

    pipelines: list[Pipeline]
    unread: str = ""

    def walk(self) -> Iterator[Pipeline]:
        """Its pipelines, those in `$(…)` too."""
        return (p for top in self.pipelines for p in top.walk())

    def within(self) -> Iterator[Script]:
        """It and every script that its commands hand to a shell."""
        yield self
        for command in (c for p in self.walk() for c in p.commands):
            for script in command.scripts:
                yield from script.within()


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


def commands(command: str) -> Iterator[Command]:
    """Every command of `scripts(command)`, at any depth."""
    return (c for whole in scripts(command) for script in whole.within() for p in script.walk() for c in p.commands)


@lru_cache(maxsize=1)
def scripts(command: str) -> list[Script]:
    """`command` as bash reads it: once, or twice when a backslash stands
    before a Windows line break, which joins two lines in one shell and ends
    the first in another."""
    return [_script(text, text, 0) for text in dict.fromkeys((command, command.replace("\\\r\n", "\n")))]


def _script(code: str, source: str, level: int) -> Script:
    try:
        script = Script(_Reader(code, as_bash=True).commands(closing="") if level <= _DEEPEST else [])
    except (_UnreadableError, RecursionError):
        return Script([], source)
    for pipeline in script.walk():
        for at, command in enumerate(pipeline.commands):
            command.scripts = list(_handed_over(pipeline, at, code, level + 1))
    script.unread = source if level > _DEEPEST or LIVE in code or _SPLIT_TOKEN.search(code) else ""
    return script


def _handed_over(pipeline: Pipeline, at: int, code: str, level: int) -> Iterator[Script]:
    """The scripts that the pipeline's command `at` gives to a shell."""
    args = pipeline.commands[at].args
    for n in (n for n, word in enumerate(args) if TAKES_CODE.fullmatch(program(word))):
        step()
        for text in _code_given_by(pipeline, at, args, n):
            first = pipeline.commands[0]
            whole = at and (first.grouped > pipeline.commands[at].grouped or not _CLOSES_A_GROUP.isdisjoint(first.args[:1]))
            source = code if whole else pipeline.said()
            yield Script([], source) if text is None else _script(text, source, level)


def _code_given_by(pipeline: Pipeline, at: int, args: list[str], n: int) -> Iterator[str | None]:
    """The code that word `n` of command `at` gives to a shell, None for one
    that a pipe brings and only the shell knows."""
    name, rest, own = program(args[n]), args[n + 1 :], pipeline.commands[at].texts
    piped = _printed_by(pipeline.commands[at - 1], pipeline.commands[at].grouped) if at and n <= program_at(args) else ""
    if _SHELL.fullmatch(name):
        inline, operands = _shell_options(rest)
        if inline:
            yield from (code + f" {LIVE}" * (len(operands) > 1 and "$" in code) for code in operands[:1])
        elif operands[:1] in ([], ["-"], ["/dev/stdin"]) or "-s" in rest:
            yield from (*own, *([] if piped == "" else [piped]))
    elif name == "eval":
        yield " ".join(rest)
    elif name == "env":
        for i, found in ((i, found) for i, word in enumerate(rest) if (found := _SPLIT_STRING.fullmatch(word))):
            words = [*filter(None, found.groups()), *rest[i + 1 :]]
            yield " ".join(["env", *words[:1], *map(shlex.quote, words[1:])])
            break
    elif name == "xargs":
        yield from (piped, shlex.join([*rest, *piped.split()])) if piped else ()
    else:
        yield from (word for word in rest if _SPACE.search(word))


def _printed_by(command: Command, depth: int) -> str | None:
    """What `command` prints, None when only the shell knows."""
    args = command.args
    if args == ["cat"]:
        return "".join(command.texts)
    if args[:1] not in (["echo"], ["printf"]) or command.grouped > depth:
        return None
    if args[0] == "echo" or "%" not in "".join(args[1:2]):
        return " ".join(args[1:]).replace("\\n", "\n")
    form = args[1].replace("\\n", "\n")
    return "".join(form.replace("%s", word) for word in args[2:]) if form.replace("%s", "", 1).find("%") < 0 else None


def _shell_options(rest: list[str]) -> tuple[bool, list[str]]:
    """Whether the words after a shell's name hold `-c`, and its operands."""
    at, inline = 0, False
    while at < len(rest) and rest[at] != "-" and (rest[at][:1] in ("-", "+") or (rest[at][:1] == LIVE and not inline)):
        option = rest[at]
        long = option.startswith("--")
        inline = inline or (option[0] == "-" and not long and "c" in option)
        at += 1 + (option in ("--rcfile", "--init-file") if long else option.count("o") + option.count("O"))
        if option == "--":
            break
    return inline, rest[at:]


def program(word: str) -> str:
    return word.replace("\\", "/").rpartition("/")[2].lower().removesuffix(".exe")


def program_at(args: list[str]) -> int:
    """Where the program stands that words which only start one (`env A=1`,
    `sudo -u me`, `uv run`, `then`) lead to."""
    return next((i for i, word in enumerate(args) if not (
        program(word).rstrip("0123456789.") in _STARTERS or _BEFORE_A_PROGRAM.fullmatch(word)
        or (i and args[i - 1][:1] == "-"))), len(args))


@dataclass
class _Heredoc:
    command: Command
    delimiter: str
    quoted: bool
    tabs: bool


class _Reader:
    """Reads `text`; `as_bash` for `scripts`, without for `read`."""

    def __init__(self, text: str, as_bash: bool = False) -> None:
        self.text = (text if as_bash else text.replace(LIVE, "?")).replace("\r\n", "\n")
        self.as_bash = as_bash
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
        groups = cases = 0
        writes = redirected = False

        while True:
            step()
            here = self._peek()
            current = done[-1].commands[-1]
            if word is not None and (not here or here in _WORD_END) and self._peek(2) not in ("<(", ">("):
                if writes:
                    current.written.append(len(current.words))
                if redirected or (here in ("<", ">") and word.isdigit()):
                    current.redirects.add(len(current.words))
                elif word in ("case", "esac") and _KEYWORDS.issuperset(current.words):
                    cases += 1 if word == "case" else -1
                current.grouped = max(current.grouped, groups)
                current.words.append(word)
                word, writes, redirected = None, False, False
            if not here:
                if closing or groups or (self.heredocs and not self.as_bash):
                    raise _UnreadableError
                self._heredoc_bodies()
                return done
            if self.as_bash and here == ")" and not groups and cases > 0:
                self.at += 1
                done.append(Pipeline(joiner=here))
                continue
            if here == closing and not groups:
                self.at += 1
                return done
            if here in " \t":
                self.at += 1
            elif self.as_bash and self._peek(2) == "\\\n":
                self.at += 2
            elif here == "#" and word is None:
                stop = self.text.find("\n", self.at)
                self.at = len(self.text) if stop < 0 else stop
            elif here == "\n":
                self.at += 1
                self._heredoc_bodies()
                if not self.as_bash or current.words or current.inner or current.texts:
                    done.append(Pipeline(joiner=here))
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
                writes, redirected = here == ">", True
                self.at += 1
                if self._peek() in ("&", "|", ">"):
                    self.at += 1
            elif self.as_bash and self._peek(2) == "((" and word is None and self._arithmetic(current):
                pass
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
            done.append(Pipeline(joiner=char * (1 + (following == char))))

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
        start = self.at
        while (char := self._take()) != "'":
            self.at += char == "\\"
        raw = self.text[start : self.at - 1]
        if not self.as_bash:
            return re.sub(r"\\.", LIVE, raw, flags=re.DOTALL)
        raw = re.sub(r"\\[\\'\"abfnrtvxuU0-7]|\\", lambda found: found.group().ljust(2, "\\"), raw)
        try:
            return raw.encode("latin-1", "backslashreplace").decode("unicode_escape").partition("\0")[0]
        except UnicodeDecodeError:
            return LIVE

    def _double_quoted(self, command: Command, closing: str = '"') -> str:
        """The text up to `closing` as the shell composes it. An unquoted
        heredoc's body is such a text without one."""
        found, escapes = "", '"\\$`\n' if closing else "\\$`"
        while closing or self._peek():
            if plain := _PLAIN_IN_QUOTES.match(self.text, self.at):
                self.at = plain.end()
                found += plain.group()
            elif (char := self._take()) == closing:
                return found
            elif char == "\\" and (following := self._peek()) and following in escapes:
                self.at += 1
                found += "" if following == "\n" else following
            else:
                found += self._expansion(char, command, in_quotes=True)
        return found

    def _arithmetic(self, command: Command) -> bool:
        """Reads the `((…))` that starts here, where `<<` and `#` mean
        something else, unless it is a subshell that starts with another."""
        start, depth = self.at, 1
        self.at += 2
        while depth:
            here = self._peek()
            if here in ("(", ")"):
                self.at += 1
                depth += 1 if here == "(" else -1
            else:
                self._piece(command)
        closed = self._peek() == ")"
        self.at = self.at + 1 if closed else start
        return closed

    def _braces(self, command: Command, in_quotes: bool) -> str:
        """What `${` opens is one part of a word; what it holds may be run."""
        self.at += 1
        start = self.at
        while (here := self._peek()) != "}":
            if in_quotes and here not in ('"', "\\", "$", "`"):
                self._take()
            else:
                self._piece(command)
        command.inner.append(Pipeline([Command(re.split(r"[\s:=+?-]+", self.text[start : self.at]))]))
        self.at += 1
        return LIVE

    def _expansion(self, char: str, command: Command, in_quotes: bool = False) -> str:
        if self.as_bash and char == "$" and self._peek() != "(":
            if self._peek() == "{":
                return self._braces(command, in_quotes)
            name = _VARIABLE.match(self.text, self.at)
            self.at = name.end() if name else self.at
            return LIVE if name else char
        if char == "$" and self._peek() == "(":
            arithmetic = self._peek(2) == "((" and not self.as_bash
            if self._peek(2) == "((" and self.as_bash and self._arithmetic(command):
                return LIVE
            self.at += 2 if arithmetic else 1
            command.inner += self.commands(")")
            if arithmetic and self._peek() == ")":
                self.at += 1
            return LIVE
        if char == "`":
            unescaped = re.sub(r"\\([`$\\])", r"\1", self._until("`"))
            command.inner += _Reader(unescaped, self.as_bash).commands(closing="")
            return LIVE
        return LIVE if char == "$" else char

    def _heredoc(self, command: Command) -> None:
        match = _HEREDOC.match(self.text, self.at)
        assert match is not None
        self.at = match.end()
        start, delimiter, joined = self.at, "", 0
        while self._peek() and self._peek() not in _WORD_END:
            char = self._take()
            if self.as_bash and char + self._peek() == "\\\n":
                self.at += 1
                joined += 2
            elif char == "\\":
                delimiter += self._take()
            else:
                delimiter += self._until(char) if char in ("'", '"') else char
        quoted = self.at - start - joined != len(delimiter)
        self.heredocs.append(_Heredoc(command, delimiter, quoted, bool(match.group(1))))

    def _heredoc_bodies(self) -> None:
        waiting, self.heredocs = self.heredocs, []
        for doc in waiting:
            lines: list[str] = []
            while True:
                if self.at >= len(self.text):
                    if self.as_bash:
                        break
                    raise _UnreadableError
                line = self._line(joined=self.as_bash and not doc.quoted)
                bare = line.lstrip("\t") if doc.tabs else line
                if bare == doc.delimiter:
                    break
                lines.append(bare if self.as_bash else line)
            body = "\n".join(lines)
            composed = body if doc.quoted else _Reader(body, self.as_bash)._double_quoted(doc.command, closing="")
            doc.command.texts.append(composed if self.as_bash else body)

    def _line(self, joined: bool) -> str:
        """The next line, `joined` with those that a backslash at its end adds."""
        line, more = "", True
        while more and self.at < len(self.text):
            stop = self.text.find("\n", self.at)
            stop = len(self.text) if stop < 0 else stop
            part, self.at = self.text[self.at : stop], min(stop + 1, len(self.text))
            more = joined and (len(part) - len(part.rstrip("\\"))) % 2 == 1
            line += part[:-1] if more else part
        return line
