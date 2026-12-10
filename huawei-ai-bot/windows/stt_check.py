"""เทียบตัวถอดเสียงไทยด้วยเสียงของคุณเอง: Thonburian vs Typhoon (ความแม่น CER + ความเร็ว)

1) ดูประโยคตัวอย่าง:     "%LOCALAPPDATA%\\WhisperServer\\venv\\Scripts\\python.exe" windows\\stt_check.py --sentences
2) อัดเสียงตามประโยค (มือถือ/Voice Recorder) ใส่โฟลเดอร์เดียวกัน ตั้งชื่อ 01.m4a 02.m4a …
   แล้วสร้าง 01.txt 02.txt … เป็นข้อความที่พูดจริง (หรือใช้ --sentences --write โฟลเดอร์ ให้สร้าง .txt ให้)
3) รันด้วย Python ของ Whisper (มี PyTorch + transformers อยู่แล้ว):
   %LOCALAPPDATA%\\WhisperServer\\venv\\Scripts\\python.exe windows\\stt_check.py โฟลเดอร์เสียง

ปิด Whisper ก่อน (หยุดWhisper.bat) เพื่อให้การ์ดจอว่าง — เสร็จแล้วเปิดใหม่ด้วยโมเดลที่ชนะ
"""
import argparse
import glob
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

MODELS = [
    "biodatlab/whisper-th-large-v3-combined",     # Thonburian (ค่าเริ่มต้น)
    "typhoon-ai/typhoon-whisper-turbo",
    "typhoon-ai/typhoon-whisper-large-v3",
]
AUDIO_EXT = (".wav", ".m4a", ".mp3", ".ogg", ".opus", ".flac", ".aac", ".webm")

SENTENCES = [
    "จาร์วิส เปิด chrome บนคอมให้หน่อย",
    "ส่งข้อความหาแม่ในไลน์ว่ากินข้าวยัง",
    "ตั้งปลุกหกโมงครึ่งพรุ่งนี้",
    "พรุ่งนี้ที่กรุงเทพฝนจะตกไหม",
    "เปิดเพลงลูกทุ่งใน YouTube",
    "อีกยี่สิบนาทีเตือนให้ปิดเตาแก๊ส",
    "แบตมือถือเหลือกี่เปอร์เซ็นต์",
    "ลดเสียงคอมเหลือสามสิบ",
    "สรุปข่าวเศรษฐกิจวันนี้ให้ฟังหน่อย",
    "โทรหาพี่บอยผ่านเมสเซนเจอร์",
]


def norm(s):
    """เทียบเฉพาะตัวอักษร: ตัดช่องว่าง/เครื่องหมาย ตัวเล็กหมด"""
    return re.sub(r"[\s\.,!?\"'“”‘’()\-–—:;ๆฯ]+", "", (s or "").lower())


def cer(ref, hyp):
    """Character Error Rate = ระยะแก้ไข (Levenshtein) ÷ ความยาวข้อความจริง"""
    r, h = norm(ref), norm(hyp)
    if not r:
        return 0.0 if not h else 1.0
    prev = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        cur = [i] + [0] * len(h)
        for j, hc in enumerate(h, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc))
        prev = cur
    return prev[-1] / len(r)


def pairs(folder):
    """[(ไฟล์เสียง, ข้อความจริง)] — จับคู่ชื่อเดียวกัน เช่น 01.m4a + 01.txt"""
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "*"))):
        base, ext = os.path.splitext(p)
        if ext.lower() in AUDIO_EXT and os.path.exists(base + ".txt"):
            with open(base + ".txt", encoding="utf-8-sig") as f:
                out.append((p, f.read().strip()))
    return out


