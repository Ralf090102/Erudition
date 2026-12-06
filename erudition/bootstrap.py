"""`erudition bootstrap`: turn a fresh clone of a vault into a working Claude
Code setup on this machine, driven by the vault's manifest
(`System/machines.toml`, see erudition/manifest.py).

Each step prints one line: `✅` changed something, `↷` nothing to change,
`❌ <reason> → <fix>` failed (the run goes on and exits 1). Under --dry-run a
step prints `• … would …` instead of acting. Every file replaced is backed up
first, and a second run on a set-up machine changes nothing.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Callable

from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, ManifestError, host_key, load_manifest


class Run:
    """One bootstrap run: options, output, and what changed."""

    def __init__(self, home: Path, dry_run: bool, yes: bool, ask: Callable[[str], str]):
        self.home = home
        self.home_overridden = False
        self.dry_run = dry_run
        self.yes = yes
        self.ask = ask
        self.failed = False
        self.changed: list[str] = []
        self.backups: list[Path] = []
        self.stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

    def done(self, step: str, detail: str) -> None:
        print(f"✅ {step}: {detail}")
        self.changed.append(step)

    def same(self, step: str, detail: str) -> None:
        print(f"↷ {step}: {detail}")

    def fail(self, step: str, reason: str, fix: str) -> None:
        print(f"❌ {step}: {reason} → {fix}")
        self.failed = True

    def plan(self, step: str, detail: str) -> None:
        print(f"• {step}: would {detail}")

    def backup(self, path: Path) -> None:
        """Copy an existing file aside as <name>.bak-<stamp> before it's replaced."""
        target = path.with_name(f"{path.name}.bak-{self.stamp}")
        shutil.copy2(path, target)
        self.backups.append(target)

    def claude(self, executable: str, *args: str):
        """Run the claude CLI; with --home it writes its config there."""
        env = dict(os.environ)
        if self.home_overridden:
            env["HOME"] = env["USERPROFILE"] = str(self.home)
        return subprocess.run(
            [executable, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60,
        )

    def write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            self.backup(path)
        path.write_text(text, encoding="utf-8", newline="\n")


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None




def step_prerequisites(run: Run, manifest: Manifest) -> None:
    missing = [(cmd, hint) for cmd, hint in manifest.check_commands.items() if not shutil.which(cmd)]
    if not manifest.check_commands:
        run.same("prerequisites", "none listed")
    elif missing:
        for cmd, hint in missing:
            run.fail("prerequisites", f"{cmd} not found", f"install it: {hint}")
    else:
        run.same("prerequisites", "all found: " + ", ".join(manifest.check_commands))


def step_host(run: Run, vault: Path, manifest: Manifest) -> Manifest:
    """Make sure this machine has a [hosts.<key>] section holding every key the
    settings fragment needs. A new machine is asked for each key the other
    hosts define (blank skips one the fragment doesn't use); a known machine
    is asked only for the fragment keys it lacks, written into its section.
    Built-in placeholders (BUILTIN_PLACEHOLDERS: bootstrap fills them, though a
    host section may still set vault_rule) are never asked for. Returns the
    (re)loaded manifest.
    """
    key, section = manifest.current_host()
    needed = fragment_keys(vault, manifest) - set(BUILTIN_PLACEHOLDERS)
    if section is None:
        fields = sorted(({f for values in manifest.hosts.values() for f in values} | needed) - set(BUILTIN_PLACEHOLDERS))
        if not manifest.hosts and not fields:
            run.same("host", f"{DEFAULT_MANIFEST_PATH} lists no hosts")
            return manifest
        problem, action = f"{key} is not in {DEFAULT_MANIFEST_PATH}", f"add [hosts.{key}] to {DEFAULT_MANIFEST_PATH}"
    else:
        fields = sorted(needed - section.keys())
        if not fields:
            run.same("host", f"{key} is in {DEFAULT_MANIFEST_PATH}")
            return manifest
        names = ", ".join(fields)
        problem = f"[hosts.{key}] lacks {names}, which the settings fragment needs"
        action = f"add {names} to [hosts.{key}]"
    if run.yes:
        run.fail("host", problem, "run erudition bootstrap without --yes, or add it by hand")
        return manifest
    if run.dry_run:
        run.plan("host", f"ask for {', '.join(fields)} and {action}")
        return manifest

    answers = {}
    for field in fields:
        answer = _ask_field(run, manifest, key, field, required=field in needed)
        if answer is None:
            run.fail("host", f"no value for {field}, which the settings fragment needs",
                     "run erudition bootstrap again and give one")
            return manifest
        if answer:
            answers[field] = answer
    lines = [f"{field} = {_toml_string(value)}" for field, value in answers.items()]
    path = vault / DEFAULT_MANIFEST_PATH
    text = path.read_text(encoding="utf-8")
    if section is None:
        if text and not text.endswith("\n"):
            text += "\n"
        new = text + "\n" + "\n".join([f"[hosts.{_toml_key(key)}]", *lines]) + "\n"
    else:
        inserted = _insert_into_section(text, key, lines)
        if inserted is None:
            run.fail("host", f"can't find the [hosts.{key}] header to add {', '.join(answers)}",
                     f"add them to [hosts.{key}] in {DEFAULT_MANIFEST_PATH} by hand")
            return manifest
        new = inserted
    path.write_text(new, encoding="utf-8", newline="\n")
    run.done("host", f"{action.replace('add', 'added', 1)}")
    return load_manifest(vault)


def _ask_field(run: Run, manifest: Manifest, key: str, field: str, required: bool) -> str | None:
    """Ask for one host value, showing another host's as an example. A blank
    answer is "" when the key is optional; a required key is asked twice,
    then None."""
    example = next(
        (f" (e.g. {other}: {values[field]})" for other, values in sorted(manifest.hosts.items())
         if other != key and values.get(field)),
        "",
    )
    note = ", required by the settings fragment" if required else ""
    for _ in range(2 if required else 1):
        answer = run.ask(f"{field} for {key}{example}{note}: ").strip()
        if answer or not required:
            return answer
    return None


def _leads_next_header(row: str) -> bool:
    """A blank or comment line just above a TOML header belongs to that header."""
    return not row.strip() or row.lstrip().startswith("#")


def _insert_into_section(text: str, key: str, lines: list[str]) -> str | None:
    """`lines` added at the end of the [hosts.<key>] table, or None when its
    header can't be found (e.g. it is written as a dotted key)."""
    quoted = re.escape(key)
    header = re.compile(rf"""^\s*\[\s*hosts\s*\.\s*(?:{quoted}|"{quoted}"|'{quoted}')\s*\]\s*(?:#.*)?$""")
    rows = text.split("\n")
    start = next((i for i, row in enumerate(rows) if header.match(row)), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(rows)) if rows[i].lstrip().startswith("[")), len(rows))
    while end > start + 1 and _leads_next_header(rows[end - 1]):
        end -= 1
    return "\n".join(rows[:end] + lines + rows[end:])


