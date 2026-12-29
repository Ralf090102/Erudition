"""`erudition bootstrap`: turn a fresh clone of a vault into a working Claude
Code setup on this machine, driven by the vault's manifest
(`System/machines.toml`, see erudition/manifest.py).

Each step prints one line: `✅` changed something, `↷` nothing to change,
`❌ <reason> → <fix>` failed (the run goes on and exits 1). Under --dry-run a
step prints `• … would …` instead of acting, and under it what it would
change: keys, counts and hooks, never a value. Every file replaced is backed
up first, and a second run on a set-up machine changes nothing.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal, Sequence, get_args

from erudition import access, cli, launcher, programs, review, threads
from erudition.dailynote import Overtaken, _retrying, bytes_in, read_json, write_atomic
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, ManifestError, host_key, not_utf8, path_under, text_in
from erudition.vault import Vault

SHUT = "close the program that has it open, or mend who may read and write it, then run again"


class Run:
    """One bootstrap run: options, output, and what changed."""

    def __init__(self, home: Path, home_overridden: bool, dry_run: bool, yes: bool, ask: Callable[[str], str]):
        self.home = home
        self.home_overridden = home_overridden
        self.dry_run = dry_run
        self.yes = yes
        self.ask = ask
        self.failed = False
        self.changed: list[str] = []
        self.backups: list[Path] = []
        self.stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.config_dir: Path | None = None

    def done(self, step: str, detail: str) -> None:
        print(f"✅ {step}: {detail}")
        self.changed.append(step)

    def same(self, step: str, detail: str) -> None:
        print(f"↷ {step}: {detail}")

    def fail(self, step: str, reason: str, fix: str) -> None:
        print(f"❌ {step}: {reason} → {fix}")
        self.failed = True

    def plan(self, step: str, detail: str, changes: Sequence[str] = ()) -> None:
        """Say what `step` would do and, under it, what it would change."""
        print("\n    ".join([f"• {step}: would {detail}", *changes]))

    def claude(self, executable: str, *args: str):
        """Run the claude CLI; with --home it writes its config there. A
        personal run never passes CLAUDE_CONFIG_DIR on (a work shell's would
        send the personal setup into the work folder); a scope run sets it
        to the scope's folder."""
        return capture([executable, *args], claude_env(self.home if self.home_overridden else None, self.config_dir))

    def write(self, step: str, path: Path, text: str, was: bytes, detail: str) -> None:
        """Replace `path`, which held `was` when `text` was made from it, and
        say `detail`; or fail the step and leave the file. An existing file is
        first copied aside as <name>.bak-<stamp>, once a run: a second step's
        write keeps the backup of what was there before the first."""
        target = path.with_name(f"{path.name}.bak-{self.stamp}")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if was and target not in self.backups and bytes_in(path) == was:
                shutil.copy2(path, target)
                self.backups.append(target)
            replace_text(path, text, was)
        except Overtaken:
            self.fail(step, f"{path} was changed by another program meanwhile, so it was left as it is", "run it again")
        except OSError as exc:
            self.fail(step, f"can't write {path} ({exc.strerror or exc})", SHUT)
        else:
            self.done(step, detail)


def replace_text(path: Path, text: str, was: bytes) -> None:
    """Replace `path` with `text` in one rename, so no crash and no reader
    ever finds half of it. Raises `Overtaken` when it no longer holds `was`,
    nothing for a file that wasn't there: asked at every try, since the program
    that a rename waits for may save before it lets go. Its mode stays; behind
    a symlink the file it leads to is replaced, not the link."""
    target = Path(os.path.realpath(path))
    temp = target.with_name(f".{target.name}.{os.getpid()}.tmp")

    def replaces() -> None:
        if bytes_in(target) != was:
            raise Overtaken(f"{path} was changed by another program meanwhile")
        os.replace(temp, target)

    try:
        with temp.open("w", encoding="utf-8", newline="\n") as file:
            if target.exists():
                shutil.copymode(target, temp)
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        _retrying(replaces, temp)
    finally:
        temp.unlink(missing_ok=True)


def capture(argv: Sequence[str], env: dict[str, str] | None = None, timeout: float = 60, cwd: Path | None = None):
    """Run a command to its end with an empty stdin, its output captured as UTF-8 text."""
    return subprocess.run(
        argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=cwd, timeout=timeout,
    )


def claude_env(home: Path | None, config_dir: Path | None) -> dict[str, str]:
    """The environment for a `claude` subprocess: HOME redirected when given,
    CLAUDE_CONFIG_DIR set to `config_dir` or removed."""
    env = dict(os.environ)
    if home is not None:
        env["HOME"] = env["USERPROFILE"] = str(home)
    env.pop("CLAUDE_CONFIG_DIR", None)
    if config_dir is not None:
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    return env


