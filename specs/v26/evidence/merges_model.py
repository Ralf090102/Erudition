"""v26/07's rule as a model: one draft, two machines, one remote, no git.

Git's merge is an adversary: it may give any of what a union merge was seen to give. People decide, reword and delete at
random, also on what an unrepaired merge left. At the end both machines sync until nothing moves, and the draft has to
stand where the last decisions put it.

    python merges.py <rule> <rounds> <seed>      rule: table (the plan's first one), lines (the new one)
"""
from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field

W, L = "waits", "log"


@dataclass(eq=False)
class Commit:
    parents: tuple["Commit", ...]
    raw: frozenset  # of (section, text)
    what: str
    at: int
    decided: str = ""  # edited, approved, gone
    text: str = ""
    above: frozenset = field(default_factory=frozenset)  # ancestors, itself included

    def __post_init__(self):
        self.above = frozenset({self}).union(*(p.above for p in self.parents))


def seen(raw):
    """What a reader shows: a line of the Log hides the waiting one of the same id (`put_right`)."""
    logged = frozenset(x for x in raw if x[0] == L)
    return logged or raw


def base_of(a, b):
    common = a.above & b.above
    tops = [c for c in common if not any(c is not d and c in d.above for d in common)]
    assert len(tops) == 1, "two bases"
    return tops[0]


class Lines:
    """What the draft should be after a commit: (section, text, typed) or None."""

    def __init__(self):
        self.known = {}

    def of(self, c):
        if c not in self.known:
            self.known[c] = self._of(c)
        return self.known[c]

    def _of(self, c):
        if len(c.parents) == 2:
            a, b = c.parents
            base, one, two = self.of(base_of(a, b)), self.of(a), self.of(b)
            return joined(base, (one, a.at), (two, b.at))
        before = c.parents[0].raw if c.parents else frozenset()
        now, old = seen(c.raw), seen(before)
        if c.parents and now == old:
            return self.of(c.parents[0])
        if not now:
            return None
        fresh = sorted(now - old) or sorted(now)
        section, text = fresh[0]
        known = self.of(c.parents[0]) if c.parents else None
        if section == W and old and (known is None or known[0] == L):
            return known  # other words for a line that should have been gone are no decision
        typed = section == L and (W, text) not in before and (L, text) not in before and not (known and known[1] == text)
        if section == L and known and known[:2] == (L, text):
            typed = known[2]
        return section, text, typed


def rank(state):
    if state is None:
        return 1
    return {W: 0, L: 3 if state[2] else 2}[state[0]]


def joined(base, *sides):
    (one, at1), (two, at2) = sides
    if one == two or two == base:
        return one
    if one == base:
        return two
    return max(sides, key=lambda s: (rank(s[0]), s[1], str(s[0])))[0]


def table(base, a, b):
    """The plan's first table, on what the two sides' notes hold."""
    def one(raw):
        x = sorted(seen(raw))
        return x[0] if x else None
    base, a, b = one(base), one(a), one(b)
    if a == b:
        return a
    for x, y in ((a, b), (b, a)):
        if x and y and x[0] == W and y[0] == L:
            return y
        if x and x[0] == W and y is None:
            return None if base and base[0] == W else x
        if x and x[0] == L and y is None:
            return x if not (base and base[0] == L) else "as git"
    if a[0] == W:
        return a if b == base else b
    return b if base and a[1] == base[1] else a if base and b[1] == base[1] else max(a, b)


class Machine:
    def __init__(self, name, head, rule):
        self.name, self.head, self.rule, self.lines, self.looked = name, head, rule, Lines(), {head}


