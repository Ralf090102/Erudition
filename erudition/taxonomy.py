"""Memory-type taxonomy for Erudition vaults.

Generalizes the four-type taxonomy (`user` / `feedback` / `project` / `reference`)
that previously lived only as CLAUDE.md prose into a structured, tool-readable
schema. A vault's `erudition.toml` can override or extend these types; a vault
that defines none keeps this default taxonomy unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MemoryType:
    name: str
    description: str


DEFAULT_TAXONOMY: dict[str, MemoryType] = {
    "user": MemoryType(
        name="user",
        description=(
            "Information about the user's role, goals, responsibilities, and knowledge — "
            "used to tailor future behavior to who the user is."
        ),
    ),
    "feedback": MemoryType(
        name="feedback",
        description=(
            "Guidance the user has given about how to approach work, both corrections and "
            "confirmed approaches — used to avoid repeating mistakes or re-litigating settled calls."
        ),
    ),
    "project": MemoryType(
        name="project",
        description=(
            "Ongoing work, goals, decisions, and context within a project that isn't otherwise "
            "derivable from the code or git history — used to understand the motivation behind requests."
        ),
    ),
    "reference": MemoryType(
        name="reference",
        description=(
            "Pointers to where information lives in external systems — used to know where to "
            "look for up-to-date information outside the vault."
        ),
    ),
}


def load_taxonomy(raw: dict | None) -> dict[str, MemoryType]:
    """Build a taxonomy from a config file's `[taxonomy.*]` table, or fall back to the default.

    `raw` is the parsed `taxonomy` table from erudition.toml, shaped like:

        [taxonomy.user]
        description = "..."

    Each entry must have a `description`. A vault that defines no `[taxonomy.*]` table
    at all keeps Erudition's default four-type schema.
    """
    if not raw:
        return DEFAULT_TAXONOMY

    taxonomy: dict[str, MemoryType] = {}
    for type_name, entry in raw.items():
        if not isinstance(entry, dict) or "description" not in entry:
            raise ValueError(
                f"Invalid taxonomy entry for '{type_name}' in erudition.toml: "
                "expected a table with a 'description' key."
            )
        taxonomy[type_name] = MemoryType(name=type_name, description=entry["description"])
    return taxonomy
