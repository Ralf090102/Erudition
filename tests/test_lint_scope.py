"""`erudition lint` as a work account, and the lint at its Stop (v21/22).

`acme` may read its project, its resources, its pictures, a part of a shared
project and one memory. Everything else in the vault is the personal
account's. Two vaults that differ only in that rest are twins: what `acme` is
told of them must be the same, byte for byte."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import hashlib
import json
import os
import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

import own_temp
import pace
import pytest
import ui_world
from conftest import approve
from test_lint import TERMS_FILE, _made_up, hold

from erudition import access, cli, denyrules, home, hook_stop, hooks, lint
from erudition.config import from_machine
from erudition.vault import Vault

INTERFACE = """\
[folders]
projects = "01-Projects"
daily = "Daily/{yyyy}-{mm}-{dd}.md"

[locations]
"01-Projects/*/{folder}.md" = "project"
"03-Resources/**/*.md" = "resource"

[types.project]
required = ["type", "status"]
enums = { status = ["building", "done"] }
sections = ["Why", "Objectives", "Links"]

[types.resource]
required = ["type"]

[types.daily]
required = ["type"]

[tiers.project]
ideal = 1
caution = 2
action = 3

[exempt]
paths = ["00-Inbox/", "Templates/", "Memory/"]

[log]
sources = ["manual", "auto:session@*"]

[memory]
types = ["user", "feedback"]
"""

MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[bootstrap]
skills_dir = "System/skills"
claude_md_import = "System/CLAUDE.md"

[hosts.box]
projects_root = '{code}'

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
claude_md = "Templates/CLAUDE.acme.md"
grants = [
  {{ zone = "professional/acme", allow = ["read", "write", "log"] }},
  {{ zone = "shared/reference", allow = ["read"] }},
]
deny = ["01-Projects/Acme/Secret"]

[zones."professional/acme"]
notes = ["01-Projects/Acme", "03-Resources/Acme", "Attachments/Acme", "01-Projects/Shared/part"]
repos = ["Acme-App"]

[zones."shared/reference"]
notes = ["Memory/writing.md", "Memory/threads.md", "Templates"]
"""

CLIENT, OTHERS_CLIENT = _made_up(), _made_up()
"""A client of `acme`'s, which its config folder names in every world, and
one of another account's."""

RULE = "Never plan alone."
"""A line of a skill that names no check."""

SETUP = ("System/machines.toml", "System/access.lock", "System/note-interface.toml")


@dataclasses.dataclass
class World:
    root: Path

    @property
    def vault(self) -> Path:
        return self.root / "vault"

    @property
    def home(self) -> Path:
        return self.root / "home"

    def view(self) -> access.AccountView:
        lock = access.load_lock(self.vault)
        assert isinstance(lock, access.AccessTable)
        return access.AccountView("acme", lock, self.vault)


def _write(path: Path, content: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    os.utime(path, (1_790_000_000, 1_790_000_000))
    return path


def build(root: Path, files: dict[str, str | bytes], manifest: str = MANIFEST, interface: str = INTERFACE,
          code: dict[str, str] | None = None, home: dict[str, str | bytes] | None = None) -> World:
    """A machine set up for one vault, whose access is approved."""
    world = World(root.resolve())
    for rel, content in files.items():
        _write(world.vault / rel, content)
    for rel, text in (code or {}).items():
        _write(world.root / "code" / rel, text)
    _write(world.vault / "System/note-interface.toml", interface)
    _write(world.vault / "System/machines.toml", manifest.format(code=(world.root / "code").as_posix()))
    _write(world.home / ".config/erudition/erudition.toml", f"vault_path = '{world.vault}'\n")
    for rel, content in ({f".claude-acme/{TERMS_FILE}": f"{CLIENT}\n"} | (home or {})).items():
        _write(world.home / rel, content)
    (world.root / "shell").mkdir(parents=True, exist_ok=True)
    approve(world.vault)
    return world


@pytest.fixture
def new_world(tmp_path, monkeypatch) -> Callable[..., World]:
    for name in [*os.environ]:
        if name.startswith(("ERUDITION_", "CLAUDE_")) or name == "ERU_AUTOMATION":
            monkeypatch.delenv(name)
    assert own_temp.holds(Path.home())
    return lambda name, *args, **kwargs: build(tmp_path / name, *args, **kwargs)


def _at(world: World, monkeypatch, account: str | None = "acme") -> None:
    """A shell on the world's machine, as the account or the personal one."""
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(world.home))
    monkeypatch.setenv("ERUDITION_HOST", "box")
    if account:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.home / f".claude-{account}"))
    else:
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.chdir(world.root / "shell")


def command(capsys, *argv: str) -> tuple[object, str, str]:
    """`erudition lint …`: its exit code, and what it said on both streams."""
    capsys.readouterr()
    with pytest.raises(SystemExit) as end:
        cli.main(["lint", *argv])
    said = capsys.readouterr()
    return end.value.code, said.out, said.err


def stop(capsys) -> tuple[str, str]:
    """A Stop of the account's session: the message, and what stderr got but
    for the line that counts the deny rules it wrote in the config folder."""
    capsys.readouterr()
    assert hooks.run_hook_cli(["hook", "stop", "--scope", "acme"], stdin_text="{}") == 0
    said = capsys.readouterr()
    return json.loads(said.out).get("systemMessage", ""), re.sub(r"^deny rules: .*\n", "", said.err, flags=re.MULTILINE)


def kept_at_stop(world: World) -> list[str]:
    state = lint.read_state(world.vault, "lint-acme")
    assert state is not None
    return [str(lint.Finding(**finding)) for finding in state["findings"]]


# --- what it finds ----------------------------------------------------------------------

ITEMS = "\n".join(f"- [ ] item {n}" for n in range(6))
FAULTY: dict[str, str | bytes] = {
    "01-Projects/Acme/Acme.md": f"""\
---
type: project
status: dreaming
repo: Acme-App
touched_by: [acme, tundra, Acme Corp, foreign]
---

## Objectives
### Now
{ITEMS}

## Links
[[Plan]], [[Diary]], [[Nowhere]], ![[gone.png]] and [[Diary|again]]
### Inputs
- always: [[Plan#Costs]], `README.md`, `gone.md`
- sometimes: [[Plan]]
""",
    "01-Projects/Acme/Plan.md": "# Plan\n",
    "01-Projects/Acme/more/Plan.md": "# Another\n",
    "01-Projects/Acme/Secret/Secret.md": "[[Nowhere]]\n",
    "01-Projects/Acme/week.md": """\
---
type: daily
---

## Log
- [[Plan]] agreed (manual, acme)
- [[Plan]] seen by another (manual, tundra)
- [[Plan]] said at home (manual, personal)
- [[Plan]] learnt (manual, skills)
- [[Plan]] agreed again
- plain (manual)

## Log (pending)
- [[Plan]] drafted (manual)
""",
    "03-Resources/Acme/Tips.md": "---\ntype: resource\n---\n",
    "03-Resources/Acme/Untyped.md": "# Untyped\n",
    "Attachments/Acme/unused.png": b"\x89PNG",
    "Attachments/Acme/notes.pdf": b"%PDF",
    "Memory/writing.md": "Write plainly.\n",
    "Memory/threads.md": "\n".join(f"- thread {n}" for n in range(6)),
    "05-Self/Diary.md": "[[Nowhere]] and [[Plan]]\n",
    "01-Projects/Shared/part/notes.md": "x\n",
    "01-Projects/Side/side.md": "[[Nowhere]]\n",
}
FAULTY_CODE = {"Acme-App/README.md": "# App\n"}

READ_ONLY = """\
warn Memory/threads.md: L11 6 lines; keep open threads to 5
warn Memory/writing.md: L10 memory type is None; expected one of user, feedback
warn Memory/writing.md: L10 no rule carries a (stated YYYY-MM-DD) or (adopted YYYY-MM-DD) tag
"""
FOUND = """\
error 01-Projects/Acme/Acme.md: L1 status is 'dreaming'; expected one of building, done
warn 01-Projects/Acme/Acme.md: L12 ### Now has 6 open items (keep it to about 5)
error 01-Projects/Acme/Acme.md: L15 touched_by names 'Acme Corp', an account the manifest doesn't declare
error 01-Projects/Acme/Acme.md: L15 touched_by names 'foreign', an account the manifest doesn't declare
warn 01-Projects/Acme/Acme.md: L16 [[Plan#Costs]]: the note has no such heading
warn 01-Projects/Acme/Acme.md: L16 `gone.md` names no file in the repo
warn 01-Projects/Acme/Acme.md: L16 an input starts with `always:` or `when <words>:`: sometimes: [[Plan]]
warn 01-Projects/Acme/Acme.md: L2 missing section(s): Why
info 01-Projects/Acme/Acme.md: L7 embed [[gone.png]] can't be checked from this account
info 01-Projects/Acme/Acme.md: L7 link [[Diary]] can't be checked from this account
info 01-Projects/Acme/Acme.md: L7 link [[Nowhere]] can't be checked from this account
error 01-Projects/Acme/Plan.md: L6 shares its name with 01-Projects/Acme/more/Plan.md
error 01-Projects/Acme/more/Plan.md: L6 shares its name with 01-Projects/Acme/Plan.md
warn 01-Projects/Acme/week.md: L14 pending line list_pending can't see (no draft's ^id): - [[Plan]] drafted (manual)
error 01-Projects/Acme/week.md: L15 Log tag names 'personal', an account the manifest doesn't declare: - [[Plan]] said at home (manual, personal)
error 01-Projects/Acme/week.md: L15 Log tag names 'skills', an account the manifest doesn't declare: - [[Plan]] learnt (manual, skills)
warn 01-Projects/Acme/week.md: L4 Log line doesn't start with '- [[': - plain (manual)
warn 01-Projects/Acme/week.md: L5 Log line has no source tag: - [[Plan]] agreed again
warn 03-Resources/Acme/Untyped.md: L1 no type; this location holds 'resource' notes
warn Attachments/Acme/notes.pdf: L9 not an image; Attachments/ holds images only
"""


