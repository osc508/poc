"""Estimates every card's time from 19 short readings (each terminal with one program, each program with one terminal),
two at a time, then times the longest and the shortest card for real. Keeps no sound."""
from concurrent.futures import ThreadPoolExecutor
from voice import speak, line
import voice
P = [("fzf","Go"),("lazygit","Go","gocui"),("atuin","Rust","Ratatui"),("zellij","Rust"),("molerat","Rust","Ratatui"),("opencode","TypeScript","OpenTUI"),("wiki-cli","TypeScript","Ink"),("nanocoder","TypeScript","Ink"),("posting","Python","Textual"),("dialog","C","ncurses")]
T = [("Linux","Orca",t) for t in ("Ghostty","GNOME Terminal","Konsole")] + [("macOS","VoiceOver",t) for t in ("Ghostty","kitty","iTerm2","Box")] + [("Windows",r,"Windows Terminal") for r in ("NVDA","JAWS","Narrator")]
voice.LEAST = 0
with ThreadPoolExecutor(2) as pool:
    a = list(pool.map(lambda c: speak(None, *c), [(*t, *P[0]) for t in T] + [(*T[0], *p) for p in P[1:]]))
ts, ps = dict(zip(T, a)), dict(zip(P, [a[0]] + a[len(T):]))
r = sorted(((ts[t] + ps[p] - a[0], t, p) for t in T for p in P), reverse=True)
print(len(r), "cards, average", round(sum(x[0] for x in r) / len(r), 1), "s; over 4 s:", sum(x[0] > 4 for x in r))
for x, t, p in (r[0], r[1], r[-1]): print(f"estimated {x:.1f}, real {speak(None, *t, *p)}: {line(*t, *p)}")
