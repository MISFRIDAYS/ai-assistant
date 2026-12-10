"""ตัวช่วยให้เทสต์ไม่ได้รับ "ความจำ" ที่เทสต์อื่นทิ้งไว้ — ผลเทสต์ต้องเหมือนเดิมไม่ว่ารันลำดับไหน

ที่เคยรั่วข้ามเทสต์จริง (ตรวจด้วย pytest -p randomly):
- DATA_DIR ใช้ร่วมกันทั้งชุด → "แอปที่ส่งข้อความล่าสุด" (skills.json) / คนนี้คุยแอปไหน (contacts.json)
  ทำให้ "ส่งข้อความหาแม่ว่า..." หรือ "โทรหาแม่" ถูกส่ง/โทรทันทีแทนที่จะคืน None
- perf._IGNORED / perf._TOOLS (ในหน่วยความจำ) → คำสั่งถูกนับเป็น "ไม่ได้สั่ง" หรือมีเครื่องมือของเทสต์อื่นติดมา
- agent._fast_chat_off (พัก Groq ชั่วคราว) → เทสต์ที่คาดว่าใช้ Groq ไปใช้ตัวหลักแทน
"""
import os
import shutil
import tempfile
from unittest import mock

import config


def _patch(tc, target, name, value):
    p = mock.patch.object(target, name, value)
    p.start()
    tc.addCleanup(p.stop)


def fresh_memory(tc):
    """ที่เก็บข้อมูลใหม่ว่างเปล่าสำหรับเทสต์นี้ (skills.json, contacts.json ฯลฯ) คืนของเดิมเมื่อจบ"""
    import contacts
    d = tempfile.mkdtemp()
    tc.addCleanup(shutil.rmtree, d, True)
    _patch(tc, config, "DATA_DIR", d)
    _patch(tc, contacts, "_PATH", os.path.join(d, "contacts.json"))
    _patch(tc, contacts, "_db", {"d": None})
    return d


def fresh_runtime(tc):
    """ล้างสถานะในหน่วยความจำที่เทสต์อื่นตั้งไว้ (บันทึกความเร็ว/เครื่องมือ, การพักตัวสำรอง)"""
    import agent
    import perf
    _patch(tc, perf, "_IGNORED", [0.0])
    _patch(tc, perf, "_TOOLS", [])
    _patch(tc, agent, "_fast_chat_off", [0.0])
