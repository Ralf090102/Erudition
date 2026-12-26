"""Accounts, zones and grants (v6 ticket 01): erudition/access.py."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest
from conftest import approve
from test_scope import READABLE_WRITABLE_CASES

from erudition import access, lint, manifest, reader, vaultscan
from erudition.access import (
    AccessTable,
    AccountView,
    canonical,
    decide,
    decide_log,
    normalise_remote,
    repo_zone,
    zone_of,
)
from erudition.manifest import ManifestError, load_manifest

PLAN_EXAMPLE = """
[access]
schema = 2

[accounts.personal]
config_dir = "~/.claude"
github = ["Ralf090102"]

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [
  { zone = "professional/tundra", allow = ["read", "write", "log"] },
  { zone = "shared/reference",     allow = ["read"] },
  { zone = "shared/kestrel",         allow = ["read", "write", "log"] },
]
deny = ["01-Projects/Tundra/Secret"]

[zones."professional/tundra"]
label = "Tundra"
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]
remotes = ["github.com/Tundra/"]
repos = []

[zones."shared/reference"]
notes = ["Memory/writing.md", "Memory/working-style.md", "System/Note-Interface.md", "Templates"]

[zones."shared/kestrel"]
notes = ["01-Projects/Kestrel"]
repos = ["Kestrel"]

[automation]
projects = { JAT = "JAT", Erudition = "Erudition" }

[hosts.winbox11]
account_config_dir.tundra = "C:/Users/me/.claude-work/.claude"
"""

PROJECTS = Path("/home/me/GitHub")


def write_manifest(vault: Path, text: str) -> None:
    (vault / "System").mkdir(parents=True, exist_ok=True)
    (vault / "System" / "machines.toml").write_text(text, encoding="utf-8")


def project_note(vault: Path, rel: str, note_type: str = "project") -> None:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntype: {note_type}\n---\n\n# {path.stem}\n", encoding="utf-8")


@pytest.fixture
def table(tmp_path) -> AccessTable:
    write_manifest(tmp_path, PLAN_EXAMPLE)
    return load_manifest(tmp_path).access


REAL_SSH_CONFIG = access._ssh_config


@pytest.fixture(autouse=True)
def no_ssh(monkeypatch):
    """No test runs the real `ssh -G`; tests that need an alias stub it."""
    monkeypatch.setattr(access, "_ssh_config", lambda alias: None)
    access.resolve_ssh_alias.cache_clear()
    yield
    access.resolve_ssh_alias.cache_clear()


# --- parsing ---------------------------------------------------------------


def test_plan_example_parses(table):
    assert set(table.accounts) == {"personal", "tundra"}
    assert set(table.zones) == {"professional/tundra", "shared/reference", "shared/kestrel"}
    tundra = table.accounts["tundra"]
    assert tundra.config_dir == "~/.claude-work/.claude"
    assert tundra.host_config_dirs == {"winbox11": "C:/Users/me/.claude-work/.claude"}
    assert tundra.deny == ("01-Projects/Tundra/Secret",)
    zone = table.zones["professional/tundra"]
    assert (zone.kind, zone.name, zone.label) == ("professional", "tundra", "Tundra")
    assert zone.remotes == ("github.com/tundra",)
    assert table.zones["shared/reference"].label == "reference"
    assert table.accounts["personal"].github == ("ralf090102",)


def test_no_access_and_no_scopes_gives_only_the_implicit_personal_account(tmp_path):
    write_manifest(tmp_path, 'erudition_version = "0.7.0"\n')
    table = load_manifest(tmp_path).access
    assert table.zones == {}
    assert decide(table, "personal", "02-Areas/x.md", "write", tmp_path).allowed
    assert not decide(table, "tundra", "02-Areas/x.md", "read", tmp_path).allowed


def test_account_config_dir_per_host(table):
    assert access.account_config_dir(table, "tundra", "winbox11") == Path("C:/Users/me/.claude-work/.claude")
    assert access.account_config_dir(table, "tundra", "mac") == Path.home() / ".claude-work/.claude"
    assert access.account_config_dir(table, "personal", "mac") == Path.home() / ".claude"
    assert access.account_config_dir(table, "acme", "mac") is None


# --- decide ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("rel", "read", "write", "log"),
    [
        ("01-Projects/Tundra/Tundra.md", True, True, True),
        ("00-Inbox/Tundra/capture.md", True, True, True),
        ("Memory/writing.md", True, False, False),
        ("Templates/Daily.md", True, False, False),
        ("01-Projects/Kestrel/Kestrel.md", True, True, True),
        ("02-Areas/x.md", False, False, False),
        ("Memory/user_profile.md", False, False, False),
        ("Daily/2026-12-08.md", False, False, False),
        ("01-Projects/TundraOther/x.md", False, False, False),
        ("01-Projects/Tundra/Secret/plan.md", False, False, False),
        ("01-Projects/Tundra/../../02-Areas/x.md", False, False, False),
        ("../outside.md", False, False, False),
        ("/etc/passwd", False, False, False),
        ("C:/Windows/win.ini", False, False, False),
        ("01-Projects\\Tundra\\Tundra.md", True, True, True),
        ("./01-Projects/Tundra/./Tundra.md", True, True, True),
    ],
)
def test_decide_for_tundra(table, tmp_path, rel, read, write, log):
    assert decide(table, "tundra", rel, "read", tmp_path).allowed is read
    assert decide(table, "tundra", rel, "write", tmp_path).allowed is write
    assert decide(table, "tundra", rel, "log", tmp_path).allowed is log


@pytest.mark.parametrize(
    "rel",
    ["02-Areas/x.md", "Memory/user_profile.md", "Daily/2026-12-08.md", "01-Projects/Tundra/Tundra.md",
     "System/machines.toml", ".erudition/search.db", "Memory\\user_profile.md", ""],
)
def test_personal_may_do_anything_inside_the_vault(table, tmp_path, rel):
    for action in ("read", "write", "log"):
        decision = decide(table, "personal", rel, action, tmp_path)
        assert decision.allowed and decision.rule == "personal account"


@pytest.mark.parametrize("rel", ["../outside.md", "/etc/passwd", "C:/x.md", "Memory/../../x.md"])
def test_outside_the_vault_is_refused_even_to_personal(table, tmp_path, rel):
    assert not decide(table, "personal", rel, "read", tmp_path).allowed


def test_decision_names_zone_and_rule(table, tmp_path):
    granted = decide(table, "tundra", "01-Projects/Tundra/x.md", "write", tmp_path)
    assert (granted.zone, granted.rule) == ("professional/tundra", "grant professional/tundra:write")
    partial = decide(table, "tundra", "Memory/writing.md", "write", tmp_path)
    assert (partial.zone, partial.rule) == ("shared/reference", "no write grant on shared/reference")
    none = decide(table, "tundra", "02-Areas/x.md", "read", tmp_path)
    assert (none.zone, none.rule) == ("personal", "no grant on personal")
    denied = decide(table, "tundra", "01-Projects/Tundra/Secret/a.md", "read", tmp_path)
    assert denied.rule == "deny 01-Projects/Tundra/Secret"


def test_refusal_message_names_only_the_accounts_own_side(table, tmp_path):
    messages = {
        decide(table, "tundra", rel, "write", tmp_path).message
        for rel in ("02-Areas/x.md", "Memory/writing.md", "01-Projects/Tundra/Secret/a.md",
                    ".erudition/search.db", "../x.md", "01-Projects/Nope/Nope.md")
    }
    assert messages == {"tundra has no grant for this path"}


def test_deny_beats_a_write_grant(table, tmp_path):
    decision = decide(table, "tundra", "01-Projects/Tundra/Secret/plan.md", "write", tmp_path)
    assert not decision.allowed
    assert decision.rule.startswith("deny ")


@pytest.mark.parametrize(
    "rel", [".erudition/search.db", ".erudition", "System/access.lock", "System/machines.toml", "System\\access.lock"]
)
def test_hard_deny_holds_whatever_the_grants(table, tmp_path, rel):
    for action in ("read", "write", "log"):
        decision = decide(table, "tundra", rel, action, tmp_path)
        assert not decision.allowed
        assert decision.rule.startswith("hard deny ")


def test_unknown_account_is_refused(table, tmp_path):
    decision = decide(table, "acme", "01-Projects/Tundra/x.md", "read", tmp_path)
    assert not decision.allowed and decision.rule == "unknown account acme"


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-sensitive filesystem")
def test_paths_compare_case_insensitively_off_linux(table, tmp_path):
    assert decide(table, "tundra", "01-projects/tundra/x.md", "write", tmp_path).allowed


NFC, NFD = "Caf\u00e9", "Cafe\u0301"


def _twin_table(tmp_path, notes: str, deny: str = "01-Projects/Nowhere") -> AccessTable:
    write_manifest(tmp_path, f"""
