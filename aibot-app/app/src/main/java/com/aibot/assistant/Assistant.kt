package com.aibot.assistant

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.service.quicksettings.TileService
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.animation.OvershootInterpolator
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

/** จุดสี่สีขยับตามสถานะ (แบบ Google Assistant): ฟัง = เต้นตามเสียงพูด · คิด = หมุนวน · พูด = คลื่น */
open class AssistantDots(c: Context) : View(c) {
    var state = "idle"
    private val colors = intArrayOf(Ui.CYAN, Ui.P500, Ui.PINK, Ui.P400)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val rect = RectF()
    private val start = SystemClock.uptimeMillis()
    private val levels = FloatArray(4)
    private val dot = Ui.dpf(c, 13f)
    private val gap = Ui.dpf(c, 9f)

    override fun onMeasure(w: Int, h: Int) {
        setMeasuredDimension(resolveSize(Ui.dp(context, 120), w), resolveSize(Ui.dp(context, 64), h))
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val t = (SystemClock.uptimeMillis() - start) / 1000f
        val cx = width / 2f
        val cy = height / 2f
        val total = 4 * dot + 3 * gap
        val mic = min(1f, Mic.level / 1800f)
        for (i in 0 until 4) {
            paint.color = colors[i]
            var x = cx - total / 2 + i * (dot + gap) + dot / 2
            var y = cy
            var hgt = dot
            when (state) {
                "listen" -> {                                       // เต้นตามความดังเสียงพูด
                    val target = dot + mic * Ui.dpf(context, 34f) * (0.6f + 0.4f * sin(t * 9f + i * 1.7f).toFloat())
                    levels[i] += (max(dot, target) - levels[i]) * 0.35f
                    hgt = max(dot, levels[i])
                }
                "think" -> {                                        // หมุนเป็นวง
                    val a = t * 5.0 + i * PI / 2
                    val r = Ui.dpf(context, 16f)
                    x = cx + (r * cos(a)).toFloat()
                    y = cy + (r * sin(a)).toFloat()
                }
                "speak" -> {                                        // คลื่นขึ้นลง
                    y = cy + Ui.dpf(context, 9f) * sin(t * 6.5f + i * 0.9f).toFloat()
                    hgt = dot + Ui.dpf(context, 6f) * (0.5f + 0.5f * sin(t * 8f + i).toFloat())
                }
                "error" -> paint.color = if (i % 2 == 0) Ui.BAD else 0xFFFB7185.toInt()
                else -> {                                           // หายใจเบาๆ
                    val s = 1f + 0.12f * sin(t * 2.5f + i * 0.6f).toFloat()
                    hgt = dot * s
                }
            }
            val w = if (state == "idle" || state == "heard" || state == "done") hgt else dot
            rect.set(x - w / 2, y - hgt / 2, x + w / 2, y + hgt / 2)
            canvas.drawRoundRect(rect, w / 2, w / 2, paint)
        }
        if (isAttachedToWindow) postInvalidateOnAnimation()
    }
}

/** แท่งคลื่นเสียง (หน้า "กำลังฟัง…") สูงต่ำตามความดังไมค์ · mirror = เรียงจากขวาไปซ้าย */
class SoundBars(c: Context, private val mirror: Boolean = false) : View(c) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val rect = RectF()
    private val start = SystemClock.uptimeMillis()
    private val n = 7
    private val levels = FloatArray(n)
    private val base = floatArrayOf(0.35f, 0.6f, 0.9f, 0.55f, 0.8f, 0.45f, 0.25f)

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val t = (SystemClock.uptimeMillis() - start) / 1000f
        val bw = Ui.dpf(context, 5f)
        val step = width / n.toFloat()
        val mic = min(1f, Mic.level / 1500f)
        val cy = height / 2f
        for (i in 0 until n) {
            val k = if (mirror) n - 1 - i else i
            val wobble = 0.5f + 0.5f * sin(t * 7f + k * 1.3f).toFloat()
            val target = height * (0.12f + base[k] * (0.25f + 0.75f * mic) * (0.55f + 0.45f * wobble))
            levels[i] += (target - levels[i]) * 0.3f
            val h = max(bw, levels[i])
            val x = step * i + step / 2
            // ไกลจากไมค์ = จางลง · ไล่สีฟ้า→ม่วง
            val fade = if (mirror) 1f - i / n.toFloat() * 0.6f else 0.4f + i / n.toFloat() * 0.6f
            paint.color = if (Theme.jarvis) (if (k % 2 == 0) Hud.CYAN else Hud.BLUE) else if (k % 2 == 0) Ui.CYAN else Ui.PINK
            paint.alpha = (255 * fade).toInt()
            rect.set(x - bw / 2, cy - h / 2, x + bw / 2, cy + h / 2)
            canvas.drawRoundRect(rect, bw / 2, bw / 2, paint)
        }
        if (isAttachedToWindow && visibility == VISIBLE) postInvalidateOnAnimation()
    }

    override fun onVisibilityChanged(changedView: View, v: Int) {
        super.onVisibilityChanged(changedView, v)
        if (v == VISIBLE) postInvalidateOnAnimation()
    }
}

