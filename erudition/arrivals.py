"""What came into the vault from the other machines, and what kept it out, for
the sessions that began before (v23 D14).

Whoever merges writes the merge down here (`syncing.merge_fetched`), under the
sync lock; the next message of each session is told of it once, by how far the
count has gone on since that session last looked. What a fetch or a merge
behind a start failed with is kept until the same step works again.

`prompt` loads this at every message, so it loads little itself.
"""

from __future__ import annotations

import contextlib
import json
import secrets
import time
from pathlib import Path

from erudition import access, dailynote
from erudition.records import record

FOLDER = "arrivals"
KEPT_MERGES = 50
READ_WAIT_SECONDS = 0.5
STEPS = ("cut-off", "fetch", "merge")
WISH = "wish-"
SOON = 60.0
"""Within so many seconds a wish for a fetch is served, or its program is gone."""
Mark = tuple[str, int]
"""How far a session has been told: the book that counts, and its count then."""
NOTHING: Mark = ("", 0)
"""Where no merge was ever written down."""


def folder(vault: Path) -> Path:
    return Path(vault) / dailynote.WORKDIR / FOLDER


def wishes(vault: Path) -> set[Path]:
    """The fetches that starts wished for and that aren't done (`catchup`)."""
    return set(folder(vault).glob(f"{WISH}*"))


def _age(wish: Path) -> float | None:
    """None once it is served."""
    try:
        return abs(time.time() - wish.stat().st_mtime)
    except OSError:
        return None


def is_on_its_way(vault: Path) -> bool:
    """Whether a fetch was wished for a moment ago and isn't done."""
    return any(age < SOON for wish in wishes(vault) if (age := _age(wish)) is not None)


def left_undone(vault: Path) -> bool:
    """Whether a wish is so old that the program for it is gone, unless one runs."""
    return any(age >= SOON for wish in wishes(vault) if (age := _age(wish)) is not None)


def _book(vault: Path) -> Path:
    return folder(vault) / "merges.json"


def write_down(vault: Path, before: str, taken: str, commits: int) -> None:
    """One merge: what `taken` had that `before` lacked. Raises OSError. The
    caller holds the sync lock, so nobody else counts meanwhile."""
    book = dailynote.json_to_change(_book(vault))
    readers = _readers(vault, before, taken)
    told = book.get("for")
    counts = {name: _number(count) for name, count in told.items()} if isinstance(told, dict) else {}
    merges = kept if isinstance(kept := book.get("merges"), list) else []
    latest = {"from": before, "to": taken, "commits": commits, "at": int(time.time()), "for": readers}
    dailynote.write_atomic(vault, _book(vault), json.dumps({
        "book": book["book"] if isinstance(book.get("book"), str) else secrets.token_hex(8),
        "commits": _number(book.get("commits")) + commits,
        "for": {**counts, **{name: counts.get(name, 0) + 1 for name in readers}},
        "merges": [*merges, latest][-KEPT_MERGES:],
    }) + "\n", newline="\n")


def _readers(vault: Path, before: str, taken: str) -> list[str]:
    """The accounts for which a note came in that they may read, by the lock
    as it is after the merge."""
    from erudition import git_utils

    lock = access.load_lock(vault)
    if not isinstance(lock, access.AccessTable):
        return []
    views = [access.AccountView(name, lock, vault) for name in lock.accounts if name != access.PERSONAL]
    if not views:
        return []
    changed = git_utils.git_output(vault, "diff", "--name-only", "-z", "--relative", "--no-renames", "--no-ext-diff",
                                   "--diff-filter=d", f"{before}...{taken}")
    if changed is None:
        raise OSError("git can't tell which notes came in")
    notes = [rel for rel in changed.split("\0") if rel.lower().endswith(".md")]
    return [view.account for view in views if any(view.may(rel, "read") for rel in notes)]


def now(vault: Path, account: str | None) -> Mark | None:
    """How far the count is: of commits for the personal account, else of the
    merges that brought a note `account` may read. None while another program
    holds the file: what it counts isn't known then."""
    try:
        book = dailynote.json_to_change(_book(vault), READ_WAIT_SECONDS)
    except OSError:
        return None
    told = book.get("for")
    count = book.get("commits") if account is None else told.get(account) if isinstance(told, dict) else 0
    return (book["book"] if isinstance(book.get("book"), str) else "", _number(count))


def _number(count: object) -> int:
    return count if isinstance(count, int) and not isinstance(count, bool) and count > 0 else 0


def between(seen: Mark, mark: Mark) -> int:
    """How many came from `seen` to `mark`: all that a book counted which was
    begun since, as after its file was lost."""
    return max(mark[1] - seen[1], 0) if seen[0] == mark[0] else mark[1]


def news(count: int, account: str | None, is_first: bool) -> str:
    if account is not None:
        return "Newer notes arrived: read again what you rely on."
    return f"Pulled {count} commit{'s' if count != 1 else ''} into the vault since {'this session began' if is_first else 'your last message'}."


_ABORTED = "and was aborted; resolve by hand"


def in_the_vaults_words(said: str) -> str:
    """What a merge failed with, as a session in the vault is told it. One in
    a repo is told which notes conflict."""
    return f"⚠️ Pull conflicted {_ABORTED}" if said.endswith(_ABORTED) else said.replace("git merge failed", "git pull failed", 1)


@record
class Trouble:
    """What a step failed with, as `git_utils` words it; `id` is another once
    it failed for another reason, or again after it worked.
    `was_told`: by the message of some session. `is_tried_again`: at this
    moment, so nobody knows whether it still fails."""

    step: str
    id: str
    said: str
    was_told: bool
    is_tried_again: bool

    @property
    def in_the_past(self) -> str:
        return f"⚠️ The vault's last fetch failed, and it is being tried again: {self.said.removeprefix('⚠️ git fetch failed: ')}"


def keep(vault: Path, step: str, said: str | None) -> None:
    """`step` failed with `said`, or worked."""
    path = folder(vault) / f"{step}.json"
    with contextlib.suppress(OSError):
        if said is None:
            dailynote.delete(path, READ_WAIT_SECONDS)
        elif dailynote.json_to_change(path, READ_WAIT_SECONDS).get("said") != said:
            dailynote.write_atomic(vault, path, json.dumps({"id": secrets.token_hex(8), "said": said}) + "\n", newline="\n")


def troubles(vault: Path) -> tuple[list[Trouble], bool]:
    """What lasts, and whether that is all of it: a step whose file another
    program holds is left out. All of them together are waited for as long as
    one is."""
    found, is_all, until = [], True, time.monotonic() + READ_WAIT_SECONDS

    def read(name: str) -> dict:
        return dailynote.json_to_change(folder(vault) / f"{name}.json", max(until - time.monotonic(), 0))

    for step in STEPS:
        try:
            held = read(step)
            id, said = held.get("id"), held.get("said")
            if isinstance(id, str) and isinstance(said, str):
                told = read(f"{step}-told").get("id")
                found.append(Trouble(step, id, said, told == id, step == "fetch" and is_on_its_way(vault)))
        except OSError:
            is_all = False
    return found, is_all


def was_told(vault: Path, trouble: Trouble) -> None:
    """A session was told of `trouble`. One of a merge that was cut off is
    over with that: nothing that works later says so."""
    if trouble.step == "cut-off":
        keep(vault, trouble.step, None)
    elif not trouble.was_told:
        with contextlib.suppress(OSError):
            dailynote.write_atomic(vault, folder(vault) / f"{trouble.step}-told.json", json.dumps({"id": trouble.id}) + "\n",
                                   newline="\n")
