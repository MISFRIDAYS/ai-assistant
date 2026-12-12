package com.aibot.assistant

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.animation.ValueAnimator
import android.app.Activity
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.animation.DecelerateInterpolator
import android.view.animation.OvershootInterpolator
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

/** ธีม J.A.R.V.I.S: พื้นดำอมน้ำเงิน + แผงขอบเรืองฟ้า + สีหลักน้ำเงิน→ฟ้าเรือง (HUD) + หัวข้อฟอนต์ Prompt */
object Ui {
    // ---------------------------------------------------------------- สี (ธีมมืด)
    const val INK = 0xFFE6FBFF.toInt()            // ตัวอักษรหลัก (ขาวอมฟ้า)
    const val P900 = INK
    const val P700 = 0xFF7FE9FF.toInt()           // ไอคอน/ตัวเน้น บนพื้นมืด
    const val P600 = 0xFF5FDDFF.toInt()           // ตัวอักษรเน้น
    const val P500 = 0xFF1A8CFF.toInt()           // สีหลัก (ฟ้า)
    const val P400 = 0xFF29E6FF.toInt()
    const val P300 = 0xFF1F5F86.toInt()
    const val P200 = 0xFF153E58.toInt()           // เส้นขอบการ์ด
    const val P100 = 0xFF0B2638.toInt()           // พื้นช่องไอคอน / แถบอ่อน
    const val P50 = 0xFF050B14.toInt()            // พื้นหลังทุกหน้า
    const val BG2 = 0xFF081627.toInt()            // พื้นหลังส่วนล่าง (ไล่สี)
    const val SURFACE = 0xFF0A1A2C.toInt()        // การ์ด / ปุ่ม / ช่องพิมพ์
    const val SURFACE2 = 0xFF0F2438.toInt()       // ชั้นที่ยกขึ้น (ป๊อปอัป, แจ้งเตือนสั้น)
    const val PINK = 0xFF00B4D8.toInt()           // ม่วงนีออน (ไล่สีคู่กับ P500)
    const val CYAN = 0xFF29E6FF.toInt()           // ฟ้าเรือง (ตามาสคอต / คลื่นเสียง)
    const val GLOW = 0xFF146A8C.toInt()           // ขอบเรืองของการ์ด
    const val LINE = 0xFF16405A.toInt()
    const val WHITE = Color.WHITE                 // ตัวอักษรบนปุ่มสีหลัก (ไม่ใช้เป็นพื้นแล้ว → ใช้ SURFACE)
    const val TEXT = INK
    const val SUB = 0xFF86B8CC.toInt()
    const val HINT = 0xFF56859A.toInt()
    const val OK = 0xFF34D399.toInt()
    const val OK_BG = 0xFF0F2E2A.toInt()
    const val WARN = 0xFFFBBF24.toInt()
    const val WARN_BG = 0xFF2E2612.toInt()
    const val BAD = 0xFFF87171.toInt()
    const val ACCENT = P500

    // ใช้กับโค้ดเดิม
    fun bg(c: Context) = P50
    fun fg(c: Context) = TEXT

