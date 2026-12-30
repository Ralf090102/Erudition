"""`erudition hook git-guard`: a PreToolUse hook (matchers `Bash` and
`PowerShell`) that judges each command before Claude Code runs it.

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
- the page's login files and those of its door, `erudition ui` started as
  another account, and the vault read as a whole, also by a `find` that hands
  what is in it to a reader and by git that prints what its repo keeps;
- `tailscale`, but to read: it could lead another machine's way to the page
  through a program of the account's own;
- code for a shell that can't be read and names one of these.

Each check judges the raw text, as 0.20.0 did, and with `composed` the commands
that `shellread` finds in it: asked for second, so it can only add a refusal.
Whether Python is started on the code behind a change of access only these tell,
since a text may name both. A PowerShell command is judged by the commands that
`psread` finds (`to_judge`).
"""

from __future__ import annotations

import math
import os
import posixpath
import re
import shlex
import sys
import time
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from fnmatch import fnmatchcase
from itertools import accumulate, chain, dropwhile, pairwise, takewhile, zip_longest
from pathlib import Path, PureWindowsPath
from types import ModuleType

from erudition import access, shellread
from erudition.manifest import folded
from erudition.records import field, record
from erudition.shellread import LIVE, Pipeline, lazily
from erudition.shellread import program as _program

TYPE_CHECKING = False
if TYPE_CHECKING:
    import ast

BLOCK = 2
ALLOW = 0

_GLOBAL_OPTIONS_TAKING_A_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
_JOINERS = lazily(r"([;&|\n]+)")
_STRIP = lazily(r"[\"'`()$]")


class Answers(dict):
    """What git and the disk said while one command is judged, and the seconds waited for it, at most 0.02 each: a busy
    machine starts git late. Once the judgement is `over`, a question ends the thread that still works on it."""

    waited = 0.0
    since = math.inf
    """When the question that has no answer yet was asked, without the time of those that it asked itself."""
    over = False


_ANSWERS: ContextVar[Answers | None] = ContextVar("answers", default=None)
JUDGED_VAULT: ContextVar[Path | None] = ContextVar("vault", default=None)
DRIVE_SHARES: ContextVar[bool] = ContextVar("drive shares", default=False)
"""Whether `C$` names a share. For a work account it may be a variable, so that its repo there can't be told."""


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
    if answers.over:
        raise SystemExit
    if (question, *about) not in answers:
        before, begun = answers.since, time.monotonic()
        answers.since = begun
        try:
            answers[question, *about] = question(*about)
        finally:
            answers.since = before + time.monotonic() - begun
            answers.waited += min(time.monotonic() - begun, 0.02)
    return answers[question, *about]


def _on_disk(question: Callable, path: str):
    """What the disk says of `path`; of one on a share that doesn't answer, that it is no link and nothing is there."""
    from erudition import hook_guard

    if path[:2] != "//" or hook_guard.its_share_answers(path):
        return asked(question, path)
    return path if question is os.path.realpath else False


def reader_of(hook_input: dict) -> ModuleType:
    """What reads the call's command: `shellread`, or `psread` for Claude Code's `PowerShell` tool."""
    if hook_input.get("tool_name") != "PowerShell":
        return shellread
    from erudition import psread

    return psread


def to_judge(command: str, composed: bool, reader: ModuleType) -> list[tuple[str, bool]]:
    """The texts to judge, and for each whether as the reader composes it. The checks of the raw text get a Bash command
    whole, and of a PowerShell one the code it gives to a program whose language nobody reads."""
    if reader is shellread or not composed:
        return [(command, composed)] if reader is shellread else []
    pipelines = [p for whole in reader.scripts(command) for script in whole.within() for p in script.pipelines]
    given = "\n".join(p.said() for p in pipelines for c in p.commands if not c.scripts and (_starts_python(c.args) or any(
        _INTERPRETER.fullmatch(name) and name not in ("powershell", "pwsh") for name in map(_program, c.args[: shellread.program_at(c.args) + 1]))))
    if LIVE in given:
        given += "\n".join(["", *(p.said() for p in pipelines if p.commands[0].is_value)])
    return [*([(given.replace(LIVE, "$"), False)] if given else []), (command, True)]


def check(hook_input: dict, composed: bool = False) -> tuple[int, str]:
    """(exit code, stderr message) for one PreToolUse call."""
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    reader = reader_of(hook_input)
    texts = to_judge(command, composed, reader) if isinstance(command, str) else []
    reason = next((found for text, as_read in texts if (found := dangerous(text, as_read, reader))), None)
    if reason:
        return BLOCK, (
            f"BLOCKED: '{command}' matches dangerous pattern '{reason}'. "
            "The user has prevented you from doing this."
        )
    return ALLOW, ""


