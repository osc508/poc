#!/usr/bin/env python3
"""osc508term: a fake terminal for testing programs that speak OSC 508.

It runs a program in a pty and plays the terminal side of the in-band
transport: it answers detection (DECRQM 2508 and DA1), sends capabilities
with a session key and `demand` when the program enables, reassembles chunks, applies full and
incremental updates, and sends numeric and text actions. Along the way it
checks what the program sends against the spec and records every problem it
finds, so a run doubles as a conformance check.

Use it from the command line for a quick look at a program's tree:

    python3 harness/osc508term.py -- fzf
    python3 harness/osc508term.py --keys '<down><down>' --act 'option:beta:click' -- prog
    python3 harness/osc508term.py -- sh -c 'seq 50 | fzf'    # pipes go inside the command

or import it in a test script (see ../e2e):

    from osc508term import Terminal
    with Terminal(["fzf"], isolate=True) as t:
        t.wait_for_tree()
        t.keys("<down>")
        t.settle()
        print(t.render())

Only the standard library is used. The socket transport (spec section 10)
is not implemented. Spec references are to OSC 508 draft 0.3.7,
and 0.3.25 for the session key.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import fcntl
import json
import os
import pty
import re
import secrets
import select
import shutil
import signal
import struct
import sys
import tempfile
import termios
import time

__all__ = ["Terminal", "Timeout", "ACTIONS", "ROLES"]

# Spec section 7.6.
ROLES = set("""
generic group region heading paragraph text separator toolbar document log status alert timer
figure image note code terminal button link checkbox radio radiogroup switch textbox searchbox
combobox slider spinbutton progressbar meter scrollbar list listitem listbox option menu menubar
menuitem menuitemcheckbox menuitemradio tablist tab tabpanel tree treeitem table grid row rowgroup
cell gridcell columnheader rowheader dialog alertdialog tooltip
""".split())

# Spec section 9.1: numeric codes, and the two text actions.
ACTIONS = {
    "click": 1, "focus": 2, "expand": 3, "collapse": 4, "increment": 5, "decrement": 6,
    "scroll_into_view": 7, "scroll_up": 8, "scroll_down": 9, "show_context_menu": 10,
    "dismiss": 11, "custom": 12,
}
# Fields with new names since draft 0.3.22. Scripts use the old ones.
RENAMED = {"active_descendant": "active", "selection": "sel", "secret": "protected"}
TEXT_ACTIONS = {"set_value", "set_selection"}

BOOL_FIELDS = ("selected", "expanded", "pressed", "busy", "disabled", "hidden", "required",
               "invalid", "protected", "multiline", "multiselectable", "readonly")
NUM_FIELDS = ("level", "num", "min", "max", "step", "rows", "cols", "row", "col")
TEXTY = {"textbox", "searchbox", "combobox"}

# Private modes a real terminal recognises, so DECRQM answers 2 instead of 0 for them.
KNOWN_MODES = {1, 7, 25, 47, 1000, 1002, 1003, 1004, 1006, 1047, 1049, 2004, 2026}

KEYS = {
    "up": "\x1b[A", "down": "\x1b[B", "right": "\x1b[C", "left": "\x1b[D",
    "home": "\x1b[H", "end": "\x1b[F", "pgup": "\x1b[5~", "pgdn": "\x1b[6~",
    "enter": "\r", "tab": "\t", "stab": "\x1b[Z", "esc": "\x1b", "bs": "\x7f", "space": " ",
    "del": "\x1b[3~", "lt": "<", "gt": ">",
}

PARAM_KEY = re.compile(r"[a-z]{1,16}")
PARAM_VALUE = re.compile(r"[A-Za-z0-9_.,+/=-]*")
B64 = re.compile(rb"[A-Za-z0-9+/]*={0,2}")


class Timeout(Exception):
    pass


def parse_keys(spec: str) -> bytes:
    """`<down><enter>`, `<c-c>` (control keys), `<sleep 0.5>` is not a key.
    Backslash escapes such as `\\x1b` work too."""
    out = []
    for part in re.split(r"(<[^<>]+>)", spec):
        if part.startswith("<") and part.endswith(">") and len(part) > 2:
            name = part[1:-1].lower()
            if name in KEYS:
                out.append(KEYS[name])
            elif re.fullmatch(r"c-[a-z]", name):
                out.append(chr(ord(name[2]) - 96))
            elif re.fullmatch(r"m-.", name):
                out.append("\x1b" + part[3])
            else:
                raise ValueError(f"unknown key {part}")
        else:
            out.append(part.encode("latin-1", "backslashreplace").decode("unicode_escape"))
    return "".join(out).encode()


def isolated_env(home: str | None = None, **extra) -> tuple[dict, str]:
    """A minimal environment with its own HOME and XDG folders, so the program
    can't read or change the user's own config and data."""
    home = home or tempfile.mkdtemp(prefix="osc508term-")
    env = {
        "HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TERM": "xterm-256color",
        "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8", "SHELL": "/bin/sh",
        "USER": os.environ.get("USER", "user"), "TMPDIR": os.path.join(home, "tmp"),
        "XDG_CONFIG_HOME": os.path.join(home, ".config"),
        "XDG_DATA_HOME": os.path.join(home, ".local/share"),
        "XDG_STATE_HOME": os.path.join(home, ".local/state"),
        "XDG_CACHE_HOME": os.path.join(home, ".cache"),
    }
    for k in ("TMPDIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        os.makedirs(env[k], exist_ok=True)
    env.update({k: str(v) for k, v in extra.items()})
    return env, home


def clean_env(**extra) -> dict:
    """The caller's environment without anything that tells a program which
    terminal or multiplexer it's really in."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("ZELLIJ", "TMUX", "OSC508", "TERM_PROGRAM", "KITTY", "GHOSTTY",
                                "BOX_", "ITERM", "WEZTERM", "VTE_", "STY"))}
    env["TERM"] = "xterm-256color"
    env.update({k: str(v) for k, v in extra.items()})
    return env


