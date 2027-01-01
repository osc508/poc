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
- What a screen reader says when the cursor moves to another line can depend on the key. These have been tried, all in normal mode:
  - Orca in GNOME Terminal reads the new line after `Down`, and since commit df47b571 of [osc508/vte](https://github.com/osc508/vte) also after `j` and `k`. After `h` and `l` it reads the character. While `j` is held down, it reads the first two lines and the one where the cursor stops. In earlier builds, Orca only says the key.
  - After `Ctrl+F`, Orca reads the right line and then one more line of the same page. Earlier builds only got that other line.
  - VoiceOver in Ghostty reads the new line after `Down`, and since commit 30e3f1d59 of [osc508/ghostty](https://github.com/osc508/ghostty) also after `j` and `k`. While `j` is held down, it reads the first two lines, and the one where the cursor stops 0.2 seconds after the key is let go. In earlier builds it only reads a word after `j` and `k`, and pieces of lines while `j` is held, because it takes a letter for typing. Since commit 576eec6a1 it says "blank" on an empty line, which was silent before. Each of the two builds was tried once, on 1 January 2027, with Helix itself. Jumps with a count, such as `28j`, only got a word of the new line, or nothing, in an earlier Ghostty. They should read the whole line now, but that hasn't been tried.
  - NVDA, JAWS and Narrator in Windows Terminal read the new line after `Down` and `Up`. Since commit 8a5b46299 of [osc508/windows-terminal](https://github.com/osc508/windows-terminal), they do after `j` and `k` too, and after `l` they read the character. In earlier builds, NVDA and JAWS only say the key. Narrator read the line after the first `j` there, but not after the second one or after `k`. The new build was tried with a small editor that describes itself as Helix does, not with Helix itself.
  - While `j` is held down, NVDA and JAWS read the first new line, and the one where the cursor stops soon after the key is let go. NVDA also says "j" again and again.
  - Narrator says the first new line twice after the first `j`: once by itself, as in earlier builds, and once because the terminal announces it. This only happened at the first `j` in a file.
  - After a held `j`, Narrator starts on the line where the cursor stopped about 1.2 seconds after the key is let go, since commit d399d8944 of osc508/windows-terminal. Before, it took about 5.2 seconds, and if another key had been pressed by then, the old line came before the new one. Windows Terminal raised up to four events for each `j`, and now the later ones wait until the cursor rests. NVDA gets one "lines … of …" message after a held `j` instead of one for almost every key, and NVDA and JAWS read the line where the cursor stops at least as soon as before. Each reader was tried once with this build, on 1 January 2027, with the same small editor.
  - NVDA once read the old line after the first `Down`, in one of three recordings. The likely cause is that the cursor hadn't moved yet when NVDA looked, as Helix ran on another machine.
- After `w`, NVDA and JAWS say the word and "selected". Narrator only says "w".
- When a file is opened, NVDA reads the cursor's line, Narrator reads all the visible text and JAWS only says "Contains text".
- Windows' own `ssh` passes OSC 508 on in both directions. That's how Helix was tried with the Windows screen readers: it ran in Linux, and Windows Terminal connected to it. The Windows Terminal was built from commit 6bb231aa9 of [osc508/windows-terminal](https://github.com/osc508/windows-terminal).
