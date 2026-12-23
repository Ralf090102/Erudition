"""`erudition hook git-guard`: a PreToolUse hook (matcher `Bash`) that blocks
destructive git commands before Claude Code runs them.

It reads each git invocation in the command (global options such as
`-C <path>` and `-c key=val` are skipped, so `git -C repo …` is judged like
`git …`) and blocks:

- `push` that can lose remote history: `--force`, `-f`, `--force-with-lease`,
  `--force-if-includes`, `--mirror`, `--prune`, `--delete`/`-d`, a `+refspec`
  or a `:branch` deletion. A plain push only fast-forwards, so it goes through.
- `reset --hard`, `clean -f…`, `branch -D`, `checkout .`, `restore .`.

A command split over lines with backslashes is judged as the one bash makes
of it (`joined`). It is read twice. Once with quotes ignored and every `git`
word checked, so `sh -c "git push -f"` is caught; the cost is that a commit
message quoting a blocked command is blocked too (write such text with a file
tool instead). Once in the shell's own words, so a quoted value or path hides
no git command (`git -c user.name="T Y" commit`).
Started as a port of mattpocock/skills' git-guardrails-claude-code script,
which blocks every push.

For a non-personal account, `account_block` also judges where a command
writes (v6/06): a `commit` or `push` in a repo under `projects_root` that is
personal or in a zone the account can't write, or in a repo the guard can't
place (`cd "$X" && git push`); a command that opens or changes the vault's
`machines.toml` or `access.lock` (see `_vaults_access_file`: naming them is
fine); `erudition ui` with CLAUDE_CONFIG_DIR unset or changed, which opens
another account's page (`_starts_anothers_page`), and a command that opens
the vault's `ui.json` or `ui-logins.json`, or its `.erudition` folder as a
whole (`_PageFiles`), both against accidents: what a script hides from the
command line gets through (v21/05); a command so big that judging it would
outlast the hook, after which it would run (`TooMuchError`);
`erudition access approve|migrate|purge`, `erudition zone …`
and `erudition scope add` under any module or script name, and a Python
command that calls the access-changing code (`write_lock`, `access_cli`,
`scope_cli`, `cli.main`); and changes to where a repo pushes (`git remote
add|set-url|rename|remove`, `git config` writes to `remote.*`, `url.*` or
`include*`, and the same keys through `git -c` or `--config-env`). The
working repo follows a plain `cd <path>` or `pushd <path>` that starts a
segment, from the hook's cwd, and `git -C <path>`. Any other directory change
(`cd` inside `sh -c` or a subshell, `cd -P`, `builtin cd`, `popd`, `env -C`)
and any `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_INDEX_FILE` or
`GIT_CONFIG*` variable in the command leaves the repo unknown, so a commit or
push after it is refused. A `cd` carries only across `&&`: after `;`, `||`,
`&`, `|` or a newline the next command may run where the shell started, so
the repo is unknown from there on. A `cd` or `-C` path holding a backslash
leaves it unknown too. On Windows a path written the Git Bash or Cygwin way
(`/d/x`, `/cygdrive/d/x`) names drive `D:`, and any other path rooted without
a drive (`/srv`), with a drive but no root (`D:x`), a device path (`//?/D:/x`)
or a `..` above a drive root (`/c/../d`) leaves the repo unknown.
"""

from __future__ import annotations

import fnmatch
import os
import posixpath
import re
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate, chain, dropwhile, islice
from pathlib import Path, PureWindowsPath

from erudition import access, shellread
from erudition.manifest import folded, same_path_key
from erudition.shellread import LIVE, Command, Pipeline

BLOCK = 2
ALLOW = 0

_GLOBAL_OPTIONS_TAKING_A_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
_JOINERS = re.compile(r"([;&|\n]+)")
_STRIP = re.compile(r"[\"'`()$]")
_QUOTING = re.compile(r"[\"'\\]")
_SPACE = re.compile(r"\s")
_MOST_ARGUMENTS = 300_000


def check(hook_input: dict) -> tuple[int, str]:
    """(exit code, stderr message) for one PreToolUse call."""
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    reason = dangerous(command) if isinstance(command, str) else None
    if reason:
        return BLOCK, (
            f"BLOCKED: '{command}' matches dangerous pattern '{reason}'. "
            "The user has prevented you from doing this."
        )
    return ALLOW, ""


_PAIR = re.compile(r"\\\r?\n")
_UNESCAPED_PAIR = re.compile(r"(?<!\\)((?:\\\\)*+)\\\r?\n")
_MAY_COMMENT = re.compile(r"(?:^|[\s;&|()\"'`])#")
_HEREDOC = r"""<<(?P<tabs>-?)(?!<)(?:[ \t]|\\\r?\n)*(?P<end>(?:'[^']*'|"[^"]*"|\\[^\r\n]|[^\s;&|<>()'"\\])+)"""
_PIECE = re.compile(
    rf"""(?P<pair>\\\r?\n) | \\[\s\S]? | (?P<quoted>'[^']*'?) | \$'(?:[^'\\]+|\\[\s\S])*+'? | (?P<heredoc>{_HEREDOC})
    | <+ | (?P<opens>\$\{{|[("`]) | (?P<closes>[)}}]) | (?P<comment>\#) | (?P<newline>\n) | \$ | [^\\'"`$()}}\#<\n]+""", re.VERBOSE)
_PIECE_IN_QUOTES = re.compile(r"""(?P<pair>\\\r?\n) | \\[\s\S]? | (?P<opens>\$\(|`) | (?P<closes>") | \$ | [^\\"`$]+""", re.VERBOSE)
_CLOSED_BY = {"${": "}", "(": ")", "$(": ")", "<(": ")", ">(": ")", '"': '"', "`": "`"}
_LINE = re.compile(r"[^\n]*\n?")
_LOGICAL_LINE = re.compile(r"(?:[^\\\n]+|\\(?:\r\n|[\s\S])?)*+\n?")
_MOST_ENDLESS = 8


def _scan(text: str, at: int = 0, closer: str = "") -> Iterator[tuple[str, int, int]]:
    """The pieces of `text` from `at` as bash reads them, each its kind (""
    for most), start and end, up to the one that closes `closer`, which is an
    "end"."""
    levels = [closer]
    heredocs = _Heredocs(text)
    last = "\n"
    while at < len(text):
        piece = (_PIECE_IN_QUOTES if levels[-1] == '"' else _PIECE).match(text, at)
        assert piece is not None
        start, at, kind, found = at, piece.end(), piece.lastgroup or "", piece.group()
        if found == levels[-1]:
            levels.pop()
            if not levels:
                yield "end", start, at
                return
        elif kind == "opens":
            levels.append(_CLOSED_BY[found])
        elif kind == "heredoc":
            heredocs.opened(piece)
        elif kind == "comment" and levels[-1] != "}" and last in " \t\n;&|()`":
            stop = text.find("\n", at)
            stop = len(text) if stop < 0 else stop
            closing = text.find("`", at, stop) if levels[-1] == "`" else -1
            at = stop if closing < 0 else closing
        yield kind, start, at
        last = last if kind == "pair" else text[at - 1]
        if kind == "newline":
            for start, end, quoted in heredocs.bodies(at):
                yield "quoted body" if quoted else "body", start, end
                at = end


