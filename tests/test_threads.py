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
import shutil
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

import ui_world
from erudition import access, bootstrap, dailynote, hooks, refusals, threads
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
        # A busy machine can take over 2 s to start the stub's Python, and over
        # 200 ms to look at a few saved answers; the tests that want a timeout
        # set their own.
        for limit in ("SHOW_TIMEOUT", "_LOOKUP_SECONDS", "_LOOK_SECONDS"):
            monkeypatch.setattr(threads, limit, 30.0)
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


# --- saved answers that no filter dealt with, looked through at a session's start ------------
#
# A stand-in writes the file as Claude Code would. That Claude Code still names
# and places it so isn't shown here.


RESULTS = ".claude-acme/projects/-code/session/tool-results"


def answer_file(world, answer: object, tool: str = "t3_thread_read", minutes: float = 11, name: str = "1-abc",
                folder: Path | None = None) -> Path:
    """An answer that was saved and that no filter saw."""
    path = (folder or world.home / RESULTS) / f"mcp-t3-code-{tool}-{name}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(answer if isinstance(answer, str) else json.dumps(answer), encoding="utf-8")
    aged(path, minutes)
    return path


def aged(path: Path, minutes: float) -> None:
    then = time.time() - minutes * 60
    os.utime(path, (then, then))


def words(folder: Path) -> list[str]:
    """The files below `folder` that hold a word of the other account's thread."""
    return [str(path.relative_to(folder)) for path in folder.rglob("*")
            if path.is_file() and any(word in path.read_text(encoding="utf-8", errors="replace") for word in ("WORK-", "SAID-"))]


def test_a_start_filters_a_saved_answer_that_no_filter_saw(world, capsys):
    closed = answer_file(world, thread("claudeAgent", "p-home"))
    opened = answer_file(world, thread("claudeAgent"), name="2-def")
    own = json.dumps(thread())
    kept = answer_file(world, own, name="3-ghi")
    told = session_start(world, capsys, world.code / "Work-App")
    assert json.loads(closed.read_text(encoding="utf-8"))["items"] == []
    assert kinds(json.loads(opened.read_text(encoding="utf-8"))) == TALK
    assert kept.read_text(encoding="utf-8") == own and "cleared" not in told


def far(kind: str) -> tuple[str, object]:
    """An answer that a question about a linked machine could have brought,
    or that names no thread. This session's own thread and this machine would
    each let it pass."""
    calls = fixture("thread_calls")
    queued = {"items": [{"queuedRunId": "run-3", "text": "WORK-queued", "truncated": False}], "nextCursor": None}
    own_instance = thread(project="p-far")
    search = fixture("thread_search")
    search["matches"] = [search["matches"][0] | {"projectId": "p-far", "snippet": "SAID-far"}]
    return {"a queue names no thread": ("t3_queue", queued),
            "a question names no thread": ("t3_pending_request", calls["question"]),
            "a run of a thread unknown here": ("t3_thread_wait", calls["wait"] | {"threadId": "t-far"}),
            "a linked thread whose instance is named as ours": ("t3_thread_read", own_instance),
            "a linked match": ("t3_thread_search", search),
            "another form": ("t3_thread_read", {"thread": "WORK-x"}),
            "no JSON": ("t3_thread_read", "WORK-x, cut off {"),
            "no text": ("t3_thread_wait", [{"type": "image", "data": "SAID-x"}])}[kind]


FAR = ["a queue names no thread", "a question names no thread", "a run of a thread unknown here",
       "a linked thread whose instance is named as ours", "a linked match", "another form", "no JSON", "no text"]


@pytest.mark.parametrize("kind", FAR)
def test_what_a_saved_answer_does_not_name_is_not_taken_from_the_session(world, capsys, kind):
    """The session has a thread of its own, which is the account's."""
    world.knows(t_this=["p-work", "claude_acme"])
    tool, answer = far(kind)
    path = answer_file(world, answer, tool)
    before = world.map()
    session_start(world, capsys, world.code / "Work-App")
    assert path.read_text(encoding="utf-8") == ""
    assert world.map()["projects"] == before["projects"] and not world.map().get("linked")


def told_of(path: Path) -> str:
    """What the hook is given for an answer that was saved to `path`."""
    return (f"Error: result (2,119,013 characters) exceeds maximum allowed tokens. Output has been saved to {path}.\n"
            "Format: JSON\nUse offset and limit parameters to read portions of the file.")


WHOSE = {"own": ("p-home", "claude_acme"), "open": ("p-work", "claudeAgent"), "closed": ("p-home", "claudeAgent")}
MATCH = {"own": 0, "open": 1, "closed": 2}
NAMES_NO_THREAD = ("t3_queue", "t3_pending_request")
"""T3 Code's answers of these two never say whose thread they are about."""


