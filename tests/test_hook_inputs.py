"""What a session is told of its project's declared inputs (ticket v20/04):
the `always:` ones when it starts, a matched `when` input at a prompt.

Through `run_hook_cli` on a built vault and a real repo. The hook input
stands in for Claude Code's, in the shape the ticket's live run recorded."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from conftest import approve
from erudition import access, dailynote, hook_inputs, hook_start, hooks, inputs

MANIFEST = """\
[notes]
interface = "System/note-interface.toml"

[hosts.testbox]
projects_root = '{code}'

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{{ zone = "professional/acme", allow = ["read", "write", "log"] }}]

[zones."professional/acme"]
notes = ["01-Projects/my-app"]
remotes = ["github.com/acme"]
"""
INTERFACE = '[folders]\nprojects = "01-Projects"\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n'
DECLARED = """\
- always: [[my-app-Gotchas]], the traps
- when planning, version: `specs/board.md`, `specs/vN/plan.md`, what is decided and open
"""
ALWAYS = "Declared in [[my-app]] for every session, read what you need:\n- [[my-app-Gotchas]]: the traps"
PLANNING = ('[[my-app]] declares for "planning": `specs/board.md`, `specs/v20/plan.md` (what is decided and open). '
            "Read what you need.")
SESSION = "11111111-2222-4333-8444-555555555555"
VIEWERS = ("personal", "acme")


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                   cwd=folder, check=True, capture_output=True, timeout=60)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


@dataclass
class World:
    tmp: Path
    monkeypatch: pytest.MonkeyPatch
    capsys: pytest.CaptureFixture[str]
    viewer: str = "personal"
    err: str = field(default="", init=False)

    @property
    def vault(self) -> Path:
        return self.tmp / "my-vault"

    @property
    def repo(self) -> Path:
        return self.tmp / "code/App"

    @property
    def note(self) -> Path:
        return self.vault / "01-Projects/my-app/my-app.md"

    @property
    def states(self) -> list[Path]:
        return sorted((self.vault / ".erudition/hints").glob("*"))

    def declare(self, block: str) -> None:
        write(self.note, f"---\ntype: project\nrepo: App\n---\n\n# my-app\n\n## Links\n- [[Else]]\n### Inputs\n{block}")

    def stdin(self, **given: object) -> dict:
        folder = ".claude" if self.viewer == "personal" else ".claude-acme"
        session = given.get("session_id", SESSION)
        return {"session_id": SESSION, "transcript_path": str(self.tmp / f"home/{folder}/projects/x/{session}.jsonl"),
                "cwd": str(self.repo), "prompt_id": "p1", **given}

    def run(self, hook: str, **given: object) -> dict:
        """The hook's answer as the viewer's settings run it; its stderr is
        kept in `err`."""
        if self.viewer == "personal":
            self.monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        else:
            self.monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(self.tmp / "home/.claude-acme"))
        scope = [] if self.viewer == "personal" else ["--scope", self.viewer]
        assert hooks.run_hook_cli(["hook", hook, *scope], stdin_text=json.dumps(self.stdin(**given))) == 0
        said = self.capsys.readouterr()
        self.err = said.err
        assert "Traceback" not in said.err
        return json.loads(said.out)

    def prompt(self, text: object, **given: object) -> str:
        """What the hook adds to a prompt, "" for nothing."""
        answer = self.run("prompt", prompt=text, **given)
        if answer == {}:
            return ""
        assert list(answer) == ["hookSpecificOutput"] and answer["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
        return answer["hookSpecificOutput"]["additionalContext"]

    def start(self, source: str = "startup", **given: object) -> str:
        """What the start hook this viewer has in a repo says."""
        answer = self.run("repo-start" if self.viewer == "personal" else "session-start", source=source, **given)
        return answer["hookSpecificOutput"]["additionalContext"] if answer else ""


def build(tmp: Path, monkeypatch, capsys) -> World:
    world = World(tmp, monkeypatch, capsys)
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR", "ERU_AUTOMATION"):
        monkeypatch.delenv(name, raising=False)
    for name, value in (("HOME", tmp / "home"), ("USERPROFILE", tmp / "home"), ("ERUDITION_VAULT_PATH", world.vault),
                        ("ERUDITION_HOST", "testbox")):
        monkeypatch.setenv(name, str(value))
    write(world.vault / "System/note-interface.toml", INTERFACE)
    write(world.vault / "System/machines.toml", MANIFEST.format(code=(tmp / "code").as_posix()))
    write(world.vault / "01-Projects/my-app/my-app-Gotchas.md", "# Traps\n\n## Hooks\n")
    write(world.vault / "01-Projects/Other/Other.md", "---\ntype: project\nrepo: Other-Repo\n---\n\n## Links\n### Inputs\n"
                                                      "- always: `README.md`, the other one\n- when planning: `README.md`\n")
    write(world.vault / "02-Areas/Diary.md", "# Diary\n")
    for account in (".claude", ".claude-acme"):
        (tmp / "home" / account / "projects/x").mkdir(parents=True)
    for rel in ("specs/board.md", "specs/v9/plan.md", "specs/v20/plan.md", "README.md"):
        write(world.repo / rel, "# Top\n\n## Now\n")
    write(tmp / "code/Other-Repo/README.md", "# Other\n")
    for repo in ("App", "Other-Repo"):
        git(tmp / "code" / repo, "init", "-q")
        git(tmp / "code" / repo, "remote", "add", "origin", f"https://github.com/{'acme' if repo == 'App' else 'me'}/{repo}.git")
    world.declare(DECLARED)
    approve(world.vault)
    monkeypatch.chdir(tmp)
    return world


@pytest.fixture
def personal(tmp_path, monkeypatch, capsys) -> World:
    return build(tmp_path, monkeypatch, capsys)


@pytest.fixture(params=VIEWERS)
def world(request, personal) -> World:
    personal.viewer = request.param
    return personal


# --- at a prompt ---------------------------------------------------------------


def test_a_prompt_with_an_inputs_word_names_its_targets(world):
    assert world.prompt("Are we still PLANNING this?") == PLANNING
    assert inputs.hinted(PLANNING) == "`specs/board.md`, `specs/v20/plan.md` (what is decided and open)"


def test_a_prompt_without_one_says_nothing(world):
    assert world.prompt("Fix the replanning of plans") == ""
    assert (world.err, world.states) == ("", [])


# --- once per session ------------------------------------------------------------


FOUR = """\
- when planning: `README.md`, one
- when planning: `specs/board.md`, two
- when nothing: `README.md`, no
- when version, planning: `specs/v9/plan.md`, three
- when planning, menu: [[my-app-Gotchas#Hooks]], four
"""


def test_two_inputs_are_two_lines_and_a_fourth_waits_for_the_next_match(world):
    world.declare("".join(FOUR.splitlines(keepends=True)[:2]))
    assert world.prompt("planning", session_id="two").split("\n") == [
        '[[my-app]] declares for "planning": `README.md` (one). Read what you need.',
        '[[my-app]] declares for "planning": `specs/board.md` (two). Read what you need.']
    world.declare(FOUR)
    said = world.prompt("planning the version").split("\n")
    assert [line.partition("(")[2].partition(")")[0] for line in said] == ["one", "two", "three"]
    assert said[2].startswith('[[my-app]] declares for "version": `specs/v9/plan.md`')
    assert world.prompt("the menu") == ('[[my-app]] declares for "menu": [[my-app-Gotchas#Hooks]] (four). '
                                        "Read what you need.")
    assert world.prompt("planning the menu") == ""


def test_an_input_is_given_once_a_session(world):
    assert world.prompt("planning") == PLANNING
    assert world.prompt("planning the version") == ""
    assert world.prompt("planning", session_id="another") == PLANNING


def test_a_compaction_makes_it_news_again_and_a_resume_does_not(world):
    world.prompt("planning")
    world.start("resume")
    assert world.prompt("planning") == ""
    world.start("compact", session_id="another")
    assert world.prompt("planning") == ""
    world.start("compact")
    assert world.prompt("planning") == PLANNING


@pytest.mark.parametrize("old, new, again", [
    ("planning, version", "planning", True), ("`specs/board.md`, ", "", True), ("what is", "all that is", False)])
def test_a_line_with_other_words_or_targets_is_news(world, old, new, again):
    world.prompt("planning")
    world.declare(DECLARED.replace(old, new))
    assert bool(world.prompt("planning")) is again


def test_the_state_holds_no_text_and_an_old_one_goes(world):
    for session in ("old", "young"):
        world.prompt("planning", session_id=session)
    old, young = sorted(world.states, key=lambda path: path.stat().st_mtime_ns)
    for path, days in ((old, 61), (young, 59)):
        os.utime(path, (path.stat().st_atime, path.stat().st_mtime - days * 86400))
    world.prompt("planning")
    assert old not in world.states and young in world.states and len(world.states) == 2
    kept = "".join(path.name + path.read_text(encoding="utf-8") for path in world.states)
    assert not any(word in kept for word in ("planning", "specs", SESSION))


# --- which project, which files ----------------------------------------------------


def test_the_project_folder_decides_and_not_where_the_shell_went(world):
    other = str(world.tmp / "code/Other-Repo")
    world.monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world.repo))
    assert world.prompt("planning", cwd=other) == PLANNING
    world.viewer = "personal"
    world.monkeypatch.setenv("CLAUDE_PROJECT_DIR", other)
    assert world.prompt("planning", session_id="other") == '[[Other]] declares for "planning": `README.md`. Read what you need.'


def test_a_worktrees_own_files_are_named(world):
    (world.repo / "specs/v20/plan.md").unlink()
    git(world.repo, "add", "-A")
    git(world.repo, "commit", "-qm", "v9 is the last")
    tree = world.tmp / "trees/my-tree"
    git(world.repo, "worktree", "add", "-q", "-b", "side", str(tree))
    write(tree / "specs/v20/plan.md", "# v20\n")
    assert world.prompt("planning", cwd=str(tree / "specs")) == PLANNING
    assert "`specs/v9/plan.md`" in world.prompt("planning", session_id="main")


@pytest.mark.parametrize("target, named", [
    ("`specs/gone.md`", None), ("`specs`", None), ("[[Gone]]", None), ("[[my-app-Gotchas]]", "[[my-app-Gotchas]]"),
    ("`README.md#Now`", "`README.md#Now`"), ("`README.md#Later`", "`README.md`"), ("`specs/vN/plan.md#now`", "`specs/v20/plan.md#now`"),
    ("[[my-app-Gotchas#Hooks|the hooks]]", "[[my-app-Gotchas#Hooks]]"), ("[[my-app-Gotchas#Gone]]", "[[my-app-Gotchas]]"),
    ("[[01-Projects/my-app/my-app-Gotchas]]", "[[01-Projects/my-app/my-app-Gotchas]]")])
def test_a_target_is_named_as_it_can_be_read(world, target, named):
    world.declare(f"- when planning: {target}, `specs/board.md`, why\n")
    names = f"{named}, `specs/board.md`" if named else "`specs/board.md`"
    assert world.prompt("planning") == f'[[my-app]] declares for "planning": {names} (why). Read what you need.'


def test_an_input_without_a_target_left_is_given_once_its_file_is_there(world):
    world.declare("- when planning: `specs/soon.md`, [[Soon]], why\n- when planning: nothing named\n- when menu: `README.md`\n")
    assert world.prompt("planning") == ""
    assert world.prompt("planning the menu") == '[[my-app]] declares for "menu": `README.md`. Read what you need.'
    write(world.repo / "specs/soon.md", "# Soon\n")
    assert world.prompt("planning") == '[[my-app]] declares for "planning": `specs/soon.md` (why). Read what you need.'
    assert world.prompt("planning") == ""


def test_a_name_too_long_for_a_line_is_passed_over_and_takes_no_place(world):
    long = f"specs/{'x' * 200}/{'y' * 100}.md"
    world.declare(f"- when planning: `{long}`, `README.md`, long\n- when planning: `README.md`, one\n"
                  "- when planning: `specs/board.md`, two\n- when planning: `specs/v9/plan.md`, three\n")
    try:
        write(world.repo / long, "x\n")
    except OSError:
        pytest.skip("the path is too long for this machine")
    said = world.prompt("planning").split("\n")
    assert len(said) == 3 and "(long)" not in said[0] and world.err == ""
    assert world.prompt("planning") == ""


@pytest.mark.parametrize("case", ["outside the code folder", "a repo without a project", "no block", "the vault", "a note that isn't a project"])
def test_nothing_where_nothing_is_declared(world, case):
    where = world.repo
    if case == "outside the code folder":
        where = world.tmp
    elif case == "a repo without a project":
        where = world.tmp / "code/New"
        where.mkdir()
    elif case == "the vault":
        where = world.vault / "01-Projects/my-app"
    elif case == "no block":
        world.note.write_text("---\ntype: project\nrepo: App\n---\n\n## Links\n- [[Else]]\n", encoding="utf-8")
    else:
        world.note.write_text(world.note.read_text(encoding="utf-8").replace("type: project", "type: note"), encoding="utf-8")
    assert world.prompt("planning", cwd=str(where)) == ""
    assert world.err == "" and world.states == []
    assert "Declared in" not in world.start(cwd=str(where))


# --- accounts ----------------------------------------------------------------------


@pytest.fixture
def acme(personal) -> World:
    personal.viewer = "acme"
    return personal


HIDDEN = "- always: [[Diary]], the diary's why\n- when planning: [[Diary#Diary]], another why\n"


def test_a_note_the_account_may_not_read_is_as_one_that_is_gone(acme):
    acme.declare(HIDDEN + DECLARED.replace("[[my-app-Gotchas]]", "[[Diary]], [[my-app-Gotchas]]"))
    diary = acme.vault / "02-Areas/Diary.md"
    there = acme.start(), acme.prompt("planning")
    diary.unlink()
    gone = acme.start(session_id="gone"), acme.prompt("planning", session_id="gone")
    assert there == gone
    assert ALWAYS in there[0] and there[1] == PLANNING and "iary" not in "".join(there)
    acme.viewer = "personal"
    write(diary, "# Diary\n")
    assert "[[Diary]]: the diary's why" in acme.start() and "[[Diary#Diary]] (another why)" in acme.prompt("planning", session_id="mine")


def test_of_two_notes_of_one_name_the_account_gets_its_own(acme):
    write(acme.vault / "00-Inbox/my-app-Gotchas.md", "# Private\n")
    acme.declare("- when planning: [[my-app-Gotchas#Hooks]], [[my-app-Gotchas#Private]]\n")
    assert acme.prompt("planning") == ('[[my-app]] declares for "planning": [[my-app-Gotchas#Hooks]], [[my-app-Gotchas]]. '
                                       "Read what you need.")


@pytest.mark.parametrize("origin, named", [
    ("https://github.com/acme/App.git", True), ("git@github.com:acme/App.git", True),
    ("https://github.com/me/App.git", False), (None, False)])
def test_an_account_is_told_only_of_files_in_a_repo_it_may_read(acme, origin, named):
    git(acme.repo, "remote", "remove", "origin")
    git(acme.repo, "remote", "add", "upstream", "https://github.com/acme/App.git")
    if origin:
        git(acme.repo, "remote", "add", "origin", origin)
    acme.declare("- when planning: `README.md`, [[my-app-Gotchas]]\n- when planning: `README.md`, the why\n")
    said = acme.prompt("planning")
    assert "[[my-app-Gotchas]]" in said
    assert ("README.md" in said, "the why" in said) == (named, named)


def test_an_account_nobody_approved_gets_nothing(acme):
    (acme.vault / access.LOCK_PATH).unlink()
    assert acme.prompt("planning") == ""
    assert acme.err.startswith("erudition hook prompt: ") and "Traceback" not in acme.err


# --- at a session's start -----------------------------------------------------------


def test_a_session_start_names_the_always_inputs(world):
    said = world.start()
    assert said.endswith(f"{ALWAYS}\n") and (world.viewer == "acme" or said == f"{ALWAYS}\n")
    assert "planning" not in said
    assert world.start("resume").endswith(f"{ALWAYS}\n") and world.start("compact").endswith(f"{ALWAYS}\n")
    assert world.states == []


def always(world) -> list[str]:
    said = world.start()
    return said[said.index("Declared in"):].splitlines()


def test_five_inputs_at_most_and_the_rest_is_counted(world):
    world.declare("".join(f"- always: `README.md`, why {n}\n" for n in range(5)))
    assert always(world)[1:] == [f"- `README.md`: why {n}" for n in range(5)]
    world.declare("- always: [[Gone]], not counted\n- always: `README.md`, `specs/board.md`\n"
                  + "".join(f"- always: `README.md`, why {n}\n" for n in range(6)))
    assert always(world)[1:] == ["- `README.md`, `specs/board.md`", *(f"- `README.md`: why {n}" for n in range(4)),
                                 "- 2 more in [[my-app]]"]


@pytest.mark.parametrize("length, shown", [(100, 4), (250, 1), (700, 0)])
def test_whole_lines_and_600_bytes_at_most(world, length, shown):
    world.declare("".join(f"- always: `README.md`, {'é' * (length // 2)}\n" for _ in range(5)))
    said = always(world)
    assert said[1:-1] == [f"- `README.md`: {'é' * (length // 2)}"] * shown
    assert said[-1] == f"- {5 - shown} more in [[my-app]]"
    assert len("\n".join(said).encode()) <= 600


def test_the_vaults_own_start_adds_nothing(personal):
    write(personal.vault / "Memory/CURRENT.md", "Now.\n")
    for folder in (personal.vault, personal.repo):
        personal.monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(folder))
        assert "Declared in" not in json.dumps(personal.run("session-start", source="startup"))


def test_the_scoped_brief_keeps_its_4000_bytes(acme):
    acme.declare(DECLARED + "\n## Gotchas\n" + "".join(f"- {n} {'long ' * 50}\n" for n in range(40)))
    block = acme.start()
    assert block.endswith(f"{ALWAYS}\n")
    acme.declare("\n## Gotchas\n" + "".join(f"- {n} {'long ' * 50}\n" for n in range(40)))
    assert block == acme.start() + f"{ALWAYS}\n"


# --- what isn't a prompt, and what goes wrong ---------------------------------------


def test_a_background_tasks_report_is_no_prompt_and_a_relayed_message_is(world):
    assert world.prompt("<task-notification>\n<summary>planning is done</summary>\n</task-notification>") == ""
    assert world.states == []
    relayed = '[T3 Code: the agent in T3 thread "a" sent this message, not the user.]\n\nGo on with planning'
    assert world.prompt(relayed) == PLANNING


def test_an_automated_run_gets_nothing(world):
    world.monkeypatch.setenv("ERU_AUTOMATION", "1")
    assert (world.prompt("planning"), world.states) == ("", [])


@pytest.mark.parametrize("prompt", [None, 5, ["planning"], {"planning": 1}, ""])
def test_a_prompt_that_isnt_text_gets_nothing(world, prompt):
    assert (world.prompt(prompt), world.err) == ("", "")


@pytest.mark.parametrize("session", [None, "", 5])
def test_without_a_session_to_remember_it_for_nothing_is_given(world, session):
    assert (world.prompt("planning", session_id=session), world.err) == ("", "")
    assert world.start("compact", session_id=session).endswith(f"{ALWAYS}\n")


def test_a_prompt_of_a_megabyte_and_one_with_half_a_character(world):
    assert world.prompt("word-a " * 150_000 + "planning") == PLANNING
    assert world.prompt("\ud800 planning", session_id="\ud800") == PLANNING


def unreadable(world: World, note: Path) -> None:
    """Stands in for a file the system won't open, which a test can't make
    the same way on every system."""
    read = Path.read_text

    def refusing(self, *args, **more):
        if self == note:
            raise PermissionError(13, "Permission denied", str(self))
        return read(self, *args, **more)

    world.monkeypatch.setattr(Path, "read_text", refusing)


def test_an_unreadable_note(world):
    world.declare("- when planning: [[my-app-Gotchas#Hooks]]\n")
    unreadable(world, world.vault / "01-Projects/my-app/my-app-Gotchas.md")
    assert world.prompt("planning") == '[[my-app]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'
    unreadable(world, world.note)
    assert world.prompt("planning", session_id="another") == ""


@pytest.mark.parametrize("broken", ["the manifest", "the interface", "the state"])
def test_a_failure_costs_the_hint_and_no_more(world, broken):
    if broken == "the state":
        world.prompt("planning")
        state, = world.states
        state.unlink()
        write(state / "in-the-way", "x")
        world.monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.1)
    else:
        name = "machines.toml" if broken == "the manifest" else "note-interface.toml"
        write(world.vault / "System" / name, "[projects-of-mine\n")
    assert world.prompt("planning") == ""
    assert world.err.startswith("erudition hook prompt failed: ") and world.err.count("\n") == 1
    if world.viewer == "acme":
        assert "projects-of-mine" not in world.err and str(world.vault) not in world.err


def test_a_session_start_without_the_inputs_says_the_rest(world):
    world.prompt("planning")
    state, = world.states
    state.unlink()
    write(state / "in-the-way", "x")
    world.monkeypatch.setattr(hook_start, "page_line", lambda *args: ["the page's line"])
    assert world.start("compact").endswith("the page's line\n")
    line, = [line for line in world.err.splitlines() if line.startswith("declared inputs not named: ")]
    assert world.viewer == "personal" or str(world.vault) not in line


def test_a_session_start_leaves_a_broken_interface_to_the_prompt(world):
    write(world.vault / "System/note-interface.toml", "[projects-of-mine\n")
    world.monkeypatch.setattr(hook_start, "page_line", lambda *args: ["the page's line"])
    assert world.start().endswith("the page's line\n") and "declared inputs" not in world.err
    assert world.prompt("planning") == "" and "erudition hook prompt failed" in world.err


def test_killed_before_the_answer_one_hint_is_lost_and_the_next_is_given(world):
    world.declare(DECLARED + "- when menu: `README.md`\n")

    def killed(content):
        raise KeyboardInterrupt

    with world.monkeypatch.context() as patch:
        patch.setattr(hook_inputs, "prompt_context", killed)
        with pytest.raises(KeyboardInterrupt):
            world.prompt("planning")
    assert world.prompt("planning") == ""
    assert world.prompt("planning the menu") == '[[my-app]] declares for "menu": `README.md`. Read what you need.'


def test_four_at_once_leave_a_state_that_can_be_read(world):
    """As processes, the way Claude Code runs the hook."""
    world.run("prompt", prompt="")
    given = json.dumps(world.stdin(prompt="planning"))
    scope = [] if world.viewer == "personal" else ["--scope", world.viewer]
    children = [subprocess.Popen([sys.executable, "-m", "erudition", "hook", "prompt", *scope], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8") for _ in range(4)]
    for child in children:
        assert child.stdin is not None
        child.stdin.write(given)
        child.stdin.close()
        child.stdin = None
    said = [child.communicate(timeout=60) for child in children]
    assert [err for _, err in said] == [""] * 4 and {child.returncode for child in children} == {0}
    hints = [answer["hookSpecificOutput"]["additionalContext"] for out, _ in said if (answer := json.loads(out))]
    assert hints and set(hints) == {PLANNING}
    state, = world.states
    assert len(json.loads(state.read_text(encoding="utf-8"))["given"]) == 1
    assert world.prompt("planning") == ""


def test_the_prompt_hook_starts_no_program(world):
    def refused(*args, **more):
        raise AssertionError(f"started {args}")

    world.monkeypatch.setattr(subprocess, "Popen", refused)
    assert world.prompt("planning") == PLANNING
