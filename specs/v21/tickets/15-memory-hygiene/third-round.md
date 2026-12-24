# 15 memory-hygiene: what a third round has to close

From the second review and the run on Windows (both 2026-12-24, head `037529e`). Nine of the first review's ten points are closed, and 41 of the reviewer's 42 broken variants were noticed. Nothing tells an account of a hidden memory, nothing is lost by any order of Keep, Delete, Undo and "Bring back". It starts on the user's word; the ticket ships in 0.22.0.

## The one fail

**A path counted from a program's own folder option isn't seen,** so a memory that was read that way stands under "not opened", with a Delete beside it. `cd <vault> && git diff -- Memory/` counts, `git -C <vault> diff -- Memory/` doesn't, even with the file spelled out. Of the reviewer's 699 commands 48 were wrong this way, 24 of them by such an option.

- **Cause:** `_Walk.unknown` and `named` in `erudition/memoryuse.py` count every word from the shell's folder alone.
- **Way out:** a command's own words are joined as `_in_text` already joins the pieces of a script: what names a folder in front of what names a memory folder, whatever the option is called (`-C`, `--directory`, `--prefix`, `--work-tree`, `env -C`). Tried by the reviewer in memory: 41 misses in Bash became 11, with no new command that counts wrongly.
- **Tests first:** rows for `git -C <V>` with `diff`, `log -p`, `show`, `grep`, with the folder and with the file; the same for `tar -C`, `env -C`, `uv run --directory`, `npm --prefix`; and one that fails when `git diff`, `log` and `show` count as listing only, the variant nobody noticed.

## Found on Windows: the same fault in PowerShell

About 5,500 calls on each of Python 3.11 and 3.15, with the same answers. `Get-Content`, `gc *.md`, `Select-String`, `Get-ChildItem | Get-Content` and loops are right with a plain path, `~`, `$HOME`, `$env:USERPROFILE`, another letter case, an 8.3 folder and a junction above. Missed, by how often agents write it:

1. A folder in any other variable of the environment: `$env:CLAUDE_CONFIG_DIR\projects\…`, `$env:VAULT\Memory\…`, `$script:X` (`_UNTOLD` takes `$env` and leaves `:X`). A work account's own folder is written like this.
2. A list in parentheses: `gc (gci F)`, `(gci F).FullName | gc`, `gc @(gci F)`, `Select-String -Path (gci F)`, and `"$($_.FullName)\memory\*.md"`.
3. `$t = gc …`, `$t = type …`, `$x = gci F; gc $x.FullName`: only a `Verb-Noun` name counts as a command after `=`.
4. A pipe or a backtick at the end of a line, with the reader on the next.
5. Joined strings: `$HOME + '\…'`, `'{0}\…' -f $HOME`, `[Environment]::GetFolderPath('UserProfile')`.
6. The file by its 8.3 name, by any tool; the vault's own tools with `Memory\writing.md`; a whole folder through a junction with another name.

**Not chased one by one.** The rule of the ticket is that what can't be told counts as opened, so the reader is turned round as 04's is: a command that holds the folder's name as a step of a path, whatever stands before it, has opened it, unless every part of the command is known to list only or the path is known to lie elsewhere. The forms above and the reviewer's 48 are the table that proves it, beside the commands that only mention a folder.

A list alone that counts all the same keeps a memory off the page and is no fault, but `dir` in the Bash tool, `Get-Item`, `Resolve-Path`, `gci F | % { $_.Name }` and `gci F | ? { … }` are common enough to be told apart.

**Files held by another program** for half a second: Keep, Delete, Undo and "Bring back" get through, but for two. An Undo says "There is no such memory" while the trash's record is held (`memories.py:767`): it tries again as the others do, and says "busy" when that fails. The list shows a kept memory as not kept while the kept file can't be read (`memoryuse.py:794`): it says it couldn't look. After 5 s Keep and "Bring back" answer with the system's own words, paths among them; they say "busy" as Delete does.

**A test that fails now and then:** `test_a_text_changed_at_once_to_one_as_long_is_seen` sets the old file time back, and on a busy machine the first look comes later than the 50 ms in which a file is looked at again. It gives the clock itself.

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
