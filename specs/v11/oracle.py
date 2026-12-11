"""v11's black-box oracle: the surface a user or an MCP client sees.

    python specs/v11/oracle.py write   # record into specs/v11/oracle/
    python specs/v11/oracle.py check   # exit 1 and a diff when anything differs
    python specs/v11/oracle.py strings # every string constant gone or new since the recording (always exit 0)

Records the MCP tools (name, description, input schema) and, for every
`erudition` command and each of its subcommands, `--help`'s output and exit
code. Run it without CLAUDE_CONFIG_DIR (`env -u CLAUDE_CONFIG_DIR ...`): the
personal-only commands refuse in a work account's shell.
"""

from __future__ import annotations

import difflib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

OUT = Path(__file__).parent / "oracle"


def tools(env: dict[str, str]) -> str:
    code = (
        "import asyncio, json\n"
        "from erudition import server\n"
        "tools = asyncio.run(server.mcp.list_tools())\n"
        "print(json.dumps([{'name': t.name, 'description': t.description, 'schema': t.inputSchema}"
        " for t in sorted(tools, key=lambda t: t.name)], indent=1, sort_keys=True, ensure_ascii=False))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=120, check=True)
    return done.stdout


def help_of(args: list[str], env: dict[str, str]) -> str:
    done = subprocess.run([sys.executable, "-m", "erudition", *args, "--help"], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=60)
    prog = re.escape(Path(sys.executable).name)
    text = f"$ erudition {' '.join(args)} --help\nexit {done.returncode}\n--- stdout\n{done.stdout}--- stderr\n{done.stderr}"
    return re.sub(rf"{prog} -m erudition", "erudition", text)


def subcommands(text: str) -> list[str]:
    found = re.search(r"\{([a-z0-9_,-]+)\}", text)
    return found.group(1).split(",") if found else []


def strings() -> str:
    """Every string constant in erudition/ that is not a docstring, with the
    literal parts of f-strings, sorted, one per line with its count. A
    message that changes shows up here even when no test asserts it."""
    import ast
    from collections import Counter

    seen: Counter[str] = Counter()
    for path in sorted((Path(__file__).parents[2] / "erudition").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        prose = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    prose.add(id(first.value))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose:
                if node.value.strip():
                    seen[node.value] += 1
    return "".join(f"{count}\t{text!r}\n" for text, count in sorted(seen.items()))


def record() -> dict[str, str]:
    from erudition.cli import COMMANDS

    with tempfile.TemporaryDirectory() as tmp:
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_PROJECT_DIR")}
        env.update(ERUDITION_VAULT_PATH=tmp, HOME=tmp, USERPROFILE=tmp, COLUMNS="100", PYTHONIOENCODING="utf-8")
        out = {"tools.json": tools(env), "top.txt": help_of([], env)}
        for command in COMMANDS:
            if command == "hook":
                continue
            top = help_of([command], env)
            parts = [top]
            for sub in subcommands(top):
                parts.append(help_of([command, sub], env))
            out[f"{command}.txt"] = "\n".join(parts)
    return out


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    recorded_strings = OUT.parent / "strings.txt"
    if mode == "strings":
        before = recorded_strings.read_text(encoding="utf-8") if recorded_strings.is_file() else ""
        diff = [line for line in difflib.unified_diff(before.splitlines(True), strings().splitlines(True),
                                                      "recorded", "now", n=0) if line[:1] in "+-" and line[:3] not in ("+++", "---")]
        sys.stdout.writelines(diff)
        print(f"strings: {sum(d[0] == '-' for d in diff)} gone or fewer, {sum(d[0] == '+' for d in diff)} new or more")
        return 0
    now = record()
    if mode == "write":
        recorded_strings.write_text(strings(), encoding="utf-8", newline="\n")
        OUT.mkdir(exist_ok=True)
        for stale in OUT.glob("*"):
            if stale.name not in now:
                stale.unlink()
        for name, text in now.items():
            (OUT / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {len(now)} files to {OUT}")
        return 0
    bad = 0
    for name in sorted(set(now) | {p.name for p in OUT.glob("*")}):
        before = (OUT / name).read_text(encoding="utf-8") if (OUT / name).is_file() else ""
        after = now.get(name, "")
        if before != after:
            bad += 1
            sys.stdout.writelines(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                                       f"recorded/{name}", f"now/{name}"))
    print("oracle: identical" if not bad else f"oracle: {bad} file(s) differ")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
