#!/usr/bin/env python3
"""What ConPTY does to OSC 508 messages, in both directions.

ConPTY is the layer Windows puts between every console program and its terminal. This script plays
both: it creates a pseudoconsole, runs itself inside as the program (`--child`), and compares what
one side sends with what the other side gets. Nothing here renders a tree; it only asks whether
the bytes survive.

    python windows/conpty.py                      the pseudoconsole built into Windows
    python windows/conpty.py --dll DIR            conpty.dll and OpenConsole.exe in DIR
    python windows/conpty.py --json out.json      also save every measurement

The two sides agree on what to do next over a loopback socket, so that the console carries only the
bytes being measured. The program reads its input as console records (ReadConsoleInputW), which is
what crossterm, tcell, Bubble Tea and Node all do, once with ENABLE_VIRTUAL_TERMINAL_INPUT set and
once without.

It measures and doesn't judge: the exit status is 0 unless a measurement couldn't be made."""
import argparse
import base64
import ctypes
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import time
from ctypes import wintypes as w

ESC = "\x1b"
ST = ESC + "\\"
QUERY = f"{ESC}[?2508$p"
DA1 = f"{ESC}[c"
# The fake terminal's replies. DA1 differs from what any conhost says about itself, so the program
# can tell who answered.
DA1_REPLY = f"{ESC}[?62;22;508c"
SUPPORTED = f"{ESC}[?2508;2$y"


def b64(obj):
    return base64.b64encode(json.dumps(obj, separators=(",", ":")).encode()).decode()


def update(nodes, chunk=4096):
    """A full update (spec §8.1), split into chunks when it's too long (§3.3)."""
    tree = {"seq": 1, "full": True, "name": "conpty", "root": 1, "focus": 1, "nodes": [
        {"id": 1, "role": "listbox", "label": "Results", "children": list(range(2, nodes + 2))}] + [
        {"id": i, "role": "option", "label": f"Item {i}: smörgåsbord"} for i in range(2, nodes + 2)]}
    data = b64(tree)
    if len(data) < chunk - 64:
        return f"{ESC}]508;t=update:f=1;{data}{ST}"
    size = chunk - 64
    pieces = [data[i:i + size] for i in range(0, len(data), size)]
    return "".join(
        f"{ESC}]508;t=update:f=1:i=7:n={n}{':m=1' if n < len(pieces) - 1 else ''};{piece}{ST}"
        for n, piece in enumerate(pieces))


# Program to terminal.
OUTBOUND = [
    ("enable (DECSET 2508)", f"{ESC}[?2508h"),
    ("actions on (DECSET 2509, 2510)", f"{ESC}[?2509h{ESC}[?2510h"),
    ("full update, one sequence", update(3)),
    ("full update, 88 KB in 22 chunks", update(900)),
    ("announce", f"{ESC}]508;t=announce;{b64({'text': 'Copied', 'priority': 'polite'})}{ST}"),
    ("clear", f"{ESC}]508;t=clear{ST}"),
    ("disable (DECRST 2508)", f"{ESC}[?2508l"),
]

# Terminal to program.
INBOUND = [
    ("capabilities", f"{ESC}[?508;1;1;4;1024;10000;7y"),
    ("demand", f"{ESC}[?508;2y"),
    ("idle", f"{ESC}[?508;3y"),
    ("click node 6", f"{ESC}[?508;4;0;6;1y"),
    ("text action (OSC)", f"{ESC}]508;t=action:node=2:do=set_value;{b64({'value': 'cargo t'})}{ST}"),
    ("demand between two keys", f"a{ESC}[?508;2yb"),
]


# --- Win32 -----------------------------------------------------------------------------------------

INVALID_HANDLE = ctypes.c_void_p(-1).value
VT_INPUT = 0x0200


