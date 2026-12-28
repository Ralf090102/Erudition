"""One test with many seeds of tests/stalls.py, at the tree that is the current folder. known.py <test> <first>-<last> <at once>
Says for each seed that fails the last line of its error and its pauses."""
import concurrent.futures, os, re, subprocess, sys, time
test, seeds, at_once = sys.argv[1], range(int(sys.argv[2].split("-")[0]), int(sys.argv[2].split("-")[1]) + 1), int(sys.argv[3])
env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
env["PYTHONPATH"] = os.pathsep.join([os.getcwd(), os.path.join(os.getcwd(), "tests")])
def one(seed):
    began = time.monotonic()
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "stalls", f"--stalls={seed}", "--timeout=300", test],
                          capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, errors="replace")
    return seed, done.returncode, time.monotonic() - began, done.stdout + done.stderr
fell, took = [], []
with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
    for seed, code, seconds, said in pool.map(one, seeds):
        took.append(seconds)
        if code:
            fell.append(seed)
            why = [line for line in said.splitlines() if line.startswith("E  ")][:2] or said.splitlines()[-3:]
            print(f"seed {seed} exit {code}:", *(re.sub(r"\s+", " ", line)[:420] for line in why), sep="\n    ")
            print(*(f"      {line}" for line in re.findall(r"^  (\S.* s)$", said.partition("- Stalls -")[2], re.M)), sep="\n", flush=True)
print(f"SUM {test}: {len(fell)} of {len(took)} seeds fall {fell}; {min(took):.1f} to {max(took):.1f} s each")
