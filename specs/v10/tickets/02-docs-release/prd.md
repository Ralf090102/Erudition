# 02 docs-release

## Behaviour

- README, Transcript digest section:
  - the `# summarizer = …   (default)` line shows the new default, `claude -p --model haiku --no-session-persistence --safe-mode --tools=`;
  - one sentence under it: setting `summarizer` replaces the whole command, so a vault that wants the old environment sets it without `--safe-mode --tools=`;
  - the *No recursion* bullet says the default summarizer runs in safe mode with no tools (`--safe-mode --tools=`): user, project and plugin customizations (CLAUDE.md, skills, MCP servers, hooks, plugins) don't load, while admin-managed policy settings, the hooks of managed plugins and permissions still apply; every tool stays disallowed as before. Its clause "the `git-guard` and `ticket-gate` guards stay on" is qualified: they are user hooks, so they run only for a custom summarizer without `--safe-mode` (with no tools, nothing they guard can happen);
  - one line on doctor's `summarizer` check: it fails when the installed `claude` lacks an option the default summarizer passes, and warns for any other option its `--help` doesn't list.
- README Bootstrap and doctor section: no change. Its check-ID list is a sample ending in "…" that points at `CHECK_IDS`.
- README Status line: "0.11.0 drafts session lines with a prompt chosen by an eval of the summariser, in safe mode."
- No public text quotes eval case content, labels, scores of named sessions, or the maintainer's vault or machine names. The README may say the prompt was picked by a private eval; it gives no numbers.
- Release: after 01 is merged to `main` and 03 steps 1–2 have passed, a PR from `release/0.11.0` that only sets `__version__` to `0.11.0` (README Releasing); merged when green; the Release run for its merge SHA says `releasing 0.11.0`.

## Non-goals

- WHY.md: no change unless the README edit needs a "why" a reader would ask for (the safe-mode choice is a measured default, recorded in this plan).
- Documenting the prompt text in the README.

## Data, state, persistence; UI states; edge cases

n/a: documentation and a version bump.

## Files

**May touch:** `README.md`, `WHY.md` (only as above), `erudition/__init__.py` (release PR only).

**Must not touch:** any other file under `erudition/`, `tests/` except `tests/test_readme_examples.py` if a README example it parses changes.

## Depends on

01; 03 steps 1–2 before the release PR.
