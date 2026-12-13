package com.aibot.assistant

import android.content.Context
import android.os.Handler
import android.os.Looper

/** บุคลิก/เสียง JARVIS: อ่านจาก .env (PERSONA / BOOT_ANIM / VOICE_FX) ตอนเปิดแอป และหลังกดสวิตช์ในหน้าตั้งค่า
 *  (หน้าตาแอปเป็นธีมสว่างแบบเดิมเสมอ — ค่าพวกนี้เปลี่ยนแค่วิธีพูดและการทักทาย) */
object Theme {
    @Volatile var jarvis = true
    @Volatile var bootAnim = true

    fun init(c: Context) {
        try {
            val env = Env.load(c)
            jarvis = (env["PERSONA"] ?: "jarvis").trim().lowercase() != "friend"
            bootAnim = (env["BOOT_ANIM"] ?: "1").trim() != "0"
            JarvisVoice.enabled = (env["VOICE_FX"] ?: "1").trim() != "0"
        } catch (_: Exception) { }
    }
}

/** ทักทายด้วยเสียงตอนเปิดแอปจากไอคอน (สรุปแบต/นัดถัดไป/สถานะคอม) — Python จำกัดความถี่เอง ปิดได้ด้วย BOOT_ANIM=0 */
object BootGreeting {
    private var doneThisProcess = false

    fun maybeGreet(c: Context) {
        if (!Theme.jarvis || !Theme.bootAnim || doneThisProcess) return
        doneThisProcess = true
        Thread {
            try {
                val text = App.py(c).getModule("android_main").callAttr("boot_greeting", true).toString()
                if (text.isNotBlank()) {
                    val h = Handler(Looper.getMainLooper())
                    h.post { ChatLog.setMood("JARVIS", text, true) }
                    h.postDelayed({ ChatLog.setMood("", "", false) }, 9000)
                }
            } catch (e: Throwable) { Bridge.log("boot_greeting: $e") }
        }.start()
    }
}
