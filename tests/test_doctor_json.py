"""`erudition doctor --json` (v7 ticket 02): check records with stable IDs,
schema 1 on stdout, text rendered from the same records, and the cached
result a personal run leaves under `.erudition/doctor/`.

The golden files under `fixtures/doctor_golden/` were captured from 0.7.3's
doctor before the records existed; the text must stay byte-identical to them.
"""

from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import erudition
from conftest import approve
from erudition import access, bootstrap, doctor, review, threads
from test_bootstrap import setup  # noqa: F401  (a fixture healthy uses)
from test_bootstrap_scope import FAKE_CLAUDE as SCOPE_FAKE_CLAUDE
from test_bootstrap_scope import MANIFEST as SCOPE_MANIFEST
from test_bootstrap_scope import SCOPE_FRAGMENT, TEMPLATE
from test_doctor import _executable, healthy  # noqa: F401  (a fixture)

GOLDEN = Path(__file__).parent / "fixtures" / "doctor_golden"
ACCOUNT = "acme"


def what_bootstrap_takes(vault: Path) -> None:
    """The files that SCOPE_MANIFEST names for both accounts, and `acme`'s zones."""
    claude_dir = vault / "System" / "Claude"
    for skill in ("eru-catchup", "tdd"):
        (claude_dir / "skills" / skill).mkdir(parents=True)
        (claude_dir / "skills" / skill / "SKILL.md").write_text(f"{skill}\n", encoding="utf-8")
    (claude_dir / "CLAUDE.md").write_text("# Global\n", encoding="utf-8")
    (claude_dir / "CLAUDE.scope.md").write_text(TEMPLATE, encoding="utf-8")
    (claude_dir / "settings.fragment.json").write_text(json.dumps({"env": {"P": "1"}}), encoding="utf-8")
    (claude_dir / "settings.scope.json").write_text(json.dumps(SCOPE_FRAGMENT), encoding="utf-8")
    (vault / "01-Projects" / "Acme").mkdir(parents=True)
    (vault / "01-Projects" / "Acme" / "Acme.md").write_text("---\ntype: project\n---\n", encoding="utf-8")
    (vault / "00-Inbox" / "Acme").mkdir(parents=True)


