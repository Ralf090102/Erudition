"""`records.record` against `dataclasses.dataclass`: the same class body made by both must do the same (v23/11)."""

from __future__ import annotations

import copy
import dataclasses
import pickle
import subprocess
import sys
from collections.abc import Callable
from functools import cached_property
from typing import Any, ClassVar

import pytest

from erudition import records


def plain(record: Callable[..., Any], field: Callable[..., Any]) -> Any:
    @record
    class Command:
        """Words."""

        words: list[str] = field(default_factory=list)
        depth: int = 0
        name: str = "none"

        def said(self) -> str:
            return " ".join(self.words)

    return Command


def frozen(record: Callable[..., Any], field: Callable[..., Any]) -> Any:
    @record(frozen=True)
    class Account:
        id: str
        kind: str
        grants: tuple[str, ...] = ()
        folders: dict[str, str] = field(default_factory=dict, compare=False)
        scan: object = field(default=None, compare=False, repr=False)

        @cached_property
        def loud(self) -> str:
            return self.id.upper()

        @classmethod
        def of(cls, id: str) -> Any:
            return cls(id, "account")

    return Account


BODIES = {"plain": plain, "frozen": frozen}
ASKED: dict[str, list[Callable[[Any], object]]] = {
    "plain": [
        lambda c: c(), lambda c: c(["a"], 1, "x"), lambda c: c(["a"], name="x"), lambda c: c(words=["a", "b"]).said(), lambda c: c([], 1, "x", 4), lambda c: c([], words=[]), lambda c: c(other=1),
        lambda c: c().words is c().words, lambda c: c(["a"]) == c(["a"]), lambda c: c(["a"]) == c(["b"]), lambda c: c() == 3, lambda c: c().__eq__(3), lambda c: hash(c()),
        lambda c: _set(c(), "depth", 4).depth, lambda c: c.__doc__, lambda c: c.__match_args__, lambda c: c.depth, lambda c: hasattr(c, "words"), lambda c: vars(c(["a"])),
    ],
    "frozen": [
        lambda c: c("a", "b"), lambda c: c("a", kind="b", grants=("x",)), lambda c: c(), lambda c: c("a"), lambda c: c("a", "b", id="c"), lambda c: c("a", "b", (), {}, None, 6), lambda c: c.of("a"),
        lambda c: hash(c("a", "b")) == hash(c("a", "b", scan=3)), lambda c: hash(c("a", "b")) == hash(("a", "b", ())), lambda c: c("a", "b") == c("a", "b", folders={"x": "y"}, scan=4), lambda c: c("a", "b") != c("a", "c"),
        lambda c: _set(c("a", "b"), "id", "x"), lambda c: _set(c("a", "b"), "new", "x"), lambda c: delattr(c("a", "b"), "id"), lambda c: c("a", "b").loud, lambda c: len({c("a", "b"), c("a", "b"), c("b", "b")}),
        lambda c: _matched(c("a", "b")), lambda c: c("a", "b", folders=[]), lambda c: hash(c("a", "b", [])),
    ],
}


def _set(one: Any, name: str, value: object) -> Any:
    setattr(one, name, value)
    return one


def _matched(one: Any) -> object:
    cls = type(one)
    match one:
        case cls("a", kind):
            return kind
    return None


FROM_OUTSIDE: list[Callable[[Any], object]] = [
    lambda one: dataclasses.is_dataclass(one), lambda one: dataclasses.is_dataclass(type(one)), lambda one: dataclasses.asdict(one), lambda one: dataclasses.astuple(one), lambda one: [(f.name, f.type, f.compare, f.repr) for f in dataclasses.fields(one)],
    lambda one: dataclasses.replace(one, **{dataclasses.fields(one)[1].name: 7}), lambda one: dataclasses.replace(one, other=1), lambda one: copy.copy(one) == one, lambda one: copy.deepcopy(one),
]


def _told(ask: Callable[[Any], object], of: Any) -> object:
    """What it says or how it fails. How `dataclass` words a call with wrong arguments is Python's own."""
    try:
        return repr(ask(of))
    except Exception as exc:  # noqa: BLE001
        return type(exc).__name__, "" if isinstance(exc, TypeError) else str(exc)


