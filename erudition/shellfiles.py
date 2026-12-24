"""Which files a shell command an agent ran reads, from its text alone.

`read_by` knows the programs that print, search or filter the files they are
given, and `git show <rev>:<path>`. Nothing on disk is looked at, so a name
counts only when the command spells it out and it looks like a file's. Known
misses: a script's own reads, what is read by a relative name after a `cd`
to a folder only the run knows (`cd "$(git rev-parse --show-toplevel)"`), a
`cd` in parentheses (it counts for what follows them) and the `cd` of one
`$(…)` for a later one of the same command.

`reading` is the strict one, for a row that says "Read x.md": it follows the
shell through groups, pipes and every way to move, and takes what the result
says of a file that wasn't there. A row it isn't sure of is left out, so its
known misses are many: a branch's or a `case`'s files, what stands after
`||` or after a test that isn't the command's last word, and all that follows
a function's definition, an alias or a program it doesn't know, for a name
that isn't absolute.

`place` alone says where a file lies that a tool or a command named. It knows
few forms, and a name of any other has no place: it stays the name that was
given, and nothing takes it for a file of the folder it was given in.
"""

from __future__ import annotations

import itertools
import ntpath
import os
import posixpath
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import ModuleType

from erudition import commands, shellread
from erudition.commands import LONGEST_COMMAND
from erudition.shellread import LIVE, Command, Pipeline
from erudition.transcript import _inside

MOST_FILES = 40
MOST_STEPS = 400
"""The strict reader leaves a command with more to go well unread: each step
is kept with all before it. A real command has a dozen."""

_BARE_FILES = frozenset(("Makefile", "Dockerfile", "LICENSE"))
_DOT_FOLDERS = frozenset(".git .github .claude .venv .config .cache .vscode .idea .obsidian .erudition .ssh .tox".split())
_WHOLE = {posixpath: re.compile(r"/(?!/)"), ntpath: re.compile(r"[A-Za-z]:[\\/]")}
_SPOILS = {
    posixpath: re.compile(r"[\x00-\x1f]|\s\Z"),
    ntpath: re.compile(r"[\x00-\x1f:]|(?:\A|[\\/])(?!\.\.?(?:[\\/]|\Z))[^\\/]*[\s.](?=[\\/]|\Z)"),
}
"""What makes a path another one than it reads as, or none: on Windows also a
stream's colon, and the dots and spaces that it drops from the end of a name."""
_HAS_A_ROOT = re.compile(r"[/~]|[A-Za-z]:")
_STARTS_ELSEWHERE = re.compile(r"[\s~$%\\/]")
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


_IN_BIN = re.compile(r"/(?:usr/(?:local/)?|opt/homebrew/|opt/local/)?bin/")
_MOVES = frozenset(("cd", "pushd", "popd"))
_LEADS_ELSEWHERE = re.compile(r"(?:HOME|CDPATH|cdpath|PWD|OLDPWD|GIT_DIR|GIT_WORK_TREE|GIT_COMMON_DIR)(?:\+?=.+)?", re.DOTALL)
"""A variable that makes a later name another file's, once it has a value."""
_SET_VARIABLES = frozenset("export unset read for local declare typeset readonly printf".split())
_NOTHING_IS_SURE_AFTER = frozenset("trap alias shopt setopt unsetopt emulate enable autoload".split())
_SETS_LITTLE = re.compile(r"(?:[-+](?:[eux]+|[eux]*o (?:pipefail|errexit|nounset|xtrace))\s?)*(?:--.*)?", re.DOTALL)
_NEVER_FAILS = frozenset("echo printf true : pwd date sleep set export unset local declare typeset readonly".split())
_SAYS_WHATS_GONE = frozenset("cat head tail nl bat less more sed ls wc".split())
"""The programs that fail only for a file, which their error names."""
_ANSWERS_WITH_1 = frozenset("grep rg find diff test [".split())
# platform: Claude Code takes exit code 1 of a command that ends in one of these for an answer, no failure (2.1.353).
_STAYS = commands.KNOWN_TOOLS | commands.ROUTINE | _READERS.keys() | (commands._RUNS_NOTHING - {"source", "."}) | _SET_VARIABLES | frozenset(
    "tee xargs perl ruby seq expr md5 md5sum shasum sha256sum base64 xxd od hexdump strings rev paste column fold fmt comm join split "
    "tac man type jobs kill killall pkill pgrep lsof netstat df du free uname hostname whoami id groups history umask ulimit sysctl "
    "sw_vers launchctl pbcopy pbpaste plutil codesign xattr mdls install nc dig host ping gzip gunzip bzip2 xz zstd patch cmake "
    "ninja gcc g++ clang cc java javac kotlin swift swiftc xcodebuild xcrun php perl tsc tsx eslint prettier vitest jest vite next "
    "poetry pipx pipenv conda virtualenv black isort flake8 pylint pyright tox nox pre-commit coverage mysql redis-cli aws gcloud az "
    "podman fd fzf eza delta watch tmux vi vim nvim nano code ffmpeg magick sips pdftotext pandoc yq xmllint envsubst let bg fg "
    "disown tty stty tput clear reset dirs bc cal mktemp rmdir truncate dd sync chown readlink unlink iconv whereis whatis".split())
"""The programs that surely leave the shell in its folder; one of another
name may be a function of the user's own."""
_SIGNS = (
    "o such file", "s a directory", "ot a directory", "ermission denied", "ot permitted", "annot open", "an't open", "ould not open",
    "annot find ", "annot access", "annot change directory", "ccess is denied", "nput/output error")
"""The words by which a program, Git, a shell or the system says that it can't open a name."""
_CUT = re.compile(r"\.\.\. \[\d+ \w+ truncated\]")
_COMPLAINERS = frozenset((*_READERS, *_PS_READERS, "git"))
_NAMED_IN_ERRORS = "|".join(sorted(_COMPLAINERS))
_COMPLAINT = re.compile(
    rf"^(?:\S*/)?({_NAMED_IN_ERRORS})(?:\.exe)?[ ]?: (?=\S)(?!.*(?:{'|'.join(_SIGNS)}))"
    rf"|(?:not found: |: )({_NAMED_IN_ERRORS})(?=$|: (?:command )?not found)", re.MULTILINE | re.IGNORECASE)
