#!/usr/bin/env python3
"""lazygit (~/osc508/lazygit-osc508, branch osc508). Build: go build (writes ./lazygit),
with Go from mise (~/.local/share/mise/installs/go/1.27.5/bin)."""
import atexit
import os
import shutil
import subprocess
import tempfile

from common import Run, Terminal, repo

r = Run("lazygit")
lazygit = r.need(repo("lazygit") / "lazygit", "Run `go build` in lazygit-osc508.")

# A small repository with fixed dates, so commit hashes are the same every run.
work = os.path.join(tempfile.mkdtemp(prefix="osc508-lazygit-"), "repo")
os.mkdir(work)
atexit.register(shutil.rmtree, os.path.dirname(work), True)
git_env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="Tester", GIT_AUTHOR_EMAIL="tester@example.com",
               GIT_COMMITTER_NAME="Tester", GIT_COMMITTER_EMAIL="tester@example.com",
               GIT_AUTHOR_DATE="2026-01-01T12:00:00Z", GIT_COMMITTER_DATE="2026-01-01T12:00:00Z")


def git(*args):
    subprocess.run(["git", *args], cwd=work, env=git_env, check=True, capture_output=True)


git("init", "-q", "-b", "main")
git("commit", "-q", "--allow-empty", "-m", "First commit")
open(os.path.join(work, "a.txt"), "w").write("a\n")
git("add", "a.txt")
git("commit", "-q", "-m", "Add a")
git("branch", "feature")
open(os.path.join(work, "a.txt"), "a").write("more a\n")
open(os.path.join(work, "b.txt"), "w").write("b\n")

# Without this it asks to update itself whenever there is a newer release.
config = os.path.join(os.path.dirname(work), "config.yml")
open(config, "w").write("update:\n  method: never\n")
env = {k: v for k, v in git_env.items() if k.startswith("GIT_")}
env["LG_CONFIG_FILE"] = config
# The command log shows a random tip, and ages ("12 months ago") move with the clock.
volatile = lambda n: n.get("role") == "log" or n.get("label") == "Log"  # noqa: E731
ages = [(r'description="\d+[a-zA-Z]+"', 'description="<age>"')]
# The key hints get the room that lazygit's version number leaves.
where = ages + [(r"@\[0,29,\d+,1\]", "@[0,29,<width>,1]")]

with Terminal([lazygit], isolate=True, rows=30, cols=120, cwd=work, env=env) as t:
    t.wait_for_tree(timeout=20)
    t.settle()
    dialog = t.find_all("alertdialog")
    r.check(len(dialog) == 1, "starts with the welcome dialog")
    r.check(not t.find("tab", "Worktrees").get("actions"), "panels behind the dialog offer no actions")
    t.act(t.find("button", "Confirm"), "click")
    t.settle()
    r.check(not t.find_all("alertdialog"), "clicking Confirm closes the dialog")
    r.tree("start", t, prune=volatile, subs=where)
    t.keys("2")
    t.settle()
    r.check(t.focused()["role"] == "treeitem", "2 focuses the files tree")
    t.act(t.find("treeitem", contains="b.txt"), "click")
    t.settle()
    r.check("b.txt" in t.focused()["label"], "click selects b.txt")
    t.act(t.find("tab", "Worktrees"), "click")
    t.settle()
    r.check(t.find("tab", "Worktrees").get("selected") is True, "click switches to the Worktrees tab")
    t.act(t.find("tab", "Files"), "click")
    t.settle()
    t.keys("3")
    t.settle()
    t.act(t.find("option", contains="feature"), "click")
    t.settle()
    r.check("feature" in t.focused()["label"], "click selects the feature branch")
    r.tree("branches", t, prune=volatile, subs=where)
    t.keys("?")
    t.settle()
    r.check(t.focused()["role"] == "menuitem", "the keybindings menu opens with the focus on an item")
    t.keys("commit")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and t.focused().get("value") == "commit", "typing moves the focus to the filter")
    first = t.current()
    r.check(first["role"] == "menuitem", "the filter names the current item")
    t.keys("<down>")
    t.settle()
    second = t.current()
    r.check(t.focused()["role"] == "menuitem" and second["id"] != first["id"], "Down moves the focus to the next item")
    t.keys("<left>")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and t.current()["id"] == second["id"], "Left goes back to the filter, which names the item")
    t.keys("<down>")
    t.settle()
    r.check(t.focused()["role"] == "menuitem", "Down moves the focus to an item again")
    t.keys("<bs>")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and t.focused().get("value") == "commt", "deleting goes back to the filter")
    t.keys("<esc>")
    t.settle()
    if t.find_all("menu"):
        t.keys("<esc>")
        t.settle()
    t.keys("q")
    t.close()
    r.check(t.exit_status == 0, "q exits")
    r.problems("session", t)

r.finish()
