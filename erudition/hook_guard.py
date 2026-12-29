"""`git-guard`: the destructive-command check for every session, then what an
account may commit to and which repos need a reviewer.

The destructive-command check fails open. The other two refuse a non-personal
account's command when they can't judge it, and allow the personal account's;
when nothing says which account it is, they refuse every command.

All three judge the raw text first, as 0.20.0 did, and then the commands a
shell would find in it. One limit of about a second holds for a non-personal
account's judgement, and for the second reading of the personal account's.
Only a question without an answer ends the personal account's first."""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextvars import copy_context
from functools import partial
from itertools import chain
from pathlib import Path, PureWindowsPath
from stat import S_ISREG
from types import ModuleType

from erudition import access, guard, hook_account, review
from erudition.hook_account import err, is_unloaded, scoped_error
from erudition.manifest import host_key
from erudition.shellread import lazily

TYPE_CHECKING = False
if TYPE_CHECKING:
    import subprocess

    from erudition.guard import Answers, Commit, Taken

SECONDS = 0.6
"""Of processor time and of waiting for answers, so a busy machine refuses nothing."""
LONGEST = 3.0
"""By the clock, for a question that never ends."""
WAITS = 3.0
"""For one question of the personal account's first reading, which may reckon as long as it did in 0.20.0."""
HELD = 1.0
"""For a file that another program holds, so that both the manifest and the note interface leave time to judge."""
ANSWERS = 2.0
"""For the machine that a network share is on to say anything, which Windows may wait a minute for."""
SEARCH = 1.0
"""By the clock, for the search of a commit for tokens. The commit goes ahead after it."""
TURN = 0.00001
"""Seconds after which a thread asks the one at work for its turn. Python's own 5 ms begin again each time that one lets go
of the interpreter, as it does for a moment at every look at the disk: too short for another to have its turn, and often
enough to keep it from asking. So the clock stood still for seconds. Windows, which never showed that, takes it for no wait
at all: there a thread asks at once."""
MOST_READ = 2_000_000
"""Letters of what a commit would add."""
NOT_A_SECRET = "erudition: not a secret"
"""Ends a line that holds what looks like a token and is none."""
EMPTY_TREES = ("4b825dc642cb6eb9a060e54bf8d69288fbee4904", "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321")
"""Every repo of git knows its own: of SHA-1, and of SHA-256."""
_HUNK = lazily(r"@@ -\S+ \+(\d+)")
_QUIET = ("-c", "core.fsmonitor=", "-c", "core.quotePath=false")
TOO_MUCH = "this command is too much to judge at once: split it into separate commands"
TOO_SLOW = "this command isn't judged, as git or the disk took too long to answer: run it again"

ANY_FAILURE = (Exception, SystemExit)
"""How a rule may fail: one that ends the program has judged nothing either."""

Verdict = tuple[int, str]


class TooMuchError(Exception):
    """A command that takes longer to judge than a judgement may."""


def _in_time(judge: Callable[[], Verdict], answers: Answers, waits_only: bool = False, seconds: float | None = None,
             longest: float | None = None) -> Verdict:
    """What `judge` answers, or TooMuchError when its time is over (SECONDS and
    LONGEST, where it isn't given another), which with `waits_only` is the time
    that one question may wait. It works
    in a thread of its own, which is left behind then and ends with the
    process: no rule has to look at the time, whatever it is doing. A git that
    it waits for would outlive the process, so that is ended. TURN holds for
    the rest of the process: the refusal is written beside the thread that was
    left behind."""
    said: queue.SimpleQueue[Verdict | BaseException] = queue.SimpleQueue()

    def work() -> None:
        try:
            said.put(judge())
        except BaseException as exc:  # noqa: BLE001
            said.put(exc)

    def spent() -> float:
        return time.process_time() + answers.waited

    def over() -> str | None:
        if waits_only:
            return TOO_SLOW if time.monotonic() - answers.since > WAITS else None
        return TOO_MUCH if spent() >= ends else TOO_SLOW if time.monotonic() >= latest else None

    ends = spent() + (SECONDS if seconds is None else seconds)
    latest = time.monotonic() + (LONGEST if longest is None else longest)
    working = threading.Thread(target=copy_context().run, args=(work,), name="git-guard", daemon=True)
    sys.setswitchinterval(TURN)
    working.start()
    while (why := over()) is None:
        try:
            verdict = said.get(timeout=0.02)
        except queue.Empty:
            continue
        if isinstance(verdict, BaseException):
            raise verdict
        return verdict
    answers.over = True
    _end_what_it_waits_for(working)
    raise TooMuchError(why)


