"""Code rules over erudition/ and its packages, from Erudition's own bug history (v4/05).

Each rule turns a bug class that shipped once into a failing test:
R1 a subprocess without a timeout hung a hook; R2 an unchecked return code
hid a failed git step; R3 git calls scattered over modules each grew their own
encoding and timeout bugs; R4 `text=True` without `encoding=` decoded git's
UTF-8 as cp1252 on Windows and let the redaction scan fail open. R5 keeps
comments to what external behavior forces: anything else about our own code
belongs in a name, a type, a test or a docstring. R6 keeps the loading of the
config, the manifest and the note interface in one place: 19 modules each called
the loaders, and which ones follow `manifest_path` or skip a config file a
session can write was held by no test (v19/08). R7 lets only `programs.py` look
for a program, and no program be started by a bare name: Windows then runs one
that lies in the current folder, which is the repo a session was opened in (v21/29).
Python started with `-m` looks for the module there too, on every system, unless
it is told `-P` or `-I`. R8 has every start name its stdin: below the MCP server
the inherited one is the client's next request, and what reads it ends the
session or waits for ever (v21/29). R9 keeps the version the vault wants to
one reader: five modules read the manifest's `erudition_version`, and one that
still did would go by the floor alone (v21/08).

A failure names the rule, file:line and the fix.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "erudition"

SUBPROCESS_CALLS = {"run", "check_output", "Popen"}
POPEN_ALLOWED = {"launch.py", "summarise.py", "installed.py", "launcher/windows.py"}
UNBOUNDED_POPEN = {"launch.py", "launcher/windows.py"}
"""`launch.py` never waits for what it starts. The launcher stands in for the
version it starts, which can be an MCP server, and waits as long as that runs."""
GIT_MODULE = "git_utils.py"


def _modules(package: Path = PACKAGE) -> list[tuple[str, ast.Module]]:
    return [(name, ast.parse(source, filename=name)) for name, source in _sources(package)]


def _subprocess_name(call: ast.Call) -> str | None:
    """`run`, `check_output` or `Popen` for a `subprocess.<name>(...)` call."""
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr in SUBPROCESS_CALLS
        and isinstance(func.value, ast.Name)
        and func.value.id == "subprocess"
    ):
        return func.attr
    return None


def _keyword(call: ast.Call, name: str) -> ast.keyword | None:
    return next((k for k in call.keywords if k.arg == name), None)


def _is_true(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _functions(tree: ast.Module):
    """Every function, plus the module body as a pseudo-function."""
    yield tree
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _own_nodes(scope: ast.AST):
    """Nodes inside `scope` but not inside a nested function."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))


def _bounds_popen(scope: ast.AST) -> bool:
    """Whether the function waits on its process, and every wait has a
    timeout: one unbounded `communicate()` hangs even when a fallback wait
    after it is bounded (v4/09 reintroduced the summariser hang that way)."""
    waits = [
        node
        for node in _own_nodes(scope)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("wait", "communicate")
    ]
    return bool(waits) and all(_keyword(node, "timeout") is not None for node in waits)


def r1_timeout(modules) -> list[str]:
    problems = []
    for name, tree in modules:
        for scope in _functions(tree):
            for node in _own_nodes(scope):
                if not isinstance(node, ast.Call):
                    continue
                kind = _subprocess_name(node)
                if kind in ("run", "check_output") and _keyword(node, "timeout") is None:
                    problems.append(
                        f"R1 {name}:{node.lineno}: subprocess.{kind} without timeout=; "
                        "pass timeout= so a stuck child can't hang a hook"
                    )
                elif kind == "Popen":
                    if name not in POPEN_ALLOWED:
                        problems.append(
                            f"R1 {name}:{node.lineno}: subprocess.Popen outside "
                            f"{', '.join(sorted(POPEN_ALLOWED))}; use subprocess.run with timeout="
                        )
                    elif name not in UNBOUNDED_POPEN and not _bounds_popen(scope):
                        problems.append(
                            f"R1 {name}:{node.lineno}: subprocess.Popen waited on without a timeout, or never; "
                            "give every .wait() and .communicate() in the same function a timeout="
                        )
    return problems


