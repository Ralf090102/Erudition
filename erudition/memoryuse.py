"""Which memories nearly repeat each other and which no session opened, for a
person to tidy (v21/15). No HTTP here."""

from __future__ import annotations

import contextlib
import datetime as dt
import functools
import hashlib
import itertools
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from stat import S_ISREG
from typing import Any

from erudition import access, changes, commands, lint, logline, memories, sessions, shellfiles, shellread, threadpage
from erudition.access import AccountView
from erudition.bootstrap import _remove_link
from erudition.config import EruditionConfig
from erudition.dailynote import WORKDIR, _retrying, make_sure_of, read_text, write_atomic
from erudition.interface import Interface
from erudition.manifest import folded
from erudition.memory_sync import claude_project_slug
from erudition.shellread import LIVE, Command, Pipeline
from erudition.vaultscan import Disk, Stamp

File = tuple[str, str]
"""A Markdown file a session opened: its name, folded, and its path as the
session named it."""

ALIKE = 60
FEW_WORDS = 12
DAYS = 60
WAIT = 0.5
ROUND = 60.0
READ_ON = 8
TRIES = 3
A_SECOND = 200
"""So many transcripts can be looked at again after a second."""
KEPT = "memory-keep"
KEEP = dt.timedelta(days=180)
_IN_USE = "another program holds a file of what is kept"
_NOT_WHOLE = "another program holds the file of a memory"
_KEPT_FILE = re.compile(r"([0-9a-f]{16}|[0-9a-f]{32})\.json")
_DAY = 86400
_USED = dt.timedelta(days=DAYS)
_AHEAD = dt.timedelta(minutes=1)
_WORD = re.compile(r"[^\W_]\w*(?:'[^\W_]\w*)*")
_UNSEEN = dict.fromkeys(map(ord, "\u00ad\u200c\u200d\u2060"))
"""The signs that join or part letters inside a word and are never seen."""


def _plain(text: str) -> str:
    """`text` in one Unicode form and one case."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).casefold()).translate(_UNSEEN)


def _words(text: str) -> list[str]:
    """Its words. A mark (a vowel sign, a point, an accent; category M)
    belongs to the word it stands in, and is none by itself."""
    plain = _plain(text).replace("’", "'").replace("_", " ")
    marks = {ord(char): "_" for char in set(plain) if unicodedata.category(char).startswith("M")}
    if not marks:
        return _WORD.findall(plain)
    return [plain[word.start():word.end()] for word in _WORD.finditer(plain.translate(marks))]


def _same_title(title: str) -> str:
    """What two titles share that read the same on the page."""
    return " ".join(re.split(r"[\s_-]+", _plain(title))).strip() or title


def _runs(text: str) -> frozenset[int]:
    """The runs of three words of a memory's text, each by its hash; none for
    a text of so few words that its title alone counts."""
    begins = lint.parse_frontmatter(text.removeprefix("\ufeff"))[1]
    words = _words("\n".join(text.split("\n")[begins:]))
    return frozenset(map(hash, zip(words, words[1:], words[2:], strict=False))) if len(words) >= FEW_WORDS else frozenset()


class _Together:
    """Numbers joined into groups."""

    def __init__(self, count: int):
        self.leads = list(range(count))

    def lead(self, one: int) -> int:
        while self.leads[one] != one:
            self.leads[one] = one = self.leads[self.leads[one]]
        return one

    def join(self, one: int, other: int) -> None:
        self.leads[self.lead(one)] = self.lead(other)

    def groups(self) -> list[list[int]]:
        found = defaultdict[int, list[int]](list)
        for one in range(len(self.leads)):
            found[self.lead(one)].append(one)
        return [group for group in found.values() if len(group) > 1]


def _alike(texts: Sequence[frozenset[int]], together: _Together) -> None:
    """Join the texts that have `ALIKE` percent of their runs in common.

    Not every pair is compared. Of two such texts of n runs and more, all but
    `ALIKE` percent of the n, plus one, can't be missing from the other: so
    they share one of that many of their rarest runs, and only the texts met
    there are compared. A run is a bit, the most frequent the lowest, and one
    that a single text has is none."""
    times = Counter(run for runs in texts for run in runs)
    bit = {run: at for at, (run, count) in enumerate(times.most_common()) if count > 1}
    bits, met = [0] * len(texts), defaultdict[int, list[int]](list)
    for one in sorted((at for at, runs in enumerate(texts) if runs), key=lambda at: len(texts[at])):
        size, shared = len(texts[one]), sorted((bit[run] for run in texts[one] if run in bit), reverse=True)
        rarest = shared[:max(len(shared) - (ALIKE * size + 99) // 100 + 1, 0)]
        if not rarest:
            continue
        held = bytearray(shared[0] // 8 + 1)
        for at in shared:
            held[at // 8] |= 1 << at % 8
        bits[one] = int.from_bytes(held, "little")
        for other in set[int]().union(*(met[at] for at in rarest)):
            both = (bits[one] & bits[other]).bit_count()
            if both * 100 >= ALIKE * (size + len(texts[other]) - both):
                together.join(one, other)
        for at in rarest:
            met[at].append(one)


def repeating(held: Sequence[memories.Held]) -> list[list[str]]:
    """The ids of the memories that nearly repeat each other, in groups, in
    the order of their titles."""
    held = sorted(held, key=lambda one: (one.title.casefold(), one.id))
    together, titled = _Together(len(held)), dict[str, int]()
    for at, one in enumerate(held):
        together.join(at, titled.setdefault(_same_title(one.title), at))
    _alike([_runs(one.text) for one in held], together)
    return [[held[at].id for at in group] for group in together.groups()]


def _turns_old(one: memories.Held) -> dt.datetime:
    """When the memory is `DAYS` days old, by its `created` (a day alone is
    over when it ends), or by its file's time without a readable one."""
    said = str(lint.parse_frontmatter(one.text.removeprefix("\ufeff"))[0].get("created"))
    with contextlib.suppress(ValueError, OverflowError, OSError):
        made = dt.datetime.combine(dt.date.fromisoformat(said), dt.time.max) if len(said) == 10 else dt.datetime.fromisoformat(said)
        return (made if made.tzinfo else made.astimezone()) + _USED
    return dt.datetime.fromisoformat(one.modified) + _USED


Named = tuple[str, str]
"""What a command named: a folder, and one file in it, or "" for whatever
lies there. In the folder `LIVE` stands for any steps nobody can tell,
`_BELOW` for any steps or none, `*` for anything within one, and `?` for a
character."""

