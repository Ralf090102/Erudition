# 05 red-rule: eval

## Checks

1. **Claude-runs.** On the merged 01-04 tree the check passes for every view, night and day.
2. **Claude-runs.** On a broken variant (the `accent` class put back on the Memories count in `rail.js` and its `.places .count.accent` rule in `style.css`), it fails naming the rail count; on another (a second `button.main` added to a view), it fails on the count of filled buttons. Both outputs pasted.
3. **Claude-runs.** On 0.18.1 (`git stash` the 01-04 changes or check out `v0.18.1`'s `ui_static`), it fails listing at least the rail counts, the account tags and the waiting index: the audit's findings, found by the check.
4. **Claude-runs.** It runs in under 20 s across all views.

## Done when

1 to 3 pass; the allowlist's every entry names its DIRECTION.md reason.
