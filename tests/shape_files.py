"""The evidence that shows what the page's documents look like. Its JSON
examples are cut from `tests/fixtures/page/`, so none can drift from the code.
A version that changes a document shows it in its own evidence: an example
there stands for the one of the same name in an older file."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

SPECS = Path(__file__).parents[1] / "specs"
_EXAMPLE = re.compile(r"(<!-- example: (?P<name>[a-z ,']+) -->\n```json\n)(?P<body>(?:(?!```).)*?)(\n?```)", re.DOTALL)


def hold(files: list[str], examples: dict[str, object]) -> None:
    """The newest of each example in `files`, oldest first, is what
    `examples` has. `PAGE_FIXTURES=write` writes them in."""
    texts = {file: (SPECS / file).read_text(encoding="utf-8") for file in files}
    newest = {found["name"]: file for file, text in texts.items() for found in _EXAMPLE.finditer(text)}
    made = {name: json.dumps(value, indent=1, ensure_ascii=False) for name, value in examples.items()}
    if os.environ.get("PAGE_FIXTURES") == "write":
        for file, text in texts.items():
            written = _EXAMPLE.sub(lambda m: f"{m[1]}{made[m['name']]}\n```" if newest[m["name"]] == file else m[0], text)  # noqa: B023
            if written != text:
                (SPECS / file).write_text(written, encoding="utf-8", newline="\n")
        return
    told = {found["name"]: found["body"].removesuffix("\n") for file, text in texts.items() for found in _EXAMPLE.finditer(text)}
    assert told == made
