"""JARVIS Desktop — โปรแกรม JARVIS บนคอม Windows

    pythonw -m desktop.app          (ตัวติดตั้งตั้งให้เปิดเองตอนล็อกอิน)
    python  -m desktop.app --check  ตรวจไมค์/ลำโพง/สมอง/เสียง แล้วจบ (ใช้ตอนติดตั้ง)

- เรียก "จาร์วิส …" ผ่านไมค์คอม → ตอบเป็นเสียง แล้วฟังต่อ 15 วิ คุยต่อได้เลยไม่ต้องเรียกชื่อซ้ำ
- พูดแทรกได้ · พูด "พอแล้ว" = จบ · Ctrl+Alt+J หรือแตะวง HUD = พูดได้เลยไม่ต้องเรียกชื่อ
- ไอคอนถาดข้างนาฬิกา: ฟัง/ปิดไมค์ · หน้า HUD เต็ม · ตั้งค่า · เริ่มใหม่ · ออก
"""
import os
import sys
import threading
import time
import webbrowser

os.environ["DESKTOP"] = "1"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import config  # noqa: E402

LOG = os.path.join(config.DESKTOP_HOME, "jarvis_desktop.log")
HOTKEY = os.environ.get("JARVIS_HOTKEY", "ctrl+alt+j")
LOCK_PORT = int(os.environ.get("JARVIS_DESKTOP_LOCK_PORT", "8767"))


