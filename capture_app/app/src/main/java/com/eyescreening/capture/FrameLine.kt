package com.eyescreening.capture

import java.util.Locale

/**
 * سطر واحد في capture_frames.jsonl. المخطط يقرؤه core/io/capture_log.py في المستودع،
 * ويجب أن يبقى الاثنان متطابقين (اختبار التوافق في tests/unit).
 */
object FrameLine {
    fun format(n: Long, tsNs: Long, expNs: Long, iso: Int, focusD: Float, gains: FloatArray?, lens: String): String {
        val g = if (gains == null) "null" else gains.joinToString(",", "[", "]") { String.format(Locale.ROOT, "%.6f", it) }
        return String.format(Locale.ROOT, "{\"n\":%d,\"ts_ns\":%d,\"exp_ns\":%d,\"iso\":%d,\"focus_d\":%.6f,\"gains\":%s,\"lens\":\"%s\"}",
            n, tsNs, expNs, iso, focusD, g, lens)
    }
}
