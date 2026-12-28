"""Each machine's doctor summary, carried by the vault's own sync (v13/03).

Published by real `doctor.run` calls; other machines are stood in for by
ERUDITION_HOST, so a pass says nothing about a second real computer."""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

import pytest

import erudition
from erudition import access, doctor, door, health
from erudition.git_utils import run_git, sync_at_stop
from erudition.manifest import DEFAULT_MANIFEST_PATH
from erudition.vault import Vault
from test_doctor_json import ACCOUNT, scoped  # noqa: F401  (a fixture)

NOW = dt.datetime.now(dt.timezone.utc)


def stamp(**ago: float) -> str:
    return (NOW - dt.timedelta(**ago)).strftime(doctor.CACHE_TIME)


@pytest.fixture
def synced(scoped):  # noqa: F811
    """The scoped vault with git sync on and a second machine listed."""
    manifest(scoped["vault"], '\n[hosts.otherbox]\n\n[git_sync]\nenabled = true\n')
    return scoped


def manifest(vault: Path, extra: str) -> None:
    with (vault / DEFAULT_MANIFEST_PATH).open("a", encoding="utf-8") as f:
        f.write(extra)


def summary(vault: Path, host: str = "thisbox") -> Path:
    return vault / "System" / "health" / f"{host}.json"


def run_doctor(vault: Path, *extra: str) -> int:
    return doctor.run(["--vault", str(vault), *extra])


def read_all(vault: Path, now: dt.datetime = NOW) -> list[health.MachineHealth]:
    return health.read_all(Vault(vault), DEFAULT_MANIFEST_PATH, now)


def write(vault: Path, host: str, checked_at: str, failed=(), warned=()) -> None:
    path = summary(vault, host)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"schema": 1, "host": host, "erudition": "0.13.0", "accounts": {
        "personal": {"checked_at": checked_at, "failed": list(failed), "warned": list(warned)}}}), encoding="utf-8")


# --- publishing --------------------------------------------------------------


def test_doctor_publishes_check_ids_and_nothing_else(synced, capsys):
    vault = synced["vault"]
    run_doctor(vault)
    run_doctor(vault, "--scope", ACCOUNT)

    text = summary(vault).read_text(encoding="utf-8")
    doc = json.loads(text)
    assert set(doc) == {"schema", "host", "erudition", "accounts"} and set(doc["accounts"]) == {"personal", ACCOUNT}
    cached = [json.loads(p.read_text(encoding="utf-8")) for p in (vault / ".erudition/doctor/thisbox").glob("*.json")]
    assert len(cached) == 2
    details = {c[key] for d in cached for c in d["checks"] for key in ("detail", "fix", "subject") if c[key]}
    known = {*doctor.CHECK_IDS, ACCOUNT, doc["erudition"], "thisbox"}
    for secret in {str(vault), str(Path.home()), str(synced["tmp"]), *(details - known)}:
        assert secret not in text
    failed = {c["id"] for d in cached if d["scope"] is None for c in d["checks"] if c["status"] == "fail"}
    assert failed and set(doc["accounts"]["personal"]["failed"]) == failed


def test_a_summary_is_rewritten_only_for_news_or_after_a_day(synced, capsys):
    vault, path = synced["vault"], summary(synced["vault"])
    run_doctor(vault)

    def backdate(**change) -> bytes:
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["accounts"]["personal"].update(change)
        path.write_text(json.dumps(doc), encoding="utf-8")
        os.utime(path, (1, 1))
        return path.read_bytes()

    before = backdate(checked_at=stamp(hours=23))
    run_doctor(vault)
    assert path.read_bytes() == before and path.stat().st_mtime == 1

    before = backdate(checked_at=stamp(hours=25))
    run_doctor(vault)
    assert path.read_bytes() != before

    before = backdate(failed=[])
    run_doctor(vault)
    assert path.read_bytes() != before


