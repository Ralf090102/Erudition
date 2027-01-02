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
still did would go by the floor alone (v21/08). R10 lets only `dailynote.py` make
a folder in the vault: whoever makes one together with those above it makes the
vault too, so what was written to one that a person had moved lay in a new folder
at its old place, told as saved (v23). R11 reads `tests/` and `scripts/` too: a
server of `http.server` asks the network for the name of its address as it begins,
and the first of a process waited 35 s for that on GitHub's Macs, where nobody
answers it (v23). R12 forgets nothing that writes: which function is in the middle of
a write when the power of a program ends was asked of two readers, and a list that
people keep is out of date with the next change. Each is played by an operation of
`tests/operations/`, which its `.seen` lists say, or excused there with a reason (v26).

A failure names the rule, file:line and the fix.

The `CLAUDE.md` files are held to a length here too: every session that works on
the repo pays for them, and the one there was had grown to 6,609 words (v25/12).
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections.abc import Collection, Iterator
from pathlib import Path

import pytest

import moments
from operations import writers

PACKAGE = Path(__file__).resolve().parent.parent / "erudition"
REPO = PACKAGE.parent

SUBPROCESS_CALLS = {"run", "check_output", "Popen"}
POPEN_ALLOWED = {"denyrules.py", "launch.py", "summarise.py", "installed.py", "launcher/windows.py"}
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


MAKES_ALL_ABOVE = {
    ("access_cli.py", "export"): "the folder of an export, which is refused inside the vault",
    ("bootstrap.py", "write"): "an account's config folder, or the machine's",
    ("bootstrap.py", "link_skills"): "the skills of an account's config folder",
    ("bootstrap.py", "run_scope"): "an account's config folder",
    ("dailynote.py", "ensure_workdir"): "a folder that isn't a vault's `.erudition`",
    ("dailynote.py", "_replace_while"): "the folder of a file outside the vault",
    ("memory_sync.py", "mirror"): "the memory folder of an account",
    ("summarise.py", "work_dir"): "a folder in the temp folder",
    ("versions.py", "locked"): "the folder of the versions",
    ("versions.py", "_take_the_place"): "the folder of the launcher",
}


def r10_no_vault_anew(modules: list[tuple[str, ast.Module]]) -> list[str]:
    problems = []
    for name, tree in modules:
        for scope in _functions(tree):
            for call in (node for node in _own_nodes(scope) if isinstance(node, ast.Call)):
                called = getattr(call.func, "attr", getattr(call.func, "id", None))
                is_the_systems = isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "os"
                by_place = not is_the_systems and len(call.args) > 1 and not (isinstance(call.args[1], ast.Constant) and call.args[1].value is False)
                makes_all = called == "makedirs" or called == "mkdir" and (_keyword(call, "parents") or by_place)
                if makes_all and (name, getattr(scope, "name", None)) not in MAKES_ALL_ABOVE:
                    problems.append(
                        f"R10 {name}:{call.lineno}: makes the vault anew after a person moved it; use dailynote.make_in, "
                        "or name the function in MAKES_ALL_ABOVE when its folder is never in the vault"
                    )
    return problems


ASKS_FOR_ITS_NAME = re.compile(r"(Threading)?HTTPS?Server|WSGIServer")


def r11_no_server_asks_for_its_name(modules: list[tuple[str, ast.Module]]) -> list[str]:
    """A class with a `server_bind` of its own may derive from such a server, but that method may not pass the question on."""
    problems = []
    for name, tree in modules:
        own = {id(base) for made in ast.walk(tree) if isinstance(made, ast.ClassDef) and any(getattr(part, "name", None) == "server_bind" for part in made.body) for base in made.bases}
        for node in ast.walk(tree):
            is_one = ASKS_FOR_ITS_NAME.fullmatch(getattr(node, "attr", getattr(node, "id", ""))) and id(node) not in own
            is_renamed = isinstance(node, ast.alias) and node.asname and ASKS_FOR_ITS_NAME.fullmatch(node.name)
            passes_it_on = isinstance(node, ast.Attribute) and node.attr == "server_bind" and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", None) == "super"
            if is_one or is_renamed or passes_it_on:
                problems.append(f"R11 {name}:{node.lineno}: Python's HTTP server asks the network for its name as it begins; use ui_world.LocalServer, "
                                "or give the class a server_bind that calls socketserver.TCPServer's")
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


