"""`erudition hook thread-filter` (v14/04): what one work account, acme, gets of
T3 Code's answers.

`tests/fixtures/t3/*.json` stand in for T3 Code's answers, written by hand
from the shapes recorded in specs/v14/evidence/facts.md, and a stub stands in
for its `t3` command. They don't prove that T3 Code still answers this way;
doctor checks the shape on a real machine."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import ui_world
from erudition import access, bootstrap, hooks, refusals, threads
from erudition.manifest import load_manifest

FIXTURES = Path(__file__).parent / "fixtures" / "t3"
TALK = ["assistant_message", "user_message"]
EVERY = ["assistant_message", "reasoning", "command_execution", "dynamic_tool", "user_message"]
HOST = "my-laptop"
PROJECTS = {"p-work": "Work-App", "p-shared": "Shared-Lib", "p-home": "Home-Repo", "p-stray": "Stray"}

MANIFEST = """\
[hosts.my-laptop]
projects_root = {code}

[hosts.desk-pc]
projects_root = 'D:\\GitHub'

[hosts.old-laptop]
projects_root = "~/src"

[access]
schema = 2

[accounts.personal]
github = ["me"]

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{{ zone = "professional/acme", allow = ["read", "write", "log"] }}, {{ zone = "shared/lib", allow = ["read"] }}]

[accounts.zeta]
config_dir = "~/.claude-zeta"
grants = [{{ zone = "professional/zeta", allow = ["read"] }}, {{ zone = "shared/lib", allow = ["read"] }}]

[zones."professional/acme"]
notes = ["01-Projects/Bakery"]
remotes = ["github.com/acme"]

[zones."professional/zeta"]
notes = ["01-Projects/Florist"]
remotes = ["github.com/zeta"]

[zones."shared/lib"]
notes = ["01-Projects/Lib"]
repos = ["Shared-Lib"]
"""
STUB = """\
import json, os, sys, time
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as f:
    f.write(sys.argv[3] + "\\n")
known = json.loads(os.environ["STUB_THREADS"])
if known == "slow":
    time.sleep(30)
if sys.argv[3] not in known:
    sys.exit("Thread not found.")
