"""A temp vault, home and code folder for the `erudition access` and `erudition
zone` tests (v6 ticket 05), and a runner that calls the CLI as a subprocess
with no terminal on stdin."""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT_FIXTURES = Path(__file__).resolve().parent / "fixtures"
TODAY = dt.date.today()
OLD = TODAY - dt.timedelta(days=40)
HOST = "testbox"

MANIFEST = """\
# Machine manifest: this comment stays.
[notes]
interface = "System/note-interface.toml"   # so does this one

[hosts.testbox]
projects_root = '{code}'

[automation]
deny_terms = ["Exampleco"]

[access]
schema = 2

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [
  {{ zone = "professional/tundra", allow = ["read", "write", "log"] }},
  {{ zone = "shared/reference", allow = ["read"] }},
  {{ zone = "shared/kestrel", allow = ["read", "write", "log"] }},
]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]

[zones."shared/kestrel"]
notes = ["01-Projects/Kestrel"]
repos = ["Kestrel"]
"""

WITHOUT_KESTREL = """\
# Machine manifest: this comment stays.
[notes]
interface = "System/note-interface.toml"

[hosts.testbox]
projects_root = '{code}'

[automation]
deny_terms = ["Exampleco"]

[access]
schema = 2

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [
  {{ zone = "professional/tundra", allow = ["read", "write", "log"] }},
  {{ zone = "shared/reference", allow = ["read"] }},
]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]
"""

INTERFACE = """\
[folders]
projects = "01-Projects"
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"
"""


def project(title: str, body: str, touched_by: str = "") -> str:
    stamp = f"touched_by: {touched_by}\n" if touched_by else ""
    return f"---\ntype: project\n{stamp}---\n\n# {title}\n\n{body}\n"


FILES = {
    "System/note-interface.toml": INTERFACE,
    "Templates/Daily.md": "---\ntype: daily\n---\n\n## Log\n",
    "Templates/Project.md": "---\ntype: project\nstatus: building\n---\n\n# {{title}}\n",
    "Memory/writing.md": "Write plainly.\n",
    "Memory/user_profile.md": "Private profile.\n",
    "01-Projects/Tundra/Tundra.md": project("Tundra", "Agency work.", "[personal, tundra]"),
    "01-Projects/Tundra/Amber/Amber.md": project("Amber", "Client app."),
    "00-Inbox/Tundra/.gitkeep": "",
    "01-Projects/Kestrel/Kestrel.md": project("Kestrel", "A spaced-repetition study app."),
    "01-Projects/Kestrel/decks.md": "---\ntype: resource\ntouched_by: [tundra]\n---\n\n# Decks\n\nDeck format.\n",
    "01-Projects/Orion/Orion.md": project("Orion", "Local assistant."),
    "02-Areas/Fitness/Fitness.md": "---\ntype: area\n---\n\n# Fitness\n\nRunning plan.\n",
    f"Daily/{OLD.isoformat()}.md": (
        "---\ntype: daily\n---\n\n## Log\n- [[Tundra]] kickoff (manual)\n- [[Fitness]] ran 5k (manual)\n"
    ),
    f"Daily/{TODAY.isoformat()}.md": (
        "---\ntype: daily\n---\n\n## Log\n"
        "- [[Amber]] fixed deploy (manual, tundra)\n"
        "- [[Fitness]] swam (manual)\n"
        "- [[Kestrel]] added a deck (auto:session, tundra)\n"
        "\n## Log (pending)\n"
        "- [[Amber]] draft release notes (auto:session, tundra) ^abcd1234\n"
    ),
}

TAGGED = [
    "- [[Amber]] fixed deploy (manual, tundra)",
    "- [[Kestrel]] added a deck (auto:session, tundra)",
    "- [[Amber]] draft release notes (auto:session, tundra) ^abcd1234",
]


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


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", check=True)
    return result.stdout


def make_repo(repo: Path, files: dict[str, str], message: str = "first commit") -> None:
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "dev@example.invalid")
    git(repo, "config", "user.name", "Dev")
    git(repo, "config", "commit.gpgsign", "false")
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


def build(tmp: Path, manifest: str = MANIFEST, files: dict[str, str] | None = None) -> World:
    world = World(tmp / "vault", tmp / "home", tmp / "Code")
    world.home.mkdir(parents=True)
    for rel, text in {**FILES, **(files or {})}.items():
        path = world.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    world.manifest.write_text(manifest.format(code=world.code.as_posix()), encoding="utf-8")
    make_repo(world.code / "Kestrel", {"README.md": "# Kestrel\n\nA spaced-repetition study app.\n"})
    (world.code / "Orion").mkdir(parents=True)
    return world


def env(world: World, **extra: str) -> dict[str, str]:
    out = {k: v for k, v in os.environ.items() if not k.startswith(("ERUDITION_", "CLAUDE_"))}
    out.update(HOME=str(world.home), USERPROFILE=str(world.home), PYTHONIOENCODING="utf-8", ERUDITION_HOST=HOST)
    out.update(extra)
    return out


def cli(world: World, *args: str, **extra_env: str) -> subprocess.CompletedProcess:
    """`erudition <args> --vault <vault>` with stdin closed: no terminal."""
    return subprocess.run(
        [sys.executable, "-m", "erudition", *args, "--vault", str(world.vault)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", env=env(world, **extra_env),
        timeout=120,
    )


def tree(folder: Path) -> dict[str, str]:
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*")) if p.is_file()
    }
