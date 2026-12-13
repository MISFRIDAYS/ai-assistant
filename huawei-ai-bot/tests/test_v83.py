"""v83: หน้าตาแอปกลับเป็นแบบเดิม (ก่อนธีม HUD) แต่ระบบ JARVIS ยังอยู่ครบ
- ธีมสว่างโทนม่วง · โลโก้/ไอคอนชุดเดิม · หน้าแชทเดียว (ไม่มีแท็บ/ฉากบูต arc reactor)
- แผงผู้ช่วยด้านล่างจอกลับมาแทนแถบ JARVIS ข้างปุ่มลอย: ✕/ปัดลง = จบช่วงสั่งงาน · ซ่อนตอนผู้ช่วยแตะจอ
- คงไว้: ชื่อ JARVIS · คำปลุก "จาร์วิส" · บุคลิก "บอส" · เสียง JARVIS · ทักทายตอนเปิดแอป · เลย์เอาต์แท็บเล็ต"""
import glob
import os
import sys
import tempfile
import unittest

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(os.path.dirname(HERE), "aibot-app", "app", "src", "main")
PY = os.path.join(APP, "python")
KT = os.path.join(APP, "java", "com", "aibot", "assistant")
RES = os.path.join(APP, "res")


class AppSource(unittest.TestCase):
    def setUp(self):
        if not os.path.isdir(KT):
            self.skipTest("ไม่มีโปรเจกต์แอป")

    def read(self, *p):
        path = os.path.join(*p)
        if not os.path.exists(path):
            self.skipTest("ไม่มีโปรเจกต์แอป")
        with open(path, encoding="utf-8") as f:
            return f.read()

    def all_kotlin(self):
        return {os.path.basename(p): self.read(p) for p in glob.glob(os.path.join(KT, "*.kt"))}


# ---------------------------------------------------------------- 1) ธีมสว่างแบบเดิม

class TestLightTheme(AppSource):
    def test_palette_is_old_light_purple(self):
        u = self.read(KT, "Ui.kt")
        for c in ("0xFFF6F5FB", "0xFF5B3FF0", "0xFF17142B", "0xFFDAD6EA"):   # P50 · P500 · INK · LINE
            self.assertIn(c, u)
        self.assertIn("SYSTEM_UI_FLAG_LIGHT_STATUS_BAR", u)                  # ไอคอนแถบสถานะสีเข้มบนพื้นสว่าง
        for gone in ("CYAN", "glowCard", "neonCircle", "Hud."):
            self.assertNotIn(gone, u)

    def test_tablet_layout_kept(self):
        u = self.read(KT, "Ui.kt")
        for s in ("MAX_W_DP", "fun centered", "fun contentW", "class MaxWidth"):
            self.assertIn(s, u)
        self.assertIn("Ui.centered", self.read(KT, "MainActivity.kt"))

    def test_hud_widgets_removed_everywhere(self):
        for name, src in self.all_kotlin().items():
            for gone in ("ArcReactor", "BootHud", "Hud.", "JarvisBar", "SoundBars"):
                self.assertNotIn(gone, src, f"{name} ยังอ้าง {gone}")
        self.assertFalse(os.path.exists(os.path.join(KT, "JarvisBar.kt")))

    def test_readable_on_light_background(self):
        # ข้อความลอย (snack) พื้นเข้ม · คำตอบตอนกล้องดู = กล่องขาว (ไม่ใช่ตัวอักษรเข้มบนพื้นเข้ม)
        self.assertIn("background = Ui.round(Ui.INK,", self.read(KT, "Popup.kt"))
        self.assertIn("0xF2FFFFFF", self.read(KT, "VisionActivity.kt"))


# ---------------------------------------------------------------- 2) โลโก้/ไอคอนชุดเดิม