def test_the_command_finds_what_the_account_may_see(new_world, monkeypatch, capsys):
    _at(new_world("box", FAULTY, code=FAULTY_CODE), monkeypatch)
    assert command(capsys) == (1, FOUND + READ_ONLY + "as acme: 9 notes\n7 errors, 13 warnings, 3 info\n", "")


def test_a_size_is_found_and_a_note_with_no_error_ends_well(new_world, monkeypatch, capsys):
    note = "---\ntype: project\nstatus: done\n---\n## Why\n## Objectives\n## Links\n[[Nowhere]]\n"
    _at(new_world("box", {"01-Projects/Acme/Acme.md": note + "x" * 2048}), monkeypatch)
    assert command(capsys) == (0, """\
warn 01-Projects/Acme/Acme.md: L3 2.1 KB is past the project caution size (2 KB)
info 01-Projects/Acme/Acme.md: L7 link [[Nowhere]] can't be checked from this account
as acme: 1 note
0 errors, 1 warning, 1 info
""", "")


def test_a_project_folder_without_its_note_is_one_whose_note_would_be_the_accounts(new_world, monkeypatch, capsys):
    """`Shared` may hold a note that isn't `acme`'s to see, so nothing is said of it."""
    _at(new_world("box", {"01-Projects/Acme/a.md": "x\n", "01-Projects/Shared/part/b.md": "x\n"}), monkeypatch)
    assert command(capsys) == (0, """\
warn 01-Projects/Acme/: L13 project folder has no Acme.md this account can read
as acme: 2 notes
0 errors, 1 warning
""", "")


def test_the_personal_account_gets_the_same_with_scope(new_world, monkeypatch, capsys):
    world = new_world("box", FAULTY, code=FAULTY_CODE)
    _at(world, monkeypatch)
    own = command(capsys, "01-Projects/Acme", "05-Self/Diary.md")
    _at(world, monkeypatch, account=None)
    assert command(capsys, "--scope", "acme", "01-Projects/Acme", "05-Self/Diary.md") == own
    assert "as acme: 4 notes" in own[1]


def test_a_stop_finds_what_the_command_finds(new_world, monkeypatch, capsys):
    """Of the files the account may write: a Stop watches no others."""
    world = new_world("box", {rel: "x\n" if rel.endswith(".md") else text for rel, text in FAULTY.items()}, code=FAULTY_CODE)
    _at(world, monkeypatch)
    assert stop(capsys) == ("", "")
    for rel, text in FAULTY.items():
        os.utime(_write(world.vault / rel, text), (1_790_000_060, 1_790_000_060))
    message, err = stop(capsys)
    said = command(capsys)[1]
    assert said.startswith(FOUND)
    assert "".join(f"{line}\n" for line in kept_at_stop(world)) == FOUND
    new = [line for line in FOUND.splitlines() if not any(old in line for old in ("notes.pdf", "Untyped", ": L6 "))]
    assert (message.splitlines(), err) == (["Lint: 16 new findings (erudition lint)", *new[:5], "+11 more"], "")
    state = lint.read_state(world.vault, "lint-acme")
    assert state is not None and (state["errors"], state["warnings"]) == (7, 10)


# --- twins ------------------------------------------------------------------------------

SEEN: dict[str, str | bytes] = {
    "01-Projects/Acme/Acme.md": """\
---
type: project
status: building
touched_by: [acme, tundra]
---

## Why
## Objectives
## Links
[[Target]], [[Plan]], [[05-Self/Target]] and ![[Hidden.png]]
### Inputs
- always: [[Kept#Part]], [[Plan#Part]]
""",
    "01-Projects/Acme/Plan.md": "# Plan\n",
    "01-Projects/Acme/tool.md": """\
---
type: project
status: done
repo: Side-Tool
---

## Why
## Objectives
## Links
### Inputs
- always: `gone.md`, `README.md#Nope`
""",
    "01-Projects/Acme/week.md": "---\ntype: daily\n---\n## Log\n- [[Plan]] seen by another (manual, tundra)\n- no link\n",
    "01-Projects/Shared/part/notes.md": f"{CLIENT.upper()} and {OTHERS_CLIENT}\n",
    "03-Resources/Acme/Tips.md": "---\ntype: resource\n---\n",
    "Attachments/Acme/shot.png": b"\x89PNG",
    "Memory/writing.md": "Write plainly.\n",
    "System/skills/plan/SKILL.md": f"{RULE}\n",
}
"""What both twins hold and `acme` may read. A note it can't see could settle
each link, name, picture and heading here."""

TWIN = MANIFEST.replace('"Memory/threads.md", ', "").replace('"Templates"', '"Templates", "System/skills/plan"')
WITH_TUNDRA = TWIN + """
[accounts.tundra]
config_dir = "~/.claude-tundra"
grants = [{{ zone = "professional/tundra", allow = ["read"] }}]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra"]
"""
A_PROJECT = "---\ntype: project\nstatus: done\n---\n## Why\n## Objectives\n{}\n## Links\n"


@dataclasses.dataclass(frozen=True)
class Hidden:
    """What only one of the twins has, or has otherwise than the other."""

    files: dict[str, str | bytes] = dataclasses.field(default_factory=dict)
    instead: dict[str, str | bytes] = dataclasses.field(default_factory=dict)
    code: dict[str, str] = dataclasses.field(default_factory=dict)
    manifest: str = TWIN
    interface: str = INTERFACE
    home: dict[str, str | bytes] = dataclasses.field(default_factory=dict)


HIDDEN = {
    "L1": Hidden({"01-Projects/Home/Home.md": A_PROJECT.format("").replace("status: done", "status: resting")}),
    "L2": Hidden({"01-Projects/Home/Home.md": A_PROJECT.format("").replace("## Why\n", "")}),
    "L3": Hidden({"01-Projects/Home/Home.md": A_PROJECT.format("x" * 4000)}),
    "L4": Hidden({"Daily/2026-12-05.md": "## Log\n- no link (manual)\n"}),
    "L5": Hidden({"Daily/2026-12-05.md": "## Log\n- [[Plan]] no source\n"}),
    "L6": Hidden({"05-Self/Plan.md": "# Mine\n"}),
    "L7": Hidden({"05-Self/Target.md": "x\n", "05-Self/Hidden.png": b"\x89PNG"}),
    "L8": Hidden({"05-Self/Diary.md": "[[Tips]]\n"}),
    "L9": Hidden({"05-Self/Diary.md": "![[shot.png]]\n"}),
    "L10": Hidden({"Memory/mine.md": "I like tea.\n"}),
    "L11": Hidden({"Memory/threads.md": "\n".join(f"- thread {n}" for n in range(6))}),
    "L12": Hidden({"01-Projects/Home/Home.md": A_PROJECT.format(f"### Now\n{ITEMS}")}),
    "L13": Hidden({"01-Projects/Shared/Shared.md": A_PROJECT.format("")}),
    "L14": Hidden({"Daily/2026-12-05.md": "## Log (pending)\n- [[Plan]] no id (manual)\n"}),
    "L15": Hidden(manifest=WITH_TUNDRA),
    "L16": Hidden({"05-Self/Kept.md": "# Other\n", "00-First/Plan.md": "## Part\n"}, code={"Side-Tool/README.md": "# Mine\n"}),
    "L17": Hidden({"05-Self/Called.md": f"{CLIENT}\n", f"01-Projects/{CLIENT}/{CLIENT}.md": A_PROJECT.format("")}, manifest=WITH_TUNDRA,
                  home={f".claude-tundra/{TERMS_FILE}": f"{OTHERS_CLIENT}\nPlan\n", f".claude/{TERMS_FILE}": "Part\n"}),
    "L18": Hidden({"System/skills/home/SKILL.md": f"{RULE}\n\nAlways ask at home.\n", "System/CLAUDE.md": "You must rest.\n",
                   lint.RULES_BASELINE: json.dumps({"version": 1, "accepted": [hashlib.sha256(RULE.encode()).hexdigest()[:16]]})}),
}
"""For each rule what it would tell of, if it looked at the whole vault."""

def a_repo(name: str, origin: str) -> dict[str, str]:
    """A checkout that git takes for one, with a README."""
    return {f"{name}/.git/HEAD": "ref: refs/heads/main\n", f"{name}/.git/objects/.keep": "", f"{name}/.git/refs/.keep": "",
            f"{name}/.git/config": f'[core]\n\trepositoryformatversion = 0\n[remote "origin"]\n\turl = {origin}\n',
            f"{name}/README.md": "# Mine\n"}