[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{{ zone = "professional/acme", allow = ["read", "write", "log"] }}]
deny = ["{deny}"]

[zones."professional/acme"]
notes = ["{notes}"]
""")
    return load_manifest(tmp_path).access


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
@pytest.mark.parametrize("entry", [NFC, NFD])
def test_a_denied_name_is_denied_in_both_unicode_forms_everywhere(tmp_path, monkeypatch, platform, entry):
    table = _twin_table(tmp_path, "01-Projects/Bakery", deny=f"01-Projects/Bakery/{entry}.md")
    monkeypatch.setattr(manifest.sys, "platform", platform)
    for name in (NFC, NFD):
        assert not decide(table, "acme", f"01-Projects/Bakery/{name}.md", "read", tmp_path).allowed
    assert decide(table, "acme", "01-Projects/Bakery/Cafe.md", "read", tmp_path).allowed


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
@pytest.mark.parametrize("entry,twin", [(NFC, NFD), (NFD, NFC)])
def test_a_granted_name_covers_its_twin_only_where_they_are_one_file(tmp_path, monkeypatch, platform, entry, twin):
    """Windows and Linux keep the two as two files: the other one is nobody's
    to read."""
    table = _twin_table(tmp_path, f"01-Projects/{entry}")
    monkeypatch.setattr(manifest.sys, "platform", platform)
    assert decide(table, "acme", f"01-Projects/{entry}/a.md", "read", tmp_path).allowed
    assert decide(table, "acme", f"01-Projects/{twin}/a.md", "read", tmp_path).allowed is (platform == "darwin")


SHARP, DOUBLE_S = "Stra\u00dfe", "Strasse"


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
@pytest.mark.parametrize("entry,twin", [(SHARP, DOUBLE_S), (DOUBLE_S, SHARP)])
def test_a_grant_covers_a_name_with_other_letters_only_where_they_are_one_file(tmp_path, monkeypatch, platform, entry, twin):
    table = _twin_table(tmp_path, f"01-Projects/{entry}")
    monkeypatch.setattr(manifest.sys, "platform", platform)
    assert decide(table, "acme", f"01-Projects/{entry}/a.md", "read", tmp_path).allowed
    assert decide(table, "acme", f"01-Projects/{twin}/a.md", "read", tmp_path).allowed is (platform == "darwin")


@pytest.mark.parametrize("platform", ["darwin", "win32"])
@pytest.mark.parametrize("entry,twin", [(SHARP, DOUBLE_S), (DOUBLE_S, SHARP), ("\u00c4pfel", "\u00e4PFEL"), ("Caf\u00e9", "CAFE\u0301")])
def test_a_refusal_covers_every_spelling_of_a_name_that_may_be_the_same(tmp_path, monkeypatch, platform, entry, twin):
    table = _twin_table(tmp_path, "01-Projects/Bakery", deny=f"01-Projects/Bakery/{entry}")
    monkeypatch.setattr(manifest.sys, "platform", platform)
    for name in (entry, twin):
        assert not decide(table, "acme", f"01-Projects/Bakery/{name}/a.md", "read", tmp_path).allowed
    assert decide(table, "acme", "01-Projects/Bakery/Other/a.md", "read", tmp_path).allowed


def test_a_project_is_not_loggable_while_a_hidden_note_has_its_name_in_the_other_form(tmp_path):
    """A Log line names its project by name only, so the account would read
    the hidden note's lines."""
    table = _twin_table(tmp_path, "01-Projects/Acme")
    project_note(tmp_path, f"01-Projects/Acme/{NFC}/{NFC}.md")
    view = AccountView("acme", table, tmp_path)
    assert view.projects() == [NFC] and decide_log(table, "acme", NFD, tmp_path).allowed
    project_note(tmp_path, f"02-Areas/{NFD}.md", "area")
    assert view.projects() == [] and not decide_log(table, "acme", NFC, tmp_path).allowed


