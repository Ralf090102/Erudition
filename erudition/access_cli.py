"""`erudition access` and `erudition zone`: see, change, approve, export and
purge access.

    erudition access show <account> [--path REL]
    erudition access approve [--yes]
    erudition access suggest <zone>
    erudition access export <zone> <out>
    erudition access purge <account> [--apply] [--yes]
    erudition zone add <kind>/<name> [--label L] [--notes P ...] [--repos R ...] [--remotes U ...] [--yes]
    erudition zone grant <account> <zone> <actions> [--yes]
    erudition zone revoke <account> <zone> [<actions>]

Every command runs as the personal account only. `zone …` and
`scope add` edit `System/machines.toml` as text: they insert, replace or
remove whole tables and keep every other row (comments, host sections, key
order, line endings) byte for byte, through a temp file and a rename. A
table they replace (`zone grant` and `revoke` rewrite `[accounts.<id>]`) is
written fresh, without the comments it held. A change reaches a
non-personal account only after `access approve` writes `System/access.lock`.

Sharing a zone (`zone add shared/…`, `zone grant` on a `shared/*` zone)
first scans what it would share for personal content; with hits, or files it
couldn't read (named one by one), the command asks, and without a terminal it
needs `--yes`.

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
import itertools
import json
import os
import re
import shutil
import sys
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path, PurePosixPath

from erudition import access, bootstrap, config, dailynote, denyrules, logline, refusals, suggest
from erudition.access import ACTIONS, PERSONAL, AccessTable
from erudition.git_utils import git_output
from erudition.interface import Interface, InterfaceError
from erudition.lint import parse_frontmatter
from erudition.manifest import DEFAULT_MANIFEST_PATH, ManifestError, host_key, path_under
from erudition.vault import Vault

Ask = Callable[[str], str]

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SECRET_NAME_RE = re.compile(r"^(\.env.*|.*\.pem|.*\.key|credentials.*|id_rsa.*)$", re.IGNORECASE)


class AccessCliError(Exception):
    """A refusal: the message is printed and the command exits `code`."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def _require_personal(vault: Path, what: str) -> None:
    account = access.current_account(vault)
    if account.kind != "personal":
        raise AccessCliError(f"Refused: only the personal account can {what} (this is {account.id}).")


def _say(*lines: str) -> None:
    print(*lines, sep="\n", flush=True)


def _confirm(question: str, yes: bool, ask: Ask) -> bool:
    """True when the user agrees. Without a terminal and without --yes it
    refuses with exit 2, so a script never hangs on a prompt."""
    answer = True if yes else _offered(question, False, ask)
    if answer is None:
        raise AccessCliError("rerun with --yes", 2)
    return answer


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
        return Vault(vault).interface
    except (InterfaceError, ManifestError):
        return None


def _projects_root(interface: Interface | None) -> str:
    return interface.folders.projects.strip("/") if interface else access.DEFAULT_PROJECTS_NOTES


def _header_key(row: str) -> tuple[str, ...] | None:
    match = re.match(r"^\s*\[(?!\[)(?P<inner>[^\[\]]+)\]\s*(?:#.*)?$", row)
    if match is None:
        return None
    try:
        data: object = tomllib.loads(f"[{match['inner']}]\n")
    except tomllib.TOMLDecodeError:
        return None
    key: list[str] = []
    while isinstance(data, dict) and len(data) == 1:
        ((name, data),) = data.items()
        key.append(name)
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
        end = next((i for i in range(start + 1, len(rows)) if re.match(r"^\s*\[", rows[i])), len(rows))
        if end < len(rows):
            while end > start + 1 and (not rows[end - 1].strip() or rows[end - 1].lstrip().startswith("#")):
                end -= 1
        spans.append((start, end))
    return spans


