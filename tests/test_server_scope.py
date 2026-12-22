"""MCP tools in scope mode (v5 ticket 03): ERUDITION_SCOPE=tundra on a
vault that also holds personal notes. Nothing personal may come back."""

from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys

import pytest
from conftest import approve

from erudition import refusals

TODAY = dt.date.today()
D0 = TODAY.isoformat()
D1 = (TODAY - dt.timedelta(days=1)).isoformat()
D2 = (TODAY - dt.timedelta(days=2)).isoformat()

MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[access]
schema = 2

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[accounts.tundra]
grants = [{ zone = "professional/tundra", allow = ["read", "write", "log"] }, { zone = "shared/reference", allow = ["read"] }]
"""

INTERFACE = """\
[folders]
projects = "01-Projects"
areas = "02-Areas"
daily = "Daily/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:*"]
"""

REFUSE_AREAS = "Refused: tundra has no grant for this path."


def _project(text):
    return f"---\ntype: project\nstatus: building\n---\n\n## Why\n{text}\n"


FILES = {
    "System/machines.toml": MANIFEST,
    "System/note-interface.toml": INTERFACE,
    "Templates/Daily.md": "---\ntype: daily\n---\n\n## Log\n",
    "Templates/Project.md": "---\ntype: project\n---\n\n## Why\n",
    "Memory/writing.md": "Write plainly.\n",
    "Memory/user_profile.md": "Fitness fan, private profile.\n",
    "01-Projects/Tundra/Tundra.md": _project("Agency work."),
    "01-Projects/Tundra/Amber/Amber.md": _project("Client app."),
    "01-Projects/Tundra/Amber-Rewrite/Amber-Rewrite.md": _project("Rewrite."),
    "01-Projects/Erudition/Erudition.md": _project("Personal project."),
    "02-Areas/Fitness/Fitness.md": "---\ntype: area\n---\n\n## Why\nFitness plan, running.\n",
    f"Daily/{D0}.md": (
        "---\ntype: daily\n---\n\n## Log\n- [[Tundra]] kickoff call (manual)\n"
        "- [[Fitness]] ran 5k (manual)\n\n## Log (pending)\n"
        "- [[Tundra]] drafted brief (auto:session) ^work1111\n"
        "- [[Fitness]] stretched (auto:session) ^home2222\n"
    ),
    f"Daily/{D1}.md": "---\ntype: daily\n---\n\n## Log\n- [[Amber]] fixed deploy (manual)\n",
    f"Daily/{D2}.md": "---\ntype: daily\n---\n\n## Log\n- [[Tundra]] old line (manual)\n",
}


@pytest.fixture
def vault(vault_path):
    for rel, text in FILES.items():
        path = vault_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    approve(vault_path)
    return vault_path


@pytest.fixture
def scoped_server(vault, reload_server):
    return reload_server(ERUDITION_SCOPE="tundra")


@pytest.fixture
def personal(vault, reload_server):
    return reload_server()


# --- read_note -------------------------------------------------------------


def test_read_note_in_scope(scoped_server):
    assert "Agency work." in scoped_server.read_note("01-Projects/Tundra/Tundra.md")
    assert "Write plainly." in scoped_server.read_note("Memory/writing.md")
    assert "## Why" in scoped_server.read_note("Templates/Project.md")


def test_read_note_outside_refuses_without_content(scoped_server):
    result = scoped_server.read_note("02-Areas/Fitness/Fitness.md")
    assert result == "Refused: tundra has no grant for this path."
    assert "Fitness plan" not in result
    assert "private" not in scoped_server.read_note("Memory/user_profile.md")


@pytest.mark.parametrize(
    "path", ["../outside.md", "01-Projects/Tundra/../../02-Areas/Fitness/Fitness.md", "/etc/passwd"]
)
def test_read_note_path_tricks_refuse(scoped_server, path):
    assert scoped_server.read_note(path).startswith("Refused: ")


BACKSLASH_TRICK = "01-Projects\\Tundra\\x/../02-Areas/Fitness/Fitness.md"


def test_read_note_backslash_path_never_opens_a_personal_note(scoped_server):
    assert "Fitness plan" not in scoped_server.read_note(BACKSLASH_TRICK)


def test_write_note_backslash_path_never_writes_a_personal_note(scoped_server, vault):
    scoped_server.write_note(BACKSLASH_TRICK, "overwritten\n", overwrite=True)
    assert "Fitness plan" in (vault / "02-Areas/Fitness/Fitness.md").read_text(encoding="utf-8")


def test_read_note_missing_and_existing_outside_refuse_alike(scoped_server):
    assert scoped_server.read_note("02-Areas/Nope/Nope.md") == "Refused: tundra has no grant for this path."


def test_read_note_through_a_link_to_areas_refuses(scoped_server, vault):
    link = vault / "01-Projects" / "Tundra" / "link"
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(vault / "02-Areas"), str(link))  # type: ignore[attr-defined]
        else:
            os.symlink(vault / "02-Areas", link, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"can't create a directory link here: {exc}")
    result = scoped_server.read_note("01-Projects/Tundra/link/Fitness/Fitness.md")
    assert result.startswith("Refused: ") and "Fitness plan" not in result


# --- list_notes ------------------------------------------------------------


def test_list_notes_root_lists_notes_and_shared_only(scoped_server):
    listed = scoped_server.list_notes("").splitlines()
    assert listed == [
        "01-Projects/Tundra/Amber/Amber.md",
        "01-Projects/Tundra/Amber-Rewrite/Amber-Rewrite.md",
        "01-Projects/Tundra/Tundra.md",
        "Memory/writing.md",
        "Templates/Daily.md",
        "Templates/Project.md",
    ]


def test_list_notes_of_an_ancestor_returns_scope_paths_under_it(scoped_server):
    listed = scoped_server.list_notes("01-Projects").splitlines()
    assert listed and all(p.startswith("01-Projects/Tundra/") for p in listed)


def test_list_notes_outside_refuses_identically_existing_or_not(scoped_server):
    assert scoped_server.list_notes("02-Areas") == REFUSE_AREAS
    assert scoped_server.list_notes("02-Nope") == "Refused: tundra has no grant for this path."


# --- search_notes ----------------------------------------------------------


@pytest.fixture
def no_slow_notice(scoped_server, monkeypatch):
    """A slow CI runner must not append the slow-search notice to text a test
    compares exactly."""
    monkeypatch.setattr(scoped_server, "_SLOW_SEARCH_THRESHOLD_SECONDS", 3600)


def test_search_hides_personal_hits(scoped_server, no_slow_notice):
    assert scoped_server.search_notes("Fitness") == "No matches for account 'tundra'."


def test_a_slow_search_keeps_the_exact_no_match_text(scoped_server, no_slow_notice, monkeypatch):
    import time

    real = scoped_server.search_index.search

    def slow(*args, **kwargs):
        time.sleep(0.5)
        return real(*args, **kwargs)

    monkeypatch.setattr(scoped_server.search_index, "search", slow)
    assert scoped_server.search_notes("Fitness") == "No matches for account 'tundra'."


def test_search_finds_scope_hits(scoped_server, monkeypatch):
    result = scoped_server.search_notes("Agency")
    assert "01-Projects/Tundra/Tundra.md" in result
    monkeypatch.setattr(scoped_server, "_SLOW_SEARCH_THRESHOLD_SECONDS", -1)
    assert "across 6 note(s)" in scoped_server.search_notes("Agency")


def test_search_folder_outside_refuses(scoped_server):
    assert scoped_server.search_notes("Fitness", folder="02-Areas") == REFUSE_AREAS


def test_search_fallback_scan_is_filtered(scoped_server, no_slow_notice, monkeypatch):
    def unavailable(*args, **kwargs):
        raise scoped_server.SearchIndexUnavailable("no fts5")

    monkeypatch.setattr(scoped_server.search_index, "search", unavailable)
    assert scoped_server.search_notes("fitness") == "No matches for account 'tundra'."
    assert "Tundra.md" in scoped_server.search_notes("agency")


def test_rebuild_index_reports_scoped_count(scoped_server):
    assert scoped_server.rebuild_search_index() == "Rebuilt search index: 6 note(s) for account 'tundra'."


# --- writes ----------------------------------------------------------------


def test_writes_inside_notes_work(scoped_server, vault):
    assert scoped_server.write_note("01-Projects/Tundra/new.md", "# New\n").startswith("Written:")
    assert scoped_server.append_to_note("00-Inbox/Tundra/cap.md", "idea\n").startswith("Written:")
    result = scoped_server.str_replace_in_note("01-Projects/Tundra/Tundra.md", "Agency work.", "Agency.")
    assert result.startswith("Written:")


@pytest.mark.parametrize("path", ["Templates/x.md", "Memory/writing.md", "02-Areas/Fitness/Fitness.md", "Daily/x.md"])
def test_writes_outside_notes_refuse(scoped_server, vault, path):
    before = (vault / path).read_text(encoding="utf-8") if (vault / path).exists() else None
    expected = "Refused: tundra has no grant to write this path."
    assert scoped_server.write_note(path, "x\n", overwrite=True) == expected
    assert scoped_server.append_to_note(path, "x\n") == expected
    assert scoped_server.str_replace_in_note(path, "a", "b") == expected
    after = (vault / path).read_text(encoding="utf-8") if (vault / path).exists() else None
    assert before == after


def test_memory_tools_refuse(scoped_server, vault):
    expected = "Refused: tundra has no grant for memory tools."
    assert scoped_server.list_memory_types() == expected
    assert scoped_server.save_memory("feedback", "x", "y", "z (stated 2026-01-01)") == expected
    assert scoped_server.sync_memory() == expected
    logged = [(e["action"], e["surface"]) for e in refusals.read(vault) if e["action"] == "memory"]
    assert logged == [("memory", "list_memory_types"), ("memory", "save_memory"), ("memory", "sync_memory")]


# --- Log -------------------------------------------------------------------


def test_append_log_line_scope_projects_only(scoped_server, vault):
    assert scoped_server.append_log_line("Fitness", "ran") == "Refused: tundra has no grant to log to this project."
    assert scoped_server.append_log_line("Erudition", "x") == "Refused: tundra has no grant to log to this project."
    assert scoped_server.append_log_line("NoSuchProject", "x") == "Refused: tundra has no grant to log to this project."
    assert scoped_server.append_log_line("Amber", "shipped").startswith("Logged to ")
    assert scoped_server.append_log_line("Tundra", "billed").startswith("Logged to ")
    text = (vault / f"Daily/{D0}.md").read_text(encoding="utf-8")
    assert "- [[Amber]] shipped (manual, tundra)" in text and "- [[Tundra]] billed (manual, tundra)" in text


def test_list_pending_hides_personal_lines(scoped_server):
    result = scoped_server.list_pending()
    assert "work1111" in result and "home2222" not in result and "stretched" not in result
    assert "couldn't be read" not in result


def test_list_pending_warning_names_no_personal_daily(scoped_server, vault):
    (vault / f"Daily/{D1}.md").write_bytes(b"## Log (pending)\n- caf\xe9\n")
    result = scoped_server.list_pending()
    assert "work1111" in result
    assert D1 not in result and "Daily/" not in result.replace(f"Daily/{D0}.md", "")
    assert "1 Daily note couldn't be read" in result


def test_resolve_pending_all_leaves_personal_lines(scoped_server, vault):
    assert scoped_server.resolve_pending(approve=["all"]) == "Approved 1: work1111"
    text = (vault / f"Daily/{D0}.md").read_text(encoding="utf-8")
    assert "^home2222" in text.split("## Log (pending)")[1]
    assert scoped_server.resolve_pending(approve=["all"]) == "Nothing to resolve for account 'tundra'."


def test_resolve_pending_personal_and_unknown_ids_refuse_alike(scoped_server, vault):
    assert scoped_server.resolve_pending(approve=["home2222"]) == "Refused: id home2222 not found."
    assert scoped_server.resolve_pending(approve=["zzzz"]) == "Refused: id zzzz not found."
    assert scoped_server.resolve_pending(discard=["home2222"]) == "Refused: id home2222 not found."
    assert scoped_server.resolve_pending(edits={"home2222": "moved"}) == "Refused: id home2222 not found."
    assert "^home2222" in (vault / f"Daily/{D0}.md").read_text(encoding="utf-8")


def test_resolve_pending_mixed_ids_proceed_individually(scoped_server):
    result = scoped_server.resolve_pending(approve=["home2222", "work1111"])
    assert result.splitlines() == [
        "Refused: id home2222 not found.",
        "Approved 1: work1111",
    ]


def test_resolve_pending_edit_to_a_personal_project_refuses(scoped_server, vault):
    result = scoped_server.resolve_pending(edits={"work1111": "[[Fitness]] moved"})
    assert result == "Refused: tundra has no grant to log to this project."
    assert "^work1111" in (vault / f"Daily/{D0}.md").read_text(encoding="utf-8").split("## Log (pending)")[1]


def test_recent_log_scope_lines_only(scoped_server):
    result = scoped_server.recent_log()
    assert "kickoff call" in result and "fixed deploy" in result
    assert "ran 5k" not in result and "Fitness" not in result
    assert result.index("kickoff call") < result.index("fixed deploy")


def test_recent_log_counts_calendar_days(scoped_server):
    result = scoped_server.recent_log(days=1)
    assert "kickoff call" in result and "fixed deploy" in result and "old line" not in result


def test_recent_log_named_project(scoped_server):
    assert "fixed deploy" in scoped_server.recent_log(project="Amber")
    assert "kickoff" not in scoped_server.recent_log(project="Amber")
    assert scoped_server.recent_log(project="Fitness") == "Refused: tundra has no grant to log to this project."


def test_recent_log_personal_mode_sees_everything(personal, vault):
    three_days_ago = (TODAY - dt.timedelta(days=3)).isoformat()
    (vault / f"Daily/{three_days_ago}.md").write_text("---\ntype: daily\n---\n\n## Notes\nno log\n", encoding="utf-8")
    result = personal.recent_log()
    assert "ran 5k" in result and "kickoff call" in result
    assert result.splitlines() == [
        f"{D0} - [[Fitness]] ran 5k (manual)",
        f"{D0} - [[Tundra]] kickoff call (manual)",
        f"{D1} - [[Amber]] fixed deploy (manual)",
        f"{D2} - [[Tundra]] old line (manual)",
    ]
    assert "ran 5k" in personal.recent_log(project="Fitness")
    assert "ran 5k" in personal.recent_log(project=" Fitness ")
    assert personal.recent_log(project="Erudition") == "No Log lines in the last 14 day(s)."


def test_scope_info(scoped_server, personal):
    assert personal.scope_info() == "personal (full vault)"


def test_scope_info_scoped(scoped_server):
    info = scoped_server.scope_info()
    assert info.splitlines() == [
        "Account: tundra",
        "Zones: professional/tundra (read, write, log); shared/reference (read)",
        "Deny entries: 0",
        "Projects: Amber, Amber-Rewrite, Tundra",
    ]


# --- lock gone mid-session ----------------------------------------------------


def test_a_broken_manifest_mid_session_changes_nothing_for_tundra(scoped_server, vault):
    (vault / "System/machines.toml").write_text("[scopes\n", encoding="utf-8")
    assert "Agency work." in scoped_server.read_note("01-Projects/Tundra/Tundra.md")


def test_lock_deleted_mid_session_fails_closed(scoped_server, vault):
    assert "Agency work." in scoped_server.read_note("01-Projects/Tundra/Tundra.md")
    (vault / "System/access.lock").unlink()
    refusal = "Refused: access not approved for this account: ask the user."
    assert scoped_server.read_note("01-Projects/Tundra/Tundra.md") == refusal
    assert scoped_server.list_notes("") == refusal
    assert scoped_server.search_notes("Agency") == refusal
    assert scoped_server.write_note("01-Projects/Tundra/x.md", "x\n") == refusal
    assert scoped_server.append_log_line("Tundra", "x") == refusal
    assert scoped_server.list_pending() == refusal
    assert scoped_server.recent_log() == refusal
    assert scoped_server.scope_info() == refusal
    assert scoped_server.rebuild_search_index() == refusal


def test_broken_manifest_personal_mode_still_reads(personal, vault):
    (vault / "System/machines.toml").write_text("[scopes\n", encoding="utf-8")
    assert "Fitness plan" in personal.read_note("02-Areas/Fitness/Fitness.md")
    assert "⚠️" in personal.append_log_line("Erudition", "x")


# --- startup ---------------------------------------------------------------


def test_unknown_scope_refuses_to_start(vault, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ERUDITION_", "CLAUDE_CONFIG_DIR"))}
    env.update(ERUDITION_VAULT_PATH=str(vault), ERUDITION_SCOPE="nope", HOME=str(home), USERPROFILE=str(home))
    proc = subprocess.run(
        [sys.executable, "-m", "erudition"], env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL
    )
    assert proc.returncode != 0
    assert "tundra" in proc.stderr and "nope" in proc.stderr


# --- v6: zones, grants and the refusal log (ticket 03) ---------------------------

V6_MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[access]
schema = 2

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [
  { zone = "professional/tundra", allow = ["read", "write", "log"] },
  { zone = "shared/reference", allow = ["read"] },
  { zone = "shared/kestrel", allow = ["read", "write", "log"] },
]
deny = ["01-Projects/Tundra/Secret"]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]

[zones."shared/kestrel"]
notes = ["01-Projects/Kestrel"]
"""


