"""The session-start doctor line (v7 ticket 05): read from the cache 02's
writer leaves, shown by ID and status only, never running doctor."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys

import pytest

import erudition
import update_world
from erudition import brief as brief_module, doctor, hook_start
from erudition.config import from_project_folder
from erudition.manifest import host_key
from test_hooks_scope import AMBER, _brief, _context, _hook, _write, env  # noqa: F401

SENTINEL = "SENTINEL-detail-text"
TAIL = "from the personal account"


def _cache(env, account, records, age_days=0, mutate=None):
    """Write `account`'s cache with doctor's real writer. `records` is a list
    of (status, id, subject)."""
    r = doctor.Report(env["tmp"], False, echo=False)
    for status, check, subject in records:
        if status == "fail":
            r.fail(check, f"{SENTINEL} {check}", f"{SENTINEL} fix", subject)
        else:
            getattr(r, status)(check, f"{SENTINEL} {check}", subject)
    doc = doctor.document(r, None if account == "personal" else account, env["vault"])
    doc["generated_at"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=age_days, minutes=5)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    if mutate:
        mutate(doc)
    return doctor.write_cache(env["vault"], account, doc)


def _line(env, capsys):
    lines = [x for x in _brief(env, capsys).splitlines() if x.startswith("doctor")]
    assert len(lines) <= 1
    return lines[0] if lines else None


def test_all_ok_gives_no_line(env, capsys):
    _cache(env, "tundra", [("ok", "vault", None), ("info", "host", None)])
    assert _line(env, capsys) is None


def test_problems_list_fails_first_each_id_once_three_at_most(env, capsys):
    _cache(env, "tundra", [("warn", "settings", None), ("fail", "commands", "git"), ("fail", "skills", None),
                            ("warn", "hooks", None), ("fail", "commands", "uv"), ("ok", "vault", None)])
    assert _line(env, capsys) == (
        f"doctor (today): ❌ commands, ❌ skills, ⚠️ settings, +1 more → run erudition doctor --scope tundra {TAIL}")


def test_missing_file(env, capsys):
    assert _line(env, capsys) == (
        f"doctor: no result on this host yet → run erudition doctor --scope tundra {TAIL}")


def test_stale_all_ok(env, capsys):
    _cache(env, "tundra", [("ok", "vault", None)], age_days=8)
    assert _line(env, capsys) == (
        f"doctor (8d ago, stale): no problems then → rerun erudition doctor --scope tundra {TAIL}")


def test_age_is_whole_days_and_stale_after_seven(env, capsys):
    _cache(env, "tundra", [("fail", "skills", None)], age_days=1)
    assert _line(env, capsys).startswith("doctor (1d ago): ❌ skills")
    _cache(env, "tundra", [("fail", "skills", None)], age_days=7)
    assert _line(env, capsys).startswith("doctor (7d ago): ❌ skills")
    _cache(env, "tundra", [("fail", "skills", None)], age_days=9)
    assert _line(env, capsys).startswith("doctor (9d ago, stale): ❌ skills")
    _cache(env, "tundra", [("ok", "vault", None)], age_days=7)
    assert _line(env, capsys) is None


def _unreadable(env, capsys):
    return _line(env, capsys) == f"doctor: last result unreadable → rerun erudition doctor --scope tundra {TAIL}"


@pytest.mark.parametrize("text", ["{not json", "[" * 200_000], ids=["torn", "deep"])
def test_bad_json_is_unreadable(env, capsys, text):
    path = _cache(env, "tundra", [("ok", "vault", None)])
    path.write_text(text, encoding="utf-8")
    assert _unreadable(env, capsys)


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(schema=2),
    lambda d: d["checks"].append({"id": "made_up", "status": "fail", "subject": None, "detail": "", "fix": ""}),
    lambda d: d["checks"][0].update(status="catastrophic"),
    lambda d: d.pop("checks"),
    lambda d: d.update(generated_at="yesterday"),
    lambda d: d.update(checks="skills"),
    lambda d: d["checks"][0].update(id=["skills"]),
])
def test_invalid_documents_are_unreadable(env, capsys, mutate):
    _cache(env, "tundra", [("ok", "vault", None)], mutate=mutate)
    assert _unreadable(env, capsys)


def test_a_json_list_is_unreadable(env, capsys):
    path = _cache(env, "tundra", [("ok", "vault", None)])
    path.write_text("[1]", encoding="utf-8")
    assert _unreadable(env, capsys)
    assert doctor.read_cached(env["vault"], "..", "tundra") == "unreadable"  # a host name that is a path


def test_scoped_brief_ignores_personal_file_and_never_shows_details(env, capsys):
    _cache(env, "personal", [("fail", "skills", None), ("fail", "deny", None)])
    assert _line(env, capsys) == (
        f"doctor: no result on this host yet → run erudition doctor --scope tundra {TAIL}")
    _cache(env, "tundra", [("fail", "deny", None)])
    brief = _brief(env, capsys)
    assert SENTINEL not in brief and "skills" not in brief
    assert str(env["vault"]) not in brief


def test_the_line_follows_the_header(env, capsys):
    _cache(env, "tundra", [("fail", "skills", None)])
    lines = _brief(env, capsys).splitlines()
    assert lines[0].startswith("Scope tundra") and lines[1].startswith("doctor (today)")


def test_line_is_at_most_200_bytes(env, capsys):
    ids = ["vault", "required_skills", "credential_helper", "user_config"]
    _cache(env, "tundra", [("fail", i, None) for i in ids] + [("warn", "gh_login", None)], age_days=100)
    line = _line(env, capsys)
    assert len(line.encode("utf-8")) <= 200
    assert line.startswith("doctor (100d ago, stale): ❌ vault, ❌ required_skills, ❌ credential_helper, +2 more")


def test_long_account_name_drops_ids_then_shows_more():
    doc = {"checks": [{"id": "skills", "status": "fail"}, {"id": "hooks", "status": "warn"}],
           "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    line = doctor.doctor_line(doc, "a" * 105)
    assert len(line.encode("utf-8")) <= 200 and " more " in line


def test_worst_case_brief_fits_and_keeps_doctor_line_and_gotchas(env, capsys):
    long_now = "\n".join(f"- [ ] item {i} " + "x" * 2000 for i in range(8))
    state = ("\n## State\n**Where to look first:**\n"
             + "\n".join(f"- look {i} " + "y" * 2000 for i in range(20)) + "\n")
    gotchas = "## Gotchas\n" + "\n".join(f"- gotcha {i} " + "z" * 2000 for i in range(40)) + "\n\n"
    decisions = "\n".join(f"- 2026-12-0{i} " + "d" * 400 for i in range(1, 9))
    text = (AMBER.replace("- [ ] fix the login flow", long_now)
            .replace("## Why\nClient app.\n", "## Why\nClient app.\n" + state)
            .replace("## Links\n", gotchas + "## Links\n")
            .replace("- 2026-12-04 Deploy on Fly.", decisions))
    _write(env["vault"] / "01-Projects/Tundra/Amber/Amber.md", text)
    daily = next((env["vault"] / "Daily").iterdir())
    _write(daily, "---\ntype: daily\n---\n\n## Log\n" + "".join(f"- [[Amber]] {'w' * 300} (manual)\n" for _ in range(8)))
    _cache(env, "tundra", [("fail", "vault", None), ("fail", "credential_helper", None),
                            ("fail", "required_skills", None), ("warn", "gh_login", None)], age_days=100)
    brief = _brief(env, capsys)
    assert len(brief.encode("utf-8")) <= brief_module.BRIEF_LIMIT
    assert "doctor (100d ago, stale): ❌ vault" in brief
    assert "Gotchas:\n- gotcha 39" in brief and "[[Amber#Gotchas]]" in brief
    for part in ("Now:", "Where to look first:", "Next ticket: 02 login-fix", "Recent decisions:", "Recent Log:"):
        assert part in brief


def test_a_failing_reader_fails_open(env, capsys, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError(SENTINEL)

    monkeypatch.setattr(doctor, "read_cached", boom)
    code, out, err = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    brief = _context(out)
    assert code == 0 and brief.startswith("Scope tundra") and "doctor" not in brief
    assert err.strip().splitlines() == ["doctor line skipped"]


def test_personal_line(env):
    config = from_project_folder()
    _cache(env, "personal", [("fail", "skills", None)])
    assert hook_start._session_lines(config, {}) == ["doctor (today): ❌ skills → run erudition doctor"]
    _cache(env, "personal", [("ok", "vault", None)])
    assert hook_start._session_lines(config, {}) == []
    _cache(env, "personal", [("ok", "vault", None)], age_days=9)
    assert hook_start._session_lines(config, {}) == ["doctor (9d ago, stale): no problems then → rerun erudition doctor"]


def _both(env, capsys) -> list[str | None]:
    """What a session of the personal account and one of tundra's are told."""
    lines = hook_start._session_lines(from_project_folder(), {})
    assert len(lines) <= 1
    return [lines[0] if lines else None, _line(env, capsys)]


