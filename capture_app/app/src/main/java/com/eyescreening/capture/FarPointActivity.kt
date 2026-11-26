package com.eyescreening.capture

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * اختبار النقطة البعيدة التلقائي (ADR-31): الكاميرا الأمامية تقيس المسافة وتقود المستخدم لكل مسافة بلا شريط (معايرة واحدة بالشريط).
 * 1) حدة قريبة عند 40 سم لاختيار حجم الحرف الأصغر الذي يقرؤه جيداً. 2) مسح من الأبعد إلى الأقرب بذلك الحجم. 3) تقدير قصر النظر.
 * بحثي، غير مُتحقَّق منه، ليس تشخيصاً. لا يُخزَّن أي إطار ولا يُرسل أي شيء.
 */
class FarPointActivity : ComponentActivity() {
    private val tracker = DistanceTracker()
    private var meter: DistanceMeter? = null
    private lateinit var content: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var stage: FrameLayout
    private lateinit var opto: OptotypeView
    private lateinit var guide: TextView
    private lateinit var debug: TextView
    private lateinit var pad: LinearLayout
    private var job: Job? = null
    private var answer: CompletableDeferred<Int>? = null
    private var pxPerMm = 20.0
    private var kCmPx = 0.0
    private val prefs by lazy { getSharedPreferences("farpoint", Context.MODE_PRIVATE) }
    private val results = LinkedHashMap<String, EyeResult>()

    data class EyeResult(val near: List<FarPointMath.Block>, val far: List<FarPointMath.Block>, val stroke: Double?, val est: FarPointMath.Estimate)

    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startMeter() else toast("بلا إذن الكاميرا لا يعمل القياس التلقائي")
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.attributes = window.attributes.also { it.screenBrightness = 1f }
        pxPerMm = prefs.getFloat("pxPerMm", (resources.displayMetrics.xdpi / 25.4f)).toDouble()
        kCmPx = prefs.getFloat("kCmPx", 0f).toDouble()

