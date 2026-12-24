"""`erudition hook git-guard`: a PreToolUse hook (matcher `Bash`) that judges
each command before Claude Code runs it.

`dangerous` blocks, for every account, the git commands that lose work: a
`push` that can lose remote history (`--force…`, `-f`, `--mirror`, `--prune`,
`--delete`, `-d`, a `+refspec`, a `:branch`), `reset --hard`, `clean -f…`,
`branch -D`, `checkout .` and `restore .`. Every `git` word is judged, so a
commit message quoting such a command is blocked too (write it with a file
tool). It started as a port of mattpocock/skills' git-guardrails-claude-code.

`account_block` refuses a work account, besides:

- a `commit` or `push` in a repo it can't write or the guard can't place. The
  repo follows a plain `cd` or `pushd` across `&&`, and `git -C`; any other
  move, a `GIT_*` variable that moves the git dir and a path with a backslash
  leave it unknown;
- a change to where a repo pushes, and a change of access: `erudition access`,
  `zone` or `scope`, the code behind them, `machines.toml` and `access.lock`;
- the page's login files, `erudition ui` started as another account, and the
  vault read as a whole;
- code for a shell that can't be read and names one of these.

Each check judges the raw text, as 0.20.0 did, and with `composed` the commands
that `shellread` finds in it: asked for second, so it can only add a refusal.
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from itertools import accumulate, takewhile, zip_longest
from pathlib import Path, PureWindowsPath

from erudition import access, shellread
from erudition.manifest import folded
from erudition.shellread import LIVE, Pipeline
from erudition.shellread import program as _program

BLOCK = 2
ALLOW = 0

_GLOBAL_OPTIONS_TAKING_A_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
_JOINERS = re.compile(r"([;&|\n]+)")
_STRIP = re.compile(r"[\"'`()$]")


class Answers(dict):
    """What git and the disk said while one command is judged, and the seconds
    waited for it, at most 0.02 each: a busy machine starts git late."""

    waited = 0.0


_ANSWERS: ContextVar[Answers | None] = ContextVar("answers", default=None)


@contextmanager
def judging() -> Iterator[Answers]:
    """One judgement of a command."""
    token = _ANSWERS.set(answers := Answers())
    try:
        yield answers
    finally:
        _ANSWERS.reset(token)


def asked(question: Callable, *about):
    """`question(*about)`, which may wait: asked once in a judgement."""
    answers = _ANSWERS.get()
    answers = Answers() if answers is None else answers
    if (question, *about) not in answers:
        begun = time.monotonic()
        try:
            answers[question, *about] = question(*about)
        finally:
            answers.waited += min(time.monotonic() - begun, 0.02)
    return answers[question, *about]


def check(hook_input: dict, composed: bool = False) -> tuple[int, str]:
    """(exit code, stderr message) for one PreToolUse call."""
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    reason = dangerous(command, composed) if isinstance(command, str) else None
    if reason:
        return BLOCK, (
            f"BLOCKED: '{command}' matches dangerous pattern '{reason}'. "
            "The user has prevented you from doing this."
        )
    return ALLOW, ""


def dangerous(command: str, composed: bool = False) -> str | None:
    """The blocked pattern the command matches, e.g. "git push --force", else
    None. What is harmless once is harmless with the fewer words after it."""
    segments = ((c.args for c in shellread.commands(command)) if composed else
                (segment.split() for segment in _JOINERS.split(_STRIP.sub(" ", command))[::2]))
    for words in segments:
        after, harmless = [len(words)] * (len(words) + 2), set()
        for i in reversed(range(len(words))):
            after[i] = after[i + 1 + (words[i] in _GLOBAL_OPTIONS_TAKING_A_VALUE)] if words[i][:1] == "-" else i
        for at in (after[i + 1] for i, word in enumerate(words) if _program(word) == "git"):
            if at < len(words) and words[at] not in harmless:
                if reason := _judge(words[at], words[at + 1 :]):
                    return reason
                harmless.add(words[at])
    return None


def _judge(sub: str, rest: list[str]) -> str | None:
    if sub == "push":
        for arg in rest:
            if (
                arg in ("--mirror", "--prune")
                or arg.startswith(("--force", "--delete", "+"))
                or (re.fullmatch(r"-[A-Za-z]+", arg) and set(arg[1:]) & {"f", "d"})
                or (arg.startswith(":") and len(arg) > 1)
            ):
                return f"git push {arg}"
    elif sub == "reset" and "--hard" in rest:
        return "git reset --hard"
    elif sub == "clean":
        for arg in rest:
            if arg == "--force" or ("f" in arg and re.fullmatch(r"-[A-Za-z]+", arg)):
                return f"git clean {arg}"
    elif sub == "branch":
        for arg in rest:
            if "D" in arg and re.fullmatch(r"-[A-Za-z]+", arg):
                return "git branch -D"
            if arg == "--delete" and ("--force" in rest or "-f" in rest):
                return "git branch --delete --force"
    elif sub in ("checkout", "restore") and "." in rest:
        return f"git {sub} ."
    return None


_ACCESS_FILES = ("machines.toml", "access.lock")
_ACCESS_FILE = re.compile(r"machines\.toml|access\.lock", re.IGNORECASE)


def _access_file(text: str) -> re.Match[str] | None:
    """The first access file named in `text`, in any spelling that opens it."""
    return _ACCESS_FILE.search(folded(text))


_QUOTING = re.compile(r"[\"'\\]")
_FRAGMENT = re.compile(r"[\s=@,;<>|&()\"'`]+|(?<![A-Za-z]):|(?<=[A-Za-z]{2}):")
_PLAIN_WORD = re.compile(r"[\w./\\~+@:=,-]*")
_SPACE = re.compile(r"\s")
_GLOB = re.compile(r"[*?\[]")
_INTERPRETER = re.compile(
    r"(?:python|pypy)[\d.]*|(?:ba|z|da|k|fi|c|tc)?sh|node|deno|bun|ruby|perl|php|lua|[gmn]?awk|osascript|pwsh|powershell"
    r"|cmd|ssh|eval|watch|su|script|parallel|expect|tclsh|xonsh|nu", re.IGNORECASE)
_INLINE_CODE = re.compile(r"-[A-Za-z]*[ceE]|-p|-r|--eval|--print|-Command|/c")
_ENV_SPLITS = ("-S", "--split-string")
_FOLDER_OPTIONS = ("-C", "--chdir", "--directory", "--git-dir", "--work-tree")
_MOST_FOLDERS = 64
_ADMIN = re.compile(r"(?<![\w.-])([\w.-]++)(?=\s++(access\s+(?:approve|migrate|purge|suggest|show|export)|zone"
                    r"|scope\s+(?:add|show|export))\b)", re.IGNORECASE)
_PYTHON = re.compile(r"\bpython[\d.]*(?:\.exe)?\b", re.IGNORECASE)
_ADMIN_CODE = re.compile(r"\b(write_lock|access_cli|scope_cli|cli\.main)\b")
_REMOTE_CHANGES = {"add", "set-url", "rename", "remove", "rm"}
_CONFIG_WRITE_FLAGS = {"--add", "--replace-all", "--unset", "--unset-all", "--rename-section", "--remove-section"}
_CONFIG_WRITE_VERBS = {"set", "unset", "rename-section", "remove-section"}
_UNPLACEABLE = {"--git-dir", "--work-tree"}
_CONFIG_OPTIONS = ("-c", "--config-env")
_CONFIG_VALUE_OPTIONS = {"-f", "--file", "--blob", "--type", "-t", "--default", "--comment", "--value", "--url"}
_REDIRECT_KEYS = ("remote", "url.", "include")
_ONLY_PERSONAL = "{} can't run `erudition {}`: only the personal account changes access"
_ERUDITION = re.compile(r"(?:(?:.*[/\\]|-\w*m)?erudition(?:-mcp)?(?:\.exe|\.cli|\.__main__|[@=<>~\[].*)?"
                        r"|(?:.*[/\\])?erudition[/\\](?:__main__|cli)\.py)", re.IGNORECASE | re.DOTALL)
_GUARDED = (("git", r"\b(?:commit|push|reset|clean|branch|checkout|restore|remote|config)\b"),
            ("erudition", r"\b(?:access|zone|scope|ui)\b"), ("gh", ""))
_ACCOUNT_FOLDER = "CLAUDE_CONFIG_DIR"
_LEAVES_IT = re.compile(
    rf"-|-[0v]*i.*|--ignore-environment|(?:-\w*u|--unset=)?(?:{_ACCOUNT_FOLDER}|{LIVE}(?:=.*)?)", re.DOTALL)
_SETS_VARIABLES = {"unset", "export", "declare", "typeset", "readonly", "local"}
_TO_A_FOLDER = re.compile(r"-[A-Za-z0]*C.*|--chdir.*", re.DOTALL)
_IS_PERSONAL = ("can't touch {}: the access files are the personal account's. To name one, give its full path outside "
                "the vault; to write text about it, use a file tool")
_HOLD_LOGINS = ("can't open the vault's .erudition as a whole, nor its ui.json and ui-logins.json: they hold the page's "
                "logins. `erudition ui --link` opens this account's page; to write text about them, use a file tool")
_AS_A_WHOLE = ("can't read the vault as a whole from the shell: name one file or folder in it, or use the vault's "
               "own tools (search_notes, read_note)")
_PAGE_FILES = ("ui.json", "ui-logins.json")
_OF_THE_VAULT: dict[tuple[str, ...], str] = {
    (".erudition",): _HOLD_LOGINS, **{(".erudition", file): _HOLD_LOGINS for file in _PAGE_FILES},
    **{("system", file): _IS_PERSONAL.format(file) for file in _ACCESS_FILES}}
_OF_THE_PAGE = re.compile(r"\.erudition|\bui(?:-logins)?\.json", re.IGNORECASE)
_UNSURE = re.compile(rf"[*?\[{LIVE}]")
_STARTS_A_PATH = re.compile(r"[/~]|\*+(?:/|$)|\.\.?/|[A-Za-z]:")
_LONGEST_PATH = 4096
_BRACES = re.compile(r"\{(?=[^{}]*+\})[^{}]*?(?:,|\.\.)[^{}]*\}")
_GLUED = re.compile(rf"^-[A-Za-z]+([/~.{LIVE}].*)", re.DOTALL)
_SEARCHES = {"grep", "egrep", "fgrep", "rgrep", "rg", "ag", "ack", "fd"}
_GIVES_A_PATTERN = re.compile(r"-[A-Za-z]*[ef].*|--(?:reg|fi).*", re.DOTALL)
_TAKES_A_VALUE = re.compile(
    r"\w+ -\w*[ABCDGMTdefgjmt]|(?:rg|fd) -\w*[ErxX]|\w+ --(?:(?:after-|before-)?context|binary-files|colou?rs?|encoding"
    r"|directories|engine|(?:ex|in)clude(?:-dir|-from)?|exec(?:-batch)?|extension|file|i?glob|ignore-file|max-[\w-]+"
    r"|pre|regexp|replace|sortr?|threads|type(?:-\w+)?)")
_READS_ALL = re.compile(r"(?:find|tree|rgrep) .*|\w*grep (?:-(?=\w*[rR])\w*|.*recurse)|ls -(?=\w*R)\w*"
                        r"|\w+ --.*recursive", re.DOTALL)
_FIND_BY_NAME = re.compile(r"-i?(?:name|path|wholename)")
_NOT = ("!", "-not")
_CD_WORDS = {"cd", "pushd", "popd", "chdir"}
_GIT_ENV = re.compile(r"\bGIT_(?:DIR|WORK_TREE|COMMON_DIR|INDEX_FILE|CONFIG\w*)\b")
_ENV_CHDIR = re.compile(r"(?>.*?\benv\b).*\s(?:-C|--chdir)\b")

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
    if _dynamic(target) or "\\" in target:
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
    path = asked(Path.expanduser, Path(target))
    if path.is_absolute():
        return Path(os.path.normpath(path))
    return None if base is None else Path(os.path.normpath(base / path))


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
        places = [_place_quietly(folder, _slashed(target)) for folder in self.known or (None,)]
        return _Folders(self.known | {p for p in places if p is not None}, self.unknown or None in places)

    def place(self, path: str) -> list[Path] | None:
        """Everywhere a relative or full `path` may point, else None when one
        of the places can't be told."""
        path = _slashed(path)
        full = None if LIVE in path else _place_quietly(None, path)
        if full is not None:
            return [full]
        places = [None if LIVE in path else _place_quietly(folder, path) for folder in self.known]
        return None if self.unknown or not places or None in places else [p for p in places if p is not None]


