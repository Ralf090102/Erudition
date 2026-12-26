"""What the page says of a shell command an agent ran.

The personal account reads the command's `first_line`. Any other account
reads its `named` form: an argument, a script or a package can carry a
client's name, so every word of it comes from the lists below, and `a script`
and `a command` stand for the rest. `is_routine` parts the commands that only
look around from those worth a row of their own.
"""

from __future__ import annotations

import itertools
import re
import shlex
from collections.abc import Iterator
from functools import lru_cache
from typing import NamedTuple

from erudition import shellread
from erudition.redact import redact
from erudition.shellread import LIVE, Command, Pipeline

_MARK = "\ue001"
"""Opens the words that `_spelled` writes for what `shellread.read` leaves out."""
AND, OR, BEHIND, OPEN, CLOSE, WITHIN, FUNCTION, CASE, PATTERN, ESAC = (
    f"{_MARK}{name}" for name in ("and", "or", "behind", "open", "close", "within", "function", "case", "pattern", "esac"))
"""How two commands are joined, where a group begins and ends, where each `$(…)` begins, and a function's or a `case`'s parts."""
DESCRIPTOR = f"{_MARK}fd"
"""Opens the number a redirect such as `2>&1` or `3>&-` leads to."""
BRACE = "\ue002"
"""Stands for a `{` that the shell makes several words of, as in `{a,b}.md`."""

LINE_LIMIT = 200
READ_LIMIT = 1000
"""How much of a line is read for its secrets, well past the `LINE_LIMIT` that
is shown: a line can hold a whole file."""
LONGEST_COMMAND = 20_000
"""A longer command isn't read."""
RUNS_NAMED = 3
"""How many programs that run one another are named, as in `uv run python -m pytest`."""
SCRIPT, UNNAMED = "a script", "a command"

KNOWN_TOOLS = frozenset(
    "git gh uv uvx python python3 pip pytest ruff mypy node npm npx pnpm yarn bun deno cargo rustc go make docker kubectl helm "
    "terraform erudition claude ls cat head tail grep rg find sed awk wc sort cut tr echo printf mkdir rm cp mv touch chmod ln "
    "curl wget jq tar unzip zip diff open which pwd date sleep ps kill ssh scp rsync brew sqlite3 psql".split())
SUBCOMMANDS = {program: frozenset(words.split()) for program, words in {
    "git": "status diff log add commit push pull fetch switch checkout branch merge rebase stash show worktree tag restore reset "
           "remote clone",
    "gh": "pr issue run repo api release workflow auth",
    "uv": "run sync add remove lock pip tool venv build publish",
    "npm": "install ci run test exec publish view ls update audit",
    "pnpm": "install add run test exec build dlx",
    "yarn": "install add run test build",
    "cargo": "build test run check clippy fmt add publish",
    "docker": "build run compose ps exec logs pull push images stop",
    "kubectl": "get describe apply delete logs exec rollout port-forward config",
    "erudition": "ui doctor bootstrap upgrade lint render hook access zone digest",
}.items()}
_RUNNERS = {("uvx", ""), ("npx", ""), ("uv", "run"), ("pnpm", "exec"), ("pnpm", "dlx"), ("npm", "exec"), ("python", "-m"),
            ("python3", "-m")}
"""The programs, or a program and its word, that run the program named next."""

SHELL_WRAPPERS = ("env", "sudo", "timeout", "nice", "exec", "command")
WRAPPER_VALUE_FLAGS = ("-u", "-g", "-C", "-n", "-s", "-k")
_RUNNER_VALUE_FLAGS = ("--with", "--from", "--python", "-p", "--package", "--group", "--extra", "--project", "--directory")
_VALUE_FLAGS = {
    "git": ("-C", "-c", "--git-dir", "--work-tree"), "gh": ("-R", "--repo"), "kubectl": ("-n", "--namespace", "--context"),
    "docker": ("-H", "--context"), "uv": ("--project", "--directory"),
}
_SHELL_WORDS = frozenset("if then else elif while until do ! { time nohup".split())
_RUNS_NOTHING = frozenset(
    "cd pushd popd export set unset source . read wait trap true false : test [ [[ fi done } esac case in for select function return exit "
    "continue break".split())
_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\+?=.*", re.DOTALL)

