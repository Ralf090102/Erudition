"""Two changes of access at once (v21/19), as real processes that meet at a
barrier after both have read and planned: whoever comes second is told, and
nothing that was reported as done is lost. And one that is killed, or can't
write, at any of its writes: the next approval ends where an unbroken run
does."""

from __future__ import annotations

import dataclasses
import itertools
import json
import multiprocessing
import os
import queue
import sys
import time
import types
from collections.abc import Callable
from pathlib import Path

import pytest
from test_access_runs import ACME_OWN, NOW, World, another_table, build, in_pytests_folder

from erudition import access, access_cli, access_plan, dailynote, denyrules, logline
from erudition.manifest import load_manifest

# Real processes and one lock: never two of this group at once under xdist (v12 D8).
pytestmark = pytest.mark.xdist_group("serial-locks")

ROUNDS = 12
PATIENCE = 90
DONE = "done"
MANIFEST_CHANGED = "The manifest changed meanwhile; look again."
LOCK_CHANGED = "The approved access changed meanwhile; look again."
SPAWN = multiprocessing.get_context("spawn")


@pytest.fixture
def world(tmp_path, monkeypatch) -> World:
    built = build(tmp_path, monkeypatch)
    built.approve()
    return built


# Two at once


def _command(world_: World, number: int, *words: str) -> str:
    run = access_cli.run_zone if words[0] == "zone" else access_cli.run_scope
    code = run([word.format(n=number) for word in words[1:]] + ["--vault", str(world_.vault)])
    return DONE if code == 0 else f"exit {code}"


def _apply_a_grant(world_: World, number: int, account: str, zone: str) -> str:
    plan = access_plan.plan_grant(world_.vault, account, zone.format(n=number), ["read"])
    access_plan.apply(plan, approve=True)
    return DONE


def _apply_an_approval(world_: World, _number: int) -> str:
    access_plan.apply(access_plan.plan_approve(world_.vault), approve=True)
    return DONE


def _a_zone_more(world_: World, number: int) -> None:
    """A change of the manifest that waits for its approval."""
    world_.manifest.write_bytes(
        world_.manifest.read_bytes() + f'\n[zones."professional/more{number}"]\nnotes = ["more/{number}"]\n'.encode())


Work = tuple[Callable[..., str], tuple[str, ...]]


def _rounds(world_: World, side: int, work: Work, before: Callable[[World, int], None] | None, barrier, results) -> None:
    """In a process of its own: `work` once a round. Its first write waits
    until the other process is as far, or has given up."""
    in_pytests_folder(world_.vault)
    sys.stdin = open(os.devnull, encoding="utf-8")
    met = False

    def together(write):
        def after_both_planned(*args, **kwargs):
            nonlocal met
            if not met:
                met = True
                barrier.wait(PATIENCE)
            return write(*args, **kwargs)

        return after_both_planned

    access_plan.apply, access_plan.write_manifest = together(access_plan.apply), together(access_plan.write_manifest)
    does, words = work
    for number in range(ROUNDS):
        try:
            barrier.wait(PATIENCE)
            if before and side == 0:
                before(world_, number)
            barrier.wait(PATIENCE)
            met = False
            said = does(world_, number, *words)
        except access_plan.Changed as exc:
            said = str(exc)
        except BaseException as exc:  # noqa: BLE001
            said = f"{type(exc).__name__}: {exc}"
        results.put((side, number, said))


def _together(world_: World, *works: Work, before: Callable[[World, int], None] | None = None) -> list[tuple[str, str]]:
    """What the two processes said, round by round."""
    barrier, results = SPAWN.Barrier(2), SPAWN.Queue()
    processes = [SPAWN.Process(target=_rounds, args=(world_, side, work, before, barrier, results), daemon=True)
                 for side, work in enumerate(works)]
    for process in processes:
        process.start()
    said: dict[tuple[int, int], str] = {}
    try:
        for _ in range(ROUNDS * 2):
            side, number, words = results.get(timeout=PATIENCE * 2)
            said[side, number] = words
    except queue.Empty:
        pytest.fail(f"no answer within {PATIENCE * 2} s; so far {said}")
    finally:
        for process in processes:
            process.join(timeout=10)
            if process.is_alive():
                process.kill()
                process.join()
    return [(said[0, number], said[1, number]) for number in range(ROUNDS)]


