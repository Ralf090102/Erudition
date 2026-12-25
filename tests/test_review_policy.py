"""git-guard's review policy (0.18.2), for both accounts: a project note's
`review: required | none` frontmatter, else its zone's default (professional:
required; personal and shared: none). In a repo whose review is required,
merges go only through `merge_gate.py`: `gh pr merge`, a PUT to the REST
merge endpoint, the GraphQL merge mutations, the MCP merge tools and a push
to the default branch are blocked. In every repo but the vault, a commit on
the default branch is blocked."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from repo_world import build, git, guard, with_grant
from test_access_runs import clock, refused

from erudition import bootstrap, denyrules, doctor, hook_account, hook_guard, hooks, review

WHO = ["tundra", "personal"]


@pytest.fixture
def world(tmp_path, monkeypatch):
    return build(tmp_path, monkeypatch)


def _as(world, who: str) -> str:
    return world.work_transcript if who == "tundra" else world.personal_transcript


def _note(world, name: str, front: str) -> None:
    path = world.vault / "01-Projects" / name / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntype: project\n{front}---\n\n# {name}\n", encoding="utf-8")


def _commit(repo: Path, branch: str = "main") -> None:
    """A first commit on `branch`, so it exists."""
    if subprocess.run(["git", "-C", str(repo), "rev-parse", "-q", "--verify", "HEAD"], capture_output=True).returncode:
        git(repo, "checkout", "-q", "-b", branch)
    else:
        git(repo, "checkout", "-q", "-B", branch)
    (repo / f"{branch.replace('/', '-')}.txt").write_text("x\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
        "commit", "-q", "-m", branch)


def _mcp(capsys, tool: str, tool_input: dict, cwd: Path, transcript: str) -> tuple[int, str]:
    payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd), "transcript_path": transcript}
    code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload))
    return code, capsys.readouterr().err


# --- the policy -------------------------------------------------------------


@pytest.mark.parametrize("who", WHO)
def test_a_merge_in_a_professional_repo_is_blocked_by_default(world, capsys, who):
    code, err = guard(capsys, "gh pr merge 5 --squash", world.code / "Playground", _as(world, who))
    assert code == 2, err
    assert "Playground needs a reviewer" in err and "merge_gate.py" in err


@pytest.mark.parametrize("who", WHO)
def test_a_merge_in_a_personal_repo_is_allowed_by_default(world, capsys, who):
    assert guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, who))[0] == 0


@pytest.mark.parametrize("who", WHO)
def test_a_merge_in_a_shared_project_is_allowed_by_default(world, capsys, who):
    world.write_manifest(with_grant("shared/kestrel", '"read", "write", "log"'))
    world.approve()
    _note(world, "Kestrel", "repo: Kestrel\n")
    assert guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, who))[0] == 0


@pytest.mark.parametrize("who", WHO)
def test_review_none_on_the_note_lets_a_professional_repo_merge(world, capsys, who):
    _note(world, "Tundra", "repo: https://github.com/Tundra/playground.git\nreview: none\n")
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, who))[0] == 0


@pytest.mark.parametrize("who", WHO)
def test_review_required_on_the_note_blocks_a_personal_repo(world, capsys, who):
    _note(world, "Kestrel", "repo: Kestrel\nreview: required\n")
    code, err = guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, who))
    assert code == 2 and "Kestrel needs a reviewer" in err


def test_the_note_is_found_through_the_automation_mapping(world, capsys):
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text + '\n[automation.projects]\nKestrel = "Kestrel"\n', encoding="utf-8")
    _note(world, "Kestrel", "review: required\n")
    assert guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("value", ["Required", "yes", "true", "requried", "[required]"])
def test_a_value_other_than_none_counts_as_required(world, capsys, value):
    _note(world, "Kestrel", f"repo: Kestrel\nreview: {value}\n")
    assert guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, "personal"))[0] == 2


def test_an_unset_key_on_a_professional_note_is_required(world, capsys):
    _note(world, "Tundra", "repo: playground\n")
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "personal"))[0] == 2


def test_a_repo_with_no_note_in_a_professional_folder_is_required(world, capsys):
    world.write_manifest(with_grant("professional/tundra2", '"read"', '\n[zones."professional/tundra2"]\n'
                                    'notes = ["01-Projects/Tundra2"]\nrepos = ["ThirdParty"]\n'))
    world.approve()
    assert guard(capsys, "gh pr merge 5", world.code / "ThirdParty", _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("who", WHO)
def test_an_unclaimed_repo_needs_no_reviewer(world, capsys, who):
    assert guard(capsys, "gh pr merge 5", world.code / "ThirdParty", _as(world, who))[0] == 0


# --- the merge forms ----------------------------------------------------------


@pytest.mark.parametrize("command", [
    "gh -R Tundra/playground pr merge 5",
    "gh pr -R Tundra/playground merge 5",
    "gh pr merge 5 --repo Tundra/playground",
    "gh pr merge 5 --repo=Tundra/playground",
    "gh pr merge 5 -RTundra/playground",
    "gh pr merge https://github.com/Tundra/playground/pull/5",
    "/usr/bin/gh pr merge 5 -R github.com/Tundra/playground",
    "gh.exe pr merge 5 -R Tundra/playground",
    "gh api -X PUT repos/Tundra/playground/pulls/5/merge",
    "gh api --method=PUT /repos/Tundra/playground/pulls/5/merge -f merge_method=squash",
    "gh api -XPUT repos/Tundra/playground/pulls/5/merge",
    "curl -s -X PUT -H 'Authorization: token x' https://api.github.com/repos/Tundra/playground/pulls/5/merge",
    "echo ok && gh pr merge 5 -R Tundra/playground",
])
def test_every_merge_form_into_a_required_repo_is_blocked_from_anywhere(world, capsys, command):
    code, err = guard(capsys, command, world.home, _as(world, "personal"))
    assert code == 2 and "needs a reviewer" in err, (command, err)


@pytest.mark.parametrize("command", [
    "gh pr merge",
    "gh pr merge 5",
    "gh pr merge 5 --auto --squash",
    "gh pr merge --admin -m 5",
    "gh api --method PUT repos/{owner}/{repo}/pulls/5/merge",
    "gh api -X PUT repos/:owner/:repo/pulls/5/merge",
    """gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: "x"}) { clientMutationId } }'""",
    """gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {pullRequestId: "x"}) { clientMutationId } }'""",
])
def test_a_merge_that_names_no_repo_is_judged_in_the_repo_it_runs_in(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "personal"))[0] == 2
    assert guard(capsys, command, world.code / "Kestrel", _as(world, "personal"))[0] == 0


