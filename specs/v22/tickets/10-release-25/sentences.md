# Sentences the tickets left for 10

As their builders wrote them; 10 checks each against the code before it goes in. The eleven README sentences that are wrong today are in [stranger.md](../../evidence/stranger.md).

## README

**01, at "Who can open it"** (with 06, and only once the user has said yes to the door)

- With "Open this machine's page from your other machines" on, your own machines reach the page through Tailscale, and nobody else does. Each is paired once with a code. A pairing ends after 30 days without use, or when you remove it. Changing access and installing a version stay at the machine itself.
- A work account may read what Tailscale does, and may not change it.

**02, in place of the paragraph "When git-guard itself can't load"**

- When Erudition is broken or missing, a work account's `git-guard` refuses every shell command and its `thread-filter` hides every thread; the refusal says what to run. Accounts set up before 0.25.0 get this with `erudition bootstrap --scope <name>`, which `doctor` and the session start ask for. The personal account's commands run, with a warning.

**02, at `--back`**

- After going back to 0.24.1 or older, the session start asks for that version's `bootstrap`. You needn't run it: the hooks work as they are. If you do, the guard runs twice, which costs time and lets nothing through; the next `bootstrap` of 0.25.0 makes one of the two.

**08 part B**

- `zone add` refuses a folder that isn't there; `--allow-missing` says it is meant.
- `access show <account>` names the repos of this machine that are open because no zone claims them.
- `doctor` warns when Claude Code's hooks are switched off or one of ours runs in the background.
- `bootstrap --dry-run` says what would change in each file.
- Files saved with a byte order mark are read; Erudition writes them back without it, except for the deny rules in an account's settings.

## CLAUDE.md

**01**

- `door.py` is the page's second entrance. The port a request came in at says whether it is another machine's, never a header. A new route goes into `AT_BOTH`, `ONLY_HERE` or `ONLY_AT_THE_DOOR` in `ui.py`.
- Only `tailscale.py` runs `tailscale`, and it changes no entry but the door's. Tests use `ui_world.Tailnet` and `Machines`, never the real one.
- `elsewhere` is said beside the documents, never in one: every viewer of an account gets the same document.

**02**

- An account's `git-guard` and `thread-filter` are written by `bootstrap.scope_hook`, one form for sh and one for PowerShell, and recognised by `_written`. Whoever changes a form keeps the old one there, else `bootstrap` adds a second hook. Every refusal of the guard contains `BLOCKED`: the net takes a 2 without it for a failure. `tests/test_hook_net.py` (marker `wheels`) damages real installs.

**08 part A**

- A write that checks before it replaces goes through `dailynote.replace_while`.
- What T3 Code writes into a session itself is told by `transcript.is_notice`; `message_of` gives the message under it.
- In "How it got here" a path that begins with `./` is in the thread's own checkout; a path without it is the vault's.

**08 part B**

- A file a person may have saved is decoded with `manifest.text_in` (no byte order mark); what is written back has none.
- Whoever keeps or judges what is in a file reads it with `bootstrap.text_and_bytes`, which raises for one that can't be read; `_read` is only for a text that is rendered anew. `Run.write` takes the bytes that were read.
- `bootstrap` writes the manifest only through `access_plan.write_manifest`.
- A dry run tells keys, counts and hooks, and no value but `vault_path`.
