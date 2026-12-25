param([string]$reader,[string]$prog)
$m="$HOME\osc508\matrix"; Remove-Item "$m\out.txt","$m\steps.json" -ea 0
$py="$env:LOCALAPPDATA\Programs\Python\Python314-arm64\python.exe"
$a=New-ScheduledTaskAction -Execute conhost.exe -Argument "--headless `"$py`" -X utf8 $m\windrive.py $reader $prog" -WorkingDirectory $m
Register-ScheduledTask -TaskName osc508-matrix -Action $a -Principal (New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive) -Force | Out-Null
Start-ScheduledTask osc508-matrix; $n=0
do { Start-Sleep -m 500; $n++; $t=Get-Content "$m\out.txt" -Encoding UTF8 -ea 0 } until (($t -and $t[-1] -eq 'done') -or $n -gt 340)
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $t; "ERR"; Get-Content "$m\program.err" -ea 0