def of(world, tool: str, whose: str) -> object:
    project, instance = WHOSE[whose]
    world.knows(t_other=[project, instance])
    if tool == "t3_thread_read":
        return thread(instance, project)
    if tool == "t3_thread_search":
        found = fixture("thread_search")
        return found | {"matches": [found["matches"][MATCH[whose]]]}
    if tool == "t3_project_read":
        return fixture("project_read") | {"workspaceRoot": str(world.code / PROJECTS[project])}
    calls = fixture("thread_calls")
    return calls[{"t3_thread_wait": "wait", "t3_queue": "queue", "t3_pending_request": "question"}[tool]]


@pytest.mark.parametrize("whose", list(WHOSE))
@pytest.mark.parametrize("tool", threads.TOOLS)
def test_a_saved_answer_that_was_filtered_keeps_its_content(world, filtered, capsys, tool, whose):
    """Looked at again as when the list of what was dealt with is lost."""
    path = answer_file(world, of(world, tool, whose), tool)
    filtered(tool, told_of(path), threadId="t-other", projectId="p-new", action="read")
    first = path.read_bytes()
    aged(path, 11)
    shutil.rmtree(world.vault / ".erudition/t3-answers", ignore_errors=True)
    session_start(world, capsys, world.code / "Work-App")
    unjudgeable = tool in NAMES_NO_THREAD and whose != "closed"
    assert path.read_bytes() == (b"" if unjudgeable else first)


def linked_forms(world, filtered, kind: str) -> tuple[str, Path]:
    """A saved answer of a linked machine's thread, filtered when asked."""
    tool, answer, asked = "t3_thread_read", thread(project="p-far"), {"environmentId": "env-2"}
    if kind == "search":
        tool, answer = "t3_thread_search", fixture("thread_search")
    if kind == "wait":
        tool, answer, asked = "t3_thread_wait", fixture("thread_calls")["wait"], asked | {"threadId": "t-other"}
    if kind == "a thread t3 does not know":
        tool, answer, asked = "t3_thread_wait", fixture("thread_calls")["wait"], {"threadId": "t-other"}
    if kind in ("no origin", "open"):
        origin = "acme/app" if kind == "open" else None
        filtered("t3_project_read", linked_project("D:/GitHub/Work-App", origin), projectId="p-far", **asked)
    if kind == "closed":
        filtered("t3_project_read", linked_project("D:/GitHub/Stray", "someone/x"), projectId="p-far", **asked)
    path = answer_file(world, answer, tool)
    filtered(tool, told_of(path), **asked)
    return tool, path


@pytest.mark.parametrize("items", ["every kind", "conversation only"])
def test_a_raw_answer_with_a_note_of_t3_codes_own_is_not_taken_for_filtered(world, capsys, items):
    answer = thread("claudeAgent", "p-home") | {"note": "Read the rest with itemId."}
    if items == "conversation only":
        answer["items"] = [item for item in answer["items"] if item["type"] in TALK]
    path = answer_file(world, answer)
    session_start(world, capsys, world.code / "Work-App")
    assert json.loads(path.read_bytes())["items"] == [] and words(world.home / ".claude-acme") == []


@pytest.mark.parametrize("kind", ["unknown", "no origin", "closed", "open", "search", "wait", "a thread t3 does not know"])
def test_every_form_the_filter_writes_is_left_as_it_is(world, filtered, capsys, kind):
    _, path = linked_forms(world, filtered, kind)
    first = path.read_bytes()
    assert b'"note": ' in first
    aged(path, 11)
    shutil.rmtree(world.vault / ".erudition/t3-answers", ignore_errors=True)
    session_start(world, capsys, world.code / "Work-App")
    assert path.read_bytes() == first


@pytest.mark.parametrize("minutes, is_taken", [(0, False), (9, False), (11, True), (-60 * 24 * 30, True)],
                         ids=["just written", "younger", "older", "dated in a month"])
def test_only_a_saved_answer_older_than_ten_minutes_is_taken(world, capsys, minutes, is_taken):
    """A younger one may still be in the hands of a running hook. A date in the
    future would keep it there until that day."""
    answer = thread("claudeAgent", "p-home")
    path = answer_file(world, answer, minutes=minutes)
    left = path.with_name(f"{path.name}.4711.tmp")
    left.write_text("SAID-left", encoding="utf-8")
    aged(left, minutes)
    session_start(world, capsys, world.code / "Work-App")
    assert (path.read_text(encoding="utf-8") != json.dumps(answer)) is is_taken
    assert left.exists() is not is_taken


