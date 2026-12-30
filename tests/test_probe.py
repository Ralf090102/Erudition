"""A look at where the walk's time goes. Throwaway."""
import os
import time

import pytest
from test_stalls import TESTS, run  # noqa: F401
from test_ui_server import OWN_PORTS, _own_doors

INNER = '''
import cProfile, io, pstats, faulthandler
sys.path[:0] = ["{scripts}"]
T0 = time.monotonic()
def say(what):
    with open("{told}", "a") as file:
        file.write(f"{{time.monotonic() - T0:7.2f}} {{what}}\\n")


@pytest.fixture(scope="module")
def asks(tmp_path_factory):
    from walks import server, world
    say("imported")
    root = tmp_path_factory.mktemp("walk").resolve()
    profile = cProfile.Profile()
    profile.enable()
    world.build(root, {doors})
    say("built")
    one = server.Asks(root, {port})
    say("asks")
    profile.disable()
    text = io.StringIO()
    pstats.Stats(profile, stream=text).strip_dirs().sort_stats("cumulative").print_stats(45)
    with open("{told}", "a") as file:
        file.write(text.getvalue())
    for name in ("anew", "serve", "ask", "settle", "disk", "time_goes_on", "lets_time_go_on", "start", "stop", "order", "again"):
        for cls in type(one).__mro__[:-1]:
            if name in cls.__dict__ and callable(cls.__dict__[name]):
                def wrap(real, name=name):
                    def timed(*given, **more):
                        began = time.monotonic()
                        try:
                            return real(*given, **more)
                        finally:
                            took = time.monotonic() - began
                            if took > 0.2:
                                say(f"  {{name}} took {{took:.2f}} {{str(given[1:4])[:90]}}")
                    return timed
                setattr(cls, name, wrap(cls.__dict__[name]))
                break
    yield one
    one.close()
    say("closed")


@pytest.mark.parametrize("number", [1, 2])
def test_a_walk(asks, number):
    from walks import server
    say(f"walk {{number}}")
    profile = cProfile.Profile()
    profile.enable()
    server.play(asks, [{{"do": "open", "account": "", "thread": "thread-garden"}}])
    profile.disable()
    text = io.StringIO()
    pstats.Stats(profile, stream=text).strip_dirs().sort_stats("cumulative").print_stats(28)
    say(f"played {{number}}")
    with open("{told}", "a") as file:
        file.write(text.getvalue())
    raise ZeroDivisionError
'''


@pytest.mark.parametrize("often", [1, 1000000])
def test_probe(run, tmp_path, often, capsys, monkeypatch):  # noqa: F811
    import subprocess
    real = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda *given, **more: real(*given, **{**more, "timeout": 300}))
    told = tmp_path / "told.txt"
    began = time.monotonic()
    said = run(INNER.format(scripts=TESTS.parent / "scripts", doors=_own_doors()[1], port=OWN_PORTS[0], told=told), often=often)
    with capsys.disabled():
        print(f"\n===== often={often}: {time.monotonic() - began:.1f} s, cpus {os.cpu_count()}, load {os.getloadavg()}")
        print(told.read_text())
        print("\n".join(line for line in said.text.splitlines() if ": 0.01 s" in line or "pauses" in line or "passed" in line or "failed" in line)[:9000])
