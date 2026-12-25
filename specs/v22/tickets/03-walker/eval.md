# 03 walker: eval

## Checks

1. **Claude-runs. It finds what is known to be broken.** Ten faults that v21's reviews found and closed are put back, one at a time, each in a scratch checkout (the list, chosen by the coordinator and not shown to the builder, has at least two for each of R1 to R4). The walker finds at least eight within 15 minutes each, and the path it cuts is at most twice as long as the shortest one known by hand.
2. **Claude-runs. It doesn't cry wolf.** Of what its first hour reports, each item is played three times and fails three times, and the coordinator judges ten at random against the rules: at least nine are true.
3. **Claude-runs. The oracle has teeth of its own:** for each of R1 to R4 a broken page (a field cleared, a toast without a write, a marker in an answer, a view that stays old) fails that rule and no other.
4. **Claude-runs. It walks the whole map:** in an hour every action of the map is taken at least 20 times and every disturbance at least 20 times, each with both accounts where both can; what isn't reached is named and has a reason.
5. **Claude-runs. The same seed gives the same walk** on two runs, and a saved path the same end on the Mac and in CI's Linux.
6. **Claude-runs. It cleans up:** after a run, after Ctrl-C and after a kill of the runner, no process and no folder of it is left a minute later; memory of all walkers together stays under 6 GB for the hour.
7. **Claude-runs.** The CI job is green with the saved paths, red with one that fails (shown on a branch), and takes under 5 minutes.
8. **Claude-runs.** `tests/test_walk_map.py` fails for a `data-k` added to a script and not to the map (shown).

## Done when

1 to 8, and `evidence/walker.md` holds the first hour's list and Bombadil's.
