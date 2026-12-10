# ผู้ช่วย AI — แอป Android (APK)

- `huawei-ai-bot/` สมองบอท (Python) — ตัวเดียวกับที่ใช้ใน Termux + โหมดแอป (`android_shim.py`)
- `aibot-app/` แอป Android (Kotlin + Chaquopy ฝัง Python)
  - คุมจอด้วย Accessibility (ไม่ต้องใช้ ADB/Termux), อ่าน/ตอบแจ้งเตือนโดยตรง, ไมค์/ลำโพงของแอป
  - โค้ดบอทถูกแตกไปไว้ในที่เขียนได้ → ระบบซ่อมตัวเอง (self_heal) แก้โค้ด รันเทสต์ในโปรเซสแยก แล้วรีสตาร์ทเองได้

## สร้าง APK
- Linux/WSL: `bash aibot-app/build_apk.sh` (ดาวน์โหลด JDK/Android SDK/Gradle ให้เอง)
- หรือ GitHub: อัปโหลดทั้งโฟลเดอร์นี้ขึ้น repo → แท็บ Actions → Build APK → ดาวน์โหลด artifact

## ◈ โหมด JARVIS (ค่าเริ่มต้น)
- **บุคลิก**: สุภาพ ฉลาด เรียกผู้ใช้ว่า "บอส" — ปิดได้ในตั้งค่า (`PERSONA=friend` = เพื่อนสนิทแบบเดิม)
- **ฉากบูต**: เปิดแอปจากไอคอน → แกน arc reactor + "SYSTEMS ONLINE" แล้วทักทายด้วยเสียง (แบต · นัดถัดไป · สถานะคอม) ไม่บ่อยกว่าชั่วโมงละครั้ง (`BOOT_ANIM=0` ปิด)
- **คอมเป็นเซิร์ฟเวอร์** (`huawei-ai-bot/windows/`):
  1. บนคอม Windows ดับเบิลคลิก `ติดตั้งJARVIS.bat` → ได้ที่อยู่ (`http://IP:8766`) + รหัส และเปิดเองทุกครั้งที่เปิดคอม
  2. ในแอป: ตั้งค่า → ◈ JARVIS · คอมพิวเตอร์ → 🖥️ เชื่อมคอม → ใส่ที่อยู่ + รหัส (Termux: `bash set_pc.sh <รหัส> <IP>`)
  3. สั่งได้เลย: "เปิด chrome บนคอม" · "เสียงคอม 30" · "เพลงถัดไปบนคอม" · "แคปหน้าจอคอม" · "ล็อกคอม" · "ปิดคอม" (ถามยืนยันก่อน)
  4. หน้า HUD บนเว็บ: `http://localhost:8766` บนคอม หรือที่อยู่เดียวกันจากเบราว์เซอร์มือถือ
  - ความปลอดภัย: ทุกคำสั่งต้องมีรหัส · เปิด Firewall เฉพาะเครือข่ายส่วนตัว + Tailscale · ไม่มีคำสั่ง shell อิสระ · ปิด/รีสตาร์ทต้องยืนยัน

## 🖥️ คอมเป็นเวิร์กสเตชัน (สมอง + ถอดเสียง + สั่งงาน) — แนะนำ
ออกแบบสำหรับ RTX 5060 Ti 16GB ที่เปิดเกือบตลอด · คอมปิด → สลับไป NanoGPT ให้เอง

| งาน | ตัวหลัก (บนคอม) | ทางเลือก | ตอนคอมปิด |
|---|---|---|---|
| สมอง AI | Ollama `qwen3.5:9b` | `gemma4:12b` | NanoGPT (`LLM_FALLBACK=cloud`) |
| ถอดเสียงไทย | Thonburian Whisper large-v3 | Typhoon Whisper turbo / large-v3 | NanoGPT Whisper (`STT_PROVIDER=auto`) |
| สั่งงานคอม | JARVIS (พอร์ต 8766) | — | — |

1. บนคอม: โหลด repo เป็น ZIP → แตกไฟล์ (เช่น `C:\JARVIS`) → ดับเบิลคลิก `huawei-ai-bot/windows/ติดตั้งทั้งหมด.bat` (Ollama → Whisper → JARVIS) จบแล้วได้ที่อยู่ + รหัสชุดเดียว
2. ในแอป: ตั้งค่า → ◈ JARVIS · คอมพิวเตอร์ → 🖥️ เชื่อมคอม → แอปหา Ollama + Whisper บนคอมแล้วตั้งค่าให้เอง
   (ยังไม่มีคีย์คลาวด์ → ถามคีย์ NanoGPT ไว้ใช้ตอนคอมปิด) · Termux: `bash set_pc.sh <รหัส> <IP>`
3. เลือกโมเดลที่เก่งไทยที่สุดบนเครื่องคุณ (ไม่บังคับ):
   - `"%LOCALAPPDATA%\JarvisServer\venv\Scripts\python.exe" windows\model_check.py` — 26 คำสั่งไทยจริง × ทุกโมเดลใน Ollama → ตาราง ถูก/เร็ว + ตัวที่แนะนำ
   - `"%LOCALAPPDATA%\WhisperServer\venv\Scripts\python.exe" windows\stt_check.py --sentences` แล้วอัดเสียงตาม → `"%LOCALAPPDATA%\WhisperServer\venv\Scripts\python.exe" windows\stt_check.py <โฟลเดอร์>` เทียบ CER + ความเร็ว