class COORD(ctypes.Structure):
    _fields_ = [("X", w.SHORT), ("Y", w.SHORT)]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
                ("dwX", w.DWORD), ("dwY", w.DWORD), ("dwXSize", w.DWORD), ("dwYSize", w.DWORD),
                ("dwXCountChars", w.DWORD), ("dwYCountChars", w.DWORD), ("dwFillAttribute", w.DWORD),
                ("dwFlags", w.DWORD), ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE),
                ("hStdError", w.HANDLE)]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]


class KEY_EVENT_RECORD(ctypes.Structure):
    _fields_ = [("bKeyDown", w.BOOL), ("wRepeatCount", w.WORD), ("wVirtualKeyCode", w.WORD),
                ("wVirtualScanCode", w.WORD), ("UnicodeChar", w.WORD), ("dwControlKeyState", w.DWORD)]


class EVENT(ctypes.Union):
    _fields_ = [("KeyEvent", KEY_EVENT_RECORD), ("raw", ctypes.c_byte * 16)]


class INPUT_RECORD(ctypes.Structure):
    _fields_ = [("EventType", w.WORD), ("Event", EVENT)]


def win32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = w.HANDLE
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    k.CreatePipe.argtypes = [ctypes.POINTER(w.HANDLE), ctypes.POINTER(w.HANDLE), ctypes.c_void_p, w.DWORD]
    k.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.GetStdHandle.argtypes, k.GetStdHandle.restype = [w.DWORD], w.HANDLE
    k.SetStdHandle.argtypes = [w.DWORD, w.HANDLE]
    k.CloseHandle.argtypes = [w.HANDLE]
    k.GetConsoleMode.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    k.SetConsoleMode.argtypes = [w.HANDLE, w.DWORD]
    k.WriteConsoleW.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k.ReadConsoleInputW.argtypes = [w.HANDLE, ctypes.POINTER(INPUT_RECORD), w.DWORD, ctypes.POINTER(w.DWORD)]
    k.GetNumberOfConsoleInputEvents.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    k.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    k.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_size_t, ctypes.c_void_p,
                                            ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    k.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD,
                                 ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(PROCESS_INFORMATION)]
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
    return k


def check(ok, what):
    if not ok:
        raise OSError(f"{what}: {ctypes.WinError(ctypes.get_last_error())}")


# --- The control socket ----------------------------------------------------------------------------

class Lines:
    """JSON lines over the loopback socket."""

    def __init__(self, sock):
        self.sock, self.file = sock, sock.makefile("r", encoding="utf-8")

    def send(self, **msg):
        self.sock.sendall((json.dumps(msg) + "\n").encode())

    def recv(self):
        line = self.file.readline()
        if not line:
            raise EOFError("the other side went away")
        return json.loads(line)


# --- The program, inside the pseudoconsole ---------------------------------------------------------

def child(port):
    k = win32()
    rw, share, existing = 0xC0000000, 3, 3
    conin = k.CreateFileW("CONIN$", rw, share, None, existing, 0, None)
    conout = k.CreateFileW("CONOUT$", rw, share, None, existing, 0, None)
    check(conin != INVALID_HANDLE and conout != INVALID_HANDLE, "open the console")
    control = Lines(socket.create_connection(("127.0.0.1", port)))

    def write(text):
        # In pieces, because older consoles limit one WriteConsoleW call to about 64 KB.
        for i in range(0, len(text), 8000):
            n = w.DWORD()
            piece = text[i:i + 8000]
            check(k.WriteConsoleW(conout, piece, len(piece), ctypes.byref(n), None), "WriteConsoleW")

    def read(quiet=0.6, timeout=5):
        """Every key-down record, as [character, virtual key], until nothing has arrived for `quiet` seconds."""
        keys, end, last = [], time.monotonic() + timeout, time.monotonic()
        while time.monotonic() < end and time.monotonic() - last < quiet:
            n = w.DWORD()
            check(k.GetNumberOfConsoleInputEvents(conin, ctypes.byref(n)), "GetNumberOfConsoleInputEvents")
            if not n.value:
                time.sleep(0.01)
                continue
            records = (INPUT_RECORD * n.value)()
            check(k.ReadConsoleInputW(conin, records, n.value, ctypes.byref(n)), "ReadConsoleInputW")
            for r in records[:n.value]:
                key = r.Event.KeyEvent
                if r.EventType == 1 and key.bKeyDown:
                    keys.append([key.UnicodeChar, key.wVirtualKeyCode])
                    last = time.monotonic()
        return keys

    control.send(ready=True)
    while True:
        msg = control.recv()
        if msg["do"] == "exit":
            return
        if msg["do"] == "mode":
            # Raw input: no line editing, echo or Ctrl+C handling.
            mode = 0x0080 | (VT_INPUT if msg["vt_input"] else 0)
            check(k.SetConsoleMode(conin, mode), "SetConsoleMode(input)")
            # Processed output, wrap, VT processing, and no LF to CRLF translation.
            check(k.SetConsoleMode(conout, 0x1 | 0x2 | 0x4 | 0x8), "SetConsoleMode(output)")
            control.send(keys=read())
        elif msg["do"] == "write":
            write(msg["text"])
            control.send(done=True)
        elif msg["do"] == "read":
            control.send(keys=read())


