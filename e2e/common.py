"""Shared helpers for the end-to-end scripts.

Each script runs one proof of concept's build under the fake terminal,
compares the trees it gets with the saved ones in snapshots/<name>/, and
compares the spec problems the harness found with the saved list, so a known
bug doesn't fail the run but a new one does.

    python3 e2e/fzf.py                   # run one
    python3 e2e/run_all.py               # run all, print a table
    UPDATE_SNAPSHOTS=1 python3 e2e/fzf.py  # accept the current output

OSC508_ROOT (default ~/osc508) is where the {name}-osc508 checkouts are.
A script whose build is missing exits with status 77 (skipped).
"""
import difflib
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "harness"))

from osc508term import Terminal, Timeout  # noqa: E402,F401

ROOT = pathlib.Path(os.environ.get("OSC508_ROOT", "~/osc508")).expanduser()
DEMO = HERE.parent / "demo"
UPDATE = bool(os.environ.get("UPDATE_SNAPSHOTS"))
SKIP = 77


def repo(name):
    return ROOT / f"{name}-osc508"


class Run:
    def __init__(self, name):
        self.name = name
        self.failures = []
        self.passed = 0
        self.dir = HERE / "snapshots" / name
        print(f"== {name}")

    def need(self, path, hint=""):
        path = pathlib.Path(path)
        if not path.exists():
            print(f"SKIP {self.name}: {path} is missing. {hint}".rstrip())
            sys.exit(SKIP)
        return str(path)

    def check(self, ok, what):
        if ok:
            self.passed += 1
            print(f"  ok   {what}")
        else:
            self.failures.append(what)
            print(f"  FAIL {what}")
        return ok

    def note(self, what):
        """Something the harness can't check, such as actions sent over the socket."""
        print(f"  note {what}")

    def compare(self, key, text):
        """Compare text with snapshots/<name>/<key>.txt (written if missing)."""
        path = self.dir / f"{key}.txt"
        text = text.rstrip("\n") + "\n"
        if UPDATE or not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            print(f"  new  {key} snapshot written")
            return True
        old = path.read_text()
        if old == text:
            self.passed += 1
            print(f"  ok   {key} matches its snapshot")
            return True
        self.failures.append(f"{key} differs from its snapshot")
        print(f"  FAIL {key} differs from its snapshot:")
        sys.stdout.writelines("       " + line for line in difflib.unified_diff(
            old.splitlines(True), text.splitlines(True), f"{key} (saved)", f"{key} (now)"))
        return False

    def tree(self, key, t, subs=(), **kw):
        """Compare t's tree with a snapshot. `subs` are (regex, replacement)
        pairs applied first, for text that changes from run to run."""
        text = t.render(**kw)
        for pattern, repl in subs:
            text = re.sub(pattern, repl, text)
        return self.compare(key, text)

    def problems(self, key, t):
        """Saved as <key>.problems.txt: the conformance record for this run."""
        lines = [f"error: {e}" for e in sorted(t.errors)] + [f"warning: {w}" for w in sorted(t.warnings)]
        return self.compare(f"{key}.problems", "\n".join(lines) or "none")

    def finish(self):
        if self.failures:
            print(f"{self.name}: {len(self.failures)} failed, {self.passed} passed")
            sys.exit(1)
        print(f"{self.name}: all {self.passed} passed")
        sys.exit(0)
