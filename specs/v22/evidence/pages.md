# The open page stays current (2026-12-27)

Measured for ticket 08 on the Mac (16 GB, busy with other builds), on built vaults. No real vault was read.

## What an account sees whose access is taken

Four tabs of the work account side by side, the page's own headless browser, the owner's change made by another program (`check_what_an_account_may_no_longer_see_is_gone_from_its_open_views`).

| After the approval | In the open tabs |
|---|---|
| 0 s | everything still stands |
| 0.4 s | the project's note is gone, with words of it chosen: "There is nothing here to show: no such file, or no access to it" |
| 0.7 s | Objectives is without the project, while an objective is being typed: "This is gone. Your text is still here to copy.", with the typed text |
| 0.9 s | another note of the zone is gone |
| 1.3 s | after the account's folder went to another account: its memories are gone |

That was the slowest run, with other builds at work; in a quieter one each was gone after 0.1 to 0.3 s. The limit in the check is 2.5 s. In 0.24.1 all of it stood until the view was read again.

An account that loses the page altogether was told so within a question before, and is now as well.

## What following costs

Processor time for the looks of one second in which nothing changed. 2,000 sessions of the last 60 days in 100 folders with a memory each; the largest the tests build.

| Open | Time |
|---|---|
| Home alone | 5 to 10 ms |
| Memories, every session looked at each second | 45 ms |
| Memories, as built: beyond 200 sessions a look at them serves for longer, a second for each 200 | 18 to 23 ms, in most seconds within 1.5 times Home |
| A note, Objectives, Settings | no difference to Home that can be measured |

A full look at 2,000 sessions takes 37 ms and happens every ten seconds then. So with 2,000 sessions, a session that opened a memory is seen up to ten seconds late in "To tidy"; a memory's own file always shows at the next question, and a person who loads Memories has all of it looked at.

## A project's document

| Built project | Before | After |
|---|---|---|
| 120 decisions, few objectives | 12.2 KB | 12.3 KB |
| the same with 60 ticked objectives | 25.9 KB | 21.2 KB |
| the same with 110 ticked objectives and ten more threads at work | 48.8 KB | 39.5 to 40.0 KB |

The limit is 45 KB. The page's second request, which brought the objectives once more, is gone.
