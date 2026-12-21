#!/usr/bin/env python3
"""crossterm (~/osc508/crossterm-osc508, branch osc508): the terminal's messages reach the program.

Build: cargo build --example event-read-sequences --features unknown-sequences

Runs crossterm's event-read-sequences example and sends it what an OSC 508 terminal sends a
program, mixed in with keys, sometimes in the same write. Stock crossterm 0.29 swallows every key
after the first `CSI ? 508`, and master drops the messages (or turns `CSI >` and OSC into keys);
the patched one passes each on whole as `Event::Sequence` and keeps every key."""
import re

from common import Run, Terminal, repo

r = Run("crossterm")
example = r.need(repo("crossterm") / "target" / "debug" / "examples" / "event-read-sequences",
                 "Run `cargo build --example event-read-sequences --features unknown-sequences`.")

ESC = "\x1b"
# What arrives, in order, and how the example prints each.
inputs = [
    ("a", "Char('a')"),
    (f"{ESC}[?2508;2$y", "CSI: \"ESC [?2508;2$y\""),                   # DECRPM
    (f"{ESC}[?508;1;1;4;1024;10000;7y", "CSI: \"ESC [?508;1;1;4;1024;10000;7y\""),  # capabilities
    (f"{ESC}[?508;2y", "CSI: \"ESC [?508;2y\""),                       # demand
    ("b", "Char('b')"),
    (f"{ESC}[?508;4;0;6;1y", "CSI: \"ESC [?508;4;0;6;1y\""),           # click node 6
    (f"{ESC}]508;t=action:node=2:do=set_value;eyJ2YWx1ZSI6ImNhcmdvIHQifQ{ESC}\\",
     "OSC: \"ESC ]508;t=action:node=2:do=set_value;eyJ2YWx1ZSI6ImNhcmdvIHQifQESC \\\\\""),
    (f"{ESC}[>1;10;0c", "CSI: \"ESC [>1;10;0c\""),                     # DA2, which used to become keys
    (f"{ESC}P>|fake 1.0{ESC}\\", "DCS: \"ESC P>|fake 1.0ESC \\\\\""),   # XTVERSION
    (f"{ESC}[?508;3y", "CSI: \"ESC [?508;3y\""),                       # idle
    ("c", "Char('c')"),
]

with Terminal([example], support=False) as t:
    t.wait(lambda: "Esc quits" in t.screen_text(), "the example to start")
    t.text.clear()
    # One write per input, then all of them in a single write, as one read would see them.
    for data, _ in inputs:
        t.write(data.encode())
        t.settle(0.2)
    t.write("".join(data for data, _ in inputs).encode())
    t.settle(0.5)
    out = t.screen_text(20000)
    lines = [line for line in out.splitlines() if line.strip()]
    expected = [shown for _, shown in inputs] * 2
    got = []
    for line in lines:
        for shown in expected[len(got):len(got) + 1]:
            if shown in line:
                got.append(shown)
    r.check(got == expected, f"all {len(expected)} messages and keys arrive in order, none as keys")
    keys = [m for m in re.findall(r"Char\('(.)'\)", out)]
    r.check(keys == list("abc") * 2, f"exactly the typed keys arrive (got {''.join(keys)!r})")
    if got != expected:
        print("       output was:\n" + "\n".join("         " + line for line in lines))
    t.keys("<esc>")
    t.close()

r.finish()
