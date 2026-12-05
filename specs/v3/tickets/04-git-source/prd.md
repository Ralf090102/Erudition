# 04 git-source

## Behaviour
New module `erudition/gitsource.py`:

- `commits(repo, since, until=None) -> list[Commit]`: `git log --no-merges --since … --format=%H%x1f%ae%x1f%aI%x1f%s`, keeping commits whose author email equals `git -C repo config user.email` (case-insensitive). `Commit(sha, date (local), subject)`.
- `git_lines(projects_root, spec, since) -> list[LogLineDraft]`: for each allowlisted folder that exists and is a git repo, one draft per commit: project = the note name, what = redacted subject, source `auto:git`, id = `sha[:12]`, date = commit local date.

The digest (07) writes these via `append_log_line`, whose `^id` dedup makes reruns safe across machines.

## Non-goals
Commits by other authors; diffs or bodies; non-allowlisted repos; the vault repo (never allowlisted; skipped even if listed).

## Data / state
Read-only on the repos.

## UI states
- Folder missing / not a repo / git missing → skipped silently (counted in the digest summary).
- No `user.email` → skipped with one warning line.

## Edge cases
Subject with `[[`, `]]`, or `→` → those characters replaced so the Log line stays parseable. Rebased commits get new shas → may log twice (accepted; noted). 10 s timeout per repo.

## Files
May touch: `erudition/gitsource.py` (new), `tests/test_gitsource.py` (new; real temp git repos, as `tests/test_git_sync.py` does).
Must not touch: `erudition/git_utils.py` (that is the vault's own sync).

## Depends on
01, 02
