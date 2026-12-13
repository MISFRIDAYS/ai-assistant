"""v81: สั่งด้วยเสียงโดยไม่ต้องพูดคำปลุก — ปุ่มหูฟังบลูทูธ (กด 1 ครั้ง / กดค้าง) + ฟังผ่านไมค์หูฟัง
ไมค์หูฟังอยู่ที่หูเจ้าของ → ไม่ต้องตรวจลายเสียง · ไม่ใช้ Google STT (ฟังไมค์ของเครื่อง) · จบแล้วคืนไมค์แท็บเล็ตเสมอ"""
import io
import os
import sys
import tempfile
import time
import types
import unittest
from contextlib import contextmanager, redirect_stdout
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
import ui  # noqa: E402
import voice  # noqa: E402
import voice_chat  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(os.path.dirname(HERE), "aibot-app", "app", "src", "main")
PY = os.path.join(APP, "python")
KT = os.path.join(APP, "java", "com", "aibot", "assistant")


class FakeBridge:
    def __init__(self, headset=""):
        self.calls = []
        self.logs = []
        self.errors = []
        self.headset = headset

    def filesDir(self):
        return tempfile.gettempdir()

    def log(self, m):
        self.logs.append(str(m))

    def micUseHeadset(self, on):
        self.calls.append(bool(on))
        return self.headset if on else ""

    def micAllowed(self):
        return True

    def assistant(self, state, text):
        self.errors.append((state, text))


class SyncThread:
    """รัน thread ทันที (เทสต์ไม่ต้องรอ)"""

    def __init__(self, target=None, args=(), kwargs=None, **_):
        self.target, self.args, self.kwargs = target, args, kwargs or {}

    def start(self):
        self.target(*self.args, **self.kwargs)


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


class TestPanelListenHeadset(unittest.TestCase):
    def run_panel(self, src, headset="", listen=None):
        """เรียก panel_listen แบบรันทันที · คืน (bridge, ผลที่เห็นระหว่างคุย, จำนวนครั้งที่เปิดไมค์ใหม่)"""
        b = FakeBridge(headset)
        seen = {}
        restarts = []
        mic = types.SimpleNamespace(owner=None, restart=lambda: restarts.append(voice_chat.HEADSET.is_set()))

        def conversation(ctx, first_text=None):
            seen["headset"] = voice_chat.HEADSET.is_set()
            seen["text"] = first_text

        def listen_once():
            seen["listen_headset"] = voice_chat.HEADSET.is_set()
            if listen:
                raise listen
            return "เปิดไฟ"
        with android_main_with(b) as am, \
                mock.patch.object(am, "setup"), mock.patch.object(am, "listen_once", listen_once), \
                mock.patch.object(am, "_cfg", lambda: types.SimpleNamespace(VOICE_SESSION_IDLE=120)), \
                mock.patch.object(am.threading, "Thread", SyncThread), \
                mock.patch.object(voice_chat, "get_mic", lambda: mic), mock.patch.object(voice_chat, "MIC", mic), \
                mock.patch.object(voice_chat, "hold_mic"), mock.patch.object(voice_chat, "conversation", conversation), \
                mock.patch.object(voice_chat, "VoiceCtx", lambda *_: object()), \
                mock.patch.object(voice_chat, "owner_chat_id", lambda: 1), \
                mock.patch.object(ui, "listening"), mock.patch.object(ui, "heard"), mock.patch.object(ui, "idle"), \
                redirect_stdout(io.StringIO()):
            self.assertTrue(am.panel_listen(src))
            self.assertFalse(am._panel.locked())                 # จบแล้วปล่อยให้กดใหม่ได้
        return b, seen, restarts, mic

    def test_headset_session_uses_headset_mic_then_returns(self):
        b, seen, restarts, mic = self.run_panel("headset")
        self.assertEqual(b.calls, [True, False])                 # เปิดไมค์หูฟัง → จบแล้วคืนไมค์แท็บเล็ต
        self.assertTrue(seen["listen_headset"])                  # ฟังประโยคแรกผ่านหูฟัง
        self.assertTrue(seen["headset"])                         # คุยต่อก็ยังผ่านหูฟัง
        self.assertEqual(seen["text"], "เปิดไฟ")
        self.assertEqual(restarts, [True, False])                # เปิดตัวอัดเสียงใหม่ทั้งตอนสลับไปและสลับกลับ
        self.assertFalse(voice_chat.HEADSET.is_set())
        self.assertIsNone(mic.owner)
        self.assertTrue(any("🎧 ฟังผ่านไมค์หูฟัง" in m for m in b.logs))
        self.assertTrue(any("ปุ่มหูฟัง" in m for m in b.logs))

    def test_headset_released_even_if_listen_fails(self):
        b, seen, _, _ = self.run_panel("headset", listen=RuntimeError("ไม่ได้ยินเสียงพูด"))
        self.assertEqual(b.calls, [True, False])
        self.assertNotIn("headset", seen)                        # ไม่ได้เข้าคุยต่อ
        self.assertTrue(b.errors)                                # บอกผู้ใช้บนแผง
        self.assertFalse(voice_chat.HEADSET.is_set())

    def test_no_headset_mic_falls_back_to_tablet(self):
        b, seen, restarts, _ = self.run_panel("headset", headset="ไม่พบไมค์หูฟังบลูทูธ")
        self.assertEqual(b.calls, [True])                        # สลับไม่สำเร็จ → ไม่ต้องคืน
        self.assertFalse(seen["listen_headset"])
        self.assertFalse(seen["headset"])
        self.assertEqual(restarts, [])
        self.assertEqual(seen["text"], "เปิดไฟ")                  # ยังฟังต่อด้วยไมค์แท็บเล็ต
        self.assertTrue(any("ไม่พบไมค์หูฟังบลูทูธ" in m for m in b.logs))

    def test_other_sources_do_not_touch_routing(self):
        for src in ("", "tile", "notif", "assist"):
            b, seen, restarts, _ = self.run_panel(src)
            self.assertEqual(b.calls, [], src)
            self.assertEqual(restarts, [], src)
            self.assertFalse(seen["headset"], src)

    def test_press_again_stops_session(self):
        b = FakeBridge()
        with android_main_with(b) as am, mock.patch.object(am, "setup"), \
                mock.patch.object(voice_chat, "stop_session") as stop, redirect_stdout(io.StringIO()):
            am._panel.acquire()                                  # กำลังฟังอยู่
            try:
                am._panel_at[0] = time.time()                    # ปุ่มเด้ง/หูฟังส่งซ้ำทันที → ไม่นับ
                self.assertFalse(am.panel_listen("headset"))
                stop.assert_not_called()
                am._panel_at[0] = time.time() - 5                # กดซ้ำจริง → จบช่วงสั่งงาน
                self.assertFalse(am.panel_listen("headset"))
                stop.assert_called_once()
            finally:
                am._panel.release()
        self.assertEqual(b.calls, [])
        self.assertTrue(any("หยุดฟัง" in m for m in b.logs))


