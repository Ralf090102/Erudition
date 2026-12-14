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
from access_world import HOST, OLD, ROOT_FIXTURES, TAGGED, TODAY, build, cli, env, make_repo, tree

from erudition import access, access_cli, refusals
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
    code, text = approved.code.as_posix(), approved.manifest.read_text(encoding="utf-8")
    approved.manifest.write_text(text.replace(f"projects_root = '{code}'", f"projects_root = '{code}2'"), encoding="utf-8")
    assert f"~ projects_root {HOST} {code} -> {code}2" in _ok(cli(approved, "access", "approve", "--yes"))
    assert access.canonical(access.load_lock(approved.vault)) == access.canonical(load_manifest(approved.vault).access)
    approved.manifest.write_text(text.replace(f"projects_root = '{code}'", 'account_config_dir.tuncarp = "~/x"'),
                                 encoding="utf-8")
    out = cli(approved, "access", "approve").stdout
    assert f"~ projects_root {HOST} {code}2 -> none" in out and f"~ host_config_dirs tuncarp none -> {HOST}=~/x" in out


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
    write_lock = access.write_lock

    def refused(*_args):
        raise access.AccessRefused("only the personal account can approve access", "current account: tuncarp")

    monkeypatch.setattr(access, "write_lock", refused)
    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.approve(world.vault, yes=True)
    assert str(caught.value) == "Refused: only the personal account can approve access (current account: tuncarp)"
    assert calls == [] and not (world.vault / access.LOCK_PATH).exists()
    monkeypatch.setattr(access, "write_lock", write_lock)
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
    assert "Zones: every zone (the personal account holds every grant)" in _ok(cli(approved, "access", "show", "personal"))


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


def test_show_without_a_lock_says_nothing_is_approved(world):
    out = _ok(cli(world, "access", "show", "tuncarp"))
    assert "Lock: missing: run `erudition access approve`" in out


def test_show_from_a_work_account_refuses(approved):
    result = cli(approved, "access", "show", "tuncarp", CLAUDE_CONFIG_DIR=str(approved.work_config))
    assert result.returncode == 1 and "only the personal account" in result.stdout
    assert "professional/tuncarp" not in result.stdout


@pytest.mark.parametrize("command", [
    ("access", "suggest", "shared/kioku"),
    ("zone", "add", "shared/new", "--notes", "01-Projects/Orion", "--yes"),
    ("access", "purge", "tuncarp", "--apply", "--yes"),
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
    ("zone", "add", "shared/kioku", "--notes", "01-Projects/Kioku", "--yes"),
    ("zone", "grant", "tuncarp", "shared/kioku", "read", "--yes"),
    ("zone", "revoke", "tuncarp", "shared/kioku"),
    ("access", "suggest", "shared/kioku"),
    ("access", "approve", "--yes"),
    ("access", "show", "tuncarp"),
])
def test_a_command_on_a_0_6_x_manifest_is_refused_and_changes_nothing(world, command):
    world.manifest.write_text(
        '[scopes]\nshared = ["Memory/writing.md"]\n\n[scopes.tuncarp]\nnotes = ["01-Projects/Tuncarp"]\n', encoding="utf-8")
    before = world.manifest.read_bytes()
    result = cli(world, *command)
    assert result.returncode == 1
    assert result.stdout.strip().removeprefix("Nothing approved: ") == f"{world.manifest}: {NO_SCOPES}"
    assert world.manifest.read_bytes() == before and not (world.vault / "System/access.lock").exists()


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
    assert f"Exported professional/tuncarp to {out}: " in _ok(cli(approved, "access", "export", "professional/tuncarp", str(out)))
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
    result = cli(approved, "access", "export", "shared/nope", str(approved.vault.parent / "out"))
    assert result.returncode == 1
    assert "Known zones: professional/tuncarp, shared/kioku, shared/reference" in result.stdout
    (approved.vault / "System/note-interface.toml").write_text("[not toml", encoding="utf-8")
    result = cli(approved, "access", "export", "professional/tuncarp", str(approved.vault.parent / "out"))
    assert result.returncode == 1
    assert result.stdout.strip() == "Refused: the vault declares no note interface, so its Daily notes can't be read."
    assert not (approved.vault.parent / "out").exists()


