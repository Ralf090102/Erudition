"""How a thread's context came to hold what it holds (v20/03): its turns, and
in each what came in and what brought it. No HTTP here, and nothing is
stored."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from erudition import inputs, projectnote, reader, roadmap, sessionrepo, sessions, threadpage
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError, same_path_key
from erudition.threadpage import HIDDEN_NOTE, KeptSession
from erudition.transcript import _inside
from erudition.vault import Vault

TURNS_KEPT = 40
ROWS_KEPT = 60
HIDDEN_FILE = "a file"
_UNREADABLE = (ManifestError, InterfaceError, OSError, UnicodeDecodeError)


def document(config: EruditionConfig, session: KeptSession, view: AccountView | None) -> dict[str, Any] | None:
    """The turns of `session`, the newest first, as `view` may see them; None
    from a program that keeps no steps."""
    turns = sessions.loads(session.provider, session.record, session.split)
    if turns is None:
        return None
    place, project = sessions._Vault(config.vault_path), _project(config, session.record, view)
    shown = _Shown(config, session, view, project.roots)
    return {"turns": [_turn(turn, place, project, shown) for turn in turns[: -TURNS_KEPT - 1 : -1]],
            "earlier": max(len(turns) - TURNS_KEPT, 0), "compactions": session.record.compactions}


class _Shown(threadpage.Shown):
    """Items with what brought them in, as one viewer may see them. A path
    outside the vault is said to an account only when it lies under `roots`,
    where its session's repo is, in the account's own config folder, or in a
    repo of a zone it may read; any other is `HIDDEN_FILE`. A skill is named
    where its call's text is, and what named a file is left out when it is a
    file or note the viewer may not know of."""

    def __init__(self, config: EruditionConfig, session: KeptSession, view: AccountView | None, roots: tuple[str, ...]) -> None:
        super().__init__(config.vault_path, view)
        self.declared, self.own_roots = Vault.of(config), roots
        self.config_dir = str(session.bound.config_dir)
        self.may_read: dict[str, bool] = {}
        self.may_read_repo: dict[str, bool] = {}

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
        if self.view is None or self._relative(path) is not None or self._is_open(path, self.view):
            return super().path(path)
        return HIDDEN_FILE

    def _is_open(self, path: str, view: AccountView) -> bool:
        if ".." in re.split(r"[\\/]", path):
            return False
        if sessionrepo.repo_path(path, self.own_roots) or _inside(path, self.config_dir):
            return True
        folder = os.path.dirname(path)
        if folder not in self.may_read:
            self.may_read[folder] = self._may_read_repo_of(folder, view)
        return self.may_read[folder]

    def _may_read_repo_of(self, folder: str, view: AccountView) -> bool:
        try:
            manifest = self.declared.manifest
        except _UNREADABLE:
            return False
        repo, _ = projectnote.repo_of(manifest, folder)
        if repo is None:
            return False
        if repo not in self.may_read_repo:
            root = Path((manifest.current_host()[1] or {})["projects_root"]).expanduser()
            self.may_read_repo[repo] = roadmap._may_read(root / repo, root, self.declared.path, view)
        return self.may_read_repo[repo]


@dataclass(frozen=True)
class _Project:
    """What is known of the project a thread is on: `roots`, where its repo's
    files lie (`sessionrepo.roots`), and what its inputs name, each with its
    label: `notes` by vault path, `files` by a pattern for a repo path. Both
    are in the form paths are compared in."""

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
    """The project of a session as `view` may read it; nothing is known of
    one that can't be read."""
    try:
        found = sessionrepo.of(config, record.cwd, view)
        roots = sessionrepo.roots(config, found.repo, record.cwds) if found else ()
    except _UNREADABLE:
        return _Project()
    if found is None:
        return _Project()
    declared = inputs.declared(found.note)
    names_a_note = any(target.kind == "note" for one in declared for target in one.targets)
    vault = reader._Files(config.vault_path, view) if names_a_note else None
    named = []
    for one in declared:
        notes = [vault.find(target.path, found.note.rel, (".md",)) for target in one.targets if target.kind == "note"] if vault else []
        named.append((one.label, frozenset(same_path_key(rel) for rel in notes if rel),
                      tuple(_pattern(target.path) for target in one.targets if target.kind == "repo")))
    return _Project(roots, tuple(named))


def _pattern(path: str) -> re.Pattern[str]:
    """What a repo target stands for, `vN` in it for any version."""
    return re.compile("/".join("v[0-9]{1,6}" if part == "vN" else re.escape(same_path_key(part)) for part in path.split("/")))


def _turn(turn: sessions.Turn, place: sessions._Vault, project: _Project, shown: _Shown) -> dict[str, Any]:
    """One turn with its `ROWS_KEPT` largest rows, in the order they came
    in; `count` and `tokens` are of all of them."""
    rows = _merged([shown.item(_row(_placed(item, place), project)) for item in turn["items"]])
    largest = set(sorted(range(len(rows)), key=lambda n: -rows[n]["tokens"])[:ROWS_KEPT])
    says = shown.view is None and turn["kind"] in ("prompt", "relay", "task")
    return {"at": turn["at"], "kind": turn["kind"], **({"text": turn["text"]} if says else {}),
            "tokens": sum(row["tokens"] for row in rows), "source": "estimate", "count": len(rows),
            "more": max(len(rows) - ROWS_KEPT, 0), "items": [row for n, row in enumerate(rows) if n in largest]}


def _placed(item: dict[str, Any], place: sessions._Vault) -> dict[str, Any]:
    """An item as `sessions._placed` has it, with every path beside its
    target placed too."""
    more: dict[str, Any] = {}
    if "named_by" in item:
        more["named_by"] = sessions._placed(item["named_by"], place)
    if "files" in item:
        more["files"] = [place.relative(path) or path for path in item["files"]]
    return {**sessions._placed(item, place), **more}


def _row(item: dict[str, Any], project: _Project) -> dict[str, Any]:
    kept = ("name", "kind", "tokens", "target", "target_kind", "files", "named_by")
    paths = [item["target"]] if item.get("target_kind") == "path" else []
    declared = project.input_of([*paths, *item.get("files", [])])
    return {**{key: item[key] for key in kept if key in item}, "times": 1,
            **{key: value for key, value in item.get("cause", {}).items() if key != "turn"},
            **({"input": declared} if declared else {})}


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
