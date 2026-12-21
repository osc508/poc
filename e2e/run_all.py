#!/usr/bin/env python3
"""Run every end-to-end script and print a table of results and spec problems.

    python3 e2e/run_all.py            # all of them
    python3 e2e/run_all.py fzf atuin  # some of them
"""
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
names = sys.argv[1:] or sorted(p.stem for p in HERE.glob("*.py") if p.stem not in ("common", "run_all"))
rows, worst = [], 0
for name in names:
    start = time.time()
    p = subprocess.run([sys.executable, str(HERE / f"{name}.py")], capture_output=True, text=True)
    took = time.time() - start
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    result = {0: "pass", 77: "skipped"}.get(p.returncode, "FAIL")
    if result == "FAIL":
        worst = 1
    problems = sorted({line for f in (HERE / "snapshots" / name).glob("*.problems.txt")
                       for line in f.read_text().splitlines() if line != "none"})
    errors = sum(line.startswith("error:") for line in problems)
    rows.append((name, result, f"{took:.0f}s", str(errors), str(len(problems) - errors)))

print()
head = ("program", "result", "time", "spec errors", "warnings")
widths = [max(len(r[i]) for r in rows + [head]) for i in range(len(head))]
for r in [head, tuple("-" * w for w in widths)] + rows:
    print("  ".join(c.ljust(w) for c, w in zip(r, widths)))
sys.exit(worst)