def test_purge_reports_and_changes_nothing(approved, monkeypatch):
    before = tree(approved.vault)
    out = _ok(cli(approved, "access", "purge", "tuncarp"))
    assert tree(approved.vault) == before
    reported = [line.split(": ", 1)[1] for line in out.splitlines() if line.startswith(f"  Daily/{TODAY.isoformat()}.md: ")]
    assert sorted(reported) == sorted(TAGGED)
    assert "Tagged Log lines: 3" in out
    assert "Notes it touched: 2\n  01-Projects/Kioku/decks.md\n  01-Projects/Tuncarp/Tuncarp.md\n" in out
    assert "Touched only by tuncarp: 1\n  01-Projects/Kioku/decks.md\n" in out
    assert "Untagged Log lines on its projects before" in out and ": 1 (written before v6" in out
    result = cli(approved, "access", "purge", "personal")
    assert result.returncode == 1 and "nothing to purge" in result.stdout
    lock = approved.vault / access.LOCK_PATH
    text = lock.read_text(encoding="utf-8")
    lock.unlink()
    assert "before the first approval (no lock found): 0 (written" in _ok(cli(approved, "access", "purge", "tuncarp"))
    lock.write_text(text, encoding="utf-8")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2020-01-02T10:00:00+00:00")
    make_repo(approved.vault, {})
    assert "before 2020-01-02: 0 (written" in _ok(cli(approved, "access", "purge", "tuncarp"))


def test_purge_apply_without_a_terminal_exits_2(approved, monkeypatch):
    before = tree(approved.vault)
    result = cli(approved, "access", "purge", "tuncarp", "--apply")
    assert result.returncode == 2 and "rerun with --yes" in result.stdout
    assert tree(approved.vault) == before
    for key, value in env(approved).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)
    with pytest.raises(access_cli.AccessCliError) as caught:
        access_cli.purge(approved.vault, "tuncarp", apply=True, ask=lambda _question: "n")
    assert str(caught.value) == "Not purged; nothing changed."
    assert tree(approved.vault) == before


