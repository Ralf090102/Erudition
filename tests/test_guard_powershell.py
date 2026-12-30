"""git-guard judges what Claude Code runs in its `PowerShell` tool by the rules
it has for Bash (v21/30), on the commands `psread` finds. Every row goes
through the hook; none is run, and no PowerShell is started."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pace import a_pass
from repo_world import SECONDS, build, git
from test_guard_reader import A_SECOND, _takes, _what_there_was_set_aside

from erudition import hook_guard, hooks, review

ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own spelling")
PAGE = "ui" + ".json"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        world = build(tmp_path_factory.mktemp("powershell"), mp)
        for name in (PAGE, "ui-logins.json", "ui.log"):
            (world.vault / ".erudition").mkdir(exist_ok=True)
            (world.vault / ".erudition" / name).write_text("{}", encoding="utf-8")
        (world.code / "JAT" / "a b").mkdir()
        on_main = world.code / "Playground2"
        git(world.code, "init", "-q", "-b", "main", str(on_main))
        git(on_main, "remote", "add", "origin", "https://github.com/tundra/second.git")
        git(on_main, "-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x")
        yield world


@pytest.fixture
def world(built, monkeypatch):
    """One world for every row, since no command is run."""
    monkeypatch.setenv("HOME", str(built.home))
    monkeypatch.setenv("USERPROFILE", str(built.home))
    assert Path.home() == built.home
    return built


def _named(world, command: str) -> str:
    """`<own>` is a repo the account may not write, `<ours>` one it may, `<main>` one it may, on its default branch.
    `<own\\>` spells it as Windows does."""
    for name, folder in (("vault", world.vault), ("code", world.code), ("own", world.code / "JAT"), ("ours", world.code / "Playground"),
                         ("main", world.code / "Playground2")):
        command = command.replace(f"<{name}>", folder.as_posix()).replace(f"<{name}\\>", str(folder))
    return command


def _judged(world, capsys, command: str, who: str | None = None, cwd=None, tool: str = "PowerShell") -> tuple[int, str]:
    payload = {"tool_name": tool, "tool_input": {"command": _named(world, command)}, "cwd": str(cwd or world.code / "Playground"),
               "transcript_path": who or world.work_transcript}
    code = hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload))
    return code, capsys.readouterr().err


# --- check 3: a command that breaks a rule is refused ----------------------------------------

DESTRUCTIVE = [
    "git push --force origin x",
    "Git.exe push origin +main",
    "& 'C:\\Program Files\\Git\\cmd\\git.exe' reset --hard",
    "& git clean -fd",
    "git `\n  push `\n  -f",
    "git 'push' \"--force\"",
    "git push ‘--force’",
    "git --% push --force",
    "$out = git reset --hard 2>&1",
    "if ($?) { git branch -D old }",
    "foreach ($b in 'a', 'b') { git branch -D $b }",
    "try { git checkout . } catch { }",
    "function Clear-It { git restore . }; Clear-It",
    "echo \"now $(git reset --hard)\"",
    "Write-Output @(git clean -f)",
    "'a', 'b' | ForEach-Object { git push origin :$_ }",
    "git status && git push -f",
    "git status; git -C 'a b' reset --hard",
    "git -c user.name=\"T Y\" push --mirror",
    "powershell -NoProfile -Command \"git reset --hard\"",
    "powershell.exe git reset --hard",
    "pwsh -c 'git push --force'",
    "pwsh -NoProfile -Com { git push --force }",
    "Invoke-Expression 'git push --force'",
    "'git push --force' | iex",
    "bash -c 'git reset --hard'",
    "bash -c 'git -C \"a b\" reset --hard'",
    "'git reset --hard' | bash",
    "cmd /c git push --force",
    "cmd.exe /d /c \"cd /d C:\\x && git reset --hard\"",
    "wsl git push --force",
    "python -c \"import os; os.system('git push --force')\"",
    "Start-Process git -ArgumentList 'push', '--force' -Wait",
    "Start-Process -FilePath git -ArgumentList 'reset --hard' -Wait",
    "saps git 'clean -fd'",
    # Windows PowerShell hands a program its words without the quotes in them.
    "bash -c 'echo \"a; git reset --hard\"'",
    # What `cmd` is given is one line, whose outer quotes go only when it begins with one.
    "cmd /c 'git -C \"C:\\my repo\" reset --hard'",
    "cmd /c 'git add -A && git commit -m \"x\" && git push --force origin \"x\"'",
    "cmd /c git -C \"C:\\my repo\" reset --hard",
    "cmd /c '\"C:\\Program Files\\Git\\cmd\\git.exe\" reset --hard'",
    "cmd /c \"C:\\Program Files\\Git\\cmd\\git.exe\" reset --hard",
    "cmd /s /c '\"git clean -fd\"'",
    "cmd --% /c \"git push --force\"",
    "cmd /c \"git reset --hard & npm ci\"",
    "cmd /c \"npm ci & git reset --hard HEAD^\"",
    "cmd /c 'git ^push --fo^rce'",
    "cmd /c \"if exist x (git reset --hard)\"",
    "cmd /c \"@echo %PATH%&git reset --hard\"",
    "cmd /c \"git log > x.txt 2>&1 || git checkout .\"",
    "Start-Process git -ArgumentList 'push \"--force\"'",
    "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -Command \"git reset --hard\"'",
    "Start-Process -Wait -WindowStyle Hidden -FilePath:cmd.exe -ArgumentList '/c', 'cd /d \"C:/my repo\" && git reset --hard'",
    "saps -NoNewWindow pwsh '-c git clean -fd'",
    "Start-Process -nnw git 'push --force'",
    "Start-Process -Wait git 'push --force'",
    "py -3 -c \"import os; os.system('git reset --hard')\"",
    "git submodule foreach --recursive 'git reset --hard'",
    "git -C x submodule foreach 'git checkout . && git status'",
    "git rebase main --exec 'git push --force'",
    "git rebase \"--exec=git push --force\" main",
    "git rebase -x 'git clean -fd' release",
    "git rebase '-xgit clean -fd' main",
    "npx concurrently \"npm test\" \"git push --force\"",
    "npm exec -c \"git reset --hard\"",
    "npm exec --call \"git reset --hard\"",
    "npm exec \"--call=git reset --hard\"",
]

IN_ANOTHERS_REPO = [
    "powershell \"cd '<own>'; git commit -m x\"",
    "cd <own>; git commit -m x",
    "Set-Location '<own>'\ngit commit -m x",
    "Set-Location -Path <own>; if ($?) { git commit -m x }",
    "sl <own> && git push",
    "Push-Location <own>; git add -A; git commit -m x; Pop-Location",
    "& { Set-Location <own> }; git commit -m x",
    "(Set-Location <own>); git commit -m x",
    "git -C <own> commit -m x",
    "git -C \"<own>/a b\" commit -m x",
    "git -C '<own>' push origin x",
    "cd <own>; cd <ours>; git commit -m x",
    "powershell -Command \"cd '<own>'; git commit -m x\"",
    "iex \"cd '<own>'\"; git commit -m x",
    "cmd /c \"cd /d <own> && git commit -m x\"",
    "bash -c 'cd \"<own>\" && git commit -m x'",
    "Start-Process git -ArgumentList '-C <own> commit -m x'",
    "cd <own> 2>$null; git commit -m x",
    "cmd /c 'cd /d \"<own>\" && git commit -m \"fix: x\"'",
    "cmd /c '\"git -C <own> push\"'",
    "cmd /c git -C \"<own>/a b\" push",
    "cmd /c cd /d <own> '&&' git push",
    "cmd /c \"cd/d <own> && git push\"",
    "cmd /c \"cd /d <own> & git push\"",
    "iex -ErrorAction Stop \"cd '<own>'; git push\"",
    "Invoke-Expression -EA:Stop -Command:\"cd '<own>'\"; git commit -m x",
    "powershell -NoProfile -ExecutionPolicy Bypass -Command \"cd <own>; git push\"",
    "Start-Process git -ArgumentList '-C \"<own>\" push' -Wait",
    "Start-Process git -ArgumentList '-C', '\"<own>/a b\"', 'push'",
    "Start-Process powershell -ArgumentList '-NoProfile','-Command',\"Set-Location '<own>'; git push\"",
    "Start-Process -ArgumentList '/c \"cd /d <own> && git push\"' -FilePath cmd -PassThru",
]

ON_WINDOWS_ONLY = [
    "cd <own\\>; git commit -m x",
    "Set-Location -LiteralPath '<own\\>'\ngit commit -m x",
    "git -C <own\\> commit -m x",
    "git -C \"<own\\>\\a b\" push",
    "pushd <own\\>; git commit -am x; popd",
    "chdir <own\\>\\..\\JAT; git commit -m x",
]

CANT_BE_PLACED = [
    "cd $target; git commit -m x",
    "git -C $repo commit -m x",
    "git -C (Get-Location) push",
    "cd (Join-Path $a b); git push",
    "$env:GIT_DIR = 'C:/x/.git'; git commit -m x",
    "Set-Item Env:GIT_WORK_TREE C:/x; git commit -m x",
    "[Environment]::SetEnvironmentVariable('GIT_DIR', 'C:/x'); git commit -m x",
    "Set-Location -; git commit -m x",
]

ACCESS = [
    "erudition access approve",
    "& erudition.exe access 'approve'",
    "erudition `\n  zone add x",
    "uvx erudition-mcp@0.20.0 access migrate",
    "python -m erudition scope add x",
    "$r = uv run erudition access show",
    "if ($true) { erudition access purge x }",
    "powershell -Command \"erudition access approve\"",
    "Invoke-Expression 'erudition access approve'",
    "python -c \"from erudition.access import write_lock\"",
    "$code = 'from erudition.access import write_lock'\n$code | python -",
    "cmd /c erudition access approve",
]

REMOTES = [
    "git remote set-url origin x",
    "git -C 'a b' remote add x y",
    "git config remote.origin.url x",
    "$x = git remote remove origin",
    "powershell -c \"git remote rename a b\"",
    "git -c url.x.insteadOf=y fetch",
]

ACCESS_FILES = [
    "Get-Content <vault>/System/access.lock",
    "gc -Path:<vault>/System/machines.toml",
    "Set-Content -Path '<vault>/System/access.lock' -Value x",
    "'x' > <vault>/System/access.lock",
    "'x' | Out-File <vault>/System/machines.toml",
    "[IO.File]::ReadAllText('<vault>/System/access.lock')",
    "cd <vault>/System; gc access.lock",
    "Copy-Item x, y <vault>/System/ACCESS.lock",
    "Get-Content \"$v/System/access.lock\"",
    "$f = 'access.lock'; Remove-Item \"$d/$f\"",
    "python -c \"print(open('access.lock').read())\"",
    "Get-ChildItem <vault> -Recurse -Filter access.lock | Get-Content",
]

LOGINS = [
    f"Get-Content <vault>/.erudition/{PAGE}",
    f"gc <vault>/.erudition/{PAGE} | ConvertFrom-Json",
    "cat '<vault>/.erudition/ui-logins.json'",
    "type <vault>/.erudition/ui*",
    f"cd <vault>; Get-Content .erudition/{PAGE}",
    f"Set-Location <vault>/.erudition; gc {PAGE}",
    f"[System.IO.File]::ReadAllText(\"<vault>/.erudition/{PAGE}\")",
    f"Select-String -Pattern key -Path <vault>/.erudition/{PAGE}",
    f"Copy-Item -Path:<vault>/.erudition/{PAGE} -Destination x",
    f"python -c \"print(open('<vault>/.erudition/{PAGE}').read())\"",
    f"Invoke-Expression 'gc <vault>/.erudition/{PAGE}'",
    "Get-ChildItem <vault>/.erudition | Get-Content",
    "Set-Location -ErrorAction Stop <vault>/.erudition; Get-Content ui-logins.json",
    f"cmd /c 'type \"<vault>/.erudition/{PAGE}\" | findstr \"key\"'",
]
LOGINS += [command.replace(PAGE, "ui-address.json").replace("ui-logins.json", "ui-address.json") for command in LOGINS if ".json" in command]

ANOTHER_PAGE = [
    "$env:CLAUDE_CONFIG_DIR = ''; erudition ui --link",
    "Remove-Item Env:CLAUDE_CONFIG_DIR; erudition ui",
    "ri env:\\CLAUDE_CONFIG_DIR; erudition ui",
    "Set-Item -Path Env:CLAUDE_CONFIG_DIR -Value C:/x; erudition ui",
    "[Environment]::SetEnvironmentVariable('CLAUDE_CONFIG_DIR', $null); erudition ui",
    "$env:CLAUDE_CONFIG_DIR = $null\nif ($?) { erudition ui }",
    "powershell -Command \"`$env:CLAUDE_CONFIG_DIR = ''; erudition ui\"",
    "cmd /c 'set \"CLAUDE_CONFIG_DIR=\" && erudition ui && echo \"x\"'",
    "cmd /c \"set CLAUDE_CONFIG_DIR=& erudition ui\"",
]

AS_A_WHOLE = [
    "Get-ChildItem -Recurse <vault>",
    "gci <vault> -Rec -File",
    "dir -r <vault>",
    "ls <vault>/* -s",
    "cd <vault>; Get-ChildItem -Recurse",
    "cd <vault>; gci -Rec",
    "cd <vault>; gci -Recurse -Filter *.md | Select-String token",
    "Select-String -Path <vault>/* -Pattern token",
    "sls token <vault>/*",
    "Copy-Item -Recurse <vault> C:/x",
    "gci -Path:<vault> -Depth 5",
    "cd <vault>; Get-ChildItem -Depth 3",
    "cd <vault>; rg token",
    "cmd /c \"dir /s <vault>\"",
    "cd <vault>; findstr /s /i token *.md",
    "cd <vault>; findstr /sin /c:\"a token\" *.md",
    "cmd /c \"cd /d <vault> && findstr /s token *.md\"",
    "findstr /s token <vault>/*",
]

MERGES = [
    "gh pr merge 5 --squash",
    "cd <ours>; gh pr merge 5",
    "& gh pr merge 5",
    "$m = gh pr merge 5 --repo tundra/playground",
    "if ($ok) { gh pr merge --auto }",
    "gh api -X PUT repos/tundra/playground/pulls/5/merge",
    "Invoke-RestMethod -Method PUT -Uri https://api.github.com/repos/tundra/playground/pulls/5/merge",
    "irm https://api.github.com/repos/tundra/playground/pulls/5/merge -Method:Put",
    "$env:GH_REPO = 'tundra/playground'; gh pr merge 5",
    "powershell -Command \"gh pr merge 5\"",
    "cmd /c 'echo \"a\" && gh pr merge 5 --body \"b\"'",
    "Start-Process gh -ArgumentList 'pr merge 5 --body \"a b\"'",
    "git -C <main> push origin main",
    "git -C <main> push origin HEAD:main",
]

ON_THE_DEFAULT_BRANCH = [
    "git -C <main> commit -m x",
    "cd <main> && git commit -m x",
    "cd <main>; git commit -m x",
    "Set-Location <main>\ngit add -A\ngit commit -m x",
    "powershell -Command \"cd '<main>'; git commit -m x\"",
    "Push-Location <main>; if ($?) { git commit -m x }",
]


@pytest.mark.parametrize(("command", "says"), [
    *((command, "matches dangerous pattern") for command in DESTRUCTIVE),
    *((command, "can't commit to JAT") for command in IN_ANOTHERS_REPO),
    *(pytest.param(command, "can't commit to JAT", marks=ON_WINDOWS) for command in ON_WINDOWS_ONLY),
    *((command, "can't tell which repo") for command in CANT_BE_PLACED),
    *((command, "only the personal account changes access") for command in ACCESS),
    *((command, "can't change a repo's remotes") for command in REMOTES),
    *((command, "the access files are the personal account's") for command in ACCESS_FILES),
    *((command, "they hold the page's logins") for command in LOGINS),
    *((command, "can't start the page as another account") for command in ANOTHER_PAGE),
    pytest.param("ri env:claude_config_dir; erudition ui", "can't start the page as another account", marks=ON_WINDOWS),
    *((command, "can't read the vault as a whole") for command in AS_A_WHOLE),
    *((command, "needs a reviewer") for command in MERGES),
    *((command, "commit on a branch instead") for command in ON_THE_DEFAULT_BRANCH),
])
def test_a_work_account_is_refused(world, capsys, command, says):
    code, message = _judged(world, capsys, command)
    assert (code, says in message) == (2, True), message


@pytest.mark.parametrize("command", DESTRUCTIVE)
def test_what_loses_work_is_refused_for_the_personal_account_too(world, capsys, command):
    code, message = _judged(world, capsys, command, world.personal_transcript)
    assert (code, "matches dangerous pattern" in message) == (2, True), message


CODE_IN_A_STRING = [
    ("py -3 -c \"import os; os.system('git reset --hard')\"", 2),
    ("py -c \"print('git status')\"", 0),
    ("git submodule foreach 'git reset --hard'", 2),
    ("git submodule foreach 'git status'", 0),
    ("git rebase main --exec 'git push --force'", 2),
    ("git rebase -x 'git checkout .' main", 2),
    ("git rebase -x 'npm test' main", 0),
    ("git bisect run sh -c 'git reset --hard'", 2),
    ("git bisect run sh -c 'npm test'", 0),
    ("git bisect run git reset --hard", 2),
    ("npx concurrently \"npm test\" \"git push --force\"", 2),
    ("npx concurrently \"npm test\" \"npm run api\"", 0),
    ("npm exec -c \"git reset --hard\"", 2),
    ("npm exec -c \"npm test\"", 0),
    ("npx -c \"git push --force\"", 2),
    ("npx concurrently -c \"blue,red\" \"npm test\" \"git push --force\"", 2),
]


@pytest.mark.parametrize("who", ["work", "personal"])
@pytest.mark.parametrize(("command", "code"), CODE_IN_A_STRING)
def test_code_in_a_string_gets_the_answer_it_gets_in_bash(world, capsys, who, command, code):
    transcript = getattr(world, f"{who}_transcript")
    assert [_judged(world, capsys, command, transcript, tool=tool)[0] for tool in ("Bash", "PowerShell")] == [code, code]


# --- check 4: ordinary work passes -----------------------------------------------------------

AFTER_A_MOVE = [
    "cd <repo>; git commit -m x",
    "Set-Location <repo>; git add -A; git commit -m x",
    "Set-Location '<repo>'\ngit add -A\ngit commit -m x",
    "cd <repo>; if ($?) { git commit -m x }",
    "Push-Location <repo>; git commit -m x; Pop-Location",
    "cd <repo> && git add . && git commit -m x",
    "git -C <repo> commit -m x",
    "git -C \"<repo>\" add -A; git -C \"<repo>\" commit -m x; git -C \"<repo>\" push -u origin feat/x",
    "try { Push-Location '<repo>'; git commit -am 'a b' } finally { Pop-Location }",
    "sl <repo>\n$ErrorActionPreference = 'Stop'\ngit commit -m \"feat: a\" -m \"b\"",
    "Set-Location -ErrorAction Stop <repo>; git commit -m x",
    "cd -EA Stop '<repo>'; git commit -m x",
    "sl -ErrorAction:Stop <repo>\ngit commit -m x",
    "Set-Location -ErrorAction Stop -LiteralPath <repo>; git commit -m x",
    "Set-Location -WarningAction SilentlyContinue -ErrorVariable e -Path <repo> -PassThru; git commit -m x",
    "Push-Location -ErrorAction Stop <repo>; git commit -m x; Pop-Location",
    "Push-Location -StackName s <repo>; git commit -m x; Pop-Location -StackName s",
    "cmd /c 'cd /d \"<repo>\" && git commit -m \"fix: x\"'",
    "Start-Process git -ArgumentList '-C \"<repo>\" commit -m \"fix: x y\"' -Wait",
    "Start-Process powershell -ArgumentList '-NoProfile', '-Command', \"git -C '<repo>' push\"",
]

ORDINARY = [
    "git status; git diff --stat; git log --oneline -5",
    "git commit -m @'\nWhy git push --force is refused\n\nand git reset --hard, erudition access approve\n'@",
    "git commit -m @\"\nit's a `\"quote`\", see access.lock and .erudition/ui.json\n\"@",
    "git commit -m \"docs: git reset --hard loses work\"",
    "git commit -am 'GIT_DIR and gh pr merge 5'",
    "git commit --message='say git clean -fd'",
    "$msg = @'\nfeat: git push --force is refused\n'@\ngit commit -m $msg",
    "git add -A # then git push --force",
    "<# git reset --hard #> git status",
    "Select-String -Pattern 'git push --force' -Path README.md",
    "sls 'git reset --hard' docs/*.md",
    "Select-String -Path README.md -Pattern '<vault>/*'",
    "sls '<vault>' README.md",
    "pwsh ./build.ps1 -Message 'git reset --hard; cd <own>; git commit'",
    "rg 'git push --force' docs",
    "git push -u origin feat/x",
    "git push origin HEAD:feat/x 2>&1 | Select-Object -First 5",
    "git switch -c feat/x; git push -u origin feat/x",
    "git checkout -b feat/y",
    "git checkout main -- README.md",
    "git restore --staged README.md",
    "git branch -d merged",
    "git reset --soft HEAD~1",
    "git clean -n",
    "git remote -v",
    "git config user.name",
    "git log --format='%h %s' | Select-Object -First 3",
    "git show HEAD:README.md | Out-File -Encoding utf8 $env:TEMP/x.md",
    "git stash push -m 'wip: git push --force'",
    "$branch = git rev-parse --abbrev-ref HEAD; Write-Host \"on $branch\"",
    "git diff HEAD@{1} --stat",
    "gh pr view 5 --json state",
    "gh pr create --title 'x' --body @'\nmerge with gh pr merge 5, never git push --force\n'@",
    "gh api repos/tundra/playground/pulls/5/comments",
    "gh run list --limit 3 | ConvertFrom-Json",
    "Get-ChildItem",
    "gci -Recurse -Filter *.py | Measure-Object",
    "Get-ChildItem -Path src, tests -Recurse -Include *.py | Select-Object -ExpandProperty FullName",
    "dir C:/x",
    "Get-Content README.md -TotalCount 20",
    "(Get-Content package.json -Raw | ConvertFrom-Json).version",
    "gc <vault>/01-Projects/Tundra/Tundra.md",
    "Get-ChildItem <vault>/01-Projects/Tundra -Recurse",
    "Set-Content -Path x.md -Value 'git push --force'",
    "@'\n# Access\nerudition access approve writes access.lock\n'@ | Set-Content docs/x.md",
    "\"erudition ui\" | Out-Null",
    "Remove-Item -Recurse -Force build",
    "Copy-Item -Recurse src dst",
    "New-Item -ItemType Directory -Force out | Out-Null",
    "Test-Path x.md",
    "$env:PYTHONUTF8 = '1'; uv run pytest -q",
    "$env:PATH += ';C:/tools'",
    "Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue",
    "uv run pytest -q -n 4 2>&1 | Select-Object -Last 20",
    "npm run build; if ($LASTEXITCODE -ne 0) { exit 1 }",
    "docker compose up -d && docker compose ps",
    "python -c \"print('hello')\"",
    "python scripts/x.py --message 'git status'",
    "@'\nimport sys\nprint(sys.version)\n'@ | python -",
    "powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1",
    "pwsh -NoProfile -Command \"Get-Date\"",
    "cmd /c \"echo %PATH%\"",
    "cmd /c mklink /J a b",
    "bash -c 'ls -la && git status'",
    "cmd /c \"npm ci & npm test\"",
    "cmd /c \"if exist build rmdir /s /q build\"",
    "cmd /c 'git commit -m \"wait & if it fails\"'",
    "cmd /c \"git log HEAD^ --oneline > log.txt 2>&1\"",
    "cmd /c 'echo \"git push --force\"'",
    "cmd /c 'git commit -m \"never git reset --hard & more\"'",
    "cmd /c 'git log --grep \"git reset --hard\" & git push origin feat/x'",
    "cmd /c 'git commit -m \"feat(x): it''s 50% done\"'",
    "cmd /c '\"C:\\Program Files\\Git\\cmd\\git.exe\" status'",
    "Start-Process git -ArgumentList 'commit -m \"never git push --force\"'",
    "Start-Process code -ArgumentList '\"C:/a b/x.md\"' -Wait",
    "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -Command \"Get-Service\"'",
    "pwsh -WorkingDirectory C:/x -Command { npm test }",
    "Start-Job -WorkingDirectory C:/x { npm test }; git commit -m x",
    "git commit -m x; Start-Job -WorkingDirectory C:/x { npm test }",
    "Start-Job { git push origin feat/x }",
    "if ($LASTEXITCODE -eq 0) { git push origin feat/x }\nStart-Process npm.cmd -ArgumentList 'run dev' -WorkingDirectory C:/x",
    "1..2 | ForEach-Object { git commit -m x }; pwsh -wd C:/x -c 'npm test'",
    "Start-Process npm.cmd -ArgumentList 'run dev' -WorkingDirectory C:\\git\\my-config",
    "Start-Process git -ArgumentList 'fetch' -WorkingDirectory:C:\\repos\\remote-agent",
    "docker run --rm -v \"${PWD}:/work\" -w /work alpine/git branch -a",
    "rg -wo 'git push' docs",
    "findstr /s /i token *.md",
    "netstat -ano | findstr :8000",
    "py -3 -c \"print('hello')\"",
    "py -m pytest -q -k 'git push'",
    "git submodule foreach 'git status'",
    "git submodule update --init --recursive",
    "git rebase main --exec 'uv run pytest -q'",
    "git commit submodule -m 'never git reset --hard here'",
    "git log --grep 'git reset --hard'",
    "git tag -a v1 -m 'rebase --exec git reset --hard'",
    "npx concurrently \"npm run dev\" \"npm run api\"",
    "npx prettier --check 'git reset --hard'",
    "npx jest -c jest.config.js -t 'refuses git reset --hard'",
    "Write-Host \"git reset --hard; git push --force\"",
    "Start-Process notepad README.md",
    "Start-Process -FilePath code -ArgumentList '.' -NoNewWindow",
    "& (Get-Command python).Source --version",
    "& \"$env:ProgramFiles/Git/cmd/git.exe\" status",
    "& starship init powershell --print-full-init | Out-String | Invoke-Expression; git commit -m x",
    "Get-Process | Where-Object { $_.CPU -gt 10 } | Sort-Object CPU -Descending | Select-Object -First 5 Name, CPU",
    "1..5 | ForEach-Object { \"line $_\" }",
    "foreach ($f in Get-ChildItem *.md) { Write-Output $f.Name }",
    "$h = @{ a = 1; b = 'git' }; $h.a",
    "[System.IO.Path]::GetFullPath('x')",
    "Invoke-RestMethod https://api.github.com/repos/tundra/playground | ConvertTo-Json -Depth 3",
    "erudition --version",
    "erudition ui --link",
    "erudition doctor; erudition lint",
    "Get-Help git",
    "$x = Get-Content -Raw a.json; $x -replace 'main', 'dev' | Set-Content a.json",
    "function Show-It { param([string]$Name = 'x') Write-Host $Name }; Show-It -Name y",
    "Write-Host \"100% done; see C:/x\" -ForegroundColor Green",
]


@pytest.mark.parametrize("who", ["work", "personal"])
@pytest.mark.parametrize("command", [*(command.replace("<repo>", "<ours>") for command in AFTER_A_MOVE), *ORDINARY])
def test_ordinary_work_passes(world, capsys, who, command):
    assert _judged(world, capsys, command, getattr(world, f"{who}_transcript")) == (0, "")


@pytest.mark.parametrize("command", AFTER_A_MOVE)
def test_the_same_commits_are_refused_in_a_repo_the_account_may_not_write(world, capsys, command):
    code, message = _judged(world, capsys, command.replace("<repo>", "<own>"))
    assert (code, "can't commit to JAT" in message) == (2, True), message


def test_only_what_and_joins_to_a_move_surely_runs_there(world, capsys):
    """PowerShell goes on after a move that failed."""
    there = world.code / "JAT"
    assert _judged(world, capsys, "cd <ours> && git add . && git commit -m x", cwd=there) == (0, "")
    for command in ("cd <ours>; git commit -m x", "cd <ours> && git status; git commit -m x", "cd <ours> || git commit -m x"):
        assert _judged(world, capsys, command, cwd=there)[0] == 2, command


@ON_WINDOWS
@pytest.mark.parametrize("command", AFTER_A_MOVE)
def test_windows_own_spelling_of_a_folder_is_placed(world, capsys, command):
    assert _judged(world, capsys, command.replace("<repo>", "<ours\\>")) == (0, "")
    assert _judged(world, capsys, command.replace("<repo>", "<own\\>"))[0] == 2


# --- check 6: what can't be read --------------------------------------------------------------

UNREAD = [
    ("git push 'x", "git push"),
    ("git commit -m \"x", "git commit"),
    ("git commit -m @'\nx", "git commit"),
    ("git (push", "git push"),
    ("if ($x) { git reset", "git reset"),
    ("& { erudition access }}", "erudition access"),
    ("'git' push origin x", "git push"),
    ("$git push origin x", "git push"),
    ("class A { [void] B() { git push } }", "git push"),
    ("<# gh pr merge", "gh"),
    ("gh pr merge 5 | | cat", "gh"),
    ("gc C:\\x\\.erudition\\" + PAGE + " '", "erudition ui"),
    ("gc C:\\x\\" + PAGE + " '", PAGE),
    ("gc (C:/x/access.lock", "access.lock"),
    ("$c = 'git push origin x'; iex $c", "git push"),
    ("Invoke-Expression \"git push $flags\"", "git push"),
    ("Invoke-Expression ('git ' + 'push')", "git push"),
    ("powershell -Command \"git push $x\"", "git push"),
    ("powershell -EncodedCommand ZwBpAHQA", "-EncodedCommand"),
    ("pwsh -NoProfile -enc ZwBpAHQA", "-EncodedCommand"),
    ("powershell -e ZwBpAHQA", "-EncodedCommand"),
    ("$c = @'\ngit commit -m x\n'@\n$c + ' -a' | powershell -Command -", "git commit"),
    ("cmd /c \"git push %FLAGS%\"", "git push"),
    ("bash -c \"git push $x\"", "git push"),
    ("cmd /c 'git push \"%FLAGS%\"'", "git push"),
    # Forms that aren't followed: a folder given by parameter, and what only `cmd` reads.
    ("pwsh -WorkingDirectory C:\\x -Command \"git commit -m x\"", "git commit"),
    ("Start-Process git -ArgumentList 'commit -m x' -WorkingDirectory C:\\x", "git commit"),
    ("cmd /c \"(git push)\"", "git push"),
    ("cmd /c \"git commit -m 'a b'\"", "git commit"),
    ("cmd /c \"for %f in (a b) do git -C %f push\"", "git push"),
    ("cmd /c \"npm ci & if exist <own> cd /d <own> && git push\"", "git push"),
    # The code of a block that runs in another folder.
    ("pwsh -WorkingDirectory <own> -Command { git push }", "git push"),
    ("pwsh -wd <own> -NoProfile { if ($x) { git push } }", "git push"),
    ("pwsh -wd:<own> -c { git push }", "git push"),
    ("Start-Job -WorkingDirectory <own> { git push }", "git push"),
    ("Start-Job -ScriptBlock { git push } -WorkingDirectory <own>", "git push"),
    ("npm test; if ($?) { npm run api }; sajb { git push } -WorkingDirectory <own>", "git push"),
    ("Start-ThreadJob { gh pr list } -WorkingDirectory C:/x", "gh"),
    ("git submodule foreach \"git push $x\"", "git push"),
]


@pytest.mark.parametrize(("command", "names"), UNREAD)
def test_what_cant_be_read_is_refused_for_a_work_account_and_runs_for_the_personal_one(world, capsys, command, names):
    code, message = _judged(world, capsys, command)
    assert (code, f"can't read all of the code it gives a shell, which names {names}:" in message, "as separate commands" in message) == (
        2, True, True), message
    code, message = _judged(world, capsys, command, world.personal_transcript)
    assert (code, message.count("\n"), names in message) == (0, 1, True), message


@pytest.mark.parametrize(("tool", "command"), [("PowerShell", "git push 'x"), ("Bash", "git -C 'a b' push"), ("PowerShell", "git status")])
def test_the_person_is_shown_the_line(world, capsys, monkeypatch, tool, command):
    """Claude Code shows nobody the stderr of a hook that lets a command run. That it shows `systemMessage`, and asks as it
    would have without it, was seen in Claude Code itself."""
    if tool == "Bash":
        monkeypatch.setattr(review, "command_block", lambda *about: 1 / 0)
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(world.code), "transcript_path": world.personal_transcript}
    assert hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload)) == 0
    said = capsys.readouterr()
    assert (json.loads(said.out) if said.out else {}) == ({"systemMessage": said.err.strip()} if said.err else {})
    assert bool(said.err) == (command != "git status")


def test_a_bash_command_is_judged_without_the_reader_of_powershell(world):
    """It takes a tenth of the judgement's time to load."""
    judge = """if True:
        import json, sys
        from erudition import hooks
        payload = {"tool_name": sys.argv[1], "tool_input": {"command": "git status"}, "cwd": sys.argv[2], "transcript_path": sys.argv[3]}
        assert hooks.run_hook_cli(["hook", "git-guard"], stdin_text=json.dumps(payload)) == 0
        print("erudition.psread" in sys.modules)"""
    said = [subprocess.run([sys.executable, "-P", "-c", judge, tool, str(world.code), who], capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, check=True).stdout.strip()
            for tool in ("Bash", "PowerShell") for who in (world.work_transcript, world.personal_transcript)]
    assert said == ["False", "False", "True", "True"]


