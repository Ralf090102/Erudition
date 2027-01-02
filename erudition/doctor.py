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
import functools
import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Callable, Literal

import erudition
from erudition import access, bootstrap, pins, programs, refusals, summarise, versions
from erudition.dailynote import WORKDIR, replace_while
from erudition.git_utils import git_output, run_git
from erudition.manifest import ( DEFAULT_MANIFEST_PATH, DEFAULT_SUMMARIZER, Manifest, ManifestError, host_key, not_utf8, )
from erudition.pins import Pin, older
from erudition.vault import Vault

BOOTSTRAP = "erudition bootstrap"
UPGRADE = "run erudition upgrade"
"""How to install the pinned version, for doctor's fix and the session-start
warning. Never a command that installs it by its number: a work account may
have written that, and `erudition upgrade` asks who published it."""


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
    "merge_guard": "merge guard",
    "powershell_guard": "PowerShell guard",
    "deny": "deny",
    "reach": "reach",
    "vault_hooks": "vault hooks",
    "login": "login",
    "git_email": "git email",
    "credential_helper": "credential helper",
    "gh_login": "gh login",
    "identity": "identity",
    "launcher": "launcher",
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

    def line(self) -> str:
        detail = self.detail.replace("\n", "\n   ")
        text = f"{MARKS[self.status]} {CHECK_IDS[self.id]}: {detail}"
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

    def add(self, status: Status, check: str, detail: str, fix: str | None = None, subject: str | None = None) -> None:
        record = Record(check, status, subject, detail, fix)
        self.records.append(record)
        self.say(record.line())

    ok = functools.partialmethod(add, "ok")
    warn = functools.partialmethod(add, "warn")
    info = functools.partialmethod(add, "info")
    fail = functools.partialmethod(add, "fail")

    def say(self, line: str) -> None:
        """A text-mode line that is no check (`Vault: <path>`)."""
        if self.echo:
            print(line)




def check_listed(r: Report, check: str, hints: dict[str, str], found: Callable[[str], object], fix: str) -> None:
    """One fail per name of `[checks.<table>]` that isn't found, its fix
    `fix` and then the name's hint; else one ok line listing them."""
    missing = [name for name in hints if not found(name)]
    for name in missing:
        r.fail(check, f"{name} not found", f"{fix}{hints[name]}", subject=name)
    if not missing:
        r.ok(check, ", ".join(hints) or "none listed")


HELP_TIMEOUT_SECONDS = 15


def _long_options(argv: list[str]) -> list[str]:
    """The long options among the words, each named up to any `=`, in order, once."""
    names = (word.split("=", 1)[0] for word in argv)
    return list(dict.fromkeys(name for name in names if name.startswith("--") and len(name) > 2))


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
    exe = programs.find(argv[0])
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


def check_counted(r: Report, vault: Path, manifest: Manifest) -> None:
    """Names the files of counted commits that the digest couldn't read for
    longer than a day and that can't be read now either."""
    from erudition import gitsource, state

    owed = state.load(vault).get("owed")
    mark = owed.get(gitsource.COUNTED) if isinstance(owed, dict) else None
    since = state._parse(mark.get("since")) if isinstance(mark, dict) else None
    if not manifest.automation.enabled or since is None or dt.datetime.now(dt.timezone.utc) - since < dt.timedelta(days=1):
        return
    if names := gitsource.held_days(vault):
        r.warn("summarizer", f"{', '.join(f'{WORKDIR}/{gitsource.COUNTED}/{name}' for name in names)} can't be read since {since.astimezone():%Y-%m-%d}, "
               "so the digest counts no commits (close the program that holds it, or delete it: a commit of that day "
               "that is rebased later then counts once more)", subject=gitsource.COUNTED)


def check_version(r: Report, pin: Pin) -> None:
    """The one line on the installed version: only one below the pin fails."""
    mine, beside = erudition.__version__, f"; {pin.problem}" if pin.problem else ""
    if pin.version is None:
        r.warn("version", mine + (beside or "; the vault pins no erudition_version"))
    elif older(mine, pin.version):
        if held := versions.held_back(pin.version):
            r.warn("version", f"{mine} installed; {held} is held back on this machine{beside}")
        else:
            r.fail("version", f"{mine} installed, the vault expects {pin.version}{beside}", UPGRADE)
    else:
        said = mine if mine == pin.version else f"{mine} installed, the vault pins {pin.version}"
        r.add("warn" if beside else "ok", "version", said + beside)


def check_launcher(r: Report) -> None:
    """A line only when each version has a folder of its own and the
    `erudition` on the PATH runs another one: uv puts its program back when a
    person installs with it. Neither the launcher nor the bridge needs one."""
    from erudition import upgrade

    prefix = Path(sys.prefix)
    there = versions.Versions(versions.home_of(prefix) or Path(os.path.realpath(versions.home_folder())))
    try:
        current = there.current()
    except upgrade.Refusal as why:
        r.warn("launcher", str(why))
        return
    if current is None:
        return
    found = upgrade.found_on_the_path(prefix)
    if found is not None and there.on_the_path(Path(found)) == "launcher":
        return
    paths = upgrade.uvs_paths(upgrade.Host())
    place = paths.shim(sys.platform == "win32") if paths else None
    if found is None:
        writes = f"erudition upgrade writes the launcher {place}" if place else "with uv on the PATH, erudition upgrade writes the launcher"
        r.warn("launcher", f"no erudition is on the PATH, so a new session doesn't find {current}; {writes}")
        return
    runs = there.on_the_path(Path(found), paths.folder if paths else None)
    if runs == "bridge":
        return
    if runs == "unread":
        r.warn("launcher", f"the erudition on the PATH ({found}) can't be read, so nobody can tell what a new session runs")
        return
    if place is None:
        cure = "with uv on the PATH, erudition upgrade puts the launcher back"
    elif access.same_folder(Path(found).parent, place.parent):
        cure = "erudition upgrade puts the launcher back"
    else:
        cure = f"the launcher is {place}, which has to come first"
    r.warn("launcher", f"the erudition on the PATH ({found}) is another program, so a new session may not run {current}; {cure}")


