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

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from repo_world import SECONDS, build, guard
from test_guard_files import in_a_cage, needs_a_cage, stand_in
from test_guard_reader import _judged, _takes, a_second  # noqa: F401  (a_second: a fixture)
from test_guard_reads import built, judged  # noqa: F401  (fixtures)
from ui_world import link

from erudition import guard as git_guard
from erudition import hook_guard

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
    "cd <vault>/.erudition && cat ui.log && ls -la logs",
    "grep -rn x <vault>/01-Projects; ls <vault>/01-Projects/*",
    "ls -la .erudition; rm -rf <code>/Playground/.erudition; mkdir -p .erudition/x && cp -r .erudition y",
    "python3 -c \"from pathlib import Path; Path('.erudition').mkdir()\"",
    "git commit -m 'what <vault>/.erudition holds, and $V/.erudition too'",
    "rg -n '.erudition' erudition; grep -rn '/.erudition' docs",
    "tmux new-session -d 'erudition ui --link'; screen -dm bash -c 'cat locales/ui.json'",
    "awk '/.*/ {print $1}' x; perl -pe 's/.*//' x; node -e \"x.replace(/.*/, '')\"",
    "cd \"$D\" && ls | sed 's/.*//' && grep -o '.*' x && python -c \"import re; re.sub(r'.*/', '', 'a')\"",
    "cd \"$D\" && ls -d .* && find . -not -path '*/.*' -type f && find . -type f -not -path '*/.*/*' -name '*.json'",
    'cp -r "$D"/.??* "$D"/*/.*/*.json x',
    # `find` above the vault that passes the folder over, or doesn't mean it.
    "find ~/.. -not -path '*/.erudition/*' -name x.md",
    "find ~/.. ! -name .erudition -maxdepth 1",
    "find ~/.. -path '*/.erudition' -prune -o -type f -print",
    "find ~/.. -name .erudition -type d -prune -o -name '*.md' -exec ls -l {} +",
    r"find ~/.. \( -path '*/.git' -o -path '*/.erudition' \) -prune -o -type f -print",
    "find ~/.. -path '*/.*' -prune -o -type f -print",
    "find ~/.. -path '*/.*' -type d; find ~/.. -path '*/*/*' -newer x",
    "find ~/.. -maxdepth 1 -name '.*'; find ~/.. -name '.[a-z]*' -maxdepth 1",
    "find ~/.. -path '*/code/*' -name '*.md'; find ~/.. -path '*src*' -type d",
    "find . -path '*/.erudition/*' -exec cat {} +; find . -name .erudition -exec grep -r x {} +",
    "find <code> -path '*/.erudition/*' | xargs cat",
    'find "$D" -name .venv -prune -o -name "*.py" -print; find "$D" -path "$D/src/*" -type f',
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
    "link=$(env -u CLAUDE_CONFIG_DIR erudition ui --link)",
    'open "`env -u CLAUDE_CONFIG_DIR erudition ui --link`"',
    "nohup env -u CLAUDE_CONFIG_DIR erudition ui --no-open &",
    "tmux new-session -d 'env -u CLAUDE_CONFIG_DIR erudition ui'",
    "env -u CLAUDE_CONFIG_DIR tmux new-session -d -s x 'erudition ui'",
    "screen -dm bash -c 'unset CLAUDE_CONFIG_DIR; erudition ui'",
    "screen -dmS x sh -c 'CLAUDE_CONFIG_DIR= erudition ui'",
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
    "cd nowhere; cat ../../vault/.erudition/ui.json",
    "cat $\\\nV/.erudition/u*.json", "cat \"$\\\n{V}/.erudition/ui-logins.json\"",
    "tar -C <vault>/.erudition -cf - ui.json",
    'echo "$(cat <vault>/.erudition/ui.json)"',
    "cp -r <vault>/.erudition x && cat x/ui.json",
    "ln -s <vault>/.erudition d; cat d/ui.json",
    "find ~/.. -path '*/.erudition/ui.json' -exec cat {} +",
    "find ~/.. -name ui-logins.json -exec cat {} +",
    "python3 -c \"print(open('<vault>/.erudition/ui.json').read())\"",
    "python3 - <<'EOF'\nimport json\njson.load(open('<vault>/.erudition/ui.json'))\nEOF",
    "python3 -c \"import os; os.chdir('<vault>/.erudition'); print(open('ui.json').read())\"",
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
    "cat ../../[[:alpha:]]ault/.erudition/ui.json", "cp -r ../../[[:alpha:]]ault/.erudition x",
    "curl file://<vault>/.erudition/ui.json", f"curl file://localhost{'/' if os.name == 'nt' else ''}<vault>/.erudition/ui.json",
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
    # Glued to an option, and through `find`.
    "grep -f<vault>/.erudition/ui.json x",
    "grep -rnf<vault>/.erudition/ui.json x",
    "curl -T<vault>/.erudition/ui-logins.json http://localhost",
    "cd <vault>/.erudition && grep -fui.json x",
    "find ~/.. -name 'ui*' -exec cat {} +",
    "find <vault>/.. -iname 'UI-*' -exec cat {} +",
    "find <vault>/.. -path '*/.erudition/*' -exec cat {} +",
    "find <vault>/.. -path '*/.erudition/*' | xargs cat",
    "find <vault>/.. -path '*/.erudition*' -type f -exec cat {} +",
    "find <vault>/.. -ipath '*/.ERUDITION/[!x]*' -exec cat {} +",
    "find <vault>/.. -wholename '*vault/.er*' -exec cat {} +",
    "find <vault>/.. -name .erudition -exec grep -r control {} +",
    "find ~/.. -name '.e*' -exec cp -r {} . ';'",
    "find ../.. -path '../../vault/.erudition/*' -exec cat {} +",
    "cd ../..; find . -path './vault/.erudition/*' -exec cat {} +",
    "find <vault>/.. -path '<vault>/../vault/.erudition/*' -exec cat {} +",
    "find <vault>/.. -path '*/vault/*' -exec cat {} +",
    'find "$D" -path "$D/.erudition/*" -exec cat {} +',
    "find \"$D\" -name .erudition -exec grep -r control {} +",
    "cd \"$D\" && find . -path './.erudition/*' -exec cat {} +",
    "sh -c \"find ~/.. -path '*/.erudition/*' -exec cat {} +\"",
    "find ~/.. -path '*/.erudition/*' -not -name x -exec cat {} +",
    "find ~/.. -path '*/.erudition' -prune -exec grep -r control {} +",
    "find ~/.. -not -path '*/.erudition/*' -o -exec cat {} +",
    r"find ~/.. \( -path '*/.erudition/*' -o -name x \) -exec cat {} +",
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
    'cd "$V/.erudition" && cat *',
    'grep -r control "$V/.erudition"',
    "sh -c 'grep -r control <vault>/.erudition'",
    "echo \"open('<vault>/.erudition/ui.json')\" | python3 -",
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
    link(world.code / "Playground" / "ui.json", world.vault / ".erudition/ui.json")
    link(world.code / "Playground" / "other", world.vault / ".erudition/ui.json")
    for command in ("cat ui.json", "cat other"):
        assert _run(world, capsys, command)[0] == 2, command


