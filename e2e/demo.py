#!/usr/bin/env python3
"""The demo program under the fake terminal: a quick check of the harness itself."""
from common import DEMO, Run, Terminal

r = Run("demo")
prog = ["python3", str(DEMO / "list.py")]

with Terminal(prog, isolate=True) as t:
    t.wait_for_tree(min_nodes=5)
    t.settle()
    r.tree("start", t)
    t.keys("<down>")
    t.settle()
    r.check(t.focused()["label"] == "beta", "Down moves focus to beta")
    t.act(t.find("option", "delta"), "click")
    t.settle()
    r.check(t.focused()["label"] == "delta", "click moves focus to delta")
    r.check(t.announcements[-1:] == [{"text": "Picked delta", "priority": "polite"}], "click announces the pick")
    t.act(t.find("searchbox"), "set_value", value={"value": "ta"})
    t.settle()
    r.check([n["label"] for n in t.find_all("option")] == ["beta", "delta"], "set_value filters the list")
    r.tree("filtered", t)
    t.keys("q")
    t.close()
    r.check(t.exit_status == 0, "q exits cleanly")
    r.check(t.drained is True, "drains before exiting")
    r.problems("fullscreen", t)

with Terminal(prog + ["--big"], isolate=True) as t:
    t.wait_for_tree()
    t.settle()
    r.check(t.stats["chunked"] >= 1, "big trees arrive in chunks")
    t.keys("<down>")
    t.settle()
    r.check(t.stats["delta"] >= 1 and t.focused()["label"] == "beta", "chunked incremental update applies")
    t.keys("q")
    t.close()
    r.problems("big", t)

with Terminal(prog + ["--inline"], isolate=True) as t:
    t.wait_for_tree()
    t.settle()
    r.check(t.region == {"rows": 6, "cursor": 0}, "inline mode sends a region")
    t.keys("q")
    t.close()
    r.problems("inline", t)

with Terminal(prog, isolate=True, support=False) as t:
    t.settle(1)
    t.keys("q")
    t.close()
    r.check(t.stats["sequences"] == 0 and not t.errors, "sends nothing to a terminal without support")

r.finish()