def dangerous(command: str, composed: bool = False, reader: ModuleType = shellread) -> str | None:
    """The blocked pattern the command matches, e.g. "git push --force", else
    None. What is harmless once is harmless with the fewer words after it."""
    segments = ((c.args for c in reader.commands(command)) if composed else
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
_ACCESS_FILE = lazily(r"machines\.toml|access\.lock", re.IGNORECASE)


def _access_file(text: str) -> re.Match[str] | None:
    """The first access file named in `text`, in any spelling that opens it."""
    return _ACCESS_FILE.search(folded(text))


_QUOTING = lazily(r"[\"'\\]")
_FRAGMENT = lazily(r"[\s=@,;<>|&()\"'`]+|(?<![A-Za-z]):|(?<=[A-Za-z]{2}):")
_PLAIN_WORD = lazily(r"[\w./\\~+@:=,-]*")
_SPACE = lazily(r"\s")
_GLOB = lazily(r"[*?\[]")
_INTERPRETER = lazily(
    r"(?:python|pypy)[\d.]*|(?:ba|z|da|k|fi|c|tc)?sh|node|deno|bun|ruby|perl|php|lua|[gmn]?awk|osascript|pwsh|powershell"
    r"|cmd|ssh|eval|watch|su|script|parallel|expect|tclsh|xonsh|nu", re.IGNORECASE)
_PYTHON = lazily(r"\bpython[\d.]*(?:\.exe)?\b", re.IGNORECASE)
_ADMIN_CODE = lazily(r"\b(write_lock|access_cli|access_plan|accesspage|scope_cli|cli\.main)\b")
_NAMES_PYTHON = lazily(rf"(?<=\s-\w){_PYTHON.pattern[2:]}|{_PYTHON.pattern}", re.IGNORECASE)
_IS_PYTHON = r"\bpython[\d.]*+(?:\.exe)?\b(?![/\\])"
_NAMES_EITHER = lazily(rf"{_ADMIN_CODE.pattern}|{_IS_PYTHON}", re.IGNORECASE)
_OF_THE_SHELL = r"[{}!]|do|done|elif|else|esac|fi|if|then|time|until|while"
_IN_SED = (rf"\0(?:[\s;{{}}!,$+~\d{LIVE}]|/(?:[^/\\\0]|\\[^\0])*/[IM]*|[pdqQ=DGHNPhnxg]|[sy](?P<by>[^\s\\\0])"
           r"(?:(?!(?P=by)|\[\^?\]?[^\]\0]*(?P=by))[^\\\0]|\\[^\0])*(?P=by)(?:(?!(?P=by))[^\\\0]|\\[^\0])*(?P=by)[gpiIM\d]*)*")
_TAKES_TEXT = {
    **dict.fromkeys("-V --version add-content basename black case cat cd chmod cmp column cp cut date diff dirname du echo false file for head jq ls mkdir mv nl out-file"
                    " pbcopy pwd readlink realpath rm ruff set-content sleep stat tail tee touch tr true uniq uptime wc which".split(), ""),
    **dict.fromkeys("[ [[ exit export printf read test wait".split(), r"(?!.*\0\]\]?\0)[^$`]*\Z"),
    **dict.fromkeys("egrep fgrep grep".split(), r"(?!.*\0(?:-\w*Q|---|--(?:config|filter|pager|query|view)))"),
    "=": rf"(?:\0(?:{_OF_THE_SHELL}|\w+\+?=[^$`\0]*))*\Z", "fd": r"(?!.*\0(?:-\w*[xX]|--exec))", "find": "", "gh": r"\0(?:api|(?:issue|pr|release)\0(?:comment|create|diff|edit|list|review|view))(?:\0|\Z)",
    "git": r"(?:\0-C\0[^\0]*|\0--no-pager)*\0(?:add|blame|commit|diff|grep(?!.*\0(?:-\w*O|--op))|log|rm|show|stash|status|tag)(?:\0|\Z)",
    "mypy": r"(?!.*\0--python-e)", "pytest": rf"(?:\0-k\0[^\0]*|\0(?![^\0]*{_ADMIN_CODE.pattern})[^\0]*)*\Z", "rg": r"(?!.*\0--(?:pre|hostname-bin))",
    "sed": rf"(?:(?:\0-[nErsuz]*(?:i[^\0]*|e(?=\0))?)*{_IN_SED}(?=\0|\Z))+(?:\0(?!-)[^\0]*)*\Z", "sort": r"(?!.*\0--co)"}
"""The programs that start no other one with their words, each with how these begin then (a NUL before each): the module of
`python -m` too, `=` for a command that only sets variables, and what `find` starts has words of its own."""
_STARTS_BY_ITSELF = frozenset("black gh git mypy pytest rg ruff".split())
"""Those of them that start what a hook, a setting or a plugin names, or load code from the folder they stand in."""
_OPTIONS_DO_MORE = lazily(r"(?:[ef]?grep|fd|find|git\0(?:.*\0)?(?:diff|grep|log|show|stash)|mypy|pytest|rg|ruff|sed|sort|uniq)(?:\0|\Z)", re.DOTALL)
"""And those that start another one or write a file by an option, which may be in a word that only the shell knows."""
_KEEPS = lazily(r"=(?=.*=)|(?:add-content|cp|export|for|mv|out-file|pbcopy|read|set-content|tee)(?:\0|\Z)|sed\0(?:.*\0)?-\w*i|(?:ruff|sort)\0(?:.*\0)?-(?:\w*o|-o)|find\0.*\0-f(?:print|ls)"
                    rf"|uniq(?:\0-[^\0]+)*\0[^\0]+\0[^\0]|printf\0(?:-v|-?{LIVE})|.*\0--ou", re.DOTALL)
_SETS_WHAT_RUNS = lazily(r"\w*(?:path|cmd|preload|libraries)\+?=.*", re.IGNORECASE | re.DOTALL)
_WHERE_PROGRAMS_LIE = lazily(r"(?!/(?:usr/)?bin/).*(?:bin|shims)(?:[/\\].*)?", re.IGNORECASE | re.DOTALL)
_NO_FILE = lazily(r"\d+|/dev/(?:null|stdout|stderr|tty)")
_INLINE_CODE = lazily(r"-[A-Za-z]*[ceE]|-p|-r|--eval|--print|-Command|/c")
_ENV_SPLITS = ("-S", "--split-string")
_FOLDER_OPTIONS = ("-C", "--chdir", "--directory", "--git-dir", "--work-tree")
_MOST_FOLDERS = 64
_ADMIN = lazily(r"(?<![\w.-])([\w.-]++)(?=\s++(access\s+(?:approve|migrate|purge|suggest|show|export)|zone"
                    r"|scope\s+(?:add|show|export))\b)", re.IGNORECASE)
_OTHER_PYTHON = lazily(r"py|(?:i|b|pt)python[\d.]*(?:@.*)?|pythonw|pypy[\d.]*")
_ITS_INPUT = {"-", "/dev/stdin", "/dev/fd/0"}
_STARTS_ERUDITION = r"\b(main|link_for|_running_link|run|serve)\b(?!\.__(?:code|doc)__)"
"""What `erudition.cli` and `erudition.ui` run their commands or give a login by: asked only of code that Python is given."""
_OPENS_THE_DOOR = r"\b(Host|Visitor|Book|Switch|Tailscale)\b"
"""What `erudition.door` and `erudition.tailscale` open this machine's page to others by, or another machine's."""
_RUNS_IT = lazily(r"\berudition\.__main__\b|\brun_module\(\W*erudition\b")
_IMPORTS_IT = lazily(r"\berudition\.(?:cli|ui)\s+import\b\s*(\([^()]*|[^\n;(]*)")
_IMPORTS_THE_DOOR = lazily(r"\berudition\.(?:door|tailscale)\s+import\b\s*(\([^()]*|[^\n;(]*)")
_NAMES_THE_DOOR = lazily(r"\b(?:door|tailscale)\b(?:\s+as\s+(\w+))?")
_FROM_ERUDITION = lazily(r"\berudition\s+import\b\s*(\([^()]*|[^\n;(]*)|\berudition\.((?:door|tailscale)\b(?:\s+as\s+\w+)?)")
_USES_THE_DOOR = lazily(rf"\b(\w+)[\\\"')\]]*(?:\s*\.\s*|\s*,\s*[\\\"']+){_OPENS_THE_DOOR}")
_LONGEST_CODE = 100_000
_INLINE_PYTHON = lazily(r"-[bBdEhiIOPqRsSuvVx]*c(.*)", re.DOTALL)
_NAMES_IT = lazily(r"\b(?:cli|ui)\s+as\s+(\w+)|\b(\w+)\s*=(?=[^\n;=]*\berudition\.(?:cli|ui)\b)")
_USES_IT = lazily(rf"\b(\w+)[\\\"')\]]*(?:\s*\.\s*|\s*,\s*[\\\"']+){_STARTS_ERUDITION}")
_REMOTE_CHANGES = {"add", "set-url", "rename", "remove", "rm"}
_CONFIG_WRITE_FLAGS = {"--add", "--replace-all", "--unset", "--unset-all", "--rename-section", "--remove-section"}
_CONFIG_WRITE_VERBS = {"set", "unset", "rename-section", "remove-section"}
_UNPLACEABLE = {"--git-dir", "--work-tree"}
_CONFIG_OPTIONS = ("-c", "--config-env")
_CONFIG_VALUE_OPTIONS = {"-f", "--file", "--blob", "--type", "-t", "--default", "--comment", "--value", "--url"}
_REDIRECT_KEYS = ("remote", "url.", "include")
_NOT_FROM_PYTHON = "{} can't call erudition's {} from Python: only the personal account changes access"
_NOT_OPENED_BY_PYTHON = "{} can't use erudition's {} from Python: only the personal account opens a machine's page to another"
_NOT_STARTED_BY_PYTHON = "{} can't start erudition by its {} from Python: run the `erudition` command itself"
_ONLY_PERSONAL = "{} can't run `erudition {}`: only the personal account changes access"
_ERUDITION = lazily(r"(?:(?:.*[/\\]|-\w*m)?erudition(?:-mcp)?(?:\.exe|\.cli|\.__main__|[@=<>~\[].*)?"
                        r"|(?:.*[/\\])?erudition[/\\](?:__main__|cli)\.py)", re.IGNORECASE | re.DOTALL)
_OF_TAILSCALE = ("up|down|set|login|logout|switch|configure|syspolicy|dns|metrics|nc|ssh|funnel|serve|services?|web|file|bugreport|cert|lock|licenses|exit-node"
                 "|update|appc-routes|wait|completion|debug|drive|id-token|advertise")
"""The commands of `tailscale` that an account may not run, beside `serve status` and `funnel status`. Not `get`, which only
reads and is a word of `kubectl -n tailscale get pods`: by its own name it is refused all the same."""
_READS_TAILSCALE = lazily(r"(?:(?:status|ip|ping|version|whois|netcheck|help|(?:serve|funnel) status)(?: .*)?|(?:[a-z][a-z-]*+ )?(?:--help|-h)|--version)?", re.DOTALL)
_STARTED_BY_CODE = lazily(
    rf"""["'](?:[^"'\n]*[/\\])?tailscale(?:\.exe)?["']\s*,\s*\[?\s*["']({_OF_TAILSCALE})["'](?!\s*,\s*["']status["'])""", re.IGNORECASE)
"""How code names a program with its words: `spawn('tailscale', ['up'])`."""
_NAMES_A_CHANGE = lazily(
    rf"""\btailscale(?:\.exe)?(?:[\s"'\\,(\[]+[-/][^\s"'\\,(\[]*)*[\s"'\\,(\[]+((?:{_OF_TAILSCALE})(?![\w-])(?![\s"',]+(?:status|--help|-h)\b)|{LIVE})""", re.IGNORECASE)
"""`tailscale` with a word behind it that changes something or that nobody knows, as words, in quotes or as a list."""
_STARTS_A_PROGRAM = lazily(
    r"run|Popen|(?:check_)?call|check_output|get(?:status)?output|system|popen|exec[lv]p?e?|(?:posix_)?spawn[lv]?p?e?|(?:create_)?subprocess_\w+|exec|eval|getattr")
"""The functions by which Python starts a program, runs code that may, or comes by such a function."""
_ONLY_TO_READ = ("{} can't run `tailscale {}`: only the personal account changes what Tailscale does on a machine. To read, there are `tailscale status`, "
                 "`ip`, `ping`, `version`, `whois`, `netcheck`, `tailscale serve status` and `funnel status`; to write text about it, use a file tool")
_GUARDED = (("git", r"\b(?:commit|push|reset|clean|branch|checkout|restore|remote|config)\b"),
            ("erudition", r"\b(?:access|zone|scope|ui)\b"), ("gh", ""), ("tailscale", rf"\b(?:{_OF_TAILSCALE})\b(?!\s+status\b)"))
_ENCODED = "-EncodedCommand"
_ACCOUNT_FOLDER = "CLAUDE_CONFIG_DIR"
_LEAVES_IT = lazily(
    rf"-|-[0v]*i.*|--ignore-environment|(?:-\w*u|--unset=)?(?:{_ACCOUNT_FOLDER}|{LIVE}(?:=.*)?)", re.DOTALL)
_SETS_VARIABLES = {"unset", "export", "declare", "typeset", "readonly", "local"}
_TO_A_FOLDER = lazily(r"-[A-Za-z0]*C.*|--chdir.*", re.DOTALL)
_IS_PERSONAL = ("can't touch {}: the access files are the personal account's. To name one, give its full path outside "
                "the vault; to write text about it, use a file tool")
_HOLD_LOGINS = ("can't open the vault's .erudition as a whole, nor its ui.json, ui-logins.json, ui-machines.json, ui-paired.json and ui-address.json: "
                "they hold the page's logins, who may open it from another machine, and which vault they are of. `erudition ui --link` opens this account's page; "
                "to write text about them, use a file tool")
_AS_A_WHOLE = ("can't read the vault as a whole from the shell: name one file or folder in it, or use the vault's "
               "own tools (search_notes, read_note)")
_LEFT_OUT = ". To leave the vault out, put `-not -path '*/{}/*'` before the other tests"
_FROM_ABOVE = ("can't read the vault as a whole from a folder above it: name the folder you mean, or use the vault's own tools "
               "(search_notes, read_note)")
_PAGE_FILES = ("ui.json", "ui-logins.json", "ui-machines.json", "ui-paired.json", "ui-address.json")
_PAGE_FILE = lazily(r"\bui(?:-(?:logins|machines|paired|address))?\.json", re.IGNORECASE)
_OF_THE_VAULT: dict[tuple[str, ...], str] = {
    (".erudition",): _HOLD_LOGINS, **{(".erudition", file): _HOLD_LOGINS for file in _PAGE_FILES},
    **{("system", file): _IS_PERSONAL.format(file) for file in _ACCESS_FILES}}
_OF_THE_PAGE = lazily(rf"\.erudition|{_PAGE_FILE.pattern}", re.IGNORECASE)
_UNSURE = lazily(rf"(?<!^//)\?|[*\[{LIVE}]")
_STARTS_A_PATH = lazily(r"[/~]|\*+(?:/|$)|\.\.?/|[A-Za-z]:")
_LONGEST_PATH = 4096
_BRACES = lazily(r"\{(?=[^{}]*+\})[^{}]*?(?:,|\.\.)[^{}]*\}")
_GLUED = lazily(rf"^-[A-Za-z]+?([/\\~.{LIVE}].*|[A-Za-z]:[/\\].*)", re.DOTALL)
_SEARCHES = {"grep", "egrep", "fgrep", "rgrep", "rg", "ag", "ack", "fd"}
_GIVES_A_PATTERN = lazily(r"-[A-Za-z]*[ef].*|--(?:reg|fi).*", re.DOTALL)
_TAKES_A_VALUE = lazily(
    r"\w+ -\w*[ABCDGMTdefgjmt]|(?:rg|fd) -\w*[ErxX]|head -[cn]|\w+ --(?:(?:after-|before-)?context|binary-files|colou?rs?|encoding"
    r"|directories|engine|(?:ex|in)clude(?:-dir|-from)?|exec(?:-batch)?|extension|file|i?glob|ignore-file|max-[\w-]+"
    r"|pre|regexp|replace|sortr?|threads|type(?:-\w+)?)")
_READS_ALL = lazily(r"(?:find|tree|rgrep) .*|\w*grep (?:-(?=\w*[rR])\w*|.*recurse)|ls -(?=\w*R)\w*"
                        r"|\w+ --.*recursive", re.DOTALL)
_FIND_BY_NAME = lazily(r"-i?(?:name|path|wholename)")
_FIND_OPTIONS = lazily(r"-[EHLPXdsx]*[Df]?|-O\d*|--")
_FIND_TAKES = lazily(rf"(?:{_FIND_BY_NAME.pattern}|-i?regex|-perm) .*|-(?!prune|delete|true|print0? )\w+ (?:[^-(!),].*|-\d.*)", re.DOTALL)
_SAME_IN_FIND = {"-not": "!", "-or": "-o", "-and": "-a", "-execdir": "-exec", "-okdir": "-ok", "-d": "-depth"}
_HANDS_ON = lazily(r"-exec|-ok|-delete")
_LISTS = lazily(r"-f?(?:print[0f]?|ls)")
_NEVER = lazily(r"-false|-empty|-size \+0*[1-9]\d*[MGTP]")
_ALWAYS = lazily(r"-(?:true|prune|delete|depth|follow|xdev|mount|daystart|noleaf)|-m(?:ax|in)depth .*|-f?(?:print|ls).*|-exec \+")
_LONGEST_PATTERN, _MOST_LISTS = 1_000, 6
_End = tuple["bool | None", bool, bool]
_ONLY_SHOWS = frozenset("awk cat column cut egrep fgrep grep head less more nl rg sed sort tail tee tr uniq wc".split())
_OPENS_WHAT_IT_READS = lazily(r"\bxargs\Z|\bgetline\b|\bsystem\(|--files0-from")
_ONLY_NAMES = frozenset("basename df dirname diskutil du echo fd ls print printf pwd readlink realpath stat tmutil tree write-host write-output".split())
_STARTS_OTHERS = {
    "sudo": ("ABbEeHiKklNnPSsVv", "CDghpRrTtUu"), "doas": ("Lns", "Cu"), "env": ("iv", "uCP"), "xargs": ("oprtx", "aEIJLnPRsSd"), "timeout": ("fpv", "ks"), "time": ("alpv", "fo"), "nice": ("", "n"),
    "stdbuf": ("", "ioe"), "exec": ("cl", "a"), "command": ("p", "vV"), "builtin": ("", ""), "nohup": ("", ""), "setsid": ("cfw", ""), "uv": ("nqv", "pwCf"), "uvx": ("nqv", "pwCf"), "pipx": ("", ""),
    "caffeinate": ("dims", "tw"), "watch": ("bcdegptx", "nqs"), "ssh": ("AaCfGgKkMNnqsTtVvXxYy", "BbcDEeFIiJLlmOoPpQRSWw"), "function": ("", ""),
    "tmux": ("d", "s"), "screen": ("dm", "S"), "script": ("aeq", ""), "wsl": ("e", "du"), **dict.fromkeys(("csh", "fish", "nu", "powershell", "pwsh", "su", "tcsh", "xonsh"), ("", ""))}
"""The programs that start the one behind them, each with the letters of its options that stand alone and of those that take
a word. An option that isn't here leaves open which word is the program."""
_LONG_TAKE_A_WORD = lazily(
    r"--(?:user|group|host|prompt|chdir|chroot|unset|signal|kill-after|adjustment|input|output|error|interval|max-(?:args|procs|chars)|delimiter|arg-file|with|from|spec|python|project"
    r"|directory|env-file|index|distribution|format)")
"""None of these stands alone in one of the programs."""
_LONG_STANDS_ALONE = lazily(r"--(?:frozen|locked|offline|isolated|quiet|verbose|null|replace|no-(?:sync|project|config|cache|dev|run-if-empty))?")
"""And these take no word in any. Any other long option without a `=` leaves open which word is the program."""
_STARTS_IN_ITS_OWN_WAY = frozenset("arch cmd coproc flock gtimeout nocorrect noglob parallel repeat start start-process".split())
"""Those whose words are never taken for a clear read."""
_BEHIND_A_WORD = frozenset("function script ssh su timeout tmux".split())
"""Of the others, those with a word of their own before the program: a name, a file, a host, a time, a command of `tmux`."""
_RUNS_A_LINE = frozenset("caffeinate csh fish nu powershell pwsh screen script ssh su tcsh tmux watch wsl xonsh".split())
"""And those that hand a word with blanks to a shell, which the reader leaves as it is."""
_WHAT_IT_IS_GIVEN = lazily(r"\$\{?[@*\d]|[$@]args\b", re.IGNORECASE)
"""What a function was given, by which its words stand elsewhere in the command."""
_FIND_STARTS = ("-exec", "-execdir", "-ok", "-okdir")
_PRINTS_NO_PATH = frozenset("[ [[ cd chdir mkdir popd pushd test test-path".split())
_SHOWS_NOTHING = _ONLY_NAMES | _PRINTS_NO_PATH | frozenset(
    ": break case chgrp chmod chown continue done esac exit export false fi file for local md5 md5sum read return rm rmdir set sha256sum shasum shift touch true xattr }".split())
"""The programs and the words of a shell that show nothing of what the files hold whose names they are given."""
_TO_THE_LAST = frozenset("copy copy-item cp cpi ditto install ln mi move move-item mv rsync scp".split())
_OPENS_FOLDERS = _TO_THE_LAST | frozenset(
    "7z 7za ack ag bsdtar claude compress-archive diff du fd gtar http.server mount remove-item rg rm robocopy serve tar xcopy zip".split())
"""The programs that take in all of a folder they are given, and those whose list of names another one opens. Any other one
may be given a folder that holds the vault: `chmod 700 ~`, `curl http://localhost/`."""
_NAMES_ITS_GOAL = lazily(r"(?!rsync|scp)\S+ (?:-\w*t|--target-directory.*|-d(?:est\w*)?)", re.IGNORECASE)
_SHOWS_NAMES = lazily(r"(?i)(?:select|sort|measure|where|format)(?:-\w+)?|\?|f[tl]|out-(?!file)\w+")
_HOME = lazily(r"\$(?:env:)?(?:HOME|USERPROFILE)\b|\$\{(?:env:)?(?:HOME|USERPROFILE)\}", re.IGNORECASE)
_SAYS_NO_NAME = lazily(r"wc .*|head (?:-[cn]?|--(?:bytes|lines)=?)0+|awk END\s*\{\s*print\s+NR;?\s*\}"
                           r"|[ef]?grep -[^-\WABCDMORdefgmrt]*[cq]\w*|rg -[^-\WABCDEMTdefgjmrt]*[cq]\w*"
                           r"|(?:[ef]?grep|rg) --(?:count|quiet|silent)", re.DOTALL)
_ESCAPED = lazily(r"\\(.?)|\[\^", re.DOTALL)
_ODD_CLASS = lazily(r"(?<!\\)\[(?=[^\]]*(?:\\|\[[:.=]))(?:\[[:.=][^\]]*\]|\\.|[^\]\\])*\]", re.DOTALL)
_ONLY_PRINTS = {**dict.fromkeys("cat cut echo egrep fgrep grep head ls nl pwd tail tr".split(), ".*"), "cd": "(?!-).*",
                "sed": r"-n\0[\d,$]+p(?:\0(?!-)[^\0]*)*", "wc": "(?!.*--).*"}
"""The programs, with the words they may have (a NUL between two), that start no other one, write no file and open none but those they name."""
_AWK_PATTERN = r"/(?:[^/\\\n\[]|\\.|\[(?!\^?\])[^\]\[/\\\n]+\])+/"
_AWK_WORDS = ("BEGIN|END|print|printf|next|exit|if|else|in|length|substr|g?sub|match|index|split|to(?:low|upp)er|NR|FNR|NF|FS|OFS|FILENAME|RSTART|RLENGTH"
              "|[A-Za-z]")
_AWK_THAT_PRINTS = lazily(
    rf"(?![\s\S]*[{{,]-)\s*(?:{_AWK_PATTERN})?(?>(?:[,;{{}}(~!\n]|&&|\|\|)\s*(?:{_AWK_PATTERN})?|[ \t<=+*%?:)\]\[$-]|\d+|\"(?:[^\"\\\n]|\\.)*\"|(?:{_AWK_WORDS})(?!\w))*+")
"""A program of awk in which every sign is known: no other program, no file by a name that it makes. A slash begins a pattern
only where nothing can be divided, and no pattern or bracket is taken that one awk ends elsewhere than another. A minus
behind a brace or a comma could be an option that the shell takes out of `{-f,-}`."""
_CD_WORDS = {"cd", "pushd", "popd", "chdir"}
_GIT_ENV = lazily(r"\bGIT_(?:DIR|WORK_TREE|COMMON_DIR|INDEX_FILE|CONFIG\w*)\b")
_ENV_CHDIR = lazily(r"(?>.*?\benv\b).*\s(?:-C|--chdir)\b")
_PATCH = r"-[a-zRW]*[pu].*|-c|--cc|-[LU].*|--(?:patch|unified|binary|dd|remerge-diff).*"
_PRINTS_LINES = {
    **dict.fromkeys("annotate archive blame diff difftool fast-export format-patch grep range-diff show".split(), ""),
    **dict.fromkeys("diff-files diff-index diff-tree log reflog whatchanged".split(), _PATCH), "bundle": "create", "stash": r"-p|--patch.*", "stash list": _PATCH, "stash show": rf"(?!-u\Z)(?:{_PATCH})",
    "cat-file": r"-p|blob|--(?:batch(?:=.*|-command.*)?|textconv|filters)", "status": r"-\w*v\w*|--verbose"}
"""The commands of git that print or write lines of the files it keeps, each with the word that asks for it, "" for none."""
_NO_LINES = lazily(r"-s|--(?:quiet|no-patch|raw|(?:compact-)?summary|(?:num|short|dir)?stat|name-(?:only|status))(?:=.*)?")
_GIT_TAKES_A_WORD = lazily(r"-[GLOSo]|--(?:author|committer|grep|output|since|until|after|before)")

_TAKES_NOTHING = frozenset(
    "am apply archive bisect blame branch cat-file check-attr check-ignore checkout cherry cherry-pick clean clone config count-objects describe diff"
    " fetch for-each-ref format-patch fsck gc grep hash-object help init lfs log ls-files ls-remote ls-tree maintenance merge merge-base mv name-rev"
    " notes pull push range-diff rebase"
    " reflog remote reset restore rev-list rev-parse revert rm shortlog show show-ref sparse-checkout stash status submodule switch"
    " symbolic-ref tag var version whatchanged worktree".split())
"""The commands of git that put no change of the working tree into the next commit. Any other one may be an alias that does."""
_PATHSPEC = lazily(r"(:[!^]|:\(exclude\))?((?!message\Z)[^:$`~{][^$`{]*)", re.DOTALL)
_NOT = ":(exclude)"

RepoCheck = Callable[[Path], "str | None"]


def _dynamic(word: str) -> bool:
    if DRIVE_SHARES.get():
        word = re.sub(r"^(//[^/$]+/[^/$]+)\$(?=/|$)", r"\1", word)
    return "$" in word or "`" in word


_GIT_BASH_DRIVE = lazily(r"(?:/cygdrive)?/([A-Za-z])(?=/|$)")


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


def _elsewhere(path: str, beside: Path | None = None) -> bool:
    """Whether `path` is on a network share that is neither the vault's nor the one `beside` is on."""
    # platform: Windows contacts the host of any path it is asked about, and may offer it the account's login
    share, vault = PureWindowsPath(path).drive if sys.platform == "win32" else "", JUDGED_VAULT.get()
    return share[:2] == "\\\\" and folded(share) not in {folded(PureWindowsPath(f"{near}").drive) for near in (
        beside or "", vault or "", asked(os.path.realpath, vault) if vault else "")}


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


@record(frozen=True)
class _Folders:
    """Every folder a command may be in when it opens a file. A `cd` adds one
    and drops none, since the guard can't tell whether it ran, succeeded or
    stayed in a subshell. `unknown` once one can't be placed; `/`, which on
    Windows is a drive's root or Git's folder, then counts as the first too."""

    known: frozenset[Path]
    unknown: bool

    def after(self, target: str) -> _Folders:
        if target == "-" or LIVE in target or len(self.known) > _MOST_FOLDERS:
            return _Folders(self.known, True)
        places = [_place_quietly(folder, _slashed(target)) for folder in self.known or (None,)]
        likely = {Path(way) for folder in self.known if None in places and LIVE not in (way := _from(folder.as_posix(), target))}
        return _Folders(self.known | likely | {p for p in places if p is not None}, self.unknown or None in places)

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


def _place_quietly(base: Path | None, path: str, stood_on: bool = False) -> Path | None:
    """`_place`, None also for a share `_elsewhere` that the command only names: git contacts one that it stands on."""
    try:
        place = _place(base, path)
    except RuntimeError:
        return None
    return place if stood_on or place is None or not _elsewhere(f"{place}", base) else None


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


def _vaults_access_file(command: str, cwd: str | None, vault: Path | None, read: list[Pipeline] | None = None) -> str | None:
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
    pipelines = read or (shellread.read(command) if vault is not None else None)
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


def _starts_python(args: list[str]) -> bool:
    """Whether `args` start Python under another name than its own, or give `uv run` a script on standard input."""
    before = args[: shellread.program_at(args) + 1]
    return bool(_OTHER_PYTHON.fullmatch(_program("".join(before[-1:])))) or (
        {"uv", "run"} <= set(map(_program, before)) and not _ITS_INPUT.isdisjoint(before))


def _starts_what_changes_access(command: str, whole: shellread.Script, reader: ModuleType) -> str | None:
    """The module that changes access which `command` names beside Python, unless every program in it is known to take what
    names them for text. What it keeps of that, in a file or a variable, can be run from there in more ways than can be
    told: beside it stands only what starts nothing and loads no code."""
    everything = re.sub(r"\\\r?\n", "", command)
    pipelines = [p for script in whole.within() for p in script.walk()]
    if not (found := _ADMIN_CODE.search(everything)) or not _is_beside_python(everything, [c.args for p in pipelines for c in p.commands], reader):
        return None
    kept = starts = False
    for pipeline in pipelines:
        said, is_pattern = "", pipeline.joiner == ";;" and pipeline.commands[0].args[:1] != ["esac"]
        for at, command_ in enumerate(pipeline.commands):
            closes, opens = command_.groups()
            level = 2 if is_pattern else _as_text(command_)[0]
            keeps = _keeps(command_)
            own = everything if closes and (keeps or pipeline.commands[at + 1 :]) else " ".join([*command_.words, *command_.texts, _printed_by(command_.inner)])
            if not level and (_ADMIN_CODE.search(f"{said} {own}") or _runs_the_unknown(command_)):
                return found[1]
            said += f" {own}" * bool(level)
            goes_in = at and (opens or any(script.pipelines for script in command_.scripts)) or closes and (command_.redirects or command_.texts)
            kept = kept or bool((keeps or goes_in) and (_NAMES_EITHER.search(said) or _may_list_it(said.split())))
            starts = starts or level < 2 or any(_WHERE_PROGRAMS_LIE.fullmatch(word) for i, word in enumerate(command_.words) if i or "=" in word)
    return found[1] if kept and starts or any(script.unread for script in whole.within()) else None


def _is_beside_python(everything: str, each: list[list[str]], reader: ModuleType) -> bool:
    """Whether the word `python` stands beside the module's name: anywhere in a line for Bash, and in what PowerShell gives an interpreter."""
    said = [everything, *map(" ".join, each)] if reader is shellread else [text for text, as_read in to_judge(everything, True, reader) if not as_read]
    return any(map(_starts_python, each)) or bool(_NAMES_PYTHON.search(" ".join(said)) and (reader is shellread or _ADMIN_CODE.search(" ".join(said))))


def _printed_by(pipelines: list[Pipeline]) -> str:
    """What the commands in a `$(…)` say, those whose words are text to them."""
    return " ".join(text for top in pipelines for p in top.walk() for c in p.commands if _as_text(c)[0] for text in (*c.words, *c.texts))


def _runs_the_unknown(command: shellread.Command) -> bool:
    """Whether a program that isn't known to take text is given what only the shell or its input knows, or a list of files that
    may hold the module, or the word `python` when it isn't Python itself."""
    at, _, by = _program_behind(command.args)
    name, rest = _program("".join(command.args[at : at + 1])), command.args[at + 1 :]
    is_python = _starts_python(command.args) or bool(_PYTHON.fullmatch(name))
    own = [*(word for i, word in enumerate(command.words) if i not in command.written), *command.texts]
    has_none = is_python and not command.texts and all(word[:1] == "-" and word[1:2] not in ("c", "m") or word in _ITS_INPUT for word in rest)
    sends_all = not name and any(not _NO_FILE.fullmatch(command.words[i]) for i in command.redirects)
    return has_none or sends_all or "xargs" in by or LIVE in "".join(own) or _may_list_it(rest) or (
        not is_python and bool(_NAMES_PYTHON.search(" ".join([*command.args, *command.texts]))))


def _may_list_it(words: list[str]) -> bool:
    """Whether a glob or a brace list among `words` may give the file of a module that changes access."""
    return any(_fits(part, f"{module}.py") for word in words if not _SPACE.search(word) for each in _spread(word) if each != word or _GLOB.search(word)
               for part in _parts(each)[-1:] for module in ("access_cli", "access_plan", "accesspage", "scope_cli"))


def _starting(args: list[str]) -> list[list[str]]:
    """The words of a command, and apart from them those of each program that `find` starts."""
    ends = [i for i, word in enumerate(args) if word in _FIND_STARTS]
    return [args[begin:end] for begin, end in zip([0, *(i + 1 for i in ends)], [*ends, len(args)], strict=True)]


def _as_text(command: shellread.Command) -> tuple[int, list[str]]:
    """How far a command's words are text to the programs it starts: 2 when these start nothing and load no code, 1 when that
    may be, by something other than the words, and 0 when it isn't known. And the words of each, a NUL between two."""
    if not (command.words or command.texts):
        return 2, []
    takes = [_takes_text(part) for part in _starting(command.args)]
    level = min(level for level, _ in takes) or 2 * (command.args[:1] == ["awk"] and _only_prints(command))
    if command.scripts and not any(_NAMES_EITHER.search(word) for word in command.args if re.match(r"\w+\+?=", word)):
        level = max(level, int(bool(shellread.TAKES_CODE.fullmatch(_program("".join(command.args[_program_behind(command.args)[0] :][:1]))))))
    is_more = command.opened and command.closed or not {"{", "}"}.isdisjoint(command.args[shellread.program_at(command.args) + 1 :])
    return 0 if is_more else level, [line for _, line in takes]


def _keeps(command: shellread.Command) -> bool:
    """Whether a command puts what it says into a file or a variable."""
    return command.is_value or any(not _NO_FILE.fullmatch(command.words[i]) for i in command.written) or any(map(_KEEPS.match, _as_text(command)[1]))


def _takes_text(words: list[str]) -> tuple[int, str]:
    """`_as_text` for the words of one program."""
    at, is_clear, by = _program_behind(words)
    before, name, rest = words[:at], _program("".join(words[at : at + 1])), words[at + 1 :]
    if not name or re.fullmatch(_OF_THE_SHELL, name):
        name, rest = "=", words
    is_known = name == "=" or not re.search(r"[/\\]", words[at]) or words[at].startswith(("/bin/", "/usr/bin/"))
    if _PYTHON.fullmatch(name):
        name, rest = ("".join(rest[1:2]), rest[2:]) if rest[:1] == ["-m"] else ("".join(rest) if len(rest) == 1 and rest[0][:1] == "-" else "", [])
        is_known = name[:1] == "-"
    line = "".join(f"\0{word}" for word in rest)
    is_told = "xargs" not in by and not re.search(rf"{LIVE}|\$[=~^]", line) or not _OPTIONS_DO_MORE.match(name + line)
    is_led = name != "=" and (_ADMIN_CODE.search(" ".join(before)) or any(re.match(r"\w+\+?=", word) and _NAMES_PYTHON.search(word) for word in before))
    if not (is_clear and is_told and name in _TAKES_TEXT and re.match(_TAKES_TEXT[name], line, re.DOTALL)) or is_led or name == "pytest" and _may_list_it(rest):
        return 0, name + line
    is_alone = name == "=" or all(re.fullmatch(rf"{_OF_THE_SHELL}|xargs|-.*|\d+|\{{\}}|%", word, re.DOTALL) for word in before)
    leads = name in ("=", "export") and any(map(_SETS_WHAT_RUNS.fullmatch, rest))
    return 2 if is_known and is_alone and not leads and name not in _STARTS_BY_ITSELF else 1, name + line


def _uses_erudition(call: Call, command: str) -> str | None:
    """Why code that Python is given in a call is refused, for a work account's name to be put in: it starts erudition's
    command line or its page, or opens the door, whatever name the code gives the module. It is read in all of `command`
    where the code alone doesn't tell what it runs."""
    at, words = shellread.program_at(call.args), list(pairwise([*call.args, ""]))
    if "erudition" not in command or not _starts_python(call.args) and not any(
            _PYTHON.fullmatch(_program(word)) and (i <= at or after[:1] == "-") for i, (word, after) in enumerate(words)):
        return None
    runs = _what_runs(_given_to_python(call))
    code = command if runs is None else runs
    if by := _starts_erudition(code):
        return _NOT_STARTED_BY_PYTHON.format("{}", by)
    by = _opens_the_door(code)
    return _NOT_OPENED_BY_PYTHON.format("{}", by) if by else None


def _given_to_python(call: Call) -> str:
    """The code that Python is given in a call: inline, as text, or from the program before it in a pipe."""
    inline = [given[1] or after for word, after in pairwise([*call.args, ""]) if (given := _INLINE_PYTHON.fullmatch(word))]
    return "\n".join(inline or call.command.texts or [call.raw] * call.piped)


def _starts_erudition(code: str) -> str | None:
    """The function by which Python's `code` starts the command line or the page."""
    names = {"cli", "ui", *(name for pair in _NAMES_IT.findall(code) for name in pair)}
    if by := re.search(rf"\*|{_STARTS_ERUDITION}", " ".join(_IMPORTS_IT.findall(code))):
        return by[1] or "main"
    return "main" if _RUNS_IT.search(code) else next((by for name, by in _USES_IT.findall(code) if name in names), None)


def _opens_the_door(code: str) -> str | None:
    """The class of the door's by which Python's `code` opens it, or the entry in Tailscale that leads there."""
    named = [*_NAMES_THE_DOOR.finditer(" ; ".join(map("".join, _FROM_ERUDITION.findall(code))))]
    if by := re.search(rf"\*|{_OPENS_THE_DOOR}", " ".join(_IMPORTS_THE_DOOR.findall(code))):
        return by[1] or "Host"
    names = {"door", "tailscale", *(found[1] for found in named)}
    return next((by for name, by in _USES_THE_DOOR.findall(code) if name in names), None) if named else None


def _changes_tailscale(call: Call, is_named: bool, elsewhere: str | None) -> str | None:
    """What a call has `tailscale` do besides reading, else None. Where each word up to the program is a clear read, only
    what runs counts: `kubectl -n tailscale get pods` and `rg 'tailscale up'` name it. Where one isn't, a change that the
    call names anywhere counts, and what is found `elsewhere`, where the words that nobody knows may come from."""
    args = call.args
    if not is_named and "tailscale" not in " ".join(args).lower():
        return None
    elsewhere = elsewhere or _names_a_change(" ".join(inner.said() for inner in call.command.inner))
    for n, part in enumerate(_starting(args)):
        at, is_clear, by = _program_behind(part)
        if "xargs" in by and _program("".join(part[at : at + 1])) == "tailscale":
            part = [*part, LIVE]
        if not is_clear:
            found = _names_a_change(" ".join(part)) or elsewhere
        else:
            found = _in_a_line(" ".join(part[at:]), elsewhere) if not _RUNS_A_LINE.isdisjoint(by) else _tailscale_does(part[at:])
        if found or not n and (found := _started_in_code(call, part[: at + 1])):
            return found
    return None


def _names_a_change(text: str) -> str | None:
    found = _NAMES_A_CHANGE.search(text)
    return found[1].replace(LIVE, "$") if found else None


def _in_a_line(text: str, elsewhere: str | None) -> str | None:
    """`_changes_tailscale` of the first call that does in a command line that another program runs."""
    calls = (one for line in shellread.scripts(text) for one in _calls(line.pipelines, None))
    return next(filter(None, (_changes_tailscale(one, True, elsewhere) for one in calls)), None)


def _program_behind(words: list[str]) -> tuple[int, bool, set[str]]:
    """Where the program stands that words which only start one lead to, whether each of these is a clear read, and which
    programs are among them. A variable with a word of `tailscale` behind it is taken for that program, and a line for a
    shell stands in the program's place, whatever it begins with."""
    at, is_clear, alone, takes, is_its_own, may_be_its_own, by = 0, True, "", "", False, False, set[str]()
    while at < len(words):
        word, name = words[at], _program(words[at])
        is_set = bool(re.match(r"\w+\+?=", word))
        if word[:1] == "-":
            letters = word[1:].lstrip(alone + "0123456789")
            takes_the_next = bool(_LONG_TAKE_A_WORD.fullmatch(word)) or len(letters) == 1 and letters in takes
            may_be_its_own = not (
                takes_the_next or not letters or letters[0] in takes or _LONG_STANDS_ALONE.fullmatch(word) or word[:2] == "--" and "=" in word)
            is_clear = is_clear and not may_be_its_own and LIVE not in word
            if takes_the_next:
                at += 1
                is_clear = is_clear and not _may_lead_on("".join(words[at : at + 1]))
        elif is_its_own:
            is_its_own, is_clear = False, is_clear and not _may_lead_on(word)
        elif " " in word and not _RUNS_A_LINE.isdisjoint(by):
            break
        elif name in _STARTS_OTHERS:
            (alone, takes), is_its_own = _STARTS_OTHERS[name], name in _BEHIND_A_WORD
            by.add(name)
        elif name in _STARTS_IN_ITS_OWN_WAY:
            is_clear = False
        elif name == "tailscale" and not is_set:
            break
        elif LIVE in name and not is_set:
            if re.fullmatch(_OF_TAILSCALE, "".join(words[at + 1 : at + 2])):
                return at, True, by
            is_clear = False
        elif _INTERPRETER.fullmatch(name) or not shellread.program_at([word]):
            if not may_be_its_own:
                break
            may_be_its_own = False
        at += 1
    return at, is_clear, by


def _may_lead_on(word: str) -> bool:
    """Whether a word that is taken for an option's or a starter's own may be more words than one, or lead to the program."""
    return LIVE in word or word[:1] == "-" or _program(word) in {"tailscale", *_STARTS_OTHERS, *_STARTS_IN_ITS_OWN_WAY}


def _tailscale_does(words: list[str]) -> str | None:
    """What `words` have `tailscale` do besides reading, if they run it. It is told by a list of what reads, and where a
    variable stands for the program, by one of what doesn't."""
    program, at = "".join(words[:1]), 1
    is_it = _program(program) == "tailscale"
    if not is_it and LIVE not in program:
        return None
    while (option := "".join(words[at : at + 1])).startswith("--socket"):
        at += 1 + (option == "--socket")
    said = " ".join(words[at : at + 3])
    if _READS_TAILSCALE.fullmatch(said) or not is_it and not re.fullmatch(_OF_TAILSCALE, option):
        return None
    return said.replace(LIVE, "$")


def _started_in_code(call: Call, before: list[str]) -> str | None:
    """What code has `tailscale` do besides reading, which a call gives to an interpreter among the words `before` its
    own. Of Python's only what it starts counts, unless that can't be told."""
    programs = [_program(word) for word in before]
    if "tailscale" not in call.raw.lower():
        return None
    if _starts_python(call.args) or any(map(_PYTHON.fullmatch, programs)):
        elsewhere = _names_a_change(code := _given_to_python(call))
        return next(filter(None, (_in_a_line(line, elsewhere) for line in _started_by_python(code))), None)
    if any(_INTERPRETER.fullmatch(name) and not shellread.TAKES_CODE.fullmatch(name) for name in programs):
        found = _STARTED_BY_CODE.search(call.raw)
        return found[1] if found else None
    return None


def _started_by_python(code: str) -> list[str]:
    """The command lines that Python's `code` starts, with what only the code knows as a variable: all of the line when the
    code can't be read or gives a function that starts one another name."""
    import ast
    import warnings

    try:
        with warnings.catch_warnings(action="ignore"):
            nodes = [*ast.walk(ast.parse(code))] if len(code) <= _LONGEST_CODE else []
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        nodes = []
    calls = [node for node in nodes if isinstance(node, ast.Call)]
    called = {id(call.func) for call in calls}
    names = [node.name if node.asname else "" for node in nodes if isinstance(node, ast.alias)] + [
        _name(node) for node in nodes if id(node) not in called and isinstance(getattr(node, "ctx", None), ast.Load)]
    lines = [LIVE] * (not nodes or any(map(_STARTS_A_PROGRAM.fullmatch, names)))
    for call in calls:
        name = _name(call.func)
        given = [*call.args, *(word.value for word in call.keywords if word.arg in ("args", None))]
        if not given or not _STARTS_A_PROGRAM.fullmatch(name):
            continue
        words = next(([_text(word) for word in one.elts] for one in given if isinstance(one, ast.List | ast.Tuple)), None)
        said = [_text(one) for one in given[name.startswith(("spawnl", "spawnv")) :]] or [LIVE]
        if words is not None and name.startswith(("exec", "spawnv", "posix")):
            words = [*said[:1], *words[1:]]
        elif name.startswith(("execl", "spawnl")):
            words = [*said[:1], *said[2:]]
        elif name == "create_subprocess_exec":
            words = said
        lines.append(LIVE if name in ("exec", "eval") else said[0] if words is None else shlex.join(words))
    return lines


def _name(node: ast.AST) -> str:
    return getattr(node, "attr", getattr(node, "id", ""))


def _text(node: ast.expr) -> str:
    """A text in Python's code, with what only the code knows as a variable."""
    import ast

    if isinstance(node, ast.JoinedStr):
        return "".join(map(_text, node.values))
    if _name(node) == "executable":
        return "python"
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else LIVE


def _what_runs(code: str) -> str | None:
    """Python's `code` without its strings, which are text to it unless they are a mere name, or None when it can't be
    read, is too long to be read in time or runs a string itself."""
    if len(code) > _LONGEST_CODE:
        return None
    import ast

    try:
        nodes = list(ast.walk(tree := ast.parse(code)))
        for node in nodes:
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and not re.fullmatch(r"[\w.]+", node.value):
                node.value = ""
        return None if any(isinstance(node, ast.Name) and node.id in ("exec", "eval") for node in nodes) else ast.unparse(tree)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def _only_prints(command: shellread.Command) -> bool:
    """Whether a command does nothing but print what it reads in files that its own words name."""
    if command.inner or command.texts or command.grouped or command.opened or command.closed or LIVE in "".join(command.words) or any(
            command.words[i] != "/dev/null" and (i in command.written or not command.words[i].isdigit()) for i in command.redirects):
        return False
    name, words = "".join(command.args[:1]), command.args[1:]
    if name == "awk":
        at = 2 if words[:1] == ["-F"] else int("".join(words[:1])[:2] == "-F")
        program, words[at : at + 1] = "".join(words[at : at + 1]), []
        fits = bool(program and _AWK_THAT_PRINTS.fullmatch(program)) and not any(word[:1] == "-" or "=" in word for word in words[at:])
    else:
        fits = name in _ONLY_PRINTS and bool(re.fullmatch(_ONLY_PRINTS[name], "\0".join(words), re.DOTALL))
    return fits and not any("{" in word for word in words)


def _in_code(pipelines: list[Pipeline]) -> bool:
    """True when code given to an interpreter names an access file: in a
    heredoc, here-string or pipe into it, or beside its inline-code option.
    A line of which all that is known is that it prints gives code to none, and
    `python` is a word like any other where all is text and nothing keeps it."""
    commands = [command for pipeline in pipelines for command in pipeline.commands]
    if all(map(_only_prints, commands)):
        return False
    is_text = all(_as_text(command)[0] and not _keeps(command) for command in commands)
    for pipeline in pipelines:
        for i, command in enumerate(pipeline.commands):
            at = next((n for n, word in enumerate(command.words) if _INTERPRETER.fullmatch(name := _program(word)) and not (is_text and _PYTHON.fullmatch(name))
                       or word.startswith(_ENV_SPLITS)), 0 if _starts_python(command.args) else None)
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
                  vault: Path | None = None, composed: bool = False, reader: ModuleType = shellread) -> str | None:
    """Why `account` may not run `command`, else None. `can_write(repo)` is
    the reason a commit or push in `repo` is refused, else None (outside
    `projects_root`, unclaimed, or a zone the account can write). Without
    `vault`, any mention of an access file is refused."""
    JUDGED_VAULT.set(vault)
    DRIVE_SHARES.set(False)
    is_bash = reader is shellread or not composed
    text = (re.sub(r"\\\r?\n", "", command) if composed else command) if is_bash else ""
    given = [script for whole in reader.scripts(command) for script in whole.within()] if composed else []
    codes = [(script.code, None) if is_bash else (" ".join(p.said() for p in script.pipelines), [*script.walk()]) for script in given]
    if found := next(filter(None, (_vaults_access_file(code, cwd, vault, read) for code, read in ((text, None), *codes))), None):
        return f"{account} {_IS_PERSONAL.format(found)}"
    if what := _access_change(_STRIP.sub(" ", text)):
        return _ONLY_PERSONAL.format(account, what)
    for call in composed_calls(command, cwd, reader) if composed else walk(command, cwd):
        if call.program == "git" and (
                reason := _git_block(call.args, call.here, account, can_write, call.redirected)):
            return reason
    return _composed_block(command, cwd, account, vault, reader) if composed else None


