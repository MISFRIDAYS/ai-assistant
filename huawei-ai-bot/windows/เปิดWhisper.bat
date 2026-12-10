@echo off
chcp 65001 >nul
title Start Whisper
echo กำลังเปิด Whisper (และให้เปิดเองทุกครั้งที่เปิดคอม)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = Get-ScheduledTask -TaskName 'Whisper*' -EA SilentlyContinue; if (-not $t) { Write-Host 'ยังไม่ได้ติดตั้ง - ดับเบิลคลิก ติดตั้งWhisper.bat ก่อน' -ForegroundColor Yellow; exit }; $t | Enable-ScheduledTask | Out-Null; $t | Start-ScheduledTask; Write-Host 'เปิดแล้ว - รอโหลดโมเดลประมาณ 1 นาที แล้วใช้จากแท็บเล็ตได้เลย' -ForegroundColor Green"
pause
