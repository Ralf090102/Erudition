"""Which functions of `erudition/` write, found in their source: what no play reached would else be forgotten
(`test_code_rules.py`, R12). A function is named by its file and its outermost name: `pins.py pin`, `ui.py Server.tell`."""

from __future__ import annotations

import ast
import functools
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from moments import OPERATIONS as LISTS
from moments import PACKAGE, SYSTEMS, WRITING_GITS, areas, named_in

METHODS = {"write_text", "write_bytes", "unlink", "mkdir", "rmdir", "rename", "touch", "symlink_to", "hardlink_to", "truncate", "chmod"}
"""Of a path or an open file, whatever the thing before the dot is."""
OF_MODULES = {
    "os": {"replace", "rename", "renames", "remove", "unlink", "mkdir", "makedirs", "rmdir", "removedirs", "link", "symlink", "truncate", "ftruncate", "mkfifo", "chmod", "fchmod"},
    "shutil": {"copy", "copy2", "copyfile", "copyfileobj", "copytree", "move", "rmtree"},
    "tempfile": {"mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryDirectory"},
    "sqlite3": {"connect"},
}
NEVER_BARE = {**OF_MODULES, "os": OF_MODULES["os"] | {"open", "fdopen"}, "subprocess": {"run", "Popen", "call", "check_call", "check_output"}}
"""What the package calls by its module's name alone, since nobody can tell it from another function under a name of its own."""
SHARED = {"write_atomic", "write_bytes_atomic", "replace_while", "file_lock", "_git_retrying_lock"}
"""Erudition's own writers: whoever calls one writes as well."""
RUN_GIT = {"run_git", "git_output", "_git", "_git_retrying_lock", "_with_the_remote", "_ran"}
"""What starts a git in the folder that it gets first. One of these that hands on its own `*args` is judged where it is called."""
FLAGS = {"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND", "O_EXCL"}
NO_MODES = {"transcript", "listed_as", "request", "link", "port", "machine"}
"""What is given to an `open` that is no path's: one of the reader of a program's sessions, of the page or of a browser."""

Function = ast.FunctionDef | ast.AsyncFunctionDef


def _name(node: ast.expr) -> tuple[str, str]:
    """What is called: what stands before the last dot, if that is a plain name, and the name itself."""
    if isinstance(node, ast.Attribute):
        return node.value.id if isinstance(node.value, ast.Name) else "", node.attr
    return "", node.id if isinstance(node, ast.Name) else ""


def _is_mode_to_write(call: ast.Call, at: int) -> bool:
    mode = next((word.value for word in call.keywords if word.arg == "mode"), call.args[at] if len(call.args) > at else None)
    if mode is None:
        return False
    return not isinstance(mode, ast.Constant) or bool(set(str(mode.value)) & set("wax+"))


def _may_open_to_write(flags: ast.expr) -> bool:
    """Whether it names a flag for that, or anything that isn't there to be read."""
    named = {node.attr for node in ast.walk(flags) if isinstance(node, ast.Attribute)} | {node.value for node in ast.walk(flags) if isinstance(node, ast.Constant)}
    return bool(named & FLAGS) or any(isinstance(node, ast.Name) and node.id not in ("os", "getattr") for node in ast.walk(flags))


def _writes_by_git(words: list[ast.expr], function: Function | None) -> bool:
    """Whether the command of these words, which begin behind `git` or its folder, writes, or can't be read here."""
    handed_on = function.args.vararg.arg if function and function.args.vararg and function.name in RUN_GIT else ""
    rest = iter(words)
    for word in rest:
        if isinstance(word, ast.Constant) and word.value in ("-C", "-c"):
            next(rest, None)
        elif isinstance(word, ast.Constant) and not str(word.value).startswith("-"):
            return word.value in WRITING_GITS
    return not any(isinstance(word, ast.Starred) and isinstance(word.value, ast.Name) and word.value.id == handed_on for word in words)


