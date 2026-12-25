# 04 stranger

How long a clean install takes someone who knows only the package's public page, and where they get stuck. A measurement: nothing is fixed here (D19).

## Behaviour

1. **The stranger** is a fresh agent that gets one sentence ("Give your Claude Code a memory that survives sessions, in a folder of notes of your own, with the package erudition-mcp") and the text of its page on PyPI, 0.24.1's. It may follow that page's links, ask the program for `--help` and read its error messages. It gets no repo, no vault, no skill, no instructions of ours, and no help.
2. **Three places,** each with an empty home folder: the Mac, the PC, and a Linux container with Python 3.11 and no uv. Twice each, with a new agent: once following the README's first way (`pip install`), once with an existing Obsidian vault of 30 made-up notes.
3. **The clock** starts at the first command and stops when a **new** Claude Code session, asked in plain words, answers with a fact that an earlier session was told to remember. Where no Claude Code can run (the container has no login), two MCP clients in a row stand in for the sessions, and the report says so.
4. **Written down for each run:** every command with its time and what it said; the moment it first works, and the first memory; each place where the stranger had to guess, went back, read the source, or stopped; what was wrong or missing in the text, quoted; what they would have needed. Time that the network or a download took is told apart.
5. **Then the same for the second step:** the hooks, the Log and the page (`erudition ui`), as far as the README takes them, with the same record. A run ends after 45 minutes wherever it is.
6. **The report** (`evidence/stranger.md`): a table of the six runs, the time against the bar of 10 minutes, the obstacles in order of the time they cost, and what a launch needs, each with what it would take. Wrong sentences in the README go to 10 as a list.
7. The Claude session of a run uses this machine's work login and none of its settings, hooks, servers or memories (as `scripts/attack.py` does), and nothing of the run writes outside its empty home. On the Mac a sandbox holds that, as in that script; elsewhere it is looked at afterwards.

## Non-goals

`erudition init`; any fix; a stranger who is a person (before a launch, and not Claude's to arrange); the time of an upgrade.

## Files

**May touch:** `specs/v22/evidence/stranger.md` (new).
**Must not touch:** everything else in the repo.

## Depends on

None.