NOBODYS = "https://example.com/nobody/tool.git"

MORE = {
    "a repo of nobody's": Hidden(code=a_repo("Side-Tool", NOBODYS)),
    "a name that reads like the account's": Hidden(
        {" Templates/Diary.md": "[[Nowhere]]\n"} | ({} if sys.platform == "win32" else {"Templates\\Mine.md": "[[Nowhere]]\n"})),
    "a heading": Hidden({"05-Self/Kept.md": "## Part\n"}, instead={"05-Self/Kept.md": "# Other\n"}),
    "a folder alone": Hidden({"01-Projects/Home/x.png": b"\x89PNG"}),
    "a denied folder in its own zone": Hidden({"01-Projects/Acme/Secret/Target.md": "[[Tips]] ![[shot.png]]\n",
                                               "01-Projects/Acme/Secret/Plan.md": "x\n"}),
    "the setup": Hidden(manifest=WITH_TUNDRA.replace('repos = ["Acme-App"]', 'repos = ["Acme-App"]\nlabel = "Acme"'),
                        interface=INTERFACE.replace("[exempt]\npaths = [", '[exempt]\npaths = ["05-Self/", ').replace(
                            "[locations]\n", '[locations]\n"05-Self/**/*.md" = "resource"\n')),
    "all at once": Hidden({rel: text for hidden in HIDDEN.values() for rel, text in hidden.files.items()},
                          code=HIDDEN["L16"].code, manifest=WITH_TUNDRA, home=HIDDEN["L17"].home),
}
MORE["a broken list of rules"] = Hidden({lint.RULES_BASELINE: "<<<<<<< a\n"})
MORE["the folder a zone lies in"] = Hidden({"01-Projects/Shared/other/Target.md": "[[Tips]]\n", "01-Projects/loose.md": "x\n",
                                            "loose.md": "![[shot.png]]\n"})


def told(world: World, monkeypatch, capsys) -> dict[str, object]:
    """All that `acme` is told: the command on everything, on paths, and two
    Stops with a change of its own between them, what they keep included."""
    _at(world, monkeypatch)
    said: dict[str, object] = {"all": command(capsys), "paths": command(
        capsys, "01-Projects", "05-Self/Target.md", "05-Self", "03-Resources/Acme/Tips.md", "01-Projects/Home/Home.md",
        str(world.vault / "Memory"), "Daily/2026-12-05.md", "loose.md", "01-Projects/Acme/Secret").__repr__().replace(str(world.root), "")}
    said["first stop"] = stop(capsys)
    for rel in ("01-Projects/Acme/Acme.md", "01-Projects/Acme/week.md"):
        path = world.vault / rel
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("[[Target]]", "[[Diary]], [[Target]]") + "- more\n", encoding="utf-8")
        os.utime(path, (1_790_000_060, 1_790_000_060))
    said["second stop"], said["kept"] = stop(capsys), (world.vault / ".erudition/lint-acme.json").read_text(encoding="utf-8")
    assert str(said["all"]).count("as acme: 8 notes") == 1 and "Lint: " in str(said["second stop"]), said
    return said


@pytest.fixture
def twins(new_world) -> Callable[[Hidden], tuple[World, World]]:
    def make(hidden: Hidden) -> tuple[World, World]:
        return (new_world("with", SEEN | hidden.files, hidden.manifest, hidden.interface, hidden.code, hidden.home),
                new_world("without", SEEN | hidden.instead, TWIN))

    return make


@pytest.mark.parametrize("what", [*HIDDEN, *MORE])
def test_twins_are_told_the_same(twins, monkeypatch, capsys, what):
    one, other = twins((HIDDEN | MORE)[what])
    assert told(one, monkeypatch, capsys) == told(other, monkeypatch, capsys)


def _reads_it_all(monkeypatch, world: World, rule: str) -> None:
    """Lint with one rule that looks at the vault as the personal account's
    run does, and the others as they are."""
    with monkeypatch.context() as patch:
        _at(world, patch, account=None)
        declared = Vault(world.vault)
        assert declared.interface is not None
        whole = lint.lint_vault(world.vault, declared.interface, lint.Reach.of(declared))
    honest = lint.lint_seen

    def broken(seen: lint.Seen) -> list[lint.Finding]:
        found = [f for f in honest(seen) if f.rule != rule] + [f for f in whole if f.rule == rule]
        return sorted(found, key=lambda f: (f.path, f.rule, f.message))

    monkeypatch.setattr(lint, "lint_seen", broken)


@pytest.mark.parametrize("rule", HIDDEN)
def test_a_rule_that_reads_the_whole_vault_tells_the_twins_apart(twins, monkeypatch, capsys, rule):
    said = []
    for world in twins(HIDDEN[rule]):
        with monkeypatch.context() as patch:
            _reads_it_all(patch, world, rule)
            _at(world, patch)
            said.append(command(capsys))
    assert said[0] != said[1]


def test_every_rule_has_twins():
    """A rule that is new gets its row in `HIDDEN` with it."""
    documented = re.findall(r"^\| (L\d+) ", lint.__doc__ or "", re.MULTILINE)
    in_code = set(re.findall(r'"(L\d+)"', Path(lint.__file__).read_text(encoding="utf-8")))
    assert list(HIDDEN) == documented and set(documented) == in_code


# --- what the version before left -----------------------------------------------------------


def _as_the_version_before_left_it(world: World, *namesakes: str) -> None:
    """The account's lint state in the shape, and with the finding, of the
    versions that linted the whole vault at its Stop."""
    said = [{"level": "error", "path": "01-Projects/Acme/Plan.md", "rule": "L6", "message": f"shares its name with {name}", "ident": ""}
            for name in namesakes]
    mtimes = {rel: 1_790_000_000.0 for rel in SEEN if not rel.startswith("Memory/")}
    _write(world.vault / ".erudition/lint-acme.json",
           json.dumps({"version": 1, "errors": len(said), "warnings": 0, "findings": said, "mtimes": mtimes}))


def health(world: World) -> object:
    """What the page's Health says of the account's lint, but for when it ran."""
    noon = dt.datetime(2026, 12, 24, 12, tzinfo=dt.timezone.utc)
    counted = home.build(from_machine(), noon, home.SeenStore(world.vault, "acme"), world.view())["health"]["lint"]
    return counted and {name: said for name, said in counted.items() if name != "checked_at"}


@pytest.mark.parametrize("changes", [(False, True), (True, True)])
def test_what_the_version_before_kept_is_not_read(new_world, monkeypatch, capsys, changes):
    """It holds what hidden notes decided. The next Stop replaces it, whether
    or not anything changed."""
    said = []
    twins = [(new_world(name, SEEN | {rel: "x\n" for rel in namesakes}, TWIN), namesakes)
             for name, namesakes in (("with", ["05-Self/Plan.md"]), ("without", []))]
    for world, namesakes in twins:
        _as_the_version_before_left_it(world, *namesakes)
        _at(world, monkeypatch)
        told = [health(world)]
        for step, is_changed in enumerate(changes):
            if is_changed:
                note = _write(world.vault / "01-Projects/Acme/Plan.md", f"# Plan\n[[Gone{step}]]\n")
                os.utime(note, (1_790_000_060 + step, 1_790_000_060 + step))
            told += [stop(capsys)[0], health(world), kept_at_stop(world)]
        said.append(told)
    assert said[0] == said[1]
    assert said[0][:2] == [None, ""] and "link [[Gone1]] can't be checked" in str(said[0][4])


# --- what the code can reach --------------------------------------------------------------

_opened: list[str] | None = None


def _note_what_is_opened(event: str, args: tuple[object, ...]) -> None:
    if _opened is not None and event in ("open", "os.listdir", "os.scandir") and isinstance(args[0], (str, os.PathLike)):
        _opened.append(os.path.realpath(args[0]))


@pytest.fixture(scope="module")
def audited() -> None:
    sys.addaudithook(_note_what_is_opened)


def opened_in(world: World, run: Callable[[], object]) -> set[str]:
    """The vault-relative path of every file that `run` opens and every
    folder it lists, whoever's code does it."""
    global _opened
    _opened = []
    try:
        run()
    finally:
        paths, _opened = _opened, None
    vault = os.path.realpath(world.vault)
    return {Path(path).relative_to(vault).as_posix() for path in paths if access.inside(Path(path), Path(vault))}


def _not_the_accounts(world: World, paths: set[str]) -> list[str]:
    """Those that are neither for the account to read, nor a folder on the
    way there, nor what the vault is set up with."""
    view = world.view()
    return sorted(rel for rel in paths - {*SETUP} if not rel.startswith(".erudition")
                  and view.covers_folder("" if rel == "." else rel) == "outside")


