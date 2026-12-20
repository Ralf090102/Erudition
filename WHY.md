# Why Erudition Works This Way

The [README](./README.md) covers what Erudition does and how to install it. This is the shorter answer to a different question: why build it this way, and why not the more obvious alternatives.

## Markdown, not a database

Almost every comparable agent-memory tool stores its real data in SQLite (or similar) and treats markdown, if it supports it at all, as an export format, something you can generate a copy of, not something you live in.

Erudition inverts that. The vault is the only copy. Open a note in Obsidian, `cat` it in a terminal, read it in any plain-text editor, and you're looking at the actual source of truth, not a snapshot.

The trade-off: a database gives you locking, transactions, and fast structured queries for free. Flat files give you none of that. What you get instead is a memory store that survives the tool, a folder of plain text, portable across machines by nothing more exotic than `git clone`.

## A taxonomy, not a junk drawer

Untyped memory degrades: a preference about commit-message formatting ends up sitting next to a project deadline next to a pointer to a bug tracker, with no way for an agent to tell durable preference from expired context.

Erudition's default taxonomy makes that distinction structural:

- **user** — who you are, stable across every project
- **feedback** — corrections and confirmed approaches, so a mistake doesn't get repeated
- **project** — the *why* behind current work, not visible in code or git history alone
- **reference** — pointers to where information actually lives, not copies of it

None of this is fixed. A vault can define its own taxonomy entirely; the tool enforces whatever schema it's given. What matters is that memory has *a* schema, not these specific four labels.

## What's deliberately left out

No decay, no typed relationship graphs, no belief-confidence scoring, unlike several comparable tools. That state doesn't exist in plain markdown: supporting it means either writing machine-maintained bookkeeping into note frontmatter on every update (reintroducing the concurrent-write problems a database exists to solve) or quietly standing up a database alongside the vault, at which point the vault stops being the source of truth.

These features also solve a problem, autonomous agents writing continuously in the background, that doesn't match Erudition's actual usage pattern: a person editing a vault by hand, with an agent writing occasionally during a session.

## Write safety: durability, not locking

Flat files have no locking. Erudition's own writers share one lock file per vault (`.erudition/log.lock`, held from read to write), so they never lose each other's update; but a human in Obsidian or obsidian-git can't take it, and if one of them touches the same note within moments of an Erudition write, the later write wins silently, no merge, no conflict marker.

Closing that gap for every editor means row-level locking, which means becoming a database. So Erudition doesn't try to prevent the collision, it makes sure the collision is never silent or unrecoverable. An optional, off-by-default setting commits every write to git with a distinct message, so a clobbered note is one `git log` away from recovery. Every write-shaped tool also supports a dry-run mode that previews a change before anything touches disk.

The result is a permanent, documented assumption: one active writer at a time. Not a v1 limitation waiting on a fix.

## Search: an index, kept honest about its trade-offs

Search runs on a rebuildable SQLite FTS5 index (stdlib `sqlite3`, no new dependency), layered on top of the vault as a disposable cache, never a second source of truth. It self-heals via a cheap mtime scan on every search, so a hand-edit made outside Erudition is picked up automatically rather than served stale. If the local SQLite build lacks FTS5, search falls back to a plain linear scan instead of erroring.

Worth flagging plainly: FTS5 matching is token-based, not raw substring. `wid*` matches "widgets"; a bare mid-word `idget` doesn't the way a substring scan would. Real behavior to know about, not a pure upgrade with no trade-off.

## Commit lines: counted once, never recounted

An `auto:git` line could be recomputed from git on every run, but git forgets: a merged branch gets deleted, a rebase replaces commits, a squash merge rewrites a branch into one commit. A recount over whatever exists now goes down when any of that happens. So the digest keeps what it counted (one key per commit, per day, under `.erudition/`) and only adds to it. The key is author date, subject and patch-id, the parts a rebase or cherry-pick keeps. A squash merge is recognised by the subjects GitHub writes into it, offline, rather than by asking GitHub which branch it came from.

## Access: accounts and zones, an allowlist approved into a lock

An account is who is acting (one Claude config folder); a zone is whose data it is (a set of notes and repos). They are separate because they don't line up: a freelance client has data and no Claude seat, and a shared project is open to two accounts at once. A grant names what an account may do on a zone, never what it may not, so a new personal folder stays hidden until somebody adds it to a zone on purpose; a denylist has to grow with every folder and feature, and the first one somebody forgets is a leak. Work accounts read the grants from `System/access.lock`, which only the personal account writes with `erudition access approve`, so an edit to the live manifest (by a work session, a merge or a typo) changes nothing until it is approved. Every check follows the same rule: a path is read only after it passes both as written and with links followed, a refusal or status line is a fixed sentence that never names a zone or a path, and a missing or broken lock makes a work account refuse everything instead of falling back to the whole vault. The guardrail covers accidental exposure through Erudition's own tools, hooks and injected context; a shell that reads files directly is outside it, and the README says so plainly.

### One set of rules, wherever the vault shows

The vault is not only read through its tools. The home screen shows it, and so does an app that keeps every account's conversations side by side, because a conversation quotes the notes it was about. Giving each of those places its own idea of who may see what would mean three lists that drift apart, and adding a company would mean three edits. So the approved grants are the only list. The tools, the page, the deny rules and the filter on threads each ask it one question, whether this account may read this zone, and a new company is one entry in the manifest.

The filter on threads breaks a rule the other hooks keep. They fail open: a broken hook should never stop your work. This one fails closed, and hides the thread, because Claude Code shows the unfiltered answer when a hook fails, and a thread you have to open by hand is a smaller loss than a personal one in a work session. It also treats everything it doesn't recognise as not allowed, since the app it filters changes often and tells nobody.

