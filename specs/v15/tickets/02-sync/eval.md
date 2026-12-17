# 02 sync: eval

All with real git: a bare remote and two clones in temp folders.

- **Claude-runs:** clone A's `sync` pushes a changed note; clone B's `sync` has it. Both `synced`; `last` says so.
- **Claude-runs:** both clones change the same line: the second is `conflict`, its file is as it was, no merge is left in progress, nothing was pushed.
- **Claude-runs:** the manifest changed and unpushed: `held`, names it, pulls, commits nothing; with `push_access=True` it is pushed.
- **Claude-runs:** remote gone: `failed`, no exception; remote back: the next run pushes.
- **Claude-runs:** two processes sync at once: both end `synced`, one commit history, no `index.lock` left.
- **Claude-runs:** `repo-start`/`repo-stop` through `run_hook_cli`: in a code repo they sync; in the vault, as a scoped account, as a foreign one and in automation they do nothing (remote's HEAD unchanged). A held state is said once, not at the next stop.
- **Claude-runs:** bootstrap into a temp home: the two hooks are there once after two runs, the user's own hooks stay; `repo_hooks = false` removes just them. Doctor warns before, passes after.
- **Claude-runs:** every existing hook test passes without a change to what it expects.