def test_a_left_file_that_cant_be_deleted_is_tried_at_each_start(world, capsys, monkeypatch):
    """Its folder changes no more, so nothing else would bring a start back to it."""
    path = answer_file(world, thread("claudeAgent", "p-home"))
    left = path.with_name(f"{path.name}.4711.tmp")
    left.write_text("SAID-left", encoding="utf-8")
    aged(left, 11)
    unlink = Path.unlink

    def refusing(self, missing_ok=False):
        if self.name == left.name:
            raise PermissionError(13, "held by another program", str(self))
        unlink(self, missing_ok)

    with monkeypatch.context() as holding:
        holding.setattr(Path, "unlink", refusing)
        holding.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.05)
        session_start(world, capsys, world.code / "Work-App")
        aged(path.parent, 11)
        for _ in range(2):
            session_start(world, capsys, world.code / "Work-App")
    assert left.exists()
    session_start(world, capsys, world.code / "Work-App")
    assert not left.exists()


COULD_NOT = "⚠️ A saved answer about other threads couldn't be cleared: "


def held(monkeypatch, path: Path, reading: bool = False) -> None:
    """A stand-in for another program that holds `path`, as Windows would
    refuse it; that Windows refuses so isn't shown here."""
    replace = os.replace

    def refusing(source, target):
        if os.path.realpath(target) == os.path.realpath(path):
            raise PermissionError(13, "held by another program", str(target))
        replace(source, target)

    def unreadable(read):
        def reading(self, *args, **kwargs):
            if os.path.realpath(self) == os.path.realpath(path):
                raise PermissionError(13, "held by another program", str(self))
            return read(self, *args, **kwargs)
        return reading

    monkeypatch.setattr(os, "replace", refusing)
    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.05)
    if reading:
        for read in (Path.read_bytes, Path.read_text):
            monkeypatch.setattr(Path, read.__name__, unreadable(read))


@pytest.mark.parametrize("reading", [False, True], ids=["at the replace", "at the read too"])
def test_a_held_answer_is_said_at_each_start_until_it_can_be_cleared(world, filtered, capsys, monkeypatch, reading):
    answer = thread("claudeAgent", "p-home")
    path = answer_file(world, answer)
    with monkeypatch.context() as holding:
        held(holding, path, reading)
        assert filtered("t3_thread_read", told_of(path)) == threads.HIDDEN
        aged(path, 11)
        for _ in range(2):
            told = session_start(world, capsys, world.code / "Work-App")
            assert f"{COULD_NOT}{path}. Delete that file." in told.splitlines()
        assert "WORK-" in path.read_bytes().decode() if not reading else True
    told = session_start(world, capsys, world.code / "Work-App")
    assert "cleared" not in told and words(world.home / ".claude-acme") == []


def test_a_held_answer_that_can_be_emptied_says_nothing(world, capsys, monkeypatch):
    """Read refused, replace not: what can't be judged is emptied."""
    path = answer_file(world, thread("claudeAgent", "p-home"))
    read_bytes = Path.read_bytes

    def unreadable(self):
        if self.name == path.name:
            raise PermissionError(13, "held by another program", str(self))
        return read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", unreadable)
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    monkeypatch.undo()
    assert path.stat().st_size == 0


@pytest.mark.parametrize("gone", [False, True], ids=["still listed", "gone"])
def test_a_read_that_says_not_there_clears_nothing_while_the_file_is_listed(world, capsys, monkeypatch, gone):
    path = answer_file(world, thread("claudeAgent", "p-home"))
    read_bytes = Path.read_bytes

    def not_there(self):
        if self.name != path.name:
            return read_bytes(self)
        if gone:
            os.remove(self)
        raise FileNotFoundError(2, "not there", str(self))

    with monkeypatch.context() as for_a_while:
        for_a_while.setattr(Path, "read_bytes", not_there)
        told = session_start(world, capsys, world.code / "Work-App")
    assert (f"{COULD_NOT}{path}. Delete that file." in told.splitlines()) is not gone
    if not gone:
        assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
        assert words(world.home / ".claude-acme") == []


def test_an_answer_that_cant_be_cleared_starves_none_of_the_older(world, capsys, monkeypatch):
    """Here a start's time is over after one answer."""
    monkeypatch.setattr(threads, "_LOOK_SECONDS", -1.0)
    answer = thread("claudeAgent", "p-home")
    stuck, *older = [answer_file(world, answer, minutes=11 + n, name=f"{n}-abc") for n in range(3)]
    with monkeypatch.context() as holding:
        held(holding, stuck)
        for _ in range(3):
            assert f"{COULD_NOT}{stuck}. Delete that file." in session_start(world, capsys, world.code / "Work-App")
        assert all(b"WORK-" not in path.read_bytes() for path in older)
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def test_those_that_cant_be_cleared_are_tried_in_turn(world, capsys, monkeypatch):
    monkeypatch.setattr(threads, "_LOOK_SECONDS", -1.0)
    answer = thread("claudeAgent", "p-home")
    one, other = [answer_file(world, answer, minutes=11 + n, name=f"{n}-abc") for n in range(2)]
    with monkeypatch.context() as holding:
        held(holding, one)
        with monkeypatch.context() as for_a_while:
            held(for_a_while, other)
            for _ in range(2):
                session_start(world, capsys, world.code / "Work-App")
        for _ in range(2):
            session_start(world, capsys, world.code / "Work-App")
        assert b"WORK-" not in other.read_bytes() and b"WORK-" in one.read_bytes()