class _Heredocs:
    """The heredocs of `text` whose bodies start with the next line. One with
    no end counts as commands, and after a few of those no other is looked for."""

    def __init__(self, text: str) -> None:
        self.text = text
        self._waiting: list[tuple[str, bool, bool]] = []
        self._endless: set[str] = set()

    def opened(self, piece: re.Match[str]) -> None:
        end = piece.group("end")
        delimiter = re.sub(r"""\\(.)|['"]""", r"\1", end)
        self._waiting.append((delimiter, _QUOTING.search(end) is not None, bool(piece.group("tabs"))))

    def bodies(self, at: int) -> Iterator[tuple[int, int, bool]]:
        """Where each waiting one starts, from `at` on, and ends, its last line
        included, and whether its delimiter is quoted."""
        waiting, self._waiting = self._waiting, []
        for delimiter, quoted, tabs in waiting:
            if delimiter in self._endless or len(self._endless) == _MOST_ENDLESS:
                continue
            end = self._end(at, delimiter, quoted, tabs)
            if end is None:
                self._endless.add(delimiter)
            else:
                yield at, end, quoted
                at = end

    def _end(self, at: int, delimiter: str, quoted: bool, tabs: bool) -> int | None:
        while at < len(self.text):
            found = (_LINE if quoted else _LOGICAL_LINE).match(self.text, at)
            assert found is not None
            at = found.end()
            line = (found.group() if quoted else _UNESCAPED_PAIR.sub(r"\1", found.group())).rstrip("\r\n")
            if (line.lstrip("\t") if tabs else line) == delimiter:
                return at
        return None


def joined(command: str, code: bool = False) -> str:
    """`command` without each backslash and line break that bash takes out:
    outside quotes, in double quotes and in a heredoc, but not in single
    quotes, a comment, a heredoc whose delimiter is quoted, or behind
    another backslash. With `code` a text in single quotes or such a heredoc
    is joined too (`_code_joined`), for a rule that reads a quoted text as
    commands."""
    if _PAIR.search(command) is None:
        return command
    done = []
    for kind, start, end in _scan(command):
        piece = command[start:end]
        if kind in ("pair", "heredoc"):
            piece = _PAIR.sub("", piece)
        elif kind == "body":
            piece = _UNESCAPED_PAIR.sub(r"\1", piece)
        elif code and kind in ("quoted", "quoted body"):
            piece = _code_joined(piece)
        done.append(piece)
    return "".join(done)


def _code_joined(text: str) -> str:
    """`text` that some program may run, with every line break behind a
    backslash taken out. Where the line may hold a comment, which no
    backslash carries over, a space stays."""
    def between(pair: re.Match[str]) -> str:
        line = text[text.rfind("\n", 0, pair.start()) + 1 : pair.start()]
        return pair.group(1) + (" " if _MAY_COMMENT.search(line) else "")

    return _UNESCAPED_PAIR.sub(between, text)


_WORD_PIECE = re.compile(
    rf"""(?P<blank>[ \t\r]+) | \\(?P<escaped>[\s\S]?) | '(?P<single>[^']*)'? | \$'(?P<ansi>(?:[^'\\]+|\\[\s\S])*+)'? | (?P<double>")
    | (?P<heredoc>{_HEREDOC}) | (?P<opens>\$\(|\$\{{|[<>]\(|`) | (?P<redirect>&?[<>]+[&|]?) | (?P<joiner>[;&|]+|\n) | (?P<group>[()])
    | (?P<comment>\#) | (?P<plain>\$|[^\\'"`$()\#<>;&|\ \t\r\n]+)""", re.VERBOSE)
_DEEPEST = 8


@dataclass
class _Part:
    """One simple command as the shell reads it: its words without their
    quotes, `$` for what only the shell knows and its redirects left out; its
    text; what joins it to the next; and the texts in it that hold more than
    a word, which may be commands of their own."""

    words: list[str]
    texts: list[str]
    raw: str = ""
    joiner: str = ""


def _parts(text: str) -> Iterator[_Part]:
    part, begun, at = _Part([], []), 0, 0
    word: str | None = None
    skipped = False
    heredocs = _Heredocs(text)

    def ended() -> None:
        nonlocal word, skipped
        if word is not None and not skipped:
            part.words.append(word)
        skipped = skipped and word is None
        word = None

    while at < len(text):
        piece = _WORD_PIECE.match(text, at)
        assert piece is not None
        start, at, kind = at, piece.end(), piece.lastgroup
        if kind in ("blank", "group"):
            ended()
        elif kind == "joiner":
            ended()
            if piece.group() == "\n":
                for opened, end, _ in heredocs.bodies(at):
                    part.texts.append(text[opened:end])
                    at = end
            if part.words or part.texts:
                part.raw, part.joiner = text[begun:start], piece.group()
                yield part
                part = _Part([], [])
            begun = at
            skipped = False
        elif kind == "comment" and word is None:
            stop = text.find("\n", at)
            at = len(text) if stop < 0 else stop
        elif kind == "heredoc":
            ended()
            heredocs.opened(piece)
        elif kind == "redirect":
            word = None if word is not None and word.isdigit() else word
            ended()
            skipped = True
        elif kind == "double":
            value, inner, at = _double_quoted(text, at)
            word = (word or "") + value
            part.texts += [value, *inner]
        elif kind == "opens":
            inside, at = _inside(text, at, piece.group())
            word = (word or "") + "$"
            part.texts.append(inside)
        else:
            value = piece.group(kind) if kind in ("escaped", "single", "ansi") else piece.group()
            if kind == "escaped":
                value = value if value in (" ", "\t", "") else f"\\{value}"
            elif kind in ("single", "ansi"):
                part.texts.append(value)
                value = f"${value}" if kind == "ansi" and "\\" in value else value
            word = (word or "") + value
    ended()
    if part.words or part.texts:
        part.raw = text[begun:]
        yield part


def _double_quoted(text: str, at: int) -> tuple[str, list[str], int]:
    """What the double quotes opened before `at` hold, the texts bash runs in it, and where it ends."""
    value, inner = [], []
    while at < len(text):
        piece = _PIECE_IN_QUOTES.match(text, at)
        assert piece is not None
        found, kind, at = piece.group(), piece.lastgroup, piece.end()
        if kind == "closes":
            break
        if kind == "opens":
            inside, at = _inside(text, at, found)
            inner.append(inside)
            found = "$"
        elif kind == "pair":
            found = ""
        elif found[0] == "\\" and found[1:] in ("$", "`", '"', "\\"):
            found = found[1:]
        value.append(found)
    return "".join(value), inner, at


def _inside(text: str, at: int, opening: str) -> tuple[str, int]:
    """What the `opening` before `at` holds, and where it ends: at the end of
    `text` when nothing closes it."""
    end = at
    for kind, start, end in _scan(text, at, _CLOSED_BY[opening]):
        if kind == "end":
            return text[at:start], end
    return text[at:end], end


def _shell_parts(text: str, depth: int = 0) -> Iterator[_Part]:
    """Every part of `text` and of the texts in it, `_DEEPEST` levels down."""
    for part in _parts(text):
        yield part
        if depth < _DEEPEST:
            for inner in part.texts:
                if _SPACE.search(inner):
                    yield from _shell_parts(inner, depth + 1)


def _has_quoting(text: str) -> bool:
    return any(char in text for char in "\"'\\$`<>")


def dangerous(command: str) -> str | None:
    """The blocked pattern the command matches, e.g. "git push --force", else
    None. Read twice: with every quote a blank, so that no quoted command is
    missed, and as the shell reads it, so that no quoted value is taken for
    the subcommand."""
    command = joined(command, code=True)
    readings = [segment.split() for segment in _JOINERS.split(_STRIP.sub(" ", command))[::2]]
    if _has_quoting(command):
        readings += [part.words for part in _shell_parts(command)]
    return next((reason for words in readings if (reason := _destructive(words))), None)


def _is_git(word: str) -> bool:
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name in ("git", "git.exe")