ROUTINE = frozenset(
    "ls cat head tail grep egrep fgrep rg find sed awk wc sort cut tr uniq echo printf mkdir cp mv touch chmod ln which pwd date "
    "sleep ps jq diff cmp basename dirname realpath stat file tree du od type".split())
ROUTINE_GIT = frozenset(
    "status diff log show add fetch pull switch checkout branch merge worktree remote tag rev-parse ls-files blame".split())
_NEVER_ROUTINE = {program: tuple(options.split()) for program, options in {
    "sed": "-i -I --in-place -f --file",
    "sort": "-o --output --compress-program",
    "find": "-delete -exec -execdir -ok -okdir -fprint -fprint0 -fprintf -fls",
    "awk": "-f --file -i --include -e --source -E --exec -l --load -d --dump-variables -o --pretty-print -p --profile",
    "rg": "--pre --hostname-bin",
    "tree": "-o",
    "file": "-C --compile",
    "printf": "-v",
    "git diff": "--output",
    "git log": "--output",
    "git show": "--output",
    "git checkout": "-f --force -B -m --merge --orphan --ours --theirs -p --patch --pathspec-from-file",
    "git switch": "-f --force -C --force-create -m --merge --orphan --discard-changes",
    "git branch": "-d -D --delete -m -M --move -C -f --force",
    "git tag": "-d --delete -f --force",
    "git merge": "--abort --quit -X --strategy-option -s --strategy --autostash",
    "git pull": "-r --rebase -f --force --upload-pack -X --strategy-option -s --strategy --autostash",
    "git fetch": "-f --force --upload-pack",
    "git worktree": "-f --force -B",
}.items()}
"""The options of a routine program that destroy work, put it aside, write a
file or run what the command doesn't show, in each of their spellings."""
_NEVER_ROUTINE_GIT = ("-c", "--config-env", "--exec-path")
_REMOTE_LOOKS = ("show", "get-url")
_WORKTREE_LOSES = ("remove", "prune")
_RUNS_WHAT_IT_HOLDS = frozenset("source . trap case function".split())
_NEVER_STARTS_ROUTINE = frozenset(("sudo", "exec"))
_ANSWERS_BY_FAILING = frozenset("grep egrep fgrep rg diff cmp which".split())
_BARE_FILES = r"(?:GNU)?[Mm]akefile|[A-Z][a-z]+file|[Jj]ustfile|LICEN[CS]E|README|CHANGELOG|CONTRIBUTING|COPYING|NOTICE|VERSION|CODEOWNERS"
_A_PATH = re.compile(
    rf"\.{{1,2}}(?:/.*)?|[~:/].*|.*/|.*\.(?=\w*[^\W\d_])\w+|(?:.*/)?(?:{_BARE_FILES})|.*[{LIVE}{BRACE}*?\[].*", re.DOTALL)
"""What `git checkout` takes for files; a name of a folder without a slash
reads like a branch's (`threw_files_away`)."""
_THREW_FILES_AWAY = re.compile(r"^Updated \d+ paths? from ", re.MULTILINE)
_REFSPEC_WRITES = re.compile(r"\+.*|(?!https?://).*:.*", re.DOTALL)

_PROGRAMS_HEED = re.compile(
    r"\w*PATH|(?:c|f|man|module_|mail)?path|HOME|SHELL|I?FS|B?ENV|BASH\w*|ZDOTDIR|PS\d|PROMPT\w*|D?Y?LD_\w+|GIT\w*|SSH\w*|XDG_\w+|LESS\w*|"
    r"\w*(?:PAGER|EDITOR|OPTIONS|OPTS|PRELOAD|CONFIG|CONF)|VISUAL|TMPDIR|READNULLCMD|NULLCMD")
"""The variables that change what a later program does or which one runs."""
_ONLY_HOW_IT_LOOKS = re.compile(r"LC_\w+|LANG|LANGUAGE|TZ|NO_COLOR|CLICOLOR|TERM|COLUMNS|LINES")
"""The variables a routine command may hand to a program."""
_OF_THE_SHELL_ALONE = {"read": ("IFS",), "cd": ("CDPATH",)}

