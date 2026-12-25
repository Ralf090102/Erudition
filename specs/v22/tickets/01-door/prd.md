# 01 door

The page's server gets a second entrance, for the owner's other machines. This ticket is the server's half: the switch, the pairing, and what a request from another machine may ask. 06 draws it.

**Not released before the user has seen 01 and 06 together** (plan, "Needed" 4). Merged before that it does nothing: nothing in the page can turn it on.

## Words

The **host** is the machine whose page is opened, the **visitor** the one the person sits at. The **door** is the host's second listener.

## Behaviour

1. **The door is a listener of its own**, on `127.0.0.1` at a port of 21700 to 21799, chosen and kept as the page's port is (`Address`). It is open only while the switch is on. Every request that comes in there counts as another machine's, whatever its headers say, and none that comes in at the page's own port does.
2. **Tailscale carries it.** Turning the switch on runs `tailscale serve --bg --https=<door port> http://127.0.0.1:<door port>`, so the address is `https://<the machine's name in the tailnet>:<door port>`. Turning it off runs the same with `off`. Only an entry of our own port that leads to our own door is ever written or removed; an entry at that port that leads elsewhere means the next port. Turning on fails with a sentence, and leaves nothing half on, when Tailscale isn't installed, isn't running, has no HTTPS names (`CertDomains` empty), wants an administrator, or answers after more than 20 s.
3. **Who gets in at all.** A request at the door is refused with 403 and one fixed sentence, before its path is looked at, unless
   - `Host` is exactly the address's, and on a POST `Origin` is `https://` and the same;
   - `Tailscale-User-Login` is there once and is the login that owns this machine in `tailscale status --json`, read when the switch is turned on and at each start of the server;
   - no `Tailscale-Funnel-Request` header is there.
4. **What it may ask is a list** (D13), kept beside the routes: every route of the server is in exactly one of "at the door too" and "only here", and a test fails on one that is in neither. Only here: `/control/*`, everything under the access prefix, installing and going back (`/api/upgrade`), a sync that pushes access files (`/api/sync` with `push_access`), and rule 5's and 6's routes for the switch, codes and pairings. An "only here" route answers 403 with `{"reason": "elsewhere"}` and "Do this at <host>.".
5. **The switch** is on for the vault on this machine, kept in `.erudition/ui-machines.json` (0600). Only a login that may change access may turn it (`may_change_access`: personal, on a server that the personal account started, at the page's own port). A server started later by whichever account opens the door again when the file says on.
6. **Pairing.**
   - At the host the same login asks for a code: 8 letters and digits without look-alikes, shown once, good for 10 minutes and one use, one code at a time; five wrong tries end it. A code can be asked for only while the switch is on.
   - At the visitor, a login that may change access there sends the host's address and the code to its own server. That server makes a random secret of 256 bits, sends it with the code and its machine name through the door, and keeps it in `.erudition/ui-paired.json` (0600) once the host has said yes. The host keeps a hash of it, the visitor's name, the day it was paired and the day it was last used.
   - The visitor's server only ever connects to an address of the form `https://<name>.<tailnet>.ts.net:<21700–21799>` whose tailnet is its own, checks the certificate as the system does, follows no redirect and gives up after 5 s.
   - It ends 30 days after its last use, when it is removed at the host, or when the visitor is paired anew. Turning the switch off keeps the pairings and closes the door.
   - Accounts aren't paired one by one: a pairing stands for the machine, and the visitor's server names the account (rule 7).
7. **Opening the host's page.** The visitor's page asks its own server to open machine M. That server goes to the door as a tab goes to its server today: first the host proves, for this very address, that it knows the secret's hash (`/api/hello`'s scheme), and only then is the secret sent, with the account of the login that asked. So a program that took the door's port, or passes the question on, never gets the secret, and the hash on the host's disk opens nothing. The host answers with a token as `/api/login` takes, good for 60 s and once. The visitor's server hands the page the address with `#login=<token>`, and says who refused or why nobody answered:
   - `off`: nothing listens there (the switch is off, or Tailscale at the host is without the entry);
   - `stopped`: Tailscale answers and the page's server doesn't (502);
   - `away`: no answer in 5 s, or no such name;
   - `unpaired`: the host doesn't know the pairing any more;
   - `account`: the host's approved access doesn't name this account;
   - `other`: anything else, with the system's words for the personal account only.
8. **A login made at the door** belongs to the door: its key opens nothing at the page's own port and a key from there opens nothing at the door (`KeptLogin.port`). It lives 7 days at most, and ends at its next request when its pairing is removed or has ended, when the switch is off, and as every login does when its account leaves the approved access. It counts as a use of the pairing, written at most once an hour.
9. **What a viewer sees** at the door is what the same account sees at the host's own page: the same views, the same `AccountView`. The page's documents say in addition that this one is seen from elsewhere, the host's name and the visitor's (`/api/home` and the login's answer), so that 06 can draw it.
10. **Life of the server.** While the switch is on, the server doesn't end for want of pages or use, however it was started; Ctrl-C, an upgrade and `/control/stop` still end it. An upgrade that starts it again opens the door again. When the door's port is taken at a start, the next one is taken, our `serve` entry is moved, and the kept address changes; visitors learn it as in rule 11.
11. **Where a visitor finds the address.** The host writes it into its own machine file that the vault syncs (`health.publish`'s summary, a key `page`, there only while the switch is on). `Machines` says of each other machine whether it has an address and whether this machine is paired with it. An older version that reads a file with the key ignores it (tried, not assumed).
12. **The guard** treats `ui-machines.json` and `ui-paired.json` as it does `ui.json` and `ui-logins.json` (`_PAGE_FILES`), and code of a work account that opens the new functions as it does the page's (v21/27).

## States

No Tailscale; Tailscale stopped, or logged out; several vaults on one machine; the switch on and the server started by a work session; a machine renamed in the tailnet; the clock set back; a code typed after 10 minutes; two visitors; the same visitor paired twice; a host with an older version (no `page` key) and a visitor with an older one; the files held by another program on Windows, or cut short (then: closed, and the switch says so).

## Non-goals

Drawing any of it (06); devices that run no Erudition, such as a phone; people other than the owner; a start at login; waking a machine; a relay through one machine to a third.

## Files

**May touch:** `erudition/door.py` (new: the switch, the pairings, the codes, the asking), `erudition/tailscale.py` (new: the only place that runs `tailscale`), `erudition/ui.py`, `erudition/health.py`, `erudition/guard.py` (only `_PAGE_FILES`, `_OF_THE_PAGE`, `_HOLD_LOGINS` and the names of the page's functions), `erudition/programs.py`, `tests/test_door.py` (new), `tests/test_tailscale.py` (new), `tests/test_ui_server.py`, `tests/test_ui_accounts.py`, `tests/test_ui_routes.py`, `tests/test_canary_v6.py`, `tests/test_health.py`, `tests/test_guard_page.py`, `tests/ui_world.py`.
**Must not touch:** `erudition/ui_static/`, `erudition/access.py`, `erudition/access_plan.py`, `erudition/accesspage.py`, `erudition/threadpage.py`, `erudition/bootstrap.py`, `erudition/hook_guard.py`.

## Depends on

None.
