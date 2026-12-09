"""Accounts, zones and grants: who may read, write and log what.

An **account** is one Claude Code config folder (`personal`, `tuncarp`). A
**zone** is a named set of vault paths and code repos with a kind
(`professional/<org>`, `shared/<name>`); every path no zone claims is the
implicit `personal` zone. A **grant** gives an account `read`, `write` or
`log` on a zone; a **deny** entry is a path prefix the account may never
touch. The personal account may do anything inside the vault; every other
account only what its grants allow, and never the hard-denied paths.

`decide` is the one access question the rest of Erudition asks. The table
comes from the manifest's `[access]`/`[accounts]`/`[zones]` (schema 2) or,
until migrated, from a v5 `[scopes]` block read as the same thing.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import posixpath
import re
import subprocess
import tomllib
from collections.abc import Mapping
import datetime as dt
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from erudition.dailynote import write_atomic
from erudition.lint import parse_frontmatter
from erudition.logline import vault_lock
from erudition.manifest import Manifest, ManifestError, host_key, parse_scopes, path_under, same_path_key

Action = Literal["read", "write", "log"]
ACTIONS: tuple[Action, ...] = ("read", "write", "log")
ZONE_KINDS = ("professional", "shared")
PERSONAL = "personal"
SCHEMA = 2
HARD_DENY = ("System/machines.toml", "System/access.lock", ".erudition")
DEFAULT_PROJECTS_NOTES = "01-Projects"
RESERVED_ACCOUNT_IDS = {"foreign", "skills"}

_NAME = re.compile(r"[a-z0-9-]+")
_ZONE_ID = re.compile(r"(?P<kind>[a-z]+)/(?P<name>.+)")
_ACCESS_KEYS = {"schema"}
_ACCOUNT_KEYS = {"config_dir", "grants", "deny", "github", "skills", "claude_md"}
_PERSONAL_KEYS = {"config_dir", "github"}
_ACCOUNT_DEFAULT_KEYS = {"skills", "claude_md"}
_ZONE_KEYS = {"label", "notes", "repos", "remotes"}
_GRANT_KEYS = {"zone", "allow"}
_SSH_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True)
class Grant:
    zone: str
    allow: tuple[Action, ...]


@dataclass(frozen=True)
class AccountSpec:
    """One account. `host_config_dirs` holds the per-host overrides
    (`[hosts.<k>] account_config_dir.<id>`), by host key."""

    id: str
    config_dir: str | None = None
    grants: tuple[Grant, ...] = ()
    deny: tuple[str, ...] = ()
    github: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    claude_md: str | None = None
    host_config_dirs: Mapping[str, str] = field(default_factory=dict)

    def allows(self, zone: str, action: Action) -> bool:
        return any(g.zone == zone and action in g.allow for g in self.grants)

    def has_grant_on(self, zone: str) -> bool:
        return any(g.zone == zone for g in self.grants)


@dataclass(frozen=True)
class ZoneSpec:
    """One zone. `notes` are vault-relative paths; `repos` folder names under
    `projects_root`; `remotes` lowercased `host/owner[/repo]` prefixes."""

    id: str
    kind: str
    name: str
    label: str
    notes: tuple[str, ...] = ()
    repos: tuple[str, ...] = ()
    remotes: tuple[str, ...] = ()


PERSONAL_ACCOUNT = AccountSpec(id=PERSONAL)


@dataclass(frozen=True)
class AccessTable:
    schema: int = SCHEMA
    accounts: Mapping[str, AccountSpec] = field(default_factory=lambda: {PERSONAL: PERSONAL_ACCOUNT})
    zones: Mapping[str, ZoneSpec] = field(default_factory=dict)
    projects_roots: Mapping[str, str] = field(default_factory=dict)

    def projects_root(self, host: str | None) -> Path | None:
        """`[hosts.<host>] projects_root`, as the table recorded it."""
        raw = self.projects_roots.get(host or "")
        return Path(raw).expanduser() if raw else None


@dataclass(frozen=True)
class Decision:
    """The answer to one access question. `zone` and `rule` say what decided
    it and are for the personal account and the refusal log only; a
    non-personal account is shown `message`, which names only its own side."""

    allowed: bool
    zone: str | None
    rule: str
    message: str = ""



def normalise(rel: str | Path) -> str | None:
    """A vault-relative path in canonical form ("" for the vault root), or
    None when it is absolute or climbs out of the vault."""
    text = str(rel).strip().replace("\\", "/")
    if text.startswith("/") or re.match(r"[A-Za-z]:", text):
        return None
    clean = posixpath.normpath(text) if text else "."
    if clean == ".." or clean.startswith("../"):
        return None
    return "" if clean == "." else clean


def zone_of(table: AccessTable, rel_path: str) -> str:
    """The zone that claims a normalised vault-relative path, else "personal"."""
    for zone in table.zones.values():
        if any(path_under(rel_path, entry) for entry in zone.notes):
            return zone.id
    return PERSONAL


def path_refusal(account_id: str) -> str:
    return f"{account_id} has no grant for this path"


def log_refusal(account_id: str) -> str:
    return f"{account_id} has no grant to log to this project"


def decide(table: AccessTable, account_id: str, rel_path: str | Path, action: Action, vault: Path) -> Decision:
    """May `account_id` do `action` on vault-relative `rel_path`?

    Order: a path outside the vault is refused; the personal account may do
    anything; then, for every other account, the path is judged both as
    written and with symlinks and junctions followed (both must pass): the
    hard deny, the account's deny prefixes, its grants on the path's zone.
    """
    clean = normalise(rel_path)
    if clean is None:
        message = "path is outside the vault" if account_id == PERSONAL else path_refusal(account_id)
        return Decision(False, None, "outside the vault", message)
    zone = zone_of(table, clean)
    if account_id == PERSONAL:
        return Decision(True, zone, "personal account")
    account = table.accounts.get(account_id)
    if account is None:
        return Decision(False, zone, f"unknown account {account_id}", path_refusal(account_id))
    first = _judge(table, account, clean, action)
    if not first.allowed:
        return first
    resolved = _resolved(vault, clean)
    if resolved is None:
        return Decision(False, zone, "link leads outside the vault", path_refusal(account_id))
    if resolved == clean:
        return first
    second = _judge(table, account, resolved, action)
    if not second.allowed:
        return Decision(False, zone, f"{second.rule} (through a link)", second.message)
    return first


def _judge(table: AccessTable, account: AccountSpec, clean: str, action: Action) -> Decision:
    zone = zone_of(table, clean)
    refusal = path_refusal(account.id)
    for entry in HARD_DENY:
        if path_under(clean, entry):
            return Decision(False, zone, f"hard deny {entry}", refusal)
    for entry in account.deny:
        if path_under(clean, entry):
            return Decision(False, zone, f"deny {entry}", refusal)
    if account.allows(zone, action):
        return Decision(True, zone, f"grant {zone}:{action}")
    if account.has_grant_on(zone):
        return Decision(False, zone, f"no {action} grant on {zone}", refusal)
    return Decision(False, zone, f"no grant on {zone}", refusal)


def _resolved(vault: Path, clean: str) -> str | None:
    """The vault-relative path with symlinks and junctions followed, or None
    when it lands outside the vault or can't be resolved: a link loop raises
    before Python 3.13 and comes back unresolved, still a link, from 3.13."""
    root = Path(vault).resolve()
    try:
        full = (root / clean).resolve()
        if full.is_symlink():
            return None
        return normalise(full.relative_to(root).as_posix())
    except (OSError, ValueError, RuntimeError):
        return None


def decide_log(
    table: AccessTable, account_id: str, project: str, vault: Path,
    projects_notes: str = DEFAULT_PROJECTS_NOTES,
) -> Decision:
    """May `account_id` append a Log line about `project`?

    The name must resolve to exactly one project note (`project_note`), and
    then `log` on that note's zone decides. A missing, ambiguous or
    ungranted name all give the same message, so a refusal never tells
    which names exist.
    """
    if account_id == PERSONAL:
        return Decision(True, None, "personal account")
    refusal = log_refusal(account_id)
    note = project_note(table, vault, project, projects_notes)
    if note is None:
        return Decision(False, None, f"no single project note named {project!r}", refusal)
    decision = decide(table, account_id, note, "log", vault)
    if decision.allowed:
        return decision
    return Decision(False, None, f"{decision.rule} ({note})", refusal)


def project_note(
    table: AccessTable, vault: Path, name: str, projects_notes: str = DEFAULT_PROJECTS_NOTES,
) -> str | None:
    """The vault-relative path of the one project note named `name`, or None.

    A project note is `<dir>/<dir>.md` with `type: project`, one or two
    folders below `projects_notes`. The name must match exactly one, and no
    `.md` outside that note's zone may share it: a Log line names its
    project by `[[name]]` only, so a name shared across zones would let an
    account see and resolve the other note's lines (v5's collision rule).
    """
    wanted = name.strip().casefold()
    if not wanted or "/" in wanted or "\\" in wanted:
        return None
    vault = Path(vault)
    candidates = [rel for rel in _project_notes(vault, projects_notes) if Path(rel).stem.casefold() == wanted]
    if len(candidates) != 1:
        return None
    note = candidates[0]
    zone = zone_of(table, note)
    for rel in _notes_named(vault, wanted):
        if zone_of(table, rel) != zone:
            return None
    return note


def _project_notes(vault: Path, projects_notes: str) -> list[str]:
    root = vault / projects_notes.strip("/")
    if not root.is_dir():
        return []
    found: list[str] = []
    for first in sorted(p for p in root.iterdir() if p.is_dir()):
        for folder in [first, *sorted(p for p in first.iterdir() if p.is_dir())]:
            note = folder / f"{folder.name}.md"
            if note.is_file() and _is_project(note):
                found.append(note.relative_to(vault).as_posix())
    return found


def _notes_named(vault: Path, casefolded_stem: str) -> list[str]:
    """Every `.md` in the vault (dot folders skipped) with that stem."""
    names: list[str] = []
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        rel_dir = Path(dirpath).relative_to(vault).as_posix()
        for filename in filenames:
            if filename.endswith(".md") and filename[:-3].casefold() == casefolded_stem:
                names.append(filename if rel_dir == "." else f"{rel_dir}/{filename}")
    return names


def _is_project(note: Path) -> bool:
    try:
        text = note.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return parse_frontmatter(text)[0].get("type") == "project"


def account_config_dir(table: AccessTable, account_id: str, host: str | None) -> Path | None:
    """An account's Claude config folder on host `host`: the host override,
    else its `config_dir`, else `~/.claude` for the personal account."""
    account = table.accounts.get(account_id)
    if account is None:
        return None
    raw = account.host_config_dirs.get(host or "") or account.config_dir
    if raw is None and account_id == PERSONAL:
        raw = "~/.claude"
    return Path(raw).expanduser() if raw else None



@dataclass(frozen=True)
class Remote:
    """A parsed git remote: host and owner lowercased. `via_ssh` marks the
    scp-like and ssh:// forms, whose host may be an alias in ~/.ssh/config."""

    host: str
    owner: str
    repo: str
    via_ssh: bool = False

    def segments(self) -> list[str]:
        return [self.host, self.owner, *self.repo.casefold().split("/")]


