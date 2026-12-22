"""`prompt`, and the lines a session start adds: what the session's project
note declares under `### Inputs`, named for the model to read (v20 D2 to D4)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from erudition import dailynote, inputs
from erudition.access import AccountView
from erudition.config import EruditionConfig, from_machine
from erudition.hook_account import err, load_scope, prompt_context, scoped_error
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError
from erudition.vault import Vault

if TYPE_CHECKING:
    from erudition import lint

FOLDER = "hints"
KEEP_DAYS = 60
MAX_HINTS = 3
MAX_ALWAYS = 5
MAX_ALWAYS_BYTES = 600
MAX_READ = 1_000_000
_TASK_REPORT = "<task-notification"


@dataclass(frozen=True)
class _Kept:
    """What a session's state file holds. `given`: the inputs it was given,
    each by its `_key`. `repo` and `zone`: the repo that the session's start
    judged and its zone, both empty for one its account could not read."""

    given: tuple[str, ...] = ()
    repo: str = ""
    zone: str = ""


class _Declared:
    """The inputs of the project that the session's folder belongs to, and
    their targets as its account may read them. `zone` is the repo's by
    `zone_of`, empty when the account may not read it: none of the repo's
    files is then named."""

    def __init__(self, config: EruditionConfig, hook_input: dict, view: AccountView | None,
                 zone_of: Callable[[str], str | None]):
        from erudition import projectnote, sessionrepo

        folder = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd()
        found = sessionrepo.of(config, folder, view)
        self.vault, self._view = config.vault_path, view
        self.inputs = inputs.declared(found.note) if found else []
        self.project = Path(found.note.rel).stem if found else ""
        self.repo = found.repo if found and self.inputs else ""
        zone = zone_of(self.repo) if view and self.repo else None
        self.zone = zone if view and zone and view.table.accounts[view.account].allows(zone, "read") else ""
        checkout = projectnote.repo_of(Vault.of(config).manifest, folder)[1]
        self._checkout = checkout if view is None or self.zone else None

    @cached_property
    def _files(self) -> lint.Resolver:
        from erudition import lint

        return lint.Resolver(lint.file_mtimes(self.vault))

    def targets(self, declared: inputs.Input) -> list[str]:
        """The input's targets as they are to be read, without those that
        aren't there or aren't the account's to read."""
        named = (self._note(target) if target.kind == "note" else self._file(target) for target in declared.targets)
        return [said for said in named if said]

    def _note(self, target: inputs.Target) -> str | None:
        rel = self._files.resolve_among(target.path, lambda rel: self._view is None or self._view.may(rel, "read"))
        return f"[[{target.path}{_part(self.vault / rel, target.heading)}]]" if rel else None

    def _file(self, target: inputs.Target) -> str | None:
        path = inputs.versioned(target.path, self._checkout) if self._checkout else None
        return f"`{path}{_part(self._checkout / path, target.heading)}`" if self._checkout and path else None


def _part(file: Path, heading: str) -> str:
    """`#heading` when the markdown file has it, else nothing."""
    if not heading or file.suffix.lower() != ".md":
        return ""
    return f"#{heading}" if inputs.holds_heading(_start_of(file), heading) else ""


def _start_of(file: Path) -> str:
    """The first `MAX_READ` characters of a file, nothing for one that can't
    be read or isn't a regular file: a prompt would wait at a pipe until
    somebody wrote to it."""
    try:
        if not file.is_file():
            return ""
        with file.open(encoding="utf-8", errors="replace") as opened:
            return opened.read(MAX_READ)
    except OSError:
        return ""


def _judged_zone(config: EruditionConfig, view: AccountView, repo: str) -> str | None:
    """The zone the repo is in by git's own answer on its origin."""
    from erudition import denyrules

    root = Path((Vault.of(config).manifest.current_host()[1] or {})["projects_root"]).expanduser()
    return denyrules.folder_zone(view.table, root / repo, root, config.vault_path)


def prompt(hook_input: dict) -> dict:
    return _at_prompt(from_machine(), hook_input, None)


def scope_prompt(name: str, hook_input: dict) -> dict:
    config, _, view = load_scope(name, "prompt")
    return _at_prompt(config, hook_input, view)


