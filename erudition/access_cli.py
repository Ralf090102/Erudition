"""`erudition access` and `erudition zone`: see, change, approve, export and
purge access.

    erudition access show <account> [--path REL]
    erudition access approve [--yes]
    erudition access suggest <zone>
    erudition access export <zone> <out>
    erudition access purge <account> [--apply] [--yes]
    erudition zone add <kind>/<name> [--label L] [--notes P ...] [--repos R ...] [--remotes U ...] [--allow-missing] [--yes]
    erudition zone grant <account> <zone> <actions> [--yes]
    erudition zone revoke <account> <zone> [<actions>]

Every command runs as the personal account only. `zone …` and
`scope add` edit `System/machines.toml` as text: they insert, replace or
remove whole tables and keep the text of every other row (comments, host
sections, key order), through a temp file and a rename. The file has one line
ending afterwards: CRLF when any row had it, else LF. A table they replace (`zone grant` and `revoke` rewrite `[accounts.<id>]`) is
written fresh, without the comments it held. A change reaches a
non-personal account only after `access approve` writes `System/access.lock`.
`zone add` takes a folder that isn't there only with `--allow-missing`.

Sharing a zone (`zone add shared/…`, `zone grant` on a `shared/*` zone)
first scans what it would share for personal content; with hits, or files it
couldn't read (named one by one), the command asks, and without a terminal it
needs `--yes`.

`approve` (for the zones its diff widens), `zone grant` (with `read`) and
`access suggest` offer the files a zone's notes link to that its readers
can't read (`erudition.suggest`), one `[y/N]` each. An accepted offer is an
ordinary manifest change; under `--yes` or without a terminal the offers
are only listed. `approve` writes the manifest before the lock, so a crash
between the two leaves a diff the next `approve` completes.

What a change comes to and how it is written is `erudition.access_plan`'s;
the words and the questions around it are here. A manifest or lock that
another program changed while a question stood is left alone: the command
says so and exits 1. So does an approval after which some deny rules or
CLAUDE.md files couldn't be written: it stands, and what is missing is named.
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
import re
import shutil
import sys
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path

from erudition import access, access_plan, bootstrap, config, dailynote, denyrules, logline, refusals, suggest
from erudition.access import ACTIONS, PERSONAL, AccessTable
from erudition.access_plan import (
    AccessCliError, Plan, _checked_table, _files_under, _interface, _live, _projects_root, _require_personal, prescan, set_table,
)
from erudition.access_plan import diff_lines as diff_lines
from erudition.access_plan import table_of as table_of
from erudition.git_utils import git_output
from erudition.interface import Interface, InterfaceError
from erudition.lint import parse_frontmatter
from erudition.manifest import ManifestError, host_key, path_under
from erudition.vault import Vault

Ask = Callable[[str], str]


def _text(*lines: str) -> str:
    """`lines` below each other, each as `access.shown` has it: a line break
    in a name makes no line of its own. Everything these commands say is put
    together here."""
    return "\n".join(map(access.shown, lines))


def _say(*lines: str) -> None:
    print(_text(*lines), flush=True)


def _confirm(question: Sequence[str], yes: bool, ask: Ask) -> bool:
    """True when the user agrees. Without a terminal and without --yes it
    refuses with exit 2, so a script never hangs on a prompt."""
    answer = True if yes else _offered(question, False, ask)
    if answer is None:
        raise AccessCliError("rerun with --yes", 2)
    return answer


def _offered(question: Sequence[str], yes: bool, ask: Ask) -> bool | None:
    """True only when the user answers yes at a terminal to the lines of
    `question`, False for any other answer, None (also a no) when no answer
    can come: `--yes`, no terminal, end of input. Unlike `_confirm` it never
    accepts by itself."""
    if yes or not sys.stdin.isatty():
        return None
    try:
        answer = ask(f"{_text(*question)} [y/N] ")
    except EOFError:
        # platform: Windows reports NUL as a terminal, so `< NUL` passes isatty and ends at the prompt
        return None
    return answer.strip().lower() in ("y", "yes")


def _list(values: Sequence[str]) -> str:
    return ", ".join(values) or "none"


def show(vault: Path, account: str, path: str | None = None) -> str:
    _require_personal(vault, "see access")
    manifest = Vault(vault).manifest
    table = manifest.access
    spec = table.accounts.get(account)
    if spec is None:
        raise AccessCliError(f"Unknown account {account!r}. Known accounts: {', '.join(sorted(table.accounts))}")
    out = [f"Account {account}"]
    if account == PERSONAL:
        out.append("Zones: every zone (the personal account holds every grant)")
    else:
        zones = [(table.zones[grant.zone], grant.allow) for grant in spec.grants]
        writable = [zone for zone, allow in zones if "write" in allow]
        out += [
            "Zones:",
            *(f"  {zone.id} ({', '.join(allow)}): notes {_list(zone.notes)}; "
              f"repos {_list(zone.repos)}; remotes {_list(zone.remotes)}" for zone, allow in zones),
            f"Deny: {_list(spec.deny)}",
            f"Skills: {_list(spec.skills)}",
            f"CLAUDE.md: {spec.claude_md or 'none'}",
            "Hooks: " + ", ".join(bootstrap.hook_command(hook) for _, _, hook in bootstrap.SCOPE_HOOKS),
            f"Commits to: repos {_list([r for z in writable for r in z.repos])}; "
            f"remotes {_list([r for z in writable for r in z.remotes])}",
            f"Config folder: {access.account_config_dir(table, account, host_key()) or 'none set'}",
            *_linked_not_granted(vault, table, account),
        ]
    lock = access.load_lock(vault)
    if account != PERSONAL:
        out += _unclaimed_repos(vault, table if isinstance(lock, access.LockProblem) else lock, account)
    if isinstance(lock, access.LockProblem):
        out.append(f"Lock: {lock.kind}: run `erudition access approve` (until then every non-personal account is refused)")
    else:
        out.append(f"Lock: {access.approval_line(vault, manifest) or 'matches the live table'}")
    total, rules, paths = refusals.summary(vault, account)
    out.append(f"Refusals (last {refusals.DAYS} days): {total}")
    out += [f"  {count} × {rule}" for rule, count in rules.most_common()]
    if paths:
        out.append("  top paths: " + ", ".join(f"{p} ({n})" for p, n in paths.most_common(5)))
    if path is not None:
        out.append(f"Path {path}:")
        for action in ACTIONS:
            decision = access.decide(table, account, path, action, vault)
            out.append(f"  {action} {'✓' if decision.allowed else '✗'} zone {decision.zone or '-'}: {decision.rule}")
    return _text(*out)


def _linked_not_granted(vault: Path, table: AccessTable, account_id: str) -> list[str]:
    """Each file the account's readable shared zones link to that it can't
    read, with its kind; unresolved and never-grantable links are left out."""
    readable = [g.zone for g in table.accounts[account_id].grants
                if "read" in g.allow and table.zones[g.zone].kind == "shared"]
    found = suggest.find(vault, table, readable, lambda _table, _zone: (account_id,))
    linked = [f"  {target} ({kind})" for target, kind in found.kinds().items()
              if kind not in (suggest.UNRESOLVED, suggest.NEVER_GRANTABLE)]
    return ["Linked, not granted:", *linked] if linked else ["Linked, not granted: none"]


def _unclaimed_repos(vault: Path, table: AccessTable, account_id: str) -> list[str]:
    """The repos of this machine that are open to the account since no zone of
    `table` (the approved one, which the guards judge by) claims them."""
    try:
        repos = denyrules.survey(denyrules.judged_root(vault, table, host_key()))
        zones = denyrules.repo_zones(table, vault, repos)
    except (denyrules.DenyRulesError, OSError) as exc:
        return [f"Can't tell which repos of this machine no zone claims: {exc}"]
    names = sorted((name for name, zone in zones.items() if zone is None), key=str.casefold)
    return [f"No zone claims these repos of this machine, so {account_id} can read, change and push them, "
            f"a .env file in one too: {', '.join(names)}. A zone that claims one (`erudition zone add … --repos "
            "<folder>`) closes it to every account without a grant on it."] if names else []


def approve(vault: Path, yes: bool = False, ask: Ask = input) -> str:
    plan = access_plan.plan_approve(vault)
    for line in plan.closed_by_map:
        _say(line)
    if not plan.lines:
        return _done(access_plan.apply(plan, approve=True))
    _say(*plan.lines)
    plan, accepted, _ = _suggestions(plan, yes, ask)
    if accepted:
        plan = plan._once_written(access_plan.apply(plan, approve=False).after)
        _say("Diff with the accepted suggestions:", *plan.lines)
    for line in plan.opens:
        _say(line)
    unwritten = (f"Manifest updated with {accepted} suggestion(s); the lock was not written. "
                 "Run `erudition access approve` again to apply it.")
    try:
        approved = _confirm(["Approve these changes?"], yes, ask)
    except AccessCliError as exc:
        raise AccessCliError(f"{exc}. {unwritten}" if accepted else str(exc), exc.code) from None
    if not approved:
        raise AccessCliError(unwritten if accepted else "Not approved; nothing changed.")
    try:
        outcome = access_plan.apply(plan, approve=True)
    except (AccessCliError, OSError) as exc:
        why = str(exc) if isinstance(exc, AccessCliError) else f"Nothing was approved: {exc}"
        raise AccessCliError(f"{why.removesuffix('.')}. {unwritten}" if accepted else why, getattr(exc, "code", 1)) from exc
    return _done(outcome)


def _done(outcome: access_plan.Outcome) -> str:
    """What the approval did. When part of what follows from it wasn't done,
    the command fails, and says that the approval stands and what is missing."""
    if not outcome.failed:
        return _text(*outcome.lines)
    done = [line for line in outcome.lines if line not in outcome.failed]
    missing = ["The approval stands, but this wasn't done:", *(f"  {line}" for line in outcome.failed),
               "Run `erudition access approve` again once that is put right."]
    raise AccessCliError(done[0], more=[*done[1:], *missing])


def _ask_to_share(vault: Path, table: AccessTable, zone_id: str, yes: bool, ask: Ask) -> None:
    """When `zone_id` is a shared zone, scan it first; hits, and files that
    couldn't be read, need a yes."""
    if table.zones[zone_id].kind == "shared":
        found = prescan(vault, table, zone_id, Vault(vault).manifest.automation.deny_terms)
        if found.lines:
            _say(*found.lines)
            if not _confirm([f"{found} in what {zone_id} would share. Share anyway?"], yes, ask):
                raise AccessCliError(f"Not shared: {found}; nothing changed.")


