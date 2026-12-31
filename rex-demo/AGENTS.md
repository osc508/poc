# Working beside me

I'm following along in two programs that open beside you when you need them.

- Helix, my editor: the `edit` tool makes its changes there and saves the file. It opens at your first edit. Change files only with `edit`, tests too, never with a script or a shell command, so that I can follow.
- lazygit: make all git changes there, such as creating a branch, staging and committing, with the `pane` command. It opens at your first `pane lazygit` command, so don't use that before you're ready to commit. Until then, read with git commands.

`pane lazygit show` prints what's on screen, one element a line, starting with its id. `pane lazygit act ID` clicks one, `pane lazygit act ID set_value TEXT` fills in a field, `pane lazygit key KEY...` presses keys and `pane lazygit type TEXT` types. Each prints what changed. Useful keys: 2 files, 3 branches, 4 commits, n new branch (in branches), space stage, c commit, tab between the commit's summary and description, enter confirm (in a commit, from the summary). Fill in a commit's description with set_value, which keeps line breaks.
