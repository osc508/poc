#!/usr/bin/env python3
"""Keeps the latest demo of every combination in one place, always laid out the same way:

    RECORDINGS/latest/SYSTEM-READER-TERMINAL-PROGRAM/demo.mp4   the latest demo, with its title card
                                                    /record.sh  films it again and replaces demo.mp4
                                                    /info.json  what's on the card, what was heard, which commits

demos.py list [WORD...]              the latest demos whose names have every word, with their dates
demos.py record NAME... [--accept]   films, checks, trims, and makes the title card and demo.mp4
demos.py publish [NAME...]           makes demo.mp4 from the takes that are there already (all of them without a name)
demos.py check                       looks for demos that are missing, out of date or broken

A take in which something expected wasn't heard doesn't replace the latest demo, unless --accept is given.
No take is deleted: the ones that are replaced or refused go to matrix/raw.
RECORDINGS is ~/osc508/recordings if not set, and the tools that film are in its matrix/tools (see tests/README.md)."""
import datetime, fcntl, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "title-cards"))
import join
REC = Path(os.environ.get("RECORDINGS", Path.home() / "osc508/recordings")).resolve()
M, LATEST = REC / "matrix", REC / "latest"; TOOLS, RAW, LIST = M / "tools", M / "raw", M / "clips.json"
REPOS = Path.home() / "osc508"
NEW = {"ghostwin": "GhostWin"}  # terminals without a clip to take the name from
READERS = {"macos": ["voiceover"], "linux": ["orca"], "windows": ["nvda", "jaws", "narrator"]}

VENV = HERE / ".venv"
def numpy():
    """A Python that has numpy, which two of the tools need. The first run sets it up."""
    if not (VENV / "bin/python").exists(): subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    if subprocess.run([VENV / "bin/python", "-c", "import numpy"], capture_output=True).returncode: subprocess.run([VENV / "bin/pip", "install", "-q", "--disable-pip-version-check", "numpy"], check=True)
    return VENV / "bin/python"

def split(name):
    m = re.fullmatch(r"([a-z]+)-([a-z]+)-(.+)-([a-z]+)", name)
    if not m or m[2] not in READERS.get(m[1], []): sys.exit(f"{name}: names look like linux-orca-gnome-terminal-fzf")
    return m.groups()

def load(): return json.loads(LIST.read_text())
def key(clip): return Path(clip["original"]).parent.name
def write(path, text):
    """Replaces a file in one go, so that nobody ever sees half of it."""
    new = path.with_name("." + path.name + ".new"); new.write_text(text); new.replace(path)

def git(folder, *a):
    r = subprocess.run(["git", "-C", str(folder), *a], capture_output=True, text=True); return r.stdout.strip() if r.returncode == 0 else ""

def commits(name):
    """The commits of the copies that were filmed. Windows runs programs built elsewhere, so nothing is claimed about those."""
    system, _, terminal, program = split(name); repo = {"wiki": "wiki-cli"}.get(program, program) + "-osc508"; out = {}
    if system == "macos":
        builds = json.loads((TOOLS / "builds.json").read_text()) if (TOOLS / "builds.json").exists() else {}
        pinned = M / "pinned" / repo.removesuffix("-osc508")
        folder = REPOS / builds[program].split("/")[0] if program in builds else pinned if pinned.exists() else REPOS / repo
        if git(folder, "rev-parse", "--show-toplevel") == str(folder.resolve()): out["program_commit"] = git(folder, "log", "-1", "--format=%h")
        if terminal in builds: out["terminal_commit"] = git(REPOS / builds[terminal].split("/")[0], "log", "-1", "--format=%h")
    elif terminal == "ghostwin": out["terminal_commit"] = git(REPOS / "ghostwin-osc508", "log", "-1", "--format=%h")
    elif system == "linux":
        r = subprocess.run(["limactl", "shell", "--workdir", "/tmp", "osc508", "bash", "-c", f"git -C ~/matrix/src/{repo} log -1 --format=%h"], capture_output=True, text=True)
        if r.returncode == 0: out["program_commit"] = r.stdout.strip()
    return {k: v for k, v in out.items() if v}

