# 01 squash-match-spike

Prototype. Findings only; no code in `erudition/`.

## Question

Does Q4's subject rule tell a GitHub squash merge in `main` apart from work already counted on its branch, on this repo's real history?

## Method

For each merged PR #60–#85 of `Ralf090102/Erudition`:
1. The squash commit on `origin/main`: its title, its `* ` body lines, committer, author email.
2. The PR's own commits (`gh api repos/Ralf090102/Erudition/pulls/<n>/commits`): their subjects and author emails.
3. Whether the rule matches: title minus ` (#N)`, or a `* ` line, equals a PR commit's subject.

Record per PR: matched or not, and why not (single commit squashed under the PR title, a subject edited in the body, a merge not by GitHub). Also record the squash's author email against the local `user.email`: if GitHub authors squashes with another address (for example `<id>+<login>@users.noreply.github.com`), `user.email` would drop every squash, and the verdict must say what 02 accepts.

**False positives.** For each squash, match its title and `* ` lines against the subjects of every other PR's commits merged in the 45 days before it (its own PR excluded). Each hit is a squash the rule would wrongly drop. Report that rate next to the match rate.

## Output

`specs/v9/spike.md`: the table, the match rate, and a verdict:
- **Rule holds:** at least 90% matched, no more than 1 false positive, and every miss is a kind 02 can name.
- **Rule plus fallback:** add a second rule that 01 shows on the misses (for example, the squash's patch-id equals the patch-id of the PR's combined diff), stated precisely enough for 02.
- **Neither:** stop and ask the user.

## May touch

`specs/v9/spike.md`, a scratch script outside the repo.

## Must not touch

`erudition/`, `tests/`.

## Depends on

Nothing.
