"""Reads a PowerShell command into the words PowerShell 7 would see, for `guard`
and the Story.

`read(command)` gives its pipelines in the order they run, or None when it
can't be read. PowerShell has no subshell, so what stands in `(…)`, `$(…)`,
`@(…)` and `{…}` is told as pipelines of the same list, before the one that
holds it; `Command.depth` counts what it stands in. As in `shellread`, `LIVE`
stands for what only the shell knows. A value (`'a', $x`, `[X]::f('a')`) is a
`Command` with `is_value`: its words are the strings in it, and its text is
what it hands to the next of its pipeline when all of it is written out.

`scripts(command)` is for the guard's rules: the commands in the words those
know from Bash (`cd`, `ls -R`, `export X=…`), and the code that a command hands
to a shell or to `cmd` read again.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from functools import lru_cache

from erudition import shellread
from erudition.shellread import LIVE, Command, Pipeline, program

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


ENCODED = "-EncodedCommand"
"""What `Script.unread` says of code that is in no letters to read."""
_MEANS = {name: means for means, names in {
    "cd": "set-location push-location sl chdir pushd cd", "popd": "pop-location popd", "ls": "get-childitem gci dir ls", "grep": "select-string sls",
    "export": "set-item si new-item ni set-content sc", "unset": "remove-item ri rm del erase rd rmdir clear-item cli",
    "start": "start-process saps start", "iex": "invoke-expression iex", "echo": "write-output write echo", "powershell": "powershell pwsh",
}.items() for name in names.split()}
_MOVES_BY_NAME = re.compile(r"(?:cd|chdir)([.~/\\].*)|([A-Za-z]:)")
_AN_OPTION = re.compile(rf"(-[A-Za-z]\w*):([^{LIVE}]?.*)", re.DOTALL)
_WITH_A_VALUE = re.compile(r"-(?:fi(?!le$)|inc|exc|d(?!i)|a|enc|er|cont|cu)\w*", re.IGNORECASE)
_BELOW = re.compile(r"(?i)-r\w*|-s|-d(?!i)\w*|/s")
_IN_ENV = re.compile(r"(?:env|\$env|\$\{env):[\\/]*(\w+)\}?", re.IGNORECASE)
_SET_BY_NAME = re.compile(r"CLAUDE_CONFIG_DIR|GIT_\w+|GH_REPO", re.IGNORECASE)
_HOLDS_A_MESSAGE = frozenset("commit tag merge notes stash pr issue release".split())
_IS_A_MESSAGE = re.compile(r"-[a-z]*m|-[bt]|--(?:message|body|title|notes)")
_RUNS_CODE, _IS_ENCODED = re.compile(r"(?i)[-/]c(?:o(?!nf)\w*|wa)?"), re.compile(r"(?i)[-/]e(?:c|nc?\w*)?")
_SHELL_TAKES = re.compile(r"(?i)[-/](?:e[px]|i[nf]|o|w(?!or|d$)|cu|conf|se|ps|v)\w*")
_WORDS_OF_CMD, _JOINERS_OF_CMD = re.compile(r'(?:"[^"]*"?|[^\s"])+'), re.compile(r'((?:"[^"]*"?|\^.|[^"&|\n^])*)(&&?|\|\|?|\n|\Z)')


class UnreadableError(Exception):
    pass


class Script(shellread.Script):
    """What PowerShell runs, or `cmd`: a move in it counts for all that follows."""


@lru_cache(maxsize=1)
def scripts(command: str) -> list[shellread.Script]:
    return [_script(command.replace(LIVE, "?"), command, 0)]


def commands(command: str) -> Iterator[Command]:
    """Every command of `scripts(command)`, at any depth."""
    return (c for whole in scripts(command) for script in whole.within() for p in script.walk() for c in p.commands)


def _script(code: str, source: str, level: int) -> Script:
    try:
        script = Script(pipelines(code) if level <= shellread._DEEPEST else [])
    except (UnreadableError, RecursionError):
        return Script([], _without_quotes(source))
    script.unread = _without_quotes(source) if level > shellread._DEEPEST or LIVE in code else ""
    for pipeline in script.pipelines:
        for at, command in enumerate(pipeline.commands):
            command.scripts = list(_handed_on(pipeline, at, level + 1)) if command.words and not command.is_value else []
            if any(script.unread for script in command.scripts):
                script.unread = script.unread or " ".join(word for p in script.pipelines for c in p.commands if c.is_value for word in c.words)
    script.pipelines = [told for pipeline in script.pipelines for told in _as_rules_know(pipeline)]
    return script


def _without_quotes(text: str) -> str:
    return re.sub(f"[`{_SINGLE}{_DOUBLE}]", "", text).replace("\\", "/")


def _handed_on(pipeline: Pipeline, at: int, level: int) -> Iterator[shellread.Script]:
    """What the pipeline's command `at` gives to a shell, `cmd` or `Start-Process` to run."""
    command, source = pipeline.commands[at], pipeline.said()
    args = command.args[shellread.program_at(command.args) :]
    name, rest = _MEANS.get(program("".join(args[:1])), program("".join(args[:1]))), args[1:]
    if name == "iex":
        yield _script(" ".join(word for word in rest if not re.fullmatch("(?i)-c\\w*", word)) or _fed(pipeline, at), source, level)
    elif name == "powershell":
        yield from _given_to_powershell(program(args[0]), rest, _fed(pipeline, at), source, level)
    elif name == "start":
        folder, words, option = "", list[str](), ""
        for group in values(command)[1:]:
            if group[0][:1] == "-" and option[:2].lower() != "-a":
                option = group[0]
                continue
            if option[:3].lower() == "-wo":
                folder = group[0]
            else:
                words += " ".join(group).split()
            option = ""
        yield _moved_to(folder, Script([told for told in _as_rules_know(Pipeline([Command(words or [LIVE])]))]))
    elif name == "cmd" and (n := next((i for i, word in enumerate(rest) if word[:2].lower() in ("/c", "/k", "/r")), None)) is not None:
        yield _of_cmd(" ".join([rest[n][2:], *rest[n + 1 :]]), source)
    elif any(shellread.TAKES_CODE.fullmatch(program(word)) for word in args):
        for words in (args, [word.replace('"', "") for word in args]):
            yield from shellread._handed_over(Pipeline([Command(words, texts=[_fed(pipeline, at)] if at else [])]), 0, source, level)


