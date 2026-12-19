# 12 links-graph: eval

- **Claude-runs:** `ui_check` checks, each shown failing once: two loads of the same world give node positions equal to the pixel; every node's box is inside the band at 1280 and 700 px; with 8 nodes no two labels' boxes overlap; a node's click lands on its note; arrow keys visit every node; the 55-link world draws 40 nodes and "15 more in the list"; with reduced motion no frame differs after first paint.
- **Claude-runs:** canary world as a work account: the planted personal note's title appears nowhere in the page's DOM or accessible name, and the node, dot and edge counts equal the data's.
- **Claude-runs:** the 40-node world settles in under 50 ms of script time on this machine (measured in Playwright).
- **Claude-runs:** axe clean, night and day; screenshots of the 1, 8, 40 and narrow worlds.
- **User-checks:** the user opens a real project's graph and says whether it reads (T12).

Done when the checks pass and the user has accepted it, or it is cut per the first paragraph.