def describe(name, clips):
    """The list's entry for a new take. The names for the card come from the clips that are there already."""
    system, reader, terminal, program = split(name)
    def same(i, *fields):
        for c in clips:
            if split(key(c))[i] == (system, reader, terminal, program)[i]: return {f: c[f] for f in fields if f in c}
        if i == 2 and terminal in NEW: return {"terminal": NEW[terminal]}
        sys.exit(f"{name}: no clip has this one's {fields[0]} yet, so add an entry to {LIST} by hand")
    r = json.loads((M / "results" / name / "result.json").read_text()); video = M / "results" / name / "video.mp4"; judged = reader != "narrator"
    return {"file": f"trimmed/{name}.mp4", "original": f"results/{name}/video.mp4", "date": datetime.date.fromtimestamp(video.stat().st_mtime).isoformat(),
        "spec": git(REPOS / "spec", "describe", "--tags", "--abbrev=0").removeprefix("v"), **same(0, "os"), **same(1, "reader"), **same(2, "terminal"), **same(3, "program", "language", "framework"),
        **commits(name), "result": r["verdict"] if judged else "recorded, not judged", "passed": (r["verdict"] == "all heard" and r["recording"] == "ok") if judged else None,
        "recording": r["recording"], "seconds": round(join.seconds(M / "trimmed" / f"{name}.mp4"), 1), "missed": r["missed"] if judged else []}

def publish(clip):
    name = key(clip); home = LATEST / name; home.mkdir(parents=True, exist_ok=True); parts = Path(f"{LIST}.parts"); parts.mkdir(exist_ok=True)
    two = [join.make_card(clip, parts), join.make_clip(clip, M, parts)]; listed, new = home / ".list.txt", home / ".new.mp4"
    listed.write_text("".join(f"file '{parts / n}'\nduration {s}\n" for n, s in two))
    title = ", ".join(clip[k] for k in join.KEYS[:4])
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listed, "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-metadata", f"title={title}", "-metadata", f"date={clip['date']}", "-movflags", "+faststart", new], check=True)
    listed.unlink()
    if abs(join.seconds(new) - sum(s for _, s in two)) > .2: sys.exit(f"{name}: the video came out with the wrong length, so the latest demo stays as it was ({new})")
    new.replace(home / "demo.mp4")
    write(home / "info.json", json.dumps({**clip, "file": str(M / clip["file"]), "original": str(M / clip["original"]), "card_seconds": two[0][1]}, ensure_ascii=False, indent=1) + "\n")
    script = home / "record.sh"
    write(script, f"""#!/bin/sh
# {title}: films this demo again, checks what was said, and replaces demo.mp4, with a new title card.
# --accept takes it even if something expected wasn't heard. {WARN[split(name)[0]]}
exec python3 "${{POC:-$HOME/osc508/poc}}/recording/demos.py" record {name} "$@"
"""); script.chmod(0o755)
    print(f"{home / 'demo.mp4'}  ({clip['date']}, spec {clip['spec']}, {clip['result']})", flush=True)

WARN = {"macos": "It takes over the Mac's screen and keyboard while it runs.", "linux": "Nothing shows or sounds on the Mac, but the Lima VM has to be idle.",
    "windows": "Nothing shows or sounds on the Mac, but the Windows VM has to be running, with this screen reader on, and nothing else busy."}

