package com.aibot.assistant

import android.annotation.SuppressLint
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.speech.tts.TextToSpeech
import java.util.Locale
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** ไมค์ฟังต่อเนื่อง 16kHz (ส่งท่อนละ 30ms ให้ฝั่ง Python ตัดประโยค) */
object Mic {
    private const val RATE = 16000
    const val FRAME = 960                       // 30ms * 16kHz * 2 bytes
    private var rec: AudioRecord? = null
    private var th: Thread? = null
    private val q = ArrayBlockingQueue<ByteArray>(800)
    @Volatile var running = false
    @Volatile var lastError = ""
    @Volatile var level = 0f                       // ความดังล่าสุด (ใช้ขยับจุดสีบนแผงผู้ช่วย)
    @Volatile private var gen = 0                  // รอบการเปิดไมค์ (ตัวอ่านเสียงรอบเก่าต้องหยุด แม้เปิดใหม่เร็ว)
    /** โหมดตัดเสียงรบกวน: ใช้ตัวกรองเสียงของเครื่อง (ลดเสียงรบกวน + ปรับดังอัตโนมัติ + ตัดเสียงสะท้อน)
     *  ไมค์ MatePad เบามาก → เดิมต้องขยายในซอฟต์แวร์ (ขยายเสียงรบกวนไปด้วย) · ตัดเสียงสะท้อน = พูดแทรกได้ */
    @Volatile var clean = true
    /** ปรับดังอัตโนมัติ (AGC): ปิดเป็นค่าเริ่มต้น — ตอนเงียบมันขยายเสียงพื้นหลังขึ้นมาจนตัวจับเสียงพูดนึกว่ามีคนพูด
     *  (ประโยคยาวชนเพดาน → ระบบถอดเสียงแต่งคำขึ้นมาเอง) · แหล่งเสียงสนทนาบางเครื่องเปิด AGC เองอยู่แล้ว → สั่งปิด */
    @Volatile var agc = false
    private val effects = ArrayList<android.media.audiofx.AudioEffect>()
    @Volatile private var source = ""
    @Volatile private var fx = mapOf<String, Boolean>()
    /** ฟังจากไหน: device = ไมค์แท็บเล็ต · headset = ไมค์หูฟังบลูทูธ (ช่วงสั่งงานที่เรียกจากปุ่มหูฟัง) */
    @Volatile var route = "device"
    @Volatile private var preferred: android.media.AudioDeviceInfo? = null
    /** ระบบ/หูฟังตัดไมค์หูฟังระหว่างคุย (ลิงก์ไมค์บลูทูธหลุด) → ฝั่ง Python ต่อใหม่ หรือกลับไปไมค์แท็บเล็ต */
    @Volatile var headsetLost = false
    private var commWatch: Any? = null
    private fun typeName(t: Int?): String = when (t) {
        null -> ""
        android.media.AudioDeviceInfo.TYPE_BLUETOOTH_SCO -> "bt_sco"
        android.media.AudioDeviceInfo.TYPE_BLE_HEADSET -> "ble_headset"
        android.media.AudioDeviceInfo.TYPE_BLUETOOTH_A2DP -> "bt_a2dp"
        android.media.AudioDeviceInfo.TYPE_BUILTIN_MIC -> "builtin_mic"
        android.media.AudioDeviceInfo.TYPE_BUILTIN_SPEAKER -> "speaker"
        android.media.AudioDeviceInfo.TYPE_BUILTIN_EARPIECE -> "earpiece"
        android.media.AudioDeviceInfo.TYPE_WIRED_HEADSET -> "wired_headset"
        android.media.AudioDeviceInfo.TYPE_USB_HEADSET -> "usb_headset"
        else -> "type$t"
    }

    /** ผูกตัวกรองที่เครื่องมี (ไม่มี = ข้าม) */
    private fun attachEffects(r: AudioRecord) {
        val on = HashMap<String, Boolean>()
        fun add(name: String, ok: Boolean, want: Boolean = true, make: () -> android.media.audiofx.AudioEffect?) {
            on[name] = false
            if (!ok) return
            try {
                make()?.let { e -> e.enabled = want; effects.add(e); on[name] = e.enabled }
            } catch (_: Throwable) {}
        }
        val sid = r.audioSessionId
        add("ns", android.media.audiofx.NoiseSuppressor.isAvailable()) { android.media.audiofx.NoiseSuppressor.create(sid) }
        add("agc", android.media.audiofx.AutomaticGainControl.isAvailable(), agc) { android.media.audiofx.AutomaticGainControl.create(sid) }
        add("aec", android.media.audiofx.AcousticEchoCanceler.isAvailable()) { android.media.audiofx.AcousticEchoCanceler.create(sid) }
        fx = on
    }