_PS_STAYS = re.compile(
    r"(?:get|test|select|sort|where|foreach|write|out|measure|format|new|remove|copy|move|rename|compare|group|resolve|split|join|"
    r"convertto|convertfrom|add|clear|set-content|set-item|start-sleep|invoke-webrequest|invoke-restmethod)(?:-\w+)?|"
    r"gci|dir|gi|gp|gl|ni|md|ri|del|cpi|copy|mi|move|ft|fl|[%?]|if|else|}?|" + "|".join(map(re.escape, sorted(commands.KNOWN_TOOLS))))
_PS_MOVES = re.compile(
    rf"(?<![\w./\\-])(?:{'|'.join(_PS_CD)}|push-location|pushd|pop-location|popd|iex|invoke-expression|set-alias|sal)(?![\w./\\-])", re.I)
_PS_ENDS = frozenset(("exit", "return", "break", "continue", "throw"))
_PS_HIDES = re.compile(r"-(?:ea|errora\w*)(?::.*)?", re.IGNORECASE)


def names_a_file(path: str) -> bool:
    """Whether the path's last part looks like a file's name: it has an
    extension with a letter in it, or is one of the few files without one."""
    name = re.split(r"[\\/]", path)[-1]
    extension = name.rpartition(".")[2] if "." in name else ""
    return name in _BARE_FILES or name not in _DOT_FOLDERS and bool(
        re.fullmatch(r"\w+", extension) and re.search(r"[^\W\d_]", extension))


def system_of(cwd: str) -> ModuleType:
    """`posixpath` or `ntpath`: the system that a session ran on, as its
    folder tells, and this one without a folder."""
    return posixpath if cwd.startswith("/") else ntpath if cwd else os.path


def is_whole(path: str, system: ModuleType = os.path) -> bool:
    """Whether `path` says by itself which file it is on that system: it is
    absolute, on Windows with its drive, and is no device, no stream and
    nothing of another machine."""
    begins = _WHOLE[system].match(path)
    return begins is not None and not _SPOILS[system].search(path[begins.end() - 1:])


def place(name: str, folder: str | None, system: ModuleType) -> str | None:
    """Where the file lies that a tool or a command called `name`, as an
    absolute path of `system`; None when nobody can say. `folder` is the
    absolute path of the one that very call ran in, None for one that isn't
    known."""
    found = reach(name, folder, system)
    return _whole_or_none(system.normpath(found), system) if found else None


def reach(name: str, folder: str | None, system: ModuleType) -> str | None:
    """The same with its `..` still in it: `name` itself when it is whole,
    below the home folder for `~` alone or before a slash, and below
    `folder` for a relative path of plain parts."""
    is_windows = system is ntpath
    # platform: Git Bash writes the drive `C:\` as `/c/`.
    if is_windows and (drive := re.match(r"/([A-Za-z])(?=/|$)", name)):
        name = f"{drive[1].upper()}:/{name[3:]}"
    if is_whole(name, system):
        return name
    if re.match(r"~(?:[/\\]|$)" if is_windows else r"~(?:/|$)", name):
        name, folder = name[1:].lstrip("/\\" if is_windows else "/"), str(Path.home())
    elif not name:
        return None
    if folder is None or not is_whole(folder, system) or not _is_plain(name, system):
        return None
    return _whole_or_none(str((PureWindowsPath if is_windows else PurePosixPath)(folder) / name), system)


def _whole_or_none(path: str, system: ModuleType) -> str | None:
    """`path`, whose end is another one once slashes and dots are folded, if
    it still has a place."""
    return path if is_whole(path, system) else None


def _is_plain(name: str, system: ModuleType) -> bool:
    """Whether a relative path says no more than the folders and the file it names."""
    return _STARTS_ELSEWHERE.match(name) is None and ":" not in name and (system is ntpath or "\\" not in name) and not _SPOILS[system].search(name)


@dataclass(frozen=True)
class Read:
    """A file a command read, by its path, "" when it has no place, and by
    the name the command gave; `searched` when only a search program did, so
    that no more of it came in than the lines it found."""

    path: str
    searched: bool
    reached: str = ""
    """The path before its `..` were folded, when it has any: a link on the
    way can make it another file's."""
    given: str = ""
    top: tuple[str, str] | None = None
    """The folder `git show` ran in, and the one taken for its repo's top,
    which it counts the path from: the path is right when the disk says so."""


def read_by(command: str, cwd: str, powershell: bool = False) -> list[str]:
    """The paths of `opened_by`, for the files that have a place."""
    return [one.path for one in opened_by(command, cwd, powershell) if one.path]


def opened_by(command: str, cwd: str, powershell: bool = False) -> list[Read]:
    """The files the command names for a program to read, each once, in the
    order they are named (a `$(…)`'s after those of the command that holds
    it), at most `MOST_FILES`; [] for a command that can't be read or is
    longer than `LONGEST_COMMAND`. `cwd` is the folder it starts in, and says
    which system's paths it names; without one, or once the command moved to
    a folder it doesn't spell out, no relative name is told."""
    shell = _Shell(cwd)
    if len(command) > LONGEST_COMMAND:
        return []
    if powershell:
        _run_powershell(shell, command)
    else:
        _run(shell, shellread.read(command) or [])
    return _each_once(shell.files)[:MOST_FILES]


class _Shell:
    """The folder the shell is in, None once the command moved to one it
    doesn't spell out and "" in one that has no place, and the files read so
    far."""

    def __init__(self, cwd: str, system: ModuleType | None = None) -> None:
        self.start = self.folder = cwd or None
        self.system = system or system_of(cwd)
        self.files: list[Read] = []

    @property
    def is_windows(self) -> bool:
        return self.system is ntpath

    def place(self, name: str, folder: str | None) -> str | None:
        """`place` of a name the command gave: "" when it has none, and None
        when the command doesn't spell out the name or the folder."""
        found = self.whole(name, folder)
        return found and self.system.normpath(found)

    def whole(self, name: str, folder: str | None) -> str | None:
        """The same with its `..` still in it."""
        if _NOT_SPELLED.search(name) or folder is None and _is_plain(name, self.system):
            return None
        return reach(name, folder, self.system) or ""

    def read(self, name: str, folder: str | None, top: tuple[str, str] | None = None) -> None:
        if names_a_file(name) and (path := self.place(name, folder)) is not None:
            self.files.append(Read(path, False, given=name, top=top if path else None))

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
                inside = _Shell("", shell.system)
                inside.start, inside.folder = shell.start, shell.folder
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
        for shown in _shown(shell, words[1:], shell.folder, shell.folder):
            shell.read(shown.path, shown.folder, shown.top)
    elif name in _READERS:
        operands, options = _file_operands(name, words[1:])
        for operand in operands if name != "sed" or not options & _IN_PLACE else []:
            shell.read(operand, shell.folder)