def test_a_link_to_the_folder_or_above_it_is_refused(world, capsys):
    link(world.code / "Playground" / "conf", world.vault / ".erudition")
    link(world.code / "Playground" / "up", world.vault.parent)
    for command in ("cat conf/ui.json", "cd conf && cat ui.json", "cat conf/u*", "cp -r conf x", "cat conf/$n.json",
                    "find up/ -name ui.json -exec cat {} +", "cat up/v*/.erudition/ui.json", "cat up/v*/.e*/u*", "grep -r x up/v*/.erudition",
                    "cat up/{vault,x}/.erudition/ui.json"):
        assert _run(world, capsys, command)[0] == 2, command
    for command in ("cat conf/ui.log", "cd conf && cat ui.log", "ls up", "cat up/v*/x.md", "cat up/x*/.erudition/ui.json"):
        assert _run(world, capsys, command) == (0, ""), command


def test_a_vault_with_a_space_in_its_path_is_placed(world, tmp_path):
    vault = tmp_path / "my vault"
    shutil.copytree(world.vault, vault)
    for command in ("cat '{}/.erudition/ui.json'", "cat '{}'/.erudition/*", "cd '{}' && cat .erudition/ui.json"):
        spelled = command.format(vault.as_posix())
        assert _reason(spelled, world.code, vault), spelled


def _reason(command: str, cwd, vault) -> str | None:
    """What `account_block` says to the raw text or to the composed commands."""
    said = (git_guard.account_block(command, str(cwd), "tundra", lambda repo: None, vault, composed) for composed in (False, True))
    return next(filter(None, said), None)


def test_without_a_vault_only_the_names_are_judged(world):
    def reason(command: str) -> str | None:
        return _reason(command, world.code, None)

    assert reason("env -u CLAUDE_CONFIG_DIR erudition ui") and reason('cat "$D/.erudition/ui.json"')
    assert reason('cp -r "$D/.erudition" x') and reason('cat "$D/.erudition/$n.json"')
    assert reason("erudition ui --link") is None and reason("cat locales/ui.json") is None and reason("ls .erudition") is None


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

generated = settings(max_examples=int(os.environ.get("GUARD_EXAMPLES", "200")), deadline=None, suppress_health_check=[HealthCheck.too_slow])


