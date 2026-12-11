"""v75: สั่งต่อเนื่องในแอป ("เปิดไอจี" → "เข้าแชท heart") · สแกนทั้งเครื่อง · "จาร์วิส ดูนี่หน่อย" (หน้ากล้องสด)"""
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


def _el(lab, y, click=True, edit=False):
    return {"text": lab, "desc": "", "id": "", "x": 500, "y": y, "click": click, "edit": edit,
            "box": (0, y - 30, 1600, y + 30)}


class TestFollowupStepsAreHeard(unittest.TestCase):
    """เดิม: 'เข้าแชท heart' สั้นและไม่มีคำสั่งที่รู้จัก → ช่วงฟังต่อทิ้งไปว่า 'ไม่ใช่คำสั่ง'"""

    def test_in_app_steps_pass_followup_filter(self):
        import voice_chat
        with mock.patch.dict(voice_chat.voice._last, {"logprob": None}):
            for t in ("เข้าแชท heart", "ไปที่แชท แม่", "กดส่ง", "เลื่อนลง", "กดไลก์", "ดูนี่หน่อย"):
                self.assertTrue(voice_chat.followup_ok(t), t)
            for t in ("วันนี้ฝนตกปอยๆ", "ฮ่าๆ", "โอป้า"):
                self.assertFalse(voice_chat.followup_ok(t), t)

    def test_followup_default_is_longer(self):
        self.assertGreaterEqual(config.FOLLOWUP_SECONDS, 15)


class TestScreenFreshAfterAction(unittest.TestCase):
    """ผลสแกนจอก่อนเปิดแอป ห้ามใช้กับคำสั่งถัดไป — ต้องอ่านจอใหม่"""

    def setUp(self):
        import screen_context
        screen_context._last.update(t=0.0, snap=None, busy=False, dirty=0.0)

    def test_invalidate_forces_rescan(self):
        import phone_tools
        import screen_context
        import share_tools
        home = [_el("Instagram", 600), _el("LINE", 800)]
        ig = [_el("heart", 150, False), _el("กินข้าวยัง", 900, False), _el("ข้อความ...", 2300, True, True)]
        fg = {"pkg": "com.huawei.android.launcher", "items": home}
        with mock.patch.object(config, "ANDROID_APP", True), mock.patch.object(config, "MOCK_PHONE", False), \
                mock.patch.object(phone_tools, "_fg", side_effect=lambda: fg["pkg"]), \
                mock.patch.object(share_tools, "_items", side_effect=lambda: fg["items"]):
            screen_context.snapshot()
            self.assertIn("หน้าโฮม", screen_context.recent(fresh_age=6))
            fg.update(pkg="com.instagram.android", items=ig)       # เปิดไอจีแล้ว
            screen_context.invalidate()
            time.sleep(0.01)
            self.assertEqual(screen_context.recent(), "")          # ผลเก่าใช้ไม่ได้แล้ว
            d = screen_context.recent(fresh_age=6)                  # คำสั่งถัดไป → อ่านจอใหม่
            self.assertIn("instagram", d.lower())
            self.assertIn("ห้องแชทกับ heart", d)

    def test_agent_marks_screen_changed_after_command(self):
        import agent
        import screen_context
        screen_context._last.update(t=time.time(), snap={"app": "x"}, dirty=0.0)
        agent._screen_changed()
        self.assertGreaterEqual(screen_context._last["dirty"], screen_context._last["t"])


