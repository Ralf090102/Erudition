"""Unit tests for erudition/config.py — resolution order, not the server itself."""

import pytest

from erudition.config import EruditionConfigError, load_config

_ENV_VARS = (
    "ERUDITION_VAULT_PATH",
    "ERUDITION_CONFIG",
    "ERUDITION_AUTO_COMMIT",
    "ERUDITION_MEMORY_FOLDER",
    "ERUDITION_LOCAL_MEMORY_DIR",
)


@pytest.fixture(autouse=True)
def _clean_env_and_cwd(tmp_path, monkeypatch):
    """Every test in this file starts from a blank slate: no Erudition env
    vars, and cwd is an empty temp dir so `Path.cwd() / "erudition.toml"`
    can't accidentally pick up a real erudition.toml a developer happens to
    have sitting in the repo root.
    """
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


def test_raises_clear_error_with_no_vault_path_configured():
    with pytest.raises(EruditionConfigError, match="No vault path configured"):
        load_config()


def test_raises_for_a_vault_path_that_does_not_exist(tmp_path, monkeypatch):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path / "does-not-exist"))
    with pytest.raises(EruditionConfigError, match="does not exist"):
        load_config()


def test_resolves_vault_path_from_env_var(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    config = load_config()
    assert config.vault_path == vault.resolve()


def test_resolves_vault_path_from_config_file(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    config_file = tmp_path / "erudition.toml"
    config_file.write_text(f'vault_path = "{vault.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("ERUDITION_CONFIG", str(config_file))

    config = load_config()
    assert config.vault_path == vault.resolve()


def test_env_var_wins_over_config_file_for_vault_path(tmp_path, monkeypatch):
    env_vault = tmp_path / "from-env"
    file_vault = tmp_path / "from-file"
    env_vault.mkdir()
    file_vault.mkdir()

    config_file = tmp_path / "erudition.toml"
    config_file.write_text(f'vault_path = "{file_vault.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("ERUDITION_CONFIG", str(config_file))
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(env_vault))

    config = load_config()
    assert config.vault_path == env_vault.resolve()


def test_erudition_config_pointing_at_a_missing_file_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("ERUDITION_CONFIG", str(tmp_path / "nope.toml"))
    with pytest.raises(EruditionConfigError, match="missing file"):
        load_config()


def test_auto_commit_defaults_to_false(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    assert load_config().auto_commit is False


def test_auto_commit_from_config_file(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    config_file = tmp_path / "erudition.toml"
    config_file.write_text(
        f'vault_path = "{vault.as_posix()}"\nauto_commit = true\n', encoding="utf-8"
    )
    monkeypatch.setenv("ERUDITION_CONFIG", str(config_file))
    assert load_config().auto_commit is True


def test_auto_commit_env_var_overrides_config_file(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    config_file = tmp_path / "erudition.toml"
    config_file.write_text(
        f'vault_path = "{vault.as_posix()}"\nauto_commit = true\n', encoding="utf-8"
    )
    monkeypatch.setenv("ERUDITION_CONFIG", str(config_file))
    monkeypatch.setenv("ERUDITION_AUTO_COMMIT", "false")
    assert load_config().auto_commit is False


def test_memory_folder_defaults_to_memory(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    assert load_config().memory_folder == "Memory"


def test_memory_folder_override_via_env(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    monkeypatch.setenv("ERUDITION_MEMORY_FOLDER", "Brain")
    assert load_config().memory_folder == "Brain"


def test_local_memory_dir_defaults_to_none(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    assert load_config().local_memory_dir is None


def test_local_memory_dir_resolved_from_env(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    local_mem = tmp_path / "local-mem"
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    monkeypatch.setenv("ERUDITION_LOCAL_MEMORY_DIR", str(local_mem))
    assert load_config().local_memory_dir == local_mem.resolve()


def test_taxonomy_loaded_from_config_file(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    config_file = tmp_path / "erudition.toml"
    config_file.write_text(
        f'vault_path = "{vault.as_posix()}"\n\n'
        '[taxonomy.decision]\n'
        'description = "A one-off architectural decision."\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("ERUDITION_CONFIG", str(config_file))

    config = load_config()
    assert set(config.taxonomy) == {"decision"}
    assert config.taxonomy["decision"].description == "A one-off architectural decision."