def listed(world) -> list[str]:
    return json.loads((world.vault / ".erudition/t3-answers/acme.json").read_text(encoding="utf-8"))["files"]


@pytest.mark.parametrize("answer", ["nothing to go", "something to go", "can't be filtered"])
def test_what_the_filter_dealt_with_is_not_looked_at_again(world, filtered, capsys, answer):
    """A linked machine's answer can't be judged without its question."""
    filtered("t3_project_read", linked_project("D:/GitHub/Work-App", "acme/app"), projectId="p-far", environmentId="env-2")
    read = thread(project="p-far")
    read["items"] = [item for item in read["items"] if item["type"] in TALK]
    if answer == "something to go":
        read = thread(project="p-far")
    if answer == "can't be filtered":
        read = "SAID-cut off {"
    path = answer_file(world, read)
    filtered("t3_thread_read", told_of(path), environmentId="env-2")
    first = path.read_bytes()
    assert listed(world) == [f"session/{path.name}"]
    aged(path, 11)
    session_start(world, capsys, world.code / "Work-App")
    assert path.read_bytes() == first


def test_the_list_holds_the_newest_500(world, filtered, capsys):
    kept = world.vault / ".erudition/t3-answers/acme.json"
    ui_world.write(world.vault, ".erudition/t3-answers/acme.json", json.dumps({"files": [f"old/{n}" for n in range(500)]}))
    path = answer_file(world, thread())
    session_start(world, capsys, world.code / "Work-App")
    assert listed(world) == [*(f"old/{n}" for n in range(1, 500)), f"session/{path.name}"]
    assert kept.stat().st_size < 100_000


@pytest.mark.parametrize("broken", ["", "[", "{\"files\": 3}", "[" * 100_000], ids=["empty", "cut", "another form", "deep"])
def test_a_damaged_list_counts_for_nothing(world, capsys, broken):
    ui_world.write(world.vault, ".erudition/t3-answers/acme.json", broken)
    path = answer_file(world, thread("claudeAgent", "p-home"))
    session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == [] and listed(world) == [f"session/{path.name}"]


def unreadable_list(monkeypatch) -> None:
    """A stand-in for another program that holds the list of what was dealt with."""
    read_bytes = Path.read_bytes

    def refusing(self):
        if self.name == "acme.json" and self.parent.name == "t3-answers":
            raise PermissionError(13, "held by another program", str(self))
        return read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", refusing)
    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.05)


@pytest.mark.parametrize("refused_as", ["this machine does", "Windows does"])
def test_a_list_that_is_a_folder_stops_no_answer_from_being_cleared(world, capsys, monkeypatch, refused_as):
    (world.vault / ".erudition/t3-answers/acme.json").mkdir(parents=True)
    answer_file(world, thread("claudeAgent", "p-home"))
    if refused_as == "Windows does":
        unreadable_list(monkeypatch)
    assert "Scope acme" in session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def started(world, capsys) -> tuple[str, str]:
    """What the session is told, and what its start printed on stderr."""
    capsys.readouterr()
    stdin = json.dumps({"session_id": "s", "cwd": str(world.code / "Work-App")})
    assert hooks.run_hook_cli(["hook", "session-start", "--scope", "acme"], stdin_text=stdin) == 0
    said = capsys.readouterr()
    return json.loads(said.out)["hookSpecificOutput"]["additionalContext"], said.err


@pytest.mark.parametrize("dealt", ["a linked machine's open thread", "its own queue"])
def test_a_held_list_empties_nothing_that_was_dealt_with(world, filtered, capsys, monkeypatch, dealt):
    """Neither of the two could be judged again without its question."""
    tool, answer, asked = "t3_queue", fixture("thread_calls")["queue"], {"threadId": "t-this", "action": "list"}
    if dealt != "its own queue":
        filtered("t3_project_read", linked_project("D:/GitHub/Work-App", "acme/app"), projectId="p-far", environmentId="env-2")
        tool, answer, asked = "t3_thread_read", thread(project="p-far"), {"environmentId": "env-2"}
        answer["items"] = [item for item in answer["items"] if item["type"] in TALK]
    path = answer_file(world, answer, tool)
    filtered(tool, told_of(path), **asked)
    first = path.read_bytes()
    assert first and listed(world) == [f"session/{path.name}"]
    aged(path, 11)
    with monkeypatch.context() as holding:
        unreadable_list(holding)
        started(world, capsys)
    assert path.read_bytes() == first


