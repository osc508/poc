"""judge.py DIR: compares what was heard with what should have been, checks the recording, and writes result.json."""
import json, pathlib, re, subprocess, sys
D = pathlib.Path(sys.argv[1]); s = D / "steps.json"; r = {"name": D.name, "missed": [], "steps": 0, "heard": 0}
if s.exists():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from steps import STEPS
    rows, plan = json.loads(s.read_text()), STEPS[D.name.rsplit('-', 1)[1]]
    for i, (k, *want) in enumerate(plan):  # a program that ended early leaves steps unheard
        x = {**(rows[i] if i < len(rows) else {'said': []}), 'key': k, 'want': want}
        said, j = list(x["said"]), i + 1
        while j < len(plan) and re.fullmatch(r"w\d+", plan[j][0]): said += rows[j]["said"] if j < len(rows) else []; j += 1  # waits belong to the step before
        t = " ".join(said).lower(); late = " ".join(rows[j]["said"]).lower() if j < len(rows) else ""
        for w in x["want"]:
            r["steps"] += 1
            hit = lambda t: any(re.search(r"(?<!\w)" + re.escape(o), t) for o in w.split("|"))
            if hit(t): r["heard"] += 1
            else: r["missed"].append([x["key"], w, said] + (["heard after the next key"] if hit(late) else []))
v = D / "video.mp4"
if v.exists():
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(v), "-vf", "fps=2,scale=160:-1,freezedetect=n=0.001:d=300", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    r["seconds"] = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)], capture_output=True, text=True).stdout or 0)
    m = re.search(r"max_volume: (\S+)", p); r["loudest_db"] = float(m[1]) if m else None
r["verdict"] = "no run" if not r["steps"] else "all heard" if not r["missed"] else "some missed" if r["heard"] else "nothing heard"
r["recording"] = "ok" if r.get("loudest_db") is not None and r["loudest_db"] > -40 else "NO SOUND" if v.exists() else "NONE"
(D / "result.json").write_text(json.dumps(r, ensure_ascii=False, indent=1)); print(json.dumps({k: r[k] for k in r if k != "missed"}), *[f"\n   missed {m}" for m in r["missed"]])
