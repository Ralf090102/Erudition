# 0.25.0 as it is used

The installed version, the real vault, real sessions. The Mac on 2026-12-29; the PC was offline that night and follows.

## The Mac

| What | What happened |
|---|---|
| before | 0.24.1. Doctor ends with 0 for both accounts: 13 checks ok, and 11 with one known warning (the vault's own hooks name no account) |
| install | the page's button, pressed by the agent in a browser as the work account: "Install 0.25.0? Running sessions keep 0.24.1 until they end.", then "Installing 0.25.0. This page comes back by itself." after 0.7 s, back in 0.25.0 after 21.6 s, "0.25.0, up to date." after 25.4 s |
| Tailscale | `tailscale serve status --json` is the same text before and after; T3 Code's own page answers |
| doctor after the install | 0 for both. For the work account one new warning, as it should be: its settings run the guard as it was written before 0.25.0, and what renews them |
| the settings, dry run | `erudition bootstrap --scope <work account> --dry-run` in a personal session: the four commands of the guard and the thread filter, with a backup, and nothing else. Shown to the user before the real run |
| groups | T3 Code's list has 59 threads of the project, 16 of them in the one group and two of these open; Home shows the group with these two and the number 2. A thread that was begun 20 minutes before stood in it by itself |
| the settings, for real | the same four commands and nothing else (compared with the backup); a second run finds nothing to change; doctor's new warning is gone, and both accounts end with 0 |
| the guard's net | a new session of the work account with the guard's command from its settings, in which only the path of `erudition` leads nowhere: `echo harmless-ok > ran.txt` is refused, "Erudition couldn't check this command, so it is refused", with what repairs it, and the file isn't there. With the settings as they are the same command runs |
| a forbidden command | in a new session of the work account, after a harmless one that ran, a commit on the default branch: "BLOCKED: main is the default branch of Erudition: commit on a branch instead" |
| `page_speed.py` | the largest of 9 project pages 26.4 KB (limit 45), Inputs of the project with most sessions 141 ms (limit 200). "No file read while nothing changes" can't be judged that night: with five threads at work something changed in each 20 s. Home 40 ms in the middle at a load of 17 to 22. Both are measured again on a quiet machine |