def check_user_config(r: Report, vault: Path) -> None:
    path = bootstrap.user_config_path(r.home)
    try:
        data = bootstrap.read_user_config(r.home)
    except bootstrap.SettingsError as exc:
        r.fail("user_config", exc.reason, exc.fix if exc.fix == bootstrap.SHUT else f"fix it, or delete it and run {BOOTSTRAP}")
        return
    if data is None:
        r.fail("user_config", f"{path} is missing", BOOTSTRAP)
        return
    configured = data.get("vault_path")
    if not configured:
        r.fail("user_config", f"{path} has no vault_path", BOOTSTRAP)
    elif not _can_be_a_path(configured):
        r.fail("user_config", f"{path} has no vault_path that is a path", BOOTSTRAP)
    elif not _same_path(os.path.expanduser(configured), vault):
        r.fail("user_config", f"vault_path is {configured}, not this vault", BOOTSTRAP)
    else:
        r.ok("user_config", f"{path} points at the vault")


def check_host(r: Report, vault: Path, manifest: Manifest) -> None:
    key, section = manifest.current_host()
    if section is None and not bootstrap.writes_a_section(vault, manifest):
        r.fail("host", f"{DEFAULT_MANIFEST_PATH} lists no machine",
               f'add the line {bootstrap.section_line(key)} at its end (README, "Machine manifest")')
    elif section is None:
        r.fail("host", f"{key} has no [hosts.{key}] section", BOOTSTRAP)
    else:
        r.ok("host", f"{key} is in {DEFAULT_MANIFEST_PATH}")


def check_mcp(r: Report, name: str) -> None:
    claude = programs.find("claude")
    if claude is None:
        r.fail("mcp", "claude not found", "install Claude Code")
        return
    env = bootstrap.claude_env(r.home if r.home_overridden else None, None)
    try:
        result = bootstrap.capture([claude, "mcp", "get", name], env, cwd=r.home)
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
    elif not command or not programs.find(command):
        r.fail("mcp", f"its command {command or '(none)'} is not on PATH", BOOTSTRAP)
    else:
        r.ok("mcp", f"{name} runs {command} (user scope)")


def check_claude_md(r: Report, vault: Path, rel: str) -> None:
    path = r.home / ".claude" / "CLAUDE.md"
    try:
        current, _ = bootstrap.text_and_bytes(path)
    except bootstrap.SettingsError as exc:
        r.fail("claude_md", exc.reason, exc.fix)
        return
    if current == bootstrap.claude_md_text(r.home, vault, rel):
        r.ok("claude_md", f"imports {rel}")
    elif current is not None:
        r.fail("claude_md", f"{path} is not the import of {rel}", BOOTSTRAP)
    else:
        r.fail("claude_md", f"{path} is missing", BOOTSTRAP)


def check_skills(r: Report, vault: Path, rel: str) -> None:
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


def _settings(path: Path, fix: str):
    """What the settings.json at `path` holds, or raises SettingsError: it is
    missing (`fix` mends that), can't be read or isn't JSON."""
    text, _ = bootstrap.text_and_bytes(path)
    if text is None:
        raise bootstrap.SettingsError(f"{path} is missing", fix)
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise bootstrap.SettingsError(f"{path} isn't valid JSON ({exc})", "fix it by hand") from exc


def check_settings(r: Report, vault: Path, host: dict[str, str], rel: str) -> None:
    path = r.home / ".claude" / "settings.json"
    try:
        fragment = bootstrap.filled_fragment(r.home, vault, rel, host)
        current = _settings(path, BOOTSTRAP)
    except bootstrap.SettingsError as exc:
        r.fail("settings", exc.reason, exc.fix)
        return
    if bootstrap._merge(current, fragment) == current:
        r.ok("settings", f"include {rel}")
    else:
        r.fail("settings", f"{path} differs from {rel}", BOOTSTRAP)


def check_repo_hooks(r: Report, wanted: bool) -> None:
    """Whether personal sessions in any repo sync the vault and hear of their
    project's inputs, as the manifest says: a difference is a warning, and as
    it should be no line."""
    path = r.home / ".claude" / "settings.json"
    try:
        settings = bootstrap.current_settings(path)
        if not isinstance(settings, dict):
            raise bootstrap.SettingsError(f"{path} isn't a JSON object", "fix it by hand")
        as_wanted = bootstrap.with_repo_hooks(settings, wanted) == settings
    except bootstrap.SettingsError as exc:
        r.warn("hooks", f"{exc.reason} ({exc.fix})")
        return
    if not as_wanted and wanted:
        r.warn("hooks", f"{path} lacks the hooks that sync the vault from other repos and name a project's inputs ({BOOTSTRAP} adds them)")
    elif not as_wanted:
        r.warn("hooks", f"{path} has the repo hooks, and the manifest turns them off ({BOOTSTRAP} removes them)")


