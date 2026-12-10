# ติดตั้งทั้งหมดในครั้งเดียว — ให้คอมเป็นเวิร์กสเตชันของ JARVIS
#   1) Ollama  (สมอง AI: qwen3.5:9b)   พอร์ต 11434
#   2) Whisper (ถอดเสียงไทย)            พอร์ต 8765
#   3) JARVIS  (สั่งงานคอม + HUD)       พอร์ต 8766
#   4) JARVIS Desktop (คุยผ่านไมค์คอม ตอบเป็นเสียง ไอคอนถาด + HUD ลอย)
# ใช้ตัวติดตั้งเดิมทั้ง 4 ตัวตามลำดับ — รันซ้ำได้ ตัวที่ติดตั้งแล้วจะข้าม/อัปเดตเอง
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:JARVIS_ALL = '1'          # บอกตัวติดตั้งย่อยว่าไม่ต้องหยุดรอกด Enter ตอนจบ

Write-Host "=== ◈ ติดตั้ง JARVIS Workstation (Ollama + Whisper + JARVIS + JARVIS Desktop) ===" -ForegroundColor Cyan
Write-Host "การ์ดจอที่ออกแบบไว้: RTX 5060 Ti 16GB — สมอง ~7-10GB + ถอดเสียง ~2-4GB"

$steps = @(
  @{ n = 'Ollama (สมอง AI)';      f = 'install_ollama.ps1';  url = 'http://127.0.0.1:11434/api/tags' },
  @{ n = 'Whisper (ถอดเสียงไทย)'; f = 'install_whisper.ps1'; url = 'http://127.0.0.1:8765/health' },
  @{ n = 'JARVIS (สั่งงานคอม)';   f = 'install_jarvis.ps1';  url = 'http://127.0.0.1:8766/health' },
  @{ n = 'JARVIS Desktop (ไมค์คอม)'; f = 'install_desktop.ps1'; url = $null }
)
$i = 0
foreach ($s in $steps) {
  $i++
  Write-Host ""
  Write-Host "################ [$i/$($steps.Count)] $($s.n) ################" -ForegroundColor Magenta
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot $s.f)
  if ($LASTEXITCODE -ne 0) { Write-Host "  !! $($s.n) ติดตั้งไม่ครบ — ทำขั้นต่อไปก่อน แล้วค่อยรันไฟล์นี้ซ้ำ" -ForegroundColor Yellow }
}

# ---------------------------------------------------------------- สรุป
Write-Host ""
Write-Host "################ ตรวจสถานะ ################" -ForegroundColor Magenta
foreach ($s in $steps) {
  $ok = $false
  if (-not $s.url) {             # JARVIS Desktop ไม่มีพอร์ต → ดูว่าโปรแกรมเปิดอยู่ไหม
    $pw = Join-Path $env:LOCALAPPDATA 'JarvisDesktop\venv\Scripts\pythonw.exe'
    $ok = [bool](Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $pw })
    if ($ok) { Write-Host "  ✓ $($s.n)" -ForegroundColor Green } else { Write-Host "  ✗ $($s.n) ยังไม่เปิด (ดับเบิลคลิก เปิดJARVISDesktop.bat)" -ForegroundColor Yellow }
    continue
  }
  for ($t = 0; $t -lt 20 -and -not $ok; $t++) {
    try { Invoke-RestMethod $s.url -TimeoutSec 3 | Out-Null; $ok = $true } catch { Start-Sleep -Seconds 3 }
  }
  if ($ok) { Write-Host "  ✓ $($s.n)" -ForegroundColor Green } else { Write-Host "  ✗ $($s.n) ยังไม่ตอบ (Whisper ครั้งแรกโหลดโมเดลนาน — รอสักครู่)" -ForegroundColor Yellow }
}

$TokFile = Join-Path $env:LOCALAPPDATA 'JarvisServer\jarvis_token.txt'
$Token = if (Test-Path $TokFile) { (Get-Content $TokFile -Raw).Trim() } else { '(ยังไม่มี)' }
$tsip = $null
$ts = Get-Command tailscale -ErrorAction SilentlyContinue
if (-not $ts -and (Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) { $ts = "$env:ProgramFiles\Tailscale\tailscale.exe" }
if ($ts) { $tsip = (& $ts ip -4 2>$null) | Where-Object { $_ -match '^100\.' } | Select-Object -First 1 }
$lan = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -match '^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)' -and $_.InterfaceAlias -notmatch 'vEthernet|Loopback|VirtualBox|VMware|WSL' } |
  Select-Object -ExpandProperty IPAddress -First 1
$urls = (@($tsip, $lan) | Where-Object { $_ }) | ForEach-Object { "http://${_}:8766" }

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  ที่อยู่คอม:  $($urls -join ',')" -ForegroundColor Yellow
Write-Host "  รหัส:       $Token" -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "บนมือถือ: ตั้งค่า → ◈ JARVIS · คอมพิวเตอร์ → 🖥️ เชื่อมคอม → ใส่ที่อยู่ + รหัสข้างบน"
Write-Host "แอปจะหา Ollama + Whisper บนคอมนี้แล้วตั้งค่าให้เองทั้งหมด (คอมปิด → สลับไป NanoGPT)"
Write-Host ""
Write-Host "เลือกโมเดลที่เก่งไทยที่สุดบนเครื่องนี้ (ไม่บังคับ):" -ForegroundColor White
$root = Split-Path $PSScriptRoot
Write-Host "  สมอง AI (คำสั่งภาษาไทย 26 ประโยค):"
Write-Host "    cd `"$root`""
Write-Host "    & `"$env:LOCALAPPDATA\JarvisServer\venv\Scripts\python.exe`" windows\model_check.py" -ForegroundColor Yellow
Write-Host "  ถอดเสียง (อัดเสียงตาม --sentences ก่อน):"
Write-Host "    & `"$env:LOCALAPPDATA\WhisperServer\venv\Scripts\python.exe`" windows\stt_check.py --sentences" -ForegroundColor Yellow
Read-Host "กด Enter เพื่อปิด"
