#!/usr/bin/env python3
"""opencode (~/osc508/opencode-osc508, branch osc508, with ~/osc508/opentui-osc508).

Runs the dev build from source with Bun, with its own HOME and XDG folders,
so the installed opencode's sessions and sign-ins are never read. Nothing is
sent to a model: the script only types into the prompt and opens a dialog."""
import atexit
import os
import shutil
import tempfile

from common import Run, Terminal, repo

r = Run("opencode")
cli = r.need(repo("opencode") / "packages" / "cli", "Clone opencode-osc508 and run `bun install`.")
bun = os.environ.get("BUN") or shutil.which("bun") or os.path.expanduser("~/.local/share/mise/installs/bun/1.4.4/bin/bun")
r.need(bun, "Install Bun or set BUN.")
r.need(repo("opencode") / "node_modules", "Run `bun install` in opencode-osc508.")

work = os.path.join(tempfile.mkdtemp(prefix="osc508-opencode-"), "project")
os.mkdir(work)
atexit.register(shutil.rmtree, os.path.dirname(work), True)
env = {"PATH": f"{os.path.dirname(bun)}:/usr/bin:/bin"}
# The project path is shortened to fit, the placeholder suggests a random task,
# and the theme panel times start-up.
where = [(r'placeholder="Ask anything… \\"[^"\\]*\\""', 'placeholder="Ask anything… <suggestion>"'), (r'/…/\S*project\b', '<project>'), (r'"[^"]*/project"', '"<project>"'), (r"Init [\d.]+ ms", "Init <time>")]

with Terminal([bun, "run", "src/index.ts", "--standalone", work], isolate=True, env=env, cwd=cli,
              rows=30, cols=120) as t:
    t.wait(lambda: t.find_all("textbox", "Message"), "the prompt", timeout=60)
    t.settle(1)
    r.tree("home", t, subs=where)
    prompt = t.find("textbox", "Message")
    r.check(t.focus == prompt["id"], "the prompt has focus")
    t.keys("hello")
    t.settle()
    r.check(t.find("textbox", "Message").get("value") == "hello", "typing shows up as the prompt's value")
    t.act(t.find("textbox", "Message"), "set_value", value={"value": "replaced"})
    t.settle()
    r.check(t.find("textbox", "Message").get("value") == "replaced", "set_value replaces the prompt")
    t.act(t.find("textbox", "Message"), "set_selection", value={"anchor": 0, "focus": 0})
    t.settle()
    r.check(t.find("textbox", "Message").get("sel") == {"anchor": 0, "focus": 0}, "set_selection moves the caret")
    t.act(t.find("button", "Theme"), "click")
    t.settle(1)
    r.check(bool(t.find_all("button", "Switch to light")), "clicking Theme opens the theme panel")
    t.keys("<c-p>")
    t.settle(1)
    dialogs = t.find_all("dialog", "Commands")
    r.check(len(dialogs) == 1 and t.focused()["role"] == "combobox" and t.current()["role"] == "option",
            "Ctrl-P opens the command palette, focus on its search field, at a command")
    if dialogs:
        r.tree("commands", t, subs=where)
        t.keys("open diff")
        t.settle()
        r.check(t.current().get("label") == "Open diff viewer", "typing filters the commands")
        t.keys("<down>")
        t.settle()
        r.check(t.focused()["role"] == "option", "Down moves the focus to a command")
        t.keys("<left>")
        t.settle()
        r.check(t.focused()["role"] == "combobox" and t.current()["role"] == "option", "Left goes back to the search field, which names the command")
        t.keys("<down>")
        t.settle()
        t.keys("<bs>")
        t.settle()
        r.check(t.focused()["role"] == "combobox" and t.focused().get("value") == "open dif", "deleting goes back to the search field")
        t.act(dialogs[0], "dismiss")
        t.settle()
        r.check(not t.find_all("dialog"), "dismiss closes the palette")
    t.keys("<c-c>")
    t.settle(0.5)
    t.keys("<c-c>")
    t.close(timeout=5)
    r.problems("session", t)

r.finish()
