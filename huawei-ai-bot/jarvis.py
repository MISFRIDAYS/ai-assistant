"""โหมด JARVIS: คำทักทายตอนเปิดแอป (ฉากบูต) + ข้อมูลสถานะสำหรับหน้า HUD

greeting() สรุปสั้นๆ แบบผู้ช่วยมืออาชีพ: ทักตามช่วงเวลา · แบต/อุณหภูมิ · นัดหรือการเตือนถัดไป · สถานะคอม
ทุกส่วนดึงแบบ "ได้ก็ใส่ ไม่ได้ก็ข้าม" และจำกัดเวลา — ห้ามทำให้การเปิดแอปช้า
"""
import json
import os
import threading
import time

import config


def _now():
    import agent
    return agent.now_local()


def salute():
    return "บอส" if config.PERSONA == "jarvis" else ""


def _pol():
    return "ค่ะ" if config.BOT_GENDER == "female" else "ครับ"


def hello(hour):
    if 5 <= hour < 12:
        g = "อรุณสวัสดิ์"
    elif 12 <= hour < 17:
        g = "สวัสดีตอนบ่าย"
    elif 17 <= hour < 22:
        g = "สวัสดีตอนค่ำ"
    else:
        g = "ดึกแล้วนะ"
    s = salute()
    return f"{g}{_pol()}{s}" if s else f"{g}{_pol()}"


def _battery():
    """(เปอร์เซ็นต์, ชาร์จอยู่ไหม, อุณหภูมิ) หรือ None"""
    import phone_tools
    try:
        d = json.loads(phone_tools.battery_status({}, None))
    except (ValueError, TypeError, Exception):  # noqa: BLE001
        return None
    pct = d.get("percentage")
    if pct is None:
        return None
    plugged = str(d.get("plugged", "")).upper() not in ("", "UNPLUGGED", "NONE") or d.get("status") == "CHARGING"
    return int(pct), plugged, d.get("temperature")


def battery_line(b):
    if not b:
        return ""
    pct, plugged, temp = b
    s = f"แบตเตอรี่ {pct}%"
    if plugged:
        s += " กำลังชาร์จ"
    elif pct <= 20:
        s += " ค่อนข้างต่ำ แนะนำให้ชาร์จ"
    if temp is not None and float(temp) >= 40:
        s += f" เครื่องร้อน {float(temp):.0f} องศา"
    return s


def _next_reminder(now_ts=None):
    """การเตือน/งานที่ตั้งไว้ถัดไป → (epoch, ข้อความ) หรือ None"""
    try:
        import bot
        items = bot._load_reminders()
    except Exception:  # noqa: BLE001
        return None
    now_ts = now_ts or time.time()
    future = sorted((r for r in items if r.get("due", 0) >= now_ts), key=lambda r: r["due"])
    if not future:
        return None
    return future[0]["due"], future[0].get("text", "")


