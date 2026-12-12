"""v78: MatePad 11.5 (Wi-Fi อย่างเดียว) — Wi-Fi หลุด → บอกทันที ไม่ไล่ลองถอดเสียง/AI จนหมดเวลา"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
import android_shim  # noqa: E402


class NetBridge:
    def __init__(self, up=True, boom=False):
        self.up = up
        self.boom = boom
        self.calls = 0

    def netUp(self):
        self.calls += 1
        if self.boom:
            raise RuntimeError("no service")
        return self.up


def _reset_net():
    android_shim._net.update(t=0.0, up=True)


def _in_app(bridge):
    """จำลองว่าอยู่ในแอป APK (ไม่ใช่โหมดทดสอบ) พร้อม Bridge ตัวจำลอง"""
    return [mock.patch.object(config, "ANDROID_APP", True), mock.patch.object(config, "MOCK_PHONE", False),
            mock.patch.object(android_shim, "bridge", return_value=bridge)]


class _Patched(unittest.TestCase):
    def setUp(self):
        _reset_net()
        self._p = []

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        _reset_net()

    def use(self, patches):
        for p in patches:
            p.start()
            self._p.append(p)


class TestOnline(_Patched):
    def test_outside_app_always_online(self):
        b = NetBridge(up=False)
        with mock.patch.object(config, "ANDROID_APP", False), \
                mock.patch.object(android_shim, "bridge", return_value=b):
            self.assertTrue(android_shim.online())
        self.assertEqual(b.calls, 0)

    def test_mock_phone_always_online(self):
        b = NetBridge(up=False)
        with mock.patch.object(config, "ANDROID_APP", True), mock.patch.object(config, "MOCK_PHONE", True), \
                mock.patch.object(android_shim, "bridge", return_value=b):
            self.assertTrue(android_shim.online())
        self.assertEqual(b.calls, 0)

    def test_asks_bridge_and_caches(self):
        b = NetBridge(up=False)
        self.use(_in_app(b))
        self.assertFalse(android_shim.online())
        self.assertFalse(android_shim.online())
        self.assertEqual(b.calls, 1)                       # ภายใน 3 วิ ใช้ค่าที่จำไว้
        b.up = True
        android_shim._net["t"] = time.time() - 10          # หมดอายุแคช → ถามใหม่
        self.assertTrue(android_shim.online())
        self.assertEqual(b.calls, 2)

    def test_bridge_error_counts_as_online(self):
        self.use(_in_app(NetBridge(boom=True)))
        self.assertTrue(android_shim.online())


class TestTranscribeOffline(_Patched):
    def setUp(self):
        super().setUp()
        import voice
        self.voice = voice
        self.use(_in_app(NetBridge(up=False)))
        self.use([mock.patch.multiple(config, GROQ_API_KEY="g", LOCAL_STT_URL="", STT_PROVIDER="auto")])
        self.engines = [mock.patch.object(voice, n) for n in
                        ("_transcribe_groq", "_transcribe_local", "_transcribe_cf", "_transcribe_nano",
                         "_transcribe_gemini")]
        self.mocks = [p.start() for p in self.engines]
        self._p.extend(self.engines)

    def test_wake_returns_empty_without_trying_engines(self):
        t0 = time.time()
        self.assertEqual(self.voice.transcribe("x.wav", wake=True), "")
        self.assertLess(time.time() - t0, 0.5)
        self.assertEqual(self.voice._last.get("why"), "Wi-Fi หลุด")
        for m in self.mocks:
            m.assert_not_called()

    def test_command_raises_clear_error(self):
        with self.assertRaises(self.voice.VoiceError) as cm:
            self.voice.transcribe("x.wav")
        self.assertIn("Wi-Fi", str(cm.exception))
        for m in self.mocks:
            m.assert_not_called()

    def test_online_still_transcribes(self):
        android_shim._net.update(t=time.time(), up=True)
        self.mocks[0].return_value = "เปิดเพลง"
        with mock.patch.object(self.voice, "stt_chain", return_value=["groq"]):
            self.assertEqual(self.voice.transcribe("x.wav"), "เปิดเพลง")
        self.mocks[0].assert_called_once()


class TestChatOffline(_Patched):
    def test_reply_at_once_without_llm(self):
        import agent
        self.use(_in_app(NetBridge(up=False)))
        with mock.patch.object(agent, "_chat_locked") as inner, mock.patch.object(agent, "call_llm") as llm:
            t0 = time.time()
            reply = agent.chat(111, "สรุปข่าววันนี้", None)
        self.assertLess(time.time() - t0, 0.5)
        self.assertIn("Wi-Fi", reply)
        inner.assert_not_called()
        llm.assert_not_called()

    def test_online_goes_through(self):
        import agent
        self.use(_in_app(NetBridge(up=True)))
        with mock.patch.object(agent, "_chat_locked", return_value="ได้เลยครับ") as inner, \
                mock.patch.object(agent, "_screen_changed"):
            reply = agent.chat(111, "สวัสดี", None)
        inner.assert_called_once()
        self.assertIn("ได้เลย", reply)


class TestWakeOfflineGate(_Patched):
    def setUp(self):
        super().setUp()
        import voice_chat
        self.vc = voice_chat
        voice_chat._NET_NOTE[0] = 0.0

    def tearDown(self):
        self.vc._NET_NOTE[0] = 0.0
        super().tearDown()

    def test_online_lets_audio_through(self):
        self.use(_in_app(NetBridge(up=True)))
        self.assertFalse(self.vc._offline_gate())

    def test_offline_skips_and_tells_once_per_minute(self):
        self.use(_in_app(NetBridge(up=False)))
        with mock.patch.object(self.vc.ui, "done") as done:
            self.assertTrue(self.vc._offline_gate())
            self.assertTrue(self.vc._offline_gate())
            self.assertTrue(self.vc._offline_gate())
            self.assertEqual(done.call_count, 1)               # ไม่สแปมแถบ JARVIS
            self.assertIn("Wi-Fi", done.call_args[0][0])
            self.vc._NET_NOTE[0] = time.time() - self.vc.NET_NOTE_EVERY - 1
            self.assertTrue(self.vc._offline_gate())
            self.assertEqual(done.call_count, 2)

    def test_stt_error_message_is_plain_for_wifi(self):
        self.vc._STT_WARN[0] = 0.0
        with mock.patch.object(self.vc.ui, "done") as done:
            self.vc._tell_stt_error(self.vc.voice.VoiceError(android_shim.OFFLINE_MSG))
        msg = done.call_args[0][0]
        self.assertTrue(msg.startswith("📶"))
        self.assertNotIn("Whisper", msg)
        self.vc._STT_WARN[0] = 0.0


if __name__ == "__main__":
    unittest.main()
