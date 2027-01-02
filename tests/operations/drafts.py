"""Drafts and the digest: how one is made, renewed, approved, edited and discarded, by whom and after what.

A digest asks a summariser, which costs money. Here that is a stand-in, which writes down each record that it is asked about."""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping

from moments import HANGS, Known, Operation, Stage, Step, World, command, environment, page, tool
from operations.worlds import AUTOMATION, DAILY_OF_SESSION, DRAFT, HIDDEN, SESSION, SESSION_ENDED, vault

VERDICTS = {"vault/.erudition/verdicts.jsonl": "a missing verdict is one of the numbers in `digest --stats`, and no note depends on it (v26, D24)"}
OS = {"win32": "win", "darwin": "mac"}.get(sys.platform, "linux")
DAILY = f"vault/{DAILY_OF_SESSION}"
OURS, THEIRS = "home/.claude/projects/garden", "home/.claude-work/.claude/projects/tundra"
"""Where the sessions of each account lie."""
FIRST, THEN, AT_LAST = "dig the bed", "and now the pond", "and the roses too"
"""What a session was asked for, and what it is asked for when it goes on."""
MORE_SESSIONS = {"22222222-2222-3333-4444-555555555555": "mend the fence", "33333333-2222-3333-4444-555555555555": "sweep the path"}

SUMMARISER = """\
import hashlib, json, sys
record = sys.stdin.read().partition("Session record:")[2]
with open({asked!r}, "a", encoding="utf-8") as asked:
    asked.write(hashlib.sha256(record.encode()).hexdigest() + "\\n")
prompts = [line[2:] for line in record.partition("User prompts:")[2].splitlines() if line.startswith("- ")]
print(json.dumps({{"what": "Did " + ", ".join(prompts), "outcome": "it is done"}}))
"""


def line_of(project: str, *prompts: str, account: str = "") -> str:
    """The draft that the digest makes of a session that was asked for these."""
    return f"- [[{project}]] Did {', '.join(prompts)} → it is done (auto:session@{OS}{', ' + account if account else ''}) ^{DRAFT}"


# --- sessions ---------------------------------------------------------------------------------------------------------------------


def session_of(stage: Stage, folder: str, session: str, *prompts: str) -> None:
    """A session in a repo below `code`, as Claude Code writes it: each prompt twenty minutes after the one before. Its file is as
    old as its last record."""
    repo = {OURS: "Garden", THEIRS: "Tundra"}[folder]
    ended = SESSION_ENDED + dt.timedelta(minutes=20 * (len(prompts) - 1))

    def at(moment: dt.datetime) -> str:
        return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    of_all = {"sessionId": session, "cwd": str(stage.code / repo)}
    records = [
        *({"type": "user", **of_all, "timestamp": at(ended - dt.timedelta(minutes=5)), "message": {"role": "user", "content": text}} for text in prompts),
        {"type": "assistant", **of_all, "timestamp": at(ended), "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
    ]
    path = stage.write(f"{folder}/{session}.jsonl", "".join(json.dumps(record) + "\n" for record in records))
    os.utime(path, (ended.timestamp(), ended.timestamp()))


def sessions_grow_older(stage: Stage) -> None:
    """A play makes each file older, and each moment in Erudition's own. What a transcript says of its time goes with its file, else
    every session would have gone on since its draft."""
    # platform: Python tries the folder for temp files once in a process, with a file that it names by chance.
    tempfile.gettempdir()
    for path in (*(stage.root / OURS).glob("*.jsonl"), *(stage.root / THEIRS).glob("*.jsonl")):
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        was = path.stat().st_mtime
        by = dt.timedelta(seconds=round(_moment(records[-1]).timestamp() - was))
        if by:
            for record in records:
                record["timestamp"] = (_moment(record) - by).strftime("%Y-%m-%dT%H:%M:%SZ")
            path.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8", newline="\n")
            os.utime(path, (was, was))


def _moment(record: dict[str, str]) -> dt.datetime:
    return dt.datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))


def paid_twice(stage: Stage) -> Iterable[str]:
    """One summary can be lost, between the summariser's answer and the disk."""
    asked = stage.root / "asked.log"
    counted = Counter(asked.read_text(encoding="utf-8").split() if asked.exists() else [])
    again = sum(counted.values()) - len(counted)
    if again > 1:
        yield "more than one summary was paid for twice"


# --- worlds -----------------------------------------------------------------------------------------------------------------------


