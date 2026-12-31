"""Tests for erudition/lint.py: rules L1–L18, the CLI and the Stop check."""

import contextlib
import json
import os
import random
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from types import SimpleNamespace

import own_temp
import pace
import pytest

from erudition import dailynote, hooks, lint
from erudition.interface import load_interface
from erudition.lint import lint_vault, parse_frontmatter, stop_check
from erudition.manifest import Manifest, folded
from erudition.vault import Vault

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
archive = "04-Archive"
memory = "Memory"
threads = "Memory/threads.md"
attachments = "Attachments"

[locations]
"01-Projects/*/{folder}.md" = "project"
"02-Areas/*/{folder}.md" = "area"
"03-Resources/**/*.md" = "resource"
"Daily/*/*.md" = "daily"

[types.project]
required = ["type", "status", "blocked"]
enums = { status = ["building", "paused", "done"] }
sections = ["Why", "State", "Objectives", "Decisions", "Links"]
optional_sections = ["Milestones", "Gotchas"]
tier = "note"

[types.resource]
required = ["type"]
sections = ["Summary", "Details", "Related"]
tier = "resource"

[types.daily]
required = ["type", "date"]

[tiers.note]
ideal = 4
caution = 8
action = 12

[tiers.resource]
ideal = 1
caution = 2
action = 3

[tiers.memory]
ideal = 2
caution = 3
action = 4

[tiers."CLAUDE.md"]
ideal = 1
caution = 2
action = 3

[exempt]
paths = ["00-Inbox/", "Templates/", "Memory/"]

[log]
sources = ["manual", "auto:session@*", "auto:git"]

[memory]
types = ["user", "feedback"]
"""

PROJECT = """\
---
type: project
status: {status}
blocked:
repo: {repo}
---

# {name}

## Why
Because.

## State
Fine.

## Objectives
### Later
- [ ] Something
### Someday
- [ ] A dream

## Milestones
- [x] 0.1 shipped ✅ 2026-11-01

## Decisions
- 2026-11-01: Chose A. Beat: B.

## Gotchas
- Watch out for C.

