"""Unit tests for erudition/manifest.py: the per-vault machine manifest and host keys."""

import re
import subprocess
import sys

import pytest

from erudition import manifest as manifest_module
from erudition.manifest import DEFAULT_MANIFEST_PATH, ManifestError, host_key, load_manifest, same_path_key


@pytest.fixture(autouse=True)
def _no_host_override(monkeypatch):
    monkeypatch.delenv("ERUDITION_HOST", raising=False)
    monkeypatch.setattr(manifest_module, "_macos_local_host_name", lambda: None)
    manifest_module.machine_name.cache_clear()
    yield
    manifest_module.machine_name.cache_clear()


@pytest.mark.parametrize(
    ("hostname", "expected"),
    [
        ("WinBox11", "winbox11"),
        ("Some-MacBook-Air.local", "some-macbook-air"),
        ("build-box.example.com", "build-box"),
    ],
)
def test_host_key_is_short_lowercase_hostname(monkeypatch, hostname, expected):
    monkeypatch.setattr(manifest_module.socket, "gethostname", lambda: hostname)
    assert host_key() == expected


# macOS reports a network-assigned hostname from gethostname(): the same Mac was
# `Some-MacBook-Air` on one network and `Mac.client20.example.com` on another,
# so its key flipped and bootstrap saw a new machine. LocalHostName stays put.


_REAL_LOCAL_HOST_NAME = manifest_module._macos_local_host_name


