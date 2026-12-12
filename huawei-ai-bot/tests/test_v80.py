"""v80: จากภาพหน้าจอผู้ใช้ (MatePad) — IG แจ้ง "ส่งไม่สำเร็จ" ทั้งที่ "เพิ่งส่ง" แล้ว · ไมค์ถอดเป็น "โน้ตของคุณ, แค่สงสัย…"
(คำบนจอหลุดเข้าไปเป็นคำใบ้ Whisper) · "เทศวิส" ไม่ปลุก · app_brain สแปม log · thread ล้มแล้วไม่มีใครเห็น"""
import io
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
import android_shim  # noqa: E402
import app_brain  # noqa: E402
import audio_stream  # noqa: E402
import screen_tools  # noqa: E402
import share_tools  # noqa: E402
import skills  # noqa: E402
import voice  # noqa: E402
import voice_chat  # noqa: E402

HEAD = ('<?xml version="1.0"?><hierarchy><node text="" class="x" bounds="[0,0][1838,1570]" '
        'clickable="false" content-desc="" resource-id="">')
TAIL = "</node></hierarchy>"
SEND = ["input", "tap", "1670", "1490"]
BACK = ["input", "keyevent", "4"]
ENTER = ["input", "keyevent", "66"]


def node(text, box, cls="t", rid="", click="true"):
    (x1, y1), (x2, y2) = box
    return (f'<node text="{text}" class="{cls}" bounds="[{x1},{y1}][{x2},{y2}]" clickable="{click}" '
            f'content-desc="" resource-id="{rid}"/>')


def chat_xml(typed="", bubble=""):
    """ห้องแชท IG: ชื่อด้านบน · (ฟองข้อความ) · ช่องพิมพ์ + ปุ่มส่งแถวล่าง"""
    out = HEAD + node("ม่อน", ((700, 40), (900, 100)), rid="com.instagram.android:id/thread_title")
    if bubble:
        out += node(bubble, ((1300, 1200), (1600, 1260)), click="false")
    out += node(typed, ((700, 1450), (1600, 1530)), cls="android.widget.EditText",
                rid="com.instagram.android:id/row_thread_composer_edittext")
    out += node("ส่ง", ((1620, 1450), (1720, 1530)))
    return out + TAIL


def inbox_xml(sub="เพิ่งส่ง"):
    """หน้ารายการแชท IG (ไม่มีช่องพิมพ์)"""
    return (HEAD + node("โน้ตของคุณ", ((640, 420), (760, 450)))
            + node("ม่อน", ((737, 530), (900, 560))) + node(sub, ((737, 565), (900, 590)))
            + node("Wanchaporn Panprasit", ((737, 650), (1000, 680)))
            + node("รอที่ปั้มนะ · 1 ชม.", ((737, 685), (1000, 710))) + TAIL)


class _Isolated(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self._p = [mock.patch.object(config, "DATA_DIR", self.dir), mock.patch("time.sleep")]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)


# ---------------------------------------------------------------- 1) ส่งแชท: ตรวจผลให้แน่ก่อนตัดสิน