class TestOpenChatIntent(unittest.TestCase):
    def test_router_knows_open_chat(self):
        import router
        self.assertIn("open_chat", router.INTENTS)
        self.assertIn("open_chat", router.CLASSIFY)
        self.assertTrue(router._complete({"intent": "open_chat", "to": "heart"}, ""))
        self.assertFalse(router._complete({"intent": "open_chat", "to": ""}, ""))

    def test_open_chat_uses_app_on_screen(self):
        import router
        import social
        with mock.patch.object(social, "goto_chat", return_value="💬 เข้าแชท heart ใน instagram แล้ว") as g:
            r = router.execute({"intent": "open_chat", "app": "instagram", "to": "heart", "_said": "เข้าแชท heart"}, None)
        self.assertIn("เข้าแชท heart", r)
        g.assert_called_once_with("heart", None, None)          # ไม่ได้พูดชื่อแอป → ใช้แอปที่เปิดอยู่ (ไม่ใช่ที่ AI เดา)
        with mock.patch.object(social, "goto_chat", return_value="ok") as g:
            router.execute({"intent": "open_chat", "app": "line", "to": "แม่", "_said": "เข้าแชทแม่ในไลน์"}, None)
        self.assertEqual(g.call_args[0][1], "line")


class TestDeviceScan(unittest.TestCase):
    def test_commands(self):
        import device_scan
        self.assertTrue(device_scan._START.match("สแกนทั้งเครื่อง"))
        self.assertTrue(device_scan._START.match("ทำความรู้จักเครื่อง"))
        self.assertIsNone(device_scan._START.match("ตรวจเครื่อง"))      # = เช็คสุขภาพเครื่อง ไม่ใช่สแกน
        self.assertIsNone(device_scan._START.match("สแกนเอกสาร"))
        self.assertIsNone(device_scan.handle_text("เปิดไลน์"))
        self.assertIn("ไม่ได้สแกน", device_scan.handle_text("หยุดสแกน"))

    def test_run_uses_existing_scanners_and_skips_banking(self):
        import app_index
        import app_learn
        import contact_scan
        import device_scan
        import skills
        apps = [{"pkg": "com.instagram.android", "label": "Instagram"}, {"pkg": "com.kasikorn.kplus", "label": "K PLUS"},
                {"pkg": "com.google.android.youtube", "label": "YouTube"}]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(device_scan, "_PATH", os.path.join(d, "s.json")), \
                mock.patch.object(app_index, "build", return_value=apps), \
                mock.patch.object(contact_scan, "scan", return_value="👥 อ่านรายชื่อเสร็จแล้ว จำเพิ่ม 3 รายชื่อ — x"), \
                mock.patch.object(skills, "get_pref", return_value=None), \
                mock.patch.object(app_learn, "explore", return_value="📚 ศึกษาแล้ว") as ex, \
                mock.patch.object(device_scan.time, "sleep"):
            msg = device_scan.run(None)
            self.assertIn("สแกนเครื่องเสร็จแล้ว", msg)
            learned = [c.args[0] for c in ex.call_args_list]
            self.assertEqual(learned[0], "com.instagram.android")     # แอปแชทก่อน
            self.assertNotIn("com.kasikorn.kplus", learned)           # ข้ามแอปธนาคาร
            self.assertFalse(device_scan.due())


class FakeBridge:
    def __init__(self):
        self.on = False
        self.shown = []
        self.opened = 0

    def visionOn(self):
        return self.on

    def visionOpen(self, front):
        self.on = True
        self.opened += 1

    def visionFrame(self, path):
        with open(path, "wb") as f:
            f.write(b"jpg")
        return ""

    def visionShow(self, t):
        self.shown.append(t)

    def visionClose(self):
        self.on = False


class AppCtx:                             # ชื่อคลาสเดียวกับของแอป (สั่งจากหน้าแอป)
    pass


