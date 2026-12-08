"""`erudition doctor`: check, without changing anything, that this machine is
set up the way the vault's manifest (`System/machines.toml`) says.

One line per check: `✅` fine, `⚠️` works but has drifted, `❌ <reason> →
<fix>` broken. Exits 1 if any check is ❌. Fixing is `erudition bootstrap`'s
job; doctor never writes to the home folder or the vault.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import erudition
from erudition import access, bootstrap
from erudition.git_utils import run_git
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, ManifestError, load_manifest
from erudition.scope import Scope

BOOTSTRAP = "erudition bootstrap"


class Report:
    def __init__(self, home: Path, home_overridden: bool):
        self.home = home
        self.home_overridden = home_overridden
        self.failed = False

    def ok(self, check: str, detail: str) -> None:
        print(f"✅ {check}: {detail}")

    def warn(self, check: str, detail: str) -> None:
        print(f"⚠️ {check}: {detail}")

    def fail(self, check: str, reason: str, fix: str) -> None:
        print(f"❌ {check}: {reason} → {fix}")
        self.failed = True

    def info(self, check: str, detail: str) -> None:
        print(f"ℹ️ {check}: {detail}")




def check_commands(r: Report, manifest: Manifest) -> None:
    missing = [(cmd, hint) for cmd, hint in manifest.check_commands.items() if not shutil.which(cmd)]
    for cmd, hint in missing:
        r.fail("commands", f"{cmd} not found", f"install it: {hint}")
    if not missing:
        listed = ", ".join(manifest.check_commands) or "none listed"
        r.ok("commands", listed)


def check_version(r: Report, manifest: Manifest) -> None:
    pin, mine = manifest.erudition_version, erudition.__version__
    if pin is None:
        r.warn("version", f"{mine}; the manifest pins no erudition_version")
    elif pin != mine:
        r.fail("version", f"{mine} installed, the vault expects {pin}", f"uv tool install erudition-mcp=={pin}")
    else:
        r.ok("version", mine)


def check_user_config(r: Report, vault: Path) -> None:
    path = r.home / ".config" / "erudition" / "erudition.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError:
        r.fail("user config", f"{path} is missing", BOOTSTRAP)
        return
    except tomllib.TOMLDecodeError as exc:
        r.fail("user config", f"{path} isn't valid TOML ({exc})", f"fix it, or delete it and run {BOOTSTRAP}")
        return
    configured = data.get("vault_path")
    if not configured:
        r.fail("user config", f"{path} has no vault_path", BOOTSTRAP)
    elif not _same_path(configured, vault):
        r.fail("user config", f"vault_path is {configured}, not this vault", BOOTSTRAP)
    else:
        r.ok("user config", f"{path} points at the vault")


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
        r.ok("CLAUDE.md", "not set up by this manifest")
        return
    path = r.home / ".claude" / "CLAUDE.md"
    if bootstrap._read(path) == bootstrap.claude_md_text(r.home, vault, rel):
        r.ok("CLAUDE.md", f"imports {rel}")
    elif path.exists():
        r.fail("CLAUDE.md", f"{path} is not the import of {rel}", BOOTSTRAP)
    else:
        r.fail("CLAUDE.md", f"{path} is missing", BOOTSTRAP)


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
        r.fail("required skills", f"{name} not found", hint)
    if not missing:
        r.ok("required skills", ", ".join(manifest.check_skills) or "none listed")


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
        r.fail("untracked", f"{path} is tracked", f"git rm --cached {path}")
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

    missing = [entry for entry in spec.notes if not (vault / entry).is_dir()]
    if missing:
        r.fail("notes", "missing " + ", ".join(missing), "create the folders in the vault")
    else:
        r.ok("notes", ", ".join(spec.notes))

    check_scope_claude_md(r, vault, manifest, scope, config_dir, fix)
    check_scope_skills(r, vault, manifest, scope, config_dir, fix)
    settings = _scope_settings(r, config_dir, fix)
    if settings is not None:
        check_scope_hooks(r, settings, name, fix)
        check_scope_deny(r, settings, vault, fix)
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
    return 1 if r.failed else 0


def check_scope_claude_md(r: Report, vault: Path, manifest: Manifest, scope: Scope, config_dir: Path, fix: str) -> None:
    rel = scope.spec.claude_md
    if not rel:
        r.ok("CLAUDE.md", "the scope sets no claude_md")
        return
    template = bootstrap._read(vault / rel)
    if template is None:
        r.fail("CLAUDE.md", f"{rel} is not in the vault", "add it or fix claude_md in [scopes]")
        return
    current = bootstrap._read(config_dir / "CLAUDE.md")
    if current == bootstrap.scope_claude_md(vault, scope, template, bootstrap.scope_projects_root(vault, manifest)):
        r.ok("CLAUDE.md", f"matches {rel}")
    elif current is None:
        r.fail("CLAUDE.md", f"{config_dir / 'CLAUDE.md'} is missing", fix)
    else:
        r.fail("CLAUDE.md", f"{config_dir / 'CLAUDE.md'} differs from the render of {rel}", fix)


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
            r.warn("vault hooks", f"{rel} isn't valid JSON; can't check it")
            continue
        hooks = data.get("hooks", {}) if isinstance(data, dict) else {}
        commands = [c for c in bootstrap.unscoped_hook_commands(hooks, name) if "git-guard" not in c]
        if commands:
            found.append(f"{rel} runs {', '.join(commands)}")
    if found:
        r.warn("vault hooks", "; ".join(found) + f" without --scope {name}: a {name} session opened in the vault "
               "loads them, and they skip there only because they check CLAUDE_CONFIG_DIR (open work sessions "
               "outside the vault)")
    else:
        r.ok("vault hooks", "no unscoped erudition hooks in the vault's project settings")


def check_scope_deny(r: Report, settings: dict, vault: Path, fix: str) -> None:
    deny = ((settings.get("permissions") or {}).get("deny")) or []
    wanted = bootstrap.scope_deny_rules(vault)
    missing = [rule for rule in wanted if rule not in deny]
    if missing:
        r.fail("deny", "missing " + ", ".join(missing), fix)
    else:
        r.ok("deny", ", ".join(wanted))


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


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="erudition doctor")
    parser.add_argument("--vault", help="the vault to check against (default: the current folder, else the user config's)")
    parser.add_argument("--home", help="check this folder instead of the home folder")
    parser.add_argument("--scope", help="check this scope's Claude config folder instead of the personal setup")
    args = parser.parse_args(argv)

    home = Path(args.home).resolve() if args.home else Path.home()
    r = Report(home, bool(args.home))
    vault = _find_vault(args.vault, home, bool(args.home))
    if vault is None:
        r.fail("vault", "no vault found", f"pass --vault <path>, or run {BOOTSTRAP}")
        return 1
    why = bootstrap.not_a_vault(vault, bootstrap.configured_manifest_path(home))
    if why:
        r.fail("vault", why, f"run {BOOTSTRAP} --vault <your vault> (it rewrites the user config's vault_path)")
        return 1
    try:
        manifest = load_manifest(vault)
    except ManifestError as exc:
        r.fail("vault", str(exc), f"fix {DEFAULT_MANIFEST_PATH}")
        return 1
    print(f"Vault: {vault}")
    if args.scope:
        return run_scope(r, vault, manifest, args.scope)
    in_scope = bootstrap.shell_scope(manifest, home, r.home_overridden)
    if in_scope:
        print(bootstrap.scope_refusal(in_scope))
        return 1

    check_commands(r, manifest)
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
    return 1 if r.failed else 0
