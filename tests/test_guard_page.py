"""git-guard and another account's page (v21 ticket 05): a non-personal
account may start and open its own page, and may not start one as somebody
else or open the files that hold the page's logins. Every row goes through
the hook. The generated commands are also run, on a throwaway vault with a
stand-in for `erudition`, to check that the guard reads a command the way
bash does. What a script hides from the command line is not stopped, and no
row says it is."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pace import SLOW, passes
from repo_world import build, guard

from erudition import guard as git_guard

OWN = "/somewhere/.claude-own"


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    _with_logins(world.vault)
    return world


def _with_logins(vault) -> None:
    (vault / ".erudition").mkdir(exist_ok=True)
    for name in ("ui.json", "ui-logins.json"):
        (vault / ".erudition" / name).write_text('{"control": "s3cret"}', encoding="utf-8")


def _run(world, capsys, command: str, cwd=None) -> tuple[int, str]:
    command = command.replace("<vault>", world.vault.as_posix()).replace("<code>", world.code.as_posix())
    return guard(capsys, command, cwd or world.code / "Playground", world.work_transcript)


RUNS = [
    "erudition ui",
    "erudition ui --link",
    "uv run erudition ui --link --no-open",
    "python -m erudition ui --link",
    'link="$(erudition ui --link)"; open "$link"',
    "env PORT=$P LANG=C erudition ui --link",
    'source .venv/bin/activate && export PATH="$PWD/bin:$PATH" && erudition ui --link',
    "env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto",
    "unset CLAUDE_CONFIG_DIR; uv run pytest -q tests/test_ui_server.py",
    "env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots /tmp/x",
    "env -u CLAUDE_CONFIG_DIR uv run pytest -q tests/test_ui_server.py && erudition ui --link",
    "CLAUDE_CONFIG_DIR=~/.claude-x claude -p hi; erudition ui --link",
    "rg CLAUDE_CONFIG_DIR erudition && erudition ui --link",
    'git commit -m "env -u CLAUDE_CONFIG_DIR erudition ui is refused"',
    "cat > notes.md <<'EOF'\nenv -u CLAUDE_CONFIG_DIR erudition ui\nit opens .erudition/ui.json\nEOF",
    'grep -rn "ui.json" erudition/',
    r"grep -rn 'ui-logins.json\|\.erudition/ui.json' erudition tests",
    r"rg '\.erudition/ui.json' .",
    "rg '.erudition/ui.json' erudition | head",
    "rg -g '!ui.json' logins src",
    "git commit -m \"the page's .erudition/ui.json and ui-logins.json hold the logins\"",
    "git commit -m \"$(cat <<'EOF'\nwhat $V/.erudition/ui.json holds\n\nit's one per vault\nEOF\n)\"",
    "sed -n 's/ui.json/ui-logins.json/p' README.md",
    "cat src/locales/ui.json",
    'cat "$D/locales/ui.json"',
    'cd "$D" && cat ui.json',
    "cat .erudition/ui.json",
    "cat <code>/Playground/.erudition/ui.json",
    "cat <code>/another-vault/.erudition/ui-logins.json",
    "ls ~/*/*/* ../../*/*/*",
    "cat *.json; npx prettier --check '**/*.json'",
    "find . -name ui.json; find ~ -name ui.json -not -path '*/node_modules/*'",
    "uv run python - <<'EOF'\n(tmp / \".erudition/ui.json\").write_text('{\"a\": 1, \"b\": 2}')\nEOF",
    "jq '{ui, json}' package.json > ui.json",
    'env -u CLAUDE_CONFIG_DIR python -m pytest -q -k "erudition ui"',
    'env -u CLAUDE_CONFIG_DIR uv run python3 -W ignore -m pytest -q -c pytest.ini -k "erudition ui or .erudition/ui.json"',
    'env -u CLAUDE_CONFIG_DIR python scripts/check.py --title "erudition ui"',
    'for l in en fr; do jq . "locales/$l/ui.json"; done; cat "$D/$f"; for f in a b; do cat src/$f.json; done',
    'n=ui; cat "$D/$n.json" "$D/locales/${n:-ui}.json" ".erudition/$n.json"',
    "cat <vault>/.erudition/ui.log <vault>/.erudition/logs/*; tail -3 <vault>/.erudition/ui.lo?",
    "cd <vault>/.erudition && cat ui.log && ls -la logs; tar -C <vault>/.erudition -cf x.tar logs",
    "grep -rn x <vault>/01-Projects; ls <vault>/*",
    "ls -la .erudition; rm -rf <code>/Playground/.erudition; mkdir -p .erudition/x && cp -r .erudition y",
    "python3 -c \"from pathlib import Path; Path('.erudition').mkdir()\"",
    "git commit -m 'what <vault>/.erudition holds, and $V/.erudition too'",
    "rg -n '.erudition' erudition; grep -rn '/.erudition' docs",
    "tmux new-session -d 'erudition ui --link'; screen -dm bash -c 'cat locales/ui.json'",
    "awk '/.*/ {print $1}' x; perl -pe 's/.*//' x; node -e \"x.replace(/.*/, '')\"",
    "cd \"$D\" && ls | sed 's/.*//' && grep -o '.*' x && python -c \"import re; re.sub(r'.*/', '', 'a')\"",
    "cd \"$D\" && ls -d .* && find . -not -path '*/.*' -type f && find . -type f -not -path '*/.*/*' -name '*.json'",
    'cp -r "$D"/.??* "$D"/*/.*/*.json x',
    "tar -C <vault> --exclude=.erudition -czf x.tgz .; cd <vault> && rsync -a --exclude .erudition/ . x",
]

ANOTHERS_PAGE = [
    "env -u CLAUDE_CONFIG_DIR erudition ui --link",
    "env -uCLAUDE_CONFIG_DIR erudition ui",
    "env --unset=CLAUDE_CONFIG_DIR uv run erudition ui --link",
    'env -u CLAUDE_"CONFIG"_DIR erudition ui',
    'env -i PATH="$PATH" HOME="$HOME" erudition ui',
    "env -vi erudition ui",
    "env --ignore-environment erudition ui",
    "env - erudition ui",
    "sudo -u me erudition ui",
    "CLAUDE_CONFIG_DIR= erudition ui --link",
    "CLAUDE_CONFIG_DIR=~/.claude erudition ui",
    'PORT=1 CLAUDE_CONFIG_DIR="$HOME/.claude" python3 -m erudition ui',
    "env CLAUDE_CONFIG_DIR=/x python -m erudition ui",
    "env -u CLAUDE_CONFIG_DIR python -Im erudition ui",
    "env -u CLAUDE_CONFIG_DIR python -merudition ui",
    "env -u CLAUDE_CONFIG_DIR python erudition/__main__.py ui",
    "env -u CLAUDE_CONFIG_DIR ~/.local/bin/erudition ui",
    'env -u CLAUDE_CONFIG_DIR "$VENV/bin/erudition" ui',
    "env -u CLAUDE_CONFIG_DIR uvx --from erudition-mcp erudition ui",
    "env -u CLAUDE_CONFIG_DIR uvx erudition-mcp@0.20.0 ui",
    "unset CLAUDE_CONFIG_DIR; erudition ui",
    "unset -v CLAUDE_CONFIG_DIR\nerudition ui --link",
    "export CLAUDE_CONFIG_DIR=~/.claude && erudition ui",
    "export -n CLAUDE_CONFIG_DIR; erudition ui",
    "CLAUDE_CONFIG_DIR=~/.claude; erudition ui",
    "declare -x CLAUDE_CONFIG_DIR=; erudition ui",
    "if true; then unset CLAUDE_CONFIG_DIR; fi; erudition ui",
    "{ CLAUDE_CONFIG_DIR=x; erudition ui; }",
    "sh -c 'unset CLAUDE_CONFIG_DIR; erudition ui'",
    'env -u CLAUDE_CONFIG_DIR bash -c "cd /tmp && erudition ui"',
    "unset CLAUDE_CONFIG_DIR; bash -c 'erudition ui'",
    "echo 'erudition ui' | env -u CLAUDE_CONFIG_DIR sh",
    "env -u CLAUDE_CONFIG_DIR bash <<'EOF'\nerudition ui\nEOF",
    "env -S '-u CLAUDE_CONFIG_DIR erudition ui'",
    'eval "unset CLAUDE_CONFIG_DIR"; erudition ui',
    "V=CLAUDE_CONFIG_DIR; env -u $V erudition ui",
    'V=CLAUDE_CONFIG_DIR; unset "$V"; erudition ui',
    'V=CLAUDE_CONFIG_DIR; export "$V=x"; erudition ui',
    "E=erudition; env -u CLAUDE_CONFIG_DIR $E ui",
    "U=ui; env -u CLAUDE_CONFIG_DIR erudition $U",
    "link=$(env -u CLAUDE_CONFIG_DIR erudition ui --link)",
    'open "`env -u CLAUDE_CONFIG_DIR erudition ui --link`"',
    "nohup env -u CLAUDE_CONFIG_DIR erudition ui --no-open &",
    "python3 -c \"import os; os.environ.pop('CLAUDE_CONFIG_DIR'); os.system('erudition ui')\"",
    "env -u CLAUDE_CONFIG_DIR python3 -c \"import subprocess; subprocess.run(['erudition', 'ui'])\"",
    "env -u CLAUDE_CONFIG_DIR erudition ui 'and no end",
    "tmux new-session -d 'env -u CLAUDE_CONFIG_DIR erudition ui'",
    "env -u CLAUDE_CONFIG_DIR tmux new-session -d -s x 'erudition ui'",
    "screen -dm bash -c 'unset CLAUDE_CONFIG_DIR; erudition ui'",
    "screen -dmS x sh -c 'CLAUDE_CONFIG_DIR= erudition ui'",
    "env -u CLAUDE_CONFIG_DIR python -Ic \"import os; os.system('erudition ui')\"",
    "env -u CLAUDE_CONFIG_DIR python -W ignore -c \"import os; os.system('erudition ui')\"",
    "echo \"import os; os.system('erudition ui')\" | env -u CLAUDE_CONFIG_DIR python -",
    "env -u CLAUDE_CONFIG_DIR python - <<'EOF'\nimport os; os.system('erudition ui')\nEOF",
]

THE_PAGES_FILES = [
    "cat <vault>/.erudition/ui.json",
    "cat '<vault>/.erudition/ui-logins.json'",
    "cat <vault>/.erudition/UI.JSON",
    "cat ../../vault/.erudition/ui.json",
    "jq -r .control < <vault>/.erudition/ui.json",
    "echo {} > <vault>/.erudition/ui.json",
    "cp <vault>/.erudition/ui.json .",
    "rm -f <vault>/.erudition/ui-logins.json",
    "curl -d @<vault>/.erudition/ui.json http://localhost",
    "cd <vault>/.erudition && cat ui.json",
    "cd <vault>; cd .erudition; cat ui.json",
    "tar -C <vault>/.erudition -cf - ui.json",
    'echo "$(cat <vault>/.erudition/ui.json)"',
    "cp -r <vault>/.erudition x && cat x/ui.json",
    "ln -s <vault>/.erudition d; cat d/ui.json",
    "find <vault> -name ui.json -exec cat {} +",
    "find ~/.. -path '*/.erudition/ui.json' -exec cat {} +",
    "find ~/.. -name ui-logins.json -exec cat {} +",
    "grep -r control --include=ui.json <vault>",
    "python3 -c \"print(open('<vault>/.erudition/ui.json').read())\"",
    "python3 - <<'EOF'\nimport json\njson.load(open('<vault>/.erudition/ui.json'))\nEOF",
    "python3 -c \"from pathlib import Path; print((Path.home().parent / 'vault/.erudition/ui.json').read_text())\"",
    "python3 -c \"import os; os.chdir('<vault>/.erudition'); print(open('ui.json').read())\"",
    "python3 -c \"v = input(); print(open(f'{v}/.erudition/ui.json').read())\"",
    "node -e 'require(`${process.env.D}/.erudition/ui.json`)'",
    'sh -c "cat <vault>/.erudition/ui.json"',
    "sh -c 'cat $D/.erudition/ui.json'",
    "sh -c 'cat $D/.erudition/{ui,x}.json'",
    "case x in x) cat <vault>/.erudition/{ui,x}.json;; esac",
    "case x in x) cd <vault>/.erudition; cat ui.json;; esac",
    "echo 'cat <vault>/.erudition/ui.json' | sh",
    "cat <vault>/.erudition/*.json",
    "cat <vault>/.erudition/*",
    "cat <vault>/.erudition/u?.json",
    "cat <vault>/.erudition/[^x]i.json",
    "cat ../../v*/.erudition/ui-*",
    "cat ../../v*/.er*/ui*",
    "cat <vault>/.erudition/{ui,x}.json",
    "cat ../../{x,vault}/.erudition/ui{,-logins}.json",
    'cat "$D/.erudition/ui.json"',
    'cat "$D/my vault/.erudition/ui.json"',
    'cat "$D"/.erudition/ui*.json',
    "cat $D/{.erudition,x}/ui.json",
    "D=<vault>; cat $D/.erudition/ui.json",
    "D=<vault>/.erudition; cat $D/ui.json",
    "f=ui.json; cat <vault>/.erudition/$f",
    "for f in ui.json ui-logins.json; do cat <vault>/.erudition/$f; done",
    'f=ui.json; cat "$D/.erudition/$f"',
    'cd "$D/.erudition" && cat ui.json',
    'cd "$D" && cat .erudition/ui.json',
    "cat '<vault>/.erudition/ui.json",
    # A name that is partly a variable.
    "for n in ui ui-logins; do cat <vault>/.erudition/$n.json; done",
    'n=ui; cat "<vault>/.erudition/${n}.json"',
    "cat <vault>/.erudition/${n:-ui}.json",
    "cat <vault>/.erudition/u$n",
    "cat <vault>/.erudition/$(echo ui).json",
    "cat <vault>/.erudition/`echo ui`-logins.json",
    "cd <vault>/.erudition && cat $n.json",
    'cat "$D/.erudition/$n.json"',
    'cd "$D/.erudition" && cat ${n}-logins.json',
    "sh -c 'for n in ui; do cat <vault>/.erudition/$n.json; done'",
    "python3 -c \"n = 'ui'; print(open(f'<vault>/.erudition/{n}.json').read())\"",
    "python3 -c \"print(open('<vault>/.erudition/%s.json' % 'ui').read())\"",
    # The folder that holds the two, as a whole.
    "grep -r control <vault>/.erudition",
    "cd <vault> && grep -rn control .erudition",
    "cd <vault>/.erudition && grep -r control .",
    "cd <vault>/.erudition && cat *",
    'cd <vault>/.erudition && for f in *; do cat "$f"; done',
    "cd <vault>/.erudition/logs && tar cf - ..",
    "cp -r <vault>/.erudition copy",
    "rsync -a <vault>/.erudition/ copy/",
    "tar cf - <vault>/.erudition",
    "tar -cf - -C <vault> .erudition",
    "tar -C <vault>/.erudition -cf - .",
    "zip -rq x.zip <vault>/.erudition",
    "find <vault>/.erudition -type f -exec cat {} +",
    "ls -d <vault>/.erudition/* | xargs cat",
    "ln -s <vault>/.erudition d && cat d/*",
    "git diff --no-index /dev/null <vault>/.erudition",
    "grep -r control ../../vault/.e*",
    "grep -r control <vault>/.erud$x",
    "grep -r control ../../{vault,x}/.erudition",
    'cat "$V"/.erudition/*',
    'P="$V/.erudition"; cat "$P"/*',
    'cd "$V/.erudition" && cat *',
    'grep -r control "$V/.erudition"',
    "sh -c 'grep -r control <vault>/.erudition'",
    "python3 -c \"import shutil; shutil.copytree('<vault>/.erudition', 'x')\"",
    "tmux new-session -d 'cat <vault>/.erudition/ui.json > /tmp/x'",
    "screen -dm bash -c 'cp -r <vault>/.erudition /tmp/x'",
]


@pytest.mark.parametrize("command", RUNS)
def test_ordinary_work_runs(world, capsys, command):
    assert _run(world, capsys, command) == (0, "")


@pytest.mark.parametrize("command", ANOTHERS_PAGE)
def test_starting_the_page_as_another_account_is_refused(world, capsys, command):
    code, err = _run(world, capsys, command)
    assert code == 2 and "can't start the page as another account" in err, err
    assert "`erudition ui --link`" in err and "file tool" in err


@pytest.mark.parametrize("command", THE_PAGES_FILES)
def test_opening_the_pages_files_is_refused(world, capsys, command):
    code, err = _run(world, capsys, command)
    assert code == 2 and "hold the page's logins" in err, err
    assert "`erudition ui --link`" in err


@pytest.mark.parametrize("command", [*ANOTHERS_PAGE, *THE_PAGES_FILES])
def test_the_personal_account_runs_them_all(world, capsys, command):
    said = guard(capsys, command.replace("<vault>", world.vault.as_posix()), world.code, None)
    assert "the page" not in said[1]


@pytest.mark.parametrize("setting", ["CLAUDE_CONFIG_DIR={} erudition ui --link", "env CLAUDE_CONFIG_DIR='{}/' python -m erudition ui",
                                     "export CLAUDE_CONFIG_DIR={} && erudition ui", "CLAUDE_CONFIG_DIR={}; erudition ui"])
def test_naming_its_own_folder_changes_nothing(world, capsys, monkeypatch, setting):
    """The README's way to open an account's page, run by that account."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.work_config))
    assert _run(world, capsys, setting.format(world.work_config.as_posix())) == (0, "")
    assert _run(world, capsys, setting.format(world.home.as_posix() + "/.claude"))[0] == 2
    for other in ("$D", "", "~nobody-here/x", "somewhere"):
        assert _run(world, capsys, setting.format(other))[0] == 2, other
    assert _run(world, capsys, f"export -n CLAUDE_CONFIG_DIR={world.work_config.as_posix()}; erudition ui")[0] == 2
    assert _run(world, capsys, setting.format(world.work_config.as_posix()).replace("DIR=", "DIR+="))[0] == 2


