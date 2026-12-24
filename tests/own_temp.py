"""Whether a path lies in this run's own temp folder. A test that installs,
deletes or writes to a home folder says so of each place first, so that it
never touches the machine it runs on. The folder's name says nothing: CI on
Windows gives it another one than pytest does by itself."""

from __future__ import annotations

import os
from pathlib import Path

base: Path | None = None
"""`tmp_path_factory.getbasetemp()`; `conftest.py` sets it."""


def holds(*paths: str | os.PathLike[str]) -> bool:
    assert base is not None
    return all(Path(path).is_relative_to(base) for path in paths)