_SED_ADDRESS = rf"(?:\d+|\$|{LIVE}(?:\w+|\{{\w+\}})|/(?:[^/\\\n{LIVE}]|\\.)*+/[IM]*)"
_SED_LOOKS = re.compile(rf"""(?:
      [\s;}}]++
    | (?:{_SED_ADDRESS}(?:,[ ]*[+~]?{_SED_ADDRESS}|~\d+)?)?[ ]*!?[ ]*(?:
        [{{=dDgGhHnNpPxzF]
      | [qQlL][ ]*\d*
      | (?:[btT:][ ]*[\w.-]*|[aicrR][^\n]*)(?=[\n;]|$)
      | [sy](?P<by>[^\w\s\\{LIVE}])(?:(?!(?P=by))[^\\\n]|\\[\s\S])*+(?P=by)(?:(?!(?P=by))[^\\]|\\[\s\S])*+(?P=by)[gpiIMm\d]*
      )[ ]*(?=[\n;}}]|$|(?<=\{{))
    )*+""", re.VERBOSE)
"""A script of sed's that writes no file (`w`, `W`) and runs nothing (`e`)."""
_AWK_PIECE = re.compile(r"""
      (?P<text>"(?:[^"\\]|\\[\s\S])*") | (?P<comment>\#[^\n]*) | (?P<word>[$\w]+) | (?P<blank>[ \t]+|\\\n)
    | \|\| | && | \+\+ | -- | [\s\S]""", re.VERBOSE)
_AWK_PATTERN = re.compile(r"/(?:[^/\\\n]|\\.)*/")
_AWK_BEFORE_A_PATTERN = frozenset(("print", "printf", "return", "in", "case", "else", "do"))


def first_line(command: str) -> str:
    """The first line that isn't blank, its secrets masked before it is cut
    at `LINE_LIMIT`, so one at the cut is still recognised. A word that
    reaches past `READ_LIMIT` is left out whole. "…" stands for the rest of
    the line and for further lines."""
    lines = [line.strip() for line in command.split("\n") if line.strip()]
    line = lines[0] if lines else ""
    read = line if len(line) <= READ_LIMIT else line[:READ_LIMIT].rpartition(" ")[0].rstrip()
    said = redact(read).text
    if not said:
        return UNNAMED
    return said[:LINE_LIMIT] + "…" if len(said) > LINE_LIMIT or read != line or len(lines) > 1 else said


@lru_cache(maxsize=1)
def pipelines(command: str) -> list[Pipeline] | None:
    """The command as `shellread.read` reads it once `_spelled`; None too for
    one longer than `LONGEST_COMMAND`. The latest is kept, for all that is
    asked of it."""
    if len(command) > LONGEST_COMMAND:
        return None
    spelled = _spelled(command)
    return None if spelled is None else shellread.read(spelled)


class _UnreadableError(Exception):
    pass


_NEEDS_SPELLING = re.compile(r"[()&{`#]|\|\||<>|\[\[")
_STOP = re.compile(r"""
      \\[\s\S]? | '[^']*' | \$'(?:[^'\\]|\\[\s\S])*+' | \$?" | `
    | \$?\(\([^()'"`\\\n]*\)\) | \$\( | [<>=]\( | \(\s*\) | [()]
    | <<< | <<(?P<tabs>-?)[ \t]* | <> | <& | &>>? | >>?&[ \t]*(?P<to>\d+-?|-)(?![^\s;&|()<>]) | >>?& | >\|
    | && | \|\| | \|& | ;;&? | [;&|\n]
    | \[\[(?=\s) | (?<!\$)\{(?=[^\s;&|()<>]*(?:,|\.\.)) | \# | \b(?:case|esac|function)\b""", re.VERBOSE)
_STOP_IN_QUOTES = re.compile(r"""\\[\s\S]? | \$\(\([^()'"`\\\n]*\)\) | \$\( | ["`]""", re.VERBOSE)
_SIMPLE = r"""(?:[^\s'"`$\\;&|()<>]|'[^']*'|"(?:[^"`$\\]|\$\w+|\$\{\w+\})*"|\$\w+|\$\{\w+\})"""
_TEST = re.compile(rf"\[\[\s(?:{_SIMPLE}|[ \t|&()<>]|\$(?=[\s)|])){{1,400}}?\s\]\](?![^\s;&|()<>])")
_LIST = re.compile(rf"=\((?:{_SIMPLE}|\s)*+\)(?![^\s;&|()<>])")
_CASE_OF = re.compile(rf"case\s+{_SIMPLE}++\s+in(?=\s)")
_PATTERNS = re.compile(rf"(?:{_SIMPLE}|[\s|(])*+")
_FUNCTION = re.compile(r"function\s+[^\s;&|()<>'\"`$\\]+(?:\s*\(\s*\))?")
_NAMES = re.compile(r"[A-Za-z_]\w*")