def _offer_line(offer: suggest.Offer) -> str:
    if isinstance(offer, suggest.ZoneOffer):
        return (f"  read on {offer.zone} for {', '.join(offer.readers)} "
                f"(links {', '.join(offer.targets)}; from {', '.join(offer.sources)})")
    return (f"  ⚠ widens into personal: {offer.target} into {offer.source_zone} "
            f"(linked from {', '.join(offer.sources)})")


def _offer_question(vault: Path, table: AccessTable, offer: suggest.Offer) -> list[str]:
    if isinstance(offer, suggest.ZoneOffer):
        count = len(_files_under(vault, table.zones[offer.zone].notes))
        return [
            f"{offer.zone} ({count} file(s)) holds linked {', '.join(offer.targets)}",
            f"  linked from {', '.join(offer.sources)}",
            f"Grant read on {offer.zone} to {', '.join(offer.readers)}?",
        ]
    granted = [f"{account.id} ({','.join(grant.allow)})" for account in table.accounts.values()
               for grant in account.grants if grant.zone == offer.source_zone]
    return [
        f"⚠ widens into personal: {offer.target}",
        f"  granted on {offer.source_zone}: {_list(granted)}",
        f"  access export {offer.source_zone} will carry this file",
        f"  linked from {', '.join(offer.sources)}",
        f"Add {offer.target} to {offer.source_zone}?",
    ]


