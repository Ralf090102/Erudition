"""Two changes of access at once (v21/19), as real processes that meet at a
barrier after both have read and planned: whoever comes second is told, and
nothing that was reported as done is lost. And one that is killed at any of
its writes: the next approval ends where an unbroken run does."""

from __future__ import annotations

import itertools
import multiprocessing
import os
import queue
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from test_access_runs import NOW, World, another_table, build, in_pytests_folder

from erudition import access, access_cli, access_plan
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
    ("zone", "add", "professional/new{n}", "--notes", "New/{n}"),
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


# Killed


WRITES = 7
"""The manifest, the lock, each work account's settings and the record of its
rules, and the one CLAUDE.md the vault has a template and a folder for."""


def _planned(world_: World) -> access_plan.Plan:
    plan = access_plan.plan_grant(world_.vault, "acme", "shared/alpha", ["read"])
    return access_plan.with_offers(plan, plan.offers.offers())


def _dying(world_: World, at: int, renamed: bool) -> None:
    """In a process of its own: one apply that ends without a word at its
    `at`-th rename, before or after it."""
    in_pytests_folder(world_.vault)
    replace, count = os.replace, itertools.count(1)

    def last(source, target) -> None:
        this = next(count) == at
        if this and not renamed:
            os._exit(9)
        replace(source, target)
        if this:
            os._exit(9)

    os.replace = last
    access_plan.apply(_planned(world_), approve=True, now=NOW)


def _files(world_: World) -> dict[str, bytes]:
    return {rel: data for rel, data in world_.tree().items() if "/.erudition/.write-" not in rel}


def _put_back(world_: World, files: dict[str, bytes]) -> None:
    def path(rel: str) -> Path:
        root, _, inside = rel.partition("/")
        return {"<vault>": world_.vault, "<home>": world_.home}[root] / inside

    for rel in _files(world_).keys() - files.keys():
        path(rel).unlink()
    for rel, data in files.items():
        path(rel).write_bytes(data)
    assert _files(world_) == files


@pytest.mark.parametrize("renamed", [False, True], ids=["before its rename", "after its rename"])
@pytest.mark.parametrize("at", range(1, WRITES + 1))
def test_killed_at_any_write_the_next_approval_finishes(world, monkeypatch, at, renamed):
    another_table(world)
    begun = _files(world)
    replace, renames = os.replace, []
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", lambda source, target: (renames.append(target), replace(source, target)))
        access_plan.apply(_planned(world), approve=True, now=NOW)
    unbroken = _files(world)
    assert len(renames) == WRITES and len(set(renames)) == WRITES, renames
    _put_back(world, begun)

    process = SPAWN.Process(target=_dying, args=(world, at, renamed), daemon=True)
    process.start()
    process.join(timeout=PATIENCE)
    assert process.exitcode == 9
    assert isinstance(access.load_lock(world.vault), access.AccessTable)
    _ = load_manifest(world.vault).access

    write_lock = access.write_lock
    monkeypatch.setattr(access, "write_lock", lambda vault, table, host=None, now=None: write_lock(vault, table, host, NOW))
    nothing_yet = at == 1 and not renamed
    assert _files(world).get("<vault>/System/machines.toml") == (begun if nothing_yet else unbroken)["<vault>/System/machines.toml"]
    if nothing_yet:
        access_plan.apply(_planned(world), approve=True, now=NOW)
    else:
        access_cli.approve(world.vault, yes=True)
    assert _files(world) == unbroken
