package com.eyescreening.capture

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.RectF
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.speech.tts.TextToSpeech
import android.util.Size
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.TorchState
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.components.containers.NormalizedLandmark
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import kotlin.coroutines.resume
import kotlin.math.roundToInt

/**
 * تطبيق التصوير المساعد: عمله ضمان صحة مدخلات المنصة فقط، ولا يعطي أي نتيجة طبية.
 * لكل خطوة خانات (حسب البروتوكول). تُلتقط الصورة ثم تُفحص بدقتها الكاملة (وجه وعينان، دقة، ضبابية، إضاءة، استقامة، نظر)؛
 * إن نجحت دخلت الخانة، وإلا رُفضت بسببها وأُعيد تصويرها. يمكن ملء الخانات من المعرض بالفحص نفسه.
 * البروتوكول والعتبات من ملفات JSON في assets (قاعدة 14). بحثي غير مُتحقَّق منه على جهاز.
 */
class CaptureActivity : ComponentActivity() {
    companion object {
        const val EXTRA_PROTOCOL = "protocol"
        const val EXTRA_SESSION = "session"     // استئناف جلسة موجودة
        const val EXTRA_STEP = "step"           // الخطوة المطلوب استكمالها
        const val EXTRA_RETURN = "return_package"   // وضع التضمين في «بصير»: تُعاد الحزمة للمستدعي بدل شاشة المشاركة
    }

    private enum class Phase { INTRO, LIVE, BURST }

    private lateinit var proto: ExamProtocol
    private lateinit var qc: QualityConfig
    private lateinit var cfg: GateConfig
    private lateinit var sessionDir: File
    private lateinit var session: SessionData
    private lateinit var checker: ShotAnalyzer
    private val checkExecutor = Executors.newSingleThreadExecutor()
    private val checkDispatcher = checkExecutor.asCoroutineDispatcher()

    private lateinit var previewView: PreviewView
    private lateinit var overlay: EyeOverlayView
    private lateinit var tvStep: TextView
    private lateinit var tvBubble: TextView
    private lateinit var tvDiag: TextView
    private lateinit var dots: LinearLayout
    private lateinit var bAuto: TextView
    private lateinit var bTorch: TextView
    private lateinit var intro: FrameLayout
    private lateinit var introTitle: TextView
    private lateinit var introBody: TextView
    private lateinit var introMeta: TextView
    private lateinit var introBtn: TextView
    private lateinit var flashView: View
    private val chipViews = LinkedHashMap<String, TextView>()

    private var landmarker: FaceLandmarker? = null
    private val analysisExecutor = Executors.newSingleThreadExecutor()
    private var camera: Camera? = null
    private var imageCapture: ImageCapture? = null
    private var useBack = true
    private var torch = true
    private var auto = true
    @Volatile private var q: Quality? = null
    @Volatile private var eyeNorm: DoubleArray? = null
    @Volatile private var frameW = 0
    @Volatile private var frameH = 0
    @Volatile private var error: String? = null
    @Volatile private var frames = 0
    @Volatile private var facesN = 0
    @Volatile private var lastMs = 0L

    @Volatile private var phase = Phase.INTRO
    private var stepIdx = 0
    private var okSince = 0L
    private var lastFocusMs = 0L
    private var lastEvMs = 0L
    private var burstJob: Job? = null
    private var rejectsInRow = 0
    private var burstLabel: String? = null
    private var noteText = ""
    private var noteUntil = 0L