def _toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _toml_string(key)


def step_user_config(run: Run, vault: Path) -> None:
    """<home>/.config/erudition/erudition.toml gets `vault_path`; any other
    keys already in it are kept.
    """
    path = run.home / ".config" / "erudition" / "erudition.toml"
    line = f"vault_path = {_toml_string(vault.as_posix())}"
    current = _read(path)
    if current is None:
        new = line + "\n"
    elif re.search(r"^vault_path\s*=.*$", current, re.MULTILINE):
        new = re.sub(r"^vault_path\s*=.*$", lambda _: line, current, count=1, flags=re.MULTILINE)
    else:
        new = line + "\n" + current
    if new == current:
        run.same("user config", f"{path} already points at the vault")
    elif run.dry_run:
        run.plan("user config", f"write vault_path to {path}")
    else:
        run.write(path, new)
        run.done("user config", f"{path} points at {vault}")


MCP_COMMAND = ["erudition"]


def step_mcp(run: Run, manifest: Manifest) -> None:
    """Register Erudition as a user-scope MCP server named `[bootstrap]
    mcp_name` (default `erudition`), with no env block: the server finds the
    vault through the user config.
    """
    if not manifest.bootstrap.mcp:
        run.same("mcp", "not enabled in the manifest")
        return
    name = manifest.bootstrap.mcp_name
    entry = _mcp_entry(run.home, name)
    command = [entry.get("command"), *(entry.get("args") or [])] if entry is not None else None
    if entry is not None and command == MCP_COMMAND and not entry.get("env"):
        run.same("mcp", f"{name} already runs {' '.join(MCP_COMMAND)}")
        return
    claude = shutil.which("claude")
    if claude is None:
        run.fail("mcp", "claude not found", "install Claude Code, then run erudition bootstrap again")
        return
    action = f"replace the old {name} entry" if entry is not None else f"add {name}"
    if run.dry_run:
        run.plan("mcp", f"{action}: claude mcp add -s user {name} -- {' '.join(MCP_COMMAND)}")
        return
    if entry is not None:
        removed = run.claude(claude, "mcp", "remove", "-s", "user", name)
        if removed.returncode != 0:
            run.fail("mcp", f"claude mcp remove failed: {_first_line(removed)}", f"remove {name} by hand")
            return
    added = run.claude(claude, "mcp", "add", "-s", "user", name, "--", *MCP_COMMAND)
    if added.returncode != 0:
        run.fail("mcp", f"claude mcp add failed: {_first_line(added)}", "add it by hand")
        return
    run.done("mcp", f"added {name}" if entry is None else f"replaced the old {name} entry")