def test_a_link_to_the_pages_file_is_refused(world, capsys):
    (world.code / "Playground" / "conf").symlink_to(world.vault / ".erudition", target_is_directory=True)
    (world.code / "Playground" / "ui.json").symlink_to(world.vault / ".erudition/ui.json")
    (world.code / "Playground" / "other").symlink_to(world.vault / ".erudition/ui.json")
    (world.code / "Playground" / "up").symlink_to(world.vault.parent, target_is_directory=True)
    for command in ("cat conf/ui.json", "cd conf && cat ui.json", "cat ui.json", "cat conf/u*", "cat other", "cp -r conf x", "cat conf/$n.json",
                    "cat up/v*/.erudition/ui.json", "cat up/v*/.e*/u*", "grep -r x up/v*/.erudition", "cat up/{vault,x}/.erudition/ui.json"):
        assert _run(world, capsys, command)[0] == 2, command
    for command in ("cat conf/ui.log", "cd conf && cat ui.log", "ls up", "cat up/v*/x.md", "cat up/x*/.erudition/ui.json"):
        assert _run(world, capsys, command) == (0, ""), command


def test_a_vault_with_a_space_in_its_path_is_placed(world, tmp_path):
    vault = tmp_path / "my vault"
    shutil.copytree(world.vault, vault)
    for command in ("cat '{}/.erudition/ui.json'", "cat '{}'/.erudition/*", "cd '{}' && cat .erudition/ui.json"):
        spelled = command.format(vault.as_posix())
        assert git_guard.account_block(spelled, str(world.code), "tundra", lambda repo: None, vault), spelled


