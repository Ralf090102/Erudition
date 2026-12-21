"""The review policy git-guard enforces (0.18.2), for every account.

A project note's frontmatter says `review: required` or `review: none`; any
other value counts as required. With the key unset, a project in a
`professional` zone needs a reviewer and a personal or shared one doesn't.
The note is found from the repo the way the session-start brief finds it:
`[automation.projects]` by folder name, then a note whose `repo:` names the
repo. A repo with no note needs a reviewer when its folder under
`projects_root` is in a professional zone.

In a repo that needs a reviewer, merging goes only through the `assignment`
skill's `merge_gate.py` (it calls GitHub from its own process, which no hook
sees), so these are blocked: `gh pr merge` in any form (`-R`, `--repo`, a PR
URL), a PUT to the REST merge endpoint (`gh api`, `curl`), the GraphQL
`mergePullRequest` and `enablePullRequestAutoMerge` mutations, the MCP merge
tools (MERGE_MATCHER) and a push to the default branch. In every repo but the
vault, a commit on the default branch is blocked, except a repo's first
commit. The default branch is the one `origin/HEAD` names, else `main` and
`master`; it is read from the files in `.git`, with no git process.

A merge or push the guard can't place counts as needing a reviewer for a
non-personal account, and is allowed for the personal account. Words are
read with quotes stripped, as the rest of git-guard reads them, so a commit
message quoting `gh pr merge` is judged as one in a repo that needs a
reviewer.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from erudition import access, guard
from erudition.access import AccessTable
from erudition.git_utils import git_output, in_projects_root
from erudition.manifest import same_path_key

REQUIRED = "required"
NONE = "none"
MERGE_MATCHER = r"mcp__.*__(pull_request_merge|merge_pull_request)"
T3_MERGE = "mcp__t3-code__pull_request_merge"
UNPLACED = ("git-guard can't tell which repo this merge is in, so it counts as needing a reviewer: "
            "merge through the assignment skill's merge_gate.py")

_WORTH_A_LOOK = re.compile(r"commit|push|merge|PullRequest", re.IGNORECASE)
_REST_MERGE = re.compile(r"repos/([^/\s'\"]+)/([^/\s'\"]+)/pulls/[^/\s'\"]+/merge(?![\w-])")
_PUT = re.compile(r"(?:^|[\s='\"]|-X)PUT\b", re.IGNORECASE)
_GRAPHQL_MERGE = re.compile(r"\b(?:mergePullRequest|enablePullRequestAutoMerge)\b")
_PLACEHOLDERS = {"{owner}", ":owner"}
_PR_URL = re.compile(r"https?://[^/\s]+/[^/\s]+/[^/\s]+/pull/\d+\S*")
_HOSTED = re.compile(r"(?:(?:https?|ssh)://)?(?:[^@/\s]+@)?([^/:\s]+\.[^/:\s]+)[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?"
                     r"(?:/pull/\S*)?/?")
_OWNER_NAME = re.compile(r"([^/\s:]+)/([^/\s:]+?)(?:\.git)?")
_PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
_PUSH_EVERY_BRANCH = {"--all", "--branches", "--mirror"}
_DEFAULTS = frozenset({"main", "master"})


def is_merge_tool(name: str) -> bool:
    return re.fullmatch(MERGE_MATCHER, name) is not None


@dataclass(frozen=True)
class Checkout:
    """A git work tree: its top folder, its own git dir and the common git
    dir its branches live in (the same one outside a linked worktree)."""

    top: Path
    git_dir: Path
    common: Path

    @classmethod
    def find(cls, folder: Path) -> Checkout | None:
        """The work tree holding `folder`, or None."""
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
            return (git_output(self.top, "symbolic-ref", "--short", "-q", "HEAD") or "").strip() or None
        return name

    def born(self, branch: str) -> bool:
        """Whether `branch` has a commit (an unborn branch has none yet)."""
        if self._reftable:
            return git_output(self.top, "rev-parse", "-q", "--verify", f"refs/heads/{branch}") is not None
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
            target = (git_output(self.top, "symbolic-ref", "-q", "refs/remotes/origin/HEAD") or "").strip()
        else:
            pointer = self.common / "refs" / "remotes" / "origin" / "HEAD"
            text = pointer.read_text(encoding="utf-8", errors="replace").strip() if pointer.is_file() else ""
            target = text.removeprefix("ref: ")
        name = target.removeprefix("refs/remotes/origin/") if target.startswith("refs/remotes/origin/") else ""
        return {name} if name else set(_DEFAULTS)

    def origin(self) -> str | None:
        return (git_output(self.top, "remote", "get-url", "origin") or "").strip() or None

    def is_vault(self, vault: Path) -> bool:
        return access.same_folder(self.main, vault) or access.same_folder(self.top, vault)


@dataclass(frozen=True)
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


def _here(folder: Path | None) -> Target | None:
    checkout = Checkout.find(folder) if folder is not None else None
    return Target(checkout.name, None, checkout) if checkout else None


def tool_target(tool: str, tool_input: object, cwd: str | None) -> Target | None:
    """The repo an MCP merge tool call merges in, or None. T3 Code's tool
    merges the PR of the thread's branch when it names no repository (in
    this folder unless it names another machine)."""
    given = tool_input if isinstance(tool_input, dict) else {}
    owner, repo, repository = given.get("owner"), given.get("repo"), given.get("repository")
    if isinstance(owner, str) and isinstance(repo, str):
        return target_of(f"{owner}/{repo}")
    if isinstance(repository, str) and repository.strip():
        return target_of(repository)
    if tool == T3_MERGE and not given.get("environmentId") and cwd:
        return _here(Path(cwd))
    return None


def merge_reason(target: Target) -> str:
    return (f"{target.name} needs a reviewer: merge through the assignment skill's merge_gate.py, "
            "which merges on the reviewer's signal")


def push_reason(target: Target) -> str:
    return (f"{target.name} needs a reviewer: push a branch and open a PR; it merges only through "
            "the assignment skill's merge_gate.py")


Policy = Callable[[Target], str]


def command_block(command: str, cwd: str | None, vault: Path | None, policy_of: Policy, strict: bool) -> str | None:
    """Why the review policy refuses `command`, else None. `policy_of`
    answers REQUIRED or NONE for a repo; `strict` (a non-personal account)
    refuses a merge the guard can't place."""
    if not _WORTH_A_LOOK.search(command):
        return None
    for call in guard.walk(command, cwd):
        if call.program == "git":
            reason = _git_check(call, vault, policy_of)
        elif call.program == "gh":
            reason = _gh_check(call, policy_of, strict)
        else:
            reason = _text_check(call, policy_of, strict)
        if reason:
            return reason
    return None