def a_claude(folder: Path) -> None:
    """A stand-in for the `claude` command in `folder`."""
    (folder / "fake_claude.py").write_text(SCOPE_FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (folder / "claude.cmd").write_text(f'@"{sys.executable}" "{folder / "fake_claude.py"}" %*\n', encoding="utf-8")
    else:
        script = folder / "claude"
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{folder / "fake_claude.py"}" "$@"\n')
        script.chmod(0o755)


@pytest.fixture
def scoped(tmp_path, monkeypatch):
    """A vault with an approved lock granting account `acme` two zones, a
    fake `claude` on PATH, and git identity lookups stubbed so the login,
    email and gh lines are the same on every machine."""
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    vault, home, root, bin_dir = (tmp_path / n for n in ("vault", "home dir", "Code", "bin"))
    for folder in (home, root, bin_dir):
        folder.mkdir()
    what_bootstrap_takes(vault)
    manifest = SCOPE_MANIFEST.replace("tundra", ACCOUNT).replace("Tundra", "Acme")
    (vault / "System" / "machines.toml").write_text(
        manifest.format(root=root, version=erudition.__version__), encoding="utf-8"
    )
    approve(vault)

    a_claude(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(tmp_path / "claude-calls.jsonl"))
    monkeypatch.setattr(doctor, "_git_value",
                        lambda folder, *args, env=None: "me@example.com" if args[-1] == "user.email" else None)
    monkeypatch.setattr(doctor, "_gh_login", lambda env: "someone")
    monkeypatch.chdir(tmp_path)
    return {"vault": vault, "home": home, "config": home / ".claude-work" / ".claude", "tmp": tmp_path}


def _bootstrap(world, capsys, *extra):
    def no_prompt(question):
        raise AssertionError(f"unexpected prompt: {question}")

    code = bootstrap.run(["--vault", str(world["vault"]), "--home", str(world["home"]), "--yes", *extra], ask=no_prompt)
    out = capsys.readouterr().out
    assert code == 0, out


def _text(world, capsys, *extra):
    code = doctor.run(["--vault", str(world["vault"]), "--home", str(world["home"]), *extra])
    return code, capsys.readouterr().out


def _normalised(out: str, tmp: Path) -> str:
    """The temp folder as `<tmp>`, the version as `<version>`, `/` for `\\`."""
    for root in sorted({str(tmp.resolve()), str(tmp)}, key=len, reverse=True):
        out = out.replace(root, "<tmp>")
    return out.replace(erudition.__version__, "<version>").replace("\\", "/")


def _golden(name: str, code: int, out: str, tmp: Path) -> None:
    path = GOLDEN / f"{name}.txt"
    text = f"exit {code}\n" + _normalised(out, tmp)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        pytest.fail(f"captured {path.name}; commit it and rerun")
    # read_text: a Windows checkout with core.autocrlf stores the file with \r\n.
    assert text == path.read_text(encoding="utf-8")


def test_text_of_a_healthy_personal_run_is_unchanged(healthy, capsys):  # noqa: F811
    code, out = _text(healthy, capsys)
    _golden("personal_healthy", code, out, healthy["tmp"])


def test_text_of_a_personal_run_with_access_is_unchanged(scoped, capsys):
    _bootstrap(scoped, capsys)
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    code, out = _text(scoped, capsys)
    _golden("personal_access", code, out, scoped["tmp"])


def test_text_of_a_scope_run_is_unchanged(scoped, capsys):
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    code, out = _text(scoped, capsys, "--scope", ACCOUNT)
    _golden("scope", code, out, scoped["tmp"])


def test_text_of_the_scope_shell_refusal_is_unchanged(scoped, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(scoped["config"]))
    monkeypatch.setattr(access, "current_account", lambda *args, **kwargs: access.PERSONAL_IDENTITY)
    code, out = _text(scoped, capsys)
    _golden("scope_shell_refusal", code, out, scoped["tmp"])


# --- registry --------------------------------------------------------------

FROZEN_CHECK_IDS = {
    "vault": "vault",
    "commands": "commands",
    "summarizer": "summarizer",
    "version": "version",
    "user_config": "user config",
    "host": "host",
    "mcp": "mcp",
    "claude_md": "CLAUDE.md",
    "skills": "skills",
    "required_skills": "required skills",
    "settings": "settings",
    "untracked": "untracked",
    "access": "access",
    "zones": "zones",
    "refusals": "refusals",
    "scope": "scope",
    "notes": "notes",
    "hooks": "hooks",
    "merge_guard": "merge guard",
    "powershell_guard": "PowerShell guard",
    "deny": "deny",
    "reach": "reach",
    "vault_hooks": "vault hooks",
    "login": "login",
    "git_email": "git email",
    "credential_helper": "credential helper",
    "gh_login": "gh login",
    "identity": "identity",
    "launcher": "launcher",
}


def test_check_ids_keep_every_frozen_id_and_name():
    """A rename or removal is schema 2; an addition only extends this copy."""
    assert doctor.CHECK_IDS == FROZEN_CHECK_IDS


# --- JSON shape ------------------------------------------------------------

STATUSES = {"ok", "warn", "fail", "info"}


def _json(world, capsys, *extra):
    code = doctor.run(["--vault", str(world["vault"]), "--home", str(world["home"]), "--json", *extra])
    out = capsys.readouterr().out
    return code, json.loads(out), out


def _assert_schema_1(doc: dict, code: int) -> None:
    assert list(doc) == ["schema", "erudition", "generated_at", "host", "scope", "vault", "checks", "failed"]
    assert doc["schema"] == 1 and doc["erudition"] == erudition.__version__
    assert doc["generated_at"].endswith("Z")
    for record in doc["checks"]:
        assert list(record) == ["id", "status", "subject", "detail", "fix"], record
        assert record["id"] in doctor.CHECK_IDS and record["status"] in STATUSES, record
        assert (record["fix"] is not None) == (record["status"] == "fail"), record
        assert isinstance(record["detail"], str), record
        assert record["subject"] is None or isinstance(record["subject"], str), record
    assert doc["failed"] == any(r["status"] == "fail" for r in doc["checks"])
    assert code == (1 if doc["failed"] else 0)


def test_json_of_a_healthy_machine_has_failed_false_and_exits_0(healthy, capsys):  # noqa: F811
    code, doc, out = _json(healthy, capsys)

    _assert_schema_1(doc, code)
    assert doc["failed"] is False and code == 0
    assert doc["scope"] is None and doc["host"] == "thisbox"
    assert doc["vault"] == str(healthy["vault"].absolute())
    assert out.endswith("}\n") and not out.endswith("\n\n") and "✅" not in out
    assert [r["id"] for r in doc["checks"]] == [
        "commands", "version", "user_config", "host", "mcp", "claude_md", "skills", "required_skills", "settings",
        "untracked",
    ]


def _edit_manifest(world, old, new):
    path = world["vault"] / "System" / "machines.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_json_of_a_broken_machine_records_each_problem_and_exits_1(scoped, capsys):
    _bootstrap(scoped, capsys)
    _edit_manifest(scoped, "[access]\n", '[checks.commands]\nno-such-tool-xyz = "https://example.com/x"\n\n[access]\n')
    bootstrap._remove_link(scoped["home"] / ".claude" / "skills" / "tdd")
    _edit_manifest(scoped, '"00-Inbox/Acme"]', '"00-Inbox/Acme", "03-Resources/Acme"]')

    code, doc, _ = _json(scoped, capsys)

    _assert_schema_1(doc, code)
    by_id = {}
    for record in doc["checks"]:
        by_id.setdefault(record["id"], []).append(record)
    assert [(r["status"], r["subject"]) for r in by_id["commands"]] == [("fail", "no-such-tool-xyz")]
    assert by_id["commands"][0]["fix"] == "install it: https://example.com/x"
    [skills] = by_id["skills"]
    assert skills["status"] == "fail" and skills["detail"] == "not linked: tdd" and skills["fix"] == "erudition bootstrap"
    [lock] = by_id["access"]
    assert lock["status"] == "warn" and lock["fix"] is None
    assert doc["failed"] is True and code == 1


def test_every_id_both_modes_emit_is_registered(scoped, capsys):
    _bootstrap(scoped, capsys)
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)

    code, personal, _ = _json(scoped, capsys)
    _assert_schema_1(personal, code)
    code, scope, _ = _json(scoped, capsys, "--scope", ACCOUNT)
    _assert_schema_1(scope, code)

    emitted = {r["id"] for r in personal["checks"] + scope["checks"]}
    assert emitted <= set(doctor.CHECK_IDS)
    assert {"access", "zones", "refusals", "scope", "notes", "deny", "identity"} <= emitted
    assert scope["scope"] == ACCOUNT
    assert [r["subject"] for r in scope["checks"] if r["id"] == "identity"] == ["email", "gh"]


