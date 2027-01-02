"""Hooks and the digest in scope mode (v5 ticket 04)."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import approve
from repo_world import build, guard

from erudition import access, bootstrap, brief as brief_module, digest, git_utils, hook_account, hook_digest, hook_stop, hooks, state, syncing
from erudition.summarise import Summary
from test_doctor import went_back_to

TODAY = dt.date.today()
D0 = TODAY.isoformat()

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[locations]
"01-Projects/*/{folder}.md" = "project"
"01-Projects/*/*/{folder}.md" = "project"
"02-Areas/*/{folder}.md" = "area"

[types.project]
required = ["type", "status"]

[types.area]
required = ["type"]

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""

MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[hosts.box]
projects_root = '{code}'

[automation]
enabled = true
summarizer = "definitely-not-a-command"
deny_terms = ["Fitness"]

[automation.projects]
Tundra-Playground = "Amber"
Personal-Repo = "Erudition"

[access]
schema = 2

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[accounts.tundra]
config_dir = '{config}'
grants = [{{ zone = "professional/tundra", allow = ["read", "write", "log"] }}, {{ zone = "shared/reference", allow = ["read"] }}]
"""

AMBER = """\
---
type: project
status: building
---

## Why
Client app.

## Objectives
### Now
- [ ] fix the login flow
- [x] ship v1
- [ ] write the runbook
### Later
- [ ] later thing

## Decisions
- 2026-12-01 Use Postgres.
- 2026-12-02 Keep REST.
- 2026-12-03 Drop GraphQL.
- 2026-12-04 Deploy on Fly.

## Links
"""

TUNDRA = """\
---
type: project
status: building
---

## Why
Agency.

## Objectives
### Now
- [ ] onboard properly

## Decisions
- 2026-11-30 Work account stays separate.

## Links
"""

PERSONAL = ("Fitness", "user_profile", "Private profile", "open thread", "# Current (rendered")


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def env(tmp_path, monkeypatch):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_SCOPE", "ERU_AUTOMATION",
                 "CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "box")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    vault, code, config = tmp_path / "vault", tmp_path / "code", tmp_path / "work-config"
    _write(vault / "System/note-interface.toml", INTERFACE)
    _write(vault / "System/machines.toml", MANIFEST.format(code=code.as_posix(), config=config.as_posix()))
    _write(vault / "Templates/Daily.md", "---\ntype: daily\n---\n\n## Log\n")
    _write(vault / "Memory/writing.md", "Write plainly.\n")
    _write(vault / "Memory/user_profile.md", "Private profile.\n")
    _write(vault / "Memory/threads.md", "- open thread about Fitness\n")
    _write(vault / "Memory/CURRENT.md", "# Current (rendered old)\n")
    _write(vault / "01-Projects/Tundra/Tundra.md", TUNDRA)
    _write(vault / "01-Projects/Tundra/Amber/Amber.md", AMBER)
    _write(vault / "01-Projects/Erudition/Erudition.md", "---\ntype: project\nstatus: building\n---\n\n## Why\nx\n")
    _write(vault / "02-Areas/Fitness/Fitness.md", "---\ntype: area\n---\n\n## Why\nFitness plan.\n")
    _write(vault / f"Daily/{D0}.md",
           "---\ntype: daily\n---\n\n## Log\n- [[Tundra]] kickoff call (manual)\n"
           "- [[Amber]] fixed deploy (manual)\n- [[Fitness]] ran 5k (manual)\n")
    repo = code / "Tundra-Playground"
    _write(repo / "specs/board.md",
           "## v1\n\n| # | Ticket | Status | Depends on |\n|---|---|---|---|\n"
           "| 01 | [setup](x) | done | – |\n| 02 | [login-fix](y) | ready | 01 |\n| 03 | [later](z) | ready | 02 |\n")
    _write(code / "Personal-Repo/README.md", "x\n")
    approve(vault)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    monkeypatch.chdir(tmp_path)
    return {"vault": vault, "code": code, "repo": repo, "config": config, "tmp": tmp_path, "mp": monkeypatch}


def _hook(capsys, *argv, stdin=None):
    code = hooks.run_hook_cli(["hook", *argv], stdin_text=json.dumps(stdin or {}))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _context(out: str) -> str:
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


# --- session-start ---------------------------------------------------------


def test_session_start_brief_for_a_mapped_repo(env, capsys):
    board = env["repo"] / "specs/board.md"
    legend = "| Status | Meaning |\n|---|---|\n| ready | can start |\n\n"
    board.write_text(legend + board.read_text(encoding="utf-8"), encoding="utf-8")
    code, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert code == 0
    brief = _context(out)
    assert brief.startswith("Scope tundra · repo Tundra-Playground → [[Amber]]")
    assert "- fix the login flow" in brief and "- write the runbook" in brief
    assert "ship v1" not in brief and "later thing" not in brief
    assert "Use Postgres" not in brief
    for decision in ("Keep REST", "Drop GraphQL", "Deploy on Fly"):
        assert decision in brief
    assert "Next ticket: 02 login-fix" in brief
    assert "kickoff call" in brief and "fixed deploy" in brief
    for text in PERSONAL:
        assert text not in brief
    assert len(brief.encode("utf-8")) <= brief_module.BRIEF_LIMIT


def test_unmapped_repo_gets_the_index_note_brief(env, capsys):
    other = env["code"] / "Other-Repo"
    other.mkdir()
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(other)})
    brief = _context(out)
    assert brief.startswith("Scope tundra · repo Other-Repo → [[Tundra]]")
    assert "onboard properly" in brief and "fix the login flow" not in brief
    assert "Next ticket" not in brief
    _write(env["vault"] / "System/machines.toml", SHARED_KESTREL.format(
        code=env["code"].as_posix(), config=env["config"].as_posix(), allow='"read", "write", "log"'))
    _write(env["vault"] / "01-Projects/Kestrel/Kestrel.md", "---\ntype: project\nstatus: building\n---\n\n## Why\nx\n")
    approve(env["vault"])
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(other)})
    assert _context(out).startswith("Scope tundra · repo Other-Repo → [[Tundra]]")


def test_repo_mapped_outside_the_scope_gets_the_index_note(env, capsys):
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["code"] / "Personal-Repo")})
    assert "→ [[Tundra]]" in _context(out).splitlines()[0]
    assert "Erudition" not in _context(out).split("\n", 1)[1]


def test_cwd_outside_projects_root_gets_the_index_note(env, capsys):
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["tmp"])})
    assert "→ [[Tundra]]" in _context(out).splitlines()[0]
    for rel in ("01-Projects/Tundra/Tundra.md", "01-Projects/Tundra/Amber/Amber.md"):
        (env["vault"] / rel).unlink()
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["tmp"])})
    assert _context(out).splitlines()[0] == f"Scope tundra · repo {env['tmp'].name} → [[tundra]]"


def test_oversize_brief_is_capped_and_keeps_the_header(env, capsys):
    note = env["vault"] / "01-Projects/Tundra/Amber/Amber.md"
    long_now = "\n".join(f"- [ ] item {i} " + "x" * 2000 for i in range(5))
    where = "\n".join(f"- look {i} " + "y" * 2000 for i in range(20))
    gotchas = "\n".join(f"- gotcha {i} " + "z" * 2000 for i in range(40))
    note.write_text(AMBER.replace("- [ ] fix the login flow", long_now)
                    .replace("## Why\nClient app.\n", f"## Why\nClient app.\n\n## State\n**Where to look first:**\n{where}\n")
                    .replace("## Links\n", f"## Gotchas\n{gotchas}\n\n## Links\n"), encoding="utf-8")
    board = env["repo"] / "specs/board.md"
    board.write_text(board.read_text(encoding="utf-8").replace("[login-fix](y)", "login-fix " + "w" * 3000),
                     encoding="utf-8")
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    brief = _context(out)
    assert len(brief.encode("utf-8")) <= brief_module.BRIEF_LIMIT + 1
    assert "Next ticket" not in brief and "Recent Log" not in brief
    assert brief.endswith("Recent decisions:\n- 2026-12-04 Deploy on Fly.\n- 2026-12-03 Drop GraphQL.\n- 2026-12-02 Keep REST.\n")
    assert brief.startswith("Scope tundra · repo Tundra-Playground → [[Amber]]")
    assert "Now:" in brief and "x" * (brief_module._BRIEF_ITEM_CHARS + 1) not in brief
    assert "- (14 more, and full text in [[Amber#State]])" in brief
    assert "full text in [[Amber#Gotchas]])" in brief


AMBER_STATE = """
## State
Onboarded with a deep-dive.

- **Size:** large.

**Where to look first:**
- Hand-offs: [[Amber-Architecture#Surface hand-offs]].
- Deploys: `scripts/environments.json`, `docs/ops/`.
  continued detail that stays out
- Before refactoring: [[Amber-Architecture-Review]].

Text after the list.
- not part of the list
"""

AMBER_GOTCHAS = """## Gotchas
- **Environment names are swapped.** Read the environments file, never the names.
- **No code comments** in the source folders.

"""


def _amber(env, state: str = "", gotchas: str = "", repo_line: str = "") -> None:
    text = AMBER.replace("status: building\n", f"status: building\n{repo_line}", 1)
    text = text.replace("## Why\nClient app.\n", "## Why\nClient app.\n" + state)
    text = text.replace("## Links\n", gotchas + "## Links\n")
    _write(env["vault"] / "01-Projects/Tundra/Amber/Amber.md", text)


def _brief(env, capsys, cwd=None) -> str:
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(cwd or env["repo"])})
    return _context(out)


