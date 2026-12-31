#!/usr/bin/env python3
"""drive.py FILE X Y W H STEPS CMD...: films part of the virtual screen with
sound while it types. STEPS are separated by "|": a number waits that many
seconds, "quiet" waits until Orca has stopped talking, "type:abc" types, anything else is a key name such as Down."""
import subprocess, sys, time, os, pathlib
import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst
Gst.init(None)
out, x, y, w, h, steps, *cmd = sys.argv[1:]
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
M = "org.gnome.Mutter."
def call(name, path, iface, method, args=None):
    return bus.call_sync(name, path, iface, method, args, None, 0, 10000, None)
RD, SC = M + "RemoteDesktop", M + "ScreenCast"
rd, = call(RD, "/org/gnome/Mutter/RemoteDesktop", RD, "CreateSession")
sid, = call(RD, rd, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (RD + ".Session", "SessionId")))
sc, = call(SC, "/org/gnome/Mutter/ScreenCast", SC, "CreateSession", GLib.Variant("(a{sv})", ({"remote-desktop-session-id": GLib.Variant("s", sid)},)))
stream, = call(SC, sc, SC + ".Session", "RecordArea", GLib.Variant("(iiiia{sv})", (int(x), int(y), int(w), int(h), {"cursor-mode": GLib.Variant("u", 0)})))
node = []
loop = GLib.MainLoop()
bus.signal_subscribe(None, SC + ".Stream", "PipeWireStreamAdded", stream, None, 0, lambda *a: (node.append(a[5][0]), loop.quit()))
call(RD, rd, RD + ".Session", "Start")
GLib.timeout_add_seconds(10, loop.quit)
loop.run()
print("node", node, flush=True)
KEYS = {"Shift": 42, "Down": 108, "Up": 103, "Return": 28, "Escape": 1, "BackSpace": 14, "space": 57, ".": 52, "/": 53, "_": None}
for row, first in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    for i, c in enumerate(row): KEYS[c] = first + i
def press(k):
    for down in (True, False):
        call(RD, rd, RD + ".Session", "NotifyKeyboardKeycode", GLib.Variant("(ub)", (KEYS[k], down)))
        time.sleep(0.04)
# Orca misses the focus moving into the very first window of a session, so there
# is a small one already, which the program's own window then covers.
first = subprocess.Popen([sys.executable, "-c", """
import gi; gi.require_version("Gtk", "4.0")
from gi.repository import Gtk
app = Gtk.Application(application_id="test.First")
app.connect("activate", lambda a: Gtk.ApplicationWindow(application=a, title="Desktop", default_width=200, default_height=100).present())
app.run()"""], stderr=subprocess.DEVNULL)
time.sleep(2); press("Shift"); time.sleep(1.5)
app = subprocess.Popen(cmd, stdout=open(os.environ["OUT"] + "/app.log", "w"), stderr=subprocess.STDOUT)
pipe = Gst.parse_launch(
    f"matroskamux name=m ! filesink location={out} "
    f"pipewiresrc path={node[0]} do-timestamp=true keepalive-time=33 ! videoconvert ! video/x-raw,format=I420,colorimetry=(string)1:4:0:0 ! queue max-size-time=0 max-size-bytes=0 max-size-buffers=0 ! jpegenc quality=97 ! m. "
    "pulsesrc device=demo.monitor do-timestamp=true ! audio/x-raw,rate=48000,channels=2 ! audiorate tolerance=20000000 ! queue max-size-time=0 max-size-bytes=0 max-size-buffers=0 ! audioconvert ! level name=l interval=50000000 ! flacenc ! m. ")
pipe.set_state(Gst.State.PLAYING)
start = time.time()
loud = [0.0]
def levels(bus, msg):
    st = msg.get_structure()
    if st and st.get_name() == "level" and max(st.get_value("peak")) > -45: loud[0] = time.time()
    return Gst.BusSyncReply.PASS
pipe.get_bus().set_sync_handler(levels)
def quiet():
    """Speech has to start within 1.2 s, and then stop for 0.45 s."""
    since = time.time()
    while time.time() < since + 12:
        time.sleep(0.05)
        now = time.time()
        if loud[0] > since + 0.15 and now - loud[0] > 0.45: return
        if loud[0] <= since + 0.15 and now > since + 1.2: return
log = open(os.environ["OUT"] + "/keys.txt", "w")
for s in steps.split("|"):
    if s.replace(".", "").isdigit() and s != ".": time.sleep(float(s)); continue
    if s == "quiet": quiet(); continue
    for k in (s[5:] if s.startswith("type:") else [s]):
        print(f"{time.strftime('%H:%M:%S')}.{int(time.time()%1*1000):03} {time.time()-start:6.2f} {k}", file=log, flush=True)
        press(k)
        if s.startswith("type:"): time.sleep(float(os.environ.get("TYPE_DELAY", "0.45")))
pipe.send_event(Gst.Event.new_eos())
msg = pipe.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
print("end", msg and msg.type, msg and msg.type == Gst.MessageType.ERROR and msg.parse_error())
pipe.set_state(Gst.State.NULL)
app.terminate(); first.terminate()
