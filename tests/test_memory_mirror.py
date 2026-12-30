"""The memory mirror (v13/02) never deletes or overwrites a file it has no
record of writing, and the Stop hook copies only into sessions in the vault.

Each test runs the real Stop through `run_hook_cli` with Claude Code's hook
input, in a throwaway home."""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from pathlib import Path

import pytest

from erudition import hooks, memory_sync
from erudition.config import EruditionConfigError, load_config
from erudition.git_utils import run_git

START, END = "<!-- erudition:start -->", "<!-- erudition:end -->"
VARS = ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_LOCAL_MEMORY_DIR", "ERUDITION_MEMORY_FOLDER",
        "ERUDITION_MEMORY_MIRROR", "ERUDITION_SCOPE", "CLAUDE_CONFIG_DIR", "CLAUDE_PROJECT_DIR")


def put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    return path


class World:
    def __init__(self, tmp: Path, monkeypatch, capsys):
        self.tmp, self.mp, self.capsys = tmp, monkeypatch, capsys
        self.home, self.vault, self.repo = tmp / "home", tmp / "my-vault", tmp / "some-repo"
        for folder in (self.home, self.repo):
            folder.mkdir()
        self.memory("feedback_style.md", "Short commits.\n")
        self.memory("MEMORY.md", "- [style](feedback_style.md): short commits\n")
        self.configure()

    def memory(self, name: str, text: str) -> Path:
        return put(self.vault / "Memory" / name, text)

    def configure(self, **settings: str) -> None:
        lines = {"vault_path": self.vault.as_posix(), **settings}
        put(self.home / ".config/erudition/erudition.toml", "".join(f'{k} = "{v}"\n' for k, v in lines.items()))

    def claude(self, project: Path) -> Path:
        """Claude Code's own memory folder for a project."""
        return self.home / ".claude/projects" / memory_sync.claude_project_slug(project) / "memory"

    def stop(self, project: Path) -> str:
        """One Stop in `project`; what the user sees."""
        self.mp.setenv("CLAUDE_PROJECT_DIR", str(project))
        stdin = {"session_id": "s1", "cwd": str(project), "transcript_path": str(self.claude(project).parent / "s1.jsonl")}
        assert hooks.run_hook_cli(["hook", "stop"], stdin_text=json.dumps(stdin)) == 0
        return json.loads(self.capsys.readouterr().out).get("systemMessage", "")

    def commit(self) -> None:
        if not (self.vault / ".git").exists():
            assert run_git(self.vault, "init", "-q").returncode == 0
        assert run_git(self.vault, "add", "-A").returncode == 0
        done = run_git(self.vault, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x")
        assert done.returncode == 0, done.stderr


ON_A_PC = r"C:\Users\some.surname\AppData\Local\Temp\pytest-{}-some.surname\pytest-123\popen-gw12".format("of")
"""Where pytest's workers make the folders of their tests on Windows, and how
long that is. No test looks for this name: they ask `own_temp`."""
LONGEST = 259
"""platform: git for Windows opens no longer path unless `core.longpaths` is on, which it isn't by itself."""


def there(path: Path, base: Path) -> str:
    """`path`, had this run its folder on a PC. The name that Claude Code
    gives a project's folder holds the project's whole path once more."""
    slug = memory_sync.claude_project_slug
    return str(path).replace(str(base), ON_A_PC).replace(slug(base), slug(Path(ON_A_PC)))


@pytest.fixture
def world(short_path, monkeypatch, capsys):
    tmp = short_path
    for name in VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp / "home"))
    monkeypatch.chdir(tmp)
    yield World(tmp, monkeypatch, capsys)
    long = {path: len(path) for path in (there(path, tmp.parent) for path in tmp.rglob("*")) if len(path) > LONGEST}
    assert not long, long


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def own_memories(folder: Path) -> dict[str, bytes]:
    put(folder / "my_own.md", "Claude learned this here.\n")
    put(folder / "MEMORY.md", "# Notes\n\n- [own](my_own.md): learned here\n")
    return snapshot(folder)


