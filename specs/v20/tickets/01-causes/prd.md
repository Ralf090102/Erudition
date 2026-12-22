# 01 causes

The session reader keeps what brought each item into the context, which files a shell command read, and what the whole session read (D6, D7). Nothing on the page changes here except behaviour 7.

Facts, checked on this machine on 2026-12-22 (Claude Code 2.1.353): a `UserPromptSubmit` hook's text is written after the prompt's own record (`hook_additional_context`, `hookEvent: "UserPromptSubmit"`), so record order puts it in the right turn. The set-up attachments (instructions, skill list, environment, server text) come after the first prompt's record and before the first answer. Each `user` and `assistant` record has the shell's current folder as `cwd`. An `assistant` record may have `attributionSkill`. `instructions` holds `files: [{path, content, type}]`, `compact_file_reference` a `filename`, `queued_command` an `origin.kind` when a background task and not the person queued it.

## Behaviour

1. **Files a shell command reads**: `shellfiles.read_by(command, cwd, powershell=False) -> list[str]` (new module), absolute paths as text, in order, each once, at most 40.
   - A Bash command is read with `shellread.read`; one it can't read gives nothing. Nothing on disk is looked at.
   - Programs whose file arguments count: `cat bat head tail less more nl sed awk jq grep egrep fgrep rg`, and `git show <rev>:<path>` (with `git -C <dir>` honoured). `sed -i` and `sed --in-place` don't count. A program is found past `SHELL_WRAPPERS`, their options and `NAME=value` words, as `sessions._program` finds it.
   - An option is never a file, nor the value after an option that takes one (`-n 20`, `-e x`, `-A 3`, `-f x`…: one table per program). For `sed awk jq grep egrep fgrep rg` the first word that isn't an option is the pattern, unless `-e` or `-f` gave it.
   - What a redirect writes to isn't read (`cat a.md > b.md` reads `a.md`; `cat > b.md <<EOF` reads nothing). `shellread.Command` gains a field that lists redirect targets written to; its `words` stay exactly as they are, since `guard` judges by them.
   - A word with a variable, a glob or braces (`$S/x.md`, `specs/*.md`, `{a,b}.md`) is left out. So is a name without an extension, unless it is `Makefile`, `Dockerfile`, `LICENSE` or a dot file such as `.gitignore`: it is most often a folder.
   - `git show <rev>:<path>` is joined to the command's starting folder, or to `-C`'s, whatever `cd` came before, since git counts the path from the repo's top; one that starts with `./` is joined to the current folder.
   - With a Windows `cwd`, `/c/…` reads as `C:/…`.
   - `cd <dir>` earlier in the command moves the folder for what follows it, but one inside `$(…)` or backticks moves nothing outside it (one in parentheses is a known miss); a `cd` to something the command doesn't spell out (`cd -`, `cd "$X"`) drops relative names after it and keeps absolute ones. `~/x` stands for the home folder.
   - PowerShell: split at `|`, `;` and new lines, quotes respected; `Get-Content gc cat type Select-String sls` and the values of `-Path` and `-LiteralPath`; the same rules for variables, globs and names without an extension.
2. **Turns**: `Record.turns`, since the latest compaction, each `{"at", "kind", "text"}` with `kind` one of `start`, `compacted`, `prompt`, `relay`, `task`. The first is `start` (a new session) or `compacted`. A person's prompt starts a `prompt` turn, whether it came as a record or as a `queued_command`; a message T3 Code relayed from another thread or a tool (`transcript`'s rule for it, made public there) a `relay` turn, and a background task's report a `task` turn. `text` is what the prompt's item has as its target today; empty for `start` and `compacted`.
   - The set-up attachments before the first answer belong to the first turn, not to the prompt written before them.
