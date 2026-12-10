"""Whisper บนคอม (windows/whisper_server.py): ตัวกันเสียงเงียบ — ไม่ส่งเสียงพื้นหลังให้ Whisper "หลอน" เป็นคำวนๆ
(เคยหลุด: เสียงพื้นหลังเบาๆ ~0.001 ทำให้ได้ "ต้องเมื่อเมื่อเมื่อ…")"""
import os
import sys
import unittest

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "windows"))


@unittest.skipIf(np is None, "ต้องมี numpy")
class TestSilenceGuard(unittest.TestCase):
    SR = 16000

    @classmethod
    def setUpClass(cls):
        import whisper_server
        cls.ws = whisper_server
        rng = np.random.default_rng(7)
        t = np.arange(cls.SR * 2) / cls.SR
        # "เสียงพูด" จำลอง: พยางค์ดัง-เบาสลับกัน 4 ครั้ง/วินาที มีช่วงเงียบคั่น
        env = np.clip(np.sin(2 * np.pi * 4 * t), 0, None) ** 2
        cls.speech = (0.2 * env * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        cls.rng = rng

    def noise(self, level, sec=3):
        return self.rng.normal(0, level, self.SR * sec).astype(np.float32)

    def test_silence_and_steady_noise_skipped(self):
        for a in (np.zeros(self.SR * 2, np.float32), self.noise(0.001), self.noise(0.005), self.noise(0.015)):
            self.assertTrue(self.ws.is_silent(a))

    def test_too_short_skipped(self):
        self.assertTrue(self.ws.is_silent(self.speech[:800]))

    def test_speech_passes_even_quiet_or_noisy(self):
        self.assertFalse(self.ws.is_silent(self.speech))
        self.assertFalse(self.ws.is_silent(self.speech * 0.05))                       # พูดเบา
        noisy = self.speech + self.noise(0.02, 2)
        self.assertFalse(self.ws.is_silent(noisy))                                   # พูดตอนมีเสียงพัดลม


if __name__ == "__main__":
    unittest.main()
