# ติดตั้ง JARVIS Desktop — คุยกับ JARVIS ผ่านไมค์คอม ตอบเป็นเสียง คุมคอมได้ทั้งเครื่อง (งานเสี่ยงถามก่อนเสมอ)
#   ไอคอนถาดข้างนาฬิกา + HUD ลอยมุมขวาล่าง · เปิดเองทุกครั้งที่เข้าสู่ระบบ Windows
#   ใช้สมอง Ollama + ถอดเสียง Whisper บนเครื่องนี้ (ติดตั้งด้วย ติดตั้งทั้งหมด.bat) · ใช้ร่วมกับ JARVIS บนแท็บเล็ต
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Home2 = Join-Path $env:LOCALAPPDATA 'JarvisDesktop'
$App   = Join-Path $Home2 'app'
$Venv  = Join-Path $Home2 'venv'
$Py    = Join-Path $Venv 'Scripts\python.exe'
$PyW   = Join-Path $Venv 'Scripts\pythonw.exe'
$Src   = Split-Path $PSScriptRoot          # โฟลเดอร์ huawei-ai-bot
$Srv   = Join-Path $env:LOCALAPPDATA 'JarvisServer'
$Task  = 'Desktop JARVIS (ไมค์คอม)'

function Step($n, $t) { Write-Host ""; Write-Host "[$n/7] $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Fail($t) { Write-Host "  XX  $t" -ForegroundColor Red; if (-not $env:JARVIS_ALL) { Read-Host "กด Enter เพื่อปิด" }; exit 1 }

Write-Host "=== ◈ ติดตั้ง J.A.R.V.I.S Desktop (คุยผ่านไมค์คอม) ===" -ForegroundColor Cyan

# ---------------------------------------------------------------- 1) Python
Step 1 "Python 3.12"
function Find-Python {
  foreach ($p in @("$env:ProgramFiles\Python312\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe")) {
    if (Test-Path $p) { return $p }
  }
  $l = Get-Command py -ErrorAction SilentlyContinue
  if ($l) { $p = (& py -3.12 -c "import sys;print(sys.executable)" 2>$null); if ($p -and (Test-Path $p)) { return $p } }
  return $null
}
$base = Find-Python
if (-not $base) {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Fail "ไม่พบ winget — ติดตั้ง Python 3.12 เองจาก python.org แล้วรันใหม่" }
  winget install -e --id Python.Python.3.12 --scope machine --accept-source-agreements --accept-package-agreements
  $base = Find-Python
}
if (-not $base) { Fail "ติดตั้ง Python ไม่สำเร็จ — ติดตั้งเองจาก python.org (เลือก 3.12) แล้วรันใหม่" }
Ok "Python: $base"

# ---------------------------------------------------------------- 2) ไฟล์โปรแกรม
Step 2 "คัดลอกโปรแกรมไปที่ $App"
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $PyW } | Stop-Process -Force
New-Item -ItemType Directory -Force -Path $App, (Join-Path $Home2 'data') | Out-Null
robocopy $Src $App /MIR /NFL /NDL /NJH /NJS /NP /XD data tests windows __pycache__ export .git /XF .env *.pyc | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "คัดลอกไฟล์ไม่สำเร็จ (robocopy $LASTEXITCODE)" }
if (-not (Test-Path (Join-Path $App 'desktop\app.py'))) { Fail "ไม่พบ desktop\app.py ในโฟลเดอร์ต้นทาง $Src" }
Ok "คัดลอกแล้ว"

# ---------------------------------------------------------------- 3) ไลบรารี
Step 3 "ติดตั้งไลบรารี (ไมค์ ลำโพง ไอคอนถาด เสียง) ~1-2 นาที"
if (-not (Test-Path $Py)) { & $base -m venv $Venv }
if (-not (Test-Path $Py)) { Fail "สร้าง venv ไม่สำเร็จ" }
& $Py -m pip install --upgrade pip --quiet
& $Py -m pip install --upgrade sounddevice numpy pystray pillow requests imageio-ffmpeg edge-tts gTTS
if ($LASTEXITCODE -ne 0) { Fail "ติดตั้งไลบรารีไม่สำเร็จ — เช็คอินเทอร์เน็ตแล้วรันใหม่" }
& $Py -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) { Fail "Python นี้ไม่มี tkinter (ใช้วาด HUD) — ติดตั้ง Python 3.12 จาก python.org แบบติ๊ก tcl/tk" }
Ok "ติดตั้งเสร็จ"

