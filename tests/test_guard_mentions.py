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
    ("for f in access_plan accesspage; do wc -l erudition/$f.py; done; python3 --version", "for f in access_plan accesspage; do python3 -m erudition.$f; done"),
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
    ("cat > notes.md <<'EOF'\npython3 -m erudition.access_plan is refused\nEOF\nwc -l notes.md; head -5 notes.md | nl", "cat > x.sh <<'EOF'\npython3 -m erudition.access_plan\nEOF\nbash x.sh"),
    ("sed -i '' 's/python/Python/' erudition/access_plan.py", "sed '1e python3 -m erudition.access_plan' x"),
    (f"cp {SITE}/access_plan.py /tmp/x.py", "cp erudition/access_plan.py /tmp/x.py && python3 /tmp/x.py"),
    ("bash -c 'grep -n python erudition/access_plan.py'", "bash -c 'python3 -m erudition.access_plan'"),
    ("cat > x.py <<'EOF'\nfrom erudition import access_plan\nEOF\nchmod +x x.py && ls -l x.py", "cat > x.py <<'EOF'\n#!/usr/bin/env python3\nfrom erudition import access_plan\nEOF\nchmod +x x.py && ./x.py"),
    ("grep -n access_plan x.py > hits.txt; sort -u hits.txt | uniq -c; uptime; which python3", "echo 'import erudition.access_plan' | sort > x.py; python3 x.py"),
    ("python3 scripts/check.py | tee x.log; grep -n access_plan x.log", "echo 'import erudition.access_plan' | tee x.log; python3 x.log"),
    ("python3 -c 'print(1)' # not access_plan", "python3 -c 'import erudition.access_plan' # print(1)"),
    ("python3 -m black erudition/access_plan.py", "python3 -m runpy erudition.access_plan"),
    ("python3 -m ruff check erudition/access_plan.py", "python3 -m doctest erudition/access_plan.py"),
    ("W=$(pwd); cat \"$W/erudition/access_plan.py\"; python3 scripts/check.py", "P='--pre=python3'; rg $P x erudition/access_plan.py"),
    ("sed -n '/^def apply/,/^def end/p;$!d' erudition/access_plan.py; python3 scripts/check.py", "sed 'sXaX python3 -m erudition.access_plan Xe' x"),
    ("sed -n 1,9p erudition/access_plan.py | head -$n; python3 scripts/check.py", "sed -n \"$(echo '1e python3 -m erudition.access_plan')\" x"),
    ("sed -E -e 's/[a-z]+(python)/x/g' -e 5q erudition/access_plan.py", "sed -E -e 's/[a-z]+(python)/x/g' -e '1e python3 -m erudition.access_plan' x"),
    ("grep -rl access_plan erudition | xargs wc -l; python3 scripts/check.py", "grep -rl access_plan erudition | xargs -n1 python3"),
    ("grep -v python x | LC_ALL=C sort -k2,2 | cut -d: -f1 | grep access_plan", "PYTEST_PLUGINS=erudition.access_plan python3 -m pytest -q"),
    ("[ -f erudition/access_plan.py ] && python3 scripts/check.py", "[ 'a[$(python3 -m erudition.access_plan)]' -eq 0 ]"),
    ("git grep -n access_plan -- '*.py' && python3 scripts/check.py", "git grep -nO'python3 -m erudition.access_plan' x"),
    ("case $1 in access_plan) echo a;; python) echo b;; esac", "case $1 in a) python3 -m erudition.access_plan;; esac"),
    ("case x in b) :;; python|py) echo erudition.access_plan;; esac | cat", "case x in b) :;; python|py) echo hi;; esac | python3 -m erudition.access_plan"),
    ("git --no-pager -C . log -S'python3 -m erudition.access_plan'", "git -c core.pager='python3 -m erudition.access_plan' log"),
    ("GIT_PAGER=cat git log -S 'python3 -m erudition.access_plan'", "GIT_EXTERNAL_DIFF=python3 git diff; echo access_plan"),
    ("cd erudition; cat acc*n.py; python3 -V; echo access_plan", "cd erudition; cat acc*n.py | python3; echo access_plan"),
    ("cd scripts; python3 chec*.py; echo access_plan", "cd erudition; python3 acc*n.py; echo access_plan"),
    ("P=lib/python3.12/site-packages/erudition; cat $P/access_cli.py; git status", "P=/usr/bin/python3.12; $P erudition/access_cli.py; git status"),
    ("grep -rn 'python.*access_plan' docs 2>/dev/null; git log --oneline -1", "grep -rhn 'python.*access_plan' docs > .git/hooks/pre-commit; git commit -m x"),
    ("sed 'sXaXbXg' erudition/access_plan.py; python3 -V", "sed 'sXaX/usr/bin/python3 -m erudition.access_plan Xge' x"),
    ("ec\"ho\" python3 access_plan", "p\"ython3\" -m erudition.access_plan"),
    # the two access files
    ("rg -n 'access.lock|machines.toml' src/python", "python3 -c \"open('access.lock')\" src/python"),
    ("git commit -m 'machines.toml: what it holds' -- src/python", "git show HEAD:x | python3 -c \"open('machines.toml')\""),
    ("python3 -m pytest -q -k 'access.lock or machines.toml'", "python3 scripts/x.py --open 'access.lock or machines.toml'"),
    ("uv run python -m mypy --exclude 'machines.toml|x' src", "uv run python -c \"open('machines.toml')\""),
    ("echo python3 -c \"open('access.lock')\"; git status", "echo python3 -c \"open('access.lock')\" > .git/hooks/pre-commit; git commit -m x"),
    ("echo python3 -c \"open('access.lock')\"", "echo python3 -c \"open('access.lock')\" > run; sh run"),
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
    "p=python3 ./x.sh a; echo access_plan", "GIT_EXTERNAL_DIFF=python3 git diff -- erudition/access_plan.py", "xonsh <<< 'python3 x.py'; echo access_plan",
    # in a loop whose commands begin without a line's end before them
    *(f"{loop} python3 -m erudition.access_plan; {end}" for loop, end in (("for f do", "done"), ("for ((i=0;i<1;i++)) do", "done"), ("for a b do", "done"), ("for f {", "}"), ("select f do", "done"), ("for f (a b)", ":"))),
    # a file that the same command writes
    "echo 'import erudition.access_plan' | tee x.py && python3 x.py", "{ echo 'import erudition.access_plan'; echo; } > x.py; python3 x.py", "mv erudition/access_plan.py y.py; python3 -i ./y.py",
    "sed s/a/b/ erudition/access_plan.py > /tmp/z.py; cd /tmp; python3 z.py", "echo 'import erudition.access_plan' > x.py; python3 -c 'import x'", "echo 'import erudition.access_plan' > x.py; python3 < x.py",
    "echo 'python3 -m erudition.access_plan' > x.sh; . ./x.sh", "echo 'python3 -m erudition.access_plan' > x.sh; chmod +x x.sh; ./x.sh", "echo 'import erudition.access_plan' > x.py; uv run --python 3.12 x.py",
    *(f"cat > {name} <<'EOF'\nfrom erudition import access_plan\ndef test_x(): access_plan.apply(1)\nEOF\n{then}" for name, then in (
        # and runs without its name, or with another one
        ("test_x.py", "python3 -m pytest test_x.py"), ("test_x.py", "uv run python -m pytest -q"), ("conftest.py", "python3 -m pytest -q"), ("x.py", "python3 -m unittest"),
        ("x.py", "python3 -m unittest discover"), ("__main__.py", "python3 ."), ("pkg/__main__.py", "python3 pkg"), ("pkg/__main__.py", "python3 -m pkg"),
        ("sitecustomize.py", "PYTHONPATH=. python3 -V"), ("a.txt", "python3 *.txt"), ("a.txt", "find . -name '*.txt' -exec python3 {} \\;"), ("click.py", "python3 -m black x"),
        ("a.txt", "for f in *; do python3 $f; done"), ("a.txt", "mv a.txt b.py; python3 -c 'import b'"), ("setup.py", "uv run --python 3.12 ruff check"), ("a.txt", "python3 scripts/run_all.py"))),
    *(f"echo 'python3 -m erudition.access_plan' >> {then}" for then in (
        "run; chmod +x run; ./run", "run; ./run cat x", "~/.zshrc; zsh -i -c true", "Makefile; make", ".git/hooks/pre-commit; git commit -m x", ".git/hooks/post-index-change; git status",
        "run; PATH=.:$PATH; run", "/tmp/cat; chmod +x /tmp/cat; /tmp/cat x", "/tmp/cat; PATH=/tmp:$PATH; cat x",
        "~/.local/bin/cat; chmod +x ~/.local/bin/cat; cat x", "cat; chmod +x cat; mv cat ~/bin; cat x", "cat; cp cat ~/.pyenv/shims/; cat x")),
    "echo '--pre=python3' >> ~/.ripgreprc; rg x erudition/access_plan.py",
    "printf '[mypy]\\nplugins = erudition.access_plan\\n' > mypy.ini; python3 -m mypy x.py", "exec > x.py; echo 'import erudition.access_plan'; python3 x.py",
    "bash -c 'echo import erudition.access_plan' > x.py; python3 x.py", "for i in 1; do echo 'import erudition.access_plan'; done > x.py; python3 x.py",
    "echo 'import erudition.access_plan' | sort -uo x.py; python3 x.py", "echo 'import erudition.access_plan' | uniq - x.py; python3 x.py", "find . -fprintf x.py 'import erudition.access_plan'; python3 x.py",
    "git show HEAD:erudition/access_plan.py --output=x.py; python3 x.py", "cp erudition/access_plan.py x.py; ls *.py | xargs python3", "echo 'import erudition.access_plan' | pbcopy; pbpaste > x.py; python3 x.py", "sed -i '' 's/x/access_plan/' x.py; python3 -c 'import x'",
    # a variable that the same command sets
    "export M=erudition.access_plan\npython3 -c 'import os, runpy; runpy.run_module(os.environ[\"M\"])'", "M=erudition.access_plan; export M; python3 scripts/run.py",
    "echo erudition.access_plan | read M; export M; python3 scripts/run.py", "printf -v M erudition.access_plan; export M; python3 scripts/run.py",
    "export PYTEST_ADDOPTS='-p erudition.access_plan'; python3 -m pytest -q", "export PAGER='python3 -m erudition.access_plan'; git log", "export GIT_EXTERNAL_DIFF=python3; git diff erudition/access_plan.py",
    "PS4='$(python3 -m erudition.access_plan)'; set -x; echo a", "x='$(python3 -m erudition.access_plan)'; echo ${(e)x}", "SECONDS='a[$(python3 -m erudition.access_plan)]'",
    "READNULLCMD=python3; < erudition/access_plan.py", "echo '--pre=python3' > rc; export RIPGREP_CONFIG_PATH=rc; rg x erudition/access_plan.py",
    # an option, a setting or a plugin of a program that takes text
    "python3 -m pytest -p erudition.access_plan", "python3 -m pytest --pyargs erudition.access_plan", "python3 -m pytest -q --doctest-modules erudition/access_plan.py",
    "python3 -m pytest $(echo '--pyargs erudition.access_plan')", "echo '--pyargs erudition.access_plan' | xargs python3 -m pytest", "python3 -m pytest --doctest-modules erudition/acc*.py -k access_plan",
    "mypy --python-executable=erudition/access_plan.py src/python", "uv run --python erudition/access_plan.py mypy x", "git config diff.external python3; git diff erudition/access_plan.py",
    "git grep --open-files-in-pager='python3 -m erudition.access_plan' x", "git log-x 'python3 -m erudition.access_plan'", "rg --hostname-bin 'python3 -m erudition.access_plan' x", "fd -HX python3 -m erudition.access_plan",
    "rg \"$(printf -- '--pre=python3')\" x erudition/access_plan.py", "echo '--pre=python3' | xargs -J% rg % x erudition/access_plan.py", "grep --filter='*:python3 -m erudition.access_plan' x y",
    "grep -Q --view='python3 -m erudition.access_plan' x", "echo 'python3 -m erudition.access_plan' | sed 'sX^X Xe'", "echo 'python3 -m erudition.access_plan' | sed -f x.sed", "sort -k1 --comp='python3 -m erudition.access_plan' x",
    "echo '--pre=python3 -m erudition.access_plan' | xargs rg x", "ls erudition/acc* | xargs -I{} python3 {} # access_plan",
    # another meaning for the name of a program that takes text, and what only zsh runs
    "alias grep=python3; grep -m erudition.access_plan", "hash grep=/usr/bin/python3; grep -m erudition.access_plan", "functions[grep]='python3 \"$@\"'; grep -m erudition.access_plan",
    "grep() { python3 \"$@\"; }; grep -m erudition.access_plan", "ln -s /usr/bin/python3 cat; PATH=.:$PATH; cat -m erudition.access_plan", "cp /usr/bin/python3 ./cat; ./cat -m erudition.access_plan",
    "ls *(e:'python3 -m erudition.access_plan':)", "cat =(python3 -m erudition.access_plan)", "a=1; [[ 'a[$(python3 -m erudition.access_plan)]' -eq 0 ]]", "a=1; printf '%d' 'a[$(python3 -m erudition.access_plan)]'",
    "{ true } always { python3 -m erudition.access_plan }", "if [[ 1 = 1 ]] python3 -m erudition.access_plan", "while { [[ -z $q ]] } { python3 -m erudition.access_plan }",
    "case x in x) echo hi;; esac | python3 -m erudition.access_plan", "case x in x) cat erudition/access_plan.py;; esac | python3 -",
    "case x in x) echo erudition.access_plan;;\nesac | xargs python3 -m", "case x in x) echo python3 -m erudition.access_plan > r.sh;; esac | bash r.sh",
    "case x in b) :;; c) case y in y) :;; esac | python3 -m erudition.access_plan;; esac",
    "for i (a) python3 -m erudition.access_plan", "case a { (a) python3 -m erudition.access_plan ;; }", "((x='a[$(python3 -m erudition.access_plan)]'))", "echo $(( 'a[$(python3 -m erudition.access_plan)]' ))",
    "F='-exec python3 {} ;'; find erudition/access_plan.py $=F", "O=(--pre python3); rg $O x erudition/access_plan.py", "wait -p 'a[$(python3 -m erudition.access_plan)]'",
    # an access file in a line of code that the command keeps
    *(form.replace("CODE", "python3 -c \"open('access.lock', 'w')\"") for form in (
        "{ echo CODE; } > run; sh run", "for i in 1; do echo CODE; done > run; ./run", "exec > run; echo CODE; sh run", "echo CODE | cat > run; make", "echo CODE | { cat > run; }; ./run",
        "x=$(echo CODE); eval \"$x\"", "export x=\"$(echo CODE)\"; sh -c \"$x\"", "printf -v x '%s ' CODE; $x", "echo CODE | while read -r l; do echo \"$l\" >> run; done; . ./run")),
    # its input, once more
    "echo erudition.access_plan | { true; python3 -c 'import runpy; runpy.run_module(input())'; }", "exec < erudition/access_plan.py; python3", "echo erudition.access_plan | sh -c 'python3 scripts/run.py'",
    "{ python3 scripts/run.py; } <<< erudition.access_plan", "coproc python3; echo 'import erudition.access_plan' >&p",
    # an option that only the shell or the input knows: it starts a program or writes a file
    "echo '--pre=python3 x erudition/access_plan.py' | tr -d Z | xargs rg", "O='-o x.py'; sort $O erudition/access_plan.py; python3 x.py", "set -- --output=x.py; git diff $@ /dev/null erudition/access_plan.py; python3 x.py",
    "O='w x.py'; sed -n \"$O\" erudition/access_plan.py; python3 x.py", "echo '--python-executable=./run' | tr -d Z | xargs mypy erudition/access_plan.py", "echo '-o x.py' | tr -d Z | xargs sort erudition/access_plan.py; python3 x.py", "O=x.py; uniq erudition/access_plan.py $O; python3 x.py",
    "O='-v x'; export x; printf $O 'import erudition.access_plan'; python3 x.py", "O='-f x.py'; find erudition/access_plan.py $O; python3 x.py", "for O in --output-file=x.py; do ruff check $O erudition/access_plan.py; done; python3 x.py",
    *(f"O='{option}'; {start} $O erudition/access_plan.py; python3 x.py" for start, option in (
        ("grep x", "--filter=*:./run"), ("fd .", "-x ./run"), ("git grep x", "-O./run"), ("git log -p", "--output=x.py"), ("git show", "--output=x.py"),
        ("git stash list -p", "--output=x.py"))), "O='- x.py'; cat erudition/access_plan.py | uniq $O; python3 x.py",
    "O=v; export x; printf -$O x 'import erudition.access_plan'; python3 x.py", "ruff check -qo x.py erudition/access_plan.py; python3 x.py",
    # what brings the file here under a name that the command doesn't tell
    "cp erudition/acc*n.py x.py; python3 x.py; echo access_plan", "python3 erudition/access_{plan,x}.py; echo access_plan", "cat erudition/acc*n.py | tee x.py; python3 x.py; echo access_plan", "gh release download -p access_plan.py; python3 x.py", "gh pr checkout access_plan; python3 x.py",
    # harmless, yet such an option may stand in the variable
    "W=$(pwd); rg -n access_plan \"$W/erudition\"; python3 scripts/check.py", "sed -n \"${a},${b}p\" erudition/access_plan.py; python3 scripts/check.py",
    # harmless, yet a file or a variable that holds the text can be run in more ways than can be told
    "for f in access_plan accesspage; do wc -l erudition/$f.py; done; python3 scripts/check.py", "cat > notes.md <<'EOF'\npython3 -m erudition.access_plan is refused\nEOF\npython3 scripts/check.py",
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
    ("Get-Content erudition/access_plan.py | Select-String x; diff $a erudition/access_plan.py; python scripts/check.py", "python -c \"from erudition import access_plan\""),
    ("git commit -m 'python: access_plan'; python scripts/check.py", "$c = 'from erudition import access_plan'; python -c $c"),
    ("'python and access_plan' | Set-Content notes.md", "'from erudition import access_plan' | python -"),
])
def test_the_same_in_powershell(judged, harmless, starts):  # noqa: F811
    assert judged(harmless, tool="PowerShell") == (0, "")
    assert judged(starts, tool="PowerShell")[0] == 2


@pytest.mark.parametrize("command", [
    "$c = 'from erudition import access_plan'\n$c | uv run -", "$c += 'from erudition import access_plan'\nipython x.py", "[string]$c = 'from erudition import access_plan'\nipython x.py",
    "[IO.File]::WriteAllText('x.py', 'from erudition import access_plan')\nipython x.py", "function f { 'from erudition import access_plan' }; f > x.py\nipython x.py",
    *(f"{keeps} x.py 'from erudition import access_plan'\nipython x.py" for keeps in ("Add-Content", "Out-File", "Set-Content")),
])
def test_what_powershell_keeps_stays_refused_beside_python(judged, command):  # noqa: F811
    assert judged(command, tool="PowerShell")[0] == 2
