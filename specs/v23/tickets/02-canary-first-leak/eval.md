# 02 canary-first-leak: eval

## Checks

1. **Claude-runs.** Every case that uses `until_leak` passes, and there are as many cases in the file as before.
2. **Claude-runs.** The same cases on the same machine, before and after, one directly after the other: at most half the time.
3. **Claude-runs. It still sees.** For each case that uses it, with the filter left **on**, `page_leaks` is empty and all states were asked: a stop never comes from something that is no leak. Run once for this ticket, output in the board. Nothing of it stays: `test_the_page_shows_an_account_its_own_and_nothing_else` holds it already.
4. **Claude-runs.** Three filters that leak only in a later state (`off` is one) are still caught.
5. **Claude-runs.** `git diff` shows no change in a test that wants `[]`.
6. **Claude-runs.** After a stop at the first leak the vault, the home and the code folder hold the same files with the same bytes as before it, `.erudition/` and `.git/` left out, as after a full sweep.

## Done when

1 to 6.
