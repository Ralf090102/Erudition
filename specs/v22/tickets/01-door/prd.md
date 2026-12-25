# 01 door

The page's server gets a second entrance, for the owner's other machines. This ticket is the server's half: the switch, the pairing, and what a request from another machine may ask. 06 draws it.

**Not released before the user has seen 01 and 06 together** (plan, "Needed" 4). Until 10 records that yes, a constant in `door.py` keeps the switch from being turned on, with a test that says so; the tests of this ticket set it. So a 0.24.2 made from `main` holds nothing that can be opened.

## Words

The **host** is the machine whose page is opened, the **visitor** the one the person sits at. The **door** is the host's second listener.

## Behaviour

1. **The door is a listener of its own**, on `127.0.0.1` at a port of 21700 to 21799, chosen and kept as the page's port is (`Address`). It is open only while the switch is on. Every request that comes in there counts as another machine's, whatever its headers say, and none that comes in at the page's own port does. At a start the door waits for its port as the page does while the server before it is leaving, and moves only when another program holds it. With none of the hundred free it stays closed and the switch says so; it never takes a port outside them.
2. **Tailscale carries it.** Turning the switch on runs `tailscale serve --bg --https=<door port> http://127.0.0.1:<door port>`, so the address is `https://<the machine's name in the tailnet>:<door port>`. Turning it off runs the same with `off`.
   - Only an entry of our own port that leads to our own door is ever written or removed; an entry at that port that leads elsewhere means the next port.
   - Turning on fails with a sentence, and leaves nothing half on, when Tailscale isn't installed, isn't running, has no HTTPS names (`CertDomains` empty), wants an administrator, or answers after more than 20 s.
   - Turning off always closes the door at once. When Tailscale doesn't answer, it says that the entry is still there, leads nowhere now, and is removed at the next start.
3. **Who gets in at all.** A request at the door is refused with 403 and one fixed sentence, before its path is looked at, unless
   - `Host` is exactly the address's, and on a POST `Origin` is `https://` and the same (the visitor's server sends it too);
   - `Tailscale-User-Login` is there once and is the login that owns this machine in `tailscale status --json`;
   - no `Tailscale-Funnel-Request` header is there.

   The owner's login and the machine's name are read when the switch is turned on, at a start, and again, at most once a minute, while they aren't known or a request doesn't match: Tailscale may come up after the server, and a machine can be renamed.
