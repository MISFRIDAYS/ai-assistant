"""Cloud AI (NanoGPT/Chutes): ที่อยู่ API ที่พิมพ์มาผิดรูปแบบต้องใช้ได้ + ข้อความผิดพลาดบอกวิธีแก้
(เคยหลุด: ที่อยู่ไม่มี https:// → MissingSchema ทุกคำสั่ง และส่งชื่อรุ่นแบบ Chutes ไปให้ NanoGPT)"""
import importlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

import config  # noqa: E402
import cloud_client  # noqa: E402

NANO = "https://nano-gpt.com/api/v1"
CHUTES = "https://llm.chutes.ai/v1"


class TestCleanUrl(unittest.TestCase):
    def test_variants(self):
        cases = {
            "nano-gpt.com/api/v1": NANO,
            '"https://nano-gpt.com/api/v1"': NANO,
            "nanogpt.com": NANO,
            "nano": NANO,
            "NanoGPT": NANO,
            "https://nano-gpt.com/api/v1/chat/completions": NANO,
            "llm.chutes.ai/v1": CHUTES,
            "https://api.synthetic.new/v1/chat/completions/": "https://api.synthetic.new/v1",
            "": CHUTES,
        }
        for raw, want in cases.items():
            url, problem = config._clean_base_url(raw)
            self.assertEqual(url, want, raw)
            self.assertEqual(problem, "", raw)

    def test_key_in_url_field(self):
        url, problem = config._clean_base_url("sk-abc123")
        self.assertEqual(url, CHUTES)
        self.assertIn("วางผิดช่อง", problem)
        self.assertNotIn("abc123", problem)                 # ห้ามโชว์คีย์ในข้อความ

    def test_guess_from_nano_key(self):
        self.assertEqual(config._clean_base_url("", "sk-nano-xyz")[0], NANO)
        self.assertEqual(config._clean_base_url("sk-nano-xyz", "sk-nano-xyz")[0], NANO)


class TestModelRemap(unittest.TestCase):
    def tearDown(self):
        importlib.reload(config)

    def _load(self, **env):
        with mock.patch.dict(os.environ, env):
            return importlib.reload(config)

    def test_chutes_names_replaced_on_nano(self):
        c = self._load(CLOUD_BASE_URL="nano-gpt.com/api/v1", CLOUD_MODEL="Qwen/Qwen3.5-397B-A17B-TEE",
                       CLOUD_MODEL_BACKUP="moonshotai/Kimi-K3-TEE")
        self.assertTrue(c._NANO)
        self.assertEqual(c.CLOUD_MODEL, "moonshotai/kimi-k2.5")
        self.assertEqual(c.CLOUD_MODEL_BACKUP, "qwen/qwen3.5-397b-a17b")

    def test_custom_nano_model_kept(self):
        c = self._load(CLOUD_BASE_URL=NANO, CLOUD_MODEL="zai-org/glm-5")
        self.assertEqual(c.CLOUD_MODEL, "zai-org/glm-5")

    def test_nickname_model_replaced(self):
        c = self._load(CLOUD_BASE_URL="nano", CLOUD_MODEL="kimi k3")
        self.assertEqual(c.CLOUD_MODEL, "moonshotai/kimi-k2.5")

    def test_chutes_keeps_tee(self):
        c = self._load(CLOUD_BASE_URL="", CLOUD_API_KEY="cpk_x", CLOUD_MODEL="Qwen/Qwen3.5-397B-A17B-TEE")
        self.assertFalse(c._NANO)
        self.assertEqual(c.CLOUD_MODEL, "Qwen/Qwen3.5-397B-A17B-TEE")


class TestCheckKey(unittest.TestCase):
    def test_word_instead_of_key(self):
        with mock.patch.object(config, "CLOUD_API_KEY", "NanoGPT"), \
                mock.patch.object(cloud_client, "ping") as ping:
            out = cloud_client.check()
        self.assertIn("ไม่ใช่คีย์จริง", out)
        self.assertIn("nano-gpt.com", out)
        ping.assert_not_called()                              # ไม่ต้องลองต่อเน็ตด้วยคีย์ที่ผิดแน่ๆ

    def test_real_key_is_masked(self):
        key = "sk-nano-0123456789abcdefSECRETwxyz"
        with mock.patch.object(config, "CLOUD_API_KEY", key), \
                mock.patch.object(cloud_client, "ping", return_value=(False, "x")):
            out = cloud_client.check()
        self.assertIn("sk-nano-…wxyz", out)
        self.assertNotIn("SECRET", out)


class TestErrors(unittest.TestCase):
    def test_missing_schema_explains_fix(self):
        with mock.patch.object(config, "CLOUD_URL_PROBLEM", ""):
            msg = cloud_client._conn_error(requests.exceptions.MissingSchema("x"))
        self.assertIn("ที่อยู่ API ไม่ถูกต้อง", msg)
        self.assertIn(NANO, msg)

    def test_network_error_is_not_blamed_on_url(self):
        with mock.patch.object(config, "CLOUD_URL_PROBLEM", ""):
            msg = cloud_client._conn_error(requests.exceptions.ConnectTimeout("x"))
        self.assertIn("เช็กเน็ต", msg)

    def test_401_says_key(self):
        r = mock.Mock(status_code=401, text='{"error":"invalid_api_key"}')
        s = mock.Mock(post=mock.Mock(return_value=r))
        with mock.patch.object(cloud_client, "_session", return_value=s):
            with self.assertRaises(cloud_client.CloudError) as cm:
                cloud_client._post({"model": "m", "messages": []})
        self.assertIn("คีย์ Cloud AI ไม่ถูกต้อง", str(cm.exception))

    def test_post_wraps_missing_schema(self):
        s = mock.Mock(post=mock.Mock(side_effect=requests.exceptions.MissingSchema("x")))
        with mock.patch.object(cloud_client, "_session", return_value=s), \
                mock.patch.object(config, "CLOUD_URL_PROBLEM", ""):
            with self.assertRaises(cloud_client.CloudError) as cm:
                cloud_client._post({"model": "m", "messages": []})
        self.assertIn("ช่องที่อยู่", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