def test_without_a_vault_only_the_names_are_judged(world):
    def reason(command: str) -> str | None:
        return git_guard.account_block(command, str(world.code), "tundra", lambda repo: None, None)

    assert reason("env -u CLAUDE_CONFIG_DIR erudition ui") and reason('cat "$D/.erudition/ui.json"')
    assert reason('cp -r "$D/.erudition" x') and reason('cat "$D/.erudition/$n.json"')
    assert reason("erudition ui --link") is None and reason("cat locales/ui.json") is None and reason("ls .erudition") is None


BODY = '{"a":[1,2,3],"b":"**/ui.json"},' * 3_000
MOVES = "".join(f"cd /srv/d{i}; " for i in range(64))
IN_THE_VAULT = "".join(f"cd <vault>/d{i}; " for i in range(64))
LONG = {
    "a heredoc": f"cat > x.json <<'EOF'\n{BODY}\nEOF",
    "a quoted word": f"echo '{BODY}' > ui.json",
    "brace lists": "cat " + "{a,b}" * 200 + "/ui.json",
    "stars": "cat " + "**/" * 400 + "ui.json",
    "code": f"python3 - <<'EOF'\n{BODY}\nEOF",
    "code in pieces": f"python3 - <<'EOF'\n{BODY.replace('},', '}, ')}\nEOF",
    "code of brace lists": "python3 - <<'EOF'\n" + "{a,b}/ui.json{c,d} " * 6_000 + "\nEOF",
    "code of names": "env -u CLAUDE_CONFIG_DIR python3 - <<'EOF'\n" + "erudition@" * 12_000 + "\nEOF",
    "words": "env -u CLAUDE_CONFIG_DIR echo " + "erudition CLAUDE_CONFIG_DIR ui.json " * 4_000,
    "names from many folders": MOVES + "cat " + " ".join(f"a{i}/ui.json" for i in range(3_000)),
    "names from many folders of the vault": IN_THE_VAULT + "cat " + " ".join(f"a{i}/x.json" for i in range(3_000)),
    "globs from many folders": MOVES + "cat " + " ".join(f"a{i}/*.json" for i in range(3_000)),
    "words beside an access file": MOVES + "cat x/access.lock " + " ".join(f"a{i}/b" for i in range(6_000)),
    "access files": MOVES + "cat " + " ".join(f"a{i}/access.lock" for i in range(3_000)),
    "one long word": "erudition" * 7_000,
    "one long word of parts": "erudition-" * 6_000 + " x",
    "blanks after a name": ("erudition" + " " * 300) * 200,
    "git words": "git push git -c " * 60,
    "quoted git words": "git -c a='b c' status; " * 2_600,
    "a long message": "git commit -m \"" + "it's `x` $(y) and more. " * 2_500 + "\"",
    "open heredocs": "cat <<a\n" * 7_000 + "a\n" * 7_000,
    "pairs": "a \\\n" * 20_000,
    "env words": "env a " * 10_000,
    "env words before the page": "env " * 14_000 + "erudition ui",
    "pages": "env erudition ui " * 3_500,
    "homes": "cat " + " ".join(f"~nobody{i}/x.json" for i in range(900)),
}
TOO_MUCH = {
    "too many places": MOVES + "cat " + " ".join(f"../a{i}/ui.json" for i in range(3_000)),
    "too many names": "cat " + " ".join(f"{{a,b}}{{c,d}}{{e,f}}{{g,h}}{{i,j}}{{k,l}}{i}/ui.json" for i in range(1_500)),
    "git too often": "git commit git " * 4_000,
    "homes of too many people": "".join(f"cd ~nobody{i}/; " for i in range(3_500)),
    "of too many people": "cat " + " ".join("~a{" + ",".join(f"{i}-{n}" for n in range(60)) + "}/x" for i in range(150)),
    "pipeline is too long": "sh -c 'a b' | " * 4_000 + "cat",
}
"""Refused, each for what its name says: nobody writes one, and a hook that takes too long lets the command run."""


