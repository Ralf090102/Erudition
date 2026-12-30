# 06 release-26-2

0.26.2 goes out on the new way, and its times say whether the goal holds.

## Behaviour

1. One pull request, `release/0.26.2`, holds ticket 05 and the version (D2). A fresh reviewer reads it while its checks run.
2. After the merge the Release run follows, then PyPI, `erudition pin 0.26.2`, a Log line, and a word to the user to press Install.
3. The macOS run follows by itself (04).
4. `specs/v24/evidence/times.md` sets each step beside 0.26.1's, as GitHub wrote them down.
5. When a target is missed, the evidence says which step took the time, and the user hears it.

## Files

**May touch:** `erudition/__init__.py`, `README.md`, `specs/`, and what 05 names.

## Depends on

01 to 05.
