# 28, a fourth round

Only on the user's word (asked 2026-12-24). The third review failed it on `find` alone; the rest holds: 2,778 commands judged, none more loosely than by 0.20.0.

## What failed

1. **Spellings that still open the page's logins** (0.20.0 lets them pass too): an option before the start (`find -L ~/.. …`, `-H`, `-P`, `-x`, `-E`); an escaped dot (`'*/\.erudition/*'`); a glob or a brace as the start (`find ../../* …`, `~/../*`, `../../{x,vault}`); several starts, of which the first that is a prefix is taken.
2. **New false alarms:** `find ~ -maxdepth 4 -iname '*erudition*'`, `find / -name '*erudition*'`, `find ~ -maxdepth 1 -name '.??*'`.
3. **Commands that leave the folder out and are refused:** `-not -path … \( … -o … \)`, `-not \( -path … -prune \)`, `-not \( … -o … \)`, `-prune` after `-a`.

## How it would be built

`_by_name`, `_means_the_folder` and `_passes_over` go. In their place the expression of `find` is worked out for what matters, the page's folder and its two files, as `find` itself does: starts (options before them, globs and braces by their fixed part), `-name`, `-path` and their `-i` forms (`\.` is a dot), `-type`, `-maxdepth`, `-not`, `!`, brackets, `-a`, `-o`, `,`, `-prune`. A test it doesn't know can be true or false. Refused is a `find` that would hand one of the three to another program (`-exec`, `-execdir`, `-ok`, `-delete`, a pipe into a program that opens what it is given, a substitution around it); one that only lists isn't. A start nobody knows is refused as today, when the pattern spells the folder out.

This covers every spelling the reader can read. It doesn't cover a pattern or a start put together from pieces, which the README names.

## Beside it

- `SystemExit` gets through in the first `guard.check` and in `_merge_tool_guard`, and a personal command is refused when `review.command_block` raises it (a `ValueError` there lets it run). Nothing in the guard raises it today.
- Tests for the three variants that weren't caught: `[^` not translated; an unknown start refused for any pattern; only the first pattern judged.
- For the backlog: `gfind`; `find -name x \( … -prune -o … \)` without `-print`.
