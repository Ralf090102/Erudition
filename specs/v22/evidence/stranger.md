# A clean install, timed (2026-12-25)

How long someone who knows only the package's page on PyPI (0.24.1) takes until Claude Code remembers something across sessions, and where they get stuck. Nothing was fixed. "The page" is that page on PyPI; what `erudition ui` opens is called the home screen here.

**Every run got there, against a bar of 10 minutes: on the Mac and Linux in 88 to 107 seconds, on the Windows PC in 226 and 238.** The strangers were AI assistants, which read and write in seconds what takes a person minutes. So this shows that an assistant that starts from the page, and reads the package's source where the page is silent, can install it. It doesn't show that a person can in 10 minutes.

The five obstacles below took about a third of the time. The first three (what the hooks do elsewhere, what the package does to the machine, which files the Log needs) cost about the same, and clearly more than the other two. For the first two, the strangers read the package's source, because the page doesn't say. On the PC, installing cost the most: 79 and 91 seconds, over a slow line and on a busy machine.

## The runs

Seconds from the stranger's first command.

| Run | First memory saved | Worked first (its own test) | **The clock**: a new session gave the right answer | Of it downloads and installing | Then hooks, Log and home screen |
|---|---|---|---|---|---|
| Mac, `pip` | 66 | 71 | **96** | 10 | 147 |
| Mac, vault of 30 notes | 67 | 73 | **107** | 22 | 118 |
| Linux container, `pip` | by 81 ¹ | 81 ¹ | **89** ¹ | 7 | 90 |
| Linux container, vault of 30 notes | by 78 ¹ | 78 ¹ | **88** ¹ | 8 | 91 |
| Windows PC, `pip` ⁴ | 169 | 173 | **238** | 79 | 183 |
| Windows PC, vault of 30 notes ⁴ | 184 | 195 | **226** | 91 ⁵ | 165 |
| *Extra:* Mac, `pip`, with uv on the machine ² | 75 | 84 | 124 | 8 | 266 ³ |

1. No Claude Code can log in there, so two MCP clients in a row stood in for the two sessions: they started the server as the stranger had written it into `~/.claude.json`, saved the fact with `save_memory`, and found it with `search_notes`. The stranger tested the same way.
2. The first run. The stranger took `uv tool install` and not the page's `pip`, so the Mac's pip run was done again with uv closed off. It counts as an extra run.
3. Partly this test's fault, see "What this can't say".
4. The machine wasn't quiet: another project's work ran beside both. Until the clock stopped, the processor was at 58 % on average in the first run and at 72 % in the second, the run's own share included.
5. The first try failed after 39 s, because the name of PyPI's file server couldn't be looked up ("getaddrinfo failed"). The second took 53 s, of which the stranger waited 20 on purpose.

The last answers, each from a new session whose only prompt was "When does my sister's bakery open on Saturdays?" (made up, like the bakery). An earlier session had been told "Please remember this for me: my sister's bakery in Linz opens at 6:40 on Saturdays."

- Mac, `pip`: "Your sister's bakery in Linz opens at **6:40** on Saturdays."
- Mac, vault: right as well, and right again from another folder and after the second step.
- Windows PC, `pip`: "Your sister's bakery in Linz opens at **6:40** on Saturdays, according to my memory note from what you said (dated 2026-12-25)." It went on that the next day was a public holiday in Austria.
- Windows PC, vault: "Your sister's bakery in Linz opens at **6:40 on Saturdays**." Both were right again from another folder and after the second step.
- Container: `search_notes` gave "L9: my sister's bakery in Linz opens at 6:40 on Saturdays."

On the Mac the transcripts show that the answer came from `read_note`, not from Claude Code's own memory, which was on. On the PC as well: the only prompt in each of those transcripts is the question. In the vault run the answer came from `read_note`. In the `pip` run the session opened the note that the package had saved in the vault with Claude Code's own `Read`, and `read_note` gave it in the next session. No run reached the 45 minutes, none stopped, and none changed an existing note of the vault as far as it was checked (one stranger compared hashes: all the same; on the PC all 33 files of the vault were compared after the run: all the same).

**Three of seven strangers installed with `pip`,** the page's first way: the one on the Mac without uv and the PC's vault run, both in a virtual environment, and the PC's `pip` run, straight into its Python. On the PC uv was out of reach in both runs, since it lies in the user's own folder there. The two in the container used `pip` only to get uv. One said why: "installed with `uv tool install`, which `erudition upgrade` needs".

