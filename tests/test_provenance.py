"""Provenance (v6 ticket 04): what a non-personal account writes outside its
own professional zone says who wrote it, and its Log lines carry its account."""

from __future__ import annotations

import pytest
from conftest import approve
from test_server_scope import D0, FILES, V6_MANIFEST, _project

from erudition import lint, logline, pending
from erudition.interface import Interface, LogSpec

MANIFEST = V6_MANIFEST.replace(
    '  { zone = "shared/kestrel", allow = ["read", "write", "log"] },\n',
    '  { zone = "shared/kestrel", allow = ["read", "write", "log"] },\n'
    '  { zone = "professional/acme", allow = ["read", "write"] },\n',
) + '\n[zones."professional/acme"]\nnotes = ["01-Projects/Acme"]\n'

KESTREL = "01-Projects/Kestrel/Kestrel.md"


@pytest.fixture
def vault(vault_path):
    files = dict(FILES)
    files["System/machines.toml"] = MANIFEST
    files[KESTREL] = _project("Japanese study app.")
    files["01-Projects/Kestrel/plain.md"] = "no frontmatter here\n"
    files["01-Projects/Acme/Acme.md"] = _project("Second client.")
    for rel, text in files.items():
        path = vault_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    approve(vault_path)
    return vault_path


@pytest.fixture
def tundra(vault, reload_server):
    return reload_server(ERUDITION_SCOPE="tundra")


@pytest.fixture
def personal(vault, reload_server):
    return reload_server()


def _text(vault, rel):
    return (vault / rel).read_text(encoding="utf-8")


def _touched(vault, rel):
    return lint.parse_frontmatter(_text(vault, rel))[0].get("touched_by")


# --- notes ------------------------------------------------------------------


@pytest.mark.parametrize("tool", ["write_note", "append_to_note", "str_replace_in_note"])
def test_each_write_tool_stamps_a_shared_note(tundra, vault, tool):
    if tool == "write_note":
        result = tundra.write_note(KESTREL, _project("Kanji app."), overwrite=True)
    elif tool == "append_to_note":
        result = tundra.append_to_note(KESTREL, "- one more line")
    else:
        result = tundra.str_replace_in_note(KESTREL, "Japanese", "Kanji")
    assert not result.startswith(("Refused", "Error", "Nothing")), result
    assert _touched(vault, KESTREL) == ["tundra"]
    assert lint.parse_frontmatter(_text(vault, KESTREL))[0]["type"] == "project"


def test_a_new_note_and_a_note_without_frontmatter_get_only_the_key(tundra, vault):
    tundra.write_note("01-Projects/Kestrel/new.md", "hello\n")
    assert _text(vault, "01-Projects/Kestrel/new.md") == "---\ntouched_by: [tundra]\n---\nhello\n"
    tundra.append_to_note("01-Projects/Kestrel/plain.md", "more")
    assert _text(vault, "01-Projects/Kestrel/plain.md").startswith("---\ntouched_by: [tundra]\n---\nno frontmatter")


def test_own_professional_zone_is_never_stamped(tundra, vault):
    before = _text(vault, "01-Projects/Tundra/Tundra.md")
    tundra.str_replace_in_note("01-Projects/Tundra/Tundra.md", "Agency", "Studio")
    assert _text(vault, "01-Projects/Tundra/Tundra.md") == before.replace("Agency", "Studio")
    tundra.write_note("01-Projects/Tundra/plain.md", "no frontmatter\n")
    assert _text(vault, "01-Projects/Tundra/plain.md") == "no frontmatter\n"


def test_a_second_professional_zone_is_stamped(tundra, vault):
    tundra.str_replace_in_note("01-Projects/Acme/Acme.md", "Second", "Other")
    assert _touched(vault, "01-Projects/Acme/Acme.md") == ["tundra"]


