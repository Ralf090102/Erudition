"""Which files outside the vault a viewer may know of, and the folder the
page names one with (erudition/filesight.py, v21 ticket 04), on `page_world`:
acme may read the zone of `code/Shop-Site`, and not `code/Garden`."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, changes, filesight, roadmap, sessions, threadpage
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


def add_the_worktree(world: Path, path: str) -> None:
    """A linked worktree of the shop's repo."""
    page_world.git(world / "code/Shop-Site", "commit", "-q", "--allow-empty", "-m", "start")
    page_world.git(world / "code/Shop-Site", "worktree", "add", "-q", "--detach", str(world / path))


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
    add_the_worktree(world, GONE)
    (world / path).parent.mkdir(parents=True, exist_ok=True)
    assert sight(world, acme, *SHOP).may_see(str(world / path)) is may
    assert sight(world, None, *SHOP).may_see(str(world / path)) is True


@pytest.mark.parametrize("path, may", [
    ("code/Shop-Site/to-specs/v2/plan.md", True), ("code/Shop-Site/to-config/CLAUDE.md", True), ("home/.claude-acme/to-shop/a.md", True),
    ("code/Shop-Site/to-garden/a.md", False), ("code/Shop-Site/to-garden/not/there/a.md", False), ("code/Shop-Site/TO-GARDEN/a.md", False),
    ("code/Shop-Site/to-home/notes.md", False), ("code/Shop-Site/to-home/.claude/CLAUDE.md", False),
    ("code/Shop-Site/to-elsewhere/a.md", False), ("home/.claude-acme/to-personal/CLAUDE.md", False),
    ("code/Garden/to-shop/a.md", False), ("code/Bridge/a.md", False), ("elsewhere/to-shop/a.md", False),
    ("code/Shop-Site/to-specs/../a.md", False),
])
def test_an_account_may_know_of_a_file_only_where_its_links_lead_too(world, acme, path, may):
    """As its path is written and as the links on it lead, both have to pass.
    Behind a link, `..` leads elsewhere than it says, so it never does. On a disk that tells letter case apart, a name in the wrong one is no
    link, and no folder either."""
    shop, home = world / "code/Shop-Site", world / "home"
    for link, target in {
        shop / "to-specs": shop / "specs", shop / "to-config": home / ".claude-acme", home / ".claude-acme/to-shop": shop,
        shop / "to-garden": world / "code/Garden", shop / "to-home": home, shop / "to-elsewhere": world / "elsewhere",
        home / ".claude-acme/to-personal": home / ".claude", world / "code/Garden/to-shop": shop,
        world / "code/Bridge": world / "code/Garden", world / "elsewhere/to-shop": shop,
    }.items():
        target.mkdir(parents=True, exist_ok=True)
        ui_world.link(link, target)
    (shop / "specs/v2").mkdir(parents=True, exist_ok=True)
    assert sight(world, acme, *SHOP).may_see(str(world / path)) is may
    assert sight(world, None, *SHOP).may_see(str(world / path)) is True


@pytest.mark.parametrize("path, may", [
    ("code/Garden/tree/a.md", False), ("code/Shop-Site/to-garden/tree/a.md", False), ("code/Shop-Site/to-garden/Beds/back/a.md", False),
    ("code/Garden/worktrees/shop/a.md", False), ("code/Shop-Site/to-garden/own.md", False),
    ("code/Shop-Site/round/a.md", True), (f"{GONE}/a.md", True),
])
def test_no_path_to_an_accounts_own_file_names_a_hidden_folder(world, acme, path, may):
    """Links in a repo it may not read lead back to its own, and a worktree of its own lies there."""
    code = world / "code"
    add_the_worktree(world, GONE)
    add_the_worktree(world, "code/Garden/worktrees/shop")
    (code / "Garden/Beds").mkdir()
    (code / "Shop-Site/a.md").write_text("x", encoding="utf-8")
    for link, target in {code / "Garden/tree": world / GONE, code / "Garden/Beds/back": code / "Shop-Site",
                         code / "Garden/own.md": code / "Shop-Site/a.md",
                         code / "Shop-Site/to-garden": code / "Garden", code / "Shop-Site/round": code / "Garden/Beds/back"}.items():
        ui_world.link(link, target)
    assert sight(world, acme, "code/Shop-Site").may_see(str(world / path)) is may
    assert sight(world, None, "code/Shop-Site").may_see(str(world / path)) is True


