"""win.py READER PROGRAM: on the Mac. One recorded test in the Windows VM. VirtualBox films the picture and loop.ps1
the sound inside Windows, so nothing shows or sounds here. The two are joined by the guest's clock."""
import datetime as dt, os, shutil, pathlib, re, subprocess as P, sys, time
reader, prog = sys.argv[1:3]; T = pathlib.Path(__file__).resolve().parent; W = T / "windows-vm"; V = "osc508-windows"; U = os.environ["VM_USER"] + "@127.0.0.1:"; n = f"windows-{reader}-terminal-{prog}"; D = T / "results" / n; D.mkdir(parents=True, exist_ok=True)
sh = lambda *a, t=240: P.run([str(x) for x in a], capture_output=True, text=True, timeout=t); utc = lambda s: dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*(Z|\+00:00)$", r"\1+00:00", s.strip())).timestamp()
raw = T / "raw"; raw.mkdir(exist_ok=True)
for f in raw.glob("vm*"): f.unlink()
sh("VBoxManage", "controlvm", V, "recording", "stop")
made = pathlib.Path(re.search(r"^ +File: +(.+)$", sh("VBoxManage", "showvminfo", V).stdout, re.M)[1])  # can't be changed while the VM runs
if made.exists(): made.rename(raw / f"found-{int(time.time())}.webm")
print(sh(W / "pw", W / "jaws/looptask.ps1", n, 200).stdout.strip())
c = P.Popen([W / "vm", r"powershell -NoProfile -ExecutionPolicy Bypass -File osc508\clock.ps1"], stdout=P.PIPE, text=True); off = max(utc(l) - time.time() for l in iter(c.stdout.readline, "") if l.strip())
sh("VBoxManage", "controlvm", V, "keyboardputscancode", "1d", "9d"); time.sleep(3)  # wakes the display
a = time.time(); sh("VBoxManage", "controlvm", V, "recording", "start"); tv = (a + time.time()) / 2 + off
try: r = sh(W / "pw", T / "windrive.ps1", reader, prog).stdout
finally: sh("VBoxManage", "controlvm", V, "recording", "stop")
sh(W / "vm", rf"echo x> osc508\film\{n}.wav.stop"); time.sleep(2); (D / "drive.log").write_text(r)
sh(W / "up", f"{U}osc508/film/{n}.wav", f"{U}osc508/film/{n}.wav.txt", f"{U}osc508/matrix/steps.json", D); sh(W / "vm", rf"del /q osc508\film\{n}.wav*")
info = (D / f"{n}.wav.txt").read_text(encoding="utf-8-sig"); video = raw / "vm.webm"; shutil.move(made, video); ta = utc(info.split()[0]); w = utc(re.search(r"WINDOW (\S+)", r)[1]); e = utc(re.search(r"END (\S+)", r)[1]); st, ln = w - tv, e - w + .5
p = sh("ffmpeg", "-v", "error", "-y", "-ss", f"{st:.3f}", "-t", f"{ln:.3f}", "-i", video, "-ss", f"{st + tv - ta:.3f}", "-t", f"{ln:.3f}", "-i", D / f"{n}.wav", "-map", "0:v", "-map", "1:a", "-vf", "crop=800:600:112:84,fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", D / "video.mp4"); print(p.stderr[-600:])
for f in (D / f"{n}.wav", D / f"{n}.wav.txt", video): f.unlink(missing_ok=True)
print(sh(sys.executable, T / "judge.py", D).stdout)
