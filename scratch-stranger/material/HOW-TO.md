# The two runs on the Windows PC

Copy this folder there. Nothing here was run on Windows: the Windows branches of `stranger.py` are written, not tried.

What it is: `stranger.py` makes an empty home in a new temp folder, starts a stranger (`claude -p`, Sonnet) whose only tools are a terminal
in that home and WebFetch, gives it the sentence and `pypi-page.md`, times every command, then plays the person (one session that is told a
fact, two new ones that are asked for it), then sends the second sentence. It ends itself after 45 minutes and deletes the home.

## Before

1. A logged-in work account in `CLAUDE_CONFIG_DIR`; Python 3.9 or newer to run the script; `claude` on PATH.
2. **There is no wall on Windows.** Three things can reach the machine itself:
   - `pip install` writes into the Python it belongs to. Give the stranger one of its own: unpack the `python` package from nuget.org
     (a zip; its `tools` folder is a whole Python with pip via `python -m ensurepip`) into a new folder, one for each run, and pass
     `--path-first "<folder>\tools;<folder>\tools\Scripts"`. A Python that uv installed won't do: it refuses pip. (From memory, not tried: see
     that `pip --version` in the dry run names that folder.)
   - `uv tool update-shell` (2 of 5 strangers here ran it) writes the user's PATH in the registry. The script notes it before the run and puts it back.
   - A stranger that ends "erudition ui" by name ends the machine's own page server too (one here tried). Close that page first, or note its process and look after.
3. Note what is there: hashes of the installed Erudition (`%LOCALAPPDATA%\erudition`, the program in `~\.local\bin`), listings of `~\.claude*` and
   `~\.config\erudition` as far as your account may read them, processes. `look.sh` in the folder above does it on the Mac.

## Run, one at a time

    python stranger.py --place windows --way pip   --out records --dry        # first: terminal, shim, one session, no stranger
    python stranger.py --place windows --way pip   --out records --no-uv --path-first "..."
    python stranger.py --place windows --way vault --out records --path-first "..."

The dry run must show: the empty home as `$HOME`, `claude --version`, `ended my own`, and a session's answer that knows no instructions of the user's.
Its lines are written for a Unix shell, so on Windows some print errors; what counts is that commands run in the home and that a session answers.
`--no-uv` leaves out folders with `uv.exe`, so that the stranger follows the page's `pip install`.

## Read

    python show.py records/windows-pip 900      # the events, each with its seconds from the brief
    python times.py records/windows-pip         # the clock: first command to right answer; step two; installs

The clock is the `start` of the first `command` to the `t` of the `person` event `ask` with `right: true`. Check in that session's transcript
(`sessions/`) that its only prompt is the question and that it read the note with the package's tool.