def _toml_key(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else json.dumps(name, ensure_ascii=False)


def _toml_value(value: object) -> str:
    if isinstance(value, (bool, str)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, Mapping):
        return "{ " + ", ".join(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise AccessCliError(f"can't write {value!r} to the manifest")


def set_table(text: str, key: tuple[str, ...], block: Mapping[str, object]) -> str:
    """`text` with table `key` replaced by `block` (appended when missing);
    every other row unchanged."""
    rows = text.split("\n")
    table = ["[" + ".".join(map(_toml_key, key)) + "]", *(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in block.items())]
    spans = _table_spans(rows, lambda found: found == key)
    if not spans:
        return text.rstrip("\n") + "\n\n" + "\n".join(table) + "\n"
    start, end = spans[0]
    rows[start:end] = table
    return "\n".join(rows)


def _raw(vault: Path) -> tuple[str, dict]:
    """The manifest as text with `\n` newlines, and parsed."""
    path = vault / DEFAULT_MANIFEST_PATH
    text = dailynote.read(path)[0] if path.is_file() else ""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise AccessCliError(f"Can't read {DEFAULT_MANIFEST_PATH}: {exc}") from exc
    try:
        access.refuse_legacy(data, data.get("hosts"))
    except ManifestError as exc:
        raise ManifestError(f"{path}: {exc}") from exc
    return text, data


def _live(vault: Path) -> tuple[str, dict]:
    """`_raw`, with the text ready for v6 tables: `[access] schema = 2` is
    added when missing."""
    text, data = _raw(vault)
    return (text if "access" in data else set_table(text, ("access",), {"schema": access.SCHEMA})), data


def table_of(text: str) -> AccessTable:
    """The access table `text` declares, validated as reading the manifest would."""
    data = tomllib.loads(text)
    hosts = data.get("hosts", {})
    return access.load_access(data, hosts if isinstance(hosts, dict) else {})


def _checked_table(text: str) -> AccessTable:
    try:
        return table_of(text)
    except (ManifestError, tomllib.TOMLDecodeError) as exc:
        raise AccessCliError(f"Nothing changed: {exc}") from exc


def _write_manifest(vault: Path, text: str) -> None:
    """Write `text` (`\n` newlines) over the manifest in the file's own
    line ending, by a temp file in `.erudition/` and a rename; restore the
    old file if it can't be read back."""
    _checked_table(text)
    path = vault / DEFAULT_MANIFEST_PATH
    original = dailynote.read(path) if path.is_file() else None
    newline = original[1] if original else "\n"
    dailynote.write_atomic(vault, path, text.replace("\n", newline), newline="")
    try:
        _ = Vault(vault).manifest
    except ManifestError as exc:
        if original is not None:
            dailynote.write_atomic(vault, path, original[0].replace("\n", original[1]), newline="")
        raise AccessCliError(f"Nothing changed, manifest restored: {exc}") from exc


def _list(values: Sequence[str]) -> str:
    return ", ".join(values) or "none"


def show(vault: Path, account: str, path: str | None = None) -> str:
    _require_personal(vault, "see access")
    manifest = Vault(vault).manifest
    table = manifest.access
    spec = table.accounts.get(account)
    if spec is None:
        raise AccessCliError(f"Unknown account {account!r}. Known accounts: {', '.join(sorted(table.accounts))}")
    out = [f"Account {account}"]
    if account == PERSONAL:
        out.append("Zones: every zone (the personal account holds every grant)")
    else:
        zones = [(table.zones[grant.zone], grant.allow) for grant in spec.grants]
        writable = [zone for zone, allow in zones if "write" in allow]
        out += [
            "Zones:",
            *(f"  {zone.id} ({', '.join(allow)}): notes {_list(zone.notes)}; "
              f"repos {_list(zone.repos)}; remotes {_list(zone.remotes)}" for zone, allow in zones),
            f"Deny: {_list(spec.deny)}",
            f"Skills: {_list(spec.skills)}",
            f"CLAUDE.md: {spec.claude_md or 'none'}",
            "Hooks: " + ", ".join(f"erudition hook {hook}" for _, _, hook in bootstrap.SCOPE_HOOKS),
            f"Commits to: repos {_list([r for z in writable for r in z.repos])}; "
            f"remotes {_list([r for z in writable for r in z.remotes])}",
            f"Config folder: {access.account_config_dir(table, account, host_key()) or 'none set'}",
            *_linked_not_granted(vault, table, account),
        ]
    lock = access.load_lock(vault)
    if isinstance(lock, access.LockProblem):
        out.append(f"Lock: {lock.kind}: run `erudition access approve` (until then every non-personal account is refused)")
    else:
        out.append(f"Lock: {access.approval_line(vault, manifest) or 'matches the live table'}")
    total, rules, paths = refusals.summary(vault, account)
    out.append(f"Refusals (last {refusals.DAYS} days): {total}")
    out += [f"  {count} × {rule}" for rule, count in rules.most_common()]
    if paths:
        out.append("  top paths: " + ", ".join(f"{p} ({n})" for p, n in paths.most_common(5)))
    if path is not None:
        out.append(f"Path {path}:")
        for action in ACTIONS:
            decision = access.decide(table, account, path, action, vault)
            out.append(f"  {action} {'✓' if decision.allowed else '✗'} zone {decision.zone or '-'}: {decision.rule}")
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
    for kind in ("zone", "account"):
        for ident in sorted(set(a[f"{kind}s"]) | set(b[f"{kind}s"])):
            was, now = a[f"{kind}s"].get(ident), b[f"{kind}s"].get(ident)
            if now is None:
                out.append(f"- {kind} {ident}")
                continue
            if was is None:
                out.append(f"+ {kind} {ident}")
            old_grants = {g["zone"]: g["allow"] for g in (was or {}).get("grants", [])}
            new_grants = {g["zone"]: g["allow"] for g in now.get("grants", [])}
            for zone_id in sorted(set(old_grants) | set(new_grants)):
                had, has = old_grants.get(zone_id), new_grants.get(zone_id)
                if had is None:
                    out.append(f"+ grant {ident} {zone_id} {_shown(has)}")
                elif has is None:
                    out.append(f"- grant {ident} {zone_id} {_shown(had)}")
                elif had != has:
                    out.append(f"~ grant {ident} {zone_id} {_shown(had)} -> {_shown(has)}")
            if was is not None:
                out += [f"~ {key} {ident} {_shown(was.get(key))} -> {_shown(now[key])}"
                        for key in sorted(now) if key != "grants" and was.get(key) != now[key]]
    return out


def approve(vault: Path, yes: bool = False, ask: Ask = input) -> str:
    _require_personal(vault, "approve access")
    try:
        table = Vault(vault).manifest.access
    except ManifestError as exc:
        raise AccessCliError(f"Nothing approved: {exc}") from exc
    lock = access.load_lock(vault)
    if isinstance(lock, AccessTable):
        lines = diff_lines(lock, table)
        if not lines:
            changes = denyrules.regenerate(vault, lock, denyrules.lock_sha(lock), host_key())
            done = f" Deny rules: {len(changes)} change(s)." if changes else ""
            return "\n".join([f"The live access table is already approved; nothing changed.{done}",
                              *_refresh_claude_mds(vault, lock)])
    else:
        lines = ["first approval"] if lock.kind == "missing" else [f"first approval (access.lock {lock.kind})"]
    _say(*lines)
    old = lock if isinstance(lock, AccessTable) else None
    text, _ = _raw(vault)
    found = suggest.scan(vault, table, suggest.source_zones(old, table))
    text, accepted, _ = _suggestions(vault, text, found, yes, ask)
    if accepted:
        _write_manifest(vault, text)
        table = Vault(vault).manifest.access
        _say("Diff with the accepted suggestions:", *(diff_lines(old, table) if old else lines))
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
    sha = denyrules.lock_sha(table)
    changes = denyrules.regenerate(vault, table, sha, host_key())
    return "\n".join([
        f"Approved: wrote {access.LOCK_PATH} (sha256 {sha[:12]}).",
        *([f"Deny rules: {len(changes)} change(s)."] if changes else []),
        *_refresh_claude_mds(vault, table),
        "Other machines pick it up on their next git pull.",
    ])


def _refresh_claude_mds(vault: Path, table: AccessTable) -> list[str]:
    """Re-render the CLAUDE.md of each non-personal account in `table` whose
    config folder is on this host, from the lock just approved; one line per
    file written, template missing or write failed (the lock is already
    written, so a failure is reported, not raised), nothing for an unchanged
    account."""
    manifest = Vault(vault).manifest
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


def _files_under(vault: Path, entries: Sequence[str]) -> list[Path]:
    """Every file at or under `entries` whose link-resolved path is still
    under the same entry: a link out of the zone is left behind."""
    root = vault.resolve()
    found: list[Path] = []
    for entry in entries:
        path = vault / entry
        inside = path.rglob("*") if os.path.isdir(path) else ()
        below = (p for p in inside if os.path.isfile(p) and not p.name.startswith(".git"))
        for candidate in [path] if os.path.isfile(path) else sorted(below):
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


_NOT_SCANNED = ": not scanned: "


@dataclasses.dataclass(frozen=True)
class Prescan:
    """What `prescan` found: a `path:line: kind: text` line per hit, and a
    `path: not scanned: why` line per file or folder it couldn't judge."""

    hits: list[str] = dataclasses.field(default_factory=list)
    unread: list[str] = dataclasses.field(default_factory=list)

    @property
    def lines(self) -> list[str]:
        return [*self.hits, *self.unread]

    def __str__(self) -> str:
        counts = [(self.hits, f"{len(self.hits)} hit(s)"), (self.unread, f"{len(self.unread)} file(s) not scanned")]
        return " and ".join(text for lines, text in counts if lines)

    def add_file(self, label: str, path: Path, checks: list[tuple[str, re.Pattern[str]]]) -> None:
        if _SECRET_NAME_RE.match(path.name):
            self.hits.append(f"{label}:0: secret file: {path.name}")
        try:
            data = path.read_bytes() if path.stat().st_size <= 1_000_000 else None
        except OSError as exc:
            self.unread.append(f"{label}{_NOT_SCANNED}{_unreadable(exc)}")
            return
        if data is None:
            self.unread.append(f"{label}{_NOT_SCANNED}larger than 1 MB")
        elif b"\x00" in data[:8192]:
            self.unread.append(f"{label}{_NOT_SCANNED}not text")
        else:
            self.hits.extend(_scan_text(label, data.decode("utf-8", errors="replace"), checks))


def _unreadable(exc: OSError) -> str:
    return f"can't be read ({exc.__class__.__name__})"


def _closed(folder: str | Path) -> OSError | None:
    """Why `folder` can't be listed or entered, None for one that can or isn't there."""
    try:
        os.scandir(folder).close()
        os.stat(os.path.join(folder, os.curdir))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as exc:
        return exc
    return None


def _closed_folders(vault: Path, entries: Sequence[str], projects: str) -> list[str]:
    """A line for each folder that hides something from the scan: the first
    closed one on the way to an entry or to the `projects` notes, whose names
    are looked for, and each one under an entry."""
    failed: list[OSError] = []
    for way in (*(PurePosixPath(entry).parents for entry in entries), (PurePosixPath(projects), *PurePosixPath(projects).parents)):
        failed += [exc for folder in reversed(way) if (exc := _closed(vault / folder))][:1]
    for entry in entries:
        for folder, _, _ in os.walk(vault / entry, onerror=failed.append) if os.path.isdir(vault / entry) else ():
            failed += filter(None, [_closed(folder)])
    return list(dict.fromkeys(f"{Path(exc.filename).relative_to(vault).as_posix()}{_NOT_SCANNED}{_unreadable(exc)}" for exc in failed))


def _personal_notes(vault: Path, projects: str) -> list[Path]:
    """`access.personal_notes`, with those of the projects only when their folder can be read."""
    return access.personal_notes(vault, projects if _closed(vault / projects) is None else os.devnull)


def _words(kind: str, words: Sequence[str]) -> tuple[str, re.Pattern[str]]:
    return kind, re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, words)) + r")(?![\w-])", re.IGNORECASE)