def _suggestions(plan: Plan, yes: bool, ask: Ask) -> tuple[Plan, int, int]:
    """Prints the reports among `plan.offers` and asks for each offer against
    the plan as it stands then; returns the plan with the accepted ones, how
    many were accepted and how many offered. Writes nothing. Under `--yes` or
    without a terminal the offers are listed and none is accepted."""
    first = plan.offers
    if first.reports:
        _say("Links not offered:", *(f"  {r.line()}" for r in first.reports))
    offers = first.offers()
    accepted = 0
    for index, offer in enumerate(offers):
        live = plan.offers.same(offer)
        if live is None:
            continue
        answer = _offered(_offer_question(plan.vault, plan.table, live), yes, ask)
        if answer and isinstance(live, suggest.PersonalOffer):
            found_there = plan.hits_in(live)
            if found_there.lines:
                _say(*found_there.lines)
                answer = _offered([f"{found_there} in {live.target}. Share it anyway?"], yes, ask)
        if answer is None:
            _say("Suggestions (not applied, needs an interactive run):", *map(_offer_line, offers[index:]))
            break
        if answer:
            try:
                plan = access_plan.with_offers(plan, [live])
            except access_plan.NotOneTable as exc:
                _say(f"  not applied: {exc}")
                continue
            accepted += 1
    return plan, accepted, len(offers)


