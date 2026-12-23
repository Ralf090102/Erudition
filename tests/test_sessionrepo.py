"""Which project a past session worked on, and which of its paths are that
project's repo's (erudition/sessionrepo.py), on `page_world`: Bakery's repo is
`code/Shop-Site`, the home folder `home`."""

from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, sessionrepo, vaultscan
from erudition.access import AccountView
from erudition.manifest import DEFAULT_MANIFEST_PATH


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


def test_many_sessions_are_placed_as_one_is(world):
    """`Projects` goes by notes that were read before, `of` and `roots` read
    them now: the same for every folder and both accounts."""
    vault = world / "my-vault"
    garden, settings = vault / "01-Projects/Garden/Garden.md", vault / DEFAULT_MANIFEST_PATH
    garden.write_text(garden.read_text(encoding="utf-8").replace("status:", "repo: git@example.com:me/Garden-Site.git\nstatus:"), encoding="utf-8")
    settings.write_text(settings.read_text(encoding="utf-8") + '\n[automation.projects]\nTools = "Bakery"\nOdd = "Nobody"\n', encoding="utf-8")
    git(world / "code/Shop-Site", "init", "-q", "-b", "main")
    git(world / "code/Shop-Site", "commit", "-q", "--allow-empty", "-m", "start")
    git(world / "code/Shop-Site", "worktree", "add", "-q", str(world / "home/live"), "-b", "live")
    git(world / "code/Shop-Site", "worktree", "add", "-q", str(world / "code/Beside"), "-b", "beside")
    for folder in ("code/Tools", "code/Odd", "code/Garden-Site/deep", "home/Shop-Site"):
        (world / folder).mkdir(parents=True)
    folders = [str(world / folder) for folder in (
        "code/Shop-Site", "code/shop-site", "code/Shop-Site/specs", "code/Tools", "code/Odd", "code/Garden-Site/deep", "code/Beside", "code",
        "code/Gone", "home/live", "home/Shop-Site", "home/.t3/worktrees/Shop-Site/x", "home/.t3/worktrees/Garden-Site/x",
        "home/.t3/worktrees/Beside/x", "home/old/Tools/x", "home/a/Odd/Shop-Site", "home/../code/Shop-Site", "home", "my-vault",
        "my-vault/01-Projects/Bakery", "elsewhere")] + ["", "Shop-Site"]
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    names = set()
    for view in (None, AccountView("acme", lock, vault)):
        scan = vaultscan.Kept(vault).scan()
        projects = sessionrepo.Projects.in_scan(scan, view and dataclasses.replace(view, scan=scan))
        for folder in folders:
            one = sessionrepo.of(ui_world.config(), folder, view)
            assert projects.of(folder, lambda name, see: see()) == (one and (one.repo, one.note.rel)), (folder, view and view.account)
            names.add(one and one.repo)
        for repo in ("Shop-Site", "Tools"):
            assert projects.roots(repo, folders, lambda name, see: see()) == sessionrepo.roots(ui_world.config(), repo, folders)
    assert names >= {None, "Shop-Site", "Tools", "Garden-Site", "Beside"}
