"""คอมเป็นเวิร์กสเตชัน: เชื่อมคอมครั้งเดียว → ตั้ง Ollama + Whisper ให้เอง · คอมปิด → NanoGPT
รวมถึงชุดทดสอบเลือกโมเดล (windows/model_check.py, windows/stt_check.py) — ใช้ตัวปลอม ไม่ต้องมี GPU"""
import importlib
import os
import sys
import unittest
from unittest import mock

import config
import pc_tools

_WIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "windows")
HAVE_WIN = os.path.exists(os.path.join(_WIN, "model_check.py"))          # ในแอปมือถือไม่มีโฟลเดอร์ windows/
if HAVE_WIN and _WIN not in sys.path:
    sys.path.insert(0, _WIN)

SERVICES = {"ollama": {"ok": True, "port": 11434, "models": ["nomic-embed-text:latest", "gemma4:12b", "qwen3.5:9b"]},
            "whisper": {"ok": True, "port": 8765, "model": "biodatlab/whisper-th-large-v3-combined"}}


class TestDiscover(unittest.TestCase):
    def setUp(self):
        p = mock.patch.multiple(config, PC_SERVER_URL="http://100.64.1.2:8766,http://192.168.1.50:8766",
                                PC_TOKEN="abcd", OLLAMA_MODEL="qwen3.5:9b", CLOUD_API_KEY="")
        p.start()
        self.addCleanup(p.stop)

    def _discover(self, svc=SERVICES, err=None):
        def fake(method, path, body=None, timeout=None, raw=False):
            self.assertEqual((method, path), ("GET", "/api/services"))
            if err:
                raise pc_tools.PcError(err)
            return svc
        with mock.patch.object(pc_tools, "call", side_effect=fake):
            return pc_tools.discover()

    def test_all_services_every_host_right_port(self):
        d = self._discover()
        self.assertTrue(d["pc"] and d["ollama"] and d["whisper"])
        e = d["env"]
        self.assertEqual(e["OLLAMA_URL"], "http://100.64.1.2:11434,http://192.168.1.50:11434")
        self.assertEqual(e["LOCAL_STT_URL"], "http://100.64.1.2:8765,http://192.168.1.50:8765")
        self.assertEqual(e["LLM_PROVIDER"], "ollama")
        self.assertEqual(e["OLLAMA_MODEL"], "qwen3.5:9b")
        self.assertEqual(e["STT_PROVIDER"], "auto")              # คอมก่อน → คอมปิดใช้ NanoGPT (ไม่ใช่ local อย่างเดียว)
        self.assertIn("✓", d["summary"])
        self.assertNotIn("✗", d["summary"])

    def test_cloud_fallback_only_with_key(self):
        self.assertTrue(self._discover()["need_cloud_key"])
        self.assertNotIn("LLM_FALLBACK", self._discover()["env"])
        with mock.patch.object(config, "CLOUD_API_KEY", "sk-nano-x"):
            d = self._discover()
        self.assertFalse(d["need_cloud_key"])
        self.assertEqual(d["env"]["LLM_FALLBACK"], "cloud")

    def test_whisper_down_keeps_stt_untouched(self):
        svc = {"ollama": SERVICES["ollama"], "whisper": {"ok": False, "port": 8765}}
        d = self._discover(svc)
        self.assertNotIn("LOCAL_STT_URL", d["env"])
        self.assertNotIn("STT_PROVIDER", d["env"])
        self.assertIn("🎤 Whisper ✗", d["summary"])

    def test_pc_offline_sets_nothing(self):
        d = self._discover(err="ต่อคอมไม่ได้")
        self.assertFalse(d["pc"])
        self.assertEqual(d["env"], {})
        self.assertIn("ต่อคอมไม่ได้", d["error"])
        self.assertIn("🖥️ สั่งคอม ✗", d["summary"])

    def test_custom_ollama_port(self):
        svc = {"ollama": {"ok": True, "port": 11500, "models": ["qwen3.5:9b"]}, "whisper": {"ok": False}}
        self.assertTrue(self._discover(svc)["env"]["OLLAMA_URL"].endswith(":11500"))

    def test_with_port(self):
        self.assertEqual(pc_tools._with_port("http://pc.tail1234.ts.net:8766", 8765), "http://pc.tail1234.ts.net:8765")
        self.assertEqual(pc_tools._with_port("192.168.1.5:8766", 11434), "http://192.168.1.5:11434")
        self.assertEqual(pc_tools._with_port("https://h:8766/x", 1), "https://h:1")

    def test_pick_model(self):
        names = ["llama3:8b", "gemma4:12b", "qwen3.5:9b"]
        self.assertEqual(pc_tools.pick_model(names), "qwen3.5:9b")
        self.assertEqual(pc_tools.pick_model(names, "gemma4:12b"), "gemma4:12b")   # ผู้ใช้เลือกไว้แล้ว → คงไว้
        self.assertEqual(pc_tools.pick_model(names, "missing:1b"), "qwen3.5:9b")
        self.assertEqual(pc_tools.pick_model(["nomic-embed-text", "llama3:8b"]), "llama3:8b")
        self.assertEqual(pc_tools.pick_model([]), "")


