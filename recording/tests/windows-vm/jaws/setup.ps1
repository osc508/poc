$u="$env:APPDATA\Freedom Scientific\JAWS\2027\Settings\enu"; $s='C:\ProgramData\Freedom Scientific\JAWS\2027\Scripts'
"--before"; gci $u -ea 0 | % Name; gci $s -Recurse -Filter myext* | % { "$($_.Length) $($_.FullName)" }
New-Item -ItemType Directory -Force $u | Out-Null
Copy-Item "$HOME\osc508\MyExtensions.jss" "$u\MyExtensions.jss"
if(Test-Path "$u\default.jkm"){ "default.jkm exists already"; Get-Content "$u\default.jkm" } else { Set-Content "$u\default.jkm" "[Common Keys]`r`nControl+Shift+F12=DumpSpeechHistoryForTest`r`n" -Encoding ascii }
& 'C:\Program Files\Freedom Scientific\JAWS\2027\scompile.exe' "$u\MyExtensions.jss" 2>&1; Start-Sleep 3
"--after"; gci $u | % { "$($_.Length) $($_.Name)" }