def _composed_block(command: str, cwd: str | None, account: str, vault: Path | None, reader: ModuleType) -> str | None:
    """What only the reader's words show, last code for a shell that can't be read."""
    stands = tuple(dict.fromkeys((_slashed(cwd), _from(cwd, cwd).replace(LIVE, _slashed(cwd))))) if cwd else (LIVE,)
    if (at_home := _HOME.sub("~", command)) != command:
        calls = [call for whole in reader.scripts(at_home) for call in _calls_of(whole, None, stands)]
        led = _leads_git(calls)
        for call in calls:
            if refused := _reaches(call, vault, led):
                return f"{account} {refused}"
    is_named = "tailscale" in command.lower()
    elsewhere = _names_a_change(command) if is_named and _WHAT_IT_IS_GIVEN.search(command) else None
    for whole in reader.scripts(command):
        calls = list(_calls_of(whole, None, stands))
        led = _leads_git(calls)
        if module := _starts_what_changes_access(command, whole, reader):
            return _NOT_FROM_PYTHON.format(account, module)
        left = any(_leaves_the_account(call.args) for call in calls if "env" not in call.args and
                   _SETS_VARIABLES.issuperset(call.args[shellread.program_at(call.args) :][:1]))
        for call in calls:
            for i in (i for i, word in enumerate(call.args) if _ERUDITION.fullmatch(word)):
                if what := _access_change(" ".join(["erudition", *call.args[i + 1 : i + 3]])):
                    return _ONLY_PERSONAL.format(account, what)
                if call.args[i + 1 : i + 2] == ["ui"] and (left or call.left or _leaves_the_account(call.args[:i])):
                    return (f"{account} can't start the page as another account: run `erudition ui --link` with "
                            f"{_ACCOUNT_FOLDER} as it is; to write text about it, use a file tool")
            if why := _uses_erudition(call, command):
                return why.format(account)
            if what := _changes_tailscale(call, is_named, elsewhere):
                return _ONLY_TO_READ.format(account, what)
            if refused := _reaches(call, vault, led):
                return f"{account} {refused}"
        if what := unread(whole):
            return (f"{account} can't run this: git-guard can't read all of the code it gives a shell, which names "
                    f"{what}: write it without nesting, or as separate commands")
    return None