def _end_what_it_waits_for(working: threading.Thread) -> None:
    """Ends the program that a thread runs with `subprocess.run`, whichever module called it, and each that comes after
    it. Two seconds for each, as a busy machine may take one to start it, are enough for all but a program the system
    itself can't end."""
    if (run := getattr(sys.modules.get("subprocess"), "run", None)) is None:
        return
    latest, ended = time.monotonic() + 2, None
    while working.is_alive() and time.monotonic() < latest:
        frame = sys._current_frames().get(working.ident or 0)
        while frame and frame.f_code is not run.__code__:
            frame = frame.f_back
        if frame is None and ended is None:
            return
        if process := frame and frame.f_locals.get("process"):
            from erudition import summarise

            summarise._kill_tree(process)
            if process is not ended:
                latest, ended = time.monotonic() + 2, process
        working.join(0.02)


def wait_for_its_share(folder: Path) -> None:
    """Returns once the network share that `folder` is on has answered, if it is on one, and raises when it doesn't in
    time."""
    if not its_share_answers(folder):
        raise TooMuchError(TOO_SLOW)


def its_share_answers(folder: Path | str) -> bool:
    """False when `folder` is on a network share that says nothing in time. A judgement asks each share once."""
    return not guard._elsewhere(f"{folder}") or guard.asked(_answers, PureWindowsPath(f"{folder}").drive)


def _answers(share: str) -> bool:
    asking = threading.Thread(target=lambda: os.path.lexists(share), daemon=True)
    asking.start()
    asking.join(ANSWERS)
    return not asking.is_alive()


def git_guard(hook_input: dict) -> Verdict:
    """The destructive-command check (fails open), then, for a non-personal
    account, the repo and access checks (fail closed). A call with no
    readable command says so, and is blocked for a non-personal account, and
    so is one that takes too long to judge. Last, for every account, what a
    commit would add. What goes ahead with a message says it on stderr and in
    `systemMessage`: Claude Code shows the person only that one."""
    tool = hook_input.get("tool_name")
    if isinstance(tool, str) and review.is_merge_tool(tool):
        return _merge_tool_guard(hook_input, tool)
    check: Callable[[], Verdict] | None = partial(guard.check, hook_input, composed=True)
    try:
        code, message = guard.check(hook_input)
    except ANY_FAILURE as exc:  # noqa: BLE001
        if is_unloaded(exc):
            raise
        err(f"erudition hook git-guard failed (allowing): {exc}")
        code, message, check = guard.ALLOW, "", None
    if code != guard.ALLOW:
        return code, message
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if command == "":
        return guard.ALLOW, ""
    if not isinstance(command, str):
        err("erudition hook git-guard: no readable command in the hook input")
        command = None
    begun = time.process_time()
    try:
        with guard.judging() as answers:
            code, message = _account_guard(hook_input, command, check, answers)
            if code == guard.ALLOW and "commit" in (command or ""):
                left = SECONDS - answers.waited - (time.process_time() - begun)
                code, unsearched = _token_guard(hook_input, command or "", answers, left)
                message = unsearched if code != guard.ALLOW else "\n".join(filter(None, (message, unsearched)))
            if code == guard.ALLOW and message:
                print(json.dumps({"systemMessage": message}))
            return code, message
    except TooMuchError as exc:
        return guard.BLOCK, f"BLOCKED: {exc}."
    except ANY_FAILURE as exc:  # noqa: BLE001
        if is_unloaded(exc):
            raise
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this command ({scoped_error(exc, None, 'git-guard')})."


