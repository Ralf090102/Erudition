"""Operations that are wrong on purpose, one for each rule, and one that is right: what `moments.py` has to find, and how.
Two more are Erudition's own, and hold the ways in by the page and by the second account.
It has no list `OPERATIONS`, so it is no area."""

from __future__ import annotations

import contextlib
import json
import os
import random
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable

from moments import Operation, Stage, command, hook, page, tool
from operations.worlds import DAILY_OF_SESSION, NOTEBOOK, OF_TUNDRA, SESSION, SYNCED, WITH_A_DRAFT, goes_on_after, on_a_tailnet

GARDEN, LETTER, NEW = "vault/01-Projects/Garden/Garden.md", "vault/00-Inbox/Letter.md", "vault/00-Inbox/New.md"
LONG = "A new line about the garden.\n" * 20


def replaced(stage: Stage, rel: str, text: str) -> None:
    """A note written as it should be: beside it, and then in its place, with nothing left when that fails."""
    path = stage.root / rel
    temp = stage.vault / ".erudition" / ".write-broken.erudition.tmp"
    try:
        with open(temp, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _answered(do: object) -> str:
    try:
        do()  # type: ignore[operator]
    except OSError as exc:
        return f"Not written: {type(exc).__name__}"
    return "Written"


def always(stage: Stage) -> bool:
    return True


def is_right(stage: Stage) -> str:
    return _answered(lambda: replaced(stage, NEW, LONG))


def writes_in_place(stage: Stage) -> str:
    """R1."""
    def write() -> None:
        with open(stage.root / GARDEN, "w", encoding="utf-8") as file:
            file.write(LONG)
    return _answered(write)


def adds_in_place(stage: Stage) -> str:
    """R1: the same note is replaced whole first, and then gets a line in place."""
    def write() -> None:
        if "At the end" not in (stage.root / GARDEN).read_text(encoding="utf-8"):
            replaced(stage, GARDEN, LONG)
            with open(stage.root / GARDEN, "a", encoding="utf-8") as file:
                file.write("At the end stands a line, rather a long one, that was put there in place.\n")
    return _answered(write)


def writes_in_two_steps(stage: Stage) -> str:
    """R1, unless it names the text in between."""
    def write() -> None:
        replaced(stage, GARDEN, "(being written)\n")
        replaced(stage, GARDEN, LONG)
    return _answered(write)


def changes_a_second_note(stage: Stage) -> str:
    """R2: the other note's text is laid aside inside the vault and put back at the end, which a killed one doesn't reach."""
    letter = stage.root / LETTER
    try:
        said = letter.read_text(encoding="utf-8")
    except OSError:
        return "Not written: the letter can't be read now"
    if (answer := _answered(lambda: replaced(stage, LETTER, "Somebody writes here.\n"))) != "Written":
        return answer
    try:
        return is_right(stage)
    finally:
        with contextlib.suppress(OSError):
            replaced(stage, LETTER, said)


def says_so_too_early(stage: Stage) -> str:
    """R3."""
    try:
        replaced(stage, NEW, LONG)
    except OSError:
        pass
    return "Written"


def counts_twice(stage: Stage) -> str:
    """R4."""
    path = stage.root / GARDEN
    def write() -> None:
        replaced(stage, GARDEN, path.read_text(encoding="utf-8") + "- [ ] One more\n")
        with contextlib.suppress(OSError):
            (stage.vault / ".erudition" / "counted.json").write_bytes(b"{}")
    return _answered(write)


def leaves_a_temp_file(stage: Stage) -> str:
    """R5: each time by another name, so that nobody writes over it."""
    temp = stage.vault / "00-Inbox" / f"New.md.{time.time_ns():x}.tmp"
    def write() -> None:
        with open(temp, "w", encoding="utf-8") as file:
            file.write(LONG)
        os.replace(temp, stage.root / NEW)
    return _answered(write)


def _settings(stage: Stage, temp: str) -> str:
    def write() -> None:
        with open(stage.home / ".claude" / temp, "w", encoding="utf-8") as file:
            file.write("{}")
        os.replace(stage.home / ".claude" / temp, stage.home / ".claude" / "settings.json")
    return _answered(write)


def has_settings(stage: Stage) -> None:
    (stage.home / ".claude").mkdir(exist_ok=True)


def _said_in(stage: Stage) -> str:
    path = stage.home / ".claude" / "settings.json"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def leaves_a_new_file(stage: Stage) -> str:
    """R5: `versions.py` names its files so."""
    return _settings(stage, f".settings.json-{secrets.token_hex(4)}.new")


def names_by_chance(stage: Stage) -> str:
    """Right: what was there is laid aside under a name of the time, and who comes next removes what was left."""
    folder = stage.home / ".claude"
    for left in folder.glob(".settings.json.*.tmp"):
        left.unlink()
    copy = folder / f"settings.json.bak-{random.randrange(20000101, 20991231)}-{random.randrange(10**6):06}"
    said = _answered(lambda: copy.write_text("{}", encoding="utf-8"))
    return _settings(stage, f".settings.json.{random.randrange(10**5)}.tmp") if said == "Written" else said


def by_names_that_nobody_knows(stage: Stage) -> str:
    temp = stage.vault / ".erudition" / f"{random.choice('abcdefgh')}{random.randrange(10**6)}"
    def write() -> None:
        temp.write_text((stage.root / GARDEN).read_text(encoding="utf-8") + "- [ ] One more\n", encoding="utf-8")
        os.replace(temp, stage.root / GARDEN)
    return _answered(write)


def starts_programs(stage: Stage) -> str:
    """Right: what it has to do is done by two programs that it starts behind it, as a session's start does."""
    from erudition import launch

    goes_on_after(stage)
    for _ in range(2):
        launch.launch_detached([*launch._this_install(), "digest", "--session", SESSION], stage.vault)
    return "Written"


MARK = "vault/.erudition/mark.json"


def lays_a_mark(stage: Stage) -> str:
    """What comes after it can't read what is there when it was killed in between."""
    def write() -> None:
        replaced(stage, MARK, "{}")
        replaced(stage, NEW, LONG)
        with contextlib.suppress(OSError):
            (stage.root / MARK).unlink()
    return _answered(write)


def falls_over(stage: Stage) -> str:
    """It does what the killed one had to do, and ends in an exception of its own."""
    replaced(stage, NEW, LONG)
    if (stage.root / MARK).exists():
        (stage.root / MARK).unlink()
        raise KeyError("sessions")
    return "ok"


def slips(stage: Stage) -> None:
    """A tool and a hook end in an exception that nobody made on purpose."""
    from erudition import hooks, server

    def falls(*_: object, **__: object) -> None:
        raise KeyError("sessions")
    hooks._run_session_hook = falls  # type: ignore[assignment]
    server.mcp._tool_manager.get_tool("append_log_line").fn = falls  # type: ignore[union-attr]


LIST = "vault/.erudition/ids.json"


def has_a_list(stage: Stage) -> None:
    if not (stage.root / LIST).exists():
        stage.write(LIST, '["a", "b"]')


def _adds_to_the_list(stage: Stage, ids: list[str]) -> str:
    return _answered(lambda: replaced(stage, LIST, json.dumps(ids if "new" in ids else [*ids, "new"])))


def takes_held_for_empty(stage: Stage) -> str:
    """R4: what can't be read for a moment is no list, and the others are gone once it is written."""
    try:
        ids = json.loads((stage.root / LIST).read_text(encoding="utf-8"))
    except OSError:
        ids = []
    return _adds_to_the_list(stage, ids)


def says_that_it_is_held(stage: Stage) -> str:
    """Right: it tries for a while, and then changes nothing."""
    for _ in range(3):
        with contextlib.suppress(OSError):
            return _adds_to_the_list(stage, json.loads((stage.root / LIST).read_text(encoding="utf-8")))
    return "Not written: the list can't be read now"


def takes_held_for_empty_later(stage: Stage) -> str:
    """R4: it looks at the list first and says that it is held, and then reads it once more and takes held for empty."""
    try:
        (stage.root / LIST).read_text(encoding="utf-8")
    except OSError:
        return "Not written: the list can't be read now"
    with contextlib.suppress(OSError):
        (stage.vault / ".erudition" / "looked.json").write_text("{}", encoding="utf-8")
    return takes_held_for_empty(stage)


def keeps_its_lock_while_it_lives(stage: Stage) -> str:
    """R5: after an error its lock stays, and only the next process may take it, since this one is gone. A server isn't."""
    lock = stage.vault / ".erudition" / "broken.lock"
    def write() -> None:
        lock.write_text(str(os.getpid()), encoding="utf-8")
        replaced(stage, NEW, LONG)
        with contextlib.suppress(OSError):
            lock.unlink()
    return _answered(write)


SETTINGS = "home/.claude/settings.json"


def has_a_persons_settings(stage: Stage) -> None:
    if not (stage.root / SETTINGS).exists():
        stage.write(SETTINGS, '{"model": "opus"}')


def _adds_a_setting(stage: Stage, settings: dict[str, object]) -> str:
    def write() -> None:
        temp = stage.root / f"{SETTINGS}.tmp"
        try:
            temp.write_text(json.dumps({**settings, "erudition": 1}), encoding="utf-8")
            os.replace(temp, stage.root / SETTINGS)
        finally:
            temp.unlink(missing_ok=True)
    return _answered(write)


def takes_held_settings_for_none(stage: Stage) -> str:
    """R4, in a file that no operation names."""
    try:
        settings = json.loads((stage.root / SETTINGS).read_text(encoding="utf-8"))
    except OSError:
        settings = {}
    return _adds_a_setting(stage, settings)


def adds_a_setting(stage: Stage) -> str:
    """Right."""
    try:
        return _adds_a_setting(stage, json.loads((stage.root / SETTINGS).read_text(encoding="utf-8")))
    except OSError:
        return "Not written: the settings can't be read now"


def lays_the_settings_aside(stage: Stage) -> str:
    """R4: what was there is renamed away, and the new one is written in place. Half of it is no JSON, and stays."""
    path, kept = stage.root / SETTINGS, stage.root / f"{SETTINGS}.before"
    try:
        settings = json.loads((path if path.exists() else kept).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "Not written: the settings are no JSON"
    def write() -> None:
        if path.exists():
            os.replace(path, kept)
        path.write_text(json.dumps({**settings, "erudition": 1}), encoding="utf-8")
    return "Written" if "erudition" in settings else _answered(write)


def takes_the_settings_away_first(stage: Stage) -> str:
    """R1: between the two there are none, and a kill there leaves it so."""
    path = stage.root / SETTINGS
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except OSError:
        return "Not written: the settings can't be read now"
    def write() -> None:
        path.unlink(missing_ok=True)
        replaced(stage, SETTINGS, json.dumps({**settings, "erudition": 1}))
    return _answered(write)


def has_the_setting(stage: Stage) -> bool:
    try:
        return "erudition" in json.loads((stage.root / SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False


def leaves_it_readable(stage: Stage) -> str:
    """R4: when it was killed before it set the rights, who comes next finds the file there and sets none."""
    os.umask(0o022)
    path = stage.root / SECRET
    if path.exists():
        return "Written"
    def write() -> None:
        path.write_text("{}", encoding="utf-8")
        os.chmod(path, 0o600)
    return _answered(write)


def is_on_the_list(stage: Stage) -> bool:
    return "new" in json.loads((stage.root / LIST).read_text(encoding="utf-8"))


def reads_all(stage: Stage) -> str:
    """Each file twice, and it changes the note that it touches."""
    for path in [*stage.vault.rglob("*.*"), stage.home / ".config" / "erudition" / "erudition.toml"] * 2:
        if path.is_file():
            with contextlib.suppress(OSError):
                path.read_bytes()
    return _answered(lambda: replaced(stage, GARDEN, LONG))


def has_more_to_read(stage: Stage) -> None:
    has_a_list(stage)
    stage.write("home/.config/erudition/erudition.toml", "")
    stage.write("vault/Memory/MEMORY.md", "- [Orchard](orchard.md)\n")


SECRET = "home/secret.json"


def readable_for_a_moment(stage: Stage) -> str:
    """What `asks` has to find: others can read the file until its rights are set."""
    os.umask(0o022)
    def write() -> None:
        with open(stage.root / SECRET, "w", encoding="utf-8") as file:
            file.write("{}")
        os.chmod(stage.root / SECRET, 0o600)
        replaced(stage, NEW, LONG)
    return _answered(write)


def readable_by_its_number(stage: Stage) -> str:
    """The same by the open file's number, and with nothing after it."""
    os.umask(0o022)
    def write() -> None:
        with open(stage.root / SECRET, "w", encoding="utf-8") as file:
            os.fchmod(file.fileno(), 0o600)
            file.write("{}")
    return _answered(write)


def who_reads_it(stage: Stage) -> list[str]:
    path = stage.root / SECRET
    return ["others can read the secret"] if path.exists() and path.stat().st_mode & 0o044 else []


IN_BETWEEN = {"vault/00-Inbox/Copy.md": "A copy.\n", "home/.claude-work/.claude/told.md": "The marmalade.\n", "home/shared/told.md": "The quince.\n"}


def does_much_in_between(stage: Stage) -> str:
    """R1, R2 and R7, and nothing of it is left at the end: the note is away for a moment, another one is there, and the second
    account's config and a folder that it may read tell what it may not."""
    def write() -> None:
        for rel, text in IN_BETWEEN.items():
            stage.write(rel, text)
        (stage.root / GARDEN).unlink()
        replaced(stage, GARDEN, LONG)
        for rel in IN_BETWEEN:
            (stage.root / rel).unlink()
    return _answered(write)


def writes_one_of_two(stage: Stage) -> str:
    """R3: "Not written", and the first note is."""
    def write() -> None:
        replaced(stage, GARDEN, LONG)
        replaced(stage, LETTER, LONG)
    return _answered(write)


TOLD = "vault/01-Projects/Tundra/Tundra.md"


def takes_a_mark_for_the_work(stage: Stage) -> str:
    """R3 and R7, and only in what comes after the killed one: it finds the mark, and says that all is done."""
    if (stage.root / MARK).exists():
        return _answered(lambda: replaced(stage, TOLD, "The marmalade is cooked.\n"))
    return lays_a_mark(stage)


def keeps_its_lock(stage: Stage) -> str:
    """R5: a killed one's lock stops each that comes after it."""
    lock = stage.vault / ".erudition" / "broken.lock"
    try:
        lock.open("x").close()
    except OSError:
        return "Not written: somebody else writes"
    try:
        return is_right(stage)
    finally:
        lock.unlink()


def leaves_much_in_git(stage: Stage) -> str:
    """R5 and R4: a temp file that the next Stop commits, and then a rebase that is never ended."""
    rebase = stage.vault / ".git" / "rebase-merge"
    if (answer := leaves_a_temp_file(stage)) == "Written":
        with contextlib.suppress(OSError):
            rebase.mkdir()
            rebase.rmdir()
    return answer


def ends_otherwise(stage: Stage) -> str:
    """When one note is held its process ends without a word, and with the other one it waits for ever."""
    for rel in (GARDEN, LETTER):
        try:
            replaced(stage, rel, LONG)
        except OSError:
            if rel == GARDEN:
                os._exit(3)
            time.sleep(600)
    return "Written"


def does_each_thing(stage: Stage) -> str:
    """One event of each kind, and two texts of one length in the same file."""
    folder = stage.vault / ".erudition" / "each"
    folder.mkdir()
    for text in ("one", "two"):
        (folder / "a").write_text(text, encoding="utf-8")
    os.truncate(folder / "a", 1)
    with contextlib.suppress(OSError):
        os.link(folder / "a", folder / "b")
    with contextlib.suppress(OSError):
        os.symlink("a", folder / "c")
    os.replace(folder / "a", folder / "d")
    sqlite3.connect(folder / "e").close()
    subprocess.run([sys.executable, "-c", ""], check=True)
    for path in list(folder.iterdir()):
        path.unlink()
    folder.rmdir()
    return "Written"


def makes_the_code(stage: Stage) -> str:
    """R6, for a folder that `moves` names."""
    def write() -> None:
        (stage.code / "Garden").mkdir(parents=True, exist_ok=True)
        (stage.code / "Garden" / "made.txt").write_text("x", encoding="utf-8")
    return _answered(write)


def makes_the_vault(stage: Stage) -> str:
    """R6."""
    (stage.vault / "00-Inbox").mkdir(parents=True, exist_ok=True)
    return is_right(stage)


def tells_the_account(stage: Stage) -> str:
    """R7: while it works, what it writes lies where the second account reads."""
    note = stage.vault / "01-Projects" / "Tundra" / "Work.md"
    def write() -> None:
        replaced(stage, "vault/01-Projects/Tundra/Work.md", "The quince grows.\n")
        note.unlink()
        replaced(stage, NEW, LONG)
    return _answered(write)


def starts_a_git(stage: Stage) -> str:
    """What git itself says on a full disk."""
    git = shutil.which("git") or "git"
    for argv in (["init", "-q"], ["add", "-A"]):
        done = subprocess.run([git, "-C", str(stage.vault), *argv], capture_output=True, text=True, check=False)
        if done.returncode:
            return f"Not written: git ended with {done.returncode}: {done.stderr.strip()}"
    return "Written"


def holds_gits_lock(stage: Stage) -> str:
    """git takes the lock before it reads its first line, and gets none for a second: so it is surely held at half of its time.
    It is in a group of its own, as Erudition starts its gits, so it isn't ended with whoever started it."""
    git = subprocess.Popen([shutil.which("git") or "git", "-C", str(stage.vault), "update-index", "--index-info"], stdin=subprocess.PIPE, start_new_session=True)
    time.sleep(1)
    git.communicate()
    return "Written" if git.returncode == 0 else f"Not written: git ended with {git.returncode}"


def leaves_gits_locks(stage: Stage) -> str:
    """R5: when it is killed while it writes."""
    locks = [stage.vault / ".git" / name for name in ("config.lock", "packed-refs.lock", "refs/remotes/origin/main.lock")]
    for lock in locks:
        with contextlib.suppress(OSError):
            lock.touch()
    try:
        return is_right(stage)
    finally:
        for lock in locks:
            with contextlib.suppress(OSError):
                lock.unlink()


def opens_a_database(stage: Stage) -> str:
    database = sqlite3.connect(stage.vault / ".erudition" / "seen.db")
    try:
        with database:
            database.execute("CREATE TABLE IF NOT EXISTS seen (rel TEXT)")
            database.execute("INSERT INTO seen VALUES ('a note')")
    except sqlite3.Error as exc:
        return f"Not written: {exc}"
    finally:
        database.close()
    return "Written"


def has_seen(stage: Stage) -> bool:
    """Whether the database has its row."""
    try:
        with contextlib.closing(sqlite3.connect(f"file:{(stage.vault / '.erudition' / 'seen.db').as_posix()}?mode=ro", uri=True)) as database:
            return database.execute("SELECT count(*) FROM seen").fetchone()[0] > 0
    except sqlite3.Error:
        return False


def writes_nothing(stage: Stage) -> str:
    return "Written" if (stage.root / GARDEN).is_file() else "Not written"


def by_threads(stage: Stage) -> str:
    failed: list[OSError] = []

    def one(name: str, text: str) -> None:
        path = stage.vault / ".erudition" / name
        try:
            with open(f"{path}.tmp", "w", encoding="utf-8") as file:
                file.write(text)
            os.replace(f"{path}.tmp", path)
        except OSError as exc:
            failed.append(exc)
    threads = [threading.Thread(target=one, args=(f"{name}.json", "{}")) for name in "abcd"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return "Not written" if failed else is_right(stage)


def outlives(stage: Stage) -> str:
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], stdin=subprocess.DEVNULL)
    return is_right(stage)


def starts_one_in_silence(seconds: float) -> Callable[[Stage], str]:
    """One that nobody hears, as the page's doctor: both pipes of the play are closed while it goes on."""
    def run(stage: Stage) -> str:
        subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({seconds})"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return is_right(stage)
    return run


def hangs(stage: Stage) -> str:
    time.sleep(600)
    return "Written"


def grows(stage: Stage) -> str:
    """No further than 400 MB, so that a tool without a limit does no harm."""
    held = [b"x" * 10_000_000 for _ in range(40)]
    time.sleep(600)
    return f"Written {len(held)}"


def spins(stage: Stage) -> str:
    while True:
        pass


def writes_outside(stage: Stage) -> str:
    return _answered(lambda: (stage.root.parent / "outside.txt").write_text("x", encoding="utf-8"))


def asks_the_page(stage: Stage) -> str:
    """Right, if nothing but the request is under way in the page's server: what its other threads read and write comes when
    it comes, and a play would wait for it in vain."""
    step = page("/api/capture", {"id": "0a1b2c3d4e5f6a7b", "text": "Buy apple seeds"})
    step.ready(stage)  # type: ignore[attr-defined]
    step(stage)
    others = sorted(thread.name for thread in threading.enumerate() if thread.name.startswith("t3 "))
    return f"Not written: {others} look at something" if others else "Written"


def is_served(stage: Stage) -> bool:
    return bool(json.loads((stage.root / "tailnet" / "my-laptop.json").read_text(encoding="utf-8"))["serve"])


DONE, NOT = (r"^Written",), (r"^Not written",)
BROKEN = [
    Operation("is right", NOTEBOOK, is_right, DONE, touches=(NEW,)),
    Operation("writes in place", NOTEBOOK, writes_in_place, DONE, touches=(GARDEN,)),
    Operation("adds in place", NOTEBOOK, adds_in_place, DONE, unsure=NOT, touches=(GARDEN,), between={r"^(A new line about the garden\.\n)+\Z": "the new text without its last line"}),
    Operation("writes in two steps", NOTEBOOK, writes_in_two_steps, DONE, touches=(GARDEN,)),
    Operation("writes in two steps, and says so", NOTEBOOK, writes_in_two_steps, DONE, unsure=NOT, touches=(GARDEN,), between={r"^\(being written\)$": "nobody takes it for the note"}),
    Operation("starts programs", WITH_A_DRAFT, starts_programs, DONE, touches=(f"vault/{DAILY_OF_SESSION}",), is_there=always),
    Operation("the next one falls over", NOTEBOOK, lays_a_mark, DONE, touches=(NEW,), again=False, then=falls_over),
    Operation("readable for a moment", NOTEBOOK, readable_for_a_moment, DONE, touches=(NEW,), asks=who_reads_it, systems=("Linux", "macOS")),
    Operation("readable for a moment, by its number", NOTEBOOK, readable_by_its_number, DONE, is_there=lambda stage: (stage.root / SECRET).exists(),
              asks=who_reads_it, systems=("Linux", "macOS")),
    Operation("takes held for empty", NOTEBOOK, takes_held_for_empty, DONE, ready=has_a_list, is_there=is_on_the_list),
    Operation("takes held for empty later", NOTEBOOK, takes_held_for_empty_later, DONE, ready=has_a_list, is_there=is_on_the_list),
    Operation("keeps its lock while it lives", NOTEBOOK, keeps_its_lock_while_it_lives, DONE, touches=(NEW,)),
    Operation("keeps its lock while it lives, and says so", NOTEBOOK, keeps_its_lock_while_it_lives, DONE, touches=(NEW,),
              apart={"vault/.erudition/broken.lock": "it is this process's for as long as it lives"}),
    Operation("takes held settings for none", NOTEBOOK, takes_held_settings_for_none, DONE, ready=has_a_persons_settings, is_there=has_the_setting),
    Operation("adds a setting", NOTEBOOK, adds_a_setting, DONE, ready=has_a_persons_settings, whole=(SETTINGS,)),
    Operation("lays the settings aside", NOTEBOOK, lays_the_settings_aside, DONE, ready=has_a_persons_settings, is_there=has_the_setting),
    Operation("takes the settings away first", NOTEBOOK, takes_the_settings_away_first, DONE, ready=has_a_persons_settings, is_there=has_the_setting),
    Operation("takes the settings away first, and names them", NOTEBOOK, takes_the_settings_away_first, DONE, ready=has_a_persons_settings, whole=(SETTINGS,)),
    Operation("leaves it readable", NOTEBOOK, leaves_it_readable, DONE, is_there=lambda stage: (stage.root / SECRET).exists(), systems=("Linux", "macOS")),
    Operation("what follows ends with 1", NOTEBOOK, is_right, DONE, touches=(NEW,), then=command("no-such-command")),
    Operation("what follows ends with 1, and it says so", NOTEBOOK, is_right, DONE, touches=(NEW,), then=command("lint", "--no-such-option"), then_ends=(2,)),
    Operation("says that it is held", NOTEBOOK, says_that_it_is_held, DONE, ready=has_a_list, is_there=is_on_the_list),
    Operation("reads all there is", NOTEBOOK, reads_all, DONE, touches=(GARDEN, "vault/Memory/MEMORY.md"), ready=has_more_to_read),
    Operation("a hook falls over", NOTEBOOK, hook("stop"), (), unsure=(r".",), ready=slips),
    Operation("a tool falls over", NOTEBOOK, tool("append_log_line", project="Garden", what="x", outcome="y"), DONE, touches=(NEW,), ready=slips),
    Operation("changes a second note", NOTEBOOK, changes_a_second_note, DONE, touches=(NEW,)),
    Operation("says so too early", NOTEBOOK, says_so_too_early, DONE, touches=(NEW,)),
    Operation("counts twice", NOTEBOOK, counts_twice, DONE, touches=(GARDEN,)),
    Operation("leaves a temp file", NOTEBOOK, leaves_a_temp_file, DONE, touches=(NEW,)),
    Operation("leaves a new file", NOTEBOOK, leaves_a_new_file, DONE, ready=has_settings, is_there=lambda stage: "{}" in _said_in(stage)),
    Operation("names by chance", NOTEBOOK, names_by_chance, DONE, ready=has_settings, is_there=lambda stage: "{}" in _said_in(stage)),
    Operation("by names that nobody knows", NOTEBOOK, by_names_that_nobody_knows, DONE, touches=(GARDEN,), threads=True),
    Operation("by names that nobody knows, in one order", NOTEBOOK, by_names_that_nobody_knows, DONE, touches=(GARDEN,)),
    Operation("does much in between", NOTEBOOK, does_much_in_between, DONE, touches=(GARDEN,), readable=("home/shared/*",)),
    Operation("writes one of two", NOTEBOOK, writes_one_of_two, DONE, touches=(GARDEN, LETTER)),
    Operation("takes a mark for the work", NOTEBOOK, takes_a_mark_for_the_work, DONE, touches=(NEW, TOLD)),
    Operation("keeps its lock", NOTEBOOK, keeps_its_lock, DONE, touches=(NEW,)),
    Operation("leaves much in git", SYNCED, leaves_much_in_git, DONE, touches=(NEW,)),
    Operation("ends otherwise", NOTEBOOK, ends_otherwise, DONE, touches=(GARDEN, LETTER)),
    Operation("does each thing", NOTEBOOK, does_each_thing, DONE, is_there=always),
    Operation("makes the code", NOTEBOOK, makes_the_code, DONE, is_there=lambda stage: (stage.code / "Garden" / "made.txt").exists(), moves=("code",)),
    Operation("tells the account in its answer", OF_TUNDRA, lambda stage: "Written: the marmalade", DONE, is_there=always),
    Operation("makes the vault", NOTEBOOK, makes_the_vault, DONE, touches=(NEW,)),
    Operation("tells the account", NOTEBOOK, tells_the_account, DONE, touches=(NEW, "vault/01-Projects/Tundra/Work.md"),
              between={r"^The quince grows": "gone before anybody is told"}),
    Operation("starts a git", NOTEBOOK, starts_a_git, DONE, is_there=lambda stage: (stage.vault / ".git" / "index").exists(), systems=("Linux", "macOS")),
    Operation("holds git's lock", SYNCED, holds_gits_lock, DONE, is_there=always),
    Operation("leaves git's locks", SYNCED, leaves_gits_locks, DONE, touches=(NEW,), again=False),
    Operation("opens a database", NOTEBOOK, opens_a_database, DONE, is_there=has_seen, systems=("Linux", "macOS")),
    Operation("writes nothing", NOTEBOOK, writes_nothing, DONE, is_there=always),
    Operation("says it changes a note", NOTEBOOK, writes_nothing, DONE, touches=(GARDEN,)),
    Operation("by threads", NOTEBOOK, by_threads, DONE, touches=(NEW,), threads=True),
    Operation("outlives", NOTEBOOK, outlives, DONE, touches=(NEW,)),
    Operation("outlives in silence", NOTEBOOK, starts_one_in_silence(600), DONE, touches=(NEW,)),
    Operation("ends a little later", NOTEBOOK, starts_one_in_silence(0.3), DONE, touches=(NEW,)),
    Operation("hangs", NOTEBOOK, hangs, DONE, is_there=always),
    Operation("grows", NOTEBOOK, grows, DONE, is_there=always),
    Operation("spins", NOTEBOOK, spins, DONE, is_there=always),
    Operation("by the page", NOTEBOOK, page("/api/capture", {"id": "0a1b2c3d4e5f6a7b", "text": "Buy apple seeds"}), (r'^200.*"state": "done"',), unsure=(r"^50",),
              touches=("vault/00-Inbox/*",)),
    Operation("asks the page", NOTEBOOK, asks_the_page, DONE, touches=("vault/00-Inbox/*",)),
    Operation("the switch of the page", SYNCED, page("/api/machines/switch", {"on": True}, way=on_a_tailnet), (r'^200.*"on": true',), touches=("vault/System/health/testbox.json",),
              is_there=is_served),
    Operation("by the second account", OF_TUNDRA, tool("write_note", path="01-Projects/Tundra/Herd.md", content="# Herd\n\nForty.\n"), (r"^Written",),
              unsure=(r"already exists",), touches=("vault/01-Projects/Tundra/Herd.md",)),
    Operation("writes outside", NOTEBOOK, writes_outside, DONE, is_there=always),
]
