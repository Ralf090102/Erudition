"""Runs a part of the suite and writes down every five seconds what the machine has left, to its end or for 22 minutes."""
import subprocess, sys, threading, time

began, over = time.monotonic(), threading.Event()


def said(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"{type(exc).__name__}\n"


def looks() -> None:
    with open("machine.txt", "w", encoding="utf-8") as told:
        while not over.wait(5):
            rows = said("ps", "-axo", "rss=,pid=,ppid=,etime=,command=", "-m").splitlines()
            told.write(f"== {time.monotonic() - began:.0f} s, {len(rows)} processes, load {said('sysctl', '-n', 'vm.loadavg').strip()}, "
                       f"free {said('sysctl', '-n', 'kern.memorystatus_level').strip()}%, swap {said('sysctl', '-n', 'vm.swapusage').strip()}\n")
            told.writelines(f"   {row[:170]}\n" for row in rows[:5])
            told.flush()


threading.Thread(target=looks, daemon=True).start()
with open("ran.txt", "w", encoding="utf-8") as told:
    tests = subprocess.Popen([sys.executable, "-m", "pytest", "-v", *sys.argv[1:]], stdout=told, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    try:
        end = tests.wait(22 * 60)
    except subprocess.TimeoutExpired:
        end = 99
        tests.kill()
over.set()
print("ended", end, "after", round(time.monotonic() - began), "s")
print("".join(open("ran.txt", encoding="utf-8").readlines()[-40:]))
heads = [line for line in open("machine.txt", encoding="utf-8") if line.startswith("==")]
print("".join(heads[:: max(1, len(heads) // 40)]))
sys.exit(end)
