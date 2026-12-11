"""v77: ตรวจทั้งแอป — ไม่ดันแอป/หน้ากล้องไปเบื้องหลังตอนอ่านจอ · ✕ หยุดจริง · ไม่รอคอมที่ปิดอยู่ · แถบไม่กระตุก"""
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402


class Ctx:
    pass


class FakeBridge:
    def __init__(self, own=False):
        self.own = own
        self.calls = []

    def ownUiFront(self):
        return self.own

    def assistant(self, state, text):
        self.calls.append((state, text))

    def currentActivity(self):
        return "DirectThreadActivity"


ITEMS = [{"text": "heart", "desc": "", "click": True, "edit": False, "x": 300, "y": 60, "id": "",
          "box": (0, 0, 1000, 120)},
         {"text": "", "desc": "ข้อความ", "click": True, "edit": True, "x": 500, "y": 1900, "id": "composer",
          "box": (0, 1850, 1000, 1950)}]


class TestScreenReadKeepsOwnAppInFront(unittest.TestCase):
    """อ่านจอ = ถอยแอปไปเบื้องหลัง → ห้ามอ่านตอนหน้าจอของ JARVIS เอง (แชท/กล้อง) อยู่ข้างหน้า"""

    def setUp(self):
        import screen_context
        self.sc = screen_context
        self._saved = dict(screen_context._last)
        screen_context._last.update(t=0.0, snap=None, busy=False, dirty=0.0)

    def tearDown(self):
        self.sc._last.clear()
        self.sc._last.update(self._saved)

    def _patches(self, own):
        import android_shim
        import phone_tools
        return [mock.patch.object(config, "ANDROID_APP", True), mock.patch.object(config, "MOCK_PHONE", False),
                mock.patch.object(android_shim, "bridge", return_value=FakeBridge(own=own)),
                mock.patch.object(phone_tools, "_fg", return_value="com.instagram.android")]

    def _with(self, own, fn):
        ps = self._patches(own)
        for p in ps:
            p.start()
        try:
            with mock.patch.object(self.sc, "_items", return_value=ITEMS) as items:
                return fn(), items
        finally:
            for p in reversed(ps):
                p.stop()

    def test_no_screen_read_while_jarvis_is_in_front(self):
        snap, items = self._with(True, self.sc.snapshot)
        self.assertIsNone(snap)
        items.assert_not_called()

    def test_typed_chat_in_app_does_not_read_screen(self):
        # พิมพ์ในแชทของแอป → agent ขอ recent(fresh_age=6) → ต้องไม่อ่านจอ (แอปจะหลุดไปเบื้องหลัง)
        text, items = self._with(True, lambda: self.sc.recent(fresh_age=6))
        self.assertEqual(text, "")
        items.assert_not_called()

    def test_reads_screen_when_other_app_in_front(self):
        snap, items = self._with(False, self.sc.snapshot)
        items.assert_called()
        self.assertEqual(snap["pkg"], "com.instagram.android")

    def test_own_front_false_without_bridge(self):
        import android_shim
        with mock.patch.object(android_shim, "bridge", side_effect=RuntimeError("no app")):
            self.assertFalse(self.sc._own_front())


