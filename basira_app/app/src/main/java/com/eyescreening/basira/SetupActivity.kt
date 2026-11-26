package com.eyescreening.basira

import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity

/** شاشة الاتصال بخادم المنصة: تُعرض عند أول تشغيل أو عند «تغيير الخادم». */
class SetupActivity : ComponentActivity() {
    private lateinit var input: EditText
    private lateinit var msg: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getSharedPreferences("basira", MODE_PRIVATE)
        val saved = prefs.getString("server", null)
        if (!intent.getBooleanExtra("change", false)) {                 // لا شاشة خادم عند البدء: التطبيق منصة على الهاتف (ADR-43)
            if (saved == null) prefs.edit().putString("server", LocalServer.MARKER).apply()
            startActivity(Intent(this, MainActivity::class.java)); finish(); return
        }
        window.statusBarColor = Color.parseColor("#0B2F73")
        window.navigationBarColor = Color.parseColor("#0B2F73")
        val dp = resources.displayMetrics.density
        fun px(v: Int) = (v * dp).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; layoutDirection = View.LAYOUT_DIRECTION_RTL
            setPadding(px(24), px(48), px(24), px(24))
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(Color.parseColor("#0B2F73"), Color.parseColor("#0E8F8A")))
        }
        fun label(t: String, size: Float, bold: Boolean = false, color: Int = Color.WHITE) = TextView(this).apply {
            text = t; textSize = size; setTextColor(color); gravity = Gravity.CENTER; if (bold) typeface = Typeface.DEFAULT_BOLD
        }
        root.addView(label("الاتصال بخادم خارجي", 28f, true))
        root.addView(label("إعداد متقدم: للاستخدام مع منصة تعمل على حاسوب في شبكتك.", 14f, color = Color.parseColor("#CFE6F7")))
        root.addView(View(this), LinearLayout.LayoutParams(1, px(36)))
        val phone = Button(this).apply {
            text = "العودة للتشغيل على الهاتف (الافتراضي)"; textSize = 19f; setTextColor(Color.parseColor("#074A9E")); isAllCaps = false
            background = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = px(14).toFloat() }
            setOnClickListener {
                prefs.edit().putString("server", LocalServer.MARKER).apply()
                startActivity(Intent(this@SetupActivity, MainActivity::class.java)); finish()
            }
        }
        root.addView(phone, LinearLayout.LayoutParams(-1, px(58)))
        root.addView(label("تعمل المنصة كاملة داخل هاتفك: الكاميرا والتحليل والتقرير.", 13f, color = Color.parseColor("#CFE6F7")),
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(8) })
        root.addView(View(this), LinearLayout.LayoutParams(1, px(28)))
        root.addView(label("أو اتصل بمنصة تعمل على حاسوب", 17f, true).apply { gravity = Gravity.START })
        root.addView(label("مثال: 192.168.0.229:8765 (يظهر في نافذة تشغيل المنصة على الحاسوب)", 13f, color = Color.parseColor("#CFE6F7")).apply { gravity = Gravity.START })
        input = EditText(this).apply {
            hint = "192.168.0.229:8765"; setText(if (saved == LocalServer.MARKER) "" else (saved ?: "")); textSize = 18f; layoutDirection = View.LAYOUT_DIRECTION_LTR; textDirection = View.TEXT_DIRECTION_LTR
            setTextColor(Color.parseColor("#0D1A2D")); setHintTextColor(Color.parseColor("#7A8AA5")); inputType = InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_GO; setSingleLine(); setPadding(px(16), px(14), px(16), px(14))
            background = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = px(14).toFloat() }
            setOnEditorActionListener { _, _, _ -> connect(); true }
        }
        root.addView(input, LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(12) })
        msg = label("", 14f, color = Color.parseColor("#FFD2D2")).apply { gravity = Gravity.START }
        root.addView(msg, LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(8) })
        val go = Button(this).apply {
            text = "اتصال"; textSize = 18f; setTextColor(Color.parseColor("#074A9E")); isAllCaps = false
            background = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = px(14).toFloat() }
            setOnClickListener { connect() }
        }
        root.addView(go, LinearLayout.LayoutParams(-1, px(54)).apply { topMargin = px(16) })
        root.addView(label("شغّل المنصة على الحاسوب بالأمر setup_and_run.bat ثم أدخل العنوان الظاهر لك للهاتف. يجب أن يكون الهاتف والحاسوب على الشبكة نفسها.", 13f, color = Color.parseColor("#CFE6F7")).apply { gravity = Gravity.START },
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(28) })
        setContentView(ScrollView(this).apply { isFillViewport = true; addView(root) })
    }

    private fun connect() {
        val url = ServerUrl.normalize(input.text?.toString())
        if (url == null) { msg.text = "العنوان غير صالح. اكتب عنوان الخادم مثل 192.168.0.229:8765"; return }
        getSharedPreferences("basira", MODE_PRIVATE).edit().putString("server", url).apply()
        startActivity(Intent(this, MainActivity::class.java)); finish()
    }
}