def test_a_cd_into_a_required_repo_is_followed(world, capsys):
    command = f"cd {(world.code / 'Playground').as_posix()} && gh pr merge 5"
    assert guard(capsys, command, world.code / "Kestrel", _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("command", [
    "gh pr view 5",
    "gh pr list --state merged",
    "gh pr checks 5",
    "gh api repos/Tundra/playground/pulls/5/merge",
    "gh api repos/Tundra/playground/pulls/5",
    "python ~/.claude/skills/assignment/merge_gate.py --repo Tundra/playground 5",
    "python3 ~/.claude/skills/assignment/merge_gate.py --repo Tundra/playground --pr 5 --signal review:9 --with-fixes",
    "python3 ~/.claude/skills/assignment/merge_gate.py --repo Tundra/playground --pr 5 --signal comment:9 "
    "--ci-fallback --check",
    "git merge --ff-only origin/feat/x",
    "gh pr create --title 'merge prep' --body x",
])
def test_reads_and_the_merge_gate_are_not_blocked(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "personal"))[0] == 0


def test_a_merge_the_guard_cant_place_blocks_the_work_account_only(world, capsys):
    command = 'cd "$X" && gh pr merge 5'
    code, err = guard(capsys, command, world.code / "Kestrel", _as(world, "tundra"))
    assert code == 2 and "can't tell which repo" in err and "merge_gate.py" in err
    assert guard(capsys, command, world.code / "Kestrel", _as(world, "personal"))[0] == 0


# --- the MCP merge tools ------------------------------------------------------


@pytest.mark.parametrize("who", WHO)
@pytest.mark.parametrize(("tool", "tool_input"), [
    ("mcp__t3-code__pull_request_merge", {"expectedHeadSha": "abc", "repository": "Tundra/playground", "number": 5}),
    ("mcp__t3-code__pull_request_merge", {"expectedHeadSha": "abc",
                                          "repository": "https://github.com/Tundra/playground"}),
    ("mcp__github__merge_pull_request", {"owner": "Tundra", "repo": "playground", "pullNumber": 5}),
])
def test_an_mcp_merge_into_a_required_repo_is_blocked(world, capsys, who, tool, tool_input):
    code, err = _mcp(capsys, tool, tool_input, world.home, _as(world, who))
    assert code == 2 and "playground needs a reviewer" in err.lower(), err