3. **Causes**: every raw item in `Record.steps` gets `cause`: `{"turn": <index>, "by": …}` with `by` one of
   - `program`: Claude Code attached it (set-up, reminders, a compaction's summary, a slash command's output);
   - `hook`, with `event`;
   - `person`: a prompt, its images, and the body of the slash command it ran;
   - `relay`: a message T3 Code relayed;
   - `task`: a background task's report;
   - `model`: a call the model made, or its own reply; with `skill` when the answer that made the call has `attributionSkill`. The body a Skill call loads is that call's.
   A tool's result has the turn of the answer that called it; one called before the latest compaction has the first turn.
4. **What named it**: an item that is a note, a file read with the Read tool, or a shell command that read exactly one file gets `named_by` when an earlier item since the latest compaction names that file: `{"name", "kind"}` of that item and its `target`, `target_kind`, `event` if it has them.
   - Names are taken from the text of every item but the model's own words (its replies and what it gave its calls): paths with a `/` or `\`, bare names with an extension, and the target of a `[[wikilink]]`.
   - A path names the file when the file's path ends with it on whole parts, a wikilink when the note's name or path matches it; a bare name only when no path or wikilink does. A `UserPromptSubmit` hook's mention wins over any other (since the seam: only a hint of Erudition's own); else the latest mention wins.
   - Memory and time stay bounded: at most 2,000 distinct names an item and 20,000 a session, and a transcript is read in time that grows with its size.
5. **The files on the item**: a shell item has `files`, the paths of rule 1, when there are any.
6. **The whole session**, never reset by a compaction:
   - `Record.reads: dict[str, int]`, how many times each path came in: a successful `Read` or `read_note` (vault-relative as given), the `files` of a shell call that didn't fail, a `Grep` tool's `path` that names a file, and the files of an `instructions` attachment;
   - `Record.words: set[str]`, the words of the prompts, a person's and relayed ones, as `_prompt_text` gives them (no command tags), casefolded (`\w` runs, with `-` inside a word kept, and its parts too: `pre-release` gives `pre-release`, `pre`, `release`);
   - `Record.cwds: list[str]`, the distinct folders the records name, in order, at most 50.
7. A `queued_command` whose origin is a background task is a report, no longer "Your prompt": its item is named as `_came_in` names one, and it doesn't count in `prompts`. A relayed message is named "Message from another thread" and doesn't count in `prompts` either (the backlog's item of 2026-12-22, but for the title: `first_prompt` and `glance` stay as they are, or a delegated session would vanish from the lists).
8. **For the page**: `sessions.loads(provider, record, split) -> list[dict] | None`, the turns with their items: each turn `{"at", "kind", "text", "items"}`, each item what `scaled_steps` gives it (`name`, `kind`, `tokens`, `source`, `target`, `target_kind`, `tool`) with `cause`, `named_by` and `files`. Items of a turn are in the order they came in. An `UNSEEN` item, which only a step without items has, goes to the latest turn before the step. What came in since the last answer (a prompt just sent, a compaction's summary) is in the turns too, as unscaled estimates, from a new `Record.waiting` that holds those raw items. None from a provider without steps.
9. `scaled_steps`, `message_items` and everything `/api/thread` answers stay byte for byte as they were for the same transcript, but for behaviour 7.

## Non-goals

What a compaction dropped; subagent files; files attached with `@`; variables set earlier in a command; reading a file name out of a script or a `python -c`; the Story and `note_chars`, which stay on the two read tools.

## Files

**May touch:** `erudition/sessions.py`, `erudition/transcript.py` (the public name), `erudition/shellfiles.py` (new), `erudition/shellread.py` (the one field, and a run of plain characters read at once), `tests/test_shellfiles.py` (new), `tests/test_sessions*.py`, `tests/test_shellread.py` or where its cases are, `tests/fixtures/` (new transcript lines).
**Must not touch:** `erudition/guard.py`, `erudition/commands.py`, `erudition/threadpage.py`, `erudition/ui*`, any hook module.

## Depends on

–