def _read(path: Path) -> str | None:
    """None also for a file that can't be read: only for a text that is
    rendered anew each time. Whoever keeps what is in a file, or says what it
    lacks, asks `text_and_bytes`."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def text_and_bytes(path: Path) -> tuple[str | None, bytes]:
    """The text in `path`, its lines ended by "\\n" and without a byte order
    mark, and its bytes; None and nothing when there is no file. Raises
    SettingsError for one that is there and can't be read, which is no empty
    one. A program that holds it for an instant is waited for."""
    from erudition import denyrules

    try:
        data = denyrules.when_free(path.read_bytes, path)
    except (FileNotFoundError, NotADirectoryError):
        return None, b""
    except OSError as exc:
        raise SettingsError(f"can't read {path} ({exc.strerror or exc})", SHUT) from exc
    try:
        return text_in(data).replace("\r\n", "\n"), data
    except UnicodeDecodeError as exc:
        raise SettingsError(f"{path} {not_utf8(exc)}", "save it as UTF-8, then run again") from exc


def step_prerequisites(run: Run, manifest: Manifest) -> None:
    missing = [(cmd, hint) for cmd, hint in manifest.check_commands.items() if not programs.find(cmd)]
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
    needed = fragment_keys(vault, manifest) - BUILTIN_PLACEHOLDERS
    if section is None:
        fields = sorted(({f for values in manifest.hosts.values() for f in values} | needed) - BUILTIN_PLACEHOLDERS)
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
    from erudition import access_plan

    try:
        read = access_plan._manifest_text(vault)
    except (access_plan.AccessCliError, UnicodeError) as exc:
        run.fail("host", str(exc), "run erudition bootstrap again")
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
    text = read.text
    if section is None:
        if text and not text.endswith("\n"):
            text += "\n"
        name = key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _toml_string(key)
        new = text + "\n" + "\n".join([f"[hosts.{name}]", *lines]) + "\n"
    else:
        inserted = _insert_into_section(text, key, lines)
        if inserted is None:
            run.fail("host", f"can't find the [hosts.{key}] header to add {', '.join(answers)}",
                     f"add them to [hosts.{key}] in {DEFAULT_MANIFEST_PATH} by hand")
            return manifest
        new = inserted
    try:
        access_plan.write_manifest(vault, new, read.digest)
    except (access_plan.AccessCliError, OSError) as exc:
        run.fail("host", str(exc), "run erudition bootstrap again")
        return manifest
    run.done("host", action.replace("add", "added", 1))
    return Vault(vault).manifest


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
    while end > start + 1 and rows[end - 1].lstrip()[:1] in ("", "#"):
        end -= 1
    return "\n".join(rows[:end] + lines + rows[end:])


def user_config_path(home: Path) -> Path:
    return home / ".config" / "erudition" / "erudition.toml"


def read_user_config(home: Path) -> dict | None:
    """<home>'s user config, None when there is none. Raises SettingsError for
    one that can't be read or isn't valid."""
    path = user_config_path(home)
    text, _ = text_and_bytes(path)
    return None if text is None else _toml(path, text)


def _toml(path: Path, text: str) -> dict:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise SettingsError(f"{path} isn't valid TOML ({exc})", "fix it by hand, then run again") from exc


def user_config(home: Path) -> dict:
    """<home>'s user config; empty when it is missing or can't be read."""
    try:
        return read_user_config(home) or {}
    except SettingsError:
        return {}


def step_user_config(run: Run, vault: Path) -> None:
    """<home>/.config/erudition/erudition.toml gets `vault_path`; any other
    keys already in it are kept.
    """
    path = user_config_path(run.home)
    line = f"vault_path = {_toml_string(vault.as_posix())}"
    try:
        current, was = text_and_bytes(path)
        old = _toml(path, current or "").get("vault_path")
    except SettingsError as exc:
        run.fail("user config", exc.reason, exc.fix)
        return
    if current is None:
        new = line + "\n"
    elif re.search(r"^vault_path\s*=.*$", current, re.MULTILINE):
        new = re.sub(r"^vault_path\s*=.*$", lambda _: line, current, count=1, flags=re.MULTILINE)
    else:
        new = line + "\n" + current
    if new == current:
        run.same("user config", f"{path} already points at the vault")
    elif run.dry_run:
        run.plan("user config", f"write vault_path to {path}", [f"vault_path: {f'{old} → ' if old else ''}{vault.as_posix()}"])
    else:
        run.write("user config", path, new, was, f"{path} points at {vault}")


MCP_COMMAND = ["erudition"]


def mcp_entry(folder: Path, name: str) -> dict | None:
    """The user-scope entry `name` from <folder>/.claude.json, where Claude
    Code keeps it: the home folder, or the config folder when
    CLAUDE_CONFIG_DIR is set."""
    entry = (read_json(folder / ".claude.json").get("mcpServers") or {}).get(name)
    return entry if isinstance(entry, dict) else None


def mcp_ok(entry: dict | None, env: dict[str, str]) -> bool:
    return (
        entry is not None
        and [entry.get("command"), *(entry.get("args") or [])] == MCP_COMMAND
        and (entry.get("env") or {}) == env
    )


def step_mcp(run: Run, folder: Path, env: dict[str, str], name: str) -> None:
    """Register Erudition as a user-scope MCP server named `[bootstrap]
    mcp_name` (default `erudition`). The personal one has no env block: the
    server finds the vault through the user config. A scope's (a non-empty
    `env`) is kept in its config folder and carries `env`.
    """
    entry = mcp_entry(folder, name)
    command = " ".join(MCP_COMMAND)
    action = f"replace the old {name} entry" if entry is not None else f"add {name}"
    if env:
        scoped = f" with ERUDITION_SCOPE={env['ERUDITION_SCOPE']}"
        same, plan = f"{name} runs {command}{scoped}", f"{action} under {folder}"
        retry = "install Claude Code, then run erudition bootstrap --scope again"
        done = f"{'replaced' if entry is not None else 'added'} {name}{scoped}"
    else:
        same, plan = f"{name} already runs {command}", f"{action}: claude mcp add -s user {name} -- {command}"
        retry = "install Claude Code, then run erudition bootstrap again"
        done = f"added {name}" if entry is None else f"replaced the old {name} entry"
    if mcp_ok(entry, env):
        run.same("mcp", same)
        return
    claude = programs.find("claude")
    if claude is None:
        run.fail("mcp", "claude not found", retry)
        return
    if run.dry_run:
        run.plan("mcp", plan)
        return
    if entry is not None:
        removed = run.claude(claude, "mcp", "remove", "-s", "user", name)
        if removed.returncode != 0:
            run.fail("mcp", f"claude mcp remove failed: {_first_line(removed)}", f"remove {name} by hand")
            return
    # platform: claude's -e takes several values, so the server name must come before it
    env_args = [arg for key, value in env.items() for arg in ("-e", f"{key}={value}")]
    added = run.claude(claude, "mcp", "add", "-s", "user", name, *env_args, "--", *MCP_COMMAND)
    if added.returncode != 0:
        run.fail("mcp", f"claude mcp add failed: {_first_line(added)}", "add it by hand")
    else:
        run.done("mcp", done)


def step_claude_md(run: Run, vault: Path, rel: str) -> None:
    """<home>/.claude/CLAUDE.md becomes an import of the vault's global
    CLAUDE.md (plus @RTK.md when RTK has installed one next to it).
    """
    if not (vault / rel).is_file():
        run.fail("CLAUDE.md", f"{rel} is not in the vault", "add it or fix [bootstrap] claude_md_import")
        return
    target = claude_md_text(run.home, vault, rel)
    path = run.home / ".claude" / "CLAUDE.md"
    try:
        current, was = text_and_bytes(path)
    except SettingsError as exc:
        run.fail("CLAUDE.md", exc.reason, exc.fix)
        return
    if current == target:
        run.same("CLAUDE.md", "already imports the vault's CLAUDE.md")
    elif run.dry_run:
        run.plan("CLAUDE.md", f"{'back up and ' if was else ''}write {path} as an import of {rel}", text_changes(current, target))
    else:
        run.write("CLAUDE.md", path, target, was, f"imports {rel}")


def claude_md_text(home: Path, vault: Path, rel: str) -> str:
    """What <home>/.claude/CLAUDE.md should hold: an import of the vault's
    file, plus @RTK.md when RTK has installed one next to it.
    """
    text = f"@{vault.as_posix()}/{rel}\n"
    if (home / ".claude" / "RTK.md").is_file():
        text += "@RTK.md\n"
    return text


def step_skills(run: Run, vault: Path, rel: str) -> None:
    """Link <home>/.claude/skills/<name> to each skill folder in the vault, so
    skills keep their bare names (no plugin prefix). A real folder already
    there is moved to skills/.bak/<name>-<stamp> first; skills that aren't in
    the vault are never touched.
    """
    source = vault / rel
    if not source.is_dir():
        run.fail("skills", f"{rel} is not in the vault", "add it or fix [bootstrap] skills_dir")
        return
    names = [folder.name for folder in sorted(source.iterdir()) if folder.is_dir()]
    link_skills(run, source, run.home / ".claude" / "skills", names, rel, scoped=False)


def link_skills(run: Run, source: Path, skills_home: Path, names: Sequence[str], rel: str, scoped: bool) -> None:
    """Link <skills_home>/<name> to <source>/<name> for each name. The
    personal run stops at the first link it can't make; a scope's goes on,
    and also drops its links into `source` for skills not in `names`."""
    linked, kept, removed, moved = [], [], [], []
    for name in names:
        folder, link = source / name, skills_home / name
        if not folder.is_dir():
            run.fail("skills", f"{name} is not in {rel}", "add it to the vault or drop it from the scope's skills")
        elif _points_at(link, folder):
            kept.append(name)
        elif run.dry_run:
            linked.append(name)
            if link.exists() and not _is_link(link):
                moved.append(link)
        else:
            try:
                skills_home.mkdir(parents=True, exist_ok=True)
                if _is_link(link):
                    _remove_link(link)
                elif link.exists():
                    aside = skills_home / ".bak" / f"{name}-{run.stamp}"
                    aside.parent.mkdir(exist_ok=True)
                    shutil.move(str(link), str(aside))
                    moved.append(aside)
                _make_link(link, folder)
            except OSError as exc:
                run.fail("skills", f"can't link {name}: {exc}", f"link {link} → {folder} by hand")
                if scoped:
                    continue
                return
            linked.append(name)
    if not run.dry_run:
        run.backups.extend(moved)
    if scoped and skills_home.is_dir():
        for link in sorted(skills_home.iterdir()):
            if link.name in names or not _is_link(link):
                continue
            if _under_vault(os.path.realpath(link), Path(os.path.realpath(source))):
                if not run.dry_run:
                    _remove_link(link)
                removed.append(link.name)
    if linked or removed:
        verbs = ("link", "remove") if run.dry_run else ("linked", "removed")
        detail = ", ".join(f"{verb} " + ", ".join(done) for verb, done in zip(verbs, (linked, removed), strict=True) if done)
        if run.dry_run:
            run.plan("skills", detail, [f"the folder {link.name} that is there now goes to {skills_home / '.bak'}" for link in moved])
        else:
            run.done("skills", detail)
    else:
        run.same("skills", f"{len(kept)} already linked")


_PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")


def step_settings(run: Run, vault: Path, host: dict[str, str], rel: str) -> None:
    """Deep-merge the vault's settings fragment into <home>/.claude/settings.json.

    Placeholders are `{vault_path}`, `{home}`, and any key of this host's
    manifest section (e.g. `{projects_root}`), all with forward slashes.
    """
    path = run.home / ".claude" / "settings.json"
    try:
        fragment = filled_fragment(run.home, vault, rel, host)
        current, was = settings_and_bytes(path)
    except SettingsError as exc:
        run.fail("settings", exc.reason, exc.fix)
        return
    merged = _merge(current, fragment)
    if merged == current:
        run.same("settings", "already include the vault's fragment")
    elif run.dry_run:
        run.plan("settings", f"{'back up and ' if was else ''}merge {rel} into {path}", settings_changes(current, merged))
    else:
        run.write("settings", path, _dumps(merged), was, f"merged {rel}")


def hook_command(hook: str, name: str | None = None) -> str:
    """What runs a hook of Erudition, as account `name`: the whole command of
    a hook in settings.json, but for the two of `_NETS`."""
    return f"erudition hook {hook}" + (f" --scope {name}" if name else "")


REPO_HOOKS = (
    ("SessionStart", "erudition hook repo-start", 300),
    ("Stop", "erudition hook repo-stop", 900),
    ("UserPromptSubmit", "erudition hook prompt", 10),
)
"""(event, command, timeout in seconds) of the personal account's hooks in
every repo. The first two's timeouts are more than the waits and git limits of
one run add up to (erudition/syncing.py), so Claude Code never kills git
half-way through a merge; the prompt's hook asks git one short question at
most."""


def with_repo_hooks(settings: dict, wanted: bool) -> dict:
    """`settings` with REPO_HOOKS as bootstrap writes them, each there once,
    or with none; every other hook stays. Equal to `settings` when they
    already are. Raises SettingsError when its hooks have another shape."""
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict) or any(not isinstance(hooks.get(event, []), list) for event, _, _ in REPO_HOOKS):
        raise SettingsError("the hooks in settings.json aren't in Claude Code's form", "fix them by hand, then run again")
    out = dict(hooks)
    for event, command, timeout in REPO_HOOKS:
        entry = {"type": "command", "command": command, "timeout": timeout}
        found = [hook for group in out.get(event, []) for hook in _group_hooks(group) if _runs(hook, command)]
        if found == ([entry] if wanted else []):
            continue
        groups = [kept for group in out.pop(event, []) if (kept := _group_without(group, command)) is not None]
        if wanted:
            groups.append({"hooks": [entry]})
        if groups:
            out[event] = groups
    if out == hooks:
        return settings
    merged = {**settings, "hooks": out}
    if not out:
        del merged["hooks"]
    return merged


def _group_hooks(group: object) -> list:
    inner = group.get("hooks") if isinstance(group, dict) else None
    return inner if isinstance(inner, list) else []


def _runs(hook: object, command: str) -> bool:
    return isinstance(hook, dict) and hook.get("command") == command


def _group_without(group: object, command: str) -> object | None:
    """The hook group without `command`; None when nothing else was in it."""
    inner = _group_hooks(group)
    kept = [hook for hook in inner if not _runs(hook, command)]
    if not isinstance(group, dict) or len(kept) == len(inner):
        return group
    return dict(group, hooks=kept) if kept else None


def step_repo_hooks(run: Run, wanted: bool) -> None:
    """The three hooks of a personal session in any repo, in
    <home>/.claude/settings.json: two sync the vault, and the first and the
    prompt's name what the project's note declares. Taken out when the
    manifest says `repo_hooks = false`."""
    path = run.home / ".claude" / "settings.json"
    try:
        current, was = settings_and_bytes(path)
        if not isinstance(current, dict):
            raise SettingsError(f"{path} isn't a JSON object", "fix it by hand, then run again")
        new = with_repo_hooks(current, wanted)
    except SettingsError as exc:
        run.fail("hooks", exc.reason, exc.fix)
        return
    *others, last = (command.rsplit(" ", 1)[-1] for _, command, _ in REPO_HOOKS)
    names = f"{', '.join(others)} and {last}"
    if new == current:
        run.same("hooks", f"{names} already in place" if wanted else "repo_hooks is off in the manifest")
    elif run.dry_run:
        run.plan("hooks", f"{'add' if wanted else 'remove'} {names} in {path}")
    else:
        run.write("hooks", path, _dumps(new), was, f"{'added' if wanted else 'removed'} {names}")


MERGE_GUARD_COMMAND = hook_command("git-guard")
MERGE_GUARDS = {"merge_guard": (review.MERGE_MATCHER, "the MCP merge tools"), "powershell_guard": ("PowerShell", "the PowerShell tool")}
"""The personal account's git-guard by the step that adds it: its matcher and
what that takes. The one on Bash comes from the vault's settings fragment."""


