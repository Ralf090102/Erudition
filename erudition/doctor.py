"""`erudition doctor`: check, without changing anything, that this machine is
set up the way the vault's manifest (`System/machines.toml`) says.

One line per check: `✅` fine, `⚠️` works but has drifted, `❌ <reason> →
<fix>` broken. Exits 1 if any check is ❌. Fixing is `erudition bootstrap`'s
job; doctor never writes to the home folder or the vault's notes.

Every line is a `Record` with an ID from `CHECK_IDS`. `--json` prints the
records as one schema-1 document instead of text. A personal run without
`--home` also leaves that document in the vault's untracked
`.erudition/doctor/<host>/<account>.json`, which the session-start brief reads.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Literal

import erudition
from erudition import access, bootstrap, summarise, workdir
from erudition.dailynote import write_atomic
from erudition.git_utils import run_git
from erudition.manifest import DEFAULT_MANIFEST_PATH, DEFAULT_SUMMARIZER, Manifest, ManifestError, host_key, load_manifest
from erudition.scope import Scope

BOOTSTRAP = "erudition bootstrap"


SCHEMA = 1

CHECK_IDS: dict[str, str] = {
    "vault": "vault",
    "commands": "commands",
    "summarizer": "summarizer",
    "version": "version",
    "user_config": "user config",
    "host": "host",
    "mcp": "mcp",
    "claude_md": "CLAUDE.md",
    "skills": "skills",
    "required_skills": "required skills",
    "settings": "settings",
    "untracked": "untracked",
    "access": "access",
    "zones": "zones",
    "refusals": "refusals",
    "scope": "scope",
    "notes": "notes",
    "hooks": "hooks",
    "deny": "deny",
    "vault_hooks": "vault hooks",
    "login": "login",
    "git_email": "git email",
    "credential_helper": "credential helper",
    "gh_login": "gh login",
    "identity": "identity",
}
"""Every check ID doctor may record, with the name its text line shows. IDs
are schema 1's interface: adding one keeps the schema number, renaming or
removing one bumps it."""

Status = Literal["ok", "warn", "fail", "info"]
MARKS: dict[Status, str] = {"ok": "✅", "warn": "⚠️", "fail": "❌", "info": "ℹ️"}


@dataclasses.dataclass(frozen=True)
class Record:
    """One check result. `subject` tells apart several records of one check
    (the missing command, the identity compared) and is None otherwise;
    `fix` is set exactly when `status` is fail. Field order is the JSON's."""

    id: str
    status: Status
    subject: str | None
    detail: str
    fix: str | None = None

    def __post_init__(self) -> None:
        if self.id not in CHECK_IDS:
            raise KeyError(f"doctor check {self.id!r} is not in CHECK_IDS")
        if self.status not in MARKS or (self.fix is not None) != (self.status == "fail"):
            raise ValueError(f"doctor record {self.id}: status {self.status!r} with fix {self.fix!r}")

    def line(self) -> str:
        text = f"{MARKS[self.status]} {CHECK_IDS[self.id]}: {self.detail}"
        return f"{text} → {self.fix}" if self.fix is not None else text


class Report:
    """The records of one doctor run. With `echo` (text mode) each record is
    printed as it is recorded, so a check that raises leaves the lines
    before it on screen; without it (`--json`) nothing is printed."""

    def __init__(self, home: Path, home_overridden: bool, echo: bool = True):
        self.home = home
        self.home_overridden = home_overridden
        self.echo = echo
        self.records: list[Record] = []

    @property
    def failed(self) -> bool:
        return any(record.status == "fail" for record in self.records)

    def ok(self, check: str, detail: str, subject: str | None = None) -> None:
        self._add(Record(check, "ok", subject, detail))

    def warn(self, check: str, detail: str, subject: str | None = None) -> None:
        self._add(Record(check, "warn", subject, detail))

    def fail(self, check: str, reason: str, fix: str, subject: str | None = None) -> None:
        self._add(Record(check, "fail", subject, reason, fix))

    def info(self, check: str, detail: str, subject: str | None = None) -> None:
        self._add(Record(check, "info", subject, detail))

    def refuse(self, text: str, fix: str) -> None:
        """The shell-scope refusal: a `scope` fail whose text line is the
        bare refusal."""
        self._add(Record("scope", "fail", None, text, fix), line=text)

    def say(self, line: str) -> None:
        """A text-mode line that is no check (`Vault: <path>`)."""
        if self.echo:
            print(line)

    def _add(self, record: Record, line: str | None = None) -> None:
        self.records.append(record)
        self.say(record.line() if line is None else line)




