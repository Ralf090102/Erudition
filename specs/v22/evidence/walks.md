# What the walks found, and its cures (2026-12-27 to )

The faults that the walker found on 0.24.1 stand in [walker.md](walker.md). Here is what became of them. A cured one has its path in `scripts/walks/paths/`, where `run.py --saved` plays it on every pull request.

| Fault | Cause | Cure |
|---|---|---|
| `R2-11`, `errors-2` | Whoever changes a file of the vault's `.erudition/` read it with `dailynote.read_json`, for which a file that it can't open is an empty one, and wrote that back. Seen for the settings of every account; the same lay in the counts, the groups left open, the thread map of all machines, what each account has seen, the ids of captures, the digest's state and the commits it counted | `dailynote.json_to_change` waits for a file that is held, and gives up with its error instead of an empty object. The server answers any such question with "Another program is writing to the vault. Try again." and names no file. `tests/test_written_back.py` holds nine such files, each lost before |

**What its reader found (critic 1, 2026-12-27), of the same cause, all of it older than v22.** A file that is only read can cost as much, where something else is written by what it said:

| Place | What one failed read led to | Now |
|---|---|---|
| The digest's state, as a digest begins | A draft that was discarded came back | Nothing is digested, and the run says why |
| The record of a merge that was cut off | Half a note was committed and pushed as synced | The sync fails and says so, and the next one undoes the merge |
| The record of a memory mirror | A memory that was deleted in the vault stayed in the mirror for good | The mirror is left alone until the next run |
| The port that a page keeps | Another port was kept, so open tabs lost their server | That port is used once and not kept |
| The size at which an account's contexts compact | An older one replaced it | It stays |

And the cure itself had one fault: every `PermissionError` was called "Another program is writing to the vault", a folder without rights too, for which trying again never helps. Only `dailynote.Held` is told so now. Drafts that were decided while the digest's state was held are answered as decided, with a warning that they may be drafted again; before, the first one was gone and the page said that nothing was done.
