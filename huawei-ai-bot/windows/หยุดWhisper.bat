@echo off
chcp 65001 >nul
title Stop Whisper
echo กำลังหยุด Whisper (และไม่ให้เปิดเองตอนเปิดคอม)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = Get-ScheduledTask -TaskName 'Whisper*' -EA SilentlyContinue; $t | Stop-ScheduledTask; $t | Disable-ScheduledTask | Out-Null; Get-Process pythonw -EA SilentlyContinue | ? { $_.Path -like \"$env:LOCALAPPDATA\WhisperServer\*\" } | Stop-Process -Force; Write-Host 'หยุดแล้ว - เปิดกลับด้วย เปิดWhisper.bat' -ForegroundColor Green"
pause