def suggest_zone(vault: Path, zone: str, ask: Ask = input) -> str:
    """Offer every link of shared zone `zone` its readers can't follow,
    whatever the last approval held."""
    plan, accepted, offered = _suggestions(access_plan.plan_suggest(vault, zone), False, ask)
    if not offered:
        return f"No suggestions for {zone}."
    if not accepted:
        return "No suggestion accepted; nothing changed."
    access_plan.apply(plan, approve=False)
    return f"Accepted {accepted} suggestion(s) for {zone}. Run `erudition access approve` to apply it."


def zone_add(vault: Path, zone: str, label: str | None = None, notes: Sequence[str] = (),
             repos: Sequence[str] = (), remotes: Sequence[str] = (), allow_missing: bool = False, yes: bool = False,
             ask: Ask = input) -> str:
    _require_personal(vault, "change access")
    read, data = _live(vault)
    if zone in (data.get("zones") or {}):
        raise AccessCliError(f"Zone {zone} already exists.")
    block = {"label": label, "notes": list(notes), "repos": list(repos), "remotes": list(remotes)}
    new = set_table(read.text, ("zones", zone), {k: v for k, v in block.items() if v or k == "notes"})
    table = _checked_table(new)
    if not allow_missing and (missing := _not_there(vault, table, notes, repos)):
        raise AccessCliError(f"Nothing changed: {'; '.join(missing)}. Correct the name, or add --allow-missing if that is meant "
                             "(a folder still to come, or one on another machine).")
    _ask_to_share(vault, table, zone, yes, ask)
    access_plan.write_manifest(vault, new, read.digest)
    return (f"Added zone {zone}. Grant it with `erudition zone grant <account> {zone} <actions>`, "
            "then run `erudition access approve`.")


def _not_there(vault: Path, table: AccessTable, notes: Sequence[str], repos: Sequence[str]) -> list[str]:
    """What the vault and this machine's projects folder lack of a new zone.
    Where there is no such folder, nobody can tell of a repo."""
    from erudition.doctor import _missing

    root = table.projects_root(host_key())
    here = {access.same_path_key(folder.name) for folder in root.iterdir()} if root and root.is_dir() else None
    lacks = [repo for repo in repos if here is not None and access.same_path_key(repo) not in here]
    absent = _missing(vault, notes)
    return [*([f"the vault has no {', '.join(absent)}"] if absent else []),
            *([f"{root} has no folder {', '.join(lacks)}"] if lacks else [])]


def zone_grant(vault: Path, account: str, zone: str, actions: str, yes: bool = False, ask: Ask = input) -> str:
    plan = access_plan.plan_grant(vault, account, zone, actions)
    _ask_to_share(vault, plan.table, zone, yes, ask)
    written = access_plan.apply(plan, approve=False).after
    done = f"Granted {','.join(plan.allow)} on {zone} to {account}. Run `erudition access approve` to apply it."
    if "read" not in plan.allow:
        return done
    wider, accepted, _ = _suggestions(plan._once_written(written), yes, ask)
    if not accepted:
        return done
    try:
        access_plan.apply(wider, approve=False)
    except access_plan.Changed as exc:
        raise AccessCliError(done, more=[f"The accepted suggestions were not written: {exc}"]) from exc
    return _text(f"Accepted {accepted} suggestion(s).", done)


def zone_revoke(vault: Path, account: str, zone: str, actions: str | None = None) -> str:
    plan = access_plan.plan_revoke(vault, account, zone, actions)
    access_plan.apply(plan, approve=False)
    return f"Revoked {','.join(plan.allow)} on {zone} from {account}. Run `erudition access approve` to apply it."


def _project_note(vault: Path, interface: Interface | None, name: str) -> str:
    """The new index note: the vault's Project template (next to the Daily
    template) with {{title}} and {{date:FMT}} filled, else a minimal note."""
    template_dir = Path(interface.folders.daily_template).parent if interface else Path("Templates")
    try:
        text = (vault / template_dir / "Project.md").read_text(encoding="utf-8")
    except OSError:
        return f"---\ntype: project\nstatus: building\n---\n\n# {name}\n"
    today = dt.date.today()

    def fill(match: re.Match[str]) -> str:
        if match.group(1) == "title":
            return name
        fmt = (match.group(2) or "YYYY-MM-DD").strip()
        return fmt.replace("YYYY", f"{today.year:04d}").replace("MM", f"{today.month:02d}").replace("DD", f"{today.day:02d}")

    return re.sub(r"\{\{\s*(date|title)(?::([^}]*))?\s*\}\}", fill, text)