class _Case(NamedTuple):
    """A `case` that goes on: the brackets around it, and where its next
    pattern begins, in what is written and in the text; there -1 in the
    commands of one."""

    groups: int
    written: int
    pattern: int


class _Spelling:
    """Writes a command again with words for what `shellread.read` drops: how
    its commands are joined, where a group begins and ends, a function's
    definition, what a redirect leads to. What only asks or counts (`[[ … ]]`,
    `(( … ))`, a list, the patterns of a `case`) becomes a word that runs
    nothing, when all in it is plain. The two must agree on what is quoted, so
    it goes through quotes, `$(…)` and heredocs as `shellread` does."""

    def __init__(self, text: str) -> None:
        self.text, self.at = text, 0
        self.out: list[str] = []
        self.heredocs: list[tuple[str, bool, bool]] = []

    def code(self, closing: str = "") -> None:
        """What a shell runs, to the `)` that is `closing`, or to the end."""
        first, glued, groups = True, False, 0
        cases: list[_Case] = []
        while True:
            stop = _STOP.search(self.text, self.at)
            plain = self.text[self.at : stop.start() if stop else len(self.text)]
            named = first and _is_a_name(plain)
            if plain:
                self.out.append(plain)
                first, glued = first and _SHELL_WORDS.issuperset(plain.split()), not plain[-1].isspace()
            if stop is None:
                if closing or groups or cases or self.heredocs:
                    raise _UnreadableError
                return
            said, self.at = stop.group(), stop.end()
            waiting = cases[-1] if cases and cases[-1].groups == groups and cases[-1].pattern >= 0 else None
            if said == "#" and not glued:
                line = self.text.find("\n", self.at)
                self.at = len(self.text) if line < 0 else line
            elif said in ("&&", "||", "&"):
                self._mark({"&&": AND, "||": OR, "&": BEHIND}[said])
                first, glued = True, False
            elif said in (";", "|", ">|", "|&", ";;", ";;&"):
                self.out.append({"|&": f" 2>{DESCRIPTOR}1 |", ";;&": ";;"}.get(said, said))
                first, glued = said != ">|", False
                if said.startswith(";;") and cases:
                    cases[-1] = _Case(groups, len(self.out), self.at)
            elif said == "\n":
                self.out.append(said)
                self._bodies()
                first, glued = True, False
            elif said == ")" and waiting:
                if not _PATTERNS.fullmatch(self.text, waiting.pattern, stop.start()):
                    raise _UnreadableError
                del self.out[waiting.written:]
                self._mark(PATTERN)
                cases[-1], first, glued = waiting._replace(pattern=-1), True, False
            elif said == "(" and waiting:
                continue
            elif said == ")":
                if groups:
                    groups, first, glued = groups - 1, False, False
                    self.out.append(f" ;{CLOSE} )")
                elif closing:
                    self.out.append(said)
                    return
                else:
                    raise _UnreadableError
            elif said == "case" and first and not glued and (of := _CASE_OF.match(self.text, stop.start())):
                self.at = of.end()
                self._mark(CASE)
                cases.append(_Case(groups, len(self.out), self.at))
            elif said == "esac" and first and cases:
                cases.pop()
                self.out.append(f" ;{ESAC} ")
                first = False
            elif said == "function" and first and not glued and (defined := _FUNCTION.match(self.text, stop.start())):
                self.at = defined.end()
                self._mark(FUNCTION)
                first, glued = True, False
            elif said.startswith("(") and said.endswith(")") and said[1:-1].strip() == "":
                self._mark(FUNCTION)
                first, glued = True, False
            elif said.startswith("((") and first and not any(map(_PROGRAMS_HEED.fullmatch, _NAMES.findall(said))):
                self.out.append(":")
                first = False
            elif said.startswith("((") and not first:
                self.out.append("x")
            elif said.startswith("("):
                self.at = stop.start() + 1
                self.out.append(f"( {OPEN};")
                groups, first, glued = groups + 1, True, False
            elif said == "=(" and named and (listed := _LIST.match(self.text, stop.start())):
                self.at = listed.end()
                self.out.append("=x")
                glued = True
            elif said == "[[" and first and (test := _TEST.match(self.text, stop.start())):
                self.at = test.end()
                self.out.append("[ x ]")
                first = False
            elif stop["to"]:
                self.out.append(f">{DESCRIPTOR}{stop['to']}")
                first, glued = False, True
            elif said.startswith("&>") or said in (">&", ">>&"):
                is_numbered = glued and plain[-1:].isdigit() and said[0] == ">"
                self.out.append(f"{'' if is_numbered else ' 2>/dev/null '}{'>>' if '>>' in said else '>'}")
                first, glued = False, False
            elif said == "<>":
                self.out.append(">")
                first, glued = False, False
            elif said.startswith("<<") and said != "<<<":
                self._heredoc(stop)
                first, glued = False, False
            elif said == "\\\n":
                self.out.append(said)
            else:
                self._word(said, "code")
                first, glued = False, said != "<&"

    def _mark(self, mark: str) -> None:
        self.out.append(f" ;{mark}; ")

    def _word(self, said: str, where: str) -> None:
        """A part of a word: a quote, an expansion or a character."""
        if said.startswith("$(("):
            self.out.append("$n")
        elif said in ("$(", "<(", ">(", "=("):
            self.out.append("<(" if said == "=(" else said)
            self._mark(WITHIN)
            self.code(")")
        elif said.endswith('"') and where == "code":
            self.out.append(said)
            self.quoted('"')
        elif said == "`":
            end = self.text.find("`", self.at)
            inside = self.text[self.at : end]
            if end < 0 or "\\" in inside and _NEEDS_SPELLING.search(inside):
                raise _UnreadableError
            self.out.append(f"` ;{WITHIN}; {_spell(inside)}`")
            self.at = end + 1
        elif said == "\\" or said == "'":
            raise _UnreadableError
        else:
            self.out.append(BRACE if said == "{" else said)

    def quoted(self, end: str) -> None:
        """What stands in double quotes, to the `end` of them, or in a
        heredoc, to its end."""
        while stop := _STOP_IN_QUOTES.search(self.text, self.at):
            self.out.append(self.text[self.at : stop.start()])
            said, self.at = stop.group(), stop.end()
            if said == end:
                self.out.append(said)
                return
            self._word(said, "quotes")
        if end:
            raise _UnreadableError
        self.out.append(self.text[self.at :])

    def _heredoc(self, stop: re.Match[str]) -> None:
        delimiter = re.compile(r"""(?:\\[\s\S]|'[^']*'|"[^"]*"|[^\\'"\s;&|<>()])*""").match(self.text, self.at)
        assert delimiter is not None
        self.at = delimiter.end()
        said = re.sub(r"""\\([\s\S])|'([^']*)'|"([^"]*)\"""", lambda m: next(filter(None, m.groups()), ""), delimiter.group())
        self.heredocs.append((said, said != delimiter.group(), bool(stop["tabs"])))
        self.out.append(stop.group() + delimiter.group())

    def _bodies(self) -> None:
        """The heredocs that begin after this line."""
        waiting, self.heredocs = self.heredocs, []
        for delimiter, is_quoted, tabs in waiting:
            start = self.at
            while True:
                if self.at >= len(self.text):
                    raise _UnreadableError
                begun = self.at
                stop = self.text.find("\n", begun)
                line, self.at = (self.text[begun:], len(self.text)) if stop < 0 else (self.text[begun:stop], stop + 1)
                if (line.lstrip("\t") if tabs else line) == delimiter:
                    break
            body = self.text[start:begun]
            self.out.append(body if is_quoted else _spell(body, is_code=False))
            self.out.append(self.text[begun : self.at])


