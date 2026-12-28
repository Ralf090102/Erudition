"""The review policy git-guard enforces (0.18.2), for every account.

A project note's frontmatter says `review: required` or `review: none`; any
other value counts as required. With the key unset, a project in a
`professional` zone needs a reviewer and a personal or shared one doesn't.
The notes that speak for a repo are found the way the session-start brief
finds one: `[automation.projects]` by folder name, and every note whose
`repo:` names the repo. The strictest of them wins, and for a repo in a
professional zone only notes in that same zone count, so a note an account
can write elsewhere can't speak for it. A repo no note speaks for needs a
reviewer when it is in a professional zone (by its folder under
`projects_root`, else by its remote). The notes are read whatever the
account may see: the block message names the repo and the rule, never a
note. A non-personal account can't loosen a review through the MCP write
tools (`loosens`).

In a repo that needs a reviewer, merging goes only through the `assignment`
skill's `merge_gate.py` (it calls GitHub from its own process, which no hook
sees), so these are blocked: `gh pr merge` in any form (`-R`, `--repo`, a PR
URL, `GH_REPO`; with none of them, every remote of the checkout counts), a
PUT to the REST merge endpoint and the GraphQL `mergePullRequest` and
`enablePullRequestAutoMerge` mutations (through `gh` or an HTTP client), the
MCP merge tools (MERGE_MATCHER) and a push that reaches the default branch
(a named branch, `HEAD` or `@` on it, a pattern or matching refspec, every
branch, or a plain push under `push.default=matching` or a `remote.*.push`
setting), judged by the remote it goes to; a repo's first push, from a
branch with no commit yet, goes through. In every repo but the vault, a
commit on the default branch is blocked, except a repo's first commit. The
default branch is the one `origin/HEAD` names, else `main` and `master`; it
is read from the files in `.git`, with no git process.

A merge or push the guard can't place counts as needing a reviewer for a
non-personal account, and is allowed for the personal account; a GraphQL
merge names a pull request, not a repo, so it is placed only when the folder
it runs in needs a reviewer. Words are read with quotes stripped, as the
rest of git-guard reads them, so a commit message quoting `gh pr merge` is
judged as one in a repo that needs a reviewer.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType

from erudition import access, guard, hook_guard, shellread
from erudition.access import AccessTable
from erudition.manifest import same_path_key
from erudition.records import record
from erudition.shellread import lazily

REQUIRED = "required"
NONE = "none"
MERGE_MATCHER = r"mcp__.*__(pull_request_merge|merge_pull_request)"
T3_MERGE = "mcp__t3-code__pull_request_merge"
UNPLACED = ("git-guard can't tell which repo this merge is in, so it counts as needing a reviewer: "
            "merge through the assignment skill's merge_gate.py")
LOOSENS = ("only the personal account can loosen a project's review (set `review: none` or drop "
           "`review: required`)")

_WORTH_A_LOOK = lazily(r"commit|push|merge|PullRequest", re.IGNORECASE)
_REST_MERGE = lazily(r"repos/([^/\s'\"]+)/([^/\s'\"]+)/pulls/[^/\s'\"]+/merge(?![\w-])")
_PUT = lazily(r"(?:^|[\s='\"]|-X)PUT\b", re.IGNORECASE)
_GRAPHQL_MERGE = lazily(r"\b(?:mergePullRequest|enablePullRequestAutoMerge)\b")
_HTTP_CLIENTS = {"gh", "curl", "wget", "http", "https", "xh", "invoke-restmethod", "invoke-webrequest", "irm", "iwr"}
_GH_REPO = lazily(r"\bGH_REPO=([^\s;&|]+)")
_PLACEHOLDERS = {"{owner}", ":owner"}
_PR_URL = lazily(r"https?://[^/\s]+/[^/\s]+/[^/\s]+/pull/\d+\S*")
_HOSTED = lazily(r"(?:(?:https?|ssh)://)?(?:[^@/\s]+@)?((?=[^/:\s]+?\.[^/:\s])[^/:\s]++)[:/]([^/\s]+)/([^/\s]+?)"
                     r"(?:\.git)?(?:/pull/\S*)?/?")
_OWNER_NAME = lazily(r"([^/\s:]+)/([^/\s:]+?)(?:\.git)?")
_PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
_PUSH_EVERY_BRANCH = {"--all", "--branches", "--mirror"}
_DEFAULTS = frozenset({"main", "master"})


def _git(folder: Path, *args: str) -> str | None:
    from erudition.git_utils import git_output

    return guard.asked(git_output, folder, *args)


def is_merge_tool(name: str) -> bool:
    return re.fullmatch(MERGE_MATCHER, name) is not None


@record(frozen=True)
class Checkout:
    """A git work tree: its top folder, its own git dir and the common git
    dir its branches live in (the same one outside a linked worktree)."""

    top: Path
    git_dir: Path
    common: Path

    @classmethod
    def find(cls, folder: Path) -> Checkout | None:
        """The work tree holding `folder`, or None."""
        hook_guard.wait_for_its_share(folder)
        start = Path(os.path.abspath(folder))
        for here in (start, *start.parents):
            dot = here / ".git"
            if dot.is_dir():
                return cls(here, dot, dot)
            if dot.is_file():
                line = dot.read_text(encoding="utf-8", errors="replace").strip()
                if not line.startswith("gitdir:"):
                    return None
                git_dir = Path(os.path.normpath(here / line[len("gitdir:"):].strip()))
                pointer = git_dir / "commondir"
                common = (Path(os.path.normpath(git_dir / pointer.read_text(encoding="utf-8").strip()))
                          if pointer.is_file() else git_dir)
                return cls(here, git_dir, common)
        return None

    @property
    def main(self) -> Path:
        """The main checkout's folder (a linked worktree's too)."""
        return self.common.parent if self.common.name.lower() == ".git" else self.top

    @property
    def name(self) -> str:
        return self.main.name

    @property
    def _reftable(self) -> bool:
        return (self.common / "reftable").is_dir()

    def branch(self) -> str | None:
        """The checked-out branch, or None on a detached HEAD."""
        head = (self.git_dir / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
        if not head.startswith("ref: refs/heads/"):
            return None
        name = head[len("ref: refs/heads/"):]
        if name == ".invalid" and self._reftable:
            return (_git(self.top, "symbolic-ref", "--short", "-q", "HEAD") or "").strip() or None
        return name

    def born(self, branch: str) -> bool:
        """Whether `branch` has a commit (an unborn branch has none yet)."""
        if self._reftable:
            return _git(self.top, "rev-parse", "-q", "--verify", f"refs/heads/{branch}") is not None
        if (self.common / "refs" / "heads" / branch).is_file():
            return True
        packed = self.common / "packed-refs"
        wanted = f" refs/heads/{branch}"
        return packed.is_file() and any(
            line.rstrip("\r").endswith(wanted) and not line.startswith(("#", "^"))
            for line in packed.read_text(encoding="utf-8", errors="replace").split("\n"))

    def default_branches(self) -> set[str]:
        """The branch `origin/HEAD` names, else `main` and `master`."""
        if self._reftable:
            target = (_git(self.top, "symbolic-ref", "-q", "refs/remotes/origin/HEAD") or "").strip()
        else:
            pointer = self.common / "refs" / "remotes" / "origin" / "HEAD"
            text = pointer.read_text(encoding="utf-8", errors="replace").strip() if pointer.is_file() else ""
            target = text.removeprefix("ref: ")
        name = target.removeprefix("refs/remotes/origin/") if target.startswith("refs/remotes/origin/") else ""
        return {name} if name else set(_DEFAULTS)

    def config(self, *args: str) -> list[str]:
        """The values `git config <args>` prints, one a line; empty when unset."""
        return (_git(self.top, "config", *args) or "").split()

    def remotes(self) -> dict[str, str]:
        """Each remote's name and URL."""
        found: dict[str, str] = {}
        for line in (_git(self.top, "config", "--get-regexp", r"^remote\..*\.url$") or "").splitlines():
            key, _, url = line.partition(" ")
            found[key[len("remote."):-len(".url")]] = url.strip()
        return found

    def is_vault(self, vault: Path) -> bool:
        return access.same_folder(self.main, vault) or access.same_folder(self.top, vault)