def test_an_account_that_runs_inside_a_hidden_repo_knows_its_own_files_there(world, acme):
    add_the_worktree(world, "code/Garden/worktrees/shop")
    seen = sight(world, acme, "code/Garden/worktrees/shop")
    assert seen.may_see(str(world / "code/Garden/worktrees/shop/a.md")) and not seen.may_see(str(world / "code/Garden/a.md"))


@pytest.mark.parametrize("path", ["code/Shop-Site/a.md", f"{GONE}/a.md"])
def test_a_repo_above_all_repos_hides_none_of_them(world, acme, path):
    """The person keeps the home folder, or the folder of all code, in git."""
    add_the_worktree(world, GONE)
    for folder in ("home", "code", "."):
        page_world.git(world / folder, "init", "-q")
    assert sight(world, acme, "elsewhere").may_see(str(world / path))


def test_a_file_that_is_a_link_is_judged_by_where_it_leads(world, acme):
    shop = world / "code/Shop-Site"
    for name, target in {"hidden.md": world / "code/Garden/plan.md", "Größe.md": world / "home/notes.md", "own.md": shop / "a.md"}.items():
        target.write_text("x", encoding="utf-8")
        ui_world.link(shop / name, target)
    seen = sight(world, acme, *SHOP)
    assert [name for name in ("hidden.md", "Größe.md", "Gro\u0308ße.md", "own.md", "a.md") if seen.may_see(str(shop / name))] == ["own.md", "a.md"]


def test_a_repo_is_the_accounts_also_where_its_folder_is_reached_by_a_link(world, acme):
    """The projects folder lies on another disk, and a link leads there."""
    (world / "code").rename(world / "disk")
    ui_world.link(world / "code", world / "disk")
    ui_world.link(world / "disk/Shop-Site/to-garden", world / "disk/Garden")
    for session in ("code/Shop-Site", "elsewhere"):
        seen = sight(world, acme, session)
        assert [name for name in ("Shop-Site/a.md", "Garden/a.md", "Shop-Site/to-garden/a.md") if seen.may_see(str(world / "code" / name))] == [
            "Shop-Site/a.md"]


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a folder that can't be listed")
def test_a_folder_that_cant_be_listed_opens_no_file(world, acme):
    """A file in it could be a link to anywhere."""
    folder = world / "code/Shop-Site/closed"
    folder.mkdir()
    assert sight(world, acme, *SHOP).may_see(str(folder / "a.md"))
    folder.chmod(0o300)
    try:
        assert not sight(world, acme, *SHOP).may_see(str(folder / "a.md"))
    finally:
        folder.chmod(0o700)


def test_a_file_of_a_folder_that_is_gone_is_told_to_no_account(world, acme):
    """A link may have led out of it, or been a folder on the way, and
    nothing on the disk says so any more. A file that is gone from a folder
    that is there was no way to another one."""
    shop, link = world / "code/Shop-Site", world / "code/Shop-Site/to-garden"
    ui_world.link(link, world / "code/Garden")
    assert not sight(world, acme, *SHOP).may_see(str(link / "beds.md"))
    unlink(link)
    for path in (link / "beds.md", shop / "never/there/a.md", world / GONE / "a.md"):
        assert not sight(world, acme, *SHOP).may_see(str(path)) and sight(world, None, *SHOP).may_see(str(path))
    assert sight(world, acme, *SHOP).may_see(str(shop / "never-there.md"))
    add_the_worktree(world, GONE)
    assert sight(world, acme, GONE).may_see(str(world / GONE / "a.md"))