def step_claude_md(run: Run, vault: Path, manifest: Manifest) -> None:
    """<home>/.claude/CLAUDE.md becomes an import of the vault's global
    CLAUDE.md (plus @RTK.md when RTK has installed one next to it).
    """
    rel = manifest.bootstrap.claude_md_import
    if not rel:
        run.same("CLAUDE.md", "not enabled in the manifest")
        return
    if not (vault / rel).is_file():
        run.fail("CLAUDE.md", f"{rel} is not in the vault", "add it or fix [bootstrap] claude_md_import")
        return
    target = claude_md_text(run.home, vault, rel)
    path = run.home / ".claude" / "CLAUDE.md"
    if _read(path) == target:
        run.same("CLAUDE.md", "already imports the vault's CLAUDE.md")
    elif run.dry_run:
        run.plan("CLAUDE.md", f"{'back up and ' if path.exists() else ''}write {path} as an import of {rel}")
    else:
        run.write(path, target)
        run.done("CLAUDE.md", f"imports {rel}")


def claude_md_text(home: Path, vault: Path, rel: str) -> str:
    """What <home>/.claude/CLAUDE.md should hold: an import of the vault's
    file, plus @RTK.md when RTK has installed one next to it.
    """
    text = f"@{vault.as_posix()}/{rel}\n"
    if (home / ".claude" / "RTK.md").is_file():
        text += "@RTK.md\n"
    return text


