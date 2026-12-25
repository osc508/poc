"""Reads a title card out into a file, silently, and prints how many seconds the card should stay up.
voice.py OUT.wav OS READER TERMINAL PROGRAM LANGUAGE [FRAMEWORK]
The voice is Moira (Irish English). The Eloquence voices (Eddy, Flo, Reed...) sound like JAWS, so don't use those."""
import subprocess, sys, tempfile
from pathlib import Path
VOICE, LEAD, TAIL, LEAST, LUFS = "Moira", 0.4, 0.6, 4.0, -16
SAY = {"Linux": "linnucks", "macOS": "mac O S", "Ghostty": "ghosty", "iTerm2": "eye term 2", "GNOME Terminal": "guh-nome terminal", "Konsole": "console", "NVDA": "N V D A", "JAWS": "jaws",
    "fzf": "F Z F", "lazygit": "lazy git", "atuin": "ah-too-in", "zellij": "zelledge", "opencode": "open code", "wiki-cli": "wiki C L I", "nanocoder": "nano coder",
    "gocui": "go C U I", "OpenTUI": "open T U I", "Ratatui": "rata-too-ee", "ncurses": "N curses"}
def line(system, reader, terminal, program, language, framework=""):
    s = [SAY.get(x, x) for x in (system, reader, terminal, program)]
    return ", ".join(s) + f", written in {language}" + (f" with {SAY.get(framework, framework)}" if framework else "") + "."
def seconds(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))
def speak(out, *card):
    with tempfile.TemporaryDirectory() as d:
        raw = f"{d}/a.aiff"
        subprocess.run(["say", "-v", VOICE, "-o", raw, line(*card)], check=True)
        if out:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", f"loudnorm=I={LUFS}:TP=-2,adelay={int(LEAD*1000)}:all=1", "-ar", "48000", "-ac", "2", out], check=True)
        return max(LEAST, round(LEAD + seconds(raw) + TAIL, 1))
if __name__ == "__main__": print(speak(*sys.argv[1:]))