ELSEWHERE = ["", "a.md", "code/a.md", "~/a.md", "//server/share/a.md", "\\\\server\\share\\a.md", "C:a.md", "\\Users\\a.md", "\\\\?\\C:\\a.md"]
ELSEWHERE += ["/Users/a.md", "/c/Users/a.md", "C:\\a.md:stream", "C:\\a .\\a.md"] if sys.platform == "win32" else ["C:\\Users\\a.md", "C:/Users/a.md"]
"""What this system can't take to the disk as it is. Without a drive, Windows
would take a path from the drive the server happens to run on."""


@pytest.mark.parametrize("path", ELSEWHERE)
def test_a_path_that_isnt_whole_here_is_told_to_no_account_and_never_followed(world, acme, monkeypatch, path):
    """In a folder of its own repo, so that a path taken from there would pass."""
    asked: list[str] = []
    seen = sight(world, acme, *SHOP)
    monkeypatch.chdir(world / "code/Shop-Site")
    monkeypatch.setattr(filesight, "followed", lambda one: (asked.append(one), one)[1])
    monkeypatch.setattr(sessions, "followed", lambda one: (asked.append(one), one)[1])
    assert not seen.may_see(path) and seen.real(path) is None and sight(world, None, *SHOP).may_see(path)
    assert threadpage.Shown(world / "my-vault", acme, seen).path(path) in (threadpage.HIDDEN_FILE, threadpage.HIDDEN_NOTE)
    assert not sessions.leads_to(path, path)
    assert path not in asked


@pytest.mark.parametrize("folder", ["//server/share/Shop-Site", "\\\\server\\share\\Shop-Site"])
def test_a_folder_on_another_machine_is_never_asked_for(world, acme, monkeypatch, folder):
    """A page that waits for that machine takes seconds to open."""
    asked: list[str] = []
    for module, name in ((os.path, "isdir"), (os, "stat"), (os, "lstat"), (os, "scandir")):
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda path, *rest, real=real, **more: (asked.append(str(path)), real(path, *rest, **more))[1])
    shop = str(world / "code/Shop-Site")
    for view in (acme, None):
        for cwds in ([folder], [folder, shop], [shop, folder]):
            seen = filesight.of(ui_world.config(), Record("s", cwd=cwds[0], cwds=cwds), view, world / "home/.claude-acme")
            assert seen.may_see(f"{folder}/a.md") is (view is None)
    assert [path for path in asked if "server" in path] == []
    assert sight(world, acme, *SHOP).may_see(f"{shop}/a.md")


def test_a_file_that_is_a_link_is_no_other_by_its_short_name(world, acme, monkeypatch):
    """Windows gives a long name a short one, `HIDDEN~1.MD`, that no list of
    the folder holds. Elsewhere there is none, so there the disk's answer is
    made up."""
    shop = world / "code/Shop-Site"
    for name, target in {"hidden-by-a-long-name.md": world / "code/Garden/plan.md", "own-by-a-long-name.md": shop / "a.md"}.items():
        target.write_text("x", encoding="utf-8")
        try:
            (shop / name).symlink_to(target)
        except OSError:
            pytest.skip("a link to a file needs a right on Windows: an administrator's, or developer mode")
    short = {name: short_name(shop / name) for name in ("hidden-by-a-long-name.md", "own-by-a-long-name.md")}
    if sys.platform != "win32":
        real, long = filesight.followed, {str(shop / one): str(shop / name) for name, one in short.items()}
        monkeypatch.setattr(filesight, "followed", lambda path: real(long.get(path, path)))
    seen = sight(world, acme, *SHOP)
    assert [seen.may_see(str(shop / one)) for one in short.values()] == [False, True]
    assert seen.may_see(str(shop / "draft~2.md"))