def test_r10_a_vault_that_was_moved_isnt_made_anew():
    problems = r10_no_vault_anew(_modules())
    assert not problems, _report(problems)


def test_r11_no_server_asks_for_its_name_as_it_begins():
    modules = [(f"{folder}/{name}", tree) for folder in ("erudition", "tests", "scripts") for name, tree in _modules(PACKAGE.parent / folder)]
    problems = r11_no_server_asks_for_its_name(modules)
    assert not problems, _report(problems)


def _lists() -> tuple[dict[str, list[writers.Seen]], dict[str, dict[str, str]]]:
    return ({area: writers.list_of(area) for area in moments.areas()}, {area: moments.of(f"operations.{area}").NOT_PLAYED for area in moments.areas()})


def test_r12_nothing_that_writes_is_forgotten():
    hidden = [one for path in sorted(moments.PACKAGE.rglob("*.py"))
              for one in writers.by_another_name(path.read_text(encoding="utf-8"), path.relative_to(moments.PACKAGE).as_posix())]
    problems = hidden or writers.wrong_with_the_areas() or writers.not_forgotten(writers.of_erudition(), *_lists())
    assert not problems, _report(problems)


MOST_WORDS = {"CLAUDE.md": 3000, "erudition/CLAUDE.md": 2000}
MOST_IN_ANOTHER, MOST_IN_ALL = 1500, 4800


def too_long(words: dict[str, int]) -> list[str]:
    """What is wrong with the lengths of the `CLAUDE.md` files, by their paths in the repo."""
    fix = "Shorten or join other rules there; what concerns one module goes into its docstring, what a test can hold into its message."
    over = [f"{name} has {count} words, {most} at most. {fix}" for name, count in words.items() if count > (most := MOST_WORDS.get(name, MOST_IN_ANOTHER))]
    if (count := sum(words.values())) > MOST_IN_ALL:
        over.append(f"The CLAUDE.md files have {count} words together, {MOST_IN_ALL} at most, so a new rule needs a shorter old one. {fix}")
    return over


@pytest.mark.texts
def test_the_rules_for_agents_stay_short():
    folders = ("erudition", "tests", "scripts", ".github", "specs")
    files = [REPO / "CLAUDE.md", *(file for folder in folders for file in sorted((REPO / folder).rglob("CLAUDE.md")))]
    words = {file.relative_to(REPO).as_posix(): len(file.read_text(encoding="utf-8").split()) for file in files}
    assert len(words) == 6, f"The root's CLAUDE.md names those of five folders; there are {', '.join(words)}."
    assert not too_long(words), _report(too_long(words))


CLOCKS = {f"{name}{unit}" for name in ("perf_counter", "process_time", "monotonic", "time") for unit in ("", "_ns")}
PACES = {"passes", "seconds", "a_pass"}


def _calls(node: ast.AST, module: str, names: set[str]) -> bool:
    """`time.monotonic()`, or `monotonic()` where it was imported by name, which `_by_name` puts among a file's own."""
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in names and (
        isinstance(node.func.value, ast.Name) and node.func.value.id == module)


def _by_name(node: ast.AST, names: set[str]) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names


def _stored(target: ast.AST) -> set[str]:
    """The names that an assignment to `target` changes: also `took` in `took[name] = …`."""
    return {node.id for node in ast.walk(target) if isinstance(node, ast.Name)}


class _Times:
    """What in a function of a test file is a time taken: what `pace` measured, a clock less a moment it told before, and
    whatever is made of these."""

    def __init__(self, function: ast.AST, measuring: set[str], clocks: set[str]) -> None:
        self.measuring, self.clocks = measuring, clocks
        self.moments: set[str] = set()
        self.taken: set[str] = set()
        while True:
            known = len(self.moments) + len(self.taken)
            for node in ast.walk(function):
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                    self._assigned(node.targets if isinstance(node, ast.Assign) else [node.target], node.value)
                elif isinstance(node, (ast.For, ast.comprehension)) and self.is_taken(node.iter):
                    self.taken |= _stored(node.target)
                elif isinstance(node, ast.AugAssign) and self.is_taken(node.value):
                    self.taken |= _stored(node.target)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"append", "extend"}:
                    if any(self.is_taken(value) for value in node.args):
                        self.taken |= _stored(node.func.value)
            if len(self.moments) + len(self.taken) == known:
                break

    def _assigned(self, targets: list[ast.expr], value: ast.expr) -> None:
        for target in targets:
            pairs = zip(target.elts, value.elts) if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) else [(target, value)]  # noqa: B905
            for name, given in pairs:
                if self.is_taken(given):
                    self.taken |= _stored(name)
                elif self._is_clock(given):
                    self.moments |= _stored(name)

    def _is_clock(self, node: ast.AST) -> bool:
        return _calls(node, "time", CLOCKS) or _by_name(node, self.clocks)

    def _is_moment(self, node: ast.AST) -> bool:
        return self._is_clock(node) or isinstance(node, ast.Name) and node.id in self.moments

    def is_taken(self, node: ast.AST) -> bool:
        return any(_calls(part, "pace", PACES) or _by_name(part, self.measuring)
                   or isinstance(part, ast.Name) and part.id in self.taken
                   or isinstance(part, ast.BinOp) and isinstance(part.op, ast.Sub) and self._is_moment(part.left) and self._is_moment(part.right)
                   for part in ast.walk(node))


