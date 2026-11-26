package com.eyescreening.capture

import kotlin.math.abs

/** قياسات صورة محفوظة بدقتها الكاملة (تُحسب من معالم الوجه). */
data class Measurements(
    val faceFound: Boolean, val eyesInside: Boolean, val longSidePx: Int, val irisDiamPx: Double,
    val rollDeg: Double, val yaw: Double,
    val earR: Double, val earL: Double, val sharpR: Double, val sharpL: Double,
    val gazeHR: Double, val gazeHL: Double, val gazeVR: Double, val gazeVL: Double,
    val luma: Double, val overexp: Double,
    val glintR: Boolean = true, val glintL: Boolean = true,
) {
    companion object {
        fun none(longSide: Int) = Measurements(false, false, longSide, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.0, 0.0)
    }
}

/** أسباب رفض الصورة (الرمز يُسجَّل في بيان الجلسة، والنص يُعرض للمستخدم). */
enum class Reject(val code: String, val ar: String) {
    UNREADABLE("unreadable", "تعذر قراءة الصورة"),
    NO_FACE("no_face", "لا يظهر وجه أو عينان في الصورة"),
    EYES_CUT("eyes_cut", "العينان غير كاملتين داخل الصورة"),
    LOW_RES("low_res", "الدقة غير كافية، اقترب أكثر"),
    TILT("tilt", "الرأس مائل أو غير مواجه للكاميرا"),
    GAZE("gaze", "النظر ليس نحو عدسة الكاميرا"),
    CLOSED("eyes_closed", "العينان مغلقتان أو شبه مغلقتين"),
    BLUR("blur", "الصورة ضبابية"),
    DARK("dark", "الصورة مظلمة"),
    BURNT("burnt", "الإضاءة قوية جداً"),
    NO_GLINT("no_glint", "انعكاس الفلاش غير ظاهر على القرنية"),
}

/** tier: A مطابق للدقة المطلوبة، B أضعف (يُوسم ولا يُستخدم للقياس الدقيق)، "-" مرفوض. */
data class Verdict(val accepted: Boolean, val tier: String, val pxPerMm: Double, val reasons: List<Reject>, val gazeOff: Boolean = false)

/**
 * فاحص الصورة بعد حفظها: لا تُعتمد أي صورة قبل مروره. لا يصدر حكماً طبياً، بل يقول إن كانت الصورة صالحة مدخلاً للمنصة وإلا لماذا.
 * لا يفحص «تغطية القرنية» عمداً: التدلي الحقيقي يغطي جزءاً من القزحية وهو الإشارة المطلوب قياسها.
 */
object ShotValidator {
    const val IRIS_MM = 11.8                     // يطابق المنصة (قطر القزحية السكاني، ADR-46 / final_design_spec §7.4)

    fun check(
        m: Measurements, c: ValidatorConfig, open: String = "both",
        checkGazeV: Boolean = true, checkGazeH: Boolean = true, allowTierB: Boolean = false, requireGlint: Boolean = false,
    ): Verdict {
        if (!m.faceFound) return Verdict(false, "-", 0.0, listOf(Reject.NO_FACE))
        val r = ArrayList<Reject>()
        val ppm = m.irisDiamPx / IRIS_MM
        if (!m.eyesInside) r += Reject.EYES_CUT
        val tier = when { ppm >= c.minPxPerMmA -> "A"; ppm >= c.minPxPerMmB && allowTierB -> "B"; else -> "-" }
        if (tier == "-" || m.longSidePx < c.minLongSidePx) r += Reject.LOW_RES
        if (abs(m.rollDeg) > c.rollMaxDeg || abs(m.yaw) > c.yawMax) r += Reject.TILT
        val hOff = when (open) { "right" -> abs(m.gazeHR - 0.5); "left" -> abs(m.gazeHL - 0.5); else -> (abs(m.gazeHR - 0.5) + abs(m.gazeHL - 0.5)) / 2 }
        val vOff = when (open) { "right" -> abs(m.gazeVR - 0.5); "left" -> abs(m.gazeVL - 0.5); else -> (abs(m.gazeVR - 0.5) + abs(m.gazeVL - 0.5)) / 2 }
        // اتجاه النظر لا يرفض الصورة: ابتعاد النظر عن العدسة قد يكون هو الحول نفسه. يُسجَّل علماً (gazeOff) ويُرشَد المستخدم فقط (ADR-46)
        val gazeOff = (checkGazeH && hOff > c.gazeHMax) || (checkGazeV && vOff > c.gazeVMax)
        // رمشة العينين معاً فقط: عين واحدة منخفضة الانفتاح قد تكون تدلياً وهي الإشارة المطلوبة (ADR-46)
        val ear = when (open) { "right" -> m.earR; "left" -> m.earL; else -> maxOf(m.earR, m.earL) }
        if (ear < c.earMin) r += Reject.CLOSED
        if (m.overexp > c.overexpMax || m.luma > c.lumaMax) r += Reject.BURNT
        if (m.luma < c.lumaMin) r += Reject.DARK
        val sharp = when (open) { "right" -> m.sharpR; "left" -> m.sharpL; else -> minOf(m.sharpR, m.sharpL) }
        if (sharp < c.sharpMin) r += Reject.BLUR
        if (requireGlint) {
            val ok = when (open) { "right" -> m.glintR; "left" -> m.glintL; else -> m.glintR && m.glintL }
            if (!ok) r += Reject.NO_GLINT
        }
        val reasons = r.distinct()
        return Verdict(reasons.isEmpty(), if (reasons.isEmpty()) tier else "-", ppm, reasons, gazeOff)
    }
}