    private var tts: TextToSpeech? = null
    private var ttsOk = false
    private var lastSpeakMs = 0L
    private var lastPhrase = ""

    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startCamera() else { toast("بلا إذن الكاميرا لا يعمل التصوير بالكاميرا"); }
    }
    private val picker = registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
        if (uris.isNotEmpty()) importUris(uris)
    }

    private fun dp(v: Number) = Ui.dp(this, v)
    private fun toast(t: String) = Toast.makeText(this, t, Toast.LENGTH_SHORT).show()
    private val step: ExamStep get() = proto.steps[stepIdx]
    private fun firstIncomplete() = proto.steps.indexOfFirst { session.slotsOf(it.id).size < it.shots }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.statusBarColor = Ui.BG_DARK; window.navigationBarColor = Ui.BG_DARK
        qc = try { QualityConfig.load(this) } catch (e: Exception) { QualityConfig.default() }
        cfg = qc.gate
        try {
            val resume = intent.getStringExtra(EXTRA_SESSION)
            if (resume != null) {
                sessionDir = File(resume); session = SessionIO.load(sessionDir); proto = ExamProtocols.load(this, session.protocolId)
            } else {
                proto = ExamProtocols.load(this, intent.getStringExtra(EXTRA_PROTOCOL) ?: "primary_gaze")
                val id = "S-" + SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
                sessionDir = File(SessionIO.root(this), id).also { it.mkdirs() }
                session = SessionData(id, proto.id, proto.version, qc.version, Build.MODEL, Build.VERSION.SDK_INT)
                SessionIO.save(sessionDir, session)
            }
        } catch (e: Exception) { toast("تعذر فتح الجلسة أو البروتوكول: ${e.message}"); finish(); return }
        val want = intent.getStringExtra(EXTRA_STEP)
        val wantIdx = proto.steps.indexOfFirst { it.id == want }
        stepIdx = if (wantIdx >= 0 && session.slotsOf(proto.steps[wantIdx].id).size < proto.steps[wantIdx].shots) wantIdx else firstIncomplete()
        if (stepIdx < 0) { openSession(); return }
        auto = Prefs.auto(this)
        useBack = step.camera != "front"
        torch = step.torch && useBack
        checker = ShotAnalyzer(this)
        buildUi()
        tts = TextToSpeech(this) { st ->
            if (st == TextToSpeech.SUCCESS) {
                val r = tts?.setLanguage(Locale("ar"))
                ttsOk = r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED
            }
        }
        showIntro()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) startCamera()
        else permission.launch(Manifest.permission.CAMERA)
        lifecycleScope.launch { loop() }
    }

    override fun onDestroy() {
        super.onDestroy()
        try { ProcessCameraProvider.getInstance(this).get().unbindAll() } catch (_: Exception) {}
        try { landmarker?.close() } catch (_: Exception) {}
        if (::checker.isInitialized) checkExecutor.execute { checker.close() }
        analysisExecutor.shutdown(); checkExecutor.shutdown()
        tts?.shutdown()
    }

    // ---------------------------------------------------------------- واجهة
    private fun buildUi() {
        val root = FrameLayout(this).apply { setBackgroundColor(Ui.BG_DARK) }
        previewView = PreviewView(this).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
        root.addView(previewView, FrameLayout.LayoutParams(-1, -1))
        overlay = EyeOverlayView(this)
        root.addView(overlay, FrameLayout.LayoutParams(-1, -1))

        val head = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(10), dp(14), dp(8)) }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val close = Ui.roundButton(this, "✕", 42) { finish() }
        tvStep = Ui.tv(this, "", 15f, Color.WHITE, true).apply { gravity = Gravity.CENTER }
        bAuto = Ui.tv(this, "", 13f, Color.WHITE, true).apply { gravity = Gravity.CENTER; setPadding(dp(12), dp(8), dp(12), dp(8)); setOnClickListener { auto = !auto; okSince = 0; refreshButtons() } }
        row.addView(close); row.addView(tvStep, Ui.lp(0, -2, 1f)); row.addView(bAuto)
        head.addView(row)
        dots = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; setPadding(0, dp(10), 0, dp(10)) }
        head.addView(dots, Ui.lp(-1, -2))
        tvBubble = Ui.tv(this, "", 20f, Color.WHITE, true).apply { gravity = Gravity.CENTER; setPadding(dp(16), dp(12), dp(16), dp(12)) }
        head.addView(tvBubble, Ui.lp(-1, -2))
        root.addView(head, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))

        val bottom = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(6), dp(14), dp(18)) }
        tvDiag = Ui.tv(this, "", 10f, Color.parseColor("#7F90A0")).apply { gravity = Gravity.CENTER }
        bottom.addView(tvDiag, Ui.lp(-1, -2))
        val keys = listOf("eyes" to "العينان", "dist" to "المسافة", "tilt" to "الاستقامة", "gaze" to "النظر", "open" to "الانفتاح", "light" to "الإضاءة", "sharp" to "الحدة")
        val rowA = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val rowB = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        keys.forEachIndexed { i, (k, label) ->
            val ch = Ui.chip(this, label); chipViews[k] = ch
            (if (i < 4) rowA else rowB).addView(ch, Ui.lp(0, -2, 1f).also { it.setMargins(dp(3), dp(3), dp(3), dp(3)) })
        }
        bottom.addView(rowA); bottom.addView(rowB)
        val ctr = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(12), 0, 0) }
        bTorch = Ui.roundButton(this, "🔦", 52) { torch = !torch; applyTorch(); refreshButtons() }
        val gallery = Ui.roundButton(this, "🖼", 52) { pickFromGallery() }
        val flip = Ui.roundButton(this, "🔄", 52) { useBack = !useBack; if (!useBack) torch = false; bind(); refreshButtons() }
        val shutter = FrameLayout(this).apply {
            background = Ui.circle(Color.TRANSPARENT, Color.WHITE, dp(4)); isClickable = true
            setOnClickListener { if (phase == Phase.LIVE) startBurst(true) }
            addView(View(this@CaptureActivity).apply { background = Ui.circle(Color.WHITE) }, FrameLayout.LayoutParams(dp(58), dp(58), Gravity.CENTER))
        }
        ctr.addView(View(this), Ui.lp(0, 1, 1f)); ctr.addView(bTorch)
        ctr.addView(View(this), Ui.lp(0, 1, 1f)); ctr.addView(gallery)
        ctr.addView(View(this), Ui.lp(0, 1, 1f)); ctr.addView(shutter, Ui.lp(dp(78), dp(78)))
        ctr.addView(View(this), Ui.lp(0, 1, 1f)); ctr.addView(flip); ctr.addView(View(this), Ui.lp(0, 1, 1f))
        bottom.addView(ctr)
        root.addView(bottom, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM))

        flashView = View(this).apply { setBackgroundColor(Color.WHITE); alpha = 0f; visibility = View.GONE }
        root.addView(flashView, FrameLayout.LayoutParams(-1, -1))

        intro = FrameLayout(this).apply { setBackgroundColor(Color.argb(225, 12, 23, 30)); isClickable = true }
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL
            background = Ui.bg(this@CaptureActivity, Ui.SURFACE_DARK, 26f); setPadding(dp(24), dp(28), dp(24), dp(24))
        }
        card.addView(Ui.tv(this, "👁", 46f).apply { gravity = Gravity.CENTER })
        introTitle = Ui.tv(this, "", 22f, Color.WHITE, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(8), 0, dp(10)) }
        introBody = Ui.tv(this, "", 16f, Color.parseColor("#C5D1DB")).apply { gravity = Gravity.CENTER; setLineSpacing(0f, 1.25f) }
        introMeta = Ui.tv(this, "", 13f, Ui.ACCENT, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(14), 0, dp(18)) }
        introBtn = Ui.button(this, "ابدأ") { startStep() }
        card.addView(introTitle); card.addView(introBody); card.addView(introMeta); card.addView(introBtn, Ui.lp(-1, -2))
        card.addView(Ui.button(this, "🖼  اختيار من المعرض", false, Color.parseColor("#9FB0BE")) { pickFromGallery() }, Ui.lp(-1, -2).also { it.topMargin = dp(10) })
        intro.addView(card, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER).also { it.setMargins(dp(22), 0, dp(22), 0) })
        root.addView(intro, FrameLayout.LayoutParams(-1, -1))
        setContentView(root)
        refreshButtons()
    }

    private fun refreshButtons() {
        bAuto.text = if (auto) "تلقائي ✓" else "يدوي"
        bAuto.background = Ui.bg(this, if (auto) Ui.PRIMARY else Ui.NEUTRAL, 18f)
        bTorch.alpha = if (torch) 1f else 0.45f
    }

    private fun showIntro() {
        phase = Phase.INTRO
        val s = step
        val have = session.slotsOf(s.id).size
        tvStep.text = "الخطوة ${stepIdx + 1} من ${proto.steps.size} · ${s.titleAr}"
        introTitle.text = s.titleAr
        introBody.text = s.instructionAr + when (s.cover) {
            "left" -> "\n\nغطِّ عينك اليسرى بكفّك دون ضغط."
            "right" -> "\n\nغطِّ عينك اليمنى بكفّك دون ضغط."
            else -> ""
        }
        introMeta.text = (if (have > 0) "المطلوب ${s.shots - have} صور إضافية (لديك $have)" else "المطلوب ${s.shots} صور") + " · تُفحص كل صورة تلقائياً"
        introBtn.text = if (s.cover == "none") "ابدأ التصوير" else "جاهز، غطّيتُ عيني"
        Ui.show(intro)
        rebuildDots()
        if (camera != null && useBack != (s.camera != "front")) { useBack = s.camera != "front"; torch = s.torch && useBack; bind(); refreshButtons() }
        if (ttsOk) say(s.titleAr + ". " + s.instructionAr)
    }

    private fun startStep() {
        Ui.gone(intro)
        phase = Phase.LIVE; okSince = 0; rejectsInRow = 0
        torch = step.torch && useBack; applyTorch(); refreshButtons()
        tts?.stop()
    }

    private fun rebuildDots() {
        dots.removeAllViews()
        for (i in 0 until step.shots) {
            val v = View(this).apply { background = Ui.circle(if (session.entry(step.id, i) != null) Ui.OK else Ui.NEUTRAL) }
            dots.addView(v, Ui.lp(dp(12), dp(12)).also { it.setMargins(dp(4), 0, dp(4), 0) })
        }
    }

    private fun say(text: String) {
        if (!Prefs.voice(this)) return
        if (ttsOk) tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "u") else
            try { android.media.ToneGenerator(android.media.AudioManager.STREAM_MUSIC, 80).startTone(android.media.ToneGenerator.TONE_PROP_BEEP, 120) } catch (_: Exception) {}
    }

    private fun tick() { if (Prefs.haptic(this)) window.decorView.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY) }

    private fun flash() {
        flashView.visibility = View.VISIBLE; flashView.alpha = 0.7f
        flashView.animate().alpha(0f).setDuration(220).withEndAction { flashView.visibility = View.GONE }.start()
    }

    private fun note(text: String, ms: Long = 1800) { noteText = text; noteUntil = SystemClock.uptimeMillis() + ms }

    // ---------------------------------------------------------------- الكاميرا
    private fun startCamera() {
        try {
            val base = BaseOptions.builder().setModelAssetPath("face_landmarker.task").build()
            landmarker = FaceLandmarker.createFromOptions(this, FaceLandmarker.FaceLandmarkerOptions.builder()
                .setBaseOptions(base).setRunningMode(RunningMode.IMAGE).setNumFaces(1).build())
        } catch (e: Exception) { error = "model: ${e.message}" }
        val f = ProcessCameraProvider.getInstance(this)
        f.addListener({ bind() }, ContextCompat.getMainExecutor(this))
    }

    private fun bind() {
        try {
            val provider = ProcessCameraProvider.getInstance(this).get()
            val ratio = AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY
            val rs = ResolutionSelector.Builder().setAspectRatioStrategy(ratio).build()
            val preview = Preview.Builder().setResolutionSelector(rs).build().also { it.setSurfaceProvider(previewView.surfaceProvider) }
            val ars = ResolutionSelector.Builder().setAspectRatioStrategy(ratio)
                .setResolutionStrategy(ResolutionStrategy(Size(960, 720), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build()
            val analysis = ImageAnalysis.Builder().setResolutionSelector(ars)
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888).build()
            analysis.setAnalyzer(analysisExecutor) { p -> analyze(p) }
            val cap = ImageCapture.Builder().setResolutionSelector(rs).setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build()
            val sel = if (useBack) CameraSelector.DEFAULT_BACK_CAMERA else CameraSelector.DEFAULT_FRONT_CAMERA
            provider.unbindAll()
            camera = provider.bindToLifecycle(this, sel, preview, analysis, cap)
            imageCapture = cap
            applyTorch()
            val st = camera!!.cameraInfo.exposureState
            if (st.isExposureCompensationSupported) {
                val idx = (-1.0 / st.exposureCompensationStep.toDouble()).roundToInt().coerceIn(st.exposureCompensationRange.lower, st.exposureCompensationRange.upper)
                camera!!.cameraControl.setExposureCompensationIndex(idx)
            }
            error = null
        } catch (e: Exception) { error = "camera: ${e.message}" }
    }

    private fun applyTorch() {
        val c = camera ?: return
        try { if (c.cameraInfo.hasFlashUnit()) c.cameraControl.enableTorch(torch) } catch (_: Exception) {}
    }

    private fun adaptExposure(cur: Quality, now: Long) {
        val c = camera ?: return
        val st = c.cameraInfo.exposureState
        if (!st.isExposureCompensationSupported || now - lastEvMs < 700) return
        val stepEv = st.exposureCompensationStep.toDouble().coerceAtLeast(0.01)
        val lo = maxOf(st.exposureCompensationRange.lower, (-3.0 / stepEv).roundToInt())
        val hi = minOf(st.exposureCompensationRange.upper, (1.0 / stepEv).roundToInt())
        val idx = st.exposureCompensationIndex
        val want = when {
            cur.overexp > cfg.overexpMax || cur.luma > cfg.lumaMax -> idx - 1
            cur.luma < cfg.lumaMin + 10 -> idx + 1
            else -> idx
        }.coerceIn(lo, hi)
        if (want != idx) { try { c.cameraControl.setExposureCompensationIndex(want) } catch (_: Exception) {}; lastEvMs = now }
    }

    private fun irisR(f: List<NormalizedLandmark>, base: Int, w: Int, h: Int): Double {
        fun p(i: Int) = Pt(f[i].x() * w.toDouble(), f[i].y() * h.toDouble())
        return maxOf(FaceMetrics.dist(p(base + 1), p(base + 3)), FaceMetrics.dist(p(base + 2), p(base + 4))) / 2
    }

    private fun analyze(proxy: ImageProxy) {
        val t0 = SystemClock.uptimeMillis()
        try {
            val lm = landmarker ?: return
            val bmp = proxy.toBitmap()
            val rot = proxy.imageInfo.rotationDegrees
            val up: Bitmap = if (rot != 0) Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, Matrix().apply { postRotate(rot.toFloat()) }, true) else bmp
            val w = up.width; val h = up.height
            frameW = w; frameH = h; overlay.frameW = w; overlay.frameH = h
            frames++
            val faces = lm.detect(BitmapImageBuilder(up).build()).faceLandmarks()
            facesN = faces.size
            if (faces.isEmpty() || faces[0].size < 478) {
                q = Quality(false, false, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0); eyeNorm = null
                overlay.snap = EyeOverlayView.Snap(w, h, !useBack, emptyList(), emptyList(), false, false, 0.0, cfg.ipdFracMin, cfg.ipdFracMax)
                overlay.postInvalidate()
                return
            }
            val f = faces[0]
            fun p(i: Int) = Pt(f[i].x() * w.toDouble(), f[i].y() * h.toDouble())
            val iR = p(FaceMetrics.IRIS_R); val iL = p(FaceMetrics.IRIS_L)
            val ipdFrac = FaceMetrics.dist(iR, iL) / w
            val inside = listOf(FaceMetrics.R_OUT, FaceMetrics.R_IN, FaceMetrics.L_OUT, FaceMetrics.L_IN, FaceMetrics.R_UP, FaceMetrics.R_LO, FaceMetrics.L_UP, FaceMetrics.L_LO)
                .all { val pt = p(it); pt.x in 0.04 * w..0.96 * w && pt.y in 0.04 * h..0.96 * h }
            val roll = FaceMetrics.rollDeg(iR, iL)
            val yaw = FaceMetrics.yawProxy(p(FaceMetrics.NOSE), p(FaceMetrics.R_OUT), p(FaceMetrics.L_OUT))
            val earR = FaceMetrics.ear(p(FaceMetrics.R_UP), p(FaceMetrics.R_LO), p(FaceMetrics.R_OUT), p(FaceMetrics.R_IN))
            val earL = FaceMetrics.ear(p(FaceMetrics.L_UP), p(FaceMetrics.L_LO), p(FaceMetrics.L_OUT), p(FaceMetrics.L_IN))
            val gHR = FaceMetrics.gazeH(iR, p(FaceMetrics.R_OUT), p(FaceMetrics.R_IN)); val gHL = FaceMetrics.gazeH(iL, p(FaceMetrics.L_OUT), p(FaceMetrics.L_IN))
            val gVR = FaceMetrics.gazeV(iR, p(FaceMetrics.R_UP), p(FaceMetrics.R_LO)); val gVL = FaceMetrics.gazeV(iL, p(FaceMetrics.L_UP), p(FaceMetrics.L_LO))
            val sharps = ArrayList<Double>(); val lumas = ArrayList<Double>(); var over = 0.0
            val boxes = ArrayList<RectF>()
            for ((o, i) in listOf(FaceMetrics.R_OUT to FaceMetrics.R_IN, FaceMetrics.L_OUT to FaceMetrics.L_IN)) {
                val a = p(o); val b = p(i)
                val cx = (a.x + b.x) / 2; val cy = (a.y + b.y) / 2
                val s = (FaceMetrics.dist(a, b) * 1.4).coerceAtLeast(16.0)
                boxes.add(RectF((cx - s / 2).toFloat(), (cy - s / 2).toFloat(), (cx + s / 2).toFloat(), (cy + s / 2).toFloat()))
                val x0 = (cx - s / 2).roundToInt().coerceIn(0, w - 2); val y0 = (cy - s / 2).roundToInt().coerceIn(0, h - 2)
                val sw = s.roundToInt().coerceAtMost(w - x0).coerceAtLeast(2); val sh = s.roundToInt().coerceAtMost(h - y0).coerceAtLeast(2)
                val roi = Bitmap.createScaledBitmap(Bitmap.createBitmap(up, x0, y0, sw, sh), 100, 100, true)
                val px = IntArray(100 * 100); roi.getPixels(px, 0, 100, 0, 0, 100, 100)
                val g = IntArray(px.size) { k -> val c = px[k]; (0.299 * ((c shr 16) and 255) + 0.587 * ((c shr 8) and 255) + 0.114 * (c and 255)).toInt() }
                sharps.add(FaceMetrics.laplacianVar(g, 100, 100)); lumas.add(FaceMetrics.meanLuma(g)); over = maxOf(over, FaceMetrics.overexposedFraction(g))
            }
            val nq = Quality(true, inside, ipdFrac, roll, yaw, minOf(earR, earL), sharps.min(), over, lumas.average(),
                earR, earL, sharps[0], sharps[1], gHR, gHL, gVR, gVL)
            q = nq
            eyeNorm = doubleArrayOf((iR.x + iL.x) / 2 / w, (iR.y + iL.y) / 2 / h)
            val st = step
            overlay.snap = EyeOverlayView.Snap(w, h, !useBack, boxes,
                listOf(floatArrayOf(iR.x.toFloat(), iR.y.toFloat(), irisR(f, 468, w, h).toFloat()), floatArrayOf(iL.x.toFloat(), iL.y.toFloat(), irisR(f, 473, w, h).toFloat())),
                Gate.firstProblem(nq, cfg, st.openEyes, st.checkGazeV, st.checkGazeH) == null, true, ipdFrac, cfg.ipdFracMin, cfg.ipdFracMax)
            overlay.postInvalidate()
        } catch (e: Throwable) { error = "analyze: ${e.message}" } finally { lastMs = SystemClock.uptimeMillis() - t0; proxy.close() }
    }

    // ---------------------------------------------------------------- الحلقة الرئيسية
    private fun gateOk(): Boolean = q?.let { val st = step; Gate.firstProblem(it, cfg, st.openEyes, st.checkGazeV, st.checkGazeH) == null } ?: false

    private fun setBubble(text: String, color: Int) {
        tvBubble.text = text
        tvBubble.background = Ui.bg(this, color, 22f)
    }

    private suspend fun loop() {
        while (true) {
            delay(120)
            val now = SystemClock.uptimeMillis()
            val cam = camera
            val cur = q
            val st = step
            if (torch && cam != null && cam.cameraInfo.hasFlashUnit() && cam.cameraInfo.torchState.value == TorchState.OFF) applyTorch()
            tvDiag.text = String.format(Locale.US, "تشخيص: إطارات=%d وجوه=%d %dms مصباح=%s", frames, facesN, lastMs,
                if (cam == null) "—" else if (!cam.cameraInfo.hasFlashUnit()) "لا يوجد" else if (cam.cameraInfo.torchState.value == TorchState.ON) "يعمل" else "مطفأ")
            if (error != null && phase != Phase.INTRO) { setBubble("خطأ: $error", Ui.BAD); continue }
            if (cur != null) {
                Gate.checks(cur, cfg, st.openEyes, st.checkGazeV, st.checkGazeH).forEach { c -> chipViews[c.key]?.let { v -> v.text = c.label; Ui.setChip(v, if (c.ok) 1 else 2) } }
            } else chipViews.values.forEach { Ui.setChip(it, 0) }
            val prob = if (cur == null) Problem.NO_FACE else Gate.firstProblem(cur, cfg, st.openEyes, st.checkGazeV, st.checkGazeH)
            val have = session.slotsOf(st.id).size
            when (phase) {
                Phase.INTRO -> {}
                Phase.BURST -> if (now < noteUntil) setBubble(noteText, Ui.BAD) else setBubble(burstLabel ?: "📸 اثبت… ($have من ${st.shots})", Ui.PRIMARY)
                Phase.LIVE -> {
                    if (now < noteUntil) { setBubble(noteText, Ui.BAD); okSince = 0 }
                    else if (prob == null) {
                        if (okSince == 0L) okSince = now
                        setBubble(if (auto) "✓ ممتاز، ثبّت مكانك" else "✓ جاهز، اضغط زر التصوير", Ui.OK)
                    } else { okSince = 0; setBubble(prob.ar, if (cur?.face == true) Ui.BAD else Ui.NEUTRAL) }
                    val phrase = prob?.ar ?: "ثبّت"
                    if (now >= noteUntil && now - lastSpeakMs > 2800 && (phrase != lastPhrase || now - lastSpeakMs > 6000)) { say(phrase); lastSpeakMs = now; lastPhrase = phrase }
                    val en = eyeNorm
                    if (en != null && prob != Problem.NO_FACE && now - lastFocusMs > 2500) { focusOn(en[0], en[1]); lastFocusMs = now }
                    if (cur != null && cur.face) adaptExposure(cur, now)
                    if (auto && okSince > 0 && now - okSince >= st.holdMs) startBurst(false)
                }
            }
        }
    }

    private fun focusOn(nx: Double, ny: Double) {
        val c = camera ?: return
        val fw = frameW; val fh = frameH
        if (fw == 0 || fh == 0 || previewView.width == 0) return
        val vw = previewView.width.toFloat(); val vh = previewView.height.toFloat()
        val scale = minOf(vw / fw, vh / fh)
        val nxm = if (useBack) nx else 1.0 - nx
        val x = (vw - fw * scale) / 2 + (nxm * fw * scale).toFloat()
        val y = (vh - fh * scale) / 2 + (ny * fh * scale).toFloat()
        try {
            val pt = previewView.meteringPointFactory.createPoint(x, y)
            c.cameraControl.startFocusAndMetering(FocusMeteringAction.Builder(pt, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE).build())
        } catch (_: Exception) {}
    }

    // ---------------------------------------------------------------- الالتقاط والفحص والقبول
    private suspend fun takeShot(file: File): Boolean = suspendCancellableCoroutine { cont ->
        val cap = imageCapture
        if (cap == null) { cont.resume(false); return@suspendCancellableCoroutine }
        cap.takePicture(ImageCapture.OutputFileOptions.Builder(file).build(), ContextCompat.getMainExecutor(this), object : ImageCapture.OnImageSavedCallback {
            override fun onImageSaved(r: ImageCapture.OutputFileResults) { if (cont.isActive) cont.resume(true) }
            override fun onError(e: ImageCaptureException) { if (cont.isActive) cont.resume(false) }
        })
    }

    private fun qJson(x: Quality?): JSONObject? = x?.let { JSONObject().put("ipdFrac", it.ipdFrac).put("roll", it.rollDeg).put("yaw", it.yaw).put("ear", it.ear)
        .put("sharp", it.sharp).put("overexp", it.overexp).put("luma", it.luma) }

    /** يُدخل الصورة المقبولة في أول خانة فارغة ويحفظ الجلسة. */
    private fun accept(tmp: File, st: ExamStep, v: Verdict, source: String, snap: Quality?, camBack: Boolean, usedTorch: Boolean) {
        val slot = session.firstEmptySlot(st.id, st.shots) ?: return
        val name = "${st.id}_${slot + 1}.jpg"
        val dest = File(sessionDir, name)
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) { tmp.copyTo(dest, true); tmp.delete() }
        session.shots.add(ShotEntry(st.id, slot, name, source, if (source == "camera") (if (camBack) "back" else "front") else "", usedTorch,
            SystemClock.uptimeMillis(), v.tier, v.pxPerMm, qJson(snap)))
        SessionIO.save(sessionDir, session)
        rejectsInRow = 0
    }

    /** يحفظ المرفوضة في rejected/ مع أسبابها (سجل تدقيق) ولا يحتسبها. */
    private fun reject(tmp: File, st: ExamStep, v: Verdict, source: String) {
        val dir = File(sessionDir, "rejected").also { it.mkdirs() }
        val dest = File(dir, "${st.id}_${System.currentTimeMillis()}.jpg")
        if (!tmp.renameTo(dest)) { try { tmp.copyTo(dest, true) } catch (_: Exception) {}; tmp.delete() }
        session.rejected.add(RejectEntry(st.id, "rejected/${dest.name}", source, SystemClock.uptimeMillis(), v.reasons.map { it.code }))
        SessionIO.save(sessionDir, session)
        rejectsInRow++
    }

    private fun reasonText(v: Verdict) = v.reasons.take(2).joinToString(" · ") { it.ar }

    /** force=true: التقاط بلا انتظار معايير المعاينة (الزر اليدوي)، لكن الفحص بعد الحفظ يبقى إلزامياً. */
    private fun startBurst(force: Boolean) {
        if (phase != Phase.LIVE) return
        phase = Phase.BURST; burstLabel = null
        burstJob = lifecycleScope.launch {
            val st = step
            while (session.firstEmptySlot(st.id, st.shots) != null) {
                if (rejectsInRow >= qc.validator.maxRejectsInRow) {
                    rejectsInRow = 0; phase = Phase.LIVE; okSince = 0
                    note("تكررت الصور المرفوضة. عدّل الإضاءة أو الوضعية أو المسافة ثم أعد", 3500); say("عدّل وضعيتك ثم أعد المحاولة")
                    return@launch
                }
                if (!force) {
                    val t0 = SystemClock.uptimeMillis()
                    while (SystemClock.uptimeMillis() - t0 < 3000 && !gateOk()) delay(80)
                    if (!gateOk()) { phase = Phase.LIVE; okSince = 0; say("ثبّت وضعك"); return@launch }
                }
                val tmp = File(sessionDir, "tmp_${System.nanoTime()}.jpg")
                val snap = q; val usedBack = useBack; val usedTorch = torch
                if (!takeShot(tmp)) { phase = Phase.LIVE; okSince = 0; toast("فشل الالتقاط، أعد المحاولة"); return@launch }
                flash(); tick()
                burstLabel = "🔍 جارٍ فحص الصورة…"
                val v = withContext(checkDispatcher) { checker.validate(tmp, st, qc.validator, qc.validator.cameraAllowTierB) }
                burstLabel = null
                if (v.accepted) {
                    accept(tmp, st, v, "camera", snap, usedBack, usedTorch)
                    rebuildDots(); tick()
                } else {
                    reject(tmp, st, v, "camera")
                    note("✗ " + reasonText(v), 2200); say(v.reasons.first().ar)
                    delay(1200)
                }
                if (session.firstEmptySlot(st.id, st.shots) != null) delay(st.intervalMs)
            }
            onStepDone()
        }
    }

    private fun pickFromGallery() { if (phase != Phase.BURST) picker.launch("image/*") }

    /** استيراد من المعرض: الفحص نفسه، ويُوسَم المصدر gallery، والدقة الأقل (B) مقبولة موسومة. */
    private fun importUris(uris: List<Uri>) {
        if (phase == Phase.BURST) return
        val st = step
        val before = phase
        phase = Phase.BURST
        lifecycleScope.launch {
            var ok = 0; var bad = 0; var why = ""
            for ((i, u) in uris.withIndex()) {
                if (session.firstEmptySlot(st.id, st.shots) == null) break
                burstLabel = "🔍 فحص الصورة ${i + 1} من ${uris.size}…"
                val tmp = File(sessionDir, "imp_${System.nanoTime()}.jpg")
                val copied = withContext(Dispatchers.IO) {
                    try { contentResolver.openInputStream(u)?.use { ins -> tmp.outputStream().use { o -> ins.copyTo(o) } }; tmp.length() > 0 } catch (_: Exception) { false }
                }
                if (!copied) { bad++; why = Reject.UNREADABLE.ar; continue }
                val v = withContext(checkDispatcher) { checker.validate(tmp, st, qc.validator, true) }
                if (v.accepted) { accept(tmp, st, v, "gallery", null, false, false); ok++ }
                else { reject(tmp, st, v, "gallery"); bad++; why = reasonText(v) }
            }
            burstLabel = null
            rebuildDots()
            toast("قُبلت $ok وسُحبت $bad" + (if (bad > 0) " — $why" else ""))
            if (bad > 0) note("✗ $why", 3000)
            if (session.firstEmptySlot(st.id, st.shots) == null) onStepDone() else phase = before
        }
    }

    private fun onStepDone() {
        val next = firstIncomplete()
        if (next >= 0) { stepIdx = next; rejectsInRow = 0; showIntro() } else openSession()
    }

    private fun openSession() {
        if (ttsOk) say("اكتمل التصوير")
        startActivity(Intent(this, SessionActivity::class.java).putExtra(SessionActivity.EXTRA_SESSION, sessionDir.absolutePath)
            .putExtra(EXTRA_RETURN, intent.getBooleanExtra(EXTRA_RETURN, false)).addFlags(Intent.FLAG_ACTIVITY_FORWARD_RESULT))
        finish()
    }
}