def _slashed(path: str) -> str:
    return path.replace("\\", "/") if sys.platform == "win32" else path


def _place_quietly(base: Path | None, path: str) -> Path | None:
    try:
        return _place(base, path)
    except RuntimeError:
        return None


def _folders(pipelines: list[Pipeline], cwd: str | None) -> _Folders:
    folders = _Folders(frozenset([Path(cwd)]) if cwd else frozenset(), not cwd)
    for command in (c for p in pipelines for c in p.commands):
        for word, following in zip_longest(command.words, command.words[1:]):
            if word in ("cd", "pushd", "chdir"):
                targets = [w for w in command.words[command.words.index(word) + 1 :] if w == "-" or w[:1] != "-"]
                folders = folders.after(targets[0] if targets else "~")
            elif word in _FOLDER_OPTIONS:
                folders = folders.after(following or "")
            elif word.startswith(_FOLDER_OPTIONS):
                folders = folders.after(word.partition("=")[2] if "=" in word else word[2:])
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
    found = _access_file(_QUOTING.sub("", command))
    if found is None:
        return None
    pipelines = shellread.read(command) if vault is not None else None
    if vault is None or pipelines is None or _in_code(pipelines):
        return found.group(0)
    folders = _folders(pipelines, cwd)
    words = [w for p in pipelines for c in p.commands for w in c.words]
    named = [w for w in words if _access_file(w)]
    if any(_opens_the_vaults(w, folders, vault) for w in named):
        return found.group(0)
    if named and any(_covers_the_vault(part, folders, vault) for w in words
                     for part in ([w] if _SPACE.search(w) else _FRAGMENT.split(w))):
        return found.group(0)
    return found.group(0) if _beside_an_unknown_path(pipelines, folders, vault) else None


