"""windrive.py READER PROGRAM: runs in the Windows VM's desktop. Opens the program in our Windows Terminal, presses keys and
writes what the screen reader said after each. NVDA is read from its log, JAWS from its speech history, Narrator only by ear."""
import ctypes, datetime, json, math, pathlib, re, struct, subprocess, sys, time
from ctypes import wintypes
D = pathlib.Path.home() / "osc508"; M = D / "matrix"; sys.path.insert(0, str(M)); from steps import STEPS; import look
reader, prog = sys.argv[1:3]; U = ctypes.windll.user32; EXE = str(D / "t4/terminal-0.0.1.0/WindowsTerminal.exe"); out = open(M / "out.txt", "w", encoding="utf-8", buffering=1)
now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
VK = {"up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "return": 13, "tab": 9, "esc": 27, "space": 32, "bs": 8}
def ev(vk, up=0): U.keybd_event(vk, U.MapVirtualKeyW(vk, 0) & 255, (1 if 0x21 <= vk <= 0x28 else 0) | (2 if up else 0), 0)
def tap(vk, *mods):
    for m in mods: ev(m)
    ev(vk); time.sleep(.03); ev(vk, 1)
    for m in mods[::-1]: ev(m, 1)
def press(k):
    if k[:2] == "c-": tap(ord(k[2:].upper()), 0x11)
    elif k in VK: tap(VK[k])
    else: r = U.VkKeyScanW(ord(k)); tap(r & 255, *([0x10] if r >> 8 & 1 else []))
def windows():
    f = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        n = ctypes.create_unicode_buffer(256); U.GetClassNameW(h, n, 256)
        if n.value == "CASCADIA_HOSTING_WINDOW_CLASS" and U.IsWindowVisible(h): f.append(h)
        return True
    U.EnumWindows(each, 0); return set(f)
class Nvda:
    log = D / "nvda.log"
    def __init__(s): s.at = s.log.stat().st_size
    def data(s):
        with open(s.log, "rb") as f: f.seek(s.at); return f.read()
    def said(s, least, most, want=()):
        t0 = last = time.monotonic(); n = 0
        while time.monotonic() < t0 + most:
            d = s.data()
            if len(d) != n: n, last = len(d), time.monotonic()
            hit = all(any(o.encode() in d.lower() for o in w.split("|")) for w in want)
            if time.monotonic() - t0 > least and time.monotonic() - last > (1 if hit else 58 if t0 - T0 <= 1 else 9 if want else 2.5): break
            time.sleep(.05)
        s.at += len(d); r = []
        for m in re.finditer(r"^IO - speech\.speech\.speak \(([\d:.]+)\).*\r?\nSpeaking \[(.*)\]\r?$", d.decode("utf-8", "replace"), re.M):
            w = re.sub(r"\w+Command ?\([^()]*\)", "", m[2]); r.append("  ".join(a or b for a, b in re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", w)))
        time.sleep(min(5, max([len(x) for x in r] or [0]) / 18)); return r
class Jaws:
    o = D / "jaws-said.txt"
    def said(s, least, most, want=()):
        time.sleep(max(least, 1.8)); s.o.unlink(missing_ok=True); tap(0x7B, 0x11, 0x10); end = time.monotonic() + 4
        while not s.o.exists() and time.monotonic() < end: time.sleep(.05)
        if not s.o.exists(): return ["(no speech history came back)"]
        time.sleep(.15); r = [x.strip() for x in s.o.read_bytes().decode("utf-16").splitlines() if x.strip()]; time.sleep(min(5, max([len(x) for x in r] or [0]) / 18)); return r
class Ear:
    def said(s, least, most, want=()): time.sleep(least + 3.5); return []
def mark():
    """A white rectangle and a 3 kHz beep at the same moment. win.py lines the picture and the sound up by them, then cuts them off."""
    W = ctypes.windll.winmm; rate = 48000; o = ctypes.c_void_p(); f = struct.pack("<HHIIHHH", 1, 1, rate, rate * 2, 2, 16, 0)
    pcm = b"\0\0" * (rate // 2) + b"".join(struct.pack("<h", int(16000 * math.sin(2 * math.pi * 3000 * i / rate))) for i in range(rate // 5)) + b"\0\0" * (rate // 5)
    class Hdr(ctypes.Structure): _fields_ = [("data", ctypes.c_char_p), ("n", wintypes.DWORD), ("rec", wintypes.DWORD), ("user", ctypes.c_void_p), ("flags", wintypes.DWORD), ("loops", wintypes.DWORD), ("next", ctypes.c_void_p), ("res", ctypes.c_void_p)]
    class Time(ctypes.Structure): _fields_ = [("type", wintypes.UINT), ("v", wintypes.DWORD * 2)]
    U.CreateWindowExW.restype = wintypes.HWND; U.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
    w = U.CreateWindowExW(0x08000088, "STATIC", "", 0x80000006, 0, 0, 800, 540, None, None, None, None)
    if W.waveOutOpen(ctypes.byref(o), -1, f, 0, 0, 0): raise RuntimeError("no sound device")
    h = Hdr(pcm, len(pcm)); W.waveOutPrepareHeader(o, ctypes.byref(h), ctypes.sizeof(h)); W.waveOutWrite(o, ctypes.byref(h), ctypes.sizeof(h)); t = Time(2); end = time.monotonic() + 5
    while time.monotonic() < end:
        t.type = 2; W.waveOutGetPosition(o, ctypes.byref(t), ctypes.sizeof(t))
        if t.v[0] >= rate // 2: break
        time.sleep(.001)
    U.ShowWindow(w, 4); U.UpdateWindow(w); ctypes.windll.dwmapi.DwmFlush(); print("MARK", now(), t.v[0], file=out); time.sleep(.3); U.DestroyWindow(w); time.sleep(.3)
    W.waveOutReset(o); W.waveOutUnprepareHeader(o, ctypes.byref(h), ctypes.sizeof(h)); W.waveOutClose(o)
ctypes.windll.kernel32.SetThreadExecutionState(0x80000003); U.SetProcessDPIAware()
for w in windows(): U.PostMessageW(w, 0x10, 0, 0)
time.sleep(2); mark(); time.sleep(.5); before = windows(); L = {"nvda": Nvda, "jaws": Jaws, "narrator": Ear}[reader](); py = sys.executable.replace("pythonw", "python")
(M / "go.cmd").write_text(f'@set PYTHONUTF8=1\r\n@"{py}" "{M}\\launch.py" {prog} 3\r\n')
look.windows(EXE)  # the one look of every demo video
subprocess.Popen([EXE, "-w", "new", "--title", prog, "--suppressApplicationTitle", "cmd", "/c", str(M / "go.cmd")]); end = time.monotonic() + 25
while not (new := windows() - before) and time.monotonic() < end: time.sleep(.02)
h = new.pop(); print("WINDOW", now(), file=out); U.SetWindowPos(h, 0, -7, 0, 814, 560, 0x40); tap(0xFF); U.SetForegroundWindow(h); U.SetCursorPos(799, 599); rows = []; T0 = t0 = time.monotonic()
try:
    for k, *want in STEPS[prog]:
        at = round(time.monotonic() - t0, 2); least, most = 1, 8
        if k == "start": least, most = ({"nanocoder": 20, "opencode": 50, "posting": 18, "wiki": 11}.get(prog, 12) if reader != "nvda" else 5), 90
        elif k[0] == "w" and k[1:].isdigit(): least = int(k[1:])
        else:
            if U.GetForegroundWindow() != h:
                if not U.IsWindow(h): break
                U.SetForegroundWindow(h); time.sleep(.3)
                if U.GetForegroundWindow() != h: print("NOT IN FRONT", k, file=out); break
            for c in k[1:] if k[0] == "=" else [k]: press("space" if c == " " else c); time.sleep(.35 if k[0] == "=" else 0)
            if (prog, k) == ("opencode", "return"): least, most = (1 if reader == "nvda" else 11), 16  # the reply takes about 6 seconds there
        rows.append({"key": k, "want": want, "said": L.said(least, most, want), "at": at}); print(rows[-1], file=out)
        if not U.IsWindow(h): break
finally:
    time.sleep(10)  # lets the screen reader finish, and trim.py cuts what's left
    print("END", now(), file=out); (M / "steps.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    if U.IsWindow(h): U.PostMessageW(h, 0x10, 0, 0)
    time.sleep(.5); mark(); time.sleep(.5); print("done", file=out)
