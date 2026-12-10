"""เซิร์ฟเวอร์ JARVIS บนคอม Windows — ให้มือถือ (แอปผู้ช่วย) สั่งงานคอมได้ + หน้า HUD บนเว็บ

    GET  /                หน้า HUD (เปิดบนคอม หรือเบราว์เซอร์มือถือ)
    GET  /health          ไม่ต้องใช้รหัส
    GET  /api/status      CPU แรม ดิสก์ แบต เวลาเปิดเครื่อง โปรแกรมที่กินเครื่อง
    POST /api/open_app    {"name": "chrome"}
    POST /api/close_app   {"name": "spotify"}
    POST /api/open_url    {"url": "youtube.com"}
    POST /api/media       {"action": "play_pause|next|prev|mute"}
    POST /api/volume      {"level": 0-100} หรือ {"delta": +-N}
    POST /api/type        {"text": "..."}
    GET  /api/screenshot  PNG
    POST /api/power       {"action": "lock|sleep|shutdown|restart", "confirm": true}  (ปิด/รีสตาร์ทต้องมี confirm)
    POST /api/command     {"text": "เปิด chrome"}  คำสั่งภาษาพูด (หน้า HUD)

ทุก /api/* ต้องส่ง header X-Jarvis-Token (หรือ ?token=) ให้ตรงกับรหัสในไฟล์ jarvis_token.txt / ตัวแปร JARVIS_TOKEN
ไม่มีคำสั่ง shell อิสระ — ทำได้เฉพาะคำสั่งข้างบน

รันเอง:  python jarvis_server.py      (พอร์ต JARVIS_PORT ค่าเริ่มต้น 8766)
"""
import difflib
import hmac
import io
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("JARVIS_PORT", "8766"))
IS_WIN = os.name == "nt"

if sys.stdout is None:            # รันเบื้องหลังด้วย pythonw → เขียนบันทึกลงไฟล์ข้างๆ สคริปต์
    sys.stdout = sys.stderr = open(os.path.join(HERE, "jarvis_server.log"), "a", encoding="utf-8", buffering=1)


def log(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


# ---------------------------------------------------------------- รหัสผ่าน

def load_token(path=None):
    t = os.environ.get("JARVIS_TOKEN", "").strip()
    if t:
        return t
    path = path or os.path.join(HERE, "jarvis_token.txt")
    try:
        with open(path, encoding="utf-8") as f:
            t = f.read().strip()
    except OSError:
        t = ""
    if not t:
        t = secrets.token_hex(4)          # 8 ตัว พิมพ์ในมือถือง่าย · ใช้ในวง LAN/Tailscale
        with open(path, "w", encoding="utf-8") as f:
            f.write(t)
    return t


# ---------------------------------------------------------------- งานบน Windows

PROTECTED = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
             "lsass.exe", "svchost.exe", "dwm.exe", "explorer.exe", "python.exe", "pythonw.exe", "ollama.exe"}

ALIASES = {      # ชื่อที่คนพูด → ชื่อโปรแกรม
    "โครม": "chrome", "กูเกิลโครม": "chrome", "google chrome": "chrome", "เอดจ์": "msedge", "edge": "msedge",
    "ไฟร์ฟอกซ์": "firefox", "สปอติฟาย": "spotify", "ดิสคอร์ด": "discord", "ไลน์": "line", "สตีม": "steam",
    "โน้ตแพด": "notepad", "โน๊ตแพด": "notepad", "เครื่องคิดเลข": "calc", "calculator": "calc",
    "เวิร์ด": "winword", "word": "winword", "เอ็กเซล": "excel", "พาวเวอร์พอยต์": "powerpnt",
    "powerpoint": "powerpnt", "vscode": "code", "vs code": "code", "วีเอสโค้ด": "code",
    "ไฟล์": "explorer", "file explorer": "explorer", "ตั้งค่า": "ms-settings:", "settings": "ms-settings:",
    "task manager": "taskmgr", "ตัวจัดการงาน": "taskmgr", "obs": "obs64", "ยูทูบ": "https://youtube.com",
    "youtube": "https://youtube.com",
}
DIRECT = {"notepad", "calc", "explorer", "taskmgr", "mspaint", "cmd", "winword", "excel", "powerpnt", "msedge",
          "chrome", "firefox", "code", "ms-settings:"}

