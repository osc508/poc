#!/usr/bin/env python3
"""lindrive.py TERMINAL PROGRAM: runs inside session.sh, films the terminal with Orca's voice and
writes what Orca said after each key to $OUT/steps.json."""
import json, os, pathlib, re, subprocess, sys, time
T = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(T)); sys.dont_write_bytecode = True
from steps import STEPS
term, prog = sys.argv[1:3]; OUT = pathlib.Path(os.environ["OUT"]); H = os.path.expanduser("~")
src = (T / "drive.py").read_text()
launch = ["/usr/bin/python3", str(T / "launch.py"), prog, "1.5"]
def cmdline():
    if term == "ghostty":
        return [H + "/demo/out/ghostty/bin/ghostty", "--gtk-single-instance=false", "--title=" + prog, "--font-size=12", "--window-width=90", "--window-height=24", "-e", *launch], {}
    if term == "konsole":
        p = H + "/out/konsole"
        return [p + "/bin/konsole", "--separate", "--nofork", "-p", "TerminalColumns=100", "-p", "TerminalRows=24", "-e", *launch], {"XDG_DATA_DIRS": f"{p}/share:/usr/local/share:/usr/share", "LD_LIBRARY_PATH": p + "/lib64", "QT_QPA_PLATFORM": "wayland", "QT_ACCESSIBILITY": "1", "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"}
    e = {"GSETTINGS_BACKEND": "memory", "XDG_DATA_DIRS": f"{H}/out/gt/share:/usr/local/share:/usr/share", "LD_LIBRARY_PATH": H + "/out/vte/lib64"}
    return ["bash", str(T / "gt.sh"), *launch], e
sys.path.insert(0, str(T.parent / "look")); import look  # the one look of every demo video
cmd, more = look.linux(term, *cmdline())
sys.argv = ["drive", str(OUT / "take.mkv"), "480", "286", "960", "540", "", *cmd]
head, tail = src.split('log = open(os.environ["OUT"] + "/keys.txt", "w")')
head = head.replace("app = subprocess.Popen(cmd,", "app = subprocess.Popen(cmd, env={**os.environ, **more},").replace("time.time() < since + 12", "time.time() < since + 14")
exec(compile(head, "drive", "exec"))
KEYS.update({"tab": 15, "down": 108, "up": 103, "left": 105, "right": 106, "return": 28, "esc": 1, "bs": 14, "ctrl": 29, "shift": 42}); KEYS.update({str(d): 1 + d for d in range(1, 10)})
def hold(mod, k):
    call(RD, rd, RD + ".Session", "NotifyKeyboardKeycode", GLib.Variant("(ub)", (KEYS[mod], True))); time.sleep(.03); press(k); call(RD, rd, RD + ".Session", "NotifyKeyboardKeycode", GLib.Variant("(ub)", (KEYS[mod], False)))
orca = open(OUT / "orca.log", errors="replace"); orca.seek(0, 2)
def said():
    # echo keeps the whole line up to its settings
    return [re.sub(r"^.*SPEECH OUTPUT: ?'?", "", l).split("'{'")[0].strip().strip("'\"") for l in orca.read().splitlines() if "SPEECH OUTPUT" in l]
rows = []
for k, *want in STEPS[prog]:
    at = round(time.time() - start, 2)
    got = []
    if k == "start":
        end = time.time() + 60; time.sleep(3)
        while time.time() < end and not all(any(o in " ".join(got).lower() for o in w.split("|")) for w in want): got += said(); time.sleep(.2)
    elif k[0] == "w" and k[1:].isdigit(): time.sleep(int(k[1:]))
    elif k[0] == "=":
        for c in k[1:]: press("space" if c == " " else c); time.sleep(.4)
    elif k[:2] == "c-": hold("ctrl", k[2:])
    elif k == "?": hold("shift", "/")
    else: press(k)
    if k != "start":  # a slow start isn't a miss, so the next key waits up to 4 seconds for the words
        end = time.time() + 4; heard = lambda: all(re.search(r"(?<!\w)(" + "|".join(map(re.escape, w.split("|"))) + ")", " ".join(got).lower()) for w in want)
        while not heard() and time.time() < end: got += said(); time.sleep(.1)
    quiet(); time.sleep(.25)
    rows.append({"key": k, "want": want, "said": got + said(), "at": at}); print(rows[-1], flush=True)
    if app.poll() is not None and k != "start": break
time.sleep(8)  # lets Orca finish, and trim.py cuts what's left
(OUT / "steps.json").write_text(json.dumps(rows, ensure_ascii=False))
pipe.send_event(Gst.Event.new_eos()); msg = pipe.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
print("end", msg and msg.type, flush=True); pipe.set_state(Gst.State.NULL); app.terminate(); first.terminate()
