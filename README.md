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
| [`harness/`](harness) | `osc508term.py`, a fake terminal that runs a program in a pty and checks what it sends against the spec. `atspi_tree.py` and `linux-session.sh`, which read what a Linux terminal shows screen readers. `orca-speech.sh`, which logs what Orca says about it. |
| [`demo/`](demo) | `list.py`, a tiny OSC 508 program for trying terminals and multiplexers. |
| [`rex-demo/`](rex-demo) | An experiment in Rex: OpenCode makes its edits in Helix and its commits in lazygit, both driven using OSC 508. It needs more than Python, which its README lists. |
| [`e2e/`](e2e) | One script per proof of concept, with saved trees and spec problems in `e2e/snapshots/`. |
| [`recording/`](recording) | Recorded tests with VoiceOver, Orca, NVDA, JAWS and Narrator, and the title cards for joining the clips into one video. |
| [`notes/`](notes) | Details and known gaps of a proof of concept that don't belong in its pull request. |
| [`transcripts/`](transcripts) | The Claude Code sessions behind each proof of concept, as redacted Markdown. |

Everything is Python 3 with the standard library only, on macOS and Linux,
except the Linux terminal checks, which need PyGObject and AT-SPI.

## The fake terminal

`harness/osc508term.py` plays the terminal side of the in-band transport. It
answers the support query, sends capabilities with a session key and `demand`
when the program enables, checks that every message repeats the key, reassembles chunks, applies full and incremental updates, sends
numeric and text actions, and answers the other queries programs make at
start-up (DA1, DA2, cursor position, colours, window size). Every rule it
can check is checked, so a run doubles as a conformance report: sequence and
message sizes, chunk order and ids, the `f` flag, sequence numbers, tree
shape, roles, actions, labels, bounds, secret values and draining at exit.

Have a look at any program's tree:

```bash
python3 harness/osc508term.py -- sh -c 'seq 30 | fzf'
```

Type keys and send actions, then see what changed:

```bash
python3 harness/osc508term.py --keys '<down><down>' --act 'option:beta:click' --act 'searchbox::set_value=ta' --quit q -- python3 demo/list.py
```

