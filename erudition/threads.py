"""What an account that isn't personal reads of T3 Code's threads.

T3 Code runs every account's sessions and its MCP tools read any thread.
`erudition hook thread-filter --scope <account>` runs after those tools and
rewrites their answers before the model sees them: the account's own threads
stay whole, another account's thread keeps its conversation when the
project's repo is in a zone this account may read, and of any other thread
only the title and ids stay.

T3 Code names a thread's project by id. `.erudition/t3-projects.json` maps
those ids to folders on this machine: from `t3_project_read` answers, and
from each scoped session's own start (`learn_own_thread`). A linked machine's
projects are kept apart, each with the folder and origin T3 Code gave.

`filter_answer` raises on anything it doesn't recognise. The hook then shows
`HIDDEN`: a hook that fails would let the raw answer through.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from erudition import access, dailynote, denyrules, git_utils, logline, programs, summarise
from erudition.access import AccountView
from erudition.manifest import host_key

TOOLS = ("t3_thread_read", "t3_thread_search", "t3_thread_wait", "t3_queue", "t3_pending_request", "t3_project_read")
PREFIX = "mcp__t3-code__"
MATCHER = f"{PREFIX}({'|'.join(TOOLS)})"
HIDDEN = {"note": "Erudition couldn't check this thread, so its content is hidden. "
                  "Run erudition doctor from the personal account."}
MAP = "t3-projects.json"
SHOW_TIMEOUT = 2.0
_LOOKUP_SECONDS = 0.5
_THREADS_KEPT = 500
_CONVERSATION = ("user_message", "assistant_message")
_ACTS = {"t3_queue": ("edit", "cancel", "reorder", "promote_to_steer"), "t3_pending_request": ("respond",)}
_IDS_AND_STATUS = ("threadId", "runId", "status", "timedOut", "queuedRunId", "requestId", "requestIds",
                   "pendingQuestionRequestIds", "resultRun", "items", "nextCursor")
_RUNS_LISTED = 50
_THREAD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.-]{0,127}")
_NOT_KNOWN = "Erudition doesn't know this thread's project yet, so its content is hidden."
_NO_ORIGIN = "T3 Code didn't name the origin of this project's repo on the linked machine"
_CLOSED = "This thread's project is closed to "
_NOT_NAMED = "This answer doesn't name the thread's project on the linked machine"
_NOT_FOUND = "Erudition couldn't find this thread's project"
_WHY_HIDDEN = (_NOT_KNOWN, _NO_ORIGIN, _CLOSED, _NOT_NAMED, _NOT_FOUND)
# platform: Claude Code names a saved answer after the server and the tool.
_SAVED_NAME = re.compile(rf"mcp-t3-code-({'|'.join(TOOLS)})-.*", re.DOTALL)
_LEFT_BESIDE = re.compile(rf"{_SAVED_NAME.pattern}\.\d+\.tmp", re.DOTALL)
_SETTLED_SECONDS = 600.0
_CLOCK_SLACK = 2.0
_TRY_SECONDS = 0.02
_LOOK_SECONDS = 0.2
_LOCK_SECONDS = 0.2
_DEALT = "t3-answers"
_DEALT_KEPT = 500
_ITEMS_LEFT_OUT = re.compile(r"Erudition left out \d+ items? that aren't messages: ")
_MATCHES_LEFT_OUT = re.compile(r"Erudition left out the text of \d+ match(es)?: ")
# platform: Claude Code saves an answer over its size limit to a file before any hook runs, and the hook gets this text.
_SAVED = re.compile(r"Error: result \([^)]*\) exceeds maximum allowed tokens\. Output has been saved to (.+?)\.?(?=\n|$)")

Project = Literal["open", "closed", "unknown", "no origin"]


class Unexpected(Exception):
    """An answer, or T3 Code's settings, in a shape this module doesn't know."""


@dataclass(frozen=True)
class Thread:
    """`by_agent`: an agent started it, or it belongs to another thread."""

    project: str
    instance: str
    by_agent: bool = False


def filter_answer(view: AccountView, hook_input: dict[str, Any]) -> Any | None:
    """What replaces the tool's answer, in the answer's own form; None to
    leave it as it is."""
    tool = str(hook_input.get("tool_name", "")).removeprefix(PREFIX)
    given, asked = hook_input.get("tool_response"), hook_input.get("tool_input")
    if tool not in TOOLS or not isinstance(asked, dict):
        raise Unexpected("not a call of a filtered tool")
    text = _text(given)
    saved = _SAVED.match(text)
    if saved:
        return _filter_saved(view, tool, asked, Path(saved[1]), given)
    answer = _Filter(view, asked, os.environ.get("T3CODE_THREAD_ID")).apply(tool, _object(text))
    return None if answer is None else in_form_of(given, answer)


def in_form_of(given: Any, answer: dict[str, Any]) -> Any:
    """`answer` as the kind of value the tool gave: text, or a list of text blocks."""
    text = json.dumps(answer, ensure_ascii=False)
    return [{"type": "text", "text": text}] if isinstance(given, list) else text


def _text(given: Any) -> str:
    if isinstance(given, str):
        return given
    if (isinstance(given, list) and len(given) == 1 and isinstance(given[0], dict)
            and given[0].get("type") == "text" and isinstance(given[0].get("text"), str)):
        return given[0]["text"]
    raise Unexpected(f"an answer of type {type(given).__name__}")


def _object(text: str) -> dict[str, Any]:
    answer = json.loads(text)
    if isinstance(answer, list):
        answer = json.loads(_text(answer))
    if not isinstance(answer, dict):
        raise Unexpected("an answer that is no object")
    return answer


def _filter_saved(view: AccountView, tool: str, asked: dict[str, Any], path: Path, given: Any) -> Any | None:
    """Filter the file an oversized answer was saved to. A file that can't be
    filtered is emptied; one outside this account's saved results isn't
    touched, and its name isn't passed on."""
    home = access.account_config_dir(view.table, view.account, host_key())
    if home is None or path.parent.name != "tool-results" or not access.inside(path, home / "projects"):
        raise Unexpected("an oversized answer saved outside this account's folder")
    try:
        answer = _Filter(view, asked, os.environ.get("T3CODE_THREAD_ID")).apply(tool, _object(path.read_text(encoding="utf-8")))
        if answer is not None:
            dailynote.write_bytes_atomic(view.vault_path, path, _file_of(answer))
    except Exception:
        dailynote.write_bytes_atomic(view.vault_path, path, b"")
        _note_dealt_with(view, path)
        raise
    _note_dealt_with(view, path)
    if answer is None:
        return None
    note = f"{_text(given)}\n\nErudition filtered that file for {view.account}; it says what was left out."
    return [{"type": "text", "text": note}] if isinstance(given, list) else note


