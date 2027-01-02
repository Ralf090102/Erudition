"""Drafts and the digest: how one is made, renewed, approved, edited and discarded, by whom and after what."""

from __future__ import annotations

from moments import SYSTEMS, Known, Operation, tool
from operations.worlds import DAILY_OF_SESSION, DRAFT, WITH_A_DRAFT, goes_on

VERDICTS = {"vault/.erudition/verdicts.jsonl": "a missing verdict is one of the numbers in `digest --stats`, and no note depends on it (v26, D24)"}

OPERATIONS = [
    Operation("discard a draft", WITH_A_DRAFT, tool("resolve_pending", discard=[DRAFT]), done=(r"[Dd]iscarded 1",), unsure=(r"No pending line",),
              touches=(f"vault/{DAILY_OF_SESSION}",), then=goes_on, apart=VERDICTS),
    Operation("approve a draft", WITH_A_DRAFT, tool("resolve_pending", approve=[DRAFT]), done=(r"[Aa]pproved 1",), unsure=(r"No pending line",),
              touches=(f"vault/{DAILY_OF_SESSION}",), then=goes_on, apart=VERDICTS),
]
COMES_BACK = "ticket 05: the note has the decision and the digest's state hasn't, so the next digest of that session drafts it again"
_TEMP = "vault/.erudition/.write-*.erudition.tmp"
_BEFORE_THE_STATE = (f"remove {_TEMP}#1", "open vault/.erudition/state.lock#1", f"open {_TEMP}#2", "rename to vault/.erudition/digest-state.json#1")
_RIGHTS = f"chmod {_TEMP}#2"
"""Only where a file has rights to keep."""
_IS_BACK = {f"vault/{DAILY_OF_SESSION}": r"^\+ - \[\[Garden\]\] Dug the bed and the pond ", "vault/.erudition/digest-state.json": r'^(- +"status": "discarded"|\+ +"status": "pending"),?$'}
KNOWN: list[Known] = [
    Known("discard a draft", way, "R4", event, file, COMES_BACK, ("Linux", "macOS") if event == _RIGHTS else SYSTEMS, line=line)
    for way, events in (("killed", (*_BEFORE_THE_STATE, _RIGHTS)), ("moved", (*_BEFORE_THE_STATE, _RIGHTS)),
                        ("held", ("read vault/.erudition/digest-state.json#1", *_BEFORE_THE_STATE[3:])), ("full", _BEFORE_THE_STATE[1:3]))
    for event in events for file, line in _IS_BACK.items()
]
NOT_PLAYED: dict[str, str] = dict.fromkeys((
    "digest.py _run_lock",
    "gitsource.py store_counted",
    "summarise.py work_dir",
), "ticket 05 plays it")