_BELOW, _HERE = "\ue002", "."
_TAKEN = LIVE, ""
"""Named by a part that reads what only the run knows: it can be anything
that another part listed."""
_ANY = LIVE * 2
"""Beside the names that a part hands on: they can be others, too."""
_HOME = re.compile(r"\$(?:(?:env:)?(?:HOME|USERPROFILE)\b|\{(?:env:)?(?:HOME|USERPROFILE)\})|\bPath\.home\(\)|\bos\.homedir\(\)", re.IGNORECASE)
_PWD = re.compile(r"\$(?:PWD\b|\{PWD\}|\(pwd\))|`pwd`")
_UNTOLD = re.compile(rf"[{LIVE}$](?:\w+|\{{[^{{}}]*\}})?|%(?:s|\w+%)|\{{(?:[^{{}},]*|[^{{}}/]*/[^{{}}]*)\}}")
_BRACES = re.compile(rf"(?<![{LIVE}$])\{{([^{{}},]*,[^{{}}]*)\}}")
_SOME = re.compile(r"\[[^\[\]/]*\]|\{[^{}]*\}")
_WILD = re.compile(rf"[{LIVE}{_BELOW}*?]")
_NO_MEMORY = re.compile(r"\.(?!md$)[A-Za-z0-9]+$", re.IGNORECASE)
_GAPS = re.compile(r"[\s=,;()<>|&@]+")
_QUOTE = re.compile(r"['\"`]")
_SLASH = re.compile(r"[\\/]")
_IN_A_WORD = re.compile(r"[=@]|,(?![^{}]*\})|(?<![A-Za-z]):|(?<=[A-Za-z]{2}):")
_NOT_ITS_OWN = re.compile(rf"^(?:-\w(?=..)|\^)|[{LIVE}$]$")
"""The letter of an option before its value, and the ends of a pattern."""
_QUOTED = re.compile(r"'([^'\n]{1,400})'|\"([^\"\n]{1,400})\"|`([^`\n]{1,400})`")
_VARIABLE = re.compile(rf"[{LIVE}$]?\{{(\w+)\}}|[{LIVE}$](\w+)")
_SETS = re.compile(r"([A-Za-z_]\w*)(\+?)=(.*)", re.DOTALL)
_PLACE = re.compile(r"""(?:(?<=['"])|(?<![^\s=(:,]))(?:~|[A-Za-z]:)?[\\/](?![\\/])(?:(?:(?<=['"][\\/])|(?<=['"]~[\\/])|(?<=['"][A-Za-z]:[\\/]))[^'"\n*?$]+|[^\s'"*?$;|&()<>]+)""")
_COMPARES = re.compile(r"-[ic]?(?:(ne|not\w+)|eq|like|match|contains|in)", re.IGNORECASE)
"""How PowerShell compares names, with a group for one that leaves them out."""
_IN_A_PATTERN = re.compile(r"[\\/*?^$()|+\[\]]+")
_FROM_A_FILE = re.compile(r"dirname|\.parent\b|\.directory\b|split-path|\$\{\w+[%/]|\bxargs\b[^\n|;]{0,200}\s(?:-[IJi]|--replace)", re.IGNORECASE)
"""What gives the folder of a file or puts a name together, so that a file's
name stands for all."""

_VALUE = r"(?<![\w.)\]])[\w~](?:[\w.]|\((?:[^()\n]|\([^()\n]*\))*\)|\[[^\[\]\n]*\])*"
_JOINED_TO = re.compile(rf"""(?:'[^'\n]*'|"[^"\n]*"|`[^`\n]*`)|({_VALUE})(?=\s*(?:/\s*[a-z]{{0,2}}(['"`])|\+\s*[a-z]{{0,2}}(['"`])[\\/]))""")
_IN_A_JOIN = re.compile(r"\bjoin\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)")
_SEARCHED_FOR = re.compile(r"""(?<!\bglob)\.(?:r?glob|joinpath)\((?=\s*[a-z]{0,2}(['"`]))""")
_TWO_STRINGS = re.compile(r"""(['"`])\)*(?:\.\w+\(\))*\s*([/+])\s*[a-z]{0,2}\1""")
_KEEPS_A_PATH = re.compile(r"(?:\b(?:os|path|pathlib|fs)\.)*\.?\b(?:Path|PurePath|str|sorted|list|expanduser|expandvars|abspath|realpath|resolve|absolute|"
                           r"iterdir|listdir|scandir|readdirSync|mkdtemp)\(|\)")
_ONE_NAME = re.compile(r"""[\w.]*?(\w+)(?:\[['"]?([A-Za-z_]\w*)['"]?\]|\[\w*\])?""")
_SETS_IN_TEXT = re.compile(r"\s*(?:(?:export|const|let|var|my|local)\s+)?\$?([A-Za-z_]\w*)\s*(\+?)=(?!=)\s*(.{0,400}?)\s*")
# platform: on Windows a whole path begins at its drive, `C:\x` or Git Bash's `/c/x`, so nothing can stand before it.
_FROM_A_DRIVE = re.compile(r"[A-Za-z]:[\\/]|/[A-Za-z]/")
_EACH_IN_TEXT = re.compile(r"""\bfor\s*\(?\s*(?:(?:const|let|var)\s+)?(\w+)\s+(?:in|of)\s+((?:[^:'"\n]|'[^'\n]*'|"[^"\n]*"){0,400})""")
_MANY, _LONG, _MOST_FOLDERS, _MOST_PATHS = 100, 400, 20, 10_000

_TEMPORARY = "TMPDIR", "TMP", "TEMP", "tmp", "tmp_path", "tempfile"
"""Variables, and names in a script, that hold a folder for passing files."""
_ITS_OWN = "/tmp/a-folder-of-its-own"
"""What they hold: a place that no memories lie below, wherever they lie."""
_MOVES, _ENDS = frozenset(("cd", "pushd", "popd")), frozenset(("done", "fi", "esac", "}"))
_LISTS = frozenset("ls dir find fd tree stat du pwd echo printf basename dirname realpath readlink mkdir rmdir rm touch chmod date sleep tee".split())
_GIT_LISTS = frozenset("add branch checkout commit fetch init ls-files mv pull push restore rm stash status switch tag".split())
_RUNS_ANOTHER = frozenset(("-exec", "-execdir", "-ok", "-okdir", "-x", "-X", "--exec", "--exec-batch"))
_SEARCHES = frozenset(("grep", "egrep", "fgrep", "rg"))
_READERS = {**shellfiles._READERS, "wc": shellfiles._program(""), "sort": shellfiles._program("-k -t -o -S -T"),
            "uniq": shellfiles._program("-f -s -w"), "cut": shellfiles._program("-b -c -d -f"), "tr": shellfiles._program("", "")}
"""The programs that read the files they are given, or else what is fed to
them, and nothing beside."""


def named_by(ran: sessions.Ran, names: Collection[str]) -> set[Named]:
    """The folders called one of `names` (folded) that the command or the
    search may have opened something of. It has, when it holds such a name as
    a step of a path, whatever stands before it, unless each part of it only
    lists or the path is known to lie elsewhere. A file counts alone when it
    is spelled out; any other way to read there counts for the whole folder."""
    led = partial(_led, cwd=ran.cwd, names=frozenset(names))
    walk = _Walk(names, led(ran.cwd))
    if ran.tool == "Grep":
        path, glob = (one if isinstance(one := ran.given.get(key), str) else "" for key in ("path", "glob"))
        path = led(path)
        return walk.named([path or _HERE, *([f"{path or _HERE}/{glob}"] if glob else [])])
    command = ran.given.get("command")
    if not isinstance(command, str):
        return set()
    text = _PWD.sub(_HERE, _HOME.sub("~", re.sub(f"[{_BELOW}\0]", "?", command)))
    if ran.tool == "PowerShell":
        text = _PS_SCOPE.sub(r"\1", re.sub(r"`\n", " ", text.replace("\r\n", "\n")).replace("`", "").replace("\\", "/"))
    text = _PLACE.sub(lambda one: led(one[0]), text)
    if not walk.may_name(f"{walk.folders[0]}\n{text}"):
        return set()
    walk.may_stand_elsewhere = "||" in text or re.search(r"(?<![$<>\w])\(|\bif\b", text) is not None
    walk.in_powershell = ran.tool == "PowerShell"
    # platform: the `)` of a `case` would end the `$(` around it for `shellread`.
    pipelines = None if len(text) > shellfiles.LONGEST_COMMAND or re.search(r"\besac\b", text) else _in_powershell(text) if walk.in_powershell else shellread.read(text)
    try:
        if pipelines is None:
            walk.unknown([], [text])
        else:
            for part in (part for pipeline in pipelines for one in pipeline.walk() for part in one.commands):
                walk.set_in(part.words)
            walk.run(pipelines)
    except _TooMuchError:
        return {(f"{LIVE}/{name}", "") for name in names}
    return {(folder, "") for folder, _ in walk.opened()} if _FROM_A_FILE.search(text) else walk.opened()


@functools.lru_cache(maxsize=4096)
def _led(path: str, cwd: str, names: frozenset[str]) -> str:
    """`path`; with a link of another name to such a folder, the folder in
    its place, and `?` for each sign that a shell would read."""
    whole = path.rstrip("\\/")
    for ends in (len(whole), max(map(whole.rfind, "\\/"))):
        if _is_link(place := Path(_whole(path[:ends], cwd))) and folded((leads_to := Path(os.path.realpath(place))).name) in names:
            return re.sub(r"[^\w/:.-]", "?", leads_to.as_posix()) + path[ends:]
    return path


