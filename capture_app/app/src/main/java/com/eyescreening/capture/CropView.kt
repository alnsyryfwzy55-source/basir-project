package com.eyescreening.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.RectF
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.View
import kotlin.math.max

/**
 * محرر القص: إطار ثابت بنسبة محددة فوق الصورة؛ يسحب المستخدم الصورة ويقرّبها بإصبعين لتطابق الإطار.
 * الصورة لا تخرج أبداً عن الإطار (لا حواف سوداء). يعيد القص كنسب من 0..1 من الصورة الأصلية.
 */
class CropView(ctx: Context) : View(ctx) {
    private var bmp: Bitmap? = null
    private val m = Matrix()
    private val frame = RectF()
    private val d = ctx.resources.displayMetrics.density
    var aspect = 2.0
    var onChanged: (() -> Unit)? = null
    private var pending: NRect? = null

    private val dim = Paint().apply { color = Color.argb(160, 5, 10, 14) }
    private val border = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; color = Color.WHITE; strokeWidth = 2.5f * d }
    private val grid = Paint().apply { color = Color.argb(80, 255, 255, 255); strokeWidth = 1f * d }
    private var lastX = 0f
    private var lastY = 0f

    private val scaler = ScaleGestureDetector(ctx, object : ScaleGestureDetector.SimpleOnScaleGestureListener() {
        override fun onScale(det: ScaleGestureDetector): Boolean {
            m.postScale(det.scaleFactor, det.scaleFactor, det.focusX, det.focusY); fix(); invalidate(); onChanged?.invoke(); return true
        }
    })

    fun setImage(b: Bitmap, norm: NRect?) {
        bmp = b; pending = norm
        if (frame.width() > 0) applyNorm()
        invalidate()
    }

    override fun onSizeChanged(w: Int, h: Int, ow: Int, oh: Int) {
        var fw = w * 0.94f; var fh = fw / aspect.toFloat()
        if (fh > h * 0.92f) { fh = h * 0.92f; fw = fh * aspect.toFloat() }
        frame.set(w / 2f - fw / 2, h / 2f - fh / 2, w / 2f + fw / 2, h / 2f + fh / 2)
        if (bmp != null) applyNorm()
    }

    private fun applyNorm() {
        val b = bmp ?: return
        val n = pending ?: NRect(0.0, 0.0, 1.0, 1.0)
        val pw = (n.w * b.width).toFloat().coerceAtLeast(1f)
        val s = frame.width() / pw
        m.reset(); m.postScale(s, s)
        val cx = ((n.l + n.r) / 2 * b.width).toFloat() * s
        val cy = ((n.t + n.b) / 2 * b.height).toFloat() * s
        m.postTranslate(frame.centerX() - cx, frame.centerY() - cy)
        fix()
    }

    private fun scaleNow(): Float { val v = FloatArray(9); m.getValues(v); return v[Matrix.MSCALE_X] }

    /** يضمن أن الصورة تغطي الإطار بالكامل وبحدّ أقصى للتقريب. */
    private fun fix() {
        val b = bmp ?: return
        val minS = max(frame.width() / b.width, frame.height() / b.height)
        var s = scaleNow()
        if (s < minS) { m.postScale(minS / s, minS / s, frame.centerX(), frame.centerY()); s = scaleNow() }
        if (s > minS * 6f) m.postScale(minS * 6f / s, minS * 6f / s, frame.centerX(), frame.centerY())
        val r = RectF(0f, 0f, b.width.toFloat(), b.height.toFloat()); m.mapRect(r)
        var dx = 0f; var dy = 0f
        if (r.left > frame.left) dx = frame.left - r.left else if (r.right < frame.right) dx = frame.right - r.right
        if (r.top > frame.top) dy = frame.top - r.top else if (r.bottom < frame.bottom) dy = frame.bottom - r.bottom
        m.postTranslate(dx, dy)
    }

    /** القص الحالي كنسب من الصورة. */
    fun getNorm(): NRect? {
        val b = bmp ?: return null
        val inv = Matrix()
        if (!m.invert(inv)) return null
        val r = RectF(frame); inv.mapRect(r)
        fun c(v: Float, mx: Int) = (v / mx).toDouble().coerceIn(0.0, 1.0)
        return NRect(c(r.left, b.width), c(r.top, b.height), c(r.right, b.width), c(r.bottom, b.height))
    }

    fun reset(norm: NRect?) { pending = norm; applyNorm(); invalidate(); onChanged?.invoke() }

    override fun onDraw(c: Canvas) {
        val b = bmp
        if (b != null) c.drawBitmap(b, m, null)
        c.drawRect(0f, 0f, width.toFloat(), frame.top, dim)
        c.drawRect(0f, frame.bottom, width.toFloat(), height.toFloat(), dim)
        c.drawRect(0f, frame.top, frame.left, frame.bottom, dim)
        c.drawRect(frame.right, frame.top, width.toFloat(), frame.bottom, dim)
        for (i in 1..2) {
            val x = frame.left + frame.width() * i / 3; val y = frame.top + frame.height() * i / 3
            c.drawLine(x, frame.top, x, frame.bottom, grid); c.drawLine(frame.left, y, frame.right, y, grid)
        }
        c.drawRoundRect(frame, 6 * d, 6 * d, border)
    }

    override fun onTouchEvent(e: MotionEvent): Boolean {
        scaler.onTouchEvent(e)
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> { parent?.requestDisallowInterceptTouchEvent(true); lastX = e.x; lastY = e.y }
            MotionEvent.ACTION_POINTER_UP -> { val i = if (e.actionIndex == 0) 1 else 0; lastX = e.getX(i); lastY = e.getY(i) }
            MotionEvent.ACTION_MOVE -> if (!scaler.isInProgress && e.pointerCount == 1) {
                m.postTranslate(e.x - lastX, e.y - lastY); lastX = e.x; lastY = e.y
                fix(); invalidate(); onChanged?.invoke()
            } else if (e.pointerCount > 1) { lastX = e.getX(0); lastY = e.getY(0) }
        }
        return true
    }
}