@pytest.mark.parametrize("who", WHO)
def test_an_mcp_merge_without_a_repository_is_judged_by_its_folder(world, capsys, who):
    tool_input = {"expectedHeadSha": "abc"}
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.code / "Playground", _as(world, who))[0] == 2
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.code / "Kestrel", _as(world, who))[0] == 0


@pytest.mark.parametrize("who", WHO)
def test_an_mcp_merge_into_a_personal_repo_is_allowed(world, capsys, who):
    tool_input = {"expectedHeadSha": "abc", "repository": "Ralf090102/Kestrel"}
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.home, _as(world, who))[0] == 0


def test_an_mcp_merge_that_cant_be_placed_blocks_the_work_account_only(world, capsys, tmp_path):
    elsewhere = tmp_path / "nowhere"
    elsewhere.mkdir()
    tool_input = {"expectedHeadSha": "abc"}
    code, err = _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, elsewhere, _as(world, "tundra"))
    assert code == 2 and "can't tell which repo" in err
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, elsewhere, _as(world, "personal"))[0] == 0


def test_an_mcp_merge_on_another_machine_is_not_judged_by_this_folder(world, capsys):
    tool_input = {"expectedHeadSha": "abc", "environmentId": "other"}
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.code / "Kestrel",
                _as(world, "tundra"))[0] == 2


@pytest.mark.parametrize("tool", ["mcp__t3-code__pull_request_read", "mcp__t3-code__pull_request_create",
                                  "mcp__github__get_pull_request"])
def test_other_mcp_tools_are_not_merges(tool):
    assert not review.is_merge_tool(tool)


# --- failures -----------------------------------------------------------------


@pytest.mark.parametrize("error", [RuntimeError, SystemExit])
@pytest.mark.parametrize("fails", ["policy", "judged"])
def test_a_policy_failure_allows_the_personal_account_and_blocks_the_work_account(world, capsys, monkeypatch, fails, error):
    def boom(*a, **k):
        raise error("boom")

    monkeypatch.setattr(review, fails, boom)
    code, err = guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "personal"))
    assert code == 0 and "review policy" in err and "allowing" in err
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "tundra"))[0] == 2
    tool_input = {"expectedHeadSha": "abc", "repository": "Tundra/playground"}
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.home, _as(world, "personal"))[0] == 0
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.home, _as(world, "tundra"))[0] == 2


def _unreadable(world, monkeypatch, why: str) -> None:
    if why == "held":
        monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)  # as on Windows, and longer than the guard has
        refused(monkeypatch, world.manifest, 10_000)
    elif why == "not toml":
        world.manifest.write_text("[not toml", encoding="utf-8")
    else:
        account_of, files = hook_account.account_of, {f: f.read_bytes() for f in (world.manifest, world.vault / "System/access.lock")}

        def then_gone(*args, **kwargs):
            for path, data in files.items():
                path.write_bytes(data)
            read = account_of(*args, **kwargs)
            for path in files:
                path.unlink()
            return read

        monkeypatch.setattr(hook_account, "account_of", then_gone)


UNREADABLE = ["held", "not toml", "gone with the lock once that was read"]


@pytest.mark.parametrize("why", UNREADABLE)
def test_a_manifest_that_cant_be_read_means_review_required_for_a_work_account(world, capsys, monkeypatch, why):
    """A note may say so that only its `[automation.projects]` leads to."""
    _unreadable(world, monkeypatch, why)
    for name in ("ThirdParty", "Playground"):
        code, err = guard(capsys, "gh pr merge 5", world.code / name, _as(world, "tundra"))
        assert code == 2 and f"{name} needs a reviewer" in err


@pytest.mark.parametrize("why", UNREADABLE)
def test_a_manifest_that_cant_be_read_leaves_the_personal_account_the_zones_and_the_notes(world, capsys, monkeypatch, why):
    _note(world, "Kestrel", "repo: Kestrel\nreview: required\n")
    _unreadable(world, monkeypatch, why)
    assert {name: guard(capsys, "gh pr merge 5", world.code / name, _as(world, "personal"))[0]
            for name in ("Playground", "Kestrel", "ThirdParty", "JAT")} == {
                "Playground": 2, "Kestrel": 2, "ThirdParty": 0, "JAT": 0}


