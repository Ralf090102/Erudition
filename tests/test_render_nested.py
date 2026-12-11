"""Nested projects (v5 ticket 02): `<projects>/<G>/<P>/<P>.md` in renders and lint."""

import datetime as dt

import pytest

from erudition.interface import load_interface
from erudition.lint import lint_vault
from erudition.manifest import load_manifest
from erudition.render import build_model, render_current, render_dashboard

NOW = dt.datetime(2026, 12, 7, 9, 0)

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"

[locations]
"01-Projects/*/{folder}.md" = "project"
"01-Projects/*/*/{folder}.md" = "project"
"02-Areas/*/{folder}.md" = "area"

[types.project]
required = ["type", "status", "blocked"]
sections = ["Why", "Objectives", "Decisions", "Links"]
"""


def _write(root, rel, body):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _project(objectives, status="building"):
    return (
        f"---\ntype: project\nstatus: {status}\nblocked:\n---\n\n"
        f"## Why\nx\n\n## Objectives\n### Now\n{objectives}\n## Decisions\n\n## Links\n"
    )


@pytest.fixture(autouse=True)
def _host(monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "box")


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    _write(root, "System/note-interface.toml", INTERFACE)
    _write(root, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    _write(root, "01-Projects/Tuncarp/Tuncarp.md", _project("- [ ] t1\n"))
    _write(root, "01-Projects/Tuncarp/Amblee/Amblee.md", _project("- [ ] a1\n- [ ] a2\n"))
    _write(
        root,
        "01-Projects/Tuncarp/Amblee-Rewrite/Amblee-Rewrite.md",
        _project("- [ ] r1\n- [ ] r2\n- [ ] r3\n", status="paused"),
    )
    _write(root, "01-Projects/Tuncarp/Amblee/Deep/Deep.md", _project("- [ ] d1\n"))
    _write(root, "01-Projects/Zeta/Zeta.md", _project("- [ ] z1\n"))
    return root


def _ctx(vault):
    manifest = load_manifest(vault)
    return manifest, load_interface(vault, manifest)


def test_model_records_parent_and_children(vault):
    manifest, interface = _ctx(vault)
    model = build_model(vault, interface, manifest)
    by_name = {p.name: p for p in model.projects}

    assert set(by_name) == {"Tuncarp", "Amblee", "Amblee-Rewrite", "Zeta"}
    assert by_name["Amblee"].parent == "Tuncarp"
    assert sorted(p.name for p in model.projects if p.parent == "Tuncarp") == ["Amblee", "Amblee-Rewrite"]
    assert by_name["Zeta"].parent is None
    assert model.not_migrated == []


def test_dashboard_lists_children_under_their_parent_with_own_counts(vault):
    manifest, interface = _ctx(vault)
    text = render_dashboard(vault, interface, manifest, NOW, "box", hot_spot_fn=lambda repo: [])
    rows = [line for line in text.splitlines() if line.startswith("| ") and "[[" in line]
    names = [row.split("|")[1].split(" (stale)")[0].strip() for row in rows]

    tuncarp = names.index("[[Tuncarp]]")
    assert set(names[tuncarp + 1:tuncarp + 3]) == {"↳ [[Amblee]]", "↳ [[Amblee-Rewrite]]"}
    assert "[[Zeta]]" in names and "[[Deep]]" not in " ".join(names)

    def open_count(name):
        (row,) = [r for r, n in zip(rows, names, strict=True) if n == name]
        return row.split("|")[4].strip()

    assert open_count("[[Tuncarp]]") == "1"
    assert open_count("↳ [[Amblee]]") == "2"
    assert open_count("↳ [[Amblee-Rewrite]]") == "3"


def test_current_lists_every_project_once_children_after_parent(vault):
    manifest, interface = _ctx(vault)
    text = render_current(vault, interface, manifest, NOW, "box")
    section = text.split("## Projects\n", 1)[1].split("\n## ", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("- [[")]
    names = [line[4:].split("]]", 1)[0] for line in lines]

    assert sorted(names) == ["Amblee", "Amblee-Rewrite", "Tuncarp", "Zeta"]
    assert names.index("Amblee") > names.index("Tuncarp")
    assert names.index("Amblee-Rewrite") > names.index("Tuncarp")
    assert "Deep" not in section


def test_l13_quiet_for_nested_projects_and_fires_for_a_group_without_note(vault):
    manifest, interface = _ctx(vault)
    findings = [f for f in lint_vault(vault, interface) if f.rule == "L13"]
    assert findings == []

    _write(vault, "01-Projects/Client/Sub/Sub.md", _project("- [ ] s\n"))
    findings = [f for f in lint_vault(vault, interface) if f.rule == "L13"]
    assert [f.path for f in findings] == ["01-Projects/Client/"]
    model = build_model(vault, interface, manifest)
    assert "Client" in model.not_migrated


def test_nested_project_notes_get_section_lint(vault):
    manifest, interface = _ctx(vault)
    _write(vault, "01-Projects/Tuncarp/Bare/Bare.md", "---\ntype: project\nstatus: building\nblocked:\n---\n\n## Links\n")
    findings = [f for f in lint_vault(vault, interface) if f.path == "01-Projects/Tuncarp/Bare/Bare.md"]
    assert any(f.rule == "L2" for f in findings)


def test_same_name_at_two_depths_is_a_lint_error(vault):
    manifest, interface = _ctx(vault)
    _write(vault, "01-Projects/Amblee/Amblee.md", _project("- [ ] x\n"))
    findings = [f for f in lint_vault(vault, interface) if f.rule == "L6"]
    assert findings and all(f.level == "error" for f in findings)
