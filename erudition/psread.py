"""Reads a PowerShell command into the words PowerShell 7 would see, for `guard`
and the Story.

PowerShell has no subshell, so what stands in `(…)`, `$(…)`, `@(…)` and `{…}` is
told as pipelines of the same list, before the one that holds it, and
`Command.depth` says how deep. `LIVE` stands for what only the shell knows. A
value (`'a', $x`, `[X]::f('a')`) is a `Command` with `is_value`: its words are
the strings in it, its text what it hands on when all of it is written out.

After a change here compare it with PowerShell's own parser, and what it gives
`cmd` or a program with what `cmd` echoes. Only a PowerShell command imports it,
since each import is paid on every Bash call.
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
_BRACKET, _BRACE = (re.compile(_LINES.pattern + sign) for sign in (r"\(", r"\{"))
_CLOSES = {opened: re.compile(_LINES.pattern + sign) for opened, sign in {"[": r"\]", "(": r"\)"}.items()}
_PIPE = re.compile(rf"(?:(?:{_GAP})*(?:\r\n?|\n)(?:{_GAP})*)?\|(?!\|){_LINES.pattern}")
_BARE = re.compile(rf"[^{_BLANK}\r\n`{_SINGLE}{_DOUBLE}$;,|&(){{}}]+")
_LITERAL = re.compile(rf"[{_SINGLE}]((?:[^{_SINGLE}]|[{_SINGLE}]{{2}})*+)[{_SINGLE}]")
_IN_DOUBLE, _IN_LINES = re.compile(rf"(?:[^`${_DOUBLE}]|[{_DOUBLE}]{{2}})+"), re.compile("[^`$]+")
_HERE_LITERAL, _HERE_LINES = (re.compile(rf"@[{quotes}][{_BLANK}]*(?=[\r\n])(?:(?:\r\n?|\n)([\s\S]*?))??(?:\r\n?|\n)[{quotes}]@") for quotes in (_SINGLE, _DOUBLE))
_STRING, _QUOTING = re.compile(f"@?[{_SINGLE}{_DOUBLE}]"), re.compile(f"[`{_SINGLE}{_DOUBLE}]")
_ESCAPES = dict(zip("0abefnrtv", "\0\a\b\x1b\f\n\r\t\v", strict=True))
_ESCAPED = re.compile(r"`(?:u\{([0-9A-Fa-f]{1,6})\}|([\s\S]))")
_VARIABLE = re.compile(r"\$(?:[$^]|\?|\{(?:`[\s\S]|[^}`])*+\}|(?:[\w?]*:(?!:)(?=[\w?:]))+[\w?]+(?::(?!:))?|[\w?]+)")
_BRACKETS, _DOUBLED = re.compile(r"[^()]*[()]"), re.compile(rf"[`{_DOUBLE}]([{_DOUBLE}])")
_SPLAT = re.compile(rf"@(?:\w+:)?\w+(?![^\s{_BLANK}:;,|&(){{}}])")
_LABEL = rf":[^\W\d][^\s{_BLANK}{_SINGLE}{_DOUBLE}`$]*[{_SINGLE}{_DOUBLE}`$]"
_NEVER_OPENED = re.compile(r"\](?=\S)")
_PARAMETER = re.compile(rf"[{_DASH}](?:[^\W\d]|\?){_NAMES}*+:?")
_STOPS_PARSING = re.compile(rf"--%(?=[\s{_BLANK}]|\Z)[{_BLANK}]*")
_VERBATIM = re.compile(rf"(?:[{_DOUBLE}][^{_DOUBLE}\r\n]*[{_DOUBLE}]?|&(?!&)|[^|&\r\n{_DOUBLE}])*+")
_REDIRECT = re.compile(r"[1-6*]?>(?:&[12]|>?)")
_NUMBER = re.compile(rf"(?i)[+{_DASH}]?(?:0x[0-9a-f]+|(?:\d+(?:\.(?!\.)\d*)?|\.\d+)(?:e[+-]?\d+)?)(?:u?[lsyn]|u|d)?(?:[kmgtp]b)?(?![\w\[]|::|\??\.(?!\.))")
_UNARY = re.compile(rf"(?i),|!(?=[^\w{_BLANK}])|\+\+|[{_DASH}]{{2}}(?=[\s$])|[{_DASH}](?:not|bnot|[ic]?split|join)(?!\w)|[+{_DASH}](?=[\s$({{@\[{_SINGLE}{_DOUBLE}])")
_OPERATOR = re.compile(
    rf"(?i)(?:{_GAP})*(?:[{_DASH}](?:[ic]?(?:eq|ne|g[te]|l[te]|(?:not)?(?:like|match|contains|in)|replace|split)|is|isnot|as|and|or|xor|b(?:and|or|xor)"
    rf"|sh[lr]|join|f)(?!\w)|\.\.|\?\?(?!=)|[+*/%{_DASH}](?!=)|\?|:)")
_GOES_ON = re.compile(rf"{_OPERATOR.pattern}|(?:{_GAP})*,")
_WORKED_OUT = re.compile(rf"[({{{_SINGLE}{_DOUBLE}]|@[({{{_SINGLE}{_DOUBLE}]|\$\(|(?!\$[$^?]){_VARIABLE.pattern}(?:(?<!\}})::|=|\Z|\.[\s{_BLANK}.\w$({{{_SINGLE}{_DOUBLE}]|\[)|{_SPLAT.pattern}|{_LABEL}")
_CALLS = re.compile(rf"(?:&|\.(?=[\s{_BLANK}$({{&{_SINGLE}{_DOUBLE}]))(?:{_GAP})*")
_ASSIGNS = re.compile(rf"(?:{_GAP})*(?:[+*/%{_DASH}]|\?\?)?={_LINES.pattern}")
_MEMBER = re.compile(rf"(?:\?{{0,2}}(?:\.(?=[\w$({_SINGLE}{_DOUBLE}])|(\[))|::){_LINES.pattern}")
_VALUE_STARTS = re.compile(rf"!\d|[+{_DASH}]?(?:\d+(?:\.\d+|l|[kmgtp]b)|0x[\da-f]+)\??\.[^\d.]|[{_SINGLE}{_DOUBLE}$({{\[,]|@[({{{_SINGLE}{_DOUBLE}]|{_NUMBER.pattern[4:]}|{_UNARY.pattern[4:]}", re.IGNORECASE)
_WITH_A_BLOCK = re.compile(
    r"(?i)(?::\w+\s+)?(?:(?:if|elseif|while|until|for|foreach(?:\s+-\w+)*|(?P<switch>switch)(?:\s+-\w+)*)(?=\s*\()|(?:else|do|try|finally|parallel|sequence"
    r"|inlinescript)(?=\s*\{)|(?:catch|trap|data)(?!\w)[^{};|()]{0,300}(?=\{)|(?P<named>(?:function|filter|workflow|configuration)\s+[^\s({]+|param(?=\s*\()))")
_LEAVES = re.compile(rf"(?i)(return|throw|exit|break|continue)(?![^\s;|&(){{}}$@\[{_SINGLE}{_DOUBLE}])(?:(?<=k|e)(?<!urn|ure)[ \t]+\w+)?")
_ELSEWHERE_READ = re.compile(rf"(?i)(?:class|enum)\s+\w|switch(?:\s+-\w+)+\s+[^\s(-]|>|(?:&\s*)?[{_DASH}](?:[^\W\d]\w*[.:\[]|[{_DASH}]\d)|&\s*\$(?:\w+|\{{[^}}]*\}})=")
_USING = re.compile(r"(?i)using\s+(?:namespace|module|assembly|type)\b[^;\r\n]*")
_IN = re.compile(r"(?i)\s*\$\S+\s+in(?!\w)")
_KEY = re.compile(rf"[^\s{_BLANK}=$({_SINGLE}{_DOUBLE}{{}}]+")
_TYPE = r"(?!)"
for _ in range(4):
    _TYPE = rf"\[(?:[{_SINGLE}][^{_SINGLE}]*[{_SINGLE}]|[{_DOUBLE}][^{_DOUBLE}]*[{_DOUBLE}]|[^\[\]{_SINGLE}{_DOUBLE}]|{_TYPE})*+\]"


ENCODED = "-EncodedCommand"
"""What `Script.unread` says of code that is in no letters to read."""
_MEANS = {name: means for means, names in {
    "cd": "set-location push-location sl chdir pushd cd", "popd": "pop-location popd", "ls": "get-childitem gci dir ls", "grep": "select-string sls findstr",
    "export": "set-item si new-item ni set-content sc", "unset": "remove-item ri rm del erase rd rmdir clear-item cli",
    "start": "start-process saps start", "start-job": "start-job sajb start-threadjob", "iex": "invoke-expression iex", "echo": "write-output write echo", "powershell": "powershell pwsh", "python": "py",
}.items() for name in names.split()}
_MOVES_BY_NAME = re.compile(r"(?:cd|chdir)([.~/\\].*)|([A-Za-z]:)")
_AN_OPTION = re.compile(rf"(-[A-Za-z]\w*):([^{LIVE}]?.*)", re.DOTALL)
_WITH_A_VALUE = re.compile(r"-(?:fi(?!le$)|inc|exc|d(?!i)|a|enc|er|cont|cu)\w*", re.IGNORECASE)
_BELOW = re.compile(r"(?i)-r\w*|-s|-d(?!i)\w*|/s")
_OF_FINDSTR = re.compile(r"(?is)/(?:([belrsixvnmop]+|off(?:line)?)|[a-z]:(.*))")
_IN_ENV = re.compile(r"(?:env|\$env|\$\{env):[\\/]*(\w+)\}?", re.IGNORECASE)
_SET_BY_NAME = re.compile(r"CLAUDE_CONFIG_DIR|GIT_\w+|GH_REPO", re.IGNORECASE)
_HOLDS_A_MESSAGE = frozenset("commit tag merge notes stash pr issue release".split())
_IS_A_MESSAGE = re.compile(r"-[a-z]*m|-[bt]|--(?:message|body|title|notes)")
_OF_EVERY_COMMAND = re.compile(r"(?i)-(?:e(?:a|v|r\w*)|w(?:a\w*|v)|i(?:v|nf\w*)|o(?:v|b|ut\w*)|p(?:v|i\w*|r\w*)|s\w*)")
_ELSEWHERE = re.compile(r"(?is)[-/]w(?:d|or?k?(?:ing\w*)?)(?::.*)?")
_RUNS_CODE, _IS_ENCODED = re.compile(r"(?i)[-/]c(?:o(?!nf)\w*|wa)?"), re.compile(r"(?i)[-/]e(?:c|nc?\w*)?")
_SHELL_TAKES = re.compile(r"(?i)[-/](?:e[px]|i[nf]|o|w|cu|conf|se|ps|v)\w*")
_STARTS = re.compile(r"(?is)-([a-z]\w*)(?::(.*))?")
_ARGUMENT, _QUOTED = re.compile(r'(?:\\"|"(?:\\"|[^"])*"?|[^\s"])+'), re.compile(r'"[^"]*"?')
_OF_CMD = re.compile(r'(\d?>(?:>|&\d)?|<|&&?|\|\|?)|((?:"[^"]*"?|\^[\s\S]?|[^\s"^&|<>()])+)')
_ONLY_CMD_READS, _A_PROGRAM = re.compile(r"[%'()\r\n]"), re.compile(r'(?i)"[^"&<>()@^|]+\.(?:exe|com|bat|cmd)"[^"]*')
_MAY_NOT_RUN = re.compile(r"(?i)& '(?:if|for)'")
_TAKES_STRINGS = {"git": re.compile("submodule|rebase"), **dict.fromkeys(
    "npm npx pnpm pnpx yarn bunx concurrently".split(), re.compile(r"(?s)-c|--call(?:=.*)?|concurrently"))}
_NOTHING = re.compile(r"(?!)")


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
    return _composed(read(code) if level <= shellread._DEEPEST else None, source, LIVE in code, level)


def _composed(pipelines: list[Pipeline] | None, source: str, is_unsure: bool, level: int) -> Script:
    if pipelines is None or level > shellread._DEEPEST:
        return Script([], _without_quotes(source))
    script = Script(pipelines, _without_quotes(source) if is_unsure else "")
    for i, pipeline in enumerate(pipelines):
        for at, command in enumerate(pipeline.commands):
            command.scripts = list(_handed_on(pipeline, at, level + 1)) if command.words and not command.is_value else []
            if words := _runs_elsewhere(command):
                others = [other for other in pipeline.commands if other is not command]
                said = [p.said() for p in (*pipelines[command.begun : i], Pipeline([*others, Command(words)]))]
                command.scripts.append(Script([], _without_quotes(" ".join(said))))
            if any(script.unread for script in command.scripts):
                script.unread = script.unread or " ".join(word for p in pipelines for c in p.commands if c.is_value for word in c.words)
    script.pipelines = [told for pipeline in pipelines for told in _as_rules_know(pipeline)]
    return script


def _runs_elsewhere(command: Command) -> list[str]:
    """The words of a command that runs something in the folder its parameter names, but for that folder, which is no code.
    None of any other command."""
    args = command.args[shellread.program_at(command.args) :]
    if _MEANS.get(program("".join(args[:1]))) not in ("powershell", "start", "start-job"):
        return []
    kept = [word for before, word in zip(["", *args], args, strict=False) if not _ELSEWHERE.fullmatch(word)
            and (":" in before or not _ELSEWHERE.fullmatch(before))]
    return kept if len(kept) < len(args) else []


def _without_quotes(text: str) -> str:
    return _QUOTING.sub("", text).replace("\\", "/")


def _handed_on(pipeline: Pipeline, at: int, level: int) -> Iterator[shellread.Script]:
    """What the pipeline's command `at` gives to a shell, `cmd` or `Start-Process` to run, or to git and npm as a string."""
    command, source = pipeline.commands[at], pipeline.said()
    args = command.args[shellread.program_at(command.args) :]
    name, rest = _MEANS.get(program("".join(args[:1])), program("".join(args[:1]))), args[1:]
    if name == "iex":
        yield _script(" ".join(word for word in _its_own(rest) if not re.fullmatch("(?i)-c\\w*", word)) or _fed(pipeline, at), source, level)
    elif name == "powershell":
        yield from _given_to_powershell(program(args[0]), rest, _fed(pipeline, at), source, level)
    elif name == "cmd" and (n := next((i for i, word in enumerate(rest) if word[:2].lower() in ("/c", "/k", "/r")), None)) is not None:
        yield _given_to_cmd([rest[n][2:].strip(), *rest[n + 1 :]], source, level)
    elif name == "start":
        yield _composed([Pipeline([Command(_started(values(command)[len(command.args) - len(rest) :]))])], source, False, level)
    elif any(shellread.TAKES_CODE.fullmatch(program(word)) for word in args):
        for words in (args, [word.replace('"', "") for word in args]):
            yield from shellread._handed_over(Pipeline([Command(words, texts=[_fed(pipeline, at)] if at else [])]), 0, source, level)
    taker, others = _TAKES_STRINGS.get(name, _NOTHING), _HOLDS_A_MESSAGE if name == "git" else ()
    taken = next((i for i, word in enumerate(args) if word in others or taker.fullmatch(word)), None)
    if taken is not None and taker.fullmatch(option := args[taken]):
        given = args[taken : taken + 2 - ("=" in option)] if option[0] == "-" else rest
        yield from (shellread._script(re.sub(r"\A(?:--\w+=|-x)", "", word), source, level) for word in given if re.search(r"\s", word))


