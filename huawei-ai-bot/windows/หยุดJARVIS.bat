@echo off
chcp 65001 >nul
title Stop JARVIS
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = Get-ScheduledTask -TaskName 'JARVIS*' -EA SilentlyContinue; if ($t) { $t | Stop-ScheduledTask; $t | Disable-ScheduledTask | Out-Null }; $p = Join-Path $env:LOCALAPPDATA 'JarvisServer\venv\Scripts\pythonw.exe'; Get-Process pythonw -EA SilentlyContinue | Where-Object { $_.Path -eq $p } | Stop-Process -Force; Write-Host 'ปิด JARVIS แล้ว (จะไม่เปิดเองตอนเปิดคอม จนกว่าจะกด เปิดJARVIS.bat)' -ForegroundColor Yellow"
pause