def test_a_held_list_leaves_the_look_out_until_the_next_start(world, capsys, monkeypatch):
    ui_world.write(world.vault, ".erudition/t3-answers/acme.json", json.dumps({"files": ["old/1"]}))
    path = answer_file(world, thread("claudeAgent", "p-home"))
    first = path.read_bytes()
    with monkeypatch.context() as holding:
        unreadable_list(holding)
        told, err = started(world, capsys)
    assert "Scope acme" in told and "cleared" not in told
    assert path.read_bytes() == first and listed(world) == ["old/1"]
    assert [line for line in err.splitlines() if "saved answers not cleared" in line] == [
        "saved answers not cleared: Held (the full error is in `erudition access show`, from the personal account)"]
    started(world, capsys)
    assert words(world.home / ".claude-acme") == [] and listed(world) == ["old/1", f"session/{path.name}"]


@pytest.mark.skipif(getattr(os, "geteuid", lambda: 0)() == 0, reason="no folder here is shut by its mode")
def test_a_list_in_a_folder_that_is_shut_counts_as_held(world, filtered, capsys):
    """There the system doesn't even say whether the file is one."""
    path = answer_file(world, fixture("thread_calls")["queue"], "t3_queue")
    filtered("t3_queue", told_of(path), threadId="t-this", action="list")
    first = path.read_bytes()
    aged(path, 11)
    shut = world.vault / ".erudition/t3-answers"
    shut.chmod(0o000)
    try:
        told, err = started(world, capsys)
    finally:
        shut.chmod(0o755)
    assert "Scope acme" in told and "saved answers not cleared: Held" in err
    assert first and path.read_bytes() == first and listed(world) == [f"session/{path.name}"]


@pytest.mark.parametrize("file", ["the map", "T3 Code's settings", "T3 Code's settings, half written"])
def test_while_nothing_says_whose_a_project_is_no_answer_is_judged(world, capsys, monkeypatch, file):
    """An own answer counted as nobody's then and was emptied for good."""
    own, others = answer_file(world, thread(), name="1-abc"), answer_file(world, thread("claudeAgent", "p-home"), name="2-abc")
    first, settings = own.read_bytes(), world.settings_file.read_text(encoding="utf-8")
    with monkeypatch.context() as holding:
        if file.endswith("half written"):
            world.settings_file.write_text(settings[:40], encoding="utf-8")
        else:
            held(holding, world.map_file if file == "the map" else world.settings_file, reading=True)
        told, err = started(world, capsys)
    assert "Scope acme" in told and "saved answers not cleared: " in err
    assert own.read_bytes() == first and b"WORK-" in others.read_bytes()
    world.settings_file.write_text(settings, encoding="utf-8")
    started(world, capsys)
    home = world.home / ".claude-acme"
    assert own.read_bytes() == first and words(home) == [str(own.relative_to(home))]


def test_without_t3_codes_settings_the_answers_are_still_cleared(world, capsys):
    """T3 Code is gone from this machine, its answers aren't."""
    answer_file(world, thread("claudeAgent", "p-home"))
    world.settings_file.unlink()
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def test_the_filter_takes_a_held_list_for_no_empty_one(world, filtered, monkeypatch):
    """It writes the list with one name more, so what it can't read it must not write."""
    ui_world.write(world.vault, ".erudition/t3-answers/acme.json", json.dumps({"files": ["old/1"]}))
    path = answer_file(world, thread("claudeAgent", "p-home"))
    with monkeypatch.context() as holding:
        unreadable_list(holding)
        assert "Erudition filtered that file" in filtered("t3_thread_read", told_of(path))
    assert listed(world) == ["old/1"] and words(world.home / ".claude-acme") == []


