# v11: how small Erudition can get, and the proof

You asked for the codebase shrunk 100x with nothing broken, the tests cut to the fewest that still account for
everything, the floor proven if 100x is impossible, and a comparison with the version before the changes. This is
that report. The version before is `5a35ca2` (0.11.0); the version after is the v11 branch at release 0.12.0.

## 1. Result

Sizes from `specs/v11/measure.py`: code lines after `ruff format` at 120 columns, without docstrings, comments and
blank lines; tokens from Python's tokenizer on the same text.

| | before (0.11.0) | after (0.12.0) | change |
|---|---:|---:|---:|
| `erudition/` files | 41 | 35 | −6 |
| `erudition/` raw lines | 15,805 | 13,490 | −14.6% |
| `erudition/` code lines | 11,917 | 9,694 | **−18.7% (1.23x)** |
| `erudition/` tokens | 99,062 | 85,830 | −13.4% (1.15x) |
| `tests/` code lines | 17,116 | 18,933 | +10.6% |
| `tests/` tokens | 140,531 | 156,382 | +11.3% |
| tests collected | 1,888 | 2,043 | +155 |
| `scripts/` code lines | 952 | 945 | −0.7% |
| runtime dependencies | `mcp` | `mcp` | none added |
| mutation score (killed / all mutants) | 75.9% (20,380 / 26,866) | 80.4% (18,651 / 23,186), see section 3 | |
| suite time (macOS, quiet machine) | 198 s | 224 s | |

Against the 100x ask: `erudition/` is 1.23x smaller. 100x would be 119 code lines.

The test suite is larger than before, on purpose. A statement-by-statement deletion probe (section 3) found 626
statements whose deletion no test noticed and 407 no test ran at all. Every one of those that was behaviour a user
would see now has a test that fails without it. That took the tests from 17,264 to 18,933 code lines. A smaller
suite (ticket 13, 2,042 → 1,875 tests) was built but is not in this release: see section 6.

## 2. Why not 100x

The measures below are on the final `erudition/` (`specs/v11/floor_measure.py`). Each is part of the behaviour
decision D1 froze (the CLI, the hooks' output, the MCP tools, the files written, the user-visible messages):

| incompressible part | size |
|---|---:|
| the 15 MCP tools' signatures and docstrings (the tools' interface: an agent reads them) | 200 lines |
| lines holding user-visible text (strings passed to `print`, `raise`, `return`, doctor's report, the hooks' stderr) | 810 lines, 19,741 characters |
| `# platform:` branches (git, Windows, Claude Code or Obsidian force each one) | 35 |
| argparse surface (commands, subcommands, options) | 28 lines |

The user-visible text alone is 810 lines, 6.8 times the 119-line budget of a 100x shrink, and it can't shrink
without changing what users read. The remaining ~8,700 lines are the logic that produces that text and those files:
the access model (accounts, zones, the approved lock, deny rules), the git sync and its safety checks, the digest,
the note interface and lint, bootstrap and doctor, the upgrade path. Each block left is tied to a behaviour by the
probe and the mutation run below. So the floor is not 100x; it is close to where the code is now.

## 3. The proof of the floor

The true smallest program with this behaviour is not computable, so this is evidence, not a theorem. Two
checks carry it, each run on the final code, with mutation testing as supporting evidence:

**Statement deletion** (`specs/v11/delete_probe.py`, evidence in `specs/v11/evidence/deletions.md`). Every one of
the 6,234 statements inside a function was replaced by `pass`, one at a time, and the tests that cover it were run.

| | statements |
|---|---:|
| a test failed (or hung): the statement is needed | 5,102 |
| no test failed | 626 |
| no in-process test ran it | 506 (99 run by a CLI subprocess test, 407 by nothing) |

Every one of the 626 and the 407 was triaged and acted on: dead code was deleted (59 code lines, 9,753 → 9,694); behaviour
no test pinned got a test that fails without the statement (each checked by deleting it); the rest are named with
why they stay: a Windows-only branch Windows CI runs, a trailing `return None` mypy requires, a pause between
retries no test can time, an `os.close` whose absence only leaks a descriptor. The floor claim: **no single deletion
passes unexplained.** Per-module tables: `specs/v11/evidence/probe/`.

