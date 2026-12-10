"""รุ่นเครื่อง MatePad 11.5: ตัดเครื่องมือที่ไม่มีฮาร์ดแวร์ + ตอบทางเลือกเมื่อสั่งโทร/SMS + ปิดการเขียนความสามารถใหม่เอง"""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.update({"MOCK_PHONE": "1", "ANTHROPIC_API_KEY": "test", "TELEGRAM_BOT_TOKEN": "test",
                   "ALLOWED_USER_IDS": "111"})
os.environ.setdefault("SHARED_STORAGE", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # tests/ → isolation.py
import isolation  # noqa: E402
import phone_tools  # noqa: E402
import quick  # noqa: E402

NO_HW = {"send_sms", "list_sms", "make_call", "call_log", "mobile_data", "hotspot", "nfc"}


class TestToolList(unittest.TestCase):
    def test_profile_hides_tools_without_hardware(self):
        self.assertEqual(config.DEVICE_PROFILE, "matepad115")
        names = {s["name"] for s in phone_tools.claude_tool_specs()}
        self.assertFalse(names & NO_HW, names & NO_HW)
        for n in ("make_video", "ask_ai_app", "prepare_upload", "run_shell", "diagnose_open"):
            self.assertNotIn(n, names)
        for n in ("open_app", "wifi", "bluetooth", "send_dm", "make_slides", "read_file", "set_timer"):
            self.assertIn(n, names)                       # แกนหลักยังอยู่ครบ
        self.assertLessEqual(len(names), 75)

    def test_profile_off_even_with_custom_disabled_list(self):
        """ตั้ง DISABLED_TOOLS เองใน .env ก็ยังตัดเครื่องมือที่เครื่องไม่มีฮาร์ดแวร์"""
        with mock.patch.object(config, "DISABLED_TOOLS", set(config.PROFILE_OFF)):
            names = {s["name"] for s in phone_tools.claude_tool_specs()}
        self.assertFalse(names & NO_HW)

    def test_all_listed_tools_exist(self):
        """ชื่อเครื่องมือในชุดย่อยทุกชุดต้องมีจริง (เคยมี watch_* / look_at_user ที่ไม่มีตัวจริง)"""
        listed = set(phone_tools.CORE_TOOLS) | set(phone_tools.LOCAL_BASE) | set(phone_tools.LEAN_TOOLS)
        for _, names in phone_tools.LOCAL_GROUPS:
            listed |= set(names)
        missing = {n for n in listed if n not in phone_tools.TOOLS and n != "web_search"}
        self.assertFalse(missing, missing)

    def test_location_has_no_gps_option(self):
        enum = phone_tools.TOOLS["get_location"][2]["properties"]["provider"]["enum"]
        self.assertNotIn("gps", enum)


class TestNoHardwareReply(unittest.TestCase):
    def setUp(self):
        isolation.fresh_memory(self)

    def test_call_suggests_line(self):
        r = quick.handle("โทรหาแม่")
        self.assertIn("ไม่มีซิม", r)
        self.assertIn("ส่งไลน์หาแม่", r)

    def test_sms_and_mobile_data(self):
        self.assertIn("ไม่มีซิม", quick.handle("ส่ง sms หาพี่ต้น"))
        self.assertIn("เน็ตมือถือ", quick.handle("เปิดเน็ตมือถือ"))
        self.assertIn("NFC", quick.handle("เปิด NFC"))

    def test_internet_calls_and_reminders_not_blocked(self):
        for t in ("โทรไลน์หาแม่", "วิดีโอคอลหาแม่", "เตือนให้โทรหาแม่ในอีก 1 ชั่วโมง", "เปิด wifi"):
            self.assertIsNone(quick.no_hardware(t), t)

    def test_profile_none_keeps_old_behaviour(self):
        with mock.patch.object(config, "NO_SIM", False):
            self.assertIsNone(quick.no_hardware("โทรหาแม่"))


class TestPluginsOff(unittest.TestCase):
    def test_create_blocked_by_default(self):
        import plugins
        self.assertFalse(config.ENABLE_PLUGINS)
        with mock.patch.object(plugins, "create") as create:
            r = plugins.handle_text("เพิ่มความสามารถ: ปิดไวไฟแล้วเปิดห้ามรบกวน", mock.Mock())
        self.assertIn("ปิดอยู่", r)
        create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