# --- The terminal ----------------------------------------------------------------------------------

class Terminal:
    """The far side of a pseudoconsole. It answers DA1 and the OSC 508 support query, and keeps
    everything it's sent."""

    def __init__(self, dll=None):
        self.k = k = win32()
        lib, prefix = (ctypes.WinDLL(os.path.join(os.path.abspath(dll), "conpty.dll")), "Conpty") if dll else (k, "")
        self.create = getattr(lib, prefix + "CreatePseudoConsole")
        self.create.argtypes = [COORD, w.HANDLE, w.HANDLE, w.DWORD, ctypes.POINTER(ctypes.c_void_p)]
        self.create.restype = ctypes.c_long
        self.close_pc = getattr(lib, prefix + "ClosePseudoConsole")
        self.close_pc.argtypes, self.close_pc.restype = [ctypes.c_void_p], None

        in_read, self.input, self.output, out_write = w.HANDLE(), w.HANDLE(), w.HANDLE(), w.HANDLE()
        check(k.CreatePipe(ctypes.byref(in_read), ctypes.byref(self.input), None, 0), "CreatePipe")
        check(k.CreatePipe(ctypes.byref(self.output), ctypes.byref(out_write), None, 0), "CreatePipe")
        self.pc = ctypes.c_void_p()
        hr = self.create(COORD(120, 40), in_read, out_write, 0, ctypes.byref(self.pc))
        if hr != 0:
            raise OSError(f"CreatePseudoConsole failed: {hr & 0xFFFFFFFF:#x}")
        k.CloseHandle(in_read)
        k.CloseHandle(out_write)

        self.data, self.answered, self.last, self.lock = b"", 0, time.monotonic(), threading.Lock()
        self.queries = {DA1.encode(): DA1_REPLY, QUERY.encode(): SUPPORTED}
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = ctypes.create_string_buffer(65536)
        n = w.DWORD()
        while self.k.ReadFile(self.output, buf, len(buf), ctypes.byref(n), None) and n.value:
            with self.lock:
                self.data += buf.raw[:n.value]
                self.last = time.monotonic()
                # Answer the queries in the order they came.
                while True:
                    found = [(self.data.find(q, self.answered), q) for q in self.queries]
                    found = [f for f in found if f[0] >= 0]
                    if not found:
                        break
                    at, q = min(found)
                    self.answered = at + len(q)
                    self.write(self.queries[q])

    def write(self, text):
        data, n = text.encode(), w.DWORD()
        check(self.k.WriteFile(self.input, data, len(data), ctypes.byref(n), None), "WriteFile")

    def mark(self):
        with self.lock:
            return len(self.data)

    def settle(self, since, quiet=0.6, timeout=10):
        """What the program sent since `since`, once it has been quiet for a while."""
        end = time.monotonic() + timeout
        with self.lock:
            self.last = time.monotonic()
        while time.monotonic() < end and time.monotonic() - self.last < quiet:
            time.sleep(0.02)
        with self.lock:
            return self.data[since:]

    def run(self, argv):
        k, size = self.k, ctypes.c_size_t()
        k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        self.attributes = ctypes.create_string_buffer(size.value)
        check(k.InitializeProcThreadAttributeList(self.attributes, 1, 0, ctypes.byref(size)), "attribute list")
        check(k.UpdateProcThreadAttribute(self.attributes, 0, 0x00020016, self.pc, ctypes.sizeof(ctypes.c_void_p),
                                          None, None), "attach the pseudoconsole")
        si, pi = STARTUPINFOEXW(), PROCESS_INFORMATION()
        si.StartupInfo.cb = ctypes.sizeof(si)
        si.lpAttributeList = ctypes.addressof(self.attributes)
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        # A child is given its parent's standard handles when those are redirected, as they are in
        # CI, instead of the pseudoconsole's. A terminal has none, so be like one for a moment.
        ids = [w.DWORD(-n & 0xFFFFFFFF) for n in (10, 11, 12)]
        mine = [k.GetStdHandle(i) for i in ids]
        for i in ids:
            k.SetStdHandle(i, None)
        ok = k.CreateProcessW(None, line, None, None, False, 0x00080000, None, None,
                              ctypes.byref(si), ctypes.byref(pi))
        error = ctypes.get_last_error()
        for i, handle in zip(ids, mine):
            k.SetStdHandle(i, handle)
        if not ok:
            raise OSError(f"CreateProcess: {ctypes.WinError(error)}")
        k.CloseHandle(pi.hThread)
        self.process = pi.hProcess

    def close(self):
        if self.k.WaitForSingleObject(self.process, 3000) != 0:
            self.k.TerminateProcess(self.process, 1)
        self.close_pc(self.pc)


