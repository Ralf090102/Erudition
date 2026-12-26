"""Accounts, zones and grants: who may read, write and log what.

An **account** is one Claude Code config folder (`personal`, `tundra`). A
**zone** is a named set of vault paths and code repos with a kind
(`professional/<org>`, `shared/<name>`); every path no zone claims is the
implicit `personal` zone. A **grant** gives an account `read`, `write` or
`log` on a zone; a **deny** entry is a path prefix the account may never
touch. The personal account may do anything inside the vault; every other
account only what its grants allow, and never the hard-denied paths.

`decide` is the one access question the rest of Erudition asks. The table
comes from the manifest's `[access]`/`[accounts]`/`[zones]` (schema 2).
"""

from __future__ import annotations

import functools
import hashlib
import itertools
import json
import os
import posixpath
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterable, Iterator, Mapping
import datetime as dt
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal
from urllib.parse import urlsplit

from erudition import dailynote, programs
from erudition.manifest import Manifest, ManifestError, folded, host_key, path_refused_under, path_under, same_path_key

if TYPE_CHECKING:
    from erudition.vaultscan import Scan

Action = Literal["read", "write", "log"]
ACTIONS: tuple[Action, ...] = ("read", "write", "log")
PERSONAL = "personal"
SCHEMA = 2
HARD_DENY = ("System/machines.toml", "System/access.lock", ".erudition")
DEFAULT_PROJECTS_NOTES = "01-Projects"
RESERVED_ACCOUNT_IDS = {"foreign", "skills"}
GENERIC = {"self", "profile", "index", "notes", "readme", "inbox", "career"}
ALLOWED_NAMES = re.compile(r"^(eru|erudition|eruvoice|eru-.*|mcp__.*)$", re.IGNORECASE)

_NAME = re.compile(r"[a-z0-9-]+")
# platform: only Windows refuses to open a note while another writer replaces it, and only briefly.
_NOTE_REPLACE_SECONDS = 1.0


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
    second = _judge(table, account, resolved, action)
    if not second.allowed:
        return Decision(False, zone, f"{second.rule} (through a link)", second.message)
    return first


def _judge(table: AccessTable, account: AccountSpec, clean: str, action: Action) -> Decision:
    zone = zone_of(table, clean)
    refusal = path_refusal(account.id)
    for label, entries in (("hard deny", HARD_DENY), ("deny", account.deny)):
        for entry in entries:
            if path_refused_under(clean, entry):
                return Decision(False, zone, f"{label} {entry}", refusal)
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
    refusal = f"{account_id} has no grant to log to this project"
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
    wanted = folded(name.strip())
    if not wanted or "/" in wanted or "\\" in wanted:
        return None
    candidates = [rel for rel in _project_notes(vault, projects_notes) if folded(Path(rel).stem) == wanted]
    if len(candidates) != 1:
        return None
    note = candidates[0]
    zone = zone_of(table, note)
    return note if all(zone_of(table, rel) == zone for rel, stem in _notes(vault) if stem == wanted) else None


def _project_notes(vault: Path, projects_notes: str, scan: Scan | None = None) -> list[str]:
    """`scan`: the vault's notes when the caller has them read."""
    if scan is None:
        return [rel for rel in _named_as_their_folder(vault, projects_notes) if _is_project(vault / rel)]
    return list(scan.derived.once(("project notes", projects_notes), None, lambda: [
        rel for rel in _named_as_their_folder(vault, projects_notes, scan) if _is_project_in(scan, rel)]))


def _named_as_their_folder(vault: Path, projects_notes: str, scan: Scan | None = None) -> Iterator[str]:
    """The notes that a project's can be, by where they are and their name."""
    if scan is not None:
        for first in _folders_in(scan, Path(projects_notes.strip("/"))):
            for folder in [first, *_folders_in(scan, first)]:
                rel = (folder / f"{folder.name}.md").as_posix()
                if scan.has(rel):
                    yield rel
        return
    root = vault / projects_notes.strip("/")
    if not root.is_dir():
        return
    for first in sorted(p for p in root.iterdir() if p.is_dir()):
        for folder in [first, *sorted(p for p in first.iterdir() if p.is_dir())]:
            note = folder / f"{folder.name}.md"
            if note.is_file():
                yield note.relative_to(vault).as_posix()