def _fake_scutil(monkeypatch, *, stdout="", returncode=0, raises=None):
    monkeypatch.setattr(manifest_module, "_macos_local_host_name", _REAL_LOCAL_HOST_NAME)
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if raises is not None:
            raise raises
        return subprocess.CompletedProcess(argv, returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(manifest_module.subprocess, "run", run)
    monkeypatch.setattr(manifest_module.sys, "platform", "darwin")
    return calls


def test_macos_key_stays_put_when_the_network_renames_the_host(monkeypatch):
    _fake_scutil(monkeypatch, stdout="Some-MacBook-Air\n")
    monkeypatch.setattr(manifest_module.socket, "gethostname", lambda: "Mac.client20.example.com")
    assert host_key() == "some-macbook-air"


@pytest.mark.parametrize(
    "scutil",
    [
        pytest.param({"returncode": 1}, id="LocalHostName not set"),
        pytest.param({"returncode": 1, "stdout": "junk\n"}, id="scutil fails with output"),
        pytest.param({"stdout": "  \n"}, id="empty answer"),
        pytest.param({"raises": FileNotFoundError("scutil")}, id="no scutil"),
        pytest.param({"raises": subprocess.TimeoutExpired("scutil", 2)}, id="scutil hangs"),
    ],
)
def test_macos_falls_back_to_the_hostname_when_scutil_gives_nothing(monkeypatch, scutil):
    _fake_scutil(monkeypatch, **scutil)
    monkeypatch.setattr(manifest_module.socket, "gethostname", lambda: "Some-MacBook-Air.local")
    assert host_key() == "some-macbook-air"


def test_other_platforms_use_the_hostname_and_never_run_scutil(monkeypatch):
    calls = _fake_scutil(monkeypatch, stdout="ignored\n")
    monkeypatch.setattr(manifest_module.sys, "platform", "win32")
    monkeypatch.setattr(manifest_module.socket, "gethostname", lambda: "WinBox11")
    assert host_key() == "winbox11"
    assert calls == []


def test_the_machine_name_is_read_once_per_process(monkeypatch):
    calls = _fake_scutil(monkeypatch, stdout="Some-MacBook-Air\n")
    manifest_module.machine_name()
    manifest_module.machine_name()
    assert len(calls) == 1


@pytest.mark.skipif(sys.platform != "darwin", reason="the real scutil exists only on macOS")
def test_real_scutil_gives_the_local_host_name_on_macos():
    assert _REAL_LOCAL_HOST_NAME()


def test_host_key_override_wins(monkeypatch):
    monkeypatch.setattr(manifest_module.socket, "gethostname", lambda: "WinBox11")
    monkeypatch.setenv("ERUDITION_HOST", "Laptop")
    assert host_key() == "laptop"


def test_missing_manifest_gives_defaults_with_nothing_enabled(tmp_path):
    manifest = load_manifest(tmp_path)

    assert manifest.erudition_version is None
    assert manifest.hosts == {}
    assert manifest.git_sync_enabled is False
    assert manifest.bootstrap.mcp is False
    assert manifest.bootstrap.mcp_name == "erudition"
    assert manifest.bootstrap.claude_md_import is None
    assert manifest.ticket_gate_exempt == []
    assert manifest.check_commands == {}
    assert manifest.check_skills == {}


FULL_MANIFEST = r"""
erudition_version = "0.3.0"

[hosts.workpc]
projects_root = 'D:\Code'
files_dir = 'C:\Users\me\OneDrive\Files'

[hosts.laptop]
files_dir = "/Users/me/OneDrive/Files"

[bootstrap]
mcp = true
mcp_name = "notes"
claude_md_import = "System/Setup/CLAUDE.md"
skills_dir = "System/Setup/skills"
settings_fragment = "System/Setup/settings.fragment.json"

[git_sync]
enabled = true

[ticket_gate]
exempt = ["OldProject", "notes"]

[checks]
untracked = ["Dashboard.md", ".obsidian/workspace.json"]

[checks.commands]
git = "https://git-scm.com/downloads"
uv = "winget install astral-sh.uv"

[checks.skills]
tdd = "npx skills add someone/skills --skill tdd"
"""


def _write_manifest(vault, body, rel="System/machines.toml"):
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_full_manifest_parses_into_typed_fields(tmp_path):
    _write_manifest(tmp_path, FULL_MANIFEST)

    manifest = load_manifest(tmp_path)

    assert manifest.erudition_version == "0.3.0"
    assert manifest.hosts == {
        "workpc": {"projects_root": "D:\\Code", "files_dir": "C:\\Users\\me\\OneDrive\\Files"},
        "laptop": {"files_dir": "/Users/me/OneDrive/Files"},
    }
    assert manifest.bootstrap.mcp is True
    assert manifest.bootstrap.mcp_name == "notes"
    assert manifest.bootstrap.claude_md_import == "System/Setup/CLAUDE.md"
    assert manifest.bootstrap.skills_dir == "System/Setup/skills"
    assert manifest.bootstrap.settings_fragment == "System/Setup/settings.fragment.json"
    assert manifest.git_sync_enabled is True
    assert manifest.ticket_gate_exempt == ["OldProject", "notes"]
    assert manifest.check_commands == {
        "git": "https://git-scm.com/downloads",
        "uv": "winget install astral-sh.uv",
    }
    assert manifest.check_skills == {"tdd": "npx skills add someone/skills --skill tdd"}
    assert manifest.check_untracked == ["Dashboard.md", ".obsidian/workspace.json"]


def test_malformed_manifest_error_names_the_file(tmp_path):
    _write_manifest(tmp_path, "erudition_version = \n")

    with pytest.raises(ManifestError, match="machines.toml"):
        load_manifest(tmp_path)
    _write_manifest(tmp_path, "automation = 3\n")
    with pytest.raises(ManifestError, match="^automation must be a table$"):
        load_manifest(tmp_path)
    for text in ("hosts = 1\n", "[hosts]\nbox = 1\n"):
        _write_manifest(tmp_path, text)
        with pytest.raises(ManifestError, match=r"machines\.toml: \[hosts\] entries must be tables"):
            load_manifest(tmp_path)


def test_host_returns_known_section_or_none(tmp_path):
    _write_manifest(tmp_path, FULL_MANIFEST)
    manifest = load_manifest(tmp_path)

    assert manifest.host("laptop") == {"files_dir": "/Users/me/OneDrive/Files"}
    assert manifest.host("stranger") is None


def test_current_host_uses_this_machines_key(tmp_path, monkeypatch):
    _write_manifest(tmp_path, FULL_MANIFEST)
    monkeypatch.setenv("ERUDITION_HOST", "WorkPC")

    key, section = load_manifest(tmp_path).current_host()

    assert key == "workpc"
    assert section == {"projects_root": "D:\\Code", "files_dir": "C:\\Users\\me\\OneDrive\\Files"}


def test_custom_manifest_path(tmp_path):
    _write_manifest(tmp_path, 'erudition_version = "9.9.9"\n', rel="machines.toml")

    assert load_manifest(tmp_path, "machines.toml").erudition_version == "9.9.9"


# --- v3 ticket 01: [automation] ---

import sys
from pathlib import Path

from erudition.manifest import AutomationSpec


def _automation_manifest(tmp_path, text):
    (tmp_path / "System").mkdir(exist_ok=True)
    (tmp_path / "System" / "machines.toml").write_text(text, encoding="utf-8")
    return load_manifest(tmp_path)


def test_no_automation_table_means_off_with_defaults(tmp_path):
    spec = load_manifest(tmp_path).automation
    assert spec.enabled is False
    assert spec.projects == {}
    assert spec.deny_terms == ()
    assert spec.summarizer == "claude -p --model haiku --no-session-persistence --safe-mode --tools="
    assert spec.transcripts_dir == "~/.claude/projects"
    assert spec.backfill_days == 2
    assert spec.quiet_minutes == 15


def test_full_automation_table_parses(tmp_path):
    manifest = _automation_manifest(
        tmp_path,
        """
[automation]
enabled = true
summarizer = "fake --x"
deny_terms = ["AcmeCorp", "Falcon"]
backfill_days = 5
quiet_minutes = 3

[automation.projects]
"Job-Application-Tracker" = "JAT"
"Erudition" = "Erudition"
""",
    )
    spec = manifest.automation
    assert spec.enabled is True
    assert spec.summarizer == "fake --x"
    assert spec.deny_terms == ("AcmeCorp", "Falcon")
    assert spec.backfill_days == 5
    assert spec.quiet_minutes == 3
    assert spec.project_for("Job-Application-Tracker") == "JAT"
    assert spec.project_for("Unlisted") is None


def test_project_for_case_follows_the_filesystem():
    spec = AutomationSpec(enabled=True, projects={"Job-Application-Tracker": "JAT"})
    expected = None if sys.platform.startswith("linux") else "JAT"
    assert spec.project_for("job-application-tracker") == expected
    assert AutomationSpec(projects={"Foo": "A", "foo": "B"}).project_for("foo") == "B"


@pytest.mark.parametrize(
    ("body", "key"),
    [
        ('enabled = "yes"', "automation.enabled"),
        ("projects = 3", "automation.projects"),
        ('deny_terms = "Acme"', "automation.deny_terms"),
        ("deny_terms = [1]", "automation.deny_terms"),
        ("backfill_days = \"2\"", "automation.backfill_days"),
        ("summarizer = 4", "automation.summarizer"),
        ("[automation.projects]\nX = 1", "automation.projects"),
    ],
)
def test_wrong_automation_types_name_the_key(tmp_path, body, key):
    with pytest.raises(ManifestError, match=key.replace(".", r"\.")):
        _automation_manifest(tmp_path, "[automation]\n" + body + "\n")


def test_host_transcripts_dir_overrides_and_expands(tmp_path):
    manifest = _automation_manifest(
        tmp_path,
        """
[automation]
transcripts_dir = "/srv/t"

[hosts.box]
transcripts_dir = "~/elsewhere"
""",
    )
    assert manifest.automation.transcripts_path(manifest.host("box")) == Path("~/elsewhere").expanduser()
    assert manifest.automation.transcripts_path(None) == Path("/srv/t")


# --- the 0.6.x format is refused (v11 ticket 02) ---------------------------

NO_SCOPES = (
    "[scopes] is the 0.6.x format, which erudition 0.12 no longer reads. "
    "Install erudition-mcp==0.11.0, run its access migrate command, then upgrade."
)
NO_SCOPE_CONFIG_DIR = "scope_config_dir is the 0.6.x key; rename it to account_config_dir."
ONE_SCOPE = '[scopes.acme]\nnotes = ["01-Projects/Acme"]\n'


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (ONE_SCOPE, NO_SCOPES),
        ('[hosts.box]\nscope_config_dir = { acme = "~/.claude-acme" }\n', NO_SCOPE_CONFIG_DIR),
        ("[access]\nschema = 2\n\n" + ONE_SCOPE, NO_SCOPES),
    ],
    ids=["scopes", "scope_config_dir", "access-and-scopes"],
)
def test_a_0_6_x_manifest_is_refused_naming_the_file(tmp_path, text, message):
    path = tmp_path / "System" / "machines.toml"
    path.parent.mkdir()
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ManifestError) as excinfo:
        load_manifest(tmp_path)
    assert str(excinfo.value) == f"{path}: {message}"