def r2_returncode(modules) -> list[str]:
    problems = []
    for name, tree in modules:
        for scope in _functions(tree):
            own = list(_own_nodes(scope))
            returned = {id(n.value) for n in own if isinstance(n, ast.Return) and n.value is not None}
            returned_names = {
                n.value.id for n in own if isinstance(n, ast.Return) and isinstance(n.value, ast.Name)
            }
            read = {
                n.value.id
                for n in own
                if isinstance(n, ast.Attribute) and n.attr == "returncode" and isinstance(n.value, ast.Name)
            }
            assigned = {}
            for n in own:
                if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    assigned[id(n.value)] = n.targets[0].id
            for node in own:
                if not isinstance(node, ast.Call) or _subprocess_name(node) != "run":
                    continue
                if _is_true(getattr(_keyword(node, "check"), "value", None)) or id(node) in returned:
                    continue
                target = assigned.get(id(node))
                if target is not None and (target in read or target in returned_names):
                    continue
                problems.append(
                    f"R2 {name}:{node.lineno}: subprocess.run result never checked; "
                    "pass check=True, read .returncode in this function, or return the result"
                )
    return problems


def r3_one_git_module(modules) -> list[str]:
    problems = []
    for name, tree in modules:
        if name == GIT_MODULE:
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.List)
                and node.elts
                and isinstance(node.elts[0], ast.Constant)
                and node.elts[0].value == "git"
            ):
                problems.append(
                    f"R3 {name}:{node.lineno}: a git argv outside {GIT_MODULE}; "
                    "call git_utils.run_git(repo, *args, timeout=...)"
                )
    return problems


def r4_encoding(modules) -> list[str]:
    problems = []
    for name, tree in modules:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or _subprocess_name(node) is None:
                continue
            text = _keyword(node, "text") or _keyword(node, "universal_newlines")
            if text is not None and _is_true(text.value) and _keyword(node, "encoding") is None:
                problems.append(
                    f"R4 {name}:{node.lineno}: text=True without encoding=; "
                    'pass encoding="utf-8", errors="replace" (the locale default is cp1252 on Windows)'
                )
    return problems


COMMENT_PREFIXES = ("# platform:", "# type: ignore", "# noqa")


def r5_comments(sources: list[tuple[str, str]]) -> list[str]:
    problems = []
    for name, source in sources:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT and not token.string.startswith(COMMENT_PREFIXES):
                problems.append(
                    f"R5 {name}:{token.start[0]}: a surprise in our own code gets a rename, a type or a test; "
                    "a forced external behavior gets `# platform:`"
                )
    return problems


LOADER_HOMES = {"load_config": "config.py", "load_manifest": "vault.py", "load_interface": "vault.py"}


def r6_one_loader(modules: list[tuple[str, ast.Module]]) -> list[str]:
    problems = []
    for name, tree in modules:
        for node in ast.walk(tree):
            used = {ast.Name: "id", ast.Attribute: "attr", ast.alias: "name"}.get(type(node))
            loader = getattr(node, used) if used else None
            if loader in LOADER_HOMES and name != LOADER_HOMES[loader]:
                problems.append(
                    f"R6 {name}:{node.lineno}: {loader} outside {LOADER_HOMES[loader]}; a config comes from "
                    "config.from_working_folder, from_project_folder or from_machine, the rest from vault.Vault"
                )
            match node:
                case ast.Call(func=ast.Name("Vault") | ast.Attribute(attr="Vault"), args=[ast.Attribute(attr="vault_path")], keywords=[]):
                    problems.append(f"R6 {name}:{node.lineno}: Vault(….vault_path) drops the config's manifest_path; use Vault.of(config)")
    return problems


PROGRAMS_MODULE = "programs.py"
STARTERS = {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput", "create_subprocess_exec",
            "create_subprocess_shell", "_run", "capture", "launch_detached"}