def look_through_saved(view: AccountView, report: Callable[[BaseException], None]) -> list[str]:
    """Filter or empty the answers saved in the account's own folder that no
    filter dealt with, and give what the session is told: a line for each that
    could be neither. Every error goes to `report`.

    Raises where another program holds the list of what was dealt with, or what
    the answers are judged by: nothing is looked at then.

    The newest come first, and after `_LOOK_SECONDS` no further one is taken.
    One that couldn't be cleared is taken after all the others, those in turn,
    and its line is given at each start, also when there was no time for it.
    A `tool-results` folder that has nothing left is listed again only once its
    change time differs, since listing thousands of folders takes too long."""
    home = access.account_config_dir(view.table, view.account, host_key())
    if home is None:
        return []
    projects = home / "projects"
    access.refuse_anothers(view.table, view.account, host_key(), projects)
    now = time.time()
    dealt, clean, stuck = _read_dealt(view.vault_path, view.account)
    real = os.path.realpath(projects)
    waiting: list[tuple[float, str, Path]] = []
    still_clean: dict[str, int] = {}
    for key, folder, changed in _result_folders(projects, report):
        if clean.get(key) == changed:
            still_clean[key] = changed
            continue
        try:
            found, is_clean = _unsettled_in(folder, os.path.join(real, key, "tool-results"), key, dealt, report)
        except OSError as exc:
            report(exc)
            continue
        waiting += found
        if is_clean and changed / 1e9 < now - _SETTLED_SECONDS:
            still_clean[key] = changed
    turn = {name: at for at, name in enumerate(stuck)}
    waiting.sort(reverse=True)
    waiting.sort(key=lambda one: turn.get(_name_of(one[2]), -1))
    done: list[str] = []
    failed: list[Path] = []
    not_tried: list[Path] = []
    known = _known(view.vault_path) if waiting else None
    until = time.monotonic() + _LOOK_SECONDS
    for at, (_, tool, path) in enumerate(waiting):
        if at and time.monotonic() > until:
            not_tried = [later for _, _, later in waiting[at:] if _name_of(later) in turn]
            break
        if _cleared(view, tool, path, known, report):
            done.append(_name_of(path))
        else:
            failed.append(path)
    left = [*not_tried, *failed]
    still_stuck = [_name_of(path) for path in left][-_DEALT_KEPT:]
    if done or still_clean != clean or still_stuck != stuck:
        try:
            _keep_dealt(view.vault_path, view.account, done[::-1], still_clean, still_stuck, _LOCK_SECONDS)
        except Exception as exc:  # noqa: BLE001
            report(exc)
    return [f"⚠️ A saved answer about other threads couldn't be cleared: {path}. Delete that file." for path in left]


