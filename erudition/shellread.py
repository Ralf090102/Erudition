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
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterator
from functools import lru_cache
from itertools import dropwhile, takewhile

from erudition.records import field, record


class _Later:
    """A pattern that is compiled when it is first asked something."""

    def __init__(self, pattern: str, flags: int) -> None:
        self.pattern, self.flags = pattern, flags

    def __getattr__(self, asked: str) -> object:
        compiled = re.compile(self.pattern, self.flags)
        self.__dict__.update({name: getattr(compiled, name) for name in ("findall", "finditer", "fullmatch", "match", "search", "split", "sub", "subn")})
        return getattr(compiled, asked)


def lazily(pattern: str, flags: int = 0) -> re.Pattern[str]:
    """`re.compile` for a pattern that most commands don't need: each guarded command is a process of its own, and to
    compile all of them takes longer than the judgement."""
    return _Later(pattern, flags)  # type: ignore[return-value]


LIVE = "\ue000"
"""Stands for a part of a word only the shell knows: a variable, a command's
output."""

_HEREDOC = re.compile(r"<<(-?)[ \t]*")
_WORD_END = " \t\n;&|<>()"
_PLAIN = re.compile(r"[\w./=,:+%@~-]+")
_PLAIN_IN_QUOTES = re.compile(r'[^"\\$`]+')
_VARIABLE = re.compile(r"[A-Za-z_]\w*|[0-9@*#?$!-]|\\\n")
_SPACE = re.compile(r"\s")
_NO_PARAMETERS = re.compile(r"\([ \t]*\)")
_SPLIT_TOKEN = re.compile(r"\$\\\n|([()<])(?:\\\n)+\1")
_DEEPEST = 3
_ESCAPES = re.compile(r"(?<!\\)(?:\\\\)*\\\Z")
_SHELL = re.compile(r"(?:ba|z|da|k|a)?sh")
TAKES_CODE = re.compile(rf"{_SHELL.pattern}|eval|env|tmux|screen|xargs")
_SPLIT_STRING = re.compile(r"-[A-Za-z0]*S(.*)|--split-string(?:=(.*))?", re.DOTALL)
_KEYWORDS = frozenset("{ ! if then elif else while until do time coproc function".split())
CLOSES_A_GROUP = frozenset("} done fi esac".split())
_OPENS_A_GROUP = frozenset("{ if while until for case select".split())
_OF_A_GROUP = CLOSES_A_GROUP | _KEYWORDS | _OPENS_A_GROUP
_STARTERS = _KEYWORDS | frozenset(
    "env sudo doas command builtin exec nohup nice timeout stdbuf setsid xargs uv uvx pipx tool run python".split())
_BEFORE_A_PROGRAM = re.compile(r"-.*|\w+\+?=.*|[\d.]+[smhd]?", re.DOTALL)


@record
class Command:
    """One simple command: its words (redirect targets too), which of them, by position, an output redirect writes to,
    the text fed to it by heredocs and here-strings, and the pipelines its words run. `scripts` adds the words redirects
    take, the parentheses around it, those it opens and closes, whether it `feeds` a `>(…)`, and what it hands to a shell.
    `psread` adds how many blocks it stands in, how many pipelines had `begun` before it, the words a comma joins to the
    one before, the variable its output is `assigned` to, whether it is a value and no command, and whether its errors are
    hidden or go with its output."""

    words: list[str] = field(default_factory=list)
    written: list[int] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    inner: list[Pipeline] = field(default_factory=list)
    redirects: set[int] = field(default_factory=set)
    grouped: int = 0
    opened: int = 0
    closed: int = 0
    feeds: bool = False
    scripts: list[Script] = field(default_factory=list)
    depth: int = 0
    begun: int = 0
    listed: set[int] = field(default_factory=set)
    assigned: str = ""
    is_value: bool = False
    is_quiet: bool = False
    is_merged: bool = False

    @property
    def args(self) -> list[str]:
        return [word for at, word in enumerate(self.words) if at not in self.redirects]

    def groups(self) -> tuple[int, int]:
        """How many groups end with it and how many begin, those of words (`{`, `do … done`) too."""
        first = list(takewhile(_OF_A_GROUP.__contains__, self.args))
        return self.closed + sum(map(CLOSES_A_GROUP.__contains__, first)), self.opened + sum(map(_OPENS_A_GROUP.__contains__, first))