def _zones(world_: World) -> None:
    """A zone of its own for every round of every process, none granted yet."""
    text = world_.manifest.read_text(encoding="utf-8")
    for side in ("left", "right"):
        for number in range(ROUNDS):
            text += f'\n[zones."professional/{side}{number}"]\nnotes = ["{side}/{number}"]\n'
    world_.manifest.write_bytes(text.encode("utf-8"))


def _granted(world_: World, account: str) -> set[str]:
    return {grant.zone for grant in load_manifest(world_.vault).access.accounts[account].grants}


@pytest.mark.parametrize(("left", "right"), [("acme", "acme"), ("acme", "zed")], ids=["one account", "two accounts"])
def test_two_grants_at_once_lose_nothing_unsaid(world, left, right):
    _zones(world)
    said = _together(world, (_command, ("zone", "grant", left, "professional/left{n}", "read")),
                     (_command, ("zone", "grant", right, "professional/right{n}", "read")))
    for number, both in enumerate(said):
        assert sorted(both) == [DONE, "exit 1"], f"round {number}: {both}"
        for account, zone, words in zip((left, right), ("left", "right"), both, strict=True):
            assert (f"professional/{zone}{number}" in _granted(world, account)) is (words == DONE), f"round {number}"


@pytest.mark.parametrize("other", [
    ("zone", "add", "professional/new{n}", "--notes", "New/{n}", "--allow-missing"),
    ("scope", "add", "New{n}"),
], ids=["zone add", "scope add"])
def test_a_grant_and_a_new_zone_at_once_lose_nothing_unsaid(world, other):
    _zones(world)
    said = _together(world, (_command, ("zone", "grant", "acme", "professional/left{n}", "read")), (_command, other))
    zones = load_manifest(world.vault).access.zones
    for number, both in enumerate(said):
        assert sorted(both) == [DONE, "exit 1"], f"round {number}: {both}"
        assert (f"professional/left{number}" in _granted(world, "acme")) is (both[0] == DONE)
        assert (f"professional/new{number}" in zones) is (both[1] == DONE)


@pytest.mark.parametrize("right", ["professional/right{n}", "professional/left{n}"], ids=["two changes", "the same change"])
def test_of_two_applies_at_once_one_wins_and_the_other_is_told(world, right):
    """Each also approves: what is approved in the end is the winners' sum."""
    _zones(world)
    said = _together(world, (_apply_a_grant, ("acme", "professional/left{n}")), (_apply_a_grant, ("acme", right)))
    for number, both in enumerate(said):
        assert sorted(both) == [MANIFEST_CHANGED, DONE], f"round {number}: {both}"
        for zone, words in zip(("professional/left{n}", right), both, strict=True):
            if words == DONE:
                assert zone.format(n=number) in _granted(world, "acme"), f"round {number}"
    assert len(_granted(world, "acme")) == ROUNDS + 1
    assert access.load_lock(world.vault) == load_manifest(world.vault).access


def test_of_two_approvals_at_once_one_wins_and_the_other_is_told(world):
    said = _together(world, (_apply_an_approval, ()), (_apply_an_approval, ()), before=_a_zone_more)
    assert [sorted(both) for both in said] == [[LOCK_CHANGED, DONE]] * ROUNDS
    assert access.load_lock(world.vault) == load_manifest(world.vault).access


# Cut off


def _several(world_: World) -> access_plan.Plan:
    plan = access_plan.plan_grant(world_.vault, "acme", "shared/alpha", ["read"])
    return access_plan.with_offers(plan, plan.offers.offers())


def _approval(world_: World) -> access_plan.Plan:
    return access_plan.plan_approve(world_.vault)


def _garden_taken(world_: World) -> access_plan.Plan:
    return access_plan.plan_revoke(world_.vault, "acme", "shared/garden")


def _another_table(world_: World) -> None:
    world_.approve()
    another_table(world_)