**Mutation** (mutmut 3.10.0 over all of `erudition/`). Before: 26,866 mutants, 20,380 killed or timed out (75.9%;
`specs/v11/evidence/mutants-baseline.txt`). After: 23,186 mutants, 18,651 killed or timed out (80.4%), 4,136
survived, 382 that no test reaches (`mutants-final.txt`). Both numbers come from one mutmut process running for about
17 hours. A later 17-hour run of the same kind (the ticket 13 check, section 6) produced false kills late in the run: 23 of
24 sampled "killed" mutants survived when rerun alone. So treat both scores as upper bounds. The before-to-after
direction is consistent with the probe, which added a test for every user-visible gap it found, but this report does
not rest the floor on the mutation numbers.

**Structure.** Every ticket's "looked at and left, and why" list (`specs/v11/evidence/reports/`) maps each block
it kept to the behaviour that needs it; the probe's per-group reports do the same for every statement it flagged.

## 4. What changed in behaviour

The sanctioned changes (decision D10 and the "or better" of D1), each test-first:

- **The 12 fallback fixes** from `docs/fallback-audit.md`: failures that used to be swallowed now surface. A Stop
  whose unsafe-line scan can't run holds the commit and says so; the git guard names an unreadable hook payload (and
  blocks it for a work account); a scoped Stop with no upstream holds the commit; an unreadable lock makes an
  unknown transcript foreign, not personal; the memory mirror refuses on an unreadable manifest and lock; a personal
  Stop's sync, commit, push and lint failures reach `systemMessage`; `git grep` failing (or killed) skips the sync
  with a warning instead of reading as "no conflicts"; an unreadable session-start note, plan or Daily is reported
  instead of read as empty; a scoped hook with no vault prints why; a SessionEnd without a session id says so.
- **Legacy removed** (D2): the 0.6.x `[scopes]`/`scope_config_dir` readers and `access migrate` (a 0.6.x vault gets
  one error naming 0.11.0 as the last version that migrates it), the `erudition scope` aliases, the 0.7.3 lock
  compatibility test, and upgrade handling for versions before 0.10.
- **Bugs the probe found, all present in 0.11.0, fixed:**
  1. After the vault moved, the deny-rule refresh said "no change", so the new vault path was never denied to a
     work account.
  2. A personal SessionEnd refreshed deny rules for the project folder, not the configured vault.
  3. Scoped hooks took the vault from an `erudition.toml` in the working folder, which the session can write.
  4. A `[hosts]` entry that isn't a table crashed every command instead of naming the problem.
  5. One note that isn't valid UTF-8 made every search fail.
  Smaller leftovers are in `specs/backlog.md`.
- **Two derived files differ in bytes:** `digest-state.json` no longer writes `"last_run": null` before the first
  backfill (nothing reads it), and the deny-rule record's fingerprint now includes the vault path (every install
  recomputes its rules once after the upgrade; `settings.json` changes only if the rules differ).
- **No new dependency.** Every candidate (`filelock`, `tomlkit`, …) was tried by its ticket and dropped: each added
  more than it removed or changed a byte the files or messages depend on.

## 5. How it was checked

- The full suite on macOS before every merge, and on Windows, macOS and Linux in CI before the release.
- `specs/v11/oracle.py check`: the 15 MCP tools' names, descriptions and schemas, and the `--help` of every command
  and subcommand, byte-identical to 0.11.0's (`oracle: identical`).
- `specs/v11/oracle.py strings`: every string constant that changed is accounted for in its ticket's report.
- ruff and mypy clean; the release check and the wheel build.
- After the release: a clean install from PyPI and the temp-vault smoke (`bootstrap`, `doctor`, the hooks, the
  MCP tools over stdio).

## 6. What is still open

- **The smaller test suite (ticket 13).** A suite of 1,875 tests (from 2,042; 3.5% fewer test tokens) is on branch
  `v11/13-integration`. Its coverage is no worse per module and it keeps the 38 tests earlier evals name, but the
  check that it kills every mutant the full suite kills did not complete: the 17-hour mutation run gave false kills
  (section 3), and a clean rerun would have taken about another day. 0.12.0 ships the full suite. Finishing ticket 13
  needs a mutation run that can be trusted first, which on this machine means one fresh process per module, about
  20 hours. It is in `specs/backlog.md`.
- **The 100x ask.** Not reachable without changing what users read (section 2).
- **Probe leftovers** in `specs/backlog.md` ("From the v11 deletion probe"): `_toml_string` with a newline,
  `resolve_pending`'s trailing newline, prescan skipping unreadable files without a word, and the guard's double-`cd`
  refusal.
- **For you, after the release:** pin 0.12.0 on your real vault and run `erudition doctor` from the personal account,
  on the Mac and on the Windows machine. CI covers Windows, but not your hooks and vault on it.