class TestSendVerify(_Isolated):
    def run_send(self, screens, to="ม่อน", msg="อีสาน"):
        """screens: ลำดับหน้าจอหลังกดส่ง (อ่านจอแต่ละครั้งได้หน้าถัดไป ค้างที่หน้าสุดท้าย) · BACK → after_back"""
        st = {"cur": chat_xml(msg), "queue": [], "after_back": None}
        calls = []

        def adb(args, timeout=30, quote=False):
            calls.append(list(args))
            if args[:2] == ["uiautomator", "dump"]:
                if st["queue"]:
                    st["cur"] = st["queue"].pop(0)
                return st["cur"]
            if args == SEND:
                st["queue"] = list(screens["after_send"])
            if args == BACK and screens.get("after_back"):
                st["queue"] = list(screens["after_back"])
            return "ok"
        with mock.patch.object(screen_tools, "adb_shell", side_effect=adb):
            ok, info = share_tools._send_in_chat("instagram", msg, None, to=to)
        return ok, info, calls

    def test_left_chat_but_inbox_says_just_sent(self):
        """เคสจริงในภาพ: กดส่งแล้วจอไปหน้ารายการแชท ขึ้น 'ม่อน · เพิ่งส่ง' → สำเร็จ ห้ามกด BACK/Enter/ส่งซ้ำ"""
        ok, info, calls = self.run_send({"after_send": [inbox_xml("เพิ่งส่ง")]})
        self.assertTrue(ok, info)
        self.assertNotIn(BACK, calls)
        self.assertNotIn(ENTER, calls)
        self.assertEqual(calls.count(SEND), 1)

    def test_inbox_shows_my_message(self):
        ok, info, calls = self.run_send({"after_send": [inbox_xml("คุณ: อีสาน · 1 นาที")]})
        self.assertTrue(ok, info)
        self.assertNotIn(BACK, calls)

    def test_slow_clear_is_sent(self):
        """แอปล้างช่องพิมพ์ช้า (อ่านจอรอบแรกยังเห็นข้อความ) → ตรวจซ้ำแล้วสำเร็จ ไม่กดปุ่มอื่น"""
        ok, info, calls = self.run_send({"after_send": [chat_xml("อีสาน"), chat_xml("")]})
        self.assertTrue(ok, info)
        self.assertEqual(calls.count(SEND), 1)
        self.assertNotIn(ENTER, calls)

    def test_new_bubble_is_sent(self):
        """ช่องพิมพ์ยังโชว์ข้อความเก่า (แคช) แต่ฟองข้อความขึ้นแล้ว → ส่งแล้ว"""
        ok, info, calls = self.run_send({"after_send": [chat_xml("อีสาน", bubble="อีสาน")]})
        self.assertTrue(ok, info)
        self.assertNotIn(ENTER, calls)

    def test_lost_stops_without_tapping_more(self):
        """กดแล้วหลุดไปหน้าอื่น กด BACK แล้วก็ยังไม่ใช่ห้องแชท → หยุด (ไม่แตะอะไรบนหน้าอื่น ไม่กด Enter)"""
        other = inbox_xml("ใช้งานเมื่อ 2 ชั่วโมงที่แล้ว")
        ok, info, calls = self.run_send({"after_send": [other], "after_back": [other]})
        self.assertFalse(ok)
        self.assertTrue(info.startswith(share_tools.UNSURE), info)
        self.assertEqual(calls.count(BACK), 1)
        self.assertNotIn(ENTER, calls)
        self.assertEqual([c for c in calls if c[:2] == ["input", "tap"]], [SEND])

    def test_really_not_sent_still_reported(self):
        ok, info, calls = self.run_send({"after_send": [chat_xml("อีสาน")]})
        self.assertFalse(ok)
        self.assertFalse(info.startswith(share_tools.UNSURE))
        self.assertIn(ENTER, calls)

    def test_unsure_tells_ai_not_to_resend(self):
        with mock.patch.object(share_tools, "_adb", return_value=True), \
                mock.patch.object(share_tools, "_items",
                                  return_value=screen_tools._elements(
                                      __import__("xml.etree.ElementTree", fromlist=["x"]).fromstring(chat_xml()))), \
                mock.patch.object(share_tools, "_clear_box"), \
                mock.patch.object(screen_tools, "adb_shell", return_value="ok"), \
                mock.patch.object(screen_tools, "type_text", return_value="OK"), \
                mock.patch("phone_tools._fg", return_value="com.instagram.android"), \
                mock.patch.object(share_tools, "_send_in_chat", return_value=(False, share_tools.UNSURE + " (x)")):
            res = share_tools.send_here("อีสาน", None)
        self.assertTrue(res.startswith("⚠️"), res)
        self.assertIn("อย่าส่งซ้ำ", res)


# ---------------------------------------------------------------- 2) คำใบ้ถอดเสียง: เฉพาะชื่อที่ยืนยันแล้ว