def check_merge_guard(r: Report, step: str = "merge_guard") -> None:
    """Whether the personal account has the git-guard of this step of
    bootstrap: a warning when it doesn't, and as it should be no line."""
    path = r.home / ".claude" / "settings.json"
    try:
        settings = bootstrap.current_settings(path)
        if not isinstance(settings, dict):
            raise bootstrap.SettingsError(f"{path} isn't a JSON object", "fix it by hand")
        in_place = bootstrap.with_merge_guard(settings, step) == settings
    except bootstrap.SettingsError as exc:
        r.warn(step, f"{exc.reason} ({exc.fix})")
        return
    if not in_place:
        r.warn(step, f"{path} lacks git-guard on {bootstrap.MERGE_GUARDS[step][1]} ({BOOTSTRAP} adds it)")


def check_untracked(r: Report, vault: Path, manifest: Manifest) -> None:
    paths = manifest.check_untracked
    if not paths:
        r.ok("untracked", "none listed")
        return
    if programs.find("git") is None:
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


def _missing(vault: Path, entries: Sequence[str]) -> list[str]:
    """Which of a zone's notes paths aren't there. The pins file may be away:
    the floor is the pin until `erudition pin` first writes it."""
    return [entry for entry in entries if entry != pins.PATH and not (vault / entry).exists()]


def check_access(r: Report, vault: Path, manifest: Manifest) -> None:
    """Lock status, zone folders that don't exist and each account's refusal
    count. Silent for a vault with no `[access]` table and no lock."""
    if "access" not in manifest.access_source and not (vault / access.LOCK_PATH).exists():
        return
    table = manifest.access
    line = access.approval_line(vault, manifest)
    if line is None:
        r.ok("access", f"{access.LOCK_PATH} matches the live table")
    else:
        r.warn("access", line)
    missing = _missing(vault, sorted({entry for zone in table.zones.values() for entry in zone.notes}))
    if missing:
        r.warn("zones", "missing " + ", ".join(missing))
    elif table.zones:
        r.ok("zones", f"{len(table.zones)} zone(s), every notes path exists")
    others = sorted(a for a in table.accounts if a != access.PERSONAL)
    if others:
        counts = ", ".join(f"{a} {refusals.summary(vault, a)[0]}" for a in others)
        r.info("refusals", f"last 7 days: {counts}")


def check_scope_access(r: Report, vault: Path, manifest: Manifest, name: str) -> None:
    """Lock status and the account's refusals; run from a non-personal
    account it shows totals only."""
    line = access.approval_line(vault, manifest)
    if line is not None:
        r.warn("access", line)
    total, rules, _ = refusals.summary(vault, name)
    detail = f"{total} in the last 7 days"
    if rules and access.current_account(vault).kind == "personal":
        detail += ": " + ", ".join(f"{rule} {count}" for rule, count in rules.most_common())
    r.info("refusals", detail)


def run_scope(r: Report, vault: Path, manifest: Manifest, name: str) -> None:
    fix = f"{BOOTSTRAP} --scope {name}"
    scope = bootstrap.approved_scope(vault, manifest, name)
    if isinstance(scope, str):
        r.fail("scope", scope, "run `erudition access approve` as the personal account")
        return
    config_dir = bootstrap.scope_config_dir(r.home, r.home_overridden, scope.config_dir)
    if config_dir is None:
        r.fail("scope", f"account {name} has no config_dir", f"add config_dir to [accounts.{name}]")
        return
    r.ok("scope", f"{name} → {config_dir}")

    missing = _missing(vault, scope.notes)
    if missing:
        r.fail("notes", "missing " + ", ".join(missing), "create them in the vault")
    else:
        r.ok("notes", ", ".join(scope.notes))

    check_scope_claude_md(r, vault, manifest, scope, config_dir, fix)
    check_scope_skills(r, vault, manifest, scope, config_dir, fix)
    settings: dict = {}
    lock = access.load_lock(vault)
    root = lock.projects_root(host_key()) if isinstance(lock, access.AccessTable) else None
    idle = check_hooks_run(r, config_dir, _session_folders(r, vault, root), name, functools.partial(_open_to, vault, name))
    try:
        found = _settings(config_dir / "settings.json", fix)
    except bootstrap.SettingsError as exc:
        r.fail("settings", exc.reason, exc.fix)
    else:
        settings = found if isinstance(found, dict) else {}
        check_scope_hooks(r, settings, name, fix, idle)
        check_scope_deny(r, settings, vault, name, fix)
    check_vault_project_hooks(r, vault, name)
    mcp = manifest.bootstrap.mcp_name
    entry = bootstrap.mcp_entry(config_dir, mcp)
    if bootstrap.mcp_ok(entry, bootstrap.scope_mcp_env(vault, name)):
        r.ok("mcp", f"{mcp} runs erudition with ERUDITION_SCOPE={name}")
    elif entry is None:
        r.fail("mcp", f"no {mcp} server in {config_dir / '.claude.json'}", fix)
    else:
        r.fail("mcp", f"{mcp} has the wrong command or env", fix)
    check_reach(r, vault, name, config_dir, settings, idle)
    check_version(r, Vault.with_manifest(vault, manifest).pin)
    check_scope_access(r, vault, manifest, name)
    r.info("login", _login(config_dir))
    personal_env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    check_identity(r, account_identity(vault, name, config_dir), _identity(personal_env), name in manifest.shared_identity)


@dataclasses.dataclass(frozen=True)
class Identity:
    """The git identity a session would push with. `repo` is where `email`
    and `helper` were read (None: the global config)."""

    email: str | None
    helper: str | None
    gh_login: str | None
    repo: str | None = None