def _is_untold(named: Named) -> bool:
    """Whether it can be all of any memory folder."""
    return named[0].startswith(LIVE) and named[0].count("/") == 1 and not named[1]


class _TooMuchError(Exception):
    """A command that names more paths than anybody would wait for."""


class _Walk:
    """One command, part by part. What a part named counts at once when the
    part `read` it. What it only listed or set (`listed`) counts when another
    part takes a name from a variable, and what it left in a file or gave to
    the programs after it (`left`) when one of those runs. `values` are all
    that the command gives each of its variables."""

    def __init__(self, names: Collection[str], cwd: str):
        self.names, self.folders = names, [cwd or LIVE]
        self.called = "|".join(map(re.escape, names))
        self.read, self.listed, self.left = set[Named](), set[Named](), set[Named]()
        self.values = {name: [_ITS_OWN] for name in _TEMPORARY}
        self.may_stand_elsewhere = self.in_powershell = self.runs = False
        self.paths = 0

    def opened(self) -> set[Named]:
        return (self.read | (self.listed if _TAKEN in self.read else set()) | (self.left if self.runs else set())) - {_TAKEN}

    def run(self, pipelines: list[Pipeline], fed: Sequence[str] = ()) -> None:
        """`fed` are the words of the parts that hand names on to the block
        of PowerShell in which the pipelines stand."""
        nested = {id(inner) for pipeline in pipelines for part in pipeline.commands for inner in part.inner}
        piped = list[str]()
        for pipeline in (one for one in pipelines if id(one) not in nested):
            for part in pipeline.commands:
                before = list(self.folders)
                self.run(part.inner, [*fed, *piped] if self.in_powershell else ())
                self.folders = list(dict.fromkeys((*before, *self.folders))) if self.in_powershell else before
                self._part(part, piped, fed)
            if pipeline.commands[-1].words:
                piped = []

    def _part(self, part: Command, piped: list[str], fed: Sequence[str]) -> None:
        """`piped` are the words that the parts before it hand on to it, and
        `_ANY` when nobody can tell which; it adds its own. `fed` as in `run`."""
        self.set_in(part.words)
        words = [way for at, word in enumerate(part.words) if at not in part.written for way in self._filled(word)]
        if {"find", "fd"} & set(words):
            words = [piece for word in words for piece in dict.fromkeys((word, *word.split("*"))) if piece]
        self.read |= self.named(way for at in part.written for way in self._filled(part.words[at]))
        begins = next((word for word in words if word not in commands._SHELL_WORDS and not _SETS.fullmatch(word)), "")
        program = commands._from_program(words)
        name = _SLASH.split(program[0] if program else begins)[-1].removesuffix(".exe")
        only_lists = name in _LISTS and not _RUNS_ANOTHER & set(program) or name == "git" and _GIT_LISTS & set(shellfiles._operands(program[1:], shellfiles._GIT)[0][:1])
        listed, writes = set[Named](), name == "tee"
        if writes:
            self.read |= self.named(targets := [word for word in program[1:] if "\n" not in word]) | self._taken(targets)
        if name in _MOVES:
            self._move(words[words.index(begins) + 1:])
        elif name in _ENDS:
            self.read |= self.named(words[words.index(begins) + 1:])
            listed = self.named(part.texts, as_text=True)
        elif name in ("source", ".", "function") or program and not only_lists and name not in _READERS:
            self.unknown([*words, *piped], part.texts)
        elif program and not only_lists:
            listed = self._reader(name, program[1:], words, piped) | self.named(part.texts, as_text=True)
        else:
            listed = self._shown([*words, *part.texts, *(piped if writes else ())], [*fed, *piped])
        self.listed |= listed
        if part.written or writes or name == "export":
            self.left |= listed
        piped += [*words, *part.texts, *([_ANY] if name in _ENDS or self.may_stand_elsewhere else [])]

    def _shown(self, words: list[str], handed: list[str]) -> set[Named]:
        """What a part names that reads nothing. In PowerShell also below what
        is `handed` on to it, and there alone, or below another variable than
        a pipe's `$_`, for the names that it compares with."""
        if not self.in_powershell:
            return self.named(words, as_text=True)
        above, compares = [_HERE, *(word for word in handed if word != _ANY)], [one for one in map(_COMPARES.fullmatch, words) if one]
        if not compares:
            return self.named(words, as_text=True) | self._joined(above if handed else (), dict.fromkeys(piece for word in words for piece in _pieces(word)))
        if all(one[1] for one in compares):
            return set()
        names = dict.fromkeys(step for word in words for step in _IN_A_PATTERN.split(_canonical(word)) if self._is_called(step))
        above += [word for word in words if LIVE in word and not word.startswith(f"{LIVE}_")]
        return self._joined(above, names).union(*map(self._from, words))

    def set_in(self, words: list[str]) -> None:
        """Takes up the variables that a part of the command sets."""
        for at, word in enumerate(words):
            if one := _SETS.fullmatch(word):
                values = [way for value in dict.fromkeys((one[3], *one[3].split())) for way in self._filled(value)]
                self._set(one[1], values, is_more=bool(one[2]))
            elif word in ("for", "select"):
                self._set("".join(words[at + 1:at + 2]), [way for value in words[at + 3:] for way in self._filled(value)] or [LIVE])
                return
            elif word in ("read", "mapfile", "readarray"):
                for name in words[at + 1:]:
                    self._set(name, [LIVE])
                return
            elif word not in commands._SHELL_WORDS and word not in ("export", "local", "declare", "typeset", "readonly", "env"):
                return

    def _set(self, name: str, values: list[str], is_more: bool = False) -> None:
        before = self.values.setdefault(name, [])
        if is_more:
            values = [f"{one}{more}" for one in before or [LIVE] for more in values]
        before[:] = dict.fromkeys((*before, *(value if len(value) < _LONG else LIVE for value in values)))
        if len(before) > _MANY:
            before[:] = [LIVE]

    def _filled(self, word: str) -> list[str]:
        """`word` with what the command itself gave its variables, once for
        each way that can be."""
        if len(spread := _spread(word)) > 1:
            return [filled for one in spread for filled in self._filled(one)]
        used = [name for one in _VARIABLE.findall(word) if (name := one[0] or one[1]) in self.values]
        names = list(dict.fromkeys(used))
        if not names or math.prod(len(self.values[name]) for name in names) * (len(word) + len(used) * _LONG) > _MANY * _LONG * 10:
            return [word]
        ways = (dict(zip(names, one, strict=True)) for one in itertools.product(*(self.values[name] for name in names)))
        return [_VARIABLE.sub(lambda one, way=way: way.get(one[1] or one[2], one[0]), word) for way in ways]  # type: ignore[misc]

    def _taken(self, words: Iterable[str]) -> set[Named]:
        return {_TAKEN} if any(LIVE in word for word in (*words, *self.folders)) else set()

    def _reader(self, name: str, words: list[str], whole: list[str], piped: list[str]) -> set[Named]:
        """What it lists: the names, of those fed to it, that its pattern lets through."""
        program = _READERS[name]
        files, options = shellfiles._operands(words, program)
        pattern = None
        if program.pattern_from is not None and not options & program.pattern_from:
            pattern, files = next(iter(files), None), files[1:]
        if name in _SEARCHES and not files and (not piped or options & {"-r", "-R", "--recursive"}):
            files = [_HERE]
        self.read |= self.named(files) | self.named(word for word in whole if word != pattern and _SLASH.search(word)) | self._taken(files)
        if pattern and name not in _SEARCHES:
            self.read |= self.named([pattern], as_text=True)
        return self._joined(piped, _pieces(pattern)) if piped and pattern else set()

    def unknown(self, words: list[str], texts: list[str]) -> None:
        """A program that may read whatever it is given, and where it stands."""
        found = self.named([*words, _HERE], as_text=True)
        for text in (*texts, "\n".join(word for word in dict.fromkeys(words) if re.search(r"[\s'\"`]", word))):
            found |= self._in_text(text, words)
        self.read |= found | self._taken(words) | ({_TAKEN} if any("$" in text for text in texts) else set())
        self.runs = True

    def _move(self, words: list[str]) -> None:
        behind = words[words.index("--") + 1:] if "--" in words else [word for word in words if word == "-" or not word.startswith("-")]
        to = next(iter(behind), "~")
        moved = [LIVE if to == "-" else _whole(to, folder) for folder in self.folders]
        self.folders = list(dict.fromkeys([*moved, *(self.folders if self.may_stand_elsewhere else [])]))
        if len(self.folders) > _MOST_FOLDERS:
            self.folders[_MOST_FOLDERS:] = [LIVE]

    def named(self, words: Iterable[str], as_text: bool = False) -> set[Named]:
        """The folders that `words` name as paths, whole, behind a sign or
        from below each other; with `as_text` also those in a word that is a
        text of its own."""
        words = list(dict.fromkeys(words))
        pieces = dict.fromkeys(piece for word in words for piece in _pieces(word))
        found = self._joined(pieces, pieces).union(*map(self._from, pieces))
        for text in words if as_text else ():
            if re.search(r"[\s'\"`]", text):
                found |= self._in_text(text, [])
        return found

    def _joined(self, heads: Iterable[str], tails: Iterable[str]) -> set[Named]:
        """What `tails` name when a program counts them from one of `heads`,
        or searches below it."""
        tails = [tail.lstrip("\\/") for tail in tails if any(map(self._is_called, _SLASH.split(_canonical(tail))))
                 and not re.match(rf"[~{LIVE}$]|[A-Za-z]:|[\\/](?!{self.called})", tail, re.IGNORECASE)]
        above = [head.rstrip("\\/").removesuffix("/.git") for head in heads if head != "{}" and not self._is_called(_SLASH.split(head)[-1])] if tails else []
        return set().union(*(self._from(f"{head}/{_BELOW}/{tail}") for head in above for tail in tails))

    def _from(self, path: str) -> set[Named]:
        """What `path` names from where the shell stands."""
        if not self.may_name(path) and not any(map(self.may_name, self.folders)):
            return set()
        ways = (path, f"./{path}") if path.startswith((LIVE, "$")) else (path,)
        return set().union(*(self._spots(_whole(way, folder)) for way in ways for folder in self.folders))

    def may_name(self, text: str) -> bool:
        return _WILD.search(text) is not None or any(sign in text for sign in "$[{") or any(name in folded(text) for name in self.names)

    def _in_text(self, text: str, words: list[str]) -> set[Named]:
        """The folders that a script or any other text names: as a path, from
        anywhere on, or in pieces that a program joins, `words` among them."""
        said = [piece for word in words for piece in _pieces(word)]
        if said:
            self._set("argv", said)
        bare, text = _QUOTE.sub("", re.sub(r"[)`](?=['\"]?[\\/])", f" {LIVE}", text)), _paths_joined(text)
        self._set_in_text(text)
        quoted = list(dict.fromkeys(next(filter(None, one)) for one in _QUOTED.findall(text) if any(one)))
        parts = dict.fromkeys((*quoted, *_GAPS.split(_QUOTE.sub(" ", text))))
        pieces = dict.fromkeys(piece for part in parts for way in self._filled(part) for piece in (*_pieces(way), *way.split("*")))
        firsts = [piece for piece in (*quoted, *said, *itertools.chain.from_iterable(self.values.values())) if re.search(r"\w", _canonical(piece))]
        heads = [*(f"{LIVE}/{piece}" for piece in firsts), *filter(_FROM_A_DRIVE.match, firsts)]
        found = self._joined([*heads, *(piece for piece in pieces if re.search(rf"[\\/][\w.]|[{LIVE}$]\w", piece))], pieces)
        whole = (way for part in _GAPS.split(bare) if _SLASH.search(part) for way in self._filled(part))
        for piece in filter(self.may_name, dict.fromkeys((*pieces, *whole))):
            found |= self._from(piece) | {spot for spot in self._spots(_whole(piece.lstrip("\\/]})"), LIVE)) if spot[0].count("/") > 1}
        return found

    def _set_in_text(self, text: str) -> None:
        """Takes up the variables that a script sets."""
        for one in filter(None, map(_SETS_IN_TEXT.fullmatch, re.split(r"[;\n]", text))):
            name, more, value = one.groups()
            self._set(name, self._filled(value if re.match(rf"[/~${LIVE}]\S*$", value) else _said(value)), is_more=bool(more))
        for name, given in _EACH_IN_TEXT.findall(text):
            self._set(name, [f"{way}/{_BELOW}" for way in self._filled(_said(given.strip()))])

    def _is_called(self, step: str) -> bool:
        return re.search(r"\w", step) is not None and self._is_named(step)

    def _is_named(self, step: str) -> bool:
        if not _WILD.search(step):
            return folded(step) in self.names
        return any(_matcher(step).fullmatch(name) for name in self.names if _WILD.match(step) or folded(step[0]) == name[0])

    def _spots(self, path: str) -> set[Named]:
        found, steps = set[Named](), path.split("/")
        self.paths += 1 + len(steps) // 20
        if self.paths > _MOST_PATHS:
            raise _TooMuchError
        told = next((at for at, step in enumerate(steps) if LIVE in step), len(steps))
        deepest = next((at for at in range(len(steps) - 2, -1, -1) if steps[at] not in (LIVE, _BELOW)), 0)
        for at in range(deepest, len(steps)):
            if not (self._is_named(steps[at]) if at < told else self._is_called(steps[at])):
                continue
            last = "".join(steps[at + 1:][-1:])
            if not (_WILD.search(last) and _NO_MEMORY.search(last)):
                is_spelled = not _WILD.search(last) and "~" not in last and shellfiles.names_a_file(last)
                found.add(("/".join(steps[:at + 1]), last if is_spelled else ""))
        return found


