"""trim.py [NAME...]: shortens the stretches that idle_time.py found, and writes trimmed/NAME.mp4. The recordings stay as they are.

A stretch becomes 1.2 seconds, 0.4 before the first word, 0.8 at the end, and 2.5 after a key that should have said something
and didn't, because that silence is the result. Speech, anything new on the screen and what's around them are never cut,
except a phrase after the last key that the recording cuts off anyway."""
import json, os, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
B = pathlib.Path(__file__).resolve().parent; O = B / "trimmed"; O.mkdir(exist_ok=True)
def plan(d):
    j = json.loads((d / "idle.json").read_text()); r = json.loads((d / "result.json").read_text()); n = j["n"]
    t = int(j["keys"][-1][1] * 10); l = j["loud"]
    if n - 1 - l.rfind("1") < 2:  # it stops in the middle of a word, so stop at the last pause after the last key instead
        g = [m for m in re.finditer("00+", l) if t + 5 <= m.start() <= t + 60]
        if g: n = min(n, g[-1].start() + min(8, len(g[-1][0]))); j["loud"], j["new"] = l[:n], j["new"][:n]
    s = "".join("#" if "1" in p else "." for p in zip(j["loud"], j["new"])); missed = [k for k, *_ in r["missed"]] if "narrator" not in d.name else []
    quiet = [t * 10 for k, t in j["keys"] if k in missed and k != "start"]; keep = []; at = 0; first = j["loud"].find("1")
    for m in re.finditer(r"\.+", s):
        a, b = m.span()
        if b == n: left, right = 8, 0
        elif any(q - 5 <= b and q + 25 >= a for q in quiet): left, right = 15, 10
        elif a < first: left, right = (0, 3) if a < 5 else (2, 2)
        else: left, right = 5, 7
        if b - a > left + right + 1: keep.append((at, a + left)); at = b - right
    if at < n: keep.append((at, n))
    return [(a / 10, b / 10) for a, b in keep if b > a], n / 10
def cut(d):
    parts, length = plan(d); k = len(parts); o = O / f"{d.name}.mp4"; fps = 60 if d.name.startswith("macos") else 30
    f = f"[0:v]fps={fps},tpad=stop=-1:stop_mode=clone,trim=0:{length},split={k}" + "".join(f"[a{i}]" for i in range(k)) + f";[0:a]aresample=48000,apad=whole_dur={length},asplit={k}" + "".join(f"[b{i}]" for i in range(k))
    f += "".join(f";[a{i}]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];[b{i}]atrim={a}:{b},asetpts=PTS-STARTPTS[s{i}]" for i, (a, b) in enumerate(parts))
    f += ";" + "".join(f"[v{i}][s{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=1[v][s]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", d / "video.mp4", "-filter_complex", f, "-map", "[v]", "-map", "[s]", "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", o], check=True)
    return d.name, length, sum(b - a for a, b in parts), k
if __name__ == "__main__":
    ds = [d for d in sorted((B / "results").iterdir()) if (d / "idle.json").exists() and (len(sys.argv) < 2 or d.name in sys.argv[1:])]
    with ThreadPoolExecutor(3) as x: rows = list(x.map(cut, ds))
    for r in rows: print("%-46s %6.1f -> %5.1f  in %d parts" % r)
    print(f"{len(rows)} clips, {sum(r[1] for r in rows) / 60:.1f} -> {sum(r[2] for r in rows) / 60:.1f} minutes")
