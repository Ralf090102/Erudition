# 01 access-model

**Goal:** the manifest declares accounts, zones and grants (plan.md, "Manifest shape"), v5 manifests still load, and one function answers every access question: `decide(account, path, action)`.

## Behaviour

- New module `erudition/access.py`:
  - `AccountSpec(id, config_dir, grants, deny, skills, claude_md)`, `ZoneSpec(id, kind, name, label, notes, repos)`, `AccessTable(accounts, zones, schema)`.
  - `Action = Literal["read", "write", "log"]`.
  - `decide(table, account_id, rel_path, action) -> Decision(allowed: bool, zone: str, rule: str)`. `rule` names what decided it (`"personal account"`, `"grant professional/tuncarp:write"`, `"deny Memory/user_profile.md"`, `"no grant on personal"`), for 05's `access show` and for refusal messages.
  - `zone_of(table, rel_path) -> str`: the zone that claims the path, else `"personal"`.
  - `repo_zone(table, repo_folder) -> str`: the same for a repo folder name under `projects_root`.
  - `canonical(table) -> bytes`: a stable serialisation (sorted keys, normalised paths) that 02's approval snapshot compares.
  - `json_schema() -> dict`: the schema of the `[access]`, `[accounts]` and `[zones]` tables, for a future UI.
- Order inside `decide`: normalise the path the way `scope.normalise` does (backslashes, `.`, `..`, outside-vault → refuse), check the resolved path too (symlinks and junctions, as v5/01), then deny prefixes, then the personal account (allow all), then grants on `zone_of(path)`.
- `log` on a project means `log` on the zone holding that project's note.
- **v5 compatibility:** with no `[access]` table and a `[scopes]` block, each `[scopes.<n>]` becomes account `<n>` (its `config_dir`, `skills`, `claude_md`), zone `professional/<n>` (its `notes`, `repos = []`), and zone `shared/reference` (the `shared` list, `read` only). Every v5 truth table must give the same answers through `decide`.

## Validation (load_manifest raises ManifestError naming the entry)

- zone ID not `<kind>/<name>` with kind in {professional, shared}, or name not `[a-z0-9-]+`; a zone named `personal`;
- two zones claiming overlapping paths (equal or nested), or the same repo;
- a grant naming an unknown zone or an unknown action; an account with a grant on `personal`;
- an account ID not `[a-z0-9-]+`, two accounts with the same `config_dir` on one host;
- `[access]` and `[scopes]` both present; `schema` other than 2;
- unknown keys in any of the tables.

## Non-goals

Glob patterns; grants on paths; time-limited grants.

## Data and state

`Manifest.access: AccessTable` (built from either shape). No persistent state.

## Edge cases

- Case-insensitive path and repo comparison on Windows and macOS, as `manifest.py` does today.
- A zone whose folders don't exist yet: valid; `doctor` reports it (05).
- An account with no grants: valid, reads nothing.

## Files

**May touch:** new `erudition/access.py`, `erudition/manifest.py`, `erudition/scope.py` (thin wrappers over `access` so callers keep working until 03), `tests/test_access.py`, `tests/test_manifest.py`.
**Must not touch:** `server.py`, `hooks.py`, `digest.py`, `render.py`, `bootstrap.py`, `guard.py`.

**Depends on:** none.
