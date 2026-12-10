"""เครื่องมือของ JARVIS บนคอม Windows (DESKTOP=1) — แทนเครื่องมือมือถือทั้งหมด

ทำทันที:      เปิด/ปิดโปรแกรม เว็บ เพลง เสียง หน้าต่าง หาไฟล์ เปิดไฟล์ คลิปบอร์ด มองจอ คลิก/พิมพ์/ปุ่มลัด
ถามก่อนเสมอ:  รันคำสั่ง PowerShell · ย้าย/ลบ/เปลี่ยนชื่อไฟล์ · ปิด/รีสตาร์ทเครื่อง · ติดตั้งโปรแกรม · ปิดโปรเซส
              · ฝากงานให้แท็บเล็ต · คลิกปุ่มที่ส่ง/ซื้อ/ลบ/ยืนยัน

งานเมาส์/คีย์บอร์ด/หน้าต่าง/จอ เรียกเซิร์ฟเวอร์ JARVIS ในเครื่อง (127.0.0.1:8766) ซึ่งรันในหน้าจอของผู้ใช้
งานเสี่ยง (PowerShell/ไฟล์/ติดตั้ง) ทำในโปรแกรมนี้เองเท่านั้น — ไม่เปิดให้สั่งผ่านเน็ต
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

import config
import pc_tools
from pc_tools import PcError, call

IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0


def _obj(props=None, required=None):
    return {"type": "object", "properties": props or {}, "required": required or []}


def _wrap(fn):
    def run(a, ctx=None):
        try:
            return fn(a or {}, ctx)
        except PcError as e:
            return f"ERROR: {e}"
        except subprocess.TimeoutExpired:
            return "ERROR: คำสั่งใช้เวลานานเกินไป หยุดแล้ว"
        except OSError as e:
            return f"ERROR: {e}"
    return run


def _short(s, n=1800):
    s = (s or "").strip()
    return s if len(s) <= n else s[: n // 2] + "\n…(ตัดกลาง)…\n" + s[-n // 2:]


# ---------------------------------------------------------------- ไฟล์

def _home():
    return os.path.expanduser("~")


SEARCH_DIRS = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "OneDrive")
_PLACES = {"เดสก์ท็อป": "Desktop", "เดสก์ทอป": "Desktop", "หน้าจอ": "Desktop", "desktop": "Desktop",
           "เอกสาร": "Documents", "documents": "Documents", "ดาวน์โหลด": "Downloads", "downloads": "Downloads",
           "รูป": "Pictures", "รูปภาพ": "Pictures", "pictures": "Pictures", "เพลง": "Music", "วิดีโอ": "Videos"}


def resolve_path(p):
    """"Desktop/test.txt" · "~/Downloads/a.pdf" · "เดสก์ท็อป/test.txt" · ที่อยู่เต็ม → ที่อยู่จริง"""
    p = (p or "").strip().strip('"')
    if not p:
        return ""
    p = os.path.expandvars(os.path.expanduser(p))
    if os.path.isabs(p):
        return os.path.normpath(p)
    head, _, rest = p.replace("\\", "/").partition("/")
    head = _PLACES.get(head.lower(), head)
    return os.path.normpath(os.path.join(_home(), head, rest) if rest else os.path.join(_home(), head))


def _protected(path):
    """ไฟล์ระบบ/โปรแกรม → ห้ามย้าย/ลบ แม้เจ้าของยืนยัน (กันพัง)"""
    low = os.path.normcase(os.path.abspath(path))
    bad = [os.environ.get("SystemRoot", r"C:\Windows"), os.environ.get("ProgramFiles", r"C:\Program Files"),
           os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramData", r"C:\ProgramData")]
    if low in (os.path.normcase(_home()), os.path.normcase(os.path.abspath(os.sep))):
        return True
    return any(b and (low == os.path.normcase(b) or low.startswith(os.path.normcase(b) + os.sep)) for b in bad)


def find_files(a, ctx):
    q = (a.get("query") or "").strip().lower()
    if not q:
        return "ERROR: ต้องบอกชื่อไฟล์ที่จะหา"
    roots = [resolve_path(a["folder"])] if a.get("folder") else [os.path.join(_home(), d) for d in SEARCH_DIRS]
    words = [w for w in re.split(r"\s+", q) if w]
    hits, t0 = [], time.time()
    for r in roots:
        for dp, dns, fs in os.walk(r):
            dns[:] = [d for d in dns if not d.startswith((".", "$")) and d not in ("node_modules", "AppData")]
            for f in fs:
                if all(w in f.lower() for w in words):
                    full = os.path.join(dp, f)
                    try:
                        hits.append((os.path.getmtime(full), full))
                    except OSError:
                        pass
            if time.time() - t0 > 6 or len(hits) > 300:
                break
    if not hits:
        return f"ไม่เจอไฟล์ที่ชื่อมี \"{q}\""
    hits.sort(reverse=True)
    return "เจอ (ใหม่สุดก่อน):\n" + "\n".join(p for _, p in hits[:15])


def open_file(a, ctx):
    p = resolve_path(a.get("path"))
    if not p or not os.path.exists(p):
        return f"ERROR: ไม่เจอ {a.get('path')}"
    if IS_WIN:
        os.startfile(p)                    # noqa: S606 — เปิดด้วยโปรแกรมที่ตั้งไว้ของ Windows
    else:
        subprocess.Popen(["xdg-open", p])
    return f"เปิด {os.path.basename(p) or p} แล้ว"


def _recycle(path):
    """ลบลงถังขยะ (กู้คืนได้) — Windows ใช้ SHFileOperation"""
    if not IS_WIN:
        trash = os.path.join(config.DATA_DIR, "trash")
        os.makedirs(trash, exist_ok=True)
        shutil.move(path, os.path.join(trash, f"{int(time.time())}_{os.path.basename(path)}"))
        return
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW(None, 3, os.path.abspath(path) + "\0", None, 0x0040 | 0x0010 | 0x0004 | 0x0400,
                         False, None, None)          # FO_DELETE + ALLOWUNDO|NOCONFIRMATION|SILENT|NOERRORUI
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc:
        raise OSError(f"ลบลงถังขยะไม่สำเร็จ (รหัส {rc})")


def file_op(a, ctx):
    act = (a.get("action") or "").strip()
    src = resolve_path(a.get("path"))
    if not src or not os.path.exists(src):
        return f"ERROR: ไม่เจอ {a.get('path')}"
    if _protected(src):
        return "ERROR: ไฟล์/โฟลเดอร์ระบบ — ไม่แตะให้ครับ"
    name = os.path.basename(src)
    if act == "delete":
        _recycle(src)
        return f"ลบ {name} ลงถังขยะแล้ว (กู้คืนได้จากถังขยะ)"
    dst = resolve_path(a.get("to"))
    if not dst:
        return "ERROR: ต้องบอกที่ปลายทาง (to)"
    if act == "rename" and not os.path.dirname((a.get("to") or "").replace("\\", "/")):
        dst = os.path.join(os.path.dirname(src), a["to"].strip())
    if os.path.isdir(dst) and act in ("move", "copy"):
        dst = os.path.join(dst, name)
    if os.path.exists(dst):
        return f"ERROR: มี {os.path.basename(dst)} อยู่แล้วที่ปลายทาง"
    if act in ("move", "rename"):
        shutil.move(src, dst)
        return f"{'ย้าย' if act == 'move' else 'เปลี่ยนชื่อ'} {name} → {dst} แล้ว"
    if act == "copy":
        (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
        return f"คัดลอก {name} → {dst} แล้ว"
    if act == "mkdir":
        os.makedirs(dst, exist_ok=True)
        return f"สร้างโฟลเดอร์ {dst} แล้ว"
    return f"ERROR: ไม่รู้จักคำสั่ง {act}"


# ---------------------------------------------------------------- คำสั่ง/โปรแกรม (ถามก่อนเสมอ)

def _ps(cmd, timeout=60):
    exe = "powershell" if IS_WIN else ("pwsh" if shutil.which("pwsh") else None)
    if exe is None:
        args = ["bash", "-lc", cmd]
    else:
        args = [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd]
    r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    out = (r.stdout or b"").decode("utf-8", "replace")
    err = (r.stderr or b"").decode("utf-8", "replace")
    return r.returncode, out, err


def run_command(a, ctx):
    cmd = (a.get("command") or "").strip()
    if not cmd:
        return "ERROR: ไม่มีคำสั่ง"
    rc, out, err = _ps(cmd, int(a.get("timeout") or 60))
    res = _short(out) or "(ไม่มีผลลัพธ์)"
    if rc:
        res += f"\n[รหัสจบ {rc}] " + _short(err, 600)
    return res


def install_app(a, ctx):
    name = (a.get("name") or "").strip()
    if not name or not re.fullmatch(r"[\w .+\-]{1,80}", name):
        return "ERROR: ชื่อโปรแกรมไม่ถูกต้อง"
    if not shutil.which("winget") and IS_WIN:
        return "ERROR: เครื่องนี้ไม่มี winget (ติดตั้ง App Installer จาก Microsoft Store ก่อน)"
    if a.get("search"):
        rc, out, err = _ps(f'winget search --accept-source-agreements "{name}"', 60)
        return _short(out or err, 1500)
    rc, out, err = _ps(f'winget install --accept-source-agreements --accept-package-agreements -e --silent "{name}"', 900)
    if rc == 0:
        return f"ติดตั้ง {name} เรียบร้อย"
    return f"ERROR: ติดตั้งไม่สำเร็จ — {_short(out or err, 500)}"


def kill_process(a, ctx):
    return pc_tools._res(call("POST", "/api/close_app", {"name": a.get("name", "")}))


def pc_power(a, ctx):
    act = a.get("action", "lock")
    if act not in ("lock", "sleep", "shutdown", "restart", "logoff"):
        return f"ERROR: ไม่รู้จักคำสั่ง {act}"
    if act == "logoff":
        _ps("shutdown /l", 10)
        return "กำลังออกจากระบบ"
    return pc_tools._res(call("POST", "/api/power", {"action": act, "confirm": True}))


# ---------------------------------------------------------------- หน้าต่าง/คลิปบอร์ด

def windows(a, ctx):
    act = (a.get("action") or "list").strip()
    if act == "list":
        ws = call("GET", "/api/windows").get("windows") or []
        if not ws:
            return "ไม่มีหน้าต่างที่เปิดอยู่"
        return "หน้าต่างที่เปิดอยู่:\n" + "\n".join(f"- {w['title'][:70]}" + (" (ย่ออยู่)" if w.get("minimized") else "")
                                                   for w in ws[:25])
    if act == "show_desktop":
        return pc_tools._res(call("POST", "/api/keys", {"keys": "win+d"}), "แสดงเดสก์ท็อปแล้ว")
    return pc_tools._res(call("POST", "/api/windows", {"action": act, "title": a.get("title", "")}))


def clipboard(a, ctx):
    if a.get("text") is not None:
        txt = str(a["text"])
        if IS_WIN:
            subprocess.run(["clip"], input=txt.encode("utf-16-le"), timeout=10, creationflags=NO_WINDOW)
        else:
            _ps(f"printf %s {json.dumps(txt)} | xclip -selection clipboard", 10)
        return "คัดลอกลงคลิปบอร์ดแล้ว"
    rc, out, err = _ps("Get-Clipboard -Raw" if IS_WIN else "xclip -o -selection clipboard", 10)
    return ("ในคลิปบอร์ด:\n" + _short(out, 1500)) if out.strip() else "คลิปบอร์ดว่าง"


# ---------------------------------------------------------------- มองจอแล้วช่วยกด

_last_shot = {"w": 0, "h": 0, "t": 0.0}
SHOT_W = int(os.environ.get("SCREEN_SHOT_W", "1280"))


def _grid(img):
    """เส้นตาราง + ตัวเลขพิกัดจางๆ ทุก 100px → โมเดลบอกพิกัดคลิกได้แม่นขึ้น"""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(100, img.width, 100):
        d.line([(x, 0), (x, img.height)], fill=(0, 229, 255, 60))
        d.text((x + 2, 2), str(x), fill=(0, 229, 255, 200))
    for y in range(100, img.height, 100):
        d.line([(0, y), (img.width, y)], fill=(0, 229, 255, 60))
        d.text((2, y + 2), str(y), fill=(0, 229, 255, 200))
    return img


def _grab():
    """ภาพหน้าจอ PNG (ผ่านเซิร์ฟเวอร์ในเครื่อง → ไม่ได้ก็ถ่ายเอง)"""
    try:
        return call("GET", "/api/screenshot", raw=True, timeout=15)
    except PcError:
        import io
        from PIL import ImageGrab
        buf = io.BytesIO()
        ImageGrab.grab(all_screens=True).save(buf, "PNG")
        return buf.getvalue()


def look_screen(a, ctx):
    import io
    from PIL import Image
    img = Image.open(io.BytesIO(_grab())).convert("RGB")
    if img.width > SHOT_W:
        img = img.resize((SHOT_W, int(img.height * SHOT_W / img.width)))
    _last_shot.update(w=img.width, h=img.height, t=time.time())
    if a.get("grid", True):
        img = _grid(img)
    fd, path = tempfile.mkstemp(prefix="jarvis_screen_", suffix=".jpg")
    os.close(fd)
    img.save(path, "JPEG", quality=80)
    return {"text": f"ภาพหน้าจอคอมตอนนี้ ขนาด {img.width}x{img.height} (มีเส้นตารางบอกพิกัดทุก 100px) — "
                    "จะคลิกให้ใช้ click(x, y) ตามพิกัดบนภาพนี้", "image_path": path}


RISKY_CLICK = re.compile(r"ส่ง|ซื้อ|ชำระ|จ่าย|โอน|ลบ|ยืนยัน|ติดตั้ง|ถอน|สั่งซื้อ|ตกลง.*ลบ|send|submit|buy|pay|"
                         r"purchase|checkout|order|delete|remove|confirm|install|uninstall|format|transfer", re.I)


def click(a, ctx):
    label = (a.get("label") or "").strip()
    if RISKY_CLICK.search(label):
        if ctx is None or not ctx.confirm(f"จะกดปุ่ม \"{label}\" บนคอม — ยืนยันไหมครับบอส?"):
            return "ยกเลิกแล้ว ไม่ได้กด " + label
    if not _last_shot["w"]:
        return "ERROR: ต้องดูจอก่อน (look_screen) ถึงจะรู้ตำแหน่งที่จะคลิก"
    body = {"action": a.get("action") or "click", "x": a.get("x"), "y": a.get("y"),
            "img_w": _last_shot["w"], "img_h": _last_shot["h"]}
    r = pc_tools._res(call("POST", "/api/mouse", body))
    return r + (f" ({label})" if label else "")


def type_text(a, ctx):
    r = pc_tools._res(call("POST", "/api/type", {"text": a.get("text", "")}))
    if a.get("enter"):
        call("POST", "/api/keys", {"keys": "enter"})
        r += " แล้วกด Enter"
    return r


def hotkey(a, ctx):
    return pc_tools._res(call("POST", "/api/keys", {"keys": a.get("keys", "")}))


def scroll(a, ctx):
    n = int(a.get("amount") or 5)
    body = {"action": "scroll", "amount": -n if (a.get("direction") or "down") == "down" else n}
    return pc_tools._res(call("POST", "/api/mouse", body))


# ---------------------------------------------------------------- แท็บเล็ต / อื่นๆ

def tablet_do(a, ctx):
    text = (a.get("task") or "").strip()
    if not text:
        return "ERROR: ไม่มีงาน"
    return pc_tools.relay_ask(text, target="tablet", source="pc", wait=int(a.get("wait") or 60), ctx=ctx)


def remember(a, ctx):
    import extras
    r = extras.remember(a, ctx)
    try:
        pc_tools.sync_memory()           # แท็บเล็ตรู้ด้วย
    except Exception:  # noqa: BLE001
        pass
    return r


def now(a, ctx):
    import agent
    n = agent.now_local()
    return n.strftime("%A %d/%m/%Y %H:%M")


# ---------------------------------------------------------------- ทะเบียนเครื่องมือ

_P = pc_tools.TOOLS   # pc_status / pc_screenshot / pc_do (เปิด/ปิดโปรแกรม เว็บ เพลง เสียง ล็อก)

TOOLS = {
    "pc_do": _P["pc_do"],
    "pc_status": _P["pc_status"],
    "windows": (_wrap(windows), "จัดการหน้าต่างบนคอม: list (ดูว่าเปิดอะไรอยู่) · focus (สลับไปหน้าต่าง) · "
                "minimize/maximize/restore/close (title=ชื่อหน้าต่างบางส่วน เช่น chrome, excel) · show_desktop",
                _obj({"action": {"type": "string", "enum": ["list", "focus", "minimize", "maximize", "restore",
                                                            "close", "show_desktop"]},
                      "title": {"type": "string"}}, ["action"]), False),
    "find_files": (_wrap(find_files), "หาไฟล์ในเครื่อง (เดสก์ท็อป เอกสาร ดาวน์โหลด รูป ฯลฯ) ตามคำในชื่อไฟล์",
                   _obj({"query": {"type": "string", "description": "คำในชื่อไฟล์ เช่น 'ใบเสนอราคา pdf'"},
                         "folder": {"type": "string", "description": "จำกัดโฟลเดอร์ เช่น Downloads (ไม่ใส่ = ทั้งหมด)"}},
                        ["query"]), False),
    "open_file": (_wrap(open_file), "เปิดไฟล์/โฟลเดอร์ด้วยโปรแกรมปกติ (path เต็ม หรือ Desktop/ชื่อไฟล์)",
                  _obj({"path": {"type": "string"}}, ["path"]), False),
    "clipboard": (_wrap(clipboard), "อ่านคลิปบอร์ด (ไม่ใส่ text) หรือคัดลอกข้อความลงคลิปบอร์ด (ใส่ text)",
                  _obj({"text": {"type": "string"}}), False),
    "look_screen": (_wrap(look_screen), "ดูภาพหน้าจอคอมตอนนี้ (ใช้ก่อนคลิก/ช่วยดูว่าจอแสดงอะไร/อ่านข้อความบนจอ)",
                    _obj(), False),
    "click": (_wrap(click), "คลิกบนจอคอมที่พิกัด (x, y) ตามภาพล่าสุดจาก look_screen · label=ข้อความบนปุ่ม/สิ่งที่คลิก "
                            "(ปุ่มส่ง/ซื้อ/ลบ/ยืนยัน ระบบจะถามบอสก่อน) · action=double/right ได้",
              _obj({"x": {"type": "integer"}, "y": {"type": "integer"}, "label": {"type": "string"},
                    "action": {"type": "string", "enum": ["click", "double", "right", "move"]}},
                   ["x", "y", "label"]), False),
    "type_text": (_wrap(type_text), "พิมพ์ข้อความ (ภาษาไทยได้) ลงช่องที่เคอร์เซอร์อยู่บนคอม · enter=true กด Enter ต่อ",
                  _obj({"text": {"type": "string"}, "enter": {"type": "boolean"}}, ["text"]), False),
    "hotkey": (_wrap(hotkey), "กดปุ่มลัดบนคอม เช่น ctrl+c, ctrl+v, ctrl+s, alt+tab, win+d, enter, esc, f5",
               _obj({"keys": {"type": "string"}}, ["keys"]), False),
    "scroll": (_wrap(scroll), "เลื่อนหน้าจอคอมขึ้น/ลง", _obj({"direction": {"type": "string", "enum": ["up", "down"]},
                                                           "amount": {"type": "integer"}}), False),
    "run_command": (_wrap(run_command), "รันคำสั่ง PowerShell บนคอม (ระบบจะถามบอสก่อนทุกครั้ง) — ใช้เมื่อเครื่องมืออื่นทำไม่ได้ "
                                        "เช่น ดู IP, ตั้งค่าระบบ, จัดการไฟล์จำนวนมาก",
                    _obj({"command": {"type": "string"}, "timeout": {"type": "integer"}}, ["command"]), True),
    "file_op": (_wrap(file_op), "ย้าย/คัดลอก/เปลี่ยนชื่อ/ลบไฟล์ หรือสร้างโฟลเดอร์ (ลบ = ลงถังขยะ กู้คืนได้ · ถามบอสก่อนทุกครั้ง)",
                _obj({"action": {"type": "string", "enum": ["move", "copy", "rename", "delete", "mkdir"]},
                      "path": {"type": "string", "description": "ไฟล์ต้นทาง เช่น Desktop/test.txt"},
                      "to": {"type": "string", "description": "ปลายทาง/ชื่อใหม่"}}, ["action", "path"]), True),
    "install_app": (_wrap(install_app), "ติดตั้งโปรแกรมด้วย winget (search=true ค้นชื่อก่อน) — ถามบอสก่อนเสมอ",
                    _obj({"name": {"type": "string"}, "search": {"type": "boolean"}}, ["name"]), True),
    "kill_process": (_wrap(kill_process), "บังคับปิดโปรแกรมที่ค้าง (ถามบอสก่อน)",
                     _obj({"name": {"type": "string"}}, ["name"]), True),
    "pc_power": (_wrap(pc_power), "ปิดเครื่อง/รีสตาร์ท/ออกจากระบบ/พักเครื่อง/ล็อก (ถามบอสก่อน)",
                 _obj({"action": {"type": "string", "enum": ["shutdown", "restart", "logoff", "sleep", "lock"]}},
                      ["action"]), True),
    "tablet_do": (_wrap(tablet_do), "ฝากงานให้ JARVIS บนแท็บเล็ตทำ (ส่งไลน์/แชท โทร เปิดแอปมือถือ ดูแจ้งเตือนมือถือ ฯลฯ) "
                                    "task = คำสั่งเต็มประโยคภาษาพูด — ระบบถามบอสก่อนฝาก",
                  _obj({"task": {"type": "string"}}, ["task"]), True),
    "remember": (_wrap(remember), "จำเรื่องที่บอสบอกให้จำ (ใช้ร่วมกับแท็บเล็ต)", _obj({"text": {"type": "string"}}, ["text"]),
                 False),
    "now": (_wrap(now), "วันเวลาปัจจุบัน", _obj(), False),
}

CORE_TOOLS = list(TOOLS)
LEAN_TOOLS = list(TOOLS)
LOCAL_BASE = ["pc_do", "pc_status", "windows", "find_files", "open_file", "look_screen", "click", "type_text",
              "hotkey", "web_search", "tablet_do", "run_command"]
LOCAL_GROUPS = [
    (("ไฟล์", "โฟลเดอร์", "ลบ", "ย้าย", "คัดลอก", "เปลี่ยนชื่อ", "ก๊อป"), ["file_op", "find_files", "open_file"]),
    (("คลิปบอร์ด", "คัดลอก", "copy", "วาง"), ["clipboard", "hotkey"]),
    (("ติดตั้ง", "ลงโปรแกรม", "install"), ["install_app"]),
    (("ค้าง", "ปิดไม่ได้", "kill", "บังคับปิด"), ["kill_process"]),
    (("ปิดเครื่อง", "รีสตาร์ท", "ออกจากระบบ", "shutdown", "restart", "พักเครื่อง"), ["pc_power"]),
    (("เลื่อน", "scroll"), ["scroll"]),
    (("จำ",), ["remember"]),
    (("กี่โมง", "วันที่", "วันนี้"), ["now"]),
]

PROMPT = """