def short_name(path: Path) -> str:
    if sys.platform != "win32":
        return f"{path.name[:6].upper()}~1.MD"
    import ctypes

    found = ctypes.create_unicode_buffer(32_768)
    ctypes.windll.kernel32.GetShortPathNameW(str(path), found, len(found))
    if "~" not in Path(found.value).name:
        pytest.skip("this disk keeps no short names")
    return Path(found.value).name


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
    (world / "code/Shop-Site/specs/v2").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(roadmap, "_may_read", lambda repo, *more: (judged.append(repo.name), real(repo, *more))[1])
    seen = sight(world, acme, "elsewhere")
    assert all(seen.may_see(str(world / f"code/Shop-Site/{name}")) for name in ("a.md", "specs/a.md", "specs/v2/b.md"))
    assert judged == ["Shop-Site"]
    ungranted = replace(acme.table, accounts={**acme.table.accounts, "acme": replace(acme.table.accounts["acme"], grants=())})
    assert not sight(world, replace(acme, table=ungranted), "elsewhere").may_see(str(world / "code/Shop-Site/a.md"))


@pytest.mark.parametrize("broken, may", [("the manifest", False), ("the note", True)])
def test_what_cant_be_read_opens_no_file(world, acme, broken, may):
    """Without its project's note a repo is still one of a zone the account may read."""
    vault = world / "my-vault"
    if broken == "the manifest":
        (vault / "System/machines.toml").write_text("not toml [", encoding="utf-8")
    else:
        (vault / "01-Projects/Bakery/Bakery.md").unlink()
    seen = sight(world, acme, "code/Shop-Site")
    assert seen.may_see(str(world / "code/Shop-Site/a.md")) is may and not seen.may_see(str(world / "code/Garden/a.md"))
    assert seen.may_see(str(world / "home/.claude-acme/CLAUDE.md"))
    assert sight(world, None, GONE).folder(str(world / "home/notes.md")) == "~"


REWRITE = '[url "https://github.com/me/"]\n\tinsteadOf = https://github.com/acme/\n'


def set_origin(world: Path) -> None:
    page_world.git(world / "code/Shop-Site", "remote", "set-url", "origin", "https://github.com/me/shop.git")


def put_the_repos_git_elsewhere(world: Path) -> None:
    page_world.git(world / "code/Shop-Site", "init", "-q", f"--separate-git-dir={world / 'shop.git'}")


def set_the_persons(world: Path) -> None:
    ui_world.write(world, "home/.gitconfig", REWRITE)


def give_the_worktree_to_another_repo(world: Path) -> None:
    page_world.git(world / "code/Shop-Site", "worktree", "remove", str(world / "trees/one"))
    page_world.git(world / "code/Garden", "worktree", "add", "-q", "--detach", str(world / "trees/one"))


def unlink(link: Path) -> None:
    link.rmdir() if sys.platform == "win32" else link.unlink()


def lead_elsewhere(world: Path) -> None:
    unlink(world / "code/Shop-Site/to-specs")
    ui_world.link(world / "code/Shop-Site/to-specs", world / "code/Garden")


def put_a_link_for_a_folder(world: Path) -> None:
    (world / "code/Shop-Site/docs").rmdir()
    ui_world.link(world / "code/Shop-Site/docs", world / "code/Garden")


def put_a_link_for_a_file(world: Path) -> None:
    (world / "code/Shop-Site/README.md").unlink(missing_ok=True)
    ui_world.link(world / "code/Shop-Site/README.md", world / "code/Garden/README.md")


@pytest.mark.parametrize("change, session, path", [
    (lead_elsewhere, GONE, "code/Shop-Site/to-specs/a.md"),
    (put_a_link_for_a_folder, GONE, "code/Shop-Site/docs/a.md"),
    (put_a_link_for_a_file, GONE, "code/Shop-Site/README.md"),
    (set_origin, "elsewhere", "code/Shop-Site/a.md"),
    (set_the_persons, "elsewhere", "code/Shop-Site/a.md"),
    (give_the_worktree_to_another_repo, "elsewhere", "trees/one/a.md"),
    (give_the_worktree_to_another_repo, "trees/one", "trees/one/a.md"),
])
def test_a_document_is_old_once_a_file_it_tells_of_may_no_longer_be_seen(world, acme, change, session, path):
    finds_the_change(world, acme, change, session, path)