ONE_ACCOUNT = '[access]\nschema = 2\n[accounts.tundra]\nconfig_dir = "~/.claude-work/.claude"\n'


@pytest.mark.parametrize(("body", "message"), [
    ('shared_identity = ["tundra", "tundar"]', "'tundar' isn't an account of this manifest"),
    ('shared_identity = ["personal"]', "'personal' isn't an account of this manifest"),
    ('shared_identity = "tundra"', "must be a list of account names"),
    ("shared_identity = [1]", "must be a list of account names"),
])
def test_a_shared_identity_names_declared_accounts(tmp_path, body, message):
    with pytest.raises(ManifestError, match=r"checks\.shared_identity.*" + re.escape(message)):
        load_manifest(_vault_with(tmp_path, f"{ONE_ACCOUNT}[checks]\n{body}\n"))


def test_a_shared_identity_is_read(tmp_path):
    assert load_manifest(_vault_with(tmp_path, f'{ONE_ACCOUNT}[checks]\nshared_identity = ["tundra"]\n')).shared_identity == ("tundra",)
    assert load_manifest(tmp_path / "none").shared_identity == ()


def _vault_with(tmp_path, body: str):
    path = tmp_path / DEFAULT_MANIFEST_PATH
    path.parent.mkdir()
    path.write_text(body, encoding="utf-8")
    return tmp_path


