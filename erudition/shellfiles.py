"""Which files a shell command an agent ran reads, from its text alone.

`reads` knows the programs that print, search or filter the files they are
given, and `git show <rev>:<path>`. Nothing on disk is looked at, so a name
counts only when the command spells it out and it looks like a file's. Known
misses: a script's own reads, what is read by a relative name after a `cd`
to a folder only the run knows (`cd "$(git rev-parse --show-toplevel)"`), a
`cd` in parentheses (it counts for what follows them) and the `cd` of one
`$(…)` for a later one of the same command.
"""

from __future__ import annotations

import ntpath
import posixpath
import re
from dataclasses import dataclass, replace
from pathlib import Path

from erudition import commands
from erudition.commands import LONGEST_COMMAND
from erudition.shellread import LIVE, Command, Pipeline
from erudition.transcript import _inside

MOST_FILES = 40

_BARE_FILES = frozenset(("Makefile", "Dockerfile", "LICENSE"))
_DOT_FOLDERS = frozenset(".git .github .claude .venv .config .cache .vscode .idea .obsidian .erudition .ssh .tox".split())
_DRIVE = re.compile(r"[A-Za-z]:[\\/]|\\\\")
_NOT_SPELLED = re.compile(rf"[{LIVE}*?\[\]{{}}\n\x00]")


@dataclass(frozen=True)
class _Program:
    """How a program's words are read: how many words follow each of its
    options that take a value, and, for one whose first operand is a pattern
    and no file, the options that give the pattern instead."""

    values: dict[str, int]
    pattern_from: frozenset[str] | None = None


def _program(values: str, pattern_from: str | None = None) -> _Program:
    return _Program(dict.fromkeys(values.split(), 1), None if pattern_from is None else frozenset(pattern_from.split()))


_CAT = _program("")
_HEAD = _program("-n -c --lines --bytes")
_GREP = _program(
    "-e --regexp -f --file -A --after-context -B --before-context -C --context -m --max-count -d --directories -D --devices "
    "--include --exclude --exclude-dir --exclude-from --label --binary-files", "-e --regexp -f --file")
_JQ = _program("-f --from-file --indent -L", "-f --from-file")
_READERS = {
    "cat": _CAT,
    "bat": _program(
        "-l --language -H --highlight-line -r --line-range -m --map-syntax --file-name --theme --style --tabs --wrap --color "
        "--paging --pager --decorations --italic-text --terminal-width"),
    "head": _HEAD,
    "tail": replace(_HEAD, values={**_HEAD.values, **dict.fromkeys(("-s", "--sleep-interval", "--pid"), 1)}),
    "less": _program("-b -D -h -j -k -o -O -p -P -t -T -x -y -z"),
    "more": _program("-n --lines"),
    "nl": _program(
        "-b --body-numbering -d --section-delimiter -f --footer-numbering -h --header-numbering -i --line-increment "
        "-l --join-blank-lines -n --number-format -s --number-separator -v --starting-line-number -w --number-width"),
    "sed": _program("-e --expression -f --file --line-length", "-e --expression -f --file"),
    "awk": _program("-F --field-separator -v --assign -f --file -e --source -i --include", "-f --file -e --source"),
    "jq": replace(_JQ, values={**_JQ.values, **dict.fromkeys(("--arg", "--argjson", "--slurpfile", "--rawfile"), 2)}),
    "grep": _GREP, "egrep": _GREP, "fgrep": _GREP,
    "rg": _program(
        "-e --regexp -f --file -A --after-context -B --before-context -C --context -m --max-count -g --glob --iglob -t --type "
        "-T --type-not --type-add -M --max-columns -d --max-depth -j --threads -r --replace -E --encoding --sort --sortr --color "
        "--colors --engine --pre --pre-glob --ignore-file --max-filesize", "-e --regexp -f --file"),
}
_SEARCHES = frozenset(("grep", "egrep", "fgrep", "rg"))
_IN_PLACE = frozenset(("-i", "-I", "--in-place"))
_GIT = _program("-C -c --git-dir --work-tree --namespace --config-env")
_GIT_SHOW = _program("-n -S -G -O --format")
_PS_READERS = {"get-content": False, "gc": False, "cat": False, "type": False, "select-string": True, "sls": True}
"""PowerShell's reading commands, and whether it is a search, whose first operand is a pattern."""
_PS_CD = frozenset(("cd", "chdir", "sl", "set-location"))
_PS_PATHS = frozenset(("path", "literalpath"))
_PS_VALUES = _PS_PATHS | frozenset(
    "pattern totalcount head first tail last encoding readcount delimiter stream filter include exclude credential context "
    "culture".split())
_PS_PIECE = re.compile(r"""
      (?P<text>@(?P<q>['"])[ \t]*\n[\s\S]*?\n(?P=q)@)
    | '(?P<single>(?:[^']|'')*)'
    | "(?P<double>(?:[^"`]|`[\s\S]|"")*)"
    | `(?P<escaped>[\s\S])
    | (?P<redirect>[\d*]?>>?(?:&\d)?)
    | (?P<end>[|;\n])
    | (?P<space>\s)
    | (?P<comma>,)
    | (?P<plain>[^\s'"`|;,>]+|[@&])""", re.VERBOSE)