def _given_to_cmd(words: list[str], source: str, level: int) -> Script:
    """`cmd` gets one line, in which PowerShell puts quotes around a word with a blank outside its own. Of a line that begins
    with a quote it takes that one and the last away, unless the only two there are name a program."""
    line = " ".join(f'"{word}"' if re.search(r"\s", _QUOTED.sub("", word)) else word for word in words).strip()
    line = line if _A_PROGRAM.fullmatch(line) else re.sub(r'\A"(?:([\s\S]*)")?', r"\1", line)
    code, begins = "", True
    for sign, word in _OF_CMD.findall(re.sub(r"%[^%\s]+%", LIVE, line)):
        plain = re.sub(r'"([^"]*)"?|\^([\s\S]?)', r"\1\2", word).lstrip("@" * begins)
        code += {"&": ";"}.get(sign, sign) + " " if sign else "& " * begins + "'" + re.sub(f"([{_SINGLE}])", r"\1\1", plain) + "' "
        begins = sign[:1] in ("&", "|") if sign else False
    script = _script(code, source, level)
    script.unread = script.unread or (_without_quotes(source) if _ONLY_CMD_READS.search(_QUOTED.sub("", line)) or _MAY_NOT_RUN.search(code) else "")
    return script


def _started(groups: list[list[str]]) -> list[str]:
    """What `Start-Process` starts: the program, and the words that it finds in the line PowerShell makes of its arguments."""
    given: dict[str, list[str]] = {"fi": [], "ar": []}
    name = ""
    for word, *more in groups:
        option = None if name or more and ":" not in word else _STARTS.fullmatch(word)
        if option is None or option[2]:
            given.setdefault(option[1][:2].lower() if option else name or ("ar" if given["fi"] else "fi"), []).extend([option[2] if option else word, *more])
            name = ""
        elif not re.fullmatch(r"(?i)(?:wa|n[on]|p|l[ou]|us|verbo|wh|co|db|vb|de)\w*", option[1]):
            name = option[1][:2].lower()
    return ["".join(given["fi"]) or LIVE, *_arguments(" ".join(given["ar"]))]


