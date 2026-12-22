"""JSON nested deeper than Python reads, in every file a hook or bootstrap
loads: the file counts as unreadable and nothing crashes."""

from __future__ import annotations

import json

import pytest

import page_world
from erudition import access, bootstrap, hook_start, hooks, syncing
from erudition.manifest import BootstrapSpec, Manifest

DEEP = {f"{depth} levels": '{"a": ' * depth + "1" + "}" * depth for depth in (3_000, 200_000)}


@pytest.fixture(params=list(DEEP))
def deep(request):
    return DEEP[request.param]


def test_settings_nested_too_deep_are_a_reported_problem(tmp_path, deep):
    path = tmp_path / "settings.json"
    path.write_text(deep, encoding="utf-8")
    with pytest.raises(bootstrap.SettingsError, match="settings.json"):
        bootstrap.current_settings(path)


def test_a_settings_fragment_nested_too_deep_is_a_reported_problem(tmp_path, deep):
    (tmp_path / "fragment.json").write_text(deep, encoding="utf-8")
    with pytest.raises(bootstrap.SettingsError, match="fragment.json"):
        bootstrap.filled_fragment(tmp_path, tmp_path, "fragment.json", {})
    manifest = Manifest(bootstrap=BootstrapSpec(settings_fragment="fragment.json"))
    assert bootstrap.fragment_keys(tmp_path, manifest) == set()


def test_a_sync_result_nested_too_deep_is_none(tmp_path, deep):
    path = syncing._result_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(deep, encoding="utf-8")
    assert syncing.last(tmp_path) is None


def test_hook_input_nested_too_deep_is_none(capsys, monkeypatch, tmp_path, deep):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path))
    assert hooks.run_hook_cli(["hook", "session-end"], deep) == 0
    assert json.loads(capsys.readouterr().out) == {}


def test_an_accounts_settings_nested_too_deep_cost_no_session_start(tmp_path, monkeypatch, deep):
    vault = page_world.build(tmp_path, monkeypatch)
    folder = tmp_path / "home/.claude-acme"
    (folder / "settings.json").write_text(deep, encoding="utf-8")
    table = access.load_lock(vault)
    assert hook_start._hooks_out_of_date(access.AccountView("acme", table, vault)) in (True, False)