def _folders_in(scan: Scan, folder: Path) -> list[Path]:
    """The folders right in a folder of the vault, dot folders and linked
    ones too, in the order a listing of the disk is gone through."""
    rel = "" if folder == Path() else folder.as_posix()
    return scan.derived.once(("folders in", rel), None, lambda: sorted(folder / name for name in scan.folders_in(rel)))


def _is_project_in(scan: Scan, rel: str) -> bool:
    """As `_is_project` reads it: no note that isn't UTF-8 is one."""
    try:
        scan.text(rel)
        return scan.note(rel).frontmatter.get("type") == "project"
    except (OSError, UnicodeDecodeError):
        return False


def _notes(vault: Path, scan: Scan | None = None) -> Iterator[tuple[str, str]]:
    """(vault-relative path, `folded` stem) of every `.md` file outside
    dot folders and behind no link, folder by folder, each in name order."""
    from erudition.lint import names_by_folder

    if scan is not None:
        yield from ((rel, folded(rel.rpartition("/")[2][:-3])) for rel in (*scan.files, *scan.nowhere) if rel.endswith(".md"))
        return
    for folder, _, names in names_by_folder(vault):
        yield from ((f"{folder}{name}", folded(name[:-3])) for name in names if name.endswith(".md"))


def _is_project(note: Path) -> bool:
    from erudition.lint import parse_frontmatter

    try:
        text = dailynote.read_text(note, within=_NOTE_REPLACE_SECONDS if sys.platform == "win32" else 0)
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


def normalise_remote(url: str | None) -> Remote | None:
    """Parse `git@host:Owner/Repo.git`, `https://host/Owner/Repo(.git)`,
    `ssh://git@host[:port]/Owner/Repo` and alias hosts; None for anything
    else (a local path, an owner with no repo)."""
    text = (url or "").strip()
    if "://" in text:
        parts = urlsplit(text)
        host, path = (parts.hostname or ""), parts.path
        via_ssh = parts.scheme in ("ssh", "git+ssh")
    else:
        match = re.match(r"^(?:[^@/]+@)?(?P<host>[^:/]+):(?P<path>[^/].*)$", text)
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