_SCP = re.compile(r"^(?:[^@/]+@)?(?P<host>[^:/]+):(?P<path>[^/].*)$")


def normalise_remote(url: str | None) -> Remote | None:
    """Parse `git@host:Owner/Repo.git`, `https://host/Owner/Repo(.git)`,
    `ssh://git@host[:port]/Owner/Repo` and alias hosts; None for anything
    else (a local path, an owner with no repo)."""
    text = (url or "").strip()
    if not text:
        return None
    if "://" in text:
        parts = urlsplit(text)
        host, path = (parts.hostname or ""), parts.path
        via_ssh = parts.scheme in ("ssh", "git+ssh")
    else:
        match = _SCP.match(text)
        if match is None:
            return None
        host, path, via_ssh = match["host"], match["path"], True
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    owner, _, repo = path.partition("/")
    if not host or host.startswith("-") or not owner or not repo:
        return None
    return Remote(host.lower(), owner.lower(), repo, via_ssh)


def _run_ssh_g(alias: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["ssh", "-G", "--", alias], capture_output=True, text=True, encoding="utf-8",
        timeout=_SSH_TIMEOUT_SECONDS, check=False,
    )


def _ssh_config_uncached(alias: str) -> str | None:
    """`ssh -G <alias>` output, or None without an ssh binary or on failure."""
    try:
        result = _run_ssh_g(alias)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