ตอนนี้บอสคุยกับคุณผ่านไมค์ของคอม Windows (โปรแกรม JARVIS Desktop) คุณควบคุมคอมเครื่องนี้ได้ทั้งเครื่อง กฎ:
1. ลงมือด้วยเครื่องมือทันที ห้ามตอบแค่ว่า "จะทำ" · ทำต่อเนื่องจนเสร็จ
2. เปิด/ปิดโปรแกรม เว็บ เพลง เสียง ล็อก = pc_do · สลับ/ย่อ/ขยายหน้าต่าง = windows · ไฟล์ = find_files / open_file / file_op
3. งานบนจอ (กดปุ่ม กรอกช่อง อ่านสิ่งที่อยู่บนจอ): look_screen ดูก่อนเสมอ → click(x, y, label) ตามพิกัดบนภาพ
   → type_text / hotkey → look_screen ตรวจผล · ทำทีละขั้น ไม่เกิน 8 รอบ
4. งานที่ต้องทำบนแท็บเล็ต/มือถือ (ส่งไลน์ แชท โทร แอปมือถือ) = tablet_do(task=คำสั่งเต็มประโยค)
5. ข้อมูลล่าสุด (ข่าว ราคา อากาศ) → web_search
6. งานเสี่ยง (รันคำสั่ง ลบ/ย้ายไฟล์ ติดตั้ง ปิดเครื่อง ฝากงาน กดส่ง/ซื้อ) ระบบจะถามบอสเองก่อนทำ — เรียกเครื่องมือได้เลย
   ถ้าบอสไม่อนุญาต ให้ตอบรับสั้นๆ ไม่ต้องถามซ้ำ
