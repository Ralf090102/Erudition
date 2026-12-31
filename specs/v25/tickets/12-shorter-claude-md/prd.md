# 12 shorter-claude-md

What every session in this repo loads at its start is halved, and no rule is lost. (5,253 words on 2026-12-29, about 5,950 on 2026-12-31, and v25 adds more.)

## Behaviour

1. **The `CLAUDE.md` at the root has at most 3,000 words.** It keeps what a session needs whatever it changes: what the repo is, where the context lives, how tests are run, what is never done, the rules of releasing, and where the other rules stand.
2. **Rules of one part of the repo move beside it,** into a `CLAUDE.md` in `erudition/` (most of today's rules are about its modules), `erudition/ui_static/`, `tests/`, `scripts/` and `.github/`. Claude Code loads such a file when it reads a file of that folder. Whether it does, also for a subagent and in a worktree, is tried first; if not, they become plain texts that the root's file names, with the words that say when to read them.
3. **A rule that a test enforces** shrinks to one line that names the test, when the test's own message says what to do. If the message doesn't, the message gets it.
4. **An explanation** that isn't a rule goes to where it is asked for: the docstring of the module or function, or the evidence that exists already.
5. **The ledger** `specs/v25/evidence/claude-md.md` has a row for each paragraph of the old file: kept, shortened, moved (where to), enforced (by which test), or dropped (why, and only when it isn't true any more). Nothing is dropped for its length.
6. **The files are held to their size** by a test beside those of the code's rules: the root's to 3,000 words, each of the others to 1,500 (`erudition/` 2,000), and all together to 4,800, so that nothing is only moved. The test carries the marker `texts`. Whoever adds a rule shortens another.
7. **The wheel** has none of these files. (Today it would take the one in `ui_static/`; the page's server serves no `.md`.)

## Non-goals

Changing a rule; the user's own global file; `README.md`, `WHY.md`, `DESIGN.md`; a skill for this repo.

## Edge cases

A rule that two parts need (it stands in the root's file); a rule in the file that isn't true any more (it is named to the reviewer, not dropped silently); a builder of another program that reads only the root's file (it names the others); `scripts/what_to_test.py`, for which a `CLAUDE.md` under a folder isn't one of the texts: it becomes one, and its test says so.

## Files

**May touch:** `CLAUDE.md`, `erudition/CLAUDE.md`, `erudition/ui_static/CLAUDE.md`, `tests/CLAUDE.md`, `scripts/CLAUDE.md`, `.github/CLAUDE.md` (all five new), `pyproject.toml` (what the wheel leaves out), docstrings in `erudition/`, `tests/test_code_rules.py`, `scripts/what_to_test.py` and its test, `specs/`.
**Must not touch:** any line of code in `erudition/` that isn't a docstring.

## Depends on

06 to 09, which each add their rules. It is the last change of the repo in v25, in one pull request with 11's.