class TestSttNames(_Isolated):
    def test_ui_text_is_not_a_name(self):
        for t in ("โน้ตของคุณ", "เพิ่งส่ง", "ใช้งานเมื่อ 2 ชั่วโมงที่แล้ว", "แสดงความรู้สึก 😝 ต่อข้อความของคุณ · 14 ชม.",
                  "ผู้ใช้ 2 คนใช้งานเมื่อ 1 ชั่วโมงที่แล้ว", "1 ชม.", "ส่งแล้ว"):
            self.assertFalse(skills.looks_like_name(t), t)
        for t in ("ม่อน", "ภรรยา(คนเจก)", "Wanchaporn Panprasit", "jaytaro_", "ryn.aries", "Notebook"):
            self.assertTrue(skills.looks_like_name(t), t)

    def test_inbox_scrape_never_reaches_whisper(self):
        items = screen_tools._elements(__import__("xml.etree.ElementTree", fromlist=["x"]).fromstring(inbox_xml()))
        share_tools._remember_chat_names(items)
        self.assertIn("ม่อน", skills.known_names())              # ยังจำไว้เดาชื่อที่ถอดเพี้ยน
        self.assertNotIn("โน้ตของคุณ", skills.known_names())
        self.assertNotIn("เพิ่งส่ง", skills.known_names())
        p = voice._stt_prompt()
        self.assertEqual(p, config.STT_PROMPT)                   # แค่เห็นบนจอ → ไม่ใช้เป็นคำใบ้
        skills.add_names(["ม่อน"])                               # ส่งข้อความหาสำเร็จ = ยืนยันแล้ว
        self.assertIn("ม่อน", voice._stt_prompt())
        self.assertNotIn("โน้ต", voice._vocab())

    def test_old_junk_is_cleaned(self):
        d = skills._load()
        d.setdefault("prefs", {})["inbox_names"] = ["โน้ตของคุณ", "เพิ่งส่ง", "ม่อน"]
        d["prefs"]["contacts"] = ["โน้ตของคุณ", "แม่"]
        skills._save(d)
        self.assertNotIn("โน้ตของคุณ", voice._stt_prompt())     # อ่านก็กรองแล้ว
        skills.add_names(["กก"], key="inbox_names")
        skills.add_names(["พี่บี"])
        p = skills._load()["prefs"]
        self.assertEqual(p["inbox_names"], ["กก", "ม่อน"])        # เขียนใหม่ก็ล้างของเก่าที่ปนมา
        self.assertEqual(p["contacts"], ["พี่บี", "แม่"])

    def test_prompt_is_short(self):
        skills.add_names(["ชื่อยาวมากมากมากมาก", "ภรรยา(คนเจก)", "แม่", "พี่บี"])
        p = voice._stt_prompt()
        self.assertLessEqual(len(p), len(config.STT_PROMPT) + 2 + 30)


# ---------------------------------------------------------------- 2b) คำปลุกที่ถอดเพี้ยน

class TestWakeLoose(unittest.TestCase):
    def test_jarvis_misheard(self):
        cases = {"เทศวิส,": "", "เทศวิส, เปิดไฟ": "เปิดไฟ", "เจวิส เปิดยูทูป": "เปิดยูทูป", "จ๊าวิส ปิดไฟ": "ปิดไฟ",
                 "เฮ้ เทศวิส ช่วยหน่อย": "ช่วยหน่อย", "จาร์วิส เปิดไฟ": "เปิดไฟ"}
        for t, rest in cases.items():
            self.assertEqual(voice_chat.find_wake(t), (True, rest), t)

    def test_not_jarvis(self):
        for t in ("เซอร์วิสดีมาก", "ทวิตเตอร์เปิดหน่อย", "สวิตช์ไฟเสีย", "ส่งวิดีโอให้แม่", "ดูวิดีโอ", "ซื้อวิตามิน",
                  "ดาวิดไปไหน", "แชร์วิดีโอ", "ทวิสต์", "ตัววิเศษ", "โน้ตของคุณ, แค่สงสัย", "วันนี้อากาศดี"):
            self.assertFalse(voice_chat.find_wake(t)[0], t)


# ---------------------------------------------------------------- 2c) ไมค์: ปิด AGC · ประโยคชนเพดาน

class AgcBridge:
    def __init__(self):
        self.calls = []

    def micAllowed(self):
        return True

    def micSetClean(self, on):
        self.calls.append(("clean", on))

    def micSetAgc(self, on):
        self.calls.append(("agc", on))

    def micStart(self):
        self.calls.append(("start",))
        return True

    def micInfo(self):
        return json.dumps({"clean": True, "ns": True, "agc": False, "aec": True, "agc_on": False})