def _result_folders(projects: Path, report: Callable[[BaseException], None]) -> Iterator[tuple[str, str, int]]:
    """(`<project>/<session>`, the `tool-results` folder, its change time) for
    each that is there. A project or session that is a link isn't followed."""
    try:
        with os.scandir(projects) as entries:
            found = [entry for entry in entries if entry.is_dir(follow_symlinks=False)]
    except (FileNotFoundError, NotADirectoryError):
        return
    for project in found:
        try:
            with os.scandir(project.path) as entries:
                sessions = [entry for entry in entries if entry.is_dir(follow_symlinks=False)]
        except OSError as exc:
            report(exc)
            continue
        for session in sessions:
            folder = os.path.join(session.path, "tool-results")
            try:
                changed = os.stat(folder).st_mtime_ns
            except (FileNotFoundError, NotADirectoryError):
                continue
            except OSError as exc:
                report(exc)
                continue
            yield f"{project.name}/{session.name}", folder, changed


def _unsettled_in(folder: str, real: str, key: str, dealt: set[str],
                  report: Callable[[BaseException], None]) -> tuple[list[tuple[float, str, Path]], bool]:
    """The saved answers of `folder` that are old enough to be taken, each with
    its time and tool, and whether nothing else is left to do there. A date in
    the future is as old as any. `real` is where the folder lies when no link is
    on the way to it: a file that is a link, or is reached through one, is never
    touched. What a killed filter of an older release left beside an answer is
    deleted here."""
    session, waiting, is_clean = key.partition("/")[2], [], True
    with os.scandir(folder) as entries:
        for entry in entries:
            if not entry.name.startswith("mcp-t3-code-"):
                continue
            left = _LEFT_BESIDE.fullmatch(entry.name)
            saved = None if left else _SAVED_NAME.fullmatch(entry.name)
            if not left and (saved is None or f"{session}/{entry.name}" in dealt):
                continue
            try:
                found = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(found.st_mode) or (saved and not found.st_size):
                continue
            if os.path.normcase(os.path.realpath(entry.path)) != os.path.normcase(os.path.join(real, entry.name)):
                continue
            if -_CLOCK_SLACK < time.time() - found.st_mtime < _SETTLED_SECONDS:
                is_clean = False
            elif saved:
                waiting.append((found.st_mtime, saved[1], Path(entry.path)))
                is_clean = False
            else:
                try:
                    dailynote.delete(Path(entry.path), _TRY_SECONDS)
                except OSError as exc:
                    report(exc)
                    is_clean = False
    return waiting, is_clean


def _name_of(path: Path) -> str:
    """A saved answer's name in the list: its session's folder and its file."""
    return f"{path.parent.parent.name}/{path.name}"


def _dealt_file(vault: Path, account: str) -> Path:
    return vault / dailynote.WORKDIR / _DEALT / f"{account}.json"


def _read_dealt(vault: Path, account: str) -> tuple[set[str], dict[str, int], list[str]]:
    """The names that were dealt with, the change time of each folder that had
    nothing left, and the names that couldn't be cleared, the one that waits
    longest for another try first. Nothing of any where there is no such file,
    so that every answer is looked at. One that can't be read raises, also where
    nothing says whether it is there: without it, answers that were dealt with
    would be judged again."""
    path = _dealt_file(vault, account)
    try:
        kept = dailynote.json_to_change(path, _TRY_SECONDS)
    except OSError:
        if not os.path.isdir(path):
            raise
        return set(), {}, []
    files, folders, stuck = kept.get("files"), kept.get("folders"), kept.get("stuck")
    return ({name for name in files if isinstance(name, str)} if isinstance(files, list) else set(),
            {key: changed for key, changed in folders.items() if type(changed) is int} if isinstance(folders, dict) else {},
            [name for name in stuck if isinstance(name, str)] if isinstance(stuck, list) else [])