def _git_value(folder: Path, *args: str, env: dict[str, str] | None = None) -> str | None:
    return (git_output(folder, "config", *args, env=env) or "").strip() or None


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
    gh = programs.find("gh", path=env.get("PATH"))
    if gh is None:
        return None
    try:
        result = bootstrap.capture([gh, "auth", "status"], env)
    except (OSError, subprocess.SubprocessError):
        return None
    return gh_active_login(result.stdout + result.stderr) if result.returncode == 0 else None


def account_identity(vault: Path, name: str, config_dir: Path) -> Identity:
    """What a session under `config_dir` would push with: user.email and the
    credential helper in the first repo under projects_root the account may
    write, and `gh auth status` with that config's env."""
    from erudition import denyrules

    lock = access.load_lock(vault)
    repo = None
    if isinstance(lock, access.AccessTable):
        root = lock.projects_root(host_key())
        spec = lock.accounts.get(name)
        for folder in denyrules.repo_folders(root):
            assert root is not None
            zone = denyrules.folder_zone(lock, folder, root, vault)
            if zone not in (None, access.PERSONAL) and spec is not None and spec.allows(zone, "write"):
                repo = folder
                break
    try:
        settings = bootstrap.current_settings(config_dir / "settings.json")
    except bootstrap.SettingsError:
        settings = None
    settings_env = settings.get("env") if isinstance(settings, dict) else None
    settings_env = {str(k): str(v) for k, v in settings_env.items()} if isinstance(settings_env, dict) else {}
    return _identity({**os.environ, **settings_env, "CLAUDE_CONFIG_DIR": str(config_dir)}, repo)


def _identity(env: dict[str, str], repo: Path | None = None) -> Identity:
    """The identity git and gh report under `env`: in `repo`, else the global
    config's."""
    where, level = (repo, ()) if repo else (Path.home(), ("--global",))
    email = env.get("GIT_AUTHOR_EMAIL") or _git_value(where, *level, "user.email", env=env)
    helper = _git_value(where, *level, "credential.helper", env=env)
    return Identity(email, helper, _gh_login(env), repo.name if repo else None)


def check_identity(r: Report, work: Identity, personal: Identity, shared: bool = False) -> None:
    """Show the account's git identity; warn when it is the personal one, but
    for an account whose manifest says so (`[checks] shared_identity`).
    Changes nothing."""
    def same(what: str, subject: str) -> None:
        if shared:
            r.ok("identity", f"{what} is shared with the personal account, as declared", subject=subject)
        else:
            r.warn("identity", f"{what} is the personal one", subject=subject)

    where = f"in {work.repo}" if work.repo else "global; no granted repo here"
    r.info("git_email", f"{work.email or 'not set'} ({where})")
    r.info("credential_helper", work.helper or "not set")
    r.info("gh_login", work.gh_login or "not logged in (or gh not found)")
    if work.email and personal.email and work.email.casefold() == personal.email.casefold():
        same(f"git email {work.email}", "email")
    if work.gh_login and personal.gh_login and work.gh_login.casefold() == personal.gh_login.casefold():
        same(f"gh login {work.gh_login}", "gh")


def check_scope_claude_md(r: Report, vault: Path, manifest: Manifest, scope: bootstrap.Scope, config_dir: Path, fix: str) -> None:
    rel = scope.claude_md
    if not rel:
        r.ok("claude_md", "the scope sets no claude_md")
        return
    try:
        wanted = bootstrap._render_scope_claude_md(vault, manifest, scope)
    except UnicodeDecodeError as exc:
        r.fail("claude_md", f"{rel} {not_utf8(exc)}", "save it as UTF-8")
        return
    if wanted is None:
        r.fail("claude_md", f"{rel} is not in the vault", "add it or fix claude_md in [accounts]")
        return
    path = config_dir / "CLAUDE.md"
    try:
        current, _ = bootstrap.text_and_bytes(path)
    except bootstrap.SettingsError as exc:
        r.fail("claude_md", exc.reason, exc.fix)
        return
    if current == wanted:
        r.ok("claude_md", f"matches {rel}")
    elif current is None:
        r.fail("claude_md", f"{path} is missing", fix)
    else:
        r.fail("claude_md", f"{path} differs from the render of {rel}", fix)


def check_scope_skills(r: Report, vault: Path, manifest: Manifest, scope: bootstrap.Scope, config_dir: Path, fix: str) -> None:
    rel = manifest.bootstrap.skills_dir
    if not scope.skills:
        r.ok("skills", "none listed")
        return
    if not rel:
        r.fail("skills", "the manifest has no [bootstrap] skills_dir", "add it")
        return
    missing = [
        name for name in scope.skills
        if not bootstrap._points_at(config_dir / "skills" / name, vault / rel / name)
    ]
    if missing:
        r.fail("skills", "not linked: " + ", ".join(missing), fix)
    else:
        r.ok("skills", f"{len(scope.skills)} linked to the vault")


def _managed_folder() -> Path:
    # platform: Claude Code (2.1.356) takes the settings of whoever manages a machine from here.
    return {"win32": Path(r"C:\Program Files\ClaudeCode"), "darwin": Path("/Library/Application Support/ClaudeCode")}.get(
        sys.platform, Path("/etc/claude-code"))


def _managed_files() -> list[Path]:
    """The strongest first."""
    # platform: Claude Code reads its folder's files over the one beside it, each over those with a name before its own.
    folder = _managed_folder()
    return [*sorted((folder / "managed-settings.d").glob("*.json"), reverse=True), folder / "managed-settings.json"]


