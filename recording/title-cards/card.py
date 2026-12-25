"""Draws one title card as a 1280x720 PNG with headless Chrome. No window opens.
card.py OUT.png DATE SPEC OS READER TERMINAL PROGRAM LANGUAGE [FRAMEWORK]
CHROME is the path of the browser, and SCALE multiplies the size in pixels (default 1)."""
import html, os, subprocess, sys, tempfile, time
from pathlib import Path
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
LOGO = Path(__file__).resolve().parent / "logo.svg"
NAMES = ["Operating system", "Screen reader", "Terminal", "Program", "Language", "Framework"]
CSS = """*{box-sizing:border-box;margin:0}
body{width:1280px;height:720px;background:#1a1a1a;color:#eee;font:40px/1.2 system-ui,sans-serif;display:grid;grid-template-columns:360px 1fr;column-gap:72px;align-items:center;padding:0 80px}
svg{width:200px;display:block;margin-bottom:28px}
b{display:block;white-space:nowrap;font-size:72px;font-weight:600;line-height:1.1}
.b p{color:#b3b3b3;font-size:34px;margin-top:10px}
dl{display:grid;grid-template-columns:auto 1fr;gap:22px 36px;align-items:baseline}
dt{color:#b3b3b3;font-size:30px}
dd{font-weight:600;font-size:44px;text-wrap:balance}"""

def shoot(page, out, scale="1"):
    """Saves a picture of an HTML page."""
    for tries_left in (2, 1, 0):  # Chrome sometimes fails on a busy computer.
        try: return shoot_once(page, out, scale)
        except subprocess.SubprocessError:
            if not tries_left: raise
            time.sleep(3)

def shoot_once(page, out, scale):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / "page.html").write_text(page)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", f"--user-data-dir={d}/profile", "--window-size=1280,720",
            f"--force-device-scale-factor={scale}", f"--screenshot={Path(out).resolve()}", f"file://{d}/page.html"], check=True, stderr=subprocess.DEVNULL, timeout=60)

def draw(out, date, spec, *card):
    rows = "".join(f"<dt>{n}</dt><dd>{html.escape(v)}</dd>" for n, v in zip(NAMES, card) if v)
    shoot(f"<!doctype html><meta charset=utf-8><style>{CSS}</style><div class=b>{LOGO.read_text()}<b>OSC 508</b><p>spec {html.escape(spec)}</p><p>{html.escape(date)}</p></div><dl>{rows}</dl>",
        out, os.environ.get("SCALE", "1"))

if __name__ == "__main__": draw(*sys.argv[1:])
