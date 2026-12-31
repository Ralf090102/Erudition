# 08 memories-reader: eval

## Checks

1. **Claude-runs.** Tests of the split, by a table of written lines: with both parts, with one, with none, with brackets after the day, with "Why:" twice, with a wrong date. Home's list and the project's page give the same parts for each line.
2. **Claude-runs.** With less than 1100 px of room (400, 700 and 808, today's widest) the boxes and words of the view are those of 0.28.0, but for a decision's title (10), the words of the button and the word that stays (9).
3. **Claude-runs.** Page check at 1100, 1380 and 1616 px: the reader shows the first new one on opening; nothing was written to the mark or the address; the button writes the mark once and the reader then shows the newest memory. Drawn narrow right after opening, no fold is open; drawn wide again after two folds were opened, the second one is chosen.
4. **Claude-runs.** Page check with the keyboard alone and 200 rows: one Tab into the list, Down five times, one Tab into the reader, Edit, type, choose another, come back (the text is there), Save. Then "Next" to the last row, where it is disabled. Then Back: the view before Memories. Down held over 200 rows changes the address once.
5. **Claude-runs.** With 0, 12, 13, 51 and 250 new: what is listed, "All n" and "and n more" are right, and with 200 the part `new` of the document is under 100 KB. The document is made within its target (`speed`, on a built vault), and a page check draws the view with 200 new ones in under 200 ms on the quiet Mac.
6. **Claude-runs.** The word in the field stays after the page loaded itself anew, and narrows the same rows. `R1-4`'s saved path moves up to `scripts/walks/paths/`.
7. **Claude-runs.** Back to an address with `?open=` shows that memory, in the wide and in the narrow form (the check that the backlog misses).
8. **Claude-runs.** The chosen one is deleted elsewhere, by a file that goes, and by an account's rights that shrink: the reader shows another one, and for the account nothing of the old one is on the page within a second. `tests/test_canary_v6.py` covers the new fields.
9. **Claude-runs.** Every row of the table "States" is in a page check.
10. **Claude-runs.** axe finds nothing in either form. A screen reader's words are told once for each choice (the page's `status` is read).
11. **Claude-runs.** What a release needs (`plan.md`), for `release/0.29.0`, with the screenshots at 1380 and 1616 px in both appearances for the user.
12. **User-checks:** read what is new in it once, on either machine: is it quicker to read than the list was?

## Done when

1 to 11 are green and the backlog has lost `R1-4` and the missing check. 12 is asked with the release.