# --- where it copies -----------------------------------------------------------


@pytest.mark.parametrize("env_var", [True, False])
def test_a_stop_in_another_repo_touches_nothing_and_says_nothing(world, env_var):
    if env_var:
        world.mp.setenv("ERUDITION_VAULT_PATH", str(world.vault))
    before = own_memories(world.claude(world.repo))

    assert world.stop(world.repo) == ""

    assert snapshot(world.claude(world.repo)) == before
    world.stop(world.vault)
    assert (world.claude(world.vault) / "feedback_style.md").is_file(), "the hook did run as the personal account"


def test_a_session_in_a_subfolder_of_the_vault_gets_the_memories(world):
    folder = world.vault / "Projects"
    folder.mkdir()
    assert world.stop(folder) == ""
    assert (world.claude(folder) / "feedback_style.md").read_text() == "Short commits.\n"


def test_a_second_vault_mirrors_its_own_memories(world):
    other = world.tmp / "other-vault"
    (other / ".obsidian").mkdir(parents=True)
    put(other / "Memory/a.md", "other\n")
    world.stop(other)
    assert [p.name for p in world.claude(other).glob("*.md")] == ["a.md"]


def test_everywhere_copies_into_any_repo_and_keeps_its_files(world):
    world.configure(memory_mirror="everywhere")
    folder = world.claude(world.repo)
    own_memories(folder)
    world.stop(world.repo)
    assert (folder / "my_own.md").read_text() == "Claude learned this here.\n"
    assert (folder / "feedback_style.md").read_text() == "Short commits.\n"
    index = (folder / "MEMORY.md").read_text()
    assert index.startswith("# Notes\n\n- [own](my_own.md): learned here\n") and "[style]" in index


def test_memory_mirror_accepts_only_its_two_values(world):
    world.mp.setenv("ERUDITION_MEMORY_MIRROR", "always")
    with pytest.raises(EruditionConfigError, match="vault.*everywhere"):
        load_config()


def test_a_configured_folder_gets_the_vaults_memories_not_the_repos(world):
    target = world.tmp / "local-memory"
    world.configure(local_memory_dir=target.as_posix())
    put(world.repo / "Memory/feedback_style.md", "the repo's own file\n")
    world.stop(world.repo)
    assert (target / "feedback_style.md").read_text() == "Short commits.\n"


def test_a_memory_folder_that_goes_during_the_copying_deletes_no_copy(world, monkeypatch):
    """With the vault that is moved just then. It looked like a folder that a person had emptied."""
    world.stop(world.vault)
    copies = sorted(world.claude(world.vault).rglob("*.md"))
    was, moves = memory_sync.json_to_change, []

    def goes(path: Path) -> dict:
        moves or moves.append((world.vault / "Memory").rename(world.tmp / "moved"))
        return was(path)

    monkeypatch.setattr(memory_sync, "json_to_change", goes)
    assert "missing" in world.stop(world.vault)
    assert moves and copies and sorted(world.claude(world.vault).rglob("*.md")) == copies


def test_a_missing_memory_folder_is_still_reported_in_the_vault(world):
    shutil.rmtree(world.vault / "Memory")
    assert "sync refused" in world.stop(world.vault)


# --- how it copies ---------------------------------------------------------------


def test_the_users_own_files_survive_in_the_vaults_project(world):
    folder = world.claude(world.vault)
    own_memories(folder)
    assert world.stop(world.vault) == ""
    assert (folder / "my_own.md").read_text() == "Claude learned this here.\n"
    assert (folder / "MEMORY.md").read_text() == (
        "# Notes\n\n- [own](my_own.md): learned here\n"
        f"\n{START}\n- [style](feedback_style.md): short commits\n{END}\n")
    first = snapshot(folder)
    world.stop(world.vault)
    assert snapshot(folder) == first


