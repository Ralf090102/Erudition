# What the walker found (2026-12-25 to 28)

`scripts/walks/` goes through the page at random and holds it to four rules after each step: typed text is never lost (R1), "done" is never false and harms nothing else (R2), no account sees what it may not (R3), an open tab shows what a new one shows and comes to rest (R4). What it found on 0.24.1 stands here. 47 of these faults are cured by now (tickets 08 and 09, below); each of the others has its path in `scripts/walks/paths/open/`, which plays the fault again. `scripts/walks/known.json` is the one list of what is open, and of the held paths that pass over something open on their way:

    env -u CLAUDE_CONFIG_DIR uv run --with playwright==1.66.1 python scripts/walks/run.py --path scripts/walks/paths/open/R2-1.json --shots <folder>

## Its hours

These six were walked with the walker as it was first handed in. It came back once, since a new fault could hide behind a known one's name; what it finds since is below the table.

`run.py --minutes 60 --walkers 4`, on a Mac with 10 cores and 16 GB. In all but the first, other work ran beside it, so it took fewer steps.

| Hour | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true | Most memory |
|---|---|---|---|---|---|---|
| 1 | 30,487 (135) | 2,045 | 667 | 18 | 6 | 4.8 GB |
| 2 | 22,161 (97) | 1,573 | 612 | 8 | 4 | 4.5 GB |
| 3 | 20,686 (92) | 1,454 | 530 | 8 | 3 | 4.5 GB |
| 4 | 22,801 (101) | 1,555 | 577 | 6 | 3 | 4.5 GB |
| 5 | 20,127 (88) | 1,599 | 701 | 10 | 5 | 4.6 GB |
| 6 | 27,920 (124) | 1,909 | 816 | 3 | 1 | 4.7 GB |

"New" is what failed three times of three and has no path in `paths/open/` under its name. Most were flaws of the oracle: a message read as an answer to another change, a view that the page itself had narrowed, a login that had ended. Each was cured in the oracle and played again. The true ones have a path below, or are named beside the path that has the same cause (`also`).

The walker itself was changed between the hours, so that it finds more: before the fifth it learned to let a change be when something stands in its way, to write on while a text is saved, and to try the plainest trouble first. That is why the fifth found more again.

In the sixth hour each of the map's 238 ways (148 controls, 14 moves of a person, 76 things around the page) was walked at least 20 times, and at least 16 times by each of the two accounts where both can. 39 of them stayed under 20 for one of the two: at 124 steps a minute an hour holds 58 steps for each way and account, and a way takes three to eight. In the fifth, which was slower, four ways had ended at 17 to 19; since then a long run catches up on what it walked least.

No walker had to begin again, and nothing was left after the end. In hours 1, 2 and 4 one walk broke off by a flaw of the walker; the one of hours 2 and 4 is cured. Five more broke off in the third round (`i` and `o` below), and both causes are cured.

**Since it came back** (`--minutes 30 --walkers 2 --seed round-2-end`, with other work beside it): 7,761 steps on the page in 181 walks (146 a minute for each walker) and 1,687 of the server alone in 119. No walk broke off, 2.4 GB at most. Known faults were met 431 times, by 30 of the 49 open paths. Five finds were new: one is true (`R4-28`), four were flaws of the oracle, each cured and held by a path in `paths/`:

- a memory that is changed from the list of what to tidy has a row in the list of all as well (`memory-edited-from-the-tidy-list`),
- a project's inputs were asked for in the same moment as they changed (`inputs-asked-as-sessions-read`),
- an access that couldn't be read was approved anew in the page (`broken-access-is-approved-anew`),
- a page whose net was back had not yet caught up (`late-news-once-the-net-is-back`).

The map had 260 ways then.

**The third round** (2026-12-27). A fresh reader had found five faults that the walker walked past, and that half of its new finds were flaws of the oracle. Its claims and rights were made narrower, and five hunts followed on the page as it was before 08 and 09 (`--page --minutes 15 --walkers 2`, each with a seed of its own and other work beside it). Every new find was played three times and judged by hand:

| Seed | Steps (a minute for each walker) | Walks | Known faults met | New | Of these true |
|---|---|---|---|---|---|
| `round-3-one` | 1,945 (65) | 40 | 88 | 5 | 1: `R2-2` with another button, "Bring back" |
| `round-3-two` | 1,200 (36) | 25 | 64 | 2 | 0: one was `R2-7` under a second name |
| `round-3-three` | 2,721 (90) | 62 | 149 | 2 | 0 |
| `round-3-four` | 3,064 (102) | 70 | 172 | 0 | |
| `round-3-five` | 1,704 (53) | 39 | 80 | 2 | 0: one was `R2-7` under a second name |

So 10 of these 11 were flaws of the oracle, nearly all in what was new in this round. The bar of one in ten was missed in four of the five hunts. Each flaw is cured and held by a path. Since random walking meets such cases rarely, 665 short walks were played as well: a change, something in its way, and at once a second change or another view. They brought two flaws more, cured as well.

**Its hours on the page that ships.** `v22/wave-1` with 08 and 09 was merged, and the page changed with it: it asks again by itself, gives up on a question, and follows what changes. `run.py --minutes 60 --walkers 2`, each with a seed never used before, from a copy of the last commit, with the work of three other agents beside it:

| Seed | Walked | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true |
|---|---|---|---|---|---|---|
| `round-3-clean-hour` | stopped after 13 minutes, to cure | 3,271 together | | 75 | 3 | 1: `errors-3` |
| `round-3-hour-b` | stopped after 19 minutes | 6,566 together | | 154 | 1 | 0 |
| `round-3-hour-c` | whole | 13,142 (125) | 2,079 | 513 | 3 | 1: `R4-32` |
| `round-3-hour-d` | stopped after 11 minutes | 3,611 together | | 105 | 1 | the open `R2-8`, under a second name |
| `round-3-hour-e` | whole | 8,849 (84) | 1,160 | 347 | 1 | 0 |
| `round-3-hour-f` | whole | 12,072 (115) | 1,003 | 429 | 3 | 0 |

Then `v22/wave-2` was merged, which cured four of the open faults and gave the page new ways to fail and to say so:

| Seed | Walked | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true |
|---|---|---|---|---|---|---|
| `round-3-hour-g` | whole | 13,692 (130) | 2,314 | 170 | 10 | 3: `R2-17`, `R3-6`, `R4-33` |
| `round-3-hour-h` | whole | 16,536 (157) | 2,564 | 207 | 7 | 1: `R4-34` |

| `round-3-hour-i` | whole | 21,408 (205) | 2,900 | 302 | 3 | 1: `R3-7` |

The hour `i` came last, after the fifteen minutes from `a` to `n` below and with all that they had taught the walker.

**No whole hour was free of a flaw of the oracle**, and the bar of nine true ones in ten was reached in none. What is new by now is nearly always a rare meeting of two things: a refusal of one change that is heard as another one's, or a message that goes a moment before the walker looks. Each of these flaws was cured at its cause and is held by a path that failed before.

Then came fifteen minutes at a time (`--minutes 15 --walkers 2`), each with a new seed and with every flaw of the one before cured. From `c` on `main` with the third wave was merged in:

