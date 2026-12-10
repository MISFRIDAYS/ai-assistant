"""ลำโพงคอม: ถอดไฟล์เสียง (mp3/wav) → ใส่เอฟเฟกต์ JARVIS (สูตรเดียวกับ JarvisVoice.kt บนแท็บเล็ต) → เล่นผ่าน sounddevice
หยุดกลางคันได้ (ผู้ใช้พูดแทรก) · เก็บผลที่ใส่เอฟเฟกต์แล้วไว้ใช้ซ้ำ (คำสั้นๆ อย่าง "ครับ")"""
import hashlib
import os
import subprocess
import threading
import time
import wave

import numpy as np

SR = 24000
_stop = threading.Event()
_lock = threading.Lock()
_cache = {}
CACHE_MAX = 40


def fx_enabled():
    return os.environ.get("VOICE_FX", "1").strip().lower() not in ("0", "false", "no", "off")


def jarvis_fx(x, sr):
    """x: float32 (-1..1) โมโน → เสียง JARVIS (ทุ้ม + เสียงซ้อน + สะท้อนสั้น) ยาวขึ้น 0.12 วิ"""
    x = np.asarray(x, dtype=np.float32)
    tail = sr * 12 // 100
    n = len(x) + tail
    src = np.zeros(n, dtype=np.float32)
    src[: len(x)] = x
    # 1) ทุ้ม: low-pass 180Hz (IIR หนึ่งขั้น) ผสม 0.35
    k = float(1 - np.exp(-2.0 * np.pi * 180.0 / sr))
    try:
        from scipy.signal import lfilter
        lp = lfilter([k], [1, -(1 - k)], src).astype(np.float32)
    except ImportError:
        lp = np.empty(n, dtype=np.float32)
        acc = 0.0
        for i in range(n):          # ช้ากว่าแต่ได้ผลเท่ากัน
            acc += k * (src[i] - acc)
            lp[i] = acc
    a = src + 0.35 * lp
    # 2) เสียงซ้อน: หน่วง 11ms ± 1.8ms (LFO 0.25Hz) ผสม 0.22
    i = np.arange(n, dtype=np.float64)
    d = 0.011 * sr + 0.0018 * sr * np.sin(2 * np.pi * 0.25 * i / sr)
    p = i - d
    j = np.floor(p).astype(np.int64)
    f = (p - j).astype(np.float32)
    ok = (j >= 0) & (j + 1 < n)
    jj = np.clip(j, 0, n - 2)
    dl = np.where(ok, a[jj] * (1 - f) + a[jj + 1] * f, 0.0).astype(np.float32)
    b = a + 0.22 * dl
    # 3) สะท้อนสั้น 19/31/47ms
    y = b.copy()
    for ms, g in ((19, 0.16), (31, 0.11), (47, 0.07)):
        t = sr * ms // 1000
        if t < n:
            y[t:] += g * b[: n - t]
    in_peak = float(np.max(np.abs(x))) if len(x) else 0.0
    out_peak = float(np.max(np.abs(y))) if n else 0.0
    if out_peak > 0:
        y *= min(0.95, max(in_peak, 0.3)) / out_peak
    return y.astype(np.float32)


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


def decode(path, sr=SR):
    """ไฟล์เสียงอะไรก็ได้ → float32 โมโน"""
    if path.lower().endswith(".wav"):
        try:
            with wave.open(path, "rb") as w:
                if w.getsampwidth() == 2:
                    raw = w.readframes(w.getnframes())
                    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                    ch = w.getnchannels()
                    if ch > 1:
                        a = a.reshape(-1, ch).mean(axis=1)
                    if w.getframerate() == sr:
                        return a, sr
                    return a, w.getframerate()
        except wave.Error:
            pass
    flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW: ไม่ให้หน้าต่างดำเด้ง
    out = subprocess.run([_ffmpeg(), "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, timeout=60, creationflags=flags)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode(errors="ignore")[:200] or "ถอดไฟล์เสียงไม่ได้")
    return np.frombuffer(out.stdout, dtype=np.float32), sr


def prepare(path):
    """ไฟล์ → เสียงพร้อมเล่น (ใส่เอฟเฟกต์แล้ว) · ใช้ผลเดิมถ้าเคยทำไฟล์เดียวกัน"""
    try:
        st = os.stat(path)
        key = hashlib.md5(f"{path}|{st.st_size}|{st.st_mtime}|{fx_enabled()}".encode()).hexdigest()
    except OSError:
        key = None
    if key and key in _cache:
        return _cache[key]
    a, sr = decode(path)
    if fx_enabled() and len(a):
        a = jarvis_fx(a, sr)
    if key:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (a, sr)
    return a, sr


def stop():
    _stop.set()
    try:
        import sounddevice as sd
        sd.stop()
    except Exception:  # noqa: BLE001
        pass


def play(path, wait=True):
    a, sr = prepare(path)
    if not len(a):
        return
    _stop.clear()

    def go():
        import sounddevice as sd
        with _lock:
            dev = os.environ.get("SPEAKER_DEVICE", "").strip()
            dev = int(dev) if dev.isdigit() else (dev or None)
            sd.play(a, sr, device=dev)
            end = time.time() + len(a) / sr + 0.3
            while time.time() < end and not _stop.is_set():
                time.sleep(0.03)
            if _stop.is_set():
                sd.stop()
            else:
                sd.wait()
    if wait:
        go()
    else:
        threading.Thread(target=go, daemon=True).start()


def write_wav(path, a, sr):
    pcm = (np.clip(a, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
