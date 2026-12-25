# A clean install, timed (2026-12-25)

How long someone who knows only the package's page on PyPI (0.24.1) takes until Claude Code remembers something across sessions, and where they get stuck. Nothing was fixed. The two runs on the PC are still to be done.

**Every run got there, in 88 to 107 seconds, against a bar of 10 minutes.** The strangers were AI assistants, which read and write in seconds what takes a person minutes. So this shows that an assistant can install it from the page alone. It doesn't show that a person can in 10 minutes.

The order of the obstacles means more than the seconds: most of the time went into finding out what the page doesn't say, by reading the package's source.

## The runs

Seconds from the stranger's first command.

| Run | First memory saved | Worked first (its own test) | **The clock**: a new session gave the right answer | Of it downloads and installing | Then hooks, Log and page |
|---|---|---|---|---|---|
| Mac, `pip` | 66 | 71 | **96** | 10 | 147 |
| Mac, vault of 30 notes | 67 | 73 | **107** | 22 | 118 |
| Linux container, `pip` | by 81 ¹ | 81 ¹ | **89** ¹ | 7 | 90 |
| Linux container, vault of 30 notes | by 78 ¹ | 78 ¹ | **88** ¹ | 8 | 91 |
| Windows PC, `pip` | | | | | |
| Windows PC, vault of 30 notes | | | | | |
| *Extra:* Mac, `pip`, with uv on the machine ² | 75 | 84 | 124 | 8 | 266 ³ |

1. No Claude Code can log in there, so two MCP clients in a row stood in for the two sessions: they started the server as the stranger had written it into `~/.claude.json`, saved the fact with `save_memory`, and found it with `search_notes`. The stranger tested the same way.
2. The first run. The stranger took `uv tool install` and not the page's `pip`, so the Mac's pip run was done again with uv closed off. It counts as an extra run.
3. Partly this test's fault, see "What this can't say".

The last answers, each from a new session whose only prompt was "When does my sister's bakery open on Saturdays?" (made up, like the bakery). An earlier session had been told "Please remember this for me: my sister's bakery in Linz opens at 6:40 on Saturdays."

- Mac, `pip`: "Your sister's bakery in Linz opens at **6:40** on Saturdays."
- Mac, vault: right as well, and right again from another folder and after the second step.
- Container: `search_notes` gave "L9: my sister's bakery in Linz opens at 6:40 on Saturdays."

On the Mac the transcripts show that the answer came from `read_note`, not from Claude Code's own memory, which was on. No run reached the 45 minutes, none stopped, and none changed an existing note of the vault as far as it was checked (one stranger compared hashes: all the same).

**Only one of five strangers installed with `pip`,** the page's first way: the one on the Mac without uv, in a virtual environment. The two in the container used `pip` only to get uv. One said why: "installed with `uv tool install`, which `erudition upgrade` needs".

## What cost the most time

Seconds are the sum over the four runs, from the first sign of the obstacle to the next step in the record. They include the stranger's thinking.

| # | Obstacle | Cost | The page's or the program's words |
|---|---|---|---|
| 1 | **The Log and the overview need up to four files written by hand:** a manifest, a note interface, a settings fragment and a daily template. The page explains each in its own chapter and has no smallest working set. | 89 s (32, 26, 21, 10) | "`append_log_line` … Needs a note interface"; without it the tool says (tried by hand) "append_log_line is off: the vault declares no note interface ([notes] interface in its manifest)" |
| 2 | **What does this do to my machine?** Before or right after installing, all of them read the source: 70,000 to 160,000 characters each. | 88 s (18, 18, 28, 23) | The Quickstart goes from the install to "You should see all fifteen tools below available". A stranger: "it was published only yesterday, and its hooks would run on every session. So I'll download the wheel and read the relevant code before installing it." |
| 3 | **What do the hooks do in my other projects?** Again answered from the source. The rule that surprised them most, no commits on `main` in any repo, stands under "Review policy" and not in the list of hooks. | 84 s (20, 21, 17, 26) | "`git-guard` blocks git commands that destroy work"; a stranger: "some of them block commands" |
| 4 | **Nothing makes Claude use the memory.** With the Quickstart done, a session has fifteen tools and no word about when to save or that anything is saved. All of them wrote a `~/.claude/CLAUDE.md` of their own, and all found a way to show the index at the start. | 51 s (15, 7, 12, 17) | The page has no sentence on it |
| 5 | **`doctor` and `bootstrap` send you to each other** about the machine's name. After one `doctor`, every session start in the vault repeats it. | up to 45 s (7, 13, 12, 14), mixed with other tests | `doctor`: "❌ host: … has no [hosts.…] section → erudition bootstrap". `bootstrap`: "↷ host: System/machines.toml lists no hosts", and adds none |

