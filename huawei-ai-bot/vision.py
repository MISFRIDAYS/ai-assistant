"""กล้องของผู้ช่วย: มองเห็น · หาใบหน้า · จำหน้าเจ้าของ (ทำในเครื่อง) · อธิบายสิ่งที่เห็น (ใช้ AI ที่ดูรูปได้)

- "จำหน้าฉัน"           → ถ่ายกล้องหน้า 3 รูป เก็บ "ลายหน้า" (LBP) ไว้ในเครื่อง
- "ใครอยู่หน้ากล้อง"     → เทียบลายหน้า (+ ให้ AI ช่วยยืนยันถ้ามี Gemini/Claude)
- "มองดูหน่อย" / "เห็นอะไรบ้าง" → ถ่ายแล้วให้ AI อธิบายเป็นภาษาไทย
รูปเก็บที่ data/camera (ลบเก่าเอง) · ลายหน้าเจ้าของ data/faces/owner.json
"""
import base64
import glob
import json
import os
import re
import time

import config

_DIR = lambda *p: os.path.join(config.DATA_DIR, *p)  # noqa: E731


def _b():
    import android_shim
    return android_shim.bridge()


def _cleanup():
    files = sorted(glob.glob(_DIR("camera", "*.jpg")), key=os.path.getmtime)
    for f in files[:-12]:
        try:
            os.remove(f)
        except OSError:
            pass


def capture(front=True):
    """ถ่ายรูป → (path, faces[], error)"""
    if not config.ANDROID_APP:
        return None, [], "กล้องใช้ได้ในแอป APK เท่านั้น"
    os.makedirs(_DIR("camera"), exist_ok=True)
    _cleanup()
    path = _DIR("camera", f"shot_{int(time.time() * 1000)}.jpg")
    err = str(_b().camCapture(bool(front), path))
    if err:
        return None, [], err
    face_path = path[:-4] + "_face.jpg"
    try:
        faces = json.loads(str(_b().camFaces(path, face_path)))
    except ValueError:
        faces = []
    return path, faces, ""


def _vec(face_path):
    try:
        return json.loads(str(_b().faceVector(face_path)))
    except ValueError:
        return []


def chi2(a, b):
    return sum((x - y) ** 2 / (x + y) for x, y in zip(a, b) if x + y > 0)