def linked(link: Path, to: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(to, target_is_directory=to.is_dir())
    except OSError:
        pytest.skip("this Windows account may make no links")


@pytest.mark.parametrize("level", ["file", "tool-results", "session", "project"])
def test_a_link_that_leads_out_of_the_folder_is_never_followed(world, capsys, tmp_path, level):
    outside = answer_file(world, thread("claudeAgent", "p-home"), folder=tmp_path / "outside/proj/sess/tool-results")
    projects = world.home / ".claude-acme/projects"
    link, to = {"file": (projects / "-code/session/tool-results" / outside.name, outside),
                "tool-results": (projects / "-code/session/tool-results", outside.parent),
                "session": (projects / "-code/sess", outside.parents[1]),
                "project": (projects / "proj", outside.parents[2])}[level]
    linked(link, to)
    if os.utime in os.supports_follow_symlinks:
        then = outside.stat().st_mtime
        os.utime(link, (then, then), follow_symlinks=False)
    before = outside.read_bytes()
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    assert outside.read_bytes() == before and link.is_symlink()


def test_a_config_folder_that_is_a_link_is_looked_through(world, capsys, tmp_path):
    home = world.home / ".claude-acme"
    home.rmdir()
    (tmp_path / "dotfiles").mkdir()
    linked(home, tmp_path / "dotfiles")
    path = answer_file(world, thread("claudeAgent", "p-home"))
    session_start(world, capsys, world.code / "Work-App")
    assert words(tmp_path / "dotfiles") == [] and path.stat().st_size > 0


@pytest.mark.parametrize("which", [".claude-acme", ".claude-acme/projects"])
def test_a_folder_that_leads_into_another_accounts_is_left_alone(world, capsys, which):
    """Written, it would be that account's file."""
    folder = world.home / which
    theirs = world.home / (".claude" if which == ".claude-acme" else ".claude/projects")
    path = answer_file(world, thread("claudeAgent", "p-home"), folder=world.home / ".claude/projects/-home/s/tool-results")
    before = path.read_bytes()
    if folder.exists():
        folder.rmdir()
    linked(folder, theirs)
    assert "Scope acme" in session_start(world, capsys, world.code / "Work-App")
    assert path.read_bytes() == before


def test_without_a_config_folder_there_is_nothing_to_do(world, capsys):
    (world.home / ".claude-acme").rmdir()
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    assert not (world.vault / ".erudition/t3-answers").exists()


@pytest.mark.parametrize("unlisted", ["projects", "-code-2"])
def test_a_folder_that_cannot_be_listed_costs_no_start(world, capsys, monkeypatch, unlisted):
    path = answer_file(world, thread("claudeAgent", "p-home"))
    (world.home / ".claude-acme/projects/-code-2/s/tool-results").mkdir(parents=True)
    scandir = os.scandir

    def refusing(folder="."):
        if Path(folder).name == unlisted:
            raise PermissionError(13, "not allowed", str(folder))
        return scandir(folder)

    with monkeypatch.context() as patched:
        patched.setattr(os, "scandir", refusing)
        told = session_start(world, capsys, world.code / "Work-App")
    assert "Scope acme" in told and (words(world.home / ".claude-acme") == []) is (unlisted != "projects")
    assert refusals.read(world.vault)[-1]["surface"] == "hook session-start"
    assert path.exists()


def test_a_folder_named_like_an_answer_is_no_answer(world, capsys):
    folder = world.home / RESULTS / "mcp-t3-code-t3_thread_read-1-abc.txt"
    folder.mkdir(parents=True)
    ui_world.write(folder, "inside.txt", "keep me")
    aged(folder, 11)
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    assert (folder / "inside.txt").read_text(encoding="utf-8") == "keep me"


def test_what_another_tool_saved_is_left_alone(world, capsys):
    path = answer_file(world, "SAID-x", "t3_thread_list")
    session_start(world, capsys, world.code / "Work-App")
    assert path.read_text(encoding="utf-8") == "SAID-x"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes")
def test_a_named_pipe_that_is_named_like_an_answer_holds_no_start(world, capsys):
    path = world.home / RESULTS / "mcp-t3-code-t3_thread_read-1-abc.txt"
    path.parent.mkdir(parents=True)
    os.mkfifo(path)
    aged(path, 11)
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")


def test_an_account_that_was_approved_since_has_its_answers_cleared(world, filtered, capsys):
    """While it wasn't, the filter could only hide the answer."""
    approval = world.vault / access.LOCK_PATH
    approved = approval.read_bytes()
    approval.unlink()
    path = answer_file(world, thread("claudeAgent", "p-home"))
    assert filtered("t3_thread_read", told_of(path)) == threads.HIDDEN and "WORK-" in path.read_text(encoding="utf-8")
    approval.write_bytes(approved)
    aged(path, 11)
    session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def test_two_starts_at_once_clear_the_answers_once(world):
    """As two processes, as two sessions that start together."""
    paths = [answer_file(world, thread("claudeAgent", "p-home"), name=f"{n}-abc") for n in range(20)]
    stdin = json.dumps({"session_id": "s", "cwd": str(world.code / "Work-App")})
    patient = "import sys\nfrom erudition import cli, threads\nthreads._LOOK_SECONDS = 60\nsys.exit(cli.main(sys.argv[1:]))\n"
    argv = [sys.executable, "-P", "-c", patient, "hook", "session-start", "--scope", "acme"]
    both = [subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             encoding="utf-8") for _ in range(2)]
    said = [one.communicate(stdin, timeout=60) for one in both]
    assert all(one.returncode == 0 for one in both) and all("cleared" not in out for out, _ in said), said
    assert words(world.home / ".claude-acme") == []
    assert all(json.loads(path.read_text(encoding="utf-8"))["items"] == [] for path in paths)


