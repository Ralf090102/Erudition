"""Does reading a file change what `LockCache._stat` takes for its identity? By the age of its access time."""
import os, subprocess, sys, tempfile, time
from collections import Counter
from pathlib import Path

print(sys.version)
print(subprocess.run(["fsutil", "behavior", "query", "disablelastaccess"], capture_output=True, text=True).stdout)


def stamp(path):
    st = path.stat()
    return {"ino": st.st_ino, "mtime": st.st_mtime_ns, "ctime": st.st_ctime_ns, "size": st.st_size, "atime": st.st_atime_ns}


for base in (tempfile.gettempdir(), "D:/"):
    folder = Path(tempfile.mkdtemp(dir=base))
    for name, age in (("now", 0), ("a minute", 60), ("half an hour", 1800), ("two hours", 7200), ("two days", 172800)):
        for pause in (0.0, 0.05):
            seen = Counter()
            for n in range(60):
                path = folder / f"lock-{age}-{pause}-{n}"
                path.write_text("x" * 500, encoding="utf-8")
                was = path.stat()
                os.utime(path, ns=(time.time_ns() - age * 10**9, was.st_mtime_ns + 1_000_000))
                before = stamp(path)
                path.read_text(encoding="utf-8")
                time.sleep(pause)
                after = stamp(path)
                time.sleep(0.02)
                later = stamp(path)
                seen["after: " + (",".join(k for k in before if before[k] != after[k]) or "-") + " | later: " + (",".join(k for k in before if before[k] != later[k]) or "-")] += 1
            print(base, "| atime", name, "old | pause", pause, "|", dict(seen), flush=True)
