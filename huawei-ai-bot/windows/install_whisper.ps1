# ติดตั้ง Whisper บนคอม ให้แท็บเล็ตส่งเสียงมาถอดเป็นข้อความ (ฟรี ไม่จำกัด)
# สเปกที่ออกแบบไว้: RTX 5060 Ti 16GB — ใช้การ์ดจอร่วมกับ Ollama ได้ (Whisper ~4GB + qwen3.5:9b ~10GB)
# การ์ด RTX 50 ต้องใช้ PyTorch รุ่น CUDA 12.8 ขึ้นไป (รุ่นเก่าจะขึ้น "no kernel image")
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Port = 8765
$Dir  = Join-Path $env:LOCALAPPDATA 'WhisperServer'
$Venv = Join-Path $Dir 'venv'
$Py   = Join-Path $Venv 'Scripts\python.exe'
$PyW  = Join-Path $Venv 'Scripts\pythonw.exe'

function Step($n, $t) { Write-Host ""; Write-Host "[$n/8] $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Fail($t) { Write-Host "  XX  $t" -ForegroundColor Red; Read-Host "กด Enter เพื่อปิด"; exit 1 }

Write-Host "=== ติดตั้ง Whisper (ถอดเสียง) สำหรับผู้ช่วย AI บนแท็บเล็ต ===" -ForegroundColor White

# ---------------------------------------------------------------- 1) Python
Step 1 "ติดตั้ง Python 3.12"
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
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Fail "ไม่พบ winget — ติดตั้ง Python 3.12 เองจาก python.org แล้วรันสคริปต์นี้ใหม่" }
  winget install -e --id Python.Python.3.12 --scope machine --accept-source-agreements --accept-package-agreements
  $base = Find-Python
}
if (-not $base) { Fail "ติดตั้ง Python ไม่สำเร็จ — ติดตั้งเองจาก python.org (เลือก 3.12) แล้วรันใหม่" }
Ok "Python: $base"

# ---------------------------------------------------------------- 2) เลือกโมเดล
Step 2 "เลือกโมเดลถอดเสียง"
Write-Host "  [1] Thonburian Whisper (large-v3 ฝึกภาษาไทยเพิ่ม — แม่นไทยที่สุด) <- แนะนำ"
Write-Host "  [2] Whisper large-v3 ต้นฉบับ (ตัวเดียวกับ Groq)"
Write-Host "  [3] Whisper large-v3-turbo (เร็วสุด กินการ์ดจอน้อย แม่นน้อยกว่าเล็กน้อย)"
Write-Host "  [4] Typhoon Whisper turbo (ทีม Typhoon/SCB10X — ไทยแม่น + เร็ว ~1.6GB)"
Write-Host "  [5] Typhoon Whisper large-v3 (ทีม Typhoon/SCB10X — ตัวใหญ่)"
Write-Host "  ไม่แน่ใจ? เลือก [1] ก่อน แล้วเทียบด้วยเสียงตัวเองภายหลัง: python windows\stt_check.py" -ForegroundColor DarkGray
$c = Read-Host "  เลือก [1]"
$Model = switch ($c) {
  '2' { 'openai/whisper-large-v3' }
  '3' { 'openai/whisper-large-v3-turbo' }
  '4' { 'typhoon-ai/typhoon-whisper-turbo' }
  '5' { 'typhoon-ai/typhoon-whisper-large-v3' }
  default { 'biodatlab/whisper-th-large-v3-combined' }
}
[Environment]::SetEnvironmentVariable('WHISPER_MODEL', $Model, 'User')
[Environment]::SetEnvironmentVariable('WHISPER_PORT', "$Port", 'User')
$env:WHISPER_MODEL = $Model; $env:WHISPER_PORT = "$Port"
Ok "โมเดล: $Model"