def _beside_an_unknown_path(pipelines: list[Pipeline], folders: _Folders, vault: Path) -> bool:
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
            if live and (named or ("/" in word and (not before or _covers_the_vault(before, folders, vault)))):
                return True
    return False


def _is_access_file(path: str) -> bool:
    return folded(path).endswith(_ACCESS_FILES)


def _opens_the_vaults(word: str, folders: _Folders, vault: Path) -> bool:
    parts = [p for p in (word, *_FRAGMENT.split(word)) if _is_access_file(p)]
    for part in parts:
        glob = _GLOB.search(part)
        if glob:
            above = part[: glob.start()].rpartition("/")
            if _covers_the_vault(above[0] + above[1] or ".", folders, vault):
                return True
        places = folders.place(part) or [p for f in folders.known if (p := _place_quietly(f, _slashed(part)))]
        if any(access.inside(p, vault) or access.inside(p.parent, vault) for p in places):
            return True
    if not _is_access_file(word):
        return False
    last = word.split()[-1]
    return "{" in last or folders.place(_FRAGMENT.split(word)[-1]) is None or (LIVE in word and "/" in last)


def _covers_the_vault(part: str, folders: _Folders, vault: Path) -> bool:
    """True for a path to the vault, into it, or to a folder above it."""
    return part != "" and any(access.inside(p, vault) or access.inside(vault, p) for p in folders.place(part) or [])


