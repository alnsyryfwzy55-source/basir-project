package com.eyescreening.capture

/** سياسة اختيار قيم القفل. بلا اعتماد على أندرويد، فهي قابلة للاختبار على JVM. */
data class LockConfig(val exposureMsMax: Double, val isoMax: Int)

/** القيم التي قاسها الضبط التلقائي أثناء التهيئة. */
data class AutoResult(val exposureNs: Long, val iso: Int, val focusDiopters: Float)

data class LockedValues(val exposureNs: Long, val iso: Int, val focusDiopters: Float)

sealed class LockOutcome {
    data class Ok(val values: LockedValues) : LockOutcome()
    data class Failed(val reason: String) : LockOutcome()
}

object LockPolicy {
    /**
     * يحافظ على حاصل ضرب (التعريض x ISO) الذي اختاره الضبط التلقائي، ويحصر التعريض بالحد الأقصى
     * (حركة أقل) ويرفع ISO تعويضاً. إن تجاوز ISO الحد المسموح فالإضاءة غير كافية، ويُرفض القفل
     * بدل إنتاج تسجيل داكن أو مشوّش.
     */
    fun choose(auto: AutoResult, cfg: LockConfig, isoRange: IntRange, exposureRangeNs: LongRange): LockOutcome {
        require(auto.exposureNs > 0 && auto.iso > 0) { "invalid auto result" }
        val maxExpNs = (cfg.exposureMsMax * 1_000_000.0).toLong()
        val exp = minOf(auto.exposureNs, maxExpNs).coerceIn(exposureRangeNs.first, exposureRangeNs.last)
        val product = auto.exposureNs.toDouble() * auto.iso.toDouble()
        val iso = Math.ceil(product / exp.toDouble()).toInt().coerceAtLeast(isoRange.first)
        if (iso > cfg.isoMax) return LockOutcome.Failed("light_insufficient: needs ISO $iso > ${cfg.isoMax}")
        if (iso > isoRange.last) return LockOutcome.Failed("iso_out_of_sensor_range: $iso")
        return LockOutcome.Ok(LockedValues(exp, iso, auto.focusDiopters))
    }
}