def test_no_hidden_file_is_opened_and_no_hidden_folder_listed(twins, monkeypatch, capsys, audited):
    """Whatever a rule does with what it is given, a new one too. A folder
    the manifest maps to a project is judged without the notes as well. The
    deny rules, which a Stop writes in the account's config folder, name what
    is hidden and are no part of the lint."""
    mapped = dataclasses.replace(MORE["all at once"], manifest=WITH_TUNDRA + '\n[automation.projects]\nSide-Tool = "Home"\n',
                                 code=a_repo("Side-Tool", NOBODYS))
    world, _ = twins(mapped)
    _at(world, monkeypatch)
    monkeypatch.setattr(hook_stop, "refresh_deny_rules", lambda *args: None)
    assert denyrules.origin_of(world.root / "code/Side-Tool") == NOBODYS
    for run in (lambda: command(capsys), lambda: stop(capsys)):
        opened = opened_in(world, run)
        assert {"01-Projects/Acme/Acme.md", "Memory/writing.md", *SETUP} <= opened
        assert _not_the_accounts(world, opened) == []
    assert _not_the_accounts(world, opened_in(world, lambda: lint.scan_vault(world.vault))) != []


def test_a_stop_does_not_look_when_only_something_hidden_changed(twins, monkeypatch, capsys):
    """Nor does it keep the time of a file it can't see."""
    world, _ = twins(MORE["all at once"])
    _at(world, monkeypatch)
    stop(capsys)
    kept = json.loads((world.vault / ".erudition/lint-acme.json").read_text(encoding="utf-8"))
    assert _not_the_accounts(world, {*kept["mtimes"]}) == [] and "01-Projects/Acme/Acme.md" in kept["mtimes"]
    _write(world.vault / "01-Projects/Acme/Secret/New.md", "x\n")
    os.utime(world.vault / "05-Self/Target.md", (1_790_000_060, 1_790_000_060))
    monkeypatch.setattr(lint, "lint_seen", lambda seen: pytest.fail("it linted"))
    assert stop(capsys) == ("", "")


def test_a_rule_is_handed_nothing_that_leads_to_what_is_hidden(new_world):
    """Neither the vault's folder, to look for itself, nor the name of
    another account, a hidden note or a hidden folder."""
    hidden = MORE["all at once"]
    seen = {rel: text for rel, text in SEEN.items() if rel in ("01-Projects/Acme/Plan.md", "03-Resources/Acme/Tips.md")}
    world = new_world("box", seen | hidden.files, hidden.manifest)
    declared = Vault(world.vault)
    assert declared.interface is not None
    for view, is_told in ((world.view(), False), (None, True)):
        given = repr(lint.Seen.of(world.vault, declared.interface, lint.Reach.of(declared, view))).replace("\\\\", "/")
        assert "03-Resources/Acme/Tips.md" in given
        for name in (world.vault.as_posix(), "tundra", "05-Self", "01-Projects/Home", "Diary"):
            assert (name in given) == is_told, name


def test_the_run_takes_no_longer_for_what_is_hidden(new_world):
    """300 long notes that `acme` can't see cost it nothing it could measure."""
    long = "- [[Plan]] and ![](a.png) said again\n" * 400
    hidden = {f"{folder}/{n}.md": long for n in range(100) for folder in ("05-Self", "01-Projects/Acme/Secret", "01-Projects/Home")}
    taken = []
    for world in (new_world("without", SEEN), new_world("with", SEEN | hidden)):
        declared, view = Vault(world.vault), world.view()
        assert declared.interface is not None
        reach, interface = lint.Reach.of(declared, view), declared.interface
        taken.append(pace.seconds(partial(lint.lint_vault, world.vault, interface, reach)))
    assert taken[1] < 2 * taken[0]


# --- a note that can't be read ----------------------------------------------------------------


def test_a_held_note_is_told_of_to_whoever_may_see_it(new_world, monkeypatch, capsys):
    """`hold` stands in for another program that has the files open on Windows."""
    world = new_world("box", SEEN | {"05-Self/Diary.md": "x\n", "01-Projects/Acme/Secret/Mine.md": "x\n"}, TWIN)
    _at(world, monkeypatch)
    free = command(capsys, "01-Projects/Acme/Plan.md")
    hold(monkeypatch, "Diary.md", "Mine.md")
    assert command(capsys, "01-Projects/Acme/Plan.md") == free == (0, "as acme: 1 note\n0 errors, 0 warnings\n", "")
    hold(monkeypatch, "Diary.md", "Mine.md", "Acme.md", "Tips.md")
    code, out, err = command(capsys)
    assert (code, err) == (1, "") and out.splitlines()[:2] == [
        "01-Projects/Acme/Acme.md: couldn't be read", "03-Resources/Acme/Tips.md: couldn't be read"]
    assert out.count("couldn't be read") == 2 and "L13" not in out and "\nas acme: 6 notes\n" in out
    assert command(capsys, "01-Projects/Acme/Acme.md") == (
        1, "01-Projects/Acme/Acme.md: couldn't be read\nas acme: 0 notes\n0 errors, 0 warnings\n", "")


# --- the paths it is given ------------------------------------------------------------------


def _link(path: Path, target: Path) -> None:
    """`path` leads to `target`: by a junction for a folder on Windows, where
    a link to a file raises OSError for most accounts."""
    if target.is_dir():
        ui_world.link(path, target)
    else:
        path.symlink_to(target)


@pytest.fixture
def linked(new_world, monkeypatch) -> World:
    """`acme`'s shell on a machine whose vault has links in every direction.
    A link to a file that can't be made is a name with nothing behind it."""
    world = new_world("box", SEEN | {
        "05-Self/Target.md": "x\n", "05-Self/Caf\u00e9.md": "x\n", "01-Projects/Acme/Secret/Secret.md": "x\n",
        "01-Projects/Acme/Caf\u00e9.md": "x\n", "01-Projects/Acme/more/deep.md": "x\n"}, TWIN)
    _write(world.root / "outside.md", "x\n")
    _at(world, monkeypatch)
    for link, target in {"vault/01-Projects/Acme/out.md": "vault/05-Self/Target.md", "vault/01-Projects/Acme/away.md": "outside.md",
                         "vault/01-Projects/Acme/nowhere.md": "gone.md", "vault/05-Self/in.md": "vault/01-Projects/Acme/Plan.md",
                         "vault/05-Self/acme": "vault/01-Projects/Acme", "shortcut.md": "vault/01-Projects/Acme/Plan.md",
                         "vault/01-Projects/Acme/folder": "vault/05-Self", "alias": "vault"}.items():
        with contextlib.suppress(OSError):
            _link(world.root / link, world.root / target)
    return world


NOT_THE_ACCOUNTS = [
    "05-Self/Target.md", "05-Self/None.md", "05-Self", "05-None", "05-self/target.md", "05-SELF/NONE.md", "05-Self/", "System/skills/home",
    "05-Self/Caf\u00e9.md", "05-Self/Cafe\u0301.md", "05-Self/Th\u00e9.md", "05-Self/The\u0301.md",
    "{vault}/05-Self/Target.md", "{vault}/05-Self/None.md", "{root}/outside.md", "{root}/none.md", "{root}/shortcut.md", "{root}",
    "", ".", "none/..", "..", "../outside.md", "../..", "01-Projects/Acme/../../05-Self/Target.md", "01-Projects/Acme/../../05-Self/None.md",
    "01-Projects/Acme/../../../outside.md", "01-Projects/Acme/../../../none.md", "05-Self/in.md", "05-Self/acme/Plan.md", "05-Self/acme",
    "01-Projects/Acme/out.md", "01-Projects/Acme/away.md", "01-Projects/Acme/nowhere.md", "01-Projects/Acme/none.md",
    "01-Projects/Acme/folder", "01-Projects/Acme/folder/Target.md", "01-Projects/Acme/Secret", "01-Projects/Acme/Secret/Secret.md",
    "01-Projects/Acme/Secret/None.md", "01-Projects/Acme/Plan", "01-Projects/Acme/Plan.md/x", "System/machines.toml", ".erudition/lint.json",
    ".git/config", "~/none.md", "~nobody-here/none.md", "C:\\none.md", "C:05-Self\\Target.md", "\\\\server\\share\\none.md",
    "05-Self\\Target.md", "05-Self\\None.md", "05-Self/Target.md:x", "NUL", "x" * 5000,
]
ODD = {
    "05-Self/Target.md\nwarn 05-Self/Target.md: L1 no type": "05-Self/Target.md\\nwarn 05-Self/Target.md: L1 no type",
    "05-Self/None.md\r\n": "05-Self/None.md\\r\\n", "a\u2028b\x1b[2K": "a\\u2028b\\x1b[2K", "a\0b": "a\\x00b", "a\udcffb": "a\\udcffb"}


def test_a_path_that_is_not_the_accounts_gets_one_line_whatever_the_reason(linked, capsys):
    paths = [path.format(vault=linked.vault, root=linked.root) for path in NOT_THE_ACCOUNTS]
    for given, shown in ({path: path for path in paths} | ODD).items():
        assert command(capsys, given) == (
            0, f"{shown}: not a note this account can lint\nas acme: 0 notes\n0 errors, 0 warnings\n", ""), given


def longer_than_any_file_has(vault, folders: int) -> list[str]:
    return ["a/" * folders, "05-Self/" + "a/" * folders, f"{vault}/01-Projects/Acme/{'x' * 5_000}/../Plan.md"]


def as_a_path_to_nothing(given: str) -> tuple[int, str, str]:
    return 0, f"{given}: not a note this account can lint\nas acme: 0 notes\n0 errors, 0 warnings\n", ""