def _fed(pipeline: Pipeline, at: int) -> str:
    """The text that command `at` is given by the one before it, `LIVE` for one that isn't written out."""
    before = pipeline.commands[at - 1] if at else Command(["echo"])
    name = program("".join(before.args[:1]))
    if name == "out-string" and at > 1:
        return _fed(pipeline, at - 1)
    return "\n".join(before.texts if before.is_value else before.args[1:] if _MEANS.get(name) == "echo" else [LIVE]) or LIVE * before.is_value


def _given_to_powershell(name: str, rest: list[str], fed: str, source: str, level: int) -> Iterator[Script]:
    folder, at = "", 0
    while at < len(rest):
        word = rest[at]
        if _IS_ENCODED.fullmatch(word):
            yield Script([], ENCODED)
        if _RUNS_CODE.fullmatch(word) or (word[:1] not in ("-", "/") and name == "powershell"):
            code = " ".join(rest[at + (word[:1] in ("-", "/")) :])
            yield _moved_to(folder, _script(fed if code in ("", "-") else code, source, level))
            return
        if word[:1] not in ("-", "/") or re.fullmatch(r"(?i)[-/]f\w*", word):
            return
        takes_folder = re.fullmatch(r"(?i)[-/]w(?:d|or\w*)", word)
        folder = "".join(rest[at + 1 : at + 2]) if takes_folder else folder
        at += 2 if takes_folder or _SHELL_TAKES.fullmatch(word) else 1
    if fed:
        yield _moved_to(folder, _script(fed, source, level))


def _moved_to(folder: str, script: Script) -> Script:
    if folder and script.pipelines:
        script.pipelines[0].joiner = "&&"
        script.pipelines.insert(0, Pipeline([Command(["cd", folder.replace("\\", "/")])]))
    return script