def names_a_file(path: str) -> bool:
    """Whether the path's last part looks like a file's name: it has an
    extension with a letter in it, or is one of the few files without one."""
    name = re.split(r"[\\/]", path)[-1]
    extension = name.rpartition(".")[2] if "." in name else ""
    return name in _BARE_FILES or name not in _DOT_FOLDERS and bool(
        re.fullmatch(r"\w+", extension) and re.search(r"[^\W\d_]", extension))


@dataclass(frozen=True)
class Read:
    """A file a command read; `searched` when only a search program did, so
    that no more of it came in than the lines it found."""

    path: str
    searched: bool


def reads(command: str, cwd: str, powershell: bool = False) -> list[Read]:
    """The files the command reads, each once, as absolute paths in the
    order they are named (a `$(…)`'s after those of the command that holds
    it), at most `MOST_FILES`; [] for a command that can't be read or is
    longer than `LONGEST_COMMAND`. `cwd` is the folder it starts in; without
    one only absolute names are told. A Windows folder gives Windows paths."""
    shell = _Shell(cwd)
    if powershell:
        _run_powershell(shell, command if len(command) <= LONGEST_COMMAND else "")
    else:
        _run(shell, commands.pipelines(command) or [])
    searched: dict[str, bool] = {}
    for one in shell.files:
        searched[one.path] = searched.get(one.path, True) and one.searched
    return [Read(path, only) for path, only in searched.items()][:MOST_FILES]


def read_by(command: str, cwd: str, powershell: bool = False) -> list[str]:
    """The paths of `reads`."""
    return [one.path for one in reads(command, cwd, powershell)]


class _Shell:
    """The folder the shell is in, None once the command moved to one it
    doesn't spell out, and the files read so far."""

    def __init__(self, cwd: str, windows: bool | None = None) -> None:
        self.start = self.folder = cwd or None
        self.windows = bool(_DRIVE.match(cwd)) if windows is None else windows
        self.files: list[Read] = []

    def place(self, path: str, folder: str | None) -> str | None:
        """`path` as an absolute one; None when the command doesn't say it."""
        if _NOT_SPELLED.search(path):
            return None
        if path.startswith("~"):
            if path[1:2] not in ("", "/", "\\"):
                return None
            path = str(Path.home()) + path[1:]
        # platform: Git Bash writes the drive `C:\` as `/c/`.
        if self.windows and (drive := re.match(r"/([A-Za-z])(?=/|$)", path)):
            path = f"{drive.group(1).upper()}:/{path[3:]}"
        if not path.startswith("/") and not _DRIVE.match(path):
            if folder is None or (self.windows and path[1:2] == ":"):
                return None
            path = f"{folder}/{path}"
        return (ntpath if _DRIVE.match(path) else posixpath).normpath(path)

    def read(self, name: str, folder: str | None, searched: bool = False) -> None:
        if names_a_file(name) and (path := self.place(name, folder)):
            self.files.append(Read(path, searched))

    def move(self, to: str) -> None:
        self.folder = None if to == "-" else self.place(to, self.folder)


def _run(shell: _Shell, pipelines: list[Pipeline]) -> None:
    """`pipelines` as `shellread.read` or a command's `inner` lists them. A
    `cd` moves the shell when it is no part of a longer pipeline."""
    nested = {id(inner) for pipeline in pipelines for command in pipeline.commands for inner in command.inner}
    for pipeline in pipelines:
        if id(pipeline) in nested:
            continue
        for command in pipeline.commands:
            words = _words(command)
            if words[:1] == ["cd"]:
                if len(pipeline.commands) == 1:
                    shell.move(next(iter(_operands(words[1:], _CAT)[0]), "~"))
            else:
                _read(shell, commands._from_program(words))
            if command.inner:
                inside = _Shell(shell.folder or "", shell.windows)
                inside.start = shell.start
                _run(inside, command.inner)
                shell.files += inside.files


def _words(command: Command) -> list[str]:
    """The command's words but for the files it writes to, from the first
    that isn't one of the shell's own, such as `then`."""
    words = [word for at, word in enumerate(command.words) if at not in command.written]
    while words and words[0] in commands._SHELL_WORDS:
        words = words[1:]
    return words


def _read(shell: _Shell, words: list[str]) -> None:
    if not words:
        return
    name = re.split(r"[\\/]", words[0])[-1].removesuffix(".exe")
    if name == "git":
        _git(shell, words[1:])
    elif program := _READERS.get(name):
        operands, options = _operands(words[1:], program)
        if name == "sed" and options & _IN_PLACE:
            return
        if program.pattern_from is not None and not options & program.pattern_from:
            operands = operands[1:]
        for operand in operands:
            shell.read(operand, shell.folder, name in _SEARCHES)


