# What the walks found, and its cures (2026-12-27 to )

The faults that the walker found on 0.24.1 stand in [walker.md](walker.md). Here is what became of them. A cured one has its path in `scripts/walks/paths/`, where `run.py --saved` plays it on every pull request.

| Fault | Cause | Cure |
|---|---|---|
| `R2-11`, `errors-2` | Whoever changes a file of the vault's `.erudition/` read it with `dailynote.read_json`, for which a file that it can't open is an empty one, and wrote that back. Seen for the settings of every account; the same lay in the counts, the groups left open, the thread map of all machines, what each account has seen, the ids of captures, the digest's state and the commits it counted | `dailynote.json_to_change` waits for a file that is held, and gives up with its error instead of an empty object. The server answers any such question with "Another program is writing to the vault. Try again." and names no file. `tests/test_written_back.py` holds nine such files, each lost before |
