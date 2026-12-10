package com.aibot.assistant

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.sin

/**
 * เอฟเฟกต์เสียง JARVIS (ทำในเครื่อง ไม่ใช้เน็ต): เสียงพูดจาก Python (mp3) → ใส่ความทุ้ม + เสียงซ้อนบางๆ + เสียงสะท้อนสั้น
 * ให้ฟังเหมือนผู้ช่วย AI ที่พูดผ่านลำโพงในห้อง — ไม่ใช่การเลียนเสียงคนจริง
 * เปิด/ปิด: VOICE_FX ใน .env (ค่าเริ่มต้น เปิดในโหมด JARVIS) · พังตรงไหน → เล่นไฟล์เดิม
 */
object JarvisVoice {
    @Volatile var enabled = true
    private const val KEEP = 60                     // เก็บไฟล์ที่แปลงแล้วไว้ใช้ซ้ำ (ประโยคสั้นที่พูดบ่อย)

    /** คืน path ไฟล์ wav ที่ใส่เอฟเฟกต์แล้ว · ใช้ไม่ได้ → null (ให้เล่นไฟล์เดิม) */
    fun render(src: String): String? {
        if (!enabled || !Theme.jarvis) return null
        return try {
            val f = File(src)
            if (!f.exists() || f.length() < 200) return null
            val dir = File(Bridge.app.cacheDir, "jarvis_fx").apply { mkdirs() }
            val out = File(dir, "${f.name.hashCode().toUInt()}_${f.length()}_${f.lastModified()}.wav")
            if (out.exists() && out.length() > 44) return out.path
            val (pcm, sr) = decode(src) ?: return null
            writeWav(out, process(pcm, sr), sr)
            trim(dir)
            out.path
        } catch (e: Throwable) {
            Bridge.log("jarvis fx: $e")
            null
        }
    }

