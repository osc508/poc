#!/usr/bin/env python3
"""molerat (~/osc508/molerat-osc508, branch osc508), through its Ratatui example.

Build: cargo build --example ratatui-pantry-osc508 --features osc508"""
from common import Run, Terminal, repo

r = Run("molerat")
pantry = r.need(repo("molerat") / "target" / "debug" / "examples" / "ratatui-pantry-osc508",
                "Run `cargo build --example ratatui-pantry-osc508 --features osc508`.")


def option(t, name):
    return t.find("option", name)


with Terminal([pantry]) as t:
    t.wait_for_tree()
    t.settle()
    r.tree("start", t)
    r.check(t.modes.get(2509) and t.modes.get(2510), "asks for numeric and text actions")

    t.keys("<down>")
    t.settle()
    r.check(t.focused()["label"] == "Basil", "focus follows the Down key")
    r.check(t.stats["delta"] > 0, "sends only what changed")

    t.act(option(t, "Garlic"), "focus")
    t.settle()
    r.check(t.focused()["label"] == "Garlic", "focus action selects an ingredient")
    t.act(option(t, "Onion"), "click")
    t.settle()
    r.check(option(t, "Onion")["checked"] is True, "click action packs one")
    r.check(t.find("status")["label"] == "1 of 9 packed", "the status says so")

    t.act(t.find("textbox"), "set_value", value={"value": "on"})
    t.settle()
    r.tree("filtered", t)
    t.keys("i")
    t.settle()
    r.check(t.find("textbox")["value"] == "oni", "keys still arrive after the terminal's messages")
    t.keys("<bs><bs><bs>")
    t.settle()

    clear = t.nodes[t.root]["custom_actions"][0]
    t.act(t.root, "custom", custom_id=clear["id"], force=True)
    t.settle()
    r.check(t.find("status")["label"] == "0 of 9 packed", f"custom action {clear['label']!r} works")

    sent, full = t.stats["full"] + t.stats["delta"], t.stats["full"]
    t.idle()
    t.settle()
    t.keys("<down>")
    t.settle()
    r.check(t.stats["full"] + t.stats["delta"] == sent, "idle stops the trees")
    t.demand()
    t.settle()
    r.check(t.stats["full"] == full + 1, "the next demand gets one full tree")

    t.keys("<esc>")
    t.close()
    r.check(t.exited_by_itself and t.drained, "exits by itself and drains")
    r.problems("pantry", t)

# A list that scrolls, so that some options are off screen.
with Terminal([pantry], rows=10) as t:
    t.wait_for_tree()
    t.keys("<down>" * 8)
    t.settle()
    r.tree("scrolled", t)
    t.keys("<esc>")
    t.close()

with Terminal([pantry], support=False) as t:
    t.wait(lambda: "Aubergine" in t.screen_text(20000), "the example to start")
    t.keys("gar")
    t.settle()
    r.check("508;t=" not in t.raw.decode(errors="replace") and not t.modes.get(2508),
            "sends nothing to a terminal without support")
    t.keys("<esc>")
    t.close()
    r.check(t.exited_by_itself, "and works as usual there")

r.finish()