def _pieces(word: str) -> list[str]:
    """The word and what stands behind a sign in it, each also without what
    isn't the path's own."""
    parts = (word, *_IN_A_WORD.split(word))
    return list(dict.fromkeys(filter(None, (*parts, *(_NOT_ITS_OWN.sub("", part) for part in parts)))))


def _spread(word: str) -> list[str]:
    """`word` once for each way through its braces when a step of a path
    stands in them; as it is without one, with too many ways, and with a
    space in it: that is a quoted text, whose braces no shell reads."""
    done, waiting = list[str](), [word] if re.search(r"\{[^{}]*/", word) and not re.search(r"\s", word) else []
    while waiting:
        if len(done) + len(waiting) > _MANY:
            return [word]
        way = waiting.pop()
        if one := _BRACES.search(way):
            waiting += [way[:one.start()] + part + way[one.end():] for part in one[1].split(",")]
        else:
            done.append(way)
    return done or [word]


def _said(value: str) -> str:
    """What an expression of a script gives: a string's text, `{name}` for a
    variable, or `{}` for what can't be told."""
    core = _KEEPS_A_PATH.sub("", value).lstrip("(")
    if string := re.fullmatch(r"""[a-z]{0,2}(['"`])([^'"`]*)\1""", core):
        return string[2]
    name = _ONE_NAME.fullmatch(core)
    return core if core == "~" else f"{{{name[2] or name[1]}}}" if name else "{}"


def _paths_joined(text: str) -> str:
    """`text` with one string for each path that a script joins of several,
    by a sign or a function."""
    def value(one: re.Match[str]) -> str:
        if one[1] is None:
            return one[0]
        quote = one[2] or one[3]
        return f"{quote}{_said(one[1])}{quote}"

    text = _IN_A_JOIN.sub(lambda one: re.sub(r",(?![^()]*\))", " /", one[1]), _SEARCHED_FOR.sub(r" / \1**\1 / ", text))
    return _TWO_STRINGS.sub(lambda one: one[2].strip("+"), _JOINED_TO.sub(value, text))


