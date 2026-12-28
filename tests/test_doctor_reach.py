"""Doctor's `reach` check (v14 ticket 07): what an account can reach, proved by
running the `erudition` on PATH on a made-up answer. The command is the real
one unless a test puts another first on PATH, standing in for a wrong
install. The passing text is pinned by `fixtures/doctor_golden/scope.txt`."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from repo_world import build

from erudition import access, doctor, home
from erudition.config import load_config
from test_bootstrap_scope import setup  # noqa: F401  (a fixture scoped uses)
from test_doctor import _executable
from test_doctor_json import ACCOUNT, _bootstrap, scoped  # noqa: F401  (a fixture)
from test_health import synced  # noqa: F401  (a fixture)


@pytest.fixture
def ready(scoped, capsys):  # noqa: F811
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    return scoped


def _checks(world, capsys) -> dict[str, dict]:
    doctor.run(["--vault", str(world["vault"]), "--home", str(world["home"]), "--scope", ACCOUNT, "--json"])
    return {c["id"]: c for c in json.loads(capsys.readouterr().out)["checks"]}


def _failed(world, capsys) -> list[str]:
    return [name for name, check in _checks(world, capsys).items() if check["status"] == "fail"]


def _install(world, body: str) -> None:
    """Put another `erudition` first on PATH."""
    script = world["tmp"] / "bin" / "other_erudition.py"
    script.write_text(body, encoding="utf-8")
    _executable(world["tmp"] / "bin", "erudition", script)


@pytest.mark.parametrize(("broken", "checks"), [("hook", ["hooks", "reach"]), ("rule", ["deny"])])
def test_settings_without_a_filter_or_a_rule_fail_until_bootstrap(ready, capsys, broken, checks):
    assert _failed(ready, capsys) == []
    path = ready["config"] / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    if broken == "hook":
        del settings["hooks"]["PostToolUse"]
    else:
        settings["permissions"]["deny"] = [r for r in settings["permissions"]["deny"] if "history.jsonl" not in r]
    path.write_text(json.dumps(settings), encoding="utf-8")
    assert _failed(ready, capsys) == checks
    _bootstrap(ready, capsys, "--scope", ACCOUNT)
    assert _failed(ready, capsys) == []


@pytest.mark.parametrize(("body", "what"), [
    ("print('{}')", "let a closed thread through"),
    ("import json, sys\ncall = json.load(sys.stdin)\nprint(json.dumps({'hookSpecificOutput': "
     "{'updatedMCPToolOutput': call['tool_response']}}))", "let a closed thread through"),
    ("import sys\nsys.exit('unknown hook: thread-filter')", f"can't run, so every thread is hidden from {ACCOUNT}, its own included"),
    ("print('usage: erudition')", f"can't run, so every thread is hidden from {ACCOUNT}, its own included"),
])
def test_a_wrong_install_fails_until_it_is_replaced(ready, capsys, body, what):
    _install(ready, body)
    found = _checks(ready, capsys)["reach"]
    assert found["status"] == "fail" and what in found["detail"]
    assert found["fix"] == f"erudition upgrade, then erudition bootstrap --yes --scope {ACCOUNT}"
    for path in (ready["tmp"] / "bin").glob("erudition*"):
        path.unlink()
    assert _failed(ready, capsys) == []


def test_a_filter_that_cannot_run_shows_every_thread_in_the_form_from_before_the_net(ready, capsys):
    path = ready["config"] / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    settings["hooks"]["PostToolUse"][0]["hooks"] = [{"type": "command", "command": f"erudition hook thread-filter --scope {ACCOUNT}"}]
    path.write_text(json.dumps(settings), encoding="utf-8")
    _install(ready, "import sys\nsys.exit(1)")
    assert _checks(ready, capsys)["reach"]["detail"] == f"the installed thread filter can't run, so {ACCOUNT} can read every account's threads"


@pytest.mark.parametrize("text", ["{ not json", "[]", '{"providerInstances": []}', '{"providerInstances": {"a": 1}}', "[" * 200_000, None],
                         ids=["torn", "list", "no instances", "no objects", "deep", "missing"])
def test_an_unknown_form_of_t3_codes_settings_warns(ready, capsys, monkeypatch, text):
    data = ready["tmp"] / "t3" / "userdata"
    data.mkdir(parents=True)
    if text is not None:
        (data / "settings.json").write_text(text, encoding="utf-8")
    monkeypatch.setenv("T3CODE_HOME", str(data.parent))
    _bootstrap(ready, capsys, "--scope", ACCOUNT)
    found = _checks(ready, capsys)
    assert found["reach"]["status"] == "warn" and "a form Erudition doesn't know" in found["reach"]["detail"]
    assert [c["id"] for c in found.values() if c["status"] == "fail"] == []


def test_a_filter_that_hides_everything_warns(ready, capsys):
    """Safe, and useless: the account's own threads are hidden too."""
    _install(ready, "import json\nfrom erudition import threads\nprint(json.dumps({'hookSpecificOutput': "
                    "{'updatedMCPToolOutput': json.dumps(threads.HIDDEN)}}))")
    found = _checks(ready, capsys)["reach"]
    assert found["status"] == "warn" and "hides every thread" in found["detail"]


def test_with_t3_code_here_the_detail_says_nothing_about_it(ready, capsys, monkeypatch):
    data = ready["tmp"] / "t3" / "userdata"
    data.mkdir(parents=True)
    (data / "settings.json").write_text('{"providerInstances": {"a": {"driver": "claudeAgent"}}}', encoding="utf-8")
    monkeypatch.setenv("T3CODE_HOME", str(data.parent))
    found = _checks(ready, capsys)["reach"]
    assert found["status"] == "ok" and "T3 Code wasn't found" not in found["detail"]


def test_the_check_leaves_no_refusal_and_no_map(ready, capsys):
    before = {p: p.read_bytes() for p in ready["vault"].rglob("*") if p.is_file()}
    _checks(ready, capsys)
    assert {p: p.read_bytes() for p in ready["vault"].rglob("*") if p.is_file()} == before


def test_a_failure_reaches_the_other_machines_home_screen(synced, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setenv("HOME", str(synced["home"]))
    monkeypatch.setenv("USERPROFILE", str(synced["home"]))
    _bootstrap(synced, capsys, "--scope", ACCOUNT)
    _install(synced, "print('{}')")
    doctor.run(["--vault", str(synced["vault"]), "--scope", ACCOUNT])
    published = json.loads((synced["vault"] / "System/health/thisbox.json").read_text(encoding="utf-8"))
    assert published["accounts"][ACCOUNT]["failed"] == ["reach"]

    monkeypatch.setenv("ERUDITION_HOST", "otherbox")
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(synced["vault"]))
    page = home.build(load_config(), dt.datetime.now(dt.timezone.utc), home.SeenStore(synced["vault"]))
    assert [(i["title"], i["account"], i["command"]) for i in page["needs_you"]["items"] if i["kind"] == "check"] == [
        ("Reach failed on thisbox", ACCOUNT, f"erudition doctor --scope {ACCOUNT}")]
    assert access.PERSONAL not in published["accounts"]


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


def test_doctor_warns_when_the_lock_has_no_projects_root_for_this_host(world, monkeypatch, capsys):
    from erudition import doctor

    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    doctor.check_scope_deny(doctor.Report(world.home, False), {"permissions": {"deny": []}}, world.vault, "tundra",
                            "fix")
    assert "no projects_root for newbox" in capsys.readouterr().out
