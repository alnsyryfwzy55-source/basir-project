package com.eyescreening.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.components.containers.NormalizedLandmark
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker
import java.io.File
import kotlin.math.roundToInt

/** تحليل صورة محفوظة: تحميل بالاتجاه الصحيح، معالم الوجه، قصاصة العينين المقترحة، وتحليل كل عين. استدعِه من خيط واحد فقط. */
class ShotAnalyzer(ctx: Context) {
    private var lm: FaceLandmarker? = null
    var error: String? = null
        private set

    init {
        try {
            val base = BaseOptions.builder().setModelAssetPath("face_landmarker.task").build()
            lm = FaceLandmarker.createFromOptions(ctx, FaceLandmarker.FaceLandmarkerOptions.builder()
                .setBaseOptions(base).setRunningMode(RunningMode.IMAGE).setNumFaces(1).build())
        } catch (e: Exception) { error = "model: ${e.message}" }
    }

    fun close() { try { lm?.close() } catch (_: Exception) {} }

    /** معامل التصغير الذي استُعمل في آخر load (لتصحيح قياسات البكسل إلى الدقة الأصلية). */
    var lastSample = 1
        private set

    /** يحمّل الصورة بالاتجاه الصحيح (EXIF) وبحيث لا يتجاوز الضلع الطويل maxW تقريباً. */
    fun load(file: File, maxW: Int = 2600): Bitmap? {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.absolutePath, o)
        var sample = 1
        while (maxOf(o.outWidth, o.outHeight) / sample > maxW) sample *= 2
        lastSample = sample
        val bmp = BitmapFactory.decodeFile(file.absolutePath, BitmapFactory.Options().apply { inSampleSize = sample }) ?: return null
        val orient = try { android.media.ExifInterface(file.absolutePath).getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION, 1) } catch (_: Exception) { 1 }
        val deg = when (orient) { 6 -> 90f; 3 -> 180f; 8 -> 270f; else -> 0f }
        return if (deg != 0f) Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, Matrix().apply { postRotate(deg) }, true) else bmp
    }

    fun landmarks(bmp: Bitmap): List<NormalizedLandmark>? {
        val f = lm?.detect(BitmapImageBuilder(bmp).build())?.faceLandmarks() ?: return null
        return if (f.isEmpty() || f[0].size < 478) null else f[0]
    }

    private fun pt(f: List<NormalizedLandmark>, i: Int, w: Int, h: Int) = Pt(f[i].x() * w.toDouble(), f[i].y() * h.toDouble())

    private fun irisR(f: List<NormalizedLandmark>, base: Int, w: Int, h: Int): Double =
        maxOf(FaceMetrics.dist(pt(f, base + 1, w, h), pt(f, base + 3, w, h)), FaceMetrics.dist(pt(f, base + 2, w, h), pt(f, base + 4, w, h))) / 2

    /** قصاصة مقترحة: العينان والحاجبان بنسبة aspect، كنسب من 0..1. */
    fun suggestCrop(f: List<NormalizedLandmark>, w: Int, h: Int, aspect: Double): NRect {
        val xs = ArrayList<Double>(); val ys = ArrayList<Double>()
        for (i in intArrayOf(33, 133, 263, 362)) xs.add(pt(f, i, w, h).x)
        for (i in intArrayOf(70, 63, 105, 66, 107, 336, 296, 334, 293, 300, 145, 374)) ys.add(pt(f, i, w, h).y)
        val l = xs.min(); val r = xs.max(); val t = ys.min(); val b = ys.max()
        val padX = (r - l) * 0.18; val padY = (b - t) * 0.30
        return CropMath.fit(l - padX, t - padY, r + padX, b + padY, aspect, w, h)
    }

    /** انعكاس الفلاش داخل قرص القزحية بالدقة الأصلية. */
    private fun glintAt(bmp: Bitmap, iris: Pt, r: Double): Boolean {
        val x0 = (iris.x - r).roundToInt().coerceIn(0, bmp.width - 2); val y0 = (iris.y - r).roundToInt().coerceIn(0, bmp.height - 2)
        val sw = (2 * r).roundToInt().coerceAtLeast(4).coerceAtMost(bmp.width - x0); val sh = (2 * r).roundToInt().coerceAtLeast(4).coerceAtMost(bmp.height - y0)
        val px = IntArray(sw * sh); Bitmap.createBitmap(bmp, x0, y0, sw, sh).getPixels(px, 0, sw, 0, 0, sw, sh)
        return GlintCheck.present(px, sw, sh, iris.x - x0, iris.y - y0, r)
    }

    /** قياسات الجودة لصورة محفوظة (لا حكم طبي). sample: معامل التصغير عند التحميل، لإرجاع قطر القزحية إلى الدقة الأصلية. */
    fun measure(bmp: Bitmap, f: List<NormalizedLandmark>?, sample: Int): Measurements {
        val w = bmp.width; val h = bmp.height
        val longSide = maxOf(w, h) * sample
        if (f == null) return Measurements.none(longSide)
        fun p(i: Int) = pt(f, i, w, h)
        val iR = p(FaceMetrics.IRIS_R); val iL = p(FaceMetrics.IRIS_L)
        val inside = listOf(FaceMetrics.R_OUT, FaceMetrics.R_IN, FaceMetrics.L_OUT, FaceMetrics.L_IN, FaceMetrics.R_UP, FaceMetrics.R_LO, FaceMetrics.L_UP, FaceMetrics.L_LO)
            .all { val q = p(it); q.x in 0.02 * w..0.98 * w && q.y in 0.02 * h..0.98 * h }
        val irisDiam = (irisR(f, 468, w, h) + irisR(f, 473, w, h)) * sample   // متوسط القطرين = مجموع نصفي القطر
        val earR = FaceMetrics.ear(p(FaceMetrics.R_UP), p(FaceMetrics.R_LO), p(FaceMetrics.R_OUT), p(FaceMetrics.R_IN))
        val earL = FaceMetrics.ear(p(FaceMetrics.L_UP), p(FaceMetrics.L_LO), p(FaceMetrics.L_OUT), p(FaceMetrics.L_IN))
        val sharps = ArrayList<Double>(); val lumas = ArrayList<Double>(); var over = 0.0
        for ((o, i) in listOf(FaceMetrics.R_OUT to FaceMetrics.R_IN, FaceMetrics.L_OUT to FaceMetrics.L_IN)) {
            val a = p(o); val b = p(i)
            val cx = (a.x + b.x) / 2; val cy = (a.y + b.y) / 2
            val side = (FaceMetrics.dist(a, b) * 1.4).coerceAtLeast(16.0)
            val x0 = (cx - side / 2).roundToInt().coerceIn(0, w - 2); val y0 = (cy - side / 2).roundToInt().coerceIn(0, h - 2)
            val sw = side.roundToInt().coerceAtMost(w - x0).coerceAtLeast(2); val sh = side.roundToInt().coerceAtMost(h - y0).coerceAtLeast(2)
            val roi = Bitmap.createScaledBitmap(Bitmap.createBitmap(bmp, x0, y0, sw, sh), 100, 100, true)   // 100×100 كما في المعاينة الحية ليتوافق المقياس
            val px = IntArray(100 * 100); roi.getPixels(px, 0, 100, 0, 0, 100, 100)
            val g = IntArray(px.size) { k -> val c = px[k]; (0.299 * ((c shr 16) and 255) + 0.587 * ((c shr 8) and 255) + 0.114 * (c and 255)).toInt() }
            sharps.add(FaceMetrics.laplacianVar(g, 100, 100)); lumas.add(FaceMetrics.meanLuma(g)); over = maxOf(over, FaceMetrics.overexposedFraction(g))
        }
        return Measurements(
            true, inside, longSide, irisDiam,
            FaceMetrics.rollDeg(iR, iL), FaceMetrics.yawProxy(p(FaceMetrics.NOSE), p(FaceMetrics.R_OUT), p(FaceMetrics.L_OUT)),
            earR, earL, sharps[0], sharps[1],
            FaceMetrics.gazeH(iR, p(FaceMetrics.R_OUT), p(FaceMetrics.R_IN)), FaceMetrics.gazeH(iL, p(FaceMetrics.L_OUT), p(FaceMetrics.L_IN)),
            FaceMetrics.gazeV(iR, p(FaceMetrics.R_UP), p(FaceMetrics.R_LO)), FaceMetrics.gazeV(iL, p(FaceMetrics.L_UP), p(FaceMetrics.L_LO)),
            lumas.average(), over,
            glintAt(bmp, iR, irisR(f, 468, w, h)), glintAt(bmp, iL, irisR(f, 473, w, h)),
        )
    }

    /** يحمّل ويقيس ويفحص ملفاً في خطوة واحدة. */
    fun validate(file: File, st: ExamStep, c: ValidatorConfig, allowTierB: Boolean): Verdict {
        val bmp = load(file, 4200) ?: return Verdict(false, "-", 0.0, listOf(Reject.UNREADABLE))
        val m = measure(bmp, landmarks(bmp), lastSample)
        return ShotValidator.check(m, c, st.openEyes, st.checkGazeV, st.checkGazeH, allowTierB, st.requireGlint)
    }
}
