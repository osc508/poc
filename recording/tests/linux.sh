#!/bin/bash
# linux.sh TERMINAL PROGRAM: on the Mac. One recorded Orca test in the Lima VM, silent here.
T=$(cd "$(dirname "$0")"; pwd); n=linux-orca-$1-$2; D=$T/results/$n; mkdir -p "$D"
limactl shell --workdir /tmp osc508 bash -c "export OUT=/tmp/$n RATE=70; rm -rf \$OUT; mkdir -p \$OUT; timeout 200 $T/session.sh $T/lindrive.py $1 $2 >\$OUT/session.log 2>&1; cp \$OUT/{steps.json,session.log,app.log,take.mkv} $D/ 2>/dev/null; grep -a 'SPEECH OUTPUT' \$OUT/orca.log | sed 's/{.*//' >$D/speech.txt; rm -rf \$OUT"
# a busy VM loses bits of sound, and aresample puts silence there, or the rest would come too early
[ -f "$D/take.mkv" ] && ffmpeg -v error -y -i "$D/take.mkv" -af aresample=async=1:min_hard_comp=0.02:first_pts=0 -vf fps=30,format=yuv420p -c:v libx264 -crf 22 -preset veryfast -c:a aac -b:a 128k -movflags +faststart "$D/video.mp4"
python3 "$T/judge.py" "$D"
