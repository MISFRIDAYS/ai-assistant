"""เทียบโมเดล Ollama บนคอมด้วยคำสั่งภาษาไทยจริง → เลือกสมองที่เหมาะกับ JARVIS ที่สุด

รันบนคอม (ในโฟลเดอร์ huawei-ai-bot) ด้วย Python ที่ติดตั้งมากับ JARVIS:
    "%LOCALAPPDATA%\\JarvisServer\\venv\\Scripts\\python.exe" windows\\model_check.py            # ทุกโมเดลใน Ollama
    "%LOCALAPPDATA%\\JarvisServer\\venv\\Scripts\\python.exe" windows\\model_check.py --models qwen3.5:9b,gemma4:12b --repeat 2

แต่ละประโยคส่งเข้าโมเดลพร้อมเครื่องมือชุดจริงของผู้ช่วย (phone_tools.relevant_tool_specs + system prompt จริง)
แล้วให้คะแนน: เลือกเครื่องมือถูกไหม · อาร์กิวเมนต์หลักถูกไหม · ตอบเร็วแค่ไหน
ไม่แตะมือถือ/คอมจริง (MOCK_PHONE=1 · ไม่รันเครื่องมือ แค่ดูว่าโมเดลเลือกอะไร)
"""
import argparse
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)

# (ประโยค, เครื่องมือที่ยอมรับ, {อาร์กิวเมนต์: ค่าที่ยอมรับ (มีคำใดคำหนึ่ง)})
CASES = [
    # ส่งข้อความ (จาก tests/test_real_phrases.py)
    ("ส่งข้อความหาแม่ในไลน์ว่ากินข้าวยัง", ["send_dm"], {"app": ["line", "ไลน์"], "to": ["แม่"], "text": ["กินข้าวยัง"]}),
    ("ส่งไลน์หาเกตุว่าเดี๋ยวโทรกลับ", ["send_dm"], {"to": ["เกตุ"], "text": ["โทรกลับ"]}),
    ("เข้าไอจีแล้วส่งข้อความหาต้นว่าพรุ่งนี้เจอกัน", ["send_dm"], {"app": ["instagram", "ig", "ไอจี"], "to": ["ต้น"]}),
    ("ทักเฟสหาพี่บอยว่าว่างไหม", ["send_dm"], {"app": ["messenger", "facebook", "เฟส"], "to": ["บอย"]}),
    # คอม (JARVIS)
    ("เปิด chrome บนคอม", ["pc_do"], {"action": ["open_app"], "target": ["chrome"]}),
    ("ปิด spotify ในคอมให้หน่อย", ["pc_do"], {"action": ["close_app"], "target": ["spotify"]}),
    ("เสียงคอม 30", ["pc_do"], {"action": ["volume"], "level": ["30"]}),
    ("ล็อกคอมให้หน่อย", ["pc_do"], {"action": ["lock"]}),
    ("คอมใช้แรมเท่าไหร่", ["pc_status"], {}),
    ("เปิดเว็บ youtube.com บนคอม", ["pc_do"], {"action": ["open_url", "open_app"], "target": ["youtube"]}),
    ("ข้ามเพลงบนคอม", ["pc_do"], {"action": ["next"]}),
    # เวลา
    ("ตั้งปลุก 6 โมงครึ่ง", ["set_alarm", "schedule"], {"hour": ["6", "18"], "minute": ["30"]}),   # set_alarm ปิดไว้โดยค่าเริ่มต้น
    ("ปลุกตีห้า", ["set_alarm", "schedule"], {"hour": ["5"]}),
    ("จับเวลา 5 นาที", ["set_timer"], {"seconds": ["300"]}),
    ("อีก 20 นาทีเตือนให้ปิดเตา", ["remind_me", "schedule"], {"text": ["เตา"]}),
    # ค้นเว็บ
    ("พรุ่งนี้ฝนตกไหม", ["web_search"], {}),
    ("ราคาทองวันนี้เท่าไหร่", ["web_search"], {"query": ["ทอง", "gold"]}),
    # มือถือ
    ("เปิดยูทูป", ["open_app"], {"app": ["youtube", "ยูทูป"]}),
    ("เปิดไลน์", ["open_app"], {"app": ["line", "ไลน์"]}),
    ("แบตเหลือเท่าไหร่", ["battery_status", "device_health"], {}),
    ("เปิดไฟฉาย", ["torch"], {"on": ["true", "1"]}),
    ("ลดความสว่างเหลือ 30", ["brightness"], {"level": ["30"]}),
    ("ปิดไวไฟ", ["wifi"], {"on": ["false", "0"]}),
    ("เพิ่มเสียงเป็น 80", ["set_volume"], {"volume": ["80"]}),
    ("มีแจ้งเตือนอะไรบ้าง", ["list_notifications"], {}),
    ("หาไฟล์ pdf รายงานประชุม", ["find_files"], {"query": ["รายงาน", "ประชุม", "pdf"]}),
]


