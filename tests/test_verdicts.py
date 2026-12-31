"""v9/03: `resolve_pending` keeps each draft with its verdict in
`.erudition/verdicts.jsonl`, and `erudition digest --stats` reads them back."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys

import pytest

from erudition import digest, pending
from test_doctor_json import scoped  # noqa: F401  (a fixture)
from test_pending import DAILY, MERGED, TODAY, _manifest, _write, daily, draft, interface, vault  # noqa: F401

LINE = "- [[Alpha]] Fixed login → tests pass (auto:session@win) ^aaaaaaaaaaaa"


def records(vault):
    path = vault / ".erudition" / "verdicts.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def _one(vault, interface, **resolve):
    pending.add_pending(vault, interface, draft())
    report = pending.resolve_pending(vault, interface, today=TODAY, **resolve)
    return report, records(vault)


def test_an_approve_records_the_draft_and_the_line_it_became(vault, interface):
    _, recs = _one(vault, interface, approve=["aaaaaaaaaaaa"])

    assert len(recs) == 1
    rec = recs[0]
    assert {k: rec[k] for k in ("id", "project", "draft", "final", "verdict", "date")} == {
        "id": "aaaaaaaaaaaa", "project": "Alpha", "draft": LINE, "final": LINE, "verdict": "approved", "date": "2026-12-05",
    }
    assert dt.datetime.fromisoformat(rec["resolved_at"])


def test_an_edit_records_edited_with_the_new_line(vault, interface):
    _, recs = _one(vault, interface, edits={"aaaaaaaaaaaa": "Fixed the login form → all tests pass"})

    assert [(r["verdict"], r["draft"], r["final"]) for r in recs] == [
        ("edited", LINE, "- [[Alpha]] Fixed the login form → all tests pass (auto:session@win) ^aaaaaaaaaaaa"),
    ]


def test_a_discard_records_no_final_line(vault, interface):
    _, recs = _one(vault, interface, discard=["aaaaaaaaaaaa"])

    assert [(r["verdict"], r["draft"], r["final"]) for r in recs] == [("discarded", LINE, None)]


def test_an_edit_identical_to_the_draft_is_an_approve(vault, interface):
    _, recs = _one(vault, interface, edits={"aaaaaaaaaaaa": "Fixed login → tests pass"})

    assert [r["verdict"] for r in recs] == ["approved"]


def test_a_scoped_approve_with_unchanged_text_is_an_approve(vault, interface):
    _, recs = _one(vault, interface, edits={"aaaaaaaaaaaa": "Fixed login → tests pass"}, account="acme")

    assert [r["verdict"] for r in recs] == ["approved"]
    assert recs[0]["final"].endswith("(auto:session@win, acme) ^aaaaaaaaaaaa")


def test_merged_copies_leave_one_record_and_a_reappearing_id_adds_none(vault, interface):
    _write(vault, DAILY, MERGED)
    pending.resolve_pending(vault, interface, discard=["aaaaaaaaaaaa"], today=TODAY)
    assert [r["id"] for r in records(vault)] == ["aaaaaaaaaaaa"]

    text = daily(vault).replace("## Log (pending)\n", "## Log (pending)\n- [[Alpha]] again (auto:session@win) ^aaaaaaaaaaaa\n")
    _write(vault, DAILY, text)
    report = pending.resolve_pending(vault, interface, approve=["aaaaaaaaaaaa"], today=TODAY)

    assert report.approved == ["aaaaaaaaaaaa"]
    assert [r["verdict"] for r in records(vault)] == ["discarded"]


def test_unknown_ids_leave_no_record(vault, interface):
    pending.resolve_pending(vault, interface, approve=["ffffffffffff"], today=TODAY)

    assert records(vault) == []


def test_a_record_that_cant_be_written_leaves_the_resolve_done(vault, interface):
    (vault / ".erudition" / "verdicts.jsonl").mkdir(parents=True)

    report, _ = _one(vault, interface, approve=["aaaaaaaaaaaa"])

    assert report.approved == ["aaaaaaaaaaaa"]
    assert pending.list_pending(vault, interface, today=TODAY) == ([], [])
    assert "⚠️ Verdict not recorded for aaaaaaaaaaaa" in report.message()


# --- erudition digest --stats -------------------------------------------------

NOW = dt.datetime.now(dt.timezone.utc)


def _rec(project, verdict, days_ago=1, id="x"):
    when = (NOW - dt.timedelta(days=days_ago)).isoformat()
    return json.dumps({"id": id, "project": project, "draft": "d", "final": None if verdict == "discarded" else "f",
                       "verdict": verdict, "date": when[:10], "resolved_at": when})


@pytest.fixture
def stats(vault, monkeypatch, capsys):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("ERU_AUTOMATION", raising=False)

    def run(lines, *args):
        if lines is not None:
            _write(vault, ".erudition/verdicts.jsonl", "".join(line + "\n" for line in lines))
        code = digest.run(["--stats", *args])
        return code, capsys.readouterr().out

    return run


def test_stats_counts_rates_and_projects(stats):
    code, out = stats([
        _rec("Alpha", "approved"), _rec("Alpha", "edited"), _rec("Alpha", "discarded"), _rec("Beta", "approved"),
        _rec("Beta", "discarded", days_ago=40),
    ])

    assert code == 0
    assert out == (
        "verdicts, last 30 days: 4 (2 approved, 1 edited, 1 discarded)\n"
        "discard rate 25%, edit rate 25%\n"
        "- Alpha: 3 (1 approved, 1 edited, 1 discarded)\n"
        "- Beta: 1 (1 approved, 0 edited, 0 discarded)\n"
    )


def test_stats_days_window(stats):
    _, out = stats([_rec("Alpha", "approved", days_ago=0), _rec("Alpha", "discarded", days_ago=3)], "--days", "1")

    assert out.splitlines()[0] == "verdicts, last 1 days: 1 (1 approved, 0 edited, 0 discarded)"


def test_stats_with_no_file(stats, vault, monkeypatch):
    assert stats(None) == (0, "no verdicts recorded yet\n")
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault / "missing"))
    code, out = stats(None)
    assert code == 1 and out.startswith("⚠️ digest: Configured vault path does not exist")


def test_stats_skips_and_reports_unreadable_lines(stats):
    _, out = stats([_rec("Alpha", "approved"), "{not json", '{"verdict": "approved"}', "[" * 200_000])

    assert out.splitlines()[0] == "verdicts, last 30 days: 1 (1 approved, 0 edited, 0 discarded)"
    assert out.splitlines()[-1] == "skipped 3 unreadable lines"


def test_stats_run_with_automation_off(stats, vault):
    """The fixture vault has no `[automation]` table, so a digest run would stop at its gate."""
    _manifest(vault)
    assert stats([_rec("Alpha", "approved")])[0] == 0


def test_stats_refuses_a_work_account(scoped):  # noqa: F811
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    env.update(HOME=str(scoped["home"]), USERPROFILE=str(scoped["home"]), CLAUDE_CONFIG_DIR=str(scoped["config"]),
               ERUDITION_VAULT_PATH=str(scoped["vault"]))
    result = subprocess.run([sys.executable, "-m", "erudition", "digest", "--stats"], capture_output=True, text=True,
                            encoding="utf-8", env=env, timeout=120)

    assert result.returncode == 1
    assert result.stdout == "Refused: only the personal account can run erudition digest --stats (this is acme).\n"


# --- v9 bug sweep (PR #86) ------------------------------------------------------------

def test_a_torn_last_line_doesnt_swallow_the_next_record(vault, interface):
    _write(vault, ".erudition/verdicts.jsonl", '{"id": "torn", "proj')

    pending.add_pending(vault, interface, draft())
    pending.resolve_pending(vault, interface, approve=["aaaaaaaaaaaa"], today=TODAY)

    text = (vault / ".erudition" / "verdicts.jsonl").read_text(encoding="utf-8")
    assert json.loads(text.splitlines()[-1])["id"] == "aaaaaaaaaaaa"


def test_a_record_with_a_wrong_field_type_is_unreadable_not_a_crash(stats):
    bad = json.loads(_rec("Alpha", "approved"))
    bad["project"] = None
    code, out = stats([_rec("Beta", "approved"), json.dumps(bad)])

    assert code == 0
    assert out.splitlines()[-1] == "skipped 1 unreadable lines"
    undated = {**json.loads(_rec("Alpha", "approved")), "resolved_at": "nope"}
    assert stats([_rec("Beta", "approved"), json.dumps(undated)]) == (
        0, "verdicts, last 30 days: 1 (1 approved, 0 edited, 0 discarded)\ndiscard rate 0%, edit rate 0%\n"
           "- Beta: 1 (1 approved, 0 edited, 0 discarded)\nskipped 1 unreadable lines\n")