def test_an_account_gone_from_the_lock_leaves_the_summary(synced, capsys):
    vault = synced["vault"]
    run_doctor(vault, "--scope", ACCOUNT)
    run_doctor(vault)
    assert ACCOUNT in summary(vault).read_text(encoding="utf-8")
    (vault / access.LOCK_PATH).unlink()
    run_doctor(vault)
    assert ACCOUNT not in summary(vault).read_text(encoding="utf-8")


@pytest.mark.parametrize("host, sync", [("thisbox", "false"), ("newbox", "true")])
def test_no_summary_without_git_sync_or_for_an_unlisted_machine(scoped, capsys, monkeypatch, host, sync):  # noqa: F811
    monkeypatch.setenv("ERUDITION_HOST", host)
    manifest(scoped["vault"], f"\n[git_sync]\nenabled = {sync}\n")
    run_doctor(scoped["vault"])
    assert (scoped["vault"] / ".erudition" / "doctor" / host / "personal.json").is_file()
    assert not (scoped["vault"] / "System" / "health").exists()


def test_doctor_publishes_beside_the_manifest_the_config_names(scoped, capsys):  # noqa: F811
    vault, elsewhere = scoped["vault"], "Setup/this-vault.toml"
    config = Path.home() / ".config/erudition/erudition.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    kept = config.read_text(encoding="utf-8") if config.exists() else f"vault_path = '{vault}'\n"
    config.write_text(kept + f"manifest_path = '{elsewhere}'\n", encoding="utf-8")
    (vault / "Setup").mkdir()
    (vault / elsewhere).write_text((vault / DEFAULT_MANIFEST_PATH).read_text(encoding="utf-8")
                                   + "\n[git_sync]\nenabled = true\n", encoding="utf-8")
    run_doctor(vault)
    assert not summary(vault).exists() and (vault / "Setup/health/thisbox.json").is_file(), capsys.readouterr()


def test_a_failed_publish_is_one_stderr_line(synced, capsys):
    vault = synced["vault"]
    expected = run_doctor(vault, "--json")
    capsys.readouterr()
    summary(vault).unlink()
    summary(vault).parent.rmdir()
    summary(vault).parent.write_text("a file where the folder goes", encoding="utf-8")

    code = run_doctor(vault, "--json")

    out = capsys.readouterr()
    json.loads(out.out)
    assert code == expected and len(out.err.splitlines()) == 1 and "health" in out.err


def test_a_work_account_publishes_nothing(synced, capsys, monkeypatch):
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(synced["home"]))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(synced["config"]))
    assert access.current_account(synced["vault"]) == access.Account(ACCOUNT, "account")
    run_doctor(synced["vault"], "--scope", ACCOUNT)
    assert not (synced["vault"] / "System" / "health").exists()


# --- reading -------------------------------------------------------------------


def test_every_state_this_machine_first_then_by_name(synced, capsys):
    vault = synced["vault"]
    manifest(vault, "".join(f"\n[hosts.{name}]\n" for name in ("zed", "asleep", "broken", "warned", "fine")))
    run_doctor(vault)
    write(vault, "zed", stamp(hours=1), failed=["host"], warned=["version"])
    write(vault, "warned", stamp(days=6), warned=["version"])
    write(vault, "fine", stamp(hours=-3))
    write(vault, "asleep", stamp(days=8), failed=["host"])
    summary(vault, "broken").write_text('{"schema": 1, "host": "bro', encoding="utf-8")
    summary(vault).unlink()

    machines = read_all(vault)

    assert [(m.host, m.state) for m in machines] == [
        ("thisbox", "failed"), ("asleep", "silent"), ("broken", "unreadable"), ("fine", "ok"),
        ("otherbox", "never"), ("warned", "warn"), ("zed", "failed")]
    assert [m.this_machine for m in machines] == [True] + [False] * 6
    zed = machines[-1]
    assert zed.accounts["personal"].failed == ["host"] and zed.erudition == "0.13.0"
    assert zed.pin == erudition.__version__