def _owner():
    try:
        with open(_DIR("faces", "owner.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ================================================================ AI ที่ดูรูปได้

_gv = {"model": None, "checked": 0.0}
GROQ_VISION_DEFAULT = "meta-llama/llama-4-scout-17b-16e-instruct"


def _groq_vision_model():
    """รุ่นของ Groq ที่ดูรูปได้ (ตรวจจากรายชื่อจริง จำไว้ 6 ชม.)"""
    if os.environ.get("GROQ_VISION_MODEL"):
        return os.environ["GROQ_VISION_MODEL"]
    # หาเจอ → จำ 6 ชม. · หาไม่เจอ/เน็ตสะดุด → ลองใหม่ใน 10 นาที (ไม่ข้าม Groq ทั้งวันเพราะพลาดครั้งเดียว)
    if time.time() - _gv["checked"] < (6 * 3600 if _gv["model"] else 600):
        return _gv["model"]
    _gv["checked"] = time.time()
    try:
        import groq_client
        ms = groq_client.list_models()
        pick = [m for m in ms if re.search(r"llama-4-scout|llama-4-maverick|vision|scout|maverick", m, re.I)]
        pick.sort(key=lambda m: (0 if "scout" in m else 1, m))
        _gv["model"] = pick[0] if pick else None
    except Exception:  # noqa: BLE001
        _gv["model"] = GROQ_VISION_DEFAULT                # อ่านรายชื่อรุ่นไม่ได้ → ลองรุ่นที่รู้จักไปก่อน
    return _gv["model"]


def _groq_vision(prompt, imgs):
    import groq_client
    content = [{"type": "text", "text": prompt + "\n(ตอบเป็นภาษาไทย)"}] + \
              [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{d}"}} for d in imgs[:5]]
    r = groq_client._session().post(groq_client.URL, timeout=25,
                                    headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
                                    json={"model": _groq_vision_model(), "max_tokens": 800, "temperature": 0.3,
                                          "messages": [{"role": "user", "content": content}]})
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code} {r.text[:100]}")
    data = json.loads(r.content.decode("utf-8", "replace"))
    return (data.get("choices") or [{}])[0].get("message", {}).get("content", "")


def _small(path, max_dim=896):
    """ย่อรูปใหญ่ให้เหลือด้านยาว ~1024px (ทำในเครื่องด้วย Android) — ย่อไม่ได้ใช้รูปเดิม"""
    try:
        if os.path.getsize(path) < 180_000 or not config.ANDROID_APP:
            return path
        out = os.path.join(config.DATA_DIR, "vis_" + os.path.basename(path).rsplit(".", 1)[0] + ".jpg")
        return out if _b().shrinkImage(path, out, max_dim) else path
    except Exception:  # noqa: BLE001
        return path


def _cloud_vision(prompt, imgs, t0, errs):
    if not (config.CLOUD_API_KEY and config.CLOUD_VISION):
        return None
    try:
        import cloud_client
        out = cloud_client.vision(prompt, imgs)
        if out:
            print(f"[vision] Cloud {time.time() - t0:.1f}s", flush=True)
            return out
    except Exception as e:  # noqa: BLE001
        errs.append(f"Cloud: {str(e)[:80]}")
    return None


def ask_images(prompt, paths, quality=False):
    """ส่งรูปให้ AI ดู คืนข้อความ หรือ None ถ้าไม่มี AI ที่ดูรูปได้
    quality=False (ดูเร็ว): Groq → Cloud → Gemini → Claude → Ollama
    quality=True (ดูละเอียด เช่น ไฟล์ที่ผู้ใช้ส่ง/เรียนรู้ไอคอน): Cloud (Qwen3.5/Kimi K3) ก่อน"""
    imgs = []
    for p in paths:
        p = _small(p)                                  # ย่อรูปก่อนส่ง (รูปจากกล้อง 5-10MB → ~150KB) เร็วขึ้นมาก
        with open(p, "rb") as f:
            imgs.append(base64.b64encode(f.read()).decode())
    errs = []
    t0 = time.time()
    if quality:
        out = _cloud_vision(prompt, imgs, t0, errs)
        if out:
            return out
    if config.GROQ_API_KEY and _groq_vision_model():
        try:                                           # เร็วที่สุด (~1-2 วิ)
            out = _groq_vision(prompt, imgs)
            if out:
                print(f"[vision] Groq {time.time() - t0:.1f}s", flush=True)
                return out
        except Exception as e:  # noqa: BLE001
            errs.append(f"Groq: {str(e)[:80]}")
    if not quality:
        out = _cloud_vision(prompt, imgs, t0, errs)
        if out:
            return out
    if config.GEMINI_API_KEY:
        try:
            import requests
            parts = [{"inline_data": {"mime_type": "image/jpeg", "data": d}} for d in imgs] + [{"text": prompt}]
            model = os.environ.get("GEMINI_VISION_MODEL", "gemini-flash-lite-latest")
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=30,
                              json={"contents": [{"role": "user", "parts": parts}],
                                    "generationConfig": {"thinkingConfig": {"thinkingBudget": 0}, "maxOutputTokens": 800}})
            if r.status_code != 200:                    # ไม่ลองซ้ำหลายรอบ (ช้า) → ข้ามไปตัวถัดไปเลย
                raise RuntimeError(f"{r.status_code} {r.text[:120]}")
            data = json.loads(r.content.decode("utf-8", "replace"))
            cand = (data.get("candidates") or [{}])[0]
            out = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
            if out:
                print(f"[vision] Gemini {time.time() - t0:.1f}s", flush=True)
                return out
        except Exception as e:  # noqa: BLE001
            errs.append(f"Gemini: {str(e)[:100]}")
    try:
        import extras
        _claude_ok = not (extras.over_budget() and config.OLLAMA_URL)   # เกินงบ + มีตัวฟรี → ข้าม Claude
    except Exception:  # noqa: BLE001
        _claude_ok = True
    if config.ANTHROPIC_API_KEY and _claude_ok:
        try:
            import claude_client
            content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": d}} for d in imgs]
            content.append({"type": "text", "text": prompt})
            r = claude_client.create_message(config.ANTHROPIC_API_KEY, config.CLAUDE_MODEL, "ตอบเป็นภาษาไทย กระชับ",
                                             [{"role": "user", "content": content}], None, 700)
            try:
                import extras
                extras.record_usage("Claude", r.get("usage", {}))
            except Exception:  # noqa: BLE001
                pass
            return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
        except Exception as e:  # noqa: BLE001
            errs.append(f"Claude: {e}")
    model = os.environ.get("OLLAMA_VISION_MODEL", "").strip()
    if not model and re.match(r"(qwen3\.5|qwen3-vl|qwen2\.5vl|gemma3|gemma4|llava|mistral-small3|llama3\.2-vision)",
                              config.OLLAMA_MODEL or ""):
        model = config.OLLAMA_MODEL                      # โมเดลหลักดูรูปได้อยู่แล้ว
    if config.OLLAMA_URL and model:
        try:
            import requests
            import ollama_client
            r = requests.post(config.OLLAMA_URL.split(",")[0].strip().rstrip("/") + "/api/chat", timeout=(5, 120),
                              headers=ollama_client.auth_headers(), json={
                "model": model, "stream": False,
                "messages": [{"role": "user", "content": prompt, "images": imgs}]})
            return r.json().get("message", {}).get("content", "")
        except Exception as e:  # noqa: BLE001
            down = re.search(r"ConnectionError|ConnectTimeout|Max retries|NewConnection|refused|timed out", f"{type(e).__name__} {e}")
            errs.append("Ollama: คอมที่บ้านต่อไม่ได้" if down else f"Ollama: {e}")
    if errs:
        raise RuntimeError("; ".join(errs)[:300])
    return None


# ================================================================ คำสั่ง

def enroll_owner(ctx=None, arg=""):
    import user_profile
    name = (arg or user_profile.load().get("nickname") or user_profile.load().get("first_name") or "เจ้าของ").strip()
    vecs, kept = [], []
    for i in range(4):
        path, faces, err = capture(front=True)
        if err:
            return f"📷 {err}"
        if faces:
            v = _vec(path[:-4] + "_face.jpg")
            if v:
                vecs.append(v)
                kept.append(path[:-4] + "_face.jpg")
        if len(vecs) >= 3:
            break
        time.sleep(0.8)
    if len(vecs) < 2:
        return "📷 ไม่เห็นหน้าชัดพอ — หันหน้าตรงกล้องหน้า ในที่สว่าง แล้วลองใหม่"
    d = [chi2(a, b) for i, a in enumerate(vecs) for b in vecs[i + 1:]]
    thr = max(d) * 1.6 + 0.15                         # เผื่อแสง/มุมต่างจากตอนสอน
    os.makedirs(_DIR("faces"), exist_ok=True)
    for i, p in enumerate(kept[:3]):
        os.replace(p, _DIR("faces", f"owner_{i}.jpg"))
    with open(_DIR("faces", "owner.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "vecs": vecs, "threshold": round(thr, 3), "t": time.strftime("%Y-%m-%d")}, f)
    return f"😊 จำหน้า{name}แล้ว ({len(vecs)} รูป เก็บในเครื่อง) — ลองถาม \"ใครอยู่หน้ากล้อง\""


def who_is_there(ctx=None, arg=""):
    path, faces, err = capture(front=True)
    if err:
        return f"📷 {err}"
    if not faces:
        return "👀 ไม่เห็นใครอยู่หน้ากล้องเลย"
    owner = _owner()
    n = len(faces)
    if not owner:
        return f"👀 เห็นคน {n} คน — ยังไม่รู้จักใครเลย สั่ง \"จำหน้าฉัน\" ก่อนนะ"
    v = _vec(path[:-4] + "_face.jpg")
    dist = min((chi2(v, o) for o in owner["vecs"]), default=99) if v else 99
    local = dist <= owner["threshold"]
    verdict = None
    refs = sorted(glob.glob(_DIR("faces", "owner_*.jpg")))[:1]
    if refs and os.path.exists(path[:-4] + "_face.jpg"):
        try:
            ans = ask_images("รูปแรกคือเจ้าของเครื่อง รูปที่สองคือคนที่อยู่หน้ากล้องตอนนี้ เป็นคนเดียวกันไหม "
                             "ตอบขึ้นต้นด้วย ใช่ หรือ ไม่ใช่ แล้วตามด้วยเหตุผลสั้นๆ 1 ประโยค",
                             [refs[0], path[:-4] + "_face.jpg"])
            if ans:
                verdict = ans.strip().startswith("ใช่")
        except Exception:  # noqa: BLE001
            pass
    me = verdict if verdict is not None else local
    print(f"[face] dist={dist:.3f} thr={owner['threshold']} local={local} ai={verdict}", flush=True)
    others = f" และคนอื่นอีก {n - 1} คน" if n > 1 else ""
    if me:
        hour = int(time.strftime("%H"))
        hi = "สวัสดีตอนเช้า" if hour < 12 else ("สวัสดีตอนบ่าย" if hour < 18 else "สวัสดีตอนค่ำ")
        return f"😊 {hi}ครับคุณ{owner['name']}{others}"
    return f"🤔 เห็นคนที่ไม่รู้จัก{others} (ไม่ใช่คุณ{owner['name']})"


def look(ctx=None, arg="back"):
    front = str(arg).strip().lower() in ("front", "หน้า", "selfie")
    path, faces, err = capture(front=front)
    if err:
        return f"📷 {err}"
    try:
        ans = ask_images("อธิบายสิ่งที่เห็นในภาพนี้เป็นภาษาไทย กระชับ 2-4 ประโยค บอกสิ่งสำคัญ/ข้อความที่อ่านได้ "
                         "ถ้ามีคนให้บอกจำนวนและท่าทางโดยไม่ระบุตัวตน", [path])
    except Exception as e:  # noqa: BLE001
        return f"📷 ถ่ายแล้ว แต่ให้ AI ดูไม่ได้ ({str(e)[:120]})"
    if ans is None:
        return (f"📷 ถ่ายแล้ว เห็นใบหน้า {len(faces)} หน้า — ถ้าอยากให้อธิบายภาพได้ ต้องเปิดใช้ Gemini หรือ Claude "
                "(หรือใส่ OLLAMA_VISION_MODEL เช่น llava)")
    return "👀 " + ans.strip()


def look_ask(question, front=True, ctx=None):
    """ตอบคำถามจากสิ่งที่กล้องเห็น เช่น "ถืออะไรอยู่" "ฉันกำลังทำอะไร" """
    path, faces, err = capture(front=front)
    if err:
        return f"📷 {err}"
    try:
        ans = ask_images(f"ผู้ใช้ถาม: \"{question}\" (ภาพจากกล้อง{'หน้า ผู้ใช้อยู่หน้ากล้อง' if front else 'หลัง'})\n"
                         "ตอบคำถามจากสิ่งที่เห็นในภาพเป็นภาษาไทย สั้นๆ 1-3 ประโยค เป็นกันเอง ลงท้าย ครับ "
                         "ถ้ามองไม่ชัด/ไม่เห็นสิ่งที่ถาม บอกตรงๆ และแนะนำให้ยกขึ้นใกล้กล้อง", [path])
    except Exception as e:  # noqa: BLE001
        return f"📷 ถ่ายแล้ว แต่ให้ AI ดูไม่ได้ ({str(e)[:120]})"
    if ans is None:
        return "📷 ต้องเปิด Gemini หรือ Claude (หรือ Ollama รุ่นดูรูปได้) ก่อน ถึงจะดูได้ว่าถืออะไร"
    import polite
    return "👀 " + polite.fix(ans.strip())


# ================================================================ "จาร์วิส ดูนี่หน่อย" — หน้ากล้องสด (VisionActivity)
# เปิดหน้ากล้อง → ดูว่าสิ่งนั้นคืออะไร → ถามว่าจะให้ช่วยอะไร → ระหว่างเปิดอยู่ ถามต่อได้เลย ("แปลป้ายนี้" "ราคาเท่าไหร่")
# ทุกคำถามใช้ภาพล่าสุดจากกล้องตอนนั้น

_live = {"on": False, "t": 0.0, "desc": "", "front": False}
LIVE_IDLE = 300                       # ไม่ได้ถามอะไรเกิน 5 นาที = จบโหมดดู

LOOK_PROMPT = ("นี่คือภาพจากกล้องที่ผู้ใช้ยกให้ผู้ช่วยดู ตอบเป็นภาษาไทยสั้นๆ แบบพูดคุย: "
               "1) บอกว่าสิ่งนี้คืออะไร (ถ้ามีข้อความ/ยี่ห้อ/รุ่น/ชื่อ อ่านให้ด้วย) ไม่เกิน 2 ประโยค "
               "2) เสนอสิ่งที่ช่วยได้ 1-2 อย่างที่เข้ากับสิ่งนี้ (เช่น แปลข้อความ หาราคา บอกวิธีใช้ สรุปเอกสาร "
               "บอกแคลอรี่ แนะนำวิธีแก้) 3) ปิดท้ายด้วย \"มีอะไรให้ผมช่วยไหมครับ\" "
               "ถ้าภาพมืด/เบลอ/มองไม่ออก ให้บอกตรงๆ และแนะนำให้ถือนิ่งๆ ใกล้กล้องขึ้น · ไม่ระบุตัวตนคนในภาพ")


def _no_ai_msg(err=""):
    """ดูรูปไม่ได้ → บอกสาเหตุ + ทางแก้แบบคนอ่านเข้าใจ (ไม่โชว์ error ยาวๆ)"""
    if "คอมที่บ้านต่อไม่ได้" in err and not re.search(r"Groq|Gemini|Claude|Cloud", err):
        return ("📷 เห็นภาพแล้ว แต่ตอนนี้ต่อคอมที่บ้านไม่ได้ (ตัวดูรูปอยู่บนคอม) — เปิดคอม/Ollama ไว้ "
                "หรือใส่คีย์ Gemini (ฟรี) ที่ ⚙️ ตั้งค่า → สมอง AI เพื่อให้ดูรูปได้ทุกที่ไม่ต้องพึ่งคอม")
    if err:
        return f"📷 เห็นภาพแล้ว แต่ให้ AI ดูไม่ได้ ({err[:140]}) — ใส่คีย์ Gemini (ฟรี) จะดูรูปได้เสถียรที่สุด"
    return "📷 เปิดกล้องแล้ว แต่ยังไม่มี AI ที่ดูรูปได้ — ใส่คีย์ Gemini (ฟรี) ที่ ⚙️ ตั้งค่า → สมอง AI"


def live():
    """ตอนนี้เปิดหน้ากล้องสดดูอยู่ไหม"""
    if not _live["on"]:
        return False
    if time.time() - _live["t"] > LIVE_IDLE:
        _live["on"] = False
        return False
    try:
        on = bool(_b().visionOn())
    except Exception:  # noqa: BLE001
        on = False
    if not on:
        _live["on"] = False
    return on


def live_closed():
    _live["on"] = False


def close_live():
    _live["on"] = False
    try:
        _b().visionClose()
    except Exception:  # noqa: BLE001
        pass
    return "ปิดกล้องแล้วครับ"


def _show(text):
    try:
        _b().visionShow(str(text))
    except Exception:  # noqa: BLE001
        pass


def live_frame(front=None):
    """ภาพล่าสุดจากหน้ากล้องสด (เปิดหน้ากล้องให้ถ้ายังไม่เปิด) → (path, error)"""
    front = _live["front"] if front is None else front
    os.makedirs(_DIR("camera"), exist_ok=True)
    _cleanup()
    path = _DIR("camera", f"live_{int(time.time() * 1000)}.jpg")
    b = _b()
    if not b.visionOn():
        b.visionOpen(bool(front))
    err = str(b.visionFrame(path) or "")
    return (None, err) if err else (path, "")


def _speak_then_listen(text):
    """สั่งจากปุ่ม/พิมพ์ (ไม่ได้สั่งด้วยเสียง) → พูดคำตอบ แล้วเปิดไมค์ฟังคำสั่งต่อเลย (ไม่ต้องเรียกชื่อ)"""
    import threading

    def go():
        try:
            import voice
            import voice_chat
            voice.say(voice.speakable(text))
            if not (config.paused() or config.mic_off()):
                voice_chat.push_to_talk()
        except Exception as e:  # noqa: BLE001
            print(f"[vision] speak: {e}", flush=True)
    threading.Thread(target=go, daemon=True).start()


def _by_voice(ctx):
    return type(ctx).__name__ == "VoiceCtx"


def look_live(ctx=None, front=False):
    """เปิดหน้ากล้อง → ดูว่าคืออะไร → เสนอความช่วยเหลือ"""
    if not config.ANDROID_APP:
        return look(ctx, "front" if front else "back")
    _live.update(on=True, t=time.time(), front=bool(front))
    path, err = live_frame(front)
    if err:
        return f"📷 {err}"
    try:
        ans = ask_images(LOOK_PROMPT, [path])
    except Exception as e:  # noqa: BLE001
        ans = None
        err = str(e)
    if not ans:
        msg = _no_ai_msg(err)
        _show(msg)
        return msg
    import polite
    ans = polite.fix(ans.strip())
    _live["desc"] = ans
    _show(ans)
    if ctx is not None and not _by_voice(ctx):
        _speak_then_listen(ans)
    return "👀 " + ans


def look_live_ui():
    """ปุ่ม "ดูอีกครั้ง" บนหน้ากล้อง"""
    r = look_live(None, _live["front"])
    if not r.startswith("📷"):
        _speak_then_listen(r)
    return r


def live_ask(question, ctx=None):
    """ถามต่อเกี่ยวกับสิ่งที่กล้องเห็นอยู่ตอนนี้"""
    _live["t"] = time.time()
    path, err = live_frame()
    if err:
        return f"📷 {err}"
    before = f"\n(ก่อนหน้านี้ผู้ช่วยบอกว่า: {_live['desc'][:300]})" if _live["desc"] else ""
    try:
        ans = ask_images(f"ผู้ใช้กำลังยกกล้องให้ผู้ช่วยดู แล้วพูดว่า: \"{question}\"{before}\n"
                         "ตอบ/ทำตามที่ขอจากสิ่งที่เห็นในภาพนี้ เป็นภาษาไทย กระชับ เป็นกันเอง ลงท้าย ครับ "
                         "(แปล = แปลข้อความในภาพ · ราคา = ประมาณราคาในไทยเป็นบาท บอกว่าเป็นค่าประมาณ · "
                         "วิธีใช้/วิธีทำ = บอกเป็นขั้นตอนสั้นๆ) ถ้าในภาพไม่เห็นสิ่งที่ถาม บอกตรงๆ", [path])
    except Exception as e:  # noqa: BLE001
        msg = _no_ai_msg(str(e))
        _show(msg)
        return msg
    if not ans:
        msg = _no_ai_msg()
        _show(msg)
        return msg
    import polite
    ans = polite.fix(ans.strip())
    _live["desc"] = ans
    _show(ans)
    if ctx is not None and not _by_voice(ctx):
        _speak_then_listen(ans)
    return "👀 " + ans


# เปิดหน้ากล้องให้ดู: "ดูนี่หน่อย" "ช่วยดูอันนี้" "นี่คืออะไร" (ตอนยกของให้ดู) "เปิดกล้องดู" "ส่องกล้องดูนี่"
_LIVE_OPEN = re.compile(r"^(?:จาร์วิส|ผู้ช่วย)?\s*(?:ช่วย)?\s*(?:"
                        r"(?:ดู|มอง|ส่อง)\s*(?:กล้อง)?\s*(?:นี่|นี้|อันนี้|สิ่งนี้|ของนี้|ตัวนี้|ตรงนี้|ป้ายนี้|อะไรนี่)|"
                        r"เปิดกล้อง\s*(?:ให้)?\s*(?:จาร์วิส|ผู้ช่วย|ผม|นาย)?\s*(?:ดู|มอง|ส่อง)|"
                        r"(?:ดู|มอง)\s*ผ่าน\s*กล้อง|"
                        r"(?:นี่|อันนี้|สิ่งนี้|ของนี้|ตัวนี้)\s*(?:คือ|เป็น)?\s*(?:อะไร|ตัวอะไร|ยี่ห้ออะไร))")
_LIVE_CLOSE = re.compile(r"^(?:ปิด\s*(?:หน้า)?\s*กล้อง|เลิกดู|พอแล้ว|ไม่ต้องดู(?:แล้ว)?|ออกจากกล้อง|หยุดดู)")
_LIVE_AGAIN = re.compile(r"^(?:ดู|มอง)\s*(?:อีกที|อีกครั้ง|ใหม่)|^(?:แล้ว)?\s*(?:อันนี้|นี่)\s*(?:ล่ะ|หละ)|^สลับกล้อง")
# ระหว่างเปิดกล้อง: คำสั่งที่ไม่เกี่ยวกับสิ่งที่เห็น (เปิดแอป/ตั้งค่าเครื่อง/โทร) → ส่งต่อให้ระบบปกติ
_NOT_ABOUT_VIEW = re.compile(r"^(?:ช่วย)?\s*(?:เปิด|ปิด)\s*(?!กล้อง)|^(?:โทร|ตั้ง|ปลุก|เตือน|เพิ่มเสียง|ลดเสียง|"
                             r"เล่นเพลง|ข่าว|อากาศ|กี่โมง|แบต)")


_HOLD = re.compile(r"(ถือ|จับ|ชู|หยิบ)\s*(อะไร|อันไหน)|ในมือ.*(อะไร)|"
                   r"(ฉัน|ผม|เรา)\s*(กำลัง)?\s*ทำอะไรอยู่|ใส่เสื้อ(สี)?อะไร|หน้าตา.*เป็นยังไง|"
                   r"(ช่วย)?(ดู|มอง|สแกน).*(กล้อง)")


_ENROLL = re.compile(r"^(?:ช่วย)?\s*(?:จำ|สอนจำ|บันทึก)\s*หน้า\s*(?:ฉัน|ผม|เรา|ของฉัน|ของผม)?\s*(?:ด้วย|หน่อย|ที)?\s*(?:ชื่อ\s*(?P<n>\S+))?\s*$")
_WHO = re.compile(r"(ใคร(?:อยู่)?(?:หน้า)?กล้อง|ใครอยู่ตรงนี้|จำ(?:ฉัน|ผม)ได้ไหม|รู้ไหม(?:ว่า)?(?:ฉัน|ผม)?(?:คือ|เป็น)?ใคร|เห็นหน้า(?:ฉัน|ผม)ไหม)")
_LOOK = re.compile(r"^(?:ช่วย)?\s*(?:มอง(?:ดู)?|ดู(?:ซิ|สิ)?|ส่อง)\s*(?:ด้วยกล้อง|กล้อง)?\s*(?:หน่อย|ที|ให้หน่อย)?\s*(?:ว่า)?\s*(?:เห็นอะไร(?:บ้าง)?)?\s*$|"
                   r"^(?:เห็นอะไร(?:บ้าง)?|ตรงหน้ามีอะไร|ถ่ายรูปแล้วบอกว่าเห็นอะไร)")


def handle_text(text, ctx=None):
    t = " ".join(re.sub(r"\[[^\]]*\]", " ", text or "").split()).strip(" ?")
    t = re.sub(r"\s*(ให้หน่อย|หน่อย|ครับ|ค่ะ|คะ|นะ|จ้า)+$", "", t).strip(" ?") or t
    if not t:
        return None
    face_off = os.environ.get("FACE_ENABLED", "1").strip().lower() in ("0", "false", "off", "no")
    # หน้ากล้องสด: สั่งที่แท็บเล็ตเท่านั้น (เสียง/แอป) — สั่งจาก Telegram หรือแนบรูปมา ("นี่คืออะไร") ไม่ต้องเปิดกล้อง
    here = type(ctx).__name__ in ("VoiceCtx", "AppCtx") or ctx is None
    if config.ANDROID_APP and not face_off and here and "[ผู้ใช้ส่ง" not in (text or ""):
        if live():
            if _LIVE_CLOSE.match(t):
                return close_live()
            if _LIVE_AGAIN.match(t):
                return look_live(ctx, (not _live["front"]) if t.startswith("สลับ") else _live["front"])
            if _LIVE_OPEN.match(t):
                return look_live(ctx, _live["front"])
            if len(t) <= 160 and not _NOT_ABOUT_VIEW.search(t):
                return live_ask(t, ctx)
        elif len(t) <= 60 and (_LIVE_OPEN.match(t) or _LOOK.match(t)):
            return look_live(ctx, front="กล้องหน้า" in t or bool(re.search(r"ดูหน้า(?:ฉัน|ผม)", t)))
    if len(t) > 60:
        return None
    if face_off:
        if _ENROLL.match(t) or _WHO.search(t) or _LOOK.match(t) or _LIVE_OPEN.match(t):
            return "📷 ระบบกล้องปิดอยู่ — เปิดได้ที่ ⚙️ ตั้งค่า → กล้อง/จำหน้า"
        return None
    m = _ENROLL.match(t)
    if m:
        return enroll_owner(ctx, m.group("n") or "")
    if _WHO.search(t):
        return who_is_there(ctx)
    if _LOOK.match(t):
        return look(ctx, "front" if "หน้า" in t else "back")
    if _HOLD.search(t):
        return look_ask(t, front="กล้องหลัง" not in t, ctx=ctx)
    return None