class TestSessionDetails(unittest.TestCase):
    def _run(self, heard, beep=False):
        import voice_chat
        seq = list(heard)
        done, scans, beeps = [], [], []

        def listen(**kw):
            beeps.append(kw.get("beep"))
            if not seq:
                time.sleep(0.05)
                return ""
            x = seq.pop(0)
            return x() if callable(x) else x

        def quick(text, ctx):
            done.append(text)
            return "ok"
        with mock.patch.object(voice_chat, "listen_text", side_effect=listen), \
                mock.patch.object(voice_chat, "quick_command", side_effect=quick), \
                mock.patch.object(voice_chat, "answer", return_value=None), \
                mock.patch.object(voice_chat, "_screen_changed",
                                  side_effect=lambda scan=False: scans.append(scan)), \
                mock.patch.object(voice_chat, "_vision_live", return_value=False), \
                mock.patch.object(voice_chat.voice, "say"), \
                mock.patch.dict(voice_chat.voice._last, {"logprob": None}), \
                mock.patch.object(config, "WAKE_EACH_TIME", False), \
                mock.patch.object(config, "VOICE_SESSION_IDLE", 120.0), \
                mock.patch.object(config, "VOICE_BEEP", beep), \
                mock.patch.object(config, "QUICK_COMMANDS", True), \
                mock.patch.object(voice_chat, "always_listen", return_value=False):
            voice_chat.conversation(Ctx(), first_text="เปิดไอจี")
        return done, scans, beeps

    def test_screen_scanned_once_per_command_not_every_quiet_chunk(self):
        done, scans, _ = self._run(["", "", "เข้าแชท heart", "", "", "พอแล้ว"])
        self.assertEqual(done, ["เปิดไอจี", "เข้าแชท heart"])
        self.assertEqual(scans.count(True), 2)             # หลังแต่ละคำสั่ง 1 ครั้ง (เดิม: ทุก 15 วิที่เงียบ)

    def test_close_button_while_listening_drops_the_command(self):
        import voice_chat

        def tap_x_then_speak():
            voice_chat.stop_session()                       # แตะ ✕ แล้วยังพูดต่อในช่วงฟังเดิม
            return "เปิดไลน์"
        done, _, _ = self._run([tap_x_then_speak, "เปิดยูทูบ"])
        self.assertEqual(done, ["เปิดไอจี"])

    def test_beep_only_after_a_command(self):
        _, _, beeps = self._run(["", "", "พอแล้ว"], beep=True)
        self.assertEqual(beeps, [True, False, False])


class TestPcOffNoWait(unittest.TestCase):
    """คอมที่บ้านปิด → เช็กอยู่เบื้องหลัง คำสั่งเสียงไม่ต้องรอหมดเวลาเชื่อมต่อ"""
    URLS = "http://100.1.2.3:8765,http://192.168.1.50:8765"

    def setUp(self):
        import voice
        self.voice = voice
        voice._off.pop("local", None)
        for k in ("local_url", "local_fail"):
            voice._last.pop(k, None)

    tearDown = setUp

    def _cfg(self):
        return mock.patch.multiple(config, LOCAL_STT_URL=self.URLS, GROQ_API_KEY="g", CF_ACCOUNT_ID="",
                                   CF_API_TOKEN="", CLOUD_API_KEY="", GEMINI_API_KEY="", STT_PROVIDER="auto",
                                   MOCK_PHONE=False)

    def test_probe_dead_skips_pc_without_waiting(self):
        v = self.voice
        with self._cfg(), mock.patch.object(v, "_tcp_alive", return_value=False), \
                mock.patch.object(v, "_transcribe_local") as local, \
                mock.patch.object(v, "_transcribe_groq", return_value="เปิดเพลง"):
            self.assertIsNone(v.probe_local())
            self.assertEqual(v.stt_chain(), ["groq"])
            t0 = time.time()
            self.assertEqual(v.transcribe("x.wav"), "เปิดเพลง")
            self.assertLess(time.time() - t0, 0.5)
            local.assert_not_called()

    def test_probe_alive_uses_pc_again(self):
        v = self.voice
        v._off["local"] = time.time() + 600
        v._last["local_fail"] = "connect"
        with self._cfg(), mock.patch.object(v, "_tcp_alive", side_effect=lambda u, timeout=1.0: "192.168" in u):
            self.assertIn("192.168.1.50", v.probe_local())
            self.assertEqual(v.stt_chain(), ["local", "groq"])
        self.assertIn("192.168.1.50", v._last["local_url"])

    def test_pc_slow_or_error_stays_paused(self):
        # คอมเปิดอยู่แต่ตอบช้า/error → พอร์ตต่อได้ก็ยังพักไว้ (ไม่ให้ทุกประโยครอ 15 วิ)
        v = self.voice
        v._off["local"] = time.time() + 600
        v._last["local_fail"] = "other"
        with self._cfg(), mock.patch.object(v, "_tcp_alive", return_value=True):
            v.probe_local()
            self.assertEqual(v.stt_chain(), ["groq"])

    def test_failure_kind_recorded(self):
        import requests
        v = self.voice
        f = os.path.join(tempfile.mkdtemp(), "u.wav")
        open(f, "wb").write(b"RIFF")

        def run(exc):
            class S:
                def post(_s, url, **kw):
                    raise exc
            with self._cfg(), mock.patch.object(v, "_session", return_value=S()):
                with self.assertRaises(v.VoiceError):
                    v._transcribe_local(f)
            return v._last["local_fail"]
        self.assertEqual(run(requests.ConnectTimeout("off")), "connect")
        self.assertEqual(run(requests.ReadTimeout("slow")), "other")

    def test_watch_not_started_in_tests(self):
        v = self.voice
        with mock.patch.object(config, "MOCK_PHONE", True), mock.patch.object(threading, "Thread") as th:
            v.start_local_watch()
        th.assert_not_called()


