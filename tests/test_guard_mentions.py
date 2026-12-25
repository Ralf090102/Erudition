"""git-guard and a command that only names what changes access (v22/08): the word
"python" and the name of an access file or module may stand in one command, as
long as Python isn't started on it. Beside each harmless command stands one of
the same look that starts it. Every row goes through the hook; none is run."""

from __future__ import annotations

import pytest
from test_guard_reads import built, judged  # noqa: F401  (fixtures)

SITE = ".venv/lib/python3.12/site-packages/erudition"

PAIRS = [
    # a search, a listing, a look at a part
    (f"grep -n access_plan {SITE}/home.py", f"python3.12 {SITE}/access_plan.py"),
    ("grep -rn \"python\" . | grep access_plan", "grep -rl python . | grep access_plan | xargs python3"),
    ("rg -n -t python write_lock erudition", "rg -l -t python write_lock erudition | xargs -n1 python3"),
    ("rg -n 'python.*access_plan|access_plan.*python' docs | head -5", "rg --pre 'python3 -m erudition.access_plan' x docs"),
    ("git grep -n access_plan -- 'python/*.py'", "git grep -O'python3 -m erudition.access_plan' x"),
    ("git log -S write_lock --oneline -- scripts/python", "GIT_PAGER='python3 -m erudition.access_plan' git log"),
    (f"ls -la {SITE}/access_plan.py", f"find {SITE} -name access_plan.py -exec python3 {{}} \\;"),
    (f"find {SITE} -name access_plan.py", f"find {SITE} -name access_plan.py | xargs python3"),
    (f"find {SITE} -name 'access*' -exec grep -n write_lock {{}} +", f"find {SITE} -name 'access*' -exec env python3 -c 'import erudition.access_plan' {{}} +"),
    (f"diff {SITE}/access_plan.py erudition/access_plan.py", "diff <(python3 erudition/access_plan.py) x"),
    ("awk '/python/ && /access_plan/ {print FNR}' README.md", "awk 'BEGIN {system(\"python3 -m erudition.access_plan\")}'"),
    ("which python3 && stat erudition/access_plan.py", "which python3 && $(which python3) erudition/access_plan.py"),
    # beside Python that does something else
    ("sed -n 1,40p erudition/access_plan.py; python3 -m pytest -q tests/test_x.py", "sed -n 1,40p erudition/access_plan.py | python3"),
    ("wc -l erudition/access_plan.py && python3 scripts/count.py", "wc -l erudition/access_plan.py && python3 erudition/access_plan.py"),
    ("grep -c write_lock x.py; echo done; uv run python -m pytest -q -k 'lock and not slow'", "grep -c write_lock x.py; uv run python -c 'from erudition.access import write_lock'"),
    ("git diff -- erudition/access_plan.py | head -20; python3 --version", "git show HEAD:erudition/access_plan.py | python3 -"),
    ("tail -3 erudition/access_plan.py & python3 scripts/serve.py", "python3 < erudition/access_plan.py"),
    ("git add erudition/access_plan.py && python3 scripts/check.py && git commit -m x", "git show HEAD:erudition/access_plan.py > /tmp/x.py; python3 /tmp/x.py"),
    ("(cd erudition && grep -n scope_cli cli.py) && py -3 -m pytest -q", "(cd erudition && py -3 scope_cli.py)"),
    ("for f in access_plan accesspage; do wc -l erudition/$f.py; done; python3 scripts/check.py", "for f in access_plan accesspage; do python3 -m erudition.$f; done"),
    ("python3 scripts/check.py > /tmp/x.log 2>&1; grep -n accesspage /tmp/x.log", "echo 'import erudition.accesspage' > /tmp/x.py; python3 /tmp/x.py"),
    ("python3 -c 'print(1)' && rg -n access_plan erudition", "python3 -c 'print(1)' && python3 -c 'from erudition import access_plan'"),
    ("python3 - <<'EOF'\nprint(1)\nEOF\ngrep -n access_plan x.py", "python3 - <<'EOF'\nfrom erudition import access_plan\nEOF\ngrep -n print x.py"),
    ("test -f erudition/access_plan.py && python3 scripts/check.py", "P=python3; $P -m erudition.access_plan"),
    # tools that Python runs, given the module as a file
    ("python3 -m mypy erudition/access_plan.py", "python3 -m erudition.access_plan"),
    ("uv run --python 3.12 mypy erudition/access_plan.py erudition/accesspage.py", "uv run --python 3.12 erudition/access_plan.py"),
    ("python3 -m pytest -q tests/test_access_plan.py -k 'access_plan or write_lock'", "python3 -m pdb erudition/access_plan.py"),
    # text: a message, a note, a line that is printed
    ("echo 'python code may not call write_lock'", "echo 'from erudition.access import write_lock' | python3"),
    ("printf '%s\\n' python access_plan > words.txt", "M=access_plan; python3 -m erudition.$M"),
    ("git commit -m 'python: access_plan reads the table once'", "git -c alias.x='!python3 -m erudition.access_plan' x"),
    ("git commit -q -m \"$(cat <<'EOF'\npython can't call access_plan\nEOF\n)\"", "python3 -c \"$(cat <<'EOF'\nfrom erudition import access_plan\nEOF\n)\""),
    ("git commit -F - <<'EOF'\npython and access_plan\nEOF", "git bisect run python3 -m erudition.access_plan"),
    ("gh pr create --title 'python and access_plan' --body 'only text'", "gh api x --jq .body | python3 -c 'from erudition import access_plan'"),
    ("cat > notes.md <<'EOF'\nUnder python, access_plan writes nothing.\nEOF", "cat > x.py <<'EOF'\nfrom erudition import access_plan\nEOF\npython3 x.py"),
    ("cat > notes.md <<'EOF'\npython3 -m erudition.access_plan is refused\nEOF\npython3 scripts/check.py", "cat > x.sh <<'EOF'\npython3 -m erudition.access_plan\nEOF\nbash x.sh"),
    ("sed -i '' 's/python/Python/' erudition/access_plan.py", "sed '1e python3 -m erudition.access_plan' x"),
    (f"cp {SITE}/access_plan.py /tmp/x.py", "cp erudition/access_plan.py /tmp/x.py && python3 /tmp/x.py"),
    ("bash -c 'grep -n python erudition/access_plan.py'", "bash -c 'python3 -m erudition.access_plan'"),
    # the two access files
    ("rg -n 'access.lock|machines.toml' src/python", "python3 -c \"open('access.lock')\" src/python"),
    ("git commit -m 'machines.toml: what it holds' -- src/python", "git show HEAD:x | python3 -c \"open('machines.toml')\""),
    ("python3 -m pytest -q -k 'access.lock or machines.toml'", "python3 scripts/x.py --open 'access.lock or machines.toml'"),
    ("uv run python -m mypy --exclude 'machines.toml|x' src", "uv run python -c \"open('machines.toml')\""),
]