class Terminal:
    """One program in one fake terminal surface."""

    def __init__(self, argv, *, rows=30, cols=100, env=None, cwd=None, isolate=False,
                 support=True, consumer=True, version=1, chunk_kib=4, msg_kib=1024,
                 max_nodes=10000, flags=7, cursor=(1, 1), resync=True, log=None, keyed=True):
        self.argv = list(argv)
        self.rows, self.cols = rows, cols
        self.support = support          # answer DECRQM 2508 with 2 (False: with 0)
        self.consumer = consumer        # send demand straight after enable
        self.caps = (version, chunk_kib, msg_kib, max_nodes, flags)
        self.keyed = keyed              # give each session a key (False: as terminals did before draft 0.3.25)
        self.key = None                 # the session's, as programs write it
        self.cursor = cursor            # what CPR reports, 1-based (row, col)
        self.resync = resync            # send demand after a rejected incremental update
        self.log = log                  # file to trace events to, or None
        self.home = None
        if isolate:
            env, self.home = isolated_env(**(env or {}))
        else:
            env = clean_env(**(env or {}))
        self.env = env

        self.raw = bytearray()          # everything the program wrote
        self.text = bytearray()         # the printable part of it
        self.events = []                # (seconds since start, kind, detail)
        self.errors = {}                # spec MUSTs the program broke: message -> count
        self.warnings = {}              # SHOULDs and likely bugs: message -> count
        self.announcements = []
        self.modes = {}
        self.queried = False            # sent DECRQM 2508
        self.session = False            # mode 2508 set and not dropped since
        self.sessions = 0
        self.session_alt = False
        self.drained = None             # None: never reset 2508; then False until DA1 follows the reset
        self.nodes, self.root, self.focus, self.seq = {}, None, None, None
        self.name = self.presentation = None
        self.region = None
        self.awaiting_full = False
        self.demand_outstanding = False
        self.stats = {"full": 0, "delta": 0, "rejected": 0, "ignored": 0, "sequences": 0,
                      "chunked": 0, "bytes": 0, "max_sequence": 0, "max_message": 0}
        self._pending = b""
        self._group = None              # chunk assembly: dict(i, n, data, full, t, last)
        self._dead_groups = set()
        self._t0 = time.time()
        self._last_output = self._t0
        self.exit_status = None
        self.exited_by_itself = False

        pid, fd = pty.fork()
        if pid == 0:
            try:
                fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, cols * 10, rows * 20))
                if cwd:
                    os.chdir(cwd)
                os.execvpe(self.argv[0], self.argv, env)
            except BaseException as e:  # noqa: BLE001
                os.write(2, f"osc508term: can't run {self.argv[0]}: {e}\r\n".encode())
            os._exit(127)
        self.pid, self.fd = pid, fd
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, cols * 10, rows * 20))

    # ----- context manager -------------------------------------------------

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ----- I/O -------------------------------------------------------------

    def write(self, data: bytes):
        try:
            os.write(self.fd, data)
        except OSError:
            pass

    def keys(self, spec: str):
        """Type keys, written like `abc<down><enter>`."""
        self._event("keys", spec)
        keys = parse_keys(spec)
        if self.modes.get(1):  # application cursor keys, which ncurses programs expect
            keys = re.sub(rb"\x1b\[([ABCDHF])", b"\x1bO\\1", keys)
        self.write(keys)

    def pump(self, timeout=0.1) -> bool:
        """Read what's there (waiting up to `timeout`). False once the program has gone."""
        if self.fd is None:
            return False
        r, _, _ = select.select([self.fd], [], [], timeout)
        if r:
            try:
                data = os.read(self.fd, 1 << 16)
            except OSError:
                data = b""
            if not data:
                self._reap(block=True)
                return False
            self._last_output = time.time()
            self._feed(data)
        self._tick()
        if self.exit_status is None:
            self._reap(block=False)
        return True

    def settle(self, quiet=0.5, timeout=10):
        """Wait until the program has written nothing for `quiet` seconds."""
        end = time.time() + timeout
        self._last_output = max(self._last_output, time.time() - quiet / 2)
        while time.time() < end:
            if not self.pump(0.05):
                return
            if time.time() - self._last_output >= quiet:
                return

    def wait(self, pred, what="condition", timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if pred():
                return
            if not self.pump(0.05) and not pred():
                raise Timeout(f"program exited while waiting for {what}\n{self.summary()}")
        if pred():
            return
        raise Timeout(f"timed out after {timeout}s waiting for {what}\n{self.summary()}")

    def wait_for_tree(self, timeout=10, min_nodes=1):
        self.wait(lambda: self.root in self.nodes and len(self.nodes) >= min_nodes,
                  f"a tree with {min_nodes}+ nodes", timeout)

    def close(self, timeout=3):
        """Wait up to `timeout` for the program to exit, then end it."""
        if self.fd is None:
            return self.exit_status
        end = time.time() + timeout
        while time.time() < end and self.pump(0.05):
            pass
        if self.exit_status is None:
            for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGKILL):
                try:
                    os.kill(self.pid, sig)
                except ProcessLookupError:
                    break
                t = time.time() + 1
                while time.time() < t and self.pump(0.05):
                    pass
                if self.exit_status is not None:
                    break
            self._reap(block=True)
        else:
            self.exited_by_itself = True
        try:
            os.close(self.fd)
        except OSError:
            pass
        self.fd = None
        if self.exited_by_itself and self.sessions:
            if self.session:
                self._warn("exited without resetting mode 2508 (§6.6)")
            elif self.drained is False:
                self._error("reset mode 2508 but didn't drain with DA1 before exiting (§6.6)")
        if self.home and os.environ.get("OSC508TERM_KEEP") is None:
            shutil.rmtree(self.home, ignore_errors=True)
        return self.exit_status

    def _reap(self, block):
        if self.exit_status is not None:
            return
        try:
            pid, status = os.waitpid(self.pid, 0 if block else os.WNOHANG)
        except ChildProcessError:
            self.exit_status = -1
            return
        if pid:
            self.exit_status = os.waitstatus_to_exitcode(status)
            self._event("exit", self.exit_status)

    # ----- actions and terminal messages ----------------------------------

    def demand(self):
        self._event("demand", None)
        self.demand_outstanding = True
        self._demand_at = time.time()
        self.write(b"\x1b[?508;2y")

    def idle(self):
        self._event("idle", None)
        self.write(b"\x1b[?508;3y")

    def act(self, node, action, custom_id=None, value=None, force=False):
        """Send an action to node `node` (an id, or a node dict). `value` is the
        payload of a text action: {"value": "..."} or {"anchor": 0, "focus": 0}."""
        if isinstance(node, dict):
            node = node["id"]
        n = self.nodes.get(node)
        if not force:
            if n is None:
                raise ValueError(f"no node {node}")
            offered = n.get("actions", [])
            if action not in offered:
                raise ValueError(f"node {node} doesn't list {action!r} (it lists {offered})")
        self._event("action", (node, action, custom_id, value))
        if action in TEXT_ACTIONS:
            if not self.modes.get(2510) and not force:
                raise ValueError("the program hasn't set mode 2510, so text actions can't be sent")
            payload = value if value is not None else {}
            b64 = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
            self.write(f"\x1b]508;t=action:node={node}:do={action};{b64}\x1b\\".encode())
        else:
            if not self.modes.get(2509) and not force:
                raise ValueError("the program hasn't set mode 2509, so numeric actions can't be sent")
            code = ACTIONS[action]
            extra = f";{custom_id}" if action == "custom" else ""
            self.write(f"\x1b[?508;4;{node >> 16};{node & 0xffff};{code}{extra}y".encode())

    # ----- queries on the tree --------------------------------------------

    def find_all(self, role=None, label=None, contains=None, **fields):
        out = []
        for i in self.order():
            n = self.nodes[i]
            if role and n.get("role") != role:
                continue
            if label is not None and n.get("label") != label:
                continue
            if contains is not None and contains not in (n.get("label") or "") + " " + str(n.get("value") or ""):
                continue
            if any(n.get(k) != v for k, v in fields.items()):
                continue
            out.append(n)
        return out

    def find(self, role=None, label=None, contains=None, **fields):
        found = self.find_all(role, label, contains, **fields)
        if not found:
            raise LookupError(f"no node role={role} label={label!r} contains={contains!r} {fields}\n{self.render(ids=True)}")
        return found[0]

    def focused(self):
        return self.nodes.get(self.focus)

    def current(self):
        """The item the user is at: the focused node's `active` one if it names
        one, or else the focused node (§7.10)."""
        focused = self.focused() or {}
        return self.nodes.get(focused.get("active"), focused)

    def order(self):
        """Node ids in reading order."""
        out, stack = [], [self.root] if self.root in self.nodes else []
        while stack:
            i = stack.pop()
            out.append(i)
            stack.extend(reversed([c for c in self.nodes[i].get("children", []) if c in self.nodes]))
        return out

    def render(self, ids=False, bounds=True, values=True, width=60, prune=None):
        """The tree as indented text. `*` marks the focused node, and `>` its
        active item. `prune(node)`
        returning true hides that node's children, for parts that change from
        run to run (clocks, tips, hashes)."""
        if self.root not in self.nodes:
            return "(no tree)"
        lines = []
        active = (self.focused() or {}).get("active")

        def walk(i, depth):
            n = self.nodes[i]
            mark = "* " if i == self.focus else "> " if i == active else "- "
            lines.append("  " * depth + mark + (f"[{i}] " if ids else "") + describe(n, bounds, values, width))
            if prune and prune(n):
                if n.get("children"):
                    lines.append("  " * (depth + 1) + f"… {len(n['children'])} children not shown")
                return
            for c in n.get("children", []):
                if c in self.nodes:
                    walk(c, depth + 1)
        walk(self.root, 0)
        head = []
        if self.name is not None:
            head.append(f"name={self.name}")
        if self.region is not None:
            head.append(f"region={json.dumps(self.region, separators=(',', ':'))}")
        if self.presentation not in (None, "replace"):
            head.append(f"presentation={self.presentation}")
        return ("# " + " ".join(head) + "\n" if head else "") + "\n".join(lines)

    def screen_text(self, last=2000):
        """Printable output with escape sequences removed (no screen emulation)."""
        return self.text[-last:].decode("utf-8", "replace")

    def report(self) -> dict:
        return {
            "argv": self.argv, "exit": self.exit_status, "sessions": self.sessions,
            "queried": self.queried, "modes": {str(k): v for k, v in self.modes.items() if k >= 2508},
            "drained": self.drained, "stats": self.stats, "errors": self.errors,
            "warnings": self.warnings, "announcements": self.announcements,
            "name": self.name, "region": self.region, "focus": self.focus, "root": self.root,
            "nodes": [self.nodes[i] for i in self.order()],
        }

    def problems(self) -> str:
        out = []
        for e, c in self.errors.items():
            out.append(f"ERROR   {e}" + (f" (x{c})" if c > 1 else ""))
        for w, c in self.warnings.items():
            out.append(f"warning {w}" + (f" (x{c})" if c > 1 else ""))
        return "\n".join(out) or "no problems found"

    def summary(self) -> str:
        s = self.stats
        return (f"{self.render(ids=True)}\n\n{self.problems()}\n"
                f"updates: {s['full']} full, {s['delta']} incremental, {s['rejected']} rejected, "
                f"{s['ignored']} ignored; {s['sequences']} OSC 508 sequences, {s['chunked']} chunked "
                f"messages, largest sequence {s['max_sequence']} B, largest message {s['max_message']} B")

    # ----- bookkeeping -----------------------------------------------------

    def _event(self, kind, detail):
        t = round(time.time() - self._t0, 3)
        self.events.append((t, kind, detail))
        if self.log:
            print(f"[{t:7.3f}] {kind} {detail if detail is not None else ''}", file=self.log, flush=True)

    def _error(self, msg):
        self.errors[msg] = self.errors.get(msg, 0) + 1
        if self.errors[msg] == 1:
            self._event("error", msg)

    def _warn(self, msg):
        self.warnings[msg] = self.warnings.get(msg, 0) + 1
        if self.warnings[msg] == 1:
            self._event("warning", msg)

    def _tick(self):
        # §8.4: retry an unanswered demand after 2 s (we don't bother backing off).
        if self.demand_outstanding and self.session and self.resync and time.time() - self._demand_at > 2:
            self._warn("demand went unanswered for 2 s, sent it again (§6.3)")
            self.demand()
        if self._group and time.time() - self._group["last"] > 1:
            self._error("more than 1 s between two chunks of one message (§3.3)")
            self._drop_group()

    # ----- output parser ---------------------------------------------------

    def _feed(self, data: bytes):
        self.raw += data
        buf = self._pending + data
        i, n = 0, len(buf)
        while i < n:
            if buf[i] != 0x1b:
                j = buf.find(b"\x1b", i)
                j = n if j < 0 else j
                self.text += buf[i:j]
                i = j
                continue
            if i + 1 >= n:
                break
            c = buf[i + 1]
            if c == 0x5b:  # CSI
                j = i + 2
                while j < n and 0x20 <= buf[j] <= 0x3f:
                    j += 1
                if j >= n:
                    break
                if 0x40 <= buf[j] <= 0x7e:
                    self._csi(buf[i + 2:j].decode("latin-1"), chr(buf[j]))
                    i = j + 1
                else:
                    i = j
            elif c in b"]P_^X":  # OSC, DCS, APC, PM, SOS: strings ended by ST (OSC also by BEL)
                j, end = i + 2, None
                while j < n:
                    if buf[j] == 0x07 and c == 0x5d:
                        end, term = j + 1, b"\x07"
                        break
                    if buf[j] == 0x1b:
                        if j + 1 >= n:
                            break
                        end, term = (j + 2, b"\x1b\\") if buf[j + 1] == 0x5c else (j, None)
                        break
                    j += 1
                if end is None:
                    if n - i > 64 << 20:
                        self._error("unterminated string sequence over 64 MiB")
                        i = n
                    break
                if c == 0x5d and term is not None:
                    self._osc(bytes(buf[i + 2:j]), term, end - i)
                i = end
            elif c in b"()*+-./#%":
                if i + 2 >= n:
                    break
                i += 3
            else:
                if c == ord("c"):  # RIS
                    self._end_session("RIS")
                i += 2
        self._pending = bytes(buf[i:])

    def _csi(self, p: str, f: str):
        if p.startswith("?"):
            body = p[1:]
            if f == "p" and body.endswith("$"):
                self._decrqm(int(body[:-1] or 0))
            elif f in "hl":
                for m in body.split(";"):
                    if m.isdigit():
                        self._set_mode(int(m), f == "h")
        elif p.startswith(">"):
            if f == "c":
                self.write(b"\x1b[>1;10;0c")
            elif f == "q":
                self.write(b"\x1bP>|osc508term 1\x1b\\")
        elif f == "c" and p in ("", "0"):
            if self.drained is False and not self.session:
                self.drained = True
            self.write(b"\x1b[?62;22c")
        elif f == "n":
            if p == "6":
                if self.drained is False and not self.session:
                    self.drained = True
                    self._warn("drained with a cursor position report instead of DA1 (§6.6)")
                self.write(f"\x1b[{self.cursor[0]};{self.cursor[1]}R".encode())
            elif p == "5":
                self.write(b"\x1b[0n")
        elif f == "t":
            reply = {"18": f"8;{self.rows};{self.cols}", "14": f"4;{self.rows * 20};{self.cols * 10}",
                     "16": "6;20;10"}.get(p)
            if reply:
                self.write(f"\x1b[{reply}t".encode())
        elif f == "p" and p == "!":
            self._end_session("DECSTR")

    def _decrqm(self, mode):
        if mode == 2508:
            self.queried = True
            self._event("query", None)
        if mode in (2508, 2509, 2510):
            if not self.support:
                ps = 0
            elif mode == 2509 and not self.caps[4] & 1 or mode == 2510 and not self.caps[4] & 2:
                ps = 4
            else:
                ps = 1 if self.modes.get(mode) else 2
        elif mode in KNOWN_MODES or mode in self.modes:
            ps = 1 if self.modes.get(mode) else 2
        else:
            ps = 0
        self.write(f"\x1b[?{mode};{ps}$y".encode())

    def _set_mode(self, m, on):
        if m == 2508:
            if not self.support:
                if on:
                    self._error("set mode 2508 although the terminal said it isn't supported (§6.1)")
                return
            if on:
                if not self.queried:
                    self._warn("set mode 2508 without querying support first (§6.1)")
                self.session = True
                self.sessions += 1
                self.modes.update({2508: True, 2509: False, 2510: False})
                self.session_alt = any(self.modes.get(x) for x in (1049, 1047, 47))
                self.drained = None
                self._event("enable", self.sessions)
                v, chunk, msg, nodes, flags = self.caps
                parts = [str(1 + secrets.randbelow(65535)) for _ in range(3)] if self.keyed else []
                self.key = ".".join(parts) or None
                self.write(f"\x1b[?508;{';'.join(map(str, [1, v, chunk, msg, nodes, flags, *parts]))}y".encode())
                if self.consumer:
                    self.demand()
            else:
                self._end_session("mode 2508 reset", reset=True)
        elif m in (2509, 2510):
            if not self.session:
                self._warn(f"set mode {m} before mode 2508; terminals ignore it (§6.2)")
                return
            self.modes[m] = on
            self._event(f"mode {m}", on)
        else:
            if m in (1049, 1047, 47) and not on and self.session and self.session_alt:
                self._end_session("left the alternate screen")
            self.modes[m] = on

    def _end_session(self, why, reset=False):
        if reset:
            self.drained = False
        if not self.session:
            return
        self._event("session end", why)
        self.session = False
        self.key = None
        self.modes.update({2508: False, 2509: False, 2510: False})
        self.nodes, self.root, self.focus, self.seq = {}, None, None, None
        self.awaiting_full = self.demand_outstanding = False
        self._drop_group()

    def _drop_group(self):
        if self._group and self._group.get("i") is not None:
            self._dead_groups.add(self._group["i"])
        self._group = None

    def _osc(self, body: bytes, term: bytes, length: int):
        num, _, rest = body.partition(b";")
        if num in (b"10", b"11", b"12") and rest == b"?":
            colour = {b"10": "ffff/ffff/ffff", b"11": "0000/0000/0000", b"12": "ffff/ffff/ffff"}[num]
            self.write(b"\x1b]" + num + f";rgb:{colour}".encode() + term)
        elif num == b"4" and rest.endswith(b";?"):
            self.write(b"\x1b]4;" + rest[:-1] + b"rgb:8080/8080/8080" + term)
        elif num == b"133" and rest[:1] in (b"A", b"D"):
            self._end_session(f"OSC 133 {rest[:1].decode()}")
        elif num == b"508":
            self._osc508(rest, term, length)

    # ----- OSC 508 ---------------------------------------------------------

    def _osc508(self, rest: bytes, term: bytes, length: int):
        self.stats["sequences"] += 1
        self.stats["bytes"] += length
        self.stats["max_sequence"] = max(self.stats["max_sequence"], length)
        if length > self.caps[1] * 1024:
            self._error(f"OSC 508 sequence of {length} bytes is over the {self.caps[1]} KiB chunk size (§3.3)")
        if term == b"\x07":
            self._warn("OSC 508 ended with BEL instead of ST")
        params_raw, _, payload = rest.partition(b";")
        params = {}
        for pair in params_raw.decode("latin-1").split(":"):
            k, eq, v = pair.partition("=")
            if not eq or not PARAM_KEY.fullmatch(k) or not PARAM_VALUE.fullmatch(v):
                self._warn(f"malformed OSC 508 parameter {pair!r} (§3.1)")
                continue
            params[k] = v
        t = params.get("t")
        if t not in ("update", "clear", "announce"):
            self._warn(f"OSC 508 message with unknown type t={t!r}, ignored (§3.1)")
            return
        if not self.support:
            self._error("sent OSC 508 although the terminal said it isn't supported (§6.1)")
            return
        if not self.session:
            self._error(f"sent t={t} while no session was enabled (§6.2, §6.5)")
            return
        if params.get("k") != self.key:
            # A terminal does nothing with it, as if it was only printed.
            self._error(f"sent t={t} {'with the wrong key' if 'k' in params else 'without the key'} (§6.2)" if self.key
                        else f"sent t={t} with a key that the terminal didn't give (§6.2)")
            return
        if t == "clear":
            self._event("clear", None)
            self.nodes, self.root, self.focus = {}, None, None
            return
        data = self._assemble(params, payload, t)
        if data is None:
            return
        self.stats["max_message"] = max(self.stats["max_message"], len(data))
        if len(data) > self.caps[2] * 1024:
            self._error(f"message of {len(data)} bytes is over the {self.caps[2]} KiB limit (§5.1)")
            return
        try:
            msg = json.loads(data)
        except (ValueError, UnicodeDecodeError) as e:
            self._error(f"payload isn't valid UTF-8 JSON: {e} (§3.1)")
            return
        if not isinstance(msg, dict):
            self._error("payload isn't a JSON object")
            return
        if t == "announce":
            self._announce(msg)
        else:
            full_flag = params.get("f") == "1"
            if full_flag != bool(msg.get("full")):
                self._error(f"f={int(full_flag)} doesn't match the payload's full={msg.get('full')} (§3.1)")
                return
            self._update(msg)

    def _assemble(self, params, payload, t):
        """Returns the decoded payload once a message is complete, else None."""
        i = params.get("i")
        if i is None:
            if self._group:
                self._error("an unchunked OSC 508 message arrived in the middle of a chunked one (§3.3)")
                self._drop_group()
            if params.get("m") == "1":
                self._error("m=1 without a chunk group id i (§3.3)")
                return None
            return self._decode(payload)
        if "n" not in params:
            self._error("chunk without an index n (§3.3: every chunk carries i and n)")
            n = self._group["n"] if self._group and self._group["i"] == i else 0
            params = dict(params, n=str(n))
        try:
            n = int(params["n"])
        except ValueError:
            self._error(f"bad chunk index n={params.get('n')!r}")
            return None
        now = time.time()
        if i in self._dead_groups:
            if n == 0:
                self._error(f"chunk group id {i} was reused (§3.3: use a different i for each message)")
                self._dead_groups.discard(i)
            else:
                return None
        if self._group and self._group["i"] != i:
            self._error("chunks of two messages were interleaved; the incomplete one was dropped (§3.3)")
            self._drop_group()
        if self._group is None:
            if n != 0:
                self._error(f"chunk {n} of group {i} arrived without chunk 0 (§3.3)")
                self._dead_groups.add(i)
                return None
            self._group = {"i": i, "n": 0, "data": b"", "t": t, "full": params.get("f"), "last": now}
            if params.get("f") == "1":
                self._full_started()
        g = self._group
        if n != g["n"]:
            self._error(f"chunk {n} of group {i} arrived out of order, expected {g['n']} (§3.3)")
            self._drop_group()
            return None
        if t != g["t"] or params.get("f") != g["full"]:
            self._error("chunks of one message disagree about t or f (§3.3)")
            self._drop_group()
            return None
        g["data"] += payload
        g["n"] += 1
        g["last"] = now
        if params.get("m") == "1":
            return None
        self._group = None
        self._dead_groups.add(i)
        if g["n"] > 1:
            self.stats["chunked"] += 1
        return self._decode(g["data"])

    def _decode(self, payload: bytes):
        if not B64.fullmatch(payload):
            self._error("payload isn't standard base64 without whitespace (§3.1)")
            return None
        try:
            return base64.b64decode(payload + b"=" * (-len(payload) % 4), validate=True)
        except binascii.Error as e:
            self._error(f"payload isn't valid base64: {e} (§3.1)")
            return None

    def _full_started(self):
        self.demand_outstanding = False

    def _announce(self, msg):
        self._event("announce", msg)
        self.announcements.append(msg)
        if not isinstance(msg.get("text"), str):
            self._error("announce without a text string (§4)")
        if msg.get("priority", "polite") not in ("polite", "assertive"):
            self._error(f"announce with unknown priority {msg.get('priority')!r} (§4)")

    def _update(self, u):
        full = bool(u.get("full"))
        seq = u.get("seq")
        if not isinstance(seq, int):
            self._error("update without an integer seq (§8.1)")
            return
        nodes_in = u.get("nodes", [])
        if not isinstance(nodes_in, list):
            self._error("nodes isn't an array (§8.1)")
            return
        if full:
            self._full_started()
            missing = [k for k in ("root", "focus", "name") if k not in u]
            if missing:
                self._error(f"full update without {', '.join(missing)} (§8.1)")
            nodes = {}
        else:
            if self.root is None or self.awaiting_full:
                self.stats["ignored"] += 1
                if self.root is None and not self.awaiting_full:
                    self._error("incremental update before any full update (§8.2)")
                return
            if seq != self.seq + 1:
                return self._reject(f"incremental update seq {seq} after {self.seq}; should be exactly +1 (§8.4)")
            nodes = dict(self.nodes)
        for n in nodes_in:
            if isinstance(n, dict):  # the names since draft 0.3.22 win
                for new, old in RENAMED.items():
                    if new in n:
                        n[old] = n.pop(new)
            problem = self._check_node(n)
            if problem:
                return self._reject(problem, full)
            nodes[n["id"]] = n
        for r in u.get("removed", []) or []:
            nodes.pop(r, None)
        root = u.get("root", self.root)
        problem, reach = check_tree(nodes, root)
        if problem:
            return self._reject(problem, full)
        dropped = len(nodes) - len(reach)
        if full and dropped:
            self._warn(f"full update carries {dropped} nodes not reachable from root")
        self.nodes = {i: nodes[i] for i in reach}
        self.root, self.seq = root, seq
        if len(self.nodes) > self.caps[3]:
            self._error(f"tree has {len(self.nodes)} nodes, over the terminal's limit of {self.caps[3]} (§5.1)")
        if "focus" in u:
            self.focus = u["focus"]
        if self.focus not in self.nodes:
            self.focus = self.root
        for k in ("name", "presentation", "region"):
            if k in u:
                setattr(self, k, u[k])
        if self.presentation not in (None, "replace", "supplement"):
            self._error(f"unknown presentation {self.presentation!r} (§8.1)")
        if self.region is not None:
            r = self.region
            if not isinstance(r, dict) or not isinstance(r.get("rows"), int) or r["rows"] < 1:
                self._error(f"region {r!r} isn't null or {{rows, cursor}} (§7.5)")
            elif not 0 <= r.get("cursor", r["rows"] - 1) < r["rows"]:
                self._error(f"region cursor {r.get('cursor')} is outside its {r['rows']} rows (§7.5)")
        if full:
            self.awaiting_full = False
        self.stats["full" if full else "delta"] += 1
        self._event("full" if full else "delta", f"seq={seq} nodes={len(nodes_in)} tree={len(self.nodes)}")
        self._lint(nodes_in)

    def _reject(self, why, full=False):
        self.stats["rejected"] += 1
        self._error(("rejected full update: " if full else "rejected incremental update: ") + why)
        if full:
            # §8.4: drop the tree and don't ask again straight away.
            self.nodes, self.root, self.focus = {}, None, None
            return
        self.awaiting_full = True
        if self.resync and self.session and not self.demand_outstanding:
            self.demand()

    def _check_node(self, n):
        if not isinstance(n, dict):
            return "a node isn't an object (§7.3)"
        i = n.get("id")
        if not isinstance(i, int) or isinstance(i, bool) or not 1 <= i <= 0xFFFFFFFF:
            return f"node id {i!r} isn't an integer from 1 to 2^32-1 (§7.2)"
        if not isinstance(n.get("role"), str):
            return f"node {i} has no role (§7.3)"
        kids = n.get("children", [])
        if not isinstance(kids, list) or not all(isinstance(c, int) for c in kids):
            return f"node {i} children isn't an array of ids (§7.3)"
        return None

    def _lint(self, nodes_in):
        bounds_used = self.caps[4] & 4
        rx, ry = self.cols, (self.region or {}).get("rows", self.rows) if isinstance(self.region, dict) else self.rows
        for n in nodes_in:
            i, role = n["id"], n["role"]
            if i not in self.nodes:
                continue
            if role not in ROLES:
                self._warn(f"unknown role {role!r} (§7.6)")
            acts = n.get("actions", [])
            for a in acts:
                if a not in ACTIONS and a not in TEXT_ACTIONS:
                    self._error(f"unknown action {a!r} (§9.1)")
            if "custom" in acts and not n.get("custom_actions"):
                self._warn(f"node lists custom without custom_actions (§9.2)")
            for ca in n.get("custom_actions", []) or []:
                if not (isinstance(ca, dict) and isinstance(ca.get("id"), int) and 1 <= ca["id"] <= 65535
                        and isinstance(ca.get("label"), str)):
                    self._error(f"bad custom action {ca!r} (§9.2)")
            interactive = bool(acts) or role in TEXTY
            if interactive and not n.get("label") and not n.get("labelled_by"):
                self._warn(f"interactive {role} without a label (§7.7)")
            if n.get("protected") and "value" in n:
                self._error("protected node carries a value (§7.3, §12.3)")
            b = n.get("bounds")
            if b is not None:
                if not (isinstance(b, list) and len(b) == 4 and all(isinstance(x, int) and x >= 0 for x in b)):
                    self._error(f"bounds {b!r} isn't [col, row, cols, rows] (§7.5)")
                elif b[0] + b[2] > rx or b[1] + b[3] > ry:
                    self._warn(f"bounds reach outside the {rx}x{ry} region (§7.5)")
            elif bounds_used and interactive:
                self._warn(f"interactive {role} without bounds (§7.5)")
            if "checked" in n and n["checked"] not in (True, False, "mixed"):
                self._error(f"checked={n['checked']!r} (§7.3)")
            if "live" in n and n["live"] not in ("off", "polite", "assertive"):
                self._error(f"live={n['live']!r} (§7.3)")
            if isinstance(n.get("pos"), int) and isinstance(n.get("size"), int) and n["pos"] > n["size"]:
                self._warn(f"pos {n['pos']} is past size {n['size']} (§7.3)")
            sel = n.get("sel")
            if sel is not None:
                length = len(n.get("value") or "")
                if not (isinstance(sel, dict) and all(isinstance(sel.get(k), int) and 0 <= sel[k] <= length
                                                      for k in ("anchor", "focus"))):
                    self._error(f"sel {sel!r} isn't within value's {length} code points (§7.8)")
            for k in ("labelled_by", "described_by", "controls"):
                for ref in n.get(k, []) or []:
                    if ref not in self.nodes:
                        self._warn(f"{k} refers to a node that isn't in the tree")
        if bounds_used and self.focus in self.nodes and self.focus != self.root \
                and "bounds" not in self.nodes[self.focus]:
            self._warn("focused node without bounds (§7.5)")


