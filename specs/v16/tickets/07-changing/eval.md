# 07 changing: eval

- **Claude-runs:** route tests for both accounts: change, undo, refused, protected, the personal page on a work thread; fixtures regenerated.
- **Claude-runs:** canary sweep over the three routes: forged and other-account threads get the empty answer; each route's filter broken turns it red.
- **Claude-runs:** `ui_check.py` with new checks: toggle, toast and Undo, "Turn back on", the error toasts, keyboard only, 400 px; axe clean.
- **Claude-runs, real:** with a throwaway config folder (as 06), from that account's page turn a server off; a new thread there has no tools of that server (T5's `/context`); Undo; the next thread has them.
- **Claude-runs, real:** in T3 Code's browser on a throwaway thread, turn a skill off from the page, a new thread's `/context` lacks it, turn it back on, the next has it.

Done when all pass and the full suite is green.
