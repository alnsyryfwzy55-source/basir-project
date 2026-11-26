package com.eyescreening.capture

import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import androidx.activity.ComponentActivity

/** الشاشة الرئيسية لتطبيق «بصير للتصوير»: اختيار فحص لتصويره، واستئناف جلسة غير مكتملة، وإعدادات الإرشاد. */
class HomeActivity : ComponentActivity() {
    private fun dp(v: Number) = Ui.dp(this, v)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        window.statusBarColor = Ui.PRIMARY_DARK; window.navigationBarColor = Ui.BG_LIGHT
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Ui.BG_LIGHT) }

        // الرأس
        val head = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(30), dp(22), dp(30))
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(Ui.PRIMARY_DARK, Ui.PRIMARY)).apply {
                cornerRadii = floatArrayOf(0f, 0f, 0f, 0f, dp(30).toFloat(), dp(30).toFloat(), dp(30).toFloat(), dp(30).toFloat())
            }
        }
        head.addView(Ui.tv(this, "👁", 40f))
        head.addView(Ui.tv(this, "بصير للتصوير", 32f, Color.WHITE, true))
        head.addView(Ui.tv(this, "يصوّر عينيك بإرشاد صوتي ويتأكد من جودة كل صورة قبل إرسالها إلى منصة بصير", 15f, Color.argb(225, 255, 255, 255)).apply { setPadding(0, dp(6), 0, dp(10)) })
        head.addView(Ui.tv(this, "🔒 الصور تبقى على هاتفك حتى تشاركها أنت", 13f, Color.argb(190, 255, 255, 255)))
        page.addView(head)

        val body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(20), dp(16), dp(24)) }
        SessionIO.latestUnfinished(this)?.let { (d, sd) ->
            val proto = try { ExamProtocols.load(this, sd.protocolId) } catch (_: Exception) { null }
            if (proto != null) {
                val missing = sd.missing(proto).values.sum()
                body.addView(examCard("⏸", "استئناف الجلسة غير المكتملة", "${proto.titleAr} · ${sd.sessionId}", if (missing > 0) "ينقص $missing صور" else "جاهزة للمراجعة", true) {
                    startActivity(if (missing > 0) Intent(this, CaptureActivity::class.java).putExtra(CaptureActivity.EXTRA_SESSION, d.absolutePath)
                                  else Intent(this, SessionActivity::class.java).putExtra(SessionActivity.EXTRA_SESSION, d.absolutePath))
                })
            }
        }
        body.addView(Ui.tv(this, "اختر الفحص", 20f, Ui.TEXT, true).apply { setPadding(dp(4), 0, 0, dp(10)) })
        body.addView(examCard("👁", "فحص الجفن والحول", "صور النظرة الأمامية بالفلاش لتغذية فحص الجفن والحول في المنصة", "٢ دقيقة · الكاميرا الخلفية", true) {
            startActivity(Intent(this, CaptureActivity::class.java).putExtra(CaptureActivity.EXTRA_PROTOCOL, "primary_gaze"))
        })
        body.addView(examCard("🙈", "فحص التغطية", "كشف الحول الكامن بتغطية إحدى العينين", "قريباً", false) {})
        body.addView(examCard("🧭", "اتجاهات النظر التسعة", "قياس الانحراف في كل اتجاه", "قريباً", false) {})
        body.addView(examCard("⚫", "الحدقة والرأرأة", "حجم الحدقة واستجابتها وحركة العين", "قريباً", false) {})

        // الإعدادات
        body.addView(Ui.tv(this, "الإعدادات", 20f, Ui.TEXT, true).apply { setPadding(dp(4), dp(22), 0, dp(10)) })
        val settings = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; background = Ui.bg(this@HomeActivity, Color.WHITE, 20f); setPadding(dp(16), dp(6), dp(16), dp(6)); elevation = dp(2).toFloat() }
        settings.addView(switchRow("الإرشاد الصوتي", "voice", Prefs.voice(this)))
        settings.addView(switchRow("الاهتزاز عند اللقطة", "haptic", Prefs.haptic(this)))
        settings.addView(switchRow("الالتقاط التلقائي", "auto", Prefs.auto(this)))
        body.addView(settings)

        body.addView(Ui.tv(this, "تطبيق مساعد للتصوير فقط: لا يعطي نتائج طبية. التحليل والقرار في منصة بصير، وهي أداة فحص وإحالة لا تغني عن الطبيب.", 12f, Ui.TEXT_SOFT).apply { setPadding(dp(6), dp(20), dp(6), dp(6)) })
        body.addView(Ui.tv(this, "اختبار قصر النظر بالشاشة (تجريبي، سيُنقل إلى تطبيق الاختبارات)", 13f, Ui.PRIMARY, true).apply {
            setPadding(dp(6), dp(12), dp(6), dp(4)); isClickable = true
            setOnClickListener { startActivity(Intent(this@HomeActivity, FarPointActivity::class.java)) }
        })
        body.addView(Ui.tv(this, "جلسة الالتقاط الاحترافية 4K/60 (تجريبية)", 13f, Ui.PRIMARY, true).apply {
            setPadding(dp(6), dp(12), dp(6), dp(12)); isClickable = true
            setOnClickListener { startActivity(Intent(this@HomeActivity, MainActivity::class.java)) }
        })
        page.addView(body)
        setContentView(ScrollView(this).apply { setBackgroundColor(Ui.BG_LIGHT); addView(page) })
    }

    private fun examCard(icon: String, title: String, desc: String, meta: String, ready: Boolean, onClick: () -> Unit): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            background = Ui.pressable(Ui.bg(this@HomeActivity, Color.WHITE, 22f), Color.argb(40, 14, 124, 134))
            setPadding(dp(14), dp(14), dp(14), dp(14)); elevation = dp(3).toFloat(); alpha = if (ready) 1f else 0.6f
            isClickable = ready; if (ready) setOnClickListener { onClick() }
        }
        val ic = Ui.tv(this, icon, 28f).apply { gravity = Gravity.CENTER; background = Ui.circle(Color.parseColor("#E3F2F3")) }
        card.addView(ic, Ui.lp(dp(58), dp(58)))
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), 0, dp(8), 0) }
        col.addView(Ui.tv(this, title, 17f, Ui.TEXT, true))
        col.addView(Ui.tv(this, desc, 13f, Ui.TEXT_SOFT).apply { setPadding(0, dp(3), 0, dp(5)) })
        col.addView(Ui.tv(this, meta, 12f, if (ready) Ui.PRIMARY else Ui.TEXT_SOFT, true))
        card.addView(col, Ui.lp(0, -2, 1f))
        if (ready) card.addView(Ui.tv(this, "‹", 30f, Ui.PRIMARY, true))
        return card.also { it.layoutParams = Ui.lp(-1, -2).also { lp -> lp.bottomMargin = dp(12) } }
    }

    private fun switchRow(label: String, key: String, on: Boolean): View {
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(12), 0, dp(12)) }
        row.addView(Ui.tv(this, label, 16f, Ui.TEXT), Ui.lp(0, -2, 1f))
        row.addView(Switch(this).apply { isChecked = on; setOnCheckedChangeListener { _, v -> Prefs.set(this@HomeActivity, key, v) } })
        return row
    }
}
