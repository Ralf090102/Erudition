# 03 model-test

**Goal:** a Hypothesis `RuleBasedStateMachine` (`tests/test_model_concurrency.py`) that drives every Erudition writer concurrently against a temp vault and checks the invariants after each step. Shape (threads vs processes) follows 01's Amendment.

**Rules:** `append_log_line`, `write_note`, `append_to_note`, `str_replace_in_note`, add and resolve a pending line, a `memory_sync` mirror run, and a Stop-hook sync (commit + push to a bare remote). Each step runs a batch of 2–4 writer rules at once; the Stop sync always runs alone in its own step, after the batch before it has returned.

**Invariants (checked after every step):**
- every write the tool acknowledged is in its file (the model keeps the expected content);
- no `.erudition/*.lock` file remains once all writers return;
- `## Log` holds no duplicate `^id`;
- after a Stop sync that ran alone, the working tree is clean and the remote has the commit;
- a reader (`read_note` on the Daily note) running during a write batch always sees a complete file: it parses, and its `## Log` is a prefix-or-superset of the last committed one (this is the trigger for 08);
- the memory mirror target equals the source set.

**Settings:** CI profile `max_examples=50`, no deadline; a local `deep` profile (500) selected by `HYPOTHESIS_PROFILE=deep`. `hypothesis` joins the dev extra.

**A failure found here** is fixed in 02 (lock) or triggers 08 (atomic writes) by Amendment, never patched inside this ticket.

**Non-goals:** obsidian-git; the Obsidian app.

**May touch:** `tests/test_model_concurrency.py`, `tests/conftest.py` (profiles), `pyproject.toml` (dev dependency). **Must not touch:** `erudition/`.

**Depends on:** 01, 02.