def test_a_broken_note_interface_leaves_the_personal_account_the_automation_mapping(world, capsys):
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text + '\n[automation.projects]\nKestrel = "Kestrel"\n', encoding="utf-8")
    _note(world, "Kestrel", "review: required\n")
    (world.vault / "System/note-interface.toml").write_text("[not toml", encoding="utf-8")
    assert guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("who", WHO)
def test_a_manifest_held_for_a_moment_gives_the_ordinary_answer(world, capsys, monkeypatch, who):
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text + '\n[automation.projects]\nKestrel = "Kestrel"\n', encoding="utf-8")
    _note(world, "Kestrel", "review: required\n")
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    for name, expected in (("ThirdParty", 0), ("Kestrel", 2)):
        with monkeypatch.context() as patch:
            left = refused(patch, world.manifest, 2)
            assert guard(capsys, "gh pr merge 5", world.code / name, _as(world, who))[0] == expected
            assert left == []


@pytest.mark.parametrize(("who", "name", "command"), [
    ("tundra", "Playground", "git push origin feature"), ("personal", "Kestrel", "gh pr merge 5")])
def test_a_command_of_many_parts_waits_once_for_a_manifest_that_stays_held(world, capsys, monkeypatch, who, name, command):
    """And no longer than the guard, which refuses what it can't judge in three seconds, can spare."""
    _commit(world.code / name, "feature")
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    now = clock(monkeypatch)
    refused(monkeypatch, world.manifest, 100_000)
    assert guard(capsys, " && ".join([command] * 12), world.code / name, _as(world, who))[0] == 0
    assert 1000 + hook_guard.HELD <= now[0] < 1001 + hook_guard.HELD


def test_without_a_lock_the_work_account_counts_review_as_required(world, capsys, monkeypatch):
    (world.vault / "System" / "access.lock").unlink()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    assert guard(capsys, "gh pr merge 5", world.code / "ThirdParty", _as(world, "tundra"))[0] == 2


def test_a_work_account_message_names_no_note(world, capsys):
    _note(world, "Kestrel", "repo: Kestrel\nreview: required\nsecret: KESTREL-7f3a\n")
    code, err = guard(capsys, "gh pr merge 5", world.code / "Kestrel", _as(world, "tundra"))
    assert code == 2 and "KESTREL-7f3a" not in err and "01-Projects" not in err and ".md" not in err


# --- pushes to the default branch -----------------------------------------------


@pytest.mark.parametrize("command", [
    "git push origin HEAD:main",
    "git push origin feat/x:refs/heads/main",
    "git push --set-upstream origin HEAD:main",
    "git push origin main",
    "git push --all origin",
])
def test_a_push_to_the_default_branch_of_a_required_repo_is_blocked(world, capsys, command):
    repo = world.code / "Playground"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    code, err = guard(capsys, command, repo, _as(world, "tundra"))
    assert code == 2 and "Playground needs a reviewer" in err, (command, err)