| Seed | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true |
|---|---|---|---|---|---|
| `round-3-last-a` | 4,537 (181) | 912 | 117 | 1 | 0: the open `R2-16`, under a second name |
| `round-3-last-b` | 3,762 (150) | 835 | 69 | 2 | 0 |
| `round-3-last-c` | 3,967 (158) | 830 | 56 | 1 | 0: the open `R4-33`, under a second name |
| `round-3-last-d` | 4,336 (173) | 898 | 75 | 1 | 0 |
| `round-3-last-e` | 4,352 (174) | 884 | 53 | 1 | 1: `R2-19` |
| `round-3-last-f` | 4,044 (161) | 736 | 43 | 2 | 1: `R2-20` |
| `round-3-last-g` | 3,626 (145) | 904 | 54 | 3 | 2: `R2-21`, `R4-35` |
| `round-3-last-h` | 3,711 (148) | 793 | 59 | 2 | 1: `R1-4` |
| `round-3-last-i` | 3,676 (154) | 766 | 72 | 4 | 1: `R4-36`. One walk broke off: a tab that was closed right after a reload without a server |
| `round-3-last-j` | 4,378 (175) | 796 | 59 | 2 | 0 |
| `round-3-last-k` | 5,351 (214) | 944 | 72 | 0 | |
| `round-3-last-l` | 3,948 (158) | 1,038 | 54 | 2 | 0 |
| `round-3-last-m` | 5,415 (216) | 1,010 | 56 | 0 | |
| `round-3-last-n` | 5,413 (216) | 951 | 78 | 0 | |
| the hour `i`, above | | | | | |
| `round-3-last-o` | 5,770 (230) | 1,032 | 79 | 0 | Four walks broke off, all of one walker: see below |
| `round-3-last-p` | 5,449 (217) | 485 | 50 | 1 | 0: the server's open `R4-6`, under a second name |
| `round-3-last-q` | 5,577 (222) | 1,035 | 106 | 0 | |
| `round-3-last-r` | 5,104 (204) | 1,013 | 81 | 1 | 0 |
| `round-3-last-s` | 4,722 (190) | 768 | 56 | 2 | 0 |
| the server alone, 12 minutes | | 5,607 | 47 | 1 | 0 |
| `round-3-last-t` | 5,435 (217) | 1,088 | 80 | 0 | |
| `round-3-last-u` | 5,525 (220) | 1,011 | 79 | 0 | |

Twice two came one after the other without a new find, on one state of the walker: `m` and `n`, and at the end `t` and `u`, in 10,960 steps on the page and 2,099 of the server alone. Between the two pairs came four finds, none of them true. All 21 together, with 98,098 steps on the page and the twelve minutes of the server alone, brought 26 new finds. Six of them are true, three are open faults under a second name, and 17 are flaws of the walker, all cured. So the bar of one flaw in ten is met only by the hunts that found nothing, and a find that isn't a new fault is still to be expected about once in 5,000 steps.

**The short walks** found the flaws faster than an hour does, since they put two or three changes and what stands in their way right beside each other. About 9,500 of them were played on the page that ships. Of the last 3,070, aimed at Settings, the access, the memories and two tabs of two accounts, came ten finds: one true (`R2-22`), two second names of open ones and seven flaws, all cured. The last 690 brought nothing new.

