#!/usr/bin/env python3
"""Run the spec's acid test in GNOME Terminal, with Orca listening.

The Linux counterpart of acid-test/runner/run.py in the spec repository,
which has to be cloned next to this one. It reads the terminal's elements
over AT-SPI and Orca's speech from its debug log, and hands them to the same
cases and checks. Run it inside linux-session.sh:

    harness/linux-session.sh python3 harness/acid_linux.py --program ./acid-test
    harness/linux-session.sh python3 harness/acid_linux.py --program ./acid-test --part 1/4 --json out.json

The checks name macOS attributes, so what AT-SPI says is translated to the
nearest of those. Text offsets become UTF-16 offsets, as the cases expect.

Reading the 1,998 items of `wide` takes minutes, so run that case on its own.
GTK 4 has no actions on nodes, so every check that needs one fails.

GNOME_TERMINAL_PREFIX (~/out/gt) and VTE_PREFIX (~/out/vte) are where the
terminal and the patched VTE are installed.
"""
import argparse
import json
import os
import pathlib
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
ACID = pathlib.Path(os.environ.get("ACID_TEST", HERE.parent.parent / "spec/acid-test"))
sys.path[:0] = [str(HERE), str(ACID / "runner"), str(ACID / "cases")]

import atspi_tree as at  # noqa: E402
from atspi_tree import Atspi, GLib  # noqa: E402
from cases import CASES  # noqa: E402
from record import record  # noqa: E402
from view import View  # noqa: E402

PREFIX = pathlib.Path(os.environ.get("GNOME_TERMINAL_PREFIX", pathlib.Path.home() / "out/gt"))
VTE = pathlib.Path(os.environ.get("VTE_PREFIX", pathlib.Path.home() / "out/vte"))
S = Atspi.StateType
STATES = {"AXFocused": S.FOCUSED, "AXSelected": S.SELECTED, "checked": S.CHECKED, "mixed": S.INDETERMINATE, "pressed": S.PRESSED,
          "busy": S.BUSY, "required": S.REQUIRED, "invalid": S.INVALID_ENTRY, "readonly": S.READ_ONLY, "editable": S.EDITABLE,
          "multiline": S.MULTI_LINE, "multiselectable": S.MULTISELECTABLE, "expandable": S.EXPANDABLE, "modal": S.MODAL}
ROLES = {"button": "AXButton", "push button": "AXButton", "password text": "AXTextField/AXSecureTextField", "frame": "AXWindow",
         "tree item": "AXRow/AXOutlineRow", "table row": "AXRow", "label": "AXStaticText", "static": "AXStaticText"}
KEYS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right", "delete": "BackSpace", "return": "Return", "tab": "Tab"}


def quiet(call, *args):
    """What an AT-SPI call returns, or None where the terminal has no answer."""
    try:
        return call(*args)
    except GLib.Error:
        return None


def utf16(text, offset):
    return len(text[:offset].encode("utf-16-le")) // 2


