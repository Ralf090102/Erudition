"""scripts/release_check.py `pr`: the version rules, against a temp git repo with a local bare origin.

The PyPI lookup is an injected opener; nothing here reaches the real PyPI. A real `wheel` needs network
and `build`, so it runs in the release-check job; here only its error reporting runs, with every
subprocess faked."""

import importlib.util
import json
import subprocess
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "release_check.py"

GIT_ENV_ARGS = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]


def _load():
    spec = importlib.util.spec_from_file_location("release_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rc():
    return _load()


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *GIT_ENV_ARGS, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=60, check=True
    )
    return result.stdout.strip()


def write_version(repo: Path, version: str) -> None:
    package = repo / "erudition"
    package.mkdir(exist_ok=True)
    (package / "__init__.py").write_text(f'"""x"""\n\n__version__ = "{version}"\n', encoding="utf-8")


class Stub:
    """A PyPI opener that records its requests and plays one outcome per call (the last repeats)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes) or [404]
        self.urls: list[str] = []

    def __call__(self, url, timeout):
        self.urls.append(url)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        if outcome == 200:
            return _Response(200)
        raise urllib.error.HTTPError(url, outcome, "stub", {}, None)


class _Response:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A work tree with a local bare origin; `repo.start(version)` commits the base."""
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    work.mkdir()
    git(tmp_path, "init", "--bare", "-q", str(origin))
    git(work, "init", "-q", "-b", "main")
    git(work, "remote", "add", "origin", str(origin))
    monkeypatch.chdir(work)

    class Repo:
        path = work
        origin_path = origin
        base = ""

        @staticmethod
        def start(version: str) -> None:
            write_version(work, version)
            git(work, "add", "-A")
            git(work, "commit", "-q", "-m", "base")
            Repo.base = git(work, "rev-parse", "HEAD")

        @staticmethod
        def head(version: str) -> None:
            write_version(work, version)
            git(work, "add", "-A")
            git(work, "commit", "-q", "-m", "head")

        @staticmethod
        def touch(name: str) -> str:
            """An ordinary commit that leaves `__version__` alone; returns its sha."""
            (work / name).write_text(name, encoding="utf-8")
            git(work, "add", "-A")
            git(work, "commit", "-q", "-m", name)
            return git(work, "rev-parse", "HEAD")

        @staticmethod
        def tag(name: str, annotated: bool = False) -> None:
            if annotated:
                git(work, "tag", "-a", name, "-m", name)
            else:
                git(work, "tag", name)
            git(work, "push", "-q", "origin", name)

    return Repo


def run_pr(rc, repo, head_ref, stub=None, capsys=None):
    code = rc.main(["pr", "--base", repo.base, "--head-ref", head_ref], opener=stub or Stub())
    lines = capsys.readouterr().out.strip().splitlines()
    return code, lines


def test_ordinary_pr_with_unchanged_version_is_ok_and_makes_no_network_call(rc, repo, capsys):
    repo.start("0.8.0")
    stub = Stub()
    code, lines = run_pr(rc, repo, "feat/x", stub, capsys)
    assert code == 0
    assert lines[-1] == "release-check: ok (version unchanged at 0.8.0)"
    assert stub.urls == []


