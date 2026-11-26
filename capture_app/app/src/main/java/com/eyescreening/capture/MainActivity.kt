package com.eyescreening.capture

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.graphics.SurfaceTexture
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.view.Gravity
import android.view.Surface
import android.view.TextureView
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import java.util.Locale

/** واجهة الفاحص: زر بدء، حالة نصية وصوتية، ومعاينة. التعليمات من protocol_v1.json (FR-01). */
class MainActivity : Activity() {
    private lateinit var texture: TextureView
    private lateinit var status: TextView
    private lateinit var start: Button
    private var tts: TextToSpeech? = null
    private lateinit var protocol: Protocol

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        protocol = Protocol.fromJson(assets.open("protocol_v1.json").bufferedReader().readText())
        tts = TextToSpeech(this) { if (it == TextToSpeech.SUCCESS) tts?.language = Locale("ar") }
        texture = TextureView(this)
        status = TextView(this).apply { textSize = 16f; setPadding(24, 24, 24, 24) }
        start = Button(this).apply { text = "ابدأ الجلسة"; setOnClickListener { begin() } }
        val probe = Button(this).apply { text = "فحص الكاميرات"; setOnClickListener { runProbe() } }
        val scroll = android.widget.ScrollView(this).apply { addView(status) }
        val panel = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; addView(start); addView(probe); addView(scroll, LinearLayout.LayoutParams(-2, 700)) }
        setContentView(FrameLayout(this).apply {
            addView(texture, FrameLayout.LayoutParams(-1, -1))
            addView(panel, FrameLayout.LayoutParams(-2, -2, Gravity.END or Gravity.TOP))
        })
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) requestPermissions(arrayOf(Manifest.permission.CAMERA), 1)
    }

    private fun say(s: String) { runOnUiThread { status.text = s }; tts?.speak(s, TextToSpeech.QUEUE_FLUSH, null, "s") }

    private fun runProbe() {
        val text = runCatching { CameraProbe.report(this) }.getOrElse { "probe failed: ${it.javaClass.simpleName}: ${it.message}" }
        val where = runCatching { CameraProbe.save(this, text).absolutePath }.getOrDefault("(not saved)")
        status.text = text + "\nsaved: " + where
    }

    private fun begin() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) return say("صلاحية الكاميرا مطلوبة")
        val st: SurfaceTexture = texture.surfaceTexture ?: return say("المعاينة غير جاهزة")
        st.setDefaultBufferSize(1280, 720)
        start.isEnabled = false
        val id = SessionCrypto.newSessionId()   // عشوائي: لا وقت ولا هوية (FR-05)
        CameraController(this, protocol, { runOnUiThread { status.text = it } }) { r ->
            r.onSuccess { say("تمت الجلسة $id") }
            r.onFailure { say("فشلت: ${it.message}") }
            runOnUiThread { start.isEnabled = true }
        }.start(Surface(st), id)
    }

    override fun onDestroy() { tts?.shutdown(); super.onDestroy() }
}
