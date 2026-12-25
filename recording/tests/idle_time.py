"""idle_time.py DIR...: finds the stretches of each video.mp4 where nothing is said, nothing new is on the screen and no key
is pressed, and writes them to idle.json. Needs numpy. A blinking cursor or a spinner isn't new: its pictures were there before."""
import json, pathlib, subprocess, sys
import numpy as np
FPS, RATE = 10, 8000
for d in map(pathlib.Path, sys.argv[1:]):
    v = d if d.is_file() else d / "video.mp4"; w, h = map(int, subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", v], capture_output=True, text=True).stdout.strip().split(",")[:2])
    W = w // 2; H = h // 2; crop = f"crop={w}:{h - 50}:0:0," if d.name.startswith("windows") else ""  # the taskbar has a clock
    if crop: H = (h - 50) // 2
    f = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", v, "-vf", f"fps={FPS},{crop}scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout, np.uint8).reshape(-1, H, W).astype(np.int16)
    a = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", v, "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True).stdout, np.int16).astype(float)
    step = RATE // FPS; n = max(len(f), -(-len(a) // step)); loud = np.zeros(n, bool); db = []
    for i in range(n):
        c = a[i * step:(i + 1) * step]; x = 20 * np.log10(max(1, np.abs(c).max() if len(c) else 0) / 32768); db.append(x); loud[i] = x > -48
    new = np.zeros(n, bool); new[0] = True
    for i in range(1, len(f)):  # the sound can go on after the last picture
        old = f[max(0, i - 25):i]
        diff = np.abs(old - f[i]) > 40; count = diff.sum((1, 2)); k = count.argmin()
        if count[k] > 6:  # more than one character cell has to change, as cursors also fade
            y, x = np.nonzero(diff[k]); new[i] = np.ptp(x) > 7 or np.ptp(y) > 16
    keys = [(r["key"], r["at"]) for r in json.loads((d / "steps.json").read_text())] if d.is_dir() else []
    (d / "idle.json" if d.is_dir() else d.with_suffix(".json")).write_text(json.dumps({"fps": FPS, "n": n, "loud": "".join("01"[int(x)] for x in loud), "new": "".join("01"[int(x)] for x in new), "keys": keys, "floor": float(np.percentile(db, 10))}))