def needs_spelling(command: str) -> bool:
    """Whether `shellread.read` would drop something that `pipelines` tells."""
    return _NEEDS_SPELLING.search(command) is not None


def _spelled(command: str) -> str | None:
    """`command` for `shellread.read`; None for one that can't be read."""
    command = re.sub(f"[{_MARK}{BRACE}]", "?", command.replace("\r\n", "\n"))
    if not needs_spelling(command):
        return command
    try:
        return _spell(command)
    except (_UnreadableError, RecursionError):
        return None


def _spell(text: str, is_code: bool = True) -> str:
    spelling = _Spelling(text)
    if is_code:
        spelling.code()
    else:
        spelling.quoted("")
    return "".join(spelling.out)


def _is_a_name(plain: str) -> bool:
    """Whether the words so far end in a variable's name, as before the list
    in `files=(a b)`."""
    words = plain.split()
    return bool(words) and not plain[-1].isspace() and re.fullmatch(r"[A-Za-z_]\w*\+?", words[-1]) is not None and _SHELL_WORDS.issuperset(
        words[:-1])


def is_routine(command: str) -> bool:
    """Whether every part of the command runs a program of `ROUTINE`, git
    with a word of `ROUTINE_GIT`, or nothing, and none has a form that can
    destroy work, hides a write or prints every variable. One that can't be
    read isn't routine."""
    parts = _judged(command)
    return any(not is_a_mark(part.words[0]) for part, _ in parts) and all(is_so for _, is_so in parts)


