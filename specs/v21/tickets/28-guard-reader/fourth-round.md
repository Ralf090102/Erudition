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

## From Windows (its first run there, 2026-12-24: red on both Pythons, cured in a copy with three more lines)

1. **A URL is looked up as a network share.** `https://host/x` is split at the colon, and `_names` asks the disk about `//host/x`, which on Windows contacts that host: the first command for each host is refused after 3.2 s ("run it again"), and Windows may offer the account's login to it. `git clone`, `git push <url>`, `gh pr view <url>`, `pip -i` and `wget` do it too; 0.20.0 asks nothing. `_names` answers None there for a `//` path whose share isn't the vault's. **This alone keeps the branch from being merged as it is.**
2. `find` patterns that spell a path get through, since the root is compared with its backslashes. It goes with the new way of reading `find`.
3. `grep -rnf<vault>/.erudition/ui.json x` gets through: `_GLUED` doesn't know a drive after several option letters (`^-[A-Za-z]+?([/~.{LIVE}].*|[A-Za-z]:[/\\].*)`).
4. Four tests make links, which that account may not: junctions for folders, a skip for files.
5. Through on 0.20.0 as well, with small cures that were tried: `'\\?\C:\…'` (`_from`), `ls ..\..\vault/*` (`_STARTS_A_PATH`), `claude_config_dir=x erudition ui` (Windows takes the name in any letters). `/proc/cygdrive/c/…` and `cmd //c '…'` stay open and go into the README's list, as does the vault as a whole through `$HOME/vault`, on every system.
6. A git that hangs ends a judgement after 3.2 s, not one: rule 5 gets that number for the disk and git.