def _file_operands(name: str, words: list[str]) -> tuple[list[str], set[str]]:
    """The operands that a reading program takes for files, and its options."""
    program = _READERS[name]
    operands, options = _operands(words, program)
    return operands[1:] if program.pattern_from is not None and not options & program.pattern_from else operands, options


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


@dataclass(frozen=True)
class _Shown:
    """A file of a `git show`: its path, the folder that counts from, the
    way there from the one git runs in, the revision, and `Read.top`."""

    path: str
    folder: str | None
    way: str | None
    revision: str
    top: tuple[str, str] | None


def _shown(shell: _Shell, words: list[str], folder: str | None, ran_in: str | None) -> Iterator[_Shown]:
    """The files of a `git show <rev>:<path>`, a path git counts from the
    repo's top: `-C`'s folder, else the one the command started in, or the
    one it moved to when that is outside it. None when either isn't known.
    `ran_in` is `folder` with its `..` still in it."""
    is_outside = folder and shell.start and _inside(folder, shell.start) is None
    top = shell.start if folder and not is_outside else folder
    while words and words[0].startswith("-"):
        if words[0] == "-C" and len(words) > 1:
            ran_in = shell.whole(words[1], ran_in)
            top = folder = shell.place(words[1], folder)
        words = words[1 + _GIT.values.get(words[0], 0):]
    if words[:1] != ["show"]:
        return
    revisions = words[1:words.index("--")] if "--" in words else words[1:]
    up = "../" * len(folder and top and _inside(folder, top) or [])
    for word in _operands(revisions, _GIT_SHOW)[0]:
        revision, _, path = word.partition(":")
        if revision and not _NOT_SPELLED.search(revision) and not _HAS_A_ROOT.match(path):
            is_near = path.startswith(("./", "../"))
            yield _Shown(path, folder if is_near else top, ran_in and f"{ran_in}/{'' if is_near else up}{path}", revision,
                         None if is_near or not folder or not top else (folder, top))


def _run_powershell(shell: _Shell, command: str) -> None:
    for part in _powershell(command) or []:
        words = _with_slashes(part.words, shell)
        name = words[0][0].casefold()
        operands, paths, patterned = _parameters(words[1:])
        if name in _PS_CD:
            shell.move(next(iter(paths + operands), [LIVE])[0])
        elif name in _PS_READERS:
            if _PS_READERS[name] and not patterned:
                operands = operands[1:]
            for path in [value for values in paths + operands for value in values]:
                shell.read(path, shell.folder)


def _with_slashes(words: list[list[str]], shell: _Shell) -> list[list[str]]:
    return words if shell.is_windows else [[value.replace("\\", "/") for value in word] for word in words]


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


@dataclass
class _PsPart:
    """A command of PowerShell's: how it is joined to the one before it, how
    many braces it stands in, its words, each the values its commas part,
    and whether it hides its errors, or hands them on with its output."""

    joined: str = ""
    depth: int = 0
    words: list[list[str]] = field(default_factory=list)
    is_quiet: bool = False
    is_merged: bool = False


def _powershell(command: str, by_and: bool = False) -> list[_PsPart] | None:
    """The commands between `|`, `;` and new lines, and `by_and` also those
    between `&&`, with `LIVE` for a variable; what a redirect writes to is
    left out. None when a quote has no end."""
    command = command.replace("\r\n", "\n").replace(LIVE, "?")
    done = [_PsPart()]
    word: str | None = None
    listed = written = False
    at = depth = 0

    def end_word() -> None:
        nonlocal word, listed, written
        if word is None:
            return
        words = done[-1].words
        if written:
            written = False
        elif listed and words:
            words[-1].append(word)
        else:
            words.append([word])
        word, listed = None, False

    def end_command(by: str) -> None:
        nonlocal listed, written
        end_word()
        last = done[-1]
        if last.words or last.joined not in ("|", "||", "&&"):
            done.append(_PsPart(by, depth))
        elif by == "|":
            last.joined = "||"
        listed = written = False

    while at < len(command):
        if command[at] == "#" and word is None:
            stop = command.find("\n", at)
            at = len(command) if stop < 0 else stop
            continue
        if by_and and command.startswith("&&", at):
            end_command("&&")
            at += 2
            continue
        piece = _PS_PIECE.match(command, at)
        if piece is None:
            return None
        at = piece.end()
        kind, text = piece.lastgroup, piece.group()
        if kind == "end":
            end_command(text)
        elif kind == "space":
            end_word()
        elif kind == "comma":
            end_word()
            listed = True
        elif kind == "redirect":
            end_word()
            written = "&" not in text
            done[-1].is_quiet = done[-1].is_quiet or written and text[0] in "2*"
            done[-1].is_merged = done[-1].is_merged or not written
        else:
            depth += text.count("{") - text.count("}") if kind == "plain" else 0
            word = (word or "") + _said(kind, piece)
    end_word()
    return [part for part in done if part.words]


def _said(kind: str | None, piece: re.Match[str]) -> str:
    if kind == "single":
        return piece["single"].replace("''", "'")
    if kind == "double":
        return re.sub(r"`([\s\S])|\"\"|\$", lambda m: m[1] or ('"' if m[0] == '""' else LIVE), piece["double"])
    if kind == "escaped":
        return "" if piece["escaped"] == "\n" else piece["escaped"]
    return LIVE if kind == "text" else piece.group().replace("$", LIVE)


