"""HUD ลอยของ JARVIS บนคอม (tkinter): วงแกนพลังงานมุมขวาล่าง + คำบรรยาย + ปุ่มยืนยัน ✓/✕ + ฉากบูตกลางจอ

เรียกจาก thread ไหนก็ได้ผ่าน Hud.post(state, text, extra) — ทุกอย่างวาดใน thread หลักของ tk
สถานะ: listen (ฟัง) · heard · think (คิด) · speak (พูด) · done · idle (ซ่อน) · confirm · confirmed
"""
import math
import os
import queue
import sys
import time
import tkinter as tk

CYAN = "#29E6FF"
CYAN_DIM = "#0E6F86"
BLUE = "#1A8CFF"
INK = "#E6FBFF"
BG = "#050B14"
AMBER = "#FFB020"
RED = "#FF4D5E"
GREEN = "#3DFFA8"
KEY = "#010203"            # สีโปร่งใส (Windows: -transparentcolor)
IS_WIN = sys.platform == "win32"
FONT = "Segoe UI" if IS_WIN else "DejaVu Sans"
MONO = "Consolas" if IS_WIN else "DejaVu Sans Mono"

STATE_COLOR = {"listen": CYAN, "heard": CYAN, "think": AMBER, "speak": BLUE, "done": BLUE, "confirm": AMBER}
STATE_LABEL = {"listen": "LISTENING", "heard": "LISTENING", "think": "PROCESSING", "speak": "SPEAKING",
               "done": "STANDBY", "confirm": "AUTHORIZATION REQUIRED", "boot": "INITIALIZING"}


def wrap(text, width=34, lines=4):
    """ตัดข้อความเป็นบรรทัด (ภาษาไทยไม่มีเว้นวรรคก็ตัดได้) เหลือแค่ท้ายสุด lines บรรทัด"""
    out = []
    for para in (text or "").split("\n"):
        cur = ""
        for ch in para:
            cur += ch
            if len(cur) >= width and ch == " " or len(cur) >= width + 8:
                out.append(cur.strip())
                cur = ""
        if cur.strip():
            out.append(cur.strip())
    return "\n".join(out[-lines:])


