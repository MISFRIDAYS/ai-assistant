"""สั่งงานคอม Windows จากมือถือ ผ่านเซิร์ฟเวอร์ JARVIS บนคอม (windows/jarvis_server.py)

ตั้งค่า: PC_SERVER_URL (ใส่ได้หลายที่ คั่นด้วย , เช่น Tailscale + Wi-Fi บ้าน) และ PC_TOKEN (รหัสจากหน้าต่างบนคอม)
ทุกคำขอแนบ header X-Jarvis-Token · ที่อยู่ที่ใช้ได้ล่าสุดจะถูกลองก่อนในครั้งถัดไป
"""
import os
import re
import tempfile

import requests

import config

_active = [0]          # ที่อยู่ที่ต่อได้ล่าสุด → ลองก่อน


class PcError(Exception):
    pass


def enabled():
    return bool(urls())


def urls():
    return [u.strip().rstrip("/") for u in (config.PC_SERVER_URL or "").split(",") if u.strip()]


def _order():
    us = urls()
    i = _active[0] if _active[0] < len(us) else 0
    return us[i:] + us[:i]


def _headers():
    return {"X-Jarvis-Token": config.PC_TOKEN or ""}


def call(method, path, body=None, timeout=None, raw=False):
    """เรียกเซิร์ฟเวอร์บนคอม ลองทีละที่อยู่ คืน dict (หรือ bytes ถ้า raw) · ต่อไม่ได้เลย → PcError"""
    us = _order()
    if not us:
        raise PcError("ยังไม่ได้ตั้งค่าคอม (PC_SERVER_URL) — รัน เปิดJARVIS.bat บนคอม แล้วใส่ที่อยู่ในหน้าตั้งค่า")
    last = None
    for u in us:
        try:
            r = requests.request(method, u + path, json=body, headers=_headers(),
                                 timeout=timeout or config.PC_TIMEOUT)
        except requests.RequestException as e:
            last = e
            continue
        _active[0] = urls().index(u) if u in urls() else 0
        if r.status_code == 401:
            raise PcError("รหัส PC_TOKEN ไม่ตรงกับบนคอม — ดูรหัสในหน้าต่าง JARVIS บนคอมแล้วใส่ใหม่")
        if r.status_code >= 400:
            try:
                msg = r.json().get("error") or r.text
            except ValueError:
                msg = r.text
            raise PcError(str(msg)[:200])
        if raw:
            return r.content
        try:
            return r.json()
        except ValueError:
            return {"ok": True, "text": r.text}
    raise PcError(f"ต่อคอมไม่ได้ (คอมปิดอยู่ หรือยังไม่ได้เปิด JARVIS) — {last.__class__.__name__ if last else ''}")


def online(timeout=2.5):
    """คอมออนไลน์ไหม (ใช้ตอนบูต/ทักทาย) — ไม่โยน error"""
    if not enabled():
        return None
    try:
        return call("GET", "/health", timeout=timeout).get("ok", False)
    except PcError:
        return False


def _res(d, fallback="เรียบร้อย"):
    if isinstance(d, dict):
        return d.get("text") or d.get("message") or fallback
    return fallback


def _wrap(fn):
    def run(a, ctx=None):
        try:
            return fn(a or {}, ctx)
        except PcError as e:
            return f"ERROR: {e}"
    return run


# ---------------------------------------------------------------- เครื่องมือ (ฟังก์ชันย่อย → รวมเป็น pc_do)

def status_text(d):
    parts = [f"CPU {d.get('cpu', '?')}%", f"แรม {d.get('ram', '?')}%"]
    if d.get("disk") is not None:
        parts.append(f"ดิสก์ {d['disk']}%")
    b = d.get("battery")
    if isinstance(b, dict) and b.get("percent") is not None:
        parts.append(f"แบต {b['percent']}%{' (ชาร์จอยู่)' if b.get('plugged') else ''}")
    if d.get("uptime_h") is not None:
        parts.append(f"เปิดมา {d['uptime_h']} ชม.")
    top = d.get("top") or []
    s = f"💻 {d.get('host', 'คอม')}: " + " · ".join(parts)
    if top:
        s += "\nใช้หนักสุด: " + ", ".join(f"{p.get('name')} {p.get('cpu', 0)}%" for p in top[:3])
    return s