@pytest.mark.parametrize("key", ["touched_by:\n  - zeta", "touched_by: zeta"], ids=["block", "scalar"])
def test_the_stamp_is_a_sorted_union_never_duplicated(tundra, vault, key):
    path = vault / KESTREL
    path.write_text(f"---\ntype: project\nstatus: building\n{key}\n---\n\n## Why\nstep1\n", encoding="utf-8")
    tundra.str_replace_in_note(KESTREL, "step1", "step2")
    tundra.str_replace_in_note(KESTREL, "step2", "step3")
    assert _text(vault, KESTREL) == "---\ntype: project\nstatus: building\ntouched_by: [tundra, zeta]\n---\n\n## Why\nstep3\n"


def test_personal_writes_never_stamp_and_keep_the_key(personal, vault):
    personal.str_replace_in_note(KESTREL, "Japanese", "Kanji")
    assert _text(vault, KESTREL) == _project("Kanji study app.")
    path = vault / KESTREL
    path.write_text("---\ntype: project\ntouched_by: [tundra]\n---\nbody\n", encoding="utf-8")
    personal.str_replace_in_note(KESTREL, "body", "text")
    assert _text(vault, KESTREL) == "---\ntype: project\ntouched_by: [tundra]\n---\ntext\n"


# --- Log lines --------------------------------------------------------------


def test_source_tags_round_trip():
    line = logline.format_line("Amber", "fixed deploy", "", "manual", "", account="tundra")
    assert line == "- [[Amber]] fixed deploy (manual, tundra)"
    assert logline.split_source("manual, tundra") == ("manual", "tundra")
    assert logline.split_source("auto:session@win") == ("auto:session@win", None)
    assert logline.format_line("A", "x", source="manual") == "- [[A]] x (manual)"


def test_a_tundra_log_line_is_tagged(tundra, vault):
    assert tundra.append_log_line("Amber", "fixed deploy").startswith("Logged to ")
    assert "- [[Amber]] fixed deploy (manual, tundra)" in _text(vault, f"Daily/{D0}.md")


def test_a_personal_log_line_stays_untagged(personal, vault):
    personal.append_log_line("Amber", "fixed deploy")
    assert "- [[Amber]] fixed deploy (manual)\n" in _text(vault, f"Daily/{D0}.md")


@pytest.mark.parametrize("server", ["tundra", "personal"])
def test_a_source_naming_an_account_is_refused(request, vault, server):
    srv = request.getfixturevalue(server)
    result = srv.append_log_line("Amber", "x", source="manual, acme")
    assert result.startswith("Refused:") and "acme" not in _text(vault, f"Daily/{D0}.md")


def test_a_tagged_draft_keeps_its_tag_when_approved_or_edited(personal, vault):
    daily = vault / f"Daily/{D0}.md"
    daily.write_text(daily.read_text(encoding="utf-8")
                     + "- [[Tundra]] wrote specs (auto:session@win, tundra) ^tag11111\n"
                     + "- [[Tundra]] fixed ci (auto:session@win, tundra) ^tag22222\n", encoding="utf-8")
    personal.resolve_pending(approve=["tag11111"], edits={"tag22222": "fixed the CI"})
    log = _text(vault, f"Daily/{D0}.md")
    assert "- [[Tundra]] wrote specs (auto:session@win, tundra) ^tag11111" in log
    assert "- [[Tundra]] fixed the CI (auto:session@win, tundra) ^tag22222" in log


def test_a_tagged_pending_draft_is_written_with_its_account(vault):
    from erudition.interface import load_interface
    from erudition.manifest import load_manifest

    interface = load_interface(vault, load_manifest(vault))
    draft = logline.Draft("Tundra", "drafted brief", "", "auto:session@win", "abcd1234", D0, account="tundra")
    assert pending.add_pending(vault, interface, draft).status == "written"
    assert "(auto:session@win, tundra) ^abcd1234" in _text(vault, f"Daily/{D0}.md")


# --- lint -------------------------------------------------------------------


def _lint(vault):
    from erudition.interface import load_interface
    from erudition.manifest import load_manifest

    return lint.lint_vault(vault, load_interface(vault, load_manifest(vault)))