def prescan(vault: Path, table: AccessTable, zone_id: str, deny_terms: Sequence[str] = ()) -> Prescan:
    """Every hit of personal content in what sharing `zone_id` would expose:
    its notes, and each repo it claims (tracked files, last 50 commit
    messages); and every file and folder it couldn't read. The zone's own notes,
    its repo names and the account IDs (`touched_by`, Log tags) are never
    personal terms."""
    zone = table.zones[zone_id]
    root = _projects_root(_interface(vault))
    repo_names = {name.casefold() for name in zone.repos}
    shared_notes = [n for n in _personal_notes(vault, root)
                    if not any(path_under(n.relative_to(vault).as_posix(), entry) for entry in zone.notes)]
    visible = repo_names | {account.casefold() for account in table.accounts}
    personal = access.note_terms(shared_notes, keep=lambda term: term.casefold() not in visible)
    checks = [_words("deny term", deny_terms)] if deny_terms else []
    checks += [("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
               ("phone", re.compile(r"(?<![\w.])\+?\(?\d[\d ().-]{5,}\d(?![\w.])"))]
    if personal:
        checks.append(_words("personal note", sorted(personal, key=len, reverse=True)))
    found = Prescan(unread=_closed_folders(vault, zone.notes, root))
    for path in _files_under(vault, zone.notes):
        found.add_file(path.relative_to(vault).as_posix(), path, checks)
    projects_root = table.projects_root(host_key())
    for name in zone.repos:
        repo = projects_root / name if projects_root else None
        if repo is None or not repo.is_dir():
            found.hits.append(f"{name}:0: repo: not found under projects_root; not scanned")
            continue
        tracked = git_output(repo, "ls-files", "-z")
        if tracked is None:
            found.hits.append(f"{name}:0: repo: not a git repository; not scanned")
            continue
        for rel in sorted(filter(None, tracked.split("\0"))):
            found.add_file(f"{name}/{rel}", repo / rel, checks)
        log = git_output(repo, "log", "-50", "--format=%h%x00%B%x1e") or ""
        for record in filter(None, (r.strip("\n") for r in log.split("\x1e"))):
            sha, _, message = record.partition("\0")
            found.hits.extend(_scan_text(f"{name}@{sha}", message, checks))
    return found


def _write_shared(vault: Path, text: str, zone_id: str, yes: bool, ask: Ask) -> AccessTable:
    """Write manifest `text` and return its table. When `zone_id` is a shared
    zone it is scanned first; hits, and files that couldn't be read, need a
    yes."""
    table = _checked_table(text)
    if table.zones[zone_id].kind == "shared":
        found = prescan(vault, table, zone_id, Vault(vault).manifest.automation.deny_terms)
        if found.lines:
            _say(*found.lines)
            if not _confirm(f"{found} in what {zone_id} would share. Share anyway?", yes, ask):
                raise AccessCliError(f"Not shared: {found}; nothing changed.")
    _write_manifest(vault, text)
    return table


def _prescan_target(vault: Path, table: AccessTable, zone_id: str, target: str) -> Prescan:
    """What `prescan` finds in personal file `target` alone, judged as if it
    had joined `zone_id`: the zone's own notes are no personal terms there.
    A folder above it that can't be read counts too, and the projects', whose
    names it is searched for."""
    zone = table.zones[zone_id]
    widened = dataclasses.replace(zone, notes=(*zone.notes, target), repos=())
    probe = dataclasses.replace(table, zones={**table.zones, zone_id: widened})
    found = prescan(vault, probe, zone_id, Vault(vault).manifest.automation.deny_terms)
    return Prescan([line for line in found.hits if line.startswith(f"{target}:")],
                   [line for line in found.unread for where in [line.partition(_NOT_SCANNED)[0]]
                    if path_under(target, where) or path_under(_projects_root(_interface(vault)), where)])


def _offer_line(offer: suggest.Offer) -> str:
    if isinstance(offer, suggest.ZoneOffer):
        return (f"  read on {offer.zone} for {', '.join(offer.readers)} "
                f"(links {', '.join(offer.targets)}; from {', '.join(offer.sources)})")
    return (f"  ⚠ widens into personal: {offer.target} into {offer.source_zone} "
            f"(linked from {', '.join(offer.sources)})")


def _offer_question(vault: Path, table: AccessTable, offer: suggest.Offer) -> list[str]:
    if isinstance(offer, suggest.ZoneOffer):
        count = len(_files_under(vault, table.zones[offer.zone].notes))
        return [
            f"{offer.zone} ({count} file(s)) holds linked {', '.join(offer.targets)}",
            f"  linked from {', '.join(offer.sources)}",
            f"Grant read on {offer.zone} to {', '.join(offer.readers)}?",
        ]
    granted = [f"{account.id} ({','.join(grant.allow)})" for account in table.accounts.values()
               for grant in account.grants if grant.zone == offer.source_zone]
    return [
        f"⚠ widens into personal: {offer.target}",
        f"  granted on {offer.source_zone}: {_list(granted)}",
        f"  access export {offer.source_zone} will carry this file",
        f"  linked from {', '.join(offer.sources)}",
        f"Add {offer.target} to {offer.source_zone}?",
    ]


def _accepted_text(text: str, offer: suggest.Offer) -> str:
    """`text` with `offer` written in: `read` merged into each reader's grant,
    or the personal target appended to the source zone's `notes`."""
    if isinstance(offer, suggest.ZoneOffer):
        for reader in offer.readers:
            text = _with_grant(text, tomllib.loads(text), reader, offer.zone, ["read"])
        return text
    key = ("zones", offer.source_zone)
    raw = tomllib.loads(text)["zones"][offer.source_zone]
    _require_plain(text, key)
    return set_table(text, key, {**raw, "notes": [*raw.get("notes", []), offer.target]})


def _suggestions(vault: Path, text: str, found: suggest.Scan, yes: bool, ask: Ask) -> tuple[str, int, int]:
    """Prints `found`'s reports and offers each suggestion against the table
    `text` declares; returns `text` with the accepted ones, how many were
    accepted and how many offered. Writes nothing. Under `--yes` or without
    a terminal the offers are listed and none is accepted."""
    table = _checked_table(text)
    first = suggest.classify(vault, table, found)
    if first.reports:
        _say("Links not offered:", *(f"  {r.line()}" for r in first.reports))
    offers = first.offers()
    accepted = 0
    for index, offer in enumerate(offers):
        live = suggest.classify(vault, table, found).same(offer)
        if live is None:
            continue
        answer = _offered("\n".join(_offer_question(vault, table, live)), yes, ask)
        if answer and isinstance(live, suggest.PersonalOffer):
            found_there = _prescan_target(vault, table, live.source_zone, live.target)
            if found_there.lines:
                _say(*found_there.lines)
                answer = _offered(f"{found_there} in {live.target}. Share it anyway?", yes, ask)
        if answer is None:
            _say("Suggestions (not applied, needs an interactive run):", *map(_offer_line, offers[index:]))
            break
        if answer:
            try:
                text = _accepted_text(text, live)
            except AccessCliError as exc:
                _say(f"  not applied: {exc}")
                continue
            table = _checked_table(text)
            accepted += 1
    return text, accepted, len(offers)


def suggest_zone(vault: Path, zone: str, ask: Ask = input) -> str:
    """Offer every link of shared zone `zone` its readers can't follow,
    whatever the last approval held."""
    _require_personal(vault, "change access")
    text, _ = _live(vault)
    table = _checked_table(text)
    if zone not in table.zones or table.zones[zone].kind != "shared":
        known = _list(sorted(z for z, spec in table.zones.items() if spec.kind == "shared"))
        raise AccessCliError(f"{zone!r} is not a shared zone; suggestions are for shared zones: {known}", 2)
    new, accepted, offered = _suggestions(vault, text, suggest.scan(vault, table, [zone]), False, ask)
    if not offered:
        return f"No suggestions for {zone}."
    if not accepted:
        return "No suggestion accepted; nothing changed."
    _write_manifest(vault, new)
    return f"Accepted {accepted} suggestion(s) for {zone}. Run `erudition access approve` to apply it."


def zone_add(vault: Path, zone: str, label: str | None = None, notes: Sequence[str] = (),
             repos: Sequence[str] = (), remotes: Sequence[str] = (), yes: bool = False, ask: Ask = input) -> str:
    _require_personal(vault, "change access")
    text, data = _live(vault)
    if zone in (data.get("zones") or {}):
        raise AccessCliError(f"Zone {zone} already exists.")
    block = {"label": label, "notes": list(notes), "repos": list(repos), "remotes": list(remotes)}
    new = set_table(text, ("zones", zone), {k: v for k, v in block.items() if v or k == "notes"})
    _write_shared(vault, new, zone, yes, ask)
    return (f"Added zone {zone}. Grant it with `erudition zone grant <account> {zone} <actions>`, "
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


def zone_grant(vault: Path, account: str, zone: str, actions: str, yes: bool = False, ask: Ask = input) -> str:
    _require_personal(vault, "change access")
    text, data = _live(vault)
    _account_raw(text, data, account)
    if zone not in (data.get("zones") or {}):
        raise AccessCliError(f"Unknown zone {zone!r}; add it with `erudition zone add`.")
    wanted = _actions(actions)
    new = _with_grant(text, data, account, zone, wanted)
    table = _write_shared(vault, new, zone, yes, ask)
    done = f"Granted {','.join(wanted)} on {zone} to {account}. Run `erudition access approve` to apply it."
    if "read" not in wanted:
        return done
    new, accepted, _ = _suggestions(vault, new, suggest.scan(vault, table, [zone]), yes, ask)
    if not accepted:
        return done
    _write_manifest(vault, new)
    return f"Accepted {accepted} suggestion(s).\n{done}"


def _grant(text: str, data: dict, account_id: str, zone_id: str) -> tuple[dict, dict | None]:
    """The account's keys (`_account_raw`) with its `grants` copied, and of
    those the grant on `zone_id`, if any."""
    raw = _account_raw(text, data, account_id)
    raw["grants"] = [dict(g) for g in raw.get("grants", [])]
    return raw, next((g for g in raw["grants"] if g.get("zone") == zone_id), None)


def _with_grant(text: str, data: dict, account_id: str, zone_id: str, wanted: Sequence[str]) -> str:
    """`text` with `wanted` merged into the account's grant on `zone_id`."""
    raw, current = _grant(text, data, account_id, zone_id)
    if current is None:
        raw["grants"].append(current := {"zone": zone_id})
    current["allow"] = [a for a in ACTIONS if a in {*current.get("allow", []), *wanted}]
    return set_table(text, ("accounts", account_id), raw)


def zone_revoke(vault: Path, account: str, zone: str, actions: str | None = None) -> str:
    _require_personal(vault, "change access")
    text, data = _live(vault)
    raw, current = _grant(text, data, account, zone)
    if current is None:
        return f"{account} has no grant on {zone}; nothing changed."
    dropped = _actions(actions) if actions else list(current.get("allow", []))
    left = [a for a in current.get("allow", []) if a not in dropped]
    if left:
        current["allow"] = left
    else:
        raw["grants"].remove(current)
    _write_manifest(vault, set_table(text, ("accounts", account), raw))
    return f"Revoked {','.join(dropped)} on {zone} from {account}. Run `erudition access approve` to apply it."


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

    return re.sub(r"\{\{\s*(date|title)(?::([^}]*))?\s*\}\}", fill, text)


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


def scope_add(vault: Path, name: str, config_dir: str | None = None) -> str:
    """Account `<name>` with zone `professional/<name>` (its project and
    inbox folders; read, write, log) and read on `shared/reference`."""
    _require_personal(vault, "change access")
    key = name.lower()
    if not access._NAME.fullmatch(key) or key in access.RESERVED_ACCOUNT_IDS or key == PERSONAL:
        raise AccessCliError(
            f"Name {name!r} gives the account ID {key!r}; IDs are lowercase ASCII letters, digits "
            f"and '-', and not personal, {', '.join(sorted(access.RESERVED_ACCOUNT_IDS))}. Pick another name."
        )
    text, data = _live(vault)
    interface = _interface(vault)
    root = _projects_root(interface)
    zones = data.get("zones") or {}
    zone_id = f"professional/{key}"
    notes = [f"{root}/{name}", f"00-Inbox/{name}"]
    existing = zones.get(zone_id)
    zone_notes = list(existing.get("notes", [])) if isinstance(existing, dict) else notes
    ours = zone_notes == notes
    if key in (data.get("accounts") or {}):
        created = _create_folders(vault, interface, root, name) if ours else []
        if not created:
            return f"Account '{key}' already exists."
        return f"Account '{key}' already exists; finished its folders. Created {', '.join(created)}."
    if existing is None:
        text = set_table(text, ("zones", zone_id), {"notes": notes})
    if "shared/reference" not in zones:
        text = set_table(text, ("zones", "shared/reference"), {"notes": ["Memory/writing.md", "Templates"]})
    folder = config_dir or f"~/.claude-{key}/.claude"
    text = set_table(text, ("accounts", key), {
        "config_dir": folder,
        "grants": [{"zone": zone_id, "allow": list(ACTIONS)}, {"zone": "shared/reference", "allow": ["read"]}],
    })
    _write_manifest(vault, text)
    adopted = ours and (vault / root / name / f"{name}.md").exists()
    created = _create_folders(vault, interface, root, name) if ours else []
    return "\n".join([
        f"Added account '{key}' with zone {zone_id} ({', '.join(zone_notes)}) and read on shared/reference; "
        f"config_dir {folder}.",
        *([f"Adopted the existing {root}/{name} folder; its notes are unchanged."] if adopted else []),
        *(["Created " + ", ".join(created) + "."] if created else []),
        f"Next: run `erudition access approve`, then `erudition bootstrap --scope {key}` on each machine.",
    ])


def _touched_names(text: str) -> list[str]:
    value = parse_frontmatter(text)[0].get("touched_by")
    if isinstance(value, list):
        return [str(v) for v in value]
    return [value] if isinstance(value, str) and value else []


def _touched(vault: Path) -> Iterator[tuple[str, list[str]]]:
    """(vault path, `touched_by` names) of every readable `.md` file outside
    dot folders that is not a link."""
    for rel, _stem in access._notes(vault):
        if not (vault / rel).is_symlink():
            try:
                text = (vault / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            yield rel, _touched_names(text)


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


def export(vault: Path, zone: str, out: Path) -> str:
    """The zone's notes, its projects' Log lines, and every note an account
    granted on the zone touched, copied to `out` outside the vault. A note
    another non-personal zone claims is never copied."""
    _require_personal(vault, "export access")
    table = Vault(vault).manifest.access
    if zone not in table.zones:
        raise AccessCliError(f"Unknown zone {zone!r}. Known zones: {_list(sorted(table.zones))}")
    spec = table.zones[zone]
    out = out.expanduser()
    if _inside(out, vault):
        raise AccessCliError(f"Refused: {out} is inside the vault; export somewhere else.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise AccessCliError(f"Refused: {out} exists and is not an empty folder.")
    interface = _need_interface(vault)
    granted = {a.id for a in table.accounts.values() if a.has_grant_on(zone)}
    copies = {p.relative_to(vault).as_posix(): p for p in _files_under(vault, spec.notes)}
    touched = 0
    for rel, names in _touched(vault):
        if rel not in copies and granted & set(names) and access.zone_of(table, rel) in (PERSONAL, zone):
            copies[rel] = vault / rel
            touched += 1
    out.mkdir(parents=True, exist_ok=True)
    for rel, source in sorted(copies.items()):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    entries = export_log_lines(vault, interface, spec)
    log = [f"# {spec.label}: Log", ""]
    for month, items in itertools.groupby(entries, lambda item: f"{item.date:%Y-%m}"):
        log += ["", f"## {month}", "", *(f"{item.line} ({item.date.isoformat()})" for item in items)]
    if not entries:
        log.append("No Log lines for this zone.")
    (out / "Log.md").write_text("\n".join(log).strip() + "\n", encoding="utf-8", newline="\n")
    readme = [
        f"# Zone export: {zone}",
        "",
        f"- Exported: {dt.date.today().isoformat()}",
        f"- From vault: {vault.name}",
        f"- Notes: {_list(spec.notes)}",
        f"- Files copied: {len(copies)} ({touched} touched by {', '.join(sorted(granted)) or 'no account'})",
        f"- Log lines: {len(entries)} (in Log.md)",
    ]
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8", newline="\n")
    return f"Exported {zone} to {out}: {len(copies)} file(s), {len(entries)} Log line(s), README.md."


def _tagged(line: str, account_id: str) -> bool:
    match = re.search(r"\((?P<tag>[^()]+)\)(?:\s+\^[A-Za-z0-9-]+)?\s*$", line.rstrip())
    return match is not None and logline.split_source(match.group("tag"))[1] == account_id


def _first_approval(vault: Path) -> dt.date | None:
    """The date `System/access.lock` was first committed, else its
    `approved_at`, else None."""
    added = git_output(vault, "log", "--diff-filter=A", "--format=%aI", "--", access.LOCK_PATH)
    stamps = (added or "").split()
    if stamps:
        return dt.datetime.fromisoformat(stamps[-1]).date()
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


def purge(vault: Path, account: str, apply: bool = False, yes: bool = False, ask: Ask = input) -> str:
    """What `account` left in the vault: its tagged Log lines, the notes it
    touched, and the untagged pre-v6 lines it may have written. `apply`
    removes the tagged lines and the account from `touched_by`; notes are
    listed, never deleted."""
    _require_personal(vault, "purge access")
    if account == PERSONAL:
        raise AccessCliError("The personal account's lines and notes are the vault itself; nothing to purge.")
    table = Vault(vault).manifest.access
    interface = _need_interface(vault)
    first = _first_approval(vault)
    spec = table.accounts.get(account)
    zone_notes = [entry for g in (spec.grants if spec else ()) for entry in table.zones[g.zone].notes]
    projects = {Path(n).stem.casefold() for n in access._project_notes(vault, _projects_root(interface))
                if any(path_under(n, entry) for entry in zone_notes)}
    lines: dict[str, list[str]] = {}
    untagged = 0
    for day, rel in logline._dailies(vault, interface, None, dt.date.today()):
        rows = dailynote.read((vault / rel))[0].split("\n")
        for name in ("Log", dailynote.PENDING):
            span = dailynote.section(rows, name)
            if span is None:
                continue
            for i in range(span[0] + 1, span[1]):
                if _tagged(rows[i], account):
                    lines.setdefault(rel, []).append(rows[i].strip())
                elif name == "Log" and first is not None and day < first:
                    match = re.match(r"^- \[\[([^\]|#]+)", rows[i])
                    if match and match.group(1).strip().casefold() in projects:
                        untagged += 1
    notes = {rel: names for rel, names in _touched(vault) if account in names}
    only = sorted(rel for rel, names in notes.items() if set(names) == {account})
    count = sum(len(v) for v in lines.values())
    when = first.isoformat() if first else "the first approval (no lock found)"
    report = [
        f"Purge report for {account}:",
        f"Tagged Log lines: {count}",
        *(f"  {rel}: {line}" for rel, found in sorted(lines.items()) for line in found),
        f"Notes it touched: {len(notes)}",
        *(f"  {rel}" for rel in sorted(notes)),
        f"Touched only by {account}: {len(only)}",
        *(f"  {rel}" for rel in only),
        f"Untagged Log lines on its projects before {when}: {untagged} (written before v6; can't be attributed)",
    ]
    if not apply:
        report.append("Nothing changed; rerun with --apply to remove the tagged lines and the touched_by entries.")
        return "\n".join(report)
    _say(*report)
    if not _confirm(f"Remove {count} line(s) and {account} from {len(notes)} note(s)?", yes, ask):
        raise AccessCliError("Not purged; nothing changed.")
    with logline.vault_lock(vault):
        for rel in lines:
            target = vault / rel
            text, newline = dailynote.read(target)
            rows = text.split("\n")
            tagged = {i for name in ("Log", dailynote.PENDING) if (span := dailynote.section(rows, name))
                      for i in range(span[0] + 1, span[1]) if _tagged(rows[i], account)}
            kept = [row for i, row in enumerate(rows) if i not in tagged]
            dailynote.write_atomic(vault, target, "\n".join(dailynote.drop_empty_pending(kept)).replace("\n", newline),
                                   newline="")
        for rel in notes:
            target = vault / rel
            text, newline = dailynote.read(target)
            dailynote.write_atomic(vault, target, _drop_name(text, account).replace("\n", newline), newline="")
    return f"Purged {account}: removed {count} Log line(s); dropped it from touched_by in {len(notes)} note(s); no note deleted."


Commands = Mapping[str, tuple[Callable[..., str], str, str]]
_FLAG = {"action": "store_true"}
_MANY = {"nargs": "*", "default": []}
_OPTIONS: dict[str, dict] = {
    "--vault": {"help": "the vault (default: the configured one)"},
    "--path": {"help": "the full decision for read, write and log on this vault path"},
    "--yes": _FLAG,
    "--apply": _FLAG,
    "--notes": _MANY,
    "--repos": _MANY,
    "--remotes": _MANY,
    "out": {"type": Path},
    "actions": {"help": "comma-separated: read,write,log"},
    "[actions]": {"nargs": "?"},
}
_ACCESS: Commands = {
    "show": (show, "account --path", "an account's zones, grants, lock status and refusals"),
    "approve": (approve, "--yes", "approve the live access table (writes System/access.lock)"),
    "suggest": (suggest_zone, "zone", "offer the files a shared zone's notes link to that its readers can't read"),
    "export": (export, "zone out", "copy a zone's notes, Log lines and touched notes out of the vault"),
    "purge": (purge, "account --apply --yes", "report (and with --apply remove) what an account left in the vault"),
}
_ZONE: Commands = {
    "add": (zone_add, "zone --label --notes --repos --remotes --yes", "declare a zone (a shared zone is scanned first)"),
    "grant": (zone_grant, "account zone actions --yes", "grant an account actions on a zone"),
    "revoke": (zone_revoke, "account zone [actions]", "revoke an account's actions on a zone (all when none given)"),
}


def run_commands(prog: str, description: str, commands: Commands, options: Mapping[str, dict], argv: list[str],
                 first: str = "") -> int:
    """Parse `argv` as one of `commands` and run it. A command is its
    function, its arguments in order (each after `first`, with the
    `add_argument` keywords `options` holds for it; `[name]` is `name` under
    its own keywords) and its help line. The function gets the vault, then
    every argument by name."""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    sub = parser.add_subparsers(dest="action", required=True)
    for name, (_, arguments, summary) in commands.items():
        p = sub.add_parser(name, help=summary)
        for argument in f"{first} {arguments}".split():
            p.add_argument(argument.strip("[]"), **options.get(argument, {}))
    args = vars(parser.parse_args(argv))
    handler = commands[args.pop("action")][0]
    return _run(lambda vault: handler(vault, **args), args.pop("vault"))


def run(argv: list[str]) -> int:
    return run_commands("erudition access", "See, change, approve, export or purge access.", _ACCESS, _OPTIONS, argv,
                        "--vault")


def run_zone(argv: list[str]) -> int:
    return run_commands("erudition zone", "Add a zone, or grant or revoke one.", _ZONE, _OPTIONS, argv, "--vault")


_SCOPE: Commands = {
    "add": (scope_add, "name --config-dir --vault", "add an account with its own professional zone and folders"),
    "show": (lambda vault, name: show(vault, name), "name --vault", "alias of `erudition access show <name>`"),
    "export": (
        lambda vault, name, out: export(vault, f"professional/{name}", out),
        "name --out --vault",
        "alias of `erudition access export professional/<name> <out>`",
    ),
}


def run_scope(argv: list[str]) -> int:
    """`erudition scope`, the v5 commands kept as aliases: `add` is
    `scope_add`, `show` is `erudition access show <name>`, `export` is
    `erudition access export professional/<name> <out>`."""
    options: dict[str, dict] = {"--config-dir": {"help": "its Claude config folder (default ~/.claude-<name>/.claude)"},
                                "--out": {"required": True, "type": Path}}
    return run_commands("erudition scope", "Add, show or export an account (aliases of `erudition access`).", _SCOPE,
                        options, argv)


def _run(dispatch: Callable[[Path], str], vault_arg: str | None) -> int:
    try:
        print(dispatch(Path(vault_arg).expanduser().resolve() if vault_arg else config.from_working_folder().vault_path))
    except (AccessCliError, ManifestError, InterfaceError, config.EruditionConfigError) as exc:
        print(exc)
        return exc.code if isinstance(exc, AccessCliError) else 1
    return 0