def _account_guard(hook_input: dict, command: str | None, check: Callable[[], Verdict] | None,
                   answers: Answers) -> Verdict:
    """The review policy for every account; before it, for a non-personal
    account, `guard.account_block`. Both again on the composed commands when
    the raw text shows nothing, after `check`. A failure blocks a
    non-personal account (it raises to `git_guard`) and allows the personal
    account with one line, which `git_guard` tells."""
    from erudition import shellread

    vault, lock, account = hook_account.account_of(hook_input, quiet=True)
    table = lock if isinstance(lock, access.AccessTable) else None
    cwd = hook_input.get("cwd")
    cwd = cwd if isinstance(cwd, str) else None
    strict = account.kind != "personal"
    if command is None:
        return (guard.BLOCK, "BLOCKED: git-guard couldn't read this command.") if strict else (guard.ALLOW, "")
    def can_write(repo: Path) -> str | None:
        from erudition import denyrules, git_utils

        wait_for_its_share(repo)
        root = _projects_root(vault, table, host := host_key())
        if root is None:
            return (
                f"{account.id} can't commit or push on {host}: the approved access has no projects_root for "
                f"{host}, so no repo can be judged (ask the user to add [hosts.{host}] and approve)"
            )
        repo = git_utils.in_projects_root(repo, root)[0]
        top = access._top_folder(repo, root)
        if top is None:
            return None
        if table is None:
            return f"{access.NOT_APPROVED} ({account.id}: access.lock {lock.kind}); no commit or push under {root}"
        with denyrules.waiting_at_most(HELD):
            zone = denyrules.folder_zone(table, root / top, root, vault)
        spec = table.accounts.get(account.id)
        if zone is None or (zone != access.PERSONAL and spec is not None and spec.allows(zone, "write")):
            return None
        return f"{account.id} can't commit to {top}: it is not in a zone {account.id} can write"

    policy_of, reader = _policy_of(vault, table, strict), guard.reader_of(hook_input)

    def judged(composed: bool) -> Verdict:
        if composed and check and (verdict := check())[0] != guard.ALLOW:
            return verdict
        for text, as_read in guard.to_judge(command, composed, reader):
            reason = guard.account_block(text, cwd, account.id, can_write, vault, as_read, reader) if strict else None
            if reason := reason or review.command_block(text, cwd, vault, policy_of, strict, as_read, reader):
                return guard.BLOCK, f"BLOCKED: {reason}."
        named = next(filter(None, map(guard.unread, reader.scripts(command))), None) if composed and reader is not shellread and not strict else None
        return guard.ALLOW, f"the command runs, though code in it can't be read, which names {named}" if named else ""

    def both() -> Verdict:
        return verdict if (verdict := judged(False))[0] != guard.ALLOW else judged(True)

    if strict:
        return _in_time(both, answers)
    failed: list[str] = []
    for composed, what in ((False, "the review policy check failed"), (True, "the command as a shell reads it isn't judged")):
        try:
            if (verdict := _in_time(partial(judged, composed), answers, waits_only=not composed))[0] != guard.ALLOW:
                return verdict
            failed += filter(None, verdict[1:])
        except ANY_FAILURE as exc:  # noqa: BLE001
            if is_unloaded(exc):
                raise
            failed.append(f"{what} (allowing): {type(exc).__name__}: {exc}")
    return guard.ALLOW, f"erudition hook git-guard: {failed[0]}" if failed else ""


def _token_guard(hook_input: dict, command: str, answers: Answers, seconds: float) -> Verdict:
    """Refuses a commit that would add a token, for every account. One that can't be searched goes ahead with a line that
    says why in words of its own: those of an error may hold what stands in the commit."""
    cwd = hook_input.get("cwd")
    search = partial(_searched, command, cwd if isinstance(cwd, str) else None, guard.reader_of(hook_input))
    try:
        return _in_time(search, answers, seconds=seconds, longest=SEARCH)
    except ANY_FAILURE as exc:  # noqa: BLE001
        why = "it took too long" if isinstance(exc, TooMuchError) else type(exc).__name__
        return guard.ALLOW, f"erudition hook git-guard: the commit isn't searched for tokens ({why})"


def _searched(command: str, cwd: str | None, reader: ModuleType) -> Verdict:
    from erudition import redact

    found = list[str]()
    read, commits = 0, list(guard.commits(command, cwd, reader))
    own = (("the command itself", number, line) for number, line in enumerate(command.split("\n") if commits else (), 1))
    for name, number, line in chain(own, *map(_adds, filter(None, commits))):
        form = redact.token_in(line := line[: MOST_READ - read])
        if form and not line.rstrip().endswith(NOT_A_SECRET):
            found.append(f"{redact.redact(name).text}:{number} ({form})")
        if (read := read + len(line) + 1) >= MOST_READ:
            break
    more = "only the first 2 MB of the commit were searched for tokens" if read >= MOST_READ else (
        f"{'the' if len(commits) == 1 else 'one'} commit isn't searched for tokens (can't tell what goes into it)" if None in commits else "")
    if not found:
        return guard.ALLOW, more and f"erudition hook git-guard: {more}"
    return guard.BLOCK, (f"BLOCKED: the commit would add what looks like a token: {', '.join(dict.fromkeys(found[:5]))}"
                         f"{f' and {len(found) - 5} more' if found[5:] else ''}. Take it out in a command of its own before the commit, or end the line with "
                         f"`{NOT_A_SECRET}` when it is none{more and f' ({more})'}.")