# ---------------------------------------------------------------- 3) ไลบรารี
Step 3 "ติดตั้งไลบรารี (PyTorch สำหรับการ์ด RTX 50 ~3GB — ครั้งเดียว)"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
Copy-Item -Force (Join-Path $PSScriptRoot 'whisper_server.py') $Dir
if (-not (Test-Path $Py)) { & $base -m venv $Venv }
if (-not (Test-Path $Py)) { Fail "สร้าง venv ไม่สำเร็จ" }
& $Py -m pip install --upgrade pip --quiet
& $Py -m pip install --upgrade torch --index-url https://download.pytorch.org/whl/cu128
if ($LASTEXITCODE -ne 0) { Fail "ติดตั้ง PyTorch ไม่สำเร็จ — เช็คอินเทอร์เน็ตแล้วรันใหม่" }
& $Py -m pip install --upgrade transformers accelerate fastapi "uvicorn[standard]" python-multipart numpy imageio-ffmpeg huggingface_hub
if ($LASTEXITCODE -ne 0) { Fail "ติดตั้งไลบรารีไม่สำเร็จ — เช็คอินเทอร์เน็ตแล้วรันใหม่" }
Ok "ติดตั้งไลบรารีเสร็จ"

# ---------------------------------------------------------------- 4) ตรวจการ์ดจอ
Step 4 "ตรวจการ์ดจอ"
$gpu = & $Py -c "import torch;print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NONE');import torch as t;t.zeros(1).cuda() if t.cuda.is_available() else None" 2>&1
if ("$gpu" -match 'NONE') { Warn "ไม่พบการ์ดจอ NVIDIA ที่ใช้ได้ — จะรันบน CPU (ช้ากว่ามาก) อัปเดตไดรเวอร์ NVIDIA เป็นรุ่นล่าสุดแล้วรันใหม่" }
elseif ("$gpu" -match 'kernel image|not compatible') { Fail "PyTorch ไม่รองรับการ์ดนี้: $gpu" }
else { Ok "ใช้การ์ดจอ: $gpu" }

# ---------------------------------------------------------------- 5) ดาวน์โหลดโมเดล
Step 5 "ดาวน์โหลดโมเดล $Model (ประมาณ 3GB — ครั้งเดียว)"
& $Py -c "from huggingface_hub import snapshot_download as d; d('$Model', allow_patterns=['*.json','*.safetensors','*.txt','*.model'])"
if ($LASTEXITCODE -ne 0) { Fail "ดาวน์โหลดโมเดลไม่สำเร็จ — รันใหม่ได้ (จะต่อจากเดิม)" }
Ok "โหลดโมเดลเสร็จ"

# ---------------------------------------------------------------- 6) Firewall
Step 6 "เปิด Firewall พอร์ต $Port (เฉพาะเครือข่ายในบ้าน + Tailscale)"
$rule = 'Whisper (แท็บเล็ต AI)'
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Private,Domain | Out-Null
}
$rule2 = 'Whisper (Tailscale)'
if (-not (Get-NetFirewallRule -DisplayName $rule2 -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule2 -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
    -RemoteAddress 100.64.0.0/10 -Profile Any | Out-Null
}
Ok "อนุญาตพอร์ต $Port แล้ว"
# Wi-Fi บ้านที่ Windows ตั้งเป็น "สาธารณะ" → กฎด้านบน (เฉพาะส่วนตัว/โดเมน) ไม่มีผล → แท็บเล็ตต่อไม่ติด
$pub = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue |
  Where-Object { $_.NetworkCategory -eq 'Public' -and $_.InterfaceAlias -notmatch 'Tailscale' })
foreach ($n in $pub) {
  Warn "เครือข่าย '$($n.Name)' ($($n.InterfaceAlias)) ตั้งเป็น 'สาธารณะ' — แท็บเล็ตจะต่อเข้ามาไม่ได้"
  $a = Read-Host "  ถ้าเป็นเครือข่ายในบ้าน เปลี่ยนเป็น 'ส่วนตัว' ไหม? [Y/n]"
  if ($a -notmatch '^[nN]') {
    try { Set-NetConnectionProfile -InterfaceIndex $n.InterfaceIndex -NetworkCategory Private -ErrorAction Stop
          Ok "เปลี่ยน '$($n.Name)' เป็นส่วนตัวแล้ว" }
    catch { Warn "เปลี่ยนไม่ได้: $($_.Exception.Message) — ไปที่ Settings > Network > Wi-Fi > เลือกเครือข่าย > Private" }
  } else { Warn "ไม่เปลี่ยน — ถ้าแท็บเล็ตต่อไม่ติด ให้รันสคริปต์นี้ใหม่แล้วตอบ Y" }
}