def check_tree(nodes, root):
    """(problem or None, reachable ids). §8.3 rule 4."""
    if root not in nodes:
        return f"root {root} isn't in the tree (§8.3)", set()
    reach, parent, stack = set(), {}, [root]
    while stack:
        i = stack.pop()
        if i in reach:
            continue
        reach.add(i)
        for c in nodes[i].get("children", []):
            if c not in nodes:
                return f"node {i} has child {c}, which isn't in the tree (§8.3)", reach
            if c in parent or c == root:
                return f"node {c} has more than one parent (§8.3)", reach
            parent[c] = i
            stack.append(c)
    return None, reach


def describe(n, bounds=True, values=True, width=60):
    def q(s):
        s = str(s)
        return json.dumps(s if len(s) <= width else s[:width - 1] + "…", ensure_ascii=False)
    bits = [n.get("role", "?")]
    if "label" in n:
        bits.append(q(n["label"]))
    if values and "value" in n:
        bits.append("value=" + q(n["value"]))
    for k in ("description", "placeholder"):
        if values and k in n:
            bits.append(f"{k}=" + q(n[k]))
    bits += [k for k in BOOL_FIELDS if n.get(k) is True]
    if "checked" in n:
        bits.append(f"checked={json.dumps(n['checked'])}")
    if "pos" in n or "size" in n:
        bits.append(f"pos={n.get('pos', '?')}/{n.get('size', '?')}")
    bits += [f"{k}={n[k]}" for k in NUM_FIELDS if k in n]
    if n.get("live"):
        bits.append(f"live={n['live']}")
    if n.get("actions"):
        bits.append("actions=" + ",".join(n["actions"]))
    if n.get("custom_actions"):
        bits.append("custom=" + ",".join(q(c.get("label")) for c in n["custom_actions"] if isinstance(c, dict)))
    if values and "sel" in n and isinstance(n["sel"], dict):
        bits.append(f"sel={n['sel'].get('anchor')}-{n['sel'].get('focus')}")
    if bounds and "bounds" in n:
        bits.append("@" + json.dumps(n["bounds"], separators=(",", ":")))
    return " ".join(bits)