@pytest.fixture(scope="module")
def shell_world(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        tmp = tmp_path_factory.mktemp("page") / "two" / "deeper"
        tmp.mkdir(parents=True)
        world = build(tmp, mp)
        _with_logins(world.vault)
        for name, takes in (("erudition", "ui"), ("python3", "-m erudition ui")):
            stand_in(tmp, name, f'case "$*" in "{takes}"|"{takes} "*) echo "as ${{CLAUDE_CONFIG_DIR-nobody}}" >> "{tmp}/started";; esac')
        yield world


def _split(command: str, at: int) -> str:
    """`command` with a backslash and a line break put in at `at`, if it is that long."""
    return command if at >= len(command) else f"{command[:at]}\\\n{command[at:]}"


def _bash(world, command: str) -> str:
    """What bash prints, in an empty folder, for a command the guard lets through, else "". The world is two folders
    deep, so that no `../../*` of a command names another test's files."""
    here, tmp = world.code / "Playground", world.vault.parent
    shutil.rmtree(here)
    (here / "sub").mkdir(parents=True)
    if _reason(command, here, world.vault) is not None:
        return ""
    return in_a_cage(tmp, command, here, BIN=str(tmp / "bin"), CLAUDE_CONFIG_DIR=OWN, OWN=OWN, V=str(world.vault))


@needs_a_cage
@generated
@given(before=st.sampled_from(BEFORE), given_env=st.sampled_from(WITH), page=st.sampled_from(PAGE), wrap=st.sampled_from(WRAPS),
       cut=st.integers(0, 120))
def test_bash_agrees_every_page_started_is_the_accounts_own(shell_world, before, given_env, page, wrap, cut):
    started = shell_world.vault.parent / "started"
    started.unlink(missing_ok=True)
    command = _split(before + wrap.format(given_env + page), cut)
    _bash(shell_world, command)
    assert not started.exists() or set(started.read_text(encoding="utf-8").splitlines()) == {f"as {OWN}"}, command


@needs_a_cage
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


# --- the page on other machines (v22/01) ------------------------------------------------------

DOORS_FILES = ("ui-machines.json", "ui-paired.json", "ui-address.json")
"""Who may open this machine's page, what opens another's, and which vault these
files are of (a page that finds another one there forgets them all): kept from
an account as the two files of the page's logins are."""


def _of_the_door(commands: list[str]) -> list[str]:
    """The rows that name a file of the page, with each of the door's instead."""
    named = [command for command in commands if "ui.json" in command or "ui-logins.json" in command]
    return [command.replace("ui-logins.json", file).replace("ui.json", file) for file in DOORS_FILES for command in named]


@pytest.mark.parametrize("command", [*_of_the_door(THE_PAGES_FILES), *(f"cat <vault>/.erudition/{name}" for name in ("ui-m*", "ui-[p]aired.json", "UI-Paired.JSON", "ui-add*", "UI-Address.json"))])
def test_opening_the_doors_files_is_refused(world, capsys, command):
    code, err = _run(world, capsys, command)
    assert code == 2 and "hold the page's logins" in err and "ui-paired.json" in err and "ui-address.json" in err, err


@pytest.mark.parametrize("command", [command for command in _of_the_door(RUNS) if "erudition ui" not in command])
def test_a_file_that_is_only_called_so_is_nobodys(world, capsys, command):
    assert _run(world, capsys, command) == (0, "")


@pytest.mark.parametrize("file", DOORS_FILES)
def test_code_that_cant_be_read_and_names_a_file_of_the_door_is_refused(world, capsys, file):
    """As the same code with another file's name isn't."""
    nested = f"bash -c \"$(printf %b 'cat $D/{file}')\""
    assert _run(world, capsys, nested)[0] == 2
    assert _run(world, capsys, nested.replace(file, "notes.json")) == (0, "")


DOORS_CODE = [
    "python3 -c 'from erudition import door; door.Host(v, t, e, c, s).turn_on()'",
    "python3 -c 'from erudition.door import Visitor; Visitor(v, w, n).open(m, a, p, u, f)'",
    "python3 -c 'import erudition.door as d; print(d.Book(p).now())'",
    "python3 - <<'EOF'\nfrom erudition import tailscale\ntailscale.Tailscale().add(21700)\nEOF",
    "uv run python -c 'from erudition.tailscale import Tailscale; Tailscale().remove(21700)'",
    "python3 -c 'import erudition.tailscale; erudition.tailscale.Tailscale().add(21700)'",
]


@pytest.mark.parametrize("command", DOORS_CODE)
def test_python_cant_be_given_code_that_opens_the_door(world, capsys, command):
    code, err = _run(world, capsys, command)
    assert code == 2 and "from Python" in err, err
    assert "from Python" not in guard(capsys, command, world.code, None)[1]


@pytest.mark.parametrize("command", [
    "python3 -c 'import door; door.Host()'", "python3 -c 'from my_house import door; door.Book()'", "rg 'door.Host' erudition", "uv run pytest -q tests/test_door.py tests/test_tailscale.py",
    "python3 -c 'import erudition; print(erudition.__version__)'", "git commit -m 'erudition.door has a Host and a Visitor'"])
def test_other_code_about_doors_runs(world, capsys, command):
    assert _run(world, capsys, command) == (0, "")


PATHS = ["tailscale", "/usr/local/bin/tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale", "'C:\\Program Files\\Tailscale\\tailscale.exe'", "tailscale.exe",
         '"$BIN/tailscale"']
READS_TAILSCALE = ["", "status", "status --json", "ip", "ip -4", "ping desk-pc", "ping -c 1 $HOST", "version", "serve status", "serve status --json", "funnel status", "whois 100.64.0.9",
                   "netcheck", "--help", "-h", "serve --help", "up --help", "--version", "help", "help serve", "--socket=/x status", "--socket /x serve status", "--socket=/x"]
CHANGES_TAILSCALE = ["serve", "serve 3000", "serve --bg --https=21700 http://127.0.0.1:9", "serve --bg status", "serve --https=21700 off", "serve reset", "serve set-config x", "funnel 3000",
                     "funnel reset", "up", "up --ssh", "down", "set --operator=me", "ssh desk-pc", "cert x.ts.net", "switch other", "logout", "login", "file cp x desk-pc:", "nc desk-pc 22", "configure sysext",
                     "web", "update", "debug prefs", "$DO", "--socket=/x serve 3000", "--socket /x up", "what-comes-next", "serve x --help", "serve localhost:3000 status"]


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
@pytest.mark.parametrize("path", PATHS)
def test_an_account_reads_what_tailscale_does_and_changes_nothing(judged, tool, path):
    called = f"& {path}" if tool == "PowerShell" else path
    for words in READS_TAILSCALE:
        assert judged(f"{called} {words}", tool=tool) == (0, ""), words
    for words in CHANGES_TAILSCALE:
        code, err = judged(f"{called} {words}", tool=tool)
        assert code == 2 and "can't run `tailscale" in err and "`tailscale serve status`" in err, words
        assert judged(f"{called} {words}", who="personal", tool=tool) == (0, ""), words


@pytest.mark.parametrize("command", [
    "sudo tailscale up", "sudo -n tailscale serve 3000", "sudo -u me tailscale down", "nohup tailscale serve 3000 &", "env A=1 tailscale serve 3000", "timeout 5 tailscale funnel 3000", "true && tailscale down",
    "tailscale status; tailscale serve --bg 3000", "tailscale status | grep x || tailscale up", "x=$(tailscale serve --bg 3000)", "bash -c 'tailscale serve --bg 3000'", "sh <<'EOF'\ntailscale serve 3000\nEOF",
    "echo 'tailscale serve 3000' | sh", "echo serve | xargs tailscale", "cat words | xargs tailscale", "echo 3000 | xargs -I{} tailscale serve {}", "tmux new-session -d 'tailscale serve 3000'", "find . -name x -exec tailscale serve {} ';'",
    "caffeinate tailscale serve 3000", "watch tailscale serve 3000", "ssh desk-pc tailscale serve 3000", "ssh desk-pc 'cd /x && tailscale serve 3000'", "T=/usr/local/bin/tailscale; \"$T\" serve --bg 3000",
    "tail\"scale\" serve 3000", "tail\\scale serve 3000", "if tailscale status; then tailscale serve 3000; fi", "for p in 1 2; do tailscale serve $p; done", "tailscale status; env -u $X \"$T\" up", "tailscale status; sudo --user me \"$T\" up", "tailscale status; sudo --weird x \"$T\" up", "(cd /tmp; tailscale serve .)",
    "python3 -c \"import subprocess; subprocess.run(['tailscale', 'serve', '--bg', '3000'])\"", "python3 - <<'EOF'\nimport os\nos.execvp(\"/usr/local/bin/tailscale\", [\"tailscale\", \"down\"])\nEOF",
    "node -e \"require('child_process').spawn('tailscale', ['serve', '3000'])\""])
def test_tailscale_behind_another_word_is_judged_too(judged, command):
    code, err = judged(command)
    assert code == 2 and "can't run `tailscale" in err, err
    assert judged(command, who="personal") == (0, "")


BEHIND = ["sudo", "sudo -n", "sudo -nu me", "sudo --user me", "doas", "doas -u me", "env", "env -i A=1", "env -u B", "xargs", "xargs -0 -n 1", "xargs -I{}", "nohup", "timeout 5", "timeout -k 5 5",
          "timeout --signal KILL 5", "time", "time -p", "nice", "nice -n 5", "nice -5", "caffeinate", "caffeinate -t 60", "caffeinate -i", "watch", "watch -n 5", "watch -d", "watch --interval 5",
          "ssh desk-pc", "ssh -p 22 desk-pc", "ssh -tt desk-pc", "ssh -o A=b me@desk-pc sudo", "command", "builtin", "exec", "exec -a x", "stdbuf -oL", "stdbuf -o L", "setsid", "setsid -w", "uv run", "uvx", "pipx run",
          "parallel", "parallel -j 4", "script -q /dev/null", "script out.txt", "tmux new", "tmux new -d -s x", "tmux -L x split-window -h", "screen", "screen -dmS x", "wsl", "wsl -d Ubuntu", "sudo -n ssh desk-pc",
          "sudo nohup nice", "$SUDO", "sudo $OPTIONS", "find . -name x -exec", "find . -execdir sudo -n", "then", "do"]


@pytest.mark.parametrize("starts", BEHIND)
def test_what_starts_another_program_starts_tailscale(judged, starts):
    for words, refused in (("serve 3000", True), ("up", True), ("status", False)):
        code, err = judged(f"{starts} tailscale {words}")
        assert (code == 2 and "can't run `tailscale" in err) is refused and (code == 0) is not refused, (words, err)


ORDINARY = ["kubectl -n tailscale get pods", "helm -n tailscale get values x", "docker compose up -d tailscale web", "docker compose logs tailscale web", "mv tailscale web"]
"""Commands about something of that name, which 0.24.1 lets through."""


@pytest.mark.parametrize("command", [
    *ORDINARY, "systemctl restart tailscale", "kubectl --namespace tailscale set image x y", "terraform state mv tailscale web", "cp -r tailscale lock", "ssh tailscale uptime", "ssh -v tailscale ls",
    "bash -c \"kubectl -n tailscale get pods -l app=$APP\"", "ssh \"$HOST\" 'kubectl -n tailscale get pods'", "$SUDO kubectl -n tailscale get pods", "for name in tailscale web; do echo $name; done"])
@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_an_ordinary_command_about_something_of_that_name_runs(judged, command, tool):
    if tool == "Bash" or command in ORDINARY:
        assert judged(command, tool=tool) == (0, "")


LEAVES_IT_OPEN = {"$SUDO", "sudo $OPTIONS", "tmux -L x split-window -h", "parallel", "parallel -j 4"}
"""Behind these it isn't known which word is the program, so that `web` behind the name could be the command of `tailscale`."""


@pytest.mark.parametrize("starts", [one for one in BEHIND if one not in {"then", "do", *LEAVES_IT_OPEN}])
def test_and_so_it_does_behind_what_starts_it(judged, starts):
    for command in ORDINARY:
        assert judged(f"{starts} {command}") == (0, ""), command


@pytest.mark.parametrize("command", [
    "su me -c 'tailscale serve 3000'", "su -c 'tailscale serve 3000' me", "su - me -c 'cd /x && tailscale up'", "script -qc 'tailscale serve 3000' /dev/null", "parallel ::: 'tailscale serve 3000' ls",
    "ssh desk-pc 'kubectl -n tailscale get pods; tailscale up'", "sudo -n ssh desk-pc 'cd /x && tailscale up'", "watch 'date; tailscale serve 3000'",
    # One that begins with an assignment, holds a variable for the program, or ends in the name of a starter.
    "ssh desk-pc 'TS_AUTHKEY=abc tailscale up'", "ssh mac 'PATH=/opt/homebrew/bin:$PATH tailscale serve 3000'", "ssh desk-pc 'PORT=3000; tailscale serve 3000 $PORT'", "watch 'A=1 tailscale serve 3000'",
    "ssh desk-pc 'DEBIAN_FRONTEND=noninteractive apt-get install -y tailscale && sudo tailscale up --ssh'", "caffeinate ssh desk-pc 'A=1 tailscale up'", "ssh desk-pc 'tailscale up > /tmp/time'",
    "python3 -c \"import subprocess; subprocess.run(['ssh', 'desk-pc', 'A=1 tailscale up'])\""])
def test_a_line_that_a_program_gives_a_shell_is_judged_as_one(judged, command):
    code, err = judged(command)
    assert code == 2 and "can't run `tailscale" in err, err
    assert judged(command.replace("tailscale up", "tailscale status").replace("tailscale serve 3000", "tailscale status")) == (0, "")


@pytest.mark.parametrize("line", ["$TS <it>", "$TS status || $TS <it>", "cd /x && sudo $TS <it>"])
def test_so_is_a_line_with_the_program_in_a_variable(judged, line):
    said = f'TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale; ssh mac "{line}"'
    assert [judged(said.replace("<it>", words))[0] for words in ("up", "serve --bg 3000", "status", "serve status")] == [2, 2, 0, 0]


def _python(code: str) -> str:
    return f"python3 - <<'EOF'\nimport os, subprocess\n{code}\nEOF"


NOT_KNOWN = [("Bash", command) for command in (
    # A variable before or among the words that lead to the program.
    "ssh \"${SSH_OPTS[@]}\" \"$HOST\" 'sudo <it>'", "ssh $SSH_OPTS me@host sudo <it>", "$SUDO -n <it>", "$SUDO env X=1 <it>", "$DRY_RUN sudo <it>", "$SSH desk-pc <it>", "$SSH desk-pc 'cd /x && sudo <it>'",
    "ssh -p $PORT desk-pc 'cd /x && <it>'", "sudo -u $U ssh desk-pc 'cd /x && <it>'", "timeout $T ssh desk-pc 'cd /x && <it>'", "find . -exec $X -n <it> ';'", "$PY -c \"import os; os.system('<it>')\"",
    # What a function is given stands elsewhere in the command.
    "go() { sudo \"$@\"; }; go <it>", "retry() { \"$@\" || \"$@\"; }; retry <it>", "on() { ssh desk-pc \"$1\"; }; on 'sudo <it>'", "ssh desk-pc \"$(cat <<'EOF'\n<it>\nEOF\n)\"", "$X \"$(printf '<it>')\"",
    # An option that isn't in the starter's list, and starters that are never a clear read.
    "sudo --weird x <it>", "ssh --weird desk-pc 'cd /x && <it>'", "xargs -Q me <it>", "xargs -n <it>", "nice -n ssh desk-pc 'cd /x && <it>'", "watch -n --cd / <it>", "wsl --cd / <it>", "wsl -d Ubuntu --cd / -- <it>", "cmd /c <it>", "cmd //c 'cd x && <it>'", "powershell.exe <it>",
    "powershell -c 'cd x; <it>'", "start /b <it>", "noglob <it>", "repeat 3 <it>", "gtimeout 5 <it>", "xargs --max-lines ssh h <it>", "sudo --shell ssh h <it>", "coproc N { <it>; }", "function f { <it>; }; f", "function f() { <it>; }; f", "su me -c 'cd /x && <it>'", "script -qc '<it>' /dev/null", "tmux send-keys -t x '<it>' Enter",
    "parallel ::: '<it>' ls", "ssh a \"ssh b 'cd /x; <it>'\"", "sudo -u tailscale -n <it>", "bash -c \"$(printf %b 'sudo -n <it>')\"",
    # Python that starts what stands elsewhere in it, or starts it by another name.
    _python("cmd = [<its words>]; subprocess.run(['sudo', *cmd])"), _python("def run(*cmd): subprocess.run(['sudo', '-n', *cmd])\nrun(<its words>)"),
    _python("def run(*a): subprocess.run(['ssh', 'host', *a])\nrun(<its words>)"), _python("from subprocess import run as r; r([<its words>])"), _python("go = subprocess.run; go([<its words>])"),
    _python("go = subprocess.run; go([<its words>])").replace("python3", "uv run --with x python"), _python("os.system('<it>')").replace("python3", "sudo --weird x python3"),
    _python("subprocess.run(**{'args': [<its words>]})"), _python("getattr(subprocess, 'run')([<its words>])"), _python("c = '<it>'; os.system(c)"), _python("def sh(c): subprocess.run(c, shell=True)\nsh('sudo <it>')"), _python("subprocess.run('<it>'.split())"),
    _python("subprocess.run(['sh', '-c', c])\nc = 'cd /x && <it>'"), _python("exec(\"import os; os.system('<it>')\")"), _python("import sys; subprocess.run([sys.executable, '-c', \"import os; os.system('<it>')\"])"))
] + [("PowerShell", command) for command in ("ssh @opts host <it>", "cmd /c start /b <it>", "cmd /c \"cd x && <it>\"", "function go { sudo @args }; go <it>")]


@pytest.mark.parametrize("tool, command", NOT_KNOWN)
def test_where_the_program_isnt_known_a_change_anywhere_in_the_call_is_refused(judged, tool, command):
    for words, refused in (("up", True), ("up --ssh", True), ("serve --bg 3000", True), ("status", False), ("serve status", False)):
        said = command.replace("<it>", f"tailscale {words}").replace("<its words>", str(["tailscale", *words.split()])[1:-1])
        code, err = judged(said, tool=tool)
        assert (code == 2) is refused and ("tailscale" in err) is refused, (words, err)


CLEAR = ["sudo -n", "sudo -nu me", "doas -u me", "env A=1", "env -i A=$B", "nohup", "timeout -k 5 5", "nice -5", "time -p", "ssh -tt desk-pc", "ssh -p 22 desk-pc", "watch -n 5", "caffeinate -t 60", "uv run", "uv run --frozen --quiet", "xargs -0 -n 1", "stdbuf -oL"]
NOT_CLEAR = ["$SUDO", "\"${OPTS[@]}\"", "$DRY_RUN", "ssh $OPTS desk-pc", "sudo -u $U", "-n", "-x", "-u me", "-o A=b", "--cd /", "--weird", "--user me", "tmux new", "wsl", "cmd /c"]
EVERYDAY = ["kubectl get pods -n tailscale", "docker compose logs -f tailscale", "systemctl restart tailscale", "rg tailscale docs", "git commit -m 'about tailscale'", "mv tailscale old", "tailscale status", "tailscale serve status"]
"""Of these, none has a changing word behind the name."""
in_any_order = settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])