    /** พื้นหลังหน้าจอ: ไล่สีกรมท่าเข้มด้านบน → น้ำเงินเข้มด้านล่าง */
    fun pageBg(): GradientDrawable = if (Theme.jarvis) Hud.pageBg() else GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(P50, BG2))

    fun dp(c: Context, v: Int): Int = (v * c.resources.displayMetrics.density).toInt()
    fun dpf(c: Context, v: Float): Float = v * c.resources.displayMetrics.density

    // ---------------------------------------------------------------- แท็บเล็ต (MatePad 11.5 แนวนอนกว้าง 2456px)
    /** เนื้อหากว้างไม่เกินนี้ — จอแนวนอนไม่ยืดเต็มจอ อ่านง่าย (แนวตั้งแทบเต็มจอเหมือนเดิม) */
    const val MAX_W_DP = 900

    /** ความกว้างของคอลัมน์เนื้อหาตอนนี้ (px) — ใช้แทน widthPixels เวลาคิดขนาดบับเบิล/รูป */
    fun contentW(c: Context): Int = minOf(c.resources.displayMetrics.widthPixels, dp(c, MAX_W_DP))

    /** ห่อ v ให้กว้างไม่เกิน MAX_W_DP วางกลางจอ · พื้นหลังเต็มจอ */
    fun centered(c: Context, v: View): FrameLayout = FrameLayout(c).apply {
        background = pageBg()
        val col = MaxWidth(c, dp(c, MAX_W_DP))
        col.addView(v, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        addView(col, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT,
            Gravity.CENTER_HORIZONTAL))
    }

    // ---------------------------------------------------------------- พื้นหลัง
    fun round(color: Int, r: Float, stroke: Int = 0, strokeW: Int = 2): GradientDrawable =
        GradientDrawable().apply { setColor(color); cornerRadius = r; if (stroke != 0) setStroke(strokeW, stroke) }

    fun grad(r: Float, vararg colors: Int, orient: GradientDrawable.Orientation = GradientDrawable.Orientation.TL_BR) =
        GradientDrawable(orient, colors).apply { cornerRadius = r }

    fun corners(color: Int, tl: Float, tr: Float, br: Float, bl: Float) = GradientDrawable().apply {
        setColor(color); cornerRadii = floatArrayOf(tl, tl, tr, tr, br, br, bl, bl)
    }

    fun ripple(content: Drawable, rippleColor: Int = 0x333B82F6): RippleDrawable =
        RippleDrawable(ColorStateList.valueOf(rippleColor), content, null)

    fun oval(vararg colors: Int) = GradientDrawable(GradientDrawable.Orientation.TL_BR, colors).apply {
        shape = GradientDrawable.OVAL
    }

    fun statusBar(a: Activity, @Suppress("UNUSED_PARAMETER") color: Int = P50) {
        a.window.statusBarColor = if (Theme.jarvis) Hud.BG2 else P50   // แถบบนสีเดียวกับพื้น (มืด) ไอคอนสีขาว
        a.window.navigationBarColor = if (Theme.jarvis) Hud.BG else BG2
        @Suppress("DEPRECATION")
        a.window.decorView.systemUiVisibility = 0
        a.window.decorView.setBackgroundColor(if (Theme.jarvis) Hud.BG else P50)    // กันแวบขาวตอนเปิดหน้า
    }

    // ---------------------------------------------------------------- อีโมจิ → ไอคอนเส้น (ดีไซน์ใหม่ ไม่ใช้อีโมจิในหน้าแอป)
    val ICONS: Map<String, Int> = mapOf(
        "✨" to R.drawable.ic_e_sparkle,
        "💬" to R.drawable.ic_ui_chat,
        "🎤" to R.drawable.ic_ui_micline,
        "🎙️" to R.drawable.ic_ui_micline,
        "✅" to R.drawable.ic_e_check2,
        "❗" to R.drawable.ic_e_warn,
        "🤖" to R.drawable.ic_e_sparkle,
        "🔄" to R.drawable.ic_e_refresh,
        "🎬" to R.drawable.ic_e_film,
        "⏸️" to R.drawable.ic_e_pause,
        "📱" to R.drawable.ic_ui_phone,
        "🔎" to R.drawable.ic_e_search,
        "🔍" to R.drawable.ic_e_search,
        "🗑️" to R.drawable.ic_e_trash,
        "📋" to R.drawable.ic_e_clipboard,
        "🫧" to R.drawable.ic_e_sparkle,
        "🌙" to R.drawable.ic_e_moon,
        "🧠" to R.drawable.ic_e_cpu,
        "📷" to R.drawable.ic_e_camera,
        "📸" to R.drawable.ic_e_camera,
        "🛠️" to R.drawable.ic_e_wrench,
        "🔐" to R.drawable.ic_e_shield,
        "🛡️" to R.drawable.ic_e_shield,
        "⌨️" to R.drawable.ic_e_keyboard,
        "🔔" to R.drawable.ic_ui_bell,
        "⚡" to R.drawable.ic_e_bolt,
        "☁️" to R.drawable.ic_e_cloud,
        "📝" to R.drawable.ic_e_edit,
        "✏️" to R.drawable.ic_e_edit,
        "✍️" to R.drawable.ic_e_edit,
        "🧰" to R.drawable.ic_e_toolbox,
        "⚙️" to R.drawable.ic_ui_settings,
        "💾" to R.drawable.ic_e_save,
        "⏳" to R.drawable.ic_e_hourglass,
        "📚" to R.drawable.ic_e_doc,
        "🧭" to R.drawable.ic_e_compass,
        "📜" to R.drawable.ic_e_doc,
        "⏻" to R.drawable.ic_ui_power,
        "⚠️" to R.drawable.ic_e_warn,
        "👥" to R.drawable.ic_e_users,
        "♿" to R.drawable.ic_e_access,
        "🙏" to R.drawable.ic_e_heart,
        "🔋" to R.drawable.ic_ui_battery,
        "🔊" to R.drawable.ic_e_volup,
        "🔉" to R.drawable.ic_e_voldown,
        "🔇" to R.drawable.ic_e_mute,
        "🧩" to R.drawable.ic_e_puzzle,
        "👂" to R.drawable.ic_e_ear,
        "📬" to R.drawable.ic_e_inbox,
        "✉️" to R.drawable.ic_e_mail,
        "❌" to R.drawable.ic_e_circlex,
        "💥" to R.drawable.ic_e_warn,
        "🔑" to R.drawable.ic_e_key,
        "📞" to R.drawable.ic_ui_phone,
        "📍" to R.drawable.ic_e_pin,
        "📅" to R.drawable.ic_ui_calendar,
        "💭" to R.drawable.ic_ui_chat,
        "📊" to R.drawable.ic_e_chart,
        "♻️" to R.drawable.ic_e_refresh,
        "🔒" to R.drawable.ic_e_lock,
        "🎵" to R.drawable.ic_ui_music,
        "🗣️" to R.drawable.ic_e_wave,
        "👋" to R.drawable.ic_e_hand,
        "✋" to R.drawable.ic_e_hand,
        "🩺" to R.drawable.ic_e_pulse,
        "📄" to R.drawable.ic_e_doc,
        "🌗" to R.drawable.ic_e_contrast,
        "👁️" to R.drawable.ic_e_eye,
        "👀" to R.drawable.ic_e_eye,
        "🍃" to R.drawable.ic_e_leaf,
        "📎" to R.drawable.ic_e_clip,
        "🖼️" to R.drawable.ic_e_image,
        "⬇️" to R.drawable.ic_e_download,
        "⏹" to R.drawable.ic_e_stop,
        "➕" to R.drawable.ic_e_plus,
        "🎉" to R.drawable.ic_e_sparkle,
        "📁" to R.drawable.ic_e_folder,
        "☀️" to R.drawable.ic_e_sun,
        "🌤️" to R.drawable.ic_e_sun,
        "🖥️" to R.drawable.ic_e_monitor,
        "⭐" to R.drawable.ic_e_star,
        "🛟" to R.drawable.ic_e_lifebuoy,
        "💎" to R.drawable.ic_e_star,
        "👨" to R.drawable.ic_e_user,
        "👩" to R.drawable.ic_e_user,
        "🔗" to R.drawable.ic_e_link,
        "↩️" to R.drawable.ic_e_undo,
        "⏪" to R.drawable.ic_e_undo,
        "🌐" to R.drawable.ic_e_globe,
        "📶" to R.drawable.ic_e_wifi,
        "🔷" to R.drawable.ic_e_bluetooth,
        "🔦" to R.drawable.ic_e_flashlight,
        "🔆" to R.drawable.ic_e_sun,
        "🔅" to R.drawable.ic_e_sundim,
        "🎨" to R.drawable.ic_e_palette,
        "📰" to R.drawable.ic_e_news,
        "✈️" to R.drawable.ic_e_plane,
        "🙂" to R.drawable.ic_e_smile,
        "🔭" to R.drawable.ic_e_telescope,
        "🧪" to R.drawable.ic_e_flask,
        "🎁" to R.drawable.ic_e_gift,
        "📦" to R.drawable.ic_e_box,
        "➤" to R.drawable.ic_e_send2,
        "❓" to R.drawable.ic_e_help,
        "⏰" to R.drawable.ic_ui_alarm,
        "🙋" to R.drawable.ic_e_user,
        "⏱️" to R.drawable.ic_ui_timer,
        "📲" to R.drawable.ic_ui_phone,
    )

    /** ไอคอนเส้นของอีโมจินี้ (ไม่มีในชุด → ประกายดาว) */
    fun iconOf(emoji: String?): Int = ICONS[emoji?.trim()] ?: ICONS[emoji?.trim()?.replace("\uFE0F", "")] ?: R.drawable.ic_e_sparkle

    /** ช่องไอคอนเส้น: ไอคอนสี tint บนพื้น bg มุมโค้ง */
    fun iconTile(c: Context, emoji: String?, sizeDp: Int = 48, tint: Int = P700, bg: Int = P100): android.widget.ImageView =
        android.widget.ImageView(c).apply {
            setImageResource(iconOf(emoji)); scaleType = android.widget.ImageView.ScaleType.CENTER
            imageTintList = ColorStateList.valueOf(tint)
            background = round(bg, dpf(c, sizeDp * 0.3f))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }

    // คำแทนอีโมจิที่อยู่กลางประโยค (ลบทิ้งแล้วความหมายหาย)
    private val INLINE = listOf("✅" to "✓", "❌" to "✕", "✔️" to "✓", "☑️" to "✓", "🤖" to "ผู้ช่วย", "⏻" to "เปิด/ปิด", "🔐" to "สิทธิ์", "🧰" to "เครื่องมือ",
        "⚙️" to "ตั้งค่า", "🎤" to "ไมค์", "🫧" to "ปุ่มลอย")
    private val ANY_EMOJI = Regex("[\\x{1F000}-\\x{1FAFF}\\x{2300}-\\x{23FF}\\x{2600}-\\x{26FF}\\x{2B00}-\\x{2BFF}" +
        "\\x{2700}-\\x{2711}\\x{2714}\\x{2716}-\\x{27BF}\\x{FE0F}\\x{200D}\\x{20E3}]")

    /** ตัดอีโมจิทั้งข้อความ (ป้าย/ปุ่ม/คำอธิบาย) — เก็บ → ✓ ✕ ไว้ · อีโมจิกลางประโยคบางตัวแทนด้วยคำ */
    fun clean(s: CharSequence?): String {
        if (s.isNullOrEmpty()) return ""
        var t = s.toString()
        for ((e, w) in INLINE.take(4)) t = t.replace(e, w)            // เครื่องหมายผ่าน/ไม่ผ่าน ต้องอยู่รอด
        t = plain(t)
        for ((e, w) in INLINE) t = t.replace(e, w)
        t = t.replace(ANY_EMOJI, "")
        t = t.lines().joinToString("\n") { it.replace(Regex("[ \t]{2,}"), " ").trimEnd() }
        return if (t.isBlank()) s.toString() else t.trim()
    }

    // ---------------------------------------------------------------- ตัดอีโมจินำหน้า
    private val LEAD_EMOJI = Regex("^(?:[\\x{1F000}-\\x{1FAFF}\\x{2190}-\\x{21FF}\\x{2300}-\\x{23FF}\\x{2600}-\\x{26FF}" +
        "\\x{2B00}-\\x{2BFF}\\x{2700}-\\x{2711}\\x{2714}\\x{2716}-\\x{27BF}\\x{FE0F}\\x{200D}\\x{20E3}]+\\s*)+")

    /** "🔄 รีเฟรช" → "รีเฟรช" (ถ้าเหลือแต่อีโมจิ คืนของเดิม) */
    fun plain(s: String): String {
        val t = s.replace(LEAD_EMOJI, "")
        return if (t.isBlank()) s else t
    }

    // ---------------------------------------------------------------- ฟอนต์หัวข้อ (Prompt)
    @Volatile private var heading: Typeface? = null
    fun headingFont(c: Context): Typeface {
        heading?.let { return it }
        val t = try { c.applicationContext.resources.getFont(R.font.prompt_semibold) }
                catch (_: Exception) { Typeface.create("sans-serif-medium", Typeface.BOLD) }
        heading = t
        return t
    }

    // ---------------------------------------------------------------- วิว
    fun col(c: Context, pad: Int = 12): LinearLayout = LinearLayout(c).apply {
        orientation = LinearLayout.VERTICAL
        val p = dp(c, pad); setPadding(p, p, p, p)
    }

    fun row(c: Context): LinearLayout = LinearLayout(c).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
    }

    fun text(c: Context, s: String, size: Float = 15f, bold: Boolean = false, color: Int? = null,
             keepEmoji: Boolean = false): TextView =
        TextView(c).apply {
            text = if (keepEmoji) s else clean(s); textSize = size; setTextColor(color ?: TEXT)
            if (bold) typeface = headingFont(c)
            setLineSpacing(0f, 1.12f)
        }

    /** การ์ดน้ำเงินเข้มมุมโค้ง ขอบเรืองบางๆ */
    fun card(c: Context, pad: Int = 14, radius: Int = 20): LinearLayout = col(c, pad).apply {
        background = round(SURFACE, dpf(c, radius.toFloat() + 2f), P200, dp(c, 1))
    }

    /** การ์ดแบบในหน้าหลัก: ไล่สีน้ำเงินเข้ม ขอบเรืองฟ้า-ม่วง */
    fun glowCard(c: Context, radius: Float = 20f): Drawable {
        val r = dpf(c, radius)
        val fill = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(0xFF17214A.toInt(), 0xFF0F1636.toInt()))
            .apply { cornerRadius = r; setStroke(dp(c, 1), GLOW) }
        return ripple(fill, 0x333B82F6)
    }

    /** วงกลมเรืองแสง (ปุ่มไมค์): ไล่สีฟ้า→ม่วง + ขอบสว่าง */
    fun neonCircle(c: Context, ring: Int = CYAN): GradientDrawable =
        GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(0xFF1D3A8A.toInt(), 0xFF2A1F6E.toInt())).apply {
            shape = GradientDrawable.OVAL; setStroke(dp(c, 3), ring)
        }

    /** ปุ่ม: primary = ไล่สีฟ้า→ม่วง / ปกติ = การ์ดเข้มขอบเรือง */
    fun button(c: Context, s: String, primary: Boolean = false, onClick: () -> Unit): TextView = TextView(c).apply {
        text = clean(s); textSize = 14.5f; gravity = Gravity.CENTER
        typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        val r = dpf(c, 26f)
        if (primary) {
            setTextColor(WHITE)
            background = ripple(grad(r, P500, PINK, orient = GradientDrawable.Orientation.LEFT_RIGHT), 0x55FFFFFF)
        } else {
            setTextColor(TEXT)
            background = ripple(round(SURFACE, r, LINE, dp(c, 1)))
        }
        minHeight = dp(c, 48)                           // ปุ่มใหญ่พอกดง่าย
        setPadding(dp(c, 20), dp(c, 12), dp(c, 20), dp(c, 12))
        isClickable = true
        setOnClickListener { Fx.press(this); onClick() }
    }

    /** ชิปเล็ก (ทางลัด / สถานะ) */
    fun chip(c: Context, s: String, light: Boolean = true, onClick: (() -> Unit)? = null): TextView = TextView(c).apply {
        text = clean(s); textSize = 13.5f
        setTextColor(TEXT)
        background = ripple(round(SURFACE, dpf(c, 20f), P200, dp(c, 1)))
        setPadding(dp(c, 14), dp(c, 8), dp(c, 14), dp(c, 8))
        if (onClick != null) { isClickable = true; setOnClickListener { Fx.press(this); onClick() } }
    }

    /** ปุ่มไอคอนกลม (การ์ดเข้ม ขอบบาง) */
    fun iconBtn(c: Context, emoji: String, size: Int = 44, bgColor: Int = SURFACE, onClick: () -> Unit): TextView =
        TextView(c).apply {
            text = emoji; textSize = 18f; gravity = Gravity.CENTER; setTextColor(TEXT)
            background = ripple(GradientDrawable().apply {
                shape = GradientDrawable.OVAL; setColor(bgColor); if (bgColor == SURFACE) setStroke(dp(c, 1), P200)
            })
            layoutParams = LinearLayout.LayoutParams(dp(c, size), dp(c, size)).apply { marginStart = dp(c, 6) }
            isClickable = true
            setOnClickListener { Fx.press(this); onClick() }
        }

    /** ปุ่มไอคอนเส้น (เวกเตอร์) กลม การ์ดเข้มขอบบาง — แทนอีโมจิ */
    fun iconRes(c: Context, res: Int, label: String, size: Int = 44, onClick: () -> Unit): android.widget.ImageView =
        android.widget.ImageView(c).apply {
            setImageResource(res); contentDescription = label
            scaleType = android.widget.ImageView.ScaleType.CENTER
            background = ripple(GradientDrawable().apply {
                shape = GradientDrawable.OVAL; setColor(SURFACE); setStroke(dp(c, 1), P200)
            })
            layoutParams = LinearLayout.LayoutParams(dp(c, size), dp(c, size)).apply { marginStart = dp(c, 8) }
            isClickable = true
            setOnClickListener { Fx.press(this); onClick() }
        }

    fun input(c: Context, hint: String, multi: Boolean = false, secret: Boolean = false): EditText = EditText(c).apply {
        this.hint = hint
        setTextColor(TEXT); setHintTextColor(HINT); textSize = 15f
        inputType = when {
            secret -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            multi -> InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            else -> InputType.TYPE_CLASS_TEXT
        }
        if (!multi) maxLines = 1
        background = round(SURFACE, dpf(c, 16f), LINE, dp(c, 1))
        setPadding(dp(c, 14), dp(c, 10), dp(c, 14), dp(c, 10))
    }

    /** ปุ่มเลือกแบบแถว (เลือกได้อันเดียว) */
    fun segmented(c: Context, options: List<Pair<String, String>>, selected: String, onPick: (String) -> Unit): LinearLayout {
        val r = row(c)
        fun paint() {
            for (i in 0 until r.childCount) {
                val v = r.getChildAt(i) as TextView
                val on = v.tag == r.tag
                v.setTextColor(if (on) WHITE else TEXT)
                v.background = if (on) round(P500, dpf(c, 20f))
                               else round(SURFACE, dpf(c, 20f), P200, dp(c, 1))
            }
        }
        r.tag = selected
        for ((value, label) in options) {
            val t = TextView(c).apply {
                text = clean(label); textSize = 13.5f; tag = value; gravity = Gravity.CENTER
                setPadding(dp(c, 14), dp(c, 8), dp(c, 14), dp(c, 8))
                setOnClickListener { r.tag = value; paint(); Fx.press(this); onPick(value) }
            }
            r.addView(t, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                .apply { marginEnd = dp(c, 6); bottomMargin = dp(c, 6) })
        }
        paint()
        return r
    }

    fun lp(w: Int = ViewGroup.LayoutParams.MATCH_PARENT, h: Int = ViewGroup.LayoutParams.WRAP_CONTENT,
           weight: Float = 0f): LinearLayout.LayoutParams = LinearLayout.LayoutParams(w, h, weight)

    fun lpm(c: Context, w: Int = ViewGroup.LayoutParams.MATCH_PARENT, h: Int = ViewGroup.LayoutParams.WRAP_CONTENT,
            t: Int = 0, b: Int = 0, s: Int = 0, e: Int = 0): LinearLayout.LayoutParams =
        LinearLayout.LayoutParams(w, h).apply { topMargin = dp(c, t); bottomMargin = dp(c, b); marginStart = dp(c, s); marginEnd = dp(c, e) }

    fun gap(c: Context, h: Int = 8): View = View(c).apply { layoutParams = lp(h = dp(c, h)) }

    /** หัวหน้าจอ (ใช้กับทุกหน้า) — โปร่งใส ให้เห็นพื้นไล่สีของหน้า */
    fun header(a: Activity, title: String, subtitle: String, back: Boolean = true): LinearLayout {
        val h = col(a, 0)
        h.setPadding(dp(a, 18), dp(a, 16), dp(a, 18), dp(a, 12))
        val r = row(a)
        if (back) r.addView(iconRes(a, R.drawable.ic_ui_back, "กลับ") { a.finish() }.apply {
            (layoutParams as LinearLayout.LayoutParams).marginStart = 0
            (layoutParams as LinearLayout.LayoutParams).marginEnd = dp(a, 12)
        })
        val tt = col(a, 0)
        tt.addView(text(a, title, 22f, true, TEXT))
        tt.addView(text(a, subtitle, 13f, false, SUB))
        r.addView(tt, lp(0, weight = 1f))
        h.addView(r)
        return h
    }
}

