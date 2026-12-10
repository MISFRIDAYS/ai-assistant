@echo off
chcp 65001 >nul
title Install JARVIS Desktop
echo กำลังเปิดตัวติดตั้ง JARVIS Desktop (คุยผ่านไมค์คอม) — จะมีหน้าต่างขอสิทธิ์ Administrator ให้กด Yes...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','\"%~dp0install_desktop.ps1\"')"