def _in_code(pipelines: list[Pipeline]) -> bool:
    """True when code given to an interpreter names an access file: in a
    heredoc, here-string or pipe into it, or beside its inline-code option."""
    for pipeline in pipelines:
        for i, command in enumerate(pipeline.commands):
            at = next((n for n, word in enumerate(command.words)
                       if _INTERPRETER.fullmatch(_program(word)) or word.startswith(_ENV_SPLITS)), None)
            if at is None:
                continue
            given = [c for feeding in pipeline.commands[: i + 1] for c in (feeding, *(
                inner for p in feeding.inner for q in p.walk() for inner in q.commands))]
            if any(_access_file(text) for c in given for text in c.texts):
                return True
            inline = _program(command.words[at]) == "eval" or any(
                _INLINE_CODE.fullmatch(word) for word in command.words[at + 1 :])
            everyone = [c for p in pipelines for c in p.commands] if i else given
            named = [w for c in everyone for w in c.words if _access_file(w)]
            if any(inline or not _PLAIN_WORD.fullmatch(w) for w in named):
                return True
    return False


def _access_change(text: str) -> str | None:
    """The change of access that `text` asks erudition for, else None."""
    found = next((m for m in _ADMIN.finditer(text) if re.search(r"\berudition", m.group(1), re.IGNORECASE)), None)
    return " ".join(found.group(2).split()) if found else None


