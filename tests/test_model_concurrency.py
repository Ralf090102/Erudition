"""v4/03: a Hypothesis state machine that runs Erudition's writers at once
against one temp vault and checks, after every step, that no acknowledged
write was lost.

Shape (01's spike, `specs/v4/spike.md`): threads in one process, with every
writer forced to pause between its read and its write, so two writers that
don't share the lock always interleave. Every writer passes a pause point
right after its read: the server writers in `_stamp_completed_tasks`, the Log
writers in `dailynote.insert_log_line`, the pending writers in `pending._write`. The
order writers pass it is the order they write in when they hold the lock, and
the model replays the batch in that order.

Profiles: `ci` (50 examples, the default) and `deep` (500), chosen with
HYPOTHESIS_PROFILE. The examples are divided over PARTS independent searches,
so CI can spread them over workers and shards: in one piece this test was the
longest in the suite (87 s on a Windows runner) and set CI's floor.
"""

from __future__ import annotations

import importlib
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest
from conftest import GIT_BACKGROUND_OFF
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, run_state_machine_as_test

from erudition import dailynote, logline, memory_sync, pending
from erudition.git_utils import sync_at_stop
from erudition.interface import load_interface
from erudition.logline import Draft
from erudition.manifest import load_manifest

DAY = "2026-12-05"
DAILY = "Daily/2026-12/2026-12-05.md"
MARKER = "<!--m-->"
BASE = f"---\ntype: daily\ndate: {DAY}\n---\n\n# {DAY}\n\n## Log\n-\n\n## Notes\n{MARKER}\n"
INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:test"]
"""
MANIFEST = '[notes]\ninterface = "System/note-interface.toml"\n\n[git_sync]\nenabled = true\n'
PAUSE_SECONDS = 0.01
PARTS = 5
WRITERS = ("append_log_line", "write_note", "append_to_note", "str_replace_in_note", "add_pending", "resolve_pending", "memory")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True
    )


@pytest.fixture(scope="module")
def template(tmp_path_factory) -> Path:
    """A vault with a git repo and a bare remote at `../remote.git`, built
    once and copied for each example."""
    root = tmp_path_factory.mktemp("model-template")
    vault = root / "vault"
    for rel, text in {
        "System/machines.toml": MANIFEST,
        "System/note-interface.toml": INTERFACE,
        "Templates/Daily.md": BASE,
        DAILY: BASE,
        "01-Projects/Alpha/Alpha.md": "---\ntype: project\n---\n",
        "Memory/MEMORY.md": "",
        ".gitignore": ".erudition/\n",
    }.items():
        path = vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(root / "remote.git")], check=True, timeout=30)
    subprocess.run(["git", "init", "-q", "-b", "main", str(vault)], check=True, timeout=30)
    for key, value in [("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")]:
        _git(vault, "config", key, value)
    for repo in (vault, root / "remote.git"):  # A module's fixture is made before each test's own settings.
        for key, value in GIT_BACKGROUND_OFF:
            _git(repo, "config", key, value)
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", "seed")
    _git(vault, "remote", "add", "origin", "../remote.git")
    _git(vault, "push", "-q", "-u", "origin", "main")
    return root


def _sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    current = None
    for line in text.split("\n"):
        if line.startswith("## "):
            current = line[3:].strip()
            out.setdefault(current, [])
        elif current is not None and line.strip() and line.strip() != "-":
            out[current].append(line)
    return out


def _log_line(token: str) -> str:
    return logline.format_line("Alpha", token)


class Writers(RuleBasedStateMachine):
    template: Path
    memory_target_root: Path

    def __init__(self) -> None:
        super().__init__()
        self.root = Path(tempfile.mkdtemp(prefix="erudition-model-"))
        shutil.copytree(self.template, self.root, dirs_exist_ok=True)
        self.vault = self.root / "vault"
        self.memory_target = self.root / "memory-mirror"
        import os

        os.environ["ERUDITION_VAULT_PATH"] = str(self.vault)
        import erudition.server

        self.server = importlib.reload(erudition.server)
        self.interface = load_interface(self.vault, load_manifest(self.vault))
        self.counter = 0
        # token -> "log" | "text" | "pending" | "approved"
        self.facts: dict[str, str] = {}
        self.log_before: list[str] = []

    def teardown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _token(self) -> str:
        self.counter += 1
        return f"tok{self.counter:04d}x"

    def _daily(self) -> str:
        return (self.vault / DAILY).read_text(encoding="utf-8")

    # --- one writer each -------------------------------------------------

    def _run(self, kind: str, token: str, pending_ids: list[str]):
        if kind == "append_log_line":
            return self.server.append_log_line("Alpha", token, date=DAY).startswith("Logged")
        if kind == "write_note":
            content = BASE.replace("## Notes\n", f"## Notes\n{token}\n")
            return self.server.write_note(DAILY, content, overwrite=True).startswith("Written")
        if kind == "append_to_note":
            return self.server.append_to_note(DAILY, f"{token}\n").startswith("Written")
        if kind == "str_replace_in_note":
            return self.server.str_replace_in_note(DAILY, MARKER, f"{token}\n{MARKER}").startswith("Written")
        if kind == "add_pending":
            draft = Draft("Alpha", f"draft {token}", source="auto:test", id=token, date=DAY)
            return pending.add_pending(self.vault, self.interface, draft).status == "written"
        if kind == "resolve_pending":
            if not pending_ids:
                return False
            report = pending.resolve_pending(self.vault, self.interface, [pending_ids[0]], [], {})
            return pending_ids[0] in report.approved
        if kind == "memory":
            result = self.server.save_memory(
                "user", f"note {token}", "hook", f"{token} (stated {DAY})", sessions=DAY
            )
            ok = memory_sync.mirror(self.vault / "Memory", self.memory_target, "Memory").ok
            return result.startswith("Written") and ok
        raise AssertionError(kind)

    @rule(kinds=st.lists(st.sampled_from(WRITERS), min_size=2, max_size=4))
    def batch(self, kinds: list[str]) -> None:
        kinds = [k for i, k in enumerate(kinds) if k != "memory" or "memory" not in kinds[:i]]
        if len(kinds) < 2:
            return
        pending_ids = [t for t, f in self.facts.items() if f == "pending"]
        jobs = [(f"w{i}-{k}", k, self._token()) for i, k in enumerate(kinds)]
        order: list[str] = []
        acked: dict[str, bool] = {}
        errors: list[str] = []
        record = threading.Lock()

        def passing() -> None:
            name = threading.current_thread().name
            with record:
                if name.startswith("w") and name not in order:
                    order.append(name)
            time.sleep(PAUSE_SECONDS)

        real = (self.server._stamp_completed_tasks, dailynote.insert_log_line, pending._write)

        def stamp(old, new):
            passing()
            return real[0](old, new)

        def insert(text, line):
            passing()
            return real[1](text, line)

        def write(*args):
            passing()
            return real[2](*args)

        self.server._stamp_completed_tasks, dailynote.insert_log_line, pending._write = stamp, insert, write
        start = threading.Barrier(len(jobs) + 2)  # the writers, the reader, this thread
        done = threading.Event()
        torn: list[str] = []

        def work(name: str, kind: str, token: str) -> None:
            start.wait(10)
            try:
                acked[name] = self._run(kind, token, pending_ids)
            except Exception as exc:  # noqa: BLE001 - reported as the step's failure
                errors.append(f"{name}: {exc!r}")

        def read() -> None:
            start.wait(10)
            whole_file_replaced = "write_note" in kinds
            while not done.is_set():
                try:
                    text = self.server.read_note(DAILY)
                except Exception as exc:  # noqa: BLE001 - a failed read is the step's failure
                    torn.append(f"read_note raised {exc!r}")
                    return
                if not text.startswith("---\n") or "\n## Log\n" not in text or MARKER not in text:
                    torn.append(text[:200])
                elif not whole_file_replaced:
                    seen = _sections(text).get("Log", [])
                    if not set(self.log_before) <= set(seen):
                        torn.append(text[:200])

        threads = [threading.Thread(target=work, args=job, name=job[0], daemon=True) for job in jobs]
        reader = threading.Thread(target=read, name="reader", daemon=True)
        try:
            for t in [*threads, reader]:
                t.start()
            start.wait(10)
            for t in threads:
                t.join(30)
        finally:
            done.set()
            reader.join(30)
            self.server._stamp_completed_tasks, dailynote.insert_log_line, pending._write = real

        assert not errors, errors
        assert not torn, f"a reader saw an incomplete Daily note during {kinds}: {torn[0]!r}"
        by_name = {name: (kind, token) for name, kind, token in jobs}
        for name in order:
            kind, token = by_name[name]
            if not acked.get(name):
                continue
            if kind == "append_log_line":
                self.facts[token] = "log"
            elif kind == "write_note":
                self.facts = {token: "text"}
            elif kind in ("append_to_note", "str_replace_in_note"):
                self.facts[token] = "text"
            elif kind == "add_pending":
                self.facts[token] = "pending"
            elif kind == "resolve_pending":
                assert self.facts.get(pending_ids[0]) == "pending", f"{pending_ids[0]} approved but not pending"
                self.facts[pending_ids[0]] = "approved"
        missing = [n for n, ok in acked.items() if ok and n not in order and by_name[n][1] != "memory"]
        assert not missing, f"acknowledged without passing the write point: {missing}"
        self._check_facts(kinds)
        self.log_before = _sections(self._daily()).get("Log", [])

    def _check_facts(self, kinds: list[str]) -> None:
        text = self._daily()
        sections = _sections(text)
        log, waiting = sections.get("Log", []), sections.get("Log (pending)", [])
        for token, kind in self.facts.items():
            if kind == "log":
                ok = _log_line(token) in log
            elif kind == "text":
                ok = token in text
            elif kind == "pending":
                ok = any(line.endswith(f"^{token}") for line in waiting)
            else:
                ok = any(line.endswith(f"^{token}") for line in log) and not any(token in line for line in waiting)
            assert ok, f"acknowledged {kind} write {token} lost after {kinds}:\n{text}"

    @rule()
    def stop_sync(self) -> None:
        """The Stop hook's git sync, alone: every batch before it has returned."""
        warnings = sync_at_stop(self.vault)
        assert warnings == [], warnings
        status = _git(self.vault, "status", "--porcelain").stdout
        assert status == "", status
        head = _git(self.vault, "rev-parse", "HEAD").stdout
        remote = _git(self.root / "remote.git", "rev-parse", "main").stdout
        assert head == remote

    @invariant()
    def no_lock_left(self) -> None:
        locks = sorted(p.name for p in (self.vault / ".erudition").glob("*.lock")) if (self.vault / ".erudition").is_dir() else []
        assert locks == [], locks

    @invariant()
    def log_ids_unique(self) -> None:
        ids = [line.rsplit("^", 1)[1] for line in _sections(self._daily()).get("Log", []) if " ^" in line]
        assert len(ids) == len(set(ids)), ids

    @invariant()
    def memory_mirror_matches(self) -> None:
        if not self.memory_target.is_dir():
            return
        source = {p.relative_to(self.vault / "Memory"): p.read_bytes() for p in (self.vault / "Memory").rglob("*.md")}
        target = {p.relative_to(self.memory_target): p.read_bytes() for p in self.memory_target.rglob("*.md")}
        index, block = source.pop(Path("MEMORY.md"), None), target.pop(Path("MEMORY.md"), None)
        assert source == target
        assert (index is None) == (block is None)
        assert index is None or index.strip() in block


@pytest.mark.parametrize("part", range(PARTS))
def test_writers_never_lose_an_acknowledged_write(part, template, monkeypatch, tmp_path):
    for name in ("ERUDITION_CONFIG", "ERUDITION_AUTO_COMMIT", "ERUDITION_MEMORY_FOLDER", "ERUDITION_LOCAL_MEMORY_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(template / "vault"))
    Writers.template = template
    # The loaded profile (ci or deep) sets the example count of all parts together; 10 steps each.
    examples = len(range(part, settings().max_examples, PARTS))
    run_state_machine_as_test(Writers, settings=settings(settings(), max_examples=examples, stateful_step_count=10))
