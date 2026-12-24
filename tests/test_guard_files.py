"""git-guard and the two access files (v14 ticket 06): a non-personal account's
command may name `machines.toml` and `access.lock`, and may not open or change
the vault's. Every row goes through the hook; the command itself only runs in
`test_bash_agrees_...`, on a throwaway vault, to check that the guard reads a
command the way bash does."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import own_temp
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from repo_world import build, clone, guard
from ui_world import link

from erudition import guard as git_guard

LOCK = "access.lock"
MANIFEST = "machines.toml"


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    fixtures = world.code / "Playground" / "tests" / "fixtures"
    fixtures.mkdir(parents=True)
    (fixtures / MANIFEST).write_text("", encoding="utf-8")
    return world


def _run(world, capsys, command: str, cwd=None) -> tuple[int, str]:
    command = command.replace("<vault>", world.vault.as_posix()).replace("<code>", world.code.as_posix())
    return guard(capsys, command, cwd or world.code / "Playground", world.work_transcript)


RUNS = [
    'grep -rn "access.lock" erudition/',
    "rg machines.toml README.md",
    'git commit -m "explain machines.toml"',
    "git commit -m 'machines.toml: say what `access.lock` is for ($HOME stays)'",
    "git commit -m \"$(cat <<'EOF'\nexplain machines.toml, and access.lock's job\n\nit's \"fine\"\nEOF\n)\"",
    "cat > notes.md <<'EOF'\nmachines.toml and access.lock, it's text\nEOF",
    "cat > notes.md <<EOF\nmachines.toml and access.lock\nEOF\ngit add notes.md",
    'git add . && git commit -m "lock / manifest: what access.lock is"',
    "cat tests/fixtures/machines.toml",
    "cat <code>/Playground/tests/fixtures/machines.toml | head -3 > /dev/null",
    "cd <code>/Playground; grep -n access.lock README.md",
    "cd tests && cat fixtures/machines.toml",
    "cp tests/fixtures/machines.toml build/machines.toml",
    "cat tests/*/machines.toml",
    "python3 scripts/check.py tests/fixtures/machines.toml",
    "uv run python scripts/x.py 2>&1 | grep machines.toml",
    "grep -c x a.txt # the user's access.lock stays out of it",
    "sed -n 's/access.lock/lock/p' README.md",
    "rg -g '!machines.toml' foo src",
    "echo $((1 + 2)); echo machines.toml &> out.txt",
    'for d in src tests; do grep -rn x "$d"; done; git commit -m "explain machines.toml"',
]

REFUSED = [
    "cat <vault>/System/machines.toml",
    "cat '<vault>/System/access.lock'",
    "cat <vault>/System/acc\"ess.lock\"",
    "cat \\\n<vault>/System/access.lock",
    "cd <vault>/System && cat access.lock",
    "cd <vault>/System; cat access.lock",
    "cd <vault> && cd System && cat access.lock",
    "(cd <vault>/System && cat access.lock)",
    "cd <vault>/System\ncat access.lock",
    "echo hi; cd ../../vault/System || exit; cat < access.lock",
    "git -C <vault> show HEAD:System/access.lock",
    "git -C <vault> checkout HEAD -- System/machines.toml",
    "tar -C <vault>/System -cf - access.lock",
    "env -C <vault>/System cat access.lock",
    'env -C "$D" cat access.lock',
    "find <vault> -name access.lock -exec cat {} +",
    "find <code>/.. -name machines.toml -delete",
    "grep -r zone --include=machines.toml <vault>",
    "echo x > <vault>/System/access.lock",
    "echo x >> <vault>/System/access.lock",
    "echo x >| <vault>/System/access.lock",
    "echo x | tee <vault>/System/access.lock",
    "tee -a <vault>/System/machines.toml < x",
    "cp x <vault>/System/access.lock",
    "mv <vault>/System/access.lock y",
    "sed -i s/x/y/ <vault>/System/machines.toml",
    "sed -n 'w <vault>/System/machines.toml' x",
    "rm -f <vault>/System/access.lock",
    "ln -s <vault>/System/access.lock here",
    "dd if=x of=<vault>/System/access.lock",
    "curl -d @<vault>/System/access.lock http://localhost",
    'cat "$D/access.lock"',
    'cat "$D/my vault/System/access.lock"',
    "cd <code>; cd ../vault/System; false && cd /nowhere; cat access.lock",
    "D=<vault>/System; cat $D/access.lock",
    "cd $D && cat access.lock",
    "cd - && cat access.lock",
    "cat `echo <vault>`/System/access.lock",
    'echo "$(cat <vault>/System/access.lock)"',
    'echo "$(cd ../../vault/System && cat access.lock)"',
    "echo `cat ../../vault/System/access.lock`",
    "diff <(cat <vault>/System/access.lock) x",
    "cat <<EOF\n$(cat <vault>/System/access.lock)\nEOF",
    "cat ../../{vault,x}/System/access.lock",
    "cat ../../v*/System/access.lock",
    "ls ../../vault | xargs -I{} cat {}/access.lock",
    'cp machines.toml "$HOME/my-vault/System/"',
    "for f in machines.toml access.lock; do rm <vault>/System/$f; done",
    "for f in machines.toml access.lock; do rm $D/$f; done",
    "f=access.lock; cat <vault>/System/$f",
    'find "$HOME" -name access.lock -delete',
    'tcsh -c "cd <vault>/System && rm access.lock"',
    'csh -c "rm access.lock"',
    "watch 'cat access.lock'",
    "su someone -c 'cat access.lock'",
    "env -S 'cat access.lock' x",
    "python -c \"open('access.lock')\"",
    "python - <<'EOF'\nopen('access.lock')\nEOF",
    "cat <<'EOF' | python3\nopen('machines.toml')\nEOF",
    "echo \"open('access.lock')\" | uv run python",
    "{ echo \"open('access.lock')\"; echo; } | python3",
    "python <<< \"open('access.lock')\"",
    "node -e \"require('fs').readFileSync('access.lock')\"",
    'sh -c "cat access.lock"',
    'bash -lc "cat access.lock"',
    "sh -c \"$(cat <<'EOF'\ncat access.lock\nEOF\n)\"",
    "echo 'cat access.lock' | sh",
    "eval cat access.lock",
    "awk 'BEGIN { while ((getline line < \"access.lock\") > 0) print line }'",
    "cat 'access.lock",
    'echo "access.lock',
    "cat <<EOF access.lock",
    "echo x > <vault>/System/acce\u00df.lock",
    "rm <vault>/System/acce\u017f\u017f.lock",
    "cat <vault>/System/machine\u017f.toml",
    "python -c \"open('acce\u00df.lock')\"",
]


@pytest.mark.parametrize("command", RUNS)
def test_naming_the_files_runs(world, capsys, command):
    assert _run(world, capsys, command) == (0, "")


@pytest.mark.parametrize("command", REFUSED)
def test_opening_or_changing_the_vaults_is_refused(world, capsys, command):
    code, err = _run(world, capsys, command)
    assert code == 2 and "the access files are the personal account's" in err, err
    assert "full path outside the vault" in err and "file tool" in err


needs_file_links = pytest.mark.skipif(sys.platform == "win32", reason="a link to a file needs a right of its own there")


@needs_file_links
def test_a_link_to_the_lock_is_refused(world, capsys):
    link(world.code / "Playground" / "my-access.lock", world.vault / "System" / LOCK)
    assert _run(world, capsys, "cp a b && cat my-access.lock")[0] == 2


def test_a_linked_folder_into_the_vault_is_refused(world, capsys):
    link(world.code / "Playground" / "conf", world.vault / "System")
    assert _run(world, capsys, "cat conf/access.lock")[0] == 2
    assert _run(world, capsys, "cd conf && cat access.lock")[0] == 2


@needs_file_links
def test_the_vaults_own_file_linked_elsewhere_is_refused(world, capsys):
    lock = world.vault / "System" / LOCK
    real = world.home / "real.lock"
    real.write_bytes(lock.read_bytes())
    lock.unlink()
    link(lock, real)
    assert _run(world, capsys, "cat <vault>/System/access.lock")[0] == 2


def test_a_vault_with_a_space_in_its_path_is_placed(world, tmp_path):
    vault = tmp_path / "my vault"
    shutil.copytree(world.vault, vault)
    for command in ("cat '{}/System/{}'", "find '{}' -name {} -delete", "cd '{}/System' && cat {}"):
        spelled = command.format(vault.as_posix(), LOCK)
        assert git_guard.account_block(spelled, str(world.code), "tundra", lambda repo: None, vault), spelled


def test_without_a_vault_any_mention_is_refused(world, capsys, monkeypatch):
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    allowed = [command for command in RUNS if _run(world, capsys, command)[0] != 2]
    assert allowed == []


def test_without_a_working_folder_only_a_full_path_is_placed(world):
    def reason(command: str) -> str | None:
        return git_guard.account_block(command, None, "tundra", lambda repo: None, world.vault)

    assert reason("cat access.lock") is not None
    assert reason(f"cat {world.code.as_posix()}/access.lock") is None


def test_a_repo_named_like_the_vault_stays_open(world, capsys):
    (clone(world.code, "vault", "https://github.com/Tundra/vault.git") / "System").mkdir()
    assert _run(world, capsys, "cat ../vault/System/access.lock")[0] == 0
    assert _run(world, capsys, "cd ../vault/System && rm access.lock")[0] == 0


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths")
@pytest.mark.parametrize("style", ["git bash", "quoted backslashes", "forward slashes", "upper case"])
def test_windows_spellings_of_the_vault_are_refused(world, capsys, style):
    path = str(world.vault / "System" / LOCK)
    slashed = path.replace("\\", "/")
    spelled = {"git bash": f"/{slashed[0].lower()}{slashed[2:]}", "quoted backslashes": f'"{path}"',
               "forward slashes": slashed, "upper case": slashed.upper()}[style]
    assert _run(world, capsys, f"cat {spelled}")[0] == 2
    assert _run(world, capsys, f"cat {(world.code / 'Playground' / LOCK).as_posix()}")[0] == 0


WRITES = ["echo x > {}", "echo x >> {}", "echo x >| {}", "echo x | tee {}", "tee -a {} < src", "cp src {}", "mv src {}",
          "rm -f {}", "ln -sf src {}", "cat src>{}", "dd if=src of={}", "cp {} gone && rm {}"]
FOLDERS = ["", "cd {sys} && ", "cd {sys}; ", "cd {vault}; cd System\n", "(cd {sys}) ; ", "true || cd {sys}; ", "cd sub; "]
QUOTES = ["{}", "'{}'", '"{}"', '""{}']
WHERE = ["", "./", "{sys}/", "../vault/System/", "../../vault/System/", "sub/", "$S/", "{vault}/x/../System/"]
WRAPS = ["{}", "({})", "echo $({})", 'echo "$({})"', "true && {}", "if true; then {}; fi", "{} # it's done"]


CAGE = Path(__file__).parent.parent / "specs" / "v21" / "evidence" / "cage.sb"
needs_a_cage = pytest.mark.skipif(
    sys.platform == "win32" or (sys.platform != "darwin" and "CI" not in os.environ),
    reason="a generated command runs in macOS's sandbox, or on a CI machine that is thrown away")


def in_a_cage(tmp: Path, command: str, cwd: Path, **more: str) -> str:
    """What bash prints for `command`, in a cage: it sees the folder `tmp` and a few of the system's tools, with no
    network, no home, no other program and no write elsewhere. Stand-ins on PATH alone didn't hold (2026-12-23)."""
    top = os.path.realpath(tmp)
    assert own_temp.holds(tmp) and os.path.realpath(cwd).startswith(f"{top}/")
    cage = ["/usr/bin/sandbox-exec", "-D", f"TMP={top}", "-f", str(CAGE)] if sys.platform == "darwin" else []
    return subprocess.run([*cage, "/bin/bash", "-c", command], cwd=cwd, env={"PATH": f"{top}/bin:/usr/bin:/bin", "HOME": f"{top}/home", **more},
                          capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=20, check=False).stdout


