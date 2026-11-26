package com.eyescreening.capture

import kotlin.math.atan

/** حساب هندسي نقي (بلا أندرويد) لفحص الكاميرات: مجال الرؤية وكثافة البكسل عند مسافة معينة. */
object ProbeMath {
    const val REQUIRED_PX_PER_MM = 20.0

    fun hfovDeg(sensorWidthMm: Double, focalMm: Double): Double = Math.toDegrees(2.0 * atan(sensorWidthMm / (2.0 * focalMm)))

    /** عرض المشهد عند المسافة d (تقريب العدسة الرقيقة، d ≫ البعد البؤري). */
    fun sceneWidthMm(distanceMm: Double, sensorWidthMm: Double, focalMm: Double): Double = distanceMm * sensorWidthMm / focalMm

    /** كثافة البكسل (بكسل/ملم) بافتراض صورة كاملة المستشعر بلا اقتصاص رقمي. */
    fun pxPerMm(imageWidthPx: Int, distanceMm: Double, sensorWidthMm: Double, focalMm: Double): Double =
        imageWidthPx / sceneWidthMm(distanceMm, sensorWidthMm, focalMm)

    fun verdict(pxPerMm: Double): String = if (pxPerMm >= REQUIRED_PX_PER_MM) "OK(>=20)" else "LOW(<20)"

    /** أقصر مسافة تعطي الكثافة المطلوبة (ملم): تُستعمل لتقدير هل تكفي عدسة بلا مقرِّبة بالاقتراب. */
    fun distanceForRequiredMm(imageWidthPx: Int, sensorWidthMm: Double, focalMm: Double): Double =
        imageWidthPx * focalMm / (REQUIRED_PX_PER_MM * sensorWidthMm)
}