def test_brief_has_where_to_look_first_after_now(env, capsys):
    _amber(env, state=AMBER_STATE)
    brief = _brief(env, capsys)
    block = brief.split("Where to look first:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block == [
        "- Hand-offs: [[Amber-Architecture#Surface hand-offs]].",
        "- Deploys: `scripts/environments.json`, `docs/ops/`.",
        "- Before refactoring: [[Amber-Architecture-Review]].",
    ]
    assert brief.index("Now:") < brief.index("Where to look first:") < brief.index("Recent decisions:")
    assert "Size:" not in brief and "not part of the list" not in brief


def test_brief_without_where_block_or_state_skips_it(env, capsys):
    _amber(env, state="\n## State\nOnboarded.\n- **Size:** large.\n")
    assert "Where to look first" not in _brief(env, capsys)
    _amber(env)
    brief = _brief(env, capsys)
    assert "Where to look first" not in brief and "fix the login flow" in brief


def test_where_label_outside_state_is_ignored(env, capsys):
    _amber(env, gotchas="## Gotchas\n**Where to look first:**\n- wrong place\n\n")
    assert "\nWhere to look first:\n" not in _brief(env, capsys)


def test_brief_has_gotchas_after_where(env, capsys):
    _amber(env, state=AMBER_STATE, gotchas=AMBER_GOTCHAS)
    brief = _brief(env, capsys)
    block = brief.split("Gotchas:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block == [
        "- **No code comments** in the source folders.",
        "- **Environment names are swapped.** Read the environments file, never the names.",
    ]
    assert brief.index("Where to look first:") < brief.index("Gotchas:") < brief.index("Recent decisions:")
    assert "full text in" not in brief


def test_brief_without_gotchas_skips_them(env, capsys):
    _amber(env, state=AMBER_STATE)
    assert "Gotchas" not in _brief(env, capsys)
    _amber(env, gotchas="## Gotchas\n\n")
    assert "Gotchas" not in _brief(env, capsys)