## Links
- [[{name}#Why|why]]
"""


def _project(name="Alpha", status="building", repo="Alpha", pad=0):
    return PROJECT.format(name=name, status=status, repo=repo) + ("\n" + "x" * pad + "\n" if pad else "")


def _write(vault, rel, body):
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(body, bytes):
        path.write_bytes(body)
    else:
        path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    _write(root, "System/note-interface.toml", INTERFACE)
    _write(root, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    _write(root, "01-Projects/Alpha/Alpha.md", _project())
    return root


def _interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


def _lint(vault):
    return lint_vault(vault, _interface(vault))


def _for(vault, path, rule=None):
    return [f for f in _lint(vault) if f.path == path and (rule is None or f.rule == rule)]


def test_a_clean_project_has_no_findings(vault):
    assert _lint(vault) == []


# --- frontmatter ------------------------------------------------------------------


def test_frontmatter_subset():
    text = "---\ntype: project\nblocked:\nrepo: 'D:\\x'\ntags: [a, b]\nlist:\n  - one\n  - two\nmetadata:\n  type: user\n---\nbody"
    data, start = parse_frontmatter(text)
    assert data == {
        "type": "project",
        "blocked": "",
        "repo": "D:\\x",
        "tags": ["a", "b"],
        "list": ["one", "two"],
        "metadata": {"type": "user"},
    }
    assert text.split("\n")[start] == "body"
    assert parse_frontmatter("no frontmatter") == ({}, 0)
    assert parse_frontmatter("---\nunclosed: yes\n") == ({}, 0)
    assert parse_frontmatter("# T\nkey: v\n---\nbody") == ({}, 0)
    assert parse_frontmatter("---\n  x: 1\nstatus\nlinks:\n  - https://x\n---")[0] == {"links": ["https://x"]}


# --- L1 ---------------------------------------------------------------------------


def test_l1_missing_required_field_is_an_error(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta").replace("blocked:\n", ""))
    found = _for(vault, "01-Projects/Beta/Beta.md", "L1")
    assert [(f.level, f.message) for f in found] == [("error", "frontmatter has no 'blocked' (project)")]


def test_l1_bad_enum_is_an_error(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta", status="dreaming"))
    (finding,) = _for(vault, "01-Projects/Beta/Beta.md", "L1")
    assert finding.level == "error" and "status is 'dreaming'" in finding.message


def test_l1_absolute_repo_is_a_warning(vault):
    for repo in ("D:\\GitHub\\Beta", "/home/me/code/Beta", "~/code/Beta"):
        _write(vault, "01-Projects/Beta/Beta.md", _project("Beta", repo=repo))
        (finding,) = _for(vault, "01-Projects/Beta/Beta.md", "L1")
        assert finding.level == "warn" and "absolute path" in finding.message


def test_l1_repo_url_is_fine(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta", repo="https://github.com/me/beta"))
    assert _for(vault, "01-Projects/Beta/Beta.md") == []


def test_l1_untyped_note_in_a_mapped_location_warns_once_and_nothing_else(vault):
    _write(vault, "01-Projects/Beta/Beta.md", "# Beta\n\n## Whatever\n" + "x" * 20000)
    found = _for(vault, "01-Projects/Beta/Beta.md")
    assert [(f.rule, f.level) for f in found] == [("L1", "warn")]
    assert "no type" in found[0].message


def test_l1_wrong_type_warns(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta").replace("type: project", "type: resource"))
    (finding,) = _for(vault, "01-Projects/Beta/Beta.md")
    assert finding.level == "warn" and "type is 'resource'" in finding.message


def test_l1_typed_note_outside_mapped_locations_is_checked(vault):
    _write(vault, "Elsewhere/Gamma.md", "---\ntype: project\n---\n")
    rules = {f.rule for f in _for(vault, "Elsewhere/Gamma.md")}
    assert "L1" in rules


# --- L2 ---------------------------------------------------------------------------


def test_l2_missing_section(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta").replace("## State\nFine.\n\n", ""))
    (finding,) = _for(vault, "01-Projects/Beta/Beta.md", "L2")
    assert "missing section(s): State" in finding.message


def test_l2_out_of_order(vault):
    text = _project("Beta").replace("## Why\nBecause.\n\n## State\nFine.\n", "## State\nFine.\n\n## Why\nBecause.\n")
    _write(vault, "01-Projects/Beta/Beta.md", text)
    assert any("out of order" in f.message for f in _for(vault, "01-Projects/Beta/Beta.md", "L2"))


def test_l2_extra_section_before_the_last_required_warns(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta").replace("## Decisions", "## Random\n\n## Decisions"))
    (finding,) = _for(vault, "01-Projects/Beta/Beta.md", "L2")
    assert "unexpected section(s) before Links: Random" in finding.message


def test_l2_extras_after_the_last_required_and_optional_sections_are_fine(vault):
    text = _project("Beta").replace("## Milestones\n- [x] 0.1 shipped ✅ 2026-11-01\n\n", "")
    _write(vault, "01-Projects/Beta/Beta.md", text + "\n## Appendix\nmore\n")
    assert _for(vault, "01-Projects/Beta/Beta.md") == []


def test_l2_knows_the_pending_heading_that_erudition_writes_into_a_daily(vault):
    _write(vault, "System/note-interface.toml", INTERFACE.replace("[types.daily]\n", '[types.daily]\nsections = ["Goals", "Log", "Notes"]\n'))
    rel, text = "Daily/2026-12/2026-12-05.md", DAILY.format(lines="- [[Alpha]] ok (manual)")
    _write(vault, rel, text.replace("## Notes", "## Log (pending)\n\n## Notes"))
    assert _for(vault, rel, "L2") == []
    _write(vault, rel, text.replace("## Notes", "## Log (pending)\n\n## Random\n\n## Notes"))
    (finding,) = _for(vault, rel, "L2")
    assert finding.message.endswith("unexpected section(s) before Notes: Random")


def test_l2_ignores_headings_in_code_and_frontmatter(vault):
    text = _project("Beta").replace("## Links", "```\n## Fake\n```\n\n## Links")
    _write(vault, "01-Projects/Beta/Beta.md", text)
    assert _for(vault, "01-Projects/Beta/Beta.md") == []


# --- L3 ---------------------------------------------------------------------------


def test_l3_caution_warns_and_action_errors(vault):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta", pad=8 * 1024))
    _write(vault, "01-Projects/Gamma/Gamma.md", _project("Gamma", pad=12 * 1024))
    (caution,) = _for(vault, "01-Projects/Beta/Beta.md", "L3")
    (action,) = _for(vault, "01-Projects/Gamma/Gamma.md", "L3")
    assert caution.level == "warn" and "caution size (8 KB)" in caution.message
    assert action.level == "error" and "action size (12 KB)" in action.message


def test_l3_claude_md_has_its_own_tier(vault):
    _write(vault, "CLAUDE.md", "x" * 2100)
    (finding,) = _for(vault, "CLAUDE.md", "L3")
    assert finding.level == "warn" and "CLAUDE.md caution" in finding.message


def test_pilot_shaped_notes(vault):
    """Shaped like the vault's two compacted pilot projects: a paused one at
    8.7 KB with Milestones and Gotchas, and a building one near 4 KB."""
    paused = _project("Paused", status="paused", repo="Paused")
    _write(vault, "01-Projects/Paused/Paused.md", paused + "\n" + "y" * (int(8.7 * 1024) - len(paused.encode())))
    building = _project("Built", repo="Built")
    _write(vault, "01-Projects/Built/Built.md", building + "\n" + "z" * (4100 - len(building.encode())))

    found = [f for f in _lint(vault) if f.path.startswith(("01-Projects/Paused", "01-Projects/Built"))]
    assert [(f.path, f.rule, f.level) for f in found] == [("01-Projects/Paused/Paused.md", "L3", "warn")]


# --- L4 / L5 ----------------------------------------------------------------------


DAILY = """\
---
type: daily
date: 2026-12-05
---

## Goals
-

## Log
{lines}

## Notes
- not a log line
"""


def test_log_lines(vault):
    lines = "\n".join(
        [
            "-",
            "- [[Alpha]] good → fine (manual)",
            "- [[Alpha]] synced (auto:session@win) ^abc123",
            "    - indented detail is not a log line",
            "- plain text (manual)",
            "- [[Alpha]] no tag",
            "- [[Alpha]] committed (auto:git)",
            "- [[Alpha]] odd source (auto:cron) ^x1",
            "`- [[Alpha]] in code`",
            "~~~",
            "not a log line",
            "~~~",
        ]
    )
    _write(vault, "Daily/2026-12/2026-12-05.md", DAILY.format(lines=lines))
    found = sorted((f.rule, f.message.split(": ", 1)[1]) for f in _for(vault, "Daily/2026-12/2026-12-05.md"))
    # The placeholder, the indented detail, Notes' bullet and the line in
    # inline code are not Log lines.
    assert found == [
        ("L4", "- plain text (manual)"),
        ("L5", "- [[Alpha]] committed (auto:git)"),
        ("L5", "- [[Alpha]] no tag"),
        ("L5", "- [[Alpha]] odd source (auto:cron) ^x1"),
    ]


def test_l14_flags_pending_lines_list_pending_cannot_see(vault):
    pending_section = "\n".join(
        [
            "",
            "## Log (pending)",
            "- [[Alpha]] drafted by the digest (auto:session@win) ^abc123",
            "- [[Alpha]] hand-added draft (manual)",
            "- [[Alpha]] ^ not an id (manual)",
            "-",
            "    - indented note under a draft",
            "",
        ]
    )
    _write(
        vault,
        "Daily/2026-12/2026-12-05.md",
        DAILY.format(lines="- [[Alpha]] ok (manual)" + "\n" + pending_section),
    )
    found = sorted(f.message.split(": ", 1)[1] for f in _for(vault, "Daily/2026-12/2026-12-05.md", "L14"))
    # Everything but the digest's line keeps the section alive while
    # list_pending and resolve_pending never show it.
    assert found == [
        "-",
        "- [[Alpha]] ^ not an id (manual)",
        "- [[Alpha]] hand-added draft (manual)",
        "- indented note under a draft",
    ]


def test_l14_ignores_a_daily_without_pending_lines(vault):
    _write(vault, "Daily/2026-12/2026-12-05.md", DAILY.format(lines="- [[Alpha]] ok (manual)"))
    assert _for(vault, "Daily/2026-12/2026-12-05.md", "L14") == []


def test_clean_daily_has_no_findings(vault):
    _write(vault, "Daily/2026-12/2026-12-05.md", DAILY.format(lines="- [[Alpha]] ok (manual)"))
    assert _for(vault, "Daily/2026-12/2026-12-05.md") == []


# --- L6 ---------------------------------------------------------------------------


def test_l6_shared_basename_is_an_error_on_both(vault):
    _write(vault, "03-Resources/A/Note.md", "---\ntype: resource\n---\n## Summary\n## Details\n## Related\n[[B/Note]]")
    _write(vault, "03-Resources/B/Note.md", "---\ntype: resource\n---\n## Summary\n## Details\n## Related\n[[A/Note]]")
    l6 = [f for f in _lint(vault) if f.rule == "L6"]
    assert {(f.path, f.level) for f in l6} == {("03-Resources/A/Note.md", "error"), ("03-Resources/B/Note.md", "error")}


def test_l6_ignores_readme_archive_and_exempt_copies(vault):
    _write(vault, "x/README.md", "a")
    _write(vault, "y/README.md", "b")
    _write(vault, "04-Archive/Alpha/Alpha.md", "old")
    _write(vault, "00-Inbox/Alpha.md", "scratch")
    assert [f for f in _lint(vault) if f.rule == "L6"] == []


# --- L7 ---------------------------------------------------------------------------


def test_l7_link_forms(vault):
    _write(vault, "Attachments/pic.png", b"\x89PNG")
    _write(vault, "04-Archive/Old/Gone.md", "archived")
    body = "\n".join(
        [
            "[[Alpha#Why]]",
            "[[Alpha|the alpha]]",
            "![[Alpha]]",
            "![[pic.png]]",
            "[[Gone]]",
            "[[01-Projects/Alpha/Alpha]]",
            "[[Alpha/Alpha.md]]",
            "[[#Local heading]]",
            "| [[Alpha\\|table alias]] |",
            "`[[Inline Missing]]`",
            "```",
            "[[Fenced Missing]]",
            "```",
            "[[Missing Note]]",
            "[[Missing Note]]",
            "[[/01-Projects/Alpha/Alpha]]",
            "[[./01-Projects/Alpha/Alpha]]",
            "![[missing.png]]",
        ]
    )
    _write(vault, "Notes/Links.md", body)
    found = [f.message for f in _for(vault, "Notes/Links.md", "L7")]
    assert found == ["embed [[missing.png]] points at no note", "link [[Missing Note]] points at no note"]


# --- L8 ---------------------------------------------------------------------------


RESOURCE = "---\ntype: resource\n---\n## Summary\n## Details\n## Related\n"


def test_l8_resource_without_inbound_links(vault):
    _write(vault, "03-Resources/Lonely.md", RESOURCE + "[[Lonely]] links itself")
    _write(vault, "03-Resources/Liked.md", RESOURCE)
    _write(vault, "03-Resources/Remembered.md", RESOURCE)
    _write(vault, "Notes/Hub.md", "[[Liked]]")
    _write(vault, "04-Archive/Old.md", "[[Remembered]]")
    l8 = [f.path for f in _lint(vault) if f.rule == "L8"]
    assert l8 == ["03-Resources/Lonely.md"]


# --- L9 ---------------------------------------------------------------------------


def test_l9_attachments(vault):
    _write(vault, "Attachments/doc.pdf", b"%PDF")
    _write(vault, "Attachments/Images/used.png", b"\x89PNG")
    _write(vault, "Attachments/Images/used by md link.png", b"\x89PNG")
    _write(vault, "Attachments/Images/orphan.jpg", b"\xff\xd8")
    _write(vault, "Notes/Page.md", "![[used.png]]\n![shot](Attachments/Images/used%20by%20md%20link.png)\n")
    l9 = sorted((f.path, f.message) for f in _lint(vault) if f.rule == "L9")
    assert l9 == [
        ("Attachments/Images/orphan.jpg", "no note embeds this image"),
        ("Attachments/doc.pdf", "not an image; Attachments/ holds images only"),
    ]


# --- L10 / L11 ----------------------------------------------------------------------


def test_l10_memory_rules(vault):
    _write(vault, "Memory/MEMORY.md", "\n".join(f"- [m{i}](m{i}.md)" for i in range(9)))
    _write(vault, "Memory/good.md", "---\nname: good\nmetadata:\n  type: feedback\n---\nDo X (stated 2026-12-01).\n")
    _write(vault, "Memory/untagged.md", "---\nname: untagged\ntype: user\n---\nDo Y.\n")
    _write(vault, "Memory/wrongtype.md", "---\nname: w\ntype: project\n---\nDo Z (adopted 2026-12-01).\n")
    l10 = sorted((f.path, f.message) for f in _lint(vault) if f.rule == "L10")
    assert l10 == [
        ("Memory/MEMORY.md", "9 lines; keep the memory index to 8"),
        ("Memory/untagged.md", "no rule carries a (stated YYYY-MM-DD) or (adopted YYYY-MM-DD) tag"),
        ("Memory/wrongtype.md", "memory type is 'project'; expected one of user, feedback"),
    ]


def test_l10_provenance_switch(vault):
    _write(vault, "System/note-interface.toml", INTERFACE.replace('[memory]\n', "[memory]\nrequire_provenance = false\n"))
    _write(vault, "Memory/untagged.md", "---\ntype: user\n---\nDo Y.\n")
    assert [f for f in _lint(vault) if f.rule == "L10"] == []


def test_l10_memory_file_size_tier(vault):
    _write(vault, "Memory/big.md", "---\ntype: user\n---\n(stated 2026-01-01)\n" + "x" * 4200)
    (finding,) = [f for f in _lint(vault) if f.rule == "L3"]
    assert finding.path == "Memory/big.md" and finding.level == "error"


def test_l11_threads(vault):
    _write(vault, "Memory/threads.md", "---\nname: threads\n---\n\n" + "\n".join(f"- t{i}" for i in range(5)))
    assert [f for f in _lint(vault) if f.rule == "L11"] == []
    _write(vault, "Memory/threads.md", "\n".join(f"- t{i}" for i in range(6)))
    (finding,) = [f for f in _lint(vault) if f.rule == "L11"]
    assert finding.message == "6 lines; keep open threads to 5"
    _write(vault, "Memory/threads.md", "- " + "x" * 4200)
    assert [f for f in _lint(vault) if f.rule == "L3"] == []


# --- L12 / L13 ----------------------------------------------------------------------


def test_l12_now_items(vault):
    five = "### Now\n" + "\n".join(f"- [ ] task {i}" for i in range(5)) + "\n- [x] done ✅ 2026-12-01\n"
    _write(vault, "01-Projects/Alpha/Alpha.md", _project().replace("### Later", five + "### Later"))
    assert _for(vault, "01-Projects/Alpha/Alpha.md", "L12") == []

    six = "### Now\n" + "\n".join(f"- [ ] task {i}" for i in range(6)) + "\n"
    _write(vault, "01-Projects/Alpha/Alpha.md", _project().replace("### Later", six + "### Later"))
    (finding,) = _for(vault, "01-Projects/Alpha/Alpha.md", "L12")
    assert "6 open items" in finding.message


def test_l13_project_folder_without_its_note(vault):
    _write(vault, "01-Projects/Legacy/Overview.md", "old style")
    _write(vault, "01-Projects/loose-file.md", "not a folder")
    l13 = [(f.path, f.message) for f in _lint(vault) if f.rule == "L13"]
    assert l13 == [("01-Projects/Legacy/", "project folder has no Legacy.md")]
    assert lint.child_folders(lint.scan_vault(vault), "01-Projects/", depth=1) == ["Alpha", "Legacy"]


# --- scope --------------------------------------------------------------------------


def test_archive_exempt_and_rendered_files_produce_nothing(vault):
    broken = "---\ntype: project\nstatus: nope\n---\n[[Nowhere]]\n" + "x" * 20000
    for rel in ("04-Archive/Old/Old.md", "00-Inbox/Idea.md", "Templates/Project.md", "CURRENT.md", "Dashboard.md"):
        _write(vault, rel, broken)
    assert _lint(vault) == []
    _write(vault, "System/note-interface.toml", INTERFACE.replace('archive = "04-Archive"', 'archive = "04-Archive/"'))
    assert _lint(vault) == []


def test_lint_leaves_the_vault_byte_identical(vault):
    _write(vault, "Notes/x.md", "[[Missing]]")

    def snapshot():
        return {
            p.relative_to(vault).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in vault.rglob("*")
            if p.is_file() and ".erudition" not in p.parts
        }

    before = snapshot()
    _lint(vault)
    stop_check(vault, _interface(vault))
    assert snapshot() == before


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="POSIX symlinks; chmod 000 denies reads only for non-root")
def test_scan_vault_skips_a_broken_link_and_keeps_an_unreadable_file_out_of_notes(vault):
    _write(vault, "Notes/locked.md", "# Locked\n")
    os.symlink(vault / "nowhere.md", vault / "Notes" / "gone.md")
    (vault / "Notes" / "locked.md").chmod(0)
    try:
        scan = lint.scan_vault(vault)
    finally:
        (vault / "Notes" / "locked.md").chmod(0o644)
    assert "Notes/gone.md" not in scan.files
    assert "Notes/locked.md" in scan.files and "Notes/locked.md" not in scan.notes


# --- CLI ------------------------------------------------------------------------------


def test_cli_warnings_only_exit_0(vault, capsys, monkeypatch):
    _write(vault, "Notes/x.md", "[[Missing]]")
    assert lint.run(["--vault", str(vault)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["warn Notes/x.md: L7 link [[Missing]] points at no note", "0 errors, 1 warning"]
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    assert lint.run([]) == 0
    assert capsys.readouterr().out.splitlines() == out


def test_cli_error_exit_1(vault, capsys):
    _write(vault, "01-Projects/Beta/Beta.md", _project("Beta", status="nope"))
    assert lint.run(["--vault", str(vault)]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "1 error, 0 warnings"


def test_cli_paths_limit_the_report(vault, capsys):
    _write(vault, "Notes/x.md", "[[Missing]]")
    _write(vault, "Other/y.md", "[[Missing]]")
    assert lint.run(["--vault", str(vault), "Other", str(vault / "Notes" / "x.md")]) == 0
    out = capsys.readouterr().out
    assert "Other/y.md" in out and "Notes/x.md" in out
    lint.run(["--vault", str(vault), "Other"])
    assert "Notes/x.md" not in capsys.readouterr().out


def test_cli_without_interface_is_off(tmp_path, capsys):
    assert lint.run(["--vault", str(tmp_path)]) == 0
    assert capsys.readouterr().out.startswith("Lint is off")


def test_cli_with_a_broken_interface_exits_2(vault, capsys):
    _write(vault, "System/note-interface.toml", "[types\n")
    assert lint.run(["--vault", str(vault)]) == 2
    assert "note-interface.toml" in capsys.readouterr().err
    assert lint.run(["--vault", str(vault / "missing")]) == 2
    assert "Not a folder" in capsys.readouterr().err


def test_cli_entry_point_dispatches_lint(vault, capsys):
    from erudition import cli

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["lint", "--vault", str(vault)])
    assert excinfo.value.code == 0


# --- Stop -----------------------------------------------------------------------------


def _touch(path, text, bump=10):
    path.write_text(text, encoding="utf-8")
    stat = path.stat()
    os.utime(path, (stat.st_atime, stat.st_mtime + bump))


def test_stop_first_run_is_a_silent_baseline(vault):
    _write(vault, "Notes/x.md", "[[Missing]]")
    assert stop_check(vault, _interface(vault)) is None
    state = json.loads((vault / ".erudition" / "lint.json").read_text(encoding="utf-8"))
    assert state["warnings"] == 1 and state["errors"] == 0
    assert state["findings"][0]["path"] == "Notes/x.md"


def test_stop_reports_a_new_finding_in_a_changed_file(vault):
    old = _write(vault, "Notes/old.md", "[[Missing Old]]")
    new = _write(vault, "Notes/new.md", "fine")
    interface = _interface(vault)
    stop_check(vault, interface)

    _touch(new, "[[Missing New]]")
    message = stop_check(vault, interface)

    assert message.startswith("Lint: 1 new finding")
    assert "Notes/new.md: L7 link [[Missing New]]" in message
    assert "Missing Old" not in message
    assert old.exists()


def test_stop_is_silent_for_an_unchanged_files_old_finding(vault):
    _write(vault, "Notes/old.md", "[[Missing Old]]")
    other = _write(vault, "Notes/other.md", "fine")
    interface = _interface(vault)
    stop_check(vault, interface)

    _touch(other, "still fine")
    assert stop_check(vault, interface) is None


def test_stop_is_silent_for_an_old_finding_in_a_changed_file(vault):
    note = _write(vault, "Notes/old.md", "[[Missing Old]]")
    interface = _interface(vault)
    stop_check(vault, interface)

    _touch(note, "[[Missing Old]] and more text")
    assert stop_check(vault, interface) is None


def test_stop_size_growth_is_not_new(vault):
    note = _write(vault, "01-Projects/Alpha/Alpha.md", _project(pad=8 * 1024))
    interface = _interface(vault)
    stop_check(vault, interface)

    _touch(note, _project(pad=9 * 1024))
    assert stop_check(vault, interface) is None


def test_stop_does_nothing_when_nothing_changed(vault, monkeypatch):
    interface = _interface(vault)
    stop_check(vault, interface)
    monkeypatch.setattr(lint, "lint_seen", lambda *a, **k: pytest.fail("re-linted an unchanged vault"))
    assert stop_check(vault, interface) is None


def test_stop_caps_the_message(vault):
    note = _write(vault, "Notes/x.md", "fine")
    interface = _interface(vault)
    stop_check(vault, interface)

    _touch(note, "\n".join(f"[[Missing {i}]]" for i in range(8)))
    message = stop_check(vault, interface)
    assert message.splitlines()[0] == "Lint: 8 new findings (erudition lint)"
    assert message.splitlines()[-1] == "+3 more"
    assert len(message.splitlines()) == 7


def test_stop_project_folder_finding_counts_as_changed(vault):
    interface = _interface(vault)
    stop_check(vault, interface)
    _write(vault, "01-Projects/Fresh/notes.md", "x")
    assert "L13" in stop_check(vault, interface)


# --- the Stop hook ----------------------------------------------------------------------


@pytest.fixture
def hook_vault(vault, tmp_path, monkeypatch):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_LOCAL_MEMORY_DIR", "ERUDITION_HOST"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    (vault / "Memory").mkdir(exist_ok=True)
    return vault


def _stop(capsys):
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text="") == 0
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_stop_hook_carries_a_system_message_for_new_findings(hook_vault, capsys):
    _stop(capsys)
    _write(hook_vault, "Notes/x.md", "[[Missing]]")

    payload, _ = _stop(capsys)

    assert "Notes/x.md: L7" in payload["systemMessage"]


def test_stop_hook_lint_crash_goes_to_stderr(hook_vault, capsys, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(lint, "stop_check", boom)
    payload, err = _stop(capsys)
    assert "lint skipped: kaboom" in payload["systemMessage"].splitlines()
    assert "lint skipped: kaboom" in err


def test_stop_hook_without_interface_does_not_lint(hook_vault, capsys):
    (hook_vault / "System" / "machines.toml").write_text("", encoding="utf-8")
    payload, _ = _stop(capsys)
    assert "systemMessage" not in payload
    assert not (hook_vault / ".erudition" / "lint.json").exists()


# --- L16: declared inputs -----------------------------------------------------------

DECLARED = """\
### Inputs
- always: [[Alpha-Gotchas]], the traps
- when planning, version, backlog: `specs/board.md`, `specs/vN/plan.md`, what is decided and open
- when release, publish: `README.md#Releasing`
### Other
- [[Alpha-Gotchas#On Windows]]: what it is
"""


@pytest.fixture
def code(vault, tmp_path):
    """The folder of this machine's repos, with the one `_project` names."""
    _write(vault, "03-Resources/Alpha-Gotchas.md",
           "---\ntype: resource\n---\n## Summary\n## Details\n### On Windows\n## Related\n")
    root = tmp_path / "code"
    for rel in ("specs/board.md", "specs/v1/plan.md", "specs/v2/plan.md"):
        _write(root / "Alpha", rel, "# Board\n")
    _write(root / "Alpha", "README.md", "# Alpha\n\n## Releasing\n")
    _write(root / "Alpha", "Makefile", "all:\n")
    _write(root / "Alpha", "sharp.md", "# Sharp\n\n## C# notes\n")
    _write(root / "Alpha", "marked.md", "\ufeff# Top\n")
    _write(root, "outside.md", "# Outside\n")
    return root


def _l16(vault, block, reach=None, note=None):
    _write(vault, "01-Projects/Alpha/Alpha.md", (note or _project()) + block)
    findings = [f for f in lint_vault(vault, _interface(vault), reach=reach) if f.rule == "L16"]
    assert {(f.level, f.path) for f in findings} <= {("warn", "01-Projects/Alpha/Alpha.md")}
    return [f.message for f in findings]


def test_l16_the_documented_block_and_a_note_without_one_are_clean(vault, code):
    assert _l16(vault, DECLARED, lint.Reach(str(code))) == []
    assert _l16(vault, "", lint.Reach(str(code))) == []


@pytest.mark.parametrize("line, message", [
    ("- [[Alpha]]: a link", "an input starts with `always:` or `when <words>:`: [[Alpha]]: a link"),
    ("- always: read the board", "this input names no note or file: always: read the board"),
    ("- when: `Makefile`", "`when` without a word matches nothing: when: `Makefile`"),
    ("- when ,: `Makefile`", "`when` without a word matches nothing: when ,: `Makefile`"),
    ("- when release, planning a version: `Makefile`",
     "`planning a version` matches nothing: write single words, separated by commas"),
    ("- when release, ui.py: `Makefile`", "`ui.py` matches nothing: write single words, separated by commas"),
    ("- when c++, release: `Makefile`", "`c++` matches nothing: write single words, separated by commas"),
    ("- always: `Makefile`, `a b.md`", "`a b.md` can't be used: write a path from the repo's top, without spaces"),
    ("- always: `Makefile`, `/etc/x`", "`/etc/x` can't be used: write a path from the repo's top, without spaces"),
    ("- always: `Makefile`, `../outside.md`",
     "`../outside.md` can't be used: write a path from the repo's top, without spaces"),
    ("- always: [[Alpha-Gotchas#On Mars]]", "[[Alpha-Gotchas#On Mars]]: the note has no such heading"),
    ("- always: `README.md#Building`", "`README.md#Building`: the file has no such heading"),
    ("- always: `specs/none.md`", "`specs/none.md` names no file in the repo"),
    ("- always: `specs/`", "`specs/` names no file in the repo"),
    ("- always: `specs/vN/none.md`", "`specs/vN/none.md` names no file in the repo"),
    ("\n".join(["- always: `Makefile`"] * 9), "9 inputs (keep it to 8)"),
])
def test_l16_says_what_an_input_line_cannot_mean(vault, code, line, message):
    assert _l16(vault, f"### Inputs\n{line}\n", lint.Reach(str(code))) == [message]


@pytest.mark.parametrize("line", [
    "- always: [[Alpha-Gotchas#On Windows]]", "- always: `Makefile#not a heading`", "- always: `specs/vN/plan.md#Board`",
    "\n".join(["- always: `Makefile`"] * 8), "- always: `sharp.md#C# notes`", "- always: `marked.md#Top`",
    "- when pre-release, Café, cafe\u0301s, 2026: `Makefile`",
])
def test_l16_leaves_a_good_line_alone(vault, code, line):
    assert _l16(vault, f"### Inputs\n{line}\n", lint.Reach(str(code))) == []


@pytest.mark.parametrize("line", [
    "- when {}: `Makefile`", "- always: `/{}`", "- always: `{}`", "- always: `README.md#{}`", "- always: [[Alpha#{}]]"])
def test_l16_quotes_only_the_start_of_a_long_text(vault, code, line):
    messages = _l16(vault, f"### Inputs\n{line.format('a.b' * 3000)}\n", lint.Reach(str(code)))
    assert messages and all(len(said) < 200 for said in messages)


def test_l16_leaves_a_link_to_no_note_to_l7(vault, code):
    assert _l16(vault, "### Inputs\n- always: [[Nowhere#Part]]\n", lint.Reach(str(code))) == []
    assert [f.message for f in _for(vault, "01-Projects/Alpha/Alpha.md")] == ["link [[Nowhere]] points at no note"]


def test_l16_a_block_that_is_not_under_links_is_not_read(vault, code):
    note = _project().replace("## Links\n", "### Inputs\n- nothing here is judged\n\n## Links\n")
    assert _l16(vault, "", lint.Reach(str(code)), note) == [
        "`### Inputs` is not directly under `## Links`: not read there"]


def test_l16_judges_project_notes_only(vault):
    note = _project().replace("type: project", "type: area")
    _write(vault, "02-Areas/Home/Home.md", note + "### Inputs\n- anything\n")
    assert _for(vault, "02-Areas/Home/Home.md", "L16") == []


def test_l16_says_nothing_about_a_repo_it_cannot_look_into(vault, code):
    block, root = "### Inputs\n- always: `specs/none.md`, `README.md#Building`\n", str(code)
    assert len(_l16(vault, block, lint.Reach(root))) == 2
    for reach in (None, lint.Reach(None), lint.Reach(str(code / "none")), lint.Reach(root, lambda repo: False)):
        assert _l16(vault, block, reach) == []
    for repo in ("Missing", "../code/Alpha", "https://example.com/me/Alpha", "", "a" * 300):
        assert _l16(vault, block, lint.Reach(root), _project(repo=repo)) == [], repo


def test_l16_judges_a_repo_before_it_looks_for_it(vault, code, monkeypatch):
    def look(*args):
        raise AssertionError("looked for a repo it may not read")

    _write(vault, "01-Projects/Alpha/Alpha.md", _project() + "### Inputs\n- always: `specs/none.md`\n")
    interface = _interface(vault)
    monkeypatch.setattr(type(code), "is_dir", look)
    findings = lint_vault(vault, interface, reach=lint.Reach(str(code), lambda repo: False))
    assert [f for f in findings if f.rule == "L16"] == []
    with pytest.raises(AssertionError, match="looked for"):
        lint_vault(vault, interface, reach=lint.Reach(str(code)))


def test_l16_says_nothing_about_a_repo_that_cannot_be_judged(vault, code):
    def locked(repo):
        raise PermissionError(13, "Permission denied", str(repo))

    assert _l16(vault, "### Inputs\n- always: `specs/none.md`\n", lint.Reach(str(code), locked)) == []


def test_l16_says_nothing_of_a_note_the_account_may_not_read(vault, code):
    block = "### Inputs\n- always: [[Alpha-Gotchas#On Mars]], [[Alpha#On Mars]]\n"

    def judged(hidden):
        return _l16(vault, block, lint.Reach(may_read_note=lambda rel: not rel.startswith(hidden)))

    assert len(judged("Nothing")) == 2
    assert judged("03-Resources") == ["[[Alpha#On Mars]]: the note has no such heading"]
    assert judged("01-Projects/Alpha") == [], "a hidden note is not judged at all"
    _write(vault, "00-Inbox/Alpha-Gotchas.md", "## On Mars\n")
    assert len(judged("00-Inbox")) == 2, "a hidden note of the same name changes nothing"


def test_l16_a_stop_check_with_a_path_test_says_nothing_of_what_a_hidden_note_holds(vault, code):
    reach = lint.Reach(may_read_note=lambda rel: not rel.startswith("03-Resources"))
    stop_check(vault, _interface(vault), reach=reach)
    path, block = vault / "01-Projects/Alpha/Alpha.md", "### Inputs\n- always: [[Alpha-Gotchas#On Mars]]\n"
    _touch(path, _project() + block)
    assert stop_check(vault, _interface(vault), reach=reach).splitlines()[1:] == [
        "info 01-Projects/Alpha/Alpha.md: L7 link [[Alpha-Gotchas]] can't be checked from this account"]
    _touch(path, _project() + block.replace("Alpha-Gotchas", "Alpha"), bump=20)
    assert "[[Alpha#On Mars]]" in stop_check(vault, _interface(vault), reach=reach)


def test_l16_the_cli_and_the_personal_stop_look_into_this_machines_repo(hook_vault, code, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "box")
    with (hook_vault / "System/machines.toml").open("a", encoding="utf-8") as manifest:
        manifest.write(f"\n[hosts.box]\nprojects_root = '{code}'\n")
    _stop(capsys)
    _touch(hook_vault / "01-Projects/Alpha/Alpha.md", _project() + "### Inputs\n- always: `specs/none.md`\n")
    said = "warn 01-Projects/Alpha/Alpha.md: L16 `specs/none.md` names no file in the repo"
    payload, _ = _stop(capsys)
    assert said in payload["systemMessage"]
    assert lint.run(["--vault", str(hook_vault)]) == 0
    assert said in capsys.readouterr().out


# --- a note that can't be read ---------------------------------------------------------


def hold(monkeypatch, *names, times=None, error=PermissionError):
    """Another program has the notes of these names open, as Windows has it:
    each read of one fails, or only the first `times` of each."""
    left = dict.fromkeys(names, times)

    def held(read):
        def wrapper(path, *args, **kwargs):
            if path.name in left and left[path.name] != 0:
                if times is not None:
                    left[path.name] -= 1
                raise error(13, "it is held", str(path))
            return read(path, *args, **kwargs)
        return wrapper

    for name in ("read_text", "read_bytes"):
        monkeypatch.setattr(Path, name, held(getattr(Path, name)))


@contextlib.contextmanager
def without_the_right_to_read(path):
    """The user may not read what the file holds, as its owner or another set it."""
    before = path.stat().st_mode

    def everyone(*args):
        subprocess.run(["icacls", str(path), *args], check=True, capture_output=True, stdin=subprocess.DEVNULL)

    if sys.platform == "win32":
        everyone("/deny", "*S-1-1-0:(RD)")
    else:
        path.chmod(0)
    try:
        yield
    finally:
        if sys.platform == "win32":
            everyone("/remove:d", "*S-1-1-0")
        else:
            path.chmod(before)


AS_ROOT = sys.platform != "win32" and os.geteuid() == 0


def _command(vault, capsys, *paths):
    capsys.readouterr()
    code = lint.run(["--vault", str(vault), *paths])
    return code, capsys.readouterr().out.splitlines()


def test_a_note_held_for_a_moment_is_read(vault, capsys, monkeypatch):
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
    free = _command(vault, capsys)
    hold(monkeypatch, "Alpha.md", times=3)
    assert _command(vault, capsys) == free and free[0] == 1


def test_a_held_note_is_told_of_and_nothing_is_said_of_its_folder(vault, capsys, monkeypatch):
    _write(vault, "01-Projects/Alpha/more.md", "[[Nowhere]]\n")
    hold(monkeypatch, "Alpha.md")
    line = "01-Projects/Alpha/Alpha.md: couldn't be read"
    assert _command(vault, capsys) == (1, [line, "warn 01-Projects/Alpha/more.md: L7 link [[Nowhere]] points at no note", "0 errors, 1 warning"])
    assert _command(vault, capsys, "01-Projects/Alpha/Alpha.md") == (1, [line, "0 errors, 0 warnings"])
    assert _command(vault, capsys, "01-Projects/Alpha/more.md")[0] == 0


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="mode 000 blocks reads only for a non-root POSIX user")
@pytest.mark.parametrize("what", ["the note", "its folder"])
def test_a_note_without_the_right_to_read_it(vault, capsys, what):
    note = _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
    locked, mode = (note, 0) if what == "the note" else (note.parent, 0o444)
    before = locked.stat().st_mode
    locked.chmod(mode)
    try:
        assert _command(vault, capsys) == (1, ["01-Projects/Alpha/Alpha.md: couldn't be read", "0 errors, 0 warnings"])
        assert stop_check(vault, _interface(vault)) is None
    finally:
        locked.chmod(before)
    message = stop_check(vault, _interface(vault))
    assert message is not None and "Alpha.md: L1 status is 'nope'" in message


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="mode 000 blocks reads only for a non-root POSIX user")
def test_a_folder_without_the_right_to_list_it_is_told_of_and_no_file_is_called_unused(vault, capsys):
    """Its notes may link the file, and may hold an error."""
    _write(vault, "03-Resources/Oven.md", "---\ntype: resource\n---\n\n# Oven\n")
    folder = _write(vault, "01-Projects/Alpha/Alpha.md", _project()).parent
    assert any("L8" in line for line in _command(vault, capsys)[1])
    folder.chmod(0)
    try:
        code, out = _command(vault, capsys)
        assert (code, out[0]) == (1, "01-Projects/Alpha/: couldn't be listed") and not any("L8" in line for line in out), out
    finally:
        folder.chmod(0o755)


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="mode 000 blocks reads only for a non-root POSIX user")
def test_a_state_without_the_right_to_read_it_isnt_waited_for(vault, monkeypatch):
    stop_check(vault, _interface(vault))
    (state,) = (vault / ".erudition").glob("lint.json")
    monkeypatch.setattr(lint, "read_text", lambda path, *_: pytest.fail("it is waited for") if path == state else path.read_text(encoding="utf-8"))
    state.chmod(0)
    try:
        lint._wait_until_free(state)
    finally:
        state.chmod(0o644)


def test_the_next_stop_tells_what_a_held_note_says(vault, monkeypatch):
    stop_check(vault, _interface(vault))
    os.utime(_write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope")), (2_000_000_000, 2_000_000_000))
    with monkeypatch.context() as patch:
        hold(patch, "Alpha.md")
        for _ in range(2):
            assert stop_check(vault, _interface(vault)) is None
    message = stop_check(vault, _interface(vault))
    assert message is not None and "Alpha.md: L1 status is 'nope'" in message
    assert stop_check(vault, _interface(vault)) is None


@pytest.mark.parametrize("state", ["lint", "lint-acme"])
def test_a_state_that_is_held_for_a_moment_makes_no_first_run(vault, monkeypatch, state):
    stop_check(vault, _interface(vault), state_name=state)
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
    hold(monkeypatch, f"{state}.json", times=3)
    message = stop_check(vault, _interface(vault), state_name=state)
    assert message is not None and "Alpha.md: L1 status is 'nope'" in message


@pytest.mark.parametrize("state", ["lint", "lint-acme"])
def test_a_state_that_stays_held_ends_the_stop_and_the_next_one_tells(vault, monkeypatch, state):
    """Taken for none, it would make this a silent first run."""
    stop_check(vault, _interface(vault), state_name=state)
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
    with monkeypatch.context() as patch:
        now = [0.0]
        patch.setattr(dailynote, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds)))
        hold(patch, f"{state}.json")
        with pytest.raises(PermissionError):
            stop_check(vault, _interface(vault), state_name=state)
    message = stop_check(vault, _interface(vault), state_name=state)
    assert message is not None and "Alpha.md: L1 status is 'nope'" in message


