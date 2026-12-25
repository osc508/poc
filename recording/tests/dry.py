"""dry.py PROGRAM...: runs the steps in poc's fake terminal and prints what has the focus after each. No screen reader."""
import os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "harness")); from osc508term import Terminal; from steps import STEPS
D = pathlib.Path(__file__).resolve().parent
K = {"bs": "<bs>", "return": "<enter>", "space": "<space>"}
for p in sys.argv[1:] or STEPS:
    print("##", p)
    with Terminal([sys.executable, str(D / "launch.py"), p], rows=28, cols=90, env={"AFTER": "0"}) as t:
        try: t.wait_for_tree(timeout=40)
        except Exception as e: print("NO TREE", e, bytes(getattr(t, "raw", b""))[-400:]); continue
        t.settle(1.5); seen = 0
        for k, *w in STEPS[p]:
            if k != "start" and k[0] != "w": t.keys(k[1:] if k[0] == "=" else f"<{k}>" if len(k) > 1 and k not in K else K.get(k, k))
            try: t.settle(float(k[1:]) if k[0] == "w" and k[1:].isdigit() else .8)
            except Exception as e: print("  ", k, "ended", type(e).__name__); break
            f = lambda n: n and {a: n.get(a) for a in ("role", "label", "value", "checked") if n.get(a) is not None}
            said = t.announcements[seen:]; seen = len(t.announcements)
            try: a, b = f(t.focused()), f(t.current())
            except Exception: a = b = None
            live = [n.get("label") for n in t.nodes.values() if n.get("role") in ("status", "dialog", "alertdialog")]
            print("  ", k, w, "|", a, "|" if a == b else f"| {b} |", str(said)[:200], live)
