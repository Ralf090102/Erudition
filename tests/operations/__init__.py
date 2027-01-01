"""The operations that `tests/moments.py` plays, a file for each area, such as

    notes   notes, Log lines, memories, captures, objectives, pins, rendered views
    drafts  drafts, decisions, the digest
    hooks   what the hooks write, git, the sync
    merges  what a merge of two machines' Dailies leaves
    setup   `bootstrap`, access, the switches for skills and servers
    page    the page's own files, pairing, installs

A module here is an area by its list OPERATIONS, and is played, listed and held to R12 from then on. Each has

    OPERATIONS  a list of `moments.Operation`
    KNOWN       faults that aren't cured yet, as `moments.Known`
    NOT_PLAYED  functions of `erudition/` that write and that no operation reaches, each with its reason

and `<area>.seen` beside it: which functions wrote while an operation ran and nobody interrupted it. A line is a function and
an operation, and the systems where it isn't all three. `pytest tests/test_moments.py --write-seen` writes these files.

The worlds are in `worlds.py`; an area may have its own."""
