"""Which project a past session worked on, and which of its paths are that
project's repo's (erudition/sessionrepo.py), on `page_world`: Bakery's repo is
`code/Shop-Site`, the home folder `home`."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, sessionrepo
from erudition.access import AccountView


@pytest.fixture
def world(tmp_path, monkeypatch):
    page_world.build(tmp_path, monkeypatch)
    return tmp_path


def git(folder: Path, *args: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=folder, check=True, capture_output=True)


def of(folder: Path, view: AccountView | None = None) -> tuple[str, str] | None:
    found = sessionrepo.of(ui_world.config(), str(folder), view)
    return (Path(found.note.rel).stem, found.repo) if found else None


def test_a_folder_that_is_there_is_judged_by_the_repo_it_is_in(world):
    assert of(world / "code/Shop-Site") == ("Bakery", "Shop-Site")
    (world / "home/notes/Shop-Site").mkdir(parents=True)
    assert of(world / "home/notes/Shop-Site") is None


@pytest.mark.parametrize("folder, project", [
    ("home/.t3/worktrees/Shop-Site/menu-1f2e", ("Bakery", "Shop-Site")),
    ("home/.t3/worktrees/Shop-Site/menu-1f2e/specs", ("Bakery", "Shop-Site")),
    ("home/.t3/worktrees/Garden/menu", None),
    ("home/Shop-Site-old", None),
    ("elsewhere/Shop-Site/menu", None),
])
def test_a_folder_that_is_gone_is_judged_by_the_repos_name_in_its_path(world, folder, project):
    assert of(world / folder) == project


def test_an_account_gets_only_a_project_it_may_read(world):
    vault = world / "my-vault"
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    acme, gone = AccountView("acme", lock, vault), world / "home/.t3/worktrees/Garden-Site/x"
    garden = vault / "01-Projects/Garden/Garden.md"
    garden.write_text(garden.read_text(encoding="utf-8").replace("status:", "repo: Garden-Site\nstatus:"), encoding="utf-8")
    assert of(gone) == ("Garden", "Garden-Site")
    assert of(gone, acme) is None


def paths(world: Path, folders: list[str], *asked: str) -> list[str | None]:
    roots = sessionrepo.roots(ui_world.config(), "Shop-Site", [str(world / folder) for folder in folders])
    return [sessionrepo.repo_path(str(world / path), roots) for path in asked]


def test_a_repo_path_is_the_same_from_every_checkout(world):
    git(world / "code/Shop-Site", "init", "-q", "-b", "main")
    git(world / "code/Shop-Site", "commit", "-q", "--allow-empty", "-m", "start")
    git(world / "code/Shop-Site", "worktree", "add", "-q", str(world / "home/live"), "-b", "live")
    (world / "home/live/specs").mkdir()
    gone = "home/.t3/worktrees/Shop-Site/gone-1f2e"
    assert paths(world, ["home/live/specs", f"{gone}/specs", gone], "code/Shop-Site/specs/board.md", "home/live/specs/board.md",
                 f"{gone}/specs/board.md") == ["specs/board.md"] * 3


def test_a_folder_the_shell_only_passed_through_is_no_root(world):
    (world / "code/Other").mkdir()
    folders = ["code/Shop-Site", "code/Other", "home", "code", ""]
    assert paths(world, folders, "code/Shop-Site/README.md", "code/Other/README.md", "home/README.md", "README.md") == [
        "README.md", None, None, None]


def test_a_worktree_inside_the_repo_is_a_checkout_of_its_own(world):
    inside = "code/Shop-Site/.claude/worktrees/menu"
    assert paths(world, [inside], f"{inside}/specs/board.md", "code/Shop-Site/specs/board.md") == ["specs/board.md"] * 2


def test_a_path_that_leaves_its_root_or_names_it_is_none(world):
    assert paths(world, [], "code/Shop-Site/../Other/README.md", "code/Shop-Site") == [None, None]
