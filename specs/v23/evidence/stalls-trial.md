# A first form of 17's pauses, tried on 2026-12-29

On the Mac with Python 3.11, against the trees of 714997bf (before the cures) and 636d2479 (0.25.0). Pauses at threads, waits, programs and locks, drawn by line, one line in ten; no slow program, nothing in the walks' server, and the ticks left as they are.

| Test | Before the cures | After | The same seed again |
|---|---|---|---|
| row 2, a thread joins a group | 4 of 24 seeds fall | 0 of 24 | seeds 1, 11 and 13, five times each: 5, 5 and 3 |
| row 4, documents of one look | 3 of 8 | 0 of 8 | not tried |

The form before it drew each pass by a count over all threads, one in twenty, and had no locks: it never found row 2, not even with a pause at every place of one kind. Its 5 s were used up after about 130 places, while the walk's test process alone passes about 1,500. A seed that had failed failed again in 1 of 3 tries.

Row 1 falls each time once the ticks are 0. Row 3 falls once every answer of the stand-in takes 1.2 s; one late answer, at any of 48 positions, didn't fail it.

The program, as a lead and not as the way it must be:

```python
"""Prototype of v23/17's plugin, for a review only."""
import hashlib, json, os, queue, random, subprocess, sys, threading, time
import pytest
SLEEP, MONO = time.sleep, time.monotonic
KINDS = os.environ.get("ST_KINDS", "start,wait,program,tick,lock").split(",")
RATE = float(os.environ.get("ST_RATE", "0.05"))
FIXED = os.environ.get("ST_FIXED")
BUDGET = float(os.environ.get("ST_BUDGET", "5"))
ONLY = os.environ.get("ST_ONLY")
state = dict(on=False, id="", left=0.0, n={}, had=[])
lock = threading._allocate_lock()
inside = threading.local()
SEED = "0"
def draw(kind, where):
    """A place is a line; one in 1/RATE gets a pause, once, at the pass that the seed says."""
    if not state["on"] or kind not in KINDS: return 0.0
    with lock:
        key = (kind, where)
        n = state["n"][key] = state["n"].get(key, 0) + 1
        r = random.Random(hashlib.sha256(f"{SEED}|{state['id']}|{key}".encode()).digest())
        if r.random() >= RATE or n != r.choice([1, 1, 2, 3, 4, 6, 10, 20]): return 0.0
        s = min(float(FIXED) if FIXED else r.uniform(.05, 1.5), state["left"])
        if s <= 0: return 0.0
        state["left"] -= s
        state["had"].append((kind, round(s, 2), where, n))
        return s
def where():
    f = sys._getframe(2)
    while f and (f.f_code.co_filename.endswith(("threading.py", "stalls.py", "queue.py", "subprocess.py", "socketserver.py"))): f = f.f_back
    return f"{os.path.basename(f.f_code.co_filename)}:{f.f_lineno}" if f else "?"
def after(real):
    def wrapped(*a, **k):
        if getattr(inside, "x", False): return real(*a, **k)
        inside.x = True
        try: out = real(*a, **k)
        finally: inside.x = False
        s = draw("wait", where())
        if s: SLEEP(s)
        return out
    return wrapped
class Late:
    def __init__(self, real): self._real = real
    def acquire(self, *a, **k):
        if not getattr(inside, "x", False):
            s = draw("lock", where())
            if s: SLEEP(s)
        return self._real.acquire(*a, **k)
    def release(self): self._real.release()
    def __enter__(self): return self.acquire()
    def __exit__(self, *a): self._real.release()
    def __getattr__(self, name): return getattr(self._real, name)
def install():
    if "lock" in KINDS:
        plain, again = threading.Lock, threading.RLock
        ours = lambda: "/erudition/" in sys._getframe(2).f_code.co_filename
        threading.Lock = lambda: Late(plain()) if ours() else plain()
        threading.RLock = lambda: Late(again()) if ours() else again()
    start = threading.Thread.start
    def begin(self):
        run, w = self.run, where()
        def late():
            s = draw("start", w)
            if s: SLEEP(s)
            run()
        self.run = late
        inside.x = True
        try: start(self)
        finally: inside.x = False
    threading.Thread.start = begin
    threading.Event.wait = after(threading.Event.wait)
    threading.Condition.wait = after(threading.Condition.wait)
    threading.Thread.join = after(threading.Thread.join)
    queue.Queue.get = after(queue.Queue.get)
    init = subprocess.Popen.__init__
    def popen(self, args, *a, **k):
        s = draw("program", where()) if (not ONLY or os.path.basename(str(args[0])) == ONLY) and not k.get("shell") and not isinstance(args, (str, bytes)) else 0
        if s: args = ["/bin/sh", "-c", f'sleep {s}; exec "$@"', "sh", *map(os.fspath, args)]
        init(self, args, *a, **k)
    subprocess.Popen.__init__ = popen
def pytest_addoption(parser): parser.addoption("--stalls", default="0")
def pytest_configure(config):
    global SEED
    SEED = config.getoption("--stalls")
    if not os.environ.get("ST_MAIN_OFF"): install()
    if "tick" in KINDS:
        from erudition import vaultscan
        vaultscan._FINE_TICK = vaultscan._COARSE_TICK = 0
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item):
    state.update(on=True, id=item.nodeid, left=BUDGET, n={}, had=[]); yield; state["on"] = False
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    rep = (yield).get_result()
    if rep.failed: rep.sections.append(("stalls", f"n={state['n']} had={state['had']}"))
    elif rep.when == "call" and os.environ.get("ST_TELL"): sys.__stderr__.write(f"\nTELL {item.name} n={state['n']}\n")
```
