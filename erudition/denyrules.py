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
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from erudition import access
from erudition.access import PERSONAL, AccessTable
from erudition.git_utils import run_git
from erudition.manifest import same_path_key
from erudition.workdir import NAME as WORKDIR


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
    return Path(vault) / WORKDIR / f"deny-{account_id}.json"


def origin_of(folder: Path) -> str | None:
    """The `origin` URL of the repo at `folder` itself (not a parent repo),
    or None when it has no `.git` or no origin."""
    if not (folder / ".git").exists():
        return None
    try:
        result = run_git(folder, "remote", "get-url", "origin")
    except (OSError, subprocess.SubprocessError):
        return None
    return (result.stdout.strip() or None) if result.returncode == 0 else None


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
    from erudition.interface import load_interface
    from erudition.manifest import load_manifest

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


def path_rules(path: Path | str, windows: bool | None = None) -> list[str]:
    """`Read` and `Edit` denied on `path`."""
    return [read_rule(path, windows), edit_rule(path, windows)]


def read_rule(path: Path | str, windows: bool | None = None) -> str:
    from erudition.bootstrap import vault_rule

    return f"Read({vault_rule(path, windows)}/**)"


def edit_rule(path: Path | str, windows: bool | None = None) -> str:
    from erudition.bootstrap import vault_rule

    return f"Edit({vault_rule(path, windows)}/**)"


def repo_denials(table: AccessTable, account_id: str, vault: Path, host: str | None,
                 repos: Survey | None = None) -> list[tuple[Path, bool]]:
    """Each folder under `projects_root` the account may not change, with
    whether it may read it: personal or in a zone without `read` → False;
    in a zone with `read` but not `write` → True. Unclaimed folders and
    writable zones are left out."""
    account = table.accounts[account_id]
    root = table.projects_root(host)
    if root is None:
        return []
    hints, notes = live_hints(vault)
    denied = []
    for folder, origin in survey(root) if repos is None else repos:
        zone = access.repo_zone(table, folder, origin, root, automation_projects=hints, vault=vault,
                                projects_notes=notes)
        if zone is None:
            continue
        if zone == PERSONAL or not account.allows(zone, "read"):
            denied.append((folder, False))
        elif not account.allows(zone, "write"):
            denied.append((folder, True))
    return denied


def denied_repos(table: AccessTable, account_id: str, vault: Path, host: str | None,
                 repos: Survey | None = None) -> list[Path]:
    """The folders under `projects_root` the account may not open: personal,
    or in a zone it can't read."""
    return [folder for folder, readable in repo_denials(table, account_id, vault, host, repos) if not readable]


def deny_rules(table: AccessTable, account_id: str, vault: Path, host: str | None,
               windows: bool | None = None, repos: Survey | None = None) -> list[str]:
    """Every rule Erudition wants in the account's `permissions.deny`, once
    each."""
    rules = path_rules(vault, windows)
    for folder, readable in repo_denials(table, account_id, vault, host, repos):
        rules += [edit_rule(folder, windows)] if readable else path_rules(folder, windows)
    return list(dict.fromkeys(rules))


def fingerprint(lock_sha: str, repos: Survey, vault: Path) -> str:
    """sha256 of the lock, every (folder, origin) pair, the live hints and,
    from `RULES_VERSION` 2 on, the rules version."""
    pairs = []
    for folder, url in repos:
        remote = access.normalise_remote(url)
        origin = f"{remote.host}/{remote.owner}/{remote.repo}" if remote else (url or "")
        pairs.append((same_path_key(folder.name), origin))
    hints, notes = live_hints(vault)
    body: list = [lock_sha, sorted(pairs), sorted((same_path_key(k), v) for k, v in hints.items()), notes]
    body.append(RULES_VERSION)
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


def _deny_list(settings: dict) -> list[str]:
    perms = settings.get("permissions")
    deny = perms.get("deny") if isinstance(perms, dict) else None
    return [r for r in deny if isinstance(r, str)] if isinstance(deny, list) else []


def regenerate_account(vault: Path, table: AccessTable, account_id: str, settings: Path, lock_sha: str,
                       host: str | None, repos: Survey | None = None) -> list[Change]:
    """Bring one account's `settings` in line with `table`; returns what
    changed. Raises DenyRulesError for a file it can't read."""
    from erudition import dailynote
    from erudition.logline import vault_lock

    vault = Path(vault)
    record_file = record_path(vault, account_id)
    if repos is None:
        repos = survey(table.projects_root(host))
    stamp = fingerprint(lock_sha, repos, vault)
    with vault_lock(vault):
        record = _read_json(record_file)
        current = _read_json(settings)
        deny = _deny_list(current)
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
            old = current.get("permissions")
            perms: dict = dict(old) if isinstance(old, dict) else {}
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
    from erudition.manifest import host_key

    lock = access.load_lock(Path(vault))
    if not isinstance(lock, AccessTable):
        return []
    return regenerate(Path(vault), lock, lock_sha(lock), host or host_key())


__all__ = [
    "RULES_VERSION", "Change", "DenyRulesError", "deny_rules", "denied_repos", "edit_rule", "fingerprint",
    "live_hints", "lock_sha", "origin_of", "path_rules", "read_rule", "record_path", "refresh", "regenerate",
    "regenerate_account", "repo_denials", "repo_folders", "survey",
]
