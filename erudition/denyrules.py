"""Claude Code deny rules for non-personal accounts.

`regenerate` rewrites the `permissions.deny` entries Erudition owns in each
non-personal account's `settings.json` on this host, from the approved
access table, so a work account can't read the vault or a repo it has no
grant on with Claude Code's own tools. No other module defines deny rules.

An account is denied `Read` and `Edit` on the vault, and on every folder
under the host's `projects_root` whose `access.repo_zone` is `personal` or a
zone the account can't read; a folder in a zone it can read but not write is
denied `Edit` only (v6/11), which Claude Code applies to every file-editing
tool. Claude Code applies a changed deny list to a session that is already
running (v6/06 spike).

Which rules are Erudition's lives in the vault, at
`.erudition/deny-<account>.json`, out of the account's reach: a rule that
was in `settings.json` before Erudition first wanted it is the user's and is
never removed. The record also holds a fingerprint of the lock and of the
repos under `projects_root` (folder and origin) and of the live hints below;
a run whose fingerprint matches, with every wanted rule still in place,
changes nothing. `RULES_VERSION` is part of the fingerprint, so a release
that changes which rules a table yields regenerates once on upgrade.

The rules come from the table the caller passes, which is always the
approved lock, never the live manifest. The live manifest's
`[automation.projects]` map is read only to find personal repos, so it can
add a deny rule but never drop one.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from erudition import access, dailynote, logline
from erudition.access import PERSONAL, AccessTable
from erudition.git_utils import git_output
from erudition.interface import load_interface
from erudition.manifest import host_key, load_manifest, same_path_key

RULES_VERSION = 2
"""1: 0.7.0–0.7.1. 2: read-only repos keep their `Edit` rule (0.7.2)."""


@dataclass(frozen=True)
class Change:
    """One rule added to or removed from one account's settings."""

    account: str
    settings: Path
    rule: str
    added: bool


class DenyRulesError(RuntimeError):
    """A settings or record file Erudition won't rewrite (unreadable, not a
    JSON object)."""


def record_path(vault: Path, account_id: str) -> Path:
    return vault / dailynote.WORKDIR / f"deny-{account_id}.json"


def origin_of(folder: Path) -> str | None:
    """The `origin` URL of the repo at `folder` itself (not a parent repo),
    or None when it has no `.git` or no origin."""
    if not (folder / ".git").exists():
        return None
    return (git_output(folder, "remote", "get-url", "origin") or "").strip() or None


def repo_folders(root: Path | None) -> list[Path]:
    if root is None or not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))


Survey = list[tuple[Path, "str | None"]]


def survey(root: Path | None) -> Survey:
    """Every folder under `root` with its `origin` URL."""
    return [(folder, origin_of(folder)) for folder in repo_folders(root)]


def live_hints(vault: Path) -> tuple[Mapping[str, str], str]:
    """The live manifest's `[automation.projects]` and the note interface's
    projects folder; empty defaults when either can't be read."""
    try:
        manifest = load_manifest(vault)
    except Exception:  # noqa: BLE001
        return {}, access.DEFAULT_PROJECTS_NOTES
    try:
        interface = load_interface(vault, manifest)
    except Exception:  # noqa: BLE001
        interface = None
    notes = interface.folders.projects.strip("/") if interface else access.DEFAULT_PROJECTS_NOTES
    return manifest.automation.projects, notes


def folder_zone(table: AccessTable, folder: Path, root: Path, vault: Path) -> str | None:
    """`access.repo_zone` of the repo at `folder` under `root`, judged with
    its origin and the vault's live hints."""
    hints, notes = live_hints(vault)
    return access.repo_zone(table, folder, origin_of(folder), root, automation_projects=hints, vault=vault,
                            projects_notes=notes)


def path_rules(path: Path | str) -> list[str]:
    """`Read` and `Edit` denied on `path`."""
    from erudition.bootstrap import vault_rule

    rule = vault_rule(path)
    return [f"Read({rule}/**)", f"Edit({rule}/**)"]


def deny_rules(table: AccessTable, account_id: str, vault: Path, host: str | None,
               repos: Survey | None = None) -> list[str]:
    """Every rule Erudition wants in the account's `permissions.deny`, once
    each: `Read` and `Edit` on the vault and on each folder under
    `projects_root` that is personal or in a zone the account can't read,
    `Edit` alone on a folder in a zone it can read but not write. Unclaimed
    folders and writable zones get no rule."""
    account = table.accounts[account_id]
    root = table.projects_root(host)
    rules = path_rules(vault)
    if root is None:
        return rules
    hints, notes = live_hints(vault)
    for folder, origin in survey(root) if repos is None else repos:
        zone = access.repo_zone(table, folder, origin, root, automation_projects=hints, vault=vault,
                                projects_notes=notes)
        if zone is None:
            continue
        if zone == PERSONAL or not account.allows(zone, "read"):
            rules += path_rules(folder)
        elif not account.allows(zone, "write"):
            rules += path_rules(folder)[1:]
    return list(dict.fromkeys(rules))