4. **What it may ask is a list** (D13), kept beside the routes. Every route of the server is in exactly one of three:
   - **at both:** what the page asks, but for the next two;
   - **only here** (the page's own port): `/control/*`, everything under the access prefix, `/api/upgrade`, a sync that pushes access files (`/api/sync` with `push_access`), and all of `/api/machines/*`, which is what the page asks of its own server about the switch, codes, pairings and opening. At the door they answer 403 with `{"reason": "elsewhere"}` and "Do this at <host>.";
   - **only at the door:** `/door/pair` and `/door/open`, which another machine's server asks (rules 6 and 7).

   A route in none of the three is refused at the door while the server runs, and a test names it. So no machine is ever a way to a third.
5. **The switch** is on for the vault on this machine, kept in `.erudition/ui-machines.json` (0600). Only a login that may change access may turn it (`may_change_access`: personal, on a server that the personal account started, at the page's own port). A server started later by whichever account opens the door again when the file says on.
6. **Pairing.**
   - At the host the same login asks for a code: 8 letters and digits without look-alikes, shown once, good for 10 minutes and one use, one code at a time. Five wrong tries, or five proofs asked for, end it. A code can be asked for only while the switch is on.
   - At the visitor, a login that may change access there sends the host's address and the code to its own server. **The host proves itself first:** the visitor's server sends a nonce, and the door answers with a proof over the nonce and its address, made with the code stretched by `hashlib.scrypt` (eight characters could be guessed from a plain proof). Only a right proof gets the code, the visitor's machine name and a new random secret of 256 bits. So a wrong machine at an address that somebody put into the synced file learns nothing but a nonce.
   - The visitor keeps the secret in `.erudition/ui-paired.json` (0600) once the host has said yes. The host keeps a hash of it, the visitor's name, the day it was paired and the day it was last used.
   - The visitor's server only ever connects to an address of the form `https://<name>.<tailnet>.ts.net:<21700–21799>` whose tailnet is its own and whose name isn't its own, checks the certificate as the system does, follows no redirect, uses no proxy of the environment, and gives up after 5 s. How it connects and which certificates it trusts are arguments that tests pass, never a variable or a file.
   - It ends 30 days after its last use, when it is removed at the host, or when the visitor is paired anew. Turning the switch off keeps the pairings and closes the door.
   - Accounts aren't paired one by one: a pairing stands for the machine, and the visitor's server names the account (rule 7).
7. **Opening the host's page.** The visitor's page asks its own server to open machine M (`/api/machines/open`). That server goes to the door as a tab goes to its server today: first the host proves, for this very address, that it knows the secret's hash (`/api/hello`'s scheme), and only then is the secret sent, with the account of the login that asked, the visitor's name, its page's address and its vault's folder name (06 needs them; the host takes an address only of the form `http://127.0.0.1:<21600–21699>/`).
   - **The host answers only while `tailscale serve status --json` shows one handler at the door's port, `/`, that leads to the door:** any other program that was put between the two is found there.
   - The host answers with a token as `/api/login` takes, good for 60 s and once. The visitor's server hands the page the address with `#login=<token>`.
   - **A login that belongs to a thread opens no other machine** (D20): it is refused, and the page draws the machines as text there.
   - Else the answer says who refused, or why nobody answered:
     - `here`: Tailscale isn't running at the visitor;
     - `off`: nothing listens there (the switch is off, or Tailscale at the host is without the entry): refused, or no answer while `tailscale status --json` says that the machine is online, since Windows drops the call where macOS refuses it;
     - `stopped`: Tailscale answers and the page's server doesn't (502);
     - `away`: no answer in 5 s and Tailscale says that the machine isn't online or doesn't say, or no such name;
     - `unpaired`: the host doesn't know the pairing any more;
     - `account`: the host's approved access doesn't name this account;
     - `other`: anything else, with the system's words for the personal account only.
8. **A login made at the door** belongs to the door: its key opens nothing at the page's own port and a key from there opens nothing at the door.
   - One `Session` holds both kinds: today it drops every login of another port at each request and at a start (`_lives`). A login lives while its port is the page's or the door's, opens only at its own, and names its pairing in `ui-logins.json`. An older version that reads the file drops them, as it does any login of another port.
   - It lives 7 days at most, and ends at its next request when its pairing is removed or has ended, when the switch is off, and as every login does when its account leaves the approved access. It counts as a use of the pairing, written at most once an hour.
   - Hello, the farewell and what it carries (drafts held, a line for the inbox) work at the door with the door's address.
9. **What a viewer sees** at the door is what the same account sees at the host's own page: the same views, the same `AccountView`. That the page is seen from elsewhere, the host's name, and the visitor's name, page address and vault folder are told by the login's answer and by `/api/look`, which isn't kept between viewers. They never go into a document that `changes` keeps: the same account's page at the host itself is served from the same ones.
10. **Life of the server.** While the switch is on, the server doesn't end for want of pages or use, however it was started; Ctrl-C, an upgrade and `/control/stop` still end it. An upgrade that starts it again opens the door again. A server from whose page another machine was opened stays for the 8 hours a background one has, also one in a terminal, so that Back finds it.
11. **Where a visitor finds the address.** The host writes it into its own machine file that the vault syncs (`health.publish`'s summary, a key `page`, there only while the switch is on).
    - Turning the switch on or off, and a moved door, write the file and ask for a sync at once, whatever doctor last said; every later summary keeps the key. Without git sync, or on a machine the manifest doesn't list, turning on fails with a sentence.
    - The rail's row of each other machine gets two keys: whether it has an address, and whether this machine is paired with it. The address itself is told to no page. `ui-paired.json` and the machine files are named on `Sources`, so that a new pairing shows.
    - An older version that reads a file with the key ignores it (tried, not assumed).
12. **The guard, for a work account:**
    - `ui-machines.json` and `ui-paired.json` are treated as `ui.json` and `ui-logins.json` are, in all three places that name those (`_PAGE_FILES` with its sentence, `_OF_THE_PAGE`, `_guarded_name`), and code that opens the new functions as code that opens the page's (v21/27).
    - `tailscale` may be run to read (`status`, `ip`, `ping`, `version`, `serve status`, `funnel status`, `whois`, `netcheck`, `--help`) and is refused otherwise, by whatever path it is named: with `serve` it could put a program of its own between the two machines. In PowerShell too.
    - A command hidden in a script gets through here as everywhere (README, "What it protects against, and what it doesn't"); rule 7's look at the entry finds it at the next opening, not in between.

## States

No Tailscale; Tailscale stopped, or logged out, at either side; several vaults on one machine; the switch on and the server started by a work session; a machine renamed in the tailnet; the clock set back; a code typed after 10 minutes; two visitors; the same visitor paired twice; a host with an older version (no `page` key) and a visitor with an older one; a machine file edited by hand; the files held by another program on Windows, or cut short (then: closed, and the switch says so).

## Non-goals

Drawing any of it (06); devices that run no Erudition, such as a phone; people other than the owner; a start at login; waking a machine; a relay through one machine to a third.

## Files

**May touch:** `erudition/door.py` (new: the switch, the pairings, the codes, the asking), `erudition/tailscale.py` (new: the only place that runs `tailscale`), `erudition/ui.py`, `erudition/health.py`, `erudition/home.py` (the rail's machine rows only), `erudition/guard.py` (rule 12 only), `erudition/programs.py`, `tests/test_door.py` (new), `tests/test_tailscale.py` (new), `tests/test_ui_server.py`, `tests/test_ui_accounts.py`, `tests/test_ui_routes.py`, `tests/test_canary_v6.py`, `tests/test_health.py`, `tests/test_home.py`, `tests/test_changes.py`, `tests/test_guard_page.py`, `tests/test_guard_reads.py`, `tests/ui_world.py` (two servers with a stand-in for Tailscale between them, which 06 uses), `specs/v17/evidence/page-data.md` (its examples are generated from the page fixtures).
**Must not touch:** `erudition/ui_static/`, `erudition/access.py`, `erudition/access_plan.py`, `erudition/accesspage.py`, `erudition/threadpage.py`, `erudition/bootstrap.py`, `erudition/hook_guard.py`.

## Depends on

None.