def run(models, items, transcribe_with, out=print):
    """transcribe_with(model) → ฟังก์ชัน f(path) → ข้อความ (โหลดโมเดลครั้งเดียวต่อรุ่น)
    คืน [{"model", "cer", "avg_s", "rtf", "rows": [(ไฟล์, ข้อความจริง, ที่ถอดได้, cer)]}]"""
    res = []
    for m in models:
        out(f"\n▶ {m}")
        try:
            f = transcribe_with(m)
        except Exception as e:  # noqa: BLE001
            out(f"  ✗ โหลดไม่ได้: {e}")
            continue
        rows, secs = [], []
        for path, ref in items:
            t0 = time.time()
            try:
                hyp = f(path)
            except Exception as e:  # noqa: BLE001
                hyp = f"(error {e})"
            secs.append(time.time() - t0)
            c = cer(ref, hyp)
            rows.append((os.path.basename(path), ref, hyp, c))
            out(f"  {c * 100:5.1f}%  {secs[-1]:4.1f}s  {os.path.basename(path)}: {hyp}")
        res.append({"model": m, "cer": sum(r[3] for r in rows) / len(rows) if rows else 1.0,
                     "avg_s": sum(secs) / len(secs) if secs else 0.0, "rows": rows})
    return res


def best(res):
    """แม่นสุดก่อน (CER ห่างกันไม่ถึง 1% ถือว่าเท่ากัน → เอาตัวที่เร็วกว่า)"""
    if not res:
        return None
    top = min(r["cer"] for r in res)
    close = [r for r in res if r["cer"] - top < 0.01]
    return min(close, key=lambda r: r["avg_s"])


def hf_transcriber(model):
    """โหลดโมเดลผ่าน whisper_server (ตัวเดียวกับที่ใช้จริง) → f(path)"""
    sys.path.insert(0, HERE)
    import whisper_server as ws
    if ws._pipe is not None:                       # ปล่อยการ์ดจอจากรุ่นก่อน
        ws._pipe = None
        try:
            import gc
            import torch
            gc.collect()
            torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass
    ws.MODEL = model
    ws.load()
    return lambda path: ws.transcribe(ws.decode(path))[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description="เทียบตัวถอดเสียงไทยด้วยเสียงของคุณ")
    ap.add_argument("folder", nargs="?", default="")
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--sentences", action="store_true", help="แสดงประโยคตัวอย่างให้อัดเสียง")
    ap.add_argument("--write", default="", help="ใช้กับ --sentences: สร้างไฟล์ 01.txt … ในโฟลเดอร์นี้")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if a.sentences:
        for i, s in enumerate(SENTENCES, 1):
            print(f"{i:02d}  {s}")
            if a.write:
                os.makedirs(a.write, exist_ok=True)
                with open(os.path.join(a.write, f"{i:02d}.txt"), "w", encoding="utf-8") as f:
                    f.write(s)
        if a.write:
            print(f"\nสร้าง .txt ใน {a.write} แล้ว — อัดเสียงตั้งชื่อ 01.m4a 02.m4a … ใส่โฟลเดอร์เดียวกัน")
        return 0
    if not a.folder:
        ap.print_help()
        return 1
    items = pairs(a.folder)
    if not items:
        print(f"✗ ไม่พบคู่ไฟล์เสียง + .txt ใน {a.folder} (เช่น 01.m4a + 01.txt)")
        return 1
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    print(f"ทดสอบ {len(models)} โมเดล × {len(items)} ไฟล์")
    res = run(models, items, hf_transcriber)
    print(f"\n{'โมเดล':<42}{'ผิด (CER)':>11}{'เวลา/ไฟล์':>12}")
    print("-" * 65)
    for r in sorted(res, key=lambda r: r["cer"]):
        print(f"{r['model']:<42}{r['cer'] * 100:>10.1f}%{r['avg_s']:>11.2f}s")
    w = best(res)
    if w:
        print(f"\n🏆 แนะนำ: {w['model']} — ผิด {w['cer'] * 100:.1f}% · {w['avg_s']:.2f} วินาที/ไฟล์")
        print("   ใช้ตัวนี้: รัน ติดตั้งWhisper.bat ใหม่แล้วเลือกเบอร์ของรุ่นนี้ (หรือตั้ง WHISPER_MODEL แล้วเปิด Whisper ใหม่)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