class Reading:
    """What a command read, as far as its text says it. Its folder is known
    only while every move is spelled out, and a file counts only when its
    program surely ran and a failure to open it would have shown: what isn't
    clear is left out."""

    def __init__(self, files: list[_Opened], powershell: bool = False) -> None:
        self._files, self._powershell = files, powershell
        self._result = _Result("", powershell)

    def told(self, result: str = "") -> list[Read]:
        """The files read by a command that ended well with this `result`,
        each once and in the order they are named, at most `MOST_FILES`."""
        failed = self._failed((one.steps for one in self._files), result)
        return _each_once([one.read for one in self._files if failed.isdisjoint(one.steps)])[:MOST_FILES]

    def placed(self, result: str = "") -> dict[str, Read]:
        """The files, by path, that lie where their paths say if they were
        opened at all, as far as the text says it: the shell stood where it
        seems to, and nothing before them made a name, a program or git's
        repo another one."""
        failed = self._failed((one.placed_by for one in self._files), result)
        return {one.path: one for one in _each_once([
            one.read for one in self._files if one.read.path and failed.isdisjoint(one.placed_by)])}

    def _failed(self, steps: Iterable[Iterable[_Step]], result: str) -> set[_Step]:
        """The steps that didn't go well. Both questions come with the same
        result, and looking through it is what takes time."""
        if self._result.text != result:
            self._result = _Result(result, self._powershell)
        return {step for step in set(itertools.chain.from_iterable(steps)) if not step.went_well(self._result)}


def reading(command: str, cwd: str, powershell: bool = False) -> Reading:
    """The command read for what it surely read. `cwd` is as in `read_by`."""
    try:
        if powershell:
            return Reading(_PowerShellWalk(cwd).run(command if len(command) <= LONGEST_COMMAND else ""), powershell)
        return Reading(_Walk(cwd).run(commands.pipelines(command) or []))
    except _UnclearError:
        return Reading([])


def _each_once(files: list[Read]) -> list[Read]:
    """A file read more than once is as sure as the surest of its reads."""
    found: dict[str, Read] = {}
    for one in files:
        key = one.path or f"\n{one.given}"
        if known := found.get(key):
            one = replace(known, searched=known.searched and one.searched, reached=known.reached and one.reached, top=known.top and one.top)
        found[key] = one
    return list(found.values())


class _UnclearError(Exception):
    pass


HIDDEN, OUTPUT, ERRORS = "", "1", "2"
"""Where a program's errors go: out of sight, or to one of its descriptors."""


class _Step:
    """Something that had to go well for a file to be read: the file itself,
    a move to its folder, a test before it. When it failed, the result says
    so by one of its `names`, unless its errors are hidden or it fails
    without a word."""

    def __init__(self, errors: str = HIDDEN, names: tuple[str, ...] = (), program: str = "") -> None:
        self.errors, self.names, self.program = errors, names, program
        self.is_proven = False

    def went_well(self, result: _Result) -> bool:
        return self.is_proven or self.errors != HIDDEN and not result.is_cut and not result.complains_of(self)


def _kept(steps: list[_Step], step: _Step) -> _Step:
    if len(steps) >= MOST_STEPS:
        raise _UnclearError
    steps.append(step)
    return step


def _all_of(*steps: Iterable[_Step]) -> tuple[_Step, ...]:
    """Each step once, in order."""
    return tuple(dict.fromkeys(itertools.chain.from_iterable(steps)))


_NEVER = _Step()
"""Stands before what may not have run, whatever the result says."""
_SKIPPED = _Step()
"""The same, up to the end of the loop."""


class _Result:
    """What a command's result says went wrong. Of one that Claude Code cut,
    nobody knows what the rest says. A result can be large and says nothing
    of the kind most of the time, so it is searched for a step's own words
    before it is taken apart."""

    def __init__(self, text: str, powershell: bool) -> None:
        self.text, self.powershell = text, powershell
        self._names: dict[str, bool] = {}
        self._programs: dict[str, bool] = {}
        self._absent: list[str] = []

    @cached_property
    def is_cut(self) -> bool:
        # platform: Claude Code keeps 30,000 characters of a result, or a preview of what it wrote to a file (2.1.353).
        return self.text.startswith("<persisted-output>") or " truncated]" in self.text and _CUT.search(self.text) is not None

    @cached_property
    def _missing(self) -> str:
        """The lines that say a name can't be opened; PowerShell's whole
        text when one does."""
        if self.powershell:
            # platform: PowerShell folds its errors to the width of the console, in the middle of a path.
            return re.sub(r"\r?\n(?:[ ]*\| )?", "", self.text).casefold() if "annot find" in self.text else ""
        if not any(sign in self.text for sign in (*_SIGNS, "fatal: ")):
            return ""
        return "\n".join(line for line in self._lines if line.startswith("fatal: ") or any(sign in line for sign in _SIGNS))

    @cached_property
    def _lines(self) -> list[str]:
        return self.text.split("\n")

    def complains_of(self, step: _Step) -> bool:
        program = step.program
        if program in _COMPLAINERS and program not in self._programs:
            self._programs[program] = self._is_said_by(program)
        for name in step.names:
            if name not in self._names:
                self._names[name] = self._says_is_missing(name)
        return self._programs.get(program, False) or any(map(self._names.__getitem__, step.names))

    def _is_said_by(self, program: str) -> bool:
        """Whether the program says that something else is wrong. Each of
        PowerShell's own is `get-content` by another name."""
        names = tuple(_PS_READERS) if self.powershell else (program,)
        if not self.powershell and program not in self.text:
            return False
        lines = (line.casefold() if self.powershell else line for line in self._lines if ": " in line)
        return any((found[1] or found[2]).casefold() in names for line in lines if any(name in line for name in names)
                   for found in _COMPLAINT.finditer(line))

    def _says_is_missing(self, name: str) -> bool:
        if self.powershell:
            return re.search(rf"['\\/:]{re.escape(name.casefold())}'", self._missing) is not None
        if any(absent in name for absent in self._absent):
            return False
        if name not in self.text:
            self._absent.append(name)
            return False
        found = re.escape(name)
        return re.search(rf"{found}(?<![\w./\\-]{found})(?![\w\\/-]|\.\w)", self._missing) is not None