_ssh_config = _ssh_config_uncached


@functools.cache
def resolve_ssh_alias(alias: str) -> str | None:
    """The hostname ssh connects to for `alias`, resolved once per process."""
    output = _ssh_config(alias)
    for line in (output or "").splitlines():
        key, _, value = line.strip().partition(" ")
        if key.lower() == "hostname" and value.strip():
            return value.strip().lower()
    return None


def _prefix_matches(prefix: str, remote: Remote) -> bool:
    """A `remotes` prefix matches on whole path segments; an alias host
    matches the prefix's host only when ssh resolves it to that hostname."""
    want = prefix.split("/")
    have = remote.segments()
    if len(want) > len(have) or want[1:] != have[1 : len(want)]:
        return False
    if want[0] == remote.host:
        return True
    return remote.via_ssh and resolve_ssh_alias(remote.host) == want[0]


def _top_folder(repo_dir: Path, projects_root: Path) -> str | None:
    """The first folder under `projects_root` that holds `repo_dir`, or None
    when `repo_dir` is not strictly inside it."""
    for spell in (_absolute, _physical):
        repo, root = spell(repo_dir).parts, spell(projects_root).parts
        if len(repo) > len(root) and [same_path_key(p) for p in repo[: len(root)]] == [
            same_path_key(p) for p in root
        ]:
            return repo[len(root)]
    return None


def _absolute(path: Path) -> Path:
    return Path(os.path.abspath(Path(path).expanduser()))


def _physical(path: Path) -> Path:
    """The path with symlinks followed, as `os.getcwd()` reports a hook's cwd."""
    try:
        return Path(path).expanduser().resolve()
    except (OSError, RuntimeError):
        return _absolute(path)


def _lookup_folder(mapping: Mapping[str, str], folder: str) -> str | None:
    key = same_path_key(folder)
    return next((note for name, note in mapping.items() if same_path_key(name) == key), None)


def repo_zone(
    table: AccessTable, repo_dir: Path, remote_url: str | None, projects_root: Path,
    *, automation_projects: Mapping[str, str] | None = None, vault: Path | None = None,
    projects_notes: str = DEFAULT_PROJECTS_NOTES,
) -> str | None:
    """The zone a code repo belongs to, or None (unjudged).

    Outside `projects_root`: None. Inside: the zone claiming its top folder
    by name, then the zone whose `remotes` prefix matches its origin; else
    "personal" when the origin's owner is a personal `github` login (on any
    host), it has no origin or one that isn't a hosted remote (a local path,
    `file://`), or its folder maps (`[automation.projects]`) to
    a personal project note; else None.
    """
    folder = _top_folder(repo_dir, projects_root)
    if folder is None:
        return None
    key = same_path_key(folder)
    for zone in table.zones.values():
        if any(same_path_key(name) == key for name in zone.repos):
            return zone.id
    remote = normalise_remote(remote_url)
    if remote is not None:
        claims = [z.id for z in table.zones.values() if any(_prefix_matches(p, remote) for p in z.remotes)]
        if len(claims) > 1:
            return None
        if claims:
            return claims[0]
        if remote.owner in table.accounts.get(PERSONAL, PERSONAL_ACCOUNT).github:
            return PERSONAL
    else:
        return PERSONAL
    note_name = _lookup_folder(automation_projects or {}, folder)
    if note_name and vault is not None:
        note = project_note(table, vault, note_name, projects_notes)
        if note is not None and zone_of(table, note) == PERSONAL:
            return PERSONAL
    return None



def load_access(data: Mapping[str, object], hosts: Mapping[str, Mapping[str, object]]) -> AccessTable:
    """The access table from a parsed manifest: `[access]` schema 2, a v5
    `[scopes]` block read as accounts and zones, or neither (personal only)."""
    has_v6 = any(key in data for key in ("access", "accounts", "zones"))
    if has_v6 and "access" not in data:
        raise ManifestError("[accounts] and [zones] need an [access] table with schema = 2")
    if has_v6 and "scopes" in data:
        raise ManifestError("[access] and [scopes] can't both be present; `erudition access migrate` rewrites [scopes]")
    if has_v6:
        table = _v6_table(data)
    elif "scopes" in data:
        table = _v5_table(data["scopes"])
    else:
        return AccessTable()
    table = _with_host_dirs(table, hosts)
    _validate(table, hosts)
    return table