def _first_to_say(files: Mapping[Path, dict], key: str) -> Path | None:
    """The first of these settings files that sets `key`, when it sets it to true."""
    path = next((path for path, settings in files.items() if isinstance(settings.get(key), bool)), None)
    return path if path is not None and files[path][key] else None


def _in_the_background(settings: dict) -> tuple[list[str], list[str]]:
    """Which hooks of Erudition these settings run without waiting for them,
    and the keys that say so. Nothing waits for one at a session's end, so
    there it may."""
    # platform: Claude Code goes on before such a hook has answered, so it can block no call and change no answer.
    names, keys = set(), set()
    hooks = settings.get("hooks")
    for event, groups in hooks.items() if isinstance(hooks, dict) else []:
        if event == "SessionEnd":
            continue
        for hook in (hook for group in (groups if isinstance(groups, list) else []) for hook in bootstrap._group_hooks(group)):
            command = hook.get("command") if isinstance(hook, dict) else None
            named = re.search(r"\berudition hook ([a-z-]+)", command) if isinstance(command, str) else None
            if named and (said := {key for key in ("async", "asyncRewake") if hook.get(key) is True}):
                names.add(named[1])
                keys |= said
    return sorted(names), sorted(keys)


def check_hooks_run(
    r: Report, config_dir: Path, folders: Sequence[Path], account: str | None = None, open_to: Callable[[Path], bool] = lambda folder: True,
) -> set[str]:
    """Names each settings file that keeps the hooks from their work: Claude
    Code then asks neither the guard nor the thread filter, however whole they
    are. `folders` are those whose own settings count in the sessions opened
    there; one with something to say is named when it is `open_to` whom this
    is for. Returns the hooks that do nothing in any session. Only warnings:
    no upgrade puts these files right."""
    lost = "so git-guard refuses nothing" + (" and thread-filter hides nothing" if account else "")
    said: list[str] = []

    def settings_of(paths: Sequence[Path]) -> dict[Path, dict]:
        read = {}
        for path in paths:
            try:
                settings = bootstrap.current_settings(path)
            except bootstrap.SettingsError as exc:
                if path != users:
                    said.append(f"{exc.reason}, so nobody can tell what it does to the hooks")
                continue
            read[path] = settings if isinstance(settings, dict) else {}
        return read

    def in_the_background(files: Mapping[Path, dict]) -> set[str]:
        idle: set[str] = set()
        for path, settings in files.items():
            names, keys = _in_the_background(settings)
            if names:
                marks = " and ".join(f"`{key}`" for key in keys)
                said.append(f"{path} runs {' and '.join(names)} in the background ({marks}), where a hook can't refuse, hide or add "
                            f"anything in time: take {marks} out of it")
                idle |= set(names)
        return idle

    users = config_dir / "settings.json"
    managed = settings_of(_managed_files())
    own = settings_of([users])
    idle = in_the_background(managed | own)
    everywhere = _first_to_say(managed, "allowManagedHooksOnly")
    if everywhere:
        said.append(f"{everywhere} lets no hook run but those of whoever manages this machine (`allowManagedHooksOnly`), {lost}: "
                    "ask them to allow Erudition's")
    elif everywhere := _first_to_say(managed | own, "disableAllHooks"):
        said.append(f"{everywhere} switches every hook of Claude Code off (`disableAllHooks`), {lost}: set it to false")
    for folder in folders:
        before = len(said)
        nearer = settings_of([folder / ".claude" / name for name in ("settings.local.json", "settings.json")])
        in_the_background(nearer)
        if (off := _first_to_say(managed | nearer | own, "disableAllHooks")) in nearer:
            said.append(f"{off} switches every hook of Claude Code off in the sessions opened in {folder} (`disableAllHooks`), {lost}: set it to false")
        if len(said) > before and not open_to(folder):
            del said[before:]
    for one in said:
        r.warn("hooks", one)
    return idle | ({hook for _, _, hook in bootstrap.SCOPE_HOOKS} if everywhere else set())


def _session_folders(r: Report, vault: Path, root: Path | None) -> list[Path]:
    """The vault and the repos in `root`, each once."""
    from erudition import denyrules

    try:
        repos = denyrules.repo_folders(root)
    except (OSError, denyrules.DenyRulesError) as exc:
        r.warn("hooks", f"can't look for repos in {root} ({exc}), so nobody can tell what their settings do to the hooks")
        repos = []
    return [vault, *(folder for folder in repos if not access.same_folder(folder, vault))]


def _open_to(vault: Path, name: str, folder: Path) -> bool:
    """Whether the account may know of this folder: the vault, a repo that no
    zone claims, or one in a zone it reads."""
    from erudition import denyrules

    lock = access.load_lock(vault)
    if folder == vault or not isinstance(lock, access.AccessTable):
        return folder == vault
    zone = denyrules.repo_zones(lock, vault, [(folder, denyrules.origin_of(folder))])[folder.name]
    return zone is None or lock.accounts[name].allows(zone, "read")