def test_a_changed_memory_updates_and_a_deleted_one_goes(world):
    folder = world.claude(world.vault)
    old = world.memory("old.md", "old\n")
    world.stop(world.vault)
    world.memory("feedback_style.md", "Long commits.\n")
    old.unlink()
    world.stop(world.vault)
    assert (folder / "feedback_style.md").read_text() == "Long commits.\n"
    assert not (folder / "old.md").exists()


def test_a_copy_claude_edited_is_kept_and_named_once(world):
    folder = world.claude(world.vault)
    world.stop(world.vault)
    put(folder / "feedback_style.md", "Claude's version.\n")
    world.memory("feedback_style.md", "The vault's version.\n")

    assert "feedback_style.md" in world.stop(world.vault)
    assert world.stop(world.vault) == ""
    (world.vault / "Memory/feedback_style.md").unlink()
    world.stop(world.vault)

    assert (folder / "feedback_style.md").read_text() == "Claude's version.\n"


def test_an_unrelated_file_of_the_same_name_is_kept(world):
    folder = world.claude(world.vault)
    put(folder / "feedback_style.md", "not the vault's\n")
    assert "feedback_style.md" in world.stop(world.vault)
    assert (folder / "feedback_style.md").read_text() == "not the vault's\n"


@pytest.mark.parametrize("record", ["{broken", '{"schema": 9, "files": {}}', '{"schema": 1, "files": []}'])
def test_an_unusable_record_deletes_nothing(world, record):
    folder = world.claude(world.vault)
    old = world.memory("old.md", "old\n")
    world.commit()
    world.stop(world.vault)
    put(folder / ".erudition-mirror.json", record)
    old.unlink()
    world.stop(world.vault)
    assert (folder / "old.md").read_text() == "old\n"


@pytest.mark.parametrize("record", ["{broken", '{"schema": 9, "files": {}}', '{"schema": 1, "files": []}'])
def test_an_unusable_record_still_updates_erudition_copies_and_keeps_the_agents(world, record):
    """The copies the vault's history holds are adopted as Erudition's, as in
    an upgrade's first run, and keep syncing; a file of the agent's own is
    kept. Nothing is deleted, also in the runs after."""
    folder = world.claude(world.vault)
    world.memory("feedback_style.md", "First.\n")
    gone = world.memory("gone.md", "gone\n")
    world.commit()
    world.stop(world.vault)
    put(folder / "own.md", "the agent's\n")
    put(folder / ".erudition-mirror.json", record)
    world.memory("feedback_style.md", "Second.\n")
    gone.unlink()

    said = world.stop(world.vault)
    assert "feedback_style.md" not in said
    assert (folder / "feedback_style.md").read_text() == "Second.\n"
    world.memory("feedback_style.md", "Third.\n")
    world.stop(world.vault)
    assert (folder / "feedback_style.md").read_text() == "Third.\n"
    assert (folder / "gone.md").read_text() == "gone\n" and (folder / "own.md").read_text() == "the agent's\n"


def test_a_crash_after_an_unusable_record_still_deletes_nothing(world):
    """The run that adopts the copies dies after its first copy; the run
    after it, which finds a usable record, still deletes nothing."""
    source, target = world.vault / "Memory", world.claude(world.vault)
    world.memory("feedback_style.md", "First.\n")
    world.memory("gone.md", "gone\n")
    world.commit()
    memory_sync.mirror(source, target, "Memory")
    put(target / ".erudition-mirror.json", "{broken")
    world.memory("feedback_style.md", "Second.\n")
    (source / "gone.md").unlink()
    real = memory_sync._replace_if_it_holds

    def dies_after_the_first_copy(*args):
        real(*args)
        raise KeyboardInterrupt

    world.mp.setattr(memory_sync, "_replace_if_it_holds", dies_after_the_first_copy)
    with pytest.raises(KeyboardInterrupt):
        memory_sync.mirror(source, target, "Memory")
    world.mp.setattr(memory_sync, "_replace_if_it_holds", real)

    memory_sync.mirror(source, target, "Memory")
    assert (target / "gone.md").read_text() == "gone\n"
    assert (target / "feedback_style.md").read_text() == "Second.\n"


