#!/usr/bin/env python3
"""A tiny OSC 508 program for testing terminals and multiplexers.

It shows a list of fruit. j/k or the arrow keys move, Enter announces the
choice, q quits. Over OSC 508 it sends a listbox with one option per fruit,
accepts click and focus on each option and set_value on a filter box, and
answers every demand with a full tree.

    python3 demo/list.py              # fullscreen, in the alternate screen
    python3 demo/list.py --inline     # inline, below the prompt, with a region
    python3 demo/list.py --big        # long descriptions, so updates get chunked
    python3 demo/list.py --full-only  # only full updates (spec §6.3a)

DEMO_LOG=file records what it received. Only the standard library is used.
Started as osc508-e2e/demo.py in the zellij proof of concept.
"""
import argparse
import base64
import json
import os
import re
import select
import sys
import termios
import time
import tty

ap = argparse.ArgumentParser()
ap.add_argument("--inline", action="store_true")
ap.add_argument("--big", action="store_true")
ap.add_argument("--full-only", action="store_true")
args = ap.parse_args()

FRUIT = ["alpha", "beta", "gamma", "delta", "epsilon"]
log = open(os.environ.get("DEMO_LOG", os.devnull), "a")
fd = sys.stdin.fileno()
saved = termios.tcgetattr(fd)
tty.setraw(fd)

state = {"sel": 0, "filter": "", "seq": 0, "enabled": False, "actions": False, "text": False,
         "chunk": 4096, "group": 0, "key": ""}


def out(b):
    os.write(1, b)


def shown():
    return [f for f in FRUIT if state["filter"] in f]


def draw():
    items = shown()
    state["sel"] = min(state["sel"], max(len(items) - 1, 0))
    lines = [f"Filter: {state['filter']}"] + [f"{'>' if i == state['sel'] else ' '} {f}" for i, f in enumerate(items)]
    if args.inline:
        out(b"\r\x1b[J" + "\r\n".join(lines).encode() + f"\x1b[{len(lines) - 1}A\r".encode())
    else:
        out(b"\x1b[H\x1b[2J" + "\r\n".join(lines).encode())


def nodes():
    items = shown()
    width = 30
    ns = [
        {"id": 1, "role": "group", "label": "Fruit picker", "children": [2, 3]},
        {"id": 2, "role": "searchbox", "label": "Filter", "value": state["filter"],
         "actions": ["set_value"], "bounds": [0, 0, width, 1],
         "sel": {"anchor": len(state["filter"]), "focus": len(state["filter"])}},
        {"id": 3, "role": "listbox", "label": "Fruit", "children": [10 + FRUIT.index(f) for f in items],
         "bounds": [0, 1, width, max(len(items), 1)]},
    ]
    for i, f in enumerate(items):
        n = {"id": 10 + FRUIT.index(f), "role": "option", "label": f, "pos": i + 1, "size": len(items),
             "actions": ["click", "focus"], "bounds": [0, i + 1, width, 1]}
        if args.big:
            n["description"] = (f"{f} is a fruit. " * 200).strip()
        if i == state["sel"]:
            n["selected"] = True
        ns.append(n)
    return ns


def focus_id():
    items = shown()
    return 10 + FRUIT.index(items[state["sel"]]) if items else 3


def osc(t, payload, full=False):
    b64 = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    f = (":f=1" if full else "") + state["key"]
    room = state["chunk"] - 80
    if len(b64) <= room:
        return f"\x1b]508;t={t}{f};{b64}\x1b\\".encode()
    state["group"] += 1
    parts = [b64[k:k + room] for k in range(0, len(b64), room)]
    return b"".join(
        f"\x1b]508;t={t}{f}:i={state['group']}:n={n}{':m=1' if n < len(parts) - 1 else ''};{p}\x1b\\".encode()
        for n, p in enumerate(parts))


def send(full=False):
    if not state["enabled"]:
        return
    full = full or args.full_only
    state["seq"] = 1 if full else state["seq"] + 1
    u = {"seq": state["seq"], "focus": focus_id(), "nodes": nodes()}
    if full:
        u.update(full=True, root=1, name="demo")
    if args.inline:
        u["region"] = {"rows": 1 + len(shown()), "cursor": 0}
    out(osc("update", u, full))


def frame(full=False):
    draw()
    send(full)


