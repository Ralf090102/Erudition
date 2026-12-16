# 03 health

Doctor results stay in `.erudition/`, which git ignores, so no machine can see another's. Each machine publishes a small summary the vault's own sync carries.

## Behaviour

1. New module `erudition/health.py`:
   - `publish(vault, manifest, manifest_path, now) -> Path | None` writes this machine's summary from its cached doctor results;
   - `read_all(vault, manifest, manifest_path, now) -> list[MachineHealth]`, one entry per `[hosts.*]` section, this machine first, then by name.
2. The file is `health/<host>.json` beside the manifest (`System/health/<host>.json` by default):

   ```json
   {"schema": 1, "host": "my-laptop", "erudition": "0.13.0",
    "accounts": {"personal": {"checked_at": "2026-12-16T08:00:00Z", "failed": ["host"], "warned": ["version"]}}}
   ```

   Check IDs only. No detail, no fix text, no path, no vault name.
3. `erudition doctor` publishes after it writes its cache, under the same conditions. A failed publish is one line on stderr and changes neither the exit code nor the `--json` output on stdout.
4. `publish` writes nothing (returns None) when git sync is off, when the manifest has no section for this host, or when the only difference from the existing file is a `checked_at` less than 24 hours newer. This keeps doctor runs from making a commit each.
5. `MachineHealth` has `host, this_machine, state, erudition, pin, accounts`. `state` is `ok`, `warn`, `failed`, `silent` (newest `checked_at` over 7 days old), `never` (no file) or `unreadable`. This machine's entry is read from the local doctor cache, so it works with git sync off. With git sync off the list holds only this machine: the others have no way to report, so calling them silent would be a false alarm.

## Non-goals

Running doctor (05 does). History. Any machine outside `[hosts.*]`.

## Data, state, persistence

One file per machine, written only by that machine, so two machines never conflict on it. Written atomically. The Stop hook's git sync commits it; nothing here commits.

## UI states

n/a: 06 shows it.

## Edge cases

- The host name is checked as `read_cached` checks it (a plain name, no separators).
- An account removed from the lock drops out of the next publish.
- `checked_at` in the future (clock skew): age 0.
- A union-merged or truncated file: `unreadable`, never an exception.
- A work account publishes nothing: doctor's cache condition already covers it.

## Files

**May touch:** `erudition/health.py` (new), `erudition/doctor.py` (the publish call in `run`), `tests/test_health.py` (new), `tests/test_doctor*.py`.

**Must not touch:** doctor's checks, `CHECK_IDS`, its JSON schema.

## Depends on

Nothing.
