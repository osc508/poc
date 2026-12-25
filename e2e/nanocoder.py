#!/usr/bin/env python3
"""nanocoder (~/osc508/nanocoder-osc508, branch osc508, with ~/osc508/ink-osc508).

A coding agent built with Ink, run from its own build with its own HOME and
config, against a pretend model on 127.0.0.1. Nothing leaves the machine:
its update check is off and it finds a model catalogue in its cache."""
import atexit
import json
import os
import shutil
import tempfile
import time

from common import Run, Terminal, repo
from fake_model import serve

r = Run("nanocoder")
cli = r.need(repo("nanocoder") / "dist" / "cli.js", "Run `pnpm install && pnpm run build` in nanocoder-osc508.")
node = r.need(os.environ.get("NODE") or shutil.which("node") or "node", "Install Node 22 or set NODE.")

top = tempfile.mkdtemp(prefix="osc508-nanocoder-", dir="/tmp")
atexit.register(shutil.rmtree, top, True)
work, config = os.path.join(top, "project"), os.path.join(top, "config")
os.mkdir(work)
os.mkdir(config)
model = serve()
with open(os.path.join(config, "agents.config.json"), "w") as f:
    json.dump({"nanocoder": {"providers": [{
        "name": "pretend", "baseUrl": f"http://127.0.0.1:{model.server_port}/v1", "models": ["pretend-model"]}]}}, f)
# An up-to-date but empty model catalogue, so that it isn't looked up on the web.
os.makedirs(os.path.join(top, "cache", "nanocoder"))
with open(os.path.join(top, "cache", "nanocoder", "models.json"), "w") as f:
    json.dump({"data": {}, "fetchedAt": time.time() * 1000, "expiresAt": time.time() * 1000 + 86_400_000}, f)
env = {"PATH": f"{os.path.dirname(node)}:/usr/bin:/bin", "NANOCODER_CONFIG_DIR": config,
       "NANOCODER_DATA_DIR": os.path.join(top, "data"), "NANOCODER_NO_UPDATE_CHECK": "1",
       "XDG_CACHE_HOME": os.path.join(top, "cache")}
where = [(r'"[^"\n]*osc508-nano[^"\n]*" @\[[\d,]+\]', '"<path>"'), (r"v\d+\.\d+\.\d+", "v<version>"), (r"for a \w+ \d+s", "for <time>")]


def start(*args):
    return Terminal([node, cli, *args], isolate=True, env=env, cwd=work, rows=30, cols=100)


def welcome(node):
    """The welcome screen has a random tip on it."""
    return node.get("label") == "Conversation"


def message(t):
    return t.find("textbox", "Message")


def quit(t):
    t.keys("<c-c>")
    t.settle(0.5)
    t.keys("<c-c>")
    t.close(timeout=6)


with start() as t:
    t.wait(lambda: t.find_all("alertdialog", "Security Warning"), "the trust dialog", timeout=30)
    t.settle(1)
    r.tree("trust", t, subs=where)
    r.check(t.focused().get("label") == "Yes, proceed", "focus is on the first answer")
    t.act(t.find("option", "No, exit"), "focus")
    t.settle()
    r.check(t.focused().get("label") == "No, exit", "focusing an answer highlights it")
    t.act(t.find("option", "Yes, proceed"), "click")
    t.wait(lambda: t.find_all("textbox", "Message"), "the prompt", timeout=20)
    t.settle(1)
    r.tree("home", t, subs=where, prune=welcome)
    r.check(t.focus == message(t)["id"], "the prompt has focus")

    t.keys("hello")
    t.settle()
    r.check(message(t).get("value") == "hello", "typing shows up as the prompt's value")
    t.keys("<left>")
    t.settle()
    r.check(message(t).get("sel") == {"anchor": 4, "focus": 4}, "the caret follows the arrow keys")
    t.act(message(t), "set_value", value={"value": "héllo 👋 there"})
    t.settle()
    r.check(message(t).get("value") == "héllo 👋 there", "set_value replaces the prompt")
    t.act(message(t), "set_selection", value={"anchor": 0, "focus": 0})
    t.settle()
    t.keys("X")
    t.settle()
    r.check(message(t).get("value") == "Xhéllo 👋 there", "set_selection moves the caret that typing uses")

    t.act(message(t), "set_value", value={"value": "/mo"})
    t.wait(lambda: t.find_all("listbox", "Available commands"), "the command menu")
    t.settle()
    r.tree("commands", t, subs=where, prune=welcome)
    first = t.current()
    r.check(t.focused()["label"] == "Message" and first["role"] == "option", "the prompt keeps the focus, at a command")
    t.keys("<down>")
    t.settle()
    second = t.current()
    r.check(t.focused()["role"] == "option" and second["id"] != first["id"], "Down moves the focus to the next command")
    t.keys("<left>")
    t.settle()
    r.check(t.focused()["label"] == "Message" and t.current()["id"] == second["id"], "Left goes back to the prompt, which names the command")
    t.keys("<right>")
    t.settle()
    t.act(t.find("option", "/model"), "click")
    t.settle()
    r.check(message(t).get("value") == "/model" and not t.find_all("listbox"), "clicking a command completes it")
    t.keys("<enter>")
    t.wait(lambda: t.find_all("dialog"), "the model picker")
    t.settle(1)
    r.tree("model", t, subs=where, prune=welcome)
    t.act(t.find("dialog"), "dismiss")
    t.settle()
    r.check(not t.find_all("dialog"), "dismiss closes the model picker")

    t.keys("hi there")
    t.settle()
    t.keys("<enter>")
    t.wait(lambda: t.find_all("text", contains="pretend model"), "the answer", timeout=20)
    t.settle(1.5)
    r.tree("chat", t, subs=where)

    t.keys("run it")
    t.settle()
    t.keys("<enter>")
    t.wait(lambda: t.find_all("alertdialog", "Tool Approval") and t.find_all("option"), "the approval dialog", timeout=20)
    t.settle(1)
    r.tree("approval", t, subs=where)
    t.act(t.find("option", contains="No, cancel"), "click")
    t.wait(lambda: message(t) if t.find_all("textbox", "Message") else None, "the prompt again", timeout=20)
    t.settle(1)
    r.check(not t.find_all("alertdialog"), "refusing the tool closes the dialog")
    quit(t)
    r.check(t.drained, "leaving drains the terminal's messages")
    r.problems("fullscreen", t)

# The same inside the scrollback, where finished messages are printed above the prompt.
with start("--no-alt-screen") as t:
    t.wait(lambda: t.find_all("textbox", "Message"), "the prompt", timeout=30)
    t.settle(1)
    t.keys("hi there")
    t.settle()
    t.keys("<enter>")
    t.wait(lambda: "pretend" in t.screen_text() and "one" in t.screen_text(), "the answer", timeout=20)
    t.settle(1.5)
    r.tree("inline", t, subs=where)
    quit(t)
    r.check(t.drained, "leaving drains the terminal's messages")
    r.problems("inline", t)

r.finish()
