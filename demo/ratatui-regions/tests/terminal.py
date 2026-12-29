"""Runs the demo in a pretend terminal, and checks every tree against the screen.

The pretend terminal reads the demo's output in the order it was written. When a tree arrives, it
compares the text on its screen with the label of each element that has bounds. So it fails if
Ratatui's habit of writing only the cells that changed ever leaves the tree and the screen apart.

Needs pyte: pip install pyte
Usage: python3 tests/terminal.py target/debug/ratatui-regions-demo
"""

import base64, fcntl, json, os, pty, re, select, struct, sys, termios, time
import pyte

COLS, ROWS = 60, 20
TREE = re.compile(rb"\x1b\]508;([^;\x1b]*)(?:;([^\x1b]*))?\x1b\\")
QUERY, ENABLE = b"\x1b[?2508$p", b"\x1b[?2508h"


class Screen(pyte.Screen):
    """Counts the cells that are written."""

    written = 0

    def draw(self, data):
        self.written += len(data)
        super().draw(data)


class Terminal:
    def __init__(self, program):
        self.screen = Screen(COLS, ROWS)
        self.stream = pyte.ByteStream(self.screen)
        self.nodes, self.focus, self.root = {}, None, None
        self.trees = self.checked = 0
        self.parts, self.buffer = b"", b""
        self.pid, self.tty = pty.fork()
        if self.pid == 0:
            os.environ["TERM"] = "xterm-256color"
            time.sleep(0.1)  # until the size is set
            os.execv(program, [program])
        fcntl.ioctl(self.tty, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))

    def send(self, data):
        """Sends input, and returns how many cells and trees came back."""
        cells, trees = self.screen.written, self.trees
        os.write(self.tty, data)
        self.read()
        return self.screen.written - cells, self.trees - trees

    def read(self, quiet=0.15):
        while select.select([self.tty], [], [], quiet)[0]:
            try:
                self.buffer += os.read(self.tty, 65536)
            except OSError:
                return
            self.process()

    def process(self):
        # Everything the demo writes is flushed whole, but reads can split it.
        while match := TREE.search(self.buffer):
            self.show(self.buffer[: match.start()])
            self.buffer = self.buffer[match.end() :]
            self.message(match[1].decode(), match[2] or b"")
        if b"\x1b]508" not in self.buffer and not self.buffer.endswith(b"\x1b"):
            self.show(self.buffer)
            self.buffer = b""

    def show(self, output):
        self.stream.feed(output.replace(QUERY, b""))
        if QUERY in output:
            os.write(self.tty, b"\x1b[?2508;2$y\x1b[?62c")
        if ENABLE in output:
            os.write(self.tty, b"\x1b[?508;1;1;8;1024;10000;7y\x1b[?508;2y")

    def message(self, parameters, payload):
        assert parameters.startswith("t=update"), parameters
        self.parts += payload
        if ":m=1" in parameters:
            return
        update = json.loads(base64.b64decode(self.parts + b"=" * (-len(self.parts) % 4)))
        self.parts = b""
        if update.get("full"):
            self.nodes = {}
        for node in update.get("nodes", []):
            self.nodes[node["id"]] = node
        self.root = update.get("root", self.root)
        self.focus = update.get("focus", self.focus)
        reachable, todo = set(), [self.root]
        while todo:
            node = todo.pop()
            reachable.add(node)
            todo += self.nodes[node].get("children", [])
        self.nodes = {id: self.nodes[id] for id in reachable}
        self.trees += 1
        self.check()

    def check(self):
        """Compares the tree with the screen as it is now."""
        for node in self.nodes.values():
            if node["role"] in ("option", "tab", "row", "gridcell", "columnheader") and "bounds" in node:
                col, row, cols, rows = node["bounds"]
                lines = [self.screen.display[y][col : col + cols] for y in range(row, row + rows)]
                shown = " ".join(" ".join(lines).replace("> ", "", 1).split())
                label = " ".join(node.get("label", "").replace(",", "").split())
                assert shown == label, f"{shown!r} is on screen where the tree has {label!r}"
                self.checked += 1

    def by_role(self, role):
        return [node for node in self.nodes.values() if node["role"] == role]

    def focused(self):
        return self.nodes[self.focus]

    def find(self, label):
        return next(node for node in self.nodes.values() if node.get("label", "").startswith(label))

    def act(self, node, action):
        return self.send(b"\x1b[?508;4;0;%d;%dy" % (node["id"], action))