@functools.lru_cache(maxsize=4096)
def _canonical(path: str) -> str:
    """`path` with `LIVE` and `*` for all that a shell or a program fills in."""
    path = _SOME.sub("*", re.sub(r"\*\*+", _BELOW, _UNTOLD.sub(LIVE, path)))
    return re.sub(rf"[*{LIVE}]*{LIVE}[*{LIVE}]*", LIVE, path)


def _whole(path: str, folder: str) -> str:
    """`path`, counted from `folder`, as an absolute one in slashes."""
    path = _canonical(path).replace("\\", "/")
    if path.startswith("~"):
        path = Path.home().as_posix() + path[1:] if path[1:2] in ("", "/") else LIVE + path[1:]
    folder = folder.replace("\\", "/")
    # platform: Git Bash writes the drive `C:\` as `/c/`.
    if re.match(r"[A-Za-z]:", folder) and (drive := re.match(r"/([A-Za-z])(?=/|$)", path)):
        path = f"{drive[1]}:{path[2:]}"
    if not path.startswith(("/", LIVE)) and not re.match(r"[A-Za-z]:/", path):
        path = f"{folder}/{path}"
    steps: list[str] = []
    for step in path.split("/"):
        if step == "..":
            if steps and LIVE not in steps[-1]:
                steps.pop()
        elif step not in ("", ".") and not (step == _BELOW and steps == [LIVE]):
            steps.append(step)
    return ("/" if path.startswith("/") else "") + "/".join(steps)


@functools.lru_cache(maxsize=1024)
def _matcher(pattern: str) -> re.Pattern[str]:
    """What `pattern` stands for, in a folded name or path."""
    if len(_WILD.findall(pattern)) > 8:
        pattern = re.sub(rf"[^/]*{_WILD.pattern}[^/]*(?:/[^/]*{_WILD.pattern}[^/]*)*", LIVE, pattern)
    stands_for = {LIVE: ".*", _BELOW: ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(stands_for.get(sign) or re.escape(sign) for sign in folded(pattern)).replace("/.*/", "/(?:.*/)?"), re.DOTALL)


_PS_PIECE = re.compile(r"""
      @(?P<q>['"])[ \t]*\n(?P<here>[\s\S]*?)(?:\n(?P=q)@|\Z)
    | (?P<single>'(?:[^']|'')*') | (?P<double>"(?:[^"]|"")*")
    | (?P<sets>(?:\[[\w.]+(?:\[\])?\]\s*)?\$\{?(?P<name>\w+)\}?(?:\.\w+|\[[^\]\n]*\])*\s*(?P<more>\+?)[-*/%?]*=(?!=)\s*)
    | (?P<skips>\s*\+\s*(?=['"$(])|\$\w+\s+in\s|<\#[\s\S]*?(?:\#>|\Z)|\#[^\n]*|\[[\w.]+\](?=['"]))
    | (?P<opens>[$@]?\(|@?\{) | (?P<closes>[)}]) | (?P<ends>(?:\|\||&&|\||;|\s*\n(?!\s*\|))(?:\s|\#[^\n]*)*) | (?P<calls>&)
    | (?P<space>\s+) | (?P<plain>(?:\$\{\w+\}|[^\s'"|;{}()&])+|['"])""", re.VERBOSE)
_PS_OF_A_VALUE = re.compile(r"^(\$\{?\w+\}?|)(?:\.\w+|\[[^\]]*\])+$")
"""Properties of a variable, or of what a parenthesis before them gives."""
_PS_IN_A_STRING = re.compile(r"(?<=\$\()(?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))+(?=\))")
_PS_SCOPE = re.compile(r"(\$\{?)\w+:(?=\w)")
_IN_POWERSHELL = {name: does for does, names in {
    "cat": "get-content gc type", "tee": "set-content sc add-content ac out-file tee-object", "ls": "get-childitem gci get-item gi", "cd": "set-location sl chdir push-location pop-location",
    "echo": "select-object select sort-object measure-object format-table ft format-list fl foreach-object % where-object ? write-output write-host get-location ! "
            "test-path resolve-path rvpa join-path split-path out-null remove-item new-item if elseif else foreach for while do switch try catch finally function param",
}.items() for name in names.split()}


def _in_powershell(text: str) -> list[Pipeline] | None:
    """A PowerShell command as `shellread.read` gives the same one in Bash,
    each known command by the name of the program that does what it does."""
    pipelines = shellread.read(_in_bash(text))
    for pipeline in pipelines or []:
        for at, words in enumerate(part.words for part in pipeline.commands if part.words):
            if re.match(rf"[{LIVE}\d,-]|~$", words[0]):
                words.insert(0, "" if [word[:1] for word in words[:2]] == [LIVE, LIVE] else "echo")
            first = words[0].casefold()
            name = "cat" if first == "switch" and "-file" in map(str.casefold, words) else _IN_POWERSHELL.get(first, words[0])
            # platform: PowerShell's `Get-Content` takes the names of the files to read from the pipe.
            words[0] = "xargs" if at and name == "cat" else name
    return pipelines


def _in_bash(text: str) -> str:
    """The text of a PowerShell command in Bash: a block as a `$(…)`, an
    expression as an `echo`, and a value without its properties."""
    begins, before = True, ""

    def in_bash(piece: re.Match[str]) -> str:
        nonlocal begins, before
        kind, said, is_first, follows = piece.lastgroup, piece[0], begins, piece.string[piece.end():piece.end() + 1]
        is_command = kind == "sets" and re.match(r"[A-Za-z(@]", follows) is not None
        begins = kind in ("opens", "ends") or is_first and kind in ("space", "skips") or is_command
        after, before = before, kind or ""
        if kind == "sets":
            return f"{piece['name']}{piece['more']}=" + ("$_\n" if is_command else "")
        if kind == "ends":
            return f"{re.match(r'[|&;]*', said)[0] or chr(10)} "  # type: ignore[index]
        if kind == "plain" and follows != "(":
            said = said.removesuffix("+") if follows in ("'", '"') else said
            return _PS_OF_A_VALUE.sub(lambda one: one[1] if one[1] or after == "closes" else one[0], said)
        if kind == "here":
            said = piece["q"] + piece["here"].replace(piece["q"], "'" if piece["q"] == '"' else '"') + piece["q"]
        if kind in ("here", "double") and said[0] == '"':
            said = _PS_IN_A_STRING.sub(lambda one: _in_bash(one[0]), said)
        if kind in ("here", "single", "double"):
            return f"echo {said}" if is_first else said
        return {"skips": "", "opens": " $(", "closes": ")", "calls": "source ", "space": " "}.get(kind or "", said)

    return _PS_PIECE.sub(in_bash, text)


def _lies(one: memories.Held, sources: changes.Sources) -> str:
    return folded(str(Path(sources.place(one.place.folder)) / one.name))