@pytest.mark.skipif(AS_ROOT, reason="root may read every file")
def test_a_state_without_the_right_to_read_it_is_written_anew(vault):
    """No waiting mends it, so it isn't the end of every Stop."""
    stop_check(vault, _interface(vault))
    with without_the_right_to_read(vault / ".erudition/lint.json"):
        assert stop_check(vault, _interface(vault)) is None
        _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
        message = stop_check(vault, _interface(vault))
    assert message is not None and "Alpha.md: L1 status is 'nope'" in message


def test_a_finding_of_a_note_that_is_only_held_is_told_once(vault, monkeypatch):
    """Something else changes while it is held, and Health keeps its count."""
    stop_check(vault, _interface(vault))
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
    twin = _write(vault, "02-Areas/Alpha.md", "x\n")
    _write(vault, "Attachments/plan.md", "x\n")
    message = stop_check(vault, _interface(vault))
    assert message is not None and "status is 'nope'" in message and "shares its name" in message and "not an image" in message
    told = lint.read_state(vault)
    assert told is not None
    with monkeypatch.context() as patch:
        hold(patch, "Alpha.md", "plan.md")
        os.utime(twin, (2_000_000_000, 2_000_000_000))
        assert stop_check(vault, _interface(vault)) is None
        held = lint.read_state(vault)
        assert held is not None and sorted(map(str, held["findings"])) == sorted(map(str, told["findings"]))
    assert stop_check(vault, _interface(vault)) is None


