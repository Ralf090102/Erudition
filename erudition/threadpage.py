"""The page beside a T3 Code thread: whose session runs in the thread, what
the page shows of it, and what a session start tells the agent about it.

At each session start the account's hook writes
`.erudition/threads/<hash of the thread>.json`. A shell can forge that file,
so it only says where to look: `lookup` takes the account from the config
folder the transcript really lies in. `<hash>.opened` beside it says that the
thread's page was opened before. Neither holds a login token.

`Threads` answers for one viewer at a time, `view` being None for the
personal account. Another account gets its own sessions; every other thread
is answered as one that doesn't exist.

The page's per-machine settings and counts are here too.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import functools
import hashlib
import itertools
import json
import os
import posixpath
import re
import statistics
import subprocess
import threading
import time
import uuid
from collections.abc import Callable, Collection, Hashable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from erudition import (
    access, bootstrap, contextsettings, dailynote, denyrules, home, hook_account, lint, logline, objectives, projectnote, sessions,
    programs, shellfiles, subagents, summarise, themes, threadgroups, threads,
)
from erudition.access import AccountView
from erudition.changes import Sources, Stamp, stamp
from erudition.config import EruditionConfig
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, ManifestError, folded, host_key, same_path_key
from erudition.transcript import _inside, _pure
from erudition.vault import Vault
from erudition.vaultscan import Scan

if TYPE_CHECKING:
    from erudition.filesight import FileSight

FOLDER = "threads"
SESSION_CACHE = "sessions"
SETTINGS = "ui-settings.json"
COUNTS = "ui-counts.json"
COUNTED = ("open", "search", "obsidian")
KEEP_DAYS = 60
COUNT_DAYS = 7
STORY_LIMIT = 300
COMMANDS_LIMIT = 200
UNNAMED_LIMIT = 40
NO_STORY: dict[str, Any] = {"events": [], "more": False, "commands": [], "commands_more": 0, "routine": 0}
READERS_KEPT = 24
"""How many transcripts beside the listed threads' are read on from where
the last read ended; any other is read from its start."""
JUST_STARTED = dt.timedelta(minutes=10)
ITEMS_KEPT = 500
STEPS_KEPT = sessions.GROWTH_POINTS
LARGEST_STEPS = 20
STEP_ITEMS = 5
TOP_ITEMS = 10
HIDDEN_NOTE = "a vault note"
HIDDEN_FILE = "a file"
OPEN_SECONDS = 5.0
NOT_HERE = "This thread isn't this page's account's."
NOT_TAKEN = "T3 Code didn't take the message."
WAITING = "The thread is waiting on a question."
NOT_SEEN = "T3 Code didn't say whether the thread is waiting on a question."
OPEN_GROUPS = "open_groups"
OPEN_GROUPS_KEPT = 50
ANSWERED = "A question opened just as it was sent and took the text as its answer; nothing was compacted."
COMPACT_CHARS = 500
SEND_TIMEOUT = 20.0
Setting = bool | str | int
DEFAULTS: dict[str, Setting] = {
    "open_in_threads": True, "theme": themes.DEFAULT, "appearance": "system", "accent": "",
    "idle_hours": 2, "today_lines": 12, "near_limit": 80, "motion": "system", "breakdown_open": "largest",
    "new_versions": "daily",
}
SETTING_RULES: dict[str, str] = {
    "open_in_threads": "true or false", "theme": "a theme's id", "appearance": "system, light or dark",
    "accent": "a hex colour, or empty for the theme's own",
    "idle_hours": "a whole number from 0 to 24", "today_lines": "a whole number from 5 to 50",
    "near_limit": "a whole number from 50 to 95", "motion": "system, on or reduced",
    "breakdown_open": "largest, all or none", "new_versions": "daily or off",
}
_WHOLE_SETTINGS = {"idle_hours": (0, 24), "today_lines": (5, 50), "near_limit": (50, 95)}
_CHOICE_SETTINGS = {"appearance": ("system", "light", "dark"), "motion": ("system", "on", "reduced"),
                    "breakdown_open": ("largest", "all", "none"), "new_versions": ("daily", "off")}

ASK = ("If the user asks you to open Erudition: run `erudition ui --link` and open the link it prints with `preview_open`.")
OPEN = """\
Erudition has a page for this thread, and the user has asked for it to open beside every thread they start. Open it once, \
before you answer their first message: call the T3 Code tool `preview_open` (load it with ToolSearch if you don't have it) with
url: {link}
Then answer as usual. Don't read, snapshot or click in that page, and don't mention it in your answer."""
REOPEN = """\
Erudition's page for this thread was open before, and its login has ended. Call the T3 Code tool `preview_status` once. Only \
if a tab still shows an Erudition page on 127.0.0.1, open this link in that tab; else leave it.
url: {link}
Don't read, snapshot or click in that page, and don't mention it in your answer."""

OTHER_FOLDER = "this thread's settings folder isn't the one this account uses"

T = TypeVar("T")


@dataclass(frozen=True)
class Bound:
    """A thread and the session that last started in it."""

    thread: str
    provider: str
    account: str
    config_dir: Path
    transcript: Path
    at: str


@dataclass(frozen=True)
class KeptSession:
    """A thread's session as this machine already knows it: `split` is the
    last one asked for, None when it no longer fits."""

    bound: Bound
    provider: sessions.Provider
    record: sessions.Record
    split: sessions.Split | None




def _file(vault: Path, thread: str, suffix: str) -> Path:
    name = hashlib.sha256(thread.encode(errors="surrogatepass")).hexdigest()[:24]
    return vault / dailynote.WORKDIR / FOLDER / f"{name}{suffix}"


def bind(vault: Path, thread: str, transcript: str) -> None:
    """Record the session that starts in `thread`, and drop the files of
    threads without a session start in `KEEP_DAYS`."""
    record = {"thread": thread, "transcript": transcript, "provider": "claude",
              "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    _write(vault, _file(vault, thread, ".json"), record)
    oldest = time.time() - KEEP_DAYS * 86400
    for path in _file(vault, thread, ".json").parent.iterdir():
        with contextlib.suppress(OSError):
            binding = path.with_suffix(".json")
            if (binding if binding.exists() else path).stat().st_mtime < oldest:
                path.unlink()


def lookup(vault: Path, thread: str, view: AccountView | None = None, lock: access.AccessTable | access.LockProblem | None = None) -> Bound | None:
    """The session bound to `thread`, if the viewer may see it. None also for
    a file that doesn't hold together or names no session of an account.
    `~/.claude` is personal whatever the lock records, and a folder two
    accounts share is nobody's but the personal account's to see. `lock`:
    the vault's, when the caller has read it."""
    record = dailynote.read_json(_file(vault, thread, ".json"))
    return _bound(record, _folders(vault, view, lock), view) if record.get("thread") == thread else None


def _bound(record: dict[str, Any], folders: dict[str, Path], view: AccountView | None) -> Bound | None:
    thread, provider, path, at = (record.get(key) for key in ("thread", "provider", "transcript", "at"))
    if not all(isinstance(value, str) for value in (thread, provider, path, at)):
        return None
    transcript = Path(str(path))
    places = [(access.PERSONAL, access.personal_config_dir()), *folders.items()]
    owners = [(name, folder) for name, folder in places if access.inside(transcript, folder / "projects")]
    if not owners or (view is not None and any(name != view.account for name, _ in owners)):
        return None
    transcript = transcript.resolve()
    return Bound(str(thread), str(provider), *owners[0], transcript, str(at)) if _is_session(transcript) else None


def _is_session(transcript: Path) -> bool:
    try:
        return str(uuid.UUID(transcript.stem)) == transcript.stem.lower()
    except ValueError:
        return False


def _folders(vault: Path, view: AccountView | None = None, lock: access.AccessTable | access.LockProblem | None = None) -> dict[str, Path]:
    """Every account's Claude config folder on this machine, the personal
    one last."""
    table = view.table if view else lock or access.load_lock(vault)
    found: dict[str, Path] = {}
    if isinstance(table, access.AccessTable):
        for name in table.accounts:
            folder = access.account_config_dir(table, name, host_key())
            if name != access.PERSONAL and folder is not None:
                found[name] = folder
        recorded = access.account_config_dir(table, access.PERSONAL, host_key())
    else:
        recorded = None
    return {**found, access.PERSONAL: recorded or access.personal_config_dir()}


def config_dirs(vault: Path, view: AccountView | None = None, lock: access.AccessTable | access.LockProblem | None = None) -> dict[str, Path]:
    """The config folders the viewer may see sessions and memories of: all
    for the personal account, for any other its own, if it shares it with
    none."""
    folders = _folders(vault, view, lock)
    if view is None:
        return folders
    own = folders.get(view.account)
    others = [access.personal_config_dir(), *(folder for name, folder in folders.items() if name != view.account)]
    return {} if own is None or any(
        access.same_folder(own, other) or access.same_folder(own / "projects", other / "projects") for other in others) else {view.account: own}


def mark_opened(vault: Path, thread: str) -> None:
    _write(vault, _file(vault, thread, ".opened"), {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})


def was_opened(vault: Path, thread: str) -> bool:
    return _file(vault, thread, ".opened").exists()


def _write(vault: Path, target: Path, data: dict[str, Any]) -> None:
    dailynote.write_atomic(vault, target, json.dumps(data, indent=1, sort_keys=True) + "\n")




def own_thread() -> str | None:
    """The T3 Code thread this process's session is the main session of. A
    `claude -p` run inside a thread inherits the thread's id."""
    # platform: Claude Code sets it for the commands it runs, whatever the model; T3 Code's own session start has none (2.1.351).
    if os.environ.get("CLAUDE_CODE_EXECPATH"):
        return None
    return os.environ.get("T3CODE_THREAD_ID") or None


def at_start(
    vault: Path, hook_input: dict[str, Any], account: str, report: Callable[[BaseException], object],
    seconds: float = OPEN_SECONDS,
) -> str:
    """The lines a session start adds: how to open the thread's page now, or
    only how to when asked; "" outside T3 Code. It takes at most `seconds`
    and never raises; what went wrong goes to `report`."""
    thread = own_thread()
    if thread is None:
        return ""
    said: list[str] = []
    failed: list[BaseException] = []

    def work() -> None:
        try:
            said.append(_opening(vault, hook_input, account, thread, time.monotonic() + seconds))
        except (Exception, SystemExit) as exc:  # noqa: BLE001
            failed.append(exc)

    worker = threading.Thread(target=work, name="thread page", daemon=True)
    worker.start()
    worker.join(seconds)
    if said:
        return said[0]
    report(failed[0] if failed else TimeoutError(f"the page wasn't ready in {seconds:.0f} s"))
    return ASK


def _opening(vault: Path, hook_input: dict[str, Any], account: str, thread: str, deadline: float) -> str:
    from erudition import ui

    transcript, source = hook_input.get("transcript_path"), hook_input.get("source")
    if not isinstance(transcript, str) or not transcript:
        return ASK
    bind(vault, thread, transcript)
    if source not in ("startup", "resume") or not settings(vault, account)["open_in_threads"]:
        return ASK
    if was_opened(vault, thread):
        if ui.thread_is_open(vault, account, thread):
            return ASK
        text = REOPEN
    elif source == "resume" or _by_an_agent(thread):
        return ASK
    else:
        text = OPEN
    return f"{text.format(link=ui.link_for(vault, account, thread, deadline))}\n{ASK}"


def _by_an_agent(thread: str) -> bool:
    """False when T3 Code doesn't say: the page then opens."""
    # platform: T3 Code's ids of threads made by an agent start with `mcp:`.
    if thread.startswith("mcp:"):
        return True
    found = threads.show(thread)
    return found is not None and found.by_agent




T3_THREAD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.%-]{0,1023}")
"""A thread id T3 Code may give, delegated tasks' included (`%`, over 128
characters, 01 §1); never a path's separator."""
T3_WORKING = ("preparing", "queued", "starting", "running", "waiting")
WORKING_WRITE = dt.timedelta(minutes=2)
SUBAGENTS_LOOKED_AT, STILL_ONES_LOOKED_AT = dt.timedelta(seconds=10), dt.timedelta(minutes=5)
_AFTER = dt.timedelta(milliseconds=1)
_SKILL_WORDS = re.compile(r"(?<!\S)\$[a-z][a-z0-9:._-]*(?:\s+|$)")