def _prepare(url, model):
    """ตั้ง env ให้โหลดโค้ดผู้ช่วยแบบจำลอง (ไม่อ่าน .env จริง · เปิดเครื่องมือคอมไว้ให้โมเดลเห็น)"""
    tmp = tempfile.mkdtemp(prefix="model_check_")
    env_file = os.path.join(tmp, "empty.env")
    open(env_file, "w").close()
    os.environ.update({
        "MOCK_PHONE": "1", "BOT_ENV_FILE": env_file, "BOT_DATA_DIR": tmp, "SHARED_STORAGE": tmp,
        "LLM_PROVIDER": "ollama", "OLLAMA_URL": url, "OLLAMA_MODEL": model,
        "PC_SERVER_URL": "http://127.0.0.1:8766", "PC_TOKEN": "x",
    })
    for k, v in {"TELEGRAM_BOT_TOKEN": "x", "ANTHROPIC_API_KEY": "x", "ALLOWED_USER_IDS": "1"}.items():
        os.environ.setdefault(k, v)
    if BOT not in sys.path:
        sys.path.insert(0, BOT)


def list_models(url):
    import requests
    r = requests.get(url.rstrip("/") + "/api/tags", timeout=10)
    names = [m.get("name", "") for m in r.json().get("models", [])]
    return [n for n in names if n and "embed" not in n.lower()]


def ollama_call(model, text):
    """ส่ง 1 ประโยคเข้าโมเดล → (รายการเรียกเครื่องมือ [(ชื่อ, args)], วินาที)"""
    import agent
    import config
    import ollama_client
    import phone_tools
    config.OLLAMA_MODEL = model
    system = agent.system_prompt()
    tools = phone_tools.relevant_tool_specs(text)
    t0 = time.time()
    r = ollama_client.create_message(system, [{"role": "user", "content": text}], tools, max_tokens=512)
    dt = time.time() - t0
    calls = [(b.get("name"), b.get("input") or {}) for b in r.get("content", []) if b.get("type") == "tool_use"]
    return calls, dt


def _arg_ok(got, accepted):
    g = json.dumps(got, ensure_ascii=False).lower() if isinstance(got, (dict, list)) else str(got).lower()
    return any(a.lower() in g for a in accepted)


def score_case(calls, tools, args):
    """(เลือกเครื่องมือถูก, อาร์กิวเมนต์ถูก) — ดูการเรียกแรกที่ตรงชื่อ
    อาร์กิวเมนต์: ดูช่องชื่อนั้นก่อน ถ้าเครื่องมือไม่มีช่องนั้น (เช่น schedule ใช้ "time") ดูทั้งคำขอแทน"""
    for name, inp in calls:
        if name in tools:
            inp = inp if isinstance(inp, dict) else {}
            ok_args = all(_arg_ok(inp[k] if k in inp else inp, v) for k, v in args.items())
            return True, ok_args
    return False, False


