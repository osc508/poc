#!/bin/bash
# What Orca says while someone uses a program in a terminal, without sound, a
# real screen or the user's own session. Run it inside linux-session.sh:
#
#   KEYS='Down|type:ta|Return' harness/linux-session.sh harness/orca-speech.sh python3 demo/list.py
#
# KEYS are xdotool key names, or "type:" and some text, with 2 s after each.
# Prints Orca's "SPEECH OUTPUT" debug lines. Needs orca and xdotool.
# TERMINAL_APP is konsole (the default) or gnome-terminal. KONSOLE_PREFIX is
# where the patched Konsole is (default ~/out/konsole); GNOME_TERMINAL_PREFIX
# (~/out/gt) and VTE_PREFIX (~/out/vte) are the same for GNOME Terminal.
set -u
home=$(mktemp -d)
export XDG_CONFIG_HOME=$home/config XDG_CACHE_HOME=$home/cache XDG_DATA_HOME=$home/data XDG_STATE_HOME=$home/state
# Orca stops any other Orca it can see, so it only gets to see its own
# processes. That way several of these can run at once.
unshare --user --map-current-user --pid --fork --kill-child --mount-proc \
  orca --debug-file="$home/orca" >"$home/orca.err" 2>&1 & orca=$!
sleep 5
case ${TERMINAL_APP:-konsole} in
  konsole)
    prefix=${KONSOLE_PREFIX:-$HOME/out/konsole}
    XDG_DATA_DIRS=$prefix/share:/usr/local/share:/usr/share LD_LIBRARY_PATH=$prefix/lib64 QT_QPA_PLATFORM=xcb \
      "$prefix/bin/konsole" --separate --nofork -e "$@" >"$home/terminal.err" 2>&1 & terminal=$!
    xdotool search --sync --onlyvisible --class konsole windowfocus ;;
  gnome-terminal)
    prefix=${GNOME_TERMINAL_PREFIX:-$HOME/out/gt}
    server=$(ls "$prefix"/lib*/gnome-terminal-server | head -1)
    run=(env GSETTINGS_BACKEND=memory XDG_DATA_DIRS="$prefix/share:/usr/local/share:/usr/share"
         LD_LIBRARY_PATH="${VTE_PREFIX:-$HOME/out/vte}/lib64")
    "${run[@]}" "$server" --app-id test.Terminal >"$home/terminal.err" 2>&1 & terminal=$!
    # A window asked for before the server is ready is lost.
    gdbus wait --session --timeout 10 test.Terminal
    "${run[@]}" "$prefix/bin/gnome-terminal" --app-id test.Terminal -- "$@"
    # The server also has small helper windows, so ask for one with a size.
    xdotool search --sync --onlyvisible --name . windowfocus ;;
  *) echo "Unknown TERMINAL_APP: $TERMINAL_APP" >&2; kill $orca; exit 2 ;;
esac
sleep 4
IFS='|' read -ra steps <<<"${KEYS:-}"
for step in "${steps[@]}"; do
  case $step in
    type:*) xdotool type --delay 250 "${step#type:}" ;;
    *) xdotool key "$step" ;;
  esac
  sleep 2
done
kill $terminal $orca
sleep 1
kill -9 $orca 2>/dev/null
grep -a "SPEECH OUTPUT" "$home/orca" | sed -E "s/ - SPEECH OUTPUT: / /; s/\{.*//"
rm -rf "$home"