# --- The measurements ------------------------------------------------------------------------------

def show(data):
    text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
    text = text.replace(ESC, "ESC ")
    text = "".join(c if c.isprintable() else f"<{ord(c):02x}>" for c in text)
    return text if len(text) <= 160 else f"{text[:100]} … {text[-40:]} ({len(text)} characters)"


def text_of(keys):
    return b"".join(c.to_bytes(2, "little") for c, _ in keys if c).decode("utf-16-le", "replace")


def virtual_keys(keys):
    """Whether the records carry key codes, as typed keys do. A program that reads records can only
    tell a reply from typing if they don't."""
    codes = [vk for _, vk in keys]
    return "" if not codes else "none" if not any(codes) else "all" if all(codes) else "some"


def outbound(term, control, n, name, sent):
    before, after = f"<{n}-before>", f"<{n}-after>"
    start = term.mark()
    control.send(do="write", text=before + sent + after)
    control.recv()
    got = term.settle(start)
    whole = sent.encode() in got
    at, a, z = got.find(sent.encode()), got.find(before.encode()), got.find(after.encode())
    if whole and 0 <= a < at < z:
        result = "whole, in order"
    elif whole:
        result = "whole, out of order"
    elif all(piece.encode() + ST.encode() in got for piece in sent.split(ST)[:-1]):
        # A chunked message, which other output may interrupt between chunks (§3.3).
        result = "every chunk whole, other output between them"
    else:
        first = sent.split(ST)[0].encode()[:12]
        result = "changed" if first in got else "missing"
    return {"direction": "program → terminal", "name": name, "result": result, "sent": show(sent), "got": show(got)}


def inbound(term, control, name, sent, vt_input):
    term.write(sent)
    control.send(do="read")
    keys = control.recv()["keys"]
    got = text_of(keys)
    if got == sent:
        result = "whole"
    else:
        result = "changed" if got else "missing"
    return {"direction": "terminal → program", "name": name, "vt_input": vt_input, "result": result,
            "sent": show(sent), "got": show(got), "virtual_keys": virtual_keys(keys), "keys": keys}