@pytest.fixture
def v6_server(vault_path, reload_server):
    files = dict(FILES)
    files["System/machines.toml"] = V6_MANIFEST
    files["01-Projects/Kestrel/Kestrel.md"] = _project("Japanese study app.")
    files["01-Projects/Tundra/Secret/plan.md"] = "secret plan\n"
    for rel, text in files.items():
        path = vault_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    approve(vault_path)
    return reload_server(ERUDITION_SCOPE="tundra")


def _refusals(vault):
    from erudition import refusals

    return refusals.read(vault)


def test_v6_write_to_shared_reference_is_refused_with_the_write_text(v6_server, vault_path):
    assert v6_server.str_replace_in_note("Memory/writing.md", "plainly", "loudly") == (
        "Refused: tundra has no grant to write this path."
    )
    assert "plainly" in (vault_path / "Memory/writing.md").read_text(encoding="utf-8")


def test_v6_refusals_never_tell_whether_a_path_exists(v6_server):
    texts = {
        v6_server.read_note("Memory/user_profile.md"),
        v6_server.read_note("Memory/no_such_note.md"),
        v6_server.read_note("01-Projects/Tundra/Secret/plan.md"),
        v6_server.read_note(".erudition/search.db"),
    }
    assert texts == {"Refused: tundra has no grant for this path."}