def _keep_dealt(vault: Path, account: str, names: list[str], folders: dict[str, int] | None = None,
                stuck: list[str] | None = None, wait: float | None = None) -> None:
    """Add `names` to the list, which keeps the newest `_DEALT_KEPT`, and
    replace the folders' change times and the names that couldn't be cleared
    when given. With `wait`, no longer than that for the lock and the file."""
    path = _dealt_file(vault, account)
    dailynote.ensure_workdir(path.parent)
    with logline.file_lock(path.with_suffix(".lock"), wait):
        kept = dailynote.json_to_change(path, wait)
        found = kept.get("files")
        older = [name for name in found if isinstance(name, str) and name not in names] if isinstance(found, list) else []
        kept = {**kept, "files": [*older, *names][-_DEALT_KEPT:]}
        if folders is not None:
            kept["folders"] = folders
        if stuck is not None:
            kept["stuck"] = stuck
        data = (json.dumps(kept) + "\n").encode()
        if wait is None:
            dailynote.write_bytes_atomic(vault, path, data)
        elif not _replace_within(vault, path, data, wait):
            raise PermissionError(f"{path} is held by another program")


def _note_dealt_with(view: AccountView, path: Path) -> None:
    """For the filter: a list that can't be written costs no answer, the next
    start looks at the file again."""
    try:
        _keep_dealt(view.vault_path, view.account, [_name_of(path)])
    except Exception as exc:  # noqa: BLE001
        print(f"erudition: a filtered answer wasn't noted as dealt with ({type(exc).__name__})", file=sys.stderr)


def _cleared(view: AccountView, tool: str, path: Path, known: Known | None, report: Callable[[BaseException], None]) -> bool:
    """Whether `path` is now what the account may see: as it was, filtered, or
    empty where it couldn't be judged or rewritten."""
    try:
        data = dailynote.bytes_in(path, _TRY_SECONDS)
        if not data:
            return _nothing_left(path)
        replacement = saved_answer(view, tool, data, known)
        if replacement is not None:
            _replace_while_there(view.vault_path, path, replacement)
        return True
    except Exception as exc:  # noqa: BLE001
        report(exc)
    try:
        _replace_while_there(view.vault_path, path, b"")
        return True
    except Exception as exc:  # noqa: BLE001
        report(exc)
        return False


def _nothing_left(path: Path) -> bool:
    """Whether a file that reads as nothing holds nothing by its folder's
    listing too: a read can say "not there" of a file that is."""
    try:
        with os.scandir(path.parent) as entries:
            return not any(entry.name == path.name and entry.stat(follow_symlinks=False).st_size for entry in entries)
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _replace_while_there(vault: Path, path: Path, data: bytes) -> None:
    """Replaces a file that may go meanwhile, which isn't made again. Raises
    when another program holds it."""
    if not _replace_within(vault, path, data, _TRY_SECONDS, lambda: os.path.isfile(path)) and os.path.isfile(path):
        raise PermissionError(f"{path} is held by another program")


def _replace_within(vault: Path, path: Path, data: bytes, seconds: float, may: Callable[[], bool] = lambda: True) -> bool:
    """`dailynote.replace_while` for a start that can't wait: one try at least,
    and no more after `seconds`, where the writer alone goes on for five."""
    until = time.monotonic() + seconds
    tries = 0

    def may_go() -> bool:
        nonlocal tries
        tries += 1
        return may() and (tries == 1 or time.monotonic() < until)

    return dailynote.replace_while(vault, path, data, may_go)


@dataclass(frozen=True)
class Known:
    """What tells whose a thread is: this machine's part of the map, and the
    provider instances in T3 Code's settings, None where they name none."""

    map: dict[str, Any]
    instances: dict[str, Any] | None


def _known(vault: Path) -> Known:
    """For a look at many answers. Raises while another program holds either
    file or T3 Code is writing its settings: by what was read then, an answer
    of the account's own would be nobody's, and be emptied."""
    part = _part_of(dailynote.json_to_change(vault / dailynote.WORKDIR / MAP, _TRY_SECONDS))
    try:
        return Known(part, _instances(_TRY_SECONDS))
    except (FileNotFoundError, NotADirectoryError, KeyError, TypeError, Unexpected):
        return Known(part, None)