def _leads_git(calls: list[Call]) -> list[str]:
    """The folders that a variable which one of `calls` sets sends git to."""
    return [word.partition("=")[2] for call in calls for word in call.args if word.startswith(("GIT_DIR=", "GIT_WORK_TREE="))]


def unread(whole: shellread.Script) -> str | None:
    """What a rule is about that the code in a script names which can't be read, else None."""
    codes = dict.fromkeys(script.unread for script in whole.within())
    return _ENCODED if _ENCODED in codes else next(filter(None, map(_guarded_name, codes)), None)


def _guarded_name(code: str) -> str | None:
    """What a rule is about that `code` names, its quoting taken out, else None."""
    code = re.sub(r"\\\r?\n", "", code)
    text = re.sub(r"\$(?=\\*[\"'])|[\"'\\]", "", code + " " + re.sub(r"\\[nrt]", " ", code))
    for name, what in _GUARDED:
        named = re.search(rf"\b{name}\b", text, re.IGNORECASE)
        if named and (found := re.search(what, text[named.end() :])):
            return f"{name} {found.group()}".strip()
    file = _PAGE_FILE.search(text) or _access_file(text)
    return file.group() if file else None


def _leaves_the_account(words: list[str]) -> bool:
    """Whether `words`, those before a program or of a command that sets
    variables, give what comes after them another CLAUDE_CONFIG_DIR."""
    own, clears = access.env_config_dir(), False
    if sys.platform == "win32":  # platform: Windows takes a variable's name in any letters
        words = [re.sub(_ACCOUNT_FOLDER, _ACCOUNT_FOLDER, word, flags=re.IGNORECASE) for word in words]
    for word in words:
        name, equals, value = word.partition("=")
        if equals and name.rstrip("+") == _ACCOUNT_FOLDER and not (
                own and value and LIVE not in value and name == _ACCOUNT_FOLDER and "-n" not in words
                and not _elsewhere(value, own) and access.same_folder(Path(os.path.expanduser(value)), own)):
            return True
        if _program(word) in ("sudo", "doas", "su") or (clears and _LEAVES_IT.fullmatch(word)):
            return True
        clears = clears or word in _SETS_VARIABLES or _program(word) == "env"
    return False


