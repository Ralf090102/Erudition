"""The test environment keeps git's background maintenance off (v7 ticket 03):
a detached `git maintenance` writing into `.git/objects` races the removal of
a throwaway repo."""

from __future__ import annotations

import os
import subprocess

from conftest import with_git_background_off


def _git(repo, *args, env=None):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True, env=env
    ).stdout.strip()


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def test_a_subprocess_git_reads_background_maintenance_off(tmp_path):
    repo = _repo(tmp_path)
    assert _git(repo, "config", "--get", "maintenance.auto") == "false"
    assert _git(repo, "config", "--get", "gc.auto") == "0"


def test_an_existing_git_config_count_is_appended_to(tmp_path):
    repo = _repo(tmp_path)
    env = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "user.name",
        "GIT_CONFIG_VALUE_0": "Someone",
    }
    merged = {**os.environ, **with_git_background_off(env)}
    assert merged["GIT_CONFIG_COUNT"] == "3"
    assert _git(repo, "config", "--get", "user.name", env=merged) == "Someone"
    assert _git(repo, "config", "--get", "gc.auto", env=merged) == "0"
    assert _git(repo, "config", "--get", "maintenance.auto", env=merged) == "false"
