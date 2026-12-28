# 17 stalls: eval

## Checks

1. **Claude-runs. It finds what is known:** at 714997bf with the plugin laid over it, each of the four tests falls within 20 seeds, for the reason in the prd's table. At 0.25.0 none of the four falls in 100 seeds. One that isn't found names the pause that is missing, which is added; one that can't be found by any is written into the plugin's docstring as what it doesn't see, and the user is told.
2. **Claude-runs. It is needed:** the same four at 714997bf in 20 runs each under load, five copies at once as in 06: how many fall is written beside.
3. **Claude-runs. It can be played again:** for each test that fell in check 1, the command that its message gives makes it fall in at least 8 of 10 tries.
4. **Claude-runs.** Without `-p stalls` nothing of it is loaded, and the IDs of the ordinary run are those from before plus `test_stalls.py`'s.
5. **Claude-runs.** Tests of the plugin: the same seed gives the same pauses; no test gets more than 5 s; a test that moves the clock, one that has a limit of its own and one that ends its threads get their pauses and end; a pause of the server's process in the walks stands in the message.
6. **Claude-runs.** The five seeds of rule 8: the list of what fell, each with its cause, cured or in the backlog. After that five other seeds on the same tree: green.
7. **Claude-runs.** `Stalls` by hand on the branch: its time, under 40 minutes. A test that falls for one pause, on a throwaway branch: red, and the message holds rule 5's three things.
8. **Claude-runs.** `tests/test_release_workflow.py` knows the workflow, with a token that can only read.

## Done when

1 to 8.