def test_a_record_entry_outside_the_folder_is_ignored(world):
    folder = world.claude(world.vault)
    world.stop(world.vault)
    outside = put(folder.parent / "outside.md", "keep\n")
    absolute = put(world.tmp / "absolute.md", "keep\n")
    path = folder / ".erudition-mirror.json"
    record = json.loads(path.read_text())
    digest = memory_sync.digest(b"keep\n")
    record["files"] |= {"../outside.md": digest, absolute.as_posix(): digest}
    put(path, json.dumps(record))
    world.stop(world.vault)
    assert outside.exists() and absolute.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
def test_a_link_in_the_target_is_never_written_through_or_deleted(world):
    folder = world.claude(world.vault)
    real = put(world.tmp / "real.md", "Short commits.\n")
    folder.mkdir(parents=True)
    (folder / "feedback_style.md").symlink_to(real)
    world.stop(world.vault)
    world.memory("feedback_style.md", "Changed.\n")
    world.stop(world.vault)
    (world.vault / "Memory/feedback_style.md").unlink()
    world.stop(world.vault)
    assert (folder / "feedback_style.md").is_symlink() and real.read_text() == "Short commits.\n"


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
def test_a_target_that_is_the_vaults_own_folder_is_left_alone(world):
    folder = world.claude(world.vault)
    folder.parent.mkdir(parents=True)
    folder.symlink_to(world.vault / "Memory", target_is_directory=True)
    before = snapshot(world.vault / "Memory")
    world.stop(world.vault)
    assert snapshot(world.vault / "Memory") == before


# --- the index ---------------------------------------------------------------------


def test_pointers_claude_adds_inside_or_outside_the_block_survive(world):
    folder = world.claude(world.vault)
    world.stop(world.vault)
    index = folder / "MEMORY.md"
    text = index.read_text().replace(END, "- [inside](i.md): added inside\n" + END)
    put(index, "# Title\n\n" + text + "\n- [outside](o.md): added outside\n")
    world.memory("MEMORY.md", "- [style](feedback_style.md): long commits\n")
    world.stop(world.vault)
    world.stop(world.vault)
    text = index.read_text()
    assert text.startswith("# Title\n\n" + START)
    assert text.count("added inside") == text.count("added outside") == 1
    assert text.index("added inside") > text.index(END)
    assert "long commits" in text and "short commits" not in text


@pytest.mark.parametrize("marker", [START, END])
def test_a_lone_marker_leaves_the_index_alone(world, marker):
    index = put(world.claude(world.vault) / "MEMORY.md", f"mine\n{marker}\nmore\n")
    assert "MEMORY.md" in world.stop(world.vault)
    assert index.read_text() == f"mine\n{marker}\nmore\n"


def test_crlf_outside_the_block_is_kept(world):
    index = put(world.claude(world.vault) / "MEMORY.md", "# Notes\r\n\r\nmine\r\n")
    world.stop(world.vault)
    data = index.read_bytes()
    assert data.startswith(b"# Notes\r\n\r\nmine\r\n") and b"\n" not in data.replace(b"\r\n", b"")


@pytest.mark.parametrize("where", ["local", "vault"])
def test_an_index_that_is_not_utf8_is_left_alone_and_named(world, where):
    source, target = world.vault / "Memory", world.claude(world.vault)
    index = put(target / "MEMORY.md", "mine\n")
    (index if where == "local" else source / "MEMORY.md").write_bytes(b"caf\xe9\n")
    before = index.read_bytes()
    report = memory_sync.mirror(source, target, "Memory")
    assert report.ok and report.kept == ["MEMORY.md"]
    assert index.read_bytes() == before
    assert (target / "feedback_style.md").read_text() == "Short commits.\n"


def test_the_block_goes_when_the_vault_has_no_index(world):
    folder = world.claude(world.vault)
    own_memories(folder)
    world.stop(world.vault)
    (world.vault / "Memory/MEMORY.md").unlink()
    world.stop(world.vault)
    text = (folder / "MEMORY.md").read_text()
    assert START not in text and "[style]" not in text and "[own]" in text


