"""The operations that `tests/moments.py` plays, a file for each area, such as

    notes   notes, Log lines, memories, captures, objectives, pins, rendered views
    drafts  drafts, decisions, the digest
    hooks   what the hooks write, git, the sync
    merges  what a merge of two machines' Dailies leaves
    setup   `bootstrap`, access, the switches for skills and servers
    page    the page's own files, pairing, installs

A module here is an area by its list OPERATIONS, and is played, listed and held to R12 from then on. Each has

    OPERATIONS  a list of `moments.Operation`
    KNOWN       faults that aren't cured yet, as `moments.Known`, each with its file and, unless that is a lock or a temp file,
                with the lines in it that differ: any other line there is another fault
    NOT_PLAYED  functions of `erudition/` that write and that no operation reaches, each with its reason

and `<area>.seen` beside it: which functions wrote while an operation ran and nobody interrupted it. A line is a function and
an operation, and the systems where it isn't all three. `pytest tests/test_moments.py --write-seen` writes these files.

What one has to say, since nothing finds it by itself:

    asks       that a private file is private at every moment. R4 compares a file's rights, but only in the end
    done       for a page, something of the body, as `^200.*"on": true`: it says 200 also when it did nothing
    apart      a lock that its process rightly keeps after the answer, and each file that may differ, both with the reason. One that
               is left and stops nobody isn't named: that would hide a lock that is kept after an error
    touches    also a note that it only reads, as a template: what it writes is held while it is read without being named
    then_ends  a code besides 0 with which the command in `then` may end

A file that it replaces or removes is in its world and not made by `ready`, which would put back what was lost.

The worlds are in `worlds.py`; an area may have its own."""
