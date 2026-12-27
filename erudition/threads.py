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
import subprocess
from collections.abc import Callable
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
_THREADS_KEPT = 500
_CONVERSATION = ("user_message", "assistant_message")
_ACTS = {"t3_queue": ("edit", "cancel", "reorder", "promote_to_steer"), "t3_pending_request": ("respond",)}
_IDS_AND_STATUS = ("threadId", "runId", "status", "timedOut", "queuedRunId", "requestId", "requestIds",
                   "pendingQuestionRequestIds", "resultRun", "items", "nextCursor")
_RUNS_LISTED = 50
_THREAD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.-]{0,127}")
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
    answer = _Filter(view, asked).apply(tool, _object(text))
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
        answer = _Filter(view, asked).apply(tool, _object(path.read_text(encoding="utf-8")))
        if answer is None:
            return None
        _replace(path, json.dumps(answer, ensure_ascii=False, indent=1))
    except Exception:
        _replace(path, "")
        raise
    note = f"{_text(given)}\n\nErudition filtered that file for {view.account}; it says what was left out."
    return [{"type": "text", "text": note}] if isinstance(given, list) else note


def _replace(path: Path, text: str) -> None:
    beside = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    beside.write_text(text, encoding="utf-8")
    os.replace(beside, path)


class _Filter:
    """One answer to one account."""

    def __init__(self, view: AccountView, asked: dict[str, Any]):
        self.view, self.asked = view, asked
        self.this_thread = os.environ.get("T3CODE_THREAD_ID")
        machine = str(asked.get("environmentId") or "")
        self.linked_machine = "" if machine == _this_environment() else machine
        known = _read_map(view.vault_path)
        self._projects = known["projects"]
        self._linked = known["linked"].get(self.linked_machine, {})

    def apply(self, tool: str, answer: dict[str, Any]) -> dict[str, Any] | None:
        if answer.get("_tag") == "OrchestratorMcpFailure" and answer.keys() <= {"_tag", "code", "message"}:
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
        thread = None if self.linked_machine else show(thread_id)
        if thread and (self._own(thread.instance) or self._project(thread.project) == "open"):
            return None
        if thread:
            why = self._why_closed(self._project(thread.project), thread.project)
        elif self.linked_machine:
            why = ("This answer doesn't name the thread's project on the linked machine, so its content is hidden. "
                   "t3_thread_read shows the conversation when the project is open to you.")
        else:
            why = "Erudition couldn't find this thread's project, so its content is hidden."
        return {**_ids_and_status(answer), "note": why}

    def _own(self, instance: str) -> bool:
        """Never on a linked machine: its instance ids say nothing here."""
        return not self.linked_machine and account_of(self.view.table, instance) == self.view.account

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
            return (f"Erudition doesn't know this thread's project yet, so its content is hidden. Call t3_project_read "
                    f"with projectId {project}{machine}, then read the thread again.")
        if state == "no origin":
            return ("T3 Code didn't name the origin of this project's repo on the linked machine, so Erudition can't "
                    "tell whose it is and its content is hidden.")
        return f"This thread's project is closed to {self.view.account}, so only its title is shown."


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


def account_of(table: access.AccessTable, instance: str) -> str | None:
    """The account whose Claude config folder a T3 Code provider instance
    uses; None for an instance that isn't Claude or that no account owns."""
    # platform: T3 Code names an account's config folder in an instance's homePath; without one it is ~/.claude.
    found = _instances().get(instance)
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


def _instances() -> dict[str, Any]:
    # platform: T3 Code keeps its settings in <T3CODE_HOME>/userdata.
    found = json.loads((_home() / "userdata" / "settings.json").read_text(encoding="utf-8"))["providerInstances"]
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


def show(thread_id: str) -> Thread | None:
    """A thread's project, provider instance and who started it, as T3 Code's
    own command gives them; None when it can't."""
    # platform: T3 Code's sessions get its command's path in T3CODE_CLI_PATH.
    command = programs.find(os.environ.get("T3CODE_CLI_PATH") or "t3")
    if not command or not _THREAD_ID.fullmatch(thread_id):
        return None
    try:
        # platform: on Windows `t3` is a .cmd; its child keeps the pipes, so ending only the .cmd would wait for that child.
        done = summarise.run([command, "thread", "show", thread_id, "--json", "--messages", "0"], "", SHOW_TIMEOUT, None, dict(os.environ))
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
