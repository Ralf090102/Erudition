"""What happens beside the page: other programs that write, a session that goes
on, T3 Code that is slow or gone, access that is taken away.

Each is a function of the stage and of a number, which makes its words its
own, and is named as in `maps/around.json`. It returns what it wrote, so that
the oracle can hold the page to leaving that alone, or None when there was
nothing to do.

Some can be aimed: `stage.about` names the draft, note, objective, memory or
thread that a person has in hand, and the change is made to exactly that. The
number chooses where nothing is named."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from walks import holds, ledger, world

if TYPE_CHECKING:
    from walks.stage import Stage
    from walks.there import There

Did = tuple[str, ...]
"""The words that another program wrote and that nobody took out since."""


def now(stage: Stage) -> dt.datetime:
    return world.ui_world.NOW + dt.timedelta(seconds=stage.elapsed + stage.jumped)


def today(stage: Stage) -> str:
    return now(stage).astimezone().date().isoformat()


def since_midnight(stage: Stage) -> float:
    return 24 * 3600 - to_midnight(stage)


def to_midnight(stage: Stage) -> float:
    """How many seconds are left of the day."""
    here = now(stage).astimezone()
    return ((here + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) - here).total_seconds()


def word(n: int, what: str = "news") -> str:
    """A word that stands nowhere else. It holds the step's number."""
    return f"{what}x{n}x"


def hides(about: str, what: str) -> str:
    """The mark for a text that stands in this note, or in a line of the Log on
    this project; nothing for the work account's own project."""
    match about.removeprefix("01-Projects/").partition("/")[0]:
        case "Bakery":
            return ""
        case "Menu":
            return f" {world.LENT}{what}" if "/" in about else f" {world.LENT_LINE}"
    return f" {world.HIDDEN}{what}"


def note(stage: Stage, rel: str) -> str | None:
    path = stage.vault / rel
    try:
        return path.read_text(encoding="utf-8")
    except (FileNotFoundError, PermissionError):
        return None


def write(stage: Stage, rel: str, text: str) -> None:
    path = stage.vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def change(stage: Stage, rel: str, old: str | re.Pattern[str], new: str) -> bool:
    text = note(stage, rel)
    if text is None:
        return False
    after = old.sub(new, text, count=1) if isinstance(old, re.Pattern) else text.replace(old, new, 1)
    if after == text:
        return False
    write(stage, rel, after)
    return True


def date(stage: Stage, since: float) -> None:
    """What was written since then is from now, as the walk's clock says it."""
    here = stage.vault.parent
    for place in ("my-vault/**/*.md", "my-vault/.erudition/**/*.json", "home/**/*.md", "home/**/*.json*", "my-vault/System/**/*"):
        for path in here.glob(place):
            if ".git" not in path.parts and path.stat().st_mtime > since and path.is_file():
                stage.wrote += 1
                at = now(stage).timestamp() + stage.wrote / 10**6
                os.utime(path, (at, at))


ABOUT = {
    "objective": re.compile(r"(?P<note>[\w/-]+\.md) (?P<line>- \[ \] .+)$"),
    "memory": re.compile(r"(?:home/\S+|my-vault/Memory)/[^/]+\.md$"),
    "note": re.compile(r"(?P<note>(?:01-Projects|Daily)/[\w/-]+\.md)(?: - \[ \] .+)?$"),
    "draft": re.compile(r"\b[de]\d+$"),
    "thread": re.compile(r"\bthread-\w+\b"),
    "setting": re.compile(r"(?:switch|setting|back on) (?P<kind>server|skill) (?P<item>\S+)(?: (?!of )[\w-]+)?(?: of (?P<account>\w+))?"),
    "access": re.compile(r"access (?:look|apply)$"),
    "machines": re.compile(r"(?:machine pages(?: again)?|code show|remove yes .+|(?P<visits>(?:typed|pair) code .+|rail machine .+)|look for pages)$"),
}
"""What a change can be aimed at, and how `about` names it."""


def subject(said: str, memories: dict[str, str]) -> str:
    """What a control or an address is about, "" when it names nothing.
    `memories` holds the file of each memory by the id that the page uses."""
    if (id := re.search(r"\b[0-9a-f]{32}\b", said)) and id[0] in memories:
        return memories[id[0]]
    return next((found[0] for kind in ("objective", "note", "draft", "thread", "setting", "access", "machines") if (found := ABOUT[kind].search(said))), "")


def kinds(about: str) -> list[str]:
    return [kind for kind, form in ABOUT.items() if form.match(about)]


def _note(stage: Stage, n: int, among: tuple[str, ...]) -> str:
    """The note in hand, or the one that the number chooses."""
    aimed = ABOUT["note"].match(stage.about)
    return aimed["note"] if aimed else among[n % len(among)]


def _file(stage: Stage) -> Path | None:
    """The file that holds what is in hand."""
    match kinds(stage.about):
        case ["memory"]:
            return stage.vault.parent / stage.about
        case ["draft"]:
            days = sorted((stage.vault / "Daily").glob("*.md"))
            return next((path for path in days if any(line.endswith(f" ^{stage.about}") for line in path.read_text(encoding="utf-8").split("\n"))), None)
        case ["setting"]:
            return _settings(stage)[stage.about.endswith(f" of {world.ACCOUNT}")]
        case ["machines"]:
            return stage.vault / (world.PAIRED if ABOUT["machines"].match(stage.about)["visits"] else world.SWITCH)  # type: ignore[index]
        case ["thread"] | ["access"] | []:
            return None
    return stage.vault / _note(stage, 0, PROJECTS)


def _settings(stage: Stage) -> list[Path]:
    """Claude Code's settings of the person and of the account."""
    return [stage.vault.parent / "home" / config / "settings.json" for config in (".claude", ".claude-acme")]


PROJECTS = (world.BAKERY, world.GARDEN, world.MENU)
OPEN = re.compile(r"(?m)^- \[ \] (?!.*\bx\d+x)(.+)$")