def fingerprint(lock_sha: str, repos: Survey, vault: Path) -> str:
    """sha256 of the lock, every (folder, origin) pair, the live hints, the
    rules version and the vault's path (the record moves with the vault, and
    a moved vault needs its new path denied)."""
    pairs = []
    for folder, url in repos:
        remote = access.normalise_remote(url)
        origin = f"{remote.host}/{remote.owner}/{remote.repo}" if remote else (url or "")
        pairs.append((same_path_key(folder.name), origin))
    hints, notes = live_hints(vault)
    body = [lock_sha, sorted(pairs), sorted((same_path_key(k), v) for k, v in hints.items()), notes, RULES_VERSION,
            str(vault)]
    return hashlib.sha256(json.dumps(body).encode("utf-8")).hexdigest()


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise DenyRulesError(f"can't read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise DenyRulesError(f"{path} isn't a JSON object")
    return data


def regenerate_account(vault: Path, table: AccessTable, account_id: str, settings: Path, lock_sha: str,
                       host: str | None, repos: Survey | None = None) -> list[Change]:
    """Bring one account's `settings` in line with `table`; returns what
    changed. Raises DenyRulesError for a file it can't read."""
    record_file = record_path(vault, account_id)
    if repos is None:
        repos = survey(table.projects_root(host))
    stamp = fingerprint(lock_sha, repos, vault)
    with logline.vault_lock(vault):
        record = _read_json(record_file)
        current = _read_json(settings)
        perms = current.get("permissions")
        perms = dict(perms) if isinstance(perms, dict) else {}
        deny = [r for r in perms["deny"] if isinstance(r, str)] if isinstance(perms.get("deny"), list) else []
        same_target = record.get("settings") == str(settings)
        owned = {r for r in record.get("owned", []) if isinstance(r, str)} if same_target else set()
        wanted = {r for r in record.get("wanted", []) if isinstance(r, str)}
        if same_target and record.get("fingerprint") == stamp and "wanted" in record and wanted <= set(deny):
            return []
        want = deny_rules(table, account_id, vault, host, repos=repos)
        drop = [r for r in deny if r in owned and r not in want]
        add = [r for r in want if r not in deny]
        changes = [Change(account_id, settings, r, False) for r in drop]
        changes += [Change(account_id, settings, r, True) for r in add]
        if changes:
            perms["deny"] = [r for r in deny if r not in drop] + add
            text = json.dumps(dict(current, permissions=perms), indent=2, ensure_ascii=False) + "\n"
            dailynote.write_atomic(vault, settings, text, newline="\n")
        kept = sorted((owned & set(want)) | set(add))
        body = json.dumps({"settings": str(settings), "fingerprint": stamp, "owned": kept, "wanted": want},
                          indent=2) + "\n"
        dailynote.write_atomic(vault, record_file, body, newline="\n")
    return changes


def regenerate(vault: Path, table: AccessTable, lock_sha: str, host: str | None) -> list[Change]:
    """Bring every local non-personal config folder's deny rules in line with
    `table` (approved as `lock_sha`); returns what changed. A config folder
    that doesn't exist on this host is skipped: bootstrap creates it. An
    account whose files can't be read is reported on stderr and skipped, so
    the others still get their rules."""
    changes: list[Change] = []
    repos: Survey | None = None
    for account_id in sorted(table.accounts):
        if account_id == PERSONAL:
            continue
        folder = access.account_config_dir(table, account_id, host)
        if folder is None or not folder.is_dir():
            continue
        if repos is None:
            repos = survey(table.projects_root(host))
        try:
            changes += regenerate_account(vault, table, account_id, folder / "settings.json", lock_sha, host, repos)
        except DenyRulesError as exc:
            print(f"erudition: deny rules for {account_id} not updated: {exc}", file=sys.stderr)
    return changes


def lock_sha(table: AccessTable) -> str:
    return hashlib.sha256(access.canonical(table)).hexdigest()


def refresh(vault: Path, host: str | None = None) -> list[Change]:
    """`regenerate` from the approved lock, as the hooks run it; nothing
    without a valid lock."""
    lock = access.load_lock(vault)
    if not isinstance(lock, AccessTable):
        return []
    return regenerate(vault, lock, lock_sha(lock), host or host_key())
