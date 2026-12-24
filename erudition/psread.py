"""Reads a PowerShell command into the words PowerShell 7 would see, for `guard`
and the Story.

`read(command)` gives its pipelines in the order they run, or None when it
can't be read. PowerShell has no subshell, so what stands in `(…)`, `$(…)`,
`@(…)` and `{…}` is told as pipelines of the same list, before the one that
holds it; `Command.depth` counts what it stands in. As in `shellread`, `LIVE`
stands for what only the shell knows. A value (`'a', $x`, `[X]::f('a')`) is a
`Command` with `is_value`: its words are the strings in it, and its text is
what it hands to the next of its pipeline when all of it is written out.
"""

from __future__ import annotations

import re

from erudition.shellread import LIVE, Command, Pipeline

_BLANK = " \t\f\v\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"
_SINGLE, _DOUBLE, _DASH = "'‘’‚‛", '"“”„', "–—―-"
_NAMES = rf"[^\s{_BLANK}{{}}();,|&.\[:{_SINGLE}{_DOUBLE}]"
_GAP = rf"[{_BLANK}]|`(?:\r\n?|\n|(?=[{_BLANK}]))|#[^\r\n]*|<\#[\s\S]*?\#>"
_SPACES, _LINES, _BREAKS = (re.compile(rf"(?:{_GAP}{more})*") for more in ("", r"|[\r\n]", r"|[\r\n;]"))
_NEXT_LINE = re.compile(rf"(?:{_GAP})*(?:\r\n?|\n)(?:{_GAP})*(?=\|(?!\|))")
_BARE = re.compile(rf"[^{_BLANK}\r\n`{_SINGLE}{_DOUBLE}$;,|&(){{}}]+")
_IN_SINGLE, _IN_DOUBLE = re.compile(rf"[^{_SINGLE}]+"), re.compile(rf"[^`${_DOUBLE}]+")
_HERE_STRING = re.compile(rf"@([{_SINGLE}{_DOUBLE}])[{_BLANK}]*(?=[\r\n])")
_HERE_ENDS = {quotes: re.compile(rf"(?:\r\n?|\n)[{quotes}]@") for quotes in (_SINGLE, _DOUBLE)}
_ESCAPES = dict(zip("0abefnrtv", "\0\a\b\x1b\f\n\r\t\v", strict=True))
_CODE_POINT = re.compile(r"`u\{([0-9A-Fa-f]{1,6})\}")
_VARIABLE = re.compile(r"\$(?:[$^]|\?|\{(?:`[\s\S]|[^}`])*+\}|(?:[\w?]*:(?!:)(?=[\w?:]))+[\w?]+(?::(?!:))?|[\w?]+)")
_BRACKETS, _DOUBLED = re.compile(r"[^()]*[()]"), re.compile(rf"[`{_DOUBLE}]([{_DOUBLE}])")
_SPLAT = re.compile(rf"@(?:\w+:)?\w+(?![^\s{_BLANK}:;,|&(){{}}])")
_LABEL = re.compile(rf":[^\W\d][^\s{_BLANK}{_SINGLE}{_DOUBLE}`$]*[{_SINGLE}{_DOUBLE}`$]")
_NEVER_OPENED = re.compile(r"\](?=\S)")
_PARAMETER = re.compile(rf"[{_DASH}](?:[^\W\d]|\?){_NAMES}*+:?")
_STOPS_PARSING = re.compile(rf"--%(?=[\s{_BLANK}]|\Z)[{_BLANK}]*")
_VERBATIM = re.compile(r'(?:"[^"\r\n]*"?|&(?!&)|[^|&\r\n"])*+')
_REDIRECT = re.compile(r"[1-6*]?>(?:&[12]|>?)")
_NUMBER = re.compile(rf"(?i)[+{_DASH}]?(?:0x[0-9a-f]+|(?:\d+(?:\.(?!\.)\d*)?|\.\d+)(?:e[+-]?\d+)?)(?:u?[lsyn]|u|d)?(?:[kmgtp]b)?(?![\w\[]|::|\??\.(?!\.))")
_UNARY = re.compile(rf"(?i),|!(?=[^\w{_BLANK}])|\+\+|[{_DASH}]{{2}}(?=[\s$])|[{_DASH}](?:not|bnot|[ic]?split|join)(?!\w)|[+{_DASH}](?=[\s$({{@\[{_SINGLE}{_DOUBLE}])")
_OPERATOR = re.compile(
    rf"(?i)[{_DASH}](?:[ic]?(?:eq|ne|g[te]|l[te]|(?:not)?(?:like|match|contains|in)|replace|split)|is|isnot|as|and|or|xor|b(?:and|or|xor)"
    rf"|sh[lr]|join|f)(?!\w)|\.\.|\?\?(?!=)|[+*/%{_DASH}](?!=)|\?|:")