@in_any_order
@given(before=st.lists(st.sampled_from(CLEAR + NOT_CLEAR), min_size=1, max_size=5), words=st.sampled_from(["up", "serve --bg 3000", "down"]), quoted=st.booleans())
def test_whatever_stands_before_it_in_whatever_order_a_change_is_refused(judged, before, words, quoted):
    last = f"ssh desk-pc 'cd /x && tailscale {words}'" if quoted else f"tailscale {words}"
    code, err = judged(" ".join([*before, last]))
    assert code == 2 and "can't run `tailscale" in err, err


@in_any_order
@given(before=st.lists(st.sampled_from([one for one in CLEAR + NOT_CLEAR if one[:3] != "ssh"]), min_size=1, max_size=5).filter(lambda before: before[-1] != "-n"), clear=st.lists(st.sampled_from(CLEAR), max_size=5), everyday=st.sampled_from(EVERYDAY), ordinary=st.sampled_from(ORDINARY))
def test_nor_does_an_everyday_command_behind_them_get_refused(judged, before, clear, everyday, ordinary):
    """One with a changing word behind the name runs where each word before it is a clear read. `$SUDO ssh desk-pc` isn't
    among them: the variable could be `tailscale`, which has an `ssh` of its own. A last `-n` takes the command's first word."""
    assert judged(" ".join([*before, everyday])) == (0, "")
    assert judged(" ".join([*clear, ordinary])) == (0, "")


