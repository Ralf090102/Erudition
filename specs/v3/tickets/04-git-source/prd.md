# 04 git-source

## Behaviour
New module `erudition/gitsource.py`:

- `commits(repo, since, until=None) -> list[Commit]`: `git log --no-merges --since … --format=%H%x1f%ae%x1f%aI%x1f%s`, keeping commits whose author email equals `git -C repo config user.email` (case-insensitive). `Commit(sha, date (local), subject)`.
- `git_lines(projects_root, spec, since, vault) -> GitReport`: for each allowlisted folder that exists and is a git repo, one draft per **local day** with commits since `since` (each day counted whole, from its midnight): project = the note name, what = `N commit(s)`, outcome = `latest: <redacted subject>` (≤ 100 chars), source `auto:git`, id = `git-<yyyymmdd>-<project slug>`.

The digest (07) writes these via `upsert_log_line`: a line with the same id is rewritten with the new count, so reruns are safe. (Amended 2026-12-05 after 07's live dry run: one line per commit gave 45 lines in two days.)

## Non-goals
Commits by other authors; diffs or bodies; non-allowlisted repos; the vault repo (never allowlisted; skipped even if listed).

## Data / state
Read-only on the repos.

## UI states
- Folder missing / not a repo / git missing → skipped silently (counted in the digest summary).
- No `user.email` → skipped with one warning line.

## Edge cases
Subject with `[[`, `]]`, or `→` → those characters replaced so the Log line stays parseable. Rebased commits change the count only. Two machines committing to one repo on one day each write their own count under the same id; a git union merge can leave both lines (accepted). 10 s timeout per repo.

## Files
May touch: `erudition/gitsource.py` (new), `tests/test_gitsource.py` (new; real temp git repos, as `tests/test_git_sync.py` does).
Must not touch: `erudition/git_utils.py` (that is the vault's own sync).

## Depends on
01, 02