@record(frozen=True)
class Target:
    """The repo a merge or push goes to: its name (a remote's repo name, or
    the main checkout's folder), the remote URL when the command names one,
    and the checkout when it runs in one."""

    name: str
    remote: str | None = None
    checkout: Checkout | None = None


def target_of(spec: str) -> Target | None:
    """The repo `owner/name`, `host/owner/name` or a repo or PR URL names."""
    text = spec.strip()
    hosted = _HOSTED.fullmatch(text)
    if hosted:
        host, owner, name = hosted.groups()
        host = "github.com" if host.lower() == "api.github.com" else host
        return Target(name, f"https://{host}/{owner}/{name}")
    short = _OWNER_NAME.fullmatch(text)
    if short:
        owner, name = short.groups()
        return Target(name, f"https://github.com/{owner}/{name}")
    return None


def _checkout_targets(folder: Path | None) -> list[Target] | None:
    """The checkout holding `folder` and each of its remotes other than
    `origin` (gh may merge in any of them), or None outside a checkout."""
    checkout = Checkout.find(folder) if folder is not None else None
    if checkout is None:
        return None
    others = [target_of(url) for name, url in checkout.remotes().items() if name != "origin"]
    return [Target(checkout.name, None, checkout), *(t for t in others if t is not None)]


