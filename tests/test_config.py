"""Unit tests for erudition/config.py — resolution order, not the server itself."""

import os
import re
import sys

import pytest

from erudition.config import EruditionConfigError, configured_vault_path, load_config

_ENV_VARS = (
    "ERUDITION_VAULT_PATH",
    "ERUDITION_CONFIG",
    "ERUDITION_AUTO_COMMIT",
    "ERUDITION_MEMORY_FOLDER",
    "ERUDITION_LOCAL_MEMORY_DIR",
    "ERUDITION_SESSION_START_NOTE",
    "ERUDITION_HOST",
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
    # Redirect the home folder so a real user-level config file
    # (~/.config/erudition/erudition.toml, written by `erudition bootstrap`)
    # can never leak into a test.
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))


def test_raises_clear_error_with_no_vault_path_configured():
    with pytest.raises(EruditionConfigError, match="No vault path configured"):
        load_config()


def test_raises_for_a_vault_path_that_does_not_exist(tmp_path, monkeypatch):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path / "does-not-exist"))
    with pytest.raises(EruditionConfigError, match="does not exist"):
        load_config()


@pytest.mark.parametrize("value", ["5", "true", '["vault"]', "2026-12-24"])
def test_raises_for_a_vault_path_that_is_no_text(tmp_path, value):
    (tmp_path / "home/.config/erudition").mkdir(parents=True)
    (tmp_path / "home/.config/erudition/erudition.toml").write_text(f"vault_path = {value}\n", encoding="utf-8")
    for read in (load_config, configured_vault_path):
        with pytest.raises(EruditionConfigError, match="vault_path must be a path in quotes"):
            read()


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="mode 000 closes a folder only for a non-root POSIX user")
def test_raises_for_a_vault_under_a_closed_folder(tmp_path, monkeypatch):
    """Python 3.11 to 3.13 raise PermissionError when asked whether it is a folder."""
    (tmp_path / "closed/vault").mkdir(parents=True)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path / "closed/vault"))
    (tmp_path / "closed").chmod(0)
    try:
        for read in (load_config, configured_vault_path):
            with pytest.raises(EruditionConfigError, match="does not exist or is not a directory"):
                read()
    finally:
        (tmp_path / "closed").chmod(0o755)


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


def _write_user_config(tmp_path, body: str):
    user_config = tmp_path / "home" / ".config" / "erudition" / "erudition.toml"
    user_config.parent.mkdir(parents=True)
    user_config.write_text(body, encoding="utf-8")
    return user_config


def test_resolves_vault_path_from_user_level_config_file(tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    _write_user_config(tmp_path, f'vault_path = "{vault.as_posix()}"\n')

    assert load_config().vault_path == vault.resolve()


def test_cwd_config_file_wins_over_user_level_config_file(tmp_path):
    cwd_vault = tmp_path / "from-cwd"
    user_vault = tmp_path / "from-user"
    cwd_vault.mkdir()
    user_vault.mkdir()
    (tmp_path / "erudition.toml").write_text(
        f'vault_path = "{cwd_vault.as_posix()}"\n', encoding="utf-8"
    )
    _write_user_config(tmp_path, f'vault_path = "{user_vault.as_posix()}"\n')

    assert load_config().vault_path == cwd_vault.resolve()


def test_project_dir_wins_over_config_files(tmp_path, monkeypatch):
    project = tmp_path / "project"
    file_vault = tmp_path / "from-file"
    project.mkdir()
    file_vault.mkdir()
    config_file = tmp_path / "explicit.toml"
    config_file.write_text(f'vault_path = "{file_vault.as_posix()}"\n', encoding="utf-8")
    monkeypatch.setenv("ERUDITION_CONFIG", str(config_file))

    assert load_config(project_dir=project).vault_path == project.resolve()


def test_env_var_wins_over_project_dir(tmp_path, monkeypatch):
    env_vault = tmp_path / "from-env"
    project = tmp_path / "project"
    env_vault.mkdir()
    project.mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(env_vault))

    assert load_config(project_dir=project).vault_path == env_vault.resolve()


def test_no_vault_error_points_at_bootstrap():
    with pytest.raises(EruditionConfigError, match="erudition bootstrap"):
        load_config()


def test_explicit_config_file_wins_over_cwd_config_file(tmp_path, monkeypatch):
    explicit_vault = tmp_path / "from-explicit"
    cwd_vault = tmp_path / "from-cwd"
    explicit_vault.mkdir()
    cwd_vault.mkdir()
    explicit = tmp_path / "explicit.toml"
    explicit.write_text(f'vault_path = "{explicit_vault.as_posix()}"\n', encoding="utf-8")
    (tmp_path / "erudition.toml").write_text(
        f'vault_path = "{cwd_vault.as_posix()}"\n', encoding="utf-8"
    )
    monkeypatch.setenv("ERUDITION_CONFIG", str(explicit))

    assert load_config().vault_path == explicit_vault.resolve()


def test_manifest_path_defaults_to_system_machines_toml(tmp_path, monkeypatch):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path))
    assert load_config().manifest_path == "System/machines.toml"


def test_manifest_path_from_config_file(tmp_path):
    _write_user_config(
        tmp_path, f'vault_path = "{tmp_path.as_posix()}"\nmanifest_path = "machines.toml"\n'
    )
    assert load_config().manifest_path == "machines.toml"


def _config_file(tmp_path, monkeypatch, where: str, data: bytes):
    path = {"user": tmp_path / "home/.config/erudition/erudition.toml", "working folder": tmp_path / "erudition.toml",
            "ERUDITION_CONFIG": tmp_path / "elsewhere.toml"}[where]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if where == "ERUDITION_CONFIG":
        monkeypatch.setenv("ERUDITION_CONFIG", str(path))
    return path


WHERE = pytest.mark.parametrize("where", ["user", "working folder", "ERUDITION_CONFIG"])


@WHERE
def test_a_config_file_with_a_byte_order_mark_is_read_as_without(tmp_path, monkeypatch, where):
    vault = tmp_path / "vault"
    vault.mkdir()
    _config_file(tmp_path, monkeypatch, where, f'\ufeffvault_path = "{vault.as_posix()}"\r\nauto_commit = true\r\n'.encode())
    config = load_config()
    assert (config.vault_path, config.auto_commit) == (vault.resolve(), True)


@WHERE
@pytest.mark.parametrize(("data", "said"), [
    (b'auto_commit = true\nvault_path = "x\n', r"^Can't read {path}: .*\(at line 2, column \d+\)$"),
    ("auto_commit = true\n# für\n".encode("cp1252"), r"^{path} isn't UTF-8 text \(line 2\)\. Save it as UTF-8\.$"),
    ('vault_path = "x"\n'.encode("utf-16"), r"^{path} isn't UTF-8 text \(line 1\)\. Save it as UTF-8\.$"),
], ids=["no TOML", "a code page", "utf-16"])
def test_a_config_file_that_isnt_valid_is_named_with_its_line(tmp_path, monkeypatch, where, data, said):
    path = _config_file(tmp_path, monkeypatch, where, data)
    with pytest.raises(EruditionConfigError, match=said.replace("{path}", re.escape(str(path)))):
        load_config()
