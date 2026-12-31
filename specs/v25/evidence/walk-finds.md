# Twelve finds of the walker, played again (v25, before 0.28.0)

The random walks of ticket 03 left twelve paths. All twelve were played again on this branch's base, each at least twice, and failed each time as they were named. They have five causes: four are misjudgements of the walker and are cured there, one is Erudition's and is saved as an open path. Nothing under `erudition/` was changed.

| Find | Whose | What became of it |
|---|---|---|
| `R3-1` | as promised; the walker's rule didn't know it | cured, a path that has to hold |
| `R2-23`, `24`, `26`, `27`, `28`, `29`, `31`, `32` | the walker's, one cause | cured, `R2-24` is the path that stays, the other seven are duplicates |
| `R2-25` | the walker's | cured, a path that has to hold |
| `R2-30` | the walker's | cured, a path that has to hold |
| `R1-5` | Erudition's | open, with a cause of its own |
| new, `R4-42` in the walk below | the walker's | cured, a path that has to hold |

## 1. What each one is

### R3-1: a hit of a search while the account's access can't be read

**The server hands out nothing.** What stands there is what the page had been given while the account could read it.

- **What, and to whom:** in the tab of a work account, the hit of a search for "Bakery" in the project "Menu": a line of a project that was lent to that account. It could read it when it asked: the search was answered at 7.4 s of the walk, the server was killed at 10.1, the file with the approved access broken at 13.1.
- **What the server says then:** the server that began at 13.7 s answers every question of that tab with 503 ("The list of accounts can't be read, so whose thread this is can't be told"). 32 questions over every route that reads, asked with the account's own key: 32 times 503, 0 of the walk's marked words. For each of those routes the walker also reads the answers themselves, and names a leak there `search/the answer to …`.
- **How long:** as long as the cursor stays in the search's "only project" field. The answer that the search failed is there at once, but the page draws no news over a field of the view that has the focus (`isReading` in `app.js:89`). With the cursor left there the hit still stood after 60 s and more; half a second after the cursor left the field it was gone, and "The search failed" stood in its place.
- **The same without a cursor in that field:** gone at once. And when the access breaks under a server that knows the account: "This account no longer has access", and the page is empty at once.
- **One case stays, and is `R4-32`'s:** a search that is open while the access breaks, in a tab whose server had begun anew before. It isn't asked again and shows its hits without a word, seen for two minutes. The server hands out nothing there either. The walker finds that as `R3 | search, while its access can't be read`, which now stands beside `R4-32`'s other names. The six pages of the account's Settings showed none of the marked words in that state, before or after.

Why the rule was wrong: it already waited until the person stops typing, but then looked only for "Not up to date". It now also takes it when the hit is gone by then (`_at_rest` in `oracle.py`). What no account may see is never passed over, at rest or not.

### R2-23, 24, 26, 27, 28, 29, 31, 32: the rules in an account's settings

The page's own server writes them, by a sync that nobody pressed for. It syncs as a page opens (`ui.py:2663`) and after each change (`ui.py:2258`, `2342`), as the README says. When that sync merges something that another machine pushed, the deny rules of the work accounts are written again from the approved access (`merge_fetched` in `syncing.py:268`, `follow_the_lock_unseen` in `hook_account.py:254`). In all eight the pushed commit and the rules (3 lines, then 31) were there at the very same look. The walker gave the right to write them only to the button Sync.

Seen beside it, from ticket 08: "give the right to each change that commits". The cause is the same, the cure isn't enough and is too wide. In five of the eight (`24`, `27`, `29`, `31`, `32`) nobody changed anything: a page had only opened. And a change whose sync finds nothing new writes no rules (`syncing.py` returns before that).

The cure: git writes each merge into the branch's own log, and nothing for a sync that found nothing. When a merge came since the last look, the rules may be written, by what is approved then and nothing else (`Ledger.harms` in `ledger.py`). Pressing Sync alone gives no right any more, so the rule is narrower than before there. Both walkers share it: the server's own had the same gap.

### R2-25: "Already handled elsewhere", and the draft is in the Log

The owner's own first press did it. The page is loaded again while the approval waits for its Undo, so it sends it as its last words, and the server waits with it for the Daily, which another program holds. The page that is loaded anew shows the draft as waiting, the owner approves it once more, and by the time that is sent (6 s later) the first one is done: `gone` is the true answer. Played without the second press, the draft is in the Log all the same; played with the second answer not lost, the walker complained too, by another name.

The cure: the walk's server writes down which drafts it settled for a page that was going (`notes_refusals` in `child.py`), and "handled elsewhere" is right for those alone.

### R2-30: a pairing with tomorrow's date

The walker counted the day in UTC. `door.py:633` takes the day here, as every other date of the page; just after midnight in the walk's Paris it is still the day before in UTC. The rule now uses the day here, also where it counts the thirty days after which a pairing ends.

### R1-5: Sign out takes a typed line with it

Erudition's. A sign-out isn't answered, a line is sent and refused, so it stands in "Add to inbox" again, and Sign out is pressed once more. `startOver` (`server.js:100`) empties the field and marks the page as out, after which `wouldLose` (`state.js:80`) is false: the browser isn't told to ask. `allArrived` (`capture.js:87`) counts only what fails from then on.

It is wider than the path. Played with a server that runs: a line that was only typed and never sent is gone after the first Sign out, without a question, and so are words typed in a draft's form. The walker says nothing there, since it takes a page without a view for one that was shut out. That is left as it is: whether Sign out should ask for a text that was never sent is a decision about the page.

