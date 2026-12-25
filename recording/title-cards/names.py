"""Makes names.mp4: the voice reads a numbered list of the names it might get wrong, with the list on screen."""
import html, subprocess, tempfile
from card import shoot
from voice import SAY, VOICE, seconds
TRY = ["linnucks", "linnix", "lynn ux"]
NAMES = ["GNOME Terminal", "Konsole", "iTerm2", "kitty", "NVDA", "JAWS", "lazygit", "atuin", "zellij", "molerat", "opencode", "nanocoder", "gocui", "Ratatui", "OpenTUI", "Textual", "ncurses"]
items = [("Linux", t) for t in TRY] + [(n, SAY.get(n, n)) for n in NAMES]
text = " ".join(f"{i}. {s}. [[slnc 500]]" for i, (_, s) in enumerate(items, 1))
page = "<!doctype html><meta charset=utf-8><style>body{margin:0;padding:50px 80px;box-sizing:border-box;width:1280px;height:720px;background:#1a1a1a;color:#eee;font:600 36px/62px system-ui}ol{columns:2;margin:0;padding-left:50px}li::marker{color:#b3b3b3}</style><ol>" + "".join(f"<li>{html.escape(n)}" for n, _ in items) + "</ol>"
with tempfile.TemporaryDirectory() as d:
    subprocess.run(["say", "-v", VOICE, "-o", f"{d}/n.aiff", text], check=True)
    shoot(page, f"{d}/n.png")
    subprocess.run(["nice", "-n", "19", "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "5", "-t", str(seconds(f"{d}/n.aiff") + .5), "-i", f"{d}/n.png", "-i", f"{d}/n.aiff", "-af", "loudnorm=I=-16:TP=-2", "-ar", "48000", "-ac", "2", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-threads", "2", "-movflags", "+faststart", "names.mp4"], check=True)