def _open(stage: Stage) -> re.Pattern[str]:
    """The line of the objective in hand, or any that is open."""
    aimed = ABOUT["objective"].match(stage.about)
    return re.compile(rf"(?m)^- \[ \] ({re.escape(aimed['line'].removeprefix('- [ ] '))})$") if aimed else OPEN


def objective_added(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS)
    said = f"Buy {word(n, 'flour')}{hides(rel, 'flour')}"
    done = change(stage, rel, re.compile(r"(?m)^## Objectives\n(### Now\n)?"), rf"\g<0>- [ ] {said}\n")
    return (word(n, "flour"),) if done else None


def objective_ticked(stage: Stage, n: int) -> Did | None:
    day = now(stage).astimezone().date().isoformat()
    return () if change(stage, _note(stage, n, PROJECTS), _open(stage), rf"- [x] \1 ✅ {day}") else None


def all_ticked(stage: Stage, n: int) -> Did | None:
    rel, day = _note(stage, n, PROJECTS), now(stage).astimezone().date().isoformat()
    text = note(stage, rel)
    if not text or not re.search(r"(?m)^- \[ \] ", text):
        return None
    write(stage, rel, re.sub(r"(?m)^- \[ \] (.+)$", rf"- [x] \1 ✅ {day}", text))
    return ()


def objective_reworded(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS)
    done = change(stage, rel, _open(stage), rf"- [ ] \1 {word(n, 'reworded')}")
    return (word(n, "reworded"),) if done else None


def objective_removed(stage: Stage, n: int) -> Did | None:
    line = re.compile(_open(stage).pattern + r"\n") if "objective" in kinds(stage.about) else re.compile(r"(?m)^- \[ \] .+\n")
    return () if change(stage, _note(stage, n, PROJECTS), line, "") else None


def dated_added(stage: Stage, n: int) -> Did | None:
    """One with a day at its start, longer than its line in any view."""
    rel = _note(stage, n, PROJECTS)
    said = f"2026-03-12: Order {word(n, 'sugar')}{hides(rel, 'sugar')}, {'before the shop opens and the first cakes go out, ' * 4}as always"
    done = change(stage, rel, re.compile(r"(?m)^## Objectives\n(### Now\n)?"), rf"\g<0>- [ ] {said}\n")
    return (word(n, "sugar"),) if done else None


def many_added(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS)
    lines = "".join(f"- [ ] Bake {word(n, f'loaf{i}')}{hides(rel, 'loaf')}\n" for i in "abcdefghi")
    done = change(stage, rel, re.compile(r"(?m)^## Objectives\n(### Now\n)?"), rf"\g<0>{lines}")
    return tuple(word(n, f"loaf{i}") for i in "abcdefghi") if done else None


def all_removed(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS)
    text = note(stage, rel)
    if not text or not re.search(r"(?m)^- \[ \] ", text):
        return None
    write(stage, rel, re.sub(r"(?m)^- \[ \] .+\n", "", text))
    return ()


def state_changed(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS)
    return (word(n, "state"),) if change(stage, rel, "## State\n", f"## State\nNow {word(n, 'state')}{hides(rel, 'state')}. ") else None


def blocked(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS)
    long = " as the oven, the counter and the van each wait for the other," * 8 if n % 4 == 3 else ""
    return (word(n, "blocked"),) if change(stage, rel, re.compile(r"(?m)^blocked:.*$"), f"blocked: Waits for {word(n, 'blocked')}{hides(rel, 'blocked')}{long}") else None


def decided(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, PROJECTS[:2])
    done = change(stage, rel, "## Decisions\n", f"## Decisions\n- 2026-03-10: take {word(n, 'decided')}{hides(rel, 'decided')}.\n")
    return (word(n, "decided"),) if done else None


def text_changed(stage: Stage, n: int) -> Did | None:
    rel = _note(stage, n, (world.OVEN, world.BEDS))
    text = note(stage, rel)
    if text is None:
        return None
    write(stage, rel, f"{text}\nLater {word(n, 'text')}{hides(rel, 'text')}.\n")
    return (word(n, "text"),)


def note_renamed(stage: Stage, n: int) -> Did | None:
    path = stage.vault / _note(stage, n, (world.OVEN, world.BEDS))
    if not path.exists():
        return None
    path.rename(path.with_name(f"{path.stem}-{n}.md"))
    return ()


def note_deleted(stage: Stage, n: int) -> Did | None:
    path = stage.vault / _note(stage, n, (world.OVEN, world.BEDS, world.MENU))
    if not path.exists():
        return None
    path.unlink()
    return ()


def note_written(stage: Stage, n: int) -> Did | None:
    folder = ("01-Projects/Bakery", "01-Projects/Garden")[n % 2]
    write(stage, f"{folder}/{hides(folder, 'page').strip() or 'Page'}-{n}.md", f"# Page {n}{hides(folder, 'page')}\n\nAbout the oven, {word(n, 'page')}{hides(folder, 'about')}.\n")
    return (word(n, "page"),)


# --- the Daily -----------------------------------------------------------------------------


def _today(stage: Stage) -> str:
    return f"Daily/{now(stage).astimezone().date().isoformat()}.md"


def _add_to(stage: Stage, heading: str, line: str) -> bool:
    rel = _today(stage)
    text = note(stage, rel)
    if text is None:
        if (stage.vault / rel).exists():
            return False
        text = f"---\ntype: daily\n---\n\n# {Path(rel).stem}\n\n## Log\n"
    if heading not in text.split("\n"):
        text = f"{text.rstrip()}\n\n{heading}\n"
    at = text.index(f"\n{heading}\n") + len(heading) + 2
    write(stage, rel, text[:at] + line + "\n" + text[at:])
    return True


def log_line_added(stage: Stage, n: int) -> Did | None:
    project = ("Bakery", "Garden", "Menu")[n % 3]
    who = "session, acme" if n % 3 == 0 else "manual"
    return (word(n, "logged"),) if _add_to(stage, "## Log", f"- [[{project}]] Did {word(n, 'logged')}{hides(project, 'logged')} ({who}) ^l{n}") else None


