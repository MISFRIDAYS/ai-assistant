@echo off
chcp 65001 >nul
title Start JARVIS Desktop
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = Get-ScheduledTask -TaskName 'Desktop JARVIS*' -EA SilentlyContinue; if (-not $t) { Write-Host 'ยังไม่ได้ติดตั้ง - ดับเบิลคลิก ติดตั้งJARVISDesktop.bat ก่อน' -ForegroundColor Yellow; exit }; $t | Enable-ScheduledTask | Out-Null; $t | Start-ScheduledTask; Write-Host 'เปิด JARVIS Desktop แล้ว - เรียก จาร์วิส หรือกด Ctrl+Alt+J' -ForegroundColor Green"
timeout /t 3 >nul
