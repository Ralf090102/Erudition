"""A temp vault, home and code folder for the repo-guard and deny-rule tests
(v6 ticket 06): a work account `tundra` with its own config folder, and
repos under `projects_root` with real git origins."""

from __future__ import annotations

import dataclasses
import json
import subprocess
from pathlib import Path

from erudition import hook_guard, hooks
from erudition.access import write_lock
from erudition.manifest import load_manifest

HOST = "testbox"
SECONDS, LONGEST, SEARCH = hook_guard.SECONDS, hook_guard.LONGEST, hook_guard.SEARCH
"""As shipped, for a test about the limit itself."""

MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[hosts.testbox]
projects_root = '{code}'

[access]
schema = 2

[accounts.personal]
github = ["Ralf090102"]

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [
  {{ zone = "professional/tundra", allow = ["read", "write", "log"] }},
]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra"]
remotes = ["github.com/tundra"]
"""

KESTREL_ZONE = '\n[zones."shared/kestrel"]\nnotes = ["01-Projects/Kestrel"]\nrepos = ["Kestrel"]\n'

def with_grant(zone: str, allow: str, extra: str = KESTREL_ZONE) -> str:
    """MANIFEST with tundra granted `allow` (`"read", "write"`) on `zone`,
    plus the `extra` zone tables."""
    mine = '  {{ zone = "professional/tundra", allow = ["read", "write", "log"] }},\n'
    assert mine in MANIFEST
    return MANIFEST.replace(mine, mine + f'  {{{{ zone = "{zone}", allow = [{allow}] }}}},\n') + extra


REPOS = {
    "Kestrel": "git@github.com:Ralf090102/Kestrel.git",
    "JAT": "https://github.com/Ralf090102/Job-Application-Tracker.git",
    "Playground": "https://github.com/Tundra/playground.git",
    "ThirdParty": "https://github.com/someone-else/lib.git",
}


@dataclasses.dataclass
class World:
    vault: Path
    home: Path
    code: Path

    @property
    def manifest(self) -> Path:
        return self.vault / "System" / "machines.toml"

    @property
    def work_config(self) -> Path:
        return self.home / ".claude-work" / ".claude"

    @property
    def work_transcript(self) -> str:
        return str(self.work_config / "projects" / "x" / "session.jsonl")

    @property
    def personal_transcript(self) -> str:
        return str(self.home / ".claude" / "projects" / "x" / "session.jsonl")

    @property
    def settings(self) -> Path:
        return self.work_config / "settings.json"

    def approve(self) -> None:
        write_lock(self.vault, load_manifest(self.vault).access)

    def write_manifest(self, text: str) -> None:
        self.manifest.write_text(text.format(code=self.code.as_posix()), encoding="utf-8")


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", check=True)


def clone(code: Path, name: str, origin: str | None) -> Path:
    repo = code / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    if origin:
        git(repo, "remote", "add", "origin", origin)
    return repo


def build(tmp: Path, monkeypatch) -> World:
    """The guard's limits are lifted: a slow machine's git may take seconds to start, and what a test asks for is the
    verdict. A test about a limit puts back the one as shipped."""
    world = World(tmp / "vault", tmp / "home", tmp / "Code")
    for rel, text in {
        "System/note-interface.toml": '[folders]\nprojects = "01-Projects"\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n'
                                      'daily_template = "Templates/Daily.md"\n',
        "01-Projects/Tundra/Tundra.md": "---\ntype: project\n---\n\n# Tundra\n",
        "01-Projects/Kestrel/Kestrel.md": "---\ntype: project\n---\n\n# Kestrel\n",
    }.items():
        (world.vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (world.vault / rel).write_text(text, encoding="utf-8")
    world.write_manifest(MANIFEST)
    for name, origin in REPOS.items():
        clone(world.code, name, origin)
    world.work_config.mkdir(parents=True)
    world.approve()
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(world.vault))
    monkeypatch.setenv("ERUDITION_HOST", HOST)
    without_the_guards_clock(monkeypatch)
    return world


def without_the_guards_clock(monkeypatch) -> None:
    for limit in ("SECONDS", "LONGEST", "WAITS", "SEARCH"):
        monkeypatch.setattr(hook_guard, limit, 60.0)


def guard(capsys, command: str, cwd: Path | str, transcript: str | None) -> tuple[int, str]:
    """Run `erudition hook git-guard` in-process; (exit code, stderr)."""
    payload: dict = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    if transcript:
        payload["transcript_path"] = transcript
    code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload))
    return code, capsys.readouterr().err
