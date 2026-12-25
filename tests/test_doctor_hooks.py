"""Doctor on settings that keep Erudition's hooks from their work (v22/08, fix
11): Claude Code has them all switched off, runs one in the background, or
has a file that nobody can read."""

from __future__ import annotations

import json
import subprocess

import pytest

from erudition import denyrules, doctor
from test_bootstrap import _unread, setup  # noqa: F401  (a fixture healthy uses)
from test_doctor import _doctor, healthy  # noqa: F401  (a fixture)
from test_doctor_json import ACCOUNT, _bootstrap, _text, scoped  # noqa: F401  (a fixture)


@pytest.fixture(autouse=True)
def managed(tmp_path, monkeypatch):
    """The folder of whoever manages the machine: never this machine's own."""
    folder = tmp_path / "managed"
    monkeypatch.setattr(doctor, "_managed_folder", lambda: folder)
    return folder


@pytest.fixture
def ready(scoped, capsys):  # noqa: F811
    _bootstrap(scoped, capsys)
    _bootstrap(scoped, capsys, "--scope", ACCOUNT)
    return scoped


def _set(path, **keys):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.write_text(json.dumps({**data, **keys}), encoding="utf-8")
    return path


def _lines(out, check):
    return [line for line in out.splitlines() if line.partition(" ")[2].startswith(f"{check}: ")]


def _of_the_account(world, capsys):
    code, out = _text(world, capsys, "--scope", ACCOUNT)
    assert code == 0 and "❌" not in out, out
    return out


def _repo(world, name, closed=False):
    """A repo that no zone claims, or one with no origin, which is the person's own."""
    folder = world["tmp"] / "Code" / name
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True, stdin=subprocess.DEVNULL)
    if not closed:
        origin = f"https://github.com/somebody/{name}.git"
        subprocess.run(["git", "-C", str(folder), "remote", "add", "origin", origin], check=True, stdin=subprocess.DEVNULL)
    return folder


CARRIED = f"✅ hooks: carry --scope {ACCOUNT}"
LOST = "so git-guard refuses nothing and thread-filter hides nothing"


def test_all_hooks_switched_off_are_named_with_what_that_opens(ready, capsys):
    path = _set(ready["config"] / "settings.json", disableAllHooks=True)
    out = _of_the_account(ready, capsys)
    assert _lines(out, "hooks") == [f"⚠️ hooks: {path} switches every hook of Claude Code off (`disableAllHooks`), {LOST}: set it to false"]
    assert _lines(out, "reach") == [
        f"⚠️ reach: Claude Code doesn't use the thread filter (hooks says why), so {ACCOUNT} can read every account's threads"]


def test_all_hooks_switched_off_are_named_for_the_personal_account_too(healthy, capsys):  # noqa: F811
    path = _set(healthy["home"] / ".claude" / "settings.json", disableAllHooks=True)
    code, out = _doctor(healthy, capsys)
    assert code == 0 and _lines(out, "hooks") == [
        f"⚠️ hooks: {path} switches every hook of Claude Code off (`disableAllHooks`), so git-guard refuses nothing: set it to false"]


@pytest.mark.parametrize("value", [False, None, "true", 1])
def test_only_true_switches_them_off(ready, capsys, value):
    _set(ready["config"] / "settings.json", disableAllHooks=value)
    out = _of_the_account(ready, capsys)
    assert _lines(out, "hooks") == [CARRIED] and _lines(out, "reach")[0].startswith("✅")


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
@pytest.mark.parametrize("where", ["vault", "repo"])
def test_a_folder_whose_settings_switch_them_off_is_named(ready, capsys, where, name):
    folder = ready["vault"] if where == "vault" else _repo(ready, "elm")
    path = _set(folder / ".claude" / name, disableAllHooks=True)
    said = f"⚠️ hooks: {path} switches every hook of Claude Code off in the sessions opened in {folder} (`disableAllHooks`), "
    out = _of_the_account(ready, capsys)
    assert _lines(out, "hooks") == [f"{said}{LOST}: set it to false", CARRIED]
    assert _lines(out, "reach")[0].startswith("✅"), "every other session has the filter"
    assert f"{said}so git-guard refuses nothing: set it to false" in _text(ready, capsys)[1].splitlines()


def test_the_nearer_file_decides(ready, capsys):
    """Claude Code takes the local file's word over the project's, and that over the account's own."""
    folder = _repo(ready, "elm")
    _set(folder / ".claude" / "settings.json", disableAllHooks=True)
    _set(folder / ".claude" / "settings.local.json", disableAllHooks=False)
    assert _lines(_of_the_account(ready, capsys), "hooks") == [CARRIED]


def test_a_repo_closed_to_the_account_is_named_to_the_person_alone(ready, capsys):
    """The account's page shows what doctor last said of it."""
    folder = _repo(ready, "secret-garden", closed=True)
    _set(folder / ".claude" / "settings.json", disableAllHooks=True)

    assert "secret-garden" in "\n".join(_lines(_text(ready, capsys)[1], "hooks"))
    code, out = _text(ready, capsys, "--scope", ACCOUNT)
    assert "secret-garden" not in "\n".join(_lines(out, "hooks") + _lines(out, "reach"))
    assert _lines(out, "hooks") == [CARRIED]


