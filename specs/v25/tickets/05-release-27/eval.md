# 05 release-27: eval

## Checks

1. **Claude-runs.** The real install of `prd.md` 1, three times: no step stands in the window before it stands in the record, none more than 2.5 seconds after it while the server answers, and the record agrees with the marks of the table within a second. After the reload every step is ticked and the window closes by itself. The table of times goes into `specs/v25/evidence/`.
2. **Claude-runs.** Going back, and a version whose check fails: the window, the exit code and what is in use agree.
3. **Claude-runs.** An install takes no longer than with 0.26.3: five runs of each, in turns, on the Mac. The middle values differ by less than the runs of one version among themselves.
4. **Claude-runs.** 0.26.3 (from PyPI) installs the build in a temporary home with its page open: it looks as today, the new page comes back, and no empty window opens. Then the build goes back to 0.26.3.
5. **Claude-runs.** Doctor and `erudition upgrade --check` say the same as before in a home with a `steps.json`.
6. **Claude-runs.** The Release run for the merge says "releasing 0.27.0" and is green, PyPI has it, and `Daily Mac` on `v0.27.0` was read.
7. **User-checks, each machine:** at 0.27.1, press Install and watch the window until it closes. Does it say what you wanted to know?

## Done when

1 to 6 are written down with their output. 7 is asked with 0.27.1 and holds up nothing: what the user finds there is polish of 03.
