#!/bin/bash
# win-all.sh READER PROGRAM...: one after the other, as they share the desktop.
cd "$(dirname "$0")"; mkdir -p logs; r=$1; shift
for p; do echo "== $(date +%T) $r $p"; perl -e 'alarm 260; exec @ARGV' python3 win.py $r $p; done >> logs/win.txt 2>&1; echo "DONE $r" >> logs/win.txt