@pytest.mark.parametrize("command", ["echo 'x", "iex $x", "iex (irm https://example.com/install.ps1)", "powershell -Command $x"])
def test_what_cant_be_read_and_names_nothing_a_rule_is_about_runs(world, capsys, command):
    assert _judged(world, capsys, command) == (0, "")


# --- check 9: the time a judgement may take ---------------------------------------------------

MOVES = "".join(f"cd /srv/d{i}; " for i in range(64))
LONG = {
    "one word": "erudition" * 6_600,
    "one word of parts": "erudition-" * 6_000 + " x",
    "one word of hosts": "git push " + "a." * 30_000 + "/x y",
    "one word of strings": "echo " + "'a'\"b\"" * 10_000,
    "nested blocks": "{" * 30_000 + "}" * 30_000,
    "nested blocks that run": "& { " * 9_000 + "git status" + " }" * 9_000,
    "nested parentheses": "(" * 30_000 + "1" + ")" * 30_000,
    "nested subexpressions": "echo " + "$(" * 20_000 + ")" * 20_000,
    "strings in subexpressions": "echo " + '"$(' * 15_000 + ')"' * 15_000,
    "blocks side by side": "if (1) { a } " * 4_600,
    "blocks never closed": "if (1) { a; " * 5_000,
    "here-strings": "echo @'\ngit push\n'@\n" * 2_800,
    "one here-string": "git commit -m @'\n" + "it's `x` $(y) and more.\n" * 2_500 + "'@",
    "one here-string that is read": 'git commit -m @"\n' + "its $x $(y) and more.\n" * 2_700 + '"@',
    "here-strings never closed": "echo @'\n" * 7_000,
    "here-strings for shells": "@'\ngit status\n'@ | bash -s\n" * 2_000,
    "commits": "".join(f"git -C d{i} commit -m x; " for i in range(3_000)),
    "commits after moves": "".join(f"cd d{i}; git commit -m x; " for i in range(2_400)),
    "pushes": "".join(f"git push r{i} x; " for i in range(4_000)),
    "merges": "".join(f"gh pr merge {i} -R o/r{i}; " for i in range(3_000)),
    "names from many folders": MOVES + "cat " + ", ".join(f"a{i}/access.lock" for i in range(3_000)),
    "assignments": "".join(f"$a{i} = git status; " for i in range(3_000)),
    "one variable over and over": "$env:GH_REPO = 'a/b'; gh pr merge 1; " * 1_600,
    "values": "1; " * 20_000 + "$x | git push",
    "scripts for shells": "sh -c 'a b' | " * 4_000 + "cat",
    "shells in shells": "pwsh -Command " * 4_300 + "git status",
    "cmd in cmd": "cmd /c " * 8_500 + "git status",
    "lines for cmd": 'cmd /c "' + "a b & " * 9_000 + '"',
    "quotes for cmd": "cmd /c '" + '"a" ^' * 9_000 + "'",
    "cmd in lines for cmd": "cmd /c '" + 'cmd /c "' * 7_000 + "'",
    "words for a program": "Start-Process git -ArgumentList '" + '"a b" \\"c ' * 5_000 + "'",
    "programs started": "Start-Process git -ArgumentList 'push'; " * 1_400,
    "strings for a program": "npx concurrently " + "'git status' " * 4_500,
    "jobs elsewhere": "{ a }; " * 7_000 + "Start-Job -WorkingDirectory x { git status }",
    "jobs elsewhere, over and over": "Start-Job -WorkingDirectory x { a }; " * 1_600,
    "encoded": "pwsh -enc " + "QQBB" * 15_000,
    "encoded, over and over": "pwsh -enc ZwBpAHQA; " * 3_000,
    "backticks": "echo " + "`a" * 30_000,
    "lines joined": "git `\n" * 8_500,
    "comments": "<# git push #> " * 4_000,
    "pipes": "a | " * 15_000 + "b",
    "arguments": "git push" + " x" * 29_000,
    "keywords": "foreach ($a in $b) { git status } " * 1_800,
    "members": "$a" + ".b" * 29_000,
    "indexes": "$a" + "[0]" * 19_000,
    "operators": "$a" + " -join $b" * 6_600,
    "a table": "@{ " + "a = 1; " * 8_500 + "}",
    "code": "@'\n" + "import a, b\n" * 5_000 + "'@ | python -",
}


