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
from erudition import access, dailynote, hook_account, hook_inputs, hook_start, hooks, inputs, logline
from erudition.manifest import machine_name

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
MIXED = "- when planning: `README.md`, [[my-app-Gotchas]]\n- when menu: `README.md`, [[my-app-Gotchas]]\n"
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
    started: set[object] = field(default_factory=set, init=False)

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

    @property
    def given(self) -> list[str]:
        """What every session's state says it was given."""
        return [key for state in self.states for key in json.loads(state.read_text(encoding="utf-8"))["given"]]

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
        """What the hook adds to a prompt, "" for nothing. A session is
        started before its first prompt, as Claude Code does."""
        if given.get("session_id", SESSION) not in self.started:
            self.start(**given)
        answer = self.run("prompt", prompt=text, **given)
        if answer == {}:
            return ""
        assert list(answer) == ["hookSpecificOutput"] and answer["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
        return answer["hookSpecificOutput"]["additionalContext"]

    def process(self, hook: str, within: float = 30, **given: object) -> str:
        """What the hook adds as a process of its own, which must end
        `within` that many seconds."""
        scope = [] if self.viewer == "personal" else ["--scope", self.viewer]
        done = subprocess.run([sys.executable, "-m", "erudition", "hook", hook, *scope], input=json.dumps(self.stdin(**given)),
                              capture_output=True, text=True, encoding="utf-8", timeout=within)
        self.err = done.stderr
        assert done.returncode == 0 and "Traceback" not in done.stderr
        answer = json.loads(done.stdout)
        return answer["hookSpecificOutput"]["additionalContext"] if answer else ""

    def start(self, source: str = "startup", **given: object) -> str:
        """What the start hook this viewer has in a repo says."""
        self.started.add(given.get("session_id", SESSION))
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
    assert (world.err, world.given) == ("", [])


def test_the_config_is_the_machines_and_not_the_working_folders(world):
    """A session can write an `erudition.toml` in the repo it works in."""
    world.monkeypatch.delenv("ERUDITION_VAULT_PATH")
    write(world.tmp / "home/.config/erudition/erudition.toml", f"vault_path = '{world.vault.as_posix()}'\n")
    write(world.repo / "erudition.toml", f"vault_path = '{(world.tmp / 'elsewhere').as_posix()}'\n")
    world.monkeypatch.chdir(world.repo)
    assert world.prompt("planning") == PLANNING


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


@pytest.mark.parametrize("held", [
    "", "{", "[]", '"planning"', "7", "null", "[" * 200_000, '{"given": "planning"}', '{"given": {"a": 1}}', '{"given": [1, null, ["x"]]}',
    '{"given": null, "repo": ["App"], "zone": "professional/acme"}', '{"given": [], "repo": "App", "zone": ["professional/acme"]}'],
    ids=["empty", "torn", "a list", "a text", "a number", "null", "too deep", "given is a text", "given is an object",
         "given holds others", "the repo is a list", "the zone is a list"])
def test_a_state_of_another_shape_is_none_and_the_next_start_writes_a_good_one(world, held):
    world.declare(MIXED)
    world.prompt("planning")
    state, = world.states
    write(state, held)
    files = "`README.md`, " if world.viewer == "personal" else ""
    assert world.prompt("planning") == f'[[my-app]] declares for "planning": {files}[[my-app-Gotchas]]. Read what you need.'
    assert world.err == "" and len(world.given) == 1
    write(state, held)
    world.start("resume")
    assert world.prompt("menu") == '[[my-app]] declares for "menu": `README.md`, [[my-app-Gotchas]]. Read what you need.'


def test_keys_that_arent_text_are_dropped_and_the_others_kept(world):
    world.prompt("planning")
    state, = world.states
    held = json.loads(state.read_text(encoding="utf-8"))
    write(state, json.dumps({**held, "given": [None, *held["given"], 5]}))
    assert (world.prompt("planning"), world.err) == ("", "")


def test_the_state_is_replaced_in_one_step(world):
    """A second name for the old file still holds the old text: whoever is
    killed while writing leaves that one whole."""
    world.declare(MIXED)
    world.prompt("planning")
    state, = world.states
    for step in (lambda: world.prompt("menu"), lambda: world.start("compact")):
        was, before = state.with_name("was"), state.read_text(encoding="utf-8")
        was.unlink(missing_ok=True)
        os.link(state, was)
        step()
        assert was.read_text(encoding="utf-8") == before
        assert not state.exists() or state.read_text(encoding="utf-8") != before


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


def test_a_resumed_sessions_old_state_stays(world):
    world.prompt("planning")
    state, = world.states
    os.utime(state, (state.stat().st_atime, state.stat().st_mtime - 61 * 86400))
    world.start("resume")
    world.prompt("planning", session_id="another")
    assert world.prompt("planning") == "" and state in world.states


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


REWRITE = '[url "https://github.com/{to}/"]\n\tinsteadOf = {written}\n'
REMOTE = '[remote "origin"]\n\turl = https://github.com/{owner}/App.git\n'


@pytest.mark.parametrize("persons, repos, named", [
    (REWRITE.format(to="me", written="https://github.com/acme/"), REMOTE.format(owner="acme"), False),
    (REWRITE.format(to="acme", written="work:"), '[remote "origin"]\n\turl = work:App.git\n', True),
    (REMOTE.format(owner="me"), REMOTE.format(owner="acme"), False),
    ("", "[include]\n\tpath = more\n", False),
    ("", REMOTE.format(owner="acme").replace("[remote", "[Remote"), True)],
    ids=["rewritten away", "rewritten to it", "another in the person's config", "borrowed from a file", "an odd header"])
def test_a_repo_is_placed_by_what_git_says_of_its_origin(acme, persons, repos, named):
    git(acme.repo, "remote", "remove", "origin")
    write(acme.tmp / "home/.gitconfig", persons)
    write(acme.repo / ".git/more", REMOTE.format(owner="acme"))
    with (acme.repo / ".git/config").open("a", encoding="utf-8") as config:
        config.write(repos)
    assert acme.prompt("planning") == (PLANNING if named else "")


def in_a_zone_of_its_own(world: World, *allow: str) -> None:
    """The repo's zone holds no note, and `allow` is what the account may do
    there: what it is told of the note says nothing of the repo."""
    grant = f'{{ zone = "professional/code", allow = {json.dumps(allow)} }}' if allow else ""
    text = MANIFEST.format(code=(world.tmp / "code").as_posix())
    text = text.replace('"log"] }]', f'"log"] }}, {grant}]')
    text = text.replace("remotes =", '\n[zones."professional/code"]\nremotes =')
    write(world.vault / "System/machines.toml", text)
    world.monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    approve(world.vault)


def test_a_repo_the_account_may_only_read_is_enough(acme):
    in_a_zone_of_its_own(acme, "read")
    acme.declare("- always: `README.md`, the readme\n" + DECLARED)
    assert "- `README.md`: the readme" in acme.start()
    assert acme.prompt("planning") == PLANNING


def test_a_grant_that_is_gone_counts_at_the_next_prompt(acme):
    in_a_zone_of_its_own(acme, "read")
    acme.declare(MIXED)
    assert "`README.md`, [[my-app-Gotchas]]" in acme.prompt("planning")
    in_a_zone_of_its_own(acme)
    assert acme.prompt("menu") == '[[my-app]] declares for "menu": [[my-app-Gotchas]]. Read what you need.'


def test_without_a_start_an_account_is_told_only_of_notes(acme):
    acme.declare(MIXED)
    acme.started.add(SESSION)
    assert acme.prompt("planning") == '[[my-app]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'


def test_the_repo_judged_is_the_only_one_whose_files_are_named(acme):
    """The session's folder is another repo at the prompt than at the start."""
    write(acme.vault / "01-Projects/my-app/side/side.md",
          "---\ntype: project\nrepo: Other-Repo\n---\n\n## Links\n### Inputs\n" + MIXED)
    acme.start()
    said = acme.prompt("planning", cwd=str(acme.tmp / "code/Other-Repo"))
    assert said == '[[side]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'


def test_a_start_that_cannot_judge_the_repo_leaves_no_old_answer(acme):
    """The judge stands in for git failing at the second start."""
    acme.declare(MIXED)
    acme.prompt("planning")

    def fails(*_):
        raise OSError("no git")

    acme.monkeypatch.setattr(hook_inputs, "_judged_zone", fails)
    acme.start("compact")
    assert acme.prompt("planning") == '[[my-app]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'


@pytest.mark.parametrize("source", ["startup", "resume", "clear", "compact"])
def test_every_start_judges_the_repo_again_and_only_a_compaction_forgets(acme, source):
    acme.declare(MIXED)
    acme.prompt("planning")
    git(acme.repo, "remote", "set-url", "origin", "https://github.com/me/App.git")
    acme.start(source)
    assert "acme" not in "".join(state.read_text(encoding="utf-8") for state in acme.states)
    assert acme.prompt("menu") == '[[my-app]] declares for "menu": [[my-app-Gotchas]]. Read what you need.'
    git(acme.repo, "remote", "set-url", "origin", "https://github.com/acme/App.git")
    assert bool(acme.prompt("planning")) is (source == "compact")
    acme.start("compact")
    acme.start(source)
    assert "`README.md`" in acme.prompt("menu")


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
    assert world.given == []


def always(world) -> list[str]:
    said = world.start()
    return said[said.index("Declared in"):].splitlines()


def test_the_always_inputs_come_after_the_pages_line(world):
    world.monkeypatch.setattr(hook_start, "page_line", lambda *args: ["the page's line"])
    assert world.start().endswith(f"the page's line\n{ALWAYS}\n")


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
    assert world.given == []
    relayed = '[T3 Code: the agent in T3 thread "a" sent this message, not the user.]\n\nGo on with planning'
    assert world.prompt(relayed) == PLANNING
    quoted = "Why did it say <task-notification> while planning?\n<task-notification>\n</task-notification>"
    assert world.prompt(quoted, session_id="another") == PLANNING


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
    opened = Path.open

    def refusing(self, *args, **more):
        if self == note:
            raise PermissionError(13, "Permission denied", str(self))
        return opened(self, *args, **more)

    world.monkeypatch.setattr(Path, "open", refusing)


def test_an_unreadable_note(world):
    world.declare("- when planning: [[my-app-Gotchas#Hooks]]\n")
    world.start()
    unreadable(world, world.vault / "01-Projects/my-app/my-app-Gotchas.md")
    assert world.prompt("planning") == '[[my-app]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'
    unreadable(world, world.note)
    assert world.prompt("planning", session_id="another") == ""


@pytest.mark.parametrize("broken", ["the manifest", "the interface", "the state"])
def test_a_failure_costs_the_hint_and_no_more(world, broken):
    if broken == "the state":
        world.declare("- when planning: [[my-app-Gotchas]]\n")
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


def hold_the_vaults_lock(world: World) -> None:
    """As another process would: this one's id stands in for that one's. Who
    asks for it waits 3 seconds by default."""
    world.monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 3.0)
    write(world.vault / ".erudition" / logline.LOCK_NAME, f"{os.getpid()} {machine_name()}")