def test_v6_granted_shared_zone_is_writable_and_loggable(v6_server, vault_path):
    assert v6_server.str_replace_in_note("01-Projects/Kestrel/Kestrel.md", "Japanese", "Kanji").startswith("Written:")
    assert v6_server.append_log_line("Kestrel", "added decks").startswith("Logged to ")
    assert "[[Kestrel]] added decks" in (vault_path / f"Daily/{D0}.md").read_text(encoding="utf-8")


def test_v6_list_notes_shows_only_granted_projects(v6_server):
    listed = v6_server.list_notes("01-Projects").splitlines()
    assert listed and all(p.startswith(("01-Projects/Tundra/", "01-Projects/Kestrel/")) for p in listed)
    assert "01-Projects/Kestrel/Kestrel.md" in listed and "01-Projects/Tundra/Secret/plan.md" not in listed


def test_v6_scope_info_counts_deny_entries_without_paths(v6_server):
    info = v6_server.scope_info()
    assert "Deny entries: 1" in info and "Secret" not in info
    assert "shared/kestrel (read, write, log)" in info


def test_v6_each_refusal_is_logged_with_its_full_rule(v6_server, vault_path):
    v6_server.read_note("Memory/user_profile.md")
    v6_server.write_note("Memory/writing.md", "x\n", overwrite=True)
    v6_server.append_log_line("Fitness", "ran")
    v6_server.read_note("01-Projects/Tundra/Secret/plan.md")
    entries = _refusals(vault_path)
    assert [(e["action"], e["path"], e["zone"], e["rule"], e["surface"]) for e in entries] == [
        ("read", "Memory/user_profile.md", "personal", "no grant on personal", "read_note"),
        ("write", "Memory/writing.md", "shared/reference", "no write grant on shared/reference", "write_note"),
        ("log", "[[Fitness]]", None, "no single project note named 'Fitness'", "append_log_line"),
        ("read", "01-Projects/Tundra/Secret/plan.md", "professional/tundra",
         "deny 01-Projects/Tundra/Secret", "read_note"),
    ]
    assert all(e["account"] == "tundra" and e["ts"].endswith("Z") for e in entries)