# ---------------------------------------------------------------- ตั้งค่าเวิร์กสเตชันครั้งเดียว
OLLAMA_PORT = 11434
WHISPER_PORT = 8765
PREFERRED_MODELS = ("qwen3.5:9b", "gemma4:12b")     # ทดสอบแล้วเรียกเครื่องมือเก่ง + ใส่คู่ Whisper ใน 16GB ได้


def _with_port(url, port):
    """http://100.1.2.3:8766 → http://100.1.2.3:{port} (คงโปรโตคอล + โฮสต์เดิม)"""
    from urllib.parse import urlsplit
    u = urlsplit(url if "//" in url else "http://" + url)
    host = u.hostname or ""
    if ":" in host:                                   # IPv6
        host = f"[{host}]"
    return f"{u.scheme or 'http'}://{host}:{port}"


def pick_model(models, current=""):
    """โมเดลบนคอมที่ควรใช้: ตัวที่ตั้งไว้แล้ว (ถ้ามีบนคอม) → qwen3.5:9b → gemma4:12b → ตัวแรกที่ไม่ใช่ embedding"""
    names = [m for m in models if m]
    if not names:
        return ""
    if current and current in names:
        return current
    for want in PREFERRED_MODELS:
        if want in names:
            return want
    chat = [m for m in names if "embed" not in m.lower()]
    return (chat or names)[0]


def discover(timeout=5):
    """ถามคอมว่ามี Ollama / Whisper ไหม → ค่า .env ที่ควรตั้ง (ใช้ที่อยู่เดียวกับ PC_SERVER_URL ทุกที่)

    คืน {"pc": bool, "ollama": bool, "whisper": bool, "model": str, "env": {...}, "need_cloud_key": bool,
         "summary": "🧠 … · 🎤 … · 🖥️ …"}  ไม่โยน error"""
    out = {"pc": False, "ollama": False, "whisper": False, "model": "", "env": {},
           "need_cloud_key": not config.CLOUD_API_KEY, "error": ""}
    try:
        svc = call("GET", "/api/services", timeout=timeout)
        out["pc"] = True
    except PcError as e:
        out["error"] = str(e)
        svc = {}
    us = urls()
    o = svc.get("ollama") or {}
    if o.get("ok"):
        port = int(o.get("port") or OLLAMA_PORT)
        out["ollama"] = True
        out["model"] = pick_model(o.get("models") or [], config.OLLAMA_MODEL)
        out["env"].update(OLLAMA_URL=",".join(_with_port(u, port) for u in us), LLM_PROVIDER="ollama")
        if out["model"]:
            out["env"]["OLLAMA_MODEL"] = out["model"]
        if config.CLOUD_API_KEY:
            out["env"]["LLM_FALLBACK"] = "cloud"           # คอมปิด → NanoGPT
    w = svc.get("whisper") or {}
    if w.get("ok"):
        port = int(w.get("port") or WHISPER_PORT)
        out["whisper"] = True
        out["env"].update(LOCAL_STT_URL=",".join(_with_port(u, port) for u in us),
                          STT_PROVIDER="auto")               # auto = คอมก่อน → คอมปิดใช้ NanoGPT/Groq
    out["summary"] = " · ".join([
        f"🧠 Ollama {out['model'] or ''} {'✓' if out['ollama'] else '✗'}".replace("  ", " "),
        f"🎤 Whisper {'✓' if out['whisper'] else '✗'}",
        f"🖥️ สั่งคอม {'✓' if out['pc'] else '✗'}",
    ])
    return out


def pc_status(a, ctx):
    return status_text(call("GET", "/api/status"))


def pc_open_app(a, ctx):
    return _res(call("POST", "/api/open_app", {"name": a.get("name", "")}))


def pc_close_app(a, ctx):
    return _res(call("POST", "/api/close_app", {"name": a.get("name", "")}))


def pc_open_url(a, ctx):
    return _res(call("POST", "/api/open_url", {"url": a.get("url", "")}))