@pytest.mark.parametrize("hook, waited", [("prompt", "1s"), ("session-start", "3s"), ("session-end", "3s")])
@pytest.mark.parametrize("wrong", ["the manifest", "no approved lock"])
def test_only_at_a_prompt_a_failure_waits_a_second_for_the_vaults_lock(acme, hook, waited, wrong):
    hold_the_vaults_lock(acme)
    if wrong == "the manifest":
        write(acme.vault / "System/machines.toml", "[projects-of-mine\n")
    else:
        (acme.vault / access.LOCK_PATH).unlink()
    assert acme.run(hook, prompt="planning") == {}
    line, = [line for line in acme.err.splitlines() if line.startswith("refusal not logged: ")]
    assert line.endswith(f"held for over {waited}")


@pytest.mark.parametrize("surface, waited", [("prompt", "1s"), ("session-start", "3s")])
def test_an_approval_that_goes_while_the_hook_runs_waits_no_longer(acme, surface, waited):
    """Between the look at whose session it is and the look at what it may
    read, which only `load_scope` itself can be asked about."""
    hold_the_vaults_lock(acme)
    (acme.vault / access.LOCK_PATH).unlink()
    with pytest.raises(access.ScopeError):
        hook_account.load_scope("acme", surface)
    assert acme.capsys.readouterr().err.endswith(f"held for over {waited}\n")