@dataclass
class _Opened:
    """A file that the text says a program opens: `steps` are all that had to
    go well, `placed_by` those that make its path the right one."""

    read: Read
    steps: list[_Step]
    placed_by: tuple[_Step, ...]


@dataclass(frozen=True)
class _Place:
    """Where a shell stands: its folder (None when that isn't clear) and the
    one before, those `pushd` keeps, what had to go well to be there, what
    has to for anything after this to run, and whether it hides errors."""

    folder: str | None
    before: str | None = None
    pushed: tuple[str | None, ...] = ()
    led_by: tuple[_Step, ...] = ()
    needs: tuple[_Step, ...] = ()
    is_quiet: bool = False


@dataclass
class _Level:
    """A list of commands that goes on: a group, a branch, a loop's body or
    a `$(…)`. `base` had to go well for it to run, `chain` for its next
    command to; exit code 0 of the whole proves `proofs`, and also `last`,
    the files of the latest command, when 1 counts as an answer."""

    kind: str
    start: _Place
    base: tuple[_Step, ...] = ()
    since: int = 0
    is_fed: bool = False
    is_negated: bool = False
    runs_once: bool = False
    chain: list[_Step] = field(default_factory=list)
    proofs: list[_Step] = field(default_factory=list)
    last: list[_Step] = field(default_factory=list)
    is_joined: bool = False
    is_piped: bool = False
    list_place: _Place | None = None
    list_files: int = 0

    def begin_list(self, place: _Place, files: int) -> None:
        self.chain, self.proofs, self.last = [], [], []
        self.list_place, self.list_files = place, files

    def needs(self, place: _Place) -> list[_Step]:
        return list(_all_of(self.base, self.chain, place.needs))


