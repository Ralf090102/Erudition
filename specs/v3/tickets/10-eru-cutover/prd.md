# 10 eru-cutover

## Behaviour
Applied in the Eru vault after the user publishes 0.5.0 (the edits that are harmless on 0.4.3 may land earlier; noted per item):

1. `System/machines.toml`: `erudition_version = "0.5.0"`; `[automation]` with `enabled = true`, the allowlist (every folder under `D:\GitHub` with a project note, excluding Eru), `deny_terms` from the user (empty until they give client names; the user must fill this before the Mac runs it). Lands with the upgrade.
2. `System/note-interface.toml`: `[types.daily] optional_sections = ["Log (pending)"]` so lint doesn't flag the section. Harmless early.
3. `System/Global-Claude-Setup/settings.fragment.json`: `SessionEnd` → `erudition hook session-end`. Harmless early (0.4.3 prints `{}`).
4. `skills/eru-session-end`: first step calls `list_pending`, shows the drafts with the session's own events, and resolves them in the same reply (approve all / edit / discard). `skills/eru-daily`: mentions pending lines if the nudge shows any.
5. `System/Note-Interface.md`: the pending section and the `auto:session@` / `auto:git` lines documented.
6. `erudition bootstrap` + `erudition doctor` on wingoat11; Mac follows in Eru Phase 10.

## Non-goals
Mac setup (Eru Phase 10); the 4-week success test (tracked in Eru's `Eru.md` objectives).

## Files
May touch: the Eru files above. Must not touch: other Eru notes.

## Depends on
09 and the user's publish