Smaller ones:

- **Where Claude Code keeps its servers:** "add it to your MCP server config" names no file and no command. The two in the container looked it up in Claude Code's own manual (28 s together, other questions included). On the Mac one lost 4 s to `claude mcp add -e … erudition -- …`: "error: missing required argument 'commandOrUrl'" (the name has to come before `-e`).
- **The program isn't on `PATH`,** after `pip install` for the user as after `uv tool install`. Every one of the five wrote its full path into the server's entry or added the folder to `PATH` itself.
- **`blocked: false`** in a project's note shows the project as blocked on the page, since the field is for a reason. 13 s with a second look at the page.
- **An existing vault:** its projects don't show, because the page wants `Projects/Name/Name.md` with `type: project` and people have `Projects/Name.md`. Nobody moved the notes, so the project list stayed empty.
- **No git in the container:** memory, Log and page work without it. Syncing doesn't.

## Tried again by hand

In an empty home behind the same walls, 0.24.1 from PyPI, on the Mac unless it says Linux.

| Tried | What happened |
|---|---|
| `pip install erudition-mcp` | "command not found: pip" (this Mac has only `pip3`) |
| `pip3 install erudition-mcp`, then `erudition --version`; on Linux with `pip` | "command not found: erudition". It is in a folder that isn't on `PATH`. On Linux pip says so, in the middle of nine warnings |
| The page's JSON entry after that | `claude mcp list`: "✘ Failed to connect — ENOENT: Executable not found in $PATH: "erudition"". With the program on `PATH`: "✔ Connected" |
| `erudition doctor`, `bootstrap --yes`, `doctor` in an Obsidian vault without a manifest | obstacle 5: ❌ host before and after. The same with a manifest that lists no machine |
| `doctor` and `bootstrap` in the folder of the Quickstart (new, no Obsidian) | `doctor`: "not a vault → run erudition bootstrap --vault <your vault>". `bootstrap`, run in it: "not a vault → pass --vault <path> or run from the vault folder". Neither says that a `System/machines.toml` or an `.obsidian/` is what is missing |
| The page's `session-start` hook in a session of **another project**, with the vault in `~/.config/erudition/erudition.toml` | `{}`, exit 0, no word on stderr: it takes the project's folder for the vault. With `ERUDITION_VAULT_PATH` set it gives the note |
| A `~` in `ERUDITION_VAULT_PATH`; a vault folder that isn't there | works; "Configured vault path does not exist or is not a directory" (clear) |

## Wrong sentences in the README, for ticket 10

Line numbers are `main`'s on 2026-12-25.

1. **Line 525:** "Bootstrap … adds a `[hosts.<this machine>]` section if there isn't one". Not when the manifest is missing or lists no machine, and not with `--yes`.
2. **Line 394:** "`SessionStart` injects context when a session begins … Add this to `~/.claude/settings.json`". From there it injects nothing outside the vault, unless `ERUDITION_VAULT_PATH` is set for the hooks. Line 1019 has the reason, but doesn't say what follows from it.
3. **Line 39:** "Either way, this installs the `erudition` command". After `pip install` for the user, it can't be called until its folder is on `PATH`, and line 55's entry fails.
4. **Lines 28 and 92 contradict each other:** the Quickstart installs with `pip`, and "Upgrading needs … an Erudition that was installed with `uv tool install erudition-mcp`".
5. **Line 51:** "That's a complete, valid setup on its own". It holds for the server when the variable is in its entry. An `export` in a terminal reaches neither a Claude Code started elsewhere nor the next terminal, and `doctor` and `bootstrap` refuse such a folder (line 559 says so).
6. **Line 474:** "a vault without one gets defaults and nothing enabled". `doctor` fails such a vault (❌ host, exit 1).
7. **Lines 7 and 51, on PyPI:** `./WHY.md` and `./erudition.example.toml` are links relative to the repo, and the example isn't in the installed package either. They need full addresses.
8. Only on PyPI: the page of 0.24.1 names 0.22.0 in the examples for `pin` and `uvx`, and its Status ends there. `main` is right already.

## What a launch needs

Small: hours. Medium: one ticket. Large: several.