def _arguments(line: str) -> list[str]:
    """The words of a line as a program on Windows finds them."""
    return [re.sub(r'(\\)?"', lambda quote: '"' if quote[1] else "", word) for word in _ARGUMENT.findall(line)]


def _fed(pipeline: Pipeline, at: int) -> str:
    """The text that command `at` is given by the one before it, `LIVE` for one that isn't written out."""
    before = pipeline.commands[at - 1] if at else Command(["echo"])
    name = program("".join(before.args[:1]))
    if name == "out-string" and at > 1:
        return _fed(pipeline, at - 1)
    return "\n".join(before.texts if before.is_value else before.args[1:] if _MEANS.get(name) == "echo" else [LIVE]) or LIVE * before.is_value


def _given_to_powershell(name: str, rest: list[str], fed: str, source: str, level: int) -> Iterator[Script]:
    options = iter(enumerate(rest))
    for at, word in options:
        is_option = word[:1] in ("-", "/")
        if _IS_ENCODED.fullmatch(word):
            yield Script([], ENCODED)
        if _RUNS_CODE.fullmatch(word) or not is_option and name == "powershell":
            code = " ".join(rest[at + is_option :])
            fed = fed if code in ("", "-") else code
            break
        if not is_option or re.fullmatch(r"(?i)[-/]f\w*", word):
            return
        if _SHELL_TAKES.fullmatch(word):
            next(options, None)
    if fed:
        yield _script(fed, source, level)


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


