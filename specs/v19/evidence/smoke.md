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
