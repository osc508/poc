param([string]$name,[int]$max=90)
$d="$HOME\osc508\film"; New-Item -ItemType Directory -Force $d | Out-Null; Remove-Item "$d\$name.wav*" -ea 0
$a=New-ScheduledTaskAction -Execute conhost.exe -Argument "--headless powershell -NoProfile -ExecutionPolicy Bypass -File $HOME\osc508\loop.ps1 $d\$name.wav $max"
Register-ScheduledTask -TaskName osc508-loop -Action $a -Principal (New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive) -Force | Out-Null
Start-ScheduledTask osc508-loop; $n=0; while(!(Test-Path "$d\$name.wav.ready") -and !(Test-Path "$d\$name.wav.txt") -and $n -lt 60){Start-Sleep -m 250;$n++}
"ready $(Test-Path "$d\$name.wav.ready")"; Get-Content "$d\$name.wav.txt" -ea 0
