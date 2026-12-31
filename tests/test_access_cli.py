"""`erudition access` and `erudition zone` (v6 ticket 05), run as subprocesses
with no terminal on stdin."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from access_world import HOST, OLD, ROOT_FIXTURES, TAGGED, TODAY, build, cli, env, git, make_repo, tree

from erudition import access, access_cli, denyrules, refusals
from erudition.access import write_lock
from erudition.manifest import load_manifest

MIGRATED_FIXTURE = ROOT_FIXTURES / "v6_manifest" / "machines.toml"


def _ok(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.fixture
def world(tmp_path):
    return build(tmp_path)


@pytest.fixture
def approved(world):
    _ok(cli(world, "access", "approve", "--yes"))
    return world


def test_approve_without_a_terminal_exits_2_and_writes_nothing(world):
    result = cli(world, "access", "approve")
    assert result.returncode == 2
    assert "first approval" in result.stdout and "rerun with --yes" in result.stdout
    assert not (world.vault / access.LOCK_PATH).exists()


def test_approve_writes_a_lock_whose_hash_matches_canonical(world):
    out = _ok(cli(world, "access", "approve", "--yes"))
    table = load_manifest(world.vault).access
    sha = hashlib.sha256(access.canonical(table)).hexdigest()
    lock = tomllib.loads((world.vault / access.LOCK_PATH).read_text(encoding="utf-8"))
    assert lock["sha256"] == sha and f"sha256 {sha[:12]}" in out
    assert access.canonical(access.load_lock(world.vault)) == access.canonical(table)


def test_approve_prints_one_line_per_change(approved):
    _ok(cli(approved, "zone", "revoke", "tundra", "shared/kestrel", "write"))
    text = approved.manifest.read_text(encoding="utf-8")
    text = text.replace('notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]',
                        'notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]\nremotes = ["github.com/acme"]')
    approved.manifest.write_text(text + '\n[zones."professional/smoke"]\nnotes = ["01-Projects/Smoke"]\n', encoding="utf-8")
    lock = (approved.vault / access.LOCK_PATH).read_bytes()
    result = cli(approved, "access", "approve")
    assert result.returncode == 2
    lines = result.stdout.splitlines()[:-1]
    assert sorted(lines) == sorted([
        "~ grant tundra shared/kestrel read,write,log -> read,log",
        "+ zone professional/smoke",
        "+ notes professional/smoke 01-Projects/Smoke",
        "~ remotes professional/tundra none -> github.com/acme",
    ])
    assert (approved.vault / access.LOCK_PATH).read_bytes() == lock


def test_approve_with_nothing_changed_says_so(approved):
    assert "already approved" in _ok(cli(approved, "access", "approve"))
    code, text = approved.code.as_posix(), approved.manifest.read_text(encoding="utf-8")
    approved.manifest.write_text(text.replace(f"projects_root = '{code}'", f"projects_root = '{code}2'"), encoding="utf-8")
    assert f"~ projects_root {HOST} {code} -> {code}2" in _ok(cli(approved, "access", "approve", "--yes"))
    assert access.canonical(access.load_lock(approved.vault)) == access.canonical(load_manifest(approved.vault).access)
    approved.manifest.write_text(text.replace(f"projects_root = '{code}'", 'account_config_dir.tundra = "~/x"'),
                                 encoding="utf-8")
    out = cli(approved, "access", "approve").stdout
    assert f"~ projects_root {HOST} {code}2 -> none" in out and f"~ host_config_dirs tundra none -> {HOST}=~/x" in out


def test_approve_from_a_work_config_folder_refuses(approved):
    lock = (approved.vault / access.LOCK_PATH).read_bytes()
    result = cli(approved, "access", "approve", "--yes", CLAUDE_CONFIG_DIR=str(approved.work_config))
    assert result.returncode == 1 and "only the personal account" in result.stdout and "tundra" in result.stdout
    assert (approved.vault / access.LOCK_PATH).read_bytes() == lock


def test_approve_calls_regenerate_once_with_the_lock_hash(world, monkeypatch):
    for key, value in env(world).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    calls = []
    monkeypatch.setattr(denyrules, "regenerate", lambda *args: calls.append(args) or denyrules.Rewritten([], {}))
    write_lock = access.write_lock

    def refused(*_args):
        raise access.AccessRefused("only the personal account can approve access", "current account: tundra")

    monkeypatch.setattr(access, "write_lock", refused)
    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.approve(world.vault, yes=True)
    assert str(caught.value) == "Refused: only the personal account can approve access (current account: tundra)"
    assert calls == [] and not (world.vault / access.LOCK_PATH).exists()
    monkeypatch.setattr(access, "write_lock", write_lock)
    access_cli.approve(world.vault, yes=True)
    table = load_manifest(world.vault).access
    assert [call[:4] for call in calls] == [(world.vault, table, hashlib.sha256(access.canonical(table)).hexdigest(), HOST)]


def test_show_lists_zones_lock_and_the_path_decision(approved):
    out = _ok(cli(approved, "access", "show", "tundra", "--path", "Memory/user_profile.md"))
    assert "  professional/tundra (read, write, log): notes 01-Projects/Tundra, 00-Inbox/Tundra" in out
    assert "Commits to: repos Kestrel" in out
    assert "Lock: matches the live table" in out
    decision = access.decide(load_manifest(approved.vault).access, "tundra", "Memory/user_profile.md", "read",
                             approved.vault)
    assert f"  read ✗ zone {decision.zone}: {decision.rule}" in out
    assert "Refusals (last 7 days): 0" in out
    assert "Zones: every zone (the personal account holds every grant)" in _ok(cli(approved, "access", "show", "personal"))


OPEN = "No zone claims these repos of this machine, so tundra can read, change and push them, a .env file in one too: "


def _unclaimed(world, name):
    make_repo(world.code / name, {"README.md": name})
    git(world.code / name, "remote", "add", "origin", f"https://github.com/somebody/{name}.git")


def test_show_names_the_repos_that_are_open_since_no_zone_claims_them(approved):
    assert OPEN not in _ok(cli(approved, "access", "show", "tundra")), "every repo here is claimed or the person's own"
    make_repo(approved.code / "no-origin", {"README.md": "mine"})
    for name in ("oak", "elm"):
        _unclaimed(approved, name)
    lines = _ok(cli(approved, "access", "show", "tundra")).splitlines()
    assert [line for line in lines if line.startswith("No zone")] == [
        f"{OPEN}elm, oak. A zone that claims one (`erudition zone add … --repos <folder>`) closes it to every account without a grant on it."]
    assert "oak" not in _ok(cli(approved, "access", "show", "personal"))


def test_show_judges_open_repos_by_what_is_approved(approved):
    """A zone that waits for its approval closes nothing yet."""
    _unclaimed(approved, "oak")
    _ok(cli(approved, "zone", "add", "professional/oak", "--repos", "oak"))
    assert f"{OPEN}oak. " in _ok(cli(approved, "access", "show", "tundra"))
    _ok(cli(approved, "access", "approve", "--yes"))
    assert OPEN not in _ok(cli(approved, "access", "show", "tundra"))


def test_show_says_when_it_cant_tell_which_repos_are_open(approved, monkeypatch):
    for key, value in env(approved).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)

    def refused(root):
        raise denyrules.DenyRulesError(f"can't read {root}: refused")

    monkeypatch.setattr(denyrules, "survey", refused)
    out = access_cli.show(approved.vault, "tundra")
    assert f"\nCan't tell which repos of this machine no zone claims: can't read {approved.code}: refused\n" in out


def test_show_counts_refusals_by_rule_and_path(approved):
    for path in ("Memory/user_profile.md", "Memory/user_profile.md", "02-Areas/Fitness/Fitness.md"):
        refusals.record(approved.vault, account="tundra", action="read", path=path, zone=None, rule="no grant",
                        surface="read_note")
    out = _ok(cli(approved, "access", "show", "tundra"))
    assert "Refusals (last 7 days): 3" in out and "  3 × no grant" in out
    assert "top paths: Memory/user_profile.md (2), 02-Areas/Fitness/Fitness.md (1)" in out


def test_show_says_when_the_lock_is_behind(approved):
    _ok(cli(approved, "zone", "revoke", "tundra", "shared/kestrel"))
    assert "Lock: access table changed" in _ok(cli(approved, "access", "show", "tundra"))


def test_show_without_a_lock_says_nothing_is_approved(world):
    out = _ok(cli(world, "access", "show", "tundra"))
    assert "Lock: missing: run `erudition access approve`" in out


def test_show_from_a_work_account_refuses(approved):
    result = cli(approved, "access", "show", "tundra", CLAUDE_CONFIG_DIR=str(approved.work_config))
    assert result.returncode == 1 and "only the personal account" in result.stdout
    assert "professional/tundra" not in result.stdout


@pytest.mark.parametrize("command", [
    ("access", "suggest", "shared/kestrel"),
    ("zone", "add", "shared/new", "--notes", "01-Projects/Orion", "--yes"),
    ("access", "purge", "tundra", "--apply", "--yes"),
])
def test_changing_commands_refuse_a_work_account(approved, command):
    before = tree(approved.vault)
    result = cli(approved, *command, CLAUDE_CONFIG_DIR=str(approved.work_config))
    assert result.returncode == 1 and "only the personal account" in result.stdout
    assert tree(approved.vault) == before


def test_scope_add_writes_tables_that_validate(world):
    (world.vault / "Templates/Project.md").unlink()
    out = _ok(cli(world, "scope", "add", "Acme"))
    assert "erudition access approve" in out
    data = tomllib.loads(world.manifest.read_text(encoding="utf-8"))
    access.load_access({k: data[k] for k in ("access", "accounts", "zones")}, {})
    assert data["accounts"]["acme"] == {
        "config_dir": "~/.claude-acme/.claude",
        "grants": [{"zone": "professional/acme", "allow": ["read", "write", "log"]},
                   {"zone": "shared/reference", "allow": ["read"]}],
    }
    assert data["zones"]["professional/acme"] == {"notes": ["01-Projects/Acme", "00-Inbox/Acme"]}
    assert (world.vault / "01-Projects/Acme/Acme.md").is_file() and (world.vault / "00-Inbox/Acme/.gitkeep").is_file()
    assert world.manifest.read_text(encoding="utf-8").startswith("# Machine manifest: this comment stays.\n")
    assert (world.vault / "01-Projects/Acme/Acme.md").read_text(encoding="utf-8") == (
        "---\ntype: project\nstatus: building\n---\n\n# Acme\n")


def test_scope_add_creates_shared_reference_when_missing(world):
    text = world.manifest.read_text(encoding="utf-8")
    text = text.replace('  { zone = "shared/reference", allow = ["read"] },\n', "")
    text = text.replace('[zones."shared/reference"]\nnotes = ["Memory/writing.md", "Templates"]\n\n', "")
    world.manifest.write_text(text, encoding="utf-8")
    _ok(cli(world, "scope", "add", "Acme"))
    data = tomllib.loads(world.manifest.read_text(encoding="utf-8"))
    assert data["zones"]["shared/reference"] == {"notes": ["Memory/writing.md", "Templates"]}


def test_scope_add_twice_is_a_no_op(world):
    _ok(cli(world, "scope", "add", "Acme"))
    before = world.manifest.read_bytes()
    assert _ok(cli(world, "scope", "add", "Acme")).strip() == "Account 'acme' already exists."
    assert world.manifest.read_bytes() == before


NO_SCOPES = (
    "[scopes] is the 0.6.x format, which erudition 0.12 no longer reads. "
    "Install erudition-mcp==0.11.0, run its access migrate command, then upgrade."
)


@pytest.mark.parametrize("command", [
    ("scope", "add", "Acme"),
    ("zone", "add", "shared/kestrel", "--notes", "01-Projects/Kestrel", "--yes"),
    ("zone", "grant", "tundra", "shared/kestrel", "read", "--yes"),
    ("zone", "revoke", "tundra", "shared/kestrel"),
    ("access", "suggest", "shared/kestrel"),
    ("access", "approve", "--yes"),
    ("access", "show", "tundra"),
])
def test_a_command_on_a_0_6_x_manifest_is_refused_and_changes_nothing(world, command):
    world.manifest.write_text(
        '[scopes]\nshared = ["Memory/writing.md"]\n\n[scopes.tundra]\nnotes = ["01-Projects/Tundra"]\n', encoding="utf-8")
    before = world.manifest.read_bytes()
    result = cli(world, *command)
    assert result.returncode == 1
    assert result.stdout.strip().removeprefix("Nothing approved: ") == f"{world.manifest}: {NO_SCOPES}"
    assert world.manifest.read_bytes() == before and not (world.vault / "System/access.lock").exists()


def test_scope_show_and_export_alias_access(approved, tmp_path):
    assert _ok(cli(approved, "scope", "show", "tundra")) == _ok(cli(approved, "access", "show", "tundra"))
    _ok(cli(approved, "scope", "export", "tundra", "--out", str(tmp_path / "a")))
    _ok(cli(approved, "access", "export", "professional/tundra", str(tmp_path / "b")))
    assert set(tree(tmp_path / "a")) == set(tree(tmp_path / "b"))


def test_export_takes_the_zone_its_log_and_notes_the_account_touched(approved, tmp_path):
    personal = approved.vault / "Scratch" / "idea.md"
    personal.parent.mkdir()
    personal.write_text("---\ntouched_by: [tundra]\n---\n\n# Idea\n", encoding="utf-8")
    out = tmp_path / "export"
    assert f"Exported professional/tundra to {out}: " in _ok(cli(approved, "access", "export", "professional/tundra", str(out)))
    files = set(tree(out))
    assert {"01-Projects/Tundra/Tundra.md", "01-Projects/Tundra/Amber/Amber.md",
            "Scratch/idea.md", "Log.md", "README.md"} <= files
    assert "01-Projects/Kestrel/decks.md" not in files
    assert not any(f.startswith(("02-Areas", "Memory", "01-Projects/Orion")) for f in files)
    log = (out / "Log.md").read_text(encoding="utf-8")
    assert "[[Amber]] fixed deploy" in log and "[[Tundra]] kickoff" in log
    assert "Fitness" not in log and "[[Kestrel]]" not in log


def test_export_of_a_shared_zone_leaves_out_another_shared_zones_touched_notes(approved, tmp_path):
    other = approved.vault / "01-Projects/Other/notes.md"
    other.parent.mkdir(parents=True)
    other.write_text("---\ntouched_by: [tundra]\n---\n\n# Other\n", encoding="utf-8")
    personal = approved.vault / "Scratch" / "idea.md"
    personal.parent.mkdir()
    personal.write_text("---\ntouched_by: [tundra]\n---\n\n# Idea\n", encoding="utf-8")
    _ok(cli(approved, "zone", "add", "shared/other", "--notes", "01-Projects/Other"))
    _ok(cli(approved, "zone", "grant", "tundra", "shared/other", "read"))
    _ok(cli(approved, "access", "approve", "--yes"))
    out = tmp_path / "export"
    _ok(cli(approved, "access", "export", "shared/kestrel", str(out)))
    files = set(tree(out))
    assert {"01-Projects/Kestrel/Kestrel.md", "01-Projects/Kestrel/decks.md", "Scratch/idea.md"} <= files
    assert "01-Projects/Other/notes.md" not in files
    assert not any(f.startswith("01-Projects/Tundra") for f in files)
    assert "[[Kestrel]] added a deck" in (out / "Log.md").read_text(encoding="utf-8")


def test_export_into_the_vault_refuses(approved):
    result = cli(approved, "access", "export", "professional/tundra", str(approved.vault / "out"))
    assert result.returncode == 1 and "inside the vault" in result.stdout
    result = cli(approved, "access", "export", "shared/nope", str(approved.vault.parent / "out"))
    assert result.returncode == 1
    assert "Known zones: professional/tundra, shared/kestrel, shared/reference" in result.stdout
    (approved.vault / "System/note-interface.toml").write_text("[not toml", encoding="utf-8")
    result = cli(approved, "access", "export", "professional/tundra", str(approved.vault.parent / "out"))
    assert result.returncode == 1
    assert result.stdout.strip() == "Refused: the vault declares no note interface, so its Daily notes can't be read."
    assert not (approved.vault.parent / "out").exists()


def test_purge_reports_and_changes_nothing(approved, monkeypatch):
    before = tree(approved.vault)
    out = _ok(cli(approved, "access", "purge", "tundra"))
    assert tree(approved.vault) == before
    reported = [line.split(": ", 1)[1] for line in out.splitlines() if line.startswith(f"  Daily/{TODAY.isoformat()}.md: ")]
    assert sorted(reported) == sorted(TAGGED)
    assert "Tagged Log lines: 3" in out
    assert "Notes it touched: 2\n  01-Projects/Kestrel/decks.md\n  01-Projects/Tundra/Tundra.md\n" in out
    assert "Touched only by tundra: 1\n  01-Projects/Kestrel/decks.md\n" in out
    assert "Untagged Log lines on its projects before" in out and ": 1 (written before v6" in out
    result = cli(approved, "access", "purge", "personal")
    assert result.returncode == 1 and "nothing to purge" in result.stdout
    lock = approved.vault / access.LOCK_PATH
    text = lock.read_text(encoding="utf-8")
    lock.unlink()
    assert "before the first approval (no lock found): 0 (written" in _ok(cli(approved, "access", "purge", "tundra"))
    lock.write_text(text, encoding="utf-8")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2020-01-02T10:00:00+00:00")
    make_repo(approved.vault, {})
    assert "before 2020-01-02: 0 (written" in _ok(cli(approved, "access", "purge", "tundra"))


def test_purge_apply_without_a_terminal_exits_2(approved, monkeypatch):
    before = tree(approved.vault)
    result = cli(approved, "access", "purge", "tundra", "--apply")
    assert result.returncode == 2 and "rerun with --yes" in result.stdout
    assert tree(approved.vault) == before
    for key, value in env(approved).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)
    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.purge(approved.vault, "tundra", apply=True, ask=lambda _question: "n")
    assert str(caught.value) == "Not purged; nothing changed."
    assert tree(approved.vault) == before


def test_purge_apply_removes_the_tags_and_keeps_every_note(approved):
    block = approved.vault / "Scratch" / "block.md"
    block.parent.mkdir()
    block.write_text("---\ntouched_by:\n  - personal\n  - tundra\n---\n\n# Block\n", encoding="utf-8")
    notes = {p for p in tree(approved.vault) if p.endswith(".md")}
    out = _ok(cli(approved, "access", "purge", "tundra", "--apply", "--yes"))
    assert "Purge report for tundra:" in out and "Purged tundra: removed 3 Log line(s)" in out
    assert "touched_by: [personal]\n---" in block.read_text(encoding="utf-8")
    assert {p for p in tree(approved.vault) if p.endswith(".md")} == notes
    daily = (approved.vault / f"Daily/{TODAY.isoformat()}.md").read_text(encoding="utf-8")
    assert not any(line in daily for line in TAGGED)
    assert "- [[Fitness]] swam (manual)" in daily and daily.endswith("\n\n## Log (pending)\n")
    assert "- [[Tundra]] kickoff (manual)" in (approved.vault / f"Daily/{OLD.isoformat()}.md").read_text(encoding="utf-8")
    assert "touched_by: [personal]" in (approved.vault / "01-Projects/Tundra/Tundra.md").read_text(encoding="utf-8")
    assert "touched_by" not in (approved.vault / "01-Projects/Kestrel/decks.md").read_text(encoding="utf-8")
    again = _ok(cli(approved, "access", "purge", "tundra"))
    assert "Tagged Log lines: 0" in again and "Notes it touched: 0" in again


def test_zone_grant_and_revoke_edit_only_the_account_table(world):
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + "\n[extra]\nmatrix = [\n  [1, 2]\n]\n",
                              encoding="utf-8")
    before = world.manifest.read_text(encoding="utf-8")
    _ok(cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion"))
    assert _ok(cli(world, "zone", "grant", "tundra", "professional/side", "read")).startswith("Granted read")
    table = load_manifest(world.vault).access
    assert table.accounts["tundra"].allows("professional/side", "read")
    _ok(cli(world, "zone", "revoke", "tundra", "professional/side"))
    after = world.manifest.read_text(encoding="utf-8")
    assert after.startswith(before[: before.index("[accounts.tundra]")])
    assert ']\n\n[zones."professional/tundra"]' in after and "\n[extra]\nmatrix = [\n  [1, 2]\n]\n" in after
    assert not load_manifest(world.vault).access.accounts["tundra"].has_grant_on("professional/side")


@pytest.mark.parametrize(("named", "said"), [
    (("--notes", "01-Projects/Orion", "01-Projects/Oriom", "Garden.md"), "the vault has no 01-Projects/Oriom, Garden.md"),
    (("--notes", "01-Projects/Orion", "--repos", "Kestrel", "Kestrell"), "{code} has no folder Kestrell"),
    (("--notes", "New", "--repos", "New"), "the vault has no New; {code} has no folder New"),
])
def test_a_zone_of_a_folder_that_isnt_there_is_refused_unless_that_is_meant(world, named, said):
    """A slip of the pen made a zone that held nothing, and left the folder it was for as it was."""
    text = world.manifest.read_text(encoding="utf-8")
    kestrel = 'repos = ["Kestrel"]'
    assert kestrel in text
    world.manifest.write_text(text.replace(kestrel, ""), encoding="utf-8")
    before = world.manifest.read_bytes()

    result = cli(world, "zone", "add", "professional/side", *named)

    assert (result.returncode, result.stdout) == (1, (
        f"Nothing changed: {said.format(code=world.code)}. Correct the name, or add --allow-missing if that is meant "
        "(a folder still to come, or one on another machine).\n"))
    assert world.manifest.read_bytes() == before
    assert _ok(cli(world, "zone", "add", "professional/side", *named, "--allow-missing")).startswith("Added zone professional/side.")
    assert load_manifest(world.vault).access.zones["professional/side"].notes == tuple(named[1:(*named, "--repos").index("--repos")])


def test_a_new_zones_repos_are_looked_for_only_where_this_machine_keeps_repos(world):
    world.code.rename(world.code.with_name("Elsewhere"))
    _ok(cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion", "--repos", "Elsewhere"))


def test_zone_grant_with_an_unknown_action_changes_nothing(world):
    before = world.manifest.read_bytes()
    result = cli(world, "zone", "grant", "tundra", "shared/reference", "read,delete")
    assert result.returncode == 1 and "read, write, log" in result.stdout
    assert world.manifest.read_bytes() == before
    result = cli(world, "zone", "add", "shared/kestrel", "--notes", "01-Projects/Orion")
    assert result.returncode == 1 and "Zone shared/kestrel already exists." in result.stdout
    assert world.manifest.read_bytes() == before
    for args, code, said in [
        (("grant", "personal", "shared/kestrel", "read"), 1, "The personal account holds every grant; nothing to change."),
        (("grant", "nobody", "shared/kestrel", "read"), 1,
         "Unknown account 'nobody'; add it with `erudition scope add <Name>`."),
        (("grant", "tundra", "shared/nope", "read"), 1, "Unknown zone 'shared/nope'; add it with `erudition zone add`."),
        (("revoke", "tundra", "shared/nope"), 0, "tundra has no grant on shared/nope; nothing changed."),
    ]:
        result = cli(world, "zone", *args)
        assert (result.returncode, result.stdout.strip()) == (code, said)
        assert world.manifest.read_bytes() == before
    newline = b"\r\n" if b"\r\n" in before else b"\n"
    header = b"[accounts.tundra]" + newline
    assert header in before
    dated = before.replace(header, header + b"since = 2024-01-01" + newline)
    world.manifest.write_bytes(dated)
    result = cli(world, "zone", "grant", "tundra", "shared/kestrel", "read")
    assert (result.returncode, result.stdout.strip()) == (1, "can't write datetime.date(2024, 1, 1) to the manifest")
    assert world.manifest.read_bytes() == dated
    world.manifest.write_text("[not toml", encoding="utf-8")
    result = cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion")
    assert result.returncode == 1 and result.stdout.startswith(f"Can't read {world.manifest.relative_to(world.vault).as_posix()}: ")
    assert world.manifest.read_text(encoding="utf-8") == "[not toml"
    world.manifest.write_bytes(before)
    world.manifest.write_text(before.decode("utf-8").replace('deny_terms = ["Exampleco"]', "deny_terms = 5"), encoding="utf-8")
    broken = world.manifest.read_bytes()
    result = cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion")
    assert result.returncode == 1 and "Nothing changed, manifest restored" in result.stdout
    assert world.manifest.read_bytes() == broken


def _transcript(path: Path, text: str) -> Path:
    path.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}) + "\n",
                    encoding="utf-8")
    return path


@pytest.mark.parametrize(("said", "hits"), [
    ("Kestrel decks are ready.", 0),
    ("Your Fitness plan says run.", 1),
    ("Opened the Orion repo.", 0),
])
def test_transcript_grep_by_account(world, tmp_path, said, hits):
    text = MIGRATED_FIXTURE.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace('"/Users/someone/Code"', f"'{world.code.as_posix()}'").replace(
        "[hosts.laptop-b]", "[hosts.testbox]"), encoding="utf-8")
    _ok(cli(world, "zone", "add", "shared/kestrel", "--notes", "01-Projects/Kestrel", "--repos", "Kestrel", "--yes"))
    _ok(cli(world, "zone", "grant", "tundra", "shared/kestrel", "read,write,log", "--yes"))
    _ok(cli(world, "access", "approve", "--yes"))
    transcript = _transcript(tmp_path / "session.jsonl", said)
    script = Path(__file__).resolve().parent.parent / "scripts" / "transcript_grep.py"
    result = subprocess.run(
        [sys.executable, str(script), str(transcript), "--vault", str(world.vault), "--account", "tundra"],
        capture_output=True, text=True, encoding="utf-8", env=env(world), timeout=120,
    )
    assert f"{hits} hits" in result.stdout, result.stdout + result.stderr
    assert result.returncode == (1 if hits else 0)


def test_zone_grant_and_revoke_refuse_an_account_not_written_as_one_table(world):
    text = world.manifest.read_text(encoding="utf-8")
    start, end = text.index("grants = [\n"), text.index("]\n\n[zones.") + 2
    text = text[:start] + text[end:] + "".join(
        f'\n[[accounts.tundra.grants]]\nzone = "{zone}"\nallow = {allow}\n'
        for zone, allow in (("professional/tundra", '["read", "write", "log"]'), ("shared/reference", '["read"]')))
    world.manifest.write_text(text, encoding="utf-8")
    assert load_manifest(world.vault).access.accounts["tundra"].allows("shared/reference", "read")
    for args in (("grant", "tundra", "professional/tundra", "read"), ("revoke", "tundra", "shared/reference")):
        result = cli(world, "zone", *args)
        assert result.returncode == 1 and "Traceback" not in result.stderr, result.stderr
        assert "edit it by hand" in result.stdout
        assert world.manifest.read_text(encoding="utf-8") == text


def test_export_skips_a_link_out_of_the_zone(approved, tmp_path):
    link = approved.vault / "01-Projects/Tundra/link.md"
    try:
        link.symlink_to(approved.vault / "02-Areas/Fitness/Fitness.md")
    except OSError as exc:
        pytest.skip(f"can't create a link here: {exc}")
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n\nSecret plan.\n", encoding="utf-8")
    (approved.vault / "01-Projects/Tundra/away.md").symlink_to(outside)
    out = tmp_path / "export"
    _ok(cli(approved, "access", "export", "professional/tundra", str(out)))
    assert not (out / "01-Projects/Tundra/link.md").exists() and not (out / "01-Projects/Tundra/away.md").exists()
    assert "Running plan" not in "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.md"))
    assert "Secret plan" not in "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.md"))


def test_export_and_purge_survive_a_note_that_is_not_utf8(approved, tmp_path):
    (approved.vault / "05-Self").mkdir()
    (approved.vault / "05-Self/bin.md").write_bytes(b"\xff\xfe\x00junk")
    _ok(cli(approved, "access", "export", "professional/tundra", str(tmp_path / "export")))
    _ok(cli(approved, "access", "purge", "tundra"))


def test_scope_add_rerun_leaves_an_account_with_other_notes_alone(world):
    _ok(cli(world, "zone", "add", "professional/acme", "--notes", "01-Projects/Orion"))
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text + '\n[accounts.acme]\ngrants = [{ zone = "professional/acme", allow = ["read"] }]\n',
                              encoding="utf-8")
    before = world.manifest.read_bytes()
    assert _ok(cli(world, "scope", "add", "Acme")).strip() == "Account 'acme' already exists."
    assert not (world.vault / "01-Projects/Acme").exists() and not (world.vault / "00-Inbox/Acme").exists()
    assert world.manifest.read_bytes() == before


def test_scope_add_over_an_existing_zone_reports_its_notes(world):
    _ok(cli(world, "zone", "add", "professional/acme", "--notes", "01-Projects/Orion"))
    out = _ok(cli(world, "scope", "add", "Acme"))
    assert "zone professional/acme (01-Projects/Orion)" in out
    assert not (world.vault / "01-Projects/Acme").exists() and not (world.vault / "00-Inbox/Acme").exists()


def test_approve_with_nothing_changed_still_regenerates_deny_rules(approved, monkeypatch):
    for key, value in env(approved).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    calls = []
    monkeypatch.setattr(denyrules, "regenerate", lambda *args: calls.append(args) or denyrules.Rewritten([], {}))
    assert "already approved" in access_cli.approve(approved.vault)
    assert len(calls) == 1


def test_manifest_edits_keep_crlf_line_endings(world):
    world.manifest.write_bytes(world.manifest.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    _ok(cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion"))
    data = world.manifest.read_bytes()
    assert b"[zones.\"professional/side\"]\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
    assert not list(world.manifest.parent.glob("*.tmp"))


def test_a_prompt_that_reads_end_of_input_exits_2(world, monkeypatch):
    """Windows reports NUL as a terminal; the prompt then reads EOF."""
    for key, value in env(world).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)

    def eof(_question):
        raise EOFError

    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.approve(world.vault, ask=eof)
    assert caught.value.code == 2 and str(caught.value) == "rerun with --yes"
    assert not (world.vault / access.LOCK_PATH).exists()


def test_approve_prints_removed_zones_grants_and_accounts_in_order(approved):
    live = approved.manifest.read_text(encoding="utf-8")
    text = live[:live.index('[zones."shared/kestrel"]')]
    text = text.replace('  { zone = "shared/kestrel", allow = ["read", "write", "log"] },\n', "")
    text = text.replace('[accounts.tundra]\n', '[accounts.tundra]\ndeny = ["01-Projects/Tundra/Private"]\n')
    text += '\n[accounts.acme]\nconfig_dir = "~/.claude-acme/.claude"\ngrants = [{ zone = "shared/reference", allow = ["read"] }]\n'
    approved.manifest.write_text(text, encoding="utf-8")
    result = cli(approved, "access", "approve")
    assert result.returncode == 2
    assert result.stdout.splitlines()[:-1] == [
        "- zone shared/kestrel",
        "- notes shared/kestrel 01-Projects/Kestrel",
        "- repos shared/kestrel Kestrel",
        "+ account acme",
        "+ grant acme shared/reference read",
        "+ config_dir acme ~/.claude-acme/.claude",
        "- grant tundra shared/kestrel read,write,log",
        "~ deny tundra none -> 01-Projects/Tundra/Private",
    ]

    start, end = live.index("[accounts.tundra]"), live.index('[zones."professional/tundra"]')
    approved.manifest.write_text(live[:start] + live[end:], encoding="utf-8")
    result = cli(approved, "access", "approve")
    assert result.returncode == 2
    assert result.stdout.splitlines()[:-1] == [
        "- account tundra",
        "- grant tundra professional/tundra read,write,log",
        "- grant tundra shared/kestrel read,write,log",
        "- grant tundra shared/reference read",
        "- config_dir tundra ~/.claude-work/.claude",
    ]


def test_purge_removes_the_tagged_lines_after_a_line_lands_above_them(tmp_path, monkeypatch):
    world = build(tmp_path)
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(world.home))
    write_lock(world.vault, load_manifest(world.vault).access)
    daily = world.vault / f"Daily/{TODAY.isoformat()}.md"

    def a_line_lands_while_the_user_reads(question: str, yes: bool, ask) -> bool:
        text = daily.read_text(encoding="utf-8")
        daily.write_text(text.replace("## Log\n", "## Log\n- [[Fitness]] stretched (manual)\n", 1), encoding="utf-8")
        return True

    monkeypatch.setattr(access_cli, "_confirm", a_line_lands_while_the_user_reads)
    access_cli.purge(world.vault, "tundra", apply=True)
    text = daily.read_text(encoding="utf-8")
    assert not any(line in text for line in TAGGED)
    assert "- [[Fitness]] stretched (manual)" in text and "- [[Fitness]] swam (manual)" in text