### Linked notes become grants, not live links

A shared note that links to a personal note looks like an invitation to follow the link. Erudition doesn't let an account read through links, because an account that can write a note could then link itself into any note in the vault. Instead, when a grant widens, approve offers each linked file once, and an accepted offer becomes an ordinary zone change in the manifest: it shows in the approve diff, `access show` lists it, and `zone revoke` or a manifest edit takes it back. Nothing is accepted without a person at a terminal, offers into another client's `professional/*` zone are never made, and a personal file passes the same personal-content scan a new shared zone does.

The lock's format stayed the same for this. Machines upgrade at different times, and a lock written by a newer version that an older one can't read would make every work account on the older machine refuse everything. Suggestions therefore write only what the lock could already express, and CI loads a lock written by the new version in the previous release.

## The page: local, and changing little

Agents do most of the reading and writing in a vault, so the notes are shaped for them, and the person who owns it had no place to see what they did or what was waiting. `erudition ui` is that place. It is a page served from your own machine and gone when you close it, because the vault is already there: a hosted one would need a copy of your notes, an account and a sync.

It shows any note but has no editor, because Obsidian is a better one and a second editor would be one more writer that can overwrite a note. What it changes is small and named exactly: a draft line, one objective, one memory. Each change carries the text the page showed, and is made only if the file still says that. Approving access or fixing a machine stays a command you run yourself, where you see what it does. A login belongs to one tab, not to the browser, because an agent may drive another tab of the same browser.

### A page for each thread

An agent's answer rarely says which notes it worked from, or that its context is nearly full. The thread's page shows both. It takes them from the conversation Claude Code already saves, so the agent reports nothing and can't forget to. The agent is asked for one thing, to open the page, because only it can reach the browser beside its thread. How full a context is counts against the point where threads really compact, since a share of the model's window would look low right before it happens. What depends on Claude Code sits behind one adapter, so another program can be added without touching the page.

The list of what fills a context mixes three kinds of number, and the page marks which is which instead of pretending to one precision. The total at each answer is exact: Claude Code records it. The set-up items are what Claude Code's `/context` reports. Nothing reports how one step's growth divides among the files, results and prompts that came in, so Erudition estimates each from its size and scales the estimates to the step's exact growth; the items then add up to the total `/context` gives, and the page never shows two totals that disagree. Turning a server or skill off writes the account's own settings rather than a repo's: T3 Code runs every thread in a fresh worktree, and a repo's untracked settings file would neither reach the next thread nor stay with one account.

The file that ties a thread to its session can be written by any shell, so it only says where to look. Whose thread it is follows from the account folder the conversation really lies in.

### Only threads that open

Home lists the threads bound to a T3 Code thread and nothing else. A session that never ran in T3 Code has no place the page could send you, and 0.17's list of recent sessions was mostly rows you could read but not open. The binding is also what gives a thread its state. T3 Code knows whether a thread is in a turn or holds a question for you; a transcript can't tell: a long tool call writes nothing for minutes, and bookkeeping writes look like work. So the list is short, and every row in it is current and leads somewhere. Finding an old thread stays with T3 Code, which has search and an archive; the page would only be a second, weaker copy of them.

### The graph leaves out what an account can't read, without a count

A work account's project graph holds only the notes the account may read. A note it may not read isn't drawn as a grey node, and the graph doesn't say "and 2 hidden": a count tells the account that something exists, and how much of it, which is itself something about the vault it wasn't granted. The graph is one more place that shows the vault, so it asks the same `AccountView` the tools do, and the canary sweep holds it to that, as it holds every route. The project note's own text still holds the links it was written with; the graph adds nothing to what the account could already read. The cost is a graph that can look sparser than the note, with nothing to say why.

### Themes hold colours only

A theme is a canvas, an accent and single colours, in JSON. It holds no CSS, fonts, sizes, shapes or layout. The page is read beside a chat at 400 px and in a full window, night and day, by keyboard and with reduced motion, and each of those is checked against one stylesheet. A theme that could change a font size or a corner could break any of them, and no test can see every vault's file. Colours are the part a machine can check: every derived pair is tested for contrast whatever the accent, and the bar's five colours for colour-blind separation, so a vault's theme can't make the page unreadable without the page saying which pair. A theme file is also something a work account may be granted, and a format that can't run or load anything keeps it data. One theme is built in rather than five, because the redesign was drawn for one palette: four more would each need tuning against it, and the format already lets anyone add their own.

### Sync holds what nobody has seen

Notes change from sessions in every repo, so syncing only from the vault's own sessions left machines behind. Now each personal session syncs, which also means a push can happen while nobody is looking at the vault. The access files decide what other accounts may see on every machine, so a change to them waits until a person has seen it, and only the version they saw goes out. A conflict is never resolved by guessing: the merge is undone and a person decides.

## What Erudition isn't trying to be

Not a hosted product, there's no server beyond the one on your own machine. Not a "chat with your notes" retrieval plugin, that's a different category, and Erudition is specifically about agent memory, not general document search. And not a replacement for the agent it plugs into: a full custom agent application built on this memory layer is possible, but that's a different, bigger project, better built separately as something that consumes Erudition, not merged into it.

## Where this stands

Not a finished, proven architecture, a set of decisions made under real constraints, some of which will turn out wrong as real use accumulates. If that happens, the plan is to revisit under evidence and say so plainly. If you use Erudition, this is what you're actually adopting: a taxonomy and a set of trade-offs you're free to disagree with.
