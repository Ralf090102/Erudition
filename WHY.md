# Why Erudition Works This Way

This isn't the README. The [README](./README.md) tells you what Erudition does and how to install it. This is the other document, the one that explains why it's built the way it is, and just as importantly, why it isn't built several other, more obvious ways.

None of the individual pieces here are hard to build. A vault of markdown files, four MCP tools, a taxonomy. What's harder is deciding what *not* to build, and being honest about why, instead of quietly reaching for the more familiar option (a database) the moment things get inconvenient. This document is that reasoning, written down, so it can be checked rather than taken on faith.

## The bet: markdown, not a database

Claude Code's built-in memory is local to one machine and opaque, you can't casually open it, read it, or edit it by hand. That's the immediate problem Erudition solves. But there's a second, less obvious problem underneath it: almost every comparable memory tool for AI agents, once you look past the pitch, stores its actual data in a database (SQLite, usually) and treats markdown, if it's supported at all, as an export format. Something you can generate a copy of, not something you actually live in.

Erudition inverts that. The markdown vault is the only copy. There's no SQLite file underneath it holding the "real" data while the markdown gets regenerated on request. If you open a note in Obsidian, or `cat` it in a terminal, or read it through any plain-text editor on any machine, you're looking at the actual source of truth, not a snapshot of one.

The trade-off is real, and worth stating plainly: a database gives you locking, transactions, and fast structured queries essentially for free. Flat files give you none of that. What you get instead is a memory store that survives the tool. If Erudition disappears tomorrow, your memory doesn't; it's just a folder of text files, readable by literally anything, portable across machines by nothing more exotic than `git clone`. That property doesn't show up in a feature comparison table, but it's the actual bet this project is making.

## A taxonomy, not a junk drawer

Untyped memory degrades. Not immediately, but a folder of "notes I told the agent to remember" grows into an undifferentiated pile where a fact about how you like your commit messages formatted sits next to a fact about a specific project's deadline sits next to a pointer to where your team tracks bugs. An agent reading all of that has no way to know which facts are durable preferences and which are context that expired months ago.

Erudition's default taxonomy, four types, is an attempt to make that distinction structural instead of something you have to remember to maintain by discipline alone:

- **user** facts are about who you are, stable across every project.
- **feedback** facts are corrections and confirmed approaches, the record of "we tried X, it broke Y" so it doesn't get re-litigated.
- **project** facts are the why behind current work, the context that isn't visible in code or git history alone.
- **reference** facts are pointers to where information actually lives elsewhere, not copies of that information.

These four aren't sacred. A vault can define its own taxonomy entirely, the tool enforces whatever schema you give it, not this specific one. What matters isn't the exact four labels, it's that memory has *a* schema at all, one an agent can validate against instead of writing freeform text into a folder and hoping it stays organized.

## What's deliberately not here

Several comparable tools build memory decay, typed relationship graphs, or belief-confidence scoring on top of their database storage. Erudition doesn't have any of that, and the omission is a decision, not an oversight.

That kind of state, a decay timestamp, a typed edge between two memories, doesn't exist in plain markdown. Supporting it would mean one of two things: writing machine-maintained bookkeeping into note frontmatter on every update (which reintroduces the exact concurrent-write problems a database exists to solve, and clutters files that are supposed to stay human-readable), or quietly standing up a database alongside the vault to hold that state, at which point the vault stops being the source of truth and becomes a cache of one.

There's also a simpler reason: decay and continuous background-write patterns solve a problem that autonomous, hook-driven, always-on agents have. A single person editing a vault by hand, with an agent writing to it occasionally during a session, doesn't have that problem yet. Building for it now would be building for a usage pattern that doesn't exist, on the theory that it might someday. Maybe it will. That's a reason to revisit the decision later, under real evidence, not a reason to build it preemptively today.

## Write safety: durability, not locking

Flat files have no locking. If two writers, a human editing in Obsidian, an agent mid-session, two agent sessions pointed at the same vault, touch the same note within moments of each other, the later write wins and the earlier one is just gone. No merge, no conflict marker, no error.