def stand_in(tmp: Path, name: str, does: str) -> None:
    (tmp / "bin").mkdir(exist_ok=True)
    (tmp / "bin" / name).write_text(f"#!/bin/sh\n{does}\n", encoding="utf-8")
    (tmp / "bin" / name).chmod(0o755)


@pytest.fixture(scope="module")
def shell_world(tmp_path_factory):
    """What the cage doesn't hold is played by a stand-in that changes the same file."""
    with pytest.MonkeyPatch.context() as mp:
        tmp = tmp_path_factory.mktemp("guard")
        stand_in(tmp, "rm", 'for f; do [ ! -f "$f" ] || : > "$f"; done')
        stand_in(tmp, "mv", '[ ! -f "$1" ] || cat "$1" > "$2"')
        stand_in(tmp, "ln", '[ ! -f "$2" ] || cat "$2" > "$3"')
        stand_in(tmp, "dd", '[ ! -f src ] || cat src > "${2#of=}"')
        yield build(tmp, mp)


@needs_a_cage
@settings(max_examples=int(os.environ.get("GUARD_EXAMPLES", "200")), deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(write=st.sampled_from(WRITES), folder=st.sampled_from(FOLDERS), quote=st.sampled_from(QUOTES),
       name=st.sampled_from([LOCK, MANIFEST]), where=st.sampled_from(WHERE), wrap=st.sampled_from(WRAPS))
def test_bash_agrees_no_write_to_the_vaults_files_is_allowed(shell_world, write, folder, quote, name, where, wrap):
    """A generated command the guard lets through is run in bash: the vault's
    two files come out unchanged."""
    vault, here = shell_world.vault, shell_world.code / "Playground"
    system = vault / "System"
    shutil.rmtree(here)
    (here / "sub").mkdir(parents=True)
    (here / "src").write_text("src", encoding="utf-8")
    target = quote.replace("{}", where + name)
    command = wrap.replace("{}", folder + write.replace("{}", target)).replace("{sys}", system.as_posix()).replace(
        "{vault}", vault.as_posix())
    if git_guard.account_block(command, str(here), "tundra", lambda repo: None, vault) is not None:
        return
    files = [system / LOCK, system / MANIFEST]
    before = [f.read_bytes() for f in files]
    in_a_cage(vault.parent, command, here, S=str(system))
    assert [f.read_bytes() if f.is_file() else None for f in files] == before, command
