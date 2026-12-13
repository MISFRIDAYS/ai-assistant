"""v82: กดหูฟังสั่งรอบแรกได้ แต่สั่งต่อรอบสอง "เงียบ" (จาก log ผู้ใช้ 09:30–09:34)
- สั่งต่อ "ข้าวิส แกม่นั่ง" ถูกทิ้งว่า "ไม่ใช่คำสั่งถึงผู้ช่วย" → ช่วงหูฟังรับทุกประโยค · ข้าวิส = จาร์วิส
- เรียกชื่อซ้ำตอนสั่งต่อ → ตัดชื่อทิ้ง / เรียกชื่ออย่างเดียว → ตอบ "ครับ"
- ไมค์หูฟังหลุดกลางคุย → ต่อใหม่เอง · ต่อไม่ได้ → กลับไมค์แท็บเล็ตแล้วบอก · ได้ยินแต่ไม่นับ → มี log บอกสาเหตุ"""
import io
import os
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager, redirect_stdout
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import audio_stream  # noqa: E402
import config  # noqa: E402
import ui  # noqa: E402
import voice  # noqa: E402
import voice_chat  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(os.path.dirname(HERE), "aibot-app", "app", "src", "main")
PY = os.path.join(APP, "python")
KT = os.path.join(APP, "java", "com", "aibot", "assistant")


class Base(unittest.TestCase):
    def setUp(self):
        voice_chat.HEADSET.clear()
        voice_chat.HEADSET_GUARD[0] = None

    tearDown = setUp


# ---------------------------------------------------------------- 1) ช่วงหูฟังไม่ทิ้งคำสั่งต่อ

class TestFollowup(Base):
    def test_headset_accepts_garbled_followup(self):
        with mock.patch.dict(voice._last, {"logprob": -1.5}):
            self.assertFalse(voice_chat.followup_ok("แกม่นั่ง"))       # ปกติ: ไม่มีคำสั่ง + ฟังไม่ชัด → ข้าม
            voice_chat.HEADSET.set()
            self.assertTrue(voice_chat.followup_ok("แกม่นั่ง"))        # ไมค์หูฟังได้ยินแค่เจ้าของ → รับ
            self.assertFalse(voice_chat.followup_ok("ครับ"))           # คำตอบรับเฉยๆ ยังไม่นับ

    def test_wake_variants(self):
        self.assertEqual(voice_chat.find_wake("ข้าวิส เปิดไลน์"), (True, "เปิดไลน์"))
        self.assertTrue(voice_chat.find_wake("ข้าวิส แกม่นั่ง")[0])
        self.assertTrue(voice_chat.find_wake("คาวิส กี่โมงแล้ว")[0])
        for t in ("โควิดระบาดหนัก", "ควิซวันนี้ยากมาก", "ขวิดกันอีกแล้ว", "เซอร์วิสดีมาก"):
            self.assertFalse(voice_chat.find_wake(t)[0], t)
        self.assertEqual(voice_chat.find_wake("เทศวิส, เปิดไฟ"), (True, "เปิดไฟ"))   # ของเดิมยังได้