def test_v6_lock_deleted_between_calls_refuses_and_logs_the_lock_rule(v6_server, vault_path):
    assert "Agency work." in v6_server.read_note("01-Projects/Tundra/Tundra.md")
    (vault_path / "System/access.lock").unlink()
    assert v6_server.read_note("01-Projects/Tundra/Tundra.md") == (
        "Refused: access not approved for this account: ask the user."
    )
    assert _refusals(vault_path)[-1]["rule"] == "lock: missing"


def test_v6_widening_the_live_manifest_changes_nothing_until_approved(v6_server, vault_path):
    manifest = vault_path / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        '{ zone = "shared/reference", allow = ["read"] }', '{ zone = "shared/reference", allow = ["read", "write"] }'
    ), encoding="utf-8")
    assert v6_server.write_note("Memory/writing.md", "x\n", overwrite=True) == (
        "Refused: tundra has no grant to write this path."
    )


def test_personal_mode_logs_no_refusals(personal, vault):
    personal.read_note("Memory/user_profile.md")
    personal.list_notes("02-Areas")
    assert _refusals(vault) == []


def test_v6_unknown_and_ungranted_projects_refuse_alike(v6_server):
    assert v6_server.append_log_line("Fitness", "ran") == v6_server.append_log_line("NoSuchProject", "ran") == (
        "Refused: tundra has no grant to log to this project."
    )


