# 03 shorter: eval

## Checks

1. **Claude-runs.** The versions installed in a Linux 3.11 part are exactly those of `uv.lock`, compared by a command and not by eye.
2. **Claude-runs.** On a throwaway branch a `uv.lock` that doesn't fit `pyproject.toml` makes those parts red.
3. **Claude-runs.** An ordinary pull request from start to end, and which job ends last. Target: 15 minutes, median of the first five.

## Done when

1 and 2 are written down with the pull request, 3 once there are five.