BY_THE_SYSTEM = re.compile(r"os\.(system|popen|startfile|(exec|spawn|posix_spawn)\w*)")
FULL_PATH = re.compile(r"/|[A-Za-z]:[\\/]")


def _bare_name(node: ast.AST | None, known: dict[str, ast.expr]) -> str | None:
    """The program that an argument, or the head of an argv, names without a
    full path. `known` holds what a name in it was set to."""
    match node:
        case ast.Constant(value=str(name)):
            return None if FULL_PATH.match(name) else name
        case ast.List(elts=[head, *_]) | ast.Tuple(elts=[head, *_]) | ast.Starred(value=head) | ast.BinOp(left=head) | ast.JoinedStr(values=[head, *_]):
            return _bare_name(head, known)
        case ast.BoolOp(op=ast.Or(), values=[ast.Call(func=ast.Attribute(value=ast.Name("programs"), attr="find")), instead, *_]):
            return ast.unparse(instead)
        case ast.BoolOp(values=choices):
            return next(filter(None, (_bare_name(choice, known) for choice in choices)), None)
        case ast.IfExp(body=first, orelse=second):
            return _bare_name(first, known) or _bare_name(second, known)
        case ast.Name(id=name) if name in known:
            return _bare_name(known[name], {other: value for other, value in known.items() if other != name})
    return None


def _set_in(scope: ast.AST) -> dict[str, ast.expr]:
    return {target.id: node.value for node in _own_nodes(scope) if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]) if isinstance(target, ast.Name)}


def _module_from_here(node: ast.AST) -> bool:
    """Whether an argv, or a part of one, has Python look for a module in the current folder."""
    if not isinstance(node, (ast.List, ast.Tuple)):
        return False
    words = [ast.unparse(word) for word in node.elts]
    if "sys.executable" not in words or "'-m'" not in words:
        return False
    return not {"'-P'", "'-I'"} & set(words[:words.index("'-m'")])


def r7_programs_by_their_full_path(modules: list[tuple[str, ast.Module]]) -> list[str]:
    problems = []
    for name, tree in modules:
        if name == PROGRAMS_MODULE:
            continue
        for node in ast.walk(tree):
            match node:
                case ast.Attribute(value=ast.Name("shutil"), attr="which") | ast.alias("which"):
                    problems.append(f"R7 {name}:{node.lineno}: shutil.which outside {PROGRAMS_MODULE}; use programs.find")
        problems += [f"R7 {name}:{node.lineno}: python -m takes a module of the current folder first; pass -P before it"
                     for node in ast.walk(tree) if _module_from_here(node)]
        of_the_module = _set_in(tree)
        for scope in _functions(tree):
            known = {**of_the_module, **_set_in(scope)}
            for call in (node for node in _own_nodes(scope) if isinstance(node, ast.Call)):
                called = ast.unparse(call.func) if isinstance(call.func, (ast.Name, ast.Attribute)) else ""
                if called.rsplit(".", 1)[-1] not in STARTERS and not BY_THE_SYSTEM.fullmatch(called):
                    continue
                given = [*call.args[:1], *(k.value for k in call.keywords if k.arg in ("args", "argv", "executable"))]
                for bare in filter(None, (_bare_name(argument, known) for argument in given)):
                    problems.append(f"R7 {name}:{call.lineno}: {called} starts {bare} by a bare name, which on Windows may lie in "
                                    "the current folder; pass programs.find(...) or programs.require(...)")
    return problems


def r8_stdin(modules: list[tuple[str, ast.Module]]) -> list[str]:
    problems = []
    for name, tree in modules:
        for scope in _functions(tree):
            in_a_dict = {key.value for node in _own_nodes(scope) if isinstance(node, ast.Dict) for key in node.keys if isinstance(key, ast.Constant)}
            for call in (node for node in _own_nodes(scope) if isinstance(node, ast.Call) and _subprocess_name(node)):
                named = {keyword.arg for keyword in call.keywords}
                if not named & {"stdin", "input"} and not (None in named and in_a_dict & {"stdin", "input"}):
                    problems.append(f"R8 {name}:{call.lineno}: subprocess.{_subprocess_name(call)} without stdin= or input=; pass "
                                    "stdin=subprocess.DEVNULL (below the MCP server the inherited one is the client's)")
    return problems