@pytest.mark.parametrize("on_disk,entry", [(NFC, NFD), (NFD, NFC)])
def test_no_tool_shows_a_denied_note_however_its_name_is_spelled(tmp_path, reload_server, on_disk, entry):
    table = _twin_table(tmp_path, "01-Projects/Bakery", deny=f"01-Projects/Bakery/{entry}.md")
    folder = tmp_path / "01-Projects" / "Bakery"
    folder.mkdir(parents=True)
    (folder / f"{on_disk}.md").write_text("# Plan\nrye SECRET [[Open]]\n", encoding="utf-8")
    (folder / "Open.md").write_text(f"rye [[{NFC}]] [[{NFD}]] [x]({NFC}.md)\n", encoding="utf-8")
    approve(tmp_path)
    server = reload_server(ERUDITION_SCOPE="acme")
    view = AccountView("acme", table, tmp_path)
    for name in (NFC, NFD):
        rel = f"01-Projects/Bakery/{name}.md"
        assert server.read_note(rel).startswith("Refused: ")
        assert server.write_note(rel, "x", overwrite=True).startswith("Refused: ")
        with pytest.raises(reader.NoNote):
            reader.note(tmp_path, rel, view)
    assert server.list_notes() == "01-Projects/Bakery/Open.md"
    assert "SECRET" not in server.search_notes("rye") and "Open.md" in server.search_notes("rye")
    assert [hit["title"] for hit in reader.search(tmp_path, view, None, "rye")["results"]] == ["Open"]
    opened = reader.note(tmp_path, "01-Projects/Bakery/Open.md", view)
    assert opened["linked_from"] == [] and "'note'" not in str(opened["blocks"])


def _link_dir(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))  # type: ignore[attr-defined]
    else:
        os.symlink(target, link, target_is_directory=True)


def test_a_link_from_a_professional_folder_into_areas_is_refused(table, tmp_path):
    areas = tmp_path / "02-Areas"
    areas.mkdir()
    (areas / "secret.md").write_text("personal\n", encoding="utf-8")
    link = tmp_path / "01-Projects" / "Tundra" / "escape"
    link.parent.mkdir(parents=True)
    try:
        _link_dir(link, areas)
    except OSError as exc:
        pytest.skip(f"can't create a directory link here: {exc}")

    for action in ("read", "write"):
        assert not decide(table, "tundra", "01-Projects/Tundra/escape/secret.md", action, tmp_path).allowed
        assert not decide(table, "tundra", "01-Projects/Tundra/escape/new.md", action, tmp_path).allowed