def _compared(node: ast.AST, is_so: bool = True) -> Iterator[tuple[ast.Compare, bool]]:
    """The comparisons in it, each with whether it is meant as it stands or, under a `not`, the other way round."""
    if isinstance(node, ast.Compare):
        yield node, is_so
    turns = isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)
    for part in ast.iter_child_nodes(node):
        yield from _compared(part, is_so is not turns)


def _has_a_limit(function: ast.AST, times: _Times) -> bool:
    """In an `assert` the time is on the small side. In a condition it is on the large one: `{… if took > limit} == {}`."""
    claims = [one for node in ast.walk(function) if isinstance(node, ast.Assert) for one in _compared(node.test)]
    conditions = [(test, not is_so) for node in ast.walk(function) if isinstance(node, (ast.If, ast.comprehension))
                  for one in ([node.test] if isinstance(node, ast.If) else node.ifs) for test, is_so in _compared(one)]
    less, more = (ast.Lt, ast.LtE), (ast.Gt, ast.GtE)
    for test, is_so in claims + conditions:
        small, large = (less, more) if is_so else (more, less)
        sides = [test.left, *test.comparators]
        for op, left, right in zip(test.ops, sides, sides[1:]):  # noqa: B905
            if isinstance(op, small) and times.is_taken(left) or isinstance(op, large) and times.is_taken(right):
                return True
    return False


def _marks(function: ast.FunctionDef) -> set[str]:
    return {node.attr for decorator in function.decorator_list for node in ast.walk(decorator)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) and node.value.attr == "mark"}


def _uses(function: ast.FunctionDef) -> set[str]:
    """The fixtures it asks for and the functions it calls by name."""
    return {argument.arg for argument in function.args.args} | {
        node.func.id for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}


def _outermost(tree: ast.Module) -> list[ast.FunctionDef]:
    """A file's functions and methods. What stands inside one is part of it."""
    return [node for part in tree.body for node in (part.body if isinstance(part, ast.ClassDef) else [part]) if isinstance(node, ast.FunctionDef)]


def _words(node: ast.AST) -> set[str]:
    return {part.id if isinstance(part, ast.Name) else part.attr for part in ast.walk(node) if isinstance(part, (ast.Name, ast.Attribute))}