    /** ถอด mp3/wav/ogg → เสียงโมโน float (-1..1) + sample rate */
    private fun decode(path: String): Pair<FloatArray, Int>? {
        val ex = MediaExtractor()
        ex.setDataSource(path)
        var track = -1
        for (i in 0 until ex.trackCount) {
            if (ex.getTrackFormat(i).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true) { track = i; break }
        }
        if (track < 0) { ex.release(); return null }
        ex.selectTrack(track)
        val fmt = ex.getTrackFormat(track)
        val codec = MediaCodec.createDecoderByType(fmt.getString(MediaFormat.KEY_MIME)!!)
        codec.configure(fmt, null, null, 0)
        codec.start()
        var sr = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE)
        var ch = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
        var out = FloatArray(sr * 8)
        var len = 0
        val info = MediaCodec.BufferInfo()
        var inDone = false
        var outDone = false
        var guard = 0
        try {
            while (!outDone && guard++ < 200_000) {
                if (!inDone) {
                    val ii = codec.dequeueInputBuffer(5_000)
                    if (ii >= 0) {
                        val buf = codec.getInputBuffer(ii)!!
                        val n = ex.readSampleData(buf, 0)
                        if (n < 0) {
                            codec.queueInputBuffer(ii, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM); inDone = true
                        } else {
                            codec.queueInputBuffer(ii, 0, n, ex.sampleTime, 0); ex.advance()
                        }
                    }
                }
                val oi = codec.dequeueOutputBuffer(info, 5_000)
                when {
                    oi == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                        val of = codec.outputFormat
                        sr = of.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                        ch = of.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    }
                    oi >= 0 -> {
                        val buf: ByteBuffer = codec.getOutputBuffer(oi)!!
                        buf.position(info.offset); buf.limit(info.offset + info.size)
                        val sb = buf.order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
                        val frames = sb.remaining() / ch.coerceAtLeast(1)
                        for (i in 0 until frames) {
                            var s = 0f
                            for (c in 0 until ch) s += sb.get(i * ch + c) / 32768f
                            if (len == out.size) out = out.copyOf(out.size * 2)
                            out[len++] = s / ch
                        }
                        codec.releaseOutputBuffer(oi, false)
                        if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) outDone = true
                    }
                }
            }
        } finally {
            try { codec.stop() } catch (_: Exception) {}
            codec.release(); ex.release()
        }
        if (len < sr / 20) return null
        return out.copyOf(len) to sr
    }

    /**
     * 1) ทุ้มขึ้น: เติมย่านเสียงต่ำ (low-pass ~180Hz) กลับเข้าไป
     * 2) เสียงซ้อนแบบ AI: สำเนาหน่วง ~11ms ที่แกว่งช้าๆ ผสมเบาๆ (โทนโลหะนิดๆ)
     * 3) เสียงสะท้อนสั้นแบบห้องแล็บ: สะท้อน 3 ครั้ง (19/31/47ms) เบาลงเรื่อยๆ
     * แล้วปรับความดังสูงสุดให้เท่าเดิม (ไม่แตก ไม่เบาลง)
     */
    fun process(x: FloatArray, sr: Int): FloatArray {
        val tail = sr * 12 / 100
        val n = x.size + tail
        val a = FloatArray(n)
        // 1) ทุ้ม
        val k = (1 - exp(-2.0 * PI * 180.0 / sr)).toFloat()
        var lp = 0f
        for (i in 0 until n) {
            val s = if (i < x.size) x[i] else 0f
            lp += k * (s - lp)
            a[i] = s + 0.35f * lp
        }
        // 2) เสียงซ้อน (chorus อ่อนๆ)
        val b = FloatArray(n)
        val base = 0.011 * sr
        val depth = 0.0018 * sr
        for (i in 0 until n) {
            val d = base + depth * sin(2 * PI * 0.25 * i / sr)
            val p = i - d
            val j = p.toInt()
            val f = (p - j).toFloat()
            val dl = if (j >= 0 && j + 1 < n) a[j] * (1 - f) + a[j + 1] * f else 0f
            b[i] = a[i] + 0.22f * dl
        }
        // 3) เสียงสะท้อนสั้น
        val taps = intArrayOf(sr * 19 / 1000, sr * 31 / 1000, sr * 47 / 1000)
        val gains = floatArrayOf(0.16f, 0.11f, 0.07f)
        val y = FloatArray(n)
        for (i in 0 until n) {
            var s = b[i]
            for (t in taps.indices) if (i >= taps[t]) s += gains[t] * b[i - taps[t]]
            y[i] = s
        }
        // ความดังสูงสุด = ของเดิม (สูงสุด 0.95)
        var inPeak = 0f
        for (v in x) inPeak = maxOf(inPeak, abs(v))
        var outPeak = 0f
        for (v in y) outPeak = maxOf(outPeak, abs(v))
        if (outPeak > 0f) {
            val g = minOf(0.95f, maxOf(inPeak, 0.3f)) / outPeak
            for (i in y.indices) y[i] *= g
        }
        return y
    }

    private fun writeWav(f: File, y: FloatArray, sr: Int) {
        val data = ByteBuffer.allocate(y.size * 2).order(ByteOrder.LITTLE_ENDIAN)
        for (v in y) data.putShort((v.coerceIn(-1f, 1f) * 32767f).toInt().toShort())
        val h = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        h.put("RIFF".toByteArray()).putInt(36 + y.size * 2).put("WAVE".toByteArray())
        h.put("fmt ".toByteArray()).putInt(16).putShort(1).putShort(1).putInt(sr).putInt(sr * 2).putShort(2).putShort(16)
        h.put("data".toByteArray()).putInt(y.size * 2)
        val tmp = File(f.path + ".tmp")
        FileOutputStream(tmp).use { it.write(h.array()); it.write(data.array()) }
        tmp.renameTo(f)
    }

    private fun trim(dir: File) {
        val fs = dir.listFiles { x -> x.name.endsWith(".wav") }?.sortedByDescending { it.lastModified() } ?: return
        fs.drop(KEEP).forEach { it.delete() }
    }
}