def test_zone_of(table):
    assert zone_of(table, "01-Projects/Tundra/Amber/Amber.md") == "professional/tundra"
    assert zone_of(table, "Templates/Daily.md") == "shared/reference"
    assert zone_of(table, "01-Projects/Kestrel") == "shared/kestrel"
    assert zone_of(table, "01-Projects") == "personal"
    assert zone_of(table, "01-Projects/TundraOther/x.md") == "personal"


# --- v5 compatibility -------------------------------------------------------

ONE_SCOPE_MIGRATED = """
[hosts.winbox11]
account_config_dir.tundra = "C:/Users/me/.claude-work/.claude"

[access]
schema = 2

[zones."shared/reference"]
notes = ["Memory/writing.md", "Memory/working-style.md", "System/Note-Interface.md", "Templates"]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [{ zone = "professional/tundra", allow = ["read", "write", "log"] }, { zone = "shared/reference", allow = ["read"] }]
skills = ["eru-catchup", "eru-session-end", "eru-note", "tdd"]
claude_md = "System/Global-Claude-Setup/CLAUDE.scope.md"
"""


@pytest.mark.parametrize(("rel", "readable", "writable"), READABLE_WRITABLE_CASES)
def test_v5_parity_through_decide(tmp_path, rel, readable, writable):
    write_manifest(tmp_path, ONE_SCOPE_MIGRATED)
    table = load_manifest(tmp_path).access
    assert decide(table, "tundra", rel, "read", tmp_path).allowed is readable
    assert decide(table, "tundra", rel, "write", tmp_path).allowed is writable


def test_v5_log_name_collision_parity(tmp_path):
    write_manifest(tmp_path, ONE_SCOPE_MIGRATED)
    table = load_manifest(tmp_path).access
    project_note(tmp_path, "01-Projects/Tundra/Tundra.md")
    project_note(tmp_path, "01-Projects/Tundra/Website/Website.md")
    project_note(tmp_path, "01-Projects/Website/Website.md")
    assert decide_log(table, "tundra", "Tundra", tmp_path).allowed
    assert not decide_log(table, "tundra", "Website", tmp_path).allowed


# --- decide_log --------------------------------------------------------------


def test_decide_log(table, tmp_path):
    project_note(tmp_path, "01-Projects/Tundra/Tundra.md")
    project_note(tmp_path, "01-Projects/Tundra/Amber/Amber.md")
    project_note(tmp_path, "01-Projects/Kestrel/Kestrel.md")
    project_note(tmp_path, "01-Projects/Erudition/Erudition.md")
    project_note(tmp_path, "01-Projects/Tundra/Website/Website.md")
    project_note(tmp_path, "02-Areas/Website.md", note_type="area")

    assert decide_log(table, "tundra", "Tundra", tmp_path).allowed
    assert decide_log(table, "tundra", "amber", tmp_path).allowed
    assert decide_log(table, "tundra", "Kestrel", tmp_path).allowed
    assert decide_log(table, "personal", "Erudition", tmp_path).allowed

    refusals = [decide_log(table, "tundra", name, tmp_path) for name in ("Erudition", "Nope", "Website")]
    assert not any(d.allowed for d in refusals)
    assert {d.message for d in refusals} == {"tundra has no grant to log to this project"}
    assert {d.zone for d in refusals} == {None}


def test_decide_log_waits_out_a_project_note_mid_replace(table, tmp_path, monkeypatch):
    """A note another writer is replacing reads as a PermissionError for a
    moment on Windows (Python opens without FILE_SHARE_DELETE); the log grant
    must not read that as "not a project". The fake stands in for that
    sharing violation, raised by the first two reads of the note; it doesn't
    prove the real Windows timing (tests/test_concurrency_accounts.py races
    the real thing)."""
    project_note(tmp_path, "01-Projects/Kestrel/Kestrel.md")
    real_read_text, refusals = Path.read_text, []

    def read_text(self, *args, **kwargs):
        if self.name == "Kestrel.md" and len(refusals) < 2:
            refusals.append(self)
            raise PermissionError(13, "The process cannot access the file", str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(access.sys, "platform", "win32")
    monkeypatch.setattr(lint, "is_junction", lambda path: False)
    assert decide_log(table, "tundra", "Kestrel", tmp_path).allowed
    assert len(refusals) == 2


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="mode 000 blocks reads only for a non-root POSIX user")
def test_an_unreadable_note_costs_no_wait_off_windows(table, tmp_path):
    """Only Windows refuses a read while another writer replaces the note, so
    elsewhere an unreadable note is "not a project" at once: one such note
    must not hold up every log decision."""
    project_note(tmp_path, "01-Projects/Kestrel/Kestrel.md")
    project_note(tmp_path, "01-Projects/Locked/Locked.md")
    locked = tmp_path / "01-Projects/Locked/Locked.md"
    locked.chmod(0)
    try:
        started = time.monotonic()
        assert decide_log(table, "tundra", "Kestrel", tmp_path).allowed
        assert time.monotonic() - started < 1.0
    finally:
        locked.chmod(0o644)


def test_decide_log_needs_the_log_grant(tmp_path):
    write_manifest(tmp_path, PLAN_EXAMPLE.replace(
        '{ zone = "shared/kestrel",         allow = ["read", "write", "log"] }',
        '{ zone = "shared/kestrel", allow = ["read", "write"] }',
    ))
    table = load_manifest(tmp_path).access
    project_note(tmp_path, "01-Projects/Kestrel/Kestrel.md")
    assert not decide_log(table, "tundra", "Kestrel", tmp_path).allowed


