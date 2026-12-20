# 01 facts

A spike on the real thing before anything is built on a guess. Its output is `specs/v17/evidence/facts.md`; no file under `erudition/` changes.

## What to find out

1. **Thread state.** On real T3 threads of this machine (one running, one waiting on a question, one idle): what `_waits_on_answer` answers for each; how old the transcript's last write is while a thread is running a long tool call (does the 2-minute rule of T4 call a working thread idle?); whether T3 Code's own data gives a running flag. Recommend the rule for T4.
2. **The question's text and focusing a thread** (T5): whether a documented T3 Code command or file gives the open request's text, and whether the page can bring a T3 thread to the front (`/control/thread-open` or another documented way). Each answer is yes with the command and its output, or no with what was tried.
3. **Links.** What `lint.VaultScan` already holds about wikilinks and markdown links per note; the time to build links and backlinks for every note the page may read, on the real vault through the work account's view (a count and a time, no names in the evidence file).
4. **Fonts.** The licence of Anton, Montserrat and DM Mono (file and text to ship), the size of each as WOFF2 cut to the characters the page uses (Latin, digits, punctuation, arrows), and that the page's content security policy serves them from `ui_static/fonts/` with no network request.
5. **F14.** Open a thread with over an hour of work and read its story: are two events the design (only vault events are listed) or stale data? Name the code that decides.
6. **The slow check.** Why "hostile text stays text" took 143 s in `ui_check` when its neighbours take 1 to 7 s.
7. **Canvas band.** Whether `#0b0b0c` and `#f4f1ec` sit inside `themes.CANVAS_BAND`, and what the derived roles look like if the band moves them.

8. **Other machines' threads.** What this machine can know about a thread running on a linked machine (T3 Code's data, the vault's synced files): its title, state, tokens. If nothing gives tokens, say so: such threads are then left off Home and `linked_machines` is dropped (logged under Amendments).
9. **A newer version.** Whether a module already learns of a newer release without a network call made by the page (`upgrade`, `health`); if not, About shows only the running version.

## Files

**May touch:** `specs/v17/evidence/facts.md`, throwaway scripts outside the repo.
**Must not touch:** anything under `erudition/`, `tests/`, `scripts/`.