project, instance = known[sys.argv[3]]
print(json.dumps({"thread": {"threadId": sys.argv[3], "projectId": project, "providerInstanceId": instance}, "messages": [], "error": None}))
"""


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                   capture_output=True, timeout=60)


class World:
    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch):
        self.vault, self.home, self.code = tmp / "my-vault", tmp / "home", tmp / "code"
        self.env = monkeypatch
        # A busy machine can take over 2 s to start the stub's Python; the
        # tests that want a timeout set their own.
        monkeypatch.setattr(threads, "SHOW_TIMEOUT", 30.0)
        for name in [name for name in os.environ if name.startswith(("ERUDITION_", "CLAUDE_", "T3CODE"))]:
            monkeypatch.delenv(name)
        monkeypatch.delenv("ERU_AUTOMATION", raising=False)
        for name, value in {"HOME": self.home, "USERPROFILE": self.home, "ERUDITION_VAULT_PATH": self.vault,
                            "ERUDITION_HOST": HOST, "T3CODE_THREAD_ID": "t-this", "STUB_LOG": tmp / "t3-calls.txt", "STUB_THREADS": "{}"}.items():
            monkeypatch.setenv(name, str(value))
        for folder in (".claude", ".claude-acme", ".claude-zeta"):
            (self.home / folder).mkdir(parents=True)
        for name, origin in {"Work-App": "acme/app", "Shared-Lib": "me/lib", "Home-Repo": "me/home", "Stray": "someone/x"}.items():
            repo = self.code / name
            repo.mkdir(parents=True)
            git(repo, "init", "-q")
            git(repo, "remote", "add", "origin", f"https://github.com/{origin}.git")
        ui_world.write(self.vault, "System/machines.toml", MANIFEST.format(code=json.dumps(self.code.as_posix())))
        access.write_lock(self.vault, load_manifest(self.vault).access)
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(self.home / ".claude-acme"))
        self.settings = {"providerInstances": {
            "claudeAgent": {"driver": "claudeAgent", "config": {}},
            "claude_acme": {"driver": "claudeAgent", "config": {"homePath": "~/.claude-acme"}},
            "claude_zeta": {"driver": "claudeAgent", "config": {"homePath": str(self.home / ".claude-zeta")}},
            "codex": {"driver": "codex", "config": {}}}}
        self.settings_file = ui_world.write(self.home, ".t3/userdata/settings.json", json.dumps(self.settings))
        self.map_file = ui_world.write(self.vault, ".erudition/t3-projects.json", json.dumps({
            HOST: {"projects": {id: str(self.code / name) for id, name in PROJECTS.items()}, "threads": []},
            "desk-pc": {"projects": {"p-new": "D:/code/Work-App"}, "threads": []}}))
        self.stub(tmp)

    def stub(self, tmp: Path) -> None:
        script = tmp / "t3.py"
        script.write_text(STUB, encoding="utf-8")
        if sys.platform == "win32":
            command = tmp / "t3.cmd"
            command.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
        else:
            command = tmp / "t3"
            command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
            command.chmod(0o755)
        self.env.setenv("T3CODE_CLI_PATH", str(command))

    def knows(self, **known: list[str]) -> None:
        self.env.setenv("STUB_THREADS", json.dumps({name.replace("_", "-"): value for name, value in known.items()}))

    def calls(self) -> list[str]:
        log = Path(os.environ["STUB_LOG"])
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []

    def map(self) -> dict:
        return json.loads(self.map_file.read_text(encoding="utf-8"))[HOST]


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


@pytest.fixture
def filtered(world, capsys):
    """The answer the model sees. The hook's stdout must be JSON, and an
    answer that comes out must be of the kind that went in."""
    def _filtered(tool: str, answer: object, *argv: str, **asked: object):
        given = answer if isinstance(answer, (str, list)) else json.dumps(answer)
        stdin = json.dumps({"tool_name": f"mcp__t3-code__{tool}", "tool_input": asked, "tool_response": given})
        capsys.readouterr()
        assert hooks.run_hook_cli(["hook", "thread-filter", *(argv or ("--scope", "acme"))], stdin_text=stdin) == 0
        said = json.loads(capsys.readouterr().out)
        if not said:
            return answer
        out = said["hookSpecificOutput"]
        assert out["hookEventName"] == "PostToolUse" and isinstance(out["updatedMCPToolOutput"], type(given))
        text = out["updatedMCPToolOutput"] if isinstance(given, str) else out["updatedMCPToolOutput"][0]["text"]
        try:
            return json.loads(text)
        except ValueError:
            return text

    return _filtered


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def thread(instance: str = "claude_acme", project: str = "p-work", **changes: object) -> dict:
    answer = fixture("thread_read")
    answer["thread"] |= {"providerInstanceId": instance, "projectId": project, **changes}
    for run in answer["recentRuns"]:
        run["providerInstanceId"] = instance
    return answer


def kinds(answer: dict) -> list[str]:
    return [item["type"] for item in answer["items"]]


# --- t3_thread_read -----------------------------------------------------------------


OTHERS = ["claudeAgent", "claude_zeta", "codex", "gone"]


@pytest.mark.parametrize("project", ["p-work", "p-shared", "p-home", "p-stray", "p-new"])
def test_its_own_thread_is_whole_in_any_project(filtered, project):
    answer = thread(project=project)
    assert filtered("t3_thread_read", answer) == answer


@pytest.mark.parametrize("instance", OTHERS)
@pytest.mark.parametrize("project, left", [("p-work", TALK), ("p-shared", TALK), ("p-home", []), ("p-stray", []), ("p-new", [])])
@pytest.mark.parametrize("view", ["messages", "activity"])
def test_another_accounts_thread(filtered, instance, project, left, view):
    answer = thread(instance, project)
    if view == "messages":
        answer["items"] = [item for item in answer["items"] if item["type"] in TALK]
    got = filtered("t3_thread_read", answer)
    assert kinds(got) == left and "WORK-" not in json.dumps(got)
    if left:
        assert got["thread"] == answer["thread"] and got["recentRuns"] == answer["recentRuns"]
        assert ("left out 3 items" in got.get("note", "")) is (view == "activity")
    else:
        assert got["thread"] == {"threadId": "t-other", "title": "Fix the order form", "projectId": project}
        assert got.keys() == {"thread", "items", "note"} and "SAID-" not in json.dumps(got)
        assert ("t3_project_read" in got["note"]) is (project == "p-new")


def two_accounts(answer: dict) -> None:
    answer["recentRuns"][1]["providerInstanceId"] = "claudeAgent"


def inherited(answer: dict) -> None:
    answer["items"][2]["sourceThreadId"] = "t-parent"


def no_runs(answer: dict) -> None:
    answer["recentRuns"] = []


@pytest.mark.parametrize("change, why, this_thread_too", [
    (two_accounts, "more than one account", True), (inherited, "more than one account", True), (no_runs, "runLimit 50", False)])
def test_its_own_thread_that_may_hold_anothers_work(filtered, change, why, this_thread_too):
    answer = thread()
    change(answer)
    got = filtered("t3_thread_read", answer)
    assert kinds(got) == TALK and why in got["note"]

    for item in answer["items"]:
        item["sourceThreadId"] = item["sourceThreadId"].replace("t-other", "t-this")
    answer["thread"]["threadId"] = "t-this"
    assert kinds(filtered("t3_thread_read", answer)) == (TALK if this_thread_too else EVERY)


@pytest.mark.parametrize("project", ["p-home", "p-stray", "p-new"])
def test_anothers_messages_in_its_own_thread_need_an_open_project(filtered, project):
    """A thread of a closed project handed over from another account."""
    answer = thread(project=project)
    answer["recentRuns"][1]["providerInstanceId"] = "claudeAgent"
    got = filtered("t3_thread_read", answer)
    assert got["items"] == [] and "SAID-" not in json.dumps(got) and got["thread"]["title"]

    answer = thread(project=project)
    answer["items"][0]["sourceThreadId"] = "t-before"
    assert filtered("t3_thread_read", answer)["items"] == []


def test_one_tool_item_read_alone(filtered):
    answer = thread()
    answer |= {"items": [answer["items"][2]], "recentRuns": []}
    got = filtered("t3_thread_read", answer, itemId="i3")
    assert got["items"] == [] and "without itemId" in got["note"] and "runLimit 50" in got["note"]


def test_an_action_counts_only_for_the_tool_that_has_it(world, filtered):
    world.knows(t_other=["p-home", "claudeAgent"])
    given = fixture("thread_calls")
    for action in ("edit", "respond"):
        assert "SAID-" not in json.dumps(filtered("t3_thread_wait", given["wait"], threadId="t-other", action=action))
    assert filtered("t3_queue", given["queue"], threadId="t-other", action="edit") == given["queue"]
    assert filtered("t3_queue", given["queue"], threadId="t-other", action="respond") != given["queue"]


def test_a_note_of_t3_codes_own_is_kept(filtered):
    answer = thread("claudeAgent") | {"note": "Read the rest with itemId."}
    assert filtered("t3_thread_read", answer)["note"].startswith("Read the rest with itemId. Erudition left out 3 items")


def linked_project(folder: str, origin: str | None) -> dict:
    identity = origin and {"canonicalKey": f"github.com/{origin}", "locator": {
        "source": "git-remote", "remoteName": "origin", "remoteUrl": f"https://github.com/{origin}.git"}}
    return fixture("project_read") | {"id": "p-far", "workspaceRoot": folder, "repositoryIdentity": identity}


@pytest.mark.parametrize("folder, origin, left", [
    ("D:\\GitHub\\Work-App", "acme/app", TALK),
    ("d:/github/work-app/packages/api", "acme/app", TALK),
    ("D:\\GitHub\\Shared-Lib", "me/lib", TALK),
    ("/Users/someone/src/Work-App", "acme/app", TALK),
    ("D:\\GitHub\\Home-Repo", "me/home", []),
    ("D:\\GitHub\\Florist", "zeta/shop", []),
    ("D:\\GitHub\\Stray", "someone/x", []),
    ("D:\\GitHub\\Work-App", None, []),
    ("D:\\GitHub", "acme/app", []),
    ("D:\\GitHub\\Shared-Lib\\..\\Home-Repo", "me/home", []),
    ("D:\\Elsewhere\\Shared-Lib", "me/lib", []),
    ("/srv/someone/src/Work-App", "acme/app", []),
])
def test_a_linked_machines_thread_follows_its_projects_repo(filtered, folder, origin, left):
    """It is never the account's own: its instance ids can equal this
    machine's and mean another account."""
    answer = linked_project(folder, origin)
    before = filtered("t3_thread_read", thread(project="p-far"), environmentId="env-2")
    assert before["items"] == [] and "projectId p-far and environmentId env-2" in before["note"]
    assert filtered("t3_project_read", answer, projectId="p-far", environmentId="env-2") == answer
    for view in ("messages", "activity"):
        assert kinds(filtered("t3_thread_read", thread(project="p-far"), environmentId="env-2", view=view)) == left
    found = fixture("thread_search")
    found["matches"] = [found["matches"][0] | {"projectId": "p-far"}]
    got = filtered("t3_thread_search", found, query="x", environmentId="env-2")
    assert [match.get("snippet") for match in got["matches"]] == (["SNIP-work"] if left else [None])