class _Lying:
    """Where the memories of one viewer lie, to know each by the path a
    session named, or by its folder. A copy that the mirror made counts for
    the vault's. `config_dirs` are the viewer's, by account."""

    def __init__(self, vault: Path, held: Sequence[memories.Held], copies: Iterable[tuple[memories.Place, str]],
                 config_dirs: Mapping[str, Path], sources: changes.Sources):
        self.vault, self.sources = vault, sources
        self.named = defaultdict[str, dict[str, str]](dict)
        self.written = defaultdict[str, set[str]](set)
        """Each folder's paths, as it is written and as it really lies."""
        in_vault = {folded(one.name): one.id for one in held if one.place.rel is not None}
        for place, name, id in (*((one.place, one.name, one.id) for one in held),
                                *((place, name, in_vault[folded(name)]) for place, name in copies if folded(name) in in_vault)):
            lies = folded(sources.place(place.folder))
            self.named[folded(name)][lies] = id
            given = config_dirs.get(place.account) if place.rel is None else None
            self.written[lies] |= {lies.replace("\\", "/"), folded(place.folder.as_posix()),
                                   *([folded((given / "projects" / place.folder.parent.name / place.folder.name).as_posix())] if given else [])}

    def opened(self, files: Iterable[File], folders: Iterable[Named]) -> set[str]:
        # platform: a name with `~` can be Windows' short one of any file there.
        lying = ((path, self.named.values() if "~" in name else [self.named[name]]) for name, path in files if "~" in name or name in self.named)
        found = {id for path, held in lying for folder in [self._folder(path)] for one in held if (id := one.get(folder))}
        for folder, name in folders:
            places = self._places(folder)
            found |= {id for lying in ([self.named.get(folded(name), {})] if name else self.named.values()) for place, id in lying.items() if place in places}
        return found

    def _folder(self, path: str) -> str:
        """The folder of a file a session named: from Erudition's own tools
        the path is one in the vault."""
        path = re.sub(r"^(?:.*[\\/])?~(?=[\\/])", Path.home().as_posix(), path.replace("\\", "/") if "~" in path else path)
        rel = None if sessions._pure(path).is_absolute() else access.normalise(path)
        return folded(self.sources.place((self.vault / rel if rel else Path(path)).parent))

    def _places(self, folder: str) -> set[str]:
        """The memory folders that `folder` (`Named`) can be, its links
        followed as far as it is spelled out."""
        steps = folder.split("/")
        known = next((at for at, step in enumerate(steps) if _WILD.search(step)), len(steps))
        way = self.sources.place(Path("/".join(steps[:known]) + "/")) if known else ""
        if known == len(steps):
            return {folded(way)} & self.written.keys()
        ways = [_matcher(one) for one in (folder, "/".join((way.replace("\\", "/").rstrip("/"), *steps[known:])))]
        return {place for place, written in self.written.items() if any(one.fullmatch(path) for one in ways for path in written)}


@dataclass(frozen=True)
class _Transcript:
    """A session's file as it is now, `path` with links followed."""

    provider: sessions.Provider
    listed_as: Path
    path: Path
    stamp: Stamp


@dataclass(frozen=True)
class _Kept:
    """What a session had opened when its transcript was read in round `turn`
    and had this `stamp`: files, and `folders` as its commands named them.
    None: it couldn't be read, `failed` times by now, and the two are what
    was known before."""

    stamp: Stamp | None
    turn: int
    opened: frozenset[File] = frozenset()
    folders: frozenset[Named] = frozenset()
    failed: int = 0


@dataclass(frozen=True)
class _Known:
    """What some transcripts say: the files and folders `opened` in them;
    those still to be read; those of which another state than the present one
    is known; those `given_up`, which nobody can read; and those with a
    command that can have opened anything."""

    opened: set[File]
    folders: set[Named]
    missing: list[_Transcript]
    passing: list[_Transcript]
    given_up: list[_Transcript]
    untold: list[_Transcript]


class _Sessions:
    """Which Markdown files each session opened, kept as long as the page's
    process runs. One thread beside the server reads the transcripts, each
    only when it changed, and the `READ_ON` written last on from where it
    ended. `names` are those a memory folder can have."""

    def __init__(self, names: Collection[str]) -> None:
        self.names = names
        self.kept: dict[Path, _Kept] = {}
        self.queue: dict[Path, _Transcript] = {}
        self.news = threading.Condition()
        self.worker: threading.Thread | None = None
        self.stopped = False
        self.turn = 0
        self.rounds: dict[str, tuple[int, float]] = {}
        self.listed: dict[str, set[Path]] = {}
        self.readers: dict[tuple[Path, Path], tuple[int, sessions.Reader]] = {}

    def stop(self) -> None:
        with self.news:
            self.stopped = True
            self.news.notify_all()

    def round(self, viewer: str) -> int:
        """The round this question of the viewer belongs to. The questions of
        one round are the page asking again until the answer is ready: what
        was read in it isn't read again, or a session that goes on would
        never let it be."""
        now = time.monotonic()
        with self.news:
            turn, asked_at = self.rounds.get(viewer, (0, float("-inf")))
            if now - asked_at > ROUND:
                turn = self.turn = self.turn + 1
            self.rounds[viewer] = turn, now
            return turn

    def answered(self, viewer: str) -> None:
        with self.news:
            self.rounds.pop(viewer, None)

    def of(self, viewer: str, written: Iterable[_Transcript]) -> None:
        """These are the viewer's sessions now. What was read of one that is
        nobody's any longer is forgotten."""
        with self.news:
            self.listed[viewer] = {transcript.path for transcript in written}
            held = set[Path]().union(*self.listed.values())
            self.kept = {path: kept for path, kept in self.kept.items() if path in held}
            self.readers = {name: reader for name, reader in self.readers.items() if name[0] in held}

    def known(self, written: Iterable[_Transcript], since: int) -> _Known:
        found = _Known(set(), set(), [], [], [], [])
        for transcript in written:
            kept = self.kept.get(transcript.path)
            if kept is None or not (kept.stamp == transcript.stamp or kept.turn >= since and (kept.stamp or kept.failed >= TRIES)):
                found.missing.append(transcript)
            elif kept.stamp != transcript.stamp:
                (found.passing if kept.stamp else found.given_up).append(transcript)
            found.opened.update(kept.opened if kept else ())
            found.folders.update(kept.folders if kept else ())
            if kept and any(map(_is_untold, kept.folders)):
                found.untold.append(transcript)
        return found

    def read(self, wanted: Sequence[_Transcript], until: float) -> bool:
        """Have the thread read these first, so that nobody waits for all
        that another viewer's question has it read. Whether it was done by
        `until`."""
        with self.news:
            if self.stopped:
                return False
            asked = {transcript.path: transcript for transcript in wanted}
            self.queue = {**asked, **{path: other for path, other in self.queue.items() if path not in asked}}
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._run, name="memory-tidy", daemon=True)
                self.worker.start()
            self.news.notify_all()
            return self.news.wait_for(lambda: self.stopped or not asked.keys() & self.queue.keys(),
                                      max(until - time.monotonic(), 0)) and not self.stopped

    def _run(self) -> None:
        while True:
            with self.news:
                self.news.wait_for(lambda: self.stopped or self.queue)
                if self.stopped:
                    return
                path, transcript = next(iter(self.queue.items()))
                turn = self.turn
            kept = self._look(transcript, turn)
            with self.news:
                self.kept[path] = kept
                del self.queue[path]
                self.news.notify_all()

    def _look(self, transcript: _Transcript, turn: int) -> _Kept:
        """Whatever a reader raises, even what ends a thread: with the thread
        gone nobody would get an answer any more."""
        before = self.kept.get(transcript.path) or _Kept(None, turn)
        _led.cache_clear()
        try:
            record = self._record(transcript)
            paths = (*record.reads, *record.shown, *(event["path"] for event in record.events if event["kind"] == "changed"))
            return _Kept(transcript.stamp, turn, frozenset(
                (folded(name), path) for path in paths for name in [_SLASH.split(path)[-1]] if name.lower().endswith(".md")),
                frozenset(itertools.chain.from_iterable(named_by(ran, self.names) for ran in record.ran)))
        except BaseException as exc:  # noqa: BLE001
            failed = before.failed + 1 if before.stamp is None else 1
            if failed == TRIES:
                with contextlib.suppress(OSError, ValueError):
                    print(f"erudition ui: a session couldn't be read for the memories it opened ({type(exc).__name__}); it isn't counted.",
                          file=sys.stderr, flush=True)
            return _Kept(None, turn, before.opened, before.folders, failed)

    def _record(self, transcript: _Transcript) -> sessions.Record:
        """All the session holds. A reader says of a file it can't open what
        it knew before, so the file is opened here before and after."""
        name = transcript.path, transcript.listed_as
        with self.news:
            kept = self.readers.pop(name, None)
        session = kept[1] if kept else transcript.provider.open(transcript.listed_as)
        transcript.listed_as.open("rb").close()
        record = session.read()
        transcript.listed_as.open("rb").close()
        with self.news:
            self.readers[name] = transcript.stamp.mtime, session
            while len(self.readers) > READ_ON:
                del self.readers[min(self.readers, key=lambda one: self.readers[one][0])]
        return record