@pytest.mark.parametrize("moved, linked", [(False, "Amber#Gotchas"), (True, "Amber-Gotchas")], ids=["in the note", "moved"])
def test_gotchas_are_capped_with_a_pointer_to_the_note(env, capsys, moved, linked):
    many = "".join(f"- **Gotcha {i}.** " + "detail " * 60 + "\n" for i in range(30))
    if moved:
        _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", many)
    _amber(env, state=AMBER_STATE, gotchas="## Gotchas\n" + (SPILLED_GOTCHAS if moved else many) + "\n")
    brief = _brief(env, capsys)
    block = brief.split("Gotchas:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    *items, pointer = block
    assert len("\n".join(items).encode("utf-8")) <= brief_module._BRIEF_GOTCHAS_BYTES
    assert all(len(item) <= brief_module._BRIEF_GOTCHA_CHARS and item.endswith("…") for item in items)
    assert [item.split(".**")[0] for item in items] == [f"- **Gotcha {i}" for i in range(29, 29 - len(items), -1)]
    assert pointer == f"- ({30 - len(items)} more, and full text in [[{linked}]])"
    assert "Recent decisions:" in brief and len(brief.encode("utf-8")) <= brief_module.BRIEF_LIMIT


def test_one_clipped_gotcha_still_points_to_the_note(env, capsys):
    _amber(env, gotchas="## Gotchas\n- **Long.** " + "word " * 80 + "\n\n")
    block = _brief(env, capsys).split("Gotchas:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block[1] == "- (full text in [[Amber#Gotchas]])"


AMBER_DIR = "01-Projects/Tundra/Amber"


def _moved_note(env, rel: str, text: str) -> None:
    _write(env["vault"] / rel, "---\ntype: note\n---\n\n" + text)


def _told(brief: str) -> str:
    """The brief's gotchas and decisions, as they stand there."""
    return "\n\n".join(block for block in brief.rstrip("\n").split("\n\n")
                       if block.startswith(("Gotchas:", "Recent decisions:")))


def _gotcha_lines(brief: str) -> list[str]:
    """The lines under `Gotchas:`, none without that section."""
    return next((block.split("\n")[1:] for block in _told(brief).split("\n\n") if block.startswith("Gotchas:")), [])


def _amber_note(env, gotchas: str | None = None, decisions: str | None = None) -> None:
    """Amber's note with these lines under its Gotchas and its Decisions."""
    text = AMBER
    if decisions is not None:
        text = text[: text.index("## Decisions\n")] + f"## Decisions\n{decisions}\n## Links\n"
    if gotchas is not None:
        text = text.replace("## Links\n", f"## Gotchas\n{gotchas}\n## Links\n")
    _write(env["vault"] / AMBER_DIR / "Amber.md", text)


SPILLED_GOTCHAS = "Spilled to [[Amber-Gotchas]] (size rule, 2026-12-08).\n"
SPILLED_DECISIONS = "Spilled to [[Amber-Decisions]] (size rule, 2026-12-08).\n"


def test_both_sections_moved_are_read_from_their_notes(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS, decisions=SPILLED_DECISIONS)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md",
                "## Gotchas\n- The oldest trap.\n- The newest trap.\n\n## Links\n- [[Amber]]\n")
    _moved_note(env, f"{AMBER_DIR}/Amber-Decisions.md",
                "## Decisions\n- 2026-11-01 First.\n- 2026-11-02 Second.\n\n## Links\n- [[Amber]]\n")
    assert _told(_brief(env, capsys)) == (
        "Gotchas:\n- The newest trap.\n- The oldest trap.\n\n"
        "Recent decisions:\n- 2026-11-02 Second.\n- 2026-11-01 First.")


@pytest.mark.parametrize("written, moved, shown", [
    ("- 2026-11-03 Own.\n", "- 2026-11-09 Late.\n- 2026-11-01 Early.\n",
     ["- 2026-11-09 Late.", "- 2026-11-03 Own.", "- 2026-11-01 Early."]),
    ("- 2026-11-05 Own.\n", "- 2026-11-05 Moved first.\n- 2026-11-05 Moved second.\n",
     ["- 2026-11-05 Own.", "- 2026-11-05 Moved second.", "- 2026-11-05 Moved first."]),
    ("- 2026-02-31 No such day.\n- No day, later.\n", "- 2026-01-01 A real day.\n- No day.\n",
     ["- 2026-01-01 A real day.", "- No day, later.", "- 2026-02-31 No such day."]),
], ids=["by day", "equal days: the later line", "a line without a day is older"])
def test_the_newest_three_decisions_are_by_their_day(env, capsys, written, moved, shown):
    _amber_note(env, decisions=SPILLED_DECISIONS + written)
    _moved_note(env, f"{AMBER_DIR}/Amber-Decisions.md", "## Decisions\n" + moved)
    assert _told(_brief(env, capsys)).split("\n") == ["Recent decisions:", *shown]


def test_a_task_or_a_links_section_in_a_moved_note_is_no_item(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md",
                "- Before any heading.\n\n## Windows\n- [ ] a task\n- [x] a done one\n* A star bullet.\n- [[Amber]] is linked.\n"
                "```\n- in a fence\n```\n## Links\n- [[Amber]]\n### Older\n- [[Tundra]]\n## After\n- After the links.\n")
    assert _gotcha_lines(_brief(env, capsys)) == [
        "- After the links.", "- [[Amber]] is linked.", "* A star bullet.", "- Before any heading."]


@pytest.mark.parametrize("link, shown", [
    ("[[Amber-Gotchas#Windows]]", ["- Deeper.", "- Of Windows."]),
    ("[[Amber-Gotchas#windows|the traps]]", ["- Deeper.", "- Of Windows."]),
    ("[[Amber-Gotchas#^a1b2]]", ["- Of CI.", "- Deeper.", "- Of Windows.", "- Of tests."]),
    ("[[Amber-Gotchas#Gone]]", []),
], ids=["a heading", "in any case, with a name", "a block", "a heading that isn't there"])
def test_a_link_to_a_heading_takes_what_stands_under_it(env, capsys, link, shown):
    _amber_note(env, gotchas=f"Spilled to {link} (size rule).\n")
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md",
                "## Tests\n- Of tests.\n## Windows\n- Of Windows.\n### Paths\n- Deeper.\n## CI\n- Of CI.\n")
    assert _gotcha_lines(_brief(env, capsys)) == shown


TWO_FOLDERS = ("01-Projects/Tundra/Aaa", "01-Projects/Tundra/Zzz")


@pytest.mark.parametrize("link, beside, shown", [
    ("[[Amber-Gotchas]]", True, ["- Of Amber."]),
    ("[[amber-gotchas]]", True, ["- Of Amber."]),
    ("[[Amber-Gotchas]]", False, ["- Of Aaa."]),
    ("[[Zzz/Amber-Gotchas]]", True, ["- Of Zzz."]),
    ("[[01-Projects/Tundra/Zzz/Amber-Gotchas.md|the traps]]", True, ["- Of Zzz."]),
], ids=["beside first", "in any case", "else the first by path", "a path", "a whole path"])
def test_of_two_notes_of_one_name_the_link_says_which(env, capsys, link, beside, shown):
    _amber_note(env, gotchas=f"Spilled to {link}.\n")
    for folder in (*TWO_FOLDERS, *([AMBER_DIR] if beside else [])):
        _moved_note(env, f"{folder}/Amber-Gotchas.md", f"- Of {folder.rsplit('/', 1)[-1]}.\n")
    assert _gotcha_lines(_brief(env, capsys)) == shown


@pytest.mark.parametrize("section, shown", [
    ("Spilled to [[Amber]].\n- Own.\n", ["- Own."]),
    ("Spilled to [[Amber#Gotchas]].\n- Own.\n", ["- Own."]),
    ("Spilled to [[Amber-Gotchas]].\nSpilled to [[Amber-Gotchas|again]], [[Amber-Gotchas]].\n- Own.\n", ["- Own.", "- Moved."]),
    ("Spilled to [[Amber-Gotchas#A]].\nSpilled to [[Amber-Gotchas]].\n", ["- Moved."]),
], ids=["the project's own note", "a section of it", "one note twice", "a heading and the whole note"])
def test_no_bullet_is_told_twice(env, capsys, section, shown):
    _amber_note(env, gotchas=section)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", "## A\n- Moved.\n")
    assert _gotcha_lines(_brief(env, capsys)) == shown


def _unreadable_note(env, held, name: str, why: str) -> None:
    _moved_note(env, f"{AMBER_DIR}/{name}.md", "- Not to be read now.\n")
    if why == "held":
        held.add(f"{name}.md")
    else:
        (env["vault"] / AMBER_DIR / f"{name}.md").write_bytes("- Caf\xe9.\n".encode("latin-1"))


@pytest.mark.parametrize("why", ["held", "not UTF-8"])
def test_a_note_that_cant_be_read_is_named_all_the_same(env, capsys, held, why):
    _amber_note(env, gotchas=SPILLED_GOTCHAS, decisions=SPILLED_DECISIONS)
    _unreadable_note(env, held, "Amber-Gotchas", why)
    _unreadable_note(env, held, "Amber-Decisions", why)
    brief = _brief(env, capsys)
    assert _told(brief) == "Gotchas:\n- (more in [[Amber-Gotchas]])"
    assert "fix the login flow" in brief and "Next ticket" in brief
    _amber_note(env, gotchas=SPILLED_GOTCHAS + "- Own.\n", decisions=SPILLED_DECISIONS + "- 2026-11-01 Own.\n")
    assert _told(_brief(env, capsys)) == (
        "Gotchas:\n- Own.\n- (more in [[Amber-Gotchas]])\n\nRecent decisions:\n- 2026-11-01 Own.")


def test_the_last_line_names_what_was_read_and_what_couldnt_be(env, capsys, held):
    _amber_note(env, gotchas="Spilled to [[Amber-Held]] and [[Amber-Gotchas]].\n- Own. " + "word " * 60 + "\n")
    _unreadable_note(env, held, "Amber-Held", "held")
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", "- Moved.\n")
    assert _gotcha_lines(_brief(env, capsys))[-1] == (
        "- (full text in [[Amber#Gotchas]], [[Amber-Held]], [[Amber-Gotchas]])")


OWN_DECISIONS = "- 2026-11-03 Own.\n"
AMBER_DECIDED = "- 2026-12-04 Deploy on Fly.\n- 2026-12-03 Drop GraphQL.\n- 2026-12-02 Keep REST."


@pytest.mark.parametrize("gotchas, decisions, told", [
    (SPILLED_GOTCHAS, SPILLED_DECISIONS,
     "Gotchas:\n- Moved, newer.\n- Moved, older.\n\nRecent decisions:\n- 2026-11-02 Moved.\n- 2026-11-01 Moved."),
    (SPILLED_GOTCHAS, None, "Gotchas:\n- Moved, newer.\n- Moved, older.\n\nRecent decisions:\n" + AMBER_DECIDED),
    ("- Own, older.\n- Own, newer.\n", None, "Gotchas:\n- Own, newer.\n- Own, older.\n\nRecent decisions:\n" + AMBER_DECIDED),
    (SPILLED_GOTCHAS + "- Own.\n", SPILLED_DECISIONS + OWN_DECISIONS,
     "Gotchas:\n- Own.\n- Moved, newer.\n- Moved, older.\n\n"
     "Recent decisions:\n- 2026-11-03 Own.\n- 2026-11-02 Moved.\n- 2026-11-01 Moved."),
], ids=["both moved", "one moved", "none moved", "moved with bullets left"])
def test_what_a_brief_tells_of_moved_and_of_own_lines(env, capsys, gotchas, decisions, told):
    _amber_note(env, gotchas=gotchas, decisions=decisions)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", "## Gotchas\n- Moved, older.\n- Moved, newer.\n\n## Links\n- [[Amber]]\n")
    _moved_note(env, f"{AMBER_DIR}/Amber-Decisions.md", "## Decisions\n- 2026-11-01 Moved.\n- 2026-11-02 Moved.\n")
    assert _told(_brief(env, capsys)) == told


@pytest.mark.parametrize("section, shown", [
    ("spilled TO [[Amber-Gotchas]].\n", ["- A."]),
    ("Spilled to [[Amber-Gotchas]], [[Amber-More]] and [[Amber-Most]] (size rule).\n", ["- C.", "- B.", "- A."]),
    ("Spilled to [[Amber-More]].\n- Own.\nSpilled to [[Amber-Gotchas]].\n- Own, after.\n", ["- Own, after.", "- Own.", "- A.", "- B."]),
    ("```\nSpilled to [[Amber-Gotchas]].\n```\n", []),
    ("`Spilled to [[Amber-Gotchas]].`\n", []),
    ("- Spilled to [[Amber-More]].\n  Spilled to [[Amber-Gotchas]].\n", ["- Spilled to [[Amber-More]]."]),
    ("Spilled to [[Amber-More]] (size rule, as [[Amber-Gotchas]] says).\n", ["- B."]),
    ("Moved, and Spilled to [[Amber-Gotchas]].\n", []),
], ids=["in any case", "several links", "lines before and after", "in a fence", "in inline code",
        "in a bullet", "a link further on", "not at the start"])
def test_what_counts_as_moved(env, capsys, section, shown):
    _amber_note(env, gotchas=section)
    for name, item in (("Amber-Gotchas", "A"), ("Amber-More", "B"), ("Amber-Most", "C")):
        _moved_note(env, f"{AMBER_DIR}/{name}.md", f"- {item}.\n")
    assert _gotcha_lines(_brief(env, capsys)) == shown


def test_a_moved_note_that_moved_on_is_not_followed(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", "## Gotchas\nSpilled to [[Amber-Older]].\n- Here.\n")
    _moved_note(env, f"{AMBER_DIR}/Amber-Older.md", "- Further on.\n")
    assert _gotcha_lines(_brief(env, capsys)) == ["- Here."]


@pytest.mark.parametrize("moved", ["", "## Gotchas\n\n## Links\n- [[Amber]]\n", "Only words.\n- [ ] a task\n- \n"],
                         ids=["nothing", "only links", "no bullet"])
def test_a_moved_note_with_nothing_in_it_is_not_named(env, capsys, moved):
    _amber_note(env, gotchas=SPILLED_GOTCHAS)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", moved)
    assert "Gotchas" not in _brief(env, capsys)
    _amber_note(env, gotchas=SPILLED_GOTCHAS + "- Long. " + "word " * 80 + "\n")
    assert _gotcha_lines(_brief(env, capsys))[-1] == "- (full text in [[Amber#Gotchas]])"


def test_of_a_gotcha_of_several_lines_the_first_is_told(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", "- One,\n  going on.\n  - Under one.\n- Two.\n")
    assert _gotcha_lines(_brief(env, capsys)) == ["- Two.", "- One,"]


def test_notes_with_windows_line_ends_and_a_mark_are_read(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS + "- Own.\n")
    note = env["vault"] / AMBER_DIR / "Amber.md"
    note.write_bytes(note.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (env["vault"] / AMBER_DIR / "Amber-Gotchas.md").write_bytes(b"\xef\xbb\xbf- One.\r\n- Two.\r\n")
    assert _gotcha_lines(_brief(env, capsys)) == ["- Own.", "- Two.", "- One."]


def test_400_long_gotchas_in_a_note_of_their_own(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS)
    _moved_note(env, f"{AMBER_DIR}/Amber-Gotchas.md", "".join(f"- gotcha {i} " + "z" * 2000 + "\n" for i in range(400)))
    brief = _brief(env, capsys)
    assert _gotcha_lines(brief) == [*(f"- gotcha {i} " + "z" * 186 + "…" for i in (399, 398, 397, 396)),
                                    "- (396 more, and full text in [[Amber-Gotchas]])"]
    assert "Recent decisions:" in brief and len(brief.encode("utf-8")) <= brief_module.BRIEF_LIMIT


@pytest.mark.parametrize("rel, link", [
    ("05-Private/Hidden-Gotchas.md", "[[Hidden-Gotchas]]"),
    ("01-Projects/Kestrel/Hidden-Gotchas.md", "[[01-Projects/Kestrel/Hidden-Gotchas]]"),
    ("99-Archive/Hidden-Gotchas.md", "[[Hidden-Gotchas#Gotchas]]"),
    (None, "[[Hidden-Gotchas]]"),
], ids=["a personal folder", "another account's folder", "an archive", "no such note"])
@pytest.mark.parametrize("own", ["", "- Own.\n"], ids=["nothing else", "with a line of its own"])
def test_a_moved_note_that_isnt_the_accounts_to_read_is_not_told_of(env, capsys, rel, link, own):
    _amber_note(env, gotchas=own or "\n", decisions=OWN_DECISIONS)
    without = _brief(env, capsys)
    if rel:
        _moved_note(env, rel, "## Gotchas\n- HIDDEN-WORD. " + "word " * 80 + "\n")
    _amber_note(env, gotchas=f"Spilled to {link} (size rule).\n" + own, decisions=f"Spilled to {link}.\n" + OWN_DECISIONS)
    brief = _brief(env, capsys)
    assert brief == without
    assert "Hidden" not in brief and "HIDDEN-WORD" not in brief and "more" not in brief


def test_a_hidden_note_of_the_same_name_does_not_stand_before_a_readable_one(env, capsys):
    _amber_note(env, gotchas=SPILLED_GOTCHAS)
    _moved_note(env, "00-Private/Amber-Gotchas.md", "- HIDDEN-WORD.\n")
    _moved_note(env, "01-Projects/Tundra/Zzz/Amber-Gotchas.md", "- Readable.\n")
    assert _gotcha_lines(_brief(env, capsys)) == ["- Readable."]


def test_nested_project_matched_by_repo_frontmatter(env, capsys):
    repo = env["code"] / "Rewrite-Repo"
    repo.mkdir()
    _write(env["vault"] / "01-Projects/Tundra/Rewrite/Rewrite.md",
           "---\ntype: project\nstatus: building\nrepo: Rewrite-Repo\n---\n\n## Why\nx\n\n"
           "## State\n**Where to look first:**\n- the rewrite map\n\n## Objectives\n### Now\n- [ ] port auth\n\n"
           "## Gotchas\n- **Old names.** Keep them.\n\n## Links\n")
    brief = _brief(env, capsys, cwd=repo)
    assert brief.startswith("Scope tundra · repo Rewrite-Repo → [[Rewrite]]")
    assert "- port auth" in brief and "- the rewrite map" in brief and "- **Old names.** Keep them." in brief


def test_repo_frontmatter_outside_the_scope_is_not_matched(env, capsys):
    repo = env["code"] / "Private-Repo"
    repo.mkdir()
    _write(env["vault"] / "02-Areas/Fitness/Plan/Plan.md",
           "---\ntype: project\nstatus: building\nrepo: Private-Repo\n---\n\n## Gotchas\n- Fitness secret\n")
    brief = _brief(env, capsys, cwd=repo)
    assert "→ [[Tundra]]" in brief.splitlines()[0] and "Fitness" not in brief


def test_session_start_renders_nothing(env, capsys):
    vault = env["vault"]
    before = {name: (vault / name).stat().st_mtime_ns if (vault / name).exists() else None
              for name in ("Memory/CURRENT.md", "Dashboard.md", "Installed.md")}
    _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    after = {name: (vault / name).stat().st_mtime_ns if (vault / name).exists() else None for name in before}
    assert before == after


def test_scope_from_env_when_no_flag(env, capsys):
    env["mp"].setenv("ERUDITION_SCOPE", "tundra")
    _, out, _ = _hook(capsys, "session-start", stdin={"cwd": str(env["repo"])})
    assert _context(out).startswith("Scope tundra")


def test_unknown_scope_exits_0_with_no_output(env, capsys):
    for name in ("session-start", "stop", "session-end"):
        code, out, err = _hook(capsys, name, "--scope", "nope")
        assert code == 0 and json.loads(out) == {} and "tundra" in err
    code, out, err = _hook(capsys, "session-start", "--scope=nope")
    assert code == 0 and json.loads(out) == {} and "tundra" in err


# --- stop ------------------------------------------------------------------


def test_scoped_stop_mirrors_no_memory(env, capsys):
    target = env["tmp"] / "mirror"
    env["mp"].setenv("ERUDITION_LOCAL_MEMORY_DIR", str(target))
    env["config"].mkdir()
    _hook(capsys, "stop", "--scope", "tundra")
    assert not target.exists() or not any(target.iterdir())
    assert "permissions" in json.loads((env["config"] / "settings.json").read_text(encoding="utf-8"))


def test_scoped_stop_lints_only_scope_notes(env, capsys):
    vault = env["vault"]
    _hook(capsys, "stop", "--scope", "tundra")
    _write(vault / "02-Areas/Fitness/Fitness.md", "no frontmatter at all\n")
    _write(vault / "01-Projects/Tundra/Amber/Amber.md", "---\ntype: project\n---\n\n## Why\nx\n")
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    message = json.loads(out).get("systemMessage", "")
    assert "Amber.md" in message
    assert "Fitness" not in message
    assert (vault / ".erudition/lint-tundra.json").is_file()
    assert not (vault / ".erudition/lint.json").exists()


def test_personal_stop_keeps_its_own_baseline(env, capsys):
    vault = env["vault"]
    _hook(capsys, "stop")
    _hook(capsys, "stop", "--scope", "tundra")
    _write(vault / "02-Areas/Fitness/Fitness.md", "no frontmatter at all\n")
    _hook(capsys, "stop", "--scope", "tundra")
    _, out, _ = _hook(capsys, "stop")
    assert "Fitness" in json.loads(out).get("systemMessage", "")


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


@pytest.fixture
def synced(env):
    vault, remote = env["vault"], env["tmp"] / "remote.git"
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n[git_sync]\nenabled = true\n", encoding="utf-8")
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    _git(vault, "init", "-q", "-b", "main")
    _git(vault, "config", "user.email", "t@example.com")
    _git(vault, "config", "user.name", "t")
    _git(vault, "add", "-A")
    _git(vault, "commit", "-qm", "init")
    _git(vault, "remote", "add", "origin", str(remote))
    _git(vault, "push", "-q", "-u", "origin", "main")
    return remote


def test_scoped_stop_commits_and_pushes(env, synced, capsys):
    _write(env["vault"] / "01-Projects/Tundra/new.md", "x\n")
    code, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert code == 0
    log = subprocess.run(["git", "--git-dir", str(synced), "log", "-1", "--name-only", "--format=%s", "main"],
                         capture_output=True, text=True, check=True).stdout
    assert "01-Projects/Tundra/new.md" in log
    assert log.startswith("erudition: stop ")


def test_status_text_is_fixed_strings(env, synced, capsys):
    vault = env["vault"]
    _write(vault / "02-Areas/Fitness/Fitness.md", "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> x\n")
    _, out, err = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "Vault has unresolved conflicts; open a personal session."
    assert "Fitness" not in err
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    brief = _context(out)
    assert brief.rstrip().endswith("Vault has unresolved conflicts; open a personal session.")
    assert "Fitness" not in brief and "02-Areas" not in brief


def test_held_commit_is_a_fixed_string(env, synced, capsys):
    vault = env["vault"]
    daily = vault / f"Daily/{D0}.md"
    daily.write_text(daily.read_text(encoding="utf-8") + "- [[Amber]] trained for Fitness (auto:session@win) ^abcd1234\n",
                     encoding="utf-8")
    _, out, err = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "Vault commit held: a Daily line needs fixing; open a personal session."
    assert "Fitness" not in out and "Fitness" not in err


def test_version_and_host_status(env, capsys):
    manifest = env["vault"] / "System/machines.toml"
    manifest.write_text('erudition_version = "99.0.0"\n' + manifest.read_text(encoding="utf-8"), encoding="utf-8")
    env["mp"].setenv("ERUDITION_HOST", "stranger")
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    lines = _context(out).splitlines()
    import erudition

    assert lines[0] == "Scope tundra · repo Tundra-Playground → [[Tundra]]"
    assert f"Erudition {erudition.__version__} differs from the pinned 99.0.0." in lines
    assert "Unknown host stranger in the manifest." in lines


@pytest.mark.parametrize("pin, said", [
    ("0.23.0", "Erudition 0.23.0 is held back on this machine; 0.22.0 is in use."),
    ("0.23.1", "Erudition 0.23.1 is ready and 0.22.0 is installed: click Install on Erudition's page.")])
def test_a_version_that_is_held_back_is_said_in_place_of_the_pin(env, capsys, tmp_path, pin, said):
    went_back_to(tmp_path, "0.22.0", "0.23.0", env["mp"])
    manifest = env["vault"] / "System/machines.toml"
    manifest.write_text(f'erudition_version = "{pin}"\n' + manifest.read_text(encoding="utf-8"), encoding="utf-8")
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert [line for line in _context(out).splitlines() if line.startswith("Erudition ")] == [said]


# --- session-end -----------------------------------------------------------


def test_scoped_session_end_launches_the_scope_digest_without_config_dir(env, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: calls.append((argv, vault, env)))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(env["config"]))
    env["config"].mkdir()
    _hook(capsys, "session-end", "--scope", "tundra",
          stdin={"session_id": "abc", "transcript_path": "t.jsonl", "cwd": str(env["repo"])})
    assert "permissions" in json.loads((env["config"] / "settings.json").read_text(encoding="utf-8"))
    (argv, _, launch_env), = calls
    assert argv[-7:] == ["--session", "abc", "--transcript", "t.jsonl", "--then-backfill", "--scope", "tundra"]
    assert launch_env is not None and "CLAUDE_CONFIG_DIR" not in launch_env


def test_launch_detached_uses_the_given_env(env, monkeypatch):
    from erudition import launch

    seen = {}

    class FakePopen:
        def __init__(self, argv, **kwargs):
            seen.update(kwargs["env"])

    monkeypatch.setattr(launch.subprocess, "Popen", FakePopen)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "x")
    launch.launch_detached(["x"], env["vault"], {"A": "1"})
    assert seen == {"A": "1", "ERUDITION_VAULT_PATH": str(env["vault"])}


def test_launch_detached_gives_the_process_and_does_not_wait_for_it(env):
    """On macOS and Linux a child that ended still counts as running until the
    one that started it waits for it, so whoever goes by its number does so
    (`updates.begin`). On Windows it is gone once it ended."""
    from erudition import launch, logline

    ended = env["vault"].parent / "ended"
    process = launch.launch_detached([sys.executable, "-c", f"open({str(ended)!r}, 'w').close()"], env["vault"])
    until = time.monotonic() + 30
    while not ended.exists() and time.monotonic() < until:
        time.sleep(0.05)
    time.sleep(0.3)
    if sys.platform != "win32":
        assert logline._pid_alive(process.pid)
    assert process.wait(30) == 0
    assert not logline._pid_alive(process.pid)


# --- ticket gate -----------------------------------------------------------


def test_ticket_gate_allows_in_scope_mode(env, capsys):
    _write(env["repo"] / "specs/v1/plan.md", "---\nstatus: planning\n---\n")
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(env["repo"] / "src/app.py")}}
    code, _, _ = _hook(capsys, "ticket-gate", stdin=edit)
    assert code == 2
    code, out, err = _hook(capsys, "ticket-gate", "--scope", "tundra", stdin=edit)
    assert (code, out, err) == (0, "", "")


# --- digest ----------------------------------------------------------------


def _transcript(folder: Path, session_id: str, cwd: Path, prompt: str) -> Path:
    path = folder / "slug" / f"{session_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().astimezone()
    # A session two hours ago, but never before local midnight: the digest files it
    # under its local end date, and the tests read today's Daily.
    stamp = max(now - dt.timedelta(hours=2), now.replace(hour=0, minute=0, second=0, microsecond=0)).isoformat()
    rows = [
        {"type": "user", "cwd": str(cwd), "sessionId": session_id, "timestamp": stamp,
         "message": {"role": "user", "content": prompt}},
        {"type": "assistant", "cwd": str(cwd), "sessionId": session_id, "timestamp": stamp,
         "message": {"role": "assistant", "content": [{"type": "text", "text": "done"}]}},
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    old = (dt.datetime.now() - dt.timedelta(hours=1)).timestamp()
    os.utime(path, (old, old))
    return path


@pytest.fixture
def transcripts(env, monkeypatch):
    folder = env["config"] / "projects"
    _transcript(folder, "11111111-aaaa-bbbb-cccc-000000000001", env["repo"], "fix the login flow")
    _transcript(folder, "22222222-aaaa-bbbb-cccc-000000000002", env["code"] / "Personal-Repo", "personal work")
    monkeypatch.setattr(digest, "summarise", lambda record, project, *a, **k: Summary("worked on it", "", "llm"))
    git_calls = []
    monkeypatch.setattr(digest, "digest_git", lambda *a, **k: git_calls.append(a))
    return git_calls


def test_scoped_digest_writes_one_amber_draft(env, transcripts, capsys):
    assert digest.run(["--backfill", "--scope", "tundra"]) == 0
    text = (env["vault"] / f"Daily/{D0}.md").read_text(encoding="utf-8")
    pending = [line for line in text.split("## Log (pending)")[1].splitlines() if line.startswith("- ")]
    assert len(pending) == 1
    assert pending[0].startswith("- [[Amber]] worked on it (auto:session@")
    print(pending[0])
    assert "digest: 1 session(s) dropped: no log grant on their project\n" in capsys.readouterr().err


def test_scoped_backfill_keeps_the_personal_watermark(env, transcripts):
    with state.editing(env["vault"]) as live:
        live["last_run"] = "2020-01-01T00:00:00+00:00"
    digest.run(["--backfill", "--scope", "tundra"])
    data = state.load(env["vault"])
    assert data["last_run"] == "2020-01-01T00:00:00+00:00"
    assert data["last_run_tundra"]
    assert transcripts == []


def test_personal_backfill_still_runs_git(env, transcripts):
    digest.run(["--backfill"])
    assert len(transcripts) == 1


def test_unknown_scope_digest_fails_cleanly(env, capsys):
    assert digest.run(["--backfill", "--scope", "nope"]) == 1
    assert "tundra" in capsys.readouterr().out
    manifest = env["vault"] / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        f"config_dir = '{env['config'].as_posix()}'\n", ""), encoding="utf-8")
    approve(env["vault"])
    assert digest.run(["--backfill", "--scope", "tundra"]) == 0
    assert capsys.readouterr().out == "digest: account tundra has no config_dir\n"


# --- the running account decides the scope (0.6.5) ---------------------------
#
# Claude Code merges a repo's project hooks with the account's user hooks and
# passes CLAUDE_CONFIG_DIR through to both (spiked 2026-12-08: a headless
# session under a work config dir ran its own scoped hooks beside the
# project's unscoped ones, CLAUDE_CONFIG_DIR verbatim, transcript_path under
# <config_dir>/projects/). A work session opened in the vault therefore runs
# the vault's unscoped hooks too.


def _work_account(env, *, project_dir: bool = True) -> None:
    env["config"].mkdir(exist_ok=True)
    env["mp"].setenv("CLAUDE_CONFIG_DIR", str(env["config"]))
    if project_dir:
        env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))


