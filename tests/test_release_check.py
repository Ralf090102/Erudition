"""scripts/release_check.py `pr`: the version rules, against a temp git repo with a local bare origin.

The PyPI lookup is an injected opener; nothing here reaches the real PyPI. `wheel` needs network and
`build`, so it is run by hand and in the release-check job, not here."""

import importlib.util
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