_WORKED_OUT = re.compile(rf"[({{{_SINGLE}{_DOUBLE}]|@[({{{_SINGLE}{_DOUBLE}]|\$\(|(?!\$[$^?]){_VARIABLE.pattern}(?:(?<!\}})::|=|\Z|\.[\s{_BLANK}.\w$({{{_SINGLE}{_DOUBLE}]|\[)")
_CALLS = re.compile(rf"(?:&|\.(?=[\s{_BLANK}$({{&{_SINGLE}{_DOUBLE}]))(?:{_GAP})*")
_ASSIGNS = re.compile(rf"(?:[+*/%{_DASH}]|\?\?)?=")
_MEMBER = re.compile(rf"\?{{0,2}}(?:\.(?=[\w$({_SINGLE}{_DOUBLE}])|\[)|::")
_VALUE_STARTS = re.compile(rf"!\d|[+{_DASH}]?(?:\d+(?:\.\d+|l|[kmgtp]b)|0x[\da-f]+)\??\.[^\d.]|[{_SINGLE}{_DOUBLE}$({{\[,]|@[({{{_SINGLE}{_DOUBLE}]|{_NUMBER.pattern[4:]}|{_UNARY.pattern[4:]}", re.IGNORECASE)
_WITH_A_BLOCK = re.compile(
    r"(?i)(?::\w+\s+)?(?:(if|elseif|while|until|for|foreach|switch)(?=\s*[(-])|(else|do|try|finally|parallel|sequence|inlinescript)(?=\s*\{)"
    r"|(catch|trap|data)(?=[^{};|()]{0,300}\{)|(function|filter|workflow|configuration)\s+[^\s({]+)")
_LEAVES = re.compile(rf"(?i)(return|throw|exit|break|continue)(?![^\s;|&(){{}}$@\[{_SINGLE}{_DOUBLE}])(?:(?<=k|e)(?<!urn|ure)[ \t]+\w+)?")
_ELSEWHERE_READ = re.compile(rf"(?i)(?:class|enum)\s+\w|>|[{_DASH}](?:[^\W\d]\w*[.:]|[{_DASH}]\d)|&\s*\$(?:\w+|\{{[^}}]*\}})=")
_USING = re.compile(r"(?i)using\s+(?:namespace|module|assembly|type)\b[^;\r\n]*")
_PARAM = re.compile(r"(?i)param(?=\s*\()")
_IN = re.compile(r"(?i)\s*\$\S+\s+in(?!\w)")
_IN_A_TYPE = re.compile(rf"[{_SINGLE}][^{_SINGLE}]*[{_SINGLE}]|[{_DOUBLE}][^{_DOUBLE}]*[{_DOUBLE}]|[^\[\]{_SINGLE}{_DOUBLE}]+")


class UnreadableError(Exception):
    pass


def read(command: str) -> list[Pipeline] | None:
    """Every pipeline of `command`, None when it can't be read."""
    try:
        return pipelines(command.replace(LIVE, "?"))
    except (UnreadableError, RecursionError):
        return None