    private fun releaseEffects() {
        for (e in effects) try { e.release() } catch (_: Throwable) {}
        effects.clear()
    }

    /** สถานะไมค์: แหล่งเสียง · ตัวกรองที่ทำงาน · ระบบพักไมค์ของเราไหม · มีแอปอื่นอัดเสียงอยู่กี่ตัว */
    fun info(c: android.content.Context): String {
        val r = rec
        var silenced = false
        var others = 0
        try {
            if (r != null && android.os.Build.VERSION.SDK_INT >= 29)
                silenced = r.activeRecordingConfiguration?.isClientSilenced ?: false
            val am = c.getSystemService(android.content.Context.AUDIO_SERVICE) as android.media.AudioManager
            val mine = r?.audioSessionId ?: -1
            others = am.activeRecordingConfigurations.count { it.clientAudioSessionId != mine }
        } catch (_: Throwable) {}
        return org.json.JSONObject().put("source", source).put("clean", clean).put("agc_on", agc)
            .put("ns", fx["ns"] == true).put("agc", fx["agc"] == true).put("aec", fx["aec"] == true)
            .put("running", running).put("silenced", silenced).put("others", others).put("route", route)
            .put("routed", typeName(try { r?.routedDevice?.type } catch (_: Exception) { null }))
            .put("comm", if (android.os.Build.VERSION.SDK_INT >= 31) typeName(try {
                (c.getSystemService(android.content.Context.AUDIO_SERVICE) as android.media.AudioManager).communicationDevice?.type
            } catch (_: Exception) { null }) else "")
            .put("headset_lost", headsetLost).toString()
    }