def _a_new_repo(world_: World) -> None:
    world_.approve()
    (world_.home / "Code" / "Diary").mkdir()


def _garden_granted(world_: World) -> None:
    world_.swap(ACME_OWN, ACME_OWN + '  { zone = "shared/garden", allow = ["read", "write"] },\n')
    world_.approve()


@dataclasses.dataclass(frozen=True)
class Scenario:
    """`before` leaves what the plan is made from. `writes` is how many files
    an unbroken apply renames into place: the `.gitignore` of `.erudition/`
    where there is none yet, the manifest, the lock, for each work
    account its settings and the record of its rules (twice when rules are
    added, and once more when that is before the lock), and the one CLAUDE.md
    the vault has a template and a folder for, each only when it changes."""

    before: Callable[[World], None]
    plan: Callable[[World], access_plan.Plan]
    writes: int


TAKES_RULES_AWAY = "rules taken away"
SCENARIOS = {
    TAKES_RULES_AWAY: Scenario(_another_table, _several, 7),
    "a first approval": Scenario(lambda _world: None, _approval, 11),
    "a new personal repo": Scenario(_a_new_repo, _approval, 7),
    "a grant taken away": Scenario(_garden_granted, _garden_taken, 8),
}
BEFORE_IT, AFTER_IT, FAILS = "killed before", "killed after", "an error at"
CUTS = [pytest.param(name, how, at, id=f"{name}, {how} write {at}") for name, scenario in SCENARIOS.items()
        for how in (BEFORE_IT, AFTER_IT, FAILS)[name != TAKES_RULES_AWAY:] for at in range(1, scenario.writes + 1)]
"""A kill before a write leaves what an error at it does, and a temp file and
the vault's lock more: once is enough for that."""


def _dying(world_: World, name: str, how: str, at: int) -> None:
    """In a process of its own: one apply that ends without a word at its
    `at`-th rename."""
    in_pytests_folder(world_.vault)
    replace, count = os.replace, itertools.count(1)

    def last(source, target) -> None:
        this = next(count) == at
        if this and how == BEFORE_IT:
            os._exit(9)
        replace(source, target)
        if this:
            os._exit(9)

    os.replace = last
    access_plan.apply(SCENARIOS[name].plan(world_), approve=True, now=NOW)


def _with_a_full_disk(plan: access_plan.Plan, at: int, monkeypatch) -> access_plan.Outcome | None:
    """`plan` applied while its `at`-th rename fails; None when that is raised."""
    replace, count = os.replace, itertools.count(1)

    def full(source, target) -> None:
        if next(count) == at:
            raise OSError(28, "No space left on device")
        replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", full)
        try:
            return access_plan.apply(plan, approve=True, now=NOW)
        except OSError:
            return None


def _files(world_: World) -> dict[str, bytes]:
    """Without what a killed process leaves for the next one to clear away."""
    left = ("<vault>/.erudition/.write-", "<vault>/.erudition/log.lock")
    return {rel: data for rel, data in world_.tree().items() if not rel.startswith(left)}


def _put_back(world_: World, files: dict[str, bytes]) -> None:
    def path(rel: str) -> Path:
        root, _, inside = rel.partition("/")
        return {"<vault>": world_.vault, "<home>": world_.home}[root] / inside

    for rel in _files(world_).keys() - files.keys():
        path(rel).unlink()
    for rel, data in files.items():
        path(rel).write_bytes(data)
    assert _files(world_) == files


