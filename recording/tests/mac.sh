#!/bin/zsh
# mac.sh "TERMINAL PROGRAM" ...: turns VoiceOver on, runs the tests, and turns it off again. Waits while someone is using the Mac.
cd ${0:h}; mkdir -p logs; L=logs/mac.txt
least() { ./idle | awk '{if(m==""||$2<m)m=$2} END{print int(m)}' }
off() { pgrep -xq VoiceOver || return; python3 off.py | tail -1; [ -z "$SETT" ] && osascript -e 'tell application "System Settings" to quit'; sleep 2; pgrep -xq VoiceOver && osascript -e 'tell application "VoiceOver" to quit' }
on() { pgrep -xq VoiceOver && return; SETT=$(pgrep -x "System Settings"); /System/Library/CoreServices/VoiceOver.app/Contents/MacOS/VoiceOverStarter >/dev/null 2>&1; sleep 7 }
pgrep -xq VoiceOver && { echo "VoiceOver is already on, and not by this script"; exit 3 }
trap 'off; exit' INT TERM; trap off EXIT
WAIT=${WAIT:-90}
for t in "$@"; do for try in 1 2 3; do
  if [ "$(least)" -lt 15 ]; then off; while [ "$(least)" -lt $WAIT ]; do sleep 5; done; fi
  on; echo "== $(date +%T) $t (try $try)"; perl -e 'alarm 200; exec @ARGV' python3 mac.py ${=t} 2>&1 | tee -a $L | grep -E '^(STOPPED|FAILED|\{"name)|missed'; r=$pipestatus[1]
  [ $r = 0 ] && break; [ $r = 3 ] && { off }; sleep 2
done; done