VK = {"play_pause": 0xB3, "next": 0xB0, "prev": 0xB1, "mute": 0xAD, "vol_up": 0xAF, "vol_down": 0xAE}


class WinOps:
    """การกระทำจริงบน Windows (เทสต์จะสลับเป็นตัวปลอม)"""

    def start_menu(self):
        roots = [os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
                 os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
                 os.path.join(os.path.expanduser("~"), "Desktop")]
        out = {}
        for r in roots:
            for dp, _, fs in os.walk(r):
                for f in fs:
                    if f.lower().endswith((".lnk", ".url", ".appref-ms")) and "uninstall" not in f.lower():
                        out.setdefault(os.path.splitext(f)[0].lower(), os.path.join(dp, f))
        return out

    def launch(self, target):
        if IS_WIN:
            os.startfile(target)          # noqa: S606 — เปิดผ่าน shell ของ Windows (ไม่ใช่คำสั่งอิสระ)
        else:
            subprocess.Popen(["xdg-open", target])

    def open_url(self, url):
        webbrowser.open(url)

    def key(self, vk, times=1):
        import ctypes
        for _ in range(times):
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
            time.sleep(0.01)

    def type_text(self, text):
        import ctypes
        from ctypes import wintypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class INPUT(ctypes.Structure):
            class _U(ctypes.Union):
                _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
            _anonymous_ = ("u",)
            _fields_ = [("type", wintypes.DWORD), ("u", _U)]

        for ch in text:
            code = ord(ch)
            if code > 0xFFFF:
                continue
            for flags in (0x0004, 0x0004 | 0x0002):                 # KEYEVENTF_UNICODE (+ KEYUP)
                inp = INPUT(type=1)
                inp.ki = KEYBDINPUT(0, code, flags, 0, 0)
                ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def screenshot(self):
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=True)
        if img.width > 1920:
            img = img.resize((1920, int(img.height * 1920 / img.width)))
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return buf.getvalue()

    def power(self, action):
        import ctypes
        if action == "lock":
            ctypes.windll.user32.LockWorkStation()
        elif action == "sleep":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        elif action == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "5"])
        elif action == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "5"])

    def processes(self):
        import psutil
        return list(psutil.process_iter(["pid", "name"]))

    def kill(self, proc):
        proc.terminate()


ops = WinOps()


# ---------------------------------------------------------------- สถานะเครื่อง

_top = {"list": [], "t": 0.0}


def _sample_top():
    """วนเก็บโปรแกรมที่ใช้ CPU มากสุด (psutil ต้องวัดสองครั้งถึงได้ค่า)"""
    import psutil
    ncpu = psutil.cpu_count() or 1
    while True:
        try:
            procs = list(psutil.process_iter(["name"]))
            for p in procs:
                try:
                    p.cpu_percent(None)
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(2)
            rows = []
            for p in procs:
                try:
                    c = p.cpu_percent(None) / ncpu
                    if c > 0.5 and p.info["name"] and p.info["name"].lower() not in ("system idle process", "idle"):
                        rows.append({"name": p.info["name"].replace(".exe", ""), "cpu": round(c, 1)})
                except Exception:  # noqa: BLE001
                    pass
            _top["list"] = sorted(rows, key=lambda r: -r["cpu"])[:5]
            _top["t"] = time.time()
        except Exception as e:  # noqa: BLE001
            log("sample_top:", e)
        time.sleep(3)


