# 12 links-graph

The project's Links as a graph (D10, T8). Reference: the Links band in `specs/v17/design/ridge-night-project.*`. If this ticket fails its eval after two rounds, it is cut: 11's list ships and the graph goes to the backlog with the evidence.

## Behaviour

1. **Drawn** in the Links band: the project as the accent node in the middle with its ring; a node per first-step note, shape and fill by kind (note filled circle, memory the `ok` colour, daily hollow circle, project filled square, web hollow square), a mono label under each cut at 22 characters with the whole title on hover and focus; second-step notes as small muted dots tied to their first-step note; edges as hairlines. A legend and "As a list" in the band's header; the list is 11's.
2. **Layout:** computed in the page by a force layout with a fixed seed and a fixed number of steps, so the same data draws the same picture every time; nodes stay inside the band; labels don't cover each other at up to 12 first-step nodes and may be dropped from the smallest nodes beyond that (the title stays on hover and in the list).
3. **Doing:** a node is a link to its note (web nodes open a new tab); hover or focus on a node marks its edges; arrow keys move between nodes in list order; no dragging, no zoom.
4. **Size:** up to 40 first-step nodes; "N more in the list" when the data says so.
5. **States:** one link (the project and one node, centred); no links, or every link hidden from the account (the band absent, as 11, with no hint that hidden ones exist); two notes with the same title (two nodes, told apart by their folder in the title on hover and in the list); web links only; over 40; reduced motion (the picture appears settled, with no animation; with motion on it may settle over at most 400 ms).
6. **Narrow:** under 560 px the list shows first and the graph behind "As a graph".
7. To a screen reader the graph is one image labelled with the counts by kind, followed by the list.

## Files

**May touch:** `erudition/ui_static/graph.js`, `project.js` (the Links band only), `project.css`, `scripts/ui_checks/project.py` (its worlds are built there).
**Must not touch:** every `.py` under `erudition/` (08 gives the data), `tests/`, `style.css`, other views' files.
