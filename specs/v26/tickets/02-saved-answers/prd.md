# 02 saved-answers

An answer about T3 Code's threads that Claude Code wrote into a file before Erudition's filter could run doesn't stay there unfiltered.

## Why

T3 Code's tools read any account's threads, and the hook `thread-filter` cuts what a work account may not see. An answer over Claude Code's size limit is saved to `<config>/projects/<project>/<session>/tool-results/mcp-t3-code-<tool>-<time>-<letters>.txt` before any hook runs, and the filter then replaces that file (`_filter_saved` in `erudition/threads.py`). If the hook is killed or outlives Claude Code's 600 seconds, the whole answer stays in the account's own folder, and nothing looks there again. The file is readable for every later session of that account.

## Behaviour

1. **At the start of each session of a work account** Erudition looks through that account's saved answers: the files named `mcp-t3-code-<one of threads.TOOLS>-*` in `projects/*/*/tool-results/` of its own config folder.
2. **Which ones it takes:** those that no filter has dealt with, and that are older than ten minutes. A younger one may still be in the hands of a running hook; the next start looks at it.
3. **How it knows:** `.erudition/t3-answers/<account>.json` holds the names (the session's folder and the file) of those that were dealt with, the newest 500. The filter adds a name once the file is what the account may see, also when nothing had to go. Without that list, as at the first start after this release, every file counts as not dealt with.
4. **What it does with one:** the filter runs over it without the question, which nobody kept. So nothing is taken from the session that is just starting: today's filter falls back on that session's own thread and on this machine, and an answer about another thread could pass as one's own.
   - An answer that names its thread or project, and that this machine knows, is judged as today. Where nothing has to go, the file stays as it is. Where something has to go, it is replaced as today.
   - An answer that names no thread, one of a project that this machine doesn't know (as from a linked machine), and what can't be judged (another form, no JSON, another account's rules unreadable) is emptied.
   - An answer of `t3_project_read` has no thread's text and stays. Nothing is learnt from it here, since it doesn't say whose machine it is about.
   - No file is deleted.
5. **An answer that was filtered before keeps its content** when it is looked at again: the filter's own answers are a form that it knows and leaves alone.
6. **What the session is told:** nothing when it all worked. When a file could be neither filtered nor emptied, one line: `⚠️ A saved answer about other threads couldn't be cleared: <path>. Delete that file.` The path lies in the account's own folder, so it may be named. It is said at each start until the file is gone.
7. **The replacing itself** goes through `dailynote.write_bytes_atomic`, whose temp files are swept by later writes, in place of today's own `_replace`. What a killed filter of an older version left beside an answer (`<answer>.<number>.tmp`) is deleted once it is older than ten minutes.
8. **It holds up a start only briefly:** after 200 ms of looking at answers no further one is taken (the one in hand is finished), and the next start goes on with the newest that are left; those that couldn't be cleared come after all others. Listing the folders lies outside the 200 ms and takes about what a listing takes. On the Mac at 5,000 session folders: 144 ms at the first look, 11 to 22 ms after it (about 35 ms with other builds running); the work account's 369 real folders, 14 ms. An error goes to stderr as `scoped_error` has it, and the session starts. While the list, the map of projects or T3 Code's settings can't be read, the whole look waits for the next start: by what is read then, an answer of the account's own would be nobody's.

## Non-goals

The answer on the screen when the hook takes too long (backlog, "The guard"); saved answers of other tools; the personal account, which may see everything; other programs than Claude Code.

## Edge cases

The config folder is missing, is a link, or can't be listed; a folder named like an answer; a link among the saved files that leads out of the folder (never followed, never changed); 5,000 sessions; a file held by another program; two starts at once; the list is damaged or held; an account that was approved since; an answer saved by a linked machine's question.

## Files

**May touch:** `erudition/threads.py`, `erudition/hook_start.py`, `tests/test_threads.py`, `tests/test_thread_hook.py`, `specs/v26/`.
**Must not touch:** `erudition/brief.py`, `erudition/hooks.py`, `erudition/dailynote.py`, `erudition/bootstrap.py`, `tests/test_canary_v6.py`, `README.md`, `specs/board.md`.

## Depends on

Nothing. Released as 0.30.1 with 01.