class TestLiveVision(unittest.TestCase):
    def setUp(self):
        import vision
        vision._live.update(on=False, t=0.0, desc="", front=False)
        self.b = FakeBridge()

    def tearDown(self):
        import vision
        vision._live.update(on=False, t=0.0, desc="", front=False)

    def _patch(self, answer):
        import vision
        return (mock.patch.object(config, "ANDROID_APP", True), mock.patch.object(vision, "_b", return_value=self.b),
                mock.patch.object(vision, "ask_images", return_value=answer),
                mock.patch.object(vision, "_speak_then_listen"))

    def test_look_opens_camera_and_offers_help(self):
        import vision
        p = self._patch("นี่คือขวดน้ำปลา ยี่ห้อ ทิพรส ครับ มีอะไรให้ผมช่วยไหมครับ")
        with p[0], p[1], p[2], p[3] as spk, tempfile.TemporaryDirectory() as d, \
                mock.patch.object(config, "DATA_DIR", d):
            r = vision.handle_text("จาร์วิส ดูนี่หน่อย", AppCtx())
            self.assertIn("มีอะไรให้ผมช่วยไหม", r)
            self.assertEqual(self.b.opened, 1)
            self.assertTrue(self.b.shown)
            spk.assert_called_once()                           # สั่งจากปุ่ม → พูดออกเสียง + ฟังต่อ
            self.assertTrue(vision.live())

    def test_followup_question_uses_camera_until_closed(self):
        import vision
        p = self._patch("ป้ายนี้เขียนว่า ห้ามจอด ครับ")
        with p[0], p[1], p[2] as ask, p[3], tempfile.TemporaryDirectory() as d, \
                mock.patch.object(config, "DATA_DIR", d):
            vision.handle_text("ดูนี่", AppCtx())
            r = vision.handle_text("แปลป้ายนี้ให้หน่อย", AppCtx())
            self.assertIn("ห้ามจอด", r)
            self.assertIn("แปลป้ายนี้", ask.call_args[0][0])
            self.assertIsNone(vision.handle_text("เปิดไลน์", AppCtx()))      # คำสั่งอื่น → ระบบปกติ
            self.assertIn("ปิดกล้อง", vision.handle_text("ปิดกล้อง", AppCtx()))
            self.assertFalse(vision.live())

    def test_pc_offline_gives_clear_advice(self):
        import vision
        p = self._patch(None)
        with p[0], p[1], mock.patch.object(vision, "ask_images",
                                           side_effect=RuntimeError("Ollama: คอมที่บ้านต่อไม่ได้")), p[3], \
                tempfile.TemporaryDirectory() as d, mock.patch.object(config, "DATA_DIR", d):
            r = vision.handle_text("ดูนี่หน่อย", AppCtx())
        self.assertIn("ต่อคอมที่บ้านไม่ได้", r)
        self.assertIn("Gemini", r)
        self.assertNotIn("HTTPConnectionPool", r)

    def test_ollama_unreachable_is_summarised(self):
        import requests
        import vision
        with tempfile.TemporaryDirectory() as d:
            img = os.path.join(d, "a.jpg")
            with open(img, "wb") as f:
                f.write(b"jpg")
            with mock.patch.multiple(config, GROQ_API_KEY="", GEMINI_API_KEY="", ANTHROPIC_API_KEY="",
                                     CLOUD_API_KEY="", OLLAMA_URL="http://100.70.132.127:11434",
                                     OLLAMA_MODEL="gemma3"), \
                    mock.patch.object(requests, "post", side_effect=requests.exceptions.ConnectionError(
                        "HTTPConnectionPool(host='100.70.132.127', port=11434): Max retries exceeded")):
                with self.assertRaises(RuntimeError) as cm:
                    vision.ask_images("x", [img])
        self.assertIn("คอมที่บ้านต่อไม่ได้", str(cm.exception))

    def test_not_from_telegram_or_attached_photo(self):
        import vision

        class Ctx:
            pass
        p = self._patch("x")
        with p[0], p[1], p[2], p[3]:
            self.assertIsNone(vision.handle_text("นี่คืออะไร", Ctx()))
            self.assertIsNone(vision.handle_text("นี่คืออะไร [ผู้ใช้ส่งรูป]", AppCtx()))
        self.assertEqual(self.b.opened, 0)


if __name__ == "__main__":
    unittest.main()