def threw_files_away(command: str, result: str) -> bool:
    """Whether the command's result says that git put a file of the working
    folder back, which only a `git checkout` of files does."""
    return "checkout" in command and bool(_THREW_FILES_AWAY.search(result)) and any(
        _git_words(words)[:1] == ["checkout"] for part in _parts(command) if (words := _from_program(_arguments(part))))


def answers_by_failing(command: str) -> bool:
    """Whether the exit code 1 of the last program the command runs is an
    answer: nothing was found, or the two differ."""
    found = pipelines(command) or []
    nested = {id(inner) for pipeline in found for part in pipeline.commands for inner in part.inner}
    last = [pipeline.commands[-1] for pipeline in found
            if id(pipeline) not in nested and pipeline.commands[-1].words[:1] not in ([], [CLOSE])][-1:]
    words = _from_program(_arguments(last[0])) if last else []
    return bool(words) and (_own_name(words[0]) in _ANSWERS_BY_FAILING or _git_words(words)[:1] == ["diff"])


def is_a_mark(word: str) -> bool:
    return word.startswith(_MARK)


def _parts(command: str) -> list[Command]:
    return [part for pipeline in pipelines(command) or [] for part in pipeline.commands if part.words]


@lru_cache(maxsize=1)
def _judged(command: str) -> list[tuple[Command, bool]]:
    """Each part of the command, and whether it is routine."""
    return [(part, _is_routine_part(part)) for part in _parts(command)]


def _arguments(part: Command) -> list[str]:
    """The part's words but for those of its output redirects: where each
    goes, and the descriptor's number before it, as in `2>&1`. An empty word
    is a line joined to the next, or an option's value."""
    numbers = {at - 1 for at in part.written if at and part.words[at - 1].isdigit()}
    return [word for at, word in enumerate(part.words)
            if at not in part.written and at not in numbers and (word or at and part.words[at - 1].startswith("-"))]


def _own_name(program: str) -> str:
    """The name of a program of the system's; one given by any other path is
    a program of its own."""
    return re.sub(r"^(?:/usr)?/bin/", "", program)


def _is_routine_part(part: Command) -> bool:
    if any(part.words[at] != "/dev/null" and not part.words[at].startswith(DESCRIPTOR) for at in part.written):
        return False
    words = _arguments(part)
    told = _past_starters(words)
    if not _starts_plainly(words[: len(words) - len(told)], told[0] if told else ""):
        return False
    if not told:
        return "env" not in words
    if told[0] in _RUNS_NOTHING or is_a_mark(told[0]):
        return told[0] != FUNCTION and _tells_only_the_shell(told)
    program, given = _own_name(told[0]), told[1:]
    if program == "git":
        return not any(BRACE in word for word in told) and _is_routine_git(told)
    return program in ROUTINE and not _has_option(given, _NEVER_ROUTINE.get(program, ())) and not (
        program in _WRITES_BY_ITS_WORDS and _WRITES_BY_ITS_WORDS[program](given))