class TestConversation(Base):
    def run_conv(self, heard, headset=False, guard=None):
        """คุยต่อเนื่องโดยจำลองเสียงที่ได้ยินทีละช่วง · คืน (คำสั่งที่ส่งให้ AI, จำนวนครั้งที่ตอบรับ, ครั้งที่เรียกตัวเฝ้า)"""
        heard = list(heard)
        sent, acks, guards = [], [], []
        if headset:
            voice_chat.HEADSET.set()
            voice_chat.HEADSET_GUARD[0] = guard or (lambda: guards.append(1))

        def listen_text(**_):
            return heard.pop(0) if heard else "พอแล้ว"
        with mock.patch.object(voice_chat, "listen_text", listen_text), \
                mock.patch.object(voice_chat, "answer", lambda t, c: sent.append(t)), \
                mock.patch.object(voice_chat, "_screen_changed"), \
                mock.patch.object(voice_chat, "_vision_live", lambda: False), \
                mock.patch.object(config, "QUICK_COMMANDS", False), \
                mock.patch.object(voice, "ack", lambda *a, **k: acks.append(a)), \
                mock.patch.object(voice, "say"), mock.patch.object(ui, "done"), \
                mock.patch.dict(voice._last, {"logprob": -0.2}), redirect_stdout(io.StringIO()):
            voice_chat.conversation(types.SimpleNamespace(steps=0), first_text="เปิดยูทูบ")
        return sent, acks, guards

    def test_repeated_wake_is_stripped(self):
        sent, acks, _ = self.run_conv(["จาร์วิส เปิดไลน์"])
        self.assertEqual(sent, ["เปิดยูทูบ", "เปิดไลน์"])
        self.assertEqual(acks, [])

    def test_wake_only_gets_ack_then_command(self):
        sent, acks, _ = self.run_conv(["จาร์วิส", "", "เปิดไลน์"])
        self.assertEqual(len(acks), 1)                               # เรียกชื่อ → "ครับ" ไม่เงียบ
        self.assertEqual(sent, ["เปิดยูทูบ", "เปิดไลน์"])

    def test_headset_garbled_reaches_ai(self):
        sent, _, guards = self.run_conv(["ข้าวิส แกม่นั่ง", "อะไรนะ"], headset=True)
        self.assertEqual(sent, ["เปิดยูทูบ", "แกม่นั่ง", "อะไรนะ"])  # ไม่ถูกทิ้งเงียบๆ
        self.assertGreaterEqual(len(guards), 3)                      # เฝ้าไมค์หูฟังก่อนฟังทุกช่วง

    def test_no_guard_without_headset(self):
        called = []
        voice_chat.HEADSET_GUARD[0] = lambda: called.append(1)
        sent, _, _ = self.run_conv(["เปิดไลน์"])
        self.assertEqual(called, [])
        self.assertEqual(sent, ["เปิดยูทูบ", "เปิดไลน์"])

    def test_guard_error_does_not_end_session(self):
        def bad():
            raise RuntimeError("bridge ล้ม")
        sent, _, _ = self.run_conv(["เปิดไลน์"], headset=True, guard=bad)
        self.assertEqual(sent, ["เปิดยูทูบ", "เปิดไลน์"])


class TestHeardLog(Base):
    def test_rejected_audio_is_logged_once(self):
        quiet = b"\x05\x00" * 16000
        calls = {"n": 0}

        def utterance(**_):
            calls["n"] += 1
            return quiet if calls["n"] <= 2 else b""
        mic = types.SimpleNamespace(utterance=utterance, noise=30.0)
        out = io.StringIO()
        voice_chat.HEADSET.set()
        with mock.patch.object(voice_chat, "get_mic", lambda: mic), mock.patch.object(voice, "beep"), \
                mock.patch.object(ui, "listening"), mock.patch.object(ui, "idle"), \
                mock.patch.object(voice_chat, "_heard_log", [0.0]), redirect_stdout(out):
            self.assertEqual(voice_chat.listen_text(timeout=5, check_owner=False), "")
        text = out.getvalue()
        self.assertEqual(text.count("ได้ยินเสียงแต่เบา/สั้นเกิน"), 1)   # 2 ครั้ง แต่ log ครั้งเดียว (ไม่สแปม)
        self.assertIn("ไมค์หูฟัง", text)
        self.assertFalse(audio_stream.is_speechy(quiet, 30.0))


# ---------------------------------------------------------------- 2) ตัวเฝ้าไมค์หูฟัง

class GuardBridge:
    def __init__(self, ok=True, reconnect=""):
        self.ok, self.reconnect = ok, reconnect
        self.calls, self.logs = [], []

    def filesDir(self):
        return tempfile.gettempdir()

    def log(self, m):
        self.logs.append(str(m))

    def micHeadsetOk(self):
        return self.ok

    def micUseHeadset(self, on):
        self.calls.append(bool(on))
        return self.reconnect if on else ""


@contextmanager
def android_main_with(bridge):
    if not os.path.exists(os.path.join(PY, "android_main.py")):
        raise unittest.SkipTest("ไม่มีโปรเจกต์แอป")
    java = types.ModuleType("java")
    java.jclass = lambda name: bridge
    sys.path.insert(0, PY)
    sys.modules.pop("android_main", None)
    try:
        with mock.patch.dict(sys.modules, {"java": java}), mock.patch.dict(os.environ):
            import android_main
            yield android_main
    finally:
        sys.path.remove(PY)
        sys.modules.pop("android_main", None)
        voice_chat.HEADSET.clear()
        voice_chat.HEADSET_GUARD[0] = None