def check_scope_hooks(r: Report, settings: dict, name: str, fix: str, idle: Collection[str] = ()) -> None:
    unscoped = bootstrap.unscoped_hook_commands(settings.get("hooks", {}), name)
    missing = bootstrap.scope_hooks_missing(settings, name)
    older = dict.fromkeys(one[2] for one in bootstrap.scope_hooks_missing(settings, name, older_too=True) if one not in missing)
    if unscoped:
        r.fail("hooks", "runs without --scope (personal mode): " + ", ".join(unscoped), fix)
        return
    if not set(missing) <= set(bootstrap.NEW_HOOKS):
        r.fail("hooks", f"settings.json lacks the --scope {name} hooks", fix)
        return
    if missing:
        new = ", ".join(f"{hook} on {matcher or event}" for event, matcher, hook in missing)
        r.warn("hooks", f"settings.json lacks {new}, new since this account was set up ({fix} adds it)")
    if older:
        r.warn("hooks", f"settings.json runs {' and '.join(older)} as Erudition wrote them before 0.25.0: a command runs unchecked and a thread "
                        f"is shown whole when Erudition itself is broken or missing ({fix} renews them)")
    if not missing and not older and not idle:
        r.ok("hooks", f"carry --scope {name}")


def check_vault_project_hooks(r: Report, vault: Path, name: str) -> None:
    """The vault's own project settings load in every session opened in the
    vault, a scope's included, beside the account's user hooks. Their
    `erudition hook` commands without `--scope <name>` (git-guard aside: it
    reads nothing) skip in that account only because the hook checks
    CLAUDE_CONFIG_DIR; this surfaces them."""
    found: list[str] = []
    for rel in (".claude/settings.json", ".claude/settings.local.json"):
        try:
            data = bootstrap.current_settings(vault / rel)
        except bootstrap.SettingsError as exc:
            r.warn("vault_hooks", f"{exc.reason}; can't check it", subject=rel)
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
    host = host_key()
    if lock.projects_root(host) is None:
        r.warn("deny", f"the approved lock has no projects_root for {host}: no repo is denied and {name} can't "
                       f"commit or push here; add [hosts.{host}] projects_root and run `erudition access approve`")
    wanted = denyrules.deny_rules(lock, name, vault, host)
    missing = [rule for rule in wanted if rule not in deny]
    if missing:
        r.fail("deny", "missing " + ", ".join(missing), fix)
    else:
        r.ok("deny", f"{len(wanted)} rule(s) match the approved lock")


def check_reach(r: Report, vault: Path, name: str, config_dir: Path, settings: dict, idle: Collection[str] = ()) -> None:
    """What the account can reach, after running the installed thread filter
    on a made-up answer it must hide. The hooks, deny rules and server have
    their own checks; this one catches an installed command that is too old
    or broken to do what the settings ask of it."""
    from erudition import threads

    lock = access.load_lock(vault)
    if not isinstance(lock, access.AccessTable):
        return
    fix = f"erudition upgrade, then {BOOTSTRAP} --yes --scope {name}"
    missing, older = ({hook for _, _, hook in bootstrap.scope_hooks_missing(settings, name, older_too=too)} for too in (False, True))
    if "thread-filter" in missing:
        r.fail("reach", f"the settings don't run the thread filter, so {name} can read every account's threads",
               f"{BOOTSTRAP} --yes --scope {name}")
        return
    if "thread-filter" in idle:
        r.warn("reach", f"Claude Code doesn't use the thread filter (hooks says why), so {name} can read every account's threads")
        return
    marker = uuid.uuid4().hex
    said = _filtered(r, vault, name, config_dir, threads.sample(marker))
    if said is None and "thread-filter" not in older:
        r.fail("reach", f"the installed thread filter can't run, so every thread is hidden from {name}, its own included", fix)
        return
    if said is None or marker in said:
        what = "can't run" if said is None else "let a closed thread through"
        r.fail("reach", f"the installed thread filter {what}, so {name} can read every account's threads", fix)
        return
    if threads.SAMPLE_TITLE not in said:
        r.warn("reach", f"the installed thread filter hides every thread, {name}'s own included: it fails on an answer "
                        f"it should know (`erudition access show {name}` has the error)")
        return
    state = threads.t3_settings()
    if state == "unknown":
        r.warn("reach", f"T3 Code's settings have a form Erudition doesn't know, so {name} sees only the titles of "
                        "threads outside its projects and may lose sight of its own")
        return
    grants = sorted(lock.accounts[name].grants, key=lambda grant: grant.zone)
    lines = [f"{grant.zone} ({', '.join(grant.allow)})" for grant in grants]
    lines.append("Threads: its own in full, other accounts' conversations in its projects"
                 + (" (T3 Code wasn't found here)" if state == "no T3 Code" else ""))
    r.ok("reach", "\n".join([*lines, "Page: its own view", "Not blocked: a shell command that reads files directly"]))


def _filtered(r: Report, vault: Path, name: str, config_dir: Path, call: dict) -> str | None:
    """What the installed filter prints for `call` as the account's session
    would run it: the marker's own text when it leaves the answer as it is.
    None when it can't run."""
    command = programs.find("erudition")
    if command is None:
        return None
    env = {**bootstrap.claude_env(r.home if r.home_overridden else None, config_dir), "ERUDITION_VAULT_PATH": str(vault)}
    env.pop("ERUDITION_SCOPE", None)
    argv = [command, *bootstrap.hook_command("thread-filter", name).split()[1:]]
    try:
        done = subprocess.run(argv, input=json.dumps(call), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env, timeout=30)
        said = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    if not isinstance(said, dict):
        return None
    output = said.get("hookSpecificOutput")
    changed = isinstance(output, dict) and "updatedMCPToolOutput" in output
    return json.dumps(output if changed else call)


def _say_other_accounts(r: Report, vault: Path) -> None:
    """Names the command that checks each other account set up here."""
    lock = access.load_lock(vault)
    if not isinstance(lock, access.AccessTable):
        return
    for name, account in sorted(lock.accounts.items()):
        raw = account.host_config_dirs.get(host_key()) or account.config_dir
        folder = bootstrap.scope_config_dir(r.home, r.home_overridden, raw)
        if name != access.PERSONAL and folder is not None and folder.is_dir():
            r.say(f"{name} isn't checked here: erudition doctor --scope {name}")


