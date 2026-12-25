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
