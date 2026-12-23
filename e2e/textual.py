#!/usr/bin/env python3
"""Textual (~/osc508/textual-osc508, branch osc508): Python apps with a tree, and the terminal's
messages.

Build: uv venv && uv pip install -e . -e ../python

First, Textual's key printer gets what an OSC 508 terminal sends a program, mixed in with keys and
cut up in awkward places. Stock Textual types the messages into the app. Then the tasks example is
driven through its tree, fullscreen and inline, and Textual's own command palette."""
import re

from common import Run, Terminal, repo

r = Run("textual")
textual = r.need(repo("textual"), "Clone textual-osc508.")
python = r.need(repo("textual") / ".venv/bin/python", "Run `uv venv` and `uv pip install -e . -e ../python`.")

KEYS = """
from textual.app import App
class Keys(App):
    def on_key(self, event):
        self.keys = [*getattr(self, "keys", []), event.key]
        if event.key == "q":
            self.exit("Keys: " + " ".join(self.keys))
print(Keys().run())
"""
INLINE = "import sys; sys.path.insert(0, 'examples'); from tasks import TasksApp; TasksApp().run(inline=True)"


def start(*args, **kw):
    return Terminal([python, *args], cwd=textual, isolate=True, rows=24, cols=80, **kw)


ESC = "\x1b"
OSC = f"{ESC}]508;t=action:node=2:do=set_value;eyJ2YWx1ZSI6ImNhcmdvIHQifQ{ESC}\\"
inputs = ["a", f"{ESC}[?2508;2$y", f"{ESC}[?508;1;1;4;1024;10000;7y", f"{ESC}[?508;2y", "b",
          f"{ESC}[?508;4;0;6;1y", OSC, f"{ESC}[?508;3y", "c"]


def keys(what, *writes, expect, pause=0.2, support=False):
    with start("-c", KEYS, support=support) as t:
        t.wait(lambda: t.queried, "the app to start", timeout=20)
        t.settle()
        for data in writes:
            t.write(data.encode())
            t.settle(pause)
        t.write(b"q")
        t.wait(lambda: "Keys: " in t.screen_text(), "the app to leave")
        got = re.search(r"Keys: (.*?)\s*$", t.screen_text(), re.M).group(1)
        if not r.check(got == expect, what):
            print("       got", got)
        t.close()


keys("messages aren't typed", *inputs, expect="a b c q")
keys("they aren't in a single write either", "".join(inputs), expect="a b c q")
keys("nor is a message that stalls halfway for half a second", OSC[:20], OSC[20:], expect="q", pause=0.5)
keys("half a message that never ends is dropped", OSC[:20], "z", expect="z q", pause=2.5)

for mode, args in (("fullscreen", ["examples/tasks.py"]), ("inline", ["-c", INLINE])):
    with start(*args) as t:
        t.wait_for_tree(timeout=20, min_nodes=5)
        t.settle()
        r.tree(mode, t)
        field = t.find("textbox", "New task")
        r.check(t.focus == field["id"], "the text field has focus")
        t.keys("Paint")
        t.settle()
        r.check(t.find("textbox").get("value") == "Paint", "typing shows up as the field's value")
        t.act(t.find("textbox"), "set_value", value={"value": "Sørg for 👍"})
        t.settle()
        r.check(t.find("textbox").get("value") == "Sørg for 👍", "set_value replaces it")
        r.check(t.find("textbox").get("sel") == {"anchor": 10, "focus": 10}, "the caret is counted in code points")
        t.keys("<enter>")
        t.settle()
        r.check(bool(t.find_all("checkbox", "Sørg for 👍")), "Enter adds the task")
        library = t.find("checkbox", "Call the library")
        t.act(library, "click")
        t.settle()
        r.check(t.find("checkbox", "Call the library").get("checked") is True, "click ticks a task")
        t.act(library, "focus")
        t.settle()
        r.check(t.focus == library["id"], "focus moves to a task, which kept its id")
        t.act(t.find("button", "Archive finished tasks", actions=["click", "focus"]), "click")
        t.settle()
        r.check(not t.find_all("checkbox", "Call the library"), "the button archives finished tasks")
        r.check("Archived 1" in str(t.announcements), "and that is announced")
        r.tree(f"{mode}-archived", t)
        t.keys("<c-p>")
        t.settle(1)
        r.check(t.find("dialog", "Command palette") is not None, "the command palette is a dialog")
        r.check(t.focused().get("role") == "combobox", "its field has the focus")
        r.check(t.current().get("role") == "option", "and points at a command")
        t.keys("quit")
        t.settle(1)
        r.tree(f"{mode}-palette", t)
        t.keys("<enter>")
        t.wait(lambda: t.exit_status is not None or t.drained, "the app to leave")
        t.close()
        r.check(t.exit_status == 0 and t.drained, "leaving drains the terminal's messages")
        r.problems(mode, t)

with start("examples/tasks.py", support=False) as t:
    t.wait(lambda: "Water the plants" in t.screen_text(), "the example to start", timeout=20)
    t.settle(1)
    r.check(not t.nodes, "a terminal without support gets no tree")
    t.keys("<esc>")
    t.close()
    r.problems("no-support", t)

r.finish()
