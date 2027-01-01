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

METHODS = {"write_text", "write_bytes", "unlink", "mkdir", "rmdir", "rename", "touch", "symlink_to", "hardlink_to", "truncate"}
"""Of a path or an open file, whatever the thing before the dot is."""
OF_MODULES = {
    "os": {"replace", "rename", "renames", "remove", "unlink", "mkdir", "makedirs", "rmdir", "removedirs", "link", "symlink", "truncate", "ftruncate", "mkfifo"},
    "shutil": {"copy", "copy2", "copyfile", "copyfileobj", "copytree", "move", "rmtree"},
    "tempfile": {"mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryDirectory"},
    "sqlite3": {"connect"},
}
SHARED = {"write_atomic", "write_bytes_atomic", "replace_while", "file_lock", "_git_retrying_lock"}
"""Erudition's own writers: whoever calls one writes as well."""
START_GIT = {"_with_the_remote", "_ran"}
"""What starts a git without having it in its name."""
FLAGS = {"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND", "O_EXCL"}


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


def writes(call: ast.Call) -> bool:
    before, name = _name(call.func)
    if name in SHARED or name in OF_MODULES.get(before, ()):
        return True
    if before == "os" and name == "open":
        return any(isinstance(node, ast.Attribute) and node.attr in FLAGS for arg in call.args[1:] for node in ast.walk(arg))
    if isinstance(call.func, ast.Attribute):
        if name == "replace":  # a text's takes two, and that of a dataclass or a time names what it replaces
            return len(call.args) == 1 and not call.keywords and not isinstance(call.args[0], ast.Starred)
        if name == "open" and before not in ("os", "io"):  # what reads the sessions of a program has an `open` too, which takes a path
            return _is_mode_to_write(call, 0) and not (call.args and not isinstance(call.args[0], ast.Constant))
        if name in METHODS:
            return True
    if name == "open":
        return _is_mode_to_write(call, 1)
    words = [node.value for arg in call.args for node in (arg.elts if isinstance(arg, (ast.List, ast.Tuple)) else [arg]) if isinstance(node, ast.Constant)]
    return ("git" in name or name in START_GIT or "git" in words) and any(word in WRITING_GITS for word in words)


def writers_in(source: str, file: str) -> Iterator[tuple[str, int]]:
    """Each call in it that writes: the function it stands in, and its line."""
    def walk(node: ast.AST, names: tuple[str, ...], is_inside: bool) -> Iterator[tuple[str, int]]:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield from walk(child, names if is_inside else (*names, child.name), True)
            elif isinstance(child, ast.ClassDef):
                yield from walk(child, names if is_inside else (*names, child.name), is_inside)
            else:
                if isinstance(child, ast.Call) and writes(child):
                    yield f"{file} {'.'.join(names) if is_inside else '<module>'}", child.lineno
                yield from walk(child, names, is_inside)
    yield from walk(ast.parse(source), (), False)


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
