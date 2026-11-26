package com.eyescreening.capture

/**
 * فحص جودة فوري أثناء التصوير (FR-04): الوضوح والإضاءة والتشبع على مستوى اللمعان (Y) المصغّر.
 * بلا اعتماد على أندرويد. المعادلات مطابقة لـ core/quality/frame_quality.py (تباين لابلاس بحدود reflect101)،
 * ويحرسه اختبار تطابق على صورة حتمية (tests/unit/test_fr04_live_quality_parity.py).
 * العتبات من protocol_v1.json (قسم quality)، لا من الكود (قاعدة 14).
 *
 * لا يفحص بعد: وجود الوجه داخل الإطار والمسافة (يحتاجان كشف الملصق/العين، أي مرحلة 1 أو تحسين لاحق).
 * بدونهما لا يُعدّ FR-04 مكتملاً؛ انظر سجل التقدم.
 */
data class QualityThresholds(val minSharpness: Double, val maxClippedFraction: Double, val minMeanLuma: Double, val maxMeanLuma: Double)

data class LiveQualityResult(val ok: Boolean, val sharpness: Double, val meanLuma: Double, val clippedFraction: Double, val reasons: List<String>) {
    /** رسالة إعادة للفاحص (عربية)، فارغة إن كان الإطار جيداً. */
    fun retryMessageAr(): String = reasons.joinToString("، ") {
        when (it) {
            "blur" -> "الصورة غير واضحة: ثبّت الهاتف وأعد ضبط التركيز"
            "overexposed_clipping" -> "إضاءة زائدة: قلّل الإضاءة أو الانعكاس"
            "too_dark" -> "الإضاءة ضعيفة: زد الإضاءة"
            "too_bright" -> "الإضاءة قوية جداً"
            else -> it
        }
    }
}

object LiveQuality {
    private fun reflect101(i: Int, n: Int): Int {
        if (n == 1) return 0
        var k = i
        if (k < 0) k = -k
        if (k >= n) k = 2 * (n - 1) - k
        return k
    }

    /** y: لمعان 8 بت بطول width*height (صف بعد صف). */
    fun assess(y: ByteArray, width: Int, height: Int, t: QualityThresholds): LiveQualityResult {
        require(width >= 3 && height >= 3 && y.size == width * height) { "bad luma buffer" }
        fun px(x: Int, yy: Int): Int = y[reflect101(yy, height) * width + reflect101(x, width)].toInt() and 0xFF
        var sum = 0.0; var sumSq = 0.0; var clipped = 0L; var mean = 0.0
        for (v in y) { val u = v.toInt() and 0xFF; mean += u; if (u >= 250) clipped++ }
        val n = width.toLong() * height
        mean /= n
        for (yy in 0 until height) for (x in 0 until width) {
            val lap = (px(x, yy - 1) + px(x, yy + 1) + px(x - 1, yy) + px(x + 1, yy) - 4 * px(x, yy)).toDouble()
            sum += lap; sumSq += lap * lap
        }
        val m = sum / n
        val sharp = sumSq / n - m * m
        val clippedFrac = clipped.toDouble() / n
        val reasons = ArrayList<String>()
        if (sharp < t.minSharpness) reasons += "blur"
        if (clippedFrac > t.maxClippedFraction) reasons += "overexposed_clipping"
        if (mean < t.minMeanLuma) reasons += "too_dark"
        if (mean > t.maxMeanLuma) reasons += "too_bright"
        return LiveQualityResult(reasons.isEmpty(), sharp, mean, clippedFrac, reasons)
    }

    /** يعدّ الجلسة صالحة للمتابعة فقط إذا بقي نسبة كافية من العيّنات الأخيرة جيدة (لا قرار من إطار واحد). */
    fun shouldRequestRedo(recentOk: List<Boolean>, minGoodFraction: Double): Boolean =
        recentOk.isNotEmpty() && recentOk.count { it }.toDouble() / recentOk.size < minGoodFraction
}
