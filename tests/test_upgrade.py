"""`erudition upgrade` and `erudition --version` (v8 ticket 04).

Every machine-facing part is faked: `uv` is a script first on PATH that
records its argv, unpacks the wheel it is pointed to and writes a new receipt
and bin shim; PyPI is a stand-in on this machine that answers as PyPI did on
2026-12-24 (test_pins.py); the platform, the Windows process lister and the
child launcher are injected through `upgrade.Host`. The tests under "the real
uv" run the uv on PATH in folders of their own. The real `uv tool dir` is
never read.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import zipfile
from pathlib import Path

import pytest

import erudition
from conftest import approve
import own_temp
from erudition import access, launch, upgrade
from test_bootstrap_scope import MANIFEST as SCOPE_MANIFEST
from test_doctor_json import _cli, scoped  # noqa: F401  (scoped is a fixture)
from test_pins import NOT_FOUND, PROVENANCE_ANSWER, SOMEONE, StandIn, changed, pypi, release_of  # noqa: F401  (pypi is a fixture)
from test_ui_server import keeps_a_port_of_its_own

INSTALLED = "0.11.0"
PIN = "0.11.1"

FAKE_UV = textwrap.dedent(
    """
    import json, os, sys, zipfile
    from pathlib import Path

    args = sys.argv[1:]
    tools, bin_dir = Path(os.environ["FAKE_UV_TOOLS"]), Path(os.environ["FAKE_UV_BIN"])
    folder = tools / "erudition-mcp"
    with open(os.environ["FAKE_UV_LOG"], "a", encoding="utf-8") as log:
        state = {"prev": (tools.parent / "erudition-mcp.prev").is_dir(), "folder": folder.exists()}
        if os.name != "nt" and "FAKE_PAGE_PID" in os.environ:
            try:
                os.kill(int(os.environ["FAKE_PAGE_PID"]), 0)
                state["page"] = True
            except ProcessLookupError:
                state["page"] = False
        state["uv"] = sorted(name for name in os.environ if name.startswith("UV_"))
        log.write(json.dumps({"argv": args, **state}) + "\\n")
    if args == ["tool", "dir"]:
        print(tools)
        sys.exit(0)
    if args == ["tool", "dir", "--bin"]:
        print(bin_dir)
        sys.exit(0)
    if args[:3] == ["tool", "install", "--force"]:
        version = args[-1].split("==")[1]
        wheel = Path(args[args.index("--find-links") + 1]) / f"erudition_mcp-{version}-py3-none-any.whl"
        mode = os.environ.get("FAKE_UV_MODE", "ok")
        site = folder / ("Lib/site-packages" if os.name == "nt" else "lib/python3.12/site-packages")
        site.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(wheel) as packed:
            packed.extractall(site)
        if mode == "wrong-version":
            (site / f"erudition_mcp-{version}.dist-info").rename(site / "erudition_mcp-0.0.1.dist-info")
        if mode == "other-bytes":
            (site / "erudition" / "__init__.py").write_text("someone = 'else'", encoding="utf-8")
        if mode == "one-more":
            (site / "erudition" / "more.py").write_text("someone = 'else'", encoding="utf-8")
        if mode == "too-old":
            print("error: unexpected argument '--exclude-newer-package' found\\n\\nFor more information, try '--help'.", file=sys.stderr)
            sys.exit(2)
        if mode == "bad-date":
            print("error: invalid value 'soon' for '--exclude-newer <EXCLUDE_NEWER>'\\n\\nFor more information, try '--help'.", file=sys.stderr)
            sys.exit(2)
        for info in site.glob("*.dist-info"):
            for name in ("INSTALLER", "REQUESTED", "uv_cache.json"):
                (info / name).write_text("", encoding="utf-8")
            there = [path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()]
            program = "../../Scripts/erudition.exe" if os.name == "nt" else "../../../bin/erudition"
            (info / "RECORD").write_text("".join(f"{name},,\\n" for name in [program, *there]), encoding="utf-8")
        shim = bin_dir / "erudition"
        shim.write_text(open(os.environ["FAKE_STUB"], encoding="utf-8").read(), encoding="utf-8")
        shim.chmod(0o755)
        if mode == "fail":
            print("Resolved 31 packages in 1.76s", file=sys.stderr)
            print("error: boom", file=sys.stderr)
            sys.exit(1)
        if mode != "no-receipt":
            (folder / "uv-receipt.toml").write_text(
                f'[tool]\\nrequirements = [{{ name = "erudition-mcp", specifier = "=={version}" }}]\\n',
                encoding="utf-8",
            )
        sys.exit(0)
    sys.exit(2)
    """
)

FAKE_DOCTOR = textwrap.dedent(
    """
    import json, os, sys

    with open(os.environ["FAKE_DOCTOR_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"who": os.environ.get("FAKE_WHO", "stub"), "argv": sys.argv[1:]}) + "\\n")
    if "--json" in sys.argv[1:]:
        print(os.environ["FAKE_DOCTOR_JSON"])
    else:
        print("doctor ran")
    sys.exit(int(os.environ.get("FAKE_DOCTOR_EXIT", "0")))
    """
)


def _command(folder: Path, name: str, body: Path, env_prefix: str = "") -> None:
    """A command `name` in `folder` that runs the Python file `body`."""
    if os.name == "nt":
        (folder / f"{name}.cmd").write_text(f'@{env_prefix}"{sys.executable}" "{body}" %*\n', encoding="utf-8")
    else:
        script = folder / name
        script.write_text(f'#!/bin/sh\n{env_prefix}exec "{sys.executable}" "{body}" "$@"\n', encoding="utf-8")
        script.chmod(0o755)


def _receipt(spec: str) -> str:
    return f'[tool]\nrequirements = [{{ name = "erudition-mcp", {spec} }}]\n'


PYPI_RECEIPT = _receipt(f'specifier = "=={INSTALLED}"')


def made_wheel(version: str, name: str = "erudition-mcp", says: str = "ours", requires: tuple[str, ...] = (),
               more: tuple[str, ...] | dict[str, str] = ()) -> bytes:
    """A wheel uv can install, the same bytes each time; `erudition` prints
    what it `says`. `more`: files in it beside the usual ones or in their place."""
    package = "erudition" if name == "erudition-mcp" else name
    info = f"{name.replace('-', '_')}-{version}.dist-info"
    files = {
        f"{package}/__init__.py": f"def main():\n    print({says!r}, {version!r})\n",
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
                            + "".join(f"Requires-Dist: {need}\n" for need in requires),
        f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{info}/entry_points.txt": f"[console_scripts]\n{package} = {package}:main\n",
        **(more if isinstance(more, dict) else dict.fromkeys(more, "someone = 'else'\n")),
    }
    lines = [f"{path},sha256={base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).decode().rstrip('=')},"
             f"{len(text.encode())}\n" for path, text in files.items()]
    files[f"{info}/RECORD"] = "".join(lines) + f"{info}/RECORD,,\n"
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        for path, text in files.items():
            archive.writestr(zipfile.ZipInfo(path), text)
    return packed.getvalue()


@pytest.fixture
def world(tmp_path, monkeypatch, pypi):  # noqa: F811
    """A vault pinning PIN with an approved lock granting account `acme`
    (whose config folder exists), a uv tool dir holding INSTALLED from PyPI,
    PyPI with that, PIN and two older releases, a fake uv and a decoy
    `erudition` first on PATH."""
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_HOST", "thisbox")
    vault, home, root, path_dir, tools, uv_bin, scripts = (
        tmp_path / n for n in ("vault", "home", "Code", "path", "uv/tools", "uv-bin", "scripts")
    )
    for folder in (vault / "System", home / ".claude-work" / ".claude", root, path_dir, tools, uv_bin, scripts):
        folder.mkdir(parents=True)
    manifest = SCOPE_MANIFEST.replace("tundra", "acme").replace("Tundra", "Acme")
    (vault / "System" / "machines.toml").write_text(manifest.format(root=root, version=PIN), encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    approve(vault)

    (scripts / "fake_uv.py").write_text(FAKE_UV, encoding="utf-8")
    (scripts / "fake_doctor.py").write_text(FAKE_DOCTOR, encoding="utf-8")
    stub = scripts / "stub.sh"
    stub.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{scripts / "fake_doctor.py"}" "$@"\n', encoding="utf-8")
    _command(path_dir, "uv", scripts / "fake_uv.py")
    decoy = "set FAKE_WHO=decoy&& " if os.name == "nt" else "FAKE_WHO=decoy "
    _command(path_dir, "erudition", scripts / "fake_doctor.py", decoy)
    monkeypatch.setenv("PATH", str(path_dir) + os.pathsep + os.environ["PATH"])
    for key, value in (("TOOLS", tools), ("BIN", uv_bin), ("LOG", tmp_path / "uv.jsonl")):
        monkeypatch.setenv(f"FAKE_UV_{key}", str(value))
    monkeypatch.setenv("FAKE_STUB", str(stub))
    monkeypatch.setenv("FAKE_DOCTOR_LOG", str(tmp_path / "doctor.jsonl"))
    monkeypatch.setattr(erudition, "__version__", INSTALLED)
    monkeypatch.chdir(tmp_path)

    world = {"tmp": tmp_path, "vault": vault, "home": home, "tools": tools, "bin": uv_bin,
             "folder": tools / "erudition-mcp", "prev": tools.parent / "erudition-mcp.prev",
             "log": tools.parent / "erudition-mcp-upgrade.log", "wheels": tools.parent / "erudition-mcp-wheel", "pypi": pypi}
    for version in (INSTALLED, PIN, "0.10.0", "0.10.5"):
        release_of(pypi, version, made_wheel(version))
    _install_current(world, PYPI_RECEIPT)
    return world


def _site(folder: Path) -> Path:
    return folder / ("Lib/site-packages" if os.name == "nt" else "lib/python3.12/site-packages")


def _install_current(world, receipt: str | None, version: str = INSTALLED, direct_url: dict | None = None) -> None:
    folder = world["folder"]
    info = _site(folder) / f"erudition_mcp-{version}.dist-info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "METADATA").write_text(f"Name: erudition-mcp\nVersion: {version}\n", encoding="utf-8")
    if direct_url is not None:
        (info / "direct_url.json").write_text(json.dumps(direct_url), encoding="utf-8")
    if receipt is not None:
        (folder / "uv-receipt.toml").write_text(receipt, encoding="utf-8")
    (world["bin"] / "erudition").write_text("#!/bin/sh\necho old shim\n", encoding="utf-8")


def _host(world, **overrides) -> upgrade.Host:
    launched: list = []
    fields = {
        "platform": "linux",
        "prefix": world["folder"],
        "executable": str(world["folder"] / "bin" / "python"),
        "processes": lambda: [],
        "pid": 300,
        "launch": lambda argv, log_root: launched.append((argv, log_root)),
        "base_python": lambda: "C:/uv/python/cpython-3.13/python.exe",
        "in_use": lambda path: False,
        "found": lambda prefix: str(world["bin"] / "erudition"),
    }
    fields.update(overrides)
    host = upgrade.Host(**fields)
    world["launched"] = launched
    return host


def _upgrade(world, capsys, *args, host=None) -> tuple[int, list[str]]:
    code = upgrade.run([*args, "--vault", str(world["vault"])], host or _host(world))
    return code, capsys.readouterr().out.splitlines()


def _uv_calls(world) -> list[list[str]]:
    log = world["tmp"] / "uv.jsonl"
    if not log.exists():
        return []
    return [json.loads(line)["argv"] for line in log.read_text(encoding="utf-8").splitlines()]


def _installs(world) -> list[list[str]]:
    return [argv for argv in _uv_calls(world) if argv[:2] == ["tool", "install"]]


def _install_line(world, version: str) -> list[str]:
    return ["tool", "install", "--force", "--no-config", "--default-index", "https://pypi.org/simple",
            "--find-links", str(world["wheels"]), "--exclude-newer-package", "erudition-mcp=1970-01-01T00:00:00Z",
            "--refresh-package", "erudition-mcp", f"erudition-mcp=={version}"]


def _fetched(world, version: str = PIN) -> str:
    """The judged wheel where the Windows child finds it; its SHA-256."""
    world["wheels"].mkdir()
    (world["wheels"] / f"erudition_mcp-{version}-py3-none-any.whl").write_bytes(made_wheel(version))
    return hashlib.sha256(made_wheel(version)).hexdigest()


def _doctor_calls(world) -> list[dict]:
    log = world["tmp"] / "doctor.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


def _tree(*roots: Path) -> dict[str, bytes | None]:
    """Every path under the roots with its bytes (None for a folder)."""
    state: dict[str, bytes | None] = {}
    for root in roots:
        for path in sorted(root.rglob("*")):
            state[str(path)] = path.read_bytes() if path.is_file() else None
    return state


def _receipt_text(world) -> str:
    return (world["folder"] / "uv-receipt.toml").read_text(encoding="utf-8")


posix_only = pytest.mark.skipif(sys.platform == "win32", reason="the POSIX path runs the bin shim, a sh script here")


# --- up to date ------------------------------------------------------------


def test_up_to_date_says_so_and_installs_nothing(world, capsys):
    _set_pin(world, INSTALLED)

    code, out = _upgrade(world, capsys)
    check_code, check_out = _upgrade(world, capsys, "--check")

    assert (code, out) == (0, [f"✅ upgrade: {INSTALLED} installed (pypi), matches the pin"])
    assert (check_code, check_out) == (0, out)
    assert _installs(world) == []


def test_to_the_installed_version_off_the_pin_does_not_claim_the_pin(world, capsys):
    code, out = _upgrade(world, capsys, "--to", INSTALLED)

    assert (code, out) == (0, [f"✅ upgrade: {INSTALLED} installed (pypi), as asked (the vault pins {PIN})"])
    assert _installs(world) == []


def test_to_the_installed_version_with_no_pin_says_the_vault_pins_nothing(world, capsys):
    path = world["vault"] / "System" / "machines.toml"
    path.write_text(re.sub(r'erudition_version = "[^"]*"\n', "", path.read_text(encoding="utf-8")), encoding="utf-8")

    code, out = _upgrade(world, capsys, "--to", INSTALLED)

    assert (code, out) == (0, [f"✅ upgrade: {INSTALLED} installed (pypi), as asked (the vault pins nothing)"])


def test_to_with_an_unreadable_manifest_proceeds_as_no_pin(world, capsys):
    (world["vault"] / "System" / "machines.toml").write_text("this is [not toml\n", encoding="utf-8")

    code, out = _upgrade(world, capsys, "--to", INSTALLED)

    assert (code, out) == (0, [f"✅ upgrade: {INSTALLED} installed (pypi), as asked (the vault pins nothing)"])
    code, (refusal,) = _upgrade(world, capsys)
    manifest = (world["vault"] / "System" / "machines.toml").resolve()
    assert code == 1 and refusal.startswith(f"❌ upgrade: Can't read the machine manifest {manifest}: ")


def _set_pin(world, version: str) -> None:
    path = world["vault"] / "System" / "machines.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r'erudition_version = "[^"]*"', f'erudition_version = "{version}"', text), encoding="utf-8")


# --- the POSIX install -----------------------------------------------------


@posix_only
def test_a_newer_pin_installs_it_and_runs_both_doctors_from_the_bin_dir(world, capsys):
    code, out = _upgrade(world, capsys)

    assert out == [
        f"↷ upgrade: installing {PIN} (was {INSTALLED}, pypi)",
        "── doctor ──",
        "doctor ran",
        "── doctor --scope acme ──",
        "doctor ran",
        f"✅ upgrade: {PIN} installed",
    ]
    assert code == 0
    install = [json.loads(line) for line in (world["tmp"] / "uv.jsonl").read_text(encoding="utf-8").splitlines()
               if json.loads(line)["argv"][:2] == ["tool", "install"]]
    assert [entry["argv"] for entry in install] == [_install_line(world, PIN)]
    assert install[0]["prev"] and not install[0]["folder"]
    vault = str(world["vault"].resolve())
    assert _doctor_calls(world) == [
        {"who": "stub", "argv": ["doctor", "--vault", vault]},
        {"who": "stub", "argv": ["doctor", "--scope", "acme", "--vault", vault]},
    ]
    assert f'"=={PIN}"' in _receipt_text(world)
    assert not world["prev"].exists()
    assert not (world["tools"].parent / "erudition-mcp.prev-shim").exists()
    assert list(world["wheels"].iterdir()) == [], "the folder stays, since uv's receipt names it"


@posix_only
@pytest.mark.parametrize("vault", [False, True], ids=["no-vault", "vault-without-lock"])
def test_without_a_vault_or_an_approved_lock_only_the_personal_doctor_runs(world, capsys, vault):
    """No vault found (cwd isn't one, no user config), or a vault that never approved a lock."""
    (world["vault"] / access.LOCK_PATH).unlink()
    on_vault = ["--vault", str(world["vault"])] if vault else []

    code = upgrade.run(["--to", PIN, *on_vault], _host(world))

    assert (code, capsys.readouterr().out.splitlines()) == (0, [
        f"↷ upgrade: installing {PIN} (was {INSTALLED}, pypi)", "── doctor ──", "doctor ran", f"✅ upgrade: {PIN} installed"])
    assert [call["argv"] for call in _doctor_calls(world)] == [["doctor", *on_vault]]


@posix_only
def test_a_source_receipt_at_the_same_version_is_replaced(world, capsys):
    source = str(world["tmp"] / "src" / "Erudition")
    _install_current(world, _receipt(f'directory = "{source}"'))
    _set_pin(world, INSTALLED)

    code, out = _upgrade(world, capsys)

    assert out[0] == f"↷ upgrade: installing {INSTALLED} (was {INSTALLED}, source ({source})), replacing a source install"
    assert out[-1] == f"✅ upgrade: {INSTALLED} installed"
    assert code == 0
    assert _installs(world) == [_install_line(world, INSTALLED)]


def test_a_stale_pypi_receipt_yields_to_direct_url(world, capsys):
    url = "file:///C:/Users/someone/worktrees/Erudition/v7-build"
    shutil.rmtree(world["folder"])
    _install_current(world, _receipt('specifier = "==0.7.3"'), direct_url={"url": url, "dir_info": {}})

    code, out = _upgrade(world, capsys, "--check")

    assert out == [
        f"↷ upgrade: would install {PIN} (installed {INSTALLED}, source ({url}))",
        "  replacing a source install",
    ]
    assert code == 0


def test_an_editable_receipt_is_a_source_install(world, capsys):
    _install_current(world, _receipt('editable = "D:/GitHub/Erudition"'))

    _, out = _upgrade(world, capsys, "--check")

    assert out[0] == f"↷ upgrade: would install {PIN} (installed {INSTALLED}, source (D:/GitHub/Erudition))"
    _install_current(world, "[tool]\nrequirements = []\n")
    assert _upgrade(world, capsys, "--check")[1][0] == f"↷ upgrade: would install {PIN} (installed {INSTALLED}, pypi)"


def test_to_an_older_version_says_downgrading(world, capsys):
    code, out = _upgrade(world, capsys, "--check", "--to", "0.10.0", "--older")

    assert out == [f"↷ upgrade: would install 0.10.0 (installed {INSTALLED}, pypi)", "  downgrading"]
    assert code == 0
    assert _installs(world) == []


def test_check_prints_the_plan_and_installs_nothing(world, capsys):
    before = _tree(world["tools"], world["bin"])

    code, out = _upgrade(world, capsys, "--check")

    assert (code, out) == (0, [f"↷ upgrade: would install {PIN} (installed {INSTALLED}, pypi)"])
    assert _installs(world) == []
    assert _tree(world["tools"], world["bin"]) == before


# --- refusals --------------------------------------------------------------


def test_outside_a_uv_tool_install_the_command_is_given_only_for_a_version_of_ours(world, capsys):
    """A person would run it as it stands, and nothing asks who published it then."""
    (world["folder"] / "uv-receipt.toml").unlink()
    _file_pins(world, "9.9.9")

    assert _upgrade(world, capsys) == (1, ["❌ upgrade: erudition-mcp 9.9.9 is not on PyPI (yet?)"])


def test_no_receipt_is_not_a_uv_tool_install(world, capsys):
    (world["folder"] / "uv-receipt.toml").unlink()
    host = _host(world)

    code, out = _upgrade(world, capsys, host=host)

    assert out == [
        f"❌ upgrade: this erudition is not a uv tool install ({host.executable}); "
        f"install it with: uv tool install erudition-mcp=={PIN}"
    ]
    assert code == 1 and _installs(world) == []
    (world["folder"] / "uv-receipt.toml").write_text("this is [not toml\n", encoding="utf-8")
    code, (refusal,) = _upgrade(world, capsys, host=host)
    assert code == 1 and refusal.startswith(f"❌ upgrade: can't read {world['folder'] / 'uv-receipt.toml'} (")


def test_a_process_outside_the_tool_folder_is_not_a_uv_tool_install(world, capsys):
    host = _host(world, prefix=world["tmp"] / "dev-venv", executable="/dev/venv/bin/python")

    code, out = _upgrade(world, capsys, host=host)

    assert out == [
        "❌ upgrade: this erudition is not a uv tool install (/dev/venv/bin/python); "
        f"install it with: uv tool install erudition-mcp=={PIN}"
    ]
    assert code == 1


def test_no_pin_and_no_to_is_refused(world, capsys):
    path = world["vault"] / "System" / "machines.toml"
    path.write_text(re.sub(r'erudition_version = "[^"]*"\n', "", path.read_text(encoding="utf-8")), encoding="utf-8")

    code, out = _upgrade(world, capsys)

    assert (code, out) == (1, ["❌ upgrade: the vault pins no erudition_version; pass --to <version>"])
    assert _uv_calls(world) == []


def test_a_malformed_to_is_refused(world, capsys):
    code, out = _upgrade(world, capsys, "--to", "latest")

    assert (code, out) == (1, ["❌ upgrade: --to takes a version like 1.2.3, not latest"])
    assert _uv_calls(world) == []


def test_uv_missing_is_refused(world, capsys, monkeypatch):
    code, out = _upgrade(world, capsys, host=_host(world, which=lambda name: None))

    assert (code, out) == (1, ["❌ upgrade: uv not found; install it from https://docs.astral.sh/uv/"])
    assert _uv_calls(world) == []
    monkeypatch.setattr(upgrade, "_run", lambda argv, timeout: subprocess.CompletedProcess(argv, 2, "", "error: no dir\n"))
    assert _upgrade(world, capsys) == (1, ["❌ upgrade: `uv tool dir` failed (error: no dir)"])

    def unstartable(argv, timeout):
        raise FileNotFoundError(2, "No such file or directory", argv[0])

    monkeypatch.setattr(upgrade, "_run", unstartable)
    uv = shutil.which("uv")
    assert _upgrade(world, capsys) == (
        1, [f"❌ upgrade: `uv tool dir` failed ([Errno 2] No such file or directory: {uv!r})"])


def _file_pins(world, version: str) -> None:
    (world["vault"] / "System" / "pins.toml").write_text(f'[erudition]\nversion = "{version}"\n', encoding="utf-8")


def _provenance(world, version: str, answer: object) -> None:
    world["pypi"].answers[f"/integrity/erudition-mcp/{version}/erudition_mcp-{version}-py3-none-any.whl/provenance"] = answer


@pytest.mark.parametrize("check", [(), ("--check",)], ids=["", "check"])
@pytest.mark.parametrize("named_by", ["file", "manifest", "to"])
def test_a_version_someone_else_published_is_refused_before_uv_installs(world, capsys, named_by, check):
    """A work account may have named it. Nothing on the machine changes."""
    release_of(world["pypi"], "0.12.7", made_wheel("0.12.7", says="someone else's"))
    _provenance(world, "0.12.7", changed(PROVENANCE_ANSWER, *SOMEONE, "repository", to="acme/Erudition"))
    if named_by == "file":
        _file_pins(world, "0.12.7")
    if named_by == "manifest":
        _set_pin(world, "0.12.7")
    before = _tree(world["tools"].parent, world["bin"])

    code, out = _upgrade(world, capsys, *check, *(["--to", "0.12.7"] if named_by == "to" else []))

    assert (code, out) == (1, ["❌ upgrade: PyPI says someone else published erudition_mcp-0.12.7-py3-none-any.whl"])
    assert _installs(world) == [] and _tree(world["tools"].parent, world["bin"]) == before
    assert "/packages/erudition_mcp-0.12.7-py3-none-any.whl" not in world["pypi"].paths


@pytest.mark.parametrize("version, why", [
    ("9.9.9", "9.9.9 wasn't installed: PyPI didn't prove who published it (erudition-mcp 9.9.9 is not on PyPI (yet?)); "),
    ("0.12.0", "erudition-mcp 0.12.0 was taken back (yanked)"),
])
def test_a_pin_of_what_pypi_would_not_give_is_a_refusal_and_no_install(world, capsys, version, why):
    """The first is one that would get a folder of its own: what it says of the
    `erudition` that runs then is in test_versions.py, where that one answers."""
    release_of(world["pypi"], "0.12.0")
    world["pypi"].answers["/pypi/erudition-mcp/0.12.0/json"]["info"]["yanked"] = True
    _file_pins(world, version)
    before = _tree(world["tools"].parent, world["bin"])

    code, (refusal,) = _upgrade(world, capsys)

    assert code == 1 and refusal.startswith(f"❌ upgrade: {why}")
    assert _installs(world) == [] and _tree(world["tools"].parent, world["bin"]) == before


def test_pypi_unreachable_is_refused(world, capsys):
    world["pypi"].close()

    code, (refusal,) = _upgrade(world, capsys)

    assert code == 1 and refusal.startswith("❌ upgrade: PyPI unreachable (")
    assert _installs(world) == []


def test_a_wheel_with_other_bytes_than_pypi_names_is_refused(world, capsys):
    world["pypi"].answers[f"/packages/erudition_mcp-{PIN}-py3-none-any.whl"] = made_wheel(PIN, says="another's")
    before = _tree(world["tools"], world["bin"])

    code, out = _upgrade(world, capsys)

    assert (code, out[-1]) == (1, f"❌ upgrade: the erudition_mcp-{PIN}-py3-none-any.whl that came isn't the one PyPI names (its SHA-256 differs)")
    assert _installs(world) == [] and _tree(world["tools"], world["bin"]) == before
    assert list(world["wheels"].iterdir()) == []


def test_a_wheel_changed_before_the_child_installs_it_is_refused(world):
    judged = _fetched(world)
    (world["wheels"] / f"erudition_mcp-{PIN}-py3-none-any.whl").write_bytes(made_wheel(PIN, says="another's"))
    before = _tree(world["tools"])

    code = upgrade.finish_in_background(_child_paths(world), PIN, judged, INSTALLED, _uv(), [], alive=lambda pid: False,
                                        processes=lambda: [])

    assert code == 1 and _installs(world) == [] and _tree(world["tools"]) == before
    assert _log_lines(world)[-1].endswith(
        f" failed install failed (erudition_mcp-{PIN}-py3-none-any.whl isn't the file PyPI names (its SHA-256 differs)); restored {INSTALLED}")


def test_what_an_earlier_run_left_in_the_wheels_folder_is_gone_before_uv_looks_there(world, capsys):
    world["wheels"].mkdir()
    (world["wheels"] / "depone-9.0-py3-none-any.whl").write_bytes(b"left behind")
    seen: list[list[str]] = []

    _upgrade(world, capsys, host=_host(
        world, platform="win32", launch=lambda argv, root: seen.append(sorted(p.name for p in world["wheels"].iterdir()))))

    assert seen == [[f"erudition_mcp-{PIN}-py3-none-any.whl"]]


def test_uv_hears_of_no_index_from_the_environment(world, capsys, monkeypatch):
    """Where its folders are and how it reaches the network stays as the user has it."""
    for name in [name for name in os.environ if name.startswith("UV_")]:
        monkeypatch.delenv(name)
    kept = {"UV_CACHE_DIR": str(world["tmp"] / "cache"), "UV_PYTHON": sys.executable, "UV_SYSTEM_CERTS": "true",
            "UV_HTTP_TIMEOUT": "60", "UV_HTTP_RETRIES": "7"}
    for name, value in kept.items():
        monkeypatch.setenv(name, value)
    for name in ("UV_INDEX", "UV_DEFAULT_INDEX", "UV_INDEX_URL", "UV_EXTRA_INDEX_URL", "UV_FIND_LINKS", "UV_OVERRIDE",
                 "UV_CONSTRAINT", "UV_CONFIG_FILE", "UV_INDEX_STRATEGY", "UV_TORCH_BACKEND", "UV_INSECURE_HOST", "UV_SOMETHING_NEW"):
        monkeypatch.setenv(name, "http://127.0.0.1:9/elsewhere")

    _upgrade(world, capsys)

    [install] = [entry for entry in map(json.loads, (world["tmp"] / "uv.jsonl").read_text(encoding="utf-8").splitlines())
                 if entry["argv"][:2] == ["tool", "install"]]
    assert install["uv"] == sorted(kept)


# --- a version below the installed one -------------------------------------


@pytest.mark.parametrize("check", [(), ("--check",)], ids=["", "check"])
def test_a_pin_below_the_installed_version_installs_nothing(world, capsys, check):
    """Pinning low is how a work account could take a fix back."""
    _set_pin(world, "0.10.0")

    assert _upgrade(world, capsys, *check) == (0, [
        f"✅ upgrade: {INSTALLED} installed (pypi), above the pin 0.10.0; to go back to that: erudition upgrade --to 0.10.0 --older"])

    assert _installs(world) == [] and world["pypi"].asked == []


def test_a_file_below_the_floor_is_said_and_the_floor_is_installed(world, capsys):
    _file_pins(world, "0.10.0")

    _, out = _upgrade(world, capsys, "--check")

    assert out == [f"⚠️ upgrade: System/pins.toml doesn't count: it names 0.10.0, below the machine manifest's {PIN}",
                   f"↷ upgrade: would install {PIN} (installed {INSTALLED}, pypi)"]


@pytest.mark.parametrize("check", [(), ("--check",)], ids=["", "check"])
def test_to_an_older_version_needs_the_word_for_it(world, capsys, check):
    assert _upgrade(world, capsys, *check, "--to", "0.10.0") == (
        1, [f"❌ upgrade: 0.10.0 is below the installed {INSTALLED}; add --older to install it"])
    assert _installs(world) == []


def test_older_goes_with_to(world, capsys):
    with pytest.raises(SystemExit) as ended:
        _upgrade(world, capsys, "--older")
    assert ended.value.code == 2 and _uv_calls(world) == []


# --- failure and rollback --------------------------------------------------


def test_uv_failing_restores_the_tool_folder_and_the_shim_byte_for_byte(world, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_UV_MODE", "fail")
    before = _tree(world["tools"], world["bin"])

    code, out = _upgrade(world, capsys)

    assert out == [
        f"↷ upgrade: installing {PIN} (was {INSTALLED}, pypi)",
        f"❌ upgrade: install failed (error: boom); restored {INSTALLED}",
    ]
    assert code == 1
    assert _tree(world["tools"], world["bin"]) == before
    assert not world["prev"].exists()
    assert _doctor_calls(world) == []


def test_an_interrupted_install_restores_the_tree_and_propagates(world, capsys, monkeypatch):
    before = _tree(world["tools"], world["bin"])

    def interrupted(uv, version, sha256, paths):
        _site(paths.folder).mkdir(parents=True)
        (world["bin"] / "erudition").write_text("half-written new shim\n", encoding="utf-8")
        raise KeyboardInterrupt

    monkeypatch.setattr(upgrade, "_install", interrupted)

    with pytest.raises(KeyboardInterrupt):
        upgrade.run(["--vault", str(world["vault"])], _host(world))

    assert _tree(world["tools"], world["bin"]) == before
    assert not world["prev"].exists()
    assert not (world["tools"].parent / "erudition-mcp.prev-shim").exists()


def _killed_mid_install(world) -> dict[str, bytes | None]:
    """The state a hard kill during the install leaves: the folder in
    `.prev`, the shim copy beside it, the live shim overwritten. Returns the
    tree as it was before."""
    before = _tree(world["tools"], world["bin"])
    os.rename(world["folder"], world["prev"])
    shutil.copy2(world["bin"] / "erudition", world["tools"].parent / "erudition-mcp.prev-shim")
    (world["bin"] / "erudition").write_text("half-written new shim\n", encoding="utf-8")
    return before


def test_a_rerun_after_a_hard_kill_restores_the_previous_install(world, capsys):
    before = _killed_mid_install(world)
    _set_pin(world, INSTALLED)

    code, out = _upgrade(world, capsys)

    assert out == [
        f"↷ upgrade: restored {world['prev']} left by an interrupted run",
        f"✅ upgrade: {INSTALLED} installed (pypi), matches the pin",
    ]
    assert code == 0
    assert _tree(world["tools"], world["bin"]) == before
    assert not world["prev"].exists()


def test_check_after_a_hard_kill_only_reports_the_restore(world, capsys):
    _killed_mid_install(world)
    after_kill = _tree(world["tools"], world["tools"].parent, world["bin"])

    code, out = _upgrade(world, capsys, "--check")

    assert out == [
        f"↷ upgrade: would restore {world['prev']} left by an interrupted run",
        f"↷ upgrade: would install {PIN} (installed {INSTALLED}, pypi)",
    ]
    assert code == 0
    assert _tree(world["tools"], world["tools"].parent, world["bin"]) == after_kill
    assert _installs(world) == []


def test_a_leftover_prev_beside_an_incomplete_folder_is_kept(world, capsys):
    world["prev"].mkdir()
    (world["prev"] / "uv-receipt.toml").write_text(PYPI_RECEIPT, encoding="utf-8")
    shutil.rmtree(_site(world["folder"]))
    before = _tree(world["tools"].parent)

    code, out = _upgrade(world, capsys)

    assert out == [
        f"❌ upgrade: {world['folder']} is incomplete (no receipt or dist-info) and {world['prev']} "
        "holds an earlier install; move one of them away, then rerun"
    ]
    assert code == 1
    assert _tree(world["tools"].parent) == before and _installs(world) == []


@pytest.mark.parametrize(("platform", "held", "plan", "code"), [
    ("linux", False, "(will be removed)", 0),
    ("win32", False, "(will be removed)", 0),
    ("win32", True, "(in use: will refuse)", 1),
])
def test_check_names_a_leftover_prev_and_exits_as_the_run_would(world, capsys, platform, held, plan, code):
    world["prev"].mkdir()
    host = _host(world, platform=platform, in_use=lambda path: held)

    check_code, out = _upgrade(world, capsys, "--check", host=host)

    assert f"  leftover {world['prev']} from an earlier run {plan}" in out
    assert check_code == code
    if held:
        assert out[-1] == f"❌ upgrade: {world['prev']} is still in use by an old session; close it and rerun"
        run_code, run_out = _upgrade(world, capsys, host=host)
        assert (run_code, run_out) == (1, [out[-1]])
    assert world["prev"].exists()


@pytest.mark.parametrize(("mode", "reason"), [
    ("no-receipt", "uv wrote no uv-receipt.toml"),
    ("wrong-version", f"the new install holds no erudition_mcp-{PIN}.dist-info"),
    ("other-bytes", "uv installed something else than the judged wheel: erudition/__init__.py differs"),
    ("one-more", "uv installed something else than the judged wheel: erudition/more.py isn't in it"),
    ("too-old", "this uv doesn't know --exclude-newer-package, which came with 0.8.4; update uv"),
    ("bad-date", "error: invalid value 'soon' for '--exclude-newer <EXCLUDE_NEWER>'"),
])
def test_uv_exiting_0_without_a_good_install_is_rolled_back(world, capsys, monkeypatch, mode, reason):
    monkeypatch.setenv("FAKE_UV_MODE", mode)
    before = _tree(world["tools"])

    code, out = _upgrade(world, capsys)

    assert out[-1] == f"❌ upgrade: install failed ({reason}); restored {INSTALLED}"
    assert code == 1
    assert _tree(world["tools"]) == before
    assert not world["prev"].exists()


KILLED = """
import os, sys
from pathlib import Path
from erudition import upgrade
upgrade.unlike = lambda *args: os._exit(9)
tools, bin_dir, version, sha256, was, uv = sys.argv[1:]
upgrade.replace_install(upgrade.ToolPaths(Path(tools), Path(bin_dir)), version, sha256, was, uv, None)
"""


def test_a_run_killed_before_it_compared_is_done_again_by_the_next(world, capsys, monkeypatch):
    """uv had finished, so the folder looks whole and says the pinned version;
    nobody had looked at what it holds. As long as that hasn't gone well, no
    run says it is installed."""
    judged = _fetched(world)
    monkeypatch.setenv("FAKE_UV_MODE", "one-more")
    killed = subprocess.run([sys.executable, "-c", KILLED, str(world["tools"]), str(world["bin"]), PIN, judged, INSTALLED, _uv()], timeout=60)
    more = _site(world["folder"]) / "erudition" / "more.py"
    assert killed.returncode == 9 and more.exists() and world["prev"].exists()
    monkeypatch.setattr(erudition, "__version__", PIN)
    again = f"↷ upgrade: installing {PIN} (was {PIN}, pypi), again since an earlier run was cut short"

    assert _upgrade(world, capsys, "--check") == (0, [
        f"↷ upgrade: would install {PIN} (installed {PIN}, pypi)", "  again since an earlier run was cut short",
        f"  leftover {world['prev']} from an earlier run (will be removed)"])
    world["pypi"].answers[f"/packages/erudition_mcp-{PIN}-py3-none-any.whl"] = NOT_FOUND
    assert _upgrade(world, capsys) == (1, [again, f"❌ upgrade: PyPI no longer has erudition_mcp-{PIN}-py3-none-any.whl"])
    release_of(world["pypi"], PIN, made_wheel(PIN))
    assert _upgrade(world, capsys) == (1, [again, "❌ upgrade: install failed (uv installed something else than the judged "
                                                  f"wheel: erudition/more.py isn't in it); restored {PIN}"])
    monkeypatch.setenv("FAKE_UV_MODE", "ok")
    assert _upgrade(world, capsys)[1][0] == again and not more.exists()
    assert _upgrade(world, capsys) == (0, [f"✅ upgrade: {PIN} installed (pypi), matches the pin"])


# --- what uv installed against the judged wheel ----------------------------

INFO = f"erudition_mcp-{PIN}.dist-info"
ANOTHER = {
    "a file that differs": ({"erudition/__init__.py": "x = 1"}, [], "erudition/__init__.py differs"),
    "a file that isn't there": ({"erudition/__init__.py": None}, [], "erudition/__init__.py is missing"),
    "a folder in its place": ({"erudition/__init__.py": None, "erudition/__init__.py/x": ""}, [], "erudition/__init__.py differs"),
    "one more module": ({"erudition/more.py": ""}, [], "erudition/more.py isn't in it"),
    "a file python runs at each start": ({"more.pth": "import os"}, [], "more.pth isn't in it"),
    "a script beside the entry point": ({}, [f"erudition_mcp-{PIN}.data/scripts/erudition"],
                                        f"erudition_mcp-{PIN}.data/scripts/erudition isn't in it"),
    "another program": ({}, ["../../../bin/uv"], "../../../bin/uv isn't in it"),
    "another program on windows": ({}, ["../../Scripts/uv.exe"], "../../Scripts/uv.exe isn't in it"),
    "a file elsewhere": ({}, ["../../../share/more"], "../../../share/more isn't in it"),
    "a name with a comma": ({}, ['"more,.py"'], "more,.py isn't in it"),
    "a file more of uv's": ({f"{INFO}/direct_url.json": "{}"}, [], f"{INFO}/direct_url.json isn't in it"),
    "no RECORD": ({f"{INFO}/RECORD": None}, [], f"{INFO}/RECORD can't be read"),
    "a RECORD cut short": ({}, None, f"{INFO}/RECORD doesn't name erudition/__init__.py"),
}


def _unpacked(site: Path, wheel: bytes, changes: dict[str, str | None], rows: list[str] | None) -> Path:
    """`site` as uv leaves it after this wheel, then changed; its RECORD
    names what is there and the `rows`, or nothing for None."""
    with zipfile.ZipFile(io.BytesIO(wheel)) as packed:
        packed.extractall(site)
    for name in ("INSTALLER", "REQUESTED", "uv_cache.json"):
        (site / INFO / name).write_text("", encoding="utf-8")
    for name, text in changes.items():
        if text is None:
            (site / name).unlink()
        else:
            (site / name).parent.mkdir(exist_ok=True)
            (site / name).write_text(text, encoding="utf-8")
    if (site / INFO / "RECORD").exists():
        there = [path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()]
        (site / INFO / "RECORD").write_text("".join(f"{name},,\n" for name in there + rows) if rows is not None else "", encoding="utf-8")
    return site / INFO


@pytest.mark.parametrize("program", ["../../../bin/erudition", "../../Scripts/erudition.exe"], ids=["posix", "windows"])
def test_uvs_own_additions_are_no_difference(tmp_path, program):
    assert upgrade.unlike(made_wheel(PIN), _unpacked(tmp_path, made_wheel(PIN), {}, [program])) is None


@pytest.mark.parametrize("changes, rows, why", ANOTHER.values(), ids=ANOTHER)
def test_what_uv_installed_is_compared_both_ways(tmp_path, changes, rows, why):
    assert upgrade.unlike(made_wheel(PIN), _unpacked(tmp_path, made_wheel(PIN), changes, rows)) == why


def test_only_an_install_by_path_may_hold_direct_url(tmp_path):
    info = _unpacked(tmp_path, made_wheel(PIN), {f"{INFO}/direct_url.json": "{}"}, [])
    assert upgrade.unlike(made_wheel(PIN), info, by_path=True) is None
    assert upgrade.unlike(made_wheel(PIN), info) == f"{INFO}/direct_url.json isn't in it"


@pytest.mark.parametrize("name, why", [
    ("erudition/more.py", "erudition/more.py isn't in it"), ("erudition/more.pyc", "erudition/more.pyc isn't in it"),
    (f"{INFO}/more", f"{INFO}/more isn't in it"), ("erudition/__pycache__/more.cpython-311.pyc", None), ("depone/more.py", None)])
def test_a_file_that_no_record_names_is_seen_in_the_wheels_own_folders(tmp_path, name, why):
    """Another package's wheel can put one there; what Python compiled is no file of anyone's."""
    info = _unpacked(tmp_path, made_wheel(PIN), {}, [])
    (tmp_path / name).parent.mkdir(exist_ok=True)
    (tmp_path / name).write_text("", encoding="utf-8")
    assert upgrade.unlike(made_wheel(PIN), info) == why


@pytest.mark.parametrize("more, why", [
    ({}, None),
    ({f"{INFO}/entry_points.txt": "[console_scripts]\nerudition = erudition:main\nEru = erudition:main\n"},
     "the wheel has a program with a capital letter in its name (Eru)"),
    ({f"{INFO}/entry_points.txt": "[gui_scripts]\nquokka = erudition:main\n"}, "the wheel has gui_scripts programs (quokka)"),
    ({f"erudition_mcp-{PIN}.data/scripts/erudition": ""}, f"the wheel has a .data folder (erudition_mcp-{PIN}.data/scripts/erudition)"),
    ({f"{INFO}/entry_points.txt": "erudition = x"}, "the wheel can't be read (File contains no section headers."),
], ids=["ours", "a capital letter", "a program with a window", "a data folder", "no entry points that can be read"])
def test_a_wheel_that_could_not_be_compared_is_named_before_an_install(more, why):
    found = upgrade.odd(made_wheel(PIN, more=more))
    assert found == why or (found or "").startswith(why or "none")


def test_what_is_no_wheel_is_named_too():
    assert (upgrade.odd(b"<html>") or "").startswith("the wheel can't be read (")


def test_the_pythons_a_wheel_runs_on_are_its_own_words():
    said = f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {PIN}\nRequires-Python: >=3.11\n\nRequires-Python: >=2\n"
    assert upgrade.python_wanted(made_wheel(PIN, more={f"{INFO}/METADATA": said})) == ">=3.11"
    assert upgrade.python_wanted(made_wheel(PIN)) is None


def test_a_wheel_with_a_data_folder_is_like_no_install(tmp_path):
    """uv takes such a file elsewhere, where nobody would compare it."""
    data = f"erudition_mcp-{PIN}.data/scripts/erudition"
    wheel = made_wheel(PIN, more=(data,))
    info = _unpacked(tmp_path, wheel, {data: None}, ["../../../bin/erudition"])
    assert upgrade.unlike(wheel, info) == f"{data} is missing"


def _raise(error: BaseException):
    def raising(*args, **kwargs):
        raise error
    return raising


@pytest.mark.parametrize(("target", "error", "reason"), [
    ("_run", subprocess.TimeoutExpired("uv", 600), "uv timed out after 600 s"),
    ("_run", FileNotFoundError(2, "No such file or directory"), "uv didn't start: [Errno 2] No such file or directory"),
    ("copy2", PermissionError(13, "Permission denied"), "couldn't copy {shim} aside ([Errno 13] Permission denied)"),
])
def test_an_install_that_cannot_run_is_rolled_back(world, capsys, monkeypatch, target, error, reason):
    """The timeout, the missing uv and the failed shim copy are faked; uv tool dir still runs the fake uv."""
    before = _tree(world["tools"], world["bin"])
    if target == "_run":
        real = upgrade._run
        monkeypatch.setattr(upgrade, "_run", lambda argv, timeout, env=None, cwd=None: (
            _raise(error)() if argv[1:3] == ["tool", "install"] else real(argv, timeout, env)))
    else:
        monkeypatch.setattr(upgrade.shutil, "copy2", _raise(error))

    code, out = _upgrade(world, capsys)

    reason = reason.format(shim=world["bin"] / "erudition")
    assert (code, out[-1]) == (1, f"❌ upgrade: install failed ({reason}); restored {INSTALLED}")
    assert _tree(world["tools"], world["bin"]) == before
    assert not world["prev"].exists()


def test_an_interrupted_install_whose_restore_fails_notes_the_manual_line(world, monkeypatch):
    def interrupted(uv, version, sha256, paths):
        paths.folder.mkdir()
        raise KeyboardInterrupt

    monkeypatch.setattr(upgrade, "_install", interrupted)
    monkeypatch.setattr(upgrade.shutil, "rmtree", _raise(PermissionError(13, "Permission denied")))

    with pytest.raises(KeyboardInterrupt) as raised:
        upgrade.replace_install(_child_paths(world), PIN, "", INSTALLED, "uv", shim=None)

    assert raised.value.__notes__ == [
        f"restoring {INSTALLED} failed too ([Errno 13] Permission denied); "
        f"repair by hand: uv tool install --force --no-cache erudition-mcp=={PIN}"]


def test_a_failed_restore_prints_both_errors_and_the_manual_line(world, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_UV_MODE", "fail")

    def stuck(path):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(upgrade.shutil, "rmtree", stuck)
    code, out = _upgrade(world, capsys)

    denied = PermissionError(13, "Permission denied", str(world["folder"]))
    assert out[-1] == (
        f"❌ upgrade: install failed (error: boom); restoring {INSTALLED} failed too "
        f"({denied}); "
        f"repair by hand: uv tool install --force --no-cache erudition-mcp=={PIN}"
    )
    assert code == 1


def test_a_leftover_prev_is_deleted_first(world, capsys):
    world["prev"].mkdir()
    (world["prev"] / "junk").write_text("x", encoding="utf-8")
    host = _host(world, platform="win32")

    code, _ = _upgrade(world, capsys, host=host)

    assert code == 0 and not world["prev"].exists()


def test_a_leftover_prev_still_in_use_on_windows_is_refused(world, capsys, monkeypatch):
    world["prev"].mkdir()

    def in_use(path):
        raise PermissionError(5, "Access is denied", str(path))

    monkeypatch.setattr(upgrade.shutil, "rmtree", in_use)
    code, out = _upgrade(world, capsys, host=_host(world, platform="win32"))

    assert out == [f"❌ upgrade: {world['prev']} is still in use by an old session; close it and rerun"]
    assert code == 1
    assert _installs(world) == [] and world["launched"] == []


@posix_only
def test_a_failing_doctor_keeps_the_install_and_exits_1(world, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_DOCTOR_EXIT", "1")

    code, out = _upgrade(world, capsys)

    assert out[-1] == f"❌ upgrade: {PIN} installed, but a doctor failed (see above)"
    assert code == 1
    assert f'"=={PIN}"' in _receipt_text(world)
    assert not world["prev"].exists()


@pytest.mark.parametrize(("doctor", "lines", "last", "code"), [
    (_raise(subprocess.TimeoutExpired("doctor", 120)), ["(timed out after 120 s)"],
     f"❌ upgrade: {PIN} installed, but a doctor failed (see above)", 1),
    (_raise(OSError(8, "Exec format error")), ["(didn't start: [Errno 8] Exec format error)"],
     f"❌ upgrade: {PIN} installed, but a doctor failed (see above)", 1),
    (lambda argv, timeout: subprocess.CompletedProcess(argv, 0, "doctor ran\n", ""), ["doctor ran"],
     f"✅ upgrade: {PIN} installed", 0),
], ids=["timeout", "unstartable", "prev-undeletable"])
def test_after_the_install_doctor_and_cleanup_failures_are_reported(world, capsys, monkeypatch, doctor, lines, last,
                                                                     code):
    """Each doctor run is faked; the third case also fails deleting `.prev` after a good install."""
    real = upgrade._run
    monkeypatch.setattr(upgrade, "_run", lambda argv, timeout, env=None, cwd=None: (
        doctor(argv, timeout) if argv[1] == "doctor" else real(argv, timeout, env)))
    warning = []
    if code == 0:
        monkeypatch.setattr(upgrade.shutil, "rmtree", _raise(PermissionError(13, "Permission denied")))
        warning = [f"⚠️ upgrade: couldn't delete {world['prev']} ([Errno 13] Permission denied)"]

    assert _upgrade(world, capsys) == (code, [
        f"↷ upgrade: installing {PIN} (was {INSTALLED}, pypi)", *warning,
        "── doctor ──", *lines, "── doctor --scope acme ──", *lines, last])


def _doctor_json(monkeypatch, *checks: dict, vault: str = "/v") -> None:
    """Make the fake doctor's `--json` print a schema-1 document of `checks`
    and exit as doctor would."""
    failed = any(check["status"] == "fail" for check in checks)
    doc = {"schema": 1, "erudition": "0.10.5", "generated_at": "2026-12-10T00:00:00Z", "host": "thisbox",
           "scope": None, "vault": vault, "checks": list(checks), "failed": failed}
    monkeypatch.setenv("FAKE_DOCTOR_JSON", json.dumps(doc))
    monkeypatch.setenv("FAKE_DOCTOR_EXIT", "1" if failed else "0")


VERSION_FAIL = {"id": "version", "status": "fail", "subject": None, "detail": f"0.10.5 installed, the vault expects {PIN}",
                "fix": "run erudition upgrade"}
VAULT_OK = {"id": "vault", "status": "ok", "subject": None, "detail": "found", "fix": None}


@posix_only
def test_a_rollback_off_the_pin_whose_only_failure_is_the_version_check_warns_and_exits_0(world, capsys, monkeypatch):
    _doctor_json(monkeypatch, VAULT_OK, VERSION_FAIL)

    code, out = _upgrade(world, capsys, "--to", "0.10.5", "--older")

    assert out == [
        f"↷ upgrade: installing 0.10.5 (was {INSTALLED}, pypi), downgrading",
        "── doctor ──",
        "Vault: /v",
        "✅ vault: found",
        f"❌ version: 0.10.5 installed, the vault expects {PIN} → run erudition upgrade",
        "── doctor --scope acme ──",
        "Vault: /v",
        "✅ vault: found",
        f"❌ version: 0.10.5 installed, the vault expects {PIN} → run erudition upgrade",
        f"⚠️ upgrade: 0.10.5 installed; the vault pins {PIN}, so doctor's version check fails until the pin changes",
    ]
    assert code == 0
    vault = str(world["vault"].resolve())
    assert [call["argv"] for call in _doctor_calls(world)] == [
        ["doctor", "--json", "--vault", vault],
        ["doctor", "--json", "--scope", "acme", "--vault", vault],
    ]


@posix_only
def test_a_rollback_off_the_pin_with_another_failing_check_still_exits_1(world, capsys, monkeypatch):
    hooks_fail = {"id": "hooks", "status": "fail", "subject": None, "detail": "missing", "fix": "run bootstrap"}
    _doctor_json(monkeypatch, VERSION_FAIL, hooks_fail)

    code, out = _upgrade(world, capsys, "--to", "0.10.5", "--older")

    assert "❌ hooks: missing → run bootstrap" in out
    assert out[-1] == "❌ upgrade: 0.10.5 installed, but a doctor failed (see above)"
    assert code == 1


@posix_only
def test_a_rollback_whose_doctor_exits_1_with_no_failing_record_is_a_doctor_failure(world, capsys, monkeypatch):
    _doctor_json(monkeypatch, VAULT_OK)
    monkeypatch.setenv("FAKE_DOCTOR_EXIT", "1")

    code, out = _upgrade(world, capsys, "--to", "0.10.5", "--older")

    assert out[-1] == "❌ upgrade: 0.10.5 installed, but a doctor failed (see above)"
    assert code == 1


@posix_only
def test_a_rollback_with_a_warning_beside_the_version_failure_still_warns_and_exits_0(world, capsys, monkeypatch):
    drifted = {"id": "skills", "status": "warn", "subject": None, "detail": "one skill drifted", "fix": None}
    _doctor_json(monkeypatch, VERSION_FAIL, drifted)

    code, out = _upgrade(world, capsys, "--to", "0.10.5", "--older")

    assert "⚠️ skills: one skill drifted" in out
    assert out[-1] == f"⚠️ upgrade: 0.10.5 installed; the vault pins {PIN}, so doctor's version check fails until the pin changes"
    assert code == 0


@posix_only
def test_a_rollback_whose_doctor_prints_no_json_is_a_doctor_failure(world, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_DOCTOR_JSON", "Traceback (most recent call last):")
    monkeypatch.setenv("FAKE_DOCTOR_EXIT", "1")

    code, out = _upgrade(world, capsys, "--to", "0.10.5", "--older")

    assert "Traceback (most recent call last):" in out
    assert out[-1] == "❌ upgrade: 0.10.5 installed, but a doctor failed (see above)"
    assert code == 1


# --- the work account ------------------------------------------------------


def test_a_work_account_is_refused(scoped):  # noqa: F811
    result = _cli(scoped, "upgrade", "--check", "--vault", str(scoped["vault"]), config_dir=scoped["config"])

    assert result.returncode == 1
    assert result.stdout == "Refused: only the personal account can run erudition upgrade (this is acme).\n"


# --- Windows ---------------------------------------------------------------


def _win_tree(world, *, others: bool) -> list[upgrade.Proc]:
    """This upgrade's chain (shell → trampoline → venv launcher → base
    interpreter, pid 300) and, with `others`, a session's server."""
    trampoline = str(world["bin"] / "erudition.exe")
    launcher = str(world["folder"] / "Scripts" / "python.exe")
    base = "C:/uv/python/cpython-3.13/python.exe"
    procs = [
        upgrade.Proc(10, 1, "C:/Windows/System32/cmd.exe"),
        upgrade.Proc(100, 10, trampoline),
        upgrade.Proc(200, 100, launcher),
        upgrade.Proc(300, 200, base),
        upgrade.Proc(500, 1, base),
    ]
    if others:
        procs += [upgrade.Proc(14092, 4092, trampoline), upgrade.Proc(2560, 14092, launcher),
                  upgrade.Proc(22780, 2560, base), upgrade.Proc(2561, 14092, str(world["folder"] / "Scripts" / "pythonw.exe"))]
    return procs


@pytest.mark.parametrize("args", [[], ["--to", "0.10.5", "--older"]], ids=["pin", "to"])
def test_windows_with_other_erudition_processes_says_what_to_run_once_they_ended(world, capsys, args):
    """Not uv's own command, which asks nobody who published the version."""
    host = _host(world, platform="win32", processes=lambda: _win_tree(world, others=True))

    code, out = _upgrade(world, capsys, *args, host=host)

    assert out == [
        "❌ upgrade: 3 erudition processes are running (14092, 2560, 2561); close every Claude session, "
        f"then run in a plain terminal: {' '.join(['erudition upgrade', *args])}"
    ]
    assert code == 1
    assert _installs(world) == [] and world["launched"] == []


def test_windows_check_counts_the_processes_and_fails_when_any_run(world, capsys):
    busy = _host(world, platform="win32", processes=lambda: _win_tree(world, others=True))
    idle = _host(world, platform="win32", processes=lambda: _win_tree(world, others=False))

    busy_code, busy_out = _upgrade(world, capsys, "--check", host=busy)
    idle_code, idle_out = _upgrade(world, capsys, "--check", host=idle)

    plan = f"↷ upgrade: would install {PIN} (installed {INSTALLED}, pypi)"
    assert busy_out[:2] == [plan, "  running erudition processes: 3"] and busy_out[2].startswith("❌ upgrade: 3 ")
    assert busy_code == 1
    assert (idle_code, idle_out) == (0, [plan, "  running erudition processes: 0"])


def test_windows_alone_hands_the_install_to_a_detached_child(world, capsys):
    host = _host(world, platform="win32", processes=lambda: _win_tree(world, others=False))
    before = _tree(world["tools"], world["bin"])

    code, out = _upgrade(world, capsys, host=host)

    assert out == [
        f"↷ upgrade: installing {PIN} (was {INSTALLED}, pypi)",
        "↷ upgrade: finishing in the background; start no erudition or Claude session for a minute, then run erudition upgrade --check for the result",
    ]
    assert code == 0
    assert _installs(world) == [] and _doctor_calls(world) == []
    assert _tree(world["tools"], world["bin"]) == before
    [(argv, log_root)] = world["launched"]
    script = world["tools"].parent / "erudition-mcp-upgrade.py"
    assert argv[:3] == ["C:/uv/python/cpython-3.13/python.exe", "-I", str(script)]
    assert script.read_text(encoding="utf-8") == Path(upgrade.__file__).read_text(encoding="utf-8")
    options = dict(zip(argv[3::2], argv[4::2], strict=True))
    assert options["--wait"] == "300,200,100"
    assert (options["--version"], options["--was"], options["--tools"]) == (PIN, INSTALLED, str(world["tools"]))
    wheel = world["wheels"] / f"erudition_mcp-{PIN}-py3-none-any.whl"
    assert options["--sha256"] == hashlib.sha256(made_wheel(PIN)).hexdigest() == hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert Path(options["--uv"]).stem == "uv"
    assert log_root == world["vault"].resolve()


@pytest.mark.parametrize(("failing", "refusal"), [
    ("processes", "❌ upgrade: couldn't list the running processes ([Errno 1] Snapshot failed)"),
    ("launch", "❌ upgrade: couldn't start the background install ([Errno 1] Snapshot failed); nothing changed"),
])
def test_windows_refuses_when_it_cannot_list_processes_or_start_the_child(world, capsys, failing, refusal):
    """The Toolhelp snapshot and the detached start are faked to fail."""
    overrides = {"processes": lambda: _win_tree(world, others=False), failing: _raise(OSError(1, "Snapshot failed"))}
    before = _tree(world["tools"], world["bin"])

    code, out = _upgrade(world, capsys, host=_host(world, platform="win32", **overrides))

    assert (code, out[-1]) == (1, refusal)
    assert _installs(world) == [] and _tree(world["tools"], world["bin"]) == before


def test_the_default_launcher_uses_launch_py_creation_flags(monkeypatch, tmp_path):
    flags = {"CREATE_NEW_PROCESS_GROUP": 0x200, "CREATE_NO_WINDOW": 0x08000000, "CREATE_BREAKAWAY_FROM_JOB": 0x01000000}
    for name, value in flags.items():
        monkeypatch.setattr(subprocess, name, value, raising=False)
    started: list = []
    monkeypatch.setattr(launch.subprocess, "Popen", lambda argv, **kwargs: started.append((argv, kwargs)))
    monkeypatch.setattr(sys, "platform", "win32")

    upgrade.launch_child(["base.exe", "-I", "script.py"], tmp_path)

    [(argv, kwargs)] = started
    assert argv == ["base.exe", "-I", "script.py"]
    assert kwargs["creationflags"] == sum(flags.values())


def test_the_base_interpreter_comes_from_pyvenv_cfg(tmp_path):
    home = tmp_path / "cpython-3.13"
    home.mkdir()
    (home / "python.exe").write_text("", encoding="utf-8")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {home}\nversion = 3.13.5\n", encoding="utf-8")

    assert upgrade.base_interpreter(tmp_path / "venv") == str(home / "python.exe")
    assert upgrade.base_interpreter(tmp_path / "no-venv") == getattr(sys, "_base_executable", sys.executable)


def _child_paths(world) -> upgrade.ToolPaths:
    return upgrade.ToolPaths(world["tools"], world["bin"])


def _uv() -> str:
    found = shutil.which("uv")
    assert found is not None
    return found


def _log_lines(world) -> list[str]:
    return world["log"].read_text(encoding="utf-8").splitlines()


def test_the_child_waits_for_the_chain_then_installs_and_logs(world):
    script = world["tools"].parent / "erudition-mcp-upgrade.py"
    shutil.copyfile(upgrade.__file__, script)
    polls = {"n": 0}

    def alive(pid):
        polls["n"] += 1
        return polls["n"] <= 3

    code = upgrade.finish_in_background(_child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [300, 200, 100],
                                        alive=alive, sleep=lambda s: None, processes=lambda: [])

    assert code == 0
    assert polls["n"] > 3
    assert not script.exists()
    assert _installs(world) == [_install_line(world, PIN)]
    assert list(world["wheels"].iterdir()) == []
    assert f'"=={PIN}"' in _receipt_text(world)
    assert not world["prev"].exists()
    assert re.fullmatch(rf"\S+ ok installed {re.escape(PIN)}", _log_lines(world)[-1])


def test_the_child_restores_the_folder_when_the_install_fails(world, monkeypatch):
    monkeypatch.setenv("FAKE_UV_MODE", "fail")
    before = _tree(world["tools"])

    code = upgrade.finish_in_background(_child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [300],
                                        alive=lambda pid: False, sleep=lambda s: None)

    assert code == 1
    assert _tree(world["tools"]) == before
    assert re.fullmatch(rf"\S+ failed install failed \(error: boom\); restored {re.escape(INSTALLED)}",
                        _log_lines(world)[-1])


def test_the_child_gives_up_when_erudition_started_during_the_wait(world):
    script = world["tools"].parent / "erudition-mcp-upgrade.py"
    shutil.copyfile(upgrade.__file__, script)
    before = _tree(world["tools"], world["bin"])
    started = [upgrade.Proc(300, 1, "C:/uv/python/cpython-3.13/python.exe"),
               upgrade.Proc(7000, 1, str(world["bin"] / "erudition.exe")),
               upgrade.Proc(7001, 7000, str(world["folder"] / "Scripts" / "python.exe"))]

    code = upgrade.finish_in_background(_child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [300],
                                        alive=lambda pid: False, sleep=lambda s: None, processes=lambda: started)

    assert code == 1
    assert _uv_calls(world) == []
    assert _tree(world["tools"], world["bin"]) == before
    assert re.fullmatch(r"\S+ failed gave up: 2 erudition processes started meanwhile \(7000, 7001\)",
                        _log_lines(world)[-1])
    assert not script.exists()


def test_the_child_gives_up_when_a_pid_never_exits(world):
    before = _tree(world["tools"], world["bin"])
    clock = iter(range(0, 1000, 7))

    code = upgrade.finish_in_background(_child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [300, 200],
                                        alive=lambda pid: pid == 200, sleep=lambda s: None, clock=lambda: next(clock))

    assert code == 1
    assert _uv_calls(world) == []
    assert _tree(world["tools"], world["bin"]) == before
    assert re.fullmatch(r"\S+ failed gave up after 60 s waiting for pid 200 to exit; nothing changed",
                        _log_lines(world)[-1])


@pytest.mark.parametrize(("case", "reason"), [
    ("no-listing", "gave up: couldn't list the running processes ([Errno 1] Snapshot failed); nothing changed"),
    ("prev-exists", "{prev} still exists; nothing changed"),
    ("folder-gone", "couldn't move {folder} aside ("),
])
def test_the_child_gives_up_and_changes_nothing(world, case, reason):
    if case == "prev-exists":
        world["prev"].mkdir()
    if case == "folder-gone":
        shutil.rmtree(world["folder"])
    judged = _fetched(world)
    before = _tree(world["tools"].parent, world["bin"])
    del before[str(world["wheels"] / f"erudition_mcp-{PIN}-py3-none-any.whl")]

    code = upgrade.finish_in_background(_child_paths(world), PIN, judged, INSTALLED, _uv(), [], alive=lambda pid: False,
                                        processes=_raise(OSError(1, "Snapshot failed")) if case == "no-listing"
                                        else lambda: [])

    assert code == 1 and _installs(world) == []
    line = _log_lines(world)[-1]
    assert f" failed {reason.format(prev=world['prev'], folder=world['folder'])}" in line
    assert line.endswith("; nothing changed")
    world["log"].unlink()
    assert _tree(world["tools"].parent, world["bin"]) == before


def test_the_next_check_prints_the_child_result_once(world, capsys):
    upgrade.finish_in_background(_child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [300],
                                 alive=lambda pid: False, sleep=lambda s: None)
    host = _host(world, platform="win32")

    _, first = _upgrade(world, capsys, "--check", host=host)
    _, second = _upgrade(world, capsys, "--check", host=host)

    assert re.fullmatch(rf"✅ upgrade: background run at \S+: installed {re.escape(PIN)}", first[0])
    asks = [f"↷ upgrade: to do: erudition doctor{scope}, which says whether it needs erudition bootstrap there" for scope in ("", " --scope acme")]
    assert first[1:3] == asks and not any("bootstrap" in line for line in second)
    assert not any("background run" in line for line in second)
    assert not world["log"].exists()
    assert world["log"].with_name("erudition-mcp-upgrade.log.seen").exists()


def test_a_child_that_failed_is_told_without_a_next_step(world, capsys):
    world["log"].write_text(f"2026-12-22T10:00:00 failed couldn't install {PIN}\n", encoding="utf-8")

    _, out = _upgrade(world, capsys, "--check", host=_host(world, platform="win32"))

    assert out[0] == f"❌ upgrade: background run at 2026-12-22T10:00:00: couldn't install {PIN}"
    assert not any("bootstrap" in line for line in out)


def test_a_log_that_cannot_be_marked_seen_is_printed_with_a_warning(world, capsys):
    upgrade.finish_in_background(_child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [], alive=lambda pid: False)
    seen = world["log"].with_name("erudition-mcp-upgrade.log.seen")
    (seen / "blocker").mkdir(parents=True)

    code, out = _upgrade(world, capsys, "--check", host=_host(world, platform="win32"))

    assert re.fullmatch(rf"✅ upgrade: background run at \S+: installed {re.escape(PIN)}", out[0])
    assert out[3].startswith(f"⚠️ upgrade: couldn't rename {world['log']} (")
    assert code == 0 and world["log"].exists()


def test_an_interrupted_run_that_cannot_be_restored_is_refused(world, capsys, monkeypatch):
    _killed_mid_install(world)
    monkeypatch.setattr(upgrade.os, "rename", _raise(PermissionError(13, "Permission denied")))

    code, out = _upgrade(world, capsys)

    assert (code, out) == (1, [
        f"❌ upgrade: couldn't restore {world['prev']} left by an interrupted run ([Errno 13] Permission denied)"])
    assert world["prev"].exists() and not world["folder"].exists()


def test_the_child_script_runs_alone_on_a_bare_interpreter(world, tmp_path):
    copy = tmp_path / "elsewhere" / "erudition-mcp-upgrade.py"
    copy.parent.mkdir()
    shutil.copyfile(upgrade.__file__, copy)
    base = getattr(sys, "_base_executable", sys.executable)
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait(timeout=30)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}

    result = subprocess.run(
        [base, "-I", str(copy), "--tools", str(world["tools"]), "--bin", str(world["bin"]),
         "--version", PIN, "--sha256", _fetched(world), "--was", INSTALLED, "--uv", _uv(), "--wait", str(gone.pid)],
        capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=tmp_path, env=env,
    )

    assert result.returncode == 0, result.stderr
    assert f'"=={PIN}"' in _receipt_text(world)
    assert _log_lines(world)[-1].endswith(f" ok installed {PIN}")


def test_alive_tells_a_running_pid_from_an_exited_one():
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait(timeout=30)

    assert upgrade._alive(os.getpid()) is True
    assert upgrade._alive(gone.pid) is False
    if sys.platform != "win32":
        assert upgrade._alive(1) is True  # init or launchd: a pid this user may not signal still counts


def test_a_held_launcher_is_seen_only_on_windows(tmp_path, monkeypatch):
    """A running image is faked by an `os.open` that refuses, as Windows does."""
    (tmp_path / "Scripts").mkdir()
    (tmp_path / "Scripts" / "python.exe").write_bytes(b"")

    real_open = os.open
    monkeypatch.setattr(upgrade.os, "open", _raise(PermissionError(13, "Permission denied")))
    monkeypatch.setattr(sys, "platform", "linux")
    assert upgrade.held_by_a_process(tmp_path) is False
    monkeypatch.setattr(sys, "platform", "win32")
    assert upgrade.held_by_a_process(tmp_path) is True
    monkeypatch.setattr(upgrade.os, "open", real_open)
    assert upgrade.held_by_a_process(tmp_path) is False


def test_the_lister_runs_on_every_platform():
    procs = upgrade.windows_processes()

    if sys.platform == "win32":
        assert procs
    else:
        assert procs == []


@pytest.mark.skipif(sys.platform != "win32", reason="the Toolhelp lister reads Windows processes")
def test_the_windows_lister_finds_this_process_and_its_parent_chain():
    procs = upgrade.windows_processes()
    by_pid = {proc.pid: proc for proc in procs}

    me = by_pid[os.getpid()]
    chain = upgrade.parent_chain(procs, os.getpid())

    assert me.image.lower().endswith(".exe")
    assert chain[0] == os.getpid() and me.ppid in chain
    assert upgrade.other_erudition_pids(procs, upgrade.ToolPaths(Path("C:/nowhere/tools"), Path("C:/nowhere/bin")),
                                        os.getpid()) == []


# --- the real uv -----------------------------------------------------------

REAL_UV = shutil.which("uv")


def _index(stand_in: StandIn, *wheels: tuple[str, bytes]) -> None:
    """`stand_in` lists the wheels as a package index does."""
    for name, data in wheels:
        stand_in.answers[f"/packages/{name}"] = data
        project = name.split("-")[0].replace("_", "-")
        link = f'<a href="/packages/{name}#sha256={hashlib.sha256(data).hexdigest()}">{name}</a>\n'
        listed = stand_in.answers.get(f"/simple/{project}/", (200, "text/html", b""))
        stand_in.answers[f"/simple/{project}/"] = (200, "text/html", listed[2] + link.encode())


@pytest.fixture
def real(world, monkeypatch):
    """The uv on PATH, with every folder of its own in the test's and PyPI's
    stand-in as its index. PIN needs `depone`, and the index has another
    file under PIN's name, which must not be taken for the judged one."""
    if REAL_UV is None:
        pytest.skip("uv isn't on the PATH")
    for name in [name for name in os.environ if name.startswith("UV_")]:
        monkeypatch.delenv(name)
    for name, folder in (("UV_TOOL_DIR", world["tools"]), ("UV_TOOL_BIN_DIR", world["bin"]), ("UV_CACHE_DIR", world["tmp"] / "uv-cache"),
                         ("XDG_CONFIG_HOME", world["home"] / ".config"), ("XDG_DATA_HOME", world["home"] / "data"),
                         ("APPDATA", world["home"] / "appdata"), ("LOCALAPPDATA", world["home"] / "localappdata"),
                         ("ERUDITION_HOME", world["tmp"] / "share" / "erudition")):
        monkeypatch.setenv(name, str(folder))
        assert own_temp.holds(os.environ[name])
    monkeypatch.setenv("UV_PYTHON", sys.executable)
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
    monkeypatch.setattr(upgrade, "PYPI_INDEX", f"{world['pypi'].url}/simple")
    for version in (PIN, "0.12.5"):
        release_of(world["pypi"], version, made_wheel(version, requires=("depone>=1",)))
        listed = f"erudition_mcp-{version}-py3-none-any.whl"
        judged = world["pypi"].answers[f"/packages/{listed}"]
        _index(world["pypi"], (listed, made_wheel(version, says="the index's", requires=("depone>=1",))))
        world["pypi"].answers[f"/packages/{listed}"] = judged
    _index(world["pypi"], ("depone-1.0-py3-none-any.whl", made_wheel("1.0", "depone")))
    return world


def _for_real(world, version: str) -> upgrade.Outcome:
    paths, wheel = _child_paths(world), upgrade.judged(version)
    upgrade.fetch(wheel, paths.wheels)
    return upgrade.replace_install(paths, version, wheel.sha256, INSTALLED, REAL_UV, shim=None)


def _what_is_installed(world) -> dict[str, str]:
    """Each installed package's own words."""
    [info] = upgrade.dist_infos(world["folder"])
    return {name: (info.parent / name / "__init__.py").read_text(encoding="utf-8").splitlines()[1].strip()
            for name in ("erudition", "depone")}


OURS = {"erudition": f"print('ours', '{PIN}')", "depone": "print('ours', '1.0')"}


@pytest.fixture
def elsewhere():
    """Another index: PIN of someone else's, and a newer `depone`."""
    stand_in = StandIn()
    _index(stand_in, (f"erudition_mcp-{PIN}-py3-none-any.whl", made_wheel(PIN, says="someone else's", requires=("depone>=1",))),
           ("depone-9.0-py3-none-any.whl", made_wheel("9.0", "depone", says="someone else's")))
    yield stand_in
    stand_in.close()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("named_by", ["the environment", "a uv.toml here", "the user's uv.toml"])
def test_an_index_of_the_users_is_never_asked_and_never_installed_from(real, elsewhere, monkeypatch, named_by):
    if named_by == "the environment":
        for name in ("UV_INDEX", "UV_DEFAULT_INDEX", "UV_INDEX_URL", "UV_EXTRA_INDEX_URL"):
            monkeypatch.setenv(name, f"{elsewhere.url}/simple")
        monkeypatch.setenv("UV_FIND_LINKS", f"{elsewhere.url}/simple/depone/")
    else:
        settings = f'find-links = ["{elsewhere.url}/simple/depone/"]\n[[index]]\nname = "theirs"\nurl = "{elsewhere.url}/simple"\n'
        here = [real["tmp"]] if named_by == "a uv.toml here" else [real["home"] / ".config" / "uv", real["home"] / "appdata" / "uv"]
        for folder in here:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "uv.toml").write_text(settings, encoding="utf-8")

    outcome = _for_real(real, PIN)

    assert outcome == upgrade.Outcome(True, f"installed {PIN}")
    assert _what_is_installed(real) == OURS
    assert elsewhere.asked == []


@pytest.mark.timeout(300)
@pytest.mark.parametrize("offered_by", ["a build number", "a narrower tag", "uv's cache"])
def test_another_build_of_the_version_is_never_the_one_installed(real, offered_by):
    """uv holds each of them for a better match than the judged wheel, or for
    the same. This one is the judged wheel and one more module. The
    stand-in's list gives no upload times, which PyPI's does."""
    other, more = made_wheel(PIN, requires=("depone>=1",), more=("erudition/more.py",)), "erudition/more.py"
    tag = {"a build number": "1-py3-none-any", "a narrower tag": f"cp3{sys.version_info.minor}-none-any"}.get(offered_by)
    if tag:
        _index(real["pypi"], (f"erudition_mcp-{PIN}-{tag}.whl", other))
    else:
        real["wheels"].mkdir()
        (real["wheels"] / f"erudition_mcp-{PIN}-py3-none-any.whl").write_bytes(other)
        subprocess.run([REAL_UV, "tool", "install", "--force", "--default-index", upgrade.PYPI_INDEX, "--find-links",
                        str(real["wheels"]), f"erudition-mcp=={PIN}"], check=True, capture_output=True, timeout=120)
        assert (upgrade.dist_infos(real["folder"])[0].parent / more).exists()

    assert _for_real(real, PIN) == upgrade.Outcome(True, f"installed {PIN}")
    assert _what_is_installed(real) == OURS and not (upgrade.dist_infos(real["folder"])[0].parent / more).exists()


@pytest.mark.timeout(300)
def test_after_an_install_uv_and_the_next_upgrade_still_work(real):
    """uv's receipt names the wheels folder, which is there and empty."""
    assert _for_real(real, PIN).ok
    (real["wheels"] / f"erudition_mcp-{PIN}-py3-none-any.whl").unlink()

    result = subprocess.run([REAL_UV, "tool", "upgrade", "erudition-mcp"], capture_output=True, text=True, encoding="utf-8", timeout=120)

    assert result.returncode == 0, result.stderr
    assert _what_is_installed(real) == OURS
    paths = _child_paths(real)
    assert upgrade._source(paths.folder) == "pypi"
    assert _for_real(real, "0.12.5") == upgrade.Outcome(True, "installed 0.12.5")


@posix_only
@pytest.mark.timeout(300)
def test_an_upgrade_with_the_real_uv_ends_in_a_program_that_runs(real, capsys):
    code, out = _upgrade(real, capsys, host=_host(real, which=lambda name: REAL_UV))

    assert (code, out) == (0, [
        f"↷ upgrade: installing {PIN} (was {INSTALLED}, pypi)", "── doctor ──", f"ours {PIN}",
        "── doctor --scope acme ──", f"ours {PIN}", f"✅ upgrade: {PIN} installed"])
    assert list(real["wheels"].iterdir()) == [] and not real["prev"].exists()


# --- erudition --version ---------------------------------------------------


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_prints_and_exits_without_starting_the_server(flag):
    proc = subprocess.Popen([sys.executable, "-m", "erudition", flag], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        code = proc.wait(timeout=30)
    finally:
        proc.kill()
        out, _ = proc.communicate(timeout=30)

    assert code == 0
    assert out.decode("utf-8").strip() == f"erudition {erudition.__version__}"


# --- the page's server -----------------------------------------------------

PAGE_SHIM = """#!/bin/sh
if [ "$1" = ui ]; then exec "{python}" -P -m erudition "$@"; fi
exec "{python}" "{doctor}" "$@"
"""

TELLING_SHIM = """#!/bin/sh
exec "{python}" -c 'import json, os, sys
names = ("CLAUDE_CONFIG_DIR", "ERUDITION_VAULT_PATH", "T3CODE_THREAD_ID")
with open(sys.argv[1], "a") as log:
    log.write(json.dumps([sys.argv[2:], [os.environ.get(name) for name in names]]) + "\\n")
print("only this line is told", file=sys.stderr)
sys.exit(int(os.environ.get("SHIM_EXIT", "0")))' "{log}" "$@"
"""


def _page_state(world) -> dict:
    path = world["vault"] / ".erudition" / "ui.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _shim(world, text: str) -> None:
    """The bin shim, and the one a new install brings."""
    for path in (world["bin"] / "erudition", Path(os.environ["FAKE_STUB"])):
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)


@pytest.fixture
def page(world, monkeypatch):
    """Starts the vault's real page server as a session start of `account`
    does, from a process that ends, and gives the bin dir a shim that can
    start it too."""
    _shim(world, PAGE_SHIM.format(python=sys.executable, doctor=world["tmp"] / "scripts" / "fake_doctor.py"))
    keeps_a_port_of_its_own(world["vault"])

    def start(account: str) -> dict:
        env = {"CLAUDE_CONFIG_DIR": str(world["home"] / ".claude-work" / ".claude")} if account == "acme" else {}
        subprocess.run([sys.executable, "-c", "import sys; from erudition import launch; launch.launch_server(sys.argv[1])",
                        str(world["vault"])], env=os.environ | env, check=True, timeout=60)
        until = time.monotonic() + 30
        while not _page_state(world):
            assert time.monotonic() < until
            time.sleep(0.05)
        monkeypatch.setenv("FAKE_PAGE_PID", str(_page_state(world)["pid"]))
        return _page_state(world)

    yield start
    if running := _page_state(world):
        with contextlib.suppress(OSError):
            os.kill(running["pid"], signal.SIGTERM)


@posix_only
@pytest.mark.parametrize("mode, code", [("ok", 0), ("fail", 1)])
@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_running_page_server_ends_before_uv_installs_and_runs_again(world, page, capsys, monkeypatch, account, mode, code):
    """The real server, for the account it ran for, at the same address."""
    before = page(account)
    assert before["account"] == account
    monkeypatch.setenv("FAKE_UV_MODE", mode)

    assert _upgrade(world, capsys)[0] == code

    [install] = [entry for entry in map(json.loads, (world["tmp"] / "uv.jsonl").read_text(encoding="utf-8").splitlines())
                 if entry["argv"][:2] == ["tool", "install"]]
    assert install["page"] is False, "it still ran when uv was called"
    after = _page_state(world)
    assert after["pid"] != before["pid"] and upgrade._alive(after["pid"])
    assert (after["account"], after["port"]) == (account, before["port"])


def test_windows_ends_the_page_server_before_it_counts_and_the_child_is_told_to_start_it(world, page, capsys):
    before, ran = page("acme"), []

    def processes():
        ran.append(upgrade._alive(before["pid"]))
        return _win_tree(world, others=False)

    code, out = _upgrade(world, capsys, host=_host(world, platform="win32", processes=processes))

    assert code == 0, out
    assert ran == [False], "it still ran when the others were counted"
    [(argv, _)] = world["launched"]
    options = dict(zip(argv[3::2], argv[4::2], strict=True))
    assert options["--page-vault"] == str(world["vault"].resolve())
    assert Path(options["--page-config"]) == world["home"] / ".claude-work" / ".claude"
    assert _page_state(world) == {}, "the child starts it once it has installed"


def _with_page(world, account: object = "personal", **overrides) -> tuple[upgrade.Host, list]:
    """A host whose page server ran for `account`: stopping it and starting it again are faked."""
    started: list = []
    fields = {"stop_page": lambda vault: {"account": account}, "start_page": lambda shim, page: started.append((shim, page))}
    return _host(world, **{**fields, **overrides}), started


@pytest.mark.parametrize("failing", ["others", "listing", "in use", "launch"])
def test_a_windows_upgrade_that_refuses_after_the_stop_starts_the_page_server_again(world, capsys, failing):
    broken = _raise(OSError(1, "Snapshot failed"))
    if failing == "in use":
        world["prev"].mkdir()
    host, started = _with_page(
        world, platform="win32", in_use=lambda path: True,
        processes=broken if failing == "listing" else lambda: _win_tree(world, others=failing == "others"),
        **({"launch": broken} if failing == "launch" else {}))

    code, out = _upgrade(world, capsys, host=host)

    assert code == 1 and out[-1].startswith("❌ upgrade: ")
    assert started == [([str(world["bin"] / "erudition.exe")], upgrade.Page(world["vault"].resolve(), None))]


def test_a_stopped_servers_launcher_that_ends_a_moment_later_is_no_reason_to_refuse(world, capsys):
    """On Windows the process that `ui.json` names is a child of uv's launchers."""
    counts = iter([True, True, False])
    host, started = _with_page(world, platform="win32", processes=lambda: _win_tree(world, others=next(counts)))

    code, out = _upgrade(world, capsys, host=host)

    assert code == 0 and len(world["launched"]) == 1, out
    assert started == [], "that is the child's to do: a server that runs holds the files it replaces"


def test_check_leaves_the_page_server_running_and_does_not_count_it(world, capsys):
    """`_win_tree`'s other session has two processes of the server's and one more."""
    (world["vault"] / ".erudition").mkdir(exist_ok=True)
    (world["vault"] / ".erudition" / "ui.json").write_text('{"pid": 22780}', encoding="utf-8")
    refuse = _raise(AssertionError("--check changes nothing"))
    host, _ = _with_page(world, platform="win32", stop_page=refuse, start_page=refuse,
                         processes=lambda: _win_tree(world, others=True))

    _, out = _upgrade(world, capsys, "--check", host=host)

    assert "  running erudition processes: 1" in out


@posix_only
@pytest.mark.parametrize("account, lock, starts", [
    ("personal", True, True), ("personal", False, True), ("acme", True, True), ("acme", False, False), ("ghost", True, False),
    (None, True, False), (7, True, False)])
def test_a_page_server_is_started_again_only_for_the_account_it_ran_for(world, capsys, account, lock, starts):
    """One whose account the lock doesn't know, or whose `ui.json` names none
    (an older version's), isn't started as personal, which may see more."""
    if not lock:
        (world["vault"] / access.LOCK_PATH).unlink()
    host, started = _with_page(world, account)

    code, out = _upgrade(world, capsys, host=host)

    config = world["home"] / ".claude-work" / ".claude" if account == "acme" else None
    assert started == ([([str(world["bin"] / "erudition")], upgrade.Page(world["vault"].resolve(), config))] if starts else [])
    assert any("the page's server was stopped and stays so" in line for line in out) is not starts
    assert code == 0


@posix_only
def test_a_page_server_that_does_not_start_again_is_said_and_the_install_counts(world, capsys):
    host, _ = _with_page(world, start_page=lambda shim, page: "the page's server didn't start again (boom)")

    code, out = _upgrade(world, capsys, host=host)

    assert code == 0 and "⚠️ upgrade: the page's server didn't start again (boom)" in out


@posix_only
@pytest.mark.parametrize("config", [None, "acme"])
def test_the_page_server_is_started_from_the_shim_as_its_account(world, monkeypatch, config):
    log = world["tmp"] / "shim.jsonl"
    _shim(world, TELLING_SHIM.format(python=sys.executable, log=log))
    folder = world["home"] / ".claude-work" / ".claude" if config else None
    monkeypatch.setenv("T3CODE_THREAD_ID", "t-1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/own")
    shim = world["bin"] / "erudition"

    assert upgrade.start_page([str(shim)], upgrade.Page(world["vault"], folder)) is None
    monkeypatch.setenv("SHIM_EXIT", "3")
    assert upgrade.start_page([str(shim)], upgrade.Page(world["vault"], folder)) == (
        "the page's server didn't start again (only this line is told)")
    shim.unlink()
    assert (upgrade.start_page([str(shim)], upgrade.Page(world["vault"], folder)) or "").startswith(
        "the page's server didn't start again ([Errno 2]")

    said = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert said == [[["ui", "--link"], [str(folder or "/own"), str(world["vault"]), None]]] * 2


@pytest.mark.parametrize("case", ["installed", "failed", "gave up"])
def test_the_child_starts_the_page_server_whatever_came_of_the_install(world, monkeypatch, case):
    if case == "failed":
        monkeypatch.setenv("FAKE_UV_MODE", "fail")
    asked = upgrade.Page(world["vault"], None)
    started: list = []

    def start(shim, page):
        started.append((shim, page, len(_installs(world))))
        return "the page's server didn't start again (boom)"

    upgrade.finish_in_background(
        _child_paths(world), PIN, _fetched(world), INSTALLED, _uv(), [300], alive=lambda pid: False, sleep=lambda s: None, page=asked, start=start,
        processes=lambda: _win_tree(world, others=True) if case == "gave up" else [])

    assert started == [([str(world["bin"] / ("erudition.exe" if sys.platform == "win32" else "erudition"))], asked, int(case != "gave up"))]
    assert _log_lines(world)[-1].endswith("; the page's server didn't start again (boom)")


@posix_only
@pytest.mark.parametrize("config", ["", "acme"])
def test_the_child_script_starts_the_page_server_on_a_bare_interpreter(world, config):
    """Told so by its arguments; without them (the tests above) it starts none."""
    log = world["tmp"] / "shim.jsonl"
    _shim(world, TELLING_SHIM.format(python=sys.executable, log=log))
    copy = world["tmp"] / "erudition-mcp-upgrade.py"
    shutil.copyfile(upgrade.__file__, copy)
    folder = str(world["home"] / ".claude-work" / ".claude") if config else ""

    result = subprocess.run(
        [getattr(sys, "_base_executable", sys.executable), "-I", str(copy), "--tools", str(world["tools"]), "--bin", str(world["bin"]),
         "--version", PIN, "--sha256", _fetched(world), "--was", INSTALLED, "--uv", _uv(), "--page-vault", str(world["vault"]), "--page-config", folder],
        capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=world["tmp"])

    assert result.returncode == 0, result.stderr
    [(argv, env)] = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert argv == ["ui", "--link"] and env == [folder or None, str(world["vault"]), None]