def _destructive(words: list[str]) -> str | None:
    """The first destructive git command among `words`. A git word's
    arguments are all the words after it, so they are read once, from the
    last: what each would mean as the subcommand, and where the options from
    it on end."""
    if not any(_is_git(word) for word in words):
        return None
    as_subcommand: list[str | None] = [None] * len(words)
    options_end = [len(words)] * (len(words) + 2)
    first: dict[str, str] = {}
    for i in range(len(words) - 1, -1, -1):
        word = words[i]
        as_subcommand[i] = first.get(word)
        options_end[i] = i if word[:1] != "-" else options_end[i + (2 if word in _GLOBAL_OPTIONS_TAKING_A_VALUE else 1)]
        if (
            word in ("--mirror", "--prune")
            or word.startswith(("--force", "--delete", "+"))
            or (re.fullmatch(r"-[A-Za-z]+", word) and set(word[1:]) & {"f", "d"})
            or (word.startswith(":") and len(word) > 1)
        ):
            first["push"] = f"git push {word}"
        if word == "--hard":
            first["reset"] = "git reset --hard"
        if word == "--force" or re.fullmatch(r"-[A-Za-z]*f[A-Za-z]*", word):
            first["clean"] = f"git clean {word}"
        if word == ".":
            first["checkout"], first["restore"] = "git checkout .", "git restore ."
        if re.fullmatch(r"-[A-Za-z]*D[A-Za-z]*", word):
            first["branch"] = "git branch -D"
        elif word in ("--delete", "--force", "-f"):
            first["a branch's delete" if word == "--delete" else "a branch's force"] = word
            if "a branch's delete" in first and "a branch's force" in first:
                first.setdefault("branch", "git branch --delete --force")
    return next((reason for i, word in enumerate(words)
                 if _is_git(word) and options_end[i + 1] < len(words) and (reason := as_subcommand[options_end[i + 1]])), None)


_ACCESS_FILES = ("machines.toml", "access.lock")
_ACCESS_FILE = re.compile(r"machines\.toml|access\.lock", re.IGNORECASE)


def _access_file(text: str) -> re.Match[str] | None:
    """The first access file named in `text`, in any spelling that opens it."""
    return _ACCESS_FILE.search(folded(text))


_FRAGMENT = re.compile(r"[\s=@,;<>|&()\"'`]+|(?<![A-Za-z]):|(?<=[A-Za-z]{2}):")
_PLAIN_WORD = re.compile(r"[\w./\\~+@:=,-]*")
_GLOB = re.compile(r"[*?\[]")
_INTERPRETER = re.compile(
    r"(?:python|pypy)[\d.]*|(?:ba|z|da|k|fi|c|tc)?sh|node|deno|bun|ruby|perl|php|lua|[gmn]?awk|osascript|pwsh|powershell"
    r"|cmd|ssh|eval|watch|su|script|parallel|expect|tclsh|xonsh|nu|tmux|screen", re.IGNORECASE)
_INLINE_CODE = re.compile(r"-[A-Za-z]*[ceE]|-p|-r|--eval|--print|-Command|/c")
_WHAT_PYTHON_RUNS = re.compile(r"-[ABD-Zabd-ln-z]*([cm])")
_ENV_SPLITS = ("-S", "--split-string")
_FOLDER_OPTIONS = ("-C", "--chdir", "--directory", "--git-dir", "--work-tree")
_HOME = re.compile(r"~[^\s/~]+")
_MOST_HOMES = 1_000
_LONGEST_PATH = 4096
_MOST_FOLDERS = 64
_MOST_LOOKUPS = 5_000
_MOST_LISTED = 50_000
_MOST_PIPED = 100
_ADMIN = re.compile(
    r"(?<![\w.-])([\w.-]++)\s+(access\s+(?:approve|migrate|purge|suggest|show|export)|zone|scope\s+(?:add|show|export))\b", re.IGNORECASE
)
_ADMIN_PROGRAM = re.compile(r"\berudition", re.IGNORECASE)
_PYTHON = re.compile(r"\bpython[\d.]*(?:\.exe)?\b", re.IGNORECASE)
_ADMIN_CODE = re.compile(r"\b(write_lock|access_cli|scope_cli|cli\.main)\b")
_REMOTE_CHANGES = {"add", "set-url", "rename", "remove", "rm"}
_CONFIG_WRITE_FLAGS = {"--add", "--replace-all", "--unset", "--unset-all", "--rename-section", "--remove-section"}
_CONFIG_WRITE_VERBS = {"set", "unset", "rename-section", "remove-section"}
_UNPLACEABLE = {"--git-dir", "--work-tree"}
_CONFIG_OPTIONS = ("-c", "--config-env")
_CONFIG_VALUE_OPTIONS = {"-f", "--file", "--blob", "--type", "-t", "--default", "--comment", "--value", "--url"}
_REDIRECT_KEYS = ("remote", "url.", "include")
_CD_WORDS = {"cd", "pushd", "popd", "chdir"}
_GIT_ENV = re.compile(r"\bGIT_(?:DIR|WORK_TREE|COMMON_DIR|INDEX_FILE|CONFIG\w*)\b")
_ENV = re.compile(r"\benv\b")
_CHDIR = re.compile(r"\s(?:-C|--chdir)\b")

RepoCheck = Callable[[Path], "str | None"]


def _dynamic(word: str) -> bool:
    return "$" in word or "`" in word


_GIT_BASH_DRIVE = re.compile(r"(?:/cygdrive)?/([A-Za-z])(?=/|$)")


def windows_target(target: str) -> str | None:
    """A `cd` or `git -C` path as Windows places it: `/d/x` and
    `/cygdrive/d/x` become `D:/x`. None for a path rooted without a drive
    (`/srv`, `\\srv`: on the current drive, or Git Bash's install folder),
    with a drive but no root (`D:x`: against that drive's own current
    folder), or a device path (`\\\\?\\D:\\x`, `\\\\.\\x`), whose drive the
    zone check doesn't read as `D:`."""
    slashed = target.replace("\\", "/")
    if slashed.startswith(("//?/", "//./")):
        return None
    drive = _GIT_BASH_DRIVE.match(slashed)
    if drive:
        slashed = f"{drive.group(1).upper()}:/{slashed[drive.end():].lstrip('/')}"
    pure = PureWindowsPath(slashed)
    return None if bool(pure.drive) != bool(pure.root) else slashed


def _climbs_above_drive(path: PureWindowsPath) -> bool:
    """True when a `..` in `path` goes above its drive root, where Git Bash
    lands in its own install folder (`/c/..`) instead of staying on `C:\\`."""
    return any(depth < 0 for depth in accumulate(-1 if part == ".." else 1 for part in path.parts[1:]))


def _place(base: Path | None, target: str) -> Path | None:
    """Where a `cd` or `git -C` to `target` lands from `base` (None when
    unknown), else None when the guard can't tell. A backslash makes any path
    unplaceable: quotes are gone by now, so an escape (`\\.` is `.` to the
    shell) and a literal backslash look the same."""
    if _dynamic(target) or "\\" in target or len(target) > _LONGEST_PATH:
        return None
    if sys.platform == "win32":
        # platform: Git Bash spells D: as /d/ (Cygwin /cygdrive/d/), which pathlib puts on the cwd's drive
        native = windows_target(target)
        if native is None:
            return None
        pure = PureWindowsPath(native)
        if pure.is_absolute():
            return None if _climbs_above_drive(pure) else Path(os.path.normpath(native))
        if base is not None and not native.startswith("~") and _climbs_above_drive(PureWindowsPath(str(base)) / pure):
            return None
    path = _from_home(target) if target.startswith("~") else Path(target)
    if path is not None and path.is_absolute():
        return Path(os.path.normpath(path))
    return None if base is None or path is None else Path(os.path.normpath(base / path))


def _from_home(path: str) -> Path | None:
    """Where a `path` that starts with `~` or `~name` leads, None when nobody has that name."""
    whose, _, rest = path.partition("/")
    home = _home_of(whose, os.path.expanduser("~"))
    return None if home is None else Path(home, rest.lstrip("/"))


@lru_cache(maxsize=None)
def _home_of(whose: str, own: str) -> str | None:
    """The home that `whose` (`~`, `~name`) stands for, `own` being this account's."""
    if whose == "~":
        return own
    try:
        home = os.path.expanduser(whose) if _HOME.fullmatch(whose) else whose
    except ValueError:
        return None
    return None if home.startswith("~") else home