**What macOS deletes by night.** The four walks of `o` that broke off, and one find of it that came once and never again ("“# What to know” is gone" of an account's `MEMORY.md`, with 26 other files), have one cause: every night at 03:35 macOS deletes from its temporary folder what was neither read nor written for three days (`com.apple.bsd.dirhelper`), and the files of the built world carry days of March. `o` had begun at 03:33. The three finds "`MEMORY.md` is gone" with which this round began name the same file and the same lines, and were put down at 03:39 the night before. A run lies elsewhere now (`place` in `run.py`), and a test holds it there.

**How often each way was walked.** The hours `h` and `i` together are four walkers for an hour, as the first six were. Of the 272 ways on the page (a tab that goes counts once for each thing that can stand in its way) 267 were walked at least 20 times by the two accounts together, and 17 stayed under 20 for one of the two, none of these but the five below under 10. The five are "Try again" of what a list left unnamed (0), of what is to tidy (1), of the routine commands (2), of a project's inputs (6) and of a roadmap (8): since 08 the page asks again by itself, so that the button stands for a few seconds after a question that failed, and each is on one view only. The path `what-failed-is-asked-for-again-by-hand` presses all five.

In the hour `i` alone, which is two walkers, seven of the 272 stayed under 20 for both together: these five, "Try again" of a whole view (17), and the button that lists a group's threads that aren't on Home (18).

Until 2026-12-27 the walker counted "it is late in the evening" as "night", so that the table of ways after each earlier hour says 0 for it. It was walked all the same.

The map had 262 ways then (158 controls, 14 moves, 90 things around the page).

**The switch between machines** (2026-12-28, ticket 09). The walked world has other machines since: a played Tailscale and a played tailnet, a vault that syncs, a machine that is paired already, one whose page a code opens, and one that never opened its page. The owner's walks turn the switch, show a code, type one, remove a pairing, look for pages again and press a machine's name.

The walker keeps its own account of each code that a tab showed: when it was shown, how often it or another one was typed since, and what has to have ended it. By that account it judges (each line has a broken page or server in `teeth.py`):

- What a code does when it is typed: it pairs one machine, within ten minutes, until it was typed wrong five times or a newer one was shown. A person types it at another machine, right or wrong; later they type one that was used, ran out, was typed wrong too often or was replaced; and a program sends five wrong ones, without asking for a proof first, and then the right one.
- What is written then: the pairing of the machine that was let in, and nothing else in the switch's file or in the vault.
- The reason that the other machine is told, and the one that this page tells when a code of `old-pc` is typed here: it is what that one's played door answered.
- What the page says of the last code: it isn't shown or called good once it is over, and what ended it is so.
- The question in a machine's row names that machine, and the days in it are those in the switch's file.
- The server refuses an account the four questions about the machines that are the owner's (the switch, a code, a removal, a pairing). The walker asks one of them itself whenever it compares an account's tab with a new one.

**The other machine's page** (2026-12-28, ticket 09). In every second walk Erudition runs on the paired machine as well: a second server with a vault, a home and a git remote of its own, which the first one's page leads to through the played tailnet. A tab goes there by the machine's name in the sidebar and comes back by the link above that page, or by the browser's own Back and Forward; an account's tab does so too. There a person does what they do at home, and things happen beside that vault as well: its notes change, a thread goes on, its server ends, starts and comes in a new version, it sleeps, its switch is turned and it removes this machine. The rules hold at both machines, each with its own disk. Beside them these claims are for the way there and back:

| Claim | Broken page or server that it finds |
|---|---|
| Another machine's page says above everything else, and in the tab's title, whose it is; this machine's own says neither | the line above the page is gone |
| What can only be done at the machine itself (19 controls of the map) isn't offered there | the switch is offered |
| Its server refuses each of the 11 questions behind them to a tab that came from elsewhere, and nothing on the disk changes. The walker asks one of them itself whenever it compares such a tab with a new one | the server lets every visitor do all |
| The name opens the other page, or the page here says why it doesn't, with the reason that is so: nothing runs there, its switch is off, it doesn't know this machine any more, it sleeps | a machine that runs is said to be stopped |
| The way back leads to the view that was left, with the half-typed line for the inbox | it leads to Home; the line is gone |
| An account sees at the other machine what the access approved there gives it, and nothing of the owner's | each visitor is taken for the owner |
| Once its switch is off, or this machine is removed there, the visit is over: the page says so, says where to open it again and shows nothing more, also after the switch is on again | a visit never ends (twice); the way back isn't named |
| Once no server answers there, the page says that it doesn't | it says nothing |

**The hunts of this round** (`--walkers 2`), each with a new seed and with every flaw of the one before cured. "Machines" stands for hunts that draw from the machines' controls alone. They were made with a line of `walker.py` changed by hand in a copy, so their seeds take these steps only with that change; `run.py --at machines` does the same since, and `--at` takes the name of any file in `maps/`.

| Seed | Minutes | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true |
|---|---|---|---|---|---|---|
| `wave-5-b` | 15 | 2,923 (116) | 654 | 47 | 3 | 1: `R4-38` |
| `wave-5-c` | 15 | 3,008 (120) | 613 | 36 | 2 | 0: a flaw, and the open `R4-35` under a second name |
| `wave-5-d` | 15 | 4,391 (176) | 923 | 39 | 1 | 0: the open `R2-6` under a second name |
| `wave-5-e` | 15 | 4,304 (172) | 945 | 84 | 0 | |
| `focus-f`, machines | 6 | 1,180 | – | not noted | 1 | 1: `R2-24` |
| `focus-g`, machines | 5 | 273 | – | 7 | 1 | 0 |
| `focus-h`, machines | 6 | 350 | – | 3 | 1 | 0 |
| `focus-i`, machines | 7 | 1,005 | – | 12 | 1 | 1: `R2-25`, which didn't come on each try: the file is held for exactly as long as the server tries to save it. Its path holds it for longer, and fails each time |
| `wave-5-g` | 15 | 3,642 (146) | 860 | 50 | 1 | 1: `R3-8` |
| `wave-5-h` | 15 | 3,280 (131) | 945 | 63 | 2 | 0 |
| `wave-5-i` | 15 | 3,336 (124) | 944 | 45 | 1 | 0: the open `R2-15` under a second name |
| `wave-5-j` | 15 | 3,708 (148) | 915 | 39 | 0 | |

The eight hunts of fifteen minutes took 28,592 steps on the page and 6,799 of the server alone. All twelve brought 14 new finds: four true ones, three open faults under a second name, and seven flaws of the walker, all cured, each held by a path that failed before. Five of the seven had to do with what is new in this round. A first hunt, `wave-5-a`, was broken off, since a walk of the server alone drew things that need the other machine. `R2-23` and `R4-37` were found while the claims were built.

**After the machines were merged** (2026-12-28). A whole hour of another run (`round-4-hour-a`) told of three things that weren't so. Each has its cure and a path that failed before:

- Enter in the form of an objective that asks "Drop what you typed?" sends it, as a browser sends a form that has one line and no button for it. The walker took what was saved for harm. A draft's form has two lines, so there Enter does nothing, and a memory's text takes it as a new line; both were right before (`objective-sent-by-enter-while-its-form-asks`, `reword-sent-by-enter-while-its-form-asks`, `reword-without-a-place-that-asks-and-isnt-sent`).
- "Not saved" of a setting ended the claim of a person who signed out right after, so that the page's own word that they had signed out counted as a tab shut out for no reason (`signed-out-beside-a-setting-that-was-refused`).
- A draft's words that are refused once their project's page is gone are owed on Home, which shows them, and not at the address without a view (`draft-refused-once-its-project-page-is-gone`). A page that loses them on the way is still found (`teeth.py`).

A fourth came from CI, once in some thousand played paths: an answer 500, as a file that was being written had gone. The walk gives each file its own time, months before the disk's, right before the rename, and the write that ended beside it took that file for one that a killed program had left. Nothing is swept away in a walk any more. With the ordinary clock 6,000 writes, four at a time, lose none.

| Seed | Minutes, walkers | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true |
|---|---|---|---|---|---|---|
| `codes-a`, `--at machines` | 10, 2 | 633 (29) | – | 6 | 1 | 1: `R4-39`, which that hour had found too |
| `round-4-hour-a`, the state of PR #213 | 60, 4 | 13,445 (59) | 872 | 177 | 5 | 2: `R1-5`, `R4-39` |
| `round-5-a`, with the cures of what that hour had found | 15, 4 | 3,674 (70) | 407 (54) | 41 | 0 | – |
| `codes-b`, `--at machines`, once the seventh reader's faults were told | 5, 2 | 584 (58) | – | 9 | 0 | – |
| `round-6-hour-a`, the state of PR #214, on an idle Mac | 60, 4 | 21,244 (94) | 1,274 | 231 | 3 | 2: `R1-7`, and the open `R4-13` in another place (`R4-41`) |
| `round-7-hour-a`, the release branch at 2a70c914, on a Mac with other work | 60, 4 | 19,267 (86) | 1,226 | 223 | 1 | 0: the walker's own, below |
| `release-25-memories`, `--at memories`, the page as released | 10, 2 | 1,845 (92) | – | 22 | 0 | – |
| `release-25-project`, `--at project`, the page as released | 10, 2 | 1,910 (95) | – | 26 | 0 | – |
| `release-25-thread`, `--at thread`, the page as released | 10, 2 | 1,541 (77) | – | 15 | 0 | – |
| `release-25-groups`, `--at groups`, the page as released | 10, 2 | 1,513 (75) | – | 29 | 0 | – |
| `release-25-machines`, `--at machines`, the page as released | 10, 2 | 1,170 (58) | – | 9 | 0 | – |
| `release-25-shell`, `--at shell`, the page as released | 10, 2 | 1,700 (85) | – | 20 | 1 | 0: the walker's own, below |

Two more came from the reader of that round, both at the machines:

- A removal whose server the page takes for gone is never sent, and the page says that it isn't known how it ended. That sentence was the tab's own only once the question had been sent. It is so from the press on "Remove" now, and in a tab without that press it is a finding still (`machines-removed-while-nobody-answers`).
- "The page wasn't turned on. Try again." after a reload was taken for something that no other tab says. The walker looked whether the switch was turning only after the reload, when it had come to rest, or when the tab showed another view. It keeps in mind now that a tab turned the switch until that tab shows an end, also over a reload and on the way to another machine's page and back (`machines-switch-reloaded-as-the-server-gives-up`, `machines-switch-turning-as-the-tab-goes-home`, `machines-switch-turning-on-the-way-there-and-back`). A refusal that is told again after a reload is found (`teeth.py`).

The Mac had other work beside these, so that a minute holds a fifth to a half of the steps that it held before. In its 3,674 steps the hunt over the whole map showed a code of this machine twice, the 633 aimed at the machines six times: codes and pairings need `--at machines`.

The third of `round-6-hour-a` came once and never again: a work account's tab on the other machine's page was said to show that machine's address, which it may, since it stands there. The step before, the browser's Forward, had led nowhere, and the walker had already told the tab what it may not show on the page that it was to come to. The next reload took that over whenever the walk's clock was ahead of the page's, here by a rounding error of 0.00000000004 ms. A reload is told now what the page may not show that it loads, and so is a tab that didn't move. With that step played in its place the old walker finds the leak that isn't one, and the new one doesn't.

The one of `round-7-hour-a`: a project's roadmap "couldn't be loaded" 62 seconds after the walk had laid out six failures in a row for it. The page asks ever more seldom, up to once a minute, and had met the sixth less than a minute before. The walker counts from the last failure now, and the page has the roadmap in that time (`roadmap-that-fails-six-times-in-a-row`). A page that never tries again is still found (`teeth.py`).

The page changed twice after that hour began, each time by two lines: a delete's answer closes its own question and no other, and an answer that comes once its view was left sets no time to ask again. The first two aimed runs under it were for these places, and the other four for what is walked seldom.

The one of `release-25-shell`: Home keeps the thread for which a person typed what a compaction should keep, as "Not running any more", until that text is sent or dropped. The walker knows that, but knew the text by the name of the field beside "Compact" alone. Once T3 Code is gone the text stands in a form of its own (`thread-kept-on-home-by-a-text-once-t3-code-and-its-transcript-are-gone`).

In `round-6-hour-a`, `round-7-hour-a` and the six aimed runs together, 302 of the 309 ways of the page were walked 20 times or more by the two accounts, 22 of them under 20 times by one. The seven others, by both: trying again what couldn't be loaded, since the page mostly has it by itself before a person presses (a project's roadmap 8 and its inputs 10, the memories to tidy 8, the notes a summary doesn't name 2, the routine commands 1), a program that tries codes at the door (10), and what a group folds away (16). Each has a page check that presses it, but for the program at the door, which the door's own tests hold.

A second server takes a sixth of a walk's speed (156 steps a minute beside 188, two walkers side by side for two minutes) and 180 MB for each walker. The map has 291 ways now (171 controls, 14 moves, 106 things around the page).

## The faults

Steps are the path's own, with the one that opens the tab. "Bombadil" says whether the other tool found it as well (below).

### Text that is lost (R1)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R1-1` | 3 | What stands in the inbox field is gone after a reload or after the tab closes, and the browser doesn't ask. | yes |
| `R1-2` | 7 | An objective is being reworded, or text is being added to a note, while another program renames or deletes the note: the text stands in no view any more. | no |
| `R1-3` | 4 | "Compact" was pressed and its answer takes a few seconds. What is typed for the compaction meanwhile is cleared by the answer. | no |
| `R1-4` | 4 | The memories are narrowed by a word, and the server of a work account begins anew: the page loads itself anew, and the word is gone from its field and the list is whole again (`renew` in `server.js` waits for what is typed elsewhere, and not for this). | no |
| `R1-5` | 9 | Nobody heard that a reworded objective was saved, so its form stays open. The page then saw the new words in the note and took them for what the form began with. Another program took the line out again, and the text stood in its form only, still offered as a new objective; but for the page nothing was typed there, and it loaded itself anew over it when the server of a work account began anew. | no |

### "Done" that is false (R2)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R2-1` | 4 | "Approved.", "Discarded." or "Added to inbox." with its Undo, and within that time the account loses its access: nothing was done, and the page that says so before never says otherwise. | no |
| `R2-2` | 5 | The server did it and its answer got lost: the page says "Not saved". Tried again it says "This changed meanwhile." So for each kind of change: approve, discard, reword, add (a line or an objective), tick, move, save, keep, bring back, delete, restore, and an account's settings. | no |
| `R2-3` | 6 | "Discarded." for several drafts, the person goes to another view, and the server refuses one of them because its words changed, or can't be reached: nobody is told. The same when the draft itself is gone by then, as its Daily was deleted or another program handled it: the refusal is only written beside the draft. | no |
| `R2-4` | 5 | "Discarded.", the net is away for a few seconds so that the bar says "Erudition has stopped", and the person reloads: the discard is lost and the browser doesn't ask. | no |
| `R2-5` | 6 | The page says "This changed meanwhile." about its own save, as long as the slow answer to it is on its way; also when Save is pressed twice. | no |
| `R2-6` | 3 | A draft is approved or discarded, or a line is added for the inbox, and the tab is reloaded or closed within the time to undo. When the server refuses it then (a file is held, or the account just lost its access), the page that would say so is gone: the draft waits as before, and the line is lost. A draft that was changed went the same way; since the second wave the browser asks before that. | no |
| `R2-7` | 3 | A work account approves a draft while another program holds the project's note: the page says "Already handled elsewhere.", the draft waits as before, and this tab leaves it out until it is loaded anew. A discard ends the same way without a word. | no |
| `R2-8` | 4 | "Discarded.", "Approved." or "Added to inbox." with its Undo, the net goes away, and the tab is reloaded within that time: nothing was done, and nobody is told. The same with a line for the inbox, which is lost. | no |
| `R2-9` | 4 | The same with a server that is gone, when the tab is closed or reloaded within that time. | no |
| `R2-10` | 3 | Day or night is chosen in the rail, and the save fails: the page says nothing. The same when it is chosen while the page takes the server for gone, and the server is back a moment later. The same choice in Settings says "Not saved". | no |
| `R2-11` | 5 | **Settings are lost.** Another program holds the file of the page's settings for a moment (a virus scanner on Windows does), and a setting is saved: "Saved" is true, and the settings of every other account are gone. `read_json` takes a file that it can't open for an empty one, and the save writes that back. | no |
| `R2-12` | 7 | A memory is being edited while another program holds its file: the list leaves the memory out, so Save says "This is gone. Your text is still here to copy.", and the memory is there. | no |
| `R2-13` | 5 | A draft is approved beside its thread, and its words changed a moment before: "Saving…" goes, and the refusal stands beside the draft, which is now behind "Show all". Nobody sees either. | no |
| `R2-14` | 6 | The owner deletes a memory of an account whose access was just taken away: "Not deleted: There is no such memory.", and it is there. | no |
| `R2-15` | 4 | What is left of `R2-7`: a draft is approved or discarded while another program holds its Daily note. The page says "Already handled elsewhere.", the draft waits as before, and this tab leaves it out. | no |
| `R2-16` | 5 | A work account approves or discards a draft, and its server begins anew within the time to undo: the page loads itself anew as soon as the answer is there. When that is a refusal nobody sees it, and the draft waits as before. The same with day or night chosen in the rail, whose refusal is on the page for half a second at most. | no |
| `R2-23` | 6 | **The page stays open to other machines.** Turning the switch off fails (the server answers with an error, or not at all): "The page wasn't turned off. Try again." The button "Try again" then asks to turn it **on**, and the page says "On." (`switchRow` in `machines.js` turns on wherever no entry of Tailscale is left over). The switch itself still turns it off. | – |
| `R2-24` | 5 | "Pair" is pressed before a code is typed. After that the right code does nothing, by Enter or by the button, and the page says nothing: the pressed button keeps the focus, so the next drawing keeps the form around it and puts a new field into that. The form goes on reading the field of the drawing before (`codeForm` in `machines.js` hands `pair` the `edit` that it was drawn with, and doesn't look it up at the press). | – |
| `R2-25` | 7 | Another program holds the switch's file for longer than five seconds while the switch is turned off. The page is closed at once and the file says so soon after, but the other machines go on being told its address, until this machine's next report of its health: `turn_off` tells them while the file still says "on" and takes that for told, and `settle` in `door.py`, which saves the switch once it can, tells nobody. | – |
| `R2-17` | 5 | An objective is ticked, moved or reworded, the person goes to another view and presses Undo there, and the server refuses it or can't be reached: the message goes as if it were undone. The refusal is kept for the view that shows the objective, and going back there drops it (`O.told` in `objectives.js`, `P.told` in `project.js`), so nobody is told. | no |
| `R2-18` | 6 | The same with the tick or the move itself, when it is refused after the person went on. | no |
| `R2-19` | 4 | In a thread's page an objective is ticked or moved while other ones come before it in its note, and the server refuses it, as when its line is there twice: by then it stands behind "Show all", and the refusal stands beside it there. Nobody is told (`shown` in `objectives.js` counts what is behind "Show all"). | no |
| `R2-20` | 4 | In Settings, Appearance a colour is typed and left, and something that is no colour is typed over it before the first is saved: "Not a colour: write it as #rrggbb" stands there for a moment, then the "Saved" of the first takes its place for good, beside a field that holds the wrong word (`settle` in `settings.js`). | no |
| `R2-21` | 4 | An objective is moved to another section and Undo is pressed. When the one that stood after it is in the note twice, the objective comes back as the last of its section instead of where it was, and nothing says so. That the server puts it last then is meant so (`_moved` in `objectives.py`); what Undo should do is to be decided. | no |
| `R2-22` | 3 | Day or night is chosen in the rail of a work account just before its page hears that the access may have changed: the page loads itself anew, and the choice is gone without a word. The rail gathers a choice for 150 ms before it sends it (`look.change` in `look.js`), and nothing tells `renew` in `server.js` of that. A choice in Settings is safe, since the page takes its field for one that is being typed in. | no |

### What an account may not see (R3)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R3-1` | 4 | An account loses a folder while the person types in a form: what it showed of that folder stays until the person stops typing. | no |
| `R3-2` | 3 | The same with the objectives, a note or a search open: these stay until the tab is shown again. | no |
| `R3-3` | 5 | The approved access can't be read any more, and the person goes to what waits on them: the view shows what it kept of all folders and doesn't say that it is old. The memories stay as well. | no |
| `R3-4` | 5 | A note is open beside the view, and the account loses its folder: the note stays until the person closes it. | no |
| `R3-5` | 3 | "How it got here" is open, and the account loses a folder: the list keeps the names of that folder's notes, since it isn't asked for again. | no |
| `R3-6` | 5 | What a person typed for a compaction isn't sent, the thread leaves Home's list over the night, and the account loses a folder: Home keeps the thread's card as it was last, and its chart names a note of that folder (`onPanel` in `home.js`). It goes once the text is sent or dropped. | no |
| `R3-7` | 4 | A note is opened from another one, and the account loses the folder of the first: the bar still leads back to it by its title, also after the page loaded itself anew, since the way back lies in the browser's history. Its text isn't there. | no |
| `R3-8` | 4 | The server began anew, one question for news fails, and within the second after it the approved access can't be read any more: the account's view stays as it was, with all that it showed, and never says that it isn't up to date. After a question that failed the page loads each document once and then waits until one is answered (`refused` in `live.js`); that once went well, and from then on every question is refused. Nothing new is told to the account. | – |

### An open tab that is old (R4)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R4-1` `R4-2` `R4-3` `R4-4` `R4-8` | 3–4 | A note, the objectives, the memories, a search and Settings stay as they were until their tab is shown again. By design so far (`follows` is false for them), and listed because a person can't tell. | no |
| `R4-5` | 3 | A project's Inputs are read when the view is entered, and never again. | no |
| `R4-6` | 2 | A transcript is deleted: the running server goes on telling the thread from its memory, a new one doesn't know it. The same with its list of how it got here, its split and what it left unnamed (the server's `R4-6`). | no |
| `R4-7` | 7 | An objective is reworded and another one is added before the answer is here: the list keeps the older of the two answers. | no |
| `R4-9` | 5 | Day or night is chosen in Settings and again in the rail before the first answer: Settings shows the first choice. | no |
| `R4-10` | 3 | "How it got here" keeps saying "declared" of a note that was deleted, or misses it for a new one. | no |
| `R4-11` | 5 | The number of tokens beside a compaction's summary stays as it was when it was asked for. | no |
| `R4-12` | 4 | A thread of an account that lost its access: the server gives its document no tag, so the open tab is never told that it changed (`R4-25` in `server/open/` is the server's side of it). | no |
| `R4-13` | 4 | Two drafts wait, one of them is selected, and the other goes, as its Daily was deleted: the selected one is still there and its tick box is gone, as one draft alone has none, while the bar goes on saying "1 selected". | no |
| `R4-14` | 3 | "Changed by this thread" stands only in a tab that showed that thread before. | no |
| `R4-15` | 6 | A note says "changed yesterday" after the person changed it in this very view, and has the old words of the objective in the text below. | no |
| `R4-16` | 4 | Home stays open over a night in which nothing of it changed: it goes on showing the day before, and that day's lines as "Yesterday". | no |
| `R4-17` | 5 | A thread begins a new session with as many routine commands as the last one had: the open list keeps the old ones. | no |
| `R4-18` | 5 | A project's note is deleted while the objectives are open in a hidden tab: shown again, the view says "Couldn't be read" of the project and still counts its objectives and the project itself. | no |
| `R4-19` | 4 | A project's decisions are opened while the server can't be reached: "The decisions couldn't be read: Erudition has stopped." stays when the server is long back, and nothing offers to read them again. | no |
| `R4-21` | 3 | A question that stays without an answer is waited for for ever, in 32 places: "Loading" stays, or a button stays off. Only the question for news and the loads that follow from it give up. | no |
| `R4-22` | 3 | The server answers once with an error and is well again: "Couldn't be loaded" with "Try again" stays in 12 places until somebody presses it or something else changes. | no |
| `R4-23` | 3 | Any view but Home is open, and the server answers the question for Home's document once with an error: the numbers in the tab's title and in the rail stay as they were until something else changes, and the page doesn't say so. | no |
| `R4-24` | 4 | A project, or "How it got here", is opened while the server is gone: once the server is back the view loads again, and its Inputs and the list go on saying that they couldn't be read. The same with three tabs of Settings. | no |
| `R4-25` (the server's) | 5 | The server's side of `R4-12`: it goes on giving the thread's document as it was. | no |
| `R4-26` | 3 | A project is opened while another program holds its note: the view heals by itself, and its Objectives stay without "Add an objective" until it is loaded anew. | no |
| `R4-27` | 4 | Health stays open over a night in which nothing of it changed: "checked 20 hours ago" stays, and a new tab says 44. | no |
| `R4-28` | 6 | What waits for approval is taken back and comes again within the second in which a person presses "See what changes": "Nothing: access is this way already" stays, and nothing says that something waits. The same with the table: when a look fails in that second, the table is loaded anew without what waits, and stays so. Home, whose news it follows (`inHome` in `access.js`), never heard of the moment in between. | no |
| `R4-29` | 3 | What is left of `R4-21`: a change that a person asked for and that is never answered is waited for for ever, in 15 places: its button stays off. | no |
| `R4-30` | 7 | A draft is being edited, a new version comes, and the draft is handled elsewhere: "This page reloads once your text is saved." stays for good, as nothing takes that text any more. It can only be copied or dropped, which the bar doesn't say. | no |
| `R4-31` | 4 | "How it got here" is opened while another program holds the project's note: the list has that note without "declared: always", and nobody asks again (`askTree` in `thread.js`). | no |
| `R4-32` | 4 | The approved access can't be read any more after a restart: the server answers every question with 503, and Settings (all but About) and a search go on showing what they had. The other views say "Not up to date". | no |
| `R4-33` | 4 | The same thread as in `R4-12`, and the first answer to its view fails: "This thread couldn't be loaded" stays until somebody presses "Try again", since the page asks again by itself only for what has a tag or is held (`changed` in `live.js`). | no |
| `R4-34` | 5 | On the list of objectives: one is ticked, Undo is pressed and the answers to that are lost twice. The undo was done, and the page goes on showing the objective as ticked, also after 70 seconds: the list is the one it had asked for by itself before, and it asks for the same one no second time (`load.tried` in `changed`, `live.js`). | no |
| `R4-35` | 4 | The same cause as `R4-33`, with a note or a project that was renamed or deleted, or that the account may not see: its address is opened, the first answer fails, and "This note couldn't be loaded" stays until somebody presses "Try again", where a new tab says at once "There is nothing here to show". | no |
| `R4-36` | 6 | A change of access is applied, and while "Applied" stands there the last other account goes and something waits for approval again: the page lists what waits without "See what changes", so that nobody can approve it until the view is left (`accessPart` in `access.js`). | no |

| `R4-37` | 5 | Settings, "Every machine", stays open in a tab of a work account, and the owner turns the switch: that tab goes on saying "Off." until it is shown again. The owner's own tabs follow it (`machines_mark` stands in their document of Home alone). | – |
| `R4-38` | 6 | A thread's page lists what a summary leaves out. The list fails to load, and the person goes to another view before the page asks again: from then on nobody asks (`askOthers` in `live.js` forgets what no open view wants, and `askUnnamed` in `story.js` takes the list for asked). Back at the thread it offers "Try again" for good. | – |
| `R4-39` | 4 | Another machine's page is asked for while this machine's own server is gone: "Erudition has stopped." stands under the other machine's name, and stays there once the server is back, as if it were said of that machine. | – |

### Errors

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `errors-1` | 3 | A Daily note is held by another program as Home is read: a script fails (`unlinked` or `asDay` in `format.js`), and part of Home isn't drawn. | yes |
| `errors-2` (the server's) | 4 | A setting is saved while another program holds the file of the settings: the server answers 500 with the error's own text, which names the file, instead of saying that it is busy. | no |
| `errors-3` | 3 | A note is opened while another program holds it: the server answers 500 with the error's own text (`_read` in `vaultscan.py`), which names the note, instead of saying that it is held. The page asks again and shows the note once it can be read. | no |

### Cured since

By 08 and 09, on the page that ships. Each path moved up, some with other steps, and holds now:

| Path | Held by |
|---|---|
| `R1-1` | `line-in-its-field-as-the-page-reloads` |
| `R1-2` | `objective-typed-as-its-note-is-renamed` |
| `R1-3` | `compaction-text-typed-while-it-is-asked-for` |
| `R1-5` | `reword-unheard-and-taken-out-again-as-the-server-begins-anew` |
| `R2-1` | `approved-as-the-access-goes` |
| `R2-2` | `reword-whose-answer-is-lost`, `reword-whose-answers-are-both-lost` |
| `R2-3` | `discard-refused-in-another-view` |
| `R2-4` | `discarded-while-the-server-is-away-then-reloaded` |
| `R2-5` | `reword-on-the-page-before-its-answer`, `typed-on-while-a-reword-is-on-its-way`, `objective-ticked-without-a-net-while-another-is-added` |
| `R2-7` | `draft-approved-while-its-projects-note-is-held` (the rest was `R2-15`) |
| `R2-11`, `errors-2` | `setting-saved-while-its-file-is-held`, on the page and on the server alone |
| `R2-10` | `day-or-night-that-isnt-saved` |
| `R2-12` | `memory-saved-while-its-file-is-held` |
| `R2-13` | `approval-refused-behind-show-all` |
| `R2-15` | `draft-discarded-while-its-daily-is-held` |
| `R2-17` | `undo-refused-in-another-view` |
| `R2-18` | `tick-refused-in-another-view` |
| `R2-19` | `tick-refused-behind-show-all` |
| `R2-20` | `wrong-colour-typed-as-the-one-before-is-saved` |
| `R2-23` | `machines-turning-off-fails-and-is-tried-again` |
| `R2-24` | `machines-pair-pressed-before-a-code-is-typed` |
| `R2-25` | `machines-turned-off-while-its-file-stays-held` |
| `R3-1` | `part-of-the-access-goes-while-a-draft-is-edited` |
| `R3-2` | `objectives-of-a-project-no-longer-lent` |
| `R3-3` | `access-that-cannot-be-read-after-a-restart` |
| `R3-4` | `access-goes-while-a-note-is-open-beside-the-view` |
| `R3-5` | `access-goes-while-how-it-got-here-is-open` |
| `R3-6` | `access-goes-while-a-text-keeps-a-card-on-home` |
| `R3-7` | `access-goes-to-the-note-before` |
| `R3-8` | `access-breaks-after-a-question-that-failed` |
| `R4-1` | `state-changes-in-an-open-note` |
| `R4-2` | `objective-reworded-by-a-program` |
| `R4-3` | `memory-written-while-the-list-is-open` |
| `R4-5` | `inputs-counted-as-sessions-read` |
| `R4-7` | `objectives-whose-answers-crossed` |
| `R4-8` | `access-asked-for-while-settings-are-open` |
| `R4-9` | `night-chosen-in-the-rail-and-in-settings` |
| `R4-11` | `what-fills-a-thread-is-heard-beside-how-it-got-here` |
| `R4-15` | `note-changed-from-its-own-page` |
| `R4-16` | `home-over-a-quiet-night` |
| `R4-18` | `project-deleted-while-its-objectives-are-open` |
| `R4-19` | `decisions-asked-for-without-a-server` |
| `R4-21`, `R4-29` | `question-never-answered`, `change-that-is-never-answered` |
| `R4-22` | `note-refused-once` |
| `R4-23` | `home-fails-once-beside-a-thread` |
| `R4-24` | `project-opened-while-the-server-is-gone` |
| `R4-26` | `objectives-while-the-projects-note-is-held` |
| `R4-27` | `health-over-a-quiet-night` |
| `R4-39` | `machine-pressed-while-the-server-is-gone` |
| `errors-1` | `daily-held-beside-a-thread` |
| `errors-3` | `note-opened-while-it-is-held` |

26 paths are open: 24 of the page and 2 of the server alone.

## How the walker is held to its rules

- `run.py --teeth` plays 199 small walks against a page or a server that is broken on purpose, one for each kind of claim, for each rule, and one with nothing broken. Each has to be found by the name that stands beside it. A claim that goes blind to its broken page turns the job red; one without a broken page can go blind unseen.
- CI plays both of these in two halves (`--part`), each on a machine of its own: with 164 broken pages and 280 paths (199 and 293 by now) one machine came near the job's ten minutes, and passed them on a day when the browser took three minutes to install.
- `run.py --saved` plays every path of the page, and `run.py --server --saved` and `tests/test_walks.py` those of the server alone. An open one that holds is a failure ("it holds now, so it can move up"), and so are an empty folder, a path that `known.json` doesn't list, a step that can't be taken any more, and a held path that passes over something else than the list says.
- `tests/test_walks.py` holds the names over `paths/open/`: no `*` for a view, none at all for R3, and a cause only from a list of causes that `oracle.py` checks.

Faults that were put into a copy of the product one at a time, with one walker left alone with each for 9 to 15 minutes:

| Fault | Found after | As |
|---|---|---|
| No thread's document is ever tagged | 13 s | R4 |
| No project's document is ever tagged | 27 s | R4 |
| Signing out forgets a line for the inbox | 63 s | R1 |
| The page takes a lost access for a stopped server | 61 s | R1 |
| A reworded objective is cut at 40 characters | 111 s | R1 |
| A line for the inbox is cut at 60 characters | 164 s | R2 |
| Saving a memory drops the rest of it | 331 s | R2 |
| Approving a draft removes the one beside it | 14 s | R2 |
| The owner's line lands in another account's inbox | 44 s | R2 |
| A tick ticks a second objective | 18 s | R2 |
| A tick carries yesterday's day | 42 s | R2 |
| A new objective lands in another section | 42 s | R2 |
| A setting drops those of the other accounts | 276 s | R2 |
| A memory that comes back is missing from its list | 88 s | R2 |
| A draft is approved in its old words | 50 s | R2 |
| A question of the page is never answered | 85 s | R4 |
| "Erudition has stopped" stays when it is back | 39 s | R4 |
| What failed once is never asked for again | 162 s | R4 |
| Midnight changes no document | 43 s | R4 |
| The page doesn't draw anew at midnight | 130 s | R4 |
| A note that another program holds is read as empty | 32 s | R4 |
| A refusal of the server is taken for done | 72 s | R2 |
| The same, only for the second try | 315 s | R2 |
| Discards that are sent as the tab goes are refused | 223 s | R2 |
| Names of files that the account may not know | 13 s | R3 |
| Search shows notes of every folder | 62 s | R3 |
| The rail names every project | 6 s | R3 |
| A draft that is being changed goes, and its text with it | 453 s | R1 |
| The page loads itself anew over a text that isn't saved | 299 s | R1 |

A fresh reader planted 17 faults on 2026-12-26 and led the walker to each by hand. It walked past five of them, which are these. It is told of all 17 now, each played once by the same way with the walker as it is (2026-12-28, on the page that ships); whether it comes to them by itself wasn't tried.

| Fault | Told as |
|---|---|
| An approved draft is logged under another project | R2 approve |
| An approved draft of an earlier day lands in today's Log | R2 approve, with harm to a Daily |
| Ticking an objective deletes a heading | R2 tick, with harm to a project's note |
| A reworded objective lands at another place in its list | R2 reword, with harm to a project's note |
| An account is given the title of a deleted memory that it may not see | R3 memories, in the answer |

Another fresh reader planted ten faults on 2026-12-28 and led the walker to each by hand. It walked past three, which are these, and is told of them now. For the first two there is a page or a server in `teeth.py` that is broken so; the third is held by a hidden project in the built world.

| Fault | Why it was walked past | Told as |
|---|---|---|
| A memory is saved over what another program wrote since, without a word (a draft likewise) | A word of another program could go as soon as any answer had brought it to the tab, shown or not. Now it may go once it stood on the page, or in a field of it | R1 on the disk |
| An objective that is opened again keeps the day on which it was done | The right to tick a line didn't look at the day of one that is open | R2 tick, with harm to a project's note |
| The search offers an account the names of all projects | The only hidden project was named in a note that the account may read, so its bare name counted as known | R3 search, in the answer |

A fourth reader read only what was done about these, the same day. It led the walker to nine more faults by hand; two were walked past, an answer that names the archive's notes or the owner's memory files to an account, and it is told of such names since. It also found one false alarm, a memory that is deleted from its folded card, which is gone. The next reader found that its cure had opened a gap: a deleted memory of which the trash has an empty copy or none was passed over. The claim of a delete asks for the copy now.

A sixth reader put 15 faults into the product on 2026-12-28, one at a time, once the machines were walked. The walker was blind to nine, all about codes and pairings, and nothing here said so. It is told of each now:

| Fault | Why it was walked past | Told as | By the saved path | Steps that one walker took to it, `--at machines` |
|---|---|---|---|---|
| Who is paired by a code puts all others out | What was written while a code was typed counted as another program's work | R2 a code typed there, with harm to the switch and who is paired | `machines-code-typed-at-another-one` | 7 |
| A used code pairs a second machine | A code was held against the page only if no tab had ever shown it | R2 code, taken though it was used already | `machines-code-typed-again` | 29 |
| Five wrong tries don't end a code | The path said so in its name, and no claim looked | R2 code, refused for another reason; R2 code, taken though it was typed wrong too often | `machines-code-runs-out`, `machines-code-tried-by-a-program` | 89 |
| A wrong code is said to have run out | Any words of a refusal were taken for the reason | R2 pair, refused for another reason | `machines-code-of-another-one-typed-here` | 165 |
| After a pairing the page says "The code has run out." | Nobody read that sentence | R2 code, said to have ended another way | `machines-code-typed-at-another-one` | 253 |
| The question in one machine's row names another | Nobody read the question | R2 remove, asked about another machine | `machines-code-typed-at-another-one` | 11 |
| The server lets an account turn the switch, show a code and remove a machine | Only a page that came from elsewhere asked in vain | R2 the owner's alone, done for an account | `machines-work-account-hears-of-the-switch` | 2 |
| "Paired" and "last used" have each other's day | Only the names were compared | R2 who is paired, with other days | `machines-code-typed-at-another-one` | 24 |
| A code stays open after it was used | It was noticed only by the button that was missing | R2 code, shown though it was used already | `machines-code-typed-at-another-one` | 11 |

Each number is one walk of one seed: the walker gets there by itself, and how soon is luck. Before codes were typed mostly at the machine that isn't paired yet, the first three of them weren't found in 266 to 445 steps.

A seventh reader looked at that round and put more faults in. These were walked past, and are told now. Each has a server or a page in `teeth.py` that is broken so, which the judge of before passed over, but for the last one: there no such code was ever typed.

| Fault | Why it was walked past | Told as |
|---|---|---|
| A new pairing has the hash of the machine's name in place of its secret's, so that whoever knows the name gets in; the secret from before stays good beside the new one; the pairing is dated three days back | Only that the machine is in the file was looked up | R2 code, taken and its pairing is written wrong |
| A code is good for five minutes only, or until the first wrong try | Nothing was asked of the page as long as the code was good by the walk's own account, and no walk waited for less than its whole time | R2 code, said to be over though it is good |
| The door answers "between", or an error, to each right code | Such an answer was never judged, as there can be a reason for it. It is excused now only where there is one: the server is gone, Tailscale answers nothing or doesn't run, or its entry leads elsewhere | R2 code, refused at another machine |
| "desk-pc is removed." once `old-pc` was | The sentence was looked for, and another one in its place wasn't read | R2 remove, told of another machine |
| A code pairs by its first half, or whatever its last sign is | Each wrong code was the right one with its first sign at the end | R2 code, any other one is taken |

The ways that lead there hold by `machines-code-nearly-right`, `machines-code-pairs-a-machine-again`, `machines-code-typed-while-tailscale-is-silent` and `machines-removed-while-its-file-is-held`.

One stays unfound after 30 minutes: an older answer to a view that is drawn over a newer one. It also couldn't be brought about by hand. Seen only when the walker was led there by hand: a deleted memory takes the next line of the list with it (one walk of 9 minutes deleted a single memory), and "Signed out" is said when no server heard it (two of 17 times that it was pressed no server was there, and each time something else came first).

## What it can't see

The walker finds what breaks one of its claims, on a way that it takes: a word of the page that isn't so on the disk, a line of a file that nobody had a right to change, a mark that an account may not see, a tab that shows something else than a new one. It has no claim for anything else, and an hour takes only a part of the ways. So a run without a find says that these claims held on the steps it took, and nothing about the page beyond them. Two fresh readers planted eight faults that it walked past until 2026-12-28, and there will be more. These are the blind spots that are known. Each is an exemption in `oracle.py`, `ledger.py` or `play.py`, or a thing that the walked world doesn't have.

**Not judged at all**

- Text that was typed when the account loses its access: the page forgets it with the login, and the walker doesn't call that a loss.
- What a tab sent as it went, when the server is killed right after that: whether the server still did it is luck.
- What had no answer yet when the browser asked whether to leave the page and the person left. That the browser asks where nothing would be lost is no finding.
- What became of a change of which the page says "No answer came, so this may be saved already", and of a draft or a line of a tab that was shut out and says that it may not be saved: neither claims anything. That the page says the first of a change that was answered is a finding.
- What the page said that it did, once another program changed the same thing: from then on the disk says nothing about the page.
- A button that does nothing and says nothing, when what it does is so already or its view went meanwhile. Else that is a finding.
- A button that does nothing and says nothing while the page says at its top that Erudition has stopped, or as long as another question of its tab has no answer.
- Enter in a form that shows no Save (one of a draft that asks whether to drop what was typed, or of a thing that is gone), or in a text for a compaction where the view offers none, and Save again in a form whose first save has no answer yet: nothing is expected of either, and the text has to stay.
- A control that says it can't be pressed (`aria-disabled`): nothing is expected of a press. That it says so for good is found only where a new tab shows it otherwise.
- "Mark seen" and "Apply" pressed again before the first press has an answer, and a setting or a skill that the page shows as chosen already: the page asks for nothing then, and nothing is expected of it.
- A refusal that comes while the person writes something else in the same view: the page shows it once they stop, and the walker looks for it then. That nothing says so before is no finding.
- "Mark seen" that stays after its press, when another program wrote something that the view hadn't shown yet: that may be new still. Whether it is, the comparison with a new tab tells once no form is open.
- What is refused after the same thing was asked for twice, or after a first time whose answer was lost: the first press may have done it, so that "Not saved" isn't held against the disk. "Saved" is.
- What was sent from a form that the person drops before its answer is there: it may be done or refused, and the page owes no word of it. That a refused one did nothing is held, and that a done one is so.
- "This is gone. Your text is still here to copy." of a draft: it says neither that the draft was approved nor that it wasn't. Said of one that still waits it is a finding.
- A setting or a switch that is refused after the person went to another view: the page tells it only in the setting's own row, and the walker doesn't go back to look.
- A compaction that is asked for again within a minute after an answer that never came, and nothing else in between: one message for both presses is right, since the page asks under the same id. Once the server began anew, one for each is.
- A draft whose approval with new words fails while the view that the person went to couldn't be loaded: its form comes back there without a reason, which stands beside the draft only once the view is loaded. The walker waits for that for a minute.
- A refusal that stands beside another thing than its own, or in the message of another draft: it is read as that one's. That the right place says nothing is a finding only when the page says nothing at all.
- What another tab or another program changed on the same thing at the same time: then only "done" is judged, not a refusal ("nothing of it was done").
- A tab that is hidden: it is looked at when it is shown again, or at the walk's end.
- A word that an account may no longer see and that flickers up between two looks. One that it may never see is caught in every frame.
- What an account may not see and has no mark. Every hidden title and text of the built world has one, and a hidden file whose name has none is looked for by that name (`HIDDEN_NAMES` in `world.py`); a test holds the world to both. Not looked for are: the name of the one hidden project that a note of the account's links to, the name of a hidden memory's file without its `.md` (`style` is a word like any other), a day of the Daily, the path of the folder that is lent and then isn't, the lines of its own project that an account saw before it lost all access, and the name of a zone in a change of access that nobody approved yet.
- What an account may no longer see, as long as the approved access can't be read and the view says "Not up to date" or will say so once the person stops writing.
- The lines of the Log and the drafts of a project that an account may log to and not read: Home, the Log, Search, what waits and its thread's page list them, as the tools do. Its own memories, whatever becomes of its zones, as long as it may do anything at all: they lie in its own folder.
- A word of another program that stood on the page, or in a field of it, when the walker looked or pressed something: from then on the person may save over it, also when it stood where they wouldn't look for it. Once they pressed Save, no tab is held to it any more, also when that save was refused.
- A memory that is deleted with something in it that its person wasn't shown, as its card was folded: the page had been told of it, and the trash has all of it, which is held.
- A second press of the same thing that is refused in the same words: that nothing new is said is no finding.
- An "Add an objective" that is done while its form holds other text by then: that nothing says so is no finding. That the first text is in the note is held.
- A tab that was shut out for a reason: when the access is given back, or can be read again, it isn't looked at any more.
- "Sync now" and "Try again" that do nothing and say nothing. Every other button that writes has a claim. After a sync only "Synced" is judged, and only when nothing else was done since it was pressed.
- A tab that didn't come to rest, or that was told as such: it isn't judged there again until the person does something in it.
- The switch while it turns, for a minute and a half: the page says "Turning…", and what is so by then isn't settled. After that "Turning…" is a finding.
- Why the page of another machine doesn't open, as long as Tailscale here is slow, silent or refuses: more than one reason is true then. Otherwise the page has to say the one that is so.

**Not held on the disk**

- Blank lines, spaces at the end of a line, and which line ending a file has.
- The hour that is noted with a line for the inbox, a decided draft, a deleted memory, an approval or what was marked as seen. The day of a tick is held, and that an objective which is open again has none.
- What the server keeps for itself under `.erudition`: logins, addresses, counts, the results of the doctor and of a sync, everything about a session that can be made again. Held are the settings, the trash, what was kept, what was decided, what was seen and whose a thread is.
- Files that are no `.md`, `.json`, `.jsonl`, `.toml` or `.lock`, and what a commit says.
- Of a transcript only that it changed.
- Of the file with the switch: the port, the machine's name in the tailnet, which entries of Tailscale are the page's own, and the day on which a paired machine last came by. Held are the switch, and who is paired since when. That the address on the page has that port and that name is held on the page.
- Of the rules in an account's settings that an approval writes: that the vault and the owner's transcripts are closed, the account's own repo just as far as it may not read or write its zone, and that no other rule goes. Whether the list of the other places is whole isn't judged.

**Not compared with a new tab (R4)**

- A view while a form is open in it, a text is selected or an Undo runs: it is compared once that is over, or at the walk's end. The same with "Try again" and "Syncing…" while a person types.
- Home while a text for a compaction stands in it, and "Who may do what" with ticks that nobody applied: both are this tab's own.
- What stands below "Not up to date: …": the page says itself that it is old.
- A view of which one part says that the list of accounts can't be read (Settings' "About"): the rest of it isn't held to say that it is old.
- A note that is open beside the view.
- A page that says that it "reloads once your text is saved", as long as there is such a text.
- Where an objective stands on its project's page after the person ticked it or opened it again there, and which one is marked "Next" then: both wait until the view is left.
- A tab whose access is taken away, as long as it wasn't told so: its login counts as over only from then on.
- A view that is late: by 2 seconds everywhere, by 6 in Settings and for day or night, by 11 in Health's notes, by 16 in "How it got here", by 62 in a project's Inputs and Roadmap. Once the net or the server is back, by 5 more.
- How long the page waits for an answer: a question that it gives up by itself has two minutes, any other 30 seconds. It waits longer each time that it asks again.
- "Try again" that goes away by itself within a minute: the page asks ever more seldom for what couldn't be loaded, and at the latest after 60 seconds.
- What the map lists under `alone`: things that only the tab itself knows, once it asked for them.
- "Synced a minute ago", "As of", toasts and what a tab says in a status line of its own doing: `PASSING` in `oracle.py` and in `page.js` lists them. A status line that says something wrong is found only where R2 has a claim for it.

**Not told as an error**

- What the browser itself logs about an answer that says no or a server that is gone, and about sizes that changed while they were measured (`EXPECTED` in `stage.py`).
- What the page does with an answer that this server never gives. The walker answers a question in the server's place only as the server does (busy, broken, gone, or no answer).

**Not in the walked world**

- A real Windows, a real T3 Code, a browser other than Chromium, a phone, a screen reader.
- Two machines that sync with each other: each of the two vaults has a remote of its own, so nothing that is done on one comes to the other.
- A code that is shown by one of the two servers and typed at the other. They are paired from the start, and codes are walked with a played machine whose door alone answers. For the same reason a walk can't pair the two again once one removed the other.
- A third machine's page, and a page there that leads on to another one: the page offers no such way, and the walker holds that it doesn't.
- How long a browser waits for a machine that sleeps: the played one hangs up at once.
- Tailscale that stops on this machine while a tab is at the other one: the tab goes on there, as the played tailnet doesn't ask for it.
- How it looks: overlap, contrast, a control that is there and can't be reached. `scripts/ui_check.py` looks at that.
- How fast it is. Time is the walker's own, so a view that takes a real second too long is as good as one that doesn't.
- Installing another version from the page: it is only offered here.
- A real Tailscale, a real tailnet and its certificates. `tests/ui_world.py` plays the program and what it answers, and `tailnet.py` the machines behind it. No process of a walk finds the real one: `child.py` holds that, and a test.
- The page of a machine that a code opened: only its door is played, so the walk stays here after its name is pressed.
- A race inside the server within one look, and a view that is old and heals at its next question a second later.
- What a status line tells a screen reader about the view before this one.
- Files of a real size: the built vault has 4 projects and 3 threads.

**About codes and pairings**

- What becomes of a code once the switch was pressed, the server began anew, or the answer to "Show a code" was lost: the walk can't tell which code is good then, and judges none until a tab shows the next. So a code from before that still pairs isn't found.
- The last five seconds of a code's ten minutes: either answer is right.
- How long a code is said to be good still, in the line below it. That it is over too early is found once it is.
- Why a code pairs nobody while the server is gone, or while Tailscale answers nothing or doesn't run: any answer of a door that can't be reached is taken. While another program holds the switch's file, no code is typed at all.
- A code that is nearly right, typed at this machine: here a wrong one is the right one in another order, or a word.
- Why `desk-pc` takes no code, when one is typed for it here. Only what the played door of `old-pc` said is known.
- Which of several codes a tab speaks of that didn't show the last one itself: what it says has to be true of one of them.
- That "last used" moves on when a machine opens this page: no machine of the walk opens it. The day that stands in the file is compared, and that a pairing ends after 30 days without use.

**At the other machine**

- A find has the same name there as at home. So a fault that is there alone, and looks like an open one, counts as that one.
- What becomes of the half-typed line when the tab is closed at the other machine: it goes with the tab, unasked, and the walker doesn't call that a loss.
- Where the way back led, when the person did something else before the page had come to rest.
- That page, while nothing runs there and it is loaded anew: Tailscale's own empty answer stands there, and nothing of Erudition.

**Known by a wide name**

- "…, until its tab is shown again" (`R4-4`, a search; `R4-37`, the machines for a work account) stands for all of a view that isn't told of changes: the walker shows the tab again and looks whether that cures it. A second fault in such a view that is also cured by showing the tab goes by the same name.
- "…, after its transcript was deleted" (the server's `R4-6`) stands for all that the server says of such a thread, and with it for the number of threads in the rail and the ridge of the first one.
- One failure of a step ends its walk's judging of that step: what else broke in the same look is found by another walk.

## Left for 09

- **`R4-20`, not judged** (6 steps, `--seed lambda --page --walks 8 --walkers 1` with the walker as it was first handed in): "How it got here" is open, the thread compacts and asks, and then changes a note. The list stays at 3 items, a new tab shows 4. The page asks for the list again when the thread's tokens, compactions, state or subagents change (`askTree` in `thread.js`), and none did. Whether a real transcript can grow by an edit and keep its number of tokens has to be looked up: if it can't, the built vault has to raise it.
- **Seven of the 309 ways stayed under 20** for both accounts together in the last two hours and the aimed runs after them (above). The ticket asked for 20 of each in one hour.
- **Rare ways take long.** What needs three things in a row (typed, put down, and a new version comes) came up about once in ten minutes for each walker.

## Bombadil beside it

Bombadil 0.9.0, tried once on the same built vault, in a sandbox without a network and in a folder that is gone again: 12 runs of 60 s, 12,855 actions (about 1,070 a minute in one browser), with four properties of our own written for it (typed text stays, no other host, no error, no marker of another account).

| | Bombadil | the walker |
|---|---|---|
| Actions a minute | about 1,070 | 92 to 206 for each walker |
| Faults found | 2 (`R1-1` in every run, first after 2 to 37 s; `errors-1` in one run of twelve) | all of the above |
| Found by it alone | none | all but those two |
| Can tell R1 | what leaves a field, yes; what became of it on the disk, no | yes |
| Can tell R2 | no: it sees the page and not the disk | yes |
| Can tell R3 | only by words that are given to it | yes, also in storage, history and answers |
| Can tell R4 | no: it has one tab and no new server to compare with | yes |
| Things beside the page (another program, a second account, the clock, the net) | no | 106 kinds (76 when it was compared) |
| The way to a fault | the whole run | cut to its shortest, played again from a new world |

It is five to ten times as fast because it waits for nothing and compares nothing. It can't put the vault back between two tries, and the page's login is good once, so a run can't be repeated or shortened. It joins nothing of ours.