def run(models, cases=CASES, call=ollama_call, repeat=1, out=print):
    """รันทุกโมเดล → [{"model", "tool", "args", "avg_s", "p90_s", "fails": [...]}] (คะแนนเป็น 0-1)"""
    results = []
    for m in models:
        out(f"\n▶ {m}")
        try:
            call(m, "สวัสดี")                                   # โหลดเข้าการ์ดจอก่อน (ไม่นับเวลา)
        except Exception as e:  # noqa: BLE001
            out(f"  ✗ ใช้ไม่ได้: {e}")
            results.append({"model": m, "tool": 0.0, "args": 0.0, "avg_s": 0.0, "p90_s": 0.0,
                            "fails": [f"โหลดไม่ได้: {e}"]})
            continue
        n = tool_ok = arg_ok = 0
        times, fails = [], []
        for text, tools, args in cases:
            for _ in range(repeat):
                n += 1
                try:
                    calls, dt = call(m, text)
                except Exception as e:  # noqa: BLE001
                    calls, dt = [], 0.0
                    fails.append(f"{text} → error {str(e)[:60]}")
                times.append(dt)
                t_ok, a_ok = score_case(calls, tools, args)
                tool_ok += t_ok
                arg_ok += t_ok and a_ok
                mark = "✓" if t_ok and a_ok else ("½" if t_ok else "✗")
                got = ", ".join(f"{c}({json.dumps(i, ensure_ascii=False)[:60]})" for c, i in calls) or "(ไม่เรียกเครื่องมือ)"
                out(f"  {mark} {dt:5.1f}s  {text}  →  {got}")
                if not (t_ok and a_ok):
                    fails.append(f"{text} → {got}")
        times.sort()
        results.append({
            "model": m, "tool": tool_ok / n if n else 0.0, "args": arg_ok / n if n else 0.0,
            "avg_s": sum(times) / len(times) if times else 0.0,
            "p90_s": times[min(len(times) - 1, int(len(times) * 0.9))] if times else 0.0,
            "fails": fails,
        })
    return results


def best(results):
    """ตัวที่ชนะ: อาร์กิวเมนต์ถูกมากสุด → เลือกเครื่องมือถูกมากสุด → เร็วกว่า"""
    ok = [r for r in results if r["tool"] > 0]
    return max(ok, key=lambda r: (round(r["args"], 2), round(r["tool"], 2), -r["avg_s"])) if ok else None


def table(results):
    lines = [f"{'โมเดล':<28}{'เลือกเครื่องมือถูก':>18}{'ถูกครบทั้งคำสั่ง':>18}{'เฉลี่ย':>9}{'p90':>8}",
             "-" * 81]
    for r in sorted(results, key=lambda r: (-r["args"], -r["tool"], r["avg_s"])):
        lines.append(f"{r['model']:<28}{r['tool'] * 100:>17.0f}%{r['args'] * 100:>17.0f}%"
                     f"{r['avg_s']:>8.1f}s{r['p90_s']:>7.1f}s")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="เทียบโมเดล Ollama ด้วยคำสั่งภาษาไทย")
    ap.add_argument("--url", default=os.environ.get("OLLAMA_LOCAL", "http://127.0.0.1:11434"))
    ap.add_argument("--models", default="", help="คั่นด้วย , (ว่าง = ทุกตัวที่มีใน Ollama)")
    ap.add_argument("--repeat", type=int, default=1, help="ถามซ้ำกี่รอบต่อประโยค (โมเดลสุ่มคำตอบได้)")
    ap.add_argument("--json", default="", help="บันทึกผลเป็นไฟล์ JSON")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    _prepare(a.url, models[0] if models else "qwen3.5:9b")
    if not models:
        try:
            models = list_models(a.url)
        except Exception as e:  # noqa: BLE001
            print(f"✗ ต่อ Ollama ที่ {a.url} ไม่ได้: {e}")
            return 1
    if not models:
        print("✗ ยังไม่มีโมเดลใน Ollama — ollama pull qwen3.5:9b")
        return 1
    print(f"ทดสอบ {len(models)} โมเดล × {len(CASES)} ประโยค × {a.repeat} รอบ: {', '.join(models)}")
    res = run(models, repeat=a.repeat)
    print("\n" + table(res))
    w = best(res)
    if w:
        print(f"\n🏆 แนะนำ: {w['model']} — ถูกครบ {w['args'] * 100:.0f}% · เฉลี่ย {w['avg_s']:.1f} วินาที")
        print(f"   ใช้ตัวนี้: ใส่ OLLAMA_MODEL={w['model']} ใน .env ของมือถือ แล้วกด 🖥️ เชื่อมคอม ใหม่ "
              "(แอปจะคงตัวที่ตั้งไว้ถ้ามีบนคอม)")
        if w["fails"]:
            print("   ประโยคที่ยังพลาด:")
            for f in w["fails"][:8]:
                print("    · " + f)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(f"บันทึกผลที่ {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
