"""Whether a path lies in this run's own temp folder. A test that installs,
deletes or writes to a home folder says so of each place first, so that it
never touches the machine it runs on. The folder's name says nothing: CI on
Windows gives it another one than pytest does by itself."""

from __future__ import annotations

import os
from pathlib import Path

BASE = "OWN_TEMP_BASE"
"""Where `conftest.py` leaves `tmp_path_factory.getbasetemp()`: in the
environment, so that a process a test starts can ask too."""


def holds(*paths: str | os.PathLike[str]) -> bool:
    return all(Path(path).is_relative_to(os.environ[BASE]) for path in paths)
