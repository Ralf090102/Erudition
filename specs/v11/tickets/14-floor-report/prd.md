# 14 floor-report

The user's conditions 1 and 3: the floor with its proof, and the comparison with the version before the changes. Built inline by the coordinator.

## Behaviour

`docs/v11-floor.md`, written for the user (who was away for the build):

1. **Result**: before/after table for `erudition/`, `tests/`, `scripts/` (files, raw lines, code lines, tokens, tests collected, suite time, mutation score, dependencies), and the ratio against the 100x ask.
2. **Why not 100x**: the incompressible parts measured on the final code, each a number: the MCP tool docstrings and signatures, the user-visible message strings (counted by AST: string constants passed to print/raise/return in `erudition/`), the argparse surface (the oracle's size), the `# platform:` branches, and what is left.
3. **The proof of the floor**, stated honestly as evidence and not as a theorem (the true minimum program is not computable):
   - *Line-level*: the mutation result on the final code. A killed mutant is a statement the suite proves necessary. Survivors are listed by function and triaged: equivalent mutant, message text, or a real coverage gap.
   - *Statement deletion*: `specs/v11/delete_probe.py` removes each top-level function and each `if`/`try`/`with`/`for` body's statement in turn (one at a time), runs the tests that cover it, and records which deletions pass. Every passing deletion is either applied (the code got smaller) or explained (logging to stderr, a platform branch not run on macOS, a defensive check behind a "keep" in the fallback record). The floor claim is: no single deletion passes unexplained.
   - *Structure*: the "left, and why" lists from every ticket, merged: each remaining block mapped to the behaviour that needs it.
4. **What changed in behaviour**: the 12 fallback fixes, the legacy removals, any new dependency, each one line.
5. **How it was checked**: the gates, the oracle, CI, the smoke run.
6. **What is still open**, if anything.

## May touch

`docs/v11-floor.md`, `specs/v11/`, `specs/board.md`, and `erudition/`/`tests/` only to apply a passing deletion the probe found (each with the gates rerun).

## Depends on

12; 13 if it finished.
