# 07 drafts: eval

- **Claude-runs (browser):** approve, edit then approve, discard, and two ticked at once. After each, the Daily's `## Log` and `## Log (pending)`, the verdict record and the digest state equal what `resolve_pending` leaves for the same request on a copy of the vault.
- **Claude-runs (browser):** Undo inside 6 s: the Daily's bytes never change. Close the tab at 2 s: the action is saved.
- **Claude-runs:** rewrite the draft's line between load and approve: reported `changed`, nothing moved. Remove the check in `resolve_pending`: the test fails.
- **Claude-runs:** resolve it with `erudition pending approve` in between: "Already handled elsewhere", one Log line.
- **Claude-runs:** hold the vault lock past its limit: the draft comes back with the reason.
- **Claude-runs:** `auto_commit` on: one commit for the Daily; off: none.
- **Claude-runs:** hold the vault lock, approve, close the tab, release the lock after 5 s: the Daily has the line and the server then exits. Repeat with Ctrl-C.
- **Claude-runs:** an unreadable Daily gives `failed`, not "Already handled elsewhere".
- **Claude-runs:** each of the four 400 cases changes nothing.
- **Claude-runs:** the existing tests of `resolve_pending`, the MCP tool and `erudition pending` pass unchanged.

Done when pasted on the board and the suite, ruff and mypy are clean.
