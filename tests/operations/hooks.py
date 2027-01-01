"""The hooks, and what a Stop does with the vault's repo and its remote."""

from __future__ import annotations

from moments import Known, Operation, Stage, next_stop
from operations.worlds import SYNCED


def _is_at_the_remote(stage: Stage) -> bool:
    return "Water the quince" in stage.git("show", "main:01-Projects/Garden/Garden.md", at="remote.git")


OPERATIONS = [
    Operation("a Stop with a remote", SYNCED, next_stop(SYNCED), done=(), unsure=(r"^\{",), again=False, is_there=_is_at_the_remote),
]
LEFT_LOCK = "ticket 06: git's index.lock stays when git is ended, and each later sync fails (D22)"
VIEWS_TEMP = "ticket 04: a view's temp file beside it, which lint takes for a note until the next Stop"
KNOWN: list[Known] = [
    *(Known("a Stop with a remote", "killed", rule, "start git *", LEFT_LOCK, always=False) for rule in ("R4", "R5")),
    *(Known("a Stop with a remote", way, "R4", "rename to vault/Dashboard.md#1", VIEWS_TEMP, always=False, file="vault/.erudition/lint.json")
      for way in ("killed", "moved", "held")),
    Known("a Stop with a remote", "full", "R4", "open vault/*", VIEWS_TEMP, always=False, file="vault/.erudition/lint.json"),
]
NOT_PLAYED: dict[str, str] = {}