class _File:
    """A test file: which of its functions give back a time taken, also those it has from another test file."""

    def __init__(self, tree: ast.Module) -> None:
        self.outermost = _outermost(tree)
        self.imports = [(node.module, alias.name, alias.asname or alias.name) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                        for alias in node.names]
        self.functions = [(node, _words(node)) for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        self.clocks, self.measuring = self._from("time", CLOCKS), self._from("pace", PACES)

    def _from(self, module: str, names: set[str]) -> set[str]:
        return {here for where, name, here in self.imports if where == module and name in names}

    def times(self, function: ast.FunctionDef, words: set[str]) -> _Times | None:
        return _Times(function, self.measuring, self.clocks) if words & (self.clocks | self.measuring | {"time", "pace"}) else None

    def look(self, others: dict[str, _File]) -> int:
        for module in {where for where, _, _ in self.imports} & others.keys():
            self.measuring |= self._from(module, others[module].measuring)
        self.measuring |= {function.name for function, words in self.functions if function.name not in self.measuring
                           and (times := self.times(function, words)) and any(
                               isinstance(node, ast.Return) and node.value is not None and times.is_taken(node.value) for node in ast.walk(function))}
        return len(self.measuring)


def limits_on_time(files: dict[str, str]) -> dict[str, set[str]]:
    """Each function of `files` that sets an upper limit on a time taken, with the tests that can fail by it: itself, or
    those of its file that use it."""
    read = {name.removesuffix(".py"): _File(ast.parse(text)) for name, text in files.items()}
    known = -1
    while known != (known := sum(file.look(read) for file in read.values())):
        pass
    return {f"{name}.py::{function.name}": {f"{name}.py::{one.name}" for one in file.outermost if one.name.startswith("test")
                                            and (one is function or function.name in _uses(one))}
            for name, file in read.items() for function in file.outermost
            if (times := file.times(function, _words(function))) and _has_a_limit(function, times)}


TIMEOUTS = {
    "test_access.py::test_an_unreadable_note_costs_no_wait_off_windows": "nothing is waited for",
    "test_access_at_once.py::test_a_lock_whose_writer_was_killed_before_it_wrote_its_name_is_free_after_two_seconds": "the wait for a lock without a name",
    "test_changes.py::unnamed": "the test itself, when documents never settle",
    "test_door.py::test_a_code_is_harder_to_guess_than_a_plain_hash": "nothing: a guess has to take so long at least",
    "test_door.py::test_who_or_what_stands_in_the_way_is_told_apart": "the visit to another machine",
    "test_guard_reader.py::test_the_limit_holds_whatever_a_rule_is_doing": "the judgement of a command",
    "test_guard_tokens.py::test_a_search_that_takes_too_long_lets_the_commit_go_and_says_so": "the search of a commit",
    "test_guard_windows.py::test_a_share_that_does_not_answer_ends_the_question": "the question to a share",
    "test_hook_net.py::test_what_the_net_costs": "runs with the wheels; a machine of CI's is held to nothing",
    "test_lint.py::test_many_held_notes_share_one_wait_and_none_keeps_another_from_its_own": "the wait for notes in use",
    "test_lint_scope.py::test_the_run_takes_no_longer_for_what_is_hidden": "what an account learns from the time a run takes",
    "test_new_tests.py::test_a_test_that_hangs_ends_with_the_time_and_never_counts_as_passed": "the report, which ends a test that hangs",
    "test_page_data.py::test_the_refresh_asks_forty_slow_threads_at_once_and_a_hanging_one_holds_up_none": "forty waits at once; one never ends",
    "test_render_dashboard.py::test_stop_without_changes_does_not_rewrite": "nothing is waited for",
    "test_render_installed.py::test_a_hanging_version_is_cut_at_the_timeout": "the wait for a program's version",
    "test_search_index.py::test_a_search_with_nothing_new_waits_for_no_writer": "nothing is waited for",
    "test_search_index.py::test_what_cant_be_indexed_makes_no_search_wait": "nothing is waited for",
    "test_sessions.py::test_a_hanging_claude_is_killed_with_its_child": "the wait for `claude`",
    "test_single_lock.py::test_a_lock_whose_holder_died_is_taken_over_at_once": "nothing is waited for",
    "test_single_lock.py::test_a_short_wait_ends_though_a_takeover_died_too": "the wait for a lock",
    "test_stress.py::test_real_processes_lose_nothing": "the test itself, when its processes never end",
    "test_summarise.py::test_summariser_timeout_kills_the_whole_tree": "the wait for a summarizer",
    "test_syncing.py::test_a_second_caller_gives_up_after_its_wait_and_keeps_the_last_result": "the wait for a sync",
    "test_syncing.py::test_a_turn_with_nothing_to_send_never_asks_the_network": "nothing is waited for",
    "test_tailscale.py::test_one_that_is_not_installed_or_says_nothing": "the wait for `tailscale`",
    "test_thread_hook.py::test_a_server_that_hangs_hears_of_a_work_session_when_it_wakes": "the wait for the page's server",
    "test_thread_hook.py::test_a_server_that_never_comes_up_costs_five_seconds_and_no_session": "the wait for the page's server",
    "test_thread_hook.py::test_a_step_that_hangs_costs_no_more_than_that": "the step that opens the page",
    "test_threadgroups.py::test_a_slow_list_holds_up_no_answer_and_no_row_becomes_a_card": "nothing is waited for",
    "test_threads.py::test_a_session_starts_without_t3": "the wait for T3 Code",
    "test_ui_accounts.py::test_hello_is_no_use_of_the_server": "a server that nobody uses",
    "test_ui_accounts.py::test_why_another_machines_page_didnt_open": "the visit to another machine",
    "test_ui_live.py::test_a_question_waits_a_moment_for_t3_code_and_no_longer": "the wait for T3 Code",
    "test_ui_live.py::test_an_accounts_question_never_waits_for_a_thread_it_may_not_see": "nothing is waited for",
    "test_ui_server.py::test_a_port_taken_after_a_crash_is_not_waited_for": "nothing is waited for",
    "test_ui_server.py::test_a_port_that_just_closed_is_bound_at_once": "nothing is waited for",
    "test_ui_server.py::test_a_server_is_asked_over_the_connection_it_took": "nothing is waited for",
    "test_ui_server.py::test_a_server_that_does_not_end_is_waited_for_only_so_long": "the wait for a server's end",
    "test_ui_server.py::test_a_start_after_a_kill_takes_as_long_as_one_where_no_server_was": "nothing is waited for",
    "test_ui_server.py::test_a_start_does_not_wait_for_a_program_that_only_has_the_dead_servers_number": "nothing is waited for",
    "test_ui_server.py::test_that_nobody_listens_on_a_port_is_known_at_once": "nothing is waited for",
    "test_versions.py::test_a_lock_that_cannot_be_one_says_what_it_is_and_what_to_do": "nothing is waited for",
    "test_versions.py::test_what_the_launcher_adds_to_a_start": "runs with the wheels; a machine of CI's is held to nothing",
    "test_versions.py::test_without_a_state_nothing_is_waited_for": "nothing is waited for",
    "test_walks.py::test_a_silent_tailscale_is_waited_for_by_the_walks_clock": "the wait for `tailscale`",
}
"""Tests and helpers with a limit on a time that are no speed tests, each with what gives up there: how long something
waits is what Erudition promises, and one that never ends is a wrong answer. They run with all the others."""


def speed_apart(files: dict[str, str], timeouts: Collection[str]) -> list[str]:
    """A speed test can fail only because something took long, though every answer was right. It runs alone (`-m speed`)."""
    limits = limits_on_time(files)
    tests = {f"{name}::{node.name}": node for name, text in files.items() for node in _outermost(ast.parse(text)) if node.name.startswith("test")}
    marked = {test for test, node in tests.items() if "speed" in _marks(node)}
    held = {test for test, node in tests.items() if "within" in _uses(node)}
    limited = set().union(held, *(found for place, found in limits.items() if place not in timeouts))
    return [
        *(f"tests/{test}: has a limit on a time taken. Put the time into a test of its own, with the marker `speed` and the fixture `within`; "
          "or say in TIMEOUTS what gives up there" for test in sorted(limited - marked)),
        *(f"tests/{test}: a speed test holds its times with the fixture `within`, which says them in seconds" for test in sorted(marked - held)),
        *(f"TIMEOUTS: {place} has no limit on a time taken, so it goes out of the list" for place in timeouts if place not in limits)]


SPEED_RULE = {
    "by pace": ("import pace\ndef test_x():\n    assert pace.passes(work) < 5\n", True),
    "by pace, named": ("from pace import passes\ndef test_x():\n    assert passes(work) < 5\n", True),
    "by a clock": ("import time\ndef test_x():\n    begun = time.monotonic()\n    work()\n    assert time.monotonic() - begun < 2\n", True),
    "by a clock, kept": ("import time\ndef test_x():\n    begun, a = time.perf_counter(), 1\n    took = time.perf_counter() - begun\n    assert 5 > took\n", True),
    "the worst of some": ("import time\ndef test_x():\n    took = {}\n    for n in 'ab':\n        begun = time.time()\n        took[n] = time.time() - begun\n"
                          "    assert max(took.values()) <= 10\n", True),
    "all that are slow": ("import pace\ndef test_x():\n    assert [n for n in 'ab' if pace.seconds(n) > 1] == []\n", True),
    "one after the other": ("import pace\ndef test_x():\n    took = [pace.seconds(n) for n in 'ab']\n    for n, one in enumerate(took):\n        assert one < 1\n", True),
    "each of them": ("import pace\ndef test_x():\n    took = [pace.seconds(n) for n in 'ab']\n    assert all(one < 1 for one in took)\n", True),
    "in sum": ("import pace\ndef test_x():\n    total = 0\n    for n in 'ab':\n        total += pace.seconds(n)\n    assert total < 1\n", True),
    "not more": ("import pace\ndef test_x():\n    took = pace.seconds(work)\n    assert not took > 1\n", True),
    "not less": ("import pace\ndef test_x():\n    took = pace.seconds(work)\n    assert not took < 1\n", False),
    "a helper measures": ("import time\ndef takes(work):\n    begun = time.process_time()\n    return time.process_time() - begun\n"
                          "def test_x():\n    assert takes(work) < 1\n", True),
    "a helper holds it": ("import time\ndef quick():\n    begun = time.process_time()\n    assert time.process_time() - begun < 1\ndef test_x():\n    quick()\n", True),
    "by the fixture": ("def test_x(within):\n    within.passes(work, 5)\n", True),
    "at least so long": ("import time\ndef test_x():\n    begun = time.monotonic()\n    assert time.monotonic() - begun >= 0.3\n", False),
    "a wait with an end": ("import time\ndef test_x():\n    until = time.monotonic() + 5\n    while time.monotonic() < until:\n        pass\n", False),
    "how old a file is": ("import time\ndef test_x():\n    assert time.time() - path.stat().st_mtime < 60\n", False),
}


@pytest.mark.parametrize("text, is_limit", SPEED_RULE.values(), ids=SPEED_RULE)
def test_the_rule_on_speed_sees_a_limit_on_a_time_taken(text, is_limit):
    def problems(text: str, *timeouts: str) -> list[str]:
        return speed_apart({"test_a.py": text}, timeouts)

    assert len(problems(text)) == is_limit
    marked = text.replace("def test_x(", "@pytest.mark.speed\ndef test_x(")
    assert problems(marked.replace("test_x()", "test_x(within)")) == []
    assert len(problems(marked)) == ("within" not in text)
    if is_limit and "within" not in text:
        place = "quick" if "def quick" in text else "test_x"
        assert problems(text, f"test_a.py::{place}") == []


def test_a_place_without_a_limit_leaves_the_list_of_timeouts():
    assert len(speed_apart({"test_a.py": "def test_x():\n    pass\n"}, ["test_a.py::test_x"])) == 1


def test_speed_tests_stand_apart():
    files = {path.name: path.read_text(encoding="utf-8") for path in sorted(Path(__file__).parent.glob("*.py")) if path.name not in {"pace.py", "within.py"}}
    problems = speed_apart(files, TIMEOUTS)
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


@pytest.mark.parametrize(("call", "is_writing"), [
    ("path.write_text('x')", True), ("os.replace(one, other)", True), ("temp.replace(path)", True), ("text.replace('a', 'b')", False), ("dataclasses.replace(one, name='x')", False),
    ("day.replace(hour=0)", False), ("open(path, 'w')", True), ("open(path)", False), ("open(path, mode='rb')", False), ("path.open('ab')", True), ("path.open()", False),
    ("provider.open(transcript)", False), ("os.open(path, os.O_RDONLY)", False), ("os.open(path, os.O_CREAT | os.O_EXCL)", True), ("path.unlink()", True), ("path.mkdir()", True),
    ("shutil.rmtree(folder)", True), ("sqlite3.connect(path)", True), ("run_git(vault, 'add', '-A')", True), ("run_git(vault, 'log', '-1')", False),
    ("subprocess.run(['git', 'commit'])", True), ("dailynote.write_atomic(vault, rel, text)", True), ("names.remove(name)", False),
    ("path.open(mode)", True), ("path.open(mode=how)", True), ("self.open(transcript)", False), ("os.open(path, flags)", True), ("os.open(path, os.O_RDONLY | more)", True),
    ("os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))", False), ("os.fdopen(number, 'w')", True), ("os.fdopen(number)", False),
    ("partial(os.replace, one, other)", True), ("call_soon(os.replace, one, other)", True), ("when_free(path.unlink)", True), ("when_free(run=path.unlink)", True),
    ("one.append(dailynote.write_atomic)", True), ("names.append(one.name)", False), ("os.chmod(path, 0o600)", True), ("os.fchmod(number, 0o600)", True), ("path.chmod(0o600)", True),
    ("subprocess.run(['git', *args])", True), ("subprocess.run(argv)", False), ("subprocess.run([git, '-C', str(vault), *args])", True), ("run_git(vault, *args)", True),
    ("run_git(vault, *_QUIET, 'grep', '-z')", False), ("run_git(vault, command)", True), ("subprocess.run(['git', '-C', str(vault), 'status'])", False), ("_git(top, 'config', *args)", False),
])
def test_r12_sees_what_writes(call, is_writing):
    found = list(writers.writers_in(f"class Kept:\n    def put(self):\n        def inner():\n            {call}\n", "kept.py"))
    assert found == ([("kept.py Kept.put", 4)] if is_writing else [])


def test_r12_sees_a_writer_that_gets_another_name():
    assert [name for name, _ in writers.writers_in("def put(one, other):\n    move = os.replace\n    move(one, other)\n", "kept.py")] == ["kept.py put"]


@pytest.mark.parametrize(("line", "is_refused"), [
    ("from os import replace", True), ("from shutil import rmtree as gone", True), ("import shutil as sh", True), ("import os as system", True), ("from subprocess import run", True),
    ("from sqlite3 import connect", True), ("from os import *", True), ("from tempfile import mkstemp", True), ("import os", False), ("import os.path", False), ("from os import PathLike", False),
    ("from shutil import which", False), ("from subprocess import TimeoutExpired", False), ("from dataclasses import replace", False)])
def test_r12_refuses_a_writer_by_another_name(line, is_refused):
    """Under a name of its own nobody could tell it from any other function."""
    found = writers.by_another_name(f"import json\n{line}\n", "kept.py")
    assert [one.partition(": ")[0] for one in found] == (["R12 kept.py:2"] if is_refused else [])


def test_r12_names_a_new_writer_and_what_the_lists_say_wrongly(tmp_path):
    (tmp_path / "pins.py").write_text("def pin(path):\n    path.unlink()\n\n\ndef keep(path):\n    return path.write_text('x')\n", encoding="utf-8")
    package = writers.writers_of(tmp_path)
    seen = {"notes": [writers.Seen("pins.py pin", "pin a note", moments.SYSTEMS)]}
    assert writers.not_forgotten(package, seen, {"notes": {"pins.py keep": "asked for by nobody"}}) == []
    [forgotten] = writers.not_forgotten(package, seen, {"notes": {}})
    assert forgotten.startswith("R12 pins.py:6: keep writes")
    [no_line] = writers.not_forgotten(package, {"notes": []}, {"notes": {"pins.py keep": "asked for by nobody"}})
    assert no_line.startswith("R12 pins.py:2: pin writes")
    [gone] = writers.not_forgotten(package, seen, {"notes": {"pins.py keep": "asked for by nobody", "pins.py lost": "it waits"}})
    assert "NOT_PLAYED names pins.py lost, which isn't there any more" in gone
    [both] = writers.not_forgotten(package, seen, {"notes": {"pins.py keep": "asked for by nobody", "pins.py pin": "it waits"}})
    assert "notes.seen says is played" in both
    [silent] = writers.not_forgotten(package, seen, {"notes": {"pins.py keep": " "}})
    assert "gives no reason" in silent
    stale = {"notes": [*seen["notes"], writers.Seen("pins.py old", "pin a note", moments.SYSTEMS)]}
    [old] = writers.not_forgotten(package, stale, {"notes": {"pins.py keep": "asked for by nobody"}})
    assert "notes.seen names pins.py old" in old


def test_the_list_of_one_system_leaves_what_the_others_saw(tmp_path):
    def lines() -> list[str]:
        return (tmp_path / "notes.seen").read_text(encoding="utf-8").splitlines()

    writers.write_seen("pin a note", "notes", "Linux", {"pins.py pin", "pins.py lock"}, tmp_path)
    writers.write_seen("log a line", "notes", "Linux", {"logline.py log"}, tmp_path)
    assert lines() == ["logline.py log\tlog a line", "pins.py lock\tpin a note", "pins.py pin\tpin a note"]
    writers.write_seen("pin a note", "notes", "Windows", {"pins.py pin", "pins.py hold"}, tmp_path)
    writers.write_seen("pin a note", "notes", "Linux", {"pins.py pin", "pins.py lock"}, tmp_path)
    assert lines() == ["logline.py log\tlog a line", "pins.py hold\tpin a note\tmacOS, Windows", "pins.py lock\tpin a note\tLinux, macOS", "pins.py pin\tpin a note"]


AN_AREA = "OPERATIONS = []\nKNOWN: list = []\nNOT_PLAYED: dict = {}\n"


def test_an_area_is_what_holds_operations_and_each_has_its_list(tmp_path):
    (tmp_path / "merges.py").write_text(AN_AREA, encoding="utf-8")
    (tmp_path / "merges.seen").write_text("", encoding="utf-8")
    (tmp_path / "helper.py").write_text("def OPERATIONS():\n    KNOWN = []\n", encoding="utf-8")
    assert moments.areas(tmp_path) == ["merges"]
    assert writers.wrong_with_the_areas(tmp_path) == []
    (tmp_path / "voices.py").write_text(AN_AREA, encoding="utf-8")
    [no_list] = writers.wrong_with_the_areas(tmp_path)
    assert no_list.startswith("R12 tests/operations/voices.py: it has no list voices.seen")
    (tmp_path / "voices.seen").write_text("", encoding="utf-8")
    (tmp_path / "merges.py").unlink()
    [no_area] = writers.wrong_with_the_areas(tmp_path)
    assert no_area.startswith("R12 tests/operations/merges.seen: there is no area merges.py")
    (tmp_path / "merges.seen").unlink()
    (tmp_path / "voices.py").write_text("OPERATIONS = []\n", encoding="utf-8")
    [half] = writers.wrong_with_the_areas(tmp_path)
    assert half.startswith("R12 tests/operations/voices.py: it says nothing of KNOWN, NOT_PLAYED")


def test_a_folder_without_an_area_is_red(tmp_path):
    (tmp_path / "helper.py").write_text("WORDS = []\n", encoding="utf-8")
    [none] = writers.wrong_with_the_areas(tmp_path)
    assert none.startswith("R12 tests/operations/: no area is found")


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


def test_r10_flags_a_folder_that_is_made_with_those_above_it():
    for made in ("path.parent.mkdir(parents=True, exist_ok=True)", "path.mkdir(0o777, True, True)", "path.mkdir(0o700, above)",
                 "os.makedirs(path)", "makedirs(path, exist_ok=True)"):
        source = f"def mirror():\n    {made}\n"
        assert len(r10_no_vault_anew(_parsed(source))) == 1, made
        assert r10_no_vault_anew(_parsed(source, "memory_sync.py")) == []
    for made in ("folder.mkdir(exist_ok=True)", "folder.mkdir(0o700)", "folder.mkdir(0o700, False, True)", "os.mkdir(folder, 0o700)"):
        assert r10_no_vault_anew(_parsed(f"def f():\n    {made}\n")) == [], made


def test_r11_flags_a_server_that_asks_for_its_name():
    for made in ('server = ThreadingHTTPServer(("127.0.0.1", 0), Answers)', 'server = http.server.HTTPServer(("127.0.0.1", 0), Answers)',
                 "class Model(ThreadingHTTPServer):\n    daemon_threads = True", "class Model(http.server.ThreadingHTTPSServer):\n    pass",
                 "class Model(ThreadingHTTPServer):\n    def server_bind(self):\n        self.socket.setsockopt(1, 2, 3)\n        super().server_bind()",
                 "class Model(HTTPServer):\n    def server_bind(self):\n        HTTPServer.server_bind(self)", "from http.server import ThreadingHTTPServer as Web",
                 "server = WSGIServer(('127.0.0.1', 0), Answers)"):
        assert len(r11_no_server_asks_for_its_name(_parsed(f"{made}\n"))) == 1, made
    for made in ("class Quick(ThreadingHTTPServer):\n    def server_bind(self):\n        TCPServer.server_bind(self)", 'server = Quick(("127.0.0.1", 0), Answers)',
                 "from http.server import ThreadingHTTPServer"):
        assert r11_no_server_asks_for_its_name(_parsed(f"{made}\n")) == [], made


@pytest.mark.texts
@pytest.mark.parametrize("name, most", {"CLAUDE.md": 3000, "erudition/CLAUDE.md": 2000, "erudition/ui_static/CLAUDE.md": 1500, "tests/CLAUDE.md": 1500,
                                        "scripts/CLAUDE.md": 1500, ".github/CLAUDE.md": 1500}.items())
def test_one_word_too_many_is_flagged_in_each_file_and_in_all_together(name, most):
    assert too_long({name: most}) == []
    [said] = too_long({name: most + 1})
    assert said.startswith(f"{name} has {most + 1} words, {most} at most. Shorten")
    rest = {f"{folder}/CLAUDE.md": (4800 - most) // 4 for folder in "abcd"}
    assert too_long({name: most, **rest}) == []
    [said] = too_long({name: most, **rest, "e/CLAUDE.md": 1})
    assert said.startswith("The CLAUDE.md files have 4801 words together, 4800 at most")