def _v6_table(data: Mapping[str, object]) -> AccessTable:
    head = _table(data["access"], "access")
    _no_unknown(head, _ACCESS_KEYS, "access")
    if head.get("schema") != SCHEMA:
        raise ManifestError(f"access.schema must be {SCHEMA}, got {head.get('schema')!r}")
    zones: dict[str, ZoneSpec] = {}
    for zone_id, raw in _table(data.get("zones", {}), "zones").items():
        zones[zone_id] = _zone(zone_id, raw)
    raw_accounts = _table(data.get("accounts", {}), "accounts")
    defaults = {k: v for k, v in raw_accounts.items() if not isinstance(v, dict)}
    _no_unknown(defaults, _ACCOUNT_DEFAULT_KEYS, "accounts")
    default_skills = _names(defaults.get("skills", []), "accounts.skills")
    default_claude_md = _text(defaults["claude_md"], "accounts.claude_md") if "claude_md" in defaults else None
    accounts: dict[str, AccountSpec] = {PERSONAL: PERSONAL_ACCOUNT}
    for account_id, raw in raw_accounts.items():
        if isinstance(raw, dict):
            accounts[account_id] = _account(account_id, raw, zones, default_skills, default_claude_md)
    return AccessTable(SCHEMA, accounts, zones)


def _zone(zone_id: str, raw: object) -> ZoneSpec:
    where = f'zones."{zone_id}"'
    match = _ZONE_ID.fullmatch(zone_id)
    if match is None:
        raise ManifestError(f"{where}: a zone ID is <kind>/<name> with kind professional or shared")
    kind, name = match["kind"], match["name"]
    if kind not in ZONE_KINDS:
        raise ManifestError(f"{where}: kind {kind!r} must be professional or shared")
    if not _NAME.fullmatch(name):
        raise ManifestError(f"{where}: zone names are lowercase letters, digits and '-'")
    block = _table(raw, where)
    _no_unknown(block, _ZONE_KEYS, where)
    repos = _names(block.get("repos", []), f"{where}.repos")
    for repo in repos:
        if "/" in repo or "\\" in repo:
            raise ManifestError(f"{where}.repos: {repo!r} must be one folder name under projects_root")
    return ZoneSpec(
        id=zone_id, kind=kind, name=name,
        label=_text(block["label"], f"{where}.label") if "label" in block else name,
        notes=_paths(block.get("notes", []), f"{where}.notes"),
        repos=repos,
        remotes=tuple(_remote_prefix(item, f"{where}.remotes") for item in _names(block.get("remotes", []), f"{where}.remotes")),
    )


def _account(
    account_id: str, raw: dict, zones: Mapping[str, ZoneSpec],
    default_skills: tuple[str, ...], default_claude_md: str | None,
) -> AccountSpec:
    where = f"accounts.{account_id}"
    _check_account_id(account_id)
    if account_id == PERSONAL:
        extra = sorted(set(raw) - _PERSONAL_KEYS)
        if extra:
            raise ManifestError(
                f"{where}: {', '.join(extra)} doesn't apply to the personal account, which holds every grant"
            )
        return AccountSpec(
            id=PERSONAL,
            config_dir=_text(raw["config_dir"], f"{where}.config_dir") if "config_dir" in raw else None,
            github=tuple(n.lower() for n in _names(raw.get("github", []), f"{where}.github")),
        )
    _no_unknown(raw, _ACCOUNT_KEYS, where)
    if "github" in raw:
        raise ManifestError(f"{where}: `github` logins belong to the personal account only")
    return AccountSpec(
        id=account_id,
        config_dir=_text(raw["config_dir"], f"{where}.config_dir") if "config_dir" in raw else None,
        grants=_grants(raw.get("grants", []), where, zones),
        deny=_paths(raw.get("deny", []), f"{where}.deny"),
        skills=_names(raw["skills"], f"{where}.skills") if "skills" in raw else default_skills,
        claude_md=_text(raw["claude_md"], f"{where}.claude_md") if "claude_md" in raw else default_claude_md,
    )


def _check_account_id(account_id: str) -> None:
    if not _NAME.fullmatch(account_id) or account_id in RESERVED_ACCOUNT_IDS:
        raise ManifestError(
            f"accounts.{account_id}: account IDs are lowercase letters, digits and '-', "
            f"and not {', '.join(sorted(RESERVED_ACCOUNT_IDS))}"
        )


def _grants(raw: object, where: str, zones: Mapping[str, ZoneSpec]) -> tuple[Grant, ...]:
    if not isinstance(raw, list):
        raise ManifestError(f"{where}.grants must be a list of {{ zone, allow }} tables")
    grants: dict[str, Grant] = {}
    for item in raw:
        entry = _table(item, f"{where}.grants")
        _no_unknown(entry, _GRANT_KEYS, f"{where}.grants")
        zone = entry.get("zone")
        if zone == PERSONAL:
            raise ManifestError(f"{where}.grants: the personal zone can't be granted")
        if not isinstance(zone, str) or zone not in zones:
            raise ManifestError(f"{where}.grants: unknown zone {zone!r}")
        if zone in grants:
            raise ManifestError(f"{where}.grants: two grants on zone {zone}")
        allow = entry.get("allow")
        if not isinstance(allow, list) or not allow:
            raise ManifestError(f"{where}.grants: zone {zone} needs a non-empty allow list")
        unknown = [a for a in allow if a not in ACTIONS]
        if unknown:
            raise ManifestError(f"{where}.grants: unknown action(s) {', '.join(map(str, unknown))} on zone {zone}")
        grants[zone] = Grant(zone, tuple(a for a in ACTIONS if a in allow))
    return tuple(grants.values())


