package com.aibot.assistant

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import android.util.Size
import android.view.Gravity
import android.view.Surface
import android.view.TextureView
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.math.max

/**
 * "จาร์วิส ดูนี่หน่อย": หน้ากล้องสดของผู้ช่วย — ผู้ใช้เห็นสิ่งที่ผู้ช่วยเห็น
 * Python ขอภาพล่าสุดจากพรีวิว (ไม่ต้องเปิดกล้องใหม่ทุกครั้ง) แล้วให้ AI ดูว่าคืออะไร → ถามว่าจะให้ช่วยอะไร
 * หมุนจอตามเครื่อง (แท็บเล็ตถือได้ทั้งแนวตั้ง/แนวนอน) → fit() หมุนภาพพรีวิวให้ตั้งตรงตามมุมจอ
 * ไม่สร้างหน้าใหม่ตอนหมุน (configChanges) กล้องจึงไม่ปิด/เปิดซ้ำ
 */
class VisionActivity : Activity() {
    companion object {
        @Volatile var inst: VisionActivity? = null
        @Volatile private var readyAt = 0L                    // เวลาที่พรีวิวเริ่มส่งภาพ (0 = ยังไม่พร้อม)
        private val main = Handler(Looper.getMainLooper())

        fun open(c: Context, front: Boolean) {
            val cur = inst
            if (cur != null && !cur.isFinishing) {
                if (cur.front != front) main.post { cur.switchCamera(front) }
                main.post { cur.say("กำลังดู…") }
                return
            }
            readyAt = 0L
            c.startActivity(Intent(c, VisionActivity::class.java).putExtra("front", front)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        }

        fun isOpen(): Boolean = inst?.let { !it.isFinishing } ?: false

        fun close() { inst?.let { a -> main.post { a.finish() } } }

        fun show(text: String) { inst?.let { a -> main.post { a.say(text) } } }

        /** ภาพล่าสุดจากพรีวิว → JPEG คืน "" ถ้าสำเร็จ หรือข้อความ error (รอหน้ากล้องพร้อมได้ถึง ~7 วิ) */
        fun frame(path: String): String {
            val end = SystemClock.uptimeMillis() + 7000
            while (SystemClock.uptimeMillis() < end) {
                val a = inst
                if (a != null && a.error.isNotEmpty()) return a.error
                if (a != null && readyAt > 0 && SystemClock.uptimeMillis() - readyAt > 700) break   // ให้กล้องปรับแสง/โฟกัสก่อน
                Thread.sleep(100)
            }
            val a = inst ?: return "เปิดหน้ากล้องไม่ได้ (ระบบไม่ให้เปิดหน้าจอจากเบื้องหลัง — เปิดแอป JARVIS ก่อน)"
            if (readyAt == 0L) return a.error.ifEmpty { "กล้องยังไม่พร้อม ลองใหม่อีกครั้ง" }
            var bmp: Bitmap? = null
            val l = CountDownLatch(1)
            main.post {
                try {
                    val tv = a.texture
                    val w = tv.width; val h = tv.height
                    if (w > 0 && h > 0) {
                        val s = minOf(1f, 1280f / max(w, h))
                        bmp = tv.getBitmap((w * s).toInt(), (h * s).toInt())
                    }
                } catch (e: Exception) { Bridge.log("vision frame: $e") }
                l.countDown()
            }
            l.await(3, TimeUnit.SECONDS)
            val b = bmp ?: return "ดึงภาพจากกล้องไม่ได้"
            File(path).parentFile?.mkdirs()
            FileOutputStream(path).use { b.compress(Bitmap.CompressFormat.JPEG, 86, it) }
            a.flash()
            return ""
        }
    }

    private lateinit var texture: TextureView
    private lateinit var answer: TextView
    private lateinit var shutter: View
    @Volatile var front = false
    @Volatile var error = ""
    private var thread: HandlerThread? = null
    private var camHandler: Handler? = null
    private var device: CameraDevice? = null
    @Volatile private var opening = false                       // กำลังเปิดกล้องอยู่ (กันเปิดซ้อน 2 รอบ)
    private var session: CameraCaptureSession? = null
    private var bufSize = Size(1280, 720)
    private var sensorDeg = 0
    private var fitDeg = -1                                      // มุมจอตอน fit() ครั้งล่าสุด
    // พลิกจอ 180° ไม่มี config change/ขนาดไม่เปลี่ยน → ฟังการเปลี่ยนมุมจอเอง
    private val displays = object : android.hardware.display.DisplayManager.DisplayListener {
        override fun onDisplayAdded(id: Int) {}
        override fun onDisplayRemoved(id: Int) {}
        override fun onDisplayChanged(id: Int) { if (displayDeg() != fitDeg) fit() }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        inst = this
        front = intent.getBooleanExtra("front", false)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.statusBarColor = 0xFF000000.toInt()
        val root = FrameLayout(this).apply { setBackgroundColor(0xFF000000.toInt()) }
        texture = TextureView(this)
        root.addView(texture, FrameLayout.LayoutParams(-1, -1))
        // กรอบมุมจอ (บอกว่ากำลังดูผ่านกล้อง)
        root.addView(View(this).apply {
            background = Ui.round(0x00000000, Ui.dp(this@VisionActivity, 26).toFloat(), Ui.WHITE, Ui.dp(this@VisionActivity, 2))
            alpha = 0.55f
        }, FrameLayout.LayoutParams(-1, -1).apply { val m = Ui.dp(this@VisionActivity, 18); setMargins(m, m, m, m) })
        shutter = View(this).apply { setBackgroundColor(0xFFFFFFFF.toInt()); alpha = 0f }
        root.addView(shutter, FrameLayout.LayoutParams(-1, -1))

        val top = Ui.row(this).apply { setPadding(Ui.dp(this@VisionActivity, 30), Ui.dp(this@VisionActivity, 28), Ui.dp(this@VisionActivity, 30), 0) }
        top.addView(Ui.text(this, "JARVIS กำลังดู", 17f, true, Ui.WHITE), Ui.lp(0, weight = 1f))
        top.addView(Ui.chip(this, "สลับกล้อง") { switchCamera(!front) })
        top.addView(View(this), Ui.lp(Ui.dp(this, 8), 1))
        top.addView(Ui.chip(this, "ปิด") { finish() })
        root.addView(top, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))

        val bottom = Ui.col(this, 0).apply { setPadding(Ui.dp(this@VisionActivity, 30), 0, Ui.dp(this@VisionActivity, 30), Ui.dp(this@VisionActivity, 30)) }
        answer = Ui.text(this, "เล็งกล้องไปที่สิ่งที่อยากให้ดู แล้วพูดสั่งได้เลย", 16f, false, Ui.TEXT, keepEmoji = true).apply {
            background = Ui.round(0xF2FFFFFF.toInt(), Ui.dp(this@VisionActivity, 18).toFloat(), Ui.P200, Ui.dp(this@VisionActivity, 1))
            val p = Ui.dp(this@VisionActivity, 14); setPadding(p, p, p, p)
            maxLines = 7
        }
        bottom.addView(answer, LinearLayout.LayoutParams(-1, -2))
        bottom.addView(Ui.button(this, "ดูอีกครั้ง", true) { relook() }, Ui.lpm(this, t = 10))
        root.addView(bottom, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))
        setContentView(root)

