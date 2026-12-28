"""Throwaway (v23/06, check 2): one that fails beside another copy of itself, one that always fails, one that is sound."""

import time
from pathlib import Path

PLACE = Path(__file__).with_name("taken-by-the-trial")


def test_leaves_a_file_at_a_fixed_place_while_it_runs():
    PLACE.touch(exist_ok=False)
    time.sleep(2)
    PLACE.unlink()


def test_always_fails():
    assert sorted([3, 1, 2]) == [3, 2, 1]


def test_is_sound():
    assert sorted([3, 1, 2]) == [1, 2, 3]
