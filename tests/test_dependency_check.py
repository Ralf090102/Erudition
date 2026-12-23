"""scripts/dependency_check.py: may a Dependabot PR merge by itself?

Each test builds the PR in a temp git repo and gives the script GitHub's answers as files. PyPI is an
opener that plays answers recorded from pypi.org on 2026-12-23, and github.com is a local folder of
repos, so nothing here proves that either still answers in this shape."""

import importlib.util
import io
import json
import subprocess
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "dependency_check.py"
GIT_ENV_ARGS = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
REGISTRY = '{ registry = "https://pypi.org/simple" }'
REQUIRED = ["lint", "bootstrap-smoke", "smoke (ubuntu-latest)", "smoke (windows-latest)", "release-check", "Tests summary"]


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

    def release(self, name: str, version: str, files: dict[str, str], repository: str | None = None, kind: str = "GitHub"):
        """PyPI's answers about one release: its files, and who published each of them."""
        names = {url: url.rsplit("/", 1)[1] for url in files}
        self.answers[f"https://pypi.org/pypi/{name}/{version}/json"] = {
            "info": {"name": name, "version": version},
            "urls": [{"filename": names[url], "url": url, "digests": {"sha256": digest}} for url, digest in files.items()]}
        for filename in names.values() if repository else ():
            self.answers[f"https://pypi.org/integrity/{name}/{version}/{filename}/provenance"] = {
                "version": 1,
                "attestation_bundles": [{"attestations": [{"version": 1}], "publisher": {
                    "environment": "pypi-upload", "kind": kind, "repository": repository, "workflow": "test.yml"}}]}


class PullRequest:
    """A repo with `main` and Dependabot's branch, and what GitHub answers about the PR."""

    def __init__(self, dc, folder: Path, outputs: Path, capsys) -> None:
        self.dc, self.folder, self.outputs, self.capsys = dc, folder, outputs, capsys
        self.pypi = PyPI()
        self.commits: list[dict] = []
        self.pull = {"number": 7, "state": "open", "user": {"login": "dependabot[bot]", "id": 49699333, "type": "Bot"},
                     "base": {"ref": "main", "repo": {"full_name": "o/r"}}, "head": {"repo": {"full_name": "o/r"}}}
        self.branch = {"protected": True, "protection": {"enabled": True, "required_status_checks": {
            "enforcement_level": "everyone", "contexts": REQUIRED, "checks": []}}}
        self.rules: list[dict] = []

    def write(self, files: dict[str, str | None]) -> None:
        for name, text in files.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink() if text is None else path.write_text(text, encoding="utf-8", newline="\n")
        git(self.folder, "add", "-A")

    def start(self, files: dict[str, str | None]) -> None:
        self.write(files)
        git(self.folder, "commit", "-q", "-m", "base")
        self.base = git(self.folder, "rev-parse", "HEAD")
        git(self.folder, "switch", "-q", "-c", "dependabot/uv/small")

    def push(self, files: dict[str, str | None], author: str = "dependabot[bot]", author_id: int = 49699333,
             committer: str = "web-flow", verified: bool = True) -> None:
        self.write(files)
        git(self.folder, "commit", "-q", "--allow-empty", "-m", "Bump the small group")
        self.head = git(self.folder, "rev-parse", "HEAD")
        self.commits.append({"sha": self.head, "author": {"login": author, "id": author_id}, "committer": {"login": committer},
                             "commit": {"verification": {"verified": verified, "reason": "valid" if verified else "unsigned"}}})

    def judge(self) -> tuple[str, str]:
        """The verdict and the comment, as the workflow's next job gets them."""
        facts = self.outputs.parent / "facts"
        facts.mkdir(exist_ok=True)
        self.pull["head"]["sha"] = self.pull["head"].get("sha") or self.head
        for name, answer in (("pull", self.pull), ("commits", self.commits), ("branch", self.branch), ("rules", self.rules)):
            (facts / f"{name}.json").write_text(json.dumps(answer), encoding="utf-8")
        self.outputs.write_text("", encoding="utf-8")
        code = self.dc.main(["--base", self.base, "--head", self.head, "--facts", str(facts)], opener=self.pypi)
        self.log = self.capsys.readouterr().out
        assert code == 0
        first, _, rest = self.outputs.read_text(encoding="utf-8").partition("\n")
        opening, _, body = rest.partition("\n")
        assert opening.startswith("comment<<")
        comment, _, after = body.partition(f"\n{opening.removeprefix('comment<<')}\n")
        assert after == ""
        return first.removeprefix("verdict="), comment


