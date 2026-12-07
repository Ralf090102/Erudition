# 01 scope-config

**Goal:** the vault manifest can declare named scopes, and one module answers every scope question the rest of v5 asks: is this path readable, is it writable, which projects can it log to, where is its config folder.

## Behaviour

Manifest shape (`System/machines.toml`):

```toml
[scopes]                      # defaults every scope inherits
shared = ["Memory/writing.md", "Memory/working-style.md",
          "System/Note-Interface.md", "Templates"]          # read-only
skills = ["eru-catchup", "eru-session-end", "eru-note", "tdd"]
claude_md = "System/Global-Claude-Setup/CLAUDE.scope.md"

[scopes.tuncarp]
notes = ["01-Projects/Tuncarp", "00-Inbox/Tuncarp"]        # read-write
config_dir = "~/.claude-work/.claude"
# optional per-scope overrides: shared, skills, claude_md (replace the default list, not merged)

[hosts.wingoat11]
scope_config_dir.tuncarp = "C:/Users/ralfh/.claude-work/.claude"   # optional host override
```

- Scope names are lowercase `[a-z0-9-]+`. Each `notes` and `shared` entry is a vault-relative folder or file, written with forward slashes.
- `Scope.readable(rel)` is true when `rel` is under a `notes` folder or equals or is under a `shared` entry. `Scope.writable(rel)` is true only under `notes`. Both normalise `\`, `.` and `..` first, and anything outside the vault is false. Both also check the **resolved** path, with symlinks and junctions followed, relative to the vault, and require both the lexical and the resolved path to pass. So a junction inside `notes` that points at `02-Areas` is neither readable nor writable.
- `Scope.projects` is derived: every `<dir>/<dir>.md` whose frontmatter has `type: project`, under the `notes` folders, at depth 1 or 2 below the projects root. 02 uses the same discovery rule. It returns note names (`Tuncarp`, `Amblee`, `Amblee-Rewrite`), computed on demand, not cached across calls.
- `Scope.covers_folder(rel)` returns `"inside"` when the folder is in or under a readable entry, `"contains"` when it is an ancestor of a readable entry (e.g. `01-Projects`), and `"outside"` otherwise. 03 uses it for `list_notes`/`search_notes` folder arguments.
- `Scope.config_dir(host)`: the host override if set, else `config_dir`, with `~` expanded.
- `EruditionConfig.scope`: `ERUDITION_SCOPE` env var, else unset. It is never read from `erudition.toml` (non-goal).
- `resolve_scope(config, manifest)` returns `None` when no scope is set (personal mode). It raises `ScopeError` when the name isn't in the manifest, with a message listing the known scope names.

## Validation (load_manifest)

These raise `ManifestError` with the scope name and the offending entry:
- a scope with no `notes`;
- a `notes` entry that is the vault root, or starts with `/`, a drive letter or `..`;
- two scopes whose `notes` folders overlap (one is equal to or inside another);
- a `shared` entry inside another scope's `notes`;
- an unknown key inside `[scopes.<name>]`.

An empty `[scopes]` with no named scopes is valid.

## Non-goals

Scopes in `erudition.toml`; per-tool permissions; glob patterns (plain folder and file prefixes only).

## Data and state

`Manifest.scopes: dict[str, ScopeSpec]` plus the defaults. `EruditionConfig.scope: str | None`. There is no persistent state.

## Edge cases

- Mixed case on Windows/macOS: path comparison is case-insensitive there and case-sensitive on Linux, matching `manifest.py`'s existing project matching.
- A trailing slash in an entry; `notes` folders that don't exist yet. These are valid; `doctor --scope` (05) reports a missing folder.
- `ERUDITION_SCOPE=""` counts as unset.

## Files

**May touch:** `erudition/manifest.py`, `erudition/config.py`, new `erudition/scope.py`, `tests/test_scope.py`, `tests/test_manifest.py`, `tests/conftest.py` (add `ERUDITION_SCOPE` to the env-clearing list).
**Must not touch:** `server.py`, `hooks.py`, `bootstrap.py`, `render.py`, `lint.py`.

**Depends on:** none. 02 defines the depth-2 project rule. 01 implements the same rule for `Scope.projects` with its own small walker, so the two can be built in parallel. 02's tests and 01's tests both check the Tuncarp/Amblee fixture.