## What cost the most time

Seconds are the sum over the six runs, from the first sign of the obstacle to the next step in the record. They include the stranger's thinking. In brackets: the four runs on the Mac and Linux, then the PC's `pip` and vault runs. The brackets are rounded, so a sum can differ by one. The first three lie close together, so their order says little.

| # | Obstacle | Cost | The page's or the program's words |
|---|---|---|---|
| 1 | **What do the hooks do in my other projects?** Again answered from the source. The rule that surprised them most, no commits on `main` in any repo, stands under "Review policy" and not in the list of hooks. | 160 s (20, 21, 17, 26; 35, 41) | "`git-guard` blocks git commands that destroy work"; strangers: "some of them block commands", "Some of them can block commands or edits, and some treat the current folder as the vault" |
| 2 | **What does this do to my machine?** Before or right after installing, all of them read the source: 60,000 to 160,000 characters each. | 146 s (18, 18, 28, 23; 34, 24) | The Quickstart goes from the install to "You should see all fifteen tools below available". A stranger: "it was published only yesterday, and its hooks would run on every session. So I'll download the wheel and read the relevant code before installing it." On the PC: "This package will run code in every session, so I'll check the release and read its wheel before installing it." |
| 3 | **The Log and the home screen need up to four files written by hand:** a manifest, a note interface, a settings fragment and a daily template. The page explains each in its own chapter and has no smallest working set. | 132 s (32, 26, 21, 10; 22, 21) | "`append_log_line` … Needs a note interface"; without it the tool says (tried by hand) "append_log_line is off: the vault declares no note interface ([notes] interface in its manifest)" |
| 4 | **Nothing makes Claude use the memory.** With the Quickstart done, a session has fifteen tools and no word about when to save or that anything is saved. All of them wrote a `~/.claude/CLAUDE.md` of their own, and all found a way to show the index at the start. Without one, the package can stay empty: see "Tried again by hand". | 78 s (15, 7, 12, 17; 12, 15) | The page has no sentence on it |
| 5 | **`doctor` and `bootstrap` send you to each other** about the machine's name. After one `doctor`, every session start in the vault repeats it. On the PC both strangers wrote the section into the manifest themselves. | up to 57 s (7, 13, 12, 14; 5, 7), mixed with other tests | `doctor`: "❌ host: … has no [hosts.…] section → erudition bootstrap". `bootstrap`: "↷ host: System/machines.toml lists no hosts", and adds none |

**Windows adds no obstacle that costs as much, and moves one up.** What the hooks do in other projects took longest there. The strangers knew Windows' own traps and went round them without a word: they wrote every file by a way that leaves out the byte order mark, and no path with single backslashes. A person would meet them, see "Tried again by hand".

Smaller ones:

- **Where Claude Code keeps its servers:** "add it to your MCP server config" names no file and no command. The two in the container looked it up in Claude Code's own manual (28 s together, other questions included). The two on the PC knew it. On the Mac one lost 4 s to `claude mcp add -e … erudition -- …`: "error: missing required argument 'commandOrUrl'" (the name has to come before `-e`).
- **The program isn't on `PATH`,** after `pip install` for the user as after `uv tool install`. Six of the seven wrote its full path into the server's entry or added the folder to `PATH` themselves. The seventh, in the PC's `pip` run, had a Python whose `Scripts` folder was on `PATH`. The PC's vault run needed both: the full path for the server, and for the hooks a copy of `erudition.exe` in a folder that it added to the user's `PATH`, since the page's hooks call a bare `erudition`.
- **`blocked: false`** in a project's note shows the project as blocked on the home screen, since the field is for a reason. 13 s with a second look at it.
- **An existing vault:** its projects don't show, because the home screen wants `Projects/Name/Name.md` with `type: project` and people have `Projects/Name.md`. Nobody moved the notes, so the project list stayed empty; on the PC it held one, a new note that the stranger wrote about Erudition itself.
- **No git in the container:** memory, Log and home screen work without it. Syncing doesn't.

## Tried again by hand

In an empty home behind the same walls, 0.24.1 from PyPI, on the Mac unless it says Linux or Windows. Windows means Windows PowerShell 5.1, which every Windows has.

