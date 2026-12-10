"""เซิร์ฟเวอร์ JARVIS บนคอม (windows/jarvis_server.py): รหัสผ่าน · ปิดคอมต้องยืนยัน · หาโปรแกรม · คำสั่งภาษาพูด
ใช้ตัวปลอมแทนการกระทำจริงบน Windows → รันบน Linux/CI ได้"""
import os
import sys
import tempfile
import unittest

_WIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "windows")
sys.path.insert(0, _WIN)
HAVE_SERVER = os.path.exists(os.path.join(_WIN, "jarvis_server.py"))     # ในแอปมือถือไม่มีโฟลเดอร์ windows/

try:
    import fastapi  # noqa: F401
    import httpx  # noqa: F401
    import psutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False


class FakeProc:
    def __init__(self, name):
        self.info = {"name": name}
        self.killed = False


class FakeOps:
    def __init__(self):
        self.calls = []
        self.procs = [FakeProc("Spotify.exe"), FakeProc("explorer.exe"), FakeProc("chrome.exe")]

    def start_menu(self):
        return {"google chrome": r"C:\sm\Google Chrome.lnk", "spotify": r"C:\sm\Spotify.lnk",
                "discord": r"C:\sm\Discord.lnk", "visual studio code": r"C:\sm\Visual Studio Code.lnk"}

    def launch(self, t):
        self.calls.append(("launch", t))

    def open_url(self, u):
        self.calls.append(("url", u))

    def key(self, vk, times=1):
        self.calls.append(("key", vk, times))

    def type_text(self, t):
        self.calls.append(("type", t))

    def screenshot(self):
        return b"\x89PNG fake"

    def power(self, a):
        self.calls.append(("power", a))

    def processes(self):
        return self.procs

    def kill(self, p):
        p.killed = True