class _Walk:
    """Goes through a command as its shell would, one level for each group,
    branch and loop."""

    _CLOSES = {"}": "{", "fi": "if", "done": "loop", commands.CLOSE: "(", commands.ESAC: "case"}

    def __init__(self, cwd: str) -> None:
        self.shell = _Shell(cwd)
        self.place = _Place(self.shell.folder)
        self.files: list[_Opened] = []
        self.steps: list[_Step] = []
        self.levels: list[_Level] = []
        self.one_is_an_answer = False
        self.negates = False

    def run(self, pipelines: list[Pipeline]) -> list[_Opened]:
        nested = {id(inner) for pipeline in pipelines for command in pipeline.commands for inner in command.inner}
        own = [pipeline for pipeline in pipelines if id(pipeline) not in nested]
        self.one_is_an_answer = _last_program(own) in _ANSWERS_WITH_1
        self._open("")
        self._list(own)
        top = self.levels.pop()
        for step in top.last if self.one_is_an_answer else top.proofs:
            step.is_proven = True
        return self.files

    def _list(self, pipelines: list[Pipeline]) -> None:
        depth = len(self.levels)
        for pipeline in pipelines:
            for at, part in enumerate(pipeline.commands):
                level = self.levels[-1]
                words = commands._arguments(part)
                is_fed, level.is_piped = at > 0 or level.is_piped, False
                if not words:
                    level.is_piped = is_fed and (at > 0 or len(pipeline.commands) == 1)
                elif not self._joined(words[0]):
                    if not is_fed and not level.is_joined and words[0] not in self._CLOSES:
                        level.begin_list(self.place, len(self.files))
                    level.is_joined = level.is_joined and words[0] in self._CLOSES
                    self._part(words, part, pipeline.commands[at + 1:], is_fed)
        if len(self.levels) != depth:
            raise _UnclearError

    def _joined(self, mark: str) -> bool:
        """Whether the word only says how the list goes on."""
        level = self.levels[-1]
        if mark == commands.OR:
            level.chain, level.proofs, level.last = [_NEVER], [], []
        elif mark == commands.BEHIND:
            for one in self.files[level.list_files:]:
                one.steps.append(_NEVER)
            self.place = level.list_place or self.place
            level.begin_list(self.place, len(self.files))
        elif mark == commands.PATTERN:
            self._branch(may_run=False)
        elif mark == commands.WITHIN:
            self._close_substitution()
            self._open("$(", base=level.base)
        elif mark != commands.AND:
            return False
        level.is_joined = mark in (commands.AND, commands.OR)
        return True

    def _open(self, kind: str, is_fed: bool = False, is_negated: bool = False, base: tuple[_Step, ...] | None = None) -> None:
        if base is None:
            base = tuple(self.levels[-1].needs(self.place)) if self.levels else ()
        self.levels.append(_Level(kind, self.place, base, len(self.steps), is_fed, is_negated))
        self.levels[-1].begin_list(self.place, len(self.files))

    def _branch(self, may_run: bool) -> None:
        """The next part of an `if`, a loop or a `case` begins."""
        level = self.levels[-1]
        if not may_run and _NEVER not in level.base:
            level.base = (*level.base, _NEVER)
        level.begin_list(self.place, len(self.files))

    def _part(self, words: list[str], part: Command, after: list[Command], is_fed: bool) -> None:
        """One command of a pipeline, past the words that only open, part or
        close a level."""
        is_negated, self.negates = self.negates, False
        while words:
            word, words = words[0], words[1:]
            if word in self._CLOSES:
                self._close(self._CLOSES[word], part, after)
                return
            if word == commands.OPEN:
                self._open("(", is_fed, is_negated)
                return
            if word == commands.FUNCTION:
                self._needs(_NEVER)
                return
            if word == "!":
                is_negated = not is_negated
            elif word in ("{", "if", "while", "until", commands.CASE):
                self._open({"while": "loop", "until": "loop", commands.CASE: "case"}.get(word, word), is_fed, is_negated)
                is_fed = is_negated = False
            elif word in ("for", "select"):
                self._open("loop", is_fed, is_negated)
                self.levels[-1].runs_once = word == "for" and words[1:2] == ["in"] and any(
                    not _NOT_SPELLED.search(one) for one in words[2:])
                self._command(["for", *words], part, after, False, False)
                return
            elif word in ("then", "else", "elif", "do"):
                if self.levels[-1].kind != ("loop" if word == "do" else "if"):
                    raise _UnclearError
                self._branch(may_run=word == "do" and self.levels[-1].runs_once)
            elif word == "case":
                raise _UnclearError
            elif word != "time":
                self._command([word, *words], part, after, is_fed, is_negated)
                return
            elif words[:1] == ["-p"]:
                words = words[1:]
        self.negates = is_negated

    def _close(self, kind: str, part: Command, after: list[Command]) -> None:
        level = self.levels.pop()
        if level.kind != kind:
            raise _UnclearError
        output, errors = _redirected(part)
        for step in self.steps[level.since:]:
            step.errors = {OUTPUT: output, ERRORS: errors}.get(step.errors, HIDDEN)
            if after and step.errors == OUTPUT:
                step.errors = HIDDEN
        if kind == "(":
            self.place = level.start
        elif level.is_fed or after:
            self._leave(level.start, is_last=not after)
        elif kind == "loop":
            kept, more = level.start.needs, self.place.needs[len(level.start.needs):]
            moved = () if self.place.folder == level.start.folder and self.place.pushed == level.start.pushed else (_NEVER,)
            self.place = replace(self.place, led_by=_all_of(self.place.led_by, moved), needs=(*kept, *(one for one in more if one is not _SKIPPED)))
        if not after:
            is_plain = kind in ("(", "{") and not level.is_negated
            self._ended([], level.proofs if is_plain else [], level.last if is_plain else [], is_silent=True)

    def _close_substitution(self) -> None:
        level = self.levels.pop()
        if level.kind != "$(":
            raise _UnclearError
        for step in self.steps[level.since:]:
            step.errors = step.errors if step.errors == ERRORS else HIDDEN
        self.place = level.start

    def _leave(self, start: _Place, is_last: bool) -> None:
        """A part of a pipe ended: what it did to the shell ends with it, but
        for the last part's in some shells."""
        place, self.place = self.place, start
        if is_last and place != start:
            self.place = replace(start, led_by=_all_of(start.led_by, (_NEVER,)),
                                 needs=_all_of(start.needs, [_NEVER] if place.needs != start.needs else []))

    def _ended(self, files: list[_Step], proofs: list[_Step], last: list[_Step], is_silent: bool) -> None:
        """The last command of a pipeline ended. `files` had to go well for
        it to; when it can fail in silence, nothing else tells."""
        level = self.levels[-1]
        silent = [self._step(HIDDEN)] if is_silent else []
        level.chain += [*files, *silent]
        level.proofs += [*proofs, *silent]
        level.last = last

    def _step(self, errors: str, names: tuple[str, ...] = (), program: str = "") -> _Step:
        return _kept(self.steps, _Step(HIDDEN if self.place.is_quiet else errors, names, program))

    def _command(self, words: list[str], part: Command, after: list[Command], is_fed: bool, is_negated: bool) -> None:
        """A command with a program, a word of the shell's own, or only
        assignments."""
        start, output = self.place, _redirected(part)
        words, before = _past_starters(words)
        errors = [output[1]] * 2
        if after and output[1] == OUTPUT:
            errors = [OUTPUT if _shows_the_first_line(after) else HIDDEN, HIDDEN]
        files, proofs, is_silent = self._act(words, before, part, errors)
        if is_fed or after:
            self._leave(start, is_last=not after)
        if part.inner:
            self._substituted(part.inner, start, output[1] if output[1] != OUTPUT or not after else HIDDEN)
        if after:
            return
        if is_negated:
            self._ended([], [], [], is_silent=True)
        else:
            self._ended(files, proofs, proofs, is_silent or bool(part.inner) and not words)

    def _substituted(self, pipelines: list[Pipeline], place: _Place, errors: str) -> None:
        """The `$(…)` of a command, which ran before it did."""
        after, self.place, since = self.place, place, len(self.steps)
        self._open("$(")
        self._list(pipelines)
        self._close_substitution()
        for step in self.steps[since:]:
            step.errors = errors if step.errors == ERRORS else HIDDEN
        self.place = after

    def _act(self, words: list[str], before: list[str], part: Command, errors: list[str]) -> tuple[list[_Step], list[_Step], bool]:
        """What the command does to the shell and which files it opens: the
        steps that had to go well for it to, those that its end proves, and
        whether it can fail without a word."""
        program, given = words[0] if words else "", words[1:]
        assigned = [word for word in before if _LEADS_ELSEWHERE.fullmatch(word)]
        if program in _MOVES:
            step = self._move(program, [LIVE] if assigned else given, errors[0])
            return [step], [step], False
        if program in _NOTHING_IS_SURE_AFTER or program == "set" and not _SETS_LITTLE.fullmatch(" ".join(given)) or (
                assigned if not program else program in _SET_VARIABLES and any(map(_LEADS_ELSEWHERE.fullmatch, given))):
            self._needs(_NEVER)
        elif program in ("exit", "return"):
            self._needs(self._leaves(given[0] if program == "exit" and given else "0"))
        elif program in ("break", "continue"):
            self._needs(_NEVER if given else _SKIPPED)
        elif not program and "exec" in before:
            self.place = replace(self.place, is_quiet=self.place.is_quiet or bool(part.written))
        elif _may_move(program, given):
            self.place = replace(self.place, folder=None, pushed=())
        found = self._opens(words, before, errors) if program and not (program == "git" and assigned) else []
        if "exec" in before and program:
            self._needs(_NEVER)
        if program in _SEARCHES:
            return found, found if len(found) == 1 else [], True
        is_silent = program not in _NEVER_FAILS and program not in _SAYS_WHATS_GONE and bool(program)
        return found, found, is_silent or program == "sed" and re.search("[qQ]", " ".join(given)) is not None

    def _needs(self, step: _Step) -> None:
        self.place = replace(self.place, needs=_all_of(self.place.needs, (step,)))

    def _leaves(self, code: str) -> _Step:
        """What had to go well for the shell to be past an `exit`: nothing
        when that would have failed the whole command."""
        is_inside = any(level.kind in ("(", "$(") or level.is_fed for level in self.levels)
        if is_inside or not code.isdigit() or int(code) == 0 or int(code) == 1 and self.one_is_an_answer:
            return _NEVER
        return self._step(OUTPUT)

    def _move(self, program: str, given: list[str], errors: str) -> _Step:
        """`cd`, `pushd` or `popd`. The folder isn't clear after one whose
        operand isn't, or with an option that changes what it means."""
        here = self.place
        operands, options = _operands(given, _CAT)
        target, pushed = operands[0] if operands else "", here.pushed
        folder, led_by = None, here.led_by
        if not options - {"-L", "-q"} and len(operands) <= 1 and not target.startswith("+"):
            if program == "popd":
                folder, pushed = (pushed[0], pushed[1:]) if pushed and not target else (None, ())
            elif target == "-":
                folder = here.before if program == "cd" else None
            elif program == "cd" or target:
                folder = self.shell.place(target or "~", here.folder)
                led_by = () if self.shell.place(target or "~", None) else led_by
            pushed = (here.folder, *pushed) if program == "pushd" else pushed
        step = self._step(errors, tuple(filter(None, (target.removeprefix("-"), *_spellings(folder, self.shell.system)))))
        needs = self.levels[-1].needs(here)
        self.place = _Place(folder, here.folder, () if folder is None else pushed, _all_of(led_by, needs, (step,)), here.needs, here.is_quiet)
        return step

    def _opens(self, words: list[str], before: list[str], errors: list[str]) -> list[_Step]:
        """Keeps each file the program reads, and gives a step for each it
        is given."""
        here, needs, steps = self.place, self.levels[-1].needs(self.place), list[_Step]()
        elsewhere = _started_in(before)
        folder = self.shell.place(elsewhere, here.folder) if elsewhere else here.folder
        ran_in = self.shell.whole(elsewhere, here.folder) if elsewhere else here.folder
        for given in _given_files(self.shell, words, folder, ran_in):
            path, whole = self.shell.place(given.path, given.folder), given.way or self.shell.whole(given.path, ran_in)
            is_seen = path is not None and not given.is_quiet
            step = self._step(
                errors[bool(steps)] if is_seen else HIDDEN,
                tuple(filter(None, given.errors or (given.path, *_spellings(path, self.shell.system), elsewhere))), words[0].rpartition("/")[2])
            steps.append(step)
            if path is not None and given.is_read and names_a_file(given.path):
                led_by = () if self.shell.place(given.path, None) else here.led_by
                read = Read(path, given.searched, _way(whole) if path else "", given.path, given.top if path else None)
                self.files.append(_Opened(read, [*needs, *led_by, step], _all_of(here.needs, led_by)))
        return steps