def _starts_plainly(before: list[str], program: str) -> bool:
    """Whether what stands before the program hides nothing: no other user,
    no command as text (`env -S`), and no variable that the program or a
    later one acts on."""
    if not _NEVER_STARTS_ROUTINE.isdisjoint(before) or "env" in before and _has_option(before, ("-S", "--split-string")):
        return False
    names = [found[1] for word in before if (found := _ASSIGNMENT.fullmatch(word))]
    if program and program not in _RUNS_NOTHING:
        return all(map(_ONLY_HOW_IT_LOOKS.fullmatch, names))
    return not any(map(_PROGRAMS_HEED.fullmatch, (name for name in names if name not in _OF_THE_SHELL_ALONE.get(program, ()))))


def _tells_only_the_shell(words: list[str]) -> bool:
    """Whether one of the shell's own words changes nothing that a later
    program acts on, and doesn't print every variable, a token's too."""
    word, given = words[0], words[1:]
    if is_a_mark(word):
        return not given
    if word == "export":
        names = [one.partition("=")[0] for one in given if not one.startswith("-")]
        return bool(names) and all(map(_ONLY_HOW_IT_LOOKS.fullmatch, names))
    if word == "set":
        return bool(given) and "allexport" not in given and not _has_option(given, ("-a", "-k"))
    return word not in _RUNS_WHAT_IT_HOLDS and not (
        word in ("for", "select", "read", "unset") and any(map(_PROGRAMS_HEED.fullmatch, given)))


def _git_words(words: list[str]) -> list[str]:
    """A git command's words from its subcommand on; none for another's."""
    return _past_flags(words[1:], _VALUE_FLAGS["git"]) if _own_name(words[0]) == "git" else []


def _is_routine_git(words: list[str]) -> bool:
    told = _git_words(words)
    if not told or told[0] not in ROUTINE_GIT or _has_option(words[: len(words) - len(told)], _NEVER_ROUTINE_GIT):
        return False
    subcommand, given = told[0], told[1:]
    if _has_option(given, _NEVER_ROUTINE.get(f"git {subcommand}", ())):
        return False
    operands = [word for word in given if word == "-" or not word.startswith("-")]
    if subcommand == "checkout":
        at_most = 2 if _has_option(given, ("-b",)) else 1
        return "--" not in given and 0 < len(operands) <= at_most and not any(map(_A_PATH.fullmatch, operands))
    if subcommand in ("fetch", "pull"):
        return not any(map(_REFSPEC_WRITES.fullmatch, operands))
    if subcommand == "remote":
        return not operands or operands[0] in _REMOTE_LOOKS
    return subcommand != "worktree" or not operands or operands[0] not in _WORKTREE_LOSES


def _has_option(words: list[str], options: tuple[str, ...]) -> bool:
    """Whether a word is one of the options: as it is, with its value
    (`--output=x`), cut short (`--del`) or among other letters (`-rD`)."""
    letters = {option[1] for option in options if len(option) == 2}
    for word in words:
        name = word.partition("=")[0]
        if name in options or BRACE in word and re.search(rf"^(?:-|{BRACE}(?:.*[{BRACE},])?-)", word):
            return True
        if name.startswith("--"):
            if name != "--" and any(option.startswith(name) for option in options):
                return True
        elif name.startswith("-") and not letters.isdisjoint(name[1:]):
            return True
    return False


def _sed_writes(words: list[str]) -> bool:
    """Whether a script of sed's does more than print and change lines, or
    isn't clear."""
    scripts, operands, waiting = [], [], iter(words)
    for word in waiting:
        if word in ("-e", "--expression") or re.fullmatch(r"-[nErsuz]+e", word):
            scripts.append(next(waiting, ""))
        elif word.startswith(("-e", "--expression=")):
            scripts.append(word.removeprefix("--expression=").removeprefix("-e"))
        elif not word.startswith("-"):
            operands.append(word)
    return not _SED_LOOKS.fullmatch("\n".join(scripts or operands[:1]))


def _uniq_writes(words: list[str]) -> bool:
    """Whether uniq is given a second file, which it writes."""
    files = [word for at, word in enumerate(words)
             if (word == "-" or not word.startswith("-")) and words[at - 1 : at] not in (["-f"], ["-s"], ["-w"])]
    return len(files) > 1 or any(BRACE in file for file in files)