@pytest.mark.parametrize("body", BODIES)
def test_a_record_does_what_a_dataclass_does(body):
    ours, theirs = BODIES[body](records.record, records.field), BODIES[body](dataclasses.dataclass, dataclasses.field)
    for n, ask in enumerate(ASKED[body]):
        assert _told(ask, ours) == _told(ask, theirs), (body, n)
    one, other = (made(*["x"] * (2 if body == "frozen" else 0)) for made in (ours, theirs))
    for n, ask in enumerate(FROM_OUTSIDE):
        assert _told(ask, one) == _told(ask, other), (body, "from outside", n)


def test_a_record_with_another_value_is_a_new_one():
    account = BODIES["frozen"](records.record, records.field)("a", "b", folders={"x": "y"})
    assert account.loud == "A"
    other = records.replace(account, id="c")
    assert (other, other.folders, other.loud, account.id) == (dataclasses.replace(account, id="c"), {"x": "y"}, "C", "a")
    with pytest.raises(TypeError):
        records.replace(account, other=1)


def test_a_dataclass_can_be_built_on_a_record():
    base = BODIES["plain"](records.record, records.field)

    @dataclasses.dataclass
    class Block(base):  # type: ignore[misc, valid-type]
        given: tuple[str, ...] = ()

    one = Block(["a"], 2, given=("x",))
    assert (one.said(), one.depth, one.given) == ("a", 2, ("x",)) and one == Block(["a"], 2, "none", ("x",))
    assert base(["a"]) != Block(["a"]) and "Block(words=['a'], depth=0" in repr(Block(["a"]))


def test_a_record_that_names_no_kind_of_its_own_can_be_kept():
    """`Account` of the access table goes through pickle nowhere yet; a class of a module does it as any other."""
    from erudition import access

    assert pickle.loads(pickle.dumps(access.Account("a", "account"))) == access.Account("a", "account")


@pytest.mark.parametrize("body", ["words: list = []", "a: int = 1\n    b: int", "word: str = records.field(default=1, default_factory=list)"], ids=["one list for all", "no default behind one", "two defaults"])
def test_what_a_dataclass_refuses_is_refused(body):
    for record, field in ((records.record, records.field), (dataclasses.dataclass, dataclasses.field)):
        namespace = {"record": record, "records": type("records", (), {"field": staticmethod(field)})}
        with pytest.raises((TypeError, ValueError)):
            exec(f"@record\nclass One:\n    {body}\n", namespace)


def test_defining_records_loads_neither_dataclasses_nor_typing():
    code = ("import sys\nfrom erudition.records import field, record\n@record(frozen=True)\nclass One:\n    a: int\n    b: list = field(default_factory=list)\n"
            "One(1)\nprint(*sorted({'dataclasses', 'typing', 'inspect'} & {*sys.modules}))")
    root = str(__import__("pathlib").Path(records.__file__).parents[1])
    done = subprocess.run([sys.executable, "-S", "-P", "-c", f"import sys; sys.path.insert(0, {root!r})\n{code}"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert (done.returncode, done.stdout.strip()) == (0, ""), done


def _checked():
    class Checked:
        size: int

        def __post_init__(self) -> None:
            raise ValueError("too small")

    return Checked


def _above():
    @records.record
    class Below:
        a: int

    class Above(Below):
        b: int

    return Above


def _with_a_constant():
    class Limits:
        MOST: ClassVar[int] = 3
        wait: float

    return Limits


def _with_what_only_starts_it():
    class Begun:
        wait: float
        folder: dataclasses.InitVar[str]

    return Begun


@pytest.mark.parametrize("make", [_checked, _above, _with_a_constant, _with_what_only_starts_it])
def test_a_class_that_needs_more_of_dataclass_is_refused_when_it_is_made(make):
    """mypy takes it, since it sees `dataclass` there: without this it would do something else in silence."""
    assert dataclasses.dataclass(make())
    with pytest.raises(TypeError, match="use dataclass"):
        records.record(make())
