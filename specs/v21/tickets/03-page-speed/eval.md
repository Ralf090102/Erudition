# 03 page-speed: eval

## Checks

1. **Claude-runs.** `/api/project` on a note with 80 decisions: 6 KB of them at most, `total` right; `/api/decisions` gives all 80; `acme` gets 404 for a project it can't read, and the canary sweep covers the route.
2. **Claude-runs.** Inputs: a second question reads nothing (counted); one grown transcript is read alone; an edited line in the note, a changed lock or manifest gives a new answer. A broken variant that leaves the lock out of the stamps fails it.
3. **Claude-runs.** Page checks: "All N" loads, shows "Loading", survives a refusal, stays open over a change that arrives.
4. **Claude-runs.** `tests/test_page_speed.py` on the built vault; each target shown failing with its improvement taken out.
5. **Claude-runs, live, in 06** (after 0.21.0 is installed, since no development build runs on the real vault). `scripts/page_speed.py` on this Mac's real vault as the work account: the targets met, the numbers in the evidence beside those of 2026-12-23.

## Done when

1 to 4 pass, shown failing first; 5 with 06.
