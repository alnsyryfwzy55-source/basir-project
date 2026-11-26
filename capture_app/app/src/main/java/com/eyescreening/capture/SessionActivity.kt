package com.eyescreening.capture

import android.app.AlertDialog
import android.content.ContentValues
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.core.content.FileProvider
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.util.concurrent.Executors
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * شاشة الجلسة بعد التصوير: كل الخانات مع صورها وحالتها، وتعديل القص بالسحب والتقريب، وحذف أو إعادة تصوير أي صورة.
 * لا تُعتمد الجلسة وفيها خانة ناقصة: الحذف يطلب صورة بديلة فوراً. الاعتماد ينتج حزمة جلسة (zip) تُسلَّم للمنصة. لا نتائج طبية هنا.
 */
class SessionActivity : ComponentActivity() {
    companion object { const val EXTRA_SESSION = "session"; const val EXTRA_RETURN = CaptureActivity.EXTRA_RETURN }
    private val returnMode get() = intent.getBooleanExtra(EXTRA_RETURN, false)

    private lateinit var dir: File
    private lateinit var session: SessionData
    private lateinit var proto: ExamProtocol
    private lateinit var analyzer: ShotAnalyzer
    private val worker = Executors.newSingleThreadExecutor()
    private val dispatcher = worker.asCoroutineDispatcher()
    private val thumbs = HashMap<String, Bitmap>()
    private val suggested = HashMap<String, NRect>()

    private lateinit var crop: CropView
    private lateinit var tvSummary: TextView
    private lateinit var tvInfo: TextView
    private lateinit var strip: LinearLayout
    private lateinit var bPrimary: TextView
    private lateinit var busy: TextView
    private var selected: ShotEntry? = null
    private var shownKey: String? = null
    private var token = 0

