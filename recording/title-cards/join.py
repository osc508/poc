"""Joins clips into one video, with a spoken title card before each and a chapter for each.
join.py LIST.json OUT.mp4
Every piece is encoded on its own into OUT.parts, JOBS (default 2) at a time, so a run that stops can be continued."""
import hashlib, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from card import draw
from voice import speak
FPS = 30
KEYS = ("os", "reader", "terminal", "program", "language", "framework")
VIDEO = f"scale=1280:720:force_original_aspect_ratio=decrease:flags=lanczos,pad=1280:720:-1:-1,setsar=1,fps={FPS},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"

def seconds(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=duration", "-of", "csv=p=0", f], text=True).strip().strip(","))

def encode(out, video, audio, length):
    """Writes a piece whose picture and sound are exactly equally long, so that nothing drifts over a long video."""
    frames = round(length * FPS)
    part = out.with_suffix(".tmp.mov")
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-y", "-v", "error", *video, *audio, "-map", "0:v", "-map", "1:a", "-vf", f"{VIDEO},tpad=stop=-1:stop_mode=clone",
        "-af", f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end_sample={frames * 48000 // FPS}", "-frames:v", str(frames),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high", "-level", "4.0", "-threads", "2", "-video_track_timescale", "15360", "-c:a", "pcm_s16le", part], check=True)
    part.rename(out)
    return frames / FPS

def piece(clip, base, parts):
    """Makes the card and the clip, and returns (file, seconds) for both."""
    card = [clip.get(k, "") for k in KEYS]
    file = base / clip["file"]
    stat = file.stat()
    key = hashlib.sha1(json.dumps([clip, stat.st_size, stat.st_mtime_ns]).encode()).hexdigest()[:12]
    png, wav, title, body, done = (parts / f"{key}.{e}" for e in ("png", "wav", "card.mov", "clip.mov", "json"))
    if done.exists(): return json.loads(done.read_text())
    draw(png, clip["date"], clip["spec"], *card)
    a = encode(title, ["-loop", "1", "-framerate", str(FPS), "-i", png], ["-i", wav], speak(wav, *card))
    cut = ["-t", str(clip["seconds"])] if "seconds" in clip else []
    b = encode(body, [*cut, "-i", file], [*cut, "-i", file], min(clip.get("seconds", 1e9), seconds(file)))
    done.write_text(json.dumps([[title.name, a], [body.name, b]]))
    return [[title.name, a], [body.name, b]]

def join(source, out):
    clips, parts = json.loads(source.read_text()), Path(f"{out}.parts")
    parts.mkdir(exist_ok=True)
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "2"))) as pool:
        made = list(pool.map(lambda c: piece(c, source.parent, parts), clips))
    chapters, at = ";FFMETADATA1\n", 0
    for clip, two in zip(clips, made):
        end = at + sum(s for _, s in two)
        chapters += f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(at * 1000)}\nEND={round(end * 1000)}\ntitle={', '.join(clip[k] for k in KEYS[:4])}\n"
        at = end
    (parts / "list.txt").write_text("".join(f"file '{n}'\n" for two in made for n, _ in two))
    (parts / "chapters.txt").write_text(chapters)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", parts / "list.txt", "-i", parts / "chapters.txt", "-map", "0:v", "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], check=True)
    print(f"{len(clips)} clips, {at:.1f} s: {out}")

if __name__ == "__main__": join(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
