# 12 session-start: eval

## Checks

On a built vault with a bare repo as its remote, and a stand-in in front of it that answers after 5 s, never, or with an error:

1. **Claude-runs.** With the slow remote and with the dead one a start takes no longer than without a remote (medians of 10, in turns, within 100 ms), and its text is what the notes on the disk give.
2. **Claude-runs.** Three commits from another clone: after the start the vault gets them without a further hook; the next message says so once, the one after nothing. Two sessions that began before are both told; one that began after isn't.
3. **Claude-runs.** Ten starts at once: one fetch, counted at the remote. A start 4 minutes after a success: none; 6 minutes after: one. After a failure the same.
4. **Claude-runs. The work account:** commits that touch only notes it may not read: nothing is said. One that touches a note it may read: the fixed line, without a name or a number. A failure: the fixed sentence. The sweep of `tests/test_canary_v6.py` covers the new line and the file it is kept in.
5. **Claude-runs.** A lock that takes a zone from the work account comes from the other clone: once the merge is done the guard refuses, the MCP tools refuse and the deny rules are in the settings, without a further start.
6. **Claude-runs.** 200 rounds of a Stop that commits and pushes while the fetch and merge run, on the Mac, Linux and Windows: every commit is at the remote or in the next Stop's push, no `index.lock` is left, no warning, no lost line. The pull request says what git does when both move `refs/remotes/origin/main`, seen by running it.
7. **Claude-runs.** The program is killed at 50 moments spread over its run: the next start and Stop find a whole vault, each time.
8. **Claude-runs.** On Windows: no window opens, the program outlives the session, and the worktree the session ran in can be removed meanwhile.
9. **Claude-runs.** Today's tests of a start that pulls: each either passes, or is changed in one named way: the pull is waited for.
10. **Claude-runs.** On the real machine with a version built from the branch, once 13 is in: ten starts in a scratch vault with the real size, median under 1 s.

## Edge cases

A conflict in the merge behind the start; a merge refused over uncommitted notes; a clock that jumped, so that the last fetch lies ahead; a vault that moved; a session that is compacted or resumed; a message sent while the merge runs; an upgrade meanwhile; two accounts that start at once.

## Done when

1 to 10; 10 is measured with 13.
