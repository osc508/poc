#!/usr/bin/env python3
"""zellij (~/osc508/zellij-osc508, branch osc508). Build: cargo build --release.

zellij runs in the fake terminal with programs in its panes, and composes
their trees into one. It gets its own HOME and socket folder, so other zellij
servers on the machine are never touched. Replaces osc508-e2e/harness.py from
the zellij branch."""
import atexit
import os
import shutil
import subprocess
import tempfile

from common import DEMO, Run, Terminal, repo
from osc508term import isolated_env

r = Run("zellij")
zellij = r.need(repo("zellij") / "target" / "release" / "zellij", "Run `cargo build --release`.")
fzf = repo("fzf") / "bin" / "fzf"


def run_zellij(inner, options=""):
    env, home = isolated_env()
    # macOS caps socket paths at 103 bytes, and $TMPDIR is long there.
    sock = tempfile.mkdtemp(prefix="z508-", dir="/tmp")
    atexit.register(shutil.rmtree, sock, True)
    os.makedirs(os.path.join(home, ".config", "zellij"), exist_ok=True)
    config = os.path.join(home, ".config", "zellij", "config.kdl")
    with open(config, "w") as f:
        f.write("show_startup_tips false\nshow_release_notes false\nshow_setup_screen false\n" + options)
    layout = os.path.join(home, "layout.kdl")
    with open(layout, "w") as f:
        f.write(f"""layout {{
    tab name="first" focus=true {{
        pane split_direction="vertical" {{
            pane command="sh" focus=true {{
                args "-c" "{inner}"
            }}
            pane command="sh" {{
                args "-c" "echo hello from the shell pane; exec sh"
            }}
        }}
    }}
    tab name="second" {{
        pane command="sh"
    }}
}}
""")
    env.update(ZELLIJ_SOCKET_DIR=sock, DEMO_LOG=os.path.join(home, "demo.log"))
    t = Terminal([zellij, "--config", config, "-s", "e2e508", "-n", layout], env=env, rows=30, cols=100)
    t.home = home  # removed on close
    t.kill = lambda: subprocess.run([zellij, "kill-session", "e2e508"], env=env, capture_output=True)
    return t


panes = lambda n: n.get("role") == "terminal"  # noqa: E731  (cell contents of plain panes)

t = run_zellij(f"exec python3 {DEMO / 'list.py'}")
try:
    t.wait(lambda: t.find_all("option", "beta"), "the demo's list in the composed tree", timeout=30)
    t.settle()
    r.tree("composed", t, prune=panes)
    r.check(len(t.find_all("tab")) == 2, "tabs are in the tree")
    r.check(len(t.find_all("terminal")) >= 1, "the shell pane is a terminal node")
    t.act(t.find("option", "beta"), "click")
    t.wait(lambda: t.find("option", "beta").get("selected"), "beta selected")
    r.check(True, "a click on a grafted node reaches the program in the pane")
    t.keys("j")
    t.wait(lambda: t.find("option", "gamma").get("selected"), "gamma selected")
    r.check(t.focused()["label"] == "gamma", "keys go to the focused pane and focus follows")
    t.act(t.find("tab", "second"), "click")
    t.settle()
    r.check(not t.find_all("option"), "switching to tab two drops the demo's subtree")
    t.keys("<c-t>")
    t.settle(0.3)
    t.keys("h<enter>")
    t.wait(lambda: t.find_all("option", "gamma"), "the demo's tree back after returning to tab one")
    r.check(True, "returning to tab one brings the tree back")
    shell = t.find("terminal")
    t.act(shell, "click")
    t.wait(lambda: t.focus == shell["id"], "focus on the shell pane")
    r.check(True, "clicking the shell pane moves zellij's focus there")
    t.kill()
    t.close(timeout=5)
    r.check(not t.session, "zellij ends the session when it exits")
    r.problems("demo", t)
finally:
    if t.fd is not None:
        t.kill()
        t.close(0)

# zellij's own question before it closes, which is a plugin in a popup.
t = run_zellij("exec sh -i", 'on_quit "ask_detach"\n')
try:
    t.wait(lambda: "$" in t.screen_text(), "the shell's prompt", timeout=30)
    t.settle()
    t.keys("<c-q>")
    t.wait(lambda: t.find_all("alertdialog"), "the question's tree", timeout=30)
    t.settle()
    r.tree("close", t, prune=panes)
    r.check(t.find("alertdialog")["label"] == "Close this window?", "the question is a named dialog")
    r.check(t.focused()["label"].startswith("Detach"), "the focus is on its first choice")
    t.keys("<down>")
    t.wait(lambda: t.focused()["label"].startswith("Quit"), "the focus on the second choice")
    r.check(True, "the focus follows the arrow keys")
    t.keys(" ")
    t.wait(lambda: "Always do this, on" in str(t.announcements), "the switch's new state")
    r.check(t.find("switch")["checked"] is True, "Space turns the switch on, and it says so")
    t.keys("<esc>")
    t.wait(lambda: not t.find_all("alertdialog"), "the question gone")
    r.check(True, "Escape takes the question out of the tree")
    t.kill()
    t.close(timeout=5)
    r.problems("close", t)
finally:
    if t.fd is not None:
        t.kill()
        t.close(0)

# A program killed outright can't reset its mode. zellij must notice the
# shell has the terminal again and drop the dead tree (spec §6.5), or it
# would hide the shell from a screen reader.
t = run_zellij("exec sh -i")
try:
    crash = os.path.join(t.home, "crash.py")
    shutil.copy(DEMO / "list.py", crash)
    t.wait(lambda: "$" in t.screen_text(), "the shell's prompt", timeout=30)
    t.settle()
    t.keys(f"python3 {crash}<enter>")
    t.wait(lambda: t.find_all("option", "beta"), "the demo's list in the composed tree", timeout=30)
    subprocess.run(["pkill", "-KILL", "-f", crash], check=True)
    t.wait(lambda: not t.find_all("option"), "the dead demo's tree gone")
    r.check(True, "a killed program's tree is dropped when the shell is back")
    t.keys("echo back from the crash<enter>")
    t.settle()
    # With no tree left, zellij clears it and the terminal shows its cells.
    r.check(
        not t.nodes and "back from the crash" in t.screen_text(),
        "the shell's new output is readable",
    )
    t.kill()
    t.close(timeout=5)
    r.problems("crash", t)
finally:
    if t.fd is not None:
        t.kill()
        t.close(0)

if fzf.exists():
    t = run_zellij(f"seq 30 | {fzf}")
    try:
        t.wait(lambda: len(t.find_all("option")) > 5, "fzf's tree grafted into zellij's", timeout=30)
        t.settle()
        r.tree("fzf", t, prune=panes)
        t.act(t.find("option", "3"), "focus")
        t.settle()
        r.check(t.current().get("label") == "3", "focus action reaches fzf through zellij")
        t.act(t.find("combobox"), "set_value", value={"value": "2"})
        t.settle()
        r.check(t.find("combobox").get("value") == "2", "text action reaches fzf through zellij")
        t.kill()
        t.close(timeout=5)
        r.problems("fzf", t)
    finally:
        if t.fd is not None:
            t.kill()
            t.close(0)
else:
    r.note(f"{fzf} is missing, so fzf inside zellij was skipped")

r.finish()