def test_rule_2_version_change_outside_release_branch(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.9.0")
    code, lines = run_pr(rc, repo, "feat/x", capsys=capsys)
    assert code == 1
    assert lines[-1] == "release-check: __version__ changed (0.8.0 → 0.9.0) outside a release/<version> branch"


def test_rule_3_release_branch_must_change_version(rc, repo, capsys):
    repo.start("0.9.0")
    code, lines = run_pr(rc, repo, "release/0.9.0", capsys=capsys)
    assert code == 1
    assert lines[-1] == "release-check: a release/* branch must change __version__ (still 0.9.0)"


def test_rule_4_branch_name_must_match_version(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.9.0")
    code, lines = run_pr(rc, repo, "release/0.9.1", capsys=capsys)
    assert code == 1
    assert lines[-1] == "release-check: branch release/0.9.1 sets __version__ to 0.9.0"


def test_rule_5_version_must_go_up(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.7.0")
    code, lines = run_pr(rc, repo, "release/0.7.0", capsys=capsys)
    assert code == 1
    assert lines[-1] == "release-check: __version__ goes from 0.8.0 to 0.7.0; it must go up"


def test_rule_5_compares_integer_tuples_not_strings(rc, repo, capsys):
    repo.start("0.9.0")
    repo.head("0.10.0")
    code, lines = run_pr(rc, repo, "release/0.10.0", capsys=capsys)
    assert code == 0
    assert lines[-1] == "release-check: ok (new release 0.9.0 → 0.10.0)"


def test_rule_6_existing_tag_in_origin(rc, repo, capsys):
    repo.start("0.8.0")
    repo.tag("v0.9.0")
    repo.head("0.9.0")
    code, lines = run_pr(rc, repo, "release/0.9.0", capsys=capsys)
    assert code == 1
    assert lines[-1] == "release-check: tag v0.9.0 already exists"


def test_rule_7_version_already_on_pypi(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.9.0")
    stub = Stub(200)
    code, lines = run_pr(rc, repo, "release/0.9.0", stub, capsys)
    assert code == 1
    assert lines[-1] == "release-check: erudition-mcp 0.9.0 is already on PyPI"
    assert stub.urls == ["https://pypi.org/pypi/erudition-mcp/0.9.0/json"]


@pytest.mark.parametrize(
    "outcome, reason",
    [(503, "HTTP 503"), (TimeoutError("timed out"), "timed out"), (urllib.error.URLError("dns down"), "dns down")],
)
def test_rule_7_unreachable_pypi_fails_closed(rc, repo, capsys, outcome, reason):
    repo.start("0.8.0")
    repo.head("0.9.0")
    code, lines = run_pr(rc, repo, "release/0.9.0", Stub(outcome), capsys)
    assert code == 1
    assert lines[-1] == f"release-check: PyPI unreachable ({reason}); rerun the job"


def test_rule_1_version_must_be_x_y_z(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.9.0rc1")
    code, lines = run_pr(rc, repo, "release/0.9.0rc1", capsys=capsys)
    assert code == 1
    assert lines[-1] == 'release-check: __version__ "0.9.0rc1" is not X.Y.Z'


def test_rule_1_also_checks_an_unchanged_bad_version(rc, repo, capsys):
    repo.start("0.9.0rc1")
    code, lines = run_pr(rc, repo, "feat/x", capsys=capsys)
    assert code == 1
    assert lines[-1] == 'release-check: __version__ "0.9.0rc1" is not X.Y.Z'


def test_rule_1_also_checks_the_base_when_changed(rc, repo, capsys):
    repo.start("0.9.0rc1")
    repo.head("0.9.0")
    code, lines = run_pr(rc, repo, "release/0.9.0", capsys=capsys)
    assert code == 1
    assert lines[-1] == 'release-check: __version__ "0.9.0rc1" is not X.Y.Z'


def test_new_release_passes_with_no_tag_and_pypi_404(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.9.0")
    stub = Stub(404)
    code, lines = run_pr(rc, repo, "release/0.9.0", stub, capsys)
    assert code == 0
    assert lines[-1] == "release-check: ok (new release 0.8.0 → 0.9.0)"
    assert len(stub.urls) == 1


def test_each_rule_checked_prints_a_line(rc, repo, capsys):
    repo.start("0.8.0")
    repo.head("0.9.0")
    _, lines = run_pr(rc, repo, "release/0.9.0", capsys=capsys)
    assert len(lines) == 6  # rules 1, 4, 5, 6, 7 and the summary
    assert all(line.startswith("release-check: ") for line in lines)


def test_read_version(rc):
    assert rc.read_version('"""d"""\n\n__version__ = "0.8.0"\n') == "0.8.0"
    assert rc.read_version("nothing here") is None


def test_pypi_has_true_false_and_unreachable(rc):
    assert rc.pypi_has("0.9.0", Stub(200)) is True
    assert rc.pypi_has("0.9.0", Stub(404)) is False
    with pytest.raises(rc.Unreachable, match="HTTP 500"):
        rc.pypi_has("0.9.0", Stub(500))


def test_remote_tag_commit_absent_lightweight_and_annotated(rc, repo):
    repo.start("0.8.0")
    commit = git(repo.path, "rev-parse", "HEAD")
    assert rc.remote_tag_commit("v0.8.0") is None
    repo.tag("v0.8.0")
    assert rc.remote_tag_commit("v0.8.0") == commit
    repo.head("0.8.1")
    new_commit = git(repo.path, "rev-parse", "HEAD")
    repo.tag("v0.8.1", annotated=True)
    assert git(repo.path, "rev-parse", "v0.8.1") != new_commit  # the tag object, not the commit
    assert rc.remote_tag_commit("v0.8.1") == new_commit


def test_a_tag_whose_name_extends_another_is_not_a_match(rc, repo):
    repo.start("0.8.0")
    repo.tag("v0.8.0")
    assert rc.remote_tag_commit("v0.8") is None


# --- decide (ticket 02) -------------------------------------------------------------------------------

SHA = "a" * 40
OTHER = "b" * 40


def facts(rc, **over):
    base = dict(sha=SHA, version="0.9.0", tag_sha=None, on_pypi=False, pr_head=None, pr_number=None, trigger="workflow_run")
    base.update(over)
    return rc.Facts(**base)


@pytest.mark.parametrize(
    "over, action, reason",
    [
        # row 1, 2: the tag is on this commit
        (dict(tag_sha=SHA, on_pypi=True), "none", "v0.9.0 already released at this commit"),
        (dict(tag_sha=SHA, on_pypi=False), "error", "tag v0.9.0 exists but PyPI has no 0.9.0; investigate"),
        # row 3: a release merge whose version is already tagged elsewhere
        (
            dict(tag_sha=OTHER, pr_head="release/0.9.0", pr_number=12),
            "error",
            f"release PR #12 merged but v0.9.0 already exists at {OTHER}; open a new release PR",
        ),
        # row 4: another commit holds the tag and this is no release (ordinary merge, or a dispatch)
        (dict(tag_sha=OTHER, pr_head="feat/x"), "none", f"no new version (v0.9.0 at {OTHER})"),
        (dict(tag_sha=OTHER), "none", f"no new version (v0.9.0 at {OTHER})"),
        (dict(tag_sha=OTHER, trigger="dispatch"), "none", f"no new version (v0.9.0 at {OTHER})"),
        # row 5: no tag, a release merge, or a dispatch on one; PyPI having the files does not matter
        (dict(pr_head="release/0.9.0", pr_number=12), "publish", "releasing 0.9.0"),
        (dict(pr_head="release/0.9.0", pr_number=12, on_pypi=True), "publish", "releasing 0.9.0"),
        (dict(trigger="dispatch", changes_version=True), "publish", "releasing 0.9.0"),
        (dict(trigger="dispatch", changes_version=True, on_pypi=True), "publish", "releasing 0.9.0"),
        (dict(trigger="dispatch", pr_head="release/0.9.0", pr_number=12), "publish", "releasing 0.9.0"),
        # ... unless a dispatch names one whose own run on main wasn't green
        (
            dict(trigger="dispatch", changes_version=True, untested="its Tests run on main ended as failure"),
            "error",
            "dispatch sha aaaaaaa publishes nothing: its Tests run on main ended as failure",
        ),
        (dict(trigger="dispatch", tag_sha=SHA, on_pypi=True, untested="its Tests run on main ended as failure"), "none", "v0.9.0 already released at this commit"),
        # a dispatch inside a merged PR (a rebase merge's earlier commit), even one that changes the version
        (
            dict(trigger="dispatch", changes_version=True, inside_pr=(9, OTHER)),
            "error",
            "dispatch sha aaaaaaa is inside PR #9, not its merge; dispatch on bbbbbbb",
        ),
        # a dispatch on a commit that is no release merge
        (
            dict(trigger="dispatch"),
            "error",
            "dispatch sha aaaaaaa is not a release merge (it doesn't change __version__); dispatch on the release merge",
        ),
        (
            dict(trigger="dispatch", pr_head="feat/x", pr_number=3, on_pypi=True),
            "error",
            "dispatch sha aaaaaaa is not a release merge (it doesn't change __version__); dispatch on the release merge",
        ),
        # no tag and no release, but an earlier commit on main made this version: its own run publishes it
        (
            dict(released_from=OTHER, release_pending=True),
            "none",
            "v0.9.0 is released from bbbbbbb (its own Release run publishes it; dispatch there if that run failed)",
        ),
        (
            dict(released_from=OTHER, on_pypi=True, release_pending=True),
            "none",
            "v0.9.0 is released from bbbbbbb (its own Release run publishes it; dispatch there if that run failed)",
        ),
        # ... and that release merge's runs are over without publishing or tagging it
        (
            dict(released_from=OTHER),
            "error",
            "v0.9.0 is unpublished and its release merge bbbbbbb has no run pending: dispatch Release on bbbbbbb",
        ),
        (
            dict(released_from=OTHER, on_pypi=True),
            "error",
            "0.9.0 is on PyPI but untagged and its release merge bbbbbbb has no run pending: dispatch Release on bbbbbbb",
        ),
        # row 6, 7: no tag, no release, and no earlier commit found that made the version
        (dict(), "error", "v0.9.0 is unpublished: dispatch Release on the release merge"),
        (dict(pr_head="feat/x", pr_number=3), "error", "v0.9.0 is unpublished: dispatch Release on the release merge"),
        (dict(on_pypi=True), "error", "0.9.0 is on PyPI but untagged: dispatch Release on the release merge"),
    ],
)
def test_decide_table(rc, over, action, reason):
    decision = rc.decide(facts(rc, **over))
    assert (decision.action, decision.reason) == (action, reason)


def test_decide_sha_and_version_are_passed_through(rc):
    decision = rc.decide(facts(rc, trigger="dispatch", changes_version=True))
    assert (decision.sha, decision.version) == (SHA, "0.9.0")


def test_a_dispatch_never_hits_the_release_pr_error_row(rc):
    # dispatch counts as a release, but the "already exists" error is only for workflow_run
    assert rc.decide(facts(rc, tag_sha=OTHER, trigger="dispatch")).action == "none"


# --- dispatch sha validation ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad", ["abc1234", "A" * 40, "g" * 40, "a" * 41, "", "main", f"{'a' * 40}\n"])
def test_dispatch_sha_must_be_a_full_lowercase_hex_sha(rc, repo, bad):
    repo.start("0.8.0")
    with pytest.raises(rc.Failed, match="is not a full commit on main"):
        rc.check_dispatch_sha(bad, repo.path)


def test_dispatch_sha_must_be_an_ancestor_of_origin_main(rc, repo):
    repo.start("0.8.0")
    on_main = repo.base
    git(repo.path, "push", "-q", "origin", "main")
    git(repo.path, "fetch", "-q", "origin")
    git(repo.path, "checkout", "-q", "-b", "side")
    repo.head("0.8.1")
    off_main = git(repo.path, "rev-parse", "HEAD")
    rc.check_dispatch_sha(on_main, repo.path)
    with pytest.raises(rc.Failed, match=f"dispatch sha {off_main} is not a full commit on main"):
        rc.check_dispatch_sha(off_main, repo.path)


def test_dispatch_sha_unknown_to_the_repo_is_refused(rc, repo):
    repo.start("0.8.0")
    git(repo.path, "push", "-q", "origin", "main")
    git(repo.path, "fetch", "-q", "origin")
    with pytest.raises(rc.Failed, match="is not a full commit on main"):
        rc.check_dispatch_sha("c" * 40, repo.path)


# --- fact gathering ------------------------------------------------------------------------------------


def pull(number=7, head="release/0.9.0", base="main", merged_at="2026-12-10T00:00:00Z", merge_sha=SHA):
    return {"number": number, "head": {"ref": head}, "base": {"ref": base}, "merged_at": merged_at, "merge_commit_sha": merge_sha}


def test_pr_for_one_merged_pr(rc):
    assert rc.pr_for(json.dumps([pull()]), SHA) == ("release/0.9.0", 7)


def test_pr_for_picks_the_one_that_merged_into_main_at_this_commit(rc):
    pulls = [
        pull(number=1, head="feat/open", merged_at=None, merge_sha=None),
        pull(number=2, head="release/0.9.0"),
        pull(number=3, head="feat/other", merge_sha=OTHER),
        pull(number=4, head="feat/stacked", base="feat/x"),
    ]
    assert rc.pr_for(json.dumps(pulls), SHA) == ("release/0.9.0", 2)


def test_pr_for_two_prs_only_one_matches(rc):
    pulls = [pull(number=1, head="feat/x", merged_at=None), pull(number=2, head="release/0.9.0")]
    assert rc.pr_for(json.dumps(pulls), SHA) == ("release/0.9.0", 2)


def test_pr_for_empty_list_is_none(rc):
    assert rc.pr_for("[]", SHA) is None


def test_pr_for_unreadable_json_is_unreachable(rc):
    with pytest.raises(rc.Unreachable, match="pulls"):
        rc.pr_for("<html>", SHA)
    with pytest.raises(rc.Unreachable, match="pulls"):
        rc.pr_for('{"message": "Not Found"}', SHA)


def gather(rc, repo, trigger="workflow_run", pulls=None, stub=None, sha=None):
    return rc.gather_facts(trigger, sha or git(repo.path, "rev-parse", "HEAD"), repo.path, stub or Stub(404), pulls, runs_json())


def test_gather_no_tag_workflow_run_with_a_release_pr(rc, repo):
    repo.start("0.9.0")
    sha = repo.base
    got = gather(rc, repo, pulls=json.dumps([pull(merge_sha=sha)]), stub=Stub(404))
    assert got == rc.Facts(sha=sha, version="0.9.0", tag_sha=None, on_pypi=False, pr_head="release/0.9.0", pr_number=7, trigger="workflow_run")


def test_gather_lightweight_tag(rc, repo):
    repo.start("0.9.0")
    repo.tag("v0.9.0")
    got = gather(rc, repo, pulls="[]", stub=Stub(200))
    assert (got.tag_sha, got.on_pypi, got.pr_head) == (repo.base, True, None)


def test_gather_annotated_tag_is_peeled(rc, repo):
    repo.start("0.9.0")
    repo.tag("v0.9.0", annotated=True)
    assert git(repo.path, "rev-parse", "v0.9.0") != repo.base
    assert gather(rc, repo, pulls="[]").tag_sha == repo.base


def test_gather_dispatch_reads_the_pulls_too(rc, repo):
    repo.start("0.9.0")
    got = gather(rc, repo, trigger="dispatch", pulls=json.dumps([pull(merge_sha=repo.base)]))
    assert (got.pr_head, got.pr_number, got.trigger) == ("release/0.9.0", 7, "dispatch")


def test_gather_changes_version_compares_with_the_first_parent(rc, repo):
    repo.start("0.8.0")
    assert gather(rc, repo, trigger="dispatch", pulls="[]").changes_version is True  # a root commit
    repo.head("0.9.0")
    assert gather(rc, repo, trigger="dispatch", pulls="[]").changes_version is True
    repo.touch("later.txt")
    assert gather(rc, repo, trigger="dispatch", pulls="[]").changes_version is False


def test_gather_reads_the_version_at_the_commit_not_the_work_tree(rc, repo):
    repo.start("0.9.0")
    first = repo.base
    repo.head("0.9.1")
    assert gather(rc, repo, pulls="[]", sha=first).version == "0.9.0"


def test_gather_unreachable_pypi_propagates(rc, repo):
    repo.start("0.9.0")
    with pytest.raises(rc.Unreachable, match="HTTP 503"):
        gather(rc, repo, pulls="[]", stub=Stub(503))


def test_remote_tag_commit_timeout_is_unreachable(rc, repo, monkeypatch):
    repo.start("0.9.0")

    def slow(*args, **kwargs):
        raise subprocess.TimeoutExpired(["git", "ls-remote"], 60)

    monkeypatch.setattr(rc, "run_git", slow)
    with pytest.raises(rc.Unreachable, match="timed out"):
        rc.remote_tag_commit("v0.9.0")


# --- the decide command --------------------------------------------------------------------------------


def run_decide(rc, repo, trigger, sha, pulls_text, stub, capsys, tmp_path, monkeypatch, runs_text=None):
    out, summary = tmp_path / "out.txt", tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    args = ["decide", "--trigger", trigger, "--sha", sha]
    if pulls_text is not None:
        pulls = tmp_path / "pulls.json"
        pulls.write_text(pulls_text, encoding="utf-8")
        args += ["--pulls", str(pulls)]
    if runs_text is not None:
        runs = tmp_path / "runs.json"
        runs.write_text(runs_text, encoding="utf-8")
        args += ["--runs", str(runs), "--run-id", "99", "--now", NOW]
    code = rc.main(args, opener=stub)
    lines = capsys.readouterr().out.strip().splitlines()
    outputs = dict(line.split("=", 1) for line in out.read_text(encoding="utf-8").splitlines()) if out.exists() else {}
    return code, lines, outputs, summary


def test_decide_command_publish_writes_outputs_and_summary(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    pulls = json.dumps([pull(merge_sha=repo.base)])
    code, lines, outputs, summary = run_decide(rc, repo, "workflow_run", repo.base, pulls, Stub(404), capsys, tmp_path, monkeypatch)
    assert code == 0
    assert outputs == {"action": "publish", "sha": repo.base, "version": "0.9.0", "reason": "releasing 0.9.0"}
    assert lines[-1] == "release-check: publish: releasing 0.9.0"
    assert "releasing 0.9.0" in summary.read_text(encoding="utf-8")


def test_decide_command_error_exits_1_and_still_writes_outputs(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    code, lines, outputs, _ = run_decide(rc, repo, "workflow_run", repo.base, "[]", Stub(404), capsys, tmp_path, monkeypatch)
    assert code == 1
    assert outputs["action"] == "error"
    assert lines[-1] == "release-check: v0.9.0 is unpublished: dispatch Release on the release merge"


def test_decide_command_none_exits_0(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    repo.tag("v0.9.0")
    code, lines, outputs, _ = run_decide(rc, repo, "workflow_run", repo.base, "[]", Stub(200), capsys, tmp_path, monkeypatch)
    assert code == 0
    assert outputs["action"] == "none"
    assert lines[-1] == "release-check: none: v0.9.0 already released at this commit"


def test_decide_command_unreachable_pypi_is_red_before_deciding(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    code, lines, outputs, _ = run_decide(rc, repo, "workflow_run", repo.base, "[]", Stub(503), capsys, tmp_path, monkeypatch)
    assert code == 1
    assert lines[-1] == "release-check: PyPI unreachable (HTTP 503); rerun the job"
    assert "action" not in outputs


def test_decide_command_unreachable_origin_on_timeout_is_a_line_not_a_traceback(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")

    def slow(*args, **kwargs):
        raise subprocess.TimeoutExpired(["git", "ls-remote"], 60)

    monkeypatch.setattr(rc, "run_git", slow)
    code, lines, _, _ = run_decide(rc, repo, "dispatch", repo.base, None, Stub(404), capsys, tmp_path, monkeypatch)
    assert code == 1
    assert lines[-1].startswith("release-check: ") and "timed out" in lines[-1]


def test_decide_command_refuses_a_bad_dispatch_sha(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    code, lines, outputs, _ = run_decide(rc, repo, "dispatch", "abc1234", None, Stub(404), capsys, tmp_path, monkeypatch)
    assert code == 1
    assert lines[-1] == "release-check: dispatch sha abc1234 is not a full commit on main"
    assert "action" not in outputs


def test_decide_command_dispatch_on_main_publishes(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    git(repo.path, "push", "-q", "origin", "main")
    git(repo.path, "fetch", "-q", "origin")
    code, _, outputs, _ = run_decide(rc, repo, "dispatch", repo.base, None, Stub(404), capsys, tmp_path, monkeypatch, runs_json(run("Tests", repo.base)))
    assert code == 0
    assert outputs["action"] == "publish"


def test_a_dispatch_publishes_only_a_commit_whose_own_run_on_main_was_green(rc, repo, capsys, tmp_path, monkeypatch):
    """The message after a failed release advises a dispatch, and that release can have failed for its tests."""
    repo.start("0.9.0")
    _pushed(repo)
    sha = repo.base

    def said(runs_text: str | None) -> tuple[int, str]:
        code, lines, outputs, _ = run_decide(rc, repo, "dispatch", sha, "[]", Stub(404), capsys, tmp_path, monkeypatch, runs_text)
        (tmp_path / "out.txt").unlink()
        return code, outputs["action"], lines[-1].removeprefix(f"release-check: dispatch sha {sha[:7]} publishes nothing: ")

    green, red = run("Tests", sha), run("Tests", sha, conclusion="failure")
    unread = "the list of runs can't be read (unreadable runs response (empty: the actions/runs fetch failed, see its step))"
    unknown = "no Tests run of it is among the newest runs on main that GitHub lists"
    assert said(runs_json(green)) == (0, "publish", "release-check: publish: releasing 0.9.0")
    assert said(runs_json(red)) == (1, "error", "its Tests run on main ended as failure")
    assert said(runs_json(run("Tests", sha, conclusion="cancelled"))) == (1, "error", "its Tests run on main ended as cancelled")
    assert said(runs_json(run("Tests", sha, "in_progress"))) == (1, "error", "its Tests run on main hasn't ended")
    assert said(runs_json(red, run("Tests", sha, run_id=0))) == (1, "error", "its Tests run on main ended as failure"), "the newest counts"
    for other in (run("Tests", OTHER), run("Tests", sha, event="pull_request"), run("Speed", sha, path=".github/workflows/speed.yml")):
        assert said(runs_json(other)) == (1, "error", unknown)
    assert said("") == said(None) == (1, "error", unread)
    code, action, why = said("<html>")
    assert (code, action) == (1, "error") and why.startswith("the list of runs can't be read (")


def test_decide_command_workflow_run_with_no_pulls_file_is_an_unpublished_error(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    code, lines, _, _ = run_decide(rc, repo, "workflow_run", repo.base, "[]", Stub(404), capsys, tmp_path, monkeypatch)
    assert code == 1 and "unpublished" in lines[-1]


def test_pr_for_ignores_a_merged_pr_whose_merge_commit_is_another_commit_even_when_listed_first(rc):
    pulls = [pull(number=1, head="release/0.8.0", merge_sha=OTHER), pull(number=2, head="release/0.9.0")]
    assert rc.pr_for(json.dumps(pulls), SHA) == ("release/0.9.0", 2)
    assert rc.pr_for(json.dumps(pulls[:1]), SHA) is None


def test_pr_for_ignores_a_pr_merged_into_another_base_at_this_commit_even_when_listed_first(rc):
    pulls = [pull(number=1, head="release/9.9.9", base="v7/build"), pull(number=2, head="release/0.9.0")]
    assert rc.pr_for(json.dumps(pulls), SHA) == ("release/0.9.0", 2)
    assert rc.pr_for(json.dumps(pulls[:1]), SHA) is None


def _abbreviated_main_commit(repo) -> tuple[str, str]:
    repo.start("0.9.0")
    git(repo.path, "push", "-q", "origin", "main")
    git(repo.path, "fetch", "-q", "origin")
    short = git(repo.path, "rev-parse", "--short=7", repo.base)
    assert len(short) == 7 and repo.base.startswith(short)
    return repo.base, short


def test_dispatch_sha_refuses_a_real_abbreviated_prefix_of_a_commit_on_main(rc, repo):
    full, short = _abbreviated_main_commit(repo)
    rc.check_dispatch_sha(full, repo.path)
    with pytest.raises(rc.Failed, match=f"dispatch sha {short} is not a full commit on main"):
        rc.check_dispatch_sha(short, repo.path)


def test_decide_command_refuses_a_real_abbreviated_prefix_of_a_commit_on_main(rc, repo, capsys, tmp_path, monkeypatch):
    _, short = _abbreviated_main_commit(repo)
    code, lines, outputs, _ = run_decide(rc, repo, "dispatch", short, None, Stub(404), capsys, tmp_path, monkeypatch)
    assert code == 1
    assert lines[-1] == f"release-check: dispatch sha {short} is not a full commit on main"
    assert "action" not in outputs


# --- a dispatch publishes only a release merge (bug sweep 3) -------------------------------------------


def _pushed(repo) -> None:
    git(repo.path, "push", "-q", "origin", "main")
    git(repo.path, "fetch", "-q", "origin")


def test_decide_command_refuses_a_dispatch_on_an_ordinary_commit_over_an_unpublished_release(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.8.0")
    repo.head("0.9.0")
    ordinary = repo.touch("later.txt")
    _pushed(repo)
    code, lines, outputs, _ = run_decide(rc, repo, "dispatch", ordinary, "[]", Stub(404), capsys, tmp_path, monkeypatch)
    assert lines[-1] == (f"release-check: dispatch sha {ordinary[:7]} is not a release merge (it doesn't change __version__); "
                         "dispatch on the release merge")
    assert (code, outputs["action"]) == (1, "error")


def test_decide_command_dispatch_on_a_commit_that_changes_the_version_publishes(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.8.0")
    repo.head("0.9.0")
    release = git(repo.path, "rev-parse", "HEAD")
    repo.touch("later.txt")
    _pushed(repo)
    code, lines, outputs, _ = run_decide(rc, repo, "dispatch", release, "[]", Stub(404), capsys, tmp_path, monkeypatch, runs_json(run("Tests", release)))
    assert (code, outputs["action"], lines[-1]) == (0, "publish", "release-check: publish: releasing 0.9.0")


def test_decide_command_dispatch_on_a_release_pr_merge_publishes(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.9.0")
    merge = repo.touch("merge.txt")  # a release merge whose own diff leaves __version__ alone
    _pushed(repo)
    pulls = json.dumps([pull(merge_sha=merge)])
    code, _, outputs, _ = run_decide(rc, repo, "dispatch", merge, pulls, Stub(404), capsys, tmp_path, monkeypatch, runs_json(run("Tests", merge)))
    assert (code, outputs["action"]) == (0, "publish")


# --- an ordinary merge after a release merge that is still in flight (bug sweep 4) --------------------


def test_decide_command_an_ordinary_merge_after_an_untagged_release_merge_defers_to_it(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.8.0")
    repo.head("0.9.0")
    release = git(repo.path, "rev-parse", "HEAD")
    ordinary = repo.touch("later.txt")
    runs = runs_json(run("Release", release, "in_progress", run_id=7), run("Tests", release))
    code, lines, outputs, _ = run_decide(rc, repo, "workflow_run", ordinary, "[]", Stub(404), capsys, tmp_path, monkeypatch,
                                         runs_text=runs)
    assert lines[-1] == (f"release-check: none: v0.9.0 is released from {release[:7]} "
                         "(its own Release run publishes it; dispatch there if that run failed)")
    assert (code, outputs["action"]) == (0, "none")


NOW = "2026-12-10T08:00:00Z"
RECENT, LONG_AGO = "2026-12-10T07:55:00Z", "2026-12-10T07:30:00Z"


def run(name: str, sha: str, status: str = "completed", conclusion: str | None = "success", run_id: int = 1,
        event: str = "push", updated: str = RECENT, title: str | None = None, path: str | None = None) -> dict:
    """One entry of `actions/runs?branch=main`, in the fields GitHub returns (checked against the live API,
    2026-12-10, runs 48507451250 and 48505405376). A `workflow_run` Release run records main's tip at its
    start as `head_sha`, not the commit it decides on, so it names that commit in its title (`run-name:
    Release <sha>`), and a workflow with a `run-name` reports that title as its `name` too: the workflow
    file (`path`) is what tells the workflows apart."""
    path = path or f".github/workflows/{'release' if name == 'Release' else 'tests'}.yml"
    if name == "Release":
        title, sha, event = title or f"Release {sha}", "c" * 40, "workflow_run"
        name = title
    return {"id": run_id, "name": name, "path": path, "head_sha": sha, "event": event, "status": status,
            "conclusion": conclusion if status == "completed" else None, "updated_at": updated,
            "display_title": title or "a commit subject"}


def runs_json(*runs: dict) -> str:
    return json.dumps({"total_count": len(runs), "workflow_runs": list(runs)})


@pytest.mark.parametrize(
    ("runs", "pending"),
    [
        # the release merge's own Release run, titled with its sha, is still going
        ([run("Release", OTHER, "in_progress", run_id=7), run("Tests", OTHER, updated=LONG_AGO)], True),
        ([run("Release", OTHER, "queued", run_id=7), run("Tests", OTHER, updated=LONG_AGO)], True),
        ([run("Release", OTHER, run_id=7), run("Tests", OTHER, updated=LONG_AGO)], False),
        ([run("Release", OTHER, conclusion="failure", run_id=7), run("Tests", OTHER, updated=LONG_AGO)], False),
        # a finished run of its own doesn't end it while its Tests rerun goes, or just passed
        ([run("Release", OTHER, run_id=7), run("Tests", OTHER, "in_progress")], True),
        ([run("Release", OTHER, run_id=7), run("Tests", OTHER, updated=RECENT)], True),
        # another commit's Release run, or this run, is no sign of the release merge's
        ([run("Release", SHA, "in_progress", run_id=7), run("Tests", OTHER, updated=LONG_AGO)], False),
        ([run("Release", OTHER, "in_progress", run_id=99), run("Tests", OTHER, updated=LONG_AGO)], False),
        ([run("Release", "d" * 40, "in_progress", run_id=7, title="Release"), run("Tests", OTHER, updated=LONG_AGO)],
         False),
        # no Release run of its own yet: its Tests run decides
        ([run("Tests", OTHER, "in_progress")], True),
        ([run("Tests", OTHER, "queued")], True),
        ([run("Tests", OTHER, updated=RECENT)], True),  # GitHub hasn't created the Release run yet
        ([run("Tests", OTHER, updated=LONG_AGO)], False),
        ([run("Tests", OTHER, conclusion="failure", updated=RECENT)], False),
        ([run("Tests", OTHER, "in_progress", event="pull_request")], False),
        ([run("Tests", OTHER, "in_progress", path=".github/workflows/mutation.yml")], False),  # another file's run
        ([run("Tests", SHA, "in_progress")], False),
        ([], False),  # older than the listing: long over
    ],
)
def test_release_pending(rc, runs, pending):
    """Whatever `Speed` or a daily Mac run says of the same commit: red, it stops no release, and running, it holds none up.
    The daily run plays the jobs of tests.yml, but it is a run of its own file and of no push."""
    speed = [run("Speed", OTHER, status, conclusion="failure", path=".github/workflows/speed.yml") for status in ("completed", "in_progress")]
    daily = [run("Daily Mac", OTHER, status, conclusion=conclusion, updated=RECENT, event=event, path=".github/workflows/daily-mac.yml")
             for event in ("schedule", "workflow_dispatch") for status, conclusion in (("completed", "success"), ("completed", "failure"), ("in_progress", None))]
    for beside in ([], *([one] for one in [*speed, *daily])):
        assert rc.release_pending(runs_json(*beside, *runs), OTHER, own_run_id=99, now=NOW) is pending


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"workflow_runs": [{"name": "Tests"}]}'])
def test_an_unreadable_runs_listing_is_unreachable(rc, text):
    with pytest.raises(rc.Unreachable, match="unreadable runs response"):
        rc.release_pending(text, OTHER, own_run_id=99, now=NOW)


def test_a_release_merges_own_run_never_reads_the_runs_listing(rc, repo, capsys, tmp_path, monkeypatch):
    """A failed runs fetch leaves an empty file; the release merge's decision doesn't need it."""
    repo.start("0.9.0")
    pulls = json.dumps([pull(merge_sha=repo.base)])
    code, lines, _, _ = run_decide(rc, repo, "workflow_run", repo.base, pulls, Stub(404), capsys, tmp_path, monkeypatch,
                                   runs_text="")
    assert (code, lines[-1]) == (0, "release-check: publish: releasing 0.9.0")


def released_then_ordinary(repo) -> tuple[str, str]:
    repo.start("0.8.0")
    git(repo.path, "checkout", "-q", "-b", "release/0.9.0")
    repo.head("0.9.0")
    git(repo.path, "checkout", "-q", "main")
    git(repo.path, "merge", "-q", "--no-ff", "-m", "merge release/0.9.0", "release/0.9.0")
    merge = git(repo.path, "rev-parse", "HEAD")
    return merge, repo.touch("later.txt")


def test_decide_command_released_from_follows_main_not_the_release_branch(rc, repo, capsys, tmp_path, monkeypatch):
    merge, ordinary = released_then_ordinary(repo)
    runs = runs_json(run("Tests", merge, "in_progress"))
    _, lines, _, _ = run_decide(rc, repo, "workflow_run", ordinary, "[]", Stub(404), capsys, tmp_path, monkeypatch,
                                runs_text=runs)
    assert lines[-1].startswith(f"release-check: none: v0.9.0 is released from {merge[:7]} ")


def test_decide_command_an_ordinary_merge_after_a_release_merge_whose_tests_failed_goes_red(rc, repo, capsys, tmp_path,
                                                                                         monkeypatch):
    merge, ordinary = released_then_ordinary(repo)
    runs = runs_json(run("Tests", ordinary, "in_progress", run_id=2), run("Tests", merge, conclusion="failure",
                                                                         updated=LONG_AGO))
    code, lines, _, _ = run_decide(rc, repo, "workflow_run", ordinary, "[]", Stub(404), capsys, tmp_path, monkeypatch,
                                   runs_text=runs)
    assert lines[-1] == (f"release-check: v0.9.0 is unpublished and its release merge {merge[:7]} has no run pending: "
                         f"dispatch Release on {merge[:7]}")
    assert code == 1


def test_decide_command_the_version_change_itself_without_a_release_pr_is_still_unpublished(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.8.0")
    repo.head("0.9.0")
    sha = git(repo.path, "rev-parse", "HEAD")
    code, lines, _, _ = run_decide(rc, repo, "workflow_run", sha, "[]", Stub(200), capsys, tmp_path, monkeypatch)
    assert lines[-1] == "release-check: 0.9.0 is on PyPI but untagged: dispatch Release on the release merge"
    assert code == 1


# --- wheel reports instead of crashing (bug sweep 6) ----------------------------------------------------


def fake_wheel(rc, monkeypatch, root: Path, imported: str, served: str = '{"files": [], "kinds": ["css", "js"]}\n'):
    """Fake every subprocess `wheel` runs: the build drops one wheel in dist/, the import prints `served`
    (the page files the installed copy serves) and then `imported`."""
    write_version(root, "0.9.0")

    def checked(argv, timeout, **kwargs):
        if argv[1:3] == ["-m", "build"]:
            (root / "dist").mkdir(exist_ok=True)
            (root / "dist" / "erudition_mcp-0.9.0-py3-none-any.whl").write_text("", encoding="utf-8")
        printed = (served + imported if imported else "") if argv[1:2] == ["-c"] else ""
        return subprocess.CompletedProcess(argv, 0, stdout=printed, stderr="")

    monkeypatch.setattr(rc, "checked", checked)


def run_wheel(rc, root: Path, capsys):
    code = rc.main(["wheel", "--root", str(root)])
    return code, capsys.readouterr().out.strip().splitlines()


def test_wheel_clears_a_subdirectory_in_dist(rc, tmp_path, monkeypatch, capsys):
    fake_wheel(rc, monkeypatch, tmp_path, "0.9.0\n")
    (tmp_path / "dist" / "leftover" / "nested").mkdir(parents=True)
    code, lines = run_wheel(rc, tmp_path, capsys)
    assert (code, lines[-1]) == (0, "release-check: ok (wheel installs and reports 0.9.0)")
    assert not (tmp_path / "dist" / "leftover").exists()


def test_wheel_reports_a_dist_it_cannot_clear(rc, tmp_path, monkeypatch, capsys):
    fake_wheel(rc, monkeypatch, tmp_path, "0.9.0\n")
    (tmp_path / "dist" / "leftover").mkdir(parents=True)

    def refuse(path, *args, **kwargs):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(rc.shutil, "rmtree", refuse)
    code, lines = run_wheel(rc, tmp_path, capsys)
    assert code == 1
    assert lines[-1].startswith("release-check: cannot clear dist/") and "Permission denied" in lines[-1]


def test_wheel_fails_naming_a_page_file_the_installed_copy_lacks(rc, tmp_path, monkeypatch, capsys):
    """v17/02: the page's files are found by walking the folder, so a wheel
    whose package data leaves one out must fail here, not on a user's machine."""
    folder = tmp_path / "erudition" / "ui_static"
    (folder / "fonts").mkdir(parents=True)
    for name in ("index.html", "ridge.js", "fonts/anton.woff2", ".DS_Store", "notes.md"):
        (folder / name).write_text("", encoding="utf-8")
    served = '{"files": ["index.html"], "kinds": ["html", "js", "woff2"]}\n'
    fake_wheel(rc, monkeypatch, tmp_path, "0.9.0\n", served)
    code, lines = run_wheel(rc, tmp_path, capsys)
    assert code == 1
    assert lines[-1] == "release-check: the installed wheel lacks page files: fonts/anton.woff2, ridge.js"


def test_wheel_reports_an_import_that_prints_nothing(rc, tmp_path, monkeypatch, capsys):
    fake_wheel(rc, monkeypatch, tmp_path, "")
    code, lines = run_wheel(rc, tmp_path, capsys)
    assert (code, lines[-1]) == (1, "release-check: the installed wheel's import printed no version")


# --- changes_version fails closed (sweep follow-up A) ----------------------------------------------------


def test_changes_version_refuses_a_shallow_boundary_instead_of_calling_it_a_root(rc, repo, tmp_path):
    repo.start("0.8.0")
    repo.head("0.9.0")
    ordinary = repo.touch("later.txt")
    git(repo.path, "push", "-q", "origin", "main")
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", "-b", "main", repo.origin_path.as_uri(), str(shallow))
    assert git(shallow, "rev-parse", "HEAD") == ordinary
    with pytest.raises(rc.Failed, match="shallow"):
        rc.changes_version(ordinary, "0.9.0", shallow)


def test_changes_version_turns_a_git_failure_into_a_refusal(rc, repo, monkeypatch):
    repo.start("0.8.0")
    sha = repo.touch("later.txt")
    real = rc.run_git

    def broken(*args, cwd=None):
        if args[:1] in (("rev-list",), ("rev-parse",)):
            return subprocess.CompletedProcess(["git", *args], 128, stdout="", stderr="fatal: bad object")
        return real(*args, cwd=cwd)

    monkeypatch.setattr(rc, "run_git", broken)
    with pytest.raises(rc.Failed, match="bad object"):
        rc.changes_version(sha, "0.8.0", repo.path)


def test_changes_version_counts_a_real_root_commit_as_a_change(rc, repo):
    repo.start("0.8.0")
    assert rc.changes_version(repo.base, "0.8.0", repo.path) is True


# --- a dispatch inside a rebase-merged PR (sweep follow-up B) ---------------------------------------------


def test_decide_command_refuses_a_dispatch_on_a_commit_inside_a_rebase_merged_pr(rc, repo, capsys, tmp_path, monkeypatch):
    repo.start("0.8.0")
    repo.head("0.9.0")
    bump = git(repo.path, "rev-parse", "HEAD")
    last = repo.touch("fix-after-bump.txt")  # the PR's later commit; a rebase merge's merge_commit_sha
    _pushed(repo)
    pulls = json.dumps([pull(number=9, merge_sha=last)])
    code, lines, outputs, _ = run_decide(rc, repo, "dispatch", bump, pulls, Stub(404), capsys, tmp_path, monkeypatch)
    assert lines[-1] == f"release-check: dispatch sha {bump[:7]} is inside PR #9, not its merge; dispatch on {last[:7]}"
    assert (code, outputs["action"]) == (1, "error")


def test_containing_pr_ignores_the_pr_whose_merge_is_this_commit(rc):
    pulls = [pull(number=1, merge_sha=OTHER), pull(number=2, merge_sha=SHA)]
    assert rc.containing_pr(json.dumps(pulls), SHA) is None
    assert rc.containing_pr(json.dumps(pulls[:1]), SHA) == (1, OTHER)
    assert rc.containing_pr(json.dumps([pull(number=3, merged_at=None, merge_sha=OTHER)]), SHA) is None
    assert rc.containing_pr(json.dumps([pull(number=4, base="feat/x", merge_sha=OTHER)]), SHA) is None


def test_wheel_reports_a_subprocess_that_cannot_start(rc, tmp_path, monkeypatch, capsys):
    write_version(tmp_path, "0.9.0")

    def missing(argv, timeout, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", argv[0])

    monkeypatch.setattr(rc, "checked", missing)
    code, lines = run_wheel(rc, tmp_path, capsys)
    assert code == 1
    assert lines[-1].startswith("release-check: wheel failed (") and "No such file or directory" in lines[-1]


def test_the_workflow_files_runs_are_matched_by_exist(rc):
    """Runs are told apart by file, so renaming either workflow file would silently match nothing."""
    root = Path(__file__).resolve().parent.parent
    assert (root / rc.TESTS_WORKFLOW).is_file() and (root / rc.RELEASE_WORKFLOW).is_file()