def saved_answer(view: AccountView, tool: str, data: bytes, known: Known | None = None) -> bytes | None:
    """What a saved answer that no filter dealt with is replaced by; None to
    leave it. Nobody kept the question, so nothing is taken from the session
    that runs now: not its thread, nor that it asked about this machine.
    Raises for an answer that can't be judged."""
    if tool == "t3_project_read":
        return None
    answer = _object(data.decode("utf-8"))
    if _is_the_filters_own(tool, answer):
        return None
    judged = _Filter(view, {}, None, _must_show, known).saved(tool, answer)
    return None if judged is None else _file_of(judged)


def _is_the_filters_own(tool: str, answer: dict[str, Any]) -> bool:
    """Whether the filter wrote `answer`, so that nothing more has to go."""
    note = answer.get("note")
    if not isinstance(note, str):
        return False
    if tool == "t3_thread_search":
        return bool(_MATCHES_LEFT_OUT.match(note))
    if tool == "t3_thread_read":
        thread, items = answer.get("thread"), answer.get("items")
        if items == [] and answer.keys() == {"thread", "items", "note"}:
            return isinstance(thread, dict) and thread.keys() <= {"threadId", "title", "projectId"} and note.startswith(_WHY_HIDDEN)
        return (bool(_ITEMS_LEFT_OUT.search(note)) and isinstance(items, list)
                and all(isinstance(item, dict) and item.get("type") in _CONVERSATION for item in items))
    rest = {key: value for key, value in answer.items() if key != "note"}
    return note.startswith(_WHY_HIDDEN) and rest == _ids_and_status(rest)


def _must_show(thread_id: str) -> Thread:
    thread = show(thread_id, _LOOKUP_SECONDS)
    if thread is None:
        raise Unexpected("a thread that T3 Code doesn't know here")
    return thread


def _file_of(answer: dict[str, Any]) -> bytes:
    return json.dumps(answer, ensure_ascii=False, indent=1).encode()