Closing that gap completely means row-level locking, which means becoming a database, which is exactly the trade this whole project exists to avoid. So Erudition doesn't try to prevent the collision. It tries to make sure the collision is never silent and never unrecoverable instead. An optional, off-by-default setting commits every write to git with a distinct, identifiable message, so a clobbered note is always one `git log` away from being restored, rather than gone with no trace. Every write-shaped tool also supports a dry-run mode that shows you a diff before anything touches disk, for the cases where "let me see what this would do first" is what you actually want, which is a different problem from "recover what already happened" and gets a different, deliberately separate answer.

The result is a documented, permanent assumption: one active writer at a time. Not a bug, not a v1 limitation waiting on a future release to fix. If you run multiple agent sessions against the same vault concurrently, that assumption is the thing you're pushing against, and it's worth knowing that going in.

## Search: a measured gate, and then a reason that wasn't performance

Erudition's search started as a linear scan across every note in the vault, deliberately. "Vault size or query frequency makes the scan noticeably slow" is a bad reason to build an index on its own, because nothing measures "noticeably." So instead of building an index ahead of any evidence it was needed, search timed itself first: cross a threshold, and the result included a plain note saying so. That turned a vague feeling into a number, and the number never fired. The vault stayed small enough that the linear scan was never actually the bottleneck.

The index still got built anyway, ahead of that gate, and it's worth being honest about why rather than quietly acting like the gate never existed. The trigger wasn't performance. It was a second, independent piece of evidence: two features worth having eventually, reconsolidation (editing a stored fact in place instead of just appending a correction next to it) and correction-to-skill promotion (noticing a pattern across several corrections and turning it into something more durable), both need some way to find related memories, not just the vault growing slow. "Build FTS because the vault might get slow someday" was correctly rejected. "Build FTS because two already-agreed-worth-having features are blocked without it" is a different argument, and it's the one that actually won.

So Erudition now runs on a rebuildable SQLite FTS5 index (stdlib `sqlite3`, no new dependency), layered on top of the vault as a disposable cache at `{vault}/.erudition/`, never a second source of truth. It self-heals via a cheap mtime scan on every search, so a hand-edit in Obsidian or a `git checkout` outside Erudition's own write path is picked up automatically, not silently stale. If the local SQLite build doesn't have FTS5 compiled in, search falls back to the original linear scan rather than erroring. The trade-off worth flagging: FTS5 matching is token-based, not raw substring, so `wid*` matches "widgets" the way the old scan's `idget` mid-word match no longer does. That's a real behavior change, not a pure upgrade, and it's documented as one in the README rather than shipped quietly.

The point of writing this down isn't the index itself, it's the reversal. The original "not preemptively, wait for a measured signal" reasoning wasn't wrong given what was known at the time; the vault genuinely wasn't slow. What changed was new information, a dependency from a different, already-agreed-on feature, not a case of the earlier discipline being abandoned under impatience. Revisiting a decision under real evidence and saying so plainly is the thing this document keeps trying to model; quietly reversing course without noting it would be the failure mode it exists to avoid.

## What Erudition isn't trying to be

It's not a hosted product, there's no server to run beyond the one on your own machine. It's not a "chat with your notes" retrieval plugin, that's a different, already well-served category, and Erudition is specifically about agent memory, what should persist across sessions, not general document search. And it's not trying to become a replacement for the agent it plugs into. It would be technically possible to build a full custom agent application with this memory layer built in, but doing that trades a small, focused tool that rides on top of whatever agent runtime you already use for a competing runtime that has to keep pace with that ecosystem's own release velocity. That's a different, much bigger project, and if it's ever worth building, it should be built separately, consuming this one as a dependency, not as a merge into it.

## Where this actually stands

None of this is presented as a finished, proven architecture. It's the record of real decisions made under real constraints, most of them made by checking a premise against reality (how big is the vault, actually? how slow is the scan, actually?) rather than debating it in the abstract. Some of these calls will turn out wrong as real use accumulates, and the honest plan for that is the same one this document is trying to model: revisit under evidence, say plainly when something changes, and don't quietly paper over a reversal.

If you use Erudition, this is what you're actually adopting: not just four, now eight, tools, but a taxonomy and a set of trade-offs you're free to disagree with. If you don't use it but the reasoning is useful to you anyway, that's a fine outcome too. The pattern was always more of the point than the code.
