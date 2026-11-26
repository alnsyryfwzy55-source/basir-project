package com.eyescreening.capture

import kotlin.math.tan

/**
 * منطق خالص لاختبار النقطة البعيدة (ADR-31): حجم الحرف، المسافة من الكاميرا، وتقدير قصر النظر. بلا اعتماد على أندرويد.
 * نموذج بصري هندسي: العين القصيرة النظر M ديوبتر ترى بوضوح حتى 1/M متراً؛ حرف خط عرضه stroke دقيقة قوسية يُقرأ ما دام التشوّش
 * (M - 1/d) ≤ TOL_PER_STROKE_D × stroke (افتراض بحثي لحدقة 3 ملم، يحتاج تحققاً).
 */
object FarPointMath {
    const val ARCMIN_RAD = Math.PI / 180.0 / 60.0
    const val TOL_PER_STROKE_D = 0.30
    const val PASS = 4
    const val TRIALS = 5
    const val NEAR_CM = 40
    val STROKES = doubleArrayOf(1.0, 1.5, 2.0, 3.0)                 // 20/20، 20/30، 20/40، 20/60
    val FAR_CM = intArrayOf(150, 125, 100, 85, 70, 60, 50, 42, 35, 30, 25)

    data class Block(val d: Int, val correct: Int, val n: Int, val stroke: Double) {
        val passed: Boolean get() = correct >= PASS
    }

    enum class Kind { NONE, BELOW, RANGE, ABOVE }
    data class Estimate(val kind: Kind, val m: Double?, val lo: Double?, val hi: Double?)

    /** عرض خط الحرف بالبكسل (وحدة الشبكة 5×5). */
    fun unitPx(distanceCm: Double, strokeArcmin: Double, pxPerMm: Double): Double =
        distanceCm * 10.0 * tan(strokeArcmin * ARCMIN_RAD) * pxPerMm

    /** المسافة (سم) من قياس المسافة بين الحدقتين بالبكسل (مطبَّعاً لعرض إطار 1000)، ومعامل المعايرة K = مسافة المعايرة × القياس عندها. */
    fun distanceCm(ipdNormPx: Double, kCmPx: Double): Double = kCmPx / ipdNormPx

    fun calibrateK(knownCm: Double, ipdNormPx: Double): Double = knownCm * ipdNormPx

    /** أول حرف (بترتيب الأصغر) نجحت قراءته عند مسافة القراءة القريبة؛ null إن لم ينجح أي حجم. */
    fun pickStroke(nearBlocks: List<Block>): Double? = nearBlocks.firstOrNull { it.passed }?.stroke

    /** الكتل بالترتيب من الأبعد إلى الأقرب. */
    fun estimate(blocks: List<Block>): Estimate {
        if (blocks.isEmpty()) return Estimate(Kind.NONE, null, null, null)
        val hit = blocks.indexOfFirst { it.passed }
        if (hit < 0) {
            val l = blocks.last()
            return Estimate(Kind.ABOVE, 100.0 / l.d + TOL_PER_STROKE_D * l.stroke, null, null)
        }
        val r = blocks[hit]
        val hi = 100.0 / r.d + TOL_PER_STROKE_D * r.stroke
        if (hit == 0) return Estimate(Kind.BELOW, hi, null, null)
        val p = blocks[hit - 1]
        val lo = 100.0 / p.d + TOL_PER_STROKE_D * p.stroke
        val m = (lo + hi) / 2
        val half = (hi - lo) / 2 + 0.25
        return Estimate(Kind.RANGE, m, m - half, m + half)
    }
}