PIN_HOMES = {"manifest.py", "vault.py"}


def r9_one_pin(modules: list[tuple[str, ast.Module]]) -> list[str]:
    problems = []
    for name, tree in modules:
        for node in ast.walk(tree) if name not in PIN_HOMES else ():
            match node:
                case ast.Attribute(attr="erudition_version") | ast.Constant(value="erudition_version"):
                    problems.append(
                        f"R9 {name}:{node.lineno}: the manifest's erudition_version is the floor, and "
                        "System/pins.toml may name more; ask vault.Vault(…).pin"
                    )
    return problems


def _sources(package: Path = PACKAGE) -> list[tuple[str, str]]:
    """Every module with its path in the package, such as `launcher/windows.py`."""
    return [(p.relative_to(package).as_posix(), p.read_text(encoding="utf-8")) for p in sorted(package.rglob("*.py"))]


def _report(problems: list[str]) -> str:
    return "\n" + "\n".join(problems)


def test_r1_every_subprocess_has_a_timeout():
    problems = r1_timeout(_modules())
    assert not problems, _report(problems)


def test_r2_every_subprocess_run_result_is_checked():
    problems = r2_returncode(_modules())
    assert not problems, _report(problems)


def test_r3_git_runs_only_through_git_utils():
    problems = r3_one_git_module(_modules())
    assert not problems, _report(problems)


def test_r4_text_mode_names_its_encoding():
    problems = r4_encoding(_modules())
    assert not problems, _report(problems)


def test_r5_comments_name_an_external_cause():
    problems = r5_comments(_sources())
    assert not problems, _report(problems)


def test_r6_the_vaults_files_are_loaded_in_one_place():
    problems = r6_one_loader(_modules())
    assert not problems, _report(problems)


def test_r7_programs_are_started_by_their_full_path():
    problems = r7_programs_by_their_full_path(_modules())
    assert not problems, _report(problems)


def test_r8_every_start_names_its_stdin():
    problems = r8_stdin(_modules())
    assert not problems, _report(problems)


def test_r9_the_wanted_version_is_read_in_one_place():
    problems = r9_one_pin(_modules())
    assert not problems, _report(problems)


def named_after_work(names: list[str]) -> list[str]:
    """The files in `tests/` that are called after a version, a sweep or a round of fixes: where a test came from, which
    leads nobody who changes what it tests to it. `test_canary_v6.py` is named in the docs and in many old specs."""
    return [f"tests/{name}: put its tests into the file of what they test (tests/test_<module>*.py)"
            for name in names if re.search(r"_v\d|sweep|(?<!pre)(?<!suf)(?<!af)fixes|_(bug|hot)?fix\d*[_.]", name) and name != "test_canary_v6.py"]


def test_no_file_of_tests_is_named_after_a_version_or_a_sweep():
    problems = named_after_work(sorted(p.name for p in Path(__file__).parent.glob("*.py")))
    assert problems == [], _report(problems)
    for name in ("test_bug_sweep_v8.py", "test_smoke_fixes.py", "test_review_fixes_two.py", "test_fixes2.py", "test_hotfixes.py", "test_bugfix.py", "test_home_v2.py"):
        assert len(named_after_work([name])) == 1, name
    assert named_after_work(["test_canary_v6.py", "test_versions.py", "test_prefixes.py"]) == []


def test_the_tests_ask_own_temp_where_they_are():
    """Four files looked for the name pytest gives its temp folder, and CI on
    Windows names another one: their tests failed there and nowhere else."""
    name = "pytest" + "-of"
    found = [path.name for path in Path(__file__).parent.glob("*.py") if name in path.read_text(encoding="utf-8")]
    assert not found, f"ask own_temp.holds(path) for {name!r} in: {', '.join(found)}"