def test_the_time_for_the_answers_begins_when_all_are_listed(world, capsys, monkeypatch):
    """The clock here stands still but for the listing, which takes an hour."""
    clock, result_folders = [0.0], threads._result_folders

    def slow(*args):
        for folder in result_folders(*args):
            clock[0] += 3600
            yield folder

    monkeypatch.setattr(threads, "_result_folders", slow)
    monkeypatch.setattr(threads, "time", types.SimpleNamespace(**{**vars(time), "monotonic": lambda: clock[0]}))
    for n in range(3):
        answer_file(world, thread("claudeAgent", "p-home"), name=f"{n}-abc")
    session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def test_a_start_that_runs_out_of_time_goes_on_at_the_next_with_the_newest_left(world, capsys, monkeypatch):
    monkeypatch.setattr(threads, "_LOOK_SECONDS", 0)
    paths = [answer_file(world, thread("claudeAgent", "p-home"), name=f"{minutes}-abc", minutes=minutes) for minutes in (30, 11, 20)]

    def uncleared() -> list[int]:
        return sorted(int(path.stem.split("-")[-2]) for path in paths if "WORK-" in path.read_text(encoding="utf-8"))

    for left in ([20, 30], [30], []):
        session_start(world, capsys, world.code / "Work-App")
        assert uncleared() == left


def test_a_folder_with_nothing_left_is_listed_again_only_once_it_changes(world, capsys, monkeypatch):
    """Listing thousands of folders takes longer than a start may."""
    answer_file(world, thread())
    aged(world.home / RESULTS, 20)
    listed_folders: list[str] = []
    scandir = os.scandir

    def watched(folder="."):
        listed_folders.append(Path(folder).name)
        return scandir(folder)

    monkeypatch.setattr(os, "scandir", watched)
    for _ in range(2):
        session_start(world, capsys, world.code / "Work-App")
    listed_folders.clear()
    session_start(world, capsys, world.code / "Work-App")
    assert "tool-results" not in listed_folders

    later = answer_file(world, thread("claudeAgent", "p-home"), name="2-def")
    session_start(world, capsys, world.code / "Work-App")
    assert "tool-results" in listed_folders and json.loads(later.read_text(encoding="utf-8"))["items"] == []


def recorded(world) -> dict:
    return json.loads((world.vault / ".erudition/t3-answers/acme.json").read_text(encoding="utf-8")).get("folders", {})


def test_a_folder_with_a_young_answer_is_listed_at_the_next_start(world, capsys):
    path = answer_file(world, thread("claudeAgent", "p-home"), minutes=9)
    aged(path.parent, 20)
    session_start(world, capsys, world.code / "Work-App")
    assert "WORK-" in path.read_text(encoding="utf-8")
    aged(path, 11)
    session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def test_a_folder_that_changed_just_now_is_not_recorded(world, capsys):
    """A file added within the same tick of the disk's clock would not change its time."""
    answer_file(world, thread())
    for _ in range(2):
        session_start(world, capsys, world.code / "Work-App")
    assert "-code/session" not in recorded(world)


@pytest.mark.parametrize("answer", ["a run", "a thread read"])
def test_this_sessions_own_thread_counts_for_nothing(world, capsys, answer):
    """Another account ran it, in a project that is closed to this one. The
    filter, asked by this session, would show its conversation."""
    world.knows(t_this=["p-home", "claudeAgent"])
    tool, given = "t3_thread_wait", fixture("thread_calls")["wait"] | {"threadId": "t-this"}
    if answer == "a thread read":
        tool, given = "t3_thread_read", thread(project="p-home", threadId="t-this")
        given["recentRuns"][1]["providerInstanceId"] = "claudeAgent"
        for item in given["items"]:
            item["sourceThreadId"] = "t-this"
    path = answer_file(world, given, tool)
    session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == [] and path.stat().st_size > 0


def test_a_held_answer_keeps_its_folder_on_the_list_to_look_at(world, capsys, monkeypatch):
    path = answer_file(world, thread("claudeAgent", "p-home"))
    aged(path.parent, 20)
    with monkeypatch.context() as holding:
        held(holding, path)
        assert COULD_NOT in session_start(world, capsys, world.code / "Work-App")
    assert "cleared" not in session_start(world, capsys, world.code / "Work-App")
    assert words(world.home / ".claude-acme") == []