def test_decide_log_ignores_a_note_that_is_not_a_project(table, tmp_path):
    project_note(tmp_path, "01-Projects/Tundra/Brand/Brand.md", note_type="resource")
    assert not decide_log(table, "tundra", "Brand", tmp_path).allowed


# --- remotes and repos -------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:Tundra/Amber.git",
        "https://github.com/Tundra/Amber",
        "https://github.com/tundra/Amber.git",
        "ssh://git@github.com/Tundra/Amber",
        "ssh://git@GitHub.com:22/Tundra/Amber.git/",
    ],
)
def test_normalise_remote_forms_agree(url):
    remote = normalise_remote(url)
    assert remote is not None
    assert (remote.host, remote.owner, remote.repo) == ("github.com", "tundra", "Amber")


def test_normalise_remote_alias_host_and_unparseable():
    remote = normalise_remote("git@github-work:Tundra/Amber.git")
    assert remote is not None and (remote.host, remote.owner, remote.via_ssh) == ("github-work", "tundra", True)
    assert normalise_remote("/srv/git/repo.git") is None
    assert normalise_remote("") is None
    assert normalise_remote("https://github.com/onlyowner") is None


@pytest.mark.parametrize(
    ("folder", "remote", "expected"),
    [
        ("Amber", "git@github.com:Tundra/Amber.git", "professional/tundra"),
        ("Amber", "https://github.com/tundra/Amber", "professional/tundra"),
        ("JAT", "https://github.com/Ralf090102/JAT", "personal"),
        ("JAT", "git@github-personal:Ralf090102/JAT.git", "personal"),
        ("Kestrel", "https://github.com/Ralf090102/Kestrel", "shared/kestrel"),
        ("Kestrel", "git@github.com:Tundra/Kestrel.git", "shared/kestrel"),
        ("Scratch", None, "personal"),
        ("Lib", "https://github.com/someone/lib", None),
        ("X", "https://github.com/tundrafolk/x", None),
        ("Mirror", "https://gitlab.com/Tundra/x", None),
        ("Erudition", "https://github.com/someone/fork", "personal"),
    ],
)
def test_repo_zone(table, tmp_path, folder, remote, expected):
    project_note(tmp_path, "01-Projects/Erudition/Erudition.md")
    zone = repo_zone(
        table, PROJECTS / folder / "sub", remote, PROJECTS,
        automation_projects={"Erudition": "Erudition"}, vault=tmp_path,
    )
    assert zone == expected


def test_repo_outside_projects_root_is_unjudged(table):
    assert repo_zone(table, Path("/elsewhere/Scratch"), None, PROJECTS) is None
    assert repo_zone(table, Path("/elsewhere/Amber"), "git@github.com:Tundra/Amber.git", PROJECTS) is None
    assert repo_zone(table, PROJECTS, None, PROJECTS) is None


def test_automation_mapping_to_a_professional_note_is_not_personal(table, tmp_path):
    project_note(tmp_path, "01-Projects/Tundra/Amber/Amber.md")
    zone = repo_zone(
        table, PROJECTS / "AmberFork", "https://github.com/someone/x", PROJECTS,
        automation_projects={"AmberFork": "Amber"}, vault=tmp_path,
    )
    assert zone is None


def test_folder_name_claim_beats_remote_claim(tmp_path):
    write_manifest(tmp_path, PLAN_EXAMPLE.replace('repos = ["Kestrel"]', 'repos = ["Amber"]'))
    table = load_manifest(tmp_path).access
    assert repo_zone(table, PROJECTS / "Amber", "git@github.com:Tundra/Amber.git", PROJECTS) == "shared/kestrel"
    write_manifest(tmp_path, PLAN_EXAMPLE.replace('"github.com/Tundra/"', '"github.com/Tundra/Amber.git"'))
    table = load_manifest(tmp_path).access
    assert repo_zone(table, PROJECTS / "X", "git@github.com:Tundra/Amber.git", PROJECTS) == "professional/tundra"


def test_alias_host_matches_a_prefix_only_when_ssh_resolves_it(table, monkeypatch):
    calls: list[str] = []

    def fake(alias: str) -> str | None:
        calls.append(alias)
        return {"github-work": "user git\nhostname github.com\nport 22\n"}.get(alias)

    monkeypatch.setattr(access, "_ssh_config", fake)
    url = "git@github-work:Tundra/Amber.git"
    assert repo_zone(table, PROJECTS / "Amber", url, PROJECTS) == "professional/tundra"
    assert repo_zone(table, PROJECTS / "Amber2", url, PROJECTS) == "professional/tundra"
    assert calls == ["github-work"]
    assert repo_zone(table, PROJECTS / "Other", "git@github-other:Tundra/x.git", PROJECTS) is None