def _create_folders(vault: Path, interface: Interface | None, root: str, display: str) -> list[str]:
    """The account's index note and inbox folder, each only if missing;
    returns the vault paths it created. Safe to rerun after a crash."""
    created = []
    note = vault / root / display / f"{display}.md"
    if not note.exists():
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(_project_note(vault, interface, display), encoding="utf-8", newline="\n")
        created.append(note.relative_to(vault).as_posix())
    inbox = vault / "00-Inbox" / display
    if not inbox.exists():
        inbox.mkdir(parents=True)
        keep = inbox / ".gitkeep"
        keep.write_text("", encoding="utf-8")
        created.append(keep.relative_to(vault).as_posix())
    return created


def scope_add(vault: Path, name: str, config_dir: str | None = None) -> str:
    """Account `<name>` with zone `professional/<name>` (its project and
    inbox folders; read, write, log) and read on `shared/reference`."""
    _require_personal(vault, "change access")
    key = name.lower()
    if not access._NAME.fullmatch(key) or key in access.RESERVED_ACCOUNT_IDS or key == PERSONAL:
        raise AccessCliError(
            f"Name {name!r} gives the account ID {key!r}; IDs are lowercase ASCII letters, digits "
            f"and '-', and not personal, {', '.join(sorted(access.RESERVED_ACCOUNT_IDS))}. Pick another name."
        )
    read, data = _live(vault)
    text = read.text
    interface = _interface(vault)
    root = _projects_root(interface)
    zones = data.get("zones") or {}
    zone_id = f"professional/{key}"
    notes = [f"{root}/{name}", f"00-Inbox/{name}"]
    existing = zones.get(zone_id)
    zone_notes = list(existing.get("notes", [])) if isinstance(existing, dict) else notes
    ours = zone_notes == notes
    if key in (data.get("accounts") or {}):
        created = _create_folders(vault, interface, root, name) if ours else []
        if not created:
            return f"Account '{key}' already exists."
        return f"Account '{key}' already exists; finished its folders. Created {', '.join(created)}."
    if existing is None:
        text = set_table(text, ("zones", zone_id), {"notes": notes})
    if "shared/reference" not in zones:
        text = set_table(text, ("zones", "shared/reference"), {"notes": ["Memory/writing.md", "Templates"]})
    folder = config_dir or f"~/.claude-{key}/.claude"
    text = set_table(text, ("accounts", key), {
        "config_dir": folder,
        "grants": [{"zone": zone_id, "allow": list(ACTIONS)}, {"zone": "shared/reference", "allow": ["read"]}],
    })
    access_plan.write_manifest(vault, text, read.digest)
    adopted = ours and (vault / root / name / f"{name}.md").exists()
    created = _create_folders(vault, interface, root, name) if ours else []
    return _text(
        f"Added account '{key}' with zone {zone_id} ({', '.join(zone_notes)}) and read on shared/reference; "
        f"config_dir {folder}.",
        *([f"Adopted the existing {root}/{name} folder; its notes are unchanged."] if adopted else []),
        *(["Created " + ", ".join(created) + "."] if created else []),
        f"Next: run `erudition access approve`, then `erudition bootstrap --scope {key}` on each machine.",
    )


def _touched_names(text: str) -> list[str]:
    value = parse_frontmatter(text)[0].get("touched_by")
    if isinstance(value, list):
        return [str(v) for v in value]
    return [value] if isinstance(value, str) and value else []


