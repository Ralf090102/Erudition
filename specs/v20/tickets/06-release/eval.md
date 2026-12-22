# 06 release: eval

## Checks

1. **Claude-runs.** The whole suite, `ruff check erudition tests`, `mypy erudition` for the host and `--platform linux`, on the merged tree.
2. **Claude-runs.** `scripts/ui_check.py --shots`: every check passes; the shots of both new views looked at.
3. **Claude-runs.** The README's example block, pasted into a built vault, gives no L16 finding and the inputs it says.
4. **Claude-runs.** The wheel holds every new module and page file, and an installed copy in a clean environment answers `erudition hook prompt`.
5. **Claude-runs.** The Release run for the merge SHA, and `pip index versions erudition-mcp` shows 0.20.0.

## Done when

1 to 5 pass.
