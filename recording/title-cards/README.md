# Title cards and joined demo videos

Joins demo recordings into one video. Before each clip comes a title card with
the date, the spec version, the operating system, the screen reader, the
terminal, the program, its language and its framework, and a voice reads the
card out for people who can't see it.

    python3 join.py example.json video.mp4

It needs macOS (for `say` and its Moira voice), Python 3.10 or later, ffmpeg
and Google Chrome. Set `CHROME` if the browser is somewhere else. No window
opens and nothing is played out loud.

- `join.py` takes a JSON list of clips, in order, like `example.json` (its two
  clips aren't in this repository). File paths are relative to the list.
  `framework` and `cut` (use only this many seconds) are optional. Every clip
  gets a chapter. `--no-misses` leaves out the clips with `"passed": false`,
  and `--cards-only` stops after making the cards. Finished pieces are kept in
  `LIST.json.parts`, so a run that stopped continues where it was, and only
  clips that changed are encoded again. Delete that folder after changing the
  scripts.
- `card.py` draws one card. `logo.svg` is a copy of the website's.
- `voice.py` reads one card into a file, and says how long the card has to
  stay up: until the voice is done, and never less than 4 seconds. The date
  and the spec version are on the card but aren't read out. `SAY` holds the
  respellings for names the voice gets wrong. All of them have been checked by
  ear, and a new name needs the same.
- `names.py` makes a video of the voice reading a numbered list of names, for
  checking them by ear.
- `longest.py` estimates how long every combination takes: 5.2 to 7.6 seconds.