@pytest.fixture
def pr(dc, tmp_path, tmp_path_factory, monkeypatch, capsys):
    assert Path.home().is_relative_to(tmp_path_factory.getbasetemp())
    folder = tmp_path / "work"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    monkeypatch.chdir(folder)
    outputs = tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return PullRequest(dc, folder, outputs, capsys)


def updated(pr, before: str, after: str) -> tuple[str, str]:
    pr.start({"uv.lock": lock(before), "pyproject.toml": "x\n"})
    pr.push({"uv.lock": lock(after)})
    return pr.judge()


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
    verdict, comment = iniconfig.judge()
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
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- `uv.lock`: the check can't read it" in comment
    assert "@someone" not in comment


def test_a_lock_that_isnt_text_waits(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    (iniconfig.folder / "uv.lock").write_bytes(b"\xff\xfe")
    iniconfig.push({})
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- `uv.lock`: the check can't read it" in comment


def test_this_repo_s_own_lock_is_one_the_check_reads(iniconfig):
    text = (SCRIPT.parent.parent / "uv.lock").read_text(encoding="utf-8")
    iniconfig.start({"uv.lock": text})
    iniconfig.push({"uv.lock": text + "\n" + entry("newcomer", "1.0.0")})
    verdict, comment = iniconfig.judge()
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
    return pr.judge()


@pytest.mark.parametrize("annotated", [False, True])
@pytest.mark.parametrize("path", ["", "/sub"])
def test_an_update_of_github_s_own_action_merges(actions, annotated, path):
    new = actions.tag("actions/checkout", "v4.4.0", annotated)
    verdict = repinned(actions, f"actions/checkout{path}@{CHECKOUT_431} # v4.3.1", f"actions/checkout{path}@{new} # v4.4.0")
    assert verdict == ("merge", "")
    assert f"yes: `actions/checkout{path}` 4.3.1 → 4.4.0: a minor update of GitHub's own action" in actions.log


def test_an_update_of_someone_else_s_action_waits(actions):
    new = actions.tag("astral-sh/setup-uv", "v10.4.3")
    verdict, comment = repinned(actions, f"astral-sh/setup-uv@{'a' * 40} # v10.4.2", f"astral-sh/setup-uv@{new} # v10.4.3")
    assert verdict == "wait"
    assert "- `astral-sh/setup-uv` 10.4.2 → 10.4.3: an action that isn't GitHub's own" in comment


def test_a_major_update_of_github_s_own_action_waits(actions):
    new = actions.tag("actions/checkout", "v5.0.0")
    verdict, comment = repinned(actions, f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{new} # v5.0.0")
    assert verdict == "wait"
    assert "- `actions/checkout` 4.3.1 → 5.0.0: a major update" in comment


def test_a_pin_that_isnt_the_commit_of_its_tag_waits(actions):
    """GitHub serves a fork's commit under the parent's name, so the comment beside a pin proves nothing."""
    actions.tag("actions/checkout", "v4.4.0")
    verdict, comment = repinned(actions, f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{'b' * 40} # v4.4.0")
    assert verdict == "wait"
    assert "- `actions/checkout` 4.3.1 → 4.4.0: the pin isn't the commit that `v4.4.0` names" in comment


@pytest.mark.parametrize("tagged", [False, True])
def test_a_tag_that_cant_be_looked_up_waits(actions, tagged):
    if tagged:
        actions.tag("actions/checkout", "v4.3.1")
    verdict, comment = repinned(actions, f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{'b' * 40} # v4.4.0")
    assert verdict == "wait"
    assert ("the pin isn't the commit that `v4.4.0` names" if tagged else "its tags can't be looked up") in comment


def test_an_action_used_in_several_places_is_judged_once(actions):
    new = actions.tag("actions/checkout", "v4.4.0")
    old_pin, new_pin = f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{new} # v4.4.0"
    other = ".github/workflows/release.yml"
    actions.start({WORKFLOW: workflow(old_pin, old_pin), other: workflow(old_pin)})
    actions.push({WORKFLOW: workflow(new_pin, new_pin), other: workflow(new_pin)})
    assert actions.judge() == ("merge", "")
    assert actions.log.count("`actions/checkout`") == 1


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
    verdict, comment = actions.judge()
    assert verdict == "wait"
    assert f"- `{WORKFLOW}`: more than the pins of its actions changed" in comment


def test_a_pin_whose_version_stays_waits(actions):
    verdict, comment = repinned(actions, f"actions/checkout@{CHECKOUT_431} # v4.3.1", f"actions/checkout@{'b' * 40} # v4.3.1")
    assert verdict == "wait"
    assert "- `actions/checkout` 4.3.1 → 4.3.1: not a newer version" in comment


@pytest.mark.parametrize("path, shown", [
    ("pyproject.toml", "`pyproject.toml`"), ("erudition/server.py", "`erudition/server.py`"), ("sub/uv.lock", "`sub/uv.lock`"),
    (".github/dependabot.yml", "`.github/dependabot.yml`"), (".github/workflows/run.sh", "`.github/workflows/run.sh`"),
    (".github/workflows/sub/tests.yml", "`.github/workflows/sub/tests.yml`"),
    ("a @someone.py", "a file with an unusual name"),
])
def test_a_change_of_any_other_file_waits(iniconfig, path, shown):
    iniconfig.start({"uv.lock": lock(INICONFIG[0]), path: "one\n"})
    iniconfig.push({"uv.lock": lock(INICONFIG[1]), path: "two\n"})
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert f"- {shown}: only `uv.lock` and the pins in the workflows may change" in comment
    assert "@someone" not in comment


@pytest.mark.parametrize("path", ["uv.lock", WORKFLOW, "new.py"])
@pytest.mark.parametrize("was, now", [(None, "one\n"), ("one\n", None)])
def test_a_file_that_comes_or_goes_waits(iniconfig, path, was, now):
    iniconfig.start({"README.md": "x\n"} | ({path: was} if was else {}))
    iniconfig.push({path: now})
    verdict, comment = iniconfig.judge()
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
    iniconfig.commits.insert(0, dict(iniconfig.commits[0], sha=git(iniconfig.folder, "rev-parse", "HEAD~1")))
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- `uv.lock`: added, removed or no longer a plain file" in comment


def test_a_pr_that_changes_nothing_waits(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    iniconfig.push({})
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- the PR: it changes no file" in comment


def test_what_main_gained_since_the_pr_was_opened_isnt_the_pr_s_change(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    iniconfig.push({"uv.lock": lock(INICONFIG[1])})
    git(iniconfig.folder, "switch", "-q", "main")
    iniconfig.write({"erudition/server.py": "x\n"})
    git(iniconfig.folder, "commit", "-q", "-m", "on main")
    iniconfig.base = git(iniconfig.folder, "rev-parse", "HEAD")
    assert iniconfig.judge() == ("merge", "")


def test_commits_the_clone_doesnt_hold_wait(iniconfig):
    iniconfig.start({"uv.lock": lock(INICONFIG[0])})
    iniconfig.push({"uv.lock": lock(INICONFIG[1])})
    iniconfig.base = "f" * 40
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- the PR: `git merge-base` failed on its commits" in comment


def opened(pr) -> None:
    pr.start({"uv.lock": lock(INICONFIG[0])})
    pr.push({"uv.lock": lock(INICONFIG[1])})


@pytest.mark.parametrize("commit", [
    {"author": "someone", "author_id": 1, "committer": "someone"},
    {"author": "someone", "author_id": 1},
    {"committer": "someone"},
    {"verified": False},
    {"author_id": 1},
])
def test_a_commit_that_isnt_dependabot_s_waits(iniconfig, commit):
    """Anyone who can push may write Dependabot's name as a commit's author; GitHub's own signature is
    what they can't add. The same rule holds before and after auto-merge was turned on: each head is judged."""
    opened(iniconfig)
    assert iniconfig.judge() == ("merge", "")
    iniconfig.push({"uv.lock": lock(INICONFIG[1]) + "\n"}, **commit)
    iniconfig.pull["head"]["sha"] = iniconfig.head
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert f"- commit {iniconfig.head[:12]}: not one that Dependabot made and GitHub signed" in comment
    assert "someone" not in comment


def without_author(pr):
    pr.commits[0]["author"] = None


def without_the_last_commit(pr):
    pr.commits.pop()


def with_another_head(pr):
    pr.pull["head"]["sha"] = "f" * 40


def by_someone_else(pr):
    pr.pull["user"] = {"login": "someone", "id": 1, "type": "User"}


def from_a_fork(pr):
    pr.pull["head"]["repo"]["full_name"] = "someone/r"


def from_a_deleted_fork(pr):
    pr.pull["head"]["repo"] = None


def onto_another_branch(pr):
    pr.pull["base"]["ref"] = "other"


def as_an_error(pr):
    pr.pull = {"message": "Not Found", "head": {"sha": None}}


def commits_as_an_error(pr):
    pr.commits = {"message": "Not Found"}


@pytest.mark.parametrize("change, shown", [
    (without_author, "not one that Dependabot made and GitHub signed"),
    (without_the_last_commit, "GitHub lists other commits than the clone holds"),
    (with_another_head, "its head moved while it was checked"),
    (by_someone_else, "it isn't Dependabot's"),
    (from_a_fork, "its branch isn't in this repository"),
    (from_a_deleted_fork, "GitHub's answer about it can't be read"),
    (onto_another_branch, "it doesn't go into `main`"),
    (as_an_error, "GitHub's answer about it can't be read"),
    (commits_as_an_error, "GitHub's answer about its commits can't be read"),
])
def test_a_pr_that_isnt_plainly_dependabot_s_waits(iniconfig, change, shown):
    opened(iniconfig)
    change(iniconfig)
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert shown in comment
    assert iniconfig.pypi.asked == []


def test_a_fact_that_was_never_fetched_waits(iniconfig, tmp_path):
    opened(iniconfig)
    iniconfig.judge()
    (tmp_path / "facts" / "commits.json").write_text("", encoding="utf-8")
    assert iniconfig.dc.main(["--base", iniconfig.base, "--head", iniconfig.head, "--facts", str(tmp_path / "facts")],
                             opener=iniconfig.pypi) == 0
    assert iniconfig.outputs.read_text(encoding="utf-8").count("verdict=wait") == 1


def required_by_a_ruleset(pr, contexts):
    pr.branch = {"protected": True, "protection": {"enabled": False, "required_status_checks": {
        "enforcement_level": "off", "contexts": [], "checks": []}}}
    pr.rules = [{"type": "deletion"}, {"type": "required_status_checks", "parameters": {
        "required_status_checks": [{"context": context} for context in contexts]}}]


def test_checks_that_a_ruleset_requires_count(iniconfig):
    opened(iniconfig)
    required_by_a_ruleset(iniconfig, REQUIRED)
    assert iniconfig.judge() == ("merge", "")


@pytest.mark.parametrize("missing", REQUIRED)
def test_a_check_that_main_doesnt_require_waits(iniconfig, missing):
    """`gh pr merge --auto` merges at once when nothing is left to wait for."""
    opened(iniconfig)
    required_by_a_ruleset(iniconfig, [name for name in REQUIRED if name != missing])
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert f"- `main`: it doesn't require `{missing}`, so nothing would hold the merge until that check is green" in comment


@pytest.mark.parametrize("branch, rules", [
    ({"message": "Not Found"}, []), ({}, {"message": "Not Found"}), ([], []),
    ({"protected": False, "protection": {"enabled": False, "required_status_checks": {
        "enforcement_level": "off", "contexts": REQUIRED}}}, []),
])
def test_a_main_that_requires_nothing_or_cant_be_read_waits(iniconfig, branch, rules):
    opened(iniconfig)
    iniconfig.branch, iniconfig.rules = branch, rules
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- `main`: " in comment


def test_a_long_list_of_reasons_is_cut_in_the_comment_and_whole_in_the_log(iniconfig):
    newcomers = [entry(f"newcomer-{number}", "1.0.0") for number in range(100)]
    verdict, comment = updated(iniconfig, INICONFIG[0], "\n".join([INICONFIG[1], *newcomers]))
    assert verdict == "wait"
    assert comment.count("- `newcomer-") == 40
    assert comment.endswith("- and 60 more, in the log of the run")
    assert iniconfig.log.count("no: `newcomer-") == 100


@pytest.mark.parametrize("change", [
    lambda text: text + "# a comment\n",
    lambda text: "\n".join([text, INICONFIG[0]]),
])
def test_a_lock_that_changes_without_a_package_changing_waits(iniconfig, change):
    """No finding at all must not read as "all of them pass"."""
    text = lock(INICONFIG[0])
    iniconfig.start({"uv.lock": text})
    iniconfig.push({"uv.lock": change(text)})
    verdict, comment = iniconfig.judge()
    assert verdict == "wait"
    assert "- `uv.lock`: it changed and none of its packages did" in comment


def test_a_workflow_that_isnt_text_waits(actions):
    """Two broken bytes read as the same sign, so a change from one to the other must not go unseen."""
    pin = f"actions/checkout@{CHECKOUT_431} # v4.3.1"
    actions.start({WORKFLOW: workflow(pin)})
    new = actions.tag("actions/checkout", "v4.4.0")
    for text, last in ((workflow(pin), b"# \xff\n"), (workflow(f"actions/checkout@{new} # v4.4.0"), b"# \xfe\n")):
        (actions.folder / WORKFLOW).write_bytes(text.encode() + last)
        git(actions.folder, "add", "-A")
        if last == b"# \xff\n":
            git(actions.folder, "commit", "-q", "-m", "base")
            actions.base = git(actions.folder, "rev-parse", "HEAD")
    actions.push({})
    verdict, comment = actions.judge()
    assert verdict == "wait"
    assert f"- `{WORKFLOW}`: the check can't read it" in comment
