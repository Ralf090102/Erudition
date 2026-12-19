"""The context bar's five colours stay apart for colour-blind eyes (v17/02):
scripts/palette_check.py is the check, run here so CI holds it."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "palette_check.py"


def test_the_bar_colours_stay_apart_under_each_kind_of_colour_blindness():
    run = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    for kind in ("protanopia", "deuteranopia", "tritanopia"):
        assert run.stdout.count(kind) == 4, kind


def test_two_bar_colours_alike_are_a_miss():
    """The check can fail: the same grey twice is caught."""
    run = subprocess.run([sys.executable, str(SCRIPT), "--colours", "#ededf0,#e3a548,#77777f,#78787f,#86cfa4"],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 1 and "miss" in run.stdout
