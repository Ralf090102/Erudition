# v26/05 drafts: what the plays found, and the checks

On the Mac (10 cores, 16 GB, macOS 27.3, Python 3.15.2), 2027-01-02, with another build's plays beside it. The summariser is a stand-in that writes down what it was asked about, everywhere here; no real one was asked. Windows and Linux are played on GitHub by the coordinator.

## Before the change: every moment against 0.30.1's code

19 operations, `tests/operations/drafts.py`, played in parts with `env -u CLAUDE_CONFIG_DIR uv run pytest tests/test_moments.py --moments all -n 2 -k "<name>"`: 1,100 plays or so, each in a home and a vault of its own. What follows each is the next digest of a session that went on, once after a decision and twice after a digest. A play of the tool, the page and the second account finds the same unless it says so.

| Operation | At | What happened | What should have |
|---|---|---|---|
| a draft discarded, by the tool, the page, the command and the second account (5 operations, the same in each) | killed at 6, 8, 9, 10 and `7+half` (between the note and `digest-state.json`), moved at 6 to 10, held at 10 and while `digest-state.json` is read, full at 7 and 8: 15 moments of each | the draft waits again, with new words, and the state says `pending` | it stays discarded |
| a draft approved or edited, by all of them (8 operations) | none | – | – |
| `erudition pending approve` and `discard` | moved at 1 and 2, full at 2, held while `machines.toml` or `note-interface.toml` is read | a traceback (`FileNotFoundError`, `OSError`, `PermissionError`) | a sentence. Nothing was changed by then |
| every digest (5 operations) | killed at 2, between making `digest.lock` and writing a name into it | the lock is empty, and each digest says `already running` for ten minutes; the session that went on isn't drafted meanwhile | the next one takes it over |
| every digest | full at 1 | a traceback, and the same empty lock stays | a sentence, and no lock |
| every digest | moved at 1; held while `machines.toml` or `note-interface.toml` is read | a traceback | a sentence |
| three sessions and commits of two days | killed at 31 of 49 moments and in 6 halves, from the second session on | the sessions that were drafted are asked about once more, all of them | one summary at most is paid for twice |
| the same | moved at 8 to 53, full at 12 of 14 moments, held when `digest-state.json` is replaced | the vault is away or the disk is full, and the summariser is asked about every session that is left; nothing of it is kept | it stops asking once it can't keep what it paid for |
| the same | held when `git-counted/<day>.json` is replaced | the commits of that day are in the Daily and never again among those counted | the next run counts them |

Three things in the plays were the plays' own, and are cured in `drafts.py`: a transcript has to grow as old as Erudition's files do, else each session has gone on; so have the commits; and Python tries its folder for temp files once in each process, with a name by chance.
