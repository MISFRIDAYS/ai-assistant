package com.aibot.assistant

import android.animation.Animator
import android.app.Activity
import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger

/** หน้าหลัก JARVIS (ธีมมืดนีออน): หน้าแรก · แชท · เครื่องมือ AI · โปรไฟล์ + แถบเมนูล่าง */
class MainActivity : Activity() {
    companion object {
        @Volatile var visible = false
        @Volatile var current: MainActivity? = null
        const val EXTRA_TAB = "tab"
    }

    private lateinit var list: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var subtitle: TextView
    private lateinit var chips: LinearLayout
    private lateinit var input: EditText
    private lateinit var micBtn: TextView                 // ปุ่มไมค์/ส่ง ในหน้าแชท
    private lateinit var micHost: FrameLayout
    private lateinit var homeMic: TextView                // ปุ่มไมค์ใหญ่ "แตะเพื่อพูด" หน้าแรก
    private lateinit var homeMicHost: FrameLayout
    private lateinit var tapLabel: TextView
    private lateinit var typing: LinearLayout
    private lateinit var typingText: TextView
    private lateinit var orb: View
    private lateinit var power: TextView
    private lateinit var content: FrameLayout
    private lateinit var nav: LinearLayout
    private val pages = LinkedHashMap<String, View>()
    private val navItems = LinkedHashMap<String, Pair<ImageView, TextView>>()
    private var tab = "home"
    private var micAnims: List<Animator> = emptyList()
    private val worker = Executors.newSingleThreadExecutor()
    private val busy = AtomicInteger(0)
    private val listener: () -> Unit = { render(); if (enrolling) onEnrollProgress() }
    private val rendered = ArrayList<ChatLog.Msg>()
    private val dialogs = HashMap<Int, Dialog>()
    private val timeFmt = SimpleDateFormat("HH:mm", Locale.US)

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Env.seedTester(this)                  // รุ่นผู้ทดลอง: ตั้งค่า + คีย์มาให้แล้ว (ก่อนบอทเริ่ม)
        Ui.statusBar(this)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        content = FrameLayout(this)
        root.addView(content, Ui.lp(h = 0, weight = 1f))
        pages["home"] = buildHome()
        pages["chat"] = buildChat()
        pages["tools"] = buildTools()
        pages["profile"] = buildProfile()
        for (v in pages.values) content.addView(v, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        nav = buildNav()
        root.addView(nav)
        val top = FrameLayout(this)
        top.addView(Ui.centered(this, root))            // แท็บเล็ตแนวนอน: คอลัมน์กลางจอ (หน้าฟังเสียงยังเต็มจอ)
        listenView = buildListen()
        top.addView(listenView)
        setContentView(top)
        show(intent?.getStringExtra(EXTRA_TAB) ?: b?.getString(EXTRA_TAB) ?: "home")
        if (b == null && intent?.getStringExtra(EXTRA_TAB) == null) BootHud.maybeShow(this, top)   // เปิดแอปจากไอคอน → ฉากบูต JARVIS

        val prefs = getSharedPreferences("app", MODE_PRIVATE)
        if (!prefs.getBoolean("setup_seen", false)) {
            prefs.edit().putBoolean("setup_seen", true).apply()
            startActivity(Intent(this, SetupActivity::class.java))
        }
        BotService.start(this)
    }

    override fun onNewIntent(i: Intent?) {
        super.onNewIntent(i)
        i?.getStringExtra(EXTRA_TAB)?.let { show(it) }        // เปิดจากป๊อปอัป/ปุ่มลอย → ไปหน้าแชทต่อ
    }

    override fun onSaveInstanceState(out: Bundle) {
        super.onSaveInstanceState(out)
        out.putString(EXTRA_TAB, tab)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (listenView.visibility == View.VISIBLE) cancelListen()
        else if (tab != "home") show("home") else @Suppress("DEPRECATION") super.onBackPressed()
    }

    // ------------------------------------------------------------------ หน้า "กำลังฟัง…" (เต็มจอ)
    private lateinit var listenView: View
    private lateinit var listenMicHost: FrameLayout
    @Volatile private var listenCancelled = false
    @Volatile private var listenBusy = false