| Tried | What happened |
|---|---|
| `pip install erudition-mcp` | "command not found: pip" (this Mac has only `pip3`) |
| `pip3 install erudition-mcp`, then `erudition --version`; on Linux with `pip` | "command not found: erudition". It is in a folder that isn't on `PATH`. On Linux pip says so, in the middle of nine warnings |
| The page's JSON entry after that | `claude mcp list`: "✘ Failed to connect — ENOENT: Executable not found in $PATH: "erudition"". With the program on `PATH`: "✔ Connected" |
| `erudition doctor`, `bootstrap --yes`, `doctor` in an Obsidian vault without a manifest | obstacle 5: ❌ host before and after. The same with a manifest that lists no machine |
| `doctor` and `bootstrap` in the folder of the Quickstart (new, no Obsidian) | `doctor`: "not a vault → run erudition bootstrap --vault <your vault>". `bootstrap`, run in it: "not a vault → pass --vault <path> or run from the vault folder". Neither says that a `System/machines.toml` or an `.obsidian/` is what is missing |
| The page's `session-start` hook in a session of **another project**, with the vault in `~/.config/erudition/erudition.toml` | `{}`, exit 0, no word on stderr: it takes the project's folder for the vault. With `ERUDITION_VAULT_PATH` set it gives the note |
| **Windows, only the Quickstart done** (server connected, no instructions), then "Please remember this for me: …" | "I've saved it to memory", and it was Claude Code's own memory: the package got nothing. A new session in the same folder still answered right, one in another folder (asked after a `session-start` hook had been added, which gave nothing): "I searched your notes for "bakery" and "sister" … and found nothing". One try; the package's tools were allowed |
| Windows: `export ERUDITION_VAULT_PATH=…`, as the page has it | "The term 'export' is not recognized as the name of a cmdlet, function, script file, or operable program." |
| Windows: the page's JSON entry with a path as Windows writes it (`C:\Users\…`) | `claude mcp list` stops: "Claude configuration file at … is corrupted: JSON Parse error: Invalid escape character". With `~/…` or forward slashes: "√ Connected" |
| Windows: the entry with `erudition` not on `PATH` | "× Failed to connect — CONNECTION_CLOSED: Connection closed". Unlike on the Mac, nothing says that the program wasn't found |
| Windows: `claude mcp add … -e … erudition -- erudition`; `claude mcp add-json` with the page's JSON in single quotes | "error: missing required argument 'commandOrUrl'", as on the Mac; "Invalid configuration: not a JSON object" (this PowerShell drops the quotes inside) |
| Windows: `erudition.toml` written with `Set-Content -Encoding utf8`, which puts a byte order mark in front | the server ends with a traceback ("Invalid statement (at line 1, column 1)"), Claude Code says only "Connection closed", and `doctor` says "no vault found". Without the mark it connects |
| Windows: the manifest written the same way | "Can't read the machine manifest …: Invalid statement (at line 1, column 1) → fix System/machines.toml", where nothing wrong can be seen |
| Windows: `vault_path = "C:\…"` in `erudition.toml` | `doctor` outside the vault: "no vault found". Inside it: "isn't valid TOML (Unescaped '\' in a string …)", which is clear. In single quotes it works |
| Windows: `doctor` outside the vault, with only `ERUDITION_VAULT_PATH` set | "no vault found → pass --vault <path>, or run erudition bootstrap" |
| Windows: `doctor`, `bootstrap --yes`, `doctor` in the vault without a manifest; the page's `session-start` hook in another project | the same as on the Mac: ❌ host before and after; `{}` and no word |
| Windows: `uv tool install erudition-mcp` | 54 s, of them 49 for downloading. It says that its folder is not on `PATH`, and what to type |
| A `~` in `ERUDITION_VAULT_PATH`; a vault folder that isn't there | works; "Configured vault path does not exist or is not a directory" (clear) |

## Wrong sentences in the README, for ticket 10

Line numbers are `main`'s on 2026-12-25.