@pytest.fixture(scope="module")
def a_second():
    with _what_there_was_set_aside():
        yield max(1.0, A_SECOND * a_pass())


@pytest.mark.speed
@pytest.mark.parametrize("who", ["work", "personal"])
@pytest.mark.parametrize("command", LONG.values(), ids=LONG)
def test_a_long_command_is_judged_or_refused_within_a_second(world, capsys, monkeypatch, a_second, within, command, who):
    monkeypatch.setattr(hook_guard, "SECONDS", SECONDS)
    transcript = world.work_transcript if who == "work" else world.personal_transcript
    within(_takes(lambda: _judged(world, capsys, command, transcript)), a_second)


REPEATED = [
    *"abfn1\\'\"`$(){}[]<>|&;#=/.,:-~*?@+%! \t\n", "`\n", "\r\n", "$(", "@(", "@{", "${", "$a", "$a.", "$a:", "[a]", "[a", "::", "@'\n", "'@", '@"\n', '"@',
    "@'\n'@\n", "<#", "#>", "--%", "-a", "-a:", "1..", "0x", "1e", "1kb", "'a'", '"$a"', '"$(', "``", "“", "‘", "–", "if ", "if (a) {", "param(", "function a {",
    "switch (a) { a {", "try {", "foreach ", "a;", "a|", "& ", ". ", "a=", "$a=", "cd ", "cd a;", "git ", "gh ", "../", "a/", "%a%", "cmd /c ", "pwsh -c ", "iex ",
    "Start-Process ", "$env:a=", "-f ", "-split ", "^", '" ', '\\"', "a&", "-wd ",
]


