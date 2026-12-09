"""`erudition access` and `erudition zone`: see, change, approve, export and
purge access.

    erudition access show <account> [--path REL]
    erudition access approve [--yes]
    erudition access suggest <zone>
    erudition access migrate [--dry-run]
    erudition access export <zone> <out>
    erudition access purge <account> [--apply] [--yes]
    erudition zone add <kind>/<name> [--label L] [--notes P ...] [--repos R ...] [--remotes U ...] [--yes]
    erudition zone grant <account> <zone> <actions> [--yes]
    erudition zone revoke <account> <zone> [<actions>]

Every command runs as the personal account only. `migrate`, `zone …` and
`scope add` edit `System/machines.toml` as text: they insert, replace or
remove whole tables and keep every other row (comments, host sections, key
order, line endings) byte for byte, through a temp file and a rename. A
table they replace (`zone grant` and `revoke` rewrite `[accounts.<id>]`) is
written fresh, without the comments it held. A change reaches a
non-personal account only after `access approve` writes `System/access.lock`.

Sharing a zone (`zone add shared/…`, `zone grant` on a `shared/*` zone)
first scans what it would share for personal content; with hits the command
asks, and without a terminal it needs `--yes`.

`approve` (for the zones its diff widens), `zone grant` (with `read`) and
`access suggest` offer the files a zone's notes link to that its readers
can't read (`erudition.suggest`), one `[y/N]` each. An accepted offer is an
ordinary manifest change; under `--yes` or without a terminal the offers
are only listed. `approve` writes the manifest before the lock, so a crash
between the two leaves a diff the next `approve` completes.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from erudition import access, dailynote, denyrules, logline, refusals, suggest, terms
from erudition.access import ACTIONS, PERSONAL, AccessTable
from erudition.git_utils import run_git
from erudition.interface import Interface, InterfaceError, load_interface
from erudition.lint import parse_frontmatter
from erudition.manifest import DEFAULT_MANIFEST_PATH, ManifestError, host_key, load_manifest, path_under

Ask = Callable[[str], str]

DEFAULT_REFERENCE_NOTES = ("Memory/writing.md", "Templates")
REFUSAL_DAYS = 7
_NAME_RE = re.compile(r"[a-z0-9-]+")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(date|title)(?::([^}]*))?\s*\}\}")
_HEADER_RE = re.compile(r"^\s*\[(?!\[)(?P<inner>[^\[\]]+)\]\s*(?:#.*)?$")
_ANY_HEADER_RE = re.compile(r"^\s*\[")
_BARE_KEY_RE = re.compile(r"[A-Za-z0-9_-]+")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_RE = re.compile(r"(?<![\w.])\+?\(?\d[\d ().-]{5,}\d(?![\w.])")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SECRET_NAME_RE = re.compile(r"^(\.env.*|.*\.pem|.*\.key|credentials.*|id_rsa.*)$", re.IGNORECASE)
_TAG_RE = re.compile(r"\((?P<tag>[^()]+)\)(?:\s+\^[A-Za-z0-9-]+)?\s*$")
_SCAN_MAX_BYTES = 1_000_000


class AccessCliError(Exception):
    """A refusal: the message is printed and the command exits `code`."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def _vault(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    from erudition.config import load_config

    return load_config().vault_path


def _require_personal(vault: Path, what: str) -> None:
    account = access.current_account(vault)
    if account.kind != "personal":
        raise AccessCliError(f"Refused: only the personal account can {what} (this is {account.id}).")


def _confirm(question: str, yes: bool, ask: Ask) -> bool:
    """True when the user agrees. Without a terminal and without --yes it
    refuses with exit 2, so a script never hangs on a prompt."""
    if yes:
        return True
    if not sys.stdin.isatty():
        raise AccessCliError("rerun with --yes", 2)
    try:
        answer = ask(f"{question} [y/N] ")
    except EOFError:
        # platform: Windows reports NUL as a terminal, so `< NUL` passes isatty and ends at the prompt
        raise AccessCliError("rerun with --yes", 2) from None
    return answer.strip().lower() in ("y", "yes")


def _offered(question: str, yes: bool, ask: Ask) -> bool | None:
    """True only when the user answers yes at a terminal, False for any
    other answer, None (also a no) when no answer can come: `--yes`, no
    terminal, end of input. Unlike `_confirm` it never accepts by itself."""
    if yes or not sys.stdin.isatty():
        return None
    try:
        answer = ask(f"{question} [y/N] ")
    except EOFError:
        # platform: Windows reports NUL as a terminal, so `< NUL` passes isatty and ends at the prompt
        return None
    return answer.strip().lower() in ("y", "yes")


def _interface(vault: Path) -> Interface | None:
    try:
        return load_interface(vault, load_manifest(vault))
    except (InterfaceError, ManifestError):
        return None


def _projects_root(interface: Interface | None) -> str:
    return interface.folders.projects.strip("/") if interface else access.DEFAULT_PROJECTS_NOTES


def _header_key(row: str) -> tuple[str, ...] | None:
    match = _HEADER_RE.match(row)
    if match is None:
        return None
    try:
        data: object = tomllib.loads(f"[{match['inner']}]\n")
    except tomllib.TOMLDecodeError:
        return None
    key: list[str] = []
    while isinstance(data, dict) and len(data) == 1:
        name = next(iter(data))
        key.append(name)
        data = data[name]
    return tuple(key)


def _array_key(row: str) -> tuple[str, ...] | None:
    """The key of a `[[array.of.tables]]` header row, else None."""
    match = re.match(r"^\s*\[\[(?P<inner>[^\[\]]+)\]\]\s*(?:#.*)?$", row)
    return _header_key(f"[{match['inner']}]") if match else None


def _table_spans(rows: list[str], wanted: Callable[[tuple[str, ...]], bool]) -> list[tuple[int, int]]:
    """(header row, past-last row) of every table whose key `wanted` accepts.
    Blank and comment rows just above the next header belong to that header."""
    spans = []
    for start, row in enumerate(rows):
        key = _header_key(row)
        if key is None or not wanted(key):
            continue
        end = next((i for i in range(start + 1, len(rows)) if _ANY_HEADER_RE.match(rows[i])), len(rows))
        if end < len(rows):
            while end > start + 1 and (not rows[end - 1].strip() or rows[end - 1].lstrip().startswith("#")):
                end -= 1
        spans.append((start, end))
    return spans


def _toml_key(name: str) -> str:
    return name if _BARE_KEY_RE.fullmatch(name) else json.dumps(name, ensure_ascii=False)


