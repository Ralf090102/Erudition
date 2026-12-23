"""Which files outside the vault a viewer may know of, and the folder the
page names one with (erudition/filesight.py, v21 ticket 04), on `page_world`:
acme may read the zone of `code/Shop-Site`, and not `code/Garden`."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, changes, filesight, roadmap
from erudition.access import AccountView
from erudition.sessions import Record

GONE = "home/.t3/worktrees/Shop-Site/menu-1f2e"
SHOP = ("code/Shop-Site", GONE, "elsewhere", "code/Garden")


@pytest.fixture
def world(tmp_path, monkeypatch) -> Path:
    page_world.build(tmp_path, monkeypatch)
    return tmp_path


@pytest.fixture
def acme(world) -> AccountView:
    lock = access.load_lock(world / "my-vault")
    assert isinstance(lock, access.AccessTable)
    return AccountView("acme", lock, world / "my-vault")


def sight(world: Path, view: AccountView | None, *folders: str, sources: changes.Sources | None = None) -> filesight.FileSight:
    """What `view` sees of the files of a session that was in `folders`."""
    cwds = [str(world / folder) for folder in folders]
    config_dir = world / "home" / (".claude-acme" if view else ".claude")
    return filesight.of(ui_world.config(), Record("s", cwd=cwds[0], cwds=cwds), view, config_dir, sources)


@pytest.mark.parametrize("path, may", [
    ("code/Shop-Site/specs/v2/plan.md", True), (f"{GONE}/README.md", True), ("home/.claude-acme/CLAUDE.md", True),
    ("code/Garden/plan.md", False), ("home/.claude/CLAUDE.md", False), ("home/.claude-acme-old/x.md", False),
    ("elsewhere/notes.md", False), ("home/notes.md", False), ("code/loose.md", False),
    ("home/.claude-acme/../.claude/x.md", False), ("code/Shop-Site/../Garden/x.md", False),
])
def test_an_account_may_know_of_a_file_by_where_it_lies(world, acme, path, may):
    """In its session's repo, its own config folder, or a repo of a zone it
    may read. That the session went to a folder gives no right to it."""
    assert sight(world, acme, *SHOP).may_see(str(world / path)) is may
    assert sight(world, None, *SHOP).may_see(str(world / path)) is True


def test_a_worktree_that_is_gone_is_open_to_a_session_of_its_repo_alone(world, acme):
    assert sight(world, acme, GONE).may_see(str(world / GONE / "a.md"))
    assert not sight(world, acme, "elsewhere", GONE).may_see(str(world / GONE / "a.md"))


@pytest.mark.parametrize("path, folder", [
    ("code/Shop-Site/specs/v2/plan.md", "specs/v2"),
    ("code/Shop-Site/README.md", "Shop-Site"),
    (f"{GONE}/specs/v2/plan.md", "specs/v2"),
    (f"{GONE}/README.md", "Shop-Site"),
    ("code/Garden/docs/beds.md", "docs"),
    ("code/Garden/beds.md", "Garden"),
    ("code/Shop-Site/specs/../docs/a.md", "docs"),
    ("code/Shop-Site/specs/v2/tickets/" + "m" * 23 + "/a.md", "specs/v2/tickets/" + "m" * 23),
    ("code/Shop-Site/specs/v2/tickets/" + "m" * 24 + "/a.md", "…/tickets/" + "m" * 24),
    ("home/.claude/CLAUDE.md", "~/.claude"),
    ("home/notes.md", "~"),
    ("home/.t3/worktrees/other/one/a.md", "~/.t3/worktrees/other/one"),
    ("home/.t3/worktrees/another-repo/one-long-name/a.md", "…/another-repo/one-long-name"),
    ("home/" + "long" * 11 + "/a.md", "~/" + "long" * 11),
])
def test_a_files_folder_is_the_one_below_its_repo_or_from_home(world, path, folder):
    """At most 40 characters are said whole."""
    assert sight(world, None, "code/Shop-Site", GONE).folder(str(world / path)) == folder


@pytest.mark.parametrize("path, folder", [
    ("/a.md", "/"), ("/tmp/a.md", "/tmp"), (r"C:\Users\me\a.md", "C:/Users/me"),
    (r"D:\work\one-long-folder\another-long-folder\specs\a.md", "…/another-long-folder/specs"),
    ("/elsewhere/cut \ud83d/a.md", "/elsewhere/cut \ud83d"),
])
def test_a_folder_in_no_repo_is_said_whole(world, path, folder):
    assert sight(world, None, "code/Shop-Site").folder(path) == folder


def test_whether_a_repo_may_be_read_is_judged_once_for_all_its_files(world, acme, monkeypatch):
    judged: list[str] = []
    real = roadmap._may_read
    monkeypatch.setattr(roadmap, "_may_read", lambda repo, *more: (judged.append(repo.name), real(repo, *more))[1])
    seen = sight(world, acme, "elsewhere")
    assert all(seen.may_see(str(world / f"code/Shop-Site/{name}")) for name in ("a.md", "specs/a.md", "specs/v2/b.md"))
    assert judged == ["Shop-Site"]
    ungranted = replace(acme.table, accounts={**acme.table.accounts, "acme": replace(acme.table.accounts["acme"], grants=())})
    assert not sight(world, replace(acme, table=ungranted), "elsewhere").may_see(str(world / "code/Shop-Site/a.md"))


@pytest.mark.parametrize("broken", ["the manifest", "the note"])
def test_what_cant_be_read_opens_no_file(world, acme, broken):
    vault = world / "my-vault"
    if broken == "the manifest":
        (vault / "System/machines.toml").write_text("not toml [", encoding="utf-8")
    else:
        (vault / "01-Projects/Bakery/Bakery.md").unlink()
    seen = sight(world, acme, GONE)
    assert not seen.may_see(str(world / GONE / "a.md")) and not seen.may_see(str(world / "code/Garden/a.md"))
    assert seen.may_see(str(world / "home/.claude-acme/CLAUDE.md"))
    assert sight(world, None, GONE).folder(str(world / "home/notes.md")) == "~"


REWRITE = '[url "https://github.com/me/"]\n\tinsteadOf = https://github.com/acme/\n'


def set_origin(world: Path) -> None:
    page_world.git(world / "code/Shop-Site", "remote", "set-url", "origin", "https://github.com/me/shop.git")


def set_the_persons(world: Path) -> None:
    ui_world.write(world, "home/.gitconfig", REWRITE)


def give_the_worktree_to_another_repo(world: Path) -> None:
    page_world.git(world / "code/Shop-Site", "worktree", "remove", str(world / "trees/one"))
    page_world.git(world / "code/Garden", "worktree", "add", "-q", "--detach", str(world / "trees/one"))


def forget_the_project(world: Path) -> None:
    (world / "my-vault/01-Projects/Bakery/Bakery.md").unlink()


@pytest.mark.parametrize("change, session, path", [
    (set_origin, "elsewhere", "code/Shop-Site/a.md"),
    (set_the_persons, "elsewhere", "code/Shop-Site/a.md"),
    (give_the_worktree_to_another_repo, "elsewhere", "trees/one/a.md"),
    (give_the_worktree_to_another_repo, "trees/one", "trees/one/a.md"),
    (forget_the_project, GONE, f"{GONE}/a.md"),
])
def test_a_document_is_old_once_a_file_it_tells_of_may_no_longer_be_seen(world, acme, change, session, path):
    """All the answer depends on is named on its `Sources`: the next look
    finds the change, and without one nothing is built again."""
    for repo in ("Garden", "Shop-Site"):
        page_world.git(world / "code" / repo, "commit", "-q", "--allow-empty", "-m", "start")
    page_world.git(world / "code/Shop-Site", "worktree", "add", "-q", "--detach", str(world / "trees/one"))
    documents = changes.Documents(world / "my-vault")

    def told() -> list[bool]:
        def build(sources: changes.Sources) -> dict:
            seen = sight(world, replace(acme, scan=sources.scan), session, sources=sources)
            return {"told": [seen.may_see(str(world / name)) for name in (path, "code/Garden/a.md")]}

        return documents.ask("acme", "one", acme.table, build, documents.look()).content["told"]

    assert told() == told() == [True, False] and documents.built == 1
    page_world.git(world / "code/Shop-Site", "tag", "v1")
    assert told() == [True, False] and documents.built == 1
    change(world)
    assert told() == [False, False] and documents.built == 2
