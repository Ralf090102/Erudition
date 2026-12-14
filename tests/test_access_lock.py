"""System/access.lock (v6 ticket 02): write, load, problems, reload."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import tomllib

import pytest
from test_access_account import TUNCARP, edit, world  # noqa: F401

from erudition import access
from erudition.access import (
    NOT_APPROVED,
    AccessRefused,
    AccessTable,
    LockCache,
    LockProblem,
    canonical,
    current_account,
    load_lock,
    run_as,
    write_lock,
)
from erudition.manifest import load_manifest


def lock_path(world):
    return world["vault"] / access.LOCK_PATH


def test_lock_round_trips_the_table(world):
    live = load_manifest(world["vault"]).access
    loaded = load_lock(world["vault"])
    assert isinstance(loaded, AccessTable)
    assert canonical(loaded) == canonical(live)
    assert loaded.projects_root("box") == live.projects_root("box")


def test_lock_header(world):
    write_lock(world["vault"], load_manifest(world["vault"]).access, host="box",
               now=dt.datetime(2026, 12, 8, 13, 0, tzinfo=dt.timezone.utc))
    data = tomllib.loads(lock_path(world).read_text(encoding="utf-8"))
    assert (data["schema"], data["approved_at"], data["approved_on"]) == (2, "2026-12-08T13:00:00Z", "box")
    assert data["sha256"] == hashlib.sha256(canonical(load_manifest(world["vault"]).access)).hexdigest()
    assert not list((world["vault"] / ".erudition").glob("*.tmp"))


def test_odd_strings_survive_the_lock(world):
    edit(world["vault"], '[zones."shared/reference"]\n', '[zones."shared/reference"]\nlabel = "Ref \\"quoted\\" \\\\ ü"\n')
    write_lock(world["vault"], load_manifest(world["vault"]).access)
    loaded = load_lock(world["vault"])
    assert isinstance(loaded, AccessTable)
    assert loaded.zones["shared/reference"].label == 'Ref "quoted" \\ ü'


def _break(world, how):
    path = lock_path(world)
    text = path.read_text(encoding="utf-8")
    if how == "missing":
        path.unlink()
    elif how == "conflict":
        path.write_text("<<<<<<< HEAD\n" + text + "=======\nschema = 2\n>>>>>>> origin/main\n", encoding="utf-8")
    elif how == "edited":
        path.write_text(text.replace('allow = ["read"]', 'allow = ["read", "write"]'), encoding="utf-8")
    elif how == "newer":
        path.write_text(text.replace("schema = 2\napproved_at", "schema = 3\napproved_at"), encoding="utf-8")
    elif how == "unversioned":
        path.write_text(text.replace("schema = 2\napproved_at", "approved_at"), encoding="utf-8")
    elif how == "garbage":
        path.write_text("not = [valid", encoding="utf-8")
    elif how == "binary":
        path.write_bytes(text.encode("utf-8") + b"\xff")


@pytest.mark.parametrize(
    ("how", "kind"),
    [("missing", "missing"), ("conflict", "unreadable"), ("edited", "hash_mismatch"),
     ("newer", "newer_schema"), ("garbage", "unreadable"), ("unversioned", "unreadable"),
     ("binary", "unreadable")],
)
def test_each_lock_problem_fails_closed_with_the_one_refusal_text(world, how, kind):
    _break(world, how)
    lock = load_lock(world["vault"])
    assert isinstance(lock, LockProblem) and lock.kind == kind
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    account = current_account(world["vault"], lock=lock)
    assert account == access.FOREIGN
    with pytest.raises(AccessRefused) as excinfo:
        run_as(account, "tuncarp", lock)
    assert str(excinfo.value) == NOT_APPROVED
    assert kind in excinfo.value.detail
    world["mp"].delenv("CLAUDE_CONFIG_DIR")
    with pytest.raises(AccessRefused) as excinfo:
        run_as(access.PERSONAL_IDENTITY, "tuncarp", lock)
    assert str(excinfo.value) == NOT_APPROVED


def test_cache_reloads_on_change_and_sees_a_deleted_lock(world):
    vault = world["vault"]
    cache = LockCache(vault)
    first = cache.get()
    assert isinstance(first, AccessTable) and cache.get() is first
    edit(vault, 'allow = ["read"] }', 'allow = ["read", "write"] }')
    write_lock(vault, load_manifest(vault).access)
    stat = lock_path(world).stat()
    os.utime(lock_path(world), ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    second = cache.get()
    assert isinstance(second, AccessTable) and second is not first
    assert second.accounts["tuncarp"].allows("shared/reference", "write")
    lock_path(world).unlink()
    assert cache.get() == LockProblem("missing")


# --- review fixes (PR #52) -------------------------------------------------------


def test_a_transient_read_failure_is_retried_not_cached(world, monkeypatch):
    real = access.load_lock
    calls = {"n": 0}

    def flaky(vault):
        calls["n"] += 1
        if calls["n"] == 1:
            return LockProblem("unreadable", "sharing violation", transient=True)
        return real(vault)

    read_text = access.Path.read_text

    def refused(path, *args, **kwargs):
        if path.name == "access.lock":
            raise PermissionError("sharing violation")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(access.Path, "read_text", refused)
    assert real(world["vault"]) == LockProblem("unreadable", "sharing violation", transient=True)
    monkeypatch.setattr(access.Path, "read_text", read_text)
    monkeypatch.setattr(access, "load_lock", flaky)
    cache = LockCache(world["vault"])
    assert isinstance(cache.get(), LockProblem)
    assert isinstance(cache.get(), AccessTable)


def test_a_same_size_same_mtime_replacement_is_seen(world):
    vault = world["vault"]
    edit(vault, '[zones."shared/reference"]\n', '[zones."shared/reference"]\nlabel = "abc"\n')
    write_lock(vault, load_manifest(vault).access)
    cache = LockCache(vault)
    first = cache.get()
    before = lock_path(world).stat()
    edit(vault, 'label = "abc"', 'label = "abd"')
    write_lock(vault, load_manifest(vault).access)
    assert lock_path(world).stat().st_size == before.st_size
    os.utime(lock_path(world), ns=(before.st_atime_ns, before.st_mtime_ns))
    second = cache.get()
    assert isinstance(second, AccessTable) and second is not first
    assert second.zones["shared/reference"].label == "abd"


def test_a_table_the_lock_reader_would_reject_is_not_approved(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    (tmp_path / "System").mkdir()
    table = AccessTable(
        zones={"professional/work": access.ZoneSpec("professional/work", "professional", "work", "work", ("System",))},
        accounts={
            access.PERSONAL: access.PERSONAL_ACCOUNT,
            "work": access.AccountSpec("work", grants=(access.Grant("professional/work", access.ACTIONS),)),
        },
    )
    with pytest.raises(access.ManifestError, match="can't be approved"):
        write_lock(tmp_path, table)
    assert not (tmp_path / access.LOCK_PATH).exists()


def test_approved_at_is_utc(world):
    plus8 = dt.timezone(dt.timedelta(hours=8))
    write_lock(world["vault"], load_manifest(world["vault"]).access, now=dt.datetime(2026, 12, 8, 13, 0, tzinfo=plus8))
    data = tomllib.loads(lock_path(world).read_text(encoding="utf-8"))
    assert data["approved_at"] == "2026-12-08T05:00:00Z"


def test_a_nul_byte_path_is_never_inside_and_never_crashes(world):
    assert not access.inside(world["tmp"] / "a\x00b" / "s.jsonl", world["tmp"])
    assert not access.same_folder(world["tmp"] / "a\x00b", world["tmp"])
    world["mp"].setenv("CLAUDE_CONFIG_DIR", str(world["work"]))
    assert current_account(world["vault"], str(world["tmp"] / "a\x00b/s.jsonl")) == TUNCARP
