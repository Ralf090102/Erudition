"""The refusal log (v6 ticket 03): .erudition/access-refusals.jsonl."""

from __future__ import annotations

import json

from erudition import refusals


def _record(vault, n: int, path: str = "x.md") -> None:
    refusals.record(vault, account="tuncarp", action="read", path=f"{path}{n}", zone="personal",
                    rule="no grant on personal", surface="read_note")


def test_one_json_line_per_refusal(tmp_path):
    _record(tmp_path, 1)
    _record(tmp_path, 2)
    lines = (tmp_path / refusals.LOG_PATH).read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["path"] for line in lines] == ["x.md1", "x.md2"]
    assert set(json.loads(lines[0])) == {"ts", "account", "action", "path", "zone", "rule", "surface"}


def test_past_the_cap_the_newest_half_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(refusals, "CAP_BYTES", 2_000)
    for n in range(60):
        _record(tmp_path, n, path="p" * 20)
    target = tmp_path / refusals.LOG_PATH
    assert target.stat().st_size <= 2_000
    kept = [e["path"] for e in refusals.read(tmp_path)]
    assert kept[-1] == "p" * 20 + "59"
    assert kept == sorted(kept, key=lambda p: int(p[20:]))
    assert len(kept) < 60 and int(kept[0][20:]) > 0


def test_one_megabyte_default_cap():
    assert refusals.CAP_BYTES == 1_000_000


def test_a_write_failure_never_raises(tmp_path, capsys):
    (tmp_path / ".erudition").write_text("not a folder", encoding="utf-8")
    _record(tmp_path, 1)
    assert "refusal not logged" in capsys.readouterr().err


def test_unreadable_lines_are_skipped(tmp_path):
    _record(tmp_path, 1)
    with (tmp_path / refusals.LOG_PATH).open("a", encoding="utf-8") as f:
        f.write("{torn\n")
    _record(tmp_path, 2)
    assert [e["path"] for e in refusals.read(tmp_path)] == ["x.md1", "x.md2"]
