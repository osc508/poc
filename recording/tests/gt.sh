#!/bin/bash
# gt.sh CMD...: the patched GNOME Terminal, with a server of its own
P=~/out/gt; $(ls $P/lib*/gnome-terminal-server | head -1) --app-id test.Terminal & s=$!
trap "kill $s" TERM EXIT
gdbus wait --session --timeout 10 test.Terminal
$P/bin/gnome-terminal --app-id test.Terminal --geometry ${LOOK_WINDOW:-90x24} -- "$@"
wait $s