def pipelines(code: str) -> list[Pipeline]:
    reader = _Reader(code)
    reader.statements(closing="")
    return reader.done


def values(command: Command) -> list[list[str]]:
    """The command's words but for its redirects', each with those that a comma joins to it."""
    found: list[list[str]] = []
    for at, word in enumerate(command.words):
        if at in command.listed and found:
            found[-1].append(word)
        elif at not in command.redirects:
            found.append([word])
    return found


class _Reader:
    def __init__(self, text: str, done: list[Pipeline] | None = None, depth: int = 0) -> None:
        self.text, self.at, self.depth = text, 0, depth
        self.done: list[Pipeline] = [] if done is None else done

    @property
    def here(self) -> str:
        return self.text[self.at : self.at + 1]

    def _takes(self, pattern: re.Pattern[str]) -> re.Match[str] | None:
        found = pattern.match(self.text, self.at)
        self.at = found.end() if found else self.at
        return found

    def _must(self, char: str) -> None:
        if self.here != char:
            raise UnreadableError
        self.at += 1

    def _may(self, char: str) -> bool:
        self.at += (found := self.here == char)
        return found

    def statements(self, closing: str) -> int:
        """Reads up to `closing`, or to the end when it is empty, and says how many there were."""
        count = 0
        while self._takes(_BREAKS) and self.here:
            if self._may(closing):
                return count
            self._statement()
            count += 1
        if closing:
            raise UnreadableError
        return count

    def _within(self, closing: str) -> int:
        self.depth += 1
        count = self.statements(closing)
        self.depth -= 1
        return count

    def _tells(self, words: list[str], is_value: bool = False) -> None:
        self.done.append(Pipeline([Command(words, is_value=is_value, depth=self.depth)]))

    def _statement(self, joiner: str = "", assigned: str = "") -> None:
        begun, start = len(self.done), self.at
        if self._takes(_USING):
            return
        if _ELSEWHERE_READ.match(self.text, self.at):
            raise UnreadableError
        if self._takes(_PARAM):
            self._takes(_LINES)
            self._parameters()
        elif word := self._takes(_WITH_A_BLOCK):
            self._blocks(word[word.lastindex or 0].lower())
        elif word := self._takes(_LEAVES):
            self._tells([word[1]])
            self._takes(_SPACES)
            if self.here not in tuple("\r\n;)}") and self.here:
                self._statement()
        elif _VALUE_STARTS.match(self.text, self.at):
            words, is_plain = self._expression()
            left = self.text[start : self.at]
            self._takes(_SPACES)
            if self._takes(_ASSIGNS):
                self._takes(_LINES)
                self._statement(joiner, assigned or left)
            else:
                value = Command(words, texts=["\n".join(words)] if is_plain else [], is_value=True, depth=self.depth, assigned=assigned)
                self._chain(begun, joiner, assigned, value)
        else:
            self._chain(begun, joiner, assigned, None)

    def _chain(self, begun: int, joiner: str, assigned: str, first: Command | None) -> None:
        """Pipelines joined by `&&` and `||`, the first with the value it may start with."""
        while True:
            pipeline = Pipeline([], joiner)
            while True:
                pipeline.commands.append(self._command(first, assigned))
                first = None
                if not (self._takes(_NEXT_LINE) or self.here == "|") or self.text.startswith("||", self.at):
                    break
                self._must("|")
                self._takes(_LINES)
            if joiner and begun < len(self.done):
                self.done[begun].joiner = joiner
            if any(command.words for command in pipeline.commands):
                self.done.append(pipeline)
            joiner, begun, assigned = self.text[self.at : self.at + 2], len(self.done), ""
            if joiner not in ("&&", "||"):
                self._may("&")
                return
            self.at += 2
            self._takes(_LINES)
            if _VALUE_STARTS.match(self.text, self.at):
                self._statement(joiner)
                return

    def _command(self, value: Command | None, assigned: str) -> Command:
        command = value or Command(depth=self.depth, assigned=assigned)
        if value is None and not self._takes(_CALLS) and self.here not in tuple("]<"):
            command.words.append(self._bare(is_literal=True))
        no_more_parameters = False
        while True:
            begun = self.at
            self._takes(_SPACES)
            start = self.at
            if (command.words or value) and (redirect := self._takes(_REDIRECT)):
                command.is_merged |= "&" in redirect[0]
                command.is_quiet |= "&" not in redirect[0] and redirect[0][0] in "2*"
                if "&" not in redirect[0]:
                    self._takes(_SPACES)
                    command.redirects.add(len(command.words))
                    command.written.append(len(command.words))
                    command.words.append("".join(self._argument()))
            elif not self.here or self.here in "\r\n;|&)}":
                break
            elif value or self.here == "<":
                raise UnreadableError
            elif self._takes(_STOPS_PARSING):
                command.words += ["--%", verbatim[0]] if (verbatim := self._takes(_VERBATIM)) and verbatim[0] else ["--%"]
            else:
                if is_listed := bool(command.words) and self._may(","):
                    self._takes(_LINES)
                    command.listed.add(len(command.words))
                words = self._argument(is_listed or no_more_parameters)
                no_more_parameters |= self.text[start : self.at] == "--"
                command.listed |= set(range(len(command.words) + 1, len(command.words) + len(words)))
                command.words += words
        if not command.words and not value:
            raise UnreadableError
        self.at = begun
        self._takes(_SPACES)
        return command

    def _argument(self, is_listed: bool = False) -> list[str]:
        """One word of a command, or those of a list that is written out. The strings of one that is worked out are told
        as a value before it."""
        if name := self._takes(_PARAMETER):
            word = name[0] if is_listed else "-" + name[0][1:]
            if name[0][-1] != ":" and self.here in tuple(_SINGLE + _DOUBLE):
                return [name[0] + self._bare()]
            if word[-1] == ":" and not is_listed:
                self._takes(_SPACES)
                if self.here and self.here not in "\r\n;|&)},":
                    first, *more = self._argument(is_listed=True)
                    return [word + first, *more]
            return [word]
        if self._takes(_NEVER_OPENED):
            return ["]"]
        if not _WORKED_OUT.match(self.text, self.at) and not _SPLAT.match(self.text, self.at):
            if _LABEL.match(self.text, self.at):
                raise UnreadableError
            return [self._bare()]
        words, is_plain = self._operand()
        if not is_plain:
            if any(word != LIVE for word in words):
                self._tells(words, is_value=True)
            return [LIVE]
        return words or [""]

    def _bare(self, is_literal: bool = False) -> str:
        """A word that may hold quotes, variables and escapes. In a command's own name no variable is looked up."""
        found, start = [], self.at
        while True:
            if run := self._takes(_BARE):
                found.append(run[0])
            elif self.here == "`":
                found.append(self._escaped())
            elif self.here == "$":
                found.append(self._dollar())
            elif self.here and self.here in _SINGLE + _DOUBLE:
                found.append(self._string())
            elif self.at == start:
                raise UnreadableError
            elif is_literal and LIVE in "".join(found):
                return re.sub(f"[`{_SINGLE}{_DOUBLE}]", "", self.text[start : self.at])
            else:
                return "".join(found)

    def _string(self) -> str:
        if self._must_quote() in _DOUBLE:
            return self._expanded(closes=True)
        found = []
        while True:
            if run := self._takes(_IN_SINGLE):
                found.append(run[0])
            self._must_quote()
            if not self.here or self.here not in _SINGLE:
                return "".join(found)
            found.append(self._must_quote())

    def _must_quote(self) -> str:
        if not self.here:
            raise UnreadableError
        self.at += 1
        return self.text[self.at - 1]

    def _expanded(self, closes: bool) -> str:
        """What stands in double quotes, or in a here-string, which nothing `closes`."""
        found = []
        while True:
            if run := self._takes(_IN_DOUBLE):
                found.append(run[0])
            elif self.here == "`":
                found.append(self._escaped())
            elif self.here == "$":
                found.append(self._dollar(in_lines=not closes))
            elif not self.here and not closes:
                return "".join(found)
            else:
                quote = self._must_quote()
                if closes and (not self.here or self.here not in _DOUBLE):
                    return "".join(found)
                found.append(self._must_quote() if closes else quote)

    def _here_string(self, header: re.Match[str]) -> str:
        quotes = _SINGLE if header[1] in _SINGLE else _DOUBLE
        end = _HERE_ENDS[quotes].search(self.text, header.end())
        if end is None:
            raise UnreadableError
        first_line = header.end() + (2 if self.text.startswith("\r\n", header.end()) else 1)
        body, self.at = self.text[first_line : end.start()], end.end()
        return body if quotes == _SINGLE else _Reader(body, self.done, self.depth)._expanded(closes=False)

    def _escaped(self) -> str:
        if point := self._takes(_CODE_POINT):
            return chr(min(int(point[1], 16), 0x10FFFF))
        self.at += 1
        char = self._must_quote()
        return _ESCAPES.get(char, char)

    def _dollar(self, in_lines: bool = False) -> str:
        """`$(…)` in a word or a string ends at its last bracket, whatever its quotes say. They may be doubled but `in_lines`."""
        if not self.text.startswith("$(", self.at):
            return LIVE if self._takes(_VARIABLE) else self._must_quote()
        self.at += 2
        start, opened = self.at, 1
        while opened and (bracket := self._takes(_BRACKETS)):
            opened += 1 if bracket[0][-1] == "(" else -1
        if opened:
            raise UnreadableError
        code = self.text[start : self.at - 1]
        _Reader(code if in_lines else _DOUBLED.sub(r"\1", code), self.done, self.depth + 1).statements(closing="")
        return LIVE

    def _gives(self, closing: str) -> tuple[list[str], bool]:
        """What stands up to `closing`, as a value: its words when it is one that is written out."""
        begun = len(self.done)
        count = self._within(closing)
        own = [pipeline for pipeline in self.done[begun:] if pipeline.commands[0].depth == self.depth + 1]
        for pipeline in own:
            pipeline.commands[-1].feeds = True
        only = own[0].commands[0] if own and count == len(own) == len(own[0].commands) else Command()
        is_plain = only.texts != [] and not only.redirects and not only.assigned
        return ([*only.words], True) if is_plain else ([LIVE], False)

    def _expression(self, commas: bool = True) -> tuple[list[str], bool]:
        """The strings in it, `LIVE` for what isn't one, and whether they are all it comes to."""
        words, is_plain = list[str](), True
        while True:
            self._takes(_LINES)
            while not _NUMBER.match(self.text, self.at) and (unary := self._takes(_UNARY)):
                is_plain &= unary[0] == ","
                self._takes(_LINES)
            found, is_written = self._operand()
            words, is_plain = words + found, is_plain and is_written
            if re.match(r"\+\+|--", self.text[self.at : self.at + 2]):
                self.at += 2
            begun = self.at
            self._takes(_SPACES)
            if commas and self._may(","):
                continue
            if not self._takes(_OPERATOR):
                self.at = begun
                return words, is_plain
            is_plain = False

    def _operand(self) -> tuple[list[str], bool]:
        words, is_plain = [LIVE], False
        if header := _HERE_STRING.match(self.text, self.at):
            words, is_plain = [self._here_string(header)], True
        elif number := self._takes(_NUMBER):
            words, is_plain = [number[0]], True
        elif self.here and self.here in _SINGLE + _DOUBLE:
            words, is_plain = [self._string()], True
        elif self.text.startswith(("$(", "@("), self.at):
            self.at += 2
            words, is_plain = self._gives(")")
        elif self._may("("):
            words, is_plain = self._gives(")")
        elif self.text.startswith("@{", self.at):
            self.at += 2
            self._table()
        elif self._may("{"):
            self._gives("}")
        elif self.here == "[":
            self._type()
            words = []
            if self.here == "[" or not _MEMBER.match(self.text, self.at):
                self._takes(_SPACES)
                if self.here and (_VALUE_STARTS.match(self.text, self.at) and self.here not in ",!"):
                    words = self._operand()[0]
        elif not (self._takes(_VARIABLE) or self._takes(_SPLAT)):
            raise UnreadableError
        while member := self._takes(_MEMBER):
            is_plain = False
            self._takes(_LINES)
            if member[0][-1] == "[":
                words = words + self._expression()[0]
                self._takes(_LINES)
                self._must("]")
                continue
            if self.here in tuple(_SINGLE + _DOUBLE):
                self._string()
            elif not self._takes(re.compile(r"\w+")):
                words = words + self._operand()[0]
            if self._may("("):
                self._takes(_LINES)
                words = words + (self._expression()[0] if self.here != ")" else [])
                self._takes(_LINES)
                self._must(")")
            elif self._may("{"):
                words = words + self._gives("}")[0]
        return words, is_plain

    def _type(self) -> None:
        depth = 0
        while True:
            if self._may("["):
                depth += 1
            elif self._may("]"):
                depth -= 1
                if not depth:
                    return
            elif not self._takes(_IN_A_TYPE):
                raise UnreadableError

    def _table(self) -> None:
        """A hashtable: what a key is given can be any statement."""
        self.depth += 1
        while self._takes(_BREAKS) and not self._may("}"):
            start = self.at
            if not self._takes(re.compile(rf"[^\s{_BLANK}=$({_SINGLE}{_DOUBLE}{{}}]+")):
                self._operand()
            key = self.text[start : self.at]
            self._takes(_SPACES)
            self._must("=")
            self._takes(_LINES)
            self._statement(assigned=key)
        self.depth -= 1

    def _parameters(self) -> None:
        self._must("(")
        self.depth += 1
        while not self._may(")"):
            if self.here == "[":
                self._type()
            elif self._may("="):
                self._tells(self._expression(commas=False)[0], is_value=True)
            elif not self._takes(re.compile(r"[^=()\[\]#<]+|[#<]")) or self._takes(_LINES) is None:
                raise UnreadableError
        self.depth -= 1

    def _blocks(self, word: str) -> None:
        """What stands after a word that has blocks: its condition or parameters, then the block."""
        is_named = word not in ("if", "elseif", "while", "until", "for", "foreach", "switch")
        while True:
            self._takes(_LINES)
            if self.here == "(" and is_named:
                self._parameters()
            elif self._may("("):
                if word == "foreach":
                    self._takes(_IN)
                self._within(")")
                if word == "until":
                    return
            elif self._may("{"):
                if word == "switch":
                    self._clauses()
                else:
                    self._within("}")
                if word != "do" or not (self._takes(_LINES) and self._takes(re.compile(r"(?i)(?:while|until)(?=\s*\()"))):
                    return
                word, is_named = "until", False
            elif word == "switch" and self.here:
                if not self._takes(re.compile(r"-\w+")):
                    self.depth += 1
                    self._tells(self._argument(), is_value=True)
                    self.depth -= 1
            elif word in ("catch", "trap", "data", "foreach") and self._takes(re.compile(r"[^({]{1,300}")):
                continue
            else:
                return

    def _clauses(self) -> None:
        while self._takes(_BREAKS) and not self._may("}"):
            self._argument()
            self._takes(_LINES)
            self._must("{")
            self._within("}")