@unittest.skipUnless(HAVE_SERVER, "ไม่มี windows/jarvis_server.py (เช่น ตอนรันในแอปมือถือ)")
class TestJarvisLogic(unittest.TestCase):
    def setUp(self):
        import jarvis_server
        self.js = jarvis_server
        self.fake = FakeOps()
        self._old = jarvis_server.ops
        jarvis_server.ops = self.fake

    def tearDown(self):
        self.js.ops = self._old

    def test_find_app_aliases_and_fuzzy(self):
        idx = self.fake.start_menu()
        self.assertEqual(self.js.find_app("chrome", idx)[0], "google chrome")
        self.assertEqual(self.js.find_app("โครม", idx)[0], "google chrome")
        self.assertEqual(self.js.find_app("โปรแกรม spotify", idx)[0], "spotify")
        self.assertEqual(self.js.find_app("visual", idx)[0], "visual studio code")
        self.assertEqual(self.js.find_app("โน้ตแพด", idx), ("notepad", "notepad"))
        self.assertIsNone(self.js.find_app("ไม่มีจริงแน่ๆ", idx))

    def test_close_app_skips_protected(self):
        self.assertIn("spotify", self.js.close_app("spotify").lower())
        self.assertTrue(self.fake.procs[0].killed)
        with self.assertRaises(self.js.Fail):
            self.js.close_app("explorer")
        self.assertFalse(self.fake.procs[1].killed)

    def test_open_url_only_http(self):
        self.js.open_url("youtube.com")
        self.assertEqual(self.fake.calls[-1], ("url", "https://youtube.com"))
        for bad in ("file:///C:/Windows", "javascript:alert(1)", ""):
            with self.assertRaises(self.js.Fail):
                self.js.open_url(bad)

    def test_volume_level_steps(self):
        self.js.volume(level=30)
        self.assertEqual(self.fake.calls[-2], ("key", self.js.VK["vol_down"], 50))
        self.assertEqual(self.fake.calls[-1], ("key", self.js.VK["vol_up"], 15))

    def test_power_requires_confirm(self):
        with self.assertRaises(self.js.Fail) as cm:
            self.js.power("shutdown")
        self.assertEqual(cm.exception.code, 409)
        self.assertNotIn(("power", "shutdown"), self.fake.calls)
        self.js.power("shutdown", True)
        self.assertIn(("power", "shutdown"), self.fake.calls)
        self.js.power("lock")
        self.assertIn(("power", "lock"), self.fake.calls)

    def test_command_parser(self):
        from unittest import mock
        p = mock.patch.object(self.js, "ollama_command", lambda t: None)
        p.start()
        self.addCleanup(p.stop)
        self.js.command("เปิด chrome ให้หน่อย")
        self.assertEqual(self.fake.calls[-1], ("launch", r"C:\sm\Google Chrome.lnk"))
        self.js.command("ปิดเสียง")
        self.assertEqual(self.fake.calls[-1], ("key", self.js.VK["mute"], 1))
        self.js.command("เปิด youtube.com")
        self.assertEqual(self.fake.calls[-1], ("url", "https://youtube.com"))
        self.js.command("จาร์วิส เพลงถัดไป")
        self.assertEqual(self.fake.calls[-1], ("key", self.js.VK["next"], 1))
        with self.assertRaises(self.js.Fail):
            self.js.command("ปิดคอม")                 # ปิดคอมจากช่องพิมพ์ไม่ได้ ต้องกดปุ่มที่ถามยืนยัน
        self.assertFalse(any(c[0] == "power" for c in self.fake.calls))

    def test_token_file_created_once(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.txt")
            old = os.environ.pop("JARVIS_TOKEN", None)
            try:
                t1 = self.js.load_token(p)
                t2 = self.js.load_token(p)
            finally:
                if old is not None:
                    os.environ["JARVIS_TOKEN"] = old
            self.assertEqual(t1, t2)
            self.assertGreaterEqual(len(t1), 8)


@unittest.skipUnless(HAVE_SERVER, "ไม่มี windows/jarvis_server.py (เช่น ตอนรันในแอปมือถือ)")
class TestServices(unittest.TestCase):
    """/api/services: บอกมือถือว่ามี Ollama + Whisper บนคอมนี้ไหม (ไว้ตั้งค่าเองครั้งเดียว)"""

    def test_both_up(self):
        from unittest import mock
        import jarvis_server as js

        def fake(url, timeout=2.5):
            if url.endswith("/api/tags"):
                return {"models": [{"name": "qwen3.5:9b"}, {"name": "gemma4:12b"}]}
            return {"ok": False, "model": "typhoon-ai/typhoon-whisper-turbo"}      # ยังโหลดโมเดลอยู่
        with mock.patch.object(js, "_get_json", side_effect=fake):
            s = js.services()
        self.assertEqual(s["ollama"], {"ok": True, "port": 11434, "models": ["qwen3.5:9b", "gemma4:12b"]})
        self.assertTrue(s["whisper"]["ok"])
        self.assertFalse(s["whisper"]["ready"])
        self.assertEqual(s["whisper"]["port"], 8765)

    def test_both_down(self):
        from unittest import mock
        import jarvis_server as js
        with mock.patch.object(js, "_get_json", side_effect=OSError("refused")):
            s = js.services()
        self.assertFalse(s["ollama"]["ok"])
        self.assertFalse(s["whisper"]["ok"])
        self.assertIn("refused", s["ollama"]["error"])


@unittest.skipUnless(HAVE and HAVE_SERVER, "ต้องมี fastapi + httpx + psutil")
class TestJarvisHttp(unittest.TestCase):
    def setUp(self):
        import jarvis_server
        from fastapi.testclient import TestClient
        self.js = jarvis_server
        self.fake = FakeOps()
        self._old = jarvis_server.ops
        jarvis_server.ops = self.fake
        self.c = TestClient(jarvis_server.make_app("sekret"))
        self.h = {"X-Jarvis-Token": "sekret"}

    def tearDown(self):
        self.js.ops = self._old

    def test_services_endpoint(self):
        from unittest import mock
        self.assertEqual(self.c.get("/api/services").status_code, 401)
        with mock.patch.object(self.js, "_get_json", side_effect=OSError("x")):
            r = self.c.get("/api/services", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()), {"ollama", "whisper"})

    def test_auth(self):
        self.assertEqual(self.c.get("/health").status_code, 200)
        self.assertEqual(self.c.get("/api/status").status_code, 401)
        self.assertEqual(self.c.get("/api/status", headers={"X-Jarvis-Token": "wrong"}).status_code, 401)
        self.assertEqual(self.c.post("/api/power", json={"action": "lock"}).status_code, 401)
        self.assertNotIn(("power", "lock"), self.fake.calls)

    def test_status_shape(self):
        d = self.c.get("/api/status", headers=self.h).json()
        for k in ("host", "cpu", "ram", "disk", "uptime_h", "top"):
            self.assertIn(k, d)

    def test_open_app_and_errors(self):
        r = self.c.post("/api/open_app", json={"name": "spotify"}, headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Spotify", r.json()["text"])
        r = self.c.post("/api/open_app", json={"name": "zzzzqqq"}, headers=self.h)
        self.assertEqual(r.status_code, 404)
        self.assertIn("ไม่พบ", r.json()["error"])

    def test_shutdown_needs_confirm_over_http(self):
        r = self.c.post("/api/power", json={"action": "shutdown"}, headers=self.h)
        self.assertEqual(r.status_code, 409)
        self.assertNotIn(("power", "shutdown"), self.fake.calls)

    def test_screenshot_and_hud(self):
        r = self.c.get("/api/screenshot", headers=self.h)
        self.assertEqual(r.headers["content-type"], "image/png")
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("J.A.R.V.I.S", r.text)

    def test_token_in_query(self):
        self.assertEqual(self.c.get("/api/status?token=sekret").status_code, 200)


if __name__ == "__main__":
    unittest.main()