def test_recording_an_unregistered_id_raises(capsys):
    report = doctor.Report(Path("."), False)
    with pytest.raises(KeyError):
        report.ok("not_a_check", "x")
    assert capsys.readouterr().out == "" and report.records == []


# --- early exits -----------------------------------------------------------


def test_no_vault_is_one_vault_fail_with_a_null_vault(tmp_path, capsys, monkeypatch):
    empty = tmp_path / "nowhere"
    empty.mkdir()
    monkeypatch.chdir(empty)

    code = doctor.run(["--home", str(empty), "--json"])

    doc = json.loads(capsys.readouterr().out)
    _assert_schema_1(doc, code)
    assert doc["vault"] is None and code == 1
    assert [(r["id"], r["status"]) for r in doc["checks"]] == [("vault", "fail")]


def test_a_folder_that_is_no_vault_is_a_vault_fail(tmp_path, capsys):
    code = doctor.run(["--vault", str(tmp_path), "--home", str(tmp_path), "--json"])

    doc = json.loads(capsys.readouterr().out)
    _assert_schema_1(doc, code)
    assert [(r["id"], r["status"]) for r in doc["checks"]] == [("vault", "fail")]


def test_no_vault_and_a_folder_that_is_no_vault_name_their_own_fix(tmp_path, capsys, monkeypatch):
    empty = tmp_path / "nowhere"
    empty.mkdir()
    monkeypatch.chdir(empty)
    assert doctor.run(["--home", str(empty)]) == 1
    assert capsys.readouterr().out == "❌ vault: no vault found → pass --vault <path>, or run erudition bootstrap\n"

    assert doctor.run(["--vault", str(empty), "--home", str(empty)]) == 1
    fix = "run erudition bootstrap --vault <your vault> (it rewrites the user config's vault_path)"
    assert capsys.readouterr().out == f"❌ vault: {empty.resolve()} has neither System/machines.toml nor .obsidian/: not a vault → {fix}\n"


