"""Small classes as `dataclasses` makes them, for the modules that each hook loads.

`dataclass` writes a class' methods as text and compiles them, each time a process begins: 0.2 ms a class, which was a
fifth of what the guard before every command took. `record` gives a class the same methods, written once for all of
them. Everything in `dataclasses` works on such a class too: what it asks for is worked out when it asks.
"""

from __future__ import annotations

TYPE_CHECKING = False
if TYPE_CHECKING:
    from dataclasses import dataclass as record
    from dataclasses import field as field
    from dataclasses import replace as replace
else:
    _NONE = object()

    class _Field:
        def __init__(self, default, default_factory, compare, repr):
            if default is not _NONE and default_factory is not _NONE:
                raise ValueError("cannot specify both default and default_factory")
            self.default, self.default_factory, self.compare, self.repr = default, default_factory, compare, repr

    def field(*, default=_NONE, default_factory=_NONE, compare=True, repr=True):
        return _Field(default, default_factory, compare, repr)

    def record(cls=None, *, frozen=False):
        return (lambda cls: _made(cls, frozen)) if cls is None else _made(cls, frozen)

    def replace(one, /, **changes):
        cls = type(one)
        return cls(**{name: getattr(one, name) for name in cls.__match_args__} | changes)

    def _made(cls, frozen):
        fields = {}
        for name in cls.__annotations__:
            given = cls.__dict__.get(name, _NONE)
            one = given if isinstance(given, _Field) else _Field(given, _NONE, True, True)
            if type(one.default).__hash__ is None:
                raise ValueError(f"mutable default {type(one.default)} for field {name} is not allowed: use default_factory")
            if one.default is _NONE is one.default_factory and any(_has_a_default(before) for before in fields.values()):
                raise TypeError(f"non-default argument {name!r} follows default argument")
            fields[name] = one
            if one.default is not _NONE:
                setattr(cls, name, one.default)
            elif one is given:
                delattr(cls, name)
        names = cls.__match_args__ = tuple(fields)
        compared, shown = (tuple(name for name, one in fields.items() if getattr(one, what)) for what in ("compare", "repr"))

        def __init__(self, *args, **named):
            own = self.__dict__
            own.update(zip(names, args, strict=False))
            for name in names[len(args) :]:
                if name in named:
                    own[name] = named.pop(name)
                elif (one := fields[name]).default is not _NONE:
                    own[name] = one.default
                elif one.default_factory is not _NONE:
                    own[name] = one.default_factory()
                else:
                    raise TypeError(f"{cls.__name__}.__init__() missing the argument {name!r}")
            if named or len(args) > len(names):
                raise TypeError(f"{cls.__name__}.__init__() takes no such argument: {', '.join(named) or args[len(names)]!r}")

        def __repr__(self):
            return f"{type(self).__qualname__}({', '.join(f'{name}={getattr(self, name)!r}' for name in shown)})"

        def __eq__(self, other):
            if other.__class__ is not self.__class__:
                return NotImplemented
            return self is other or all(getattr(self, name) == getattr(other, name) for name in compared)

        def __hash__(self):
            return hash(tuple([getattr(self, name) for name in compared]))

        methods = {"__init__": __init__, "__repr__": __repr__, "__eq__": __eq__, "__hash__": __hash__ if frozen else None}
        if frozen:
            methods |= {"__setattr__": _refuse_to_set, "__delattr__": _refuse_to_delete}
        for name, method in methods.items():
            if name not in cls.__dict__:
                setattr(cls, name, method)
        cls.__dataclass_fields__ = _ForDataclasses(cls, fields, frozen, "__dataclass_fields__")
        cls.__dataclass_params__ = _ForDataclasses(cls, fields, frozen, "__dataclass_params__")
        return cls

    def _has_a_default(one):
        return one.default is not _NONE or one.default_factory is not _NONE

    def _refuse_to_set(self, name, value):
        from dataclasses import FrozenInstanceError

        raise FrozenInstanceError(f"cannot assign to field {name!r}")

    def _refuse_to_delete(self, name):
        from dataclasses import FrozenInstanceError

        raise FrozenInstanceError(f"cannot delete field {name!r}")

    class _ForDataclasses:
        """What `dataclasses` knows a class of its own by."""

        def __init__(self, cls, fields, frozen, name):
            self.cls, self.fields, self.frozen, self.name = cls, fields, frozen, name

        def __get__(self, instance, owner):
            import dataclasses

            told = [(name, self.cls.__annotations__[name], dataclasses.field(
                **{key: value for key in ("default", "default_factory") if (value := getattr(one, key)) is not _NONE}, compare=one.compare, repr=one.repr))
                for name, one in self.fields.items()]
            found = getattr(dataclasses.make_dataclass(self.cls.__name__, told, frozen=self.frozen), self.name)
            setattr(self.cls, self.name, found)
            return found