def _awk_writes(words: list[str]) -> bool:
    """Whether an awk script runs a program, reads from one or writes to a
    file: a `>` in what is printed is a file's unless it stands in brackets."""
    script = next((word for at, word in enumerate(words) if not word.startswith("-") and words[at - 1 : at] not in (["-F"], ["-v"])), "")
    if re.fullmatch(rf"\s*{LIVE}\S*\s*", script):
        return True
    at, depth, printing, ended, last = 0, 0, False, False, ""
    while piece := _AWK_PIECE.match(script, at):
        said, kind = piece.group(), piece.lastgroup
        if said == "/" and not ended and (pattern := _AWK_PATTERN.match(script, at)):
            piece, said, kind = pattern, "", "text"
        at = piece.end()
        if kind in ("comment", "blank") or said in ("++", "--"):
            continue
        if said in ("system", "getline", "|", "@", '"', "\\") or said == ">" and printing and not depth:
            return True
        depth += (said == "(") - (said == ")")
        if said in ("print", "printf"):
            printing, depth = True, 0
        elif said in (";", "}") or said == "\n" and last not in (",", "&&", "||"):
            printing = False
        ended = kind == "text" or kind == "word" and said not in _AWK_BEFORE_A_PATTERN or said in (")", "]")
        last = said
    return False


_WRITES_BY_ITS_WORDS = {"sed": _sed_writes, "uniq": _uniq_writes, "awk": _awk_writes}


def named(command: str) -> str:
    """The first part of the command that isn't routine, or the first of all
    when each is: its program, with its subcommand and the program it runs in
    turn, each only when its list knows it."""
    parts = sorted(_judged(command), key=lambda judged: judged[1])
    told = (_part(_arguments(part)) for part, _ in parts)
    return next(filter(None, told), "") or (UNNAMED if parts else _first_named(command))


def _first_named(command: str) -> str:
    """The first program the command names, also one that can't be read whole."""
    for line in re.sub(r"\\\r?\n", " ", command[:LONGEST_COMMAND]).split("\n"):
        if line.lstrip().startswith("#"):
            continue
        part: list[str] = []
        for word in itertools.chain(_words(line), ";"):
            if not word or set(word) - set("();&|"):
                part.append(word)
            elif said := _part(part):
                return said
            else:
                part = []
    return UNNAMED


def _words(line: str) -> Iterator[str]:
    """The line's words as a shell splits them; at an unclosed quote, those before it."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split, lexer.commenters = True, ""
    try:
        yield from lexer
    except ValueError:
        return


def _part(words: list[str]) -> str:
    """What one command of the line is said as; "" when it names no program."""
    said: list[str] = []
    while len(said) < RUNS_NAMED and (words := _from_program(words)):
        program, words = re.split(r"[\\/]", words[0])[-1], words[1:]
        if program not in KNOWN_TOOLS:
            return " ".join([*said, SCRIPT])
        if (program, "") not in _RUNNERS:
            words = _past_flags(words, _VALUE_FLAGS.get(program, ()))
            word, words = words[0] if words else "", words[1:]
            runs = (program, word) in _RUNNERS
            if runs or word in SUBCOMMANDS.get(program, ()):
                program = f"{program} {word}"
            if not runs:
                return " ".join([*said, program])
        said.append(program)
        words = _past_flags(words, _RUNNER_VALUE_FLAGS)
    return " ".join(said)


def _from_program(words: list[str]) -> list[str]:
    """The words from the program on, past what starts it; none when no
    program follows."""
    words = _past_starters(words)
    return [] if words and (words[0] in _RUNS_NOTHING or is_a_mark(words[0])) else words


def _past_starters(words: list[str]) -> list[str]:
    """The words after the leading assignments, shell words and wrappers."""
    while words:
        word = words[0]
        if word == "command" and _has_option(words[1:2], ("-v", "-V")):
            return ["which", *words[2:]]
        if word in SHELL_WRAPPERS:
            words = _past_flags(words[1:], WRAPPER_VALUE_FLAGS)[1 if word == "timeout" else 0:]
        elif word in _SHELL_WORDS or _ASSIGNMENT.fullmatch(word):
            words = words[1:]
        else:
            break
    return words


def _past_flags(words: list[str], with_value: tuple[str, ...]) -> list[str]:
    """The words after the leading flags and the values of those in
    `with_value`. `-m` is where Python's module starts, so it stays."""
    at = 0
    while at < len(words) and words[at].startswith("-") and words[at] != "-m":
        at += 2 if words[at] in with_value else 1
    return words[at:]
