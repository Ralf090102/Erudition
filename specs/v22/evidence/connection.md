# The connection between two machines (2026-12-25)

Tried before the plan was written, with a throwaway page that held nothing private and was taken down after it. The Mac has Tailscale 1.106.4 (the app), the PC the same version on Windows; both belong to one Tailscale account and were on one network at home. T3 Code already serves its own page on both by `tailscale serve` on port 443; that entry was the same before and after.

## What holds, in both directions

| Question | Mac's page from the PC | PC's page from the Mac |
|---|---|---|
| `tailscale serve --bg --https=<port> http://127.0.0.1:<port>` without administrator | yes (run in the foreground) | yes, in 39 ms |
| Certificate accepted (Let's Encrypt, for the machine's name) | by Windows, Edge and Erudition's own Python there | by the Mac's `curl` and Erudition's own Python there |
| Answer over an open connection | 7 ms in the middle of 30, 60 ms the first | 60 ms the first |
| Reachable from the home network without Tailscale | no: refused at the machine's own address | not tried |
| Reachable from the internet | no: `funnel status` says "tailnet only" | the same |

- **In a browser** (Edge, headless, from a page on `http://127.0.0.1`): a link opens the other machine's page in the same tab in 0.2 to 0.4 s without a warning, and Back returns at once, mostly from the browser's own copy of the page. `Origin` isn't sent, `Referer` and `Sec-Fetch-Site: cross-site` are.
- **Nothing listens at the port:** refused after 2.1 s from the PC, at once on the Mac itself. In a browser: "can't reach this page", and Back works.
- **No machine at the address:** no answer at all; Python gives up after its own limit (10 s). On the Mac a closed port refuses, on the PC it stays silent as an absent machine does (its firewall drops the call), so the two are told apart by `tailscale status --json`, which says whether a machine is online. A machine that is known and asleep wasn't tried.
- **Plain `http:`** to the port: 400.

## What the page can't rely on

- **`Host` is whatever the caller says.** A request from the PC with `Host: 127.0.0.1:21600` reached the page with that `Host`, and `X-Forwarded-Host` had the same. So another machine's request can look like a local one: only the port it came in at tells (D13).
- **Any web page open at the visitor can send requests to the other machine** (`fetch` with `mode: "no-cors"`), with Tailscale's headers of the person on them. It can't read the answers. So those headers alone prove no intention: the login's key is needed as well, as today.

## What it can rely on

- `Tailscale-User-Login`, `-Name`, `-Profile-Pic` and `X-Forwarded-For` are Tailscale's own: forged ones didn't arrive, as its documentation says (kb/1312: "it will remove them for security reasons, to avoid header spoofing"). They are missing for tagged devices and for Funnel. Users of another account to whom a machine was shared do have them, with their own login.
- A program on the host itself can call the listener on `127.0.0.1` and write what it likes into them (the documentation names that limit).

## Which shell runs Claude Code's hooks

On the PC (Claude Code 2.1.356): Git Bash 5.2, from whichever shell Claude Code was started. A hook whose program is missing ends with 127 and **the command ran**; with `|| exit 2` behind it, it was blocked. A PC without Git Bash wasn't tried (02).

## The door between the two machines (01's check 14)

On 2026-12-25, commit `94220f7`, the Mac and the PC, each with a made-up vault in a temp folder and the real Tailscale. Once each machine was the host. 64 steps, all as they should be:

- **On:** `tailscale serve status` has our entry more and nothing else changed. T3 Code's own page answered before, during and after. The visitor's sidebar knew the address.
- **Pairing:** not opened before it; a wrong code is refused; the right one took 1.1 and 1.6 s; the same code again is "used".
- **Opening:** a link after 0.3 and 0.7 s, the host's page in a headless browser with the host's own notes and no error in its console, and Back leads home. A link works once.
- **From there:** the switch, codes, installing and stopping the server are refused with "Do this at …".
- **The host's server killed:** the visitor is told "stopped"; started again, the page opens and the login still holds.
- **Off:** the entry is gone and the others are as before; the open tab gets no answer; the visitor is told "off" after 2 s (the Mac as host) and 5 s (the PC). On again, the pairing stands; removed at the host, it is "unpaired".
- **At the end** no folder and no entry of the check was left.

One connection was dropped in a first run, at the check's own exchange of messages and not at the door; 400 more in a row were all answered. Later commits of 01 changed the guard's rule and what the switch says when its file is held, not how the machines reach each other.

## The whole way by clicks (06's check 7)

On 2026-12-27, commit `6cdeb72c`, the same two machines, made-up vaults and the real Tailscale, each page driven in a headless browser (Chromium on the Mac, Edge on the PC). Three rounds, each with the Mac and then the PC as host, 28 steps a round, all as they should be:

- **There:** the switch by a click (on after 0.4 to 1.4 s), the code shown, typed at the other machine, the name in the sidebar becomes a link, a click on it leads to the host's Home in 1.5 to 1.8 s, with the strip and the host's own notes.
- **Back:** by the strip's link and by the browser's Back, each time the view as it was: scrolled to the same place, a half-typed line still in its field.
- **Links from there:** a note opens in Obsidian by the visitor's own vault; the link to a T3 Code thread is the one that T3 Code itself gives at the host.
- **Not offered there:** the switch. Signing out names both machines.
- **After it** the entries of Tailscale were as before, and T3 Code's own page answered before, during and after.

What went wrong, none of it at the page as far as is known:

- In a first run the switch didn't show up in Settings on the Mac within 20 s, once. It came in each of some 90 further tries, alone, slowed down, after gaps of 8 to 400 seconds and with the PC. The cause wasn't found. Since then the check notes every request and the page's text when a step fails.
- Two starts of the check's own server failed on the PC between rounds, because the check took up a made-up vault again whose folder Windows hadn't let go of yet.

## The security review (01's check 16, 06's check 8)

**First reading**, 2026-12-26: its findings were cured in #208 or are in the backlog; what a pairing gives away went to the user, who kept it as built and wants it said plainly.

**Second reading**, 2026-12-27, a fresh reader on the strongest model, on `cefb232` (wave 2 with the changes that are asked again). 13 probes against two page servers with the stand-in for Tailscale, 203 forms of command judged by the guard, 458 tests of the door, routes, server and accounts. No way was found for an account, a machine, a web page or a person to see or do what the plan says it can't. An answer that is kept for a second asking goes to no other login, origin or entrance, and ends with the login.

It failed three sentences, each cured in words:

| What was said | What is so | Now |
|---|---|---|
| a program on a paired machine "can open" the personal page | it can do what the person can do there: a line for the inbox was written, and drafts, objectives, memories and a compaction were within reach | Settings and README name reading and changing, and README says that what was changed stays after Remove |
| the guard refuses a command "that names the file" | it refused every everyday form, and let through ten in which a program's own language names the file (a database shell, an editor) and three in which a line of Python finds it by a pattern | README says which commands are refused and that others aren't; the forms are in the backlog |
| everything works there but access and installing | the switch, codes and pairings are refused there too | Settings and README name them |

A fresh reader held the rewritten sentences against the code the same day and found them true. The one on what a paired machine's programs can do says a little more than a work session's plain commands can, which the guard stops.

Not judged by the second reading: the real Tailscale (check 7 did), a real browser, the guard's PowerShell forms, and what a compaction or a changed memory does to a real thread.