def _bound_homes(command: str) -> None:
    """Looking up a person's home asks the system, so a command may name only so many."""
    names = set(_HOME.findall(command))
    if sum(_MOST_SPELLINGS if "{" in name else 1 for name in names) > _MOST_HOMES:
        raise TooMuchError("it names the homes of too many people")


def _moved(here: Path | None, target: str | None) -> Path | None:
    if target is None:
        return Path.home()
    if here is None or target == "-":
        return None
    return _place(here, target)


@dataclass(frozen=True)
class _Folders:
    """Every folder a command may be in when it opens a file. A `cd` adds one
    and drops none, since the guard can't tell whether it ran, succeeded or
    stayed in a subshell. `unknown` once one can't be placed."""

    known: frozenset[Path]
    unknown: bool

    def after(self, target: str) -> _Folders:
        if target == "-" or LIVE in target or len(self.known) > _MOST_FOLDERS:
            return _Folders(self.known, True)
        places = [_place(folder, _slashed(target)) for folder in self.known or (None,)]
        return _Folders(self.known | {p for p in places if p is not None}, self.unknown or None in places)

    def can_place(self, path: str) -> bool:
        """Whether every place `path` may point to can be told. The folder
        nearest to the root answers for all: a path that stays below the
        root from there does from every other."""
        path = _slashed(path)
        if LIVE in path:
            return False
        nearest = min(self.known, key=lambda folder: len(folder.parts), default=None)
        return _full(path) is not None or (not self.unknown and nearest is not None and _place(nearest, path) is not None)


def _slashed(path: str) -> str:
    return path.replace("\\", "/") if sys.platform == "win32" else path


def _full(path: str) -> Path | None:
    """Where a `path` that doesn't depend on the folder leads, else None."""
    return _place(None, path) if path[:1] in ("/", "~") or sys.platform == "win32" else None


class TooMuchError(ValueError):
    """A command that would take the guard longer than its hook has. It is
    refused where the guard has to be sure, since nobody writes one."""


class _Places:
    """Where the paths of one command lead, links followed. A relative path
    may start in every folder the command may be in. From one where its first
    part doesn't exist it leads nowhere but below that folder, so it isn't
    followed there. Each path is followed and each folder listed once, and
    after `_MOST_LOOKUPS` the command is too much."""

    def __init__(self, folders: _Folders, vault: Path | None) -> None:
        self.folders = folders
        self.vault = None if vault is None else _real_parts(vault)
        self.page = None if vault is None else _real_parts(vault / _PAGE_FOLDER)
        self.starts = {folder: _real_parts(folder) for folder in folders.known}
        self._above_the_page = {folder for folder, start in self.starts.items() if _leads_to(start, self.page)}
        self._in_the_vault = self.vault is not None and any(_leads_to(self.vault, start) for start in self.starts.values())
        self._followed: dict[str, list[tuple[str, ...]]] = {}
        self._listed: dict[Path, frozenset[str] | None] = {}
        self._lookups = 0

    def follow(self, path: str) -> list[tuple[str, ...]]:
        """The parts of each real path that `path` leads to."""
        if path not in self._followed:
            self._followed[path] = [parts for place in self._candidates(_slashed(path)) if (parts := self._look_up(place))]
        return self._followed[path]

    def _candidates(self, path: str) -> Iterator[Path]:
        full = _full(path)
        if full is not None:
            yield full
            return
        first = folded(path.partition("/")[0])
        for folder in self.starts:
            if first in ("", ".", "..") or folder in self._above_the_page or self._holds(folder, first):
                place = _place(folder, path)
                if place is not None:
                    yield place

    def _holds(self, folder: Path, name: str) -> bool:
        if folder not in self._listed:
            self._listed[folder] = _listing(folder)
        names = self._listed[folder]
        return names is None or name in names

    def _look_up(self, place: Path) -> tuple[str, ...]:
        self._lookups += 1
        if self._lookups > _MOST_LOOKUPS:
            raise TooMuchError("its paths may lead to too many places")
        return _real_parts(place)

    def in_the_vault(self, path: str) -> bool:
        """Whether `path` may lead to the vault or into it."""
        if self.vault is None:
            return False
        if self._in_the_vault and _full(_slashed(path)) is None and ".." not in _slashed(path).split("/"):
            return _place(next(iter(self.starts)), _slashed(path)) is not None
        return any(_leads_to(self.vault, parts) for parts in self.follow(path))

    def above_the_vault(self, path: str) -> bool:
        return any(_leads_to(parts, self.vault) for parts in self.follow(path))


def _real_parts(place: Path) -> tuple[str, ...]:
    """The parts of `place` with its links followed, as `same_path_key`
    compares them; none when it can be no file."""
    try:
        return tuple(same_path_key(part) for part in place.expanduser().resolve().parts)
    except (OSError, RuntimeError, ValueError):
        return ()


def _leads_to(above: tuple[str, ...], below: tuple[str, ...] | None) -> bool:
    return bool(above) and below is not None and below[: len(above)] == above


def _listing(folder: Path) -> frozenset[str] | None:
    """The names in `folder`, none for a folder that isn't there, None for one that can't be read whole."""
    try:
        with os.scandir(folder) as entries:
            names = frozenset(folded(entry.name) for entry in islice(entries, _MOST_LISTED))
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return frozenset()
    except OSError:
        return None
    return names if len(names) < _MOST_LISTED else None


def _targets_at(command: Command) -> dict[int, str]:
    """What each `cd` and each folder option of `command` is given, by the position of the word that holds it."""
    found = {}
    words = command.words
    for at, word in enumerate(words):
        if word in ("cd", "pushd", "chdir"):
            to = next((n for n in range(at + 1, len(words)) if words[n] == "-" or words[n][:1] != "-"), None)
            if to is None:
                found[at] = "~"
            else:
                found.setdefault(to, words[to])
        elif word in _FOLDER_OPTIONS:
            found[at + 1] = words[at + 1] if at + 1 < len(words) else ""
        elif word.startswith(_FOLDER_OPTIONS):
            found[at] = word.partition("=")[2] if "=" in word else word[2:]
    return found


def _folder_targets(pipelines: list[Pipeline]) -> Iterator[str]:
    for command in (c for p in pipelines for c in p.commands):
        yield from _targets_at(command).values()


def _folders(pipelines: list[Pipeline], cwd: str | None) -> _Folders:
    folders = _Folders(frozenset([Path(cwd)]) if cwd else frozenset(), not cwd)
    for target in _folder_targets(pipelines):
        folders = folders.after(target)
    return folders


def _vaults_access_file(command: str, cwd: str | None, vault: Path | None) -> str | None:
    """The access file `command` may open or change, else None.

    A word that ends in either name is a path: it is refused when one of the
    folders the command may be in puts it in the vault, links followed, or
    when it can't be placed (`"$D/access.lock"`). Inside a longer text it is
    refused only where it spells a path into the vault. Refused outright: a
    mention in code given to an interpreter (`python -c`, `sh -c`, a heredoc
    or a pipe into one), beside a path to the vault or a folder above it
    (`find ~ -name access.lock`), in a command that can't be read, or with no
    vault to compare with."""
    found = _access_file(_QUOTING.sub("", _code_joined(command)))
    if found is None:
        return None
    pipelines = shellread.read(command) if vault is not None else None
    if vault is None or pipelines is None or _in_code(pipelines):
        return found.group(0)
    places = _Places(_folders(pipelines, cwd), vault)
    words = list(dict.fromkeys(w for p in pipelines for c in p.commands for w in c.words))
    named = [w for w in words if _access_file(w)]
    if any(_opens_the_vaults(w, places) for w in named):
        return found.group(0)
    parts = dict.fromkeys(part for w in words for part in ([w] if _SPACE.search(w) else _FRAGMENT.split(w)))
    if named and any(_covers_the_vault(part, places) for part in parts):
        return found.group(0)
    return found.group(0) if _beside_an_unknown_path(pipelines, places) else None


