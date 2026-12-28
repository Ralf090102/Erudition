"""One test in 20 runs under load, five copies at once, without the plugin. load.py <test>"""
import os, subprocess, sys
env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
fell = 0
for _ in range(4):
    them = [subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--timeout=300", sys.argv[1]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env) for _ in range(5)]
    fell += sum(bool(one.wait()) for one in them)
print(f"SUM under load {sys.argv[1]}: {fell} of 20 runs fall")
