"""tidy.py VIDEO...: ends a VoiceOver recording just before another window gets into the picture.

When the terminal closes, macOS brings the next app to the front, over the black backdrop, and it may show something
private. Beside VoiceOver's caption panel there's only backdrop, so anything bright there is another window."""
import os, pathlib, subprocess, sys
import numpy as np
def first(v):
    b = subprocess.run(["ffmpeg", "-v", "error", "-threads", "2", "-i", v, "-vf", "fps=30:start_time=0,crop=iw:ih*.06:0:0,scale=120:8,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(b, np.uint8).reshape(-1, 8, 120).astype(int); bad = np.where(f[:, 2:, np.r_[0:33, 100:120]].max((1, 2)) > 45)[0]
    return (bad[0] / 30 if len(bad) else None), len(f) / 30
for v in sys.argv[1:]:
    at, n = first(v)
    if at is None: continue
    if at < n / 2: print(v, f"another window already at {at:.1f} s, not cut"); continue
    t = str(pathlib.Path(v).with_suffix(".tidy.mp4"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", v, "-t", f"{at - .25:.3f}", "-c", "copy", "-movflags", "+faststart", t], check=True); left = first(t)[0]
    if left is not None: os.unlink(t); print(v, "still shows another window"); continue
    os.replace(t, v); print(f"{v} {n:.1f} -> {at - .25:.1f} s")