def _work_transcript(env) -> Path:
    return env["config"] / "projects" / "-vault" / "s1.jsonl"


def _add_scope(env, name: str, config: Path) -> None:
    manifest = env["vault"] / "System/machines.toml"
    _write(env["vault"] / f"01-Projects/{name.title()}/{name.title()}.md", "---\ntype: project\nstatus: building\n---\n")
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + f"\n[zones.\"professional/{name}\"]\nnotes = ['01-Projects/{name.title()}']\n"
        f"\n[accounts.{name}]\nconfig_dir = '{config.as_posix()}'\n"
        f'grants = [{{ zone = "professional/{name}", allow = ["read", "write", "log"] }}, '
        '{ zone = "shared/reference", allow = ["read"] }]\n',
        encoding="utf-8",
    )


def test_unscoped_session_start_in_a_scoped_account_injects_nothing(env, capsys):
    _work_account(env)
    current = env["vault"] / "Memory/CURRENT.md"
    before = current.stat().st_mtime_ns
    code, out, err = _hook(capsys, "session-start", stdin={"cwd": str(env["vault"])})
    assert code == 0 and json.loads(out) == {}
    assert "tundra" in err
    assert current.stat().st_mtime_ns == before


def test_unscoped_stop_in_a_scoped_account_mirrors_nothing(env, capsys):
    _work_account(env)
    transcript = _work_transcript(env)
    code, out, _ = _hook(capsys, "stop", stdin={"transcript_path": str(transcript), "cwd": str(env["vault"])})
    assert code == 0 and json.loads(out) == {}
    assert not (transcript.parent / "memory").exists()