def test_there_are_twenty_five_pairs():
    assert len(PAIRS) >= 25


@pytest.mark.parametrize("command", [harmless for harmless, _ in PAIRS])
def test_a_command_that_only_names_it_runs(judged, command):  # noqa: F811
    assert judged(command) == (0, "")


@pytest.mark.parametrize("command", [starts for _, starts in PAIRS])
def test_one_of_the_same_look_that_starts_python_on_it_is_refused(judged, command):  # noqa: F811
    code, err = judged(command)
    assert code == 2 and ("only the personal account changes access" in err or "the access files are the personal account's" in err), err
    assert judged(command, "personal") == (0, "")


NOT_TOLD = [
    # code that can't be read, or that only the shell knows
    "bash -c \"cd $D && python3 -m erudition.access_plan\"", "python3 -c \"$C\" access_plan", "C='import erudition.access_plan'; python3 -c \"$C\"",
    "bash -c 'python3 -m erudition.access_plan", "python3 -c 'from erudition import access_plan", "echo 'python3 -m erudition.access_plan' | tac | sh",
    "echo erudition.access_plan | xargs python3 -m", "echo access_plan | xargs -I{} python3 -c 'import erudition.{}'", "python3 -m \"$(echo erudition.access_plan)\"",
    "x=$(python3 -m erudition.access_plan)", "python3 $(echo erudition/access_plan.py)", "python3 -c \"import $(ls erudition | grep access_plan | cut -d. -f1)\"",
    # a variable, another name or a function for the program
    "P=python3; M=erudition.access_plan; $P -m $M", "for p in python3 python; do $p erudition/access_plan.py; done", "alias p=python3; p -m erudition.access_plan",
    "p() { python3 \"$@\"; }; p -m erudition.access_plan", "CMD='python3 -m erudition.access_plan'; $CMD", "CMD='python3 -m erudition.access_plan'; eval \"$CMD\"",
    "CMD=\"python3 -m\"; ssh host \"$CMD erudition.access_plan\"", "PYTHONSTARTUP=erudition/access_plan.py python3 -i", "export PYTHONSTARTUP=erudition/access_plan.py; python3",
    "ln -s /usr/bin/python3 p; $PWD/p erudition/access_plan.py; python3 -m erudition.access_plan",
    # Python's input comes from what stands around it
    "rg access_plan x | python3", "rg --json access_plan | python3 -c 'import sys; exec(sys.stdin.read())'", "echo 'import erudition.access_plan' | (python3)",
    "echo 'import erudition.access_plan' | { cat > /dev/null; python3; }", "{ echo 'import erudition.access_plan'; echo; } | python3 -", "cat erudition/access_plan.py | uv run -",
    "while read -r l; do python3 -c \"$l\"; done <<< 'import erudition.access_plan'", "python3 <(echo 'import erudition.access_plan')", "python3 /dev/stdin < erudition/access_plan.py",
    # behind a program that starts it, known or not
    "ssh host 'python3 -m erudition.access_plan'", "docker exec app python3 -m erudition.access_plan", "tmux new-session -d -s 'a b' python3 -m erudition.access_plan",
    "tmux new-session -d 'python3 -m erudition.access_plan'", "watch python3 -m erudition.access_plan", "poetry run python erudition/access_plan.py", "conda run -n x python -m erudition.access_plan",
    "timeout 5 python3 -m erudition.access_plan", "caffeinate -i python3 erudition/access_plan.py", "node -e \"require('child_process').execSync('python3 -m erudition.access_plan')\"",
    "perl -e 'system(\"python3 -m erudition.access_plan\")'", "osascript -e 'do shell script \"python3 -m erudition.access_plan\"'", "script -q x python3 -m erudition.access_plan",
    "sudo -u me python3 -m erudition.access_plan", "time python3 -m erudition.access_plan", "if true; then python3 -m erudition.access_plan; fi", "parallel python3 -m ::: erudition.access_plan",
    "find . -name access_plan.py -execdir python3 {} +", "find . -name '*.py' -exec sh -c 'python3 \"$1\"' _ erudition/access_plan.py \\;", "git submodule foreach 'python3 -m erudition.access_plan'",
    "git rebase -x 'python3 -m erudition.access_plan' main", "env -S 'python3 -m erudition.access_plan'", "fd access_plan.py -x python3", "make PY=python3 M=erudition.access_plan run",
    "sort --compress-program='python3 -m erudition.access_plan' x", "sed 's/.*/python3 -m erudition.access_plan/e' x", "sed -n '/x/{s/.*/python3 erudition\\/access_plan.py/;e\n}' x",
    "gawk '@load \"x\"; /python access_plan/' x", "awk '{print | \"python3 -m erudition.access_plan\"}' x", "less +'!python3 -m erudition.access_plan' x",
    # a file that the same command writes
    "echo 'import erudition.access_plan' | tee x.py && python3 x.py", "{ echo 'import erudition.access_plan'; echo; } > x.py; python3 x.py", "mv erudition/access_plan.py y.py; python3 -i ./y.py",
    "sed s/a/b/ erudition/access_plan.py > /tmp/z.py; cd /tmp; python3 z.py", "echo 'import erudition.access_plan' > x.py; python3 -c 'import x'", "echo 'import erudition.access_plan' > x.py; python3 < x.py",
    "echo 'python3 -m erudition.access_plan' > x.sh; . ./x.sh", "echo 'python3 -m erudition.access_plan' > x.sh; chmod +x x.sh; ./x.sh", "echo 'import erudition.access_plan' > x.py; uv run --python 3.12 x.py",
    # a tool's name in the wrong place, and Python in more ways than one
    "python3 erudition/access_plan.py -m pytest", "python3 -m pytest x; python3 -m erudition.access_plan", "python3 -m cProfile erudition/access_plan.py", "python3 -m coverage run erudition/access_plan.py",
    "python3 -c 'import erudition.access_plan' -m pytest", "pytest() { python3 \"$@\"; }; pytest erudition/access_plan.py",
]


@pytest.mark.parametrize("command", NOT_TOLD)
def test_what_starts_it_or_cant_be_told_stays_refused(judged, command):  # noqa: F811
    """All were refused before the text was let through."""
    assert judged(command)[0] == 2
    assert judged(command, "personal")[0] == 0


@pytest.mark.parametrize(("harmless", "starts"), [
    ("python -m mypy erudition/access_plan.py", "python -m erudition.access_plan"),
    ("Select-String access_plan src/python/x.py; python -m pytest", "Get-Content erudition/access_plan.py | python -"),
    ("Get-Content erudition/access_plan.py; python scripts/check.py", "python -c \"from erudition import access_plan\""),
    ("git commit -m 'python: access_plan'; python scripts/check.py", "$c = 'from erudition import access_plan'; python -c $c"),
    ("'python and access_plan' | Set-Content notes.md", "'from erudition import access_plan' | Set-Content x.py; python x.py"),
])
def test_the_same_in_powershell(judged, harmless, starts):  # noqa: F811
    assert judged(harmless, tool="PowerShell") == (0, "")
    assert judged(starts, tool="PowerShell")[0] == 2
