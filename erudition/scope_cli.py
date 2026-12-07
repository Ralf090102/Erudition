"""`erudition scope`: start a scope, see what it can see, take its record with you.

    erudition scope add <Name> [--config-dir PATH] [--vault PATH]
    erudition scope show <name> [--vault PATH]
    erudition scope export <name> --out DIR [--vault PATH]

`add` appends a `[scopes.<name>]` block to the machine manifest as text (the
rest of the file, comments included, stays byte for byte) and creates the
scope's index note and inbox folder. `show` prints counts and names only,
never note contents. `export` copies the scope's notes folders and writes its
Log lines and a README into a folder outside the vault.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
from pathlib import Path

from erudition import logline
from erudition.interface import Interface, InterfaceError, load_interface
from erudition.manifest import DEFAULT_MANIFEST_PATH, ManifestError, load_manifest
from erudition.scope import DEFAULT_PROJECTS_ROOT, Scope

_PLACEHOLDER_RE = re.compile(r"\{\{\s*(date|title)(?::([^}]*))?\s*\}\}")
_NAME_RE = re.compile(r"[a-z0-9-]+")


class ScopeCliError(Exception):
    """A refusal: the message is printed and the command exits 1."""


def _vault(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    from erudition.config import load_config

    return load_config().vault_path


def _interface(vault: Path) -> Interface | None:
    return load_interface(vault, load_manifest(vault))


def _scope(vault: Path, name: str) -> Scope:
    manifest = load_manifest(vault)
    spec = manifest.scopes.get(name)
    if spec is None:
        known = ", ".join(sorted(manifest.scopes)) or "(none declared)"
        raise ScopeCliError(f"Unknown scope {name!r}. Known scopes: {known}")
    return Scope(spec, vault)


def _projects_root(interface: Interface | None) -> str:
    return interface.folders.projects.strip("/") if interface else DEFAULT_PROJECTS_ROOT


def _md_count(folder: Path) -> int:
    if folder.is_file():
        return 1 if folder.suffix == ".md" else 0
    if not folder.is_dir():
        return 0
    return sum(1 for p in folder.rglob("*.md") if p.is_file())


def _replace_bytes(path: Path, data: bytes) -> None:
    """Write `data` to a temp file next to `path`, then rename it into place."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _toml_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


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
    """The scope's index note and inbox folder, each only if missing; returns
    the vault paths it created. Safe to rerun after a crash at any step."""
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


def add(vault: Path, display: str, config_dir: str | None) -> str:
    key = display.lower()
    if not _NAME_RE.fullmatch(key):
        raise ScopeCliError(
            f"Scope name {display!r} gives the key {key!r}; keys are lowercase ASCII letters, digits "
            "and '-'. Pick an ASCII name (e.g. 'cafe')."
        )
    manifest_path = vault / DEFAULT_MANIFEST_PATH
    manifest = load_manifest(vault)
    interface = _interface(vault)
    root = _projects_root(interface)
    notes = [f"{root}/{display}", f"00-Inbox/{display}"]
    existing = manifest.scopes.get(key)
    if existing is not None:
        if existing.notes != tuple(notes):
            return f"Scope '{key}' already exists."
        created = _create_folders(vault, interface, root, display)
        if not created:
            return f"Scope '{key}' already exists."
        return f"Scope '{key}' already exists; finished its folders. Created {', '.join(created)}."
    folder = config_dir or f"~/.claude-{key}/.claude"
    block = (
        f"\n[scopes.{key}]\n"
        f"notes = [{', '.join(_toml_string(n) for n in notes)}]\n"
        f"config_dir = {_toml_string(folder)}\n"
    )
    original = manifest_path.read_bytes() if manifest_path.is_file() else None
    text = original.decode("utf-8") if original is not None else ""
    if text and not text.endswith("\n"):
        text += "\n"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    _replace_bytes(manifest_path, (text + block).encode("utf-8"))
    try:
        load_manifest(vault)
    except ManifestError as exc:
        if original is None:
            manifest_path.unlink()
        else:
            _replace_bytes(manifest_path, original)
        raise ScopeCliError(f"Not added, manifest restored: {exc}") from exc

    adopted = (vault / root / display / f"{display}.md").exists()
    created = _create_folders(vault, interface, root, display)
    lines = [f"Added scope '{key}' to {DEFAULT_MANIFEST_PATH}: notes {', '.join(notes)}; config_dir {folder}."]
    if adopted:
        lines.append(f"Adopted the existing {root}/{display} folder; its notes are unchanged.")
    if created:
        lines.append("Created " + ", ".join(created) + ".")
    lines.append(f"Next: run `erudition bootstrap --scope {key}` on each machine.")
    return "\n".join(lines)