@pytest.mark.parametrize(("name", "how", "at"), CUTS)
def test_cut_off_at_any_write_the_next_approval_finishes(tmp_path, monkeypatch, name, how, at):
    world, scenario = build(tmp_path, monkeypatch), SCENARIOS[name]
    write_lock = access.write_lock
    monkeypatch.setattr(access, "write_lock", lambda vault, table, host=None, now=None: write_lock(vault, table, host, now or NOW))
    scenario.before(world)
    begun = _files(world)
    replace, renames = os.replace, []
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", lambda source, target: (renames.append(Path(target)), replace(source, target)))
        access_plan.apply(scenario.plan(world), approve=True, now=NOW)
    unbroken = _files(world)
    assert len(renames) == scenario.writes, renames
    _put_back(world, begun)

    if how == FAILS:
        outcome = _with_a_full_disk(scenario.plan(world), at, monkeypatch)
        if renames[at - 1] in (world.manifest, world.lock):
            assert outcome is None
        elif world.lock in renames[at:]:
            assert outcome is not None and outcome.failed == ()
        else:
            assert outcome is not None and len(outcome.failed) == 1 and "No space left on device" in outcome.failed[0]
    else:
        process = SPAWN.Process(target=_dying, args=(world, name, how, at), daemon=True)
        process.start()
        process.join(timeout=PATIENCE)
        assert process.exitcode == 9
    _ = load_manifest(world.vault).access

    manifest = "<vault>/System/machines.toml"
    if _files(world)[manifest] != unbroken[manifest]:
        assert _files(world) == begun
        access_plan.apply(scenario.plan(world), approve=True, now=NOW)
    else:
        access_cli.approve(world.vault, yes=True)
    assert _files(world) == unbroken

    if name != TAKES_RULES_AWAY:
        _a_wider_grant_opens_the_repos(world)


class _Cut(BaseException):
    """The end of a process, as far as its files go."""


def _cut_before(at: int, monkeypatch, does: Callable[[], object]) -> bool:
    """`does()`, ended before its `at`-th rename; False when it had fewer."""
    replace, count = os.replace, itertools.count(1)

    def last(source, target) -> None:
        if next(count) == at:
            raise _Cut
        replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", last)
        try:
            does()
        except _Cut:
            return True
    return False


@pytest.mark.parametrize("first", range(1, SCENARIOS["a first approval"].writes + 1))
def test_two_cuts_in_a_row_leave_every_rule_with_its_owner(tmp_path, monkeypatch, first):
    """The first approval, then one that only takes rules away: each is cut
    off at every write it makes. The approval after them finishes both, and
    a repo that is granted later opens."""
    world = build(tmp_path, monkeypatch)
    code = world.home / "Code"
    (code / "Diary").mkdir()
    garden, diary, private = (set(denyrules.path_rules(code / name)) for name in ("Garden", "Diary", "Private"))

    def approve() -> None:
        access_cli.approve(world.vault, yes=True)

    assert _cut_before(first, monkeypatch, approve)
    begun = _files(world)
    for second in itertools.count(1):
        _put_back(world, begun)
        world.swap(ACME_OWN, ACME_OWN + '  { zone = "shared/garden", allow = ["read", "write"] },\n')
        cut = _cut_before(second, monkeypatch, approve)
        approve()
        assert not garden & _denied(world) and diary | private <= _denied(world), f"cut before writes {first} and {second}"
        world.swap('repos = ["Garden"]', 'repos = ["Garden", "Diary"]')
        approve()
        assert not (garden | diary) & _denied(world) and private <= _denied(world), f"cut before writes {first} and {second}"
        if not cut:
            break
    assert second > 3


def _the_projects_folder_moves(world: World) -> Callable[[], bool]:
    """To an empty one that is there; else the former one's rules stay. Another account comes with it, so rules are added as well. The
    answer tells whether a rule of the former one is still there or owned."""
    former = {rule for name in ("Garden", "Private") for rule in denyrules.path_rules(world.home / "Code" / name)}
    (world.home / "Work").mkdir()
    world.swap('projects_root = "~/Code"', 'projects_root = "~/Work"')
    world.swap("[accounts.zed]", '[accounts.yew]\nconfig_dir = "~/.claude-yew"\n\n[accounts.zed]')

    def left() -> bool:
        record = json.loads(denyrules.record_path(world.vault, "acme").read_text(encoding="utf-8"))
        return bool(former & {*_denied(world), *record["owned"]})

    assert left()
    return left