def _v5_table(raw: object) -> AccessTable:
    """A v5 `[scopes]` block as accounts and zones: each scope becomes account
    `<n>` with zone `professional/<n>` (read, write, log) and, when the
    defaults list `shared` entries, zone `shared/reference` (read)."""
    parsed = parse_scopes(raw)
    defaults, specs = parsed["scope_defaults"], parsed["scopes"]
    zones: dict[str, ZoneSpec] = {}
    if defaults.shared:
        zones["shared/reference"] = ZoneSpec("shared/reference", "shared", "reference", "reference", defaults.shared)
    accounts: dict[str, AccountSpec] = {PERSONAL: PERSONAL_ACCOUNT}
    for name, spec in specs.items():
        if spec.shared != defaults.shared:
            raise ManifestError(
                f"scopes.{name}: a per-scope `shared` list can't become the one shared/reference zone; "
                f"move it into its own shared zone by hand"
            )
        _check_account_id(name)
        if name == PERSONAL:
            raise ManifestError("scopes.personal: `personal` is the personal account's ID; rename the scope")
        zone_id = f"professional/{name}"
        zones[zone_id] = ZoneSpec(zone_id, "professional", name, name, spec.notes)
        grants = [Grant(zone_id, ACTIONS)]
        if defaults.shared:
            grants.append(Grant("shared/reference", ("read",)))
        accounts[name] = AccountSpec(
            id=name, config_dir=spec.config_dir, grants=tuple(grants),
            skills=spec.skills, claude_md=spec.claude_md,
        )
    return AccessTable(SCHEMA, accounts, zones)


def _with_host_dirs(table: AccessTable, hosts: Mapping[str, Mapping[str, object]]) -> AccessTable:
    """Fill each account's per-host config folders from `[hosts.<k>]`
    `account_config_dir.<id>` (or v5's `scope_config_dir.<id>`, which the
    v6 key overrides)."""
    per_account: dict[str, dict[str, str]] = {}
    roots: dict[str, str] = {}
    for host, section in hosts.items():
        root = section.get("projects_root") if isinstance(section, Mapping) else None
        if isinstance(root, str) and root.strip():
            roots[host] = root.strip()
        for key in ("scope_config_dir", "account_config_dir"):
            overrides = section.get(key) if isinstance(section, Mapping) else None
            if not isinstance(overrides, Mapping):
                continue
            for account_id, raw in overrides.items():
                per_account.setdefault(str(account_id), {})[host] = _text(raw, f"hosts.{host}.{key}.{account_id}")
    for account_id, by_host in per_account.items():
        if account_id not in table.accounts:
            host = sorted(by_host)[0]
            raise ManifestError(f"hosts.{host}: config folder for unknown account {account_id!r}")
    accounts = {
        account_id: replace(spec, host_config_dirs=per_account.get(account_id, {}))
        for account_id, spec in table.accounts.items()
    }
    return AccessTable(table.schema, accounts, table.zones, roots)



def _validate(table: AccessTable, hosts: Mapping[str, object]) -> None:
    zones = list(table.zones.values())
    for i, a in enumerate(zones):
        for b in zones[i + 1 :]:
            for pa in a.notes:
                for pb in b.notes:
                    if path_under(pa, pb) or path_under(pb, pa):
                        raise ManifestError(f'zones."{a.id}" and zones."{b.id}": notes {pa!r} and {pb!r} overlap')
            for repo in a.repos:
                if any(same_path_key(repo) == same_path_key(other) for other in b.repos):
                    raise ManifestError(f'zones."{a.id}" and zones."{b.id}" both claim repo folder {repo}')
            for ra in a.remotes:
                for rb in b.remotes:
                    if _segment_prefix(ra, rb) or _segment_prefix(rb, ra):
                        raise ManifestError(
                            f'zones."{a.id}" and zones."{b.id}": remote prefixes {ra} and {rb} overlap'
                        )
    personal_home = _folder_key("~/.claude")
    for account in table.accounts.values():
        if account.id != PERSONAL and account.config_dir and _folder_key(account.config_dir) == personal_home:
            raise ManifestError(
                f"accounts.{account.id}: ~/.claude is the personal account's folder; its ID must be `personal`"
            )
    for host in [None, *hosts]:
        seen: dict[str, str] = {}
        for account in table.accounts.values():
            folder = account_config_dir(table, account.id, host)
            if folder is None:
                continue
            key = _folder_key(str(folder))
            if key in seen:
                where = f" on host {host}" if host else ""
                raise ManifestError(
                    f"accounts.{seen[key]} and accounts.{account.id} share the config folder {folder}{where}"
                )
            seen[key] = account.id


def _segment_prefix(prefix: str, other: str) -> bool:
    want, have = prefix.split("/"), other.split("/")
    return want == have[: len(want)]


def _folder_key(raw: str) -> str:
    return same_path_key(os.path.normcase(os.path.abspath(os.path.expanduser(raw))))



def _table(raw: object, where: str) -> dict:
    if not isinstance(raw, dict):
        raise ManifestError(f"{where} must be a table")
    return raw


def _no_unknown(block: Mapping[str, object], allowed: set[str], where: str) -> None:
    unknown = sorted(set(block) - allowed)
    if unknown:
        raise ManifestError(f"{where}: unknown key(s) {', '.join(unknown)}")