def account_block(command: str, cwd: str | None, account: str, can_write: RepoCheck,
                  vault: Path | None = None, composed: bool = False) -> str | None:
    """Why `account` may not run `command`, else None. `can_write(repo)` is
    the reason a commit or push in `repo` is refused, else None (outside
    `projects_root`, unclaimed, or a zone the account can write). Without
    `vault`, any mention of an access file is refused."""
    text = re.sub(r"\\\r?\n", "", command) if composed else command
    given = [script.code for whole in shellread.scripts(command) for script in whole.within()] if composed else []
    if found := next(filter(None, (_vaults_access_file(code, cwd, vault) for code in (text, *given))), None):
        return f"{account} {_IS_PERSONAL.format(found)}"
    if what := _access_change(_STRIP.sub(" ", text)):
        return _ONLY_PERSONAL.format(account, what)
    if _PYTHON.search(text) and (code := _ADMIN_CODE.search(text)):
        return f"{account} can't call erudition's {code.group(1)} from Python: only the personal account changes access"
    for call in (composed_calls if composed else walk)(command, cwd):
        if call.program == "git" and (
                reason := _git_block(call.args, call.here, account, can_write, call.redirected)):
            return reason
    return _composed_block(command, cwd, account, vault) if composed else None


def _composed_block(command: str, cwd: str | None, account: str, vault: Path | None) -> str | None:
    """What only the reader's words show, last code for a shell that can't be read."""
    for whole in shellread.scripts(command):
        calls = list(_calls(whole.pipelines, None, (cwd or LIVE,)))
        left = any(_leaves_the_account(call.args) for call in calls if "env" not in call.args and
                   _SETS_VARIABLES.issuperset(call.args[shellread.program_at(call.args) :][:1]))
        for call in calls:
            for i in (i for i, word in enumerate(call.args) if _ERUDITION.fullmatch(word)):
                if what := _access_change(" ".join(["erudition", *call.args[i + 1 : i + 3]])):
                    return _ONLY_PERSONAL.format(account, what)
                if call.args[i + 1 : i + 2] == ["ui"] and (left or call.left or _leaves_the_account(call.args[:i])):
                    return (f"{account} can't start the page as another account: run `erudition ui --link` with "
                            f"{_ACCOUNT_FOLDER} as it is; to write text about it, use a file tool")
            if refused := _reaches(call, vault):
                return f"{account} {refused}"
        for code in dict.fromkeys(script.unread for script in whole.within()):
            if what := _guarded_name(code):
                return (f"{account} can't run this: git-guard can't read all of the code it gives a shell, which names "
                        f"{what}: write it without nesting, or as separate commands")
    return None


def _guarded_name(code: str) -> str | None:
    """What a rule is about that `code` names, its quoting taken out, else None."""
    code = re.sub(r"\\\r?\n", "", code)
    text = re.sub(r"\$(?=\\*[\"'])|[\"'\\]", "", code + " " + re.sub(r"\\[nrt]", " ", code))
    for name, what in _GUARDED:
        named = re.search(rf"\b{name}\b", text, re.IGNORECASE)
        if named and (found := re.search(what, text[named.end() :])):
            return f"{name} {found.group()}".strip()
    file = re.search(r"\bui(?:-logins)?\.json", text, re.IGNORECASE) or _access_file(text)
    return file.group() if file else None


def _leaves_the_account(words: list[str]) -> bool:
    """Whether `words`, those before a program or of a command that sets
    variables, give what comes after them another CLAUDE_CONFIG_DIR."""
    own, clears = access.env_config_dir(), False
    for word in words:
        name, equals, value = word.partition("=")
        if equals and name.rstrip("+") == _ACCOUNT_FOLDER and not (
                own and value and LIVE not in value and name == _ACCOUNT_FOLDER and "-n" not in words
                and access.same_folder(Path(os.path.expanduser(value)), own)):
            return True
        if _program(word) in ("sudo", "doas", "su") or (clears and _LEAVES_IT.fullmatch(word)):
            return True
        clears = clears or word in _SETS_VARIABLES or _program(word) == "env"
    return False


def _from(start: str, path: str) -> str:
    """Where `path` leads from the folder `start`, LIVE when the guard can't
    place it. One that starts with a variable may be a full path already."""
    if path[:1] == LIVE and not path.partition("/")[0].strip(LIVE):
        return path
    place = _place_quietly(Path(start), _slashed(path))
    return place.as_posix() if place else LIVE


def _reaches(call: Call, vault: Path | None) -> str | None:
    """Why `call` is refused for what it reaches of the vault, else None."""
    at = shellread.program_at(call.args)
    name, rest = _program("".join(call.args[at : at + 1])), call.args[at + 1 :]
    folders = [_folders([Pipeline([call.command])], stand) for stand in call.stands]
    starts = [place.as_posix() for each in folders for place in each.known]
    return (_in_its_words(call, at, name, starts, vault) or _in_its_code(call, at, starts, vault)
            or (vault and (_below(name, rest, call.piped, starts, vault) or _by_name(name, rest, folders, vault))) or None)