ENDS = ("→ run erudition doctor", f"→ run erudition doctor --scope tundra {TAIL}")


@pytest.mark.parametrize("by, said", [(erudition.__version__, "❌ version, ❌ skills"), ("0.0.1", "❌ skills")])
def test_what_another_version_said_of_the_version_is_left_out(env, capsys, by, said):
    """It is about an Erudition that isn't in use any more, as Home has it."""
    for account in ("personal", "tundra"):
        _cache(env, account, [("fail", "version", None), ("fail", "skills", None)], mutate=lambda d: d.update(erudition=by))
    assert _both(env, capsys) == [f"doctor (today): {said} {end}" for end in ENDS]
    for account in ("personal", "tundra"):
        _cache(env, account, [("warn", "version", None)], mutate=lambda d: d.update(erudition=by))
    assert _both(env, capsys) == ([None, None] if by == "0.0.1" else [f"doctor (today): ⚠️ version {end}" for end in ENDS])


@pytest.mark.parametrize("current, by, is_said", [
    (update_world.NEXT, update_world.NOW, False), (update_world.NEXT, update_world.NEXT, True), (None, update_world.NOW, True), ("a folder", update_world.NOW, True)])
def test_the_version_in_use_is_the_one_a_new_start_gets(env, capsys, monkeypatch, current, by, is_said):
    """A session can run an older one still. Where none can be told, it is
    the one that runs."""
    here = update_world.Machine(env["tmp"], env["vault"], kept=(update_world.NOW, update_world.NEXT))
    monkeypatch.setattr(sys, "prefix", str(here.prefix))
    monkeypatch.setattr(erudition, "__version__", update_world.NOW)
    (here.home / "current").unlink()
    if current == "a folder":
        (here.home / "current").mkdir()
    elif current:
        here.uses(current)
    for account in ("personal", "tundra"):
        _cache(env, account, [("fail", "version", None)], mutate=lambda d: d.update(erudition=by))
    assert [bool(line) for line in _both(env, capsys)] == [is_said, is_said]