@record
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


@record
class Script:
    """What a shell runs when it is given `code`: its pipelines, and in
    `unread` where the code comes from when they may not be all it runs."""

    pipelines: list[Pipeline]
    unread: str = ""
    code: str = ""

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
    return [_script(text, text, 0) for text in dict.fromkeys((command, re.sub(r"(?<!\\)\\+\r\n", "\n", command)))]


def _script(code: str, source: str, level: int) -> Script:
    try:
        script = Script(_Reader(code, as_bash=True).commands(closing="") if level <= _DEEPEST else [], code=code)
    except (_UnreadableError, RecursionError):
        return Script([], source, code)
    words = {program(word) for pipeline in script.walk() for command in pipeline.commands for word in command.args}
    for pipeline in script.walk() if any(map(TAKES_CODE.fullmatch, words)) else ():
        for at, command in enumerate(pipeline.commands):
            command.scripts = list(_handed_over(pipeline, at, code, level + 1))
    script.unread = source if level > _DEEPEST or LIVE in code or _SPLIT_TOKEN.search(code) else ""
    return script


def _handed_over(pipeline: Pipeline, at: int, code: str, level: int) -> Iterator[Script]:
    """The scripts that the pipeline's command `at` gives to a shell. Which
    command of a group reads what the group is fed isn't told."""
    command, first = pipeline.commands[at], pipeline.commands[0]
    args, start = command.args, program_at(command.args)
    whole = first.grouped > command.grouped or not CLOSES_A_GROUP.isdisjoint(first.args[:1])
    in_a_group = command.grouped or not _OF_A_GROUP.isdisjoint(args[:1])
    if in_a_group and not TAKES_CODE.fullmatch(program("".join(args[start : start + 1]))):
        told = [code] if whole else [text for c in pipeline.commands[:at] for text in (
            *c.texts, *(c.args[1:] if c.args[:1] in (["echo"], ["printf"]) else []))]
        yield from (Script(_script(text, text, level).pipelines if text else [], text or " ".join(told))
                    for text in _fed(pipeline, at))
    for n in (n for n, word in enumerate(args) if TAKES_CODE.fullmatch(program(word))):
        for text in _code_given_by(pipeline, at, args, n):
            source = code if whole else pipeline.said()
            yield Script([], source) if text is None else _script(text, source, level)


def _code_given_by(pipeline: Pipeline, at: int, args: list[str], n: int) -> Iterator[str | None]:
    """The code that word `n` of command `at` gives to a shell, None for what
    only the shell knows."""
    name, rest = program(args[n]), args[n + 1 :]
    fed = _fed(pipeline, at) if n <= program_at(args) else []
    if _SHELL.fullmatch(name):
        inline, operands = _shell_options(rest)
        if inline:
            yield from (code + f" {LIVE}" * (len(operands) > 1 and "$" in code) for code in operands[:1])
        elif operands[:1] in ([], ["-"], ["/dev/stdin"]) or "-s" in rest:
            yield from fed
    elif name == "eval":
        yield " ".join(rest)
    elif name == "env":
        for i, found in ((i, found) for i, word in enumerate(rest) if (found := _SPLIT_STRING.fullmatch(word))):
            words = [*filter(None, found.groups()), *rest[i + 1 :]]
            yield " ".join(["env", *words[:1], *map(shlex.quote, words[1:])])
            break
    elif name == "xargs":
        yield from (code for text in fed if text is not None for code in (text, shlex.join([*rest, *text.split()])))
    else:
        yield from (word for word in rest if _SPACE.search(word))