The open path has the cause `, as Sign out was pressed`. `_signed_out_with` in `oracle.py` gives it only when a sign-out is pending in that tab, the typed text stood in one of its fields as it was pressed, and the page then left by itself. A tab that closes without asking for another reason keeps the plain name, which isn't known.

### New: a page that waits for a text that can be saved

The first random walk of this branch met it, and it fails on the base too. A memory is deleted while it is being changed, the server comes back in a new version, the person goes to a thread and types in a draft. "This page reloads once your text is saved" stands there for the draft, which can be saved; the walker took it for the memory's text, which nothing takes any more. The page tells the two apart (`isOnlyForGone` in `state.js:84`): without the draft it doesn't wait, and once the draft is saved the line goes. The rule (`_comes_to_rest` in `play.py`) now asks whether another text than the one that is gone is still unsaved.

## 2. Each cured rule still finds a real fault

Planted faults, `run.py --teeth --only <words>`:

```
ok    a sync that found nothing writes an account's rules: R2 nothing was done, with harm to an account's settings
ok    a merge takes a rule of the person's own: R2 sync, with harm to an account's settings
ok    a draft is said to be handled elsewhere, and what went with the page before never came: R2 approve, while its answer was on its way
ok    a machine is paired by the day in UTC, just after midnight: R2 code, taken and its pairing is written wrong
ok    a search keeps its hit, also once the person stops typing: R3 search, while its access can't be read
ok    a page waits for the text of a memory that is gone: R4 any, as what was being changed is gone
```

In `tests/test_walks.py`, for the ledger that both walkers share: `test_only_a_sync_that_took_something_in_may_write_the_rules`, two planted faults of the server, and the path `server/push-that-a-change-of-the-page-takes-in.json`. Red once each, in copies of the repo:

- with the right never given: the ledger's test, the path, and the fault "a merge takes a rule of the person's own" (its steps have to hold without the fault);
- with the right given at every look: the ledger's test, and the fault "a sync that found nothing writes the rules".

## 3. and 4. The paths

- Has to hold: `search-hit-that-goes-once-the-person-stops-typing-while-the-access-cannot-be-read`, `push-that-the-page-takes-in-as-it-opens`, `draft-approved-again-while-the-page-before-still-has-it-approved`, `code-typed-at-another-machine-right-after-midnight`, `page-that-waits-for-a-draft-beside-the-text-of-a-memory-that-is-gone`, and the server's `push-that-a-change-of-the-page-takes-in`.
- Open: `open/R1-5.json`, in `known.json` and with its line in the backlog.
- Left out as duplicates of `R2-24`: `R2-23`, `26`, `27`, `28`, `29`, `31`, `32`. Each was played with the cured rule: `it holds now`.
- In the backlog, "A line for the inbox goes unasked" became `R1-5`'s line, and "A draft that is discarded, and an account's settings" is out, since it was this false alarm.

## 5. The saved paths, the planted faults and a random walk

On the last state of the code. The ticket asks for `--walkers 1`; these ran with two, one run at a time, which plays the same paths in half the time.

```
run.py --saved --part 1/3 --walkers 2   110 paths, 0 failed   exit 0
run.py --saved --part 2/3 --walkers 2   110 paths, 0 failed   exit 0
run.py --saved --part 3/3 --walkers 2   108 paths, 0 failed   exit 0
run.py --teeth --part 1/2 --walkers 2   103 ok, 0 WRONG       exit 0
run.py --teeth --part 2/2 --walkers 2   102 ok, 0 WRONG       exit 0
```

Random walks, `run.py --minutes 6 --walkers 1`:

- The first (seed 1798724580) ended red with the new find above, and spent most of its time on making that path shorter: 35 steps on the page.
- The second (seed 1798725142), after that cure: 648 steps on the page and 183 of the server alone, `new failures: 0` for both, exit 0. It met what is known by `R2-6`, `R2-8` and the server's `R4-6`.

## 6. The walker's own tests

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 2 tests/test_walk*.py   655 passed
ruff check erudition tests scripts/walks                             All checks passed!
```

The server's paths, the new one among them, are played by these tests.

## 7. The random walk of 0.28.0

20 minutes with two walkers on `release/0.28.0`, seed 1798727946: 3,323 steps of the page in 81 whole walks and 673 of the server alone in 51, none broke off. 32 known failures, one new:

`R2 | save, as its list leaves out what another program holds`: the owner changes a memory of a work account, another program holds its file, Save is pressed, and that account's access is taken away while the save waits. The page says "This is gone. Your text is still here to copy.", and the memory is there. 0.27.1 fails the same way. Without the loss of access it holds, and a page that only misses a held file says so ("can't be read now"), so the cause is `R2-14`'s, which has this name for a save already. The walker looked at the held file first; now it looks at the access first (`_reason` in `oracle.py`), and the path fails as `R2-14` does, which is known. No path of its own.

## 8. The random walk of 0.30.0

20 minutes with two walkers on `release/0.30.0`, seed 1798734316: 4,661 steps on the page in 106 whole walks and 1,162 of the server alone in 90, none broke off. 48 known failures, one new:

`R1 | on the disk/the page | press sure *`: an account changes a memory of its own, saves it, and deletes it. The walk said that the word it had just typed was gone from the notes. It may be: the person deleted it, and the trash has the text as it was saved. For a deletion the judge asked only which words an answer had brought to the page. After a save the page shows the text from its own field, so no answer had brought it. The judge goes by what stood on the page too now (`_may_go` in `scripts/walks/oracle.py`). 0.28.0 and 0.29.0 give the same wrong alarm. `paths/memory-saved-and-deleted-at-once.json` keeps it: red before, holds now.