def far_thread(filtered, identity: object, folder: str = "D:\\GitHub\\Work-App") -> dict:
    """What acme reads of a linked machine's thread once T3 Code named its
    project with `identity`; the project's answer must pass unchanged."""
    answer = fixture("project_read") | {"id": "p-far", "workspaceRoot": folder, "repositoryIdentity": identity}
    assert filtered("t3_project_read", answer, projectId="p-far", environmentId="env-2") == answer
    return filtered("t3_thread_read", thread(project="p-far"), environmentId="env-2")


ACME_URL = "https://github.com/acme/app.git"


@pytest.mark.parametrize("identity", [
    {"canonicalKey": "github.com/acme/app", "locator": {"source": "git-remote", "remoteName": "upstream", "remoteUrl": ACME_URL}},
    {"canonicalKey": "github.com/acme/app", "locator": {"source": "git-remote", "remoteUrl": ACME_URL}},
    {"canonicalKey": "github.com/acme/app", "locator": None},
    {"canonicalKey": "github.com/acme/app", "locator": {"source": "git-remote", "remoteName": "origin"}},
    {"canonicalKey": "github.com/acme/app", "locator": {"source": "git-remote", "remoteName": "origin", "remoteUrl": 7}},
    {"canonicalKey": "github.com/acme/app"},
    "github.com/acme/app",
    None,
])
def test_a_linked_project_whose_origin_t3_code_doesnt_name_stays_closed(filtered, identity):
    """Only the locator of the remote named origin says whose a linked repo
    is: a fork's upstream can belong to the work account's owner."""
    got = far_thread(filtered, identity)
    assert got["items"] == [] and "origin" in got["note"] and "SAID-" not in json.dumps(got)


