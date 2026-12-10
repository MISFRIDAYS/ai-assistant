"""Whisper บนคอม (การ์ดจอ) ให้แท็บเล็ตส่งเสียงมาถอดเป็นข้อความ — ฟรี ไม่จำกัด

รูปแบบเดียวกับ Groq/OpenAI:  POST /v1/audio/transcriptions  (file, language, prompt, response_format)
                              GET  /health
ตั้งค่าผ่านตัวแปรแวดล้อม:
    WHISPER_MODEL   รุ่นโมเดล (ค่าเริ่มต้น Thonburian Whisper = large-v3 ฝึกภาษาไทยเพิ่ม)
                    หรือ openai/whisper-large-v3 · openai/whisper-large-v3-turbo (เร็ว/กินการ์ดจอน้อยกว่า)
    WHISPER_PORT    พอร์ต (8765)
    WHISPER_DEVICE  cuda / cpu (ค่าเริ่มต้น: cuda ถ้ามี)

รันเอง:  python whisper_server.py
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

MODEL = os.environ.get("WHISPER_MODEL", "biodatlab/whisper-th-large-v3-combined").strip()
PORT = int(os.environ.get("WHISPER_PORT", "8765"))
SR = 16000

if sys.stdout is None:            # รันเบื้องหลังด้วย pythonw (ตอนเปิดคอม) → เขียนบันทึกลงไฟล์ข้างๆ สคริปต์
    sys.stdout = sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "whisper_server.log"),
                                   "a", encoding="utf-8", buffering=1)


def _ffmpeg():
    exe = os.environ.get("FFMPEG", "").strip()
    if exe:
        return exe
    try:
        import imageio_ffmpeg            # ติดตั้งมากับ pip ไม่ต้องลง ffmpeg แยก
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


FFMPEG = _ffmpeg()
_pipe = None
_info = {}
_lock = threading.Lock()          # การ์ดจอใบเดียว → ถอดทีละไฟล์ (เร็วกว่าแย่งกัน)


def load():
    """โหลดโมเดลครั้งเดียวตอนเริ่ม แล้ววอร์มด้วยเสียงเงียบ 1 วินาที (ประโยคแรกจะได้ไม่ช้า)"""
    global _pipe
    import torch
    from transformers import pipeline
    dev = os.environ.get("WHISPER_DEVICE") or ("cuda:0" if torch.cuda.is_available() else "cpu")
    dtype = torch.float16 if dev.startswith("cuda") else torch.float32
    t0 = time.time()
    try:                                              # transformers 5 ใช้ dtype · รุ่นเก่าใช้ torch_dtype
        _pipe = pipeline("automatic-speech-recognition", model=MODEL, dtype=dtype, device=dev)
    except TypeError:
        _pipe = pipeline("automatic-speech-recognition", model=MODEL, torch_dtype=dtype, device=dev)
    _info.update(model=MODEL, device=dev,
                 gpu=torch.cuda.get_device_name(0) if dev.startswith("cuda") else "",
                 load_sec=round(time.time() - t0, 1))
    _pipe({"raw": np.random.default_rng(0).normal(0, 0.05, SR).astype(np.float32), "sampling_rate": SR},
          generate_kwargs={"language": "th", "max_new_tokens": 8})          # วอร์มการ์ดจอ (สั้นๆ ไม่ให้หลอนยาว)
    if dev.startswith("cuda"):
        _info["vram_gb"] = round(torch.cuda.memory_allocated(0) / 1e9, 2)
    print(f"✅ พร้อมแล้ว: {_info}", flush=True)


def decode(path):
    """แปลงไฟล์เสียงอะไรก็ได้ (m4a/ogg/mp3/wav) → เสียงโมโน 16kHz float32 ด้วย ffmpeg"""
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}      # ไม่เด้งหน้าต่างดำบน Windows
    out = subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, check=True, **kw).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


SILENCE_RMS = float(os.environ.get("WHISPER_SILENCE_RMS", "0.003"))   # ช่วงที่ดังที่สุดยังเบากว่านี้ = เงียบ
SPEECH_RATIO = float(os.environ.get("WHISPER_SPEECH_RATIO", "2.5"))  # เสียงพูดต้องดังกว่าเสียงพื้นหลังกี่เท่า
_FRAME = SR * 30 // 1000                                             # แบ่งทีละ 30ms


def is_silent(audio):
    """เงียบ/มีแต่เสียงพื้นหลัง → ไม่ต้องถอด (Whisper ชอบ "หลอน" เป็นคำวนๆ ตอนไม่มีคนพูด)
    ดูทีละช่วง 30ms: ช่วงที่ดังสุด (เปอร์เซ็นไทล์ 95) ต้องดังพอ และดังกว่าพื้นหลัง (เปอร์เซ็นไทล์ 20) ชัดเจน
    — เสียงพัดลม/แอร์ที่ดังสม่ำเสมอทั้งไฟล์จึงนับว่าเงียบ แต่เสียงพูดเบาๆ ใกล้ไมค์ยังผ่าน"""
    n = len(audio) // _FRAME
    if n < 3:
        return True
    rms = np.sqrt(np.mean(np.square(audio[:n * _FRAME].reshape(n, _FRAME)), axis=1))
    loud, floor = float(np.percentile(rms, 95)), float(np.percentile(rms, 20))
    if loud < SILENCE_RMS:
        return True
    return loud < 0.02 and loud < floor * SPEECH_RATIO      # ดังพอสมควรแล้ว (≥0.02) นับเป็นเสียงพูดเสมอ


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\uFFFD\u2190-\u21FF\u25A0-\u25FF]+")


def clean(text):
    """ตัดอีโมจิที่โมเดลไทยชอบหลอนต่อท้าย ("เฮ้! จาร์วิส! ❤️❤️❤️…")"""
    t = _EMOJI.sub(" ", text or "")
    t = re.sub(r"([!?.,…])(\s*\1)+", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def transcribe(audio, language="th", prompt=""):
    # จำกัดความยาวคำตอบตามความยาวเสียง: ภาษาไทยพูดเร็วสุด ~11 token/วินาที → เผื่อเป็น 20
    # (กัน Whisper "หลอน" วนคำเดิมจนเต็ม 440 token ตอนเสียงเบา/เสียงรบกวน — เคยกินเวลาเป็นสิบวินาที)
    kw = {"language": language, "task": "transcribe",
          "max_new_tokens": int(min(440, 16 + 12 * len(audio) / SR))}
    if prompt:
        try:
            kw["prompt_ids"] = _pipe.tokenizer.get_prompt_ids(prompt, return_tensors="pt").to(_pipe.device)
        except Exception:  # noqa: BLE001 — โมเดลบางรุ่นไม่รับคำใบ้ ไม่เป็นไร
            pass
    with _lock:
        r = _pipe({"raw": audio, "sampling_rate": SR}, return_timestamps=True, generate_kwargs=kw)
    text = clean(r.get("text"))
    if prompt and text.startswith(prompt):            # transformers บางรุ่นคืนคำใบ้ติดมาด้วย
        text = text[len(prompt):].strip()
    segs = []
    for c in r.get("chunks") or []:
        st, en = (c.get("timestamp") or (0.0, None))
        segs.append({"start": float(st or 0.0), "end": float(en if en is not None else len(audio) / SR),
                     "text": clean(c.get("text"))})
    if not segs and text:
        segs = [{"start": 0.0, "end": len(audio) / SR, "text": text}]
    return text, segs


def make_app():
    from fastapi import FastAPI, File, Form, UploadFile
    from fastapi.responses import JSONResponse

    app = FastAPI(title="Whisper สำหรับผู้ช่วย AI")

    @app.get("/health")
    def health():
        return {"ok": _pipe is not None, **_info}

    @app.post("/v1/audio/transcriptions")
    async def transcriptions(file: UploadFile = File(...), language: str = Form("th"), prompt: str = Form(""),
                             response_format: str = Form("json"), model: str = Form(""),
                             temperature: str = Form("0")):
        suffix = os.path.splitext(file.filename or "")[1] or ".wav"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(await file.read())
            path = f.name
        try:
            audio = decode(path)
        except subprocess.CalledProcessError as e:
            return JSONResponse({"error": {"message": "อ่านไฟล์เสียงไม่ได้: " + e.stderr.decode(errors="ignore")[:200]}},
                                status_code=400)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
        t0 = time.time()
        if is_silent(audio):
            text, segs = "", []
        else:
            text, segs = transcribe(audio, language or "th", prompt)
        dur = len(audio) / SR
        print(f"🎤 {dur:.1f}s → {time.time() - t0:.2f}s  {text[:60]!r}", flush=True)
        if response_format == "text":
            return text
        body = {"text": text, "language": language, "duration": round(dur, 2)}
        if response_format == "verbose_json":
            body["segments"] = segs
        return body

    return app


def main():
    import uvicorn
    print(f"⏳ กำลังโหลด {MODEL} ...", flush=True)
    load()
    uvicorn.run(make_app(), host="0.0.0.0", port=PORT, log_level="warning")


if __name__ == "__main__":
    sys.exit(main())