def _at_prompt(config: EruditionConfig, hook_input: dict, view: AccountView | None) -> dict:
    """The lines for the prompt's inputs this session hasn't been given, and
    the note of having given them, kept first: a crash in between costs a
    hint and repeats none. An account's repo is in the zone that the start
    kept for it: to judge it again would start git, and maybe ssh."""
    said, state = hook_input.get("prompt"), _state(config.vault_path, hook_input)
    if not isinstance(said, str) or said.lstrip().startswith(_TASK_REPORT) or state is None:
        return {}
    kept = _kept(state)
    words = inputs.prompt_words(said)
    here = _Declared(config, hook_input, view, lambda repo: kept.zone if kept.repo == repo else None)
    given = [*kept.given]
    lines: list[str] = []
    for declared in here.inputs:
        word, key = inputs.matched(declared, words), _key(declared)
        if word is None or key in given or len(lines) == MAX_HINTS:
            continue
        if line := inputs.hint_line(here.project, word, here.targets(declared), declared.why):
            given.append(key)
            lines.append(line)
    if not lines:
        return {}
    _keep(config.vault_path, state, replace(kept, given=tuple(given)))
    return prompt_context("\n".join(lines))


def _state(vault: Path, hook_input: dict) -> Path | None:
    """The file that holds what the session was given; None when the hook
    input names no session."""
    session = hook_input.get("session_id")
    if not isinstance(session, str) or not session:
        return None
    return vault / dailynote.WORKDIR / FOLDER / f"{_hash(session)}.json"


def _kept(state: Path) -> _Kept:
    """Nothing for a file of any other shape."""
    try:
        held = json.loads(_start_of(state))
    except (ValueError, RecursionError):
        return _Kept()
    if not isinstance(held, dict):
        return _Kept()
    given, repo, zone = held.get("given"), held.get("repo"), held.get("zone")
    return _Kept(tuple(key for key in given if isinstance(key, str)) if isinstance(given, list) else (),
                 *((repo, zone) if isinstance(repo, str) and isinstance(zone, str) else ()))


def _keep(vault: Path, state: Path, kept: _Kept) -> None:
    """Replace the state in one rename; nothing to hold is no file. Written
    at every start, so one in use isn't dropped for its age."""
    if kept == _Kept():
        state.unlink(missing_ok=True)
        return
    held = {"given": kept.given} | ({"repo": kept.repo, "zone": kept.zone} if kept.zone else {})
    dailynote.write_atomic(vault, state, json.dumps(held) + "\n")
    _drop_old(state.parent)


def _key(declared: inputs.Input) -> str:
    return _hash(json.dumps([declared.label, *(target.said for target in declared.targets)]))


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode(errors="surrogatepass")).hexdigest()[:24]


def _drop_old(folder: Path) -> None:
    oldest = time.time() - KEEP_DAYS * 86400
    for path in folder.iterdir():
        with contextlib.suppress(OSError):
            if path.stat().st_mtime < oldest:
                path.unlink()


def at_start(config: EruditionConfig, hook_input: dict, view: AccountView | None = None) -> list[str]:
    """The lines a session start adds: the `always:` inputs. After a
    compaction the session's `when` inputs are news again, and every start
    judges an account's repo for the prompts to come, forgetting the last
    answer first: one that fails half-way leaves none. Never raises: the
    start's other lines go out without these. A manifest or interface that
    doesn't parse is left to the lines before these and to `prompt`, which
    says so at every prompt."""
    try:
        state = _state(config.vault_path, hook_input)
        kept = _kept(state) if state else _Kept()
        unjudged = _Kept(() if hook_input.get("source") == "compact" else kept.given)
        if state and unjudged != kept:
            _keep(config.vault_path, state, unjudged)
        here = _Declared(config, hook_input, view, lambda repo: _judged_zone(config, view, repo) if view else None)
        if state:
            _keep(config.vault_path, state, replace(unjudged, repo=here.repo if here.zone else "", zone=here.zone))
        return _always(here)
    except (ManifestError, InterfaceError):
        return []
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        shown = scoped_error(exc, view.account, "session-start", config.vault_path) if view else exc
        err(f"declared inputs not named: {shown}")
        return []


def _always(here: _Declared) -> list[str]:
    """The block with as many whole lines as fit, and how many are left out."""
    lines = [f"- {', '.join(named)}" + (f": {declared.why}" if declared.why else "")
             for declared in here.inputs if declared.label == "always" and (named := here.targets(declared))]
    for count in range(min(len(lines), MAX_ALWAYS), -1, -1) if lines else ():
        rest = [f"- {len(lines) - count} more in [[{here.project}]]"] if count < len(lines) else []
        block = [f"Declared in [[{here.project}]] for every session, read what you need:", *lines[:count], *rest]
        if len("\n".join(block).encode()) <= MAX_ALWAYS_BYTES:
            return block
    return []
