"""What a thread's Story says of a shell command (v19/04): its first line for
the personal account, only words of fixed lists for any other."""

from __future__ import annotations

import secrets

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from erudition import commands

NAMED = {
    "git push origin client-x": "git push",
    "git frobnicate x": "git",
    "git -C /code/acme-app status": "git status",
    "git -c user.name=acme commit -m x": "git commit",
    "gh -R acme/app pr list": "gh pr",
    "kubectl -n acme-prod get pods": "kubectl get",
    "uv run pytest -q": "uv run pytest",
    "uv run --with acme-pkg pytest": "uv run pytest",
    "uv run acme_job.py": "uv run a script",
    "uv run python -m pytest": "uv run python -m pytest",
    "uv run \\\n  pytest": "uv run pytest",
    "uv run \\\r\n  pytest": "uv run pytest",
    "uv run -m pytest": "uv run a script",
    "uv run": "uv run",
    "python -m acme.job": "python -m a script",
    "python -u -m pytest": "python -m pytest",
    "npx vitest run": "npx a script",
    "npx @acme/deploy": "npx a script",
    "npm run acme-build": "npm run",
    "./acme-prod-migrate.sh": "a script",
    '"/Clients/Acme Corp/run"': "a script",
    'TOKEN="a b" curl x': "curl",
    "cd /code && FOO=1 make build": "make",
    "cd /code; ls": "ls",
    "(cd acme && git log)": "git log",
    "for f in acme/*; do grep x $f; done": "grep",
    "time python acme.py": "python",
    "env sudo docker compose up": "docker compose",
    "sudo -u acme git status": "git status",
    "timeout 60 pytest -q": "pytest",
    "nice -n 10 make": "make",
    "cat secrets.txt | grep key": "cat",
    "cat <<'EOF' > acme.txt\nrm -rf acme\nEOF": "cat",
    "# build acme\npytest -q": "pytest",
    'echo "unclosed': "echo",
    "export ACME=1": "a command",
    "": "a command",
    "\n \n": "a command",
    "/opt/acme/bin/git status": "git status",
    "git -C '' status": "git status",
    "uvx --from acme-tools ruff check": "uvx ruff",
    "uv run " * 400 + "pytest": "uv run uv run uv run",
    "uv --project /code/acme run --directory acme --group acme --extra acme pytest": "uv run pytest",
    "docker -H acme --context acme ps": "docker ps",
    "git --git-dir acme/.git --work-tree acme diff": "git diff",
    "pnpm exec acme && ls": "pnpm exec a script",
    "pnpm dlx vitest": "pnpm dlx a script",
    "npm exec -- tar acme": "npm exec tar",
    "python3 -m pip install acme": "python3 -m pip",
    "! grep -q acme x": "grep",
    "{ git log; }": "git log",
    "nohup make acme &": "make",
    "cd acme || exit 1; make": "make",
    "while :; do git fetch acme; done": "git fetch",
}


@pytest.mark.parametrize("command, said", NAMED.items(), ids=[command[:40] for command in NAMED])
def test_an_account_reads_words_of_fixed_lists(command, said):
    assert commands.named(command) == said


WORDS = {"a", "script", "command", "-m", *commands.KNOWN_TOOLS, *(word for words in commands.SUBCOMMANDS.values() for word in words)}


@settings(max_examples=400, deadline=None)
@given(st.lists(st.tuples(st.sampled_from([*NAMED, *(f"acme{sign}" for sign in "'\"\\;&|()#=$ \n")]), st.integers(0, 60),
                          st.integers(0, 60)), max_size=5))
def test_no_other_word_is_ever_said(pieces):
    """The table's commands, cut anywhere and put together."""
    said = commands.named("".join(command[start:start + length] for command, start, length in pieces))
    assert set(said.split()) <= WORDS and len(said) < 80


def test_the_personal_page_reads_the_first_line():
    assert commands.first_line("git log origin client-x") == "git log origin client-x"
    assert commands.first_line("\n  \n  cd /code && make\n") == "cd /code && make"
    assert commands.first_line("cat <<'EOF' > a.txt\nhi\nEOF") == "cat <<'EOF' > a.txt…"
    assert commands.first_line("x" * 200) == "x" * 200
    assert commands.first_line("x" * 300) == "x" * 200 + "…"
    assert commands.first_line(" \n") == "a command"


def test_a_word_too_long_to_read_is_left_out():
    """`redact` takes 20 seconds for a file of 60,000 hex digits on a line."""
    assert commands.first_line(f"echo {'1a' * 30_000} | xxd -r -p > logo.png") == "echo…"
    assert commands.first_line(f"curl -H 'Authorization: Bearer {'1a' * 600}' x") == "curl -H 'Authorization: Bearer…"
    assert commands.first_line("1a" * 30_000) == "a command"


@pytest.mark.parametrize("before", [0, 170, 186])
def test_a_secret_is_masked_also_where_the_line_is_cut(before):
    secret = secrets.token_hex(24)
    said = commands.first_line(f"{'x' * before} API_KEY={secret} make")
    assert len(said) <= 201 and secret[:4] not in said
    assert before or said == "API_KEY=[REDACTED:secret-assignment] make"