def _way(whole: str | None) -> str:
    """`Read.reached` of a path with its `..` still in it."""
    return whole if whole and ".." in re.split(r"[\\/]", whole) else ""


def _spellings(path: str | None, system: ModuleType) -> tuple[str, ...]:
    """Every name that an error can call the path by."""
    if not path or system is not ntpath:
        return (path,) if path else ()
    # platform: Git Bash puts `/c/` in the place of `~`, and hands a program that isn't its own `C:/`.
    slashed = path.replace("\\", "/")
    return path, slashed, f"/{slashed[0].lower()}{slashed[2:]}"


@dataclass(frozen=True)
class _Given:
    """A file a program is given: how it is named and the folder that counts
    from, with the way there when `..` could lead elsewhere; whether its
    content is only searched, or not read at all; the names an error would
    say, when they aren't the file's own; and `Read.top`."""

    path: str
    folder: str | None
    way: str | None = None
    searched: bool = False
    is_read: bool = True
    is_quiet: bool = False
    errors: tuple[str, ...] = ()
    top: tuple[str, str] | None = None


def _given_files(shell: _Shell, words: list[str], folder: str | None, ran_in: str | None) -> Iterator[_Given]:
    """The files the program is given. One by another path than the system's
    folders is a program of its own."""
    name = _IN_BIN.sub("", words[0], count=1) if words[0].startswith("/") else words[0]
    if name == "git":
        for shown in _shown(shell, words[1:], None if _names_a_repo(words) else folder, ran_in):
            errors = (shown.path, f"object name '{shown.revision}", f"revision '{shown.revision}", "not a git repository")
            yield _Given(shown.path, shown.folder, shown.way, errors=errors, top=shown.top)
    elif name in _READERS or name in _SAYS_WHATS_GONE:
        operands, options = _file_operands(name, words[1:]) if name in _READERS else _operands(words[1:], _CAT)
        is_read = name in _READERS and not (name == "sed" and any(
            option in _IN_PLACE or len(option) > 3 and "--in-place".startswith(option) for option in options))
        is_quiet = name in _SEARCHES and not options.isdisjoint(("-s", "--no-messages"))
        for operand in operands:
            if operand != "-":
                yield _Given(operand, folder, searched=name in _SEARCHES, is_read=is_read, is_quiet=is_quiet)


def _names_a_repo(words: list[str]) -> bool:
    return any(word.startswith(("--git-dir", "--work-tree", "--namespace")) for word in words)


def _past_starters(words: list[str]) -> tuple[list[str], list[str]]:
    """The words from the program on, and those that start it."""
    rest = commands._past_starters(words)
    rest = rest[1:] if rest[:1] == ["builtin"] else rest
    return rest, words[: len(words) - len(rest)]


def _started_in(before: list[str]) -> str:
    """The folder that `env -C` gives a program; "" without one, and `LIVE`
    when what starts the program may choose it."""
    folder, waiting = "", iter(before)
    for word in waiting:
        if word in ("-C", "--chdir"):
            folder = next(waiting, LIVE)
        elif word.startswith("--chdir="):
            folder = word.partition("=")[2]
        elif word.startswith("--ch") or re.match(r"-[A-Za-z]*C", word) or (
                "sudo" in before and word.startswith("-") and word not in ("-n", "-u", "-g", "-E")):
            return LIVE
    return folder


def _may_move(program: str, given: list[str]) -> bool:
    """Whether the program may be a function that moves the shell, or, alone
    on its line, a folder that the shell goes to."""
    if program in ("source", "."):
        return not (given and given[0].endswith("/activate"))
    if re.search(r"[\\/]", program):
        return not given and not names_a_file(program)
    return bool(program) and program not in _STAYS