def test_an_origin_changed_in_a_repo_whose_git_lies_elsewhere_is_seen_too(world, acme):
    """Its `.git` is a file, as in a submodule."""
    put_the_repos_git_elsewhere(world)
    finds_the_change(world, acme, set_origin, "elsewhere", "code/Shop-Site/a.md")


def finds_the_change(world: Path, acme: AccountView, change: Callable[[Path], None], session: str, path: str) -> None:
    """All the answer depends on is named on its `Sources`: the next look
    finds the change, and without one nothing is built again."""
    for repo in ("Garden", "Shop-Site"):
        page_world.git(world / "code" / repo, "commit", "-q", "--allow-empty", "-m", "start")
    page_world.git(world / "code/Shop-Site", "worktree", "add", "-q", "--detach", str(world / "trees/one"))
    (world / "code/Shop-Site/docs").mkdir(exist_ok=True)
    ui_world.link(world / "code/Shop-Site/to-specs", world / "code/Shop-Site/specs")
    ui_world.let_the_clock_tick()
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


def test_a_folder_is_named_anew_once_the_project_that_knew_it_is_gone(world):
    ui_world.let_the_clock_tick()
    documents = changes.Documents(world / "my-vault")
    files = [str(world / GONE / "specs/a.md"), str(world / "home/notes.md")]

    def told() -> list[str]:
        def build(sources: changes.Sources) -> dict:
            return {"told": [sight(world, None, GONE, sources=sources).folder(path) for path in files]}

        return documents.ask("personal", "one", None, build, documents.look()).content["told"]

    assert told() == told() == ["specs", "~"] and documents.built == 1
    (world / "my-vault/01-Projects/Bakery/Bakery.md").unlink()
    assert told() == ["…/menu-1f2e/specs", "~"] and documents.built == 2


def test_a_look_costs_by_folder_and_repo_and_not_by_file(world, acme):
    """What a kept document asks of the disk again, once a second."""
    documents = changes.Documents(world / "my-vault")
    folders = ("code/Shop-Site/specs/v2", "code/Shop-Site/docs", "code/Garden/docs")
    for folder in folders:
        (world / folder).mkdir(parents=True, exist_ok=True)

    def asked(files: int, *folders: str) -> int:
        found = []

        def build(sources: changes.Sources) -> dict:
            seen = sight(world, replace(acme, scan=sources.scan), "code/Shop-Site", sources=sources)
            for folder in folders:
                for n in range(files):
                    path = str(world / folder / f"{n}.md")
                    assert seen.may_see(path) is ("Shop-Site" in folder) and seen.real(path)
            assert sources.asked
            found.append(len(sources.named) + len(sources.asked.found))
            return {}

        documents.ask("acme", f"{files} {len(folders)}", acme.table, build, documents.look())
        return found[0]

    one_file, one_folder = asked(1, *folders), asked(1, *folders[:1])
    assert asked(200, *folders) == one_file
    assert one_file - one_folder <= 12


def test_folders_beside_one_another_are_asked_for_once_where_they_lie(world, monkeypatch):
    """Where a path leads is what the disk takes longest to say, and a kept
    document asks once a second."""
    documents, asked, real = changes.Documents(world / "my-vault"), [], os.path.realpath
    for n in range(40):
        folder = world / f"code/Shop-Site/src/{n}"
        folder.mkdir(parents=True)
        os.utime(folder, (time.time() - 60,) * 2)
    ui_world.let_the_clock_tick()
    monkeypatch.setattr(os.path, "realpath", lambda path, **more: (asked.append(path), real(path, **more))[1])

    def at_the_second_look(folders: int) -> int:
        paths = [world / f"code/Shop-Site/src/{n}/a.md" for n in range(folders)]

        def build(sources: changes.Sources) -> dict:
            seen = sight(world, None, "code/Shop-Site", sources=sources)
            return {"told": [seen.real(str(path)) for path in paths]}

        for _ in range(2):
            asked.clear()
            assert documents.ask("personal", f"{folders}", None, build, documents.look()).content["told"] == list(map(str, paths))
        return len(asked)

    assert at_the_second_look(40) == at_the_second_look(2) and documents.built == 2