class TestIcons(AppSource):
    def icons(self):
        d = os.path.join(RES, "drawable")
        if not os.path.isdir(d):
            self.skipTest("ไม่มีโปรเจกต์แอป")
        return sorted(glob.glob(os.path.join(d, "ic_e_*.xml")) + glob.glob(os.path.join(d, "ic_ui_*.xml")))

    def test_icons_dark_stroke(self):
        files = self.icons()
        self.assertTrue(files)
        for p in files:
            s = self.read(p).upper()
            self.assertNotIn("#DCE4FF", s, os.path.basename(p))           # เส้นสีอ่อนของธีมมืด
        self.assertTrue(any("#17142B" in self.read(p).upper() for p in files))

    def test_hud_only_drawables_removed(self):
        d = os.path.join(RES, "drawable")
        for gone in ("ic_mascot.xml", "ic_ui_home.xml", "ic_ui_grid.xml", "ic_ui_profile.xml",
                     "ic_ui_like.xml", "ic_ui_dislike.xml"):
            self.assertFalse(os.path.exists(os.path.join(d, gone)), gone)
        self.assertTrue(os.path.exists(os.path.join(d, "ic_launcher.xml")))

    def test_removed_drawables_not_referenced(self):
        srcs = "\n".join(self.all_kotlin().values())
        for gone in ("ic_mascot", "ic_ui_home", "ic_ui_grid", "ic_ui_history", "ic_ui_profile", "ic_ui_like",
                     "ic_ui_dislike", "ic_ui_copy", "ic_ui_bulb", "ic_ui_close", "ic_ui_code", "ic_ui_translate"):
            self.assertNotIn("R.drawable." + gone, srcs)


# ---------------------------------------------------------------- 3) แผงผู้ช่วยด้านล่างจอ

class TestBottomPanel(AppSource):
    def test_bottom_sheet_window(self):
        a = self.read(KT, "Assistant.kt")
        for s in ("FLAG_DIM_BEHIND", "dimAmount", "Gravity.BOTTOM", "FLAG_NOT_TOUCH_MODAL", "FLAG_WATCH_OUTSIDE_TOUCH"):
            self.assertIn(s, a)

    def test_panel_keeps_new_behaviour(self):
        a = self.read(KT, "Assistant.kt")
        self.assertIn('"step"', a)                       # ขั้นตอน "⚙️ 2 · เข้าแชท"
        self.assertIn("stop_session", a)                 # ✕ / ปัดลง = จบช่วงสั่งงานจริง
        self.assertIn("fun hideForAction", a)            # ผู้ช่วยแตะจอ → แผงหลบ ไม่บังช่องพิมพ์
        self.assertIn("fun relayout", a)                 # หมุนจอ/แบ่งจอ → ปรับกว้างใหม่
        self.assertIn("680", a)                          # แท็บเล็ต: ไม่กว้างเต็มจอ

    def test_panel_mic_names_its_source(self):
        self.assertIn('putExtra(ListenActivity.SRC, "panel")', self.read(KT, "Assistant.kt"))
        self.assertIn('"panel":', self.read(PY, "android_main.py"))

    def test_bridge_hides_panel_before_touch(self):
        b = self.read(KT, "Bridge.kt")
        self.assertIn("AssistantPanel.hideForAction()", b)

    def test_floaty_relayouts_panel(self):
        f = self.read(KT, "Floaty.kt")
        self.assertIn("AssistantPanel.relayout()", f)


# ---------------------------------------------------------------- 4) หน้าแชทเดียว + ระบบเดิมครบ

class TestMainScreen(AppSource):
    def test_single_chat_screen(self):
        m = self.read(KT, "MainActivity.kt")
        for gone in ("buildNav", "ArcReactor", "BootHud", "Updater.check"):
            self.assertNotIn(gone, m)
        for s in ("app_foreground", "KEYCODE_ENTER", "isShiftPressed", "BootGreeting.maybeGreet", "EXTRA_TAB"):
            self.assertIn(s, m)

    def test_greeting_kept_without_boot_scene(self):
        j = self.read(KT, "Jarvis.kt")
        self.assertIn("object BootGreeting", j)
        self.assertIn("boot_greeting", j)
        self.assertIn("Theme.bootAnim", j)
        self.assertIn("ทักทายตอนเปิดแอป", self.read(KT, "Screens.kt"))

    def test_jarvis_identity_kept(self):
        self.assertIn(">JARVIS<", self.read(RES, "values", "strings.xml"))
        self.assertEqual(config.PERSONA, "jarvis")
        self.assertTrue(any("จาร์วิส" in w for w in config.WAKE_WORDS))
        self.assertIn("VOICE_FX", self.read(KT, "Jarvis.kt"))


if __name__ == "__main__":
    unittest.main()