def _in_its_words(call: Call, at: int, name: str, starts: list[str], vault: Path | None) -> str | None:
    """What a word names, those left out that open nothing: the folder of a
    `cd` or `git -C`, a pattern, and those of erudition's own commands."""
    args = call.args
    silent = {i for i, option in enumerate(args, 1) if i > at + 1 and (
        name == "git" and option == "-C" or name == "find" and _FIND_BY_NAME.fullmatch(option))}
    if _pattern_first(name, args[at + 1 :]):
        silent.add(next((i for i, word in enumerate(args[at + 1 :], at + 1) if word[:1] != "-"), at))
    words = [call.command.words[i] for i in sorted(call.command.redirects)]
    if name not in _CD_WORDS and not any(map(_ERUDITION.fullmatch, args[: at + 1])):
        words += [word for i, word in enumerate(args) if i not in silent]
    return next((what for word in words for path in _paths_in(word) if (what := _reached(path, starts, vault))
                 and not (what == _AS_A_WHOLE and re.match(r"\w+=", word))), None)


def _in_its_code(call: Call, at: int, starts: list[str], vault: Path | None) -> str | None:
    """What the code given to an interpreter that is no shell names."""
    programs = map(_program, call.args[: at + 1])
    if not any(_INTERPRETER.fullmatch(name) and not shellread.TAKES_CODE.fullmatch(name) for name in programs):
        return None
    return next((what for part in _FRAGMENT.split(call.raw) if _OF_THE_PAGE.search(part)
                 and (what := _reached(part, [start for start in starts if LIVE not in start], vault))), None)


def _below(name: str, rest: list[str], piped: bool, starts: list[str], vault: Path) -> str | None:
    """What a program that reads all below its folder names, unless a word says where else it looks."""
    if not (name in ("rg", "ag", "ack", "fd") and not piped
            or any(_READS_ALL.fullmatch(f"{name} {word}") for word in rest or [""])):
        return None
    if any(asked(os.path.lexists, _from(start, word)) for word in _looks_in(name, rest) for start in starts):
        return None
    return next((what for start in starts if (what := _names(start, vault))), None)


def _by_name(name: str, rest: list[str], folders: list[_Folders], vault: Path) -> str | None:
    """Whether `find` looks in or above the vault for a page file by name,
    or for the folder that holds them, also from a folder nobody knows."""
    if name != "find":
        return None
    starts = _looks_in(name, rest) or ["."]
    patterns = {at: folded(word) for at, word in enumerate(rest) if at and _FIND_BY_NAME.fullmatch(rest[at - 1])}
    files = [word for word in (each.rpartition("/")[2] for each in patterns.values()) if word.strip("*")]
    whole = [word for at, word in patterns.items() if _means_the_folder(rest[at - 1], word, starts, vault) and not _passes_over(rest, at)]
    is_near = any(_covers_the_vault(start, each, vault) for start in starts for each in folders)
    is_known = all(LIVE not in f"{place}" for start in starts for each in folders for place in each.place(start) or [Path(LIVE)])
    return _HOLD_LOGINS if is_near and (whole or any(_fits(word, file) for word in files for file in _PAGE_FILES)) or (
        not is_known and any(".erudition" in word for word in whole)) else None


def _means_the_folder(option: str, pattern: str, starts: list[str], vault: Path) -> bool:
    """Whether a pattern of `find` fits the page files' folder or a file in
    it, and not any name there may be beside the vault."""
    pattern = pattern.replace(LIVE, "*").replace("[^", "[!")
    if option in ("-name", "-iname"):
        return fnmatchcase(".erudition", pattern) and not any(fnmatchcase(other, pattern) for other in ("x", ".x"))
    start = next((start for start in (folded(each).replace(LIVE, "*") for each in starts) if pattern.startswith(start)), "")
    root, pattern = folded(asked(os.path.realpath, vault)), "*" + pattern[len(start) :]
    beside, folder = root.rpartition("/")[0], f"{root}/.erudition"
    return any(fnmatchcase(path, pattern) for path in (folder, *(f"{folder}/{file}" for file in _PAGE_FILES))) and not any(
        fnmatchcase(f"{beside}/{other}", pattern) for other in ("x", ".x", "x/x", "x/.x", ".x/x", ".x/.x"))