def _takes_powershell(matcher: object) -> bool:
    """Whether Claude Code runs a group with this matcher for its PowerShell
    tool: a name, a list of names or, with any other character in it, a
    JavaScript regex. No for a regex that Python may read otherwise."""
    if matcher in (None, "", "*"):
        return True
    if not isinstance(matcher, str) or re.search(r"\\|\(\?[^:=!]", matcher):
        return False
    if re.fullmatch(r"[\w\-, |]+", matcher, re.ASCII):
        return "PowerShell" in re.split(" *[|,] *", matcher)
    try:
        return re.search(matcher, "PowerShell") is not None
    except re.error:
        return False


def with_merge_guard(settings: dict, step: str = "merge_guard") -> dict:
    """`settings` with the git-guard of `step` among its PreToolUse hooks;
    equal to `settings` when a group already runs it on each of those calls.
    Raises SettingsError when its hooks have another shape."""
    matcher, _ = MERGE_GUARDS[step]
    hooks = settings.get("hooks", {})
    groups = hooks.get("PreToolUse", []) if isinstance(hooks, dict) else None
    if not isinstance(groups, list) or any(not isinstance(value, list) for value in hooks.values()):
        raise SettingsError("the hooks in settings.json aren't in Claude Code's form", "fix them by hand, then run again")
    if any(isinstance(g, dict) and (g.get("matcher") == matcher or matcher == "PowerShell" and _takes_powershell(g.get("matcher")))
           and any(_runs(hook, MERGE_GUARD_COMMAND) and "if" not in hook for hook in _group_hooks(g)) for g in groups):
        return settings
    guard = {"matcher": matcher, "hooks": [{"type": "command", "command": MERGE_GUARD_COMMAND}]}
    return {**settings, "hooks": {**hooks, "PreToolUse": [*groups, guard]}}


def step_merge_guard(run: Run, step: str) -> None:
    """The git-guard of `step` in <home>/.claude/settings.json."""
    tools = MERGE_GUARDS[step][1]
    path = run.home / ".claude" / "settings.json"
    try:
        current, was = settings_and_bytes(path)
        if not isinstance(current, dict):
            raise SettingsError(f"{path} isn't a JSON object", "fix it by hand, then run again")
        new = with_merge_guard(current, step)
    except SettingsError as exc:
        run.fail(step, exc.reason, exc.fix)
        return
    if new == current:
        run.same(step, f"git-guard already checks {tools}")
    elif run.dry_run:
        run.plan(step, f"add git-guard on {tools} in {path}")
    else:
        run.write(step, path, _dumps(new), was, f"added git-guard on {tools}")


class SettingsError(Exception):
    """The settings fragment or a settings.json can't be used: `reason`, and
    the `fix` to print."""

    def __init__(self, reason: str, fix: str):
        self.reason, self.fix = reason, fix


_MAX_NESTING = 100


def _json(text: str):
    """What the JSON `text` holds. Raises ValueError, also for lists and
    objects nested deeper than a settings file needs and Python can walk."""
    try:
        data = json.loads(text.removeprefix("\ufeff"))
    except RecursionError as exc:
        raise ValueError("nested too deep") from exc
    level = [data]
    for _ in range(_MAX_NESTING):
        level = [kid for value in level if isinstance(value, (dict, list))
                 for kid in (value.values() if isinstance(value, dict) else value)]
        if not level:
            return data
    raise ValueError("nested too deep")


