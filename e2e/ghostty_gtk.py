#!/usr/bin/env python3
"""Ghostty's GTK app on Linux: OSC 508 trees as AT-SPI sees them.

Unlike the other scripts this tests a terminal, not a program, and it reads
the result the way Orca would, over the accessibility bus. It runs the demo
program (and fzf and lazygit, if Linux builds are given) in a headless
session, then compares the AT-SPI tree with snapshots and checks that focus
moves, children come and go, and announcements are made.

Linux only. GHOSTTY_GTK is the Ghostty binary (default
~/osc508/ghostty-gtk/zig-out/bin/ghostty); FZF_LINUX and LAZYGIT_LINUX are
optional program binaries.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

from common import DEMO, ROOT, SKIP, Run

HARNESS = pathlib.Path(__file__).resolve().parent.parent / "harness"

if sys.platform != "linux":
    print("SKIP ghostty_gtk: needs Linux")
    sys.exit(SKIP)

if not os.environ.get("LINUX_SESSION_INNER"):
    # Start again inside a headless session with an accessibility bus.
    os.execv(str(HARNESS / "linux-session.sh"),
             [str(HARNESS / "linux-session.sh"), sys.executable, *sys.argv])

sys.path.insert(0, str(HARNESS))
import atspi_tree as at  # noqa: E402

r = Run("ghostty_gtk")
ghostty = r.need(os.environ.get("GHOSTTY_GTK", ROOT / "ghostty-gtk" / "zig-out" / "bin" / "ghostty"),
                 "Build it in ghostty-gtk with `zig build`.")
at.Atspi.init()


class Ghostty:
    """Ghostty with its own config folder, running one command."""

    def __init__(self, *command):
        self.config = tempfile.TemporaryDirectory()
        env = dict(os.environ, XDG_CONFIG_HOME=self.config.name)
        self.proc = subprocess.Popen(
            [ghostty, "--gtk-single-instance=false", "-e", *command],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def __enter__(self):
        self.app = at.find_app("ghostty", 20)
        if self.app is None:
            raise SystemExit("Ghostty didn't appear on the accessibility bus")
        return self

    def tree(self, want=None):
        return "\n".join(at.tree_of(self.app, timeout=15, want=want))

    def act(self, keys=None, text=None, seconds=2.0):
        """Type, and return the events that followed."""
        return at.record_events(seconds, lambda: at.send_input(keys, text))

    def __exit__(self, *exc):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.config.cleanup()
        # Let the bus forget the old window before the next one starts.
        time.sleep(1)


def focused(tree):
    return [line.strip() for line in tree.splitlines() if " focused" in line]


with Ghostty("python3", str(DEMO / "list.py")) as g:
    tree = g.tree(want="epsilon")
    r.compare("demo-start", tree)
    r.check(any("'alpha' focused" in line for line in tree.splitlines()), "the selected option has the focus")
    events = g.act(keys="Down")
    r.check(any("focused list item 'beta' 1" in e for e in events), "Down moves the focus to beta")
    events = g.act(text="ta")
    r.check(sum("children-changed:remove" in e for e in events) == 3, "filtering removes three options")
    r.compare("demo-filtered", g.tree(want="text='ta'"))
    events = g.act(keys="Return")
    r.check(any("announcement" in e and "Picked" in e for e in events), "Enter is announced")

fzf = os.environ.get("FZF_LINUX")
if fzf:
    with Ghostty("sh", "-c", f"printf '%s\\n' apple banana cherry damson elderberry | {fzf} --prompt 'Fruit> '") as g:
        r.compare("fzf-start", g.tree(want="elderberry"))
        events = g.act(text="an")
        r.check(any("announcement" in e and "of 5 results" in e for e in events), "fzf announces the result count")
        r.compare("fzf-filtered", g.tree(want="text='an'"))
else:
    r.note("FZF_LINUX not set, fzf skipped")

lazygit = os.environ.get("LAZYGIT_LINUX")
if lazygit:
    repo = tempfile.mkdtemp()
    state = tempfile.mkdtemp()
    config = pathlib.Path(state, "lazygit.yml")
    config.write_text("update: {method: never}\n")  # or a prompt may be in the way
    git = ["git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.com"]
    subprocess.run(["git", "init", "-q", repo], check=True)
    for name, message in (("a.txt", "First commit"), ("b.txt", "Add b")):
        pathlib.Path(repo, name).write_text(name)
        subprocess.run(git + ["add", name], check=True)
        subprocess.run(git + ["commit", "-qm", message], check=True)
    cmd = f"cd {repo} && HOME={state} XDG_STATE_HOME={state} exec {lazygit} --use-config-file {config}"
    with Ghostty("sh", "-c", cmd) as g:
        tree = g.tree(want="Commits")
        r.check("list box 'Commits'" in tree, "lazygit's panels are there")
        g.act(keys="Return")
        events = g.act(keys="4 Down")
        r.check(any("focused list item 'First commit' 1" in e for e in events), "lazygit's focus follows the commits list")
else:
    r.note("LAZYGIT_LINUX not set, lazygit skipped")

r.finish()
