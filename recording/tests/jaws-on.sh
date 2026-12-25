#!/bin/bash
# Quits NVDA, restarts Windows, starts JAWS in its 40-minute mode (every session after a restart, as its terms ask).
cd "$(dirname "$0")"; W=windows-vm; key() { VBoxManage controlvm osc508-windows keyboardputscancode "$@"; }
perl -e "alarm 20; exec @ARGV" $W/vm "taskkill /im nvda.exe /f & shutdown /r /t 2"; sleep 25
until $W/vm 'echo up' 2>/dev/null | grep -q up; do sleep 3; done; date +"%T up"; sleep 15
$W/pw $W/jaws/jstart.ps1 | head -5; date +"%T started"
