"""โหมด JARVIS: คำทักทายตอนเปิดแอป · บุคลิก · ทักทายไม่ถี่เกิน"""
import os
import tempfile
import time
import unittest
from unittest import mock

import agent
import config
import jarvis


class TestJarvis(unittest.TestCase):
    def setUp(self):
        for k, v in (("PERSONA", "jarvis"), ("BOT_GENDER", "male"), ("BOT_NAME", "จาร์วิส")):
            p = mock.patch.object(config, k, v)
            p.start()
            self.addCleanup(p.stop)

    def test_greeting_by_time(self):
        self.assertTrue(jarvis.greeting({}, hour=8).startswith("อรุณสวัสดิ์ครับบอส"))
        self.assertTrue(jarvis.greeting({}, hour=14).startswith("สวัสดีตอนบ่าย"))
        self.assertTrue(jarvis.greeting({}, hour=19).startswith("สวัสดีตอนค่ำ"))
        self.assertTrue(jarvis.greeting({}, hour=2).startswith("ดึกแล้ว"))

    def test_greeting_summary(self):
        now = time.time()
        g = jarvis.greeting({"bat": (15, False, 41), "rem": (now + 20 * 60, "กินยา"), "pc": {"cpu": 91}}, hour=9)
        self.assertIn("แบตเตอรี่ 15%", g)
        self.assertIn("ชาร์จ", g)
        self.assertIn("ร้อน", g)
        self.assertIn("กินยา", g)
        self.assertIn("ทำงานหนัก", g)
        self.assertIn("ยังเชื่อมต่อคอมไม่ได้", jarvis.greeting({"pc": False}, hour=9))
        self.assertNotIn("คอม", jarvis.greeting({"pc": None}, hour=9))           # ไม่ได้ตั้งค่าคอม → ไม่พูดถึง

    def test_friend_mode(self):
        with mock.patch.object(config, "PERSONA", "friend"):
            self.assertNotIn("บอส", jarvis.greeting({}, hour=8))
            self.assertNotIn("บอส", agent._persona())
        self.assertIn("บอส", agent._persona())
        self.assertIn("JARVIS", agent._persona())

    def test_should_greet_rate_limited(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "DATA_DIR", d), \
                mock.patch.object(config, "BOOT_ANIM", True), mock.patch.object(config, "BOOT_GREET_MIN", 60), \
                mock.patch.object(jarvis, "_last", [0.0]):
            t = 1_000_000.0
            self.assertTrue(jarvis.should_greet(t))
            self.assertFalse(jarvis.should_greet(t + 60))
            jarvis._last[0] = 0.0                                                 # เปิดแอปใหม่ ยังจำจากไฟล์
            self.assertFalse(jarvis.should_greet(t + 120))
            self.assertTrue(jarvis.should_greet(t + 3601))
            self.assertTrue(os.path.exists(os.path.join(d, "boot_greet.ts")))
            with mock.patch.object(config, "BOOT_ANIM", False):
                self.assertFalse(jarvis.should_greet(t + 99999))


if __name__ == "__main__":
    unittest.main()
