# Helix

Notes on the proof of concept in the `osc508` branch of [osc508/helix](https://github.com/osc508/helix).

- It needs a changed [Termina](https://github.com/osc508/termina), the library that Helix reads the terminal with. Termina drops the sequences it doesn't know, and the change passes them on.
- In a terminal without OSC 508 support, Helix asks one question at startup and nothing changes. If the terminal never answers it, Helix also resets the mode and asks for the device attributes when it exits or is suspended, and waits for up to a second.
- Helix running on Windows itself isn't supported, and sends nothing there. It reads its input with crossterm on Windows, which would take the terminal's answer for typing.
- The text, text fields and options have bounds. The bounds of the text are those of the whole view without its line numbers, not of the caret's line. The key hints and status messages have none, as nothing can be done with them.
- The question whether to trust a workspace is an `alertdialog`, and so is a question from a language server. Its first line is the name, and the rest is the description.
- Of a command's completions, only the ones on screen are sent. Moving past the last one sends the next page.
- Hover popups and the preview next to a picker aren't described.
- With several cursors, only the main one is sent. The description says how many there are.
- A `set_value` or `set_selection` for text that has changed since it was last sent is ignored, and nothing says so.
- Outside insert mode, each `set_value` is an undo step of its own.
- Only 16 KiB of text fits in an element. If the visible lines are longer, the ones furthest from the cursor are left out. A single line that's longer is sent in parts of 4096 characters, and only the part with the cursor in it.
- Two items with the same text in a picker both get read, but only the first can be chosen with an action.
- Suspending Helix sometimes takes a second longer, because its input reader can get the terminal's last answer first.
