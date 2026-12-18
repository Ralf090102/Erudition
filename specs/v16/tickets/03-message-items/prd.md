# 03 message-items

What fills Messages, from the transcript: the steps since the latest compaction (exact) and the items in each (estimated). `erudition/sessions.py` only.

## Behaviour

1. **Steps.** `ClaudeCode.steps(record)` gives the steps since the latest compaction: `{"at", "tokens", "growth", "items"}`, where `tokens` is that answer's `usage` total and `growth` the difference to the previous step (the first step after a compaction counts from `postTokens`). Exact.
2. **Items in a step.** Every record between two answers becomes an item `{"name", "kind", "tokens", "source": "estimate"}`, kinds: `prompt` (a person's text), `reply` (the assistant's text and tool calls; its `output_tokens`), `tool` (a tool result; name is the tool and its target: the file for `Read`/`Edit`/`Write`, the note for `read_note`, the command's first word for `Bash`, the pattern for `Grep`, else the tool name), `file`, `note` (a vault note read or written), `hook` (hook text such as SessionStart's `additionalContext`, named by the hook as 01 found it), `image` (T2), `subagent` (the text a subagent returned; name is its description), `summary` (the compaction summary). Records 01 found but can't place become `other`.
3. **Scaling (T5).** Characters / 4, then scaled so a step's items sum to its exact growth. A step with growth ≤ 0 (a cache quirk) keeps its estimates unscaled and is marked `unscaled`.
4. **Totals.** `message_items(record)` sums items over steps by (kind, name): one row per distinct item, its total, and `times` (how often it came in). `repeats` are file and note items with `times` ≥ 2.
5. **Never used.** `never_used(record, split)`: servers and skills in the split's items with no call in the steps since the compaction; empty before the 10th turn (T3). A server counts as used when any of its tools was called; a skill when it was invoked.
6. **Reading.** Extends `Reader`'s incremental read; a 50 MB transcript's first full read stays under 2 s, a later read reads only what was added. A compaction resets steps.
7. **Notes.** v15's "Vault notes" part becomes the sum of `note` items (the same chars/4 rule, now per note); it is still taken out of conversation and never more than it.

## Edge cases

A step with only a reply; parallel tool calls in one answer; a tool result that is an error; a refused read of a vault note (counted, named per 04); a sidechain (subagent) record, which doesn't count; a half-written last line; a thread with no compaction; clocks out of order.

## Files

**May touch:** `erudition/sessions.py`, `tests/test_sessions.py`, `tests/fixtures/` (new, made up).
**Must not touch:** anything else, in particular `erudition/contextsettings.py` (06, same wave).