@pytest.mark.parametrize("text", [
    "[]", "{}", '{"schema": 1, "host": "otherbox", "erudition": "1", "accounts": {}}',
    '{"schema": 2, "host": "otherbox", "erudition": "1", "accounts": {"personal": {"checked_at": "2026-12-16T08:00:00Z", "failed": [], "warned": []}}}',
    '{"schema": 1, "host": "otherbox", "erudition": "1", "accounts": {"personal": {"checked_at": "soon", "failed": [], "warned": []}}}',
    '{"schema": 1, "host": "otherbox", "erudition": "1", "accounts": {"personal": {"checked_at": "2026-12-16T08:00:00Z", "failed": [["x"]], "warned": []}}}',
    "�{", "[" * 100_000,
])
def test_a_summary_of_another_shape_is_unreadable(synced, text):
    summary(synced["vault"]).parent.mkdir()
    summary(synced["vault"], "otherbox").write_text(text, encoding="utf-8")
    assert read_all(synced["vault"])[1].state == "unreadable"


def test_without_git_sync_only_this_machine_is_listed(scoped, capsys):  # noqa: F811
    manifest(scoped["vault"], "\n[hosts.a]\n\n[hosts.b]\n")
    assert [(m.host, m.state) for m in read_all(scoped["vault"])] == [("thisbox", "never")]
    run_doctor(scoped["vault"])
    assert [(m.host, m.state) for m in read_all(scoped["vault"])] == [("thisbox", "failed")]


def test_two_clones_publish_without_a_conflict(synced, capsys, monkeypatch, tmp_path):
    one, two, remote = synced["vault"], tmp_path / "two", tmp_path / "remote.git"

    def git(folder: Path, *args: str) -> None:
        done = run_git(folder, *args)
        assert done.returncode == 0, done.stderr

    git(one, "init", "-q", "-b", "main")
    git(one, "config", "user.name", "t")
    git(one, "config", "user.email", "t@example.com")
    git(one, "add", "-A")
    git(one, "commit", "-qm", "init")
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(one, "remote", "add", "origin", str(remote))
    git(one, "push", "-qu", "origin", "main")
    git(tmp_path, "clone", "-q", str(remote), str(two))
    git(two, "config", "user.name", "t")
    git(two, "config", "user.email", "t@example.com")

    for vault, host in ((one, "thisbox"), (two, "otherbox")):
        monkeypatch.setenv("ERUDITION_HOST", host)
        run_doctor(vault)
    assert sync_at_stop(one) == []
    sync_at_stop(two)
    git(two, "pull", "-q", "--rebase")
    git(two, "push", "-q")
    git(one, "pull", "-q", "--rebase")

    for vault, host in ((one, "thisbox"), (two, "otherbox")):
        monkeypatch.setenv("ERUDITION_HOST", host)
        machines = read_all(vault)
        assert {m.host for m in machines} == {"thisbox", "otherbox"} and machines[0].host == host
        assert all(m.state in ("failed", "warn", "ok") for m in machines), machines


# --- where a machine's page is open to the others (v22/01) ------------------------------


DOOR = "https://thisbox.tail0000.ts.net:21712"


def turned(vault: Path, on: bool) -> None:
    path = vault / ".erudition" / door.SWITCH
    path.parent.mkdir(exist_ok=True)
    path.write_text(door.Switch(on, 21712, "thisbox.tail0000.ts.net", (21712,)).text(), encoding="utf-8")


def tells(vault: Path) -> bool:
    return health.publish_page(vault, Vault(vault).manifest, DEFAULT_MANIFEST_PATH)


@pytest.fixture
def released(monkeypatch):
    monkeypatch.setattr(door, "RELEASED", True)


