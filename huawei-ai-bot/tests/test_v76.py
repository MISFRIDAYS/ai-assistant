"""v76: ช่วงสั่งงานต่อเนื่อง (เรียกชื่อครั้งเดียว สั่งได้เรื่อยๆ จน "พอแล้ว") + ขั้นตอนบนแถบ JARVIS"""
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


class Ctx:
    pass


class TestVoiceSession(unittest.TestCase):
    def _run(self, heard, wake_each=False, idle=120.0):
        """heard: รายการสิ่งที่ไมค์ได้ยินทีละรอบ ("" = เงียบทั้งช่วง · callable = ทำอะไรแล้วคืนข้อความ)"""
        import voice_chat
        seq = list(heard)
        done = []

        def listen(**kw):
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
                mock.patch.object(voice_chat, "_screen_changed"), \
                mock.patch.object(voice_chat, "_vision_live", return_value=False), \
                mock.patch.object(voice_chat.voice, "say"), \
                mock.patch.dict(voice_chat.voice._last, {"logprob": None}), \
                mock.patch.object(config, "WAKE_EACH_TIME", wake_each), \
                mock.patch.object(config, "VOICE_SESSION_IDLE", idle), \
                mock.patch.object(config, "FOLLOWUP_SECONDS", min(idle, 15)), \
                mock.patch.object(config, "QUICK_COMMANDS", True), \
                mock.patch.object(voice_chat, "always_listen", return_value=False):
            voice_chat.conversation(Ctx(), first_text="เปิดไอจี")
        return done

    def test_silence_does_not_end_session(self):
        # เงียบหลายช่วง (แต่ละช่วง ~15 วิ) แล้วค่อยสั่งต่อ → ยังรับคำสั่งโดยไม่ต้องเรียกชื่อ
        done = self._run(["", "", "", "เข้าแชท heart", "", "ส่งว่า ฝันดี", "พอแล้ว"])
        self.assertEqual(done, ["เปิดไอจี", "เข้าแชท heart", "ส่งว่า ฝันดี"])

    def test_stop_words_end_session(self):
        for w in ("พอแล้ว", "ขอบคุณครับ", "แค่นี้แหละ", "เสร็จแล้ว"):
            done = self._run([w, "เปิดไลน์"])
            self.assertEqual(done, ["เปิดไอจี"], w)

    def test_close_button_ends_session(self):
        import voice_chat

        def tap_x():
            voice_chat.stop_session()
            return ""
        done = self._run([tap_x, "เปิดไลน์"])
        self.assertEqual(done, ["เปิดไอจี"])

    def test_long_silence_ends_session(self):
        t0 = time.time()
        done = self._run([], idle=0.4)
        self.assertEqual(done, ["เปิดไอจี"])
        self.assertLess(time.time() - t0, 3)

    def test_wake_each_time_still_one_command(self):
        done = self._run(["เปิดไลน์"], wake_each=True)
        self.assertEqual(done, ["เปิดไอจี"])

    def test_unclear_speech_after_long_quiet_is_ignored(self):
        import voice_chat
        clock = {"t": 1000.0}

        def later():
            clock["t"] += 60                     # ผ่านไป 1 นาที แล้วได้ยินเสียงไม่ชัด (ทีวี)
            voice_chat.voice._last["logprob"] = -0.7
            return "เปิดเพลงหน่อย"

        def clear():
            voice_chat.voice._last["logprob"] = -0.2
            return "เปิดยูทูบ"
        with mock.patch.object(voice_chat.time, "time", side_effect=lambda: clock["t"]):
            done = self._run([later, clear, "พอแล้ว"])
        self.assertEqual(done, ["เปิดไอจี", "เปิดยูทูบ"])


class TestStepLabels(unittest.TestCase):
    def test_labels(self):
        import ui
        self.assertEqual(ui.step_label("⚙️ open_app"), "เปิดแอป")
        self.assertEqual(ui.step_label("⚙️ open_chat"), "เข้าแชท")
        self.assertEqual(ui.step_label("⚙️ some_new_tool"), "กำลังทำ")
        self.assertEqual(ui.step_label("📚 ศึกษาแอป LINE"), "ศึกษาแอป LINE")

    def test_voice_status_reports_numbered_steps(self):
        import ui
        import voice_chat
        ctx = voice_chat.VoiceCtx.__new__(voice_chat.VoiceCtx)
        ctx.speaker = None
        ctx.steps = 0
        sent = []
        with mock.patch.object(ui, "_hook", side_effect=lambda st, txt="", extra=None: sent.append((st, txt)) or True):
            ctx.status("⚙️ open_app")
            ctx.status("⚙️ open_chat")
        self.assertEqual(sent, [("step", "1 · เปิดแอป"), ("step", "2 · เข้าแชท")])


if __name__ == "__main__":
    unittest.main()
