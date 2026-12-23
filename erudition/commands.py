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

from erudition import shellread
from erudition.redact import redact
from erudition.shellread import LIVE, Command, Pipeline

LINE_LIMIT = 200
READ_LIMIT = 1000
"""How much of a line is read for its secrets: `redact` takes quadratic time
over a long unbroken word, such as a file in base64."""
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
    "cd export set unset source . read wait trap true false : test [ [[ fi done } esac case in for select function return exit".split())
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.DOTALL)

ROUTINE = frozenset(
    "ls cat head tail grep egrep fgrep rg find sed awk wc sort cut tr uniq echo printf mkdir cp mv touch chmod ln which pwd date "
    "sleep ps jq diff cmp basename dirname realpath stat file tree".split())
ROUTINE_GIT = frozenset(
    "status diff log show add fetch pull switch checkout branch merge worktree remote tag rev-parse ls-files blame".split())
_NEVER_ROUTINE = {program: tuple(options.split()) for program, options in {
    "sed": "-i -I --in-place",
    "sort": "-o --output",
    "find": "-delete -exec -execdir -ok -okdir -fprint -fprint0 -fprintf -fls",
    "awk": "-f --file -i --include",
    "rg": "--pre",
    "tree": "-o",
    "git diff": "--output",
    "git log": "--output",
    "git show": "--output",
    "git checkout": "-f --force -B --ours --theirs -p --patch --pathspec-from-file",
    "git switch": "-f --force -C --force-create --discard-changes",
    "git branch": "-d -D --delete -m -M --move -C -f --force",
    "git tag": "-d --delete -f --force",
    "git merge": "--abort",
}.items()}
"""The options of a routine program that destroy work, write a file or run
what the command doesn't show, in each of their spellings."""
_NEVER_ROUTINE_GIT = ("-c", "--config-env")
_REMOTE_LOOKS = ("show", "get-url")
_WORKTREE_LOSES = ("remove", "prune")
_RUNS_WHAT_IT_HOLDS = frozenset("source . trap case function".split())
_NEVER_STARTS_ROUTINE = frozenset(("sudo", "exec"))
_ANSWERS_BY_FAILING = frozenset("grep egrep fgrep rg diff cmp which".split())
_A_PATH = re.compile(rf"\.{{1,2}}(?:/.*)?|[~:/].*|.*/|.*\.\w*[^\W\d_]\w*|.*{LIVE}.*", re.DOTALL)
_AWK_WRITES = re.compile(r"system|getline|\||print[^;}\n]*>")
_AWK_TEXT = re.compile(r'"(?:[^"\\]|\\.)*"', re.DOTALL)
_DEFINES_A_FUNCTION = re.compile(r"\(\s*\)\s*[({]")
_INTO_A_NUMBER = re.compile(r">[>|]?[ \t]*\d")
_DESCRIPTOR = re.compile(r"\d+-?|-")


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
    """The command as `shellread.read` reads it; None too for one longer than
    `LONGEST_COMMAND`. The latest is kept, for all that is asked of it."""
    return shellread.read(command) if len(command) <= LONGEST_COMMAND else None


def is_routine(command: str) -> bool:
    """Whether every part of the command runs a program of `ROUTINE`, git
    with a word of `ROUTINE_GIT`, or nothing, and none has a form that can
    destroy work or hides a write. One that can't be read isn't routine."""
    parts = _parts(command)
    return bool(parts) and all(map(_is_routine_part, parts)) and not (
        _DEFINES_A_FUNCTION.search(command) or _writes_to_a_number(command, parts))


def answers_by_failing(command: str) -> bool:
    """Whether the exit code 1 of the last program the command runs is an
    answer: nothing was found, or the two differ."""
    found = pipelines(command) or []
    nested = {id(inner) for pipeline in found for part in pipeline.commands for inner in part.inner}
    last = [pipeline.commands[-1] for pipeline in found if id(pipeline) not in nested and pipeline.commands[-1].words][-1:]
    words = _from_program(_arguments(last[0])) if last else []
    return bool(words) and (_own_name(words[0]) in _ANSWERS_BY_FAILING or _git_words(words)[:1] == ["diff"])


def _parts(command: str) -> list[Command]:
    return [part for pipeline in pipelines(command) or [] for part in pipeline.commands if part.words]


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


def _writes_to_a_number(command: str, parts: list[Command]) -> bool:
    """Whether a file is called what looks like a descriptor (`> 1` for
    `>&1`): the parts read the same."""
    return any(part.words[at].isdigit() for part in parts for at in part.written) and bool(_INTO_A_NUMBER.search(command))


def _is_routine_part(part: Command) -> bool:
    if any(part.words[at] != "/dev/null" and not _DESCRIPTOR.fullmatch(part.words[at]) for at in part.written):
        return False
    words = _arguments(part)
    told = _past_starters(words)
    if not _NEVER_STARTS_ROUTINE.isdisjoint(words[: len(words) - len(told)]):
        return False
    if not told or told[0] in _RUNS_NOTHING:
        return not told or told[0] not in _RUNS_WHAT_IT_HOLDS
    program = _own_name(told[0])
    if program == "git":
        return _is_routine_git(told)
    return program in ROUTINE and not _has_option(told[1:], _NEVER_ROUTINE.get(program, ())) and not (
        program == "awk" and any(map(_awk_writes, told[1:])))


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
        return "--" not in given and len(operands) == 1 and not _A_PATH.fullmatch(operands[0])
    if subcommand == "remote":
        return not operands or operands[0] in _REMOTE_LOOKS
    return subcommand != "worktree" or not operands or operands[0] not in _WORKTREE_LOSES


def _has_option(words: list[str], options: tuple[str, ...]) -> bool:
    """Whether a word is one of the options: as it is, with its value
    (`--output=x`), cut short (`--del`) or among other letters (`-rD`)."""
    letters = {option[1] for option in options if len(option) == 2}
    for word in words:
        name = word.partition("=")[0]
        if name in options:
            return True
        if name.startswith("--"):
            if name != "--" and any(option.startswith(name) for option in options):
                return True
        elif name.startswith("-") and not letters.isdisjoint(name[1:]):
            return True
    return False


def _awk_writes(script: str) -> bool:
    """Whether an awk script runs a program, reads from one or writes to a
    file. It is judged with its texts and without them, and a `|` in a
    pattern counts as a pipe: where it isn't clear, it writes."""
    script = script.replace("||", "").replace(">=", "")
    bare = _AWK_TEXT.sub("", script)
    return '"' in bare or bool(_AWK_WRITES.search(script) or _AWK_WRITES.search(bare))


def named(command: str) -> str:
    """The first part of the command that isn't routine, or the first of all
    when each is: its program, with its subcommand and the program it runs in
    turn, each only when its list knows it."""
    told = (_part(_arguments(part)) for part in _parts(command) if not _is_routine_part(part))
    return next(filter(None, told), "") or _first_named(command)


def _first_named(command: str) -> str:
    """The first program the command names, also one that can't be read whole."""
    for line in re.sub(r"\\\r?\n", " ", command).split("\n"):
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
    return [] if words and words[0] in _RUNS_NOTHING else words


def _past_starters(words: list[str]) -> list[str]:
    """The words after the leading assignments, shell words and wrappers."""
    while words:
        word = words[0]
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
