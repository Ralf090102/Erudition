# 01 access-model

**Goal:** the manifest declares accounts, zones and grants (plan.md, "Manifest shape"), v5 manifests still load, and one function answers every access question: `decide(account, path, action)`. Repos are claimed by folder name or remote owner.

## Behaviour

- New module `erudition/access.py`:
  - `AccountSpec(id, config_dir, grants, deny, github, skills, claude_md)`, `ZoneSpec(id, kind, name, label, notes, repos, remotes)`, `AccessTable(schema, accounts, zones)`.
  - `Action = Literal["read", "write", "log"]`.
  - `decide(table, account_id, rel_path, action) -> Decision(allowed, zone, rule)`. `rule` names what decided it (`"personal account"`, `"grant professional/tuncarp:write"`, `"deny Memory/user_profile.md"`, `"no grant on personal"`). Callers outside 05's `access show` never show `zone` or `rule` to a non-personal account (Q20).
  - `zone_of(table, rel_path) -> str`: the zone that claims the path, else `"personal"`.
  - `repo_zone(table, repo_dir, remote_url, projects_root) -> str | None`: `None` (unjudged) for any repo outside `projects_root`. Inside it: the zone that claims the repo by folder name (`repos`, the top-level folder under `projects_root`), then by remote prefix (`remotes`); else `"personal"` when the remote's owner segment is a personal `github` login (on any host, so SSH aliases such as `git@github-personal:Ralf090102/JAT.git` count), the repo has no `origin`, or the folder maps to a personal note in `[automation.projects]`; else `None`.
  - `normalise_remote(url) -> Remote(host, owner, repo)`: `git@github.com:Org/Repo.git`, `https://github.com/Org/Repo(.git)`, `ssh://git@github.com/Org/Repo` and alias hosts (`git@github-work:Org/Repo.git`) all parse; host and owner lowercased. A `remotes` prefix matches on whole path segments (`github.com/tuncarp/` matches `github.com/tuncarp/x`, never `github.com/tuncarpentry/x`); an alias host matches a prefix's host only when `ssh -G <alias>` resolves it to that hostname (resolved once per process, cached; no `ssh` binary → no match).
  - `decide_log(table, account_id, project, vault) -> Decision`: resolves the project name to exactly one project note anywhere in the vault (the v5 collision rule, `scope.py` `projects()`); an ambiguous or missing name returns the same refusal as an ungranted one, so a refusal never tells which names exist. Allowed only with `log` on the zone holding that note.
  - `canonical(table) -> bytes`: stable serialisation (sorted keys, normalised paths and remotes); 02's lock stores and compares it.
  - `json_schema() -> dict`: the schema of `[access]`, `[accounts]` and `[zones]`, for a future UI.