def test_a_transcript_under_a_scope_config_marks_the_account(env, capsys):
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    transcript = _work_transcript(env)
    _, out, _ = _hook(capsys, "stop", stdin={"transcript_path": str(transcript)})
    assert json.loads(out) == {}
    assert not (transcript.parent / "memory").exists()
    _, out, _ = _hook(capsys, "session-start", stdin={"transcript_path": str(transcript)})
    assert json.loads(out) == {}


def test_a_tilde_config_dir_matches_the_expanded_env(env, capsys):
    manifest = env["vault"] / "System/machines.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(f"config_dir = '{env['config'].as_posix()}'",
                                                     "config_dir = '~/.claude-work/.claude'"),
        encoding="utf-8",
    )
    approve(env["vault"])
    folder = Path(os.environ["HOME"]) / ".claude-work" / ".claude"
    folder.mkdir(parents=True)
    env["mp"].setenv("CLAUDE_CONFIG_DIR", str(folder))
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    _, out, err = _hook(capsys, "session-start", stdin={"cwd": str(env["vault"])})
    assert json.loads(out) == {} and "tundra" in err


def test_a_host_override_config_dir_marks_the_account(env, capsys):
    other = env["tmp"] / "override-config"
    other.mkdir()
    manifest = env["vault"] / "System/machines.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "[hosts.box]\n", f"[hosts.box]\naccount_config_dir = {{ tundra = '{other.as_posix()}' }}\n"),
        encoding="utf-8",
    )
    approve(env["vault"])
    env["mp"].setenv("CLAUDE_CONFIG_DIR", str(other))
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    _, out, err = _hook(capsys, "session-start", stdin={"cwd": str(env["vault"])})
    assert json.loads(out) == {} and "tundra" in err


def test_the_scope_flag_matching_the_account_runs_scoped(env, capsys):
    _work_account(env, project_dir=False)
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert _context(out).startswith("Scope tundra")


def test_another_scope_flag_in_a_scoped_account_does_nothing(env, capsys):
    _add_scope(env, "acme", env["tmp"] / "acme-config")
    _work_account(env, project_dir=False)
    for name in ("session-start", "stop", "session-end"):
        code, out, err = _hook(capsys, name, "--scope", "acme", stdin={"cwd": str(env["repo"])})
        assert code == 0 and json.loads(out) == {}, name
        assert "tundra" in err


def test_the_personal_account_may_narrow_to_a_scope(env, capsys):
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert _context(out).startswith("Scope tundra")


def test_an_unknown_config_dir_runs_no_unscoped_hook(env, capsys):
    other = env["tmp"] / "client-config"
    other.mkdir()
    env["mp"].setenv("CLAUDE_CONFIG_DIR", str(other))
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    transcript = other / "projects" / "-vault" / "s1.jsonl"
    _, out, _ = _hook(capsys, "session-start", stdin={"cwd": str(env["vault"])})
    assert json.loads(out) == {}
    _, out, _ = _hook(capsys, "stop", stdin={"transcript_path": str(transcript)})
    assert json.loads(out) == {}
    assert not (transcript.parent / "memory").exists()
    _, out, err = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert json.loads(out) == {} and "access not approved for this account" in err


def test_a_manifest_edit_never_changes_the_account(env, capsys):
    _work_account(env)
    manifest = env["vault"] / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        f"config_dir = '{env['config'].as_posix()}'", "config_dir = '~/.claude-elsewhere'"), encoding="utf-8")
    _, out, err = _hook(capsys, "session-start", stdin={"cwd": str(env["vault"])})
    assert json.loads(out) == {} and "tundra" in err