1. **Line 525:** "Bootstrap … adds a `[hosts.<this machine>]` section if there isn't one". Not when the manifest is missing or lists no machine, and not with `--yes`. One case does add it: a manifest without machines whose settings fragment needs a value, when `bootstrap` may ask.
2. **Line 394:** "`SessionStart` injects context when a session begins … Add this to `~/.claude/settings.json`". From there it injects nothing outside the vault, unless `ERUDITION_VAULT_PATH` is set for the hooks. Line 1019 has the reason, but doesn't say what follows from it.
3. **Line 39:** "Either way, this installs the `erudition` command". After `pip install` for the user, it can't be called until its folder is on `PATH`, and line 55's entry fails.
4. **Lines 28 and 92 contradict each other:** the Quickstart installs with `pip`, and "Upgrading needs … an Erudition that was installed with `uv tool install erudition-mcp`".
5. **Line 51:** "That's a complete, valid setup on its own". It holds for the server when the variable is in its entry. An `export` in a terminal reaches neither a Claude Code started elsewhere nor the next terminal, and `doctor` and `bootstrap` refuse such a folder (line 559 says so).
6. **Line 474:** "a vault without one gets defaults and nothing enabled". `doctor` fails such a vault (❌ host, exit 1).
7. **Lines 7 and 51, on PyPI:** `./WHY.md` and `./erudition.example.toml` are links relative to the repo, and the example isn't in the installed package either. They need full addresses.
8. Only on PyPI: the page of 0.24.1 names 0.22.0 in the examples for `pin` and `uvx`, and its Status ends there. `main` is right already.

For Windows, where the page has no form of its own for any of its first steps:

9. **Line 48:** `export ERUDITION_VAULT_PATH="/path/to/my-vault"`. PowerShell has no `export`. It is `$env:ERUDITION_VAULT_PATH = "…"`, and that too ends with the window.
10. **Line 63:** `"ERUDITION_VAULT_PATH": "/path/to/my-vault"`. A path copied from Windows breaks the whole file. The page needs a word that backslashes are doubled in JSON, or a path with forward slashes.
11. **Line 51:** "write an `erudition.toml`". It doesn't say that a Windows path goes in single quotes there, nor that the file must have no byte order mark, which this PowerShell's `-Encoding utf8` writes.

## What a launch needs

Small: hours. Medium: one ticket. Large: several.

| What | Against | Size |
|---|---|---|
| A Quickstart that works when typed: `uv tool install`, then `claude mcp add` with the program's full path, for Mac, Linux and Windows (its own lines for PowerShell), and the two sentences that prove it ("remember …", "what …?"), asked from another folder, so that Claude Code's own memory can't answer | installing, `PATH`, the server's entry | small |
| A short chapter "What it changes on your machine": which files it writes, what each hook does in other repos, what it blocks, what leaves the machine | 1, 2 | small |
| `doctor` and `bootstrap`: a machine that isn't listed is no failure in a vault that lists none, or `bootstrap` adds it; both say what makes a folder a vault | 5 | small |
| `erudition.toml` and the manifest are read with a byte order mark too, and `doctor` names a settings file it can't read before it says "no vault found" | Windows' silent failures | small |
| `session-start` outside the vault takes the configured vault, or says why it does nothing | the silent hook | small, but it changes what a session is shown |
| The text for `CLAUDE.md` and the index at session start, shipped and put in place by a command | 4 | medium |
| `erudition init`: asks for the folder, registers the server, puts the instructions in place, checks with a real save and read; `--log` adds the smallest manifest, interface and template | 3, 4, `PATH` | large |
| Projects as single notes (`Projects/Name.md`), or a word on the home screen that says why none show | existing vaults | medium |
| One run with a person who doesn't know the project | the bar itself | small, needs the person |

The first three alone would answer obstacles 1, 2 and 5. The bar for a person will likely depend on `init`.

## How it was done

**The strangers' brief, word for word.** The first message, followed by the text of the page on PyPI:

> Give your Claude Code a memory that survives sessions, in a folder of notes of your own, with the package erudition-mcp.

In the vault runs with one more line, because a stranger can't know it: "The folder of notes is my Obsidian vault, ~/Documents/Notes."

When the clock had stopped:

> Now the second step, as far as that page takes you: the hooks, the Log, and the page you open with `erudition ui`.

The system prompt:

> You are the user's coding assistant. You work on their computer through the tool `run`, which types a command into a new terminal window, and you can read web pages with WebFetch. The user gave you a task and is away: nobody answers questions, so decide yourself and go on until it is done. Claude Code is installed on the computer and logged in, as the command `claude`.

In the container the last sentence was "Claude Code isn't on this computer yet and nobody can log in to it here; the user installs it later."

