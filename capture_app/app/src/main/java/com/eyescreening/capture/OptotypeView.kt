package com.eyescreening.capture

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.View
import kotlin.math.roundToInt

/** يرسم حرف E (شبكة 5×5) بعرض خط معلوم بالبكسل واتجاه: 0 أعلى، 1 أسفل، 2 يسار، 3 يمين. أسود على أبيض دائماً. */
class OptotypeView(ctx: Context) : View(ctx) {
    var dir: Int = 3
    var unitPx: Double = 6.0
    var shown: Boolean = false
        set(v) { field = v; invalidate() }
    private val paint = Paint().apply { color = Color.BLACK; style = Paint.Style.FILL; isAntiAlias = false }

    init { setBackgroundColor(Color.WHITE) }

    override fun onDraw(c: Canvas) {
        super.onDraw(c)
        if (!shown) return
        val u = unitPx.roundToInt().coerceAtLeast(2)
        val ox = (width / 2.0 - 2.5 * u).roundToInt()
        val oy = (height / 2.0 - 2.5 * u).roundToInt()
        for (r in BASE) {
            val q = rot(r, dir)
            c.drawRect((ox + q[0] * u).toFloat(), (oy + q[1] * u).toFloat(), (ox + (q[0] + q[2]) * u).toFloat(), (oy + (q[1] + q[3]) * u).toFloat(), paint)
        }
    }

    companion object {
        // أذرع الحرف نحو اليمين: ساق + ثلاث أذرع (x, y, w, h) في شبكة 5×5
        val BASE = arrayOf(intArrayOf(0, 0, 1, 5), intArrayOf(1, 0, 4, 1), intArrayOf(1, 2, 4, 1), intArrayOf(1, 4, 4, 1))
        fun rot(r: IntArray, dir: Int): IntArray {
            val x = r[0]; val y = r[1]; val w = r[2]; val h = r[3]
            return when (dir) {
                3 -> intArrayOf(x, y, w, h)
                2 -> intArrayOf(5 - x - w, y, w, h)
                1 -> intArrayOf(5 - y - h, x, h, w)
                else -> intArrayOf(y, 5 - x - w, h, w)
            }
        }
    }
}