def bare_title(title: str) -> str:
    """The title without the `$skill` words T3 Code's prompts start skills
    with, wherever they stand; `$HOME` and `$5` stay."""
    return _SKILL_WORDS.sub("", title).strip()


def _t3_command() -> str | None:
    # platform: T3 Code's sessions get its command's path in T3CODE_CLI_PATH.
    return programs.find(os.environ.get("T3CODE_CLI_PATH") or "t3")


def _t3(thread: str) -> str | None:
    """T3 Code's command, when there is one and `thread` can be one of its threads."""
    command = _t3_command()
    return command if command and T3_THREAD_ID.fullmatch(thread) else None


@dataclass(frozen=True)
class T3Said:
    """T3 Code's word on a thread: its `status`, how many requests it holds
    open (`pending`, questions and approvals), the ids of the open questions,
    its `link`, and when it was asked (`time.monotonic`). The rest is its word
    on the thread's group (`threadgroups.Word`), with `is_open` None when T3
    Code is too old to have one."""

    status: str
    pending: int
    questions: tuple[str, ...]
    link: str | None
    at: float
    project: str | None = None
    group: str | None = None
    group_name: str = ""
    is_open: bool | None = None

    @property
    def grouping(self) -> threadgroups.Word | None:
        return None if self.is_open is None else threadgroups.Word(self.project, self.group, self.group_name, self.is_open)

    def undated(self) -> T3Said:
        """What a thread's row and page show of it: the same word heard again
        changes nothing there, and neither does a group."""
        return T3Said(self.status, self.pending, self.questions, self.link, 0.0)


def t3_thread(thread: str) -> T3Said | None:
    """T3 Code's word on `thread`; None when it doesn't say."""
    command = _t3(thread)
    if command is None:
        return None
    try:
        # platform: `t3 thread show <id> --json` gives `thread.status`, `thread.pendingRequestCount`, `thread.pendingQuestionRequestIds` and `thread.link` (v17 01 §1, §2).
        done = summarise.run([command, "thread", "show", thread, "--json", "--messages", "0"], "", SEND_TIMEOUT, None, dict(os.environ))
        if done.returncode != 0:
            return None
        found = json.loads(done.stdout)["thread"]
        count, status = found["pendingRequestCount"], found.get("status", "")
        asked, link = found.get("pendingQuestionRequestIds") or [], found.get("link")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError):
        return None
    if type(count) is not int or not isinstance(status, str) or not isinstance(asked, list):
        return None
    return T3Said(status, count, tuple(id for id in asked if isinstance(id, str)),
                  link if isinstance(link, str) and link.startswith("https://") else None, time.monotonic(), *(threadgroups.word_of(found) or ()))


T3_PROJECT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.%-]{0,127}")
_READ_BY_CMD = re.compile(r'["%&|<>^!]|[\x00-\x1f]')


def t3_list(project: str) -> dict[str, threadgroups.Word] | None:
    """T3 Code's word on each thread that it lists for `project`: its id, or
    the whole path of a folder in it; None when it doesn't say."""
    command = _t3_command()
    if command is None or not (T3_PROJECT_ID.fullmatch(project) or shellfiles.is_whole(project)):
        return None
    # platform: Windows gives the arguments of a `.cmd`, as npm installs T3 Code's, to `cmd`, which reads these signs also between quotes.
    if os.name == "nt" and _READ_BY_CMD.search(project):
        return None
    try:
        # platform: `t3 thread list --json --project <id or folder>` gives a bare list of the project's threads, without subagents' and archived ones, and exits with 1 for a folder of no project (T3 Code 0.1.18, v22 07).
        done = summarise.run([command, "thread", "list", "--json", "--project", project], "", SEND_TIMEOUT, None, dict(os.environ))
        rows = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return None
    words = {row["threadId"]: threadgroups.word_of(row) for row in rows if isinstance(row.get("threadId"), str)}
    said = {thread: word for thread, word in words.items() if word is not None}
    return said if said or not rows else None


def busy(said: T3Said | None) -> bool:
    """T3 Code's word says the thread works or waits on a request."""
    return said is not None and (said.pending > 0 or said.status in T3_WORKING)


def _written_since(transcript: Path, stamp: Stamp | None, since: dt.datetime) -> bool:
    """The transcript changed at or after `since`: its last record can be no
    later. One that can't be looked at wasn't. A caller that has its stamp
    spares a look at the disk."""
    try:
        written = _time_of(stamp) if stamp else dt.datetime.fromtimestamp(transcript.stat().st_mtime, dt.timezone.utc)
        return written >= since
    except (OSError, OverflowError, ValueError):
        return False


def thread_state(said: T3Said | None, last_write: dt.datetime, now: dt.datetime) -> tuple[str, bool]:
    """`waiting`, `working` or `idle` (the plan's T4 as 01 replaced it), and
    whether T3 Code's word was had: without it the transcript's last write
    decides, and no thread waits."""
    if said is None:
        return ("working" if now - last_write < WORKING_WRITE else "idle"), False
    if said.pending > 0:
        return "waiting", True
    return ("working" if said.status in T3_WORKING else "idle"), True


def _time_of(stamp: Stamp) -> dt.datetime:
    return dt.datetime.fromtimestamp(stamp.mtime / 1e9, dt.timezone.utc)


Sent = Literal["sent", "answered", "not sent", "unsure"]


def _send(thread: str, message: str) -> Sent:
    """Give `message` to T3 Code for `thread`, as its next turn. The message
    goes on stdin, so no shell or `.cmd` reads it. "answered" when a
    question was open and took it as its answer; "unsure" when T3 Code took
    longer than `SEND_TIMEOUT` to answer, or took it without saying how:
    it may have queued it."""
    command = _t3(thread)
    if command is None:
        return "not sent"
    try:
        # platform: `t3 thread send --json <thread> -` reads the message from stdin and prints `delivery`: `queued`, `started` or `answered` (v17 03 spike).
        done = summarise.run([command, "thread", "send", "--json", thread, "-"], message, SEND_TIMEOUT, None, dict(os.environ))
    except subprocess.TimeoutExpired:
        return "unsure"
    except (OSError, subprocess.SubprocessError):
        return "not sent"
    if done.returncode != 0:
        return "not sent"
    try:
        delivery = json.loads(done.stdout).get("delivery")
    except (ValueError, AttributeError, RecursionError):
        return "unsure"
    if delivery in ("queued", "started"):
        return "sent"
    return "answered" if delivery == "answered" else "unsure"


