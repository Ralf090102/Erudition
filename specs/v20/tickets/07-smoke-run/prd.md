# 07 smoke-run

0.20.0 as installed, on the real setup, on both machines (the user: "until both machines have upgraded to v20").

## Behaviour

1. **Personal account (Claude-runs, in a personal-account thread on the Mac), in this order:**
   - the declared-inputs text into the vault's note interface under its note types, in the form v20 built (single trigger words, L16, `vN`); the proposal in the shared inbox deleted;
   - pin `erudition_version = "0.20.0"` in the machine manifest, commit and push it at once (an uncommitted pin blocks the vault's next pull);
   - `erudition upgrade`; if uv still finds the old version, `uv cache clean erudition-mcp` and again; `erudition bootstrap --yes`, and `erudition bootstrap --yes --scope <name>` for each work account; `erudition doctor` for each, green;
   - a personal session in a repo whose note declares inputs shows the `always:` lines, and a prompt with a trigger word the hint.
2. **Work account, Mac (Claude-runs):** inputs declared in the three project notes this account may write (D12), as the Stop hook's lint accepts them (`erudition lint` itself runs only in the personal thread, which runs it); a session on Erudition gets the lines and a hint; its thread page's "How it got here" and the project page's Inputs, looked at in the browser.
3. **Windows:** the vault pulled to the pin, `erudition upgrade` (its log ends `DONE:`), `bootstrap` for each account there, `doctor` green, a hint seen. By an agent there when the machine is linked in T3 Code; else the exact commands go to the user.
4. Evidence in `specs/v20/evidence/smoke.md`: no private note name, host name or command from a real thread. Fixes go through a 0.20.x PR with their own tests.
5. The look two weeks later (D11) is put where it will be found: an objective in the project's note with its date and what to measure.

## Files

**May touch:** `specs/v20/evidence/smoke.md`, `specs/board.md`, `specs/v20/plan.md`.

## Depends on

06 merged and released.
