"""`prompt`, and the lines a session start adds: what the session's project
note declares under `### Inputs`, named for the model to read (v20 D2 to D4),
and what came into the vault since the session began (v23 D14)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from erudition import arrivals, dailynote, hook_account, inputs
from erudition.access import AccountView
from erudition.config import EruditionConfig, from_machine
from erudition.hook_account import err, load_scope, prompt_context, scoped_error
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError
from erudition.records import record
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
    judged and its zone, both empty for one its account could not read;
    `mark`: of the rights that judged it (`rights_mark`), and under others it
    counts for nothing. `seen`: how far the session was told of what came in,
    None before it was ever looked at, `was_told` whether it was told of any,
    and `troubles` those it was told of that still last. `start`: the last
    start that couldn't read the file and is taken in (`_beside`)."""

    given: tuple[str, ...] = ()
    repo: str = ""
    zone: str = ""
    mark: str = ""
    seen: arrivals.Mark | None = None
    was_told: bool = False
    troubles: tuple[str, ...] = ()
    start: str = ""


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
    """What came in since the session was last told, then the lines for the
    prompt's inputs it hasn't been given, and the note of having told and
    given them, kept first: a crash in between costs a line and repeats none.
    What can't be read for a moment is told at a later message, and an input
    is given with the next one that has its word.
    An account's repo is in the zone that the start kept for it, as long as
    the rights are those it was judged by: to judge it again would start git,
    and maybe ssh."""
    said, state = hook_input.get("prompt"), _state(config.vault_path, hook_input)
    if not isinstance(said, str) or said.lstrip().startswith(_TASK_REPORT) or state is None:
        return {}
    vault, before = config.vault_path, _kept(state)
    if before is None:
        return {}
    mark = arrivals.now(vault, view.account if view else None)
    kept, news = _told_all(before, mark if before.seen or mark != arrivals.NOTHING else None, view)
    lasting, is_all = arrivals.troubles(vault)
    unknown = [one for one in lasting if one.id not in before.troubles and not one.is_tried_again and not _is_over(vault, one)]
    words = inputs.prompt_words(said)
    here = _Declared(config, hook_input, view, lambda repo: _zone_kept(config, kept, repo))
    given = [*kept.given]
    hints: list[str] = []
    for declared in here.inputs:
        word, key = inputs.matched(declared, words), _key(declared)
        if word is None or key in given or len(hints) == MAX_HINTS:
            continue
        if line := inputs.hint_line(here.project, word, here.targets(declared), declared.why):
            given.append(key)
            hints.append(line)
    told = [one.id for one in lasting if one.id in before.troubles or not one.is_tried_again]
    kept = replace(kept, given=tuple(given), troubles=_known(before, told, is_all))
    if kept != before:
        _keep(vault, state, kept)
    for one in unknown:
        arrivals.was_told(vault, one)
    lines = [*news, *said_of([one.said for one in unknown], view, hook_account.is_in_the_vault(hook_input, vault)), *hints]
    return prompt_context("\n".join(lines)) if lines else {}


def _zone_kept(config: EruditionConfig, kept: _Kept, repo: str) -> str | None:
    return kept.zone if kept.mark and kept.repo == repo and kept.mark == hook_account.rights_mark(config) else None


def _told_all(kept: _Kept, mark: arrivals.Mark | None, view: AccountView | None) -> tuple[_Kept, list[str]]:
    """What to keep of the session once it is told of all that came in up to
    `mark`, and the line that tells it. One that was never looked at begins
    here; without a `mark` it stays where it was."""
    if mark is None:
        return kept, []
    count = arrivals.between(kept.seen, mark) if kept.seen else 0
    news = [arrivals.news(count, view.account if view else None, not kept.was_told)] if count else []
    return replace(kept, seen=mark, was_told=kept.was_told or count > 0), news


def _known(before: _Kept, told: list[str], is_all: bool) -> tuple[str, ...]:
    """The troubles that a session knows. Those it knew before last on where
    not all could be read."""
    return tuple(told) if is_all else (*before.troubles, *(id for id in told if id not in before.troubles))


