# Smoke run: 0.19.0 as installed

## Step 1: personal account

Run 2026-12-22 on the Mac, in a personal-account thread. Output is trimmed to the lines that prove the step. Vault paths other than the ones the ticket names are left out.

**Account.** `scope_info()` says `personal (full vault)`; `CLAUDE_CONFIG_DIR` is unset.

### The `capture` type

Added to `System/note-interface.toml`, and as a row of the type table in `System/Note-Interface.md`:

```toml
[types.capture]
required = ["type", "captured"]
```

```
$ erudition lint > before.txt      # 0.18.3, before the change
$ erudition lint > after.txt       # 0.18.3, after it
$ tail -1 after.txt
1 error, 59 warnings
$ diff before.txt after.txt && echo identical
identical
```

`erudition lint` exits 1 both times, for the one error that was there before.

### The pin

```
$ git commit -m "Pin Erudition 0.19.0; declare the capture note type" -- System/machines.toml System/note-interface.toml System/Note-Interface.md
 3 files changed, 6 insertions(+), 1 deletion(-)
$ git push
   f4f5dac..6d3e994  main -> main
```

A Daily note that a hook had changed meanwhile was left out of the commit.

### The upgrade

`uv cache clean` wasn't needed.

```
$ erudition upgrade
↷ upgrade: installing 0.19.0 (was 0.18.3, pypi)
── doctor ──
✅ version: 0.19.0
✅ access: System/access.lock matches the live table
✅ upgrade: 0.19.0 installed
$ erudition --version
erudition 0.19.0
$ erudition doctor | grep -v ✅
ℹ️ refusals: last 7 days: 70
```

The personal doctor is green, with no warning before or after. The work account's doctor, which `upgrade` also runs, has three warnings: `vault hooks` (one) and `identity` (two). The vault's Log names the same two checks for 0.18.3 earlier the same day. Nothing asked for bootstrap or for access changes.

### A capture from the page

The page was opened with `erudition ui --link` in the preview browser. The line was typed into "Add to inbox" and sent with Enter; times are milliseconds since the page loaded:

```
37691  toast "Added to inbox | Undo"
43695  toast gone
43697  POST /api/capture → 200
```

One note, `00-Inbox/2026-12-22 1847 Erudition 0.19.0 smoke test.md`:

```
---
type: capture
captured: 2026-12-22T18:47:47+08:00
---

Erudition 0.19.0 smoke test
```

- No conflict copy: a search of the whole vault for the name finds this file only.
- The vault's next sync committed it (`07ca8bc`) and it is on the remote; `git status` is clean after it.
- `erudition lint` is still identical to `before.txt`. That alone proves little, because the vault's interface exempts `00-Inbox/`, so lint skips every note there. Judged in memory, with 0.19.0's own `lint_vault` and that one exemption lifted:

```
as configured: linted = False | type = (None, 'capture')
inbox not exempt: linted = True | findings = []
and without 'captured': findings = ["error …: L1 frontmatter has no 'captured' (capture)"]
```

So lint knows the type and applies its rule, but the rule only runs on a capture once it is moved out of the inbox.

A first try wrote nothing. Repeated on a new tab with listeners on the page, the same browser calls caused no `input`, `keydown` or `submit` event: right after a tab opens, the preview browser's typing doesn't arrive. The page never had the line, so this isn't a fault in 0.19.0.

### The roadmap

Erudition's project page: "Roadmap, 19 versions", v19 first and marked building, with its tickets in wave order:

```
01 capture             done
04 commands            done
02 project-objective   done
05 peek                done
03 roadmap             done
06 release             done
07 smoke-run           ready · after 06
```

### A real thread's commands

This run's own thread, opened on the page. Before "Show commands" the Story shows 0 commands, after it 20. The lines were compared with the thread's transcript by hash, so no text is recorded here:

| | Lines |
|---|---|
| Shown | 20 |
| Found in the transcript as its first line | 20 |
| Shown whole | 10 |
| Longer than 200 characters, so cut there with "…" (`LINE_LIMIT`) | 10 |
| Clipped by the page's layout | 0 |

## Step 2: the work account, on the Mac

Run 2026-12-22 in a work-account thread, on the page of `erudition ui --link` in the preview browser. `erudition --version` says 0.19.0 there too. The account may not run `erudition lint` or read the vault's git history, so those two checks were made from the personal account.

### A real work thread's commands

The page of the thread that built v19. Before "Show commands" its Story shows 0 commands; after it, with every event shown, the newest 200 (`COMMANDS_LIMIT`), 7 of them marked "failed". They are 30 different texts, such as `git commit`, `uv run pytest` and `sed`. Each was checked word by word against the lists in `erudition/commands.py`:

```
30 distinct; outside the lists: []
```

No argument, path or package shows in any of them.

### Peeks

| From | Notes opened | Result |
|---|---|---|
| Story | 10, each different | each drawn in 107 to 115 ms; no error, no bullet cut to a letter |
| A project's Links | 1 | drawn; no error |

Every time the view behind stayed where it was, with its address unchanged, and Escape closed the panel. In one of them the focus was checked as well: it went back to the link.

### The roadmap

Erudition's project page as the work account: 19 versions, v19 alone with the filled dot and open, its seven tickets in wave order, nothing that couldn't be read.

### An objective

"Add an objective" on Erudition's project page, which the account may write. The line was added as the last of `### Now`, as `- [ ]` and the text, and the rest of the note was unchanged.

### A capture

Typed into "Add to inbox" and sent with Enter; times are milliseconds since the page loaded:

```
69847  toast "Added to inbox | Undo", no request yet
73481  POST /api/capture → 200, the only one
73570  toast gone, the field empty
```

(The first line is when the check began to look, a few seconds after Enter.) One note, `2026-12-22 1852 Erudition 0.19.0 smoke test, work account.md`, in the account's own inbox folder, not in `00-Inbox/` itself:

```
---
type: capture
captured: 2026-12-22T18:52:19+08:00
---

Erudition 0.19.0 smoke test, work account
```

### In the vault afterwards

| | Commit | What | On the remote | `git status` |
|---|---|---|---|---|
| The capture | `7624df4`, "erudition: stop 2026-12-22 18:52:20" | a new file of 6 lines | yes | clean |
| The objective | `ae3df4d`, "erudition: stop 2026-12-22 18:51:58" | 1 line added | yes | clean |

Both are ordinary commits by Erudition's sync. No conflict copy lies beside the note. `erudition lint` finds nothing new (1 error and 59 warnings, as before step 1); as step 1 says, it skips the inbox, so that says nothing about the capture itself.

## Step 3: the user's checks

**Windows**, from a plain PowerShell on the personal account, as the user pasted it:

```
> erudition upgrade
✅ upgrade: background run at 2026-12-22T19:18:55+08:00: installed 0.19.0
✅ upgrade: 0.19.0 installed (pypi), matches the pin
```

The first line is the last one of the upgrade's own log, with its status `ok` shown as ✅ (`_report_background_run`): the background install worked. A log that ends `DONE:`, which the ticket asks for, isn't something 0.19.0 writes. The second line says the vault there is pulled past the pin.

Closed by the user on 2026-12-22. Two checks weren't reported and are left to them:

- [ ] an Obsidian window with the inbox folder open shows a new capture without a conflict (in the vault, neither of the two captures has a conflict copy beside it);
- [ ] on Windows, `erudition doctor` and the page opening there.