def reminder_line(r, now_ts=None):
    if not r:
        return ""
    due, text = r
    mins = int((due - (now_ts or time.time())) // 60)
    if mins < 60:
        when = f"อีก {max(1, mins)} นาที"
    elif mins < 24 * 60:
        when = "เวลา " + time.strftime("%H:%M", time.gmtime(due + config.TIMEZONE_OFFSET_HOURS * 3600))
    else:
        return ""
    return f"งานถัดไป {when}: {text}"


def _agenda():
    try:
        import proactive
        a = proactive.agenda_line(0)
        return (a or "").replace("📅", "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _pc():
    """None = ไม่ได้ตั้งค่าคอม · False = ต่อไม่ได้ · dict = สถานะคอม"""
    import pc_tools
    if not pc_tools.enabled():
        return None
    try:
        return pc_tools.call("GET", "/api/status", timeout=2.5)
    except pc_tools.PcError:
        return False


def pc_line(st):
    if st is None:
        return ""
    if st is False:
        return "ยังเชื่อมต่อคอมไม่ได้"
    if getattr(config, "DESKTOP", False):
        s = f"ซีพียู {st.get('cpu', '?')}% แรม {st.get('ram', '?')}%"
        b = st.get("battery")
        if isinstance(b, dict) and b.get("percent") is not None:
            s += f" แบต {b['percent']}%"
        return s
    s = f"คอมออนไลน์ ซีพียู {st.get('cpu', '?')}%"
    if (st.get("cpu") or 0) >= 85:
        s += " ทำงานหนักอยู่"
    return s


def _gather(budget=3.0):
    """ดึงข้อมูลพร้อมกัน (จำกัดเวลารวม) — ส่วนไหนช้าก็ข้ามไป"""
    out = {}

    def run(k, fn):
        try:
            out[k] = fn()
        except Exception:  # noqa: BLE001
            pass
    jobs = (("rem", _next_reminder), ("agenda", _agenda), ("pc", _pc))
    if not getattr(config, "DESKTOP", False):        # คอม: แบตอยู่ในสถานะคอมแล้ว
        jobs = (("bat", _battery),) + jobs
    ths = [threading.Thread(target=run, args=(k, fn), daemon=True) for k, fn in jobs]
    for t in ths:
        t.start()
    end = time.time() + budget
    for t in ths:
        t.join(max(0.0, end - time.time()))
    return out


def greeting(data=None, hour=None):
    """ข้อความทักทายตอนเปิดแอป (พูดออกเสียงได้) — data/hour ใส่เองได้ (ใช้ในเทสต์)"""
    d = _gather() if data is None else data
    h = _now().hour if hour is None else hour
    parts = [f"{hello(h)} ระบบทั้งหมดพร้อมทำงาน"]
    for line in (battery_line(d.get("bat")), d.get("agenda") or reminder_line(d.get("rem")), pc_line(d.get("pc"))):
        if line:
            parts.append(line)
    s = salute()
    parts.append("วันนี้ให้ช่วยอะไรดี" + _pol() + s)
    return " ".join(parts)


def _brain_check(timeout):
    """สมอง AI: (ชื่อที่โชว์, True/False/None) · None = คลาวด์ (ไม่ต้องเช็ก)"""
    prov = config.LLM_PROVIDER
    if prov == "ollama" and config.OLLAMA_URL:
        import ollama_client
        try:
            ok, _ = ollama_client.ping(timeout=timeout)
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            return f"OLLAMA {config.OLLAMA_MODEL}", True
        fb = config.LLM_FALLBACK
        return (f"OLLAMA ✗ → {'NANOGPT' if fb == 'cloud' else fb.upper()}", False) if fb and fb != "none" \
            else ("OLLAMA", False)
    return ("NANOGPT" if prov == "cloud" else prov.upper()), None


def _voice_check(timeout):
    """ถอดเสียงบนคอม (Whisper): True/False · ไม่ได้ตั้ง → None"""
    if not config.LOCAL_STT_URL:
        return None
    import requests
    for u in [x.strip().rstrip("/") for x in config.LOCAL_STT_URL.split(",") if x.strip()]:
        try:
            if requests.get(u + "/health", timeout=timeout).status_code == 200:
                return True
        except requests.RequestException:
            continue
    return False


def boot_status(timeout=2.5):
    """สถานะสำหรับฉากบูต (โชว์ ✓/✗): สมอง (Ollama) · เสียง (Whisper) · คอม (JARVIS) — เช็กพร้อมกัน"""
    import pc_tools
    res = {"pc": None, "brain": None, "brain_name": config.LLM_PROVIDER.upper(), "voice": None}

    def pc():
        res["pc"] = pc_tools.online(timeout) if pc_tools.enabled() else None

    def brain():
        res["brain_name"], res["brain"] = _brain_check(timeout)

    def voice():
        res["voice"] = _voice_check(timeout)

    def tablet():
        res["tablet"] = pc_tools.tablet_online(timeout)

    fns = (pc, brain, voice) + ((tablet,) if getattr(config, "DESKTOP", False) else ())
    ts = [threading.Thread(target=f, daemon=True) for f in fns]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout + 0.5)
    res.update(persona=config.PERSONA, name=config.BOT_NAME)
    return res


_last = [0.0]


def _stamp_path():
    return os.path.join(config.DATA_DIR, "boot_greet.ts")


def should_greet(now_ts=None):
    """ทักทายออกเสียงได้ไม่บ่อยกว่า BOOT_GREET_MIN นาที (จำข้ามการเปิดแอปใหม่)"""
    if not config.BOOT_ANIM:
        return False
    now_ts = now_ts or time.time()
    last = _last[0]
    try:
        with open(_stamp_path()) as f:
            last = max(last, float(f.read().strip() or 0))
    except (OSError, ValueError):
        pass
    if now_ts - last < config.BOOT_GREET_MIN * 60:
        return False
    _last[0] = now_ts
    try:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        with open(_stamp_path(), "w") as f:
            f.write(str(now_ts))
    except OSError:
        pass
    return True