def _adds(commit: Commit) -> Iterator[tuple[str, int, str]]:
    """Each line that a commit would add, with its file and its number there; of a merge, those that neither side has."""
    if not os.path.lexists(commit.top / ".git"):
        yield from _lines_of(commit.top, (guard.asked(_listed_without_a_repo, commit.top, taken) for taken in dict.fromkeys(commit.taken)))
        return
    is_all = any(not taken.paths for taken in commit.taken)
    paths = () if is_all else tuple(path for taken in commit.taken for path in taken.paths)
    parts: list[tuple[str, ...]] = [("--", *paths)] if commit.taken else []
    if commit.staged and not is_all:
        overwritten = () if any(path.startswith(guard._NOT) for path in paths) else tuple(guard._NOT + path for path in paths)
        parts.append(("--cached", "--", *overwritten))
    for part in parts:
        said = _diff(commit.top, "HEAD", *part)
        if said is None and paths:
            yield from _adds(guard.Commit(commit.top, (guard.Taken(),), commit.staged))
            return
        ours = _added_lines(_told(said))
        if _is_a_merge(commit.top):
            new_to_both = {line[:2] for line in _added_lines(_told(_diff(commit.top, "MERGE_HEAD", *part)))}
            ours = (line for line in ours if line[:2] in new_to_both)
        yield from ours
    yield from _lines_of(commit.top, (guard.asked(_git, commit.top, "ls-files", "-z", "--others", *taken.new, "--", *taken.paths)
                                      for taken in dict.fromkeys(commit.taken) if taken.new is not None))


def _lines_of(top: Path, lists: Iterable[str]) -> Iterator[tuple[str, int, str]]:
    """Each line of the files that these lists of git's name."""
    for name in (name for listed in lists for name in listed.split("\0") if name):
        yield from ((name, number, line) for number, line in enumerate(_text_of(top / name).split("\n"), 1))


def _listed_without_a_repo(top: Path, taken: Taken) -> str:
    """The files that `git add` takes in a folder which the command makes a repo before it, as `ls-files` lists them."""
    from erudition import git_utils

    if taken.new is None:
        return ""
    ways = [(guard._NOT if path.startswith(guard._NOT) else "", path.removeprefix(guard._NOT)) for path in taken.paths]
    done = git_utils.run_git(top, *_QUIET, "grep", "--no-index", "--files-with-matches", "-z", *(taken.new or ("--no-exclude-standard",)), "-e", "",
                             "--", *(mark + os.path.relpath(path, top) for mark, path in ways))
    # platform: `git grep` ends with 1 when it finds nothing
    return "" if done.returncode == 1 else _said(done)


def _told(answer: str | None) -> str:
    if answer is None:
        raise OSError("git doesn't say what is new")
    return answer


def _text_of(file: Path) -> str:
    """As much of a file as is searched, nothing of one that git doesn't take for text."""
    if not S_ISREG(os.lstat(file).st_mode):
        return ""
    with open(file, "rb") as opened:
        read = opened.read(MOST_READ)
    return "" if b"\0" in read[:8000] else read.decode("utf-8", "replace")


def _diff(top: Path, tree: str, *what: str) -> str | None:
    """What git says is new against `tree`, or against nothing in a repo without a commit; None when it can't."""
    how = ("--patch", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all", "--find-renames=100%",
           "--src-prefix=", "--dst-prefix=")
    before = [arg for arg in what if arg == "--cached"]
    for against in (tree, *(EMPTY_TREES if tree == "HEAD" else ())):
        try:
            return guard.asked(_git, top, "diff-index", *how, *before, against, *what[len(before) :])
        except OSError:
            continue
    return None