class TestConfigDefaults(unittest.TestCase):
    KEYS = ("LLM_PROVIDER", "LLM_FALLBACK", "OLLAMA_URL", "CLOUD_API_KEY")

    def tearDown(self):
        importlib.reload(config)

    def _load(self, **env):
        base = {k: v for k, v in os.environ.items() if k not in self.KEYS}
        with mock.patch.dict(os.environ, {**base, **env}, clear=True):
            return importlib.reload(config)

    def test_pc_brain_defaults_to_ollama_with_nano_fallback(self):
        c = self._load(OLLAMA_URL="http://100.64.1.2:11434", CLOUD_API_KEY="sk-nano-x")
        self.assertEqual((c.LLM_PROVIDER, c.LLM_FALLBACK), ("ollama", "cloud"))

    def test_pc_brain_without_cloud_key_falls_back_to_groq(self):
        c = self._load(OLLAMA_URL="http://100.64.1.2:11434")
        self.assertEqual((c.LLM_PROVIDER, c.LLM_FALLBACK), ("ollama", "groq"))

    def test_no_pc_keeps_old_defaults(self):
        c = self._load()
        self.assertEqual((c.LLM_PROVIDER, c.LLM_FALLBACK), ("claude", "groq"))

    def test_explicit_values_win(self):
        c = self._load(OLLAMA_URL="http://x:11434", LLM_PROVIDER="cloud", LLM_FALLBACK="none", CLOUD_API_KEY="k")
        self.assertEqual((c.LLM_PROVIDER, c.LLM_FALLBACK), ("cloud", "none"))


class TestGuessWhisper(unittest.TestCase):
    """เชื่อมคอมตอน Whisper ยังไม่พร้อม → LOCAL_STT_URL ว่าง → ต้องเดาจากที่อยู่คอมเอง (ไม่งั้นสั่งเสียงเงียบ)"""
    KEYS = ("OLLAMA_URL", "PC_SERVER_URL", "LOCAL_STT_URL", "LOCAL_STT_GUESS", "GROQ_API_KEY",
            "CLOUD_API_KEY", "CF_API_TOKEN", "CF_ACCOUNT_ID", "GEMINI_API_KEY", "STT_PROVIDER")

    def tearDown(self):
        importlib.reload(config)

    def _load(self, **env):
        base = {k: v for k, v in os.environ.items() if k not in self.KEYS}
        with mock.patch.dict(os.environ, {**base, **env}, clear=True):
            return importlib.reload(config)

    def test_from_ollama_host(self):
        c = self._load(OLLAMA_URL="http://192.168.1.5:11434")
        self.assertEqual(c.LOCAL_STT_URL, "http://192.168.1.5:8765")
        import voice
        self.assertTrue(voice.stt_available())

    def test_from_pc_server_first_host(self):
        c = self._load(PC_SERVER_URL="http://100.64.1.2:8766,http://192.168.1.50:8766")
        self.assertEqual(c.LOCAL_STT_URL, "http://100.64.1.2:8765")

    def test_not_for_ollama_cloud(self):
        c = self._load(OLLAMA_URL="https://ollama.com")
        self.assertEqual(c.LOCAL_STT_URL, "")

    def test_explicit_and_opt_out(self):
        self.assertEqual(self._load(OLLAMA_URL="http://1.2.3.4:11434", LOCAL_STT_URL="http://9.9.9.9:8765").LOCAL_STT_URL,
                         "http://9.9.9.9:8765")
        self.assertEqual(self._load(OLLAMA_URL="http://1.2.3.4:11434", LOCAL_STT_GUESS="0").LOCAL_STT_URL, "")


