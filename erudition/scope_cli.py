"""`erudition scope`: the v5 commands, kept as aliases through 0.7.x.

    erudition scope add <Name> [--config-dir PATH] [--vault PATH]
    erudition scope show <name> [--vault PATH]
    erudition scope export <name> --out DIR [--vault PATH]

`add` is `access_cli.scope_add`: an account `<name>`, a
`professional/<name>` zone and read on `shared/reference`. `show` is
`erudition access show <name>`; `export` is
`erudition access export professional/<name> DIR`.
"""

from __future__ import annotations

from pathlib import Path

from erudition.access_cli import Commands, export, run_commands, scope_add, show

_OPTIONS: dict[str, dict] = {
    "--config-dir": {"help": "its Claude config folder (default ~/.claude-<name>/.claude)"},
    "--out": {"required": True, "type": Path},
}
_COMMANDS: Commands = {
    "add": (scope_add, "name --config-dir --vault", "add an account with its own professional zone and folders"),
    "show": (lambda vault, name: show(vault, name), "name --vault", "alias of `erudition access show <name>`"),
    "export": (
        lambda vault, name, out: export(vault, f"professional/{name}", out),
        "name --out --vault",
        "alias of `erudition access export professional/<name> <out>`",
    ),
}


def run(argv: list[str]) -> int:
    description = "Add, show or export an account (aliases of `erudition access`)."
    return run_commands("erudition scope", description, _COMMANDS, _OPTIONS, argv)