def log_filled(stage: Stage, n: int) -> Did | None:
    """More of a project's lines than its activity shows at first."""
    project, them = ("Bakery", "Garden", "Menu")[n % 3], tuple(word(n, f"tray{i}") for i in "abcdefghijklmnopqrstuv")
    return them if all([_add_to(stage, "## Log", f"- [[{project}]] Sold {one}{hides(project, 'sold')} (manual) ^l{n}{i}") for i, one in enumerate(them)]) else None


def draft_added(stage: Stage, n: int) -> Did | None:
    project, who = (("Bakery", "auto:session, acme"), ("Garden", "auto:session"))[n % 2]
    long = " because it was asked for so often that nobody could wait any longer" * 6 if n % 3 == 0 else ""
    return (word(n, "draft"),) if _add_to(stage, "## Log (pending)", f"- [[{project}]] Tried {word(n, 'draft')}{hides(project, 'tried')}{long} ({who}) ^e{n}") else None


def _dailies(stage: Stage) -> tuple[str, ...]:
    """The day of the draft in hand, or the days that hold some."""
    aimed = _file(stage) if "draft" in kinds(stage.about) else None
    return (f"Daily/{aimed.name}",) if aimed else (world.DAILY, world.EARLIER)


def _drafts(stage: Stage, text: str) -> list[str]:
    lines = [line for line in text.partition("## Log (pending)\n")[2].split("\n") if line.startswith("- ")]
    return [line for line in lines if line.endswith(f" ^{stage.about}")] if "draft" in kinds(stage.about) else lines


def draft_settled(stage: Stage, n: int) -> Did | None:
    """A session approves a draft: its line moves up into the Log."""
    for rel in _dailies(stage):
        text = note(stage, rel)
        if text and (drafts := _drafts(stage, text)):
            line = drafts[n % len(drafts)]
            rest = text.replace(line + "\n", "", 1)
            write(stage, rel, rest.replace("## Log\n", f"## Log\n{line.replace('auto:session', 'session')}\n", 1))
            return ()
    return None


def draft_changed(stage: Stage, n: int) -> Did | None:
    rel = _dailies(stage)[0]
    text = note(stage, rel)
    if not text or not (drafts := _drafts(stage, text)):
        return None
    line = drafts[n % len(drafts)]
    write(stage, rel, text.replace(line, line.replace(" (auto:", f" and {word(n, 'changed')} (auto:", 1), 1))
    return (word(n, "changed"),)


def daily_deleted(stage: Stage, n: int) -> Did | None:
    path = stage.vault / (world.DAILY, world.EARLIER)[n % 2]
    if not path.exists():
        return None
    path.unlink()
    return ()


# --- sessions and T3 Code ------------------------------------------------------------------


def transcript(stage: Stage, thread: str) -> Path | None:
    """Of the session that began in the thread last."""
    bound = world.page_world.threadpage._file(stage.vault, thread, ".json")
    path = Path(json.loads(bound.read_text(encoding="utf-8"))["transcript"]) if bound.exists() else None
    return path if path and path.exists() else None


def _whose(stage: Stage, thread: str) -> str:
    """The account whose session began in the thread last, also when its transcript is gone."""
    bound = world.page_world.threadpage._file(stage.vault, thread, ".json")
    return _account(Path(json.loads(bound.read_text(encoding="utf-8"))["transcript"])) if bound.exists() else world.THREADS.get(thread, "")


def _account(path: Path) -> str:
    return world.ACCOUNT if ".claude-acme" in path.parts else ""


def _mark(account: str) -> str:
    """What every text of the account's sessions holds, by which a page that
    may not show it is known to."""
    return world.OWN if account else world.HIDDEN


def _threads() -> list[str]:
    return list(world.THREADS)


def _thread(stage: Stage, n: int) -> str:
    """The thread in hand, or the one that the number chooses."""
    return stage.about if stage.about in world.THREADS else _threads()[n % 3]


def _said(stage: Stage, thread: str, text: str | None) -> None:
    path = stage.vault.parent / "bin/t3-said" / thread
    if text is None:
        path.unlink(missing_ok=True)
        return
    path.with_suffix(".part").write_text(text, encoding="utf-8")
    os.replace(path.with_suffix(".part"), path)


def bind(stage: Stage, thread: str, account: str, n: int = 5) -> None:
    """A session of `account` starts in `thread`: its transcript is what the
    page reads from here on. Written as `threadpage.bind` does, which would
    drop the walk's other threads by the real date. A thread that becomes the
    account's leaves the group whose name it may not know."""
    config = ".claude-acme" if account else ".claude"
    session = f"{zlib.crc32(thread.encode()) % 10**8:08}-2222-4333-8444-{n * 2 + int(bool(account)):012}"
    log = world.page_world.Transcript(session, stage.vault.parent / "code" / ("Shop-Site" if account else "Garden"))
    log.prompt(f"Begin {_mark(account)}begun")
    log.tool("mcp__my-notes__read_note", {"path": world.OVEN if account else world.BEDS}, "x" * 4000, 20_000)
    threadpage = world.page_world.threadpage
    threadpage._write(stage.vault, threadpage._file(stage.vault, thread, ".json"), {
        "thread": thread, "transcript": str(log.save(stage.vault.parent / "home" / config)), "provider": "claude",
        "at": now(stage).astimezone(dt.timezone.utc).isoformat(timespec="seconds")})
    groups = world.Groups.read(stage.vault.parent / "bin")
    if account and groups.of.get(thread) == world.OWNERS:
        groups.of[thread] = None
        groups.write()
    if stage.pid:
        stage.order("bind", {"account": account or "personal", "thread": thread})


def session_begins(stage: Stage, n: int) -> Did | None:
    """The person begins anew in a thread, as `/clear` does."""
    path = transcript(stage, thread := _thread(stage, n))
    if path is None:
        return None
    bind(stage, thread, _account(path), 10 + n)
    return ()


