@echo off
chcp 65001 >nul
title Stop JARVIS Desktop
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = Get-ScheduledTask -TaskName 'Desktop JARVIS*' -EA SilentlyContinue; if ($t) { $t | Stop-ScheduledTask; $t | Disable-ScheduledTask | Out-Null }; $p = Join-Path $env:LOCALAPPDATA 'JarvisDesktop\venv\Scripts\pythonw.exe'; Get-Process pythonw -EA SilentlyContinue | Where-Object { $_.Path -eq $p } | Stop-Process -Force; Write-Host 'ปิด JARVIS Desktop แล้ว (จะไม่เปิดเองตอนเข้าสู่ระบบ จนกว่าจะกด เปิดJARVISDesktop.bat)' -ForegroundColor Yellow"
pause
