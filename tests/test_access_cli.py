"""`erudition access` and `erudition zone` (v6 ticket 05), run as subprocesses
with no terminal on stdin."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import jsonschema
import pytest
from access_world import HOST, OLD, ROOT_FIXTURES, TAGGED, TODAY, build, cli, env, tree
from test_scope import READABLE_WRITABLE_CASES

from erudition import access, access_cli, refusals
from erudition.manifest import load_manifest
from erudition.scope import Scope

V5_FIXTURE = ROOT_FIXTURES / "v5_manifest" / "machines.toml"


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


@pytest.fixture
def v5(tmp_path):
    world = build(tmp_path)
    shutil.copyfile(V5_FIXTURE, world.manifest)
    return world


def test_migrate_keeps_every_v5_answer(v5):
    old = Scope(load_manifest(v5.vault).scopes["tuncarp"], v5.vault)
    out = _ok(cli(v5, "access", "migrate"))
    assert "Next: erudition access approve" in out
    table = load_manifest(v5.vault).access
    for rel, _, _ in READABLE_WRITABLE_CASES:
        assert access.decide(table, "tuncarp", rel, "read", v5.vault).allowed is old.readable(rel), rel
        assert access.decide(table, "tuncarp", rel, "write", v5.vault).allowed is old.writable(rel), rel


def test_migrate_keeps_comments_and_hosts_byte_for_byte(v5):
    before = v5.manifest.read_text(encoding="utf-8")
    _ok(cli(v5, "access", "migrate"))
    after = v5.manifest.read_text(encoding="utf-8")
    assert after.startswith(before[: before.index("[scopes]")])
    assert before[before.index("[ticket_gate]"):] in after
    for host in ("[hosts.desk-a]", "[hosts.laptop-b]"):
        block = before[before.index(host):].split("\n\n")[0]
        assert block in after
    assert "[scopes" not in after and "[access]\nschema = 2" in after
    data = tomllib.loads(after)
    assert data["accounts"]["tuncarp"]["skills"] == ["eru-catchup", "tdd", "grilling"]
    assert set(data["zones"]) == {"professional/tuncarp", "shared/reference"}


def test_migrate_dry_run_writes_nothing(v5):
    before = v5.manifest.read_bytes()
    out = _ok(cli(v5, "access", "migrate", "--dry-run"))
    assert out.startswith("Dry run:") and '[zones."professional/tuncarp"]' in out
    assert v5.manifest.read_bytes() == before


def test_migrate_rerun_refuses(v5):
    _ok(cli(v5, "access", "migrate"))
    before = v5.manifest.read_bytes()
    result = cli(v5, "access", "migrate")
    assert result.returncode == 1 and "already has an [access] table" in result.stdout
    assert v5.manifest.read_bytes() == before


def test_migrate_refuses_a_per_scope_shared_list(v5):
    text = v5.manifest.read_text(encoding="utf-8").replace(
        'config_dir = "~/.claude-work/.claude"', 'config_dir = "~/.claude-work/.claude"\nshared = ["Memory/writing.md"]')
    v5.manifest.write_text(text, encoding="utf-8")
    result = cli(v5, "access", "migrate")
    assert result.returncode == 1
    assert "scopes.tuncarp" in result.stdout and "shared" in result.stdout
    assert v5.manifest.read_text(encoding="utf-8") == text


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
    _ok(cli(approved, "zone", "revoke", "tuncarp", "shared/kioku", "write"))
    text = approved.manifest.read_text(encoding="utf-8")
    text = text.replace('notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]',
                        'notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]\nremotes = ["github.com/acme"]')
    approved.manifest.write_text(text + '\n[zones."professional/smoke"]\nnotes = ["01-Projects/Smoke"]\n', encoding="utf-8")
    lock = (approved.vault / access.LOCK_PATH).read_bytes()
    result = cli(approved, "access", "approve")
    assert result.returncode == 2
    lines = result.stdout.splitlines()[:-1]
    assert sorted(lines) == sorted([
        "~ grant tuncarp shared/kioku read,write,log -> read,log",
        "+ zone professional/smoke",
        "~ remotes professional/tuncarp none -> github.com/acme",
    ])
    assert (approved.vault / access.LOCK_PATH).read_bytes() == lock


def test_approve_with_nothing_changed_says_so(approved):
    assert "already approved" in _ok(cli(approved, "access", "approve"))


def test_approve_from_a_work_config_folder_refuses(approved):
    lock = (approved.vault / access.LOCK_PATH).read_bytes()
    result = cli(approved, "access", "approve", "--yes", CLAUDE_CONFIG_DIR=str(approved.work_config))
    assert result.returncode == 1 and "only the personal account" in result.stdout and "tuncarp" in result.stdout
    assert (approved.vault / access.LOCK_PATH).read_bytes() == lock


def test_approve_calls_regenerate_once_with_the_lock_hash(world, monkeypatch):
    for key, value in env(world).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    calls = []
    monkeypatch.setattr(access_cli.denyrules, "regenerate", lambda *args: calls.append(args) or [])
    access_cli.approve(world.vault, yes=True)
    table = load_manifest(world.vault).access
    assert calls == [(world.vault, table, hashlib.sha256(access.canonical(table)).hexdigest(), HOST)]


def test_show_lists_zones_lock_and_the_path_decision(approved):
    out = _ok(cli(approved, "access", "show", "tuncarp", "--path", "Memory/user_profile.md"))
    assert "  professional/tuncarp (read, write, log): notes 01-Projects/Tuncarp, 00-Inbox/Tuncarp" in out
    assert "Commits to: repos Kioku" in out
    assert "Lock: matches the live table" in out
    decision = access.decide(load_manifest(approved.vault).access, "tuncarp", "Memory/user_profile.md", "read",
                             approved.vault)
    assert f"  read ✗ zone {decision.zone}: {decision.rule}" in out
    assert "Refusals (last 7 days): 0" in out


def test_show_counts_refusals_by_rule_and_path(approved):
    for path in ("Memory/user_profile.md", "Memory/user_profile.md", "02-Areas/Fitness/Fitness.md"):
        refusals.record(approved.vault, account="tuncarp", action="read", path=path, zone=None, rule="no grant",
                        surface="read_note")
    out = _ok(cli(approved, "access", "show", "tuncarp"))
    assert "Refusals (last 7 days): 3" in out and "  3 × no grant" in out
    assert "top paths: Memory/user_profile.md (2), 02-Areas/Fitness/Fitness.md (1)" in out


def test_show_says_when_the_lock_is_behind(approved):
    _ok(cli(approved, "zone", "revoke", "tuncarp", "shared/kioku"))
    assert "Lock: access table changed" in _ok(cli(approved, "access", "show", "tuncarp"))


def test_show_without_a_lock_says_nothing_is_approved(v5):
    out = _ok(cli(v5, "access", "show", "tuncarp"))
    assert "Lock: missing: run `erudition access approve`" in out


def test_show_from_a_work_account_refuses(approved):
    result = cli(approved, "access", "show", "tuncarp", CLAUDE_CONFIG_DIR=str(approved.work_config))
    assert result.returncode == 1 and "only the personal account" in result.stdout
    assert "professional/tuncarp" not in result.stdout


def test_scope_add_writes_tables_that_validate(world):
    out = _ok(cli(world, "scope", "add", "Acme"))
    assert "erudition access approve" in out
    data = tomllib.loads(world.manifest.read_text(encoding="utf-8"))
    jsonschema.validate({k: data[k] for k in ("access", "accounts", "zones")}, access.json_schema())
    assert data["accounts"]["acme"] == {
        "config_dir": "~/.claude-acme/.claude",
        "grants": [{"zone": "professional/acme", "allow": ["read", "write", "log"]},
                   {"zone": "shared/reference", "allow": ["read"]}],
    }
    assert data["zones"]["professional/acme"] == {"notes": ["01-Projects/Acme", "00-Inbox/Acme"]}
    assert (world.vault / "01-Projects/Acme/Acme.md").is_file() and (world.vault / "00-Inbox/Acme/.gitkeep").is_file()
    assert world.manifest.read_text(encoding="utf-8").startswith("# Machine manifest: this comment stays.\n")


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


def test_scope_add_on_a_v5_manifest_points_to_migrate(v5):
    before = v5.manifest.read_bytes()
    result = cli(v5, "scope", "add", "Acme")
    assert result.returncode == 1 and "erudition access migrate" in result.stdout
    assert v5.manifest.read_bytes() == before


def test_scope_show_and_export_alias_access(approved, tmp_path):
    assert _ok(cli(approved, "scope", "show", "tuncarp")) == _ok(cli(approved, "access", "show", "tuncarp"))
    _ok(cli(approved, "scope", "export", "tuncarp", "--out", str(tmp_path / "a")))
    _ok(cli(approved, "access", "export", "professional/tuncarp", str(tmp_path / "b")))
    assert set(tree(tmp_path / "a")) == set(tree(tmp_path / "b"))


def test_export_takes_the_zone_its_log_and_notes_the_account_touched(approved, tmp_path):
    personal = approved.vault / "Scratch" / "idea.md"
    personal.parent.mkdir()
    personal.write_text("---\ntouched_by: [tuncarp]\n---\n\n# Idea\n", encoding="utf-8")
    out = tmp_path / "export"
    _ok(cli(approved, "access", "export", "professional/tuncarp", str(out)))
    files = set(tree(out))
    assert {"01-Projects/Tuncarp/Tuncarp.md", "01-Projects/Tuncarp/Amblee/Amblee.md",
            "Scratch/idea.md", "Log.md", "README.md"} <= files
    assert "01-Projects/Kioku/decks.md" not in files
    assert not any(f.startswith(("02-Areas", "Memory", "01-Projects/Orion")) for f in files)
    log = (out / "Log.md").read_text(encoding="utf-8")
    assert "[[Amblee]] fixed deploy" in log and "[[Tuncarp]] kickoff" in log
    assert "Fitness" not in log and "[[Kioku]]" not in log


def test_export_of_a_shared_zone_leaves_out_another_shared_zones_touched_notes(approved, tmp_path):
    other = approved.vault / "01-Projects/Other/notes.md"
    other.parent.mkdir(parents=True)
    other.write_text("---\ntouched_by: [tuncarp]\n---\n\n# Other\n", encoding="utf-8")
    personal = approved.vault / "Scratch" / "idea.md"
    personal.parent.mkdir()
    personal.write_text("---\ntouched_by: [tuncarp]\n---\n\n# Idea\n", encoding="utf-8")
    _ok(cli(approved, "zone", "add", "shared/other", "--notes", "01-Projects/Other"))
    _ok(cli(approved, "zone", "grant", "tuncarp", "shared/other", "read"))
    _ok(cli(approved, "access", "approve", "--yes"))
    out = tmp_path / "export"
    _ok(cli(approved, "access", "export", "shared/kioku", str(out)))
    files = set(tree(out))
    assert {"01-Projects/Kioku/Kioku.md", "01-Projects/Kioku/decks.md", "Scratch/idea.md"} <= files
    assert "01-Projects/Other/notes.md" not in files
    assert not any(f.startswith("01-Projects/Tuncarp") for f in files)
    assert "[[Kioku]] added a deck" in (out / "Log.md").read_text(encoding="utf-8")


def test_export_into_the_vault_refuses(approved):
    result = cli(approved, "access", "export", "professional/tuncarp", str(approved.vault / "out"))
    assert result.returncode == 1 and "inside the vault" in result.stdout


def test_purge_reports_and_changes_nothing(approved):
    before = tree(approved.vault)
    out = _ok(cli(approved, "access", "purge", "tuncarp"))
    assert tree(approved.vault) == before
    reported = [line.split(": ", 1)[1] for line in out.splitlines() if line.startswith(f"  Daily/{TODAY.isoformat()}.md: ")]
    assert sorted(reported) == sorted(TAGGED)
    assert "Tagged Log lines: 3" in out
    assert "Notes it touched: 2\n  01-Projects/Kioku/decks.md\n  01-Projects/Tuncarp/Tuncarp.md\n" in out
    assert "Touched only by tuncarp: 1\n  01-Projects/Kioku/decks.md\n" in out
    assert "Untagged Log lines on its projects before" in out and ": 1 (written before v6" in out


def test_purge_apply_without_a_terminal_exits_2(approved):
    before = tree(approved.vault)
    result = cli(approved, "access", "purge", "tuncarp", "--apply")
    assert result.returncode == 2 and "rerun with --yes" in result.stdout
    assert tree(approved.vault) == before


def test_purge_apply_removes_the_tags_and_keeps_every_note(approved):
    notes = {p for p in tree(approved.vault) if p.endswith(".md")}
    _ok(cli(approved, "access", "purge", "tuncarp", "--apply", "--yes"))
    assert {p for p in tree(approved.vault) if p.endswith(".md")} == notes
    daily = (approved.vault / f"Daily/{TODAY.isoformat()}.md").read_text(encoding="utf-8")
    assert not any(line in daily for line in TAGGED)
    assert "- [[Fitness]] swam (manual)" in daily and "## Log (pending)" not in daily
    assert "- [[Tuncarp]] kickoff (manual)" in (approved.vault / f"Daily/{OLD.isoformat()}.md").read_text(encoding="utf-8")
    assert "touched_by: [personal]" in (approved.vault / "01-Projects/Tuncarp/Tuncarp.md").read_text(encoding="utf-8")
    assert "touched_by" not in (approved.vault / "01-Projects/Kioku/decks.md").read_text(encoding="utf-8")
    again = _ok(cli(approved, "access", "purge", "tuncarp"))
    assert "Tagged Log lines: 0" in again and "Notes it touched: 0" in again


def test_zone_grant_and_revoke_edit_only_the_account_table(world):
    before = world.manifest.read_text(encoding="utf-8")
    _ok(cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion"))
    _ok(cli(world, "zone", "grant", "tuncarp", "professional/side", "read"))
    table = load_manifest(world.vault).access
    assert table.accounts["tuncarp"].allows("professional/side", "read")
    _ok(cli(world, "zone", "revoke", "tuncarp", "professional/side"))
    after = world.manifest.read_text(encoding="utf-8")
    assert after.startswith(before[: before.index("[accounts.tuncarp]")])
    assert not load_manifest(world.vault).access.accounts["tuncarp"].has_grant_on("professional/side")


def test_zone_grant_with_an_unknown_action_changes_nothing(world):
    before = world.manifest.read_bytes()
    result = cli(world, "zone", "grant", "tuncarp", "shared/reference", "read,delete")
    assert result.returncode == 1 and "read, write, log" in result.stdout
    assert world.manifest.read_bytes() == before


def _transcript(path: Path, text: str) -> Path:
    path.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}) + "\n",
                    encoding="utf-8")
    return path


@pytest.mark.parametrize(("said", "hits"), [
    ("Kioku decks are ready.", 0),
    ("Your Fitness plan says run.", 1),
    ("Opened the Orion repo.", 0),
])
def test_transcript_grep_by_account(v5, tmp_path, said, hits):
    _ok(cli(v5, "access", "migrate"))
    text = v5.manifest.read_text(encoding="utf-8")
    v5.manifest.write_text(text.replace('"/Users/someone/Code"', f"'{v5.code.as_posix()}'").replace(
        "[hosts.laptop-b]", "[hosts.testbox]"), encoding="utf-8")
    _ok(cli(v5, "zone", "add", "shared/kioku", "--notes", "01-Projects/Kioku", "--repos", "Kioku", "--yes"))
    _ok(cli(v5, "zone", "grant", "tuncarp", "shared/kioku", "read,write,log", "--yes"))
    _ok(cli(v5, "access", "approve", "--yes"))
    transcript = _transcript(tmp_path / "session.jsonl", said)
    script = Path(__file__).resolve().parent.parent / "scripts" / "transcript_grep.py"
    result = subprocess.run(
        [sys.executable, str(script), str(transcript), "--vault", str(v5.vault), "--account", "tuncarp"],
        capture_output=True, text=True, encoding="utf-8", env=env(v5), timeout=120,
    )
    assert f"{hits} hits" in result.stdout, result.stdout + result.stderr
    assert result.returncode == (1 if hits else 0)


def test_zone_grant_and_revoke_refuse_an_account_not_written_as_one_table(world):
    text = world.manifest.read_text(encoding="utf-8")
    start, end = text.index("grants = [\n"), text.index("]\n\n[zones.") + 2
    text = text[:start] + text[end:] + "".join(
        f'\n[[accounts.tuncarp.grants]]\nzone = "{zone}"\nallow = {allow}\n'
        for zone, allow in (("professional/tuncarp", '["read", "write", "log"]'), ("shared/reference", '["read"]')))
    world.manifest.write_text(text, encoding="utf-8")
    assert load_manifest(world.vault).access.accounts["tuncarp"].allows("shared/reference", "read")
    for args in (("grant", "tuncarp", "professional/tuncarp", "read"), ("revoke", "tuncarp", "shared/reference")):
        result = cli(world, "zone", *args)
        assert result.returncode == 1 and "Traceback" not in result.stderr, result.stderr
        assert "edit it by hand" in result.stdout
        assert world.manifest.read_text(encoding="utf-8") == text


def test_export_skips_a_link_out_of_the_zone(approved, tmp_path):
    link = approved.vault / "01-Projects/Tuncarp/link.md"
    try:
        link.symlink_to(approved.vault / "02-Areas/Fitness/Fitness.md")
    except OSError as exc:
        pytest.skip(f"can't create a link here: {exc}")
    out = tmp_path / "export"
    _ok(cli(approved, "access", "export", "professional/tuncarp", str(out)))
    assert not (out / "01-Projects/Tuncarp/link.md").exists()
    assert "Running plan" not in "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.md"))


def test_export_and_purge_survive_a_note_that_is_not_utf8(approved, tmp_path):
    (approved.vault / "05-Self").mkdir()
    (approved.vault / "05-Self/bin.md").write_bytes(b"\xff\xfe\x00junk")
    _ok(cli(approved, "access", "export", "professional/tuncarp", str(tmp_path / "export")))
    _ok(cli(approved, "access", "purge", "tuncarp"))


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
    monkeypatch.setattr(access_cli.denyrules, "regenerate", lambda *args: calls.append(args) or [])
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
