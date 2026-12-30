"""scripts/dependency_check.py: may a Dependabot PR merge by itself?

Each test builds the PR in a temp git repo and gives the script GitHub's answers as files. PyPI is an
opener that plays answers recorded from pypi.org on 2026-12-23, and github.com is a local folder of
repos, so nothing here proves that either still answers in this shape."""

import importlib.util
import io
import json
import os
import subprocess
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "dependency_check.py"
GIT_ENV_ARGS = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
REGISTRY = '{ registry = "https://pypi.org/simple" }'
REQUIRED = ["lint", "bootstrap-smoke", "smoke (ubuntu-latest)", "smoke (windows-latest)", "release-check", "Tests summary", "Speed",
            "New tests"]


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *GIT_ENV_ARGS, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=60, check=True
    )
    return result.stdout.strip()


@pytest.fixture(scope="module")
def dc():
    spec = importlib.util.spec_from_file_location("dependency_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def made_up(name: str, version: str) -> dict[str, str]:
    """Files of a release that no test asks PyPI about, or that a test answers for itself."""
    stem = f"{name.replace('-', '_')}-{version}"
    return {f"https://files.pythonhosted.org/packages/{stem}.tar.gz": "0" * 64,
            f"https://files.pythonhosted.org/packages/{stem}-py3-none-any.whl": "1" * 64}


INICONFIG_230 = {
    "https://files.pythonhosted.org/packages/72/34/14ca021ce8e5dfedc35312d08ba8bf51fdd999c576889fc2c24cb97f4f10/iniconfig-2.3.0.tar.gz":
        "c76315c77db068650d49c5b56314774a7804df16fee4402c1f19d6d15d8c4730",
    "https://files.pythonhosted.org/packages/cb/b1/3846dd7f199d53cb17f49cba7e651e9ce294d8497c8c150530ed11865bb8/iniconfig-2.3.0-py3-none-any.whl":
        "f631c04d2c48c52b84d0d0549c99ff3859c98df65b3101406327ecc7d53fbf12",
}
INICONFIG_231 = {
    "https://files.pythonhosted.org/packages/01/e1/2069291243c926a2ff1cd706c7f3eeb9b62144bf60f77c9fb9ff2fb26bd3/iniconfig-2.3.1.tar.gz":
        "67f4b9c50da0dedf52af349e7749a80a9057a5031199791b906c3bb3ae878960",
    "https://files.pythonhosted.org/packages/56/43/4ca9e49d27a1fcf6bece6f6aec0ea46bb9112489b93d4b688fb415457bdb/iniconfig-2.3.1-py3-none-any.whl":
        "9121e2c1fdb355232495be3194c8dfe87ccc2d5dee45947b78e68f499790d7a7",
}


def entry(name: str, version: str, files: dict[str, str] | None = None, source: str = REGISTRY, extra: str = "") -> str:
    """One package of `uv.lock`, laid out as uv writes it."""
    urls = files if files is not None else made_up(name, version)
    shown = [f'{{ url = "{url}", hash = "sha256:{digest}", size = 1, upload-time = "2026-10-06T00:00:00Z" }}'
             for url, digest in urls.items()]
    return (f'[[package]]\nname = "{name}"\nversion = "{version}"\nsource = {source}\n{extra}'
            f"sdist = {shown[0]}\nwheels = [\n" + "".join(f"    {line},\n" for line in shown[1:]) + "]\n")


def lock(*entries: str, head: str = 'version = 1\nrevision = 5\nrequires-python = ">=3.11"\n') -> str:
    return "\n".join([head, *entries])


class PyPI:
    """An opener that plays recorded answers by URL; anything else is a 404, as for a file without provenance."""

    def __init__(self) -> None:
        self.answers: dict[str, object] = {}
        self.asked: list[str] = []

    def __call__(self, url, timeout):
        self.asked.append(url)
        answer = self.answers.get(url, 404)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            raise urllib.error.HTTPError(url, answer, "stub", {}, None)
        return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

    def release(self, name: str, version: str, files: dict[str, str], repository: str | None = None, kind: str = "GitHub",
                uploaded: str = "2026-10-06T07:12:31.114035Z"):
        """PyPI's answers about one release: its files, and who published each of them."""
        names = {url: url.rsplit("/", 1)[1] for url in files}
        self.answers[f"https://pypi.org/pypi/{name}/{version}/json"] = {
            "info": {"name": name, "version": version},
            "urls": [{"filename": names[url], "url": url, "digests": {"sha256": digest},
                      "upload_time_iso_8601": uploaded, "yanked": False} for url, digest in files.items()]}
        for filename in names.values() if repository else ():
            self.answers[f"https://pypi.org/integrity/{name}/{version}/{filename}/provenance"] = {
                "version": 1,
                "attestation_bundles": [{"attestations": [{"version": 1}], "publisher": {
                    "environment": "pypi-upload", "kind": kind, "repository": repository, "workflow": "test.yml"}}]}


class GitHub:
    """GitHub as the `gh` program shows it: one repo's PRs, commits, checks and comments, two items a page.
    A merge it accepts moves `main` in the clone's repo. A call it doesn't know fails the test."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.pulls: dict[int, dict] = {}
        self.commits: dict[int, object] = {}
        self.checks: dict[str, list[dict]] = {}
        self.comments: dict[int, list[dict]] = {}
        self.merged: list[tuple[int, str]] = []
        self.broken: dict[str, tuple[int, str]] = {}
        self.refuses = ""

    def __call__(self, args: list[str], body: str = "") -> tuple[int, str]:
        if args[:3] == ["api", "--paginate", "--slurp"]:
            [path] = args[3:]
            return next((answer for part, answer in self.broken.items() if part in path), None) or (0, json.dumps(self.read(path)))
        number = int(args[2])
        if args == ["pr", "merge", str(number), "--repo", "o/r", "--merge", "--match-head-commit", args[-1]]:
            return self.merge(number, args[-1])
        assert args == ["pr", "comment", str(number), "--repo", "o/r", "--body-file", "-"], args
        if "comment" in self.broken:
            return self.broken["comment"]
        self.comment(number, body)
        return 0, ""

    def read(self, path: str) -> list:
        route, _, query = path.partition("?")
        parts = route.removeprefix("repos/o/r/").split("/")
        pages = lambda items: [items[at:at + 2] for at in range(0, len(items), 2)] or [[]]  # noqa: E731
        if parts == ["pulls"]:
            assert query == "state=open&base=main&sort=created&direction=asc&per_page=100"
            return pages([pull for _, pull in sorted(self.pulls.items()) if pull["state"] == "open"])
        if parts == ["git", "ref", "heads", "main"]:
            return [{"ref": "refs/heads/main", "object": {"type": "commit", "sha": git(self.folder, "rev-parse", "main")}}]
        if len(parts) == 2 and parts[0] == "pulls":
            return [self.pulls[int(parts[1])]]
        assert query == "per_page=100", path
        if parts[0] == "pulls" and parts[2:] == ["commits"]:
            return pages(self.commits[int(parts[1])])
        if parts[0] == "issues" and parts[2:] == ["comments"]:
            return pages(self.comments[int(parts[1])])
        assert parts[0] == "commits" and parts[2:] == ["check-runs"], path
        runs = self.checks[parts[1]]
        return [{"total_count": len(runs), "check_runs": page} for page in pages(runs)]

    def merge(self, number: int, head: str) -> tuple[int, str]:
        pull = self.pulls[number]
        if self.refuses:
            return 1, self.refuses
        if head != pull["head"]["sha"]:
            return 1, "GraphQL: Head branch was modified. Review and try the merge again. (mergePullRequest)"
        tree = git(self.folder, "merge-tree", "--write-tree", "main", head)
        made = git(self.folder, "commit-tree", tree, "-p", "main", "-p", head, "-m", f"Merge pull request #{number}")
        git(self.folder, "update-ref", "refs/heads/main", made)
        pull["state"] = "closed"
        self.merged.append((number, head))
        return 0, ""

    def comment(self, number: int, body: str, login: str = "github-actions[bot]") -> None:
        self.comments[number].append({"user": {"login": login, "type": "Bot"}, "body": body})

    def check(self, head: str, name: str, conclusion: str | None, app: str = "github-actions") -> None:
        """One check's result at a commit, in place of the one it had. None: it still runs."""
        self.checks[head] = [run for run in self.checks.get(head, []) if run["name"] != name] + [
            {"name": name, "status": "completed" if conclusion else "in_progress", "conclusion": conclusion, "app": {"slug": app}}]


class Repo:
    """A clone with `main` and the branches of Dependabot's PRs, the first of them #7. `run()` is one
    daily run: the two jobs of the workflow, one after the other."""

    def __init__(self, dc, folder: Path, outputs: Path, monkeypatch, capsys) -> None:
        self.dc, self.folder, self.outputs, self.monkeypatch, self.capsys = dc, folder, outputs, monkeypatch, capsys
        self.pypi, self.github = PyPI(), GitHub(folder)
        self.now = datetime(2026, 12, 23, 5, 23, tzinfo=UTC)
        self.log = ""

    @property
    def pull(self) -> dict:
        return self.github.pulls[7]

    @property
    def head(self) -> str:
        return self.pull["head"]["sha"]

    def write(self, files: dict[str, str | None]) -> None:
        for name, text in files.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink() if text is None else path.write_text(text, encoding="utf-8", newline="\n")
        git(self.folder, "add", "-A")

    def start(self, files: dict[str, str | None]) -> None:
        self.write(files)
        git(self.folder, "commit", "-q", "-m", "base")
        self.branch(7)

    def branch(self, number: int) -> None:
        """Dependabot opens a PR: a branch off `main` as it is now."""
        name = f"dependabot/uv/group-{number}"
        git(self.folder, "switch", "-q", "-c", name, "main")
        self.github.pulls[number] = {
            "number": number, "state": "open", "user": {"login": "dependabot[bot]", "id": 49699333, "type": "Bot"},
            "base": {"ref": "main", "repo": {"full_name": "o/r"}}, "head": {"ref": name, "repo": {"full_name": "o/r"}}}
        self.github.commits[number], self.github.comments[number] = [], []

    def push(self, files: dict[str, str | None], number: int = 7, author: str = "dependabot[bot]", author_id: int = 49699333,
             committer: str = "web-flow", verified: bool = True) -> None:
        """A commit on a PR's branch, with every required check green on it."""
        git(self.folder, "switch", "-q", f"dependabot/uv/group-{number}")
        self.write(files)
        git(self.folder, "commit", "-q", "--allow-empty", "-m", "Bump the group")
        head = git(self.folder, "rev-parse", "HEAD")
        self.github.pulls[number]["head"]["sha"] = head
        self.github.commits[number].append({
            "sha": head, "author": {"login": author, "id": author_id}, "committer": {"login": committer},
            "commit": {"verification": {"verified": verified, "reason": "valid" if verified else "unsigned"}}})
        for name in REQUIRED:
            self.github.check(head, name, "success")

    def on_main(self, files: dict[str, str | None]) -> None:
        git(self.folder, "switch", "-q", "main")
        self.write(files)
        git(self.folder, "commit", "-q", "-m", "on main")

    def judge(self) -> int:
        git(self.folder, "update-ref", "refs/remotes/origin/main", "main")
        self.outputs.write_text("", encoding="utf-8")
        code = self.dc.main(["judge", "--repo", "o/r"], opener=self.pypi, github=self.github, now=self.now)
        self.log = self.capsys.readouterr().out
        return code

    def act(self) -> int:
        """The next job gets the plan as one line of the first one's outputs."""
        [line] = self.outputs.read_text(encoding="utf-8").splitlines()
        self.monkeypatch.setenv("PLAN", line.removeprefix("plan="))
        code = self.dc.main(["act", "--repo", "o/r"], github=self.github)
        self.log += self.capsys.readouterr().out
        return code

    def run(self) -> tuple[str, str]:
        """What a daily run does with #7: `merge` or `wait`, and what it says on the PR."""
        said = len(self.github.comments[7])
        assert (self.judge(), self.act()) == (0, 0)
        return ("merge" if (7, self.head) in self.github.merged else "wait",
                "\n".join(comment["body"] for comment in self.github.comments[7][said:]))


@pytest.fixture
def pr(dc, tmp_path, tmp_path_factory, monkeypatch, capsys):
    assert Path.home().is_relative_to(tmp_path_factory.getbasetemp())
    folder = tmp_path / "work"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    monkeypatch.chdir(folder)
    outputs = tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    return Repo(dc, folder, outputs, monkeypatch, capsys)


def updated(pr, before: str, after: str) -> tuple[str, str]:
    pr.start({"uv.lock": lock(before), "pyproject.toml": "x\n"})
    pr.push({"uv.lock": lock(after)})
    return pr.run()


def test_a_patch_whose_publisher_stayed_the_same_merges(pr):
    pr.pypi.release("iniconfig", "2.3.0", INICONFIG_230, "pytest-dev/iniconfig")
    pr.pypi.release("iniconfig", "2.3.1", INICONFIG_231, "pytest-dev/iniconfig")
    verdict, comment = updated(pr, entry("iniconfig", "2.3.0", INICONFIG_230), entry("iniconfig", "2.3.1", INICONFIG_231))
    assert (verdict, comment) == ("merge", "")
    assert "yes: `iniconfig` 2.3.0 → 2.3.1: a patch update, published by `pytest-dev/iniconfig` as before" in pr.log


INICONFIG = (entry("iniconfig", "2.3.0", INICONFIG_230), entry("iniconfig", "2.3.1", INICONFIG_231))


def provenance_urls(pr, version: str) -> list[str]:
    return [url for url in pr.pypi.answers if f"/integrity/iniconfig/{version}/" in url]


@pytest.fixture
def iniconfig(pr):
    """The patch update above, which merges until a test changes one of PyPI's answers."""
    pr.pypi.release("iniconfig", "2.3.0", INICONFIG_230, "pytest-dev/iniconfig")
    pr.pypi.release("iniconfig", "2.3.1", INICONFIG_231, "pytest-dev/iniconfig")
    return pr


def test_a_patch_without_a_publisher_waits(iniconfig):
    for url in provenance_urls(iniconfig, "2.3.1"):
        del iniconfig.pypi.answers[url]
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert "- `iniconfig` 2.3.0 → 2.3.1: PyPI names no publisher for a file of 2.3.1" in comment


def test_one_file_without_a_publisher_is_enough_to_wait(iniconfig):
    del iniconfig.pypi.answers[provenance_urls(iniconfig, "2.3.1")[1]]
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert "PyPI names no publisher for a file of 2.3.1" in comment


def test_a_version_before_it_without_a_publisher_waits(iniconfig):
    for url in provenance_urls(iniconfig, "2.3.0"):
        del iniconfig.pypi.answers[url]
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert "PyPI names no publisher for a file of 2.3.0" in comment


@pytest.mark.parametrize("repository, kind, shown", [
    ("someone/iniconfig", "GitHub", "2.3.1 was published by `someone/iniconfig`, 2.3.0 by `pytest-dev/iniconfig`"),
    ("pytest-dev/iniconfig", "GitLab", "2.3.1 was published by `pytest-dev/iniconfig` (GitLab), 2.3.0 by `pytest-dev/iniconfig` (GitHub)"),
])
def test_a_patch_from_another_repository_waits(iniconfig, repository, kind, shown):
    iniconfig.pypi.release("iniconfig", "2.3.1", INICONFIG_231, repository, kind)
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert shown in comment


def test_files_of_one_version_from_two_repositories_wait(iniconfig):
    other = iniconfig.pypi.answers[provenance_urls(iniconfig, "2.3.1")[1]]
    other["attestation_bundles"][0]["publisher"]["repository"] = "someone/iniconfig"
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert "the files of 2.3.1 come from more than one repository" in comment


@pytest.mark.parametrize("answer", [
    503, urllib.error.URLError("no route"), TimeoutError(), ConnectionResetError(), b"<html>", b"\xff", b"[]", b"{}",
    b'{"attestation_bundles": []}', b'{"attestation_bundles": [{"publisher": null}]}',
    b'{"attestation_bundles": [{"publisher": {"kind": "Google", "email": "x@example.com"}}]}',
    b'{"attestation_bundles": [{"publisher": {"kind": "GitHub", "repository": "a/b` @someone"}}]}',
])
@pytest.mark.parametrize("lookup", ["json", "provenance"])
def test_a_lookup_that_fails_or_answers_oddly_waits(iniconfig, lookup, answer):
    url = "https://pypi.org/pypi/iniconfig/2.3.1/json" if lookup == "json" else provenance_urls(iniconfig, "2.3.1")[0]
    iniconfig.pypi.answers[url] = answer
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert "- `iniconfig` 2.3.0 → 2.3.1: " in comment
    assert "@someone" not in comment


@pytest.mark.parametrize("version, files", [("2.3.0", INICONFIG_230), ("2.3.1", INICONFIG_231)])
def test_a_file_that_isnt_the_one_pypi_lists_waits(iniconfig, version, files):
    """The lock's URL and hash are what gets installed, so they must be that release's own."""
    listed = iniconfig.pypi.answers[f"https://pypi.org/pypi/iniconfig/{version}/json"]["urls"]
    listed[1]["digests"]["sha256"] = "2" * 64
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert f"a file of {version} isn't one PyPI lists for it" in comment


@pytest.mark.parametrize("file", [0, 1])
def test_a_version_its_makers_withdrew_waits(iniconfig, file):
    """A security update opens on the version's first day, and what is wrong with it may show in the seven after it."""
    iniconfig.pypi.answers["https://pypi.org/pypi/iniconfig/2.3.1/json"]["urls"][file]["yanked"] = True
    verdict, comment = updated(iniconfig, *INICONFIG)
    assert verdict == "wait"
    assert "- `iniconfig` 2.3.0 → 2.3.1: 2.3.1 was withdrawn from PyPI" in comment


def test_an_update_away_from_a_withdrawn_version_merges(iniconfig):
    for file in iniconfig.pypi.answers["https://pypi.org/pypi/iniconfig/2.3.0/json"]["urls"]:
        file["yanked"] = True
    assert updated(iniconfig, *INICONFIG) == ("merge", "")


def test_a_file_listed_twice_waits(iniconfig):
    """Which of the two hashes holds is the installer's choice."""
    wheel = "    { url = " + INICONFIG[1].split("    { url = ")[1].split("\n")[0] + "\n"
    twice = INICONFIG[1].replace(wheel, wheel.replace("9121e2c1", "0000e2c1") + wheel)
    assert twice.count("0000e2c1") == 1
    verdict, comment = updated(iniconfig, INICONFIG[0], twice)
    assert verdict == "wait"
    assert "- `uv.lock`: the check can't read it" in comment


@pytest.mark.parametrize("old, new, why", [
    ("1.0.0", "2.0.0", "a major update"),
    ("2026.7.22", "2027.1.2", "a major update"),
    ("0.10.0", "0.11.0", "a minor update of a 0.x version"),
    ("0.4.0", "1.0.0", "a major update"),
    ("2.3.1", "2.3.0", "not a newer version"),
    ("2.3", "2.3.0", "not a newer version"),
    ("2.3.0", "2.3.1rc1", "a version the check can't compare"),
    ("2.3.0", "2.3.1.post1", "a version the check can't compare"),
    ("2.3.0", "1!2.3.1", "a version the check can't compare"),
    ("2.3.0", "2.3.1+local", "a version the check can't compare"),
])
def test_only_a_patch_or_minor_update_merges(pr, old, new, why):
    for version in (old, new):
        pr.pypi.release("some-package", version, made_up("some-package", version), "o/some-package")
    verdict, comment = updated(pr, entry("some-package", old), entry("some-package", new))
    assert verdict == "wait"
    assert why in comment
    assert pr.pypi.asked == []


@pytest.mark.parametrize("old, new, why", [
    ("1.2.3", "1.3.0", "a minor update"), ("1.2", "1.3", "a minor update"), ("2026.7.22", "2026.10.4", "a minor update"),
    ("1.2.3", "1.2.10", "a patch update"), ("6.0.12.20261206", "6.0.12.20261220", "a patch update"),
    ("0.10.0", "0.10.1", "a patch update"), ("0.0.7", "0.0.8", "a patch update"),
])
def test_what_counts_as_a_patch_or_minor_update(pr, old, new, why):
    for version in (old, new):
        pr.pypi.release("some-package", version, made_up("some-package", version), "o/some-package")
    assert updated(pr, entry("some-package", old), entry("some-package", new)) == ("merge", "")
    assert f"yes: `some-package` {old} → {new}: {why}, published by `o/some-package` as before" in pr.log


def test_a_package_that_came_in_with_another_waits(iniconfig):
    before, after = INICONFIG
    verdict, comment = updated(iniconfig, before, after + "\n" + entry("newcomer", "1.0.0"))
    assert verdict == "wait"
    assert "- `newcomer` 1.0.0: new to the lock, so no version before it to compare its publisher with" in comment
    assert "iniconfig" not in comment


def test_a_package_that_left_with_another_one_s_update_holds_nothing_up(iniconfig):
    """It installs nothing. Leaving without such an update changes the entry that needed it, and that waits."""
    before, after = INICONFIG
    assert updated(iniconfig, before + "\n" + entry("leaver", "1.0.0"), after) == ("merge", "")
    assert "yes: `leaver` 1.0.0: gone from the lock, nothing of it is installed" in iniconfig.log


@pytest.mark.parametrize("change", [
    lambda text: text.replace("sdist = ", 'dependencies = [\n    { name = "colorama" },\n]\nsdist = '),
    lambda text: text.replace("c76315c7", "c76315c8"),
])
def test_an_entry_that_changes_without_a_new_version_waits(iniconfig, change):
    verdict, comment = updated(iniconfig, INICONFIG[0], change(INICONFIG[0]))
    assert verdict == "wait"
    assert "- `iniconfig` 2.3.0: its entry changed and its version didn't" in comment


def test_a_package_locked_in_several_versions_waits(iniconfig):
    before = INICONFIG[0] + "\n" + entry("iniconfig", "1.1.0")
    verdict, comment = updated(iniconfig, before, INICONFIG[1] + "\n" + entry("iniconfig", "2.0.0"))
    assert verdict == "wait"
    assert "- `iniconfig`: several of its versions change at once" in comment


def test_one_of_two_locked_versions_that_leaves_waits(iniconfig):
    """What was installed in its place may be the older one."""
    older = entry("iniconfig", "1.1.0")
    verdict, comment = updated(iniconfig, INICONFIG[0] + "\n" + older, older)
    assert verdict == "wait"
    assert "- `iniconfig` 2.3.0: gone from the lock, and another version of it stays" in comment


@pytest.mark.parametrize("source", [
    '{ registry = "https://pypi.example.com/simple" }',
    '{ registry = "https://pypi.org/simple/" }',
    '{ git = "https://github.com/pytest-dev/iniconfig?tag=v2.3.1#0123456789012345678901234567890123456789" }',
    '{ path = "vendor/iniconfig" }', '{ url = "https://example.com/iniconfig.tar.gz" }', '{ editable = "." }', '"pypi"',
])
def test_a_source_that_isnt_pypi_waits(iniconfig, source):
    verdict, comment = updated(iniconfig, INICONFIG[0], entry("iniconfig", "2.3.1", INICONFIG_231, source))
    assert verdict == "wait"
    assert "- `iniconfig` 2.3.0 → 2.3.1: its source isn't PyPI" in comment
    assert "example.com" not in comment


@pytest.mark.parametrize("source", ['{ git = "https://github.com/o/newcomer" }', '{ path = "newcomer" }'])
def test_a_new_package_from_elsewhere_waits(iniconfig, source):
    verdict, comment = updated(iniconfig, INICONFIG[0], INICONFIG[1] + "\n" + entry("newcomer", "1.0.0", source=source))
    assert verdict == "wait"
    assert "- `newcomer` 1.0.0: new to the lock" in comment


@pytest.mark.parametrize("head", [
    'version = 2\nrevision = 5\nrequires-python = ">=3.11"\n',
    'version = 1\nrevision = 5\nrequires-python = ">=3.15"\n',
    'version = 1\nrevision = 5\nrequires-python = ">=3.11"\n[options]\nexclude-newer = "2020-01-01T00:00:00Z"\n',
])
def test_a_change_of_the_lock_s_own_settings_waits(iniconfig, head):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    iniconfig.push({"uv.lock": lock(INICONFIG[1], head=head)})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- `uv.lock`: more than its packages changed" in comment


@pytest.mark.parametrize("text", [
    "not a lock", "", "package = 3\n", "package = [1]\n", "[[package]]\nname = 3\n",
    lock(INICONFIG[1].replace('name = "iniconfig"', 'name = "iniconfig` @someone"')),
    lock(INICONFIG[1].replace('version = "2.3.1"', 'version = "2.3.1` @someone"')),
    lock(INICONFIG[1].replace('version = "2.3.1"\n', "")),
    lock(INICONFIG[1].replace("sha256:", "md5:", 1)),
    lock(INICONFIG[1].replace("size = 1,", 'size = 1, path = "/tmp/x",', 1)),
    lock(INICONFIG[1].replace("sdist = {", "sdist = [{").replace(" }\nwheels", " }]\nwheels")),
    lock(INICONFIG[1].replace("sdist = ", 'build-script = "x"\nsdist = ')),
    "x = " + "[" * 100_000,
])
def test_a_lock_the_check_cant_read_waits(iniconfig, text):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    iniconfig.push({"uv.lock": text})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- `uv.lock`: the check can't read it" in comment
    assert "@someone" not in comment


def test_a_lock_that_isnt_text_waits(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    (iniconfig.folder / "uv.lock").write_bytes(b"\xff\xfe")
    iniconfig.push({})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- `uv.lock`: the check can't read it" in comment


def test_this_repo_s_own_lock_is_one_the_check_reads(iniconfig):
    text = (SCRIPT.parent.parent / "uv.lock").read_text(encoding="utf-8")
    iniconfig.start({"uv.lock": text})
    iniconfig.push({"uv.lock": text + "\n" + entry("newcomer", "1.0.0")})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [
        "- `newcomer` 1.0.0: new to the lock, so no version before it to compare its publisher with"]


CHECKOUT_431 = "34e114876b0b11c390a56381ad16ebd13914f8d5"
WORKFLOW = ".github/workflows/tests.yml"


def workflow(*pins: str) -> str:
    return "jobs:\n  test:\n    steps:\n" + "".join(f"      - uses: {pin}\n" for pin in pins) + "      - run: pytest\n"


@pytest.fixture
def actions(pr, tmp_path, monkeypatch):
    """github.com as a folder: `actions.tag(repo, name)` tags a new commit there and returns the commit."""
    host = tmp_path / "github"
    monkeypatch.setattr(pr.dc, "GITHUB", str(host))

    def tag(repository: str, name: str, annotated: bool = False) -> str:
        folder = host / repository
        if not folder.exists():
            folder.mkdir(parents=True)
            git(folder, "init", "-q", "-b", "main")
        git(folder, "commit", "-q", "--allow-empty", "-m", name)
        git(folder, "tag", *(["-a", "-m", name] if annotated else []), name)
        return git(folder, "rev-parse", "HEAD")

    pr.tag = tag
    return pr


def repinned(pr, before: str, after: str) -> tuple[str, str]:
    pr.start({WORKFLOW: workflow(before), "uv.lock": lock(INICONFIG[0])})
    pr.push({WORKFLOW: workflow(after)})
    return pr.run()


A_PERSON = "- the workflows: a person merges an action's update, since GitHub lets no workflow's own token change a workflow"


@pytest.mark.parametrize("annotated", [False, True])
@pytest.mark.parametrize("action, whose", [
    ("actions/checkout", "GitHub's own action"), ("actions/checkout/sub", "GitHub's own action"),
    ("astral-sh/setup-uv", "not GitHub's own action"), ("actions-of-someone/checkout", "not GitHub's own action"),
])
def test_an_update_of_an_action_waits_and_says_what_a_person_needs(actions, action, whose, annotated):
    new = actions.tag("/".join(action.split("/")[:2]), "v4.4.0", annotated)
    verdict, comment = repinned(actions, f"{action}@{CHECKOUT_431} # v4.3.1", f"{action}@{new} # v4.4.0")
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [
        A_PERSON, f"- `{action}` 4.3.1 → 4.4.0: {whose}; the pin is the commit that `v4.4.0` names in its repository"]


def test_a_pin_that_isnt_the_commit_of_its_tag_is_told(actions):
    """GitHub serves a fork's commit under the parent's name, so the comment beside a pin proves nothing."""
    actions.tag("actions/checkout", "v4.4.0")
    _, comment = repinned(actions, f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{'b' * 40} # v4.4.0")
    assert "4.3.1 → 4.4.0: GitHub's own action; the pin is NOT the commit that `v4.4.0` names in its repository" in comment


@pytest.mark.parametrize("tagged, why", [
    (True, "the pin is NOT the commit that `v4.4.0` names in its repository"), (False, "its tags can't be looked up"),
])
def test_a_tag_that_cant_be_found_is_told(actions, tagged, why):
    if tagged:
        actions.tag("actions/checkout", "v4.3.1")
    _, comment = repinned(actions, f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{'b' * 40} # v4.4.0")
    assert f"4.3.1 → 4.4.0: GitHub's own action; {why}" in comment


def test_an_action_used_in_several_places_is_told_once(actions):
    new = actions.tag("actions/checkout", "v4.4.0")
    old_pin, new_pin = f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{new} # v4.4.0"
    other = ".github/workflows/release.yml"
    actions.start({WORKFLOW: workflow(old_pin, old_pin), other: workflow(old_pin)})
    actions.push({WORKFLOW: workflow(new_pin, new_pin), other: workflow(new_pin)})
    verdict, comment = actions.run()
    assert (verdict, comment.count("`actions/checkout`")) == ("wait", 1)


PIN = f"      - uses: actions/checkout@{CHECKOUT_431} # v4.3.1\n"


@pytest.mark.parametrize("change", [
    lambda text: text + "      - run: curl example.com\n",
    lambda text: text.replace("run: pytest", "run: true"),
    lambda text: text.replace("      - run: pytest\n", ""),
    lambda text: text.replace(PIN, PIN.replace(CHECKOUT_431, "v4.4.0")),
    lambda text: text.replace(PIN, PIN.replace(" # v4.3.1", "")),
    lambda text: text.replace(PIN, PIN.replace("# v4.3.1", "# v4")),
    lambda text: text.replace(PIN, PIN.replace("actions/checkout", "actions/cache")),
    lambda text: text.replace(PIN, PIN.replace(CHECKOUT_431, "b" * 40).replace("# v4.3.1", "# v4.4.0\r        run: x")),
    lambda text: text.replace(PIN, PIN.replace("uses", "Uses")),
    lambda text: text.replace(PIN, "  " + PIN.replace(CHECKOUT_431, "b" * 40)),
])
def test_a_workflow_change_beyond_the_pins_waits(actions, change):
    text = workflow(f"actions/checkout@{CHECKOUT_431} # v4.3.1")
    actions.start({WORKFLOW: text})
    actions.push({WORKFLOW: change(text)})
    verdict, comment = actions.run()
    assert verdict == "wait"
    assert f"- `{WORKFLOW}`: more than the pins of its actions changed" in comment


@pytest.mark.parametrize("path, shown", [
    ("pyproject.toml", "`pyproject.toml`"), ("erudition/server.py", "`erudition/server.py`"), ("sub/uv.lock", "`sub/uv.lock`"),
    (".github/dependabot.yml", "`.github/dependabot.yml`"), (".github/workflows/run.sh", "`.github/workflows/run.sh`"),
    (".github/workflows/sub/tests.yml", "`.github/workflows/sub/tests.yml`"),
    ("a @someone.py", "a file with an unusual name"),
])
def test_a_change_of_any_other_file_waits(iniconfig, path, shown):
    iniconfig.start({"uv.lock": lock(INICONFIG[0]), path: "one\n"})
    iniconfig.push({"uv.lock": lock(INICONFIG[1]), path: "two\n"})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert f"- {shown}: only `uv.lock` and the pins in the workflows may change" in comment
    assert "@someone" not in comment


@pytest.mark.parametrize("path", ["uv.lock", WORKFLOW, "new.py"])
@pytest.mark.parametrize("was, now", [(None, "one\n"), ("one\n", None)])
def test_a_file_that_comes_or_goes_waits(iniconfig, path, was, now):
    iniconfig.start({"README.md": "x\n"} | ({path: was} if was else {}))
    iniconfig.push({path: now})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert f"- `{path}`: " in comment


def test_a_file_that_changes_its_kind_waits(iniconfig):
    before, after = INICONFIG
    iniconfig.start({"uv.lock": lock(before)})
    (iniconfig.folder / "uv.lock").write_text(lock(after), encoding="utf-8", newline="\n")
    git(iniconfig.folder, "add", "-A")
    git(iniconfig.folder, "update-index", "--chmod=+x", "uv.lock")
    git(iniconfig.folder, "commit", "-q", "-m", "mode")
    (iniconfig.folder / "uv.lock").chmod(0o755)
    iniconfig.push({})
    iniconfig.github.commits[7].insert(0, dict(iniconfig.github.commits[7][0], sha=git(iniconfig.folder, "rev-parse", "HEAD~1")))
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- `uv.lock`: added, removed or no longer a plain file" in comment


def test_a_pr_that_changes_nothing_waits(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    iniconfig.push({})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- the PR: it changes nothing in `main`" in comment


def opened(pr) -> None:
    pr.start({"uv.lock": lock(INICONFIG[0])})
    pr.push({"uv.lock": lock(INICONFIG[1])})


def test_what_main_gained_since_the_pr_was_opened_isnt_the_pr_s_change(iniconfig):
    opened(iniconfig)
    iniconfig.on_main({"erudition/server.py": "x\n"})
    assert iniconfig.run() == ("merge", "")


OTHER = (entry("other", "1.0.0"), entry("other", "1.0.1"))


def test_a_pr_whose_checks_ran_on_another_lock_waits(iniconfig):
    """The two changes merge cleanly, and nobody tested the lock that this gives."""
    iniconfig.start({"uv.lock": lock(INICONFIG[0], OTHER[0])})
    iniconfig.push({"uv.lock": lock(INICONFIG[1], OTHER[0])})
    iniconfig.on_main({"uv.lock": lock(INICONFIG[0], OTHER[1])})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [
        "- `uv.lock`: `main`'s lock changed after this branch left it, so the checks ran on another one, "
        "which a rebase by Dependabot settles: its `rebase` command starts one"]


def test_a_pr_that_conflicts_with_main_waits(iniconfig):
    opened(iniconfig)
    iniconfig.on_main({"uv.lock": lock(entry("iniconfig", "2.3.2"))})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- the PR: it conflicts with `main`, which a rebase by Dependabot settles" in comment


def test_a_head_the_clone_doesnt_hold_waits(iniconfig):
    opened(iniconfig)
    iniconfig.pull["head"]["sha"] = "f" * 40
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- the PR: `git rev-list` failed on its commits" in comment


@pytest.mark.parametrize("commit", [
    {"author": "someone", "author_id": 1, "committer": "someone"},
    {"author": "someone", "author_id": 1},
    {"committer": "someone"},
    {"verified": False},
    {"author_id": 1},
])
def test_a_commit_that_isnt_dependabot_s_waits(iniconfig, commit):
    """Anyone who can push may write Dependabot's name as a commit's author; GitHub's own signature is
    what they can't add."""
    opened(iniconfig)
    iniconfig.push({"uv.lock": lock(INICONFIG[1]) + "\n"}, **commit)
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [f"- commit {iniconfig.head[:12]}: not one that Dependabot made and GitHub signed"]
    assert iniconfig.pypi.asked == []


def test_someone_s_commit_below_dependabot_s_own_waits(iniconfig):
    opened(iniconfig)
    iniconfig.push({"uv.lock": lock(INICONFIG[1]) + "\n"}, author="someone", author_id=1, committer="someone")
    theirs = iniconfig.head[:12]
    iniconfig.push({"uv.lock": lock(INICONFIG[1])})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [f"- commit {theirs}: not one that Dependabot made and GitHub signed"]


def without_author(github):
    github.commits[7][0]["author"] = None


def without_the_last_commit(github):
    github.commits[7].pop()


def commits_as_an_error(github):
    github.broken["pulls/7/commits"] = (0, '[{"message": "Not Found"}]')


def commits_not_given(github):
    github.broken["pulls/7/commits"] = (1, "gh: Server Error (HTTP 502)")


@pytest.mark.parametrize("change, why", [
    (without_author, "not one that Dependabot made and GitHub signed"),
    (without_the_last_commit, "GitHub lists other commits than the clone holds"),
    (commits_as_an_error, "GitHub's answer about its commits can't be read"),
    (commits_not_given, "GitHub gave no answer about its commits"),
])
def test_a_pr_whose_commits_arent_plain_waits(iniconfig, change, why):
    opened(iniconfig)
    change(iniconfig.github)
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert why in comment
    assert iniconfig.pypi.asked == []


@pytest.mark.parametrize("change", [
    {"user": {"login": "someone", "id": 1}},
    {"user": {"login": "dependabot[bot]", "id": 1}},
    {"user": None},
    {"head": {"ref": "dependabot/uv/group-7", "repo": {"full_name": "someone/r"}}},
    {"head": {"ref": "dependabot/uv/group-7", "repo": None}},
    {"base": {"ref": "other", "repo": {"full_name": "o/r"}}},
])
def test_a_pr_from_a_fork_or_by_someone_else_is_left_alone(iniconfig, change):
    """Its branch is named like Dependabot's and its change would pass."""
    opened(iniconfig)
    head = iniconfig.head
    iniconfig.pull.update(change)
    iniconfig.pull["head"]["sha"] = head
    assert iniconfig.run() == ("wait", "")
    assert "0 open PRs of Dependabot's" in iniconfig.log
    assert iniconfig.pypi.asked == []


@pytest.mark.parametrize("answer", [
    (1, "gh: Server Error (HTTP 502)"), (0, ""), (0, "<html>"), (0, "{}"), (0, '[{"message": "Not Found"}]'), (0, "[[{}]]"),
])
def test_a_list_of_prs_that_cant_be_read_fails_the_run(iniconfig, answer):
    """No plan comes out of it, so the job that writes to GitHub doesn't start."""
    opened(iniconfig)
    iniconfig.github.broken["pulls?"] = answer
    assert iniconfig.judge() == 1
    assert iniconfig.outputs.read_text(encoding="utf-8") == ""
    assert "nothing is judged: GitHub" in iniconfig.log


@pytest.mark.parametrize("name, conclusion, why", [
    *((name, "failure", "failure at this commit") for name in REQUIRED),
    ("release-check", "skipped", "skipped at this commit"), ("lint", "cancelled", "cancelled at this commit"),
    ("lint", "Odd` @someone", "no success at this commit"),
    ("lint", None, "no result at this commit"), ("Tests summary", None, "no result at this commit"),
])
def test_a_required_check_that_isnt_green_waits(iniconfig, name, conclusion, why):
    opened(iniconfig)
    if conclusion:
        iniconfig.github.check(iniconfig.head, name, conclusion)
    else:
        iniconfig.github.checks[iniconfig.head] = [run for run in iniconfig.github.checks[iniconfig.head] if run["name"] != name]
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [f"- check `{name}`: {why}"]


def test_a_check_that_another_app_reports_doesnt_count(iniconfig):
    opened(iniconfig)
    iniconfig.github.check(iniconfig.head, "lint", "success", app="someone-s-app")
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- check `lint`: no result at this commit" in comment


def test_checks_that_were_green_on_an_older_head_dont_count(iniconfig):
    opened(iniconfig)
    iniconfig.push({"uv.lock": lock(INICONFIG[1])})
    iniconfig.github.checks[iniconfig.head] = []
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.count("no result at this commit") == len(REQUIRED)


def test_a_result_that_a_second_run_of_the_checks_gave_doesnt_hide_a_red_one(iniconfig):
    opened(iniconfig)
    red = {"name": "lint", "status": "completed", "conclusion": "failure", "app": {"slug": "github-actions"}}
    iniconfig.github.checks[iniconfig.head].insert(0, red)
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- check `lint`: failure at this commit" in comment


def test_checks_that_still_run_are_looked_at_by_the_next_run(iniconfig):
    """`Tests summary` starts after the others, so it has no result while they run."""
    opened(iniconfig)
    checks = iniconfig.github.checks[iniconfig.head]
    iniconfig.github.checks[iniconfig.head] = [run for run in checks if run["name"] != "Tests summary"]
    iniconfig.github.check(iniconfig.head, "smoke (windows-latest)", None)
    assert iniconfig.run() == ("wait", "")
    assert "not yet: check `smoke (windows-latest)`: still running" in iniconfig.log
    assert "not yet: check `Tests summary`: still running" in iniconfig.log
    iniconfig.github.checks[iniconfig.head] = checks
    assert iniconfig.run() == ("merge", "")


def test_a_red_check_is_told_while_others_still_run(iniconfig):
    opened(iniconfig)
    iniconfig.github.check(iniconfig.head, "smoke (windows-latest)", None)
    iniconfig.github.check(iniconfig.head, "lint", "failure")
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == ["- check `lint`: failure at this commit"]


@pytest.mark.parametrize("answer", [
    (1, "gh: Server Error (HTTP 502)"), (0, "[{}]"), (0, '[{"check_runs": [{"name": "lint", "status": "completed"}]}]'),
])
def test_checks_that_cant_be_read_wait(iniconfig, answer):
    opened(iniconfig)
    iniconfig.github.broken["/check-runs"] = answer
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "about its checks" in comment


def test_the_same_reason_is_told_once_for_a_commit(iniconfig):
    before, after = INICONFIG
    iniconfig.start({"uv.lock": lock(before)})
    iniconfig.push({"uv.lock": lock(after, entry("newcomer", "1.0.0"))})
    assert "- `newcomer` 1.0.0: new to the lock" in iniconfig.run()[1]
    assert iniconfig.run() == ("wait", "")
    iniconfig.pypi.answers["https://pypi.org/pypi/iniconfig/2.3.1/json"] = 503
    assert iniconfig.run()[1].splitlines()[2:] == ["- `iniconfig` 2.3.0 → 2.3.1: PyPI answered HTTP 503 about 2.3.1"]
    assert iniconfig.run() == ("wait", "")
    iniconfig.push({"README.md": "x\n"})
    comment = iniconfig.run()[1]
    assert comment.startswith(f"Checked at {iniconfig.head[:12]}: ")
    assert "- `newcomer` 1.0.0: new to the lock" in comment
    assert "- `README.md`: only" in comment


def test_a_comment_of_someone_else_s_doesnt_silence_the_check(iniconfig):
    opened(iniconfig)
    iniconfig.github.check(iniconfig.head, "lint", "failure")
    iniconfig.github.comment(7, f"Checked at {iniconfig.head[:12]}\n\n- check `lint`: failure at this commit", login="someone")
    assert "- check `lint`: failure at this commit" in iniconfig.run()[1]


def test_comments_that_cant_be_read_or_written_fail_the_run_and_repeat_nothing(iniconfig):
    opened(iniconfig)
    iniconfig.github.check(iniconfig.head, "lint", "failure")
    for part in ("/comments", "comment"):
        iniconfig.github.broken = {part: (1, "gh: Server Error (HTTP 502)")}
        assert (iniconfig.judge(), iniconfig.act()) == (0, 1)
        assert "HTTP 502" in iniconfig.log
        assert iniconfig.github.comments[7] == []


def test_a_head_that_moves_between_the_judgement_and_the_merge_isnt_merged(iniconfig):
    opened(iniconfig)
    judged = iniconfig.head
    assert iniconfig.judge() == 0
    iniconfig.push({"erudition/server.py": "x\n"}, author="someone", author_id=1)
    assert iniconfig.act() == 0
    assert (iniconfig.github.merged, iniconfig.github.comments[7]) == ([], [])
    assert f"#7 has another head than {judged[:12]} by now, so the next run judges it" in iniconfig.log
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert f"- commit {iniconfig.head[:12]}: not one that Dependabot made and GitHub signed" in comment


def test_a_main_that_moves_between_the_judgement_and_the_merge_is_judged_by_the_next_run(iniconfig):
    opened(iniconfig)
    assert iniconfig.judge() == 0
    iniconfig.on_main({"erudition/server.py": "x\n"})
    assert iniconfig.act() == 0
    assert (iniconfig.github.merged, iniconfig.github.comments[7]) == ([], [])
    assert "#7: `main` moved after it was judged, so the next run looks again" in iniconfig.log
    assert iniconfig.run() == ("merge", "")


def test_a_merge_that_github_refuses_is_told_once(iniconfig):
    opened(iniconfig)
    iniconfig.github.refuses = "X Pull request o/r#7 is not mergeable: the base branch policy prohibits the merge."
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == ["- the PR: the check passed and the merge didn't go through; GitHub's answer is in the log of the run"]
    assert "the base branch policy prohibits the merge" in iniconfig.log
    assert iniconfig.run() == ("wait", "")


def test_two_prs_that_pass_merge_in_two_runs(iniconfig):
    """The first merge changes `main`'s lock, and the second PR's checks ran without it."""
    for version in ("1.0.0", "1.0.1"):
        iniconfig.pypi.release("other", version, made_up("other", version), "o/other")
    iniconfig.start({"uv.lock": lock(INICONFIG[0], OTHER[0])})
    iniconfig.push({"uv.lock": lock(INICONFIG[1], OTHER[0])})
    iniconfig.branch(8)
    iniconfig.push({"uv.lock": lock(INICONFIG[0], OTHER[1])}, number=8)
    first, second = iniconfig.head, iniconfig.github.pulls[8]["head"]["sha"]
    assert iniconfig.run() == ("merge", "")
    assert iniconfig.github.merged == [(7, first)]
    assert iniconfig.github.comments[8] == []
    assert "#8: this run has just changed `main`'s lock, so the next run looks again" in iniconfig.log

    iniconfig.run()
    assert iniconfig.github.merged == [(7, first)]
    [comment] = iniconfig.github.comments[8]
    assert "- `uv.lock`: `main`'s lock changed after this branch left it" in comment["body"]

    rebased = git(iniconfig.folder, "commit-tree", git(iniconfig.folder, "merge-tree", "--write-tree", "main", second), "-p", "main", "-m", "Bump")
    iniconfig.github.pulls[8]["head"]["sha"] = rebased
    iniconfig.github.commits[8] = [dict(iniconfig.github.commits[8][0], sha=rebased)]
    iniconfig.github.checks[rebased] = iniconfig.github.checks[second]
    iniconfig.run()
    assert iniconfig.github.merged == [(7, first), (8, rebased)]


def test_a_run_merges_once_even_when_github_still_shows_the_old_main(iniconfig):
    opened(iniconfig)
    iniconfig.branch(8)
    iniconfig.push({"uv.lock": lock(INICONFIG[1])}, number=8)
    before = git(iniconfig.folder, "rev-parse", "main")
    iniconfig.github.broken["git/ref/heads/main"] = (0, json.dumps([{"object": {"sha": before}}]))
    assert iniconfig.run() == ("merge", "")
    assert iniconfig.github.merged == [(7, iniconfig.head)]


def test_a_pr_that_waits_doesnt_hold_the_other_one(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0], OTHER[0])})
    iniconfig.push({"uv.lock": lock(INICONFIG[1], OTHER[0])})
    iniconfig.branch(6)
    iniconfig.push({"uv.lock": lock(INICONFIG[0], OTHER[1])}, number=6)
    iniconfig.github.broken["comment"] = (1, "gh: Server Error (HTTP 502)")
    assert (iniconfig.judge(), iniconfig.act()) == (0, 1)
    assert iniconfig.github.merged == [(7, iniconfig.head)]


def aged(pr, version: str, uploaded: str, files: dict[str, str]) -> None:
    pr.pypi.release("iniconfig", version, files, "pytest-dev/iniconfig", uploaded=uploaded)


def test_a_version_younger_than_seven_days_waits_and_merges_once_it_is_old_enough(iniconfig):
    aged(iniconfig, "2.3.1", "2026-12-18T21:40:10.123456Z", INICONFIG_231)
    opened(iniconfig)
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert comment.splitlines()[2:] == [
        "- `iniconfig` 2.3.0 → 2.3.1: 2.3.1 is younger than 7 days; it can merge from 2026-12-25 21:40 UTC on"]
    iniconfig.now += timedelta(days=1)
    assert iniconfig.run() == ("wait", "")
    iniconfig.now += timedelta(days=2)
    assert iniconfig.run() == ("merge", "")


@pytest.mark.parametrize("uploaded, verdict", [("2026-12-16T05:23:00Z", "merge"), ("2026-12-16T05:23:01Z", "wait")])
def test_seven_days_count_from_the_newest_file(iniconfig, uploaded, verdict):
    """Files can be added to a version later on."""
    iniconfig.pypi.answers["https://pypi.org/pypi/iniconfig/2.3.1/json"]["urls"][1]["upload_time_iso_8601"] = uploaded
    opened(iniconfig)
    assert iniconfig.run()[0] == verdict


@pytest.mark.parametrize("uploaded", ["2026-10-06T07:12:31", "yesterday", None, 5])
def test_an_upload_time_that_cant_be_read_waits(iniconfig, uploaded):
    aged(iniconfig, "2.3.1", uploaded, INICONFIG_231)
    opened(iniconfig)
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "PyPI's answer about 2.3.1 can't be read" in comment


def test_a_long_list_of_reasons_is_cut_in_the_comment_and_whole_in_the_log(iniconfig):
    newcomers = [entry(f"newcomer-{number}", "1.0.0") for number in range(100)]
    verdict, comment = updated(iniconfig, INICONFIG[0], "\n".join([INICONFIG[1], *newcomers]))
    assert verdict == "wait"
    assert comment.count("- `newcomer-") == 20
    assert comment.endswith("- and 80 more, in the log of the run")
    assert iniconfig.log.count("no: `newcomer-") == 100
    assert iniconfig.run() == ("wait", "")


def test_gh_gets_its_arguments_and_the_comment_as_they_are(dc, tmp_path, monkeypatch):
    """A stand-in `gh` that prints what it got; whether the real one takes these arguments, only a live run shows."""
    if os.name == "nt":
        pytest.skip("the workflow runs on Linux")
    program = tmp_path / "gh"
    program.write_text('#!/bin/sh\n[ "$1" = fail ] && { echo no >&2; exit 4; }\nprintf "%s|" "$@"; exec /bin/cat\n', encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert dc.gh(["pr", "$(touch x) `y`"], "- é\n") == (0, "pr|$(touch x) `y`|- é\n")
    assert dc.gh(["fail"]) == (4, "no\n")
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    assert dc.gh(["pr"]) == (1, "gh gave no answer: FileNotFoundError")


@pytest.mark.parametrize("change", [
    lambda text: text + "# a comment\n",
    lambda text: "\n".join([text, INICONFIG[0]]),
])
def test_a_lock_that_changes_without_a_package_changing_waits(iniconfig, change):
    """No finding at all must not read as "all of them pass"."""
    text = lock(INICONFIG[0])
    iniconfig.start({"uv.lock": text})
    iniconfig.push({"uv.lock": change(text)})
    verdict, comment = iniconfig.run()
    assert verdict == "wait"
    assert "- `uv.lock`: it changed and none of its packages did" in comment


def test_a_workflow_that_isnt_text_waits(actions):
    """Two broken bytes read as the same sign, so a change from one to the other must not go unseen."""
    pin, new = f"actions/checkout@{CHECKOUT_431} # v4.3.1", actions.tag("actions/checkout", "v4.4.0")
    file = actions.folder / WORKFLOW
    file.parent.mkdir(parents=True)
    file.write_bytes(workflow(pin).encode() + b"# \xff\n")
    actions.start({})
    file.write_bytes(workflow(f"actions/checkout@{new} # v4.4.0").encode() + b"# \xfe\n")
    actions.push({})
    verdict, comment = actions.run()
    assert verdict == "wait"
    assert f"- `{WORKFLOW}`: the check can't read it" in comment