@pytest.mark.parametrize("name", ["managed-settings.json", "managed-settings.d/50-more.json"])
def test_the_files_of_whoever_manages_the_machine_count_first(ready, capsys, managed, name):
    path = _set(managed / name, disableAllHooks=True)
    _set(ready["config"] / "settings.json", disableAllHooks=False)
    assert _lines(_of_the_account(ready, capsys), "hooks") == [
        f"⚠️ hooks: {path} switches every hook of Claude Code off (`disableAllHooks`), {LOST}: set it to false"]


def test_hooks_kept_to_whoever_manages_the_machine_are_ours_switched_off(ready, capsys, managed):
    path = _set(managed / "managed-settings.json", allowManagedHooksOnly=True)
    assert _lines(_of_the_account(ready, capsys), "hooks") == [
        f"⚠️ hooks: {path} lets no hook run but those of whoever manages this machine (`allowManagedHooksOnly`), {LOST}: "
        "ask them to allow Erudition's"]
    path.unlink()
    _set(ready["config"] / "settings.json", allowManagedHooksOnly=True)
    assert _lines(_of_the_account(ready, capsys), "hooks") == [CARRIED], "it counts in their file alone"


@pytest.mark.parametrize("key", ["async", "asyncRewake"])
@pytest.mark.parametrize(("event", "hook"), [("PreToolUse", "git-guard"), ("PostToolUse", "thread-filter")])
def test_a_hook_in_the_background_is_named(ready, capsys, event, hook, key):
    path = ready["config"] / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    settings["hooks"][event][0]["hooks"][0][key] = True
    settings["hooks"][event][0]["hooks"].append({"type": "command", "command": "echo mine", "async": True})
    settings["hooks"]["SessionEnd"] = [{"hooks": [{"type": "command", "command": f"erudition hook session-end --scope {ACCOUNT}", "async": True}]}]
    path.write_text(json.dumps(settings), encoding="utf-8")
    out = _of_the_account(ready, capsys)
    assert _lines(out, "hooks") == [
        f"⚠️ hooks: {path} runs {hook} in the background (`{key}`), where a hook can't refuse, hide or add anything in time: take `{key}` out of it"]
    assert _lines(out, "reach")[0].startswith("⚠️" if hook == "thread-filter" else "✅")


def test_a_personal_guard_in_the_background_is_named(healthy, capsys):  # noqa: F811
    path = healthy["home"] / ".claude" / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    guard = next(g["hooks"][0] for g in settings["hooks"]["PreToolUse"] if g["matcher"] == "PowerShell")
    guard["async"] = True
    path.write_text(json.dumps(settings), encoding="utf-8")
    code, out = _doctor(healthy, capsys)
    assert code == 0 and f"⚠️ hooks: {path} runs git-guard in the background (`async`), " in out


NOT_READ = {
    "utf-16": lambda path, patched: path.write_text('{"note": "café"}\n', encoding="utf-16"),
    "a code page": lambda path, patched: path.write_text('{\n "note": "café"}\n', encoding="cp1252"),
    "held": lambda path, patched: _unread(patched, path, 10_000),
}
WHY = {"utf-16": "isn't UTF-8 text (line 1)", "a code page": "isn't UTF-8 text (line 2)"}


@pytest.mark.parametrize("why", NOT_READ)
@pytest.mark.parametrize("whose", ["personal", ACCOUNT])
@pytest.mark.parametrize("name", ["settings.json", "CLAUDE.md"])
def test_a_file_that_cant_be_read_is_said_in_a_sentence(ready, capsys, monkeypatch, whose, name, why):
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 0.05)
    path = (ready["home"] / ".claude" if whose == "personal" else ready["config"]) / name
    before = path.read_bytes()
    NOT_READ[why](path, monkeypatch)
    code, out = _text(ready, capsys, *([] if whose == "personal" else ["--scope", ACCOUNT]))
    said = f"can't read {path} (Permission denied)" if why == "held" else f"{path} {WHY[why]}"
    [line] = _lines(out, "settings" if name == "settings.json" else "CLAUDE.md")
    assert code == 1 and line.startswith(f"❌ {'settings' if name == 'settings.json' else 'CLAUDE.md'}: {said} → "), out
    assert "is missing" not in line and before


@pytest.mark.parametrize("why", NOT_READ)
@pytest.mark.parametrize("where", ["vault", "repo"])
def test_a_projects_settings_that_cant_be_read_are_said_in_a_sentence(ready, capsys, monkeypatch, where, why):
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 0.05)
    folder = ready["vault"] if where == "vault" else _repo(ready, "elm")
    path = _set(folder / ".claude" / "settings.json", model="opus")
    NOT_READ[why](path, monkeypatch)
    said = f"can't read {path} (Permission denied)" if why == "held" else f"{path} {WHY[why]}"
    for whose in ([], ["--scope", ACCOUNT]):
        out = _text(ready, capsys, *whose)[1]
        assert f"⚠️ hooks: {said}, so nobody can tell what it does to the hooks" in out.splitlines(), out
