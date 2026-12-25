"""report.py: writes clips.json (one entry for each clip) and RESULTS.md from what's in results/."""
import datetime, json, pathlib, subprocess
T = pathlib.Path(__file__).resolve().parent; R = T.parents[2]; B = T / "results"
SPEC = "0.3.18"; from steps import STEPS
PROG = {"fzf": ("fzf", "Go", None, "fzf-osc508"), "atuin": ("Atuin", "Rust", "Ratatui", "atuin-osc508"), "lazygit": ("lazygit", "Go", "gocui", "lazygit-osc508"), "opencode": ("opencode", "TypeScript", "OpenTUI", "opencode-osc508"),
 "nanocoder": ("nanocoder", "TypeScript", "Ink", "nanocoder-osc508"), "wiki": ("wiki-cli", "TypeScript", "Ink", "wiki-cli-osc508"), "posting": ("Posting", "Python", "Textual", "posting-osc508"),
 "molerat": ("molerat's pantry example", "Rust", "Ratatui", "molerat-osc508"), "dialog": ("dialog", "C", "ncurses", "dialog-osc508"), "zellij": ("zellij, with fzf in a pane", "Rust", None, "zellij-osc508")}
OS = {"macos": "macOS", "linux": "Linux", "windows": "Windows"}; SR = {"voiceover": "VoiceOver", "orca": "Orca", "nvda": "NVDA", "jaws": "JAWS", "narrator": "Narrator"}
TERM = {"ghostty": "Ghostty", "kitty": "kitty", "iterm2": "iTerm2", "box": "Box", "gnome-terminal": "GNOME Terminal", "konsole": "Konsole", "terminal": "Windows Terminal"}
commit = lambda r: subprocess.run(["git", "-C", R / r, "log", "-1", "--format=%h"], capture_output=True, text=True).stdout.strip()
clips = []; lanes = {}
for d in sorted(B.iterdir()):
    try: r = json.loads((d / "result.json").read_text())
    except Exception: continue
    o, s, rest = d.name.split("-", 2); t, p = rest.rsplit("-", 1); n, lang, fw, repo = PROG[p]; r = {**r, "missed": [], "verdict": "recorded"} if s == "narrator" else r  # it writes no log, so somebody has to listen
    v = d / "video.mp4"; lanes.setdefault((OS[o], SR[s], TERM[t]), {})[p] = r
    cut = T / "trimmed" / f"{d.name}.mp4"; use = cut if cut.exists() else v  # trim.py made it
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cut], capture_output=True, text=True).stdout) if use is cut else r.get("seconds")
    clips.append({"file": str(use.relative_to(T)) if use.exists() else None, "original": str(v.relative_to(T)) if v.exists() else None, "date": datetime.date.fromtimestamp((v if v.exists() else d).stat().st_mtime).isoformat(), "spec": SPEC, "os": OS[o], "reader": SR[s], "terminal": TERM[t],
      "program": n, "language": lang, **({"framework": fw} if fw else {}), "program_commit": commit(repo), "result": r["verdict"] if s != "narrator" else "recorded, not judged", "passed": None if s == "narrator" else r["verdict"] == "all heard" and r["recording"] == "ok", "recording": r["recording"], "seconds": seconds, "missed": r["missed"]})
(T / "clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=1))
sym = lambda r: "–" if not r else {"all heard": "yes", "some missed": f"{r['heard']}/{r['steps']}", "nothing heard": "silent", "no run": "no run", "recorded": "recorded"}[r["verdict"]] + ("" if r["recording"] == "ok" else " (no video)" if r["recording"] == "NONE" else " (no sound)")
P = list(STEPS); m = ["# Every proof of concept with every screen reader", "", f"{len(clips)} recorded tests. \"yes\" means that everything expected was said.", "", "| System | Screen reader | Terminal | " + " | ".join(P) + " |", "|" + " --- |" * (3 + len(P))]
for (o, s, t), x in lanes.items(): m.append(f"| {o} | {s} | {t} | " + " | ".join(sym(x.get(p)) for p in P) + " |")
m += ["", "## What was missed", ""] + [f"- **{c['os']}, {c['reader']}, {c['terminal']}, {c['program']}**: " + "; ".join(f"after `{k}`, expected \"{w}\", heard {' / '.join(h)[:220] or 'nothing'}" for k, w, h, *_ in c["missed"]) for c in clips if c["missed"]]
notes = T / "NOTES.md"; (T / "RESULTS.md").write_text("\n".join(m) + "\n" + (notes.read_text() if notes.exists() else "")); print("\n".join(m)[:6000])
