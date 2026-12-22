"""`prompt`, and the lines a session start adds: what the session's project
note declares under `### Inputs`, named for the model to read (v20 D2 to D4)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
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
_TASK_REPORT = "<task-notification"


class _Declared:
    """The inputs of the project that the session's folder belongs to, and
    their targets as its account may read them."""

    def __init__(self, config: EruditionConfig, hook_input: dict, view: AccountView | None):
        from erudition import projectnote, sessionrepo

        folder = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd()
        found = sessionrepo.of(config, folder, view)
        self.vault, self._view = config.vault_path, view
        self.inputs = inputs.declared(found.note) if found else []
        self.project = Path(found.note.rel).stem if found else ""
        self._repo = found.repo if found else ""
        self._manifest = Vault.of(config).manifest
        self._found_in = projectnote.repo_of(self._manifest, folder)[1]

    @cached_property
    def _files(self) -> lint.Resolver:
        from erudition import lint

        return lint.Resolver(lint.file_mtimes(self.vault))

    @cached_property
    def _checkout(self) -> Path | None:
        """The session's own checkout of the repo, a worktree included; None
        for a repo its account may not read."""
        if self._view is None:
            return self._found_in
        from erudition import denyrules

        root = Path((self._manifest.current_host()[1] or {})["projects_root"]).expanduser()
        repo, table = root / self._repo, self._view.table
        zone = denyrules._survey_zone(table, repo, _origin(repo), root, self.vault, denyrules.live_hints(self.vault))
        return self._found_in if zone and table.accounts[self._view.account].allows(zone, "read") else None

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
    try:
        text = file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return f"#{heading}" if inputs.holds_heading(text, heading) else ""


def _origin(repo: Path) -> str | None:
    """The `origin` URL as the repo's own `.git/config` writes it, read
    without running git at each prompt. One that git would rewrite or
    include from elsewhere is in no account's zone."""
    try:
        lines = (repo / ".git/config").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    is_origin = False
    for line in map(str.strip, lines):
        name, _, value = line.partition("=")
        if line.startswith("["):
            is_origin = line == '[remote "origin"]'
        elif is_origin and name.strip().lower() == "url":
            return value.strip().strip('"')
    return None


def prompt(hook_input: dict) -> dict:
    return _at_prompt(from_machine(), hook_input, None)


def scope_prompt(name: str, hook_input: dict) -> dict:
    config, _, view = load_scope(name, "prompt")
    return _at_prompt(config, hook_input, view)


def _at_prompt(config: EruditionConfig, hook_input: dict, view: AccountView | None) -> dict:
    """The lines for the prompt's inputs this session hasn't been given, and
    the note of having given them, kept first: a crash in between costs a
    hint and repeats none."""
    said, state = hook_input.get("prompt"), _state(config.vault_path, hook_input)
    if not isinstance(said, str) or said.lstrip().startswith(_TASK_REPORT) or state is None:
        return {}
    words, here = inputs.prompt_words(said), _Declared(config, hook_input, view)
    given = _given(state)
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
    dailynote.write_atomic(config.vault_path, state, json.dumps({"given": given}) + "\n")
    _drop_old(state.parent)
    return prompt_context("\n".join(lines))


def _state(vault: Path, hook_input: dict) -> Path | None:
    """The file that holds what the session was given; None when the hook
    input names no session."""
    session = hook_input.get("session_id")
    if not isinstance(session, str) or not session:
        return None
    return vault / dailynote.WORKDIR / FOLDER / f"{_hash(session)}.json"


def _given(state: Path) -> list[str]:
    given = dailynote.read_json(state).get("given")
    return [key for key in given if isinstance(key, str)] if isinstance(given, list) else []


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
    compaction the session's `when` inputs are news again. Never raises: the
    start's other lines go out without these. A manifest or interface that
    doesn't parse is left to the lines before these and to `prompt`, which
    says so at every prompt."""
    try:
        if hook_input.get("source") == "compact" and (state := _state(config.vault_path, hook_input)):
            state.unlink(missing_ok=True)
        return _always(_Declared(config, hook_input, view))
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