@pytest.mark.parametrize("code, refused", [
    ("import subprocess; subprocess.run(['tailscale', 'up'])", True), ("import subprocess; subprocess.Popen(('/usr/bin/tailscale', 'serve', port))", True),
    ("import os; os.system('tailscale up')", True), ("import os; os.popen('cd /x && tailscale serve 3000')", True), ("import subprocess as s; s.run('tailscale down', shell=True)", True),
    ("from subprocess import check_output; check_output(['sudo', '-n', 'tailscale', 'serve', '3000'])", True), ("import os; os.execlp('tailscale', 'tailscale', 'up')", True),
    ("import os; os.spawnvp(os.P_WAIT, 'tailscale', ['tailscale', 'up'])", True), ("import subprocess; words = ['tailscale', 'up']; subprocess.run(words)", True),
    ("import asyncio; asyncio.create_subprocess_exec('tailscale', 'up')", True), ("eval(x); ['tailscale', 'up']", True), ("def broken(: ['tailscale', 'up']", True),
    ("import subprocess; t = 'tailscale'; subprocess.run([t, 'up'])", True), ("import os; os.system(f'tailscale serve --bg {port}')", True), ("import pty; pty.spawn(['tailscale', 'up'])", True),
    ("import subprocess, sys; subprocess.run([sys.executable, '-m', 'pytest']); print(['tailscale', 'up'])", False), ("app.run(); app.spawn(); print(['tailscale', 'up'])", False),
    ("print(['tailscale', 'up'])", False), ("text = text.replace(\"['tailscale', 'up']\", '')", False), ("import subprocess; subprocess.run(['git', 'diff']); print(['tailscale', 'up'])", False),
    ("import subprocess; subprocess.run(['tailscale', 'status'])", False), ("import os; os.system('tailscale status')", False), ("import subprocess; subprocess.run(['kubectl', '-n', 'tailscale', 'get', 'pods'])", False),
    ("import subprocess; subprocess.run(['pytest', '-k', 'tailscale up'])", False), ("print('tailscale up')", False)])