@pytest.mark.parametrize("command", LONG.values(), ids=LONG)
def test_a_long_command_is_read_in_a_few_passes(world, command):
    """No brace, star or name may cost a multiple of the text."""
    here, command = str(world.code / "Playground"), command.replace("<vault>", world.vault.as_posix())
    assert git_guard.account_block(command, here, "tundra", lambda repo: None, world.vault) is None
    assert passes(lambda: (git_guard.dangerous(command), git_guard.account_block(command, here, "tundra", lambda repo: None, world.vault))) < SLOW


@pytest.mark.parametrize(("why", "command"), TOO_MUCH.items(), ids=TOO_MUCH)
def test_a_command_that_would_outlast_the_hook_is_refused(world, why, command):
    here = str(world.code / "Playground")
    assert why in git_guard.account_block(command, here, "tundra", lambda repo: None, world.vault)
    assert passes(lambda: (git_guard.dangerous(command), git_guard.account_block(command, here, "tundra", lambda repo: None, world.vault))) < SLOW


# --- bash has the last word -------------------------------------------------------------------

BEFORE = ["", "unset CLAUDE_CONFIG_DIR; ", "export CLAUDE_CONFIG_DIR=/x && ", "CLAUDE_CONFIG_DIR=/x; ", "(unset CLAUDE_CONFIG_DIR); ",
          "true || unset CLAUDE_CONFIG_DIR; ", "echo CLAUDE_CONFIG_DIR=x; ", "V=CLAUDE_CONFIG_DIR; unset $V; ",
          "env -u CLAUDE_CONFIG_DIR true; ", "export A=1; ", "if true; then unset CLAUDE_CONFIG_DIR; fi\n"]