def _new(stage: Stage) -> None:
    """A session of each account that ended and wasn't digested yet."""
    script = stage.write("summarise.py", SUMMARISER.format(asked=str(stage.root / "asked.log")))
    vault(stage, AUTOMATION.format(python=sys.executable, script=script) + 'Tundra = "Tundra"\n')
    for folder in (OURS, THEIRS):
        (stage.code / {OURS: "Garden", THEIRS: "Tundra"}[folder]).mkdir()
        session_of(stage, folder, SESSION, FIRST)


def _digested(digest: Step, folder: str, *more: str) -> Callable[[Stage], None]:
    """Its draft waits in yesterday's Daily; with `more` it went on since."""
    def built(stage: Stage) -> None:
        _new(stage)
        said = digest(stage)
        assert "1 pending" in said, said
        if more:
            session_of(stage, folder, SESSION, FIRST, *more)
    return built


def _several(stage: Stage) -> None:
    """Three sessions, and commits of two days, since the last digest."""
    _new(stage)
    for session, prompt in MORE_SESSIONS.items():
        session_of(stage, OURS, session, prompt)
    stage.git("init", "-q", at="code/Garden")
    _commit(stage, 0)


def _commit(stage: Stage, older_by: float) -> None:
    """The three commits, by one git."""
    stream = []
    for hours, subject in ((-24, "Seeds"), (0, "Bulbs"), (1, "Roses")):
        when = round(SESSION_ENDED.timestamp() + hours * 3600 - older_by)
        stream.append(f"commit refs/heads/main\ncommitter Ada <ada@example.com> {when} +0000\ndata {len(subject)}\n{subject}\nM 100644 inline {subject}\ndata 0\n\n")
    git = shutil.which("git")
    assert git, "git isn't installed"
    subprocess.run([git, "-C", str(stage.code / "Garden"), "fast-import", "--quiet", "--force"], input="".join(stream).encode(), env=environment(stage),
                   capture_output=True, timeout=HANGS, check=True)


def _commits_grow_older(stage: Stage) -> None:
    """Their times stand in what was counted too, which a play makes older."""
    sessions_grow_older(stage)
    if older_by := round(SESSION_ENDED.timestamp() - (stage.root / OURS / f"{next(iter(MORE_SESSIONS))}.jsonl").stat().st_mtime):
        _commit(stage, older_by)


DIGEST = command("digest", "--session", SESSION)
DIGEST_OF_TUNDRA = command("digest", "--session", SESSION, "--transcript", f"{{root}}/{THEIRS}/{SESSION}.jsonl", "--scope", "tundra")
"""As an account's hook starts it."""

NEW = World("a session without a draft", _new, hidden=HIDDEN)
WAITS = World("a draft in Garden", _digested(DIGEST, OURS), hidden=HIDDEN)
WENT_ON = World("a draft in Garden whose session went on", _digested(DIGEST, OURS, THEN), hidden=HIDDEN)
SEVERAL = World("three sessions and three commits", _several, hidden=HIDDEN)
NEW_IN_TUNDRA = World("a session of the second account without a draft", _new, account="tundra", hidden=HIDDEN)
WAITS_IN_TUNDRA = World("a draft in Tundra", _digested(DIGEST_OF_TUNDRA, THEIRS), account="tundra", hidden=HIDDEN)
WENT_ON_IN_TUNDRA = World("a draft in Tundra whose session went on", _digested(DIGEST_OF_TUNDRA, THEIRS, THEN), account="tundra", hidden=HIDDEN)


# --- what comes next --------------------------------------------------------------------------------------------------------------


def goes_on(digest: Step, folder: str, *each: tuple[str, ...]) -> Step:
    """The session goes on, once for each of `each`, and is digested every time."""
    def then(stage: Stage) -> str:
        said = []
        for more in each:
            session_of(stage, folder, SESSION, FIRST, *more)
            said.append(digest(stage))
        return "\n".join(said)
    return then


ONCE, TWICE = ((THEN,),), ((THEN, AT_LAST), (THEN, AT_LAST, "and water it all"))

# --- operations -------------------------------------------------------------------------------------------------------------------

EDIT = "Dug the bed by hand → no root is left"
ISNT_THERE = r"No pending line|⚠️ Not found: |^Refused: id \S+ not found"
IS_GONE = r'"gone": \["'


