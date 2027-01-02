"""The hooks, and what a Stop does with the vault's repo and its remote."""

from __future__ import annotations

from moments import Known, Operation, Stage, next_stop
from operations.worlds import SYNCED


def _is_at_the_remote(stage: Stage) -> bool:
    return "Water the quince" in stage.git("show", "main:01-Projects/Garden/Garden.md", at="remote.git")


OPERATIONS = [
    Operation("a Stop with a remote", SYNCED, next_stop(), done=(), unsure=(r"^\{",), again=False, is_there=_is_at_the_remote),
]
LEFT_LOCK = "ticket 06: git's index.lock stays when git is ended, and each later sync fails (D22)"
VIEWS_TEMP = "ticket 04: a view's temp file beside it, which lint takes for a note until the next Stop"
KNOWN: list[Known] = [
    *(Known("a Stop with a remote", "killed", rule, "start git *", LEFT_LOCK, always=False) for rule in ("R4", "R5")),
    *(Known("a Stop with a remote", way, "R4", "rename to vault/Dashboard.md#1", VIEWS_TEMP, always=False, file="vault/.erudition/lint.json")
      for way in ("killed", "moved", "held")),
    Known("a Stop with a remote", "full", "R4", "open vault/*", VIEWS_TEMP, always=False, file="vault/.erudition/lint.json"),
]
NOT_PLAYED: dict[str, str] = dict.fromkeys((
    "arrivals.py keep",
    "arrivals.py was_told",
    "arrivals.py write_down",
    "catchup.py _served",
    "catchup.py _wish",
    "git_utils.py _forget_merge",
    "git_utils.py _push_checked",
    "git_utils.py _ran",
    "git_utils.py _restore_half_merged",
    "git_utils.py _unlike",
    "git_utils.py _write_down_merge",
    "git_utils.py commit_write",
    "git_utils.py fetch_upstream",
    "git_utils.py merge_upstream",
    "health.py _write",
    "health.py publish_page",
    "hook_inputs.py _drop_old",
    "hook_inputs.py _keep",
    "hook_inputs.py _leave_beside",
    "launch.py _trim",
    "launch.py launch_detached",
    "memory_sync.py _Mirror._delete_orphans",
    "memory_sync.py _Mirror._put_index",
    "memory_sync.py _Mirror._write_record",
    "memory_sync.py _replace_if_it_holds",
    "refusals.py _keep_newest_half",
    "refusals.py record",
    "syncing.py _keep",
    "syncing.py _tell_hung",
    "syncing.py nothing_to_send",
    "threads.py _change_map",
    "threads.py _filter_saved",
    "threads.py _keep_dealt",
    "threads.py _replace_within",
), "ticket 06 plays it")