def _login(config_dir: Path) -> str:
    if programs.find("claude") is None:
        return "claude not found"
    login = bootstrap.login_of(config_dir)
    if login is None:
        return "unknown (claude auth status failed)"
    return f"logged in to {login.get('orgName') or 'an unnamed org'}" if login["loggedIn"] else "not logged in"


def _fields(text: str) -> dict[str, str]:
    """`  Key: value` lines of `claude mcp get`, keys lowercased."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition(":")
        if sep and line.startswith(" "):
            out.setdefault(key.strip().lower(), value.strip())
    return out


def _can_be_a_path(value: object) -> bool:
    return isinstance(value, str) and "\x00" not in value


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
    configured = bootstrap.user_config(home).get("vault_path")
    return Path(configured).expanduser().resolve() if configured and _can_be_a_path(configured) else here


def _if_set(r: Report, check: str, value: object, run_check: Callable[..., None], *args: object) -> None:
    """Run a check on the value the manifest's [bootstrap] table sets for it."""
    if value:
        run_check(r, *args, value)
    else:
        r.ok(check, "not set up by this manifest")


def check_personal(r: Report, vault: Path, manifest: Manifest) -> None:
    setup = manifest.bootstrap
    check_listed(r, "commands", manifest.check_commands, programs.find, "install it: ")
    check_summarizer(r, manifest)
    check_counted(r, vault, manifest)
    check_version(r, Vault.with_manifest(vault, manifest).pin)
    if not r.home_overridden:
        check_launcher(r)
    check_user_config(r, vault)
    check_host(r, vault, manifest)
    _if_set(r, "mcp", setup.mcp and setup.mcp_name, check_mcp)
    _if_set(r, "claude_md", setup.claude_md_import, check_claude_md, vault)
    _if_set(r, "skills", setup.skills_dir, check_skills, vault)
    skills_home = r.home / ".claude" / "skills"
    check_listed(r, "required_skills", manifest.check_skills, lambda name: (skills_home / name).is_dir(), "")
    _if_set(r, "settings", setup.settings_fragment, check_settings, vault, manifest.current_host()[1] or {})
    check_repo_hooks(r, setup.repo_hooks)
    for step in bootstrap.MERGE_GUARDS:
        check_merge_guard(r, step)
    check_hooks_run(r, r.home / ".claude", _session_folders(r, vault, manifest.access.projects_root(host_key())))
    check_untracked(r, vault, manifest)
    check_access(r, vault, manifest)


def document(r: Report, scope: str | None, vault: Path | None) -> dict:
    """The schema-1 document of a finished run."""
    return {
        "schema": SCHEMA,
        "erudition": erudition.__version__,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime(CACHE_TIME),
        "host": host_key(),
        "scope": scope,
        "vault": str(vault.absolute()) if vault is not None else None,
        "checks": [dataclasses.asdict(record) for record in r.records],
        "failed": r.failed,
    }


def _dumps(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


_ACCOUNT_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def cache_path(vault: Path, account: str, host: str | None = None) -> Path:
    return vault / WORKDIR / "doctor" / (host or host_key()) / f"{account}.json"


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


def write_cache(vault: Path, account: str, doc: dict, found: Written | None = None) -> Path:
    """Replace the account's cached result in one rename; `.erudition/`
    gets its `.gitignore` first, so git sync never commits it. `found`: the
    result that lay there when this one's run began. One that came since stays
    when it is of the version that counts here (`_counts_more`): an upgrade
    checks the new version with its own doctor, while a run of the one before
    can still go on. It stays also when that version didn't come in use: what is
    left to do after an upgrade is read from it. So the page begins no run
    while `updates.at_work`."""
    path = Path(os.path.realpath(cache_path(vault, account)))

    def may_go() -> bool:
        return found is None or Written.of(path) == found or not _counts_more(read_cached(vault, host_key(), account), doc)

    replace_while(vault, path, _dumps(doc).replace("\n", os.linesep).encode(), may_go)
    return path


@dataclasses.dataclass(frozen=True)
class Written:
    """Which file lay at a path: each result comes as a new one."""

    at: int = 0
    number: int = 0

    @classmethod
    def of(cls, path: Path) -> Written:
        try:
            found = os.stat(path)
        except (OSError, ValueError):
            return cls()
        return cls(found.st_mtime_ns, found.st_ino)


def _counts_more(kept: dict | Literal["missing", "unreadable"], doc: dict) -> bool:
    """Whether the result that is `kept` says more of this machine than `doc`
    would: that of a newer version, or of the one it goes back to now."""
    by, own = str(kept.get("erudition")) if isinstance(kept, dict) else "", doc["erudition"]
    if not pins.is_version(by) or by == own:
        return False
    state = versions.Versions(versions.home_of(Path(sys.prefix)) or versions.home_folder()).state()
    wanted = state.to if state is not None and state.result != "failed" else None
    return wanted == by or (wanted != own and older(own, by))


CACHE_TIME = "%Y-%m-%dT%H:%M:%SZ"


def read_cached(vault: Path, host: str, account: str) -> dict | Literal["missing", "unreadable"]:
    """The account's cached result on `host`: the parsed document, `missing`
    when there is no file, or `unreadable` when it isn't a schema-1 document
    whose every check has a known ID and status, so a reader can print its
    values."""
    if not _ACCOUNT_NAME.fullmatch(account) or Path(host).name != host or host in ("", ".", ".."):
        return "unreadable"
    path = cache_path(vault, account, host)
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
            and all(c["id"] in CHECK_IDS and c["status"] in MARKS for c in doc["checks"])
        )
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return "unreadable"
    return doc if valid else "unreadable"