@pytest.mark.parametrize("folder, left", [
    ("/home/someone/src/Shared-Lib", TALK),
    ("/home/someone/src/shared-lib", []),
    ("/home/someone/SRC/Shared-Lib", []),
    ("/Users/someone/src/SHARED-LIB/x", []),
    ("d:/github/shared-lib", TALK),
])
def test_a_linked_paths_letter_case_counts_unless_it_is_a_windows_drive(filtered, folder, left):
    """A case-sensitive machine's `shared-lib` is another folder than the
    `Shared-Lib` a zone names."""
    identity = {"canonicalKey": "github.com/me/lib", "locator": {
        "source": "git-remote", "remoteName": "origin", "remoteUrl": "https://github.com/me/lib.git"}}
    assert kinds(far_thread(filtered, identity, folder)) == left


def test_a_linked_machines_ssh_alias_is_not_resolved_here(filtered, monkeypatch):
    """An alias names whatever host the linked machine's ssh config says;
    this machine's `ssh -G` (stubbed) says nothing about it."""
    monkeypatch.setattr(access, "_ssh_config", lambda alias: "hostname github.com\n")
    access.resolve_ssh_alias.cache_clear()
    try:
        identity = {"canonicalKey": "gh-work/acme/app", "locator": {
            "source": "git-remote", "remoteName": "origin", "remoteUrl": "git@gh-work:acme/app.git"}}
        assert far_thread(filtered, identity)["items"] == []
    finally:
        access.resolve_ssh_alias.cache_clear()