class TestOllamaReachNoWait(unittest.TestCase):
    def setUp(self):
        import agent
        self.agent = agent
        self._saved = dict(agent._reach)

    def tearDown(self):
        self.agent._reach.clear()
        self.agent._reach.update(self._saved)

    def test_stale_result_answers_now_and_refreshes_in_background(self):
        a = self.agent
        url = "http://192.168.1.50:11434"
        a._reach.update(t=time.time() - 120, ok=False, url=url)
        started = threading.Event()

        def slow_probe():
            started.set()
            time.sleep(0.4)
            a._reach.update(t=time.time(), ok=True, url=url)
            return True
        with mock.patch.object(config, "OLLAMA_URL", url), mock.patch.object(config, "MOCK_PHONE", False), \
                mock.patch.object(a, "_probe_ollama", side_effect=slow_probe):
            t0 = time.time()
            self.assertFalse(a.ollama_reachable())          # ผลเดิม ตอบทันที
            self.assertLess(time.time() - t0, 0.2)
            self.assertTrue(started.wait(2))
            time.sleep(0.6)
            self.assertTrue(a.ollama_reachable())           # เช็กใหม่เบื้องหลังเสร็จแล้ว

    def test_new_address_checked_right_away(self):
        a = self.agent
        a._reach.update(t=time.time(), ok=True, url="http://old:11434")
        with mock.patch.object(config, "OLLAMA_URL", "http://new:11434"), mock.patch.object(config, "MOCK_PHONE", False), \
                mock.patch.object(a, "_probe_ollama", return_value=False) as p:
            self.assertFalse(a.ollama_reachable())
        p.assert_called_once()


class TestBarNotFlooded(unittest.TestCase):
    def test_streamed_answer_throttled_but_done_is_complete(self):
        import android_shim
        import ui
        b = FakeBridge()
        with mock.patch.object(config, "ANDROID_APP", True), mock.patch.object(android_shim, "bridge", return_value=b):
            ui.listening()
            text = ""
            for ch in "สวัสดีครับ วันนี้มีอะไรให้ช่วยไหมครับ":
                text += ch
                ui.speaking(text)
            ui.done("")
        speaks = [c for c in b.calls if c[0] == "speak"]
        self.assertGreaterEqual(len(speaks), 1)
        self.assertLess(len(speaks), 5)                      # ไม่ยิงทุกตัวอักษร (เดิม ~35 ครั้ง)
        self.assertEqual(b.calls[-1], ("done", text))         # คำตอบเต็มยังแสดงครบ


if __name__ == "__main__":
    unittest.main()