def _check(r: Report, vault: Path | None, home: Path, scope: str | None) -> bool:
    """Record every check. False when the run stopped before checking this
    machine against a vault: no vault, a bad one, or the scope-shell refusal."""
    manifest = bootstrap.vault_manifest(
        r.fail, vault, home, f"pass --vault <path>, or run {BOOTSTRAP}",
        f"run {BOOTSTRAP} --vault <your vault> (it rewrites the user config's vault_path)",
    )
    if vault is None or manifest is None:
        return False
    r.say(f"Vault: {vault}")
    if scope:
        run_scope(r, vault, manifest, scope)
        return True
    in_scope = bootstrap.shell_scope(manifest, home, r.home_overridden)
    if in_scope:
        refusal = bootstrap.scope_refusal(in_scope)
        fix = "run erudition doctor from the personal account (a shell without CLAUDE_CONFIG_DIR)"
        r.records.append(Record("scope", "fail", None, refusal, fix))
        r.say(refusal)
        return False
    check_personal(r, vault, manifest)
    _say_other_accounts(r, vault)
    return True


def _publish(vault: Path, manifest_path: str) -> None:
    """Share the cached results with the vault's other machines. A failure is
    one stderr line: the run itself is done."""
    from erudition import health

    try:
        health.publish(vault, Vault(vault, manifest_path).manifest, manifest_path, dt.datetime.now(dt.timezone.utc))
    except (OSError, ManifestError) as exc:
        print(f"erudition doctor: couldn't publish this machine's health ({exc})", file=sys.stderr)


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
    found = Written.of(cache_path(vault, args.scope or access.PERSONAL)) if vault is not None else None
    checked = _check(r, vault, home, args.scope)
    doc = document(r, args.scope, vault)
    if args.json:
        print(_dumps(doc), end="")
    if checked and vault is not None and not args.home and (account := cache_account(vault, args.scope)) is not None:
        try:
            write_cache(vault, account, doc, found)
        except OSError as exc:
            print(f"erudition doctor: couldn't cache the result in {cache_path(vault, account)} ({exc})", file=sys.stderr)
        _publish(vault, bootstrap.configured_manifest_path(home))
    return 1 if r.failed else 0


def doctor_line(result, account: str | None, now: dt.datetime | None = None) -> str | None:
    """The one session-start line about doctor's cached `result` (what
    `read_cached` returned), at most 200 bytes. Only IDs that
    `read_cached` checked against `CHECK_IDS` and the two marks are
    printed, never a record's detail or fix. None when nothing is wrong
    and the result is fresh."""
    named = f"erudition doctor --scope {account} from the personal account" if account else "erudition doctor"
    short = "erudition doctor --scope <this scope> from the personal account" if account else "erudition doctor"
    shown: list[str] = []
    if isinstance(result, dict):
        made = dt.datetime.strptime(result["generated_at"], CACHE_TIME).replace(
            tzinfo=dt.timezone.utc
        )
        days = max(((now or dt.datetime.now(dt.timezone.utc)) - made).days, 0)
        stale = days > 7
        age = ("today" if days == 0 else f"{days}d ago") + (", stale" if stale else "")
        shown = list(
            dict.fromkeys(
                f"{mark} {record['id']}"
                for status, mark in (("fail", "❌"), ("warn", "⚠️"))
                for record in result["checks"]
                if record["status"] == status
            )
        )
        if not shown and not stale:
            return None

    def build(run: str, count: int) -> str:
        if result == "missing":
            return f"doctor: no result on this host yet → run {run}"
        if result == "unreadable":
            return f"doctor: last result unreadable → rerun {run}"
        if not shown:
            return f"doctor ({age}): no problems then → rerun {run}"
        rest = len(shown) - count
        items = shown[:count] + ([f"+{rest} more"] if rest else [])
        return f"doctor ({age}): {', '.join(items)} → run {run}"

    lines = (build(run, count) for run in (named, short) for count in range(min(len(shown), 3), -1, -1))
    return next(line for line in lines if len(line.encode("utf-8")) <= 200)


def doctor_line_for(vault: Path, account: str | None, quiet_when_missing: bool = False) -> str | None:
    """`doctor_line` for `account`'s cache on this host (None is the
    personal account); no line for a missing file when `quiet_when_missing`.
    What the doctor of another version than the one in use said of the version
    is left out: it asked for what has happened since, or is of one that this
    machine went back from. Fails open: no line and one fixed stderr string."""
    try:
        result = read_cached(vault, host_key(), account or "personal")
        if isinstance(result, dict) and result.get("erudition") != in_use(versions.home_of(Path(sys.prefix))):
            result = {**result, "checks": [check for check in result["checks"] if check["id"] != "version"]}
        return None if result == "missing" and quiet_when_missing else doctor_line(result, account)
    except Exception:  # noqa: BLE001
        print("doctor line skipped", file=sys.stderr)
        return None


def in_use(home: Path | None) -> str:
    """The version that a new start on this machine gets, whose versions are
    in `home`; the one that runs where none can be told."""
    from erudition.upgrade import Refusal

    try:
        return (versions.Versions(home).current() if home else None) or erudition.__version__
    except Refusal:
        return erudition.__version__