class Hud:
    SIZE = (380, 250)

    def __init__(self, on_tap=None, on_confirm=None, linger=6.0):
        self.on_tap = on_tap
        self.on_confirm = on_confirm
        self.linger = linger
        self.q = queue.Queue()
        self.root = tk.Tk()
        self.root.withdraw()
        self.state = "idle"
        self.caption = ""
        self.hide_at = 0.0
        self.flag = None
        self.phase = 0.0
        self.level = 0.0
        self._build()
        self.root.after(30, self._tick)

    # ------------------------------------------------------------ หน้าต่าง
    def _build(self):
        w, h = self.SIZE
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        if IS_WIN:
            t.configure(bg=KEY)
            t.attributes("-transparentcolor", KEY)
        else:
            t.configure(bg=BG)
            try:
                t.attributes("-alpha", 0.94)
            except tk.TclError:
                pass
        sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
        t.geometry(f"{w}x{h}+{sw - w - 18}+{sh - h - 60}")
        c = tk.Canvas(t, width=w, height=h, bg=KEY if IS_WIN else BG, highlightthickness=0)
        c.pack()
        c.bind("<Button-1>", self._click)
        self.win, self.c = t, c
        t.withdraw()

    def _click(self, e):
        if self.state == "confirm":
            for tag, ok in (("yes", True), ("no", False)):
                x1, y1, x2, y2 = self.c.coords(tag) or (0, 0, 0, 0)
                if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                    self.answer(ok)
                    return
        if self.on_tap:
            self.on_tap()

    def answer(self, ok):
        """กดปุ่ม ✓/✕ → เขียนผลลงไฟล์ที่ VoiceCtx.confirm รออ่าน"""
        if self.flag:
            try:
                with open(self.flag, "w") as f:
                    f.write("ok" if ok else "no")
            except OSError:
                pass
        if self.on_confirm:
            self.on_confirm(ok)
        self.state = "think"
        self.caption = "อนุญาตแล้ว" if ok else "ยกเลิกแล้ว"
        self.flag = None

    # ------------------------------------------------------------ รับสถานะจาก thread อื่น
    def post(self, state, text="", extra=None):
        self.q.put((state, text, extra))

    def _apply(self, state, text, extra):
        if state == "idle":
            if self.state == "confirm":
                return
            if self.state in ("speak", "done"):          # คำตอบค้างให้อ่านอีกสักครู่ แล้วค่อยหาย
                self.state = "done"
                self.hide_at = self.hide_at or time.time() + self.linger
            else:
                self.state = "idle"
                self.hide_at = 0.0
                self.win.withdraw()
            return
        if state == "confirm":
            self.flag = extra
            self.caption = text
        elif state == "confirmed":
            if self.state == "confirm":
                self.state = "think"
            self.flag = None
            return
        elif state == "level":
            self.level = float(text or 0)
            return
        elif text or state in ("listen", "think"):
            if state == "listen":
                self.caption = "พูดได้เลยครับบอส…"
            elif state == "heard":
                self.caption = "“" + text + "”"
            elif state == "think" and not text:
                self.caption = self.caption if self.state in ("heard",) else "กำลังประมวลผล…"
            else:
                self.caption = text
        self.state = state
        self.hide_at = time.time() + self.linger if state == "done" else 0.0
        self.win.deiconify()
        self.win.lift()

    # ------------------------------------------------------------ วาด
    def _tick(self):
        try:
            while True:
                self._apply(*self.q.get_nowait())
        except queue.Empty:
            pass
        if self.state in ("idle", "done") and self.hide_at and time.time() >= self.hide_at:
            self.hide_at = 0.0
            self.state = "idle"
            self.win.withdraw()
        if self.state != "idle":
            self.phase += {"think": 0.16, "speak": 0.08, "confirm": 0.05}.get(self.state, 0.05)
            self._draw()
        self.root.after(33, self._tick)

    def _draw(self):
        c = self.c
        c.delete("all")
        w, h = self.SIZE
        col = STATE_COLOR.get(self.state, CYAN)
        # แผงพื้นหลัง
        c.create_rectangle(4, 4, w - 4, h - 4, fill=BG, outline=CYAN_DIM, width=1)
        for x, y, dx, dy in ((4, 4, 1, 1), (w - 4, 4, -1, 1), (4, h - 4, 1, -1), (w - 4, h - 4, -1, -1)):
            c.create_line(x, y + 18 * dy, x, y, x + 18 * dx, y, fill=col, width=2)
        cx, cy, r = 62, 70, 42
        draw_reactor(c, cx, cy, r, self.phase, col, self.state, self.level)
        c.create_text(120, 26, anchor="w", text="J.A.R.V.I.S", fill=INK, font=(MONO, 13, "bold"))
        c.create_text(120, 48, anchor="w", text=STATE_LABEL.get(self.state, ""), fill=col, font=(MONO, 9, "bold"))
        c.create_text(120, 66, anchor="w", text=time.strftime("%H:%M:%S"), fill=CYAN_DIM, font=(MONO, 9))
        c.create_text(20, 128, anchor="nw", width=w - 40, text=wrap(self.caption, 38, 4 if self.state != "confirm" else 3),
                      fill=INK, font=(FONT, 11))
        if self.state == "confirm":
            c.create_rectangle(w - 190, h - 46, w - 105, h - 14, fill="#0B3B2A", outline=GREEN, tags="yes")
            c.create_text(w - 147, h - 30, text="✓ อนุญาต", fill=GREEN, font=(FONT, 10, "bold"))
            c.create_rectangle(w - 96, h - 46, w - 14, h - 14, fill="#3B0B12", outline=RED, tags="no")
            c.create_text(w - 55, h - 30, text="✕ ยกเลิก", fill=RED, font=(FONT, 10, "bold"))
            c.create_text(20, h - 30, anchor="w", text="พูด \"ตกลง\" หรือ \"ยกเลิก\"", fill=CYAN_DIM, font=(FONT, 9))
        elif self.state == "speak":
            for i in range(28):            # คลื่นเสียง
                a = abs(math.sin(self.phase * 3 + i * 0.55)) * (6 + 10 * abs(math.sin(self.phase + i * 0.2)))
                x = 22 + i * 12
                c.create_line(x, h - 26 - a, x, h - 26 + a, fill=BLUE, width=3)

    # ------------------------------------------------------------ ฉากบูต
    def boot(self, lines, done_text="SYSTEMS ONLINE", step=0.45, hold=1.6):
        """ฉากบูตกลางจอ: lines = [(ข้อความ, True/False/None)] แสดงทีละบรรทัด (เรียกจาก thread หลัก)"""
        W, H = 560, 380
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=BG)
        sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
        t.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 2}")
        c = tk.Canvas(t, width=W, height=H, bg=BG, highlightthickness=0)
        c.pack()
        start = time.time()
        total = len(lines) * step + hold + 1.0

        def frame():
            el = time.time() - start
            c.delete("all")
            c.create_rectangle(2, 2, W - 2, H - 2, outline=CYAN_DIM)
            draw_reactor(c, 110, 150, 78, el * 1.6, CYAN, "boot", 0.5)
            c.create_text(220, 50, anchor="w", text="J.A.R.V.I.S", fill=INK, font=(MONO, 22, "bold"))
            c.create_text(222, 80, anchor="w", text="JUST A RATHER VERY INTELLIGENT SYSTEM", fill=CYAN_DIM,
                          font=(MONO, 8))
            shown = min(len(lines), int(el / step))
            for i, (txt, ok) in enumerate(lines[:shown]):
                mark, col = ("✓", GREEN) if ok else (("✗", RED) if ok is False else ("–", CYAN_DIM))
                c.create_text(222, 118 + i * 26, anchor="w", text=txt, fill=INK, font=(MONO, 11))
                c.create_text(W - 30, 118 + i * 26, anchor="e", text=mark, fill=col, font=(MONO, 12, "bold"))
            if shown >= len(lines):
                blink = int(el * 3) % 2 == 0 or el > total - hold
                if blink:
                    c.create_text(W // 2, H - 40, text=done_text, fill=CYAN, font=(MONO, 18, "bold"))
            bar = min(1.0, el / max(0.1, len(lines) * step))
            c.create_rectangle(222, H - 80, W - 30, H - 72, outline=CYAN_DIM)
            c.create_rectangle(222, H - 80, 222 + (W - 252) * bar, H - 72, fill=CYAN, outline="")
            if el < total:
                t.after(33, frame)
            else:
                t.destroy()
        frame()
        return total


def draw_reactor(c, cx, cy, r, phase, col, state, level=0.0):
    """วงแกนพลังงาน (arc reactor): วงนอกหมุน · ซี่ 10 ซี่ · แกนกลางเต้นตามสถานะ"""
    pulse = 0.5 + 0.5 * math.sin(phase * (4 if state in ("listen", "heard") else 2))
    if state in ("listen", "heard"):
        pulse = max(pulse * 0.6, min(1.0, level))
    c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=CYAN_DIM, width=1)
    for k in range(3):                       # ส่วนโค้งหมุน
        start = (phase * 57 * (1 if k % 2 == 0 else -1.4) + k * 120) % 360
        c.create_arc(cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3, start=start, extent=70,
                     style="arc", outline=col, width=3)
    ri = r * 0.68
    c.create_oval(cx - ri, cy - ri, cx + ri, cy + ri, outline=col, width=2)
    for i in range(10):                      # ซี่ล้อ
        a = i * math.pi / 5 + phase * 0.2
        x1, y1 = cx + math.cos(a) * ri * 0.55, cy + math.sin(a) * ri * 0.55
        x2, y2 = cx + math.cos(a) * ri * 0.92, cy + math.sin(a) * ri * 0.92
        c.create_line(x1, y1, x2, y2, fill=col, width=2)
    core = r * (0.22 + 0.1 * pulse)
    c.create_oval(cx - core * 1.6, cy - core * 1.6, cx + core * 1.6, cy + core * 1.6, outline=col, width=1)
    c.create_oval(cx - core, cy - core, cx + core, cy + core, fill=INK if pulse > 0.6 else col, outline=col)