class TestSttErrorIsSpoken(unittest.TestCase):
    """ถอดเสียงล้มเหลว → ขึ้นเหตุผลบนแผงผู้ช่วย (จำกัดความถี่) แทนการเงียบ"""

    def test_tells_once_per_window(self):
        import voice
        import voice_chat
        voice_chat._STT_WARN[0] = 0.0
        with mock.patch.object(voice_chat.ui, "done") as done, \
                mock.patch.dict(voice._READY, {k: (lambda: False) for k in ("gemini", "groq", "cloudflare", "nano")}):
            self.assertTrue(voice_chat._tell_stt_error(voice.VoiceError("Whisper บนคอม: ต่อไม่ได้")))
            self.assertFalse(voice_chat._tell_stt_error(voice.VoiceError("อีกครั้ง")))
        done.assert_called_once()
        msg = done.call_args[0][0]
        self.assertIn("Whisper บนคอม", msg)
        self.assertIn("Groq", msg)


class TestPcOffSwitchesToNano(unittest.TestCase):
    """คอมปิด → สมองสลับไป NanoGPT (cloud) และถอดเสียงลองคอมก่อน แล้วค่อย NanoGPT"""

    def test_llm_falls_back_to_cloud(self):
        import agent
        import ollama_client
        seen = []

        def fake(name, history, tools, on_text, system=None):
            seen.append(name)
            if name == "ollama":
                raise ollama_client.OllamaError("เชื่อมต่อคอมไม่ได้ (ConnectTimeout)")
            return {"content": [{"type": "text", "text": "ตอบจาก NanoGPT"}], "stop_reason": "end_turn"}

        with mock.patch.multiple(config, LLM_PROVIDER="ollama", LLM_FALLBACK="cloud", OLLAMA_URL="http://pc:11434",
                                 CLOUD_API_KEY="sk-nano-x"), \
                mock.patch.object(agent, "ollama_reachable", return_value=True), \
                mock.patch.object(agent, "_call_provider", side_effect=fake), \
                mock.patch.object(agent, "_fallback_until", [0.0]), \
                mock.patch.object(agent, "_fallback_to", ["groq"]):
            r = agent.call_llm([{"role": "user", "content": "สวัสดี"}], [])
        self.assertEqual(seen, ["ollama", "cloud"])
        self.assertEqual(r["content"][0]["text"], "ตอบจาก NanoGPT")

    def test_known_offline_pc_goes_straight_to_cloud(self):
        import agent
        seen = []
        with mock.patch.multiple(config, LLM_PROVIDER="ollama", LLM_FALLBACK="cloud", OLLAMA_URL="http://pc:11434",
                                 CLOUD_API_KEY="sk-nano-x"), \
                mock.patch.object(agent, "ollama_reachable", return_value=False), \
                mock.patch.object(agent, "_call_provider",
                                  side_effect=lambda n, *a, **k: seen.append(n) or {"content": []}), \
                mock.patch.object(agent, "_fallback_until", [0.0]):
            agent.call_llm([{"role": "user", "content": "สวัสดี"}], [])
        self.assertEqual(seen, ["cloud"])

    def test_stt_tries_pc_then_nano(self):
        import voice
        with mock.patch.multiple(config, STT_PROVIDER="auto", LOCAL_STT_URL="http://pc:8765", GROQ_API_KEY="",
                                 CLOUD_API_KEY="sk-nano-x", CLOUD_BASE_URL=config.NANO_URL), \
                mock.patch.object(voice, "gemini_stt_ready", return_value=False), \
                mock.patch.object(voice, "cf_stt_ready", return_value=False), \
                mock.patch.dict(voice._READY, {"gemini": lambda: False, "cloudflare": lambda: False}), \
                mock.patch.dict(os.environ, {"NANO_API_KEY": ""}), \
                mock.patch.object(voice, "_off", {}):
            self.assertEqual(voice.stt_chain(), ["local", "nano"])