class _Filter:
    """One answer to one account."""

    def __init__(self, view: AccountView, asked: dict[str, Any], this_thread: str | None,
                 look_up: Callable[[str], Thread | None] | None = None, known: Known | None = None):
        self.view, self.asked, self.this_thread = view, asked, this_thread
        self._look_up = look_up or show
        machine = str(asked.get("environmentId") or "")
        self.linked_machine = "" if machine == _this_environment() else machine
        self._instances = known.instances if known else None
        part = known.map if known else _read_map(view.vault_path)
        self._projects = part["projects"]
        self._linked = part["linked"].get(self.linked_machine, {})

    def saved(self, tool: str, answer: dict[str, Any]) -> dict[str, Any] | None:
        """`apply` for an answer whose question nobody kept: one that doesn't
        name its thread, or a project this machine knows, may be a linked
        machine's and can't be judged."""
        if not _is_failure(answer):
            if tool == "t3_thread_read":
                self._must_know(_str(answer["thread"], "projectId"))
            elif tool == "t3_thread_search":
                for match in answer["matches"]:
                    self._must_know(_str(match, "projectId"))
            else:
                _str(answer, "threadId")
        return self.apply(tool, answer)

    def _must_know(self, project: str) -> None:
        if project not in self._projects:
            raise Unexpected("a project that isn't in the map")

    def apply(self, tool: str, answer: dict[str, Any]) -> dict[str, Any] | None:
        if _is_failure(answer):
            return None
        by_tool: dict[str, Callable[[dict[str, Any]], dict[str, Any] | None]] = {
            "t3_thread_read": self.read, "t3_thread_search": self.search, "t3_project_read": self.learn}
        return by_tool[tool](answer) if tool in by_tool else self.other(tool, answer)

    def read(self, answer: dict[str, Any]) -> dict[str, Any] | None:
        thread, items, runs = answer["thread"], answer["items"], answer["recentRuns"]
        thread_id, project = _str(thread, "threadId"), _str(thread, "projectId")
        kinds = [(_str(item, "type"), _str(item, "sourceThreadId")) for item in items]
        instances = {_str(thread, "providerInstanceId"), *(_str(run, "providerInstanceId") for run in runs)}
        own = self._own(_str(thread, "providerInstanceId"))
        shared = len(instances) > 1 or any(source != thread_id for _, source in kinds)
        if not own or (shared and thread_id != self.this_thread):
            state = self._project(project)
            if state != "open":
                return {"thread": {"threadId": thread_id, "title": thread.get("title"), "projectId": project}, "items": [],
                        "note": self._why_closed(state, project)}
        unsure = own and thread_id != self.this_thread and len(runs) < min(_int(thread, "runCount"), _RUNS_LISTED)
        if own and not shared and not unsure:
            return None
        kept = [item for item, (kind, _) in zip(items, kinds, strict=True) if kind in _CONVERSATION]
        left_out = len(items) - len(kept)
        if not left_out:
            return None
        if not own:
            why = f"another account's thread, of which {self.view.account} sees the conversation only"
        elif shared:
            why = "more than one account has worked in this thread"
        elif self.asked.get("itemId"):
            why = ("this answer doesn't list who ran the thread; read it without itemId, with runLimit "
                   f"{_RUNS_LISTED} and a larger maxCharsPerItem")
        else:
            why = f"this answer doesn't list who ran the thread; ask again with runLimit {_RUNS_LISTED}"
        note = f"Erudition left out {plural(left_out, 'item')} that aren't messages: {why}."
        return {**answer, "items": kept, "note": " ".join(filter(None, [answer.get("note"), note]))}

    def search(self, answer: dict[str, Any]) -> dict[str, Any] | None:
        matches, hidden = [], 0
        for match in answer["matches"]:
            closed = self._project(_str(match, "projectId")) != "open"
            if closed and match.get("snippet") is not None:
                hidden += 1
            matches.append({key: value for key, value in match.items() if key != "snippet" or not closed})
        if not hidden:
            return None
        machine = f" with environmentId {self.linked_machine}" if self.linked_machine else ""
        note = (f"Erudition left out the text of {plural(hidden, 'match')}: the project is closed to "
                f"{self.view.account}, or not known yet (t3_project_read{machine} makes it known).")
        return {**answer, "matches": matches, "note": note}

    def learn(self, answer: dict[str, Any]) -> None:
        """Never changes the answer."""
        project, folder = _str(answer, "id"), _str(answer, "workspaceRoot")
        if not self.linked_machine:
            _remember(self.view.vault_path, {project: folder})
            return
        _remember_linked(self.view.vault_path, self.linked_machine, project,
                         {"folder": folder, "origin": _origin_named(answer.get("repositoryIdentity"))})

    def other(self, tool: str, answer: dict[str, Any]) -> dict[str, Any] | None:
        """`t3_thread_wait`, `t3_queue`, `t3_pending_request`."""
        if self.asked.get("action") in _ACTS.get(tool, ()):
            return None
        thread_id = answer.get("threadId") or self.asked.get("threadId") or self.this_thread
        if not isinstance(thread_id, str):
            raise Unexpected("no thread named")
        if thread_id == self.this_thread:
            return None
        thread = None if self.linked_machine else self._look_up(thread_id)
        if thread and (self._own(thread.instance) or self._project(thread.project) == "open"):
            return None
        if thread:
            why = self._why_closed(self._project(thread.project), thread.project)
        elif self.linked_machine:
            why = f"{_NOT_NAMED}, so its content is hidden. t3_thread_read shows the conversation when the project is open to you."
        else:
            why = f"{_NOT_FOUND}, so its content is hidden."
        return {**_ids_and_status(answer), "note": why}

    def _own(self, instance: str) -> bool:
        """Never on a linked machine: its instance ids say nothing here."""
        return not self.linked_machine and account_of(self.view.table, instance, self._instances) == self.view.account

    def _project(self, project: str) -> Project:
        if self.linked_machine:
            linked = self._linked.get(project)
            if linked is None:
                return "unknown"
            if linked["origin"] is None:
                return "no origin"
            zone = access.linked_repo_zone(self.view.table, linked["folder"], linked["origin"])
        else:
            folder = self._projects.get(project)
            if folder is None:
                return "unknown"
            zone = _zone(self.view, Path(folder))
        mine = self.view.table.accounts[self.view.account]
        return "open" if zone not in (None, access.PERSONAL) and mine.allows(zone, "read") else "closed"

    def _why_closed(self, state: Project, project: str) -> str:
        if state == "unknown":
            machine = f" and environmentId {self.linked_machine}" if self.linked_machine else ""
            return f"{_NOT_KNOWN} Call t3_project_read with projectId {project}{machine}, then read the thread again."
        if state == "no origin":
            return f"{_NO_ORIGIN}, so Erudition can't tell whose it is and its content is hidden."
        return f"{_CLOSED}{self.view.account}, so only its title is shown."