def step_skills(run: Run, vault: Path, manifest: Manifest) -> None:
    """Link <home>/.claude/skills/<name> to each skill folder in the vault, so
    skills keep their bare names (no plugin prefix). A real folder already
    there is moved to skills/.bak/<name>-<stamp> first; skills that aren't in
    the vault are never touched.
    """
    rel = manifest.bootstrap.skills_dir
    if not rel:
        run.same("skills", "not enabled in the manifest")
        return
    source = vault / rel
    if not source.is_dir():
        run.fail("skills", f"{rel} is not in the vault", "add it or fix [bootstrap] skills_dir")
        return
    skills_home = run.home / ".claude" / "skills"
    linked, kept, moved = [], [], []
    for folder in sorted(p for p in source.iterdir() if p.is_dir()):
        link = skills_home / folder.name
        if _points_at(link, folder):
            kept.append(folder.name)
            continue
        if run.dry_run:
            linked.append(folder.name)
            continue
        try:
            skills_home.mkdir(parents=True, exist_ok=True)
            if _is_link(link):
                _remove_link(link)
            elif link.exists():
                aside = skills_home / ".bak" / f"{folder.name}-{run.stamp}"
                aside.parent.mkdir(exist_ok=True)
                shutil.move(str(link), str(aside))
                moved.append(aside)
            _make_link(link, folder)
        except OSError as exc:
            run.fail("skills", f"can't link {folder.name}: {exc}", f"link {link} → {folder} by hand")
            return
        linked.append(folder.name)
    run.backups.extend(moved)
    if not linked:
        run.same("skills", f"{len(kept)} already linked")
    elif run.dry_run:
        run.plan("skills", "link " + ", ".join(linked))
    else:
        run.done("skills", "linked " + ", ".join(linked))


_PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")


