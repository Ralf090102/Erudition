# 02 tiles: eval

## Checks

1. **Claude-runs.** A page check on Home, a project, Settings (each tab) and Memories at 1280 and 560 px, night and day: every `dl.counts dt` is one line tall (its `getBoundingClientRect().height` is at most one line height of the mono label + 1 px). Fails on today's Home and project.
2. **Claude-runs.** The accessible names: Playwright's `get_by_text("Threads working")` finds Home's first tile's hidden name, and the visible `dt` text is "Working"; axe passes.
3. **Claude-runs.** Settings: Appearance, Home and Context window open with "Kept for this account, on this machine."; Account and access, Machines and About don't. The band has three tiles for the personal account, two for an account that can't see the vault's name, none before the home document arrives; no tile reads "Kept for"; Version's `dd` uses the numeral face.
4. **Claude-runs.** The check helpers that find a tile by its words (`band_count` in `scripts/ui_checks/home.py` and the like) match the visible label (`inner_text` of the `aria-hidden` part), and are updated to the new words. `ui_check.py` in full; the 1280/560/400 screenshots of Home, a project and Settings are looked at.

## Edge cases

- The work account's Settings band (no vault tile for an account that can't see it): three or fewer tiles, still one line each.
- A project with no objectives ("None") and never touched ("Never").

## Done when

Checks 1 to 4 pass, check 1 shown failing on the old words.