def _passes_over(words: list[str], at: int) -> bool:
    """Whether the pattern at `at` only says what `find` leaves out:
    `-not -path x` with no `-o` after it, or `-path x -prune -o …`."""
    if at > 1 and words[at - 2] in _NOT:
        return not {"-o", "-or", ","} & {*words[at:]}
    if any(before in _NOT and word == "(" for before, word in zip(words, words[1:at], strict=False)):
        return False
    at += 1
    while words[at : at + 1] and (words[at] in ("-o", "-or", ")", "-type") or _FIND_BY_NAME.fullmatch(words[at])):
        at += 1 if words[at] in ("-o", "-or", ")") else 2
    return words[at : at + 2] in (["-prune", "-o"], ["-prune", "-or"])


def _pattern_first(name: str, rest: list[str]) -> bool:
    """Whether the first word after a search's options is its pattern."""
    return name in _SEARCHES and (name == "fd" or not any(map(_GIVES_A_PATTERN.fullmatch, rest)))


def _looks_in(name: str, rest: list[str]) -> list[str]:
    """The words that may say where a program looks: no option, no value of
    one and no pattern. An option taken for one with a value adds a refusal."""
    if name == "find":
        return list(takewhile(lambda word: word[:1] not in ("-", "(", "!"), rest))
    words = [word for before, word in zip(["", *rest], rest, strict=False) if word[:1] != "-" and not (
        name in _SEARCHES and _TAKES_A_VALUE.fullmatch(f"{name} {before}"))]
    return words[1:] if _pattern_first(name, rest) else words


def _reached(path: str, starts: list[str], vault: Path | None) -> str | None:
    """What `path` names from one of `starts`. A relative glob names the vault
    only as `*` or `*/…`: `.[]` or `v1.*` is a word more often than a path."""
    for start in starts if 0 < len(path) < _LONGEST_PATH else []:
        found = _names(_from(start, path), vault) if len(start) < _LONGEST_PATH else None
        if found and (found != _AS_A_WHOLE or not _UNSURE.search(path) or _STARTS_A_PATH.match(path)):
            return found
    return None


def _names(path: str, vault: Path | None) -> str | None:
    """What `path` names, its globs and LIVE standing for anything: the page's
    files or their folder, an access file, the vault or a glob right below it."""
    unsure = _UNSURE.search(path)
    cut = path.rfind("/", 0, unsure.start()) + 1 if unsure else len(path)
    parts, root = _parts(path[cut:]), _parts(asked(os.path.realpath, vault)) if vault else []
    anywhere = next((i for i, part in enumerate(parts) if LIVE in part or part == "**"), len(parts))
    for i in range(anywhere + 1, len(parts)):
        if parts[i][:2] in (".e", "sy") and (found := _the_vaults(parts[i:])):
            return found
    parts = [*_parts(asked(os.path.realpath, path[:cut])), *parts] if cut else parts
    if not root or len(parts) < len(root) or not all(map(_fits, parts, root)):
        return None
    spelled, below = all(part.strip(f"*?{LIVE}") for part in parts[: len(root)]), parts[len(root) :]
    if below and (spelled or not _UNSURE.match(below[0])) and (found := _the_vaults(below)):
        return found
    return _AS_A_WHOLE if spelled and (not below or _UNSURE.search(below[0])) else None


def _parts(path: str) -> list[str]:
    return [part for part in folded(_slashed(path)).split("/") if part not in ("", ".")]


def _the_vaults(below: list[str]) -> str | None:
    """Why a path to `below`, the parts of a path in the vault, is refused."""
    return next((why for parts, why in _OF_THE_VAULT.items()
                 if len(parts) == len(below) and all(map(_fits, below, parts))), None)


def _fits(pattern: str, name: str) -> bool:
    """Whether a part of a path that may hold globs and LIVE can be `name`."""
    if not _UNSURE.search(pattern):
        return pattern == name
    hidden = name[0] == "." and pattern[0] in "*?["
    return not hidden and fnmatchcase(name, pattern.replace(LIVE, "*").replace("[^", "[!"))


def _paths_in(word: str) -> list[str]:
    """Each path that `word` may hold, a brace list in it unknown: all of it,
    what is glued to an option and, in a word without blanks, its parts."""
    parts = [] if _SPACE.search(word) else [re.sub(r"[{}]", "", part) for part in _FRAGMENT.split(word)]
    glued = [word[2:], *_GLUED.findall(word)] if word[:1] == "-" else []
    return list(dict.fromkeys([_BRACES.sub(LIVE, word[:_LONGEST_PATH]), *glued, *parts]))