def pc_media(a, ctx):
    return _res(call("POST", "/api/media", {"action": a.get("action", "play_pause")}))


def pc_volume(a, ctx):
    body = {}
    if a.get("level") is not None:
        body["level"] = a["level"]
    if a.get("delta") is not None:
        body["delta"] = a["delta"]
    return _res(call("POST", "/api/volume", body))


def pc_type(a, ctx):
    return _res(call("POST", "/api/type", {"text": a.get("text", "")}))


def pc_screenshot(a, ctx):
    data = call("GET", "/api/screenshot", raw=True, timeout=max(config.PC_TIMEOUT, 15))
    fd, path = tempfile.mkstemp(prefix="pc_shot_", suffix=".png")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return {"text": "ภาพหน้าจอคอมตอนนี้", "image_path": path}


_POWER_TH = {"lock": "ล็อกคอม", "sleep": "พักเครื่องคอม", "shutdown": "ปิดคอม", "restart": "รีสตาร์ทคอม"}


def pc_power(a, ctx):
    act = a.get("action", "lock")
    if act not in _POWER_TH:
        return f"ERROR: ไม่รู้จักคำสั่ง {act}"
    body = {"action": act}
    if act in ("shutdown", "restart"):           # ปิด/รีสตาร์ท = ถามเจ้าของก่อนเสมอ
        if ctx is None or not ctx.confirm(f"{_POWER_TH[act]} ตอนนี้เลยไหม? (งานที่ยังไม่บันทึกจะหาย)"):
            return "ยกเลิกแล้ว ไม่ได้" + _POWER_TH[act]
        body["confirm"] = True
    return _res(call("POST", "/api/power", body), _POWER_TH[act] + "แล้ว")


def _obj(props=None, required=None):
    return {"type": "object", "properties": props or {}, "required": required or []}


_MEDIA = {"play_pause", "next", "prev", "mute"}
_POWER = {"lock", "sleep", "shutdown", "restart"}
ACTIONS = ["open_app", "close_app", "open_url", "volume", "type", *sorted(_MEDIA), *sorted(_POWER)]


def pc_do(a, ctx):
    """เครื่องมือเดียวสำหรับสั่งคอม (รวมไว้ให้รายการเครื่องมือของ AI สั้น)"""
    act = (a.get("action") or "").strip()
    target = (a.get("target") or a.get("name") or a.get("url") or a.get("text") or "").strip()
    if act == "open_app":
        return pc_open_app({"name": target}, ctx)
    if act == "close_app":
        return pc_close_app({"name": target}, ctx)
    if act == "open_url":
        return pc_open_url({"url": target}, ctx)
    if act == "type":
        return pc_type({"text": target}, ctx)
    if act == "volume":
        return pc_volume(a, ctx)
    if act in _MEDIA:
        return pc_media({"action": act}, ctx)
    if act in _POWER:
        return pc_power({"action": act}, ctx)
    return f"ERROR: ไม่รู้จักคำสั่ง {act}"


TOOLS = {k: (_wrap(f), d, s, False) for k, (f, d, s) in {
    "pc_status": (pc_status, "ดูสถานะคอมพิวเตอร์ Windows (CPU แรม ดิสก์ แบต โปรแกรมที่กินเครื่อง)", _obj()),
    "pc_screenshot": (pc_screenshot, "ถ่ายภาพหน้าจอคอมพิวเตอร์ส่งมาดู", _obj()),
    "pc_do": (pc_do, "สั่งงานคอมพิวเตอร์ Windows: open_app/close_app (target=ชื่อโปรแกรม เช่น chrome) · "
                     "open_url (target=ลิงก์) · type (target=ข้อความ) · volume (level 0-100 หรือ delta ±) · "
                     "play_pause/next/prev/mute (เพลง) · lock/sleep/shutdown/restart (ปิด/รีสตาร์ทจะถามผู้ใช้ก่อน)",
              _obj({"action": {"type": "string", "enum": ACTIONS},
                    "target": {"type": "string", "description": "ชื่อโปรแกรม / ลิงก์ / ข้อความ"},
                    "level": {"type": "integer"}, "delta": {"type": "integer"}}, ["action"])),
}.items()}

