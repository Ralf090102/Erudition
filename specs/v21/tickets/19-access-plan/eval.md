# 19 access-plan: eval

## Checks

1. **Claude-runs.** Recorded before the change: output, exit code and every written byte of 40 runs of the three commands over built vaults (first approval, no change, a wider and a narrower grant, offers taken and refused, a hit, `--yes`, a "no" at each question, a broken manifest). The same after it.
2. **Claude-runs.** A plan writes nothing: every file's bytes and times before and after.
3. **Claude-runs.** The manifest or the lock changed between plan and apply → `Changed`, nothing written; two applies at once → one wins, the other is `Changed`; killed after each write, then `approve` → the end state of an unbroken run.
4. **Claude-runs.** `gains` and `losses` against `access.decide` asked for every note before and after, on 50 random tables. A broken variant that forgets `deny` fails it.
5. **Claude-runs.** From a work shell: the plan functions, `apply`, and `python -c` with the module are refused; `scripts/attack.py` passes.

## Done when

1 to 5 pass, 2 to 5 shown failing first. A fresh security review of the diff before the merge.
