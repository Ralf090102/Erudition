# 03 moments: eval

## Checks

1. **Claude-runs.** The five operations at every moment in the four ways, on the Mac. The discarded draft that comes back is found at the moments that `evidence/trial.md` names, and stands in `KNOWN` with ticket 05.
2. **Claude-runs: the tool can find each kind of fault.** Seven small operations made wrong on purpose, one for each rule R1 to R7 (writes a note in place; changes a second note; says "written" before it is; counts twice when done again; leaves a temp file; makes the vault's folder; puts a word into an account's file). Each is found by its rule and by no other, in the way meant for it. An eighth, right one is green. Two more start a git and open a database on the full disk: both fail there by themselves, on Linux and on the Mac.
3. **Claude-runs.** Half a file: an operation that writes in place is found although it never dies between two events.
4. **Claude-runs.** R12: a new function with `Path.write_text` in the package, in no operation and not in `NOT_PLAYED`, is red, by name and line. So is an entry of `NOT_PLAYED` whose function is gone, and a list of seen functions with one line taken out. The same result with one worker, with four, and with the run in two parts.
5. **Claude-runs.** The command of 6 in `prd.md` plays one moment alone, in under 3 seconds on the Mac, and finds the same.
6. **Claude-runs.** Twenty runs in a row on the Mac, and five on GitHub's Linux and Windows each, give the same result, moment for moment.
7. **Claude-runs.** The measurement, and what comes out of it for all operations. The pull request's run on Linux beside the one before it.
8. **Claude-runs.** The daily run on Windows was started once by hand and ran all moments; `Daily Mac` on the branch too, with its time.
9. **Claude-runs, in the run itself.** No play touches anything outside its own folder: the home and config of the machine that runs it have the same files and times before and after.

10. **Claude-runs.** `hook_speed.py --beside` with 0.30.0 on both sides, three times on the quiet Mac: the difference that it finds between the two is under 2 % for each hook. If it isn't, the rounds are raised until it is.

## Done when

All ten are written down in `evidence/moments-cost.md` and `evidence/moments.md`, and the time fits D12 or the user said how to go on.
