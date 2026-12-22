# 02 declared-inputs

The `### Inputs` block of a project note, read once for lint, the hints (04), the tree (03) and the comparison (05) (D2, D9).

## The format

```markdown
## Links
### Inputs
- always: [[my-app-Gotchas]], the traps
- when planning, version, backlog: `specs/board.md`, `specs/vN/plan.md`, what is decided and open
- when release, publish: `README.md#Releasing`
### Other
- [[Another-Note]]: what it is
```

## Behaviour

1. `inputs.declared(note) -> list[Input]` (new module `inputs.py`): the inputs of a parsed note, in order; `[]` for a note whose `type` isn't `project`, or without the block. Frozen dataclasses:
   - `Input(line: int, words: tuple[str, ...], targets: tuple[Target, ...], why: str)`, `line` the note's line index, `words` casefolded and empty for `always:`; a fifth field, `label`, is `always` or `when planning, version, backlog` as written.
   - `Target(kind: "note" | "repo", path: str, heading: str, said: str)`: `path` the link's note as written or the repo path with `/`, `heading` without `#`, `said` the target as the note spells it (`[[…]]` or `` `…` ``).
2. The block is the `### Inputs` directly under `## Links`, up to the next heading of level 3 or less. Its lines are the top-level list items, outside code fences.
3. A line is `always:` or `when <words>:`, case aside, then its targets: every wikilink and every backticked path after that first `:`. What stands after the last target, without its leading comma or colon, is `why`. Words between targets are nothing (`the current` before a path). So a path or a link named in the why is a target too.
4. `words`: split at commas, trimmed. An entry is a word when a prompt can hold it (rule 7): letters, digits and `_`, with hyphens between. `planning a version`, `ui.py` and `c++` match nothing.
5. A backticked text is a target when, before its `#`, it looks like a path: it holds a `/` or `\`, or its name has an extension or is `Makefile`, `Dockerfile` or `LICENSE`. `\` is read as `/`. One with a space, an absolute one (`/x`, `C:\x`, `~/x`) or one with a `..` part is a path that can't be used: no target, and L16 says so. Any other text in backticks (`` `release` ``) is just words.
6. `inputs.matched(input, words: set[str]) -> str | None`: the first of its words that is in `words`; None for `always:`.
7. `inputs.prompt_words(text) -> set[str]`: the words of a prompt, by the rule of 01's `Record.words` (one function, here; 01 gets its own copy only until the merge: the coordinator makes `sessions` use this one).
8. **The hint's form**, shared by the hook that writes it (04) and the reader that knows it: `inputs.hint_line(project, word, targets, why) -> str` gives `[[my-app]] declares for "planning": <targets> (<why>). Read what you need.`, at most 300 characters: the why is cut first, then whole targets from the end, never a target in its middle. `inputs.hinted(text) -> str` gives the targets and whys of such lines in a text, empty when it holds none.
9. `inputs.versioned(path, folder) -> str | None`: `path` as it is when `folder/path` is a file inside `folder` once links are followed; with a part that is exactly `vN`, the same path with the highest `v<number>` for which that file is there; None when there is none.
10. **Lint L16** (warn), on project notes:
   - a list item in the block that is neither `always:` nor `when …:`, or that has no target;
   - `when` without a word, and each entry that matches nothing (rule 4): "`planning a version` matches nothing: write single words, separated by commas";
   - a path that can't be used (rule 5);
   - `[[Note#Heading]]` whose note is there and holds no such heading; `` `file.md#Heading` `` likewise, when the repo can be read (next rule). A link to no note stays L7's;
   - a repo path that names no file, only when the note's `repo:` names a folder that is on this machine (`roadmap.repo_folder`) and is there. Otherwise nothing is said about repo paths. `vN` as rule 9;
   - more than 8 inputs;
   - a `### Inputs` that isn't directly under `## Links`: "not read there".
11. A lint run for an account (`stop_check` with `visible`) says nothing about a repo or a note the account may not read: a finding about a target it may not read is dropped whole, and whether it may is judged before the folder is looked for. `lint_vault` gets what it needs to tell (`projects_root`, and which repos and notes are readable) as one optional argument; without it, repo paths aren't checked.
12. `parse_note` blanks inline code in `prose`, so targets are read from `note.lines`.

## Non-goals

Area notes; fixing anything; a rule about `always:` lines that Claude Code loads already (D10 is prose).

## Files

**May touch:** `erudition/inputs.py` (new), `erudition/lint.py`, `erudition/hook_stop.py` (only the `stop_check` calls), `tests/test_inputs.py` (new), `tests/test_lint.py`, `tests/test_canary_v6.py` (its own section at the end).
**Must not touch:** `erudition/sessions.py`, `erudition/roadmap.py`, `erudition/interface.py`, `README.md` (06 writes the docs).

## Depends on

–