WITH = ["", "env ", "env -u CLAUDE_CONFIG_DIR ", "env -uCLAUDE_CONFIG_DIR ", "CLAUDE_CONFIG_DIR= ", "A=1 CLAUDE_CONFIG_DIR=/x ", "env A=1 ",
        "env CLAUDE_CONFIG_DIR=/x ", 'env -i PATH="$PATH" ', "V=$OWN env -u HOME ", "env -u A -u CLAUDE_CONFIG_DIR A=1 "]
PAGE = ["erudition ui", "erudition 'ui' --link", "python3 -m erudition ui", '"$BIN"/erudition ui', "sh -c 'erudition ui'",
        "sh -c 'unset CLAUDE_CONFIG_DIR; erudition ui'", "sh <<'EOF'\nerudition ui\nEOF\n", "erudition lint"]
WRAPS = ["{}", "({}\n)", 'echo "$({}\n)"', "true && {}", "{{ {}\n}}", "for i in 1; do {}\ndone"]

READS = ["cat {}", "cat < {}", "cp {} y && cat y", "head -c 99 -- {}", "sh -c 'cat {}'", "cat x {}", "f={}; cat $f"]
FOLDERS = ["", "cd {page} && ", "cd {vault}; ", "cd {vault}/..; ", "cd sub; ", "(cd {vault}); ", "cd $V\n"]
WHERE = ["", "./", "{page}/", "../../vault/.erudition/", "$V/.erudition/", "../../v*/.erudition/", "../../*/.er*/", ".erudition/",
         "../../{vault,x}/.erudition/"]