def test_this_machines_own_environment_id_reads_as_this_machine(world, filtered):
    """T3 Code keeps this machine's environment id in its userdata, as
    `t3_environment_read` names it."""
    ui_world.write(world.home, ".t3/userdata/environment-id", "env-here\n")
    own = thread(project="p-home")
    assert filtered("t3_thread_read", own, environmentId="env-here") == own
    assert kinds(filtered("t3_thread_read", thread("claudeAgent"), environmentId="env-here")) == TALK
    assert filtered("t3_thread_read", own, environmentId="env-2")["items"] == []


def test_a_linked_machines_hidden_match_names_the_machine_to_ask(filtered):
    found = fixture("thread_search")
    found["matches"] = [found["matches"][0] | {"projectId": "p-far"}]
    got = filtered("t3_thread_search", found, query="x", environmentId="env-2")
    assert "t3_project_read with environmentId env-2" in got["note"]


def test_each_machines_projects_are_its_own(world, filtered):
    """A project known on one machine says nothing about the same id on another."""
    filtered("t3_project_read", linked_project("D:/GitHub/Work-App", "acme/app"), projectId="p-far", environmentId="env-2")
    filtered("t3_project_read", linked_project("D:/GitHub/Stray", "someone/x") | {"id": "p-far-2"}, projectId="p-far-2",
             environmentId="env-2")
    assert kinds(filtered("t3_thread_read", thread(project="p-far"), environmentId="env-2")) == TALK
    assert filtered("t3_thread_read", thread(project="p-far"), environmentId="env-3")["items"] == []
    assert filtered("t3_thread_read", thread("claudeAgent", "p-far"))["items"] == []
    assert filtered("t3_thread_read", thread(project="p-work"), environmentId="env-2")["items"] == []
    filtered("t3_project_read", fixture("project_read") | {"workspaceRoot": str(world.code / "Work-App")}, projectId="p-new")
    assert kinds(filtered("t3_thread_read", thread(project="p-far"), environmentId="env-2")) == TALK


def test_waiting_on_a_linked_machines_thread_gives_its_status(world, filtered):
    got = filtered("t3_thread_wait", fixture("thread_calls")["wait"], threadId="t-other", environmentId="env-2")
    assert got["status"] == "idle" and "SAID-" not in json.dumps(got) and "t3_thread_read" in got["note"]
    assert world.calls() == []


def test_text_blocks_come_back_as_text_blocks(filtered):
    got = filtered("t3_thread_read", [{"type": "text", "text": json.dumps(thread("claudeAgent"))}])
    assert kinds(got) == TALK


# --- search, wait, queue, questions, projects --------------------------------------------


def test_search_keeps_every_title_and_the_open_snippets(filtered):
    answer = fixture("thread_search")
    got = filtered("t3_thread_search", answer, query="x")
    assert [match["title"] for match in got["matches"]] == [match["title"] for match in answer["matches"]]
    assert [match.get("snippet") for match in got["matches"]] == ["SNIP-work", "SNIP-shared", None, None, None]
    assert "2 matches" in got["note"]
    answer["matches"] = answer["matches"][:2]
    assert filtered("t3_thread_search", answer, query="x") == answer


