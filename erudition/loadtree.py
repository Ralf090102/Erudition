"""How a thread's context came to hold what it holds (v20/03): its turns, and
in each what came in and what brought it, with the window of its own that a
subagent had for its result (v21/14). No HTTP here, and nothing is stored."""

from __future__ import annotations

import datetime as dt
import ntpath
import re
from dataclasses import dataclass, replace
from typing import Any

from erudition import filesight, inputs, reader, sessionrepo, sessions, shellfiles, subagents, threadpage
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.manifest import same_path_key
from erudition.subagents import Subagent
from erudition.threadpage import HIDDEN_FILE, HIDDEN_NOTE, KeptSession
from erudition.vault import Vault

TURNS_KEPT = 40
ROWS_KEPT = 60
FILES_KEPT = 60


def document(config: EruditionConfig, session: KeptSession, view: AccountView | None) -> dict[str, Any] | None:
    """The turns of `session`, the newest first, as `view` may see them; None
    from a program that keeps no steps."""
    turns = sessions.loads(session.provider, session.record, session.split)
    if turns is None:
        return None
    place, project = sessions._Vault(config.vault_path), _project(config, session.record, view)
    shown = _Shown(config, session, view, project)
    theirs = _Subagents(session, place, shown)
    return {"turns": [{**_turn(turn, place, project, shown, theirs), **theirs.running_in(at)}
                      for at, turn in list(enumerate(turns))[: -TURNS_KEPT - 1 : -1]],
            "earlier": max(len(turns) - TURNS_KEPT, 0), "compactions": session.record.compactions, **theirs.others(), **theirs.compacted()}


class _Shown(threadpage.Shown):
    """Items with what brought them in, as one viewer may see them. A file
    in the session's own checkout has its path there, after `./`; a path
    without that is the vault's. A skill is named where its call's text is, and
    what named a file is left out when it is a file or note the viewer may not
    know of."""

    def __init__(self, config: EruditionConfig, session: KeptSession, view: AccountView | None, project: _Project) -> None:
        self.files, self.checkout = filesight.FileSight(Vault.of(config), view, str(session.bound.config_dir), project.roots), project.checkout
        super().__init__(config.vault_path, view, self.files)

    def item(self, item: dict[str, Any]) -> dict[str, Any]:
        shown = super().item(item)
        if "files" in item:
            shown["files"] = [self.path(path) for path in item["files"]]
        if "named_by" in item:
            shown["named_by"] = super().item(item["named_by"])
            if self.view is not None and shown["named_by"].get("target") in (HIDDEN_NOTE, HIDDEN_FILE):
                del shown["named_by"]
        skill = item.get("skill")
        if skill and "target" not in super().item({"target": skill, "target_kind": "text"}):
            del shown["skill"]
        return shown

    def path(self, path: str) -> str:
        told = path if path == HIDDEN_FILE else super().path(path)
        within = sessionrepo.repo_path(told, self.checkout)
        return f"./{within}" if within else told

    def is_right(self, read: shellfiles.Read) -> bool:
        """Whether the disk says that the file lies where its path does."""
        return (not read.top or self.files.is_top(*read.top)) and (
            not read.reached or sessions.leads_to(read.reached, read.path, self.view is not None))

    def is_told(self, path: str) -> bool:
        return self.path(path) not in (HIDDEN_NOTE, HIDDEN_FILE)


@dataclass(frozen=True)
class _Project:
    """What is known of the project a thread is on: the top of the `checkout`
    its session started in, if it was in one; `roots`, where its repo's files
    lie (`sessionrepo.roots`); and what its inputs name, each with its label:
    `notes` by vault path, `files` by a pattern for a repo path. Both are in
    the form paths are compared in."""

    checkout: tuple[str, ...] = ()
    roots: tuple[str, ...] = ()
    named: tuple[tuple[str, frozenset[str], tuple[re.Pattern[str], ...]], ...] = ()

    def input_of(self, paths: list[str]) -> str | None:
        """The label of the first input that names one of `paths`, which are
        vault paths or absolute."""
        notes = {same_path_key(path) for path in paths}
        files = [same_path_key(found) for path in paths if (found := sessionrepo.repo_path(path, self.roots))]
        return next((label for label, declared, patterns in self.named
                     if notes & declared or any(pattern.fullmatch(file) for pattern in patterns for file in files)), None)