/** สถานะผู้ช่วยเสียง → ในแอป: หัวหน้าแชท · นอกแอป: แถบ JARVIS เล็กๆ ข้างปุ่มลอย (แทนแผงใหญ่ด้านล่างจอเดิม) */
object AssistantPanel {
    private val main = Handler(Looper.getMainLooper())

    /** สถานะจากผู้ช่วยเสียง: listen / heard / think / step / speak / done / idle / error */
    fun update(state: String, text: String) = main.post {
        if (MainActivity.visible) {                              // อยู่ในแอป → ใช้หัวแชทแทน
            if (JarvisBar.showing()) JarvisBar.hideNow()         // แถบที่ค้างจากตอนอยู่แอปอื่น → เอาออก ไม่บังแอปเรา
            when (state) {
                "listen" -> ChatLog.setMood("🎙️ กำลังฟัง…", "", true)
                "heard" -> ChatLog.setMood("💬", text, true)
                "think" -> ChatLog.setMood("💭 กำลังคิด…", text, true)
                "speak" -> ChatLog.setMood("🔊", text.take(80), true)
                "step" -> ChatLog.setMood("⚙️", text, true)
                else -> ChatLog.setMood("", "", false)
            }
            return@post
        }
        JarvisBar.update(state, text)
    }

    fun showing(): Boolean = JarvisBar.showing()

    /** บอทจะกดหน้าจอ → แถบโปร่ง + แตะทะลุ ไม่บังช่องพิมพ์/ปุ่มส่งของแอปที่กำลังใช้ */
    fun hideForAction() { JarvisBar.passThrough(4000) }

    fun hideNow() { JarvisBar.hideNow() }
}

/** หน้าโปร่งใส: เรียกผู้ช่วยฟังคำสั่งทันที (จาก Quick Settings / แจ้งเตือน / ปุ่มไมค์บนแผง) แล้วปิดตัวเอง */
class ListenActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        if (!Bridge.isEnabled()) Bridge.setEnabled(true)          // สั่งด้วยเสียงตอนปิดอยู่ = เปิดให้เลย
        BotService.start(this)
        Thread {
            try { App.py(this).getModule("android_main").callAttr("panel_listen") } catch (e: Throwable) {
                Bridge.log("panel_listen: $e")
                AssistantPanel.update("error", "เริ่มฟังไม่ได้: ${e.message?.take(160)}")
            }
        }.start()
        // อยู่บนจอสักครู่ให้ระบบนับว่าแอป "ใช้งานอยู่" (ได้สิทธิ์ไมค์) แล้วค่อยปิด
        Handler(Looper.getMainLooper()).postDelayed({ finish(); overridePendingTransition(0, 0) }, 700)
    }
}

/** ปุ่มใน Quick Settings (ปัดแถบด้านบนลง): แตะแล้วสั่งด้วยเสียงได้ทันที */
class AssistTile : TileService() {
    override fun onClick() {
        super.onClick()
        val i = Intent(this, ListenActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Build.VERSION.SDK_INT >= 34) {
            val pi = android.app.PendingIntent.getActivity(this, 9, i,
                android.app.PendingIntent.FLAG_IMMUTABLE or android.app.PendingIntent.FLAG_UPDATE_CURRENT)
            startActivityAndCollapse(pi)
        } else {
            @Suppress("DEPRECATION") startActivityAndCollapse(i)
        }
    }
}
