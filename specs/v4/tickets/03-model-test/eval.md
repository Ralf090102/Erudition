# 03 model-test: eval

- **Claude-runs:** the test passes on HEAD in under 60 s with the CI profile (paste the timing).
- **Claude-runs (bites):** on a scratch copy, remove the lock from each of these in turn: `write_note`, `append_to_note`, `str_replace_in_note`, `append_log_line`, the pending writer. Each removal makes the test find a counterexample; paste each shrunk example. Revert. (`memory_sync` and Stop sync take no lock and are checked by their own invariants.)
- **Claude-runs:** `deep` profile run once locally, result pasted.
- **Claude-runs:** CI green on Windows, macOS and Linux.

**Done when:** each of the five lock removals above makes the test fail.