def _beside_an_unknown_path(pipelines: list[Pipeline], places: _Places) -> bool:
    """True when an access file is named as a word of its own and the shell
    may join it to a folder only it knows: a variable in the same command
    (`cp <file> "$D"`), or a path with one anywhere (`rm "$D/$f"`)."""
    commands = [c for p in pipelines for c in p.commands]
    if not any(_is_access_file(w) and not _SPACE.search(w) for c in commands for w in c.words):
        return False
    for command in commands:
        named = any(_is_access_file(w) and not _SPACE.search(w) for w in command.words)
        for word in command.words:
            before, live, _ = word.partition(LIVE)
            if live and (named or ("/" in word and (not before or _covers_the_vault(before, places)))):
                return True
    return False


def _is_access_file(path: str) -> bool:
    return folded(path).endswith(_ACCESS_FILES)


def _opens_the_vaults(word: str, places: _Places) -> bool:
    parts = dict.fromkeys(p for p in (word, *_FRAGMENT.split(word)) if _is_access_file(p))
    for part in parts:
        glob = _GLOB.search(part)
        if glob:
            above = part[: glob.start()].rpartition("/")
            if _covers_the_vault(above[0] + above[1] or ".", places):
                return True
        folder, slash, _ = _slashed(part).rpartition("/")
        if places.in_the_vault(part) or places.in_the_vault(folder + slash or "."):
            return True
    if not _is_access_file(word):
        return False
    last = word.split()[-1]
    return "{" in last or not places.folders.can_place(_FRAGMENT.split(word)[-1]) or (LIVE in word and "/" in last)


def _covers_the_vault(part: str, places: _Places) -> bool:
    """True for a path to the vault, into it, or to a folder above it."""
    return part != "" and places.folders.can_place(part) and (places.in_the_vault(part) or places.above_the_vault(part))


def _in_code(pipelines: list[Pipeline]) -> bool:
    """True when code given to an interpreter names an access file: in a
    heredoc, here-string or pipe into it, or beside its inline-code option."""
    for run in _interpreters(pipelines):
        if any(_access_file(_code_joined(text)) for c in run.given for text in c.texts):
            return True
        inline = _program(run.words[run.at]) == "eval" or any(_INLINE_CODE.fullmatch(word) for word in run.words[run.at + 1 :])
        everyone = [c for p in pipelines for c in p.commands] if run.piped else run.given
        named = [w for c in everyone for w in c.words if _access_file(_code_joined(w))]
        if any(inline or not _PLAIN_WORD.fullmatch(w) for w in named):
            return True
    return False


@dataclass(frozen=True)
class _Interpreter:
    """A command that runs an interpreter: its words, which of them names
    it, whether a pipe feeds it, and every command whose words or heredocs
    may be its code."""

    words: list[str]
    at: int
    piped: bool
    given: list[Command]

    def code(self) -> list[str]:
        """What it may run: each text fed to it, each word that is more than
        a name or a path. The words of a Python that runs a module or a
        script are that program's arguments."""
        own = () if self._runs_a_program() else self.words
        return [_code_joined(text) for c in self.given
                for text in (*c.texts, *(w for w in (own if c.words is self.words else c.words) if not _PLAIN_WORD.fullmatch(w)))]

    def _runs_a_program(self) -> bool:
        if not _PYTHON.fullmatch(_program(self.words[self.at])):
            return False
        after = iter(self.words[self.at + 1 :])
        for word in after:
            if word in ("-W", "-X", "--check-hash-based-pycs"):
                next(after, None)
            elif deciding := _WHAT_PYTHON_RUNS.match(word):
                return deciding.group(1) == "m"
            elif word == "-" or not word.startswith("-"):
                return word != "-"
        return False


def _interpreters(pipelines: list[Pipeline]) -> Iterator[_Interpreter]:
    for pipeline in pipelines:
        for i, command in enumerate(pipeline.commands):
            at = next((n for n, word in enumerate(command.words)
                       if _INTERPRETER.fullmatch(_program(word)) or word.startswith(_ENV_SPLITS)), None)
            if at is None:
                continue
            if i > _MOST_PIPED:
                raise TooMuchError("its pipeline is too long")
            given = [c for feeding in pipeline.commands[: i + 1] for c in (feeding, *(
                inner for p in feeding.inner for q in p.walk() for inner in q.commands))]
            yield _Interpreter(command.words, at, i > 0, given)


def _program(word: str) -> str:
    return word.replace("\\", "/").rpartition("/")[2].lower().removesuffix(".exe")


_ACCOUNT_FOLDER = "CLAUDE_CONFIG_DIR"
_PAGE_PROGRAM = re.compile(r"(?:-[a-z]*m)?erudition[\w.@=<>~-]*")
_PAGE_IN_CODE = re.compile(
    r"\berudition[\w.@=-]{0,40}(?:/__main__\.py)?[\"'\s,()\[\]\\]{1,20}ui(?![\w./-])", re.IGNORECASE)
_OTHER_USER = ("sudo", "doas", "su")
_NO_ENVIRONMENT = re.compile(r"-|--i[\w-]*|-[0v]*i\w*")
_NO_ENVIRONMENT_IN_CODE = re.compile(r"\benv\s+(?:-\s|--i|-[0v]{0,4}i)")
_SHELL_SETTERS = ("unset", "export", "declare", "typeset", "local", "readonly", "read", "set", "eval")
_SHELL_LEADS = ("{", "!", "if", "then", "elif", "else", "while", "until", "do", "time", "command", "builtin")
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")


def _starts_anothers_page(command: str, pipelines: list[Pipeline] | None) -> bool:
    """True when `command` runs `erudition ui` with CLAUDE_CONFIG_DIR unset
    or changed, where it opens the page of whichever account that names:
    for that one program (`env -u`, an assignment before it), for the shell
    it runs in (`unset`, `export`), or in code given to an interpreter. A
    variable counts as `ui`, `erudition` or the name when the command spells
    that somewhere else."""
    unquoted = _QUOTING.sub("", _code_joined(command))
    named = _ACCOUNT_FOLDER in unquoted
    if pipelines is None:
        return bool(_PAGE_IN_CODE.search(unquoted)) and _code_leaves_the_account(unquoted)
    commands = [c for p in pipelines for c in p.commands]
    shell_left = any(_shell_leaves_the_account(c.words, named) for c in commands)
    spelled = {part.lower() for c in commands for w in c.words if len(w) <= 200 for part in _FRAGMENT.split(w)}
    for c in commands:
        another_from = 0 if shell_left else _another_from(c.words, named)
        if any(at >= another_from and _is_the_page(program, what, spelled)
               for at, (program, what) in enumerate(zip(c.words, c.words[1:], strict=False))):
            return True
    return any(_PAGE_IN_CODE.search(text)
               and (shell_left or run.at >= _another_from(run.words, named) or _code_leaves_the_account(text))
               for run in _interpreters(pipelines) for text in run.code())


def _is_the_page(program: str, what: str, spelled: set[str]) -> bool:
    """Whether two words in a row are `erudition ui`, however it is started."""
    name = _program(program.removesuffix("/__main__.py").rstrip("/"))
    if LIVE in name:
        return what == "ui" and "erudition" in spelled
    return _PAGE_PROGRAM.fullmatch(name) is not None and (what == "ui" or (LIVE in what and "ui" in spelled))