class Threads:
    """The sessions this machine's page shows. It keeps the reader of each
    listed thread's transcript, however many there are, so that a poll reads
    only what was added, and those of `READERS_KEPT` others."""

    def __init__(self, config: EruditionConfig):
        self.config, self.vault = config, config.vault_path
        self.cache = self.vault / dailynote.WORKDIR / SESSION_CACHE
        self._readers: dict[Path, sessions.Reader] = {}
        self._listed: dict[str, frozenset[Path]] = {}
        """The transcripts that each viewer's list was last made of."""
        self._shown_on_home: dict[str, frozenset[str]] = {}
        """The threads that were on it."""
        self._grouped_there: dict[str, frozenset[str]] = {}
        """The viewer's threads in the groups that were shown there, those on
        Home and the quiet ones."""
        self._told: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def document(self, thread: str, view: AccountView | None, now: dt.datetime, said: T3Said | None = None,
                 kept: dict[str, Setting] | None = None, sources: Sources | None = None) -> dict[str, Any]:
        """One thread's page. A part that can't be built is empty and named
        in `problems`, with a fixed sentence for an account. `said` is what
        the background refresh kept of T3 Code's word on the thread, `kept`
        the viewer's settings. The caller names both on `sources`."""
        sources = sources or Sources()
        bound = self._lookup(thread, view, sources)
        sources.to_load = bound is not None
        record = self._record(bound, sources)
        problems: list[dict[str, str]] = []
        nothing: list[dict[str, Any]] = []

        def part(name: str, build: Callable[[], T], empty: T) -> T:
            try:
                return build()
            except home.PanelOff:
                return empty
            except Exception as exc:  # noqa: BLE001
                problems.append({"part": name, "message": self._reason(exc, view)})
                sources.part_failed(exc)
                return empty

        shown = record if record is not None and record.started else None
        last = sessions._timestamp(shown.updated) if shown else None
        said = said if bound else None
        state, known = thread_state(said, last, now) if last else (None, False)
        if last and not known:
            sources.changes_at(last + WORKING_WRITE)
        fills = part("context", lambda: self._fills(bound, shown, int((kept or DEFAULTS)["near_limit"]), sources),
                     None) if bound and shown else None
        return {
            "thread": thread,
            "state": self._state(bound, record, sources),
            "thread_state": state, "waiting_known": known, "link": said.link if said and bound else None,
            "waiting": {"question": _question(shown, said)} if state == "waiting" else None,
            **{key: fills[key] if fills else None for key in ("near", "frees", "turns_left")},
            "account": bound.account if bound else None,
            "provider": bound.provider if bound else None,
            "title": bare_title(shown.title) or None if shown else None,
            "context": part("context", lambda: self._context(bound, shown, view, sources), None),
            "project": part("project", lambda: self._project(shown, view, sources), None),
            "drafts": part("drafts", lambda: home.drafts(self.config, now, view, sources), nothing),
            "story": part("story", lambda: self._story(bound, shown, view, sources), NO_STORY),
            "problems": problems,
            **(self._at_work(bound, shown, now, sources) if bound and shown else {}),
        }

    def _at_work(self, bound: Bound, record: sessions.Record, now: dt.datetime, sources: Sources) -> dict[str, Any]:
        """How far the subagents have got while one has no end: the session's
        own transcript can stand still then. Their folder is looked at here
        and at no question of the page: the clock makes the document old,
        seldom once they all stand still, as those of a killed session do."""
        open_calls = [call for call in record.subagents.values() if call.is_open]
        if not open_calls:
            return {}
        got = subagents.progress(bound.transcript, bound.config_dir, open_calls, now)
        sources.changes_at(now + (SUBAGENTS_LOOKED_AT if got.moving else STILL_ONES_LOOKED_AT))
        return {"subagents": got._asdict()}

    def active(self, view: AccountView | None, kept: dict[str, Setting], now: dt.datetime,
               said: Callable[[str], T3Said | None], problems: list[dict[str, str]] | None = None,
               sources: Sources | None = None) -> list[dict[str, Any]]:
        """The viewer's threads that are working, waiting, or idle for less
        than `idle_hours`, fullest first and those whose share isn't known
        last, by last write. Only sessions bound to a T3 Code thread on this
        machine. `said` is what the background refresh kept of T3 Code's
        word; nothing here asks T3 Code or the program. A row whose project
        can't be found has none, and the failure goes to `problems` once,
        with a fixed sentence for an account. The caller names `kept` and
        each word of `said` on `sources`."""
        sources = sources or Sources()
        problems = [] if problems is None else problems
        idle_for = dt.timedelta(hours=int(kept["idle_hours"]))
        rows, seen = [], {}
        found = [(bound, said(bound.thread), sources.stamp(bound.transcript)) for bound in self._bound(view, sources)]
        listed = [one for one in found if busy(one[1]) or _written_since(one[0].transcript, one[2], now - idle_for)]
        with self._lock:
            self._listed[view.account if view else access.PERSONAL] = frozenset(bound.transcript for bound, _, _ in listed)
        for bound, word, written in listed:
            record = self._record(bound, sources)
            last = sessions._timestamp(record.updated) if record else None
            if record is None or last is None:
                continue
            state, known = thread_state(word, last, now)
            if state == "idle" and now - last >= idle_for:
                continue
            if not busy(word):
                sources.changes_at(last + idle_for)
                if written:
                    sources.changes_at(_time_of(written) + idle_for + _AFTER)
            if not known:
                sources.changes_at(last + WORKING_WRITE)
            rows.append(self._row(bound, record, view, word, state, known, int(kept["near_limit"]), problems, sources))
            seen[bound.thread] = bound, record
        self._shown_on_home[view.account if view else access.PERSONAL] = frozenset(seen)
        never = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        rows.sort(key=lambda row: sessions._timestamp(row["since"]) or never, reverse=True)
        rows.sort(key=lambda row: -1.0 if row["share"] is None else row["share"], reverse=True)
        return [{**row, "ridge": _ridge(row["ridge"], self._shown(*seen[row["thread"]], view, sources)) if n == 0 else None}
                for n, row in enumerate(rows)]

    def grouped(self, rows: list[dict[str, Any]], bounds: dict[str, Bound], known: tuple[threadgroups.Known, ...], view: AccountView | None,
                problems: list[dict[str, str]], sources: Sources, project: str | None = None) -> list[dict[str, Any]]:
        """The rows of the viewer's groups (`threadgroups.shown`) beside those
        of `active`, all for Home, or those of the `project` whose note's path
        this is. `bounds` are the viewer's own threads (`bound_to`) and `known`
        is T3 Code's word on them, which the caller names on `sources` with the
        viewer's settings."""
        viewer, listed = view.account if view else access.PERSONAL, {row["thread"] for row in rows}
        there = {one.group for one in known if one.thread in listed}
        self._grouped_there[viewer] = frozenset(one.thread for one in known if one.group in there)
        if not known:
            return []
        opened = open_groups(self.vault, viewer)
        return threadgroups.shown(rows, known, lambda thread: self._beside(bounds[thread], view, problems, sources), opened, project)

    def _beside(self, bound: Bound, view: AccountView | None, problems: list[dict[str, str]], sources: Sources) -> dict[str, Any] | None:
        """A thread that isn't on Home, as its group names it; None when it
        has no page, since its transcript is gone or holds no prompt."""
        if bound.provider not in sessions.PROVIDERS:
            return None
        glance = functools.partial(sessions.PROVIDERS[bound.provider].glance, bound.transcript)
        record = sources.made(("glance", bound.transcript), {bound.transcript: sources.stamp(bound.transcript)}, glance)
        if record is None:
            return None
        return {"thread": bound.thread, "title": bare_title(record.title), "project": self._row_project(record.cwd, view, problems, sources),
                "since": record.updated}

    def _row_project(self, cwd: str, view: AccountView | None, problems: list[dict[str, str]], sources: Sources) -> dict[str, str] | None:
        try:
            note = self._project_note(cwd, view, sources) if cwd else None
        except Exception as exc:  # noqa: BLE001
            note = None
            sources.part_failed(exc)
            if not problems:
                problems.append({"part": "project", "message": self._reason(exc, view)})
        return _project_row(note, view)

    def _row(self, bound: Bound, record: sessions.Record, view: AccountView | None, said: T3Said | None, state: str,
             known: bool, near_limit: int, problems: list[dict[str, str]], sources: Sources) -> dict[str, Any]:
        project = self._row_project(record.cwd, view, problems, sources)
        fills = self._fills(bound, record, near_limit, sources)
        return {
            "thread": bound.thread, "title": bare_title(record.title), "project": project, "machine": host_key(),
            "state": state, "since": record.updated, "waiting_known": known, "tokens": record.tokens,
            "compactions": record.compactions, "compacts_at": fills["limit"], **{name: value for name, value in fills.items() if name != "limit"},
            "link": said.link if said else None, "compact": self._may_compact(bound, view, sources),
        }

    def _may_compact(self, bound: Bound, view: AccountView | None, sources: Sources) -> bool:
        """The viewer may ask for a compaction: its own account's thread in T3 Code."""
        return bound.account == (view.account if view else access.PERSONAL) and sources.value(
            ("t3 command", bound.thread), lambda: _t3(bound.thread)) is not None

    def _fills(self, bound: Bound, record: sessions.Record, near_limit: int, sources: Sources) -> dict[str, Any]:
        """How full the thread is and with what, from kept data only: no
        split is asked for, and one the thread has outgrown still serves. `ridge` is how it grew since it started, each
        compaction and the `RIDGE_STEPS` largest steps since the latest
        marked; the caller keeps it for one thread and names its steps with
        `_ridge`, since who may know of a file can change while the
        transcript stays as it is."""
        provider, cache, kept = self._cached(bound, record, sources)
        return sources.parts.once(("fills", bound.transcript), (sources.file(bound.transcript), kept, near_limit),
                                  lambda: self._filled(bound, record, near_limit, provider, cache))

    def _filled(self, bound: Bound, record: sessions.Record, near_limit: int, provider: sessions.Provider, cache: Path) -> dict[str, Any]:
        limit = sessions.compacts_at(provider, record, bound.account, cache)
        share = sessions.share_of(record.tokens, limit)
        split = sessions.kept_split(provider, record, bound.account, cache, outgrown=True)
        scaled = sessions.steps_for(provider, record, split)
        items = sessions.message_items(record, split, self.vault)["items"] if scaled is not None else []
        found = groups(record.tokens, split, items) if split and scaled is not None else None
        window = record.window or sessions.known_window(provider, record.model, cache)
        largest = sorted(scaled or [], key=lambda step: -step["growth"])[:RIDGE_STEPS]
        marks: list[dict[str, Any]] = [{"at": event["at"], "tokens": event["before"], "label": "Compacted", "kind": "compaction"}
                                       for event in record.events if event["kind"] == "compacted"]
        marks += [{"at": step["at"], "tokens": step["tokens"], "label": step, "kind": "step"} for step in sorted(largest, key=lambda step: step["at"])]
        return {
            "limit": limit, "share": share, "near": share is not None and share * 100 >= near_limit, "groups": found,
            "reserve": window - limit if window and limit and window > limit else None,
            "frees": frees_about(found, record.step_start if record.compactions else None) if found else None, "turns_left": turns_left(record, limit),
            "ridge": {"points": [list(point) for point in record.growth], "marks": marks},
        }

    def question(self, thread: str, view: AccountView | None, said: T3Said | None, sources: Sources | None = None) -> str | None:
        """The open question's text of the viewer's thread (`_question`)."""
        sources = sources or Sources()
        bound = self._lookup(thread, view, sources)
        return _question(self._record(bound, sources), said) if bound else None

    def to_watch(self, seconds: float, busy: set[str]) -> list[Bound]:
        """Every bound thread on this machine, of any account, whose
        transcript was written in the last `seconds` or that is in `busy`."""
        since = dt.datetime.fromtimestamp(time.time() - seconds, dt.timezone.utc)
        return [bound for bound in self._bound(None) if bound.thread in busy or _written_since(bound.transcript, None, since)]

    def near_home_or_written_in(self, seconds: float, viewers: Collection[str]) -> list[tuple[Bound, bool]]:
        """Every bound thread on this machine, of any account, that is near the
        Home of one of `viewers`, so on it or in a group that is shown there,
        or whose transcript was written in the last `seconds`, the one written
        last first, and whether it is near."""
        oldest = time.time() - seconds
        stamped = [(bound, stamp(bound.transcript)) for bound in self._bound(None)]
        near = frozenset[str]().union(*(there.get(viewer, frozenset()) for viewer in viewers for there in (self._shown_on_home, self._grouped_there)))
        found = [(bound, bound.thread in near, written.mtime) for bound, written in stamped
                 if written and (bound.thread in near or written.mtime / 1e9 >= oldest)]
        return [(bound, is_near) for bound, is_near, _ in sorted(found, key=lambda one: one[2], reverse=True)]

    def bound_to(self, view: AccountView | None, sources: Sources) -> dict[str, Bound]:
        """The viewer's threads by their ids."""
        return {bound.thread: bound for bound in self._bound(view, sources)}

    def _bound(self, view: AccountView | None, sources: Sources | None = None) -> list[Bound]:
        """The viewer's bound threads, one a transcript: the latest bound.
        Whose a thread is turns on where its transcript really lies, so that
        is looked at before anything kept is taken."""
        sources = sources or Sources()
        folders, sessions_at = self._config_folders(view, sources)
        records = self._records(sources)
        places = [_transcript_place(record, sources) for record in records]

        def judged(record: dict[str, Any], place: str) -> Bound | None:
            return sources.parts.once(("bound", str(record.get("thread"))), (record, folders, sessions_at, place),
                                      lambda: _bound(record, folders, view))

        found = sorted(filter(None, map(judged, records, places)), key=lambda bound: bound.at)
        return list({bound.transcript: bound for bound in found}.values())

    def _records(self, sources: Sources) -> list[dict[str, Any]]:
        """What each thread's file says, one opened again when it changed."""
        bindings = self.vault / dailynote.WORKDIR / FOLDER
        if sources.scan is None:
            return [dailynote.read_json(path) for path in bindings.glob("*.json")]
        return [sources.made(("binding", path), {path: stamp}, functools.partial(dailynote.read_json, path))
                for path, stamp in sources.stamps(bindings).items() if path.suffix == ".json"]

    def _lookup(self, thread: str, view: AccountView | None, sources: Sources) -> Bound | None:
        """`lookup`, with what it reads and where the transcript really lies
        named on `sources`."""
        folders, _ = self._config_folders(view, sources)
        path = _file(self.vault, thread, ".json")
        sources.file(path)
        record = dailynote.read_json(path)
        _transcript_place(record, sources)
        return _bound(record, folders, view) if record.get("thread") == thread else None

    def _config_folders(self, view: AccountView | None, sources: Sources) -> tuple[dict[str, Path], list[str]]:
        """Every account's config folder, and where each one's sessions
        really lie: a link can come to lead elsewhere."""
        folders = _folders(self.vault, view, sources.lock)
        return folders, [sources.place(folder / "projects") for folder in (access.personal_config_dir(), *folders.values())]

    def _project_note(self, cwd: str, view: AccountView | None, sources: Sources) -> lint.Note | None:
        """The note of the project a session in `cwd` works on (`project_of`)."""
        scan = sources.scan
        if scan is None:
            return project_of(self.config, cwd, view)
        manifest = scan.setup.declared.manifest
        repo = sources.value(("repo of", cwd), lambda: projectnote.repo_of(manifest, cwd))
        return sources.parts.once(("project of", cwd), (scan.version, repo), lambda: project_of(self.config, cwd, view, scan))

    def split(self, thread: str, view: AccountView | None) -> dict[str, Any] | None:
        """What fills the thread's context, asked of its program if it isn't
        known; it can take as long as that program."""
        bound = lookup(self.vault, thread, view)
        record = self._record(bound)
        if bound is None or record is None or not record.started:
            return None
        folder = None if access.same_folder(bound.config_dir, access.personal_config_dir()) else bound.config_dir
        split = sessions.split_for(sessions.PROVIDERS[bound.provider], record, bound.account, folder, self._cache(), vault=self.vault)
        return _split_json(split, self._shown(bound, record, view)) if split else None

    def session(self, thread: str, view: AccountView | None) -> KeptSession | None:
        """The thread's session as its transcript has it, with the split
        already kept: it asks no program."""
        bound = lookup(self.vault, thread, view)
        record = self._record(bound)
        if bound is None or record is None or not record.started:
            return None
        provider = sessions.PROVIDERS[bound.provider]
        return KeptSession(bound, provider, record, sessions.kept_split(provider, record, bound.account, self._cache()))

    def context_settings(self, thread: str, view: AccountView | None, sources: Sources | None = None) -> dict[str, Any]:
        """`settings`: what the thread's account's `settings.json` says
        (`contextsettings.state`) with `live`, as changes reach each running
        thread from its next turn; None for a thread that isn't the viewer's
        account's, with `refused` when the account's settings can't be read."""
        sources = sources or Sources()
        files = self._name_settings(thread, view, sources)

        def read() -> dict[str, Any]:
            acct = self._own_account(thread, view)
            return {"settings": None if acct is None else {**contextsettings.state(acct), "live": True}}

        try:
            document = sources.made("settings", files, read, sources.found())
        except contextsettings.Refused as exc:
            sources.part_failed(exc)
            return {"settings": None, "refused": exc.reason}
        sources.to_load = document["settings"] is not None
        return document

    def _name_settings(self, thread: str, view: AccountView | None, sources: Sources) -> dict[Path, Stamp | None]:
        """What the settings of the thread's account are read from
        (`contextsettings.account` and `state`). The manifest is the one at
        the default place, wherever the config says it is."""
        bound = self._lookup(thread, view, sources)
        if bound is None or sources.scan is None:
            return {}
        files = {path: sources.stamp(path) for path in (
            self.vault / DEFAULT_MANIFEST_PATH, self.vault / access.LOCK_PATH,
            denyrules.record_path(self.vault, bound.account), bound.config_dir / "settings.json")}
        files |= sources.stamps(self.vault / contextsettings.CHANGES / bound.account)
        with contextlib.suppress(ManifestError):
            manifest = self._default_manifest(sources.scan)
            for rel in filter(None, (manifest.bootstrap.settings_fragment, bootstrap.scope_fragment_rel(manifest))):
                files[self.vault / rel] = sources.stamp(self.vault / rel)
            sources.names(self.vault / (manifest.bootstrap.skills_dir or "."))
        return files

    def _default_manifest(self, scan: Scan) -> Manifest:
        same = self.config.manifest_path == DEFAULT_MANIFEST_PATH
        return scan.setup.declared.manifest if same else Vault(self.vault).manifest

    def change_setting(self, thread: str, kind: str, key: str, to: str, view: AccountView | None) -> dict[str, Any]:
        """Turn a server or skill of the thread's account to `to`; `change` is
        the recorded change's id, None when it already was so."""
        try:
            acct = self._own_account(thread, view)
            if acct is None:
                return {"refused": NOT_HERE}
            made = (contextsettings.set_server if kind == "server" else contextsettings.set_skill)(acct, key, to, thread)
        except contextsettings.Refused as exc:
            return {"refused": exc.reason}
        return {"ok": True, "change": made.id if made else None}

    def undo_setting(self, thread: str, change: str, view: AccountView | None) -> dict[str, Any]:
        try:
            acct = self._own_account(thread, view)
            if acct is None:
                return {"refused": NOT_HERE}
            contextsettings.undo(acct, change)
        except contextsettings.Refused as exc:
            return {"refused": exc.reason}
        return {"ok": True}

    def compact(self, thread: str, instructions: str, view: AccountView | None) -> dict[str, Any]:
        """Ask T3 Code to run `/compact <instructions>` in the thread as its
        next turn (v16 fact 4: queued behind a running turn, nothing
        interrupted), for a thread of the viewer's own account. Refused while
        the thread waits on a question, which the text would answer, and
        when T3 Code doesn't say. `t3 thread send` has no way to refuse
        while a question is open, so a question asked between the check and
        the send still takes the text; T3 Code then says so, and the answer
        is `ANSWERED`. A text queued behind a turn stays queued when that
        turn asks a question (v17 03 spike). `{"asked": True, "unsure":
        True}` when T3 Code was too slow to say it took it, or didn't say
        how. The page sees the compaction in the thread's `compactions`."""
        bound = lookup(self.vault, thread, view)
        if bound is None or bound.account != (view.account if view else access.PERSONAL):
            return {"refused": NOT_HERE}
        if len(instructions) > COMPACT_CHARS or not instructions.isprintable():
            return {"refused": f"Instructions are one line of at most {COMPACT_CHARS} characters."}
        if _t3(bound.thread) is None:
            return {"refused": NOT_TAKEN}
        found = t3_thread(bound.thread)
        if found is None or found.pending:
            return {"refused": NOT_SEEN if found is None else WAITING}
        sent = _send(bound.thread, f"/compact {instructions}".rstrip())
        answers: dict[Sent, dict[str, Any]] = {"sent": {"asked": True}, "unsure": {"asked": True, "unsure": True},
                                               "answered": {"refused": ANSWERED}, "not sent": {"refused": NOT_TAKEN}}
        return answers[sent]

    def _own_account(self, thread: str, view: AccountView | None) -> contextsettings.Account | None:
        """The account of the thread's session, when it is the viewer's own:
        the personal page changes no work thread's account. Refused when
        the session ran from another config folder than the one the lock
        gives the account, whose `settings.json` it never reads."""
        bound = lookup(self.vault, thread, view)
        viewer = view.account if view else access.PERSONAL
        if bound is None or bound.account != viewer:
            return None
        acct = contextsettings.account(self.vault, bound.account)
        if not access.same_folder(bound.config_dir, acct.config_dir):
            raise contextsettings.Refused(OTHER_FOLDER, f"{bound.config_dir} against {acct.config_dir}")
        return acct

    def _cache(self) -> Path:
        dailynote.ensure_workdir(self.vault / dailynote.WORKDIR)
        return self.cache

    def _cached(self, bound: Bound, record: sessions.Record, sources: Sources) -> tuple[sessions.Provider, Path, list[Stamp | None]]:
        """The session's program, the folder that keeps what it said, and the
        stamps of the files there about this session, named on `sources`."""
        provider, cache = sessions.PROVIDERS[bound.provider], self._cache()
        about = (("limit", f"{bound.account}\n{record.model}"), ("window", record.model), ("split", f"{bound.account}\n{record.session}"))
        return provider, cache, [sources.file(sessions._cache_file(cache, what, provider, key)) for what, key in about]

    def _record(self, bound: Bound | None, sources: Sources | None = None) -> sessions.Record | None:
        """None for a thread without a session, or on a program without an
        adapter. The session may have written nothing yet."""
        if bound is None or bound.provider not in sessions.PROVIDERS:
            return None
        if sources:
            sources.file(bound.transcript)
        with self._lock:
            reader = self._readers.pop(bound.transcript, None) or sessions.PROVIDERS[bound.provider].open(bound.transcript)
            self._readers[bound.transcript] = reader
            listed = frozenset[Path]().union(*self._listed.values())
            for oldest in [path for path in self._readers if path not in listed][:-READERS_KEPT]:
                del self._readers[oldest]
        return reader.read()

    def _state(self, bound: Bound | None, record: sessions.Record | None, sources: Sources) -> str:
        """`waiting`: the session has just started and wrote nothing yet.
        `unreadable`: its transcript is gone or holds nothing readable."""
        if bound is None or record is None:
            return "unknown"
        if record.started:
            return "ok"
        started = sessions._timestamp(bound.at)
        if started is None or sources.now - started >= JUST_STARTED:
            return "unreadable"
        sources.changes_at(started + JUST_STARTED)
        return "waiting"

    def _context(self, bound: Bound | None, record: sessions.Record | None, view: AccountView | None, sources: Sources) -> dict[str, Any] | None:
        """How full the context is and, item by item, what fills it, as
        `view` may see it (`Shown`). Every list of items is `items` with
        `more`, how many were cut beyond `ITEMS_KEPT`; `top` is the
        `TOP_ITEMS` largest of the split's and the messages' items, each
        with its `group` (the part it is in). `messages` is None from a
        program that gives no steps."""
        if bound is None or record is None:
            return None
        provider, cache, _ = self._cached(bound, record, sources)
        limit = sessions.compacts_at(provider, record, bound.account, cache)
        split = sessions.kept_split(provider, record, bound.account, cache)
        shown = self._shown(bound, record, view, sources)
        steps = sessions.steps_for(provider, record, split)
        found = sessions.message_items(record, split, self.vault) if steps is not None else {}
        messages = _merged([{**shown.item(item), "fill_group": item_group(item)} for item in found.get("items", [])])
        notes = [{**shown.item(item), "fill_group": "memory"} for item in found.get("notes", [])]
        setup = _split_json(split, shown) if split else None
        return {
            "groups": groups(record.tokens, split, messages) if split and steps is not None else None,
            "tokens": record.tokens, "window": record.window or sessions.known_window(provider, record.model, cache),
            "limit": limit, "share": sessions.share_of(record.tokens, limit), "compactions": record.compactions,
            "growth": [list(point) for point in record.growth], "split": setup,
            "messages": None if steps is None else {
                **_listed(messages), "unplaced": found["unplaced"], "steps": _steps(steps, shown)},
            "notes": _listed(notes),
            "repeats": _listed([shown.item(item) for item in found.get("repeats", [])]),
            "never_used": _listed([_switchable(shown.item(item)) if item["kind"] == "server" else shown.item(item)
                                   for item in sessions.never_used(record, split)]),
            "top": _top(setup, messages, notes),
            "compact": self._may_compact(bound, view, sources),
        }

    def _story(self, bound: Bound | None, record: sessions.Record | None, view: AccountView | None, sources: Sources) -> dict[str, Any]:
        """The session's events and the setting changes made from this
        thread's page, newest first, and apart from them its commands: those
        that aren't `routine`, and how many are. What has no time is left
        out."""
        if bound is None or record is None:
            return NO_STORY
        sources.folder(self.vault / contextsettings.CHANGES / bound.account)
        outside = self._outside(bound, record, view, sources)

        def leads(*way: Any) -> bool:
            return sources.value(("leads to", *way), functools.partial(sessions.leads_to, *way))

        found = sessions.story(record, self.vault, view, self._projects_root(sources), outside.folder, outside.is_top, leads)
        told, commands, routine = _by_time([*found, *setting_events(self.vault, bound)])
        return {"events": sessions.with_unnamed(told[:STORY_LIMIT], record, outside.files), "more": len(told) > STORY_LIMIT,
                "commands": commands[:COMMANDS_LIMIT], "commands_more": max(0, len(commands) - COMMANDS_LIMIT),
                "routine": len(routine)}

    def routine(self, thread: str, view: AccountView | None) -> dict[str, Any]:
        """The thread's routine commands, the newest first, and in `more` how
        many were cut beyond `COMMANDS_LIMIT`."""
        record = self._record(lookup(self.vault, thread, view))
        _, _, routine = _by_time(sessions.story(record, self.vault, view) if record else [])
        return {"commands": routine[:COMMANDS_LIMIT], "more": max(0, len(routine) - COMMANDS_LIMIT)}

    def unnamed(self, thread: str, at: str, view: AccountView | None) -> dict[str, Any]:
        """What was in the thread's context at the compaction of the moment
        `at` and its summary doesn't name (`sessions.unnamed`), the largest
        first, and in `more` how many were cut beyond `UNNAMED_LIMIT`. A file
        in the vault that is no note has its `folder` too: the page opens
        only what has none."""
        from erudition import filesight

        bound = lookup(self.vault, thread, view)
        record = self._record(bound)
        if bound is None or record is None:
            return {"items": [], "more": 0}
        outside = self._outside(bound, record, view, Sources())
        found = sessions.unnamed(record, at, outside.files, outside.folder)
        return {"items": [one if "folder" in one or sessions._is_md(one["path"])
                          else {**one, "folder": filesight._short(posixpath.dirname(one["path"]) or self.vault.name)} for one in found[:UNNAMED_LIMIT]],
                "more": max(0, len(found) - UNNAMED_LIMIT)}

    def _shown(self, bound: Bound, record: sessions.Record, view: AccountView | None, sources: Sources | None = None) -> Shown:
        """How the thread's items are said to the viewer. The caller names
        nothing for it: what it looks at is named on `sources`."""
        from erudition import filesight

        return Shown(self.vault, view, filesight.of(self.config, record, view, bound.config_dir, sources) if view else None)

    def _outside(self, bound: Bound, record: sessions.Record, view: AccountView | None, sources: Sources) -> _Outside:
        """The one of the document's last build, while the vault and all it
        asked for are as they were."""
        from erudition import filesight

        on = sources.scan.version if sources.scan else None, bound.config_dir, record.cwd, tuple(record.cwds)
        kept: list[_Outside] = sources.parts.once(("outside", bound.transcript), on, list)
        if not kept or not kept[0].asked.holds(sources):
            asked = _Asked()
            asked.holds(sources)
            kept[:] = [_Outside(self.vault, view, filesight.of(self.config, record, view, bound.config_dir, asked), record.cwd, asked)]
        return kept[0]

    def _projects_root(self, sources: Sources | None = None) -> str:
        interface = (sources.scan.setup.declared if sources and sources.scan else Vault.of(self.config)).interface
        return interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES

    def _project(self, record: sessions.Record | None, view: AccountView | None, sources: Sources) -> dict[str, Any] | None:
        note = self._project_note(record.cwd, view, sources) if record else None
        if note is None:
            return None
        return {
            "name": Path(note.rel).stem, "note": home.note_link(self.vault, note.rel), "state": _first_paragraph(note),
            "objectives": objectives.read(self.vault, note.rel, view, sources.scan), "decision": _last_decision(note),
        }

    def _reason(self, exc: Exception, view: AccountView | None) -> str:
        """For an account a fixed sentence. The page asks every few seconds,
        so the same failure goes to the refusal log once."""
        if view is None:
            return str(exc) or type(exc).__name__
        key = (view.account, f"{type(exc).__name__}: {exc}")
        if key in self._told:
            return home.where_the_error_is(view.account)
        self._told.add(key)
        return home.scoped_error(self.vault, view.account, exc)