def test_the_rules_read_the_packages_in_it_too():
    assert {"launcher/__init__.py", "launcher/windows.py", "versions.py"} <= {name for name, _ in _sources()}


# The rules themselves, against code that breaks them.

BROKEN = '''
import subprocess

def status():
    subprocess.run(["git", "status"], capture_output=True, text=True)

def spawn():
    subprocess.Popen(["claude"])
'''

FINE = '''
import subprocess

def checked():
    result = subprocess.run(["claude"], capture_output=True, text=True, encoding="utf-8", timeout=5)
    return result.stdout if result.returncode == 0 else ""

def returned():
    return subprocess.run(["claude"], timeout=5)

def strict():
    subprocess.run(["claude"], timeout=5, check=True)
'''


def _parsed(source: str, name: str = "render.py"):
    return [(name, ast.parse(source))]


def test_each_rule_flags_its_bug_class():
    broken = _parsed(BROKEN)
    assert [p.split(":")[0] for p in r1_timeout(broken)] == ["R1 render.py", "R1 render.py"]
    assert len(r2_returncode(broken)) == 1
    assert len(r3_one_git_module(broken)) == 1
    assert len(r4_encoding(broken)) == 1


def test_rules_pass_code_that_follows_them():
    fine = _parsed(FINE)
    assert r1_timeout(fine) == r2_returncode(fine) == r3_one_git_module(fine) == r4_encoding(fine) == []


def test_popen_in_an_allowed_module_must_still_be_bounded():
    unbounded = _parsed("import subprocess\ndef f():\n    p = subprocess.Popen(['x'])\n    p.wait()\n", "summarise.py")
    bounded = _parsed("import subprocess\ndef f():\n    p = subprocess.Popen(['x'])\n    p.wait(timeout=3)\n", "summarise.py")
    detached = _parsed("import subprocess\ndef f():\n    subprocess.Popen(['x'])\n", "launch.py")
    unbounded_first_wait = _parsed(
        "import subprocess\ndef f():\n    p = subprocess.Popen(['x'])\n    try:\n        p.communicate('in')\n"
        "    except subprocess.TimeoutExpired:\n        p.communicate(timeout=5)\n",
        "summarise.py",
    )
    assert len(r1_timeout(unbounded)) == 1
    assert len(r1_timeout(unbounded_first_wait)) == 1
    assert r1_timeout(bounded) == r1_timeout(detached) == []


def test_r5_flags_a_plain_comment_and_passes_the_allowed_prefixes():
    source = "\n".join([
        "x = 1  # TODO fix later",
        "# platform: git prints hints after the first line",
        "y = 2  # type: ignore[assignment]",
        "z = 3  # noqa: BLE001 - reason",
        "s = '# not a comment'",
        "",
    ])
    problems = r5_comments([("render.py", source)])
    assert [p.split(": a surprise")[0] for p in problems] == ["R5 render.py:1"]


def test_r6_flags_a_loader_however_it_is_reached():
    for source in (
        "from erudition.manifest import load_manifest\n",
        "from erudition import interface\nx = interface.load_interface(vault, manifest)\n",
        "x = load_config(in_cwd=False)\n",
        "x = Vault(config.vault_path).manifest\n",
        "x = vault.Vault(self.config.vault_path)\n",
    ):
        assert len(r6_one_loader(_parsed(source))) == 1, source
    assert r6_one_loader(_parsed("from erudition.vault import Vault\nx = Vault(vault).manifest\n")) == []
    assert r6_one_loader(_parsed("x = Vault(config.vault_path, config.manifest_path)\ny = Vault.of(config)\n")) == []
    assert r6_one_loader(_parsed("x = load_manifest(path)\n", "vault.py")) == []
    assert len(r6_one_loader(_parsed("x = load_manifest(path)\n", "config.py"))) == 1