# ---------------------------------------------------------------- 4) เซิร์ฟเวอร์ JARVIS (มือ/ตาของ JARVIS บนคอม)
Step 4 "อัปเดตเซิร์ฟเวอร์ JARVIS (เมาส์ คีย์บอร์ด หน้าต่าง หน้าจอ แท็บเล็ต)"
if (Test-Path (Join-Path $Srv 'venv\Scripts\python.exe')) {
  Copy-Item -Force (Join-Path $PSScriptRoot 'jarvis_server.py') $Srv
  New-Item -ItemType Directory -Force -Path (Join-Path $Srv 'hud') | Out-Null
  Copy-Item -Force (Join-Path $PSScriptRoot 'hud\index.html') (Join-Path $Srv 'hud')
  $st = Get-ScheduledTask -TaskName 'JARVIS*' -ErrorAction SilentlyContinue
  $sw = Join-Path $Srv 'venv\Scripts\pythonw.exe'
  Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $sw } | Stop-Process -Force
  if ($st) { $st | Enable-ScheduledTask | Out-Null; $st | Start-ScheduledTask }
  Ok "อัปเดตแล้ว"
} else {
  Warn "ยังไม่มีเซิร์ฟเวอร์ JARVIS → ติดตั้งให้ก่อน"
  $env:JARVIS_ALL = '1'
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install_jarvis.ps1')
}
$ok = $false
for ($i = 0; $i -lt 20 -and -not $ok; $i++) {
  try { $ok = (Invoke-RestMethod 'http://127.0.0.1:8766/health' -TimeoutSec 2).ok } catch { Start-Sleep 1 }
}
if ($ok) { Ok "เซิร์ฟเวอร์ JARVIS ตอบแล้ว" } else { Warn "เซิร์ฟเวอร์ JARVIS ยังไม่ตอบ — คุยได้ แต่สั่งคอมไม่ได้จนกว่าจะเปิด (เปิดJARVIS.bat)" }

# ---------------------------------------------------------------- 5) สิทธิ์ไมค์ + คีย์สำรอง
Step 5 "สิทธิ์ไมค์ของ Windows"
$cs = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone'
$all = (Get-ItemProperty $cs -Name Value -ErrorAction SilentlyContinue).Value
$np  = (Get-ItemProperty "$cs\NonPackaged" -Name Value -ErrorAction SilentlyContinue).Value
$sys = (Get-ItemProperty ($cs -replace '^HKCU:', 'HKLM:') -Name Value -ErrorAction SilentlyContinue).Value
if ($all -eq 'Deny' -or $np -eq 'Deny' -or $sys -eq 'Deny') {
  Warn "Windows ปิดไมค์ของโปรแกรมเดสก์ท็อปไว้ → เปิดหน้าตั้งค่าให้แล้ว:"
  Warn "  เปิด 'Microphone access' และ 'Let desktop apps access your microphone' แล้วกลับมากด Enter"
  Start-Process 'ms-settings:privacy-microphone'
  if (-not $env:JARVIS_ALL) { Read-Host "กด Enter เมื่อเปิดแล้ว" } else { Start-Sleep 15 }
} else { Ok "โปรแกรมเดสก์ท็อปใช้ไมค์ได้" }

$Env = Join-Path $Home2 '.env'
if (-not (Test-Path $Env)) {
  @("# ตั้งค่า JARVIS Desktop (แก้แล้วกด 'เริ่มใหม่' ที่ไอคอนถาด)",
    "# MIC_DEVICE=         (เลข/ชื่อไมค์ ถ้าไม่ใช่ไมค์หลักของ Windows)",
    "# SPEAKER_DEVICE=     (เลข/ชื่อลำโพง)",
    "# JARVIS_HOTKEY=ctrl+alt+j",
    "# VOICE_FX=1          (0 = เสียงปกติไม่มีเอฟเฟกต์)",
    "# OLLAMA_MODEL=qwen3.5:9b") | Set-Content -Encoding UTF8 $Env
}
if (-not (Select-String -Path $Env -Pattern '^CLOUD_API_KEY=' -Quiet)) {
  Write-Host "  คีย์ NanoGPT (สำรองตอน Ollama/การ์ดจอไม่ว่าง) — ใช้คีย์เดียวกับแท็บเล็ตได้ · กด Enter ข้ามได้" -ForegroundColor White
  $k = Read-Host "  CLOUD_API_KEY"
  if ($k.Trim()) {
    Add-Content -Encoding UTF8 $Env "CLOUD_API_KEY=$($k.Trim())"
    Add-Content -Encoding UTF8 $Env "CLOUD_BASE_URL=https://nano-gpt.com/api/v1"
    Add-Content -Encoding UTF8 $Env "LLM_FALLBACK=cloud"
    Ok "บันทึกคีย์สำรองแล้ว"
  }
}

