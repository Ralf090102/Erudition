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

import argparse
from pathlib import Path

from erudition import access_cli


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="erudition scope", description="Add, show or export an account (aliases of `erudition access`).")
    sub = parser.add_subparsers(dest="action", required=True)
    p_add = sub.add_parser("add", help="add an account with its own professional zone and folders")
    p_add.add_argument("name")
    p_add.add_argument("--config-dir", help="its Claude config folder (default ~/.claude-<name>/.claude)")
    p_add.add_argument("--vault")
    p_show = sub.add_parser("show", help="alias of `erudition access show <name>`")
    p_show.add_argument("name")
    p_show.add_argument("--vault")
    p_export = sub.add_parser("export", help="alias of `erudition access export professional/<name> <out>`")
    p_export.add_argument("name")
    p_export.add_argument("--out", required=True)
    p_export.add_argument("--vault")
    args = parser.parse_args(argv)

    def dispatch(vault: Path) -> str:
        if args.action == "add":
            return access_cli.scope_add(vault, args.name, args.config_dir)
        if args.action == "show":
            return access_cli.show(vault, args.name)
        return access_cli.export(vault, f"professional/{args.name}", Path(args.out))

    return access_cli._run(dispatch, args.vault)