def test_personal_missing_and_unreadable(env):
    config = from_project_folder()
    assert hook_start._session_lines(config, {}) == ["doctor: no result on this host yet → run erudition doctor"]
    path = _cache(env, "personal", [("ok", "vault", None)])
    path.write_text("nope", encoding="utf-8")
    assert hook_start._session_lines(config, {}) == ["doctor: last result unreadable → rerun erudition doctor"]


def test_the_real_hook_as_a_subprocess(env):
    _cache(env, "tundra", [("fail", "skills", None)])
    child_env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE")}
    child_env.update(CLAUDE_CONFIG_DIR=str(env["config"]), ERUDITION_VAULT_PATH=str(env["vault"]),
                     ERUDITION_HOST=host_key())
    done = subprocess.run([sys.executable, "-m", "erudition", "hook", "session-start", "--scope", "tundra"],
                          input=json.dumps({"cwd": str(env["repo"])}), capture_output=True, text=True,
                          env=child_env, timeout=60)
    assert done.returncode == 0, done.stderr
    context = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert f"doctor (today): ❌ skills → run erudition doctor --scope tundra {TAIL}" in context
    assert SENTINEL not in context


def _without_hosts(env):
    import re

    from erudition.manifest import DEFAULT_MANIFEST_PATH, load_manifest

    path = env["vault"] / DEFAULT_MANIFEST_PATH
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r"(?ms)^\[hosts\.[^\]]*\]\n.*?(?=^\[(?!hosts\.)|\Z)", "", text), encoding="utf-8")
    assert not load_manifest(env["vault"]).hosts


def test_personal_line_shows_a_cached_fail_in_a_vault_without_hosts(env):
    _without_hosts(env)
    _cache(env, "personal", [("fail", "skills", None)])
    assert hook_start._session_lines(from_project_folder(), {}) == ["doctor (today): ❌ skills → run erudition doctor"]


def test_personal_vault_without_hosts_and_no_file_is_quiet(env):
    _without_hosts(env)
    assert hook_start._session_lines(from_project_folder(), {}) == []


@pytest.mark.parametrize("kind", ["problems", "missing", "unreadable", "stale"])
def test_every_line_kind_fits_200_bytes_for_a_190_char_account(kind):
    now = dt.datetime.now(dt.timezone.utc)
    checks = {"problems": [{"id": "skills", "status": "fail"}, {"id": "hooks", "status": "warn"}],
              "stale": [{"id": "vault", "status": "ok"}]}
    days = {"problems": 0, "stale": 30}
    result = kind if kind in ("missing", "unreadable") else {
        "checks": checks[kind], "generated_at": (now - dt.timedelta(days=days[kind])).strftime(doctor.CACHE_TIME)}
    line = doctor.doctor_line(result, "a" * 190)
    assert line.startswith("doctor") and len(line.encode("utf-8")) <= 200