def _project(config: EruditionConfig, record: sessions.Record, view: AccountView | None) -> _Project:
    """The project of a session as `view` may read it; of one that can't be
    read only the checkout is known, as long as that is there."""
    checkout: tuple[str, ...] = ()
    try:
        there = sessionrepo.lies(Vault.of(config).manifest, record.cwd).checkout
        checkout = (there,) if there else ()
        found = sessionrepo.of(config, record.cwd, view)
        roots = sessionrepo.roots(config, found.repo, record.cwds) if found else ()
    except filesight.UNREADABLE:
        return _Project(checkout)
    if found is None:
        return _Project(checkout)
    checkout = checkout or tuple(root for root in roots if sessionrepo.repo_path(f"{record.cwd}/x", [root]))[:1]
    declared = inputs.declared(found.note)
    names_a_note = any(target.kind == "note" for one in declared for target in one.targets)
    vault = reader._Files(config.vault_path, view) if names_a_note else None
    named = []
    for one in declared:
        notes = [vault.find(target.path, found.note.rel, (".md",)) for target in one.targets if target.kind == "note"] if vault else []
        named.append((one.label, frozenset(same_path_key(rel) for rel in notes if rel),
                      tuple(_pattern(target.path) for target in one.targets if target.kind == "repo")))
    return _Project(checkout, roots, tuple(named))


def _pattern(path: str) -> re.Pattern[str]:
    """What a repo target stands for, `vN` in it for any version."""
    return re.compile("/".join("v[0-9]{1,6}" if part == "vN" else re.escape(same_path_key(part)) for part in path.split("/")))


class _Subagents:
    """The session's subagents, by the call each belongs to, as one viewer
    may see them. A result of before the latest compaction isn't in the
    context any more: its subagent is only counted, as is one whose call
    nobody knows when it wrote nothing since."""

    def __init__(self, session: KeptSession, place: sessions._Vault, shown: _Shown) -> None:
        self._calls, self._place, self._shown, self._now = session.record.subagents, place, shown, dt.datetime.now(dt.timezone.utc)
        turns = session.record.turns
        self._compacted_at = turns[0]["at"] if turns and turns[0]["kind"] == "compacted" else ""
        self._found = [self._at_its_skill(one) for one in subagents.of(session.bound.transcript, session.bound.config_dir)]
        self._by_call: dict[str, list[Subagent]] = {}
        for one in sorted(self._found, key=lambda one: (one.is_nested, one.began)):
            self._by_call.setdefault(one.call, []).append(one)

    def _at_its_skill(self, one: Subagent) -> Subagent:
        """With the call of the skill it began under, when that was only one."""
        calls = [] if one.call else [call for call, its in self._calls.items() if its.ran and its.ran[0] <= one.began <= its.ran[1]]
        return replace(one, call=calls[0]) if len(calls) == 1 else one

    def has(self, call: str | None) -> bool:
        """Also one that has no file yet and no end."""
        return call in self._by_call or bool(call and self.state(call))

    def state(self, call: str) -> dict[str, str]:
        """How the subagent of a call without an end stands: `running`, or
        `unknown` when it has stood still for too long. Nothing for one that
        ended."""
        one = self._calls.get(call)
        if one is None or not one.is_open:
            return {}
        return {"state": "running" if subagents.is_moving(one, self._by_call.get(call, []), self._now) else "unknown"}

    def of(self, call: str) -> list[dict[str, Any]]:
        """The window of the subagent this call started, and those of the
        ones that it started itself."""
        return [{**self._window(one), **({"nested": True, **self._text(one.description)} if one.is_nested else {})} for one in self._by_call.get(call, [])]

    def running_in(self, turn: int) -> dict[str, Any]:
        """Those that the context holds no result of yet and whose call the
        turn made, also when they wrote nothing yet."""
        rows = [{"name": one.name, **self._text(one.says), **self.state(call), "own": self.of(call)} for call, one in self._calls.items() if one.turn == turn]
        return {"running": rows} if rows else {}

    def others(self) -> dict[str, Any]:
        """Those whose call nobody knows, the newest first."""
        lost = [one for one in self._found if one.call not in self._calls and not self._is_compacted(one)]
        return {"others": {"items": [{**self._text(one.description or one.type), "own": [self._window(one)]} for one in lost[:ROWS_KEPT]],
                           "more": max(len(lost) - ROWS_KEPT, 0)}} if lost else {}

    def compacted(self) -> dict[str, Any]:
        """How many went with a compaction, those that they started too."""
        count = sum(map(self._is_compacted, self._found))
        return {"compacted_subagents": count} if count else {}

    def _is_compacted(self, one: Subagent) -> bool:
        call = self._calls.get(one.call)
        return call.is_compacted if call else one.wrote < self._compacted_at

    def _text(self, said: str) -> dict[str, Any]:
        return self._shown.item({"target": said, "target_kind": "text"}) if said else {}

    def _window(self, one: Subagent) -> dict[str, Any]:
        """The most its context held and the files it read, in the order it
        read them, then those that were `loaded` for it, `FILES_KEPT` at most
        together. Of each, those that the viewer isn't told of come last, so
        that they take the place of none."""
        opened = {self._key(path): self._file(one, path) for path in one.reads if path not in one.loaded}
        loaded = {key: self._file(one, path) for path in one.reads if path in one.loaded and (key := self._key(path)) not in opened}
        files, others = (sorted(found.values(), key=lambda path: path in (HIDDEN_NOTE, HIDDEN_FILE)) for found in (opened, loaded))
        listed = others[:max(FILES_KEPT - len(files), 0)]
        return {"tokens": one.tokens, "read": len(files), "files": files[:FILES_KEPT], **({"loaded": listed} if listed else {}),
                "more": max(len(files) + len(others) - FILES_KEPT, 0)}

    def _key(self, path: str) -> str:
        """What two spellings of one file share."""
        # platform: Claude Code's read tool keeps a path as it was given, on Windows with `/` or `\` and either case (2.1.353). Only there does a path's text alone say where a `..` leads.
        is_of_windows = shellfiles.system_of(path) is ntpath
        return same_path_key(self._place.relative(path) or (ntpath.normpath(path) if is_of_windows else path))

    def _file(self, one: Subagent, path: str) -> str:
        """As `_file` tells one that the session's own shell read; it lies
        where one of its ways surely leads."""
        ways = one.by_shell.get(path)
        if ways is None:
            return self._shown.path(self._place.relative(path) or path)
        found = (_where(way.placed if self._shown.view else way.named, self._place, self._shown) for way in ways)
        return self._shown.path(next(filter(None, found), "") or _unplaced(ways[0].named, self._shown))