# --- upgrading from a version that copied everything ----------------------------------


def copied_by_0_12(world, folder: Path) -> None:
    """What 0.12.0's mirror leaves: an exact copy, and no record."""
    shutil.copytree(world.vault / "Memory", folder)


def test_an_upgrade_takes_over_old_copies_even_after_the_vault_moved_on(world):
    folder = world.claude(world.vault)
    world.memory("gone.md", "gone\n")
    world.memory("MEMORY.md", "# Index\n\n- [style](feedback_style.md): short commits\n- [gone](gone.md): x\n")
    world.commit()
    copied_by_0_12(world, folder)
    put(folder / "my_own.md", "Claude's own\n")
    world.memory("feedback_style.md", "Changed since.\n")
    (world.vault / "Memory/gone.md").unlink()
    world.memory("MEMORY.md", "# Index\n\n- [style](feedback_style.md): changed\n")
    world.commit()

    assert world.stop(world.vault) == ""

    assert (folder / "feedback_style.md").read_text() == "Changed since.\n"
    assert not (folder / "gone.md").exists()
    assert (folder / "my_own.md").exists()
    assert (folder / "MEMORY.md").read_text() == f"{START}\n# Index\n\n- [style](feedback_style.md): changed\n{END}\n"


@pytest.mark.parametrize("elsewhere", ["Notes/blank.md", "Memory/other.md"])
def test_an_upgrade_keeps_a_file_whose_bytes_the_vault_only_stored_under_another_path(world, elsewhere):
    folder = world.claude(world.vault)
    put(world.vault / elsewhere, "")
    world.commit()
    copied_by_0_12(world, folder)
    put(folder / "scratch.md", "")
    world.stop(world.vault)
    assert (folder / "scratch.md").exists()


def test_an_upgrade_drops_old_pointers_from_an_index_claude_added_to(world):
    folder = world.claude(world.vault)
    world.memory("MEMORY.md", "# Index\n\n- [style](feedback_style.md): short commits\n- [gone](gone.md): x\n")
    world.commit()
    copied_by_0_12(world, folder)
    with (folder / "MEMORY.md").open("a", encoding="utf-8", newline="") as f:
        f.write("\n- [own](my_own.md): learned here\n")
    world.memory("MEMORY.md", "# Index\n\n- [style](feedback_style.md): changed\n")
    world.commit()

    world.stop(world.vault)

    text = (folder / "MEMORY.md").read_text()
    assert text.count("[style]") == 1 and "[gone]" not in text
    assert text.startswith("# Index\n\n") and "- [own](my_own.md): learned here\n" in text


# --- two at once ------------------------------------------------------------------------


def test_stops_at_once_never_leave_a_file_behind(world):
    source, target = world.vault / "Memory", world.claude(world.vault)
    world.memory("a.md", "0\n")
    errors: list[str] = []

    def sync():
        report = memory_sync.mirror(source, target, "Memory")
        if report.kept or not report.ok:
            errors.append(report.message)

    for round_ in range(50):
        threads = [threading.Thread(target=sync) for _ in range(2)]
        threads[0].start()
        world.memory("a.md", f"{round_}\n")
        threads[1].start()
        for thread in threads:
            thread.join()
    sync()
    assert errors == []
    assert (target / "a.md").read_text() == "49\n"


def test_a_second_stop_waits_for_the_first_ones_record(world):
    """The first run is held between writing a copy and recording it: a
    second run in that gap, over a source changed again, would take the new
    copy for someone else's."""
    source, target = world.vault / "Memory", world.claude(world.vault)
    memory_sync.mirror(source, target, "Memory")
    world.memory("feedback_style.md", "Changed.\n")
    real, at_record, second_done = memory_sync.write_bytes_atomic, threading.Event(), threading.Event()

    def held(vault, path, data):
        if path.name == memory_sync.RECORD and not at_record.is_set():
            at_record.set()
            second_done.wait(0.5)
        real(vault, path, data)

    world.mp.setattr(memory_sync, "write_bytes_atomic", held)
    first = threading.Thread(target=memory_sync.mirror, args=(source, target, "Memory"))
    first.start()
    assert at_record.wait(10)
    world.memory("feedback_style.md", "Changed again.\n")
    report = memory_sync.mirror(source, target, "Memory")
    second_done.set()
    first.join()
    assert report.ok and report.kept == []


