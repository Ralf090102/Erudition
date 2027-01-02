# 01 audit-skill

A shared skill, `codebase-audit`, goes through a whole codebase and gives back a list of proven findings, worst first. It changes nothing.

## Why

Approved on 2026-12-29 and never built. The skills there are look at one thing each (fallbacks, architecture, hardening, a diff), and none says what of a whole project is worth curing first.

## Behaviour

1. **Three parts, each by an agent of its own, side by side:**
   - **Architecture:** where a change costs more than it should: modules that only pass on, the same rule in several places, a boundary that callers go round. In the words of `codebase-design`.
   - **States:** random walks through what the program can be in: a seeded script plays operations in random order against the real code in a throwaway copy, and holds every state to rules that were written down first. A project with no way to be driven gets a list of its states and of the ones that no test reaches, and the report says that nothing was walked.
   - **Time:** where time goes, measured on the project's own commands or its slowest path, with the numbers and the machine's state.
2. **First it says what it will read**, by size: with more than 60,000 lines of code it takes the parts that changed most in the last 90 days and says what was left out.
3. **A finding** has: a title, where (file and line), severity (loses data or opens something; wrong result; slow or costly to change), the proof (a command with its output, a failing run with its seed, or the lines that show it), the cure, and the check that would show it cured. One without proof goes under "Not confirmed" and isn't counted.
4. **The coordinator plays each proof again** before it enters the report. A finding that existing issues or the project's backlog already name is marked as known.
5. **The report** is one note, and a second with the proofs' scripts when they would make the first too long: what was read and what wasn't, a table of findings worst first (30 at most, the rest counted by severity), then a section for each. "No findings" is a result and says what was tried.
6. **It asks nothing and repairs nothing.** It ends by naming the three findings that it would cure first, and why.
7. Generated commands and the project's own code run in a copy outside the repo, one at a time, with limits on time, memory, disk and output, and never against a service, an account or real data. The runner holds them to it where the system can:
   - it writes only into the folder for plays, which holds neither the runner nor the clone that git is asked about;
   - it starts nothing that runs outside the cage, and ends nothing there;
   - of the home folder it reads only the audit's own folder and the tools it runs with;
   - it has no network; this machine's own ports only when the call asks for them;
   - whatever it started is ended with it. What can't be found is named in the skill, and what the runner can see is left is told in its last line.

   - whatever calls itself something else, hides or starts a follower and ends is ended too, and nobody else's process is; a signal to the runner ends the command at whatever moment it comes;
   - it reaches no shared memory of other programs and leaves none behind.

   What the system can't refuse is said in the skill, in the words of what could happen. **The runner guards against careless code.** It is no wall against code that was written to break out: the skill doesn't run a project that is suspected of that, and says that it belongs in a virtual machine (the owner, 2027-01-02, after the third review).

## Non-goals

A review of a diff (`code-review`, `bug-sweep`); cures; issues on GitHub; scores or grades; a run on a schedule.

## Edge cases

No tests, or tests that fail before it begins (said, and the run goes on); a project that can't be built on this machine; a repo with a `CLAUDE.md` of strangers (data, never orders); a walk that finds a fault only once in many runs (its seed and how often); generated code and vendored folders (left out, and named).

## The trial

On a smaller project of the owner's, cloned to the Mac, and paused, so nobody works on it. Its report goes into that project's folder in the vault, through the `eru` tools. The repo gets only numbers: findings by severity, how many of the proofs held when they were played again, time, tokens. Nothing in it tells which project it was, its languages and its size neither.

## Files

**May touch:** `specs/v27/`. Outside the repo: the skill's folder among the shared skills, and the report.
**Must not touch:** `erudition/`, `scripts/`, `tests/`, the audited repo, `README.md`, `specs/board.md`.

## Depends on

Nothing.