def test_a_bad_manifest_is_a_vault_fail(scoped, capsys):
    (scoped["vault"] / "System" / "machines.toml").write_text("[bootstrap\n", encoding="utf-8")

    code, doc, _ = _json(scoped, capsys)

    _assert_schema_1(doc, code)
    assert [(r["id"], r["status"]) for r in doc["checks"]] == [("vault", "fail")]
    assert doc["vault"] == str(scoped["vault"].absolute())


def test_the_scope_shell_refusal_is_a_scope_fail_and_caches_nothing(scoped, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude-work" / ".claude"))
    # The refusal alone must stop the cache, even if the account lookup says personal.
    monkeypatch.setattr(access, "current_account", lambda *args, **kwargs: access.PERSONAL_IDENTITY)

    code = doctor.run(["--vault", str(scoped["vault"]), "--json"])

    doc = json.loads(capsys.readouterr().out)
    _assert_schema_1(doc, code)
    [record] = doc["checks"]
    assert record["id"] == "scope" and record["status"] == "fail"
    assert record["detail"] == bootstrap.scope_refusal(ACCOUNT)
    assert not (scoped["vault"] / ".erudition" / "doctor").exists()


def test_a_bad_manifest_caches_nothing_for_the_personal_account(scoped, capsys):
    (scoped["vault"] / "System" / "machines.toml").write_text("[bootstrap\n", encoding="utf-8")
    assert access.current_account(scoped["vault"]).kind == "personal"

    code = doctor.run(["--vault", str(scoped["vault"]), "--json"])

    doc = json.loads(capsys.readouterr().out)
    assert [(r["id"], r["status"]) for r in doc["checks"]] == [("vault", "fail")] and code == 1
    assert not (scoped["vault"] / ".erudition" / "doctor").exists()


def test_text_lines_before_a_check_that_raises_are_already_printed(scoped, capsys, monkeypatch):
    def broken(*args):
        raise RuntimeError("check blew up")

    monkeypatch.setattr(doctor, "check_host", broken)

    with pytest.raises(RuntimeError, match="check blew up"):
        doctor.run(["--vault", str(scoped["vault"]), "--home", str(scoped["home"])])

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"Vault: {scoped['vault']}"
    assert [line.split(":", 1)[0] for line in lines[1:]] == ["✅ commands", "✅ version", "❌ user config"]


# --- cache -----------------------------------------------------------------


def _cached(world, account):
    path = world["vault"] / ".erudition" / "doctor" / "thisbox" / f"{account}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _without_time(doc):
    return {k: v for k, v in doc.items() if k != "generated_at"}


def test_a_personal_json_run_caches_what_it_printed(scoped, capsys):
    code = doctor.run(["--vault", str(scoped["vault"]), "--json"])
    printed = json.loads(capsys.readouterr().out)

    assert _without_time(_cached(scoped, "personal")) == _without_time(printed)
    assert (scoped["vault"] / ".erudition" / ".gitignore").is_file()
    assert code == (1 if printed["failed"] else 0)


def test_a_personal_text_run_caches_too(scoped, capsys):
    code = doctor.run(["--vault", str(scoped["vault"])])

    out = capsys.readouterr().out
    cached = _cached(scoped, "personal")
    _assert_schema_1(cached, code)
    assert out.startswith("Vault: ") and len(out.splitlines()) == len(cached["checks"]) + 1


def test_a_scope_run_caches_under_the_account(scoped, capsys):
    doctor.run(["--vault", str(scoped["vault"]), "--json", "--scope", ACCOUNT])
    printed = json.loads(capsys.readouterr().out)

    assert _without_time(_cached(scoped, ACCOUNT)) == _without_time(printed)
    assert printed["scope"] == ACCOUNT and _cached(scoped, "personal") is None


@pytest.mark.parametrize("extra", [
    ["--home", "<home>"],
    ["--scope", "../x"],
    ["--scope", "globex"],
    ["--scope", "personal"],
])
def test_no_cache_for_another_home_a_bad_scope_name_or_an_unknown_account(scoped, capsys, extra):
    extra = [str(scoped["home"]) if arg == "<home>" else arg for arg in extra]

    doctor.run(["--vault", str(scoped["vault"]), *extra])

    assert not (scoped["vault"] / ".erudition" / "doctor").exists()
    assert not (scoped["vault"] / ".erudition" / "x.json").exists()
    assert not (scoped["tmp"] / "x.json").exists()


def test_a_failed_cache_write_is_one_stderr_line_and_keeps_the_exit_code(scoped, capsys, monkeypatch):
    expected = doctor.run(["--vault", str(scoped["vault"]), "--json"])
    capsys.readouterr()

    def refuse(*args):
        raise OSError("disk full")

    monkeypatch.setattr(doctor, "write_cache", refuse)
    code = doctor.run(["--vault", str(scoped["vault"]), "--json"])

    captured = capsys.readouterr()
    json.loads(captured.out)
    assert code == expected
    assert len(captured.err.splitlines()) == 1 and "disk full" in captured.err


# --- notes -----------------------------------------------------------------


def test_a_writable_zone_entry_that_is_a_file_passes_notes(scoped, capsys):
    (scoped["vault"] / "00-Inbox" / "Acme").rmdir()
    (scoped["vault"] / "00-Inbox" / "Acme.md").write_text("inbox\n", encoding="utf-8")
    _edit_manifest(scoped, '"00-Inbox/Acme"]', '"00-Inbox/Acme.md"]')
    approve(scoped["vault"])

    _, out = _text(scoped, capsys, "--scope", ACCOUNT)

    assert "✅ notes: 01-Projects/Acme, 00-Inbox/Acme.md" in out, out


def test_a_pins_file_that_nobody_wrote_yet_is_not_missing(scoped, capsys):
    """Without it the floor is the pin; the first `erudition pin` above that writes it."""
    _every_zone_entry_exists(scoped, None)
    _edit_manifest(scoped, '"00-Inbox/Acme"]', '"00-Inbox/Acme", "System/pins.toml"]')
    approve(scoped["vault"])

    assert "✅ zones: 2 zone(s), every notes path exists" in _text(scoped, capsys)[1].splitlines()
    assert "✅ notes: 01-Projects/Acme, 00-Inbox/Acme, System/pins.toml" in _text(scoped, capsys, "--scope", ACCOUNT)[1]


def test_a_missing_zone_entry_fails_notes_with_the_create_fix(scoped, capsys):
    (scoped["vault"] / "00-Inbox" / "Acme").rmdir()

    _, out = _text(scoped, capsys, "--scope", ACCOUNT)

    assert "❌ notes: missing 00-Inbox/Acme → create them in the vault" in out, out
    # Never bootstrapped for the scope: its config folder holds nothing.
    assert "❌ settings: " in out and "settings.json is missing → erudition bootstrap --scope acme" in out
    assert "❌ CLAUDE.md: " in out and "CLAUDE.md is missing → erudition bootstrap --scope acme" in out
    assert "❌ mcp: no eru server in " in out


# --- the CLI ---------------------------------------------------------------


def _cli(world, *args, config_dir=None):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8", "CLAUDE_CONFIG_DIR")}
    env.update(HOME=str(world["home"]), USERPROFILE=str(world["home"]))
    if config_dir is not None:
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    return subprocess.run([sys.executable, "-m", "erudition", *args], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=120)


def test_a_work_account_running_doctor_json_is_refused_in_plain_text(scoped):
    result = _cli(scoped, "doctor", "--json", "--vault", str(scoped["vault"]), config_dir=scoped["config"])

    assert result.returncode == 1
    assert result.stdout == f"Refused: only the personal account can run erudition doctor (this is {ACCOUNT}).\n"


def test_help_lists_json(scoped):
    result = _cli(scoped, "doctor", "--help")

    assert result.returncode == 0 and "--json" in result.stdout


# --- what a run reports for each part it finds broken ------------------------------


def _no_config_dir(world, monkeypatch):
    _edit_manifest(world, 'config_dir = "~/.claude-work/.claude"\n', "")
    approve(world["vault"])


def _mcp_env_changed(world, monkeypatch):
    path = world["config"] / ".claude.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["mcpServers"]["eru"]["env"]["ERUDITION_SCOPE"] = "other"
    path.write_text(json.dumps(data), encoding="utf-8")


def _no_skills_dir(world, monkeypatch):
    _edit_manifest(world, 'skills_dir = "System/Claude/skills"\n', "")


def _hooks_removed(world, monkeypatch):
    path = world["config"] / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["hooks"]
    path.write_text(json.dumps(data), encoding="utf-8")


def _vault_settings_not_json(world, monkeypatch):
    (world["vault"] / ".claude").mkdir()
    (world["vault"] / ".claude" / "settings.json").write_text("{", encoding="utf-8")


def _vault_settings_too_deep(world, monkeypatch):
    (world["vault"] / ".claude").mkdir()
    (world["vault"] / ".claude" / "settings.json").write_text("[" * 200_000, encoding="utf-8")


def _lock_gone_after_the_scope_was_read(world, monkeypatch):
    """The lock disappears between run_scope's read of it and the deny check's."""
    from erudition.manifest import load_manifest

    vault = world["vault"]
    scope = bootstrap.approved_scope(vault, load_manifest(vault), ACCOUNT)
    monkeypatch.setattr(bootstrap, "approved_scope", lambda *args: scope)
    (vault / access.LOCK_PATH).unlink()


def _every_zone_entry_exists(world, monkeypatch):
    (world["vault"] / "Memory").mkdir()
    (world["vault"] / "Memory" / "writing.md").write_text("x\n", encoding="utf-8")
    (world["vault"] / "Templates").mkdir()


def _claude_answering(auth_status_py):
    """A `claude` first on PATH whose every call runs `auth_status_py`."""
    def make(world, monkeypatch):
        bin_dir = world["tmp"] / "bin2"
        bin_dir.mkdir()
        (bin_dir / "fake.py").write_text(f"import json, sys\n{auth_status_py}\n", encoding="utf-8")
        _executable(bin_dir, "claude", bin_dir / "fake.py")
        monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    return make


def _no_claude(world, monkeypatch):
    monkeypatch.setenv("PATH", str(world["tmp"] / "empty"))


_REAL_GH_LOGIN = doctor._gh_login  # `scoped` stubs it


def _no_gh(world, monkeypatch):
    monkeypatch.setattr(doctor, "_gh_login", _REAL_GH_LOGIN)
    monkeypatch.setenv("PATH", str(world["tmp"] / "empty"))


def _gh_that_cannot_start(world, monkeypatch):
    _no_gh(world, monkeypatch)
    gh = world["tmp"] / "empty" / ("gh.exe" if os.name == "nt" else "gh")
    gh.parent.mkdir()
    gh.write_text("not a program\n", encoding="utf-8")  # found on PATH, but the OS won't run it
    gh.chmod(0o755)


SET_UP_BY_0_23 = {
    "SessionStart": [(None, "session-start")], "Stop": [(None, "stop")], "SessionEnd": [(None, "session-end")],
    "PreToolUse": [("Bash", "git-guard"), (review.MERGE_MATCHER, "git-guard"), ("Edit|Write|NotebookEdit", "ticket-gate")],
    "PostToolUse": [(threads.MATCHER, "thread-filter")], "UserPromptSubmit": [(None, "prompt")]}
"""The hooks that 0.23.0's `bootstrap --scope` writes, by event."""


def _set_up_by_0_23(world) -> dict:
    """The account's settings as that version left them."""
    path = world["config"] / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    settings["hooks"] = {event: [{**({"matcher": matcher} if matcher else {}),
                                  "hooks": [{"type": "command", "command": f"erudition hook {hook} --scope {ACCOUNT}"}]} for matcher, hook in groups]
                         for event, groups in SET_UP_BY_0_23.items()}
    path.write_text(json.dumps(settings), encoding="utf-8")
    return settings


def test_an_account_that_an_earlier_version_set_up_is_warned_and_fails_nothing(scoped, capsys):
    """An upgrade runs the new version's doctor before it takes it, and takes
    none that fails what the version in use doesn't: a hook that is new here
    would keep every machine with a second account on the old one."""
    _bootstrap(scoped, capsys)
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    _set_up_by_0_23(scoped)

    code, out = _text(scoped, capsys, "--scope", ACCOUNT)

    assert code == 0 and [line for line in out.splitlines() if " hooks: " in line and "vault" not in line] == [
        "⚠️ hooks: settings.json lacks git-guard on PowerShell, new since this account was set up (erudition bootstrap --scope acme adds it)",
        "⚠️ hooks: settings.json runs git-guard and thread-filter as Erudition wrote them before 0.25.0: a command runs unchecked and a thread "
        "is shown whole when Erudition itself is broken or missing (erudition bootstrap --scope acme renews them)"], out
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    assert "✅ hooks: carry --scope acme" in _text(scoped, capsys, "--scope", ACCOUNT)[1].splitlines()


@pytest.mark.parametrize("event", SET_UP_BY_0_23)
def test_an_account_that_lacks_an_older_hook_still_fails(scoped, capsys, event):
    _bootstrap(scoped, capsys)
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    settings = _set_up_by_0_23(scoped)
    settings["hooks"][event].pop(0)
    (scoped["config"] / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    code, out = _text(scoped, capsys, "--scope", ACCOUNT)

    assert code == 1 and "❌ hooks: settings.json lacks the --scope acme hooks → erudition bootstrap --scope acme" in out.splitlines(), out


@pytest.mark.parametrize(("breaks", "scope", "expected"), [
    (_no_config_dir, ACCOUNT, "❌ scope: account acme has no config_dir → add config_dir to [accounts.acme]"),
    (_mcp_env_changed, ACCOUNT, "❌ mcp: eru has the wrong command or env → erudition bootstrap --scope acme"),
    (_no_skills_dir, ACCOUNT, "❌ skills: the manifest has no [bootstrap] skills_dir → add it"),
    (_hooks_removed, ACCOUNT, "❌ hooks: settings.json lacks the --scope acme hooks → erudition bootstrap --scope acme"),
    (_vault_settings_not_json, ACCOUNT, "⚠️ vault hooks: {vault} isn't valid JSON (*); can't check it"),
    (_vault_settings_too_deep, ACCOUNT, "⚠️ vault hooks: {vault} isn't valid JSON (nested too deep); can't check it"),
    (_lock_gone_after_the_scope_was_read, ACCOUNT,
     f"❌ deny: {access.LOCK_PATH} is missing → run `erudition access approve` as the personal account"),
    (_every_zone_entry_exists, None, "✅ zones: 2 zone(s), every notes path exists"),
    (_claude_answering('print(json.dumps({"loggedIn": True, "orgName": "Acme Org"}))'), ACCOUNT,
     "ℹ️ login: logged in to Acme Org"),
    (_claude_answering('print("not json")'), ACCOUNT, "ℹ️ login: unknown (claude auth status failed)"),
    (_claude_answering("sys.exit(1)"), ACCOUNT, "ℹ️ login: unknown (claude auth status failed)"),
    (_no_claude, ACCOUNT, "ℹ️ login: claude not found"),
    (_no_gh, ACCOUNT, "ℹ️ gh login: not logged in (or gh not found)"),
    (_gh_that_cannot_start, ACCOUNT, "ℹ️ gh login: not logged in (or gh not found)"),
], ids=["no config_dir", "mcp env", "no skills_dir", "no hooks", "vault settings", "vault settings too deep", "lock gone", "zones",
        "logged in", "auth not json", "auth fails", "no claude", "no gh", "gh can't start"])
def test_each_broken_part_gets_its_own_line(scoped, capsys, monkeypatch, breaks, scope, expected):
    _bootstrap(scoped, capsys)
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    breaks(scoped, monkeypatch)

    _, out = _text(scoped, capsys, *(["--scope", scope] if scope else []))

    expected = expected.replace("{vault}", str(scoped["vault"] / ".claude" / "settings.json"))
    assert [line for line in out.splitlines() if fnmatch.fnmatchcase(line, expected.replace("[", "[[]"))], out
