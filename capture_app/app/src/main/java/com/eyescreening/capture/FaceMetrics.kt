package com.eyescreening.capture

import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot

data class Pt(val x: Double, val y: Double)

/** مقاييس جودة اللقطة من معالم الوجه (فهارس MediaPipe Face Mesh). منطق خالص قابل للاختبار. كل النقاط بالبكسل. */
object FaceMetrics {
    const val IRIS_R = 468; const val IRIS_L = 473
    const val R_OUT = 33; const val R_IN = 133; const val R_UP = 159; const val R_LO = 145
    const val L_OUT = 263; const val L_IN = 362; const val L_UP = 386; const val L_LO = 374
    const val NOSE = 1

    fun dist(a: Pt, b: Pt): Double = hypot(a.x - b.x, a.y - b.y)

    /** نسبة انفتاح العين: ارتفاع الجفنين ÷ عرض العين. الرمش يقارب 0، والعين المفتوحة نحو 0.2 إلى 0.35. */
    fun ear(up: Pt, lo: Pt, c1: Pt, c2: Pt): Double {
        val w = dist(c1, c2)
        return if (w < 1e-6) 0.0 else dist(up, lo) / w
    }

    /** ميلان الخط بين الحدقتين عن الأفق بالدرجات في (-90, 90]. */
    fun rollDeg(a: Pt, b: Pt): Double {
        var ang = Math.toDegrees(atan2(b.y - a.y, b.x - a.x))
        while (ang > 90) ang -= 180
        while (ang < -90) ang += 180
        return ang
    }

    /** مؤشر دوران الرأس: صفر عند المواجهة، يزداد بالدوران (فرق بعد الأنف عن زاويتي العينين الخارجيتين). */
    fun yawProxy(nose: Pt, rOut: Pt, lOut: Pt): Double {
        val dr = dist(nose, rOut); val dl = dist(nose, lOut)
        val s = dr + dl
        return if (s < 1e-6) 0.0 else (dr - dl) / s
    }

    /** تباين لابلاس (تباين حاد) على صورة رمادية w×h؛ أعلى = أحدّ. مستقل عن الدقة إن أُخذت المنطقة بحجم ثابت. */
    fun laplacianVar(gray: IntArray, w: Int, h: Int): Double {
        if (w < 3 || h < 3) return 0.0
        var sum = 0.0; var sum2 = 0.0; var n = 0
        for (y in 1 until h - 1) for (x in 1 until w - 1) {
            val i = y * w + x
            val l = (4 * gray[i] - gray[i - 1] - gray[i + 1] - gray[i - w] - gray[i + w]).toDouble()
            sum += l; sum2 += l * l; n++
        }
        val m = sum / n
        return sum2 / n - m * m
    }

    fun overexposedFraction(gray: IntArray, thr: Int = 250): Double =
        if (gray.isEmpty()) 0.0 else gray.count { it >= thr }.toDouble() / gray.size

    fun meanLuma(gray: IntArray): Double = if (gray.isEmpty()) 0.0 else gray.average()

    /** موضع القزحية أفقياً بين زاويتي العين (0 عند الزاوية الخارجية، 1 عند الداخلية؛ ≈0.5 عند النظر المستقيم). */
    fun gazeH(iris: Pt, outer: Pt, inner: Pt): Double {
        val vx = inner.x - outer.x; val vy = inner.y - outer.y
        val n = vx * vx + vy * vy
        return if (n < 1e-9) 0.5 else ((iris.x - outer.x) * vx + (iris.y - outer.y) * vy) / n
    }

    /** موضع القزحية عمودياً بين الجفنين (0 عند العلوي، 1 عند السفلي). */
    fun gazeV(iris: Pt, up: Pt, lo: Pt): Double {
        val h = lo.y - up.y
        return if (abs(h) < 1e-6) 0.5 else (iris.y - up.y) / h
    }
}

/** لقطة واحدة من القياسات. الحقول بعد luma اختيارية لتوافق الاختبارات القديمة. */
data class Quality(
    val face: Boolean, val cornersInside: Boolean, val ipdFrac: Double, val rollDeg: Double, val yaw: Double,
    val ear: Double, val sharp: Double, val overexp: Double, val luma: Double,
    val earR: Double = ear, val earL: Double = ear, val sharpR: Double = sharp, val sharpL: Double = sharp,
    val gazeHR: Double = 0.5, val gazeHL: Double = 0.5, val gazeVR: Double = 0.5, val gazeVL: Double = 0.5,
)

enum class Problem(val ar: String) {
    NO_FACE("لا أرى وجهك"),
    CORNERS("حرّك الهاتف ليظهر العينان كاملتين"),
    TOO_FAR("اقترب قليلاً"),
    TOO_CLOSE("ابتعد قليلاً"),
    ROLL("اعدل ميلان الرأس"),
    YAW("واجه الكاميرا"),
    GAZE("انظر مباشرة إلى عدسة الكاميرا"),
    EYES_CLOSED("افتح عينيك"),
    BLUR("ثبّت الهاتف"),
    BURNT("ابتعد قليلاً، الإضاءة قوية"),
    DARK("الصورة مظلمة، زد الإضاءة"),
}