def test_a_path_longer_than_any_file_has_is_answered_at_once(linked, capsys):
    """And as a path to nothing is. The time is the next test's."""
    for given in longer_than_any_file_has(linked.vault, 2_500):
        assert command(capsys, given) == as_a_path_to_nothing(given)


@pytest.mark.speed
def test_a_very_long_path_is_answered_in_no_time(linked, capsys, within):
    """Each folder on the way is compared with the vault, so the time grew
    with the square of the length: 100 kB took a minute."""
    told: dict[str, tuple[int, str, str]] = {}
    paths = longer_than_any_file_has(linked.vault, 25_000)
    within.each([(given[:20], pace.seconds(lambda given=given: told.update({given: command(capsys, given)}))) for given in paths], 1)
    assert told == {given: as_a_path_to_nothing(given) for given in paths}


def test_the_line_comes_first_in_the_order_given_and_changes_no_exit_code(linked, capsys):
    _write(linked.vault / "01-Projects/Acme/bad.md", "---\ntype: project\n---\n")
    _, alone, _ = command(capsys, "01-Projects/Acme/bad.md")
    for gone in ("05-Self/Target.md", "05-Self/None.md"):
        assert command(capsys, "none.md", "01-Projects/Acme/bad.md", gone) == (
            1, f"none.md: not a note this account can lint\n{gone}: not a note this account can lint\n{alone}", "")


@pytest.mark.parametrize("where, given, notes", [
    ("shell", "01-Projects/Acme/Plan.md", 1), ("shell", "{vault}/01-Projects/Acme/Plan.md", 1), ("shell", "{vault}", 12),
    ("shell", "{root}/alias/01-Projects/Acme/Plan.md", 1), ("shell", "../vault/01-Projects/Acme", 8), ("shell", "01-Projects", 9),
    ("shell", "01-Projects\\Acme\\Plan.md", 1), ("shell", "01-Projects/Acme/more/../Plan.md", 1), ("shell", "Attachments", 0),
    ("vault", ".", 12), ("vault/01-Projects/Acme", "Plan.md", 1), ("vault/01-Projects/Acme/more", "..", 8),
    ("vault/05-Self", "../01-Projects/Acme/more/", 1), ("shell", "01-Projects/Acme/Caf\u00e9.md", 1)])
def test_a_path_names_the_accounts_notes_however_it_is_spelled(linked, monkeypatch, capsys, where, given, notes):
    _write(linked.vault / "01-Projects/Acme/a.md", "x\n")
    _write(linked.vault / "01-Projects/Acme/b.md", "x\n")
    monkeypatch.chdir(linked.root / where)
    _, out, err = command(capsys, given.format(vault=linked.vault, root=linked.root))
    assert (f"as acme: {notes} note" in out, "not a note" in out, err) == (True, False, ""), out


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="letter case and Unicode form name another file here")
@pytest.mark.parametrize("given", ["01-projects/acme/PLAN.md", "01-Projects/Acme/Cafe\u0301.md"])
def test_a_name_the_system_takes_for_the_same_file_is_the_same_note(linked, capsys, given):
    if sys.platform == "win32" and "\u0301" in given:
        pytest.skip("Windows keeps the two Unicode forms apart")
    assert "as acme: 1 note\n" in command(capsys, given)[1]


@pytest.mark.parametrize("link, target", [
    ("01-Projects/Acme/Acme.md", "05-Self/Mine.md"), ("01-Projects/Acme/Acme.md", "../outside.md"), ("01-Projects/Acme/Acme.md", "gone.md"),
    ("01-Projects/Acme/Plan.md", "05-Self/Mine.md"), ("03-Resources/Acme/Plan.md", "05-Self/Mine.md"),
    ("01-Projects/Acme/more", "05-Self")])
def test_a_link_that_leads_out_is_as_good_as_not_there(new_world, monkeypatch, capsys, link, target):
    files = {rel: text for rel, text in SEEN.items() if rel != link} | {
        "05-Self/Mine.md": "## Part\n", "05-Self/Target.md": "x\n", "01-Projects/Acme/a.md": "[[more/Target]] [[Acme]]\n"}
    twins = [new_world(name, files, TWIN) for name in ("with", "without")]
    for world in twins:
        _write(world.root / "outside.md", "x\n")
    try:
        _link(twins[0].vault / link, twins[0].vault / target)
    except OSError:
        pytest.skip("this account may not make a link to a file here")
    said = []
    for world in twins:
        _at(world, monkeypatch)
        said.append([command(capsys), command(capsys, link), stop(capsys), kept_at_stop(world)])
    assert said[0] == said[1] and "as acme: " in str(said[0])


# --- which account, which vault ---------------------------------------------------------------

NOBODY_SAYS = ("Refused: nothing says whose Claude account this is, as there is no approved lock where this machine's vault should be; "
               "if the vault was moved, leave nothing in its old place and run erudition bootstrap --vault <its new place>.\n")


def _revoke(world: World) -> None:
    manifest = TWIN[:TWIN.index("[accounts.acme]")].format(code=(world.root / "code").as_posix())
    _write(world.vault / "System/machines.toml", manifest)
    approve(world.vault)


def _spoil(world: World) -> None:
    _write(world.vault / access.LOCK_PATH, "not = [toml\n")


@pytest.mark.parametrize("end", [_revoke, _spoil, lambda world: (world.vault / access.LOCK_PATH).unlink()])
def test_an_account_the_lock_does_not_hold_is_refused(new_world, monkeypatch, capsys, end):
    world = new_world("box", SEEN, TWIN)
    end(world)
    _at(world, monkeypatch)
    skipped = "Refused: personal mode skipped: CLAUDE_CONFIG_DIR is not the personal Claude account.\n"
    for argv in ([], ["01-Projects/Acme"], ["05-Self/None.md"]):
        assert command(capsys, *argv) == (1, skipped if end is _revoke else NOBODY_SAYS, "")
    assert command(capsys, "--vault", str(world.vault)) == (1, skipped, "")
    assert command(capsys, "--scope", "acme") == (1, f"Refused: {access.NOT_APPROVED}.\n", "")


def test_an_account_lints_as_itself_and_this_machines_vault_only(new_world, monkeypatch, capsys):
    world = new_world("box", SEEN, WITH_TUNDRA)
    other = calls_acme_personal(new_world, "other", world)
    _at(world, monkeypatch)
    own = command(capsys)
    assert own[1].count("as acme: ") == 1
    assert command(capsys, "--scope", "acme") == command(capsys, "--vault", str(world.vault)) == own
    for asked in ("tundra", "nobody", "personal"):
        assert command(capsys, "--scope", asked) == (1, f"Refused: account {asked!r} skipped: this Claude account is acme.\n", "")
    for vault in (other.vault, world.root / "none", world.vault / "05-Self", world.vault / "05-None"):
        assert command(capsys, "--vault", str(vault)) == (1, "Refused: acme can lint this machine's vault only.\n", "")


def test_the_personal_account_names_the_account_and_the_vault(new_world, monkeypatch, capsys):
    world, other = new_world("box", SEEN, TWIN), new_world("other", FAULTY, code=FAULTY_CODE)
    _at(world, monkeypatch, account=None)
    assert "as acme: 8 notes" in command(capsys, "--scope", "acme")[1]
    assert "as acme: 9 notes" in command(capsys, "--scope", "acme", "--vault", str(other.vault))[1]
    assert command(capsys, "--scope", "personal") == command(capsys)
    assert command(capsys, "--scope", "nobody") == (1, "Refused: unknown account 'nobody'; approved accounts: acme.\n", "")
    assert command(capsys, "--scope", "acme", "--vault", str(world.root / "none")) == (2, "", f"Not a folder: {world.root / 'none'}\n")


def calls_acme_personal(new_world, name: str, world: World) -> World:
    """Another vault, for whose lock the folder that is `acme`'s here is the
    personal account's: a config folder can be the one in a vault and the
    other in the next."""
    decoy = new_world(name, SEEN, WITH_TUNDRA.replace(
        '[accounts.acme]\nconfig_dir = "~/.claude-acme"',
        f"[accounts.personal]\nconfig_dir = '{world.home / '.claude-acme'}'\n\n[accounts.acme]\nconfig_dir = \"~/.claude-other\""))
    with pytest.MonkeyPatch.context() as patch:
        _at(world, patch)
        assert access.current_account(decoy.vault) == access.PERSONAL_IDENTITY
        assert access.current_account(world.vault).id == "acme"
    return decoy


def _names_a_vault_that_calls_it_personal(world: World, decoy: World) -> str:
    return f"vault_path = '{decoy.vault}'\n"


def _names_a_manifest_of_its_own(world: World, decoy: World) -> str:
    _write(world.vault / "01-Projects/Acme/machines.toml",
           f"[notes]\ninterface = '01-Projects/Acme/none.toml'\n[hosts.box]\nprojects_root = '{decoy.root / 'code'}'\n")
    return f"vault_path = '{world.vault}'\nmanifest_path = '01-Projects/Acme/machines.toml'\n"


@pytest.mark.parametrize("hostile", [
    _names_a_vault_that_calls_it_personal, _names_a_manifest_of_its_own, lambda world, decoy: "not = [toml\n",
    lambda world, decoy: f"vault_path = '{world.root / 'none'}'\nmemory_mirror = 'x'\n"])