- `decide` order: normalise the path as `scope.normalise` does (backslashes, `.`, `..`, outside the vault → refuse); check the resolved path too (symlinks, junctions; v5/01); the personal account (allow all, Q11); the **hard deny** for every non-personal account (`System/machines.toml`, `System/access.lock`, `.erudition/`), which no manifest entry can lift; deny prefixes; grants on `zone_of(path)`.
- `log` on a project = `decide_log`.
- **Per-host config folders:** `[hosts.<k>] account_config_dir.<id> = "…"` overrides an account's `config_dir` on that host (v5's `scope_config_dir.<name>`, `scope.py` `config_dir()`, is read as the same thing).
- **v5 compatibility:** no `[access]` and a `[scopes]` block → each `[scopes.<n>]` becomes account `<n>` (its `config_dir`, host overrides, `skills`, `claude_md`), zone `professional/<n>` (its `notes`, no repos or remotes), and zone `shared/reference` (the defaults' `shared` list) granted `read`. A per-scope `shared` override can't be expressed as one shared zone: the compat reader raises `ManifestError` naming it, and 05's `migrate` tells the user to move it by hand. Every v5 readable/writable case, and v5's log-name collision case, gives the same answer through `decide`/`decide_log`.

## Validation (load_manifest raises ManifestError naming the entry)

- zone ID not `<kind>/<name>`, kind not in {professional, shared}, name not `[a-z0-9-]+`; a zone named `personal`;
- a zone `notes` entry or a deny entry that is the vault root (`.`, empty), absolute, a drive path, contains `..`, or covers `System/machines.toml`, `System/access.lock` or `.erudition/`;
- two zones claiming overlapping paths (equal or nested);
- one folder name in two zones' `repos`; one remote prefix that is a prefix of another zone's prefix;
- a grant naming an unknown zone or action; any grant on `personal`;
- account ID not `[a-z0-9-]+`, or `foreign`; the personal account under any ID other than `personal`; two accounts with the same `config_dir` on one host; `github` on a non-personal account;
- `[access]` and `[scopes]` both present; `schema` other than 2; unknown keys anywhere in these tables.

## Non-goals

Glob patterns; grants on paths; grant expiry (backlog); hosts other than github.com in `github` logins (remote prefixes may name any host).

## Data and state

`Manifest.access: AccessTable`, built from either shape. No persistent state.

## Edge cases

- Case-insensitive path and folder comparison on Windows and macOS (as `manifest.py`); remote owner always case-insensitive.
- A zone whose folders don't exist yet: valid; `doctor` reports it (05).
- An account with no grants: valid, reads nothing.
- A repo with a folder-name claim in `shared/kioku` whose remote also matches `professional/tuncarp`: `shared/kioku` (folder name wins).

## Files

**May touch:** new `erudition/access.py`, `erudition/manifest.py`, `erudition/scope.py` (thin wrappers so v5 callers keep working until 03), `tests/test_access.py`, `tests/test_manifest.py`, `tests/test_scope.py` (lift its inline truth table into a module-level list the parity test imports).
**Must not touch:** `server.py`, `hooks.py`, `digest.py`, `render.py`, `bootstrap.py`, `guard.py`.

**Depends on:** none.

## Clarifications (build, 2026-12-08)

- `decide` takes the vault as a fifth argument, `decide(table, account_id, rel_path, action, vault)`: following links needs it. The personal account skips the link check (allow all, Q11), so personal mode keeps 0.6.5's behaviour; a path outside the vault is refused to everyone.
- `Decision` carries `message`, the only text a non-personal caller may show: `"<account> has no grant for this path"` from `decide`, `"<account> has no grant to log to this project"` from `decide_log` (zone `None` on every log refusal). `rule` and `zone` are for the refusal log and `access show`.
- `repo_zone` takes `automation_projects` and `vault` as keywords for the `[automation.projects]` case; a folder mapped to a non-personal note stays unjudged.
- Per-host folders: `AccountSpec.host_config_dirs`; `account_config_dir(table, id, host)` answers. Account defaults (`skills`, `claude_md`) sit as plain keys in `[accounts]`, as v5's did in `[scopes]`; account IDs `skills` and `foreign` are reserved.
- `Manifest.access` is built when first read. A v6 table is checked inside `load_manifest`; a table read from v5 `[scopes]` is built on first use, so a v5 per-scope `shared` override fails only the callers that ask for access (03 onward), and v5 callers keep working until 03.
- `json_schema()` covers structure; overlaps, duplicate claims and the hard deny need the whole table and are `load_manifest`'s checks.
- From the PR #51 review: a v5 scope named `personal` is rejected; a symlink loop refuses instead of raising (3.11/3.12); `repo_zone` also compares link-followed paths; config folders compare case-insensitively off Linux; `decide_log` follows v5's rule (one project note, no same-name `.md` in another zone; linked project folders found); a remote host starting with `-` never reaches `ssh -G`, which gets `--`; two zones whose remotes match one repo (through an alias) leave it unjudged; a host override for an unknown account is an error; `canonical` dedupes lists and keeps letter case, so its bytes are the same on every OS.