@pytest.mark.parametrize("known, shown", [
    (["p-home", "claude_acme"], True), (["p-work", "claudeAgent"], True), (["p-shared", "codex"], True),
    (["p-home", "claudeAgent"], False), (["p-new", "claudeAgent"], False), (None, False)])
@pytest.mark.parametrize("tool, answer", [("t3_thread_wait", "wait"), ("t3_queue", "queue"), ("t3_queue", "queue_one"),
                                          ("t3_pending_request", "question"), ("t3_pending_request", "questions")])
def test_wait_queue_and_questions(world, filtered, known, shown, tool, answer):
    world.knows(**({"t_other": known} if known else {}))
    given = fixture("thread_calls")[answer]
    got = filtered(tool, given, threadId="t-other", action="read")
    assert world.calls() == ["t-other"]
    if shown:
        assert got == given
        return
    assert "SAID-" not in json.dumps(got) and ("hidden" in got["note"] or "closed" in got["note"])
    ids = {"wait": {"threadId": "t-other", "runId": "run-2", "status": "idle", "timedOut": False,
                    "resultRun": {"runId": "run-2", "status": "completed"}},
           "queue": {"items": [{"queuedRunId": "run-3"}], "nextCursor": None}, "queue_one": {"queuedRunId": "run-3"},
           "question": {"requestId": "req-1"}, "questions": {"requestIds": ["req-1"]}}
    assert {key: value for key, value in got.items() if key != "note"} == ids[answer]


def test_this_threads_queue_and_calls_that_act_ask_nothing(world, filtered):
    given = fixture("thread_calls")["queue"]
    assert filtered("t3_queue", given, action="list") == given
    for tool, action in (("t3_queue", "edit"), ("t3_queue", "cancel"), ("t3_pending_request", "respond")):
        assert filtered(tool, {"sequence": 4}, action=action, threadId="t-other") == {"sequence": 4}
    assert world.calls() == []


def test_a_project_that_was_read_is_known_from_then_on(world, filtered):
    answer = fixture("project_read") | {"workspaceRoot": str(world.code / "Work-App")}
    assert filtered("t3_thread_read", thread("claudeAgent", "p-new"))["items"] == []
    assert filtered("t3_project_read", answer, projectId="p-new") == answer
    assert kinds(filtered("t3_thread_read", thread("claudeAgent", "p-new"))) == TALK
    assert json.loads(world.map_file.read_text(encoding="utf-8"))["desk-pc"]["projects"] == {"p-new": "D:/code/Work-App"}

    moved = answer | {"workspaceRoot": str(world.code / "Home-Repo")}
    assert filtered("t3_project_read", moved, projectId="p-new", environmentId="env-2") == moved
    assert world.map()["projects"]["p-new"] == str(world.code / "Work-App")
    filtered("t3_project_read", moved, projectId="p-new")
    assert filtered("t3_thread_read", thread("claudeAgent", "p-new"))["items"] == []


# --- errors and failures -------------------------------------------------------------------


def test_t3_codes_own_error_passes(filtered):
    error = {"_tag": "OrchestratorMcpFailure", "code": "thread_not_found", "message": "Thread x was not found."}
    assert filtered("t3_thread_read", error) == error
    assert filtered("t3_thread_read", error | {"items": ["WORK-x"]}) == threads.HIDDEN


def renamed(answer: dict) -> None:
    answer["thread"]["instanceId"] = answer["thread"].pop("providerInstanceId")


def item_without_type(answer: dict) -> None:
    del answer["items"][1]["type"]


def list_for_dict(answer: dict) -> None:
    answer["thread"] = [answer["thread"]]


def dict_for_list(answer: dict) -> None:
    answer["items"] = {"1": answer["items"][0]}


@pytest.mark.parametrize("change", [renamed, item_without_type, list_for_dict, dict_for_list])
@pytest.mark.parametrize("instance", ["claude_acme", "claudeAgent"])
def test_an_unknown_shape_is_hidden(world, filtered, change, instance):
    answer = thread(instance)
    change(answer)
    assert filtered("t3_thread_read", answer) == threads.HIDDEN
    assert refusals.read(world.vault)[-1]["surface"] == "hook thread-filter"