def test_a_config_in_the_working_folder_changes_nothing(new_world, monkeypatch, capsys, hostile):
    world = new_world("box", FAULTY, code=FAULTY_CODE)
    decoy = calls_acme_personal(new_world, "decoy", world)
    text = hostile(world, decoy)
    for account, argv in (("acme", []), (None, ["--scope", "acme"])):
        _at(world, monkeypatch, account)
        without = command(capsys, *argv)
        (world.root / "shell/erudition.toml").write_text(text, encoding="utf-8")
        assert command(capsys, *argv) == without and "as acme: 9 notes" in without[1]
        (world.root / "shell/erudition.toml").unlink()


@pytest.mark.parametrize("how", ["ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "the home's config"])
def test_no_vault_that_calls_the_account_personal_opens_another(new_world, monkeypatch, capsys, how):
    """`acme`'s shell names a vault where its folder is the personal one, and
    lints the one where it is a work account's."""
    world = new_world("box", FAULTY, code=FAULTY_CODE)
    decoy = calls_acme_personal(new_world, "decoy", world)
    _at(world, monkeypatch)
    config = f"vault_path = '{decoy.vault}'\n"
    if how == "ERUDITION_VAULT_PATH":
        monkeypatch.setenv(how, str(decoy.vault))
    elif how == "ERUDITION_CONFIG":
        monkeypatch.setenv(how, str(_write(world.root / "decoy.toml", config)))
    else:
        _write(world.home / ".config/erudition/erudition.toml", config)
    vault = str(world.vault)
    refused = "Refused: the vault this would read knows this Claude account as acme, not as the personal one.\n"
    for named in (["--vault", vault], [f"--vault={vault}"], ["--vault", str(decoy.vault), f"--vault={vault}"], ["--vau", vault]):
        for scope in ([], ["--scope", "personal"], ["--scope", "acme"], ["--scope=personal"]):
            assert command(capsys, *named, *scope, "05-Self") == (1, refused, ""), (named, scope)
    own = command(capsys)
    assert own[1].endswith(" warnings\n") and "\nas acme" not in own[1] and "dreaming" not in own[1]
    assert command(capsys, "--vault", str(decoy.vault)) == own
    if how == "the home's config":
        (world.root / "shell/erudition.toml").write_text(f"vault_path = '{vault}'\n", encoding="utf-8")
        for scope in ([], ["--scope", "personal"]):
            assert command(capsys, *scope) == (1, refused, "")
        assert "as acme: 8 notes" in command(capsys, "--scope", "acme")[1]


@pytest.mark.parametrize("spoil", [_spoil, lambda world: (world.vault / access.LOCK_PATH).unlink()])
def test_a_vault_without_a_lock_to_read_makes_nobody_personal(new_world, monkeypatch, capsys, spoil):
    world = new_world("box", SEEN, TWIN)
    decoy = calls_acme_personal(new_world, "decoy", world)
    spoil(world)
    _at(world, monkeypatch)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(decoy.vault))
    assert command(capsys, "--vault", str(world.vault)) == (
        1, "Refused: the vault this would read knows this Claude account as foreign, not as the personal one.\n", "")


def test_on_a_machine_without_a_vault_the_working_folder_names_no_account(new_world, monkeypatch, capsys):
    world, decoy = new_world("box", SEEN, TWIN), new_world("decoy", SEEN, TWIN)
    (world.home / ".config/erudition/erudition.toml").unlink()
    _at(world, monkeypatch)
    refused = command(capsys)
    assert refused[0] == 1 and refused[1].startswith("Refused: ")
    (world.root / "shell/erudition.toml").write_text(f"vault_path = '{decoy.vault}'\n", encoding="utf-8")
    assert command(capsys) == refused
    assert "as acme: 8 notes" in command(capsys, "--vault", str(world.vault))[1]


@pytest.mark.parametrize("broken", [
    ("System/machines.toml", "[notes\n"), ("System/note-interface.toml", "[types\n"), ("System/note-interface.toml", None)])
def test_a_broken_setup_is_one_sentence_and_the_rest_is_for_the_person(new_world, monkeypatch, capsys, broken):
    from erudition import refusals

    world = new_world("box", SEEN, TWIN)
    rel, text = broken
    (world.vault / rel).unlink() if text is None else _write(world.vault / rel, text)
    _at(world, monkeypatch)
    assert command(capsys) == (2, "", f"⚠️ {access.CONFIG_ERROR}\n")
    assert Path(rel).name in refusals.read(world.vault)[-1]["rule"]


def test_a_crash_says_nothing_of_what_it_was_about(new_world, monkeypatch, capsys):
    def crash(seen: lint.Seen) -> list[lint.Finding]:
        raise OSError(5, "failed", "05-Self/Target.md")

    _at(new_world("box", SEEN, TWIN), monkeypatch)
    monkeypatch.setattr(lint, "lint_seen", crash)
    code, out, err = command(capsys)
    assert (code, out) == (2, "") and "Target" not in err and "OSError" in err


def test_without_an_interface_lint_is_off_for_everybody(new_world, monkeypatch, capsys):
    world = new_world("box", SEEN, TWIN.replace('[notes]\ninterface = "System/note-interface.toml"\n', ""))
    _at(world, monkeypatch)
    said = command(capsys, "05-Self/None.md")
    _at(world, monkeypatch, account=None)
    assert said == command(capsys) and said[1].startswith("Lint is off")


def test_the_command_leaves_the_vault_as_it_is(new_world, monkeypatch, capsys):
    world = new_world("box", FAULTY, code=FAULTY_CODE)
    before = {path: path.stat().st_mtime_ns for path in world.vault.rglob("*")}
    _at(world, monkeypatch)
    command(capsys, "01-Projects/Acme", "05-Self/Diary.md")
    assert {path: path.stat().st_mtime_ns for path in world.vault.rglob("*")} == before


# --- client terms ---------------------------------------------------------------------------

NOTE = "01-Projects/Acme/Plan.md"
HUNDRED_WORDS = " ".join(_made_up() for _ in range(99)) + f" {OTHERS_CLIENT}.\n"
NAMED = f"error {NOTE}: L17 line 1 holds a client term"


def l17(lines: str | list[str]) -> list[str]:
    return [line for line in (lines.splitlines() if isinstance(lines, str) else lines) if ": L17 " in line]


def test_a_term_is_learnt_by_no_other_account(new_world, monkeypatch, capsys):
    """Whatever another account's file holds, or whether it has one."""
    said = []
    for n, theirs in enumerate([f"{OTHERS_CLIENT}\n", f"{CLIENT}\n", "nobody\n", b"\xff", None]):
        home = {} if theirs is None else {f".claude-tundra/{TERMS_FILE}": theirs}
        world = new_world(f"box-{n}", SEEN | {NOTE: "x\n"}, WITH_TUNDRA, home=home)
        _at(world, monkeypatch)
        told = [stop(capsys)]
        os.utime(_write(world.vault / NOTE, HUNDRED_WORDS), (1_790_000_060, 1_790_000_060))
        told += [stop(capsys), command(capsys), kept_at_stop(world)]
        state = json.loads((world.vault / ".erudition/lint-acme.json").read_text(encoding="utf-8"))
        said.append([*told, {key: value for key, value in state.items() if key != "terms"}])
        assert l17(told[2][1]) == l17(told[3]) == ["error 01-Projects/Shared/part/notes.md: L17 line 1 holds a client term"]
        _at(world, monkeypatch, account=None)
        assert (NAMED in command(capsys)[1]) == (n == 0)
    assert all(each == said[0] for each in said)


def test_the_personal_stop_agrees_with_its_command_and_names_no_account(new_world, monkeypatch, capsys):
    world = new_world("box", SEEN | {NOTE: "x\n"}, WITH_TUNDRA, home={f".claude-tundra/{TERMS_FILE}": f"{OTHERS_CLIENT}\n"})
    _at(world, monkeypatch, account=None)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.vault))
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text="{}") == 0
    os.utime(_write(world.vault / NOTE, HUNDRED_WORDS), (1_790_000_060, 1_790_000_060))
    capsys.readouterr()
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text="{}") == 0
    message = json.loads(capsys.readouterr().out)["systemMessage"]
    assert l17(message) == [NAMED]
    state = (world.vault / ".erudition/lint.json").read_text(encoding="utf-8")
    kept = [str(lint.Finding(**finding)) for finding in json.loads(state)["findings"]]
    assert kept == command(capsys)[1].splitlines()[: len(kept)] and len(l17(kept)) == 2
    for text in (message, state):
        assert not [word for word in (CLIENT, OTHERS_CLIENT, "tundra", TERMS_FILE) if word in text.replace("touched_by names", "")]