class TestMicAgc(unittest.TestCase):
    def test_agc_off_before_start(self):
        b = AgcBridge()
        out = io.StringIO()
        with mock.patch.object(android_shim, "bridge", return_value=b), \
                mock.patch.object(config, "MIC_CLEAN", True), mock.patch.object(config, "MIC_AGC", False), \
                mock.patch.object(audio_stream.AndroidMic, "_start_reader", lambda self: None), redirect_stdout(out):
            audio_stream.AndroidMic()
        self.assertEqual(b.calls[:3], [("clean", True), ("agc", False), ("start",)])
        self.assertIn("ปรับดังอัตโนมัติ ✗ (ปิด)", out.getvalue())

    def test_default_is_off(self):
        self.assertFalse(config._bool("MIC_AGC_NOT_SET_X", "0"))
        self.assertFalse(config.MIC_AGC)


def tone(a):
    return b"".join(struct.pack("<h", int(a * math.sin(i / 3))) for i in range(audio_stream.FRAME_SAMPLES))


class TestCapped(unittest.TestCase):
    def mic(self, frames):
        m = audio_stream.MicStream.__new__(audio_stream.MicStream)
        m.noise = 50.0
        it = iter(frames)
        m._frame = lambda: next(it)
        return m

    def test_nonstop_noise_is_capped(self):
        import random
        rnd = random.Random(3)                                   # เสียงทีวี/คนคุยกัน ดังสลับไปมาไม่มีช่วงเงียบ
        m = self.mic([tone(rnd.choice([2500, 4000, 6000, 9000])) for _ in range(400)])
        pcm = m.utterance(max_seconds=2.0, end_silence=0.7)
        self.assertTrue(pcm)
        self.assertTrue(m.capped)

    def test_normal_sentence_not_capped(self):
        m = self.mic([tone(3000)] * 40 + [tone(10)] * 100)
        m.utterance(max_seconds=7.4, end_silence=0.7)
        self.assertFalse(m.capped)

    def test_wake_head_is_short(self):
        self.assertEqual(voice_chat.WAKE_HEAD_BYTES, 112000)     # 3.5 วิ


# ---------------------------------------------------------------- 4) app_brain ไม่สแปม

class TestAppBrainBackoff(unittest.TestCase):
    def setUp(self):
        self.apps = {f"pkg.{i}": {"label": f"แอป{i}", "studied": 0} for i in range(12)}
        self._p = [mock.patch.dict(app_brain._state, {"db": {"apps": self.apps, "choices": {}, "synced": 0}}),
                   mock.patch.object(app_brain, "save"), mock.patch("time.sleep")]
        for p in self._p:
            p.start()
        self.old = dict(app_brain._fail)
        app_brain._fail.update(n=0, until=0.0, logged=0.0, tries={})

    def tearDown(self):
        for p in reversed(self._p):
            p.stop()
        app_brain._fail.clear()
        app_brain._fail.update(self.old)

    def test_parse_truncated_json(self):
        txt = ('```json\n[{"pkg": "pkg.1", "names": ["หนึ่ง"], "what": "w", "how": "h", "sure": true},\n'
               '{"pkg": "pkg.2", "names": ["สอง"')
        r = app_brain._parse(txt)
        self.assertEqual([x["pkg"] for x in r], ["pkg.1"])

    def test_network_down_backs_off_and_logs_once(self):
        out = io.StringIO()
        with mock.patch.object(app_brain, "_ask_ai", side_effect=ConnectionError("no net")) as ask, \
                redirect_stdout(out):
            self.assertEqual(app_brain.study(), 0)
            self.assertEqual(app_brain.study(), 0)
        self.assertEqual(ask.call_count, 2)                     # ล่ม → หยุดรอบนั้นเลย ไม่ไล่ถามทีละชุด
        self.assertEqual(app_brain._fail["n"], 2)
        self.assertEqual(app_brain.backoff(), 480)              # 2 → 4 → 8 นาที
        self.assertEqual(out.getvalue().count("ศึกษาแอปไม่สำเร็จ"), 1)
        self.assertGreater(app_brain._fail["until"], 0)

    def test_bad_answer_shrinks_batch(self):
        sizes = []

        def ask(chunk):
            sizes.append(len(chunk))
            if len(chunk) > 5:
                raise app_brain.BadAnswer("ยาวเกิน ตัดกลาง JSON")
            return [{"pkg": p, "names": [], "what": "ok", "how": "", "sure": True} for p in chunk]
        with mock.patch.object(app_brain, "_ask_ai", side_effect=ask):
            n = app_brain.study()
        self.assertEqual(sizes[:2], [12, 5])
        self.assertEqual(n, 12)
        self.assertEqual(app_brain._fail["n"], 0)

    def test_skipped_app_given_up_after_tries(self):
        def ask(chunk):                                          # AI ข้าม pkg.0 ทุกครั้ง
            return [{"pkg": p, "what": "ok"} for p in chunk if p != "pkg.0"]
        with mock.patch.object(app_brain, "_ask_ai", side_effect=ask):
            for _ in range(app_brain.MAX_TRIES):
                app_brain.study()
        e = self.apps["pkg.0"]
        self.assertTrue(e["studied"])
        self.assertFalse(e["sure"])
        self.assertEqual([p for p, x in self.apps.items() if not x.get("studied")], [])

    def test_choice_memory_still_works(self):
        app_brain.remember_choice("แผนที่", "pkg.3")
        self.assertEqual(app_brain.choice_for("แผนที่"), "pkg.3")