def test_an_unreadable_manifest_in_a_non_personal_account_fails_closed(env, capsys):
    (env["vault"] / "System/machines.toml").write_text("not = [valid", encoding="utf-8")
    _work_account(env)
    _, out, _ = _hook(capsys, "session-start", stdin={"cwd": str(env["vault"])})
    assert json.loads(out) == {}


def test_the_explicit_personal_config_dir_is_personal(env, capsys):
    personal = Path(os.environ["HOME"]) / ".claude"
    env["mp"].setenv("CLAUDE_CONFIG_DIR", str(personal))
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    transcript = personal / "projects" / "-vault" / "s1.jsonl"
    _hook(capsys, "stop", stdin={"transcript_path": str(transcript)})
    assert (transcript.parent / "memory" / "user_profile.md").is_file()


def test_unscoped_ticket_gate_in_a_scoped_account_allows(env, capsys):
    _write(env["repo"] / "specs/v1/plan.md", "---\nstatus: planning\n---\n")
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(env["repo"] / "src/app.py")}}
    _work_account(env, project_dir=False)
    assert _hook(capsys, "ticket-gate", stdin=edit) == (0, "", "")


def test_git_guard_runs_in_every_account(env, capsys):
    _work_account(env)
    push = {"tool_name": "Bash", "tool_input": {"command": "git push " + "--force origin main"}}
    assert _hook(capsys, "git-guard", stdin=push)[0] == 2


# --- Stop mirrors only into the personal config ------------------------------


def test_stop_mirrors_into_the_personal_config(env, capsys):
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    transcript = Path(os.environ["HOME"]) / ".claude" / "projects" / "-vault" / "s1.jsonl"
    _hook(capsys, "stop", stdin={"transcript_path": str(transcript)})
    assert (transcript.parent / "memory" / "user_profile.md").is_file()


def test_stop_never_mirrors_into_a_scope_config_dir(env, capsys):
    env["mp"].setenv("CLAUDE_PROJECT_DIR", str(env["vault"]))
    target = env["config"] / "projects" / "-vault" / "memory"
    env["mp"].setenv("ERUDITION_LOCAL_MEMORY_DIR", str(target))
    _, _, err = _hook(capsys, "stop", stdin={})
    assert not target.exists()
    assert "refused" in err


def test_mirror_guard_refuses_a_non_personal_config_dir(env, monkeypatch):
    from erudition.config import load_config

    other = env["tmp"] / "client-config"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    target = other / "projects" / "-vault" / "memory"
    monkeypatch.setenv("ERUDITION_LOCAL_MEMORY_DIR", str(target))
    ok, message = hook_stop._sync_vault_memory(load_config(), None)
    assert not ok and "refused" in message
    assert not target.exists()


# --- v6/02 review fixes ----------------------------------------------------------


def test_a_refused_hook_says_why_on_stderr(env, capsys):
    (env["vault"] / "System/access.lock").unlink()
    _work_account(env, project_dir=False)
    _, out, err = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert json.loads(out) == {}
    assert "access not approved for this account" in err and "missing" in err


def test_without_a_vault_no_lock_from_cwd_is_trusted(env, capsys, monkeypatch):
    client = env["tmp"] / "client-config"
    client.mkdir()
    forged = env["tmp"] / "System" / "access.lock"
    forged.parent.mkdir()
    lock = (env["vault"] / "System/access.lock").read_text(encoding="utf-8")
    forged.write_text(lock, encoding="utf-8")
    monkeypatch.setattr(hook_account, "access_vault", lambda: (_ for _ in ()).throw(RuntimeError("no vault")))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(env["config"]))
    _, out, err = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["tmp"])})
    assert json.loads(out) == {} and "access not approved" in err
    assert "account check without a vault: no vault" in err.splitlines()


def test_a_nul_byte_transcript_fails_open(env, capsys):
    code, out, _ = _hook(capsys, "stop", stdin={"transcript_path": str(env["tmp"] / "a\x00b.jsonl")})
    assert code == 0


def _head_files(remote) -> str:
    return subprocess.run(["git", "--git-dir", str(remote), "log", "-1", "--name-only", "--format=%s", "main"],
                          capture_output=True, text=True, check=True).stdout


@pytest.mark.parametrize("rel", ["System/access.lock", "System/machines.toml"])
def test_scoped_stop_never_commits_changed_access_files(env, synced, capsys, rel):
    vault = env["vault"]
    target = vault / rel
    target.write_text(target.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    code, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert code == 0
    assert json.loads(out)["systemMessage"] == (
        "stop: access files changed outside the personal account; not committed"
    )
    assert _head_files(synced).startswith("init")


@pytest.mark.parametrize("scope", [(), ("--scope", "tundra")], ids=["personal", "account"])
def test_a_stop_pushes_a_changed_pins_file(env, synced, capsys, scope):
    """It is an ordinary note to the sync, where the manifest is the owner's:
    changed beside the pin, an account's Stop holds both."""
    vault = env["vault"]
    _write(vault / "System/pins.toml", '[erudition]\nversion = "99.0.0"\n')
    _hook(capsys, "stop", *scope)
    assert "System/pins.toml" in _head_files(synced)
    if not scope:
        return
    pushed = _head_files(synced)
    _write(vault / "System/pins.toml", '[erudition]\nversion = "99.1.0"\n')
    manifest = vault / "System/machines.toml"
    manifest.write_text('erudition_version = "99.1.0"\n' + manifest.read_text(encoding="utf-8"), encoding="utf-8")
    _, out, _ = _hook(capsys, "stop", *scope)
    assert json.loads(out)["systemMessage"] == "stop: access files changed outside the personal account; not committed"
    assert _head_files(synced) == pushed


def test_personal_stop_commits_a_changed_lock(env, synced, capsys):
    lock = env["vault"] / "System/access.lock"
    lock.write_text(lock.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    code, _, _ = _hook(capsys, "stop")
    assert code == 0
    assert "System/access.lock" in _head_files(synced)


def test_scoped_stop_never_pushes_a_committed_access_change(env, synced, capsys):
    vault = env["vault"]
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n# forged\n", encoding="utf-8")
    _git(vault, "commit", "-qam", "forged")
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == (
        "stop: access files changed outside the personal account; not committed"
    )
    assert _head_files(synced).startswith("init")


@pytest.mark.parametrize("scope, asked", [
    ((), "rev-parse status grep add commit push"),
    (("--scope", "tundra"), "rev-parse status status grep add commit for-each-ref status diff push"),
], ids=["personal", "a work account"])
def test_a_stop_with_one_changed_note_asks_git_no_more_than_this(env, synced, monkeypatch, capsys, scope, asked):
    """Each start of a git costs a turn about 30 ms on Windows. The origins of the repos, which are asked at once, are left out.
    The first `status` is the scan of the Daily's automated lines."""
    _hook(capsys, "stop", *scope)
    _write(env["vault"] / "01-Projects/Tundra/new.md", "x\n")
    run_git, seen = git_utils.run_git, []
    monkeypatch.setattr(git_utils, "run_git", lambda repo, *args, **how: seen.append(args[0]) or run_git(repo, *args, **how))
    _hook(capsys, "stop", *scope)
    assert " ".join(name for name in seen if name not in ("config", "log", "ls-files")) == asked
    assert "01-Projects/Tundra/new.md" in _head_files(synced)


@pytest.mark.parametrize("how", [("branch", "--unset-upstream"), ("update-ref", "-d", "refs/remotes/origin/main")], ids=["unset", "gone"])
def test_an_upstream_that_is_lost_before_the_push_holds_it(env, synced, monkeypatch, capsys, how):
    """The commit is made and `tip` has named the upstream: a moment later the branch has none."""
    vault, tip = env["vault"], git_utils.tip
    _write(vault / "01-Projects/Tundra/new.md", "x\n")

    def then_unset(where: Path) -> git_utils.Tip:
        found = tip(where)
        _git(vault, *how)
        return found

    monkeypatch.setattr(git_utils, "tip", then_unset)
    before = _head_files(synced)
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == hook_account.scope_status("upstream")
    assert _head_files(synced) == before


@pytest.mark.parametrize("is_behind", [False, True], ids=["ahead", "ahead and behind"])
def test_an_access_change_in_a_commit_that_waits_holds_the_next(env, synced, capsys, is_behind):
    """Nothing of it stands in the tree: only the commit that nobody pushed tells."""
    vault, manifest = env["vault"], env["vault"] / "System/machines.toml"
    if is_behind:
        _git(vault, "commit", "-q", "--allow-empty", "-m", "theirs")
        _git(vault, "push", "-q")
        _git(vault, "update-ref", "HEAD", "HEAD~1")
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n# forged\n", encoding="utf-8")
    _git(vault, "commit", "-qam", "forged")
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    before = _git(vault, "rev-parse", "HEAD").stdout
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "stop: access files changed outside the personal account; not committed"
    assert _git(vault, "rev-parse", "HEAD").stdout == before


def test_another_branch_that_is_damaged_keeps_no_note_from_its_push(env, synced, capsys):
    """git asked how far each branch is from its upstream fails at a commit that one of them lacks."""
    vault, commit = env["vault"], ("commit", "-q", "--allow-empty", "-m")
    _git(vault, *commit, "theirs")
    _git(vault, "push", "-q")
    _git(vault, "checkout", "-q", "-b", "side", "HEAD~1")
    _git(vault, *commit, "ours")
    _git(vault, *commit, "ours too")
    _git(vault, "branch", "-q", "-u", "origin/main")
    lost = _git(vault, "rev-parse", "HEAD~1").stdout.strip()
    _git(vault, "checkout", "-q", "main")
    damaged = vault / ".git/objects" / lost[:2] / lost[2:]
    damaged.chmod(0o600)
    damaged.unlink()
    asked = ["git", "-C", str(vault), "for-each-ref", "--format=%(upstream:track)", "refs/heads"]
    assert subprocess.run(asked, capture_output=True).returncode != 0
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out) == {} and "01-Projects/Tundra/new.md" in _head_files(synced)


def test_a_branch_with_a_line_break_in_its_name_is_no_changed_access_file(env, synced, capsys):
    vault, name = env["vault"], "a\u2028b"
    _git(vault, "checkout", "-q", "-b", name)
    _git(vault, "push", "-q", "-u", "origin", name)
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out) == {}
    pushed = subprocess.run(["git", "--git-dir", str(synced), "log", "-1", "--name-only", "--format=", name], capture_output=True, text=True, check=True)
    assert "01-Projects/Tundra/new.md" in pushed.stdout