def _another_from(words: list[str], named: bool) -> int:
    """From which of a command's words on a program runs without the
    account's CLAUDE_CONFIG_DIR or with another: past the last for none."""
    after_env = False
    for at, word in enumerate(words):
        if _names_another(word) or _program(word) in _OTHER_USER:
            return at + 1
        if after_env:
            name = word if word.startswith("-") else _set_name(word)
            if (_ACCOUNT_FOLDER in name or _NO_ENVIRONMENT.fullmatch(word)
                    or (LIVE in name and (named or words[at - 1] in ("-u", "--unset")))):
                return at + 1
        after_env = after_env or _program(word) == "env"
    return len(words) + 1


def _shell_leaves_the_account(words: list[str], named: bool) -> bool:
    """Whether a command changes CLAUDE_CONFIG_DIR for what its shell runs next."""
    for at, word in enumerate(words):
        if word in _SHELL_SETTERS:
            options = any(w[:1] in ("-", "+") for w in words[at + 1 :])
            names = [w.partition("=")[0] if options else _set_name(w) for w in words[at + 1 :]]
            return any(_ACCOUNT_FOLDER in name or (LIVE in name and (named or word == "unset")) for name in names)
    alone = list(dropwhile(lambda word: word in _SHELL_LEADS, words))
    return all(_ASSIGNMENT.match(word) for word in alone) and any(_names_another(word) for word in alone)


def _names_another(word: str) -> bool:
    """Whether `word` sets CLAUDE_CONFIG_DIR to a folder other than the one this session has."""
    name, _, folder = word.partition("=")
    if "=" not in word or name.rstrip("+") != _ACCOUNT_FOLDER:
        return False
    own = access.env_config_dir()
    given = None if LIVE in folder or name != _ACCOUNT_FOLDER else _place(None, _slashed(folder))
    return own is None or given is None or not access.same_folder(given, own)


def _set_name(word: str) -> str:
    """What `word` sets, "" when that changes nothing."""
    return "" if word.startswith(f"{_ACCOUNT_FOLDER}=") and not _names_another(word) else word.partition("=")[0]


def _code_leaves_the_account(code: str) -> bool:
    return _ACCOUNT_FOLDER in code or _NO_ENVIRONMENT_IN_CODE.search(code) is not None


_PAGE_FOLDER = ".erudition"
_PAGE_FILES = ("ui.json", "ui-logins.json")
_BRACES = re.compile(r"\{([^{}]*,[^{}]*)\}")
_MOST_SPELLINGS = 64
_MOST_SPELLED = 10_000
_LEAVES_OUT = re.compile(r"--?(?:exclude|ignore|skip)[\w-]*")
_UNKNOWN_FROM = re.compile(rf"[{LIVE}*?\[{{]")
_VARIABLE = re.compile(rf"{LIVE}(?:\{{[^}}]*\}}|\w+|[@*#?!$-])?")
_VARIABLE_IN_CODE = re.compile(r"\$?\{[^{},]*\}|\$\w+|%[sd]")
_UNTOLD = re.compile(r"\[[^\]]*\]|[^a-z]")
_FILLED_IN = re.compile(rf"[$`{{%{LIVE}]")


@dataclass(frozen=True)
class _PageFiles:
    """Finds the word of a command that opens the vault's `ui.json` or
    `ui-logins.json`, which hold the page's logins, or the folder of the two
    as a whole. Such a name is common in other folders, so a path is refused
    only when it is the vault's own as far as the guard can place it, globs,
    braces and links followed and a variable counting as every name it could
    be; when it can't be placed and ends in `.erudition/` and the name, or in
    `.erudition`; or when a path into the vault stands beside the bare name
    (`find <vault> -name ui.json`)."""

    places: _Places
    targets: list[str]

    def opened_by(self, pipelines: list[Pipeline]) -> bool:
        given = dict.fromkeys((_VARIABLE.sub(LIVE, w), at not in only_named) for p in pipelines for c in p.commands
                              for only_named in [_named_as_no_file(c)] for at, w in enumerate(c.words))
        words = dict.fromkeys((spelling, whole) for whole in (True, False)
                              for spelling in _spelled(w for w, as_file in given if as_file is whole))
        paths = dict.fromkeys((part, whole) for w, whole in words if not _SPACE.search(w) for part in (w, *_FRAGMENT.split(w)))
        texts = [(w, whole) for w, whole in words if _SPACE.search(w)]
        mentioned = dict.fromkeys(part for w, _ in texts for part in _FRAGMENT.split(w))
        coded = _parts_of_code([text for run in _interpreters(pipelines) for text in run.code()])
        return (any(self._is_one(part, whole) or self._ends_like_one(part, whole) for part, whole in paths)
                or any(self._is_one(w, whole) or (LIVE in w and self._ends_like_one(w, whole)) for w, whole in texts)
                or any(self._is_one(part, whole=False) for part in mentioned)
                or any(self._is_one(part) or self._ends_like_one(part, in_code=True) for part in coded)
                or self._stands_beside_the_vault([part for part, _ in paths], coded))

    def in_unread(self, command: str) -> bool:
        """The same for a command that can't be read into words."""
        parts = _parts_of_code([text := _code_joined(command), _QUOTING.sub("", text)])
        return (any(self._is_one(part) or self._ends_like_one(part, in_code=True) for part in parts)
                or self._stands_beside_the_vault([], parts))

    def _is_one(self, path: str, whole: bool = True) -> bool:
        """Whether `path` may lead to one of the vault's two or, with `whole`, to their folder."""
        page = self.places.page
        if page is None or not path or len(path) > _LONGEST_PATH:
            return False
        parts = _slashed(path).split("/")
        glob = next((n for n, part in enumerate(parts) if _UNKNOWN_FROM.search(part)), None)
        if glob is None:
            found = self.places.follow(path)
            if (whole and page in found) or any((*page, name) in found for name in _PAGE_FILES):
                return True
            return _names_one(path) and page in self.places.follow("/".join(parts[:-1]) or ("/" if len(parts) > 1 else "."))
        if not whole and not _may_name_one(path):
            return False
        wanted = [part for part in posixpath.normpath("/".join(parts[glob:])).split("/") if part != "."]
        starts = self.places.follow("/".join(parts[:glob]) + "/") if glob else self.places.starts.values()
        whole = whole and wanted[-1:] != [LIVE]
        return any((whole and _glob_fits(wanted, below)) or any(_glob_fits(wanted, (*below, name)) for name in _PAGE_FILES)
                   for start in dict.fromkeys(starts) if _leads_to(start, page) for below in [page[len(start) :]])

    def _ends_like_one(self, path: str, whole: bool = True, in_code: bool = False) -> bool:
        """Whether a `path` that can't be placed ends in `.erudition/` and
        the name or, with `whole`, in `.erudition`. A glob has to spell some
        of it: `.*` is any hidden name, or a pattern's. In code a path may be
        joined to one the guard doesn't see: there one that starts at
        `/.erudition`, holds a gap to fill in, or ends like the vault's own
        path can't be placed either."""
        if not path or len(path) > _LONGEST_PATH:
            return False
        parts = ["", *(folded(_slashed(path)).rstrip("/") or "/").split("/")]
        if whole and _is_the_page_folder(parts[-1]) and _tells(parts[-1]):
            above, folder = parts[:-1], path
        elif _may_name_one(path) and _is_the_page_folder(parts[-2]) and (_tells(parts[-2]) or _tells(parts[-1])):
            above, folder = parts[:-2], _slashed(path).rpartition("/")[0]
        else:
            return parts[-2] in ("", ".") and ((whole and parts[-1] == ".") or _may_name_one(path)) and any(
                LIVE in target and folded(_slashed(target)).rstrip("/").endswith(f"/{_PAGE_FOLDER}") for target in self.targets)
        known = self.places.folders.can_place("/".join(above[1:] + [_PAGE_FOLDER]))
        from_nowhere = above == ["", ""]
        if not in_code:
            return not known and not from_nowhere
        own = [folded(part) for part in (self.places.vault or ())[1:]]
        return (not known or from_nowhere or _FILLED_IN.search(folder) is not None
                or (len(above) > 1 and not path.startswith("/") and own[-len(above[1:]) :] == above[1:]))

    def _stands_beside_the_vault(self, paths: list[str], coded: list[str]) -> bool:
        """Whether one of the two names stands alone in a command that also
        has a path into the vault, or whose folder only the shell knows
        (`"$D/.erudition/$f"`). `ui-logins.json` and `.erudition/ui.json`
        are nobody else's names, so with those a folder above the vault
        counts too (`find ~ -name ui-logins.json`)."""
        named = [folded(_slashed(part)) for part in paths if _names_one(part)]
        if not named and not any(_names_one(part) for part in coded):
            return False
        telling = any(name.endswith((_PAGE_FILES[1], f"{_PAGE_FOLDER}/{_PAGE_FILES[0]}")) for name in named)
        if any(LIVE in part and _PAGE_FOLDER in folded(_slashed(part)).split("/") for part in paths):
            return True
        known = (path for path in map(_known_start, (*paths, *coded)) if path and self.places.folders.can_place(path))
        if any(self.places.in_the_vault(path) for path in known):
            return True
        return telling and any(path and self.places.folders.can_place(path) and self.places.above_the_vault(path)
                               for path in map(_known_start, paths))


