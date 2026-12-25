# NVDA has uiAccess, so it has to be started through the shell rather than directly by the task
$c="Start-Process 'C:\Program Files\NVDA\nvda.exe' '--log-level=12 --log-file=$HOME\osc508\nvda.log'"
$a=New-ScheduledTaskAction -Execute powershell.exe -Argument "-NoProfile -WindowStyle Hidden -Command `"$c`""
Register-ScheduledTask -TaskName osc508-nvda -Action $a -Principal (New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive) -Force | Out-Null
Start-ScheduledTask osc508-nvda; Start-Sleep 20
Get-Process nvda,python -ea 0 | % { "$($_.Name) $($_.Id)" }
Get-Content "$HOME\osc508\nvda.log" -Tail 40 -ea 0
