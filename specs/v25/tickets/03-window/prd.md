# 03 window

A small window in the lower right corner of the page shows the steps of an install.

```
Installing 0.27.1                0:07
✓ Publisher checked              0.4 s
✓ Downloaded                     1.1 s
✓ Installed beside 0.27.0        2.3 s
• Checking that it works
○ In use
○ Page restarted
○ Tidied up
                                 Hide
```

The drawing: [window.html](../../design/window.html).

## Behaviour

1. **It opens by itself** in the tab where a yes to Install, "Go back to …" or "Try again" was answered with "installing", a work account's too: it may install. The focus goes where it goes today, to the line about the version, and not into the window.
2. **Everywhere else** the line "Installing 0.27.1. This page comes back by itself." has the button "Show steps" beside it, on Home, under Waiting and in Health, as long as the document has steps. That is every tab in which nobody pressed: others of this machine, a work account's, a page seen from another machine, and a run started in a terminal. In a tab whose window is open the button isn't there.
3. **What it shows,** from top to bottom:
   - the title: "Installing 0.27.1" or "Going back to 0.27.0", with the time since the run began at the right, counted each second. A page seen from another machine has no running time, since the two clocks can differ
   - the steps in the plan's order. A finished one has a tick and its seconds, the one at work a dot, one to come a ring and muted text
   - one line below them when there is something to say (4, 5)
   - "Hide"

   | Key | At work | Finished, and to come |
   |---|---|---|
   | `published` | Checking who published it | Publisher checked |
   | `fetched` | Downloading | Downloaded |
   | `installed` | Installing beside 0.27.0 | Installed beside 0.27.0 |
   | `installed`, `again` | Installing once more, without uv's cache | Installed beside 0.27.0 |
   | `checked` | Checking that it works | Checked that it works |
   | `in use` | Putting it in use | In use |
   | `page` | Restarting this page | Page restarted |
   | `tidied` | Tidying up | Tidied up |
4. **While the server is away** the window stays as it last was, and the line below says "This page comes back by itself.", which with the title is what the bar and Home's line say. Nothing is ticked that the page wasn't told. The calm bar at the top isn't shown in this tab as long as the window is open, since both would say the same. After 90 seconds it says what 04 says.
5. **While the reload waits for a typed text** the line below says "This page reloads once your text is saved." The bar at the top says so as today.
6. **When it worked,** the page has reloaded in the new version and the window is there again. The run still tidies up then, for a second or two: "Installing 0.27.1", with "Tidying up" at work. Then "0.27.1 is in use", every step ticked, the time of the whole run. It takes the place of the message "Erudition 0.27.1 is in use now."
   - Nothing left to do: it closes by itself 6 seconds after it said so. While the pointer or the focus is in it, it stays, and the 6 seconds begin again once both are out.
   - Something left to do: a line for each account ("To do: `erudition bootstrap`, since …") with "Copy command" for the owner, and it stays until "Close" is pressed.
   - Without steps (an install that 0.26.x made) there is no window, and the message comes as today.
7. **When it failed,** the window stays: "0.27.1 wasn't installed", or after going back "0.27.0 isn't in use again", the step that failed with a cross and the word "failed", the steps after it as to come, the reason, and "0.27.0 is still in use." Below it "Try again", which asks its question in place as the line's does, "Copy details", and "Close". On a page seen from another machine it has "Close" alone, and a work account's has no "Try again" after going back, as today. Without steps (the run refused before it wrote any, or none could be written) it has the title, the reason and the buttons.
8. **Hidden** means hidden for this run in this tab, over the reload too. How it ended is then told by a message at the foot: as today when it worked, and "0.27.1 wasn't installed." with "Show steps" when it failed. "Show steps" stands beside Home's and Health's line about a failure for as long as that line does, in a tab that is opened later too. A tab whose window never opened is told the end as today.
9. **It keeps up:** as long as the server answers, a step stands in the window at most 2.5 seconds after it stands in the record. (The page asks once a second, and the server may answer from a look that is a second old.) The document `install` is followed (`live.js`) only while Home's line is `installing`, `failed` or `not back`, or the window is open. It is loaded without the pause of 1.5 seconds between two loads that other documents have.

## Look

- 320 px wide, 16 px from both edges. Under 600 px it has the page's whole width at its foot. Ground `surface`, a 1 px `border`, 8 px corners, 16 px padding, no shadow. Never higher than the page: a long content scrolls inside it.
- The title and the step at work in 600, the steps in the text face, times in mono at the right edge, what is to come in `text-muted`.
- Red (`error`) for the failed step and the reason alone. The dot of the step at work is in the text's colour. No filled button.
- It comes in as a toast does (calm, 220 ms), once. Nothing in it moves but the seconds, and with reduced motion it doesn't come in either.
- Below the toasts, the peek and the open rail with their scrims. A toast and the window never cover each other: where they would meet, the toasts stand above it. At the foot of a narrow page the view can be scrolled until its last line stands above the window.
- `DESIGN.md` gets the component "Install window", `DIRECTION.md` nothing.

## Keyboard and screen reader

- A region named by its title, no dialog: the page stays usable. It comes after the view in the order of Tab.
- Escape inside it is "Hide" while it runs and "Close" once it has ended. The focus then goes to "Show steps" when the view has it, else to the view's title.
- Each step says its state in words that are only heard ("done", "at work", "to come", "failed").
- Told by itself, once each: that it began, that it failed with its reason, that the version is in use. Not each step.

## Non-goals

A percentage; Cancel; a window that can be moved; a sound or a message of the system; an explanation of what a step does.

## Edge cases

Two tabs of one login that both press Install; the tab closed during the run and opened again; "Hide" pressed while the server is away; an install that begins while the window still shows the last one's failure (the window goes on with it, whoever began it; one that went because there was nothing left to show doesn't come back by itself); going back to a version without the window (its page finds the version it waited for under the key `installing`, whose form stays); a run that ends before the document was loaded once; the tab shown again in the middle of a run (`onShown` in `state.js`, never a listener of its own); a login that ends or loses its access during the run (nothing of the window may stay); the peek or the rail open when it fails; a version number of 12 characters; a reason of 400 characters.

## Files

**May touch:** `erudition/ui_static/` (`installwindow.js` and `installwindow.css` new; `health.js`, `waiting.js`, `server.js`, `live.js`, `app.js`, `state.js`, `toasts.js`, `index.html`, `style.css`, `views.css`, `home.css`), `erudition/ui.py` (only the list of the page's files), `DESIGN.md`, `README.md`, `CLAUDE.md`, `tests/test_ui_static.py`, `tests/update_world.py`, `scripts/ui_checks/`, `scripts/walks/`, `specs/`.
**Must not touch:** `erudition/upgrade.py`, `erudition/versions.py`, `erudition/updates.py`, `erudition/themes.py`, `DIRECTION.md`, `tokens.css`.

## Depends on

02.