class TestBootStatus(unittest.TestCase):
    def test_brain_voice_pc(self):
        import jarvis
        import ollama_client
        with mock.patch.multiple(config, LLM_PROVIDER="ollama", OLLAMA_URL="http://pc:11434", OLLAMA_MODEL="qwen3.5:9b",
                                 LOCAL_STT_URL="", PC_SERVER_URL=""), \
                mock.patch.object(ollama_client, "ping", return_value=(True, "ok")):
            s = jarvis.boot_status(timeout=0.5)
        self.assertEqual((s["brain"], s["brain_name"]), (True, "OLLAMA qwen3.5:9b"))
        self.assertIsNone(s["voice"])
        self.assertIsNone(s["pc"])

    def test_pc_off_shows_fallback(self):
        import jarvis
        import ollama_client
        with mock.patch.multiple(config, LLM_PROVIDER="ollama", LLM_FALLBACK="cloud", OLLAMA_URL="http://pc:11434",
                                 LOCAL_STT_URL="", PC_SERVER_URL=""), \
                mock.patch.object(ollama_client, "ping", return_value=(False, "ต่อไม่ได้")):
            s = jarvis.boot_status(timeout=0.5)
        self.assertFalse(s["brain"])
        self.assertIn("NANOGPT", s["brain_name"])

    def test_cloud_brain_not_checked(self):
        import jarvis
        with mock.patch.multiple(config, LLM_PROVIDER="cloud", LOCAL_STT_URL="", PC_SERVER_URL=""):
            s = jarvis.boot_status(timeout=0.5)
        self.assertIsNone(s["brain"])
        self.assertEqual(s["brain_name"], "NANOGPT")


@unittest.skipUnless(HAVE_WIN, "ไม่มีโฟลเดอร์ windows/ (ในแอปมือถือ)")
class TestModelCheck(unittest.TestCase):
    def test_scoring_and_winner(self):
        import model_check as mc
        cases = [("เปิด chrome บนคอม", ["pc_do"], {"action": ["open_app"], "target": ["chrome"]}),
                 ("ตั้งปลุก 6 โมงครึ่ง", ["set_alarm"], {"hour": ["6", "18"], "minute": ["30"]})]
        answers = {
            "good": {"เปิด chrome บนคอม": [("pc_do", {"action": "open_app", "target": "Google Chrome"})],
                     "ตั้งปลุก 6 โมงครึ่ง": [("set_alarm", {"hour": 6, "minute": 30})]},
            "half": {"เปิด chrome บนคอม": [("pc_do", {"action": "open_url", "target": "chrome"})],
                     "ตั้งปลุก 6 โมงครึ่ง": []},
        }

        def call(model, text):
            if model == "broken":
                raise RuntimeError("model not found")
            return answers[model].get(text, []), 1.0 if model == "good" else 0.5

        log = []
        res = mc.run(["half", "good", "broken"], cases, call, out=log.append)
        by = {r["model"]: r for r in res}
        self.assertEqual((by["good"]["tool"], by["good"]["args"]), (1.0, 1.0))
        self.assertEqual((by["half"]["tool"], by["half"]["args"]), (0.5, 0.0))
        self.assertEqual(by["broken"]["tool"], 0.0)
        self.assertEqual(mc.best(res)["model"], "good")
        self.assertIn("good", mc.table(res))

    def test_cases_use_real_tool_names(self):
        import model_check as mc
        import phone_tools
        offered = {s.get("name") for s in phone_tools.claude_tool_specs()} | set(pc_tools.PC_TOOL_NAMES)
        for text, tools, _ in mc.CASES:          # ต้องมีอย่างน้อย 1 ตัวที่ผู้ช่วยส่งให้โมเดลจริง (ไม่ใช่ตัวที่ปิดไว้)
            self.assertTrue(set(tools) & offered, f"{text}: {tools}")

    def test_args_checked_across_call_when_field_missing(self):
        import model_check as mc
        self.assertEqual(mc.score_case([("schedule", {"time": "06:30", "text": "ปลุก"})], ["set_alarm", "schedule"],
                                       {"hour": ["6"], "minute": ["30"]}), (True, True))
        self.assertEqual(mc.score_case([("pc_do", {"action": "close_app"})], ["pc_do"], {"action": ["open_app"]}),
                         (True, False))
        self.assertGreaterEqual(len(mc.CASES), 25)


