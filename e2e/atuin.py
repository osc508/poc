#!/usr/bin/env python3
"""atuin (~/osc508/atuin-osc508, branch osc508). Build: cargo build --release -p atuin --features a11y.

Runs with its own HOME and the daemon off, so the real history is never read."""
import atexit
import os
import shutil
import subprocess
import tempfile

from common import Run, Terminal, repo

r = Run("atuin")
atuin = r.need(repo("atuin") / "target" / "release" / "atuin", "Run `cargo build --release -p atuin --features a11y`.")

home = tempfile.mkdtemp(prefix="osc508-atuin-")
atexit.register(shutil.rmtree, home, True)
env = {"HOME": home, "XDG_CONFIG_HOME": f"{home}/.config", "XDG_DATA_HOME": f"{home}/.local/share",
       "ATUIN_CONFIG_DIR": f"{home}/.config/atuin", "ATUIN_DAEMON__ENABLED": "false", "ATUIN_DAEMON__AUTOSTART": "false", "SHELL": "/bin/zsh"}
history = ["cargo build --release", "cargo test", "git status", "ls -la", "make install"]
with open(f"{home}/.zsh_history", "w") as f:
    for i, cmd in enumerate(history):
        f.write(f": {1767268800 + i * 100}:0;{cmd}\n")
subprocess.run([atuin, "import", "zsh"], env=dict(env, PATH=os.environ["PATH"], HISTFILE=f"{home}/.zsh_history"),
               check=True, capture_output=True)

ages = [(r"\d+ (second|minute|hour|day|week|month|year)s? ago", "<age>")]


def search(config="", **kw):
    os.makedirs(f"{home}/.config/atuin", exist_ok=True)
    with open(f"{home}/.config/atuin/config.toml", "w") as f:
        f.write(config)
    return Terminal([atuin, "search", "-i"], env=env, **kw)


with search() as t:
    t.wait_for_tree()
    t.settle()
    r.tree("fullscreen", t, subs=ages)
    r.check(t.find("status")["label"] == "5 results", "lists the 5 imported commands")
    t.keys("cargo")
    t.settle()
    r.check(t.find("status")["label"] == "2 results", "typing filters")
    r.check(t.focused()["role"] == "combobox" and t.current()["role"] == "option", "the focus stays on the search field")
    t.keys("<left><left>")
    t.settle()
    r.check(t.focused().get("sel") == {"anchor": 3, "focus": 3}, "the caret follows the arrow keys")
    t.keys("<right><right>")
    t.settle()
    t.keys("<up>")
    t.settle()
    r.check(t.focused()["role"] == "option", "Up moves the focus to a result")
    t.keys("<left>")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and t.current()["role"] == "option", "Left goes back to the search field, which names the result")
    t.keys("<right>")
    t.settle()
    if t.modes.get(2509):
        # With crossterm passing the terminal's messages on (the crossterm-osc508 patch), atuin
        # hears demand, idle and actions in-band and needs no socket.
        r.check(bool(t.modes.get(2510)), "sets modes 2509 and 2510 after 2508")
        r.check(t.stats["delta"] > 0, "answers demand with a full tree, then sends only changes")
        t.act(t.find("option", contains="cargo build"), "focus")
        t.settle()
        r.check("cargo build" in t.current()["label"], "focus action moves to cargo build")
        r.check(t.focused()["role"] == "option", "and the focus goes along")
    else:
        r.check(not any(n.get("actions") for n in t.find_all("option")),
                "offers no actions in-band, since they'd arrive only over the socket")
    if t.modes.get(2510):
        t.act(t.find("combobox"), "set_value", value={"value": "git"})
        t.settle()
        r.check("git status" in t.current().get("label", ""), "set_value replaces the query")
    else:
        r.check(not t.find("combobox").get("actions"), "offers no set_value in-band either")
    if t.modes.get(2509):
        sent, full = t.stats["full"] + t.stats["delta"], t.stats["full"]
        t.idle()
        t.settle()
        t.keys("x")
        t.settle()
        r.check(t.stats["full"] + t.stats["delta"] == sent, "idle stops the trees")
        t.demand()
        t.settle()
        r.check(t.stats["full"] == full + 1, "the next demand gets one full tree")
        r.check(t.find("combobox").get("value") == "gitx",
                "keys typed between the terminal's messages still arrive")
    t.keys("<esc>")
    t.close()
    r.problems("fullscreen", t)

with search("inline_height = 10\n", cursor=(15, 1)) as t:
    t.wait_for_tree()
    t.settle()
    r.check(isinstance(t.region, dict) and t.region.get("rows") == 10, "inline_height 10 sends a 10-row region")
    r.tree("inline", t, subs=ages)
    t.keys("<esc>")
    t.close()
    r.problems("inline", t)

r.finish()