def record(name, accept):
    python = numpy()  # before filming, in case it can't be set up
    system, reader, terminal, program = split(name); take, trimmed = M / "results" / name, M / "trimmed" / f"{name}.mp4"
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S"); old = RAW / f"{name}-until-{stamp}"; refused = RAW / f"{name}-refused-{stamp}"
    RAW.mkdir(exist_ok=True); (M / "logs").mkdir(exist_ok=True); had = take.exists()
    if had: take.rename(old)  # an old video must never pass for a new one
    if trimmed.exists(): trimmed.rename(old / "trimmed.mp4") if had else trimmed.unlink()
    done = False
    try:
        print(f"== {name}", flush=True)
        if system == "windows":  # Windows has its own copies of the scripts
            up = [TOOLS / f for f in ("launch.py", "steps.py", "windrive.py", "fake_model.py") if (TOOLS / f).exists()] + [HERE / "look/look.py", *(HERE / "look/fonts").glob("*.ttf")]
            subprocess.run([REPOS / "windows-vm/tools/up", *up, "henry@127.0.0.1:osc508/matrix/"], check=True)
        subprocess.run({"macos": ["./mac.sh", f"{terminal} {program}"], "linux": ["./linux.sh", terminal, program], "windows": [sys.executable, "win.py", reader, program, terminal]}[system], cwd=TOOLS)
        if not (take / "video.mp4").exists() or not (take / "result.json").exists(): return print(f"{name}: nothing was filmed, so the latest demo stays as it was")
        if system == "macos":  # another window may show something private
            said = subprocess.run([python, "tidy.py", take / "video.mp4"], cwd=TOOLS, capture_output=True, text=True, check=True).stdout; print(said, end="")
            if "another window" in said: return print(f"{name}: another window is in the picture, so the latest demo stays as it was")
        r = json.loads((take / "result.json").read_text())
        if r["recording"] != "ok": return print(f"{name}: the recording has a problem ({r['recording']}), so the latest demo stays as it was")
        if reader != "narrator" and r["verdict"] != "all heard" and not accept: return print(f"{name}: {r['verdict']} ({r['heard']} of {r['steps']}), so the latest demo stays as it was. --accept takes it anyway")
        subprocess.run([python, "idle_time.py", take], cwd=TOOLS, check=True); subprocess.run([sys.executable, "trim.py", name], cwd=TOOLS, check=True)
        clips = load(); new = describe(name, clips); at = next((i for i, c in enumerate(clips) if key(c) == name), None)
        publish(new)
        if at is None: clips.append(new)
        else: clips[at] = new
        write(LIST, json.dumps(clips, ensure_ascii=False, indent=1)); done = True
        if (M / "clips-to-watch").is_dir(): shutil.copy2(trimmed, M / "clips-to-watch" / trimmed.name)
    finally:
        if not done:
            if take.exists(): take.rename(refused); print(f"The new take is in {refused}")
            trimmed.unlink(missing_ok=True)
            if had:
                old.rename(take)
                if (take / "trimmed.mp4").exists(): (take / "trimmed.mp4").rename(trimmed)
    return done

def check():
    clips = {key(c): c for c in load()}
    def problems(name):
        home, c = LATEST / name, clips.get(name); wrong = []
        if not c: wrong.append("not in clips.json")
        elif not (M / c["file"]).exists(): wrong.append("it's being filmed right now, or its take is missing")
        elif not all((home / f).exists() for f in ("demo.mp4", "record.sh", "info.json")): wrong.append("something is missing")
        else:
            info = json.loads((home / "info.json").read_text())
            if any(info.get(k) != c.get(k) for k in ("date", "spec", *join.KEYS)): wrong.append("the title card is out of date")
            if (home / "demo.mp4").stat().st_mtime < (M / c["file"]).stat().st_mtime: wrong.append("there's a newer take")
            if abs(join.seconds(home / "demo.mp4") - info["card_seconds"] - join.seconds(M / c["file"])) > .3: wrong.append("wrong length")
            if subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", home / "demo.mp4", "-f", "null", "-"], capture_output=True).returncode: wrong.append("doesn't play")
        return wrong
    names = sorted({*clips, *(d.name for d in LATEST.iterdir() if d.is_dir())})
    with ThreadPoolExecutor(3) as pool: bad = [(n, w) for n, w in zip(names, pool.map(problems, names)) if w]
    for name, wrong in bad: print(f"{name}: {', '.join(wrong)}")
    print(f"{len(names)} demos, {len(bad)} with a problem"); return not bad

def main():
    args = [a for a in sys.argv[2:] if a != "--accept"]; what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "list":
        for c in sorted(load(), key=key):
            if all(a.lower() in key(c) for a in args): print(f"{c['date']}  spec {c['spec']}  {c['result']:<21} {LATEST / key(c) / 'demo.mp4'}")
    elif what == "check": sys.exit(not check())
    elif what in ("record", "publish"):
        with open(M / ".demos.lock", "w") as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: sys.exit("Another demo is being made, and two at a time spoil each other's sound")
            if what == "record":
                if not args: sys.exit("Which one? See demos.py list")
                for n in args: split(n)
                sys.exit(not all([record(n, "--accept" in sys.argv) for n in args]))
            clips = {key(c): c for c in load()}
            for n in args or clips: publish(clips[n]) if n in clips else sys.exit(f"{n}: there's no take of it yet")
    else: sys.exit(__doc__)

if __name__ == "__main__": main()