def show(vault: Path, name: str) -> str:
    scope = _scope(vault, name)
    interface = _interface(vault)
    manifest = load_manifest(vault)
    out = [f"Scope {scope.name}"]
    out.append("Notes (read-write):")
    out += [f"  {entry} ({_md_count(vault / entry)} notes)" for entry in scope.spec.notes]
    out.append("Shared (read-only):")
    out += [f"  {entry} ({_md_count(vault / entry)} notes)" for entry in scope.spec.shared] or ["  none"]
    projects = scope.projects(_projects_root(interface))
    out.append(f"Projects: {', '.join(projects) or 'none'}")
    folder = scope.config_dir(manifest.current_host()[1])
    if folder is None:
        out.append("Config folder: none set")
    else:
        out.append(f"Config folder: {folder} ({'exists' if folder.is_dir() else 'missing'})")
    return "\n".join(out)


def export_log_lines(scope: Scope, vault: Path, interface: Interface) -> list[logline.LogEntry]:
    """Every `## Log` line about the scope's projects, oldest first."""
    projects = set(scope.projects(_projects_root(interface)))
    return logline.read_log_lines(vault, interface, projects, None, "oldest")


def _inside(path: Path, folder: Path) -> bool:
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def export(vault: Path, name: str, out: Path) -> str:
    scope = _scope(vault, name)
    out = out.expanduser()
    if _inside(out, vault):
        raise ScopeCliError(f"Refused: {out} is inside the vault; export somewhere else.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ScopeCliError(f"Refused: {out} exists and is not an empty folder.")
    interface = _interface(vault)
    if interface is None:
        raise ScopeCliError("Refused: the vault declares no note interface, so its Daily notes can't be read.")

    copied = 0
    out.mkdir(parents=True, exist_ok=True)
    for entry in scope.spec.notes:
        source = vault / entry
        if not source.is_dir():
            continue
        for path in sorted(p for p in source.rglob("*") if p.is_file()):
            rel = path.relative_to(vault).as_posix()
            if not scope.readable(rel):
                continue
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            copied += 1

    entries = export_log_lines(scope, vault, interface)
    log = [f"# {scope.name}: Log", ""]
    month = None
    for item in entries:
        key = f"{item.date:%Y-%m}"
        if key != month:
            month = key
            log += ["", f"## {key}", ""]
        log.append(f"{item.line} ({item.date.isoformat()})")
    if not entries:
        log.append("No Log lines for this scope.")
    (out / "Log.md").write_text("\n".join(log).strip() + "\n", encoding="utf-8", newline="\n")

    today = dt.date.today().isoformat()
    readme = [
        f"# Scope export: {scope.name}",
        "",
        f"- Exported: {today}",
        f"- From vault: {vault.name}",
        f"- Notes folders: {', '.join(scope.spec.notes)}",
        f"- Files copied: {copied}",
        f"- Log lines: {len(entries)} (in Log.md)",
    ]
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8", newline="\n")
    return f"Exported scope '{scope.name}' to {out}: {copied} file(s), {len(entries)} Log line(s), README.md."


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="erudition scope", description="Add, show or export a scope.")
    sub = parser.add_subparsers(dest="action", required=True)
    p_add = sub.add_parser("add", help="declare a new scope and create its folders")
    p_add.add_argument("name")
    p_add.add_argument("--config-dir", help="its Claude config folder (default ~/.claude-<name>/.claude)")
    p_add.add_argument("--vault")
    p_show = sub.add_parser("show", help="what a scope can see (counts and names only)")
    p_show.add_argument("name")
    p_show.add_argument("--vault")
    p_export = sub.add_parser("export", help="copy a scope's notes and Log lines out of the vault")
    p_export.add_argument("name")
    p_export.add_argument("--out", required=True)
    p_export.add_argument("--vault")
    args = parser.parse_args(argv)

    from erudition.config import EruditionConfigError

    try:
        vault = _vault(args.vault)
        if args.action == "add":
            print(add(vault, args.name, args.config_dir))
        elif args.action == "show":
            print(show(vault, args.name))
        else:
            print(export(vault, args.name, Path(args.out)))
    except (ScopeCliError, ManifestError, InterfaceError, EruditionConfigError) as exc:
        print(str(exc))
        return 1
    return 0