def test_r7_flags_a_search_or_a_bare_start_however_it_is_written():
    for source in (
        "import shutil\nx = shutil.which('git')\n",
        "from shutil import which\n",
        "import shutil\nlook = shutil.which\n",
        "import subprocess\nsubprocess.run(['git', 'status'], timeout=5)\n",
        "import subprocess\nsubprocess.run(args=('git', 'status'), timeout=5)\n",
        "import subprocess\nsubprocess.Popen(['uv', *args] + more)\n",
        "import subprocess\nsubprocess.run('git status', shell=True, timeout=5)\n",
        "import subprocess\nsubprocess.run([git, 'status'], executable='git', timeout=5)\n",
        "from subprocess import run\nrun(['bin/tool'])\n",
        "import subprocess\ndef f():\n    argv = ['git', 'status']\n    subprocess.run(argv, timeout=5)\n",
        "import os, subprocess\ndef f():\n    t3 = os.environ.get('T3') or 't3'\n    subprocess.run([t3, 'show'], timeout=5)\n",
        "from erudition import summarise\nsummarise.run(['claude'], '', 5, None, {})\n",
        "import os\nos.system('git status')\n",
        "import os\nos.execvp('git', argv)\n",
        "import subprocess\ndef f():\n    argv: list[str] = ['uv', 'tool']\n    subprocess.run(argv, timeout=5)\n",
        "import subprocess\nfrom erudition import programs\ndef f(name):\n    subprocess.run([programs.find(name) or name], timeout=5)\n",
        "import subprocess\nfrom erudition import programs\ndef f(name):\n    exe = programs.find(name) or name\n    subprocess.run([exe], timeout=5)\n",
        "import sys\nargv = [sys.executable, '-m', 'erudition', *args]\n",
        "import sys\nARGV = (sys.executable, '-m', 'erudition', '-P')\n",
    ):
        assert len(r7_programs_by_their_full_path(_parsed(source))) == 1, source


def test_r7_passes_a_start_by_a_full_path():
    for source in (
        "import subprocess, sys\nsubprocess.run([sys.executable, '-P', '-m', 'erudition'], timeout=5)\n",
        "import sys\nargv = [sys.executable, '-I', '-m', 'erudition']\n",
        "import subprocess\nsubprocess.run(['/usr/sbin/scutil', '--get'], timeout=5)\n",
        "import subprocess\nfrom erudition import programs\nsubprocess.run([programs.require('git'), 'status'], timeout=5)\n",
        "from erudition import programs, summarise\nclaude = programs.find('claude')\nsummarise.run([claude, '-p'], '', 5, None, {})\n",
        "words = ' '.join(['uv', 'tool', 'dir'])\n",
        "uv = host.which('uv')\n",
    ):
        assert r7_programs_by_their_full_path(_parsed(source)) == [], source
    assert r7_programs_by_their_full_path(_parsed("import shutil\nx = shutil.which('git')\n", "programs.py")) == []


def test_r8_flags_a_start_that_inherits_its_stdin():
    for given, flagged in (("", True), (", stdin=subprocess.DEVNULL", False), (", input=text", False), (", **options", True)):
        assert bool(r8_stdin(_parsed(f"import subprocess\ndef f(text, options):\n    subprocess.run([one]{given})\n"))) == flagged, given
    for key, flagged in (("stdin", False), ("cwd", True)):
        source = f"import subprocess\ndef f():\n    options = {{'{key}': 1}}\n    subprocess.Popen([one], **options)\n"
        assert bool(r8_stdin(_parsed(source))) == flagged, key


def test_r9_flags_the_manifests_version_however_it_is_read():
    for source in (
        "x = manifest.erudition_version\n",
        "x = Vault(vault).manifest.erudition_version\n",
        'x = getattr(manifest, "erudition_version")\n',
        'x = tomllib.loads(text)["erudition_version"]\n',
    ):
        assert len(r9_one_pin(_parsed(source))) == 1, source
        assert r9_one_pin(_parsed(source, "vault.py")) == []
    assert r9_one_pin(_parsed("x = Vault(vault).pin.version\n")) == []
