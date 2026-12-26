#!/usr/bin/env python3
"""Konsole with OSC 508: trees as AT-SPI sees them, through Qt.

The same checks as gnome_terminal.py, plus what GTK 4 can't do: it runs
actions on nodes, fills in a text field, and checks that a list reports its
current item while the focus is on the field that filters it.

Linux only. KONSOLE_PREFIX is where the patched Konsole is installed (default
~/out/konsole); FZF_LINUX and LAZYGIT_LINUX are optional program binaries.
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
    print("SKIP konsole: needs Linux")
    sys.exit(SKIP)

if not os.environ.get("LINUX_SESSION_INNER"):
    # Start again inside a headless session with an accessibility bus.
    os.execv(str(HARNESS / "linux-session.sh"),
             [str(HARNESS / "linux-session.sh"), sys.executable, *sys.argv])

sys.path.insert(0, str(HARNESS))
import atspi_tree as at  # noqa: E402

r = Run("konsole")
prefix = pathlib.Path(os.environ.get("KONSOLE_PREFIX", pathlib.Path.home() / "out/konsole"))
konsole = r.need(prefix / "bin/konsole", "Build and install Konsole.")
at.Atspi.init()


class Terminal:
    """One Konsole window with its own settings."""

    def __init__(self, *command):
        self.command = command
        self.home = tempfile.TemporaryDirectory()
        home = self.home.name
        self.env = dict(os.environ, XDG_CONFIG_HOME=f"{home}/config", XDG_CACHE_HOME=f"{home}/cache",
                        XDG_DATA_HOME=f"{home}/data", XDG_STATE_HOME=f"{home}/state",
                        XDG_DATA_DIRS=f"{prefix}/share:/usr/local/share:/usr/share",
                        LD_LIBRARY_PATH=f"{prefix}/lib64", QT_QPA_PLATFORM="xcb",
                        QT_LINUX_ACCESSIBILITY_ALWAYS_ON="1")

    def __enter__(self):
        self.log = open(os.path.join(self.home.name, "log"), "w+")
        self.proc = subprocess.Popen([str(konsole), "--separate", "--nofork", "-e", *self.command], env=self.env,
                                     stdout=self.log, stderr=self.log)
        self.app = at.find_app("konsole", 20)
        if self.app is None:
            self.log.seek(0)
            raise SystemExit("Konsole didn't appear on the accessibility bus:\n" + self.log.read())
        # There's no window manager to give it the focus.
        subprocess.run(["xdotool", "search", "--sync", "--onlyvisible", "--class", "konsole", "windowfocus"],
                       check=False, stdout=self.log, stderr=self.log)
        return self

    def tree(self, want=None, extents=False):
        """The program's tree, without Konsole's own children of the terminal."""
        lines = at.tree_of(self.app, extents, timeout=10, want=want)
        tops = [i for i, line in enumerate(lines) if line.startswith("  ") and line[2] != " "]
        return "\n".join(lines[:tops[1]] if len(tops) > 1 else lines)

    def find(self, role, name=None):
        """The first object below the terminal with a role, and a name."""
        def look(node):
            for i in range(node.get_child_count()):
                child = node.get_child_at_index(i)
                if child.get_role_name() == role and name in (None, child.get_name()):
                    return child
                if found := look(child):
                    return found
            return None
        return look(at.find_role(self.app, "terminal"))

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
            if "atspi" in line.lower() or "accessib" in line.lower() or "ASSERT" in line:
                r.note(line.strip())
        self.log.close()
        self.home.cleanup()
        # Let the bus forget the old window before the next one starts.
        time.sleep(1)


def actions_of(node):
    return [node.get_action_name(i) for i in range(node.get_n_actions())]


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


def actions():
    """What GTK 4 has no way to do on anything but a widget"""
    with Terminal("python3", str(DEMO / "list.py")) as t:
        t.tree(want="epsilon")
        gamma = t.find("list item", "gamma")
        names = actions_of(gamma)
        r.check(names == ["Press", "Set Focus"], f"options offer their actions: {names}")
        events = at.record_events(1.5, lambda: gamma.do_action(names.index("Press")))
        r.check(any("focused list item 'gamma' 1" in e for e in events), "Press on gamma moves the focus there")
        r.check(any("announcement" in e and "Picked gamma" in e for e in events), "and picks it")
        delta = t.find("list item", "delta")
        events = at.record_events(1.5, delta.grab_focus)
        r.check(any("focused list item 'delta' 1" in e for e in events), "so does asking for the focus on delta")
        field = t.find("text", "Filter")
        events = at.record_events(1.5, lambda: field.set_text_contents("ta"))
        r.check("text='ta'" in t.tree(want="text='ta'"), "a screen reader can fill in the filter")
        r.check(sum("children-changed:remove" in e for e in events) == 3, "which filters the list")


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
        r.check(any("selection-changed list" in e for e in events), "fzf's list says when its current item moves")
        current = [t.find("list").get_selected_child(0).get_name()]
        r.check(current == ["damson"], f"and that it's damson: {current}")
        r.check(any("focused list item 'damson'" in e for e in events), "and the focus goes along")
        apples = t.find("combo box").get_relation_set()
        r.check(any(rel.get_relation_type() == at.Atspi.RelationType.CONTROLLER_FOR for rel in apples),
                "the field says which list it controls")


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
        r.check("list 'Commits'" in tree, "lazygit's panels are there")
        t.act(keys="Return")
        events = t.act(keys="4 Down")
        r.check(any("focused list item 'First commit' 1" in e for e in events),
                "lazygit's focus follows the commits list")


def shell():
    """A program that ends takes its tree with it, and the text is back."""
    script = f"python3 {DEMO / 'list.py'}; echo back at the shell; sleep 1; echo more; exec cat"
    with Terminal("sh", "-c", script) as t:
        t.tree(want="epsilon")
        t.act(text="q", seconds=2.5)
        term = at.find_role(t.app, "terminal")
        lines = at.render(term)
        r.check(not any("Fruit" in line for line in lines), "the tree goes when the program ends")
        text = at.Atspi.Text.get_text(term, 0, at.Atspi.Text.get_character_count(term))
        r.check("back at the shell" in text, f"the terminal's own text is back: {text.strip()[-40:]!r}")


parts = {"demo": demo, "actions": actions, "fzf": fzf, "lazygit": lazygit, "shell": shell}
for name in os.environ.get("ONLY", ",".join(parts)).split(","):
    parts[name]()

r.finish()