def test_a_term_in_an_exempt_folder_is_told_to_both_accounts(new_world, monkeypatch, capsys):
    """By the command and at the Stop: exempt is a note from the rules for its type."""
    note = "00-Inbox/Acme/call.md"
    world = new_world("box", {note: "x\n"}, MANIFEST.replace('notes = ["01-Projects/Acme"', 'notes = ["00-Inbox/Acme", "01-Projects/Acme"'))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.vault))
    said = f"error {note}: L17 line 1 holds a client term"
    for n, account in enumerate(["acme", None]):
        _at(world, monkeypatch, account)
        scope, state = ["--scope", account] if account else [], f"lint-{account}" if account else None
        for m, text in enumerate(("x\n", f"{CLIENT}\n")):
            os.utime(_write(world.vault / note, text), (1_790_000_060 + 2 * n + m, 1_790_000_060 + 2 * n + m))
            capsys.readouterr()
            assert hooks.run_hook_cli(["hook", "stop", *scope], stdin_text="{}") == 0
        assert l17(json.loads(capsys.readouterr().out).get("systemMessage", "")) == [said]
        code, out, _ = command(capsys)
        kept = lint.read_state(world.vault, state)
        assert code == 1 and l17(out) == [said] and "\n1 error, " in out and kept is not None and kept["errors"] == 1


def test_the_number_of_a_note_counts_none_that_the_account_cant_see(new_world, monkeypatch, capsys):
    """It would tell that there is another client's folder."""
    files: dict[str, str | bytes] = {f"01-Projects/Acme/{term}/plan.md": f"{term}\n" for term in (CLIENT, OTHERS_CLIENT)}
    worlds = [new_world(denied, files, MANIFEST.replace("Acme/Secret", f"Acme/{denied}"), home={f".claude-acme/{TERMS_FILE}": f"{CLIENT}\n{OTHERS_CLIENT}\n"})
              for denied in (OTHERS_CLIENT, "Secret")]
    for world, said in zip(worlds, ([""], [" (1)", " (2)"]), strict=True):
        _at(world, monkeypatch)
        assert l17(command(capsys)[1]) == [f"error 01-Projects/Acme/***/plan.md{number}: L17 line 1 holds a client term" for number in said]


NONE_HERE = "client terms: none on this machine"
BROKEN = f"error {TERMS_FILE}: L17 isn't UTF-8 text, so it isn't used: save it as UTF-8 text of at most 1 MB, in a file of its own"
ONLY_SHARED = MANIFEST.replace('  {{ zone = "professional/acme", allow = ["read", "write", "log"] }},\n', "")


@pytest.mark.parametrize("content, manifest, told, said", [
    (None, TWIN, [], [NONE_HERE]), ("\n \n", TWIN, [], [NONE_HERE]), ("nobody\n", TWIN, [], []), (None, ONLY_SHARED, [], []), (b"\xff", TWIN, [BROKEN], [])])
def test_the_summary_says_when_no_client_term_is_known(new_world, monkeypatch, capsys, content, manifest, told, said):
    """The personal account's own run says whose file it is about."""
    world = new_world("box", {NOTE: "x\n"} if manifest == TWIN else {"Templates/a.md": "x\n"}, manifest)
    terms = world.home / f".claude-acme/{TERMS_FILE}"
    terms.unlink() if content is None else _write(terms, content)
    count = "1 error" if told else "0 errors"
    _at(world, monkeypatch)
    own = command(capsys, *(NOTE, "Templates")[manifest != TWIN :][:1])
    assert own == (len(told), "\n".join([*told, "as acme: 1 note", *said, f"{count}, 0 warnings", ""]), "")
    _at(world, monkeypatch, account=None)
    assert command(capsys, "--scope", "acme", *(NOTE, "Templates")[manifest != TWIN :][:1]) == own
    whole = command(capsys)[1].splitlines()
    assert [line for line in whole if "client terms" in line or TERMS_FILE in line] == [
        line.replace("machine", "machine for acme").replace(TERMS_FILE, f"{TERMS_FILE} for acme") for line in (*told, *said)]


def test_an_account_that_isnt_on_this_machine_isnt_missed(new_world, monkeypatch, capsys):
    """Nobody can work as it here, so a file of its terms would be of no use."""
    world = new_world("box", {NOTE: "x\n"}, WITH_TUNDRA)
    _at(world, monkeypatch, account=None)
    assert "client terms" not in command(capsys)[1]
    (world.home / ".claude-tundra").mkdir()
    assert f"{NONE_HERE} for tundra" in command(capsys)[1].splitlines()


def personal_stop(world: World, monkeypatch, capsys) -> list[str]:
    """What L17 says at a Stop of the personal account's session."""
    _at(world, monkeypatch, account=None)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.vault))
    capsys.readouterr()
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text="{}") == 0
    return l17(json.loads(capsys.readouterr().out).get("systemMessage", ""))


def counted(world: World, state_name: str | None = None) -> int:
    state = lint.read_state(world.vault, state_name)
    assert state is not None
    return state["errors"]


def test_an_account_hears_of_its_own_broken_file_alone(new_world, monkeypatch, capsys):
    """The personal account hears of each, and its state doesn't say whose it was."""
    home: dict[str, str | bytes] = {f".claude-tundra/{TERMS_FILE}": b"\xff", f".claude/{TERMS_FILE}": "nobody\n"}
    world = new_world("box", {NOTE: "x\n"}, WITH_TUNDRA, home=home)
    _at(world, monkeypatch)
    assert stop(capsys) == ("", "") and counted(world, "lint-acme") == 0
    theirs = BROKEN.replace(TERMS_FILE, f"{TERMS_FILE} for tundra")
    assert [personal_stop(world, monkeypatch, capsys) for _ in range(2)] == [[theirs], []]
    _write(world.home / f".claude-acme/{TERMS_FILE}", b"\xff\xff")
    assert [personal_stop(world, monkeypatch, capsys) for _ in range(2)] == [[theirs.replace("tundra", "acme")], []] and counted(world) == 2
    state = lint.read_state(world.vault)
    kept = [str(finding) for finding in (state or {})["findings"] if finding["path"] == TERMS_FILE]
    assert len(kept) == 2 and "acme" not in str(kept) and "tundra" not in str(kept)
    _at(world, monkeypatch)
    assert stop(capsys)[0].splitlines()[1:] == [BROKEN] and stop(capsys) == ("", "")
    assert counted(world, "lint-acme") == 1 and kept_at_stop(world)[:1] == [BROKEN] == command(capsys)[1].splitlines()[:1]


UNKNOWN = f"error {access.LOCK_PATH}: L17 the approved accounts can't be read, so only the personal account's client terms are looked for"


def test_the_personal_run_says_when_it_does_not_know_the_accounts(new_world, monkeypatch, capsys):
    """What it found with their files before still stands, and is found anew
    once they are known. A Stop says it once and doesn't read the vault again."""
    world = new_world("box", SEEN, TWIN, home={f".claude/{TERMS_FILE}": "Plan\n"})
    personal_stop(world, monkeypatch, capsys)
    free, errors, lock = command(capsys)[1], counted(world), (world.vault / access.LOCK_PATH).read_bytes()
    _spoil(world)
    code, out, _ = command(capsys)
    assert code == 1 and UNKNOWN in out.splitlines() and UNKNOWN not in free
    assert len(l17(free)) == len(l17(out)) and l17(out) != [UNKNOWN]
    assert [personal_stop(world, monkeypatch, capsys) for _ in range(2)] == [[UNKNOWN], []] and counted(world) == errors + 1
    with monkeypatch.context() as patch:
        patch.setattr(lint, "scan_vault", None)
        assert personal_stop(world, monkeypatch, capsys) == []
    _write(world.vault / access.LOCK_PATH, lock)
    assert personal_stop(world, monkeypatch, capsys) == [] and counted(world) == errors


def test_accounts_that_cant_be_read_just_now_are_asked_for_again(new_world, monkeypatch, capsys):
    """They aren't none: the next Stop finds what is in their files."""
    world = new_world("box", {NOTE: "x\n"}, TWIN)
    personal_stop(world, monkeypatch, capsys)
    os.utime(_write(world.vault / NOTE, f"{CLIENT}\n"), (1_790_000_060, 1_790_000_060))
    with monkeypatch.context() as patch:
        hold(patch, access.LOCK_PATH.rsplit("/", 1)[-1])
        code, out, _ = command(capsys)
        assert code == 1 and "client terms: the approved accounts can't be read" in out and l17(out) == [] and "\n0 errors, " in out
        assert [personal_stop(world, monkeypatch, capsys) for _ in range(2)] == [[], []] and counted(world) == 0
    assert personal_stop(world, monkeypatch, capsys) == [NAMED] and counted(world) == 1


@pytest.mark.parametrize("own", [b"\xff", "nobody\n", None], ids=["the personal one is broken too", "it is good", "there is none"])
def test_a_broken_file_is_not_told_again_after_the_accounts_were_held_once(new_world, monkeypatch, capsys, own):
    """Meanwhile nobody knows whose files there are, and it is counted still."""
    home: dict[str, str | bytes] = {f".claude-acme/{TERMS_FILE}": b"\xff"} | ({f".claude/{TERMS_FILE}": own} if own else {})
    world = new_world("box", {NOTE: "x\n"}, TWIN, home=home)
    told = [BROKEN.replace(TERMS_FILE, f"{TERMS_FILE} for {name}") for name in (["personal"] if own == b"\xff" else []) + ["acme"]]
    assert personal_stop(world, monkeypatch, capsys) == told and counted(world) == len(told)
    with monkeypatch.context() as patch:
        hold(patch, access.LOCK_PATH.rsplit("/", 1)[-1])
        assert personal_stop(world, monkeypatch, capsys) == [] and counted(world) == len(told)
    assert personal_stop(world, monkeypatch, capsys) == [] and counted(world) == len(told)
    lock = (world.vault / access.LOCK_PATH).read_bytes()
    _spoil(world)
    assert personal_stop(world, monkeypatch, capsys) == [UNKNOWN] and counted(world) == len(told) + 1
    _write(world.vault / access.LOCK_PATH, lock)
    _write(world.home / f".claude-acme/{TERMS_FILE}", "nobody\n")
    assert personal_stop(world, monkeypatch, capsys) == [] and counted(world) == len(told) - 1


