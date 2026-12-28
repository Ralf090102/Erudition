# 17 stalls: eval

GitHub starts a workflow by hand only once the file is on `main`. On the branch `stalls.yml` therefore has a `push` trigger for that branch, which goes out before the merge; a test refuses it there.

## Checks

1. **Claude-runs. It finds what is known:** at 714997bf with the plugin laid over it, each of the four tests falls within 100 seeds, for the reason in the prd's table. At 0.25.0 rows 1, 2 and 4 fall in none of the same seeds, and row 3 for the fifth's reason alone; with the fifth cured, in none. One that isn't found names the pause that is missing, which is added; one that can't be found by any is written into the plugin's docstring as what it doesn't see, and the user is told.
2. **Claude-runs. It is needed:** the same four at 714997bf in 20 runs each under load, five copies at once as in 06: how many fall is written beside.
3. **Claude-runs. It can be played again:** for each test that fell in check 1, the command that its message gives makes it fall in at least 7 of 10 tries.
4. **Claude-runs.** Without `-p stalls` nothing of it is loaded, and the IDs of the ordinary run are those from before plus `test_stalls.py`'s.
5. **Claude-runs.** Tests of the plugin, on Python 3.11 and 3.15 and with xdist: the same seed gives the same pauses for a test that has one thread; no process gets more than 5 s for a test; a program that begins late runs into its caller's time limit; a test that moves the clock, one that has a limit of its own and one that ends its threads get their pauses and end; a pause of the server's process in the walks stands in the message.
6. **Claude-runs.** The five seeds of rule 10: the list of what fell, each with its cause, judged as rule 9 says, cured or in the backlog. Then five other seeds: what they find is marked and in the backlog. A last run over all ten seeds is green.
7. **Claude-runs.** `Stalls` on the branch: its time, under 40 minutes. A test that falls for one pause, on a throwaway branch: red, and the message holds rule 7's three things.
8. **Claude-runs.** `tests/test_release_workflow.py` knows the workflow: a token that can only read, `actions: read` for the small job alone.

## Done when

1 to 8. The runs that are red on purpose stay out of 07's count.