def tool_target(tool: str, tool_input: object, cwd: str | None) -> list[Target] | None:
    """The repos an MCP merge tool call may merge in, or None. T3 Code's
    tool merges the PR of the thread's branch when it names no repository
    (in this folder unless it names another machine)."""
    given = tool_input if isinstance(tool_input, dict) else {}
    owner, repo, repository = given.get("owner"), given.get("repo"), given.get("repository")
    named: Target | None = None
    if isinstance(owner, str) and isinstance(repo, str):
        named = target_of(f"{owner}/{repo}")
    elif isinstance(repository, str) and repository.strip():
        named = target_of(repository)
    elif tool == T3_MERGE and not given.get("environmentId") and cwd:
        return _checkout_targets(Path(cwd))
    return [named] if named else None


def merge_reason(target: Target) -> str:
    return (f"{target.name} needs a reviewer: merge through the assignment skill's merge_gate.py, "
            "which merges on the reviewer's signal")


def push_reason(target: Target) -> str:
    return (f"{target.name} needs a reviewer: push a branch and open a PR; it merges only through "
            "the assignment skill's merge_gate.py")


Policy = Callable[[Target], str]


def judged(targets: list[Target] | None, policy_of: Policy, strict: bool,
           reason: Callable[[Target], str] = merge_reason) -> str | None:
    """Why a merge into `targets` is refused, else None. None for `targets`
    means the guard couldn't place it."""
    if targets is None:
        return UNPLACED if strict else None
    needs = next((t for t in targets if guard.asked(policy_of, t) == REQUIRED), None)
    return reason(needs) if needs else None


def command_block(command: str, cwd: str | None, vault: Path | None, policy_of: Policy, strict: bool,
                  composed: bool = False, reader: ModuleType = shellread) -> str | None:
    """Why the review policy refuses `command`, else None. `policy_of`
    answers REQUIRED or NONE for a repo; `strict` (a non-personal account)
    refuses a merge the guard can't place."""
    guard.JUDGED_VAULT.set(vault)
    guard.DRIVE_SHARES.set(not strict)
    if not composed and not _WORTH_A_LOOK.search(command):
        return None
    named = _GH_REPO.search(guard._STRIP.sub(" ", command)) if reader is shellread or not composed else None
    said = [word.partition("=") for c in reader.commands(command) for word in c.args] if composed else []
    gh_repos = dict.fromkeys([named.group(1) if named else os.environ.get("GH_REPO"),
                              *(value for name, _, value in said if name == "GH_REPO" and value)])
    for call in guard.composed_calls(command, cwd, reader) if composed else guard.walk(command, cwd):
        if call.program == "git":
            reasons = [_git_check(call, vault, policy_of, strict)]
        elif call.program == "gh":
            reasons = [_gh_check(call, gh_repo, policy_of, strict) for gh_repo in gh_repos]
        else:
            reasons = [_text_check(call, policy_of, strict)]
        if reason := next(filter(None, reasons), None):
            return reason
    return None


def _git_check(call: guard.Call, vault: Path | None, policy_of: Policy, strict: bool) -> str | None:
    git = guard.read_git(call.args, call.here, call.redirected)
    if git.sub not in ("commit", "push") or git.repo is None:
        return None
    checkout = Checkout.find(git.repo)
    if checkout is None:
        return None
    branch = guard.asked(Checkout.branch, checkout)
    if git.sub == "commit":
        if vault is not None and guard.asked(Checkout.is_vault, checkout, vault):
            return None
        if branch and branch in guard.asked(Checkout.default_branches, checkout) and guard.asked(
                Checkout.born, checkout, branch):
            return (f"{branch} is the default branch of {checkout.name}: commit on a branch instead "
                    "(git switch -c <type>/<slug>)")
        return None
    return _push_check(git, checkout, branch, policy_of, strict)


