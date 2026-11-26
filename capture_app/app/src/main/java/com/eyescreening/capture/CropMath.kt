package com.eyescreening.capture

/** مستطيل بنسب 0..1 من أبعاد الصورة. */
data class NRect(val l: Double, val t: Double, val r: Double, val b: Double) {
    val w: Double get() = r - l
    val h: Double get() = b - t
}

object CropMath {
    /** يوسّع مستطيلاً بالبكسل ليطابق نسبة العرض/الارتفاع، ثم يزحزحه ليبقى داخل الصورة، ويعيده نسباً. */
    fun fit(l: Double, t: Double, r: Double, b: Double, aspect: Double, imgW: Int, imgH: Int): NRect {
        val cx = (l + r) / 2; val cy = (t + b) / 2
        var w = (r - l).coerceAtLeast(1.0); var h = (b - t).coerceAtLeast(1.0)
        if (w / h < aspect) w = h * aspect else h = w / aspect
        if (w > imgW) { w = imgW.toDouble(); h = w / aspect }
        if (h > imgH) { h = imgH.toDouble(); w = h * aspect }
        val x0 = (cx - w / 2).coerceIn(0.0, imgW - w)
        val y0 = (cy - h / 2).coerceIn(0.0, imgH - h)
        return NRect(x0 / imgW, y0 / imgH, (x0 + w) / imgW, (y0 + h) / imgH)
    }

    /** يحوّل نسباً إلى بكسل [x, y, w, h] داخل حدود الصورة. */
    fun toPixels(n: NRect, imgW: Int, imgH: Int): IntArray {
        val x = (n.l * imgW).toInt().coerceIn(0, imgW - 2)
        val y = (n.t * imgH).toInt().coerceIn(0, imgH - 2)
        val w = (n.w * imgW).toInt().coerceIn(2, imgW - x)
        val h = (n.h * imgH).toInt().coerceIn(2, imgH - y)
        return intArrayOf(x, y, w, h)
    }
}