def test_a_machine_says_where_its_page_is_while_the_switch_is_on(synced, capsys, released):
    vault = synced["vault"]
    run_doctor(vault)
    before = json.loads(summary(vault).read_text(encoding="utf-8"))
    assert "page" not in before and not tells(vault)
    turned(vault, True)
    assert tells(vault) and not tells(vault)
    said = json.loads(summary(vault).read_text(encoding="utf-8"))
    assert said == {**before, "page": DOOR}
    run_doctor(vault)
    assert json.loads(summary(vault).read_text(encoding="utf-8"))["page"] == DOOR
    turned(vault, False)
    assert tells(vault)
    after = json.loads(summary(vault).read_text(encoding="utf-8"))
    after["accounts"]["personal"]["checked_at"] = before["accounts"]["personal"]["checked_at"]  # doctor ran again meanwhile
    assert after == before


def test_doctor_corrects_what_the_file_says_of_the_page(synced, capsys, released):
    vault = synced["vault"]
    turned(vault, True)
    run_doctor(vault)
    assert json.loads(summary(vault).read_text(encoding="utf-8"))["page"] == DOOR
    turned(vault, False)
    run_doctor(vault)
    assert "page" not in json.loads(summary(vault).read_text(encoding="utf-8"))


def test_the_page_is_told_before_doctor_ever_ran(synced, monkeypatch, released):
    vault = synced["vault"]
    turned(vault, True)
    assert tells(vault)
    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    assert health.pages(Vault(vault), DEFAULT_MANIFEST_PATH) == {"thisbox": DOOR}
    assert {machine.host: machine.state for machine in read_all(vault)}["thisbox"] == "never"


def test_a_page_that_is_closed_again_before_doctor_ever_ran_leaves_no_file_to_misread(synced, monkeypatch, released):
    """One with neither an account nor an address counts as a report that
    can't be read, in the versions before this one too."""
    vault = synced["vault"]
    for on in (True, False):
        turned(vault, on)
        assert tells(vault) and not tells(vault)
    assert not summary(vault).exists()
    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    assert {machine.host: machine.state for machine in read_all(vault)}["thisbox"] == "never"


@pytest.mark.parametrize("host, sync, says", [("otherbox", False, "isn't synced"), ("attic", True, "doesn't list this machine")])
def test_where_no_other_machine_would_read_it_there_is_a_reason(scoped, monkeypatch, released, host, sync, says):  # noqa: F811
    vault = scoped["vault"]
    manifest(vault, f'\n[hosts.otherbox]\n\n[git_sync]\nenabled = {str(sync).lower()}\n')
    monkeypatch.setenv("ERUDITION_HOST", host)
    why = health.why_unheard(vault, Vault(vault).manifest, DEFAULT_MANIFEST_PATH)
    assert why and says in why
    turned(vault, True)
    assert not tells(vault) and not summary(vault, host).exists()


@pytest.mark.parametrize("page", ["http://thisbox.tail0000.ts.net:21712", "https://thisbox.tail0000.ts.net:443", "javascript:alert(1)", "https://example.com", 3, None, [DOOR]])
def test_an_address_that_isnt_a_doors_counts_as_none(synced, capsys, monkeypatch, released, page):
    vault = synced["vault"]
    run_doctor(vault)
    said = json.loads(summary(vault).read_text(encoding="utf-8"))
    summary(vault).write_text(json.dumps({**said, "page": page}), encoding="utf-8")
    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    assert health.pages(Vault(vault), DEFAULT_MANIFEST_PATH) == {}
    assert {machine.host: machine.state for machine in read_all(vault)}["thisbox"] != "unreadable"


def test_the_address_is_in_no_machines_row(synced, capsys, monkeypatch, released):
    vault = synced["vault"]
    turned(vault, True)
    run_doctor(vault)
    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    assert DOOR not in str(read_all(vault))


def test_once_a_release_shuts_it_nobody_is_told_of_a_page(synced, capsys, monkeypatch):
    monkeypatch.setattr(door, "RELEASED", False)
    vault = synced["vault"]
    turned(vault, True)
    run_doctor(vault)
    said = json.loads(summary(vault).read_text(encoding="utf-8"))
    assert "page" not in said and not tells(vault)
    summary(vault).write_text(json.dumps({**said, "page": DOOR}), encoding="utf-8")
    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    assert health.pages(Vault(vault), DEFAULT_MANIFEST_PATH) == {}
