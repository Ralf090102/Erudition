# 06 small-fixes: eval

Each of 1 to 8 is brought about on 0.27.0 first and has a check that is red there.

## Checks

1. **Claude-runs.** Page check: a made-up project with 4 done and 20 open says 20 in the sidebar, in its band and in its head. No `.mini` and no `.progress` is on the page, and no text of the form "n of m" or "n/m" stands for objectives in any view.
2. **Claude-runs.** Page check: in every view of `scripts/ui_check.py` the computed face of each button and link in a section's head is that of the words beside it.
3. **Claude-runs.** Page check at 400, 700, 900, 1000, 1280 and 1920 px, with the sidebar open and shut: no two boxes of the band's figures and words overlap. Four-digit figures, too.
4. **Claude-runs.** Page check: names of 30 and of 60 characters stand whole in the panel (nothing is cut: `scrollWidth` isn't greater than `clientWidth`) from 700 to 1920 px.
5. **Claude-runs.** Page check with a group of three, of which the second fullest waits: folded, it shows that thread's title and share. With two waiting it shows the fuller of them.
6. **Claude-runs.** Page check with the keyboard alone: open the list, Enter on its second thread, Back: the list is open and the focus on that name.
7. **Claude-runs.** Page check: two ticks, the first answer held back, then the second; the boxes are read every 20 ms and neither loses its tick. The same after leaving the view and coming back.
8. **Claude-runs.** Page check: a tick that is refused with the folded group opened right after it: the reason stands on the page once.
9. **Claude-runs.** What a release needs (`plan.md`, "What each release needs"), for `release/0.27.1`.
10. **User-checks:** the install of 0.27.1 shows the window on both machines (05, check 7).

## Done when

1 to 9 are green, and `specs/backlog.md` no longer has the six entries that 3 to 8 cure.