        val root = FrameLayout(this).apply { setBackgroundColor(Color.parseColor("#F1F4F6")) }
        content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(24), dp(16), dp(24)) }
        scroll = ScrollView(this).apply { addView(content, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT) }
        root.addView(scroll, FrameLayout.LayoutParams(-1, -1))

        stage = FrameLayout(this).apply { setBackgroundColor(Color.WHITE); visibility = View.GONE }
        opto = OptotypeView(this)
        stage.addView(opto, FrameLayout.LayoutParams(-1, -1))
        guide = TextView(this).apply {
            textSize = 26f; gravity = Gravity.CENTER; setTextColor(Color.BLACK); setPadding(dp(16), dp(24), dp(16), dp(24))
        }
        stage.addView(guide, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))
        debug = TextView(this).apply { textSize = 12f; setTextColor(Color.DKGRAY); gravity = Gravity.CENTER }
        stage.addView(debug, FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM).also { it.bottomMargin = dp(8) })
        pad = buildPad().apply { visibility = View.GONE }
        stage.addView(pad, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER))
        val stop = Button(this).apply { text = "إيقاف"; setOnClickListener { job?.cancel(); leaveStage(); showHome() } }
        stage.addView(stop, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.END).also { it.bottomMargin = dp(32); it.marginEnd = dp(12) })
        root.addView(stage, FrameLayout.LayoutParams(-1, -1))
        setContentView(root)

        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) startMeter()
        else permission.launch(Manifest.permission.CAMERA)
        showHome()
    }

    override fun onDestroy() { super.onDestroy(); meter?.stop() }

    private fun startMeter() { meter = DistanceMeter(this, tracker).also { it.start() } }
    private fun dp(v: Int) = (v * resources.displayMetrics.density).roundToInt()
    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_LONG).show()

    // ===== أدوات واجهة =====
    private fun clearContent() { content.removeAllViews(); scroll.scrollTo(0, 0) }
    private fun title(s: String) = TextView(this).apply { text = s; textSize = 24f; setTextColor(Color.parseColor("#14212B")); setPadding(0, 0, 0, dp(8)) }.also { content.addView(it) }
    private fun para(s: String, size: Float = 16f) = TextView(this).apply { text = s; textSize = size; setTextColor(Color.parseColor("#33434E")); setPadding(0, dp(4), 0, dp(8)) }.also { content.addView(it) }
    private fun button(s: String, onClick: () -> Unit) = Button(this).apply { text = s; textSize = 17f; setOnClickListener { onClick() } }
        .also { content.addView(it, LinearLayout.LayoutParams(-1, -2).also { lp -> lp.topMargin = dp(8) }) }

    private fun buildPad(): LinearLayout {
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER }
        fun arrow(txt: String, d: Int) = Button(this).apply {
            text = txt; textSize = 34f; setTextColor(Color.WHITE); setBackgroundColor(Color.parseColor("#111111"))
            setOnClickListener { answer?.complete(d) }
        }
        fun row(vararg v: View) = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; v.forEach { addView(it, LinearLayout.LayoutParams(dp(96), dp(80)).also { lp -> lp.setMargins(dp(6), dp(6), dp(6), dp(6)) }) } }
        fun gap() = View(this)
        col.addView(row(gap(), arrow("↑", 0), gap()))
        col.addView(row(arrow("←", 2), gap(), arrow("→", 3)))
        col.addView(row(gap(), arrow("↓", 1), gap()))
        col.addView(Button(this).apply { text = "لا أرى الحرف"; setOnClickListener { answer?.complete(-1) } }, LinearLayout.LayoutParams(dp(300), dp(56)).also { it.topMargin = dp(10) })
        return col
    }

    // ===== الشاشات =====
    private fun showHome() {
        clearContent()
        title("اختبار النقطة البعيدة")
        para("تجربة بحثية تقدّر قصر النظر. الكاميرا الأمامية تقيس المسافة وتقودك لكل خطوة، فلا تحتاج شريطاً سوى مرة واحدة للمعايرة. ليست تشخيصاً.")
        para(if (kCmPx > 0) "معايرة المسافة: تمت." else "معايرة المسافة: لم تُجرَ بعد (لازمة).", 15f)
        para(String.format(Locale.US, "مقياس الشاشة: %.2f بكسل/ملم", pxPerMm), 15f)
        button("1) معايرة المسافة (مرة واحدة، بالشريط)") { showCalibration() }
        button("تحقق من قياس المسافة") { showLive() }
        button("معايرة الشاشة (اختيارية)") { showScreenCal() }
        button("2) اختبر العين اليمنى (غطِّ اليسرى بكفك)") { runEye("OD") }
        button("2) اختبر العين اليسرى (غطِّ اليمنى بكفك)") { runEye("OS") }
        if (results.isNotEmpty()) button("عرض النتائج") { showResults() }
    }

    private fun showCalibration() {
        clearContent()
        title("معايرة المسافة")
        para("مرة واحدة فقط: ضع الهاتف على بعد 60 سم تماماً من عينك (قِس بالشريط من حافة الجفن إلى الشاشة)، وجهك مواجه للكاميرا الأمامية، وعيناك مفتوحتان. اضغط «ابدأ» وثبّت رأسك ثلاث ثوانٍ.")
        val status = para("", 16f)
        button("ابدأ المعايرة") {
            job?.cancel()
            job = lifecycleScope.launch {
                status.text = "ثبّت مكانك..."
                val vals = ArrayList<Double>()
                val t0 = SystemClock.uptimeMillis()
                while (SystemClock.uptimeMillis() - t0 < 3500) { tracker.medianIpd()?.let { vals.add(it) }; delay(100) }
                if (vals.size < 12) { status.text = "لم أرَ وجهك بوضوح. قرّب وجهك للكاميرا الأمامية وحاول ثانية."; return@launch }
                vals.sort()
                val ipd = vals[vals.size / 2]
                kCmPx = FarPointMath.calibrateK(60.0, ipd)
                prefs.edit().putFloat("kCmPx", kCmPx.toFloat()).apply()
                status.text = String.format(Locale.US, "تمت المعايرة (القياس %.1f). جرّب «تحقق من قياس المسافة» عند 40 و80 سم بالشريط.", ipd)
            }
        }
        button("رجوع") { showHome() }
    }

    private fun showLive() {
        clearContent()
        title("تحقق من قياس المسافة")
        para("ابتعد واقترب وقارن الرقم بالشريط عند 40 و60 و80 سم. أخبرني بالفروق.")
        val tv = para("", 28f)
        button("رجوع") { job?.cancel(); showHome() }
        job?.cancel()
        job = lifecycleScope.launch {
            while (true) {
                val d = if (kCmPx > 0) tracker.currentCm(kCmPx) else null
                val ipd = tracker.medianIpd()
                tv.text = if (kCmPx <= 0) "عاير المسافة أولاً" else if (d == null) "لا أرى وجهك (${meter?.error ?: "تتبع"})" else String.format(Locale.US, "%.0f سم  (قياس %.1f)", d, ipd ?: 0.0)
                delay(150)
            }
        }
    }

    private fun showScreenCal() {
        clearContent()
        title("معايرة الشاشة")
        para("قس الشريط الأسود بالمسطرة من الحافة إلى الحافة (بالملّيمتر) وأدخله. إن كان القياس الحالي صحيحاً فارجع.")
        content.addView(View(this).apply { setBackgroundColor(Color.BLACK) }, LinearLayout.LayoutParams(400, 24).also { it.topMargin = dp(8) })
        val et = EditText(this).apply { hint = "الطول بالملم"; inputType = android.text.InputType.TYPE_CLASS_NUMBER or android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL }
        content.addView(et)
        button("حفظ") {
            val mm = et.text.toString().toDoubleOrNull()
            if (mm != null && mm in 10.0..200.0) {
                pxPerMm = 400.0 / mm
                prefs.edit().putFloat("pxPerMm", pxPerMm.toFloat()).apply()
                showHome()
            } else toast("أدخل رقماً بين 10 و200")
        }
        button("رجوع") { showHome() }
    }

    // ===== الاختبار =====
    private fun enterStage() { stage.visibility = View.VISIBLE; opto.shown = false; pad.visibility = View.GONE }
    private fun leaveStage() { stage.visibility = View.GONE; opto.shown = false; pad.visibility = View.GONE }

    private fun runEye(eye: String) {
        if (kCmPx <= 0) { toast("عاير المسافة أولاً"); return }
        if (meter?.error != null) { toast("الكاميرا: ${meter?.error}"); return }
        job?.cancel()
        job = lifecycleScope.launch {
            enterStage()
            try {
                val near = ArrayList<FarPointMath.Block>()
                var stroke: Double? = null
                for (s in FarPointMath.STROKES) {
                    val b = runBlock(FarPointMath.NEAR_CM, s, "اختبار حدّتك القريبة")
                    near.add(b)
                    if (b.passed) { stroke = s; break }
                }
                val far = ArrayList<FarPointMath.Block>()
                if (stroke != null) {
                    for (d in FarPointMath.FAR_CM) {
                        val b = runBlock(d, stroke, "اختبار النقطة البعيدة")
                        far.add(b)
                        if (b.passed) break
                    }
                }
                results[eye] = EyeResult(near, far, stroke, if (stroke == null) FarPointMath.Estimate(FarPointMath.Kind.NONE, null, null, null) else FarPointMath.estimate(far))
                leaveStage(); showResults()
            } catch (e: CancellationException) { throw e }
        }
    }

    private suspend fun runBlock(d: Int, stroke: Double, label: String): FarPointMath.Block {
        var correct = 0; var done = 0
        while (done < FarPointMath.TRIALS) {
            awaitPosition(d, label)
            val dir = (0..3).random()
            if (!showE(dir, d, stroke)) continue
            val a = askAnswer()
            done++
            if (a == dir) correct++
            if (correct >= FarPointMath.PASS) break
            if (done - correct >= FarPointMath.TRIALS - FarPointMath.PASS + 1) break
        }
        return FarPointMath.Block(d, correct, done, stroke)
    }

    private suspend fun awaitPosition(target: Int, label: String) {
        opto.shown = false; pad.visibility = View.GONE
        var okSince = 0L
        while (true) {
            val d = tracker.currentCm(kCmPx)
            val now = SystemClock.uptimeMillis()
            if (d == null) {
                okSince = 0
                setGuide("$label\nلا أرى وجهك. واجه الكاميرا الأمامية وأبعد كفّك قليلاً عن أنفك", "#F6C1BC")
            } else {
                val err = (d - target) / target
                if (abs(err) <= 0.06) {
                    if (okSince == 0L) okSince = now
                    setGuide(String.format(Locale.US, "$label\nثبّت مكانك ✓  (%.0f سم)", d), "#BFE6CC")
                    if (now - okSince >= 1000) return
                } else {
                    okSince = 0
                    val msg = if (err > 0) "اقترب" else "ابتعد"
                    setGuide(String.format(Locale.US, "$label\n$msg: أنت على %.0f سم والمطلوب %d سم", d, target), "#FFE3A3")
                }
            }
            debug.text = String.format(Locale.US, "قياس=%.1f  تتبع=%s", tracker.lastIpd, if (d == null) "لا" else "نعم")
            delay(100)
        }
    }

    private fun setGuide(text: String, bg: String) { guide.visibility = View.VISIBLE; guide.text = text; guide.setBackgroundColor(Color.parseColor(bg)) }

    /** يعرض الحرف 3 ثوانٍ؛ يرجع false إن ابتعد/اقترب المستخدم أكثر من 12% أو ضاع الوجه (المحاولة لا تُحسب). */
    private suspend fun showE(dir: Int, target: Int, stroke: Double): Boolean {
        val d0 = tracker.currentCm(kCmPx) ?: target.toDouble()
        guide.visibility = View.GONE
        opto.dir = dir; opto.unitPx = FarPointMath.unitPx(d0, stroke, pxPerMm); opto.shown = true
        var valid = true
        val t0 = SystemClock.uptimeMillis()
        while (SystemClock.uptimeMillis() - t0 < 3000) {
            val d = tracker.currentCm(kCmPx)
            if (d == null || abs(d - d0) / d0 > 0.12) valid = false
            delay(100)
        }
        opto.shown = false
        if (!valid) { setGuide("تحرّكتَ أثناء العرض. سنعيد المحاولة", "#FFE3A3"); delay(1200) }
        return valid
    }

    private suspend fun askAnswer(): Int {
        guide.visibility = View.GONE
        pad.visibility = View.VISIBLE
        val d = CompletableDeferred<Int>()
        answer = d
        val a = d.await()
        pad.visibility = View.GONE
        return a
    }

    // ===== النتائج =====
    private fun estText(e: FarPointMath.Estimate): String = when (e.kind) {
        FarPointMath.Kind.RANGE -> String.format(Locale.US, "قصر النظر نحو %.1f ديوبتر (من %.1f إلى %.1f)", e.m, e.lo, e.hi)
        FarPointMath.Kind.BELOW -> String.format(Locale.US, "أقل من %.1f ديوبتر (سليم أو بعيد النظر أو قصر نظر خفيف جداً)", e.m)
        FarPointMath.Kind.ABOVE -> String.format(Locale.US, "أعلى من %.1f ديوبتر (قصر نظر كبير محتمل)", e.m)
        FarPointMath.Kind.NONE -> "لا نتيجة (لم تُقرأ حتى أكبر حرف عند 40 سم)"
    }

    private fun showResults() {
        clearContent()
        title("النتائج")
        val json = StringBuilder("{\"app\":\"farpoint_android_v1\",\"tol_per_stroke\":${FarPointMath.TOL_PER_STROKE_D},\"k\":$kCmPx,\"pxPerMm\":$pxPerMm,\"results\":{")
        var first = true
        for ((eye, r) in results) {
            para(if (eye == "OD") "العين اليمنى" else "العين اليسرى", 20f)
            val sb = StringBuilder()
            sb.append("حدة قريبة (40 سم):\n")
            r.near.forEach { sb.append(String.format(Locale.US, "  حرف %.1f دقيقة: %d من %d\n", it.stroke, it.correct, it.n)) }
            if (r.stroke != null) {
                sb.append(String.format(Locale.US, "حجم الاختبار: %.1f دقيقة قوسية\nالمسح:\n", r.stroke))
                r.far.forEach { sb.append(String.format(Locale.US, "  %d سم: %d من %d\n", it.d, it.correct, it.n)) }
            }
            para(sb.toString(), 15f)
            para(estText(r.est), 20f)
            if (!first) json.append(","); first = false
            json.append("\"$eye\":{\"near\":[${r.near.joinToString(",") { "{\"s\":${it.stroke},\"c\":${it.correct},\"n\":${it.n}}" }}],")
            json.append("\"far\":[${r.far.joinToString(",") { "{\"d\":${it.d},\"s\":${it.stroke},\"c\":${it.correct},\"n\":${it.n}}" }}],")
            json.append("\"kind\":\"${r.est.kind}\",\"m\":${r.est.m},\"lo\":${r.est.lo},\"hi\":${r.est.hi}}")
        }
        json.append("}}")
        para("تقدير تجريبي بلا استجماتزم، يفترض تسامح تشوّش 0.30 ديوبتر لكل دقيقة قوسية من عرض الخط (افتراض لم يُتحقق منه). قارنه بقياس حديث.", 14f)
        button("انسخ النتيجة للإرسال") {
            val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("farpoint", json.toString())); toast("تم النسخ")
        }
        button("اختبر العين الأخرى / رجوع") { showHome() }
    }
}
