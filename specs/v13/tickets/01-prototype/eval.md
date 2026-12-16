# 01 prototype: eval

- **Claude-runs:** a headless browser opens the file and takes a screenshot of each layout × data state (12) at 1440×900 in light and dark, and of each layout at 900 px. No console error; `document.documentElement.scrollWidth <= innerWidth` in all of them.
- **Claude-runs:** with the normal data, the bottom edge of Needs you is ≤ 900 px in each layout.
- **Claude-runs:** Tab reaches every button in layout A (the script lists the focused elements and compares them with the buttons).
- **Claude-runs:** grep of the file for real project, client, account and machine names: 0 hits.
- **User-checks:** the user picks a layout.

Done when the pick is recorded in `plan.md`.
