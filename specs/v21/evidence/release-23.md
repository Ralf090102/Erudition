# v21/18: 0.23.0, released and installed

2026-12-25, on the Mac this is built on (macOS, Python 3.15), with the whole test suite and a reviewer's tests working beside it: a load of 9 to 12.

| Check | Result |
|---|---|
| the release | run "Release 3f2b884" on the merge's commit: decide ("releasing 0.23.0"), build, publish and tag green; on PyPI; the wheel's 130 files are the source's, byte for byte; tag `v0.23.0` made by the run on that commit |
| the pin | `erudition pin 0.23.0` by the work account: "0.23.0 is pinned (was 0.22.0)", in `System/pins.toml`, above the floor of 0.22.0 |
| the button | a real page in a browser of its own, as the work account: "Erudition 0.23.0 is ready to install.", Install, "Install 0.23.0? Running sessions keep 0.22.0 until they end.", yes. 0.5 s later "Installing 0.23.0. This page comes back by itself.", after 15 s the page was there in 0.23.0 at the same address and view, after 24 s it said "0.23.0, up to date." and, once, "Erudition 0.23.0 is in use now." No other step |
| doctor, the work account on this machine | nothing fails any more: 0.22.0 said that `notes` failed, for want of the pins file |
| lint as the work account (22, check 5) | 137 notes in 0.6 s: 2 errors, 11 warnings, 213 lines to know. Every line names a note the account may read |
| a list of client names on this machine (21, check 6) | made from the names of the organisation's repos, in the account's Claude folder. The first run with it found one name in one project note, rightly; mended. No false finding |
| back and forward, this machine | a session of the personal account: the button back to 0.22.0 took 7.5 s and forward 7.6 s, `erudition upgrade --back` 7.8 s, `erudition upgrade` 10.0 s. The programs of open sessions ran on through all four; it ended on 0.23.0, and both accounts' doctors end with 0 |
| Windows | a session of the personal account there: `erudition upgrade` 24.9 s, back 17.8 s, forward 23.0 s, the page came back at the same address each time; both accounts' doctors end with 0. Sessions that were open since 0.20.0 go on |

## The installed page on real threads

| Check | Result |
|---|---|
| a thread that compacted | a session with 34 compactions: Story shows the newest ones, each with "N notes and files aren't named in the summary"; the list opens in 0.1 s |
| one with subagents | the same session, right after a compaction and a subagent: the call has "its own window: 35k tokens at most, read 2 files", and names the two. Below it three whose call nobody knows (a skill had started them), and "7 subagents from before the last compaction aren't listed". The session's folder holds 11: 1, 3 and 7 |
| the project's Inputs | 200 sessions of 30 days; "by a subagent alone in 1 more" beside one input |
| "To tidy" | two pairs, both truly said twice |
| `page_speed.py` | nothing changes for a look's time: no file read, no document sent. Home 35 ms in the middle. The largest of 7 project pages 34.9 KB (limit 45). Inputs of the project with most sessions 250 ms with two test suites beside it, **89 ms without them** (limit 200) |

A first look found no thread with subagents, since it never pressed "How it got here"; the one above did.

## What a person would find unclear

Install says that running sessions keep 0.22.0, also when some run on a version before it. After going back, the page says that 0.23.0 is held back, and `upgrade --check` only that it would install it. "installing 0.23.0 beside 0.22.0" is said also when its folder is still there. The line about uv's old folder doesn't say which session needs it, nor that there is nothing to do. And the advice to run `erudition doctor` leaves out `--scope`, which a work account's check needs. All are in the backlog.