def _redirected(part: Command) -> tuple[str, str]:
    """Where the command's output and its errors go."""
    goes = {OUTPUT: OUTPUT, ERRORS: ERRORS}
    for at in part.written:
        number = part.words[at - 1] if at and part.words[at - 1].isdigit() else OUTPUT
        to = part.words[at]
        goes[number] = goes.get(to.removeprefix(commands.DESCRIPTOR), HIDDEN) if to.startswith(commands.DESCRIPTOR) else HIDDEN
    return goes[OUTPUT], goes[ERRORS]


def _shows_the_first_line(after: list[Command]) -> bool:
    """Whether the rest of a pipe lets its first line through."""
    return all(not part.written and re.fullmatch(r"cat|head(?: -(?:n ?)?\d*[1-9]\d*)?", " ".join(part.words)) for part in after)


def _last_program(pipelines: list[Pipeline]) -> str:
    for pipeline in reversed(pipelines):
        words = commands._arguments(pipeline.commands[-1])
        if words and words[0] not in _Walk._CLOSES and not commands.is_a_mark(words[0]):
            return next(iter(_past_starters(words)[0]), "")
    return ""


class _PowerShellWalk:
    """The same for PowerShell, line by line: what stands in braces may not
    have run, and nothing tells of a name but the result's error."""

    def __init__(self, cwd: str) -> None:
        self.shell = _Shell(cwd)
        self.place = _Place(self.shell.folder)
        self.files: list[_Opened] = []
        self.steps: list[_Step] = []

    def run(self, command: str) -> list[_Opened]:
        parts = _powershell(command, by_and=True) or []
        chain: list[_Step] = []
        for at, part in enumerate(parts):
            if part.joined == "||":
                chain = [_NEVER]
            elif part.joined not in ("&&", "|"):
                chain = []
            is_piped = parts[at + 1 : at + 2] != [] and parts[at + 1].joined == "|"
            chain = [*chain, *self._part(part, chain, is_piped)]
        return self.files

    def _part(self, part: _PsPart, chain: list[_Step], is_piped: bool) -> list[_Step]:
        """What the command does; gives what had to go well for it to."""
        words = _with_slashes(part.words, self.shell)
        name, said = words[0][0].casefold(), " ".join(value for word in words for value in word)
        operands, paths, patterned = _parameters(words[1:])
        needs = [*chain, *self.place.needs, *([_NEVER] if part.depth else [])]
        is_quiet = self.place.is_quiet or part.is_quiet or part.is_merged and is_piped or any(
            _PS_HIDES.fullmatch(word[0]) for word in words)
        if name.startswith(LIVE):
            return self._assigned(name, words[1:])
        if name in _PS_READERS:
            if _PS_READERS[name] and not patterned:
                operands = operands[1:]
            return [self._read(value, name, needs, is_quiet) for values in paths + operands for value in values]
        is_a_move = name in _PS_CD or name in ("push-location", "pushd", "pop-location", "popd")
        if is_a_move and not part.depth and part.joined != "|" and not is_piped:
            return self._move(name, words[1:], paths + operands, needs, is_quiet)
        if name in _PS_ENDS:
            self.place = replace(self.place, needs=_all_of(self.place.needs, (_NEVER,)))
        elif _PS_MOVES.search(said) or not _PS_STAYS.fullmatch(name):
            self.place = replace(self.place, folder=None, pushed=())
        return [] if name in ("echo", "write-host", "write-output") else [_kept(self.steps, _Step())]

    def _assigned(self, name: str, words: list[list[str]]) -> list[_Step]:
        """`$name = …`, whose right side can be a command of its own."""
        value = [word[0] for word in words if word != ["="]]
        if "erroractionpreference" in name:
            self.place = replace(self.place, is_quiet=True)
        elif _PS_MOVES.search(" ".join([name.partition("=")[2], *value])) or value and not _PS_STAYS.fullmatch(value[0].casefold()) and (
                len(value) > 1 or re.fullmatch(r"[A-Za-z][\w-]*", value[0])):
            self.place = replace(self.place, folder=None, pushed=())
        return [_kept(self.steps, _Step())]

    def _read(self, name: str, program: str, needs: list[_Step], is_quiet: bool) -> _Step:
        here = self.place
        path = self.shell.place(name, here.folder)
        step = _kept(self.steps, _Step(HIDDEN if is_quiet or path is None else ERRORS, _ps_named(path, name), "get-content"))
        if path is not None and names_a_file(name):
            led_by = () if self.shell.place(name, None) else here.led_by
            # platform: PowerShell on Windows drops the name before a `..`, wherever a link of that name leads.
            way = _way(self.shell.whole(name, here.folder)) if path and not self.shell.is_windows else ""
            read = Read(path, _PS_READERS[program], way, name)
            self.files.append(_Opened(read, [*needs, *led_by, step], _all_of(here.needs, led_by)))
        return step

    def _move(self, name: str, words: list[list[str]], operands: list[list[str]], needs: list[_Step], is_quiet: bool) -> list[_Step]:
        here, folder, pushed = self.place, None, self.place.pushed
        target = operands[0][0] if len(operands) == 1 and len(operands[0]) == 1 else ""
        is_plain = all(not word[0].startswith("-") or word[0].casefold() in ("-path", "-literalpath", "-passthru") for word in words)
        if name in ("pop-location", "popd"):
            folder, pushed = (pushed[0], pushed[1:]) if pushed and not words else (None, ())
        elif target == "-" and len(words) == 1:
            folder = here.before
        elif target and is_plain:
            folder = self.shell.place(target, here.folder)
            pushed = (here.folder, *pushed) if name in ("push-location", "pushd") else pushed
        step = _kept(self.steps, _Step(HIDDEN if is_quiet else ERRORS, _ps_named(folder, target)))
        self.place = _Place(folder, here.folder, () if folder is None else pushed, _all_of(here.led_by, needs, (step,)), here.needs, here.is_quiet)
        return [step]


def _ps_named(path: str | None, given: str) -> tuple[str, ...]:
    """What stands between quotes in PowerShell's error: the path, of which
    only the last part is known when it has no place."""
    return tuple(filter(None, (path or re.split(r"[\\/:]", given)[-1],)))