UP, DOWN, TAB, ENTER, BACKSPACE = b"\x1b[A", b"\x1b[B", b"\t", b"\r", b"\x7f"
CLICK, FOCUS = 1, 2


def outline(terminal, id=None, depth=0):
    id = id or terminal.root
    node = terminal.nodes[id]
    skip = ("id", "children", "role", "label", "actions")
    rest = " ".join(f"{key}={json.dumps(value)}" for key, value in node.items() if key not in skip)
    focus = " [focus]" if id == terminal.focus else ""
    print("  " * depth + f"{node['role']} {node.get('label', '')!r} {rest}{focus}")
    for child in node.get("children", []):
        outline(terminal, child, depth + 1)


def main():
    terminal = Terminal(sys.argv[1])
    terminal.read(0.6)
    assert terminal.trees == 1 and len(terminal.by_role("option")) == 6  # two lines each
    assert terminal.focused()["label"].startswith("src/file_00.rs")
    if "--outline" in sys.argv:
        print("\n".join(terminal.screen.display))
        outline(terminal)

    # Moving inside the list, then scrolling it. An item keeps its id wherever it goes.
    cells, trees = terminal.send(DOWN)
    print(f"moving down:        {cells:4} of {COLS * ROWS} cells written, {trees} tree")
    assert trees == 1 and terminal.focused()["pos"] == 2
    sixth = terminal.find("tests/file_05.rs")
    for position in range(3, 61):
        cells, trees = terminal.send(DOWN)
        assert trees == 1 and terminal.focused()["pos"] == position
        if position == 8:
            print(f"scrolling the list: {cells:4} of {COLS * ROWS} cells written, {trees} tree")
            moved = terminal.find("tests/file_05.rs")
            assert moved["id"] == sixth["id"] and moved["bounds"] != sixth["bounds"]
    cells, trees = terminal.send(DOWN)
    print(f"down at the end:    {cells:4} of {COLS * ROWS} cells written, {trees} trees")
    assert trees == 0
    for _ in range(12):
        terminal.send(UP)

    # Filtering.
    for key in b"_3":
        terminal.send(bytes([key]))
    assert terminal.focused()["label"].startswith("docs/file_30.rs")
    thirty_two = terminal.find("src/file_32.rs")
    terminal.send(b"2")
    assert terminal.find("src/file_32.rs")["id"] == thirty_two["id"] == terminal.focus
    for _ in range(3):
        terminal.send(BACKSPACE)

    # Actions from a screen reader.
    terminal.act(terminal.find("examples/file_03.rs"), FOCUS)
    assert terminal.focused()["pos"] == 4
    terminal.act(terminal.find("tests/file_05.rs"), CLICK)
    assert terminal.focused()["pos"] == 6
    assert terminal.by_role("status")[0]["label"] == "Opened tests/file_05.rs"
    terminal.act(terminal.find("Packages"), CLICK)
    assert terminal.focused()["label"] == "accesskit, 0.25.2, MIT"
    if "--outline" in sys.argv:
        print("\n".join(terminal.screen.display))
        outline(terminal)
    grid = terminal.by_role("grid")[0]
    assert (grid["rows"], grid["cols"]) == (7, 3)
    terminal.send(DOWN)
    assert terminal.focused()["label"] == "base64, 0.22.1, MIT"

    # The mouse finds its way with the same regions: the serde row, then the first tab.
    col, row, *_ = terminal.find("serde")["bounds"]
    terminal.send(b"\x1b[<0;%d;%dM" % (col + 5, row + 1))
    assert terminal.by_role("status")[0]["label"] == "Opened serde"
    terminal.send(b"\x1b[<0;3;1M")
    assert terminal.by_role("listbox")

    # Nothing to show.
    terminal.send(b"~")
    assert terminal.focused()["role"] == "searchbox"
    os.write(terminal.tty, b"\x1b")
    print(f"{terminal.trees} trees and {terminal.checked} elements matched the screen")


main()