    private fun buildListen(): View {
        val a = this
        val page = FrameLayout(a).apply {
            visibility = View.GONE; isClickable = true          // กันแตะทะลุไปหน้าข้างหลัง
            clipChildren = false
            background = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(0xFF0A1030.toInt(), 0xFF070B1F.toInt(), 0xFF120E36.toInt()))
        }
        val bar = Ui.row(a).apply { setPadding(Ui.dp(a, 12), Ui.dp(a, 12), Ui.dp(a, 12), 0) }
        bar.addView(Ui.iconRes(a, R.drawable.ic_ui_back, "กลับ", 44) { cancelListen() }.apply { background = null })
        bar.addView(View(a), Ui.lp(0, weight = 1f))
        bar.addView(Ui.iconRes(a, R.drawable.ic_ui_close, "ยกเลิก", 44) { cancelListen() }.apply { background = null })
        page.addView(bar, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP))

        val mid = Ui.col(a, 0).apply { gravity = Gravity.CENTER_HORIZONTAL; clipChildren = false; clipToPadding = false }
        mid.addView(Ui.text(a, "กำลังฟัง…", 30f, true, Ui.TEXT).apply { gravity = Gravity.CENTER })
        val stage = Ui.row(a).apply { gravity = Gravity.CENTER; clipChildren = false; clipToPadding = false }
        stage.addView(SoundBars(a), LinearLayout.LayoutParams(0, Ui.dp(a, 120), 1f))
        listenMicHost = FrameLayout(a).apply { clipChildren = false; clipToPadding = false }
        val mic = TextView(a).apply {
            contentDescription = "กำลังฟัง แตะเพื่อยกเลิก"
            foreground = getDrawable(R.drawable.ic_ui_mic)?.let { android.graphics.drawable.InsetDrawable(it, Ui.dp(a, 34)) }
            background = Ui.neonCircle(a, Ui.CYAN)
            elevation = Ui.dpf(a, 14f)
            outlineAmbientShadowColor = Ui.CYAN; outlineSpotShadowColor = Ui.CYAN
            setOnClickListener { cancelListen() }
        }
        listenMicHost.addView(mic, FrameLayout.LayoutParams(Ui.dp(a, 120), Ui.dp(a, 120), Gravity.CENTER))
        stage.addView(listenMicHost, LinearLayout.LayoutParams(Ui.dp(a, 190), Ui.dp(a, 220)))
        stage.addView(SoundBars(a, mirror = true), LinearLayout.LayoutParams(0, Ui.dp(a, 120), 1f))
        mid.addView(stage, Ui.lpm(a, t = 24, b = 24))
        mid.addView(Ui.text(a, "พูดคำสั่งหรือคำถามได้เลย", 17f, false, Ui.SUB).apply { gravity = Gravity.CENTER })
        page.addView(mid, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER))
        return page
    }

    /** ปิดหน้าฟัง: ไมค์ยังฟังจนหมดรอบ แต่ทิ้งคำที่ได้ยิน (ไม่ส่งคำสั่ง) */
    private fun cancelListen() {
        listenCancelled = true
        setListening(false)
        Popups.snack(this, "ยกเลิกการฟังแล้ว")
    }

    /** สลับหน้า (หน้าแชทซ่อนแถบเมนูล่าง เหมือนภาพตัวอย่าง) */
    private fun show(name: String) {
        val t = if (name in pages) name else "home"
        tab = t
        for ((k, v) in pages) v.visibility = if (k == t) View.VISIBLE else View.GONE
        nav.visibility = if (t == "chat") View.GONE else View.VISIBLE
        for ((k, p) in navItems) {
            val on = k == t
            val col = if (on) Ui.P400 else Ui.SUB
            p.first.imageTintList = ColorStateList.valueOf(col)
            p.second.setTextColor(col)
            (p.first.parent as View).background = if (on) Ui.round(0x332563EB, Ui.dpf(this, 18f), 0x553B82F6, Ui.dp(this, 1)) else null
        }
        if (t == "chat") scroll.post { scroll.scrollTo(0, list.height) }
        if (t != "chat") hideKeyboard()
    }

    private fun hideKeyboard() {
        if (!::input.isInitialized) return
        (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).hideSoftInputFromWindow(input.windowToken, 0)
    }

    // ------------------------------------------------------------------ แถบเมนูล่าง
    private fun buildNav(): LinearLayout {
        val bar = Ui.row(this)
        bar.background = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(0xF2101833.toInt(), 0xFF0B1028.toInt()))
            .apply { cornerRadii = Ui.dpf(this@MainActivity, 24f).let { r -> floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f) }; setStroke(Ui.dp(this@MainActivity, 1), Ui.P200) }
        bar.setPadding(Ui.dp(this, 8), Ui.dp(this, 8), Ui.dp(this, 8), Ui.dp(this, 10))
        fun item(key: String, icon: Int, label: String, onTap: () -> Unit) {
            val c = Ui.col(this, 0).apply {
                gravity = Gravity.CENTER; isClickable = true
                setPadding(0, Ui.dp(this@MainActivity, 6), 0, Ui.dp(this@MainActivity, 6))
                contentDescription = label
                setOnClickListener { Fx.press(this); onTap() }
            }
            val iv = ImageView(this).apply { setImageResource(icon); imageTintList = ColorStateList.valueOf(Ui.SUB) }
            c.addView(iv, LinearLayout.LayoutParams(Ui.dp(this, 26), Ui.dp(this, 26)))
            val tv = Ui.text(this, label, 12.5f, false, Ui.SUB).apply { gravity = Gravity.CENTER }
            c.addView(tv, Ui.lpm(this, w = ViewGroup.LayoutParams.WRAP_CONTENT, t = 3))
            bar.addView(c, Ui.lp(0, weight = 1f).apply { marginStart = Ui.dp(this@MainActivity, 4); marginEnd = Ui.dp(this@MainActivity, 4) })
            navItems[key] = Pair(iv, tv)
        }
        item("home", R.drawable.ic_ui_home, "หน้าหลัก") { show("home") }
        item("history", R.drawable.ic_ui_history, "ประวัติ") { startActivity(Intent(this, ChatHistoryActivity::class.java)) }
        item("tools", R.drawable.ic_ui_grid, "เครื่องมือ") { show("tools") }
        item("profile", R.drawable.ic_ui_profile, "โปรไฟล์") { show("profile") }
        return bar
    }

    // ------------------------------------------------------------------ หน้าแรก
    private fun buildHome(): View {
        val a = this
        val sv = ScrollView(a).apply { isVerticalScrollBarEnabled = false; isFillViewport = true }
        val box = Ui.col(a, 0).apply { setPadding(Ui.dp(a, 18), Ui.dp(a, 14), Ui.dp(a, 18), Ui.dp(a, 18)) }
        sv.addView(box)

        // หัว: โลโก้คลื่นเสียง · JARVIS · ตั้งค่า
        val head = Ui.row(a)
        orb = ImageView(a).apply { setImageResource(R.drawable.ic_launcher); contentDescription = "JARVIS" }
        head.addView(orb, LinearLayout.LayoutParams(Ui.dp(a, 64), Ui.dp(a, 64)).apply { marginEnd = Ui.dp(a, 12) })
        val tt = Ui.col(a, 0)
        tt.addView(Ui.text(a, "JARVIS", 32f, true, Ui.TEXT).apply { includeFontPadding = false })
        tt.addView(Ui.text(a, "ผู้ช่วยอัจฉริยะส่วนตัว", 15f, false, Ui.SUB))
        head.addView(tt, Ui.lp(0, weight = 1f))
        if (!Env.tester(a)) head.addView(Ui.iconRes(a, R.drawable.ic_ui_settings, "ตั้งค่า", 46) {
            startActivity(Intent(a, SettingsActivity::class.java)) })
        box.addView(head)

        // สถานะ (พร้อม / กำลังคิด / ปิดอยู่)
        subtitle = Ui.text(a, "พร้อมรับคำสั่ง", 13f, false, Ui.OK).apply {
            maxLines = 2; gravity = Gravity.CENTER
            setPadding(Ui.dp(a, 12), Ui.dp(a, 4), Ui.dp(a, 12), Ui.dp(a, 4))
            background = Ui.round(0x22000000, Ui.dpf(a, 14f))
            setOnClickListener { show("profile") }
        }
        box.addView(subtitle, Ui.lpm(a, w = ViewGroup.LayoutParams.WRAP_CONTENT, t = 10).apply { gravity = Gravity.CENTER_HORIZONTAL })

        // มาสคอต
        // แกน arc reactor ขยับตามเสียงไมค์ (แทนมาสคอตเดิม) — แตะ = สั่งด้วยเสียง
        val mascot = ArcReactor(a, 190).apply {
            contentDescription = "JARVIS — แตะเพื่อสั่งด้วยเสียง"
            setOnClickListener { Fx.press(this); listenOnce() }
        }
        box.addView(mascot, LinearLayout.LayoutParams(Ui.dp(a, 200), Ui.dp(a, 200)).apply {
            gravity = Gravity.CENTER_HORIZONTAL; topMargin = Ui.dp(a, 6) })

        // แตะเพื่อพูด + ปุ่มไมค์เรืองแสง
        tapLabel = Ui.text(a, "แตะเพื่อพูด", 22f, true, Ui.TEXT).apply { gravity = Gravity.CENTER }
        box.addView(tapLabel, Ui.lpm(a, t = 4))
        homeMicHost = FrameLayout(a).apply { clipChildren = false; clipToPadding = false }
        homeMic = TextView(a).apply {
            text = ""; contentDescription = "แตะเพื่อพูด"
            foreground = getDrawable(R.drawable.ic_ui_mic)?.let { android.graphics.drawable.InsetDrawable(it, Ui.dp(a, 26)) }
            background = Ui.ripple(Ui.neonCircle(a), 0x555BE4FF)
            elevation = Ui.dpf(a, 10f)
            outlineAmbientShadowColor = Ui.CYAN; outlineSpotShadowColor = Ui.CYAN
            setOnClickListener { Fx.press(this); listenOnce() }
        }
        homeMicHost.addView(homeMic, FrameLayout.LayoutParams(Ui.dp(a, 96), Ui.dp(a, 96), Gravity.CENTER))
        box.addView(homeMicHost, LinearLayout.LayoutParams(Ui.dp(a, 150), Ui.dp(a, 130)).apply { gravity = Gravity.CENTER_HORIZONTAL })
        box.addView(Ui.text(a, "หรือพูด “จาร์วิส” เพื่อเริ่มใช้งาน", 15.5f, false, Ui.SUB).apply { gravity = Gravity.CENTER })

        // การ์ดฟีเจอร์ 3 × 2
        val cards = listOf(
            Triple(R.drawable.ic_ui_chat, "ถาม-ตอบ", Ui.CYAN) to { show("chat"); input.requestFocus(); Unit },
            Triple(R.drawable.ic_e_globe, "ค้นหาข้อมูล\nบนเว็บ", Ui.P400) to { prefill("ค้นหา ") },
            Triple(R.drawable.ic_ui_calendar, "ช่วยจัดการ\nตารางงาน", 0xFF29E6FF.toInt()) to { send("วันนี้มีนัดอะไรบ้าง") },
            Triple(R.drawable.ic_e_doc, "สรุป / แปล\nข้อความ", 0xFF5FDDFF.toInt()) to { prefill("สรุปข้อความนี้: ") },
            Triple(R.drawable.ic_e_image, "สร้างรูปภาพ\nด้วย AI", Ui.CYAN) to { prefill("วาดรูป ") },
            Triple(R.drawable.ic_e_box, "คำสั่งใช้งาน\nมือถือ", 0xFF67E8F9.toInt()) to { actions() },
        )
        box.addView(grid(cards, 3, 116), Ui.lpm(a, t = 22))

        // ลองพูดได้ เช่น
        val ex = Ui.col(a, 16).apply {
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(0xFF1A2454.toInt(), 0xFF141B40.toInt(), 0xFF1E1A4A.toInt()))
                .apply { cornerRadius = Ui.dpf(a, 22f); setStroke(Ui.dp(a, 1), Ui.GLOW) }
        }
        val exHead = Ui.row(a)
        exHead.addView(ImageView(a).apply { setImageResource(R.drawable.ic_ui_bulb); imageTintList = ColorStateList.valueOf(Ui.WARN) },
            LinearLayout.LayoutParams(Ui.dp(a, 26), Ui.dp(a, 26)).apply { marginEnd = Ui.dp(a, 10) })
        exHead.addView(Ui.text(a, "ลองพูดได้ เช่น", 18f, true, Ui.TEXT))
        ex.addView(exHead)
        for (s in listOf("จาร์วิส วันนี้อากาศเป็นยังไง" to "วันนี้อากาศเป็นยังไง",
                         "ช่วยสรุปข่าววันนี้ให้หน่อย" to "ช่วยสรุปข่าววันนี้ให้หน่อย",
                         "ตั้งนาฬิกาปลุกตอน 7 โมง" to "ตั้งนาฬิกาปลุกตอน 7 โมง")) {
            ex.addView(Ui.text(a, "“${s.first}”", 15.5f, false, 0xFFD5DCF7.toInt()).apply {
                setPadding(Ui.dp(a, 36), Ui.dp(a, 6), 0, Ui.dp(a, 4))
                isClickable = true; background = Ui.ripple(Ui.round(Color.TRANSPARENT, Ui.dpf(a, 10f)))
                setOnClickListener { Fx.press(this); send(s.second) }
            })
        }
        box.addView(ex, Ui.lpm(a, t = 16))
        return sv
    }

    /** ตารางการ์ด (ไอคอนสี + ชื่อ) แบบหน้าแรก / หน้าเครื่องมือ AI */
    private fun grid(items: List<Pair<Triple<Int, String, Int>, () -> Unit>>, cols: Int, hDp: Int): LinearLayout {
        val a = this
        val g = Ui.col(a, 0)
        var row: LinearLayout? = null
        items.forEachIndexed { i, (spec, fn) ->
            if (i % cols == 0) { row = Ui.row(a); g.addView(row, Ui.lpm(a, b = 10)) }
            val (icon, label, tint) = spec
            val c = Ui.col(a, 8).apply {
                gravity = Gravity.CENTER; background = Ui.glowCard(a, 20f); isClickable = true
                contentDescription = label.replace("\n", "")
                setOnClickListener { Fx.press(this); fn() }
            }
            c.addView(ImageView(a).apply { setImageResource(icon); imageTintList = ColorStateList.valueOf(tint) },
                LinearLayout.LayoutParams(Ui.dp(a, 38), Ui.dp(a, 38)))
            c.addView(Ui.text(a, label, 14.5f, false, Ui.TEXT).apply { gravity = Gravity.CENTER; maxLines = 2 }, Ui.lpm(a, w = ViewGroup.LayoutParams.WRAP_CONTENT, t = 8))
            row!!.addView(c, LinearLayout.LayoutParams(0, Ui.dp(a, hDp), 1f).apply {
                marginStart = Ui.dp(a, 5); marginEnd = Ui.dp(a, 5) })
        }
        val left = items.size % cols                       // แถวสุดท้ายไม่เต็ม → เติมช่องว่างให้การ์ดกว้างเท่ากัน
        if (left != 0) repeat(cols - left) { row!!.addView(View(a), LinearLayout.LayoutParams(0, 1, 1f).apply {
            marginStart = Ui.dp(a, 5); marginEnd = Ui.dp(a, 5) }) }
        return g
    }

    // ------------------------------------------------------------------ หน้าแชท
    private fun buildChat(): View {
        val a = this
        val page = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        // หัว: ← JARVIS ⋯
        val top = Ui.row(a)
        top.setPadding(Ui.dp(a, 12), Ui.dp(a, 10), Ui.dp(a, 12), Ui.dp(a, 6))
        top.addView(Ui.iconRes(a, R.drawable.ic_ui_back, "กลับ", 44) { show("home") }.apply {
            (layoutParams as LinearLayout.LayoutParams).marginStart = 0; background = null })
        top.addView(Ui.text(a, "JARVIS", 21f, true, Ui.TEXT).apply { gravity = Gravity.CENTER }, Ui.lp(0, weight = 1f))
        top.addView(Ui.iconRes(a, R.drawable.ic_ui_more, "เมนูเพิ่มเติม", 44) { menu() }.apply { background = null })
        page.addView(top)

        // คำสั่งด่วน: แตะ = ใส่คำขึ้นต้นในช่องพิมพ์ให้พิมพ์ต่อ / บางอันสั่งเลย
        val quick = Ui.row(a)
        quick.setPadding(Ui.dp(a, 12), 0, Ui.dp(a, 12), Ui.dp(a, 4))
        fun q(icon: Int, label: String, fill: String?, run: String? = null) {
            val c = Ui.chip(a, label) {
                if (run != null) { send(run); return@chip }
                prefill(fill ?: "")
            }
            getDrawable(icon)?.let { d ->
                val s = Ui.dp(a, 17); d.setBounds(0, 0, s, s)
                c.setCompoundDrawablesRelative(d, null, null, null)
                c.compoundDrawablePadding = Ui.dp(a, 6)
            }
            c.minHeight = Ui.dp(a, 38); c.gravity = Gravity.CENTER_VERTICAL
            quick.addView(c, Ui.lpm(a, w = ViewGroup.LayoutParams.WRAP_CONTENT, e = 8))
        }
        q(R.drawable.ic_ui_sun, "สรุปวันนี้", null, run = "สรุปวันนี้")
        q(R.drawable.ic_ui_routine, "รูทีน", null, run = "มีรูทีนอะไรบ้าง")
        q(R.drawable.ic_ui_alarm, "ปลุก", "ปลุก ")
        q(R.drawable.ic_ui_timer, "จับเวลา", "จับเวลา ")
        q(R.drawable.ic_ui_bell, "เตือน", "เตือนให้ ")
        q(R.drawable.ic_ui_chat, "ส่ง LINE", "ส่งไลน์หา ")
        q(R.drawable.ic_ui_music, "เปิดเพลง", "เปิดเพลง ")
        q(R.drawable.ic_ui_calendar, "นัดวันนี้", null, run = "วันนี้มีนัดอะไรบ้าง")
        page.addView(HorizontalScrollView(a).apply { isHorizontalScrollBarEnabled = false; addView(quick) })

        scroll = ScrollView(a).apply { isVerticalScrollBarEnabled = false; isFillViewport = true }
        list = Ui.col(a, 14)
        scroll.addView(list)
        page.addView(scroll, Ui.lp(h = 0, weight = 1f))

        // กำลังคิด… (จุดเด้ง)
        typing = Ui.row(a).apply { visibility = View.GONE; setPadding(Ui.dp(a, 22), 0, 0, Ui.dp(a, 6)) }
        val (dots, _) = Fx.typingDots(a)
        typing.addView(dots)
        typingText = Ui.text(a, "กำลังคิด…", 13f, false, Ui.SUB).apply { setPadding(Ui.dp(a, 6), 0, 0, 0) }
        typing.addView(typingText)
        page.addView(typing)

        page.addView(buildInput())
        return page
    }

    // ------------------------------------------------------------------ หน้าเครื่องมือ AI
    private fun buildTools(): View {
        val a = this
        val sv = ScrollView(a).apply { isVerticalScrollBarEnabled = false }
        val box = Ui.col(a, 0).apply { setPadding(Ui.dp(a, 16), Ui.dp(a, 14), Ui.dp(a, 16), Ui.dp(a, 18)) }
        sv.addView(box)
        box.addView(Ui.text(a, "เครื่องมือ AI", 22f, true, Ui.TEXT).apply { gravity = Gravity.CENTER }, Ui.lpm(a, b = 16))
        box.addView(grid(listOf(
            Triple(R.drawable.ic_e_camera, "ให้จาร์วิส\nดูผ่านกล้อง", 0xFF29E6FF.toInt()) to { send("ดูนี่หน่อย") },
            Triple(R.drawable.ic_e_doc, "สรุปเอกสาร", Ui.P400) to { pickFile() },
            Triple(R.drawable.ic_ui_translate, "แปลภาษา", 0xFF5FDDFF.toInt()) to { prefill("แปลเป็นภาษาอังกฤษ: ") },
            Triple(R.drawable.ic_ui_micline, "แปลงเสียง\nเป็นข้อความ", Ui.CYAN) to { pickFile() },
            Triple(R.drawable.ic_e_news, "ข่าววันนี้", 0xFFFDA4AF.toInt()) to { send("ข่าววันนี้") },
            Triple(R.drawable.ic_e_edit, "จดโน้ต", Ui.WARN) to { prefill("จดโน้ตว่า ") },
        ), 3, 112))

        box.addView(Ui.text(a, "ควบคุมเครื่อง", 17f, true, Ui.TEXT), Ui.lpm(a, t = 18, b = 6, s = 4))
        box.addView(buildQuick())
        box.addView(Ui.button(a, "✨ คำสั่งทั้งหมด") { actions() }, Ui.lpm(a, t = 16))
        box.addView(Ui.button(a, "🧰 เครื่องมือแบบละเอียด") { startActivity(Intent(a, ToolsActivity::class.java)) }, Ui.lpm(a, t = 8))
        return sv
    }

    // ------------------------------------------------------------------ หน้าโปรไฟล์
    private fun buildProfile(): View {
        val a = this
        val sv = ScrollView(a).apply { isVerticalScrollBarEnabled = false }
        val box = Ui.col(a, 0).apply { setPadding(Ui.dp(a, 16), Ui.dp(a, 14), Ui.dp(a, 16), Ui.dp(a, 18)) }
        sv.addView(box)
        box.addView(Ui.text(a, "โปรไฟล์", 22f, true, Ui.TEXT).apply { gravity = Gravity.CENTER }, Ui.lpm(a, b = 12))

        val card = Ui.col(a, 18).apply { gravity = Gravity.CENTER_HORIZONTAL; background = Ui.glowCard(a, 24f) }
        card.addView(ImageView(a).apply { setImageResource(R.drawable.ic_mascot) }, LinearLayout.LayoutParams(Ui.dp(a, 96), Ui.dp(a, 106)))
        card.addView(Ui.text(a, "JARVIS", 20f, true, Ui.TEXT), Ui.lpm(a, w = ViewGroup.LayoutParams.WRAP_CONTENT, t = 4))
        card.addView(Ui.text(a, "ผู้ช่วยอัจฉริยะส่วนตัว — รับคำสั่งเฉพาะเสียงของคุณ", 13.5f, false, Ui.SUB).apply { gravity = Gravity.CENTER })
        // เปิด/ปิดผู้ช่วย
        power = Ui.button(a, "", true) {
            val on = !Bridge.isEnabled()
            Bridge.setEnabled(on)
            Popups.snack(a, if (on) "▶️ เปิดผู้ช่วยแล้ว" else "⏸️ ปิดผู้ช่วยแล้ว (ไม่ฟังไมค์ ไม่ทำงานเบื้องหลัง)")
            refreshStatus()
        }
        card.addView(power, Ui.lpm(a, t = 14))
        box.addView(card)

        box.addView(Ui.text(a, "สถานะสิทธิ์ (แตะเพื่อตั้งค่า)", 14f, true, Ui.SUB), Ui.lpm(a, t = 16, b = 6, s = 4))
        chips = Ui.row(a)
        box.addView(HorizontalScrollView(a).apply { isHorizontalScrollBarEnabled = false; addView(chips) })

        fun row(icon: Int, label: String, fn: () -> Unit) {
            val r = Ui.row(a).apply {
                background = Ui.glowCard(a, 16f); isClickable = true
                setPadding(Ui.dp(a, 14), Ui.dp(a, 12), Ui.dp(a, 14), Ui.dp(a, 12))
                setOnClickListener { Fx.press(this); fn() }
            }
            r.addView(ImageView(a).apply { setImageResource(icon); imageTintList = ColorStateList.valueOf(Ui.P700) },
                LinearLayout.LayoutParams(Ui.dp(a, 24), Ui.dp(a, 24)).apply { marginEnd = Ui.dp(a, 12) })
            r.addView(Ui.text(a, label, 15.5f, false, Ui.TEXT), Ui.lp(0, weight = 1f))
            box.addView(r, Ui.lpm(a, t = 8))
        }
        box.addView(Ui.gap(a, 8))
        row(R.drawable.ic_ui_micline, "ลงทะเบียนเสียงใหม่") { enrollPanel(again = true) }
        row(R.drawable.ic_e_shield, "สิทธิ์ของผู้ช่วย") { startActivity(Intent(a, SetupActivity::class.java)) }
        if (!Env.tester(a)) row(R.drawable.ic_ui_settings, "ตั้งค่า") { startActivity(Intent(a, SettingsActivity::class.java)) }
        row(R.drawable.ic_e_sparkle, "ปุ่มลอย (คุยเหนือแอปอื่น)") { toggleFloaty() }
        row(R.drawable.ic_ui_chat, "ตอบกลับอัตโนมัติ") { startActivity(Intent(a, AutoReplyActivity::class.java)) }
        row(R.drawable.ic_e_doc, "บันทึกการทำงาน") { startActivity(Intent(a, LogActivity::class.java)) }
        row(R.drawable.ic_e_help, "JARVIS ทำอะไรได้บ้าง") { help() }
        return sv
    }

    // ------------------------------------------------------------------ แผงควบคุมเครื่อง (หน้าเครื่องมือ)
    private val tiles = LinkedHashMap<String, ImageView>()
    @Volatile private var torchOn = false

    private fun tile(parent: LinearLayout, emoji: String, label: String, kind: String? = null, onTap: () -> Unit) {
        val a = this
        val col = Ui.col(a, 0).apply { gravity = Gravity.CENTER_HORIZONTAL }
        val ic = Ui.iconTile(a, emoji, 54, Ui.TEXT, Ui.SURFACE).apply {
            background = Ui.round(Ui.SURFACE, Ui.dpf(a, 18f), Ui.P200, Ui.dp(a, 1))
            contentDescription = label; importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
            isClickable = true
            setOnClickListener { Fx.press(this); onTap() }
        }
        col.addView(ic, LinearLayout.LayoutParams(Ui.dp(a, 54), Ui.dp(a, 54)))
        col.addView(Ui.text(a, label, 11.5f, false, Ui.SUB).apply { gravity = Gravity.CENTER; maxLines = 1 }, Ui.lpm(a, t = 5))
        parent.addView(col, LinearLayout.LayoutParams(Ui.dp(a, 72), ViewGroup.LayoutParams.WRAP_CONTENT))
        if (kind != null) tiles[kind] = ic
    }

    private fun paintTile(v: ImageView, on: Boolean) {
        val r = Ui.dpf(this, 18f)
        v.background = if (on) Ui.grad(r, Ui.P500, Ui.PINK) else Ui.round(Ui.SURFACE, r, Ui.P200, Ui.dp(this, 1))
        v.imageTintList = ColorStateList.valueOf(if (on) Color.WHITE else Ui.TEXT)
    }

    private fun refreshTiles() {
        Thread {
            val st = tiles.keys.associateWith { k -> if (k == "torch") (if (torchOn) "1" else "0") else try { Bridge.sysState(k) } catch (_: Throwable) { "" } }
            runOnUiThread { for ((k, v) in tiles) paintTile(v, st[k] == "1") }
        }.start()
    }

    private fun toggle(kind: String, name: String) {
        Thread {
            val on = try { Bridge.sysState(kind) == "1" } catch (_: Throwable) { false }
            runOnUiThread { send((if (on) "ปิด " else "เปิด ") + name) }
        }.start()
    }

    private fun buildQuick(): View {
        val q = Ui.row(this)
        q.setPadding(0, Ui.dp(this, 4), Ui.dp(this, 10), Ui.dp(this, 4))
        tile(q, "📶", "Wi-Fi", "wifi") { toggle("wifi", "wifi") }
        tile(q, "🔷", "บลูทูธ", "bluetooth") { toggle("bluetooth", "บลูทูธ") }
        tile(q, "🔄", "หมุนจอ", "rotate") { toggle("rotate", "หมุนจออัตโนมัติ") }
        tile(q, "🌙", "ห้ามรบกวน", "dnd") { toggle("dnd", "ห้ามรบกวน") }
        tile(q, "🔦", "ไฟฉาย", "torch") { torchOn = !torchOn; send(if (torchOn) "เปิดไฟฉาย" else "ปิดไฟฉาย") }
        tile(q, "📍", "ตำแหน่ง", "location") { toggle("location", "ตำแหน่ง") }
        tile(q, "🔆", "สว่างขึ้น") { send("เพิ่มความสว่าง") }
        tile(q, "🔅", "มืดลง") { send("ลดความสว่าง") }
        tile(q, "🔊", "เสียงดัง") { send("เพิ่มเสียง") }
        tile(q, "🔉", "เสียงเบา") { send("ลดเสียง") }
        tile(q, "🔋", "แบต") { send("แบตเหลือเท่าไหร่") }
        tile(q, "🌤️", "อากาศ") { send("อากาศวันนี้") }
        tile(q, "🔔", "แจ้งเตือน") { send("มีแจ้งเตือนอะไรบ้าง") }
        tile(q, "📱", "อยู่หน้าไหน") { send("อยู่หน้าไหน") }
        return HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(q) }
    }

    // ------------------------------------------------------------------ ปุ่ม ➕ : ทุกเครื่องมือในแผ่นเดียว
    private fun pyTool(name: String, arg: String = "") {
        busy.incrementAndGet(); render()
        worker.execute {
            try {
                val r = App.py(this).getModule("android_main").callAttr("tool", name, arg).toString()
                if (r.isNotBlank()) ChatLog.add("bot", r)
            } catch (e: Throwable) { ChatLog.add("bot", "❗ ${e.message?.take(200)}") }
            finally { busy.decrementAndGet(); runOnUiThread { render() } }
        }
    }

    private fun t(emoji: String, label: String, fn: () -> Unit): Triple<String, String, () -> Unit> = Triple(emoji, label, fn)

    private fun actions() {
        val a = this
        Popups.panel(a, "✨", "ทำอะไรดี") { card, dlg ->
            val sv = ScrollView(a)
            val body = Ui.col(a, 0)
            sv.addView(body)
            fun section(t: String, items: List<Triple<String, String, () -> Unit>>) {
                body.addView(Ui.text(a, t, 13f, true, Ui.P600), Ui.lpm(a, t = 10, b = 4))
                var row: LinearLayout? = null
                items.forEachIndexed { i, (emo, lab, fn) ->
                    if (i % 4 == 0) { row = Ui.row(a); body.addView(row) }
                    tile(row!!, emo, lab) { dlg.dismiss(); fn() }
                }
            }
            section("🧭 สั่งแบบกดเลือก", listOf(
                t("🧭", "เลือกแอป→คำสั่ง") { CommandBuilder.open(a) { cmd -> send(cmd) } }))
            // เฉพาะที่ใช้ทุกวัน — ที่เหลือ (ศึกษาแอป, จำหน้า, ทดสอบแอป, ความสามารถใหม่ ฯลฯ) อยู่ใน "เครื่องมือทั้งหมด"
            section("✨ สร้าง / ค้นหา", listOf(
                t("🎨", "วาดรูป") { prefill("วาดรูป ") }, t("📊", "สไลด์") { prefill("ทำสไลด์เรื่อง ") },
                t("📄", "ไฟล์ Word") { prefill("สร้างเอกสารเรื่อง ") }, t("📝", "จดโน้ต") { prefill("จดโน้ตว่า ") },
                t("🔎", "ค้นเว็บ") { prefill("ค้นหา ") }, t("📰", "ข่าววันนี้") { send("ข่าววันนี้") },
                t("🌐", "แปลภาษา") { prefill("แปลเป็นภาษาอังกฤษ: ") }, t("📎", "สรุปไฟล์") { pickFile() }))
            section("💬 แชท", listOf(
                t("✉️", "ส่งข้อความ") { prefill("ส่งไลน์หา ") }, t("📬", "ใครทักมา") { send("ใครทักมาตอนไม่อยู่") },
                t("🌙", "ไม่อยู่") { send("ไม่อยู่นะ") }, t("👋", "กลับมาแล้ว") { send("กลับมาแล้ว") }))
            section("📱 แท็บเล็ต", listOf(
                t("🌗", "โหมดมืด") { Popups.choose(a, "🌗", "โหมดมืด", "", listOf("เปิด" to { send("เปิดโหมดมืด") }, "ปิด" to { send("ปิดโหมดมืด") })) },
                t("👁️", "ถนอมสายตา") { Popups.choose(a, "👁️", "ถนอมสายตา", "", listOf("เปิด" to { send("เปิดถนอมสายตา") }, "ปิด" to { send("ปิดถนอมสายตา") })) },
                t("🍃", "ประหยัดแบต") { Popups.choose(a, "🍃", "ประหยัดพลังงาน", "", listOf("เปิด" to { send("เปิดประหยัดพลังงาน") }, "ปิด" to { send("ปิดประหยัดพลังงาน") })) },
                t("📸", "แคปจอ") { send("แคปหน้าจอ") },
                t("ℹ️", "ข้อมูลเครื่อง") { send("ข้อมูลเครื่อง") }, t("💾", "พื้นที่") { send("พื้นที่เหลือเท่าไหร่") },
                t("🧹", "ล้างแรม") { send("ล้างแรม") }, t("⚙️", "หน้าตั้งค่า…") { prefill("เปิดหน้าตั้งค่า") }))
            section("📷 กล้อง", listOf(
                t("✋", "ถืออะไรอยู่") { send("ถืออะไรอยู่") }, t("🔭", "เห็นอะไรบ้าง") { send("เห็นอะไรบ้าง") }))
            section("🛠️ ระบบ", listOf(
                t("👂", "ฟังตลอด") { Popups.choose(a, "👂", "โหมดฟัง", "", listOf("เปิดฟังตลอด" to { send("ฟังตลอด") }, "ต้องเรียกชื่อ" to { send("ปิดฟังตลอด") })) },
                t("🩺", "ตรวจซ่อม") { send("ตรวจซ่อม") },
                t("🧰", "เครื่องมือทั้งหมด") { startActivity(Intent(a, ToolsActivity::class.java)) }))
            card.addView(sv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, (resources.displayMetrics.heightPixels * 0.55).toInt()))
            card.addView(Ui.button(a, "ปิด") { dlg.dismiss() }, Ui.lpm(a, t = 8))
        }
    }

    /** เมนู ⋯ ในหน้าแชท — เฉพาะเรื่องแชท (การตั้งค่าอื่นอยู่หน้าโปรไฟล์) */
    private fun menu() {
        Popups.choose(this, "⋯", "เมนู", "", listOf(
            "📜 ประวัติแชท" to { startActivity(Intent(this, ChatHistoryActivity::class.java)) },
            "🗑️ ล้างหน้าแชท" to {
                Popups.choose(this, "🗑️", "ล้างหน้าแชท?", "ลบข้อความบนหน้านี้ (ความจำของผู้ช่วยยังอยู่)",
                    listOf("ล้างเลย" to { ChatLog.clearAll() }, "ยกเลิก" to {}))
            },
            "👤 ไปหน้าโปรไฟล์ / ตั้งค่า" to { show("profile") },
            "📋 ทำอะไรได้บ้าง" to { help() }))
    }

    private fun toggleFloaty() {
        if (Floaty.enabled(this)) {
            Floaty.setEnabled(this, false); Popups.snack(this, "ปิดปุ่มลอยแล้ว"); return
        }
        if (!Floaty.allowed(this)) {
            Popups.snack(this, "อนุญาต \"แสดงเหนือแอปอื่น\" ให้ผู้ช่วยก่อน แล้วกดเปิดอีกครั้ง")
            startActivity(Intent(android.provider.Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                android.net.Uri.parse("package:$packageName")))
            return
        }
        Floaty.setEnabled(this, true); Floaty.pause()
        Popups.snack(this, "🫧 เปิดปุ่มลอยแล้ว — ออกไปแอปอื่นจะเห็นปุ่ม 🤖 แตะเพื่อพิมพ์คุย/ปิดเปิดไมค์")
    }

    /** ช่องพิมพ์แบบภาพตัวอย่าง: [➕ 📎 พิมพ์ข้อความ…] (🎤) — มีข้อความแล้วปุ่มกลมกลายเป็นปุ่มส่ง */
    private fun buildInput(): View {
        val a = this
        val bar = Ui.row(a)
        bar.setPadding(Ui.dp(a, 12), Ui.dp(a, 6), Ui.dp(a, 12), Ui.dp(a, 14))

        val pill = Ui.row(a)
        pill.background = Ui.round(Ui.SURFACE2, Ui.dpf(a, 28f), Ui.P200, Ui.dp(a, 1))
        pill.setPadding(Ui.dp(a, 6), Ui.dp(a, 4), Ui.dp(a, 14), Ui.dp(a, 4))
        fun small(icon: Int, desc: String, fn: () -> Unit) = TextView(a).apply {
            text = ""; contentDescription = desc
            foreground = getDrawable(icon)?.let { d -> d.setTint(Ui.SUB); android.graphics.drawable.InsetDrawable(d, Ui.dp(a, 9)) }
            setOnClickListener { Fx.press(this); fn() }
        }
        pill.addView(small(R.drawable.ic_e_plus, "คำสั่งเพิ่มเติม") { actions() }, LinearLayout.LayoutParams(Ui.dp(a, 40), Ui.dp(a, 44)))
        pill.addView(small(R.drawable.ic_e_clip, "แนบไฟล์") { pickFile() }, LinearLayout.LayoutParams(Ui.dp(a, 40), Ui.dp(a, 44)))
        input = EditText(a).apply {
            hint = "พิมพ์ข้อความ…"
            setHintTextColor(Ui.HINT); setTextColor(Ui.TEXT); textSize = 15.5f
            background = null; maxLines = 4
            imeOptions = EditorInfo.IME_ACTION_SEND
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
        }
        pill.addView(input, Ui.lp(0, weight = 1f))
        bar.addView(pill, Ui.lp(0, weight = 1f).apply { marginEnd = Ui.dp(a, 8) })

        micHost = FrameLayout(a).apply { clipChildren = false; clipToPadding = false }
        micBtn = TextView(a).apply {
            text = ""; gravity = Gravity.CENTER; contentDescription = "กดเพื่อพูด"
            background = Ui.ripple(Ui.oval(Ui.P500, Ui.PINK), 0x55FFFFFF)
            elevation = Ui.dpf(a, 6f)
            setOnClickListener {
                Fx.press(this)
                val t = input.text.toString().trim()
                if (t.isNotEmpty()) { input.setText(""); send(t) } else listenOnce()
            }
        }
        fun paintAction() {
            val hasText = input.text.isNotBlank()
            micBtn.foreground = getDrawable(if (hasText) R.drawable.ic_ui_send else R.drawable.ic_ui_mic)
                ?.let { android.graphics.drawable.InsetDrawable(it, Ui.dp(a, if (hasText) 13 else 14)) }
            micBtn.contentDescription = if (hasText) "ส่ง" else "กดเพื่อพูด"
        }
        paintAction()
        input.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(e: Editable?) { paintAction() }
            override fun beforeTextChanged(s: CharSequence?, st: Int, c: Int, af: Int) {}
            override fun onTextChanged(s: CharSequence?, st: Int, bb: Int, c: Int) {}
        })
        input.setOnEditorActionListener { _, id, _ ->
            if (id == EditorInfo.IME_ACTION_SEND) { micBtn.performClick(); true } else false
        }
        // คีย์บอร์ดจริง (Smart Keyboard ของ MatePad): Enter = ส่ง · Shift+Enter = ขึ้นบรรทัดใหม่
        // คีย์บอร์ดบนจอทำงานเหมือนเดิม (ไม่ใช่ปุ่มจากอุปกรณ์จริง)
        input.setOnKeyListener { _, code, ev ->
            val enter = code == android.view.KeyEvent.KEYCODE_ENTER || code == android.view.KeyEvent.KEYCODE_NUMPAD_ENTER
            if (!enter || ev.isShiftPressed || ev.deviceId == android.view.KeyCharacterMap.VIRTUAL_KEYBOARD) return@setOnKeyListener false
            if (ev.action == android.view.KeyEvent.ACTION_UP && input.text.isNotBlank()) micBtn.performClick()
            true
        }
        micHost.addView(micBtn, FrameLayout.LayoutParams(Ui.dp(a, 52), Ui.dp(a, 52), Gravity.CENTER))
        bar.addView(micHost, LinearLayout.LayoutParams(Ui.dp(a, 58), Ui.dp(a, 58)))
        return bar
    }

    // ------------------------------------------------------------------ วงจรชีวิต
    override fun onResume() {
        super.onResume()
        visible = true
        current = this
        ChatLog.listen(listener)
        rendered.clear()
        list.removeAllViews()
        render()
        BotService.start(this)                // ยืนยันบริการเบื้องหน้า (ให้ไมค์ทำงานตอนแอปเปิดอยู่)
        // ไมค์ที่ระบบพักไว้ตอนบริการถูกเปิดจากเบื้องหลัง (Android 12+) → แอปขึ้นจอแล้ว เปิดตัวอัดเสียงใหม่ให้ฟังต่อ
        worker.execute { try { App.py(this).getModule("android_main").callAttr("app_foreground") } catch (_: Throwable) {} }
        Floaty.pause()                       // อยู่ในแอปเอง → ซ่อนปุ่มลอย
        refreshTiles()
        // ไม่ตรวจอัปเดตจาก GitHub เองแล้ว (เอากล่อง "อัปเดตแอป" ออกตามที่ผู้ใช้ขอ — ติดตั้ง APK ใหม่ทับเองได้)
        list.postDelayed({
            if (!visible || isFinishing || isDestroyed) return@postDelayed
            if (crashDlg?.isShowing == true) return@postDelayed
            crashDlg = try { CrashReport.showIfAny(this) { crashDlg = null; if (visible) checkVoiceGate() } } catch (_: Exception) { null }
            if (crashDlg == null) checkVoiceGate()        // ยังไม่ลงทะเบียนเสียง → บังคับลงทะเบียนก่อน
        }, 700)
    }

    // ------------------------------------------------------------------ ลงทะเบียนเสียงก่อนใช้งาน
    private var gate: Dialog? = null
    private var crashDlg: Dialog? = null
    @Volatile private var enrolling = false
    private var enrollStarted = 0L

    private fun voiceEnrolled() = java.io.File(filesDir, "data/voiceprint.json").exists()
    /** เคยลงทะเบียนเสียงด้วยไมค์อีกโหมดไว้ (เพิ่งเปลี่ยนโหมดไมค์) */
    private fun micChanged() = listOf("raw", "clean1").any { java.io.File(filesDir, "data/voiceprint.$it.json").exists() }
    private fun gateOn() = (Env.load(this)["REQUIRE_VOICE_ENROLL"] ?: "1").trim().lowercase() !in setOf("0", "false", "off", "no")

    /** ยังไม่มีลายเสียง → แสดงหน้าบังคับลงทะเบียน (ปิดไม่ได้ จนกว่าจะลงทะเบียนสำเร็จ หรือออกจากแอป) */
    private fun checkVoiceGate() {
        if (isFinishing || isDestroyed || !gateOn()) return
        if (voiceEnrolled()) {
            if (enrolling) { enrolling = false; Popups.snack(this, "✅ ลงทะเบียนเสียงเรียบร้อย เริ่มใช้งานได้เลย") }
            gate?.dismiss(); gate = null
            return
        }
        if (enrolling && System.currentTimeMillis() - enrollStarted < 150_000) return   // กำลังพูดตามประโยคอยู่
        enrolling = false
        if (gate?.isShowing == true) return
        gate = enrollPanel(again = false)
    }

    /** หน้าลงทะเบียนเสียง · again = ลงทะเบียนใหม่จากเมนู (มีลายเสียงอยู่แล้ว ปิดได้) */
    private fun enrollPanel(again: Boolean): Dialog {
        val a = this
        return Popups.panel(a, "🎙️", if (again) "ลงทะเบียนเสียงใหม่" else "ลงทะเบียนเสียงก่อนใช้งาน") { card, d ->
            card.addView(Ui.text(a, "ผู้ช่วยจะรับคำสั่งเฉพาะเสียงของคุณเท่านั้น\n" +
                "กดเริ่ม แล้วพูดตามประโยคที่ขึ้นบนจอ 6 ประโยค ด้วยเสียงปกติ ในที่เงียบ (ประมาณ 1 นาที)" +
                (if (again) "\nลายเสียงเดิมจะถูกแทนที่เมื่อลงทะเบียนสำเร็จ" else "") +
                (if (!again && micChanged()) "\n\n🎙️ ปรับไมค์ให้ชัดขึ้นแล้ว (ตัดเสียงรบกวน + พูดแทรกได้) — ลายเสียงเดิมใช้กับไมค์ใหม่ไม่ได้ ลงทะเบียนใหม่ครั้งเดียว" else ""),
                15f, false, Ui.TEXT).apply { gravity = Gravity.CENTER }, Ui.lpm(a, b = 14))
            card.addView(Ui.button(a, "🎙️ เริ่มลงทะเบียนเสียง", true) {
                d.dismiss()
                show("chat")                                   // ประโยคให้พูดตามขึ้นในหน้าแชท
                if (!again) startEnroll()
                else if (!Bridge.micAllowed()) requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 8)
                else { Popups.snack(a, "🎙️ พูดตามประโยคที่ขึ้นในแชททีละประโยค"); pyTool("voice_enroll") }
            }, Ui.lpm(a, b = 8))
            if (again) card.addView(Ui.button(a, "ยกเลิก") { d.dismiss() })
            else card.addView(Ui.button(a, "ออกจากแอป") { d.dismiss(); finish() })
        }.apply { if (!again) { setCancelable(false); setCanceledOnTouchOutside(false) } }
    }

    private fun startEnroll() {
        if (!Bridge.micAllowed()) {
            requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 7); return
        }
        enrolling = true
        enrollStarted = System.currentTimeMillis()
        Popups.snack(this, "🎙️ พูดตามประโยคที่ขึ้นในแชททีละประโยค")
        pyTool("voice_enroll")
        list.postDelayed({ if (visible && !isFinishing) checkVoiceGate() }, 151_000)
    }

    /** ระหว่างลงทะเบียน: สำเร็จ → ปิดหน้าบังคับ · ล้มเหลว (ข้อความ ❌) → ให้ลองใหม่ */
    private fun onEnrollProgress() {
        if (voiceEnrolled()) { checkVoiceGate(); return }
        val last = ChatLog.items.lastOrNull() ?: return
        if (last.role == "bot" && last.text.startsWith("❌") && last.time >= enrollStarted) {
            enrolling = false
            Popups.snack(this, "ลงทะเบียนไม่สำเร็จ ลองอีกครั้งในที่เงียบ")
            checkVoiceGate()
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 8 && Bridge.micAllowed()) { Popups.snack(this, "🎙️ พูดตามประโยคที่ขึ้นในแชททีละประโยค"); pyTool("voice_enroll") }
        if (requestCode == 7) {
            if (Bridge.micAllowed()) startEnroll()
            else { Popups.snack(this, "ต้องอนุญาตไมโครโฟนก่อนลงทะเบียนเสียง"); checkVoiceGate() }
        }
    }

    override fun onPause() {
        ChatLog.unlisten(listener)
        visible = false
        current = null
        if (Floaty.enabled(this)) Floaty.resume(this)     // ออกไปแอปอื่น → แสดงปุ่มลอย
        super.onPause()
    }

    // ------------------------------------------------------------------ แสดงผล
    private fun refreshStatus() {
        val s = try { JSONObject(Bridge.status()) } catch (_: Exception) { return }
        chips.removeAllViews()
        fun chip(k: String, name: String) {
            val ok = s.optBoolean(k)
            val c = Ui.chip(this, (if (ok) "✓ " else "! ") + name, false) { startActivity(Intent(this, SetupActivity::class.java)) }
            c.setTextColor(if (ok) Ui.OK else Ui.WARN)
            c.background = if (ok) Ui.round(Ui.OK_BG, Ui.dpf(this, 20f), 0x5534D399, Ui.dp(this, 1))
                           else Ui.round(Ui.WARN_BG, Ui.dpf(this, 20f), 0x66FBBF24, Ui.dp(this, 1))
            chips.addView(c, Ui.lpm(this, w = ViewGroup.LayoutParams.WRAP_CONTENT, e = 8))
        }
        chip("bot", "บอท"); chip("a11y", "คุมจอ"); chip("notif", "แจ้งเตือน"); chip("mic", "ไมค์")
        val mood = listOf(ChatLog.moodTitle, ChatLog.moodText).filter { it.isNotBlank() }.joinToString(" · ")
        val on = Bridge.isEnabled()
        power.text = if (on) "⏸ ปิดผู้ช่วยชั่วคราว" else "▶ เปิดผู้ช่วย"
        subtitle.setTextColor(if (on) Ui.OK else Ui.SUB)
        orb.alpha = if (on) 1f else 0.45f
        subtitle.text = "● " + Ui.clean(when {
            !on -> "ปิดอยู่ — แตะเพื่อเปิดในหน้าโปรไฟล์"
            mood.isNotEmpty() -> mood
            !s.optBoolean("a11y") -> "ยังไม่ได้เปิดสิทธิ์คุมจอ — แตะเพื่อตั้งค่า"
            else -> "พร้อมรับคำสั่ง"
        })
    }

    private fun welcome(): View {
        val c = Ui.col(this, 20)
        c.gravity = Gravity.CENTER_HORIZONTAL
        val o = ImageView(this).apply { setImageResource(R.drawable.ic_mascot) }
        c.addView(o, LinearLayout.LayoutParams(Ui.dp(this, 120), Ui.dp(this, 132)).apply { bottomMargin = Ui.dp(this@MainActivity, 8) })
        Fx.breathe(o, 1.04f, 2000)
        c.addView(Ui.text(this, "สวัสดีครับ มีอะไรให้ช่วยไหม", 19f, true, Ui.TEXT).apply { gravity = Gravity.CENTER })
        c.addView(Ui.text(this, "พิมพ์ กดปุ่มไมค์ พูดว่า \"จาร์วิส\" หรือสั่งผ่าน Telegram ก็ได้\nลองแตะปุ่มลัดด้านบนดูได้เลย", 14f, false, Ui.SUB)
            .apply { gravity = Gravity.CENTER }, Ui.lpm(this, t = 6))
        c.layoutParams = Ui.lpm(this, t = 20, s = 12, e = 12)
        return c
    }

    private fun imageBubble(m: ChatLog.Msg, path: String, user: Boolean): View {
        val a = this
        val wrap = Ui.col(a, 0)
        val iv = ImageView(a).apply {
            adjustViewBounds = true
            scaleType = ImageView.ScaleType.FIT_CENTER
            try {
                val o = android.graphics.BitmapFactory.Options().apply { inSampleSize = 2 }
                setImageBitmap(android.graphics.BitmapFactory.decodeFile(path, o))
            } catch (_: Throwable) {}
            clipToOutline = true
            background = Ui.round(Ui.P100, Ui.dpf(a, 18f))
            setOnClickListener {                                   // แตะเพื่อเปิดดูรูปเต็มในแกลเลอรี
                Thread { Bridge.openFile(path, "image/*") }.start()
            }
        }
        val w = (Ui.contentW(this) * 0.55).toInt()
        wrap.addView(iv, LinearLayout.LayoutParams(w, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            gravity = if (user) Gravity.END else Gravity.START; if (!user) marginStart = Ui.dp(a, 46)
        })
        val rest = m.text.substringAfter("\n", "").trim()
        if (rest.isNotEmpty()) wrap.addView(Ui.text(a, rest, 14.5f, false, Ui.TEXT).apply {
            gravity = if (user) Gravity.END else Gravity.START
        }, Ui.lpm(a, t = 4))
        wrap.layoutParams = Ui.lpm(a, t = 10)
        return wrap
    }

    /** แถว 👍 👎 · คัดลอก ใต้คำตอบของผู้ช่วย */
    private fun feedbackRow(m: ChatLog.Msg): View {
        val a = this
        val r = Ui.row(a)
        r.setPadding(Ui.dp(a, 52), Ui.dp(a, 4), Ui.dp(a, 4), 0)
        fun btn(icon: Int, desc: String, fn: (ImageView) -> Unit) = ImageView(a).apply {
            setImageResource(icon); contentDescription = desc
            imageTintList = ColorStateList.valueOf(Ui.SUB)
            setPadding(Ui.dp(a, 6), Ui.dp(a, 6), Ui.dp(a, 6), Ui.dp(a, 6))
            background = Ui.ripple(Ui.round(Color.TRANSPARENT, Ui.dpf(a, 12f)))
            setOnClickListener { Fx.press(this); fn(this) }
        }
        val like = btn(R.drawable.ic_ui_like, "คำตอบนี้ดี") { v -> rate(m, true, v) }
        val dislike = btn(R.drawable.ic_ui_dislike, "คำตอบนี้ไม่ดี") { v -> rate(m, false, v) }
        r.addView(like, LinearLayout.LayoutParams(Ui.dp(a, 34), Ui.dp(a, 34)))
        r.addView(dislike, LinearLayout.LayoutParams(Ui.dp(a, 34), Ui.dp(a, 34)).apply { marginStart = Ui.dp(a, 6) })
        r.addView(View(a), Ui.lp(0, weight = 1f))
        r.addView(btn(R.drawable.ic_ui_copy, "คัดลอก") { copy(m.text) }, LinearLayout.LayoutParams(Ui.dp(a, 34), Ui.dp(a, 34)))
        return r
    }

    private fun rate(m: ChatLog.Msg, good: Boolean, v: ImageView) {
        v.imageTintList = ColorStateList.valueOf(if (good) Ui.P400 else Ui.BAD)
        Bridge.log("feedback ${if (good) "👍" else "👎"} ${m.text.take(120).replace("\n", " ")}")
        Popups.snack(this, if (good) "ขอบคุณครับ 👍" else "ขอบคุณครับ จะปรับปรุงให้ดีขึ้น")
    }

    private fun copy(text: String) {
        (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("chat", text))
        Popups.snack(this, "📋 คัดลอกแล้ว")
    }

    private fun bubble(m: ChatLog.Msg): View {
        val a = this
        if (m.role == "status") {
            val t = Ui.text(a, m.text, 12.5f, false, Ui.P600).apply {
                background = Ui.round(Ui.P100, Ui.dpf(a, 14f))
                setPadding(Ui.dp(a, 12), Ui.dp(a, 5), Ui.dp(a, 12), Ui.dp(a, 5))
            }
            t.layoutParams = Ui.lpm(a, w = ViewGroup.LayoutParams.WRAP_CONTENT, t = 8).apply { gravity = Gravity.CENTER_HORIZONTAL }
            return t
        }
        val user = m.role == "user"
        val img = Regex("^🖼️ (/\\S+\\.(?:jpg|jpeg|png|webp))", RegexOption.IGNORE_CASE).find(m.text)?.groupValues?.get(1)
        if (img != null && java.io.File(img).exists()) return imageBubble(m, img, user)
        val r = Ui.dpf(a, 20f); val s = Ui.dpf(a, 6f)
        val tv = Ui.text(a, m.text, 15.5f, false, if (user) Color.WHITE else Ui.TEXT, keepEmoji = true).apply {
            setPadding(Ui.dp(a, 16), Ui.dp(a, 11), Ui.dp(a, 16), Ui.dp(a, 11))
            setTextIsSelectable(false)
            background = if (user)
                GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, intArrayOf(0xFF2563EB.toInt(), Ui.P500)).apply { cornerRadii = floatArrayOf(r, r, r, r, s, s, r, r) }
            else Ui.corners(Ui.SURFACE2, s, r, r, r).apply { setStroke(Ui.dp(a, 1), Ui.P200) }
            elevation = Ui.dpf(a, if (user) 3f else 1.5f)
            setOnLongClickListener { copy(m.text); true }
        }
        val wrap = Ui.col(a, 0)
        val line = Ui.row(a)
        line.gravity = if (user) Gravity.END else Gravity.START or Gravity.TOP
        if (!user) {
            val av = ImageView(a).apply {
                setImageResource(R.drawable.ic_mascot)                     // รูปผู้ช่วย = มาสคอต
                scaleType = ImageView.ScaleType.FIT_CENTER
            }
            line.addView(av, LinearLayout.LayoutParams(Ui.dp(a, 40), Ui.dp(a, 44)).apply { marginEnd = Ui.dp(a, 8) })
        }
        val maxW = (Ui.contentW(this) * 0.78).toInt()
        tv.maxWidth = maxW
        line.addView(tv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        wrap.addView(line, Ui.lp())
        if (!user && m.role == "bot") wrap.addView(feedbackRow(m), Ui.lp())
        wrap.addView(Ui.text(a, timeFmt.format(Date(m.time)), 10.5f, false, Ui.HINT).apply {
            gravity = if (user) Gravity.END else Gravity.START
            setPadding(if (user) 0 else Ui.dp(a, 52), Ui.dp(a, 2), Ui.dp(a, 4), 0)
        }, Ui.lp())
        wrap.layoutParams = Ui.lpm(a, t = 10)
        return wrap
    }

    private fun render() {
        val items = ChatLog.items.toList()
        if (items.isEmpty()) {
            if (rendered.isNotEmpty() || list.childCount == 0) { list.removeAllViews(); rendered.clear(); list.addView(welcome()) }
        } else {
            if (rendered.isEmpty()) list.removeAllViews()          // เอาการ์ดต้อนรับออก
            var common = 0
            while (common < rendered.size && common < items.size && rendered[common] === items[common]) common++
            while (rendered.size > common) {
                list.removeViewAt(list.childCount - 1); rendered.removeAt(rendered.size - 1)
            }
            for (i in common until items.size) {
                val v = bubble(items[i])
                list.addView(v)
                rendered.add(items[i])
                if (i >= items.size - 3) Fx.enter(v, items[i].role == "user")
            }
        }
        val last = items.lastOrNull()
        val thinking = busy.get() > 0 || ChatLog.moodTitle.isNotBlank()
        typing.visibility = if (thinking) View.VISIBLE else View.GONE
        typingText.text = when {
            ChatLog.moodTitle.isNotBlank() -> ChatLog.moodTitle
            last?.role == "status" -> last?.text?.take(60) ?: ""
            else -> "กำลังคิด…"
        }
        scroll.post { scroll.smoothScrollTo(0, list.height) }
        renderPrompts()
        refreshStatus()
    }

    /** คำถาม/ขออนุญาต → ป๊อปอัปแผ่นเด้ง */
    private fun renderPrompts() {
        val ids = ChatLog.prompts.map { it.id }.toSet()
        for (id in dialogs.keys.toList()) if (id !in ids) { dialogs.remove(id)?.let { if (it.isShowing) it.dismiss() } }
        for (p in ChatLog.prompts) {
            if (dialogs.containsKey(p.id) || isFinishing) continue
            dialogs[p.id] = if (p.kind == "confirm") Popups.confirm(this, p.id, p.text) else Popups.ask(this, p.id, p.text)
        }
    }

    // ------------------------------------------------------------------ การกระทำ
    // ---------------------------------------------------------------- แนบไฟล์ (รูป/เสียง/วิดีโอ/เอกสาร) ให้วิเคราะห์
    private fun pickFile() {
        if (!Bridge.isEnabled()) { Popups.snack(this, "⏸️ ผู้ช่วยปิดอยู่ — เปิดได้ที่หน้าโปรไฟล์"); return }
        // รับทุกประเภท (รูป เสียง วิดีโอ PDF Word Excel PowerPoint ข้อความ) — บางแอปไฟล์ส่งชนิดเป็น octet-stream
        val i = Intent(Intent.ACTION_GET_CONTENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE)
        try { startActivityForResult(Intent.createChooser(i, "เลือกไฟล์ให้ผู้ช่วยดู"), 77) }
        catch (_: Exception) { Popups.snack(this, "เปิดตัวเลือกไฟล์ไม่ได้") }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        if (req != 77 || res != RESULT_OK) return
        val uri = data?.data ?: return
        val mime = contentResolver.getType(uri) ?: "application/octet-stream"
        var name = "file"
        try {
            val c = contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)
            if (c != null) {
                if (c.moveToFirst()) name = c.getString(0) ?: name
                c.close()
            }
        } catch (_: Exception) {}
        show("chat")
        val caption = input.text.toString().trim()
        input.setText("")
        val dir = java.io.File(filesDir, "data/inbox").apply { mkdirs() }
        val out = java.io.File(dir, System.currentTimeMillis().toString() + "_" + name.replace(Regex("[^\\w.\\-ก-๙]"), "_"))
        ChatLog.add("user", (if (mime.startsWith("image/")) "🖼️ ${out.absolutePath}" else "📎 $name") + (if (caption.isNotEmpty()) "\n$caption" else ""))
        busy.incrementAndGet(); render()
        worker.execute {
            try {
                contentResolver.openInputStream(uri)?.use { inp -> out.outputStream().use { inp.copyTo(it) } }
                val reply = App.py(this).getModule("android_main").callAttr("chat_file", out.absolutePath, mime, caption).toString()
                if (reply.isNotBlank()) ChatLog.add("bot", reply)
            } catch (e: Throwable) {
                ChatLog.add("bot", "❗ อ่านไฟล์ไม่ได้: ${e.message?.take(200)}")
            } finally {
                busy.decrementAndGet(); runOnUiThread { render() }
            }
        }
    }

    private fun prefill(t: String) {
        show("chat")
        input.setText(t); input.setSelection(t.length); input.requestFocus()
        val imm = getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager
        imm.showSoftInput(input, 0)
    }

    private fun send(text: String, voice: Boolean = false) {
        if (!Bridge.isEnabled()) {
            Popups.snack(this, "⏸️ ผู้ช่วยปิดอยู่ — เปิดได้ที่หน้าโปรไฟล์"); return
        }
        show("chat")                                           // ดูคำตอบในหน้าแชท
        ChatLog.add("user", text)
        busy.incrementAndGet(); render()
        worker.execute {
            try {
                val reply = App.py(this).getModule("android_main").callAttr("chat", text, voice).toString()
                if (reply.isNotBlank()) ChatLog.add("bot", reply)
            } catch (e: Throwable) {
                ChatLog.add("bot", "❗ ผิดพลาด: ${e.message?.take(300)}")
            } finally {
                busy.decrementAndGet()
                runOnUiThread { render(); refreshTiles() }
            }
        }
    }

    private fun setListening(on: Boolean) {
        micAnims.forEach { it.cancel() }
        if (on) {                                              // หน้าเต็มจอ "กำลังฟัง…" แบบภาพตัวอย่าง
            hideKeyboard()
            listenView.alpha = 0f; listenView.visibility = View.VISIBLE
            listenView.animate().alpha(1f).setDuration(180).start()
        } else if (listenView.visibility == View.VISIBLE) {
            listenView.animate().alpha(0f).setDuration(160).withEndAction { listenView.visibility = View.GONE }.start()
        }
        micAnims = if (on) Fx.ripples(listenMicHost, this, 120) else emptyList()
        homeMic.background = Ui.ripple(Ui.neonCircle(this, if (on) Ui.PINK else Ui.CYAN), 0x555BE4FF)
        tapLabel.text = if (on) "กำลังฟัง…" else "แตะเพื่อพูด"
        micBtn.background = Ui.ripple(Ui.oval(if (on) Ui.BAD else Ui.P500, if (on) Ui.BAD else Ui.PINK), 0x55FFFFFF)   // แดง = กำลังฟัง
        if (on) ChatLog.setMood("🎙️ กำลังฟัง…", "พูดคำสั่งหรือคำถามได้เลย", true) else if (ChatLog.moodTitle.startsWith("🎙️")) ChatLog.setMood("", "", false)
    }

    private fun listenOnce() {
        if (!Bridge.isEnabled()) { Popups.snack(this, "⏸️ ผู้ช่วยปิดอยู่ — เปิดได้ที่หน้าโปรไฟล์"); return }
        if (!Bridge.micAllowed()) {
            requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 5); return
        }
        if (listenBusy) { Popups.snack(this, "รอไมค์รอบก่อนจบสักครู่…"); return }
        listenBusy = true
        listenCancelled = false
        setListening(true)
        Thread {
            var err: String? = null
            val heard = try {
                App.py(this).getModule("android_main").callAttr("listen_once").toString()
            } catch (e: Throwable) {
                err = e.message?.substringAfterLast("Error: ")?.take(220); ""
            }
            listenBusy = false
            runOnUiThread {
                if (listenCancelled) { listenCancelled = false; return@runOnUiThread }   // กดยกเลิกไปแล้ว
                setListening(false)
                when {
                    heard.isNotBlank() -> send(heard, voice = true)   // มาจากเสียง → ถามยืนยันก่อนส่งข้อความ
                    err != null -> Popups.info(this, "🎤", "ยังไม่ได้ยิน", err ?: "")
                    else -> Popups.snack(this, "🎤 ไม่ได้ยินเสียงพูด ลองอีกครั้ง")
                }
            }
        }.start()
    }

    private fun help() {
        Popups.info(this, "📋", "JARVIS ทำอะไรได้บ้าง", """• เปิด youtube / ปิดแอป line / กลับหน้าหลัก
• ส่งไลน์หาแม่ว่า ถึงบ้านแล้ว / ส่งรูปล่าสุดให้ต้นในไอจี
• มีแจ้งเตือนอะไรบ้าง / ตอบกลับว่า โอเค
• ลดเสียง / เพิ่มแสง / เปิดห้ามรบกวน / ไฟฉาย
• หาข่าววันนี้ / สรุปไฟล์นี้ / ช่วยแปล…
• วาดรูป… / ช่วยเขียนโค้ด… / แปลเป็นภาษาอังกฤษ…
• กรอกฟอร์ม / จำข้อมูลของฉัน ชื่อ …
• ศึกษาแอป instagram / จำขั้นตอน … → จบขั้นตอน → ทำขั้นตอน …
• ตรวจซ่อม / ซ่อมตัวเอง <อาการ> / ย้อนการซ่อม
• ทดสอบแอปทั้งหมด (ดูว่าแอปไหนผู้ช่วยใช้ได้/ไม่ได้)
• ฟังตลอด / ปิดฟังตลอด / สลับไปใช้ claude""")
    }
}