def _of_cmd(code: str, source: str) -> Script:
    """What `cmd` runs, `LIVE` for its variables."""
    found, joiner, code = list[Pipeline](), "", re.sub(r"%[^%\s]+%", LIVE, code.strip().removeprefix('"'))
    for piece, following in _JOINERS_OF_CMD.findall(code):
        words = [word.replace('"', "") for word in _WORDS_OF_CMD.findall(re.sub(r"\^(.)", r"\1", piece).strip().lstrip("@("))]
        if words[:1] == ["set"]:
            words = ["export", " ".join(words[1:])]
        if words:
            found += _as_rules_know(Pipeline([Command([word for word in words if word.lower() != "/d"])], joiner))
        joiner = following
    return Script(found, _without_quotes(source) if LIVE in code else "")


def _as_rules_know(pipeline: Pipeline) -> list[Pipeline]:
    """The pipeline with its commands in the words that the guard's rules know from Bash, and what it assigns to a variable
    of the environment as an `export` after it."""
    after = list[Pipeline]()
    for command in pipeline.commands:
        if named := _IN_ENV.fullmatch(command.assigned):
            after.append(Pipeline([Command(["export", f"{named[1]}={''.join(command.words[:1]) if command.texts else LIVE}"])]))
        written = [command.words[at] for at in sorted(command.redirects)]
        words = [word for word in _in_bash_words(command.args, command.is_value and not command.texts) if word]
        if sys.platform == "win32" or program("".join(words[:1])) != "git":
            words, written = ([word.replace("\\", "/") for word in each] for each in (words, written))
        command.words, command.redirects = [*words, *written], set(range(len(words), len(words) + len(written)))
        command.written = sorted(command.redirects)
    return [pipeline, *after]


def _in_bash_words(args: list[str], is_worked_out: bool) -> list[str]:
    first = "".join(args[:1])
    name, means = program(first), _MEANS.get(program(first), "")
    if is_worked_out:
        at = next((i for i, word in enumerate(args) if _SET_BY_NAME.fullmatch(word)), None)
        return args if at is None else ["export", f"{args[at]}={''.join(args[at + 1 : at + 2])}", *args]
    if "--%" in args:
        at = args.index("--%")
        args = [*args[:at], *(word.replace('"', "") for word in _WORDS_OF_CMD.findall(" ".join(args[at + 1 :])))]
    if name in ("git", "gh"):
        begun = next((i for i, word in enumerate(args) if word in _HOLDS_A_MESSAGE), len(args)) + 1
        return [*args[:begun], *("message" if re.search(r"\s", word) or _IS_A_MESSAGE.fullmatch(before) else word
                                 for before, word in zip(args[begun - 1 :], args[begun:], strict=False))]
    if moves := _MOVES_BY_NAME.fullmatch(first):
        return ["cd", moves[1] or LIVE]
    rest = [part for word in args[1:] for found in [_AN_OPTION.fullmatch(word)] for part in (found.groups() if found else [word])]
    if means == "cd":
        return ["cd", *(LIVE if word in ("-", "+") else word for word in rest)]
    if means in ("export", "unset"):
        at = next((i for i, word in enumerate(rest) if _IN_ENV.fullmatch(word)), None)
        if at is not None and (named := _IN_ENV.fullmatch(rest[at])):
            return ["unset", named[1]] if means == "unset" else ["export", f"{named[1]}={rest[-1] if at + 1 < len(rest) else LIVE}"]
    if means in ("ls", "grep"):
        pattern = next((i + 1 for i, word in enumerate(rest) if re.fullmatch(r"(?i)-pat(?!h$)\w*", word)), None)
        kept = [f"-{before}={word}" if _WITH_A_VALUE.fullmatch(before) else word for before, word in zip(["", *rest], rest, strict=False)
                if word[:1] not in ("-", "/") or len(word) > 2 and word[0] == "/"]
        if means == "ls":
            return ["ls", *["-R"] * any(map(_BELOW.fullmatch, rest)), *kept]
        return ["grep", *(rest[pattern : pattern + 1] if pattern else []), *(word for word in kept if not pattern or word != "".join(rest[pattern : pattern + 1]))]
    return [first, *rest]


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