# ---------------------------------------------------------------- 7) เปิดเองตอนเปิดคอม
Step 7 "ตั้งให้เปิดเองทุกครั้งที่เข้าสู่ระบบ Windows"
$task = 'Whisper สำหรับแท็บเล็ต AI'
Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
$act = New-ScheduledTaskAction -Execute $PyW -Argument "`"$Dir\whisper_server.py`"" -WorkingDirectory $Dir
$trg = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $task -Action $act -Trigger $trg -Settings $set -RunLevel Limited `
  -User "$env:USERDOMAIN\$env:USERNAME" | Out-Null
Get-Process -Name pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $PyW } | Stop-Process -Force
Start-ScheduledTask -TaskName $task
Write-Host "  กำลังโหลดโมเดลเข้าการ์ดจอ (ครั้งแรกประมาณ 30-90 วินาที)..."
$h = $null
for ($i = 0; $i -lt 180; $i++) {
  Start-Sleep -Seconds 2
  try { $h = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2; if ($h.ok) { break } } catch {}
}
if ($h -and $h.ok) { Ok ("พร้อมแล้ว: {0} บน {1} {2} (ใช้การ์ดจอ {3} GB)" -f $h.model, $h.device, $h.gpu, $h.vram_gb) }
else { Warn "ยังไม่ตอบ — ดูบันทึกที่ $Dir\whisper_server.log" }

# ---------------------------------------------------------------- 8) แสดง IP
Step 8 "ตั้งค่าเสร็จ"
$tsip = $null
$ts = Get-Command tailscale -ErrorAction SilentlyContinue
if (-not $ts -and (Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) { $ts = "$env:ProgramFiles\Tailscale\tailscale.exe" }
if ($ts) { $tsip = (& $ts ip -4 2>$null) | Where-Object { $_ -match '^100\.' } | Select-Object -First 1 }
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.|100\.)' -and $_.InterfaceAlias -notmatch 'vEthernet|Loopback|VirtualBox|VMware|WSL|Tailscale' } |
  Select-Object -ExpandProperty IPAddress
$home_ips = @($ips | Where-Object { $_ -match '^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)' })
if ($home_ips.Count -gt 0) { $ips = $home_ips }
$lan = $ips | Select-Object -First 1
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
if ($tsip) { Write-Host "  IP Tailscale (ใช้ได้ทุกที่):  $tsip" -ForegroundColor Green }
Write-Host "  IP Wi-Fi บ้าน:               $($ips -join '  หรือ  ')" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host ""
$urls = (@($tsip, $lan) | Where-Object { $_ }) | ForEach-Object { "http://${_}:$Port" }
Write-Host "ขั้นต่อไป — บนแท็บเล็ต (แอป Hey AI):"
Write-Host "  ตั้งค่า → 🎤 เสียง → แตะ '💻 คอม' → ใส่:"
Write-Host "    $($urls -join ',')" -ForegroundColor Yellow
Write-Host "  → กด '💾 ใช้การตั้งค่า' แล้วลอง: โปรไฟล์ → บันทึกการทำงาน → '🔊 ทดสอบเสียง'"
Write-Host "  (แท็บเล็ตกับคอมต้องต่อ Wi-Fi วงเดียวกัน หรือเปิด Tailscale ทั้งสองเครื่อง)"
Write-Host "ถ้ายังใช้ผ่าน Termux: cd ~/huawei-ai-bot && bash set_whisper.sh $((@($tsip, $lan) -ne $null) -join ' ')" -ForegroundColor DarkGray
Write-Host ""
Write-Host "Whisper จะเปิดเองทุกครั้งที่เข้าสู่ระบบ Windows ไม่ต้องรันสคริปต์นี้ซ้ำ"
Write-Host "เปลี่ยนโมเดล: รันสคริปต์นี้ใหม่แล้วเลือกเบอร์อื่น"
if (-not $env:JARVIS_ALL) { Read-Host "กด Enter เพื่อปิด" }   # ติดตั้งทั้งหมด: ไม่ต้องหยุดรอ
