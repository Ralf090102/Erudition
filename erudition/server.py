"""
Erudition MCP Server
Exposes a configured markdown vault to an MCP-compatible agent (Claude Code,
Claude Desktop, or any other MCP client).

Generalizes eru-mcp's hardcoded-to-one-vault pattern: the vault path, the
memory-type taxonomy, and write durability are config-driven instead of
baked into this file. See erudition/config.py for resolution order.
"""

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from erudition.config import EruditionConfigError, load_config
from erudition.git_utils import commit_write

try:
    _config = load_config()
except EruditionConfigError as exc:
    raise SystemExit(f"Erudition failed to start: {exc}") from exc

VAULT_PATH = _config.vault_path

mcp = FastMCP("erudition")


def _resolve(path: str) -> Path:
    """Resolve a vault-relative path and ensure it stays inside the vault."""
    resolved = (VAULT_PATH / path).resolve()
    if not str(resolved).startswith(str(VAULT_PATH.resolve())):
        raise ValueError(f"Path escapes vault: {path}")
    return resolved


def _note_to_vault_path(full_path: Path) -> str:
    """Convert absolute path to vault-relative string."""
    return str(full_path.relative_to(VAULT_PATH)).replace("\\", "/")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def read_note(path: str) -> str:
    """
    Read the contents of a note in the vault.

    Args:
        path: Vault-relative path, e.g. "03-Resources/Claude/Claude-Code-Overview.md"
    """
    target = _resolve(path)
    if not target.exists():
        return f"Note not found: {path}"
    if not target.suffix == ".md":
        return f"Not a markdown file: {path}"
    return target.read_text(encoding="utf-8")


@mcp.tool()
def list_notes(folder: str = "") -> str:
    """
    List all markdown notes in a vault folder (recursive).

    Args:
        folder: Vault-relative folder path. Empty string lists the entire vault.
    """
    base = _resolve(folder) if folder else VAULT_PATH
    if not base.exists():
        return f"Folder not found: {folder}"

    notes = sorted(base.rglob("*.md"))
    # Exclude .obsidian internals
    notes = [n for n in notes if ".obsidian" not in n.parts]

    if not notes:
        return "No notes found."

    lines = [_note_to_vault_path(n) for n in notes]
    return "\n".join(lines)


@mcp.tool()
def search_notes(query: str, folder: str = "") -> str:
    """
    Search note contents for a query string (case-insensitive).
    Returns matching file paths and the lines that matched.

    Args:
        query: Text to search for
        folder: Limit search to this vault-relative folder (optional)
    """
    base = _resolve(folder) if folder else VAULT_PATH
    if not base.exists():
        return f"Folder not found: {folder}"

    results = []
    query_lower = query.lower()

    for note_path in sorted(base.rglob("*.md")):
        if ".obsidian" in note_path.parts:
            continue
        try:
            content = note_path.read_text(encoding="utf-8")
        except Exception:
            continue

        matches = [
            f"  L{i+1}: {line.strip()}"
            for i, line in enumerate(content.splitlines())
            if query_lower in line.lower()
        ]
        if matches:
            vault_rel = _note_to_vault_path(note_path)
            results.append(f"{vault_rel}\n" + "\n".join(matches))

    if not results:
        return f"No matches found for: {query}"

    return f"Found {len(results)} note(s) matching '{query}':\n\n" + "\n\n".join(results)


@mcp.tool()
def write_note(path: str, content: str, overwrite: bool = False) -> str:
    """
    Write a note to the vault.

    Args:
        path: Vault-relative path, e.g. "00-Inbox/my-idea.md"
        content: Full markdown content to write
        overwrite: If False (default), refuses to overwrite an existing note
    """
    target = _resolve(path)
    if not path.endswith(".md"):
        return "Error: path must end with .md"

    existed = target.exists()
    if existed and not overwrite:
        return f"Note already exists: {path}. Pass overwrite=True to replace it."

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    result = f"Written: {path}"
    if _config.auto_commit:
        action = "overwrite" if existed else "write"
        warning = commit_write(VAULT_PATH, path, action)
        if warning:
            result += f" ({warning})"
    return result


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
