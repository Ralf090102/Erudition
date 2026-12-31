# 04 server-away

What the page says while its server is away is true in every tab, and the same wherever it is said. This cures two entries of the backlog's "Updates, rare".

## The faults

- **A tab that didn't see the install begin** says "Erudition has stopped" while an install replaces the server. It can't know why nobody answers, and says it all the same.
- **After 90 seconds** the bar says "Erudition has stopped", while Home still says "Installing 0.27.1. This page comes back by itself."

## Behaviour

1. **A tab that doesn't know why** says what it sees: "Erudition doesn't answer. This page is from 09:41 and comes back by itself." This replaces "Erudition has stopped" in every sentence of the page: the bar, a tab without a login ("Erudition doesn't answer. Run `erudition ui` again."), and why something wasn't saved ("Not saved: Erudition doesn't answer."). A page seen from another machine says it this way already.
2. **A tab that saw the install begin** says "Installing 0.27.1. This page comes back by itself." for the first 90 seconds, as today.
3. **After 90 seconds** it says "Erudition hasn't come back since the install of 0.27.1 began. Run `erudition ui` again.", with the ending that `again()` gives for a thread's page or another machine's. The bar, Home's and Health's line and the window have these words, and those of 2, from one function; the window leaves out what its title says already. The page goes on trying and comes back by itself when a server answers.
4. **The 90 seconds** count from the server's last answer, as today.

## Non-goals

Telling a hidden tab that an install began; finding out why a server is gone; the two other entries of "Updates, rare".

## Edge cases

A server that comes back for a moment and goes again; a tab shown, hidden and shown again while the server is away; another program at the address (that sentence stays); a tab without a login.

## Files

**May touch:** `erudition/ui_static/server.js`, `health.js`, `waiting.js`, `installwindow.js`, `app.js`, `README.md`, `tests/test_ui_static.py`, `scripts/ui_checks/`, `scripts/walks/`, `specs/`.
**Must not touch:** `erudition/*.py`.

## Depends on

03: the window says it too.
