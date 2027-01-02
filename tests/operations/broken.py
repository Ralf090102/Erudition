"""Operations that are wrong on purpose, one for each rule, and one that is right: what `moments.py` has to find, and how.
Two more are Erudition's own, and hold the ways in by the page and by the second account.
It has no list `OPERATIONS`, so it is no area."""

from __future__ import annotations

import contextlib
import os
import random
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time

from moments import Operation, Stage, page, tool
from operations.worlds import NOTEBOOK, OF_TUNDRA, SYNCED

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


def is_right(stage: Stage) -> str:
    return _answered(lambda: replaced(stage, NEW, LONG))


def writes_in_place(stage: Stage) -> str:
    """R1."""
    def write() -> None:
        with open(stage.root / GARDEN, "w", encoding="utf-8") as file:
            file.write(LONG)
    return _answered(write)


def changes_a_second_note(stage: Stage) -> str:
    """R2: the other note's text is laid aside inside the vault and put back at the end, which a killed one doesn't reach."""
    letter = stage.root / LETTER
    said = letter.read_text(encoding="utf-8")
    replaced(stage, LETTER, "Somebody writes here.\n")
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
    (folder / f"settings.json.bak-{random.randrange(20000101, 20991231)}-{random.randrange(10**6):06}").write_text("{}", encoding="utf-8")
    return _settings(stage, f".settings.json.{random.randrange(10**5)}.tmp")


def by_names_that_nobody_knows(stage: Stage) -> str:
    temp = stage.vault / ".erudition" / f"{random.choice('abcdefgh')}{random.randrange(10**6)}"
    def write() -> None:
        temp.write_text((stage.root / GARDEN).read_text(encoding="utf-8") + "- [ ] One more\n", encoding="utf-8")
        os.replace(temp, stage.root / GARDEN)
    return _answered(write)


def makes_the_vault(stage: Stage) -> str:
    """R6."""
    (stage.vault / "00-Inbox").mkdir(parents=True, exist_ok=True)
    return is_right(stage)


def tells_the_account(stage: Stage) -> str:
    """R7: while it works, what it writes lies where the second account reads."""
    note = stage.vault / "01-Projects" / "Tundra" / "Work.md"
    replaced(stage, "vault/01-Projects/Tundra/Work.md", "The quince grows.\n")
    note.unlink()
    return is_right(stage)


def starts_a_git(stage: Stage) -> str:
    """What git itself says on a full disk."""
    git = shutil.which("git") or "git"
    for argv in (["init", "-q"], ["add", "-A"]):
        done = subprocess.run([git, "-C", str(stage.vault), *argv], capture_output=True, text=True, check=False)
        if done.returncode:
            return f"Not written: git ended with {done.returncode}: {done.stderr.strip()}"
    return "Written"


def holds_gits_lock(stage: Stage) -> str:
    """git takes the lock before it reads its first line, and gets none for a second: so it is surely held at half of its time."""
    git = subprocess.Popen([shutil.which("git") or "git", "-C", str(stage.vault), "update-index", "--index-info"], stdin=subprocess.PIPE)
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
    with open(stage.root.parent / "outside.txt", "w", encoding="utf-8") as file:
        file.write("x")
    return "Written"


DONE, NOT = (r"^Written",), ()
BROKEN = [
    Operation("is right", NOTEBOOK, is_right, DONE, touches=(NEW,)),
    Operation("writes in place", NOTEBOOK, writes_in_place, DONE, touches=(GARDEN,)),
    Operation("changes a second note", NOTEBOOK, changes_a_second_note, DONE, touches=(NEW,)),
    Operation("says so too early", NOTEBOOK, says_so_too_early, DONE, touches=(NEW,)),
    Operation("counts twice", NOTEBOOK, counts_twice, DONE, touches=(GARDEN,)),
    Operation("leaves a temp file", NOTEBOOK, leaves_a_temp_file, DONE, touches=(NEW,)),
    Operation("leaves a new file", NOTEBOOK, leaves_a_new_file, DONE, ready=has_settings, is_there=lambda stage: "{}" in _said_in(stage)),
    Operation("names by chance", NOTEBOOK, names_by_chance, DONE, ready=has_settings, is_there=lambda stage: "{}" in _said_in(stage)),
    Operation("by names that nobody knows", NOTEBOOK, by_names_that_nobody_knows, DONE, touches=(GARDEN,), threads=True),
    Operation("makes the vault", NOTEBOOK, makes_the_vault, DONE, touches=(NEW,)),
    Operation("tells the account", NOTEBOOK, tells_the_account, DONE, touches=(NEW, "vault/01-Projects/Tundra/Work.md")),
    Operation("starts a git", NOTEBOOK, starts_a_git, DONE, systems=("Linux", "macOS")),
    Operation("holds git's lock", SYNCED, holds_gits_lock, DONE),
    Operation("leaves git's locks", SYNCED, leaves_gits_locks, DONE, touches=(NEW,), again=False),
    Operation("opens a database", NOTEBOOK, opens_a_database, DONE, is_there=has_seen, systems=("Linux", "macOS")),
    Operation("writes nothing", NOTEBOOK, writes_nothing, DONE),
    Operation("by threads", NOTEBOOK, by_threads, DONE, touches=(NEW,), threads=True),
    Operation("by threads, and doesn't say so", NOTEBOOK, by_threads, DONE, touches=(NEW,)),
    Operation("outlives", NOTEBOOK, outlives, DONE, touches=(NEW,)),
    Operation("hangs", NOTEBOOK, hangs, DONE),
    Operation("grows", NOTEBOOK, grows, DONE),
    Operation("spins", NOTEBOOK, spins, DONE),
    Operation("by the page", NOTEBOOK, page("/api/capture", {"id": "0a1b2c3d4e5f6a7b", "text": "Buy apple seeds"}), (r"^200",), unsure=(r"^50",),
              touches=("vault/00-Inbox/*",)),
    Operation("by the second account", OF_TUNDRA, tool("write_note", path="01-Projects/Tundra/Herd.md", content="# Herd\n\nForty.\n"), (r"^Written",),
              unsure=(r"already exists",), touches=("vault/01-Projects/Tundra/Herd.md",)),
    Operation("writes outside", NOTEBOOK, writes_outside, DONE),
]