def _is_over(vault: Path, trouble: arrivals.Trouble) -> bool:
    """A merge that failed is over once the branch holds what was fetched:
    whoever merged it by hand tells nobody. git has less time for it than the
    hook has for the message."""
    if trouble.step != "merge":
        return False
    from erudition import git_utils

    return (git_utils.git_output(vault, "rev-list", "--count", "HEAD..@{u}", timeout=2) or "").strip() == "0"


def said_of(troubles: list[str], view: AccountView | None, is_in_the_vault: bool) -> list[str]:
    """What kept notes out, in the words for this session: a work account's
    fixed ones, and in a repo that it was the vault."""
    if view:
        return hook_account.scope_sync_status([*map(arrivals.in_the_vaults_words, troubles)])
    if is_in_the_vault:
        return [*map(arrivals.in_the_vaults_words, troubles)]
    return [f"⚠️ Vault not pulled: {' '.join(said.removeprefix('⚠️ ').split())}" for said in troubles]


@record(frozen=True)
class Arrived:
    """Where a session stands with the other machines' notes when it starts.
    `news`: for one that goes on, resumed or compacted, of all that came in
    since it was last told. `troubles`: as `arrivals` keeps them.
    `tried_again`: what failed before and may work by now."""

    goes_on: bool
    news: list[str]
    troubles: list[str]
    tried_again: list[str]


def at_arrival(vault: Path, hook_input: dict, view: AccountView | None, own: list[str]) -> Arrived:
    """To be asked right after the start's own merge and before anything is
    read: what comes in later may be missing in what is read. `own`: what that
    merge failed with, said by every start as ever. Of what an earlier program
    failed with, only what no message told: a setup may have no `prompt`.
    That a fetch failed is said as what it is by then, the last one's end.
    Where the session stood can't always be read. It had begun then, and its
    next message tells it all but `own`."""
    state = _state(vault, hook_input)
    held = _kept(state) if state else None
    before, is_unknown = held or _Kept(), state is not None and held is None
    kept, news = _told_all(before, arrivals.now(vault, view.account if view else None), view)
    lasting, is_all = arrivals.troubles(vault)
    untold = [one for one in lasting if one.said in own or not (is_unknown or one.was_told or one.id in before.troubles or _is_over(vault, one))]
    said, tried_again = ([one for one in untold if one.is_tried_again is which] for which in (False, True))
    known = {*before.troubles, *(one.id for one in said)}
    kept = replace(kept, troubles=_known(before, [one.id for one in lasting if one.id in known], is_all))
    if state and held and kept != before:
        with contextlib.suppress(OSError):
            _keep(vault, state, kept)
    for one in said:
        if one.step == "cut-off":
            arrivals.was_told(vault, one)
    return Arrived(is_unknown or before.seen is not None, news, [*own, *(one.said for one in said if one.said not in own)], [one.in_the_past for one in tried_again])


def _state(vault: Path, hook_input: dict) -> Path | None:
    """The file that holds what the session was given; None when the hook
    input names no session."""
    session = hook_input.get("session_id")
    if not isinstance(session, str) or not session:
        return None
    return vault / dailynote.WORKDIR / FOLDER / f"{_hash(session)}.json"


def _beside(state: Path) -> Path:
    """The file of the last start that couldn't read the state: an id, and
    whether the session was compacted. Whoever reads the state does for that
    start what it does itself (`_anew`), until the state names the id. So
    neither file has to be written or removed in time with the other."""
    return state.with_suffix(".start")


def _leave_beside(vault: Path, state: Path, is_compacted: bool) -> None:
    """A compaction that an earlier start left there holds on, also where
    that can't be read: a hint given twice is better than one never given."""
    try:
        was_compacted = dailynote.json_to_change(_beside(state), arrivals.READ_WAIT_SECONDS).get("compacted") is True
    except OSError:
        was_compacted = True
    left = {"id": secrets.token_hex(8), "compacted": is_compacted or was_compacted}
    dailynote.write_atomic(vault, _beside(state), json.dumps(left) + "\n")


def _anew(kept: _Kept, is_compacted: bool) -> _Kept:
    """What holds on when the session starts again, before its repo is judged."""
    return replace(kept, given=() if is_compacted else kept.given, repo="", zone="", mark="")


