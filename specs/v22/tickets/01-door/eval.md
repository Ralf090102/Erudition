# 01 door: eval

`tailscale` is a stand-in in every test: it records what it was asked and can play each state of rule 2.

## Checks

1. **Claude-runs. Nothing changes while it is off.** With the switch never turned on: no second listener, no call of `tailscale`, and the answers of every route at the page's own port are byte for byte 0.24.1's, but for the keys rule 9 and 11 name.
2. **Claude-runs. Local and other can't be mixed up.** Every route is asked at both ports with each of: the right headers, the other port's `Host` and `Origin`, both `Host`s, no `Tailscale-User-Login`, someone else's, two of them, `Tailscale-Funnel-Request`. Only the right set for that port gets past the front. A variant that judges by `Host` in place of the port fails this.
3. **Claude-runs. The list is whole.** The test names every route of the server by reading the code; one added in neither list fails it (shown). Every "only here" route is refused at the door for a personal login with everything else right.
4. **Claude-runs. Pairing.** A wrong code five times, a late one, a used one, one asked for twice at the same moment by two visitors (one gets it), a code while the switch is off; removal at the host; 30 days unused, and 29; a visitor paired anew. After each: which files hold what, by hash and never the secret at the host, both 0600.
5. **Claude-runs. Opening.** For the personal and a work account the opened page has the rights of that account at the host and no other's; the canary sweep runs at the door as it does at the page. Each of the six reasons of rule 7 comes out for its cause, each within 6 s. A program at the door's port that answers whatever it likes or passes everything on to the real one gets no secret, and nothing that opens the real one; the hash from the host's file alone opens nothing either.
6. **Claude-runs. A login of the door** ends at its next request after: pairing removed, switch off, account gone from the approved access, 7 days. Its key at the page's port, and the page's key at the door: refused.
7. **Claude-runs. The visitor's server connects nowhere else:** an address of another tailnet, `127.0.0.1`, an IP, `http:`, another port, a redirect, a certificate for another name (a local server with a self-made one): each refused before anything secret is sent.
8. **Claude-runs. Tailscale's entries.** With an entry for port 443 and one at our port of someone else's in the stand-in: on, off, on again, a crash after each step, and twice at once leave the two foreign entries as they were and ours as the switch says.
9. **Claude-runs. Crash and hold:** the server killed at each write of the two files; the files held for 5 s on Windows, cut short, or empty: closed, never open without a switch that says so.
10. **Claude-runs, on the Mac and on the PC, with the real `tailscale` and a built vault in a temp folder** (never the real vault): on, `tailscale serve status` before and after is the same but for our entry; the other machine opens the page by a pairing made with the code, in a headless browser; off, and the entry is gone. T3 Code's page answers before, during and after.
11. **Claude-runs.** A server of 0.24.1 reads a machine file with `page` in it and shows the machine as before (rule 11).
12. **Claude-runs. A security review** by a fresh reader on the strongest model, of 01 and 06 together once both are built: its brief is D7 to D13, README's "Who can open it", and "a work account's agent on either machine, a web page open in the visitor's browser, another program on the host". `scripts/attack.py` runs with the switch on in its made-up world.

## Done when

1 to 11, and 12 with 06.
