# v18 ticket 07: smoke run (0.18.3)

## 1. Personal account: pin, upgrade, doctor (2026-12-22, Mac)

Run in a personal-account T3 thread. `System/machines.toml` pinned to `erudition_version = "0.18.3"` (vault commits `eac2341`, merge `ee9bc60`; origin had moved the pin to 0.18.2 from another session, so that line conflicted and 0.18.3 was kept). The Mac vault had been 17 commits behind: the 0.18.0 pin was never committed (an access file the work account's Stop hook won't commit) and blocked every pull, which is what "Vault sync failed" meant. Committed, merged and pushed; `main` matches `origin/main`.

```
$ erudition upgrade
↷ upgrade: installing 0.18.3 (was 0.18.0, pypi)
❌ upgrade: install failed (cause: Because there is no version of erudition-mcp==0.18.3 and you require erudition-mcp==0.18.3, we can conclude that your requirements are unsatisfiable.); restored 0.18.0
```

uv's cached index was stale (PyPI listed the files). After `uv cache clean erudition-mcp` the retry installed 0.18.3; `erudition bootstrap` and `erudition bootstrap --scope tuncarp` brought the merge guard, the scoped hooks and the work `CLAUDE.md` up to the merged templates.

```
$ erudition --version
erudition 0.18.3
$ erudition doctor            → every line ✅, version 0.18.3, exit 0
$ erudition doctor --scope tuncarp → ✅ except ⚠️ vault hooks (by design: the vault's own hooks skip a work session by CLAUDE_CONFIG_DIR) and ⚠️ identity (personal git email in one work repo, personal gh login: the user's call), exit 0
```

## 2. Mac, work account: the walk (installed 0.18.3, `erudition ui --link`)

A Playwright walk of the real page (`scratchpad` script, not kept) at 1280 and 400 px, night and day: Home, this thread's page, two real threads (`04e4302f…`, the macOS-CI thread), the Erudition and Libra projects, the six Settings tabs, Memories, Search ("erudition"), the Erudition note, Log and Health. 60 view × width × appearance, checked for: sideways scroll, a background image (the grid), a tile label on two lines, a ridge box other than the limit, a compaction and now, a note or project link outside the account's zones and read-only paths, and at 1280 px 05's `red_uses` with `RED_ALLOWED` and the one-filled-action count.

| Check | Result |
|---|---|
| no sideways scroll | pass, every view |
| no grid | pass, every view |
| ridge boxes | pass: COMPACTS AT, COMPACTED ×3, NOW on Home's fullest thread; steps are dots |
| red only where DIRECTION.md lists it; ≤ 1 filled action | pass, every view, night and day |
| nothing personal (work account) | pass: every note and project link sits in the account's seven folders or its read-only paths (`System/Note-Interface.md` came up in search, which the account may read) |
| console errors from the page | none (two 403s in a first pass came from the walk's own unauthenticated `fetch`) |
| tile labels on one line | **fail on Health**: "Note errors" wraps at 1280, night and day. Fixed on `fix/v18-smoke`: the label is "Notes", read out as "Errors in notes"; `check_every_tiles_label_fits_one_line` now walks Health and Log too and failed first on `[['FAILED', 1], ['WARNINGS', 1], ['NOTE ERRORS', 2], ['MACHINES', 1]]` |

## 3. v17's step 4: a real Compact, a server off and on (user's go-ahead, 2026-12-22)

On a throwaway T3 thread made for it ("Throwaway: v18 smoke Compact target", work account):

```
before: Compact
compacted seen after 14s: Compacts by itself at 367k. | Compact | Compacted
```

"Compacted" is the page's own reading: the thread's `compactions` rose after the press.

Server round trip on the same page, Connected servers opened: `claude_ai_Claude_Data, server` switched off (`aria-checked` false), then "Turn back on" (true). The work account's `settings.json`:

```
before 82590fd297ee2923b758a293f1ac5f2d9524c009d86f25af759122f2ff419040
after  82590fd297ee2923b758a293f1ac5f2d9524c009d86f25af759122f2ff419040
cmp → BYTE-EQUAL
```

## 4. Windows (User-checks, 2026-12-22)

`uv tool install --force erudition-mcp==0.18.3` in a plain PowerShell: "Resolved 33 packages … Installed 33 packages", no error. `erudition doctor` on wingoat11 then said:

```
❌ version: 0.18.3 installed, the vault expects 0.18.2 → …
```

0.18.3 is installed. The failure is the Windows vault (`D:\GitHub\Eru`) not yet pulled past the 0.18.3 pin (vault commit `eac2341`, pushed). It isn't a fault in Erudition: a `git pull` there clears it. Closed by the user's call with that pull left to do; the page opening on Windows wasn't checked.
