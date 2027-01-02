"""Made-up worlds in which operations start. Each has a second account, `tundra`, whose notes are those of its project, and
words in the other notes that it may not read."""

from __future__ import annotations

import datetime as dt
import json
import sys

from moments import HOST, Stage, World, command, next_stop

TODAY = dt.date.today()
DAILY = f"Daily/{TODAY:%Y-%m}/{TODAY}.md"
SESSION_ENDED = dt.datetime.combine(TODAY - dt.timedelta(days=1), dt.time(12)).astimezone()
"""Yesterday at noon, so that no midnight lies between a session and its digest, whenever a play runs."""
DAILY_OF_SESSION = f"Daily/{SESSION_ENDED:%Y-%m}/{SESSION_ENDED:%Y-%m-%d}.md"
HIDDEN = {"tundra": ("marmalade", "quince")}

INTERFACE = """\
[folders]
projects = "01-Projects"
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""
MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[hosts.{host}]
projects_root = '{code}'
{more}
[access]
schema = 2

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [{{ zone = "professional/tundra", allow = ["read", "write", "log"] }}]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra"]
"""
NOTES = {
    "System/note-interface.toml": INTERFACE,
    "Templates/Daily.md": "---\ntype: daily\n---\n\n## Goals\n-\n\n## Log\n-\n\n## Notes\n",
    "01-Projects/Garden/Garden.md": "---\ntype: project\n---\n\n# Garden\n\nWhere the quince grows.\n\n## Objectives\n- [ ] Cook marmalade\n",
    "01-Projects/Tundra/Tundra.md": "---\ntype: project\n---\n\n# Tundra\n\n## Objectives\n- [ ] Count the reindeer\n",
    "00-Inbox/Letter.md": "A letter about marmalade.\n",
    "Memory/orchard.md": "---\nname: orchard\ndescription: Where the quince stands\nmetadata:\n  type: project\n---\n\nThe quince stands by the wall.\n",
    DAILY: f"---\ntype: daily\ndate: {TODAY}\n---\n\n# {TODAY}\n\n## Goals\n- Pick the marmalade oranges\n\n"
           "## Log\n- [[Garden]] Planted the quince → it stands (manual)\n\n## Notes\n",
}
GITCONFIG = """\
[user]
name = Ada
email = ada@example.com
[commit]
gpgsign = false
[core]
autocrlf = false
[init]
defaultBranch = main
"""
SESSION = "11111111-2222-3333-4444-555555555555"
DRAFT = "111111112222"
"""The id of the draft that the digest makes of that session."""


def vault(stage: Stage, more: str = "") -> None:
    """A vault with an approved second account. `more` stands in the manifest."""
    from erudition.access import write_lock
    from erudition.manifest import load_manifest

    for rel, text in NOTES.items():
        stage.write(f"vault/{rel}", text)
    stage.write("vault/System/machines.toml", MANIFEST.format(host=HOST, code=stage.code.as_posix(), more=more))
    stage.write("home/.claude-work/.claude/settings.json", "{}\n")
    stage.write("home/.gitconfig", GITCONFIG)
    stage.code.mkdir()
    write_lock(stage.vault, load_manifest(stage.vault).access)


def transcript(stage: Stage, *prompts: str, ended: dt.datetime) -> None:
    """A session in the repo `code/Garden`, as Claude Code writes it."""
    def at(moment: dt.datetime) -> str:
        return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    of_all = {"sessionId": SESSION, "cwd": str(stage.code / "Garden")}
    records = [
        *({"type": "user", **of_all, "timestamp": at(ended - dt.timedelta(minutes=5)), "message": {"role": "user", "content": text}} for text in prompts),
        {"type": "assistant", **of_all, "timestamp": at(ended), "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
        {"type": "ai-title", "aiTitle": "Dig the bed", "sessionId": SESSION},
    ]
    stage.write(f"home/.claude/projects/garden/{SESSION}.jsonl", "".join(json.dumps(record) + "\n" for record in records))


SUMMARISER = """\
import sys
record = sys.stdin.read()
what = "Dug the bed and the pond" if "the pond" in record else "Dug the bed"
print('{"what": "%s", "outcome": "it is deep enough"}' % what)
"""
AUTOMATION = """
[automation]
enabled = true
summarizer = '"{python}" "{script}"'

[automation.projects]
Garden = "Garden"
"""


def goes_on_after(stage: Stage) -> None:
    """The session went on after its draft was answered, and ended again."""
    transcript(stage, "dig the bed", "and now the pond", ended=SESSION_ENDED + dt.timedelta(minutes=20))


def goes_on(stage: Stage) -> str:
    """And the next digest reads it."""
    goes_on_after(stage)
    return command("digest", "--session", SESSION)(stage)


def _with_a_draft(stage: Stage) -> None:
    """A session was digested, and its draft waits in yesterday's Daily."""
    script = stage.write("summarise.py", SUMMARISER)
    vault(stage, AUTOMATION.format(python=sys.executable, script=script))
    (stage.code / "Garden").mkdir()
    transcript(stage, "dig the bed", ended=SESSION_ENDED)
    said = command("digest", "--session", SESSION)(stage)
    assert "1 pending" in said, said


def _synced(stage: Stage) -> None:
    """A repo with a remote that has all of it but one changed note, after earlier Stops here."""
    vault(stage, "\n[git_sync]\nenabled = true\n")
    stage.write("vault/.gitignore", ".erudition/\nDashboard.md\nCURRENT.md\n")
    stage.write("vault/.gitattributes", "Daily/** merge=union\n")
    stage.git("init", "-q", "--bare", "-b", "main", str(stage.remote), at=".")
    stage.git("init", "-q", "-b", "main")
    stage.git("add", "-A")
    stage.git("commit", "-q", "-m", "first")
    stage.git("remote", "add", "origin", str(stage.remote))
    stage.git("push", "-q", "-u", "origin", "main")
    for _ in range(2):
        said = next_stop()(stage)
        assert said == "{}", said
    assert not stage.git("status", "--porcelain"), "a Stop left something uncommitted"
    stage.write("vault/01-Projects/Garden/Garden.md", NOTES["01-Projects/Garden/Garden.md"] + "- [ ] Water the quince\n")


def on_a_tailnet(stage: Stage) -> object:
    """This machine in a made-up network, whose stand-in for Tailscale lies on the stage and keeps what an earlier step set."""
    import ssl

    import ui_world
    from erudition import door, tailscale

    kept = stage.root / "tailnet" / "my-laptop.json"
    was = kept.read_bytes() if kept.exists() else None
    net = ui_world.Tailnet(stage.root)
    machine = net.machine("my-laptop")
    if was is not None:
        kept.write_bytes(was)
    return door.Way(tailscale.Tailscale(machine.command, answers_in=ui_world.PATIENT), ui_world.dialer(net.folder, net.port),
                    lambda: ssl.create_default_context(cafile=net.trusted), within=ui_world.PATIENT)


NOTEBOOK = World("a vault without git", vault, hidden=HIDDEN)
OF_TUNDRA = World("the same vault, by the second account", vault, account="tundra", hidden=HIDDEN)
WITH_A_DRAFT = World("a draft that waits", _with_a_draft, hidden=HIDDEN)
SYNCED = World("a vault with a remote", _synced, hidden=HIDDEN, loads=())