def thread_begins(stage: Stage, n: int) -> Did | None:
    """A thread that Home didn't know."""
    thread = f"thread-new-{n % 3}"
    if world.page_world.threadpage._file(stage.vault, thread, ".json").exists():
        return None
    bind(stage, thread, world.ACCOUNT if n % 2 else "", 10 + n)
    return ()


def _rests(stage: Stage, thread: str, account: str) -> None:
    """A thread that was written in last on the day before."""
    threadpage = world.page_world.threadpage
    if threadpage._file(stage.vault, thread, ".json").exists():
        return
    bind(stage, thread, account)
    path, day = transcript(stage, thread), (now(stage) - dt.timedelta(days=1)).astimezone(dt.timezone.utc)
    assert path
    path.write_text(re.sub(r'"timestamp": "[^T]+T\d\d', f'"timestamp": "{day:%Y-%m-%d}T07', path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")


NAMES = ("Bread week", "", "The week of the {} bread", "A name that goes on and on, {}, as nobody ever cut it short, " * 4, "**Bread** <b>week</b> 🍞")


def _of_group(group: str) -> str:
    return f" {world.HIDDEN}group" if group == world.OWNERS else ""


def group_changes(stage: Stage, n: int) -> Did | None:
    """By the number: all threads are put into one group, a thread joins one,
    leaves it, gives it another name, or is settled and taken up again. Only
    the name of the group that no thread of the account joins holds a mark: it
    knows the groups of its own threads."""
    groups = world.Groups.read(stage.vault.parent / "bin")
    thread = _thread(stage, n)
    of = world.BREAD if n // 5 % 3 else world.SWEET if _whose(stage, thread) else world.OWNERS
    match n % 5:
        case 0:
            for one, account in world.RESTS.items():
                _rests(stage, one, account)
            begun = [f"thread-new-{i}" for i in range(3) if transcript(stage, f"thread-new-{i}")]
            groups.of = dict.fromkeys([*world.THREADS, *world.RESTS, *begun], world.BREAD)
            groups.names.setdefault(world.BREAD, NAMES[0])
        case 1:
            if groups.of[thread] == of:
                return None
            groups.of[thread] = of
            groups.names.setdefault(of, NAMES[0] + _of_group(of))
        case 2:
            if groups.of[thread] is None:
                return None
            groups.of[thread] = None
        case 3:
            named = groups.of[thread]
            if named is None:
                return None
            groups.names[named] = NAMES[n // 5 % len(NAMES)].replace("{}", word(n, "week")) + _of_group(named)
        case _:
            them = [one for one in groups.of if groups.of[one]]
            if not them:
                return None
            one = them[n // 5 % len(them)]
            groups.settled.remove(one) if one in groups.settled else groups.settled.append(one)
    groups.write()
    return ()


def _at_work(path: Path) -> list[Path]:
    """The files of the session's subagents that have no end yet."""
    said = path.read_text(encoding="utf-8")
    return [one for one in sorted(path.with_suffix("").glob("subagents/agent-b*.jsonl")) if f"<task-id>{one.stem.removeprefix('agent-')}</task-id>" not in said]


def subagent_begins(stage: Stage, n: int) -> Did | None:
    path = transcript(stage, _thread(stage, n))
    if path is None or path.with_suffix("").joinpath(f"subagents/agent-b{n}.jsonl").exists():
        return None
    log = world.Goes(path, now(stage), n)
    world.page_world.launched(log, f"toolu_b{n}", f"b{n}", f"Look for {_mark(_account(path))}sought {word(n, 'sought')}", tokens=62_000)
    log.go_on()
    world.page_world.subagent(path, f"b{n}", Path(log.base["cwd"]), reads=[f"{'' if _account(path) else world.HIDDEN}readme.md"], call=f"toolu_b{n}", tokens=2000)
    world.mark(path.with_suffix("") / f"subagents/agent-b{n}.jsonl")
    return ()


def subagent_goes_on(stage: Stage, n: int) -> Did | None:
    path = transcript(stage, _thread(stage, n))
    if path is None or not (them := _at_work(path)):
        return None
    log = world.Goes(them[n % len(them)], now(stage), n)
    log.base = {**log.base, "isSidechain": True, "agentId": them[n % len(them)].stem.removeprefix("agent-")}
    log.tool("Read", {"file_path": f"docs/{_mark(_account(path))}opened/{word(n, 'opened')}.md"}, "x" * 4000, 9_000 + n % 40 * 1000)
    log.go_on()
    return ()


def subagent_ends(stage: Stage, n: int) -> Did | None:
    path = transcript(stage, _thread(stage, n))
    if path is None or not (them := _at_work(path)):
        return None
    log = world.Goes(path, now(stage), n)
    agent = them[n % len(them)].stem.removeprefix("agent-")
    world.page_world.ends(log, agent, f"toolu_{agent}")
    log.go_on()
    return ()


def thread_goes_on(stage: Stage, n: int) -> Did | None:
    thread = _thread(stage, n)
    path = transcript(stage, thread)
    if path is None:
        return None
    log = world.Goes(path, now(stage), n)
    log.prompt(f"Go on with {word(n, 'asked')} {_mark(_account(path))}prompt")
    log.tool("mcp__my-notes__read_note", {"path": (world.OVEN, world.BEDS, world.OVEN)[n % 3]}, "x" * 4000, 90_000 + n % 40 * 1000)
    log.tool("Bash", {"command": f"python price.py --cake {word(n, 'ran')} --{_mark(_account(path))}ran"}, "done", 91_000 + n % 40 * 1000)
    log.go_on()
    _said(stage, thread, world.said(thread, "running" if n % 2 else "completed"))
    return ()


def _edited(stage: Stage, log: world.Goes, rel: str, says: str, tokens: int) -> None:
    edits = [{"old_string": f"Before {says} {i}", "new_string": f"After {says} {i}"} for i in range(2)]
    log.tool("MultiEdit", {"file_path": str(stage.vault / rel), "edits": edits}, "ok", tokens)


def thread_writes(stage: Stage, n: int) -> Did | None:
    """A session changes a note in two places. The note doesn't get the mark
    of the session's text, as others may read it, but its own."""
    path = transcript(stage, _thread(stage, n))
    if path is None:
        return None
    rel = world.OVEN if _account(path) else (world.OVEN, world.BEDS)[n % 2]
    if (text := note(stage, rel)) is None:
        return None
    log = world.Goes(path, now(stage), n)
    _edited(stage, log, rel, f"{word(n, 'edited')} {_mark(_account(path))}edited", 40_000 + n % 40 * 1000)
    log.go_on()
    write(stage, rel, f"{text}\nThen {word(n, 'edited')}{hides(rel, 'then')}.\n")
    return (word(n, "edited"),)


def thread_works_long(stage: Stage, n: int) -> Did | None:
    """More happens in a session than its story shows at first."""
    path = transcript(stage, _thread(stage, n))
    if path is None:
        return None
    log = world.Goes(path, now(stage), n)
    for i in range(18):
        log.tool("mcp__my-notes__read_note", {"path": world.OVEN}, "x" * 400, 40_000 + i * 1000)
        _edited(stage, log, world.OVEN, f"{word(n, f'round{i}')} {_mark(_account(path))}round", 40_500 + i * 1000)
    log.go_on()
    return ()


def thread_reads_elsewhere(stage: Stage, n: int) -> Did | None:
    """A session reads and changes notes whose names its account may not know."""
    path = transcript(stage, _thread(stage, n))
    if path is None:
        return None
    log = world.Goes(path, now(stage), n)
    world.reads_elsewhere(log, stage.vault, stage.vault.parent / "home", 52_000 + n % 40 * 1000)
    log.go_on()
    return ()


def many_tools(stage: Stage, n: int) -> Did | None:
    """Every thread uses more tools than its list shows at first."""
    did = False
    for thread in _threads():
        if path := transcript(stage, thread):
            log = world.Goes(path, now(stage), n)
            for i in range(10):
                log.tool(f"mcp__shop__shelf_{i}", {"of": f"{word(n, 'shelf')} {_mark(_account(path))}shelf"}, "x" * 6000, 60_000 + i * 2000)
            log.go_on()
            did = True
    return () if did else None


def thread_compacts(stage: Stage, n: int) -> Did | None:
    path = transcript(stage, _thread(stage, n))
    if path is None:
        return None
    log = world.Goes(path, now(stage), n)
    log.compaction(150_000, 14_000)
    if n % 4:
        world.summed_up(log, f"So far: {word(n, 'summed')} {_mark(_account(path))}summed.")
    log.tool("mcp__my-notes__read_note", {"path": world.OVEN}, "x" * 400, 16_000)
    log.go_on()
    return ()


def thread_asks(stage: Stage, n: int) -> Did | None:
    thread = _thread(stage, n)
    path = transcript(stage, thread)
    if path is None:
        return None
    log = world.Goes(path, now(stage), n)
    question = {"questions": [{"question": f"Which flour, {word(n, 'question')} {_mark(_account(path))}question?", "header": f"Flour {_mark(_account(path))}header", "options": [], "multiSelect": False}]}
    call = f"toolu_ask{n}"
    log.add("assistant", message={"model": world.page_world.MODEL, "content": [{"type": "tool_use", "id": call, "name": "AskUserQuestion", "input": question}],
                                  "usage": {"input_tokens": 60_000}})
    log.go_on()
    _said(stage, thread, world.said(thread, "running", (call,)))
    return ()


def thread_answered(stage: Stage, n: int) -> Did | None:
    for thread in _threads():
        path = transcript(stage, thread)
        asked = re.findall(r'"id": "(toolu_ask\d+)"', path.read_text(encoding="utf-8")) if path else []
        if path is None or not asked or f'"tool_use_id": "{asked[-1]}"' in path.read_text(encoding="utf-8"):
            continue
        log = world.Goes(path, now(stage), n)
        log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": asked[-1], "content": "Rye"}]})
        log.go_on()
        _said(stage, thread, world.said(thread, "running"))
        return ()
    return None


def thread_ends(stage: Stage, n: int) -> Did | None:
    _said(stage, _thread(stage, n), None)
    return ()


def transcript_deleted(stage: Stage, n: int) -> Did | None:
    path = transcript(stage, _thread(stage, n))
    if path is None:
        return None
    path.unlink()
    return ()


def note_read_often(stage: Stage, n: int) -> Did | None:
    """Three sessions of an account read a note no input names."""
    config, rel = ((".claude-acme", world.MENU), (".claude", world.BEDS))[n % 2]
    for i in range(3):
        log = world.page_world.Transcript(f"{n:08}-2222-4333-8444-{i:012}", stage.vault.parent / "code" / "Shop-Site")
        log.prompt(f"Look at the cakes {_mark(world.ACCOUNT if n % 2 == 0 else '')}look")
        log.tool("mcp__my-notes__read_note", {"path": rel}, "x" * 400, 20_000)
        log.save(stage.vault.parent / "home" / config)
    return ()


def _t3(mode: str) -> Callable[[Stage, int], Did | None]:
    def do(stage: Stage, n: int) -> Did | None:
        folder = stage.vault.parent / "bin"
        away, here = folder / "t3.away", folder / "t3"
        if mode == "gone":
            if not here.exists():
                return None
            here.rename(away)
            return ()
        if away.exists():
            away.rename(here)
        (folder / "t3-mode").write_text(mode + "\n", encoding="utf-8")
        return ()
    return do


# --- settings, memories, machines ----------------------------------------------------------


def look_changed(stage: Stage, n: int) -> Did | None:
    """Another tab, or another server, saved a setting of the page."""
    path = stage.vault / world.SETTINGS
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        held = {}
    account = ("personal", world.ACCOUNT)[n % 2]
    name, value = (("appearance", "dark"), ("today_lines", 5 + n % 20), ("idle_hours", n % 12), ("appearance", "light"), ("near_limit", 60 + n % 30))[n % 5]
    held.setdefault(account, {})[name] = value
    path.write_text(json.dumps(held), encoding="utf-8")
    return ()


def account_settings_changed(stage: Stage, n: int) -> Did | None:
    paths = _settings(stage)
    aimed = ABOUT["setting"].match(stage.about)
    path, entry = _file(stage) if aimed else paths[n % 2], f"mcp__{aimed['item'] if aimed else 'weather'}"
    if path is None:
        return None
    held = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if aimed and aimed["kind"] == "skill":
        skills = held.setdefault("skillOverrides", {})
        to = [state for state in ("on", "name-only", "off") if state != skills.pop(aimed["item"], "on")][n % 2]
        skills.update({} if to == "on" else {aimed["item"]: to})
    else:
        deny = held.setdefault("permissions", {}).setdefault("deny", [])
        deny.remove(entry) if entry in deny else deny.append(entry)
    path.write_text(json.dumps(held, indent=2), encoding="utf-8")
    return ()


def _memories(stage: Stage) -> list[Path]:
    if "memory" in kinds(stage.about):
        aimed = stage.vault.parent / stage.about
        return [aimed] if aimed.exists() else []
    home = stage.vault.parent / "home"
    return sorted(path for path in [*home.glob(".claude*/projects/*/memory/*.md"), *(stage.vault / "Memory").glob("*.md")] if path.name != ledger.INDEX)


def memory_written(stage: Stage, n: int) -> Did | None:
    folder = stage.vault.parent / "home" / ((".claude", "-code-garden"), (".claude-acme", "-code-shop"))[n % 2][0] / "projects" / ("-code-garden", "-code-shop")[n % 2] / "memory"
    folder.mkdir(parents=True, exist_ok=True)
    mark = world.HIDDEN if n % 2 == 0 else world.OWN
    (folder / f"{mark}noted-{n}.md").write_text(f"---\nname: Noted {n} {mark}noted\ndescription: {word(n, 'memory')} {mark}memory\n---\n\nKeep {word(n, 'memory')} {mark}keep.\n", encoding="utf-8")
    return (word(n, "memory"),)


def memory_changed(stage: Stage, n: int) -> Did | None:
    found = _memories(stage)
    if not found:
        return None
    path = found[n % len(found)]
    path.write_text(f"{path.read_text(encoding='utf-8')}\nAnd {word(n, 'memory')}{'' if '.claude-acme' in path.parts else f' {world.HIDDEN}and'}.\n", encoding="utf-8")
    return (word(n, "memory"),)


def memory_deleted(stage: Stage, n: int) -> Did | None:
    found = _memories(stage)
    if not found:
        return None
    found[n % len(found)].unlink()
    return ()


def machine_reports(stage: Stage, n: int) -> Did | None:
    """It says again where its page is open. None while what it said last is on its way here."""
    name, at = (world.DESK, world.OLD, world.ATTIC)[n % 3], now(stage).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    said = note(stage, rel := f"System/health/{name}.json")
    if said is None or stage.pushed.get(f"my-vault/{rel}", said) != said:
        return None
    world.ui_world.machine(stage.vault, name, at, [["settings"], [], ["skills", "commands"]][n % 3], [], acme=[["skills"], []][n % 2])
    if page := json.loads(said).get("page"):
        world.ui_world.with_page(stage.vault, name, page)
    stage.pushed.pop(f"my-vault/{rel}", None)
    return ()


def _tailscale(*modes: str) -> Callable[[Stage, int], Did | None]:
    """This machine's Tailscale is so from here on, or by the number one of these."""
    def do(stage: Stage, n: int) -> Did | None:
        stage.net.plays(*filter(None, [modes[n % len(modes)]]))
        _answers_in_time(stage)
        return ()
    return do


def _answers_in_time(stage: Stage) -> None:
    """The server's answers can need the walk's time from here on, so that no
    tab may wait for them first."""
    if stage.net.takes_time:
        stage.patience = 60


def machine_sleeps(stage: Stage, n: int) -> Did | None:
    """The paired machine sleeps, and gives no answer, or it wakes up."""
    stage.net.desk.becomes(online=not stage.net.desk.is_now["online"])
    _answers_in_time(stage)
    return ()


def code_shown_there(stage: Stage, n: int) -> Did | None:
    """A person has another machine show a code, which is to be typed here."""
    stage.net.codes.shows()
    return ()


def pairing_removed_there(stage: Stage, n: int) -> Did | None:
    """A person removes this machine at the one that it was paired with by a code."""
    if not stage.net.codes.paired:
        return None
    stage.net.codes.paired.clear()
    return ()


def code_typed_there(stage: Stage, n: int) -> Did | None:
    """A person reads the code that a tab shows, and types it at another
    machine: as it stands there, or in one case of three another one, which
    can be nearly right."""
    code, address = stage.code_shown(), _own_door(stage)
    if not code or not address:
        return None
    typed = _another_one(code, n // 6) if n % 3 == 2 else code
    stage.lets_time_go_on(lambda: stage.net.types_the_code((world.OLD, world.DESK)[n // 3 % 2], address, typed))
    return ()


def _own_door(stage: Stage) -> str:
    """Where the machine that is walked is open to others, "" while it isn't."""
    held = json.loads(note(stage, world.SWITCH) or "{}")
    return f"https://{held['name']}:{held['port']}" if held.get("on") else ""


def _another_one(code: str, n: int = 0) -> str:
    """Its signs in another order, its first half, or all but the last sign."""
    return (code[1:] + code[0], code[:4], code[:-1] + ("A" if code[-1] != "A" else "B"))[n % 3]


def old_code_typed_there(stage: Stage, n: int) -> Did | None:
    """A person types a code at another machine that a tab showed before, and
    shows no more: the last such one, or the one before it."""
    shown, address = stage.code_shown(), _own_door(stage)
    old = [code for code, what in stage.net.told.items() if what == "a code" and code != shown]
    if not old or not address:
        return None
    stage.lets_time_go_on(lambda: stage.net.types_the_code((world.OLD, world.DESK)[n % 2], address, old[-1 - n // 2 % min(len(old), 2)]))
    return ()


def codes_tried(stage: Stage, n: int) -> Did | None:
    """A program sends codes to this machine's door, wrong ones five times
    and in every second case the right one after them, and asks for no proof
    that would tell it which is right."""
    code, address = stage.code_shown(), _own_door(stage)
    if not code or not address:
        return None
    for one in [*(_another_one(code, at) for at in range(5)), *[code] * (n % 2)]:
        stage.lets_time_go_on(lambda one=one: stage.net.types_the_code(world.OLD, address, one, asks_first=False))
    return ()


def starts_there(stage: Stage, n: int) -> Did | None:
    """Erudition starts on the paired machine, whose page is open to this one."""
    if stage.there:
        return None
    stage.starts_there()
    return ()


def page_turned_there(there: There, n: int) -> Did | None:
    """At the paired machine its owner closes its page to the others, or opens it."""
    if not there.pid:
        return None
    there.does("/api/machines/switch", {"on": not there.door["on"]})
    return ()


def removed_there(there: There, n: int) -> Did | None:
    """At the paired machine its owner removes the one that is walked."""
    if not there.pid or not there.knows(world.HERE):
        return None
    there.does("/api/machines/remove", {"id": next(one["hash"] for one in there.door["pairings"] if one["name"] == world.HERE)[:16]})
    return ()


def machine_opens_its_page(stage: Stage, n: int) -> Did | None:
    """Another machine opens its page to the others, or closes it, and says so
    in its file: the next sync brings it."""
    rel = f"System/health/{world.ATTIC}.json"
    if (other := _elsewhere(stage)) is None or world.page_world.git(stage.vault, "status", "--porcelain", "--", rel).strip():
        return None
    had = json.loads((other / rel).read_text(encoding="utf-8")) if (other / rel).exists() else {}
    if not had:  # it never reported until now
        world.ui_world.machine(other, world.ATTIC, now(stage).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), [], [])
    world.ui_world.with_page(other, world.ATTIC, None if "page" in had else world.address_of(stage.net.doors, world.ATTIC))
    _pushes(stage, other, rel)
    return ()


def theme_file(stage: Stage, n: int) -> Did | None:
    path = stage.vault / "System/erudition-themes/Dusky.json"
    if path.exists():
        path.unlink()
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(world.dusky("#5cc8a8"), encoding="utf-8")
    return ()


def _elsewhere(stage: Stage) -> Path | None:
    """The vault as it stands on another machine, just synced; None while the remote is gone."""
    if not (stage.root / "w/remote.git").exists():
        return None
    other = stage.root / "w" / "other-machine"
    git = world.page_world.git
    if not other.exists():
        branch = git(stage.vault, "branch", "--show-current").strip()
        git(stage.root / "w", "clone", "-q", "-b", branch, str(stage.root / "w/remote.git"), str(other))
    git(other, "pull", "-q", "--ff-only")
    return other


def _pushes(stage: Stage, other: Path, rel: str) -> None:
    git = world.page_world.git
    stage.pushed[f"my-vault/{rel}"] = (other / rel).read_text(encoding="utf-8")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "desk", at=now(stage).timestamp())
    git(other, "push", "-q")


def another_machine(stage: Stage, n: int) -> Did | None:
    """Another machine pushed a note: the next sync brings it."""
    if (other := _elsewhere(stage)) is None:
        return None
    path = other / (rel := f"01-Projects/Garden/{world.HIDDEN}from-{n}.md")
    path.parent.mkdir(parents=True, exist_ok=True)  # all its notes can be gone by a sync, and git leaves no empty folder
    path.write_text(f"# From the desk {world.HIDDEN}from\n\nSeen {word(n, 'desk')} {world.HIDDEN}desk.\n", encoding="utf-8")
    _pushes(stage, other, rel)
    return ()


def remote_gone(stage: Stage, n: int) -> Did | None:
    here, away = stage.root / "w/remote.git", stage.root / "w/remote.away"
    here.rename(away) if here.exists() else away.rename(here)
    return ()


# --- access, and what is held --------------------------------------------------------------


def _approve(stage: Stage, text: str) -> Did | None:
    """None while another session writes the vault: this one would wait."""
    if (stage.vault / ".erudition/log.lock").exists():
        return None
    world.approve(stage.vault, text)
    return ()


def access_taken(stage: Stage, n: int) -> Did | None:
    """The account leaves the approved access."""
    whole = world.manifest(stage.vault.parent / "code")
    return _approve(stage, re.sub(r"(?ms)^\[accounts\.acme\].*?(?=^\[)", "", whole))


def access_broken(stage: Stage, n: int) -> Did | None:
    write(stage, world.APPROVED, "this is [no list\n")
    return ()


def access_lessened(stage: Stage, n: int) -> Did | None:
    """The grant that lends the Menu is taken back."""
    return _approve(stage, world.manifest(stage.vault.parent / "code", lends_menu=False))


def access_given(stage: Stage, n: int) -> Did | None:
    return _approve(stage, world.manifest(stage.vault.parent / "code"))


def access_asked(stage: Stage, n: int) -> Did | None:
    """A change of access waits for a yes, or the one that waits is gone."""
    text = world.manifest(stage.vault.parent / "code", lends_menu=n % 2 == 0, waits=n % 4 < 2)
    write(stage, world.WANTED, text)
    return ()


def holds_for(n: int) -> float:
    """Seconds: within those that the server waits for, or in one case of ten longer."""
    return 12.0 if n % 10 == 9 else 5.0


def note_held(stage: Stage, n: int) -> Did | None:
    """Another program holds a file for some seconds: nobody can open it."""
    path = _file(stage) or (transcript(stage, stage.about) if stage.about in world.THREADS else None) or stage.vault / (world.BAKERY, world.DAILY, world.GARDEN, world.SETTINGS)[n % 4]
    if not path.exists() or str(path) in holds.OWN:
        return None
    _hold(stage, path, n)
    return ()


def written_and_held(stage: Stage, n: int) -> Did | None:
    """Another program writes a note and holds on to it: the news is told while
    nobody can read it, and nothing is told when it lets go."""
    write_it, rel = ((objective_added, _note(stage, n, PROJECTS)), (log_line_added, _today(stage)), (text_changed, _note(stage, n, (world.OVEN, world.BEDS))))[n % 3]
    path, began = stage.vault / rel, time.time() - 0.01
    wrote = write_it(stage, n) if str(path) not in holds.OWN else None
    if wrote is None:
        return None
    date(stage, began)
    _hold(stage, path, n)
    return wrote


def _hold(stage: Stage, path: Path, n: int) -> None:
    stage.hold(path, True)
    stage.lets_go_after(holds_for(n), lambda: stage.hold(path, False))


def vault_locked(stage: Stage, n: int) -> Did | None:
    """Another session writes the vault for some seconds. It touches its lock now and then, so that nobody takes that for one
    left behind, however long the machine takes for these seconds."""
    lock = stage.vault / ".erudition/log.lock"
    if lock.exists():
        return None
    lock.write_text(f"{os.getpid()}\n", encoding="utf-8")
    os.utime(lock, (time.time() + 3600,) * 2)
    stage.lets_go_after(holds_for(n), lambda: lock.unlink(missing_ok=True))
    return ()


GOES_THERE, COMES_BACK = f"rail machine {world.DESK}", "back to visitor"
"""What leads a tab to the paired machine's page, and the link above that page which leads back."""
TYPED_THERE = "this machine's code is typed at another one"
TYPED_AGAIN = "a code from before is typed at another machine"
TRIED = "a program tries codes at this machine's door"
AT_THE_DOOR = (TYPED_THERE, TYPED_AGAIN, TRIED)
"""What comes to this machine's own door: what is written then is its server's doing."""
STARTS = "Erudition starts on the paired machine"
THERE = ("the paired machine's page is closed or opened", "the paired machine removes this one")
"""What only happens at the other machine. Each ends the visits there: they come by its open page, and by the pairing."""
OUTSIDE: dict[str, Callable[..., Did | None]] = {
    "an objective is added": objective_added,
    "many objectives are added": many_added,
    "an objective with a day is added": dated_added,
    "an objective is ticked": objective_ticked,
    "a note's objectives are all ticked": all_ticked,
    "an objective is reworded": objective_reworded,
    "an objective is removed": objective_removed,
    "a note's objectives are all removed": all_removed,
    "a project's state changes": state_changed,
    "a project is blocked": blocked,
    "a decision is written": decided,
    "a note's text changes": text_changed,
    "a note is renamed": note_renamed,
    "a note is deleted": note_deleted,
    "a note is written": note_written,
    "a Log line is added": log_line_added,
    "many Log lines are added": log_filled,
    "a draft is added": draft_added,
    "a draft is settled": draft_settled,
    "a draft changes": draft_changed,
    "a Daily is deleted": daily_deleted,
    "a thread goes on": thread_goes_on,
    "a thread changes a note": thread_writes,
    "a thread works for long": thread_works_long,
    "a thread reads what is hidden": thread_reads_elsewhere,
    "threads use many tools": many_tools,
    "a thread compacts": thread_compacts,
    "a thread asks": thread_asks,
    "a thread is answered": thread_answered,
    "a thread ends": thread_ends,
    "a thread begins a new session": session_begins,
    "a thread begins": thread_begins,
    "a thread joins, leaves or renames a group": group_changes,
    "a subagent begins": subagent_begins,
    "a subagent goes on": subagent_goes_on,
    "a subagent ends": subagent_ends,
    "a transcript is deleted": transcript_deleted,
    "sessions read a note that nobody named": note_read_often,
    "a setting of the page changes": look_changed,
    "an account's settings change": account_settings_changed,
    "a memory is written": memory_written,
    "a memory changes": memory_changed,
    "a memory is deleted": memory_deleted,
    "a machine reports": machine_reports,
    "Tailscale is slow": _tailscale("slow"),
    "Tailscale is silent": _tailscale("mute"),
    "Tailscale doesn't say how a change ended": _tailscale("after", "silent"),
    "Tailscale refuses a change": _tailscale("denied"),
    "Tailscale stops": _tailscale("no daemon"),
    "Tailscale is well": _tailscale(""),
    "another machine sleeps or wakes": machine_sleeps,
    "another machine shows a code": code_shown_there,
    "another machine removes the pairing": pairing_removed_there,
    TYPED_THERE: code_typed_there,
    TYPED_AGAIN: old_code_typed_there,
    TRIED: codes_tried,
    "another machine opens or closes its page": machine_opens_its_page,
    STARTS: starts_there,
    THERE[0]: page_turned_there,
    THERE[1]: removed_there,
    "a theme's file comes or goes": theme_file,
    "another machine pushes": another_machine,
    "the remote is gone": remote_gone,
    "T3 Code is slow": _t3("slow"),
    "T3 Code is silent": _t3("silent"),
    "T3 Code is gone": _t3("gone"),
    "T3 Code answers nonsense": _t3("broken"),
    "T3 Code refuses a message": _t3("refusing"),
    "T3 Code is well": _t3(""),
    "the account's access is taken away": access_taken,
    "a part of its access is taken away": access_lessened,
    "its access is given back": access_given,
    "the approved access is broken": access_broken,
    "a change of access waits": access_asked,
    "a file is held": note_held,
    "a note is written and held": written_and_held,
    "the vault is being written": vault_locked,
}
