#!/usr/bin/env python3
"""Ink (~/osc508/ink-osc508, branch osc508): React apps with a tree, and the terminal's messages.

Build: npm install (the TypeScript library is ../typescript; run `bun run build` there first)

First, Ink's use-terminal-sequence example gets what an OSC 508 terminal sends a program, mixed in
with keys and cut up in awkward places. Stock Ink 8 drops the CSI ones, so an app can't answer
them, and types out the OSC ones. Then its osc508 example, a small task list, is driven through
its tree, inline and fullscreen."""
import json
import os
import re
import shutil

from common import Run, Terminal, repo

r = Run("ink")
ink = r.need(repo("ink"), "Clone ink-osc508 and run `npm install`.")
r.need(repo("ink") / "node_modules" / "tsx", "Run `npm install` in ink-osc508.")
r.need(repo("ink") / "node_modules" / "osc508" / "dist" / "index.js", "Run `bun run build` in ~/osc508/typescript.")
node = r.need(os.environ.get("NODE") or shutil.which("node") or "node", "Install Node 22 or set NODE.")


def start(example, *args, cols=80, **kw):
    return Terminal([node, "--import=tsx", f"examples/{example}/index.ts", *args], cwd=ink, isolate=True,
                    env={"PATH": f"{os.path.dirname(node)}:/usr/bin:/bin"}, rows=24, cols=cols, **kw)


ESC = "\x1b"
OSC = f"{ESC}]508;t=action:node=2:do=set_value;eyJ2YWx1ZSI6ImNhcmdvIHQifQ{ESC}\\"
inputs = ["a", f"{ESC}[?2508;2$y", f"{ESC}[?508;1;1;4;1024;10000;7y", f"{ESC}[?508;2y", "b",
          f"{ESC}[?508;4;0;6;1y", OSC, f"{ESC}[?508;3y", "c"]


def shown(data):
    return ("Sequence: " if data.startswith(ESC) else "Key: ") + json.dumps(data)


def events(t):
    return re.findall(r"(?:Sequence|Key): \"(?:[^\"\\]|\\.)*\"(?: with Alt)?", t.screen_text(20000))


with start("use-terminal-sequence", support=False, cols=200) as t:
    t.wait(lambda: "Press any key" in t.screen_text(), "the example to start", timeout=20)
    t.settle()

    def sends(what, *writes, expect, pause=0.2):
        t.text.clear()
        for data in writes:
            t.write(data.encode())
            t.settle(pause)
        t.settle(0.5)
        got = events(t)
        if not r.check(got == expect, what):
            print("       got", *got, sep="\n         ")

    sends("messages and keys arrive in order, each whole", *inputs, expect=[shown(i) for i in inputs])
    sends("they do in a single write too", "".join(inputs),
          expect=[shown(i) for i in inputs])
    sends("a message that stalls halfway for half a second is still one message", OSC[:20], OSC[20:],
          expect=[shown(OSC)], pause=0.5)
    sends("Alt+] is still a key", f"{ESC}]", expect=['Key: "]" with Alt'])
    t.text.clear()
    t.write(OSC[:20].encode())
    # Ink drops it after a second, and settle can return after half its time.
    t.settle(2.5)
    t.write(b"z")
    t.settle(0.5)
    r.check(events(t) == ['Key: "z"'], "half a message that never ends is dropped, not typed")
    t.keys("q")
    t.close()

for mode, args in (("inline", []), ("fullscreen", ["--fullscreen"])):
    with start("osc508", *args) as t:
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
        t.act(t.find("button", "Archive finished tasks"), "click")
        t.settle()
        r.check(not t.find_all("checkbox", "Call the library"), "the button archives finished tasks")
        r.tree(f"{mode}-archived", t)
        t.keys("<esc>")
        t.close()
        r.check(t.exit_status == 0 and t.drained, "leaving drains the terminal's messages")
        r.problems(mode, t)

with start("osc508", support=False) as t:
    t.wait(lambda: "Water the plants" in t.screen_text(), "the example to start", timeout=20)
    t.settle(1)
    r.check(not t.nodes, "a terminal without support gets no tree")
    t.keys("<esc>")
    t.close()
    r.problems("no-support", t)

r.finish()