PC_TOOL_NAMES = list(TOOLS)
_run = {k: _wrap(f) for k, f in (("open", pc_open_app), ("close", pc_close_app), ("power", pc_power),
                                   ("status", pc_status), ("volume", pc_volume), ("media", pc_media),
                                   ("shot", pc_screenshot))}


# ---------------------------------------------------------------- คำสั่งเร็ว (ไม่ต้องใช้ AI)

_PC = r"(?:บน|ที่|ใน)?\s*(?:คอม(?:พิวเตอร์)?|pc|พีซี|โน้ตบุ๊ก|โน๊ตบุ๊ค)"
_RX = [
    (re.compile(rf"^(?:ช่วย)?เปิด\s*(?:โปรแกรม|แอป|แอพ)?\s*(?P<x>.+?)\s*{_PC}$", re.I), "open"),
    (re.compile(rf"^(?:ช่วย)?ปิด\s*(?:โปรแกรม|แอป|แอพ)\s*(?P<x>.+?)\s*{_PC}$", re.I), "close"),
    (re.compile(rf"^(?:ช่วย)?ล็[อ]?[กค]\s*(?:หน้าจอ|จอ)?\s*{_PC}$", re.I), "lock"),
    (re.compile(rf"^(?:สถานะ|เช็ค|เช็ก|ตรวจ)\s*{_PC}$|^{_PC}\s*(?:เป็นไง|เป็นยังไง|ร้อนไหม|ช้าไหม)$", re.I), "status"),
    (re.compile(rf"^(?:แคป|ถ่าย)\s*(?:ภาพ)?\s*(?:หน้า)?จอ\s*{_PC}", re.I), "shot"),
    (re.compile(rf"^(?:ปรับ|ตั้ง)?\s*เสียง\s*{_PC}\s*(?P<n>\d{{1,3}})\s*%?$", re.I), "vol"),
    (re.compile(rf"^(?:เล่น|หยุด|พัก)\s*เพลง\s*{_PC}$", re.I), "play"),
    (re.compile(rf"^(?:เพลง)?ถัดไป\s*{_PC}$|^ข้ามเพลง\s*{_PC}$", re.I), "next"),
]


def _polish(r):
    """ผลจากเครื่องมือ → ประโยคตอบผู้ใช้ (ไม่ผ่าน AI)"""
    if r is None:
        return None
    r = str(r)
    if r.startswith("ERROR:"):
        return "⚠️ " + r[6:].strip()
    if "\n" in r or r.endswith(("ครับ", "ค่ะ", "บอส")):
        return r
    pol = "ค่ะ" if config.BOT_GENDER == "female" else "ครับ"
    return r + " " + pol + ("บอส" if config.PERSONA == "jarvis" else "")


def quick(text, ctx=None):
    """คำสั่งคอมแบบสั้นๆ ที่จับได้แน่นอน → ทำเลย คืนข้อความ หรือ None"""
    return _polish(_quick(text, ctx))


def _quick(text, ctx=None):
    if not enabled():
        return None
    t = re.sub(r"\s*(ให้หน่อย|หน่อย|ให้ที|ด้วย|ครับ|ค่ะ|คะ|นะ|จ้า)+$", "", (text or "").strip())
    for rx, kind in _RX:
        m = rx.search(t)
        if not m:
            continue
        if kind == "open":
            x = m.group("x").strip()
            if x in ("", "เครื่อง", "จอ"):
                return None
            return _run["open"]({"name": x}, ctx)
        if kind == "close":
            return _run["close"]({"name": m.group("x").strip()}, ctx)
        if kind == "lock":
            return _run["power"]({"action": "lock"}, ctx)
        if kind == "status":
            return _run["status"]({}, ctx)
        if kind == "vol":
            return _run["volume"]({"level": min(100, int(m.group("n")))}, ctx)
        if kind == "play":
            return _run["media"]({"action": "play_pause"}, ctx)
        if kind == "next":
            return _run["media"]({"action": "next"}, ctx)
        if kind == "shot":
            r = _run["shot"]({}, ctx)
            if isinstance(r, dict):
                if ctx is not None:
                    ctx.send_photo(r["image_path"])
                return r["text"]
            return r
    return None