def _is_git(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value == "git" or isinstance(node, ast.Name) and node.id == "git"


def _is_a_writer(node: ast.AST, is_handed_over: bool) -> bool:
    """Whether a function that writes is named here without being called. A method is one only where somebody is given it."""
    if not isinstance(node, (ast.Attribute, ast.Name)) or not isinstance(node.ctx, ast.Load):
        return False
    before, name = _name(node)
    return name in SHARED or name in OF_MODULES.get(before, ()) or is_handed_over and isinstance(node, ast.Attribute) and name in METHODS


def writes(node: ast.AST, function: Function | None = None) -> bool:
    """Whether a file, a folder or a repo is changed by what stands here itself, not by what stands within it."""
    if isinstance(node, ast.List) and node.elts and _is_git(node.elts[0]):
        return _writes_by_git(node.elts[1:], function)
    if not isinstance(node, ast.Call):
        return False
    if any(_is_a_writer(given, is_handed_over=True) for given in (*node.args, *(word.value for word in node.keywords))):
        return True
    before, name = _name(node.func)
    if name in SHARED or name in OF_MODULES.get(before, ()):
        return True
    if before == "os" and name == "open":
        return any(_may_open_to_write(arg) for arg in node.args[1:2])
    if name == "fdopen" or name == "open" and (before == "io" or isinstance(node.func, ast.Name)):
        return _is_mode_to_write(node, 1)
    if isinstance(node.func, ast.Attribute):
        if name == "replace":  # a text's takes two, and that of a dataclass or a time names what it replaces
            return len(node.args) == 1 and not node.keywords and not isinstance(node.args[0], ast.Starred)
        if name == "open":
            return _is_mode_to_write(node, 0) and not (node.args and _name(node.args[0])[1] in NO_MODES)
        if name in METHODS:
            return True
    if name in RUN_GIT and node.args:
        return _writes_by_git(node.args[1:], function)
    return "git" in name and any(isinstance(arg, ast.Constant) and arg.value in WRITING_GITS for arg in node.args)


def writers_in(source: str, file: str) -> Iterator[tuple[str, int]]:
    """Each place in it that writes: the function it stands in, and its line."""
    def walk(node: ast.AST, names: tuple[str, ...], function: Function | None) -> Iterator[tuple[str, int]]:
        called = node.func if isinstance(node, ast.Call) else None
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield from walk(child, names if function else (*names, child.name), child)
            elif isinstance(child, ast.ClassDef):
                yield from walk(child, names if function else (*names, child.name), function)
            else:
                if writes(child, function) or called is None and not isinstance(node, ast.Attribute) and _is_a_writer(child, is_handed_over=False):
                    yield f"{file} {'.'.join(names) if function else '<module>'}", child.lineno  # type: ignore[attr-defined]
                yield from walk(child, names, function)
    yield from walk(ast.parse(source), (), None)


def by_another_name(source: str, file: str) -> list[str]:
    """R12: where a module that writes, or a function of it, gets a name by which the rule doesn't know it."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            hidden = [f"{one.name} as {one.asname}" for one in node.names if one.name in NEVER_BARE and one.asname not in (None, one.name)]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            hidden = [one.name for one in node.names if one.name in NEVER_BARE.get(node.module or "", ()) or one.name == "*" and node.module in NEVER_BARE]
        else:
            continue
        found += [f"R12 {file}:{node.lineno}: {name} has a name here by which nobody sees that it writes. Import the module, and name it with each call" for name in hidden]
    return found


def writers_of(package: Path) -> dict[str, int]:
    """Every function that writes, with the line of its first call that does."""
    found: dict[str, int] = {}
    for path in sorted(package.rglob("*.py")):
        for name, line in writers_in(path.read_text(encoding="utf-8"), path.relative_to(package).as_posix()):
            found[name] = min(line, found.get(name, line))
    return found


@functools.cache
def of_erudition() -> dict[str, int]:
    return writers_of(PACKAGE)


# --- what was seen -----------------------------------------------------------------------------------------------------------


class Seen(NamedTuple):
    function: str
    operation: str
    systems: tuple[str, ...]


def list_of(area: str, folder: Path = LISTS) -> list[Seen]:
    """`<area>.seen`: a line for each function with the operation that reached it and, where it isn't all three, the systems."""
    path, found = folder / f"{area}.seen", []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
        function, operation, *systems = line.split("\t")
        found.append(Seen(function, operation, tuple(systems[0].split(", ")) if systems else SYSTEMS))
    return found


def seen_by(operation: str, area: str, system: str) -> set[str]:
    return {one.function for one in list_of(area) if one.operation == operation and system in one.systems}


def write_seen(operation: str, area: str, system: str, functions: set[str], folder: Path = LISTS) -> None:
    """One operation's lines, as this system saw them. A new line counts for all three until another system says otherwise."""
    listed = list_of(area, folder)
    kept = [one for one in listed if one.operation != operation]
    of_it = {one.function: one.systems for one in listed if one.operation == operation}
    for function in of_it.keys() | functions:
        systems = of_it.get(function, SYSTEMS if function in functions else ())
        now = tuple(one for one in SYSTEMS if (one in systems if one != system else function in functions))
        if now:
            kept.append(Seen(function, operation, now))
    lines = [f"{one.function}\t{one.operation}" + ("" if one.systems == SYSTEMS else f"\t{', '.join(one.systems)}") for one in kept]
    (folder / f"{area}.seen").write_bytes("".join(f"{line}\n" for line in sorted(lines)).encode())


def wrong_with_the_areas(folder: Path = LISTS) -> list[str]:
    """R12: an area without its list, a list without its area, and a folder in which none is found, where nothing would be held."""
    there, where = areas(folder), "R12 tests/operations/"
    if not there:
        return [f"{where}: no area is found, so nothing is played. An area is a module with a list OPERATIONS"]
    lists = {path.stem for path in folder.glob("*.seen")}
    found = [f"{where}{area}.py: it has no list {area}.seen. Make it with `pytest tests/test_moments.py --write-seen`, or empty while it has no operation"
             for area in there if area not in lists]
    found += [f"{where}{name}.seen: there is no area {name}.py, which has a list OPERATIONS" for name in sorted(lists - set(there))]
    for area in there:
        if missing := sorted({"KNOWN", "NOT_PLAYED"} - named_in(folder / f"{area}.py")):
            found.append(f"{where}{area}.py: it says nothing of {', '.join(missing)}. Each area has both, and they may be empty")
    return found


def not_forgotten(package: dict[str, int], seen: dict[str, list[Seen]], not_played: dict[str, dict[str, str]]) -> list[str]:
    """R12: what of `package` writes and is neither in a list of seen functions nor in a `NOT_PLAYED`, and what those say that isn't so."""
    found = []
    on_lists = {one.function for lines in seen.values() for one in lines}
    excused = {name for names in not_played.values() for name in names}
    for name in sorted(package.keys() - on_lists - excused):
        file, _, function = name.partition(" ")
        found.append(f"R12 {file}:{package[name]}: {function} writes, and no operation in tests/operations/ plays it. Play it there, or say in NOT_PLAYED why not")
    for area, names in not_played.items():
        for name, why in names.items():
            if name not in package:
                found.append(f"R12 tests/operations/{area}.py: NOT_PLAYED names {name}, which isn't there any more or doesn't write")
            if not why.strip():
                found.append(f"R12 tests/operations/{area}.py: NOT_PLAYED gives no reason for {name}")
            if name in {one.function for one in seen.get(area, ())}:
                found.append(f"R12 tests/operations/{area}.py: NOT_PLAYED names {name}, which {area}.seen says is played")
    for area, lines in seen.items():
        for name in sorted({one.function for one in lines} - package.keys()):
            found.append(f"R12 tests/operations/{area}.seen names {name}, which isn't there any more or doesn't write: run `pytest tests/test_moments.py --write-seen`")
    return found
