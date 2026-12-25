#!/usr/bin/env python3
"""wiki-cli (~/osc508/wiki-cli-osc508, branch osc508, with ~/osc508/ink-osc508).

Searches Wikipedia and shows summaries, built with Ink. It's run against a
pretend Wikipedia inside its own process, and with a pretend `open`, so
nothing leaves the machine and no browser opens."""
import atexit
import os
import pathlib
import shutil
import tempfile

from common import HERE, Run, Terminal, repo

r = Run("wiki_cli")
r.need(repo("wiki-cli") / "dist" / "index.js", "Run `npm install --ignore-scripts && npm run build` in wiki-cli-osc508.")
cli = r.need(repo("wiki-cli") / "bin" / "wiki")
node = r.need(os.environ.get("NODE") or shutil.which("node") or "node", "Install Node 22 or set NODE.")

top = pathlib.Path(tempfile.mkdtemp(prefix="osc508-wiki-", dir="/tmp"))
atexit.register(shutil.rmtree, top, True)
opened = top / "opened"
for name in ("open", "xdg-open"):
    (top / name).write_text(f'#!/bin/sh\necho "$@" >> {opened}\n')
    (top / name).chmod(0o755)
env = {"PATH": f"{top}:{os.path.dirname(node)}:/usr/bin:/bin",
       "NODE_OPTIONS": f"--import={HERE.parent / 'harness' / 'fake_wikipedia.mjs'}"}


def start(rows=30, cols=100, **kw):
    return Terminal([node, cli], isolate=True, env=env, cwd=str(top), rows=rows, cols=cols, **kw)


def field(t):
    return t.find("combobox", "Keywords")


def results(t, n):
    t.wait(lambda: len(t.find_all("option")) == n, f"{n} results")
    t.settle()


def search(t, text, n):
    t.act(field(t), "set_value", value={"value": text})
    results(t, n)


def paragraphs(t):
    return [t.nodes[i] for d in t.find_all("document") for i in d.get("children", [])]


def summary(t, start):
    t.wait(lambda: any((n.get("value") or "").startswith(start) for n in paragraphs(t)), "the summary")
    t.settle()


def leave(t):
    t.keys("<c-c>")
    t.close()
    r.check(t.exit_status == 0 and t.drained, "Ctrl+C leaves and drains the terminal's messages")