def _this_machine() -> str:
    """How Windows names this machine in a path to one of its drives, as one more choice of a pattern."""
    if sys.platform != "win32":
        return ""
    import socket

    return rf"|{re.escape(socket.gethostname()[:15])}[\w.-]*(?=/+[A-Za-z]\$)"


def _from(start: str, path: str) -> str:
    """Where `path` leads from the folder `start`, LIVE when the guard can't
    place it. One that starts with a variable may be a full path already."""
    if path[:1] == LIVE and not path.partition("/")[0].strip(LIVE):
        return path
    # platform: `\\?\UNC\host\x`, `//localhost/C$/x`, `\\?\C:\x`, `///c/x` and what follows `file:` open what the plain path does
    path = re.sub(r"(?i)^//+[?.]/+UNC/+", "//", _slashed(path))
    if path[:2] == "//":
        path = re.sub(rf"(?i)^//+(?:localhost|127\.0\.0\.1{_this_machine()})(?=/)", "", path)
    path = re.sub(r"^(?://+[?.])?/+([A-Za-z])[:$](?=/|$)", r"\1:", path)
    path = re.sub(r"^/(?!/[^/]).*", lambda whole: posixpath.normpath(whole[0]), path, flags=re.DOTALL)
    if sys.platform == "win32":  # platform: `\x` is on the drive one stands on; Git Bash has its drives at /c and /proc/cygdrive/c
        path = re.sub(r"^/proc(?=/cygdrive/)", "", path)
        path = re.sub(r"^/(?!/|(?:[A-Za-z]|cygdrive|proc)(?:/|$))", lambda _: f"{_slashed(PureWindowsPath(start).drive)}/", path)
    place = _place_quietly(Path(start), path)
    return place.as_posix() if place else LIVE


def _starts(args: list[str]) -> int:
    """Where the program stands. The word after an option of what starts it may be that option's value (`sudo -u me`), unless
    it is a program that this rule knows: `xargs -I{} rg`."""
    at = shellread.program_at(args)
    known = _OPENS_FOLDERS | _ONLY_SHOWS | _ONLY_NAMES | {"find", "git", "rgrep"}
    return next((i for i in range(1, at) if args[i - 1][:1] == "-" and _program(args[i]) in known), at)


def _reaches(call: Call, vault: Path | None, led: list[str]) -> str | None:
    """Why `call` is refused for what it reaches of the vault, else None. `led`: where a variable leads git."""
    at = _starts(call.args)
    name, rest = _program("".join(call.args[at : at + 1])), call.args[at + 1 :]
    folders = [_folders([Pipeline([call.command])], stand) for stand in call.stands]
    starts = [place.as_posix() for each in folders for place in each.known]
    return (_in_its_words(call, at, name, starts, vault) or _in_its_code(call, at, starts, vault)
            or (vault and (not (lists := _only_lists(call, name, rest)) and _from_above(call, name, rest, starts, vault)
                           or _below(name, rest, call.piped, starts, vault, lists) or (name == "git" and _by_git(call, at, led, vault))
                           or (name == "find" and _by_find(call, rest, [*starts, *(LIVE for each in folders if each.unknown)], vault)))) or None)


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


def _only_lists(call: Call, name: str, rest: list[str]) -> bool:
    """Whether a program shows names alone, which nothing that may open what it names is given. `_by_find` judges `find`."""
    return name == "find" or name in _PRINTS_NO_PATH or name in _ONLY_NAMES and not call.given and not (name == "fd" and any(re.match(r"-[HIusigalLp01qF]*[xX]|--exec", word) for word in rest))


def _who_opens(call: Call, name: str, rest: list[str]) -> tuple[str, list[str]]:
    """The program that opens the folders of a call and what it is given of this machine: what `python -m` or `npx` starts,
    and of a container only what is copied or mounted, since its other paths are its own."""
    if "-m" in call.args[1:] and _PYTHON.fullmatch(_program(call.args[at := call.args.index("-m") - 1])):
        return "".join(call.args[at + 2 : at + 3]), call.args[at + 3 :]
    if name in ("npx", "bunx", "pnpx"):
        rest = [*dropwhile(lambda word: word[:1] == "-", rest), ""]
        return _program(rest[0]), rest[1:]
    if name in ("docker", "podman", "kubectl"):
        does = next((word for word in rest if word[:1] != "-" and word != "compose"), "")
        if does in ("cp", "build"):
            return "cp" if does == "cp" else "tar", rest[rest.index(does) + 1 :]
        return "mount", [word for before, word in zip(["", *rest], rest, strict=False)
                         if before in ("-v", "--volume", "--mount") or re.match(r"-v.|--(?:volume|mount)=", word)]
    return name, rest


def _takes_in_all(name: str, rest: list[str]) -> bool:
    """Whether a program, told so by an option or not, reads or moves all that is in a folder."""
    return name in _OPENS_FOLDERS or name in _ONLY_SHOWS | {"ls", "rgrep", "tree"} and any(_READS_ALL.fullmatch(f"{name} {word}") for word in rest)