def test_alias_without_ssh_binary_never_matches(table, monkeypatch):
    monkeypatch.setattr(access.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("ssh")))
    monkeypatch.setattr(access, "_ssh_config", REAL_SSH_CONFIG)
    assert repo_zone(table, PROJECTS / "Amber", "git@github-work:Tundra/Amber.git", PROJECTS) is None


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-sensitive filesystem")
def test_folder_claim_is_case_insensitive_off_linux(table):
    assert repo_zone(table, PROJECTS / "kestrel", "https://github.com/someone/x", PROJECTS) == "shared/kestrel"


# --- canonical -----------------------------------------------------------------


def test_canonical_ignores_key_order_path_spelling_and_remote_form(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write_manifest(a, PLAN_EXAMPLE)
    reordered = (
        PLAN_EXAMPLE
        .replace('remotes = ["github.com/Tundra/"]', 'remotes = ["https://GitHub.com/tundra"]')
        .replace('notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]', 'notes = ["00-Inbox/Tundra/", "./01-Projects/Tundra"]')
        .replace('label = "Tundra"\n', "")
        .replace('[zones."professional/tundra"]\n', '[zones."professional/tundra"]\nlabel = "Tundra"\n')
    )
    write_manifest(b, reordered)
    first, second = canonical(load_manifest(a).access), canonical(load_manifest(b).access)
    assert isinstance(first, bytes) and first == second
    write_manifest(b, PLAN_EXAMPLE.replace('allow = ["read"] }', 'allow = ["read", "write"] }'))
    assert canonical(load_manifest(b).access) != first


# --- validation ---------------------------------------------------------------

ACCOUNT = '[accounts.acme]\nconfig_dir = "~/.claude-acme"\n'


def _manifest(body: str) -> str:
    return "[access]\nschema = 2\n" + body


@pytest.mark.parametrize(
    ("body", "names"),
    [
        ('[zones."acme"]\nnotes = ["A"]\n', "acme"),
        ('[zones."employer/acme"]\nnotes = ["A"]\n', "employer/acme"),
        ('[zones."shared/Acme"]\nnotes = ["A"]\n', "shared/Acme"),
        ('[zones."personal"]\nnotes = ["A"]\n', "personal"),
        ('[zones."shared/a"]\nnotes = ["."]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = [""]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = ["/abs/A"]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = ["C:/A"]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = ["A/../B"]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = ["System"]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = ["System/access.lock"]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = [".erudition/x"]\n', "shared/a"),
        ('[zones."shared/a"]\nnotes = ["A"]\n[zones."shared/b"]\nnotes = ["A/B"]\n', "shared/b"),
        ('[zones."shared/a"]\nnotes = ["A"]\n[zones."shared/b"]\nnotes = ["A"]\n', "shared/b"),
        ('[zones."shared/a"]\nrepos = ["Kestrel"]\n[zones."shared/b"]\nrepos = ["Kestrel"]\n', "Kestrel"),
        ('[zones."shared/a"]\nremotes = ["github.com/Org/"]\n[zones."shared/b"]\nremotes = ["github.com/org/repo"]\n',
         "github.com/org"),
        ('[zones."shared/a"]\nremotes = ["github.com/Org/"]\n[zones."shared/b"]\nremotes = ["github.com/org"]\n',
         "github.com/org"),
        ('[zones."shared/a"]\nremotes = ["github.com"]\n', "shared/a"),
        ('[zones."shared/a"]\nrepos = ["a/b"]\n', "shared/a"),
        (ACCOUNT + 'grants = [{ zone = "shared/x", allow = ["read"] }]\n', "shared/x"),
        (ACCOUNT + 'grants = [{ zone = "personal", allow = ["read"] }]\n[zones."shared/a"]\nnotes = ["A"]\n', "personal"),
        (ACCOUNT + 'grants = [{ zone = "shared/a", allow = ["delete"] }]\n[zones."shared/a"]\nnotes = ["A"]\n', "delete"),
        (ACCOUNT + 'grants = [{ zone = "shared/a", allow = ["read"], until = "x" }]\n[zones."shared/a"]\nnotes = ["A"]\n',
         "until"),
        (ACCOUNT + 'deny = ["."]\n', "acme"),
        (ACCOUNT + 'deny = ["../x"]\n', "acme"),
        (ACCOUNT + 'deny = ["System/machines.toml"]\n', "acme"),
        (ACCOUNT + 'github = ["Someone"]\n', "acme"),
        (ACCOUNT + 'colour = "red"\n', "colour"),
        ('[accounts.Acme]\nconfig_dir = "~/x"\n', "Acme"),
        ('[accounts.foreign]\nconfig_dir = "~/x"\n', "foreign"),
        ('[accounts.me]\nconfig_dir = "~/.claude"\n', "me"),
        ('[accounts.personal]\ngrants = []\n', "personal"),
        (ACCOUNT + '[accounts.beta]\nconfig_dir = "~/.claude-acme"\n', "beta"),
        (ACCOUNT + '[accounts.beta]\nconfig_dir = "~/.claude-beta"\n'
         '[hosts.box]\naccount_config_dir.beta = "~/.claude-acme"\n', "box"),
        ('[zones."shared/a"]\nnotes = ["A"]\ncolour = "red"\n', "colour"),
        (ACCOUNT + '[hosts.box]\naccount_config_dir.acme = "~/.claude"\n', "box"),
        ('[accounts.personal]\nconfig_dir = "~/elsewhere"\n[accounts.me]\nconfig_dir = "~/.claude"\n',
         "its ID must be `personal`"),
        (ACCOUNT + 'deny = "Private"\n', "acme.deny"),
        (ACCOUNT + 'deny = [5]\n', "acme.deny"),
        ('[accounts]\nskill = ["x"]\n', "skill"),
        (ACCOUNT + 'grants = 5\n', "acme.grants"),
        (ACCOUNT + 'grants = [{ zone = "shared/a", allow = ["read"] }, { zone = "shared/a", allow = ["write"] }]\n'
         '[zones."shared/a"]\nnotes = ["A"]\n', "two grants"),
        (ACCOUNT + 'grants = [{ zone = "shared/a" }]\n[zones."shared/a"]\nnotes = ["A"]\n', "non-empty allow"),
        (ACCOUNT + 'grants = [{ zone = "shared/a", allow = [] }]\n[zones."shared/a"]\nnotes = ["A"]\n', "non-empty allow"),
        ('[accounts.acme]\nconfig_dir = ""\n', "config_dir"),
        (ACCOUNT + 'skills = "abc"\n', "acme.skills"),
    ],
)
def test_invalid_access_raises_naming_the_entry(tmp_path, body, names):
    write_manifest(tmp_path, _manifest(body))
    with pytest.raises(ManifestError) as excinfo:
        load_manifest(tmp_path)
    assert names in str(excinfo.value)


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("[access]\nschema = 1\n", "schema"),
        ("[access]\n", "schema"),
        ("[access]\nschema = 2\nextra = 1\n", "extra"),
        ('[access]\nschema = 2\n[scopes.acme]\nnotes = ["A"]\n', "scopes"),
        ('[zones."shared/a"]\nnotes = ["A"]\n', "[access]"),
        ('[accounts.acme]\nconfig_dir = "~/x"\n', "[access]"),
        ("access = 2\n", "access must be a table"),
    ],
)
def test_invalid_top_level_raises(tmp_path, text, names):
    write_manifest(tmp_path, text)
    with pytest.raises(ManifestError) as excinfo:
        load_manifest(tmp_path)
    assert names in str(excinfo.value)