@unittest.skipUnless(HAVE_WIN, "ไม่มีโฟลเดอร์ windows/ (ในแอปมือถือ)")
class TestSttCheck(unittest.TestCase):
    def test_cer(self):
        import stt_check as sc
        self.assertEqual(sc.cer("เปิด chrome บนคอม", "เปิด Chrome บนคอม"), 0.0)
        self.assertAlmostEqual(sc.cer("abcd", "abxd"), 0.25)
        self.assertEqual(sc.cer("", ""), 0.0)

    def test_pairs_and_winner(self):
        import tempfile
        import stt_check as sc
        d = tempfile.mkdtemp()
        for n, t in (("01", "เปิดไฟ"), ("02", "ปิดไฟ")):
            open(os.path.join(d, n + ".m4a"), "wb").close()
            with open(os.path.join(d, n + ".txt"), "w", encoding="utf-8") as f:
                f.write(t)
        open(os.path.join(d, "03.m4a"), "wb").close()                  # ไม่มี .txt → ข้าม
        items = sc.pairs(d)
        self.assertEqual([os.path.basename(p) for p, _ in items], ["01.m4a", "02.m4a"])
        outs = {"perfect": {"01.m4a": "เปิดไฟ", "02.m4a": "ปิดไฟ"}, "bad": {"01.m4a": "เปิด", "02.m4a": "ปิดไฟ"}}
        res = sc.run(["bad", "perfect"], items, lambda m: (lambda p: outs[m][os.path.basename(p)]), out=lambda *_: None)
        self.assertEqual(sc.best(res)["model"], "perfect")


if __name__ == "__main__":
    unittest.main()


class TestEmojiHallucination(unittest.TestCase):
    """โมเดล Whisper ไทยบนคอมหลอนอีโมจิต่อท้ายคำปลุก (จาก log จริงของผู้ใช้) → ต้องเก็บคำปลุกไว้ ไม่ทิ้งทั้งประโยค"""

    def judge(self, text):
        import voice
        return voice._judge(text, [], "", "คอม (Whisper)")

    def test_wake_with_emoji_tail_kept(self):
        import voice_chat
        for raw in ("เฮ้! จาร์วิส! " + "❤️" * 14, "เฮ้จาร์วิส!" + "⭐" * 16, "เฮ้ย เอไอ! " + "💬" * 30,
                    "เฮ้ย! ชาร์วิส! " + "❤️" * 14):
            out = self.judge(raw)
            self.assertTrue(out, raw)
            self.assertNotRegex(out, "[❤⭐💬]")
            self.assertTrue(voice_chat.find_wake(out)[0], out)

    def test_wake_with_repeated_tail_keeps_only_wake(self):
        self.assertEqual(self.judge("จาร์วิส, โน้ตของคุณ, โน้ตของคุณ, โน้ตของ"), "จาร์วิส")

    def test_pure_junk_dropped(self):
        self.assertEqual(self.judge("⚡" * 30), "")
        self.assertEqual(self.judge("โน้ตของคุณ โน้ตของคุณ โน้ตของคุณ โน้ตของคุณ"), "")

    def test_normal_sentence_unchanged(self):
        self.assertEqual(self.judge("จาร์วิส เปิดยูทูป"), "จาร์วิส เปิดยูทูป")

    def test_server_clean(self):
        if not HAVE_WIN:
            self.skipTest("ไม่มีโฟลเดอร์ windows/")
        import importlib.util
        spec = importlib.util.spec_from_file_location("ws_clean", os.path.join(_WIN, "whisper_server.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.clean("เฮ้! จาร์วิส! ❤️❤️❤️"), "เฮ้! จาร์วิส!")
