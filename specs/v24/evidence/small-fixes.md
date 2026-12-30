# 05: five small faults, and the last reviewer's notes

Each was brought about first; each has a test in the file of what it tests that was red before the cure.

## 1. "Paired machines" says the right day

At 07:30 in a zone eight hours ahead of UTC a machine that was used at 07:00 on the 10th read "last used 9 Mar"; at 16:30 in one eight hours behind it read "11 Mar". The door told days in UTC. It tells this machine's now (`test_the_days_of_a_pairing_are_those_of_this_machine`, both zones). The page writes the day as it is told it.

Looked at on the page of two made-up machines that were paired and used at that moment (Settings, Machines):

| Here it is | UTC | 0.26.1 | now |
|---|---|---|---|
| 10 March 07:30, UTC+8 | 9 March 23:30 | Paired 9 Mar, last used 9 Mar. Ends 8 Apr | Paired 10 Mar, last used 10 Mar. Ends 9 Apr |
| 10 March 16:30, UTC-8 | 11 March 00:30 | Paired 11 Mar, last used 11 Mar. Ends 10 Apr | Paired 10 Mar, last used 10 Mar. Ends 9 Apr |

## 2. "This page reloads once your text is saved" goes when nothing can be saved

The path `R4-30` failed as its file said: a text typed for a draft, another version of the server, the draft settled elsewhere, and the bar asked for a save that nothing takes any more.

- The form that says "This is gone. Your text is still here to copy." marks its text. While only such texts are open, the bar is empty. Any other text that isn't saved brings the sentence back.
- The page still doesn't reload over the text: it stands there to copy, and the reload comes once it is closed.
- It holds for each kind of text whose subject can go: a draft, an objective, a memory, and what a compaction should keep.

The path holds and has moved up as `edit-of-a-draft-settled-elsewhere-as-another-version-waits.json`. `R4-30` is out of `known.json`, and so is the pass that another path had for it; that one holds too. The new page check `another_version_asks_only_for_a_text_that_can_be_saved` plays both orders: settled while the form is open, and settled before the approval is sent.

## 3. `doctor` names a fix that works

- With a manifest that lists no machine and settings that need no value, `bootstrap` has nothing to ask and writes nothing, and `doctor` sent the person to `bootstrap`. Now: `❌ host: System/machines.toml lists no machine → add the line [hosts.newbox] at its end (README, "Machine manifest")`. The test puts just that line there, and doctor's line is green; also for a name with a space, which TOML wants in quotes. Where `bootstrap` does write the section, `doctor` still names it.
- `uv tool upgrade --reinstall erudition-mcp` was brought about on a throwaway install, made with the command that `erudition upgrade` uses: it fails, and uv names `exclude-newer-package` and 1970. The README's way out was followed there to its end: `uv tool install --force --no-cache erudition-mcp`, `erudition upgrade --to 0.26.1`, and the version says its name. uv's own command works there afterwards.

## 4. The guard keeps `ui-address.json` too

Every row of the guard's tests that names one of the page's files is played with this one as well, in sh and in PowerShell. In sh 138 were let through before; all are refused now, reading as well as writing, as for the other files. A file that is only called so (in a repo, in another vault) stays nobody's business.

The guard's time is held by `pytest -m speed`, whose run on the Mac stands in `times.md`.

## 5. The page opens although its address file is held

A real server was started on a file as 0.26.0 left it, with the port alone and shut against replacement (on macOS by the file's flag, on Windows by an open handle; Linux has no such thing for anyone but root). Before: `⚠️ [Errno 1] Operation not permitted …` and no page. Now it opens at the kept port and says nothing, and the next start that can write there puts the name in. With another port than the kept one, or with another vault's name in the file, it ends as before (`test_an_address_that_cant_be_kept_is_told`). A copy of a vault still begins without the first one's logins: its tests are unchanged and green.

Until that next start the file names no vault, as in 0.26.0, so a copy made in that time isn't known for one and keeps the first one's logins. It is in the backlog.

## The last reviewer's notes

- An upgrade said that "nobody can tell" whether a file is damaged, also when it read that file a moment later and took the version. It now looks at the version again once it could compare it, and says so only of what is still shut. A file that turns out to be damaged at that second look has the version made anew.
- `tests/test_threadgroups.py` and `specs/v23/evidence/moved-vault.md` say now for whom T3 Code is asked: about the threads as long as a page is open, and for its lists only while a page asked for something in the last 15 seconds.

## What the reviewer of 0.26.2 found

"Ship with fixes", and nothing that anybody typed was lost in what they tried. Four findings are cured, each with a check that was red before:

- **The sentence could stay away although the text can be saved.** What a compaction should keep was called gone when its thread couldn't be loaded, and stayed so when the field came back. A thread that couldn't be loaded isn't called gone any more, and a field that is drawn again takes the mark away (`another_version_asks_for_a_text_whose_field_came_back`, red at each of the two).
- **The bar stood there for a second whenever another field was left.** A field that was just left keeps the page from reloading, and no longer brings the bar back.
- **Two of the page's cures had no check.** Typing on in the text that is gone, and leaving it, are played now. One of the two lines isn't needed any more; without the other the check is red.
- **`doctor`'s advice could cost the vault its pin.** A section put above `erudition_version` makes the pin a value of that machine. `doctor` and the README say "at its end", and the test's file has a pin.

Two are in the backlog, as the reviewer proposed: the copy of a vault whose address file names none, and Health's "Copy command" beside a sentence, which is older.

## 6. Page checks and walks

All 630 page checks ran once, in two halves at once: 629 held. The one that didn't had passed by luck until then. It changes an answer of an open page and waited for the page to ask by itself, which it only does when something else is news in that moment; with six seconds before the change it fails each time. It calls `poll` now.

After the reviewer's findings the 307 checks of the shell, the thread, quiet pages and Home's fields ran again. Two were red:

- `what is typed stays when its thread is gone` found a fault of the cure: a thread that isn't known here any more was no longer called gone. It is told apart from one that couldn't be loaded now.
- `a list read beside a change loses neither of the two` was red once in 26 runs, and the fault is the check's. It waited for any answer about the thread, also for one that the page had asked for before the change and that came late on a busy machine. With such a late answer and a slow next one it is red each time (3 of 3); now it waits for an answer that was asked for after the change, and holds (3 of 3).

The 51 checks that touch what changed last ran once more after that, all green.

All 298 saved walks hold.