def test_what_a_start_cannot_do_is_told_without_a_word_of_it(world, capsys, monkeypatch):
    """An error's text can quote a note or name another account."""
    answer_file(world, thread("claudeAgent", "p-home"))

    def boom(*args):
        raise RuntimeError("WORK-secret")

    monkeypatch.setattr(threads, "look_through_saved", boom)
    capsys.readouterr()
    assert hooks.run_hook_cli(["hook", "session-start", "--scope", "acme"],
                              stdin_text=json.dumps({"session_id": "s", "cwd": str(world.code / "Work-App")})) == 0
    said = capsys.readouterr()
    assert "Scope acme" in json.loads(said.out)["hookSpecificOutput"]["additionalContext"]
    assert "saved answers not cleared: RuntimeError" in said.err and "WORK-secret" not in said.err + said.out


KILLED = """\
import os, sys
under, at, count = os.environ["KILL_UNDER"], int(os.environ["KILL_AT"]), 0


def watch(event, args):
    global count
    if event in ("open", "os.rename", "os.remove", "os.mkdir", "os.truncate") and str(args[0]).startswith(under):
        if count == at:
            os._exit(9)
        count += 1


sys.addaudithook(watch)
from erudition import cli
sys.exit(cli.main(sys.argv[1:]))
"""
"""Ends the program before its `KILL_AT`th file event below `KILL_UNDER`, as a
kill would: nothing of it is closed, removed or written after."""


@pytest.mark.parametrize("answer", ["a closed thread", "one that can't be filtered"])
def test_wherever_the_filter_is_killed_the_next_start_leaves_no_word(world, capsys, tmp_path, answer):
    folder, workdir = world.home / ".claude-acme", world.vault / ".erudition"
    raw = json.dumps(thread("claudeAgent", "p-home")) if answer == "a closed thread" else "WORK-x SAID-y, cut off {"
    ends, found = [], set()
    for at in range(200):
        path = answer_file(world, raw, minutes=0)
        shutil.rmtree(workdir / "t3-answers", ignore_errors=True)
        stdin = json.dumps({"tool_name": "mcp__t3-code__t3_thread_read", "tool_input": {"threadId": "t-other"},
                            "tool_response": told_of(path)})
        done = subprocess.run([sys.executable, "-P", "-c", KILLED, "hook", "thread-filter", "--scope", "acme"], input=stdin,
                              capture_output=True, text=True, encoding="utf-8", timeout=60,
                              env={**os.environ, "KILL_UNDER": os.path.realpath(tmp_path), "KILL_AT": str(at)})
        ends.append(done.returncode)
        found.add(path.read_text(encoding="utf-8") == raw)
        for left in [path, *path.parent.glob("*.tmp")]:
            aged(left, 11)
        session_start(world, capsys, world.code / "Work-App")
        assert words(folder) == [], f"killed before event {at}: {done.stderr}"
        assert not path.stat().st_size or json.loads(path.read_text(encoding="utf-8"))["items"] == [], at
        if done.returncode == 0:
            break
    assert ends[-1] == 0 and set(ends[:-1]) == {9}, ends
    assert found == {True, False}, "no kill on one side of the replacing"


@pytest.mark.speed
@pytest.mark.skipif(sys.platform == "win32", reason="the limit is the Mac's; Windows asks a folder's time far more slowly")
def test_a_start_with_5000_sessions_and_nothing_to_do_is_quick(world, within, monkeypatch):
    """Three of four sessions have saved results, and some of those an answer
    that was dealt with before."""
    projects = world.home / ".claude-acme/projects"
    for project in range(100):
        for session in range(50):
            folder = projects / f"-code-{project}" / f"{project:04d}{session:04d}-0000-4000-8000-000000000000"
            folder.mkdir(parents=True)
            if session % 4:
                (folder / "tool-results").mkdir()
                (folder / "tool-results/toolu_1.txt").write_text("x", encoding="utf-8")
                if session == 1:
                    answer_file(world, thread(), folder=folder / "tool-results")
                aged(folder / "tool-results", 20)
    view = access.AccountView("acme", access.load_lock(world.vault), world.vault)
    problems: list[BaseException] = []
    with monkeypatch.context() as patient:
        patient.setattr(threads, "_LOOK_SECONDS", 600)
        threads.look_through_saved(view, problems.append)
    threads.look_through_saved(view, problems.append)
    assert len(listed(world)) == 100 and not problems
    times = []
    for _ in range(3):
        begun = time.monotonic()
        said = threads.look_through_saved(view, problems.append)
        times.append(time.monotonic() - begun)
    assert said == [] and not problems
    within(min(times), 0.05)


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
