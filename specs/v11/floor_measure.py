"""The incompressible parts of `erudition/` (ticket 14, "Why not 100x").

    uv run python specs/v11/floor_measure.py

Counts, on the code as it stands:
- the MCP tools: each `@mcp.tool` function's signature and docstring lines (the tools' interface, frozen);
- user-visible strings: string constants (and f-string literal parts) inside `print(...)`, `raise ...(...)`,
  `return` values, `r.fail/ok/info/warn(...)` and `_err(...)` calls, with the code lines that hold them;
- the argparse surface: `add_argument`, `add_parser`, `add_subparsers` calls and their lines;
- `# platform:` comments (each marks a branch an external behaviour forces);
- the code lines of `erudition/` after `ruff format` (the metric), from `measure.py`.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "specs" / "v11"))

MESSAGE_CALLS = {"print", "_err", "fail", "ok", "info", "warn", "Refusal", "ManifestError", "ValueError",
                 "EruditionConfigError", "ScopeError", "SystemExit"}


def _strings(node: ast.AST) -> list[ast.Constant]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _lines(nodes: list[ast.AST]) -> set[int]:
    out: set[int] = set()
    for n in nodes:
        out.update(range(n.lineno, (n.end_lineno or n.lineno) + 1))
    return out


def measure() -> dict[str, int]:
    tool_lines = 0
    tools = 0
    message_lines: set[tuple[str, int]] = set()
    message_chars = 0
    argparse_lines: set[tuple[str, int]] = set()
    platform = 0
    for path in sorted((ROOT / "erudition").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        platform += text.count("# platform:")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and any(ast.unparse(d) == "mcp.tool()" for d in node.decorator_list):
                tools += 1
                body_start = node.body[0]
                doc = ast.get_docstring(node) is not None
                end = body_start.end_lineno if doc else body_start.lineno - 1
                tool_lines += (end or node.lineno) - node.lineno + 1
            carriers: list[ast.AST] = []
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                if name in MESSAGE_CALLS:
                    carriers = list(node.args) + [k.value for k in node.keywords]
                if name in {"add_argument", "add_parser", "add_subparsers", "add_mutually_exclusive_group"}:
                    argparse_lines.update((path.name, n) for n in _lines([node]))
            elif isinstance(node, ast.Return) and node.value is not None:
                carriers = [node.value]
            for carrier in carriers:
                found = _strings(carrier)
                if found:
                    message_chars += sum(len(s.value) for s in found)
                    message_lines.update((path.name, n) for n in _lines(found))
    return {
        "mcp_tools": tools,
        "mcp_tool_signature_and_docstring_lines": tool_lines,
        "lines_holding_user_visible_strings": len(message_lines),
        "user_visible_string_characters": message_chars,
        "argparse_lines": len(argparse_lines),
        "platform_branches": platform,
    }


if __name__ == "__main__":
    for key, value in measure().items():
        print(f"{key:42} {value}")