def _setup_log():
    """pythonw ไม่มีหน้าต่าง → เขียน log ลงไฟล์ (ตัดเมื่อเกิน 2MB)"""
    os.makedirs(config.DESKTOP_HOME, exist_ok=True)
    try:
        if os.path.getsize(LOG) > 2_000_000:
            os.replace(LOG, LOG + ".old")
    except OSError:
        pass
    f = open(LOG, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    if sys.stdout is None or not sys.stdout.isatty():
        sys.stdout = f
        sys.stderr = f
    return f


def log(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


def single_instance(wait=0.0):
    """เปิดซ้ำ → ตัวใหม่ปิดตัวเอง (จองพอร์ตในเครื่องไว้) · wait = รอตัวเก่าปิดก่อน (ตอนเริ่มใหม่)"""
    import socket
    end = time.time() + wait
    while True:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", LOCK_PORT))
            s.listen(1)
            return s
        except OSError:
            s.close()
            if time.time() >= end:
                return None
            time.sleep(0.5)


def _dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- ปุ่มลัดทั้งเครื่อง (Windows)

def parse_hotkey(text):
    """"ctrl+alt+j" → (modifiers, vk) สำหรับ RegisterHotKey"""
    mods = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
    m, vk = 0x4000, None                         # MOD_NOREPEAT
    for p in [x.strip().lower() for x in text.split("+") if x.strip()]:
        if p in mods:
            m |= mods[p]
        elif len(p) == 1 and p.isalnum():
            vk = ord(p.upper())
        elif p.startswith("f") and p[1:].isdigit():
            vk = 0x6F + int(p[1:])
        elif p == "space":
            vk = 0x20
    if vk is None:
        raise ValueError(f"ปุ่มลัดไม่ถูกต้อง: {text}")
    return m, vk


def hotkey_thread(callback):
    if sys.platform != "win32":
        return None

    def run():
        import ctypes
        from ctypes import wintypes
        try:
            mods, vk = parse_hotkey(HOTKEY)
        except ValueError as e:
            log("⌨️", e)
            return
        if not ctypes.windll.user32.RegisterHotKey(None, 1, mods, vk):
            log(f"⌨️ ใช้ปุ่มลัด {HOTKEY} ไม่ได้ (โปรแกรมอื่นจองไว้) — ตั้ง JARVIS_HOTKEY ใน .env")
            return
        log(f"⌨️ ปุ่มลัดพูดกับ JARVIS: {HOTKEY}")
        msg = wintypes.MSG()
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:                # WM_HOTKEY
                callback()
    t = threading.Thread(target=run, daemon=True, name="hotkey")
    t.start()
    return t


# ---------------------------------------------------------------- ฉากบูต + ทักทาย

def boot_lines(st):
    brain_ok = st.get("brain")
    lines = [
        (f"BRAIN · {st.get('brain_name', '')}"[:34], True if brain_ok is None else brain_ok),
        ("VOICE · WHISPER" if st.get("voice") is not None else "VOICE · CLOUD STT", st.get("voice")),
        ("PC CONTROL", st.get("pc")),
        ("TABLET LINK", st.get("tablet")),
        ("MICROPHONE", st.get("mic")),
    ]
    return lines


def check_mic(seconds=0.6):
    try:
        import audio_stream
        m = audio_stream.DesktopMic()
        try:
            t0 = time.time()
            while time.time() - t0 < seconds:
                m._frame(1.0)
        finally:
            m.close()
        return True
    except Exception as e:  # noqa: BLE001
        log("🎙️ ไมค์:", e)
        return False


def check(verbose=True):
    """--check: ตรวจทุกส่วน คืน dict"""
    import jarvis
    st = jarvis.boot_status(timeout=3)
    st["mic"] = check_mic()
    try:
        import sounddevice as sd
        st["speaker"] = bool(sd.query_devices(kind="output"))
    except Exception as e:  # noqa: BLE001
        log("🔊 ลำโพง:", e)
        st["speaker"] = False
    if verbose:
        for txt, ok in boot_lines(st) + [("SPEAKER", st["speaker"])]:
            print(f"  {'✓' if ok else ('✗' if ok is False else '–')}  {txt}")
    return st


# ---------------------------------------------------------------- ตัวโปรแกรม

class App:
    def __init__(self):
        from desktop.overlay import Hud
        import ui
        import voice_chat
        self.vc = voice_chat
        self.hud = Hud(on_tap=self.talk, linger=float(os.environ.get("HUD_LINGER", "7")))
        ui.HOOK[0] = self.hud.post
        self.ctx = voice_chat.VoiceCtx(voice_chat.owner_chat_id())
        self.tray = None

    # ---- การกระทำจากผู้ใช้
    def talk(self):
        log("🎙️ กดพูด")
        self.vc.push_to_talk()
        self.hud.post("listen")

    def toggle_mic(self, *_):
        off = not config.mic_off()
        config.set_mic_off(off)
        log("🎙️ ปิดไมค์" if off else "🎙️ เปิดไมค์")
        self.hud.post("done", "ปิดไมค์แล้ว — กดเปิดที่ไอคอนถาด" if off else "เปิดไมค์แล้ว เรียก \"จาร์วิส\" ได้เลยครับ")
        self.hud.post("idle")

    def open_hud(self, *_):
        webbrowser.open(f"http://localhost:8766/#{config.PC_TOKEN}")

    def open_settings(self, *_):
        path = os.environ.get("BOT_ENV_FILE") or os.path.join(config.DESKTOP_HOME, ".env")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write("# ตั้งค่า JARVIS Desktop (แก้แล้วกด เริ่มใหม่ ที่ไอคอนถาด)\n"
                        "# CLOUD_API_KEY=sk-nano-...   (สำรองตอน Ollama ใช้ไม่ได้)\n"
                        "# MIC_DEVICE=               (เลขไมค์ ดูได้จาก ตรวจระบบ)\n"
                        "# JARVIS_HOTKEY=ctrl+alt+j\n# VOICE_FX=1\n")
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606
        log("⚙️ เปิดไฟล์ตั้งค่า", path)

    def restart(self, *_):
        log("🔄 เริ่มใหม่")
        try:
            if self.tray:
                self.tray.stop()
        except Exception:  # noqa: BLE001
            pass
        import subprocess
        subprocess.Popen([sys.executable, "-m", "desktop.app", "--restarted"], cwd=HERE,
                         creationflags=0x00000008 if sys.platform == "win32" else 0)   # DETACHED_PROCESS
        self.hud.root.after(0, self.hud.root.destroy)
        threading.Timer(0.8, lambda: os._exit(0)).start()

    def quit(self, *_):
        log("⏻ ออก")
        try:
            if self.tray:
                self.tray.stop()
        except Exception:  # noqa: BLE001
            pass
        self.hud.root.after(0, self.hud.root.destroy)
        threading.Timer(1.5, lambda: os._exit(0)).start()

    # ---- ไอคอนถาด
    def start_tray(self):
        try:
            import pystray
            from desktop.overlay import icon_image
        except ImportError as e:
            log("ไอคอนถาดใช้ไม่ได้:", e)
            return
        M = pystray.MenuItem
        menu = pystray.Menu(
            M(f"พูดกับ JARVIS ({HOTKEY})", lambda *_: self.talk(), default=True),
            M("ปิดไมค์", self.toggle_mic, checked=lambda _: config.mic_off()),
            M("หน้า HUD เต็ม", self.open_hud),
            M("ตั้งค่า (.env)", self.open_settings),
            M("ดู log", lambda *_: os.startfile(LOG) if sys.platform == "win32" else None),  # noqa: S606
            pystray.Menu.SEPARATOR,
            M("เริ่มใหม่", self.restart),
            M("ออก", self.quit),
        )
        self.tray = pystray.Icon("JARVIS", icon_image(64), "J.A.R.V.I.S", menu)
        self.tray.run_detached()

    # ---- งานเบื้องหลัง
    def boot_then_listen(self, show_boot=True):
        import jarvis
        import voice
        st = jarvis.boot_status(timeout=3)
        st["mic"] = check_mic(0.3)
        log("🔎 สถานะ:", st)
        if show_boot and config.BOOT_ANIM:
            done = threading.Event()
            dur = [0.0]

            def show():
                dur[0] = self.hud.boot(boot_lines(st))
                done.set()
            self.hud.root.after(0, show)
            done.wait(5)
            time.sleep(max(0.0, dur[0] - 1.0))         # ทักทายตอนฉากบูตขึ้น SYSTEMS ONLINE (ไม่ซ้อนกัน)
            if jarvis.should_greet():
                try:
                    text = jarvis.greeting()
                    log("👋", text)
                    self.hud.post("speak", text)
                    voice.say(text)
                    self.hud.post("idle")
                except Exception as e:  # noqa: BLE001
                    log("ทักทาย:", e)
        if not st["mic"]:
            self.hud.post("done", "ยังใช้ไมค์ไม่ได้ — เปิด Settings > Privacy > Microphone ให้แอปเดสก์ท็อปใช้ไมค์ "
                                  "แล้วกด เริ่มใหม่ ที่ไอคอนถาด")
        threading.Thread(target=self.memory_loop, daemon=True, name="memory-sync").start()
        while True:
            try:
                self.vc.wake_loop(self.ctx)
            except Exception as e:  # noqa: BLE001
                import traceback
                log("❗ วงจรเสียงล้ม:", e, traceback.format_exc()[-800:])
                time.sleep(3)

    def memory_loop(self):
        import pc_tools
        while True:
            try:
                n = pc_tools.sync_memory()
                if n is not None:
                    log(f"🧠 ซิงก์ความจำกับแท็บเล็ต ({n} เรื่อง)")
            except Exception as e:  # noqa: BLE001
                log("memory sync:", e)
            time.sleep(60)

    def run(self, show_boot=True):
        self.start_tray()
        hotkey_thread(lambda: self.hud.root.after(0, self.talk))
        threading.Thread(target=self.boot_then_listen, args=(show_boot,), daemon=True, name="voice").start()
        self.hud.root.mainloop()


def main():
    if "--check" in sys.argv:
        _dpi_aware()
        st = check()
        return 0 if st.get("mic") else 1
    _setup_log()
    lock = single_instance(wait=10 if "--restarted" in sys.argv else 0)
    if lock is None:
        log("JARVIS Desktop เปิดอยู่แล้ว")
        return 0
    _dpi_aware()
    log("◈ JARVIS Desktop เริ่มทำงาน", f"(ข้อมูล: {config.DATA_DIR})")
    App().run(show_boot="--no-boot" not in sys.argv and "--restarted" not in sys.argv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
