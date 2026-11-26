package com.eyescreening.capture

/**
 * هل يظهر انعكاس الفلاش على القرنية؟ يبحث عن بكسلات ساطعة صغيرة داخل قرص القزحية (0.85 نصف القطر) فقط،
 * فلا يُخدع بلمعان حافة الجفن السفلي أو الجلد. بدونه لا يصلح مدخلاً لقياس MRD1 والحول (المرجع هو الانعكاس).
 */
object GlintCheck {
    private fun luma(c: Int): Double = 0.299 * ((c shr 16) and 255) + 0.587 * ((c shr 8) and 255) + 0.114 * (c and 255)

    fun present(argb: IntArray, w: Int, h: Int, cx: Double, cy: Double, irisR: Double, lumaMin: Double = 215.0, maxAreaFrac: Double = 0.12): Boolean {
        val r2 = (0.85 * irisR) * (0.85 * irisR)
        var inside = 0; var bright = 0
        for (y in 0 until h) for (x in 0 until w) {
            val dx = x - cx; val dy = y - cy
            if (dx * dx + dy * dy > r2) continue
            inside++
            if (luma(argb[y * w + x]) >= lumaMin) bright++
        }
        return bright >= 2 && inside > 0 && bright <= maxAreaFrac * inside
    }
}