def status():
    import psutil
    d = {"host": socket.gethostname(), "time": time.strftime("%H:%M:%S"),
         "cpu": round(psutil.cpu_percent(interval=0.3)), "ram": round(psutil.virtual_memory().percent),
         "top": _top["list"]}
    try:
        d["disk"] = round(psutil.disk_usage(os.path.splitdrive(HERE)[0] + os.sep if IS_WIN else "/").percent)
    except Exception:  # noqa: BLE001
        d["disk"] = None
    try:
        b = psutil.sensors_battery()
        d["battery"] = {"percent": round(b.percent), "plugged": bool(b.power_plugged)} if b else None
    except Exception:  # noqa: BLE001
        d["battery"] = None
    d["uptime_h"] = round((time.time() - psutil.boot_time()) / 3600, 1)
    return d


# ---------------------------------------------------------------- คำสั่ง

class Fail(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def _norm(name):
    n = re.sub(r"\s+", " ", (name or "").strip().lower())
    n = re.sub(r"^(โปรแกรม|แอป|แอพ|app)\s*", "", n)
    return ALIASES.get(n, n)


def find_app(name, index=None):
    """ชื่อที่พูด → (ชื่อที่แสดง, เป้าหมายที่เปิด) · ไม่เจอ → None"""
    n = _norm(name)
    if not n:
        return None
    if n.startswith(("http://", "https://", "ms-settings:")):
        return n, n
    index = ops.start_menu() if index is None else index
    if n in index:
        return n, index[n]
    starts = sorted(k for k in index if k.startswith(n) or any(w.startswith(n) for w in k.split()))
    if starts:
        k = min(starts, key=len)
        return k, index[k]
    contains = sorted((k for k in index if n in k), key=len)
    if contains:
        return contains[0], index[contains[0]]
    close = difflib.get_close_matches(n, list(index), n=1, cutoff=0.72)
    if close:
        return close[0], index[close[0]]
    if n in DIRECT:
        return n, n
    return None


def open_app(name):
    hit = find_app(name)
    if not hit:
        raise Fail(f"ไม่พบโปรแกรม \"{name}\" บนคอม", 404)
    label, target = hit
    ops.launch(target)
    log("🚀 open", label, "→", target)
    return f"เปิด {label.title() if label.isascii() else label} บนคอมแล้ว"


def close_app(name):
    n = _norm(name).replace(".exe", "")
    if not n:
        raise Fail("ไม่ได้บอกชื่อโปรแกรม")
    hits = []
    for p in ops.processes():
        pn = (p.info.get("name") or "").lower()
        if pn in PROTECTED or not pn:
            continue
        if pn.replace(".exe", "") == n or pn.startswith(n):
            hits.append(p)
    if not hits:
        raise Fail(f"ไม่มีโปรแกรม \"{name}\" เปิดอยู่", 404)
    for p in hits:
        try:
            ops.kill(p)
        except Exception:  # noqa: BLE001
            pass
    return f"ปิด {name} แล้ว ({len(hits)} หน้าต่าง/โปรเซส)"


def open_url(url):
    u = (url or "").strip()
    if not u:
        raise Fail("ไม่ได้ใส่ลิงก์")
    if not re.match(r"^https?://", u, re.I):
        if re.match(r"^[a-z][a-z0-9+.-]*:", u, re.I) and not re.match(r"^[\w.-]+:\d", u):
            raise Fail("เปิดได้เฉพาะลิงก์ http/https")
        u = "https://" + u
    ops.open_url(u)
    return f"เปิด {u} บนคอมแล้ว"


def media(action):
    if action not in ("play_pause", "next", "prev", "mute"):
        raise Fail(f"ไม่รู้จักคำสั่ง {action}")
    ops.key(VK[action])
    return {"play_pause": "เล่น/หยุดเพลงบนคอมแล้ว", "next": "ข้ามไปเพลงถัดไปแล้ว",
            "prev": "ย้อนเพลงก่อนหน้าแล้ว", "mute": "สลับปิด/เปิดเสียงคอมแล้ว"}[action]


def volume(level=None, delta=None):
    """ปุ่มเสียงของ Windows ขยับทีละ 2% → ตั้งระดับ = ลดสุดแล้วกดขึ้นตามจำนวน"""
    if level is not None:
        level = max(0, min(100, int(level)))
        ops.key(VK["vol_down"], 50)
        ops.key(VK["vol_up"], level // 2)
        return f"ตั้งเสียงคอม {level}% แล้ว"
    if delta is not None:
        d = int(delta)
        ops.key(VK["vol_up" if d > 0 else "vol_down"], max(1, abs(d) // 2))
        return f"{'เพิ่ม' if d > 0 else 'ลด'}เสียงคอม {abs(d)}% แล้ว"
    raise Fail("ต้องใส่ level หรือ delta")


def type_text(text):
    if not text:
        raise Fail("ไม่มีข้อความ")
    ops.type_text(text[:2000])
    return "พิมพ์ข้อความบนคอมแล้ว"


POWER_TH = {"lock": "ล็อกคอมแล้ว", "sleep": "พักเครื่องคอมแล้ว",
            "shutdown": "กำลังปิดคอมใน 5 วินาที", "restart": "กำลังรีสตาร์ทคอมใน 5 วินาที"}


def power(action, confirm=False):
    if action not in POWER_TH:
        raise Fail(f"ไม่รู้จักคำสั่ง {action}")
    if action in ("shutdown", "restart") and confirm is not True:
        raise Fail("ปิด/รีสตาร์ทคอมต้องยืนยันก่อน (confirm=true)", 409)
    ops.power(action)
    log("⏻", action)
    return POWER_TH[action]


# คำสั่งภาษาพูดจากหน้า HUD (ไม่ต้องใช้ AI)
_CMD = [
    (re.compile(r"^(?:เปิด|open|launch|start)\s*(?:เว็บ|web)\s*(?P<x>\S+)$", re.I), lambda m: open_url(m["x"])),
    (re.compile(r"^(?:เปิด|open|launch|start)\s+(?P<x>(?:https?://)?[\w-]+(?:\.[\w-]+)+\S*)$", re.I), lambda m: open_url(m["x"])),
    (re.compile(r"^(?:ตั้ง|ปรับ)?\s*(?:เสียง|volume|vol)\s*(?P<n>\d{1,3})\s*%?$", re.I), lambda m: volume(level=m["n"])),
    (re.compile(r"^(?:เพิ่มเสียง|เสียงดังขึ้น|volume up)$", re.I), lambda m: volume(delta=10)),
    (re.compile(r"^(?:ลดเสียง|เสียงเบาลง|volume down)$", re.I), lambda m: volume(delta=-10)),
    (re.compile(r"^(?:ปิดเสียง|mute)$", re.I), lambda m: media("mute")),
    (re.compile(r"^(?:เล่น|หยุด|พัก)?\s*เพลง$|^(?:play|pause)$", re.I), lambda m: media("play_pause")),
    (re.compile(r"^(?:เพลงถัดไป|ข้ามเพลง|ถัดไป|next)$", re.I), lambda m: media("next")),
    (re.compile(r"^(?:เพลงก่อนหน้า|ย้อนเพลง|previous|prev)$", re.I), lambda m: media("prev")),
    (re.compile(r"^(?:ล็อก|ล็อค|lock)\s*(?:จอ|คอม|เครื่อง)?$", re.I), lambda m: power("lock")),
    (re.compile(r"^(?:สถานะ|status|เช็ค|ตรวจ)\s*(?:คอม|เครื่อง|ระบบ)?$", re.I), lambda m: _status_text()),
    (re.compile(r"^(?:พิมพ์|type)\s+(?P<x>.+)$", re.I), lambda m: type_text(m["x"])),
    (re.compile(r"^(?:ปิด|close|kill|quit)\s*(?:โปรแกรม|แอป|แอพ)?\s*(?P<x>.+)$", re.I), lambda m: close_app(m["x"])),
    (re.compile(r"^(?:เปิด|open|launch|start)\s*(?:โปรแกรม|แอป|แอพ)?\s*(?P<x>.+)$", re.I), lambda m: open_app(m["x"])),
]


def _status_text():
    s = status()
    t = f"CPU {s['cpu']}% · แรม {s['ram']}%"
    if s.get("disk") is not None:
        t += f" · ดิสก์ {s['disk']}%"
    if s.get("top"):
        t += " · หนักสุด: " + ", ".join(f"{p['name']} {p['cpu']}%" for p in s["top"][:3])
    return t


def command(text):
    t = re.sub(r"\s*(ให้หน่อย|หน่อย|ด้วย|ครับ|ค่ะ|นะ|please)+$", "", (text or "").strip(), flags=re.I)
    t = re.sub(r"^(?:จาร์วิส|jarvis|ช่วย)\s*,?\s*", "", t, flags=re.I)
    if not t:
        raise Fail("พิมพ์คำสั่งก่อน")
    if re.search(r"(ปิด|รีสตาร์ท|shutdown|restart)\s*(คอม|เครื่อง)", t, re.I):
        raise Fail("ปิด/รีสตาร์ทคอม ให้กดปุ่มในหน้า HUD หรือสั่งจากมือถือ (จะถามยืนยันก่อน)")
    for rx, fn in _CMD:
        m = rx.search(t)
        if m:
            return fn(m)
    via = ollama_command(t)
    if via:
        return via
    raise Fail("ยังไม่เข้าใจคำสั่งนี้ — ลอง: เปิด chrome · เสียง 30 · เพลงถัดไป · ล็อกคอม · สถานะ")


def ollama_command(text):
    """ไม่ตรงรูปแบบ → ถาม Ollama บนคอมให้แปลงเป็นคำสั่ง (ถ้าเปิดอยู่) · ไม่มี/ไม่ได้ → None"""
    url = os.environ.get("OLLAMA_LOCAL", "http://127.0.0.1:11434").rstrip("/")
    model = os.environ.get("JARVIS_OLLAMA_MODEL", os.environ.get("OLLAMA_MODEL", "qwen3.5:9b"))
    prompt = ("แปลงคำสั่งผู้ใช้เป็น JSON อย่างเดียว ตัวเลือก: "
              '{"do":"open_app","name":".."} {"do":"close_app","name":".."} {"do":"open_url","url":".."} '
              '{"do":"media","action":"play_pause|next|prev|mute"} {"do":"volume","level":0-100} '
              '{"do":"lock"} {"do":"none"}\nคำสั่ง: ' + text)
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json", "think": False,
                       "options": {"temperature": 0}}).encode()
    try:
        req = urllib.request.Request(url + "/api/generate", body, {"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            j = json.loads(json.loads(r.read().decode()).get("response") or "{}")
    except Exception:  # noqa: BLE001
        return None
    do = j.get("do")
    if do == "open_app" and j.get("name"):
        return open_app(j["name"])
    if do == "close_app" and j.get("name"):
        return close_app(j["name"])
    if do == "open_url" and j.get("url"):
        return open_url(j["url"])
    if do == "media" and j.get("action"):
        return media(j["action"])
    if do == "volume" and j.get("level") is not None:
        return volume(level=j["level"])
    if do == "lock":
        return power("lock")
    return None


# ---------------------------------------------------------------- บริการอื่นบนคอม (ให้มือถือตั้งค่าเองครั้งเดียว)
OLLAMA_PORT = int(os.environ.get("OLLAMA_PORT", "11434"))
WHISPER_PORT = int(os.environ.get("WHISPER_PORT", "8765"))


def _get_json(url, timeout=2.5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def services():
    """ตรวจ Ollama + Whisper บนเครื่องนี้ → {"ollama": {...}, "whisper": {...}} (ไม่ตอบ = ok False)"""
    out = {"ollama": {"ok": False, "port": OLLAMA_PORT, "models": []},
           "whisper": {"ok": False, "port": WHISPER_PORT, "model": ""}}
    try:
        tags = _get_json(f"http://127.0.0.1:{OLLAMA_PORT}/api/tags")
        out["ollama"].update(ok=True, models=[m.get("name", "") for m in tags.get("models", []) if m.get("name")])
    except Exception as e:  # noqa: BLE001
        out["ollama"]["error"] = str(e)[:120]
    try:
        h = _get_json(f"http://127.0.0.1:{WHISPER_PORT}/health")
        # ok False = เซิร์ฟเวอร์เปิดแล้วแต่ยังโหลดโมเดลอยู่ → ยังนับว่า "มี" (ใช้ได้ในอีกไม่กี่วินาที)
        out["whisper"].update(ok=True, ready=bool(h.get("ok")), model=h.get("model", ""))
    except Exception as e:  # noqa: BLE001
        out["whisper"]["error"] = str(e)[:120]
    return out


# ---------------------------------------------------------------- เว็บเซิร์ฟเวอร์

def make_app(token=None):
    from fastapi import FastAPI, Request
    from fastapi.responses import FileResponse, JSONResponse, Response

    token = token or load_token()
    app = FastAPI(title="JARVIS")

    @app.middleware("http")
    async def auth(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            got = request.headers.get("x-jarvis-token") or request.query_params.get("token") or ""
            if not hmac.compare_digest(got.encode(), token.encode()):
                return JSONResponse({"error": "รหัสไม่ถูกต้อง"}, status_code=401)
        return await call_next(request)

    @app.exception_handler(Fail)
    async def fail(_req, e: Fail):
        return JSONResponse({"error": str(e)}, status_code=e.code)

    async def body(request):
        try:
            return await request.json()
        except Exception:  # noqa: BLE001
            return {}

    @app.get("/")
    def hud():
        return FileResponse(os.path.join(HERE, "hud", "index.html"), media_type="text/html")

    @app.get("/health")
    def health():
        return {"ok": True, "name": "JARVIS", "host": socket.gethostname()}

    @app.get("/api/status")
    def api_status():
        return status()

    @app.get("/api/services")
    def api_services():
        return services()

    @app.post("/api/open_app")
    async def api_open_app(request: Request):
        return {"ok": True, "text": open_app((await body(request)).get("name", ""))}

    @app.post("/api/close_app")
    async def api_close_app(request: Request):
        return {"ok": True, "text": close_app((await body(request)).get("name", ""))}

    @app.post("/api/open_url")
    async def api_open_url(request: Request):
        return {"ok": True, "text": open_url((await body(request)).get("url", ""))}

    @app.post("/api/media")
    async def api_media(request: Request):
        return {"ok": True, "text": media((await body(request)).get("action", "play_pause"))}

    @app.post("/api/volume")
    async def api_volume(request: Request):
        b = await body(request)
        return {"ok": True, "text": volume(b.get("level"), b.get("delta"))}

    @app.post("/api/type")
    async def api_type(request: Request):
        return {"ok": True, "text": type_text((await body(request)).get("text", ""))}

    @app.get("/api/screenshot")
    def api_screenshot():
        return Response(ops.screenshot(), media_type="image/png")

    @app.post("/api/power")
    async def api_power(request: Request):
        b = await body(request)
        return {"ok": True, "text": power(b.get("action", ""), b.get("confirm"))}

    @app.post("/api/command")
    async def api_command(request: Request):
        return {"ok": True, "text": command((await body(request)).get("text", ""))}

    return app


def lan_ips():
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return sorted(ips, key=lambda i: (not i.startswith("100."), i))      # Tailscale ก่อน


def main():
    import uvicorn
    token = load_token()
    threading.Thread(target=_sample_top, daemon=True).start()
    log("◈ JARVIS พร้อมทำงาน")
    for ip in lan_ips():
        log(f"   ที่อยู่สำหรับมือถือ: http://{ip}:{PORT}")
    log(f"   รหัส (PC_TOKEN): {token}")
    log(f"   หน้า HUD บนคอม: http://localhost:{PORT}/#{token}")
    uvicorn.run(make_app(token), host="0.0.0.0", port=PORT, log_level="warning")


if __name__ == "__main__":
    sys.exit(main())