def current_settings(path: Path):
    """What the settings.json at `path` holds; {} when it is missing or empty."""
    return settings_and_bytes(path)[0]


def settings_and_bytes(path: Path) -> tuple[Any, bytes]:
    """`current_settings` and the bytes that say it."""
    text, data = text_and_bytes(path)
    try:
        return _json(text) if text else {}, data
    except ValueError as exc:
        raise SettingsError(f"{path} isn't valid JSON ({exc})", "fix it by hand, then run again") from exc


def _dumps(settings: dict) -> str:
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def text_changes(before: str | None, after: str) -> list[str]:
    """How much of a file goes. No line is told, since it may hold anything."""
    old, new = (before or "").splitlines(), after.splitlines()
    kept = sum(block.size for block in difflib.SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks())
    gone = f", {len(old) - kept} of the {len(old)} that are there taken out" if old else ""
    return [f"lines: {len(new) - kept} added{gone}"]


def settings_changes(before: object, after: dict, account: str | None = None) -> list[str]:
    """What a person can judge the change of a settings file by: its keys, the
    tools of its permission rules, its hooks. No value is told, which may be a
    secret, and no other account."""
    old, new = (_leaves(settings) if isinstance(settings, dict) else {} for settings in (before, after))
    rules = {key: (old.pop(key, []), new.pop(key)) for key in list(new) if key.startswith("permissions.") and isinstance(new[key], list)
             and isinstance(old.get(key, []), list)}
    return [*_told("keys", old, new), *(line for key, (had, has) in rules.items() for line in _entry_changes(key, had, has)),
            *_told("hooks", _hooks_by_name(before, account), _hooks_by_name(after, account))]