# ---------------------------------------------------------------- 5) thread ล้ม → เห็น + ไมค์ไม่ตาย

class TestThreadCrash(unittest.TestCase):
    def test_excepthook_records(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        p = os.path.join(os.path.dirname(here), "aibot-app", "app", "src", "main", "python")
        if not os.path.exists(os.path.join(p, "android_main.py")):
            self.skipTest("ไม่มีโปรเจกต์แอป")
        logs = []
        b = types.SimpleNamespace(filesDir=lambda: tempfile.gettempdir(), log=lambda m: logs.append(m))
        java = types.ModuleType("java")
        java.jclass = lambda name: b
        sys.path.insert(0, p)
        sys.modules.pop("android_main", None)
        try:
            with mock.patch.dict(sys.modules, {"java": java}), mock.patch.dict(os.environ):
                import android_main
                try:
                    raise KeyError("x")
                except KeyError as e:
                    args = types.SimpleNamespace(exc_type=KeyError, exc_value=e, exc_traceback=e.__traceback__,
                                                 thread=types.SimpleNamespace(name="Thread-3 (mic_watchdog)"))
                import self_heal
                with mock.patch.object(self_heal, "record") as rec, redirect_stdout(io.StringIO()), \
                        mock.patch("sys.stderr", io.StringIO()):
                    android_main._thread_crash(args)
                    android_main._thread_crash(types.SimpleNamespace(exc_type=SystemExit, exc_value=None,
                                                                     exc_traceback=None, thread=None))
        finally:
            sys.path.remove(p)
            sys.modules.pop("android_main", None)
        rec.assert_called_once()
        self.assertIn("KeyError", rec.call_args[0][0])
        self.assertEqual(len(logs), 1)
        self.assertIn("🧵", logs[0])
        self.assertIn("mic_watchdog", logs[0])
        self.assertIn("test_v80.py", logs[0])                    # บอกไฟล์:บรรทัดที่ล้ม

    def test_mic_watchdog_survives_error(self):
        class Stop(BaseException):
            pass
        n = {"sleep": 0, "watch": 0}

        def sleep(_s):
            n["sleep"] += 1
            if n["sleep"] > 3:
                raise Stop()

        def watch(ctx, warned):
            n["watch"] += 1
            if n["watch"] == 1:
                raise AttributeError("ctx ไม่มี tg")
            return warned
        with mock.patch.object(voice_chat.time, "sleep", sleep), \
                mock.patch.object(voice_chat, "mic_watch_once", watch), redirect_stdout(io.StringIO()):
            with self.assertRaises(Stop):
                voice_chat.mic_watchdog(types.SimpleNamespace())
        self.assertEqual(n["watch"], 3)                          # ล้มรอบแรก แล้วยังเฝ้าต่อ

    def test_watch_once_without_tg(self):
        mic = types.SimpleNamespace(silent_for=lambda: 30.0, read_info=lambda: {})
        with mock.patch.object(voice_chat, "MIC", mic), mock.patch.object(config, "ANDROID_APP", True), \
                mock.patch.object(config, "VOICE_TO_TELEGRAM", True), \
                mock.patch.object(voice_chat.ui, "done"), redirect_stdout(io.StringIO()):
            self.assertTrue(voice_chat.mic_watch_once(object(), False))   # ctx ไม่มี tg → ไม่ล้ม


if __name__ == "__main__":
    unittest.main()