def _from_above(call: Call, name: str, rest: list[str], starts: list[str], vault: Path) -> str | None:
    """`_FROM_ABOVE` when a word gives a program a folder that holds the vault and that it opens, or by its globs what is in
    the vault. The place where a copy goes may hold it. A word of a search or a filter is one path or none."""
    if any(map(_ERUDITION.fullmatch, call.args[: len(call.args) - len(rest)])):
        return None
    name, rest = _who_opens(call, name, rest)
    words = [word for before, word in zip(["", *rest], rest, strict=False) if before not in _FOLDER_OPTIONS and not re.match(r"\w+=", word)
             and not (name in _SEARCHES and re.fullmatch(r"-\w*e|--regexp", before))]
    if name in _ONLY_SHOWS | _SEARCHES:
        paths = [word for word in words if word[:1] != "-"][_pattern_first(name, rest) :]
    else:
        given = [word for word in words if word[:1] != "-"]
        goal = given[-1] if name in _TO_THE_LAST and given[1:] and not any(_NAMES_ITS_GOAL.fullmatch(f"{name} {word}") for word in rest) else None
        paths = [path for word in words if word is not goal for path in (_paths_in(word) if _PLAIN_WORD.fullmatch(word) else [word])
                 if path not in ("/", "~") or word[0] == path or path == "~" and word[:2] == "--"]
    opens = _takes_in_all(name, rest) or name == "git" and not {"clone", "--no-index"}.isdisjoint(rest) or not {"d", "r"}.isdisjoint(call.given)
    paths += [way for word in paths for way in _filled(word, call.loop)]
    return next((_FROM_ABOVE for word in paths for path in _spread(word) if 0 < len(path) < _LONGEST_PATH and name != "for" and (
        not _UNSURE.search(path) or _STARTS_A_PATH.match(_slashed(path))) for start in starts if _holds_it(_from(start, path), vault, opens)), None)


def _in_its_code(call: Call, at: int, starts: list[str], vault: Path | None) -> str | None:
    """What the code given to an interpreter that is no shell names."""
    programs = map(_program, call.args[: at + 1])
    if not _starts_python(call.args) and not any(_INTERPRETER.fullmatch(name) and not shellread.TAKES_CODE.fullmatch(name) for name in programs):
        return None
    return next((what for part in _FRAGMENT.split(call.raw) if _OF_THE_PAGE.search(part)
                 and (what := _reached(part, [start for start in starts if LIVE not in start], vault))), None)


def _below(name: str, rest: list[str], piped: bool, starts: list[str], vault: Path, lists: bool = False) -> str | None:
    """What a program that reads all below its folder names, unless a word says where else it looks. One that only `lists`
    it may stand above the vault."""
    if not (name in ("rg", "ag", "ack", "fd") and not piped
            or any(_READS_ALL.fullmatch(f"{name} {word}") for word in rest or [""])):
        return None
    if any(_on_disk(os.path.lexists, _from(start, word)) for word in _looks_in(name, rest) for start in starts):
        return None
    return next((what for start in starts if (what := _names(start, vault) or (
        _FROM_ABOVE if not lists and _takes_in_all(name, rest) and _holds_it(start, vault) else None))), None)


def _by_git(call: Call, at: int, led: list[str], vault: Path) -> str | None:
    """Why git is refused for the lines it prints of what the vault's repo keeps, judged by what `_printed` says as any other
    path is. Of another repo, one in the vault too, it prints none of them."""
    git = read_git(_put_in(call.args[:at], call.args[at + 1 :]), None)
    if not _prints_lines(git):
        return None
    places = [*call.stands]
    for move in (value for option, value in git.options if option == "-C"):
        places = [_from(place, way) for place in places for way in (move, *_filled(move, call.loop))]
    if git.sub == "grep" and "--no-index" in git.rest:
        return _below("rg", git.rest, False, places, vault)
    places += [_from(place, way) for place in places for way in (*led, *(value for option, value in git.options if option in _UNPLACEABLE))]
    own = _parts(_repo_of(asked(os.path.realpath, vault)) or "")
    for place in (re.sub(r"/\.git(?:/.*)?\Z", "", place) for place in places if LIVE not in place):
        top = place if _UNSURE.search(place) else _repo_of(place) or ""
        if top and len(parts := _placed(top)) >= len(own) and all(map(_fits, parts, own)):
            for path in _printed(git, place, top):
                if found := _names(path, vault) or (_FROM_ABOVE if _holds_it(path, vault) else None):
                    return found
    return None


def _put_in(before: list[str], words: list[str]) -> list[str]:
    """The words of a program, LIVE for what `xargs`, when it stands `before` it, puts in: for its mark, else behind them. The usual
    mark is no path wherever it stands: `xargs -I{} sh -c 'git show {}'`."""
    mark = next((found[1] or after for word, after in pairwise([*before, ""]) if (found := re.fullmatch(r"-\w*?I(.*)", word))), "{}")
    put = [word.replace(mark, LIVE) for word in words]
    return put if put != words or "xargs" not in map(_program, before) else [*words, LIVE]


def _repo_of(folder: str) -> str | None:
    """The top folder of the repo that `folder` is in."""
    top = _top(Path(_on_disk(os.path.realpath, folder)), set())
    return top.as_posix() if top else None


def _prints_lines(git: GitCall) -> bool:
    """Whether a command of git prints lines of the files that it keeps, told by its options."""
    options, asked_by = ["", *takewhile("--".__ne__, git.rest)], _PRINTS_LINES.get(" ".join([git.sub or "", *git.rest[:1]]), _PRINTS_LINES.get(git.sub or ""))
    if git.sub in ("diff", "show") and any(map(_NO_LINES.fullmatch, options)):
        asked_by = _PATCH
    return asked_by is not None and any(re.fullmatch(asked_by, option) for option in options)


def _printed(git: GitCall, place: str, top: str) -> list[str]:
    """The paths whose files git prints lines of: those that its words name, else all below `place`, where it stands, for a
    search or an archive, and for any other command the whole repo at `top`."""
    at = git.rest.index("--") if "--" in git.rest else len(git.rest)
    before = _looks_in("grep", git.rest[:at]) if git.sub == "grep" else git.rest[:at]
    words = [word for option, word in zip(["", *before], before, strict=False)
             if word[:1] != "-" and word != "blob" and not _GIT_TAKES_A_WORD.fullmatch(option)]
    named = [word for word in (*(word for word in words if git.sub in ("annotate", "blame") or _GLOB.search(word) or _on_disk(os.path.lexists, _from(place, word))), *git.rest[at + 1 :],
                               *(word.rpartition(":")[2] for word in before if git.sub == "log" and re.match(r"-L.*:", word)))
             if not re.match(r":(?:[!^]|\(exclude)", word)]
    kept = [word.partition(":")[2] for word in words if git.sub in ("archive", "cat-file", "diff", "grep", "show") and re.match(r"[^:]*:(?![/!^(])", word)]
    if named:
        return [top if word[:1] in (":", LIVE) else _from(place, word) for word in named]
    if kept and len(kept) == len(words):
        return [_from(top, f"./{path}") for path in kept]
    return [place if git.sub in ("archive", "grep") else top]


def _by_find(call: Call, rest: list[str], stands: list[str], vault: Path) -> str | None:
    """Whether `find` hands on the page's folder or a file of it: to a program it starts or, when what it prints is
    given to one that may open it, by listing it. From a folder nobody knows, only when a pattern asks for `.erudition`.
    Then whether it hands on what is in the vault, or a folder that holds it, to a program that shows what is in it."""
    starts, tests, limits = _read_find(rest, (lambda words: True) if call.given else bool)
    if not any(_HANDS_ON.fullmatch(word) for word, _ in tests):
        return None
    root = _slashed(asked(os.path.realpath, vault)).split("/")
    page, deep = [*root, ".erudition"], len(root)
    by_name = any(_FIND_BY_NAME.fullmatch(word) and ".erudition" in folded(_glob(value)) for word, value in tests)
    ways = dict.fromkeys(way for word in starts or ["."] for start in _spread(word) for way in _on_the_way(start, stands, page))
    if any((is_known or by_name) and _hands_on(tests, limits, start, at, page, _PAGE_FILES, deep + 1, deep + 1) and (
            is_known or not _hands_on(tests, limits, start, at, [*root, ".another"], _PAGE_FILES, deep + 1, deep + 1)) for start, at, is_known in ways):
        return _HOLD_LOGINS
    froms = [start for word in starts or ["."] for way in (word, *_filled(word, call.loop)) for start in _spread(way)]
    known = {(start, at) for word in froms for start, at, is_known in _on_the_way(word, stands, root) if is_known}
    if any(_holds_it(place := _from(stand, _from_home(word)), vault) and len(_placed(place)) > len(_parts("/".join(root))) for word in froms for stand in stands):
        known.add((LIVE, deep + 1))
    for kind, name, first, folders in (("f", LIVE, deep + 1, deep), ("d", LIVE, 0, deep + 2), ("r", LIVE * 2, deep, deep + 2)) if known else ():
        def shows(words: list[str], kind: str = kind) -> bool:
            return kind in call.given or kind in _shown_by(words, call.command.scripts)

        _, tests, limits = _read_find(rest, shows)
        if any(_HANDS_ON.fullmatch(word) for word, _ in tests) and any(
                _hands_on(tests, {**limits, "-mindepth": min(limits["-mindepth"], deep + 2 - at)}, start, at, [*root, name], (LIVE * 2,), first, folders)
                for start, at in known):
            return _FROM_ABOVE + _LEFT_OUT.format(root[-1])
    return None


def _read_find(rest: list[str], hands: Callable[[list[str]], bool] = bool) -> tuple[list[str], list[tuple[str, str]], dict[str, int]]:
    """Where `find` looks, its tests in order, each with its value, and its limits, which hold wherever they stand. `hands`
    says whether to start a program with these words is to hand a file on, and with none, whether to list it is."""
    at, starts, tests, limits = 0, [], [], {"-mindepth": 0, "-maxdepth": _LONGEST_PATH}
    while _FIND_OPTIONS.fullmatch(option := "".join(rest[at : at + 1])):
        tests += [("-depth", "")] if "d" in option else []
        starts += rest[at + 1 : at + 2] if option[-1] == "f" else []
        at += 2 if option[-1] in "Df" else 1
    starts += (more := list(takewhile(lambda word: word[:1] not in ("-", "(", ")", "!", ","), rest[at:])))
    at += len(more)
    given = hands([])
    while at < len(rest):
        word, value = _SAME_IN_FIND.get(rest[at], rest[at]), "".join(rest[at + 1 : at + 2])
        at += 1
        if word in ("-exec", "-ok"):
            end = next((i for i in range(at, len(rest)) if rest[i] == ";" or rest[i - 1 : i + 1] == ["{}", "+"]), len(rest))
            word = word if hands(rest[at:end]) else "-true" if rest[end : end + 1] == ["+"] else "-may"
            value, at = "".join(rest[end : end + 1]), end + 1
        elif _FIND_TAKES.fullmatch(f"{word} {value}"):
            at += 1
        else:
            word, value = "-depth" if word == "-delete" and not hands(["rm"]) else word, ""
        value = re.sub(rf"(?<={LIVE})/[^{LIVE}]*", lambda way: posixpath.normpath(way[0]) if "/.." in way[0] else way[0], _from_home(value))
        limits.update({word: int(value)} if word in limits and value.isdecimal() else {})
        tests.append(("-exec", "+") if given and _LISTS.fullmatch(word) else (word, value))
    if given and not any(_HANDS_ON.fullmatch(word) for word, _ in tests):
        tests = [("(", ""), *tests, (")", ""), ("-exec", "+")]
    if not {("-depth", ""), ("-delete", "")}.isdisjoint(tests):
        tests = [("-true" if word == "-prune" else word, value) for word, value in tests]
    return starts, tests, limits


def _from_home(word: str) -> str:
    """`word` as a shell gives it to a program when it starts with `~`."""
    if word[:1] != "~":
        return word
    spelled = _slashed(asked(os.path.expanduser, word))
    # platform: Git Bash spells the home folder /c/Users/me
    return re.sub(r"^([A-Za-z]):", lambda drive: f"/{drive[1].lower()}", spelled) if sys.platform == "win32" else spelled


def _spread(word: str) -> list[str]:
    """The words that a shell makes of the brace lists in `word`; with more than a few lists, one that nobody knows."""
    held = _BRACES.search(word)
    if held is None or word.count("{") > _MOST_LISTS:
        return [_BRACES.sub(LIVE, word)]
    listed = held.group()[1:-1].split(",") if "," in held.group() else ["*"]
    return [each for one in listed for each in _spread(word[: held.start()] + one + word[held.end() :])]