@pytest.mark.parametrize("how", [BEFORE_IT, FAILS])
def test_a_former_projects_folder_s_rules_go_wherever_the_approval_ended(world, monkeypatch, how):
    left = _the_projects_folder_moves(world)
    begun = _files(world)
    for at in range(1, 11):
        _put_back(world, begun)
        plan = access_plan.plan_approve(world.vault)
        if how == FAILS:
            _with_a_full_disk(plan, at, monkeypatch)
        else:
            _cut_before(at, monkeypatch, lambda plan=plan: access_plan.apply(plan, approve=True, now=NOW))
        if load_manifest(world.vault).access != access.load_lock(world.vault):
            access_cli.approve(world.vault, yes=True)
        denyrules.refresh(world.vault)
        assert not left(), f"{how} write {at}"


def test_a_former_projects_folder_s_rules_go_after_a_hook_that_was_cut_off_and_one_that_failed(world, monkeypatch, capsys):
    """The approval came from another machine."""
    left, replace = _the_projects_folder_moves(world), os.replace
    access.write_lock(world.vault, load_manifest(world.vault).access)
    begun = _files(world)

    def held(source, target) -> None:
        if Path(target).name == "settings.json":
            raise OSError(28, "No space left on device")
        replace(source, target)

    for at in range(1, 7):
        _put_back(world, begun)
        assert _cut_before(at, monkeypatch, lambda: denyrules.refresh(world.vault)), at
        with monkeypatch.context() as patch:
            patch.setattr(os, "replace", held)
            denyrules.refresh(world.vault)
        denyrules.refresh(world.vault)
        assert not left(), f"cut before write {at}"


def test_an_ignore_file_that_was_never_filled_is_filled_by_the_next_write(world):
    """Empty, it would let `git add -A` take everything beside it."""
    ignore = world.vault / ".erudition/.gitignore"
    written = ignore.read_bytes()
    ignore.write_bytes(b"")
    dailynote.write_atomic(world.vault, world.vault / "Notes/Second.md", "# Second\n")
    assert ignore.read_bytes() == written == b"# Derived, per machine: never commit.\n*\n"


def _lock_left_empty(path: Path, created=None, go_on=None) -> None:
    """In a process of its own: one that creates the lock and is killed, or
    is stopped until it may go on, before it writes its name."""
    in_pytests_folder(path)
    write = os.write

    def last(fd: int, data: bytes) -> int:
        if go_on is None:
            os._exit(9)
        created.set()
        assert go_on.wait(PATIENCE)
        return write(fd, data)

    os.write = last
    with logline.file_lock(path):
        assert path.read_bytes().split()[0] == str(os.getpid()).encode()


def _aged(path: Path, seconds: float) -> None:
    then = path.stat().st_mtime - seconds
    os.utime(path, (then, then))


def test_a_lock_that_is_being_written_is_never_taken_over(tmp_path):
    """However long its writer is stopped: Windows keeps a file that is open,
    and elsewhere an empty lock waits for the stale age."""
    path, created, go_on = tmp_path / "log.lock", SPAWN.Event(), SPAWN.Event()
    writer = SPAWN.Process(target=_lock_left_empty, args=(path, created, go_on), daemon=True)
    writer.start()
    assert created.wait(PATIENCE)
    _aged(path, 5)
    with pytest.raises(TimeoutError), logline.file_lock(path, wait=0.5):
        pass
    assert path.read_bytes() == b""
    go_on.set()
    writer.join(timeout=PATIENCE)
    assert writer.exitcode == 0 and not path.exists()