def step_settings(run: Run, vault: Path, manifest: Manifest, host: dict[str, str]) -> None:
    """Deep-merge the vault's settings fragment into <home>/.claude/settings.json.

    Placeholders are `{vault_path}`, `{home}`, and any key of this host's
    manifest section (e.g. `{projects_root}`), all with forward slashes.
    """
    rel = manifest.bootstrap.settings_fragment
    if not rel:
        run.same("settings", "not enabled in the manifest")
        return
    try:
        fragment = filled_fragment(run.home, vault, rel, host)
    except FragmentError as exc:
        run.fail("settings", exc.reason, exc.fix)
        return

    path = run.home / ".claude" / "settings.json"
    current_text = _read(path)
    try:
        current = json.loads(current_text) if current_text else {}
    except ValueError as exc:
        run.fail("settings", f"{path} isn't valid JSON ({exc})", "fix it by hand, then run again")
        return
    merged = _merge(current, fragment)
    if merged == current:
        run.same("settings", "already include the vault's fragment")
    elif run.dry_run:
        run.plan("settings", f"{'back up and ' if path.exists() else ''}merge {rel} into {path}")
    else:
        run.write(path, json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
        run.done("settings", f"merged {rel}")


class FragmentError(Exception):
    """The settings fragment can't be used: `reason`, and the `fix` to print."""

    def __init__(self, reason: str, fix: str):
        super().__init__(reason)
        self.reason, self.fix = reason, fix


def filled_fragment(home: Path, vault: Path, rel: str, host: dict[str, str]) -> dict:
    """The vault's settings fragment with its placeholders filled for this machine."""
    try:
        fragment = json.loads((vault / rel).read_text(encoding="utf-8"))
    except OSError as exc:
        raise FragmentError(f"{rel} is not in the vault", "add it or fix [bootstrap] settings_fragment") from exc
    except ValueError as exc:
        raise FragmentError(f"{rel} isn't valid JSON ({exc})", f"fix {rel}") from exc

    values = {key: str(value).replace("\\", "/") for key, value in host.items()}
    values.setdefault("vault_rule", vault_rule(vault))
    values.update(vault_path=vault.as_posix(), home=home.as_posix())
    undefined = sorted(_placeholders(fragment) - values.keys())
    if undefined:
        names = ", ".join("{" + name + "}" for name in undefined)
        raise FragmentError(f"{names} not defined for host {host_key()}",
                            f"run erudition bootstrap (it asks), or add it to [hosts.{host_key()}] in {DEFAULT_MANIFEST_PATH}")
    return _fill(fragment, values)


BUILTIN_PLACEHOLDERS = ("vault_path", "home", "vault_rule")


def vault_rule(vault: Path | str, windows: bool | None = None) -> str:
    """The vault in Claude Code's permission-rule form: an absolute path
    written `//path`, with a Windows drive as a lowercase first segment
    (`D:\\GitHub\\Eru` → `//d/GitHub/Eru`, `/Users/me/Eru` → `//Users/me/Eru`)."""
    windows = os.name == "nt" if windows is None else windows
    path = str(vault).replace("\\", "/") if windows else Path(vault).as_posix()
    drive = re.match(r"^([A-Za-z]):(/|$)", path)
    if windows and drive:
        path = f"/{drive.group(1).lower()}/{path[3:]}".rstrip("/") or "/"
    return "/" + path


def fragment_keys(vault: Path, manifest: Manifest) -> set[str]:
    """The placeholders the vault's settings fragment uses; empty when it has
    none or can't be read (the settings step reports that)."""
    rel = manifest.bootstrap.settings_fragment
    if not rel:
        return set()
    try:
        return _placeholders(json.loads((vault / rel).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def settings_include(current: dict, fragment: dict) -> bool:
    """True when merging the fragment into the settings would change nothing."""
    return _merge(current, fragment) == current


def _placeholders(value) -> set[str]:
    if isinstance(value, str):
        return set(_PLACEHOLDER.findall(value))
    if isinstance(value, dict):
        items = list(value.keys()) + list(value.values())
    elif isinstance(value, list):
        items = value
    else:
        return set()
    return set().union(*(_placeholders(item) for item in items)) if items else set()


def _fill(value, values: dict[str, str]):
    if isinstance(value, str):
        return _PLACEHOLDER.sub(lambda m: values[m.group(1)], value)
    if isinstance(value, dict):
        return {_fill(k, values): _fill(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(item, values) for item in value]
    return value


def _merge(base, extra):
    """Objects merge recursively, the fragment's scalars win, lists union."""
    if isinstance(base, dict) and isinstance(extra, dict):
        out = dict(base)
        for key, value in extra.items():
            out[key] = _merge(base[key], value) if key in base else value
        return out
    if isinstance(base, list) and isinstance(extra, list):
        return _merge_list(base, extra)
    return extra


def _merge_list(base: list, extra: list) -> list:
    """Union, in order. Hook groups ({matcher, hooks: [...]}) with the same
    matcher merge their hook lists; a hook whose `command` is already there
    isn't added again.
    """
    out = list(base)
    for item in extra:
        if item in out:
            continue
        if isinstance(item, dict) and isinstance(item.get("hooks"), list):
            index = next(
                (i for i, o in enumerate(out)
                 if isinstance(o, dict) and isinstance(o.get("hooks"), list)
                 and o.get("matcher") == item.get("matcher")),
                None,
            )
            if index is not None:
                out[index] = dict(out[index], hooks=_merge_list(out[index]["hooks"], item["hooks"]))
                continue
        if isinstance(item, dict) and "command" in item and any(
            isinstance(o, dict) and o.get("command") == item["command"] for o in out
        ):
            continue
        out.append(item)
    return out


def _is_link(path: Path) -> bool:
    """A symlink or (on Windows) a directory junction."""
    return os.path.lexists(path) and os.path.realpath(path) != os.path.abspath(path)


def _points_at(link: Path, target: Path) -> bool:
    return _is_link(link) and os.path.realpath(link) == os.path.realpath(target)


def _make_link(link: Path, target: Path) -> None:
    """A directory junction on Windows (no admin or developer mode needed),
    a symlink elsewhere.
    """
    if os.name == "nt":
        try:
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
        except subprocess.TimeoutExpired as exc:
            raise OSError(f"mklink /J timed out after {exc.timeout:.0f}s") from exc
        if result.returncode != 0:
            raise OSError(_first_line(result))
    else:
        os.symlink(target, link, target_is_directory=True)


def _remove_link(link: Path) -> None:
    """Remove the link itself, never what it points at."""
    try:
        os.unlink(link)
    except (IsADirectoryError, PermissionError):
        os.rmdir(link)  # platform: os.unlink can't remove a Windows junction; os.rmdir removes the link only


def _mcp_entry(home: Path, name: str) -> dict | None:
    """The user-scope entry `name` from <home>/.claude.json, where Claude Code keeps it."""
    try:
        data = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    entry = (data.get("mcpServers") or {}).get(name) if isinstance(data, dict) else None
    return entry if isinstance(entry, dict) else None


def _first_line(result) -> str:
    return ((result.stderr or result.stdout or "").strip().splitlines() or ["unknown error"])[0]


def _toml_string(value: str) -> str:
    if "'" not in value and "\n" not in value:
        return f"'{value}'"
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'




def _find_vault(args, run: Run) -> Path | None:
    """--vault, else the current folder when it passes the same test as the
    vault check (a manifest, or an Obsidian vault), else ask."""
    if args.vault:
        return Path(args.vault).resolve()
    if not_a_vault(Path.cwd(), configured_manifest_path(run.home)) is None:
        return Path.cwd().resolve()
    if run.yes:
        return None
    answer = run.ask("Vault path: ").strip()
    return Path(answer).expanduser().resolve() if answer else None


def configured_manifest_path(home: Path) -> str:
    """`manifest_path` from <home>'s user config, else the default."""
    try:
        data = tomllib.loads((home / ".config" / "erudition" / "erudition.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return DEFAULT_MANIFEST_PATH
    value = data.get("manifest_path")
    return value if isinstance(value, str) and value else DEFAULT_MANIFEST_PATH


def not_a_vault(path: Path, manifest_path: str = DEFAULT_MANIFEST_PATH) -> str | None:
    """Why `path` can't be a vault, or None. A vault holds the manifest (at
    `manifest_path` or the default path) or an Obsidian `.obsidian/` folder;
    this catches a parent folder typed by mistake (say the projects root),
    which would otherwise be written to the user config and pass every
    check, since a missing manifest is valid."""
    path = Path(path)
    if not path.is_dir():
        return f"{path} is not a folder"
    for rel in {manifest_path, DEFAULT_MANIFEST_PATH}:
        if (path / rel).is_file():
            return None
    if (path / ".obsidian").is_dir():
        return None
    return f"{path} has neither {manifest_path} nor .obsidian/: not a vault"


def run(argv: list[str], ask: Callable[[str], str] = input) -> int:
    parser = argparse.ArgumentParser(prog="erudition bootstrap")
    parser.add_argument("--vault", help="the vault to set up (default: the current folder)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    parser.add_argument("--yes", action="store_true", help="never prompt")
    parser.add_argument("--home", help="use this folder instead of the home folder")
    args = parser.parse_args(argv)

    home = Path(args.home).resolve() if args.home else Path.home()
    r = Run(home, args.dry_run, args.yes, ask)
    r.home_overridden = bool(args.home)

    vault = _find_vault(args, r)
    if vault is None:
        r.fail("vault", "no vault found", "pass --vault <path> or run from the vault folder")
        return 1
    why = not_a_vault(vault, configured_manifest_path(home))
    if why:
        r.fail("vault", why, "pass --vault <path> or run from the vault folder")
        return 1
    try:
        manifest = load_manifest(vault)
    except ManifestError as exc:
        r.fail("vault", str(exc), f"fix {DEFAULT_MANIFEST_PATH}")
        return 1
    r.same("vault", str(vault))

    step_prerequisites(r, manifest)
    manifest = step_host(r, vault, manifest)
    step_user_config(r, vault)
    step_mcp(r, manifest)
    step_claude_md(r, vault, manifest)
    step_skills(r, vault, manifest)
    step_settings(r, vault, manifest, manifest.current_host()[1] or {})

    _summary(r)
    return 1 if r.failed else 0


def _summary(run: Run) -> None:
    print()
    if run.dry_run:
        print("Dry run: nothing was changed.")
    elif run.changed:
        print("Changed: " + ", ".join(run.changed) + ".")
    else:
        print("Nothing to change: this machine is already set up.")
    for path in run.backups:
        print(f"Backup: {path}")
    print("Next: run `erudition doctor`.")