def _on_the_way(start: str, stands: list[str], page: list[str]) -> Iterator[tuple[str, int, bool]]:
    """Each place on the way to `page` where `find` may start: how `find` spells it ("" as `page` does), how many parts of
    `page` lead there, and whether that is known. From a folder nobody knows it may be any, and `$d/..` as well `x/..`."""
    spelled = _slashed(_from_home(start))
    if LIVE in spelled and (one_name := posixpath.normpath(spelled)) != spelled:
        yield from _on_the_way(one_name, stands, page)
    unsure = _UNSURE.search(spelled)
    if climbs := unsure is not None and LIVE not in spelled and "/.." in spelled[unsure.start() :]:
        unsure = _UNSURE.search(spelled := posixpath.normpath(spelled))
    cut = spelled.rfind("/", 0, unsure.start()) + 1 if unsure else len(spelled)
    names, below = [folded(part) for part in page], _parts(spelled[cut:])
    for place in dict.fromkeys(_from(stand, spelled[:cut] or ".") for stand in stands):
        if LIVE in place + spelled:
            yield from (("" if LIVE in spelled else spelled, at, False) for at in range(1, len(page) + 1))
            continue
        above = folded(_slashed(_on_disk(os.path.realpath, place))).rstrip("/").split("/")
        at = len(above) + len(below)
        if at <= len(page) and above == names[: len(above)] and all(map(_fits, below, names[len(above) :])):
            found = iter(page[len(above) : at])
            yield f"{LIVE}/.." if climbs else spelled[:cut] + re.sub(
                r"[^/]+", lambda part: "." if part[0] == "." else next(found), spelled[cut:]), at, True  # noqa: B023


def _hands_on(tests: list[tuple[str, str]], limits: dict[str, int], start: str, at: int, page: list[str], last: tuple[str, ...], first: int, folders: int) -> bool:
    """Whether `find` may hand on what the parts of `page` lead to, or a file of `last` in it, from the part `first` on, when
    `start` spells the first `at` of them. Each folder on the way is tested too, and may be passed over with all below it.
    Behind so many `folders` it is files that are tested."""
    way = list(accumulate([start or "/".join(page[:at]) or "/", *page[at:]], lambda above, name: f"{above.removesuffix('/')}/{name}"))
    for depth, paths in enumerate([*([path] for path in way), [f"{way[-1].removesuffix('/')}/{file}" for file in last]]):
        ends = [end for path in paths for end in _ends(tests, path, "d" if at + depth <= folders else "f")] if depth >= limits["-mindepth"] else []
        if at + depth >= first and any(handed for _, _, handed in ends):
            return True
        if depth >= limits["-maxdepth"] or (ends and all(over for _, over, _ in ends)):
            break
    return False


def _ends(tests: list[tuple[str, str]], path: str, kind: str) -> set[_End]:
    """Every way the tests may end for one file: whether they hold (None: decided before an `-o`, so the rest isn't asked),
    whether `find` passes over what is below it, and whether it hands the file on."""
    ends: set[_End] = {(True, False, False)}
    around: list[tuple[set[_End], bool]] = []
    negated = False
    for word, value in tests:
        others = {end for end in ends if not end[0]}
        if word == "!":
            negated = not negated
        elif word in ("-o", ","):
            ends = {(word == "," or holds is False or None, over, handed) for holds, over, handed in ends}
        elif word == "(":
            around.append((others, negated))
            ends, negated = ends - others, False
        elif word == ")" and around:
            others, negated = around.pop()
            ends, negated = others | {((holds is not False) != negated, over, handed) for holds, over, handed in ends}, False
        elif word != "-a":
            says = _holds(word, value, path, kind) if len(others) < len(ends) else ()
            ends = others | {(holds != negated, over or word == "-prune", handed or bool(_HANDS_ON.fullmatch(word)))
                             for _, over, handed in ends - others for holds in says}
            negated = False
    return ends


def _holds(word: str, value: str, path: str, kind: str) -> set[bool]:
    """What a test of `find` may say of one file: both, for one the guard doesn't know."""
    if _FIND_BY_NAME.fullmatch(word):
        return _like(value, path if "path" in word or "whole" in word else path.rstrip("/").rpartition("/")[2] or "/", word[1] == "i")
    if word == "-type":
        return {kind in value, kind in value or LIVE in value}
    said = f"{word} {value}".rstrip()
    return {False} if _NEVER.fullmatch(said) else {True} if _ALWAYS.fullmatch(said) else {True, False}


def _like(pattern: str, name: str, any_case: bool) -> set[bool]:
    """Whether a pattern of `find` fits `name`. Both, when only the letter case differs, which the disk may spell otherwise
    than the command, or a part of either can't be read. A name that ends in LIVE is anything in the vault, deeper than
    right below it with two: a file that is spelled out is one that may be read, there as by its path."""
    glob = _glob(pattern)
    shown = _slashed(glob.replace(LIVE, "*"))
    if name[-1:] == LIVE and LIVE not in glob:
        known, head = folded(name.rstrip(LIVE)), folded(_GLOB.split(shown)[0])
        if not (known.startswith(head) or head.startswith(known)) or head == folded(shown) and (known or name == LIVE or shown in (".", "..")):
            return {False}
        if shown[-1:] == "*" and fnmatchcase(known if any_case else name.rstrip(LIVE), folded(shown) if any_case else shown):
            return {True}
    fits = {fnmatchcase(folded(name), folded(shown))}
    fits = fits if any_case else {fnmatchcase(name, shown)} | (fits & {True})
    return {True, False} if LIVE in name or (LIVE in glob and True in fits) else fits


def _glob(pattern: str) -> str:
    """A pattern of `find` as `fnmatch` writes it, LIVE for what it can't."""
    pattern = pattern if len(pattern) < _LONGEST_PATTERN else pattern[:_LONGEST_PATTERN] + LIVE
    return _ESCAPED.sub(lambda found: "[!" if found[0] == "[^" else f"[{found[1]}]" if found[1] in ("*", "?", "[") else found[1],
                        _ODD_CLASS.sub(LIVE, pattern))


def _pattern_first(name: str, rest: list[str]) -> bool:
    """Whether the first word after a search's options is its pattern."""
    return name in _SEARCHES and (name == "fd" or not any(map(_GIVES_A_PATTERN.fullmatch, rest)))


def _looks_in(name: str, rest: list[str]) -> list[str]:
    """The words that may say where a program looks: no option, no value of
    one and no pattern. An option taken for one with a value adds a refusal."""
    if name == "find":
        return _read_find(rest)[0]
    words = [word for before, word in zip(["", *rest], rest, strict=False) if word[:1] != "-" and not (
        name in _SEARCHES and _TAKES_A_VALUE.fullmatch(f"{name} {before}"))]
    return words[1:] if _pattern_first(name, rest) else words


def _reached(path: str, starts: list[str], vault: Path | None) -> str | None:
    """What `path` names from one of `starts`. A relative glob names the vault
    only as `*` or `*/…`: `.[]` or `v1.*` is a word more often than a path."""
    for start in starts if 0 < len(path) < _LONGEST_PATH else []:
        found = _names(_from(start, path), vault) if len(start) < _LONGEST_PATH else None
        if found and (found != _AS_A_WHOLE or not _UNSURE.search(path) or _STARTS_A_PATH.match(_slashed(path))):
            return found
    return None


def _names(path: str, vault: Path | None) -> str | None:
    """What `path` names, its globs and LIVE standing for anything: the page's
    files or their folder, an access file, the vault or a glob right below it."""
    parts, root = _placed(path), _parts(asked(os.path.realpath, vault)) if vault else []
    anywhere = next((i for i, part in enumerate(parts) if LIVE in part or part == "**"), len(parts))
    for i in range(anywhere + 1, len(parts)):
        if parts[i][:2] in (".e", "sy") and (found := _the_vaults(parts[i:])):
            return found
    if not root or len(parts) < len(root) or not all(map(_fits, parts, root)):
        return None
    spelled, below = all(part.strip(f"*?{LIVE}") for part in parts[: len(root)]), parts[len(root) :]
    if below and (spelled or not _UNSURE.match(below[0])) and (found := _the_vaults(below)):
        return found
    return _AS_A_WHOLE if spelled and (not below or _UNSURE.search(below[0])) else None


def _holds_it(path: str, vault: Path, opens: bool = True) -> bool:
    """Whether `path` is a folder that holds the vault, for a program that `opens` folders, or a glob that reaches into the
    vault from above it."""
    parts, root = _placed(path), _parts(asked(os.path.realpath, vault))
    parts = parts[: parts.index("**")] if (anywhere := "**" in parts) else parts
    return LIVE not in path and all(map(_fits, parts, root)) and (
        opens or anywhere if len(parts) <= len(root) else bool(_UNSURE.search(parts[len(root)])))


def _placed(path: str) -> list[str]:
    """The parts of a path, its links followed as far as it holds no glob and nothing that only the shell knows."""
    unsure = _UNSURE.search(path)
    cut = path.rfind("/", 0, unsure.start()) + 1 if unsure else len(path)
    return [*(_parts(_on_disk(os.path.realpath, path[:cut])) if cut else []), *_parts(path[cut:])]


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
    return not hidden and fnmatchcase(name, _glob(pattern).replace(LIVE, "*"))


def _paths_in(word: str) -> list[str]:
    """Each path that `word` may hold, a brace list in it unknown: all of it,
    what is glued to an option and, in a word without blanks, its parts. A
    URL of a file also as its percent signs read."""
    parts = [] if _SPACE.search(word) else [re.sub(r"[{}]", "", part) for part in _FRAGMENT.split(word)]
    glued = [word[2:], *_GLUED.findall(word)] if word[:1] == "-" else []
    read: list[str] = []
    if "%" in word and "file:" in word.lower():
        from urllib.parse import unquote

        read = _FRAGMENT.split(unquote(word))
    return list(dict.fromkeys([_BRACES.sub(LIVE, word[:_LONGEST_PATH]), *glued, *parts, *read]))


@record(frozen=True)
class Call:
    """One `git` or `gh` word of a command (`program` "git" or "gh") with the
    words after it, or a whole segment (`program` ""). `here` is the folder
    it runs in as far as the guard can follow, else None; a segment's is None
    once a `cd` word or `env -C` appears in it. `redirected`: a `GIT_*`
    variable moves the git dir or work tree. The reader's segments also say
    which folders they may stand in, whether their shell left the account and
    whether what they print is `given` to something that may open what it names
    (`_shown_by` says what that shows), and which words the loops around it go
    through."""

    program: str
    args: list[str]
    here: Path | None
    redirected: bool
    raw: str = ""
    command: shellread.Command = field(default_factory=shellread.Command)
    stands: tuple[str, ...] = ()
    piped: bool = False
    left: bool = False
    given: frozenset[str] = frozenset()
    loop: tuple[str, ...] = ()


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


def composed_calls(command: str, cwd: str | None, reader: ModuleType = shellread) -> Iterator[Call]:
    """`walk` over the reader's commands, `$` for what only the shell knows."""
    redirected = any(_GIT_ENV.search(word) for c in reader.commands(command) for word in c.words)
    for whole in reader.scripts(command):
        for call in _calls_of(whole, Path(cwd) if cwd and not redirected else None, (_slashed(cwd or LIVE),)):
            args, raw = [word.replace(LIVE, "$") for word in call.args], call.raw.replace(LIVE, "$")
            yield Call("", args, call.here, redirected, raw)
            for i, word in enumerate(args):
                if (name := _program(word)) in ("git", "gh"):
                    yield Call(name, args[i + 1 :], call.here, redirected, raw)


def _calls_of(script: shellread.Script, here: Path | None, stands: tuple[str, ...]) -> Iterator[Call]:
    """Its commands, told by the kind of script who read it: `psread`, whose own kind that is, isn't loaded for Bash."""
    return _calls(script.pipelines, here, stands) if type(script) is shellread.Script else _in_order(script, stands)


def _in_order(script: shellread.Script, stands: tuple[str, ...], left: bool = False,
              given: frozenset[str] = frozenset()) -> Generator[Call, None, tuple[str, ...]]:
    """As `_calls`, for PowerShell, where nothing takes a move back: after one, both folders count for all that follows
    but what `&&` joins to it. A command comes once for each folder it may run in. Gives those at the end."""
    sure = stands
    for pipeline, onward in zip(script.pipelines, _given_on(script.pipelines, given), strict=True):
        sure = sure if pipeline.joiner == "&&" else stands
        raw = pipeline.said()
        for at, (command, gives) in enumerate(zip(pipeline.commands, onward, strict=True)):
            args, places, is_left = command.args, sure, left or _leaves_the_account(command.args)
            for stand in sure:
                here = None if LIVE in stand else Path(stand)
                opens = pipeline.commands[at + 1 :] if args[:1] == ["ls"] else []
                yield Call("", args, here, False, raw, command, (stand,), at > 0, left, gives if not opens else frozenset(
                    "" for c in opens if not _SHOWS_NAMES.fullmatch("".join(c.args[:1]))))
                for inner in command.scripts:
                    if type(inner) is shellread.Script:
                        yield from _calls(inner.pipelines, here, (stand,), is_left, gives)
            for inner in command.scripts:
                if type(inner) is not shellread.Script:
                    places = yield from _in_order(inner, places, is_left, gives)
            if args[:1] == ["cd"]:
                target = next((word for word in args[1:] if word[:1] != "-"), "~")
                places = tuple(_from(stand, target) for stand in sure)
            stands = tuple(dict.fromkeys((*stands, *places)))
            stands = stands if len(stands) < _MOST_FOLDERS else (LIVE,)
            sure = places if places == sure or args[:1] == ["cd"] and not pipeline.commands[1:] else stands
    return stands