def _on_windows(monkeypatch, *, open_elsewhere: bool = False) -> None:
    """The lock's own look at the platform, and the refusal to rename a file
    that is open."""
    rename = os.rename

    def refusing(source, target):
        if open_elsewhere:
            raise PermissionError(13, "The process cannot access the file", str(source))
        rename(source, target)

    monkeypatch.setattr(logline, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setattr(os, "rename", refusing)


@pytest.mark.parametrize("real", [
    pytest.param(False, marks=pytest.mark.skipif(sys.platform == "win32", reason="stands in for Windows")),
    pytest.param(True, marks=pytest.mark.skipif(sys.platform != "win32", reason="only Windows tells who has a file open")),
], ids=["a stand-in", "for real"])
def test_a_lock_whose_writer_was_killed_before_it_wrote_its_name_is_free_after_two_seconds(tmp_path, monkeypatch, real):
    path = tmp_path / "log.lock"
    writer = SPAWN.Process(target=_lock_left_empty, args=(path,), daemon=True)
    writer.start()
    writer.join(timeout=PATIENCE)
    assert writer.exitcode == 9 and path.read_bytes() == b""
    if not real:
        _on_windows(monkeypatch)
    begun = time.monotonic()
    with logline.file_lock(path, wait=8):
        assert path.read_bytes()
    assert time.monotonic() - begun < 8 and list(tmp_path.iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="stands in for Windows")
@pytest.mark.parametrize(("content", "age", "open_elsewhere"), [(b"", 5, True), (b"", 1, False), (b"123", 5, False)],
                         ids=["open elsewhere", "created a moment ago", "written"])
def test_no_other_lock_counts_as_never_written(tmp_path, monkeypatch, content, age, open_elsewhere):
    path = tmp_path / "log.lock"
    path.write_bytes(content)
    _aged(path, age)
    _on_windows(monkeypatch, open_elsewhere=open_elsewhere)
    logline._take_over(path)
    assert path.read_bytes() == content


def test_a_lock_written_while_it_is_looked_at_is_kept(tmp_path, monkeypatch):
    """Its writer was only stopped, and is through between the two looks."""
    path = tmp_path / "log.lock"
    path.write_bytes(b"")
    _aged(path, 5)
    _on_windows(monkeypatch)
    rename = os.rename
    monkeypatch.setattr(os, "rename", lambda source, target: (path.write_bytes(b"123 there"), rename(source, target)))
    logline._take_over(path)
    assert path.read_bytes() == b"123 there"


def test_a_lock_made_anew_while_it_is_looked_at_is_kept(tmp_path, monkeypatch):
    """The old one was let go of between the two looks, and the next holder
    has written nothing yet: empty as well, and another file."""
    path, newer = tmp_path / "log.lock", tmp_path / "newer"
    path.write_bytes(b"")
    newer.write_bytes(b"")
    _aged(path, 5)
    theirs = newer.stat().st_ino
    _on_windows(monkeypatch)
    monkeypatch.setattr(os, "rename", lambda _source, _target: os.replace(newer, path))
    logline._take_over(path)
    assert path.stat().st_ino == theirs


def test_a_lock_that_cant_be_told_from_the_next_one_is_kept(tmp_path, monkeypatch):
    """Some network drives give no file number."""
    path, look = tmp_path / "log.lock", Path.stat
    path.write_bytes(b"")
    _aged(path, 5)
    _on_windows(monkeypatch)

    def without_number(self, **kwargs):
        found = look(self, **kwargs)
        return os.stat_result((found.st_mode, 0, *found[2:10]))

    monkeypatch.setattr(Path, "stat", without_number)
    logline._take_over(path)
    assert os.path.exists(path)


def test_the_name_in_a_lock_is_known_before_the_lock_is_there(tmp_path, monkeypatch):
    """Asking the system for it can take two seconds."""
    path, there = tmp_path / "log.lock", []
    monkeypatch.setattr(logline, "machine_name", lambda: there.append(path.exists()) or "here")
    with logline.file_lock(path):
        assert path.read_bytes() == f"{os.getpid()} here".encode()
    assert there == [False]


def _a_wider_grant_opens_the_repos(world: World) -> None:
    """A rule that nobody owns would stay, and nothing would say that the
    grant does nothing."""
    code = world.home / "Code"
    opened = {rule for name in ("Garden", "Diary") if (code / name).is_dir() for rule in denyrules.path_rules(code / name)}
    private = set(denyrules.path_rules(code / "Private"))
    assert opened | private <= _denied(world)
    world.swap('repos = ["Garden"]', 'repos = ["Garden", "Diary"]')
    access_plan.apply(access_plan.plan_grant(world.vault, "acme", "shared/garden", "read,write"), approve=True)
    assert not opened & _denied(world) and private <= _denied(world)


def _denied(world: World) -> set[str]:
    return set(json.loads((world.acme / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"])