    @SuppressLint("MissingPermission")
    @Synchronized
    fun start(): Boolean {
        if (running) return true
        return try {
            val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            fun open(src: Int): AudioRecord? {
                val a = try {
                    AudioRecord(src, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, FRAME * 8))
                } catch (_: Exception) { return null }
                if (a.state == AudioRecord.STATE_INITIALIZED) return a
                a.release(); return null
            }
            // โหมดตัดเสียงรบกวน: แหล่งเสียงแบบ "คุยโทร" (เครื่องเปิดตัวกรองให้เอง) · เปิดไม่ได้ → ไมค์ดิบแบบเดิม
            val vc = if (clean) open(MediaRecorder.AudioSource.VOICE_COMMUNICATION) else null
            source = if (vc != null) "voice_communication" else "voice_recognition"
            val r = vc ?: open(MediaRecorder.AudioSource.VOICE_RECOGNITION)
            if (r == null) { lastError = "AudioRecord init failed"; return false }
            preferred?.let { d -> try { r.setPreferredDevice(d) } catch (_: Exception) {} }   // ไมค์หูฟังบลูทูธ
            try {
                r.addOnRoutingChangedListener({ ar: android.media.AudioRouting ->
                    val t = ar.routedDevice?.type
                    if (route == "headset" && t != null && !btMic(t)) {
                        headsetLost = true
                        Bridge.log("🎧 ไมค์ย้ายออกจากหูฟัง → ${typeName(t)}")
                    }
                }, android.os.Handler(android.os.Looper.getMainLooper()))
            } catch (_: Exception) {}
            releaseEffects()
            if (clean) attachEffects(r) else fx = mapOf()
            r.startRecording()
            rec = r
            val my = ++gen
            running = true
            q.clear()
            th = Thread {
                val buf = ByteArray(FRAME)
                while (running && gen == my) {
                    var got = 0
                    while (got < FRAME && running && gen == my) {
                        val n = r.read(buf, got, FRAME - got)
                        if (n <= 0) { Thread.sleep(5); continue }
                        got += n
                    }
                    var sum = 0.0
                    var k = 0
                    while (k + 1 < FRAME) {
                        val v = ((buf[k].toInt() and 0xFF) or (buf[k + 1].toInt() shl 8)).toShort().toInt()
                        sum += (v * v).toDouble(); k += 2
                    }
                    if (gen != my) break
                    level = Math.sqrt(sum / (FRAME / 2)).toFloat()
                    if (!q.offer(buf.copyOf())) { q.poll(); q.offer(buf.copyOf()) }
                }
            }.also { it.isDaemon = true; it.start() }
            true
        } catch (e: Exception) {
            lastError = e.toString(); running = false; false
        }
    }

    private fun btMic(t: Int) = t == android.media.AudioDeviceInfo.TYPE_BLUETOOTH_SCO ||
        t == android.media.AudioDeviceInfo.TYPE_BLE_HEADSET

    /** สลับไปฟังจากไมค์หูฟังบลูทูธ (on) / กลับมาไมค์แท็บเล็ต (off) — คืน "" = สำเร็จ ไม่งั้นคืนเหตุผล
     *  ตั้งเครื่องเป็นโหมดสื่อสาร → หูฟังเปิดไมค์ (แบบคุยโทร) และเสียงตอบของ JARVIS ออกทางหูฟังด้วย
     *  ต้องเปิดตัวอัดเสียงใหม่หลังเรียก (ฝั่ง Python เรียก mic.restart()) ไมค์ถึงจะเปลี่ยนจริง */
    @Suppress("DEPRECATION")
    fun useHeadset(c: android.content.Context, on: Boolean): String {
        val am = c.getSystemService(android.content.Context.AUDIO_SERVICE) as android.media.AudioManager
        if (!on) {
            if (route != "headset") return ""
            unwatchComm(am)
            try {
                if (android.os.Build.VERSION.SDK_INT >= 31) am.clearCommunicationDevice()
                else { am.isBluetoothScoOn = false; am.stopBluetoothSco() }
            } catch (_: Exception) {}
            try { am.mode = android.media.AudioManager.MODE_NORMAL } catch (_: Exception) {}
            route = "device"; preferred = null
            Headset.claimLater()                            // ปุ่มหูฟังกลับมาเรียก JARVIS ได้ทันที
            return ""
        }
        return try {
            if (android.os.Build.VERSION.SDK_INT >= 31) {
                val d = am.availableCommunicationDevices.firstOrNull { btMic(it.type) }
                    ?: return "ไม่พบไมค์หูฟังบลูทูธ"
                am.mode = android.media.AudioManager.MODE_IN_COMMUNICATION
                if (!am.setCommunicationDevice(d)) {
                    am.mode = android.media.AudioManager.MODE_NORMAL
                    return "ระบบไม่ยอมสลับไปหูฟัง"
                }
                val end = android.os.SystemClock.elapsedRealtime() + 2500  // หูฟังเปิดไมค์ใช้เวลา ~1 วิ
                while (am.communicationDevice?.id != d.id && android.os.SystemClock.elapsedRealtime() < end) Thread.sleep(100)
                if (am.communicationDevice?.id != d.id) {
                    am.clearCommunicationDevice(); am.mode = android.media.AudioManager.MODE_NORMAL
                    return "หูฟังไม่เปิดไมค์ให้ (ลองกดอีกครั้ง)"
                }
            } else {
                if (!am.isBluetoothScoAvailableOffCall) return "เครื่องนี้ใช้ไมค์หูฟังบลูทูธไม่ได้"
                am.mode = android.media.AudioManager.MODE_IN_COMMUNICATION
                am.startBluetoothSco(); am.isBluetoothScoOn = true
                Thread.sleep(1500)
            }
            preferred = am.getDevices(android.media.AudioManager.GET_DEVICES_INPUTS).firstOrNull { btMic(it.type) }
            route = "headset"
            headsetLost = false
            watchComm(am)
            ""
        } catch (e: Exception) {
            try { am.mode = android.media.AudioManager.MODE_NORMAL } catch (_: Exception) {}
            "สลับไมค์ไม่ได้: $e"
        }
    }

    /** เฝ้าว่าระบบยังให้หูฟังเป็นอุปกรณ์คุยอยู่ไหม (Huawei/หูฟังบางรุ่นตัดลิงก์ไมค์เองหลังเปิดแอปอื่น) */
    private fun watchComm(am: android.media.AudioManager) {
        if (android.os.Build.VERSION.SDK_INT < 31 || commWatch != null) return
        try {
            val l = android.media.AudioManager.OnCommunicationDeviceChangedListener { d ->
                if (route == "headset" && (d == null || !btMic(d.type))) {
                    headsetLost = true
                    Bridge.log("🎧 ระบบตัดไมค์หูฟัง → ${typeName(d?.type).ifEmpty { "ไม่มี" }}")
                }
            }
            am.addOnCommunicationDeviceChangedListener(java.util.concurrent.Executors.newSingleThreadExecutor(), l)
            commWatch = l
        } catch (_: Exception) {}
    }

    private fun unwatchComm(am: android.media.AudioManager) {
        val l = commWatch ?: return
        commWatch = null
        if (android.os.Build.VERSION.SDK_INT >= 31) try {
            am.removeOnCommunicationDeviceChangedListener(l as android.media.AudioManager.OnCommunicationDeviceChangedListener)
        } catch (_: Exception) {}
    }

    /** ยังฟังจากไมค์หูฟังอยู่จริงไหม (ยังไม่รู้ = ถือว่าได้) */
    fun headsetOk(c: android.content.Context): Boolean {
        if (route != "headset" || headsetLost) return false
        return try {
            if (android.os.Build.VERSION.SDK_INT >= 31) {
                val am = c.getSystemService(android.content.Context.AUDIO_SERVICE) as android.media.AudioManager
                val d = am.communicationDevice
                if (d == null || !btMic(d.type)) return false
            }
            val t = rec?.routedDevice?.type
            t == null || btMic(t)
        } catch (_: Exception) { true }
    }

    /** ท่อนเสียงถัดไป (รอได้ไม่เกิน timeoutMs) — ว่าง = ไม่มีเสียงเข้า */
    fun read(timeoutMs: Long): ByteArray = q.poll(timeoutMs, TimeUnit.MILLISECONDS) ?: ByteArray(0)

    fun flush() = q.clear()

    @Synchronized
    fun stop() {
        running = false
        gen++
        try { rec?.stop() } catch (_: Exception) {}
        releaseEffects()
        try { rec?.release() } catch (_: Exception) {}
        rec = null
    }
}

