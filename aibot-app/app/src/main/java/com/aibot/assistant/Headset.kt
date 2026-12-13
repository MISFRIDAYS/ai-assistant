package com.aibot.assistant

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.KeyEvent

/** ปุ่มหูฟังบลูทูธ → เรียก JARVIS ฟังคำสั่งทันที (ไม่ต้องพูดคำปลุก)
 *  - กด 1 ครั้ง: รับผ่าน MediaSession ของแอป — ระบบส่งปุ่มไปที่แอปที่ "เล่นเสียงล่าสุด"
 *    ระหว่างเพลงเล่น ปุ่มจึงยังคุมเพลงตามปกติ · หยุดเพลงเกิน 1 นาที แอปขอปุ่มคืน (เล่นเสียงเงียบสั้นๆ)
 *  - กดค้าง: ระบบเปิดคำสั่งเสียงเอง (VOICE_COMMAND / WEB_SEARCH / VOICE_SEARCH_HANDS_FREE) → ListenActivity */
object Headset {
    const val PREF = "hs_btn"
    private const val POLL_MS = 5_000L
    private const val MUSIC_QUIET_MS = 60_000L          // เพลงหยุดนานเท่านี้ → ปุ่มกลับมาเรียก JARVIS
    private const val DEBOUNCE_MS = 800L

    private val main = Handler(Looper.getMainLooper())
    private var session: MediaSession? = null
    private var app: Context? = null
    private var am: AudioManager? = null
    @Volatile private var lastPress = 0L
    @Volatile private var claimingUntil = 0L
    private var musicAt = 0L                             // เห็นแอปอื่นเล่นเพลงครั้งล่าสุด
    private var claimedAfterMusic = true

    fun enabled(c: Context) = c.getSharedPreferences("app", Context.MODE_PRIVATE).getBoolean(PREF, true)

    fun setEnabled(c: Context, on: Boolean) {
        c.getSharedPreferences("app", Context.MODE_PRIVATE).edit().putBoolean(PREF, on).apply()
        if (on) start(c) else stop()
    }

    private fun isBt(t: Int) = t == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP || t == AudioDeviceInfo.TYPE_BLUETOOTH_SCO ||
        t == AudioDeviceInfo.TYPE_BLE_HEADSET || t == AudioDeviceInfo.TYPE_HEARING_AID

    /** มีหูฟังบลูทูธต่ออยู่ไหม */
    fun connected(c: Context?): Boolean = try {
        val a = (c ?: app)?.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
        a?.getDevices(AudioManager.GET_DEVICES_OUTPUTS)?.any { isBt(it.type) } ?: false
    } catch (_: Exception) { false }

    private fun isCallKey(k: Int) = k == KeyEvent.KEYCODE_HEADSETHOOK || k == KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE ||
        k == KeyEvent.KEYCODE_MEDIA_PLAY || k == KeyEvent.KEYCODE_MEDIA_PAUSE

    @Suppress("DEPRECATION")
    private fun keyOf(i: Intent): KeyEvent? =
        if (Build.VERSION.SDK_INT >= 33) i.getParcelableExtra(Intent.EXTRA_KEY_EVENT, KeyEvent::class.java)
        else i.getParcelableExtra(Intent.EXTRA_KEY_EVENT)

    fun start(c: Context) = main.post {
        if (session != null || !enabled(c)) return@post
        val ctx = c.applicationContext
        app = ctx
        try {
            val a = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            am = a
            val s = MediaSession(ctx, "jarvis")
            s.setCallback(object : MediaSession.Callback() {
                override fun onMediaButtonEvent(i: Intent): Boolean {
                    val e = keyOf(i) ?: return super.onMediaButtonEvent(i)
                    if (!isCallKey(e.keyCode)) return super.onMediaButtonEvent(i)    // ถัดไป/ก่อนหน้า → ไม่ยุ่ง
                    if (e.action == KeyEvent.ACTION_DOWN && e.repeatCount == 0) press(ctx)
                    return true
                }
            }, main)
            s.setPlaybackState(PlaybackState.Builder()
                .setActions(PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE)
                .setState(PlaybackState.STATE_PAUSED, 0, 1f).build())
            s.isActive = true
            session = s
            a.registerAudioDeviceCallback(devices, main)          // ลงทะเบียนแล้วระบบแจ้งอุปกรณ์ที่ต่ออยู่ทันที
            main.postDelayed(poll, POLL_MS)
        } catch (e: Exception) { Bridge.log("headset: $e") }
    }

    fun stop() = main.post {
        main.removeCallbacks(poll)
        main.removeCallbacks(claimRun)
        try { am?.unregisterAudioDeviceCallback(devices) } catch (_: Exception) {}
        try { session?.isActive = false; session?.release() } catch (_: Exception) {}
        session = null
    }

    private fun press(c: Context) {
        val now = SystemClock.elapsedRealtime()
        if (now - lastPress < DEBOUNCE_MS) return
        lastPress = now
        Bridge.log("🎧 กดปุ่มหูฟัง → เรียก JARVIS")
        ListenActivity.start(c, "headset")
    }

    private val devices = object : AudioDeviceCallback() {
        override fun onAudioDevicesAdded(added: Array<out AudioDeviceInfo>) {
            if (added.any { it.isSink && isBt(it.type) }) claimLater(1500)
        }
    }

    private val claimRun = Runnable { claim() }

    /** ขอปุ่มหูฟังคืนในอีกครู่ (หูฟังเพิ่งต่อ / จบช่วงสั่งงาน) */
    fun claimLater(ms: Long = 1500) = main.post {
        main.removeCallbacks(claimRun)
        main.postDelayed(claimRun, ms)
    }

    /** เล่นเสียงเงียบ 0.3 วิแบบ "สื่อ" → ระบบนับว่าแอปเราเล่นเสียงล่าสุด → ส่งปุ่มหูฟังมาที่ JARVIS
     *  ไม่ขอโฟกัสเสียง จึงไม่ไปหยุดเพลงของแอปอื่น · ทำเฉพาะตอนต่อหูฟังบลูทูธอยู่ */
    private fun claim() {
        if (session == null || !connected(app) || Player.playing || Mic.route == "headset") return
        claimingUntil = SystemClock.elapsedRealtime() + 1500
        Thread {
            try {
                val rate = 16000
                val n = rate * 3 / 10
                val t = AudioTrack.Builder()
                    .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                    .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                    .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(n * 2).build()
                t.write(ShortArray(n), 0, n)
                t.play()
                Thread.sleep(400)
                try { t.stop() } catch (_: Exception) {}
                t.release()
                Bridge.log("🎧 ปุ่มหูฟังพร้อมเรียก JARVIS")
            } catch (e: Exception) { Bridge.log("headset claim: $e") }
        }.start()
    }

    /** ทุก 5 วิ (เฉพาะตอนต่อหูฟัง): แอปอื่นเล่นเพลงแล้วหยุดเกิน 1 นาที → ขอปุ่มคืน */
    private val poll = object : Runnable {
        override fun run() {
            try {
                val a = am
                val now = SystemClock.elapsedRealtime()
                if (a != null && session != null && connected(app)) {
                    val ours = Player.playing || Mic.route == "headset" || now < claimingUntil
                    if (a.isMusicActive && !ours) { musicAt = now; claimedAfterMusic = false }
                    else if (!a.isMusicActive && !claimedAfterMusic && now - musicAt > MUSIC_QUIET_MS) {
                        claimedAfterMusic = true
                        claim()
                    }
                }
            } catch (_: Exception) {}
            main.postDelayed(this, POLL_MS)
        }
    }
}
