"""สแกนทั้งเครื่อง — ให้ผู้ช่วย "รู้จักเครื่องนี้" ก่อนถูกสั่ง จึงตอบสนองได้ทันทีและแม่นขึ้น

ทำ 3 อย่างต่อกันในเบื้องหลัง (ใช้ระบบที่มีอยู่แล้ว):
  1) รายชื่อแอปทั้งหมด + ชื่อที่แสดงจริง (app_index)  → "เปิด X" เจอแอปถูกตัวทันที
  2) รายชื่อคนจากหน้ารวมแชททุกแอป (contact_scan)    → "ส่งหา Y" รู้ว่า Y อยู่แอปไหน ไม่ต้องถาม
  3) แผนที่ปุ่ม/แท็บของแต่ละแอป (app_learn.explore) → งานในแอป ("เข้าแชท" "กดไลก์") รู้ว่าปุ่มอยู่ตรงไหน

ปลอดภัย: แค่เปิดดูและอ่าน — ไม่พิมพ์ ไม่ส่ง ไม่กดปุ่มเสี่ยง ข้ามแอปธนาคาร/การเงิน/ตั้งค่าระบบ
สั่ง: "สแกนทั้งเครื่อง" · "สแกนเครื่อง" · "ทำความรู้จักเครื่อง" · "หยุดสแกน" · "สแกนเครื่องไปถึงไหน"
"""
import json
import os
import re
import threading
import time

import config

_PATH = os.path.join(config.DATA_DIR, "device_scan.json")
_state = {"running": False, "stop": False, "step": "", "started": 0.0}
APP_LIMIT = 25                       # ศึกษาแอปได้สูงสุดกี่แอปต่อรอบ (~15-20 วิ/แอป)
RESCAN_DAYS = 7


def _p():
    import voice_profile
    return voice_profile.pol()