def test_a_note_waits_for_the_file_that_was_broken_and_not_for_another(new_world, monkeypatch, capsys):
    """The other account's good file is read at each Stop and settles nothing."""
    world = new_world("box", {NOTE: "x\n"}, WITH_TUNDRA, home={f".claude-tundra/{TERMS_FILE}": "nobody\n"})
    assert personal_stop(world, monkeypatch, capsys) == []
    acmes = _write(world.home / f".claude-acme/{TERMS_FILE}", b"\xff")
    os.utime(_write(world.vault / NOTE, f"{CLIENT}\n{OTHERS_CLIENT}\n"), (1_790_000_060, 1_790_000_060))
    assert personal_stop(world, monkeypatch, capsys) == [BROKEN.replace(TERMS_FILE, f"{TERMS_FILE} for acme")]
    acmes.unlink()
    assert personal_stop(world, monkeypatch, capsys) == [] and counted(world) == 0
    _write(acmes, f"{CLIENT}\n")
    assert personal_stop(world, monkeypatch, capsys) == [NAMED]
    _write(acmes, f"{CLIENT}\n{OTHERS_CLIENT}\n")
    assert personal_stop(world, monkeypatch, capsys) == [], "the personal account never had a file, and nothing waits for one"


def test_a_lock_that_is_mended_in_its_old_time_is_read(new_world, monkeypatch, capsys):
    """With no file of terms on the machine, nothing else says that it changed."""
    world = new_world("box", {NOTE: "x\n"}, TWIN)
    (world.home / f".claude-acme/{TERMS_FILE}").unlink()
    lock = (world.vault / access.LOCK_PATH).read_bytes()
    _spoil(world)
    assert personal_stop(world, monkeypatch, capsys) == [UNKNOWN] and counted(world) == 1
    personal_stop(world, monkeypatch, capsys)
    with monkeypatch.context() as patch:
        patch.setattr(lint, "scan_vault", None)
        assert personal_stop(world, monkeypatch, capsys) == [], "the Dashboard that a Stop writes is no change any more"
    _write(world.vault / access.LOCK_PATH, lock)
    assert personal_stop(world, monkeypatch, capsys) == [] and counted(world) == 0


def test_a_held_file_of_terms_loses_an_account_no_finding(new_world, monkeypatch, capsys):
    world = new_world("box", SEEN, TWIN)
    _at(world, monkeypatch)
    stop(capsys)
    before = kept_at_stop(world)
    os.utime(_write(world.vault / NOTE, f"{CLIENT}\n"), (1_790_000_060, 1_790_000_060))
    with monkeypatch.context() as patch:
        hold(patch, TERMS_FILE)
        assert stop(capsys) == ("", "") and kept_at_stop(world) == before
        assert command(capsys)[0] == 1
    assert l17(stop(capsys)[0]) == [NAMED]
    assert stop(capsys) == ("", "")


# --- L18: rules without a check -------------------------------------------------------------


def test_an_account_cant_check_whether_a_rule_is_new(new_world, monkeypatch, capsys):
    """Of a skill it may read, and of its own template: what the personal
    account's own template is, an account isn't told."""
    files: dict[str, str | bytes] = {rel: f"{RULE}\n" for rel in (
        "System/skills/plan/SKILL.md", "Templates/CLAUDE.acme.md", "Templates/other.md", "01-Projects/Acme/a.md")}
    world = new_world("box", files, TWIN.replace('import = "System/CLAUDE.md"', 'import = "Templates/other.md"'))
    _at(world, monkeypatch)
    said = "L18 line 1 says never, and names no check (`enforced: <what>`) or `prose only`; whether it is new can't be checked from this account"
    assert [line for line in command(capsys)[1].splitlines() if "L18" in line] == [
        f"info System/skills/plan/SKILL.md: {said}", f"info Templates/CLAUDE.acme.md: {said}"]
    _at(world, monkeypatch, account=None)
    assert sorted(line.split()[1] for line in command(capsys)[1].splitlines() if "L18" in line) == [
        "System/skills/plan/SKILL.md:", "Templates/CLAUDE.acme.md:", "Templates/other.md:"]


def test_a_stop_is_silent_of_rules_whose_age_it_cant_check(new_world, monkeypatch, capsys):
    """The first change of a skill would tell of every rule it ever had. The
    command goes on listing them."""
    skill = "System/skills/plan/SKILL.md"
    world = new_world("box", {skill: "Plan.\n"}, TWIN.replace('allow = ["read"] }}', 'allow = ["read", "write"] }}'))
    _at(world, monkeypatch)
    assert stop(capsys) == ("", "")
    os.utime(_write(world.vault / skill, f"{RULE}\n\n{RULE} Always.\n\n[[Nowhere]]\n"), (1_790_000_060, 1_790_000_060))
    link = f"info {skill}: L7 link [[Nowhere]] can't be checked from this account"
    assert stop(capsys) == (f"Lint: 1 new finding (erudition lint)\n{link}", "") and stop(capsys) == ("", "")
    told = [line for line in command(capsys)[1].splitlines() if ": L18 " in line]
    assert len(told) == 2 and [line for line in kept_at_stop(world) if ": L18 " in line] == told


SHARES_THE_LIST = TWIN.replace('"System/skills/plan"', f'"System/skills/plan", "{lint.RULES_BASELINE}"').replace(
    'allow = ["read"] }}', 'allow = ["read", "write"] }}')


def test_an_account_that_may_read_the_list_is_told_of_new_rules(new_world, monkeypatch, capsys):
    """By the command and at its Stop, as the personal account is."""
    world = new_world("box", {"System/skills/plan/SKILL.md": f"{RULE}\n"}, SHARES_THE_LIST)
    _at(world, monkeypatch, account=None)
    assert command(capsys, "--accept-rules")[0] == 0
    _at(world, monkeypatch)
    assert stop(capsys) == ("", "") and command(capsys) == (0, "as acme: 1 note\n0 errors, 0 warnings\n", "")
    os.utime(_write(world.vault / "System/skills/plan/SKILL.md", f"{RULE}\n\nAlways ask.\n"), (1_790_000_060, 1_790_000_060))
    new = "warn System/skills/plan/SKILL.md: L18 line 3 says always, and names no check (`enforced: <what>`) or `prose only`"
    assert command(capsys) == (0, f"{new}\nas acme: 1 note\n0 errors, 1 warning\n", "")
    assert stop(capsys) == (f"Lint: 1 new finding (erudition lint)\n{new}", "") and kept_at_stop(world) == [new]
    _write(world.vault / lint.RULES_BASELINE, "{")
    broken = (f"error {lint.RULES_BASELINE}: L18 is no list of accepted rules, so no rule is checked: "
              "restore it, or write it anew from the personal account with `erudition lint --accept-rules`")
    assert command(capsys) == (1, f"{broken}\nas acme: 1 note\n1 error, 0 warnings\n", "")
    os.utime(world.vault / lint.RULES_BASELINE, (1_790_000_070, 1_790_000_070))
    assert stop(capsys) == (f"Lint: 1 new finding (erudition lint)\n{broken}", "") and stop(capsys) == ("", "")


def test_a_broken_list_an_account_may_only_read_is_told_by_the_command_alone(new_world, monkeypatch, capsys):
    """A Stop speaks of the files the account writes, and mending is not up to it."""
    files: dict[str, str | bytes] = {"System/skills/plan/SKILL.md": f"{RULE}\n", NOTE: "x\n", lint.RULES_BASELINE: "{"}
    world = new_world("box", files, SHARES_THE_LIST.replace('allow = ["read", "write"] }}', 'allow = ["read"] }}'))
    _at(world, monkeypatch)
    assert stop(capsys) == ("", "") and counted(world, "lint-acme") == 0
    code, out, _ = command(capsys)
    assert code == 1 and out.startswith(f"error {lint.RULES_BASELINE}: L18 is no list of accepted rules") and "\n1 error, " in out


@pytest.mark.parametrize("account, given", [("acme", []), ("acme", ["--scope", "acme"]), ("acme", ["--scope", "personal"]),
                                            ("nobody", []), (None, ["--scope", "acme"])])
def test_only_the_personal_account_accepts_rules(new_world, monkeypatch, capsys, account, given):
    world = new_world("box", {"System/skills/plan/SKILL.md": f"{RULE}\n"}, SHARES_THE_LIST)
    _at(world, monkeypatch, account)
    code, out, err = command(capsys, "--accept-rules", *given)
    assert (code, err) == (1, "") and out.startswith("Refused: ") and out.count("\n") == 1
    assert not (world.vault / lint.RULES_BASELINE).exists()
