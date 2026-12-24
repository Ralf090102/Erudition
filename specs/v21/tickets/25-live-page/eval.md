# 25 live-page: eval

## Checks

1. **Claude-runs.** Page checks in a real browser: a thread started, a Log line written, an objective ticked in the file, a server switched off in a terminal and a question asked in a transcript each show within 2 s in an open tab.
2. **Claude-runs.** A selection, a half-typed text and an open list survive 10 s of changes each second; the page moves once they are let go.
3. **Claude-runs.** A hidden tab asks nothing but its ping and is current within 2 s of being shown.
4. **Claude-runs.** With nothing changing, 20 s on each of Home, a thread, a project and a thread bound to nobody bring only questions (the requests are recorded).
5. **Claude-runs.** A document that changes ten times a second is loaded at most once every 1.5 s (2 s until 0.24.1), and its last state is shown.
6. **Claude-runs.** The split comes after a compaction, "How it got here" follows a turn, an old doctor result is asked for once; as before the timers went.
7. **Claude-runs, live.** On this Mac: the next thread that starts is in an open tab within 2 s.

## Done when

1 to 7 pass, 1 to 5 shown failing first.