/** عتبات مبدئية (غير مُتحقَّق منها بعد). ipdFrac: نسبة المسافة بين الحدقتين إلى عرض الإطار. gazeHMax/gazeVMax: أقصى انحراف عن منتصف العين. */
data class GateConfig(
    val ipdFracMin: Double = 0.32, val ipdFracMax: Double = 0.55, val rollMaxDeg: Double = 6.0, val yawMax: Double = 0.12,
    val earMin: Double = 0.10, val sharpMin: Double = 25.0, val overexpMax: Double = 0.03, val lumaMin: Double = 45.0, val lumaMax: Double = 215.0,
    val gazeHMax: Double = 0.14, val gazeVMax: Double = 0.30,
)

/** نتيجة معيار واحد لعرضه على الشاشة. */
data class Check(val key: String, val label: String, val ok: Boolean, val value: String)

object Gate {
    private fun earOf(q: Quality, open: String) = when (open) { "right" -> q.earR; "left" -> q.earL; else -> q.ear }
    private fun sharpOf(q: Quality, open: String) = when (open) { "right" -> q.sharpR; "left" -> q.sharpL; else -> q.sharp }
    private fun gazeHOff(q: Quality, open: String) = when (open) {
        "right" -> abs(q.gazeHR - 0.5); "left" -> abs(q.gazeHL - 0.5); else -> (abs(q.gazeHR - 0.5) + abs(q.gazeHL - 0.5)) / 2 }
    private fun gazeVOff(q: Quality, open: String) = when (open) {
        "right" -> abs(q.gazeVR - 0.5); "left" -> abs(q.gazeVL - 0.5); else -> (abs(q.gazeVR - 0.5) + abs(q.gazeVL - 0.5)) / 2 }

    /** open: "both" | "right" | "left" = العين/العينان المفتوحتان (المغطاة لا تُحكم). checkGazeV: فحص النظر العمودي للنظرة المستقيمة فقط. */
    fun firstProblem(q: Quality, c: GateConfig = GateConfig(), open: String = "both", checkGazeV: Boolean = true, checkGazeH: Boolean = true): Problem? = when {
        !q.face -> Problem.NO_FACE
        !q.cornersInside -> Problem.CORNERS
        q.ipdFrac < c.ipdFracMin -> Problem.TOO_FAR
        q.ipdFrac > c.ipdFracMax -> Problem.TOO_CLOSE
        abs(q.rollDeg) > c.rollMaxDeg -> Problem.ROLL
        abs(q.yaw) > c.yawMax -> Problem.YAW
        (checkGazeH && gazeHOff(q, open) > c.gazeHMax) || (checkGazeV && gazeVOff(q, open) > c.gazeVMax) -> Problem.GAZE
        earOf(q, open) < c.earMin -> Problem.EYES_CLOSED
        q.overexp > c.overexpMax -> Problem.BURNT
        q.luma < c.lumaMin -> Problem.DARK
        q.luma > c.lumaMax -> Problem.BURNT
        sharpOf(q, open) < c.sharpMin -> Problem.BLUR
        else -> null
    }

    /** معايير للشاشة (رقائق ✓/✗). */
    fun checks(q: Quality, c: GateConfig = GateConfig(), open: String = "both", checkGazeV: Boolean = true, checkGazeH: Boolean = true): List<Check> {
        val f = { v: Double, d: Int -> "%.${d}f".format(java.util.Locale.US, v) }
        return listOf(
            Check("eyes", "العينان", q.face && q.cornersInside, if (!q.face) "غير ظاهر" else if (q.cornersInside) "داخل الإطار" else "خارج الإطار"),
            Check("dist", "المسافة", q.face && q.ipdFrac in c.ipdFracMin..c.ipdFracMax, f(q.ipdFrac, 2)),
            Check("tilt", "الاستقامة", q.face && abs(q.rollDeg) <= c.rollMaxDeg && abs(q.yaw) <= c.yawMax, f(q.rollDeg, 1) + "°"),
            Check("gaze", "النظر", q.face && (!checkGazeH || gazeHOff(q, open) <= c.gazeHMax) && (!checkGazeV || gazeVOff(q, open) <= c.gazeVMax), f(gazeHOff(q, open), 2)),
            Check("open", "الانفتاح", q.face && earOf(q, open) >= c.earMin, f(earOf(q, open), 2)),
            Check("light", "الإضاءة", q.face && q.luma in c.lumaMin..c.lumaMax && q.overexp <= c.overexpMax, f(q.luma, 0)),
            Check("sharp", "الحدة", q.face && sharpOf(q, open) >= c.sharpMin, f(sharpOf(q, open), 0)),
        )
    }

    /** كثافة تقريبية بكسل/ملم في الصورة النهائية، بافتراض مسافة حدقتين 63 ملم. */
    fun pxPerMmEstimate(ipdFrac: Double, photoWidthPx: Int): Double = ipdFrac * photoWidthPx / 63.0
}
