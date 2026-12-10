package com.aibot.assistant

import android.app.Activity
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONObject
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/** โหมด JARVIS: อ่านจาก .env (PERSONA / BOOT_ANIM) ตอนเปิดแอป และหลังกดสวิตช์ในหน้าตั้งค่า */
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

/** สีธีม HUD (ฟ้าเรืองบนพื้นดำอมน้ำเงิน) */
object Hud {
    const val BG = 0xFF050B14.toInt()
    const val BG2 = 0xFF081627.toInt()
    const val CYAN = 0xFF29E6FF.toInt()
    const val BLUE = 0xFF1A8CFF.toInt()
    const val DIM = 0xFF0E3A52.toInt()
    const val TEXT = 0xFFCFF6FF.toInt()
    const val SUB = 0xFF6FA9BF.toInt()
    const val CORE = 0xFFEFFFFF.toInt()
    val MONO: Typeface = Typeface.MONOSPACE

    fun pageBg(): GradientDrawable = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(BG2, BG))

    /** แผงมุมตัดแนว HUD (ตัดมุมบนซ้าย/ขวาเล็กน้อยด้วยรัศมีเล็ก + ขอบเรืองฟ้า) */
    fun panel(c: Context, topRadius: Float): GradientDrawable = GradientDrawable().apply {
        colors = intArrayOf(0xF20A1A2C.toInt(), 0xF2050B14.toInt())
        orientation = GradientDrawable.Orientation.TOP_BOTTOM
        setStroke(Ui.dp(c, 1), 0x8029E6FF.toInt())
        cornerRadii = floatArrayOf(topRadius, topRadius, topRadius, topRadius, 0f, 0f, 0f, 0f)
    }
}

/** แกนเรืองแสงแบบ arc reactor ใช้แทนจุดสี่สีในโหมด JARVIS (สถานะเดียวกับ AssistantDots)
 *  วงแหวนซ้อน 3 ชั้นหมุนสวนกัน · ฟัง = แกนขยายตามเสียง · คิด = หมุนเร็ว · พูด = คลื่นวงกลมกระจายออก · error = แดง */
class ArcReactor(c: Context, private val size: Int = 72) : AssistantDots(c) {
    private val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeCap = Paint.Cap.BUTT }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val oval = RectF()
    private val t0 = SystemClock.uptimeMillis()
    private var lvl = 0f
    private var spin = 0f
    private var lastT = 0f

    override fun onMeasure(w: Int, h: Int) {
        val s = Ui.dp(context, size)
        setMeasuredDimension(resolveSize(s, w), resolveSize(s, h))
    }

    private fun ring(cv: Canvas, cx: Float, cy: Float, r: Float, stroke: Float, color: Int, alpha: Int,
                     rot: Float, segs: Int, sweep: Float) {
        p.color = color; p.alpha = alpha; p.strokeWidth = stroke
        oval.set(cx - r, cy - r, cx + r, cy + r)
        val step = 360f / segs
        for (i in 0 until segs) cv.drawArc(oval, rot + i * step, sweep, false, p)
    }

    override fun onDraw(c: Canvas) {
        val t = (SystemClock.uptimeMillis() - t0) / 1000f
        val dt = (t - lastT).coerceIn(0f, 0.1f); lastT = t
        val cx = width / 2f
        val cy = height / 2f
        val r = min(width, height) / 2f - Ui.dpf(context, 2f)
        val err = state == "error"
        val main = if (err) Ui.BAD else Hud.CYAN
        val second = if (err) 0xFFFB7185.toInt() else Hud.BLUE
        val speed = when (state) { "think" -> 5f; "listen" -> 1.8f; "speak" -> 2.4f; else -> 1f }
        spin += dt * 40f * speed
        val mic = min(1f, Mic.level / 1800f)
        val target = when (state) {
            "listen" -> 0.15f + mic * 0.85f
            "speak" -> 0.35f + 0.25f * (0.5f + 0.5f * sin(t * 8f))
            "think" -> 0.3f
            else -> 0.12f + 0.08f * (0.5f + 0.5f * sin(t * 2.4f))
        }
        lvl += (target - lvl) * 0.25f

        // คลื่นวงกลมกระจายออกตอนพูด
        if (state == "speak") for (k in 0 until 3) {
            val ph = (t * 0.9f + k / 3f) % 1f
            p.color = main; p.strokeWidth = Ui.dpf(context, 1.2f); p.alpha = (180 * (1f - ph)).toInt()
            c.drawCircle(cx, cy, r * (0.42f + 0.58f * ph), p)
        }
        ring(c, cx, cy, r * 0.96f, Ui.dpf(context, 1f), main, 110, spin * 0.5f, 24, 6f)            // ขีดวงนอก
        ring(c, cx, cy, r * 0.82f, Ui.dpf(context, 3f), second, 220, -spin, 3, 70f)                 // วงกลาง
        ring(c, cx, cy, r * 0.66f, Ui.dpf(context, 1.8f), main, 235, spin * 1.6f, 4, 48f)           // วงใน
        if (state == "think") ring(c, cx, cy, r * 0.74f, Ui.dpf(context, 1.2f), Hud.CORE, 200, spin * 3f, 1, 28f)
        // แกนเรืองแสง
        val cr = r * (0.30f + 0.18f * lvl)
        fill.shader = RadialGradient(cx, cy, cr * 1.6f, intArrayOf(Hud.CORE, main, Color.TRANSPARENT),
            floatArrayOf(0f, 0.38f, 1f), Shader.TileMode.CLAMP)
        c.drawCircle(cx, cy, cr * 1.6f, fill)
        p.color = Hud.CORE; p.alpha = 210; p.strokeWidth = Ui.dpf(context, 1.2f)
        c.drawCircle(cx, cy, r * 0.44f, p)
        if (isAttachedToWindow) postInvalidateOnAnimation()
    }
}