def test_hard_deny_cant_be_granted_through_a_zone(tmp_path):
    write_manifest(tmp_path, _manifest(
        ACCOUNT + 'grants = [{ zone = "shared/x", allow = ["read", "write"] }]\n'
        '[zones."shared/x"]\nnotes = ["System/access.lock"]\n'
    ))
    with pytest.raises(ManifestError, match="shared/x"):
        load_manifest(tmp_path)


def test_load_access_refuses_the_0_6_x_format_without_a_path():
    with pytest.raises(ManifestError) as excinfo:
        access.load_access({"scopes": {}}, {})
    assert str(excinfo.value).startswith("[scopes] is the 0.6.x format, which erudition 0.12 no longer reads.")
    with pytest.raises(ManifestError) as excinfo:
        access.load_access({"access": {"schema": 2}}, {"box": {"scope_config_dir": {"acme": "~/x"}}})
    assert str(excinfo.value) == "scope_config_dir is the 0.6.x key; rename it to account_config_dir."


def test_valid_edge_cases_load(tmp_path):
    write_manifest(tmp_path, _manifest(
        ACCOUNT + '[zones."shared/empty"]\nnotes = ["Not/Yet/There"]\n'
        '[accounts.personal]\ngithub = ["Me"]\n'
    ))
    table = load_manifest(tmp_path).access
    assert table.accounts["acme"].grants == ()
    assert not decide(table, "acme", "Not/Yet/There/x.md", "read", tmp_path).allowed
    write_manifest(tmp_path, _manifest("[accounts.a]\n[accounts.b]\n"))
    assert set(load_manifest(tmp_path).access.accounts) == {"personal", "a", "b"}


# --- review fixes (PR #51) -----------------------------------------------------


def test_a_symlink_loop_is_refused_not_raised(table, tmp_path):
    folder = tmp_path / "01-Projects" / "Tundra"
    folder.mkdir(parents=True)
    try:
        os.symlink(folder / "loop", folder / "loop")
    except OSError as exc:
        pytest.skip(f"can't create a symlink here: {exc}")
    assert not decide(table, "tundra", "01-Projects/Tundra/loop", "read", tmp_path).allowed
    assert repo_zone(table, folder / "loop", None, tmp_path / "elsewhere") is None


def test_repo_under_a_symlinked_projects_root_is_judged(table, tmp_path):
    physical = tmp_path / "Data" / "GitHub"
    (physical / "Kestrel").mkdir(parents=True)
    linked = tmp_path / "GitHub"
    try:
        os.symlink(physical, linked, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"can't create a symlink here: {exc}")
    assert repo_zone(table, physical / "Kestrel", None, linked) == "shared/kestrel"
    assert repo_zone(table, linked / "Kestrel", None, physical) == "shared/kestrel"


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-sensitive filesystem")
def test_config_folder_case_variants_collide_off_linux(tmp_path):
    write_manifest(tmp_path, _manifest('[accounts.acme]\nconfig_dir = "~/.Claude"\n'))
    with pytest.raises(ManifestError, match="acme"):
        load_manifest(tmp_path)