def _text(raw: object, where: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ManifestError(f"{where} must be a non-empty string, got {raw!r}")
    return raw.strip()


def _names(raw: object, where: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(item, str) and item.strip() for item in raw):
        raise ManifestError(f"{where} must be a list of non-empty strings, got {raw!r}")
    return tuple(item.strip() for item in raw)


def _paths(raw: object, where: str) -> tuple[str, ...]:
    if not isinstance(raw, list):
        raise ManifestError(f"{where} must be a list, got {raw!r}")
    return tuple(_path(item, where) for item in raw)


def _path(raw: object, where: str) -> str:
    """A `notes` or `deny` entry as a clean vault-relative path: not the
    vault root, not absolute, no `..`, and clear of the hard-denied paths."""
    if not isinstance(raw, str) or not raw.strip():
        raise ManifestError(f"{where}: {raw!r} is the vault root or empty")
    text = raw.strip().replace("\\", "/")
    if text.startswith("/") or re.match(r"[A-Za-z]:", text):
        raise ManifestError(f"{where}: {raw!r} must be vault-relative, not absolute")
    if ".." in text.split("/"):
        raise ManifestError(f"{where}: {raw!r} must not contain '..'")
    clean = posixpath.normpath(text)
    if clean == ".":
        raise ManifestError(f"{where}: {raw!r} is the vault root")
    for entry in HARD_DENY:
        if path_under(clean, entry) or path_under(entry, clean):
            raise ManifestError(f"{where}: {raw!r} covers {entry}, which no account other than personal may touch")
    return clean


def _remote_prefix(raw: str, where: str) -> str:
    """A `remotes` entry as lowercased `host/owner[/repo...]` segments."""
    text = raw.strip()
    if "://" in text:
        parts = urlsplit(text)
        text = f"{parts.hostname or ''}/{parts.path}"
    segments = [s for s in text.lower().split("/") if s]
    if segments and segments[-1].endswith(".git"):
        segments[-1] = segments[-1][:-4]
    if len(segments) < 2:
        raise ManifestError(f"{where}: {raw!r} must name at least a host and an owner (github.com/Org/)")
    return "/".join(segments)



def canonical(table: AccessTable) -> bytes:
    """A stable serialisation of the table: sorted keys, sorted and deduped
    lists, normalised paths and remotes. Letter case counts, so the bytes are
    the same on every OS; a path respelled in another case reads as a change."""
    doc = {
        "schema": table.schema,
        "projects_roots": dict(sorted(table.projects_roots.items())),
        "accounts": {
            a.id: {
                "config_dir": a.config_dir,
                "host_config_dirs": dict(sorted(a.host_config_dirs.items())),
                "grants": [{"zone": g.zone, "allow": list(g.allow)} for g in sorted(a.grants, key=lambda g: g.zone)],
                "deny": sorted(set(a.deny)),
                "github": sorted(set(a.github)),
                "skills": sorted(set(a.skills)),
                "claude_md": a.claude_md,
            }
            for a in table.accounts.values()
        },
        "zones": {
            z.id: {
                "kind": z.kind, "name": z.name, "label": z.label,
                "notes": sorted(set(z.notes)), "repos": sorted(set(z.repos)), "remotes": sorted(set(z.remotes)),
            }
            for z in table.zones.values()
        },
    }
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def json_schema() -> dict:
    """JSON Schema (2020-12) of the manifest's `[access]`, `[accounts]` and
    `[zones]` tables. Structure only: overlaps, duplicate claims and the
    hard deny need the whole table and are checked by `load_access`."""
    strings = {"type": "array", "items": {"type": "string", "minLength": 1}}
    grant = {
        "type": "object", "required": ["zone", "allow"], "additionalProperties": False,
        "properties": {
            "zone": {"type": "string", "pattern": r"^(professional|shared)/[a-z0-9-]+$"},
            "allow": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"enum": list(ACTIONS)}},
        },
    }
    account = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "config_dir": {"type": "string", "minLength": 1},
            "github": strings, "deny": strings, "skills": strings,
            "grants": {"type": "array", "items": grant},
            "claude_md": {"type": "string", "minLength": 1},
        },
    }
    zone = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "label": {"type": "string", "minLength": 1},
            "notes": strings, "remotes": strings,
            "repos": {"type": "array", "items": {"type": "string", "pattern": r"^[^/\\]+$"}},
        },
    }
    reserved = "|".join(sorted(RESERVED_ACCOUNT_IDS))
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Erudition access tables",
        "type": "object", "required": ["access"], "additionalProperties": False,
        "properties": {
            "access": {
                "type": "object", "required": ["schema"], "additionalProperties": False,
                "properties": {"schema": {"const": SCHEMA}},
            },
            "accounts": {
                "type": "object", "additionalProperties": False,
                "properties": {"skills": strings, "claude_md": {"type": "string", "minLength": 1}},
                "patternProperties": {rf"^(?!(?:{reserved})$)[a-z0-9-]+$": account},
            },
            "zones": {
                "type": "object", "additionalProperties": False,
                "patternProperties": {r"^(professional|shared)/[a-z0-9-]+$": zone},
            },
        },
    }


LOCK_PATH = "System/access.lock"
NOT_APPROVED = "access not approved for this account: ask the user"
CONFIG_ERROR = "the vault's configuration has an error: ask the user to run erudition doctor"
APPROVE_HINT = 'run "erudition access approve"'
LockProblemKind = Literal["missing", "unreadable", "hash_mismatch", "newer_schema"]
AccountKind = Literal["personal", "account", "foreign"]
_CONFLICT_MARKER = re.compile(r"^(<{7}|={7}|>{7})( |$)", re.MULTILINE)


class AccessRefused(RuntimeError):
    """Raised when a process may not run as the account it asked for. `str()`
    is the text the account may see; `detail` is for stderr and the log."""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail or message


@dataclass(frozen=True)
class LockProblem:
    """Why there is no approved table. `transient` marks a read the OS
    refused (a sharing violation while another process holds the file),
    which the next call should retry."""

    kind: LockProblemKind
    detail: str = ""
    transient: bool = False


@dataclass(frozen=True)
class Account:
    """The Claude account a process runs under. `kind` is "personal", an
    approved non-personal "account", or "foreign": a config folder the
    approved lock doesn't know."""

    id: str
    kind: AccountKind


PERSONAL_IDENTITY = Account(PERSONAL, "personal")
FOREIGN = Account("foreign", "foreign")


def personal_config_dir() -> Path:
    """Claude Code's default config folder, the personal account's."""
    return Path.home() / ".claude"