def _known_start(path: str) -> str:
    """`path` up to its first variable, glob or list."""
    known = _UNKNOWN_FROM.split(path, maxsplit=1)[0]
    return known if len(known) <= _LONGEST_PATH else ""


def _parts_of_code(texts: list[str]) -> list[str]:
    """What may be a path in `texts`, brace lists written out."""
    pieces = dict.fromkeys(piece for text in texts for piece in text.split())
    return list(dict.fromkeys(part for spelling in _spelled(_VARIABLE_IN_CODE.sub(LIVE, piece) for piece in pieces)
                              for part in _FRAGMENT.split(spelling)))


def _named_as_no_file(command: Command) -> set[int]:
    """Which words of `command` only move it to a folder, or name what it leaves out."""
    left_out = {at + ("=" not in word) for at, word in enumerate(command.words) if _LEAVES_OUT.match(word)}
    return left_out | _targets_at(command).keys()


def _names_one(path: str) -> bool:
    return folded(_slashed(path)).rpartition("/")[2] in _PAGE_FILES


def _may_name_one(path: str) -> bool:
    """Whether the last part of `path` is one of the two names, or a glob or a variable that may stand for one."""
    if len(path) > _LONGEST_PATH:
        return False
    last = folded(_slashed(path)).rpartition("/")[2]
    return any(_fits(name, last) for name in _PAGE_FILES)


def _is_the_page_folder(part: str) -> bool:
    """Whether a path's `part` is `.erudition`, or a glob or partly a variable
    that may stand for it: one that is a variable alone may be any folder."""
    return part != LIVE and _fits(_PAGE_FOLDER, part)


def _tells(part: str) -> bool:
    """Whether a path's `part`, which fits one of the names, spells a letter of it."""
    return _UNTOLD.sub("", part.removesuffix(".json")) != ""


def _fits(name: str, pattern: str) -> bool:
    """Whether bash's glob `pattern` matches `name`, whose leading dot has to
    be written. `LIVE` in it matches any text, that dot too."""
    if name == pattern:
        return True
    if _GLOB.search(pattern) is None and LIVE not in pattern:
        return False
    return (name[:1] != "." or pattern[:1] in (".", LIVE)) and fnmatch.fnmatchcase(name, pattern.replace("[^", "[!").replace(LIVE, "*"))


def _glob_fits(wanted: list[str], parts: tuple[str, ...]) -> bool:
    """Whether the parts of a path fit those of a glob. Its last may be a
    variable alone; any other that is one may be any folder."""
    names = [folded(part) for part in parts]
    reached = {0}
    for n, part in enumerate(folded(want) for want in wanted):
        if part == "**":
            reached = {end for at in reached for end in range(at, len(names) + 1) if not any(x[:1] == "." for x in names[at:end])}
        elif part == LIVE and n < len(wanted) - 1:
            return False
        else:
            reached = {at + 1 for at in reached if at < len(names) and _fits(names[at], part)}
    return len(names) in reached


def _spelled(words: Iterable[str]) -> Iterator[str]:
    """The `_spellings` of all `words`, too much once the lists in them give very many."""
    more = 0
    for word in words:
        found = _spellings(word)
        more += len(found) - 1
        if more > _MOST_SPELLED:
            raise TooMuchError("its lists in braces give too many names")
        yield from found


def _spellings(word: str) -> list[str]:
    """`word` with its brace lists written out (`{a,b}/c`), as far as they stay few."""
    found = [word]
    while len(word) <= _LONGEST_PATH and (first := _BRACES.search(found[0])):
        if len(found) * (first.group(1).count(",") + 1) > _MOST_SPELLINGS:
            break
        found = [w[: braces.start()] + choice + w[braces.end() :] for w in found if (braces := _BRACES.search(w))
                 for choice in braces.group(1).split(",")]
    return found


def _page_refusal(command: str, cwd: str | None, account: str, vault: Path | None) -> str | None:
    """Why `command` is refused for another account's page, else None."""
    pipelines = shellread.read(command)
    if _starts_anothers_page(command, pipelines):
        return (f"{account} can't start the page as another account: run `erudition ui --link` with {_ACCOUNT_FOLDER} "
                "as it is. To write text about it, use a file tool")
    if pipelines is None:
        opened = _PageFiles(_Places(_Folders(frozenset(), True), vault), []).in_unread(command)
    else:
        opened = _PageFiles(_Places(_folders(pipelines, cwd), vault), list(_folder_targets(pipelines))).opened_by(pipelines)
    if opened:
        return (f"{account} can't open the vault's {_PAGE_FILES[0]} or {_PAGE_FILES[1]}, nor {_PAGE_FOLDER} as a whole: they hold the "
                "page's logins. `erudition ui --link` opens this account's own page; to write text about them, use a file tool")
    return None


def account_block(command: str, cwd: str | None, account: str, can_write: RepoCheck,
                  vault: Path | None = None) -> str | None:
    """Why `account` may not run `command`, else None. `can_write(repo)` is
    the reason a commit or push in `repo` is refused, else None (outside
    `projects_root`, unclaimed, or a zone the account can write). Without
    `vault`, any mention of an access file is refused. So is a command that
    can't be judged within the hook's time."""
    try:
        return _account_reason(command, cwd, account, can_write, vault)
    except TooMuchError as exc:
        return f"{account}'s command is too much to judge ({exc}): split it into smaller ones"


def _account_reason(command: str, cwd: str | None, account: str, can_write: RepoCheck, vault: Path | None) -> str | None:
    _bound_homes(command)
    as_bash_joins = joined(command)
    found = _vaults_access_file(as_bash_joins, cwd, vault)
    if found:
        return (f"{account} can't touch {found}: the access files are the personal account's. To name one, give its "
                "full path outside the vault; to write text about it, use a file tool")
    page = _page_refusal(as_bash_joins, cwd, account, vault)
    if page:
        return page
    unsplit = joined(command, code=True)
    admin = next((found for found in _ADMIN.finditer(_STRIP.sub(" ", unsplit)) if _ADMIN_PROGRAM.search(found.group(1))), None)
    if admin:
        what = " ".join(admin.group(2).split())
        return f"{account} can't run `erudition {what}`: only the personal account changes access"
    code = _ADMIN_CODE.search(unsplit) if _PYTHON.search(unsplit) else None
    if code:
        return f"{account} can't call erudition's {code.group(1)} from Python: only the personal account changes access"
    judged: dict[Path, str | None] = {}

    def may_write(repo: Path) -> str | None:
        if repo not in judged:
            judged[repo] = can_write(repo)
        return judged[repo]

    for call in walk(command, cwd):
        if call.program == "git":
            reason = _git_block(call.args, call.here, account, may_write, call.redirected)
            if reason:
                return reason
    return None