def pipe(path: Path) -> Path:
    """A file that whoever opens it to read waits at, until somebody writes."""
    if not hasattr(os, "mkfifo"):
        pytest.skip("no named pipes here")
    path.unlink(missing_ok=True)
    os.mkfifo(path)
    return path


def test_a_pipe_for_a_target_is_not_opened(world):
    pipe(world.vault / "01-Projects/my-app/my-app-Gotchas.md")
    pipe(world.repo / "README.md")
    world.declare("- always: [[my-app-Gotchas#Hooks]], `README.md#Now`\n- when planning: [[my-app-Gotchas#Hooks]], `README.md#Now`\n")
    assert world.process("repo-start" if world.viewer == "personal" else "session-start").endswith("- [[my-app-Gotchas]]\n")
    assert world.process("prompt", prompt="planning") == '[[my-app]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'


def test_a_pipe_for_the_state_is_not_opened_and_gives_way(world):
    world.declare("- when planning: [[my-app-Gotchas]]\n")
    world.prompt("planning")
    state, = world.states
    pipe(state)
    assert world.process("prompt", prompt="planning") == '[[my-app]] declares for "planning": [[my-app-Gotchas]]. Read what you need.'
    assert state.is_file() and world.prompt("planning") == ""
    pipe(state)
    world.process("repo-start" if world.viewer == "personal" else "session-start", source="resume")