# ----- command line ----------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="osc508term", description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit status: 0 no errors, 1 spec errors found, 2 no tree arrived.")
    ap.add_argument("--rows", type=int, default=30)
    ap.add_argument("--cols", type=int, default=100)
    ap.add_argument("--wait", type=float, default=10, help="seconds to wait for the first tree")
    ap.add_argument("--quiet", type=float, default=0.7, help="seconds without output that count as settled")
    ap.add_argument("--keys", action="append", default=[], metavar="KEYS",
                    help="keys to type after the tree arrives, e.g. 'ab<down><enter>'; repeat for steps")
    ap.add_argument("--act", action="append", default=[], metavar="ROLE:LABEL:ACTION[=VALUE]",
                    help="send an action to the first node with that role and label (either may be empty)")
    ap.add_argument("--isolate", action="store_true", help="run with a temporary HOME and XDG folders")
    ap.add_argument("--env", action="append", default=[], metavar="K=V")
    ap.add_argument("--cwd")
    ap.add_argument("--no-support", action="store_true", help="act as a terminal without OSC 508")
    ap.add_argument("--no-consumer", action="store_true", help="don't send demand on enable")
    ap.add_argument("--no-key", action="store_true", help="act as a terminal from before draft 0.3.25, without session keys")
    ap.add_argument("--flags", type=int, default=7, help="capability flags (1 actions, 2 text actions, 4 bounds)")
    ap.add_argument("--chunk", type=int, default=4, help="chunk size in KiB")
    ap.add_argument("--cursor", default="1,1", help="row,col that cursor position reports give")
    ap.add_argument("--ids", action="store_true", help="show node ids")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--trace", action="store_true", help="print events as they happen, on stderr")
    ap.add_argument("--raw", help="write everything the program printed to this file")
    ap.add_argument("--quit", default="", help="keys that make the program exit, to check it drains")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        ap.error("give a command after --")
    env = dict(kv.split("=", 1) for kv in a.env)
    t = Terminal(cmd, rows=a.rows, cols=a.cols, env=env, cwd=a.cwd, isolate=a.isolate,
                 support=not a.no_support, consumer=not a.no_consumer, keyed=not a.no_key, flags=a.flags,
                 chunk_kib=a.chunk, cursor=tuple(int(x) for x in a.cursor.split(",")),
                 log=sys.stderr if a.trace else None)
    status = 0
    try:
        if a.no_support:
            t.settle(a.quiet, a.wait)
        else:
            try:
                t.wait_for_tree(a.wait)
            except Timeout:
                status = 2
            t.settle(a.quiet)
        for step in a.keys:
            t.keys(step)
            t.settle(a.quiet)
        for spec in a.act:
            role, label, action = spec.split(":", 2)
            action, _, value = action.partition("=")
            node = t.find(role or None, label or None)
            payload = None
            if action == "set_value":
                payload = {"value": value}
            elif action == "set_selection":
                anchor, _, focus = value.partition(",")
                payload = {"anchor": int(anchor), "focus": int(focus or anchor)}
            t.act(node, action, custom_id=int(value) if action == "custom" else None, value=payload)
            t.settle(a.quiet)
        snapshot = t.render(ids=a.ids)
        if a.quit:
            t.keys(a.quit)
        t.close(timeout=3 if a.quit else 0.2)
    finally:
        if t.fd is not None:
            t.close(0)
        if a.raw:
            open(a.raw, "wb").write(t.raw)
    if a.json:
        print(json.dumps(t.report(), indent=2, ensure_ascii=False))
    else:
        print(snapshot)
        print()
        print(t.problems())
    if t.errors and status == 0:
        status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