Dated = tuple[tuple[Path, Stamp | None], ...]
"""An account's transcripts, the newest first, each as it was found."""


class _Shelves:
    """The transcripts of each account's folder as they were looked at last.
    A page asks every second and thousands take a while to look at, so
    beyond `A_SECOND` of them a look serves the longer the more there are.
    `asked` counts the looks that a person asked for."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.kept: dict[tuple[str, Path], tuple[float, Dated | None]] = {}
        self.asked = 0

    def look(self, name: str, folder: Path) -> Dated:
        """The same list again while nothing changed, so that it takes no time
        to tell that it is the same."""
        until, before = self.kept.get((name, folder), (-math.inf, None))
        if before is not None and self.clock() < until:
            return before
        disk = Disk()
        found = tuple((path, disk.at("file", str(path))) for path in sessions.PROVIDERS[name].transcripts(folder))
        dated = before if found == before else found
        self.kept[name, folder] = self.clock() + len(dated) // A_SECOND, dated
        return dated

    def look_again(self) -> None:
        """For a person who loads what a page else only follows."""
        self.asked += 1
        self.kept = {name: (-math.inf, dated) for name, (_, dated) in list(self.kept.items())}


def _written(folders: Iterable[Path], sources: changes.Sources, shelves: _Shelves) -> tuple[list[_Transcript], int]:
    """The transcripts of the last `DAYS` days in these accounts' folders,
    the newest first, and for how many days back, `DAYS` at most, each of
    the accounts has sessions: none is counted that a link leads out to."""
    found, now, begins = dict[Path, _Transcript](), sources.now.timestamp(), list[float]()

    def transcript(provider: sessions.Provider, path: Path, found_as: Stamp | None, folder: Path) -> _Transcript | None:
        if found_as is None or not S_ISREG(found_as.kind) or not sources.parts.once(
                ("inside", path, folder), (found_as.place, sources.place(folder)), partial(access.inside, path, folder)):
            return None
        return _Transcript(provider, path, Path(found_as.place), found_as)

    for name, provider in sessions.PROVIDERS.items():
        for folder in folders:
            listed = sources.value(("transcripts as found", name, folder), partial(shelves.look, name, folder))
            if oldest := next(filter(None, (transcript(provider, *dated, folder) for dated in reversed(listed))), None):
                begins.append(oldest.stamp.mtime / 1e9)
            for one in (transcript(provider, *dated, folder) for dated in listed):
                leaves = one.stamp.mtime / 1e9 + DAYS * _DAY if one else math.inf
                if leaves <= now:
                    break
                if one:
                    found.setdefault(one.path, one)
                    sources.changes_at(_moment(leaves))
    days = min(max(int((now - max(begins)) // _DAY), 0), DAYS) if begins else 0
    if begins and days < DAYS:
        sources.changes_at(_moment(max(begins) + (days + 1) * _DAY))
    return sorted(found.values(), key=lambda one: one.stamp, reverse=True), days


def _moment(seconds: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(math.ceil(seconds), dt.timezone.utc)


def group_id(ids: Iterable[str]) -> str:
    return hashlib.sha256("".join(sorted(ids)).encode()).hexdigest()[:16]


def _texts(held: Iterable[memories.Held], groups: Iterable[Sequence[str]]) -> dict[str, str]:
    """What each memory and each group says now, by its id: another when a
    text in it changed."""
    texts = {one.id: one.version for one in held}
    return texts | {group_id(group): memories.digest(" ".join(f"{id} {texts[id]}" for id in sorted(group)).encode()) for group in groups}


@dataclass(frozen=True)
class _Keep:
    """What a file in the viewer's folder keeps out of its list: the memory
    or group while it says `text`, "" for a broken file, for `KEEP` from `at`
    on."""

    text: str
    at: dt.datetime

    @classmethod
    def read(cls, path: Path, modified: float, now: dt.datetime) -> _Keep:
        """A broken file ends as if it had been written whole, one that went
        meanwhile keeps nothing, and one that another program holds raises
        TimeoutError: the list can't be told without it."""
        with contextlib.suppress(ValueError, TypeError, KeyError, OverflowError, RecursionError):
            try:
                record = json.loads(read_text(path, WAIT))
            except FileNotFoundError:
                return cls("", now)
            except OSError:
                raise TimeoutError(_IN_USE) from None
            at = dt.datetime.fromisoformat(record["at"])
            if (record["schema"], record["id"]) == (1, path.stem) and isinstance(record["text"], str) and at.tzinfo:
                return cls(record["text"], at)
        return cls("", dt.datetime.fromtimestamp(modified, dt.timezone.utc))


@dataclass(frozen=True)
class _Place(memories.Place):
    """A memory folder that looks up where its project's sessions ran only
    once it holds another transcript, or, while none tells it for sure, once
    one of the newest changed."""

    sources: changes.Sources = field(default_factory=changes.Sources, compare=False, repr=False)

    @functools.cached_property
    def cwd(self) -> str:
        if self.rel is not None:
            return ""
        project = self.folder.parent
        found = self.sources.parts.once(("ran in", project), self.sources.stamp(project), partial(memories._session_cwd, project))
        if found and claude_project_slug(Path(found)) == project.name:
            return found
        written = {path: stamp for path, stamp in self.sources.stamps(project).items() if path.suffix == ".jsonl"}
        newest = sorted(written.items(), key=lambda one: one[1].mtime if one[1] else 0, reverse=True)[:memories._TRANSCRIPTS_READ]
        return self.sources.made(("ran in now", project), dict(newest), partial(memories._session_cwd, project))


class Listed(memories.Memories):
    """The memories as a document that is kept lists them: all that says
    where one belongs is named on its `sources`."""

    def _folders(self) -> Iterator[memories.Place]:
        return (_Place(place.key, place.account, place.folder, place.rel, self.sources) for place in super()._folders())


def _is_link(path: Path) -> bool:
    # platform: before Python 3.14 `Path.is_symlink` raises for a name that is too long and in a folder it may not enter.
    return os.path.islink(path) or lint.is_junction(str(path))