def _added_lines(diff: str) -> Iterator[tuple[str, int, str]]:
    name, number, in_file, is_added = "", 0, False, False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_file = False
        elif hunk := _HUNK.match(line):
            number, in_file, is_added = int(hunk[1]) - 1, True, False
        elif not in_file:
            name = line[4:].rstrip("\t") if line.startswith("+++ ") else name
        elif line[:1] in ("+", "-", "\\"):
            is_added = line[:1] == "+"
            number += is_added
            if is_added:
                yield name, number, line[1:]
        elif is_added:
            yield name, number, line


def _is_a_merge(top: Path) -> bool:
    git = top / ".git"
    folder = git if git.is_dir() else top / git.read_text(encoding="utf-8").removeprefix("gitdir:").strip()
    return (folder / "MERGE_HEAD").exists()


def _git(top: Path, *args: str) -> str:
    """What git says of a repo that nobody trusts: it starts no program that the repo names (a filter, a file monitor, a
    transport for what a partial clone left out) and writes nothing."""
    from erudition import git_utils

    settings = () if "--cached" in args or args[0] == "ls-files" else guard.asked(_filters, top)
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none", "GIT_OPTIONAL_LOCKS": "0"}
    at = int(env.get("GIT_CONFIG_COUNT") or 0)
    for n, name in enumerate(settings, at):
        env |= {f"GIT_CONFIG_KEY_{n}": name, f"GIT_CONFIG_VALUE_{n}": "false" if name.endswith(".required") else ""}
    env["GIT_CONFIG_COUNT"] = str(at + len(settings))
    return _said(git_utils.run_git(top, *_QUIET, *args, env=env))


def _filters(top: Path) -> tuple[str, ...]:
    """The settings that name the programs git gives a file to before it compares it."""
    from erudition import git_utils

    found = git_utils.run_git(top, "config", "-z", "--name-only", "--get-regexp", r"^filter\.")
    # platform: `git config` ends with 1 when no setting has such a name
    return tuple(filter(None, _said(found).split("\0"))) if found.returncode != 1 else ()


def _said(done: subprocess.CompletedProcess) -> str:
    if done.returncode != 0:
        raise OSError(f"git ended with {done.returncode}")
    return done.stdout


def _projects_root(vault: Path | None, table: access.AccessTable | None, host: str) -> Path | None:
    """This host's projects_root: the approved table's, else the live
    manifest's when there is no approved table."""
    if table is not None:
        return table.projects_root(host)
    if vault is None:
        raise RuntimeError("no vault, so no projects_root to judge the repo against")
    from erudition.vault import Vault

    raw = (Vault(vault).manifest.host(host) or {}).get("projects_root")
    return Path(raw).expanduser() if raw else None


def _policy_of(vault: Path | None, table: access.AccessTable | None, strict: bool):
    def policy_of(target: review.Target) -> str:
        from erudition import denyrules

        root = _projects_root(vault, table, host_key()) if vault is not None else None
        with denyrules.waiting_at_most(HELD):
            return review.policy(vault, table, root, target, strict)

    return policy_of


def _merge_tool_guard(hook_input: dict, tool: str) -> tuple[int, str]:
    """git-guard on an MCP merge tool: blocked in a repo that needs a
    reviewer. One it can't place, or a failure, blocks a non-personal
    account and allows the personal account."""
    try:
        vault, lock, account = hook_account.account_of(hook_input, quiet=True)
    except ANY_FAILURE as exc:  # noqa: BLE001
        if is_unloaded(exc):
            raise
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({scoped_error(exc, None, 'git-guard')})."
    table = lock if isinstance(lock, access.AccessTable) else None
    strict = account.kind != "personal"
    cwd = hook_input.get("cwd")
    try:
        targets = review.tool_target(tool, hook_input.get("tool_input"), cwd if isinstance(cwd, str) else None)
        reason = review.judged(targets, _policy_of(vault, table, strict), strict)
        return (guard.ALLOW, "") if reason is None else (guard.BLOCK, f"BLOCKED: {reason}.")
    except ANY_FAILURE as exc:  # noqa: BLE001
        if is_unloaded(exc):
            raise
        if strict:
            return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({scoped_error(exc, None, 'git-guard')})."
        err(f"erudition hook git-guard: the review policy check failed (allowing): {type(exc).__name__}: {exc}")
        return guard.ALLOW, ""