# ---------------------------------------------------------------- 6) ตรวจระบบ
Step 6 "ตรวจไมค์ ลำโพง สมอง เสียง"
Push-Location $App
& $Py -m desktop.app --check
$micOk = ($LASTEXITCODE -eq 0)
& $Py -c "from desktop.overlay import icon_image; icon_image(256).save(r'$Home2\jarvis.ico', sizes=[(16,16),(32,32),(48,48),(256,256)])"
Pop-Location
if ($micOk) { Ok "ไมค์ใช้ได้" } else { Warn "ยังเปิดไมค์ไม่ได้ — เช็กว่าเสียบไมค์แล้ว และเปิดสิทธิ์ไมค์ตามขั้นที่ 5" }

# ---------------------------------------------------------------- 7) เปิดเองตอนเข้าสู่ระบบ + ทางลัด
Step 7 "ตั้งให้เปิดเองทุกครั้งที่เข้าสู่ระบบ + ไอคอนบนเดสก์ท็อป"
Unregister-ScheduledTask -TaskName $Task -Confirm:$false -ErrorAction SilentlyContinue
$act = New-ScheduledTaskAction -Execute $PyW -Argument "-m desktop.app" -WorkingDirectory $App
$trg = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$trg.Delay = 'PT20S'                       # รอ Ollama/Whisper/JARVIS เปิดก่อน
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
# โหมดผู้ใช้ (ไม่ใช่ Administrator) — ต้องใช้หน้าจอ ไมค์ ลำโพงของผู้ใช้ที่ล็อกอินอยู่
Register-ScheduledTask -TaskName $Task -Action $act -Trigger $trg -Settings $set -RunLevel Limited `
  -User "$env:USERDOMAIN\$env:USERNAME" | Out-Null
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'JARVIS.lnk'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($lnk)
$s.TargetPath = $PyW; $s.Arguments = '-m desktop.app'; $s.WorkingDirectory = $App
if (Test-Path "$Home2\jarvis.ico") { $s.IconLocation = "$Home2\jarvis.ico" }
$s.Description = 'J.A.R.V.I.S Desktop'
$s.Save()
Start-ScheduledTask -TaskName $Task
Ok "เปิด JARVIS Desktop แล้ว (ไอคอนแกนพลังงานที่ถาดข้างนาฬิกา)"

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  ◈ JARVIS Desktop พร้อมใช้งาน" -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  เรียก:      'จาร์วิส เปิด chrome'  (หรือกด Ctrl+Alt+J / แตะวง HUD แล้วพูดเลย)"
Write-Host "  คุยต่อ:     ตอบแล้วฟังต่ออีก 15 วิ ไม่ต้องเรียกชื่อซ้ำ · พูดแทรกได้ · 'พอแล้ว' = จบ"
Write-Host "  มองจอ:      'จาร์วิส ดูจอแล้วกดปุ่มดาวน์โหลดให้หน่อย'"
Write-Host "  แท็บเล็ต:   'จาร์วิส ส่งไลน์หาแม่ว่ากินข้าวยัง'  (แท็บเล็ตทำให้ ต้องเชื่อมคอมไว้)"
Write-Host "  งานเสี่ยง (ลบไฟล์ รันคำสั่ง ติดตั้ง ปิดเครื่อง) — ถามบอสก่อนทุกครั้ง ตอบ 'ตกลง' หรือกดปุ่มบน HUD"
Write-Host "  ตั้งค่า: $Env   ·   log: $Home2\jarvis_desktop.log"
if (-not $env:JARVIS_ALL) { Read-Host "กด Enter เพื่อปิด" }
