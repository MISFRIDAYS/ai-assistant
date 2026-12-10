"""สั่งงานคอมจากมือถือ (pc_tools.py): ส่งรหัส · สลับที่อยู่สำรอง · ปิดคอมต้องถามก่อน · คำสั่งเร็ว "…บนคอม" """
import unittest
from unittest import mock

import requests

import config
import pc_tools


class Resp:
    def __init__(self, code=200, data=None, content=b""):
        self.status_code = code
        self._d = data if data is not None else {"ok": True, "text": "เรียบร้อย"}
        self.content = content
        self.text = str(self._d)

    def json(self):
        return self._d


class Ctx:
    def __init__(self, answer):
        self.answer = answer
        self.asked = []
        self.photos = []

    def confirm(self, q):
        self.asked.append(q)
        return self.answer

    def send_photo(self, p):
        self.photos.append(p)


class TestPcTools(unittest.TestCase):
    def setUp(self):
        for k, v in (("PC_SERVER_URL", "http://100.1.1.1:8766,http://192.168.1.5:8766"), ("PC_TOKEN", "abc"),
                     ("PERSONA", "jarvis"), ("BOT_GENDER", "male")):
            p = mock.patch.object(config, k, v)
            p.start()
            self.addCleanup(p.stop)
        pc_tools._active[0] = 0

    def test_sends_token_and_falls_back(self):
        seen = []

        def fake(method, url, json=None, headers=None, timeout=None):
            seen.append((url, headers))
            if url.startswith("http://100."):
                raise requests.ConnectionError("down")
            return Resp(data={"ok": True, "text": "เปิด Chrome บนคอมแล้ว"})
        with mock.patch.object(pc_tools.requests, "request", fake):
            out = pc_tools.TOOLS["pc_do"][0]({"action": "open_app", "target": "chrome"}, None)
            self.assertEqual(out, "เปิด Chrome บนคอมแล้ว")
            self.assertEqual(seen[-1][0], "http://192.168.1.5:8766/api/open_app")
            self.assertEqual(seen[-1][1]["X-Jarvis-Token"], "abc")
            seen.clear()
            pc_tools.TOOLS["pc_status"][0]({}, None)
            self.assertTrue(seen[0][0].startswith("http://192.168.1.5"))    # ที่อยู่ที่ใช้ได้ล่าสุดลองก่อน

    def test_all_down_and_bad_token(self):
        def down(*a, **k):
            raise requests.ConnectionError("x")
        with mock.patch.object(pc_tools.requests, "request", down):
            self.assertTrue(pc_tools.TOOLS["pc_status"][0]({}, None).startswith("ERROR: ต่อคอมไม่ได้"))
            self.assertFalse(pc_tools.online())
        with mock.patch.object(pc_tools.requests, "request", lambda *a, **k: Resp(401, {"error": "x"})):
            self.assertIn("PC_TOKEN", pc_tools.TOOLS["pc_status"][0]({}, None))

    def test_shutdown_asks_first(self):
        bodies = []

        def fake(method, url, json=None, **k):
            bodies.append(json)
            return Resp()
        with mock.patch.object(pc_tools.requests, "request", fake):
            no = Ctx(False)
            out = pc_tools.TOOLS["pc_do"][0]({"action": "shutdown"}, no)
            self.assertTrue(no.asked)
            self.assertIn("ยกเลิก", out)
            self.assertEqual(bodies, [])                                   # ไม่ส่งคำสั่งถึงคอมเลย
            pc_tools.TOOLS["pc_do"][0]({"action": "restart"}, Ctx(True))
            self.assertEqual(bodies[-1], {"action": "restart", "confirm": True})
            lock = Ctx(True)
            pc_tools.TOOLS["pc_do"][0]({"action": "lock"}, lock)
            self.assertEqual(lock.asked, [])                               # ล็อกไม่ต้องถาม

    def test_quick_commands(self):
        calls = []

        def fake(method, url, json=None, **k):
            calls.append((url.split(":8766")[1], json))
            return Resp(data={"ok": True, "text": "ทำแล้ว"})
        with mock.patch.object(pc_tools.requests, "request", fake):
            self.assertEqual(pc_tools.quick("เปิด chrome บนคอม"), "ทำแล้ว ครับบอส")
            self.assertEqual(calls[-1], ("/api/open_app", {"name": "chrome"}))
            pc_tools.quick("ล็อกคอมให้หน่อย")
            self.assertEqual(calls[-1], ("/api/power", {"action": "lock"}))
            pc_tools.quick("เสียงคอม 30")
            self.assertEqual(calls[-1], ("/api/volume", {"level": 30}))
            pc_tools.quick("ปิดโปรแกรม spotify ที่คอม")
            self.assertEqual(calls[-1], ("/api/close_app", {"name": "spotify"}))
            n = len(calls)
            for t in ("เปิดไฟฉาย", "เปิด youtube", "เปิดคอม", "ปิดคอม"):
                self.assertIsNone(pc_tools.quick(t), t)
            self.assertEqual(len(calls), n)

    def test_quick_off_without_config(self):
        with mock.patch.object(config, "PC_SERVER_URL", ""):
            self.assertIsNone(pc_tools.quick("เปิด chrome บนคอม"))
            self.assertFalse(pc_tools.enabled())

    def test_pc_do_routes(self):
        calls = []

        def fake(method, url, json=None, **k):
            calls.append((url.split(":8766")[1], json))
            return Resp()
        do = pc_tools.TOOLS["pc_do"][0]
        with mock.patch.object(pc_tools.requests, "request", fake):
            do({"action": "open_url", "target": "youtube.com"}, None)
            do({"action": "volume", "delta": -10}, None)
            do({"action": "next"}, None)
            do({"action": "type", "target": "hello"}, None)
        self.assertEqual(calls, [("/api/open_url", {"url": "youtube.com"}), ("/api/volume", {"delta": -10}),
                                 ("/api/media", {"action": "next"}), ("/api/type", {"text": "hello"})])
        self.assertTrue(do({"action": "format_c"}, None).startswith("ERROR"))

    def test_status_text(self):
        s = pc_tools.status_text({"host": "DESK", "cpu": 12, "ram": 40, "disk": 70,
                                  "battery": {"percent": 80, "plugged": True}, "uptime_h": 3.5,
                                  "top": [{"name": "chrome", "cpu": 9.1}]})
        self.assertIn("DESK", s)
        self.assertIn("CPU 12%", s)
        self.assertIn("chrome 9.1%", s)


if __name__ == "__main__":
    unittest.main()
