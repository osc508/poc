#!/usr/bin/env python3
"""Tests for the harness itself: small fake programs that break the spec on
purpose, to show the harness notices. Run: python3 harness/test_osc508term.py"""
import base64
import json
import sys
import textwrap
import unittest

from osc508term import Terminal, check_tree, parse_keys

PRELUDE = textwrap.dedent('''
    import base64, json, os, re, select, sys, termios, time, tty
    fd = 0
    tty.setraw(fd)
    def out(b): os.write(1, b if isinstance(b, bytes) else b.encode())
    def read_until(pat, t=2):
        buf, end = b"", time.time() + t
        while time.time() < end and not re.search(pat, buf):
            r, _, _ = select.select([fd], [], [], 0.05)
            if r: buf += os.read(fd, 4096)
        return buf
    def b64(o): return base64.b64encode(json.dumps(o).encode()).decode().rstrip("=")
    def update(o, extra=""):
        out("\\x1b]508;t=update" + (":f=1" if o.get("full") else "") + extra + key + ";" + b64(o) + "\\x1b\\\\")
    key = ""
    def enable():
        global key
        out("\\x1b[?2508$p\\x1b[c"); read_until(rb"\\x1b\\[\\?[\\d;]*c")
        out("\\x1b[?2508h"); got = read_until(rb"508;2y")
        m = re.search(rb"508;1;1;\\d+;\\d+;\\d+;\\d+;(\\d+);(\\d+);(\\d+)y", got)
        key = ":k=" + b".".join(m.groups()).decode() if m else ""
    def drain():
        out("\\x1b[?2508l\\x1b[c"); read_until(rb"\\x1b\\[\\?[\\d;]*c")
    TREE = {"seq": 1, "full": True, "root": 1, "focus": 2, "name": "t", "nodes": [
        {"id": 1, "role": "list", "children": [2]},
        {"id": 2, "role": "listitem", "label": "one", "actions": ["click"], "bounds": [0, 0, 10, 1]}]}
''')


def run(body, **kw):
    t = Terminal([sys.executable, "-c", PRELUDE + textwrap.dedent(body)], isolate=True, **kw)
    t.close(timeout=4)
    return t


def has(problems, text):
    return any(text in p for p in problems)


class Good(unittest.TestCase):
    def test_clean_program(self):
        t = run("enable(); update(TREE); time.sleep(0.2); drain()")
        self.assertEqual(t.errors, {})
        self.assertEqual(t.warnings, {})
        self.assertEqual([n["label"] for n in t.find_all("listitem")], [])  # tree dropped at exit
        self.assertTrue(t.drained)
        self.assertEqual(t.stats["full"], 1)

    def test_chunked(self):
        t = run('''
            enable()
            p = b64(TREE)
            out(f"\\x1b]508;t=update:f=1:i=5:n=0:m=1{key};{p[:10]}\\x1b\\\\")
            out(f"\\x1b]508;t=update:f=1:i=5:n=1{key};{p[10:]}\\x1b\\\\")
            time.sleep(0.2); drain()''')
        self.assertEqual(t.errors, {})
        self.assertEqual(t.stats["chunked"], 1)


    def test_terminal_without_keys(self):
        t = run("enable(); update(TREE); time.sleep(0.2); drain()", keyed=False)
        self.assertEqual(t.errors, {})
        self.assertEqual(t.stats["full"], 1)