class TestHeadsetVoice(unittest.TestCase):
    def tearDown(self):
        voice_chat.HEADSET.clear()

    def test_owner_voice_trusts_headset(self):
        bad = types.ModuleType("speaker_id")
        bad.__getattr__ = lambda name: (_ for _ in ()).throw(AssertionError("ไม่ควรตรวจลายเสียง"))
        voice_chat.HEADSET.set()
        with mock.patch.object(config, "SPEAKER_VERIFY", True), \
                mock.patch.object(config, "REQUIRE_VOICE_ENROLL", True, create=True), \
                mock.patch.dict(sys.modules, {"speaker_id": bad}):
            self.assertTrue(voice_chat.owner_voice(b"\x00\x01" * 16000))

    def _listen_text(self):
        g = types.ModuleType("google_stt")
        g.listen = mock.Mock(return_value="จาก google")
        mic = types.SimpleNamespace(utterance=lambda **_: b"", noise=0.0)
        with mock.patch.dict(sys.modules, {"google_stt": g}), mock.patch.object(voice, "beep"), \
                mock.patch.object(voice_chat, "get_mic", lambda: mic), \
                mock.patch.object(ui, "listening"), mock.patch.object(ui, "idle"), \
                mock.patch.object(ui, "thinking"), mock.patch.object(ui, "heard"), redirect_stdout(io.StringIO()):
            out = voice_chat.listen_text(timeout=3, check_owner=False)
        return out, g.listen

    def test_listen_text_skips_google_on_headset(self):
        out, listen = self._listen_text()
        self.assertEqual(out, "จาก google")                     # ปกติ: ใช้ Google ได้
        listen.assert_called_once()
        voice_chat.HEADSET.set()
        out, listen = self._listen_text()
        listen.assert_not_called()                               # ฟังผ่านหูฟัง: ใช้ไมค์ของแอปที่สลับแล้ว
        self.assertEqual(out, "")

    def test_listen_once_skips_google_on_headset(self):
        g = types.ModuleType("google_stt")
        g.listen = mock.Mock(return_value=None)
        b = FakeBridge()
        with android_main_with(b) as am, mock.patch.dict(sys.modules, {"google_stt": g}), \
                mock.patch.object(am, "_cfg", lambda: types.SimpleNamespace(GEMINI_API_KEY="")), \
                mock.patch.object(voice, "stt_available", lambda: False):
            with self.assertRaises(RuntimeError):
                am.listen_once()
            g.listen.assert_called_once()
            g.listen.reset_mock()
            voice_chat.HEADSET.set()
            with self.assertRaises(RuntimeError):
                am.listen_once()
            g.listen.assert_not_called()


class TestAppWiring(unittest.TestCase):
    def read(self, *p):
        path = os.path.join(*p)
        if not os.path.exists(path):
            self.skipTest("ไม่มีโปรเจกต์แอป")
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_manifest(self):
        m = self.read(APP, "AndroidManifest.xml")
        for s in ("android.speech.action.WEB_SEARCH", "android.speech.action.VOICE_SEARCH_HANDS_FREE",
                  "android.intent.action.VOICE_COMMAND", "android.permission.MODIFY_AUDIO_SETTINGS"):
            self.assertIn(s, m)

    def test_headset_button(self):
        k = self.read(KT, "Headset.kt")
        for s in ("onMediaButtonEvent", "KEYCODE_HEADSETHOOK", "KEYCODE_MEDIA_PLAY_PAUSE", "USAGE_MEDIA",
                  'ListenActivity.start(c, "headset")', "isMusicActive"):
            self.assertIn(s, k)
        core = self.read(KT, "Core.kt")
        self.assertIn("Headset.start(this)", core)
        self.assertIn("Headset.stop()", core)

    def test_mic_routing(self):
        a = self.read(KT, "Audio.kt")
        for s in ("fun useHeadset", "setCommunicationDevice", "clearCommunicationDevice", "MODE_IN_COMMUNICATION",
                  "setPreferredDevice", '"route"'):
            self.assertIn(s, a)
        self.assertIn("fun micUseHeadset", self.read(KT, "Bridge.kt"))
        lst = self.read(KT, "Assistant.kt")
        self.assertIn('callAttr("panel_listen", src)', lst)
        self.assertIn("SearchManager.QUERY", lst)                 # แอปอื่นค้นเว็บ → ส่งต่อเบราว์เซอร์


if __name__ == "__main__":
    unittest.main()
