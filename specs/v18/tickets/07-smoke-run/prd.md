# 07 smoke-run

0.18.3 as installed, on the real setup, with v17's smoke steps that didn't run (v17 ticket 14, `specs/v17/evidence/smoke.md` on PR #139).

## Behaviour

1. **Personal account (Claude-runs, in a thread on the personal account, as 0.18.0's pin was done):** pin `erudition_version = "0.18.3"` in `System/machines.toml`, `erudition upgrade`, `erudition doctor` green.
2. **Mac, as the work account (Claude-runs):** `erudition ui --link`, walk Home, three real threads, two projects, Settings' six tabs, Memories, Search, a note, Log and Health at 400 and 1280 px, night and day. Run 05's red-rule check against the real page. No grid, labels one line, ridge boxes only for compaction, limit and now. Nothing personal in any view.
3. **v17's step 4 (Claude-runs, with the user's go-ahead at the time):** a real Compact from the page on a throwaway thread made for it; a real server switched off and back on from the page for the work account, and its `settings.json` checked equal to before.
4. **Windows (User-checks):** every Claude session and page tab on that machine closed so the waiting upgrade installs 0.18.3; its log ends `DONE:`; the page opens there.
5. Evidence in `specs/v18/evidence/smoke.md`; fixes go through a 0.18.3 PR with their own tests.

## Files

**May touch:** `specs/v18/evidence/smoke.md`.

## Depends on

06 merged and released.
