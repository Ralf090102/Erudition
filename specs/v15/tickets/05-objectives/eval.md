# 05 objectives: eval

- **Claude-runs:** each action on a note with CRLF, nested items, a code block holding `- [ ]`, a `## Objectives` inside a fence and extra sections: the diff is exactly the lines meant.
- **Claude-runs:** generated notes (hypothesis): tick then untick gives back the same bytes; add then read shows it once; no other line ever changes.
- **Claude-runs:** the line edited by someone else first: `changed`, file untouched. Two processes change two lines at once: both survive, 50 rounds.
- **Claude-runs:** an account without `write` is refused and the file is untouched; a hidden note and a missing one give the same error.
- **Claude-runs:** lint finds nothing new in the changed note, and the Dashboard model counts it right.
- **Claude-runs:** the server's existing tests pass unchanged.