def _kept(state: Path) -> _Kept | None:
    """Nothing for a file of any other shape or size, None while another
    program holds it: what it says isn't known then."""
    try:
        is_one = state.is_file() and state.stat().st_size <= MAX_READ
        held = dailynote.json_to_change(state, arrivals.READ_WAIT_SECONDS) if is_one else {}
        left = dailynote.json_to_change(_beside(state), arrivals.READ_WAIT_SECONDS)
    except OSError:
        return None
    judged = [one for name in ("repo", "zone", "mark") if isinstance(one := held.get(name), str)]
    repo, zone, mark = judged if len(judged) == 3 else ("", "", "")
    start = one if isinstance(one := held.get("start"), str) else ""
    kept = _Kept(_texts(held.get("given")), repo, zone, mark, _seen(held.get("seen")), held.get("told") is True, _texts(held.get("troubles")), start)
    if not isinstance(id := left.get("id"), str) or id == start:
        return kept
    return replace(_anew(kept, left.get("compacted") is True), start=id)


def _texts(held: object) -> tuple[str, ...]:
    return tuple(one for one in held if isinstance(one, str)) if isinstance(held, list) else ()


def _seen(held: object) -> arrivals.Mark | None:
    if not isinstance(held, list) or len(held) != 2 or not isinstance(held[0], str) or type(held[1]) is not int:
        return None
    return held[0], held[1]


def _keep(vault: Path, state: Path, kept: _Kept) -> None:
    """Replace the state in one rename; nothing to hold is no file. Written
    at every start, so one in use isn't dropped for its age. The old ones go
    when a new one comes: each session leaves one, and a look at them all at
    every message would be felt."""
    if replace(kept, start="") == _Kept():
        state.unlink(missing_ok=True)
        return
    judged = {"repo": kept.repo, "zone": kept.zone, "mark": kept.mark} if kept.zone else {}
    told = {"seen": kept.seen, "told": kept.was_told} if kept.seen else {}
    lasting = {"troubles": kept.troubles} if kept.troubles else {}
    begun = {"start": kept.start} if kept.start else {}
    is_new = not state.exists()
    dailynote.write_atomic(vault, state, json.dumps({"given": kept.given, **judged, **told, **lasting, **begun}) + "\n")
    if is_new:
        _drop_old(state.parent)


def _key(declared: inputs.Input) -> str:
    return _hash(json.dumps([declared.label, *(target.said for target in declared.targets)]))


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode(errors="surrogatepass")).hexdigest()[:24]


def _drop_old(folder: Path) -> None:
    oldest = time.time() - KEEP_DAYS * 86400
    with os.scandir(folder) as states:
        for state in states:
            with contextlib.suppress(OSError):
                if state.stat().st_mtime < oldest:
                    os.unlink(state)


def at_start(config: EruditionConfig, hook_input: dict, view: AccountView | None = None) -> list[str]:
    """The lines a session start adds: the `always:` inputs. After a
    compaction the session's `when` inputs are news again, and every start
    judges an account's repo for the prompts to come, forgetting the last
    answer first: one that fails half-way leaves none. Where another program
    holds the state, the last answer is forgotten by a file beside it, and
    this one isn't kept. The answer is kept with
    the mark of the rights it was judged by, so they are read here once more,
    and not if they change meanwhile. Never raises: the
    start's other lines go out without these. A manifest or interface that
    doesn't parse is left to the lines before these and to `prompt`, which
    says so at every prompt."""
    try:
        state, is_compacted = _state(config.vault_path, hook_input), hook_input.get("source") == "compact"
        kept = _kept(state) if state else _Kept()
        if state and kept is None:
            _leave_beside(config.vault_path, state, is_compacted)
            state = None
        before = kept or _Kept()
        unjudged = _anew(before, is_compacted)
        if state and unjudged != before:
            _keep(config.vault_path, state, unjudged)
        mark = hook_account.rights_mark(config) if view else ""
        view = load_scope(view.account, "session-start")[2] if view else None
        here = _Declared(config, hook_input, view, lambda repo: _judged_zone(config, view, repo) if view else None)
        is_judged = here.zone and mark == hook_account.rights_mark(config)
        if state:
            _keep(config.vault_path, state, replace(unjudged, repo=here.repo, zone=here.zone, mark=mark) if is_judged else unjudged)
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