/** ฉากบูตตอนเปิดแอป: แกนหมุนขึ้นมา + ข้อความทีละบรรทัด → SYSTEMS ONLINE → จางหาย แล้วทักทายด้วยเสียง */
object BootHud {
    private var shownThisProcess = false

    fun maybeShow(a: Activity, host: FrameLayout) {
        if (!Theme.jarvis || !Theme.bootAnim || shownThisProcess) return
        shownThisProcess = true
        val c = a
        val main = Handler(Looper.getMainLooper())
        val root = FrameLayout(c).apply {
            background = Hud.pageBg(); isClickable = true            // กันแตะทะลุไปหน้าแอประหว่างบูต
        }
        val col = LinearLayout(c).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL }
        val reactor = ArcReactor(c, 190).apply { state = "think"; scaleX = 0.3f; scaleY = 0.3f; alpha = 0f }
        col.addView(reactor, LinearLayout.LayoutParams(Ui.dp(c, 190), Ui.dp(c, 190)))
        col.addView(TextView(c).apply {
            text = "J.A.R.V.I.S"; typeface = Hud.MONO; textSize = 22f; letterSpacing = 0.35f
            setTextColor(Hud.CYAN); setShadowLayer(18f, 0f, 0f, Hud.CYAN); gravity = Gravity.CENTER
        }, Ui.lpm(c, t = 22))
        val lines = LinearLayout(c).apply { orientation = LinearLayout.VERTICAL }
        col.addView(lines, LinearLayout.LayoutParams(Ui.dp(c, 280), ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = Ui.dp(c, 18)
        })
        root.addView(col, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER))
        host.addView(root, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        reactor.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(650).start()

        fun line(s: String, color: Int = Hud.TEXT): TextView = TextView(c).apply {
            text = s; typeface = Hud.MONO; textSize = 12.5f; setTextColor(color); alpha = 0f
            lines.addView(this); animate().alpha(1f).setDuration(220).start()
        }

        // ถามสถานะ สมอง (Ollama) · เสียง (Whisper) · คอม (JARVIS) จาก Python ไปพร้อมกัน (รอไม่เกิน ~2.6 วินาที)
        var st: List<Pair<String, String>>? = null
        Thread {
            fun mark(j: JSONObject, k: String) = if (j.isNull(k)) "—" else if (j.optBoolean(k)) "✓" else "✗"
            st = try {
                val j = JSONObject(App.py(c).getModule("android_main").callAttr("boot_status").toString())
                listOf("› BRAIN · ${j.optString("brain_name", "AI")}" to mark(j, "brain"),
                       "› VOICE · WHISPER" to mark(j, "voice"),
                       "› PC LINK" to mark(j, "pc"))
            } catch (_: Throwable) { listOf("› PC LINK" to "—") }
        }.start()

        val steps = listOf("› INITIALIZING CORE ……… ✓", "› NEURAL NET ……… ✓")
        steps.forEachIndexed { i, s -> main.postDelayed({ line(s) }, 450L + i * 330L) }
        val pcAt = 450L + steps.size * 330L
        var waited = 0L
        lateinit var pcStep: Runnable
        pcStep = Runnable {
            val v = st
            if (v == null && waited < 1600) { waited += 200; main.postDelayed(pcStep, 200); return@Runnable }
            (v ?: listOf("› PC LINK" to "✗")).forEach { (name, m) ->
                line("$name ……… $m", if (m == "✗") 0xFFFBBF24.toInt() else Hud.TEXT)
            }
            main.postDelayed({
                line("SYSTEMS ONLINE", Hud.CYAN).apply { textSize = 15f; letterSpacing = 0.25f; setShadowLayer(14f, 0f, 0f, Hud.CYAN) }
                reactor.state = "idle"
            }, 380)
            main.postDelayed({
                root.animate().alpha(0f).setDuration(420).withEndAction { host.removeView(root) }.start()
                greet(c)
            }, 1250)
        }
        main.postDelayed(pcStep, pcAt)
        // กันค้าง: ไม่ว่าอะไรเกิดขึ้น เอาฉากบูตออกภายใน 6 วินาที
        main.postDelayed({ if (root.parent != null) host.removeView(root) }, 6000)
    }

    /** ทักทายด้วยเสียง (Python จำกัดความถี่เอง) และโชว์ข้อความบนหัวแชทชั่วครู่ */
    private fun greet(c: Context) {
        Thread {
            try {
                val text = App.py(c).getModule("android_main").callAttr("boot_greeting", true).toString()
                if (text.isNotBlank()) {
                    val h = Handler(Looper.getMainLooper())
                    h.post { ChatLog.setMood("◈ JARVIS", text, true) }
                    h.postDelayed({ ChatLog.setMood("", "", false) }, 9000)
                }
            } catch (e: Throwable) { Bridge.log("boot_greeting: $e") }
        }.start()
    }
}