        texture.surfaceTextureListener = object : TextureView.SurfaceTextureListener {
            override fun onSurfaceTextureAvailable(st: SurfaceTexture, w: Int, h: Int) { start() }
            override fun onSurfaceTextureSizeChanged(st: SurfaceTexture, w: Int, h: Int) { fit() }
            override fun onSurfaceTextureDestroyed(st: SurfaceTexture): Boolean = true
            override fun onSurfaceTextureUpdated(st: SurfaceTexture) {
                if (readyAt == 0L && device != null) readyAt = SystemClock.uptimeMillis()
            }
        }
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(Manifest.permission.CAMERA), 41)
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, res: IntArray) {
        super.onRequestPermissionsResult(code, perms, res)
        if (code != 41) return
        if (res.firstOrNull() == PackageManager.PERMISSION_GRANTED) start()
        else { error = "ยังไม่ได้ให้สิทธิ์กล้อง"; say("ต้องอนุญาตกล้องก่อน ถึงจะดูให้ได้") }
    }

    // หยุดกล้องตอน "ไม่เห็นหน้าจอนี้แล้ว" เท่านั้น — แผงผู้ช่วยโปร่งใสที่เด้งทับ (onPause) ยังให้ดูต่อได้
    override fun onStart() {
        super.onStart()
        try { (getSystemService(Context.DISPLAY_SERVICE) as android.hardware.display.DisplayManager).registerDisplayListener(displays, main) }
        catch (_: Exception) {}
        if (device == null && texture.isAvailable) start()
    }

    override fun onStop() {
        super.onStop()
        try { (getSystemService(Context.DISPLAY_SERVICE) as android.hardware.display.DisplayManager).unregisterDisplayListener(displays) }
        catch (_: Exception) {}
        stop()
    }

    override fun onDestroy() {
        stop()
        if (inst === this) inst = null
        finishSession()
        super.onDestroy()
    }

    /** ปิดหน้ากล้อง → บอกฝั่ง Python ว่าจบโหมดดูแล้ว */
    private fun finishSession() {
        if (inst === this) inst = null
        Thread { try { App.py(this).getModule("android_main").callAttr("vision_closed") } catch (_: Throwable) {} }.start()
    }

    fun say(t: String) { answer.text = t }

    fun flash() {
        main.post { shutter.alpha = 0.35f; shutter.animate().alpha(0f).setDuration(220).start() }
    }

    private fun relook() {
        say("กำลังดู…")
        Thread {
            try {
                val r = App.py(this).getModule("android_main").callAttr("vision_relook").toString()
                if (r.isNotBlank()) main.post { say(r) }
            } catch (e: Throwable) { main.post { say("ดูไม่ได้: ${e.message?.take(120)}") } }
        }.start()
    }

    fun switchCamera(f: Boolean) {
        front = f
        stop()
        if (texture.isAvailable) start()
    }

    @SuppressLint("MissingPermission")
    private fun start() {
        if (device != null || opening) return
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) return
        if (Cam.busy) { error = "กล้องกำลังถูกใช้อยู่ ลองใหม่อีกครั้ง"; return }
        error = ""; readyAt = 0L
        val cm = getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val want = if (front) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == want }
            ?: cm.cameraIdList.firstOrNull() ?: run { error = "ไม่พบกล้อง"; say(error); return }
        val ch = cm.getCameraCharacteristics(id)
        sensorDeg = ch.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 0
        val map = ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
        val sizes = map?.getOutputSizes(SurfaceTexture::class.java) ?: arrayOf(Size(1280, 720))
        bufSize = sizes.minByOrNull { abs(it.width * it.height - 1280 * 720) } ?: sizes[0]
        val t = HandlerThread("vision-cam").also { it.start() }
        thread = t
        val h = Handler(t.looper)
        camHandler = h
        opening = true
        try {
            cm.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onOpened(d: CameraDevice) {
                    opening = false
                    if (thread !== t) { d.close(); return }              // ปิดหน้าจอ/สลับกล้องไปแล้วระหว่างรอ
                    device = d; preview(d, h)
                }
                override fun onDisconnected(d: CameraDevice) { opening = false; d.close(); if (device === d) device = null }
                override fun onError(d: CameraDevice, e: Int) {
                    opening = false
                    d.close(); if (device === d) device = null
                    error = "เปิดกล้องไม่ได้ (code $e — แอปอื่นอาจใช้กล้องอยู่)"
                    main.post { say(error) }
                }
            }, h)
        } catch (e: Exception) {
            opening = false
            error = "ใช้กล้องไม่ได้: ${e.message}"; say(error)
        }
    }

    private fun preview(d: CameraDevice, h: Handler) {
        try {
            val st = texture.surfaceTexture ?: return
            st.setDefaultBufferSize(bufSize.width, bufSize.height)
            main.post { fit() }
            val surface = Surface(st)
            @Suppress("DEPRECATION")
            d.createCaptureSession(listOf(surface), object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(s: CameraCaptureSession) {
                    session = s
                    try {
                        val req = d.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                            addTarget(surface)
                            set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO)
                            set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)
                        }
                        s.setRepeatingRequest(req.build(), null, h)
                    } catch (e: Exception) { error = "เริ่มพรีวิวไม่ได้: ${e.message}"; main.post { say(error) } }
                }
                override fun onConfigureFailed(s: CameraCaptureSession) { error = "ตั้งค่ากล้องไม่ได้"; main.post { say(error) } }
            }, h)
        } catch (e: Exception) {
            error = "ใช้กล้องไม่ได้: ${e.message}"; main.post { say(error) }
        }
    }

    /** มุมจอตอนนี้ (0/90/180/270) */
    private fun displayDeg(): Int {
        val r = try {
            if (android.os.Build.VERSION.SDK_INT >= 30) display?.rotation ?: 0
            else @Suppress("DEPRECATION") windowManager.defaultDisplay.rotation
        } catch (_: Exception) { 0 }
        return when (r) { Surface.ROTATION_90 -> 90; Surface.ROTATION_180 -> 180; Surface.ROTATION_270 -> 270; else -> 0 }
    }

    /** ภาพเต็มจอแบบไม่ยืด (ครอปขอบ) + ตั้งตรงทุกมุมจอ
     *  ระบบหมุนภาพตามเซนเซอร์ให้ตรงกับ "แนวปกติของเครื่อง" แล้ว → เราหมุนกลับตามมุมจอที่ผู้ใช้ถืออยู่อีกที
     *  (สูตรเดียวกับตัวอย่าง Camera2 ของ Android · มุมจอ 0 = ผลเหมือนเดิมทุกประการ) */
    private fun fit() {
        val vw = texture.width.toFloat(); val vh = texture.height.toFloat()
        if (vw <= 0 || vh <= 0) return
        val swap = sensorDeg % 180 != 0
        val bw = (if (swap) bufSize.height else bufSize.width).toFloat()      // ขนาดภาพเมื่อถือแนวปกติของเครื่อง
        val bh = (if (swap) bufSize.width else bufSize.height).toFloat()
        val rot = displayDeg()
        val cx = vw / 2; val cy = vh / 2
        val m = Matrix()
        m.setScale(bw / vw, bh / vh, cx, cy)                 // คืนสัดส่วนจริง (TextureView ยืดภาพเต็มกรอบไว้)
        if (rot != 0) m.postRotate(-rot.toFloat(), cx, cy)   // หมุนกลับตามมุมจอ
        val rw = if (rot % 180 != 0) bh else bw
        val rh = if (rot % 180 != 0) bw else bh
        val s = max(vw / rw, vh / rh)                        // ขยายให้เต็มจอ (ครอปขอบ ไม่ยืด)
        m.postScale(s, s, cx, cy)
        texture.setTransform(m)
        fitDeg = rot
    }

    private fun stop() {
        readyAt = 0L
        opening = false
        try { session?.close() } catch (_: Exception) {}
        try { device?.close() } catch (_: Exception) {}
        session = null; device = null
        thread?.quitSafely(); thread = null; camHandler = null
    }
}
