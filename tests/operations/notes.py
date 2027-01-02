"""Notes, Log lines, memories, captures, objectives, pins and rendered views."""

from __future__ import annotations

from moments import Known, Operation, tool
from operations.worlds import DAILY, NOTEBOOK

OPERATIONS = [
    Operation("append a Log line", NOTEBOOK, tool("append_log_line", project="Garden", what="Pruned the apple tree", outcome="it has light"),
              done=(r"^Logged",), unsure=(r"wasn't finished",), touches=(f"vault/{DAILY}",)),
    Operation("append a Log line with an id", NOTEBOOK,
              tool("append_log_line", project="Garden", what="Pruned the apple tree", outcome="it has light", id="0a1b2c3d"),
              done=(r"^Logged", r"^Already logged"), unsure=(r"wasn't finished",), touches=(f"vault/{DAILY}",)),
    Operation("write a note", NOTEBOOK, tool("write_note", path="01-Projects/Garden/Apples.md", content="# Apples\n\nThree sorts.\n"),
              done=(r"^Written",), unsure=(r"wasn't finished", r"already exists"), touches=("vault/01-Projects/Garden/Apples.md",)),
]
VIEWS_TEMP = "ticket 04: a view's temp file beside it, which lint takes for a note until the next Stop"
KNOWN: list[Known] = [
    *(Known("append a Log line", "killed", "R4", event, f"vault/{DAILY}", "ticket 04: an agent that got no answer logs it again, and it stands there twice",
            line=r"^\+ - \[\[Garden\]\] Pruned the apple tree ")
      for event in ("remove vault/.erudition/.write-*.erudition.tmp#1", "database vault/.erudition/search.db#1", "the end")),
    *(Known("a Stop with a remote", way, "R4", event, "vault/.erudition/lint.json", VIEWS_TEMP, line=r'^\+ +"Dashboard\.md\.tmp": ')
      for way, event in (("killed", "rename to vault/Dashboard.md#1"), ("moved", "rename to vault/Dashboard.md#1"), ("held", "rename to vault/Dashboard.md#1"), ("held", "read vault/Dashboard.md#1"), ("full", "open vault/*"))),
]
NOT_PLAYED: dict[str, str] = dict.fromkeys((
    "capture.py _Ids.keep",
    "capture.py add",
    "dailynote.py _drop_leftovers",
    "dailynote.py delete",
    "dailynote.py ensure_workdir",
    "dailynote.py make_in",
    "home.py MarkStore.mark",
    "home.py SeenStore._visit",
    "home.py SeenStore.visit",
    "lint.py _accept_rules",
    "logline.py _never_written",
    "logline.py _take_over",
    "logline.py vault_lock",
    "memories.py Memories._drop",
    "memories.py Memories._locked",
    "memories.py Memories._remove",
    "memories.py Memories._swap",
    "memories.py Memories._take_lines_out",
    "memories.py Memories._trash_lock",
    "memories.py _unlink_if_it_holds",
    "memoryuse.py Tidying._alone",
    "memoryuse.py Tidying._write",
    "memoryuse.py _remove",
    "objectives.py change",
    "pins.py _run",
    "pins.py fetch",
), "ticket 04 plays it")