def test_v6_a_log_line_in_any_case_is_visible_to_its_writer(v6_server, vault_path):
    assert v6_server.append_log_line("kestrel", "added decks").startswith("Logged to ")
    assert "[[Kestrel]] added decks" in (vault_path / f"Daily/{D0}.md").read_text(encoding="utf-8")
    assert "added decks" in v6_server.recent_log("kestrel")


def test_v6_an_unknown_pending_id_is_logged(v6_server, vault_path):
    assert v6_server.resolve_pending("deadbeef", "approve").startswith("Refused:")
    assert _refusals(vault_path)[-1]["surface"] == "resolve_pending"


# --- review policy (0.18.2) ------------------------------------------------

AMBER = "01-Projects/Tundra/Amber/Amber.md"


def _front(vault, extra: str) -> str:
    path = vault / AMBER
    path.write_text(path.read_text(encoding="utf-8").replace("status: building\n", f"status: building\n{extra}"),
                    encoding="utf-8")
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize(("start", "old", "new"), [
    ("", "status: building\n", "status: building\nreview: none\n"),
    ("review: required\n", "review: required\n", "review: none\n"),
    ("review: required\n", "review: required\n", "review: NONE\n"),
    ("review: required\n", "review: required\n", ""),
    ("review: required\n", "review: required\n", "review:\n"),
])
def test_a_work_account_cannot_loosen_a_projects_review(scoped_server, vault, start, old, new):
    before = _front(vault, start)
    result = scoped_server.str_replace_in_note(AMBER, old, new)
    assert result.startswith("Refused:") and "review" in result, result
    assert (vault / AMBER).read_text(encoding="utf-8") == before
    loosened = before.replace(old, new, 1)
    assert scoped_server.write_note(AMBER, loosened, overwrite=True).startswith("Refused:")
    assert (vault / AMBER).read_text(encoding="utf-8") == before


def test_a_work_account_cannot_create_a_project_that_needs_no_review(scoped_server, vault):
    text = "---\ntype: project\nreview: none\n---\n\n## Why\nx\n"
    assert scoped_server.write_note("01-Projects/Tundra/New/New.md", text).startswith("Refused:")
    assert not (vault / "01-Projects/Tundra/New/New.md").exists()


def test_a_work_account_may_require_review_and_edit_around_it(scoped_server, vault):
    _front(vault, "review: none\n")
    assert scoped_server.str_replace_in_note(AMBER, "review: none\n", "review: required\n").startswith("Written:")
    assert scoped_server.str_replace_in_note(AMBER, "Client app.", "Client app, v2.").startswith("Written:")
    assert "review: required" in (vault / AMBER).read_text(encoding="utf-8")


def test_the_personal_account_may_set_review_none(personal, vault):
    _front(vault, "review: required\n")
    assert personal.str_replace_in_note(AMBER, "review: required\n", "review: none\n").startswith("Written:")