`--isolate` runs the program with a temporary HOME and XDG folders,
`--no-support` acts as a terminal without OSC 508, `--no-key` as one from
before session keys, `--json` prints everything,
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
program         result   time  spec errors  warnings
--------------  -------  ----  -----------  --------
atuin           pass     133s  0            0       
crossterm       pass     3s    0            0       
demo            pass     5s    0            0       
dialog          pass     19s   0            0       
fzf             pass     7s    0            0       
ghostty_gtk     skipped  0s    0            0       
gnome_terminal  skipped  0s    0            0       
helix           pass     58s   0            0       
ink             pass     20s   0            0       
konsole         skipped  0s    0            0       
lazygit         pass     11s   0            0       
molerat         pass     7s    0            0       
nanocoder       pass     33s   0            0       
ncurses         pass     32s   0            0       
opencode        pass     22s   0            0       
posting         pass     45s   0            0       
textual         pass     99s   0            0       
wiki_cli        pass     24s   0            4       
zellij          pass     8s    0            2       
```

A script compares each tree it gets with `e2e/snapshots/<name>/<step>.txt`,
and the spec problems the harness found with `<step>.problems.txt`, so known
problems don't fail a run but new ones do. Accept new output with
`UPDATE_SNAPSHOTS=1`. A script whose build is missing is skipped, and so
are the ones for Linux terminals on a Mac, where this run was made. The zellij
script runs the demo and fzf inside an isolated zellij session.

`e2e/crossterm.py` runs crossterm's `event-read-sequences` example from the
crossterm patch and sends it the terminal's OSC 508 messages mixed in with
keys, checking that every message arrives whole as `Event::Sequence` and every
key still arrives as a key. `e2e/atuin.py` then drives atuin, built on that
crossterm, entirely in-band: actions, `set_value`, `demand`, `idle` and
incremental updates, with no socket (its HOME is temporary, so it can't find
one).

`e2e/ink.py` does the same for Ink's `use-terminal-sequence` example, with
messages that stall halfway and ones that never end, and then drives a small
task list, Ink's `osc508` example, inline and fullscreen. `e2e/nanocoder.py`
drives nanocoder, a coding agent built on that Ink, through its trust dialog,
prompt, command menu, model picker, a chat and a tool approval.
`harness/fake_model.py` is the model it talks to, on 127.0.0.1.
`e2e/wiki_cli.py` drives wiki-cli, a Wikipedia search built on the same Ink,
through a search, its results and a summary. `harness/fake_wikipedia.mjs` is
loaded into it to answer its requests.

`e2e/textual.py` sends Textual, a Python framework, the same messages as
`e2e/ink.py`, and drives its small task list, `examples/tasks.py`, inline and
fullscreen, and its command palette. `e2e/posting.py` drives Posting, an API
client built on that Textual: it opens a request, edits it, sends it to a
server on 127.0.0.1 and reads the response.

`e2e/molerat.py` drives molerat's `ratatui-pantry-osc508` example, a filterable
checklist, with keys and with every kind of action it offers.

`e2e/dialog.py` drives every widget of dialog, from its menus and checklists to
its calendar and progress bars, as a shell script would, and checks the answers
that the script gets.

`e2e/helix.py` drives the Helix text editor with keys and actions, through its
file picker, its command line and the question whether to trust a folder. It
also edits files with very long lines and with Windows line endings, and
checks that nothing else in them changes.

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
(the same `osc508` branch as the macOS app, built in `~/osc508/ghostty-gtk`
unless `GHOSTTY_GTK` points at another build) with the demo program, and
with fzf and lazygit when `FZF_LINUX` and `LAZYGIT_LINUX` point at Linux
builds of them. On Fedora it needs `python3-gobject`, `at-spi2-core`,
`xorg-x11-server-Xvfb`, `dbus-daemon` and `xdotool`.

`e2e/gnome_terminal.py` runs the same programs in GNOME Terminal, with a VTE
patched to understand OSC 508 (`~/osc508/vte-osc508`, branch `osc508`). GNOME
Terminal itself isn't changed. Set `VTE_PREFIX` and `GNOME_TERMINAL_PREFIX` to
where the two are installed.

`e2e/konsole.py` does it in a patched Konsole (`~/osc508/konsole-osc508`,
branch `osc508`), installed at `KONSOLE_PREFIX`. Qt can offer actions on nodes
that aren't widgets, so it also presses an option, moves the focus and fills
in a text field the way a screen reader would.

`harness/orca-speech.sh` runs Orca with Konsole, or with GNOME Terminal when
`TERMINAL_APP=gnome-terminal`, in the headless session and prints what it would
say, from its debug log:

```bash
KEYS='Down|type:ta|Return' harness/linux-session.sh harness/orca-speech.sh python3 demo/list.py
```

`harness/acid_linux.py` runs the [acid test](https://github.com/osc508/spec/tree/main/acid-test)
in GNOME Terminal with Orca listening. The spec repository has to be cloned next
to this one, and the acid test's Go build made for Linux:

```bash
harness/linux-session.sh python3 harness/acid_linux.py --program ./acid-test --part 1/5
```

### What the harness found

Still open:

- Text an Ink app has printed above its frame isn't in its tree. Ink sends
  `presentation: "supplement"` from then on, so that the terminal's own text
  stays readable.
- zellij's tabs have no bounds.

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
GNOME Terminal's is in `osc508/vte`, because the whole patch is in VTE.

| Proof of concept | Kind | Library | Transport | Bounds | Actions |
| --- | --- | --- | --- | --- | --- |
| Box | terminal | | in-band and socket | used | numeric, text |
| Ghostty | terminal | | in-band | used | numeric, text on macOS; none on Linux, as in GTK 4 only widgets have them |
| kitty | terminal | | in-band | used | numeric, text |
| GNOME Terminal (VTE) | terminal | | in-band | used | none, as in GTK 4 only widgets have them |
| Konsole | terminal | | in-band | used | numeric, text |
| iTerm2 | terminal | | in-band | used | numeric, text |
| Windows Terminal | terminal | | in-band | used | numeric, text |
| GhostWin | terminal | | in-band | used | numeric, text |
| zellij | multiplexer | | in-band, composes panes | offset and clipped | routed to panes |
| lazygit | program | Go | in-band | sent | numeric, text |
| fzf | program | Go | in-band | sent | numeric, text |
| atuin | program | Rust | in-band (needs the crossterm patch), and socket | sent | numeric, text |
| crossterm | library | | passes the terminal's messages on as `Event::Sequence` | | |
| dialog | program | C | in-band | sent | numeric |
| ncurses | library | C | in-band | sent, for menus and forms | numeric |
| molerat | library | Rust | in-band (needs the crossterm patch) | sent, if the app sets them | numeric, text |
| opencode | program | TypeScript | in-band | sent | numeric, text |
| OpenTUI | library | | | | |
| Ink | library | TypeScript | in-band | sent | numeric, text |
| nanocoder | program | through Ink | in-band | sent | numeric, text |
| wiki-cli | program | through Ink | in-band | sent | numeric, text |
| Textual | library | Python | in-band | sent | numeric, text |
| Posting | program | through Textual | in-band | sent | numeric, text |
| Hex1b | library | .NET | in-band | sent | numeric |
| TamboUI | library | Java | in-band | sent, except for table cells | numeric, text |
| Helix | program | Rust | in-band (needs the Termina patch), but not on Windows | sent | numeric, text |

## Transcripts

[`transcripts/`](transcripts) has the nine sessions in which the proofs of
concept were built, from Box on 19 December 2026 to bounds on 21 December.
How they were exported and redacted is in [its README](transcripts/README.md).
