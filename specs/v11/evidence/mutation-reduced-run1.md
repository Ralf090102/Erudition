# v11 ticket 13: the reduced suite's mutation run (not trusted)

Verdicts: `mutants-reduced-run1.txt`. Compared against K with `specs/v11/compare_mutants.py`.

## Suspicious reruns (2026-12-13)
- erudition.render.x__text__mutmut_5: full suite kills (test_render_current.py::test_snapshot); reduced suite kills (test_snapshot, test_hook_writes_and_injects_current). Not an escape.
- erudition.access_cli.x__header_key__mutmut_14: full suite kills (test_access_cli.py::test_approve_prints_one_line_per_change); reduced suite kills (12 failures in test_access_cli.py). Not an escape.
Both "suspicious" verdicts came from the mutmut run under load; method: scratch copy of mutants/, MUTANT_UNDER_TEST=<name>, pytest with the [tool.mutmut] deselections.
- erudition.dailynote.x__body__mutmut_3: reduced suite kills (test_access_cli.py::test_purge_apply_asks_then_removes_the_tags_and_keeps_every_note), deterministic: the same test passes with no mutant active.
- erudition.interface.xǁInterfaceǁdaily_path__mutmut_16: reduced suite kills (test_bug_sweep_v4.py::test_resolve_pending_keeps_what_it_wrote_when_a_later_file_fails), deterministic: passes with no mutant active.
## Run 1 (one mutmut process, 17 h) has false kills
- 460 mutants survived the full suite but read killed here. Kills median 2.8 s vs 0.34 s for the rest; the last ~1,300 mutants (largest test selections, mutmut orders by estimated time) had 0 survivors.
- config._file_data__mutmut_13 survives alone (plain pytest on mutmut's selection, and `mutmut run <name>`). 23 of a 24-mutant sample of the 460 survive a mutmut rerun with 4 children.
- Ruled out: the suite run twice in one process (1,850 passed both), 4 concurrent copies of the 439-test selection (all pass), leftover tmp/processes.
- git_utils._git_retrying_lock__mutmut_9 (`or` -> `and` in the retry exit): hangs the reduced suite alone (25-min alarm), as the full suite's timeout. Caught.
- Action: run 2, one fresh mutmut process per module (mut_by_module.sh), then spot-check late kills.
