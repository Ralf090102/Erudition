# 15 memory-hygiene: what a third round has to close

From the second review (2026-12-24, on a Mac, head `037529e`). Nine of the first review's ten points are closed, and 41 of the reviewer's 42 broken variants were noticed. Nothing tells an account of a hidden memory, nothing is lost by any order of Keep, Delete, Undo and "Bring back". It starts on the user's word; the ticket ships in 0.22.0.

## The one fail

**A path counted from a program's own folder option isn't seen,** so a memory that was read that way stands under "not opened", with a Delete beside it. `cd <vault> && git diff -- Memory/` counts, `git -C <vault> diff -- Memory/` doesn't, even with the file spelled out. Of the reviewer's 699 commands 48 were wrong this way, 24 of them by such an option.

- **Cause:** `_Walk.unknown` and `named` in `erudition/memoryuse.py` count every word from the shell's folder alone.
- **Way out:** a command's own words are joined as `_in_text` already joins the pieces of a script: what names a folder in front of what names a memory folder, whatever the option is called (`-C`, `--directory`, `--prefix`, `--work-tree`, `env -C`). Tried by the reviewer in memory: 41 misses in Bash became 11, with no new command that counts wrongly.
- **Tests first:** rows for `git -C <V>` with `diff`, `log -p`, `show`, `grep`, with the folder and with the file; the same for `tar -C`, `env -C`, `uv run --directory`, `npm --prefix`; and one that fails when `git diff`, `log` and `show` count as listing only, the variant nobody noticed.

## With it, where it costs little

1. `find … -type d -name memory` (and `fd`) whose hits are read: the folder is named by its name. The same change closes most of the 12.
2. PowerShell's `Get-Content (Get-ChildItem <M>\*.md)` and other forms in parentheses.
3. `--` before the files: `cat -- -code-garden/memory/*.md`, `cd -- …`, `grep … -- …`.
4. `Read` and `Edit` with a `~/…` path (the same cause as 04's; Claude Code takes one and writes it down as given).
5. `*/memory/*.md` in a folder that is known needn't count for every memory (`_from_here`, `piece.startswith("*")`).

## Left as it is

- One `$X/memory` that nobody can tell counts for all, as decided. If that empties the list, the page says why: "a command that can't be read may have opened any of them", with the day.
- A script written in one call and run in the next.

The reviewer's probes are kept by the coordinator; the fresh critic gets them.
