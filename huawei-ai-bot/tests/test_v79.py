"""v79: ไมค์ JARVIS บน MatePad — ตัวกรองเสียงของเครื่อง · ลายเสียงตามโหมดไมค์ · พูดแทรกแบบตรวจก่อนหยุด
· บอกสาเหตุจริงเมื่อไมค์เงียบ (ระบบพักไมค์ / แอปอื่นใช้) แล้วกลับมาฟังเองเมื่อเปิดแอป"""
import json
import os
import queue
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
import android_shim  # noqa: E402
import audio_stream  # noqa: E402
import speaker_id  # noqa: E402
import voice  # noqa: E402
import voice_chat  # noqa: E402


class MicBridge:
    """Bridge จำลองเฉพาะส่วนไมค์"""

    def __init__(self, info=None):
        self.calls = []
        self.info = info if info is not None else {}

    def micAllowed(self):
        return True

    def micSetClean(self, on):
        self.calls.append(("clean", on))

    def micStart(self):
        self.calls.append(("start",))
        return True

    def micStop(self):
        self.calls.append(("stop",))

    def micError(self):
        return ""

    def micInfo(self):
        return json.dumps(self.info)


class _Patched(unittest.TestCase):
    def setUp(self):
        self._p = []

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()

    def use(self, *patches):
        for p in patches:
            p.start()
            self._p.append(p)


# ---------------------------------------------------------------- A. ไมค์แบบตัดเสียงรบกวน

class TestAndroidMicClean(_Patched):
    def make(self, info, clean=True):
        b = MicBridge(info)
        self.use(mock.patch.object(android_shim, "bridge", return_value=b),
                 mock.patch.object(config, "MIC_CLEAN", clean),
                 mock.patch.object(audio_stream.AndroidMic, "_start_reader", lambda self: None))
        return audio_stream.AndroidMic(), b

    def test_sets_mode_before_start(self):
        _, b = self.make({"aec": True})
        self.assertEqual(b.calls[:2], [("clean", True), ("start",)])

    def test_raw_mode_when_switched_off(self):
        _, b = self.make({}, clean=False)
        self.assertEqual(b.calls[0], ("clean", False))

    def test_barge_factor_follows_echo_canceller(self):
        m, _ = self.make({"clean": True, "ns": True, "agc": True, "aec": True})
        self.assertEqual(m.barge_factor, config.BARGE_IN_FACTOR)
        m.b.info = {"clean": True, "aec": False}
        m.read_info()
        self.assertEqual(m.barge_factor, max(3.0, config.BARGE_IN_FACTOR))   # ไม่มีตัวตัดเสียงสะท้อน → ต้องดังกว่า

    def test_bad_info_is_ignored(self):
        m, b = self.make({})
        b.micInfo = lambda: True                    # Bridge รุ่นเก่า/ผิดรูปแบบ → ไม่ล้ม
        self.assertEqual(m.read_info(), {})
        self.assertGreaterEqual(m.barge_factor, 3.0)

    def test_watch_interrupt_uses_mic_factor(self):
        import math
        import struct

        def tone(a):
            return b"".join(struct.pack("<h", int(a * math.sin(i / 3))) for i in range(audio_stream.FRAME_SAMPLES))

        def fill(m):
            m.q = queue.Queue()
            for _ in range(40):
                m.q.put((tone(1000), True))       # เสียงลำโพงย้อนเข้าไมค์
            for _ in range(15):
                m.q.put((tone(6000), True))       # คนพูดแทรก ดังกว่า ~6 เท่า
        m = audio_stream.MicStream.__new__(audio_stream.MicStream)
        m.noise, m.dead = 50.0, None
        m.barge_factor = 2.0
        fill(m)
        self.assertIsNotNone(m.watch_interrupt(lambda: not m.q.empty()))
        m.barge_factor = 9.0                      # ไมค์ไม่มีตัวตัดเสียงสะท้อน (ตั้งเกณฑ์สูงมาก) → ไม่นับ
        fill(m)
        self.assertIsNone(m.watch_interrupt(lambda: not m.q.empty()))


# ---------------------------------------------------------------- B. ลายเสียงตรงกับโหมดไมค์

