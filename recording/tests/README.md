# Recorded screen reader tests

Runs each proof of concept with a real screen reader, films it with the
screen reader's voice, and compares what was said with what should have been.
The recordings and results aren't in this repository.

| | Screen readers | Terminals | One test |
| --- | --- | --- | --- |
| macOS | VoiceOver | Ghostty, kitty, iTerm2, Box | `./mac.sh "ghostty fzf" "kitty fzf"` |
| Linux | Orca | Ghostty, GNOME Terminal, Konsole | `./linux.sh gnome-terminal fzf` |
| Windows | NVDA, JAWS, Narrator | Windows Terminal | `VM_USER=you ./win-all.sh nvda fzf` |

- `launch.py PROGRAM` starts a program with made-up data and a home folder of
  its own. The model, Wikipedia and the API are pretend. The same file runs on
  all three systems.
- `steps.py` has the keys for each program, and the words that should be
  heard after each one.
- `dry.py PROGRAM...` runs the steps in the harness's fake terminal and prints
  what has the focus. No screen reader needed.
- `idle_time.py results/*` finds where nothing is said, nothing changes on the
  screen and no key is pressed (needs numpy), and `trim.py` shortens that in
  copies in `trimmed`. Speech is never cut.
- `tidy.py VIDEO...` ends a VoiceOver recording just before another window gets into
  the picture (needs numpy). Run it on every take before anyone else sees it: when
  the terminal closes, macOS brings the next app to the front, whatever it shows.
- `judge.py` checks one recording and `report.py` writes `clips.json` and
  `RESULTS.md` from all of them, with `NOTES.md` at the end if there is one. `clips.json` can go to
  `../title-cards/join.py`.

`../demos.py` puts the latest demo of every combination, with its title card, in
one place, and films a single one again and replaces it. Run `demos.py` without
arguments for its commands.

Everything runs on a Mac with ffmpeg and Python 3.10 or later, and expects the
osc508 repositories next to each other, as `NAME-osc508`, with the programs
built.

## The look

Every demo looks the same on every system: Darkstar's colours, and JetBrains
Mono at the same size in the finished picture, in every terminal. All the
values are in `../look/look.py` and nowhere else, so change them there.

`mac.py`, `lindrive.py` and `windrive.py` call `look.mac`, `look.linux` and
`look.windows`, which give each terminal its settings. A copy of these scripts
has to keep those calls. Don't set colours or a font anywhere else, and don't
make the text bigger with keys.

- The letters are 22 points in the Mac's picture of 1200, 13.2 in the 960 of
  Linux, and 11 in the 800 of Windows. The website shows every video equally
  wide, so they come out equally big.
- Nobody's own terminal settings change, and no font is installed. The font is
  in `../look/fonts`, under the licence there. On the Mac, kitty, iTerm2 and Box
  can use it until the next logout. In the Windows VM, `look.py` and the `.ttf`
  files go next to `windrive.py`.
- Look at the first take of every new combination: the background is a very
  dark teal, `#05181d`. A check that looks for colours or for darkness in the
  picture may need new limits.

## macOS

Build the small tools first:

    for s in *.swift; do swiftc -O $s -o ${s%.swift}; done

`mac.sh` turns VoiceOver on, takes the focus and presses real keys, so nobody
can use the Mac meanwhile. It stops and waits when someone does, or when
another window gets into the picture. It uses the acid test's runner from the
spec repository and the iTerm2 fork's `tmp/run_iterm.py`, which isn't
published.

VoiceOver has to allow control by AppleScript. When a run ends, `mac.sh` turns
VoiceOver itself off and leaves that setting alone.

## Linux

A Lima VM called `osc508`, with the Mac's home folder mounted. `linux-build.sh`
and `linux-opencode.sh` build the programs in `~/matrix` in the VM.
`session.sh` gives each test its own GNOME Shell, PipeWire and Orca. Nothing
shows or sounds on the Mac.

## Windows

A VirtualBox VM called `osc508-windows`, reached over ssh on port 2250.
`VM_USER` is the account in Windows and `VM_KEYS` the folder with the ssh key
and `known_hosts` (`~/osc508/windows-vm` if not set). The programs are in
`osc508` in the account's home folder, `launch.py`, `steps.py` and
`windrive.py` in `osc508\matrix`, and `loop.ps1` in `osc508`.
VirtualBox films the picture and `loop.ps1` records the sound. `windrive.py`
shows a white flash and plays a beep at the same moment, before and after the
test, and `win.py` lines the two up by them and cuts them off. The sound card
in the VM runs unevenly, so `loop.ps1` also writes down when each bit of sound
was played, and `win.py` corrects the pauses between words by that.

- NVDA: `windows-vm/pw windows-vm/nvda-start.ps1`.
- JAWS: `jaws-on.sh` restarts Windows and starts JAWS without a licence, which
  runs for 40 minutes after each restart. `jaws/setup.ps1` adds a key that
  saves the speech history. Put the account's name in `jaws/MyExtensions.jss`
  first.
- Narrator keeps no speech log, so its recordings have to be judged by ear.
  Press Ctrl, Windows and Enter to turn it on.

A busy computer breaks these recordings, so don't build anything meanwhile.
