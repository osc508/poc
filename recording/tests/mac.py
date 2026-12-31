"""mac.py TERMINAL PROGRAM: one recorded test with VoiceOver, which must already be on.

Takes the focus and presses real keys, only while the terminal under test is in front. Exits with 3 as soon
as someone uses the Mac or another window gets into the picture, so that the caller can try again later."""
import json, os, pathlib, re, signal, shutil, subprocess, sys, time
sys.dont_write_bytecode = True
R = pathlib.Path(__file__).resolve().parents[3]; D = pathlib.Path(__file__).resolve().parent
for p in (R / "spec/acid-test/runner", R / "iterm2-osc508/tmp", D): sys.path.insert(0, str(p))
os.environ["ITERM_SUITE"] = "osc508posting"  # its first-run questions are answered
import run, run_iterm, voiceover; from voiceover import Voice, script; from steps import STEPS
term, prog = sys.argv[1:3]; out = D / "results" / f"macos-voiceover-{term}-{prog}"; out.mkdir(parents=True, exist_ok=True)
X, Y, W, H, TOP = 120, 165, 1200, 675, 305  # VoiceOver's caption panel goes above the window
sh = lambda *a: subprocess.run([str(x) for x in a], capture_output=True, text=True).stdout.strip()
osa = lambda s: subprocess.run(["osascript", "-e", s], capture_output=True, text=True)
born = time.time(); vo = sh("pgrep", "-x", "VoiceOver"); rows = []; rec = v = drop = None; status = 0
class Used(RuntimeError): pass
def ok():
    if min(float(l.split()[1]) for l in sh(D / "idle").splitlines()) < min(15, time.time() - born - .5): raise Used("someone used the Mac")
    if not vo or sh("pgrep", "-x", "VoiceOver") != vo: raise Used("VoiceOver isn't on any more")
    seen = [l.split() for l in sh(D / "over", X, Y, W, H, drop.pid).splitlines()]
    other = [s for s in seen if int(s[0]) not in (r.pid, drop.pid) and s[2] not in ("VoiceOver", "Window_Server")]
    if other: raise Used(f"another window is in the picture: {other}")
CODES = {"down": 125, "up": 126, "left": 123, "right": 124, "return": 36, "esc": 53, "tab": 48, "bs": 51, "space": 49, "/": 44}  # keystroke "/" seems to press the number pad's, on an American layout
def front():
    if v.in_front(): return
    osa(f'tell application "System Events" to set frontmost of (first process whose unix id is {r.pid}) to true'); time.sleep(.4)
    if not v.in_front(): raise RuntimeError("the terminal isn't in front, so no key was pressed")
def press(k):
    front()
    if k[:2] == "c-": script(f'tell application "System Events" to keystroke "{k[2:]}" using control down')
    else: script('tell application "System Events" to ' + (f"key code {CODES[k]}" if k in CODES else f'keystroke "{k}"'))
sys.path.insert(0, str(D.parent / "look")); import look  # the one look of every demo video
r = run.Runner(term, front=True); look.mac(r); s = r.dir / "go.sh"
s.write_text(f"#!/bin/sh\nexport PATH={os.path.dirname(shutil.which('node'))}:/opt/homebrew/bin:/usr/bin:/bin\nexec {sys.executable} {D}/launch.py {prog} {10 if term == 'box' else 5}\n"); s.chmod(0o755)
try:
    drop = subprocess.Popen([D / "backdrop", *map(str, (X - 2, Y - 2, W + 4, H + 4))], stdout=subprocess.PIPE, text=True); drop.stdout.readline()
    r.before = set(r.pids()); getattr(r, "start_" + term)(s); end = time.time() + 12
    while not (new := [p for p in r.pids() if p not in r.before]) and time.time() < end: time.sleep(.1)
    if not new: raise RuntimeError("the terminal didn't start")
    r.pid = new[-1]; end = time.time() + 5; win = []
    while time.time() < end:
        osa(f'tell application "System Events" to tell (first process whose unix id is {r.pid})\nset frontmost to true\nset position of window 1 to {{{X}, {TOP}}}\nset size of window 1 to {{{W}, {Y + H - TOP}}}\nend tell'); time.sleep(.2)
        win = [[float(n) for n in l.split()[1:]] for l in sh(D / "win", r.pid).splitlines()]
        if any(abs(w[0] - X) < 3 and abs(w[1] - TOP) < 3 and w[2] <= W + 2 and w[3] <= Y + H - TOP + 2 for w in win): break
    else: raise RuntimeError(f"the window isn't in place: {win}")
    ok(); (out / "take.mp4").unlink(missing_ok=True)
    rec = subprocess.Popen([D / "rec", out / "take.mp4", *map(str, (X, Y, W, H, W, H, 150))], stdout=subprocess.PIPE, text=True); print(rec.stdout.readline().strip())
    v = Voice(r.pid); t0 = time.time()
    for k, *want in STEPS[prog]:
        ok(); at = round(time.time() - t0, 2); said = [] if k == "start" else (v.take(), [])[1]; began = time.time(); least, most = 1.2, 7
        if k == "start": least, most = {"nanocoder": 9, "opencode": 10, "posting": 9, "zellij": 8}.get(prog, 6.5) + (5 if term == "box" else 0), 24
        elif k[0] == "w" and k[1:].isdigit(): least = int(k[1:])
        elif k[0] == "=":
            for c in k[1:]: press("space" if c == " " else c); time.sleep(.3); said += v.take()
        else: press(k)
        last = time.time(); hit = lambda: all(any(o in " ".join(said).lower() for o in w.split("|")) for w in want)
        while time.time() < began + most:
            if n := v.take(): said += n; last = time.time()
            if time.time() - began > least and time.time() - last > (.9 if hit() else (14 if prog == "opencode" else 8) if k == "start" else 5 if want else 2.2): break
            time.sleep(.04)
        longest = max([len(x) for x in said if "You are currently" not in x] or [0]); time.sleep(max(0, min(6, longest / 17) - (time.time() - last)))
        said += v.take(); rows.append({"key": k, "want": want, "said": [x for x in said if x], "at": at}); print(rows[-1], flush=True)
        if r.pid not in r.pids(): break
    end = time.time() + 8  # lets VoiceOver finish, and trim.py cuts what's left
    while time.time() < end and r.pid in r.pids(): time.sleep(.05)  # another app comes to the front once the terminal is gone, see tidy.py
except Used as e: print("STOPPED:", e); status = 3
except Exception as e: print("FAILED:", repr(e)); (out / "failed.txt").write_text(repr(e)); status = 4
finally:
    if rec: rec.send_signal(signal.SIGINT); rec.wait(12)
    if v: v.stop()
    if getattr(r, "pid", 0):
        try: os.kill(r.pid, signal.SIGTERM)
        except ProcessLookupError: pass
    if term == "box": subprocess.run([str(run.ZELLIJ), "kill-all-sessions", "-y"], env={**os.environ, "HOME": str(r.dir / "home"), "ZELLIJ_SOCKET_DIR": str(r.dir / "z")}, capture_output=True)
    if drop: drop.kill()
    (out / "steps.json").write_text(json.dumps(rows, ensure_ascii=False)); time.sleep(.5); shutil.rmtree(r.dir, True)
if (out / "take.mp4").exists():
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out / "take.mp4", "-c:v", "libx264", "-crf", "24", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out / "video.mp4"]) ; (out / "take.mp4").unlink()
subprocess.run([sys.executable, D / "judge.py", out]); sys.exit(status)
