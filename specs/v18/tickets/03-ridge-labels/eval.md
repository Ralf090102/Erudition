# 03 ridge-labels: eval

## Checks

1. **Claude-runs.** A page check on Home's lead card and a thread page with a compacted thread and three marked steps: `.ridge g.label` count is 3 (`limit`, `compaction`, `now`) and no `g.label.mark` exists; four `circle.mark` remain (the compaction and three steps). Fails on today's ridge (six boxes).
2. **Claude-runs.** Focusing a step's spot shows its tip with the file name in its own case ("Beds.md"), not a path.
3. **Claude-runs.** The plot's `aria-label` ends with "the costliest steps: …" naming the three steps in time order.
4. **Claude-runs.** A pytest on `Threads.active`'s fullest row: a step whose largest item is a read of `01-Projects/Garden/Beds.md` has label `Beds.md`; for the acme view a path it may not see keeps `Shown`'s answer. Fails on today's `_label`.
5. **Claude-runs.** Route fixtures rewritten and the diff read: only mark labels change. `ui_check.py` in full; Home and thread screenshots looked at, night and day, 400 and 1280.

## Edge cases

- A target that is a Windows path (`C:\code\beds.py`) → `beds.py`.
- A note name with spaces or dots (`Read me.v2.md`) stays whole.

## Done when

Checks 1 to 5 pass, 1 and 4 shown failing on the old code.
