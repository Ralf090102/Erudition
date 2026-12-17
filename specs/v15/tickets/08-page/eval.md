# 08 page: eval

- **Claude-runs, real browser** (`scripts/ui_check.py`): every existing check passes or is changed with its reason; new ones for each numbered behaviour, at 1280, 560 and 400 px, light and dark; axe has 0 serious or critical findings per view.
- **Claude-runs:** hostile text (`<img onerror>`, `javascript:` links, 10,000-character words) in every field: no dialog, no request off the origin, no sideways scroll.
- **Claude-runs:** Undo, a conflict, a slow answer overtaken by a newer one, the server stopping mid-edit.
- **Claude-runs:** screenshots of each view looked at against the canvas.
- **Claude-runs, real:** this thread's own page in T3 Code's browser: the total equals `/context`, notes listed match what this thread read.
