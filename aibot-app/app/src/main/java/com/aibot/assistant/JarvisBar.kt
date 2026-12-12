package com.aibot.assistant

import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/**
 * แถบ JARVIS เล็กๆ ข้างปุ่มลอย (แทนแผงใหญ่ด้านล่างจอที่บังแอป)
 * บอกสถานะสั้นๆ: 🎙 ฟังอยู่ · 💬 ได้ยิน · ⚙️ ขั้นที่ทำอยู่ · คำตอบ — แตะ = ขยายอ่านเต็ม · ✕ = จบช่วงสั่งงาน
 * ไม่รับการแตะนอกแถบ (แตะแอปข้างหลังได้ตามปกติ) · ตอนบอทกดหน้าจอ แถบโปร่งและแตะทะลุได้
 */
object JarvisBar {
    private val main = Handler(Looper.getMainLooper())
    private var wm: WindowManager? = null
    private var root: LinearLayout? = null
    private var lp: WindowManager.LayoutParams? = null
    private var dot: View? = null
    private var label: TextView? = null
    private var pulse: ObjectAnimator? = null
    private var state = "idle"
    private var full = ""
    private var expanded = false
    private var answerAt = 0L                     // เวลาที่แสดงคำตอบ (ให้อ่านก่อนกลับเป็น "ฟังอยู่")
    private val hideTask = Runnable { hideNow() }
    private val chipTask = Runnable { showChip() }
    private val restoreTask = Runnable { setThrough(false) }

    private fun ctx(): Context = Bridge.app

    fun allowed(): Boolean = Settings.canDrawOverlays(ctx()) &&
        ctx().getSharedPreferences("app", Context.MODE_PRIVATE).getBoolean("popup", true)

    fun showing(): Boolean = root != null