/** เล่นไฟล์เสียง (mp3/wav/ogg) + เสียงพูดของเครื่อง (TTS ของ Android) */
object Player {
    private var mp: MediaPlayer? = null
    @Volatile var playing = false
    @Volatile private var vol = 1f                    // ลดเสียงชั่วคราว (ฟังว่าผู้ใช้พูดแทรกจริงไหม) — ใช้กับเสียงที่เล่นต่อไปด้วย
    private var tts: TextToSpeech? = null

    fun volume(v: Float) {
        vol = v.coerceIn(0f, 1f)
        try { mp?.setVolume(vol, vol) } catch (_: Exception) {}
    }
    @Volatile private var ttsReady = false

    fun play(path: String, wait: Boolean): Boolean {
        stop()
        val done = CountDownLatch(1)
        return try {
            val p = MediaPlayer()
            p.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            p.setDataSource(JarvisVoice.render(path) ?: path)          // โหมด JARVIS: ใส่เอฟเฟกต์เสียง AI ก่อนเล่น
            p.setOnCompletionListener { playing = false; done.countDown(); it.release(); if (mp === it) mp = null }
            p.setOnErrorListener { mpp, _, _ -> playing = false; done.countDown(); mpp.release(); if (mp === mpp) mp = null; true }
            p.prepare()
            p.setVolume(vol, vol)
            mp = p
            playing = true
            p.start()
            if (wait) done.await(180, TimeUnit.SECONDS)
            true
        } catch (e: Exception) {
            Bridge.log("play error: $e")
            playing = false
            false
        }
    }

    fun stop() {
        val p = mp ?: return
        mp = null
        playing = false
        try { p.stop() } catch (_: Exception) {}
        try { p.release() } catch (_: Exception) {}
    }

    fun speak(text: String, wait: Boolean): Boolean {
        if (tts == null) {
            val ready = CountDownLatch(1)
            tts = TextToSpeech(Bridge.app) { st ->
                ttsReady = st == TextToSpeech.SUCCESS
                ready.countDown()
            }
            ready.await(8, TimeUnit.SECONDS)
            tts?.setLanguage(Locale("th", "TH"))
        }
        if (!ttsReady) return false
        val t = tts ?: return false
        val id = "u" + System.currentTimeMillis()
        val done = CountDownLatch(1)
        t.setOnUtteranceProgressListener(object : android.speech.tts.UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) { playing = true }
            override fun onDone(utteranceId: String?) { playing = false; done.countDown() }
            @Deprecated("deprecated") override fun onError(utteranceId: String?) { playing = false; done.countDown() }
        })
        t.speak(text, TextToSpeech.QUEUE_FLUSH, null, id)
        if (wait) done.await(120, TimeUnit.SECONDS)
        return true
    }
}