def _its_own(words: list[str]) -> list[str]:
    """`words` without what every command of PowerShell takes (`-ErrorAction Stop`), and a parameter's value as a word of its own."""
    parts = [part for word in words for found in [_AN_OPTION.fullmatch(word)] for part in (found.groups() if found else [word])]
    return [word for before, word in zip(["", *parts], parts, strict=False) if not any(map(_OF_EVERY_COMMAND.fullmatch, (before, word)))]


def _in_bash_words(args: list[str], is_worked_out: bool) -> list[str]:
    first = "".join(args[:1])
    name, means = program(first), _MEANS.get(program(first), "")
    if is_worked_out:
        at = next((i for i, word in enumerate(args) if _SET_BY_NAME.fullmatch(word)), None)
        return args if at is None else ["export", f"{args[at]}={''.join(args[at + 1 : at + 2])}", *args]
    if "--%" in args:
        at = args.index("--%")
        args = [*args[:at], *_arguments(" ".join(args[at + 1 :]))]
    if name in ("git", "gh"):
        begun = next((i for i, word in enumerate(args) if word in _HOLDS_A_MESSAGE), len(args)) + 1
        return [*args[:begun], *("message" if re.search(r"\s", word) or _IS_A_MESSAGE.fullmatch(before) else word
                                 for before, word in zip(args[begun - 1 :], args[begun:], strict=False))]
    if moves := _MOVES_BY_NAME.fullmatch(first):
        return ["cd", "".join(args[1:2] if moves[1] in ("/d", "/D") else moves[1] or LIVE)]
    rest = [part for word in args[1:] for found in [_AN_OPTION.fullmatch(word)] for part in (found.groups() if found else [word])]
    if means == "cd":
        rest = _its_own(rest)
        return ["cd", *(LIVE if word in ("-", "+") else word for word in rest[rest[0].lower() == "/d" if rest[1:] else 0 :])]
    if name == "set" and "=" in "".join(rest):
        return ["export", " ".join(rest)]
    if means in ("export", "unset"):
        at = next((i for i, word in enumerate(rest) if _IN_ENV.fullmatch(word)), None)
        if at is not None and (named := _IN_ENV.fullmatch(rest[at])):
            return ["unset", named[1]] if means == "unset" else ["export", f"{named[1]}={rest[-1] if at + 1 < len(rest) else LIVE}"]
    if name == "findstr":
        options = [found for word in rest for found in [_OF_FINDSTR.fullmatch(word)] if found]
        return ["grep", *["-r"] * any("s" in (found[1] or "").lower() for found in options), *(f"-e{found[2]}" for found in options if found[2]),
                *(word for word in rest if not _OF_FINDSTR.fullmatch(word))]
    if means in ("ls", "grep"):
        pattern = next((i + 1 for i, word in enumerate(rest) if re.fullmatch(r"(?i)-pat(?!h$)\w*", word)), None)
        kept = [f"-{before}={word}" if _WITH_A_VALUE.fullmatch(before) else word for before, word in zip(["", *rest], rest, strict=False)
                if word[:1] not in ("-", "/") or len(word) > 2 and word[0] == "/"]
        if means == "ls":
            return ["ls", *["-R"] * any(map(_BELOW.fullmatch, rest)), *kept]
        return ["grep", *(rest[pattern : pattern + 1] if pattern else []), *(word for word in kept if not pattern or word != "".join(rest[pattern : pattern + 1]))]
    return ["python" if means == "python" else first, *rest]


