# 02 declared-inputs: eval

## Checks

1. **Claude-runs.** `tests/test_inputs.py`: the format's example gives the inputs written out by hand. A table for each rule: words between targets; `Always:` and `WHEN`; no `why`; `why` with a colon in it; two targets of both kinds; `[[Note|alias]]`, `[[Note#Heading]]`, `` `a b.md` `` (unusable), `` `release` `` in the why (words), the current `` `specs/vN/plan.md` `` after two other targets, `` `../x.md` ``, `` `~/x` ``, `` `C:\x` ``, `` `specs\board.md` `` (read as `specs/board.md`), a code fence in the block, a nested list item (not an input), an area note (none).
2. **Claude-runs.** `matched` and `prompt_words`: `planning` matches "Planning v20." and not "planned"; `pre-release` matches itself, `release` matches "pre-release"; a word with an accent; an empty prompt.
3. **Claude-runs.** `versioned`: `specs/vN/plan.md` with v2, v9, v10 → v10's; with a v11 that has no plan → v10's; none → None; a link out of the folder → None.
4. **Claude-runs.** `hint_line` at 300 characters with a long why, then with long targets; `is_hint` on its output, inside a longer text, and on another hook's text. L16: one case per bullet of rule 10, each failing with its check removed; the example note gives no finding; a note without the block gives none; lint of a vault without `projects_root` says nothing about repo paths.
5. **Claude-runs.** As an account whose note has `repo:` set to a repo of a zone it can't read, and declares a file of it and a note it can't read: the findings of a repo folder that is there with the file, there without it, and not there at all are the same (none). The canary sweep plants markers in both and passes.
6. **Claude-runs.** `erudition lint` over the vault takes at most 10% longer with the rule than without, on a built vault of 1,000 notes with 20 project notes that declare 8 inputs each.

## Done when

1 to 6 pass, 1 to 5 shown failing first.