TIPS = "---\ntype: resource\n---\n## Summary\n## Details\n## Related\n"
BY_OTHER_NOTES = {
    "L6": ("02-Areas/ALPHA.md", "x\n", "Alpha.md"), "L8": ("03-Resources/Tips.md", TIPS, "Home.md"),
    "L9": ("Attachments/shot.png", b"\x89PNG", "Home.md"),
    "L16": ("01-Projects/Alpha/Alpha.md", _project() + "### Inputs\n- always: [[Home#On Mars]]\n", "Home.md"),
}
"""Per rule that asks other notes: a file with a finding, and the note that
is held, without which it can't be told."""


@pytest.mark.parametrize("rule", BY_OTHER_NOTES)
def test_a_finding_that_a_held_note_decides_is_told_once(vault, monkeypatch, rule):
    path, content, held = BY_OTHER_NOTES[rule]
    _write(vault, "02-Areas/Home.md", "x\n")
    stop_check(vault, _interface(vault))
    times = iter(range(1_900_000_000, 2_000_000_000, 60))

    def told(is_held: bool, changes: bool = True) -> int:
        if changes:
            time_ = next(times)
            os.utime(_write(vault, path, content), (time_, time_))
        with monkeypatch.context() as patch:
            if is_held:
                hold(patch, held)
            return (stop_check(vault, _interface(vault)) or "").count(f" {path}: {rule} ")

    def is_kept() -> bool:
        state = lint.read_state(vault)
        assert state is not None
        return sum(1 for f in state["findings"] if (f["path"], f["rule"]) == (path, rule)) == 1

    assert (told(False), told(True), is_kept(), told(False, changes=False), is_kept()) == (1, 0, True, 0, True), "found before it was held"
    (vault / path).unlink()
    told(True, changes=False)
    assert not is_kept(), "the file went"
    told(False, changes=False)
    assert told(True) + told(False, changes=False) == 1 and is_kept(), "it came while the note was held"
    assert told(False, changes=False) == 0
    (vault / ".erudition/lint.json").unlink()
    assert (told(True), told(False, changes=False), is_kept()) == (0, 0, True), "the first run tells nothing"


def test_a_finding_goes_with_the_folder_that_is_no_longer_watched(vault, monkeypatch):
    """Also of a held note: an account whose grant was taken back keeps
    nothing of what was in it."""
    for rel in ("00-Free/Held.md", "02-Areas/Too.md"):
        _write(vault, rel, "[[Nowhere]]\n")
    stop_check(vault, _interface(vault), only=("00-Free", "02-Areas"))
    hold(monkeypatch, "Held.md", "Too.md")
    stop_check(vault, _interface(vault), only=("00-Free",))
    state = lint.read_state(vault)
    assert state is not None and [f["path"] for f in state["findings"]] == ["00-Free/Held.md"] and [*state["mtimes"]] == ["00-Free/Held.md"]


def test_names_that_a_held_note_shares_are_told_as_when_it_is_read(vault, capsys, monkeypatch):
    """Its name is known without a look into it, also in the order of three."""
    for folder in ("00-Free", "02-Areas/more"):
        _write(vault, f"{folder}/Alpha.md", "x\n")

    def told() -> list[str]:
        return [line for line in _command(vault, capsys)[1] if ": L6 " in line]

    free = told()
    with monkeypatch.context() as patch:
        hold(patch, "Alpha.md")
        assert len(free) == 3 and told() == free
    if sys.platform != "win32":
        (vault / "00-Free").chmod(0o444)
        try:
            assert told() == free, "nor a look at its time"
        finally:
            (vault / "00-Free").chmod(0o755)


@pytest.mark.parametrize("name, value, is_told", [
    ("findings", lambda findings: ["x", 5, None, [], {}, {"path": "a"}, {**findings[0], "more": "x"}, {**findings[0], "path": ["a"]}, *findings], 1),
    ("findings", lambda findings: {"x": 1}, 0), ("findings", lambda findings: 5, 0), ("mtimes", lambda mtimes: ["x"], 0)])
def test_a_state_that_holds_something_else_is_no_end_to_the_stops(vault, monkeypatch, name, value, is_told):
    """What isn't a finding is skipped. A state that is none at all is as
    good as not there, and the Stop writes it anew without telling."""
    _write(vault, "02-Areas/old.md", "[[Nowhere]]\n")
    stop_check(vault, _interface(vault))
    path = vault / ".erudition/lint.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**state, name: value(state[name])}), encoding="utf-8")
    _touch(vault / "02-Areas/old.md", "[[Nowhere]]\n[[Nothing]]\n")
    with monkeypatch.context() as patch:
        hold(patch, "Alpha.md")
        message = stop_check(vault, _interface(vault))
    assert (message or "").count(": L7 ") == is_told and "Nowhere" not in str(message)
    told = lint.read_state(vault)
    assert told is not None and len(told["findings"]) == 2 and stop_check(vault, _interface(vault)) is None


def test_what_is_written_into_a_note_while_a_stop_waits_for_it_is_told(vault, monkeypatch):
    """Another program holds it, writes and lets go: the Stop reads what was
    written, with the time that belongs to it."""
    stop_check(vault, _interface(vault))
    os.utime(_write(vault, "02-Areas/other.md", "x\n"), (2_000_000_000, 2_000_000_000))
    read, tries = Path.read_text, [0]

    def held(path, *args, **kwargs):
        if path.name == "Alpha.md":
            tries[0] += 1
            if tries[0] == 2:
                _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope"))
            if tries[0] <= 2:
                raise PermissionError(13, "it is held", str(path))
        return read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", held)
    message = stop_check(vault, _interface(vault))
    assert message is not None and "Alpha.md: L1 status is 'nope'" in message
    assert stop_check(vault, _interface(vault)) is None


