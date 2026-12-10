"""JARVIS Desktop (โปรแกรมบนคอม Windows): เสียงเอฟเฟกต์ · ไมค์คอม · เครื่องมือคุมคอม (งานเสี่ยงต้องถามก่อน)
· มองจอแล้วคลิก · ฝากงานให้แท็บเล็ต · ความจำร่วม · HUD — ใช้ตัวปลอมทั้งหมด รันบน Linux ได้"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import config
import pc_tools

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WIN = os.path.join(ROOT, "windows")
HAVE_SERVER = os.path.exists(os.path.join(_WIN, "jarvis_server.py"))
HAVE_DESKTOP = os.path.exists(os.path.join(ROOT, "desktop", "app.py"))
try:
    import numpy  # noqa: F401
    HAVE_NP = True
except ImportError:  # pragma: no cover
    HAVE_NP = False
try:
    import fastapi  # noqa: F401
    import httpx  # noqa: F401
    import psutil  # noqa: F401
    HAVE_WEB = True
except ImportError:  # pragma: no cover
    HAVE_WEB = False
if HAVE_SERVER:
    sys.path.insert(0, _WIN)


class Ctx:
    def __init__(self, answer=True):
        self.answer = answer
        self.asked = []
        self.statuses = []
        self.chat_id = "t"

    def confirm(self, q):
        self.asked.append(q)
        return self.answer

    def status(self, s):
        self.statuses.append(s)

    def send_photo(self, *_):
        pass


class FakeOps:
    """การกระทำบน Windows แบบปลอม (จอ 2560x1440)"""

    def __init__(self):
        self.calls = []
        self.wins = [{"id": 11, "title": "YouTube - Google Chrome", "minimized": False},
                     {"id": 12, "title": "Book1 - Excel", "minimized": True},
                     {"id": 13, "title": "Microsoft Edge", "minimized": False}]

    def screen(self):
        return {"left": 0, "top": 0, "width": 2560, "height": 1440}

    def mouse(self, action, x=None, y=None, amount=0):
        self.calls.append(("mouse", action, x, y, amount))

    def hotkey(self, codes):
        self.calls.append(("hotkey", tuple(codes)))

    def type_text(self, t):
        self.calls.append(("type", t))

    def windows(self):
        return list(self.wins)

    def window(self, hwnd, action):
        self.calls.append(("window", hwnd, action))

    def screenshot(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (1920, 1080), (10, 20, 30)).save(buf, "PNG")
        return buf.getvalue()

    def power(self, a):
        self.calls.append(("power", a))


def bridge(client):
    """ให้ pc_tools.call (requests) วิ่งเข้าเซิร์ฟเวอร์ทดสอบโดยตรง"""
    def req(method, url, json=None, headers=None, timeout=None):  # noqa: A002, ARG001
        path = url.split("://", 1)[-1]
        path = path[path.index("/"):] if "/" in path else "/"
        return client.request(method, path, json=json, headers=headers)
    return req


# ---------------------------------------------------------------- เสียง

@unittest.skipUnless(HAVE_NP and HAVE_DESKTOP, "ต้องมี numpy + โฟลเดอร์ desktop/")
class TestJarvisFx(unittest.TestCase):
    def test_fx_length_peak_and_finite(self):
        import numpy as np
        from desktop import audio
        sr = 24000
        x = (0.4 * np.sin(np.arange(sr) * 2 * np.pi * 200 / sr)).astype(np.float32)
        y = audio.jarvis_fx(x, sr)
        self.assertEqual(len(y), len(x) + sr * 12 // 100)          # หางเสียงสะท้อน 0.12 วิ
        self.assertTrue(np.isfinite(y).all())
        self.assertAlmostEqual(float(np.max(np.abs(y))), 0.4, places=3)   # ดังเท่าเดิม
        self.assertFalse(np.allclose(y[: len(x)], x))                # เสียงเปลี่ยนจริง

    def test_quiet_input_normalised_up_and_silence_ok(self):
        import numpy as np
        from desktop import audio
        y = audio.jarvis_fx(np.full(1000, 0.01, dtype=np.float32), 16000)
        self.assertAlmostEqual(float(np.max(np.abs(y))), 0.3, places=3)
        z = audio.jarvis_fx(np.zeros(500, dtype=np.float32), 16000)
        self.assertEqual(float(np.max(np.abs(z))), 0.0)

    def test_prepare_wav_cached(self):
        import numpy as np
        from desktop import audio
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "a.wav")
        audio.write_wav(p, (0.3 * np.sin(np.arange(4800) / 5)).astype(np.float32), 24000)
        a1, sr = audio.prepare(p)
        a2, _ = audio.prepare(p)
        self.assertIs(a1, a2)
        self.assertEqual(sr, 24000)


class FakeSource:
    def __init__(self, frames):
        self.data = b"".join(frames)
        self.closed = False

    def read(self, n):
        if not self.data:
            time.sleep(0.01)
            return b"\x00" * n
        out, self.data = self.data[:n], self.data[n:]
        return out

    def close(self):
        self.closed = True


class TestDesktopMic(unittest.TestCase):
    def test_frames_flow_from_source(self):
        import array
        import audio_stream
        loud = array.array("h", [3000, -3000] * (audio_stream.FRAME_SAMPLES // 2)).tobytes()
        src = FakeSource([loud] * 5)
        m = audio_stream.DesktopMic(source=src)
        try:
            f = m._frame(1.0)
            self.assertEqual(len(f), audio_stream.FRAME_BYTES)
            self.assertGreater(audio_stream.rms(f), 1000)
        finally:
            m.close()
        self.assertTrue(src.closed)

    def test_open_mic_picks_desktop(self):
        import audio_stream
        with mock.patch.object(config, "MOCK_PHONE", False), mock.patch.object(config, "ANDROID_APP", False), \
                mock.patch.object(config, "DESKTOP", True, create=True), \
                mock.patch.object(audio_stream, "DesktopMic", lambda: "mic"):
            self.assertEqual(audio_stream.open_mic(), ("mic", "realtime-desktop"))


# ---------------------------------------------------------------- เครื่องมือคุมคอม

@unittest.skipUnless(HAVE_DESKTOP, "ไม่มี desktop_tools")
class TestDesktopTools(unittest.TestCase):
    def setUp(self):
        import desktop_tools
        self.dt = desktop_tools
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        p = mock.patch.object(config, "DATA_DIR", self.d)
        p.start()
        self.addCleanup(p.stop)
        self.f = os.path.join(self.d, "test.txt")
        with open(self.f, "w") as fh:
            fh.write("hi")

    def _run(self, name, args, ctx):
        import agent
        with mock.patch.dict("phone_tools.TOOLS", self.dt.TOOLS, clear=False), \
                mock.patch.object(config, "DESKTOP", True, create=True):
            return agent.execute_tool({"name": name, "input": args, "id": "x"}, ctx)

    def test_risky_tools_marked_dangerous(self):
        for n in ("run_command", "file_op", "install_app", "kill_process", "pc_power", "tablet_do"):
            self.assertTrue(self.dt.TOOLS[n][3], n)
        for n in ("look_screen", "find_files", "windows", "pc_do", "hotkey"):
            self.assertFalse(self.dt.TOOLS[n][3], n)

    def test_delete_refused_keeps_file(self):
        ctx = Ctx(answer=False)
        r = self._run("file_op", {"action": "delete", "path": self.f}, ctx)
        self.assertTrue(r.get("is_error"))
        self.assertTrue(os.path.exists(self.f))
        self.assertIn("ลบ", ctx.asked[0])
        self.assertIn("test.txt", ctx.asked[0])

    def test_delete_confirmed_goes_to_trash(self):
        ctx = Ctx(answer=True)
        r = self._run("file_op", {"action": "delete", "path": self.f}, ctx)
        self.assertIn("ถังขยะ", r["content"])
        self.assertFalse(os.path.exists(self.f))
        self.assertTrue(os.listdir(os.path.join(self.d, "trash")))

    def test_run_command_asks_first(self):
        ctx = Ctx(answer=False)
        with mock.patch.object(self.dt, "_ps") as ps:
            r = self._run("run_command", {"command": "Remove-Item C:\\x"}, ctx)
        ps.assert_not_called()
        self.assertTrue(r.get("is_error"))
        self.assertIn("Remove-Item", ctx.asked[0])
        ctx = Ctx(answer=True)
        with mock.patch.object(self.dt, "_ps", return_value=(0, "ok-out", "")):
            r = self._run("run_command", {"command": "Get-Date"}, ctx)
        self.assertIn("ok-out", r["content"])

    def test_protected_paths_refused_even_if_confirmed(self):
        home = os.path.expanduser("~")
        self.assertTrue(self.dt._protected(home))
        r = self.dt.file_op({"action": "delete", "path": home}, Ctx(True))
        self.assertTrue(r.startswith("ERROR"))

    def test_resolve_path_thai_places(self):
        self.assertEqual(self.dt.resolve_path("เดสก์ท็อป/a.txt"), os.path.join(os.path.expanduser("~"), "Desktop", "a.txt"))
        self.assertEqual(self.dt.resolve_path("Downloads"), os.path.join(os.path.expanduser("~"), "Downloads"))

    def test_find_and_rename(self):
        os.makedirs(os.path.join(self.d, "sub"))
        r = self.dt.find_files({"query": "test", "folder": self.d}, None)
        self.assertIn(self.f, r)
        r = self.dt.file_op({"action": "rename", "path": self.f, "to": "renamed.txt"}, None)
        self.assertTrue(os.path.exists(os.path.join(self.d, "renamed.txt")), r)

    def test_install_rejects_injection(self):
        self.assertTrue(self.dt.install_app({"name": 'x"; rm -rf /'}, None).startswith("ERROR"))

    def test_quick_open_app(self):
        with mock.patch.object(pc_tools, "call", return_value={"ok": True, "text": "เปิด Chrome แล้ว"}) as c:
            r = self.dt.quick("เปิด chrome ให้หน่อย")
        self.assertIn("Chrome", r)
        self.assertEqual(c.call_args[0][1], "/api/open_app")
        self.assertIsNone(self.dt.quick("เปิดไฟล์รายงานแล้วสรุปให้หน่อย"))

    def test_describe_for_confirmation(self):
        self.assertIn("ปิดคอม", self.dt.describe("pc_power", {"action": "shutdown"}))
        self.assertIn("แท็บเล็ต", self.dt.describe("tablet_do", {"task": "ส่งไลน์หาแม่"}))
        d = self.dt.describe("file_op", {"action": "delete", "path": "C:\\Users\\boss\\Desktop\\test.txt"})
        self.assertEqual(d.split("\n")[0], "ลบ test.txt ลงถังขยะ")          # พูดแค่ชื่อไฟล์ ไม่อ่านที่อยู่ยาว
        self.assertIn("Desktop", d)


# ---------------------------------------------------------------- เซิร์ฟเวอร์: มองจอ/เมาส์/หน้าต่าง/แท็บเล็ต

@unittest.skipUnless(HAVE_SERVER and HAVE_WEB, "ต้องมี windows/jarvis_server.py + fastapi")
class TestServerDesktop(unittest.TestCase):
    TOKEN = "t0k"

    def setUp(self):
        import jarvis_server
        from fastapi.testclient import TestClient
        self.js = jarvis_server
        self.fake = FakeOps()
        self._old = jarvis_server.ops
        jarvis_server.ops = self.fake
        self.addCleanup(setattr, jarvis_server, "ops", self._old)
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        p = mock.patch.object(jarvis_server, "MEMORY_FILE", os.path.join(self.d, "mem.json"))
        p.start()
        self.addCleanup(p.stop)
        jarvis_server._relay.clear()
        jarvis_server._seen.clear()
        self.c = TestClient(jarvis_server.make_app(self.TOKEN))
        self.h = {"X-Jarvis-Token": self.TOKEN}
        for k, v in (("PC_SERVER_URL", "http://pc:8766"), ("PC_TOKEN", self.TOKEN), ("DATA_DIR", self.d)):
            pp = mock.patch.object(config, k, v)
            pp.start()
            self.addCleanup(pp.stop)
        pr = mock.patch.object(pc_tools.requests, "request", bridge(self.c))
        pr.start()
        self.addCleanup(pr.stop)

    def test_auth_required(self):
        for m, p in (("GET", "/api/memory"), ("POST", "/api/relay"), ("POST", "/api/mouse"), ("GET", "/api/windows")):
            self.assertEqual(self.c.request(m, p, json={}).status_code, 401, p)

    def test_click_scales_image_coords_to_screen(self):
        r = self.c.post("/api/mouse", json={"action": "click", "x": 640, "y": 360, "img_w": 1280, "img_h": 720},
                        headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.fake.calls[-1], ("mouse", "click", 1280, 720, 0))
        r = self.c.post("/api/mouse", json={"action": "click", "x": 5000, "y": 10}, headers=self.h)
        self.assertEqual(r.status_code, 400)

    def test_hotkeys(self):
        self.c.post("/api/keys", json={"keys": "ctrl+shift+esc"}, headers=self.h)
        self.assertEqual(self.fake.calls[-1], ("hotkey", (0x11, 0x10, 0x1B)))
        self.assertEqual(self.c.post("/api/keys", json={"keys": "ctrl+banana"}, headers=self.h).status_code, 400)

    def test_windows_list_and_focus(self):
        ws = self.c.get("/api/windows", headers=self.h).json()["windows"]
        self.assertEqual(len(ws), 3)
        r = self.c.post("/api/windows", json={"action": "focus", "title": "excel"}, headers=self.h).json()
        self.assertIn("Excel", r["text"])
        self.assertEqual(self.fake.calls[-1], ("window", 12, "focus"))
        self.c.post("/api/windows", json={"action": "maximize", "title": "เอดจ์"}, headers=self.h)
        self.assertEqual(self.fake.calls[-1], ("window", 13, "maximize"))
        self.assertEqual(self.c.post("/api/windows", json={"action": "focus", "title": "photoshop"},
                                     headers=self.h).status_code, 404)

    def test_look_screen_then_click(self):
        import desktop_tools
        r = desktop_tools.look_screen({}, None)
        self.addCleanup(os.remove, r["image_path"])
        from PIL import Image
        with Image.open(r["image_path"]) as im:
            self.assertEqual(im.size, (1280, 720))
        out = desktop_tools.click({"x": 100, "y": 50, "label": "ปุ่มดาวน์โหลด"}, Ctx(True))
        self.assertIn("คลิก", out)
        self.assertEqual(self.fake.calls[-1], ("mouse", "click", 200, 100, 0))

    def test_risky_click_needs_confirmation(self):
        import desktop_tools
        desktop_tools._last_shot.update(w=1280, h=720)
        ctx = Ctx(answer=False)
        out = desktop_tools.click({"x": 10, "y": 10, "label": "Send"}, ctx)
        self.assertIn("ยกเลิก", out)
        self.assertEqual(self.fake.calls, [])
        self.assertTrue(ctx.asked)

    def test_relay_roundtrip_tablet_runs_job(self):
        import desktop_tools
        got = {}

        def tablet():
            time.sleep(0.3)
            pc_tools.relay_once("tablet", runner=lambda text, c: got.setdefault("t", text) and "ส่งไลน์หาแม่แล้ว")
        th = threading.Thread(target=tablet)
        th.start()
        with mock.patch("time.sleep", lambda s: threading.Event().wait(min(s, 0.1))):
            out = desktop_tools.tablet_do({"task": "ส่งไลน์หาแม่ว่ากินข้าวยัง"}, Ctx(True))
        th.join()
        self.assertEqual(got["t"], "ส่งไลน์หาแม่ว่ากินข้าวยัง")
        self.assertEqual(out, "ส่งไลน์หาแม่แล้ว")
        self.assertTrue(pc_tools.tablet_online())

    def test_relay_nobody_home(self):
        with mock.patch("time.sleep", lambda s: None):
            out = pc_tools.relay_ask("x", wait=0.05)
        self.assertIn("แท็บเล็ตยังไม่มารับงาน", out)
        self.assertFalse(pc_tools.tablet_online())

    def test_relay_loop_handles_one_job_and_syncs_memory(self):
        self.c.post("/api/relay", json={"text": "ดูแบตมือถือ", "for": "tablet"}, headers=self.h)
        stop = threading.Event()
        ran = []

        def runner(text, ctx):
            ran.append(text)
            stop.set()
            return "แบต 80%"
        with mock.patch.object(config, "paused", lambda: False):
            pc_tools.relay_loop("tablet", every=0.01, stop=stop, runner=runner)
        self.assertEqual(ran, ["ดูแบตมือถือ"])
        jobs = list(self.js._relay.values())
        self.assertEqual(jobs[0]["status"], "done")
        self.assertEqual(jobs[0]["result"], "แบต 80%")

    def test_memory_sync_three_way(self):
        import extras
        extras._save("memory.json", [{"id": "a", "text": "บอสชอบกาแฟดำ", "t": ""}])
        self.c.put("/api/memory", json={"items": [{"text": "รหัส wifi บ้านอยู่ในโน้ต"}]}, headers=self.h)
        self.assertEqual(pc_tools.sync_memory(), 2)
        texts = {m["text"] for m in extras.memories()}
        self.assertEqual(texts, {"บอสชอบกาแฟดำ", "รหัส wifi บ้านอยู่ในโน้ต"})
        srv = {m["text"] for m in self.c.get("/api/memory", headers=self.h).json()["items"]}
        self.assertEqual(srv, texts)
        extras._save("memory.json", [m for m in extras.memories() if "กาแฟ" not in m["text"]])  # ลืมบนเครื่องนี้
        pc_tools.sync_memory()
        srv = {m["text"] for m in self.c.get("/api/memory", headers=self.h).json()["items"]}
        self.assertEqual(srv, {"รหัส wifi บ้านอยู่ในโน้ต"})


class TestMergeMemory(unittest.TestCase):
    def test_merge(self):
        m = pc_tools.merge_memory
        L = [{"text": "a"}, {"text": "b"}]
        R = [{"text": "a"}, {"text": "c"}]
        self.assertEqual([x["text"] for x in m(L, R, [])], ["a", "c", "b"])
        self.assertEqual([x["text"] for x in m([{"text": "a"}], R, ["a", "c"])], ["a"])     # ลืม c ที่นี่
        self.assertEqual([x["text"] for x in m(L, [{"text": "b"}], ["a", "b"])], ["b"])     # ลืม a อีกฝั่ง


# ---------------------------------------------------------------- HUD / โหมดคอมทั้งระบบ

class TestUiHook(unittest.TestCase):
    def test_states_go_to_hook(self):
        import ui
        got = []
        old = ui.HOOK[0]
        ui.HOOK[0] = lambda s, t, e: got.append((s, t, e))
        try:
            ui.listening()
            ui.heard("จาร์วิส เปิด chrome")
            ui.thinking()
            ui.speaking("เปิดแล้วครับ")
            ui.confirm_request("ลบไฟล์", "/tmp/flag")
            ui.confirm_done(True)
            ui.idle()
        finally:
            ui.HOOK[0] = old
        self.assertEqual([g[0] for g in got], ["listen", "heard", "think", "speak", "confirm", "confirmed", "idle"])
        self.assertEqual(got[4][2], "/tmp/flag")


@unittest.skipUnless(HAVE_DESKTOP, "ไม่มีโฟลเดอร์ desktop/")
class TestDesktopMode(unittest.TestCase):
    def test_desktop_process_sees_only_pc_tools(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        env = dict(os.environ, DESKTOP="1", LOCALAPPDATA=d, HOME=d, USERPROFILE=d)
        for k in ("BOT_DATA_DIR", "BOT_ENV_FILE", "OLLAMA_URL", "PC_SERVER_URL", "LOCAL_STT_URL", "DISABLED_TOOLS",
                  "ROUTER", "MOCK_PHONE"):
            env.pop(k, None)
        os.makedirs(os.path.join(d, "JarvisServer"))
        with open(os.path.join(d, "JarvisServer", "jarvis_token.txt"), "w") as f:
            f.write("tok123")
        code = ("import json, config, phone_tools, voice, voice_chat, agent\n"
                "print(json.dumps({'tools': sorted(phone_tools.TOOLS), "
                "'lean': [s['name'] for s in phone_tools.claude_tool_specs(lean=True)], "
                "'player': voice._player(), 'chat': voice_chat.owner_chat_id(), 'token': config.PC_TOKEN, "
                "'ollama': config.OLLAMA_URL, 'stt': config.LOCAL_STT_URL, 'data': config.DATA_DIR, "
                "'router': config.ROUTER, 'prompt': 'คอม Windows' in agent._base_prompt()}))")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                             timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        r = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertIn("look_screen", r["tools"])
        self.assertIn("run_command", r["tools"])
        for phone_only in ("send_dm", "open_app", "tap_text", "torch", "send_sms"):
            self.assertNotIn(phone_only, r["tools"])
            self.assertNotIn(phone_only, r["lean"])
        self.assertEqual(r["player"], "desktop")
        self.assertEqual(r["chat"], "desktop")
        self.assertEqual(r["token"], "tok123")
        self.assertEqual(r["ollama"], "http://127.0.0.1:11434")
        self.assertEqual(r["stt"], "http://127.0.0.1:8765")
        self.assertTrue(r["data"].startswith(d))
        self.assertFalse(r["router"])
        self.assertTrue(r["prompt"])

    def test_parse_hotkey(self):
        code = "from desktop.app import parse_hotkey as p; print(p('ctrl+alt+j'), p('win+f9'))"
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60,
                             env=dict(os.environ, LOCALAPPDATA=tempfile.gettempdir()))
        self.assertEqual(out.stdout.strip(), "(16387, 74) (16392, 120)", out.stderr[-500:])


if __name__ == "__main__":
    unittest.main()