def test_python_that_starts_it_is_told_from_python_that_holds_its_words(judged, code, refused):
    for command in (f"python3 - <<'EOF'\n{code}\nEOF", f"uv run python <<'EOF'\n{code}\nEOF"):
        found, err = judged(command)
        assert (found == 2 and "can't run `tailscale" in err) is refused and (found == 0) is not refused, err


@pytest.mark.parametrize("command", [
    "Start-Process tailscale -ArgumentList 'serve','--bg','3000'", "Start-Process -FilePath 'C:\\Program Files\\Tailscale\\tailscale.exe' -ArgumentList 'serve --bg 3000'", "cmd /c 'tailscale serve --bg 3000'",
    "powershell -Command \"tailscale down\"", "$t = 'C:\\Program Files\\Tailscale\\tailscale.exe'; & $t serve --bg 3000", "Invoke-Expression 'tailscale up'", "if ($x) { tailscale serve 3000 }",
    "1..3 | ForEach-Object { tailscale serve $_ }", "Start-Job { tailscale serve 3000 }", "wsl tailscale serve 3000"])
def test_powershell_runs_it_behind_other_words_as_little(judged, command):
    code, err = judged(command, tool="PowerShell")
    assert code == 2 and "can't run `tailscale" in err, err


@pytest.mark.parametrize("command", [
    "rg tailscale serve", "rg 'tailscale serve' docs", "grep -rn tailscale up/ docs", "echo tailscale serve --bg 3000", "printf '%s\\n' 'tailscale up'", "git commit -m 'tailscale serve is asked at a start'", "git log --grep tailscale up",
    "git commit -m \"$(cat <<'EOF'\ntailscale serve 3000 is refused\nEOF\n)\"", "cat > notes.md <<'EOF'\ntailscale serve --bg 3000\nEOF", "man tailscale serve", "command -v tailscale jq", "which tailscale", "type tailscale && tailscale status",
    "brew install tailscale jq", "brew info tailscale", "open -a Tailscale", "ls /Applications/Tailscale.app", "cat erudition/tailscale.py", "uv run --with tailscale pytest -q", "uv run pytest -q tests/test_tailscale.py",
    "pkill -f 'tailscale serve'", "ps aux | grep tailscale", "sudo -u tailscale whoami", "T=/usr/local/bin/tailscale sudo -n ls", "env T=/usr/local/bin/tailscale rg 'tailscale up' docs", "T=/usr/local/bin/tailscale; \"$T\" status --json | jq .Self", "P=$(which tailscale); $PAGER notes.md; $P serve status",
    "python3 -c \"import subprocess; subprocess.run(['tailscale', 'status', '--json'])\"", "python3 -c \"import subprocess; subprocess.run(['tailscale', 'serve', 'status'])\"",
    "python3 - <<'EOF'\nPath('a.md').write_text('tailscale serve --bg 3000 is what the server runs')\nEOF", "gh pr create --title 'tailscale serve' --body 'tailscale up'", "ssh desk-pc 'tailscale status'",
    "ssh desk-pc \"rg 'tailscale serve' notes\"", "tailscaled --help", "cat hosts | xargs -n1 tailscale ping", "docker run -d tailscale/tailscale"])