def read(command: str) -> list[Pipeline] | None:
    """Every pipeline of `command` in the order they run, None when it can't be read."""
    reader = _Reader(command)
    try:
        reader.statements()
    except (UnreadableError, RecursionError):
        return None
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

    def _takes(self, pattern: str | re.Pattern[str]) -> re.Match[str] | None:
        found = re.compile(pattern).match(self.text, self.at)
        self.at = found.end() if found else self.at
        return found

    def _must(self, pattern: str | re.Pattern[str]) -> re.Match[str]:
        if found := self._takes(pattern):
            return found
        raise UnreadableError

    def statements(self, closing: str = r"\Z") -> int:
        """Reads up to `closing`, and says how many there were."""
        count = 0
        while self._takes(_BREAKS) and not self._takes(closing):
            self._statement()
            count += 1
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
        if _ELSEWHERE_READ.match(self.text, self.at):
            raise UnreadableError
        if self._takes(_USING):
            return
        if word := self._takes(_WITH_A_BLOCK):
            if self._takes(_BRACKET):
                self._takes(_IN)
                self._parameters() if word["named"] else self._within(r"\)")
            if self._takes(_BRACE):
                self._clauses() if word["switch"] else self._within(r"\}")
        elif word := self._takes(_LEAVES):
            self._tells([word[1]])
        elif _VALUE_STARTS.match(self.text, self.at):
            words, is_plain = self._expression()
            left = self.text[start : self.at]
            if self._takes(_ASSIGNS):
                self._statement(joiner, assigned or left)
            else:
                texts = ["\n".join(words)] if is_plain else []
                self._chain(begun, joiner, assigned, Command(words, texts=texts, is_value=True, depth=self.depth, assigned=assigned))
        else:
            self._chain(begun, joiner, assigned, None)

    def _chain(self, begun: int, joiner: str, assigned: str, first: Command | None) -> None:
        """Pipelines joined by `&&` and `||`, the first with the value it may start with."""
        while True:
            pipeline = Pipeline([self._command(first, assigned)], joiner)
            while self._takes(_PIPE):
                pipeline.commands.append(self._command(None, assigned))
            if joiner and begun < len(self.done):
                self.done[begun].joiner = joiner
            if any(command.words for command in pipeline.commands):
                self.done.append(pipeline)
            if not (joined := self._takes(r"&&|\|\|")):
                self._takes("&")
                return
            joiner, begun, assigned, first = joined[0], len(self.done), "", None
            if self._takes(_LINES) and _VALUE_STARTS.match(self.text, self.at):
                self._statement(joiner)
                return

    def _command(self, value: Command | None, assigned: str) -> Command:
        command = value or Command(depth=self.depth, begun=len(self.done), assigned=assigned)
        if value is None and not self._takes(_CALLS) and self.here not in tuple("]<"):
            command.words.append(self._bare(is_literal=True))
        no_more_parameters = False
        while self._takes(_SPACES) and self.here and self.here not in "\r\n;|&)}":
            start = self.at
            if (command.words or value) and (redirect := self._takes(_REDIRECT)):
                command.is_merged |= "&" in redirect[0]
                if "&" not in redirect[0]:
                    self._takes(_SPACES)
                    command.is_quiet |= redirect[0][0] in "2*"
                    command.redirects.add(len(command.words))
                    command.written.append(len(command.words))
                    command.words.append("".join(self._argument()))
            elif value or self.here == "<":
                raise UnreadableError
            elif self._takes(_STOPS_PARSING):
                command.words += filter(None, ["--%", self._must(_VERBATIM)[0]])
            else:
                if is_listed := bool(command.words and self._takes(",") and self._takes(_LINES)):
                    command.listed.add(len(command.words))
                words = self._argument(is_listed or no_more_parameters)
                no_more_parameters |= self.text[start : self.at] == "--"
                command.listed |= set(range(len(command.words) + 1, len(command.words) + len(words)))
                command.words += words
        if not command.words and not value:
            raise UnreadableError
        return command

    def _argument(self, is_listed: bool = False) -> list[str]:
        """One word of a command, or those of a list that is written out. The strings of one that is worked out are told
        as a value before it."""
        if name := self._takes(_PARAMETER):
            word = name[0] if is_listed else "-" + name[0][1:]
            if name[0][-1] != ":" and self.here in tuple(_SINGLE + _DOUBLE):
                return [name[0] + self._bare()]
            if word[-1] == ":" and not is_listed and self._takes(_SPACES) and self.here not in ("", *"\r\n;|&)},"):
                first, *more = self._argument(is_listed=True)
                return [word + first, *more]
            return [word]
        if self._takes(_NEVER_OPENED):
            return ["]"]
        if not _WORKED_OUT.match(self.text, self.at):
            return [self._bare()]
        words, is_plain = self._operand()
        if not is_plain and any(word != LIVE for word in words):
            self._tells(words, is_value=True)
        return words or [""] if is_plain else [LIVE]

    def _bare(self, is_literal: bool = False) -> str:
        """A word that may hold quotes, variables and escapes. In a command's own name no variable is looked up."""
        start, word = self.at, self._pieces(_BARE)
        if self.at == start:
            raise UnreadableError
        return re.sub(rf"`([\s\S])|[{_SINGLE}{_DOUBLE}]", r"\1", self.text[start : self.at]) if is_literal and LIVE in word else word

    def _pieces(self, plain: re.Pattern[str]) -> str:
        """`plain` text, and what the escapes, the variables and, in a word, the strings between it come to."""
        found = list[str]()
        while True:
            if run := self._takes(plain):
                found.append(_DOUBLED.sub(r"\1", run[0]) if plain is _IN_DOUBLE else run[0])
            elif escaped := self._takes(_ESCAPED):
                found.append(chr(min(int(escaped[1], 16), 0x10FFFF)) if escaped[1] else _ESCAPES.get(escaped[2], escaped[2]))
            elif self.here == "$":
                found.append(self._dollar(may_double=plain is not _IN_LINES))
            elif plain is _BARE and self.here in tuple(_SINGLE + _DOUBLE):
                found.append(self._string())
            else:
                return "".join(found)

    def _string(self) -> str:
        if literal := self._takes(_HERE_LITERAL):
            return literal[1] or ""
        if lines := self._takes(_HERE_LINES):
            inner = _Reader(lines[1] or "", self.done, self.depth)
            return inner._pieces(_IN_LINES) + inner._must(r"\Z")[0]
        if literal := self._takes(_LITERAL):
            return re.sub(f"[{_SINGLE}]([{_SINGLE}])", r"\1", literal[1])
        self._must(f"[{_DOUBLE}]")
        return self._pieces(_IN_DOUBLE) + self._must(f"()[{_DOUBLE}]")[1]

    def _dollar(self, may_double: bool) -> str:
        """`$(…)` in a word or a string ends at its last bracket, whatever its quotes say, which `may_double`."""
        if not self._takes(r"\$\("):
            return LIVE if self._takes(_VARIABLE) else self._must(r"\$")[0]
        start, opened = self.at, 1
        while opened:
            opened += 1 if self._must(_BRACKETS)[0][-1] == "(" else -1
        code = self.text[start : self.at - 1]
        _Reader(_DOUBLED.sub(r"\1", code) if may_double else code, self.done, self.depth + 1).statements()
        return LIVE

    def _gives(self, closing: str) -> tuple[list[str], bool]:
        """What stands up to `closing`, as a value: its words when it is one that is written out."""
        begun = len(self.done)
        count = self._within(closing)
        own = [pipeline for pipeline in self.done[begun:] if pipeline.commands[0].depth == self.depth + 1]
        for pipeline in own:
            pipeline.commands[-1].feeds = True
        only = own[0].commands[0] if own and count == len(own) == len(own[0].commands) == 1 else Command()
        is_plain = only.texts != [] and not only.redirects and not only.assigned
        return ([*only.words], True) if is_plain else ([LIVE], False)

    def _expression(self, goes_on: re.Pattern[str] | None = None) -> tuple[list[str], bool]:
        """The strings in it, `LIVE` for what isn't one, and whether they are all it comes to."""
        words, is_plain = list[str](), True
        while True:
            while self._takes(_LINES) and not _NUMBER.match(self.text, self.at) and (unary := self._takes(_UNARY)):
                is_plain &= unary[0] == ","
            found, is_written = self._operand()
            words, is_plain = words + found, is_plain and is_written
            self._takes(r"\+\+|--")
            if not (joined := self._takes(goes_on or _GOES_ON)):
                return words, is_plain
            is_plain &= joined[0][-1] == ","

    def _operand(self) -> tuple[list[str], bool]:
        words, is_plain = [LIVE], False
        if _STRING.match(self.text, self.at):
            words, is_plain = [self._string()], True
        elif number := self._takes(_NUMBER):
            words, is_plain = [number[0]], True
        elif opened := self._takes(rf"[$@]?\({_LINES.pattern}"):
            if opened[0][0] == "(" and (_WITH_A_BLOCK.match(self.text, self.at) or _LEAVES.match(self.text, self.at)):
                raise UnreadableError
            words, is_plain = self._gives(r"\)")
        elif self._takes(r"@\{"):
            self._table()
        elif self._takes(r"\{"):
            self._gives(r"\}")
        elif self._takes(_TYPE):
            words = []
            if (self.here == "[" or not _MEMBER.match(self.text, self.at)) and self._takes(_SPACES) and (
                    self.here not in tuple(",!") and _VALUE_STARTS.match(self.text, self.at)):
                words = self._operand()[0]
        elif not self._takes(_VARIABLE):
            self._must(_SPLAT)
        while member := self._takes(_MEMBER):
            is_plain = False
            if member[1]:
                words = words + self._expression()[0]
                self._must(_CLOSES["["])
                continue
            if self.here in tuple(_SINGLE + _DOUBLE):
                self._string()
            elif not self._takes(r"\w+"):
                words = words + self._operand()[0]
            if self._takes(r"\{"):
                words = words + self._gives(r"\}")[0]
            elif self._takes(r"\(") and not self._takes(_CLOSES["("]):
                words = words + self._expression()[0]
                self._must(_CLOSES["("])
        return words, is_plain

    def _table(self) -> None:
        """A hashtable: what a key is given can be any statement."""
        self.depth += 1
        while self._takes(_BREAKS) and not self._takes(r"\}"):
            start = self.at
            if not self._takes(_KEY):
                self._operand()
            key = self.text[start : self.at]
            self._must(_ASSIGNS)
            self._statement(assigned=key)
        self.depth -= 1

    def _parameters(self) -> None:
        self.depth += 1
        while not self._takes(r"\)"):
            if self._takes("="):
                self._tells(self._expression(_OPERATOR)[0], is_value=True)
            elif not self._takes(_TYPE):
                self._must(r"[^=()\[\]#<]+|[#<]")
                self._takes(_LINES)
        self.depth -= 1

    def _clauses(self) -> None:
        while self._takes(_BREAKS) and not self._takes(r"\}"):
            self._argument()
            self._must(_BRACE)
            self._within(r"\}")