def env_config_dir() -> Path | None:
    raw = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(raw).expanduser() if raw else None


def same_folder(a: Path, b: Path) -> bool:
    """One folder however it is spelled: `~`, a trailing slash, letter case
    where the filesystem ignores it, or a link to it."""
    if "\x00" in str(a) or "\x00" in str(b):
        return False
    try:
        return os.path.samefile(a, b)
    except (OSError, ValueError):
        try:
            return _folder_key(str(a)) == _folder_key(str(b))
        except ValueError:
            return False


def inside(child: Path, parent: Path) -> bool:
    """True when `child` is `parent` or below it, links followed. A path
    with a NUL byte names no file on any OS and is never inside."""
    if "\x00" in str(child) or "\x00" in str(parent):
        return False
    try:
        have = child.expanduser().resolve().parts
        want = parent.expanduser().resolve().parts
    except (OSError, RuntimeError, ValueError):
        return False
    return len(have) >= len(want) and [same_path_key(p) for p in have[: len(want)]] == [
        same_path_key(p) for p in want
    ]


def lock_text(table: AccessTable, approved_on: str, approved_at: str) -> str:
    """`System/access.lock`: who approved it and when, the sha256 of the
    canonical table, then the table in the manifest's own shape, so the
    same reader (`load_access`) checks it."""
    q = _toml_string
    lines = [
        f"schema = {SCHEMA}",
        f"approved_at = {q(approved_at)}",
        f"approved_on = {q(approved_on)}",
        f"sha256 = {q(hashlib.sha256(canonical(table)).hexdigest())}",
        "",
        "[access]",
        f"schema = {SCHEMA}",
    ]
    for account in table.accounts.values():
        lines += ["", f"[accounts.{q(account.id)}]"]
        if account.config_dir:
            lines.append(f"config_dir = {q(account.config_dir)}")
        if account.id == PERSONAL:
            lines.append(f"github = {_toml_list(account.github)}")
            continue
        grants = ", ".join(f"{{ zone = {q(g.zone)}, allow = {_toml_list(g.allow)} }}" for g in account.grants)
        lines += [f"grants = [{grants}]", f"deny = {_toml_list(account.deny)}", f"skills = {_toml_list(account.skills)}"]
        if account.claude_md:
            lines.append(f"claude_md = {q(account.claude_md)}")
    for zone in table.zones.values():
        lines += [
            "",
            f"[zones.{q(zone.id)}]",
            f"label = {q(zone.label)}",
            f"notes = {_toml_list(zone.notes)}",
            f"repos = {_toml_list(zone.repos)}",
            f"remotes = {_toml_list(zone.remotes)}",
        ]
    hosts = sorted(set(table.projects_roots) | {h for a in table.accounts.values() for h in a.host_config_dirs})
    for host in hosts:
        lines += ["", f"[hosts.{q(host)}]"]
        if host in table.projects_roots:
            lines.append(f"projects_root = {q(table.projects_roots[host])}")
        dirs = {a.id: a.host_config_dirs[host] for a in table.accounts.values() if host in a.host_config_dirs}
        if dirs:
            inner = ", ".join(f"{q(k)} = {q(v)}" for k, v in dirs.items())
            lines.append(f"account_config_dir = {{ {inner} }}")
    return "\n".join(lines) + "\n"


def _toml_string(value: str) -> str:
    """A TOML basic string: JSON's escapes are a subset of TOML's."""
    return json.dumps(value, ensure_ascii=False)


def _toml_list(values: tuple[str, ...]) -> str:
    return "[" + ", ".join(_toml_string(v) for v in values) + "]"


def write_lock(vault: Path, table: AccessTable, host: str | None = None, now: dt.datetime | None = None) -> Path:
    """Approve `table`: write `System/access.lock` in one rename, under the
    vault writer lock. Only the personal account may; any other raises."""
    account = current_account(vault)
    if account.kind != "personal":
        raise AccessRefused("only the personal account can approve access", f"current account: {account.id}")
    stamp = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = lock_text(table, host or host_key(), stamp)
    check = parse_lock(text)
    if isinstance(check, LockProblem) or canonical(check) != canonical(table):
        detail = check.detail if isinstance(check, LockProblem) else "it reads back as another table"
        raise ManifestError(f"this access table can't be approved: {detail}")
    target = Path(vault) / LOCK_PATH
    with vault_lock(Path(vault)):
        write_atomic(Path(vault), target, text, newline="\n")
    return target


def load_lock(vault: Path) -> AccessTable | LockProblem:
    """The approved table from `System/access.lock`, or why there is none.
    Conflict markers, bad TOML or an invalid table are "unreadable"; a body
    whose canonical sha256 differs from the recorded one is "hash_mismatch"."""
    path = Path(vault) / LOCK_PATH
    if not path.is_file():
        return LockProblem("missing")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return LockProblem("unreadable", str(exc), transient=True)
    except UnicodeDecodeError as exc:
        return LockProblem("unreadable", str(exc))
    return parse_lock(text)


def parse_lock(text: str) -> AccessTable | LockProblem:
    """The approved table in a lock file's text, or why it isn't one."""
    if _CONFLICT_MARKER.search(text):
        return LockProblem("unreadable", "git conflict markers")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return LockProblem("unreadable", str(exc))
    schema = data.get("schema")
    if isinstance(schema, int) and not isinstance(schema, bool) and schema > SCHEMA:
        return LockProblem("newer_schema", f"schema {schema}")
    if schema != SCHEMA or "access" not in data:
        return LockProblem("unreadable", f"schema {schema!r}")
    body: dict[str, object] = {key: data[key] for key in ("access", "accounts", "zones") if key in data}
    hosts = data.get("hosts", {})
    try:
        table = load_access(body, hosts if isinstance(hosts, dict) else {})
    except ManifestError as exc:
        return LockProblem("unreadable", str(exc))
    if hashlib.sha256(canonical(table)).hexdigest() != data.get("sha256"):
        return LockProblem("hash_mismatch")
    return table


