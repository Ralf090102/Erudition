# 09 project-page: eval

## Checks

1. **Claude-runs.** Tests of `due`, `shown` and `next` by a table: every form in `prd.md` 2 and 3 and its edge cases, with the day played by `in_zone`. An objective with a day is ticked on the page, and the note's line has its tick and its date.
2. **Claude-runs.** Tests of `activity.days`: the 28 numbers equal a count of the list's own entries by day over all its pages, for the owner and for an account that may read a part; a summer-time change; and the document is made anew when the day ends (`tests/test_changes.py`).
3. **Claude-runs.** Page check: with a question, a draft, a blocked project, a Next with and without a day, and with nothing: what the panel shows, and that there is exactly one panel and at most one filled button.
4. **Claude-runs.** Page check: a draft is changed, kept and discarded in the panel; a text begun there stays through news, a reload for another version and the arrival of a question.
5. **Claude-runs.** Page check with the mouse and with the keyboard alone: "More" and a press on the text open and tick nothing; a press up to 16 px from the box's middle ticks; two ticks in one group and one Undo leave every row in its place until the view is left (06, check 7, holds here).
6. **Claude-runs.** Page check: with 60 objectives, 85 decisions and 480 entries, Objectives, Decisions and Activity are together at most a third as high as in 0.29.0 at 1380 px. In Why, Decisions, Objectives and Activity no text that isn't opened takes more than one line, but what is due or in a thread.
7. **Claude-runs.** At 400, 700, 979, 980, 1380 and 1616 px: nothing is wider than the view, the order is that of `prd.md` 10, the 28 bars take one stop of Tab, and axe finds nothing.
8. **Claude-runs.** A project without objectives, one without Why, one without any entry: no empty half of the panel, no head without content.
9. **Claude-runs.** `tests/test_canary_v6.py` with an account that may read the note but not the project's Log: no number tells of what it may not read.
10. **Claude-runs.** The project's document costs no more than a tenth more than in 0.29.0 (`scripts/page_speed.py`, in turns).
11. **Claude-runs.** What a release needs (`plan.md`), for `release/0.30.0`, with the screenshots at 1380 and 1616 px in both appearances for the user.
12. **User-checks:** open the project you know best: do you see in five seconds what is next and how it stands?

## Done when

1 to 11 are green. 12 is asked with the release.