def query(term, control, vt_input):
    start = term.mark()
    control.send(do="write", text=QUERY + DA1)
    control.recv()
    control.send(do="read")
    keys = control.recv()["keys"]
    got, reached = text_of(keys), term.settle(start, quiet=0.1)
    mode, da1 = got.find(f"{ESC}[?2508;"), got.rfind(f"{ESC}[?")
    if got == SUPPORTED + DA1_REPLY:
        result = "supported, the terminal answered"
    elif mode >= 0 and got[mode:].startswith(f"{ESC}[?2508;0$y") and SUPPORTED not in got:
        result = "not supported, ConPTY answered for the terminal"
    elif SUPPORTED in got and mode < da1 and got.find(SUPPORTED) < da1:
        result = "supported, with extra replies"
    else:
        result = "not supported" if got else "no reply"
    return {"direction": "support query", "name": "DECRQM 2508, then DA1", "vt_input": vt_input, "result": result,
            "sent": show(QUERY + DA1), "got": show(got), "reached_terminal": show(reached),
            "virtual_keys": virtual_keys(keys), "keys": keys}


def file_version(path):
    """A file's version, from its version resource."""
    v = ctypes.WinDLL("version")
    size = v.GetFileVersionInfoSizeW(path, None)
    buf = ctypes.create_string_buffer(size)
    if not size or not v.GetFileVersionInfoW(path, 0, size, buf):
        return "unknown"
    ptr, n = ctypes.c_void_p(), w.UINT()
    v.VerQueryValueW.argtypes = [ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.UINT)]
    if not v.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(n)):
        return "unknown"
    f = ctypes.cast(ptr, ctypes.POINTER(w.DWORD * 4)).contents
    return f"{f[2] >> 16}.{f[2] & 0xFFFF}.{f[3] >> 16}.{f[3] & 0xFFFF}"


def measure(dll):
    server = socket.create_server(("127.0.0.1", 0))
    server.settimeout(30)
    term = Terminal(dll)
    results = []
    try:
        term.run([sys.executable, os.path.abspath(__file__), "--child", str(server.getsockname()[1])])
        sock, _ = server.accept()
        sock.settimeout(60)
        control = Lines(sock)
        control.recv()
        startup = show(term.settle(0))
        for vt_input in (True, False):
            control.send(do="mode", vt_input=vt_input)
            control.recv()
            results.append(query(term, control, vt_input))
            for name, sent in INBOUND:
                results.append(inbound(term, control, name, sent, vt_input))
        for n, (name, sent) in enumerate(OUTBOUND):
            results.append(outbound(term, control, n, name, sent))
        control.send(do="exit")
    finally:
        if hasattr(term, "process"):
            term.close()
    host = os.path.join(os.path.abspath(dll), "OpenConsole.exe") if dll else os.path.join(
        os.environ["SystemRoot"], "System32", "conhost.exe")
    return {"windows": platform.version(), "machine": platform.machine(), "conpty": "bundled" if dll else "built in",
            "host": os.path.basename(host), "host_version": file_version(host), "startup": startup, "results": results}


def report(m):
    lines = [f"### {m['conpty'].capitalize()} ConPTY ({m['host']} {m['host_version']}) on Windows {m['windows']} "
             f"{m['machine']}", "", "| Direction | Message | VT input | Result | Key codes | Received, if not whole |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in m["results"]:
        vt = {True: "on", False: "off", None: ""}[r.get("vt_input")]
        got = "" if "whole" in r["result"] else "`" + r["got"].replace("|", "\\|").replace("`", "'") + "`"
        lines.append(f"| {r['direction']} | {r['name']} | {vt} | {r['result']} | {r.get('virtual_keys', '')} | {got} |")
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--dll", metavar="DIR", help="use the conpty.dll and OpenConsole.exe in DIR")
    p.add_argument("--json", metavar="FILE", help="save every measurement")
    p.add_argument("--child", type=int, metavar="PORT", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.child:
        return child(args.child)
    sys.stdout.reconfigure(encoding="utf-8")
    m = measure(args.dll)
    text = report(m)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(m, f, indent=1, ensure_ascii=False)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    main()