def attrs_of(node):
    role = node.get_role_name()
    states = node.get_state_set()
    a = {"AXTitle": node.get_name(), "AXHelp": node.get_description(), "role": role, **{k: states.contains(s) for k, s in STATES.items()}}
    a["AXEnabled"] = states.contains(S.SENSITIVE) or states.contains(S.ENABLED)
    if states.contains(S.EXPANDABLE) or states.contains(S.EXPANDED):
        a["AXExpanded"] = a["AXDisclosing"] = states.contains(S.EXPANDED)
    more = quiet(node.get_attributes) or {}
    a.update({f"attribute {k}": v for k, v in more.items()})
    a["AXPlaceholderValue"] = more.get("placeholder-text")
    if "posinset" in more:
        a["AXIndex"] = int(more["posinset"]) - 1
    if "level" in more:
        a["AXDisclosureLevel"] = int(more["level"]) - 1
    for name, keys in (("AXRowCount", ("rowcount", "rows")), ("AXRowIndexRange", ("rowindex", "row"))):
        got = next((int(more[k]) for k in keys if k in more), None)
        if got is not None:
            a[name] = got if name == "AXRowCount" else [got, 1]
    locale = quiet(node.get_object_locale)
    if locale and locale.split(".")[0] != (os.environ.get("LANG") or "C").split(".")[0]:  # its own, not the terminal's
        a["AXLanguage"] = locale
    text = node.get_text_iface()
    if text is not None:
        value = Atspi.Text.get_text(node, 0, Atspi.Text.get_character_count(node))
        a["AXValue"] = value
        caret = Atspi.Text.get_caret_offset(node)
        start = end = caret
        if quiet(Atspi.Text.get_n_selections, node):
            r = Atspi.Text.get_selection(node, 0)
            start, end = r.start_offset, r.end_offset
        if caret >= 0:
            a["AXSelectedTextRange"] = [utf16(value, start), utf16(value, end) - utf16(value, start)]
            a["AXSelectedText"] = value[start:end]
            a["AXInsertionPointLineNumber"] = value[:caret].count("\n")
    if node.get_value_iface() is not None:
        a["AXValue"] = a.get("AXValue") or quiet(Atspi.Value.get_current_value, node)
        a["AXMinValue"], a["AXMaxValue"] = quiet(Atspi.Value.get_minimum_value, node), quiet(Atspi.Value.get_maximum_value, node)
        a["AXValueDescription"] = quiet(Atspi.Value.get_text, node)
    a["AXRole"] = ROLES.get(role, role)
    if role == "combo box":
        a["AXRole"] = "AXComboBox" if a["editable"] else "AXPopUpButton"
    elif role in ("text", "entry", "text box") and a["multiline"]:
        a["AXRole"] = "AXTextArea"
    r = quiet(node.get_extents, Atspi.CoordType.WINDOW)
    if r is not None:
        a["AXPosition"], a["AXSize"] = [r.x, r.y], [r.width, r.height]
    return a