/** กล่องจำกัดความกว้าง: พื้นที่กว้างกว่า max → กว้างเท่า max (ให้ layout_gravity ของแม่จัดกลาง) */
class MaxWidth(c: Context, private val max: Int) : FrameLayout(c) {
    override fun onMeasure(widthSpec: Int, heightSpec: Int) {
        val ws = if (View.MeasureSpec.getSize(widthSpec) > max)
            View.MeasureSpec.makeMeasureSpec(max, View.MeasureSpec.EXACTLY) else widthSpec
        super.onMeasure(ws, heightSpec)
    }
}

/** แอนิเมชัน */
object Fx {
    fun press(v: View) {
        v.animate().scaleX(0.93f).scaleY(0.93f).setDuration(70).withEndAction {
            v.animate().scaleX(1f).scaleY(1f).setDuration(160).setInterpolator(OvershootInterpolator(3f)).start()
        }.start()
    }

    /** เลื่อนขึ้น + จางเข้า (ข้อความใหม่) */
    fun enter(v: View, fromRight: Boolean = false, delay: Long = 0) {
        v.alpha = 0f
        v.translationY = 28f
        v.translationX = if (fromRight) 40f else -40f
        v.scaleX = 0.94f; v.scaleY = 0.94f
        v.animate().alpha(1f).translationY(0f).translationX(0f).scaleX(1f).scaleY(1f)
            .setStartDelay(delay).setDuration(320).setInterpolator(DecelerateInterpolator(1.6f)).start()
    }

