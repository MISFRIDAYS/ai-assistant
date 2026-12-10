# ติดตั้ง JARVIS บนคอม — ให้มือถือสั่งงานคอมได้ (เปิดโปรแกรม เพลง เสียง ล็อก/ปิดเครื่อง) + หน้า HUD บนเว็บ
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Port = 8766
$Dir  = Join-Path $env:LOCALAPPDATA 'JarvisServer'
$Venv = Join-Path $Dir 'venv'
$Py   = Join-Path $Venv 'Scripts\python.exe'
$PyW  = Join-Path $Venv 'Scripts\pythonw.exe'

function Step($n, $t) { Write-Host ""; Write-Host "[$n/6] $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Fail($t) { Write-Host "  XX  $t" -ForegroundColor Red; Read-Host "กด Enter เพื่อปิด"; exit 1 }

Write-Host "=== ◈ ติดตั้ง J.A.R.V.I.S สำหรับผู้ช่วย AI ===" -ForegroundColor Cyan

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

# ---------------------------------------------------------------- 2) ไฟล์ + ไลบรารี
Step 2 "คัดลอกไฟล์และติดตั้งไลบรารี (เล็กๆ ไม่ถึง 1 นาที)"
New-Item -ItemType Directory -Force -Path (Join-Path $Dir 'hud') | Out-Null
Copy-Item -Force (Join-Path $PSScriptRoot 'jarvis_server.py') $Dir
Copy-Item -Force (Join-Path $PSScriptRoot 'hud\index.html') (Join-Path $Dir 'hud')
if (-not (Test-Path $Py)) { & $base -m venv $Venv }
if (-not (Test-Path $Py)) { Fail "สร้าง venv ไม่สำเร็จ" }
& $Py -m pip install --upgrade pip --quiet
& $Py -m pip install --upgrade fastapi "uvicorn[standard]" psutil pillow requests   # requests: ให้ model_check.py ใช้ได้
if ($LASTEXITCODE -ne 0) { Fail "ติดตั้งไลบรารีไม่สำเร็จ — เช็คอินเทอร์เน็ตแล้วรันใหม่" }
Ok "ติดตั้งเสร็จ"

# ---------------------------------------------------------------- 3) รหัส
Step 3 "สร้างรหัสสำหรับมือถือ"
$TokFile = Join-Path $Dir 'jarvis_token.txt'
if (-not (Test-Path $TokFile) -or -not (Get-Content $TokFile -Raw).Trim()) {
  & $Py -c "import secrets;open(r'$TokFile','w').write(secrets.token_hex(4))"
}
$Token = (Get-Content $TokFile -Raw).Trim()
Ok "รหัส: $Token  (เก็บไว้ที่ $TokFile — ลบไฟล์แล้วรันใหม่ = เปลี่ยนรหัส)"

# ---------------------------------------------------------------- 4) Firewall
Step 4 "เปิด Firewall พอร์ต $Port (เฉพาะเครือข่ายในบ้าน + Tailscale)"
$rule = 'JARVIS (มือถือ AI)'
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Private,Domain | Out-Null
}
$rule2 = 'JARVIS (Tailscale)'
if (-not (Get-NetFirewallRule -DisplayName $rule2 -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule2 -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
    -RemoteAddress 100.64.0.0/10 -Profile Any | Out-Null
}
Ok "อนุญาตพอร์ต $Port แล้ว"
$pub = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue |
  Where-Object { $_.NetworkCategory -eq 'Public' -and $_.InterfaceAlias -notmatch 'Tailscale' })
foreach ($n in $pub) {
  Warn "เครือข่าย '$($n.Name)' ตั้งเป็น 'สาธารณะ' — มือถือจะต่อเข้ามาไม่ได้"
  $a = Read-Host "  ถ้าเป็นเครือข่ายในบ้าน เปลี่ยนเป็น 'ส่วนตัว' ไหม? [Y/n]"
  if ($a -notmatch '^[nN]') {
    try { Set-NetConnectionProfile -InterfaceIndex $n.InterfaceIndex -NetworkCategory Private -ErrorAction Stop
          Ok "เปลี่ยน '$($n.Name)' เป็นส่วนตัวแล้ว" }
    catch { Warn "เปลี่ยนไม่ได้: $($_.Exception.Message)" }
  }
}

# ---------------------------------------------------------------- 5) เปิดเองตอนเปิดคอม
Step 5 "ตั้งให้เปิดเองทุกครั้งที่เข้าสู่ระบบ Windows"
$task = 'JARVIS สำหรับผู้ช่วย AI'
Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
$act = New-ScheduledTaskAction -Execute $PyW -Argument "`"$Dir\jarvis_server.py`"" -WorkingDirectory $Dir
$trg = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
# RunLevel Limited + ผู้ใช้ที่ล็อกอินอยู่ → สั่งเปิดโปรแกรม/กดปุ่มบนหน้าจอของผู้ใช้ได้
Register-ScheduledTask -TaskName $task -Action $act -Trigger $trg -Settings $set -RunLevel Limited `
  -User "$env:USERDOMAIN\$env:USERNAME" | Out-Null
Get-Process -Name pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $PyW } | Stop-Process -Force
Start-ScheduledTask -TaskName $task
$h = $null
for ($i = 0; $i -lt 30; $i++) {
  Start-Sleep -Seconds 1
  try { $h = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2; if ($h.ok) { break } } catch {}
}
if ($h -and $h.ok) { Ok "JARVIS ทำงานแล้ว" } else { Warn "ยังไม่ตอบ — ดูบันทึกที่ $Dir\jarvis_server.log" }

# ---------------------------------------------------------------- 6) ที่อยู่ + รหัส
Step 6 "ตั้งค่าเสร็จ"
$tsip = $null
$ts = Get-Command tailscale -ErrorAction SilentlyContinue
if (-not $ts -and (Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) { $ts = "$env:ProgramFiles\Tailscale\tailscale.exe" }
if ($ts) { $tsip = (& $ts ip -4 2>$null) | Where-Object { $_ -match '^100\.' } | Select-Object -First 1 }
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -match '^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)' -and $_.InterfaceAlias -notmatch 'vEthernet|Loopback|VirtualBox|VMware|WSL' } |
  Select-Object -ExpandProperty IPAddress
$lan = $ips | Select-Object -First 1
$urls = (@($tsip, $lan) | Where-Object { $_ }) | ForEach-Object { "http://${_}:$Port" }
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  ที่อยู่คอม:  $($urls -join ',')" -ForegroundColor Yellow
Write-Host "  รหัส:       $Token" -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "บนมือถือ (แอปผู้ช่วย): ตั้งค่า → ◈ JARVIS · คอมพิวเตอร์ → 🖥️ เชื่อมคอม → ใส่ที่อยู่ + รหัสข้างบน"
Write-Host "แล้วลองพูด: 'เปิด chrome บนคอม' · 'เสียงคอม 30' · 'ล็อกคอม'"
Write-Host "หน้า HUD: เปิดเบราว์เซอร์ที่ http://localhost:$Port (หรือที่อยู่ข้างบนจากมือถือ)"
Write-Host "(มือถือกับคอมต้องต่อ Wi-Fi วงเดียวกัน หรือเปิด Tailscale ทั้งสองเครื่อง)"
Start-Process "http://localhost:$Port/#$Token"
if (-not $env:JARVIS_ALL) { Read-Host "กด Enter เพื่อปิด" }   # ติดตั้งทั้งหมด: ไม่ต้องหยุดรอ