def _is_failure(answer: dict[str, Any]) -> bool:
    """T3 Code's own error, which holds no thread's content."""
    return answer.get("_tag") == "OrchestratorMcpFailure" and answer.keys() <= {"_tag", "code", "message"}


def _origin_named(identity: Any) -> str | None:
    """The URL of the remote named origin in a linked project's
    `repositoryIdentity`; None for any other remote or shape."""
    locator = identity.get("locator") if isinstance(identity, dict) else None
    if not isinstance(locator, dict) or locator.get("remoteName") != "origin":
        return None
    url = locator.get("remoteUrl")
    return url if isinstance(url, str) and url else None


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}{'es' if word.endswith('ch') else 's'}"


def _str(value: Any, key: str) -> str:
    found = value[key]
    if not isinstance(found, str) or not found:
        raise Unexpected(f"{key} is no text")
    return found


def _int(value: Any, key: str) -> int:
    found = value[key]
    if type(found) is not int:
        raise Unexpected(f"{key} is no number")
    return found


def _ids_and_status(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _ids_and_status(value[key]) for key in _IDS_AND_STATUS if key in value}
    if isinstance(value, list):
        return [_ids_and_status(item) for item in value]
    return value


def _zone(view: AccountView, folder: Path) -> str | None:
    """The zone of the repo a project's folder is in; None outside
    `projects_root` and for a repo no zone claims."""
    root = view.table.projects_root(host_key())
    if root is None:
        return None
    top = access._top_folder(git_utils.in_projects_root(folder, root)[0], root)
    return None if top is None else denyrules.folder_zone(view.table, root / top, root, view.vault_path)


def account_of(table: access.AccessTable, instance: str, instances: dict[str, Any] | None = None) -> str | None:
    """The account whose Claude config folder a T3 Code provider instance
    uses, by `instances` or else T3 Code's settings as they are now; None for
    an instance that isn't Claude or that no account owns."""
    # platform: T3 Code names an account's config folder in an instance's homePath; without one it is ~/.claude.
    found = (_instances() if instances is None else instances).get(instance)
    if not isinstance(found, dict) or found.get("driver") != "claudeAgent":
        return None
    raw = str((found.get("config") or {}).get("homePath") or "").strip()
    folder = Path(raw or "~/.claude").expanduser()
    owners = (name for name in table.accounts
              if (known := access.account_config_dir(table, name, host_key())) and access.same_folder(known, folder))
    return next(owners, None)


def _home() -> Path:
    return Path(os.environ.get("T3CODE_HOME") or "~/.t3").expanduser()


def _this_environment() -> str | None:
    """This machine's T3 Code environment id; None when it can't be read."""
    # platform: T3 Code keeps this machine's environment id, the one t3_environment_read names, in userdata/environment-id.
    try:
        return (_home() / "userdata" / "environment-id").read_text(encoding="utf-8").strip() or None
    except (OSError, ValueError):
        return None


def _instances(within: float = 0.0) -> dict[str, Any]:
    # platform: T3 Code keeps its settings in <T3CODE_HOME>/userdata.
    found = json.loads(dailynote.read_text(_home() / "userdata" / "settings.json", within))["providerInstances"]
    if not isinstance(found, dict):
        raise Unexpected("T3 Code's settings")
    return found


def t3_settings() -> Literal["read", "no T3 Code", "unknown"]:
    """Whether this machine's T3 Code settings tell whose thread is whose."""
    if not _home().is_dir():
        return "no T3 Code"
    try:
        return "read" if all(isinstance(one, dict) for one in _instances().values()) else "unknown"
    except (OSError, ValueError, KeyError, TypeError, RecursionError, Unexpected):
        return "unknown"


SAMPLE_TITLE = "A made-up thread"


def sample(marker: str) -> dict[str, Any]:
    """A made-up `t3_thread_read` call whose answer holds `marker` in a
    message and a tool item of a project no account may read. It names a
    linked machine, so the answer doesn't depend on T3 Code's settings."""
    thread = {"threadId": "t-doctor", "title": SAMPLE_TITLE, "projectId": "p-doctor", "runCount": 1,
              "providerInstanceId": "doctor"}
    items = [{"type": kind, "sourceThreadId": "t-doctor", "text": marker} for kind in ("user_message", "command_execution")]
    answer = {"thread": thread, "recentRuns": [{"providerInstanceId": "doctor"}], "items": items}
    return {"tool_name": f"{PREFIX}t3_thread_read", "tool_input": {"threadId": "t-doctor", "environmentId": "doctor"},
            "tool_response": json.dumps(answer)}