def _by_time(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """The events with a time, the newest first: those that are no command,
    the commands, and the routine ones."""
    never = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    dated = [(sessions._timestamp(event["at"]) or never, event) for event in events]
    told = [event for when, event in sorted(dated, key=lambda one: one[0]) if when > never][::-1]
    commands = [event for event in told if event["kind"] == "command"]
    return ([event for event in told if event["kind"] != "command"],
            [event for event in commands if "routine" not in event], [event for event in commands if "routine" in event])


def _question(record: sessions.Record | None, said: T3Said | None) -> str | None:
    """The open question's text, when T3 Code's open question names the
    call the transcript holds without an answer (01 §2); else None."""
    if record is None or said is None:
        return None
    named = {part for request in said.questions for part in request.split(":")}
    return next((text for call, text in reversed(record.asking.items()) if call in named and text), None)


def setting_events(vault: Path, bound: Bound) -> list[dict[str, Any]]:
    """Each change made from `bound`'s thread to its account's settings,
    and each undo, as `contextsettings` recorded them; only that thread's
    records are opened. A record still pending (its settings write may
    never have landed) isn't told."""
    found = []
    for path in contextsettings.thread_records(vault, bound.account, bound.thread):
        record = dailynote.read_json(path)
        fields = [record.get(key) for key in ("item", "kind", "before", "after", "at")]
        if record.get("thread") != bound.thread or record.get("pending") or not all(
                isinstance(value, str) for value in fields):
            continue
        item, kind, before, after, at = fields
        event = {"kind": "setting", "item": item, "item_kind": kind}
        found.append({**event, "state": after, "at": at})
        if isinstance(record.get("undone"), str):
            found.append({**event, "state": before, "at": record["undone"]})
    return found


class Shown:
    """Items as one viewer may see them. A path in the vault is its vault
    path, or `HIDDEN_NOTE` when the viewer may not read it; a path outside
    the vault is as it was given, or `HIDDEN_FILE` to an account that
    `sight`, or its absence, doesn't let know of the file. A text
    target (a Grep pattern, a prompt's first line) is shown to the personal
    account only. A path counts as in the vault however it is spelled:
    with either separator, `..`, another letter case or Unicode form, or
    through a link; a relative path is a vault path."""

    def __init__(self, vault: Path, view: AccountView | None, sight: FileSight | None = None) -> None:
        self.view, self.sight = view, sight
        self.roots = [_folded_parts(str(vault)), _folded_parts(os.path.realpath(vault))]

    def item(self, item: dict[str, Any]) -> dict[str, Any]:
        shown = {**item}
        if item.get("target_kind") == "path":
            shown["target"] = self.path(item["target"])
        elif "target" in item and self.view is not None:
            del shown["target"], shown["target_kind"]
        return shown

    def setup_item(self, item: dict[str, Any]) -> dict[str, Any]:
        """An item of the split. Servers, tools and skills carry the `key`
        their settings know them by; an item without one is a file, named by
        its path however that is written."""
        is_file = "key" not in item and "items" not in item
        shown = {**item, "name": self.path(item["name"]) if is_file else item["name"]}
        if "items" in item:
            shown.update(_listed([self.setup_item(one) for one in item["items"]]))
        return shown

    def path(self, path: str) -> str:
        rel = self._relative(path)
        if rel is None:
            return path if self.view is None or self.sight and self.sight.may_see(path) else HIDDEN_FILE
        if self.view is None:
            return rel or path
        return rel if rel and self.view.may(rel, "read") else HIDDEN_NOTE

    def _relative(self, path: str) -> str | None:
        """The vault path; "" for one in the vault that names no note in
        it, None outside it."""
        if "\x00" in path:
            return ""
        slashed = _unprefixed(path.replace("\\", "/"))
        if not _is_absolute(slashed):
            return access.normalise(slashed) or ""
        spellings = [slashed]
        if shellfiles.is_whole(slashed):
            spellings.append(Path(self.sight and self.sight.real(slashed) or sessions.followed(slashed)).as_posix())
        for spelling in spellings:
            parts = _parts(spelling)
            for root in self.roots:
                if [folded(part) for part in parts[: len(root)]] == root:
                    return access.normalise("/".join(parts[len(root):])) or ""
        return None


class _Asked(Sources):
    """The sources of a part that is kept over the builds of a document. It
    asks those of the latest build, and remembers what it asked."""

    def __init__(self) -> None:
        super().__init__()
        self._answers: dict[Hashable, tuple[Callable[[], object], object]] = {}
        self._failed = False
        self._latest = Sources()

    def holds(self, sources: Sources) -> bool:
        """Asks `sources` from now on, first of all what was asked before,
        so that it is named there too: whether every answer is the same."""
        vars(self).update(vars(sources))
        self._latest = sources
        return not self._failed and all(ask() == found for ask, found in self._answers.values())

    def value(self, name: Hashable, see: Callable[[], T]) -> T:
        found = super().value(name, see)
        self._answers[name] = functools.partial(super().value, name, see), found
        return found

    def stamp(self, path: Path) -> Stamp | None:
        found = super().stamp(path)
        self._answers["stamp", path] = functools.partial(super().stamp, path), found
        return found

    def part_failed(self, why: BaseException) -> None:
        self._failed = True
        self._latest.part_failed(why)


_DOTS = re.compile(r"[\\/]\.\.(?=[\\/])" if os.name == "nt" else r"/\.\.(?=/)")


class _Outside:
    """The files that a session read, which started in `cwd`, as `view` may
    know of them, and the folders of those outside the vault. All that is
    found out is `asked`, by folder as `FileSight` asks: a count is of
    thousands of files."""

    def __init__(self, vault: Path, view: AccountView | None, sight: FileSight, cwd: str, asked: _Asked) -> None:
        self.asked, self._view, self._sight, self._shown = asked, view, sight, Shown(vault, view, sight)
        self._told: dict[tuple[str, str], bool] = {}
        self.folder, self._way_to = functools.cache(self._folder), functools.cache(self._find_way_to)
        self.is_top = sight.is_top
        self.files = sessions.Files(vault, cwd, self._knows, self._way_of, self.is_top)

    def _folder(self, path: str) -> str | None:
        """The folder a file is named with, None for one the viewer may not
        know of and for a note of the vault that only a link or another
        spelling leads to."""
        return self._sight.folder(path) if self._may_be_told(path) else None

    def _may_be_told(self, path: str) -> bool:
        return self._shown._relative(path) is None and self._sight.may_see(path)

    def _knows(self, path: str, end: str, links: tuple[str, ...]) -> bool:
        """An account may know of a file when it may of where that really lies
        and of each link on the way, by where the link lies: whatever one of
        them would tell, its name among it, is hidden when that one is. A path
        without links is its own end. Outside the vault a path is judged as it
        is written too (`FileSight`), and one file answers for all that lie
        and really lie in the same two folders."""
        if self.files.in_vault(path) is None and self.files.in_vault(end) is None:
            lies = os.path.dirname(path), os.path.dirname(end)
            if lies not in self._told:
                self._told[lies] = self._may_be_told(path)
            if not self._told[lies]:
                return False
        return self._view is None or all(self._is_open(place, self._view) for place in (end, *links))

    def _is_open(self, place: str, view: AccountView) -> bool:
        rel = self.files.in_vault(place)
        return self._sight._is_open(os.path.dirname(place), view) if rel is None else view.may(rel, "read")

    def _way_of(self, path: str) -> sessions.Way:
        """`sessions.way_of`, without the links that lead to all an account
        has: they lie above it. To an account no way can be told that steps
        back from a folder which is gone: that can have been a link."""
        first, *parts = _DOTS.split(str(_pure(path)))
        if not os.path.isabs(first):
            return self._walked(path)
        end, links = self._followed(first)
        for part in parts:
            if self._view is not None and not self._sight._look(end)[0]:
                return sessions.Way("", ())
            end = os.path.dirname(end)
            if part:
                end, more = self._followed(os.path.join(end, part[1:]))
                links += more
        return sessions.Way(end, tuple(link for link in links if same_path_key(link) not in self._above) if links else ())

    def _followed(self, path: str) -> sessions.Way:
        folder, name = os.path.split(path)
        place, links = self._way_to(folder)
        end, here = self._sight.real(path) or self._walked(path).end, os.path.join(place, name)
        return sessions.Way(end, links if end == here else links + self._walked(here).links)

    def _find_way_to(self, folder: str) -> sessions.Way:
        """A folder's. Only for one with a link below all an account has are
        the links looked for."""
        place = os.path.dirname(self._sight.real(os.path.join(folder, "")) or "") or self._walked(folder).end
        is_plain = place == folder or any(place == os.path.join(self._sight._leads_to(root), *below)
                                          for root in self._roots if (below := _inside(folder, root)) is not None)
        return sessions.Way(place, () if is_plain or self._view is None else self._walked(folder).links)

    def _walked(self, path: str) -> sessions.Way:
        return self.asked.value(("way of", path), functools.partial(sessions.way_of, path))

    @functools.cached_property
    def _roots(self) -> tuple[str, ...]:
        """All an account has, but for the vault."""
        sight = self._sight
        projects = sight._readable(lambda: (sight.declared.manifest.current_host()[1] or {}).get("projects_root"), None)
        return (sight.config_dir, *sight.own.roots, *([str(Path(projects).expanduser())] if projects else []))

    @functools.cached_property
    def _above(self) -> frozenset[str]:
        # platform: macOS' own folder for temporary files is a link, and no one but the system makes links beside it.
        return frozenset(("/tmp", "/var", *(same_path_key(link) for root in self._roots for link in self._walked(root).links)))


def _unprefixed(path: str) -> str:
    # platform: Windows writes long and device paths `\\?\C:\…`; macOS reaches every folder through the firmlink `/System/Volumes/Data`, which `realpath` doesn't fold.
    for prefix in ("//?/", "//./"):
        if path.startswith(prefix):
            rest = path[len(prefix):]
            path = rest if re.match(r"[A-Za-z]:/", rest) else "/" + rest.lstrip("/")
    firmlink = "/System/Volumes/Data/"
    return path[len(firmlink) - 1:] if path.startswith(firmlink) else path


def _is_absolute(path: str) -> bool:
    return bool(re.match(r"[\\/]|[A-Za-z]:[\\/]", path))


def _parts(path: str) -> list[str]:
    """A path with `/` as its parts, `..` taken back."""
    return [part for part in posixpath.normpath(path).split("/") if part]


def _folded_parts(path: str) -> list[str]:
    return [folded(part) for part in _parts(Path(path).as_posix())]


def _merged(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`items` with those the viewer can't tell apart (the same name, kind
    and target once `Shown` dropped what it may not see) summed into one,
    largest first."""
    kept: dict[tuple[Any, ...], dict[str, Any]] = {}
    for item in items:
        key = (item["name"], item["kind"], item.get("target"))
        if key in kept:
            one = kept[key]
            kept[key] = {**one, "tokens": one["tokens"] + item["tokens"], "times": one.get("times", 1) + item.get("times", 1)}
        else:
            kept[key] = item
    return sorted(kept.values(), key=lambda item: -item["tokens"])


def _listed(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"items": items[:ITEMS_KEPT], "more": max(len(items) - ITEMS_KEPT, 0)}


GROUPS = ("conversation", "tools", "servers", "memory", "system")
"""The five groups of what fills a context (the plan's T3), in the bar's order."""
_PART_GROUPS = {"MCP tools": "servers", "Memory files": "memory", "Skills": "memory"}
_TALK_KINDS = ("prompt", "reply", "summary")


def fill_group(part: dict[str, Any]) -> str | None:
    """Which of `GROUPS` a part of a split is in; None for the free space
    and what the program keeps free. A setup row no table names is System."""
    if part["group"] in ("free", "reserved"):
        return None
    if part["group"] in ("conversation", "notes"):
        return "conversation" if part["group"] == "conversation" else "memory"
    return _PART_GROUPS.get(part["name"], "system")


_ITEM_GROUPS = {"note": "memory", "skill_text": "memory", "memory_text": "memory", "server_text": "servers",
                "setup_text": "system", **dict.fromkeys(_TALK_KINDS, "conversation")}


def item_group(item: dict[str, Any]) -> str:
    """Which of `GROUPS` an item of the conversation is in: what the program
    attaches again mid-thread is the group of the setup it repeats (T3)."""
    return _ITEM_GROUPS.get(item["kind"], "tools")


def groups(tokens: int, split: sessions.Split, items: list[dict[str, Any]]) -> dict[str, int]:
    """The five groups' tokens, adding up to `tokens` as 0.17's bar did: the
    setup's parts and the notes as the split gives them, while they fit,
    and the rest the conversation, shared between the groups as its `items`
    (`sessions.message_items`) are, all to Conversation without items."""
    sizes = dict.fromkeys(GROUPS, 0)
    left = tokens
    for kind in ("setup", "notes"):
        for part in split.parts:
            group = fill_group(part)
            if part["group"] == kind and group:
                size = min(part["tokens"], left)
                sizes[group] += size
                left -= size
    talk = [sum(item["tokens"] for item in items if item_group(item) == group) for group in GROUPS]
    shares = sessions._shares(left, talk) if sum(talk) else [left, *[0] * (len(GROUPS) - 1)]
    return {group: sizes[group] + share for group, share in zip(GROUPS, shares, strict=True)}


NEVER_COMPACTED_SUMMARY = 0.08
TURNS_FROM = 5
TURNS_OVER = 10
RIDGE_STEPS = 3


def frees_about(found: dict[str, int], left: int | None) -> dict[str, Any]:
    """What compacting would free (the plan's T6): Conversation and Tool
    results less what the last compaction left of the conversation (its
    summary, the messages it kept and the files it pointed back to), or
    `NEVER_COMPACTED_SUMMARY` of them for a thread that never compacted
    (`left` None). `left` 0 is a compaction whose size after wasn't
    recorded: what it frees isn't known, and `tokens` is None."""
    if left == 0:
        return {"tokens": None, "mark": "≈"}
    talk = found["conversation"] + found["tools"]
    kept = left if left is not None else round(talk * NEVER_COMPACTED_SUMMARY)
    return {"tokens": max(talk - kept, 0), "mark": "≈"}


def turns_left(record: sessions.Record, limit: int | None) -> dict[str, Any] | None:
    """About how many more answers fit before the thread compacts: the room
    left over the median growth of the last `TURNS_OVER` steps since the
    latest compaction; None before `TURNS_FROM` steps, without a limit, or
    when the steps didn't grow. A first step from nothing is the setup
    coming in, not a turn."""
    sizes = [record.step_start, *(step["tokens"] for step in record.steps)]
    growth = [after - before for before, after in itertools.pairwise(sizes)][1 if not record.step_start else 0:]
    if limit is None or len(record.steps) < TURNS_FROM:
        return None
    median = statistics.median(growth[-TURNS_OVER:])
    if median <= 0:
        return None
    return {"turns": int(max(limit - record.tokens, 0) // median), "mark": "≈"}


def _split_json(split: sessions.Split, shown: Shown) -> dict[str, Any]:
    """Each part and item with its `fill_group`, and a parent's tokens the
    sum of its children's: items the program lists past their part (a
    deferred server's whole schema) are sized as shares of it, and keep
    what was listed as `listed`."""
    def item(part: dict[str, Any], one: dict[str, Any]) -> dict[str, Any]:
        found = _grouped(shown.setup_item(one), fill_group(part))
        return _switchable(found) if part["name"] == "MCP tools" else found

    parts = [{**part, "fill_group": fill_group(part),
              **(_listed(_fitted([item(part, one) for one in part["items"]], part["tokens"])) if "items" in part else {})}
             for part in split.parts]
    return {**split.as_json(), "parts": parts}


def _grouped(item: dict[str, Any], group: str | None) -> dict[str, Any]:
    found = {**item, "fill_group": group}
    if "items" in item:
        found["items"] = [_grouped(one, group) for one in item["items"]]
    return found


def _fitted(items: list[dict[str, Any]], total: int) -> list[dict[str, Any]]:
    listed = [item["tokens"] for item in items]
    sizes = listed if sum(listed) in (0, total) else sessions._shares(total, listed)
    fitted = []
    for item, size in zip(items, sizes, strict=True):
        one = {**item, "tokens": size, **({"listed": item["tokens"]} if size != item["tokens"] else {})}
        if "items" in item:
            one["items"] = _fitted(item["items"], size)
        fitted.append(one)
    return fitted


def _switchable(server: dict[str, Any]) -> dict[str, Any]:
    """A server item, marked `switchable: False` when the settings can't
    turn it off alone."""
    if contextsettings.switchable_server(server.get("key", "")):
        return server
    return {**server, "switchable": False}


def _ridge(ridge: dict[str, Any], shown: Shown) -> dict[str, Any]:
    """A kept ridge with its steps named as the viewer may see them."""
    marks = [{**mark, "label": _label(mark["label"], shown)} if mark["kind"] == "step" else mark for mark in ridge["marks"]]
    return {**ridge, "marks": marks}


def _label(step: sessions.Step, shown: Shown) -> str:
    """A step named by its largest item, as the viewer may see it: a path
    by its file name, written with either separator."""
    if not step["items"]:
        return sessions.UNSEEN
    item = shown.item(max(step["items"], key=lambda item: item["tokens"]))
    if item.get("target_kind") == "path" and item["target"] != HIDDEN_NOTE:
        return re.split(r"[\\/]", item["target"].rstrip("\\/"))[-1] or str(item["target"] or item["name"])
    return str(item.get("target") or item["name"])


def _steps(steps: list[sessions.Step], shown: Shown) -> list[dict[str, Any]]:
    """At most `STEPS_KEPT` steps, the `LARGEST_STEPS` largest by growth
    among them, each with its `STEP_ITEMS` largest items."""
    largest = set(sorted(range(len(steps)), key=lambda i: -steps[i]["growth"])[:LARGEST_STEPS])
    chosen = sessions._thinned([(step["at"], i) for i, step in enumerate(steps)], largest)
    told = []
    for _, i in chosen:
        items = sorted(steps[i]["items"], key=lambda item: -item["tokens"])
        told.append({**steps[i], "items": [shown.item(item) for item in items[:STEP_ITEMS]],
                     "more": max(len(items) - STEP_ITEMS, 0)})
    return told


def _top(split: dict[str, Any] | None, messages: list[dict[str, Any]], notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The largest items over every group, a server's tools each on its
    own with the server as `parent`."""
    found = [{**item, "group": "Messages"} for item in messages] + [{**item, "group": "Vault notes"} for item in notes]
    for part in split["parts"] if split else []:
        for item in part.get("items", []):
            leaves = [{**leaf, "parent": item["name"]} for leaf in item["items"]] if "items" in item else [item]
            found += [{**leaf, "group": part["name"]} for leaf in leaves]
    return sorted(found, key=lambda item: -item["tokens"])[:TOP_ITEMS]


def project_of(config: EruditionConfig, cwd: str, view: AccountView | None, scan: Scan | None = None) -> lint.Note | None:
    """The note of the project a session in `cwd` works on: the one the
    repo's folder is mapped to, else the one whose `repo:` names it. None in
    the vault, outside the projects folder, and for a repo without one.
    `scan`: the vault's notes when the caller has them read."""
    declared = scan.setup.declared if scan else Vault.of(config)
    vault, manifest = config.vault_path, declared.manifest
    repo, _ = projectnote.repo_of(manifest, cwd)
    code = Path((manifest.current_host()[1] or {}).get("projects_root") or "").expanduser()
    if not repo or hook_account.inside(cwd, vault) or hook_account.inside(str(vault), code / repo):
        return None
    interface = declared.interface
    root = interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES
    names = view.projects(root) if view else [Path(rel).stem for rel in access._project_notes(vault, root, scan)]
    mapped = manifest.automation.project_for(repo)
    if scan is None:
        name = mapped if mapped in names else projectnote.project_by_repo(vault, view, root, names, repo)
        return projectnote.project_note(vault, view, root, name) if name else None
    named = (scan.derived_for(view) if view else scan.derived).once(
        ("named projects", root), None, lambda: {name: _project_note(scan, view, root, name) for name in names})
    if mapped in names:
        return named[mapped]
    return next((note for note in named.values() if note and _names_repo(note.frontmatter.get("repo"), repo)), None)


def _project_note(scan: Scan, view: AccountView | None, root: str, name: str) -> lint.Note | None:
    """`projectnote.project_note` in the notes the caller has read. Raises
    OSError for one that is there and can't be read, as that does."""
    base = root.strip("/")
    try:
        folders = access._folders_in(scan, Path(base))
    except OSError:
        folders = []
    for folder in (base, *(path.as_posix() for path in folders)):
        rel = f"{folder}/{name}/{name}.md"
        if (view is None or view.may(rel, "read")) and scan.has(rel):
            return scan.note(rel)
    return None


def _transcript_place(record: dict[str, Any], sources: Sources) -> str:
    """Where the transcript a thread's file names really lies."""
    named = record.get("transcript")
    return sources.place(Path(named)) if isinstance(named, str) else ""


def _names_repo(value: object, repo: str) -> bool:
    """Whether a note's `repo:` names the folder, as
    `projectnote.project_by_repo` reads it."""
    last = str(value).strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") if isinstance(value, str) else ""
    return bool(last) and last.casefold() == repo.casefold()


def _project_row(note: lint.Note | None, view: AccountView | None) -> dict[str, str] | None:
    """A thread row's project, read for the viewer again: `project_of`
    found it for that viewer, and this is the second look."""
    if note is None or (view is not None and not view.may(note.rel, "read")):
        return None
    return {"letter": Path(note.rel).stem[:1].upper(), "name": Path(note.rel).stem, "path": note.rel}


def _first_paragraph(note: lint.Note) -> str:
    """The first paragraph of the note's `## State`, or `## Status`."""
    lines = [note.lines[i].strip() for title in ("State", "Status") for i, _ in note.section(title)]
    found: list[str] = []
    for line in lines:
        if line and not line.startswith("#"):
            found.append(line)
        elif found:
            break
    return " ".join(found)


def _last_decision(note: lint.Note) -> str | None:
    lines = [note.lines[i] for i, _ in note.section("Decisions")]
    return next((line[2:].strip() for line in reversed(lines) if line.startswith(("- ", "* "))), None)




def valid_setting(name: str, value: object) -> bool:
    """Whether `value` may be kept as the setting `name` (see `SETTING_RULES`)."""
    if name == "open_in_threads":
        return isinstance(value, bool)
    if name == "theme":
        return isinstance(value, str) and 0 < len(value) <= 80 and value.isprintable()
    if name in _CHOICE_SETTINGS:
        return value in _CHOICE_SETTINGS[name]
    if name in _WHOLE_SETTINGS:
        low, high = _WHOLE_SETTINGS[name]
        return type(value) is int and low <= value <= high
    if name == "accent":
        return value == "" or themes.is_hex(value)
    return False


def settings(vault: Path, account: str) -> dict[str, Setting]:
    return _settings_in(dailynote.read_json(vault / dailynote.WORKDIR / SETTINGS), account)


def _settings_in(data: dict[str, Any], account: str) -> dict[str, Setting]:
    kept = data.get(account)
    kept = kept if isinstance(kept, dict) else {}
    return {name: kept[name] if name in kept and valid_setting(name, kept[name]) else default for name, default in DEFAULTS.items()}


def save_settings(vault: Path, account: str, changed: dict[str, Setting]) -> dict[str, Setting]:
    def change(data: dict[str, Any]) -> dict[str, Any]:
        opened = _open_groups(data, account)
        return {**data, account: {**_settings_in(data, account), **changed, **({OPEN_GROUPS: opened} if opened else {})}}

    return _settings_in(_change(vault, SETTINGS, change), account)


def open_groups(vault: Path, account: str) -> list[str]:
    """The ids of T3 Code's groups that the account left open on this machine,
    the one it opened last at the end."""
    return _open_groups(dailynote.read_json(vault / dailynote.WORKDIR / SETTINGS), account)


def _open_groups(data: dict[str, Any], account: str) -> list[str]:
    own = data.get(account)
    kept = own.get(OPEN_GROUPS) if isinstance(own, dict) else None
    return [id for id in kept if isinstance(id, str) and threadgroups.GROUP_ID.fullmatch(id)][-OPEN_GROUPS_KEPT:] if isinstance(kept, list) else []


def fold_group(vault: Path, account: str, group: str, is_open: bool) -> None:
    """Remember that the account opened or folded this group. Of more than
    `OPEN_GROUPS_KEPT` the one it opened first goes."""
    def change(data: dict[str, Any]) -> dict[str, Any]:
        own = data.get(account)
        others = [id for id in _open_groups(data, account) if id != group]
        return {**data, account: {**(own if isinstance(own, dict) else {}), OPEN_GROUPS: [*others, *([group] if is_open else [])][-OPEN_GROUPS_KEPT:]}}

    _change(vault, SETTINGS, change)


def count(vault: Path, account: str, what: str, today: dt.date) -> None:
    """One more `what` (of `COUNTED`) today, the account's own. Days over
    `KEEP_DAYS` go."""
    oldest = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()

    def change(data: dict[str, Any]) -> dict[str, Any]:
        days = {day: kept for day, kept in data.items() if day > oldest and isinstance(kept, dict)}
        own = days.get(today.isoformat(), {})
        return {**days, today.isoformat(): {**own, what: _number(own.get(what)) + 1}}

    _change(vault, _counts_file(account), change)


def counts(vault: Path, account: str, today: dt.date) -> dict[str, int]:
    """How often the account counted each in the last `COUNT_DAYS` days."""
    kept = dailynote.read_json(vault / dailynote.WORKDIR / _counts_file(account))
    days = [kept.get((today - dt.timedelta(days=back)).isoformat()) for back in range(COUNT_DAYS)]
    return {what: sum(_number(day.get(what)) for day in days if isinstance(day, dict)) for what in COUNTED}


def _counts_file(account: str) -> str:
    """The personal account's counts stay where they were before accounts
    had their own."""
    return COUNTS if account == access.PERSONAL else f"ui-counts-{account}.json"


def _number(value: object) -> int:
    return value if type(value) is int and value > 0 else 0


def _change(vault: Path, name: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """What the file holds from now on."""
    path = dailynote.ensure_workdir(vault / dailynote.WORKDIR) / name
    with logline.file_lock(path.with_suffix(".lock")):
        changed = change(dailynote.json_to_change(path))
        _write(vault, path, changed)
    return changed