def test_a_crash_in_an_upgrades_first_run_leaves_the_next_run_a_first_run(world):
    """The run dies right after its first copy, before it deletes the old
    copies of memories the vault dropped."""
    source, target = world.vault / "Memory", world.claude(world.vault)
    world.memory("gone.md", "gone\n")
    world.commit()
    copied_by_0_12(world, target)
    (source / "gone.md").unlink()
    world.memory("feedback_style.md", "Changed since.\n")
    real = memory_sync._replace_if_it_holds

    def dies_after_the_first_copy(*args):
        real(*args)
        raise KeyboardInterrupt

    world.mp.setattr(memory_sync, "_replace_if_it_holds", dies_after_the_first_copy)
    with pytest.raises(KeyboardInterrupt):
        memory_sync.mirror(source, target, "Memory")
    world.mp.setattr(memory_sync, "_replace_if_it_holds", real)
    assert (target / "gone.md").exists(), "the crash came before the orphans"

    assert memory_sync.mirror(source, target, "Memory").kept == []
    assert not (target / "gone.md").exists()


@pytest.mark.parametrize("name", ["feedback_style.md", "MEMORY.md"])
def test_a_crash_before_the_record_leaves_copies_that_keep_syncing(world, name):
    """The run dies after replacing the copies and before its final record;
    the vault moves on before the next run."""
    source, target = world.vault / "Memory", world.claude(world.vault)
    memory_sync.mirror(source, target, "Memory")
    world.memory(name, "- [style](feedback_style.md): second\n")
    real = memory_sync.write_bytes_atomic

    def dies_at_the_record(vault, path, data):
        if path.name == memory_sync.RECORD and b"second" in (target / name).read_bytes():
            raise KeyboardInterrupt
        real(vault, path, data)

    world.mp.setattr(memory_sync, "write_bytes_atomic", dies_at_the_record)
    with pytest.raises(KeyboardInterrupt):
        memory_sync.mirror(source, target, "Memory")
    world.mp.setattr(memory_sync, "write_bytes_atomic", real)
    world.memory(name, "- [style](feedback_style.md): third\n")

    report = memory_sync.mirror(source, target, "Memory")

    assert report.kept == []
    text = (target / name).read_text()
    assert "third" in text and "second" not in text


@pytest.mark.parametrize("name", ["feedback_style.md", "MEMORY.md"])
@pytest.mark.parametrize("new", [True, False], ids=["not there before", "Erudition's before"])
def test_a_text_written_while_the_mirror_waits_for_a_file_is_kept(world, monkeypatch, name, new):
    """Windows refuses to replace a file somebody has open: what its writer
    leaves there isn't overwritten by the next try."""
    folder = world.home / "there"
    folder.mkdir()
    source = world.vault / "Memory"
    if not new:
        memory_sync.mirror(source, folder, "Memory", world.vault)
        world.memory(name, "- [style](feedback_style.md): shorter\n")
    real, refused = os.replace, []

    def replace(temp, target):
        if Path(target).name == name and not refused:
            refused.append(target)
            (folder / name).write_bytes(b"The agent's.\n")
            raise PermissionError(13, "in use")
        real(temp, target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", replace)
        report = memory_sync.mirror(source, folder, "Memory", world.vault)
    text = (folder / name).read_text(encoding="utf-8")
    assert refused and "The agent's." in text
    assert (name in report.kept) == (name != "MEMORY.md")
    assert not list(world.vault.rglob("*.tmp"))