HUGE = 3_000_000


def test_only_the_start_of_a_huge_file_is_read(world):
    write(world.vault / "01-Projects/my-app/my-app-Gotchas.md", "# Traps\n" + "x\n" * (HUGE // 2) + "## Hooks\n")
    world.declare("- when planning: [[my-app-Gotchas#Traps]], [[my-app-Gotchas#Hooks]]\n")
    assert world.prompt("planning") == ('[[my-app]] declares for "planning": [[my-app-Gotchas#Traps]], [[my-app-Gotchas]]. '
                                        "Read what you need.")


def test_a_huge_state_is_none(world):
    world.declare("- when planning: [[my-app-Gotchas]]\n")
    said = world.prompt("planning")
    state, = world.states
    write(state, json.dumps({"given": world.given + ["x" * HUGE]}))
    assert world.prompt("planning") == said and world.prompt("planning") == ""
    assert state.stat().st_size < 1000


def test_a_session_start_without_the_inputs_says_the_rest(world):
    world.prompt("planning")
    state, = world.states
    state.unlink()
    write(state / "in-the-way", "x")
    world.monkeypatch.setattr(hook_start, "page_line", lambda *args: ["the page's line"])
    assert world.start("compact").endswith("the page's line\n")
    line, = [line for line in world.err.splitlines() if line.startswith("declared inputs not named: ")]
    assert world.viewer == "personal" or str(world.vault) not in line


@pytest.mark.parametrize("error", [SystemExit, RuntimeError])
def test_whatever_ends_the_inputs_leaves_the_starts_other_lines(world, error):
    def ended(note):
        raise error("the inputs' end")

    world.monkeypatch.setattr(inputs, "declared", ended)
    world.monkeypatch.setattr(hook_start, "page_line", lambda *args: ["the page's line"])
    assert world.start().endswith("the page's line\n")
    assert "declared inputs not named: " in world.err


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
        world.start()
        patch.setattr(hook_inputs, "prompt_context", killed)
        with pytest.raises(KeyboardInterrupt):
            world.prompt("planning")
    assert world.prompt("planning") == ""
    assert world.prompt("planning the menu") == '[[my-app]] declares for "menu": `README.md`. Read what you need.'


def test_four_at_once_leave_a_state_that_can_be_read(world):
    """As processes, the way Claude Code runs the hook."""
    world.start()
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
    """Nor to place a repo whose host is an ssh alias, which `ssh -G` would
    look up."""
    world.start()
    git(world.repo, "remote", "set-url", "origin", "git@github-work:acme/App.git")

    def refused(*args, **more):
        raise AssertionError(f"started {args}")

    world.monkeypatch.setattr(subprocess, "Popen", refused)
    assert world.prompt("planning") == PLANNING