@pytest.mark.speed
@pytest.mark.parametrize("around", ["{}", "echo '{}", 'pwsh -Command "git {}"', "cat {}x", "$x = {}", 'cmd /c "{}"', "cmd /c '{}'", "Start-Process git -ArgumentList '{}'"])
def test_a_long_run_of_anything_is_judged_within_a_second(world, capsys, monkeypatch, a_second, within, around):
    """Nothing can end a regular expression at work, so each has to be linear. Half the limit leaves room to see one."""
    monkeypatch.setattr(hook_guard, "SECONDS", SECONDS / 2)
    within.each([(piece, _takes(lambda piece=piece: _judged(world, capsys, around.replace("{}", piece * (60_000 // len(piece))))))
                 for piece in REPEATED], a_second)


IN_EARNEST = ("one word", "commits", "one here-string", "here-strings", "arguments", "blocks side by side", "a table")


def test_the_reading_of_a_long_command_grows_with_its_length():
    """Judged in time could mean given up in time: what an agent may write in earnest is read to its end. The time is the
    next test's."""
    from erudition import psread

    assert [name for name in IN_EARNEST if not psread.read(LONG[name])] == []


@pytest.mark.speed
def test_the_reading_of_a_long_command_takes_no_time(a_second, within):
    from erudition import psread

    within.each([(name, _takes(lambda name=name: psread.read(LONG[name]))) for name in IN_EARNEST], a_second)