with start() as t:
    t.wait_for_tree(timeout=20)
    t.settle()
    r.tree("empty", t)
    r.check(t.focus == field(t)["id"], "the search field has focus")

    t.keys("otter")
    results(t, 3)
    r.tree("results", t)
    r.check(t.current()["id"] == field(t)["id"], "typing leaves the user in the field, with no current item")
    r.check(not any(o.get("selected") for o in t.find_all("option")), "and no result selected")
    r.check(field(t).get("controls") == [t.find("listbox")["id"]], "the field names its list all the same")
    t.keys("<enter>")
    t.settle()
    r.check(len(t.find_all("option")) == 3, "Enter does nothing until a result is chosen")
    t.keys("<down>")
    t.settle()
    r.check(t.current().get("label") == "Otter", "the first Down goes to the first result")
    r.check(field(t).get("controls") == [t.find("listbox")["id"]], "and the field still names the list")
    t.keys("<up>")
    t.settle()
    r.check(t.current().get("label") == "Otters in Singapore", "Up goes around to the last one")
    t.keys("<down><down>")
    t.settle()
    r.check(t.current().get("label") == "Otterbein University", "the current item follows the arrow keys")
    r.check(t.focused()["role"] == "option", "the result has the focus")
    t.keys("<left>")
    t.settle()
    r.check(t.current()["id"] == field(t)["id"], "moving the caret returns to the field")
    t.keys("<right><down>")
    t.settle()
    r.check(t.current().get("label") == "Otter", "Down then starts from the first result again")
    t.keys("<bs>")
    t.wait(lambda: field(t).get("value") == "otte", "the deletion")
    r.check(t.current()["id"] == field(t)["id"], "so does typing, before the new results are in")
    t.keys("r")
    results(t, 3)
    t.keys("<down><esc>")
    results(t, 0)
    r.check(field(t).get("value") == "otter" and not field(t).get("expanded"), "Escape closes the list and keeps the text")
    r.check(not field(t).get("controls"), "and the field names no list")
    t.keys("<down>")
    results(t, 3)
    r.check(t.current().get("label") == "Otter", "Down opens it again, at the first result")
    t.keys("<esc>")
    results(t, 0)
    t.keys("<esc>")
    t.wait(lambda: not field(t).get("value"), "the empty field")
    r.check(field(t).get("sel") == {"anchor": 0, "focus": 0}, "a second Escape clears the search")
    t.keys("otter")
    results(t, 3)
    t.act(t.find("option", "Otters in Singapore"), "focus")
    t.settle()
    r.check(t.current().get("label") == "Otters in Singapore", "focusing a result selects it")

    t.act(t.find("option", "Otter"), "click")
    summary(t, "Otter. Otters are")
    r.tree("summary", t)
    r.check(t.focused()["value"].startswith("Otter. Otters are"), "the first paragraph has focus, and starts with the title")
    t.keys("<down>")
    t.wait(lambda: t.focused()["value"].startswith("They can"), "the second paragraph")
    r.check(not paragraphs(t)[0]["value"].startswith("Otter. "), "the arrow keys move between paragraphs, without the title")
    t.act(t.find("button", "Open article in browser"), "click")
    t.wait(opened.exists, "the browser")
    t.settle()
    r.check("https://en.wikipedia.org/?curid=1" in opened.read_text(), "the button opens the article in the browser")
    status = t.find("status")["id"]
    t.act(t.focused(), "dismiss")
    results(t, 3)
    r.check(t.current().get("label") == "Otter", "dismiss returns to the same result")
    r.check(t.find("status")["id"] == status, "the result count is the same element as before, so it isn't announced again")
    t.keys("<enter>")
    summary(t, "Otter. Otters are")
    t.act(t.find("button", "Return to search"), "click")
    results(t, 3)
    r.check(field(t).get("value") == "otter", "so does the button, with the search still there")

    t.keys("<left><left>")
    t.settle()
    r.check(field(t).get("sel") == {"anchor": 3, "focus": 3}, "the caret follows the arrow keys")
    t.act(field(t), "set_selection", value={"anchor": 0, "focus": 0})
    t.settle()
    t.keys("c")
    results(t, 0)
    r.check(field(t).get("value") == "cotter", "set_selection moves the caret that typing uses, and a c is a c")
    r.check(t.find("status").get("value") == "No search results.", "the status says that nothing was found")
    r.check(t.focus == field(t)["id"], "focus goes back to the field without results")
    t.act(field(t), "set_value", value={"value": "👍🏽é"})
    t.settle()
    r.check(field(t).get("sel") == {"anchor": 3, "focus": 3}, "the caret is counted in code points")
    t.keys("<bs><bs>")
    t.settle()
    r.check(not field(t).get("value"), "Backspace deletes an emoji whole")
    r.check(not t.find("status").get("value"), "an empty search has no status")
    search(t, "åre", 1)
    r.check(t.find("status").get("value") == "1 result", "set_value searches")
    leave(t)
    r.problems("wide", t)

# An ordinary small window: the results just fit, and the long summary doesn't.
with start(rows=24, cols=80) as t:
    t.wait_for_tree(timeout=20)
    search(t, "river", 1)
    t.act(t.find("option", "River"), "click")
    summary(t, "River. Paragraph 1 ")
    r.tree("long-summary", t)
    r.check(len(paragraphs(t)) == 12 and paragraphs(t)[-1]["value"].startswith("Paragraph 12 "),
            "a summary that's taller than the screen is in the tree whole")
    t.keys("q")
    results(t, 1)
    t.act(field(t), "set_value", value={"value": "offline"})
    t.wait(lambda: t.find("status").get("value") == "Error fetching search results.", "the error", timeout=20)
    r.check(True, "the status says that the search failed")
    leave(t)
    r.problems("small", t)

# So short that the results push the search field off the screen.
with start(rows=12, cols=80) as t:
    t.wait_for_tree(timeout=20)
    t.keys("otter")
    results(t, 3)
    r.check(t.focused()["role"] == "combobox" and not t.focused().get("bounds"), "the search field is off the screen, and still has the focus")
    t.keys("<down><down>")
    t.settle()
    r.check(t.current().get("label") == "Otterbein University", "the arrow keys still move through the results")
    t.keys("<left>")
    t.settle()
    t.act(field(t), "set_value", value={"value": "river"})
    results(t, 1)
    r.check(t.focused().get("bounds"), "it gets its bounds back when it's on the screen again")
    leave(t)
    r.problems("short", t)

with start(support=False) as t:
    t.wait(lambda: "Keywords" in t.screen_text(), "the search field", timeout=20)
    t.keys("otter")
    t.wait(lambda: "Otterbein" in t.screen_text(), "the results")
    r.check(not t.nodes, "a terminal without support gets no tree")
    t.keys("<c-c>")
    t.close()
    r.check(t.exit_status == 0, "and the app works the same")
    r.problems("no-support", t)

r.finish()