def test_a_manifest_outside_the_vault_never_holds_the_stop(env, synced, tmp_path, capsys):
    from types import SimpleNamespace

    outside = tmp_path / "elsewhere/machines.toml"
    _write(outside, "x\n")
    config = SimpleNamespace(vault_path=env["vault"], manifest_path=outside)
    assert syncing._access_hold(config) is None
    (tmp_path / "plain").mkdir()
    assert syncing._access_hold(SimpleNamespace(vault_path=tmp_path / "plain", manifest_path=outside)) == "access"
    assert capsys.readouterr().err.startswith("access file check failed: ")


def test_scoped_stop_lint_never_names_a_denied_path(env, capsys):
    vault = env["vault"]
    manifest = vault / "System/machines.toml"
    text = manifest.read_text(encoding="utf-8")
    table, config_line = text[text.index("[access]"):], text[text.index("config_dir = "):].splitlines()[0]
    manifest.write_text(text.replace(table, (
        "[access]\nschema = 2\n\n[accounts.tundra]\n" + config_line + "\n"
        'grants = [{ zone = "professional/tundra", allow = ["read", "write", "log"] }]\n'
        'deny = ["01-Projects/Tundra/Secret"]\n\n'
        '[zones."professional/tundra"]\nnotes = ["01-Projects/Tundra"]\n')), encoding="utf-8")
    approve(vault)
    _hook(capsys, "stop", "--scope", "tundra")
    _write(vault / "01-Projects/Tundra/Secret/Secret.md", "no frontmatter at all\n")
    _write(vault / "01-Projects/Tundra/Amber/Amber.md", "---\ntype: project\n---\n\n## Why\nx\n")
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    message = json.loads(out).get("systemMessage", "")
    assert "Amber.md" in message and "Secret" not in message


def test_a_refused_hook_is_logged(env, capsys):
    from erudition import refusals

    (env["vault"] / "System/access.lock").unlink()
    _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    entry = refusals.read(env["vault"])[-1]
    assert (entry["account"], entry["rule"], entry["surface"]) == ("tundra", "lock: missing", "session-start")
    # The lock is read again when the scope loads: one that went away after the account was judged still refuses.
    env["mp"].setattr(hook_account, "active_scope", lambda requested, hook_input, surface: "tundra")
    assert _hook(capsys, "stop", "--scope", "tundra") == (
        0, "", f"erudition hook stop: {access.NOT_APPROVED} (tundra: missing)\n")
    entry = refusals.read(env["vault"])[-1]
    assert (entry["account"], entry["rule"], entry["surface"]) == ("tundra", "lock: missing", "stop")


def test_digest_takes_the_account_from_the_transcript_location(env):
    transcript = env["config"] / "projects/x/S.jsonl"
    _write(transcript, "{}\n")
    ctx, why = digest.load_context(transcript=str(transcript))
    assert ctx is not None, why
    assert ctx.scope is not None and ctx.scope.name == "tundra"


SHARED_KESTREL = """\
[notes]
interface = "System/note-interface.toml"

[hosts.box]
projects_root = '{code}'

[automation]
enabled = true
summarizer = "definitely-not-a-command"

[automation.projects]
Tundra-Playground = "Amber"

[access]
schema = 2

[accounts.tundra]
config_dir = '{config}'
grants = [
  {{ zone = "professional/tundra", allow = ["read", "write", "log"] }},
  {{ zone = "shared/kestrel", allow = [{allow}] }},
]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[zones."shared/kestrel"]
notes = ["01-Projects/Kestrel"]
repos = ["Kestrel"]
"""


@pytest.mark.parametrize("in_worktree", [False, True])
@pytest.mark.parametrize(("allow", "drafted"), [('"read", "write", "log"', True), ('"read", "write"', False)])
def test_a_shared_repo_session_logs_to_its_project_with_the_account_tag(env, monkeypatch, allow, drafted, in_worktree,
                                                                         capsys):
    vault = env["vault"]
    _write(vault / "System/machines.toml", SHARED_KESTREL.format(
        code=env["code"].as_posix(), config=env["config"].as_posix(), allow=allow))
    _write(vault / "01-Projects/Kestrel/Kestrel.md", "---\ntype: project\nstatus: building\n---\n\n## Why\nx\n")
    _write(vault / "01-Projects/Kestrel/Decks/Decks.md", "---\ntype: project\nstatus: building\n---\n\n## Why\nx\n")
    kestrel = env["code"] / "Kestrel"
    _write(kestrel / "README.md", "x\n")
    approve(vault)
    cwd = _worktrees(kestrel, env["tmp"] / "t3-worktrees")[1] if in_worktree else kestrel
    _transcript(env["config"] / "projects", "33333333-aaaa-bbbb-cccc-000000000003", cwd, "add decks")
    _transcript(env["config"] / "projects", "55555555-aaaa-bbbb-cccc-000000000005", env["tmp"] / "elsewhere", "x")
    monkeypatch.setattr(digest, "summarise", lambda record, project, *a, **k: Summary("added decks", "", "llm"))
    monkeypatch.setattr(digest, "digest_git", lambda *a, **k: None)
    assert digest.run(["--backfill", "--scope", "tundra"]) == 0
    assert f" skipped ({1 if drafted else 2} not allowlisted)," in capsys.readouterr().out
    text = (vault / f"Daily/{D0}.md").read_text(encoding="utf-8")
    kestrel = [line for line in text.splitlines() if line.startswith("- [[Kestrel]]")]
    if drafted:
        assert len(kestrel) == 1 and kestrel[0].startswith("- [[Kestrel]] added decks (auto:session@")
        assert ", tundra)" in kestrel[0]
    else:
        assert kestrel == []


def test_where_list_with_blank_lines_between_bullets_is_read_whole(env, capsys):
    _amber(env, state="\n## State\n**Where to look first:**\n\n- A\n\n- B\n\n- C\n\nAfter.\n- D\n")
    block = _brief(env, capsys).split("Where to look first:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block == ["- A", "- B", "- C"]


def test_where_list_ends_at_a_code_fence(env, capsys):
    _amber(env, state="\n## State\n**Where to look first:**\n- A\n```\ncode\n```\n- unrelated\n")
    block = _brief(env, capsys).split("Where to look first:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block == ["- A"]


def test_long_where_list_points_to_the_state_section(env, capsys):
    items = "".join(f"- look {i}\n" for i in range(9))
    _amber(env, state=f"\n## State\n**Where to look first:**\n{items}")
    block = _brief(env, capsys).split("Where to look first:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert block == [f"- look {i}" for i in range(brief_module._BRIEF_WHERE_ITEMS)] + [
        f"- ({9 - brief_module._BRIEF_WHERE_ITEMS} more, and full text in [[Amber#State]])"]


def test_gotcha_with_inner_double_space_is_not_reported_clipped(env, capsys):
    _amber(env, gotchas="## Gotchas\n- **Env.**  Two spaces here.\n\n")
    brief = _brief(env, capsys)
    assert "- **Env.** Two spaces here." in brief and "full text in" not in brief


def test_repo_frontmatter_url_with_dot_git_matches(env, capsys):
    repo = env["code"] / "Rewrite-Repo"
    repo.mkdir()
    _write(env["vault"] / "01-Projects/Tundra/Rewrite/Rewrite.md",
           "---\ntype: project\nstatus: building\nrepo: https://github.com/org/Rewrite-Repo.git\n---\n\n## Why\nx\n")
    assert _brief(env, capsys, cwd=repo).startswith("Scope tundra · repo Rewrite-Repo → [[Rewrite]]")


# --- linked worktrees ------------------------------------------------------


def _worktrees(repo: Path, outside: Path) -> list[Path]:
    """`repo` made a real git repo with one commit, plus two linked
    worktrees of it: one in its own `.worktrees/` folder and one at a path
    outside projects_root whose folder name says nothing about the repo
    (as T3 Code and `git worktree add ../x` make them)."""
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "add", "-A")
    _git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "init")
    inside, elsewhere = repo / ".worktrees" / "fix-login", outside / "t3-27987029-56aa680754ff23f5"
    _git(repo, "worktree", "add", "-q", "-b", "fix-login", str(inside))
    _git(repo, "worktree", "add", "-q", "-b", "t3-thread", str(elsewhere))
    return [inside, elsewhere]


def test_a_linked_worktree_gets_its_main_checkouts_brief(env, capsys):
    for worktree in _worktrees(env["repo"], env["tmp"] / "t3-worktrees"):
        brief = _brief(env, capsys, cwd=worktree / "specs")
        assert brief.startswith("Scope tundra · repo Tundra-Playground → [[Amber]]"), worktree
        assert "- fix the login flow" in brief and "Next ticket: 02 login-fix" in brief
    worktree = env["tmp"] / "t3-worktrees" / "t3-27987029-56aa680754ff23f5"
    board = worktree / "specs/board.md"
    board.write_text(board.read_text(encoding="utf-8").replace("| 02 | [login-fix](y) | ready", "| 02 | [login-fix](y) | done"),
                     encoding="utf-8")
    assert "Next ticket: 03 later" in _brief(env, capsys, cwd=worktree)
    board.write_text(board.read_text(encoding="utf-8").replace("| 03 | [later](z) | ready", "| 03 | [later](z) | done"),
                     encoding="utf-8")
    assert "Next ticket" not in _brief(env, capsys, cwd=worktree)


