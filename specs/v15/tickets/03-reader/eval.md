# 03 reader: eval

- **Claude-runs:** a note with one of everything in 2 and 3 gives a tree written by hand in the test.
- **Claude-runs:** generated markdown (hypothesis) never yields a tag or attribute off the list, or a link scheme off it.
- **Claude-runs:** for an account: hidden, missing, outside, non-markdown and symlinked notes raise the same error text; a link to a hidden note and one to a missing note give the same node; backlinks and search hold no hidden path, title or count, checked with planted markers.
- **Claude-runs:** queries `"`, `*`, `AND`, `-x`, `a"b`, `NEAR(`, emoji: no exception, results by plain words.
- **Claude-runs:** every prefix of 3 or more letters of "organization" finds the note that holds it.
- **Claude-runs:** a hidden and a readable note share a name: the link goes to the readable one.
- **Claude-runs:** 2,000 generated notes: timings of 6, printed.
- **Claude-runs, real vault, as the work account:** every note `scope_info` lets it read renders without an exception; counts only are reported.
- **Claude-runs:** break the view check in `note`, `image`, `linked_from` and `search`, one at a time: each turns a test red.
