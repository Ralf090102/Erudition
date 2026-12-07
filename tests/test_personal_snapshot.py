"""Personal mode is unchanged (v5): every tool's output on a fixed vault
matches the snapshot generated from the 0.5.4 release by
`scripts/make_snapshot.py`."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "tests" / "fixtures" / "personal_snapshot"


def test_personal_mode_matches_the_0_5_4_snapshot(tmp_path):
    out = tmp_path / "snap"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ERUDITION_")}
    env.pop("PYTHONPATH", None)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "make_snapshot.py"), str(out)],
        env=env, check=True, capture_output=True, text=True, timeout=120,
    )
    expected = sorted(p.name for p in SNAPSHOT.glob("*.txt"))
    assert sorted(p.name for p in out.glob("*.txt")) == expected
    for name in expected:
        want = (SNAPSHOT / name).read_text(encoding="utf-8")
        got = (out / name).read_text(encoding="utf-8")
        assert got == want, name