@pytest.mark.parametrize("given", ["no JSON, SAID-x", "[]", "3", [], [{"type": "image", "data": "x"}],
                                   [{"type": "text", "text": "{}"}, {"type": "text", "text": "SAID-x"}]])
def test_an_answer_that_is_no_object_is_hidden(filtered, given):
    assert filtered("t3_thread_read", given) == threads.HIDDEN


@pytest.mark.parametrize("broken", ["settings gone", "settings broken", "lock gone", "lock broken", "filter raises",
                                    "another account's hook", "not approved"])
def test_whatever_fails_hides_the_answer(world, filtered, monkeypatch, broken):
    if broken == "settings gone":
        world.settings_file.unlink()
    elif broken == "settings broken":
        world.settings_file.write_text('{"providerInstances": [', encoding="utf-8")
    elif broken == "lock gone":
        (world.vault / access.LOCK_PATH).unlink()
    elif broken == "lock broken":
        (world.vault / access.LOCK_PATH).write_text("<<<<<<< ours\n", encoding="utf-8")
    elif broken == "filter raises":
        def boom(*args):
            raise RuntimeError("WORK-secret")

        monkeypatch.setattr(threads, "filter_answer", boom)
    elif broken == "another account's hook":
        assert filtered("t3_thread_read", thread(), "--scope", "zeta") == threads.HIDDEN
        return
    else:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.home / ".claude-new"))
    assert filtered("t3_thread_read", thread()) == threads.HIDDEN


def test_input_the_hook_cannot_read_hides_the_answer(world, capsys):
    assert hooks.run_hook_cli(["hook", "thread-filter", "--scope", "acme"], stdin_text="{nope") == 0
    assert json.loads(json.loads(capsys.readouterr().out)["hookSpecificOutput"]["updatedMCPToolOutput"]) == threads.HIDDEN


def test_it_runs_in_an_automation_run_and_never_for_the_personal_account(world, filtered, monkeypatch):
    monkeypatch.setenv("ERU_AUTOMATION", "1")
    assert filtered("t3_thread_read", thread("claudeAgent", "p-home"))["items"] == []
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    answer = thread("claude_acme", "p-home")
    assert filtered("t3_thread_read", answer, "") == answer


# --- an answer too large, which Claude Code saves to a file -------------------------------


def saved(folder: Path, text: str) -> tuple[Path, str]:
    path = folder / "mcp-t3-code-t3_thread_read-1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path, (f"Error: result (2,119,013 characters) exceeds maximum allowed tokens. Output has been saved to {path}.\n"
                  "Format: JSON\nUse offset and limit parameters to read portions of the file.")


def test_a_saved_answer_is_filtered_in_its_file(world, filtered):
    folder = world.home / ".claude-acme/projects/-code/session/tool-results"
    path, said = saved(folder, json.dumps(thread("claudeAgent")))
    got = filtered("t3_thread_read", said)
    assert got.startswith(said) and "Erudition filtered that file" in got
    assert kinds(json.loads(path.read_text(encoding="utf-8"))) == TALK

    path, said = saved(folder, json.dumps([{"type": "text", "text": json.dumps(thread("claudeAgent", "p-home"))}]))
    filtered("t3_thread_read", said)
    assert json.loads(path.read_text(encoding="utf-8"))["items"] == []

    own = json.dumps(thread())
    path, said = saved(folder, own)
    assert filtered("t3_thread_read", said) == said and path.read_text(encoding="utf-8") == own


def test_a_saved_answer_is_replaced_in_one_step(world, filtered, monkeypatch):
    folder = world.home / ".claude-acme/projects/-code/session/tool-results"
    path, said = saved(folder, json.dumps(thread("claudeAgent")))
    before, seen, replace = path.read_text(encoding="utf-8"), [], os.replace

    def watched(source, target):
        seen.append(path.read_text(encoding="utf-8"))
        replace(source, target)

    monkeypatch.setattr(os, "replace", watched)
    filtered("t3_thread_read", said)
    assert before in seen and kinds(json.loads(path.read_text(encoding="utf-8"))) == TALK
    assert [p.name for p in folder.iterdir()] == [path.name]


