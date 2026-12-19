---
version: v17
status: planning
---

# v17 (draft: the list so far, not grilled)

Scope source: the 2026-12-19 planning thread. The user has more to add; nothing below is settled, and no ticket exists yet.

## Candidates: new capability

| # | Item | From | Known today |
|---|---|---|---|
| S1 | Search T3 Code threads from the page; threads of linked machines in the list | backlog, After v15 | T3 Code has its own thread search; see S7's rule |
| S2 | A subagent's own context window on the thread page | backlog, v16 D5 | v16 counts only the text a subagent returned |
| S3 | Approving and editing access from the page | backlog, v13 and v15 | `access_cli.approve`, `zone_grant`, `zone_add` mix decisions with terminal prompts; the manifest edit takes no lock. Needs a plan/apply split first. Personal account only |
| S4 | The page as a desktop app | backlog, v13 | wraps the same page and API; phone stays out (threat model) |
| S5 | A project view that isn't the note: each project concise, in parts, no long scroll | user, 2026-12-19 | Home's project rows link to the note reader (`home.js` `projectsCard` → `noteLink`), which draws the whole note |
| S6 | Home's threads: every row opens, and each shows its context as v16 does (the breakdown), not one number | user, 2026-12-19 | a row is a link only when its session is bound to a T3 thread (`threadpage.listing`, `thread` null otherwise); a row shows "% full" or a token count only |
| S7 | Active and working threads in place of "Recent threads"; Erudition doesn't repeat what T3 Code does | user, 2026-12-19 | `sessions.recent` lists the 12 newest sessions per account, whatever their state |

## Candidates: fixes to v15 and v16 (the user put them in v17, 2026-12-19)

| # | Item | Where |
|---|---|---|
| P1 | Key the split cache by the transcript's account as well as the session id | `sessions._cache_file` |
| P2 | `/api/count` asks which account is calling | `ui.py` |
| P3 | Prune undone context-setting change records, or index them by thread | `.erudition/sessions/changes/` |
| P4 | "Compact now": a question opening between the check and the send takes the text as its answer | `threadpage.compact` |
| P5 | Wall-clock limits in `tests/test_thread_hook.py` fail under heavy load | tests |
| P6 | `PAGE_FILTERS` entries for objectives, drafts scoping, `/api/look` and never-used items | `tests/test_canary_v6.py` |
| P7 | Ctrl-C on Windows ends `erudition ui` cleanly: never run there | the user's Windows machine |

## Open before grilling

- S1 against S7's rule: T3 Code already searches threads.
- S6 and S7 may be one feature: a list of T3 threads only has no rows that can't open.
- Size: S3 and S4 are each a version's worth of work.
- P1 and P2 are access fixes; inside v17 they wait for its release.

## Amendments

(none)
