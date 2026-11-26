package com.eyescreening.capture

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.roundToInt

/** نظام التصميم الموحّد لتطبيق «بصير»: ألوان وأحجام وعناصر جاهزة. كل الواجهات تُبنى منه ليبقى الشكل متسقاً. */
object Ui {
    val BG_DARK = Color.parseColor("#0C171E")
    val SURFACE_DARK = Color.parseColor("#16252E")
    val BG_LIGHT = Color.parseColor("#F3F6F8")
    val PRIMARY = Color.parseColor("#0E7C86")
    val PRIMARY_DARK = Color.parseColor("#094E55")
    val ACCENT = Color.parseColor("#F2A93B")
    val OK = Color.parseColor("#2FBF71")
    val BAD = Color.parseColor("#E5484D")
    val NEUTRAL = Color.parseColor("#3A4A55")
    val TEXT = Color.parseColor("#14212B")
    val TEXT_SOFT = Color.parseColor("#5B6B77")
    val WHITE = Color.WHITE

    fun dp(c: Context, v: Number): Int = (v.toFloat() * c.resources.displayMetrics.density).roundToInt()

    fun bg(c: Context, color: Int, radiusDp: Float = 16f, strokeColor: Int? = null, strokeDp: Float = 1f): GradientDrawable =
        GradientDrawable().apply {
            setColor(color); cornerRadius = dp(c, radiusDp).toFloat()
            if (strokeColor != null) setStroke(dp(c, strokeDp), strokeColor)
        }

    fun circle(color: Int, strokeColor: Int? = null, strokePx: Int = 0): GradientDrawable =
        GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(color); if (strokeColor != null) setStroke(strokePx, strokeColor) }

    fun pressable(base: GradientDrawable, ripple: Int = Color.argb(70, 255, 255, 255)): RippleDrawable =
        RippleDrawable(ColorStateList.valueOf(ripple), base, null)

    fun tv(c: Context, text: String, sp: Float, color: Int = TEXT, bold: Boolean = false): TextView =
        TextView(c).apply {
            this.text = text; textSize = sp; setTextColor(color)
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    fun button(c: Context, text: String, filled: Boolean = true, color: Int = PRIMARY, onClick: () -> Unit): TextView =
        TextView(c).apply {
            this.text = text; textSize = 17f; gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(if (filled) WHITE else color)
            setPadding(dp(c, 20), dp(c, 14), dp(c, 20), dp(c, 14))
            background = pressable(if (filled) bg(c, color, 28f) else bg(c, Color.TRANSPARENT, 28f, color, 1.5f))
            isClickable = true
            setOnClickListener { onClick() }
        }

    /** زر دائري بأيقونة (إيموجي أو رمز). */
    fun roundButton(c: Context, glyph: String, sizeDp: Int = 54, onClick: () -> Unit): TextView =
        TextView(c).apply {
            text = glyph; textSize = 22f; gravity = Gravity.CENTER; setTextColor(WHITE)
            background = pressable(circle(SURFACE_DARK))
            isClickable = true
            layoutParams = LinearLayout.LayoutParams(dp(c, sizeDp), dp(c, sizeDp))
            setOnClickListener { onClick() }
        }

    fun chip(c: Context, text: String): TextView =
        TextView(c).apply {
            this.text = text; textSize = 12f; setTextColor(WHITE); gravity = Gravity.CENTER
            setPadding(dp(c, 6), dp(c, 6), dp(c, 6), dp(c, 6)); setChip(this, 0)
        }

    /** حالة الرقاقة: 0 محايد، 1 ناجح، 2 فاشل. */
    fun setChip(tv: TextView, state: Int) {
        val col = when (state) { 1 -> OK; 2 -> BAD; else -> NEUTRAL }
        tv.background = bg(tv.context, col, 14f)
    }

    fun lp(w: Int, h: Int, weight: Float = 0f) = LinearLayout.LayoutParams(w, h, weight)

    fun gone(v: View) { v.visibility = View.GONE }
    fun show(v: View) { v.visibility = View.VISIBLE }
}

/** إعدادات المستخدم البسيطة. */
object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("basir", Context.MODE_PRIVATE)
    fun voice(c: Context) = sp(c).getBoolean("voice", true)
    fun haptic(c: Context) = sp(c).getBoolean("haptic", true)
    fun auto(c: Context) = sp(c).getBoolean("auto", true)
    fun set(c: Context, key: String, v: Boolean) { sp(c).edit().putBoolean(key, v).apply() }
}