class Bad(unittest.TestCase):
    def test_without_the_key(self):
        t = run("enable(); key = ''; update(TREE); drain()")
        self.assertTrue(has(t.errors, "without the key"))
        self.assertEqual(t.stats["full"], 0)

    def test_wrong_key(self):
        t = run("enable(); update(TREE, ':k=1.2.3'); key = ':k=1.2.3'; update(TREE); drain()")
        self.assertTrue(has(t.errors, "with the wrong key"))
        self.assertEqual(t.stats["full"], 1)

    def test_a_key_from_nowhere(self):
        t = run("enable(); update(TREE, ':k=1.2.3'); drain()", keyed=False)
        self.assertTrue(has(t.errors, "didn't give"))

    def test_new_names(self):
        t = Terminal([sys.executable, "-c", PRELUDE + textwrap.dedent('''
            enable()
            update(dict(TREE, nodes=[{"id": 1, "role": "list", "children": [2]},
                {"id": 2, "role": "textbox", "secret": True, "active_descendant": 1, "selection": {"anchor": 0, "focus": 0}}]))
            time.sleep(0.3); drain()''')], isolate=True)
        t.wait_for_tree()
        self.assertEqual([k for k in ("protected", "active", "sel") if k in t.nodes[2]], ["protected", "active", "sel"])
        t.close()

    def test_update_before_enable(self):
        t = run("update(TREE)")
        self.assertTrue(has(t.errors, "while no session was enabled"))

    def test_no_drain(self):
        t = run("enable(); update(TREE); out('\\x1b[?2508l')")
        self.assertTrue(has(t.errors, "didn't drain"))

    def test_seq_gap_triggers_demand(self):
        t = run('''
            enable(); update(TREE)
            update({"seq": 3, "nodes": []})
            read_until(rb"508;2y"); drain()''')
        self.assertTrue(has(t.errors, "seq 3 after 1"))
        self.assertEqual(sum(1 for e in t.events if e[1] == "demand"), 2)

    def test_missing_child(self):
        t = run('''
            enable()
            bad = dict(TREE, nodes=[{"id": 1, "role": "list", "children": [2, 9]}, TREE["nodes"][1]])
            update(bad); drain()''')
        self.assertTrue(has(t.errors, "child 9"))

    def test_two_parents(self):
        self.assertIn("more than one parent", check_tree(
            {1: {"children": [2, 3]}, 2: {"children": [3]}, 3: {}}, 1)[0])

    def test_f_flag_mismatch(self):
        t = run('enable(); update(dict(TREE, full=False), ":f=1"); drain()')
        self.assertTrue(has(t.errors, "doesn't match"))

    def test_protected_value_and_lints(self):
        t = run('''
            enable()
            update(dict(TREE, nodes=[{"id": 1, "role": "list", "children": [2]},
                {"id": 2, "role": "textbox", "protected": True, "value": "hunter2", "actions": ["poke"]}]))
            drain()''')
        self.assertTrue(has(t.errors, "protected node carries a value"))
        self.assertTrue(has(t.errors, "unknown action 'poke'"))
        self.assertTrue(has(t.warnings, "without a label"))
        self.assertTrue(has(t.warnings, "without bounds"))

    def test_oversized_sequence(self):
        t = run('enable(); update(dict(TREE, name="x" * 5000)); drain()')
        self.assertTrue(has(t.errors, "over the 4 KiB chunk size"))

    def test_interleaved_chunks(self):
        t = run('''
            enable(); p = b64(TREE)
            out(f"\\x1b]508;t=update:f=1:i=1:n=0:m=1{key};{p[:10]}\\x1b\\\\")
            out(f"\\x1b]508;t=update:f=1:i=2:n=0{key};{p}\\x1b\\\\")
            drain()''')
        self.assertTrue(has(t.errors, "interleaved"))
        self.assertEqual(t.stats["full"], 1)

    def test_unsupported_terminal(self):
        t = run("enable(); update(TREE); drain()", support=False)
        self.assertTrue(has(t.errors, "isn't supported"))


class Keys(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_keys("a<down><c-c><enter>"), b"a\x1b[B\x03\r")
        self.assertEqual(parse_keys("\\x1b"), b"\x1b")


class Actions(unittest.TestCase):
    def test_numeric_and_text(self):
        t = Terminal([sys.executable, "-c", PRELUDE + textwrap.dedent('''
            enable(); out("\\x1b[?2509h\\x1b[?2510h")
            tree = json.loads(json.dumps(TREE)); tree["nodes"][1]["actions"] = ["click", "set_value"]
            update(tree)
            got = read_until(rb"\\x1b\\\\", 3)
            m = re.search(rb"508;4;0;2;1y", got)
            label = "clicked" if m else "no click"
            if b"do=set_value" in got:
                label += " " + json.loads(base64.b64decode(got.split(b";")[-1][:-2] + b"==").decode())["value"]
            tree["seq"] = 2; tree["full"] = False; tree["nodes"][1]["label"] = label; del tree["root"]
            update(tree); time.sleep(0.3); drain()''')], isolate=True)
        t.wait_for_tree()
        t.act(2, "click")
        t.act(2, "set_value", value={"value": "hi"})
        t.wait(lambda: t.nodes.get(2, {}).get("label") != "one", "the program's answer")
        self.assertEqual(t.nodes[2]["label"], "clicked hi")
        t.close()
        self.assertEqual(t.errors, {})


if __name__ == "__main__":
    unittest.main()