def _turn(turn: sessions.Turn, place: sessions._Vault, project: _Project, shown: _Shown, theirs: _Subagents) -> dict[str, Any]:
    """One turn with its `ROWS_KEPT` largest rows, those with a subagent's
    window first of all, in the order they came in; `count` and `tokens` are
    of all of them."""
    rows = _merged([shown.item(_row(_placed(item, place, shown), project, shown, theirs)) for item in turn["items"]])
    largest = set(sorted(range(len(rows)), key=lambda n: ("call" not in rows[n], -rows[n]["tokens"]))[:ROWS_KEPT])
    says = shown.view is None and turn["kind"] in ("prompt", "relay", "notice", "task")
    return {"at": turn["at"], "kind": turn["kind"], **({"text": turn["text"]} if says else {}),
            "tokens": sum(row["tokens"] for row in rows), "source": "estimate", "count": len(rows),
            "more": max(len(rows) - ROWS_KEPT, 0), "items": [_with_its_window(row, theirs) for n, row in enumerate(rows) if n in largest]}


def _with_its_window(row: dict[str, Any], theirs: _Subagents) -> dict[str, Any]:
    if "call" not in row:
        return row
    return {**{key: value for key, value in row.items() if key != "call"}, **theirs.state(row["call"]), "own": theirs.of(row["call"])}


def _placed(item: dict[str, Any], place: sessions._Vault, shown: _Shown) -> dict[str, Any]:
    """An item as `sessions._placed` has it, with every path beside its
    target placed too."""
    more: dict[str, Any] = {}
    if "named_by" in item:
        more["named_by"] = sessions._placed(item["named_by"], place)
    if "files" in item:
        more["files"] = [_file(one, item["shell"], place, shown) for one in item["shell"].opened]
    return {**sessions._placed(item, place), **more}


def _file(one: shellfiles.Read, shell: sessions.ShellCall, place: sessions._Vault, shown: _Shown) -> str:
    """A file that a shell command read. One that it may have read elsewhere
    is `HIDDEN_FILE` to an account: its name is a guess, and what it guesses
    at can be a file the account may not know of. The personal account reads
    the guess, and of a file without a place the name alone, in quotes: it is
    no path, and the page makes no link of it."""
    return _where(shell.placed.get(one.path) if shown.view else one, place, shown) or _unplaced(one, shown)


def _where(found: shellfiles.Read | None, place: sessions._Vault, shown: _Shown) -> str:
    """The path of a file that lies where it seems to, "" for any other."""
    return place.relative(found.path) or found.path if found and found.path and shown.is_right(found) else ""


def _unplaced(one: shellfiles.Read, shown: _Shown) -> str:
    name = re.split(r"[\\/]", one.given)[-1]
    return HIDDEN_FILE if shown.view else f'"{name}"'


def _row(item: dict[str, Any], project: _Project, shown: _Shown, theirs: _Subagents) -> dict[str, Any]:
    """An item as a row, with the label of the input that a file the viewer
    is told of was, and the `call` that a subagent is known of."""
    kept = ("name", "kind", "tokens", "target", "target_kind", "files", "named_by")
    paths = [item["target"]] if item.get("target_kind") == "path" else []
    declared = project.input_of(list(filter(shown.is_told, [*paths, *item.get("files", [])])))
    return {**{key: item[key] for key in kept if key in item}, "times": 1,
            **{key: value for key, value in item.get("cause", {}).items() if key != "turn"},
            **({"input": declared} if declared else {}), **({"call": item["call"]} if theirs.has(item.get("call")) else {})}


def _merged(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows that say the same but for their tokens as one, where the
    first stood."""
    kept: dict[str, dict[str, Any]] = {}
    for row in rows:
        said = str(sorted((key, value) for key, value in row.items() if key not in ("tokens", "times")))
        one = kept.setdefault(said, {**row, "tokens": 0, "times": 0})
        one["tokens"] += row["tokens"]
        one["times"] += 1
    return list(kept.values())