def _operands(words: list[str], program: _Program) -> tuple[list[str], set[str]]:
    """The words that are neither an option nor an option's value, and the
    options, `-abc` as `-a`, `-b` and `-c`."""
    found: list[str] = []
    options: set[str] = set()
    at = 0
    while at < len(words):
        word = words[at]
        at += 1
        if word == "--":
            return found + words[at:], options
        if not word.startswith("-") or word == "-":
            found.append(word)
        elif word.startswith("--"):
            option, given, _ = word.partition("=")
            options.add(option)
            at += 0 if given else program.values.get(option, 0)
        else:
            for n, letter in enumerate(word[1:], 2):
                options.add(f"-{letter}")
                if f"-{letter}" in program.values:
                    at += 1 if n == len(word) else 0
                    break
    return found, options


def _git(shell: _Shell, words: list[str]) -> None:
    """The files of a `git show <rev>:<path>`, a path git counts from the
    repo's top: `-C`'s folder, else the one the command started in, or the
    one it moved to when that is outside it. None when either isn't known."""
    folder = shell.folder
    is_outside = folder and shell.start and _inside(folder, shell.start) is None
    top = folder if is_outside or folder is None else shell.start
    while words and words[0].startswith("-"):
        if words[0] == "-C" and len(words) > 1:
            top = folder = shell.place(words[1], folder)
        words = words[1 + _GIT.values.get(words[0], 0):]
    if words[:1] != ["show"]:
        return
    revisions = words[1:words.index("--")] if "--" in words else words[1:]
    for word in _operands(revisions, _GIT_SHOW)[0]:
        revision, _, path = word.partition(":")
        if revision and not _NOT_SPELLED.search(revision) and not path.startswith("/"):
            shell.read(path, folder if path.startswith(("./", "../")) else top)


def _run_powershell(shell: _Shell, command: str) -> None:
    for words in _powershell(command.replace("\r\n", "\n").replace(LIVE, "?")) or []:
        if not shell.windows:
            words = [[value.replace("\\", "/") for value in word] for word in words]
        name = words[0][0].casefold()
        operands, paths, patterned = _parameters(words[1:])
        if name in _PS_CD:
            shell.move(next(iter(paths + operands), [LIVE])[0])
        elif name in _PS_READERS:
            if _PS_READERS[name] and not patterned:
                operands = operands[1:]
            for path in [value for values in paths + operands for value in values]:
                shell.read(path, shell.folder, _PS_READERS[name])


def _parameters(words: list[list[str]]) -> tuple[list[list[str]], list[list[str]], bool]:
    """The operands, the values of the parameters that name paths, and
    whether a pattern was given by name."""
    operands: list[list[str]] = []
    paths: list[list[str]] = []
    patterned = False
    waiting = iter(words)
    for word in waiting:
        if not word[0].startswith("-"):
            operands.append(word)
            continue
        name, given, first = word[0][1:].casefold().partition(":")
        if name in _PS_VALUES:
            value = [word[0][len(name) + 2:], *word[1:]] if given and first else next(waiting, [""])
            patterned = patterned or name == "pattern"
            if name in _PS_PATHS:
                paths.append(value)
    return operands, paths, patterned


def _powershell(command: str) -> list[list[list[str]]] | None:
    """The commands between `|`, `;` and new lines, each its words, each
    word the values its commas part, with `LIVE` for a variable; what a
    redirect writes to is left out. None when a quote has no end."""
    done: list[list[list[str]]] = [[]]
    word: str | None = None
    listed = written = False
    at = 0

    def end_word() -> None:
        nonlocal word, listed, written
        if word is None:
            return
        if written:
            written = False
        elif listed and done[-1]:
            done[-1][-1].append(word)
        else:
            done[-1].append([word])
        word, listed = None, False

    while at < len(command):
        if command[at] == "#" and word is None:
            stop = command.find("\n", at)
            at = len(command) if stop < 0 else stop
            continue
        piece = _PS_PIECE.match(command, at)
        if piece is None:
            return None
        at = piece.end()
        kind, text = piece.lastgroup, piece.group()
        if kind == "end":
            end_word()
            done.append([])
            listed = written = False
        elif kind == "space":
            end_word()
        elif kind == "comma":
            end_word()
            listed = True
        elif kind == "redirect":
            end_word()
            written = "&" not in text
        else:
            word = (word or "") + _said(kind, piece)
    end_word()
    return [words for words in done if words]


def _said(kind: str | None, piece: re.Match[str]) -> str:
    if kind == "single":
        return piece["single"].replace("''", "'")
    if kind == "double":
        return re.sub(r"`([\s\S])|\"\"|\$", lambda m: m[1] or ('"' if m[0] == '""' else LIVE), piece["double"])
    if kind == "escaped":
        return "" if piece["escaped"] == "\n" else piece["escaped"]
    return LIVE if kind == "text" else piece.group().replace("$", LIVE)