def show(thread_id: str, timeout: float | None = None) -> Thread | None:
    """A thread's project, provider instance and who started it, as T3 Code's
    own command gives them; None when it can't, also not within `timeout`
    (`SHOW_TIMEOUT` when None)."""
    # platform: T3 Code's sessions get its command's path in T3CODE_CLI_PATH.
    command = programs.find(os.environ.get("T3CODE_CLI_PATH") or "t3")
    if not command or not _THREAD_ID.fullmatch(thread_id):
        return None
    try:
        # platform: on Windows `t3` is a .cmd; its child keeps the pipes, so ending only the .cmd would wait for that child.
        done = summarise.run([command, "thread", "show", thread_id, "--json", "--messages", "0"], "", timeout or SHOW_TIMEOUT, None, dict(os.environ))
        if done.returncode != 0:
            return None
        thread = json.loads(done.stdout)["thread"]
        by_agent = thread.get("createdBy") == "agent" or bool(thread.get("parentThreadId"))
        return Thread(_str(thread, "projectId"), _str(thread, "providerInstanceId"), by_agent)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError, Unexpected):
        return None


def learn_own_thread(vault: Path, folder: Path) -> None:
    """Map this session's T3 Code project to the main checkout of the repo
    at `folder`, where the session started, once per thread. A project that
    is mapped already stays as it is."""
    thread_id = os.environ.get("T3CODE_THREAD_ID")
    if not thread_id or thread_id in _read_map(vault)["threads"]:
        return
    thread = show(thread_id)
    if thread is None:
        return
    found = git_utils.run_git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    common = Path(found.stdout.strip())
    main = common.parent if found.returncode == 0 and common.name == ".git" else folder
    _remember(vault, {thread.project: str(main)}, thread_id)


def _read_map(vault: Path) -> dict[str, Any]:
    """This machine's part of the map, empty when there is none to use."""
    return _part_of(dailynote.read_json(vault / dailynote.WORKDIR / MAP))


def _part_of(everything: dict[str, Any]) -> dict[str, Any]:
    part = everything.get(host_key())
    part = part if isinstance(part, dict) else {}
    projects, threads, linked = part.get("projects"), part.get("threads"), part.get("linked")
    return {"linked": {machine: {project: one for project, one in found.items() if _is_linked(one)}
                       for machine, found in linked.items() if isinstance(found, dict)} if isinstance(linked, dict) else {},
            "projects": {k: v for k, v in projects.items() if isinstance(v, str)} if isinstance(projects, dict) else {},
            "threads": [t for t in threads if isinstance(t, str)] if isinstance(threads, list) else []}


def _is_linked(one: Any) -> bool:
    return (isinstance(one, dict) and isinstance(one.get("folder"), str)
            and isinstance(one.get("origin", 0), str | None))


def _remember(vault: Path, projects: dict[str, str], thread_id: str | None = None) -> None:
    """Add to the map. With `thread_id`, what a session start worked out,
    which never replaces T3 Code's own answer."""
    def add(part: dict[str, Any]) -> dict[str, Any]:
        known = part["projects"]
        return {**part, "projects": {**projects, **known} if thread_id else {**known, **projects},
                "threads": [*part["threads"], *([thread_id] if thread_id else [])][-_THREADS_KEPT:]}
    _change_map(vault, add)


def _remember_linked(vault: Path, machine: str, project: str, found: dict[str, str | None]) -> None:
    def add(part: dict[str, Any]) -> dict[str, Any]:
        linked = part["linked"]
        return {**part, "linked": {**linked, machine: {**linked.get(machine, {}), project: found}}}
    _change_map(vault, add)


def _change_map(vault: Path, change: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
    folder = dailynote.ensure_workdir(vault / dailynote.WORKDIR)
    path = folder / MAP
    with logline.file_lock(path.with_suffix(".lock")):
        everything = dailynote.json_to_change(path)
        part = _part_of(everything)
        merged = change(part)
        if merged != part:
            dailynote.write_atomic(vault, path, json.dumps({**everything, host_key(): merged}, indent=1, sort_keys=True) + "\n")
