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
    GET  /api/screen      ขนาดจอ {"left","top","width","height"} (ใช้แปลงพิกัดภาพ → พิกัดจอ)
    POST /api/mouse       {"action": "click|double|right|move|scroll", "x", "y", "img_w", "img_h", "amount"}
    POST /api/keys        {"keys": "ctrl+c"}  ปุ่มลัด (enter/esc/tab/alt+tab/win+d …)
    GET  /api/windows     รายการหน้าต่างที่เปิดอยู่
    POST /api/windows     {"action": "focus|minimize|maximize|restore|close", "title": "chrome"}
    GET/PUT /api/memory   ความจำร่วมระหว่างคอมกับแท็บเล็ต {"items": [{"text": …}]}
    POST /api/relay       {"text": "ส่งไลน์หาแม่ว่า…", "for": "tablet"} ฝากงานข้ามเครื่อง → {"id"}
    GET  /api/relay/next?for=tablet   รับงานที่ฝากไว้ (ทีละงาน)
    POST /api/relay/done  {"id", "result"} ส่งผล · GET /api/relay/{id} ดูผล
    GET  /api/relay/peers {"tablet": วินาทีที่แล้ว} เครื่องที่มารับงานล่าสุด

ทุก /api/* ต้องส่ง header X-Jarvis-Token (หรือ ?token=) ให้ตรงกับรหัสในไฟล์ jarvis_token.txt / ตัวแปร JARVIS_TOKEN
ไม่มีคำสั่ง shell อิสระ — ทำได้เฉพาะคำสั่งข้างบน (คำสั่งเสี่ยงอย่างรัน PowerShell/ลบไฟล์ ทำได้เฉพาะ JARVIS Desktop
ในเครื่องเอง และต้องถามเจ้าของก่อนทุกครั้ง)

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
KEYS = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B,
        "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "backspace": 0x08,
        "delete": 0x2E, "del": 0x2E, "space": 0x20, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
        "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "insert": 0x2D, "printscreen": 0x2C,
        **{f"f{i}": 0x6F + i for i in range(1, 13)},
        **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
        **{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
        **{str(i): 0x30 + i for i in range(10)}}
_EXTENDED = {0x2E, 0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22, 0x2D}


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

    # ------- จอ/เมาส์/คีย์บอร์ด/หน้าต่าง (JARVIS มองจอแล้วช่วยกด)
    def screen(self):
        import ctypes
        m = ctypes.windll.user32.GetSystemMetrics
        return {"left": m(76), "top": m(77), "width": m(78), "height": m(79)}     # จอเสมือน (ทุกจอรวมกัน)

    def mouse(self, action, x=None, y=None, amount=0):
        import ctypes
        u = ctypes.windll.user32
        if x is not None and y is not None:
            u.SetCursorPos(int(x), int(y))
            time.sleep(0.05)
        if action in ("click", "double"):
            for _ in range(2 if action == "double" else 1):
                u.mouse_event(0x0002, 0, 0, 0, 0)
                u.mouse_event(0x0004, 0, 0, 0, 0)
                time.sleep(0.06)
        elif action == "right":
            u.mouse_event(0x0008, 0, 0, 0, 0)
            u.mouse_event(0x0010, 0, 0, 0, 0)
        elif action == "scroll":
            u.mouse_event(0x0800, 0, 0, ctypes.c_uint32(int(amount) * 120 & 0xFFFFFFFF).value, 0)

    def hotkey(self, codes):
        import ctypes
        u = ctypes.windll.user32
        for c in codes:
            u.keybd_event(c, 0, 1 if c in _EXTENDED else 0, 0)
            time.sleep(0.02)
        for c in reversed(codes):
            u.keybd_event(c, 0, (1 if c in _EXTENDED else 0) | 2, 0)
            time.sleep(0.02)

    def windows(self):
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        out = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def each(h, _):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if n:
                    b = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, b, n + 1)
                    if b.value not in ("Program Manager", "Settings", "Windows Input Experience"):
                        out.append({"id": int(h), "title": b.value, "minimized": bool(u.IsIconic(h))})
            return True
        u.EnumWindows(proto(each), 0)
        return out

    def window(self, hwnd, action):
        import ctypes
        u = ctypes.windll.user32
        if action == "focus":
            u.ShowWindow(hwnd, 9 if u.IsIconic(hwnd) else 5)
            u.keybd_event(0x12, 0, 0, 0)                # กด Alt สั้นๆ ให้ Windows ยอมสลับหน้าต่าง
            u.SetForegroundWindow(hwnd)
            u.keybd_event(0x12, 0, 2, 0)
        elif action == "minimize":
            u.ShowWindow(hwnd, 6)
        elif action == "maximize":
            u.ShowWindow(hwnd, 3)
        elif action == "restore":
            u.ShowWindow(hwnd, 9)
        elif action == "close":
            u.PostMessageW(hwnd, 0x0010, 0, 0)          # WM_CLOSE = เหมือนกดกากบาท (โปรแกรมถามบันทึกเองได้)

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


# ---------------------------------------------------------------- มองจอแล้วช่วยกด

def to_screen(x, y, img_w=None, img_h=None):
    """พิกัดบนภาพหน้าจอ (ที่ย่อแล้ว) → พิกัดจริงบนจอ"""
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        raise Fail("ต้องมีพิกัด x, y เป็นตัวเลข") from None
    sc = ops.screen()
    if img_w and img_h:
        x = sc["left"] + x * sc["width"] / float(img_w)
        y = sc["top"] + y * sc["height"] / float(img_h)
    if not (sc["left"] <= x < sc["left"] + sc["width"] and sc["top"] <= y < sc["top"] + sc["height"]):
        raise Fail("พิกัดอยู่นอกจอ")
    return int(round(x)), int(round(y))


MOUSE_TH = {"click": "คลิก", "double": "ดับเบิลคลิก", "right": "คลิกขวา", "move": "เลื่อนเมาส์", "scroll": "เลื่อนหน้า"}


def mouse(b):
    act = (b.get("action") or "click").strip()
    if act not in MOUSE_TH:
        raise Fail(f"ไม่รู้จักคำสั่งเมาส์ {act}")
    x = y = None
    if b.get("x") is not None and b.get("y") is not None:
        x, y = to_screen(b["x"], b["y"], b.get("img_w"), b.get("img_h"))
    elif act != "scroll":
        raise Fail("ต้องบอกตำแหน่ง x, y")
    amt = int(b.get("amount") or (-5 if act == "scroll" else 0))
    ops.mouse(act, x, y, amt)
    log("🖱️", act, x, y, amt or "")
    return f"{MOUSE_TH[act]}แล้ว" + (f" ที่ ({x}, {y})" if x is not None else "")


def parse_keys(text):
    parts = [p.strip().lower() for p in re.split(r"\s*\+\s*", (text or "").strip()) if p.strip()]
    if not parts or len(parts) > 4:
        raise Fail("ปุ่มลัดไม่ถูกต้อง เช่น ctrl+c, alt+tab, enter")
    codes = []
    for p in parts:
        if p not in KEYS:
            raise Fail(f"ไม่รู้จักปุ่ม {p}")
        codes.append(KEYS[p])
    return codes


def hotkey(text):
    codes = parse_keys(text)
    ops.hotkey(codes)
    log("⌨️", text)
    return f"กด {text} แล้ว"


def windows_list():
    return ops.windows()


def window_action(action, title):
    if action not in ("focus", "minimize", "maximize", "restore", "close"):
        raise Fail(f"ไม่รู้จักคำสั่งหน้าต่าง {action}")
    ws = ops.windows()

    def low(t):
        return re.sub(r"\s+", " ", (t or "").strip().lower())
    q = re.sub(r"^(หน้าต่าง|โปรแกรม|แอป|แอพ)\s*", "", low(title))
    if not q:
        raise Fail("ต้องบอกชื่อหน้าต่าง")
    qs = [q] + ([ALIASES[q]] if q in ALIASES else []) + (["edge"] if ALIASES.get(q) == "msedge" else [])
    hit = [w for w in ws if any(x in low(w["title"]) for x in qs)]
    if not hit:
        names = {low(w["title"]): w for w in ws}
        best = difflib.get_close_matches(q, list(names), n=1, cutoff=0.5)
        hit = [names[best[0]]] if best else []
    if not hit:
        raise Fail(f"ไม่เจอหน้าต่าง {title}", 404)
    w = hit[0]
    ops.window(w["id"], action)
    th = {"focus": "สลับไปที่", "minimize": "ย่อ", "maximize": "ขยาย", "restore": "คืนขนาด", "close": "ปิด"}[action]
    return f"{th}หน้าต่าง {w['title'][:60]} แล้ว"


# ---------------------------------------------------------------- ใช้ร่วมกับแท็บเล็ต: ความจำร่วม + งานฝากข้ามเครื่อง

MEMORY_FILE = os.environ.get("JARVIS_MEMORY") or os.path.join(HERE, "shared_memory.json")
_mem_lock = threading.Lock()


def memory_get():
    with _mem_lock:
        try:
            with open(MEMORY_FILE, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
    return {"items": d.get("items", []), "t": d.get("t", 0)}


def memory_put(items):
    if not isinstance(items, list):
        raise Fail("items ต้องเป็นรายการ")
    clean, seen = [], set()
    for m in items[:500]:
        text = (m.get("text") if isinstance(m, dict) else str(m) if m else "") or ""
        text = text.strip()[:500]
        if text and text not in seen:
            seen.add(text)
            clean.append({"id": str(m.get("id", ""))[:12] if isinstance(m, dict) else "",
                          "text": text, "t": str(m.get("t", ""))[:20] if isinstance(m, dict) else ""})
    d = {"items": clean, "t": time.time()}
    with _mem_lock:
        tmp = MEMORY_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, MEMORY_FILE)
    return d


RELAY_TTL = 600
_relay = {}
_relay_lock = threading.Lock()


def _relay_gc():
    now = time.time()
    for k in [k for k, j in _relay.items() if now - j["t"] > RELAY_TTL]:
        _relay.pop(k, None)


def relay_add(text, target="tablet", source="pc"):
    text = (text or "").strip()
    if not text:
        raise Fail("ไม่มีงาน")
    j = {"id": secrets.token_hex(6), "text": text[:2000], "for": (target or "tablet")[:20],
         "from": (source or "pc")[:20], "status": "waiting", "result": "", "t": time.time()}
    with _relay_lock:
        _relay_gc()
        _relay[j["id"]] = j
    log("📨 ฝากงานให้", j["for"], ":", j["text"][:60])
    return dict(j)


_seen = {}         # เครื่องที่มารับงานล่าสุดเมื่อไหร่ (บอกว่าแท็บเล็ตออนไลน์ไหม)


def relay_peers():
    now = time.time()
    return {k: round(now - t, 1) for k, t in _seen.items()}


def relay_next(target="tablet"):
    _seen[(target or "tablet")[:20]] = time.time()
    with _relay_lock:
        _relay_gc()
        for j in sorted(_relay.values(), key=lambda j: j["t"]):
            if j["for"] == target and j["status"] == "waiting":
                j["status"] = "working"
                j["taken"] = time.time()
                return dict(j)
    return {}


def relay_done(jid, result):
    with _relay_lock:
        j = _relay.get(jid or "")
        if not j:
            raise Fail("ไม่เจองานนี้ (หมดเวลาแล้ว?)", 404)
        j["status"] = "done"
        j["result"] = str(result or "")[:4000]
        j["t"] = time.time()
        return dict(j)


def relay_get(jid):
    with _relay_lock:
        j = _relay.get(jid or "")
        if not j:
            raise Fail("ไม่เจองานนี้", 404)
        return dict(j)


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

    @app.get("/api/screen")
    def api_screen():
        return ops.screen()

    @app.post("/api/mouse")
    async def api_mouse(request: Request):
        return {"ok": True, "text": mouse(await body(request))}

    @app.post("/api/keys")
    async def api_keys(request: Request):
        return {"ok": True, "text": hotkey((await body(request)).get("keys", ""))}

    @app.get("/api/windows")
    def api_windows():
        return {"ok": True, "windows": windows_list()}

    @app.post("/api/windows")
    async def api_window(request: Request):
        b = await body(request)
        return {"ok": True, "text": window_action(b.get("action", "focus"), b.get("title", ""))}

    @app.get("/api/memory")
    def api_memory():
        return memory_get()

    @app.put("/api/memory")
    async def api_memory_put(request: Request):
        return memory_put((await body(request)).get("items"))

    @app.post("/api/relay")
    async def api_relay(request: Request):
        b = await body(request)
        return relay_add(b.get("text", ""), b.get("for", "tablet"), b.get("from", "pc"))

    @app.get("/api/relay/next")
    def api_relay_next(request: Request):
        return relay_next(request.query_params.get("for", "tablet"))

    @app.post("/api/relay/done")
    async def api_relay_done(request: Request):
        b = await body(request)
        return relay_done(b.get("id"), b.get("result"))

    @app.get("/api/relay/peers")
    def api_relay_peers():
        return relay_peers()

    @app.get("/api/relay/{jid}")
    def api_relay_get(jid: str):
        return relay_get(jid)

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
    if IS_WIN:
        try:                                    # พิกัดเมาส์/ภาพจอเป็นพิกเซลจริง (จอ 125%/150% ไม่เพี้ยน)
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass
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