def test_purge_apply_removes_the_tags_and_keeps_every_note(approved):
    block = approved.vault / "Scratch" / "block.md"
    block.parent.mkdir()
    block.write_text("---\ntouched_by:\n  - personal\n  - tuncarp\n---\n\n# Block\n", encoding="utf-8")
    notes = {p for p in tree(approved.vault) if p.endswith(".md")}
    out = _ok(cli(approved, "access", "purge", "tuncarp", "--apply", "--yes"))
    assert "Purge report for tuncarp:" in out and "Purged tuncarp: removed 3 Log line(s)" in out
    assert "touched_by: [personal]\n---" in block.read_text(encoding="utf-8")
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
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + "\n[extra]\nmatrix = [\n  [1, 2]\n]\n",
                              encoding="utf-8")
    before = world.manifest.read_text(encoding="utf-8")
    _ok(cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion"))
    assert _ok(cli(world, "zone", "grant", "tuncarp", "professional/side", "read")).startswith("Granted read")
    table = load_manifest(world.vault).access
    assert table.accounts["tuncarp"].allows("professional/side", "read")
    _ok(cli(world, "zone", "revoke", "tuncarp", "professional/side"))
    after = world.manifest.read_text(encoding="utf-8")
    assert after.startswith(before[: before.index("[accounts.tuncarp]")])
    assert ']\n\n[zones."professional/tuncarp"]' in after and "\n[extra]\nmatrix = [\n  [1, 2]\n]\n" in after
    assert not load_manifest(world.vault).access.accounts["tuncarp"].has_grant_on("professional/side")


def test_zone_grant_with_an_unknown_action_changes_nothing(world):
    before = world.manifest.read_bytes()
    result = cli(world, "zone", "grant", "tuncarp", "shared/reference", "read,delete")
    assert result.returncode == 1 and "read, write, log" in result.stdout
    assert world.manifest.read_bytes() == before
    result = cli(world, "zone", "add", "shared/kioku", "--notes", "01-Projects/Orion")
    assert result.returncode == 1 and "Zone shared/kioku already exists." in result.stdout
    assert world.manifest.read_bytes() == before
    for args, code, said in [
        (("grant", "personal", "shared/kioku", "read"), 1, "The personal account holds every grant; nothing to change."),
        (("grant", "nobody", "shared/kioku", "read"), 1,
         "Unknown account 'nobody'; add it with `erudition scope add <Name>`."),
        (("grant", "tuncarp", "shared/nope", "read"), 1, "Unknown zone 'shared/nope'; add it with `erudition zone add`."),
        (("revoke", "tuncarp", "shared/nope"), 0, "tuncarp has no grant on shared/nope; nothing changed."),
    ]:
        result = cli(world, "zone", *args)
        assert (result.returncode, result.stdout.strip()) == (code, said)
        assert world.manifest.read_bytes() == before
    newline = b"\r\n" if b"\r\n" in before else b"\n"
    header = b"[accounts.tuncarp]" + newline
    assert header in before
    dated = before.replace(header, header + b"since = 2024-01-01" + newline)
    world.manifest.write_bytes(dated)
    result = cli(world, "zone", "grant", "tuncarp", "shared/kioku", "read")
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
    ("Kioku decks are ready.", 0),
    ("Your Fitness plan says run.", 1),
    ("Opened the Orion repo.", 0),
])
def test_transcript_grep_by_account(world, tmp_path, said, hits):
    text = MIGRATED_FIXTURE.read_text(encoding="utf-8")
    world.manifest.write_text(text.replace('"/Users/someone/Code"', f"'{world.code.as_posix()}'").replace(
        "[hosts.laptop-b]", "[hosts.testbox]"), encoding="utf-8")
    _ok(cli(world, "zone", "add", "shared/kioku", "--notes", "01-Projects/Kioku", "--repos", "Kioku", "--yes"))
    _ok(cli(world, "zone", "grant", "tuncarp", "shared/kioku", "read,write,log", "--yes"))
    _ok(cli(world, "access", "approve", "--yes"))
    transcript = _transcript(tmp_path / "session.jsonl", said)
    script = Path(__file__).resolve().parent.parent / "scripts" / "transcript_grep.py"
    result = subprocess.run(
        [sys.executable, str(script), str(transcript), "--vault", str(world.vault), "--account", "tuncarp"],
        capture_output=True, text=True, encoding="utf-8", env=env(world), timeout=120,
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
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n\nSecret plan.\n", encoding="utf-8")
    (approved.vault / "01-Projects/Tuncarp/away.md").symlink_to(outside)
    out = tmp_path / "export"
    _ok(cli(approved, "access", "export", "professional/tuncarp", str(out)))
    assert not (out / "01-Projects/Tuncarp/link.md").exists() and not (out / "01-Projects/Tuncarp/away.md").exists()
    assert "Running plan" not in "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.md"))
    assert "Secret plan" not in "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.md"))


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


def test_approve_prints_removed_zones_grants_and_accounts_in_order(approved):
    live = approved.manifest.read_text(encoding="utf-8")
    text = live[:live.index('[zones."shared/kioku"]')]
    text = text.replace('  { zone = "shared/kioku", allow = ["read", "write", "log"] },\n', "")
    text = text.replace('[accounts.tuncarp]\n', '[accounts.tuncarp]\ndeny = ["01-Projects/Tuncarp/Private"]\n')
    text += '\n[accounts.acme]\nconfig_dir = "~/.claude-acme/.claude"\ngrants = [{ zone = "shared/reference", allow = ["read"] }]\n'
    approved.manifest.write_text(text, encoding="utf-8")
    result = cli(approved, "access", "approve")
    assert result.returncode == 2
    assert result.stdout.splitlines()[:-1] == [
        "- zone shared/kioku",
        "+ account acme",
        "+ grant acme shared/reference read",
        "- grant tuncarp shared/kioku read,write,log",
        "~ deny tuncarp none -> 01-Projects/Tuncarp/Private",
    ]

    start, end = live.index("[accounts.tuncarp]"), live.index('[zones."professional/tuncarp"]')
    approved.manifest.write_text(live[:start] + live[end:], encoding="utf-8")
    result = cli(approved, "access", "approve")
    assert result.returncode == 2
    assert result.stdout.splitlines()[:-1] == ["- account tuncarp"]
