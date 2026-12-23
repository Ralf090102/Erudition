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
