# 04 story-reads: eval

## Checks

1. **Claude-runs.** A table of 70 commands written by hand with what they give: reads, searches, routine or not, and the name for an account. Among them `cat a.md b.md`, `grep x a.md | head`, `sed -n 1,5p a.md`, `sed -i s/a/b/ a.md`, `cat <<EOF > a.md`, `git show HEAD:specs/a.md`, `git add -A && git commit -m x`, `git merge main`, `rm -r x`, `find . -delete`, `git checkout -- .`, every form of rule 4's second list, an unclosed quote, a PowerShell `Get-Content a.md`.
2. **Claude-runs.** Transcript cases: a failed `cat a.md` gives no read; a `grep` with exit 1 stays routine; a background command gives none; the Grep tool on one `.md`.
3. **Claude-runs.** Accounts: `acme` with a session that read a `.md` in its repo, one in a repo of a zone it can't read, and a personal note: it sees the first only, and no count, fold or folder tells of the others; the canary sweep covers the thread and `/api/routine`. "How it got here" answers as before on every recorded fixture.
4. **Claude-runs.** Page checks: the rows' words and folders, the fold with both kinds, a note's peek, no link on a repo file, the routine button's four states, the closed Story as before but for the reads; shots looked at.
5. **Claude-runs, on this repo's last 60 work sessions (numbers only, in the evidence):** `.md` reads in Story went from about 1.5 to 7 or more a session; commands shown under 40 a session where 95 were; of 50 random routine ones none changed anything outside the working folder (read by hand); the account's names hold no word outside the lists.
6. **Claude-runs.** Reading a 50 MB transcript takes at most 1.1 times what it took before.

## Done when

1 to 6 pass, 1 to 4 shown failing first.