@dataclass(frozen=True)
class Call:
    """One `git` or `gh` word of a command (`program` "git" or "gh") with the
    words after it, or a whole segment (`program` ""). `here` is the folder
    it runs in as far as the guard can follow, else None; a segment's is None
    once a `cd` word or `env -C` appears in it. `redirected`: a `GIT_*`
    variable moves the git dir or work tree. The reader's segments also say
    which folders they may stand in and whether their shell left the account."""

    program: str
    args: list[str]
    here: Path | None
    redirected: bool
    raw: str = ""
    command: shellread.Command = field(default_factory=shellread.Command)
    stands: tuple[str, ...] = ()
    piped: bool = False
    left: bool = False


def walk(command: str, cwd: str | None) -> Iterator[Call]:
    """Every segment of `command` and every `git` and `gh` word in it, with
    the folder each runs in. The working repo follows a plain `cd` or
    `pushd` that starts a segment and carries only across `&&`."""
    redirected = bool(_GIT_ENV.search(command))
    here: Path | None = None if redirected else (Path(cwd) if cwd else None)
    changed_folder = False
    parts = _JOINERS.split(command)
    for raw, joiner in zip(parts[::2], [*parts[1::2], ""], strict=True):
        words = re.sub(r"[\"'()]", " ", raw).split()
        if words and _plain_cd(raw, words):
            here = _moved(here, words[1] if len(words) > 1 else None)
            changed_folder = True
        elif words:
            if _ENV_CHDIR.match(raw):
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


def composed_calls(command: str, cwd: str | None) -> Iterator[Call]:
    """`walk` over the reader's commands, `$` for what only the shell knows."""
    redirected = any(_GIT_ENV.search(word) for c in shellread.commands(command) for word in c.words)
    for whole in shellread.scripts(command):
        for call in _calls(whole.pipelines, Path(cwd) if cwd and not redirected else None):
            args, raw = [word.replace(LIVE, "$") for word in call.args], call.raw.replace(LIVE, "$")
            yield Call("", args, call.here, redirected, raw)
            for i, word in enumerate(args):
                if (name := _program(word)) in ("git", "gh"):
                    yield Call(name, args[i + 1 :], call.here, redirected, raw)


def _calls(pipelines: Iterable[Pipeline], here: Path | None, stands: tuple[str, ...] = (LIVE,),
           left: bool = False) -> Iterator[Call]:
    """Every command of a reading, each before those it runs in `$(…)` or
    hands to a shell. As in `walk`, a plain `cd` carries `here` only across
    `&&`. For `stands` a `cd` counts as done, unless it may not have run (after
    `||`, in a pipe) or its folder isn't there."""
    moved = False
    for pipeline in pipelines:
        here = here if not moved or pipeline.joiner == "&&" else None
        raw = pipeline.said()
        for at, command in enumerate(pipeline.commands):
            args, before = command.args, (here, stands)
            env = next((i for i, word in enumerate(args) if _program(word) == "env"), len(args))
            own = None if any(map(_TO_A_FOLDER.fullmatch, args[env + 1 :])) else here
            cd = next((i for i, word in enumerate(args) if word in _CD_WORDS or _program(word) == "git"), None)
            if cd is not None and args[cd] in _CD_WORDS:
                target = next((word for word in args[cd + 1 :] if word == "-" or word[:1] != "-"), "~")
                done = not (cd or command.grouped or pipeline.commands[1:] or pipeline.joiner in ("||", ")"))
                plain = done and args[0] in ("cd", "pushd") and args[1:] in ([], [target]) and not (
                    _GLOB.search(target) or target[:1] == "{")
                here = _place_quietly(here, target.replace(LIVE, "$")) if plain and here and target != "-" else None
                moved, there = True, LIVE if target == "-" or args[cd] == "popd" else target
                places = {stand: _from(stand, there) for stand in stands}
                stay = (at for at, to in places.items() if not (done and (LIVE in to or asked(os.path.isdir, to))))
                stands = tuple(dict.fromkeys((*stay, *places.values())))
            yield Call("", args, own, False, raw, command, before[1], at > 0, left)
            yield from _calls(command.inner, *before, left)
            for script in command.scripts:
                yield from _calls(script.pipelines, own, before[1], left or _leaves_the_account(args))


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
    return asked(can_write, call.repo)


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
