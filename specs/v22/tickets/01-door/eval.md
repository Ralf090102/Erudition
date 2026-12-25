# 01 door: eval

`tailscale` is a stand-in in every test: it records what it was asked and can play each state of rule 2. Between two servers it adds and removes headers as the real one does ([connection.md](../../evidence/connection.md)).

## Checks

1. **Claude-runs. Nothing changes while it is off.** With the switch never turned on: no second listener, no call of `tailscale`, and the answers of every route at the page's own port are 0.24.1's, but for the keys rules 9 and 11 name. With the constant as it is on `main`, every way to turn it on is refused.
2. **Claude-runs. Local and other can't be mixed up.** Every route is asked at both ports with each of: the right headers, the other port's `Host` and `Origin`, both `Host`s, no `Tailscale-User-Login`, someone else's, two of them, `Tailscale-Funnel-Request`. Only the right set for that port gets past the front. A variant that judges by `Host` in place of the port fails this.
3. **Claude-runs. The lists are whole.** The test names every route of the server by reading the code; one added in none of the three lists fails it and is refused at the door in a running server (both shown). Every "only here" route is refused at the door for a personal login with everything else right, `/api/machines/open` among them, and the two "only at the door" are refused at the page's port.
4. **Claude-runs. Pairing.** A wrong code five times, five proofs asked for, a late one, a used one, one asked for twice at the same moment by two visitors (one gets it), a code while the switch is off; removal at the host; 30 days unused, and 29; a visitor paired anew. After each: which files hold what, by hash and never the secret at the host, both 0600.
5. **Claude-runs. Opening.** For the personal and a work account the opened page has the rights of that account at the host and no other's; the canary sweep runs at the door as it does at the page. Each of the seven reasons of rule 7 comes out for its cause, each within 6 s. A login of a thread is refused.
6. **Claude-runs. Somebody in between.**
   - A program at the door's port that answers whatever it likes, or passes everything on to the real one from another address: gets no secret, and nothing that opens the real one.
   - The entry at the door's port led to another program that passes everything on, and one with a second path beside `/`: the host opens nothing, and says why.
   - A machine file whose address leads to another machine of the tailnet, with a program there that knows this protocol: gets a nonce, no code, no secret. With a plain proof in place of the stretched one the test shows how fast the code is guessed.
   - The hash from the host's file alone opens nothing.
7. **Claude-runs. Logins of the door** end at their next request after: pairing removed, switch off, account gone from the approved access, 7 days. They live on through a request at the page's port, a link given there, a restart, and a personal server taking over from a work session's. A key at the other port: refused, and its login stands. With both ports open at once for one account and two visitors, no page is told it is elsewhere when it isn't, nor another visitor's name.
8. **Claude-runs. A tab closed at the door** with an approved draft still held and a line sent to the inbox: both arrive.
9. **Claude-runs. The visitor's server connects nowhere else:** an address of another tailnet, its own, `127.0.0.1`, an IP, `http:`, another port, a redirect, a proxy in the environment, a certificate for another name: each refused before anything is sent.
10. **Claude-runs. Tailscale's entries.** With an entry for port 443 and one at our port of someone else's in the stand-in: on, off, on again, off while Tailscale is silent, a crash after each step, and twice at once leave the two foreign entries as they were and ours as the switch says. Tailscale that comes up a minute after the server, and a renamed machine: the door lets in within a minute.
11. **Claude-runs. Life:** an upgrade, a restart and a take-over with the old server slow to leave keep the door's port; a terminal server whose only tab went to the other machine is there after 30 s.
12. **Claude-runs. Crash and hold:** the server killed at each write of the files; the files held for 5 s on Windows, cut short, or empty: closed, never open without a switch that says so.
13. **Claude-runs. The guard:** each name of rule 12's files in the forms of `tests/test_guard_page.py`, in code it can't read as well; `tailscale` by name, by its full path on both systems and in PowerShell: each reading form allowed, `serve`, `funnel`, `up`, `down`, `set`, `ssh`, `cert`, `switch` and `logout` refused; the personal account's as before. Of the recorded commands of the past none but these is judged otherwise.
14. **Claude-runs, on the Mac and on the PC, with the real `tailscale` and a built vault in a temp folder** (never the real vault): on, `tailscale serve status` before and after is the same but for our entry; the other machine opens the page by a pairing made with the code, in a headless browser; off, and the entry is gone. T3 Code's page answers before, during and after.
15. **Claude-runs.** A server of 0.24.1 reads a machine file with `page` in it and shows the machine as before, and starts beside `ui-logins.json` with logins of the door (rules 8 and 11).
16. **Claude-runs. A security review** by a fresh reader on the strongest model, of 01 and 06 together once both are built: its brief is D7 to D13 and D20, README's "Who can open it", and "a work account's agent on either machine, a web page open in the visitor's browser, another program on the host, a stolen backup of `.erudition/`, a synced file that somebody edited". `scripts/attack.py` runs with the switch on in its made-up world.

## Done when

1 to 15, and 16 with 06.