def check_commands(r: Report, manifest: Manifest) -> None:
    missing = [(cmd, hint) for cmd, hint in manifest.check_commands.items() if not shutil.which(cmd)]
    for cmd, hint in missing:
        r.fail("commands", f"{cmd} not found", f"install it: {hint}", subject=cmd)
    if not missing:
        listed = ", ".join(manifest.check_commands) or "none listed"
        r.ok("commands", listed)


HELP_TIMEOUT_SECONDS = 15


def _long_options(argv: list[str]) -> list[str]:
    """The long options among the words, each named up to any `=`, in order, once."""
    found: list[str] = []
    for word in argv:
        name = word.split("=", 1)[0]
        if name.startswith("--") and len(name) > 2 and name not in found:
            found.append(name)
    return found


def _in_help(option: str, help_text: str) -> bool:
    """True when `option` heads an entry of `claude --help`: two spaces, any
    aliases (`-n, ` or `--allowedTools, `), then the option. Description lines
    sit further in, so an option they mention doesn't count."""
    pattern = rf"^  (?:-\w, |--[\w-]+, )*{re.escape(option)}(?=[ ,]|$)"
    return re.search(pattern, help_text, re.MULTILINE) is not None


def _claude_help(r: Report, claude: str) -> str:
    """`claude --help`'s text, or raises ValueError with the reason it
    couldn't be read."""
    env = {**bootstrap.claude_env(r.home if r.home_overridden else None, None), "ERU_AUTOMATION": "1"}
    try:
        result = summarise._run([claude, "--help"], "", HELP_TIMEOUT_SECONDS, summarise.work_dir(), env)
    except subprocess.TimeoutExpired:
        raise ValueError("timed out") from None
    except OSError as exc:
        raise ValueError(f"failed to start: {exc.__class__.__name__}") from None
    if result.returncode != 0:
        raise ValueError(f"exited {result.returncode}")
    if not re.search(r"^Options:$", result.stdout, re.MULTILINE):
        raise ValueError("no Options: line")
    return result.stdout


def check_summarizer(r: Report, manifest: Manifest) -> None:
    """When automation is on and the summarizer is `claude`, every long option
    it passes must be one the installed CLI lists: a CLI that rejects one
    exits 1, and every draft falls back to its title."""
    automation = manifest.automation
    if not automation.enabled:
        return
    try:
        argv = summarise.parse_summarizer(automation.summarizer)
    except ValueError:
        r.fail("summarizer", "can't parse [automation] summarizer", "fix [automation] summarizer")
        return
    exe = shutil.which(argv[0])
    if exe is None:
        r.fail("summarizer", f"{argv[0]} not found", "install Claude Code, or set [automation] summarizer")
        return
    if not summarise.is_claude(exe):
        r.ok("summarizer", "custom command, not checked")
        return
    try:
        help_text = _claude_help(r, exe)
    except ValueError as exc:
        r.warn("summarizer", f"couldn't read claude --help ({exc})")
        return
    missing = [opt for opt in _long_options(argv) if not _in_help(opt, help_text)]
    required = _long_options(summarise.parse_summarizer(DEFAULT_SUMMARIZER))
    needed = [opt for opt in missing if opt in required]
    if needed:
        r.fail(
            "summarizer",
            f"claude has no {', '.join(needed)} (every draft would fall back)",
            "update Claude Code (claude update), or set [automation] summarizer without them",
        )
    elif missing:
        r.warn(
            "summarizer",
            f"claude --help doesn't list {', '.join(missing)} (it may be hidden; a draft falls back if claude rejects it)",
        )
    else:
        r.ok("summarizer", automation.summarizer)


def upgrade_fix(pin: str) -> str:
    """How to install the pinned version. `erudition upgrade` refuses on
    Windows while any `erudition` runs, so there the fix is the raw line; it
    also refuses outside a uv tool install, so the POSIX fix names that line."""
    if sys.platform == "win32":
        return f"close all Claude sessions, then run uv tool install --force erudition-mcp=={pin}"
    return f"run erudition upgrade (or, outside a uv tool install: uv tool install erudition-mcp=={pin})"


def check_version(r: Report, manifest: Manifest) -> None:
    pin, mine = manifest.erudition_version, erudition.__version__
    if pin is None:
        r.warn("version", f"{mine}; the manifest pins no erudition_version")
    elif pin != mine:
        r.fail("version", f"{mine} installed, the vault expects {pin}", upgrade_fix(pin))
    else:
        r.ok("version", mine)