@dataclass(frozen=True)
class Call:
    """One `git` or `gh` word of a command (`program` "git" or "gh") with the
    words after it, or a whole segment (`program` ""). `here` is the folder
    it runs in as far as the guard can follow, else None; a segment's is None
    once a `cd` word or `env -C` appears in it. `redirected`: a `GIT_*`
    variable moves the git dir or work tree."""

    program: str
    args: list[str]
    here: Path | None
    redirected: bool
    raw: str = ""


def walk(command: str, cwd: str | None) -> Iterator[Call]:
    """Every segment of `command` and every `git` and `gh` word in it, with
    the folder each runs in. The working repo follows a plain `cd` or
    `pushd` that starts a segment and carries only across `&&`. A command
    split over lines is walked as the one it is.

    Read twice, as `dangerous` reads it: the calls with every quote a blank,
    then those that the shell's own words give otherwise. Raises
    TooMuchError for a command with so many that judging them would outlast
    the hook."""
    _bound_homes(command)
    command = joined(command, code=True)
    redirected = bool(_GIT_ENV.search(command))
    start = None if redirected or not cwd else Path(cwd)
    given = set()
    arguments = 0
    readings = [_walk_unquoted(command, start, redirected)]
    if _has_quoting(command):
        readings.append(_walk_as_the_shell(command, start, redirected))
    for call in chain.from_iterable(readings):
        arguments += len(call.args) if call.program else 0
        if arguments > _MOST_ARGUMENTS:
            raise TooMuchError("it names git too often")
        what = (call.program, call.here, *call.args) if call.program else None
        if what is None or what not in given:
            given.add(what)
            yield call


def _walk_unquoted(command: str, here: Path | None, redirected: bool) -> Iterator[Call]:
    changed_folder = False
    parts = _JOINERS.split(command)
    for raw, joiner in zip(parts[::2], [*parts[1::2], ""], strict=True):
        words = _unquoted_words(raw)
        if words and _plain_cd(raw, words):
            here = _moved(here, words[1] if len(words) > 1 else None)
            changed_folder = True
        elif words:
            if _env_moves(raw):
                here = None
            moves = any(word in _CD_WORDS for word in words)
            yield Call("", words, None if moves else here, redirected, raw)
            after_git = False
            for i, word in enumerate(words):
                name = _program(word.strip("`$"))
                if name in ("git", "gh"):
                    yield Call(name, words[i + 1 :], here, redirected, raw)
                    after_git = after_git or name == "git"
                elif word in _CD_WORDS and not after_git:
                    here = None
        if changed_folder and joiner.strip() != "&&":
            here = None


def _env_moves(raw: str) -> bool:
    """Whether `raw` holds an `env -C <folder>`."""
    env = _ENV.search(raw)
    return env is not None and _CHDIR.search(raw, env.end()) is not None


def _unquoted_words(raw: str) -> list[str]:
    return re.sub(r"[\"'()]", " ", raw).split()


def _walk_as_the_shell(text: str, here: Path | None, redirected: bool, depth: int = 0) -> Iterator[Call]:
    """The `git` and `gh` calls of `text` with their arguments as the shell
    reads them. A text inside it starts in the folder its command runs in and
    moves nobody else's."""
    changed_folder = False
    for part in _parts(text):
        if part.words and _plain_cd(part.raw, part.words):
            here = _moved(here, part.words[1] if len(part.words) > 1 else None)
            changed_folder = True
        else:
            if _env_moves(part.raw):
                here = None
            after_git = False
            for i, word in enumerate(part.words):
                name = _program(word)
                if name in ("git", "gh"):
                    yield Call(name, part.words[i + 1 :], here, redirected, part.raw)
                    after_git = after_git or name == "git"
                elif word in _CD_WORDS and not after_git:
                    here = None
            for inner in part.texts if depth < _DEEPEST else ():
                if _SPACE.search(inner):
                    yield from _walk_as_the_shell(inner, here, redirected, depth + 1)
            if not after_git and not _CD_WORDS.isdisjoint(_unquoted_words(part.raw)):
                here = None
        if changed_folder and part.joiner != "&&":
            here = None


@dataclass(frozen=True)
class GitCall:
    """A git invocation read: its global options as (option, value), the
    subcommand and its arguments, and the folder it runs in, or None when
    the guard can't place it."""

    options: list[tuple[str, str]]
    sub: str | None
    rest: list[str]
    repo: Path | None


def read_git(args: list[str], here: Path | None, redirected: bool = False) -> GitCall:
    """`args` after a `git` word. Once the git dir or work tree is redirected
    (`--git-dir`, `--work-tree`, a `GIT_*` variable), no `-C` places the repo
    again: git honours the redirect after `-C`."""
    repo, placed = here, here is not None
    options: list[tuple[str, str]] = []
    i = 0
    while i < len(args) and args[i].startswith("-"):
        option, _, inline = args[i].partition("=")
        takes_value = option in _GLOBAL_OPTIONS_TAKING_A_VALUE and not inline
        value = inline or (args[i + 1] if takes_value and i + 1 < len(args) else "")
        options.append((option, value))
        if option in _UNPLACEABLE:
            redirected = True
        elif option == "-C":
            absolute = _place(None, value)
            moved = absolute if absolute is not None else _place(repo, value)
            if moved is None:
                placed = False
            else:
                repo, placed = moved, placed or absolute is not None
        i += 2 if takes_value else 1
    sub, rest = (args[i], args[i + 1 :]) if i < len(args) else (None, [])
    return GitCall(options, sub, rest, None if redirected or not placed else repo)


def _plain_cd(raw: str, words: list[str]) -> bool:
    """True for a segment that is only `cd [path]` or `pushd [path]` in the
    current shell: no subshell, no options."""
    return (words[0] in ("cd", "pushd") and raw.lstrip()[:1] not in ("(", "{") and len(words) <= 2
            and not (len(words) == 2 and words[1].startswith("-") and words[1] != "-"))


def _git_block(args: list[str], here: Path | None, account: str, can_write: RepoCheck,
               redirected: bool = False) -> str | None:
    """Why this git invocation is refused, else None."""
    call = read_git(args, here, redirected)
    for option, value in call.options:
        if option in _CONFIG_OPTIONS and value.lower().startswith(_REDIRECT_KEYS):
            return f"{account} can't change a repo's remotes (git {option} {value.split('=', 1)[0]})"
    sub, rest = call.sub, call.rest
    if sub == "remote" and rest and rest[0] in _REMOTE_CHANGES:
        return f"{account} can't change a repo's remotes (git remote {rest[0]})"
    if sub == "config" and _config_writes_remote(rest):
        return f"{account} can't change a repo's remotes (git config)"
    if sub not in ("commit", "push"):
        return None
    if call.repo is None:
        return f"{account} can't {sub} here: can't tell which repo"
    return can_write(call.repo)


def _config_writes_remote(rest: list[str]) -> bool:
    """True for a `git config` that may change a `remote.*` key, an editor
    session on the config file included."""
    flags: set[str] = set()
    positional: list[str] = []
    skip = False
    for arg in rest:
        if skip:
            skip = False
        elif arg.startswith("-"):
            flag, eq, _ = arg.partition("=")
            flags.add(flag)
            skip = flag in _CONFIG_VALUE_OPTIONS and not eq
        else:
            positional.append(arg)
    if flags & {"-e", "--edit"} or positional[:1] == ["edit"]:
        return True
    if positional and positional[0] in _CONFIG_WRITE_VERBS:
        key, writes = (positional[1] if len(positional) > 1 else ""), True
    else:
        key = positional[0] if positional else ""
        writes = len(positional) >= 2 or bool(flags & _CONFIG_WRITE_FLAGS)
    return writes and key.lower().startswith(_REDIRECT_KEYS)