def test_same_name_notes_inside_one_zone_still_log(table, tmp_path):
    project_note(tmp_path, "01-Projects/Tundra/Kestrel2/Kestrel2.md")
    project_note(tmp_path, "01-Projects/Tundra/Archive/Kestrel2.md", note_type="resource")
    assert decide_log(table, "tundra", "Kestrel2", tmp_path).allowed
    project_note(tmp_path, ".trash/Kestrel2.md", note_type="area")
    assert decide_log(table, "tundra", "Kestrel2", tmp_path).allowed
    project_note(tmp_path, "02-Areas/Kestrel2.md", note_type="area")
    assert not decide_log(table, "tundra", "Kestrel2", tmp_path).allowed


def test_a_symlinked_project_folder_is_found_like_v5(table, tmp_path):
    real = tmp_path / "01-Projects" / "Tundra" / "Real"
    project_note(tmp_path, "01-Projects/Tundra/Real/Linked.md")
    try:
        os.symlink(real, tmp_path / "01-Projects" / "Tundra" / "Linked", target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"can't create a symlink here: {exc}")
    assert decide_log(table, "tundra", "Linked", tmp_path).allowed


def test_a_remote_host_starting_with_dash_is_never_passed_to_ssh(table, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(access, "_ssh_config", lambda alias: calls.append(alias))
    assert normalise_remote("-Fcfg:tundra/x") is None
    assert repo_zone(table, PROJECTS / "X", "-Fcfg:tundra/x", PROJECTS) == access.PERSONAL
    assert calls == []


def test_ssh_g_gets_the_alias_after_double_dash(monkeypatch):
    monkeypatch.setattr(access.programs, "require", "/bin/{}".format)
    seen: list[list[str]] = []

    def fake_run(argv, **kwargs):
        seen.append(argv)
        raise FileNotFoundError("ssh")

    monkeypatch.setattr(access.subprocess, "run", fake_run)
    assert REAL_SSH_CONFIG("github-work") is None
    assert seen == [["/bin/ssh", "-G", "--", "github-work"]]


def test_without_ssh_an_alias_is_not_resolved(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert REAL_SSH_CONFIG("github-work") is None


def test_two_zones_matching_one_remote_through_an_alias_leave_it_unjudged(tmp_path, monkeypatch):
    write_manifest(tmp_path, PLAN_EXAMPLE.replace(
        '[zones."shared/kestrel"]\nnotes = ["01-Projects/Kestrel"]\n',
        '[zones."shared/kestrel"]\nnotes = ["01-Projects/Kestrel"]\nremotes = ["github-work/tundra/"]\n',
    ))
    table = load_manifest(tmp_path).access
    monkeypatch.setattr(access, "_ssh_config", lambda alias: "hostname github.com\n")
    assert repo_zone(table, PROJECTS / "X", "git@github-work:Tundra/x.git", PROJECTS) is None


def test_a_host_override_for_an_unknown_account_is_rejected(tmp_path):
    write_manifest(tmp_path, PLAN_EXAMPLE.replace("account_config_dir.tundra", "account_config_dir.tuncrap"))
    with pytest.raises(ManifestError, match="tuncrap"):
        load_manifest(tmp_path)


def test_canonical_dedupes_lists(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write_manifest(a, PLAN_EXAMPLE)
    write_manifest(b, PLAN_EXAMPLE.replace(
        'deny = ["01-Projects/Tundra/Secret"]', 'deny = ["01-Projects/Tundra/Secret", "01-Projects/Tundra/Secret/"]'
    ))
    assert canonical(load_manifest(a).access) == canonical(load_manifest(b).access)


@pytest.mark.parametrize("is_scanned", [True, False])
def test_projects_that_cant_be_read_are_told_for_what_the_account_may_log_to(table, tmp_path, held, is_scanned):
    for rel in ("Tundra/Tundra.md", "Tundra/Amber/Amber.md", "Tundra/Brand/Brand.md", "Erudition/Erudition.md", "Tundra/Amber/Deep/Deep.md"):
        project_note(tmp_path, f"01-Projects/{rel}")
    for name in ("Tundra.md", "Amber.md", "Erudition.md", "Deep.md"):
        held.add(name)
    view = access.AccountView("tundra", table, tmp_path, vaultscan.Kept(tmp_path).scan() if is_scanned else None)
    assert (list(view.unread_projects()), view.projects()) == (["Tundra", "Amber"], ["Brand"])


def test_account_view_folders_and_projects(table, tmp_path):
    view = access.AccountView("tundra", table, tmp_path)
    assert view.covers_folder("01-Projects/Tundra/Sub") == "inside"
    assert view.covers_folder("../x") == "outside"
    (tmp_path / "01-Projects/Tundra").mkdir(parents=True)
    (tmp_path / "01-Projects/Tundra/Tundra.md").write_bytes(b"---\ntype: project\n---\n\xff\n")
    assert view.projects() == []
    project_note(tmp_path, "01-Projects/Tundra/Tundra.md")
    assert view.projects() == ["Tundra"]
    project_note(tmp_path, "02-Areas/Tundra.md", note_type="area")
    assert view.projects() == []