def check_user_config(r: Report, vault: Path) -> None:
    path = r.home / ".config" / "erudition" / "erudition.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError:
        r.fail("user_config", f"{path} is missing", BOOTSTRAP)
        return
    except tomllib.TOMLDecodeError as exc:
        r.fail("user_config", f"{path} isn't valid TOML ({exc})", f"fix it, or delete it and run {BOOTSTRAP}")
        return
    configured = data.get("vault_path")
    if not configured:
        r.fail("user_config", f"{path} has no vault_path", BOOTSTRAP)
    elif not _same_path(configured, vault):
        r.fail("user_config", f"vault_path is {configured}, not this vault", BOOTSTRAP)
    else:
        r.ok("user_config", f"{path} points at the vault")


def check_host(r: Report, manifest: Manifest) -> None:
    key, section = manifest.current_host()
    if section is None:
        r.fail("host", f"{key} has no [hosts.{key}] section", BOOTSTRAP)
    else:
        r.ok("host", f"{key} is in {DEFAULT_MANIFEST_PATH}")


def check_mcp(r: Report, manifest: Manifest) -> None:
    if not manifest.bootstrap.mcp:
        r.ok("mcp", "not set up by this manifest")
        return
    name = manifest.bootstrap.mcp_name
    claude = shutil.which("claude")
    if claude is None:
        r.fail("mcp", "claude not found", "install Claude Code")
        return
    env = bootstrap.claude_env(r.home if r.home_overridden else None, None)
    try:
        result = subprocess.run(
            [claude, "mcp", "get", name],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, cwd=r.home, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        r.fail("mcp", f"claude mcp get failed: {exc}", f"run claude mcp get {name} by hand")
        return
    if result.returncode != 0:
        r.fail("mcp", f"no {name} server ({bootstrap._first_line(result)})", BOOTSTRAP)
        return
    fields = _fields(result.stdout)
    scope, command = fields.get("scope", ""), fields.get("command", "")
    if not scope.lower().startswith("user"):
        r.fail("mcp", f"{name} comes from {scope or 'an unknown scope'}, not user scope", BOOTSTRAP)
    elif not command or not shutil.which(command):
        r.fail("mcp", f"its command {command or '(none)'} is not on PATH", BOOTSTRAP)
    else:
        r.ok("mcp", f"{name} runs {command} (user scope)")


def check_claude_md(r: Report, vault: Path, manifest: Manifest) -> None:
    rel = manifest.bootstrap.claude_md_import
    if not rel:
        r.ok("claude_md", "not set up by this manifest")
        return
    path = r.home / ".claude" / "CLAUDE.md"
    if bootstrap._read(path) == bootstrap.claude_md_text(r.home, vault, rel):
        r.ok("claude_md", f"imports {rel}")
    elif path.exists():
        r.fail("claude_md", f"{path} is not the import of {rel}", BOOTSTRAP)
    else:
        r.fail("claude_md", f"{path} is missing", BOOTSTRAP)


def check_skills(r: Report, vault: Path, manifest: Manifest) -> None:
    rel = manifest.bootstrap.skills_dir
    if not rel:
        r.ok("skills", "not set up by this manifest")
        return
    source = vault / rel
    if not source.is_dir():
        r.fail("skills", f"{rel} is not in the vault", "add it or fix [bootstrap] skills_dir")
        return
    skills_home = r.home / ".claude" / "skills"
    missing, drifted, linked = [], [], 0
    for folder in sorted(p for p in source.iterdir() if p.is_dir()):
        link = skills_home / folder.name
        if bootstrap._points_at(link, folder):
            linked += 1
        elif bootstrap._is_link(link):
            drifted.append(f"{folder.name} links elsewhere")
        elif link.exists():
            drifted.append(f"{folder.name} is a real folder")
        else:
            missing.append(folder.name)
    if missing:
        r.fail("skills", "not linked: " + ", ".join(missing), BOOTSTRAP)
    elif drifted:
        r.warn("skills", "; ".join(drifted) + f" (not the vault copy; {BOOTSTRAP} relinks)")
    else:
        r.ok("skills", f"{linked} linked to the vault")


def check_required_skills(r: Report, manifest: Manifest) -> None:
    skills_home = r.home / ".claude" / "skills"
    missing = [(name, hint) for name, hint in manifest.check_skills.items() if not (skills_home / name).is_dir()]
    for name, hint in missing:
        r.fail("required_skills", f"{name} not found", hint, subject=name)
    if not missing:
        r.ok("required_skills", ", ".join(manifest.check_skills) or "none listed")


def check_settings(r: Report, vault: Path, manifest: Manifest) -> None:
    rel = manifest.bootstrap.settings_fragment
    if not rel:
        r.ok("settings", "not set up by this manifest")
        return
    try:
        fragment = bootstrap.filled_fragment(r.home, vault, rel, manifest.current_host()[1] or {})
    except bootstrap.FragmentError as exc:
        r.fail("settings", exc.reason, exc.fix)
        return
    path = r.home / ".claude" / "settings.json"
    text = bootstrap._read(path)
    if text is None:
        r.fail("settings", f"{path} is missing", BOOTSTRAP)
        return
    try:
        current = json.loads(text)
    except ValueError as exc:
        r.fail("settings", f"{path} isn't valid JSON ({exc})", "fix it by hand")
        return
    if bootstrap.settings_include(current, fragment):
        r.ok("settings", f"include {rel}")
    else:
        r.fail("settings", f"{path} differs from {rel}", BOOTSTRAP)


def check_untracked(r: Report, vault: Path, manifest: Manifest) -> None:
    paths = manifest.check_untracked
    if not paths:
        r.ok("untracked", "none listed")
        return
    if shutil.which("git") is None:
        r.fail("untracked", "git not found", "install git")
        return
    try:
        result = run_git(vault, "ls-files", "--", *paths)
    except (OSError, subprocess.TimeoutExpired) as exc:
        r.warn("untracked", f"can't list tracked files ({exc})")
        return
    if result.returncode != 0:
        r.warn("untracked", f"can't list tracked files ({bootstrap._first_line(result)})")
        return
    tracked = result.stdout.splitlines()
    for path in tracked:
        r.fail("untracked", f"{path} is tracked", f"git rm --cached {path}", subject=path)
    if not tracked:
        r.ok("untracked", ", ".join(paths) + " not tracked")


def check_access(r: Report, vault: Path, manifest: Manifest) -> None:
    """Lock status, zone folders that don't exist and each account's refusal
    count. Silent for a vault with no `[access]` table and no lock."""
    if "access" not in manifest.access_source and not (vault / access.LOCK_PATH).exists():
        return
    from erudition.access_cli import refusal_summary

    try:
        table = manifest.access
    except ManifestError as exc:
        r.fail("access", str(exc), f"fix {DEFAULT_MANIFEST_PATH}")
        return
    line = access.approval_line(vault, manifest)
    if line is None:
        r.ok("access", f"{access.LOCK_PATH} matches the live table")
    else:
        r.warn("access", line)
    missing = sorted({entry for zone in table.zones.values() for entry in zone.notes if not (vault / entry).exists()})
    if missing:
        r.warn("zones", "missing " + ", ".join(missing))
    elif table.zones:
        r.ok("zones", f"{len(table.zones)} zone(s), every notes path exists")
    others = sorted(a for a in table.accounts if a != access.PERSONAL)
    if others:
        counts = ", ".join(f"{a} {refusal_summary(vault, a)[0]}" for a in others)
        r.info("refusals", f"last 7 days: {counts}")


def check_scope_access(r: Report, vault: Path, manifest: Manifest, name: str) -> None:
    """Lock status and the account's refusals; run from a non-personal
    account it shows totals only."""
    from erudition.access_cli import refusal_summary

    line = access.approval_line(vault, manifest)
    if line is not None:
        r.warn("access", line)
    total, rules, _ = refusal_summary(vault, name)
    detail = f"{total} in the last 7 days"
    if rules and access.current_account(vault).kind == "personal":
        detail += ": " + ", ".join(f"{rule} {count}" for rule, count in rules.most_common())
    r.info("refusals", detail)


def run_scope(r: Report, vault: Path, manifest: Manifest, name: str) -> int:
    fix = f"{BOOTSTRAP} --scope {name}"
    spec = bootstrap.approved_scope(vault, manifest, name)
    if isinstance(spec, str):
        r.fail("scope", spec, "run `erudition access approve` as the personal account")
        return 1
    scope = Scope(spec, vault)
    config_dir = bootstrap.scope_config_dir(r.home, r.home_overridden, scope, {})
    if config_dir is None:
        r.fail("scope", f"account {name} has no config_dir", f"add config_dir to [accounts.{name}]")
        return 1
    r.ok("scope", f"{name} → {config_dir}")

    missing = [entry for entry in spec.notes if not (vault / entry).exists()]
    if missing:
        r.fail("notes", "missing " + ", ".join(missing), "create them in the vault")
    else:
        r.ok("notes", ", ".join(spec.notes))

    check_scope_claude_md(r, vault, manifest, scope, config_dir, fix)
    check_scope_skills(r, vault, manifest, scope, config_dir, fix)
    settings = _scope_settings(r, config_dir, fix)
    if settings is not None:
        check_scope_hooks(r, settings, name, fix)
        check_scope_deny(r, settings, vault, name, fix)
    check_vault_project_hooks(r, vault, name)
    entry = bootstrap.scope_mcp_entry(config_dir, manifest.bootstrap.mcp_name)
    if bootstrap.scope_mcp_ok(entry, vault, scope):
        r.ok("mcp", f"{manifest.bootstrap.mcp_name} runs erudition with ERUDITION_SCOPE={name}")
    elif entry is None:
        r.fail("mcp", f"no {manifest.bootstrap.mcp_name} server in {config_dir / '.claude.json'}", fix)
    else:
        r.fail("mcp", f"{manifest.bootstrap.mcp_name} has the wrong command or env", fix)
    check_version(r, manifest)
    check_scope_access(r, vault, manifest, name)
    r.info("login", _login(config_dir))
    check_identity(r, account_identity(vault, name, config_dir), personal_identity())
    return 1 if r.failed else 0


@dataclasses.dataclass(frozen=True)
class Identity:
    """The git identity a session would push with. `repo` is where `email`
    and `helper` were read (None: the global config)."""

    email: str | None
    helper: str | None
    gh_login: str | None
    repo: str | None = None


def _git_value(folder: Path, *args: str, env: dict[str, str] | None = None) -> str | None:
    try:
        result = run_git(folder, "config", *args, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return (result.stdout.strip() or None) if result.returncode == 0 else None


_GH_LOGIN = re.compile(r"Logged in to \S+ (?:account|as) ([A-Za-z0-9-]+)")


def gh_active_login(status: str) -> str | None:
    """The active login in `gh auth status` output: the one followed by
    `Active account: true`, or the only one when gh lists no active flag."""
    logins: list[str] = []
    for line in status.splitlines():
        found = _GH_LOGIN.search(line)
        if found:
            logins.append(found.group(1))
        elif "Active account: true" in line and logins:
            return logins[-1]
    return logins[0] if logins and "Active account:" not in status else None


def _gh_login(env: dict[str, str]) -> str | None:
    gh = shutil.which("gh", path=env.get("PATH"))
    if gh is None:
        return None
    try:
        result = subprocess.run([gh, "auth", "status"], capture_output=True, text=True, encoding="utf-8",
                                errors="replace", env=env, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return gh_active_login(result.stdout + result.stderr)


def _settings_env(config_dir: Path) -> dict[str, str]:
    try:
        data = json.loads((config_dir / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    env = data.get("env") if isinstance(data, dict) else None
    return {str(k): str(v) for k, v in env.items()} if isinstance(env, dict) else {}


def account_identity(vault: Path, name: str, config_dir: Path) -> Identity:
    """What a session under `config_dir` would push with: user.email and the
    credential helper in the first repo under projects_root the account may
    write, and `gh auth status` with that config's env."""
    from erudition import denyrules

    lock = access.load_lock(vault)
    repo = None
    if isinstance(lock, access.AccessTable):
        root = lock.projects_root(access.host_key())
        spec = lock.accounts.get(name)
        hints, notes = denyrules.live_hints(vault)
        for folder in denyrules.repo_folders(root):
            assert root is not None
            zone = access.repo_zone(lock, folder, denyrules.origin_of(folder), root, automation_projects=hints,
                                    vault=vault, projects_notes=notes)
            if zone not in (None, access.PERSONAL) and spec is not None and spec.allows(zone, "write"):
                repo = folder
                break
    env = {**os.environ, **_settings_env(config_dir), "CLAUDE_CONFIG_DIR": str(config_dir)}
    where = repo or Path.home()
    scope_args = () if repo else ("--global",)
    email = env.get("GIT_AUTHOR_EMAIL") or _git_value(where, *scope_args, "user.email", env=env)
    return Identity(email, _git_value(where, *scope_args, "credential.helper", env=env), _gh_login(env),
                    repo.name if repo else None)


def personal_identity() -> Identity:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    home = Path.home()
    email = env.get("GIT_AUTHOR_EMAIL") or _git_value(home, "--global", "user.email", env=env)
    return Identity(email, _git_value(home, "--global", "credential.helper", env=env), _gh_login(env))


def check_identity(r: Report, work: Identity, personal: Identity) -> None:
    """Show the account's git identity; warn when it is the personal one.
    Changes nothing."""
    where = f"in {work.repo}" if work.repo else "global; no granted repo here"
    r.info("git_email", f"{work.email or 'not set'} ({where})")
    r.info("credential_helper", work.helper or "not set")
    r.info("gh_login", work.gh_login or "not logged in (or gh not found)")
    if work.email and personal.email and work.email.casefold() == personal.email.casefold():
        r.warn("identity", f"git email {work.email} is the personal one", subject="email")
    if work.gh_login and personal.gh_login and work.gh_login.casefold() == personal.gh_login.casefold():
        r.warn("identity", f"gh login {work.gh_login} is the personal one", subject="gh")


def check_scope_claude_md(r: Report, vault: Path, manifest: Manifest, scope: Scope, config_dir: Path, fix: str) -> None:
    rel = scope.spec.claude_md
    if not rel:
        r.ok("claude_md", "the scope sets no claude_md")
        return
    template = bootstrap._read(vault / rel)
    if template is None:
        r.fail("claude_md", f"{rel} is not in the vault", "add it or fix claude_md in [scopes]")
        return
    current = bootstrap._read(config_dir / "CLAUDE.md")
    if current == bootstrap.scope_claude_md(vault, scope, template, bootstrap.scope_projects_root(vault, manifest)):
        r.ok("claude_md", f"matches {rel}")
    elif current is None:
        r.fail("claude_md", f"{config_dir / 'CLAUDE.md'} is missing", fix)
    else:
        r.fail("claude_md", f"{config_dir / 'CLAUDE.md'} differs from the render of {rel}", fix)


def check_scope_skills(r: Report, vault: Path, manifest: Manifest, scope: Scope, config_dir: Path, fix: str) -> None:
    rel = manifest.bootstrap.skills_dir
    if not scope.spec.skills:
        r.ok("skills", "none listed")
        return
    if not rel:
        r.fail("skills", "the manifest has no [bootstrap] skills_dir", "add it")
        return
    missing = [
        name for name in scope.spec.skills
        if not bootstrap._points_at(config_dir / "skills" / name, vault / rel / name)
    ]
    if missing:
        r.fail("skills", "not linked: " + ", ".join(missing), fix)
    else:
        r.ok("skills", f"{len(scope.spec.skills)} linked to the vault")


def _scope_settings(r: Report, config_dir: Path, fix: str) -> dict | None:
    path = config_dir / "settings.json"
    text = bootstrap._read(path)
    if text is None:
        r.fail("settings", f"{path} is missing", fix)
        return None
    try:
        data = json.loads(text)
    except ValueError as exc:
        r.fail("settings", f"{path} isn't valid JSON ({exc})", "fix it by hand")
        return None
    return data if isinstance(data, dict) else {}


def check_scope_hooks(r: Report, settings: dict, name: str, fix: str) -> None:
    unscoped = bootstrap.unscoped_hook_commands(settings.get("hooks", {}), name)
    if unscoped:
        r.fail("hooks", "runs without --scope (personal mode): " + ", ".join(unscoped), fix)
    elif bootstrap.settings_include({"hooks": settings.get("hooks", {})}, {"hooks": bootstrap.scope_hooks(name)}):
        r.ok("hooks", f"carry --scope {name}")
    else:
        r.fail("hooks", f"settings.json lacks the --scope {name} hooks", fix)


VAULT_PROJECT_SETTINGS = (".claude/settings.json", ".claude/settings.local.json")


def check_vault_project_hooks(r: Report, vault: Path, name: str) -> None:
    """The vault's own project settings load in every session opened in the
    vault, a scope's included, beside the account's user hooks. Their
    `erudition hook` commands without `--scope <name>` (git-guard aside: it
    reads nothing) skip in that account only because the hook checks
    CLAUDE_CONFIG_DIR; this surfaces them."""
    found: list[str] = []
    for rel in VAULT_PROJECT_SETTINGS:
        text = bootstrap._read(vault / rel)
        try:
            data = json.loads(text) if text else {}
        except ValueError:
            r.warn("vault_hooks", f"{rel} isn't valid JSON; can't check it", subject=rel)
            continue
        hooks = data.get("hooks", {}) if isinstance(data, dict) else {}
        commands = [c for c in bootstrap.unscoped_hook_commands(hooks, name) if "git-guard" not in c]
        if commands:
            found.append(f"{rel} runs {', '.join(commands)}")
    if found:
        r.warn("vault_hooks", "; ".join(found) + f" without --scope {name}: a {name} session opened in the vault "
               "loads them, and they skip there only because they check CLAUDE_CONFIG_DIR (open work sessions "
               "outside the vault)")
    else:
        r.ok("vault_hooks", "no unscoped erudition hooks in the vault's project settings")


def check_scope_deny(r: Report, settings: dict, vault: Path, name: str, fix: str) -> None:
    """Every rule `denyrules` would write from the approved lock is in the
    account's settings."""
    from erudition import denyrules

    deny = ((settings.get("permissions") or {}).get("deny")) or []
    lock = access.load_lock(vault)
    if not isinstance(lock, access.AccessTable):
        r.fail("deny", f"{access.LOCK_PATH} is {lock.kind}", "run `erudition access approve` as the personal account")
        return
    host = access.host_key()
    if lock.projects_root(host) is None:
        r.warn("deny", f"the approved lock has no projects_root for {host}: no repo is denied and {name} can't "
                       f"commit or push here; add [hosts.{host}] projects_root and run `erudition access approve`")
    wanted = denyrules.deny_rules(lock, name, vault, host)
    missing = [rule for rule in wanted if rule not in deny]
    if missing:
        r.fail("deny", "missing " + ", ".join(missing), fix)
    else:
        r.ok("deny", f"{len(wanted)} rule(s) match the approved lock")


def _login(config_dir: Path) -> str:
    claude = shutil.which("claude")
    if claude is None:
        return "claude not found"
    try:
        result = subprocess.run(
            [claude, "auth", "status"], capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=bootstrap.claude_env(None, config_dir), timeout=60,
        )
        data = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        data = None
    if data is None:
        return "unknown (claude auth status failed)"
    if not isinstance(data, dict) or not data.get("loggedIn"):
        return "not logged in"
    return f"logged in to {data.get('orgName') or 'an unnamed org'}"


def _fields(text: str) -> dict[str, str]:
    """`  Key: value` lines of `claude mcp get`, keys lowercased."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition(":")
        if sep and line.startswith(" "):
            out.setdefault(key.strip().lower(), value.strip())
    return out


def _same_path(a: str | Path, b: str | Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))




def _find_vault(arg: str | None, home: Path, home_given: bool = False) -> Path | None:
    """--vault; else the current folder if it is a vault (manifest or
    .obsidian/), else the user config's vault_path. With --home, that home's
    user config comes before the current folder: checking another home means
    checking its vault."""
    if arg:
        return Path(arg).resolve()
    in_vault = bootstrap.not_a_vault(Path.cwd(), bootstrap.configured_manifest_path(home)) is None
    here = Path.cwd().resolve() if in_vault else None
    if here is not None and not home_given:
        return here
    try:
        data = tomllib.loads((home / ".config" / "erudition" / "erudition.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return here
    return Path(data["vault_path"]).expanduser() if data.get("vault_path") else here


def check_personal(r: Report, vault: Path, manifest: Manifest) -> None:
    check_commands(r, manifest)
    check_summarizer(r, manifest)
    check_version(r, manifest)
    check_user_config(r, vault)
    check_host(r, manifest)
    check_mcp(r, manifest)
    check_claude_md(r, vault, manifest)
    check_skills(r, vault, manifest)
    check_required_skills(r, manifest)
    check_settings(r, vault, manifest)
    check_untracked(r, vault, manifest)
    check_access(r, vault, manifest)


def document(r: Report, scope: str | None, vault: Path | None) -> dict:
    """The schema-1 document of a finished run."""
    return {
        "schema": SCHEMA,
        "erudition": erudition.__version__,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "host": host_key(),
        "scope": scope,
        "vault": str(vault.absolute()) if vault is not None else None,
        "checks": [dataclasses.asdict(record) for record in r.records],
        "failed": r.failed,
    }


def _dumps(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


CACHE_DIR = "doctor"
_ACCOUNT_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def cache_path(vault: Path, account: str) -> Path:
    return vault / workdir.NAME / CACHE_DIR / host_key() / f"{account}.json"


def cache_account(vault: Path, scope: str | None) -> str | None:
    """The account a run's result is cached under: `personal`, or the
    `--scope` name when it is a well-formed account of the approved lock.
    None (no cache) when this process isn't the personal account."""
    if access.current_account(vault).kind != "personal":
        return None
    if scope is None:
        return access.PERSONAL
    if not _ACCOUNT_NAME.fullmatch(scope) or scope == access.PERSONAL:
        return None
    lock = access.load_lock(vault)
    return scope if isinstance(lock, access.AccessTable) and scope in lock.accounts else None


def write_cache(vault: Path, account: str, doc: dict) -> Path:
    """Replace the account's cached result in one rename; `.erudition/`
    gets its `.gitignore` first, so git sync never commits it."""
    path = cache_path(vault, account)
    workdir.ensure(vault / workdir.NAME)
    workdir.ensure(path.parent)
    write_atomic(vault, path, _dumps(doc))
    return path


CACHE_TIME = "%Y-%m-%dT%H:%M:%SZ"


def read_cached(vault: Path, host: str, account: str) -> dict | Literal["missing", "unreadable"]:
    """The account's cached result on `host`: the parsed document, `missing`
    when there is no file, or `unreadable` when it isn't a schema-1 document
    whose every check has a known ID and status, so a reader can print its
    values."""
    if not _ACCOUNT_NAME.fullmatch(account) or Path(host).name != host or host in ("", ".", ".."):
        return "unreadable"
    path = vault / workdir.NAME / CACHE_DIR / host / f"{account}.json"
    if not path.is_file():
        return "missing"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        dt.datetime.strptime(doc["generated_at"], CACHE_TIME)
        valid = (
            doc["schema"] == SCHEMA
            and type(doc["schema"]) is int
            and isinstance(doc["failed"], bool)
            and isinstance(doc["checks"], list)
            and all(
                isinstance(c, dict)
                and isinstance(c["id"], str) and c["id"] in CHECK_IDS
                and isinstance(c["status"], str) and c["status"] in MARKS
                for c in doc["checks"]
            )
        )
    except (OSError, ValueError, KeyError, TypeError):
        return "unreadable"
    return doc if valid else "unreadable"


def _check(r: Report, vault: Path | None, home: Path, scope: str | None) -> bool:
    """Record every check. False when the run stopped before checking this
    machine against a vault: no vault, a bad one, or the scope-shell refusal."""
    if vault is None:
        r.fail("vault", "no vault found", f"pass --vault <path>, or run {BOOTSTRAP}")
        return False
    why = bootstrap.not_a_vault(vault, bootstrap.configured_manifest_path(home))
    if why:
        r.fail("vault", why, f"run {BOOTSTRAP} --vault <your vault> (it rewrites the user config's vault_path)")
        return False
    try:
        manifest = load_manifest(vault)
    except ManifestError as exc:
        r.fail("vault", str(exc), f"fix {DEFAULT_MANIFEST_PATH}")
        return False
    r.say(f"Vault: {vault}")
    if scope:
        run_scope(r, vault, manifest, scope)
        return True
    in_scope = bootstrap.shell_scope(manifest, home, r.home_overridden)
    if in_scope:
        r.refuse(bootstrap.scope_refusal(in_scope),
                 "run erudition doctor from the personal account (a shell without CLAUDE_CONFIG_DIR)")
        return False
    check_personal(r, vault, manifest)
    return True


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="erudition doctor")
    parser.add_argument("--vault", help="the vault to check against (default: the current folder, else the user config's)")
    parser.add_argument("--home", help="check this folder instead of the home folder")
    parser.add_argument("--scope", help="check this scope's Claude config folder instead of the personal setup")
    parser.add_argument("--json", action="store_true", help="print the result as one JSON document (schema 1)")
    args = parser.parse_args(argv)

    home = Path(args.home).resolve() if args.home else Path.home()
    r = Report(home, bool(args.home), echo=not args.json)
    vault = _find_vault(args.vault, home, bool(args.home))
    checked = _check(r, vault, home, args.scope)
    doc = document(r, args.scope, vault)
    if args.json:
        print(_dumps(doc), end="")
    if checked and vault is not None and not args.home:
        _cache(vault, args.scope, doc)
    return 1 if r.failed else 0


def _cache(vault: Path, scope: str | None, doc: dict) -> None:
    account = cache_account(vault, scope)
    if account is None:
        return
    try:
        write_cache(vault, account, doc)
    except OSError as exc:
        print(f"erudition doctor: couldn't cache the result in {cache_path(vault, account)} ({exc})", file=sys.stderr)
