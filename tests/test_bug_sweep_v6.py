"""Findings of the v6 bug sweep (`/code-review high` over d7bf4c9..8c5d3e2),
each a test that fails on the pre-fix code."""

from __future__ import annotations

import dataclasses

import pytest
from access_world import TAGGED, TODAY
from access_world import build as build_access
from repo_world import build, clone, guard

from erudition import access, access_cli, bootstrap, logline
from erudition.access import write_lock
from erudition.interface import LogSpec, load_interface
from erudition.manifest import load_manifest


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


@pytest.mark.parametrize("command", [
    "GIT_DIR={jat}/.git git -C {play} commit -m x",
    "git --git-dir={jat}/.git -C {play} commit -m x",
    "git --work-tree={jat} -C {play} commit -m x",
])
def test_an_absolute_dash_c_does_not_undo_a_redirected_git_dir(world, capsys, command):
    command = command.format(jat=(world.code / "JAT").as_posix(), play=(world.code / "Playground").as_posix())
    code, err = guard(capsys, command, world.home, world.work_transcript)
    assert code == 2 and "can't tell which repo" in err


@pytest.mark.parametrize("command", [
    "env -u CLAUDE_CONFIG_DIR python -m erudition.cli access approve --yes",
    "erudition-mcp access purge tuncarp --apply --yes",
    "uv run python -m erudition.cli zone grant tuncarp shared/reference write",
    "python -c 'from erudition.access_cli import approve; approve(v, yes=True)'",
    "python3 -c \"from erudition.access import write_lock\"",
    "uv run python - <<EOF\nfrom erudition import cli\ncli.main(['access', 'approve', '--yes'])\nEOF",
])
def test_access_changes_are_blocked_whatever_form_the_module_is_called_in(world, capsys, command):
    code, err = guard(capsys, command, world.home, world.work_transcript)
    assert code == 2 and "only the personal account changes access" in err


@pytest.mark.parametrize("command", [
    "grep -rn write_lock erudition/",
    "uv run pytest -q tests/test_access_cli.py",
    "python -m erudition access --help",
])
def test_reading_or_testing_the_access_code_is_not_blocked(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", world.work_transcript)[0] == 0


def test_a_host_the_lock_has_no_projects_root_for_refuses_commits(world, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    code, err = guard(capsys, "git commit -m x", world.code / "JAT", world.work_transcript)
    assert code == 2 and "newbox" in err
    assert guard(capsys, "git status", world.code / "JAT", world.work_transcript)[0] == 0
    assert guard(capsys, "git commit -m x", world.code / "JAT", world.personal_transcript)[0] == 0


def test_doctor_warns_when_the_lock_has_no_projects_root_for_this_host(world, monkeypatch, capsys):
    from erudition import doctor

    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    doctor.check_scope_deny(doctor.Report(world.home, False), {"permissions": {"deny": []}}, world.vault, "tuncarp",
                            "fix")
    assert "no projects_root for newbox" in capsys.readouterr().out


@pytest.mark.parametrize("origin", ["/srv/git/notes-tool.git", "file:///srv/git/notes-tool.git", "../bare/notes.git"])
def test_a_repo_with_a_local_origin_is_personal(world, capsys, origin):
    clone(world.code, "notes-tool", origin)
    table = access.load_lock(world.vault)
    assert isinstance(table, access.AccessTable)
    assert access.repo_zone(table, world.code / "notes-tool", origin, world.code) == access.PERSONAL
    assert guard(capsys, "git commit -m x", world.code / "notes-tool", world.work_transcript)[0] == 2


def test_a_zone_can_still_claim_a_local_origin_repo_by_name(world):
    table = access.load_lock(world.vault)
    assert isinstance(table, access.AccessTable)
    zones = dict(table.zones)
    work = zones["professional/tuncarp"]
    zones["professional/tuncarp"] = dataclasses.replace(work, repos=(*work.repos, "notes-tool"))
    claimed = dataclasses.replace(table, zones=zones)
    assert access.repo_zone(claimed, world.code / "notes-tool", "/srv/git/notes-tool.git", world.code) \
        == "professional/tuncarp"


def test_recent_log_matches_a_project_spelled_in_another_case(tmp_path):
    world = build_access(tmp_path)
    daily = world.vault / f"Daily/{TODAY.isoformat()}.md"
    daily.write_text(daily.read_text(encoding="utf-8").replace("## Log\n", "## Log\n- [[tuncarp]] lower (manual)\n", 1),
                     encoding="utf-8")
    interface = load_interface(world.vault, load_manifest(world.vault))
    found = logline.read_log_lines(world.vault, interface, {"Tuncarp"}, 1, today=TODAY)
    assert [entry.line for entry in found] == ["- [[tuncarp]] lower (manual)"]
    (world.vault / f"Daily/{TODAY.fromordinal(TODAY.toordinal() - 1)}.md").write_bytes(b"## Log\n- [[Tuncarp]] caf\xe9\n")
    assert logline.read_log_lines(world.vault, interface, {"Tuncarp"}, 2, today=TODAY) == found


def test_purge_removes_the_tagged_lines_after_a_line_lands_above_them(tmp_path, monkeypatch):
    world = build_access(tmp_path)
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(world.home))
    write_lock(world.vault, load_manifest(world.vault).access)
    daily = world.vault / f"Daily/{TODAY.isoformat()}.md"

    def a_line_lands_while_the_user_reads(question: str, yes: bool, ask) -> bool:
        text = daily.read_text(encoding="utf-8")
        daily.write_text(text.replace("## Log\n", "## Log\n- [[Fitness]] stretched (manual)\n", 1), encoding="utf-8")
        return True

    monkeypatch.setattr(access_cli, "_confirm", a_line_lands_while_the_user_reads)
    access_cli.purge(world.vault, "tuncarp", apply=True)
    text = daily.read_text(encoding="utf-8")
    assert not any(line in text for line in TAGGED)
    assert "- [[Fitness]] stretched (manual)" in text and "- [[Fitness]] swam (manual)" in text


@pytest.mark.parametrize("tag, allowed", [
    ("manual, tuncarp", True),
    ("auto:session@win, acme-2", True),
    ("manual, Tuncarp", False),
    ("manual, see PR 12", False),
    ("manual,", False),
])
def test_a_comma_suffix_must_be_shaped_like_an_account(tag, allowed):
    assert LogSpec(("manual", "auto:*")).allows(tag) is allowed


def test_the_scope_refusal_points_to_the_personal_account():
    text = bootstrap.scope_refusal("acme")
    assert "personal account" in text and "run 'erudition bootstrap --scope acme' or" not in text