    private fun ensure(): Boolean {
        if (root != null) return true
        if (!allowed()) return false
        val c = ctx()
        val w = c.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        wm = w
        val bar = LinearLayout(c).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            background = GradientDrawable().apply {
                setColor(0xEE07111F.toInt()); cornerRadius = Ui.dpf(c, 22f)
                setStroke(Ui.dp(c, 1), 0xAA29E6FF.toInt())
            }
            elevation = Ui.dpf(c, 10f)
            setPadding(Ui.dp(c, 12), Ui.dp(c, 8), Ui.dp(c, 6), Ui.dp(c, 8))
            setOnClickListener { expanded = !expanded; render() }
        }
        val d = View(c).apply { background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Ui.CYAN) } }
        bar.addView(d, LinearLayout.LayoutParams(Ui.dp(c, 10), Ui.dp(c, 10)).apply { marginEnd = Ui.dp(c, 8) })
        val t = TextView(c).apply {
            textSize = 14f; setTextColor(Ui.TEXT); maxLines = 2; ellipsize = TextUtils.TruncateAt.END
            setLineSpacing(0f, 1.1f)
        }
        bar.addView(t, LinearLayout.LayoutParams(0, -2, 1f))
        bar.addView(TextView(c).apply {
            text = "✕"; textSize = 14f; setTextColor(Ui.SUB); gravity = Gravity.CENTER
            setPadding(Ui.dp(c, 10), Ui.dp(c, 2), Ui.dp(c, 6), Ui.dp(c, 2))
            contentDescription = "จบการสั่งงาน"
            setOnClickListener { endSession() }
        }, LinearLayout.LayoutParams(-2, -2))
        val p = WindowManager.LayoutParams(-2, -2, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT).apply { gravity = Gravity.TOP or Gravity.START }
        return try {
            w.addView(bar, p)
            root = bar; lp = p; dot = d; label = t
            place()
            bar.alpha = 0f; bar.animate().alpha(1f).setDuration(160).start()
            true
        } catch (e: Exception) {
            Bridge.log("jarvis bar: $e"); false
        }
    }

    /** วางข้างปุ่มลอย ฝั่งที่หันเข้ากลางจอ (ไม่มีปุ่มลอย → ขอบขวา 1/3 จอ) */
    private fun place() {
        val r = root ?: return
        val p = lp ?: return
        val c = ctx()
        val (sw, sh) = Floaty.screenSize(c)
        val maxW = minOf(Ui.dp(c, 360), (sw * 0.6).toInt())
        r.measure(View.MeasureSpec.makeMeasureSpec(maxW, View.MeasureSpec.AT_MOST),
            View.MeasureSpec.makeMeasureSpec(sh, View.MeasureSpec.AT_MOST))
        val bw = r.measuredWidth.coerceAtMost(maxW)
        val bh = r.measuredHeight
        val a = Floaty.anchor()                    // x, y, size ของปุ่มลอย
        val size = a?.third ?: Ui.dp(c, 58)
        val ax = a?.first ?: (sw - size - Ui.dp(c, 8))
        val ay = a?.second ?: (sh / 3)
        val gap = Ui.dp(c, 8)
        val m = Ui.dp(c, 8)
        val right = ax + size / 2 > sw / 2
        // กว้างตามที่วัดได้จริงเสมอ (เดิมให้หน้าต่างกว้างตามเนื้อหา -2 → ระบบวัดใหม่กว้างกว่านี้ แถบล้นขอบจอ/ทับปุ่มลอย)
        p.width = bw
        val want = if (right) ax - gap - bw else ax + size + gap
        p.x = want.coerceIn(m, maxOf(m, sw - bw - m))
        p.y = (ay + size / 2 - bh / 2).coerceIn(Ui.dp(c, 40), maxOf(Ui.dp(c, 40), sh - bh - Ui.dp(c, 64)))
        try { wm?.updateViewLayout(r, p) } catch (_: Exception) {}
    }

    /** ปุ่มลอยถูกลากย้าย → แถบย้ายตาม */
    fun follow() = main.post { if (root != null) place() }

    private fun color(s: String): Int = when (s) {
        "listen" -> Ui.CYAN
        "heard" -> 0xFF7FE9FF.toInt()
        "think", "step" -> 0xFFA78BFA.toInt()
        "speak", "done" -> 0xFF34D399.toInt()
        "error" -> Ui.BAD
        else -> Ui.SUB
    }

    private fun render() {
        val t = label ?: return
        t.maxLines = if (expanded) 6 else 2
        t.text = full
        (dot?.background as? GradientDrawable)?.setColor(color(state))
        pulse?.cancel()
        pulse = if (state == "listen" || state == "think" || state == "step") ObjectAnimator.ofFloat(dot, "alpha", 1f, 0.25f).apply {
            duration = if (state == "listen") 900 else 450
            repeatCount = ValueAnimator.INFINITE; repeatMode = ValueAnimator.REVERSE; start()
        } else { dot?.alpha = 1f; null }
        main.post { place() }
    }

    private fun showChip() {
        if (root == null) return
        state = "listen"; full = "🎙 ฟังอยู่… สั่งต่อได้เลย"; expanded = false
        render()
    }

    /** สถานะจากผู้ช่วยเสียง: listen / heard / think / step / speak / done / error / idle */
    fun update(s: String, text: String) = main.post {
        if (s == "idle") {
            main.removeCallbacks(chipTask)
            if (root != null && state != "error" && state != "done") { main.removeCallbacks(hideTask); main.postDelayed(hideTask, 1500) }
            else if (root != null) { main.removeCallbacks(hideTask); main.postDelayed(hideTask, 5000) }
            return@post
        }
        if (!ensure()) return@post
        main.removeCallbacks(hideTask)
        if (s == "listen") {
            // เพิ่งแสดงคำตอบ → ให้อ่านก่อนสักครู่ แล้วค่อยกลับเป็น "ฟังอยู่"
            val left = 6000 - (SystemClock.uptimeMillis() - answerAt)
            main.removeCallbacks(chipTask)
            if ((state == "done" || state == "speak" || state == "error") && left > 0) main.postDelayed(chipTask, left)
            else showChip()
            return@post
        }
        main.removeCallbacks(chipTask)
        state = s
        full = when (s) {
            "heard" -> "💬 $text"
            "think" -> if (text.isBlank()) "💭 กำลังคิด…" else "💭 $text"
            "step" -> "⚙️ $text"
            "speak", "done", "error" -> text.ifBlank { full }
            else -> text
        }
        if (s == "speak" || s == "done" || s == "error") answerAt = SystemClock.uptimeMillis()
        if (s == "done" || s == "error") main.postDelayed(hideTask, 12000)   // ไม่มีช่วงสั่งงานต่อ → หายเอง
        render()
    }

    /** บอทกำลังแตะหน้าจอ → แถบโปร่งและแตะทะลุ (ไม่บังปุ่มของแอป) แล้วกลับมาเอง */
    fun passThrough(ms: Long) = main.post {
        if (root == null) return@post
        setThrough(true)
        main.removeCallbacks(restoreTask)
        main.postDelayed(restoreTask, ms)
    }

    private fun setThrough(on: Boolean) {
        val r = root ?: return
        val p = lp ?: return
        r.alpha = if (on) 0.15f else 1f
        p.flags = if (on) p.flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                  else p.flags and WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE.inv()
        try { wm?.updateViewLayout(r, p) } catch (_: Exception) {}
    }

    private fun endSession() {
        try { Player.stop() } catch (_: Exception) {}
        Thread { try { App.py(ctx()).getModule("android_main").callAttr("stop_session") } catch (_: Throwable) {} }.start()
        hideNow()
    }

    fun hideNow(): Boolean = main.post {
        val r = root ?: return@post
        main.removeCallbacks(hideTask); main.removeCallbacks(chipTask); main.removeCallbacks(restoreTask)
        pulse?.cancel(); pulse = null
        root = null; lp = null; dot = null; label = null; state = "idle"; full = ""; expanded = false
        r.animate().alpha(0f).setDuration(160).withEndAction { try { wm?.removeView(r) } catch (_: Exception) {} }.start()
    }
}
