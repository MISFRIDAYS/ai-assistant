@echo off
chcp 65001 >nul
title Install JARVIS Workstation
echo กำลังเปิดตัวติดตั้งทั้งหมด (Ollama + Whisper + JARVIS) — จะมีหน้าต่างขอสิทธิ์ Administrator ให้กด Yes...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','\"%~dp0install_all.ps1\"')"
