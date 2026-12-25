$c="Start-Process 'C:\Program Files\Freedom Scientific\JAWS\2027\jfw.exe' '/z'"
$a=New-ScheduledTaskAction -Execute powershell.exe -Argument "-NoProfile -WindowStyle Hidden -Command `"$c`""
Register-ScheduledTask -TaskName osc508-jaws -Action $a -Principal (New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive) -Force | Out-Null
$t=Get-Date; Start-ScheduledTask osc508-jaws; Start-Sleep 35
Get-Process | ? { $_.Path -match 'Freedom Scientific' } | % { "$($_.Id) $($_.Name) $($_.MainWindowTitle)" }
"--new files"; gci "$env:APPDATA\Freedom Scientific","$env:LOCALAPPDATA\Freedom Scientific",'C:\ProgramData\Freedom Scientific',"$env:TEMP" -Recurse -File -ea 0 | ? LastWriteTime -gt $t | % { "$($_.Length) $($_.FullName)" } | select -First 40
