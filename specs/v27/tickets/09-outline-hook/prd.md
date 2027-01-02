# 09 outline-hook (struck on 2027-01-02)

**Not built.** Its trial found 11% less read over all turns, and 15% were asked for (`specs/v27/evidence/outline-trial.md`). What follows is the ticket as it was signed off.

When Claude Code's own Read would open a long note or spec whole, the agent gets the outline first and reads the part it needs.

## Why

The personal account reads the vault with Read, and every account reads specs with it. In the trial of 2026-12-31 an outline saved 31% of what was read for broad questions, with the same facts named.

## First, a trial of a day

Results of Read over 8,000 characters are only 1.6% of what the work account's long sessions read (`evidence/before.md`), and each refusal costs a turn. So check 6 comes first, in wave 2, with a throwaway script as the hook in a throwaway config folder. Only if it passes is the rest built; else the ticket is struck, and the plan says so. The trial also answers whether the hook's `if` matches a file outside the session's folder, as a note of the vault is for a session in a repo.

## Behaviour

1. **A new hook `read`** (PreToolUse, matcher `Read`, limited to `*.md` by the hook's `if`, so that no other Read starts a program; if the trial shows that it misses notes outside the session's folder, by the form of `if` that doesn't).
2. **It steps in** when all of this holds: the file is a note of the vault, or a `*.md` below a `specs/` folder of a git checkout; it is over 6,000 characters; the call names neither `offset` nor `limit`; and it isn't one that always comes whole (07's 13).
3. **Then the call is refused with the outline** (`passages.outline`) and how to go on: "Read a part with `offset` and `limit` (the lines are given), or call Read again as you did to get all of it."
4. **The second call** for the same file passes, in that session and for that agent. After the file has changed the outline comes again.
5. **A work account gets no outline of anything in the vault,** and no word about it: the hook runs before Claude Code's own rules refuse such a Read. It lets the call through to them.
6. **What was given** lies in `.erudition/outlines/<session>.json`, kept as the hints' state is, for a week.
7. **It fails open:** whatever goes wrong, the file is read whole.
8. **Setting it up:** `bootstrap` gives it to work accounts, and it joins `NEW_HOOKS`, so that doctor warns until then. The personal account's hooks are in a file of the vault's that only that account writes: the release's text has the lines to add.

## Non-goals

Outlines for code, for texts outside `specs/` (README, docs), or for what a shell prints; the page; other programs' tools.

## Edge cases

A path with `~`, a relative one, one through a link into or out of the vault; a file that is no UTF-8; a PDF or a folder named `x.md`; a file just under and just over the limit; a file that grows between two calls; a file changed by the session itself; two agents of one session with the same file; a file whose outline is hardly shorter than itself (over two thirds: it is read whole); no session id; a Claude Code that doesn't know `if` (the hook then judges the name itself); an Edit that needs a Read before it (a part is enough, which the evidence shows).

## Files

**May touch:** `erudition/hook_read.py` (new), `erudition/hooks.py`, `erudition/bootstrap.py`, `erudition/doctor.py` (both take a hook for three parts, and this one has a fourth, its `if`), `tests/test_hook_read.py` (new), `tests/test_hooks.py`, `tests/test_bootstrap_scope.py`, `tests/test_doctor_hooks.py`, `tests/test_hook_loads.py`, `tests/test_canary_v6.py`, `tests/operations/outlines.py` (new), `tests/operations/outlines.seen` (new), `specs/v27/`.
**Must not touch:** `erudition/passages.py`, `erudition/server.py`, `erudition/hook_stop.py`, `erudition/hook_start.py`, `erudition/launch.py`, `README.md`, `specs/board.md`.

## Depends on

04, 08 (the same `hooks.py`); v26's 08 on `main`, which changes `bootstrap.py`.