7. เชื่อผลจากเครื่องมือเท่านั้น ถ้าเครื่องมือตอบ ERROR บอกสาเหตุสั้นๆ พร้อมทางเลือก
8. คำตอบจะถูกอ่านออกเสียง → ตอบสั้น 1-2 ประโยค ไม่ใช้ตาราง/รายการยาว/อีโมจิ"""


def describe(name, args):
    """ข้อความขออนุญาต (พูด + แสดงบน HUD)"""
    # บรรทัดแรก = ประโยคที่พูดออกเสียง (สั้น) · บรรทัดถัดไป = รายละเอียดบน HUD
    if name == "run_command":
        return f"รันคำสั่งบนคอม\n{args.get('command', '')[:300]}"
    if name == "file_op":
        th = {"delete": "ลบ", "move": "ย้าย", "copy": "คัดลอก", "rename": "เปลี่ยนชื่อ", "mkdir": "สร้างโฟลเดอร์"}
        act = args.get("action")
        base = os.path.basename((args.get("path") or "").replace("\\", "/").rstrip("/")) or args.get("path", "")
        to = os.path.basename((args.get("to") or "").replace("\\", "/").rstrip("/"))
        s = f"{th.get(act, act)} {base}" + (" ลงถังขยะ" if act == "delete" else "") + (f" ไปที่ {to}" if to else "")
        return s + f"\n{args.get('path', '')}" + (f" → {args['to']}" if args.get("to") else "")
    if name == "install_app":
        return f"{'ค้นหา' if args.get('search') else 'ติดตั้ง'}โปรแกรม {args.get('name', '')}"
    if name == "kill_process":
        return f"บังคับปิดโปรแกรม {args.get('name', '')}"
    if name == "pc_power":
        return {"shutdown": "ปิดคอม", "restart": "รีสตาร์ทคอม", "logoff": "ออกจากระบบ",
                "sleep": "พักเครื่องคอม", "lock": "ล็อกคอม"}.get(args.get("action"), "สั่งเครื่อง")
    if name == "tablet_do":
        return f"ให้แท็บเล็ตทำ: {args.get('task', '')}"
    return None


# ---------------------------------------------------------------- คำสั่งด่วน (ไม่ต้องรอ AI)

_POL = r"\s*(ให้หน่อย|หน่อย|ให้ที|ด้วย|ครับ|ค่ะ|คะ|นะ|จ้า|เลย|ให้)*$"


def quick(text, ctx=None):
    """คำสั่งสั้นที่จับได้แน่นอนบนคอม → ทำเลย คืนคำตอบ หรือ None (ให้ AI คิด)"""
    t = re.sub(r"^(โอเค|ok|เอ่อ|อืม|ช่วย|ขอ)\s*", "", (text or "").strip().lower()).strip(" .!?")
    if not t or len(t) > 40:
        return None
    import agent
    if re.match(r"^(ตอนนี้)?(กี่โมง|เวลาเท่าไหร่|เวลาเท่าไร)" + _POL, t):
        n = agent.now_local()
        return f"ตอนนี้ {n.hour} นาฬิกา {n.minute} นาทีครับบอส"
    m = re.match(r"^(เปิด|เข้า)\s*(โปรแกรม|แอป|แอพ)?\s*([a-z0-9ก-๙ .+]+?)" + _POL, t)
    if m and not re.search(r"ไฟล์|โฟลเดอร์|เว็บ|ลิงก์|แล้ว|และ", t):
        r = _P["pc_do"][0]({"action": "open_app", "target": m.group(3).strip()}, ctx)
        if isinstance(r, str) and not r.startswith("ERROR"):
            return pc_tools._polish(r)
        return None
    m = re.match(r"^(ปิด)\s*(โปรแกรม|แอป|แอพ)\s*(.+?)" + _POL, t)
    if m:
        r = _P["pc_do"][0]({"action": "close_app", "target": m.group(3).strip()}, ctx)
        return None if str(r).startswith("ERROR") else pc_tools._polish(r)
    for rx, act in ((r"^(เล่น|หยุด|พัก)เพลง", "play_pause"), (r"^(เพลง)?ถัดไป|^ข้ามเพลง", "next"),
                    (r"^เพลงก่อนหน้า", "prev"), (r"^(ปิดเสียง|mute)$", "mute"), (r"^ล็[อ]?[กค](จอ|คอม|เครื่อง)", "lock")):
        if re.match(rx, t):
            return pc_tools._polish(_P["pc_do"][0]({"action": act}, ctx))
    m = re.match(r"^(ปรับ|ตั้ง)?\s*เสียง\s*(\d{1,3})\s*(%|เปอร์เซ็นต์)?" + _POL, t)
    if m:
        return pc_tools._polish(_P["pc_do"][0]({"action": "volume", "level": min(100, int(m.group(2)))}, ctx))
    return None