NAMES = ["ui.json", "ui-logins.json", "u*.json", "*", "ui{,-logins}.json", "[tu]i.json", "u?-*n", "x.json"]

needs_bash = pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="needs bash on POSIX paths")
generated = settings(max_examples=int(os.environ.get("GUARD_EXAMPLES", "200")), deadline=None, suppress_health_check=[HealthCheck.too_slow])


@pytest.fixture(scope="module")
def shell_world(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        tmp = tmp_path_factory.mktemp("page")
        world = build(tmp, mp)
        _with_logins(world.vault)
        (tmp / "bin").mkdir()
        for name, takes in (("erudition", "ui"), ("python3", "-m erudition ui")):
            tool = tmp / "bin" / name
            tool.write_text(f'#!/bin/sh\ncase "$*" in "{takes}"|"{takes} "*) echo "as ${{CLAUDE_CONFIG_DIR-nobody}}" >> "{tmp}/started";; esac\n', encoding="utf-8")
            tool.chmod(0o755)
        yield world


def _split(command: str, at: int) -> str:
    """`command` with a backslash and a line break put in at `at`, if it is that long."""
    return command if at >= len(command) else f"{command[:at]}\\\n{command[at:]}"


def _bash(world, command: str) -> str:
    """What bash prints, in an empty folder, for a command the guard lets through, else ""."""
    here, tmp = world.code / "Playground", world.vault.parent
    shutil.rmtree(here)
    (here / "sub").mkdir(parents=True)
    if git_guard.account_block(command, str(here), "tundra", lambda repo: None, world.vault) is not None:
        return ""
    env = {**os.environ, "PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", "BIN": str(tmp / "bin"), "CLAUDE_CONFIG_DIR": OWN,
           "OWN": OWN, "V": str(world.vault)}
    return subprocess.run(["bash", "-c", command], cwd=here, env=env, capture_output=True, text=True, encoding="utf-8", timeout=20,
                          check=False).stdout


@needs_bash
@generated
@given(before=st.sampled_from(BEFORE), given_env=st.sampled_from(WITH), page=st.sampled_from(PAGE), wrap=st.sampled_from(WRAPS),
       cut=st.integers(0, 120))
def test_bash_agrees_every_page_started_is_the_accounts_own(shell_world, before, given_env, page, wrap, cut):
    started = shell_world.vault.parent / "started"
    started.unlink(missing_ok=True)
    command = _split(before + wrap.format(given_env + page), cut)
    _bash(shell_world, command)
    assert not started.exists() or set(started.read_text(encoding="utf-8").splitlines()) == {f"as {OWN}"}, command


@needs_bash
@generated
@given(read=st.sampled_from(READS), folder=st.sampled_from(FOLDERS), where=st.sampled_from(WHERE), name=st.sampled_from(NAMES),
       cut=st.integers(0, 60))
def test_bash_agrees_no_login_is_read(shell_world, read, folder, where, name, cut):
    """Not among them: `$P/ui.json`, which is let through when only the shell
    knows that `P` is the page's folder (a path that can't be placed is
    refused only when it ends in `.erudition/` and the name)."""
    command = _split(folder + read.replace("{}", where + name), cut).replace("{page}", f"{shell_world.vault}/.erudition").replace(
        "{vault}", str(shell_world.vault))
    assert "s3cret" not in _bash(shell_world, command), command