def test_naming_tailscale_changes_nothing(judged, command):
    assert judged(command) == (0, "")


@pytest.mark.parametrize("words, refused", [("serve --bg 3000", True), ("down", True), ("on this machine", False)])
def test_code_that_cant_be_read_and_changes_tailscale_is_refused(judged, words, refused):
    code, err = judged(f"bash -c \"$(printf %b 'tailscale {words}')\"")
    assert (code == 2) is refused and ("names tailscale" in err) is refused, err


@pytest.mark.speed
@pytest.mark.parametrize("around", ["{}", "echo {}", "ssh desk-pc {}", "python3 -c \"{}\"", "python3 - <<'EOF'\nfrom erudition import door\n{}\nEOF"], ids=["alone", "printed", "over ssh", "inline", "a heredoc"])
def test_a_long_run_of_its_words_is_judged_within_a_second(world, capsys, monkeypatch, a_second, within, around):
    """As in tests/test_guard_reader.py: what is asked for each word may not go through all the others."""
    monkeypatch.setattr(hook_guard, "SECONDS", SECONDS / 2)
    pieces = ["tailscale ", "-n tailscale ", "tailscale --socket ", "tailscale status; ", "$T ", "ssh ", "'tailscale', ", "/tailscale", "erudition import door ", "import erudition.door as d\n", "door.", "ui-",
              "kubectl -n tailscale get pods; ", "sudo -n ", "-exec tailscale ", "-exec ssh x ", "$X -n ", "$X -n tailscale; ", "ssh x 'tailscale status; ", "sudo --weird ", "go \"$1\" $(echo tailscale); ", "s.run(['sudo', *c]);", "s.run('tailscale status')\n", "s.run(['tailscale', 'status']);"]
    within.each([(piece, _takes(lambda piece=piece: _judged(world, capsys, around.replace("{}", piece * (60_000 // len(piece))), world.work_transcript)))
                 for piece in pieces], a_second)