def read(timeout=None):
    r, _, _ = select.select([fd], [], [], timeout)
    return os.read(fd, 4096) if r else b""


def drain():
    """§6.6: reset the mode, then read until the DA1 reply."""
    out(b"\x1b[?2508l\x1b[c")
    buf, end = b"", time.time() + 1
    while time.time() < end and not re.search(rb"\x1b\[\?[\d;]*c", buf):
        buf += read(max(end - time.time(), 0))


def detect():
    out(b"\x1b[?2508$p\x1b[c")
    buf, end = b"", time.time() + 2
    while time.time() < end:
        buf += read(max(end - time.time(), 0))
        if re.search(rb"\x1b\[\?[\d;]*c", buf):
            break
    da = re.search(rb"\x1b\[\?[\d;]*c", buf)
    rpm = re.search(rb"\x1b\[\?2508;([0-4])\$y", buf)
    return bool(rpm and rpm.group(1) in b"12" and (not da or rpm.start() < da.start()))


def handle(params, payload=None):
    p = [int(x) for x in params.split(";") if x]
    # Not the key, which nobody else should learn.
    log.write(f"recv {p[:6]} {payload or ''}\n")
    log.flush()
    if p[0] == 1 and len(p) >= 6:  # capabilities: 1 ; v ; chunk ; msg ; nodes ; flags ; k1 ; k2 ; k3
        state["chunk"] = p[2] * 1024
        # Every sequence repeats the key, or the terminal takes it for printed text (§6.2).
        key = p[6:9]
        state["key"] = ":k=" + ".".join(map(str, key)) if len(key) == 3 and all(0 < k < 65536 for k in key) else ""
        if p[5] & 1:
            out(b"\x1b[?2509h")
        if p[5] & 2:
            out(b"\x1b[?2510h")
    elif p[0] == 2:
        send(full=True)
    elif p[0] == 4 and len(p) >= 4:
        node, action = p[1] * 65536 + p[2], p[3]
        items = shown()
        if node - 10 in range(len(FRUIT)) and FRUIT[node - 10] in items:
            state["sel"] = items.index(FRUIT[node - 10])
            frame()
            if action == 1:
                out(osc("announce", {"text": f"Picked {FRUIT[node - 10]}", "priority": "polite"}))


if not args.inline:
    out(b"\x1b[?1049h")
draw()
if detect():
    out(b"\x1b[?2508h")
    state["enabled"] = True
    log.write("enabled\n")
    log.flush()

pending = b""
try:
    while True:
        chunk = read()
        if not chunk:
            continue
        pending += chunk
        for m in re.finditer(rb"\x1b\[\?508;([\d;]*)y", pending):
            handle(m.group(1).decode())
        for m in re.finditer(rb"\x1b\]508;t=action:node=(\d+):do=(\w+);([A-Za-z0-9+/=]*)\x1b\\", pending):
            data = json.loads(base64.b64decode(m.group(3) + b"=" * (-len(m.group(3)) % 4)))
            log.write(f"text action {m.group(2).decode()} {data}\n")
            log.flush()
            if int(m.group(1)) == 2 and m.group(2) == b"set_value":
                state["filter"] = str(data.get("value", ""))
                frame()
        keys = re.sub(rb"\x1b\]508;[^\x1b]*\x1b\\|\x1b\[\?[\d;$]*[a-z]", b"", pending)
        pending = b""
        for key in re.findall(rb"\x1b\[[AB]|.", keys, re.S):
            if key in (b"j", b"\x1b[B"):
                state["sel"] = (state["sel"] + 1) % max(len(shown()), 1)
                frame()
            elif key in (b"k", b"\x1b[A"):
                state["sel"] = (state["sel"] - 1) % max(len(shown()), 1)
                frame()
            elif key == b"\r" and shown():
                out(osc("announce", {"text": f"Picked {shown()[state['sel']]}", "priority": "polite"}))
            elif key in (b"q", b"\x03"):
                raise SystemExit
            elif key == b"\x7f":
                state["filter"] = state["filter"][:-1]
                frame()
            elif key.isalpha() and key.islower():
                state["filter"] += key.decode()
                frame()
finally:
    if state["enabled"]:
        drain()
    if args.inline:
        out(b"\x1b[J")
    else:
        out(b"\x1b[?1049l")
    termios.tcsetattr(fd, termios.TCSADRAIN, saved)