class Tidying:
    """The memories of each viewer to tidy. A question that finds more
    sessions to read than `WAIT` seconds take answers `reading`, with the
    groups. `documents` keeps the answers, with the page's documents when the
    server gives its own."""

    def __init__(self, config: EruditionConfig, documents: changes.Documents | None = None):
        self.config, self.vault = config, Path(config.vault_path)
        self.documents = documents or changes.Documents(config.vault_path, config.manifest_path)
        self.sessions = _Sessions({"memory", folded(Path(config.memory_folder).name)})
        self.shelves = _Shelves()

    def document(self, view: AccountView | None) -> dict[str, Any]:
        """`same`: the ids of the memories that nearly repeat each other, in
        groups; `unopened`: those older than `DAYS` days that no session of
        the viewer's accounts opened in them; `untold`: when none is left
        only for a command that can't be read and may have opened any, how
        late its session goes; `days`: for how many, `DAYS` at
        most, there are sessions here; `kept`: how many memories and groups
        the viewer keeps out of the two."""
        self.shelves.look_again()
        return self.put_in_order(view, self._ask(view)).content

    def put_in_order(self, view: AccountView | None, document: changes.Document) -> changes.Document:
        """The viewer's `document`, after its kept files were seen to: those
        that are over go, and those of a clock that was ahead count from now."""
        if document.beside["over"] or document.beside["ahead"]:
            with contextlib.suppress(OSError), self._alone(view, 0.5):
                beside, mine = self._ask(view).beside, self._mine(view)
                for id in beside["over"] & mine.keys():
                    _remove(mine[id])
                for id in beside["ahead"].keys() & mine.keys():
                    self._write(mine[id], beside["ahead"][id])
        return document

    def keep(self, view: AccountView | None, id: str, keep: bool) -> dict[str, Any]:
        """Keep the memory or group out of the viewer's list for `KEEP` or
        until its text changes, or no longer; the answer is `_done`'s. Raises
        `memories.NoMemory` for one the viewer hasn't got."""
        with self._alone(view):
            text = self._ask(view).beside["texts"].get(id)
            if text is None:
                raise memories.NoMemory
            if keep:
                path = self._kept(view) / f"{id}.json"
                for link in filter(_is_link, (path.parent.parent, path.parent, path)):
                    _remove_link(link)
                self._write(path, text)
            elif mine := self._mine(view).get(id):
                _remove(mine)
        return self._done(view)

    def bring_back(self, view: AccountView | None) -> dict[str, Any]:
        """Keep nothing out of the viewer's list any longer."""
        with self._alone(view):
            for path in self._mine(view).values():
                _remove(path)
        return self._done(view)

    def _done(self, view: AccountView | None) -> dict[str, Any]:
        """The list after a change that was made; the `state` "done" alone when
        the list can't be told now. A failure would deny the change, so only
        a vault that went, perhaps with the kept file as it was, is one."""
        try:
            answer = self.document(view)
        except (OSError, changes.NotBuilt):
            answer = {"state": "done"}
        make_sure_of(self.vault)
        return answer

    def stop(self) -> None:
        """Read no further transcript: the server is ending."""
        self.sessions.stop()

    def _kept(self, view: AccountView | None) -> Path:
        return self.vault / WORKDIR / KEPT / _viewer(view)

    def _mine(self, view: AccountView | None) -> dict[str, Path]:
        """The viewer's kept files as they lie there now, by id: none that is
        a link, or that one leads to."""
        folder = self._kept(view)
        if _is_link(folder.parent) or _is_link(folder):
            return {}
        return {path.stem: path for path in folder.glob("*.json")
                if _KEPT_FILE.fullmatch(path.name) and not _is_link(path) and path.is_file()}

    def _write(self, path: Path, text: str) -> None:
        at = dt.datetime.now(dt.timezone.utc).isoformat()
        write_atomic(self.vault, path, json.dumps({"schema": 1, "id": path.stem, "text": text, "at": at}) + "\n")

    @contextlib.contextmanager
    def _alone(self, view: AccountView | None, wait: float | None = None) -> Iterator[None]:
        """What the viewer keeps is changed by one at a time. TimeoutError
        when another program is in the way for too long."""
        try:
            with logline.file_lock(self.vault / WORKDIR / f"{KEPT}-{_viewer(view)}.lock", wait):
                yield
        except PermissionError:
            raise TimeoutError(_IN_USE) from None

    def _ask(self, view: AccountView | None) -> changes.Document:
        return self.documents.ask(_viewer(view), "memory-tidy", view.table if view else None, partial(self.answer, view))

    def answer(self, view: AccountView | None, sources: changes.Sources) -> dict[str, Any]:
        """What `document` says, for a document that is kept."""
        view, lock = view and replace(view, scan=sources.scan), sources.lock
        folders = sources.value("config folders", lambda: threadpage.config_dirs(self.vault, view, lock))
        found = memories.Memories(self.config, folders, view, sources=sources)
        held = list(found.held())
        same = sources.parts.once("same", frozenset((one.id, one.version) for one in held), partial(repeating, held))
        texts = _texts(held, same)
        kept = self._keeps(view, texts, sources, is_whole=not found.left_out)
        written, days = _written(folders.values(), sources, self.shelves)
        given = self._given(sources)
        old = [one.id for one in held if self._is_old(one, sources) and _lies(one, sources) not in given] if days == DAYS else []
        lying = _Lying(self.vault, held, found.copies(), folders, sources)
        unopened, untold = self._unopened([id for id in old if id not in kept], lying, written, _viewer(view), sources)
        sources.beside["texts"] = texts
        return {"state": "reading" if unopened is None else "ready", "same": [group for group in same if group_id(group) not in kept],
                "unopened": unopened or [], "untold": untold, "days": days, "kept": len(kept)}

    def _given(self, sources: changes.Sources) -> set[str]:
        """Where the notes lie that Erudition gives every session at its
        start (`hook_start`): no transcript says that one was opened."""
        try:
            interface = sources.scan.setup.declared.interface if sources.scan else None
        except Exception as exc:  # noqa: BLE001
            sources.part_failed(exc)
            interface = Interface(self.vault)
        named = [interface.render.current, interface.folders.threads] if interface else []
        return {folded(sources.place(self.vault / note)) for note in (self.config.session_start_note, *named)}

    def _keeps(self, view: AccountView | None, texts: dict[str, str], sources: changes.Sources, is_whole: bool) -> set[str]:
        """The ids of what the viewer keeps now. Beside the answer goes what
        its files need: those that are `over`, and those of a clock that was
        `ahead`, which count from now, with the text of each. One for what
        isn't there now stays: a deleted memory can come back. TimeoutError
        when it can be a group with a memory that couldn't be read, as
        `is_whole` tells: the others of it would stand there as not kept."""
        kept, over, ahead, folder = set[str](), set[str](), dict[str, str](), self._kept(view)
        sources.beside.update(over=over, ahead=ahead)
        if folded(sources.place(folder)) != folded(str(Path(sources.place(self.vault / WORKDIR)) / KEPT / folder.name)):
            return kept
        for path, stamp in sources.folder(folder).items():
            if stamp is None or stamp.place or not S_ISREG(stamp.kind) or not _KEPT_FILE.fullmatch(path.name):
                continue
            keep = sources.made(("kept", path), {path: stamp}, partial(_Keep.read, path, stamp.mtime / 1e9, sources.now))
            ends = keep.at + KEEP
            if ends <= sources.now or keep.text and texts.get(path.stem, keep.text) != keep.text:
                over.add(path.stem)
                continue
            sources.changes_at(ends)
            if keep.text and keep.at > sources.now + _AHEAD:
                ahead[path.stem] = keep.text
            if keep.text and path.stem in texts:
                kept.add(path.stem)
            elif keep.text and not is_whole:
                raise TimeoutError(_NOT_WHOLE)
        return kept

    def _is_old(self, one: memories.Held, sources: changes.Sources) -> bool:
        old_at = _turns_old(one)
        sources.changes_at(old_at)
        return old_at <= sources.now

    def _unopened(self, old: list[str], lying: _Lying, written: list[_Transcript], viewer: str,
                  sources: changes.Sources) -> tuple[list[str] | None, str | None]:
        """Those of `old` that no session opened, None while that isn't
        known, and `untold` as `document` has it."""
        self.sessions.of(viewer, written)
        since, until, tried, is_late = self.sessions.round(viewer), time.monotonic() + WAIT, set[Path](), False
        while True:
            known = self.sessions.known(written, since)
            opened = lying.opened(known.opened, known.folders)
            left = [id for id in old if id not in opened]
            is_by_commands = not left and bool(known.untold) and not lying.opened(
                known.opened, itertools.filterfalse(_is_untold, known.folders)).issuperset(old)
            is_open = bool(left) or is_by_commands
            wanted = [transcript for transcript in known.missing if transcript.path not in tried]
            if not is_open or not wanted or is_late:
                break
            tried.update(transcript.path for transcript in wanted)
            is_late = not self.sessions.read(wanted, until)
        if is_open and sources.asked is not None:
            for transcript in (*known.missing, *known.passing):
                sources.asked.lost("file", str(transcript.listed_as))
            if known.given_up:
                sources.value("a person's loads", lambda: self.shelves.asked)
                sources.changes_at(sources.now + dt.timedelta(seconds=ROUND))
        if is_open and known.missing:
            return None, None
        self.sessions.answered(viewer)
        if not is_by_commands:
            return left, None
        return left, _moment(known.untold[0].stamp.mtime / 1e9).isoformat()


def _viewer(view: AccountView | None) -> str:
    return view.account if view else access.PERSONAL


def _remove(path: Path) -> None:
    _retrying(lambda: path.unlink(missing_ok=True), path)