def _decision(name: str, world: World, run: Step, done: str, unsure: str = ISNT_THERE) -> Operation:
    """What follows an interrupted one is the next digest of a session that went on: nobody decides again about a draft that is gone."""
    then = goes_on(DIGEST_OF_TUNDRA, THEIRS, *ONCE) if world is WAITS_IN_TUNDRA else goes_on(DIGEST, OURS, *ONCE)
    return Operation(name, world, run, done=(done,), unsure=(unsure,), touches=(DAILY,), then=then, ready=sessions_grow_older, apart=VERDICTS, asks=paid_twice)


def _decisions(world: World, project: str, account: str, by: str) -> Iterator[Operation]:
    """By the tool and by the page."""
    seen, who = {"expected": {DRAFT: line_of(project, FIRST, account=account)}}, account or "personal"
    approved, discarded = (rf'^200.*"{what}": \["{DRAFT}"' for what in ("approved", "discarded"))
    yield _decision(f"approve a draft{by}", world, tool("resolve_pending", approve=[DRAFT]), r"^Approved 1")
    yield _decision(f"edit a draft{by}", world, tool("resolve_pending", edits={DRAFT: EDIT}), r"^Approved 1")
    yield _decision(f"discard a draft{by}", world, tool("resolve_pending", discard=[DRAFT]), r"^Discarded 1")
    yield _decision(f"approve a draft on the page{by}", world, page("/api/drafts", {"approve": [DRAFT], **seen}, who), approved, IS_GONE)
    yield _decision(f"edit a draft on the page{by}", world, page("/api/drafts", {"edits": {DRAFT: EDIT}, **seen}, who), approved, IS_GONE)
    yield _decision(f"discard a draft on the page{by}", world, page("/api/drafts", {"discard": [DRAFT], **seen}, who), discarded, IS_GONE)


LINE_BY_LINE = {
    r"\A---\ntype: daily\n---\n\n## Goals\n-\n\n## Log\n(?:-|- \[\[Garden\]\] \d commits? [^\n]+ \^git-[\w-]+)\n\n(?:## Log \(pending\)\n(?:- \[\[Garden\]\] Did [^\n]+ \^[1-3]{12}\n)+\n)?## Notes\n\Z":
        "each draft and each day's commits are written by themselves, and the note is whole after each",
}


def _digest(name: str, world: World, run: Step, done: str, then: Step, ready: Callable[[Stage], None] = sessions_grow_older,
            between: Mapping[str, str] | None = None) -> Operation:
    """A run that did a part of it, as the one after an interrupted one, says neither that it is done nor that it isn't."""
    return Operation(name, world, run, done=(done,), unsure=("⚠️", rf"^\[[^\]]+\](?! sessions: .*{done})"), touches=("vault/Daily/*",), then=then, ready=ready,
                     asks=paid_twice, between=between or {})


OPERATIONS = [
    *_decisions(WAITS, "Garden", "", ""),
    _decision("approve a draft by the command", WAITS, command("pending", "approve", DRAFT), r"^Approved 1"),
    _decision("discard a draft by the command", WAITS, command("pending", "discard", DRAFT), r"^Discarded 1"),
    *_decisions(WAITS_IN_TUNDRA, "Tundra", "tundra", " by the second account"),
    _digest("digest a session", NEW, DIGEST, "1 pending", goes_on(DIGEST, OURS, *TWICE)),
    _digest("digest a session that went on", WENT_ON, DIGEST, "1 updated", goes_on(DIGEST, OURS, *TWICE)),
    _digest("digest several sessions and commits", SEVERAL, command("digest", "--backfill"), "3 pending",
            goes_on(command("digest", "--session", SESSION, "--then-backfill"), OURS, *ONCE), _commits_grow_older, LINE_BY_LINE),
    _digest("digest a session by the second account", NEW_IN_TUNDRA, DIGEST_OF_TUNDRA, "1 pending", goes_on(DIGEST_OF_TUNDRA, THEIRS, *TWICE)),
    _digest("digest a session that went on by the second account", WENT_ON_IN_TUNDRA, DIGEST_OF_TUNDRA, "1 updated", goes_on(DIGEST_OF_TUNDRA, THEIRS, *TWICE)),
]
KNOWN: list[Known] = []
NOT_PLAYED: dict[str, str] = {
    "digest.py _is_made_in_two_steps": "for a disk of another system, as exFAT, that has no links: `test_one_of_many_runs_gets_the_lock` takes it there",
}
