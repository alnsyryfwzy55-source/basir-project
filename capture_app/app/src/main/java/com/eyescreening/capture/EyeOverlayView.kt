package com.eyescreening.capture

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.view.View
import kotlin.math.max
import kotlin.math.min

/**
 * طبقة فوق المعاينة: إطار إرشادي لموضع العينين، ومربعا العينين ودائرتا القزحية، ومقياس المسافة الجانبي (منطقة خضراء مستهدفة وعلامة موضعك).
 * يرسم بإحداثيات إطار التحليل ويحوّلها لإحداثيات الشاشة حسب FIT_CENTER.
 */
class EyeOverlayView(ctx: Context) : View(ctx) {
    class Snap(
        val frameW: Int, val frameH: Int, val mirror: Boolean,
        val boxes: List<RectF>, val irisC: List<FloatArray>, val ok: Boolean, val face: Boolean,
        val ipdFrac: Double, val ipdMin: Double, val ipdMax: Double,
    )

    @Volatile var snap: Snap? = null
    @Volatile var frameW = 0
    @Volatile var frameH = 0
    private val d = ctx.resources.displayMetrics.density
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 3 * d }
    private val guide = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE; strokeWidth = 2 * d; color = Color.argb(150, 255, 255, 255)
        pathEffect = DashPathEffect(floatArrayOf(10 * d, 8 * d), 0f)
    }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val txt = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 11 * d; color = Color.WHITE; textAlign = Paint.Align.CENTER }

    /** يحوّل نقطة من إطار التحليل إلى الشاشة؛ يعيد [x, y, scale]. */
    private fun toView(fx: Float, fy: Float, fw: Int, fh: Int, mirror: Boolean): FloatArray {
        val sc = min(width.toFloat() / fw, height.toFloat() / fh)
        val ox = (width - fw * sc) / 2; val oy = (height - fh * sc) / 2
        val x = if (mirror) fw - fx else fx
        return floatArrayOf(ox + x * sc, oy + fy * sc, sc)
    }

    override fun onDraw(c: Canvas) {
        val s = snap
        val fw = if (s != null) s.frameW else frameW
        val fh = if (s != null) s.frameH else frameH
        if (fw <= 0 || fh <= 0 || width == 0) return
        val col = if (s == null || !s.face) Color.argb(220, 255, 255, 255) else if (s.ok) Ui.OK else Ui.BAD

        // إطار إرشادي: حيث يجب أن تقع العينان (عرض ≈ 0.78 من العرض، ارتفاع ≈ 0.30 من العرض، عند 40% من الارتفاع)
        val gw = fw * 0.80f; val gh = fw * 0.30f
        val a = toView(fw / 2f - gw / 2, fh * 0.40f - gh / 2, fw, fh, false)
        val b = toView(fw / 2f + gw / 2, fh * 0.40f + gh / 2, fw, fh, false)
        c.drawRoundRect(RectF(a[0], a[1], b[0], b[1]), 26 * d, 26 * d, guide)

        if (s != null) {
            stroke.color = col
            for (bx in s.boxes) {
                val p = toView(bx.left, bx.top, fw, fh, s.mirror); val q = toView(bx.right, bx.bottom, fw, fh, s.mirror)
                c.drawRoundRect(RectF(min(p[0], q[0]), p[1], max(p[0], q[0]), q[1]), 10 * d, 10 * d, stroke)
            }
            for (ic in s.irisC) {
                val p = toView(ic[0], ic[1], fw, fh, s.mirror)
                c.drawCircle(p[0], p[1], max(ic[2] * p[2], 4 * d), stroke)
            }
            drawGauge(c, s)
        }
    }

    /** مقياس المسافة: أعلاه «قريب» وأسفله «بعيد»، المنطقة الخضراء هي المطلوبة. */
    private fun drawGauge(c: Canvas, s: Snap) {
        val x = width - 20 * d
        val top = height * 0.18f; val bot = height * 0.62f
        val lo = 0.10; val hi = 0.70
        fun y(v: Double): Float = (bot - ((v.coerceIn(lo, hi) - lo) / (hi - lo)).toFloat() * (bot - top))
        fill.color = Color.argb(110, 0, 0, 0)
        c.drawRoundRect(RectF(x - 7 * d, top - 10 * d, x + 7 * d, bot + 10 * d), 8 * d, 8 * d, fill)
        fill.color = Color.argb(200, 47, 191, 113)
        c.drawRoundRect(RectF(x - 5 * d, y(s.ipdMax), x + 5 * d, y(s.ipdMin)), 5 * d, 5 * d, fill)
        if (s.face) {
            val inRange = s.ipdFrac in s.ipdMin..s.ipdMax
            fill.color = if (inRange) Color.WHITE else Ui.ACCENT
            val my = y(s.ipdFrac)
            val tri = Path().apply { moveTo(x - 8 * d, my); lineTo(x - 22 * d, my - 9 * d); lineTo(x - 22 * d, my + 9 * d); close() }
            c.drawPath(tri, fill)
        }
        c.drawText("قريب", x, top - 16 * d, txt)
        c.drawText("بعيد", x, bot + 24 * d, txt)
    }
}