def _told(what: str, old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    how = {"added": [name for name in new if name not in old],
           "changed": [name for name in new if name in old and new[name] != old[name]],
           "taken out": [name for name in old if name not in new]}
    return [f"{what} {done}: {', '.join(names)}" for done, names in how.items() if names]


def _leaves(settings: dict, above: str = "") -> dict[str, Any]:
    """Each value under the keys that lead to it, but for the hooks."""
    out: dict[str, Any] = {}
    for key, value in settings.items():
        if isinstance(value, dict):
            out |= _leaves(value, f"{above}{key}.") if above or key != "hooks" else {}
        else:
            out[f"{above}{key}"] = value
    return out


def _entry_changes(name: str, old: list, new: list) -> list[str]:
    added, gone = [one for one in new if one not in old], [one for one in old if one not in new]
    said = [f"{len(added)} added ({', '.join(dict.fromkeys(map(_in_short, added)))})"] if added else []
    said += [f"{len(gone)} taken out"] if gone else []
    return [f"{name}: {', '.join(said)}"] if said else []


def _in_short(rule: object) -> str:
    """A permission rule's tool, and the program when that comes first."""
    match = re.fullmatch(r"([A-Z][A-Za-z]{2,19})(?:\((.*)\))?", rule, re.DOTALL) if isinstance(rule, str) else None
    if match is None:
        return "…"
    tool, what = match.groups()
    if what in (None, "*"):
        return match[0]
    program = re.match(r"[a-z][a-z.-]{0,14}(?=[ :])", what) if tool in ("Bash", "PowerShell") else None
    return f"{tool}({program[0]} …)" if program else f"{tool}(…)"


_CALLS = {review.MERGE_MATCHER: "the MCP merge tools", "PowerShell": "the PowerShell tool", threads.MATCHER: "T3 Code's threads", "Bash": "Bash",
          "Edit|Write|NotebookEdit": "edits"}


def _hooks_by_name(settings: object, account: str | None) -> dict[str, list[object]]:
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    out: dict[str, list[object]] = {}
    for event, groups in hooks.items() if isinstance(hooks, dict) else []:
        for group in groups if isinstance(groups, list) else []:
            for hook in _group_hooks(group):
                command = hook.get("command") if isinstance(hook, dict) else None
                ours = re.search(r"\berudition hook ([a-z-]+)(?: --scope[ =]([\w-]+))?", command) if isinstance(command, str) else None
                if ours is None:
                    name = f"what isn't Erudition's on {event}"
                elif ours[2] != account:
                    name = "what runs Erudition for no account or for another"
                else:
                    name = f"{ours[1]} on {_CALLS.get(str(group.get('matcher')), event)}"
                out.setdefault(name, []).append(hook)
    return out


def filled_fragment(home: Path, vault: Path, rel: str, host: dict[str, str]) -> dict:
    """The vault's settings fragment with its placeholders filled for this machine."""
    text, _ = text_and_bytes(vault / rel)
    if text is None:
        raise SettingsError(f"{rel} is not in the vault", "add it or fix [bootstrap] settings_fragment")
    try:
        fragment = _json(text)
    except ValueError as exc:
        raise SettingsError(f"{rel} isn't valid JSON ({exc})", f"fix {rel}") from exc

    values = {key: str(value).replace("\\", "/") for key, value in host.items()}
    values.setdefault("vault_rule", vault_rule(vault))
    values.update(vault_path=vault.as_posix(), home=home.as_posix())
    undefined = sorted(_placeholders(fragment) - values.keys())
    if undefined:
        names = ", ".join("{" + name + "}" for name in undefined)
        raise SettingsError(f"{names} not defined for host {host_key()}",
                            f"run erudition bootstrap (it asks), or add it to [hosts.{host_key()}] in {DEFAULT_MANIFEST_PATH}")
    return _fill(fragment, values)


BUILTIN_PLACEHOLDERS = {"vault_path", "home", "vault_rule"}


# platform: Claude Code (2.1.356) reads a rule's path as a gitignore pattern, but gitignore's backslash fails in it.
_AS_ITSELF = {"[": "[[]", "?": "[>-@]", "*": "[)-+]", "\\": "[[-^]", " ": "[ ]"}


def vault_rule(vault: Path | str, windows: bool | None = None) -> str:
    """The vault in Claude Code's permission-rule form: an absolute path
    written `//path`, with a Windows drive as a lowercase first segment
    (`D:\\GitHub\\my-notes` → `//d/GitHub/my-notes`, `/Users/me/my-notes` → `//Users/me/my-notes`),
    and a sign that means something in such a rule as a range around it, which
    matches the sign and at most its neighbours. With a backslash before it
    `?` would match nothing, a backslash itself would be gone, and a folder
    named `*` would match every other one."""
    return re.sub(r"[\\*?\[]|(?<=/) | (?=/|$)", lambda sign: _AS_ITSELF.get(sign[0], sign[0]), _rule_path(vault, windows))


def _rule_path(vault: Path | str, windows: bool | None = None) -> str:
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
        return _placeholders(_json(text_and_bytes(vault / rel)[0] or ""))
    except (SettingsError, ValueError):
        return set()


def _placeholders(value) -> set[str]:
    """The placeholders in the strings and keys of a JSON value. Its JSON
    text holds each string's letters, digits, `_` and braces as they are,
    and no brace of JSON's own is followed by a letter."""
    return set(_PLACEHOLDER.findall(json.dumps(value)))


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
            result = capture([programs.require("cmd", programs.of_windows()), "/c", "mklink", "/J", str(link), str(target)], timeout=30)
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


def _first_line(result) -> str:
    return ((result.stderr or result.stdout or "").strip().splitlines() or ["unknown error"])[0]


_NEEDS_ESCAPING = re.compile(r"[\x00-\x1f\x7f]")


def _toml_string(value: str) -> str:
    """`value` as a TOML string on one line. TOML takes no control character
    as it is, but for a tab."""
    if "'" not in value and not _NEEDS_ESCAPING.search(value):
        return f"'{value}'"
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + _NEEDS_ESCAPING.sub(lambda m: f"\\u{ord(m.group()):04x}", escaped) + '"'


Hook = tuple[str, str | None, str]
"""The event, the matcher of the tools it is for, and the name."""
SCOPE_HOOKS: tuple[Hook, ...] = (
    ("SessionStart", None, "session-start"),
    ("Stop", None, "stop"),
    ("SessionEnd", None, "session-end"),
    ("PreToolUse", "Bash", "git-guard"),
    ("PreToolUse", "PowerShell", "git-guard"),
    ("PreToolUse", review.MERGE_MATCHER, "git-guard"),
    ("PreToolUse", "Edit|Write|NotebookEdit", "ticket-gate"),
    ("PostToolUse", threads.MATCHER, "thread-filter"),
    ("UserPromptSubmit", None, "prompt"),
)
NEW_HOOKS = (("PreToolUse", "PowerShell", "git-guard"),)
"""Those of SCOPE_HOOKS that an account set up by an earlier version lacks
until `bootstrap` runs for it again. Doctor warns of them and fails nothing:
an upgrade takes no version whose doctor fails more than that of the one in
use. A hook joins both lists."""


def scope_config_dir(home: Path, home_overridden: bool, raw: str | None) -> Path | None:
    """An account's Claude config folder on this machine, from the manifest's
    `raw` value. With --home, a `~` in it means that home."""
    if not raw:
        return None
    if home_overridden and (raw == "~" or raw.startswith(("~/", "~\\"))):
        return home / raw[2:]
    return Path(raw).expanduser()


def shell_scope(manifest: Manifest, home: Path, home_overridden: bool) -> str | None:
    """The scope whose config folder CLAUDE_CONFIG_DIR names, or None."""
    current = os.environ.get("CLAUDE_CONFIG_DIR")
    if not current:
        return None
    host = host_key()
    for name, account in manifest.access.accounts.items():
        folder = scope_config_dir(home, home_overridden, account.host_config_dirs.get(host) or account.config_dir)
        if name != access.PERSONAL and folder is not None and access.same_folder(folder, Path(current)):
            return name
    return None


@dataclass(frozen=True)
class Scope:
    """An account as the scope steps of `bootstrap` and `doctor` take it
    (`approved_scope`). Paths are vault-relative, forward slashes, no
    trailing slash."""

    name: str
    notes: tuple[str, ...]
    vault_path: Path
    shared: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    claude_md: str | None = None
    config_dir: str | None = None

    def writable(self, rel: str | Path) -> bool:
        """True only under a `notes` folder, as written and with links followed."""
        clean = access.normalise(rel)
        if not clean or not _under_any(clean, self.notes):
            return False
        vault = self.vault_path.resolve()
        try:
            return _under_any((vault / clean).resolve().relative_to(vault).as_posix(), self.notes)
        except (OSError, ValueError, RuntimeError):
            return False

    def projects(self, projects_root: str = access.DEFAULT_PROJECTS_NOTES) -> list[str]:
        """Project note names the scope may log to: every writable
        `<dir>/<dir>.md` with `type: project`, one or two folders below the
        projects root, whose name no note outside the scope's `notes` folders
        shares (a Log line names its project by `[[name]]` only, so a shared
        name would let the scope see and resolve the other note's lines).
        Read from disk on every call."""
        found = [Path(note).stem for note in access._project_notes(self.vault_path, projects_root) if self.writable(note)]
        if not found:
            return found
        taken = {stem for rel, stem in access._notes(self.vault_path) if not _under_any(rel, self.notes)}
        return [name for name in found if access.folded(name) not in taken]


def _under_any(rel: str, entries: tuple[str, ...]) -> bool:
    return any(path_under(rel, entry) for entry in entries)


def approved_scope(vault: Path, manifest: Manifest, name: str) -> Scope | str:
    """Account `name` as the approved lock grants it, in the shape the
    scope steps take: zones it may write are `notes`, zones it may only read
    are `shared`, and its config folder is this host's. A string is the
    refusal: a lock problem or an unknown account."""
    lock = access.load_lock(vault)
    if isinstance(lock, access.LockProblem):
        detail = f" ({lock.detail})" if lock.detail else ""
        return f"{access.LOCK_PATH} is {lock.kind}{detail}; nothing is set up until access is approved"
    account = lock.accounts.get(name)
    if account is None or name == access.PERSONAL:
        known = ", ".join(sorted(a for a in lock.accounts if a != access.PERSONAL)) or "(none approved)"
        return f"unknown account {name!r}. Approved accounts: {known}"
    notes = [e for g in account.grants if "write" in g.allow for e in lock.zones[g.zone].notes]
    shared = [e for g in account.grants if "write" not in g.allow and "read" in g.allow
              for e in lock.zones[g.zone].notes if e not in notes]
    return Scope(
        name, tuple(dict.fromkeys(notes)), vault, tuple(dict.fromkeys(shared)), account.skills, account.claude_md,
        account.host_config_dirs.get(host_key()) or account.config_dir,
    )


def scope_refusal(name: str) -> str:
    return (
        f"Refused: this shell is scope '{name}'; run 'erudition bootstrap --scope {name}' "
        "from the personal account (a shell without CLAUDE_CONFIG_DIR)."
    )


Shell = Literal["sh", "powershell"]

_NETS: dict[str, dict[Shell, str]] = {
    "git-guard": {
        "sh": """trap : INT; trap 'exit 2' 0; exec 3>&1; e=$(exec @RUN@ 2>&1 >&3); case $?$e in 0*) trap - 0;; 2*BLOCKED*) ;; *) echo "@SAID@" >&2;; esac; """
              """[ -z "$e" ] || printf "%s\\n" "$e" >&2""",
        "powershell": "try { @RUN@ } catch { }; if ($LASTEXITCODE -in 0, 2) { exit $LASTEXITCODE }; "
                      """[Console]::Error.WriteLine("@SAID@"); exit 2""",
    },
    "thread-filter": {
        "sh": """n=@NOTE@; trap : INT; trap 'printf "%s\\n" "$n"; exit 0' 0; o=$(exec @RUN@) && case $o in {*) n=$o;; esac""",
        "powershell": "try { $o = @RUN@ } catch { }; if ($LASTEXITCODE -ne 0 -or -not ($o -like '{*')) { $o = @NOTE@ }; $o; exit 0",
    },
}
"""The hooks of an account whose own failure would let through what they are
there to stop, and what catches it, whatever of Erudition is broken or
missing. Claude Code runs a command unless its `git-guard` ends with 2, and
shows a whole answer unless its `thread-filter` ends with 0 and prints JSON.
Claude Code puts this text in front of each refusal, so it is short; sh keeps
back what the guard writes to stderr, so that a traceback comes last, and
traps INT, since bash else ends as its child does when that is interrupted."""

_NEVER_ANSWERED: dict[str, dict[str, str]] = {"git-guard": {"onFailure": "block"}}
"""What Claude Code, from 2.1.295 on, makes of a hook that it ends for taking
too long or whose shell is killed, which no command can catch: it refuses the
command. It can hide no answer that way, so the filter has none."""

UNCHECKED = (
    "Erudition couldn't check this command, so it is refused. The user has to run erudition doctor --scope {name} in a terminal of their own, "
    "and if that doesn't help, to close every session and run uv tool install --force --no-cache erudition-mcp, then erudition upgrade."
)

# platform: Claude Code (2.1.356) runs hooks in Git Bash, and in Windows PowerShell where it finds none. Other places than
# platform: these it finds by the first git on the PATH alone, which is not the same one in each terminal.
GIT_BASH = (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe")


def _shell_here() -> Shell:
    return "powershell" if sys.platform == "win32" and not any(map(os.path.isfile, GIT_BASH)) else "sh"


def scope_hook(hook: str, name: str, shell: Shell | None = None) -> dict:
    """An account's hook as `bootstrap` writes it into settings.json, for the
    shell that Claude Code runs it with here. PowerShell is asked for by name,
    since the command isn't one for the Git Bash that may be installed later."""
    run = hook_command(hook, name)
    if hook not in _NETS:
        return {"type": "command", "command": run}
    shell = shell or _shell_here()
    note = shlex.quote(launcher.NOTE) if shell == "sh" else "'" + launcher.NOTE.replace("'", "''") + "'"
    command = _NETS[hook][shell].replace("@RUN@", run).replace("@SAID@", UNCHECKED.format(name=name)).replace("@NOTE@", note)
    return {"type": "command", "command": command} | _NEVER_ANSWERED.get(hook, {}) | ({"shell": "powershell"} if shell == "powershell" else {})


def _written(hook: object) -> tuple[str, str] | None:
    """Which hook of which account this one of a settings.json is, in any form
    that a version of Erudition wrote it in; None for every other. Whoever
    changes a form keeps the one before it here: `bootstrap` else adds a
    second hook beside it."""
    command = hook.get("command") if isinstance(hook, dict) else None
    named = re.search(r"erudition hook ([a-z-]+) --scope ([a-z0-9-]+)", command) if isinstance(command, str) else None
    if named is None:
        return None
    what, name = named.groups()
    forms = [hook_command(what, name), *(scope_hook(what, name, shell)["command"] for shell in get_args(Shell))]
    return (what, name) if command in forms else None


def _is_as_written_here(hook: dict, wanted: dict) -> bool:
    return hook | wanted == hook and (hook.get("shell") or "bash") == wanted.get("shell", "bash")


def scope_hooks_missing(settings: dict, name: str, older_too: bool = False) -> list[Hook]:
    """The SCOPE_HOOKS these settings don't run as scope `name`, or run on
    other tools: an upgrade changes no settings by itself. With `older_too`
    those as well that they run in another form than `scope_hook`'s."""
    hooks = settings.get("hooks")
    hooks = hooks if isinstance(hooks, dict) else {}

    def runs(event: str, matcher: str | None, hook: str) -> bool:
        wanted, groups = scope_hook(hook, name), hooks.get(event)
        return any(
            isinstance(group, dict) and (group.get("matcher") or None) == matcher
            and any(_written(one) == (hook, name) and (not older_too or _is_as_written_here(one, wanted)) for one in _group_hooks(group))
            for group in (groups if isinstance(groups, list) else []))

    return [one for one in SCOPE_HOOKS if not runs(*one)]


def _renewed(hooks: dict, name: str) -> dict:
    """`hooks` with those of account `name` in the form of `scope_hook`, each in
    its old place, and once where a group has it in two forms: a version from
    before the net adds its own beside it."""

    def renewed(inner: list) -> list:
        out: list = []
        for hook in inner:
            written = _written(hook)
            if written is None or written[1] != name:
                out.append(hook)
            elif not any(_written(one) == written for one in out):
                wanted = scope_hook(*written)
                kept = {key: value for key, value in hook.items() if key != "shell"}
                out.append(hook if _is_as_written_here(hook, wanted) else kept | wanted)
        return out

    return {event: [dict(group, hooks=renewed(group["hooks"])) if _group_hooks(group) else group for group in groups]
            if isinstance(groups, list) else groups for event, groups in hooks.items()}


def scope_hooks(name: str) -> dict:
    hooks: dict[str, list] = {}
    for event, matcher, hook in SCOPE_HOOKS:
        group: dict = {"hooks": [scope_hook(hook, name)]}
        if matcher:
            group = {"matcher": matcher, **group}
        hooks.setdefault(event, []).append(group)
    return hooks


def scope_settings(current: dict, vault: Path, scope: Scope, fragment: dict) -> dict:
    """`current` with the vault's own Read/Edit rules and vault folders
    dropped (old hand-written rules; the whole-vault deny stays), then the
    scope fragment, the generated hooks and empty attribution merged in. Any
    `erudition hook` command without this scope's `--scope` is dropped: it
    would run in personal mode. `permissions.deny` is `denyrules`' to write."""
    cleaned = json.loads(json.dumps(current))
    deny = [f"{tool}({rule}/**)" for rule in (vault_rule(vault), _rule_path(vault)) for tool in ("Read", "Edit")]
    perms = cleaned.get("permissions")
    if isinstance(perms, dict):
        for key in ("deny", "allow", "ask"):
            if isinstance(perms.get(key), list):
                perms[key] = [r for r in perms[key] if r in deny or not _vault_rule_entry(r, vault)]
        if isinstance(perms.get("additionalDirectories"), list):
            perms["additionalDirectories"] = [
                d for d in perms["additionalDirectories"] if not (isinstance(d, str) and _under_vault(d, vault))
            ]
    cleaned = _merge(cleaned, fragment)
    if isinstance(cleaned.get("hooks"), dict):
        cleaned["hooks"] = _renewed(cleaned["hooks"], scope.name)
    merged = _merge(cleaned, {"hooks": scope_hooks(scope.name), "attribution": {"commit": "", "pr": ""}})
    if isinstance(merged.get("hooks"), dict):
        merged["hooks"] = _without_unscoped_hooks(merged["hooks"], scope.name)
    return merged


def unscoped_hook_commands(hooks: dict, name: str) -> list[str]:
    """The `erudition hook` commands in `hooks` that don't run as scope `name`."""
    found = []
    for groups in hooks.values() if isinstance(hooks, dict) else []:
        for group in groups if isinstance(groups, list) else []:
            inner = group.get("hooks") if isinstance(group, dict) else None
            for hook in inner if isinstance(inner, list) else []:
                if _unscoped_erudition_hook(hook, name):
                    found.append(hook["command"])
    return found


def _unscoped_erudition_hook(hook: object, name: str) -> bool:
    written = _written(hook)
    if written is not None:
        return written[1] != name
    command = hook.get("command") if isinstance(hook, dict) else None
    return (
        isinstance(command, str)
        and re.match(r"\s*erudition\s+hook\b", command) is not None
        and re.search(rf"--scope[ =]{re.escape(name)}(?:\s|$)", command) is None
    )


def _without_unscoped_hooks(hooks: dict, name: str) -> dict:
    out: dict = {}
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            out[event] = groups
            continue
        kept = []
        for group in groups:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                inner = [h for h in group["hooks"] if not _unscoped_erudition_hook(h, name)]
                if not inner:
                    continue
                group = dict(group, hooks=inner)
            kept.append(group)
        if kept:
            out[event] = kept
    return out


def _vault_rule_entry(rule: object, vault: Path) -> bool:
    match = re.fullmatch(r"(Read|Edit)\((.*)\)", rule) if isinstance(rule, str) else None
    return match is not None and (_under_vault(match[2], vault) or f"{match[2]}/".startswith(f"{vault_rule(vault)}/"))


def _comparable(path: str) -> str:
    text = path.replace("\\", "/").strip().lstrip("/")
    text = re.sub(r"^([A-Za-z]):(?=/|$)", r"\1", text)
    return text.casefold() if os.name == "nt" or sys.platform == "darwin" else text


def _under_vault(path: str, vault: Path) -> bool:
    mine, root = _comparable(path), _comparable(vault.as_posix())
    return mine == root or mine.startswith(root + "/")


def _led_to_another(vault: Path, name: str, config_dir: Path) -> str:
    """Which file of `name` a link leads into another account's config folder,
    or "". A lock that went away since `approved_scope` is step_scope_deny's to tell."""
    lock = access.load_lock(vault)
    if isinstance(lock, access.LockProblem):
        return ""
    try:
        for file in ("CLAUDE.md", "settings.json"):
            access.refuse_anothers(lock, name, host_key(), config_dir / file)
    except access.AnothersFile as exc:
        return str(exc)
    return ""


def run_scope(r: Run, vault: Path, manifest: Manifest, name: str) -> int:
    scope = approved_scope(vault, manifest, name)
    if isinstance(scope, str):
        r.fail("scope", f"Refused: {scope}", "run `erudition access approve` as the personal account")
        return 1
    config_dir = scope_config_dir(r.home, r.home_overridden, scope.config_dir)
    if config_dir is None:
        r.fail("scope", f"account {name} has no config_dir", f"add config_dir to [accounts.{name}]")
        return 1
    r.config_dir = config_dir
    if led_away := _led_to_another(vault, name, config_dir):
        r.fail("scope", f"Refused: {led_away}", "remove the link")
        return 1
    r.same("scope", f"{name} → {config_dir}")

    step_prerequisites(r, manifest)
    if not r.dry_run:
        config_dir.mkdir(parents=True, exist_ok=True)
    step_scope_claude_md(r, vault, manifest, scope, config_dir)
    rel = manifest.bootstrap.skills_dir
    if rel:
        link_skills(r, vault / rel, config_dir / "skills", scope.skills, rel, scoped=True)
    elif scope.skills:
        r.fail("skills", "the manifest has no [bootstrap] skills_dir", "add it")
    else:
        r.same("skills", "none listed")
    step_scope_settings(r, vault, manifest, scope, config_dir, manifest.current_host()[1] or {})
    step_mcp(r, config_dir, scope_mcp_env(vault, name), manifest.bootstrap.mcp_name)

    _summary(r, next_step=None)
    _scope_next_steps(config_dir, name)
    return 1 if r.failed else 0


def _render_scope_claude_md(vault: Path, manifest: Manifest, scope: Scope) -> str | None:
    """`scope`'s CLAUDE.md, or None when it sets no claude_md or the template
    is missing: the template with {scope}, {Scope}, {notes}, {shared},
    {projects} and {vault} filled; other braces stay. The scope's projects
    are looked up in the note interface's projects folder, else 01-Projects,
    as the MCP server does."""
    from erudition.interface import InterfaceError

    template = _read(vault / scope.claude_md) if scope.claude_md else None
    if template is None:
        return None
    try:
        interface = Vault.with_manifest(vault, manifest).interface
    except InterfaceError:
        interface = None
    projects_root = interface.folders.projects.strip("/") if interface else "01-Projects"
    root = projects_root + "/"
    top = next(
        (entry[len(root):] for entry in scope.notes if entry.startswith(root) and "/" not in entry[len(root):]),
        scope.name.capitalize(),
    )
    values = {
        "scope": scope.name,
        "Scope": top,
        "notes": "\n".join(f"- {entry}" for entry in scope.notes),
        "shared": "\n".join(f"- {entry}" for entry in scope.shared) or "- none",
        "projects": ", ".join(sorted(scope.projects(projects_root))) or "none",
        "vault": vault.as_posix(),
    }
    return re.sub(
        r"(?<!\{)\{(scope|Scope|notes|shared|projects|vault)\}(?!\})",
        lambda m: values[m.group(1)],
        template,
    )


def render_scope_claude_md(vault: Path, manifest: Manifest, account: str) -> str | None:
    """What `bootstrap --scope <account>` renders into the account's
    CLAUDE.md, from the approved lock. None when the account sets no
    claude_md, its template is missing, or the lock isn't valid and approved."""
    scope = approved_scope(vault, manifest, account)
    return None if isinstance(scope, str) else _render_scope_claude_md(vault, manifest, scope)


def missing_scope_template(vault: Path, manifest: Manifest, account: str) -> str | None:
    """The account's claude_md template path when the approved lock names one
    that isn't in the vault, else None."""
    spec = approved_scope(vault, manifest, account)
    if isinstance(spec, str) or not spec.claude_md or _read(vault / spec.claude_md) is not None:
        return None
    return spec.claude_md


def scope_claude_md_path(vault: Path, account: str) -> Path | None:
    """The account's CLAUDE.md on this host, found the way the deny rules
    find its settings.json (`access.account_config_dir` on the approved lock),
    or None when the lock isn't valid or the folder isn't on this host. Raises
    `access.AnothersFile` for one that leads into another account's folder."""
    lock = access.load_lock(vault)
    if isinstance(lock, access.LockProblem):
        return None
    folder = access.account_config_dir(lock, account, host_key())
    if folder is None or not folder.is_dir():
        return None
    access.refuse_anothers(lock, account, host_key(), folder / "CLAUDE.md")
    return folder / "CLAUDE.md"


def refresh_scope_claude_md(vault: Path, manifest: Manifest, account: str) -> bool:
    """Re-render the account's CLAUDE.md and write it, atomically, only when
    the render differs from the file; returns whether it wrote. Comparing the
    render (no fingerprint) also catches a template edit or a new project
    folder a pull brought. A hand edit is overwritten, as bootstrap does."""
    path = scope_claude_md_path(vault, account)
    if path is None:
        return False
    text = render_scope_claude_md(vault, manifest, account)
    if text is None or _read(path) == text:
        return False
    write_atomic(vault, path, text, newline="\n")
    return True


def step_scope_claude_md(r: Run, vault: Path, manifest: Manifest, scope: Scope, config_dir: Path) -> None:
    rel = scope.claude_md
    if not rel:
        r.same("CLAUDE.md", "the scope sets no claude_md")
        return
    try:
        text = _render_scope_claude_md(vault, manifest, scope)
    except UnicodeDecodeError as exc:
        r.fail("CLAUDE.md", f"{rel} {not_utf8(exc)}", "save it as UTF-8, then run again")
        return
    if text is None:
        r.fail("CLAUDE.md", f"{rel} is not in the vault", "add it or fix claude_md in [accounts]")
        return
    path = config_dir / "CLAUDE.md"
    try:
        current, was = text_and_bytes(path)
    except SettingsError as exc:
        r.fail("CLAUDE.md", exc.reason, exc.fix)
        return
    if current == text:
        r.same("CLAUDE.md", f"already rendered from {rel}")
    elif r.dry_run:
        r.plan("CLAUDE.md", f"{'back up and ' if was else ''}render {rel} into {path}", text_changes(current, text))
    else:
        r.write("CLAUDE.md", path, text, was, f"rendered from {rel}")


def scope_fragment_rel(manifest: Manifest) -> str:
    """The vault-relative scope settings fragment: `settings.scope.json` beside
    the personal fragment, else in `System/Global-Claude-Setup`."""
    personal = manifest.bootstrap.settings_fragment
    return f"{Path(personal).parent.as_posix() if personal else 'System/Global-Claude-Setup'}/settings.scope.json"


def step_scope_settings(r: Run, vault: Path, manifest: Manifest, scope: Scope, config_dir: Path, host: dict) -> None:
    rel = scope_fragment_rel(manifest)
    path = config_dir / "settings.json"
    try:
        fragment = filled_fragment(r.home, vault, rel, host) if (vault / rel).is_file() else {}
        current, was = settings_and_bytes(path)
    except SettingsError as exc:
        r.fail("settings", exc.reason, exc.fix)
        return
    merged = scope_settings(current, vault, scope, fragment)
    if merged == current:
        r.same("settings", "hooks and fragment already in place")
    elif r.dry_run:
        r.plan("settings", f"{'back up and ' if was else ''}update {path}", settings_changes(current, merged, scope.name))
    else:
        r.write("settings", path, _dumps(merged), was, f"scope hooks{', ' + rel if fragment else ''}")
    step_scope_deny(r, vault, scope.name, path, current)


def step_scope_deny(r: Run, vault: Path, name: str, path: Path, current: dict) -> None:
    """The account's deny rules, from the approved lock (`denyrules`), written
    into the settings.json at `path`; a dry run compares them with `current`,
    what that file holds."""
    from erudition import denyrules

    lock = access.load_lock(vault)
    if not isinstance(lock, access.AccessTable):
        r.fail("deny", f"{access.LOCK_PATH} is {lock.kind}", "run `erudition access approve` as the personal account")
        return
    host = host_key()
    if r.dry_run:
        have = (current.get("permissions") or {}).get("deny") or []
        wanted = denyrules.deny_rules(lock, name, vault, host)
        missing = [rule for rule in wanted if rule not in have]
        known = denyrules._spelled(denyrules._by_settings(denyrules._read_json(denyrules.record_path(vault, name))), path)
        stale = denyrules._owned(known.get(str(path), {}), have) & set(have) - set(wanted)
        if missing:
            r.plan("deny", f"add {len(missing)} rule(s) to {path}", [
                "they close the vault's folder, and the repos and conversations that the account has no grant for"])
        if stale:
            r.plan("deny", f"take {len(stale)} rule(s) out of {path}", ["the approved lock no longer asks for them"])
        if not missing and not stale:
            r.same("deny", "rules match the approved lock")
        return
    try:
        changes = denyrules.regenerate_account(vault, lock, name, path, denyrules.lock_sha(lock), host)
    except denyrules.DenyRulesError as exc:
        r.fail("deny", str(exc), "fix the file by hand, then run again")
        return
    except OSError as exc:
        r.fail("deny", str(exc), "run it again")
        return
    if changes:
        added = sum(1 for c in changes if c.added)
        r.done("deny", f"{added} added, {len(changes) - added} removed, from the approved lock")
    else:
        r.same("deny", "rules match the approved lock")


def scope_mcp_env(vault: Path, name: str) -> dict[str, str]:
    return {"ERUDITION_SCOPE": name, "ERUDITION_VAULT_PATH": vault.as_posix()}


def login_of(config_dir: Path) -> dict | None:
    """What Claude Code says of the login in this config folder; None when it
    can't say."""
    claude = programs.find("claude")
    if claude is None:
        return None
    # platform: `claude auth status` (2.1.356) prints its JSON and then ends with 1 for a folder that nobody is logged in to.
    try:
        said = json.loads(capture([claude, "auth", "status"], claude_env(None, config_dir)).stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return said if isinstance(said, dict) and isinstance(said.get("loggedIn"), bool) else None


def _scope_next_steps(config_dir: Path, name: str) -> None:
    # platform: asked about a folder that it never used, Claude Code makes one of its own there.
    login = login_of(config_dir) if (config_dir / ".claude.json").is_file() else {"loggedIn": False}
    log_in = "Log in" if login else "Log in, if this account isn't yet"
    command = f'$env:CLAUDE_CONFIG_DIR="{config_dir}"; claude' if os.name == "nt" else f'CLAUDE_CONFIG_DIR="{config_dir}" claude'
    steps = [
        *([] if login and login["loggedIn"] else [f"{log_in}: {command}   then /login"]),
        f"T3 Code: add a provider with driver Claude, a display name (e.g. Claude {name}) and CLAUDE_CONFIG_DIR path {config_dir}",
        f"Check it: erudition doctor --scope {name}",
    ]
    print("\nNext steps (bootstrap does not do these):")
    for number, step in enumerate(steps, 1):
        print(f"  {number}. {step}")


def _find_vault(args, run: Run) -> tuple[Path | None, str]:
    """The vault and where it came from: --vault, else the current folder when
    it passes the same test as the vault check (a manifest, or an Obsidian
    vault), else the vault this machine is configured for
    (ERUDITION_VAULT_PATH, else `vault_path` from the user config), else ask."""
    if args.vault:
        return Path(args.vault).resolve(), ""
    if not_a_vault(Path.cwd(), configured_manifest_path(run.home)) is None:
        return Path.cwd().resolve(), ""
    raw = os.environ.get("ERUDITION_VAULT_PATH") or user_config(run.home).get("vault_path")
    if isinstance(raw, str) and raw:
        return Path(raw).expanduser().resolve(), " (configured)"
    if run.yes:
        return None, ""
    answer = run.ask("Vault path: ").strip()
    return (Path(answer).expanduser().resolve() if answer else None), ""


def configured_manifest_path(home: Path) -> str:
    """`manifest_path` from <home>'s user config, else the default."""
    value = user_config(home).get("manifest_path")
    return value if isinstance(value, str) and value else DEFAULT_MANIFEST_PATH


def not_a_vault(path: Path, manifest_path: str = DEFAULT_MANIFEST_PATH) -> str | None:
    """Why `path` can't be a vault, or None. A vault holds the manifest (at
    `manifest_path` or the default path) or an Obsidian `.obsidian/` folder;
    this catches a parent folder typed by mistake (say the projects root),
    which would otherwise be written to the user config and pass every
    check, since a missing manifest is valid."""
    if not os.path.isdir(path):
        return f"{path} is not a folder"
    if any((path / rel).is_file() for rel in (manifest_path, DEFAULT_MANIFEST_PATH)) or (path / ".obsidian").is_dir():
        return None
    return f"{path} has neither {manifest_path} nor .obsidian/: not a vault"


def vault_manifest(fail: Callable[[str, str, str], object], vault: Path | None, home: Path, missing: str,
                   bad: str) -> Manifest | None:
    """The vault's manifest, or None after one `vault` fail: no vault (fix
    `missing`) or a user config that can't say which, not a vault or not this
    account's to open (fix `bad`), or a manifest that doesn't load."""
    if vault is None:
        try:
            read_user_config(home)
        except SettingsError as exc:
            fail("vault", exc.reason, exc.fix)
        else:
            fail("vault", "no vault found", missing)
        return None
    why = cli.why_not_opened(vault) or not_a_vault(vault, configured_manifest_path(home))
    if why:
        fail("vault", why, bad)
        return None
    from erudition import denyrules

    path = vault / DEFAULT_MANIFEST_PATH
    try:
        return denyrules.when_free(lambda: Vault(vault).manifest, path)
    except ManifestError as exc:
        fail("vault", str(exc), f"fix {DEFAULT_MANIFEST_PATH}")
    except OSError as exc:
        fail("vault", f"can't read {path} ({exc.strerror or exc})", SHUT)
    return None


def _if_set(r: Run, step: str, value: object, apply: Callable[..., None], *args: object) -> None:
    """Apply a step to the value the manifest's [bootstrap] table sets for it."""
    if value:
        apply(r, *args, value)
    else:
        r.same(step, "not enabled in the manifest")


def run(argv: list[str], ask: Callable[[str], str] = input) -> int:
    parser = argparse.ArgumentParser(prog="erudition bootstrap")
    parser.add_argument("--vault", help="the vault to set up (default: the current folder, else the configured vault)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    parser.add_argument("--yes", action="store_true", help="never prompt")
    parser.add_argument("--home", help="use this folder instead of the home folder")
    parser.add_argument("--scope", help="set up this scope's Claude config folder instead of the personal one")
    args = parser.parse_args(argv)

    home = Path(args.home).resolve() if args.home else Path.home()
    r = Run(home, bool(args.home), args.dry_run, args.yes, ask)

    vault, origin = _find_vault(args, r)
    fix = "pass --vault <path> or run from the vault folder"
    manifest = vault_manifest(r.fail, vault, home, fix, fix)
    if vault is None or manifest is None:
        return 1
    r.same("vault", f"{vault}{origin}")
    if args.scope:
        return run_scope(r, vault, manifest, args.scope)
    in_scope = shell_scope(manifest, home, r.home_overridden)
    if in_scope:
        print(scope_refusal(in_scope))
        return 1

    step_prerequisites(r, manifest)
    manifest = step_host(r, vault, manifest)
    step_user_config(r, vault)
    setup = manifest.bootstrap
    _if_set(r, "mcp", setup.mcp and setup.mcp_name, step_mcp, home, {})
    _if_set(r, "CLAUDE.md", setup.claude_md_import, step_claude_md, vault)
    _if_set(r, "skills", setup.skills_dir, step_skills, vault)
    _if_set(r, "settings", setup.settings_fragment, step_settings, vault, manifest.current_host()[1] or {})
    step_repo_hooks(r, setup.repo_hooks)
    for step in MERGE_GUARDS:
        step_merge_guard(r, step)

    _summary(r)
    return 1 if r.failed else 0


def _summary(run: Run, next_step: str | None = "Next: run `erudition doctor`.") -> None:
    print()
    if run.dry_run:
        print("Dry run: nothing was changed.")
    elif run.changed:
        print("Changed: " + ", ".join(run.changed) + ".")
    elif not run.failed:
        print("Nothing to change: this machine is already set up.")
    if run.failed:
        print("Not everything was done: put right what is marked ❌ above, then run it again.")
    for path in run.backups:
        print(f"Backup: {path}")
    if next_step:
        print(next_step)
