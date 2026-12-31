# 02 steps-document: eval

## Checks

1. **Claude-runs.** A table of what lies on the disk (record, `state.json`, the click's run, the lock) against the document, one row for each state and each edge case of `prd.md`. Each rule of 4 taken out turns a row red.
2. **Claude-runs.** For every row the document's `state` and `why` agree with Home's line.
3. **Claude-runs.** `tests/test_canary_v6.py` has the document: a work account's names no folder, no log line and no other account, in each state, with a canary in the reason and in another account's name.
4. **Claude-runs.** `tests/test_changes.py`: the document's tag changes when any file that it reads changes, and stays when none does. It is among the documents of `test_documents_of_one_look_are_what_each_is_alone`.
5. **Claude-runs.** The route answers a login seen from another machine, `/api/upgrade` still doesn't, and a tab without a login gets neither.
6. **Claude-runs.** The recorded output of `erudition upgrade` with something left to do for two accounts is the same before and after the change to `left_to_do`.
7. **Claude-runs, measured.** Making the document takes under 5 ms on the Mac's built vault of `tests/test_page_speed.py`, in a run and without one. What `Run.goes_on` asks of the system on macOS is left out of the time and told beside it: Home pays it today.
8. **Claude-runs.** A page asks for no more than eight topics at once (`TOPICS_A_QUESTION`) in any view with this one added.

9. **Claude-runs.** The fault of 11 is brought about first, on 0.26.3: a run of doctor by the old version that ends after the new version's check. Then `left` names what the check found, for both accounts, and the session's line has no "version". The same with a run that began before the install.

## Done when

All nine are written down with their output.
