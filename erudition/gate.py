"""`erudition hook ticket-gate`: a PreToolUse hook (matcher
`Edit|Write|NotebookEdit`) for the /ticket workflow. No code edits in a
project until its current version has a signed-off plan.

A project is any first-level folder under this machine's `projects_root`
(the `[hosts.<key>]` section of the vault's machine manifest). It is gated
unless it's on the manifest's `[ticket_gate] exempt` list, and an exempt
project is gated again once it has a specs/ folder (an existing project opts
in by running /ticket). In a gated project, edits are allowed while some
specs/v*/plan.md has status building or maintenance. Once the latest version
is done, edits to existing files pass (polish) and new files are blocked
(likely a new feature). Planning files (ALLOWED_PREFIXES, ALLOWED_FILES) are
always editable. With no projects_root for this machine, nothing is gated.
A file in a linked worktree of a project is gated under the project's name,
by the plans in the worktree's own checkout.
"""

from __future__ import annotations

import glob
import os
import re
import sys
from pathlib import Path

OPEN_STATUSES = {"building", "maintenance"}
ALLOWED_PREFIXES = ("specs/", ".claude/", "docs/")
ALLOWED_FILES = {"context.md", "claude.md", "agents.md"}

BLOCK = 2
ALLOW = 0


def _settings() -> tuple[str | None, set[str], str]:
    """(projects_root, exempt names lowercased, where the exempt list lives)."""
    from erudition.config import load_config
    from erudition.manifest import load_manifest

    config = load_config()
    manifest = load_manifest(config.vault_path, config.manifest_path)
    _, section = manifest.current_host()
    root = (section or {}).get("projects_root")
    exempt = {name.lower() for name in manifest.ticket_gate_exempt}
    where = f"[ticket_gate] exempt in {config.vault_path / config.manifest_path}"
    return root, exempt, where


def _case_insensitive(platform: str | None = None) -> bool:
    """Windows and macOS default filesystems ignore case; Linux's don't."""
    return (platform or sys.platform) in ("win32", "darwin")


def _norm(path: str) -> str:
    absolute = os.path.abspath(path)
    return absolute.casefold() if _case_insensitive() else absolute


def project_of(root: str, path: str) -> tuple[str, str, str] | None:
    """(project_dir, project name, path inside it with forward slashes), or None."""
    root_n = _norm(root).rstrip(os.sep)
    absolute = os.path.abspath(path)
    if not _norm(absolute).startswith(root_n + os.sep):
        return None
    rel = absolute[len(root_n) + 1 :]
    name, _, rest = rel.partition(os.sep)
    if not rest:
        return None
    return os.path.join(root, name), name, rest.replace(os.sep, "/")


def plan_statuses(project_dir: str) -> list[tuple[str, str]]:
    """(version, status) per `specs/v*/plan.md`, in numeric version order
    (v10 after v2): the last entry is the latest version."""
    out = []
    for plan in glob.glob(os.path.join(project_dir, "specs", "v*", "plan.md")):
        try:
            with open(plan, encoding="utf-8") as f:
                text = f.read(2000)
        except OSError:
            text = ""
        m = re.search(r"^status:\s*(\S+)", text, re.MULTILINE)
        version = os.path.basename(os.path.dirname(plan))
        out.append((version, m.group(1).lower() if m else "unknown"))
    out.sort(key=lambda vs: int(re.sub(r"\D", "", vs[0]) or 0))
    return out


def check(hook_input: dict) -> tuple[int, str]:
    """(exit code, stderr message) for one PreToolUse call. On a done version,
    edits to existing files pass as polish; a new file is the tripwire for a
    new feature sneaking in."""
    tool_input = hook_input.get("tool_input")
    if not isinstance(tool_input, dict):
        return ALLOW, ""
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str) or not path:
        return ALLOW, ""

    root, exempt, exempt_where = _settings()
    if not root:
        return ALLOW, ""
    from erudition.worktree import in_projects_root

    judged, worktree = in_projects_root(path, root)
    found = project_of(root, str(judged))
    if not found:
        return ALLOW, ""
    project_dir, name, rel = found
    if worktree is not None and Path(os.path.normpath(path)).relative_to(worktree).as_posix() == rel:
        project_dir = str(worktree)
    has_specs = os.path.isdir(os.path.join(project_dir, "specs"))
    if name.lower() in exempt and not has_specs:
        return ALLOW, ""
    rel_key = rel.casefold() if _case_insensitive() else rel
    if rel_key.startswith(ALLOWED_PREFIXES) or rel_key.casefold() in ALLOWED_FILES:
        return ALLOW, ""

    statuses = plan_statuses(project_dir)
    if any(s in OPEN_STATUSES for _, s in statuses):
        return ALLOW, ""

    latest = statuses[-1] if statuses else None
    if latest and latest[1] == "done":
        if Path(path).exists():
            return ALLOW, ""
        return BLOCK, (
            f"TICKET GATE: {name} {latest[0]} is done, and this creates a new file ({rel}). "
            "If this is a new feature or a substantial change, add it to specs/backlog.md and invoke "
            "the `ticket` skill to plan the next version. If it is polish, ask the user; on their word, "
            f"set {latest[0]}'s plan.md to `status: maintenance`."
        )

    if latest is None:
        state = f"{name} has no version plan yet."
    else:
        state = f"{name} {latest[0]} is still {latest[1]}."
    return BLOCK, (
        f"TICKET GATE: {state} Code edits wait until the version's plan is signed off. "
        "Invoke the `ticket` skill to plan it. Only on the user's explicit word: add the project to "
        f"{exempt_where} to opt it out."
    )
