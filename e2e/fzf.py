#!/usr/bin/env python3
"""fzf (~/osc508/fzf-osc508, branch osc508). Build: make install (writes bin/fzf)."""
from common import Run, Terminal, repo

r = Run("fzf")
fzf = r.need(repo("fzf") / "bin" / "fzf", "Run `make install` in fzf-osc508.")

with Terminal(["sh", "-c", f"seq 30 | {fzf}"], isolate=True) as t:
    t.wait_for_tree()
    t.settle()
    r.tree("fullscreen", t)
    r.check(t.focused()["role"] == "combobox" and t.current()["label"] == "1", "focus is on the query, at the first result")
    t.keys("<up>")
    t.settle()
    r.check(t.focused().get("label") == "2", "Up moves the focus to the next result")
    t.keys("<left>")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and t.current()["label"] == "2", "Left goes back to the query, and 2 is still the current item")
    t.keys("<down><up>4")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and t.current()["label"] == "14", "so does typing")
    r.check(t.find("status")["label"] == "3 of 30 results", "typing filters and the status says so")
    r.tree("filtered", t)
    t.act(t.find("option", "24"), "focus")
    t.settle()
    r.check(t.focused().get("label") == "24", "focus action moves the focus to 24")
    t.act(t.find("combobox"), "set_value", value={"value": "2"})
    t.settle()
    r.check(t.focused()["role"] == "combobox", "set_value brings it back to the query")
    r.check(t.find("combobox").get("value") == "2", "set_value replaces the query")
    t.keys("99")
    t.settle()
    r.check(t.focused()["role"] == "combobox" and "active" not in t.focused(), "without a match there is no current item")
    t.keys("<esc>")
    t.close()
    r.check(t.exit_status in (0, 130), "Esc exits")
    r.problems("fullscreen", t)

with Terminal(["sh", "-c", f"seq 30 | {fzf} --height 8"], isolate=True, cursor=(20, 1)) as t:
    t.wait_for_tree()
    t.settle()
    r.check(isinstance(t.region, dict) and t.region.get("rows") == 8, "--height 8 sends an 8-row region")
    r.tree("inline", t)
    t.keys("<esc>")
    t.close()
    r.problems("inline", t)

with Terminal(["sh", "-c", f"seq 30 | {fzf} --height 8 --reverse"], isolate=True, cursor=(20, 1)) as t:
    t.wait_for_tree()
    t.settle()
    r.check(isinstance(t.region, dict) and t.region.get("cursor") == 0, "--reverse sends region cursor 0")
    t.keys("<esc>")
    t.close()

with Terminal(["sh", "-c", f"seq 30 | {fzf}"], isolate=True, support=False) as t:
    t.settle(1)
    t.keys("<esc>")
    t.close()
    r.check(t.stats["sequences"] == 0 and not t.errors, "sends nothing to a terminal without support")

r.finish()
