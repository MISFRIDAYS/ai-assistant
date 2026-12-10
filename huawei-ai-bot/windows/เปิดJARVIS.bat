@echo off
chcp 65001 >nul
title Start JARVIS
echo กำลังเปิด JARVIS (และให้เปิดเองทุกครั้งที่เปิดคอม)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = Get-ScheduledTask -TaskName 'JARVIS*' -EA SilentlyContinue; if (-not $t) { Write-Host 'ยังไม่ได้ติดตั้ง - ดับเบิลคลิก ติดตั้งJARVIS.bat ก่อน' -ForegroundColor Yellow; exit }; $t | Enable-ScheduledTask | Out-Null; $t | Start-ScheduledTask; $f = Join-Path $env:LOCALAPPDATA 'JarvisServer\jarvis_token.txt'; $k = (Get-Content $f -Raw).Trim(); Write-Host ('เปิดแล้ว - รหัสสำหรับมือถือ: ' + $k) -ForegroundColor Green; Start-Sleep 2; Start-Process ('http://localhost:8766/#' + $k)"
pause