def _calls(pipelines: list[Pipeline], here: Path | None, stands: tuple[str, ...] = (LIVE,),
           left: bool = False, given: frozenset[str] = frozenset(), around: tuple[str, ...] = ()) -> Iterator[Call]:
    """Every command of a reading, each before those it runs in `$(…)` or hands to a shell. As in `walk`, a plain `cd`
    carries `here` only across `&&`. For `stands` a `cd` counts as done, unless it may not have run (after `||`, in a
    pipe) or its folder isn't there. `given`: what they print comes to a program that may open what it names.
    `around`: the words that loops around all of it go through."""
    moved, loops = False, [around]
    for pipeline, onward in zip(pipelines, _given_on(pipelines, given), strict=True):
        here = here if not moved or pipeline.joiner == "&&" else None
        raw = pipeline.said()
        for at, (command, gives) in enumerate(zip(pipeline.commands, onward, strict=True)):
            args, before = command.args, (here, stands)
            loops = _loops(loops, args)
            loop = tuple(chain(*loops))
            env = next((i for i, word in enumerate(args) if _program(word) == "env"), len(args))
            own = None if any(map(_TO_A_FOLDER.fullmatch, args[env + 1 :])) else here
            cd = next((i for i, word in enumerate(args) if word in _CD_WORDS or _program(word) == "git"), None)
            if cd is not None and args[cd] in _CD_WORDS:
                target = next((word for word in args[cd + 1 :] if word == "-" or word[:1] != "-"), "~")
                done = not (cd or command.grouped or pipeline.commands[1:] or pipeline.joiner in ("||", ")"))
                plain = done and args[0] in ("cd", "pushd") and args[1:] in ([], [target]) and not (
                    _GLOB.search(target) or target[:1] == "{")
                here = _place_quietly(here, target.replace(LIVE, "$"), stood_on=True) if plain and here and target != "-" else None
                moved, there = True, LIVE if target == "-" or args[cd] == "popd" else target
                places = {stand: _from(stand, there) for stand in stands}
                stay = (at for at, to in places.items() if not (done and (LIVE in to or _on_disk(os.path.isdir, to))))
                stands = tuple(dict.fromkeys((*stay, *places.values(), *(_from(stand, way) for stand in stands for way in _filled(there, loop)))))
            yield Call("", args, own, False, raw, command, before[1], at > 0, left, gives, loop)
            yield from _calls(command.inner, *before, left, _takes_on(command, gives, any(LIVE in word for word in command.words)), loop)
            for script in command.scripts:
                yield from _calls(script.pipelines, own, before[1], left or _leaves_the_account(args), gives)


def _filled(word: str, loop: tuple[str, ...]) -> list[str]:
    """What `word` may be when what only the shell knows of it is one of the words that a loop goes through."""
    return [word.replace(LIVE, way) for way in loop if len(word) + word.count(LIVE) * len(way) < _LONGEST_PATH] if LIVE in word else []


def _loops(loops: list[tuple[str, ...]], args: list[str]) -> list[tuple[str, ...]]:
    """The loops that a command stands in, each as the words that its `for` goes through."""
    first = next((word for word in args if word not in ("do", "then", "else", "{", "!", "time")), "")
    if first not in ("for", "while", "until", "select"):
        return loops[:-1] if first == "done" and loops[1:] else loops
    listed = args[args.index("in") + 1 :] if first == "for" and "in" in args else []
    return [*loops, tuple(way for word in listed for way in (word, *_filled(word, tuple(chain(*loops)))))[:_MOST_FOLDERS]]


def _given_on(pipelines: list[Pipeline], given: frozenset[str]) -> list[list[frozenset[str]]]:
    """For each command, whether what it prints comes to a program that may open what it names, and what that shows. What is
    printed in a group goes where the group's own output does: `{ …; } | xargs`."""
    around, told = [given], []
    for pipeline in reversed(pipelines):
        onward: list[frozenset[str]] = []
        for command, reader in zip(pipeline.commands[::-1], [None, *pipeline.commands[:0:-1]], strict=True):
            onward.append(_OPENED if command.feeds else _takes_on(reader, onward[-1]) if reader else around[-1])
            closes, opens = command.groups()
            around += onward[-1:] * closes
            del around[max(1, len(around) - opens) :]
        told.append(onward[::-1])
    return told[::-1]


def _takes_on(command: shellread.Command, gives: frozenset[str], in_words: bool = False) -> frozenset[str]:
    """Whether a list that `command` reads, or has `in_words`, comes to a program that may open what it names, and what is
    shown of that: by itself, or by those that it `gives` what it prints, when the names are in that."""
    at = shellread.program_at(command.args)
    name, rest = _program("".join(command.args[at : at + 1])), command.args[at + 1 :]
    opens = in_words or name not in _ONLY_SHOWS or command.groups()[1] or any(map(_OPENS_WHAT_IT_READS.search, command.args)) or (
        command.inner and name in ("awk", "sed"))
    options = [word for before, word in zip(["", *rest], takewhile("--".__ne__, rest), strict=False)
               if not _TAKES_A_VALUE.fullmatch(f"{name} {before}")]
    if name in ("[", "[[", "test"):
        return frozenset()
    gives = gives if gives and not any(_SAYS_NO_NAME.fullmatch(f"{name} {said}") for said in ("".join(rest), *options)) else frozenset()
    return _OPENED.union(gives, _shown_by(command.args, command.scripts) if "xargs" in map(_program, command.args[:at]) else ()) if opens else gives


_OPENED = frozenset([""])
"""That something may open what it is given the name of: all that is known of any program but one that `xargs` starts."""


def _shown_by(words: list[str], scripts: list[shellread.Script]) -> set[str]:
    """What the program that `words` start shows of what it is given the names of: `f` what files hold, `d` all that is in
    folders, `r` what git keeps of the repo that a folder is in. `scripts`: what a shell among them is told to run."""
    at, is_clear, _ = _program_behind(words)
    name, rest = _program("".join(words[at : at + 1])), words[at + 1 :]
    if name == "git":
        return {"f", "r"} if _prints_lines(read_git(rest, None)) else set()
    if shellread.TAKES_CODE.fullmatch(name):
        inside = [command for script in scripts for pipeline in script.walk() for command in pipeline.commands]
        reads = any(i not in command.written and not command.words[i].isdigit() for command in inside for i in command.redirects)
        return {"f", "d", "r"} if not all(script.pipelines for script in scripts or [shellread.Script([])]) else set("f" if reads else "").union(
            *(_shown_by(command.args, command.scripts) for command in inside))
    if is_clear and (not name or name in _SHOWS_NOTHING or name == "find" and set(_FIND_STARTS).isdisjoint(rest)):
        return set()
    return {"f", "d"} if name == "find" or _takes_in_all(name, rest) or any("/" in word and _GLOB.search(word) for word in rest) else {"f"}


@record(frozen=True)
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


@record(frozen=True)
class Taken:
    """What goes into a commit from the working tree: all of it, or what `paths` name, by their full path. `new` says how
    `git ls-files` lists the files in it that git doesn't follow yet; None when they stay out."""

    paths: tuple[str, ...] = ()
    new: tuple[str, ...] | None = ("--exclude-standard",)


@record(frozen=True)
class Commit:
    """A `git commit` of a command: the repo's top folder, what it takes from the working tree, and whether it holds what is
    staged beside that. A folder that the command itself makes a repo holds no `.git` yet."""

    top: Path
    taken: tuple[Taken, ...]
    staged: bool


def commits(command: str, cwd: str | None, reader: ModuleType) -> Iterator[Commit | None]:
    """Each commit that `command` makes, with what the command itself adds before it; None for one whose repo can't be told or
    isn't there yet."""
    elsewhere = any(_GIT_ENV.match(word) and "=" in word for c in reader.commands(command) for word in c.words)
    added: list[tuple[Path, Taken]] = []
    made: set[Path] = set()
    for call in (call for whole in reader.scripts(command) for call in _calls_of(whole, None, (_slashed(cwd or LIVE),))):
        words = [word.replace(LIVE, "$") for word in call.args]
        for at in (i for i, word in enumerate(words) if _program(word) == "git"):
            for stand in call.stands:
                git = read_git(words[at + 1 :], Path(stand))
                if git.sub is None or git.sub in _TAKES_NOTHING - {"init"}:
                    continue
                if elsewhere or git.repo is None or LIVE in git.repo.as_posix():
                    yield from [None] * (git.sub == "commit")
                    continue
                folder = Path(_on_disk(os.path.realpath, git.repo.as_posix()))
                if git.sub == "init":
                    _, words = _git_options(git.rest, "b", "", ("--initial-branch", "--template", "--separate-git-dir", "--object-format", "--ref-format"))
                    made.add(Path(_on_disk(os.path.realpath, _slashed(os.path.join(folder, *words[:1])))))
                    continue
                if (top := _top(folder, made)) is None or not _on_disk(os.path.isdir, top.as_posix()):
                    yield from [None] * (git.sub == "commit")
                elif git.sub == "commit":
                    yield _commit(git.rest, folder, top, tuple(taken for place, taken in added if place == top))
                elif "xargs" in words[:at] or git.sub not in ("add", "stage"):
                    added.append((top, Taken()))
                elif taken := _added(git.rest, folder):
                    added.append((top, taken))


def _top(folder: Path, made: set[Path]) -> Path | None:
    """The top folder of the repo that `folder` is in; those of `made` are to be one."""
    return next((place for place in (folder, *folder.parents) if place in made or _on_disk(os.path.lexists, (place / ".git").as_posix())), None)


def _added(rest: list[str], folder: Path) -> Taken | None:
    """What `git add` with the words `rest` takes in `folder`, None for nothing."""
    options, words = _git_options(rest, "", "", ("--chmod", "--pathspec-from-file"))
    if not {"n", "--dry-run"}.isdisjoint(options) or not (words or options):
        return None
    paths = _pathspecs(words, folder)
    if paths is None or not {"p", "i", "e", "--patch", "--interactive", "--edit", "--pathspec-from-file"}.isdisjoint(options):
        return Taken()
    if not {"u", "--update"}.isdisjoint(options):
        return Taken(paths, None)
    return Taken(paths, () if not {"f", "--force"}.isdisjoint(options) else ("--exclude-standard",))


def _commit(rest: list[str], folder: Path, top: Path, added: tuple[Taken, ...]) -> Commit:
    options, words = _git_options(rest, "mFCct", "Su", (
        "--message", "--file", "--reuse-message", "--reedit-message", "--fixup", "--squash", "--author", "--date", "--template",
        "--cleanup", "--trailer", "--pathspec-from-file"))
    if not {"a", "--all", "p", "--patch", "--interactive", "--pathspec-from-file"}.isdisjoint(options):
        return Commit(top, (*added, Taken((), None)), True)
    if not words:
        return Commit(top, added, True)
    paths = _pathspecs(words, folder)
    named = Taken() if paths is None else Taken(paths, ("--exclude-standard",) if added else None)
    return Commit(top, (*added, named), True) if paths is None or not {"i", "--include"}.isdisjoint(options) else Commit(top, (named,), False)


def _git_options(rest: list[str], given: str, glued: str, long: tuple[str, ...]) -> tuple[set[str], list[str]]:
    """The options among the words of a git command, by letter or long name, and its other words. Those of `given` and `long`
    are given a value, glued or as the next word; one of `glued` takes only what stands glued to it."""
    options, others, words = set[str](), list[str](), iter(rest)
    for word in words:
        if word == "--":
            others += words
        elif word[:2] == "--":
            name, has_value, _ = word.partition("=")
            options.add(name)
            if name in long and not has_value:
                next(words, None)
        elif word[:1] == "-" and word != "-":
            letters = "".join(takewhile(lambda letter: letter not in given + glued, word[1:]))
            options |= set(letters)
            if word[len(letters) + 1 :] and word[len(letters) + 1 :] in tuple(given):
                next(words, None)
        else:
            others.append(word)
    return options, others


def _pathspecs(words: list[str], folder: Path) -> tuple[str, ...] | None:
    """`words` that name files, as seen from anywhere; None when only the shell or git knows what one names."""
    found = [_PATHSPEC.fullmatch(_slashed(word)) for word in words]
    return None if None in found else tuple(_NOT * bool(each[1]) + _slashed(os.path.join(folder, each[2])) for each in found if each)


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
