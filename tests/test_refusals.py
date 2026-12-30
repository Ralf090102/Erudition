"""The refusal log (v6 ticket 03): .erudition/access-refusals.jsonl."""

from __future__ import annotations

import json

from erudition import refusals


def _record(vault, n: int, path: str = "x.md") -> None:
    refusals.record(vault, account="tundra", action="read", path=f"{path}{n}", zone="personal",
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


def test_a_vault_that_is_gone_is_told_without_its_path(tmp_path, capsys):
    """The line may reach another account."""
    _record(tmp_path / "gone-vault", 1)
    said = capsys.readouterr().err
    assert "isn't at its place" in said and "gone-vault" not in said and not (tmp_path / "gone-vault").exists()


def test_unreadable_lines_are_skipped(tmp_path):
    _record(tmp_path, 1)
    with (tmp_path / refusals.LOG_PATH).open("a", encoding="utf-8") as f:
        f.write("{torn\n" + "[" * 200_000 + "\n[1]\n")
    _record(tmp_path, 2)
    assert [e["path"] for e in refusals.read(tmp_path)] == ["x.md1", "x.md2"]
    with (tmp_path / refusals.LOG_PATH).open("a", encoding="utf-8") as f:
        f.write(json.dumps({"account": "tundra", "ts": "yesterday", "rule": "no grant on personal"}) + "\n")
    assert refusals.summary(tmp_path, "tundra")[0] == 2


def test_a_lone_surrogate_in_the_path_is_still_logged(tmp_path):
    refusals.record(tmp_path, account="tundra", action="read", path="02-Areas/\ud800x.md", zone="personal",
                    rule="no grant on personal", surface="read_note")
    assert [e["account"] for e in refusals.read(tmp_path)] == ["tundra"]


def test_a_huge_path_never_empties_the_log(tmp_path):
    _record(tmp_path, 1)
    for n in range(2):
        refusals.record(tmp_path, account="tundra", action="read", path="p" * 600_000 + str(n), zone=None,
                        rule="r" * 600_000, surface="read_note")
    entries = refusals.read(tmp_path)
    assert entries and entries[-1]["path"].startswith("p")
    assert len(entries[-1]["path"]) <= refusals.FIELD_CAP and len(entries[-1]["rule"]) <= refusals.FIELD_CAP


def test_a_torn_last_line_loses_only_itself(tmp_path):
    _record(tmp_path, 1)
    with (tmp_path / refusals.LOG_PATH).open("a", encoding="utf-8") as f:
        f.write('{"torn": ')
    _record(tmp_path, 2)
    assert [e["path"] for e in refusals.read(tmp_path)] == ["x.md1", "x.md2"]