def test_lint_flags_undeclared_accounts_and_passes_tagged_sources(vault):
    (vault / KESTREL).write_text("---\ntype: project\nstatus: building\ntouched_by: [nobody, tundra]\n---\n\n## Why\nx\n",
                               encoding="utf-8")
    daily = vault / f"Daily/{D0}.md"
    daily.write_text("---\ntype: daily\n---\n\n## Log\n- [[Tundra]] a (manual, tundra)\n"
                     "- [[Tundra]] b (manual, nobody)\n- [[Tundra]] c (auto:session@win, tundra) ^abcd1234\n",
                     encoding="utf-8")
    findings = [f for f in _lint(vault) if f.path in (KESTREL, f"Daily/{D0}.md")]
    errors = [(f.path, f.message) for f in findings if f.level == "error"]
    assert any(p == KESTREL and "nobody" in m and "touched_by" in m for p, m in errors)
    assert any(p.startswith("Daily") and "nobody" in m for p, m in errors)
    assert not any("tundra" in m and "nobody" not in m for _, m in errors)
    assert not any(f.rule == "L5" for f in findings)


def test_logspec_matches_the_source_part_only():
    spec = LogSpec(sources=("manual", "auto:*"))
    assert spec.allows("manual, tundra") and spec.allows("auto:session@win, tundra")
    assert not spec.allows("bogus, tundra")
    assert Interface(path=None).accounts is None  # type: ignore[arg-type]


# --- PR #54 review ----------------------------------------------------------


def test_an_overwrite_keeps_recorded_accounts_and_ignores_the_callers(tundra, personal_after, vault):
    (vault / KESTREL).write_text("---\ntype: project\ntouched_by: [acme]\n---\nx\n", encoding="utf-8")
    tundra.write_note(KESTREL, "---\ntitle: x\ntouched_by: [zeta]\n---\nbody\n", overwrite=True)
    assert _touched(vault, KESTREL) == ["acme", "tundra"]
    own = "01-Projects/Tundra/forged.md"
    tundra.write_note(own, "---\ntouched_by: [zeta]\n---\nbody\n")
    assert "touched_by" not in _text(vault, own)
    personal_after().write_note(KESTREL, "---\ntitle: y\n---\nnew\n", overwrite=True)
    assert _touched(vault, KESTREL) == ["acme", "tundra"]


@pytest.fixture
def personal_after(reload_server):
    return lambda: reload_server()


def test_an_unindented_block_list_is_merged_not_broken(tundra, vault):
    (vault / KESTREL).write_text("---\ntitle: x\ntouched_by:\n- acme\n- zeta\n---\nbody\n", encoding="utf-8")
    tundra.str_replace_in_note(KESTREL, "body", "text")
    assert _text(vault, KESTREL) == "---\ntitle: x\ntouched_by: [acme, tundra, zeta]\n---\ntext\n"


@pytest.mark.skipif(not hasattr(__import__("os"), "symlink"), reason="no symlinks")
def test_a_write_through_a_link_into_a_shared_note_is_stamped(tundra, vault):
    import os

    link = vault / "01-Projects/Tundra/kestrel-link.md"
    try:
        os.symlink(vault / KESTREL, link)
    except OSError:
        pytest.skip("symlinks not permitted")
    result = tundra.str_replace_in_note("01-Projects/Tundra/kestrel-link.md", "Japanese", "Kanji")
    if result.startswith("Refused"):
        return
    assert _touched(vault, KESTREL) == ["tundra"]


def test_a_tundra_edit_of_a_pending_line_carries_its_tag(tundra, vault):
    tundra.resolve_pending(edits={"work1111": "rewritten brief"})
    assert "- [[Tundra]] rewritten brief (auto:session, tundra) ^work1111" in _text(vault, f"Daily/{D0}.md")


def test_lint_ignores_a_parenthetical_that_is_no_source_and_checks_pending_tags(vault):
    daily = vault / f"Daily/{D0}.md"
    daily.write_text("---\ntype: daily\n---\n\n## Log\n- [[Tundra]] compared tools (see A, B)\n\n"
                     "## Log (pending)\n- [[Tundra]] x (auto:session@mac, nobody) ^s9999999\n", encoding="utf-8")
    l15 = [f for f in _lint(vault) if f.rule == "L15"]
    assert [("nobody" in f.message, f.path) for f in l15] == [(True, f"Daily/{D0}.md")]