def last():
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    try:
        os.makedirs(os.path.dirname(_PATH), exist_ok=True)
        with open(_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def due():
    """ควรสแกนใหม่ไหม (ยังไม่เคย / เกิน 7 วันแล้ว)"""
    return time.time() - float(last().get("t") or 0) > RESCAN_DAYS * 86400


def _say(ctx, msg):
    _state["step"] = msg
    print(time.strftime("[%H:%M:%S]"), "🔭", msg, flush=True)
    if ctx is not None and hasattr(ctx, "status"):
        try:
            ctx.status(msg)
        except Exception:  # noqa: BLE001
            pass


def _to_learn(apps, force=False):
    """แอปที่จะเปิดศึกษา: แอปแชทก่อน แล้วแอปอื่น · ข้ามแอปการเงิน/ระบบ · ข้ามที่ศึกษาไว้แล้ว (ถ้าไม่บังคับ)"""
    import app_learn
    import chat_apps
    import skills
    out = []
    for a in apps or []:
        pkg, label = a.get("pkg") or "", a.get("label") or ""
        if not pkg or app_learn._SKIP.search(f"{label} {pkg}"):
            continue
        key = (label or pkg.split(".")[-1]).lower()
        if not force and skills.get_pref(f"appmap:{key}"):
            continue
        out.append((0 if pkg in chat_apps.PKG_APP else 1, label.lower(), pkg, label or pkg.split(".")[-1]))
    out.sort()
    return [(pkg, label) for _, _, pkg, label in out[:APP_LIMIT]]


def run(ctx=None, force=False):
    """สแกนทั้งเครื่อง (ใช้เวลาหลายนาที — เรียกจากเธรดเบื้องหลัง) คืนสรุปผล"""
    import app_index
    import app_learn
    import contact_scan
    import screen_tools
    if _state["running"]:
        return f"กำลังสแกนเครื่องอยู่แล้ว ({_state['step']}){_p()}"
    if not config.MOCK_PHONE and not screen_tools.adb_serial():
        return screen_tools.NOT_CONNECTED
    _state.update(running=True, stop=False, started=time.time(), step="เริ่ม")
    report = {"t": time.time()}
    try:
        _say(ctx, "🔭 สแกนเครื่อง 1/3: อ่านรายชื่อแอปทั้งหมด")
        apps = app_index.build(force=True) or []
        report["apps"] = len(apps)
        if not _state["stop"]:
            _say(ctx, "🔭 สแกนเครื่อง 2/3: อ่านรายชื่อคนจากแอปแชท")
            report["contacts"] = contact_scan.scan(ctx)
        learned, failed = [], []
        todo = [] if _state["stop"] else _to_learn(apps, force)
        for i, (pkg, label) in enumerate(todo):
            if _state["stop"]:
                break
            _say(ctx, f"🔭 สแกนเครื่อง 3/3: ศึกษาแอป {i + 1}/{len(todo)} — {label}")
            try:
                r = app_learn.explore(pkg, ctx, max_tabs=5, key=label.lower(), label=label)
                (learned if str(r).startswith("📚") else failed).append(label)
            except Exception as e:  # noqa: BLE001
                failed.append(label)
                print(f"[device_scan] {label}: {e}", flush=True)
            try:
                screen_tools.adb_shell(["input", "keyevent", "3"])
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.6)
        report.update(learned=learned, failed=failed, stopped=_state["stop"])
        _save(report)
    finally:
        _state.update(running=False, step="")
    mins = max(1, int((time.time() - _state["started"]) // 60))
    msg = (f"{'⏹️ หยุดสแกนแล้ว' if report.get('stopped') else '✅ สแกนเครื่องเสร็จแล้ว'} ({mins} นาที){_p()}\n"
           f"• แอปในเครื่อง {report.get('apps', 0)} แอป\n"
           f"• {str(report.get('contacts') or '').split(' — ')[0].lstrip('👥 ')}\n"
           f"• ศึกษาปุ่ม/เมนูเพิ่ม {len(learned)} แอป" + (f" (เปิดไม่ได้ {len(failed)})" if failed else ""))
    return msg + "\nต่อไปสั่งเปิดแอป ส่งหาใคร หรือทำงานในแอปเหล่านี้ จะทำได้เร็วและแม่นขึ้น"


def start(ctx=None, force=False, ask=True):
    """เริ่มสแกนเบื้องหลัง (ถามก่อน เพราะจะเปิดแอปทีละแอปบนจอสักพัก)"""
    if _state["running"]:
        return f"กำลังสแกนเครื่องอยู่ ({_state['step']}) — สั่ง \"หยุดสแกน\" ได้{_p()}"
    import app_index
    n = len(_to_learn(app_index.load() or [], force))
    mins = max(2, (n * 18 + 90) // 60)
    if ask and ctx is not None and hasattr(ctx, "confirm") and not ctx.confirm(
            f"🔭 จะสแกนทั้งเครื่อง: อ่านรายชื่อแอป · อ่านรายชื่อคนในแอปแชท · เปิดดูเมนูของแอปทีละแอป "
            f"(ไม่พิมพ์/ไม่ส่ง/ไม่กดปุ่มเสี่ยง ข้ามแอปธนาคาร) ประมาณ {mins} นาที — ระหว่างนี้อย่าเพิ่งใช้เครื่อง เริ่มเลยไหม?"):
        return f"ยกเลิกการสแกนเครื่องแล้ว{_p()}"

    def go():
        msg = run(ctx, force)
        for fn in ("notify", "done"):
            if ctx is not None and hasattr(ctx, fn):
                try:
                    getattr(ctx, fn)(msg)
                    break
                except Exception:  # noqa: BLE001
                    pass
        try:
            import voice
            voice.say(voice.speakable(msg.split("\n")[0]), wait=False)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=go, daemon=True, name="device_scan").start()
    return f"🔭 เริ่มสแกนทั้งเครื่องแล้ว (~{mins} นาที) เสร็จแล้วจะบอก{_p()} — สั่ง \"หยุดสแกน\" ได้ตลอด"


def status():
    if _state["running"]:
        return f"🔭 กำลังสแกน: {_state['step']} (เริ่ม {int((time.time() - _state['started']) // 60)} นาทีที่แล้ว)"
    d = last()
    if not d:
        return f"ยังไม่เคยสแกนทั้งเครื่อง{_p()} — สั่ง \"สแกนทั้งเครื่อง\" ได้เลย"
    when = time.strftime("%d/%m %H:%M", time.localtime(d.get("t") or 0))
    return (f"🔭 สแกนล่าสุด {when}: แอป {d.get('apps', 0)} แอป · ศึกษาปุ่มแล้ว {len(d.get('learned') or [])} แอป"
            + (" — ควรสแกนใหม่แล้ว" if due() else ""))


_START = re.compile(r"^(?:ช่วย)?\s*(?:สแกน|สำรวจ|เรียนรู้|ทำความรู้จัก)\s*(?:ข้อมูล)?\s*(?:ทั้ง|ทุกอย่างใน)?\s*เครื่อง"
                    r"(?:\s*(?:ทั้งหมด|ใหม่|อีกรอบ|อีกครั้ง|นี้))*$")
_STOP = re.compile(r"^(?:หยุด|ยกเลิก|เลิก)\s*(?:การ)?\s*สแกน")
_STATUS = re.compile(r"^สแกน\s*(?:เครื่อง)?\s*(?:ไปถึงไหน|ถึงไหนแล้ว|เสร็จยัง|เสร็จหรือยัง)|^สถานะ\s*(?:การ)?\s*สแกน")


def handle_text(text, ctx=None):
    t = " ".join(re.sub(r"\[[^\]]*\]", " ", text or "").split()).strip(" ?!.")
    t = re.sub(r"\s*(ให้หน่อย|หน่อย|ที|ครับ|ค่ะ|คะ|นะ|จ้า|เลย)+$", "", t).strip()
    if not t or len(t) > 60:
        return None
    if _STOP.match(t):
        if not _state["running"]:
            return f"ตอนนี้ไม่ได้สแกนอะไรอยู่{_p()}"
        _state["stop"] = True
        return f"⏹️ กำลังหยุดสแกน (จบแอปที่เปิดอยู่ก่อน){_p()}"
    if _STATUS.match(t):
        return status()
    if _START.match(t):
        return start(ctx, force=bool(re.search(r"ใหม่|อีกรอบ|อีกครั้ง", t)))
    return None
