# 01 door: what the page (06) builds on

The code is `erudition/door.py` (the switch, pairings, codes, asking another machine), `erudition/tailscale.py` and the routes in `erudition/ui.py`. The answers shown below come from two running servers.

- **Host**: the machine whose page is opened. **Visitor**: the machine the person sits at.
- **Page's port**: `http://127.0.0.1:21600–21699`, as today. **Door**: `https://<host>.<tailnet>.ts.net:21700–21799`.

## Released or not

`door.RELEASED` is `False`. Until it is `True`:

- every `/api/machines/*` answers 403 `{"error": "This version can't open its page to your other machines yet.", "reason": "unreleased"}`, for each login;
- the rail's rows say `has_page: false, paired: false`.

So a page that draws the switch only when `/api/machines/state` answers 200 draws nothing before the release. The two servers below turn it on for themselves.

## Routes of the page's port

All are `POST` with a JSON body and the tab's key, as every other route (`call` for what a person did, `read` for `state`). At the door each of them, and any other path under `/api/machines/`, is refused as "only here" (see below).

"May change" is who may change access: a personal login, on a server that the personal account started, not in a tab beside another account's thread. Anyone else gets 403 `{"error": "Only the personal account changes this, in a page of its own server."}` without a `reason`, but for `state` and `open`, which each login may ask.

### `/api/machines/state` `{}`

For a login that may change:

| key | value |
|---|---|
| `may_change` | `true` |
| `on` | whether the page is open to other machines, as the switch's file says |
| `address` | the door's address while `on`, else `null` |
| `trouble` | a sentence about what stands against it now, or `null`. It can be there while `on` is true (Tailscale stopped after the switch was turned on) and while it is false (an entry that Tailscale didn't take back, a broken file) |
| `cannot` | a sentence when turning it on would fail because no other machine would learn the address (no git sync, a machine the manifest doesn't list), or `null` |
| `code` | what became of the last code of this server, or `null`: `{"state", "by", "left"}` |
| `paired` | one for each paired machine: `{"id", "name", "since", "used", "ends"}`; the last three are days (`2026-03-09`, UTC) |

`code.state` is `open`, `used` (`by` names the machine), `late` (ten minutes are over) or `tries` (five wrong tries, or five proofs asked for). `left` is the seconds it has left, with a fraction, 0 once it is over. The code's text is never in here. `null` also after the switch was turned off and after the server ended: a code lives in the server's memory.

`paired` lists what is paired *with* this machine (who may open its page), also while the switch is off. Which machines this one may open is in the rail's rows.

For any other login: `{"may_change": false, "on", "paired": [{"name"}]}`, and of the machines only those its own account is used on. No address, no code, no day of last use.

### `/api/machines/switch` `{"on": true | false}`

Answers `state`, plus `why`: `null`, or the sentence that says why it couldn't be done or what is left to do. 400 when `on` isn't a bool.

- Turning on asks Tailscale several things, 5 s each at most and 20 s for the entry: "Turning on…" can stand for that long. When it fails and the switch was off before, `on` is false and nothing is half on. When it was on already, `on` stays true, and `why` is what to show: the machine goes on looking on its own, and `trouble` says how that stands.
- Turning off closes the door at once. `on` is then false even when `why` says that Tailscale's entry is still there. It ends the logins of every tab on another machine for good, also when it is turned on again right after. The pairings stay.

The sentences `why` can be, all ready to be shown as they are (`erudition/door.py`, `erudition/tailscale.py`, `health.why_unheard`): Tailscale isn't installed, isn't running, gave no answer, needs an administrator, belongs to a tag; Serve isn't enabled; the tailnet has no HTTPS names; none of the hundred ports is free; the vault isn't synced or the machine isn't listed; the file is held.

### `/api/machines/code` `{}`

`{"code": "CVBHCQUZ", "seconds": 600, "why": null}`, or `{"code": null, "seconds": 0, "why": "This machine's page isn't open to your other machines. Turn that on first."}`.

Eight signs of `ABCDEFGHJKMNPQRSTUVWXYZ23456789`. It is told this once: a tab that was reloaded knows from `state` that a code is `open`, and not which. A new one ends the one before.

### `/api/machines/remove` `{"id"}`

`id` as in `paired`. Answers `state`. An `id` that isn't there changes nothing. The removed machine's tabs end at their next question.

### `/api/machines/pair` `{"machine", "code"}`

At the visitor. `machine` is the row's `name`. The code may be typed with spaces, hyphens and small letters. An empty one is 400.

`{"reason": null, "detail": null}` when it is paired, else:

| `reason` | what it means |
|---|---|
| `wrong` | not the code that is shown there. Text that can't be a code (length, signs) is `wrong` too, without asking the host |
| `none` | the host shows no code |
| `used` | another machine used it, or this one already did |
| `late` | the ten minutes are over |
| `tries` | the host ended it: the fifth try does |
| `here`, `off`, `stopped`, `away`, `other` | as for `open` |

A code that was typed wrong is never sent. The host counts it as one of five all the same, since each proof it gives can be taken along to guess the code from; the fifth ends the code. So after `wrong` the person can try three more times.

### `/api/machines/open` `{"machine"}`

`{"link": "https://…/#login=…", "reason": null, "detail": null}`. The link is good once and for 60 s: go there at once, and never draw or keep it.

| `reason` | cause |
|---|---|
| `here` | Tailscale isn't running here, or gives no answer |
| `off` | nothing listens there, or the machine's file names no address |
| `stopped` | Tailscale answers there, and Erudition's server doesn't |
| `away` | the machine can't be reached, or has no such name |
| `unpaired` | not paired from here, or the host knows the pairing no more. The visitor has then forgotten it too: the row's `paired` turns false |
| `account` | the host's approved access doesn't name this account |
| `other` | anything else |

`detail` is a sentence for the personal account, `null` for a work login, and `null` where there is nothing to add to the reason. Expect one with `here` and `other`.

It takes 6 s at most. A click asks the network, so the row says "Opening <name>…" first.

Refusals: 403 with `reason: "thread"` in a tab that belongs to a thread (each account; `/api/login` and the page's state already say whether it does); 404 "There's no such machine." for a name the login doesn't know of, and for this machine's own.

After an opening the visitor's server stays up without a tab, as one in the background does, so that Back finds it.

## What isn't there: a topic to follow

`/api/changes` knows no topic for the switch, the code or the paired machines, since it is asked at the door too. A tab that shows them asks `/api/machines/state` again itself: when it opens, after each action, and while a code is open (Settings already asks `/api/look` every 5 s in the same way, `LOOK_MS` in `settings.js`). `state` reads one file and asks Tailscale nothing, so it is cheap.

The rail's rows are in the Home document and are followed as today: a new pairing here and a machine file that a sync brought both change it.

## The rail's rows

`rail.machines` of `/api/home`, as today, and in the row of each **other** machine:

- `has_page`: whether its file says that its page is open to its owner's other machines;
- `paired`: whether this machine can open it (it has a secret for it).

This machine's own row has neither key. No page is told an address.

| `has_page` | `paired` | draw |
|---|---|---|
| true | true | a link |
| true | false | text; "Enter a code" in Settings |
| false | true | text; it was turned off there, or hasn't synced |
| false | false | text |

At the door these are the *host's* rows: what the host may open, which isn't offered there.

## On another machine's page

**`elsewhere`** is in the answer of `/api/login` (`{"key", "thread", "elsewhere"}`) and of `/api/look`, and in no document. `null` at the page's own port. At the door:

```json
{"host": "my-laptop", "visitor": "desk-pc", "page": "http://127.0.0.1:21631/", "vault": "my-vault"}
```

- `host`: whose page this is. `visitor`: the machine the person sits at.
- `page`: the visitor's own page, for "Back to <visitor>". The host has checked that it is `http://127.0.0.1:<21600–21699>/` and nothing more.
- `vault`: the name of the visitor's vault folder, for `obsidian://open?vault=…`. It holds no path.

After a reload `/api/look` says it again. `/api/hello` works there as at the page's port, with the door's address in the proof.

**Refused as "only here":** 403 `{"error": "Do this at my-laptop.", "reason": "elsewhere"}` for `/control/*`, everything under the access prefix, `/api/upgrade`, `/api/machines/*`, `/api/sync` with `push_access`, and any route that is in none of the three lists in `ui.py`.

**The login ends** (403 with `reason: "login"`) at the next question after the pairing was removed or the switch turned off, and after seven days; `reason: "access"` when the account lost its access. The sentence in it is the one of today ("Run `erudition ui` again"), so the page brings its own.

**The door itself refuses or is gone:** a request that doesn't come from the owner through Tailscale gets 403 with a small HTML page, for each path alike. After the switch was turned off nothing listens, so `fetch` throws. A page whose server ended gets 502 without JSON from Tailscale. The page can't rely on a JSON body in a refusal there.

## Routes of the door only

`/door/pair` and `/door/open` are asked by the other machine's server, never by a page. At the page's port they are 404 with a tab's key, and 403 with `reason: "login"` without one, as every route there. What is said there is in `Host.asked_to_pair` and `Host.asked_to_open`.

## Two servers with the stand-in between them

`tests/ui_world.py` has the world: `Machines` is `my-laptop` and `desk-pc` with a vault and a home each, and a made-up tailnet with a TLS relay that does to the headers what `tailscale serve` does. Nothing calls the real `tailscale`. This ran as a test with headless Chromium, there and back:

```python
vault = ui_world.build(tmp, monkeypatch)          # scripts/ui_check.py: `Env()` for monkeypatch
two = ui_world.Machines(tmp, vault, pages=range(first, first + 40), doors=range(first + 40, first + 90))
for name, its_vault in two.vaults.items():        # a machine is known to an account by its doctor's result
    monkeypatch.setenv("ERUDITION_HOST", name)
    ui_world.doctor_result(its_vault, [ui_world.check("vault", "ok", "")])

links = {}
for name in two.vaults:
    process = subprocess.Popen([sys.executable, "-c", ui_world.SERVES, "--no-open"], stdout=subprocess.PIPE, text=True,
                               env={**two.environment(name), "UI_WORLD_CLOCK": "1"})
    links[name] = next(line.strip() for line in process.stdout if line.startswith("http://"))

browser = playwright.chromium.launch(args=[f"--host-resolver-rules={two.tailnet.browser_rules}"])
context = browser.new_context(ignore_https_errors=True, timezone_id="Europe/Paris")
context.clock.install(time=ui_world.NOW)
```

Then, with a page open at each link: `switch {"on": true}` at `my-laptop`, `two.sync()`, `code` there, `pair` at `desk-pc`, `open` at `desk-pc`, and `page.goto(link)`.

- `first`: ports of the run's own, as `own_ports()` in `scripts/ui_check.py` finds them. The hundred it reserves are enough for both ranges.
- `two.sync()` stands for git: call it after the switch was turned on or off, else the other machine doesn't know.
- `two.environment(name, ".claude-acme")` starts the server, or gets a link, as the work account. For a work login write a doctor result for that account as well, on both machines (the fixture `machines` in `tests/test_ui_accounts.py` does).
- `released=False` in `Machines` shows the page as it is before the release.
- The `Site` helper of `ui_check.py` starts its server with `CHILD`; for these two it needs `SERVES` and the environment above. Its rule that no request leaves the page's own origin holds on each side for itself.
- The clock is moved for the documents. The pairings' days are the real ones, since logins and pairings are timed by the system's clock.
- `PLAYWRIGHT_BROWSERS_PATH` has to name the installed browsers once `HOME` is a temp folder and Playwright starts after that.

To play a reason at `desk-pc` (`laptop, desk = two.tailnet.machine("my-laptop"), two.tailnet.machine("desk-pc")`):

| reason | how |
|---|---|
| `here` | `desk.becomes(backend="Stopped")` |
| `off` | the switch off at the host, with or without `two.sync()` |
| `stopped` | kill the host's process |
| `away` | `laptop.becomes(online=False)`; it takes the 5 s |
| `unpaired` | `remove` at the host |
| `account` | an account that the host's lock doesn't name |
| `other` | `ui_world.with_page(two.vaults["desk-pc"], "my-laptop", "https://my-laptop.tail9999.ts.net:21712")` |

`test_why_another_machines_page_didnt_open` in `tests/test_ui_accounts.py` plays all seven.
