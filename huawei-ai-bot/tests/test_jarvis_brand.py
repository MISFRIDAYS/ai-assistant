"""แอปเป็น JARVIS เต็มตัว: เรียกด้วย "จาร์วิส" (สะกดเพี้ยนได้) · เสียงสุขุมทุ้มขึ้น · บุคลิกแบบพ่อบ้าน AI"""
import importlib
import os
import unittest
from unittest import mock

import config
import voice
import voice_chat


class TestJarvisWake(unittest.TestCase):
    def test_called_by_name(self):
        for text, rest in (("จาร์วิส เปิดไฟฉาย", "เปิดไฟฉาย"), ("Hey Jarvis, what time is it", "what time is it"),
                           ("จาวิส ตั้งปลุกหกโมง", "ตั้งปลุกหกโมง"), ("จาร์วิช แบตเหลือเท่าไหร่", "แบตเหลือเท่าไหร่"),
                           ("โอเค จาร์วิส ปิดเสียง", "ปิดเสียง")):
            self.assertEqual(voice_chat.find_wake(text), (True, rest), text)

    def test_name_mid_sentence_does_not_wake(self):
        self.assertFalse(voice_chat.find_wake("ผมดูหนังเรื่อง จาร์วิส มา")[0])

    def test_old_wake_words_still_work(self):
        self.assertTrue(voice_chat.find_wake("เฮ้ย AI เปิดยูทูป")[0])

    def test_name_alone_is_not_dropped_as_hallucination(self):
        for w in ("จาร์วิส", "เฮ้จาร์วิส", "jarvis"):
            self.assertTrue(voice._wake_only(voice._norm_t(w)), w)


class TestJarvisVoiceDefaults(unittest.TestCase):
    KEYS = ("PERSONA", "TTS_RATE", "TTS_PITCH")

    def tearDown(self):
        importlib.reload(config)

    def _load(self, **env):
        base = {k: v for k, v in os.environ.items() if k not in self.KEYS}
        with mock.patch.dict(os.environ, {**base, **env}, clear=True):
            return importlib.reload(config)

    def test_jarvis_voice_is_calm_and_lower(self):
        c = self._load()
        self.assertEqual((c.TTS_VOICE, c.TTS_RATE, c.TTS_PITCH), ("th-TH-NiwatNeural", "+0%", "-8Hz"))
        self.assertEqual(c.WAKE_WORDS[0], "เฮ้จาร์วิส")
        self.assertEqual(c.BOT_NAME, "จาร์วิส")

    def test_friend_voice_unchanged(self):
        c = self._load(PERSONA="friend")
        self.assertEqual((c.TTS_RATE, c.TTS_PITCH), ("+10%", "-2Hz"))

    def test_user_values_win(self):
        c = self._load(TTS_RATE="+5%", TTS_PITCH="+0Hz")
        self.assertEqual((c.TTS_RATE, c.TTS_PITCH), ("+5%", "+0Hz"))


class TestJarvisPersona(unittest.TestCase):
    def test_prompt(self):
        import agent
        with mock.patch.object(config, "PERSONA", "jarvis"), mock.patch.object(config, "BOT_NAME", "จาร์วิส"):
            p = agent._persona()
        for s in ("J.A.R.V.I.S", "บอส", "พ่อบ้าน AI", "คิดล่วงหน้า", "ขอยืนยัน"):
            self.assertIn(s, p)


if __name__ == "__main__":
    unittest.main()
