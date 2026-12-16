# 02 memory-mirror: eval

Every check runs the real `erudition hook stop` in a throwaway home under T5's environment, with Claude Code's hook input on stdin. Each test first proves the hook ran as the personal account: the same setup with a Stop inside the vault does copy.

- **Claude-runs (the bug):** env var set, Stop in another repo whose memory folder holds `my_own.md` and its own `MEMORY.md`: both byte-identical afterwards, nothing added. Fails on 0.12.0 (`my_own.md` deleted); paste both runs.
- **Claude-runs:** vault in the config file only, Stop in a repo that isn't a vault: output `{}`.
- **Claude-runs:** Stop inside the vault with the same two files present: vault memories arrive, `my_own.md` unchanged, the user's lines in `MEMORY.md` unchanged, one marked block. A second Stop changes no byte.
- **Claude-runs:** delete a memory in the vault: its copy goes on the next Stop. Edit a copy first, then delete the source: the edited copy stays.
- **Claude-runs:** `memory_mirror = "everywhere"`: the other repo gets the memories and keeps its own files.
- **Claude-runs:** a kept file is named on the first Stop and not on the second.
- **Claude-runs:** vault and `local_memory_dir` in the config file, Stop in a repo with its own `Memory/`: the local folder gets the vault's memories, nothing of the repo's.
- **Claude-runs:** a session in a subfolder of the vault, no env var: memories arrive.
- **Claude-runs (upgrade):** a folder written by 0.12.0's `mirror`; then in the vault one memory changes, one is deleted and one index line changes, all committed; then this version runs: the changed one syncs, the deleted one goes, nothing is reported as kept, and `MEMORY.md` has each current index line once and no old one.
- **Claude-runs:** Claude adds a pointer line inside the block and one outside: both survive the next two Stops. Blank lines and headings outside the block are unchanged.
- **Claude-runs:** two Stops started together over a changing source, 50 times: no file ends up kept, the record matches the files.
- **Claude-runs:** one test per row of the table and per edge case. Make the delete row ignore the hash: at least one test fails.
- **Claude-runs:** the leak-canary and hook-scope suites pass.

Done when the checks above are pasted on the board and the suite, ruff and mypy are clean.