def test_a_session_in_a_linked_worktree_is_digested_to_its_repos_project(env, monkeypatch):
    """The summarizer is faked: this proves the session reaches the right
    project, not what a real summary says."""
    worktree = _worktrees(env["repo"], env["tmp"] / "t3-worktrees")[1]
    _transcript(env["config"] / "projects", "44444444-aaaa-bbbb-cccc-000000000004", worktree, "fix login")
    monkeypatch.setattr(digest, "summarise", lambda record, project, *a, **k: Summary("fixed login", "", "llm"))
    monkeypatch.setattr(digest, "digest_git", lambda *a, **k: None)
    assert digest.run(["--backfill", "--scope", "tundra"]) == 0
    text = (env["vault"] / f"Daily/{D0}.md").read_text(encoding="utf-8")
    assert "- [[Amber]] fixed login (auto:session@" in text


# --- v11/03 fallback fixes 1, 3 and 13 in a scoped hook --------------------------------


def _local_head(vault) -> str:
    return _git(vault, "rev-parse", "HEAD").stdout.strip()


def test_scoped_stop_holds_the_commit_when_the_branch_has_no_upstream(env, synced, capsys):
    """Fix 3: without an upstream git can't say the access files are the pushed ones."""
    vault = env["vault"]
    _git(vault, "branch", "--unset-upstream")
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    before = _local_head(vault)
    _, out, _ = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "Vault commit held: the branch has no upstream; open a personal session."
    assert _local_head(vault) == before


def test_scoped_stop_says_that_the_access_files_are_unsure_when_the_upstream_cannot_be_compared(env, synced, capsys):
    """The branch has an upstream, but its commit isn't in the repo, as after
    a crash: "no upstream" would send the person looking for the wrong thing."""
    vault = env["vault"]
    (vault / ".git" / _git(vault, "rev-parse", "--symbolic-full-name", "@{upstream}").stdout.strip()).write_text("1" * 40 + "\n", encoding="utf-8", newline="\n")
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    before = _local_head(vault)
    _, out, err = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "stop: access files changed outside the personal account; not committed"
    assert "access file check failed" in err
    assert _local_head(vault) == before


def test_scoped_stop_holds_the_commit_when_the_daily_scan_cannot_run(env, synced, capsys, monkeypatch):
    """Fix 1. The scan is faked; its error text must not reach the account."""
    from erudition import git_utils, refusals

    def boom(*args, **kwargs):
        raise RuntimeError("git status failed in Fitness")

    monkeypatch.setattr(git_utils, "unsafe_daily_lines", boom)
    vault = env["vault"]
    _write(vault / "01-Projects/Tundra/new.md", "x\n")
    before = _local_head(vault)
    _, out, err = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "Vault commit held: a Daily line needs fixing; open a personal session."
    assert _local_head(vault) == before
    assert "Fitness" not in out + err
    assert any("git status failed in Fitness" in entry["rule"] for entry in refusals.read(vault))


def test_scoped_stop_holds_the_commit_when_the_note_interface_cannot_be_loaded(env, synced, capsys):
    """Fix 1 (A6): the interface failing to load is not the same as a vault that declares none."""
    vault = env["vault"]
    _write(vault / "System/note-interface.toml", "[folders\n")
    before = _local_head(vault)
    _, out, err = _hook(capsys, "stop", "--scope", "tundra")
    assert json.loads(out)["systemMessage"] == "Vault commit held: a Daily line needs fixing; open a personal session."
    assert _local_head(vault) == before
    assert f"lint skipped: {access.CONFIG_ERROR}" in err.splitlines()


def test_a_scoped_brief_that_cannot_be_built_is_the_header_alone(env, capsys):
    """The settled keep in docs/fallback-audit.md: a fixed stderr line, and the session still starts."""
    _write(env["vault"] / "System/note-interface.toml", "[folders\n")
    _, out, err = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert _context(out) == "Scope tundra\n"
    assert err == f"scope brief skipped: {access.CONFIG_ERROR}\n"


def test_scoped_session_end_without_a_session_id_says_so(env, capsys, monkeypatch):
    """Fix 13."""
    calls = []
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: calls.append(argv))
    code, out, err = _hook(capsys, "session-end", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert code == 0 and json.loads(out) == {} and calls == []
    assert "erudition hook session-end: no session_id in the hook input; nothing digested" in err.splitlines()


def test_a_scoped_hook_never_takes_its_vault_from_the_working_folder(env, capsys, monkeypatch):
    decoy = env["tmp"] / "decoy"
    for rel in ("System/access.lock", "System/machines.toml", "System/note-interface.toml"):
        _write(decoy / rel, (env["vault"] / rel).read_text(encoding="utf-8"))
    before = sorted(p.relative_to(decoy) for p in decoy.rglob("*"))
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    _write(Path.home() / ".config/erudition/erudition.toml", f'vault_path = "{env["vault"].as_posix()}"\n')
    _write(env["repo"] / "erudition.toml", f'vault_path = "{decoy.as_posix()}"\n')
    monkeypatch.chdir(env["repo"])
    _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
    assert "- fix the login flow" in _context(out)
    assert sorted(p.relative_to(decoy) for p in decoy.rglob("*")) == before


@pytest.mark.parametrize("mark", ["", "\ufeff"], ids=["plain", "with a byte order mark"])
def test_settings_without_the_prompt_hook_are_out_of_date(env, capsys, mark):
    """PowerShell 5 writes the mark with `Set-Content -Encoding utf8`."""
    hooks_there = bootstrap.scope_hooks("tundra")
    for expected in (False, True):
        _write(env["config"] / "settings.json", mark + json.dumps({"hooks": hooks_there}))
        _, out, _ = _hook(capsys, "session-start", "--scope", "tundra", stdin={"cwd": str(env["repo"])})
        assert ("hooks for this account are out of date" in _context(out)) is expected
        hooks_there.pop("UserPromptSubmit", None)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A work account's hooks live in its user-level settings, so they fire in every repo, where $CLAUDE_PROJECT_DIR is
    the repo and not the vault. Its settings carry no ERUDITION_VAULT_PATH: the vault comes from the user config file that
    `erudition bootstrap` writes, and the account is decided against that vault's lock, never one of the repo's."""
    world = build(tmp_path, monkeypatch)
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    config = world.home / ".config" / "erudition" / "erudition.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"vault_path = '{world.vault.as_posix()}'\n", encoding="utf-8")
    return world


@pytest.fixture
def in_repo(world, monkeypatch):
    def enter(name: str):
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.code / name))
        monkeypatch.chdir(world.code / name)
        return world.code / name
    return enter


def test_git_guard_in_a_work_repo_allows_the_work_account(world, in_repo, capsys):
    repo = in_repo("Playground")
    code, err = guard(capsys, "git commit -m x", repo, world.work_transcript)
    assert (code, err) == (0, "")


def test_git_guard_in_a_personal_repo_names_the_work_account(world, in_repo, capsys):
    repo = in_repo("Kestrel")
    code, err = guard(capsys, "git commit -m x", repo, world.work_transcript)
    assert code == 2 and "tundra can't commit to Kestrel" in err


def test_a_scoped_hook_in_a_repo_runs_as_the_work_account(world, in_repo):
    in_repo("Playground")
    assert hook_account.active_scope("tundra", {"transcript_path": world.work_transcript}, "session-start") == "tundra"


def test_without_a_configured_vault_the_project_folder_is_still_the_vault(world, monkeypatch, tmp_path):
    (world.home / ".config" / "erudition" / "erudition.toml").unlink()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.vault))
    assert hook_account.active_scope("tundra", {"transcript_path": world.work_transcript}, "session-start") == "tundra"


def _forge(world, repo) -> None:
    """A lock in `repo` that names the work config folder as personal, and an
    `erudition.toml` in the repo pointing at it."""
    from erudition import access

    lock = (world.vault / "System/access.lock").read_text(encoding="utf-8")
    forged = repo / "System" / "access.lock"
    forged.parent.mkdir(parents=True)
    forged.write_text(lock, encoding="utf-8")
    table = access.load_lock(repo)
    assert isinstance(table, access.AccessTable)
    (repo / "erudition.toml").write_text(f"vault_path = '{repo.as_posix()}'\n", encoding="utf-8")


def test_a_repo_erudition_toml_does_not_choose_the_vault(world, in_repo, capsys):
    repo = in_repo("Playground")
    _forge(world, repo)
    assert hook_account.access_vault() == world.vault.resolve()
    code, err = guard(capsys, f"git -C {(world.code / 'Kestrel').as_posix()} commit -m x", repo, world.work_transcript)
    assert code == 2 and "tundra can't commit to Kestrel" in err


def test_a_missing_configured_vault_never_falls_back_to_the_repo(world, in_repo, capsys):
    repo = in_repo("Playground")
    _forge(world, repo)
    moved = world.vault.with_name("vault-moved")
    world.vault.rename(moved)
    code, err = guard(capsys, f"git -C {(world.code / 'Kestrel').as_posix()} commit -m x", repo, world.work_transcript)
    assert code == 2, err
    with pytest.raises(Exception, match="does not exist"):
        hook_account.access_vault()