def _toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, Mapping):
        return "{ " + ", ".join(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise AccessCliError(f"can't write {value!r} to the manifest")


def _table_rows(key: tuple[str, ...], block: Mapping[str, object]) -> list[str]:
    return ["[" + ".".join(_toml_key(k) for k in key) + "]"] + [
        f"{_toml_key(k)} = {_toml_value(v)}" for k, v in block.items()
    ]


def set_table(text: str, key: tuple[str, ...], block: Mapping[str, object] | None) -> str:
    """`text` with table `key` replaced by `block` (appended when missing,
    removed when `block` is None); every other row unchanged."""
    rows = text.split("\n")
    spans = _table_spans(rows, lambda found: found == key)
    if not spans:
        if block is None:
            return text
        return text.rstrip("\n") + "\n\n" + "\n".join(_table_rows(key, block)) + "\n"
    start, end = spans[0]
    rows[start:end] = [] if block is None else _table_rows(key, block)
    if block is None and 0 < start < len(rows) and not rows[start - 1].strip() and not rows[start].strip():
        del rows[start]
    return "\n".join(rows)


def remove_tables(text: str, first: str) -> str:
    """`text` without any table whose key starts with `first`."""
    rows = text.split("\n")
    for start, end in reversed(_table_spans(rows, lambda key: key[:1] == (first,))):
        del rows[start:end]
        if 0 < start < len(rows) and not rows[start - 1].strip() and not rows[start].strip():
            del rows[start]
    return "\n".join(rows)


def _manifest_path(vault: Path) -> Path:
    return vault / DEFAULT_MANIFEST_PATH


def _raw(vault: Path) -> tuple[str, dict]:
    """The manifest as text with `\n` newlines, and parsed."""
    path = _manifest_path(vault)
    text = dailynote.read(path)[0] if path.is_file() else ""
    try:
        return text, tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise AccessCliError(f"Can't read {DEFAULT_MANIFEST_PATH}: {exc}") from exc


def table_of(text: str) -> AccessTable:
    """The access table `text` declares, validated as `load_manifest` would."""
    data = tomllib.loads(text)
    hosts = data.get("hosts", {})
    return access.load_access(data, hosts if isinstance(hosts, dict) else {})


def _checked_table(text: str) -> AccessTable:
    try:
        return table_of(text)
    except (ManifestError, tomllib.TOMLDecodeError) as exc:
        raise AccessCliError(f"Nothing changed: {exc}") from exc


def _write_manifest(vault: Path, text: str) -> AccessTable:
    """Write `text` (`\n` newlines) over the manifest in the file's own
    line ending, by a temp file in `.erudition/` and a rename; restore the
    old file if `load_manifest` then refuses it."""
    table = _checked_table(text)
    path = _manifest_path(vault)
    original = dailynote.read(path) if path.is_file() else None
    newline = original[1] if original else "\n"
    dailynote.write_atomic(vault, path, text.replace("\n", newline), newline="")
    try:
        load_manifest(vault)
    except ManifestError as exc:
        if original is None:
            path.unlink()
        else:
            dailynote.write_atomic(vault, path, original[0].replace("\n", original[1]), newline="")
        raise AccessCliError(f"Nothing changed, manifest restored: {exc}") from exc
    return table


def _v6_text(text: str, data: dict) -> str:
    """`text` ready for v6 tables: refuses a v5 `[scopes]` manifest and adds
    `[access] schema = 2` when missing."""
    if "scopes" in data:
        raise AccessCliError("The manifest still has v5 [scopes]: run `erudition access migrate` first.")
    if "access" in data:
        return text
    return set_table(text, ("access",), {"schema": access.SCHEMA})


def _list(values: Sequence[str]) -> str:
    return ", ".join(values) or "none"


def refusal_summary(vault: Path, account_id: str, now: dt.datetime | None = None) -> tuple[int, Counter, Counter]:
    """(total, by rule, by path) of the account's refusals in the last 7 days."""
    since = (now or dt.datetime.now(dt.timezone.utc)) - dt.timedelta(days=REFUSAL_DAYS)
    rules: Counter = Counter()
    paths: Counter = Counter()
    total = 0
    for entry in refusals.read(vault):
        if entry.get("account") != account_id:
            continue
        try:
            when = dt.datetime.strptime(str(entry.get("ts")), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if when < since:
            continue
        total += 1
        rules[str(entry.get("rule"))] += 1
        if entry.get("path"):
            paths[str(entry.get("path"))] += 1
    return total, rules, paths


def show(vault: Path, account_id: str, path: str | None = None, now: dt.datetime | None = None) -> str:
    _require_personal(vault, "see access")
    from erudition.bootstrap import SCOPE_HOOKS

    manifest = load_manifest(vault)
    table = manifest.access
    spec = table.accounts.get(account_id)
    if spec is None:
        known = ", ".join(sorted(table.accounts))
        raise AccessCliError(f"Unknown account {account_id!r}. Known accounts: {known}")
    host = host_key()
    out = [f"Account {account_id}"]
    if account_id == PERSONAL:
        out.append("Zones: every zone (the personal account holds every grant)")
    else:
        out.append("Zones:")
        for grant in spec.grants:
            zone = table.zones[grant.zone]
            out.append(f"  {zone.id} ({', '.join(grant.allow)}): notes {_list(zone.notes)}; "
                       f"repos {_list(zone.repos)}; remotes {_list(zone.remotes)}")
        out.append(f"Deny: {_list(spec.deny)}")
        out.append(f"Skills: {_list(spec.skills)}")
        out.append(f"CLAUDE.md: {spec.claude_md or 'none'}")
        out.append("Hooks: " + ", ".join(f"erudition hook {hook}" for _, _, hook in SCOPE_HOOKS))
        writable = [table.zones[g.zone] for g in spec.grants if "write" in g.allow]
        out.append(f"Commits to: repos {_list([r for z in writable for r in z.repos])}; "
                   f"remotes {_list([r for z in writable for r in z.remotes])}")
        folder = access.account_config_dir(table, account_id, host)
        out.append(f"Config folder: {folder if folder else 'none set'}")
        out += _linked_not_granted(vault, table, account_id)
    lock = access.load_lock(vault)
    if isinstance(lock, access.LockProblem):
        out.append(f"Lock: {lock.kind}: run `erudition access approve` (until then every non-personal account is refused)")
    else:
        out.append(f"Lock: {access.approval_line(vault, manifest) or 'matches the live table'}")
    total, rules, paths = refusal_summary(vault, account_id, now)
    out.append(f"Refusals (last {REFUSAL_DAYS} days): {total}")
    out += [f"  {count} × {rule}" for rule, count in rules.most_common()]
    if paths:
        out.append("  top paths: " + ", ".join(f"{p} ({n})" for p, n in paths.most_common(5)))
    if path is not None:
        out.append(f"Path {path}:")
        for action in ACTIONS:
            decision = access.decide(table, account_id, path, action, vault)
            mark = "✓" if decision.allowed else "✗"
            out.append(f"  {action} {mark} zone {decision.zone or '-'}: {decision.rule}")
    return "\n".join(out)


def _linked_not_granted(vault: Path, table: AccessTable, account_id: str) -> list[str]:
    """Each file the account's readable shared zones link to that it can't
    read, with its kind; unresolved and never-grantable links are left out."""
    readable = [g.zone for g in table.accounts[account_id].grants
                if "read" in g.allow and table.zones[g.zone].kind == "shared"]
    found = suggest.find(vault, table, readable, lambda _table, _zone: (account_id,))
    linked = [f"  {target} ({kind})" for target, kind in found.kinds().items()
              if kind not in (suggest.UNRESOLVED, suggest.NEVER_GRANTABLE)]
    return ["Linked, not granted:", *linked] if linked else ["Linked, not granted: none"]


def _shown(value: object) -> str:
    if value is None:
        return "none"
    if isinstance(value, list):
        return ",".join(str(v) for v in value) or "none"
    if isinstance(value, dict):
        return ",".join(f"{k}={v}" for k, v in value.items()) or "none"
    return str(value)


def diff_lines(old: AccessTable, new: AccessTable) -> list[str]:
    """One `+`, `-` or `~` line per change from `old` to `new`."""
    a, b = json.loads(access.canonical(old)), json.loads(access.canonical(new))
    out: list[str] = []
    for host in sorted(set(a["projects_roots"]) | set(b["projects_roots"])):
        was, now = a["projects_roots"].get(host), b["projects_roots"].get(host)
        if was != now:
            out.append(f"~ projects_root {host} {_shown(was)} -> {_shown(now)}")
    for zone_id in sorted(set(a["zones"]) | set(b["zones"])):
        was, now = a["zones"].get(zone_id), b["zones"].get(zone_id)
        if was is None:
            out.append(f"+ zone {zone_id}")
        elif now is None:
            out.append(f"- zone {zone_id}")
        else:
            out += [f"~ {key} {zone_id} {_shown(was.get(key))} -> {_shown(now[key])}"
                    for key in sorted(now) if was.get(key) != now[key]]
    for account_id in sorted(set(a["accounts"]) | set(b["accounts"])):
        was, now = a["accounts"].get(account_id), b["accounts"].get(account_id)
        if now is None:
            out.append(f"- account {account_id}")
            continue
        if was is None:
            out.append(f"+ account {account_id}")
        old_grants = {g["zone"]: g["allow"] for g in (was or {}).get("grants", [])}
        new_grants = {g["zone"]: g["allow"] for g in now["grants"]}
        for zone_id in sorted(set(old_grants) | set(new_grants)):
            if zone_id not in old_grants:
                out.append(f"+ grant {account_id} {zone_id} {_shown(new_grants[zone_id])}")
            elif zone_id not in new_grants:
                out.append(f"- grant {account_id} {zone_id} {_shown(old_grants[zone_id])}")
            elif old_grants[zone_id] != new_grants[zone_id]:
                out.append(f"~ grant {account_id} {zone_id} {_shown(old_grants[zone_id])} -> {_shown(new_grants[zone_id])}")
        if was is not None:
            out += [f"~ {key} {account_id} {_shown(was.get(key))} -> {_shown(now[key])}"
                    for key in sorted(now) if key != "grants" and was.get(key) != now[key]]
    return out


def approve(vault: Path, yes: bool = False, ask: Ask = input) -> str:
    _require_personal(vault, "approve access")
    try:
        table = load_manifest(vault).access
    except ManifestError as exc:
        raise AccessCliError(f"Nothing approved: {exc}") from exc
    lock = access.load_lock(vault)
    if isinstance(lock, AccessTable):
        lines = diff_lines(lock, table)
        if not lines:
            changes = denyrules.regenerate(vault, lock, hashlib.sha256(access.canonical(lock)).hexdigest(), host_key())
            done = f" Deny rules: {len(changes)} change(s)." if changes else ""
            return "\n".join([f"The live access table is already approved; nothing changed.{done}",
                              *_refresh_claude_mds(vault, lock)])
    else:
        lines = ["first approval"] if lock.kind == "missing" else [f"first approval (access.lock {lock.kind})"]
    print("\n".join(lines), flush=True)
    old = lock if isinstance(lock, AccessTable) else None
    text, data = _raw(vault)
    v5 = "scopes" in data
    found = suggest.scan(vault, table, suggest.source_zones(old, table))
    text, accepted, offered = _suggestions(vault, text, found, yes or v5, ask)
    if v5 and offered:
        print("The manifest still has v5 [scopes]: run `erudition access migrate` to accept suggestions.",
              flush=True)
    if accepted:
        _write_manifest(vault, text)
        table = load_manifest(vault).access
        print("\n".join(["Diff with the accepted suggestions:", *(diff_lines(old, table) if old else lines)]),
              flush=True)
    unwritten = (f"Manifest updated with {accepted} suggestion(s); the lock was not written. "
                 "Run `erudition access approve` again to apply it.")
    try:
        approved = _confirm("Approve these changes?", yes, ask)
    except AccessCliError as exc:
        raise AccessCliError(f"{exc}. {unwritten}" if accepted else str(exc), exc.code) from None
    if not approved:
        raise AccessCliError(unwritten if accepted else "Not approved; nothing changed.")
    try:
        access.write_lock(vault, table)
    except access.AccessRefused as exc:
        refused = f"Refused: {exc} ({exc.detail})"
        raise AccessCliError(f"{refused}. {unwritten}" if accepted else refused) from exc
    sha = hashlib.sha256(access.canonical(table)).hexdigest()
    changes = denyrules.regenerate(vault, table, sha, host_key())
    out = [f"Approved: wrote {access.LOCK_PATH} (sha256 {sha[:12]})."]
    if changes:
        out.append(f"Deny rules: {len(changes)} change(s).")
    out += _refresh_claude_mds(vault, table)
    out.append("Other machines pick it up on their next git pull.")
    return "\n".join(out)


def _refresh_claude_mds(vault: Path, table: AccessTable) -> list[str]:
    """Re-render the CLAUDE.md of each non-personal account in `table` whose
    config folder is on this host, from the lock just approved; one line per
    file written, template missing or write failed (the lock is already
    written, so a failure is reported, not raised), nothing for an unchanged
    account."""
    from erudition import bootstrap

    manifest = load_manifest(vault)
    out = []
    for account_id in sorted(table.accounts):
        if account_id == access.PERSONAL or bootstrap.scope_claude_md_path(vault, account_id) is None:
            continue
        try:
            wrote = bootstrap.refresh_scope_claude_md(vault, manifest, account_id)
        except (OSError, UnicodeError) as exc:
            out.append(f"CLAUDE.md: {account_id} not re-rendered: {type(exc).__name__}: {exc}")
            continue
        if wrote:
            out.append(f"CLAUDE.md: re-rendered for {account_id}")
        elif rel := bootstrap.missing_scope_template(vault, manifest, account_id):
            out.append(f"CLAUDE.md: {account_id} has no template at {rel}")
    return out


def _account_block(spec: access.AccountSpec) -> dict[str, object]:
    block: dict[str, object] = {}
    if spec.config_dir:
        block["config_dir"] = spec.config_dir
    block["grants"] = [{"zone": g.zone, "allow": list(g.allow)} for g in spec.grants]
    if spec.deny:
        block["deny"] = list(spec.deny)
    if spec.skills:
        block["skills"] = list(spec.skills)
    if spec.claude_md:
        block["claude_md"] = spec.claude_md
    return block


def _zone_block(zone: access.ZoneSpec) -> dict[str, object]:
    block: dict[str, object] = {}
    if zone.label != zone.name:
        block["label"] = zone.label
    block["notes"] = list(zone.notes)
    if zone.repos:
        block["repos"] = list(zone.repos)
    if zone.remotes:
        block["remotes"] = list(zone.remotes)
    return block


def migrate(vault: Path, dry_run: bool = False) -> str:
    _require_personal(vault, "migrate access")
    text, data = _raw(vault)
    if "access" in data:
        raise AccessCliError("Refused: the manifest already has an [access] table; nothing to migrate.")
    if "scopes" not in data:
        raise AccessCliError("Nothing to migrate: the manifest has no [scopes].")
    try:
        old = access.load_access(data, data.get("hosts", {}))
    except ManifestError as exc:
        raise AccessCliError(f"Not migrated: {exc}") from exc
    new = set_table(remove_tables(text, "scopes"), ("access",), {"schema": access.SCHEMA})
    for zone in old.zones.values():
        new = set_table(new, ("zones", zone.id), _zone_block(zone))
    for spec in old.accounts.values():
        if spec.id != PERSONAL:
            new = set_table(new, ("accounts", spec.id), _account_block(spec))
    migrated = table_of(new)
    if access.canonical(migrated) != access.canonical(old):
        raise AccessCliError("Not migrated: the v6 tables would read as a different table (a bug; please report it).")
    if dry_run:
        return f"Dry run: {DEFAULT_MANIFEST_PATH} would become:\n\n{new}"
    _write_manifest(vault, new)
    return f"Migrated [scopes] to [access], [accounts] and [zones] in {DEFAULT_MANIFEST_PATH}.\nNext: erudition access approve"


def _files_under(vault: Path, entries: Sequence[str]) -> list[Path]:
    """Every file at or under `entries` whose link-resolved path is still
    under the same entry: a link out of the zone is left behind."""
    root = vault.resolve()
    found: list[Path] = []
    for entry in entries:
        path = vault / entry
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = sorted(p for p in path.rglob("*") if p.is_file() and not p.name.startswith(".git"))
        else:
            continue
        for candidate in candidates:
            try:
                real = candidate.resolve().relative_to(root).as_posix()
            except (OSError, ValueError):
                continue
            if path_under(real, entry):
                found.append(candidate)
    return found


def _phone(match: str) -> bool:
    digits = sum(c.isdigit() for c in match)
    return digits >= 7 and any(c in " ().-" for c in match.strip("+"))


def _scan_text(label: str, text: str, checks: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        for kind, regex in checks:
            for match in regex.finditer(_DATE_RE.sub(lambda m: " " * len(m.group(0)), line) if kind == "phone" else line):
                if kind == "phone" and not _phone(match.group(0)):
                    continue
                hits.append(f"{label}:{number}: {kind}: {match.group(0).strip()}")
    return hits


def _read_small(path: Path) -> str | None:
    try:
        if path.stat().st_size > _SCAN_MAX_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def _git(repo: Path, *args: str) -> str | None:
    try:
        result = run_git(repo, *args)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def prescan(vault: Path, table: AccessTable, zone_id: str, deny_terms: Sequence[str] = (),
            host: str | None = None) -> list[str]:
    """Every hit of personal content in what sharing `zone_id` would expose:
    its notes, and each repo it claims (tracked files, last 50 commit
    messages). One `path:line: kind: text` line per hit. The zone's own
    notes, its repo names and the account IDs (`touched_by`, Log tags) are
    never personal terms."""
    zone = table.zones[zone_id]
    root = _projects_root(_interface(vault))
    repo_names = {name.casefold() for name in zone.repos}
    shared_notes = [n for n in terms.personal_notes(vault, root)
                    if not any(path_under(n.relative_to(vault).as_posix(), entry) for entry in zone.notes)]
    visible = repo_names | {account.casefold() for account in table.accounts}
    personal = terms.note_terms(shared_notes, keep=lambda term: term.casefold() not in visible)
    checks: list[tuple[str, re.Pattern[str]]] = []
    if deny_terms:
        checks.append(("deny term", re.compile(
            r"(?<![\w-])(?:" + "|".join(re.escape(t) for t in deny_terms) + r")(?![\w-])", re.IGNORECASE)))
    checks += [("email", _EMAIL_RE), ("phone", _PHONE_RE)]
    if personal:
        checks.append(("personal note", re.compile(
            r"(?<![\w-])(?:" + "|".join(re.escape(t) for t in sorted(personal, key=len, reverse=True))
            + r")(?![\w-])", re.IGNORECASE)))
    hits: list[str] = []
    for path in _files_under(vault, zone.notes):
        rel = path.relative_to(vault).as_posix()
        if _SECRET_NAME_RE.match(path.name):
            hits.append(f"{rel}:0: secret file: {path.name}")
        text = _read_small(path)
        if text is not None:
            hits += _scan_text(rel, text, checks)
    projects_root = table.projects_root(host or host_key())
    for name in zone.repos:
        repo = projects_root / name if projects_root else None
        if repo is None or not repo.is_dir():
            hits.append(f"{name}:0: repo: not found under projects_root; not scanned")
            continue
        tracked = _git(repo, "ls-files", "-z")
        if tracked is None:
            hits.append(f"{name}:0: repo: not a git repository; not scanned")
            continue
        for rel in sorted(filter(None, tracked.split("\0"))):
            if _SECRET_NAME_RE.match(Path(rel).name):
                hits.append(f"{name}/{rel}:0: secret file: {Path(rel).name}")
            text = _read_small(repo / rel)
            if text is not None:
                hits += _scan_text(f"{name}/{rel}", text, checks)
        log = _git(repo, "log", "-50", "--format=%h%x00%B%x1e") or ""
        for record in filter(None, (r.strip("\n") for r in log.split("\x1e"))):
            sha, _, message = record.partition("\0")
            hits += _scan_text(f"{name}@{sha}", message, checks)
    return hits


def _scan_gate(vault: Path, table: AccessTable, zone_id: str, yes: bool, ask: Ask) -> None:
    manifest = load_manifest(vault)
    hits = prescan(vault, table, zone_id, manifest.automation.deny_terms)
    if not hits:
        return
    print("\n".join(hits), flush=True)
    if not _confirm(f"{len(hits)} hit(s) in what {zone_id} would share. Share anyway?", yes, ask):
        raise AccessCliError(f"Not shared: {len(hits)} hit(s); nothing changed.")


def _target_hits(vault: Path, table: AccessTable, zone_id: str, target: str) -> list[str]:
    """`prescan`'s hits in personal file `target` alone, judged as if it had
    joined `zone_id`: the zone's own notes are no personal terms there."""
    zone = table.zones[zone_id]
    widened = dataclasses.replace(zone, notes=(*zone.notes, target), repos=())
    probe = dataclasses.replace(table, zones={**table.zones, zone_id: widened})
    hits = prescan(vault, probe, zone_id, load_manifest(vault).automation.deny_terms)
    return [hit for hit in hits if hit.startswith(f"{target}:")]


def _offer_line(offer: suggest.Offer) -> str:
    if isinstance(offer, suggest.ZoneOffer):
        return (f"  read on {offer.zone} for {', '.join(offer.readers)} "
                f"(links {', '.join(offer.targets)}; from {', '.join(offer.sources)})")
    return (f"  ⚠ widens into personal: {offer.target} into {offer.source_zone} "
            f"(linked from {', '.join(offer.sources)})")


def _offer_question(vault: Path, table: AccessTable, offer: suggest.Offer) -> str:
    if isinstance(offer, suggest.ZoneOffer):
        count = len(_files_under(vault, table.zones[offer.zone].notes))
        return "\n".join([
            f"{offer.zone} ({count} file(s)) holds linked {', '.join(offer.targets)}",
            f"  linked from {', '.join(offer.sources)}",
            f"Grant read on {offer.zone} to {', '.join(offer.readers)}?",
        ])
    granted = [f"{account.id} ({','.join(grant.allow)})" for account in table.accounts.values()
               for grant in account.grants if grant.zone == offer.source_zone]
    return "\n".join([
        f"⚠ widens into personal: {offer.target}",
        f"  granted on {offer.source_zone}: {_list(granted)}",
        f"  access export {offer.source_zone} will carry this file",
        f"  linked from {', '.join(offer.sources)}",
        f"Add {offer.target} to {offer.source_zone}?",
    ])


def _accepted_text(text: str, offer: suggest.Offer) -> str:
    """`text` with `offer` written in: `read` merged into each reader's grant,
    or the personal target appended to the source zone's `notes`."""
    if isinstance(offer, suggest.ZoneOffer):
        for reader in offer.readers:
            text = _with_grant(text, tomllib.loads(text), reader, offer.zone, ["read"])
        return text
    key = ("zones", offer.source_zone)
    raw = (tomllib.loads(text).get("zones") or {}).get(offer.source_zone)
    if not isinstance(raw, dict):
        raise AccessCliError(f"Unknown zone {offer.source_zone!r}.")
    _require_plain(text, key)
    block = dict(raw)
    block["notes"] = [*block.get("notes", []), offer.target]
    return set_table(text, key, block)


def _suggestions(vault: Path, text: str, found: suggest.Scan, yes: bool, ask: Ask) -> tuple[str, int, int]:
    """Prints `found`'s reports and offers each suggestion against the table
    `text` declares; returns `text` with the accepted ones, how many were
    accepted and how many offered. Writes nothing. Under `--yes` or without
    a terminal the offers are listed and none is accepted."""
    table = _checked_table(text)
    first = suggest.classify(vault, table, found)
    if first.reports:
        print("\n".join(["Links not offered:", *(f"  {r.line()}" for r in first.reports)]), flush=True)
    offers = first.offers()
    accepted = 0
    for index, offer in enumerate(offers):
        live = suggest.classify(vault, table, found).same(offer)
        if live is None:
            continue
        answer = _offered(_offer_question(vault, table, live), yes, ask)
        if answer and isinstance(live, suggest.PersonalOffer):
            hits = _target_hits(vault, table, live.source_zone, live.target)
            if hits:
                print("\n".join(hits), flush=True)
                answer = _offered(f"{len(hits)} hit(s) in {live.target}. Share it anyway?", yes, ask)
        if answer is None:
            print("\n".join(["Suggestions (not applied, needs an interactive run):",
                             *map(_offer_line, offers[index:])]), flush=True)
            break
        if answer:
            try:
                text = _accepted_text(text, live)
            except AccessCliError as exc:
                print(f"  not applied: {exc}", flush=True)
                continue
            table = _checked_table(text)
            accepted += 1
    return text, accepted, len(offers)


def suggest_zone(vault: Path, zone_id: str, ask: Ask = input) -> str:
    """Offer every link of shared zone `zone_id` its readers can't follow,
    whatever the last approval held."""
    _require_personal(vault, "change access")
    text, data = _raw(vault)
    text = _v6_text(text, data)
    table = _checked_table(text)
    zone = table.zones.get(zone_id)
    if zone is None or zone.kind != "shared":
        known = ", ".join(sorted(z for z, spec in table.zones.items() if spec.kind == "shared")) or "none"
        raise AccessCliError(f"{zone_id!r} is not a shared zone; suggestions are for shared zones: {known}", 2)
    new, accepted, offered = _suggestions(vault, text, suggest.scan(vault, table, [zone_id]), False, ask)
    if not offered:
        return f"No suggestions for {zone_id}."
    if not accepted:
        return "No suggestion accepted; nothing changed."
    _write_manifest(vault, new)
    return f"Accepted {accepted} suggestion(s) for {zone_id}. Run `erudition access approve` to apply it."


def zone_add(vault: Path, zone_id: str, label: str | None = None, notes: Sequence[str] = (),
             repos: Sequence[str] = (), remotes: Sequence[str] = (), yes: bool = False, ask: Ask = input) -> str:
    _require_personal(vault, "change access")
    text, data = _raw(vault)
    text = _v6_text(text, data)
    if zone_id in (data.get("zones") or {}):
        raise AccessCliError(f"Zone {zone_id} already exists.")
    block: dict[str, object] = {}
    if label:
        block["label"] = label
    block["notes"] = list(notes)
    if repos:
        block["repos"] = list(repos)
    if remotes:
        block["remotes"] = list(remotes)
    new = set_table(text, ("zones", zone_id), block)
    table = _checked_table(new)
    if table.zones[zone_id].kind == "shared":
        _scan_gate(vault, table, zone_id, yes, ask)
    _write_manifest(vault, new)
    return (f"Added zone {zone_id}. Grant it with `erudition zone grant <account> {zone_id} <actions>`, "
            "then run `erudition access approve`.")


def _actions(raw: str) -> list[str]:
    wanted = [a.strip() for a in raw.split(",") if a.strip()]
    unknown = [a for a in wanted if a not in ACTIONS]
    if unknown or not wanted:
        raise AccessCliError(f"Actions are a comma-separated list of {', '.join(ACTIONS)}; got {raw!r}.")
    return [a for a in ACTIONS if a in wanted]


def _account_raw(text: str, data: dict, account_id: str) -> dict:
    """The account's keys, when the manifest declares it as one plain
    `[accounts.<id>]` table: the only shape `set_table` can rewrite."""
    raw = (data.get("accounts") or {}).get(account_id)
    if account_id == PERSONAL:
        raise AccessCliError("The personal account holds every grant; nothing to change.")
    if not isinstance(raw, dict):
        raise AccessCliError(f"Unknown account {account_id!r}; add it with `erudition scope add <Name>`.")
    _require_plain(text, ("accounts", account_id))
    return dict(raw)


def _require_plain(text: str, key: tuple[str, ...]) -> None:
    """Refuses unless table `key` is written as one plain table."""
    rows = text.split("\n")
    headers = [_header_key(rows[start]) for start, _ in _table_spans(rows, lambda found: found[:2] == key)]
    arrays = [k for k in map(_array_key, rows) if k is not None and k[:2] == key]
    if headers != [key] or arrays:
        raise AccessCliError(
            f"[{'.'.join(_toml_key(k) for k in key)}] isn't one plain table in {DEFAULT_MANIFEST_PATH} (sub-tables, "
            "an inline table or dotted keys); edit it by hand, then run `erudition access approve`."
        )


def zone_grant(vault: Path, account_id: str, zone_id: str, actions: str, yes: bool = False, ask: Ask = input) -> str:
    _require_personal(vault, "change access")
    text, data = _raw(vault)
    text = _v6_text(text, data)
    _account_raw(text, data, account_id)
    if zone_id not in (data.get("zones") or {}):
        raise AccessCliError(f"Unknown zone {zone_id!r}; add it with `erudition zone add`.")
    wanted = _actions(actions)
    new = _with_grant(text, data, account_id, zone_id, wanted)
    table = _checked_table(new)
    if table.zones[zone_id].kind == "shared":
        _scan_gate(vault, table, zone_id, yes, ask)
    _write_manifest(vault, new)
    done = f"Granted {','.join(wanted)} on {zone_id} to {account_id}. Run `erudition access approve` to apply it."
    if "read" not in wanted:
        return done
    new, accepted, _ = _suggestions(vault, new, suggest.scan(vault, table, [zone_id]), yes, ask)
    if not accepted:
        return done
    _write_manifest(vault, new)
    return f"Accepted {accepted} suggestion(s).\n{done}"


def _with_grant(text: str, data: dict, account_id: str, zone_id: str, wanted: Sequence[str]) -> str:
    """`text` with `wanted` merged into the account's grant on `zone_id`."""
    raw = _account_raw(text, data, account_id)
    grants = [dict(g) for g in raw.get("grants", [])]
    current = next((g for g in grants if g.get("zone") == zone_id), None)
    if current is None:
        grants.append({"zone": zone_id, "allow": [a for a in ACTIONS if a in wanted]})
    else:
        current["allow"] = [a for a in ACTIONS if a in set(current.get("allow", [])) | set(wanted)]
    raw["grants"] = grants
    return set_table(text, ("accounts", account_id), raw)


def zone_revoke(vault: Path, account_id: str, zone_id: str, actions: str | None = None) -> str:
    _require_personal(vault, "change access")
    text, data = _raw(vault)
    text = _v6_text(text, data)
    raw = _account_raw(text, data, account_id)
    grants = [dict(g) for g in raw.get("grants", [])]
    current = next((g for g in grants if g.get("zone") == zone_id), None)
    if current is None:
        return f"{account_id} has no grant on {zone_id}; nothing changed."
    dropped = _actions(actions) if actions else list(current.get("allow", []))
    left = [a for a in current.get("allow", []) if a not in dropped]
    if left:
        current["allow"] = left
    else:
        grants.remove(current)
    raw["grants"] = grants
    _write_manifest(vault, set_table(text, ("accounts", account_id), raw))
    return f"Revoked {','.join(dropped)} on {zone_id} from {account_id}. Run `erudition access approve` to apply it."


def _project_note(vault: Path, interface: Interface | None, name: str) -> str:
    """The new index note: the vault's Project template (next to the Daily
    template) with {{title}} and {{date:FMT}} filled, else a minimal note."""
    template_dir = Path(interface.folders.daily_template).parent if interface else Path("Templates")
    try:
        text = (vault / template_dir / "Project.md").read_text(encoding="utf-8")
    except OSError:
        return f"---\ntype: project\nstatus: building\n---\n\n# {name}\n"
    today = dt.date.today()

    def fill(match: re.Match[str]) -> str:
        if match.group(1) == "title":
            return name
        fmt = (match.group(2) or "YYYY-MM-DD").strip()
        return fmt.replace("YYYY", f"{today.year:04d}").replace("MM", f"{today.month:02d}").replace("DD", f"{today.day:02d}")

    return _PLACEHOLDER_RE.sub(fill, text)


def _create_folders(vault: Path, interface: Interface | None, root: str, display: str) -> list[str]:
    """The account's index note and inbox folder, each only if missing;
    returns the vault paths it created. Safe to rerun after a crash."""
    created = []
    note = vault / root / display / f"{display}.md"
    if not note.exists():
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(_project_note(vault, interface, display), encoding="utf-8", newline="\n")
        created.append(note.relative_to(vault).as_posix())
    inbox = vault / "00-Inbox" / display
    if not inbox.exists():
        inbox.mkdir(parents=True)
        keep = inbox / ".gitkeep"
        keep.write_text("", encoding="utf-8")
        created.append(keep.relative_to(vault).as_posix())
    return created


def scope_add(vault: Path, display: str, config_dir: str | None = None) -> str:
    """Account `<name>` with zone `professional/<name>` (its project and
    inbox folders; read, write, log) and read on `shared/reference`."""
    _require_personal(vault, "change access")
    key = display.lower()
    if not _NAME_RE.fullmatch(key) or key in access.RESERVED_ACCOUNT_IDS or key == PERSONAL:
        raise AccessCliError(
            f"Name {display!r} gives the account ID {key!r}; IDs are lowercase ASCII letters, digits "
            f"and '-', and not personal, {', '.join(sorted(access.RESERVED_ACCOUNT_IDS))}. Pick another name."
        )
    text, data = _raw(vault)
    text = _v6_text(text, data)
    interface = _interface(vault)
    root = _projects_root(interface)
    zones = data.get("zones") or {}
    zone_id = f"professional/{key}"
    notes = [f"{root}/{display}", f"00-Inbox/{display}"]
    existing = zones.get(zone_id)
    zone_notes = list(existing.get("notes", [])) if isinstance(existing, dict) else notes
    ours = zone_notes == notes
    if key in (data.get("accounts") or {}):
        created = _create_folders(vault, interface, root, display) if ours else []
        if not created:
            return f"Account '{key}' already exists."
        return f"Account '{key}' already exists; finished its folders. Created {', '.join(created)}."
    if existing is None:
        text = set_table(text, ("zones", zone_id), {"notes": notes})
    if "shared/reference" not in zones:
        text = set_table(text, ("zones", "shared/reference"), {"notes": list(DEFAULT_REFERENCE_NOTES)})
    folder = config_dir or f"~/.claude-{key}/.claude"
    text = set_table(text, ("accounts", key), {
        "config_dir": folder,
        "grants": [{"zone": zone_id, "allow": list(ACTIONS)}, {"zone": "shared/reference", "allow": ["read"]}],
    })
    _write_manifest(vault, text)
    adopted = ours and (vault / root / display / f"{display}.md").exists()
    created = _create_folders(vault, interface, root, display) if ours else []
    lines = [f"Added account '{key}' with zone {zone_id} ({', '.join(zone_notes)}) and read on shared/reference; "
             f"config_dir {folder}."]
    if adopted:
        lines.append(f"Adopted the existing {root}/{display} folder; its notes are unchanged.")
    if created:
        lines.append("Created " + ", ".join(created) + ".")
    lines.append(f"Next: run `erudition access approve`, then `erudition bootstrap --scope {key}` on each machine.")
    return "\n".join(lines)


def _touched_names(text: str) -> list[str]:
    value = parse_frontmatter(text)[0].get("touched_by")
    if isinstance(value, list):
        return [str(v) for v in value]
    return [value] if isinstance(value, str) and value else []


def _vault_notes(vault: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        found += [Path(dirpath) / f for f in sorted(filenames)
                  if f.endswith(".md") and not (Path(dirpath) / f).is_symlink()]
    return found


def _inside(path: Path, folder: Path) -> bool:
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def _need_interface(vault: Path) -> Interface:
    interface = _interface(vault)
    if interface is None:
        raise AccessCliError("Refused: the vault declares no note interface, so its Daily notes can't be read.")
    return interface


def export_log_lines(vault: Path, interface: Interface, zone: access.ZoneSpec) -> list[logline.LogEntry]:
    """Every `## Log` line about a project whose note is in the zone, oldest first."""
    projects = {Path(n).stem for n in access._project_notes(vault, _projects_root(interface))
                if any(path_under(n, entry) for entry in zone.notes)}
    return logline.read_log_lines(vault, interface, projects, None, "oldest") if projects else []


def export(vault: Path, zone_id: str, out: Path) -> str:
    """The zone's notes, its projects' Log lines, and every note an account
    granted on the zone touched, copied to `out` outside the vault. A note
    another non-personal zone claims is never copied."""
    _require_personal(vault, "export access")
    table = load_manifest(vault).access
    zone = table.zones.get(zone_id)
    if zone is None:
        raise AccessCliError(f"Unknown zone {zone_id!r}. Known zones: {', '.join(sorted(table.zones)) or 'none'}")
    out = out.expanduser()
    if _inside(out, vault):
        raise AccessCliError(f"Refused: {out} is inside the vault; export somewhere else.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise AccessCliError(f"Refused: {out} exists and is not an empty folder.")
    interface = _need_interface(vault)
    granted = {a.id for a in table.accounts.values() if a.has_grant_on(zone_id)}
    copies: dict[str, Path] = {p.relative_to(vault).as_posix(): p for p in _files_under(vault, zone.notes)}
    touched = 0
    for note in _vault_notes(vault):
        rel = note.relative_to(vault).as_posix()
        if rel in copies:
            continue
        try:
            names = _touched_names(note.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if granted & set(names) and access.zone_of(table, rel) in (access.PERSONAL, zone_id):
            copies[rel] = note
            touched += 1
    out.mkdir(parents=True, exist_ok=True)
    for rel, source in sorted(copies.items()):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    entries = export_log_lines(vault, interface, zone)
    log = [f"# {zone.label}: Log", ""]
    month = None
    for item in entries:
        key = f"{item.date:%Y-%m}"
        if key != month:
            month = key
            log += ["", f"## {key}", ""]
        log.append(f"{item.line} ({item.date.isoformat()})")
    if not entries:
        log.append("No Log lines for this zone.")
    (out / "Log.md").write_text("\n".join(log).strip() + "\n", encoding="utf-8", newline="\n")
    readme = [
        f"# Zone export: {zone_id}",
        "",
        f"- Exported: {dt.date.today().isoformat()}",
        f"- From vault: {vault.name}",
        f"- Notes: {', '.join(zone.notes) or 'none'}",
        f"- Files copied: {len(copies)} ({touched} touched by {', '.join(sorted(granted)) or 'no account'})",
        f"- Log lines: {len(entries)} (in Log.md)",
    ]
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8", newline="\n")
    return f"Exported {zone_id} to {out}: {len(copies)} file(s), {len(entries)} Log line(s), README.md."


def _tagged(line: str, account_id: str) -> bool:
    match = _TAG_RE.search(line.rstrip())
    return match is not None and logline.split_source(match.group("tag"))[1] == account_id


def _first_approval(vault: Path) -> dt.date | None:
    """The date `System/access.lock` was first committed, else its
    `approved_at`, else None."""
    added = _git(vault, "log", "--diff-filter=A", "--format=%aI", "--", access.LOCK_PATH)
    stamps = (added or "").split()
    if stamps:
        try:
            return dt.datetime.fromisoformat(stamps[-1]).date()
        except ValueError:
            pass
    try:
        head = tomllib.loads((vault / access.LOCK_PATH).read_text(encoding="utf-8"))
        stamp = dt.datetime.strptime(str(head["approved_at"]), "%Y-%m-%dT%H:%M:%SZ")
        return stamp.replace(tzinfo=dt.timezone.utc).astimezone().date()
    except (OSError, KeyError, ValueError, tomllib.TOMLDecodeError):
        return None


def _drop_name(text: str, account_id: str) -> str:
    """`text` with `account_id` gone from its frontmatter's `touched_by`."""
    rows = text.split("\n")
    if not rows or rows[0].strip() != "---":
        return text
    end = next((i for i in range(1, len(rows)) if rows[i].strip() in ("---", "...")), None)
    for i in range(1, end or 0):
        if not re.match(r"touched_by\s*:", rows[i]):
            continue
        stop = i + 1
        while stop < (end or 0) and (rows[stop][:1] in (" ", "\t") or rows[stop].lstrip().startswith("-")):
            stop += 1
        left = sorted(n for n in _touched_names(text) if n != account_id)
        rows[i:stop] = [f"touched_by: [{', '.join(left)}]"] if left else []
        return "\n".join(rows)
    return text


def purge(vault: Path, account_id: str, apply: bool = False, yes: bool = False, ask: Ask = input) -> str:
    """What `account_id` left in the vault: its tagged Log lines, the notes it
    touched, and the untagged pre-v6 lines it may have written. `apply`
    removes the tagged lines and the account from `touched_by`; notes are
    listed, never deleted."""
    _require_personal(vault, "purge access")
    if account_id == PERSONAL:
        raise AccessCliError("The personal account's lines and notes are the vault itself; nothing to purge.")
    table = load_manifest(vault).access
    interface = _need_interface(vault)
    first = _first_approval(vault)
    spec = table.accounts.get(account_id)
    zone_notes = [entry for g in (spec.grants if spec else ()) for entry in table.zones[g.zone].notes]
    projects = {Path(n).stem.casefold() for n in access._project_notes(vault, _projects_root(interface))
                if any(path_under(n, entry) for entry in zone_notes)}
    lines: dict[str, list[int]] = {}
    untagged = 0
    for day, rel in logline._dailies(vault, interface, None, dt.date.today()):
        rows = dailynote.read((vault / rel))[0].split("\n")
        for name in ("Log", dailynote.PENDING):
            span = dailynote.section(rows, name)
            if span is None:
                continue
            for i in range(span[0] + 1, span[1]):
                if _tagged(rows[i], account_id):
                    lines.setdefault(rel, []).append(i)
                elif name == "Log" and first is not None and day < first:
                    match = re.match(r"^- \[\[([^\]|#]+)", rows[i])
                    if match and match.group(1).strip().casefold() in projects:
                        untagged += 1
    notes: dict[str, list[str]] = {}
    for note in _vault_notes(vault):
        try:
            names = _touched_names(note.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if account_id in names:
            notes[note.relative_to(vault).as_posix()] = names
    only = sorted(rel for rel, names in notes.items() if set(names) == {account_id})
    report = [f"Purge report for {account_id}:"]
    count = sum(len(v) for v in lines.values())
    report.append(f"Tagged Log lines: {count}")
    for rel, indexes in sorted(lines.items()):
        rows = dailynote.read(vault / rel)[0].split("\n")
        report += [f"  {rel}: {rows[i].strip()}" for i in indexes]
    report.append(f"Notes it touched: {len(notes)}")
    report += [f"  {rel}" for rel in sorted(notes)]
    report.append(f"Touched only by {account_id}: {len(only)}")
    report += [f"  {rel}" for rel in only]
    when = first.isoformat() if first else "the first approval (no lock found)"
    report.append(f"Untagged Log lines on its projects before {when}: {untagged} (written before v6; can't be attributed)")
    if not apply:
        report.append("Nothing changed; rerun with --apply to remove the tagged lines and the touched_by entries.")
        return "\n".join(report)
    print("\n".join(report), flush=True)
    if not _confirm(f"Remove {count} line(s) and {account_id} from {len(notes)} note(s)?", yes, ask):
        raise AccessCliError("Not purged; nothing changed.")
    with logline.vault_lock(vault):
        for rel in lines:
            target = vault / rel
            text, newline = dailynote.read(target)
            rows = text.split("\n")
            tagged = {i for name in ("Log", dailynote.PENDING) if (span := dailynote.section(rows, name))
                      for i in range(span[0] + 1, span[1]) if _tagged(rows[i], account_id)}
            kept = [row for i, row in enumerate(rows) if i not in tagged]
            dailynote.write_atomic(vault, target, "\n".join(dailynote.drop_empty_pending(kept)).replace("\n", newline),
                                   newline="")
        for rel in notes:
            target = vault / rel
            text, newline = dailynote.read(target)
            dailynote.write_atomic(vault, target, _drop_name(text, account_id).replace("\n", newline), newline="")
    return f"Purged {account_id}: removed {count} Log line(s); dropped it from touched_by in {len(notes)} note(s); no note deleted."


_VAULT = argparse.ArgumentParser(add_help=False)
_VAULT.add_argument("--vault", help="the vault (default: the configured one)")


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="erudition access", description="See, change, approve, export or purge access.")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("show", parents=[_VAULT], help="an account's zones, grants, lock status and refusals")
    p.add_argument("account")
    p.add_argument("--path", help="the full decision for read, write and log on this vault path")
    p = sub.add_parser("approve", parents=[_VAULT], help="approve the live access table (writes System/access.lock)")
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("suggest", parents=[_VAULT],
                       help="offer the files a shared zone's notes link to that its readers can't read")
    p.add_argument("zone")
    p = sub.add_parser("migrate", parents=[_VAULT], help="rewrite v5 [scopes] as v6 tables")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("export", parents=[_VAULT], help="copy a zone's notes, Log lines and touched notes out of the vault")
    p.add_argument("zone")
    p.add_argument("out")
    p = sub.add_parser("purge", parents=[_VAULT], help="report (and with --apply remove) what an account left in the vault")
    p.add_argument("account")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    return _run(lambda vault: _dispatch_access(vault, args), args.vault)


def _dispatch_access(vault: Path, args: argparse.Namespace) -> str:
    if args.action == "show":
        return show(vault, args.account, args.path)
    if args.action == "approve":
        return approve(vault, args.yes)
    if args.action == "suggest":
        return suggest_zone(vault, args.zone)
    if args.action == "migrate":
        return migrate(vault, args.dry_run)
    if args.action == "export":
        return export(vault, args.zone, Path(args.out))
    return purge(vault, args.account, args.apply, args.yes)


def run_zone(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="erudition zone", description="Add a zone, or grant or revoke one.")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("add", parents=[_VAULT], help="declare a zone (a shared zone is scanned first)")
    p.add_argument("zone")
    p.add_argument("--label")
    p.add_argument("--notes", nargs="*", default=[])
    p.add_argument("--repos", nargs="*", default=[])
    p.add_argument("--remotes", nargs="*", default=[])
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("grant", parents=[_VAULT], help="grant an account actions on a zone")
    p.add_argument("account")
    p.add_argument("zone")
    p.add_argument("actions", help="comma-separated: read,write,log")
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("revoke", parents=[_VAULT], help="revoke an account's actions on a zone (all when none given)")
    p.add_argument("account")
    p.add_argument("zone")
    p.add_argument("actions", nargs="?")
    args = parser.parse_args(argv)

    def dispatch(vault: Path) -> str:
        if args.action == "add":
            return zone_add(vault, args.zone, args.label, args.notes, args.repos, args.remotes, args.yes)
        if args.action == "grant":
            return zone_grant(vault, args.account, args.zone, args.actions, args.yes)
        return zone_revoke(vault, args.account, args.zone, args.actions)

    return _run(dispatch, args.vault)


def _run(dispatch: Callable[[Path], str], vault_arg: str | None) -> int:
    from erudition.config import EruditionConfigError

    try:
        print(dispatch(_vault(vault_arg)))
    except AccessCliError as exc:
        print(str(exc))
        return exc.code
    except (ManifestError, InterfaceError, EruditionConfigError) as exc:
        print(str(exc))
        return 1
    return 0


__all__ = [
    "AccessCliError", "approve", "diff_lines", "export", "export_log_lines", "migrate", "prescan", "purge", "refusal_summary",
    "remove_tables", "run", "run_zone", "scope_add", "set_table", "show", "suggest_zone", "table_of", "zone_add",
    "zone_grant",
    "zone_revoke",
]