def _push_check(git: guard.GitCall, checkout: Checkout, branch: str | None, policy_of: Policy,
                strict: bool) -> str | None:
    positional: list[str] = []
    every = False
    skip = False
    for arg in git.rest:
        if skip:
            skip = False
        elif arg in _PUSH_EVERY_BRANCH:
            every = True
        elif arg.startswith("-"):
            skip = arg in _PUSH_VALUE_OPTIONS
        else:
            positional.append(arg)
    remote = positional[0] if positional else "origin"
    if remote == "origin":
        targets: list[Target] | None = [Target(checkout.name, None, checkout)]
        defaults = guard.asked(Checkout.default_branches, checkout)
    else:
        url = remote if ("/" in remote or ":" in remote) else checkout.remotes().get(remote)
        found = target_of(url) if url else None
        targets = [found] if found else None
        defaults = guard.asked(Checkout.default_branches, checkout) | _DEFAULTS
    specs = positional[1:]
    matching = every or any(s.lstrip("+") == ":" or "*" in s for s in specs) or (not specs and _pushes_matching(
        git, checkout, remote))
    sources = {spec.lstrip("+").partition(":")[0] for spec in specs} or {"HEAD"}
    if not matching and branch and not guard.asked(Checkout.born, checkout, branch) and sources <= {"HEAD", "@", branch}:
        return None
    reached = set(defaults) if matching else _destinations(specs, branch)
    if not reached & defaults:
        return None
    return judged(targets, policy_of, strict, push_reason)


def _pushes_matching(git: guard.GitCall, checkout: Checkout, remote: str) -> bool:
    """Whether a push with no refspec pushes every matching branch: by
    `push.default=matching` or a `remote.<name>.push` setting, in the repo's
    config or on the command line."""
    given = [value for option, value in git.options if option == "-c"]
    set_here = [value.partition("=")[2] for value in given if value.lower().startswith("push.default=")]
    style = set_here[-1] if set_here else next(iter(checkout.config("--get", "push.default")), "")
    pushes = any(value.lower().startswith(f"remote.{remote.lower()}.push=") for value in given)
    set_there = (_git(checkout.top, "config", "--get-regexp", r"^remote\..*\.push$") or "").splitlines()
    return style.lower() == "matching" or pushes or any(line.startswith(f"remote.{remote}.push ") for line in set_there)


def _destinations(specs: list[str], branch: str | None) -> set[str]:
    """The branches named refspecs update on the remote; none means the
    current branch."""
    if not specs:
        return {branch} if branch else set()
    found: set[str] = set()
    for spec in specs:
        source, colon, destination = spec.lstrip("+").partition(":")
        name = destination if colon else source
        if name in ("HEAD", "@"):
            name = branch or ""
        found.add(name.removeprefix("refs/heads/"))
    return found


def _gh_check(call: guard.Call, gh_repo: str | None, policy_of: Policy, strict: bool) -> str | None:
    positional: list[str] = []
    spec: str | None = None
    args = call.args
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("-R", "--repo"):
            spec = args[i + 1] if i + 1 < len(args) else None
            i += 2
            continue
        if arg.startswith("--repo="):
            spec = arg.partition("=")[2]
        elif arg.startswith("-R") and len(arg) > 2:
            spec = arg[2:]
        elif not arg.startswith("-"):
            positional.append(arg)
        i += 1
    if positional[:2] != ["pr", "merge"]:
        return None
    url = next((p for p in positional[2:] if _PR_URL.fullmatch(p)), None)
    named = spec or url or gh_repo
    if named:
        found = target_of(named)
        return judged([found] if found else None, policy_of, strict)
    return judged(_checkout_targets(call.here), policy_of, strict)