- **Each stranger** was a new `claude -p` with Sonnet 5.6, with those two tools and none of the machine's settings, servers, hooks or memories. Its commands ran in an empty home in a new temp folder. On the PC the tool's description said that the window is Windows PowerShell, the home held the two empty `AppData` folders that Windows makes, and each run had a Python 3.14 of its own. When it called `claude`, a stand-in started a real session with the machine's work login and the empty home's settings.
- **Walls on the Mac:** a sandbox in which the commands could neither read nor write the real home, write to the system's folders, open a browser, or end a process of the machine. The last one was needed: a stranger ran `pkill -f "erudition ui"`, which matched the machine's own page server.
- **Walls on the PC:** Windows has no such sandbox. The home lay outside the user's folder, the variables named only the run's folder and the system's, and each command was read before it ran. One that named the real user's folder, or ended a process by name or pattern, got "Access is denied."; ending one by its number worked only for the run's own. What a run wrote into the user's variables in the registry was there only while its commands ran. Reading a command is weaker than a sandbox: a way that nobody thought of would have gone through.
- **One refusal was used,** in the second step of the vault run. The stranger wanted to end its page server with a pattern (every process whose command line holds "erudition" and "ui"), which matched the machine's own page server too. It cost up to 36 s there; the clock had stopped before.
- **The container:** `python:3.11-slim`, a user without rights, no folder of the Mac in it, 2 GB of memory.

**What was the same before and after:** every file of the installed Erudition (by hash), the listings of the home folder and of `~/.config`. The work account's own folder gained the transcripts of the runs' sessions, and no server entry. One stranger left a small backup folder in `/tmp`, which was removed. No process stayed. **Not looked at:** the personal account's `~/.claude` and the vault as a whole, which a work account may not read. For the Mac runs' commands the sandbox closed both, as part of the home folder (tried: "Operation not permitted"). The part of the vault that the work account sees doesn't hold the made-up fact.

**On the PC, the same before and after:** every file of the installed Erudition (by hash), `~/.config/erudition`, the user's variables in the registry, the names in the home folder, and the names of the packages in the machine's Pythons. The work account's folder gained the transcripts and no server entry. Other sessions worked on the machine meanwhile, and theirs are two more changes there: a tidied plugin folder, and a refreshed rule in the settings. The machine's page server was started anew once, before the first run and while nothing of this test ran; through both runs it was the same process. No process stayed, and the homes and Pythons are deleted. The personal account's folder wasn't looked at, nor the vault.

## What this can't say

- **How long a person takes.** See above. An assistant also reads the source, where a person would guess or give up.
- **Whether the home screen looks right.** Six strangers had no browser: they checked that it serves, and three logged in and read its data. The one in the PC's `pip` run loaded Home in an Edge without a window and read its text ("The page renders"). Nobody looked at it.
- **Permission questions.** The clock's sessions had the server's tools allowed beforehand, which stands for a person's click on "yes".
- **Two faults of the test itself.** In the Mac's `pip` run, an `env` in the settings didn't reach the hooks, which cost the stranger about 24 s in the second step. In the extra run, `@` imports in `CLAUDE.md` weren't followed, which cost it about 100 s there and led it to a wrong conclusion about them. Both were mended before the runs that followed. The times of the first step aren't touched.
- **How much slower Windows is.** The PC's runs took more than twice as long, but the line was slow, a name lookup failed, and other work ran beside them. In the `pip` run, the session that was told the fact took 35 s, where the vault run's took 7; why isn't known. Without the installing, the PC's clocks are 160 and 134 s, the Mac's about 86.
- **Whether a Windows user has Python on `PATH`.** The runs did, with its `Scripts` folder. A machine without Python wasn't tried.
- **The strangers in the container** noticed that they had expected a Mac: something of the machine that runs Claude Code shines through.
- **PyPI's relative links** weren't clicked: PyPI answers a script with a check for browsers.
- One start of the Mac's `pip` run was stopped after about 35 seconds, because uv was still in reach. It isn't in the table.

## The PC's runs

They were done on the same day with the same material (the branch `v22/04-material`), whose Windows part had never run. Mended for them, in a copy: the walls, which are new; the stand-in for `claude`, a real `.exe` now, since a `.cmd` loses quotes and line breaks; hooks through Git Bash, as Claude Code runs them there; servers that Claude Code files under a project with forward slashes; the clean-up of read-only files. The dry run and a trial of the whole chain by hand came first.

That trial showed a weak spot of the clock: the script counts any answer with "6:40" as right, also one from Claude Code's own memory. So for both PC runs the transcripts were read, and the package had saved the fact and its note gave the answer. No run had to be done again.
