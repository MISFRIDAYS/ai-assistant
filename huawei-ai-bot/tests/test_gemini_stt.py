"""Gemini เป็นตัวถอดเสียงหลักได้ (ไม่ต้องเปิดคอม ไม่ต้องใช้ Groq) + กันเสียงรอบข้างกินโควตาฟรีตอนรอคำปลุก"""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
import gemini_client  # noqa: E402
import voice  # noqa: E402

NO_OTHERS = dict(GROQ_API_KEY="", CF_ACCOUNT_ID="", CF_API_TOKEN="", CLOUD_API_KEY="", LOCAL_STT_URL="",
                 MOCK_PHONE=False)


class TestGeminiSTT(unittest.TestCase):
    def setUp(self):
        fd, self.f = tempfile.mkstemp(suffix=".wav")
        os.write(fd, b"RIFF0000WAVEfmt ")
        os.close(fd)
        voice._off.clear()
        voice._gem_wake.clear()

    def tearDown(self):
        os.remove(self.f)
        voice._off.clear()
        voice._off.pop("gemini", None)                   # บันทึกไฟล์ว่าง ไม่ให้สถานะ "พัก Gemini" ค้างไปเทสต์อื่น
        voice._gem_wake.clear()

    def test_chain_gemini_only(self):
        with mock.patch.multiple(config, GEMINI_API_KEY="g", STT_PROVIDER="auto", **NO_OTHERS), \
                mock.patch.object(voice, "local_urls", return_value=[]):
            self.assertEqual(voice.stt_chain(), ["gemini"])

    def test_chosen_gemini_goes_first(self):
        with mock.patch.multiple(config, GEMINI_API_KEY="g", STT_PROVIDER="gemini",
                                 **dict(NO_OTHERS, GROQ_API_KEY="q")), \
                mock.patch.object(voice, "local_urls", return_value=["http://pc:8765"]):
            self.assertEqual(voice.stt_chain()[:2], ["gemini", "local"])

    def test_transcribe_with_gemini(self):
        with mock.patch.multiple(config, GEMINI_API_KEY="g", STT_PROVIDER="gemini", **NO_OTHERS), \
                mock.patch.object(voice, "local_urls", return_value=[]), \
                mock.patch.object(gemini_client, "transcribe", return_value="เปิดยูทูบ") as tr:
            self.assertEqual(voice.transcribe(self.f), "เปิดยูทูบ")
        self.assertEqual(tr.call_args.kwargs["mime"], "audio/wav")
        self.assertEqual(voice._last["engine"], "Gemini")

    def test_quota_pauses_and_falls_back(self):
        with mock.patch.multiple(config, GEMINI_API_KEY="g", STT_PROVIDER="gemini",
                                 **dict(NO_OTHERS, CF_ACCOUNT_ID="a", CF_API_TOKEN="t")), \
                mock.patch.object(voice, "local_urls", return_value=[]), \
                mock.patch.object(gemini_client, "transcribe", side_effect=gemini_client.GeminiError("Gemini 429: quota")), \
                mock.patch.object(voice, "_transcribe_cf", return_value="เปิดเพลง"):
            self.assertEqual(voice.transcribe(self.f), "เปิดเพลง")
            self.assertGreater(voice._off.get("gemini", 0), time.time())

    def test_wake_limit(self):
        with mock.patch.multiple(config, GEMINI_API_KEY="g", STT_PROVIDER="gemini", **NO_OTHERS), \
                mock.patch.object(voice, "local_urls", return_value=[]), \
                mock.patch.object(voice, "GEMINI_WAKE_PER_HOUR", 2), \
                mock.patch.object(gemini_client, "transcribe", return_value="คุยกัน") as tr:
            for _ in range(3):
                voice.transcribe(self.f, wake=True)
            self.assertEqual(tr.call_count, 2)                 # ครั้งที่ 3 ข้าม (ครบโควตารอคำปลุก)
            voice.transcribe(self.f)                           # คำสั่งหลังเรียกแล้ว ไม่จำกัด
            self.assertEqual(tr.call_count, 3)


if __name__ == "__main__":
    unittest.main()
