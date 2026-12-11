"""ตรวจระบบเสียงของเครื่อง (MatePad ไม่มี Google): บอกตรงๆ ว่าเครื่องมีตัวถอดเสียง/เสียงพูดของระบบไหม รับภาษาไทยไหม"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app_test  # noqa: E402
import config  # noqa: E402
import google_stt  # noqa: E402


class FakeBridge:
    def __init__(self, report, listen=None):
        self.report, self.listen = report, listen or {"ok": True, "text": ""}
        self.listened = 0

    def speechReport(self):
        return json.dumps(self.report)

    def googleListen(self, ms, lang):
        self.listened += 1
        return json.dumps(self.listen)


BASE = {"brand": "HUAWEI TXZ-W09", "tts_ready": True, "tts_engines": ["HUAWEI TTS (com.huawei.hiai)"],
        "tts_thai": False}


class TestDeviceCheck(unittest.TestCase):
    def run_check(self, bridge):
        with mock.patch.object(config, "ANDROID_APP", True), \
                mock.patch.object(google_stt, "_bridge", return_value=bridge):
            return app_test.handle_text("ตรวจระบบเสียงเครื่อง")

    def test_none(self):
        b = FakeBridge(dict(BASE, stt_available=False, stt_providers=[]))
        out = self.run_check(b)
        self.assertIn("ไม่เปิดให้แอปอื่นใช้", out)
        self.assertIn("ไม่มีเสียงภาษาไทย", out)
        self.assertIn("Whisper", out)
        self.assertEqual(b.listened, 0)                      # ไม่มีตัวถอดเสียง → ไม่ต้องลองฟัง

    def test_works_in_thai(self):
        b = FakeBridge(dict(BASE, stt_available=True, stt_providers=["Huawei (com.huawei.vassistant)"], tts_thai=True),
                       {"ok": True, "text": "เปิดยูทูบ"})
        out = self.run_check(b)
        self.assertIn("✅ ถอดเสียง: มี — Huawei", out)
        self.assertIn("เปิดยูทูบ", out)
        self.assertIn("อัตโนมัติ", out)
        self.assertIn("พูดไทยได้", out)

    def test_no_thai(self):
        b = FakeBridge(dict(BASE, stt_available=True, stt_providers=["X (x.y)"]),
                       {"ok": False, "err": "language_unsupported"})
        out = self.run_check(b)
        self.assertIn("ไม่รับภาษาไทย", out)
        self.assertIn("Whisper", out)

    def test_other_phrases(self):
        for t in ("ตรวจระบบเสียงของเครื่อง", "เช็คเสียงแท็บเล็ต"):
            with mock.patch.object(google_stt, "device_check", return_value="ok"):
                self.assertEqual(app_test.handle_text(t), "ok", t)
        self.assertNotEqual(app_test.handle_text("ทดสอบเสียง")[:2], "📱")


if __name__ == "__main__":
    unittest.main()