def _judged(target: Target | None, policy_of: Policy, strict: bool) -> str | None:
    if target is None:
        return UNPLACED if strict else None
    return merge_reason(target) if policy_of(target) == REQUIRED else None


def _git_check(call: guard.Call, vault: Path | None, policy_of: Policy) -> str | None:
    git = guard.read_git(call.args, call.here, call.redirected)
    if git.sub not in ("commit", "push") or git.repo is None:
        return None
    checkout = Checkout.find(git.repo)
    if checkout is None:
        return None
    branch = checkout.branch()
    if git.sub == "commit":
        if vault is not None and checkout.is_vault(vault):
            return None
        if branch and branch in checkout.default_branches() and checkout.born(branch):
            return (f"{branch} is the default branch of {checkout.name}: commit on a branch instead "
                    "(git switch -c <type>/<slug>)")
        return None
    defaults = checkout.default_branches()
    if not _push_destinations(git.rest, branch, defaults) & defaults:
        return None
    target = Target(checkout.name, None, checkout)
    return push_reason(target) if policy_of(target) == REQUIRED else None


def _push_destinations(rest: list[str], branch: str | None, defaults: set[str]) -> set[str]:
    """The branches a `git push` updates on the remote, as far as its
    arguments say; a push of every branch updates the defaults."""
    positional: list[str] = []
    skip = False
    for arg in rest:
        if skip:
            skip = False
        elif arg in _PUSH_EVERY_BRANCH:
            return set(defaults)
        elif arg.startswith("-"):
            skip = arg in _PUSH_VALUE_OPTIONS
        else:
            positional.append(arg)
    specs = positional[1:]
    if not specs:
        return {branch} if branch else set()
    found: set[str] = set()
    for spec in specs:
        source, colon, destination = spec.lstrip("+").partition(":")
        name = destination if colon else source
        if name == "HEAD":
            name = branch or ""
        found.add(name.removeprefix("refs/heads/"))
    return found


def _gh_check(call: guard.Call, policy_of: Policy, strict: bool) -> str | None:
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
    named = spec or url
    target = target_of(named) if named else _here(call.here)
    return _judged(target, policy_of, strict)


def _text_check(call: guard.Call, policy_of: Policy, strict: bool) -> str | None:
    rest = _REST_MERGE.search(call.raw)
    if rest and _PUT.search(call.raw):
        owner, name = rest.groups()
        target = _here(call.here) if owner in _PLACEHOLDERS else target_of(f"{owner}/{name}")
        return _judged(target, policy_of, strict)
    if _GRAPHQL_MERGE.search(call.raw):
        return _judged(_here(call.here), policy_of, strict)
    return None


def policy(vault: Path | None, table: AccessTable | None, root: Path | None, target: Target, strict: bool) -> str:
    """REQUIRED or NONE for `target`. Without the vault, or without an
    approved table for a repo its note doesn't settle, a non-personal account
    gets REQUIRED and the personal account NONE."""
    from erudition import denyrules, hooks

    unknown = REQUIRED if strict else NONE
    if vault is None:
        return unknown
    hints, notes_root = denyrules.live_hints(vault)
    folder = _folder_under(target, root)
    names = [Path(rel).stem for rel in access._project_notes(vault, notes_root)]
    key = same_path_key(folder or target.name)
    mapped = next((note for name, note in hints.items() if same_path_key(name) == key), None)
    if mapped not in names:
        mapped = hooks._project_by_repo(vault, None, notes_root, names, folder or target.name)
    note = hooks._project_note(vault, None, notes_root, mapped) if mapped else None
    value = note.frontmatter.get("review") if note else None
    if value is not None and str(value).strip():
        return NONE if str(value).strip().casefold() == NONE else REQUIRED
    if table is None:
        return unknown
    if note is not None:
        zone: str | None = access.zone_of(table, note.rel)
    elif folder is not None and root is not None and target.checkout is not None:
        zone = denyrules.folder_zone(table, root / folder, root, vault)
    else:
        base = root or vault / ".erudition" / "no-projects-root"
        remote = target.remote or (target.checkout.origin() if target.checkout else None)
        zone = access.repo_zone(table, base / (folder or target.name), remote, base, automation_projects=hints,
                                vault=vault, projects_notes=notes_root)
    spec = table.zones.get(zone) if zone else None
    return REQUIRED if spec is not None and spec.kind == "professional" else NONE


def _folder_under(target: Target, root: Path | None) -> str | None:
    """The top folder under `root` that holds the target's checkout (a
    linked worktree's main checkout), else None."""
    if target.checkout is None or root is None:
        return None
    judged = in_projects_root(target.checkout.top / "x", root)[0]
    top = access._top_folder(judged, root) or access._top_folder(target.checkout.main, root)
    return top
