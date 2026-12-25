"""win.py READER PROGRAM: on the Mac. One recorded test in the Windows VM. VirtualBox films the picture and loop.ps1
the sound inside Windows, so nothing shows or sounds here. A flash and a beep before and after the test line the two up."""
import array, datetime as dt, json, os, struct, shutil, pathlib, re, subprocess as P, sys, time
reader, prog = sys.argv[1:3]; T = pathlib.Path(__file__).resolve().parent; W = T / "windows-vm"; V = "osc508-windows"; U = os.environ["VM_USER"] + "@127.0.0.1:"; n = f"windows-{reader}-terminal-{prog}"; D = T / "results" / n; D.mkdir(parents=True, exist_ok=True)
sh = lambda *a, t=240: P.run([str(x) for x in a], capture_output=True, text=True, timeout=t); utc = lambda s: dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*(Z|\+00:00)$", r"\1+00:00", s.strip())).timestamp()
raw = T / "raw"; raw.mkdir(exist_ok=True)
for f in raw.glob("vm*"): f.unlink()
sh("VBoxManage", "controlvm", V, "recording", "stop")
made = pathlib.Path(re.search(r"^ +File: +(.+)$", sh("VBoxManage", "showvminfo", V).stdout, re.M)[1])  # can't be changed while the VM runs
if made.exists(): made.rename(raw / f"found-{int(time.time())}.webm")
print(sh(W / "pw", W / "jaws/looptask.ps1", n, 200).stdout.strip())
sh("VBoxManage", "controlvm", V, "keyboardputscancode", "1d", "9d"); time.sleep(3)  # wakes the display
sh("VBoxManage", "controlvm", V, "recording", "start")
try: r = sh(W / "pw", T / "windrive.ps1", reader, prog).stdout
finally: sh("VBoxManage", "controlvm", V, "recording", "stop")
sh(W / "vm", rf"echo x> osc508\film\{n}.wav.stop"); time.sleep(2); (D / "drive.log").write_text(r)
sh(W / "up", f"{U}osc508/film/{n}.wav", f"{U}osc508/film/{n}.wav.txt", f"{U}osc508/film/{n}.wav.packets", f"{U}osc508/matrix/steps.json", D); sh(W / "vm", rf"del /q osc508\film\{n}.wav*")
video = raw / "vm.webm"; shutil.move(made, video); wav = D / f"{n}.wav"; w = utc(re.search(r"WINDOW (\S+)", r)[1]); e = utc(re.search(r"END (\S+)", r)[1]); m1, m2 = [utc(x) for x in re.findall(r"MARK (\S+)", r)]
def even():
    """The VM's sound card runs unevenly, up to a second fast or slow in a clip. Every packet says when it was played, so put it there
    by adding or leaving out silence between words. Speech itself is kept whole."""
    b = wav.read_bytes(); i = b.index(b"data") + 8; rate, al = struct.unpack("<I", b[24:28])[0], struct.unpack("<H", b[32:34])[0]
    if struct.unpack("<H", b[34:36])[0] != 32: raise RuntimeError("the sound isn't in 32-bit floats")
    o = bytearray(); q0 = None; still = 0
    for l in (D / f"{n}.wav.packets").read_text().splitlines():
        q, k, _ = map(int, l.split()); s = b[i:i + k * al]; i += k * al; q0 = q0 or q; x = array.array("f", s); still = still + 1 if max(x) < .003 and min(x) > -.003 else 0
        d = len(o) / al / rate - (q - q0) / 1e7
        if still > 3 and d > .01: continue
        if still > 3 and d < -.02: o += bytes(int(-d * rate) * al)
        o += s
    wav.write_bytes(b[:b.index(b"data") + 4] + struct.pack("<I", len(o)) + o)
even()
def flash():  # when the white rectangle comes up, in the picture's time
    b = P.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=50:start_time=0,crop=700:400:150:120,scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    return [i / 50 for i in range(1, len(b)) if b[i] > 225 and b[i - 1] <= 225]
def beep():  # when the beeps start, in the sound's time
    b = array.array("h", P.run(["ffmpeg", "-v", "error", "-i", str(wav), "-af", "aresample=16000,bandpass=f=3000:width_type=h:w=60,bandpass=f=3000:width_type=h:w=60", "-ac", "1", "-f", "s16le", "-"], capture_output=True).stdout)
    p = [max(map(abs, b[i:i + 80])) for i in range(0, len(b) - 80, 80)]; o = []; i = 0
    while i < len(p) - 34:  # Narrator turns other sounds down while it speaks, but only the beep stays at 3 kHz for 0.17 s
        w = p[i:i + 34]
        if min(w) > 1000 and min(w) > max(w) * .4: o.append(i / 200); i += 100
        else: i += 1
    return o
v, a = flash(), beep(); print("marks", v, a, round(m2 - m1, 2), file=sys.stderr)
pair = lambda x: min(((p, q) for p in x for q in x if q > p), key=lambda z: abs(z[1] - z[0] - (m2 - m1)), default=(0, 0)); (v1, v2), (a1, a2) = pair(v), pair(a)
rate = (a2 - a1) / (v2 - v1) if v2 > v1 else 0; off = (v2 - v1) - (a2 - a1); (D / "sync.json").write_text(json.dumps({"picture": [v1, v2], "sound": [a1, a2], "clock": m2 - m1, "sound_lost": round(off, 3)}))
if abs(v2 - v1 - (m2 - m1)) > .5 or abs(off) > .2: print(f"FAILED: the marks don't fit, {off:.2f} s of sound lost"); sys.exit(5)
st, ln = v1 + w - m1, e - w + .5; s2 = a1 + (st - v1) * rate
p = sh("ffmpeg", "-v", "error", "-y", "-i", video, "-i", wav, "-filter_complex", f"[0:v]fps=30:start_time=0,trim={st:.3f}:{st + ln:.3f},setpts=PTS-STARTPTS,crop=800:600:112:84,format=yuv420p[v];[1:a]atrim={s2:.3f}:{s2 + ln * rate:.3f},asetpts=PTS-STARTPTS,atempo={rate:.6f}[a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", D / "video.mp4"); print(p.stderr[-600:])
if "KEEP" in os.environ: sys.exit()
for f in (D / f"{n}.wav", D / f"{n}.wav.txt", D / f"{n}.wav.packets"): f.unlink(missing_ok=True)
print(sh(sys.executable, T / "judge.py", D).stdout)
