#!/usr/bin/env python3
"""GNOME Terminal with a patched VTE: OSC 508 trees as AT-SPI sees them.

The same checks as ghostty_gtk.py, so the two terminals can be compared. It
runs the demo program (and fzf and lazygit, if Linux builds are given) in a
headless session, compares the AT-SPI tree with snapshots, and checks that
focus moves, children come and go, and announcements are made.

Linux only. GNOME_TERMINAL_PREFIX is where GNOME Terminal is installed
(default ~/out/gt), and VTE_PREFIX the patched VTE (default ~/out/vte);
FZF_LINUX and LAZYGIT_LINUX are optional program binaries.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

from common import DEMO, SKIP, Run

HARNESS = pathlib.Path(__file__).resolve().parent.parent / "harness"

if sys.platform != "linux":
    print("SKIP gnome_terminal: needs Linux")
    sys.exit(SKIP)

if not os.environ.get("LINUX_SESSION_INNER"):
    # Start again inside a headless session with an accessibility bus.
    os.execv(str(HARNESS / "linux-session.sh"),
             [str(HARNESS / "linux-session.sh"), sys.executable, *sys.argv])

sys.path.insert(0, str(HARNESS))
import atspi_tree as at  # noqa: E402

r = Run("gnome_terminal")
prefix = pathlib.Path(os.environ.get("GNOME_TERMINAL_PREFIX", pathlib.Path.home() / "out/gt"))
vte = pathlib.Path(os.environ.get("VTE_PREFIX", pathlib.Path.home() / "out/vte"))
server = r.need(next(prefix.glob("lib*/gnome-terminal-server"), prefix / "libexec/gnome-terminal-server"),
                "Build and install GNOME Terminal.")
client = prefix / "bin/gnome-terminal"
at.Atspi.init()


class Terminal:
    """GNOME Terminal's server with its own settings, and one window."""

    count = 0

    def __init__(self, *command):
        Terminal.count += 1
        self.command = command
        self.app_id = f"test.Terminal{Terminal.count}"
        self.config = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, XDG_CONFIG_HOME=self.config.name, GSETTINGS_BACKEND="memory",
                        LD_LIBRARY_PATH=str(vte / "lib64"),
                        XDG_DATA_DIRS=f"{prefix}/share:/usr/local/share:/usr/share")

    def __enter__(self):
        self.log = open(os.path.join(self.config.name, "log"), "w+")
        self.proc = subprocess.Popen([str(server), "--app-id", self.app_id], env=self.env,
                                     stdout=self.log, stderr=self.log)
        # A window asked for before the server is ready is lost.
        subprocess.run(["gdbus", "wait", "--session", "--timeout", "10", self.app_id], check=True)
        subprocess.run([str(client), "--app-id", self.app_id, "--", *self.command],
                       env=self.env, stdout=self.log, stderr=self.log, check=True)
        self.app = at.find_app("gnome-terminal", 15)
        if self.app is None:
            self.log.seek(0)
            raise SystemExit("GNOME Terminal didn't appear on the accessibility bus:\n" + self.log.read())
        return self

    def tree(self, want=None, extents=False):
        """The program's tree. GNOME Terminal's own children of the terminal,
        such as the size it shows for a moment, come after it."""
        lines = at.tree_of(self.app, extents, timeout=10, want=want)
        tops = [i for i, line in enumerate(lines) if line.startswith("  ") and line[2] != " "]
        return "\n".join(lines[:tops[1]] if len(tops) > 1 else lines)

    def act(self, keys=None, text=None, seconds=1.5):
        """Type, and return the events that followed."""
        return at.record_events(seconds, lambda: at.send_input(keys, text))

    def alive(self):
        return self.proc.poll() is None

    def __exit__(self, *exc):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.seek(0)
        for line in self.log:
            if "CRITICAL" in line or "WARNING" in line or "Error" in line:
                r.note(line.strip())
        self.log.close()
        self.config.cleanup()
        # Let the bus forget the old window before the next one starts.
        time.sleep(1)


def demo():
    with Terminal("python3", str(DEMO / "list.py")) as t:
        tree = t.tree(want="epsilon")
        r.compare("demo-start", tree)
        r.check(any("'alpha' focused" in line for line in tree.splitlines()), "the selected option has the focus")
        events = t.act(keys="Down")
        r.check(any("focused list item 'beta' 1" in e for e in events), "Down moves the focus to beta")
        events = t.act(text="ta")
        r.check(sum("children-changed:remove" in e for e in events) == 3, "filtering removes three options")
        r.compare("demo-filtered", t.tree(want="text='ta'"))
        events = t.act(keys="Return")
        r.check(any("announcement" in e and "Picked" in e for e in events), "Enter is announced")
        r.check(t.alive(), "the terminal is still running")


def fzf():
    path = os.environ.get("FZF_LINUX")
    if not path:
        return r.note("FZF_LINUX not set, fzf skipped")
    with Terminal("sh", "-c", f"printf '%s\\n' apple banana cherry damson elderberry | {path} --prompt 'Fruit> '") as t:
        r.compare("fzf-start", t.tree(want="elderberry"))
        events = t.act(text="an")
        r.check(any("announcement" in e and "of 5 results" in e for e in events), "fzf announces the result count")
        r.compare("fzf-filtered", t.tree(want="text='an'"))
        events = t.act(keys="Up")
        r.check(any("focused list item 'damson'" in e for e in events), "Up moves the focus to fzf's next item")


def lazygit():
    path = os.environ.get("LAZYGIT_LINUX")
    if not path:
        return r.note("LAZYGIT_LINUX not set, lazygit skipped")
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
    with Terminal("sh", "-c", f"cd {repo} && HOME={state} XDG_STATE_HOME={state} exec {path} --use-config-file {config}") as t:
        tree = t.tree(want="Commits")
        r.check("list box 'Commits'" in tree, "lazygit's panels are there")
        t.act(keys="Return")
        events = t.act(keys="4 Down")
        r.check(any("focused list item 'First commit' 1" in e for e in events),
                "lazygit's focus follows the commits list")


def shell():
    """A program that ends takes its tree with it, and the text is back."""
    script = f"python3 {DEMO / 'list.py'}; echo back at the shell; sleep 1; echo more; exec cat"
    with Terminal("sh", "-c", script) as t:
        t.tree(want="epsilon")
        # VTE only tells about the last output once there's more after it,
        # with or without OSC 508.
        t.act(text="q", seconds=2.5)
        term = at.find_role(t.app, "terminal")
        lines = at.render(term)
        r.check(not any("Fruit" in line for line in lines), "the tree goes when the program ends")
        text = at.Atspi.Text.get_text(term, 0, at.Atspi.Text.get_character_count(term))
        r.check("back at the shell" in text, f"the terminal's own text is back: {text.strip()[-40:]!r}")


parts = {"demo": demo, "fzf": fzf, "lazygit": lazygit, "shell": shell}
for name in os.environ.get("ONLY", ",".join(parts)).split(","):
    parts[name]()

r.finish()
