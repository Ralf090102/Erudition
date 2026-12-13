"""Unit tests for erudition/config.py — resolution order, not the server itself."""

import pytest

from erudition.config import EruditionConfigError, load_config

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


_DIRS = ("vault", "from-env", "from-file", "from-cwd", "from-user", "from-explicit", "project")
_USER = "home/.config/erudition/erudition.toml"
_V = 'vault_path = "{t}/vault"\n'


@pytest.mark.parametrize(
    "env, match",
    [
        ({}, "No vault path configured"),
        ({}, "erudition bootstrap"),
        ({"ERUDITION_VAULT_PATH": "{t}/does-not-exist"}, "does not exist"),
        ({"ERUDITION_CONFIG": "{t}/nope.toml"}, "missing file"),
    ],
)
def test_load_config_raises(tmp_path, monkeypatch, env, match):
    for name, value in env.items():
        monkeypatch.setenv(name, value.format(t=tmp_path))
    with pytest.raises(EruditionConfigError, match=match):
        load_config()


@pytest.mark.parametrize(
    "env, files, project, attr, expected",
    [
        ({"ERUDITION_VAULT_PATH": "{t}/vault"}, {}, None, "vault_path", "vault"),
        ({"ERUDITION_CONFIG": "{t}/erudition.toml"}, {"erudition.toml": _V}, None, "vault_path", "vault"),
        ({"ERUDITION_CONFIG": "{t}/erudition.toml", "ERUDITION_VAULT_PATH": "{t}/from-env"},
         {"erudition.toml": 'vault_path = "{t}/from-file"\n'}, None, "vault_path", "from-env"),
        ({"ERUDITION_VAULT_PATH": "{t}/vault"}, {}, None, "auto_commit", False),
        ({"ERUDITION_CONFIG": "{t}/erudition.toml"}, {"erudition.toml": _V + "auto_commit = true\n"}, None,
         "auto_commit", True),
        ({"ERUDITION_CONFIG": "{t}/erudition.toml", "ERUDITION_AUTO_COMMIT": "false"},
         {"erudition.toml": _V + "auto_commit = true\n"}, None, "auto_commit", False),
        ({"ERUDITION_VAULT_PATH": "{t}/vault"}, {}, None, "memory_folder", "Memory"),
        ({"ERUDITION_VAULT_PATH": "{t}/vault", "ERUDITION_MEMORY_FOLDER": "Brain"}, {}, None, "memory_folder", "Brain"),
        ({"ERUDITION_VAULT_PATH": "{t}/vault"}, {}, None, "local_memory_dir", None),
        ({"ERUDITION_VAULT_PATH": "{t}/vault", "ERUDITION_LOCAL_MEMORY_DIR": "{t}/local-mem"}, {}, None,
         "local_memory_dir", "local-mem"),
        ({"ERUDITION_CONFIG": "{t}/erudition.toml"},
         {"erudition.toml": _V + '\n[taxonomy.decision]\ndescription = "A one-off architectural decision."\n'},
         None, "taxonomy", {"decision": "A one-off architectural decision."}),
        ({}, {_USER: _V}, None, "vault_path", "vault"),
        ({}, {"erudition.toml": 'vault_path = "{t}/from-cwd"\n', _USER: 'vault_path = "{t}/from-user"\n'}, None,
         "vault_path", "from-cwd"),
        ({"ERUDITION_CONFIG": "{t}/explicit.toml"}, {"explicit.toml": 'vault_path = "{t}/from-file"\n'}, "project",
         "vault_path", "project"),
        ({"ERUDITION_VAULT_PATH": "{t}/from-env"}, {}, "project", "vault_path", "from-env"),
        ({"ERUDITION_CONFIG": "{t}/explicit.toml"},
         {"explicit.toml": 'vault_path = "{t}/from-explicit"\n', "erudition.toml": 'vault_path = "{t}/from-cwd"\n'},
         None, "vault_path", "from-explicit"),
        ({"ERUDITION_VAULT_PATH": "{t}"}, {}, None, "manifest_path", "System/machines.toml"),
        ({}, {_USER: 'vault_path = "{t}"\nmanifest_path = "machines.toml"\n'}, None, "manifest_path",
         "machines.toml"),
    ],
)
def test_load_config_resolves(tmp_path, monkeypatch, env, files, project, attr, expected):
    """Env var > project_dir > ERUDITION_CONFIG > cwd erudition.toml > user-level file > default."""
    for name in _DIRS:
        (tmp_path / name).mkdir()
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text.format(t=tmp_path.as_posix()), encoding="utf-8")
    for name, value in env.items():
        monkeypatch.setenv(name, value.format(t=tmp_path))
    value = getattr(load_config(project_dir=project and tmp_path / project), attr)
    if attr == "taxonomy":
        value = {name: memory_type.description for name, memory_type in value.items()}
    elif attr in ("vault_path", "local_memory_dir") and expected is not None:
        expected = (tmp_path / expected).resolve()
    assert value == expected
