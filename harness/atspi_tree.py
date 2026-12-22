#!/usr/bin/env python3
"""Read what a Linux terminal shows assistive technologies, over AT-SPI.

The Linux counterpart of checking a terminal with VoiceOver: it finds the
terminal's window on the accessibility bus, prints the tree under its
terminal object as Orca would find it, and records the events Orca would
react to (focus, children added or removed, announcements).

    python3 harness/atspi_tree.py --app ghostty
    python3 harness/atspi_tree.py --app ghostty --events 3
    python3 harness/atspi_tree.py --app ghostty --keys 'Down Down' --type be

--keys and --type go to the focused window with xdotool, while events are
recorded, and the tree is printed again afterwards.

It needs PyGObject with Atspi 2.0 (python3-gobject and at-spi2-core on
Fedora), and an accessibility bus, which `harness/linux-session.sh` sets up
for headless runs. Unlike the rest of harness/, it isn't standard library
only, and it only runs on Linux.
"""
import argparse
import subprocess
import sys
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

STATES = [
    ("focused", Atspi.StateType.FOCUSED),
    ("focusable", Atspi.StateType.FOCUSABLE),
    ("selected", Atspi.StateType.SELECTED),
    ("checked", Atspi.StateType.CHECKED),
    ("indeterminate", Atspi.StateType.INDETERMINATE),
    ("pressed", Atspi.StateType.PRESSED),
    ("expanded", Atspi.StateType.EXPANDED),
    ("busy", Atspi.StateType.BUSY),
    ("required", Atspi.StateType.REQUIRED),
    ("read-only", Atspi.StateType.READ_ONLY),
    ("multi-line", Atspi.StateType.MULTI_LINE),
]


def find_app(name, timeout):
    """The application on the bus whose name contains `name`."""
    deadline = time.monotonic() + timeout
    while True:
        desktop = Atspi.get_desktop(0)
        for i in range(desktop.get_child_count()):
            app = desktop.get_child_at_index(i)
            if app is not None and name.lower() in (app.get_name() or "").lower():
                return app
        if time.monotonic() > deadline:
            return None
        time.sleep(0.2)


def find_role(node, role, depth=0):
    """The first object with the given role, depth first."""
    if node is None or depth > 40:
        return None
    try:
        if node.get_role_name() == role:
            return node
        for i in range(node.get_child_count()):
            found = find_role(node.get_child_at_index(i), role, depth + 1)
            if found is not None:
                return found
    except GLib.Error:
        return None
    return None


def describe(node, extents):
    """One line for an object: role, name and what else Orca would read."""
    parts = [node.get_role_name()]
    name = node.get_name()
    if name:
        parts.append(repr(name))
    desc = node.get_description()
    if desc:
        parts.append(f"desc={desc!r}")
    states = node.get_state_set()
    flags = [label for label, state in STATES if states.contains(state)]
    if flags:
        parts.append(",".join(flags))
    attrs = {}
    try:
        attrs = node.get_attributes() or {}
    except GLib.Error:
        pass
    for key in ("level", "posinset", "setsize", "placeholder-text"):
        if key in attrs:
            parts.append(f"{key}={attrs[key]}")
    text = node.get_text_iface() if hasattr(node, "get_text_iface") else None
    if text is not None and node.get_role_name() != "terminal":
        count = Atspi.Text.get_character_count(node)
        if count:
            parts.append(f"text={Atspi.Text.get_text(node, 0, count)!r}")
            parts.append(f"caret={Atspi.Text.get_caret_offset(node)}")
    value = node.get_value_iface() if hasattr(node, "get_value_iface") else None
    if value is not None:
        parts.append(f"value={Atspi.Value.get_current_value(node):g}")
    if extents:
        try:
            r = node.get_extents(Atspi.CoordType.WINDOW)
            parts.append(f"@{r.x},{r.y} {r.width}x{r.height}")
        except GLib.Error:
            pass
    return " ".join(parts)


def render(node, extents=False, depth=0, out=None):
    """The tree under `node` as indented lines."""
    out = [] if out is None else out
    if node is None or depth > 40:
        return out
    out.append("  " * depth + describe(node, extents))
    for i in range(node.get_child_count()):
        render(node.get_child_at_index(i), extents, depth + 1, out)
    return out


def tree_of(app, extents=False, timeout=10.0, want=None):
    """Render the terminal object's tree, waiting until it has children
    (a program's tree) and, if given, until `want` appears in it."""
    deadline = time.monotonic() + timeout
    lines = []
    while True:
        term = find_role(app, "terminal")
        lines = render(term, extents) if term is not None else []
        ready = len(lines) > 1 and (want is None or any(want in line for line in lines))
        if ready or time.monotonic() > deadline:
            return lines
        time.sleep(0.25)


def send_input(keys, text):
    """Type into the focused window, as the user would."""
    for key in (keys or "").replace(",", " ").split():
        subprocess.run(["xdotool", "key", "--clearmodifiers", key], check=True)
        time.sleep(0.3)
    if text:
        subprocess.run(["xdotool", "type", "--delay", "150", text], check=True)


def record_events(seconds, during=None):
    """What Orca would hear about for `seconds`, as lines. `during` runs
    once the listeners are in place."""
    seen = []

    def on_event(event):
        source = event.source
        try:
            who = f"{source.get_role_name()} {source.get_name()!r}"
        except GLib.Error:
            who = "?"
        detail = ""
        if event.type.startswith("object:children-changed"):
            child = event.any_data
            try:
                detail = f" child={child.get_role_name()} {child.get_name()!r}"
            except (GLib.Error, AttributeError):
                pass
        elif event.type.startswith("object:announcement"):
            detail = f" {event.any_data!r}"
        else:
            detail = f" {event.detail1}"
        seen.append(f"{event.type} {who}{detail}")

    listener = Atspi.EventListener.new(on_event)
    kinds = ["object:children-changed", "object:state-changed:focused", "object:announcement",
             "object:selection-changed"]
    for kind in kinds:
        listener.register(kind)
    loop = GLib.MainLoop()

    def run_during():
        if during is not None:
            during()
        GLib.timeout_add(int(seconds * 1000), loop.quit)
        return False

    GLib.timeout_add(200, run_during)
    loop.run()
    for kind in kinds:
        listener.deregister(kind)
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--app", default="ghostty", help="part of the application's name")
    ap.add_argument("--extents", action="store_true", help="print each object's frame")
    ap.add_argument("--want", help="wait until a line contains this")
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--events", type=float, metavar="SECONDS",
                    help="then record events for this long")
    ap.add_argument("--keys", help="xdotool key names to press, separated by spaces or commas")
    ap.add_argument("--type", dest="text", help="text to type after the keys")
    args = ap.parse_args()

    Atspi.init()
    app = find_app(args.app, args.timeout)
    if app is None:
        sys.exit(f"no application matching {args.app!r} on the accessibility bus")
    print("\n".join(tree_of(app, args.extents, args.timeout, args.want)))
    acting = bool(args.keys or args.text)
    if args.events or acting:
        events = record_events(args.events or 2.0, lambda: send_input(args.keys, args.text) if acting else None)
        print("-- events")
        print("\n".join(events))
    if acting:
        print("-- after")
        print("\n".join(tree_of(app, args.extents, args.timeout)))


if __name__ == "__main__":
    main()
