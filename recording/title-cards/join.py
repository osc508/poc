"""Joins clips into one video, with a spoken title card before each and a chapter for each.
join.py LIST.json OUT.mp4 [--no-misses] [--cards-only]
--no-misses leaves out the clips with "passed": false, and --cards-only stops before the clips.
Every piece is encoded on its own into LIST.json.parts, JOBS (default 2) at a time, so a run that stops can be continued."""
import hashlib, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from card import draw
from voice import speak
FPS = 30
KEYS = ("os", "reader", "terminal", "program", "language", "framework")
VIDEO = f"scale=1280:720:force_original_aspect_ratio=decrease:flags=lanczos,pad=1280:720:-1:-1,setsar=1,fps={FPS}:start_time=0,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"

def seconds(f):
    """The length of the picture or the sound, whichever is longer, so that no speech is cut off."""
    streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=duration", "-of", "json", f]))["streams"]
    return max(float(s["duration"]) for s in streams if "duration" in s)

def encode(out, video, audio, length):
    """Writes a piece whose picture and sound are exactly equally long, so that nothing drifts over a long video."""
    frames = round(length * FPS)
    part = out.with_suffix(".tmp.mov")
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-y", "-v", "error", *video, *audio, "-map", "0:v", "-map", "1:a", "-vf", f"{VIDEO},tpad=stop=-1:stop_mode=clone",
        "-af", f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end_sample={frames * 48000 // FPS}", "-frames:v", str(frames),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high", "-level", "4.0", "-threads", "2", "-video_track_timescale", "15360", "-c:a", "pcm_s16le", part], check=True)
    part.rename(out)

def once(out, make):
    """Makes a file unless an earlier run already did, and returns (name, seconds)."""
    if not out.exists(): make()
    return out.name, seconds(out)

def name(*things):
    return hashlib.sha1(json.dumps(things).encode()).hexdigest()[:12]

def make_card(clip, parts):
    """The card only depends on its words, so a clip can be recorded again without making its card again."""
    words = [clip["date"], clip["spec"], *(clip.get(k, "") for k in KEYS)]
    out = parts / f"card-{name(words)}.mov"
    png, wav = out.with_suffix(".png"), out.with_suffix(".wav")
    def make():
        draw(png, *words)
        encode(out, ["-loop", "1", "-framerate", str(FPS), "-i", png], ["-i", wav], speak(wav, *words[2:]))
    return once(out, make)

def make_clip(clip, base, parts):
    file, cut = base / clip["file"], clip.get("cut")
    stat, limit = file.stat(), ["-t", str(cut)] if cut else []
    out = parts / f"clip-{name(clip['file'], cut, stat.st_size, stat.st_mtime_ns)}.mov"
    return once(out, lambda: encode(out, [*limit, "-i", file], [*limit, "-i", file], min(cut or 1e9, seconds(file))))

def join(source, out, misses=True, cards_only=False):
    clips = [c for c in json.loads(source.read_text()) if misses or c.get("passed") is not False]
    parts = Path(f"{source}.parts")
    parts.mkdir(exist_ok=True)
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "2"))) as pool:
        cards = list(pool.map(lambda c: make_card(c, parts), clips))
        if cards_only: return print(f"{len(cards)} cards: {parts}")
        made = list(zip(cards, pool.map(lambda c: make_clip(c, source.parent, parts), clips)))
    chapters, at = ";FFMETADATA1\n", 0
    for clip, two in zip(clips, made):
        end = at + sum(s for _, s in two)
        chapters += f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(at * 1000)}\nEND={round(end * 1000)}\ntitle={', '.join(clip[k] for k in KEYS[:4])}\n"
        at = end
    # Some files claim to be 0.1 s longer than they are, which would leave gaps, so the list gives the real lengths.
    (parts / "list.txt").write_text("".join(f"file '{n}'\nduration {s}\n" for two in made for n, s in two))
    (parts / "chapters.txt").write_text(chapters)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-i", parts / "list.txt", "-i", parts / "chapters.txt", "-map", "0:v", "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], check=True)
    print(f"{len(clips)} clips, {at:.1f} s: {out}")

if __name__ == "__main__": join(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), "--no-misses" not in sys.argv, "--cards-only" in sys.argv)
