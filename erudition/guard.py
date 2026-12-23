"""`erudition hook git-guard`: a PreToolUse hook (matcher `Bash`) that blocks
destructive git commands before Claude Code runs them.

It reads each git invocation in the command (global options such as
`-C <path>` and `-c key=val` are skipped, so `git -C repo …` is judged like
`git …`) and blocks:

- `push` that can lose remote history: `--force`, `-f`, `--force-with-lease`,
  `--force-if-includes`, `--mirror`, `--prune`, `--delete`/`-d`, a `+refspec`
  or a `:branch` deletion. A plain push only fast-forwards, so it goes through.
- `reset --hard`, `clean -f…`, `branch -D`, `checkout .`, `restore .`.

Quotes are ignored and every `git` word is checked, so `sh -c "git push -f"`
is caught; the cost is that a commit message quoting a blocked command is
blocked too (write such text with a file tool instead). Started as a port of
mattpocock/skills' git-guardrails-claude-code script, which blocks every push.

For a non-personal account, `account_block` also judges where a command
writes (v6/06): a `commit` or `push` in a repo under `projects_root` that is
personal or in a zone the account can't write, or in a repo the guard can't
place (`cd "$X" && git push`); a command that opens or changes the vault's
`machines.toml` or `access.lock` (see `_vaults_access_file`: naming them is
fine); `erudition access approve|migrate|purge`, `erudition zone …`
and `erudition scope add` under any module or script name, and a Python
command that calls the access-changing code (`write_lock`, `access_cli`,
`access_plan`, `accesspage`, `scope_cli`, `cli.main`); and changes to where a repo pushes (`git remote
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

import os
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import accumulate, zip_longest
from pathlib import Path, PureWindowsPath

from erudition import access, shellread
from erudition.manifest import folded
from erudition.shellread import LIVE, Pipeline

BLOCK = 2
ALLOW = 0

_GLOBAL_OPTIONS_TAKING_A_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
_JOINERS = re.compile(r"([;&|\n]+)")
_STRIP = re.compile(r"[\"'`()$]")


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


def dangerous(command: str) -> str | None:
    """The blocked pattern the command matches, e.g. "git push --force", else None."""
    for segment in _JOINERS.split(_STRIP.sub(" ", command))[::2]:
        words = segment.split()
        for i, word in enumerate(words):
            reason = _judge(words[i + 1 :]) if _is_git(word) else None
            if reason:
                return reason
    return None


def _is_git(word: str) -> bool:
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name in ("git", "git.exe")


def _judge(args: list[str]) -> str | None:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in _GLOBAL_OPTIONS_TAKING_A_VALUE else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1 :]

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
            if arg == "--force" or re.fullmatch(r"-[A-Za-z]*f[A-Za-z]*", arg):
                return f"git clean {arg}"
    elif sub == "branch":
        for arg in rest:
            if re.fullmatch(r"-[A-Za-z]*D[A-Za-z]*", arg):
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
_ADMIN = re.compile(
    r"\berudition[\w.-]*\s+(access\s+(?:approve|migrate|purge|suggest|show|export)|zone|scope\s+(?:add|show|export))\b", re.IGNORECASE
)
_PYTHON = re.compile(r"\bpython[\d.]*(?:\.exe)?\b", re.IGNORECASE)
_ADMIN_CODE = re.compile(r"\b(write_lock|access_cli|access_plan|accesspage|scope_cli|cli\.main)\b")
_REMOTE_CHANGES = {"add", "set-url", "rename", "remove", "rm"}
_CONFIG_WRITE_FLAGS = {"--add", "--replace-all", "--unset", "--unset-all", "--rename-section", "--remove-section"}
_CONFIG_WRITE_VERBS = {"set", "unset", "rename-section", "remove-section"}
_UNPLACEABLE = {"--git-dir", "--work-tree"}
_CONFIG_OPTIONS = ("-c", "--config-env")
_CONFIG_VALUE_OPTIONS = {"-f", "--file", "--blob", "--type", "-t", "--default", "--comment", "--value", "--url"}
_REDIRECT_KEYS = ("remote", "url.", "include")
_CD_WORDS = {"cd", "pushd", "popd", "chdir"}
_GIT_ENV = re.compile(r"\bGIT_(?:DIR|WORK_TREE|COMMON_DIR|INDEX_FILE|CONFIG\w*)\b")
_ENV_CHDIR = re.compile(r"\benv\b[^;&|\n]*\s(?:-C|--chdir)\b")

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
    path = Path(target).expanduser()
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


def _program(word: str) -> str:
    return word.replace("\\", "/").rpartition("/")[2].lower().removesuffix(".exe")


def account_block(command: str, cwd: str | None, account: str, can_write: RepoCheck,
                  vault: Path | None = None) -> str | None:
    """Why `account` may not run `command`, else None. `can_write(repo)` is
    the reason a commit or push in `repo` is refused, else None (outside
    `projects_root`, unclaimed, or a zone the account can write). Without
    `vault`, any mention of an access file is refused."""
    found = _vaults_access_file(command, cwd, vault)
    if found:
        return (f"{account} can't touch {found}: the access files are the personal account's. To name one, give its "
                "full path outside the vault; to write text about it, use a file tool")
    admin = _ADMIN.search(_STRIP.sub(" ", command))
    if admin:
        what = " ".join(admin.group(1).split())
        return f"{account} can't run `erudition {what}`: only the personal account changes access"
    code = _ADMIN_CODE.search(command) if _PYTHON.search(command) else None
    if code:
        return f"{account} can't call erudition's {code.group(1)} from Python: only the personal account changes access"
    for call in walk(command, cwd):
        if call.program == "git":
            reason = _git_block(call.args, call.here, account, can_write, call.redirected)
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
            if _ENV_CHDIR.search(raw):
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