def _touched(vault: Path) -> Iterator[tuple[str, list[str]]]:
    """(vault path, `touched_by` names) of every readable `.md` file outside
    dot folders that is not a link."""
    for rel, _stem in access._notes(vault):
        if not (vault / rel).is_symlink():
            try:
                text = (vault / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            yield rel, _touched_names(text)


def _inside(path: Path, folder: Path) -> bool:
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def _need_interface(vault: Path) -> Interface:
    interface = _interface(vault)
    if interface is None:
        raise AccessCliError("Refused: the vault declares no note interface, so its Daily notes can't be read.")
    return interface


def export_log_lines(vault: Path, interface: Interface, zone: access.ZoneSpec) -> list[logline.LogEntry]:
    """Every `## Log` line about a project whose note is in the zone, oldest first."""
    projects = {Path(n).stem for n in access._project_notes(vault, _projects_root(interface))
                if any(path_under(n, entry) for entry in zone.notes)}
    return logline.read_log_lines(vault, interface, projects, None, "oldest") if projects else []


def export(vault: Path, zone: str, out: Path) -> str:
    """The zone's notes, its projects' Log lines, and every note an account
    granted on the zone touched, copied to `out` outside the vault. A note
    another non-personal zone claims is never copied."""
    _require_personal(vault, "export access")
    table = Vault(vault).manifest.access
    if zone not in table.zones:
        raise AccessCliError(f"Unknown zone {zone!r}. Known zones: {_list(sorted(table.zones))}")
    spec = table.zones[zone]
    out = out.expanduser()
    if _inside(out, vault):
        raise AccessCliError(f"Refused: {out} is inside the vault; export somewhere else.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise AccessCliError(f"Refused: {out} exists and is not an empty folder.")
    interface = _need_interface(vault)
    granted = {a.id for a in table.accounts.values() if a.has_grant_on(zone)}
    copies = {p.relative_to(vault).as_posix(): p for p in _files_under(vault, spec.notes)}
    touched = 0
    for rel, names in _touched(vault):
        if rel not in copies and granted & set(names) and access.zone_of(table, rel) in (PERSONAL, zone):
            copies[rel] = vault / rel
            touched += 1
    out.mkdir(parents=True, exist_ok=True)
    for rel, source in sorted(copies.items()):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    entries = export_log_lines(vault, interface, spec)
    log = [f"# {spec.label}: Log", ""]
    for month, items in itertools.groupby(entries, lambda item: f"{item.date:%Y-%m}"):
        log += ["", f"## {month}", "", *(f"{item.line} ({item.date.isoformat()})" for item in items)]
    if not entries:
        log.append("No Log lines for this zone.")
    (out / "Log.md").write_text("\n".join(log).strip() + "\n", encoding="utf-8", newline="\n")
    readme = [
        f"# Zone export: {zone}",
        "",
        f"- Exported: {dt.date.today().isoformat()}",
        f"- From vault: {vault.name}",
        f"- Notes: {_list(spec.notes)}",
        f"- Files copied: {len(copies)} ({touched} touched by {', '.join(sorted(granted)) or 'no account'})",
        f"- Log lines: {len(entries)} (in Log.md)",
    ]
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8", newline="\n")
    return _text(f"Exported {zone} to {out}: {len(copies)} file(s), {len(entries)} Log line(s), README.md.")


def _tagged(line: str, account_id: str) -> bool:
    match = re.search(r"\((?P<tag>[^()]+)\)(?:\s+\^[A-Za-z0-9-]+)?\s*$", line.rstrip())
    return match is not None and logline.split_source(match.group("tag"))[1] == account_id


def _first_approval(vault: Path) -> dt.date | None:
    """The date `System/access.lock` was first committed, else its
    `approved_at`, else None."""
    added = git_output(vault, "log", "--diff-filter=A", "--format=%aI", "--", access.LOCK_PATH)
    stamps = (added or "").split()
    if stamps:
        return dt.datetime.fromisoformat(stamps[-1]).date()
    try:
        head = tomllib.loads((vault / access.LOCK_PATH).read_text(encoding="utf-8"))
        stamp = dt.datetime.strptime(str(head["approved_at"]), "%Y-%m-%dT%H:%M:%SZ")
        return stamp.replace(tzinfo=dt.timezone.utc).astimezone().date()
    except (OSError, KeyError, ValueError, tomllib.TOMLDecodeError):
        return None


def _drop_name(text: str, account_id: str) -> str:
    """`text` with `account_id` gone from its frontmatter's `touched_by`."""
    rows = text.split("\n")
    if not rows or rows[0].strip() != "---":
        return text
    end = next((i for i in range(1, len(rows)) if rows[i].strip() in ("---", "...")), None)
    for i in range(1, end or 0):
        if not re.match(r"touched_by\s*:", rows[i]):
            continue
        stop = i + 1
        while stop < (end or 0) and (rows[stop][:1] in (" ", "\t") or rows[stop].lstrip().startswith("-")):
            stop += 1
        left = sorted(n for n in _touched_names(text) if n != account_id)
        rows[i:stop] = [f"touched_by: [{', '.join(left)}]"] if left else []
        return "\n".join(rows)
    return text


def purge(vault: Path, account: str, apply: bool = False, yes: bool = False, ask: Ask = input) -> str:
    """What `account` left in the vault: its tagged Log lines, the notes it
    touched, and the untagged pre-v6 lines it may have written. `apply`
    removes the tagged lines and the account from `touched_by`; notes are
    listed, never deleted."""
    _require_personal(vault, "purge access")
    if account == PERSONAL:
        raise AccessCliError("The personal account's lines and notes are the vault itself; nothing to purge.")
    table = Vault(vault).manifest.access
    interface = _need_interface(vault)
    first = _first_approval(vault)
    spec = table.accounts.get(account)
    zone_notes = [entry for g in (spec.grants if spec else ()) for entry in table.zones[g.zone].notes]
    projects = {Path(n).stem.casefold() for n in access._project_notes(vault, _projects_root(interface))
                if any(path_under(n, entry) for entry in zone_notes)}
    lines: dict[str, list[str]] = {}
    untagged = 0
    for day, rel in logline._dailies(vault, interface, None, dt.date.today()):
        rows = dailynote.read((vault / rel))[0].split("\n")
        for name in ("Log", dailynote.PENDING):
            span = dailynote.section(rows, name)
            if span is None:
                continue
            for i in range(span[0] + 1, span[1]):
                if _tagged(rows[i], account):
                    lines.setdefault(rel, []).append(rows[i].strip())
                elif name == "Log" and first is not None and day < first:
                    match = re.match(r"^- \[\[([^\]|#]+)", rows[i])
                    if match and match.group(1).strip().casefold() in projects:
                        untagged += 1
    notes = {rel: names for rel, names in _touched(vault) if account in names}
    only = sorted(rel for rel, names in notes.items() if set(names) == {account})
    count = sum(len(v) for v in lines.values())
    when = first.isoformat() if first else "the first approval (no lock found)"
    report = [
        f"Purge report for {account}:",
        f"Tagged Log lines: {count}",
        *(f"  {rel}: {line}" for rel, found in sorted(lines.items()) for line in found),
        f"Notes it touched: {len(notes)}",
        *(f"  {rel}" for rel in sorted(notes)),
        f"Touched only by {account}: {len(only)}",
        *(f"  {rel}" for rel in only),
        f"Untagged Log lines on its projects before {when}: {untagged} (written before v6; can't be attributed)",
    ]
    if not apply:
        report.append("Nothing changed; rerun with --apply to remove the tagged lines and the touched_by entries.")
        return _text(*report)
    _say(*report)
    if not _confirm([f"Remove {count} line(s) and {account} from {len(notes)} note(s)?"], yes, ask):
        raise AccessCliError("Not purged; nothing changed.")
    with logline.vault_lock(vault):
        for rel in lines:
            target = vault / rel
            text, newline = dailynote.read(target)
            rows = text.split("\n")
            tagged = {i for name in ("Log", dailynote.PENDING) if (span := dailynote.section(rows, name))
                      for i in range(span[0] + 1, span[1]) if _tagged(rows[i], account)}
            kept = [row for i, row in enumerate(rows) if i not in tagged]
            dailynote.write_atomic(vault, target, "\n".join(dailynote.drop_empty_pending(kept)).replace("\n", newline),
                                   newline="")
        for rel in notes:
            target = vault / rel
            text, newline = dailynote.read(target)
            dailynote.write_atomic(vault, target, _drop_name(text, account).replace("\n", newline), newline="")
    return f"Purged {account}: removed {count} Log line(s); dropped it from touched_by in {len(notes)} note(s); no note deleted."


Commands = Mapping[str, tuple[Callable[..., str], str, str]]
_FLAG = {"action": "store_true"}
_MANY = {"nargs": "*", "default": []}
_OPTIONS: dict[str, dict] = {
    "--vault": {"help": "the vault (default: the configured one)"},
    "--path": {"help": "the full decision for read, write and log on this vault path"},
    "--yes": _FLAG,
    "--apply": _FLAG,
    "--allow-missing": {**_FLAG, "help": "also take a folder that isn't there"},
    "--notes": _MANY,
    "--repos": _MANY,
    "--remotes": _MANY,
    "out": {"type": Path},
    "actions": {"help": "comma-separated: read,write,log"},
    "[actions]": {"nargs": "?"},
}
_ACCESS: Commands = {
    "show": (show, "account --path", "an account's zones, grants, lock status and refusals"),
    "approve": (approve, "--yes", "approve the live access table (writes System/access.lock)"),
    "suggest": (suggest_zone, "zone", "offer the files a shared zone's notes link to that its readers can't read"),
    "export": (export, "zone out", "copy a zone's notes, Log lines and touched notes out of the vault"),
    "purge": (purge, "account --apply --yes", "report (and with --apply remove) what an account left in the vault"),
}
_ZONE: Commands = {
    "add": (zone_add, "zone --label --notes --repos --remotes --allow-missing --yes", "declare a zone (a shared zone is scanned first)"),
    "grant": (zone_grant, "account zone actions --yes", "grant an account actions on a zone"),
    "revoke": (zone_revoke, "account zone [actions]", "revoke an account's actions on a zone (all when none given)"),
}


def run_commands(prog: str, description: str, commands: Commands, options: Mapping[str, dict], argv: list[str],
                 first: str = "") -> int:
    """Parse `argv` as one of `commands` and run it. A command is its
    function, its arguments in order (each after `first`, with the
    `add_argument` keywords `options` holds for it; `[name]` is `name` under
    its own keywords) and its help line. The function gets the vault, then
    every argument by name."""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    sub = parser.add_subparsers(dest="action", required=True)
    for name, (_, arguments, summary) in commands.items():
        p = sub.add_parser(name, help=summary)
        for argument in f"{first} {arguments}".split():
            p.add_argument(argument.strip("[]"), **options.get(argument, {}))
    args = vars(parser.parse_args(argv))
    handler = commands[args.pop("action")][0]
    return _run(lambda vault: handler(vault, **args), args.pop("vault"))


def run(argv: list[str]) -> int:
    return run_commands("erudition access", "See, change, approve, export or purge access.", _ACCESS, _OPTIONS, argv,
                        "--vault")


def run_zone(argv: list[str]) -> int:
    return run_commands("erudition zone", "Add a zone, or grant or revoke one.", _ZONE, _OPTIONS, argv, "--vault")


_SCOPE: Commands = {
    "add": (scope_add, "name --config-dir --vault", "add an account with its own professional zone and folders"),
    "show": (lambda vault, name: show(vault, name), "name --vault", "alias of `erudition access show <name>`"),
    "export": (
        lambda vault, name, out: export(vault, f"professional/{name}", out),
        "name --out --vault",
        "alias of `erudition access export professional/<name> <out>`",
    ),
}


def run_scope(argv: list[str]) -> int:
    """`erudition scope`, the v5 commands kept as aliases: `add` is
    `scope_add`, `show` is `erudition access show <name>`, `export` is
    `erudition access export professional/<name> <out>`."""
    options: dict[str, dict] = {"--config-dir": {"help": "its Claude config folder (default ~/.claude-<name>/.claude)"},
                                "--out": {"required": True, "type": Path}}
    return run_commands("erudition scope", "Add, show or export an account (aliases of `erudition access`).", _SCOPE,
                        options, argv)


def _configured_vault() -> Path:
    """The one a command is about that names none. A session can write an
    `erudition.toml` into its repo: that one's vault counts only where the
    machine has no other."""
    here = config.from_working_folder().vault_path
    try:
        machines = config.configured_vault_path()
    except (config.EruditionConfigError, ValueError) as exc:
        raise AccessCliError(f"This machine's own vault can't be told ({exc}); say which one you mean with --vault.") from exc
    if machines is not None and not access.same_folder(here, machines):
        raise AccessCliError(f"The erudition.toml in this folder names another vault ({here}) than this machine's "
                             f"({machines}); say which one you mean with --vault.")
    return here


def _run(dispatch: Callable[[Path], str], vault_arg: str | None) -> int:
    """What `dispatch` says, or in its place why it couldn't be done. An
    OSError's own text names the file, as one that another program holds. The
    lines of an answer are `_text`'s, those of a refusal `AccessCliError`'s."""
    vault = Path()
    try:
        vault = Path(vault_arg).expanduser().resolve() if vault_arg else _configured_vault()
        _say(*dispatch(vault).split("\n"))
    except AccessCliError as exc:
        _say(*str(exc).split("\n"))
        return exc.code
    except (ManifestError, InterfaceError, config.EruditionConfigError, OSError) as exc:
        _say(str(exc))
        return 1
    except UnicodeError as exc:
        _say(denyrules.not_utf8(vault, exc))
        return 1
    return 0