def icon_image(size=64):
    """รูปไอคอนถาด (PIL) — แกนพลังงานสีฟ้า"""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 64
    d.ellipse([2 * s, 2 * s, 62 * s, 62 * s], fill=(5, 11, 20, 255), outline=(41, 230, 255, 255), width=int(3 * s))
    d.ellipse([14 * s, 14 * s, 50 * s, 50 * s], outline=(26, 140, 255, 255), width=int(3 * s))
    for i in range(10):
        a = i * math.pi / 5
        d.line([32 * s + math.cos(a) * 10 * s, 32 * s + math.sin(a) * 10 * s,
                32 * s + math.cos(a) * 17 * s, 32 * s + math.sin(a) * 17 * s], fill=(41, 230, 255, 255), width=int(2 * s))
    d.ellipse([25 * s, 25 * s, 39 * s, 39 * s], fill=(230, 251, 255, 255))
    return im


if __name__ == "__main__":          # ลองดูหน้าตา: python -m desktop.overlay
    h = Hud(on_tap=lambda: h.post("listen"))
    seq = [(0.2, "listen", ""), (2.0, "heard", "จาร์วิส เปิด chrome ให้หน่อย"), (3.2, "think", ""),
           (4.5, "speak", "เปิด Chrome บนคอมให้แล้วครับบอส"),
           (7.0, "confirm", "ลบ (ลงถังขยะ) Desktop/test.txt", os.path.join(os.getcwd(), "_flag.txt"))]
    for d, *rest in seq:
        h.root.after(int(d * 1000), lambda r=rest: h.post(*r))
    h.root.after(100, lambda: h.boot([("BRAIN · OLLAMA qwen3.5:9b", True), ("VOICE · WHISPER", True),
                                      ("PC CONTROL", True), ("TABLET LINK", False)]))
    h.root.mainloop()