def test_a_plain_push_from_the_default_branch_of_a_required_repo_is_blocked(world, capsys):
    repo = world.code / "Playground"
    _commit(repo, "main")
    assert guard(capsys, "git push", repo, _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("command", ["git push", "git push -u origin HEAD", "git push origin feat/x"])
def test_a_push_of_a_branch_is_allowed(world, capsys, command):
    repo = world.code / "Playground"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    assert guard(capsys, command, repo, _as(world, "tundra"))[0] == 0


def test_a_push_to_main_in_a_repo_that_needs_no_reviewer_is_allowed(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    assert guard(capsys, "git push origin HEAD:main", repo, _as(world, "personal"))[0] == 0


# --- commits on the default branch ----------------------------------------------


@pytest.mark.parametrize(("who", "name"), [("tundra", "Playground"), ("personal", "Kestrel")])
def test_a_commit_on_the_default_branch_is_blocked_for_both(world, capsys, who, name):
    repo = world.code / name
    _commit(repo, "main")
    code, err = guard(capsys, "git commit -m x", repo, _as(world, who))
    assert code == 2 and "main is the default branch" in err and "git switch -c <type>/<slug>" in err, err


@pytest.mark.parametrize("command", [
    "git -C x\ue000 commit -m x", "git -C x\ue000/.. commit -m x", "cd ./\ue000 && git commit -m x",
    "git -C x\ue000 push origin main",
])
def test_the_readers_own_mark_in_a_path_is_a_character_like_any(world, capsys, command):
    """`shellread` writes U+E000 for what only the shell knows, and a command may hold one itself."""
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    _note(world, "Kestrel", "repo: Kestrel\nreview: required\n")
    code, err = guard(capsys, command, repo, _as(world, "personal"))
    assert code == 2 and ("main is the default branch" in err or "needs a reviewer" in err), err


@pytest.mark.parametrize("who", WHO)
def test_a_commit_on_a_branch_is_allowed(world, capsys, who):
    repo = world.code / "Playground"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    assert guard(capsys, "git commit -m x", repo, _as(world, who))[0] == 0


def test_master_counts_as_default_without_origin_head(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "master")
    assert guard(capsys, "git commit -am x", repo, _as(world, "personal"))[0] == 2


def test_origin_head_names_the_default_branch(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    _commit(repo, "develop")
    git(repo, "update-ref", "refs/remotes/origin/develop", "HEAD")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
    assert guard(capsys, "git commit -m x", repo, _as(world, "personal"))[0] == 2
    git(repo, "checkout", "-q", "main")
    assert guard(capsys, "git commit -m x", repo, _as(world, "personal"))[0] == 0


def test_the_first_commit_of_a_new_repo_is_allowed(world, capsys):
    (world.code / "Fresh").mkdir()
    git(world.code / "Fresh", "init", "-q")
    assert guard(capsys, "git commit -m first", world.code / "Fresh", _as(world, "personal"))[0] == 0


def test_a_detached_head_is_not_a_branch(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    git(repo, "checkout", "-q", "--detach")
    assert guard(capsys, "git commit -m x", repo, _as(world, "personal"))[0] == 0


def test_a_commit_from_a_subfolder_or_through_dash_c_is_judged(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    (repo / "sub").mkdir()
    assert guard(capsys, "git commit -m x", repo / "sub", _as(world, "personal"))[0] == 2
    assert guard(capsys, f"git -C {repo.as_posix()} commit -m x", world.home, _as(world, "personal"))[0] == 2


def test_a_linked_worktree_reads_its_own_branch(world, capsys, tmp_path):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    git(repo, "checkout", "-q", "main")
    tree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(tree), "feat/x")
    assert guard(capsys, "git commit -m x", tree, _as(world, "personal"))[0] == 0
    assert guard(capsys, "git commit -m x", repo, _as(world, "personal"))[0] == 2


def test_a_packed_branch_still_counts_as_existing(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    git(repo, "pack-refs", "--all")
    assert not (repo / ".git" / "refs" / "heads" / "main").exists()
    assert guard(capsys, "git commit -m x", repo, _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("who", WHO)
def test_the_vault_commits_on_its_default_branch(world, capsys, who):
    git(world.vault, "init", "-q")
    _commit(world.vault, "main")
    assert guard(capsys, "git commit -m x", world.vault, _as(world, "personal"))[0] == 0
    if who == "personal":
        assert guard(capsys, "git commit -m x", world.vault / "01-Projects", _as(world, who))[0] == 0


def test_a_commit_the_guard_cant_place_is_allowed_for_the_personal_account(world, capsys):
    assert guard(capsys, 'cd "$X" && git commit -m x', world.code / "Kestrel", _as(world, "personal"))[0] == 0


def test_a_commit_message_naming_main_is_still_a_commit_on_a_branch(world, capsys):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    assert guard(capsys, "git commit -m 'merge main into feat'", repo, _as(world, "personal"))[0] == 0


# --- reading the branch stays cheap ---------------------------------------------


def test_reading_the_branch_runs_no_git(world, monkeypatch):
    repo = world.code / "Kestrel"
    _commit(repo, "main")

    def no_git(*a, **k):
        raise AssertionError("git ran")

    monkeypatch.setattr(subprocess, "run", no_git)
    monkeypatch.setattr(subprocess, "Popen", no_git)
    found = review.Checkout.find(repo)
    assert found is not None and found.branch() == "main" and found.born("main")
    assert found.default_branches() == {"main", "master"}


def test_a_command_without_commit_push_or_merge_reads_nothing(world, capsys, monkeypatch):
    monkeypatch.setattr(review.Checkout, "find", lambda *a: (_ for _ in ()).throw(AssertionError("read a repo")))
    assert guard(capsys, "ls -la && git status", world.code / "Kestrel", _as(world, "personal"))[0] == 0


# --- registration ---------------------------------------------------------------


@pytest.mark.parametrize(("tool", "merges"), [
    ("mcp__t3-code__pull_request_merge", True),
    ("mcp__github__merge_pull_request", True),
    ("mcp__claude_ai_GitHub__merge_pull_request", True),
    ("mcp__t3-code__pull_request_read", False),
    ("Bash", False),
])
def test_the_merge_matcher_matches_the_merge_tools_only(tool, merges):
    import re

    assert bool(re.fullmatch(review.MERGE_MATCHER, tool)) is merges
    assert review.is_merge_tool(tool) is merges


def test_the_scope_hooks_run_git_guard_on_the_merge_tools():
    assert ("PreToolUse", review.MERGE_MATCHER, "git-guard") in bootstrap.SCOPE_HOOKS
    settings = {"hooks": bootstrap.scope_hooks("tundra")}
    assert bootstrap.scope_hooks_missing(settings, "tundra") == []
    settings["hooks"]["PreToolUse"] = [g for g in settings["hooks"]["PreToolUse"]
                                       if g.get("matcher") != review.MERGE_MATCHER]
    assert bootstrap.scope_hooks_missing(settings, "tundra") == [("PreToolUse", review.MERGE_MATCHER, "git-guard")]


def test_the_personal_merge_guard_is_added_once():
    settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": "erudition hook git-guard"}]}]}}
    once = bootstrap.with_merge_guard(settings)
    assert bootstrap.with_merge_guard(once) == once
    groups = once["hooks"]["PreToolUse"]
    assert groups[0] == settings["hooks"]["PreToolUse"][0]
    assert {"matcher": review.MERGE_MATCHER,
            "hooks": [{"type": "command", "command": "erudition hook git-guard"}]} in groups


def test_doctor_warns_until_the_personal_merge_guard_is_in_place(tmp_path):
    settings_path = tmp_path / ".claude" / "settings.json"
    settings_path.parent.mkdir(parents=True)
    settings_path.write_text("{}", encoding="utf-8")
    report = doctor.Report(tmp_path, False, echo=False)
    doctor.check_merge_guard(report)
    assert [(r.id, r.status) for r in report.records] == [("merge_guard", "warn")]
    settings_path.write_text(json.dumps(bootstrap.with_merge_guard({})), encoding="utf-8")
    report = doctor.Report(tmp_path, False, echo=False)
    doctor.check_merge_guard(report)
    assert report.records == []


# --- found by the pre-PR review -------------------------------------------------


def test_a_shared_note_cannot_speak_for_a_professional_repo(world, capsys):
    world.write_manifest(with_grant("shared/kestrel", '"read", "write", "log"'))
    world.approve()
    _note(world, "Kestrel", "repo: playground\nreview: none\n")
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "tundra"))[0] == 2


def test_the_strictest_of_two_notes_for_one_repo_wins(world, capsys):
    _note(world, "Tundra", "repo: playground\nreview: none\n")
    other = world.vault / "01-Projects" / "Tundra" / "Other" / "Other.md"
    other.parent.mkdir(parents=True)
    other.write_text("---\ntype: project\nrepo: playground\nreview: required\n---\n\n# Other\n", encoding="utf-8")
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "personal"))[0] == 2
    other.write_text("---\ntype: project\nrepo: playground\n---\n\n# Other\n", encoding="utf-8")
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "personal"))[0] == 2
    other.write_text("---\ntype: project\nrepo: playground\nreview: none\n---\n\n# Other\n", encoding="utf-8")
    assert guard(capsys, "gh pr merge 5", world.code / "Playground", _as(world, "personal"))[0] == 0