    private fun dp(v: Number) = Ui.dp(this, v)
    private fun toast(t: String) = Toast.makeText(this, t, Toast.LENGTH_SHORT).show()
    private fun key(s: ShotEntry) = "${s.step}#${s.slot}"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        window.statusBarColor = Ui.BG_DARK; window.navigationBarColor = Ui.BG_DARK
        try {
            dir = File(intent.getStringExtra(EXTRA_SESSION) ?: "")
            session = SessionIO.load(dir)
            proto = ExamProtocols.load(this, session.protocolId)
        } catch (e: Exception) { toast("تعذر فتح الجلسة: ${e.message}"); finish(); return }
        analyzer = ShotAnalyzer(this)
        buildUi()
        refresh()
        prepare()
    }

    override fun onDestroy() {
        super.onDestroy()
        if (::analyzer.isInitialized) worker.execute { analyzer.close() }
        worker.shutdown()
    }

    // ---------------------------------------------------------------- واجهة
    private fun smallBtn(text: String, onClick: () -> Unit): TextView = TextView(this).apply {
        this.text = text; textSize = 13f; gravity = Gravity.CENTER; setTextColor(Color.WHITE)
        setPadding(dp(6), dp(11), dp(6), dp(11))
        background = Ui.pressable(Ui.bg(this@SessionActivity, Ui.SURFACE_DARK, 16f)); isClickable = true
        setOnClickListener { onClick() }
    }

    private fun buildUi() {
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Ui.BG_DARK) }
        val head = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(14), dp(12), dp(14), dp(2)) }
        head.addView(Ui.roundButton(this, "✕", 42) { finish() })
        head.addView(Ui.tv(this, "مراجعة الجلسة", 18f, Color.WHITE, true).apply { gravity = Gravity.CENTER }, Ui.lp(0, -2, 1f))
        head.addView(View(this), Ui.lp(dp(42), 1))
        root.addView(head)
        tvSummary = Ui.tv(this, "", 14f, Color.parseColor("#9FB0BE")).apply { gravity = Gravity.CENTER; setPadding(dp(16), 0, dp(16), dp(6)) }
        root.addView(tvSummary)

        strip = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(dp(10), dp(2), dp(10), dp(6)); gravity = Gravity.CENTER_VERTICAL }
        root.addView(HorizontalScrollView(this).apply { addView(strip); isHorizontalScrollBarEnabled = false })

        crop = CropView(this).apply { aspect = proto.cropAspect }
        val box = FrameLayout(this)
        box.addView(crop, FrameLayout.LayoutParams(-1, -1))
        busy = Ui.tv(this, "جارٍ تجهيز الصور…", 15f, Color.WHITE, true).apply { gravity = Gravity.CENTER; setPadding(dp(14), dp(8), dp(14), dp(8)); background = Ui.bg(this@SessionActivity, Color.argb(190, 0, 0, 0), 16f) }
        box.addView(busy, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        root.addView(box, Ui.lp(-1, 0, 1f))

        tvInfo = Ui.tv(this, "", 12f, Color.parseColor("#9FB0BE")).apply { gravity = Gravity.CENTER; setPadding(dp(14), dp(6), dp(14), dp(2)) }
        root.addView(tvInfo)
        val acts = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(dp(12), dp(4), dp(12), dp(4)) }
        fun add(b: TextView) = acts.addView(b, Ui.lp(0, -2, 1f).also { it.setMargins(dp(3), 0, dp(3), 0) })
        add(smallBtn("↺ ضبط") { crop.reset(selected?.let { suggested[key(it)] }) })
        add(smallBtn("⧉ للكل") { applyAll() })
        add(smallBtn("🔁 إعادة") { selected?.let { retake(it) } })
        add(smallBtn("🗑 حذف") { selected?.let { delete(it) } })
        root.addView(acts)
        bPrimary = Ui.button(this, "") { onPrimary() }
        root.addView(bPrimary, Ui.lp(-1, -2).also { it.setMargins(dp(16), dp(6), dp(16), dp(16)) })
        setContentView(root)
    }

    /** يعيد بناء شريط الخانات والملخص وزر الإجراء الرئيسي من حالة الجلسة. */
    private fun refresh() {
        strip.removeAllViews()
        val missing = session.missing(proto)
        for (st in proto.steps) {
            strip.addView(Ui.tv(this, st.titleAr, 12f, Color.parseColor("#9FB0BE"), true).apply { setPadding(dp(8), 0, dp(6), 0) })
            for (i in 0 until st.shots) {
                val e = session.entry(st.id, i)
                val card = FrameLayout(this)
                val sel = e != null && selected?.let { key(it) == key(e) } == true
                card.background = Ui.bg(this, Ui.SURFACE_DARK, 12f, if (sel) Ui.ACCENT else Color.TRANSPARENT, 3f)
                if (e != null) {
                    card.addView(ImageView(this).apply { scaleType = ImageView.ScaleType.CENTER_CROP; thumbs[key(e)]?.let { setImageBitmap(it) }; setPadding(dp(3), dp(3), dp(3), dp(3)) },
                        FrameLayout.LayoutParams(-1, -1))
                    card.addView(Ui.tv(this, (if (e.tier == "A") "A" else e.tier) + (if (e.source == "gallery") " 🖼" else ""), 10f, Color.WHITE, true).apply {
                        setPadding(dp(5), dp(1), dp(5), dp(1)); background = Ui.bg(this@SessionActivity, if (e.tier == "A") Ui.OK else Ui.ACCENT, 8f)
                    }, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.END).also { it.setMargins(dp(4), dp(4), dp(4), dp(4)) })
                    card.setOnClickListener { select(e) }
                } else {
                    card.addView(Ui.tv(this, "＋", 24f, Ui.BAD, true).apply { gravity = Gravity.CENTER }, FrameLayout.LayoutParams(-1, -1))
                    card.setOnClickListener { resumeCapture(st.id) }
                }
                strip.addView(card, Ui.lp(dp(64), dp(64)).also { it.setMargins(dp(3), 0, dp(3), 0) })
            }
        }
        val total = proto.steps.sumOf { it.shots }; val have = total - missing.values.sum()
        tvSummary.text = "الصور المقبولة: $have من $total" + (if (session.rejected.isNotEmpty()) " · مرفوضة: ${session.rejected.size}" else "")
        if (missing.isEmpty()) { bPrimary.text = "اعتماد الجلسة وتصديرها"; bPrimary.background = Ui.pressable(Ui.bg(this, Ui.PRIMARY, 28f)) }
        else { bPrimary.text = "أكمل التصوير (ينقص ${missing.values.sum()})"; bPrimary.background = Ui.pressable(Ui.bg(this, Ui.BAD, 28f)) }
        val e = selected
        tvInfo.text = if (e == null) "اختر صورة من الشريط" else "${proto.steps.firstOrNull { it.id == e.step }?.titleAr ?: e.step} · الخانة ${e.slot + 1} · " +
            (if (e.tier == "A") "دقة مطابقة (A)" else "دقة أقل (B)") + " · ${String.format(java.util.Locale.US, "%.0f", e.pxPerMm)} بكسل/ملم · " + (if (e.source == "gallery") "من المعرض" else "كاميرا")
    }

    private fun select(e: ShotEntry) {
        saveCurrentCrop()
        selected = e; shownKey = null
        val my = ++token
        refresh()
        lifecycleScope.launch {
            val bmp = withContext(dispatcher) { analyzer.load(File(dir, e.file)) }
            if (my != token || bmp == null) return@launch
            crop.setImage(bmp, e.cropNorm ?: suggested[key(e)] ?: defaultCrop(bmp))
            shownKey = key(e); busy.visibility = View.GONE
        }
    }

    private fun defaultCrop(bmp: Bitmap) = CropMath.fit(bmp.width * 0.1, bmp.height * 0.3, bmp.width * 0.9, bmp.height * 0.55, proto.cropAspect, bmp.width, bmp.height)

    private fun saveCurrentCrop() {
        val k = shownKey ?: return
        session.shots.firstOrNull { key(it) == k }?.cropNorm = crop.getNorm()
        SessionIO.save(dir, session)
    }

    private fun applyAll() {
        val n = crop.getNorm() ?: return
        session.shots.forEach { it.cropNorm = n }
        SessionIO.save(dir, session); toast("طُبّق هذا القص على كل الصور")
    }

    /** يجهّز المصغّرات والقص المقترح لكل الصور، ثم يعرض أولاها. */
    private fun prepare() {
        lifecycleScope.launch {
            for (s in session.shots.toList()) {
                withContext(dispatcher) {
                    val bmp = analyzer.load(File(dir, s.file)) ?: return@withContext
                    thumbs[key(s)] = Bitmap.createScaledBitmap(bmp, 160, (160f * bmp.height / bmp.width).toInt().coerceAtLeast(1), true)
                    val f = analyzer.landmarks(bmp)
                    if (f != null) suggested[key(s)] = analyzer.suggestCrop(f, bmp.width, bmp.height, proto.cropAspect)
                }
                refresh()
                if (selected == null) select(s)
            }
            if (selected == null) busy.text = "لا توجد صور بعد"
        }
    }

    // ---------------------------------------------------------------- حذف وإعادة تصوير واستكمال
    private fun moveToDeleted(e: ShotEntry) {
        val d = File(dir, "deleted").also { it.mkdirs() }
        val f = File(dir, e.file)
        if (f.exists() && !f.renameTo(File(d, "${System.currentTimeMillis()}_${f.name}"))) f.delete()
    }

    private fun delete(e: ShotEntry) {
        AlertDialog.Builder(this).setTitle("حذف الصورة؟").setMessage("ستبقى الخانة فارغة ويلزم تصوير بديلة قبل اعتماد الجلسة.")
            .setPositiveButton("حذف وتصوير بديلة") { _, _ -> removeAndRetake(e) }
            .setNegativeButton("إلغاء", null).show()
    }

    private fun retake(e: ShotEntry) = removeAndRetake(e)

    private fun removeAndRetake(e: ShotEntry) {
        session.remove(e.step, e.slot); moveToDeleted(e)
        thumbs.remove(key(e)); selected = null; shownKey = null
        SessionIO.save(dir, session)
        resumeCapture(e.step)
    }

    private fun resumeCapture(step: String) {
        saveCurrentCrop()
        startActivity(Intent(this, CaptureActivity::class.java).putExtra(CaptureActivity.EXTRA_SESSION, dir.absolutePath).putExtra(CaptureActivity.EXTRA_STEP, step)
            .putExtra(CaptureActivity.EXTRA_RETURN, returnMode).addFlags(Intent.FLAG_ACTIVITY_FORWARD_RESULT))
        finish()
    }

    private fun onPrimary() {
        val missing = session.missing(proto)
        if (missing.isNotEmpty()) resumeCapture(missing.keys.first()) else finalizeSession()
    }

    // ---------------------------------------------------------------- الاعتماد والتصدير
    private fun relDir() = "Pictures/EyePlatform/${session.sessionId}"

    private fun newImageUri(name: String) = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues().apply {
        put(MediaStore.MediaColumns.DISPLAY_NAME, name); put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg")
        if (Build.VERSION.SDK_INT >= 29) put(MediaStore.MediaColumns.RELATIVE_PATH, relDir())
    })

    private fun finalizeSession() {
        saveCurrentCrop()
        busy.text = "جارٍ إنتاج الحزمة…"; busy.visibility = View.VISIBLE
        lifecycleScope.launch {
            val zip = withContext(dispatcher) {
                try {
                    val cropsDir = File(dir, "crops").also { it.mkdirs() }
                    for (s in session.shots) {
                        val bmp = analyzer.load(File(dir, s.file), 4200) ?: continue
                        val nr = s.cropNorm ?: defaultCrop(bmp)
                        s.cropNorm = nr
                        val px = CropMath.toPixels(nr, bmp.width, bmp.height)
                        val cropped = Bitmap.createBitmap(bmp, px[0], px[1], px[2], px[3])
                        val cf = File(cropsDir, s.file.removeSuffix(".jpg") + "_crop.jpg")
                        cf.outputStream().use { cropped.compress(Bitmap.CompressFormat.JPEG, 95, it) }
                        val base = "${session.sessionId}_${s.file.removeSuffix(".jpg")}"
                        try {
                            newImageUri("${base}_crop.jpg")?.let { u -> contentResolver.openOutputStream(u)?.use { o -> cf.inputStream().use { it.copyTo(o) } } }
                            newImageUri("${base}_orig.jpg")?.let { u -> contentResolver.openOutputStream(u)?.use { o -> File(dir, s.file).inputStream().use { it.copyTo(o) } } }
                        } catch (_: Exception) { /* المعرض اختياري؛ الحزمة هي الأصل */ }
                    }
                    session.finalized = true
                    SessionIO.save(dir, session)
                    val out = File(getExternalFilesDir(null), "exports").also { it.mkdirs() }
                    val z = File(out, "${session.sessionId}.zip")
                    ZipOutputStream(z.outputStream().buffered()).use { zo ->
                        fun put(name: String, f: File) { zo.putNextEntry(ZipEntry(name)); f.inputStream().use { it.copyTo(zo) }; zo.closeEntry() }
                        zo.putNextEntry(ZipEntry("session.json")); zo.write(session.toPackageJson().toString(2).toByteArray(Charsets.UTF_8)); zo.closeEntry()
                        for (s in session.shots) { put("shots/${s.file}", File(dir, s.file)); File(cropsDir, s.file.removeSuffix(".jpg") + "_crop.jpg").takeIf { it.exists() }?.let { put("crops/${it.name}", it) } }
                    }
                    z
                } catch (e: Exception) { null }
            }
            busy.visibility = View.GONE
            if (zip == null) { toast("تعذر إنتاج الحزمة"); return@launch }
            showDone(zip)
        }
    }

    private fun showDone(zip: File) {
        if (returnMode) {                                                  // مضمَّن في «بصير»: نعيد مسار الحزمة وتستوردها المنصة محلياً
            setResult(RESULT_OK, Intent().putExtra("package", zip.absolutePath)); finish(); return
        }
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(28), dp(20), dp(24)) }
        val banner = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; background = Ui.bg(this@SessionActivity, Ui.OK, 24f); setPadding(dp(18), dp(24), dp(18), dp(24)) }
        banner.addView(Ui.tv(this, "✓", 46f, Color.WHITE, true).apply { gravity = Gravity.CENTER })
        banner.addView(Ui.tv(this, "الجلسة جاهزة للمنصة", 24f, Color.WHITE, true).apply { gravity = Gravity.CENTER })
        page.addView(banner)
        val a = session.shots.count { it.tier == "A" }; val b = session.shots.count { it.tier == "B" }
        val lines = proto.steps.joinToString("\n") { st -> "• ${st.titleAr}: ${session.slotsOf(st.id).size} صور مقبولة" } +
            "\n\nدقة مطابقة (A): $a" + (if (b > 0) " · دقة أقل (B): $b" else "") + "\nمن المعرض: ${session.shots.count { it.source == "gallery" }}" +
            "\nصور مرفوضة وسُجّلت أسبابها: ${session.rejected.size}"
        page.addView(Ui.tv(this, lines, 16f, Color.WHITE).apply { setPadding(dp(4), dp(18), dp(4), dp(10)); setLineSpacing(0f, 1.25f) })
        page.addView(Ui.tv(this, "الحزمة: ${zip.name} (${String.format(java.util.Locale.US, "%.1f", zip.length() / 1048576.0)} ميغابايت)\nلا تتضمن الحزمة أي نتيجة طبية؛ القياس والقرار في منصة بصير. نُسخت الصور والمقصوصات إلى المعرض (${relDir()}).",
            13f, Color.parseColor("#9FB0BE")).apply { setPadding(dp(4), 0, dp(4), dp(14)); setLineSpacing(0f, 1.2f) })
        page.addView(Ui.button(this, "مشاركة الحزمة") { share(zip) }, Ui.lp(-1, -2))
        page.addView(Ui.button(this, "فحص جديد", false, Ui.ACCENT) {
            startActivity(Intent(this, CaptureActivity::class.java).putExtra(CaptureActivity.EXTRA_PROTOCOL, proto.id)); finish()
        }, Ui.lp(-1, -2).also { it.topMargin = dp(10) })
        page.addView(Ui.button(this, "الصفحة الرئيسية", false) {
            startActivity(Intent(this, HomeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP)); finish()
        }, Ui.lp(-1, -2).also { it.topMargin = dp(10) })
        setContentView(ScrollView(this).apply { setBackgroundColor(Ui.BG_DARK); addView(page) })
    }

    private fun share(zip: File) {
        try {
            val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", zip)
            startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("application/zip").putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), "مشاركة حزمة الجلسة"))
        } catch (e: Exception) { toast("تعذرت المشاركة: ${e.message}") }
    }
}
