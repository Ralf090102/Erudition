"""Throwaway (v23/05, check 11): a machine that stops once. Never merged."""

import tempfile
from pathlib import Path

import pytest


@pytest.mark.speed
def test_misses_once(within):
    place = Path(tempfile.gettempdir()) / "erudition-stopped-once"
    is_first = not place.exists()
    place.touch()
    within(2.0 if is_first else 0.1, 1.0, "a machine that stops once")