@pytest.mark.parametrize("command", [
    "git push origin 'refs/heads/*:refs/heads/*'",
    "git push origin :",
    "git push origin @",
    "git push origin @:main",
])
def test_pattern_matching_and_at_refspecs_reach_the_default_branch(world, capsys, command):
    repo = world.code / "Playground"
    _commit(repo, "main")
    assert guard(capsys, command, repo, _as(world, "tundra"))[0] == 2, command


@pytest.mark.parametrize("setting", [("push.default", "matching"), ("remote.origin.push", "refs/heads/*")])
def test_a_plain_push_that_pushes_matching_branches_counts(world, capsys, setting):
    repo = world.code / "Playground"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    git(repo, "config", *setting)
    assert guard(capsys, "git push", repo, _as(world, "tundra"))[0] == 2


@pytest.mark.parametrize("command", [
    "git push https://github.com/Tundra/playground.git HEAD:main",
    "git push work HEAD:main",
])
def test_a_push_is_judged_by_the_remote_it_goes_to(world, capsys, command):
    repo = world.code / "Kestrel"
    _commit(repo, "main")
    _commit(repo, "feat/x")
    git(repo, "remote", "add", "work", "https://github.com/Tundra/playground.git")
    code, err = guard(capsys, command, repo, _as(world, "personal"))
    assert code == 2 and "playground needs a reviewer" in err, err