class TestHeadsetGuard(Base):
    def setup_guard(self, am, silent=0.0):
        restarts = []
        mic = types.SimpleNamespace(restart=lambda: restarts.append(1), silent_for=lambda: silent)
        p = mock.patch.object(voice_chat, "MIC", mic)
        p.start()
        self.addCleanup(p.stop)
        return restarts

    def test_ok_does_nothing(self):
        b = GuardBridge(ok=True)
        with android_main_with(b) as am, redirect_stdout(io.StringIO()):
            restarts = self.setup_guard(am)
            self.assertTrue(am._use_headset(True))
            self.assertIs(voice_chat.HEADSET_GUARD[0], am._headset_guard)
            b.calls.clear()
            restarts.clear()
            self.assertTrue(am._headset_guard())
        self.assertEqual(b.calls, [])
        self.assertEqual(restarts, [])

    def test_lost_link_reconnects(self):
        b = GuardBridge(ok=True)
        with android_main_with(b) as am, redirect_stdout(io.StringIO()) as out:
            restarts = self.setup_guard(am)
            am._use_headset(True)
            b.calls.clear()
            restarts.clear()
            b.ok = False                                              # ระบบตัดลิงก์ไมค์หูฟัง
            self.assertTrue(am._headset_guard())
            self.assertTrue(voice_chat.HEADSET.is_set())
        self.assertEqual(b.calls, [True])                             # ต่อใหม่
        self.assertEqual(restarts, [1])                               # เปิดตัวอัดเสียงใหม่ให้ใช้ไมค์หูฟังจริง
        self.assertIn("ไมค์หูฟังหลุด", out.getvalue())                # อยู่ในบันทึกเสียง (มีเวลา)
        self.assertIn("ต่อไมค์หูฟังใหม่แล้ว", out.getvalue())

    def test_silence_counts_as_lost(self):
        b = GuardBridge(ok=True)
        with android_main_with(b) as am, redirect_stdout(io.StringIO()):
            self.setup_guard(am, silent=20.0)
            am._use_headset(True)
            b.calls.clear()
            am._headset_guard()
        self.assertEqual(b.calls, [True])

    def test_falls_back_to_tablet_and_tells_user(self):
        b = GuardBridge(ok=True)
        with android_main_with(b) as am, mock.patch.object(voice, "say") as say, \
                mock.patch.object(ui, "done") as done, redirect_stdout(io.StringIO()):
            self.setup_guard(am)
            am._use_headset(True)
            b.calls.clear()
            b.ok, b.reconnect = False, "ไม่พบไมค์หูฟังบลูทูธ"
            self.assertFalse(am._headset_guard())                     # ครั้งแรก: ลองใหม่รอบหน้า
            self.assertTrue(voice_chat.HEADSET.is_set())
            say.assert_not_called()
            self.assertFalse(am._headset_guard())                     # ครั้งที่สอง: ยอมแพ้ → ไมค์แท็บเล็ต
            self.assertFalse(voice_chat.HEADSET.is_set())
            self.assertIsNone(voice_chat.HEADSET_GUARD[0])
        self.assertEqual(b.calls, [True, True, False])
        say.assert_called_once()
        self.assertIn("แท็บเล็ต", say.call_args[0][0])
        done.assert_called_once()

    def test_reconnect_loop_is_capped(self):
        b = GuardBridge(ok=False)                                     # ต่อใหม่ได้ แต่หลุดตลอด
        with android_main_with(b) as am, mock.patch.object(voice, "say") as say, \
                mock.patch.object(ui, "done"), redirect_stdout(io.StringIO()):
            self.setup_guard(am)
            am._use_headset(True)
            for _ in range(am.HEADSET_RETRIES + 1):
                am._headset_guard()
            self.assertFalse(voice_chat.HEADSET.is_set())
        say.assert_called_once()


# ---------------------------------------------------------------- 3) ฝั่งแอป

class TestAppWiring(unittest.TestCase):
    def read(self, *p):
        path = os.path.join(*p)
        if not os.path.exists(path):
            self.skipTest("ไม่มีโปรเจกต์แอป")
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_kotlin_headset_watch(self):
        a = self.read(KT, "Audio.kt")
        for s in ("addOnCommunicationDeviceChangedListener", "removeOnCommunicationDeviceChangedListener",
                  "addOnRoutingChangedListener", "fun headsetOk", "headsetLost", '"routed"', '"comm"'):
            self.assertIn(s, a)
        self.assertIn("fun micHeadsetOk", self.read(KT, "Bridge.kt"))


if __name__ == "__main__":
    unittest.main()