    fun pop(v: View) {
        v.scaleX = 0.7f; v.scaleY = 0.7f; v.alpha = 0f
        v.animate().scaleX(1f).scaleY(1f).alpha(1f).setDuration(320).setInterpolator(OvershootInterpolator(1.6f)).start()
    }

    /** หายใจ (วงกลมสถานะ) */
    fun breathe(v: View, scale: Float = 1.08f, ms: Long = 1400): ObjectAnimator =
        ObjectAnimator.ofPropertyValuesHolder(v,
            PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, scale),
            PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, scale)).apply {
            duration = ms; repeatCount = ValueAnimator.INFINITE; repeatMode = ValueAnimator.REVERSE; start()
        }

    /** คลื่นกระจายรอบปุ่มไมค์ตอนฟัง */
    fun ripples(host: FrameLayout, c: Context, sizeDp: Int): List<Animator> {
        val out = ArrayList<Animator>()
        for (i in 0 until 3) {
            val ring = View(c)
            ring.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setStroke(Ui.dp(c, 2), 0x995BE4FF.toInt()); setColor(0x223B82F6) }
            val s = Ui.dp(c, sizeDp)
            host.addView(ring, 0, FrameLayout.LayoutParams(s, s, Gravity.CENTER))
            val a = ObjectAnimator.ofPropertyValuesHolder(ring,
                PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, 2.1f),
                PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, 2.1f),
                PropertyValuesHolder.ofFloat(View.ALPHA, 0.8f, 0f)).apply {
                duration = 1500; startDelay = i * 500L; repeatCount = ValueAnimator.INFINITE
                addListener(object : AnimatorListenerAdapter() {
                    override fun onAnimationCancel(animation: Animator) { host.removeView(ring) }
                })
                start()
            }
            out.add(a)
        }
        return out
    }

    /** จุดสามจุดเด้ง (กำลังพิมพ์) */
    fun typingDots(c: Context): Pair<LinearLayout, List<Animator>> {
        val r = Ui.row(c)
        val anims = ArrayList<Animator>()
        for (i in 0 until 3) {
            val d = View(c)
            d.background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Ui.P400) }
            val s = Ui.dp(c, 8)
            r.addView(d, LinearLayout.LayoutParams(s, s).apply { marginEnd = Ui.dp(c, 5) })
            anims.add(ObjectAnimator.ofFloat(d, View.TRANSLATION_Y, 0f, -Ui.dpf(c, 6f), 0f).apply {
                duration = 600; startDelay = i * 150L; repeatCount = ValueAnimator.INFINITE; start()
            })
        }
        return Pair(r, anims)
    }

    /** ไล่สีพื้นหลังเปลี่ยนไปมาช้าๆ */
    fun shimmer(d: GradientDrawable, a: Int, b: Int, c2: Int): ValueAnimator =
        ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 5000; repeatCount = ValueAnimator.INFINITE; repeatMode = ValueAnimator.REVERSE
            val ev = android.animation.ArgbEvaluator()
            addUpdateListener {
                val f = it.animatedValue as Float
                d.colors = intArrayOf(ev.evaluate(f, a, b) as Int, ev.evaluate(f, b, c2) as Int, ev.evaluate(f, c2, a) as Int)
            }
            start()
        }
}