class TestVoiceprintPipe(_Patched):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()
        self.use(mock.patch.object(config, "DATA_DIR", self.dir),
                 mock.patch.object(config, "ANDROID_APP", True),
                 mock.patch.object(config, "MIC_CLEAN", True))
        speaker_id._cache["prof"] = None

    def tearDown(self):
        super().tearDown()
        speaker_id._cache["prof"] = None
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, prof):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            json.dump(prof, f)

    def read(self, name="voiceprint.json"):
        with open(os.path.join(self.dir, name), encoding="utf-8") as f:
            return json.load(f)

    def exists(self, name):
        return os.path.exists(os.path.join(self.dir, name))

    def test_enroll_records_pipe(self):
        vecs = iter([[1.0, 2.0, 3.0], [1.1, 2.1, 2.9], [0.9, 1.9, 3.1], [1.0, 2.2, 3.0]])
        with mock.patch.object(speaker_id, "features", lambda pcm: next(vecs)):
            speaker_id.enroll([b"a", b"b", b"c", b"d"])
        self.assertEqual(self.read()["pipe"], "clean1")

    def test_raw_profile_moved_aside_then_need_enroll(self):
        self.write("voiceprint.json", {"mean": [1], "std": [1], "threshold": 0.3})      # รุ่นเก่า = ไมค์ดิบ
        self.assertEqual(speaker_id.sync_pipe(), "need_enroll")
        self.assertFalse(self.exists("voiceprint.json"))
        self.assertTrue(self.exists("voiceprint.raw.json"))
        self.assertFalse(speaker_id.enrolled())
        self.assertTrue(speaker_id.mic_changed())
        self.assertEqual(speaker_id.sync_pipe(), "ok")                                  # เรียกซ้ำไม่พัง

    def test_switch_back_and_forth_without_reenroll(self):
        self.write("voiceprint.json", {"mean": [1], "std": [1], "threshold": 0.3, "pipe": "raw"})
        self.write("voiceprint.clean1.json", {"mean": [2], "std": [1], "threshold": 0.3, "pipe": "clean1"})
        self.assertEqual(speaker_id.sync_pipe(), "swapped")
        self.assertEqual(self.read()["pipe"], "clean1")
        self.assertTrue(speaker_id.enrolled())
        self.assertFalse(speaker_id.mic_changed())
        with mock.patch.object(config, "MIC_CLEAN", False):                             # ปิดสวิตช์ → ของเดิมกลับมา
            self.assertEqual(speaker_id.sync_pipe(), "swapped")
            self.assertEqual(self.read()["pipe"], "raw")
        self.assertTrue(self.exists("voiceprint.clean1.json"))

    def test_matching_profile_untouched(self):
        self.write("voiceprint.json", {"mean": [1], "std": [1], "threshold": 0.3, "pipe": "clean1"})
        self.assertEqual(speaker_id.sync_pipe(), "ok")
        self.assertTrue(self.exists("voiceprint.json"))

    def test_unreadable_profile_untouched(self):
        with open(os.path.join(self.dir, "voiceprint.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(speaker_id.sync_pipe(), "ok")
        self.assertTrue(self.exists("voiceprint.json"))

    def test_outside_app_does_nothing(self):
        self.write("voiceprint.json", {"mean": [1], "std": [1], "threshold": 0.3})
        with mock.patch.object(config, "ANDROID_APP", False):
            self.assertEqual(speaker_id.sync_pipe(), "ok")
        self.assertTrue(self.exists("voiceprint.json"))

    def test_gate_tells_user_on_bar_once(self):
        self.write("voiceprint.raw.json", {"mean": [1], "std": [1], "threshold": 0.3})
        done = []
        self.use(mock.patch.object(config, "REQUIRE_VOICE_ENROLL", True, create=True),
                 mock.patch.object(voice_chat.ui, "done", lambda m="": done.append(m)),
                 mock.patch.object(voice_chat, "_gate_ui", [0.0]),
                 mock.patch.object(voice_chat, "_gate_log", [0.0]))
        self.assertFalse(voice_chat.owner_voice(b"\x00" * 100))
        self.assertFalse(voice_chat.owner_voice(b"\x00" * 100))
        self.assertEqual(len(done), 1)                                                  # ไม่เตือนถี่
        self.assertIn("ลงทะเบียนเสียงใหม่", done[0])


# ---------------------------------------------------------------- C. พูดแทรกแบบตรวจก่อนหยุด

class FakeMic:
    def __init__(self):
        self.kw = None

    def utterance(self, **kw):
        self.kw = kw
        return b"\x00\x10" * 16000


class TestBargeIn(_Patched):
    def setUp(self):
        super().setUp()
        self.mic = FakeMic()
        self.ducks = []
        self.use(mock.patch.object(voice_chat, "get_mic", return_value=self.mic),
                 mock.patch.object(voice, "duck", lambda on: self.ducks.append(on) or True))
        self.speaker = types.SimpleNamespace(spoken=["วันนี้อากาศแจ่มใส อุณหภูมิสามสิบสององศา มีโอกาสฝนตกช่วงเย็น"])

    def run_check(self, heard, owner=True):
        with mock.patch.object(voice, "transcribe_pcm", return_value=heard), \
                mock.patch.object(voice_chat, "owner_voice", return_value=owner):
            return voice_chat.check_barge([b"x"], self.speaker)

    def test_echo_of_own_voice_keeps_talking(self):
        self.assertEqual(self.run_check("อุณหภูมิสามสิบสององศา"), "")
        self.assertEqual(self.ducks, [True, False])                     # ลดเสียงแล้วคืนความดัง

    def test_owner_new_command_interrupts(self):
        self.assertEqual(self.run_check("หยุดก่อน"), "หยุดก่อน")
        self.assertEqual(self.ducks, [True])                            # ยังเบาอยู่ ผู้เรียกจะหยุดเสียงเอง
        self.assertTrue(self.mic.kw["hear_through"])
        self.assertEqual(self.mic.kw["initial"], [b"x"])

    def test_other_person_keeps_talking(self):
        self.assertEqual(self.run_check("หยุดก่อน", owner=False), "")
        self.assertEqual(self.ducks, [True, False])

    def test_nothing_heard_keeps_talking(self):
        self.assertEqual(self.run_check(""), "")
        self.assertEqual(self.ducks, [True, False])

    def test_is_echo(self):
        spoken = "เปิดไฟห้องนอนให้แล้วครับ"
        self.assertTrue(voice_chat.is_echo("ไฟห้องนอนให้แล้ว", spoken))
        self.assertFalse(voice_chat.is_echo("ปิดแอร์ด้วย", spoken))
        self.assertFalse(voice_chat.is_echo("หยุด", ""))


class TestHearThrough(unittest.TestCase):
    def mic(self):
        m = audio_stream.MicStream.__new__(audio_stream.MicStream)
        m.q = queue.Queue()
        m.dead = None
        return m

    def test_speaking_frames_skipped_by_default(self):
        m = self.mic()
        m.q.put((b"\x01\x02" * audio_stream.FRAME_SAMPLES, True))
        self.assertEqual(m._frame(timeout=0.1), b"\x00\x00" * audio_stream.FRAME_SAMPLES)

    def test_hear_through_keeps_speaking_frames(self):
        m = self.mic()
        f = b"\x01\x02" * audio_stream.FRAME_SAMPLES
        m.q.put((f, True))
        m.hear_through = True
        self.assertEqual(m._frame(timeout=0.1), f)

    def test_utterance_resets_flag(self):
        m = self.mic()
        real = audio_stream.MicStream.utterance
        seen = []

        def inner(self, *a, **k):
            if k.get("hear_through"):
                return real(self, *a, **k)
            seen.append(self.hear_through)
            return b"ok"
        with mock.patch.object(audio_stream.MicStream, "utterance", inner):
            self.assertEqual(m.utterance(hear_through=True), b"ok")
        self.assertEqual(seen, [True])            # ระหว่างฟัง: รับท่อนช่วงลำโพงพูดด้วย
        self.assertFalse(m.hear_through)          # ฟังเสร็จ → กลับไปข้ามท่อนช่วงลำโพงพูดตามเดิม


class TestAnswerBarge(_Patched):
    """answer(): แอป → ตรวจก่อนหยุด / คอม-Termux (ลดเสียงไม่ได้) → หยุดทันทีแบบเดิม"""

    def setUp(self):
        super().setUp()
        self.use(mock.patch.object(config, "BARGE_IN", True))

    def fake_chat(self, reply, delay=0.4):
        def chat(chat_id, content, ctx, on_text=None):
            on_text(reply)
            time.sleep(delay)
            return reply
        return chat

    def test_echo_does_not_stop_answer(self):
        mic = audio_stream.MockMic()
        mic.interrupt_frames = [b"\x00\x10" * 480]
        checks = []
        self.use(mock.patch.object(voice_chat, "get_mic", return_value=mic),
                 mock.patch.object(voice, "can_duck", return_value=True),
                 mock.patch.object(voice_chat, "check_barge", lambda f, s: checks.append(f) or ""),
                 mock.patch.object(voice_chat.agent, "chat", self.fake_chat("ตอบยาวๆ ครับ")))
        ctx = voice_chat.VoiceCtx(111)
        self.assertIsNone(voice_chat.answer("เล่าเรื่อง", ctx))      # พูดจนจบ ไม่ถูกตัด
        self.assertEqual(len(checks), 1)

    def test_owner_interrupt_returns_new_text(self):
        mic = audio_stream.MockMic()
        mic.interrupt_frames = [b"\x00\x10" * 480]
        ducks = []
        self.use(mock.patch.object(voice_chat, "get_mic", return_value=mic),
                 mock.patch.object(voice, "can_duck", return_value=True),
                 mock.patch.object(voice, "duck", lambda on: ducks.append(on) or True),
                 mock.patch.object(voice_chat, "check_barge", lambda f, s: "หยุด"),
                 mock.patch.object(voice_chat.agent, "chat", self.fake_chat("ตอบยาวๆ ครับ", delay=2)))
        ctx = voice_chat.VoiceCtx(111)
        self.assertEqual(voice_chat.answer("เล่าเรื่อง", ctx), "หยุด")
        self.assertEqual(ducks[-1], False)                              # คืนความดังให้คำตอบถัดไป

    def test_no_duck_stops_immediately(self):
        mic = audio_stream.MockMic()
        mic.interrupt_frames = [b"\x00\x10" * 480]
        self.use(mock.patch.object(voice_chat, "get_mic", return_value=mic),
                 mock.patch.object(voice, "can_duck", return_value=False),
                 mock.patch.object(voice_chat, "check_barge", side_effect=AssertionError("ไม่ควรเรียก")),
                 mock.patch.object(voice, "transcribe_pcm", return_value="ปิดเพลง"),
                 mock.patch.object(voice_chat.agent, "chat", self.fake_chat("ตอบยาวๆ ครับ", delay=2)))
        ctx = voice_chat.VoiceCtx(111)
        self.assertEqual(voice_chat.answer("เล่าเรื่อง", ctx), "ปิดเพลง")


# ---------------------------------------------------------------- D. ไมค์เงียบไปเอง

class SilentMic:
    def __init__(self, info, silent=30.0):
        self.info = info
        self.silent = silent
        self.restarts = 0

    def silent_for(self):
        return self.silent

    def read_info(self):
        return self.info

    def restart(self):
        self.restarts += 1
        return True


class NotifBridge:
    def __init__(self):
        self.posted = []
        self.cancelled = []

    def postNotif(self, nid, title, text):
        self.posted.append((nid, title))

    def cancelNotif(self, nid):
        self.cancelled.append(nid)


class TestMicWatch(_Patched):
    def setUp(self):
        super().setUp()
        self.b = NotifBridge()
        self.done = []
        self.use(mock.patch.object(config, "ANDROID_APP", True),
                 mock.patch.object(android_shim, "bridge", return_value=self.b),
                 mock.patch.object(voice_chat.ui, "done", lambda m="": self.done.append(m)))
        self.ctx = types.SimpleNamespace(tg=None, chat_id=None)

    def test_block_reason(self):
        self.assertEqual(voice_chat.mic_block_reason(SilentMic({"silenced": True, "others": 0})), "system")
        self.assertEqual(voice_chat.mic_block_reason(SilentMic({"silenced": True, "others": 1})), "other")
        self.assertEqual(voice_chat.mic_block_reason(SilentMic({"running": False})), "system")
        self.assertEqual(voice_chat.mic_block_reason(SilentMic({})), "")
        self.assertEqual(voice_chat.mic_block_reason(object()), "")

    def test_system_pause_posts_notification_once(self):
        mic = SilentMic({"silenced": True, "others": 0})
        with mock.patch.object(voice_chat, "MIC", mic):
            w = voice_chat.mic_watch_once(self.ctx, False)
            w = voice_chat.mic_watch_once(self.ctx, w)
        self.assertTrue(w)
        self.assertEqual([n for n, _ in self.b.posted], [voice_chat.MIC_PAUSED_NOTIF])
        self.assertEqual(self.done, [voice_chat.MSG_SYS_PAUSED])

    def test_other_app_uses_old_message(self):
        mic = SilentMic({"silenced": True, "others": 2})
        with mock.patch.object(voice_chat, "MIC", mic):
            voice_chat.mic_watch_once(self.ctx, False)
        self.assertEqual(self.b.posted, [])
        self.assertEqual(self.done, [voice_chat.MSG_OTHER_APP])

    def test_recovery_cancels_notification(self):
        mic = SilentMic({}, silent=0.5)
        with mock.patch.object(voice_chat, "MIC", mic):
            self.assertFalse(voice_chat.mic_watch_once(self.ctx, True))
        self.assertIn(voice_chat.MIC_PAUSED_NOTIF, self.b.cancelled)

    def test_short_silence_is_not_blocked(self):
        mic = SilentMic({"silenced": True}, silent=3)
        with mock.patch.object(voice_chat, "MIC", mic):
            self.assertFalse(voice_chat.mic_watch_once(self.ctx, False))
        self.assertEqual(self.done, [])


class TestAppForeground(_Patched):
    """android_main.app_foreground: แอปขึ้นจอ → เปิดไมค์ใหม่เฉพาะตอนไมค์เงียบ/ถูกพัก"""

    def setUp(self):
        super().setUp()
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        p = os.path.join(os.path.dirname(here), "aibot-app", "app", "src", "main", "python")
        if not os.path.exists(os.path.join(p, "android_main.py")):
            self.skipTest("ไม่มีโปรเจกต์แอป")
        self.b = NotifBridge()
        self.b.filesDir = lambda: tempfile.gettempdir()
        self.b.log = lambda m: None
        java = types.ModuleType("java")
        java.jclass = lambda name: self.b
        self.use(mock.patch.dict(sys.modules, {"java": java}), mock.patch.dict(os.environ))
        sys.path.insert(0, p)
        self.addCleanup(lambda: sys.path.remove(p))
        sys.modules.pop("android_main", None)
        self.addCleanup(lambda: sys.modules.pop("android_main", None))
        import android_main
        self.am = android_main
        self.use(mock.patch.object(android_main, "setup", lambda: None),
                 mock.patch.object(android_main, "sync_voiceprint", lambda: "ok"),
                 mock.patch.object(android_main.time, "sleep", lambda s: None))

    def run_with(self, mic):
        vc = types.SimpleNamespace(MIC=mic, MIC_PAUSED_NOTIF=voice_chat.MIC_PAUSED_NOTIF)
        with mock.patch.dict(sys.modules, {"voice_chat": vc}):
            return self.am.app_foreground()

    def test_restarts_silenced_mic(self):
        mic = SilentMic({"silenced": True}, silent=20)
        self.assertTrue(self.run_with(mic))
        self.assertEqual(mic.restarts, 1)
        self.assertIn(voice_chat.MIC_PAUSED_NOTIF, self.b.cancelled)

    def test_leaves_working_mic_alone(self):
        mic = SilentMic({"silenced": False}, silent=0.2)
        self.assertFalse(self.run_with(mic))
        self.assertEqual(mic.restarts, 0)

    def test_no_voice_yet(self):
        self.assertFalse(self.run_with(None))


class TestDuck(_Patched):
    def test_app_player_changes_volume(self):
        vols = []
        b = types.SimpleNamespace(playVolume=lambda v: vols.append(v))
        self.use(mock.patch.object(config, "MOCK_PHONE", False),
                 mock.patch.object(voice, "_player", return_value="app"),
                 mock.patch.object(android_shim, "bridge", return_value=b))
        self.assertTrue(voice.duck(True))
        self.assertTrue(voice.duck(False))
        self.assertEqual(vols, [voice.DUCK_VOLUME, 1.0])

    def test_other_players_do_nothing(self):
        self.use(mock.patch.object(config, "MOCK_PHONE", False),
                 mock.patch.object(voice, "_player", return_value="termux"))
        self.assertFalse(voice.can_duck())
        self.assertFalse(voice.duck(True))

    def test_mock_never_ducks(self):
        self.assertFalse(voice.can_duck())


if __name__ == "__main__":
    unittest.main()
