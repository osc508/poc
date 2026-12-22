# OSC 508 proofs of concept

Shared tools and records for the [OSC 508](https://github.com/osc508/spec)
proofs of concept: one fake terminal to test programs with, one demo program
to test terminals with, end-to-end scripts for each proof of concept, and the
Claude Code sessions in which the proofs of concept were built.

Each proof of concept lives on an `osc508` branch of its own fork. Before this
repository, each one also carried its own test scripts. Those are replaced by
what's here.

## Layout

| Folder | What's in it |
| --- | --- |
| [`harness/`](harness) | `osc508term.py`, a fake terminal that runs a program in a pty and checks what it sends against the spec. `atspi_tree.py` and `linux-session.sh`, which read what a Linux terminal shows screen readers. |
| [`demo/`](demo) | `list.py`, a tiny OSC 508 program for trying terminals and multiplexers. |
| [`e2e/`](e2e) | One script per proof of concept, with saved trees and spec problems in `e2e/snapshots/`. |
| [`windows/`](windows) | `conpty.py`, which measures what Windows' ConPTY does to OSC 508 messages. |
| [`transcripts/`](transcripts) | The Claude Code sessions behind each proof of concept, as redacted Markdown. |

Everything is Python 3 with the standard library only, on macOS and Linux,
except the Linux terminal checks, which need PyGObject and AT-SPI.

## The fake terminal

`harness/osc508term.py` plays the terminal side of the in-band transport. It
answers the support query, sends capabilities and `demand` when the program
enables, reassembles chunks, applies full and incremental updates, sends
numeric and text actions, and answers the other queries programs make at
start-up (DA1, DA2, cursor position, colours, window size). Every rule it
can check is checked, so a run doubles as a conformance report: sequence and
message sizes, chunk order and ids, the `f` flag, sequence numbers, tree
shape, roles, actions, labels, bounds, protected values and draining at exit.

Have a look at any program's tree:

```bash
python3 harness/osc508term.py -- sh -c 'seq 30 | fzf'
```

Type keys and send actions, then see what changed:

```bash
python3 harness/osc508term.py --keys '<down><down>' --act 'option:beta:click' --act 'searchbox::set_value=ta' --quit q -- python3 demo/list.py
```

`--isolate` runs the program with a temporary HOME and XDG folders,
`--no-support` acts as a terminal without OSC 508, `--json` prints everything,
and `--trace` logs each message as it happens. In Python:

```python
from osc508term import Terminal

with Terminal(["fzf"], isolate=True) as t:
    t.wait_for_tree()
    t.keys("<up>")
    t.settle()
    t.act(t.find("option", "3"), "focus")
    print(t.render())
    print(t.problems())
```

The harness's own tests: `python3 harness/test_osc508term.py`.

## The demo program

`demo/list.py` is a filterable list with click, focus and `set_value`, which
announces the item you pick. `--inline` draws it below the prompt with a
region, `--big` makes updates large enough to be chunked, and `--full-only`
sends only full updates. Run it inside Box, Ghostty, kitty or zellij to see
their OSC 508 support at work. It started as `osc508-e2e/demo.py` in the
zellij proof of concept.

## End-to-end scripts

Each script runs a proof of concept's own build from `~/osc508/{name}-osc508`
(set `OSC508_ROOT` to look elsewhere), always with a temporary HOME, so your
own config, history and sessions are never touched.

```bash
python3 e2e/run_all.py
```

```
program   result  time  spec errors  warnings
--------  ------  ----  -----------  --------
atuin     pass    81s   0            0
crossterm pass    3s    0            0
demo      pass    5s    0            0
fzf       pass    6s    0            0
lazygit   pass    6s    0            1
opencode  pass    17s   0            0
zellij    pass    4s    0            1
```

A script compares each tree it gets with `e2e/snapshots/<name>/<step>.txt`,
and the spec problems the harness found with `<step>.problems.txt`, so known
problems don't fail a run but new ones do. Accept new output with
`UPDATE_SNAPSHOTS=1`. A script whose build is missing is skipped. The zellij
script runs the demo and fzf inside an isolated zellij session, and replaces
`osc508-e2e/` in the zellij branch.

`e2e/crossterm.py` runs crossterm's `event-read-sequences` example from the
crossterm patch and sends it the terminal's OSC 508 messages mixed in with
keys, checking that every message arrives whole as `Event::Sequence` and every
key still arrives as a key. `e2e/atuin.py` then drives atuin, built on that
crossterm, entirely in-band: actions, `set_value`, `demand`, `idle` and
incremental updates, with no socket (its HOME is temporary, so it can't find
one).

Box, Ghostty and kitty are terminals, so they're tried the other way round:
run `demo/list.py` (or any of the programs) inside them with VoiceOver on.

## Linux terminals

On Linux a terminal's tree goes to screen readers such as Orca over AT-SPI,
which can be read without a screen reader or a screen.
`harness/linux-session.sh` starts a headless session (D-Bus, Xvfb and the
accessibility bus), and `harness/atspi_tree.py` prints the tree under a
terminal's terminal object, types keys with xdotool, and records the focus,
children-changed and announcement events Orca would react to:

```bash
harness/linux-session.sh sh -c 'ghostty -e python3 demo/list.py & sleep 3; python3 harness/atspi_tree.py --keys Down --type ta'
```

`e2e/ghostty_gtk.py` does that for Ghostty's GTK app
(`~/osc508/ghostty-gtk`, branch `osc508-gtk`) with the demo program, and
with fzf and lazygit when `FZF_LINUX` and `LAZYGIT_LINUX` point at Linux
builds of them. On Fedora it needs `python3-gobject`, `at-spi2-core`,
`xorg-x11-server-Xvfb`, `dbus-daemon` and `xdotool`.

## Windows

On Windows every console program talks to its terminal through ConPTY, which
may be the one built into Windows or a newer one that the terminal brings.
`windows/conpty.py` plays both the terminal and the program, and reports which
OSC 508 messages get through each way unchanged. It needs Windows, so
`.github/workflows/conpty.yml` runs it on GitHub's Windows runners, with both
kinds of ConPTY, and puts the results in each job's summary.

Measured on 22 December 2026, on Windows Server 2022 and 2025 and Windows 11
25H2 for Arm:

- **The newer ConPTY** (package 1.25.261218001) changes nothing. The terminal
  gets every message, in order with the text around it, and the program gets
  every reply, text actions included.
- **The built-in ConPTY** makes programs see no support, even when the terminal
  has it. It answers DECRQM with 0 itself, or on Server 2022 answers DA1 before
  the terminal's yes arrives. That yes then turns up late, as input. Trees sent
  anyway arrive whole but out of order with the text, and text actions (OSC)
  never reach the program.
- **`ENABLE_VIRTUAL_TERMINAL_INPUT`**: without it the newer ConPTY still
  delivers replies, one character per key record. Those records have no virtual
  key code, unlike typed keys, so a program can tell them apart. The built-in
  one drops them.

### What the harness found

Still open:

- lazygit's Confirm and Cancel buttons and zellij's tabs have no bounds.

Fixed on 21 December 2026:

- The Go library split big updates without the chunk index `n` (spec §3.3),
  which zellij used to drop. This affected fzf and lazygit.
- fzf and atuin reset mode 2508 at exit without draining (§6.6) when they ran
  fullscreen, and fzf drained with a cursor position report instead of DA1
  inline. Both libraries now drain with DA1 on every exit.
- atuin listed actions on its nodes without setting modes 2509 or 2510, because
  its actions arrive over the socket. The Rust library now lists actions in an
  in-band tree only while a socket connection is up, or while the program
  passes the terminal's messages on (`Terminal::listen`), as atuin now does
  with the crossterm patch.

## Status

Each proof of concept is on the `osc508` branch of `github.com/osc508/{name}`.

| Proof of concept | Kind | Library | Transport | Bounds | Actions |
| --- | --- | --- | --- | --- | --- |
| Box | terminal | | in-band and socket | used | numeric, text |
| Ghostty | terminal | | in-band | used | numeric, text |
| kitty | terminal | | in-band | used | numeric, text |
| zellij | multiplexer | | in-band, composes panes | offset and clipped | routed to panes |
| lazygit | program | Go | in-band | sent | numeric, text |
| fzf | program | Go | in-band | sent | numeric, text |
| atuin | program | Rust | in-band (needs the crossterm patch), and socket | sent | numeric, text |
| crossterm | library | | passes the terminal's messages on as `Event::Sequence` | | |
| opencode | program | TypeScript | in-band | sent | numeric, text |
| OpenTUI | library | | | | |

## Transcripts

[`transcripts/`](transcripts) has the nine sessions in which the proofs of
concept were built, from Box on 19 December 2026 to bounds on 21 December.
How they were exported and redacted is in [its README](transcripts/README.md).
