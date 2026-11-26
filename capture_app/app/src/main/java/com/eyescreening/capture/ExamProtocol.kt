package com.eyescreening.capture

import android.content.Context
import org.json.JSONObject

/**
 * خطوة تصوير ضمن فحص. كل البيانات من ملف JSON (ملفات JSON في assets/exams)، فيُضاف فحص جديد بلا تغيير كود.
 * camera: back|front · cover: none|right|left (العين المغطاة بكفّ المستخدم) · gazeH/gazeV: center لفحص النظر نحو العدسة، وأي قيمة أخرى تعطّل فحصه.
 */
data class ExamStep(
    val id: String, val titleAr: String, val instructionAr: String,
    val camera: String, val torch: Boolean, val shots: Int, val intervalMs: Long,
    val cover: String, val gazeV: String, val gazeH: String, val holdMs: Long, val requireGlint: Boolean = false,
) {
    /** العين/العينان اللتان تُحكمان بالمعايير. */
    val openEyes: String get() = when (cover) { "left" -> "right"; "right" -> "left"; else -> "both" }
    val checkGazeV: Boolean get() = gazeV == "center"
    val checkGazeH: Boolean get() = gazeH == "center"
}

data class ExamProtocol(
    val id: String, val version: String, val titleAr: String, val descAr: String, val minutes: Int,
    val cropAspect: Double, val steps: List<ExamStep>,
)

object ExamProtocols {
    fun parse(text: String): ExamProtocol {
        val j = JSONObject(text)
        val arr = j.getJSONArray("steps")
        require(arr.length() > 0) { "no steps" }
        val steps = (0 until arr.length()).map { i ->
            val s = arr.getJSONObject(i)
            val cam = s.optString("camera", "back"); val cover = s.optString("cover", "none")
            require(cam == "back" || cam == "front") { "bad camera: $cam" }
            require(cover == "none" || cover == "right" || cover == "left") { "bad cover: $cover" }
            val shots = s.getInt("shots")
            require(shots in 1..30) { "bad shots: $shots" }
            ExamStep(
                s.getString("id"), s.getString("title_ar"), s.optString("instruction_ar", ""), cam, s.optBoolean("torch", false),
                shots, s.optLong("interval_ms", 300), cover, s.optString("gaze_v", "center"), s.optString("gaze_h", "center"), s.optLong("hold_ms", 900), s.optBoolean("require_glint", false),
            )
        }
        val aspect = j.optDouble("crop_aspect", 2.0)
        require(aspect in 0.5..4.0) { "bad aspect" }
        return ExamProtocol(j.getString("id"), j.getString("version"), j.getString("title_ar"), j.optString("desc_ar", ""), j.optInt("minutes", 2), aspect, steps)
    }

    fun load(ctx: Context, id: String): ExamProtocol =
        parse(ctx.assets.open("exams/$id.json").bufferedReader().use { it.readText() })
}