def test_a_saved_answer_that_cannot_be_filtered_is_emptied(world, filtered):
    path, said = saved(world.home / ".claude-acme/projects/-code/session/tool-results", "WORK-x, cut off {")
    assert filtered("t3_thread_read", said) == threads.HIDDEN and path.read_text(encoding="utf-8") == ""


@pytest.mark.parametrize("folder", [".claude/projects/-home/session/tool-results", ".claude-acme/projects/-code/notes"])
def test_a_file_that_is_no_saved_answer_of_this_account_is_left_alone(world, filtered, folder):
    path, said = saved(world.home / folder, "keep me")
    assert filtered("t3_thread_read", said) == threads.HIDDEN and path.read_text(encoding="utf-8") == "keep me"


# --- session start and the settings --------------------------------------------------------


def session_start(world, capsys, cwd: Path) -> str:
    capsys.readouterr()
    stdin = json.dumps({"session_id": "s", "cwd": str(cwd)})
    assert hooks.run_hook_cli(["hook", "session-start", "--scope", "acme"], stdin_text=stdin) == 0
    return json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]


def test_a_session_in_a_worktree_maps_its_project_to_the_repo_once(world, capsys):
    world.map_file.unlink()
    world.knows(t_this=["p-work", "claude_acme"])
    repo, worktree = world.code / "Work-App", world.home / ".t3/worktrees/fix"
    git(repo, "commit", "-q", "--allow-empty", "-m", "x")
    git(repo, "worktree", "add", "-q", str(worktree))
    for _ in range(2):
        session_start(world, capsys, worktree)
    assert world.calls() == ["t-this"] and world.map()["threads"] == ["t-this"]
    assert list(world.map()["projects"]) == ["p-work"]
    assert Path(world.map()["projects"]["p-work"]).resolve() == repo.resolve()


def test_a_session_start_never_replaces_what_t3_code_said(world, capsys):
    world.knows(t_this=["p-home", "claude_acme"])
    session_start(world, capsys, world.code / "Work-App")
    assert world.map() == {"linked": {}, "projects": {id: str(world.code / name) for id, name in PROJECTS.items()}, "threads": ["t-this"]}


@pytest.mark.parametrize("t3", ["missing", "slow", "unknown"])
def test_a_session_starts_without_t3(world, capsys, monkeypatch, t3):
    monkeypatch.setattr(threads, "SHOW_TIMEOUT", 0.5)
    if t3 == "missing":
        monkeypatch.setenv("T3CODE_CLI_PATH", str(world.home / "no-t3"))
    if t3 == "slow":
        monkeypatch.setenv("STUB_THREADS", '"slow"')
    before = world.map()
    begun = time.monotonic()
    assert "Scope acme" in session_start(world, capsys, world.code / "Work-App") and world.map() == before
    assert time.monotonic() - begun < 15, "a stuck t3 held the session up"


@pytest.mark.parametrize("change, told", [(None, False), ("gone", True), ("matcher", True), ("other account", True), ("no net", True)])
def test_a_session_says_when_the_settings_lack_a_hook(world, capsys, change, told):
    settings = {"hooks": copy.deepcopy(bootstrap.scope_hooks("acme"))}
    group = settings["hooks"]["PostToolUse"][0]
    if change == "gone":
        del settings["hooks"]["PostToolUse"]
    elif change == "matcher":
        group["matcher"] = "mcp__t3-code__t3_thread_read"
    elif change == "other account":
        group["hooks"][0]["command"] = "erudition hook thread-filter --scope zeta"
    elif change == "no net":
        group["hooks"][0]["command"] = "erudition hook thread-filter --scope acme"
    ui_world.write(world.home, ".claude-acme/settings.json", json.dumps(settings))
    text = session_start(world, capsys, world.code / "Work-App")
    assert ("run `erudition bootstrap --yes --scope acme` from the personal account" in text) is told
