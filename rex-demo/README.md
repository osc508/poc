# OpenCode, Helix and lazygit in Rex

An experiment: OpenCode's edits are typed into a Helix that you can see, and it makes its commits in lazygit. It uses both programs through [OSC 508](https://osc508.github.io), the same way a screen reader would. There's a video in [the blog post](https://osc508.github.io/blog/agent-skill/).

It's a demo, not something to rely on. Try it on a project that's in Git, with your work committed.

## What you need

It has only been tested on macOS on Apple silicon, with Rex 1.0.2 and OpenCode 2.4.5.

- [Rex](https://www.superlogical.com/rex)
- [OpenCode](https://opencode.ai) 2, signed in to a model
- Python 3.9 or later
- lazygit with OSC 508. The [install page](https://osc508.github.io/downloads/lazygit/) has the steps. The normal lazygit doesn't work.
- Helix with OSC 508, which you have to build. The normal Helix doesn't work.

To build Helix you need Git, a C++ compiler and [Rust](https://rustup.rs):

```sh
git clone --branch osc508 https://github.com/osc508/helix
cd helix
cargo build --release --locked
export HX="$PWD/target/release/hx" HELIX_RUNTIME="$PWD/runtime"
```

The last line tells the demo where this Helix is, and only lasts as long as that shell. Your own Helix stays as it is.

## Start it

In the same shell, go to where you keep your projects:

```sh
git clone https://github.com/osc508/poc
poc/rex-demo/start path/to/your/project
```

This makes a new session in Rex, called `rex-demo`. Open Rex, pick the session in the sidebar, and ask OpenCode for a change and a commit. Helix opens at the first edit, and lazygit when it's time to commit.

To end the session:

```sh
poc/rex-demo/start --stop
```

If a program isn't on your `PATH`, say where it is with `REX`, `OPENCODE`, `HX` or `LAZYGIT`. Only one demo can run at a time.

## How it works

- `pane` runs a program in a terminal pane. It takes the OSC 508 messages out of the program's output, so it knows what's on screen, and passes everything else on. Other programs can ask it what's there and act on it, through a socket.
- `plugin` replaces OpenCode's `edit` tool. It finds the text in Helix, changes one line at a time and saves the file. It also takes away the `write` and `patch` tools.
- `tools/pane` is a smaller command that the agent uses for lazygit, and `AGENTS.md` tells it how.
- `start` and `open-pane` open the panes in Rex.

## Safety

- The socket is in a folder that only you can use. If somebody else's folder is in its place, nothing starts.
- Each program gets a random key from `pane` when it starts, and messages without it are ignored. Text that a program only prints can't pretend to be its interface.
- The plugin asks for OpenCode's `edit` permission before each change, and only changes files that are really in the project, so not through a symlink that leads out of it. OpenCode allows edits in the project by default. To be asked each time, set [its permissions](https://opencode.ai/docs/permissions/).
- An agent that can use the `pane` command can do anything that you can do in Helix and lazygit, and both can run shell commands. Treat permission for `pane` like permission for the shell.

## Limits

- The text to replace has to match exactly.
- It only changes files that exist already, so the agent can't make new ones with it.
- Files have to be UTF-8 with Unix line endings. It refuses Windows line endings, control characters and lines of more than 16,000 bytes.
- It only changes files in the project.
- Helix only sends the lines that are on screen, so the plugin scrolls through the whole file before each edit. That takes a while with long files.
- If you have unsaved changes in the file in Helix, they get saved with the edit.
- If you type in Helix during an edit, the edit usually stops. What you typed stays, and so does the part that was done, unsaved.

## Tests

These need [Bun](https://bun.sh), but no model and no Rex. Set `HX` and `HELIX_RUNTIME` as above first.

```sh
poc/rex-demo/test/all.sh
```

## Licence

MIT, see [LICENSE](LICENSE). `pane` started as the `ui` script in [osc508/skills](https://github.com/osc508/skills). The plugin uses descriptions and error messages from OpenCode, which has [its own MIT licence](plugin/LICENSE.opencode).