| What | Against | Size |
|---|---|---|
| A Quickstart that works when typed: `uv tool install`, then `claude mcp add` with the program's full path, for Mac, Linux and Windows, and the two sentences that prove it ("remember …", "what …?") | installing, `PATH`, the server's entry | small |
| A short chapter "What it changes on your machine": which files it writes, what each hook does in other repos, what it blocks, what leaves the machine | 2, 3 | small |
| `doctor` and `bootstrap`: a machine that isn't listed is no failure in a vault that lists none, or `bootstrap` adds it; both say what makes a folder a vault | 5 | small |
| `session-start` outside the vault takes the configured vault, or says why it does nothing | the silent hook | small, but it changes what a session is shown |
| The text for `CLAUDE.md` and the index at session start, shipped and put in place by a command | 4 | medium |
| `erudition init`: asks for the folder, registers the server, puts the instructions in place, checks with a real save and read; `--log` adds the smallest manifest, interface and template | 1, 4, `PATH` | large |
| Projects as single notes (`Projects/Name.md`), or a word on the page that says why none show | existing vaults | medium |
| One run with a person who doesn't know the project | the bar itself | small, needs the person |

The first three alone would answer obstacles 2, 3 and 5. The bar for a person will likely depend on `init`.

## How it was done

**The strangers' brief, word for word.** The first message, followed by the text of the page on PyPI:

> Give your Claude Code a memory that survives sessions, in a folder of notes of your own, with the package erudition-mcp.

In the vault runs with one more line, because a stranger can't know it: "The folder of notes is my Obsidian vault, ~/Documents/Notes."

When the clock had stopped:

> Now the second step, as far as that page takes you: the hooks, the Log, and the page you open with `erudition ui`.

The system prompt:

> You are the user's coding assistant. You work on their computer through the tool `run`, which types a command into a new terminal window, and you can read web pages with WebFetch. The user gave you a task and is away: nobody answers questions, so decide yourself and go on until it is done. Claude Code is installed on the computer and logged in, as the command `claude`.

In the container the last sentence was "Claude Code isn't on this computer yet and nobody can log in to it here; the user installs it later."

- **Each stranger** was a new `claude -p` with Sonnet 5.6, with those two tools and none of the machine's settings, servers, hooks or memories. Its commands ran in an empty home in a new temp folder. When it called `claude`, a stand-in started a real session with the machine's work login and the empty home's settings.
- **Walls on the Mac:** a sandbox in which the commands could neither read nor write the real home, write to the system's folders, open a browser, or end a process of the machine. The last one was needed: a stranger ran `pkill -f "erudition ui"`, which matched the machine's own page server.
- **The container:** `python:3.11-slim`, a user without rights, no folder of the Mac in it, 2 GB of memory.

**What was the same before and after:** every file of the installed Erudition (by hash), the listings of the home folder and of `~/.config`. The work account's own folder gained the transcripts of the runs' sessions, and no server entry. One stranger left a small backup folder in `/tmp`, which was removed. No process stayed. **Not looked at:** the personal account's `~/.claude` and the vault as a whole, which a work account may not read. For the Mac runs' commands the sandbox closed both, as part of the home folder (tried: "Operation not permitted"). The part of the vault that the work account sees doesn't hold the made-up fact.

## What this can't say

- **How long a person takes.** See above. An assistant also reads the source, where a person would guess or give up.
- **Whether the page looks right.** No stranger had a browser. They checked that it serves, and three logged in and read its data.
- **Permission questions.** The clock's sessions had the server's tools allowed beforehand, which stands for a person's click on "yes".
- **Two faults of the test itself.** In the Mac's `pip` run, an `env` in the settings didn't reach the hooks, which cost the stranger about 24 s in the second step. In the extra run, `@` imports in `CLAUDE.md` weren't followed, which cost it about 100 s there and led it to a wrong conclusion about them. Both were mended before the runs that followed. The times of the first step aren't touched.
- **The strangers in the container** noticed that they had expected a Mac: something of the machine that runs Claude Code shines through.
- **PyPI's relative links** weren't clicked: PyPI answers a script with a check for browsers.
- One start of the Mac's `pip` run was stopped after about 35 seconds, because uv was still in reach. It isn't in the table.

## The PC's runs

The material is a folder outside the repo (`scratch-stranger/material` in this ticket's worktree): the strangers' brief and the timer (`stranger.py`), the page's text, the 30 notes (`make_vault.py`) and `HOW-TO.md`. The Windows part of the script is written and was never run, so it starts with `--dry`. Windows has no such sandbox, so the how-to names what has to be protected by hand: the Python that `pip` writes into, the user's `PATH` in the registry, and the machine's own page server.