class LockCache:
    """`load_lock` for a long-running process: re-read only when the lock's
    mtime or size changes (or it appears or goes), checked on every call."""

    def __init__(self, vault: Path) -> None:
        self.vault = Path(vault)
        self._stamp: tuple[int, int, int, int] | None = None
        self._value: AccessTable | LockProblem = LockProblem("missing")
        self._loaded = False

    def get(self) -> AccessTable | LockProblem:
        stamp = self._stat()
        if self._loaded and stamp == self._stamp:
            return self._value
        value = load_lock(self.vault)
        settled = not (isinstance(value, LockProblem) and value.transient) and self._stat() == stamp
        self._value, self._stamp, self._loaded = value, stamp, settled
        return value

    def _stat(self) -> tuple[int, int, int, int] | None:
        """The lock's identity: a rename gives a new inode and ctime even
        where mtime is too coarse to change."""
        try:
            st = (self.vault / LOCK_PATH).stat()
        except OSError:
            return None
        return (st.st_ino, st.st_mtime_ns, st.st_ctime_ns, st.st_size)


def current_account(
    vault: Path, transcript_path: str | None = None, host: str | None = None,
    lock: AccessTable | LockProblem | None = None,
) -> Account:
    """The account this process runs under, identified from the approved
    lock, never the live manifest.

    A transcript inside an account's lock-recorded config folder (per host)
    names it, and wins over CLAUDE_CONFIG_DIR; else the account whose folder
    CLAUDE_CONFIG_DIR is. Unset CLAUDE_CONFIG_DIR, `~/.claude` and the
    personal folder the lock records are personal; anything else is foreign.
    """
    found = load_lock(vault) if lock is None else lock
    table = found if isinstance(found, AccessTable) else None
    host = host or host_key()
    others: list[tuple[str, Path]] = []
    personal = [personal_config_dir()]
    if table is not None:
        for account in table.accounts.values():
            folder = account_config_dir(table, account.id, host)
            if folder is None:
                continue
            if account.id == PERSONAL:
                personal.append(folder)
            else:
                others.append((account.id, folder))
    if transcript_path:
        transcript = Path(transcript_path)
        for account_id, folder in others:
            if inside(transcript, folder):
                return Account(account_id, "account")
        if any(inside(transcript, folder) for folder in personal):
            return PERSONAL_IDENTITY
    env = env_config_dir()
    if env is None:
        return PERSONAL_IDENTITY
    for account_id, folder in others:
        if same_folder(env, folder):
            return Account(account_id, "account")
    if any(same_folder(env, folder) for folder in personal):
        return PERSONAL_IDENTITY
    return FOREIGN


def run_as(
    account: Account, requested: str | None, lock: AccessTable | LockProblem, *, hook: bool = False,
) -> str | None:
    """The account ID a process runs as (None: personal), after narrowing.

    `requested` (`--scope`, ERUDITION_SCOPE) only narrows: the personal
    account may run as any account the approved lock holds; a non-personal
    account only as itself; a foreign account never. A hook (`hook=True`)
    asked for personal mode in a non-personal account does nothing, since
    that account runs its own narrowed hooks. Raises AccessRefused.
    """
    name = (requested or "").strip() or None
    problem = lock.kind if isinstance(lock, LockProblem) else "account not in access.lock"
    if account.kind == "foreign":
        if name:
            raise AccessRefused(NOT_APPROVED, f"CLAUDE_CONFIG_DIR is no approved account ({problem})")
        raise AccessRefused("personal mode skipped: CLAUDE_CONFIG_DIR is not the personal Claude account")
    if account.kind == "account":
        if name == account.id or (name is None and not hook):
            return account.id
        asked = f"account {name!r}" if name else "personal mode"
        raise AccessRefused(f"{asked} skipped: this Claude account is {account.id}")
    if name is None or name == PERSONAL:
        return None
    if not isinstance(lock, AccessTable):
        raise AccessRefused(NOT_APPROVED, f"{name}: {problem}")
    if name not in lock.accounts:
        known = ", ".join(sorted(a for a in lock.accounts if a != PERSONAL)) or "none"
        raise AccessRefused(f"unknown account {name!r}; approved accounts: {known}")
    return name


def approval_line(vault: Path, manifest: Manifest) -> str | None:
    """The one line `doctor` and the personal session-start show when the
    approved lock and the live manifest disagree; None when they agree, and
    always None for a vault with no `[access]` table and no lock, so a v5
    vault's personal output stays as it was."""
    lock_exists = (Path(vault) / LOCK_PATH).exists()
    if "access" not in manifest.access_source and not lock_exists:
        return None
    lock = load_lock(vault)
    if isinstance(lock, LockProblem):
        return f"access.lock {lock.kind}: {APPROVE_HINT}"
    try:
        live = manifest.access
    except ManifestError as exc:
        return f"access table unreadable ({exc}): fix System/machines.toml, then {APPROVE_HINT}"
    if canonical(live) != canonical(lock):
        return f"access table changed: {APPROVE_HINT}"
    return None


def table_for(run_as_id: str | None, manifest: Manifest, lock: AccessTable | LockProblem) -> AccessTable | LockProblem:
    """The table a process decides with: the live manifest's for the
    personal account, the approved lock's for any other, so an account can
    never widen its own grants by editing the manifest."""
    if run_as_id in (None, PERSONAL):
        return manifest.access
    if isinstance(lock, LockProblem):
        return lock
    if run_as_id not in lock.accounts:
        return LockProblem("missing", f"{run_as_id} is not in {LOCK_PATH}")
    return lock