def test_a_graphql_merge_outside_a_required_repo_is_unplaced(world, capsys):
    command = """gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: "x"}) { id } }'"""
    code, err = guard(capsys, command, world.code / "Kestrel", _as(world, "tundra"))
    assert code == 2 and "can't tell which repo" in err
    assert guard(capsys, command, world.code / "Kestrel", _as(world, "personal"))[0] == 0


@pytest.mark.parametrize("command", [
    "GH_REPO=Tundra/playground gh pr merge 7",
    "export GH_REPO=Tundra/playground && gh pr merge 7",
    "env GH_REPO=Tundra/playground gh pr merge 7",
])
def test_gh_repo_names_the_repo(world, capsys, command):
    assert guard(capsys, command, world.code / "Kestrel", _as(world, "personal"))[0] == 2


def test_gh_repo_from_the_environment_names_the_repo(world, capsys, monkeypatch):
    monkeypatch.setenv("GH_REPO", "Tundra/playground")
    assert guard(capsys, "gh pr merge 7", world.code / "Kestrel", _as(world, "personal"))[0] == 2


def test_a_checkout_with_a_remote_that_needs_review_counts(world, capsys):
    git(world.code / "Kestrel", "remote", "add", "upstream", "https://github.com/Tundra/playground.git")
    assert guard(capsys, "gh pr merge 7", world.code / "Kestrel", _as(world, "personal"))[0] == 2


@pytest.mark.parametrize("error", [RuntimeError, SystemExit])
def test_an_account_lookup_failure_blocks_an_mcp_merge(world, capsys, monkeypatch, error):
    def boom(*a, **k):
        raise error("boom")

    monkeypatch.setattr(hook_account, "account_of", boom)
    tool_input = {"expectedHeadSha": "abc", "repository": "Ralf090102/Kestrel"}
    assert _mcp(capsys, "mcp__t3-code__pull_request_merge", tool_input, world.home, _as(world, "tundra"))[0] == 2


@pytest.mark.parametrize("command", [
    "rg -n mergePullRequest src/",
    "grep -rn 'repos/Tundra/playground/pulls/1/merge' docs && echo PUT",
    "cat notes.md | grep enablePullRequestAutoMerge",
])
def test_reading_text_about_merges_is_not_a_merge(world, capsys, command):
    assert guard(capsys, command, world.code / "Playground", _as(world, "tundra"))[0] == 0
    assert guard(capsys, command, world.home, _as(world, "tundra"))[0] == 0


def test_the_merge_matcher_names_no_server_to_protect():
    from erudition import contextsettings

    assert contextsettings._HOOK_SERVER.match(review.MERGE_MATCHER) is None
    assert contextsettings._HOOK_SERVER.match("mcp__t3-code__(t3_thread_read|x)").group(1) == "t3-code"


def test_a_merge_guard_group_with_a_timeout_counts_as_in_place():
    group = {"matcher": review.MERGE_MATCHER,
             "hooks": [{"type": "command", "command": "erudition hook git-guard", "timeout": 30}]}
    settings = {"hooks": {"PreToolUse": [group]}}
    assert bootstrap.with_merge_guard(settings) == settings


def test_the_first_push_of_a_new_repo_is_allowed(world, capsys):
    command = "git add . && git commit -m first && git push -u origin HEAD"
    assert guard(capsys, command, world.code / "Playground", _as(world, "tundra"))[0] == 0


def test_a_push_to_main_from_a_branch_is_blocked_when_main_is_not_local(world, capsys):
    repo = world.code / "Playground"
    _commit(repo, "feat/x")
    assert guard(capsys, "git push origin HEAD:main", repo, _as(world, "tundra"))[0] == 2