class World:
    def __init__(self, rule, rng):
        self.rng, self.clock, self.n = rng, 0, 0
        root = Commit((), frozenset(), "root", 0)
        self.remote, self.rule, self.told = root, rule, []
        self.a, self.b = Machine("a", root, rule), Machine("b", root, rule)

    def commit(self, m, raw, what, decided="", text=""):
        self.clock += 1
        m.head = Commit((m.head,), frozenset(raw), f"{m.name}: {what}", self.clock, decided, text)
        self.told.append(f"{self.clock} {m.head.what} -> {sorted(m.head.raw)}")

    def act(self, m):
        now = sorted(seen(m.head.raw))
        ways = ["nothing"]
        drafted = any(c.what.startswith("a: draft") for c in m.head.above)
        if m is self.a and not drafted:
            ways += ["draft"] * 9
        if now and now[0][0] == W:
            ways += ["approve", "edit", "discard"] + (["renew"] if m is self.a else [])
        if now and now[0][0] == L:
            ways += ["delete", "reword"]
        way = self.rng.choice(ways)
        if way == "nothing":
            self.commit(m, m.head.raw, "nothing")
            return
        self.n += 1
        if way in ("draft", "renew"):
            self.commit(m, {(W, f"d{self.n}")}, way)
            return
        line = self.rng.choice(now)
        rest = set(now) - {line}
        if way == "approve":
            self.commit(m, {(L, line[1])}, way, "approved", line[1])
        elif way == "edit":
            self.commit(m, {(L, f"e{self.n}")}, way, "edited", f"e{self.n}")
        elif way == "discard":
            self.commit(m, set(), way, "gone")
        elif way == "delete":
            left = sorted(rest)
            kept = left[0][1] if left else ""  # of two copies, the one that stays was chosen
            self.commit(m, rest, way, "" if (should := m.lines.of(m.head)) and kept == should[1] else ("edited" if kept[0] == "e" else "approved") if left else "gone", kept)
        else:
            self.commit(m, rest | {(L, f"e{self.n}")}, way, "edited", f"e{self.n}")

    def gits(self, base, a, b):
        """Anything that git was seen to make: clean by line, both kept, and a waiting line that lands in the Log."""
        clean = {x for x in a | b if (x in a and x in b) or x not in base}
        both = set(a | b)
        raw = self.rng.choice([clean, both])
        if self.rng.random() < 0.3:
            raw = {(L, t) if s == W else (s, t) for s, t in raw}
        return frozenset(raw)

    def sync(self, m, look=True):
        if self.remote not in m.head.above:
            if m.head in self.remote.above:
                m.head = self.remote
            else:
                self.clock += 1
                base = base_of(m.head, self.remote)
                raw = self.gits(base.raw, m.head.raw, self.remote.raw)
                m.head = Commit((m.head, self.remote), raw, f"{m.name}: merge", self.clock)
                self.told.append(f"{self.clock} {m.head.what} -> {sorted(raw)}")
        if look:
            self.look(m)
        self.remote = m.head

    def look(self, m):
        raw = m.head.raw
        if self.rule == "lines":
            want = m.lines.of(m.head)
            raw = frozenset({want[:2]} if want else set())
        else:
            for c in sorted(m.head.above - m.looked, key=lambda c: c.at):
                if len(c.parents) == 2:
                    a, b = c.parents
                    want = table(base_of(a, b).raw, a.raw, b.raw)
                    if want != "as git" and seen(raw) == seen(c.raw):
                        raw = frozenset({want} if want else set())
            m.looked = m.head.above
        if raw != m.head.raw:
            self.commit(m, raw, "put right")
        m.looked = m.head.above


def expected(head):
    """From the decisions alone: those that no other one followed, the dearest of them."""
    decisions = [c for c in head.above if c.decided]
    last = [c for c in decisions if not any(c is not d and c in d.above for d in decisions)]
    logged = [c for c in decisions if c.decided in ("edited", "approved")]
    if any(c.decided == "gone" and any(e in c.above for e in logged) for c in last) and not any(c.decided == "edited" for c in last):
        return "gone or approved", {c.text for c in last if c.decided == "approved"}
    edits = [c for c in last if c.decided == "edited"]
    if edits and any(g.decided == "gone" and any(e.decided == "edited" and e in g.above and not any(e in x.above for x in edits) for e in decisions) for g in last):
        return "gone or edited", {c.text for c in edits}  # the other edit had won, and that one was deleted
    for kind in ("edited", "approved", "gone"):
        if texts := {c.text for c in last if c.decided == kind}:
            return kind, texts
    drafts = [c for c in head.above if c.what in ("a: draft", "a: renew")]
    return "waits", {t for c in sorted(drafts, key=lambda c: c.at)[-1:] for _, t in c.raw}


def wrong(world):
    a, b = world.a.head, world.b.head
    if a.raw != b.raw:
        return f"the machines differ: {sorted(a.raw)} and {sorted(b.raw)}"
    kind, texts = expected(a)
    got = sorted(a.raw)
    if kind in ("edited", "approved"):
        good = len(got) == 1 and got[0][0] == L and got[0][1] in texts
    elif kind == "gone":
        good = not got
    elif kind.startswith("gone or"):  # a line of the Log deleted on one machine, approved on the other
        good = not got or (len(got) == 1 and got[0][0] == L and got[0][1] in texts)
    else:
        good = (not got and not texts) or (len(got) == 1 and got[0][0] == W and got[0][1] in texts)
    return "" if good else f"has {got}, should be {kind} {sorted(texts)}"


def main():
    rule, rounds, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    faults, shortest = 0, None
    for n in range(rounds):
        rng = random.Random(f"{seed}-{n}")
        world = World(rule, rng)
        for _ in range(rng.randint(2, 12)):
            m = rng.choice([world.a, world.b])
            for _ in range(rng.randint(0, 2)):
                world.act(m)
            if rng.random() < 0.7:
                world.sync(m, look=rng.random() < 0.7)
        for _ in range(3):
            world.sync(world.a)
            world.sync(world.b)
        if fault := wrong(world):
            faults += 1
            if shortest is None or len(world.told) < len(shortest[1]):
                shortest = (fault, world.told)
    print(f"{rule}: {faults} of {rounds} wrong")
    if shortest:
        print(shortest[0], *shortest[1], sep="\n  ")


main()