class Runner:
    def __init__(self, program, raw, orca):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="acid-"))
        self.program = [os.path.abspath(program), *(["--raw"] if raw else [])]
        self.orca, self.orca_at, self.notes, self.last = None, 0, [], []
        if orca:
            env = {**os.environ, **{f"XDG_{k}_HOME": str(self.dir / k) for k in ("CONFIG", "CACHE", "DATA", "STATE")}}
            # Orca stops any other Orca it can see, so it only gets to see its own processes.
            self.orca = subprocess.Popen(["unshare", "--user", "--map-current-user", "--pid", "--fork", "--kill-child", "--mount-proc",
                                          "orca", f"--debug-file={self.dir}/orca"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(5)

    def start(self):
        sock = str(self.dir / "control")
        server = socket.socket(socket.AF_UNIX)
        server.bind(sock)
        server.listen(1)
        server.settimeout(20)
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.dir / "config"), "GSETTINGS_BACKEND": "memory", "LD_LIBRARY_PATH": str(VTE / "lib64"),
               "XDG_DATA_DIRS": f"{PREFIX}/share:/usr/local/share:/usr/share"}
        self.log = open(self.dir / "terminal.log", "w+")
        binary = next(PREFIX.glob("lib*/gnome-terminal-server"))
        self.terminal = subprocess.Popen([str(binary), "--app-id", "test.Acid"], env=env, stdout=self.log, stderr=self.log)
        # A window asked for before the server is ready is lost.
        subprocess.run(["gdbus", "wait", "--session", "--timeout", "10", "test.Acid"], check=True)
        command = f"exec {shlex.join(self.program)} --control {sock} 2>{self.dir}/acid.log"
        subprocess.run([str(PREFIX / "bin/gnome-terminal"), "--app-id", "test.Acid", "--geometry", "90x28", "--title", "acid", "--",
                        "sh", "-c", command], env=env, check=True, stdout=self.log, stderr=self.log)
        self.conn = server.accept()[0]
        self.conn.settimeout(20)
        self.file = self.conn.makefile("r")
        subprocess.run(["xdotool", "search", "--sync", "--onlyvisible", "--name", ".", "windowfocus"], check=True)
        self.app = at.find_app("gnome-terminal", 15)
        # Always ask the terminal, as what's remembered may be out of date.
        self.app.set_cache_mask(Atspi.Cache.NONE)
        self.listener = Atspi.EventListener.new(self.on_event)
        for kind in ("object:announcement", "object:selection-changed", "object:property-change:accessible-name", "object:state-changed:focused",
                     "object:active-descendant-changed"):
            self.listener.register(kind)
        hello = json.loads(self.file.readline())
        if not hello["supported"]:
            raise SystemExit("the terminal says it doesn't support OSC 508")
        self.dump()  # the terminal learns that something is reading
        self.spin(1)

    def on_event(self, e):
        note = {"name": e.type}
        if e.type.startswith("object:announcement"):
            note["announcement"] = str(e.any_data)
            note["priority"] = 90 if e.detail1 == 2 else 50
        elif "accessible-name" in e.type:
            note["AXTitle"] = str(e.any_data)
        elif "selection-changed" in e.type:
            note["name"] = "AXSelectedChildrenChanged"
        self.notes.append(note)

    def spin(self, seconds):
        end = time.monotonic() + seconds
        context = GLib.MainContext.default()
        while time.monotonic() < end:
            while context.pending():
                context.iteration(False)
            time.sleep(0.01)

    def heard(self):
        """What Orca has said since the last time."""
        with open(self.dir / "orca", errors="replace") as f:
            f.seek(self.orca_at)
            new = f.read()
            new = new[:new.rfind("\n") + 1]
            self.orca_at += len(new.encode())
        return re.findall(r"SPEECH OUTPUT: '(.*?)' ?\{'", new, re.S)

    def listen(self, seconds, still=1.0):
        out, start, last = [], time.monotonic(), time.monotonic()
        while time.monotonic() < start + 9:
            self.spin(0.05)
            new = self.heard()
            if new:
                out, last = out + new, time.monotonic()
            if time.monotonic() - start >= seconds and time.monotonic() - last >= still:
                break
        return out

    def dump(self):
        """The window, what's between it and the terminal, and all that's in the terminal."""
        self.spin(0.02)
        term = at.find_role(self.app, "terminal")
        path, node = [], term
        while node is not None and node.get_role_name() not in ("application", "desktop frame"):
            path.insert(0, node)
            node = node.get_parent()
        self.last, out, focused = [], [], []

        def add(node, parent):
            i = len(out)
            a = attrs_of(node)
            actions = []
            if node.get_action_iface() is not None:
                actions = [Atspi.Action.get_action_name(node, k) for k in range(Atspi.Action.get_n_actions(node))]
            out.append({"attrs": a, "actions": actions, "settable": [], "parent": parent})
            self.last.append(node)
            if a["AXFocused"]:
                focused.append(i)
            return i

        def walk(node, parent):
            i = add(node, parent)
            for k in range(node.get_child_count()):
                kid = quiet(node.get_child_at_index, k)
                if kid is not None:
                    walk(kid, i)

        for node in path[:-1]:
            add(node, len(out) - 1)
        sys.setrecursionlimit(5000)
        walk(term, len(out) - 1)
        for i, e in enumerate(out):  # what macOS lists on the table or tree itself
            if e["attrs"]["role"] in ("table", "tree", "tree table"):
                rows = []
                for j, x in enumerate(out):
                    p = x["parent"]
                    while p > i:
                        p = out[p]["parent"]
                    if p == i and x["attrs"]["role"] in ("table row", "tree item"):
                        rows.append({"ref": j})
                e["attrs"]["AXRows"] = rows
        # The terminal says it has the focus as well, whatever is in it.
        inner = [i for i in focused if i >= len(path)]
        self.several = len(inner) > 1
        notes, self.notes = self.notes, []
        return {"elements": out, "focused": (inner or focused or [None])[-1], "front": True, "notes": notes, "repeated": None}

    def ask(self, **q):
        self.conn.sendall(json.dumps(q).encode() + b"\n")
        a = json.loads(self.file.readline())
        if "error" in a:
            raise RuntimeError(a["error"])
        return a

    def do(self, op, dump):
        kind, *rest = op
        if kind == "type":
            subprocess.run(["xdotool", "type", "--delay", "350", rest[0]], check=True)
            return "pressed"
        if kind == "key":
            subprocess.run(["xdotool", "key", KEYS[rest[0]]], check=True)
            time.sleep(0.35)
            return "pressed"
        if kind != "hit":
            return "not offered"  # GTK 4 has no actions and no way to set text on anything but a widget
        els = [e for e in dump["elements"] if rest[0] in str(e["attrs"]["AXTitle"])]
        if not els:
            return "no element"
        i = dump["elements"].index(els[-1])
        (x, y), (w, h) = els[-1]["attrs"]["AXPosition"], els[-1]["attrs"]["AXSize"]
        top = next(n for n in self.last if n.get_role_name() == "terminal")
        got = quiet(top.get_accessible_at_point, x + w // 2, y + h // 2, Atspi.CoordType.WINDOW)
        return True if got == self.last[i] else f"{got.get_role_name() + ' ' + repr(got.get_name()) if got else None} at {x + w // 2},{y + h // 2}"

    def case(self, id):
        out, ops, clock = [], [], time.monotonic()
        self.dump()
        if self.orca:
            self.heard()
        for i, (s, _) in enumerate(record(CASES[id])):
            self.ask(**({"cmd": "next"} if i else {"cmd": "go", "case": id}))
            said = self.listen(max(s.wait, 1.5)) if self.orca else self.spin(s.wait)
            notes = []
            for _ in range(4):  # a slow terminal isn't a wrong one
                dump = self.dump()
                notes = dump["notes"] = notes + dump["notes"]
                v = View(self.ask(cmd="state"), s, ax=dump, said=said, ops=ops).judge()
                if all(x["ok"] is not False for x in v if x["level"] != "speech"):
                    break
                self.spin(0.3)
            if self.several:
                v.append({"what": "one node has the focus", "ok": False, "level": "bug", "detail": "several do"})
            if self.terminal.poll() is not None:
                raise SystemExit(f"the terminal is gone, in {id}")
            out.append((s.name, v, said))
            ops = [self.do(op, dump) for op in s.do]
        return out, time.monotonic() - clock

    def stop(self):
        for p in (self.terminal, self.orca):
            if p:
                p.terminate()
                try:
                    p.wait(4)
                except subprocess.TimeoutExpired:
                    p.kill()
        self.log.seek(0)
        lines = [re.sub(r"^\(.*?\)|\d\d:\d\d:\d\d\.\d+: ", "", x.strip()) for x in self.log if "CRITICAL" in x or ("WARNING" in x and "Gdk-" not in x)]
        for x in sorted(set(lines)):
            print(f"terminal logged {lines.count(x)}x: {x}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--program", required=True, help="a Linux build of the acid test")
    ap.add_argument("--case", action="append", choices=list(CASES), metavar="ID")
    ap.add_argument("--part", help="only some of the cases: 1/4 is every fourth from the first")
    ap.add_argument("--raw", action="store_true", help="send every case without the program's library")
    ap.add_argument("--no-orca", action="store_true", help="only read the elements")
    ap.add_argument("--json", help="save every verdict to this file")
    ap.add_argument("-v", action="store_true", help="show what passed, and all that was said")
    args = ap.parse_args()
    ids = args.case or list(CASES)
    if args.part:
        k, n = map(int, args.part.split("/"))
        ids = ids[k - 1::n]
    results = {}
    Atspi.init()
    r = Runner(args.program, args.raw, not args.no_orca)
    try:
        r.start()
        for id in ids:
            try:
                steps, took = r.case(id)
            except Exception as e:
                print(f"{id}: CRASHED {type(e).__name__} {e}", flush=True)
                results[id] = {"error": str(e)}
                continue
            results[id] = steps
            bad = [v for _, vs, _ in steps for v in vs if v["ok"] is False]
            print(f"{id:18} {took:4.0f}s {f'{len(bad)} failed' if bad else 'ok'}")
            for name, vs, said in steps:
                if args.v and said is not None:
                    print(f"    [{name}] heard {said}")
                for v in vs:
                    if v["ok"] is False or args.v:
                        word = {True: "ok", None: "skip", False: v["level"]}[v["ok"]]
                        print(f"    {word:6} [{name}] {v['what']}{': ' + v['detail'][:300] if v['detail'] else ''}")
            sys.stdout.flush()
    finally:
        r.stop()
        if args.json:
            pathlib.Path(args.json).write_text(json.dumps(results, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
