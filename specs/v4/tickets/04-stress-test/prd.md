# 04 stress-test

**Goal:** `tests/test_stress.py` runs real OS processes and real git on a temp vault, because the historical races (`index.lock`, detached processes) came from real subprocesses on Windows.

**Setup:** a temp vault built the way the existing interface and git-sync tests build theirs (`tests/conftest.py`, `tests/test_git_sync.py` fixtures), not the bootstrap fixture vault (`tests/fixtures/vault` has no `[notes] interface`, no git sync and no Daily template). The temp manifest enables the note interface and git sync, the vault has `Templates/Daily.md`, and every worker gets `ERUDITION_VAULT_PATH` (and any other config the server reads) in its environment before it imports `erudition.server`. A git repo with a bare remote.

**Processes:**
- 8 workers (`python -c` importing `erudition`) each append 20 Log lines through `append_log_line` and make one `str_replace_in_note` edit with a unique marker on a shared note;
- one process runs `python -m erudition hook stop` in a loop;
- one process loops `git add -A` / `git commit` like obsidian-git, so two git processes compete for `.git/index.lock`;
- one extra worker is killed (terminate) mid-run while appending.

**Assertions:** all 160 lines and all 8 markers present exactly once; no `.git/index.lock` or `.erudition/*.lock` left (a stale lock from the killed worker is taken over, not left); every Daily note still parses after the kill (a torn or empty file is the trigger for 08); the Stop hook's stderr never contains a git add or commit failure warning from `sync_at_stop` (it always exits 0, so its stderr is the signal; the builder takes the exact warning strings from `git_utils`); after a final Stop the remote holds every line; every surviving process exits 0. Every subprocess call has a timeout; the whole test is capped at 60 s.

**CI:** runs on every CI run on all three OSes (decision Q11). After two flaky CI failures it moves behind a `-m stress` marker by Amendment (the marker is added to `pyproject.toml` then, after wave 3 has merged, so 04 doesn't share that file with 03).

**Edge cases:** a worker crashes mid-write → the test reports which and fails; a slow Windows runner → the cap fails the test with the elapsed time, not a hang.

**May touch:** `tests/test_stress.py`. **Must not touch:** `erudition/`.

**Depends on:** 01, 02.