def _text_check(call: guard.Call, policy_of: Policy, strict: bool) -> str | None:
    """A REST or GraphQL merge sent by `gh api` or an HTTP client."""
    if not any(guard._program(word) in _HTTP_CLIENTS for word in call.args):
        return None
    rest = _REST_MERGE.search(call.raw)
    if rest and _PUT.search(call.raw):
        owner, name = rest.groups()
        if owner in _PLACEHOLDERS:
            return judged(_checkout_targets(call.here), policy_of, strict)
        found = target_of(f"{owner}/{name}")
        return judged([found] if found else None, policy_of, strict)
    if _GRAPHQL_MERGE.search(call.raw):
        here = _checkout_targets(call.here)
        return judged(here, policy_of, False) or (UNPLACED if strict else None)
    return None


def review_value(text: str | None) -> str | None:
    """A note's `review:` as REQUIRED or NONE, or None when unset."""
    from erudition import lint

    value = lint.parse_frontmatter(text)[0].get("review") if text else None
    if value is None or not str(value).strip():
        return None
    return NONE if str(value).strip().casefold() == NONE else REQUIRED


def loosens(old: str | None, new: str) -> bool:
    """Whether writing `new` over `old` (None: a new note) loosens its
    review: sets it to none, or drops a `review` that wasn't none."""
    before, after = review_value(old), review_value(new)
    return after != before and (after == NONE or (after is None and before == REQUIRED))


def policy(vault: Path | None, table: AccessTable | None, root: Path | None, target: Target, strict: bool) -> str:
    """REQUIRED or NONE for `target`. Without the vault, or without an
    approved table, or while the live manifest can't be read, a non-personal
    account gets REQUIRED; the personal account gets what the notes say, else
    NONE."""
    from erudition import denyrules

    if vault is None:
        return REQUIRED if strict else NONE
    try:
        hints, notes_root = guard.asked(denyrules.live_hints, vault, table and frozenset(table.accounts))
    except denyrules.HintsUnread as exc:
        if strict:
            return REQUIRED
        hints, notes_root = exc.known
    folder = _folder_under(target, root)
    notes = list(_notes_for(vault, hints, notes_root, folder or target.name))
    if table is None:
        if strict:
            return REQUIRED
        return REQUIRED if any(review_value(text) == REQUIRED for _, text in notes) else NONE
    if folder is not None and root is not None:
        zone = denyrules.folder_zone(table, root / folder, root, vault)
    else:
        base = root or vault / ".erudition" / "no-projects-root"
        remote = target.remote or (denyrules.origin_of(target.checkout.top) if target.checkout else None)
        zone = access.repo_zone(table, base / target.name, remote, base, automation_projects=hints,
                                vault=vault, projects_notes=notes_root)
    professional = _professional(table, zone)
    if professional:
        notes = [(rel, text) for rel, text in notes if access.zone_of(table, rel) == zone]
    if not notes:
        return REQUIRED if professional else NONE
    said = [review_value(text) or (REQUIRED if _professional(table, access.zone_of(table, rel)) else NONE)
            for rel, text in notes]
    return REQUIRED if REQUIRED in said else NONE


def _professional(table: AccessTable, zone: str | None) -> bool:
    spec = table.zones.get(zone) if zone else None
    return spec is not None and spec.kind == "professional"


def _notes_for(vault: Path, hints, notes_root: str, repo: str) -> Iterable[tuple[str, str]]:
    """(path, text) of each project note that speaks for `repo`: the one
    `[automation.projects]` maps its folder to, and every one whose `repo:`
    names it (its last path part, without `.git`, case-insensitive)."""
    key = same_path_key(repo)
    mapped = next((note for name, note in hints.items() if same_path_key(name) == key), None)
    for rel, text, last in guard.asked(_repos_of_notes, vault, notes_root):
        if Path(rel).stem == mapped or (last and last.casefold() == repo.casefold()):
            yield rel, text


def _repos_of_notes(vault: Path, notes_root: str) -> list[tuple[str, str, str]]:
    """(path, text, the last part of its `repo:`) of each project note."""
    from erudition import lint

    found = []
    for rel in access._project_notes(vault, notes_root):
        text = (vault / rel).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        value = lint.parse_frontmatter(text)[0].get("repo")
        found.append((rel, text, value.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
                      if isinstance(value, str) else ""))
    return found


def _folder_under(target: Target, root: Path | None) -> str | None:
    """The top folder under `root` that holds the target's checkout (a
    linked worktree's main checkout), else None."""
    if target.checkout is None or root is None:
        return None
    from erudition.git_utils import in_projects_root

    judged_path = in_projects_root(target.checkout.top / "x", root)[0]
    return access._top_folder(judged_path, root) or access._top_folder(target.checkout.main, root)
