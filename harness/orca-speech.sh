#!/bin/bash
# What Orca says while someone uses a program in Konsole, without sound, a
# real screen or the user's own session. Run it inside linux-session.sh:
#
#   KEYS='Down|type:ta|Return' harness/linux-session.sh harness/orca-speech.sh python3 demo/list.py
#
# KEYS are xdotool key names, or "type:" and some text, with 2 s after each.
# Prints Orca's "SPEECH OUTPUT" debug lines. Needs orca and xdotool.
# KONSOLE_PREFIX is where the patched Konsole is (default ~/out/konsole).
set -u
prefix=${KONSOLE_PREFIX:-$HOME/out/konsole}
home=$(mktemp -d)
export XDG_CONFIG_HOME=$home/config XDG_CACHE_HOME=$home/cache XDG_DATA_HOME=$home/data XDG_STATE_HOME=$home/state
orca --replace --debug-file="$home/orca" >"$home/orca.err" 2>&1 & orca=$!
sleep 5
XDG_DATA_DIRS=$prefix/share:/usr/local/share:/usr/share LD_LIBRARY_PATH=$prefix/lib64 QT_QPA_PLATFORM=xcb \
  "$prefix/bin/konsole" --separate --nofork -e "$@" >"$home/konsole.err" 2>&1 & konsole=$!
xdotool search --sync --onlyvisible --class konsole windowfocus
sleep 4
IFS='|' read -ra steps <<<"${KEYS:-}"
for step in "${steps[@]}"; do
  case $step in
    type:*) xdotool type --delay 250 "${step#type:}" ;;
    *) xdotool key "$step" ;;
  esac
  sleep 2
done
kill $konsole $orca
sleep 1
kill -9 $orca 2>/dev/null
grep -a "SPEECH OUTPUT" "$home/orca" | sed -E "s/ - SPEECH OUTPUT: / /; s/\{.*//"
rm -rf "$home"
