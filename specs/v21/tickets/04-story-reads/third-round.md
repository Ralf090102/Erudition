# 04 story-reads: what a third round has to close

Collected on 2026-12-24 from the second review (on a Mac, head `16e1a16`) and the run on Windows at the same head (730 spellings of a hidden file on each of Python 3.11 and 3.15, compared with 0.20.0). The shell reader itself held: no wrong read in 109 commands with results on the Mac. It starts on the user's word.

## The one cause

A path is glued onto the session's folder whenever it doesn't look absolute, and the result then lies "in the account's own repo". So every spelling nobody thought of is told. Chasing spellings doesn't end; the rule is turned round:

- **Each reader gives a place or none.** What a tool or a command named becomes an absolute path only when its form is known: absolute on the system the session ran on (`/…`; on Windows a drive with a slash, or Git Bash's `/c/…`), `~` alone or before a slash (the home folder), or a relative path of plain parts from the folder that this very call ran in. Everything else has no place: a leading or trailing space, `\` at the start, `x:` and `::` anywhere else, a device or network path, a drive without a slash.
- **`filesight.may_see` says no to what it can't take to the disk itself:** a path that isn't absolute for the running system, with a drive on Windows, is no file an account may know of. It never answers "as written".
- The personal account's page is told of such a file by the name the call gave, without a folder, and never with a made-up one.

## Found on both systems

1. **The read tools' paths** (`sessions._file`, `_whole`): `~/x.md` and a path relative to the folder the shell stood in are counted from the session's first folder. Claude Code takes both and writes them down as given (tried); each line of a transcript has the `cwd` of that moment. Read, Grep, Edit and the others that name a file; Story, "What fills it" and "How it got here".
2. **`needs` beside `led_by`** (`shellfiles.Reading.misplaced`): after `export GIT_DIR=…`, `declare -x`, `set -a`, `trap … DEBUG`, an alias or a function named `cat`, "How it got here" names the file and the Story doesn't. Both ask the same.
3. **A link that is gone.** A file read through a link or junction that was removed since is told as the repo's own: nothing on the disk says where it led. When a folder on the way isn't there any more, an account isn't told.
4. **`git show HEAD:README.md` from a subfolder,** and with `-C`, is told as a file of that subfolder; git counts it from the repo's top. Without `./` before it, it has a place only when the shell stands at the top.
5. **Routine and could lose work:** `git checkout -m` and `git switch -m` (staged changes), and with them `--orphan`.

## Found on Windows

6. `\Users\…` (a path from the root of the drive), by itself and after `cd`, `Set-Location`, `Push-Location` (`shellfiles.whole`).
7. `Microsoft.PowerShell.Core\FileSystem::C:\…` (`_PS_DRIVE` stops at the dots).
8. `/Users/…` without a drive, from Python 3.13 on, where `os.path.isabs` says no: `filesight.real`, `sessions._Vault._find`, `sessions.leads_to`, `threadpage._relative`. With a junction into the vault this names a hidden note, which 0.20.0 didn't.
9. A path in the 8.3 form to a file that is a link itself (`filesight.real` looks the link up by its long name).
10. **A missing file is told as read:** `cat ~/gone.md; ls` when the error names it `/c/Users/…/gone.md` or `C:/…`; the same for `cd ~/gone; cat a.md; ls`. The names looked for in an error are all spellings of the file on that system.
11. `cd / && cat c/Users/x.md` and `Set-Location /; gc Users/x.md` become `//c/…` and `//Users/…`, which Windows would ask the network for. No path made here begins with two slashes, and none that names another machine is followed.
12. **Two tests:** `test_only_what_was_surely_read_is_told[cat ~/gone.md; ls-…]` (10), and `test_what_only_the_story_asks_of_a_command_is_worked_out_when_it_asks_and_once`: following a path of 384 parts that isn't there takes 120 to 240 ms on 3.11 (`sessions.followed`; also on 3.15 with a drive), and its other limit is too near (2.9 to 4.4 passes against 4).

## Checks

- The table of the Windows run, each row as a test on both systems with `ntpath` and `posixpath`, and once on the Windows machine with real junctions.
- A test that goes through every form a path can have (absolute, drive, UNC, device, `~`, `~name`, a leading space, `::`, a stream, 8.3, empty, a NUL) for each reader: an account is told only of those with a place it may see.
- The second reviewer's probes for 1, 2 and 4.
- Eval 5 once more: the `.md` reads told on real sessions stay near 11.7 a session, since all 437 file calls counted there are absolute.
