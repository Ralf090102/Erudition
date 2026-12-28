# 12 session-start: eval

## Checks

On a built vault with a bare repo as its remote, and a stand-in in front of it that answers after 5 s, never, or with an error:

1. **Claude-runs.** With the slow remote and with the dead one a start takes no longer than without a remote (medians of 10, in turns, within 100 ms), and its text is what the notes on the disk give. With a `repo-stop` that hangs on the dead remote and holds the sync lock, it takes at most a second more.
2. **Claude-runs.** Three commits from another clone: after the start the vault gets them without a further hook; the next message says so once, the one after nothing. Two sessions that began before are both told; one that began after isn't. Two merges between two messages give one line with their sum. The same when a Stop, a `repo-stop`, the page's Sync or another session's start did the merge.
3. **Claude-runs.** Ten starts within one fetch of 5 s: one program at a time, two fetches in all, counted at the remote, and the second began after the last start. A commit that is pushed after the first fetch began is there when the second is done. Two moments are played by stopping the program there: a start that comes after its last look for wishes and before it lets go, and one that comes during its second fetch. Each gets a fetch that began after it. A start one minute after a fetch that hung gets one too.
4. **Claude-runs. The work account:** commits that touch only notes it may not read: nothing is said. One that touches a note it may read: the fixed line, without a name or a number. A failure: the fixed sentence. The sweep of `tests/test_canary_v6.py` covers the line and the file it is kept in.
5. **Claude-runs.** A lock that takes a zone from the work account comes from the other clone. Once the merge is done, without a further start: the guard refuses, the MCP tools refuse, the deny rules are in the settings, and a message with a matching hint names no file of a repo in that zone. The same when a Stop, a `repo-stop` or the page's Sync brought the lock, and when it was fetched before and the start itself merged it. With the zone kept as today, the last part fails; with the mark taken from the disk instead of from what judged, the start's case fails.
6. **Claude-runs. The Stop that comes first:** the other clone pushes, a session starts against the slow remote, writes to the same day's Daily and stops before the fetch is done. No warning; both clones' lines are in the note and at the remote. For the work account the same, also with a changed manifest among what came in: its commit goes out without a line about access. A manifest that is changed on this machine between the Stop's first check and its merge is held as today, and nothing is pushed. A third session that writes to the Daily during the Stop's fetch loses nothing, and its line goes out with the next Stop.
7. **Claude-runs.** 200 rounds on the Mac, Linux and Windows of a Stop that commits and pushes, a `repo-stop` and the program behind a start, all at once: every commit is at the remote or in the next Stop's push, no `index.lock` is left, no warning, no lost line. The pull request says what git does when two move `refs/remotes/origin/main`, seen by running it.
8. **Claude-runs.** The program is killed at 50 moments spread over its run: the next start and Stop find a whole vault, each time, and the next start's program runs.
9. **Claude-runs.** On Windows: no window opens, the program outlives the session, and the worktree the session ran in can be removed meanwhile.
10. **Claude-runs.** Without a `prompt` hook in the settings a conflict is said by the next start. A session in a second vault gets its notes before it reads them, as today, and so does one in a vault that tracks `CURRENT.md`: with the other machine first, three starts and Stops in a row leave no conflict.
11. **Claude-runs.** Today's tests of a start that pulls: each passes, or stands in the pull request with the line of D14 that it gave way to (`test_git_sync.py`: the pulled manifest, the digest's setting, the pin). No other test of a start changes what it wants.

The target of under a second is measured in 13, which shares the work.

## Edge cases

A conflict in the merge behind the start; a clock that jumped; a vault that moved; a session that is compacted or resumed; a session that was open for days; a message sent while the merge runs; an upgrade meanwhile; two accounts that start at once.

## Done when

1 to 11.