@pytest.mark.parametrize("when", ["before it is read", "after it is read"])
def test_what_is_written_while_a_note_is_read_is_told_once(vault, monkeypatch, when):
    """Between the look at its time and the one after the read."""
    stop_check(vault, _interface(vault))
    os.utime(_write(vault, "02-Areas/other.md", "x\n"), (2_000_000_000, 2_000_000_000))
    note, read, is_written = vault / "01-Projects/Alpha/Alpha.md", Path.read_text, []

    def write() -> None:
        if not is_written:
            is_written.append(True)
            os.utime(_write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope")), (2_000_000_000, 2_000_000_000))

    def written(path, *args, **kwargs):
        if path == note and when == "before it is read":
            write()
        text = read(path, *args, **kwargs)
        if path == note:
            write()
        return text

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", written)
        said = [stop_check(vault, _interface(vault))]
    said += [stop_check(vault, _interface(vault)) for _ in range(2)]
    assert sum("Alpha.md: L1 status is 'nope'" in str(message) for message in said) == 1 and said[-1] is None


def test_a_note_that_cant_be_read_for_another_reason_is_told_of_too(vault, capsys, monkeypatch):
    hold(monkeypatch, "Alpha.md", error=TimeoutError)
    assert _command(vault, capsys) == (1, ["01-Projects/Alpha/Alpha.md: couldn't be read", "0 errors, 0 warnings"])


def test_a_vault_in_the_home_of_nobody_is_not_a_folder(capsys):
    assert lint.run(["--vault", "~nobody-here/x"]) == 2
    assert "Not a folder: " in capsys.readouterr().err


def test_a_link_in_a_held_note_may_be_the_one_that_uses_a_file(vault, monkeypatch):
    _write(vault, "03-Resources/Tips.md", "---\ntype: resource\n---\n")
    _write(vault, "Attachments/shot.png", b"\x89PNG")
    _write(vault, "02-Areas/Home.md", "[[Tips]] ![[shot.png]]\n")
    hold(monkeypatch, "Home.md")
    assert [f for f in _lint(vault) if f.rule in ("L8", "L9")] == []


def test_many_held_notes_share_one_wait_and_none_keeps_another_from_its_own(vault, monkeypatch):
    """A second for each would make a minute of these."""
    for n in range(60):
        _write(vault, f"02-Areas/a{n}.md", "x\n")
    _write(vault, "02-Areas/z.md", "x\n")
    hold(monkeypatch, *(f"a{n}.md" for n in range(60)))
    hold(monkeypatch, "z.md", times=3)
    begun = time.monotonic()
    scan = lint.scan_vault(vault)
    assert time.monotonic() - begun < 20
    assert scan.unread == tuple(sorted(f"02-Areas/a{n}.md" for n in range(60))) and "02-Areas/z.md" in scan.notes
    assert {scan.files[rel] for rel in scan.unread} == {0.0}


@pytest.mark.parametrize("is_read", [False, True])
def test_a_note_that_went_while_it_was_read_is_not_there(vault, monkeypatch, is_read):
    read = Path.read_text
    _write(vault, "02-Areas/gone.md", "x\n")

    def gone(path, *args, **kwargs):
        text = read(path, *args, **kwargs) if is_read else ""
        if path.name == "gone.md":
            path.unlink()
        return text if is_read else read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", gone)
    scan = lint.scan_vault(vault)
    assert scan.unread == () and "02-Areas/gone.md" not in {*scan.files, *scan.notes}


def test_the_personal_state_of_the_version_before_goes_on(vault):
    """The first Stop after an upgrade tells what is new since the last one,
    and nothing that was told before."""
    _write(vault, "01-Projects/Alpha/Alpha.md", _project(status="nope") + "\n[[Nowhere]]\n")
    _write(vault, ".erudition/lint.json", json.dumps({
        "version": 1, "errors": 1, "warnings": 0, "mtimes": {"01-Projects/Alpha/Alpha.md": 1_780_000_000.0},
        "findings": [{"level": "error", "path": "01-Projects/Alpha/Alpha.md", "rule": "L1", "ident": "",
                      "message": "status is 'nope'; expected one of building, paused, done"}]}))
    assert len(_for(vault, "01-Projects/Alpha/Alpha.md")) == 2
    message = stop_check(vault, _interface(vault))
    assert message is not None and "1 new finding" in message and "[[Nowhere]]" in message, message


# --- images in a line ------------------------------------------------------------------

OLD_IMAGES = re.compile(r"!\[[^\]\n]*\]\(<?([^)>\n]+?)>?(?:\s+\"[^\"]*\")?\)")
"""What 0.14 found images with. It is right, and takes the square of a line's length."""


def test_images_are_found_as_before():
    rng = random.Random(15)
    pieces = ["![", "](", "]", "(", ")", "<", ">", '"', ' "t"', " ", "  ", "a", "b.png", "!", "[", "\t"]
    for _ in range(60_000):
        line = "".join(rng.choices(pieces, k=rng.randint(1, 14)))
        assert lint._md_embeds(line) == OLD_IMAGES.findall(line), line


def test_headings_are_read_as_before():
    rng = random.Random(15)
    for _ in range(20_000):
        line = "#" * rng.randint(0, 7) + "".join(rng.choices([" ", "#", "a", "\t", "# ", " #"], k=rng.randint(0, 9)))
        old = lint._HEADING_RE.match(line)
        assert lint.parse_note("a.md", line, 1).headings == ([(0, len(old[1]), old[2])] if old else []), repr(line)


HOSTILE = ["![", "![](", "![](<", "![]( ", '![](a "', '![](a "b"', "![](a>", '![](a> "', "![a]", "](", "![]()", "[[", "`", "#", "# ", " "]


def _after(piece: str, times: int) -> lint.Note:
    text = "# a" + piece * times + "x\n" + piece * times + "\n\n[[Plan]]\n"
    return lint.parse_note("a.md", text, len(text))


@pytest.mark.parametrize("piece", HOSTILE)
def test_a_hostile_line_takes_no_time(piece):
    """And what stands after it is read, but for what an open fence takes in. The time is the next test's."""
    assert _after(piece, 200).links == ([] if piece == "`" else [(False, "Plan")])


@pytest.mark.speed
@pytest.mark.parametrize("piece", HOSTILE)
def test_a_long_hostile_line_takes_no_time(within, piece):
    begun = time.process_time()
    note = _after(piece, 200_000 // len(piece))
    within(time.process_time() - begun, 5)
    assert note.links == ([] if piece == "`" else [(False, "Plan")])


# --- L17: client terms -----------------------------------------------------------------------


def _made_up(letters="bdfgklmnprtvz", length=9, start="zx"):
    """A word no company is called by, another one in each run. No message
    has a word that starts as it does."""
    return start + "".join(random.choice(letters if n % 2 == 0 else "aeiou") for n in range(length))


TERM = _made_up()
TERMS_FILE = "erudition-client-terms.txt"


def _terms(content, folder=".claude"):
    """The file of client terms in an account's config folder in the test's
    own home; `content` is text, or bytes as they are."""
    assert own_temp.holds(Path.home())
    path = Path.home() / folder / TERMS_FILE
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return path


def _l17(vault, capsys, body, terms=None):
    """What L17 says of a note with this body."""
    _terms(terms or f"{TERM}\n")
    _write(vault, "02-Areas/note.md", body)
    return [line.partition(": L17 ")[2] for line in _command(vault, capsys)[1] if ": L17 " in line]


ONE_LINE = ["line 1 holds a client term"]


@pytest.mark.parametrize("line", [
    "{term}", "{Term} called", "we met {TERM}.", "[[{Term}]]", "[[01-Projects/{Term}/notes|the client]]", "![[{term}.png]]",
    "[mail](mailto:x@{term}.example)", "https://{term}.example/a", "`{term}`", "#{term}", "_{Term}_ and **more**", "{term}-portal",
    "the_{term}_api", "\u201c{Term}\u201d", "\u2014{Term}\u2014", "{Term}'s", "a\u00a0{Term}", "```{term}"])
def test_l17_finds_a_term_that_stands_as_a_word(vault, capsys, line):
    body = line.format(term=TERM, Term=TERM.capitalize(), TERM=TERM.upper())
    assert _l17(vault, capsys, body + "\n") == ONE_LINE


@pytest.mark.parametrize("line", ["{term}ish", "un{term}", "{term}2", "2{term}", "\u00e9{term}", "{term}\u00e9", "{term}\u0301", "{half}", "{half} {rest}"])
def test_l17_leaves_a_term_inside_a_word_alone(vault, capsys, line):
    assert _l17(vault, capsys, line.format(term=TERM, half=TERM[:4], rest=TERM[4:]) + "\n") == []


FIRST, SECOND = _made_up(), _made_up()
"""The words of a client's name that is written with a blank between them."""


@pytest.mark.parametrize("line, is_found", [
    ("{a} {b}", True), ("{a}_{b}", True), ("{a}-{b}", True), ("{a} - {b}", True), ("{a}__{b}", True), ("x_{a}-{b}_api", True), ("{a}\n{b}", True),
    ("{a}{b}", False), ("{a}.{b}", False), ("{a}/{b}", False), ("x{a}_{b}", False), ("{a}_{b}x", False), ("{a}\n- {b}", False), ("{a}_c_{b}", False)])
def test_l17_takes_a_dash_and_a_low_line_for_the_blank_between_two_words(vault, capsys, line, is_found):
    """Names of files are often written so. An item of a list is no next word."""
    text = line.format(a=FIRST, b=SECOND.upper())
    assert _l17(vault, capsys, f"{text}\n", f"{FIRST} {SECOND}\n") == (ONE_LINE if is_found else [])
    if "/" not in line and "\n" not in line:
        _write(vault, "02-Areas/note.md", "x\n")
        _write(vault, f"02-Areas/{text} call.md", "x\n")
        told = [line for line in _command(vault, capsys)[1] if ": L17 " in line]
        shown = line.replace("{a}", "***").replace("{b}", "").split("***")
        assert len(told) == is_found and (not told or told[0].startswith(f"error 02-Areas/{shown[0]}***"))
        assert FIRST not in str(told) and SECOND not in str(told).lower()


@pytest.mark.parametrize("line, is_found", [
    ("{a} - {b}", True), ("{a}\n-  {b}", True), ("{a} {b}", False), ("{a}-{b}", False), ("{a} -- {b}", False), ("{a} - _{b}", False), ("{a} _- {b}", False)])
def test_l17_looks_for_a_dash_that_the_term_has_itself(vault, capsys, line, is_found):
    assert _l17(vault, capsys, line.format(a=FIRST, b=SECOND) + "\n", f"{FIRST} - {SECOND}\n") == (ONE_LINE if is_found else [])


@pytest.mark.parametrize("term, folder, is_found", [
    ("{a} {b}", "{A}-{B}", False), ("{a} {b}", "{A}_{B}", False), ("{a} {b}", "{A} {B}", False), ("{a}-{b}", "{A}-{B}", False),
    ("{a}-{b}", "{A} {B}", True), ("{a}", "{A}-{B}", True)])
def test_l17_leaves_a_projects_name_alone_as_it_would_find_it(vault, capsys, term, folder, is_found):
    """Else every link to the project were an error."""
    term, folder = (text.format(a=FIRST, b=SECOND, A=FIRST.capitalize(), B=SECOND.capitalize()) for text in (term, folder))
    _write(vault, f"01-Projects/{folder}/plan.md", "x\n")
    assert _l17(vault, capsys, f"{term} and [[{folder}]]\n", f"{term}\n") == (ONE_LINE if is_found else [])


TWO_WORDS = pytest.mark.parametrize("term", ["{a} {b}", "{a} - {b}", "{a} - _ - {b}"])
DASHES = pytest.mark.parametrize("piece", ["-", " ", "_ ", " -", "{a} "])


@TWO_WORDS
@DASHES
def test_a_long_row_of_dashes_after_a_terms_first_word_takes_no_time(term, piece):
    """And is no term. The time is the next test's."""
    terms = lint.ClientTerms([term.format(a=FIRST, b=SECOND)])
    text = f"{SECOND}\n{FIRST} " + piece.format(a=FIRST) * (1_000 // len(piece))
    assert terms.lines(text) == ({}, False) and terms.masked(text) == text


@pytest.mark.speed
@TWO_WORDS
@DASHES
def test_a_longer_row_of_dashes_takes_no_time(within, term, piece):
    terms = lint.ClientTerms([term.format(a=FIRST, b=SECOND)])
    text = f"{SECOND}\n{FIRST} " + piece.format(a=FIRST) * (100_000 // len(piece))
    begun = time.process_time()
    found, masked = terms.lines(text), terms.masked(text)
    within(time.process_time() - begun, 5)
    assert found == ({}, False) and masked == text


def test_l17_is_an_error_of_the_note_that_names_its_lines(vault, capsys):
    _terms(f"{TERM}\n")
    _write(vault, "02-Areas/note.md", f"---\nclient: {TERM}\n---\n\nfree\n{TERM} and {TERM}\n")
    assert _command(vault, capsys) == (1, ["error 02-Areas/note.md: L17 lines 2 and 6 hold a client term", "1 error, 0 warnings"])
    for count, said in ((5, "lines 2, 3, 4, 5 and 6"), (6, "lines 2, 3, 4, 5, 6 and more"), (40, "lines 2, 3, 4, 5, 6 and more")):
        _write(vault, "02-Areas/note.md", "free\n" + f"a {TERM}\n" * count)
        assert _command(vault, capsys)[1][0] == f"error 02-Areas/note.md: L17 {said} hold a client term"


def test_l17_reads_the_notes_that_are_exempt_from_the_rules_for_notes_too(vault, capsys):
    """An inbox holds what somebody just wrote down. The archive and what is
    rendered from other notes are read by no rule."""
    _terms(f"{TERM}\n")
    exempt = ["00-Inbox/Acme/call.md", "Memory/mine.md", "Templates/project.md"]
    for rel in [*exempt, "04-Archive/old.md", "00-Inbox/CURRENT.md"]:
        _write(vault, rel, f"{TERM}\n")
    interface = vault / "System/note-interface.toml"
    interface.write_text(f'{INTERFACE}\n[render]\ncurrent = "00-Inbox/CURRENT.md"\n', encoding="utf-8")
    code, lines = _command(vault, capsys)
    assert [line for line in lines if ": L17 " in line] == [f"error {rel}: L17 line 1 holds a client term" for rel in exempt]
    assert code == 1 and lines[-1].startswith("3 errors, ")


@pytest.mark.parametrize("name, body, shown, said", [
    ("02-Areas/{term} kickoff.md", "x\n", "02-Areas/*** kickoff.md", "its name holds"),
    ("00-Inbox/{Term}.md", "x\n", "00-Inbox/***.md", "its name holds"),
    ("02-Areas/a_{term}-b.md", "free\n{term}\n", "02-Areas/a_***-b.md", "its name and line 2 hold"),
    ("02-Areas/{term} a.md", "{term}\n\n{term}\n", "02-Areas/*** a.md", "its name and lines 1 and 3 hold"),
    ("02-Areas/{term} a.md", "a {term}\n" * 6, "02-Areas/*** a.md", "its name and lines 1, 2, 3, 4, 5 and more hold"),
    ("02-Areas/{term}/plan.md", "{term}\n", "02-Areas/***/plan.md", "line 1 holds"),
    ("02-Areas/{term}ish.md", "x\n", None, None), ("02-Areas/{term}/plan.md", "x\n", None, None),
    ("04-Archive/{term}.md", "x\n", None, None), ("01-Projects/{Term}/{Term}.md", "x\n", None, None)])
def test_l17_reads_a_notes_name_and_shows_it_without_the_term(vault, capsys, name, body, shown, said):
    """In Obsidian the name is the title."""
    _terms(f"{TERM}\n")
    rel = name.format(term=TERM, Term=TERM.capitalize())
    _write(vault, rel, body.format(term=TERM))
    told = [f"error {shown}: L17 {said} a client term"] if shown else []
    for paths in ([], [rel]):
        code, lines = _command(vault, capsys, *paths)
        assert [line for line in lines if ": L17 " in line] == told and code == bool(told)
    assert [line for line in _command(vault, capsys, "Daily")[1] if ": L17 " in line] == []


def test_notes_that_read_alike_without_the_term_are_numbered(vault, capsys, monkeypatch):
    """In the order of their paths, whatever is found in them, so that each
    keeps its number as long as the notes are the same."""
    words = sorted(_made_up() for _ in range(3))
    _terms("\n".join(words))
    assert _stop_told(vault) == []
    calls = [_write(vault, f"00-Inbox/{word} call.md", "x\n") for word in words]
    _write(vault, f"00-Inbox/{words[0]} review.md", "x\n")
    said = [f"error 00-Inbox/*** {name}: L17 its name holds a client term" for name in ("call.md (1)", "review.md", "call.md (2)", "call.md (3)")]
    assert _stop_told(vault) == said and [line for line in _command(vault, capsys)[1] if ": L17 " in line] == said
    os.utime(_write(vault, f"00-Inbox/{words[1]} call.md", f"{words[1]}\n"), (2_000_000_000, 2_000_000_000))
    with monkeypatch.context() as patch:
        hold(patch, calls[0].name)
        assert _stop_told(vault) == ["error 00-Inbox/*** call.md (2): L17 its name and line 1 hold a client term"], "one that is held is there"
    for word, text in zip(words, (f"{words[0]}\n", "free\n", f"{words[0]}\n"), strict=True):
        _write(vault, f"02-Areas/{word}/plan.md", text)
    told = [line for line in _command(vault, capsys, "02-Areas")[1] if ": L17 " in line]
    assert told == [f"error 02-Areas/***/plan.md ({n}): L17 line 1 holds a client term" for n in (1, 3)], "so is one that is clean"


def test_l17_leaves_the_name_of_a_project_folder_alone(vault, capsys):
    """One right in the projects folder, or one level deeper with a note of its own name."""
    own, nested, loose = _made_up(), _made_up(), _made_up()
    _write(vault, f"01-Projects/{own.capitalize()}/plan.md", "x\n")
    _write(vault, f"01-Projects/Alpha/{nested}/{nested}.md", "x\n")
    _write(vault, f"01-Projects/Alpha/{loose}/other.md", "x\n")
    body = f"[[{own}]]\n{nested.upper()}\n{loose}\n{TERM}\n{own} {TERM}\n"
    assert _l17(vault, capsys, body, f"{own}\n{nested}\n{loose}\n{TERM}\n") == ["lines 3, 4 and 5 hold a client term"]


QUOTED = {
    "01-Projects/Alpha/Alpha.md": """\
---
type: project
status: {term}
blocked:
repo: /srv/{term}/app
touched_by: [{term}, "x {Term}"]
---
## {Term} first
## Why
[[{Term}]] and ![[{term}.png]]
## State
## Objectives
## Decisions
## Links
### Inputs
- {term}: [[Alpha]]
- when {term} b, c: [[Alpha#{Term}]], `/{term}/x.md`
- always: {pad8}{term}
""",
    "02-Areas/typed/typed.md": "---\ntype: {term}\n---\n",
    "Daily/2026-12/2026-12-05.md": """\
---
type: daily
date: 2026-12-05
---
## Log
- {term} without a link
- [[Alpha]] {pad12}{term}
- [[Alpha]] called (manual, {term})
## Log (pending)
- [[Alpha]] {term} without an id (manual)
""",
    "Memory/mine.md": "---\ntype: {term}\n---\nI like tea.\n",
}
"""A term in each text that a rule quotes. After a `pad` it lies where a long
quote is cut, so that a cut before it is masked would show its first letters."""


def _quoted_everywhere(vault, term, is_cut=True):
    for rel, text in QUOTED.items():
        pads = {f"pad{at}": "x" * (51 - at) + " " if is_cut else "" for at in (8, 12)}
        _write(vault, rel, text.format(term=term, Term=term.capitalize(), **pads))


def test_no_finding_quotes_a_term(vault, capsys):
    """What else the line says stays, so the person finds it."""
    free, found = _made_up(), []
    _terms(f"{TERM}\n")
    for term in (free, TERM):
        _quoted_everywhere(vault, term)
        found.append([line for line in _command(vault, capsys)[1][:-1] if ": L17 " not in line])
    plain, masked = found
    assert sum(f" {free[:5]}..." in line for line in plain) == 2, "two quotes are cut within the word"
    assert len(plain) == len(masked) and {line for line in plain if free[:4] not in line.lower()} == {line for line in masked if "***" not in line}
    assert TERM[:4] not in "\n".join(masked).lower()
    said = {line.split(": ")[1].split()[0] for line in masked if "***" in line}
    assert said == {"L1", "L2", "L4", "L5", "L7", "L10", "L14", "L15", "L16"}
    assert "warn 01-Projects/Alpha/Alpha.md: L7 embed [[***.png]] points at no note" in masked
    assert "warn Daily/2026-12/2026-12-05.md: L4 Log line doesn't start with '- [[': - *** without a link" in masked


@pytest.mark.parametrize("term, text, shown", [
    ("ab", "ab AB x-ab_ab", "*** *** x-***_***"), ("ab cd", "x ab  CD y", "x *** y"), ("stra\u00dfe", "Die STRASSE 1", "Die *** 1"),
    ("caf\u00e9", "Cafe\u0301s Caf\u00c9 cafe\u0301!", "Cafe\u0301s *** ***!"), ("\u03bd\u03cc\u03c4", "\u039d\u038c\u03a4 x", "*** x"),
    ("c++", "C++11 cc++ c", "***11 cc++ c"), ("ab", "ab" * 9, "ab" * 9)])
def test_a_quote_keeps_all_but_the_terms(term, text, shown):
    terms = lint.ClientTerms([term])
    assert terms.masked(text) == shown and terms.masked([{text: text}, 7]) == [{shown: shown}, 7]


# --- the file itself ---


NOT_USED = ("error erudition-client-terms.txt for personal: L17 {}, so it isn't used: "
            "save it as UTF-8 text of at most 1 MB, in a file of its own")


@pytest.mark.parametrize("content, found, said", [
    ("", [], None), ("\n  \n\t\n", [], None), ("---\n*\n", [], None),
    ("{term}", ONE_LINE, None), ("  {Term}\t\n", ONE_LINE, None), ("\ufeff{term}\n", ONE_LINE, None),
    ("nobody\r\n{term}\r\n\r\n", ONE_LINE, None), ("nobody\r{term}\r", ONE_LINE, None),
    (".*\n(\n[a-\n\\\n{term}+\n", [], None), ("e\n", ONE_LINE, None),
    (b"\xff\xfe{\x00", [], "isn't UTF-8 text"), ("{term}\n".encode("utf-16-le"), [], "isn't UTF-8 text"),
    ("{term}\nM\u00fcller\n".encode("latin-1"), [], "isn't UTF-8 text"), ("{term}\n" + "nobody\n" * 150_000, [], "is larger than 1 MB")],
    ids=["empty", "blank", "signs", "no line end", "spaces", "byte order mark", "crlf", "cr", "signs of a pattern", "one letter",
         "utf-16 mark", "utf-16", "latin-1", "too large"])
def test_what_an_odd_file_of_terms_does(vault, capsys, content, found, said):
    terms = content if isinstance(content, bytes) else content.replace("{term}", TERM).replace("{Term}", TERM.capitalize())
    if isinstance(terms, bytes):
        terms = terms.replace(b"{term}", TERM.encode()).replace("{term}".encode("utf-16-le"), TERM.encode("utf-16-le"))
    _terms(terms)
    _write(vault, "02-Areas/note.md", f"a word, e.g. {TERM} here\n")
    code, lines = _command(vault, capsys)
    assert [line.partition(": L17 ")[2] for line in lines if "note.md: L17 " in line] == found
    assert [line for line in lines if TERMS_FILE in line or "client terms" in line] == ([NOT_USED.format(said)] if said else [])
    is_told = bool(found or said)
    assert code == is_told and lines[-1] == f"{'1 error' if is_told else '0 errors'}, 0 warnings" and TERM not in "\n".join(lines)


def test_a_term_as_long_as_a_page_is_found_across_lines(vault, capsys):
    words = [_made_up(length=7) for _ in range(500)]
    term = " ".join(words)
    assert len(term) == 4999
    assert _l17(vault, capsys, "x\n" + "\n".join(words) + "\n", term) == ["line 2 holds a client term"]
    assert _l17(vault, capsys, "x\n" + "\n".join(words[1:]) + "\n", term) == []


@pytest.mark.skipif(sys.platform == "win32", reason="a link to a file needs admin rights on Windows")
@pytest.mark.parametrize("make", [os.symlink, os.link, lambda target, path: path.mkdir(), lambda target, path: os.mkfifo(path)],
                         ids=["link", "second name", "folder", "pipe"])
def test_a_file_of_terms_that_is_another_file_is_not_read(vault, capsys, make):
    """An account could have its lint tell what a hidden note says."""
    path = _terms("")
    path.unlink()
    make(_write(vault, "05-Self/mine.md", f"{TERM}\n"), path)
    said = NOT_USED.format("is a link or no file")
    assert _command(vault, capsys) == (1, [said, "1 error, 0 warnings"])
    assert (_stop_told(vault), _stop_told(vault)) == ([said], [])


# --- at a Stop ---


def _stop_told(vault):
    """What the personal account's Stop says, without its first line."""
    declared = Vault(vault)
    return (stop_check(vault, declared.interface, reach=lint.Reach.of(declared)) or "").splitlines()[1:]


def test_a_stop_tells_of_each_line_with_a_term_once(vault, monkeypatch):
    _terms(f"{TERM}\n")
    note = _write(vault, "02-Areas/note.md", f"we met {TERM}\n")
    steps = [
        (f"we met {TERM}\nmore\n", []), (f"we met {TERM}\nmore\nand {TERM}\n", ["lines 1 and 3 hold"]),
        (f"\n\nand {TERM}\nwe met {TERM}\n", []), (f"we met {TERM.upper()}\n", []), ("free\n", []), (f"we met {TERM}\n", ["line 1 holds"])]
    assert _stop_told(vault) == []
    for n, (text, told) in enumerate(steps):
        note.write_text(text, encoding="utf-8")
        os.utime(note, (2_000_000_000 + n, 2_000_000_000 + n))
        assert _stop_told(vault) == [f"error 02-Areas/note.md: L17 {line} a client term" for line in told], n
        assert TERM not in (vault / ".erudition/lint.json").read_text(encoding="utf-8").lower()


def test_a_stop_tells_of_a_name_with_a_term_once(vault):
    """Beside a line that comes later, and again for another note."""
    _terms(f"{TERM}\n")
    assert _stop_told(vault) == []
    first, second = (_write(vault, f"02-Areas/{TERM} {name}.md", "x\n") for name in ("kickoff", "review"))
    assert _stop_told(vault) == [f"error 02-Areas/*** {name}.md: L17 its name holds a client term" for name in ("kickoff", "review")]
    os.utime(first, (2_000_000_000, 2_000_000_000))
    assert _stop_told(vault) == []
    os.utime(_write(vault, second.relative_to(vault).as_posix(), f"{TERM}\n"), (2_000_000_000, 2_000_000_000))
    assert _stop_told(vault) == ["error 02-Areas/*** review.md: L17 its name and line 1 hold a client term"]
    state = lint.read_state(vault)
    assert state is not None and state["errors"] == 2 and _stop_told(vault) == []


def _reads(monkeypatch, vault):
    """Whether a Stop reads the vault, or ends early."""
    scans, scan = [], lint.scan_vault
    with monkeypatch.context() as patch:
        patch.setattr(lint, "scan_vault", lambda *args: scans.append(args) or scan(*args))
        assert _stop_told(vault) == []
    return bool(scans)


@pytest.mark.parametrize("ends", [True, False])
def test_a_file_of_terms_that_is_written_while_it_is_read_is_read_again(vault, capsys, monkeypatch, ends):
    """Half of the old text and half of the new one could be neither."""
    path, read, times = _terms("nobody\n"), Path.read_bytes, iter(range(2_000_000_000, 2_100_000_000))
    _write(vault, "02-Areas/note.md", f"{TERM}\n")

    def written(self):
        data = read(self)
        if self == path and (data == b"nobody\n" or not ends):
            path.write_bytes(f"{TERM}\n".encode())
            time_ = next(times)
            os.utime(path, (time_, time_))
        return data

    monkeypatch.setattr(Path, "read_bytes", written)
    never = ["client terms: erudition-client-terms.txt for personal can't be read just now, so it isn't used", "0 errors, 0 warnings"]
    assert _command(vault, capsys) == (1, ["error 02-Areas/note.md: L17 line 1 holds a client term", "1 error, 0 warnings"] if ends else never)


def test_a_stop_sees_a_file_of_terms_that_changed_in_its_time_alone(vault):
    """A name was mended for another of the same length."""
    _write(vault, "02-Areas/note.md", f"{TERM}\n")
    for n, (term, errors) in enumerate(((_made_up(), 0), (TERM, 1), (_made_up(), 0))):
        os.utime(_terms(f"{term}\n"), (2_000_000_000 + n, 2_000_000_000 + n))
        assert _stop_told(vault) == []
        state = lint.read_state(vault)
        assert state is not None and state["errors"] == errors, n


def test_a_file_of_terms_that_was_held_is_read_at_the_next_stop_though_nothing_changed(vault, monkeypatch):
    _write(vault, "02-Areas/note.md", f"{TERM}\n")
    _terms("nobody\n")
    assert _stop_told(vault) == []
    _terms(f"{TERM}\n")
    with monkeypatch.context() as patch:
        hold(patch, TERMS_FILE)
        assert _reads(patch, vault) and _reads(patch, vault)
    assert _reads(monkeypatch, vault) and not _reads(monkeypatch, vault)
    state = lint.read_state(vault)
    assert state is not None and state["errors"] == 1


@pytest.mark.parametrize("broken", ["held", "not text"])
def test_a_file_of_terms_that_cant_be_read_loses_no_finding_and_tells_none_twice(vault, monkeypatch, broken):
    """A note that didn't change while it was so is told of by the command alone."""
    _terms("nobody\n")
    old, new, other = (_write(vault, f"02-Areas/{name}.md", "x\n") for name in ("old", "new", "other"))
    _write(vault, "02-Areas/still.md", f"{TERM}\n")
    _stop_told(vault)
    _terms(f"{TERM}\n")
    old.write_text(f"{TERM}\n", encoding="utf-8")
    assert _stop_told(vault) == ["error 02-Areas/old.md: L17 line 1 holds a client term"]
    before = lint.read_state(vault)
    with monkeypatch.context() as patch:
        if broken == "held":
            hold(patch, TERMS_FILE)
        else:
            _terms(b"\xff")
        told = []
        for n, note in enumerate((old, new, other)):
            note.write_text(f"{TERM}\nmore\n" if note != other else "free\n", encoding="utf-8")
            os.utime(note, (2_000_000_000 + n, 2_000_000_000 + n))
            told += _stop_told(vault)
            assert _reads(patch, vault) == (broken == "held")
        state = lint.read_state(vault)
        assert told == ([NOT_USED.format("isn't UTF-8 text")] if broken == "not text" else [])
        assert state is not None and before is not None
        assert [f for f in state["findings"] if f["path"] != TERMS_FILE] == before["findings"] and len(before["findings"]) == 2
        assert state["errors"] == 2 + len(told)
    _terms(f"{TERM}\n")
    assert _stop_told(vault) == ["error 02-Areas/new.md: L17 line 1 holds a client term"]
    state = lint.read_state(vault)
    assert state is not None and state["errors"] == 3 and not _reads(monkeypatch, vault)


@pytest.mark.parametrize("content", ["{term}\n".encode("utf-16"), "M\u00fcller\n".encode("cp1252"), b"nobody\n" * 150_000], ids=["utf-16", "ansi", "too large"])
def test_a_file_of_terms_that_no_waiting_mends_is_told_by_the_first_stop_and_counted(vault, monkeypatch, capsys, content):
    """The first Stop on a machine tells nothing that was there before. That a
    rule doesn't work is another thing: Windows PowerShell 5 saves a text so."""
    path = _terms(content)
    told = _stop_told(vault)
    assert len(told) == 1 and told == _command(vault, capsys)[1][:-1]
    for step in range(2):
        state = lint.read_state(vault)
        assert state is not None and (state["errors"], state["warnings"]) == (1, 0) and not _reads(monkeypatch, vault), step
        _write(vault, "02-Areas/note.md", "x\n")
        assert _stop_told(vault) == []
    path.write_bytes(b"nobody\n")
    assert _stop_told(vault) == []
    state = lint.read_state(vault)
    assert state is not None and state["errors"] == 0 and not _reads(monkeypatch, vault)
    path.write_bytes(content)
    assert _stop_told(vault) == told, "and again once it was mended"


def _errors(vault):
    state = lint.read_state(vault)
    assert state is not None
    return state["errors"]


@pytest.mark.parametrize("gone", ["deleted", "emptied"])
def test_a_note_waits_while_the_broken_file_of_terms_is_gone(vault, monkeypatch, gone):
    """It is mended by hand, step by step. Once it was read nothing waits."""
    note, still = (_write(vault, f"02-Areas/{name}.md", "x\n") for name in ("note", "still"))
    still.write_text(f"{TERM}\n", encoding="utf-8")
    _terms("nobody\n")
    assert _stop_told(vault) == []
    path = _terms(b"\xff")
    os.utime(_write(vault, "02-Areas/note.md", f"{TERM} and {FIRST}\n"), (2_000_000_000, 2_000_000_000))
    assert _stop_told(vault) == [NOT_USED.format("isn't UTF-8 text")]
    path.unlink() if gone == "deleted" else path.write_bytes(b"")
    assert _stop_told(vault) == [] and _errors(vault) == 0 and not _reads(monkeypatch, vault)
    os.utime(_write(vault, "02-Areas/other.md", "x\n"), (2_000_000_000, 2_000_000_000))
    assert _stop_told(vault) == []
    _terms(f"{TERM}\n")
    assert _stop_told(vault) == ["error 02-Areas/note.md: L17 line 1 holds a client term"] and _errors(vault) == 2
    _terms(f"{FIRST}\n")
    assert _stop_told(vault) == [] and note.is_file()


def test_a_file_of_terms_that_was_broken_and_is_held_once_is_told_once(vault, monkeypatch):
    _terms(b"\xff")
    assert len(_stop_told(vault)) == 1
    with monkeypatch.context() as patch:
        hold(patch, TERMS_FILE)
        os.utime(_write(vault, "02-Areas/note.md", "x\n"), (2_000_000_000, 2_000_000_000))
        assert _stop_told(vault) == [] and _errors(vault) == 1
    assert _stop_told(vault) == [] and _errors(vault) == 1


def test_a_file_of_terms_that_is_broken_in_another_way_is_told_again(vault):
    for content, said in ((b"\xff", "isn't UTF-8 text"), (b"nobody\n" * 150_000, "is larger than 1 MB"), (b"\xff\xff", "isn't UTF-8 text")):
        _terms(content)
        assert _stop_told(vault) == [NOT_USED.format(said)] and _errors(vault) == 1


def test_a_file_of_terms_that_was_broken_at_the_first_stop_tells_of_no_old_note_once_mended(vault):
    _write(vault, "02-Areas/note.md", f"{TERM}\n")
    _terms(b"\xff")
    assert _stop_told(vault) == [NOT_USED.format("isn't UTF-8 text")]
    _terms(f"{TERM}\n")
    assert _stop_told(vault) == [] and _errors(vault) == 1


@pytest.mark.skipif(AS_ROOT, reason="root may read every file")
def test_a_file_of_terms_without_the_right_to_read_it_is_not_waited_for(vault, monkeypatch):
    with without_the_right_to_read(_terms(f"{TERM}\n")):
        assert _stop_told(vault) == [NOT_USED.format("can't be read")] and not _reads(monkeypatch, vault)
    assert _reads(monkeypatch, vault)


def test_a_state_with_something_else_among_what_waits_is_no_end_to_the_stops(vault, monkeypatch):
    _terms(b"\xff")
    _stop_told(vault)
    path = vault / ".erudition/lint.json"
    for waiting in ({"L17": [["x"], {}, 5, "02-Areas/note.md"], "L18": "x"}, ["L17"], 5):
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "waiting": waiting}), encoding="utf-8")
        _write(vault, "02-Areas/note.md", "x\n")
        assert _stop_told(vault) == []


def test_a_term_that_is_new_in_the_file_is_in_no_state_after_it(vault):
    """What the last Stop quoted before the word was a term isn't kept or told
    again. The Daily is unchanged and was judged at the Stop between."""
    _quoted_everywhere(vault, TERM, is_cut=False)
    assert _stop_told(vault) == []
    state = vault / ".erudition/lint.json"
    assert TERM in state.read_text(encoding="utf-8")
    _terms(f"{TERM}\n")
    with pytest.MonkeyPatch.context() as patch:
        hold(patch, "Alpha.md", "typed.md")
        _write(vault, "02-Areas/other.md", "x\n")
        assert _stop_told(vault) == [] and TERM not in state.read_text(encoding="utf-8").lower()
    for rel in QUOTED:
        os.utime(vault / rel, (2_000_000_000, 2_000_000_000))
    assert _stop_told(vault) == [f"error {rel}: L17 {said}" for rel, said in (
        ("01-Projects/Alpha/Alpha.md", "lines 3, 5, 6, 8, 10 and more hold a client term"), ("02-Areas/typed/typed.md", "line 2 holds a client term"))]


def test_a_term_that_is_added_is_in_the_next_stops_state_though_no_note_changed(vault, capsys):
    """Health and the command say the same; a Stop speaks of changed files alone."""
    _write(vault, "02-Areas/note.md", f"{TERM}\n")
    assert _stop_told(vault) == []
    for content, errors in ((f"{TERM}\n", 1), ("nobody\n", 0)):
        _terms(content)
        assert _stop_told(vault) == []
        state = lint.read_state(vault)
        assert state is not None and state["errors"] == errors == _command(vault, capsys)[0]


# --- the search ---


LETTERS = ["s", "S", "\u00df", "\u1e9e", "\u017f", "k", "\u212a", "f", "i", "\ufb01", "n", "\u0149", "\u02bc", "a", "\u1e9a", "\u02be", "e", "\u00e9",
           "e\u0301", "\u0301", "\u0323", "\u0130", "\u0391", "\u03b1", "\u03ac", "\u0345", "\u0f73", "\u0903", "\ubd81", "7", " ", " ", "\n", "\t", "\u00a0", "-", "_", "+", ".", "(", "\\"]
"""What is one letter to a reader and another to a machine, and what ends a word."""


def _by_hand(text, term):
    """Each place of a term in a text, by reading it letter for letter."""
    def is_letter(char):
        return char.isalnum() or unicodedata.category(char).startswith("M")

    def after_the_gap(at, before, part):
        """Where the next word starts: after blanks, or after dashes, low lines
        and blanks on one line, unless a word has such a sign there itself."""
        blank = at + len(text[at:]) - len(text[at:].lstrip())
        if blank > at and text.startswith(part, blank):
            return blank
        end = at
        while end < len(text) and text[end] != "\n" and (text[end].isspace() or text[end] in "-_"):
            end += 1
        return end if end > at and before[-1] not in "-_" and part[0] not in "-_" and text.startswith(part, end) else None

    text, places, parts = folded(text), [], folded(term).split()
    for start in range(len(text)):
        at = start
        for n, part in enumerate(parts):
            begins = after_the_gap(at, parts[n - 1], part) if n else at if text.startswith(part, at) else None
            if begins is None:
                break
            at = begins + len(part)
        else:
            if not (start and is_letter(text[start - 1]) and is_letter(text[start]) or at < len(text) and is_letter(text[at - 1]) and is_letter(text[at])):
                places.append(start)
    return text, places


@pytest.mark.parametrize("seed", range(4))
def test_the_search_finds_what_a_reader_finds(seed):
    """Many terms are searched another way than a few."""
    rng, hits = random.Random(seed), 0
    for _ in range(1500):
        term = "".join(rng.choices(LETTERS, k=rng.randint(1, 4)))
        text = "".join(rng.choices(LETTERS, k=rng.randint(0, 14)))
        if rng.random() < 0.6:
            text = f"{text[:5]}{rng.choice([term, term.upper(), term.swapcase()])}{text[5:]}"
        if rng.random() < 0.5:
            between = rng.choice(["b c", "b k7", "7 b"])
            term, text = between, f"{text[:5]}{between.replace(' ', rng.choice(['_', '-', ' - ', '_-', chr(10), chr(10) + '- ', '- ' + chr(10), '.']))}{text[5:]}"
        others = [f"{n}q" for n in range(rng.choice([0, 10, 40]))]
        whole, places = _by_hand(text, term) if any(char.isalnum() for char in folded(term)) and term.strip() else ("", [])
        terms = lint.ClientTerms(["\n".join([" ".join(term.split()), *others])])
        lines = {whole.count("\n", 0, start) + 1 for start in places}
        if len(lines) <= 5 and "\n" not in term:
            assert {*terms.lines(text)[0]} == lines, (term, text)
            assert _by_hand(terms.masked(text), term)[1] == [] or not places, (term, text)
            hits += bool(lines)
    assert hits > 150


MANY = {
    "5,000 names": lambda: "\n".join(_made_up() for _ in range(5000)),
    "5,000 names of three words, two of them in every note": lambda: "\n".join(f"the note {_made_up()}" for _ in range(5000)),
    "5,000 names in Greek letters": lambda: "\n".join(_made_up("\u03b2\u03b3\u03b4\u03b8\u03ba\u03bb", start="") for _ in range(5000)),
    "a term of 5,000 letters": lambda: _made_up(length=5000),
    "a term of 5,000 letters in words": lambda: "the note " * 555 + "end",
    "one letter": lambda: "a",
}


def a_note_with_no_term() -> str:
    """Its made-up words begin otherwise than any term: with 5,000 names, one in 390 runs had a word of the note among them."""
    return "\n".join(f"- the note [[n{n}]] is a note \u2014 of {_made_up(start='qx')} and a {_made_up(start='qx')}, `x{n}`" for n in range(60))


@pytest.mark.parametrize("terms", MANY)
def test_no_file_of_terms_makes_a_run_much_longer(terms):
    """Nor finds what isn't there: only the one letter is in the note. The time is the next test's."""
    found, _ = lint.ClientTerms([MANY[terms]()]).lines(a_note_with_no_term())
    assert bool(found) is (terms == "one letter")


@pytest.mark.speed
@pytest.mark.parametrize("terms", MANY)
def test_a_file_of_many_terms_is_searched_for_in_no_time(within, terms):
    """Held against the reading of the same notes, which is most of a run. What
    each file costs a whole run is in `specs/v21/evidence/rules.md`."""
    text = a_note_with_no_term()
    notes = [f"{text}\n{n}\n" for n in range(100)]
    client_terms = lint.ClientTerms([MANY[terms]()])
    searched = pace.seconds(lambda: [client_terms.lines(note) for note in notes])
    within(searched, pace.seconds(lambda: [lint.parse_note("a.md", note, 1) for note in notes]) / 2)


# --- L18: rules without a check ----------------------------------------------------------------


SKILL = "System/Claude/skills/plan/SKILL.md"
BASELINE = "System/rules-baseline.json"


@pytest.fixture
def rules(vault):
    """The vault with skills, and a CLAUDE.md that the personal one imports."""
    _write(vault, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n'
           '[bootstrap]\nskills_dir = "System/Claude/skills"\nclaude_md_import = "System/Claude/CLAUDE.md"\n')
    return vault


def _l18(vault, capsys, rel=SKILL):
    """The lines of a file that L18 tells of, with the word each one says."""
    said = re.compile(rf"warn {re.escape(rel)}: L18 line (\d+) says (.+), and names no check \(`enforced: <what>`\) or `prose only`")
    return [(int(found[1]), found[2]) for line in _command(vault, capsys)[1] if (found := said.fullmatch(line))]


@pytest.mark.parametrize("line, word", [
    ("You must ask.", "must"), ("Never push.", "never"), ("ALWAYS look first.", "always"), ("Do not push.", "do not"),
    ("- don't push", "don't"), ("Don\u2019t push.", "don't"), ("Do **not** push.", "do not"), ("_Never_ push", "never"),
    ("1. a must-have", "must"), ("> you must", "must"), ("| must | x |", "must"), ("## Never push", "never"), ("do\nnot push", "do not"),
    ("never and always", "never")])
def test_l18_tells_of_a_rule_that_names_no_check(rules, capsys, line, word):
    _write(rules, SKILL, f"\n{line}\n")
    assert _l18(rules, capsys) == [(2, word)]


@pytest.mark.parametrize("text", [
    "mustard, nevertheless, don'ts and dont", "`never` is a value", "```\nnever push\n```", "We push.", "do so, not that",
    "You must ask (enforced: `tests/test_a.py`).", "You must ask. `enforced: git-guard`", "Never push. Enforced: .github/main.yml",
    "Never push.\nIt breaks.\nProse only.", "Never push (prose\nonly).", "- never push\n  enforced: git-guard", "> never push\n> prose only",
    "never push\n`enforced: git-guard`\nand always ask", "- never push\n\n  enforced: git-guard", "- never push\n\n\n\tprose only",
    "1. free\n2. never push\n   at all\n\n   free\n\n   enforced: git-guard\n3. free", "> - never push\n>\n>   prose only",
    "- a\n  - never push\n\n    enforced: git-guard", "- never push\n\n  > prose only", ">  - never push\n>\n>    prose only", ">> - never push\n>>\n> >   prose only",
    "> - never push\n>\n>   > prose only"])
def test_l18_leaves_a_rule_with_its_check_alone(rules, capsys, text):
    _write(rules, SKILL, text + "\n")
    assert _l18(rules, capsys) == []


@pytest.mark.parametrize("text, lines", [
    ("must a\n\nenforced: x", [1]), ("- must a\n- enforced: x", [1]), ("- must a\n  - enforced: x", [1]), ("must a\n- enforced: x", [1]),
    ("| must a | enforced: x |\n| never b | |", [2]), ("## Never a\nprose only", [1]), ("must a\n---\nprose only", [1]),
    ("must a\n```\nenforced: x\n```", [1]), ("must a\n```\nx\n```\nprose only", [1]), ("- must a\n  ```\n  x\n  ```\n\n  prose only", [1]), ("must a (enforced: )", [1]), ("must a (enforced: <what>)", [1]),
    ("- must a\n\nenforced: x", [1]), ("- must a\n\n- enforced: x", [1]), ("- must a\n\n  - enforced: x", [1]), ("- free\n\n  must a\n\n  must b\n\nprose only", [3, 5]),
    ("- a\n  - must b\n\n  enforced: x", [2]), ("must a\n\n  enforced: x", [1]), ("- must a\n\n## b\n\n  enforced: x", [1]), ("- must a\n\n> prose only", [1]), ("- must a\n\n>   prose only", [1]),
    ("> - must a\n>\n> prose only", [1]), ("> - must a\n\n   prose only", [1]), ("  - must a\n\n  >  prose only", [1]), (">  - must a\n>\n>  prose only", [1]),
    (">> - must a\n>>\n>    prose only", [1]), ("> - must a\n>\n> >  prose only", [1]),
    ("must a, unenforced: x", [1]), ("must a in prose-only", [1]), ("must a\nfree\nnever b", [1, 3]),
    ("---\nname: plan\ndescription: Always plan.\n---\nmust a", [3, 5])])
def test_l18_reads_a_check_in_the_rules_own_paragraph_or_item(rules, capsys, text, lines):
    _write(rules, SKILL, text + "\n")
    assert [line for line, _ in _l18(rules, capsys)] == lines


def test_l18_reads_the_skills_and_the_templates_and_nothing_else(rules, capsys):
    """In a folder that is exempt too: the note types' rules don't fit there."""
    interface = rules / "System/note-interface.toml"
    interface.write_text(INTERFACE.replace("[exempt]\npaths = [", '[exempt]\npaths = ["System/", '), encoding="utf-8")
    read = [SKILL, "System/Claude/skills/plan/more/deep.md", "System/Claude/skills/loose.md", "System/Claude/CLAUDE.md"]
    for rel in [*read, "02-Areas/note.md", "CLAUDE.md", "System/Claude/skills/plan/run.py", "System/Claude/skills-old/x.md"]:
        _write(rules, rel, "You must ask.\n")
    assert sorted(line.split()[1][:-1] for line in _command(rules, capsys)[1] if ": L18 " in line) == sorted(read)


def test_l18_tells_its_lines_in_their_order(rules, capsys):
    _write(rules, SKILL, "\n\n".join(f"{n} must" for n in range(12)))
    assert [line for line, _ in _l18(rules, capsys)] == [*range(1, 25, 2)]


def _accept(vault, capsys):
    return _command(vault, capsys, "--accept-rules")


def test_accepted_rules_are_told_no_more_and_a_changed_one_is_new(rules, capsys):
    skill = _write(rules, SKILL, "Never a.\n\n  - must b\n\nalways c (enforced: x)\n")
    assert _l18(rules, capsys) == [(1, "never"), (3, "must")]
    assert _accept(rules, capsys) == (0, [f"accepted: 2 rule lines without a check, listed in {BASELINE}"])
    assert _command(rules, capsys) == (0, ["0 errors, 0 warnings"])
    skill.write_text("- must b\n\nNever a!\n\nalways c\n\nNever a.\n\nnever d (prose only)\n", encoding="utf-8")
    assert _l18(rules, capsys) == [(3, "never"), (5, "always")]
    _accept(rules, capsys)
    skill.write_text("Never a.\n\n  - must b\n\nalways c (enforced: x)\n", encoding="utf-8")
    assert _l18(rules, capsys) == []
    assert _accept(rules, capsys)[1][0].startswith("accepted: 2 rule lines")


def test_the_list_of_accepted_rules_names_no_file_and_no_text(rules, capsys):
    """Every account that may read System/ can read it."""
    _write(rules, SKILL, "Never call Nobody.\n")
    _write(rules, "System/Claude/skills/other/SKILL.md", "Never call Nobody.\n\nmust b\n")
    _accept(rules, capsys)
    listed = json.loads((rules / BASELINE).read_text(encoding="utf-8"))
    assert listed.keys() == {"about", "version", "accepted"} and listed["version"] == 1
    assert len(listed["accepted"]) == 2 and all(re.fullmatch("[0-9a-f]{16}", digest) for digest in listed["accepted"])
    assert listed["accepted"] == sorted(listed["accepted"])


def test_two_machines_read_the_list_alike(rules, tmp_path, capsys):
    """Git on Windows can write every file with other line ends."""
    text = "\ufeffNever a.\n\nmust b\u00e9\n\nalways c\n"
    _write(rules, SKILL, text)
    _accept(rules, capsys)
    listed = (rules / BASELINE).read_bytes()
    other = tmp_path / "other"
    for path in rules.rglob("*"):
        if path.is_file() and ".erudition" not in path.parts:
            _write(other, path.relative_to(rules).as_posix(), path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert _command(other, capsys) == _command(rules, capsys) == (0, ["0 errors, 0 warnings"])
    before = (other / BASELINE).stat().st_mtime_ns
    assert _accept(other, capsys)[0] == 0 and (other / BASELINE).stat().st_mtime_ns == before
    (other / BASELINE).unlink()
    _accept(other, capsys)
    assert (other / BASELINE).read_bytes() == listed and b"\r" not in listed
    for vault in (other, rules):
        _write(vault, SKILL, text.replace("must b", "must not b"))
    assert _command(other, capsys) == _command(rules, capsys) and _l18(rules, capsys) == [(3, "must")]


BROKEN_LIST = ("error System/rules-baseline.json: L18 {}, so no rule is checked: "
               "restore it, or write it anew from the personal account with `erudition lint --accept-rules`")
BROKEN = {"not json": "{", "a conflict": '<<<<<<< a\n{"version": 1, "accepted": []}\n>>>>>>> b\n', "a list": "[]", "another version": '{"version": 2, "accepted": []}',
          "no digests": '{"version": 1, "accepted": [1]}', "nested": "[" * 100_000}


@pytest.mark.parametrize("broken", [*BROKEN, "held"])
def test_a_list_that_cant_be_read_loses_no_finding_and_tells_none_twice(rules, capsys, monkeypatch, broken):
    """Every old rule would count as new. It is accepted anew only when the
    personal account asks for it. One that is only held is tried again at
    each Stop; the others are told once and count as an error."""
    skill = _write(rules, SKILL, "Never a.\n")
    _accept(rules, capsys)
    good = (rules / BASELINE).read_bytes()
    skill.write_text("Never a.\n\nmust b\n", encoding="utf-8")
    assert _stop_told(rules) == []
    told = lint.read_state(rules)
    with monkeypatch.context() as patch:
        if broken == "held":
            hold(patch, "rules-baseline.json")
        else:
            _write(rules, BASELINE, BROKEN[broken])
        os.utime(_write(rules, SKILL, "Never a.\n\nmust b\n\nalways c\n"), (2_000_000_000, 2_000_000_000))
        said = [] if broken == "held" else [BROKEN_LIST.format("is no list of accepted rules")]
        assert _command(rules, capsys) == (1, [*said, "1 error, 0 warnings"] if said else [f"{BASELINE}: couldn't be read", "0 errors, 0 warnings"])
        assert _command(rules, capsys, "01-Projects") == (0, ["0 errors, 0 warnings"])
        assert _stop_told(rules) == said
        kept = lint.read_state(rules)
        assert told is not None and kept is not None and kept["errors"] == len(said)
        assert [f for f in kept["findings"] if f["path"] != BASELINE] == told["findings"] != []
        assert _reads(patch, rules) == (broken == "held")
    os.utime(_write(rules, BASELINE, good), (2_000_000_001, 2_000_000_001))
    assert [line.partition(": L18 ")[2][:18] for line in _stop_told(rules)] == ["line 5 says always"]
    assert not _reads(monkeypatch, rules)


def test_a_list_that_stays_broken_is_counted_once(rules, capsys, monkeypatch):
    """Broken anew, and held once between two Stops."""
    _write(rules, SKILL, "Never a.\n")
    told = [BROKEN_LIST.format("is no list of accepted rules")]
    for n, (content, said) in enumerate((("{", told), ("[]", []))):
        os.utime(_write(rules, BASELINE, content), (2_000_000_000 + n, 2_000_000_000 + n))
        assert _stop_told(rules) == said and _errors(rules) == 1
    os.utime(_write(rules, SKILL, "Never a.\n\nmust b\n"), (2_000_000_000, 2_000_000_000))
    with monkeypatch.context() as patch:
        hold(patch, "rules-baseline.json")
        assert _stop_told(rules) == [] and _errors(rules) == 1
    assert _stop_told(rules) == [] and _errors(rules) == 1


@pytest.mark.skipif(AS_ROOT, reason="root may read every file")
def test_a_list_that_gets_its_right_to_be_read_back_is_read(rules, capsys, monkeypatch):
    """Nothing else changes with it, its time neither."""
    _write(rules, SKILL, "Never a.\n")
    _accept(rules, capsys)
    assert _stop_told(rules) == []
    with without_the_right_to_read(rules / BASELINE):
        assert _stop_told(rules) == [BROKEN_LIST.format("can't be read")] and _errors(rules) == 1 and not _reads(monkeypatch, rules)
    assert _stop_told(rules) == [] and _errors(rules) == 0 and not _reads(monkeypatch, rules)


def test_a_folder_in_the_place_of_the_list_is_told_and_forgotten_with_the_folder(rules):
    """An empty folder changes no file of the vault."""
    _write(rules, SKILL, "Never a.\n")
    assert _stop_told(rules) == []
    (rules / BASELINE).mkdir()
    assert _stop_told(rules) == [BROKEN_LIST.format("is a folder")] and _errors(rules) == 1
    (rules / BASELINE).rmdir()
    assert _stop_told(rules) == [] and _errors(rules) == 0


def test_a_file_that_waits_for_one_rule_is_not_told_of_by_another(rules, capsys):
    """The skill changed while the terms couldn't be read. Its old rule is new
    only because the list was cut, and of that no Stop tells."""
    os.utime(_write(rules, SKILL, "Never a.\n"), (2_000_000_000, 2_000_000_000))
    _accept(rules, capsys)
    assert _stop_told(rules) == []
    _terms(b"\xff")
    os.utime(_write(rules, SKILL, "Never a.\n\nplan\n"), (2_000_000_001, 2_000_000_001))
    assert _stop_told(rules) == [NOT_USED.format("isn't UTF-8 text")]
    _write(rules, BASELINE, '{"version": 1, "accepted": []}')
    assert _stop_told(rules) == [] and _l18(rules, capsys) == [(1, "never")]


def test_both_files_that_rules_read_can_be_broken_and_are_mended_one_by_one(rules, capsys):
    """What changed meanwhile is judged by each rule as soon as it can."""
    skill = _write(rules, SKILL, "Never a.\n")
    _accept(rules, capsys)
    good = (rules / BASELINE).read_bytes()
    _terms(b"\xff")
    _write(rules, BASELINE, "{")
    told = [NOT_USED.format("isn't UTF-8 text"), BROKEN_LIST.format("is no list of accepted rules")]
    assert _stop_told(rules) == told
    os.utime(_write(rules, SKILL, f"Never a {TERM}.\n"), (2_000_000_000, 2_000_000_000))
    assert _stop_told(rules) == []
    _terms(f"{TERM}\n")
    assert _stop_told(rules) == [f"error {SKILL}: L17 line 1 holds a client term"]
    os.utime(_write(rules, BASELINE, good), (2_000_000_001, 2_000_000_001))
    assert [line.partition(": L18 ")[2][:17] for line in _stop_told(rules)] == ["line 1 says never"]
    assert _stop_told(rules) == [] and skill.is_file()


def test_nothing_is_accepted_while_a_rule_file_cant_be_read(rules, capsys, monkeypatch):
    """Its rules would be missing in the list, and be told as new."""
    _write(rules, SKILL, "Never a.\n")
    _accept(rules, capsys)
    before = (rules / BASELINE).read_bytes()
    _write(rules, "System/Claude/CLAUDE.md", "must b\n")
    hold(monkeypatch, "SKILL.md")
    assert _accept(rules, capsys) == (1, [f"{SKILL}: couldn't be read", "nothing is accepted"])
    assert (rules / BASELINE).read_bytes() == before


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="a mode closes a folder only for a non-root POSIX user")
@pytest.mark.parametrize("closed, is_refused", [("System/Claude/skills/other", True), ("System/Claude/skills", True), ("System/Claude", True), ("05-Self", False)])
def test_nothing_is_accepted_while_a_folder_of_rules_cant_be_listed(rules, capsys, closed, is_refused):
    """The list would lack its lines without a word. A template that lies
    elsewhere is read, so there is something to accept."""
    _write(rules, "System/machines.toml", (rules / "System/machines.toml").read_text(encoding="utf-8").replace(
        'claude_md_import = "System/Claude/CLAUDE.md"', 'claude_md_import = "Templates/CLAUDE.md"'))
    for rel in (SKILL, "System/Claude/skills/other/SKILL.md", "05-Self/mine.md"):
        _write(rules, rel, f"Never {rel}.\n")
    _accept(rules, capsys)
    before = (rules / BASELINE).read_bytes()
    _write(rules, "Templates/CLAUDE.md", "must b\n")
    (rules / closed).chmod(0)
    try:
        said = _accept(rules, capsys)
    finally:
        (rules / closed).chmod(0o755)
    refused = (1, [f"{closed}/: couldn't be listed", "nothing is accepted"])
    assert said == (refused if is_refused else (0, [f"accepted: 3 rule lines without a check, listed in {BASELINE}"]))
    assert ((rules / BASELINE).read_bytes() == before) == is_refused


def test_a_folder_in_the_place_of_the_list_is_told_as_a_sentence(rules, capsys):
    _write(rules, SKILL, "Never a.\n")
    (rules / BASELINE).mkdir()
    assert _command(rules, capsys) == (1, [BROKEN_LIST.format("is a folder"), "1 error, 0 warnings"])
    assert _accept(rules, capsys) == (1, [f"{BASELINE} is a folder: move it away first", "nothing is accepted"])
    assert [*(rules / BASELINE).iterdir()] == []


def test_a_list_that_cant_be_written_leaves_the_old_one_whole(rules, capsys, monkeypatch):
    """It is written beside the vault's notes and renamed into place."""
    _write(rules, SKILL, "Never a.\n")
    _accept(rules, capsys)
    before = (rules / BASELINE).read_bytes()
    _write(rules, SKILL, "Never a.\n\nmust b\n")

    def full(*paths):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", full)
        assert _accept(rules, capsys) == (1, [f"{BASELINE}: couldn't be written (No space left on device)", "nothing is accepted"])
    assert (rules / BASELINE).read_bytes() == before
    assert _accept(rules, capsys)[0] == 0 and (rules / BASELINE).read_bytes() != before


NO_LIST = f"rules: {BASELINE} isn't there, so every rule without a check counts as new; the personal account accepts those of now with `erudition lint --accept-rules`"


def test_without_a_list_it_is_said_how_the_old_rules_are_accepted(rules, capsys):
    """Beside the rules, and not where there are none."""
    skill = _write(rules, SKILL, "Plan.\n")
    assert _command(rules, capsys) == (0, ["0 errors, 0 warnings"]) and _stop_told(rules) == []
    os.utime(_write(rules, SKILL, "\n\n".join(f"Never {n}." for n in range(7))), (2_000_000_000, 2_000_000_000))
    code, lines = _command(rules, capsys)
    assert code == 0 and lines[-2:] == [NO_LIST, "0 errors, 7 warnings"] and lines.count(NO_LIST) == 1
    assert NO_LIST not in _command(rules, capsys, "01-Projects")[1]
    assert _stop_told(rules)[-2:] == ["+2 more", NO_LIST]
    _accept(rules, capsys)
    os.utime(_write(rules, SKILL, skill.read_text(encoding="utf-8") + "\n\nmust b\n"), (2_000_000_001, 2_000_000_001))
    assert len(_stop_told(rules)) == 1 and NO_LIST not in _command(rules, capsys)[1]


def test_skills_without_an_open_rule_are_accepted_as_an_empty_list(rules, capsys):
    """Without the list, the first open rule would be told with the hint to
    accept the old ones, of which there are none."""
    skill = _write(rules, SKILL, "Never a (enforced: x).\n")
    assert _accept(rules, capsys) == (0, [f"accepted: 0 rule lines without a check, listed in {BASELINE}"])
    assert json.loads((rules / BASELINE).read_text(encoding="utf-8"))["accepted"] == []
    skill.write_text("must b\n", encoding="utf-8")
    assert _l18(rules, capsys) == [(1, "must")] and NO_LIST not in _command(rules, capsys)[1]


def test_a_vault_without_skills_accepts_nothing(vault, capsys):
    code, lines = _accept(vault, capsys)
    assert code == 0 and lines == ["nothing to accept: the vault holds no skill and no CLAUDE.md template that its manifest names"]
    assert not (vault / BASELINE).exists()


def test_rules_are_accepted_for_the_whole_vault_or_not_at_all(rules, capsys):
    with pytest.raises(SystemExit) as end:
        _command(rules, capsys, "--accept-rules", SKILL)
    assert end.value.code == 2 and "--accept-rules takes no paths" in capsys.readouterr().err
    assert not (rules / BASELINE).exists()