def test_two_names_compare_equal_only_where_the_disk_opens_one_file_for_both(tmp_path):
    """Every letter that has another spelling, asked of the disk itself."""
    letters = {letter: other for letter in map(chr, range(0x80, 0x20000)) if (other := same_path_key(letter)) != letter}
    for letter in letters:
        (tmp_path / f"{ord(letter):x} {letter}").touch()
    apart = [f"{letter} {other}" for letter, other in letters.items() if not (tmp_path / f"{ord(letter):x} {other}").exists()]
    assert apart == []


@pytest.mark.parametrize("platform", ["darwin", "win32"])
@pytest.mark.parametrize("one,other", [("Acme", "aCME"), ("\u00c4pfel", "\u00e4PFEL"), ("\u0416\u0443\u043a", "\u0436\u0423\u041a"),
                                       ("\u03a9mega", "\u03c9MEGA")])
def test_a_name_in_other_case_is_the_same_name_where_case_doesnt_count(tmp_path, monkeypatch, platform, one, other):
    (tmp_path / one).touch()
    assert (tmp_path / other).exists() or sys.platform.startswith("linux")
    monkeypatch.setattr(manifest_module.sys, "platform", platform)
    assert same_path_key(one) == same_path_key(other)


@pytest.mark.parametrize("one,other", [("Stra\u00dfe", "Strasse"), ("\u212a2", "k2"), ("\u2126", "\u03c9"), ("\u017fet", "set"),
                                       ("\u13a0\u13a1", "\uab70\uab71"), ("\u1c90", "\u10d0"), ("\U00010400", "\U00010428"),
                                       ("Caf\u00e9", "Cafe\u0301")])
def test_names_that_ntfs_keeps_apart_are_two_names_on_windows(monkeypatch, one, other):
    """NTFS pairs letter with letter by a table older than Python's."""
    monkeypatch.setattr(manifest_module.sys, "platform", "win32")
    assert same_path_key(one) != same_path_key(other)


MARK = b"\xef\xbb\xbf"


def test_a_manifest_with_a_byte_order_mark_is_read_as_without(tmp_path):
    """PowerShell 5's `Set-Content -Encoding utf8` puts one there."""
    path = tmp_path / DEFAULT_MANIFEST_PATH
    path.parent.mkdir()
    text = b'erudition_version = "0.1.0"\r\n[hosts.thisbox]\r\nprojects_root = "C:/Code"\r\n'
    path.write_bytes(text)
    plain = load_manifest(tmp_path)
    path.write_bytes(MARK + text)
    assert load_manifest(tmp_path) == plain
    assert plain.hosts and plain.erudition_version == "0.1.0"


@pytest.mark.parametrize(("data", "said"), [
    (MARK + b'erudition_version = "0.1.0"\n[hosts\n', r"machines\.toml: .*\(at line 2, column \d+\)$"),
    ("\n# für\n".encode("cp1252"), r"^System/machines\.toml isn't UTF-8 text \(line 2\)\. Save it as UTF-8\.$"),
    ("# für\n".encode("utf-16"), r"^System/machines\.toml isn't UTF-8 text \(line 1\)\. Save it as UTF-8\.$"),
], ids=["no TOML", "a code page", "utf-16"])
def test_a_manifest_that_isnt_valid_is_said_with_its_line(tmp_path, data, said):
    path = tmp_path / DEFAULT_MANIFEST_PATH
    path.parent.mkdir()
    path.write_bytes(data)
    with pytest.raises(ManifestError, match=said):
        load_manifest(tmp_path)