def _ssh_config(alias: str) -> str | None:
    """`ssh -G <alias>` output, or None without an ssh binary or on failure."""
    try:
        result = subprocess.run(
            [programs.require("ssh"), "-G", "--", alias], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            timeout=5.0, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


@functools.cache
def resolve_ssh_alias(alias: str) -> str | None:
    """The hostname ssh connects to for `alias`, resolved once per process."""
    for line in (_ssh_config(alias) or "").splitlines():
        key, _, value = line.strip().partition(" ")
        if key.lower() == "hostname" and value.strip():
            return value.strip().lower()
    return None


def _prefix_matches(prefix: str, remote: Remote, resolve_aliases: bool = True) -> bool:
    """A `remotes` prefix matches on whole path segments; an alias host
    matches the prefix's host only when ssh resolves it to that hostname,
    and never without `resolve_aliases`."""
    want = prefix.split("/")
    have = [remote.host, remote.owner, *remote.repo.casefold().split("/")]
    if len(want) > len(have) or want[1:] != have[1 : len(want)]:
        return False
    if want[0] == remote.host:
        return True
    return resolve_aliases and remote.via_ssh and resolve_ssh_alias(remote.host) == want[0]


def _top_folder(repo_dir: Path, projects_root: Path) -> str | None:
    """The first folder under `projects_root` that holds `repo_dir`, or None
    when `repo_dir` is not strictly inside it."""
    for spell in (_absolute, _physical):
        repo, root = spell(repo_dir).parts, spell(projects_root).parts
        if len(repo) > len(root) and _starts_with(repo, root):
            return repo[len(root)]
    return None


def _starts_with(have: tuple[str, ...], want: tuple[str, ...]) -> bool:
    return [same_path_key(p) for p in have[: len(want)]] == [same_path_key(p) for p in want]


def _absolute(path: Path) -> Path:
    return Path(os.path.abspath(Path(path).expanduser()))


def _physical(path: Path) -> Path:
    """The path with symlinks followed, as `os.getcwd()` reports a hook's cwd."""
    try:
        return Path(path).expanduser().resolve()
    except (OSError, RuntimeError):
        return _absolute(path)


def repo_zone(
    table: AccessTable, repo_dir: Path, remote_url: str | None, projects_root: Path,
    *, automation_projects: Mapping[str, str] | None = None, vault: Path | None = None,
    projects_notes: str = DEFAULT_PROJECTS_NOTES, name_key: Callable[[str], str] = same_path_key,
    resolve_aliases: bool = True, note_of: Callable[[str], str | None] | None = None,
) -> str | None:
    """The zone a code repo belongs to, or None (unjudged).

    Outside `projects_root`: None. Inside: the zone claiming its top folder
    by name, then the zone whose `remotes` prefix matches its origin; else
    "personal" when the origin's owner is a personal `github` login (on any
    host), it has no origin or one that isn't a hosted remote (a local path,
    `file://`), or its folder maps (`[automation.projects]`) to
    a personal project note; else None. `name_key` is the form folder names
    are compared in; without `resolve_aliases` an ssh alias host matches no
    `remotes` prefix. `note_of` answers for `project_note` when the caller
    asks about many repos.
    """
    folder = _top_folder(repo_dir, projects_root)
    if folder is None:
        return None
    key = name_key(folder)
    for zone in table.zones.values():
        if any(name_key(name) == key for name in zone.repos):
            return zone.id
    remote = normalise_remote(remote_url)
    if remote is None:
        return PERSONAL
    claims = [z.id for z in table.zones.values() if any(_prefix_matches(p, remote, resolve_aliases) for p in z.remotes)]
    if claims:
        return claims[0] if len(claims) == 1 else None
    if remote.owner in table.accounts.get(PERSONAL, PERSONAL_ACCOUNT).github:
        return PERSONAL
    note_name = next((note for name, note in (automation_projects or {}).items() if same_path_key(name) == key), None)
    if note_name and vault is not None:
        note = note_of(note_name) if note_of else project_note(table, vault, note_name, projects_notes)
        if note is not None and zone_of(table, note) == PERSONAL:
            return PERSONAL
    return None



def linked_repo_zone(table: AccessTable, folder: str, remote_url: str | None) -> str | None:
    """`repo_zone` of a repo on another machine, judged by its path's text
    against every machine's `projects_root`. None outside them all, and when
    two of them give different answers. Letter case counts unless the path
    is on a Windows drive, and an ssh alias host claims nothing: what that
    machine's ssh config makes of it isn't known here."""
    key = str.casefold if _WINDOWS_DRIVE.fullmatch(_parts_elsewhere(folder)[0]) else str
    tops = {top for raw in table.projects_roots.values() if (top := _top_folder_elsewhere(folder, raw, key))}
    root = Path("/projects")
    zones = {repo_zone(table, root / top, remote_url, root, name_key=key, resolve_aliases=False) for top in tops}
    return next(iter(zones)) if len(zones) == 1 else None


_WINDOWS_DRIVE = re.compile(r"[A-Za-z]:")


def _top_folder_elsewhere(folder: str, projects_root: str, key: Callable[[str], str]) -> str | None:
    have, want = (_parts_elsewhere(text) for text in (folder, projects_root))
    if want[0] == "~":
        in_a_home = len(have) > 3 and key(have[1]) in (key("Users"), key("home"))
        have, want = (have[3:] if in_a_home else ()), want[1:]
    if ".." in have or not want or len(have) <= len(want):
        return None
    under = [key(part) for part in have[: len(want)]] == [key(part) for part in want]
    return have[len(want)] if under else None


def _parts_elsewhere(path: str) -> tuple[str, ...]:
    first, *rest = path.strip().replace("\\", "/").split("/")
    return first, *(part for part in rest if part not in ("", "."))


def refuse_legacy(data: Mapping[str, object], hosts: object) -> None:
    """Raise ManifestError for a manifest in the 0.6.x format: a `[scopes]`
    table, or a host section with `scope_config_dir`."""
    if "scopes" in data:
        raise ManifestError(
            "[scopes] is the 0.6.x format, which erudition 0.12 no longer reads. "
            "Install erudition-mcp==0.11.0, run its access migrate command, then upgrade."
        )
    sections = hosts.values() if isinstance(hosts, Mapping) else ()
    if any(isinstance(section, Mapping) and "scope_config_dir" in section for section in sections):
        raise ManifestError("scope_config_dir is the 0.6.x key; rename it to account_config_dir.")


def load_access(data: Mapping[str, object], hosts: Mapping[str, Mapping[str, object]]) -> AccessTable:
    """The access table from a parsed manifest: `[access]` schema 2, or none
    (personal only). A 0.6.x manifest is refused (`refuse_legacy`)."""
    refuse_legacy(data, hosts)
    if "access" not in data:
        if "accounts" in data or "zones" in data:
            raise ManifestError("[accounts] and [zones] need an [access] table with schema = 2")
        return AccessTable()
    head = _table(data["access"], "access")
    _no_unknown(head, {"schema"}, "access")
    if head.get("schema") != SCHEMA:
        raise ManifestError(f"access.schema must be {SCHEMA}, got {head.get('schema')!r}")
    zones = {zone_id: _zone(zone_id, raw) for zone_id, raw in _table(data.get("zones", {}), "zones").items()}
    raw_accounts = _table(data.get("accounts", {}), "accounts")
    defaults = {k: v for k, v in raw_accounts.items() if not isinstance(v, dict)}
    _no_unknown(defaults, {"skills", "claude_md"}, "accounts")
    default_skills = _names(defaults.get("skills", []), "accounts.skills")
    default_claude_md = _text(defaults["claude_md"], "accounts.claude_md") if "claude_md" in defaults else None
    accounts = {PERSONAL: PERSONAL_ACCOUNT}
    for account_id, raw in raw_accounts.items():
        if isinstance(raw, dict):
            accounts[account_id] = _account(account_id, raw, zones, default_skills, default_claude_md)
    table = _with_host_dirs(AccessTable(SCHEMA, accounts, zones), hosts)
    _validate(table, hosts)
    return table


def _zone(zone_id: str, raw: object) -> ZoneSpec:
    where = f'zones."{zone_id}"'
    match = re.fullmatch(r"(?P<kind>[a-z]+)/(?P<name>.+)", zone_id)
    if match is None:
        raise ManifestError(f"{where}: a zone ID is <kind>/<name> with kind professional or shared")
    kind, name = match["kind"], match["name"]
    if kind not in ("professional", "shared"):
        raise ManifestError(f"{where}: kind {kind!r} must be professional or shared")
    if not _NAME.fullmatch(name):
        raise ManifestError(f"{where}: zone names are lowercase letters, digits and '-'")
    block = _table(raw, where)
    _no_unknown(block, {"label", "notes", "repos", "remotes"}, where)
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
    if not _NAME.fullmatch(account_id) or account_id in RESERVED_ACCOUNT_IDS:
        raise ManifestError(
            f"{where}: account IDs are lowercase letters, digits and '-', "
            f"and not {', '.join(sorted(RESERVED_ACCOUNT_IDS))}"
        )
    if account_id == PERSONAL:
        extra = sorted(set(raw) - {"config_dir", "github"})
        if extra:
            raise ManifestError(
                f"{where}: {', '.join(extra)} doesn't apply to the personal account, which holds every grant"
            )
        return AccountSpec(
            id=PERSONAL,
            config_dir=_text(raw["config_dir"], f"{where}.config_dir") if "config_dir" in raw else None,
            github=tuple(n.lower() for n in _names(raw.get("github", []), f"{where}.github")),
        )
    _no_unknown(raw, {"config_dir", "grants", "deny", "github", "skills", "claude_md"}, where)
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


def _grants(raw: object, where: str, zones: Mapping[str, ZoneSpec]) -> tuple[Grant, ...]:
    if not isinstance(raw, list):
        raise ManifestError(f"{where}.grants must be a list of {{ zone, allow }} tables")
    grants: dict[str, Grant] = {}
    for item in raw:
        entry = _table(item, f"{where}.grants")
        _no_unknown(entry, {"zone", "allow"}, f"{where}.grants")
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


def _with_host_dirs(table: AccessTable, hosts: Mapping[str, Mapping[str, object]]) -> AccessTable:
    """Fill each account's per-host config folders from `[hosts.<k>]`
    `account_config_dir.<id>`."""
    per_account: dict[str, dict[str, str]] = {}
    roots: dict[str, str] = {}
    for host, section in hosts.items():
        if not isinstance(section, Mapping):
            continue
        root = section.get("projects_root")
        if isinstance(root, str) and root.strip():
            roots[host] = root.strip()
        overrides = section.get("account_config_dir")
        for account_id, raw in overrides.items() if isinstance(overrides, Mapping) else ():
            per_account.setdefault(str(account_id), {})[host] = _text(raw, f"hosts.{host}.account_config_dir.{account_id}")
    for account_id, by_host in per_account.items():
        if account_id not in table.accounts:
            raise ManifestError(f"hosts.{sorted(by_host)[0]}: config folder for unknown account {account_id!r}")
    accounts = {
        account_id: replace(spec, host_config_dirs=per_account.get(account_id, {}))
        for account_id, spec in table.accounts.items()
    }
    return AccessTable(table.schema, accounts, table.zones, roots)



def _validate(table: AccessTable, hosts: Mapping[str, object]) -> None:
    for a, b in itertools.combinations(table.zones.values(), 2):
        both = f'zones."{a.id}" and zones."{b.id}"'
        for pa, pb in itertools.product(a.notes, b.notes):
            if path_under(pa, pb) or path_under(pb, pa):
                raise ManifestError(f"{both}: notes {pa!r} and {pb!r} overlap")
        for repo in a.repos:
            if any(same_path_key(repo) == same_path_key(other) for other in b.repos):
                raise ManifestError(f"{both} both claim repo folder {repo}")
        for ra, rb in itertools.product(a.remotes, b.remotes):
            if _segment_prefix(ra, rb) or _segment_prefix(rb, ra):
                raise ManifestError(f"{both}: remote prefixes {ra} and {rb} overlap")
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


LOCK_PATH = "System/access.lock"
NOT_APPROVED = "access not approved for this account: ask the user"
CONFIG_ERROR = "the vault's configuration has an error: ask the user to run erudition doctor"
APPROVE_HINT = 'run "erudition access approve"'


def shown(text: str) -> str:
    """`text` as one line that a terminal, a hook's message or a page only
    shows: every character that isn't printable reads as its escape, ESC as
    `\\x1b`, a line break as `\\n`, a mark that turns the writing around as
    `\\u202e`. A link's text or a file's name comes from whoever wrote the
    note, and would otherwise move, hide or add lines. Shown twice is shown
    once."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in text)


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

    kind: Literal["missing", "unreadable", "hash_mismatch", "newer_schema"]
    detail: str = ""
    transient: bool = False


@dataclass(frozen=True)
class Account:
    """The Claude account a process runs under. `kind` is "personal", an
    approved non-personal "account", or "foreign": a config folder the
    approved lock doesn't know."""

    id: str
    kind: Literal["personal", "account", "foreign"]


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
    return _starts_with(have, want)


class AnothersFile(OSError):
    """What was to be written for one account lies in another one's config folder."""


def refuse_anothers(table: AccessTable, account_id: str, host: str | None, path: Path) -> None:
    """Raises AnothersFile when `path`, a file in a config folder of
    `account_id`, leads through a link into another account's: written, it
    would be that account's file. A link to anywhere else is the person's
    choice, as dotfile managers make them. Of two folders that are one, it is
    the account's whose path has no link on it."""
    own, real = path.parent, Path(os.path.realpath(path))
    for other in sorted(table.accounts):
        folder = account_config_dir(table, other, host)
        if other == account_id or folder is None or not inside(real, folder):
            continue
        if not inside(real, own) or (inside(folder, own) and not (same_folder(folder, own) and _without_a_link(own, folder))):
            raise AnothersFile(f"{path} leads into the config folder of {other}")


def _without_a_link(path: Path, beside: Path) -> bool:
    """Whether no link is on `path` below the folder that it shares with `beside`."""
    try:
        shared = os.path.commonpath([path, beside])
    except ValueError:
        shared = path.anchor
    return same_path_key(os.path.realpath(path)) == same_path_key(
        os.path.join(os.path.realpath(shared), os.path.relpath(path, shared)))


def lock_text(table: AccessTable, approved_on: str, approved_at: str) -> str:
    """`System/access.lock`: who approved it and when, the sha256 of the
    canonical table, then the table in the manifest's own shape, so the
    same reader (`load_access`) checks it."""
    q = _toml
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
            lines.append(f"github = {q(account.github)}")
            continue
        grants = ", ".join(f"{{ zone = {q(g.zone)}, allow = {q(g.allow)} }}" for g in account.grants)
        lines += [f"grants = [{grants}]", f"deny = {q(account.deny)}", f"skills = {q(account.skills)}"]
        if account.claude_md:
            lines.append(f"claude_md = {q(account.claude_md)}")
    for zone in table.zones.values():
        lines += [
            "",
            f"[zones.{q(zone.id)}]",
            f"label = {q(zone.label)}",
            f"notes = {q(zone.notes)}",
            f"repos = {q(zone.repos)}",
            f"remotes = {q(zone.remotes)}",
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


def _toml(value: str | tuple[str, ...]) -> str:
    """A TOML basic string, or an array of them: JSON's escapes are a subset
    of TOML's, and JSON writes a list of strings as TOML does."""
    return json.dumps(value, ensure_ascii=False)


def write_lock(vault: Path, table: AccessTable, host: str | None = None, now: dt.datetime | None = None) -> None:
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
    from erudition.dailynote import write_atomic
    from erudition.logline import vault_lock

    with vault_lock(Path(vault)):
        write_atomic(Path(vault), Path(vault) / LOCK_PATH, text, newline="\n")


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
    if re.search(r"^(<{7}|={7}|>{7})( |$)", text, re.MULTILINE):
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
        self._settled: tuple[tuple[int, int, int, int] | None, AccessTable | LockProblem] | None = None

    def get(self) -> AccessTable | LockProblem:
        stamp, kept = self._stat(), self._settled
        if kept and kept[0] == stamp:
            return kept[1]
        value = load_lock(self.vault)
        settled = not (isinstance(value, LockProblem) and value.transient) and self._stat() == stamp
        self._settled = (stamp, value) if settled else None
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
    vault: Path, transcript_path: str | None = None, lock: AccessTable | LockProblem | None = None,
) -> Account:
    """The account this process runs under, identified from the approved
    lock, never the live manifest.

    A transcript inside an account's lock-recorded config folder (per host)
    names it, and wins over CLAUDE_CONFIG_DIR; else the account whose folder
    CLAUDE_CONFIG_DIR is. Unset CLAUDE_CONFIG_DIR, `~/.claude` and the
    personal folder the lock records are personal; anything else is foreign.
    A lock that exists but can't be trusted names no work folder, so a
    transcript outside the personal folder is foreign whatever the
    environment says.
    """
    found = load_lock(vault) if lock is None else lock
    host = host_key()
    folders = [(PERSONAL_IDENTITY, personal_config_dir())]
    if isinstance(found, AccessTable):
        for account_id in found.accounts:
            folder = account_config_dir(found, account_id, host)
            if folder is not None:
                folders.append((PERSONAL_IDENTITY if account_id == PERSONAL else Account(account_id, "account"), folder))
    folders.sort(key=lambda known: known[0] is PERSONAL_IDENTITY)
    if transcript_path:
        transcript = Path(transcript_path)
        owner = next((account for account, folder in folders if inside(transcript, folder)), None)
        if owner:
            return owner
        if isinstance(found, LockProblem) and found.kind != "missing":
            return FOREIGN
    env = env_config_dir()
    if env is None:
        return PERSONAL_IDENTITY
    return next((account for account, folder in folders if same_folder(env, folder)), FOREIGN)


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


def approval_line(vault: Path, manifest: Manifest, lock: AccessTable | LockProblem | None = None) -> str | None:
    """The one line `doctor` and the personal session-start show when the
    approved lock and the live manifest disagree; None when they agree, and
    always None for a vault with no `[access]` table and no lock, so a
    personal-only vault shows nothing. `lock`: the lock when the caller has
    it read."""
    if "access" not in manifest.access_source and not (Path(vault) / LOCK_PATH).exists():
        return None
    lock = lock or load_lock(vault)
    if isinstance(lock, LockProblem):
        return f"access.lock {lock.kind}: {APPROVE_HINT}"
    if canonical(manifest.access) != canonical(lock):
        return f"access table changed: {APPROVE_HINT}"
    return None


class ScopeError(RuntimeError):
    """Raised when a process asks to run as an account the approved lock doesn't hold."""


@dataclass(frozen=True)
class AccountView:
    """What one non-personal account may see and do in the vault, from its
    approved table (`load_lock`). The MCP server, the hooks and the digest
    ask it every access question through `decide`. `scan`: the vault's notes
    when the caller has them read; it decides nothing."""

    account: str
    table: AccessTable
    vault_path: Path
    scan: Scan | None = field(default=None, compare=False, repr=False)

    @property
    def name(self) -> str:
        return self.account

    def decision(self, rel: str | Path, action: Action) -> Decision:
        return decide(self.table, self.account, rel, action, self.vault_path)

    def may(self, rel: str | Path, action: Action) -> bool:
        return self.decision(rel, action).allowed

    def visible(self, paths: list[str]) -> list[str]:
        return [p for p in paths if self.may(p, "read")]

    def zone_notes(self, action: Action) -> tuple[str, ...]:
        """The `notes` entries of every zone the account holds `action` on."""
        account = self.table.accounts[self.account]
        return tuple(
            entry for zone in self.table.zones.values() if account.allows(zone.id, action) for entry in zone.notes
        )

    def covers_folder(self, rel: str | Path) -> Literal["inside", "contains", "outside"]:
        """How a folder argument relates to what the account may read:
        "inside" a readable path, "contains" one (an ancestor, or the vault
        root), or wholly "outside"."""
        clean = normalise(rel)
        if clean is None:
            return "outside"
        if self.may(clean, "read"):
            return "inside"
        if clean == "" or any(path_under(entry, clean) for entry in self.zone_notes("read")):
            return "contains"
        return "outside"

    def projects(self, projects_root: str = DEFAULT_PROJECTS_NOTES) -> list[str]:
        """Project note names the account may log to (`decide_log`'s rule),
        found with one walk of the vault, or in the view's `scan`. Without
        one it is read from disk on every call."""
        if self.scan is None:
            return self._projects(projects_root)
        return list(self.scan.derived_for(self).once(("projects", projects_root), None, lambda: self._projects(projects_root)))

    def _projects(self, projects_root: str) -> list[str]:
        candidates = _project_notes(self.vault_path, projects_root, self.scan)
        if not candidates:
            return []
        by_stem: dict[str, list[str]] = {}
        for rel, stem in _notes(self.vault_path, self.scan):
            by_stem.setdefault(stem, []).append(rel)
        stems = [folded(Path(c).stem) for c in candidates]
        return [
            Path(note).stem
            for note, stem in zip(candidates, stems, strict=True)
            if stems.count(stem) == 1
            and all(zone_of(self.table, rel) == zone_of(self.table, note) for rel in by_stem.get(stem, []))
            and self.may(note, "log")
        ]

    def unread_projects(self, projects_root: str = DEFAULT_PROJECTS_NOTES) -> Iterator[str]:
        """The names `projects` leaves out although the account may log
        there: what their notes hold can't be read now. In the view's `scan`,
        or from disk, where each that is held is waited for."""
        for rel in _named_as_their_folder(self.vault_path, projects_root, self.scan):
            if not self.may(rel, "log"):
                continue
            try:
                self.scan.raw(rel) if self.scan else dailynote.bytes_in(self.vault_path / rel)
            except OSError:
                yield Path(rel).stem

    def project_named(self, name: str, projects_root: str = DEFAULT_PROJECTS_NOTES) -> str | None:
        """The loggable project `name` refers to, as its note's own name, or
        None. Names compare like `decide_log`'s: case and Unicode form aside."""
        wanted = folded(name.strip())
        return next((p for p in self.projects(projects_root) if folded(p) == wanted), None)


def title(note: Path) -> str:
    """A note's H1 without link brackets or emphasis, else its file name."""
    try:
        text = note.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return note.stem
    match = re.search(r"^# (.+)$", text, re.MULTILINE)
    found = match.group(1).strip() if match else note.stem
    return re.sub(r"\[\[|\]\]|[*_`]", "", found).strip()


Closed = Callable[[OSError], object]


def walk(folder: Path, closed: Closed | None = None) -> Iterator[tuple[Path, list[str], list[str]]]:
    """`folder` and each folder below it, as (path, names of its folders,
    names of its files). It goes through no link and no junction, which can
    lead in a circle. `closed` is told of each folder that is there and can't
    be listed or entered."""
    from erudition.lint import is_junction

    def told(exc: OSError) -> None:
        if closed is not None and not isinstance(exc, (FileNotFoundError, NotADirectoryError)):
            closed(exc)

    for at, below, names in os.walk(folder, onerror=told):
        try:
            os.stat(os.path.join(at, os.curdir))
        except OSError as exc:
            told(exc)
        folders = sorted(below)
        below[:] = [name for name in folders if not is_junction(os.path.join(at, name))]
        yield Path(at), folders, names


def notes_under(folder: Path, recursive: bool = True, closed: Closed | None = None) -> list[Path]:
    """Every note in `folder`, and with `recursive` in the folders `walk`
    finds below it."""
    folders = walk(folder, closed) if recursive else itertools.islice(walk(folder, closed), 1)
    return sorted(at / name for at, _, names in folders for name in names
                  if name.lower().endswith(".md") and os.path.isfile(at / name))


def personal_notes(vault: Path, projects_root: str = DEFAULT_PROJECTS_NOTES, closed: Closed | None = None) -> list[Path]:
    """Every note the personal-term list is built from; `closed` as in `walk`.

    Terms that mark a note as personal: the H1 and the file name of every note
    under `02-Areas/`, `05-Self/`, top-level `00-Inbox/` and every project
    folder. `scripts/transcript_grep.py` greps a work session's transcript for
    them; `erudition zone add`/`grant` scan a zone about to be shared for them.

    Matching is whole-word and case-insensitive. Titles shorter than three
    characters, a few generic words that would match ordinary code, and tool,
    skill and MCP names (`Erudition`, `mcp__*`, `ALLOWED_NAMES`) are never terms.
    """
    notes = [note for folder in ("02-Areas", "05-Self") for note in notes_under(vault / folder, closed=closed)]
    notes += notes_under(vault / "00-Inbox", False, closed)
    for projects, folders, _ in itertools.islice(walk(vault / projects_root, closed), 1):
        notes += [note for name in folders for note in notes_under(projects / name, closed=closed)]
    return notes


def is_term(text: str) -> bool:
    return len(text) >= 3 and text.lower() not in GENERIC and not ALLOWED_NAMES.match(text)


def note_terms(notes: Iterable[Path], keep: Callable[[str], bool]) -> list[str]:
    """The H1 and file name of each note that `is_term` and `keep` accept,
    deduplicated case-insensitively, sorted."""
    found: dict[str, str] = {}
    for note in notes:
        for candidate in {title(note), note.stem}:
            if is_term(candidate) and keep(candidate):
                found.setdefault(candidate.lower(), candidate)
    return sorted(found.values(), key=str.lower)


def pattern(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-]){re.escape(term)}(?![\w-])", re.IGNORECASE)