def _fed(pipeline: Pipeline, at: int) -> list[str | None]:
    """The texts that command `at` reads from heredocs and from a pipe, None
    for one that isn't a literal: there is no third answer."""
    command = pipeline.commands[at]
    if not at:
        return [*command.texts]
    before = pipeline.commands[at - 1]
    args, brought = before.args[next((i for i, word in enumerate(before.args) if word not in _KEYWORDS), 0) :], None
    if before.grouped <= command.grouped:
        if args[:1] == ["cat"] and {"-"}.issuperset(args[1:]):
            texts = _fed(pipeline, at - 1)
            brought = "".join(filter(None, texts)) if texts and None not in texts else None
        elif args[:1] in (["echo"], ["printf"]):
            brought = _printed(args)
    return [*command.texts, brought]


def _printed(args: list[str]) -> str | None:
    """What `echo` or `printf` prints, None for a form that isn't read or prints a megabyte."""
    form, words = "".join(args[1:2]).replace("\\n", "\n"), args[2:]
    if args[0] == "echo" or "%" not in form:
        return " ".join(args[1:]).replace("\\n", "\n")
    if "%" in form.replace("%s", "", 1) or len(form) * len(words) > 1_000_000:
        return None
    return "".join(form.replace("%s", word) for word in words or [""])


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
        or (i and (args[i - 1][:1] == "-" or args[i - 1] == "function")))), len(args))


def _is_a_loop(words: list[str]) -> bool:
    """Whether `words` are a loop up to the names it sets, no list among them: its commands may begin right behind."""
    led = list(dropwhile(_KEYWORDS.__contains__, words))
    return led[:1] in (["for"], ["select"]) and "in" not in led[2:]


@record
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
            here = self._peek()
            current = done[-1].commands[-1]
            if word is not None and (not here or here in _WORD_END) and self._peek(2) not in ("<(", ">("):
                if writes:
                    current.written.append(len(current.words))
                if redirected or (here in ("<", ">") and word.isdigit()):
                    current.redirects.add(len(current.words))
                elif self.as_bash and word in ("do", "{") and _is_a_loop(current.words):
                    done.append(Pipeline(joiner=";"))
                    current = done[-1].commands[-1]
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
            names = self.as_bash and current.words and _NO_PARAMETERS.match(self.text, self.at)
            if names or (self.as_bash and here == ")" and not groups and cases > 0):
                self.at = names.end() if names else self.at + 1
                done.append(Pipeline(joiner=")"))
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
                current.feeds |= here == ">" and not (current.words[-1:] == ["2"] and len(current.words) - 1 in current.redirects)
                current.inner += self.commands(")")
                word = (word or "") + ("/dev/fd/63" if self.as_bash else LIVE)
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
                pattern = self.as_bash and cases > 0 and (current.words[-1:] or [done[-1].joiner]) in (["in"], [";;"])
                current.opened += here == "(" and not pattern
                current.closed += here == ")"
                groups += (here == "(" and not pattern) - (here == ")")
                if groups < 0:
                    raise _UnreadableError
                if self.as_bash and here == ")" and _is_a_loop(current.words):
                    done.append(Pipeline(joiner=";"))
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
            self.at += 1 + (self.as_bash and self._peek(2) == ";&")
        if char == "|" and following != "|":
            done[-1].commands.append(Command())
        else:
            done.append(Pipeline(joiner=char * (1 + (following == char or char + following == ";&"))))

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
        """Reads the `((…))` that starts here, where `<<` and `#` mean something else and a single quote
        hides no `$(…)`, unless it is a subshell that starts with another."""
        start, depth = self.at, 1
        self.at += 2
        while depth:
            here = self._peek()
            if here in ("(", ")"):
                self.at += 1
                depth += 1 if here == "(" else -1
            elif here == "'":
                self.at += 1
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
            code = self._until("`")
            while self.as_bash and _ESCAPES.search(code):
                code += "`" + self._until("`")
            unescaped = re.sub(r'\\([`$\\"])' if self.as_bash and in_quotes else r"\\([`$\\])", r"\1", code)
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
            more = joined and _ESCAPES.search(part) is not None
            line += part[:-1] if more else part
        return line
