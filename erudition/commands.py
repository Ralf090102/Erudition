"""What the page says of a shell command an agent ran.

The personal account reads the command's `first_line`. Any other account
reads its `named` form: an argument, a script or a package can carry a
client's name, so every word of it comes from the lists below, and `a script`
and `a command` stand for the rest.
"""

from __future__ import annotations

import itertools
import re
import shlex
from collections.abc import Iterator

from erudition.redact import redact

LINE_LIMIT = 200
READ_LIMIT = 1000
"""How much of a line is read for its secrets: `redact` takes quadratic time
over a long unbroken word, such as a file in base64."""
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


def named(command: str) -> str:
    """The first program the command names, with its subcommand and the
    program it runs in turn, each only when its list knows it."""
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
    """The words from the program on, past assignments, shell words and
    wrappers; none when no program follows."""
    while words:
        word = words[0]
        if word in SHELL_WRAPPERS:
            words = _past_flags(words[1:], WRAPPER_VALUE_FLAGS)[1 if word == "timeout" else 0:]
        elif word in _SHELL_WORDS or _ASSIGNMENT.fullmatch(word):
            words = words[1:]
        else:
            return [] if word in _RUNS_NOTHING else words
    return []


def _past_flags(words: list[str], with_value: tuple[str, ...]) -> list[str]:
    """The words after the leading flags and the values of those in
    `with_value`. `-m` is where Python's module starts, so it stays."""
    at = 0
    while at < len(words) and words[at].startswith("-") and words[at] != "-m":
        at += 2 if words[at] in with_value else 1
    return words[at:]
